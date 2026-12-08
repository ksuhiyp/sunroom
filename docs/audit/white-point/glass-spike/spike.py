"""GPU spike for P2-9's white point plan (Task 1, 8 Dec 2026, BL-157): how can LuxCore mark the pixels seen through glass?

    python spike.py scene   --device {gpu,cpu} --out FOLDER [--spp 16]
    python spike.py pendant --device {gpu,cpu} --out FOLDER --option {a,a0,b,c} [--spp N]

Run it with the INSTALLED renderer's Python (Windows GPU) or with render-core/.venv (WSL CPU). It uses the renderer as a
library (`sunroom_render`) and changes none of it: `pendant` wraps `scene_loader._add_geometry`, `engine.film_outputs` and
`engine.RenderJob._write_final` in this process only, as the lenses spike did (docs/audit/lenses/gpu-spike/spike.py).

PATHOCL takes one MATERIAL_ID_MASK per film, and the unlit layers hold it (UNLIT_ID 4242); the stop-glass mask is an
OBJECT_ID_MASK (STOP_GLASS_ID 4243; lenses spike D3). The options for the glass of the windows:

- a:  a second OBJECT_ID_MASK, for a new object id GLASS_ID 4244 on every glass object, beside the stop-glass's;
- a0: the same OBJECT_ID_MASK 4244 with no stop-glass mask in the film (a scene with no glowing lamp glass by day);
- b:  one MATERIAL_ID output (each pixel's first-hit material id, a UINT), the glass's material id GLASS_ID compared per
      pixel (a 0/1 mask);
- c:  the glass objects given STOP_GLASS_ID, read by the one OBJECT_ID_MASK the film already has.

`scene` builds one small room in code (a window of two-faced clear glass over a sunlit saturated-green ground, Tiny Flat's
grass mean; an unlit panel; a stop-glass pane; a mirror; a warm lamp) and renders each option at 256 x 192. The truth (which
pixels are glass, stop-glass, mirror, unlit) comes from extra renders where that one object is opaque matte and read
alone by an OBJECT_ID_MASK at index 0, which works on both devices. Prints one JSON line per option.

`pendant` renders Example7's pendant view by day (D2), with the option added, and reports how much of the 8 Dec green
pixels (DIRECT/ALBEDO green chromaticity above 0.40, docs/phase2-log.md 8 Dec) the mask covers at >= 0.5.
"""
import argparse
import gc
import json
import os
import shutil
import sys
import time
from pathlib import Path

import numpy as np
import pyluxcore

from sunroom_render import colorimetry, devices, engine, materials, scene_loader
from sunroom_render.config import load_config

UNLIT_ID = materials.UNLIT_ID  # 4242
STOP_GLASS_ID = materials.STOP_GLASS_ID  # 4243
GLASS_ID = 4244  # the spike's glass id (object id for a/a0, material id for b)
TRUTH_ID = 4250  # the object id of the one object a truth render reads
GREEN = (0.078, 0.135, 0.011)  # Tiny Flat's grass, linear mean (docs/phase2-log.md, 8 Dec)
GREEN_CHROMA = 0.40  # the 8 Dec green pixels: DIRECT/ALBEDO's G / (R + G + B) above this
WIDTH, HEIGHT = 256, 192
OPTIONS = ("a", "a0", "b", "b2", "c")


class Ctx:
    def __init__(self, device: str):
        devices.init_luxcore()
        self.device = device
        self.config = load_config()
        self.probe = devices.probe()
        self.job = engine.RenderJob(engine.RenderRequest(Path("spike"), device, None, None, True), lambda event: None,
                                    self.config, self.probe)
        self.gpu = None if device == "cpu" else self.job._gpu("gpu", [])

    def info(self) -> dict:
        return {"device": self.device, "gpu": None if self.gpu is None else self.gpu[1], "luxcore": pyluxcore.Version(),
                "optix": self.probe.optix, "python": sys.version.split()[0], "platform": sys.platform}


