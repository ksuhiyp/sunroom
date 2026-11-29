"""GPU spike for P2-7 (Task 1, 29 Nov 2026): does the plan's design work on PATHOCL, before Tasks 2-6 build it?

    python spike.py {probe,pendant,environment,dof,denoise,cost} --device {gpu,cpu} --out FOLDER [--spp N]

Run it with the INSTALLED renderer's Python (Windows GPU) or with render-core/.venv (WSL CPU). It uses the renderer
as a library (`sunroom_render`), monkeypatches `materials.stop_glass_props`, `materials.camera_glow_props` and
`scene_loader._add_sky_texture` (never editing them) to add the plan's `.id` 4243, `.emission.id` 3 and `skymark2`, and
reads extra film outputs through a patched `engine.film_outputs`. Each subcommand writes `<out>/<sub>.json` (the
figures) and `<out>/<sub>.npz` (its arrays). Nothing here is part of the renderer. The settings are the engine's own
(`RenderJob._settings`: PATHOCL with `devices.cuda_selection`, OptiX, Sobol, bucket size 1; PATHCPU for --device cpu).
"""
import argparse
import gc
import json
import math
import os
import shutil
import sys
import time
from pathlib import Path

import numpy as np
import pyluxcore
from PIL import Image

from sunroom_render import devices, engine, lamps, materials, scene_loader
from sunroom_render.config import load_config

# The plan's numbers (plan context, "Choices"): the second marker's group, the stop-glass id, the glow's group
STOP_GLASS_ID = 4243
SKY2_GROUP = 2
GLOW_GROUP = 3
MARK = scene_loader.SKY_MARKER_RADIANCE  # 1e-4: a marker's group over this is the share of camera paths that reach it
UNLIT_ID = materials.UNLIT_ID
PREVIEW, LINEAR = engine.PREVIEW, engine.LINEAR
# "Where the shade differs" between Plan 6's glow-on and glow-off PNGs: a channel more than this many codes apart. 29 gives
# Plan 6's 3,694 pixels with the painted sky behind them (7,455 differing against its 7,431); `final.png` of two
# independent renders differs in almost every pixel by noise
DIFFER_CODES = 29
PREV_RUN = "20261127-041543"  # PREV: Plan 6's comparison run; PENDANT is its plan6-sky-behind-glass folder
SKYMARK2 = {
    "scene.lights.skymark2.type": "constantinfinite",
    "scene.lights.skymark2.color": [MARK] * 3,
    "scene.lights.skymark2.id": SKY2_GROUP,
    "scene.lights.skymark2.importance": 0.0,
    "scene.lights.skymark2.visibility.indirect.diffuse.enable": False,
    "scene.lights.skymark2.visibility.indirect.glossy.enable": False,
    "scene.lights.skymark2.visibility.indirect.specular.enable": True,
}
# The plan's four extra outputs for the day scene with stop-glass: m2, G, the stop-glass mask, IST (+ ALPHA for D1's fallback)
# PATHOCL supports only one MATERIAL_ID_MASK (and one OBJECT_ID_MASK, BY_MATERIAL_ID, BY_OBJECT_ID), so the stop-glass mask is
# an OBJECT_ID_MASK beside the unlit MATERIAL_ID_MASK 4242 (spike D3); `read_layers` reads it at index 0
PLAN_OUTPUTS = [("RADIANCE_GROUP", SKY2_GROUP), ("RADIANCE_GROUP", GLOW_GROUP), ("OBJECT_ID_MASK", STOP_GLASS_ID),
                ("INDIRECT_SPECULAR_TRANSMIT", None)]

STATE = {"wrappers": False, "extras": [], "capture": None, "no_clamp": False}  # what the installed patches do


# --------------------------------------------------------------------------------------------------------------- patches
def install_patches() -> None:
    """Wraps, once, the renderer's functions the plan changes. With STATE["wrappers"] false they behave as the originals."""
    o_stop, o_glow, o_sky = materials.stop_glass_props, materials.camera_glow_props, scene_loader._add_sky_texture
    o_outputs, o_final, o_clamp = engine.film_outputs, engine.RenderJob._write_final, engine.radiance_clamp

    def radiance_clamp(tunables, sun):
        # CPU finding (29 Nov): path.clamping.variance.maxvalue > 0 with an INDIRECT_SPECULAR_TRANSMIT output segfaults
        # PATHCPU at Start(); --no-clamp (or a CPU run reading IST) renders without it
        return 0.0 if STATE["no_clamp"] else o_clamp(tunables, sun)

    def stop_glass_props(name, kt, shadow):
        values = o_stop(name, kt, shadow)
        # the material's id (the plan's) and, for PATHOCL's one-mask-per-type limit, the object's (the loader's object and
        # material share one name, `_add_lamps`)
        return values | {f"scene.materials.{name}.id": STOP_GLASS_ID,
                         f"scene.objects.{name}.id": STOP_GLASS_ID} if STATE["wrappers"] else values

    def camera_glow_props(name, colour, power_W, efficacy, both_sides):
        values = o_glow(name, colour, power_W, efficacy, both_sides)
        return values | {f"scene.materials.{name}.emission.id": GLOW_GROUP} if STATE["wrappers"] else values

    def add_sky_texture(props, texture, elevation, *rest):
        drawn = o_sky(props, texture, elevation, *rest)
        if drawn and elevation is not None and STATE["wrappers"]:  # a day scene with a sky picture
            scene_loader._set(props, SKYMARK2)
        return drawn

    def film_outputs(folder, denoise, unlit, sky):
        values = o_outputs(folder, denoise, unlit, sky)
        first = sum(1 for key in values if key.startswith("film.outputs.") and key.endswith(".type"))
        for number, (kind, ident) in enumerate(STATE["extras"], first):
            values[f"film.outputs.{number}.type"] = kind
            values[f"film.outputs.{number}.filename"] = str(Path(folder) / f"spike-{number}.exr")
            if ident is not None:
                values[f"film.outputs.{number}.id"] = ident
        return values

    def write_final(self, session, *args, **kwargs):
        if STATE["capture"] is not None:  # the job's own film, read before it is denoised
            STATE["capture"].update(read_layers(session.GetFilm(), unlit=self._unlit))
        return o_final(self, session, *args, **kwargs)

    materials.stop_glass_props = scene_loader.stop_glass_props = stop_glass_props
    materials.camera_glow_props = scene_loader.camera_glow_props = camera_glow_props
    scene_loader._add_sky_texture = add_sky_texture
    engine.film_outputs = film_outputs
    engine.radiance_clamp = radiance_clamp
    engine.RenderJob._write_final = write_final


# ---------------------------------------------------------------------------------------------------------------- basics
class Ctx:
    """The engine's own configuration and probe, and a job object whose `_settings` the spike uses for every session."""

    def __init__(self, device: str):
        devices.init_luxcore()
        self.device = device
        self.config = load_config()
        self.probe = devices.probe()
        self.job = engine.RenderJob(engine.RenderRequest(Path("spike"), device, None, None, True), lambda event: None,
                                    self.config, self.probe)
        self.gpu = None if device == "cpu" else self.job._gpu("gpu", [])
        self.efficacy = float(self.config.tunables["lightUnits"]["luminousEfficacy_lm_per_W"])

    def settings(self, folder, width, height, spp, depth=8, denoise=False, unlit=False, sun=True, sky=False, **more):
        values = self.job._settings(Path(folder), width, height, engine._Halts(spp, None, depth), self.gpu, denoise, unlit,
                                    sun, sky)
        for name, value in more.items():
            values.Set(pyluxcore.Property(name.replace("__", "."), value))
        return values

    def info(self) -> dict:
        return {"device": self.device, "no_clamp": STATE["no_clamp"], "gpu": None if self.gpu is None else self.gpu[1], "luxcore": pyluxcore.Version(),
                "optix": self.probe.optix, "python": sys.version.split()[0], "platform": sys.platform}


def read(film, kind, index=None, channels=3, flip=True):
    """A film output as float32, (h, w, channels) or (h, w); top row first when `flip` (LuxCore's rows run bottom-up)."""
    height, width = film.GetHeight(), film.GetWidth()
    buffer = np.zeros((height, width, channels) if channels > 1 else (height, width), dtype=np.float32)
    output = getattr(pyluxcore.FilmOutputType, kind)
    if index is None:
        film.GetOutputFloat(output, buffer)
    else:
        film.GetOutputFloat(output, buffer, index)
    return np.ascontiguousarray(buffer[::-1] if flip else buffer)


