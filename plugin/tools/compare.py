# SPDX-License-Identifier: GPL-2.0-or-later
"""GPU renders beside SunFlow's (UC-31): the comparison packages rendered on the Windows GPU and laid out side by side.

    render-core/.venv/bin/python plugin/tools/compare.py [--cases ID,...] [--preset standard]
    render-core/.venv/bin/python plugin/tools/compare.py --calibration [--cases ID,...] [--from RUN]
    render-core/.venv/bin/python plugin/tools/compare.py --summary RUN [--no-sky FOLDER]

``ComparisonWinTest`` (``windows_test.sh --select ComparisonWinTest``) leaves, per case, a folder
``plugin/build/windows-out/compare/<id>/`` with the GPU package (``<name>.sh3d_render.json`` and its ``.glb``) and a
``case.json`` that names the SunFlow reference (``sunflowPng``, a Windows path). This tool copies each package to
``%LOCALAPPDATA%\\Sunroom\\compare\\<yyyyMMdd-HHmmss>\\<id>\\gpu\\``, renders it there with the installed renderer's CLI
(``sunroom-render.cmd render``, one case at a time; never in ``...\\Sunroom\\jobs``) and writes, per case, into
``<run>\\<id>\\``:

- ``sunflow.png``: the reference;
- ``gpu-fixed.png``: the GPU image at the fixed exposure that matches SunFlow's mean luminance: sRGB of
  ``clip(2^ev * radiance)``, ``ev`` being ``matched_ev``;
- ``gpu-auto.png``: the renderer's own ``final.png`` (its automatic exposure).

The run folder gets ``index.html`` (the three images side by side per case, with the numbers) and ``report.json``:
``{"run", "preset", "cases": {<id>: {"matchedEV", "patchRatios", "logAverageLuminance", "render_s", "notes"}}}``, after
every case, so a stopped run keeps what it has. ``matchedEV`` and ``patchRatios`` are None, and ``notes`` says why,
for a case that could not be compared. ``logAverageLuminance`` is the L̄ of the renderer's automatic exposure,
``sunroom_render.tone.log_average_luminance`` of the GPU radiance with the tunables of ``config/tunables.json``
(Rec. 709 luminance, black pixels counted at ``tone.luminanceFloor``): the value ``tone.referenceLuminance`` is set
from (the median of the golden day homes'). ``render_s`` is the renderer's ``done.times.render_s``. The GPU radiance
is the job's ``final.npz`` (``sunroom_render.linear_image``).

``--calibration`` renders only the calibration homes (``ComparisonWinTest`` with ``-Dsunroom.calibration=true``
leaves a ``patches.json`` beside each of their packages) into ``<yyyyMMdd-HHmmss>-calibration``, then measures each
patch (24 x 24 px boxes of ``patches.json``): the mean of SunFlow's ``lin()`` and of the GPU's linear radiance
(``final.npz``), SunFlow clipped when any channel of any of its pixels there is at ``CLIP_LEVEL`` or more. It writes
``calibration.json`` (the patches and the rows) and ``calibration.md``, the ratio table of contract §8 step 5
(``calibration_rows``). ``--calibration --from RUN`` measures a run folder already rendered, rendering nothing.

``--summary RUN [--no-sky FOLDER]`` prints the tone, sky and night figures of contract §13 for a run folder
(``look_summary``; the regions are ``LOOK_BOXES``), reading only: the GPU images are its ``final.npz`` toned with
``config/tunables.json``. It also prints each case's ``grain`` (``clean_check.grain`` of that image, UC-20) and
``nightGrainOverDay``.

Luminance is Rec. 709; ``lin()`` is the sRGB decode. Needs NumPy, Pillow and ``sunroom_render``, all in
``render-core/.venv``, and, to render, the renderer installed (``render-core/tools/install_windows.sh``). Prints the
report as one JSON object on stdout (progress on stderr); exit 1 when a case could not be compared.
"""
import argparse
import html
import json
import math
import shutil
import statistics
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from urllib.parse import quote

import numpy as np
from PIL import Image

from sunroom_render import tone
from sunroom_render.linear_image import LinearImage

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "render-core" / "tools"))
import clean_check  # noqa: E402  (grain: one definition with the plugin's ImageMetrics.grain)

CASES = REPO / "plugin" / "build" / "windows-out" / "compare"
TUNABLES = REPO / "config" / "tunables.json"
DEFAULT_PRESET = "standard"
CLIP_LEVEL = 250  # a SunFlow pixel with a channel at 250 or more is clipped: its colour says little about its light
GRID = (4, 3)  # patch ratios: columns, rows (a 4:3 image gives square cells)
_REC709 = np.array([0.2126, 0.7152, 0.0722])


def log(message):
    print("compare: " + message, file=sys.stderr, flush=True)


# ---- the numbers ----

def decode(encoded) -> np.ndarray:
    """The sRGB decode (IEC 61966-2-1) of values in 0..1: float64 of the same shape."""
    encoded = np.asarray(encoded, dtype=np.float64)
    return np.where(encoded <= 0.04045, encoded / 12.92, ((encoded + 0.055) / 1.055) ** 2.4)


def lin(rgb8) -> np.ndarray:
    """The sRGB decode of 8-bit values: float64 in 0..1 of the same shape."""
    return decode(np.asarray(rgb8, dtype=np.float64) / 255)


def srgb(linear) -> np.ndarray:
    """The sRGB encode of linear values in 0..1, rounded to 8 bits (uint8)."""
    linear = np.asarray(linear, dtype=np.float64)
    encoded = np.where(linear <= 0.0031308, 12.92 * linear, 1.055 * np.power(linear, 1 / 2.4) - 0.055)
    return np.rint(encoded * 255).astype(np.uint8)


def luminance(rgb) -> np.ndarray:
    """Rec. 709 luminance of linear RGB (..., 3) -> (...)."""
    return np.asarray(rgb, dtype=np.float64) @ _REC709