def jsonable(value):
    if isinstance(value, dict):
        return {k: jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(v) for v in value]
    if isinstance(value, (np.floating, np.integer)):
        return value.item()
    if isinstance(value, float):
        return round(value, 6)
    return value


def read(film, kind, index=0, channels=1, uint=False):
    """A film output, top row first."""
    shape = (film.GetHeight(), film.GetWidth()) + ((channels,) if channels > 1 else ())
    buffer = np.zeros(shape, dtype=np.uint32 if uint else np.float32)
    output = getattr(pyluxcore.FilmOutputType, kind)
    (film.GetOutputUInt if uint else film.GetOutputFloat)(output, buffer, index)
    return np.ascontiguousarray(buffer[::-1])


def count_outputs(values) -> int:
    if isinstance(values, pyluxcore.Properties):
        return len(values.GetAllUniqueSubNames("film.outputs"))
    return sum(1 for key in values if key.startswith("film.outputs.") and key.endswith(".type"))


def put(props: pyluxcore.Properties, values: dict) -> pyluxcore.Properties:
    for name, value in values.items():
        props.Set(pyluxcore.Property(name, value))
    return props


def extra_outputs(option: str, first: int, folder: Path) -> dict:
    """The film outputs option `option` adds after the job's own `first` ones."""
    kinds = {"a": [("OBJECT_ID_MASK", GLASS_ID)], "a0": [("OBJECT_ID_MASK", GLASS_ID)], "b": [("MATERIAL_ID", None)],
             "b2": [("OBJECT_ID", None)], "c": []}[option]
    values = {}
    for number, (kind, ident) in enumerate(kinds, first):
        values[f"film.outputs.{number}.type"] = kind
        # an id image (MATERIAL_ID, OBJECT_ID) can only be saved in a non-HDR format: LuxCore refuses .exr for it
        suffix = "png" if kind in ("MATERIAL_ID", "OBJECT_ID") else "exr"
        values[f"film.outputs.{number}.filename"] = str(Path(folder) / f"spike-{number}.{suffix}")
        if ident is not None:
            values[f"film.outputs.{number}.id"] = ident
    return values


def read_glass(film, option: str, stop_in_film: bool) -> tuple[np.ndarray, np.ndarray | None]:
    """(the glass mask, the stop-glass mask or None) of a film with option `option`'s outputs."""
    if option == "a":
        return read(film, "OBJECT_ID_MASK", 1 if stop_in_film else 0), read(film, "OBJECT_ID_MASK", 0) if stop_in_film else None
    if option == "a0":
        return read(film, "OBJECT_ID_MASK", 0), None
    if option in ("b", "b2"):
        ids = read(film, "MATERIAL_ID" if option == "b" else "OBJECT_ID", 0, uint=True)
        return (ids == GLASS_ID).astype(np.float32), read(film, "OBJECT_ID_MASK", 0) if stop_in_film else None
    stop = read(film, "OBJECT_ID_MASK", 0)  # c: glass and stop-glass under one id
    return stop, stop


def run(ctx: Ctx, scene, props: pyluxcore.Properties, reader, timeout_s=600):
    config = pyluxcore.RenderConfig(props, scene)
    session = pyluxcore.RenderSession(config)
    began = time.monotonic()
    session.Start()
    while True:
        time.sleep(0.05)
        session.UpdateStats()
        if session.HasDone() or time.monotonic() - began > timeout_s:
            break
    session.Stop()
    data = reader(session.GetFilm())
    del session, config
    gc.collect()
    return data


# ------------------------------------------------------------------------------------------------------------- the scene
def quad(scene, values, name, corners, material, object_id=None):
    scene.DefineMesh(name, corners, [(0, 1, 2), (0, 2, 3)], None, None, None, None)
    values |= {f"scene.objects.{name}.shape": name, f"scene.objects.{name}.material": material}
    if object_id is not None:
        values[f"scene.objects.{name}.id"] = object_id


