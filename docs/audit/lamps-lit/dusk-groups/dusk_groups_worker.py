# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Plan 6 design recon: renders one package on the installed renderer with each light family in its own LuxCore light
group, a RADIANCE_GROUP film output per group, and per group a denoised image (an extra OIDN image pipeline that shows
that group only). Runs in the installed renderer's own Python, as render-core/tools/clean_check.py's worker does, and
patches the installed `sunroom_render` at runtime only. Nothing in the repo or the installed renderer changes.

    python.exe -X utf8 dusk_groups_worker.py PACKAGE.json OUT_PREFIX [sky-off]

Groups: 0 sky (skytex or sky2), 1 sky marker (the renderer's own, unchanged), 2 point lamps p<i>, 3 ceiling lights
c<i> (spheres), 4 mesh and area lights, 5 the lamps' camera-only glow (g<prim>, b<k>), 6 sun, 7 the unlit materials'
1e-4 emission. Optional 4th argument: a renderengine.seed. Writes <folder>/groups.npz and <folder>/groups-map.json, prints the job's `done` as one JSON line.
"""
import json
import re
import sys
import time
from pathlib import Path

import numpy as np
import pyluxcore
from sunroom_render import devices, engine, scene_loader
from sunroom_render.config import load_config
from sunroom_render.engine import RenderJob, RenderRequest

SKY, MARK, POINT, CEILING, MESHAREA, GLOW, SUN, UNLIT = range(8)
NAMES = {SKY: "sky", MARK: "skymark", POINT: "point lamps", CEILING: "ceiling lights", MESHAREA: "mesh+area lights",
         GLOW: "lamp camera glow", SUN: "sun", UNLIT: "unlit emission"}
UNLIT_ID = 4242
PIPE_FIRST = 2  # the group pipelines follow PREVIEW (0) and LINEAR (1)

used: set[int] = {SKY, MARK}
assigned: list[tuple[str, str, int]] = []  # (kind, name, group), for groups-map.json
sky_off = len(sys.argv) > 3 and sys.argv[3] == "sky-off"
seed = int(sys.argv[4]) if len(sys.argv) > 4 else None  # LuxCore's renderengine.seed, for a replicate


def set_light(props, name, group):
    props.Set(pyluxcore.Property(f"scene.lights.{name}.id", group))
    used.add(group)
    assigned.append(("light", name, group))


def set_material(props, name, group):
    props.Set(pyluxcore.Property(f"scene.materials.{name}.emission.id", group))
    used.add(group)
    assigned.append(("material", name, group))


def light_names(props):
    return [n.rsplit(".", 1)[1] for n in props.GetAllUniqueSubNames("scene.lights")]


def material_names(props):
    return [n.rsplit(".", 1)[1] for n in props.GetAllUniqueSubNames("scene.materials")]


def emits(props, name):
    return props.IsDefined(f"scene.materials.{name}.emission")


def wrap_lights(func_name, pattern, group):
    original = getattr(scene_loader, func_name)

    def wrapper(props, *args, **kwargs):
        result = original(props, *args, **kwargs)
        for name in light_names(props):
            if re.fullmatch(pattern, name):
                set_light(props, name, group)
        return result

    setattr(scene_loader, func_name, wrapper)


def wrap_materials(func_name, pattern, group, props_index):
    original = getattr(scene_loader, func_name)

    def wrapper(*args, **kwargs):
        result = original(*args, **kwargs)
        props = args[props_index]
        for name in material_names(props):
            if re.fullmatch(pattern, name) and emits(props, name):
                set_material(props, name, group)
        return result

    setattr(scene_loader, func_name, wrapper)


# the sun and the sky are separate groups; with "sky-off" neither is in the scene at all (a lamps-only render of the same
# package: its halts, clamp and tone path stay the dusk package's)
original_add_sky = scene_loader._add_sky


def add_sky(props, *args, **kwargs):
    result = original_add_sky(props, *args, **kwargs)
    for name in light_names(props):
        if name in ("sun", "sky2", "skytex"):
            if sky_off:
                for key in list(props.GetAllNames(f"scene.lights.{name}.")):
                    props.Delete(key)
            else:
                set_light(props, name, SUN if name == "sun" else SKY)
    return result


scene_loader._add_sky = add_sky
wrap_lights("_add_point_lights", r"p\d+", POINT)
wrap_lights("_add_ceiling_lights", r"c\d+", CEILING)
wrap_materials("_add_mesh_lights", r"e\d+_\d+", MESHAREA, 0)
wrap_materials("_add_area_lights", r"c\d+", MESHAREA, 1)
wrap_materials("_add_lamps", r"[gb]\d+", GLOW, 1)

original_add_geometry = scene_loader._add_geometry


def add_geometry(scene, props, *args, **kwargs):
    result = original_add_geometry(scene, props, *args, **kwargs)
    for name in material_names(props):
        key = f"scene.materials.{name}.id"
        if props.IsDefined(key) and props.Get(key).GetInt() == UNLIT_ID and emits(props, name):
            set_material(props, name, UNLIT)
    return result


scene_loader._add_geometry = add_geometry

original_build = scene_loader.build_scene
dump = {}


def build_scene(*args, **kwargs):
    scene, stats = original_build(*args, **kwargs)
    # what the finished scene holds: every light with its group, every emitting material with its group
    props = scene.ToProperties()
    lights = {}
    for name in light_names(props):
        key = f"scene.lights.{name}"
        group = props.Get(f"{key}.id").GetInt() if props.IsDefined(f"{key}.id") else 0
        kind = props.Get(f"{key}.type").GetString() if props.IsDefined(f"{key}.type") else "?"
        lights[name] = {"type": kind, "group": group}
    emitters = {}
    for name in material_names(props):
        if emits(props, name):
            key = f"scene.materials.{name}.emission.id"
            emitters[name] = props.Get(key).GetInt() if props.IsDefined(key) else 0
    dump["lights"], dump["emitters"] = lights, emitters
    return scene, stats


scene_loader.build_scene = build_scene
engine.build_scene = build_scene  # the engine imported the name

original_settings = RenderJob._settings


def settings(self, *args, **kwargs):
    properties = original_settings(self, *args, **kwargs)
    top = max(int(n.rsplit(".", 1)[1]) for n in properties.GetAllUniqueSubNames("film.outputs")) + 1
    groups = sorted(used)
    # the renderer's own group-1 output (the sky marker) is there when it has a sky picture; mine are the rest
    declared = set()
    for name in properties.GetAllUniqueSubNames("film.outputs"):
        if properties.Get(name + ".type").GetString() == "RADIANCE_GROUP":
            declared.add(properties.Get(name + ".id").GetInt())
    for group in groups:
        if group in declared:
            continue
        properties.Set(pyluxcore.Property(f"film.outputs.{top}.type", "RADIANCE_GROUP"))
        properties.Set(pyluxcore.Property(f"film.outputs.{top}.id", group))
        properties.Set(pyluxcore.Property(f"film.outputs.{top}.filename", f"group-{group}.exr"))
        top += 1
    # the world position of each pixel's first hit (where the crop's wall is, for the lamps' distances)
    properties.Set(pyluxcore.Property(f"film.outputs.{top}.type", "POSITION"))
    properties.Set(pyluxcore.Property(f"film.outputs.{top}.filename", "position.exr"))
    top += 1
    if seed is not None:
        properties.Set(pyluxcore.Property("renderengine.seed", seed))
    # one OIDN pipeline per group that shows that group only (same guides as the LINEAR pipeline)
    dump["pipelines"] = {}
    for number, group in enumerate(g for g in groups if g != MARK):
        index = PIPE_FIRST + number
        dump["pipelines"][group] = index
        properties.Set(pyluxcore.Property(f"film.imagepipelines.{index}.0.type", "INTEL_OIDN"))
        properties.Set(pyluxcore.Property(f"film.imagepipelines.{index}.0.sharpness", 0.0))
        for other in range(max(groups) + 1):
            prefix = f"film.imagepipelines.{index}.radiancescales.{other}"
            properties.Set(pyluxcore.Property(f"{prefix}.enabled", other == group))
            properties.Set(pyluxcore.Property(f"{prefix}.globalscale", 1.0))
            properties.Set(pyluxcore.Property(f"{prefix}.rgbscale", [1.0, 1.0, 1.0]))
    return properties


RenderJob._settings = settings

original_write_final = RenderJob._write_final


def write_final(self, session, folder, *args, **kwargs):
    result = original_write_final(self, session, folder, *args, **kwargs)
    began = time.monotonic()
    film = session.GetFilm()
    height, width = film.GetHeight(), film.GetWidth()
    out = {}
    buffer = np.empty((height, width, 3), dtype=np.float32)
    film.GetOutputFloat(pyluxcore.FilmOutputType.RGB, buffer)
    out["rgb_raw"] = buffer[::-1].copy()
    film.GetOutputFloat(pyluxcore.FilmOutputType.POSITION, buffer)
    out["position"] = buffer[::-1].copy()
    for group in sorted(used):
        film.GetOutputFloat(pyluxcore.FilmOutputType.RADIANCE_GROUP, buffer, group)
        out[f"g{group}"] = buffer[::-1].copy()
    for group, index in dump["pipelines"].items():
        film.GetOutputFloat(pyluxcore.FilmOutputType.RGB_IMAGEPIPELINE, buffer, index)
        out[f"d{group}"] = buffer[::-1].copy()
    np.savez(Path(folder) / "groups.npz", **out)
    dump["extra_s"] = round(time.monotonic() - began, 3)
    return result


RenderJob._write_final = write_final


def main() -> int:
    json_path = Path(sys.argv[1])
    config = load_config()
    request = RenderRequest(json_path, None, "standard", None, True)  # the comparison run's: --preset standard --measure
    done = RenderJob(request, lambda event: None, config, devices.probe()).run()
    folder = json_path.parent
    (folder / "groups-map.json").write_text(json.dumps({"groups": {str(k): v for k, v in NAMES.items()},
                                                         "used": sorted(used), "assigned": assigned, **dump},
                                                        indent=1), encoding="utf-8")
    print(json.dumps(done), flush=True)
    return 0 if done["type"] == "done" else 1


if __name__ == "__main__":
    sys.exit(main())