def matched_ev(gpu_radiance, sunflow_rgb8) -> float:
    """log2 of SunFlow's mean linear luminance over the GPU's mean luminance, over the pixels where SunFlow is below
    CLIP_LEVEL in every channel: the EV that, applied to the GPU radiance, matches SunFlow's mean brightness. A
    ValueError says why when there is nothing to compare."""
    if np.shape(gpu_radiance) != np.shape(sunflow_rgb8):
        raise ValueError(f"image shape {np.shape(gpu_radiance)} (GPU) is not {np.shape(sunflow_rgb8)} (SunFlow)")
    kept = (np.asarray(sunflow_rgb8) < CLIP_LEVEL).all(axis=-1)
    if not kept.any():
        raise ValueError(f"every SunFlow pixel is clipped ({CLIP_LEVEL} or more in a channel): nothing to compare")
    sunflow_mean = luminance(lin(sunflow_rgb8))[kept].mean()
    gpu_mean = luminance(gpu_radiance)[kept].mean()
    if sunflow_mean <= 0 or gpu_mean <= 0:
        raise ValueError("the " + ("SunFlow" if sunflow_mean <= 0 else "GPU") + " image is black where it is compared")
    return math.log2(sunflow_mean / gpu_mean)


def patch_ratios(gpu_radiance, ev, sunflow_rgb8, grid=GRID) -> list[list[float]]:
    """Per cell of the grid (columns, rows; the result is rows of columns), the GPU's mean luminance times 2^ev over
    SunFlow's mean linear luminance. NaN for a cell where SunFlow is black."""
    gpu = luminance(gpu_radiance) * 2.0 ** ev
    sunflow = luminance(lin(sunflow_rgb8))
    columns, rows = grid
    ys = np.linspace(0, gpu.shape[0], rows + 1).astype(int)
    xs = np.linspace(0, gpu.shape[1], columns + 1).astype(int)
    ratios = []
    for row in range(rows):
        ratios.append([])
        for column in range(columns):
            cell = (slice(ys[row], ys[row + 1]), slice(xs[column], xs[column + 1]))
            reference = sunflow[cell].mean()
            ratios[-1].append(float(gpu[cell].mean() / reference) if reference > 0 else math.nan)
    return ratios


def gpu_fixed(gpu_radiance, ev) -> np.ndarray:
    """sRGB of clip(2^ev * radiance), 8-bit."""
    return srgb(np.clip(np.asarray(gpu_radiance, dtype=np.float64) * 2.0 ** ev, 0, 1))


def log_average_luminance(gpu_radiance) -> float:
    """The L̄ of the renderer's automatic exposure: `sunroom_render.tone.log_average_luminance` with the tunables of
    config/tunables.json (a black pixel counts as `tone.luminanceFloor`; NaN, written as null, for an image with no
    finite pixel)."""
    return tone.log_average_luminance(gpu_radiance, json.loads(TUNABLES.read_text(encoding="utf-8")))


# ---- one case ----

@dataclass
class Case:
    id: str
    package: Path  # the `.sh3d_render.json` of the GPU package, in WSL
    sunflow_png: Path  # the reference, in WSL
    info: dict  # case.json


def read_cases(root: Path, ids: list[str] | None = None, convert: Callable[[str], Path] | None = None) -> list[Case]:
    """The cases under `root` (`<id>/case.json` beside the package), in the order of `ids` or by id. `convert` turns the
    Windows path of `sunflowPng` into one that WSL opens (default `wslpath -u`)."""
    convert = convert or wsl_path
    cases = {}
    for case_json in sorted(Path(root).glob("*/case.json")):
        info = json.loads(case_json.read_text(encoding="utf-8"))
        packages = sorted(case_json.parent.glob("*.sh3d_render.json"))
        if len(packages) != 1:
            raise RuntimeError(f"{case_json.parent} holds {len(packages)} packages, not one")
        cases[info["id"]] = Case(info["id"], packages[0], convert(info["sunflowPng"]), info)
    return [cases[i] for i in ids if i in cases] if ids is not None else list(cases.values())


def compare_case(case: Case, run: Path, render: Callable[[Path, Path], dict]) -> dict:
    """Renders the case into `run/<id>/gpu/` with `render(package, folder)` (which returns the renderer's `done` event
    and leaves final.png and final.npz in `folder`) and writes its three images. Returns its report entry; a case
    that cannot be rendered or compared gets None numbers and says why in `notes`."""
    folder = run / case.id
    report = {"matchedEV": None, "patchRatios": None, "logAverageLuminance": None, "render_s": None, "notes": []}
    notes = report["notes"]
    if not case.sunflow_png.is_file():
        notes.append(f"no SunFlow reference at {case.sunflow_png}: run ComparisonWinTest first")
        return report
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(case.sunflow_png, folder / "sunflow.png")
    gpu = folder / "gpu"
    gpu.mkdir(exist_ok=True)
    try:
        done = render(case.package, gpu)
        report["render_s"] = done["times"]["render_s"]
        notes += done["notes"]
        shutil.copyfile(gpu / "final.png", folder / "gpu-auto.png")
        if not (gpu / "final.npz").is_file():  # a renderer from before UC-31 saves no linear image
            raise RuntimeError("the job wrote no final.npz: the installed renderer is too old to write it "
                               "(run render-core/tools/install_windows.sh)")
        radiance = LinearImage.load(gpu / "final.npz").radiance
        report["logAverageLuminance"] = log_average_luminance(radiance)
        with Image.open(case.sunflow_png) as image:
            sunflow = np.asarray(image.convert("RGB"))
        ev = matched_ev(radiance, sunflow)
        report["matchedEV"] = ev
        report["patchRatios"] = patch_ratios(radiance, ev, sunflow)
        Image.fromarray(gpu_fixed(radiance, ev)).save(folder / "gpu-fixed.png")
    except (RuntimeError, ValueError, OSError) as error:
        notes.append(f"{type(error).__name__}: {error}")
    return report


# ---- the run folder ----

def _json_safe(value):
    """`value` with every NaN or infinite float replaced by None and NumPy scalars made Python ones, for strict JSON."""
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    return value


def write_report(run: Path, reports: dict, preset: str) -> None:
    (run / "report.json").write_text(
        json.dumps(_json_safe({"run": run.name, "preset": preset, "cases": reports}), indent=2, ensure_ascii=False)
        + "\n", encoding="utf-8")


def _number(value, spec):
    return "n/a" if value is None or not math.isfinite(value) else format(value, spec)