PANE = {"pane": "box"}  # --pane: box (outward normals, as an exported thin box), single (the front face only), inward


def two_faced(scene, values, name, x0, x1, z0, z1, y, material, object_id=None):
    """A pane at y whose front face looks toward -y (the camera's side) and a back face 1 cm behind it looking +y: a thin
    box's two big sides with outward normals (`--pane box`); `single` drops the back face, `inward` turns both round."""
    front = [(x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1)]
    back = [(x0, y + 0.01, z0), (x0, y + 0.01, z1), (x1, y + 0.01, z1), (x1, y + 0.01, z0)]
    if PANE["pane"] == "inward":
        front, back = front[::-1], back[::-1]
    quad(scene, values, f"{name}f", front, material, object_id)
    if PANE["pane"] != "single":
        quad(scene, values, f"{name}b", back, material, object_id)


def spike_scene(option: str | None, truth: str | None = None) -> pyluxcore.Scene:
    """The room. `option` sets the glass's id as that option needs; `truth` ("glass", "stop", "mirror", "unlit") makes
    that object opaque matte with TRUTH_ID, so an OBJECT_ID_MASK at index 0 reads exactly where it is."""
    scene, values = pyluxcore.Scene(), {}
    values |= {"scene.materials.wall.type": "matte", "scene.materials.wall.kd": [0.8, 0.8, 0.8],
               "scene.materials.grass.type": "matte", "scene.materials.grass.kd": list(GREEN),
               "scene.materials.truth.type": "matte", "scene.materials.truth.kd": [0.5, 0.5, 0.5]}
    glass_mat = {"pbrMetallicRoughness": {"baseColorFactor": [0.82, 0.82, 0.82, 1.0]},
                 "extensions": {"KHR_materials_transmission": {"transmissionFactor": 1.0}}}
    values |= materials.material_props("glass", glass_mat, {}, load_config().tunables)
    values |= materials.stop_glass_props("stopglass", [0.9, 0.9, 0.9], [0.9, 0.9, 0.9])
    values |= materials.material_props("mirror", {"pbrMetallicRoughness": {"baseColorFactor": [0.9, 0.9, 0.9, 1]},
                                                  "extras": {"sh3d": {"kind": "mirror"}}}, {}, load_config().tunables)
    values |= {"scene.materials.unlit.type": "matte", "scene.materials.unlit.kd": [0.0] * 3,
               "scene.materials.unlit.emission": [0.2, 0.4, 0.9], "scene.materials.unlit.emission.gain": [materials.UNLIT_GAIN] * 3,
               "scene.materials.unlit.id": UNLIT_ID}
    if option == "b":
        values["scene.materials.glass.id"] = GLASS_ID
    # the room: 6 x 6 x 3 m, the far wall (y = 3) with a window x -1.5..1.5, z 0.3..2.5
    quad(scene, values, "floor", [(-3, -3, 0), (3, -3, 0), (3, 3, 0), (-3, 3, 0)], "wall")
    quad(scene, values, "ceil", [(-3, -3, 3), (-3, 3, 3), (3, 3, 3), (3, -3, 3)], "wall")
    quad(scene, values, "back", [(-3, -3, 0), (-3, -3, 3), (3, -3, 3), (3, -3, 0)], "wall")
    quad(scene, values, "left", [(-3, -3, 0), (-3, 3, 0), (-3, 3, 3), (-3, -3, 3)], "wall")
    quad(scene, values, "right", [(3, -3, 0), (3, -3, 3), (3, 3, 3), (3, 3, 0)], "wall")
    for name, (x0, x1, z0, z1) in {"fl": (-3, -1.5, 0, 3), "fr": (1.5, 3, 0, 3), "fb": (-1.5, 1.5, 0, 0.3),
                                    "ft": (-1.5, 1.5, 2.5, 3)}.items():
        quad(scene, values, name, [(x0, 3, z0), (x1, 3, z0), (x1, 3, z1), (x0, 3, z1)], "wall")
    glass_id = {"a": GLASS_ID, "a0": GLASS_ID, "b2": GLASS_ID, "c": STOP_GLASS_ID}.get(option)
    two_faced(scene, values, "win", -1.5, 1.5, 0.3, 2.5, 2.995, "truth" if truth == "glass" else "glass",
              TRUTH_ID if truth == "glass" else glass_id)
    # outside: the lawn
    quad(scene, values, "lawn", [(-60, 3.02, 0), (60, 3.02, 0), (60, 80, 0), (-60, 80, 0)], "grass")
    # inside: an unlit panel, a stop-glass pane and a mirror on the far wall, either side of the window
    quad(scene, values, "panel", [(1.7, 2.98, 0.6), (2.6, 2.98, 0.6), (2.6, 2.98, 1.5), (1.7, 2.98, 1.5)],
         "truth" if truth == "unlit" else "unlit", TRUTH_ID if truth == "unlit" else None)
    two_faced(scene, values, "stop", -2.6, -1.7, 1.4, 2.3, 2.7, "truth" if truth == "stop" else "stopglass",
              TRUTH_ID if truth == "stop" else (STOP_GLASS_ID if option != "a0" else None))
    quad(scene, values, "mirror", [(-2.6, 2.98, 0.3), (-1.7, 2.98, 0.3), (-1.7, 2.98, 1.2), (-2.6, 2.98, 1.2)],
         "truth" if truth == "mirror" else "mirror", TRUTH_ID if truth == "mirror" else None)
    # the camera, the sun and its sky, and a warm lamp in the room
    values |= {"scene.camera.type": "perspective", "scene.camera.lookat.orig": [0.0, -2.0, 1.4],
               "scene.camera.lookat.target": [0.0, 3.0, 1.2], "scene.camera.up": [0.0, 0.0, 1.0],
               "scene.camera.fieldofview": 70.0,
               "scene.lights.sun.type": "sun", "scene.lights.sun.dir": [0.3, 1.0, 1.2], "scene.lights.sun.turbidity": 2.2,
               "scene.lights.sky.type": "sky2", "scene.lights.sky.dir": [0.3, 1.0, 1.2], "scene.lights.sky.turbidity": 2.2,
               "scene.lights.lamp.type": "sphere", "scene.lights.lamp.position": [0.0, 0.0, 2.6],
               "scene.lights.lamp.radius": 0.05, "scene.lights.lamp.color": [1.0, 0.75, 0.5],
               "scene.lights.lamp.normalizebycolor": False, "scene.lights.lamp.power": 200.0,
               "scene.lights.lamp.efficency": 17.0}
    scene.Parse(put(pyluxcore.Properties(), values))
    return scene


