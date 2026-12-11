# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Test utility, not product code: the test room of the bounced-light checks (BL-115), a scene-contract package.

    from bounce_room import make_room, probe_boxes
    path = make_room(folder, "bounce")          # folder/bounce.sh3d_render.json and folder/bounce.glb
    boxes = probe_boxes(path)                   # {"under": (x0, y0, x1, y1), "open": (...)} in pixels

A box room (4 x 4 x 2.6 m, contract frame: metres, Z up, the floor at z 0, `fixturegen`'s writer under one Y-up SH3D_world
root) with a table in its middle, a 3 cm top at 0.75 m on no legs, and two floor probes: one under the table, one in the
open beside it. The camera stands low (0.35 m) at the west wall and looks along +X at the floor between the probes, so both
probes are seen under the table top. It is a measuring fixture: the question it serves is whether LuxCore's bounced light
shades the floor under the table, which a later task measures on the layers of `render --measure`.

Two lightings, the same flux (`LIGHT_POWER_W`) and the same geometry but for the light:
- `ceiling`: the whole ceiling is one mesh light facing down; the walls and the table are black (base colour 0), so only
  direct light reaches the floor and the table's shadow under it is the whole answer. The floor is `CEILING_FLOOR_ALBEDO`
  (a black floor would make the direct light over the albedo, which the measurement divides by, undefined).
- `bounce`: the ceiling is a plain surface, and the light is a strip of `Room.cove` facing up, with a `Room.ledge` box under
  it: its light reaches the room only after the ceiling (and the walls) have bounced it. Every surface, the floor too, is
  `Room.reflectance`.
Sun off, sky none, no point light, in both. The mesh lights are not seen by the camera (`visibleToCamera` false).

A probe is a square of the floor, not a thing: `probe_boxes` says which pixels of the render show it, by projecting its
corners through the package's camera (the pinhole LuxCore draws, `scene_loader.apply_camera`); the pixels returned lie wholly
inside the square's image.

    python render-core/tools/bounce_room.py run --out FOLDER [--device gpu|cpu] [--seeds 4]

renders both lightings at the `standard` and `high` presets, each with the shipped firefly clamp and with the clamp off, one
render per seed, with `--measure --no-denoise`, and compares each probe ratio (under the table over the open floor, of the
floor's irradiance) with the estimate of `bounce_estimate.py`; it writes `FOLDER/report.json` (`run`). The irradiance is
(direct + indirect) / albedo of the render's own layers, in both lightings: LuxCore files the hits of an area light that
the BSDF's sampling finds under INDIRECT_DIFFUSE, so direct alone would miss part of the ceiling light's own light. The
direct-only ratio is recorded beside it, for information. The GPU runs through the installed renderer's
`sunroom-render.cmd` (as `plugin/tools/compare.renderer_command` builds its command), the CPU through the Python that runs
this tool (`render-core/.venv`).
"""
import argparse
import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
import time
from dataclasses import asdict, dataclass, replace
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))  # fixturegen: the fixture room it builds on
import fixturegen  # noqa: E402
from sunroom_render.config import load_config, load_overrides  # noqa: E402

LIGHTINGS = ("ceiling", "bounce")
CEILING_FLOOR_ALBEDO = 0.5  # the floor's linear albedo under the ceiling light, whose other surfaces are black
GROUND_GAP_M = -fixturegen.GROUND_TOP_M  # from the floor's top to the ground's top: 1 mm, the scene contract's G3
# Both lightings emit this many watts (a mesh light's `power_W`; lm = W x `lightUnits.luminousEfficacy_lm_per_W`, 13.3):
# 400 W is 5320 lm, about 330 lm/m2 spread over the 16 m2 floor, a lit room. Only the ratio of two layers of one render
# is measured on it, so the value sets the noise, not the answer.
LIGHT_POWER_W = 400.0
TABLE_THICKNESS_M = 0.03  # the table top's thickness; its `top` height is the upper face
CAMERA_POSITION = (0.6, 2.0, 0.35)  # metres; the camera looks along +X, pitched down at the floor between the probes
# 14 degrees horizontal: at the camera's height the probes are seen at 7 to 15 degrees below the horizontal, and the open
# one, 2.6 m away, spans 0.3 degrees of it, which wants 20 px per degree (6 px) for a box of a few pixels; a wider view
# makes it a line
CAMERA_FOV_DEG = 14.0


@dataclass(frozen=True)
class Room:
    """The room's geometry, all lengths in metres, contract frame (Z up, the floor at z 0)."""
    size: tuple = (4.0, 4.0, 2.6)  # x, y, z extents; the floor's corner at the origin
    top: tuple = ((1.5, 1.5), (2.5, 2.5), 0.75)  # the table top: x0 y0, x1 y1, height of its upper face
    cove: tuple = ((0.2, 0.1), (3.8, 0.3), 2.3)  # the emitting strip, facing +Z, along the south wall: x0 y0, x1 y1, height
    ledge: tuple = ((0.0, 0.0), (4.0, 0.4), 2.25, 2.28)  # a box under the strip that hides it from the floor: x0 y0, x1 y1, z0, z1
    reflectance: float = 0.85  # linear albedo of every surface of the bounce room; equals `materials.albedoCap` (a lower cap
    # set through `--tunables` would darken the room's surfaces below it and break the estimate's match)
    under: tuple = (2.0, 2.0)  # a probe's centre on the floor, under the table
    open: tuple = (3.2, 2.0)  # a probe's centre on the floor, in the open
    probe: float = 0.1  # a probe square's side


def _walls(width: float, depth: float, height: float) -> list:
    """The four walls, facing in."""
    return [fixturegen._wall(a, b, 0, height)
            for a, b in (((0, 0), (0, depth)), ((0, depth), (width, depth)), ((width, depth), (width, 0)),
                         ((width, 0), (0, 0)))]


def _quad_up(lo, hi, z: float) -> list:
    """A horizontal quad over (x0, y0) to (x1, y1) at height z, facing up (+Z)."""
    (x0, y0), (x1, y1) = lo, hi
    return [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)]