def write_index(run: Path, reports: dict) -> None:
    """index.html: per case SunFlow, the GPU at the matched fixed exposure and the GPU at the renderer's automatic
    exposure side by side, then the numbers and the patch ratios (GPU at the matched EV over SunFlow, 1.00 = equal)."""
    parts = ["<!doctype html>", '<meta charset="utf-8">', f"<title>SunFlow and GPU, {html.escape(run.name)}</title>",
             "<style>body{font:14px sans-serif;margin:16px;background:#fff;color:#111}"
             "figure{margin:0 8px 8px 0;display:inline-block;vertical-align:top}"
             "img{width:420px;max-width:30vw;display:block}figcaption{color:#444}"
             "table{border-collapse:collapse}td{border:1px solid #bbb;padding:2px 8px;text-align:right}"
             "section{margin-bottom:32px}</style>", f"<h1>SunFlow and GPU, {html.escape(run.name)}</h1>"]
    for case_id, report in reports.items():
        ev = report["matchedEV"]
        parts += [f"<section><h2>{html.escape(case_id)}</h2>"]
        for name, caption in (("sunflow", "SunFlow"),
                              ("gpu-fixed", "GPU, fixed exposure" + ("" if ev is None else f" ({ev:+.2f} EV)")),
                              ("gpu-auto", "GPU, automatic exposure (the renderer's final.png)")):
            parts.append(f'<figure><img src="{quote(case_id)}/{name}.png" alt="{caption}">'
                         f"<figcaption>{html.escape(caption)}</figcaption></figure>")
        parts.append(f"<p>matched EV {_number(ev, '+.2f')} &middot; log-average luminance "
                     f"{_number(report['logAverageLuminance'], '.4g')} &middot; render {_number(report['render_s'], '.1f')} s</p>")
        if report["patchRatios"]:
            rows = "".join("<tr>" + "".join(f"<td>{_number(ratio, '.2f')}</td>" for ratio in row) + "</tr>"
                           for row in report["patchRatios"])
            parts.append(f"<table>{rows}</table>")
        parts += [f"<p>{html.escape(note)}</p>" for note in report["notes"]]
        parts.append("</section>")
    (run / "index.html").write_text("\n".join(parts) + "\n", encoding="utf-8")


# ---- calibration (contract §8: AC-11-3, AC-19-1) ----

PATCHES_FILE = "patches.json"  # beside a calibration package (ComparisonWinTest, CalibrationScenes.patchesJson)
TOLERANCE = 0.10  # every ratio within 10 % of its expected value (Phase 2 Plan 2, Task 11, Step 2)
CEILING_REFERENCE = 0xD0  # SH3D's default ceiling and home light channel: colour factor 1 (contract §7, §8)
SUNFLOW_CEILING_DROP_CM = 25  # SunFlow's ceiling light: a 20 cm sphere 25 cm under the ceiling (PR:347-353)
GPU_CEILING_DROP_CM = 1  # the GPU's: the room outline 0.01 m under the ceiling, facing down (contract §8)
CEILING_CELLS = 200  # the ceiling light's outline is integrated over this many cells a side
POWERS = (1, 0.5, 0.25)
POINT_COLOURS = ("white", "red", "warm")
CHANNELS = "rgb"


def power_name(power) -> str:
    """A power as the case ids write it: 1, 0.5, 0.25 (CalibrationScenes.powerName)."""
    return str(int(power)) if float(power).is_integer() else str(float(power))


def _hex_bytes(colour: str) -> np.ndarray:
    return np.array([int(colour[i:i + 2], 16) for i in (1, 3, 5)], dtype=np.float64)


def light_colours(light: dict) -> tuple[list[float], list[float]]:
    """(SunFlow's colour, the contract's linear colour) of a calibration light, per channel, 1 = white. SunFlow scales
    a point source by its colour bytes (PR:1423-1428), a mesh light by its diffuse colour as Java 3D holds it
    (PR:788-790) and the ceiling light by its colour / 0xD0 (PR:347-353); the contract by lin() of the same (§8)."""
    if light["type"] == "point":
        colour = _hex_bytes(light["colour"])
        sunflow, contract = colour / 255, lin(colour)
    elif light["type"] == "mesh":
        sunflow = np.asarray(light["diffuse"], dtype=np.float64)
        contract = decode(sunflow)
    elif light["type"] == "ceiling":
        colour = _hex_bytes(light["colour"])
        sunflow, contract = colour / CEILING_REFERENCE, lin(colour) / lin(np.array([CEILING_REFERENCE]))[0]
    else:
        raise ValueError(f"unknown light type {light['type']!r}")
    return [float(value) for value in sunflow], [float(value) for value in contract]


def luminance_factor(lights: list[dict]) -> float:
    """What the contract's colours do to a case's luminance against SunFlow's: Y(lin(c)) / Y(c) (ruling: expected GPU
    ratio = SunFlow's x lin(c)/c of the colours involved). For several lights, their mean; calib-mixed gives both of
    its lights the same colour so that they share it."""
    factors = [float(luminance(np.array(contract)) / luminance(np.array(sunflow)))
               for sunflow, contract in map(light_colours, lights)]
    return sum(factors) / len(factors)


def measure_patches(sunflow_rgb8, radiance, patches: list[dict]) -> dict:
    """Per patch (patches.json's `box`: x, y, width, height in pixels): the mean of SunFlow's lin() and of the GPU's
    linear radiance per channel, their Rec. 709 luminance, and whether SunFlow is clipped there (any channel of any
    pixel at CLIP_LEVEL or more)."""
    measured = {}
    for patch in patches:
        x, y, width, height = patch["box"]
        sunflow = np.asarray(sunflow_rgb8)[y:y + height, x:x + width].reshape(-1, 3)
        gpu = np.asarray(radiance, dtype=np.float64)[y:y + height, x:x + width].reshape(-1, 3)
        sunflow_rgb = lin(sunflow).mean(axis=0)
        gpu_rgb = gpu.mean(axis=0)
        measured[patch["name"]] = {
            "world_cm": patch.get("world_cm"),
            "sunflow": {"rgb": [float(v) for v in sunflow_rgb], "Y": float(luminance(sunflow_rgb)),
                        "clipped": bool((sunflow >= CLIP_LEVEL).any())},
            "gpu": {"rgb": [float(v) for v in gpu_rgb], "Y": float(luminance(gpu_rgb))}}
    return measured