def settings(ctx: Ctx, folder: Path, spp: int, unlit: bool, stop: bool, option: str | None) -> pyluxcore.Properties:
    """The engine's own settings for this film (`RenderJob._settings`), unlit outputs as a scene with unlit materials has
    them, the stop-glass OBJECT_ID_MASK when `stop`, then the option's outputs."""
    base = ctx.job._settings(folder, WIDTH, HEIGHT, engine._Halts(spp, None, 8), ctx.gpu, False, unlit, True, False)
    first = count_outputs(base)
    if stop:
        put(base, {f"film.outputs.{first}.type": "OBJECT_ID_MASK", f"film.outputs.{first}.id": STOP_GLASS_ID,
                   f"film.outputs.{first}.filename": str(folder / "stop-mask.exr")})
        first += 1
    if option:
        put(base, extra_outputs(option, first, folder))
    return base


def truth(ctx: Ctx, folder: Path, which: str) -> np.ndarray:
    values = settings(ctx, folder, 4, False, False, None)
    first = count_outputs(values)
    put(values, {f"film.outputs.{first}.type": "OBJECT_ID_MASK", f"film.outputs.{first}.id": TRUTH_ID,
               f"film.outputs.{first}.filename": str(folder / "truth.exr")})
    return run(ctx, spike_scene(None, which), values, lambda film: read(film, "OBJECT_ID_MASK", 0))