def _view(room: Room) -> dict:
    """The camera: `CAMERA_POSITION`, looking at the floor midway between the probes (the pitch that keeps both in a narrow
    view), the field of view `CAMERA_FOV_DEG`."""
    aim = ((room.under[0] + room.open[0]) / 2, (room.under[1] + room.open[1]) / 2, 0.0)
    forward = np.asarray(aim) - np.asarray(CAMERA_POSITION)
    return fixturegen._view({"position": CAMERA_POSITION, "forward": forward, "fov_deg": CAMERA_FOV_DEG})


def make_room(folder: Path, lighting: str, room: Room = Room(), width: int = 320, height: int = 240, *,
              floor_albedo: float | None = None, ground_gap: float = GROUND_GAP_M) -> Path:
    """Writes `<lighting>.glb` and `<lighting>.sh3d_render.json` into `folder` (created if missing); returns the JSON's path.

    `lighting` is "ceiling" or "bounce" (the module's docstring). `floor_albedo` (linear, None: the lighting's own,
    `CEILING_FLOOR_ALBEDO` under the ceiling light, `room.reflectance` in the bounce room) overrides the floor's.
    `ground_gap` (metres, above 0) is the distance from the floor's top to the ground plane's top: `GROUND_GAP_M`, 1 mm,
    is contract G3's; any other value moves the ground node of the `.glb` only (the JSON's `topElevation_m` stays the
    schema's constant -0.001), a package for diagnostics outside the contract (the GPU's floor, BL-115)."""
    if lighting not in LIGHTINGS:
        raise ValueError(f"unknown lighting {lighting!r}, not one of {LIGHTINGS}")
    if not ground_gap > 0:
        raise ValueError(f"ground_gap {ground_gap} is not above 0: the ground lies below the floor")
    config = load_config()
    units, draft = config.tunables["lightUnits"], config.tunables["presets"]["draft"]
    width_m, depth_m, height_m = room.size
    ceiling_light = lighting == "ceiling"
    if floor_albedo is None:
        floor_albedo = CEILING_FLOOR_ALBEDO if ceiling_light else room.reflectance
    surface = 0.0 if ceiling_light else room.reflectance  # the walls, the table and the ceiling (an emitter, under the light)

    gltf = fixturegen._Gltf()
    material = {name: gltf.add("materials", fixturegen._material(name, [colour] * 3 + [1])) for name, colour in
                (("floor", floor_albedo), ("paint", surface), ("table", surface), ("ledge", surface), ("cove", surface))}
    material["ground"] = gltf.add("materials", fixturegen._material("ground", fixturegen.GROUND_COLOR + [1]))

    nodes = {
        "ground": gltf.part("ground", [[(x, y, -ground_gap) for x, y, _ in quad] for quad in fixturegen._PARTS["ground"]],
                            material["ground"]),
        "floor": gltf.part("floor", [_quad_up((0, 0), (width_m, depth_m), 0.0)], material["floor"]),
        "ceiling": gltf.part("ceiling", [[(0, 0, height_m), (0, depth_m, height_m), (width_m, depth_m, height_m),
                                          (width_m, 0, height_m)]], material["paint"]),
        "walls": gltf.part("walls", _walls(width_m, depth_m, height_m), material["paint"]),
    }
    (x0, y0), (x1, y1), top = room.top
    nodes["table"] = gltf.triangles("table", [(*fixturegen._soup(fixturegen._box((x0, y0, top - TABLE_THICKNESS_M),
                                                                              (x1, y1, top))), material["table"])])
    if ceiling_light:
        emitter, area_m2 = "ceiling", width_m * depth_m
    else:
        (lx0, ly0), (lx1, ly1), cove_z = room.cove
        (bx0, by0), (bx1, by1), bz0, bz1 = room.ledge
        nodes["ledge"] = gltf.triangles("ledge", [(*fixturegen._soup(fixturegen._box((bx0, by0, bz0), (bx1, by1, bz1))),
                                                    material["ledge"])])
        nodes["cove"] = gltf.part("cove", [_quad_up((lx0, ly0), (lx1, ly1), cove_z)], material["cove"])
        emitter, area_m2 = "cove", (lx1 - lx0) * (ly1 - ly0)
    mesh_light = {"objectId": f"{emitter}-light-1", "node": nodes[emitter],
                  "material": material["paint" if ceiling_light else "cove"], "area_m2": area_m2,
                  "power_W": LIGHT_POWER_W, "color": [1.0, 1.0, 1.0], "visibleToCamera": False,
                  "sh3dPower": fixturegen.SH3D_POWER}

    view = _view(room)
    yfov = 2 * math.atan(math.tan(math.radians(view["fov"]) / 2) * height / width)
    camera = gltf.add("cameras", {"type": "perspective",
                                  "perspective": {"yfov": yfov, "aspectRatio": width / height, "znear": 0.01}})
    nodes["camera"] = gltf.node(name="camera", camera=camera, translation=view["position"], rotation=view["rotation"])
    gltf.doc["buffers"] = [{"byteLength": len(gltf.data)}]
    glb = fixturegen.pack_glb(gltf.doc, bytes(gltf.data))

    render = fixturegen._render_json(units, draft, nodes, hashlib.sha256(glb).hexdigest(), LIGHT_POWER_W, width, height,
                                     False, False, sources=[], view=view)
    render["gltf"]["uri"] = f"{lighting}.glb"
    render["source"]["homeName"] = f"bounce room ({lighting})"
    render["source"]["plugin"] = {"name": "bounce_room", "version": "0.1.0"}
    render["lights"]["mesh"] = [mesh_light]
    lit = ["ceiling"] if ceiling_light else ["cove"]
    objects = [("sh3d:ground", "ground", ["ground"]), ("room-1", "room", ["floor"] + ([] if ceiling_light else ["ceiling"])),
               ("wall-1", "wall", ["walls"]), ("table-1", "furniture", ["table"]),
               (mesh_light["objectId"], "light", lit)]
    if not ceiling_light:
        objects.insert(4, ("ledge-1", "furniture", ["ledge"]))
    render["objects"] = [{"id": id_, "type": kind, "nodes": [nodes[n] for n in parts], "levelId": None, "name": None}
                         for id_, kind, parts in objects]

    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{lighting}.glb").write_bytes(glb)
    path = folder / f"{lighting}.sh3d_render.json"
    path.write_text(json.dumps(render, indent=2), encoding="utf-8")  # last: a package with its JSON is complete
    return path