def irradiance_per_watt_point(centre, point, normal) -> float:
    """Direct irradiance at `point` (surface `normal`) per watt of a point light at `centre`, unoccluded: cos / 4 pi d²
    (a sphere light seen from many radii away)."""
    to_light = np.asarray(centre, dtype=np.float64) - np.asarray(point, dtype=np.float64)
    distance = float(np.linalg.norm(to_light))
    return max(0.0, float(np.dot(normal, to_light)) / distance) / (4 * math.pi * distance ** 2)


def irradiance_per_watt_ceiling(side, height, point, normal, cells=CEILING_CELLS) -> float:
    """Direct irradiance at `point` (surface `normal`) per watt of a one-sided Lambertian square [0, side]² at
    `height`, facing down, unoccluded (the GPU's ceiling light, contract §8): radiance 1 / (pi area), integrated over
    `cells` x `cells` cells at their centres."""
    step = side / cells
    centres = (np.arange(cells) + 0.5) * step
    qx, qy = np.meshgrid(centres, centres)
    d = np.stack([qx - point[0], qy - point[1], np.full_like(qx, height - point[2])], axis=-1)
    distance2 = (d ** 2).sum(axis=-1)
    cos_emitter = np.clip(d[..., 2], 0, None) / np.sqrt(distance2)
    cos_receiver = np.clip(d @ np.asarray(normal, dtype=np.float64), 0, None) / np.sqrt(distance2)
    return float((cos_emitter * cos_receiver / distance2).sum() * step * step / (math.pi * side * side))


def _normal(world, room) -> list[float]:
    """The inward normal of the room surface a calibration patch lies on (CalibrationScenes: floor or a wall)."""
    side = room["side_cm"]
    x, y, z = world
    for at, normal in ((z == 0, [0, 0, 1]), (y == side, [0, -1, 0]), (x == side, [-1, 0, 0]), (y == 0, [0, 1, 0]),
                       (x == 0, [1, 0, 0])):
        if at:
            return normal
    raise ValueError(f"patch at {world} cm is on no surface of a {side} cm room")


def _geometry(case: dict, patch: str) -> float:
    """The GPU's over SunFlow's direct irradiance per watt at the patch, for a case's light: 1 but for the ceiling
    light, which is SunFlow's sphere and the GPU's soft light over the ceiling (T3)."""
    light = case["lights"][0]
    if light["type"] != "ceiling":
        return 1.0
    room = case["room"]
    side, height = room["side_cm"], room["height_cm"]
    world = case["patches"][patch]["world_cm"]
    normal = _normal(world, room)
    sphere = irradiance_per_watt_point([side / 2, side / 2, height - SUNFLOW_CEILING_DROP_CM], world, normal)
    return irradiance_per_watt_ceiling(side, height - GPU_CEILING_DROP_CM, world, normal) / sphere


def _row(check, light, pair, cases, a, b, patch_a, patch_b=None, factor=1.0, geometry=None) -> dict | None:
    """One ratio row: case a's patch over case b's, SunFlow's and the GPU's luminance, the expected GPU ratio
    (SunFlow's x `factor`), the error, and, where the two engines' lights differ in shape, `geometry` and the expected
    ratio at equal flux (expected x geometry). None when a case was not measured. A black patch (luminance 0 in either
    engine) makes a failed row (`within` False, no error) whose note names it."""
    patch_b = patch_b or patch_a
    if a not in cases or b not in cases:
        return None
    pa, pb = cases[a]["patches"][patch_a], cases[b]["patches"][patch_b]
    clipped = [f"{case} {name}" for case, name, patch in ((a, patch_a, pa), (b, patch_b, pb))
               if patch["sunflow"]["clipped"]]
    black = [f"{label} {case} {name}" for case, name, patch in ((a, patch_a, pa), (b, patch_b, pb))
             for engine, label in (("gpu", "GPU"), ("sunflow", "SunFlow")) if not patch[engine]["Y"] > 0]
    row = {"check": check, "light": light, "pair": pair, "cases": a if a == b else f"{a} / {b}",
           "patch": patch_a if patch_a == patch_b else f"{patch_a} / {patch_b}", "sunflow": None, "expected": None,
           "gpu": None, "error": None, "within": None, "geometry": geometry, "expectedEqualFlux": None,
           "errorEqualFlux": None, "leftOut": "", "note": ""}
    if clipped:
        row["leftOut"] = "left out: SunFlow clipped in " + ", ".join(clipped)
        if pb["gpu"]["Y"] > 0:
            row["gpu"] = pa["gpu"]["Y"] / pb["gpu"]["Y"]
        return row
    if black:
        row["within"] = False
        row["note"] = "black patch: " + ", ".join(black)
        return row
    gpu = row["gpu"] = pa["gpu"]["Y"] / pb["gpu"]["Y"]
    row["sunflow"] = pa["sunflow"]["Y"] / pb["sunflow"]["Y"]
    row["expected"] = row["sunflow"] * factor
    row["error"] = gpu / row["expected"] - 1
    row["within"] = abs(row["error"]) <= TOLERANCE
    if geometry is not None:
        row["expectedEqualFlux"] = row["expected"] * geometry
        row["errorEqualFlux"] = gpu / row["expectedEqualFlux"] - 1
    return row