def read_layers(film, unlit: bool) -> dict:
    """The layers the plan reads, from a film built with `PLAN_OUTPUTS` + ALPHA: what a day job with stop-glass has."""
    layers = {"rgb": read(film, "RGB"), "emission": read(film, "EMISSION"), "g1": read(film, "RADIANCE_GROUP", 1),
              "g2": read(film, "RADIANCE_GROUP", SKY2_GROUP), "g3": read(film, "RADIANCE_GROUP", GLOW_GROUP),
              "ist": read(film, "INDIRECT_SPECULAR_TRANSMIT"), "stop_mask": read(film, "OBJECT_ID_MASK", 0, 1)}
    try:
        layers["alpha"] = read(film, "ALPHA", None, 1)
    except Exception as error:  # a figure, not a failure
        layers["alpha_error"] = np.array(f"{type(error).__name__}: {error}")
    if unlit:
        layers["unlit_mask"] = read(film, "MATERIAL_ID_MASK", 0, 1)
    return layers


def run_session(ctx: Ctx, scene, settings, reader, timeout_s=1800):
    """Renders `settings` of `scene` to its halt, then calls reader(film, session) with the stopped session. Returns
    (what the reader returned, {render_s, vram_peak_mb, vram_idle_mb, samples})."""
    vram = engine._VramPeak() if ctx.gpu else None
    idle = devices.vram_used_mb() if ctx.gpu else None
    try:
        config = pyluxcore.RenderConfig(settings, scene)
        session = pyluxcore.RenderSession(config)
        began = time.monotonic()
        session.Start()
        since = time.monotonic()
        while True:
            time.sleep(0.05)
            session.UpdateStats()
            if session.HasDone() or time.monotonic() - since > timeout_s:
                break
        session.Stop()
        render_s = time.monotonic() - began
        samples = session.GetStats().Get("stats.renderengine.pass").GetInt()
        data = reader(session.GetFilm(), session)
    except BaseException:
        if vram:
            vram.stop()
        raise
    peak = vram.finish() if vram else None
    stats = {"render_s": round(render_s, 3), "vram_peak_mb": peak, "vram_idle_mb": idle, "samples": samples}
    del session, config
    gc.collect()
    return data, stats


def luminance(image):
    return 0.2126 * image[..., 0] + 0.7152 * image[..., 1] + 0.0722 * image[..., 2]


def white_image(path: Path) -> Path:
    Image.new("RGB", scene_loader.GLOW_MAP_SIZE, (255, 255, 255)).save(path)
    return path


def jsonable(value):
    if isinstance(value, dict):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    if isinstance(value, np.ndarray):
        return jsonable(value.tolist()) if value.size <= 64 else f"<array {value.shape}>"
    if isinstance(value, (np.floating, float)):
        return None if not math.isfinite(float(value)) else round(float(value), 6)
    if isinstance(value, (np.integer, np.bool_)):
        return value.item()
    return value


def finish(out: Path, sub: str, figures: dict, arrays: dict) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{sub}.json").write_text(json.dumps(jsonable(figures), indent=1), encoding="utf-8")
    if arrays:
        np.savez_compressed(out / f"{sub}.npz", **{k: np.asarray(v) for k, v in arrays.items() if v is not None})
    print(json.dumps(jsonable(figures), indent=1))


# --------------------------------------------------------------------------------------------------------- 1. the probe
PROBE_W, PROBE_H = 280, 140
PROBE_Y = 2.0  # the plane of the probe's quads


def quad(x0, x1, y, z0, z1):
    return [(x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1)], [(0, 1, 2), (0, 2, 3)]


def probe_pixels(x, z, y=PROBE_Y):
    """(column, row) of the point (x, y, z) for the probe's pinhole (fov 100 across the width), row 0 at the top."""
    t = math.tan(math.radians(50))
    return PROBE_W / 2 * (1 + x / y / t), PROBE_H / 2 * (1 - z / y / (t * PROBE_H / PROBE_W))


def probe_region(x0, x1, z0, z1):
    (c0, r1), (c1, r0) = probe_pixels(x0, z0), probe_pixels(x1, z1)
    return (slice(int(math.ceil(r0)), int(math.floor(r1))), slice(int(math.ceil(c0)), int(math.floor(c1))))


# regions: (x0, x1, z0, z1) on the plane y = 2, away from every edge
PROBE_REGIONS = {
    "stop-glass": (-2.25, -1.75, 0.15, 0.85), "band": (-1.4, -1.1, 0.2, 0.8), "bulb": (-0.82, -0.68, 0.35, 0.49),
    "open sky": (-0.1, 0.5, 0.15, 0.85), "mirror": (0.75, 1.25, 0.15, 0.85), "panel": (1.65, 2.15, 0.15, 0.85),
    "floor": (-1.5, 1.5, -0.9, -0.6),
}


def probe_scene(ctx: Ctx, work: Path, bulb_glow: bool, with_marker2: bool = True):
    """stopglass_probe.py's scene (stop-glass kt 0.6 before open sky, a mirror, a floor) plus a glowing stop-glass band
    with a glass bulb behind it (specular visibility, as `_add_lamps` draws an inner glow), an unlit panel (4242) and
    `skymark2`; the materials come from the (patched) functions the loader calls."""
    both = white_image(work / "glow-both-sides.png")
    scene, props = pyluxcore.Scene(), pyluxcore.Properties()
    values = {
        "scene.lights.sky.type": "sky2", "scene.lights.sky.dir": [0.3, 0.2, 0.9], "scene.lights.sky.turbidity": 3.0,
        "scene.lights.skymark.type": "constantinfinite", "scene.lights.skymark.color": [MARK] * 3,
        "scene.lights.skymark.id": 1, "scene.lights.skymark.importance": 0.0,
        **{f"scene.lights.skymark.visibility.indirect.{k}.enable": False for k in ("diffuse", "glossy", "specular")},
        "scene.materials.mir.type": "mirror", "scene.materials.mir.kr": [0.9] * 3,
        "scene.materials.floor.type": "matte", "scene.materials.floor.kd": [0.8] * 3,
        "scene.materials.panel.type": "matte", "scene.materials.panel.kd": [0.0] * 3,
        "scene.materials.panel.emission": [0.9, 0.5, 0.2], "scene.materials.panel.emission.gain": [materials.UNLIT_GAIN] * 3,
        "scene.materials.panel.id": UNLIT_ID,
    }
    values |= materials.stop_glass_props("stop", [0.6] * 3, [0.6] * 3)
    values |= materials.stop_glass_props("band", [0.6] * 3, [0.6] * 3)
    values |= materials.camera_glow_props("band", [1.0, 0.8, 0.5], 600.0, ctx.efficacy, both)
    if bulb_glow:
        values |= materials.bulb_props("bulb", [1.0, 0.9, 0.7], 300.0, ctx.efficacy, both)
        values["scene.materials.bulb.visibility.indirect.specular.enable"] = True  # an inner glow
    else:
        values |= materials.stop_glass_props("bulb", [1.0] * 3, [1.0] * 3)
    if with_marker2:
        values |= SKYMARK2
    shapes = {"stop": quad(-2.35, -1.6, PROBE_Y, -0.2, 1.0), "band": quad(-1.5, -0.3, PROBE_Y, 0.1, 0.9),
              "mir": quad(0.6, 1.4, PROBE_Y, -0.2, 1.0), "panel": quad(1.5, 2.3, PROBE_Y, -0.2, 1.0),
              "floor": ([(-30, 0, -1), (30, 0, -1), (30, 30, -1), (-30, 30, -1)], [(0, 1, 2), (0, 2, 3)])}
    for name, (vertices, faces) in shapes.items():
        scene.DefineMesh(name, vertices, faces, None, None, None, None)
        values |= {f"scene.objects.{name}.shape": name, f"scene.objects.{name}.material": name}
    positions, indices = lamps.icosphere((-0.9, 2.4, 0.5), 0.2, 2)
    scene.DefineMesh("bulb", scene_loader._rows(positions), scene_loader._rows(indices), None, None, None, None)
    values |= {"scene.objects.bulb.shape": "bulb", "scene.objects.bulb.material": "bulb"}
    scene_loader._set(props, values)
    scene.Parse(props)
    scene_loader.apply_camera(scene, {"camera": {"position": [0, 0, 0], "forward": [0, 1, 0], "up": [0, 0, 1],
                                                 "horizontalFov_deg": 100.0}, "image": {"width": PROBE_W, "height": PROBE_H}})
    return scene


