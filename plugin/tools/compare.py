# SPDX-License-Identifier: GPL-2.0-or-later
"""GPU renders beside SunFlow's (UC-31): the comparison packages rendered on the Windows GPU and laid out side by side.

    render-core/.venv/bin/python plugin/tools/compare.py [--cases ID,...] [--preset standard] [--cases-root DIR]
        [--tunables FILE] [--seed N] [--tag WORD]
    render-core/.venv/bin/python plugin/tools/compare.py --calibration [--cases ID,...] [--from RUN]
    render-core/.venv/bin/python plugin/tools/compare.py --summary RUN [--no-sky FOLDER] [--previous RUN]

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
``{"run", "preset", "cases": {<id>: {"matchedEV", "patchRatios", "logAverageLuminance", "render_s", "samples", "times",
"deviceName", "wall_s", "notes"}}}``, after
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
(``calibration_rows``). ``--calibration --from RUN`` measures a run folder already rendered, rendering nothing. The
lamp homes (``LAMP_HOME_PREFIX``, Plan 4) are rendered twice, with the lamps' glow (``<id>\\gpu\\``) and without it
(``--no-glow``, ``<id>\\gpu-noglow\\``), and their patches' light with the glow on over the glow off goes beside the
SunFlow rows as ``lampRows`` (``lamp_rows``, [TH-50]): the patch median of the luminance of ``measure.npz``'s ``direct`` +
``indirect`` layers (BL-190: the denoised patch mean carries the stop-glass's rare bright paths, a scatter of about 0.08),
each row's ``measuredBy`` ``layers-median``, with the denoised mean's ratio beside it as ``denoisedRatio``, never judged;
a job with no ``measure.npz`` (an old run) is measured on the denoised mean (``measuredBy`` ``denoised-mean``, with a
note); the lamp cases (``LAMP_CASES``, since Plan 7 with
``example7-pendant-day``) of a normal run are rendered twice the same way. A patch whose glow-off light is under
``LAMP_PATCH_MIN_SHARE`` of its home's brightest is left out of the rows, with a note.

``--summary RUN [--no-sky FOLDER]`` prints the tone, sky and night figures of contract §13 for a run folder
(``look_summary``; the regions are ``LOOK_BOXES``), reading only: the GPU images are its ``final.npz`` toned with
``config/tunables.json``. It also prints each case's ``grain`` (``clean_check.grain`` of that image, UC-20),
``nightGrainOverDay``, and for each case with a sky layer its ``paneNoise`` (``clean_check.pane_noise``, AC-12-3) of the
GPU image and of SunFlow's. Plan 4 adds, for the day cases, ``cw1`` measured on the pixels the white point is measured
on (``white_point.total_light_region``), Example7's wall box ``wallBox`` and its mark ``wallB:<case>`` ([TH-51]) and,
with ``--previous RUN`` (a run folder of an older renderer, read only), ``noise:<case>`` (grain and speckles against
that run's, [TH-52]) and ``nightW:<case>`` (the night white point against that run's); the lamp cases' ``noise``
marks compare with their own ``gpu-noglow`` render instead, with or without ``--previous``. A ``--previous`` that is not a
folder is an error; a case missing from it gets a note; a lamp case with no ``gpu-noglow`` render fails its ``noise`` mark.
Plan 5 adds, for every case, ``dots`` (``dot_figures``, UC-41): the pixels of the GPU image more than 16 (``frame16``)
and more than 32 (``frame32``) codes above the median of their 5 x 5 neighbourhood, and the 16-code ones on the light flat
surfaces of the case's albedo (``lightFlat16``; None without ``measure.npz``), the figure the proposed bar of
``docs/requirements/review.md`` §7 is for; and, with ``--previous``, ``againstPrevious`` per case in both runs
(``against_previous``): the mean luminance of the GPU's linear radiance and of its emitter pixels over the previous
run's, the anti-goal figures of Plan 5 spec §4. Plan 6 adds ``room`` to it: the same ratio over the pixels where neither
run's ``measure.npz`` emission is above 0 (None when either lacks one), so the glows, four times brighter, and the sky
seen directly do not hide the room's light. Plan 6 also makes the wall box ``wallBox`` cover ``example7-twilight`` (the sun
2° below the horizon, the ceiling light on). None of these figures is a mark, and so none reaches ``failed``, except the
wall box's ``wallB:<case>``.

Plan 7 adds, per lamp case whose two renders (``<case>/gpu`` and ``gpu-noglow``) both have sky layers and a ``measure.npz``,
``skyBehindGlow`` (``sky_behind_glow``, BL-001) and the mark ``skyBehindGlow:<case>``: over the pixels where the two renders'
emission differs by more than ``GLOW_DIFFERS`` of the larger one and the glow-off render has the painted sky behind them
(``pixels``, of ``of``; ``example7-pendant-day`` fails its mark, with a note, when ``pixels`` is 0), ``maskDifference`` (the mean |``sky_mask`` glow on - glow off|, at most
``checks.skyBehindGlowMaskMax``, [TH-55]) and ``darkerShare`` (the share darker in the toned glow-on image than in the glow-off
one by more than ``checks.skyBehindGlowDarkerCodes`` codes in a channel, at most ``checks.skyBehindGlowDarkerShareMax``,
[TH-56]); one mark, failing when either fails. ``LENS_CASES`` (``example7-dof`` and ``example7-panorama``, whose panorama is
1024 x 512) have none of the box figures and marks (``window``, ``sky``, ``wall`` and ``wallBox`` are Example7's 1024 x 768
boxes) and a note that says so; every other mark applies to them.

Plan 9 part 3 (BL-135) lets a run have its own settings. ``--tunables FILE`` (a JSON object of dotted keys of
``config/tunables.json``, as ``render --tunables`` reads it; checked against the repo's tunables before any render, so a
misspelt key or a value of the wrong type stops the run, naming it; that check is against the repo's
``config/tunables.json``, so the installed renderer must come from the same commit (``render-core/tools/install_windows.sh``),
else every case may fail) and ``--seed N`` (LuxCore's seed) go to every render of
the run, glow on, off and dark, as ``--tunables`` (the Windows path of the run folder's own copy, ``tunables-override.json``)
and ``--seed``; a plain run's command lines have neither. The run folder always holds ``tunables-override.json`` (the
overrides, ``{}`` when none) and ``seed.json`` (``{"seed": N}``, null when none), written before the first render, and
``report.json`` gains ``tunablesOverride`` and ``seed``. ``--tag WORD`` names the folder ``<time>-<tag>`` (after
``-calibration`` for a calibration run); ``--cases-root DIR`` reads the cases from ``DIR`` (default
``plugin/build/windows-out/compare``). ``--summary RUN`` measures with the run's own settings: it merges
``RUN/tunables-override.json``, when there is one, over ``config/tunables.json`` (``tone.key``, the white point and every
other setting the summary re-tones or checks with) and prints it as ``tunablesOverride`` (``{}`` when absent). The four
options are for runs that render: ``--summary`` and ``--from`` refuse them.

Luminance is Rec. 709; ``lin()`` is the sRGB decode. Needs NumPy, Pillow and ``sunroom_render``, all in
``render-core/.venv``, and, to render, the renderer installed (``render-core/tools/install_windows.sh``). Prints the
report as one JSON object on stdout (progress on stderr); exit 1 when a case could not be compared or a lamp case's
glow-off render is missing.
"""
import argparse
import html
import json
import math
import re
import shutil
import statistics
import subprocess
import sys
import time
import zipfile
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from urllib.parse import quote

import numpy as np
from PIL import Image

from sunroom_render import colorimetry, tone, white_point
from sunroom_render.config import load_overrides, merge_overrides
from sunroom_render.linear_image import LinearImage

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "render-core" / "tools"))
import clean_check  # noqa: E402  (grain: one definition with the plugin's ImageMetrics.grain)

CASES = REPO / "plugin" / "build" / "windows-out" / "compare"
TUNABLES = REPO / "config" / "tunables.json"
DEFAULT_PRESET = "standard"
CLIP_LEVEL = 250  # a SunFlow pixel with a channel at 250 or more is clipped: its colour says little about its light
GRID = (4, 3)  # patch ratios: columns, rows (a 4:3 image gives square cells)
# Plan 4: the cases and homes whose lamps glow, rendered a second time with the glow off for the comparison.
# `modern-flat-lamps-night` is named but is not in ComparisonCases.all() (left out 25 Nov 2026: SunFlow could not finish
# its reference), so no run folder has it; this tool reads only the packages that exist, and `--cases` for it says
# "no such case". Putting the case back needs no change here.
# Plan 7 adds `example7-pendant-day`, the kitchen pendant by day with its glass before the garden door (BL-001): a lamp case by
# its glow-off baseline and its noise mark, a day case by its sun (every per-case day mark), but not one of DAY_CASES, the
# grain's day list, which stays the night-over-day grain mark's of Plan 6.
PENDANT_CASE = "example7-pendant-day"  # the case that exists to show BL-001: its shade must cover painted sky
LAMP_CASES = ("example7-lamps-night", "example7-lamps-day", "modern-flat-lamps-night", "alps-hotel-lamps-night",
              PENDANT_CASE)
# Plan 7's lens cases: Example7 through the Depth of field lens and as a 1024 x 512 panorama. The marks keyed to Example7's
# 1024 x 768 boxes (LOOK_BOXES) do not apply to them: `look_summary` says so in a note, and every other mark applies.
LENS_CASES = ("example7-dof", "example7-panorama")
LENS_NOTE = "{}: a lens case: the box marks (window, sky, wall, wallBox) do not apply"
GLOW_DIFFERS = 0.5  # `sky_behind_glow`: where a shade is: the two renders' emission differs by more than this share of the larger
SKY_BEHIND_MIN = 0.5  # `sky_behind_glow`: ... and the glow-off render's sky_mask is at least this: the painted sky is behind it
LAMP_HOME_PREFIX = "calib-lamp-"  # the lamp calibration homes' ids (CalibrationScenes): calib-lamp-glass, ...
NO_GLOW = "gpu-noglow"  # the folder of a case's glow-off render, beside its `gpu` folder
DARK_GLOW = "gpu-darkglow"  # a day lamp case's render with the glow dark (`--dark-glow`, BL-089): TH-55 and TH-56's baseline
GLOW_FLAGS = {"on": [], "off": ["--no-glow"], "dark": ["--dark-glow"]}  # renderer_command's `glow`
OVERRIDE_FILE = "tunables-override.json"  # a run folder's copy of the run's overrides (`render --tunables`), BL-135
SEED_FILE = "seed.json"  # a run folder's record of the run's seed: {"seed": N}, N null without one
SEED_MAX = 2 ** 32  # LuxCore's seed is a 32-bit unsigned integer; the renderer's `--seed` takes 0 to this less one
TAG_PATTERN = re.compile(r"[A-Za-z0-9._-]+")  # a run folder's tag: one safe word, on Windows and in WSL
LAMP_LAYERS = ("direct", "indirect")  # measure.npz layers [TH-50] is measured on (BL-190): the raw film's light
LAYERS_MEDIAN, DENOISED_MEAN = "layers-median", "denoised-mean"  # a lamp row's `measuredBy`
LAMP_PATCH_MIN_SHARE = 0.05  # a lamp home's patch counts for [TH-50] when its glow-off light is at least this share of
# the home's brightest patch's: a dimmer patch's ratio is noise (the uplights' wall patch is about 6 % of their ceiling's)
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
    sunflow_png: Path | None  # the reference, in WSL; None when case.json has none (`sunflowNote` says why, BL-006)
    info: dict  # case.json
    yafaray_png: Path | None = None  # YafaRay's image, in WSL (Plan 3; None when it could not render or before Plan 3)
    yafaray_json: Path | None = None  # YafaRay's facts, in WSL (None when case.json names none)