def _hue_rows(cases, case_id, light_name) -> list[dict]:
    """The GPU's chroma of a single-light case against the contract's linear colour, per patch: the other channels
    over green, or over red when the contract colour has no green. SunFlow's chroma is listed beside it."""
    if case_id not in cases:
        return []
    case = cases[case_id]
    sunflow_colour, contract = light_colours(case["lights"][0])
    reference = 1 if contract[1] > 0 else 0
    rows = []
    for patch_name, patch in case["patches"].items():
        gpu_reference = patch["gpu"]["rgb"][reference]
        sunflow_reference = patch["sunflow"]["rgb"][reference]
        clipped = patch["sunflow"]["clipped"]
        for channel in (c for c in range(3) if c != reference):
            expected = contract[channel] / contract[reference]
            row = {"check": "hue", "light": light_name, "pair": f"{CHANNELS[channel]}/{CHANNELS[reference]}",
                   "cases": case_id, "patch": patch_name, "sunflow": None, "expected": expected, "gpu": None,
                   "error": None, "within": False, "geometry": None, "expectedEqualFlux": None,
                   "errorEqualFlux": None, "leftOut": "", "note": ""}
            if not gpu_reference > 0:
                row["note"] = f"black patch: GPU {case_id} {patch_name} ({CHANNELS[reference]} is 0)"
                rows.append(row)
                continue
            row["gpu"] = patch["gpu"]["rgb"][channel] / gpu_reference
            row["error"] = row["gpu"] / expected - 1 if expected else row["gpu"] - expected
            row["within"] = abs(row["error"]) <= TOLERANCE
            if clipped:
                row["note"] = "SunFlow clipped there"
            elif not sunflow_reference > 0:
                row["note"] = "SunFlow black there"
            else:
                row["sunflow"] = patch["sunflow"]["rgb"][channel] / sunflow_reference
                if sunflow_colour[reference]:
                    row["note"] = f"SunFlow's colour {sunflow_colour[channel] / sunflow_colour[reference]:.4g}"
            rows.append(row)
    return rows


def calibration_rows(cases: dict) -> list[dict]:
    """The calibration table of contract §8 step 5 from measured cases ({id: {"lights", "room", "patches"}}, ids as
    CalibrationScenes names them): the P² law (P 1 vs 0.5 and 0.5 vs 0.25), colour vs white, mesh vs point (separate
    homes and calib-mixed), ceiling vs point and √area across 9, 16 and 36 m², and hue per colour. Each row: SunFlow's
    ratio, the expected GPU ratio (SunFlow's x lin(c)/c of the colours involved, `luminance_factor`), the GPU's, the
    error and whether it is within TOLERANCE; a SunFlow patch at CLIP_LEVEL leaves its row out and says so."""
    def factor(a, b):
        return luminance_factor(cases[a]["lights"]) / luminance_factor(cases[b]["lights"])

    def point(power, colour):
        return f"calib-point-{power_name(power)}-{colour}"

    def mesh(power):
        return f"calib-mesh-{power_name(power)}"

    rows = []
    lights = [(f"point {colour}", lambda power, colour=colour: point(power, colour)) for colour in POINT_COLOURS]
    for light, case in lights + [("mesh", mesh)]:
        for high, low in zip(POWERS, POWERS[1:]):
            for patch in ("floor", "wall"):
                rows.append(_row("P² law", light, f"P {power_name(high)} / {power_name(low)}", cases, case(high),
                                 case(low), patch, factor=1.0))
    for colour in POINT_COLOURS[1:]:
        for power in POWERS:
            for patch in ("floor", "wall"):
                a, b = point(power, colour), point(power, "white")
                if a in cases and b in cases:
                    rows.append(_row("colour vs white", f"point {colour}", f"P {power_name(power)}", cases, a, b,
                                     patch, factor=factor(a, b)))
    for power in POWERS:
        for patch in ("floor", "wall"):
            a, b = mesh(power), point(power, "white")
            if a in cases and b in cases:
                rows.append(_row("mesh vs point", "mesh / point white", f"P {power_name(power)}", cases, a, b, patch,
                                 factor=factor(a, b)))
    if "calib-mixed" in cases:
        mixed = cases["calib-mixed"]
        row = _row("mixed: mesh vs point", "mesh / point", f"P {power_name(mixed['lights'][0]['power'])}", cases,
                   "calib-mixed", "calib-mixed", "floor-mesh", "floor-point")
        own = [luminance_factor([light]) for light in mixed["lights"]]
        row["note"] = f"colour factors {', '.join(f'{f:.4f}' for f in own)} (the same colour: expected = SunFlow's)"
        rows.append(row)
    for a, b, check, pair in (("calib-ceiling-16", point(0.5, "white"), "ceiling vs point", "16 m² / P 0.5"),
                              ("calib-ceiling-36", "calib-ceiling-16", "√area", "36 / 16 m²"),
                              ("calib-ceiling-16", "calib-ceiling-9", "√area", "16 / 9 m²")):
        for patch in ("floor", "wall"):
            if a in cases and b in cases:
                rows.append(_row(check, "ceiling" if check == "√area" else "ceiling / point white", pair, cases, a, b,
                                 patch, factor=factor(a, b),
                                 geometry=_geometry(cases[a], patch) / _geometry(cases[b], patch)))
    for power in POWERS:
        for colour in POINT_COLOURS:
            rows += _hue_rows(cases, point(power, colour), f"point {colour}")
        rows += _hue_rows(cases, mesh(power), "mesh")
    return [row for row in rows if row is not None]


def _cell(value, spec="", percent=False) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "yes" if value else "**no**"
    return f"{value * 100:+.1f} %" if percent else format(value, spec)


def calibration_table(rows: list[dict]) -> str:
    """The rows as a Markdown table (contract §8 step 5)."""
    lines = ["| Check | Light | Pair | Patch | Cases | SunFlow | Expected GPU | GPU | Error | Within 10 % "
             "| Geometry | Equal-flux expected | Equal-flux error | Note |",
             "| --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: | --- | ---: | ---: | ---: | --- |"]
    for row in rows:
        note = "; ".join(text for text in (row["leftOut"], row["note"]) if text)
        lines.append("| " + " | ".join([
            row["check"], row["light"], row["pair"], row["patch"], row["cases"], _cell(row["sunflow"], ".4g"),
            _cell(row["expected"], ".4g"), _cell(row["gpu"], ".4g"), _cell(row["error"], percent=True),
            _cell(row["within"]), _cell(row["geometry"], ".4g"), _cell(row["expectedEqualFlux"], ".4g"),
            _cell(row["errorEqualFlux"], percent=True), note]) + " |")
    return "\n".join(lines) + "\n"