def probe_layers(film, session=None) -> dict:
    layers = {"rgb": read(film, "RGB"), "emission": read(film, "EMISSION"), "ist": read(film, "INDIRECT_SPECULAR_TRANSMIT"),
              "g1": read(film, "RADIANCE_GROUP", 1), "g2": read(film, "RADIANCE_GROUP", 2), "g3": read(film, "RADIANCE_GROUP", 3),
              "unlit_mask": read(film, "MATERIAL_ID_MASK", 0, 1), "object_mask": read(film, "OBJECT_ID_MASK", 0, 1)}
    for name, kind in (("alpha", "ALPHA"),):
        try:
            layers[name] = read(film, kind, None, 1)
        except Exception as error:
            layers[name + "_error"] = np.array(f"{type(error).__name__}: {error}")
    return layers


def attempt(label: str, errors: dict, call):
    """`call()`'s result, or None with the error recorded: a refusal of LuxCore (a property, an output) is a figure."""
    try:
        return call()
    except Exception as error:
        errors[label] = f"{type(error).__name__}: {error}"
        return None


def cmd_probe(ctx: Ctx, out: Path, spp: int | None) -> None:
    spp = spp or 256
    STATE["wrappers"] = True
    work = out / "probe-work"
    work.mkdir(parents=True, exist_ok=True)
    errors, arrays = {}, {}
    size = (work, PROBE_W, PROBE_H, spp)

    def render(label, extras, bulb_glow, reader):
        STATE["extras"] = extras
        return attempt(label, errors, lambda: run_session(ctx, probe_scene(ctx, work, bulb_glow), ctx.settings(*size), reader))

    groups = [("INDIRECT_SPECULAR_TRANSMIT", None), ("ALPHA", None), ("RADIANCE_GROUP", 1), ("RADIANCE_GROUP", 2),
              ("RADIANCE_GROUP", 3)]
    # (1) what PATHOCL takes: RGB, EMISSION, IST, ALPHA, groups 1-3, the unlit MATERIAL_ID_MASK 4242 and the stop-glass OBJECT_ID_MASK
    full = render("full (MATERIAL_ID_MASK 4242 + OBJECT_ID_MASK 4243)", groups + [("MATERIAL_ID_MASK", UNLIT_ID), ("OBJECT_ID_MASK", STOP_GLASS_ID)],
                  True, lambda film, s: probe_layers(film))
    if full is None:
        finish(out, "probe", {"info": ctx.info(), "errors": errors}, {})
        return
    (full, stats_full) = full
    # (2) the plan's masks: MATERIAL_ID_MASK 4242 then MATERIAL_ID_MASK 4243 (index 1)
    two = render("MATERIAL_ID_MASK 4242 then 4243", groups + [("MATERIAL_ID_MASK", UNLIT_ID), ("MATERIAL_ID_MASK", STOP_GLASS_ID)], True,
                 lambda film, s: {"mask4242_index0": read(film, "MATERIAL_ID_MASK", 0, 1), "mask4243_index1": read(film, "MATERIAL_ID_MASK", 1, 1)})
    # (3) the stop-glass material mask alone, index 0
    alone = render("MATERIAL_ID_MASK 4243 alone", [("MATERIAL_ID_MASK", STOP_GLASS_ID)], True,
                   lambda film, s: {"mask0": read(film, "MATERIAL_ID_MASK", 0, 1)})
    # (4) the bulb as plain stop-glass (no glow): the bulb's light in IST is the difference
    nobulb = render("no bulb glow", groups + [("MATERIAL_ID_MASK", UNLIT_ID), ("OBJECT_ID_MASK", STOP_GLASS_ID)], False,
                    lambda film, s: probe_layers(film))
    STATE["extras"] = []
    arrays.update({key: value for key, value in full.items()})
    stats = {"full": stats_full, "two_material_masks": None if two is None else two[1],
             "material_mask_alone": None if alone is None else alone[1], "no_bulb_glow": None if nobulb is None else nobulb[1]}
    two, alone, nobulb = (None if x is None else x[0] for x in (two, alone, nobulb))
    if two:
        arrays |= {"two_mask4242_index0": two["mask4242_index0"], "two_mask4243_index1": two["mask4243_index1"]}
    if alone:
        arrays["mask_alone"] = alone["mask0"]
    if nobulb:
        arrays["ist_nobulb"] = nobulb["ist"]
    figures = {"info": ctx.info(), "size": [PROBE_W, PROBE_H], "spp": spp, "stats": stats, "regions": {}, "errors": errors}
    for key in ("alpha_error",):
        if key in full:
            errors[key] = str(full[key])
    m1, m2 = full["g1"][..., 1] / MARK, full["g2"][..., 1] / MARK
    lum = {key: luminance(full[key]) for key in ("g3", "emission", "ist")}
    for name, box in PROBE_REGIONS.items():
        region = probe_region(*box)
        mean = lambda a: float(np.mean(a[region]))  # noqa: E731
        entry = {"m1": mean(m1), "m2": mean(m2), "m2_minus_m1": mean(m2 - m1), "m2_max": float(np.max(m2[region])),
                 "unlit_mask_4242_index0": mean(full["unlit_mask"]), "object_mask_4243": mean(full["object_mask"]),
                 "ist": mean(lum["ist"]), "g": mean(lum["g3"]), "e": mean(lum["emission"]),
                 "g_over_e": mean(lum["g3"]) / max(mean(lum["emission"]), 1e-30), "g_minus_e": mean(lum["g3"] - lum["emission"])}
        if two:
            entry["material_masks_4242_index0"], entry["material_masks_4243_index1"] = mean(two["mask4242_index0"]), mean(two["mask4243_index1"])
        if alone:
            entry["material_mask_4243_alone_index0"] = mean(alone["mask0"])
        if "alpha" in full:
            entry["alpha"] = mean(full["alpha"])
        figures["regions"][name] = entry
    if nobulb:
        bulb = probe_region(*PROBE_REGIONS["bulb"])
        share = float(np.mean(luminance(full["ist"])[bulb] - luminance(nobulb["ist"])[bulb]))
        g_minus_e = float(np.mean((lum["g3"] - lum["emission"])[bulb]))
        figures["bulb"] = {"ist_share_from_difference": share, "g_minus_e": g_minus_e,
                           "g_minus_e_over_ist_share": g_minus_e / share if share else None,
                           "ist_without_bulb_glow": float(np.mean(luminance(nobulb["ist"])[bulb])),
                           "ist_with_bulb_glow": float(np.mean(luminance(full["ist"])[bulb]))}
    finish(out, "probe", figures, arrays)


# ------------------------------------------------------------------------------------------------------------ 2. pendant
def compare_root() -> Path:
    if os.environ.get("SPIKE_COMPARE"):
        return Path(os.environ["SPIKE_COMPARE"])
    if os.name == "nt":
        return Path(os.environ["LOCALAPPDATA"]) / "Sunroom" / "compare"
    roots = sorted(Path("/mnt/c/Users").glob("*/AppData/Local/Sunroom/compare"))
    if not roots:
        raise SystemExit("no Sunroom compare folder found: set SPIKE_COMPARE")
    return roots[0]


def prepare_package(src: Path, dst: Path, edit=None) -> Path:
    """A copy of the package folder `src` in `dst` (the scene.glb hard-linked when it can be), its JSON edited by `edit`."""
    dst.mkdir(parents=True, exist_ok=True)
    glb, target = src / "scene.glb", dst / "scene.glb"
    if not target.exists():
        try:
            os.link(glb, target)
        except OSError:
            shutil.copy2(glb, target)
    document = json.loads((src / "scene.sh3d_render.json").read_text(encoding="utf-8"))
    if edit:
        edit(document)
    path = dst / "scene.sh3d_render.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def run_job(ctx: Ctx, package: Path, preset=None) -> tuple[dict, list[dict]]:
    events: list[dict] = []
    job = engine.RenderJob(engine.RenderRequest(package, ctx.device, preset, None, True), events.append, ctx.config, ctx.probe)
    return job.run(), events