def project_points(package: Path, points) -> np.ndarray:
    """Where each point (x, y, z) of frame C, metres, lands in the image of the package at `package` (its JSON): an array
    of (column, row), fractional, the image's top-left corner (0, 0) and pixel k spanning [k, k + 1). The package's camera
    as LuxCore draws it (`scene_loader.apply_camera`): a pinhole at `camera.position`, looking along `forward` with `up`,
    its horizontal field of view across the image's width, square pixels."""
    render = json.loads(Path(package).read_text(encoding="utf-8"))
    camera, image = render["camera"], render["image"]
    forward = np.asarray(camera["forward"], dtype=np.float64)
    forward /= np.linalg.norm(forward)
    right = np.cross(forward, np.asarray(camera["up"], dtype=np.float64))
    right /= np.linalg.norm(right)
    up = np.cross(right, forward)
    offsets = np.asarray(points, dtype=np.float64).reshape(-1, 3) - np.asarray(camera["position"], dtype=np.float64)
    depth = offsets @ forward
    pixels_per_unit = (image["width"] / 2) / math.tan(math.radians(camera["horizontalFov_deg"]) / 2)
    columns = image["width"] / 2 + pixels_per_unit * (offsets @ right) / depth
    rows = image["height"] / 2 - pixels_per_unit * (offsets @ up) / depth
    return np.stack([columns, rows], axis=1)


def probe_boxes(package: Path, room: Room = Room()) -> dict[str, tuple[int, int, int, int]]:
    """Each probe's pixel box `(x0, y0, x1, y1)` in the render of the package at `package` (its JSON), keyed "under" and
    "open": the pixels `x0 <= column < x1` and `y0 <= row < y1` of the image, the top row first (an array's
    `image[y0:y1, x0:x1]`). The probe's corners are projected (`project_points`); the box is the largest one inside the
    square's image, its edges rounded inwards, so every pixel of it lies wholly on the probe: the square is seen with its
    edges parallel to the image's (the camera looks along +X with no roll), its far edge narrower than its near one, so the
    box is as wide as the far edge and as tall as the square's image. `room` is the room the package was made with."""
    half = room.probe / 2
    boxes = {}
    for name, (cx, cy) in (("under", room.under), ("open", room.open)):
        corners = project_points(package, [(cx + dx, cy + dy, 0.0) for dx in (-half, half) for dy in (-half, half)])
        columns, rows = np.sort(corners[:, 0]), np.sort(corners[:, 1])
        boxes[name] = (math.ceil(columns[1]), math.ceil(rows[1]), math.floor(columns[2]), math.floor(rows[2]))
    return boxes


# --- the run: render, read the probes, compare with the estimate ---------------------------------------------------------

PRESETS = ("standard", "high")
CLAMPS = ("shipped", "off")  # the shipped `render.radianceClamp*` (no override), and both at 0 through `--tunables`
ESTIMATE_PATHS = 2_000_000
ESTIMATE_SEED = 1
SIGMAS = 2.0  # a verdict agrees when the means differ by at most this many standard errors of their difference
GPU_IDLE_PERCENT = 20  # the GPU runs a render only while nvidia-smi says it is busy for less than this
GPU_WAIT_LIMIT_S = 1800
GPU_POLL_S = 10
DONE_FIELDS = ("type", "device", "deviceName", "samples", "times", "vramPeakMB", "notes", "stopped")
SLIM_GLOBS = ("*.glb", "*.exr", "preview.png")  # what a render folder does not keep: the scene copy and the big images
SLIM_FOLDERS = ("lux",)