def region_means(mask: np.ndarray, inside: np.ndarray, outside: np.ndarray) -> dict:
    return {"inside": float(mask[inside].mean()) if inside.any() else None,
            "outside": float(mask[outside].mean()) if outside.any() else None,
            "inside_ge_half": float((mask[inside] >= 0.5).mean()) if inside.any() else None,
            "outside_ge_half": float((mask[outside] >= 0.5).mean()) if outside.any() else None}


def ratio_duv(direct: np.ndarray, albedo: np.ndarray, where: np.ndarray) -> dict:
    """W_d's way on `where`: sum of DIRECT over sum of ALBEDO (a light's colour), its CCT and Duv, and the share of
    `where` whose own DIRECT/ALBEDO is green (the 8 Dec green pixels)."""
    usable = where & (albedo.sum(-1) > 1e-4) & (direct.sum(-1) > 0)
    if not usable.any():
        return {"pixels": 0}
    light = direct[usable].sum(0) / np.maximum(albedo[usable].sum(0), 1e-9)
    cct, duv = colorimetry.cct_duv(light)
    ratio = direct[usable] / np.maximum(albedo[usable], 1e-9)
    green = ratio[:, 1] / np.maximum(ratio.sum(-1), 1e-9) > GREEN_CHROMA
    return {"pixels": int(usable.sum()), "cct": float(cct), "duv": float(duv), "green_share": float(green.mean())}


def cmd_scene(ctx: Ctx, out: Path, spp: int | None) -> None:
    spp = spp or 16
    work = out / f"scene-{ctx.device}-{PANE['pane']}"
    work.mkdir(parents=True, exist_ok=True)
    truths = {which: truth(ctx, work, which) for which in ("glass", "stop", "mirror", "unlit")}
    inside = {which: t >= 0.99 for which, t in truths.items()}
    edge = np.zeros((HEIGHT, WIDTH), dtype=bool)
    for t in truths.values():
        edge |= (t > 0.01) & (t < 0.99)
    rows = []
    np.savez(work / "truth.npz", **truths)
    for option in OPTIONS:
        stop = option != "a0"  # c reads the one mask, glass and stop-glass together; a0 has none
        row = {"option": option, "device": ctx.device, "pane": PANE["pane"], "spp": spp}
        try:
            values = settings(ctx, work, spp, True, stop, option)

            def reader(film, option=option, stop=stop):
                glass, stopmask = read_glass(film, option, stop)
                unlit_mask, unlit_colour = engine.read_unlit_layers(film)
                light = engine.read_light_layers(film)
                return glass, stopmask, unlit_mask, light
            glass, stopmask, unlit_mask, light = run(ctx, spike_scene(option), values, reader)
        except Exception as error:
            row |= {"accepted": False, "error": f"{type(error).__name__}: {error}"}
            print(json.dumps(jsonable(row)), flush=True)
            rows.append(row)
            continue
        elsewhere = ~inside["glass"] & ~edge
        if option == "c":
            elsewhere &= ~inside["stop"]
        row |= {"accepted": True, "glass_mask": region_means(glass, inside["glass"], elsewhere),
                "glass_mask_on_stop_glass": float(glass[inside["stop"]].mean()),
                "glass_mask_on_mirror": float(glass[inside["mirror"]].mean()),
                "stop_mask": None if stopmask is None else region_means(stopmask, inside["stop"], ~inside["stop"] & ~inside["glass"] & ~edge),
                "unlit_mask_on_panel": float(unlit_mask[inside["unlit"]].mean()),
                "unlit_mask_elsewhere": float(unlit_mask[~inside["unlit"] & ~edge].mean())}
        if option == "a":  # D2/D3 on the spike scene, once
            walls = ~edge & ~inside["glass"] & ~inside["stop"] & ~inside["mirror"] & ~inside["unlit"]
            row["w_d"] = {"glass": ratio_duv(light.direct, light.albedo, inside["glass"]),
                          "mirror": ratio_duv(light.direct, light.albedo, inside["mirror"]),
                          "walls": ratio_duv(light.direct, light.albedo, walls),
                          "all_but_glass": ratio_duv(light.direct, light.albedo, ~edge & ~inside["glass"]),
                          "all": ratio_duv(light.direct, light.albedo, ~edge)}
            np.savez(work / "layers-a.npz", glass=glass, direct=light.direct, albedo=light.albedo, unlit=unlit_mask)
        print(json.dumps(jsonable(row)), flush=True)
        rows.append(row)
    (out / f"scene-{ctx.device}-{PANE['pane']}.json").write_text(json.dumps(jsonable({"info": ctx.info(), "rows": rows}), indent=1))