def measure_case(folder: Path) -> dict:
    """A calibration case from its run folder: `patches.json`, `sunflow.png` and `gpu/final.npz`."""
    patches = json.loads((folder / PATCHES_FILE).read_text(encoding="utf-8"))
    with Image.open(folder / "sunflow.png") as image:
        sunflow = np.asarray(image.convert("RGB"))
    radiance = LinearImage.load(folder / "gpu" / "final.npz").radiance
    return {"lights": patches["lights"], "room": patches["room"],
            "patches": measure_patches(sunflow, radiance, patches["patches"])}


def measure_case_safely(folder: Path, report: dict) -> dict | None:
    """`measure_case`, or None with a note in `report["notes"]` when the case cannot be measured (a file missing or
    unreadable, a patches.json that is not what CalibrationScenes writes), so that a batch goes on."""
    try:
        return measure_case(folder)
    except (OSError, ValueError, KeyError, TypeError, IndexError) as error:
        report["notes"].append(f"{folder.name}: cannot measure the patches: {type(error).__name__}: {error}")
        return None


def write_calibration(run: Path, measured: dict) -> list[dict]:
    """calibration.json (the measured patches and the rows) and calibration.md (the table) in the run folder."""
    rows = calibration_rows(measured)
    (run / "calibration.json").write_text(
        json.dumps(_json_safe({"run": run.name, "cases": measured, "rows": rows}), indent=2, ensure_ascii=False)
        + "\n", encoding="utf-8")
    (run / "calibration.md").write_text(calibration_table(rows), encoding="utf-8")
    return rows


# ---- the look summary (Task 11 step 3: AC-31-1, AC-12-3; contract §13) ----

LOOK_IMAGE_SIZE = (1024, 768)  # width, height of the comparison images the boxes refer to (ComparisonCases)
# The regions behind the tone, sky and night figures of contract §13, which names this table: pixels from the image's
# top left corner, (x0, y0, x1, y1) with x1 and y1 left out, chosen by looking at both engines' images (Task 11).
# "window": a box round all of a home's windows as the camera sees them (rule (c)); "sky": inside the sky seen
# through the windows in both engines (the visible-sky check, by day; Example7's also at night); "wall": a lamp-lit
# wall at night.
LOOK_BOXES = {
    "window": {"tiny-flat-35m2": ((0, 0, 152, 224),), "example7": ((0, 0, 352, 336),)},
    "sky": {"tiny-flat-35m2": ((4, 4, 76, 70),), "example7": ((200, 8, 310, 100),)},
    "wall": {"example7-night": ((560, 30, 700, 110),)},
}
DAY_CASES = ("example7", "modern-flat", "tiny-flat-35m2", "alps-hotel", "modern-flat-ceiling-off")  # rule (a)
GOLDEN_DAY_CASES = ("example7", "modern-flat", "tiny-flat-35m2", "alps-hotel")  # tone.referenceLuminance's median
NIGHT_PAIRS = {"example7-night": "example7", "modern-flat-night": "modern-flat"}  # rule (b): a night and its day
NIGHT_SKY_CASE = "example7-night"  # the night factor's rule


def mean_display_luminance(rgb8, mask=None) -> float:
    """The mean over the pixels (all, or those of `mask`) of the Rec. 709 luminance of lin() of an 8-bit image."""
    values = luminance(lin(rgb8))
    return float(values.mean() if mask is None else values[mask].mean())


def box_mask(shape, boxes) -> np.ndarray:
    """(height, width) booleans, True inside any of `boxes` (LOOK_BOXES' form)."""
    mask = np.zeros(shape[:2], dtype=bool)
    for x0, y0, x1, y1 in boxes:
        mask[y0:y1, x0:x1] = True
    return mask


def _toned(folder: Path, tunables: dict) -> tuple[np.ndarray, LinearImage]:
    """A case's GPU image as the renderer shows it with `tunables`: tone.display of gpu/final.npz, offset 0."""
    image = LinearImage.load(folder / "gpu" / "final.npz")
    return tone.display(image, 0.0, tunables)[0], image


def _night_cases(run: Path, cases, notes: list[str]) -> list[str]:
    """The `cases` whose package in `run`, `<case>/gpu/*.sh3d_render.json`, has `environment.sun.enabled` false. A case
    with no package is not one; one whose package cannot be read adds a note to `notes` and is not one either."""
    night = []
    for case in cases:
        packages = sorted((run / case / "gpu").glob("*.sh3d_render.json"))
        if not packages:
            continue
        try:
            sun = json.loads(packages[0].read_text(encoding="utf-8"))["environment"]["sun"]["enabled"]
        except (OSError, ValueError, KeyError, TypeError) as error:
            notes.append(f"{case}: cannot read the sun setting of {packages[0].name}: {type(error).__name__}: {error}")
            continue
        if not sun:
            night.append(case)
    return night