def compare_ratios(renders: list[float], expected: float, expected_se: float) -> dict:
    """The verdict on the ratios of several renders (one per seed) against an estimate `expected` with standard error
    `expected_se` (0 for an exact one): `agree` when the mean differs from `expected` by at most `bar` = 2 x
    sqrt(SD^2 / n + expected_se^2), else `differs`; `gap` is |mean - expected| in units of the bar (1 or less agrees).
    The SD is the renders' sample SD (n - 1)."""
    values = np.asarray(renders, dtype=np.float64)
    if values.size < 2:
        raise ValueError(f"{values.size} render(s): a verdict needs at least two, for their spread")
    if not np.isfinite(values).all() or not math.isfinite(expected) or not math.isfinite(expected_se):
        raise ValueError(f"a ratio is not a finite number: {renders}, {expected}, {expected_se}")
    mean, sd = float(values.mean()), float(values.std(ddof=1))
    bar = SIGMAS * math.sqrt(sd * sd / values.size + expected_se * expected_se)
    difference = mean - expected
    gap = abs(difference) / bar if bar > 0 else (0.0 if difference == 0 else math.inf)
    return {"n": int(values.size), "mean": mean, "sd": sd, "expected": float(expected), "expectedSE": float(expected_se),
            "difference": difference, "bar": bar, "gap": gap, "verdict": "agree" if gap <= 1 else "differs"}


def probe_ratios(layers: dict, boxes: dict, *, allow_dark: bool = False) -> dict:
    """What one render says of the floor: for each probe box (pixels, `probe_boxes`), the irradiance (direct + indirect) /
    albedo of the `measure.npz` layers, per pixel, the mean over the box and the channels, and `ratio` = under / open;
    `directUnder`, `directOpen` and `directRatio` the same for the direct layer alone (`directRatio` None when the open
    probe has no direct light: the bounce lighting's strip is hidden from the floor). ValueError for a box with a pixel
    whose albedo is not above 0 (it is not the floor), or an open probe with no light at all (`ratio` None instead, with
    `allow_dark`: a render at a path depth at which no light has reached the floor yet)."""
    albedo = np.asarray(layers["albedo"], dtype=np.float64)
    direct = np.asarray(layers["direct"], dtype=np.float64)
    total = direct + np.asarray(layers["indirect"], dtype=np.float64)
    seen = {}
    for name, (x0, y0, x1, y1) in boxes.items():
        floor = albedo[y0:y1, x0:x1]
        if floor.size == 0 or not (floor > 0).all():
            raise ValueError(f"the {name} probe's box {(x0, y0, x1, y1)} holds a pixel with no albedo: it is not the floor")
        seen[name] = (float((total[y0:y1, x0:x1] / floor).mean()), float((direct[y0:y1, x0:x1] / floor).mean()))
    if not seen["open"][0] > 0 and not allow_dark:
        raise ValueError("the open probe has no light in the render")
    return {"under": seen["under"][0], "open": seen["open"][0],
            "ratio": seen["under"][0] / seen["open"][0] if seen["open"][0] > 0 else None,
            "directUnder": seen["under"][1], "directOpen": seen["open"][1],
            "directRatio": seen["under"][1] / seen["open"][1] if seen["open"][1] > 0 else None}


def check_boxes(boxes: dict, width: int, height: int) -> None:
    """ValueError for a probe box that is empty or leaves the `width` x `height` image: it would be read from the few
    pixels of it that lie inside (a numpy slice past the edge is not an error)."""
    for name, (x0, y0, x1, y1) in boxes.items():
        if not (0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height):
            raise ValueError(f"the {name} probe's box {(x0, y0, x1, y1)} is empty or outside the {width} x {height} image")


def clamp_off_tunables() -> dict:
    """The `--tunables` object of the clamp-off renders: both firefly clamps (`engine.radiance_clamp` takes the day one
    for a package whose sun is on, the night one for one whose sun is off, the test room's) at 0, which is off."""
    return {"render.radianceClamp": 0, "render.radianceClampNight": 0}


def local_path(path: str) -> Path:
    """A path given as a Windows one (`C:\\...`) as WSL opens it; any other as it is."""
    if re.match(r"^[A-Za-z]:[\\/]", path):
        return Path(subprocess.run(["wslpath", "-u", path], capture_output=True, check=True, text=True).stdout.strip())
    return Path(path)


def windows_path(path: Path) -> str:
    return subprocess.run(["wslpath", "-w", str(path)], capture_output=True, check=True, text=True).stdout.strip()


def require_windows_drive(out: Path) -> None:
    """ValueError when the GPU's folder `out` is not on a Windows drive: the Windows renderer cannot write to a WSL one."""
    if not windows_path(out).startswith(tuple("ABCDEFGHIJKLMNOPQRSTUVWXYZ")):
        raise ValueError(f"{out} is not on a Windows drive: the Windows renderer cannot write there")


def installed_renderer() -> str:
    """The Windows path of the installed renderer's `sunroom-render.cmd`; SystemExit when it is not there."""
    local = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                            "[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false; "
                            "[Console]::Out.Write($env:LOCALAPPDATA)"],
                           capture_output=True, check=True, stdin=subprocess.DEVNULL, cwd="/mnt/c").stdout.decode("utf-8")
    renderer = local + "\\Sunroom\\renderer\\sunroom-render.cmd"
    if not local_path(renderer).is_file():
        sys.exit(f"bounce_room: {renderer} not found: run render-core/tools/install_windows.sh")
    return renderer


def wait_for_idle_gpu() -> None:
    """Returns when `nvidia-smi.exe` says the GPU is busy for less than `GPU_IDLE_PERCENT` %; checks every `GPU_POLL_S`
    seconds for up to `GPU_WAIT_LIMIT_S` and then raises RuntimeError (another program on the GPU spoils a timed render)."""
    waited = 0.0
    while True:
        busy = int(subprocess.run(["nvidia-smi.exe", "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"],
                                  capture_output=True, check=True, text=True, stdin=subprocess.DEVNULL,
                                  cwd="/mnt/c").stdout.split()[0])
        if busy < GPU_IDLE_PERCENT:
            return
        if waited >= GPU_WAIT_LIMIT_S:
            raise RuntimeError(f"the GPU stayed busy ({busy} %) for {GPU_WAIT_LIMIT_S} s")
        log(f"the GPU is {busy} % busy: waiting")
        time.sleep(GPU_POLL_S)
        waited += GPU_POLL_S


