# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The lenses' own checks (AC-16-2, AC-05-1, BL-008; Plan 7): what a Spherical render of a known scene looks like, on the CPU
or the GPU, through the scene loader's own camera (`scene_loader.apply_camera`).

    render-core/.venv/bin/python render-core/tools/lens_check.py [--device cpu|gpu] [--width W]

WSL: `render-core/.venv` (its LuxCore sees the CUDA GPU too, so `--device gpu` renders on it there; checked 12 Dec 2026).
Windows: the installed renderer's Python, `"$R/python/python.exe" "$(wslpath -w render-core/tools/lens_check.py)" --device
gpu`, which imports the installed `sunroom_render`. The default device is the CPU, the default width 1024 (the image is
W x W/2, as a panorama's is, TH-25).

The scene: a sphere of radius 50 m round the camera, black below its equator and white above (the white half is an emitter:
a closed sphere cannot be lit from outside), seen by a Spherical lens (360 degrees, forward +Y, up +Z). Prints one JSON line,

    {"device": "cpu", "renderer": "0.8.0", "checks": {"shape": {"size": [W, H], "expected": [W, W/2], "pass": true},
                                                      "horizon": {"row": 257.0, "expected": 257.0, "pass": true},
                                                      "skyColour": {"error": 9e-05, "bar": 0.05, "pass": true}}}

and exits 1 when a check fails (or the device cannot render).

- `shape`: the film is exactly W x W/2.
- `horizon`: per column, the sub-pixel row (the top row is 0, pixel centres at r + 0.5) where the image crosses half its
  white, then the median of the columns, within `checks.horizonErrorMax_rows` of the expected row (the GPU's verdict on
  AC-16-2). The environment camera's horizon lies on the middle row on the GPU (W/4 of W/2
  rows) and one row lower on the CPU (spike D5, `docs/audit/lenses/gpu-spike/report.md` section 3: 256.0 and 257.0 at
  1024 x 512, 16.0 and 17.0 at 64 x 32; the CPU's rays are one row too high, audit 2026-11-28-luxcore-lens-tools section 2).
  The CPU's offset is accepted and recorded in the contract.
- `skyColour` (BL-008, AC-12-3): the sky picture the scene loader lights a scene with, seen through the environment camera
  with no geometry (a 64 x 32 map of four colours: red, green, blue and grey), against `sky_colour_image`, the colour the
  tone step paints in a Spherical render's windows. The error is the largest |rendered - colour ** 2.2| (LuxCore's `infinite`
  light decodes the picture with gamma 2.2) over the pixels inside a block of the map (`sky_colour_error`), at most
  `checks.skyColourErrorMax` of full scale. The CPU's one-row offset leaves the pixels inside a block inside it. An error counts
  where the pixels beside it carry it too (`shared_error`): LuxCore's film now and then reads a single pixel at 1 + 1/32 of its
  colour, 0.03125 of full scale at 32 samples, which is no mapping or colour error (9e-05 at 64 and at 1024 wide on the CPU).
"""
import argparse
import io
import json
import math
import os
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import pyluxcore
from PIL import Image

from sunroom_render import __version__, devices, lenses, scene_loader
from sunroom_render.config import load_config
from sunroom_render.contract import Package
from sunroom_render.glb import Gltf
from sunroom_render.sky_colour import camera_rays, sky_colour_image

DEVICES = ("cpu", "gpu")
HORIZON_ROW_OFFSET = {"gpu": 0, "cpu": 1}  # rows below the middle row, top row first (D5)
DEFAULT_WIDTH = 1024
MIN_WIDTH = 64  # the horizon's crossing is searched four rows each side of the middle row; the sky map's blocks need room
SAMPLES = 32
PATH_DEPTH = 4
SPHERE_RADIUS_M = 50.0
SPHERE_STACKS, SPHERE_SECTORS = 90, 180  # latitude rings every 2 degrees, so one of them is the equator, exactly
SKY_MAP_SIZE = (64, 32)  # the sky picture's columns and rows (`sky_map`)
SKY_FORWARD = [-1.0, -0.5, 0.3]  # the sky check's camera looks along this, turned and a little up: no block lines up with the grid
SKY_COLOURS = {"red": (255, 0, 0), "green": (0, 255, 0), "blue": (0, 0, 255), "grey": (128, 128, 128)}
WAIT_S = 900  # a cold GPU start compiles its kernels for about 2 minutes (TH-03)


def expected_row(device: str, width: int) -> float:
    """The row the horizon crosses on `device`: the middle row of a width x width/2 image, plus the device's offset."""
    return width / 4 + HORIZON_ROW_OFFSET[device]


def horizon_render(width: int) -> dict:
    """The package's `render` block (camera and image only) that `scene_loader.apply_camera` takes for this scene."""
    return {"camera": {"lens": lenses.SPHERICAL, "position": [0.0, 0.0, 0.0], "forward": [0.0, 1.0, 0.0],
                       "up": [0.0, 0.0, 1.0], "horizontalFov_deg": 90.0},
            "image": {"width": width, "height": width // 2}}


def horizon_scene(width: int, render: dict | None = None) -> pyluxcore.Scene:
    """The sphere round the camera, its camera set by `apply_camera` from `render` (default: `horizon_render(width)`, the
    Spherical lens)."""
    scene = pyluxcore.Scene()
    props = pyluxcore.Properties()
    theta = np.linspace(0.0, math.pi, SPHERE_STACKS + 1)
    phi = np.linspace(0.0, 2 * math.pi, SPHERE_SECTORS, endpoint=False)
    points = np.stack([SPHERE_RADIUS_M * np.outer(np.sin(theta), np.cos(phi)),
                       SPHERE_RADIUS_M * np.outer(np.sin(theta), np.sin(phi)),
                       SPHERE_RADIUS_M * np.outer(np.cos(theta), np.ones_like(phi))], axis=-1).reshape(-1, 3)
    index = np.arange((SPHERE_STACKS + 1) * SPHERE_SECTORS).reshape(SPHERE_STACKS + 1, SPHERE_SECTORS)
    next_sector = (np.arange(SPHERE_SECTORS) + 1) % SPHERE_SECTORS
    a, b = index[:-1].ravel(), index[:-1][:, next_sector].ravel()
    c, d = index[1:].ravel(), index[1:][:, next_sector].ravel()
    triangles = np.concatenate([np.stack([a, c, b], axis=1), np.stack([b, c, d], axis=1)])
    corners = points[triangles]
    centre = corners.mean(axis=1)
    normal = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    outward = (normal * centre).sum(axis=1) > 0
    triangles[outward] = triangles[outward][:, [0, 2, 1]]  # facing in: LuxCore emits from the front only
    halves = {"white": triangles[centre[:, 2] > 0], "black": triangles[centre[:, 2] <= 0]}
    values: dict[str, object] = {}
    for name, faces in halves.items():
        scene.DefineMesh(name, scene_loader._rows(points), scene_loader._rows(faces), None, None, None, None)
        values |= {f"scene.materials.{name}.type": "matte", f"scene.materials.{name}.kd": [0.0, 0.0, 0.0],
                   f"scene.objects.{name}.shape": name, f"scene.objects.{name}.material": name}
    values |= {"scene.materials.white.emission": [1.0, 1.0, 1.0], "scene.materials.white.emission.normalizebycolor": False}
    scene_loader._set(props, values)
    scene.Parse(props)
    scene_loader.apply_camera(scene, horizon_render(width) if render is None else render)
    return scene


def settings(device: str, width: int, height: int) -> pyluxcore.Properties:
    """LuxCore's settings for a short render of the film's RGB: PATHCPU, or PATHOCL on the first CUDA GPU."""
    # One pixel per Sobol bucket, as the engine sets it (`RenderJob._settings`, the grid pattern): at LuxCore's 16 the GPU's
    # samples are biased at small sizes (the horizon at 64 x 32 came out 15.88, not 16.0)
    values: dict[str, object] = {"renderengine.type": "PATHOCL" if device == "gpu" else "PATHCPU", "sampler.type": "SOBOL",
                                 "sampler.sobol.bucketsize": 1, "path.pathdepth.total": PATH_DEPTH, "batch.haltspp": SAMPLES,
                                 "film.width": width, "film.height": height,
                                 "film.outputs.0.type": "RGB", "film.outputs.0.filename": "lens-check.exr"}  # never written
    if device == "gpu":
        probe = devices.probe()
        selection = devices.cuda_selection(pyluxcore.GetOpenCLDeviceList())
        if selection is None:
            raise RuntimeError("no CUDA GPU found")
        values |= {"opencl.cpu.use": False, "opencl.gpu.use": True, "opencl.devices.select": selection[0],
                   "opencl.native.threads.count": 0}
        if probe.optix:
            values |= {"context.cuda.optix.enable": True, "accelerator.type": "OPTIX"}
    else:
        values["film.opencl.enable"] = False  # a CPU render leaves the GPU alone
    props = pyluxcore.Properties()
    for name, value in values.items():
        props.Set(pyluxcore.Property(name, value))
    return props


def render_rgb(scene: pyluxcore.Scene, device: str, width: int, height: int) -> np.ndarray:
    """Linear RGB, (height, width, 3) float32, top row first, of `scene` rendered to its halt on `device`."""
    devices.init_luxcore()
    session = pyluxcore.RenderSession(pyluxcore.RenderConfig(settings(device, width, height), scene))
    session.Start()
    began = time.monotonic()
    while True:
        time.sleep(0.02)
        session.UpdateStats()
        if session.HasDone() or time.monotonic() - began > WAIT_S:
            break
    session.Stop()
    image = np.zeros((height, width, 3), dtype=np.float32)
    session.GetFilm().GetOutputFloat(pyluxcore.FilmOutputType.RGB, image)
    return np.ascontiguousarray(image[::-1])  # LuxCore's rows run bottom-up


def horizon_image(device: str, width: int) -> np.ndarray:
    """The horizon scene's render on `device`: (width // 2, width, 3), top row first."""
    return render_rgb(horizon_scene(width), device, width, width // 2)


def horizon_rows(image: np.ndarray) -> np.ndarray:
    """Per column, the sub-pixel row (top row 0, pixel centres at r + 0.5) where the image crosses half its white: white read
    three pixels above the middle row, black two below, the crossing searched from four above to three below (NaN: none)."""
    luminance = image @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float64)
    mid = image.shape[0] // 2
    rows = []
    for column in range(luminance.shape[1]):
        v = luminance[:, column]
        threshold = 0.5 * (v[mid - 3] + v[mid + 2])
        found = np.nan
        for r in range(mid - 4, mid + 4):
            if v[r] >= threshold > v[r + 1]:
                found = r + 0.5 + (v[r] - threshold) / (v[r] - v[r + 1])
                break
        rows.append(found)
    return np.asarray(rows)


def median_row(image: np.ndarray) -> float:
    """The median over the columns that cross, NaN when none does."""
    rows = horizon_rows(image)
    found = rows[np.isfinite(rows)]
    return float(np.median(found)) if len(found) else math.nan


def horizon_row(device: str, width: int) -> float:
    """The median horizon row of the horizon scene on `device` (top row 0), as the module docstring defines it."""
    return median_row(horizon_image(device, width))


def sky_map() -> np.ndarray:
    """The sky picture of the sky colour check, (rows, columns, 3) uint8: grey, with a red block at its horizontal centre and a
    green one at a quarter of its width, both on the horizon (the middle quarter of its rows), and its top quarter blue (from
    45 degrees up to the zenith). The map of test_scene_loader's `sky_map`."""
    columns, rows = SKY_MAP_SIZE
    pixels = np.full((rows, columns, 3), SKY_COLOURS["grey"], dtype=np.uint8)
    block = slice(rows // 2 - rows // 8, rows // 2 + rows // 8)
    for column, colour in ((columns // 2, "red"), (columns // 4, "green")):
        pixels[block, column - columns // 16:column + columns // 16] = SKY_COLOURS[colour]
    pixels[:rows // 4] = SKY_COLOURS["blue"]
    return pixels


def shared_error(error: np.ndarray, inside: np.ndarray) -> float:
    """The largest of `error` (height, width) over the `inside` pixels (boolean), counting an error only where every `inside`
    pixel of its 3 x 3 neighbourhood has at least as much: the smallest error in each such neighbourhood, then the largest of
    those (NaN when no pixel is `inside`). LuxCore's film now and then gives one pixel one sample more than the average it
    halts at, so that pixel reads (1 + 1 / samples) of its colour: an error of 0.03125 of full scale on a blue pixel at 32
    samples (1 to 4 of the 479,000 pixels inside a block at 1024 wide, one run in about twenty at 64 with the error up to 0.18).
    A mapping or colour error is shared by the pixels beside it (a block of the map is at least 5 x 5 pixels inside), so
    neighbouring pixels carry it and it counts in full."""
    counted = np.where(inside, error, np.inf)
    padded = np.pad(counted, 1, mode="edge")
    height, width = counted.shape
    smallest = np.minimum.reduce([padded[r:r + height, c:c + width] for r in range(3) for c in range(3)])
    smallest = smallest[inside]
    return float(smallest.max()) if len(smallest) else math.nan


def sky_colour_error(device: str, width: int) -> float:
    """The sky picture through the environment camera against `sky_colour_image`, on `device`: the largest
    |rendered radiance / gain - colour ** 2.2| over the pixels of a width x width/2 panorama that lie inside a block of the
    map (the pixel and the 5 x 5 round it one of the four colours exactly; LuxCore's pixel filter reaches two pixels, and it
    blends texels in linear light where `sky_colour_image` blends their sRGB values), as
    test_BL_008_AC_12_3_the_equirect_sky_colour_matches_the_rendered_sky measures it, less the film's single pixels with one
    sample too many (`shared_error`). The whole sphere is in view, so the
    world's zenith and nadir are too, where LuxCore's lookup blends the picture's top row with its bottom one: the pixels
    within half a texel and two pixels of either are left out. NaN when the four colours are not all inside a block (the
    panorama is too small for the map)."""
    height = width // 2
    tunables = load_config().tunables
    gain = tunables["sky"]["textureGain"] * tunables["sky"]["textureNightFactor"]  # what the loader gives a night sky texture
    pixels = sky_map()
    picture = io.BytesIO()
    Image.fromarray(pixels).save(picture, format="PNG")
    texture = {"image": 0, "xOffset": 0.0, "mirroredBelowHorizon": True, "gain": tunables["sky"]["textureGain"]}
    render = {"image": {"width": width, "height": height},
              "camera": {"lens": lenses.SPHERICAL, "position": [0.0, 0.0, 1.5], "forward": SKY_FORWARD, "up": [0.0, 0.0, 1.0],
                         "horizontalFov_deg": 100.0},
              "environment": {"sun": {"enabled": False}, "sky": {"mode": "texture", "texture": texture}},
              "lights": {"point": [], "mesh": [], "area": []}}
    package = Package(render, Gltf({"materials": []}, [], [picture.getvalue()]), None)
    with tempfile.TemporaryDirectory() as work:  # the loader writes the map's file here; the scene is rendered before it goes
        scene, _ = scene_loader.build_scene(package, Path(work), load_config())
        rendered = render_rgb(scene, device, width, height) / gain
    expected = sky_colour_image(pixels, render["camera"], width, height)
    classes = np.full((height, width), -1)
    for index, colour in enumerate(SKY_COLOURS.values()):
        classes[np.abs(expected - np.asarray(colour) / 255).max(axis=2) < 1e-3] = index
    padded = np.pad(classes, 2, mode="edge")
    inside = np.all([padded[r:r + height, c:c + width] == classes for r in range(5) for c in range(5)], axis=0) & (classes >= 0)
    pole = 180 / SKY_MAP_SIZE[1] / 2 + 2 * max(360 / width, 180 / height)  # degrees from the zenith and the nadir
    inside &= np.abs(camera_rays(render["camera"], width, height)[..., 2]) < math.cos(math.radians(pole))
    if {int(c) for c in np.unique(classes[inside])} != set(range(len(SKY_COLOURS))):
        return math.nan
    error = np.abs(rendered - expected ** scene_loader.SKY_TEXTURE_GAMMA).max(axis=2)
    return shared_error(error, inside)


def run_checks(device: str, width: int) -> dict[str, dict]:
    """The checks of the renders on `device`: `shape` and `horizon` of one render of the horizon scene, and `skyColour` of
    one of the sky picture."""
    checks = load_config().tunables["checks"]
    image = horizon_image(device, width)
    height = width // 2
    row, expected = median_row(image), expected_row(device, width)
    error, bar = sky_colour_error(device, width), checks["skyColourErrorMax"]
    return {"shape": {"size": [image.shape[1], image.shape[0]], "expected": [width, height],
                      "pass": image.shape[:2] == (height, width)},
            "horizon": {"row": None if math.isnan(row) else round(row, 3), "expected": expected,
                        "pass": bool(abs(row - expected) <= checks["horizonErrorMax_rows"])},
            "skyColour": {"error": None if math.isnan(error) else round(error, 5), "bar": bar, "pass": bool(error <= bar)}}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Checks of the Spherical lens on a known scene (AC-16-2, AC-05-1).")
    parser.add_argument("--device", choices=DEVICES, default="cpu")
    parser.add_argument("--width", type=int, default=DEFAULT_WIDTH, help="the panorama's width; its height is half (default: %(default)s)")
    args = parser.parse_args(argv)
    if args.width < MIN_WIDTH or args.width % 2:
        parser.error(f"--width must be even and at least {MIN_WIDTH}")
    report: dict[str, object] = {"device": args.device, "renderer": __version__}
    try:
        checks = run_checks(args.device, args.width)
    except Exception as error:  # a device that cannot render is a failed check, not a crash
        report["error"] = f"{type(error).__name__}: {error}"
        print(json.dumps(report))
        return 1
    report["checks"] = checks
    print(json.dumps(report))
    return 0 if all(check["pass"] for check in checks.values()) else 1


if __name__ == "__main__":
    code = main()
    # pyluxcore 2.10.1 can segfault when Python shuts down after `Init`: end the process here, as the renderer's own
    # `exit_process` does (protocol.py).
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)