def cmd_pendant(ctx: Ctx, out: Path, spp: int | None) -> None:
    prev = compare_root() / PREV_RUN / "plan6-sky-behind-glass"

    def edit(document):
        if spp:
            document["quality"]["haltSamples"] = spp
            document["quality"]["haltTime_s"] = 3600.0
    package = prepare_package(prev / "gpu", out / "pendant" / ctx.device, edit)
    capture: dict = {}
    STATE["wrappers"], STATE["extras"], STATE["capture"] = True, PLAN_OUTPUTS + [("ALPHA", None)], capture
    done, events = run_job(ctx, package)
    STATE["wrappers"], STATE["extras"], STATE["capture"] = False, [], None
    figures = {"info": ctx.info(), "package": str(package), "spp_override": spp, "done": {k: done.get(k) for k in (
        "type", "device", "deviceName", "samples", "times", "vramPeakMB", "notes", "code", "message")}}
    if done["type"] != "done" or not capture:
        finish(out, "pendant", figures, {})
        return
    on = np.asarray(Image.open(prev / "gpu" / "final.png").convert("RGB"))
    off = np.asarray(Image.open(prev / "gpu-noglow" / "final.png").convert("RGB"))
    layers_off = np.load(prev / "gpu-noglow" / "final.npz")
    mark_off = layers_off["sky_mask"] * layers_off["sky_transmission"]
    emission_off = np.load(prev / "gpu-noglow" / "measure.npz")["emission"]
    differ = (np.abs(on.astype(int) - off.astype(int)).max(axis=-1) > DIFFER_CODES)
    chosen = differ & (layers_off["sky_mask"] >= 0.5)
    shade = np.abs(luminance(np.load(prev / "gpu" / "measure.npz")["emission"]) - luminance(emission_off))
    shade = (shade > 0.5 * np.maximum(luminance(np.load(prev / "gpu" / "measure.npz")["emission"]), luminance(emission_off))) & (luminance(emission_off) + luminance(np.load(prev / "gpu" / "measure.npz")["emission"]) > 0)
    figures["pixels"] = {"differ_gpu_glow_on_vs_off": int(differ.sum()), "pixel_set": int(chosen.sum()),
                         "plan6_counted": [7431, 3694], "differ_codes_over": DIFFER_CODES,
                         "emission_differs_by_half": int(shade.sum()), "emission_differs_and_sky_mask_ge_half": int((shade & (layers_off["sky_mask"] >= 0.5)).sum()),
                         "png_differs_at_all": int((on != off).any(axis=-1).sum())}
    ys, xs = np.nonzero(chosen)
    figures["pixels"]["bbox_x0_y0_x1_y1"] = [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]
    d = (capture["g2"] - capture["g1"]) / MARK
    ratios = {}
    for name, channel in (("red", 0), ("green", 1), ("blue", 2)):
        ratios[name] = float(np.median(d[..., channel][chosen] / np.maximum(mark_off[chosen], 1e-9)))
    figures["m2_minus_m1_over_glow_off_mark"] = {
        # D1's figure: the pixel's largest channel of (m2 - m1) over the glow-off mark, which is the clearest channel of T by
        # construction (sky_layers stores sky_transmission that way); the per-channel medians show the glass's hue
        "median_by_channel": ratios,
        "median_of_max_channel": float(np.median(d.max(axis=-1)[chosen] / np.maximum(mark_off[chosen], 1e-9))),
        "ratio_of_medians_green": float(np.median(d[..., 1][chosen]) / np.median(mark_off[chosen])),
        "median_m1": float(np.median(capture["g1"][..., 1][chosen] / MARK)), "median_m2": float(np.median(capture["g2"][..., 1][chosen] / MARK)),
        "median_glow_off_mark": float(np.median(mark_off[chosen]))}
    stop = chosen & (capture["stop_mask"] >= 0.5)
    figures["stop_glass_share_of_set"] = float(stop.sum() / max(chosen.sum(), 1))
    g, e, ist = luminance(capture["g3"]), luminance(capture["emission"]), luminance(capture["ist"])
    whole = chosen & (capture["stop_mask"] >= 0.99)  # pixels the stop-glass covers wholly: no sky seen beside it in E
    for label, region in (("mask_ge_0.99", whole), ("mask_ge_0.5", stop)):
        glowing = region & (e > 0)
        figures.setdefault("g_over_e_on_the_shade", {})[label] = {
            "pixels": int(glowing.sum()), "median": float(np.median(g[glowing] / e[glowing])) if glowing.any() else None,
            "sum_ratio": float(g[glowing].sum() / max(e[glowing].sum(), 1e-30)),
            "share_within_2pct": float(np.mean(np.abs(g[glowing] / e[glowing] - 1) <= 0.02)) if glowing.any() else None}
    sky = ist - (g - e)
    reference = luminance(emission_off)
    usable = chosen & (reference > 0)
    figures["ist_minus_g_minus_e_over_glow_off_emission"] = {
        "median_set": float(np.median(sky[usable] / reference[usable])),
        "ratio_of_sums_set": float(sky[usable].sum() / reference[usable].sum()),
        "median_set_and_stop_glass_ge_0.99": float(np.median(sky[usable & whole] / reference[usable & whole])) if (usable & whole).any() else None,
        "ratio_of_sums_stop_glass_ge_0.99": float(sky[usable & whole].sum() / reference[usable & whole].sum()) if (usable & whole).any() else None,
        "median_set_and_stop_glass_ge_0.5": float(np.median(sky[usable & stop] / reference[usable & stop])) if (usable & stop).any() else None,
        "ist_filled_share_of_set": float(np.mean(ist[chosen] > 0))}
    if "alpha" in capture:
        q = (1 - capture["alpha"])[chosen] / np.maximum(layers_off["sky_mask"][chosen], 1e-9)
        figures["one_minus_alpha_over_glow_off_coverage"] = {"median": float(np.median(q)), "mean": float(np.mean(q)),
                                                             "median_stop_glass_part": float(np.median(((1 - capture["alpha"])[stop]) / np.maximum(layers_off["sky_mask"][stop], 1e-9))) if stop.any() else None}
    else:
        figures["one_minus_alpha_over_glow_off_coverage"] = str(capture.get("alpha_error"))
    # the mirror and floor rule: outside the stop-glass share the second mark is discarded; how much of it is there
    outside = ~(capture["stop_mask"] >= 0.5)
    figures["m2_outside_stop_glass"] = {"mean_green": float(np.mean(capture["g2"][..., 1][outside] / MARK)),
                                        "share_above_0.05": float(np.mean(capture["g2"][..., 1][outside] / MARK > 0.05)),
                                        "stop_glass_pixels": int((capture["stop_mask"] >= 0.5).sum())}
    # what the GPU run of 27 Nov recorded (renderer.log has no VRAM line: render-stdout.txt holds the `done` event)
    try:
        previous = json.loads((prev / "gpu" / "render-stdout.txt").read_text(encoding="utf-8").strip().splitlines()[-2])
        figures["plan6_gpu_run"] = {"vramPeakMB": previous["vramPeakMB"], "render_s": previous["times"]["render_s"],
                                    "samples": previous["samples"]}
    except Exception as error:
        figures["plan6_gpu_run"] = f"{type(error).__name__}: {error}"
    finish(out, "pendant", figures, capture | {"chosen": chosen, "mark_off": mark_off})