def log(message: str) -> None:
    print(f"bounce_room: {message}", file=sys.stderr, flush=True)


def render_command(device: str, renderer: str | None, scene: Path, preset: str, seed: int, tunables: Path | None) -> list:
    """The command of one render: `--measure --no-denoise` at `preset` and `seed` (and `--tunables`, the clamp off). The
    GPU's is `compare.renderer_command`'s, through the installed `sunroom-render.cmd` with Windows paths; the CPU's the
    renderer of this checkout, run by the Python that runs this tool."""
    if device == "gpu":
        command = ["cmd.exe", "/c", "call", renderer, "render", windows_path(scene), "--device", "gpu"]
    else:
        command = [sys.executable, "-m", "sunroom_render", "render", str(scene), "--device", "cpu"]
    command += ["--preset", preset, "--measure", "--no-denoise", "--seed", str(seed)]
    if tunables is not None:
        command += ["--tunables", windows_path(tunables) if device == "gpu" else str(tunables)]
    return command


def render_one(command: list, folder: Path, device: str) -> dict:
    """Runs `command`, its events one JSON line each, stderr into `folder/renderer-stderr.log`; returns the `done` event
    cut to `DONE_FIELDS` and the wall time. RuntimeError for anything but `done` on `device`."""
    last, began = None, time.monotonic()
    with (folder / "renderer-stderr.log").open("wb") as stderr:
        process = subprocess.Popen(command, cwd="/mnt/c" if device == "gpu" else None, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=stderr)
        for raw in process.stdout:
            try:
                last = json.loads(raw.decode("utf-8"))
            except ValueError:
                continue
        process.wait()
    wall_s = time.monotonic() - began
    if not last or last.get("type") != "done":
        raise RuntimeError(f"{folder}: the render did not end done: {last}")
    if last.get("device") != device:
        raise RuntimeError(f"{folder}: rendered on {last.get('device')}, not {device}: {last.get('notes')}")
    return {"done": {key: last[key] for key in DONE_FIELDS if key in last}, "wall_s": round(wall_s, 2)}


def slim(folder: Path) -> None:
    """Deletes what a render folder does not keep: the package's scene copy, the EXR and preview, LuxCore's `lux` folder."""
    for pattern in SLIM_GLOBS:
        for item in folder.glob(pattern):
            item.unlink()
    for name in SLIM_FOLDERS:
        shutil.rmtree(folder / name, ignore_errors=True)


def estimates_for(room: Room, depths: list, paths: int, seed: int, cache: Path | None) -> dict:
    """The estimates the verdicts use, from `bounce_estimate`: for each lighting, `estimate` at each depth in `depths`
    (None: uncapped) and, for the ceiling, `analytic_ceiling_ratio`. Read from `cache` (a JSON this function wrote) when
    it holds the same paths, seed and room and was made by the same `bounce_estimate.py` (its SHA-256 is stored as
    `estimator`; a cache without one, or made by another file, is made again). Keys: "analytic", then
    "<lighting>@<depth>" ("@none" uncapped)."""
    import bounce_estimate  # here, not at the top: it imports this module
    estimator = hashlib.sha256(Path(bounce_estimate.__file__).read_bytes()).hexdigest()
    if cache is not None and cache.is_file():
        stored = json.loads(cache.read_text(encoding="utf-8"))
        wanted = {f"{lighting}@{depth if depth is not None else 'none'}" for lighting in LIGHTINGS for depth in depths}
        same_room = stored["room"] == json.loads(json.dumps(asdict(room)))  # JSON has made the room's tuples lists
        if (stored["paths"] == paths and stored["seed"] == seed and same_room and stored.get("estimator") == estimator
                and wanted <= set(stored["estimates"])):
            log(f"estimates from {cache}")
            return stored
    result = {"paths": paths, "seed": seed, "estimator": estimator, "room": asdict(room),
              "analytic": bounce_estimate.analytic_ceiling_ratio(room), "estimates": {}}
    for lighting in LIGHTINGS:
        for depth in depths:
            began = time.monotonic()
            found = bounce_estimate.estimate(room, lighting, depth=depth, paths=paths, seed=seed)
            found["seconds"] = round(time.monotonic() - began, 1)
            result["estimates"][f"{lighting}@{depth if depth is not None else 'none'}"] = found
            log(f"estimate {lighting} depth {depth}: ratio {found['ratio']:.4f} +- {found['ratioSE']:.4f} ({found['seconds']} s)")
    return result