def look_summary(run: Path, tunables: dict, no_sky: Path | None = None) -> dict:
    """The tone, sky and night figures of contract §13 from a run folder, reading only: per case the mean display
    luminance of the GPU image (`final.npz` toned with `tunables`, which is the renderer's own final.png when it runs
    with them) and of SunFlow's PNG, and L-bar (over the pixels the automatic exposure keeps: unlit and sky pixels
    left out, `tone.left_out`); (a) the day cases' GPU over SunFlow ratios and their median; (b) each
    night's GPU mean display luminance over its day's; (c) per window case, the pixels with a channel at 255 inside its
    window boxes and anywhere, as fractions of the image; the sky boxes' GPU over SunFlow display luminance; for
    NIGHT_SKY_CASE its sky and lamp-lit wall display luminance and the mean linear luminance of its room (the pixels
    outside its home's window boxes), and with `no_sky` (a case folder of the same night rendered with no sky) the
    same of that render and how much the sky adds to the room; (d) per case the grain (`clean_check.grain`, UC-20: the
    share of the pixels in flat areas that are bright dots) of the GPU image as shown (the toned `final.npz`, as for
    the other figures), and `nightGrainOverDay`: the largest grain of the night cases (those whose package,
    `<case>/gpu/*.sh3d_render.json`, has `environment.sun.enabled` false, whether or not they are in NIGHT_PAIRS) over
    the largest of the DAY_CASES present, None when either side is empty or the day maximum is 0. Figures only, no
    pass marks; `notes` names an image that is not LOOK_IMAGE_SIZE, the size the boxes refer to, and a package whose
    sun setting cannot be read (that case is then not a night case)."""
    gpu, sunflow, radiance, lbar = {}, {}, {}, {}
    for folder in sorted(path for path in Path(run).iterdir() if (path / "gpu" / "final.npz").is_file()
                         and (path / "sunflow.png").is_file()):
        gpu[folder.name], image = _toned(folder, tunables)
        radiance[folder.name] = image.radiance
        lbar[folder.name] = tone.log_average_luminance(image.radiance, tunables, tone.left_out(image))
        with Image.open(folder / "sunflow.png") as png:
            sunflow[folder.name] = np.asarray(png.convert("RGB"))
    mean = {case: {"gpu": mean_display_luminance(gpu[case]), "sunflow": mean_display_luminance(sunflow[case])}
            for case in gpu}
    for figures in mean.values():
        figures["ratio"] = figures["gpu"] / figures["sunflow"]
    day = {case: mean[case]["ratio"] for case in DAY_CASES if case in mean}
    golden = [lbar[case] for case in GOLDEN_DAY_CASES if case in lbar]
    summary = {
        "run": str(run), "tone": tunables["tone"], "meanDisplayLuminance": mean, "logAverageLuminance": lbar,
        "referenceLuminance": {"median": statistics.median(golden) if golden else None,
                               "of": [case for case in GOLDEN_DAY_CASES if case in lbar]},
        "a": {"dayRatios": day, "median": statistics.median(day.values()) if day else None},
        "b": {night: mean[night]["gpu"] / mean[home]["gpu"] for night, home in NIGHT_PAIRS.items()
              if night in mean and home in mean},
        "c": {}, "sky": {}, "nightSky": {},
        "notes": [f"{case}: {image.shape[1]} x {image.shape[0]}, not the {LOOK_IMAGE_SIZE[0]} x {LOOK_IMAGE_SIZE[1]} "
                  "the boxes refer to" for case, image in gpu.items()
                  if (image.shape[1], image.shape[0]) != LOOK_IMAGE_SIZE]}
    summary["grain"] = {case: clean_check.grain(image) for case, image in gpu.items()}
    night_cases = _night_cases(Path(run), gpu, summary["notes"])
    day_grain = [summary["grain"][case] for case in DAY_CASES if case in gpu]
    summary["nightGrainOverDay"] = (max(summary["grain"][case] for case in night_cases) / max(day_grain)
                                    if night_cases and day_grain and max(day_grain) > 0 else None)
    for case, boxes in LOOK_BOXES["window"].items():
        if case in gpu:
            flat = (gpu[case] == 255).any(axis=-1)
            summary["c"][case] = {"window": float((flat & box_mask(flat.shape, boxes)).sum() / flat.size),
                                  "image": float(flat.sum() / flat.size)}
    for case, boxes in LOOK_BOXES["sky"].items():
        if case in gpu:
            mask = box_mask(gpu[case].shape, boxes)
            summary["sky"][case] = (mean_display_luminance(gpu[case], mask)
                                    / mean_display_luminance(sunflow[case], mask))
    if NIGHT_SKY_CASE in gpu:
        home = NIGHT_PAIRS[NIGHT_SKY_CASE]
        shape = gpu[NIGHT_SKY_CASE].shape
        sky_mask = box_mask(shape, LOOK_BOXES["sky"][home])
        room = ~box_mask(shape, LOOK_BOXES["window"][home])
        night = summary["nightSky"] = {
            "case": NIGHT_SKY_CASE,
            "sky": mean_display_luminance(gpu[NIGHT_SKY_CASE], sky_mask),
            "wall": mean_display_luminance(gpu[NIGHT_SKY_CASE], box_mask(shape, LOOK_BOXES["wall"][NIGHT_SKY_CASE])),
            "roomMean": float(luminance(radiance[NIGHT_SKY_CASE])[room].mean())}
        night["skyOverWall"] = night["sky"] / night["wall"]
        if no_sky is not None:
            shown, image = _toned(Path(no_sky), tunables)
            night["noSky"] = {"folder": str(no_sky), "sky": mean_display_luminance(shown, sky_mask),
                              "roomMean": float(luminance(image.radiance)[room].mean())}
            night["roomMeanIncrease"] = night["roomMean"] / night["noSky"]["roomMean"] - 1
    return summary


# ---- Windows ----

def powershell(command) -> str:
    """Output of a PowerShell command as UTF-8 text (cmd.exe would answer in the OEM code page)."""
    run = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
         "[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false; " + command],
        capture_output=True, check=True, stdin=subprocess.DEVNULL, cwd="/mnt/c")
    return run.stdout.decode("utf-8").strip("\r\n")


def wsl_path(windows_path: str) -> Path:
    return Path(subprocess.run(["wslpath", "-u", windows_path], capture_output=True, check=True, text=True).stdout.strip())


def windows_path(path: Path) -> str:
    return subprocess.run(["wslpath", "-w", str(path)], capture_output=True, check=True, text=True).stdout.strip()


def kill_windows_processes(marker: str) -> None:
    """Kills, with their children, the Windows processes whose command line holds `marker` (a job's JSON path): ending
    the WSL relay alone would leave python.exe rendering."""
    pids = powershell("Get-CimInstance Win32_Process | Where-Object { $_.ProcessId -ne $PID -and $_.CommandLine -and "
                      "$_.CommandLine.Contains('%s') } | ForEach-Object { $_.ProcessId }"
                      % marker.replace("'", "''")).split()
    for pid in pids:
        subprocess.run(["taskkill.exe", "/T", "/F", "/PID", pid], capture_output=True, cwd="/mnt/c")