def read_cases(root: Path, ids: list[str] | None = None, convert: Callable[[str], Path] | None = None) -> list[Case]:
    """The cases under `root` (`<id>/case.json` beside the package), in the order of `ids` or by id. `convert` turns the
    Windows paths of `sunflowPng`, `yafarayPng` and `yafarayJson` (optional: null, or absent from an older case.json)
    into ones that WSL opens (default `wslpath -u`)."""
    convert = convert or wsl_path
    cases = {}
    for case_json in sorted(Path(root).glob("*/case.json")):
        info = json.loads(case_json.read_text(encoding="utf-8"))
        packages = sorted(case_json.parent.glob("*.sh3d_render.json"))
        if len(packages) != 1:
            raise RuntimeError(f"{case_json.parent} holds {len(packages)} packages, not one")
        yafaray = info.get("yafarayPng")
        sunflow = info.get("sunflowPng")
        facts = info.get("yafarayJson")
        cases[info["id"]] = Case(info["id"], packages[0], None if sunflow is None else convert(sunflow), info,
                                 None if yafaray is None else convert(yafaray),
                                 None if facts is None else convert(facts))
    return [cases[i] for i in ids if i in cases] if ids is not None else list(cases.values())


def compare_case(case: Case, run: Path, render: Callable[[Path, Path], dict]) -> dict:
    """Renders the case into `run/<id>/gpu/` with `render(package, folder)` (which returns the renderer's `done` event
    and leaves final.png and final.npz in `folder`) and writes its three images, and YafaRay's as `yafaray.png` when the
    case has one (else a note says why not; it never fails the case). The case's `case.json` and YafaRay's facts (as
    `yafaray.json`) are kept in `run/<id>/` too, when there are any (`readme_pairs.py` reads them). Returns its report
    entry; a case that cannot be rendered or compared gets None numbers and says why in `notes`. A case without its
    SunFlow image (case.json's `sunflowNote`, or no file; BL-006) is rendered as usual, with `noReference` true, no
    `matchedEV`, patch ratios or gpu-fixed.png, and the note `no reference: <why>`; it fails only when its GPU render
    fails (`case_failed`)."""
    folder = run / case.id
    report = {"matchedEV": None, "patchRatios": None, "logAverageLuminance": None, "render_s": None, "notes": [],
              "samples": None, "times": None, "deviceName": None, "wall_s": None, "noGlow": None,
              "homeSha256": case.info.get("homeSha256")}  # the gate's previous-run check reads it
    notes = report["notes"]
    folder.mkdir(parents=True, exist_ok=True)
    if (case.package.parent / "case.json").is_file():
        shutil.copyfile(case.package.parent / "case.json", folder / "case.json")
    if case.yafaray_json is not None and case.yafaray_json.is_file():
        shutil.copyfile(case.yafaray_json, folder / "yafaray.json")
    if case.sunflow_png is None or not case.sunflow_png.is_file():
        report["noReference"] = True
        notes.append(f"no reference: {case.info.get('sunflowNote') or 'no sunflow.png'}")
    else:
        shutil.copyfile(case.sunflow_png, folder / "sunflow.png")
    if case.yafaray_png is not None and case.yafaray_png.is_file():
        shutil.copyfile(case.yafaray_png, folder / "yafaray.png")
    else:
        why = case.info.get("yafarayNote") or (f"no image at {case.yafaray_png}" if case.yafaray_png is not None
                                               else "no YafaRay reference in case.json")
        notes.append(f"YafaRay: not available ({why})")
    gpu = folder / "gpu"
    gpu.mkdir(exist_ok=True)
    try:
        start = time.perf_counter()
        done = render(case.package, gpu)
        report["wall_s"] = round(time.perf_counter() - start, 3)  # the whole render call: load, render, denoise, write
        report["samples"] = done.get("samples")
        report["times"] = done["times"]
        report["deviceName"] = done.get("deviceName")
        report["render_s"] = done["times"]["render_s"]
        notes += done["notes"]
        shutil.copyfile(gpu / "final.png", folder / "gpu-auto.png")
        if not (gpu / "final.npz").is_file():  # a renderer from before UC-31 saves no linear image
            raise RuntimeError("the job wrote no final.npz: the installed renderer is too old to write it "
                               "(run render-core/tools/install_windows.sh)")
        radiance = LinearImage.load(gpu / "final.npz").radiance
        report["logAverageLuminance"] = log_average_luminance(radiance)
        if report.get("noReference"):
            raise _NoReference
        with Image.open(case.sunflow_png) as image:
            sunflow = np.asarray(image.convert("RGB"))
        ev = matched_ev(radiance, sunflow)
        report["matchedEV"] = ev
        report["patchRatios"] = patch_ratios(radiance, ev, sunflow)
        Image.fromarray(gpu_fixed(radiance, ev)).save(folder / "gpu-fixed.png")
    except _NoReference:
        pass
    except (RuntimeError, ValueError, OSError) as error:
        notes.append(f"{type(error).__name__}: {error}")
    if report["render_s"] is not None and renders_without_glow(case.id):
        _render_without_glow(case, run, render, report)
        if renders_dark_glow(case.id, _package(case.package)):
            _render_dark_glow(case, run, render, report)
    return report


def _package(path: Path) -> dict:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def renders_dark_glow(case_id: str, package: dict) -> bool:
    """Whether a case is rendered a third time with `--dark-glow` (BL-089): a lamp case (`LAMP_CASES`) whose package's
    sun is on, the only cases where the painted sky can be behind glowing glass and [TH-55] and [TH-56] are measured."""
    return case_id in LAMP_CASES and bool(package.get("environment", {}).get("sun", {}).get("enabled", False))


def _render_dark_glow(case: Case, run: Path, render: Callable, report: dict) -> None:
    """Renders the case with the glow dark into `run/<id>/gpu-darkglow/`. `report["darkGlow"]` gets its `render_s`;
    its notes join the case's with "dark glow: " in front; a failure is a note, `darkGlow` stays None and the case
    counts as failed (`case_failed`)."""
    folder = run / case.id / DARK_GLOW
    folder.mkdir(parents=True, exist_ok=True)
    report["darkGlow"] = None
    try:
        done = render(case.package, folder, glow="dark")
        report["darkGlow"] = {"render_s": done["times"]["render_s"]}
        report["notes"] += [f"dark glow: {note}" for note in done["notes"]]
    except (RuntimeError, ValueError, OSError) as error:
        report["notes"].append(f"dark glow: {type(error).__name__}: {error}: TH-55 and TH-56 have no dark-glow "
                               "baseline, so the case counts as failed")


class _NoReference(Exception):
    """Ends a case's comparison after its GPU figures when it has no SunFlow reference."""


def missing_references(reports: dict) -> list[str]:
    """The cases rendered without a SunFlow reference (BL-006), for report.json and the gate page."""
    return [case_id for case_id, report in reports.items() if report.get("noReference")]


def is_lamp_home(case_id: str) -> bool:
    """A lamp calibration home (Plan 4, Task 11): its id starts with `LAMP_HOME_PREFIX`. Its patches carry
    `"lamp": true` and its `lights()` entries `kind` "lamp" (no `type`), but `measure_patches` keeps neither on a patch,
    and the id is the one marker every step here has: it is the key of `measured` and the name of the run folder."""
    return case_id.startswith(LAMP_HOME_PREFIX)


def renders_without_glow(case_id: str) -> bool:
    """Whether a case is rendered a second time with `--no-glow`: a lamp case or a lamp home."""
    return case_id in LAMP_CASES or is_lamp_home(case_id)


def case_failed(case_id: str, report: dict) -> bool:
    """Whether a case's report entry makes the run exit 1: it could not be compared (`matchedEV` None; for a case with
    no SunFlow reference, its GPU render failed: no `logAverageLuminance`), or it is a lamp case or home
    (`renders_without_glow`) whose glow-off render is missing, which is the baseline of [TH-50] and of the noise
    mark, or a day lamp case whose dark-glow render failed (`darkGlow` None; BL-089)."""
    compared = report["logAverageLuminance"] is not None if report.get("noReference") else report["matchedEV"] is not None
    dark_failed = "darkGlow" in report and report["darkGlow"] is None
    return not compared or (renders_without_glow(case_id) and report["noGlow"] is None) or dark_failed


def _render_without_glow(case: Case, run: Path, render: Callable, report: dict) -> None:
    """Renders the case again, glow off, into `run/<id>/gpu-noglow/` (the baseline of [TH-50] and of the lamp cases'
    noise marks). `report["noGlow"]` gets its `render_s`; its notes join the case's with "glow off: " in front; a
    failure is a note, and the glow-on comparison stands, but the case counts as failed (`case_failed`: without the
    glow-off render the lamp checks have no baseline)."""
    folder = run / case.id / NO_GLOW
    folder.mkdir(parents=True, exist_ok=True)
    try:
        done = render(case.package, folder, glow="off")
        report["noGlow"] = {"render_s": done["times"]["render_s"]}
        report["notes"] += [f"glow off: {note}" for note in done["notes"]]
    except (RuntimeError, ValueError, OSError) as error:
        report["notes"].append(f"glow off: {type(error).__name__}: {error}: the lamp checks have no baseline, so the "
                               "case counts as failed")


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