def render_cached(folder: Path, package: Path, boxes: dict, size: tuple, device: str, renderer: str | None, preset: str,
                  seed: int, tunables: Path | None, keep_all: bool, allow_dark: bool = False,
                  extras: dict | None = None) -> tuple[dict, dict]:
    """One render of `package` (its JSON, with its .glb beside it) in its own `folder`: the `result.json` of a render that
    is already there is read, not rendered again (a run that stopped goes on); otherwise the package is copied in, the GPU
    waited for (`wait_for_idle_gpu`), `render_command` run and the folder slimmed (unless `keep_all`). Returns the record
    (`render_one`'s) and the probes' figures from the folder's `measure.npz` (`probe_ratios` on `boxes`, `allow_dark` as it takes it).
    `size` is the run's (width, height): a stored `measure.npz` of another size, or a folder whose kept package JSON has
    another `.glb` hash (an earlier run at another size or ground gap), is a ValueError, never read.
    `extras` is the run's own `--tunables` (dotted keys, `{}` for none: not the clamp override, which `tunables` adds for
    the clamp-off renders): it is stored in the `result.json`, and a kept render made with other extras is a ValueError
    too, as another package is (a record from before they were stored has none, which is `{}`)."""
    record = folder / "result.json"
    kept = folder / package.name
    wanted = dict(extras or {})
    if record.is_file() and kept.is_file() and package.is_file() and \
            json.loads(kept.read_text(encoding="utf-8"))["gltf"]["sha256"] != \
            json.loads(package.read_text(encoding="utf-8"))["gltf"]["sha256"]:
        raise ValueError(f"{folder} holds a render of another package (another .glb): use a new --out folder")
    if record.is_file():
        stored = json.loads(record.read_text(encoding="utf-8")).get("extras", {})
        if stored != wanted:
            raise ValueError(f"{folder} holds a render made with other --tunables ({stored}) than the run's ({wanted}): "
                             "use a new --out folder")
    if not record.is_file():
        folder.mkdir(parents=True, exist_ok=True)
        stem = package.name.removesuffix(".sh3d_render.json")
        for item in package.parent.glob(f"{stem}.*"):
            shutil.copy2(item, folder / item.name)
        if device == "gpu":
            wait_for_idle_gpu()
        result = render_one(render_command(device, renderer, folder / package.name, preset, seed, tunables), folder, device)
        record.write_text(json.dumps({**result, "extras": wanted}), encoding="utf-8")
        if not keep_all:
            slim(folder)
    width, height = size
    with np.load(folder / "measure.npz") as layers:
        if layers["albedo"].shape != (height, width, 3):
            raise ValueError(f"{folder / 'measure.npz'} holds a {layers['albedo'].shape[1]} x {layers['albedo'].shape[0]} "
                             f"render, the run is {width} x {height}: use a new --out folder")
        seen = probe_ratios({name: layers[name] for name in ("direct", "indirect", "albedo")}, boxes, allow_dark=allow_dark)
    return json.loads(record.read_text(encoding="utf-8")), seen