# ---------------------------------------------------------------------------------------------------- 3. the environment
def sphere_meshes(scene, radius, patches, nlat=180, nlon=360):
    """A sphere of `radius` round the origin as four meshes: black below the equator, white above, and a red and a green
    cap (name -> (centre direction, angular radius in degrees)) in the upper half; triangles face inward, so a
    camera at the centre sees the emission of the faces that emit (LuxCore emits from the front only)."""
    theta = np.linspace(0, np.pi, nlat + 1)
    phi = np.linspace(0, 2 * np.pi, nlon, endpoint=False)
    points = np.stack([radius * np.outer(np.sin(theta), np.cos(phi)), radius * np.outer(np.sin(theta), np.sin(phi)),
                       radius * np.outer(np.cos(theta), np.ones_like(phi))], axis=-1).reshape(-1, 3)
    index = np.arange((nlat + 1) * nlon).reshape(nlat + 1, nlon)
    a, b = index[:-1, :].ravel(), index[:-1, :][:, (np.arange(nlon) + 1) % nlon].ravel()
    c, d = index[1:, :].ravel(), index[1:, :][:, (np.arange(nlon) + 1) % nlon].ravel()
    triangles = np.concatenate([np.stack([a, c, b], axis=1), np.stack([b, c, d], axis=1)])
    corners = points[triangles]
    centre = corners.mean(axis=1)
    normal = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    outward = (normal * centre).sum(axis=1) > 0
    triangles[outward] = triangles[outward][:, [0, 2, 1]]  # inward-facing
    direction = centre / np.linalg.norm(centre, axis=1, keepdims=True)
    parts, taken = {}, np.zeros(len(triangles), dtype=bool)
    for name, (towards, degrees) in patches.items():
        towards = np.asarray(towards, dtype=np.float64) / np.linalg.norm(towards)
        inside = np.degrees(np.arccos(np.clip(direction @ towards, -1, 1))) < degrees
        parts[name], taken = triangles[inside & ~taken], taken | inside
    parts["white"] = triangles[~taken & (centre[:, 2] > 0)]
    parts["black"] = triangles[~taken & (centre[:, 2] <= 0)]
    for name, faces in parts.items():
        scene.DefineMesh(name, scene_loader._rows(points), scene_loader._rows(faces), None, None, None, None)
    return list(parts)


def environment_camera() -> dict:
    return {"scene.camera.type": "environment", "scene.camera.lookat.orig": [0.0, 0.0, 0.0],
            "scene.camera.lookat.target": [0.0, 1.0, 0.0], "scene.camera.up": [0.0, 0.0, 1.0],
            "scene.camera.environment.degrees": 360.0}


def half_scene() -> pyluxcore.Scene:
    """Radius 50 m round the camera, black below its equator, white above (an emitter: a closed sphere cannot be lit from
    outside), lit by a white constantinfinite; a red patch straight ahead and a green one 90 degrees to the right, 30
    degrees up."""
    scene, props = pyluxcore.Scene(), pyluxcore.Properties()
    lat = math.radians(30)
    names = sphere_meshes(scene, 50.0, {"red": ((0, math.cos(lat), math.sin(lat)), 8.0), "green": ((math.cos(lat), 0, math.sin(lat)), 8.0)})
    values = {"scene.lights.l.type": "constantinfinite", "scene.lights.l.color": [1.0] * 3, **environment_camera()}
    emit = {"white": [1, 1, 1], "red": [1, 0, 0], "green": [0, 1, 0]}
    for name in names:
        values |= {f"scene.materials.{name}.type": "matte", f"scene.materials.{name}.kd": [0.0] * 3,
                   f"scene.objects.{name}.shape": name, f"scene.objects.{name}.material": name}
        if name in emit:
            values |= {f"scene.materials.{name}.emission": emit[name], f"scene.materials.{name}.emission.normalizebycolor": False}
    scene_loader._set(props, values)
    scene.Parse(props)
    return scene


def horizon_rows(image: np.ndarray) -> np.ndarray:
    """Per column, the sub-pixel row (top row 0, pixel centres at r + 0.5) where the image crosses half its white: white
    read three pixels above the horizon, black three below."""
    height = image.shape[0]
    y = luminance(image)
    mid = height // 2
    rows = []
    for column in range(y.shape[1]):
        v = y[:, column]
        white, black = v[mid - 3], v[mid + 2]
        threshold = 0.5 * (white + black)
        found = None
        for r in range(mid - 4, mid + 4):
            if v[r] >= threshold > v[r + 1]:
                found = r + 0.5 + (v[r] - threshold) / (v[r] - v[r + 1])
                break
        rows.append(np.nan if found is None else found)
    return np.asarray(rows)


def centroid(image: np.ndarray, which: str):
    r, g = image[..., 0], image[..., 1]
    weight = np.where((r > 0.5) & (g < 0.2), r, 0) if which == "red" else np.where((g > 0.5) & (r < 0.2), g, 0)
    total = weight.sum()
    if total == 0:
        return None
    ys, xs = np.mgrid[0:image.shape[0], 0:image.shape[1]]
    return [float((weight * (xs + 0.5)).sum() / total), float((weight * (ys + 0.5)).sum() / total)]


def room_scene(open_top: bool, groups: bool, unlit_panel: bool, power: float = 100.0) -> pyluxcore.Scene:
    """A 6 x 6 x 3 m room round a camera at (0, 0, 1.5): two sphere lamps (light groups 1 and 2 when `groups`), a box;
    with `open_top` no ceiling, a white sky above (constantinfinite, and `skymark` in group 1) and an unlit panel."""
    scene, props = pyluxcore.Scene(), pyluxcore.Properties()
    walls = {"floor": [(-3, -3, 0), (3, -3, 0), (3, 3, 0), (-3, 3, 0)], "w1": [(-3, 3, 0), (3, 3, 0), (3, 3, 3), (-3, 3, 3)],
             "w2": [(-3, -3, 0), (-3, -3, 3), (3, -3, 3), (3, -3, 0)], "w3": [(3, -3, 0), (3, -3, 3), (3, 3, 3), (3, 3, 0)],
             "w4": [(-3, -3, 0), (-3, 3, 0), (-3, 3, 3), (-3, -3, 3)]}
    if not open_top:
        walls["ceil"] = [(-3, -3, 3), (-3, 3, 3), (3, 3, 3), (3, -3, 3)]
    x0, x1, y0, y1, z1 = 0.5, 1.5, 1.0, 2.0, 1.0  # a box on the floor
    walls |= {"bx0": [(x0, y0, 0), (x1, y0, 0), (x1, y0, z1), (x0, y0, z1)], "bx1": [(x0, y1, 0), (x1, y1, 0), (x1, y1, z1), (x0, y1, z1)],
              "bx2": [(x0, y0, 0), (x0, y1, 0), (x0, y1, z1), (x0, y0, z1)], "bx3": [(x1, y0, 0), (x1, y1, 0), (x1, y1, z1), (x1, y0, z1)],
              "bx4": [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]}
    values = {"scene.materials.wall.type": "matte", "scene.materials.wall.kd": [0.6, 0.55, 0.5], **environment_camera()}
    values["scene.camera.lookat.orig"] = [0.0, 0.0, 1.5]
    values["scene.camera.lookat.target"] = [0.0, 1.0, 1.5]
    for name, corners in walls.items():
        scene.DefineMesh(name, corners, [(0, 1, 2), (0, 2, 3)], None, None, None, None)
        values |= {f"scene.objects.{name}.shape": name, f"scene.objects.{name}.material": "wall"}
    if unlit_panel:
        scene.DefineMesh("panel", [(2.99, -1.5, 0.5), (2.99, -1.5, 2.0), (2.99, 1.5, 2.0), (2.99, 1.5, 0.5)], [(0, 1, 2), (0, 2, 3)], None, None, None, None)
        values |= {"scene.materials.panel.type": "matte", "scene.materials.panel.kd": [0.0] * 3, "scene.materials.panel.emission": [0.9, 0.5, 0.2],
                   "scene.materials.panel.emission.gain": [materials.UNLIT_GAIN] * 3, "scene.materials.panel.id": UNLIT_ID,
                   "scene.objects.panel.shape": "panel", "scene.objects.panel.material": "panel"}
    efficacy = float(load_config().tunables["lightUnits"]["luminousEfficacy_lm_per_W"])
    for number, (position, colour) in enumerate((((-1.5, 1.0, 2.5), [1.0, 0.7, 0.4]), ((1.8, -1.2, 2.6), [0.5, 0.7, 1.0])), 1):
        values |= {f"scene.lights.l{number}.type": "sphere", f"scene.lights.l{number}.position": list(position),
                   f"scene.lights.l{number}.radius": 0.05, f"scene.lights.l{number}.color": colour,
                   f"scene.lights.l{number}.normalizebycolor": False, f"scene.lights.l{number}.power": power,
                   f"scene.lights.l{number}.efficency": efficacy}
        if groups:
            values[f"scene.lights.l{number}.id"] = number
    if open_top:
        values |= {"scene.lights.sky.type": "constantinfinite", "scene.lights.sky.color": [0.5] * 3,
                   "scene.lights.skymark.type": "constantinfinite", "scene.lights.skymark.color": [MARK] * 3,
                   "scene.lights.skymark.id": 1, "scene.lights.skymark.importance": 0.0,
                   **{f"scene.lights.skymark.visibility.indirect.{k}.enable": False for k in ("diffuse", "glossy", "specular")}}
    scene_loader._set(props, values)
    scene.Parse(props)
    return scene