def render_on_windows(source: Path, folder: Path, renderer: str, preset: str) -> dict:
    """Copies the package of `source` (every file of its folder but case.json) into `folder`, renders it there with the
    renderer's CLI and returns the `done` event; RuntimeError when the render ends in anything else. The renderer's
    stderr goes to `folder/renderer-stderr.log`."""
    for item in source.parent.iterdir():
        if item.is_file() and item.name != "case.json":
            shutil.copy2(item, folder / item.name)
    scene = windows_path(folder / source.name)
    last, started = None, time.monotonic()
    with (folder / "renderer-stderr.log").open("wb") as stderr:
        process = subprocess.Popen(["cmd.exe", "/c", "call", renderer, "render", scene, "--preset", preset],
                                   cwd="/mnt/c", stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=stderr)
        try:
            for raw in process.stdout:  # one JSON line per event; the CLI ends with done or error
                try:
                    event = json.loads(raw.decode("utf-8"))
                except ValueError:
                    continue
                last = event
                if event.get("type") == "status":
                    log(f"  {event.get('phase')} ({time.monotonic() - started:.0f} s)")
            process.wait()
        except BaseException:
            kill_windows_processes(scene)
            process.kill()
            raise
    if last is None or last.get("type") != "done":
        raise RuntimeError(f"the renderer ended with {last or 'no output'} (exit {process.returncode}); "
                           f"stderr in {folder / 'renderer-stderr.log'}")
    return last


def main(argv=None) -> int:
    presets = sorted(json.loads(TUNABLES.read_text(encoding="utf-8"))["presets"])
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--cases", help="only these case ids, comma separated (default: every case found)")
    parser.add_argument("--preset", default=DEFAULT_PRESET, choices=presets, help="renderer preset (default standard)")
    parser.add_argument("--calibration", action="store_true",
                        help="the calibration homes (a patches.json beside the package): render them, measure their "
                             "patches and write the ratio table of contract §8")
    parser.add_argument("--from", dest="from_run", metavar="RUN",
                        help="with --calibration: measure this run folder (WSL or Windows path), rendering nothing")
    parser.add_argument("--summary", metavar="RUN",
                        help="print the tone, sky and night figures of a run folder (WSL or Windows path; contract "
                             "§13), with the tone values of config/tunables.json; reads only, renders nothing")
    parser.add_argument("--no-sky", metavar="FOLDER",
                        help="with --summary: a case folder of the night-sky case rendered without its sky")
    args = parser.parse_args(argv)
    if args.summary:
        def local(path):
            return wsl_path(path) if ":" in path else Path(path)
        tunables = json.loads(TUNABLES.read_text(encoding="utf-8"))
        summary = look_summary(local(args.summary), tunables, local(args.no_sky) if args.no_sky else None)
        print(json.dumps(_json_safe(summary), indent=2, ensure_ascii=False))
        return 0
    if args.no_sky:
        parser.error("--no-sky needs --summary")
    if args.from_run:
        if not args.calibration:
            parser.error("--from needs --calibration")
        run = wsl_path(args.from_run) if ":" in args.from_run else Path(args.from_run)
        notes = {"notes": []}
        measured = {}
        for folder in sorted(run.iterdir()):
            if (folder / PATCHES_FILE).is_file():
                case = measure_case_safely(folder, notes)
                if case is not None:
                    measured[folder.name] = case
        rows = write_calibration(run, measured)
        summary = _calibration_summary(run, rows)
        summary["notes"] = notes["notes"]
        print(json.dumps(_json_safe(summary), indent=2, ensure_ascii=False))
        return 0 if not notes["notes"] else 1

    ids = args.cases.split(",") if args.cases else None
    cases = read_cases(CASES, ids)
    if args.calibration:
        cases = [case for case in cases if (case.package.parent / PATCHES_FILE).is_file()]
    if not cases or (ids and len(cases) != len(ids)):
        found = sorted(path.parent.name for path in CASES.glob("*/case.json"))
        sys.exit(f"compare: no such case in {CASES} for {ids or 'any id'}; found: {', '.join(found) or 'none'}. "
                 "Run plugin/tools/windows_test.sh --select ComparisonWinTest first")
    local = powershell("[Console]::Out.Write($env:LOCALAPPDATA)")
    renderer = local + "\\Sunroom\\renderer\\sunroom-render.cmd"
    if not wsl_path(renderer).is_file():
        sys.exit(f"compare: {renderer} not found: run render-core/tools/install_windows.sh")
    run = wsl_path(local) / "Sunroom" / "compare" / (time.strftime("%Y%m%d-%H%M%S")
                                                     + ("-calibration" if args.calibration else ""))
    run.mkdir(parents=True)
    log(f"run folder {windows_path(run)}")

    render = partial(render_on_windows, renderer=renderer, preset=args.preset)
    reports, measured, rows = {}, {}, []
    for case in cases:
        log(f"{case.id} ({len(reports) + 1} of {len(cases)})")
        reports[case.id] = compare_case(case, run, render)
        write_report(run, reports, args.preset)
        write_index(run, reports)
        log(f"  matched EV {_number(reports[case.id]['matchedEV'], '+.2f')}, notes: {reports[case.id]['notes']}")
        if args.calibration and (run / case.id / "gpu" / "final.npz").is_file():
            shutil.copyfile(case.package.parent / PATCHES_FILE, run / case.id / PATCHES_FILE)
            measurement = measure_case_safely(run / case.id, reports[case.id])
            if measurement is not None:
                measured[case.id] = measurement
            try:
                rows = write_calibration(run, measured)
            except OSError as error:
                reports[case.id]["notes"].append(f"calibration table not written: {type(error).__name__}: {error}")
            write_report(run, reports, args.preset)
    summary = {"runFolder": windows_path(run), "runFolderWsl": str(run), "preset": args.preset, "cases": reports}
    if args.calibration:
        summary["calibration"] = _calibration_summary(run, rows)
    print(json.dumps(_json_safe(summary), indent=2, ensure_ascii=False))
    return 0 if all(report["matchedEV"] is not None for report in reports.values()) else 1


def _calibration_summary(run: Path, rows: list[dict]) -> dict:
    """The rows out of tolerance and those left out, and where the table is."""
    return {"table": str(run / "calibration.md"), "rows": len(rows),
            "missed": [f"{row['check']} {row['light']} {row['pair']} {row['patch']}: "
                       + (f"{row['error'] * 100:+.1f} %" if row["error"] is not None else row["note"])
                       for row in rows if row["within"] is False],
            "leftOut": [f"{row['check']} {row['light']} {row['pair']} {row['patch']}: {row['leftOut']}"
                        for row in rows if row["leftOut"]]}


if __name__ == "__main__":
    sys.exit(main())