def write_report(run: Path, reports: dict, preset: str, overrides: dict | None = None, seed: int | None = None) -> None:
    """report.json: the run, its preset, the cases, the cases without a reference and the run's own settings
    (`overrides`: the dotted keys of tunables.json it set, `{}` for none; `seed`: LuxCore's, None for its own)."""
    (run / "report.json").write_text(
        json.dumps(_json_safe({"run": run.name, "preset": preset, "tunablesOverride": overrides or {}, "seed": seed,
                               "cases": reports, "missingReferences": missing_references(reports)}), indent=2,
                   ensure_ascii=False) + "\n", encoding="utf-8")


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
        for name, caption in (("sunflow", "SunFlow" + (": not available, no SunFlow reference"
                                                       if report.get("noReference") else "")),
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


def _row(check, light, pair, cases, a, b, patch_a, patch_b=None, factor=1.0) -> dict | None:
    """One ratio row: case a's patch over case b's, SunFlow's and the GPU's luminance, the expected GPU ratio
    (SunFlow's x `factor`) and the error. Every light has the same shape in both engines (the ceiling light is
    SunFlow's sphere since the look fixes, contract §8), so no light-shape factor enters. None when a case was not
    measured. A black patch (luminance 0 in either engine) makes a failed row (`within` False, no error) whose note
    names it."""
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
           "gpu": None, "error": None, "within": None, "leftOut": "", "note": ""}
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
                   "error": None, "within": False, "leftOut": "", "note": ""}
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
    error and whether it is within TOLERANCE; a SunFlow patch at CLIP_LEVEL leaves its row out and says so. The lamp
    homes (`is_lamp_home`) are not among these: their lights have no `type`, and `lamp_rows` measures them."""
    cases = {case_id: case for case_id, case in cases.items() if not is_lamp_home(case_id)}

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
                                 patch, factor=factor(a, b)))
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
    lines = ["| Check | Light | Pair | Patch | Cases | SunFlow | Expected GPU | GPU | Error | Within 10 % | Note |",
             "| --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: | --- | --- |"]
    for row in rows:
        note = "; ".join(text for text in (row["leftOut"], row["note"]) if text)
        lines.append("| " + " | ".join([
            row["check"], row["light"], row["pair"], row["patch"], row["cases"], _cell(row["sunflow"], ".4g"),
            _cell(row["expected"], ".4g"), _cell(row["gpu"], ".4g"), _cell(row["error"], percent=True),
            _cell(row["within"]), note]) + " |")
    return "\n".join(lines) + "\n"


def layer_medians(path: Path, patches: list[dict], shape) -> tuple[dict | None, str]:
    """[TH-50]'s figures (BL-190): per patch (patches.json's `box`) the median over its pixels of the Rec. 709 luminance
    of the measure.npz layers `direct` + `indirect` (`LAMP_LAYERS`), the raw film's light, in which the stop-glass's rare
    bright paths are a few pixels (the denoised mean of the patch takes them in, 1.034 on average and a scatter of
    0.08 on a matte room; the median reads 1.00002 with 0.0002). Returns ({name: Y}, "") or, when `path` is missing,
    unreadable (a truncated or corrupt file: the layers are lost, the patch means stay) or has no `indirect` layer
    (renderer before 0.5.0), (None, why). A layer of another size than `shape` (the render's height, width, channels)
    is a ValueError: the patch boxes would be somewhere else."""
    if not path.is_file():
        return None, f"{path.parent.name}/{MEASURE} is missing"
    try:
        with np.load(path, allow_pickle=False) as layers:
            missing = [name for name in LAMP_LAYERS if name not in layers.files]
            if missing:
                return None, f"{path.parent.name}/{MEASURE} has no {', '.join(missing)} layer (renderer before 0.5.0)"
            light = sum(np.asarray(layers[name], dtype=np.float64) for name in LAMP_LAYERS)
    except (zipfile.BadZipFile, zlib.error, EOFError, ValueError) as error:
        return None, f"{path.parent.name}/{MEASURE} is unreadable ({type(error).__name__}: {error})"
    if light.shape != tuple(shape):
        raise ValueError(f"{path.parent.name}/{MEASURE} is {light.shape}, its final.npz {tuple(shape)}")
    luma = luminance(light)
    medians = {}
    for patch in patches:
        x, y, width, height = patch["box"]
        medians[patch["name"]] = float(np.median(luma[y:y + height, x:x + width]))
    return medians, ""


def measure_case(folder: Path, gpu: str = "gpu") -> dict:
    """A calibration case from its run folder: `patches.json`, `sunflow.png`, `<gpu>/final.npz` (`gpu`, or `NO_GLOW`
    for a lamp home's glow-off render) and, for a lamp home only (`is_lamp_home`: the layers are [TH-50]'s, and a
    layers file that is wrong must not drop another home's SunFlow rows), `<gpu>/measure.npz`. Each patch also has
    `layers`, {"Y": the patch median of the direct + indirect light, `layer_medians`} or None, in which case the case's
    `layersNote` says why."""
    patches = json.loads((folder / PATCHES_FILE).read_text(encoding="utf-8"))
    with Image.open(folder / "sunflow.png") as image:
        sunflow = np.asarray(image.convert("RGB"))
    radiance = LinearImage.load(folder / gpu / "final.npz").radiance
    measured = measure_patches(sunflow, radiance, patches["patches"])
    if is_lamp_home(folder.name):
        medians, why = layer_medians(folder / gpu / MEASURE, patches["patches"], np.shape(radiance))
    else:
        medians, why = None, "the layers are read for lamp homes only"
    for name, patch in measured.items():
        patch["layers"] = {"Y": medians[name]} if medians is not None else None
    return {"lights": patches["lights"], "room": patches["room"], "patches": measured, "layersNote": why}


def measure_case_safely(folder: Path, report: dict, gpu: str = "gpu") -> dict | None:
    """`measure_case`, or None with a note in `report["notes"]` when the case cannot be measured (a file missing or
    unreadable, a patches.json that is not what CalibrationScenes writes), so that a batch goes on."""
    try:
        return measure_case(folder, gpu)
    except (OSError, ValueError, KeyError, TypeError, IndexError, zipfile.BadZipFile) as error:
        where = folder.name if gpu == "gpu" else f"{folder.name} ({gpu})"
        report["notes"].append(f"{where}: cannot measure the patches: {type(error).__name__}: {error}")
        return None


def measure_into(folder: Path, report: dict, measured: dict, measured_off: dict) -> None:
    """Measures the calibration case of `folder` into `measured[folder.name]` and, for a lamp home, its glow-off render
    into `measured_off[folder.name]`; what cannot be measured is a note in `report["notes"]`."""
    case = measure_case_safely(folder, report)
    if case is None:
        return
    measured[folder.name] = case
    if is_lamp_home(folder.name):
        off = measure_case_safely(folder, report, NO_GLOW)
        if off is not None:
            measured_off[folder.name] = off


def lamp_homes(measured: dict) -> dict:
    """The lamp homes among `measured` ({id: case})."""
    return {case_id: case for case_id, case in measured.items() if is_lamp_home(case_id)}


def lamp_rows(measured_on: dict, measured_off: dict, tunables: dict | None = None) -> list[dict]:
    """[TH-50], the lamp homes' rows: per home and patch both renders measured, the patch's light with the glow on over
    the same with the glow off, from `measured_on` and `measured_off` ({home: measure_case's result} of the two renders).
    The light is the patch median of the luminance of measure.npz's `direct` + `indirect` (`layer_medians`, BL-190:
    the stop-glass's rare bright paths are not in a median, and OIDN removes only part of them from a denoised mean),
    `measuredBy` "layers-median"; a home with a render that has no such layers (an old run) is measured on the denoised
    patch means as before, `measuredBy` "denoised-mean", with the reason in `note`. `denoisedRatio` is always the
    denoised patch mean's ratio, reported and never judged. Each row: {home, patch, on, off, ratio, within, leftOut,
    measuredBy, denoisedRatio, note}, `on` and `off` the figures `ratio` is made of. `within` is |ratio - 1| at most
    `checks.lampLightChangeMax` (of `tunables`, default config/tunables.json). A patch whose glow-off light is under
    LAMP_PATCH_MIN_SHARE of the home's brightest glow-off patch (all of them when none has any light) is left out:
    `within` None, `leftOut` says why, and its ratio, when the glow-off light is not 0, is still reported. A home with
    one render only, and a patch only one render measured, give no row."""
    bar = (tunables or json.loads(TUNABLES.read_text(encoding="utf-8")))["checks"]["lampLightChangeMax"]
    rows = []
    for home, on in measured_on.items():
        off = measured_off.get(home)
        if off is None:
            continue
        names = [name for name in on["patches"] if name in off["patches"]]
        layered = bool(names) and all(case["patches"][name].get("layers") for case in (on, off) for name in names)
        if layered:
            measured_by, note, pick = LAYERS_MEDIAN, "", lambda patch: patch["layers"]["Y"]
        else:
            why = "; ".join(dict.fromkeys(case["layersNote"] for case in (on, off) if case.get("layersNote")))
            measured_by, note, pick = DENOISED_MEAN, f"the denoised patch mean: {why or 'no measure.npz layers'}", \
                lambda patch: patch["gpu"]["Y"]
        brightest = max((pick(off["patches"][name]) for name in names), default=0.0)
        for name in names:
            y_on, y_off = pick(on["patches"][name]), pick(off["patches"][name])
            denoised_off = off["patches"][name]["gpu"]["Y"]
            row = {"home": home, "patch": name, "on": y_on, "off": y_off, "ratio": y_on / y_off if y_off > 0 else None,
                   "within": None, "leftOut": "", "measuredBy": measured_by,
                   "denoisedRatio": on["patches"][name]["gpu"]["Y"] / denoised_off if denoised_off > 0 else None,
                   "note": note}
            if not brightest > 0:
                row["leftOut"] = "left out: no light on any patch with the glow off"
            elif y_off < LAMP_PATCH_MIN_SHARE * brightest:
                row["leftOut"] = (f"left out: the glow-off light is {y_off / brightest * 100:.1f} % of the brightest "
                                  f"patch's, under {LAMP_PATCH_MIN_SHARE * 100:.0f} %")
            else:
                row["within"] = bool(abs(row["ratio"] - 1) <= bar)
            rows.append(row)
    return rows


def lamp_patches(rows: list[dict]) -> dict:
    """Which patches of each lamp home the rows measured and which they left out: {home: {measured, leftOut}}."""
    homes: dict = {}
    for row in rows:
        homes.setdefault(row["home"], {"measured": [], "leftOut": []})["leftOut" if row["leftOut"] else "measured"] \
            .append(row["patch"])
    return homes


def lamp_table(rows: list[dict]) -> str:
    """The lamp rows as a Markdown table: the ratio the bar judges (`measuredBy`, the patch median of the light layers or,
    for an old run, the denoised patch mean) and, always, the denoised patch mean's ratio beside it."""
    lines = ["| Home | Patch | Glow on | Glow off | On / off | Denoised on / off | Within the bar | Measured by | Note |",
             "| --- | --- | ---: | ---: | ---: | ---: | --- | --- | --- |"]
    for row in rows:
        note = "; ".join(text for text in (row["leftOut"], row.get("note", "")) if text)
        lines.append("| " + " | ".join([
            row["home"], row["patch"], _cell(row["on"], ".4g"), _cell(row["off"], ".4g"),
            "" if row["ratio"] is None else f"{row['ratio']:.3f}",
            "" if row.get("denoisedRatio") is None else f"{row['denoisedRatio']:.3f}", _cell(row["within"]),
            row.get("measuredBy", ""), note]) + " |")
    return "\n".join(lines) + "\n"


def write_calibration(run: Path, measured: dict, measured_off: dict | None = None) -> list[dict]:
    """calibration.json (the measured patches, the rows and, from the lamp homes, `lampRows`) and calibration.md (the
    SunFlow table and, when there are lamp rows, the lamp table after it) in the run folder. `measured_off` holds the
    lamp homes' glow-off measures. Returns the SunFlow rows."""
    rows = calibration_rows(measured)
    lamp = lamp_rows(lamp_homes(measured), measured_off or {})
    (run / "calibration.json").write_text(
        json.dumps(_json_safe({"run": run.name, "cases": measured, "rows": rows, "lampRows": lamp}), indent=2,
                   ensure_ascii=False) + "\n", encoding="utf-8")
    table = calibration_table(rows)
    if lamp:
        table += "\n## Lamps: the light with the glow on over the light with it off\n\n" + lamp_table(lamp)
    (run / "calibration.md").write_text(table, encoding="utf-8")
    return rows


# ---- the look summary (Task 11 step 3: AC-31-1, AC-12-3; contract §13) ----

LOOK_IMAGE_SIZE = (1024, 768)  # width, height of the comparison images the boxes refer to (ComparisonCases)
# The regions behind the tone, sky and night figures of contract §13, which names this table: pixels from the image's
# top left corner, (x0, y0, x1, y1) with x1 and y1 left out, chosen by looking at both engines' images (Task 11).
# "window": a box round all of a home's windows as the camera sees them (rule (c)); "sky": inside the sky seen
# through the windows in both engines (the visible-sky check, by day; Example7's also at night); "wall": a lamp-lit
# wall at night; "wallBox": the white wall's b* (`wall_box_b_star`).
LOOK_BOXES = {
    "window": {"tiny-flat-35m2": ((0, 0, 152, 224),), "example7": ((0, 0, 352, 336),)},
    "sky": {"tiny-flat-35m2": ((4, 4, 76, 70),), "example7": ((200, 8, 310, 100),)},
    "wall": {"example7-night": ((560, 30, 700, 110),)},
    # Example7's white wall by day, at a low sun, at dusk and in twilight (Plan 4, [TH-51]; the twilight case Plan 6): the
    # box the backlog measured b* in
    "wallBox": {case: ((380, 10, 560, 150),) for case in
                ("example7", "example7-low-sun", "example7-dusk", "example7-twilight")},
}
DAY_CASES = ("example7", "modern-flat", "tiny-flat-35m2", "alps-hotel", "modern-flat-ceiling-off")  # grain's days
GOLDEN_DAY_CASES = ("example7", "modern-flat", "tiny-flat-35m2", "alps-hotel")  # tone.referenceLuminance's median
# rule (b): a night and its day; Modern Flat at night with the ceiling light off beside its day with it off (the
# ceiling light's night pair, look fixes design §6.4)
NIGHT_PAIRS = {"example7-night": "example7", "modern-flat-night": "modern-flat",
               "modern-flat-night-ceiling-off": "modern-flat-ceiling-off"}
NIGHT_SKY_CASE = "example7-night"  # the night factor's rule


# The look checks' measures (Plan 3, spec §5.6); the bars are `checks` in config/tunables.json
LUMA = np.array([0.2126, 0.7152, 0.0722])  # display luma: Rec. 709 weights on the 8-bit codes
TM5_PERCENTILE = 1  # TM5: the darkest shadows are this percentile of the display luma
FLAT_WHITE_CODE = 254  # TM6: a pixel with every channel at or above this is flat white
SUN_PATCH_FACTOR = 8  # TM6: a sun patch has Y(direct) above this many times its median over the light mask
WHITE_WALL_ALBEDO_MIN = 0.6  # the white wall: albedo's lowest channel at least this...
WHITE_WALL_NEUTRAL_MAX = 1.1  # ... and its highest over its lowest at most this (neutral): the same ratio as the
# white point's near-neutral albedo, `tone.neutralAlbedoRatioMax` (white_point.neutral_mask)
WHITE_WALL_PIXELS_MIN = 500  # fewer such pixels: the case has no white wall to measure
CW1_CHROMA_MIN = 1.0  # CW1: below this C*ab at D = 0 the light has no tint to keep, and the ratio says nothing
MEASURE = "measure.npz"  # the raw light layers the renderer writes with --measure (renderer_command)
COLOUR_CHART_BLOCK = 8  # pixels a side of a ColorChecker patch in the colour chart's image


def renderer_command(renderer: str, scene: str, preset: str, glow: str = "on", tunables: str | None = None,
                     seed: int | None = None) -> list[str]:
    """The Windows command that renders the package `scene` with the installed renderer's CLI, asking for the measure
    layers (measure.npz) the look checks read. `glow` "off" adds `--no-glow`, which renders the lamps as renderer 0.4.0
    did (the baseline of [TH-50]); "dark" adds `--dark-glow` (renderer 0.8.1): the glowing glass and bulbs as they are
    with their emission at 0, the baseline of [TH-55] and [TH-56] (BL-089). The scene cache does not key on the glow,
    so either is a run of its own. `tunables` (the Windows path of a JSON object of dotted keys of tunables.json) and
    `seed` (LuxCore's) add `--tunables` and `--seed`, renderer 0.8.2 (BL-135): each only when given, so a plain run's
    command is the one renderers before 0.8.2 take."""
    command = ["cmd.exe", "/c", "call", renderer, "render", scene, "--preset", preset, "--measure"] + GLOW_FLAGS[glow]
    if tunables is not None:
        command += ["--tunables", tunables]
    if seed is not None:
        command += ["--seed", str(seed)]
    return command


def white_point_sensitivity(direct, albedo, mask, tunables) -> dict:
    """How much the white point moves with the framing: W estimated again (white_point.estimate_white) on the left,
    right, top and bottom halves of the frame; the largest CIE 1960 uv distance between any two of them and the range
    of their colour temperatures. Both None when fewer than two halves have a white point."""
    height, width = mask.shape
    halves = []
    for part in (np.s_[:, : width // 2], np.s_[:, width // 2:], np.s_[: height // 2, :], np.s_[height // 2:, :]):
        half = np.zeros_like(mask)
        half[part] = mask[part]
        estimate = white_point.estimate_white(direct, albedo, half, tunables)
        if estimate is not None:
            halves.append(estimate)
    if len(halves) < 2:
        return {"maxDeltaUv": None, "cctRange_K": None}
    deltas = [colorimetry.delta_uv(a, b) for i, a in enumerate(halves) for b in halves[i + 1:]]
    temperatures = [colorimetry.cct(estimate) for estimate in halves]
    return {"maxDeltaUv": float(max(deltas)), "cctRange_K": float(max(temperatures) - min(temperatures))}


def colour_chart(tunables: dict) -> dict:
    """The 24 ColorChecker patches (colorimetry.COLORCHECKER_SRGB8, linearised) through tone.display at scale 1 (the
    reading and L_ref both at the key), once per curve: the mean and largest CIEDE2000 from the chart's own colours.
    Reported with no pass mark: AgX desaturates mid-tones by design (CW7; the eye decides)."""
    block = COLOUR_CHART_BLOCK
    chart = tone.srgb_decode(colorimetry.COLORCHECKER_SRGB8 / 255.0).astype(np.float32)
    radiance = np.repeat(np.repeat(chart[None], block, axis=0), block, axis=1)
    key = tunables["tone"]["key"]
    at_key = {**tunables, "tone": {**tunables["tone"], "referenceLuminance": key}}
    image = LinearImage(radiance, None, None, "auto", metered_luminance=key)
    truth = colorimetry.lab_from_rgb(chart)
    figures = {}
    for curve in tone.CURVES:
        rgb = tone.display(image, 0.0, at_key, curve=curve)[0]
        patches = rgb.reshape(block, len(chart), block, 3).mean(axis=(0, 2)) / 255.0
        delta = colorimetry.delta_e2000(colorimetry.lab_from_rgb(tone.srgb_decode(patches)), truth)
        figures[curve] = {"meanDeltaE": float(delta.mean()), "maxDeltaE": float(delta.max())}
    return figures


def wall_box_b_star(rgb8, boxes) -> float:
    """CIELAB b* of the mean of lin() over the pixels of `rgb8` (a toned image, 8-bit) inside `boxes` (LOOK_BOXES'
    form): below 0 is bluish. [TH-51]'s measure; the backlog's, Plan 4 Task 4's. NaN when no pixel is inside the boxes
    (an image smaller than the one they refer to)."""
    pixels = np.asarray(rgb8)[box_mask(np.shape(rgb8), boxes)]
    if len(pixels) == 0:
        return math.nan
    return float(colorimetry.lab_from_rgb(lin(pixels).mean(axis=0))[2])


def _mark(value, bar, absolute=False) -> dict:
    """A check: its value, its bar (a number: at most it; [low, high]: within it; {"min": low} or {"max": high} or both:
    at least it, at most it, or within them, the form for a bar with only one side; None: no bar yet) and whether it
    passes (None without a value or a bar). `absolute` compares |value| with the bar."""
    if value is None or bar is None:
        passed = None
    elif isinstance(bar, dict):
        passed = bool(value >= bar.get("min", -math.inf) and value <= bar.get("max", math.inf))
    elif isinstance(bar, list):
        passed = bool(bar[0] <= value <= bar[1])
    else:
        passed = bool((abs(value) if absolute else value) <= bar)
    return {"value": value, "bar": bar, "pass": passed}


def _measure_layers(folder: Path):
    """(direct, albedo, emission, indirect, glass) of a case's gpu/measure.npz, or None when it has none. `indirect` is
    None in a measure.npz of renderer 0.4.0, which has no such layer; `glass` (the pixels seen through glass, BL-157) is
    None in one before renderer 0.10.0 or of a scene that draws no glass, which is then measured as before."""
    path = folder / "gpu" / MEASURE
    if not path.is_file():
        return None
    with np.load(path, allow_pickle=False) as layers:
        return (layers["direct"], layers["albedo"], layers["emission"],
                layers["indirect"] if "indirect" in layers.files else None,
                layers["glass"] if "glass" in layers.files else None)


def dot_figures(rgb8, albedo=None) -> dict:
    """The dots of an 8-bit display image (UC-41, Plan 5): {"frame16", "frame32", "lightFlat16"}. `frame16` and
    `frame32` count the pixels of the whole frame whose luma is more than 16, and more than 32, codes above the median
    of their 5 x 5 neighbourhood (`clean_check.dot_mask`); `lightFlat16` counts the 16-code dots on the light flat
    surfaces of the linear `albedo` layer of measure.npz (`clean_check.light_flat_mask`: walls, ceilings and light
    floors, where a dot is noise and never the picture), None without an albedo."""
    fine = clean_check.dot_mask(rgb8, 16)
    return {"frame16": int(fine.sum()), "frame32": int(clean_check.dot_mask(rgb8, 32).sum()),
            "lightFlat16": None if albedo is None else int((fine & clean_check.light_flat_mask(albedo)).sum())}


def against_previous(gpu: Path, previous_gpu: Path) -> dict:
    """The light of a GPU job against the same case's in an earlier run (the anti-goal bars of Plan 5 spec §4 and Plan 6
    spec §4; UC-41): {"meanLuminance", "emitters", "room"}. `gpu` and `previous_gpu` are job folders (a comparison run's
    `<case>/gpu/`, or the same layout in a calibration run), read only. `meanLuminance` is the mean Rec. 709 luma of
    `gpu`'s `final.npz` radiance over `previous_gpu`'s; `emitters` is the same ratio over the pixels where `gpu`'s own
    `measure.npz` emission luma is above 0. Those are the lamps and other emitters the camera sees, but in most cases
    mostly the sky: on `example7` by day 96 % of the emitter radiance is in the pixels of the sky picture, and
    `alps-hotel` has 193,872 emitter pixels. So the figure guards the bright points only where the emitters are lamps.
    `room` (Plan 6) is the same ratio over the pixels where neither run's `measure.npz` emission is above 0: the
    glows (four times brighter) and the sky seen directly leave it out, so it is the light the room itself receives
    (what the lamps' light and the sky's change, k·t, move), and `meanLuminance` is not hidden by them.
    A ratio is None when it cannot be made: `emitters` for a `gpu` with no measure.npz or no such pixel, `room` when
    either job has no measure.npz or the two have no pixel in common that no emitter covers, or when the two images
    are of different sizes (the emission layers of two sizes cannot be combined); either ratio for a previous render of
    no light there (a division by 0). None of the three is a mark: the bars are read by the plans' tasks, not here."""
    now, before = (LinearImage.load(folder / "final.npz").radiance for folder in (gpu, previous_gpu))
    y_now, y_before = luminance(now), luminance(before)

    def ratio(over_now, over_before):
        base = over_before.mean()
        return float(over_now.mean() / base) if base > 0 else None

    def emission_seen(folder):
        """The pixels where `folder`'s measure.npz emission is above 0; None without the file or of another size."""
        if not (folder / MEASURE).is_file():
            return None
        with np.load(folder / MEASURE, allow_pickle=False) as layers:
            seen = luminance(layers["emission"]) > 0
        return seen if seen.shape == y_now.shape else None

    emitters = room = None
    if y_now.shape == y_before.shape:
        seen_now, seen_before = emission_seen(gpu), emission_seen(previous_gpu)
        if seen_now is not None and seen_now.any():
            emitters = ratio(y_now[seen_now], y_before[seen_now])
        if seen_now is not None and seen_before is not None:
            quiet = ~(seen_now | seen_before)
            if quiet.any():
                room = ratio(y_now[quiet], y_before[quiet])
    return {"meanLuminance": ratio(y_now, y_before), "emitters": emitters, "room": room}


def sky_behind_glow(gpu: Path, noglow: Path, tunables: dict) -> dict | None:
    """Whether the painted sky is still behind a lamp's glowing glass when the glow is on (BL-001, [TH-55], [TH-56]):
    `gpu` and `noglow` are the job folders of the glow-on and the glow-off renders of one case (`<case>/gpu` and
    `<case>/gpu-noglow`), read only. The pixels looked at are those where the two `measure.npz` emission luminances differ
    by more than `GLOW_DIFFERS` of the larger one, whatever the renderer does there (`of`: how many), and of those the ones
    whose glow-off `sky_mask` is at least `SKY_BEHIND_MIN`, so the painted sky is behind the glass there (`pixels`).
    Over `pixels`, `maskDifference` is the mean of |sky_mask glow on - glow off| (a NaN counts as 0) and `darkerShare` the
    share of them that are darker in the toned glow-on image than in the toned glow-off one (`tone.display` with
    `tunables`, offset 0) by more than `checks.skyBehindGlowDarkerCodes` codes in any channel: a shade must never be darker
    than the same shade with its glow off. Both are None when `pixels` is 0 (nothing to measure). The whole result is None
    when either render lacks sky layers, `final.npz` or `measure.npz`, or the two are of different sizes."""
    if not all((folder / name).is_file() for folder in (gpu, noglow) for name in ("final.npz", MEASURE)):
        return None
    on, off = LinearImage.load(gpu / "final.npz"), LinearImage.load(noglow / "final.npz")
    if on.sky_mask is None or off.sky_mask is None:
        return None
    emission = []
    for folder in (gpu, noglow):
        with np.load(folder / MEASURE, allow_pickle=False) as layers:
            emission.append(luminance(layers["emission"]))
    y_on, y_off = emission
    if not (y_on.shape == y_off.shape == on.sky_mask.shape == off.sky_mask.shape):
        return None
    differs = np.abs(y_on - y_off) > GLOW_DIFFERS * np.maximum(y_on, y_off)
    mask_on, mask_off = (np.nan_to_num(image.sky_mask, nan=0.0) for image in (on, off))
    behind = differs & (mask_off >= SKY_BEHIND_MIN)
    figures = {"pixels": int(behind.sum()), "of": int(differs.sum()), "maskDifference": None, "darkerShare": None}
    if behind.any():
        codes_on, codes_off = (tone.display(image, 0.0, tunables)[0].astype(np.int16) for image in (on, off))
        darker = ((codes_off - codes_on) > tunables["checks"]["skyBehindGlowDarkerCodes"]).any(axis=-1)
        figures["maskDifference"] = float(np.abs(mask_on - mask_off)[behind].mean())
        figures["darkerShare"] = float(darker[behind].mean())
    return figures


def _chroma_of_mean(rgb8, region) -> float:
    mean = lin(rgb8[region]).mean(axis=0)
    return float(colorimetry.chroma_hue(colorimetry.lab_from_rgb(mean))[0])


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


def _toned(folder: Path, tunables: dict, gpu: str = "gpu") -> tuple[np.ndarray, LinearImage, float]:
    """A case's GPU image as the renderer shows it with `tunables`: tone.display of <gpu>/final.npz (`gpu`, or NO_GLOW
    for the glow-off render), offset 0; with the image and the automatic EV."""
    image = LinearImage.load(folder / gpu / "final.npz")
    rgb, auto = tone.display(image, 0.0, tunables)
    return rgb, image, auto


def _night_cases(run: Path, cases, notes: list[str]) -> list[str]:
    """The `cases` whose package in `run`, `<case>/gpu/*.sh3d_render.json`, has `environment.sun.enabled` false. A case
    with no package is not one; one whose package cannot be read adds a note to `notes` and is not one either."""
    return [case for case, sun in _sun_settings(run, cases, notes).items() if not sun]


def _sun_settings(run: Path, cases, notes: list[str]) -> dict:
    """{case: its package's `environment.sun.enabled`} for the `cases` with a readable package (see _night_cases)."""
    settings = {}
    for case in cases:
        packages = sorted((run / case / "gpu").glob("*.sh3d_render.json"))
        if not packages:
            continue
        try:
            sun = json.loads(packages[0].read_text(encoding="utf-8"))["environment"]["sun"]["enabled"]
        except (OSError, ValueError, KeyError, TypeError) as error:
            notes.append(f"{case}: cannot read the sun setting of {packages[0].name}: {type(error).__name__}: {error}")
            continue
        settings[case] = bool(sun)
    return settings


def look_summary(run: Path, tunables: dict, no_sky: Path | None = None, previous: Path | None = None) -> dict:
    """The tone, sky and night figures of contract §13 from a run folder, reading only: per case the mean display
    luminance of the GPU image (`final.npz` toned with `tunables`, which is the renderer's own final.png when it runs
    with them) and of SunFlow's PNG (a comparison figure: band (a), GPU over SunFlow, is gone since Plan 3), and the
    reflected L-bar (over the pixels the automatic exposure keeps: unlit and sky pixels left out, `tone.left_out`);
    `referenceLuminance`, the median incident reading (`metered_luminance`) of GOLDEN_DAY_CASES, a case metered
    reflected named in `notes` and left out; (b) each
    night's GPU mean display luminance over its day's; (c) per window case, the pixels with a channel at 255 inside its
    window boxes and anywhere, as fractions of the image; the sky boxes' GPU over SunFlow display luminance; for
    NIGHT_SKY_CASE its sky and lamp-lit wall display luminance and the mean linear luminance of its room (the pixels
    outside its home's window boxes), and with `no_sky` (a case folder of the same night rendered with no sky) the
    same of that render and how much the sky adds to the room; (d) per case the grain (`clean_check.grain`, UC-20: the
    share of the pixels in flat areas that are bright dots) of the GPU image as shown (the toned `final.npz`, as for
    the other figures), and `nightGrainOverDay`: the largest grain of the night cases (those whose package,
    `<case>/gpu/*.sh3d_render.json`, has `environment.sun.enabled` false, whether or not they are in NIGHT_PAIRS) over
    the largest of the DAY_CASES present, None when either side is empty or the day maximum is 0 (the LAMP_CASES are
    left out of the night side: they are views chosen to show lamps); (e) per case whose
    GPU image has a sky layer, `paneNoise`: clean_check.pane_noise (AC-12-3, the grain inside the windows) of the GPU's
    display image and of SunFlow's PNG, both over the GPU job's `sky_mask` (the bar `checks.paneNoiseMax` is for the
    GPU's). Plan 3's look checks (spec §5.6) per case: `whitePoint` (W, its colour temperature and its sensitivity to
    the framing, from measure.npz), `ex1` (the grey card after exposure), `whiteWall`, `tm5`, `tm6` and, by day,
    `cw1` (see the module's measure constants); once per run `colourChart`. `checks` marks b, c, tm5, tm6, and for day
    cases cw1, ex1 and whiteWall, against `checks` of `tunables` ({value, bar, pass}; a bar not in config yet is None), and `failed` lists
    the checks that fail. `notes` names an image that is not LOOK_IMAGE_SIZE, the size the boxes refer to, a package
    whose sun setting cannot be read (that case is then neither a night nor a day case) and a case without
    measure.npz, or with one of renderer 0.4.0 (no `indirect` layer: the day case's `cw1` and `whitePoint.measured` then
    use the direct light only).

    Plan 4: `cw1` (day cases) is measured on `white_point.total_light_region`, the pixels the white point is measured
    on. `whitePoint[case].measured` is W measured again from measure.npz with `white_point.meter` (its CCT and Duv are
    Krystek's, `colorimetry.cct_duv`, beside the McCamy `cct_K` of the stored W). `wallBox` is Example7's wall box b*
    (LOOK_BOXES["wallBox"]), marked `wallB:<case>` at `checks.wallBoxBStarMin` ([TH-51]). `speckles` is
    `clean_check.speckles` of each image. With `previous` (a run folder, read only), each case in both runs gets
    `noise:<case>`, its grain and speckles against the previous run's image (re-toned with `tunables`), and each night
    case in both `nightW:<case>`, Δuv of its white point from the previous run's, against
    `checks.neutralWhiteDeltaUvMax`. A lamp case with a `gpu-noglow` render compares its noise with that render instead,
    previous or not; one without it has a failed `noise:<case>` (value and bar None, no figures) and a note. A case that
    is not in `previous` gets a note naming the marks it lacks. `noise` holds the figures: {case: {against, grain, speckles}}, each {new, before, limit}; the mark's
    value and bar are {grain, speckles} (new, and the limit: before x (1 + `checks.noiseIncreaseMax`) plus
    `checks.noiseGrainAllowance` or `checks.noiseSpeckleAllowance`; no division, so a clean case has a bar too).

    Plan 5: `dots` is {case: `dot_figures`}: {frame16, frame32, lightFlat16}, the dots of the GPU image (more than 16 and
    more than 32 codes above their 5 x 5 median) in the whole frame, and the 16-code ones on the light flat albedo
    surfaces (None without measure.npz). With `previous`, `againstPrevious` is {case: `against_previous`}: {meanLuminance,
    emitters, room}, this run's mean linear luminance, that of the pixels with emission, and (Plan 6) that of the
    pixels neither run's measure.npz has emission at, over `previous`'s, for each case in both runs. None is a mark:
    never in `checks` or `failed`.

    Plan 7: `skyBehindGlow` is {case: `sky_behind_glow`}: {pixels, of, maskDifference, darkerShare} for each lamp case whose
    glow-on and glow-off renders both have sky layers and a measure.npz, and each such case has the mark
    `skyBehindGlow:<case>` ([TH-55], [TH-56]: `checks.skyBehindGlowMaskMax`, `checks.skyBehindGlowDarkerShareMax`; value and
    bar {maskDifference, darkerShare}; failing when either fails; with `pixels` 0 no verdict, but a failure and a note for
    PENDANT_CASE). A LENS_CASES case gets
    no size note and none of the box figures (`c`, `sky`, `wallBox`) but LENS_NOTE; every other mark applies to it."""
    gpu, sunflow, radiance, lbar, sky_mask, images, autos, measured = {}, {}, {}, {}, {}, {}, {}, {}
    for folder in sorted(path for path in Path(run).iterdir() if (path / "gpu" / "final.npz").is_file()):
        gpu[folder.name], image, autos[folder.name] = _toned(folder, tunables)
        images[folder.name] = image
        measured[folder.name] = _measure_layers(folder)
        radiance[folder.name] = image.radiance
        sky_mask[folder.name] = image.sky_mask
        lbar[folder.name] = tone.log_average_luminance(image.radiance, tunables, tone.left_out(image))
        if (folder / "sunflow.png").is_file():  # a case without a SunFlow reference keeps its GPU figures (BL-006)
            with Image.open(folder / "sunflow.png") as png:
                sunflow[folder.name] = np.asarray(png.convert("RGB"))
    mean = {case: {"gpu": mean_display_luminance(gpu[case]),
                   "sunflow": mean_display_luminance(sunflow[case]) if case in sunflow else None} for case in gpu}
    for figures in mean.values():
        figures["ratio"] = None if figures["sunflow"] is None else figures["gpu"] / figures["sunflow"]
    readings = {case: images[case].metered_luminance for case in GOLDEN_DAY_CASES if case in images}
    golden = [reading for reading in readings.values() if reading is not None]
    summary = {
        "run": str(run), "tone": tunables["tone"], "meanDisplayLuminance": mean, "logAverageLuminance": lbar,
        "referenceLuminance": {"median": statistics.median(golden) if golden else None,
                               "of": [case for case, reading in readings.items() if reading is not None]},
        "b": {night: mean[night]["gpu"] / mean[home]["gpu"] for night, home in NIGHT_PAIRS.items()
              if night in mean and home in mean},
        "c": {}, "sky": {}, "nightSky": {},
        "notes": [f"{case}: {image.shape[1]} x {image.shape[0]}, not the {LOOK_IMAGE_SIZE[0]} x {LOOK_IMAGE_SIZE[1]} "
                  "the boxes refer to" for case, image in gpu.items()
                  if (image.shape[1], image.shape[0]) != LOOK_IMAGE_SIZE and case not in LENS_CASES]}
    summary["notes"] += [LENS_NOTE.format(case) for case in LENS_CASES if case in gpu]  # instead of the size note
    summary["grain"] = {case: clean_check.grain(image) for case, image in gpu.items()}
    summary["speckles"] = {case: clean_check.speckles(image) for case, image in gpu.items()}
    summary["dots"] = {case: dot_figures(image, None if measured[case] is None else measured[case][1])
                       for case, image in gpu.items()}
    if previous is not None:  # the cases in both runs; neither this nor `dots` is a mark
        summary["againstPrevious"] = {
            case: against_previous(Path(run) / case / "gpu", Path(previous) / case / "gpu")
            for case in gpu if (Path(previous) / case / "gpu" / "final.npz").is_file()}
    summary["paneNoise"] = {case: {"gpu": clean_check.pane_noise(gpu[case], sky_mask[case]),
                                   "sunflow": clean_check.pane_noise(sunflow[case], sky_mask[case])
                                   if case in sunflow else None}
                            for case in gpu if sky_mask[case] is not None}
    night_cases = [case for case in _night_cases(Path(run), gpu, summary["notes"]) if case not in LAMP_CASES]
    day_grain = [summary["grain"][case] for case in DAY_CASES if case in gpu]
    summary["nightGrainOverDay"] = (max(summary["grain"][case] for case in night_cases) / max(day_grain)
                                    if night_cases and day_grain and max(day_grain) > 0 else None)
    for case, boxes in LOOK_BOXES["window"].items():
        if case in gpu:
            flat = (gpu[case] == 255).any(axis=-1)
            summary["c"][case] = {"window": float((flat & box_mask(flat.shape, boxes)).sum() / flat.size),
                                  "image": float(flat.sum() / flat.size)}
    for case, boxes in LOOK_BOXES["sky"].items():
        if case in gpu and case in sunflow:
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
            shown, image, _ = _toned(Path(no_sky), tunables)
            night["noSky"] = {"folder": str(no_sky), "sky": mean_display_luminance(shown, sky_mask),
                              "roomMean": float(luminance(image.radiance)[room].mean())}
            night["roomMeanIncrease"] = night["roomMean"] / night["noSky"]["roomMean"] - 1
    summary["notes"] += [f"{case}: metered reflected (no incident reading): left out of the reference luminance's "
                         "median" for case, reading in readings.items() if reading is None]
    _look_checks(summary, Path(run), tunables, gpu, images, autos, measured, None if previous is None else Path(previous))
    return summary


def _look_checks(summary: dict, run: Path, tunables: dict, gpu: dict, images: dict, autos: dict, measured: dict,
                 previous: Path | None = None):
    """Plan 3's per-case look figures, the colour chart, and the marked checks (look_summary's docstring)."""
    checks, tone_values = tunables["checks"], tunables["tone"]
    degree = tone_values["whiteBalanceDegree"]
    unbalanced = {**tunables, "tone": {**tone_values, "whiteBalanceDegree": 0.0}}
    sun = _sun_settings(run, gpu, [])  # the unreadable ones are noted already
    for key in ("whitePoint", "ex1", "whiteWall", "tm5", "tm6", "cw1", "wallBox", "noise", "skyBehindGlow"):
        summary[key] = {}
    for case, rgb in gpu.items():
        image = images[case]
        summary["tm5"][case] = float(np.percentile(rgb.astype(np.float64) @ LUMA, TM5_PERCENTILE))
        reading = image.metered_luminance
        if reading is None:
            summary["ex1"][case] = None
        else:
            card = reading * 2.0 ** autos[case]
            summary["ex1"][case] = {"cardAfterExposure": card, "stops": math.log2(card / white_point.GREY_CARD)}
        w = image.white_point
        summary["whitePoint"][case] = None if w is None else {"rgb": [float(c) for c in w],
                                                              "cct_K": colorimetry.cct(w), "sensitivity": None}
        layers = measured[case]
        if layers is None:
            summary["notes"].append(f"{case}: no {MEASURE}: no TM6, white wall, CW1 or white point sensitivity")
            summary["tm6"][case] = summary["whiteWall"][case] = None
            if sun.get(case):
                summary["cw1"][case] = None
            continue
        direct, albedo, emission, indirect, glass = layers
        daylight = bool(sun.get(case))
        if daylight and indirect is None:
            summary["notes"].append(f"{case}: {MEASURE} has no indirect layer (renderer before 0.5.0): CW1 and the "
                                    "measured white point use the direct light only")
        mask = white_point.light_mask(direct, albedo, emission, image.sky_mask, image.unlit_mask, tunables,
                                      glass_mask=white_point.white_glass(glass, tunables))
        y_direct = direct @ colorimetry.REC709_Y
        median = float(np.median(y_direct[mask])) if mask.any() else math.inf
        excluded = (emission > 0).any(axis=-1) | (y_direct > SUN_PATCH_FACTOR * median)
        if image.sky_mask is not None:
            excluded |= np.nan_to_num(image.sky_mask, nan=0.0) > 0
        flat = (rgb >= FLAT_WHITE_CODE).all(axis=-1) & ~excluded
        summary["tm6"][case] = float(flat.sum() / flat.size)
        low, high = albedo.min(axis=-1), albedo.max(axis=-1)
        neutral = (low > 0) & (high <= WHITE_WALL_NEUTRAL_MAX * low)
        wall = neutral & (low >= WHITE_WALL_ALBEDO_MIN) & ~excluded
        summary["whiteWall"][case] = float(rgb[wall].mean()) if wall.sum() >= WHITE_WALL_PIXELS_MIN else None
        if w is not None:
            summary["whitePoint"][case]["sensitivity"] = white_point_sensitivity(direct, albedo, mask, tunables)
            summary["whitePoint"][case]["measured"] = _measured_white(
                white_point.meter(direct, albedo, emission, image.radiance, image.sky_mask, image.unlit_mask, tunables,
                                  indirect=indirect, daylight=daylight, glass_mask=glass), indirect is not None)
        if daylight:
            # CW1 is read where the white point is: the near-neutral pixels W is measured on under the total light
            # (white_point.total_light_region); with no indirect layer, under the direct light alone
            region = white_point.total_light_region(
                direct, np.zeros_like(direct) if indirect is None else indirect, albedo, emission, image.sky_mask,
                image.unlit_mask, tunables, glass_mask=glass)
            value = None
            if w is not None and region.any():
                without = _chroma_of_mean(tone.display(image, 0.0, unbalanced)[0], region)
                if without >= CW1_CHROMA_MIN:
                    value = _chroma_of_mean(rgb, region) / without
            summary["cw1"][case] = value
    summary["colourChart"] = colour_chart(tunables)
    for case, boxes in LOOK_BOXES["wallBox"].items():
        if case in gpu:
            b_star = wall_box_b_star(gpu[case], boxes)
            summary["wallBox"][case] = b_star if math.isfinite(b_star) else None  # its size is in the notes
    marks = {}
    for night, ratio in summary["b"].items():
        marks[f"b:{night}"] = _mark(ratio, [checks["nightOverDayMin"], checks["nightOverDayMax"]])
    for case, clip in summary["c"].items():
        marks[f"c:{case}"] = _mark(clip["window"], checks["windowClipMax"])
    for case in gpu:
        marks[f"tm5:{case}"] = _mark(summary["tm5"][case], [checks["blackPercentileMin"], checks["blackPercentileMax"]])
        marks[f"tm6:{case}"] = _mark(summary["tm6"][case], checks["flatWhiteMax"])
        if sun.get(case):  # day cases: the white wall's and the grey card's bars come from them (Task 14)
            wall_bar = ([checks["whiteWallMin"], checks["whiteWallMax"]] if "whiteWallMin" in checks
                        and "whiteWallMax" in checks else None)
            marks[f"whiteWall:{case}"] = _mark(summary["whiteWall"][case], wall_bar)
            marks[f"cw1:{case}"] = _mark(summary["cw1"][case], (1 - degree) + checks["neutralChromaSlack"])
            ex1 = summary["ex1"][case]
            marks[f"ex1:{case}"] = _mark(None if ex1 is None else ex1["stops"], checks.get("dayCardStopsMax"),
                                         absolute=True)
    for case, b_star in summary["wallBox"].items():
        marks[f"wallB:{case}"] = _mark(b_star, {"min": checks["wallBoxBStarMin"]})
    marks.update(_noise_marks(summary, run, tunables, gpu, previous))
    marks.update(_sky_behind_glow_marks(summary, run, tunables, gpu))
    if previous is not None:
        marks.update(_night_white_marks(run, previous, tunables, gpu, images, sun))
        summary["notes"] += _missing_baseline_notes(previous, gpu, sun)
    summary["checks"] = marks
    summary["failed"] = [name for name, mark in marks.items() if mark["pass"] is False]


def _measured_white(metering: white_point.Metering, with_indirect: bool) -> dict | None:
    """W as `white_point.meter` measured it from measure.npz, for the summary: its linear RGB, Krystek's CCT and Duv
    (`colorimetry.cct_duv`, the rule's own, F17), the direct-light W_d the same way, and whether the indirect layer
    was there (without it W is W_d). None when nothing in view could be measured."""
    if metering.white is None:
        return None

    def figure(w):
        cct, duv = colorimetry.cct_duv(w)
        return {"rgb": [float(c) for c in w], "cct_K": float(cct), "duv": float(duv)}

    return {**figure(metering.white), "direct": figure(metering.white_direct), "indirect": with_indirect}


def _noise_marks(summary: dict, run: Path, tunables: dict, gpu: dict, previous: Path | None) -> dict:
    """`noise:<case>` ([TH-52], the anti-goal): per case with a baseline, the grain and the speckles of its toned image
    against the baseline's, which is the case in the `previous` run (toned with `tunables` the same way), or, for a
    lamp case with a `gpu-noglow` render, that render. A lamp case without one has no baseline at all (the previous
    run is never its baseline): its mark fails, with a note, so a missing render cannot pass as a quiet one. A metric passes when it is at most before x (1 +
    `checks.noiseIncreaseMax`) plus its allowance (`noiseGrainAllowance`, `noiseSpeckleAllowance`): a run of fireflies
    is a regression, but a case with none before cannot be held to a share of nothing. Fills `summary["noise"]`."""
    checks = tunables["checks"]
    rate = checks["noiseIncreaseMax"]
    allowance = {"grain": checks["noiseGrainAllowance"], "speckles": checks["noiseSpeckleAllowance"]}
    marks = {}
    for case, rgb in gpu.items():
        baseline = None
        if case in LAMP_CASES:
            if (run / case / NO_GLOW / "final.npz").is_file():
                baseline, against = _toned(run / case, tunables, NO_GLOW)[0], "glow-off"
            else:
                marks[f"noise:{case}"] = {"value": None, "bar": None, "pass": False}
                summary["notes"].append(f"{case}: no {NO_GLOW} render: its noise mark cannot be made and counts as failed")
        elif previous is not None and (previous / case / "gpu" / "final.npz").is_file():
            baseline, against = _toned(previous / case, tunables)[0], "previous"
        if baseline is None:
            continue
        new = {"grain": summary["grain"][case], "speckles": summary["speckles"][case]}
        before = {"grain": clean_check.grain(baseline), "speckles": clean_check.speckles(baseline)}
        limit = {metric: before[metric] * (1 + rate) + allowance[metric] for metric in new}
        summary["noise"][case] = {"against": against, **{metric: {"new": new[metric], "before": before[metric],
                                                                   "limit": limit[metric]} for metric in new}}
        marks[f"noise:{case}"] = {"value": new, "bar": limit, "pass": bool(all(new[m] <= limit[m] for m in new))}
    return marks


def _sky_behind_glow_marks(summary: dict, run: Path, tunables: dict, gpu: dict) -> dict:
    """`skyBehindGlow:<case>` ([TH-55], [TH-56], BL-001): per lamp case with both its renders' sky layers and
    `measure.npz`, `sky_behind_glow`'s figures in `summary["skyBehindGlow"]` and one mark whose value is {maskDifference,
    darkerShare} and whose bar is {`checks.skyBehindGlowMaskMax`, `checks.skyBehindGlowDarkerShareMax`}: it fails when either
    figure is above its bar. When no pixel had the painted sky behind it the mark has no verdict (pass None), except for
    `PENDANT_CASE`, whose shade is there to cover sky: it fails, with a note, so a broken view or fix cannot pass silently.
    A lamp case without the figures (a night one, a render without a glow-off baseline) has neither them nor the mark."""
    checks = tunables["checks"]
    bar = {"maskDifference": checks["skyBehindGlowMaskMax"], "darkerShare": checks["skyBehindGlowDarkerShareMax"]}
    marks = {}
    for case in gpu:
        if case not in LAMP_CASES:
            continue
        dark = (run / case / DARK_GLOW / "final.npz").is_file()
        figures = sky_behind_glow(run / case / "gpu", run / case / (DARK_GLOW if dark else NO_GLOW), tunables)
        if figures is None:
            continue
        figures["baseline"] = "dark-glow" if dark else "glow-off"
        if not dark:
            summary["notes"].append(f"{case}: skyBehindGlow measured against the glow-off render (no dark-glow render)")
        summary["skyBehindGlow"][case] = figures
        value = {name: figures[name] for name in bar}
        if figures["pixels"]:
            passed = bool(all(value[name] <= bar[name] for name in bar))
        else:
            passed = False if case == PENDANT_CASE else None
            if passed is False:
                summary["notes"].append(f"{case}: the shade covered no sky pixel (no pixel where the glow changes the "
                                        "emission has the painted sky behind it in the glow-off render): the "
                                        "skyBehindGlow mark counts as failed")
        marks[f"skyBehindGlow:{case}"] = {"value": value, "bar": bar, "pass": passed}
    return marks


def _missing_baseline_notes(previous: Path, gpu: dict, sun: dict) -> list[str]:
    """A note per case that is not in the `previous` run and so lacks a mark that run would have given it: its noise
    mark (a lamp case has its glow-off render for that) and, for a night case, its `nightW` mark. Without a note a
    mistyped case id or a case added since the run would pass for want of a comparison."""
    notes = []
    for case in gpu:
        if (previous / case / "gpu" / "final.npz").is_file():
            continue
        lacks = ([] if case in LAMP_CASES else ["noise mark"]) + ([] if sun.get(case, True) else ["night white point mark"])
        if lacks:
            notes.append(f"{case}: not in the previous run ({previous.name}): no " + " and no ".join(lacks))
    return notes


def _night_white_marks(run: Path, previous: Path, tunables: dict, gpu: dict, images: dict, sun: dict) -> dict:
    """`nightW:<case>`: per night case (sun off) that is also in the `previous` run, the CIE 1960 distance of its stored
    white point from the previous run's, at most `checks.neutralWhiteDeltaUvMax`: at night W is the direct light's, so
    the lamps' glow and the sky's bounce must not have moved it (None when either run has no white point)."""
    marks = {}
    for case in gpu:
        if sun.get(case, True) or not (previous / case / "gpu" / "final.npz").is_file():
            continue
        before = LinearImage.load(previous / case / "gpu" / "final.npz").white_point
        now = images[case].white_point
        delta = None if before is None or now is None else float(colorimetry.delta_uv(now, before))
        marks[f"nightW:{case}"] = _mark(delta, tunables["checks"]["neutralWhiteDeltaUvMax"])
    return marks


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


def render_on_windows(source: Path, folder: Path, renderer: str, preset: str, glow: str = "on",
                      tunables: str | None = None, seed: int | None = None) -> dict:
    """Copies the package of `source` (every file of its folder but case.json) into `folder`, renders it there with the
    renderer's CLI (`glow`, `tunables` and `seed` as `renderer_command` takes them) and returns the `done` event;
    RuntimeError when the render ends in anything else. The renderer's stderr goes to `folder/renderer-stderr.log`."""
    for item in source.parent.iterdir():
        if item.is_file() and item.name != "case.json":
            shutil.copy2(item, folder / item.name)
    scene = windows_path(folder / source.name)
    last, started = None, time.monotonic()
    with (folder / "renderer-stderr.log").open("wb") as stderr:
        process = subprocess.Popen(renderer_command(renderer, scene, preset, glow, tunables, seed), cwd="/mnt/c",
                                   stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=stderr)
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


def local_path(text: str) -> Path:
    """A path given on the command line as a Windows path (it holds a colon) or a WSL one."""
    return wsl_path(text) if ":" in text else Path(text)


def run_tunables(run: Path) -> tuple[dict, dict]:
    """The tunables a run folder's figures are measured with (BL-135): config/tunables.json with the run's own
    `tunables-override.json` merged over it when the folder has one (`sunroom_render.config.merge_overrides`), and those
    overrides (`{}` without a file). ValueError, naming the file or the key, when the file is not a JSON object or
    names a key tunables.json has not, or of another type."""
    tunables = json.loads(TUNABLES.read_text(encoding="utf-8"))
    path = run / OVERRIDE_FILE
    if not path.is_file():
        return tunables, {}
    overrides = load_overrides(path)
    try:
        return merge_overrides(tunables, overrides), overrides
    except ValueError as error:
        raise ValueError(f"{path}: {error}") from error


def _seed(text: str) -> int:
    """`--seed`: a 32-bit unsigned integer, as the renderer's `--seed` takes it."""
    try:
        seed = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not an integer") from None
    if not 0 <= seed < SEED_MAX:
        raise argparse.ArgumentTypeError(f"{seed} is not from 0 to {SEED_MAX - 1}")
    return seed


def _tag(text: str) -> str:
    """`--tag`: one word of letters, digits, dot, underscore and hyphen: it ends a folder's name."""
    if not TAG_PATTERN.fullmatch(text):
        raise argparse.ArgumentTypeError(f"{text!r} is not one word of letters, digits, '.', '_' and '-'")
    return text


def main(argv=None) -> int:
    presets = sorted(json.loads(TUNABLES.read_text(encoding="utf-8"))["presets"])
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--cases", help="only these case ids, comma separated (default: every case found)")
    parser.add_argument("--cases-root", metavar="DIR",
                        help="read the cases from this folder (WSL or Windows path; default "
                             "plugin/build/windows-out/compare)")
    parser.add_argument("--tunables", metavar="FILE",
                        help="a JSON object of dotted keys of config/tunables.json to set for every render of the run "
                             "(WSL or Windows path; BL-135): checked first against the repo's config/tunables.json, "
                             "so a misspelt key stops the run and the installed renderer must come from the same "
                             "commit (render-core/tools/install_windows.sh), else every case may fail; the run "
                             "folder keeps a copy, tunables-override.json")
    parser.add_argument("--seed", type=_seed, metavar="N",
                        help="LuxCore's seed for every render of the run, 0 to 2**32 - 1 (default: LuxCore's own); "
                             "recorded in the run folder's seed.json")
    parser.add_argument("--tag", type=_tag, metavar="WORD",
                        help="name the run folder <time>-<tag> (after -calibration for a calibration run)")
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
    parser.add_argument("--previous", metavar="RUN",
                        help="with --summary: an older run folder (WSL or Windows path; read only; an error when it is "
                             "not a folder): each case in both gets noise marks against it ([TH-52]) and each night "
                             "case a white point mark (the lamp cases' noise marks use their own glow-off render); a "
                             "case not in it gets a note; each case in both also gets its light against it, "
                             "`againstPrevious` (no mark)")
    args = parser.parse_args(argv)
    if args.summary or args.from_run:  # these read a run folder and render nothing
        given = [name for name, value in (("--cases-root", args.cases_root), ("--tunables", args.tunables),
                                          ("--seed", args.seed), ("--tag", args.tag)) if value is not None]
        if given:
            parser.error(f"{', '.join(given)}: for a run that renders, not for --summary or --from (a --summary "
                         f"measures with the run folder's own {OVERRIDE_FILE})")
    if args.summary:
        previous = local_path(args.previous) if args.previous else None
        if previous is not None and not previous.is_dir():
            parser.error(f"--previous {args.previous} is not a folder: a mistyped run gives no noise or night white "
                         "point mark, and the summary would pass without them")
        run = local_path(args.summary)
        try:
            tunables, overrides = run_tunables(run)
        except ValueError as error:
            parser.error(str(error))
        summary = look_summary(run, tunables, local_path(args.no_sky) if args.no_sky else None, previous)
        summary["tunablesOverride"] = overrides
        print(json.dumps(_json_safe(summary), indent=2, ensure_ascii=False))
        return 1 if summary["failed"] else 0
    if args.no_sky:
        parser.error("--no-sky needs --summary")
    if args.previous:
        parser.error("--previous needs --summary")
    if args.from_run:
        if not args.calibration:
            parser.error("--from needs --calibration")
        run = local_path(args.from_run)
        notes = {"notes": []}
        measured, measured_off = {}, {}
        for folder in sorted(run.iterdir()):
            if (folder / PATCHES_FILE).is_file():
                measure_into(folder, notes, measured, measured_off)
        rows = write_calibration(run, measured, measured_off)
        summary = _calibration_summary(run, rows, lamp_rows(lamp_homes(measured), measured_off))
        summary["notes"] = notes["notes"]
        print(json.dumps(_json_safe(summary), indent=2, ensure_ascii=False))
        return 0 if not notes["notes"] else 1

    overrides = {}
    if args.tunables is not None:  # before any render: a misspelt key would otherwise cost every case its render
        try:
            overrides = load_overrides(local_path(args.tunables))
            merge_overrides(json.loads(TUNABLES.read_text(encoding="utf-8")), overrides)
        except ValueError as error:
            parser.error(f"--tunables: {error}")
    ids = args.cases.split(",") if args.cases else None
    root = local_path(args.cases_root) if args.cases_root else CASES
    cases = read_cases(root, ids)
    if args.calibration:
        cases = [case for case in cases if (case.package.parent / PATCHES_FILE).is_file()]
    if not cases or (ids and len(cases) != len(ids)):
        found = sorted(path.parent.name for path in root.glob("*/case.json"))
        sys.exit(f"compare: no such case in {root} for {ids or 'any id'}; found: {', '.join(found) or 'none'}. "
                 "Run plugin/tools/windows_test.sh --select ComparisonWinTest first")
    local = powershell("[Console]::Out.Write($env:LOCALAPPDATA)")
    renderer = local + "\\Sunroom\\renderer\\sunroom-render.cmd"
    if not wsl_path(renderer).is_file():
        sys.exit(f"compare: {renderer} not found: run render-core/tools/install_windows.sh")
    run = wsl_path(local) / "Sunroom" / "compare" / (time.strftime("%Y%m%d-%H%M%S")
                                                     + ("-calibration" if args.calibration else "")
                                                     + (f"-{args.tag}" if args.tag else ""))
    run.mkdir(parents=True)
    log(f"run folder {windows_path(run)}")
    # the run's own settings, recorded before the first render; the renderer is asked for each only when it was given,
    # so a plain run's command lines are as they were (renderers before 0.8.2 do not know the flags)
    (run / OVERRIDE_FILE).write_text(json.dumps(overrides, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (run / SEED_FILE).write_text(json.dumps({"seed": args.seed}) + "\n", encoding="utf-8")
    settings = {}
    if args.tunables is not None:
        settings["tunables"] = windows_path(run / OVERRIDE_FILE)
    if args.seed is not None:
        settings["seed"] = args.seed
    render = partial(render_on_windows, renderer=renderer, preset=args.preset, **settings)
    reports, measured, measured_off, rows = {}, {}, {}, []
    for case in cases:
        log(f"{case.id} ({len(reports) + 1} of {len(cases)})")
        reports[case.id] = compare_case(case, run, render)
        write_report(run, reports, args.preset, overrides, args.seed)
        write_index(run, reports)
        log(f"  matched EV {_number(reports[case.id]['matchedEV'], '+.2f')}, notes: {reports[case.id]['notes']}")
        if args.calibration and (run / case.id / "gpu" / "final.npz").is_file():
            shutil.copyfile(case.package.parent / PATCHES_FILE, run / case.id / PATCHES_FILE)
            measure_into(run / case.id, reports[case.id], measured, measured_off)
            try:
                rows = write_calibration(run, measured, measured_off)
            except OSError as error:
                reports[case.id]["notes"].append(f"calibration table not written: {type(error).__name__}: {error}")
            write_report(run, reports, args.preset, overrides, args.seed)
    summary = {"runFolder": windows_path(run), "runFolderWsl": str(run), "preset": args.preset,
               "tunablesOverride": overrides, "seed": args.seed, "cases": reports,
               "missingReferences": missing_references(reports)}
    if args.calibration:
        summary["calibration"] = _calibration_summary(run, rows, lamp_rows(lamp_homes(measured), measured_off))
    print(json.dumps(_json_safe(summary), indent=2, ensure_ascii=False))
    return 1 if any(case_failed(case_id, report) for case_id, report in reports.items()) else 0


def _calibration_summary(run: Path, rows: list[dict], lamp: list[dict] = ()) -> dict:
    """The rows out of tolerance and those left out, and where the table is. With `lamp` rows ([TH-50], `lamp_rows`)
    also `lampRows` (their number), `lampMissed` (those over `checks.lampLightChangeMax`), `lampLeftOut` and
    `lampPatches`: which patches of each lamp home were measured and which left out."""
    summary = {"table": str(run / "calibration.md"), "rows": len(rows),
               "missed": [f"{row['check']} {row['light']} {row['pair']} {row['patch']}: "
                          + (f"{row['error'] * 100:+.1f} %" if row["error"] is not None else row["note"])
                          for row in rows if row["within"] is False],
               "leftOut": [f"{row['check']} {row['light']} {row['pair']} {row['patch']}: {row['leftOut']}"
                           for row in rows if row["leftOut"]]}
    if lamp:
        summary["lampRows"] = len(lamp)
        summary["lampMissed"] = [f"{row['home']} {row['patch']}: {(row['ratio'] - 1) * 100:+.1f} %"
                                 for row in lamp if row["within"] is False]
        summary["lampLeftOut"] = [f"{row['home']} {row['patch']}: {row['leftOut']}" for row in lamp if row["leftOut"]]
        summary["lampPatches"] = lamp_patches(lamp)
    return summary


if __name__ == "__main__":
    sys.exit(main())