def cmd_environment(ctx: Ctx, out: Path, spp: int | None) -> None:
    spp = spp or 32
    STATE["wrappers"] = False
    work = out / "environment-work"
    work.mkdir(parents=True, exist_ok=True)
    figures, arrays = {"info": ctx.info(), "spp": spp, "sizes": {}}, {}
    for width, height in ((1024, 512), (64, 32)):
        image, stats = run_session(ctx, half_scene(), ctx.settings(work, width, height, spp, depth=4),
                                   lambda film, s: read(film, "RGB"))
        rows = horizon_rows(image)
        found = rows[np.isfinite(rows)]
        entry = {"stats": stats, "horizon_row_median": float(np.median(found)), "horizon_row_min": float(found.min()),
                 "horizon_row_max": float(found.max()), "columns_without_crossing": int(np.isnan(rows).sum()),
                 "expected_h_over_2": height / 2, "offset_from_h_over_2": float(np.median(found) - height / 2)}
        if width == 1024:
            red, green = centroid(image, "red"), centroid(image, "green")
            entry["red_patch_centroid_xy"] = red
            entry["green_patch_centroid_xy"] = green
            entry["expected_red_x_green_x_row"] = [width / 2, 0.75 * width, height / 3]
            entry["red_x_offset_px"] = None if red is None else red[0] - width / 2
            entry["green_x_offset_px"] = None if green is None else green[0] - 0.75 * width
            entry["patch_row_offset_px"] = None if red is None else red[1] - height / 3
        figures["sizes"][f"{width}x{height}"] = entry
        arrays[f"half_{width}x{height}"] = image
        arrays[f"horizon_rows_{width}"] = rows
    # every output engine.film_outputs makes with all flags on: finite and filled; INTEL_OIDN runs
    width, height = 256, 128
    base = engine.film_outputs(work, True, True, True)
    count = sum(1 for key in base if key.endswith(".type") and key.startswith("film.outputs."))
    entries = [(base[f"film.outputs.{i}.type"], base.get(f"film.outputs.{i}.id")) for i in range(count)]
    settings = ctx.settings(work, width, height, 16, denoise=True, unlit=True, sky=True, sun=False)

    def outputs(film, session):
        found, seen = {}, {}
        for kind, ident in entries:
            index = {"RADIANCE_GROUP": ident, "RGB_IMAGEPIPELINE": PREVIEW}.get(kind, 0 if ident is not None else None)
            channels = 1 if kind in ("MATERIAL_ID_MASK", "ALPHA") else 3
            label = kind if ident is None else f"{kind}[{ident}]"
            try:
                image = read(film, kind, index, channels)
                found[label] = {"finite": bool(np.isfinite(image).all()), "nonzero_share": float(np.mean(np.any(image != 0, axis=-1) if channels > 1 else image != 0))}
                seen[label] = image
            except Exception as error:
                found[label] = {"error": f"{type(error).__name__}: {error}"}
        began = time.monotonic()
        try:
            denoised = read(film, "RGB_IMAGEPIPELINE", LINEAR)
            found["INTEL_OIDN (pipeline 1)"] = {"finite": bool(np.isfinite(denoised).all()), "nonzero_share": float(np.mean(np.any(denoised != 0, axis=-1))),
                                                "seconds": round(time.monotonic() - began, 3),
                                                "differs_from_raw": float(np.abs(denoised - seen.get("RGB", denoised)).mean())}
            seen["denoised"] = denoised
        except Exception as error:
            found["INTEL_OIDN (pipeline 1)"] = {"error": f"{type(error).__name__}: {error}"}
        return found, seen

    (found, seen), stats = run_session(ctx, room_scene(True, False, True), settings, outputs)
    figures["all_outputs_256x128"] = {"stats": stats, "outputs": found,
                                      "all_finite": all(v.get("finite") for v in found.values() if "finite" in v),
                                      "all_filled": all(v.get("nonzero_share", 0) > 0 for v in found.values()),
                                      "errors": [k for k, v in found.items() if "error" in v]}
    arrays |= {f"out_{k.replace('[', '_').replace(']', '')}": v for k, v in seen.items()}
    finish(out, "environment", figures, arrays)


# --------------------------------------------------------------------------------------------------------------- 4. dof
def esf(x, radius):
    """The edge response of a step blurred by a uniform disc of `radius` px (exp5.py)."""
    x = np.asarray(x, dtype=float)
    if radius < 1e-6:
        return (x > 0).astype(float)
    c = np.clip(x / radius, -1, 1)
    return 0.5 + (x * np.sqrt(np.clip(radius * radius - x * x, 0, None)) + radius * radius * np.arcsin(c)) / (np.pi * radius * radius)


def edge_model(xs, radius, x0):  # a disc-blurred step seen through a 1 px box
    return np.mean([esf(xs - x0 + t, radius) for t in np.linspace(-0.5, 0.5, 21)], axis=0)


def fit_blur(profile):
    xs = np.arange(len(profile)) + 0.5
    peak = profile.max()
    centre = int(np.argmin(np.abs(profile - 0.5 * peak)))
    lo, hi = max(0, centre - 40), min(len(profile), centre + 40)
    best = (1e18, 0.0, 0.0)
    for radius in np.arange(0, 30.01, 0.1):
        for x0 in np.arange(xs[centre] - 3, xs[centre] + 3, 0.1):
            error = ((edge_model(xs[lo:hi], radius, x0) * peak - profile[lo:hi]) ** 2).sum()
            if error < best[0]:
                best = (error, radius, x0)
    return float(best[1]), float(best[2])


def crossing(profile, level):
    xs = np.arange(len(profile)) + 0.5
    target = level * profile.max()
    up = np.where((profile[:-1] < target) & (profile[1:] >= target))[0]
    if not len(up):
        return None
    i = up[0]
    return float(xs[i] + (target - profile[i]) / (profile[i + 1] - profile[i]))


def edge_scene(depth: float, radius: float, focus: float, fov=100.0) -> pyluxcore.Scene:
    scene, props = pyluxcore.Scene(), pyluxcore.Properties()
    scene.DefineMesh("white", [(0, depth, -4), (10, depth, -4), (10, depth, 4), (0, depth, 4)], [(0, 1, 2), (0, 2, 3)], None, None, None, None)
    scene.DefineMesh("black", [(-10, depth, -4), (0, depth, -4), (0, depth, 4), (-10, depth, 4)], [(0, 1, 2), (0, 2, 3)], None, None, None, None)
    values = {"scene.materials.w.type": "matte", "scene.materials.w.kd": [1.0] * 3, "scene.materials.b.type": "matte",
              "scene.materials.b.kd": [0.0] * 3, "scene.objects.ow.shape": "white", "scene.objects.ow.material": "w",
              "scene.objects.ob.shape": "black", "scene.objects.ob.material": "b", "scene.lights.l.type": "constantinfinite",
              "scene.lights.l.color": [1.0] * 3, **perspective(fov, radius, focus)}
    scene_loader._set(props, values)
    scene.Parse(props)
    return scene


def perspective(fov: float, radius: float | None, focus: float | None) -> dict:
    values = {"scene.camera.type": "perspective", "scene.camera.lookat.orig": [0.0, 0.0, 0.0],
              "scene.camera.lookat.target": [0.0, 1.0, 0.0], "scene.camera.up": [0.0, 0.0, 1.0], "scene.camera.fieldofview": fov}
    if radius is not None:
        values |= {"scene.camera.lensradius": radius, "scene.camera.focaldistance": focus}
    return values