# ------------------------------------------------------------------------------------------------------------ the pendant
def compare_root() -> Path:
    if os.environ.get("SPIKE_COMPARE"):
        return Path(os.environ["SPIKE_COMPARE"])
    if os.name == "nt":
        return Path(os.environ["LOCALAPPDATA"]) / "Sunroom" / "compare"
    roots = sorted(Path("/mnt/c/Users").glob("*/AppData/Local/Sunroom/compare"))
    if not roots:
        raise SystemExit("no Sunroom compare folder found: set SPIKE_COMPARE")
    return roots[0]


PENDANT = Path("settings-20261206-211743") / "packages" / "example7-pendant-day"


def cmd_pendant(ctx: Ctx, out: Path, spp: int | None, option: str) -> None:
    src = compare_root() / PENDANT
    dst = out / f"pendant-{option}-{ctx.device}"
    dst.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src / "scene.glb", dst / "scene.glb")
    document = json.loads((src / "scene.sh3d_render.json").read_text(encoding="utf-8"))
    if spp:
        document["quality"]["haltSamples"] = spp
        document["quality"]["haltTime_s"] = 3600.0
    package = dst / "scene.sh3d_render.json"
    package.write_text(json.dumps(document), encoding="utf-8")

    o_geometry, o_outputs, o_final = scene_loader._add_geometry, engine.film_outputs, engine.RenderJob._write_final
    capture: dict = {"glass_objects": 0}
    state = {"behind_glass": False}

    def add_geometry(scene, props, *args, **kwargs):
        result = o_geometry(scene, props, *args, **kwargs)
        glassy = {name for name in props.GetAllUniqueSubNames("scene.materials")
                  if props.Get(f"{name}.type").GetString() in ("archglass", "glass")}
        for name in glassy:
            if option == "b":
                props.Set(pyluxcore.Property(f"{name}.id", GLASS_ID))
        for obj in props.GetAllUniqueSubNames("scene.objects"):
            if props.IsDefined(f"{obj}.material") and f"scene.materials.{props.Get(f'{obj}.material').GetString()}" in glassy:
                capture["glass_objects"] += 1
                if option != "b":  # a, a0, b2: the object's id; c: the stop-glass's
                    props.Set(pyluxcore.Property(f"{obj}.id", STOP_GLASS_ID if option == "c" else GLASS_ID))
        return result

    def film_outputs(folder, denoise, unlit, sky, behind_glass=False):
        values = o_outputs(folder, denoise, unlit, sky, behind_glass)
        state["behind_glass"] = behind_glass
        state["unlit"] = unlit
        if option == "c" and not behind_glass:  # c needs the one OBJECT_ID_MASK; add it when the job has none
            first = count_outputs(values)
            values |= {f"film.outputs.{first}.type": "OBJECT_ID_MASK", f"film.outputs.{first}.id": STOP_GLASS_ID,
                       f"film.outputs.{first}.filename": str(Path(folder) / "stop-mask.exr")}
        return values | extra_outputs(option, count_outputs(values), folder)

    def write_final(self, session, *args, **kwargs):
        film = session.GetFilm()
        light = engine.read_light_layers(film)
        stop_in_film = state["behind_glass"]
        if option == "c":
            glass = read(film, "OBJECT_ID_MASK", 0)
        elif option in ("a", "a0"):
            glass = read(film, "OBJECT_ID_MASK", 1 if stop_in_film else 0)
        else:
            ids = read(film, "MATERIAL_ID" if option == "b" else "OBJECT_ID", 0, uint=True)
            glass = (ids == GLASS_ID).astype(np.float32)
        capture.update(direct=light.direct, albedo=light.albedo, glass=glass)
        return o_final(self, session, *args, **kwargs)

    scene_loader._add_geometry, engine.film_outputs, engine.RenderJob._write_final = add_geometry, film_outputs, write_final
    try:
        events: list[dict] = []
        job = engine.RenderJob(engine.RenderRequest(package, ctx.device, None, None, True), events.append, ctx.config, ctx.probe)
        done = job.run()
    finally:
        scene_loader._add_geometry, engine.film_outputs, engine.RenderJob._write_final = o_geometry, o_outputs, o_final
    figures = {"info": ctx.info(), "option": option, "package": str(package), "behind_glass": state["behind_glass"],
               "unlit": state.get("unlit"), "glass_objects": capture["glass_objects"],
               "done": {k: done.get(k) for k in ("type", "device", "samples", "times", "vramPeakMB", "code", "message")}}
    if "glass" in capture:
        direct, albedo, glass = capture["direct"], capture["albedo"], capture["glass"]
        usable = (albedo.sum(-1) > 1e-4) & (direct.sum(-1) > 0)
        ratio = direct / np.maximum(albedo, 1e-9)
        green = usable & (ratio[..., 1] / np.maximum(ratio.sum(-1), 1e-9) > GREEN_CHROMA)
        figures["green_pixels"] = int(green.sum())
        figures["green_covered_share"] = float((glass[green] >= 0.5).mean()) if green.any() else None
        figures["glass_pixels_ge_half"] = int((glass >= 0.5).sum())
        figures["glass_share_of_frame"] = float((glass >= 0.5).mean())
        figures["green_share_of_glass"] = float(green[glass >= 0.5].mean()) if (glass >= 0.5).any() else None
        figures["w_d"] = {"all": ratio_duv(direct, albedo, np.ones(glass.shape, bool)),
                          "without_glass": ratio_duv(direct, albedo, glass < 0.5)}
        np.savez(dst / "spike-layers.npz", glass=glass, green=green, direct=direct, albedo=albedo)
    (out / f"pendant-{option}-{ctx.device}.json").write_text(json.dumps(jsonable(figures), indent=1))
    print(json.dumps(jsonable(figures)), flush=True)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("sub", choices=("scene", "pendant"))
    parser.add_argument("--device", choices=("gpu", "cpu"), required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--spp", type=int, default=None)
    parser.add_argument("--option", choices=OPTIONS, default="a")
    parser.add_argument("--pane", choices=("box", "single", "inward"), default="box")
    args = parser.parse_args(argv)
    PANE["pane"] = args.pane
    ctx = Ctx(args.device)
    args.out.mkdir(parents=True, exist_ok=True)
    began = time.monotonic()
    if args.sub == "scene":
        cmd_scene(ctx, args.out, args.spp)
    else:
        cmd_pendant(ctx, args.out, args.spp, args.option)
    print(f"{args.sub}: {time.monotonic() - began:.1f} s", flush=True)
    sys.stdout.flush()
    os._exit(0)  # pyluxcore can crash while the interpreter tears its objects down; the results are written


if __name__ == "__main__":
    sys.exit(main())
