# SPDX-License-Identifier: GPL-2.0-or-later
"""GPU renders beside SunFlow's (UC-31): the comparison packages rendered on the Windows GPU and laid out side by side.

    render-core/.venv/bin/python plugin/tools/compare.py [--cases ID,...] [--preset standard]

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

Luminance is Rec. 709; ``lin()`` is the sRGB decode. Needs NumPy, Pillow and ``sunroom_render``, all in
``render-core/.venv``, and, to render, the renderer installed (``render-core/tools/install_windows.sh``). Prints the
report as one JSON object on stdout (progress on stderr); exit 1 when a case could not be compared.
"""
import argparse
import html
import json
import math
import shutil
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
CASES = REPO / "plugin" / "build" / "windows-out" / "compare"
TUNABLES = REPO / "config" / "tunables.json"
DEFAULT_PRESET = "standard"
CLIP_LEVEL = 250  # a SunFlow pixel with a channel at 250 or more is clipped: its colour says little about its light
GRID = (4, 3)  # patch ratios: columns, rows (a 4:3 image gives square cells)
_REC709 = np.array([0.2126, 0.7152, 0.0722])


def log(message):
    print("compare: " + message, file=sys.stderr, flush=True)


# ---- the numbers ----

def lin(rgb8) -> np.ndarray:
    """The sRGB decode of 8-bit values: float64 in 0..1 of the same shape."""
    encoded = np.asarray(rgb8, dtype=np.float64) / 255
    return np.where(encoded <= 0.04045, encoded / 12.92, ((encoded + 0.055) / 1.055) ** 2.4)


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
    """`value` with every NaN or infinite float replaced by None, for strict JSON."""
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
    args = parser.parse_args(argv)

    ids = args.cases.split(",") if args.cases else None
    cases = read_cases(CASES, ids)
    if not cases or (ids and len(cases) != len(ids)):
        found = sorted(path.parent.name for path in CASES.glob("*/case.json"))
        sys.exit(f"compare: no such case in {CASES} for {ids or 'any id'}; found: {', '.join(found) or 'none'}. "
                 "Run plugin/tools/windows_test.sh --select ComparisonWinTest first")
    local = powershell("[Console]::Out.Write($env:LOCALAPPDATA)")
    renderer = local + "\\Sunroom\\renderer\\sunroom-render.cmd"
    if not wsl_path(renderer).is_file():
        sys.exit(f"compare: {renderer} not found: run render-core/tools/install_windows.sh")
    run = wsl_path(local) / "Sunroom" / "compare" / time.strftime("%Y%m%d-%H%M%S")
    run.mkdir(parents=True)
    log(f"run folder {windows_path(run)}")

    render = partial(render_on_windows, renderer=renderer, preset=args.preset)
    reports = {}
    for case in cases:
        log(f"{case.id} ({len(reports) + 1} of {len(cases)})")
        reports[case.id] = compare_case(case, run, render)
        write_report(run, reports, args.preset)
        write_index(run, reports)
        log(f"  matched EV {_number(reports[case.id]['matchedEV'], '+.2f')}, notes: {reports[case.id]['notes']}")
    print(json.dumps(_json_safe({"runFolder": windows_path(run), "runFolderWsl": str(run), "preset": args.preset,
                                 "cases": reports}), indent=2))
    return 0 if all(report["matchedEV"] is not None for report in reports.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