def edge_profile(ctx, scene, work, spp, width=256, height=16):
    settings = ctx.settings(work, width, height, spp, depth=4, film__filter__type="BOX", film__filter__width=1.0)
    image, stats = run_session(ctx, scene, settings, lambda film, s: read(film, "RGB"))
    return image[..., 0].mean(axis=0), stats


def cmd_dof(ctx: Ctx, out: Path, spp: int | None) -> None:
    spp = spp or 128
    STATE["wrappers"] = False
    work = out / "dof-work"
    work.mkdir(parents=True, exist_ok=True)
    fov, width = 100.0, 256
    footprint = lambda depth: 2 * depth * math.tan(math.radians(fov / 2)) / width  # noqa: E731
    rows, profiles = [], {}
    for radius in (0.01, 0.1):
        for focus in (1.0, 2.5):
            for depth in (0.5, focus, 5.0):
                profile, _ = edge_profile(ctx, edge_scene(depth, radius, focus), work, spp)
                blur, x0 = fit_blur(profile)
                predicted = radius * abs(depth - focus) / focus / footprint(depth)
                low, high = crossing(profile, 0.1), crossing(profile, 0.9)
                rows.append({"lens_radius_m": radius, "focus_m": focus, "edge_m": depth, "blur_px": blur, "predicted_px": predicted,
                             "error_px": blur - predicted, "rise_10_90_px": None if low is None or high is None else high - low,
                             "edge_at_px": crossing(profile, 0.5), "expected_edge_px": width / 2})
                profiles[f"r{radius}_f{focus}_d{depth}"] = profile
    pinholes = []
    for depth in (0.5, 1.0, 2.5, 5.0):
        profile, _ = edge_profile(ctx, edge_scene_pinhole(depth), work, spp)
        blur, _ = fit_blur(profile)
        low, high = crossing(profile, 0.1), crossing(profile, 0.9)
        pinholes.append({"edge_m": depth, "blur_px": blur, "rise_10_90_px": None if low is None or high is None else high - low,
                         "edge_at_px": crossing(profile, 0.5)})
        profiles[f"pinhole_d{depth}"] = profile
    # the camera parsed again without a lens radius, on the same scene
    again = {}
    scene = edge_scene(2.0, 0.1, 1.0)
    for label, props in (("lens", None), ("reparsed_without_lensradius", perspective(fov, None, None)),
                         ("reparsed_with_lensradius_0", perspective(fov, 0.0, 1.0))):
        if props is not None:
            camera = pyluxcore.Properties()
            scene_loader._set(camera, props)
            scene.Parse(camera)
        profile, _ = edge_profile(ctx, scene, work, spp)
        blur, _ = fit_blur(profile)
        low, high = crossing(profile, 0.1), crossing(profile, 0.9)
        again[label] = {"blur_px": blur, "rise_10_90_px": None if low is None or high is None else high - low}
        profiles[f"again_{label}"] = profile
    in_focus = [row for row in rows if row["edge_m"] == row["focus_m"]]
    figures = {"info": ctx.info(), "spp": spp, "size": [width, 16], "fov": fov, "edges": rows, "pinhole": pinholes, "same_scene_parsed_again": again,
               "worst_error_px": max(abs(row["error_px"]) for row in rows),
               "worst_error_px_where_predicted_ge_2": max(abs(row["error_px"]) for row in rows if row["predicted_px"] >= 2),
               "pinhole_fitted_blur_px": [row["blur_px"] for row in pinholes],
               "in_focus_max_blur_px": max(row["blur_px"] for row in in_focus),
               "in_focus_max_rise_10_90_px": max(row["rise_10_90_px"] for row in in_focus),
               "pinhole_max_rise_10_90_px": max(row["rise_10_90_px"] for row in pinholes)}
    finish(out, "dof", figures, profiles)


def edge_scene_pinhole(depth: float) -> pyluxcore.Scene:
    scene = edge_scene(depth, 0.0, 1.0)
    camera = pyluxcore.Properties()
    scene_loader._set(camera, perspective(100.0, None, None))
    scene.Parse(camera)
    return scene


# ---------------------------------------------------------------------------------------------------------- 5. denoise
def seam_ratio(image: np.ndarray) -> float:
    """Mean |column 0 - column W-1| over the mean |column c - column c+1| of the interior (luminance)."""
    y = luminance(image)
    seam = np.abs(y[:, 0] - y[:, -1]).mean()
    inside = np.abs(np.diff(y[:, 8:-8], axis=1)).mean()
    return float(seam / inside)


def pad_props(width: int, height: int, groups: int | None, sharpness: float) -> dict:
    values = {"film.width": width, "film.height": height, "film.opencl.enable": False,
              "film.outputs.0.type": "RGB", "film.outputs.0.filename": "pad-rgb.exr",
              "film.outputs.1.type": "ALBEDO", "film.outputs.1.filename": "pad-albedo.exr",
              "film.outputs.2.type": "AVG_SHADING_NORMAL", "film.outputs.2.filename": "pad-normal.exr",
              f"film.imagepipelines.{PREVIEW}.0.type": "TONEMAP_LINEAR", f"film.imagepipelines.{PREVIEW}.0.scale": 1.0,
              f"film.imagepipelines.{LINEAR}.0.type": "INTEL_OIDN", f"film.imagepipelines.{LINEAR}.0.sharpness": sharpness}
    if groups is not None:
        values["film.radiancegorup.count"] = groups  # LuxCore's own spelling, as the plan says
    return values


def stub_film(width: int, height: int, groups: int, sharpness: float):
    """A padded film that carries `groups` light groups: the film of a one-sample session of a stub scene with lights
    in groups 0 .. groups - 1 (a stand-alone Film cannot be given a group count). Returns (session, film)."""
    scene, props = pyluxcore.Scene(), pyluxcore.Properties()
    scene.DefineMesh("t", [(0, 0, 0), (1, 0, 0), (0, 1, 0)], [(0, 1, 2)], None, None, None, None)
    values = {"scene.materials.m.type": "matte", "scene.objects.o.shape": "t", "scene.objects.o.material": "m", "scene.camera.type": "environment"}
    for group in range(groups):
        values |= {f"scene.lights.a{group}.type": "constantinfinite", f"scene.lights.a{group}.color": [0.0] * 3, f"scene.lights.a{group}.id": group}
    scene_loader._set(props, values)
    scene.Parse(props)
    settings = pyluxcore.Properties()
    for key, value in {**pad_props(width, height, None, sharpness), "renderengine.type": "PATHCPU", "sampler.type": "SOBOL",
                       "batch.haltspp": 1}.items():
        settings.Set(pyluxcore.Property(key, value))
    session = pyluxcore.RenderSession(pyluxcore.RenderConfig(settings, scene))
    session.Start()
    while not session.HasDone():
        time.sleep(0.01)
        session.UpdateStats()
    session.Stop()
    film = session.GetFilm()
    film.Clear()
    return session, film, scene


def wrap(film, plan: bool, width: int, height: int, pad: int, groups: int, sharpness: float):
    """The wrapped denoise of `film`: three AddFilm calls into a (W + 2 pad) x H film, LINEAR run on it, cropped. `plan`: the
    plan's stand-alone Film with film.radiancegorup.count; else the stub-scene session film. Returns the figures and arrays."""
    keep = None
    if plan:
        properties = pyluxcore.Properties()
        for key, value in pad_props(width + 2 * pad, height, groups, sharpness).items():
            properties.Set(pyluxcore.Property(key, value))
        padded = pyluxcore.Film(properties, True, False)
    else:
        keep = stub_film(width + 2 * pad, height, groups, sharpness)
        padded = keep[1]
    carried = padded.GetRadianceGroupCount()
    padded.AddFilm(film, width - pad, 0, pad, height, 0, 0)
    padded.AddFilm(film, 0, 0, width, height, pad, 0)
    padded.AddFilm(film, 0, 0, pad, height, width + pad, 0)
    rgb = read(padded, "RGB", flip=False)
    raw = read(film, "RGB", flip=False)
    padded.ExecuteImagePipeline(LINEAR)
    buffer = np.zeros((height, width + 2 * pad, 3), dtype=np.float32)
    padded.GetOutputFloat(pyluxcore.FilmOutputType.RGB_IMAGEPIPELINE, buffer, LINEAR, False)
    crop = np.ascontiguousarray(buffer[:, pad:pad + width][::-1])
    figures = {"padded_groups": carried, "session_groups": groups, "every_group_carried": carried == groups,
               "centre_rgb_max_abs_diff": float(np.abs(rgb[:, pad:pad + width] - raw).max()),
               "centre_rgb_max_rel_diff": float(np.abs(rgb[:, pad:pad + width] - raw).max() / max(float(np.abs(raw).max()), 1e-30)),
               "left_pad_equals_right_edge": float(np.abs(rgb[:, :pad] - raw[:, width - pad:]).max()),
               "right_pad_equals_left_edge": float(np.abs(rgb[:, width + pad:] - raw[:, :pad]).max()),
               "seam_ratio": seam_ratio(crop), "crop_mean": float(crop.mean())}
    return figures, crop, keep