def run(out: Path, device: str, seeds: int = 4, *, presets=PRESETS, width: int = 640, height: int = 480,
        paths: int = ESTIMATE_PATHS, room: Room = Room(), estimates_from: Path | None = None, keep_all: bool = False,
        ground_gap: float = GROUND_GAP_M, extra_tunables: dict | None = None) -> dict:
    """Renders the test room (`render_command`: both lightings x `presets` x the shipped clamp and clamp off x seeds 1 to
    `seeds`) into `out`, compares each combination's probe ratios with the estimates (`compare_ratios`) and writes
    `out/report.json`, which it returns:
    - `rows`: one per render: lighting, preset, clamp, seed, its folder, `ratio` (`probe_ratios`), the `done` event's
      fields and the wall time;
    - `summary`: one per lighting, preset and clamp: the ratios, their mean and SD, and `comparisons`: the ceiling
      lighting against the analytic ratio ("analytic", the verdict) and the path-traced estimate at the preset's
      `maxPathDepth` ("capped") and with no cap ("uncapped"); the bounce lighting against the estimate at the preset's
      `maxPathDepth` ("capped", the verdict) and with no cap ("uncapped"); `verdict`, `gap` and `against` copy the
      verdict's;
    - `estimates`, `boxes`, the room, the size, `groundGap_m`, `tunables` (`extra_tunables`).
    `ground_gap` is `make_room`'s (metres from the floor to the ground plane; the default is contract G3's 1 mm).
    `extra_tunables` (dotted keys, as `render --tunables` takes them, e.g. {"geometry.groundTile_m": 0}) is set for every
    render of the run, the clamp-off ones too: an A/B of one setting on the installed renderer; each render's `result.json`
    keeps them as `extras`.
    A render folder that already holds its `result.json` is not rendered again (a run that stopped goes on), unless it was
    made with other extras or another package: that is a ValueError (`render_cached`). Each render
    folder is slimmed unless `keep_all`."""
    config = load_config()
    depth = {preset: int(config.tunables["presets"][preset]["maxPathDepth"]) for preset in presets}
    out = Path(out)
    renderer = installed_renderer() if device == "gpu" else None
    if device == "gpu":
        require_windows_drive(out)  # before the folder is made: a refused run leaves nothing behind
    out.mkdir(parents=True, exist_ok=True)
    packages = {lighting: make_room(out / "packages", lighting, room, width, height, ground_gap=ground_gap)
                for lighting in LIGHTINGS}
    boxes = probe_boxes(packages["ceiling"], room)
    assert boxes == probe_boxes(packages["bounce"], room)  # one camera, one view: the same pixels in both lightings
    check_boxes(boxes, width, height)
    extra = dict(extra_tunables or {})
    tunables_file = out / "tunables-clamp-off.json"
    tunables_file.write_text(json.dumps({**clamp_off_tunables(), **extra}), encoding="utf-8")
    extra_file = None
    if extra:
        extra_file = out / "tunables-extra.json"
        extra_file.write_text(json.dumps(extra), encoding="utf-8")
    estimates = estimates_for(room, sorted(set(depth.values())) + [None], paths, ESTIMATE_SEED,
                              estimates_from or out / "estimates.json")
    (out / "estimates.json").write_text(json.dumps(estimates, indent=2), encoding="utf-8")

    rows = []
    for lighting in LIGHTINGS:
        for preset in presets:
            for clamp in CLAMPS:
                for seed in range(1, seeds + 1):
                    folder = out / lighting / f"{preset}-{clamp}-seed{seed}"
                    log(f"{lighting} {preset} clamp {clamp} seed {seed} ({len(rows) + 1})")
                    result, seen = render_cached(folder, packages[lighting], boxes, (width, height), device, renderer, preset, seed,
                                                 tunables_file if clamp == "off" else extra_file, keep_all, extras=extra)
                    rows.append({"lighting": lighting, "preset": preset, "clamp": clamp, "seed": seed,
                                 "folder": folder.relative_to(out).as_posix(), **seen, **result})

    summary = []
    for lighting in LIGHTINGS:
        for preset in presets:
            for clamp in CLAMPS:
                mine = [r for r in rows if (r["lighting"], r["preset"], r["clamp"]) == (lighting, preset, clamp)]
                ratios = [r["ratio"] for r in mine]
                capped = estimates["estimates"][f"{lighting}@{depth[preset]}"]
                uncapped = estimates["estimates"][f"{lighting}@none"]
                comparisons = {"capped": compare_ratios(ratios, capped["ratio"], capped["ratioSE"]),
                               "uncapped": compare_ratios(ratios, uncapped["ratio"], uncapped["ratioSE"])}
                if lighting == "ceiling":
                    comparisons = {"analytic": compare_ratios(ratios, estimates["analytic"], 0.0), **comparisons}
                against = "analytic" if lighting == "ceiling" else "estimate"
                chosen = comparisons["analytic" if lighting == "ceiling" else "capped"]
                direct = [r["directRatio"] for r in mine if r["directRatio"] is not None]
                summary.append({"lighting": lighting, "preset": preset, "clamp": clamp, "maxPathDepth": depth[preset],
                                "ratios": ratios, "mean": chosen["mean"], "sd": chosen["sd"], "against": against,
                                "verdict": chosen["verdict"], "gap": chosen["gap"], "comparisons": comparisons,
                                "directRatios": direct, "directMean": float(np.mean(direct)) if direct else None,
                                "directSD": float(np.std(direct, ddof=1)) if len(direct) > 1 else None,
                                "directUnderMean": float(np.mean([r["directUnder"] for r in mine])),
                                "directOpenMean": float(np.mean([r["directOpen"] for r in mine])),
                                "wallMean_s": float(np.mean([r["wall_s"] for r in mine])),
                                "samplesMean": float(np.mean([r["done"]["samples"] for r in mine]))})
    report = {"device": device, "date": time.strftime("%Y-%m-%d %H:%M:%S"), "size": [width, height], "seeds": seeds,
              "room": asdict(room), "groundGap_m": ground_gap, "tunables": extra, "boxes": boxes, "estimates": estimates,
              "rows": rows, "summary": summary}
    (out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def sweep(out: Path, device: str, depths: list, seeds: int = 4, *, preset: str = "standard", width: int = 640,
          height: int = 480, paths: int = 500_000, room: Room = Room(), keep_all: bool = False,
          ground_gap: float = GROUND_GAP_M) -> dict:
    """The bounce lighting rendered at each path depth of `depths` (2 or more: at depth 1 neither the render nor the
    estimate has light on the floor) and compared with `bounce_estimate.estimate` at the same depth: which depths agree.
    The depth is the preset's `maxPathDepth`, set for the render through `--tunables` (`presets.<preset>.maxPathDepth`),
    the shipped clamp, `seeds` renders each. Writes `out/sweep.json` (returned): per depth the renders' ratios, mean and
    SD, the estimate, `compare_ratios`' verdict, and `scale` = the render's mean irradiance (direct + indirect over
    albedo, `under` and `open`) over the estimate's (radiance 1): the same number at every depth and under and open
    when only the depth differs. `ground_gap` is `make_room`'s."""
    out = Path(out)
    renderer = installed_renderer() if device == "gpu" else None
    if device == "gpu":
        require_windows_drive(out)  # before the folder is made: a refused run leaves nothing behind
    out.mkdir(parents=True, exist_ok=True)
    package = make_room(out / "packages", "bounce", room, width, height, ground_gap=ground_gap)
    boxes = probe_boxes(package, room)
    check_boxes(boxes, width, height)
    estimates = estimates_for(room, list(depths), paths, ESTIMATE_SEED, out / "estimates.json")
    (out / "estimates.json").write_text(json.dumps(estimates, indent=2), encoding="utf-8")
    rows, summary = [], []
    for depth in depths:
        tunables = out / f"tunables-depth{depth}.json"
        tunables.write_text(json.dumps({f"presets.{preset}.maxPathDepth": depth}), encoding="utf-8")
        mine = []
        for seed in range(1, seeds + 1):
            folder = out / "bounce" / f"depth{depth}-seed{seed}"
            log(f"bounce depth {depth} seed {seed}")
            result, seen = render_cached(folder, package, boxes, (width, height), device, renderer, preset, seed,
                                         tunables, keep_all, allow_dark=True)
            mine.append({"depth": depth, "seed": seed, "folder": folder.relative_to(out).as_posix(), **seen, **result})
        rows += mine
        found = estimates["estimates"][f"bounce@{depth}"]
        ratios = [r["ratio"] for r in mine]
        # a render with no light on the open probe has no ratio: "dark" (the estimate has light there at this depth)
        verdict = (compare_ratios(ratios, found["ratio"], found["ratioSE"]) if None not in ratios
                   else {"verdict": "dark", "n": len(mine), "mean": None, "sd": None, "expected": found["ratio"],
                         "expectedSE": found["ratioSE"], "gap": None})
        summary.append({"depth": depth, "ratios": ratios, **verdict,
                        "underScale": float(np.mean([r["under"] for r in mine])) / found["under"],
                        "openScale": float(np.mean([r["open"] for r in mine])) / found["open"],
                        "samplesMean": float(np.mean([r["done"]["samples"] for r in mine]))})
    report = {"device": device, "date": time.strftime("%Y-%m-%d %H:%M:%S"), "preset": preset, "size": [width, height],
              "seeds": seeds, "groundGap_m": ground_gap, "boxes": boxes, "estimates": estimates, "rows": rows,
              "summary": summary}
    (out / "sweep.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def _room_options(command) -> None:
    command.add_argument("--under", type=_point, help="the under probe's centre on the floor, X,Y metres (default: the room's)")
    command.add_argument("--open", dest="open_", type=_point, help="the open probe's centre, X,Y metres (default: the room's)")
    command.add_argument("--ground-gap", type=float, default=GROUND_GAP_M,
                         help="metres from the floor to the ground plane below it (default 0.001, contract G3; a diagnostic "
                              "package otherwise)")


def _point(text: str) -> tuple:
    x, y = (float(v) for v in text.split(","))
    return (x, y)


def _room_of(args) -> Room:
    """The default room with the probes `--under` and `--open` moved, if given."""
    room = Room()
    return replace(room, under=args.under or room.under, open=args.open_ or room.open)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    runner = commands.add_parser("run", help="render the test room and compare it with its estimate (report.json)")
    runner.add_argument("--out", required=True, help="the run folder (WSL or Windows path; on a Windows drive for the GPU)")
    runner.add_argument("--device", choices=("gpu", "cpu"), default="gpu")
    runner.add_argument("--seeds", type=int, default=4, help="renders per lighting, preset and clamp (seeds 1 to N)")
    runner.add_argument("--presets", default=",".join(PRESETS))
    runner.add_argument("--width", type=int, default=640)
    runner.add_argument("--height", type=int, default=480)
    runner.add_argument("--paths", type=int, default=ESTIMATE_PATHS, help="paths of each estimate")
    runner.add_argument("--estimates", type=Path, help="an estimates.json of an earlier run to reuse (same room, paths, seed)")
    runner.add_argument("--keep-all", action="store_true", help="do not delete the render folders' glb, exr, preview, lux")
    runner.add_argument("--tunables", type=Path, help="a JSON object of dotted keys (render --tunables) set for every render of "
                                                      "the run, e.g. {\"geometry.groundTile_m\": 0}: an A/B on the installed renderer")
    for command in (runner,):
        _room_options(command)
    swept = commands.add_parser("sweep", help="render the bounce lighting at several path depths (sweep.json)")
    swept.add_argument("--out", required=True)
    swept.add_argument("--device", choices=("gpu", "cpu"), default="gpu")
    swept.add_argument("--depths", default="2,3,4,6,8,12,16,24,48", help="path depths, 2 or more")
    swept.add_argument("--seeds", type=int, default=4)
    swept.add_argument("--preset", default="standard")
    swept.add_argument("--width", type=int, default=640)
    swept.add_argument("--height", type=int, default=480)
    swept.add_argument("--paths", type=int, default=500_000, help="paths of each estimate")
    swept.add_argument("--keep-all", action="store_true")
    _room_options(swept)
    args = parser.parse_args(argv)
    if args.seeds < 2:
        parser.error("--seeds: a verdict needs at least 2")
    if args.command == "sweep":
        depths = [int(d) for d in args.depths.split(",")]
        if min(depths) < 2:
            parser.error("--depths: 2 or more")
        report = sweep(local_path(args.out), args.device, depths, args.seeds, preset=args.preset, width=args.width,
                       height=args.height, paths=args.paths, room=_room_of(args), keep_all=args.keep_all,
                       ground_gap=args.ground_gap)
        for entry in report["summary"]:
            print(f"depth {entry['depth']:3d} mean {entry['mean'] or 0:.4f} sd {entry['sd'] or 0:.4f} estimate "
                  f"{entry['expected']:.4f} {entry['verdict']} (gap {entry['gap'] or 0:.2f}) scale under "
                  f"{entry['underScale']:.3f} open {entry['openScale']:.3f}")
        return 0
    report = run(local_path(args.out), args.device, args.seeds, presets=tuple(args.presets.split(",")), width=args.width,
                 height=args.height, paths=args.paths, room=_room_of(args), estimates_from=args.estimates,
                 keep_all=args.keep_all, ground_gap=args.ground_gap,
                 extra_tunables=load_overrides(local_path(str(args.tunables))) if args.tunables else None)
    for entry in report["summary"]:
        print(f"{entry['lighting']:8s} {entry['preset']:8s} clamp {entry['clamp']:8s} mean {entry['mean']:.4f} "
              f"sd {entry['sd']:.4f}  {entry['against']:8s} {entry['comparisons'][next(iter(entry['comparisons']))]['expected']:.4f}"
              f"  {entry['verdict']} (gap {entry['gap']:.2f})")
    return 0


if __name__ == "__main__":
    import bounce_room as _module  # not this file as `__main__`: bounce_estimate imports bounce_room, a second copy of it

    sys.exit(_module.main())