def cmd_denoise(ctx: Ctx, out: Path, spp: int | None) -> None:
    spp = spp or 16
    STATE["wrappers"] = False
    width, height = 1024, 512
    work = out / "denoise-work"
    work.mkdir(parents=True, exist_ok=True)
    sharpness = float(ctx.config.tunables["render"]["denoiseSharpness"])
    STATE["extras"] = [("RADIANCE_GROUP", 1), ("RADIANCE_GROUP", 2)]
    settings = ctx.settings(work, width, height, spp, denoise=True, sun=False)
    figures, arrays = {"info": ctx.info(), "spp": spp, "size": [width, height], "sharpness": sharpness}, {}

    def reader(film, session):
        groups = film.GetRadianceGroupCount()
        result = {"session_groups": groups}
        raw = read(film, "RGB")
        began = time.monotonic()
        linear = read(film, "RGB_IMAGEPIPELINE", LINEAR)
        result["a_oidn_seconds"] = round(time.monotonic() - began, 3)
        result["raw_seam_ratio"], result["a_seam_ratio"] = seam_ratio(raw), seam_ratio(linear)
        arrays.update(raw=raw, a_linear=linear)
        for plan in (True, False):
            label = "plan_standalone_film" if plan else "stub_scene_film"
            for pad in (16, 32, 64):
                try:
                    began = time.monotonic()
                    entry, crop, keep = wrap(film, plan, width, height, pad, groups, sharpness)
                    entry["seconds"] = round(time.monotonic() - began, 3)
                    arrays[f"{label}_p{pad}"] = crop
                    result.setdefault(label, {})[f"p{pad}"] = entry
                    del keep
                except Exception as error:
                    result.setdefault(label, {})[f"p{pad}"] = {"error": f"{type(error).__name__}: {error}"}
        # can final.exr hold the crop: UpdateOutputFloat on a W x H film, SaveOutput, GetOutputFloat(..., False)
        hold = {}
        crop = np.ascontiguousarray(arrays["stub_scene_film_p32"][::-1]) if "stub_scene_film_p32" in arrays else None
        for label, sharp in (("oidn_pipeline", sharpness), ("same_film_as_session", None)):
            try:
                if label == "oidn_pipeline":
                    properties = pyluxcore.Properties()
                    for key, value in pad_props(width, height, None, sharpness).items():
                        properties.Set(pyluxcore.Property(key, value))
                    target = pyluxcore.Film(properties, True, False)
                else:
                    target = film
                for variant in ("index", "index+False"):
                    try:
                        if variant == "index":
                            target.UpdateOutputFloat(pyluxcore.FilmOutputType.RGB_IMAGEPIPELINE, crop, LINEAR)
                        else:
                            target.UpdateOutputFloat(pyluxcore.FilmOutputType.RGB_IMAGEPIPELINE, crop, LINEAR, False)
                        properties = pyluxcore.Properties()
                        properties.Set(pyluxcore.Property("index", LINEAR))
                        target.SaveOutput(str(work / "hold.exr"), pyluxcore.FilmOutputType.RGB_IMAGEPIPELINE, properties)
                        back = np.zeros((height, width, 3), dtype=np.float32)
                        target.GetOutputFloat(pyluxcore.FilmOutputType.RGB_IMAGEPIPELINE, back, LINEAR, False)
                        hold[f"{label}/{variant}"] = {"still_the_crop": bool(np.abs(back[::-1] - crop).max() == 0),
                                                      "max_abs_diff": float(np.abs(back[::-1] - crop).max())}
                    except Exception as error:
                        hold[f"{label}/{variant}"] = {"error": f"{type(error).__name__}: {error}"}
            except Exception as error:
                hold[label] = {"error": f"{type(error).__name__}: {error}"}
        result["final_exr_holds_the_crop"] = hold
        return result

    result, stats = run_session(ctx, room_scene(False, True, False, power=40.0), settings, reader)
    STATE["extras"] = []
    figures |= {"stats": stats, "results": result}
    finish(out, "denoise", figures, arrays)


# ------------------------------------------------------------------------------------------------------------- 6. cost
def cmd_cost(ctx: Ctx, out: Path, spp: int | None) -> None:
    if ctx.gpu is None:
        finish(out, "cost", {"info": ctx.info(), "skipped": "cost is a GPU measurement"}, {})
        return
    spp = spp or 8
    prev = compare_root() / PREV_RUN / "plan6-sky-behind-glass"
    figures = {"info": ctx.info(), "spp": spp, "runs": []}
    plan = [(1024, 768, False), (1024, 768, True), (1024, 768, False), (4096, 3072, False), (4096, 3072, True), (4096, 3072, False)]
    for width, height, groups in plan:
        def edit(document, width=width, height=height):
            document["image"] = {"width": width, "height": height}
            document["quality"]["haltSamples"] = spp
            document["quality"]["haltTime_s"] = 1200.0
        label = f"{width}x{height}-{'with' if groups else 'without'}-{len([r for r in figures['runs'] if r['size'] == f'{width}x{height}' and r['groups'] == groups]) + 1}"
        package = prepare_package(prev / "gpu", out / "cost" / label, edit)
        STATE["wrappers"] = groups
        STATE["extras"] = PLAN_OUTPUTS if groups else []
        time.sleep(3)  # let the previous session's VRAM go
        idle = devices.vram_used_mb()
        done, events = run_job(ctx, package)
        figures["runs"].append({"label": label, "size": f"{width}x{height}", "groups": groups, "idle_vram_mb": idle,
                                "type": done["type"], "vram_peak_mb": done.get("vramPeakMB"), "samples": done.get("samples"),
                                "times": done.get("times"), "error": None if done["type"] == "done" else f"{done.get('code')}: {done.get('message')}"})
        print(json.dumps(jsonable(figures["runs"][-1])), flush=True)
        if done["type"] != "done" and "memory" in str(done.get("message", "")).lower() + str(done.get("code", "")):
            figures["runs"][-1]["out_of_memory"] = True
        gc.collect()
    STATE["wrappers"], STATE["extras"] = False, []
    finish(out, "cost", figures, {})


COMMANDS = {"probe": cmd_probe, "pendant": cmd_pendant, "environment": cmd_environment, "dof": cmd_dof,
            "denoise": cmd_denoise, "cost": cmd_cost}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("sub", choices=sorted(COMMANDS))
    parser.add_argument("--device", choices=("gpu", "cpu"), required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--spp", type=int, default=None, help="samples per pixel, instead of the subcommand's own")
    parser.add_argument("--no-clamp", action="store_true", help="render without the firefly clamp (a CPU session with an "
                        "INDIRECT_SPECULAR_TRANSMIT output and the clamp segfaults; the CPU runs pass this)")
    args = parser.parse_args(argv)
    install_patches()
    STATE["no_clamp"] = args.no_clamp
    ctx = Ctx(args.device)
    began = time.monotonic()
    COMMANDS[args.sub](ctx, args.out, args.spp)
    print(f"{args.sub}: {time.monotonic() - began:.1f} s", flush=True)
    sys.stdout.flush()
    # pyluxcore can crash while the interpreter tears its objects down; the results are written. Note this also hides any
    # error raised after finish() (a failed print, a late exception): the exit code is 0 whatever happens from here on
    os._exit(0)


if __name__ == "__main__":
    sys.exit(main())
