# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Denoising (AC-20-1, UC-20): High with and without OIDN, each against a reference at 4 x High's samples.

    render-core/.venv/bin/python render-core/tools/denoise_check.py [--run FOLDER] [--case NAME]
        [--reference-seed SEED|default]

Takes the comparison package of a case (default `example7`: the case folder's `gpu\\scene.sh3d_render.json` and the
`.glb` it names) from a comparison run folder (default the final one of 20 Nov 2026,
`%LOCALAPPDATA%\\Sunroom\\compare\\20261120-135605`; `--run` takes a Windows or a WSL path), copies the two files into
`%LOCALAPPDATA%\\Sunroom\\compare\\denoise-<yyyyMMdd-HHmmss>\\package\\` (never rendering in the source run folder, never
in `...\\Sunroom\\jobs`) and renders it there, one render at a time, with the installed Windows renderer's CLI
(`sunroom-render.cmd render`, on the GPU), as the user would:

- `high`: `--preset high`, nothing about denoising, so the package's own default (OIDN on) applies: AC-20-1's "applied
  by default";
- `high-no-denoise`: `--preset high --no-denoise`: AC-20-1's "can be turned off"; `done.times.denoise_s` must be 0;
- `reference`: the package with `quality.haltSamples` at 4 x the samples the `high` render delivered (LuxCore halts at
  the first poll past the halt, so that is a little over High's 128) and `quality.haltTime_s` at 4 x High's, denoised,
  rendered with LuxCore seed `--reference-seed` (default 7; see below).

The seed. The renderer sets none, so every CLI render runs with LuxCore's own default seed and gives the same noise
(two denoised High renders of different runs agree at SSIM 0.997, two undenoised ones at 0.979): a reference rendered
the same way shares High's first samples, and the SSIM comes out higher than against an independent reference (Example7:
0.966 against 0.945). The CLI has no seed option and the renderer is not changed for this, so the reference runs through
this script's own worker (`--worker`, not for people): the installed renderer's `python.exe` runs this file, which wraps
`RenderJob._settings` (as clean_check.py does) to add the LuxCore property `renderengine.seed` = SEED to the job's own
settings and then runs the job as the CLI does. Seeds 1, 7 and 12345 all gave independent noise (SSIM 0.944 to 0.946).
`--reference-seed default` renders the reference by the CLI like High, with LuxCore's own seed, which reproduces the
shared-seed figure (0.966). `high` and `high-no-denoise` always go through the CLI.

Each render's images (`final.png`, `final.npz`, `final.exr`, `preview.png`, the OIDN guides) and `renderer.log` are moved
into `<run>\\<setting>\\`, beside the renderer's stderr (`renderer-stderr.log`).

Prints one JSON object on stdout (progress and a table on stderr): per render the device, samples, `done.times` and
notes, and `ssim` of `high` and of `high-no-denoise` against `reference`, with `proposedTH13c`, the `high` value rounded
down to 0.01 (docs/requirements/review.md section 7). The SSIM is the formula of `bench/lux/compare.py` (loaded from that
file, so it stays one): on the luma of final.png (Rec. 709 weights on the encoded values scaled to 0..1, clipped), the
mean of the local SSIM in 8 px box windows with C1 = 0.01^2 and C2 = 0.03^2. final.png is what the user gets, each render
at its own automatic exposure; `ssimAtReferenceExposure` is the same SSIM with each render's `final.npz` toned
(`sunroom_render.tone.display`, `config/tunables.json`) at the reference's exposure, since a noisy image's automatic
exposure is not a clean one's (`exposure.auto_EV` is in the report). `proposedTH13c` is only as independent as the
reference is: with `--reference-seed default` it is flattered.

Exit code 1 when a render does not end `done` on the GPU, when `high` did not denoise or `high-no-denoise` did, or when
the reference has fewer than 4 x High's samples. Needs NumPy, Pillow and `sunroom_render` (all in `render-core/.venv`)
and the renderer installed (`render-core/tools/install_windows.sh`).
"""
import argparse
import importlib.util
import json
import math
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

from sunroom_render import tone
from sunroom_render.linear_image import LinearImage

REPO = Path(__file__).resolve().parents[2]
TUNABLES = REPO / "config" / "tunables.json"
BENCH_COMPARE = REPO / "bench" / "lux" / "compare.py"
DEFAULT_RUN = "20261120-135605"
DEFAULT_CASE = "example7"
PRESET = "high"
FACTOR = 4  # the reference's samples over High's (AC-20-1)
DEFAULT_REFERENCE_SEED = 7  # any other than the CLI's own gives noise independent of High's (1, 7, 12345 did)
BAR_STEP = 0.01  # [TH-13c] is proposed in steps of this
MOVED = ("final.png", "final.npz", "final.exr", "preview.png", "renderer.log", "albedo.exr", "normal.exr")
_REC709 = np.array([0.2126, 0.7152, 0.0722])


def log(message: str) -> None:
    print("denoise_check: " + message, file=sys.stderr, flush=True)


# ---- the numbers ----

def load_ssim():
    """`ssim(a, b)` of bench/lux/compare.py, loaded from the file: the one formula (R3)."""
    spec = importlib.util.spec_from_file_location("bench_lux_compare", BENCH_COMPARE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.ssim


def luma(png: Path) -> np.ndarray:
    """The luma of an image as bench/lux/compare.py takes it: `clip(rgb @ [0.2126, 0.7152, 0.0722], 0, 1)` of the 8-bit
    values scaled to 0..1 (float64, height x width)."""
    with Image.open(png) as image:
        rgb = np.asarray(image.convert("RGB"), dtype=np.float64) / 255
    return np.clip(rgb @ _REC709, 0, 1)


def luma_at(npz: Path, exposure: dict, target_ev: float, tunables: dict) -> np.ndarray:
    """The luma (as `luma`) of the render whose linear image is `npz` and whose `done.exposure` is `exposure`, toned
    with `tone.display` at the total exposure `target_ev` (the automatic EV plus the offset) instead of its own."""
    rgb, _ = tone.display(LinearImage.load(npz), target_ev - exposure["auto_EV"], tunables)
    return np.clip(rgb.astype(np.float64) / 255 @ _REC709, 0, 1)


def round_down(value: float, step: float = BAR_STEP) -> float:
    """`value` rounded down to a multiple of `step`, as the proposed [TH-13c]; the rounding of the division is
    taken out first, so 0.94 stays 0.94."""
    return round(math.floor(round(value / step, 6)) * step, 6)


# ---- Windows ----

def powershell(command: str) -> str:
    """Output of a PowerShell command as UTF-8 text (cmd.exe would answer in the OEM code page)."""
    run = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
         "[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false; " + command],
        capture_output=True, check=True, stdin=subprocess.DEVNULL, cwd="/mnt/c")
    return run.stdout.decode("utf-8").strip("\r\n")


def wsl_path(windows_path: str) -> Path:
    run = subprocess.run(["wslpath", "-u", windows_path], capture_output=True, check=True, text=True)
    return Path(run.stdout.strip())


def windows_path(path: Path) -> str:
    return subprocess.run(["wslpath", "-w", str(path)], capture_output=True, check=True, text=True).stdout.strip()


def kill_windows_processes(marker: str) -> None:
    """Kills, with their children, the Windows processes whose command line holds `marker` (a package's JSON path):
    ending the WSL relay alone would leave python.exe rendering."""
    pids = powershell("Get-CimInstance Win32_Process | Where-Object { $_.ProcessId -ne $PID -and $_.CommandLine -and "
                      "$_.CommandLine.Contains('%s') } | ForEach-Object { $_.ProcessId }"
                      % marker.replace("'", "''")).split()
    for pid in pids:
        subprocess.run(["taskkill.exe", "/T", "/F", "/PID", pid], capture_output=True, cwd="/mnt/c")


def run_windows(command: list[str], scene: Path, stderr_log: Path) -> dict:
    """Runs a Windows `command` that renders the package at `scene` and prints its events as JSON lines (the CLI's, or
    the worker's `done`), the stderr in `stderr_log`; returns the `done` event, and a RuntimeError says what it ended
    with when it was anything else."""
    last, started = None, time.monotonic()
    with stderr_log.open("wb") as stderr:
        process = subprocess.Popen(command, cwd="/mnt/c", stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=stderr)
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
            kill_windows_processes(windows_path(scene))
            process.kill()
            raise
    if last is None or last.get("type") != "done":
        raise RuntimeError(f"the renderer ended with {last or 'no output'} (exit {process.returncode}); "
                           f"stderr in {stderr_log}")
    return last


def work(json_path: Path, seed: int) -> int:
    """The worker: runs the job of the package at `json_path` as the CLI does, with the LuxCore seed `seed`, and prints
    its last event as one JSON line. Imports the `sunroom_render` of the Python it runs in: the installed renderer's."""
    import pyluxcore
    from sunroom_render import devices
    from sunroom_render.config import load_config
    from sunroom_render.engine import RenderJob, RenderRequest

    own_settings = RenderJob._settings

    def settings(self, *args, **kwargs):
        properties = own_settings(self, *args, **kwargs)
        properties.Set(pyluxcore.Property("renderengine.seed", seed))
        return properties

    RenderJob._settings = settings

    def emit(event: dict) -> None:
        if event["type"] == "status":
            print(f"denoise_check worker: {event['phase']}", file=sys.stderr, flush=True)

    done = RenderJob(RenderRequest(json_path, None, None, None), emit, load_config(), devices.probe()).run()
    print(json.dumps(done), flush=True)
    return 0 if done["type"] == "done" else 1


def render_setting(package: Path, scene: Path, name: str, run: Path, command: list[str], how: str) -> dict:
    """One render of `scene` (a JSON in `package`) by `command`, its images moved into `run/name`; returns `done`."""
    log(f"{name}: {how}")
    out = run / name
    out.mkdir()
    done = run_windows(command, scene, out / "renderer-stderr.log")
    for item in MOVED:
        if (package / item).exists():
            shutil.move(package / item, out / item)
    return done


def seed_argument(text: str) -> int | None:
    """`--reference-seed`: a 32-bit unsigned integer, or `default` (None): the CLI's own seed."""
    if text == "default":
        return None
    try:
        seed = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is neither an integer nor 'default'") from None
    if not 0 <= seed < 2 ** 32:
        raise argparse.ArgumentTypeError(f"{seed} is not a 32-bit unsigned integer")
    return seed


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["--worker"]:
        return work(Path(argv[1]), int(argv[2]))
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--run", default=DEFAULT_RUN, help="the comparison run folder to take the package from: a "
                        "Windows or WSL path, or the name of a folder of %%LOCALAPPDATA%%\\Sunroom\\compare "
                        f"(default {DEFAULT_RUN})")
    parser.add_argument("--case", default=DEFAULT_CASE, help=f"the case in the run folder (default {DEFAULT_CASE})")
    parser.add_argument("--reference-seed", type=seed_argument, default=DEFAULT_REFERENCE_SEED, metavar="SEED",
                        help="the LuxCore seed of the reference: an integer (default %d), or 'default' for the "
                             "CLI's own, High's, which flatters the SSIM" % DEFAULT_REFERENCE_SEED)
    args = parser.parse_args(argv)

    local = powershell("[Console]::Out.Write($env:LOCALAPPDATA)")
    compare = wsl_path(local) / "Sunroom" / "compare"
    source = (wsl_path(args.run) if ":" in args.run else Path(args.run) if "/" in args.run else compare / args.run)
    source = source / args.case / "gpu" / "scene.sh3d_render.json"
    if not source.is_file():
        sys.exit(f"denoise_check: no package at {source}")
    install = local + "\\Sunroom\\renderer\\"
    renderer, python = install + "sunroom-render.cmd", wsl_path(install + "python\\python.exe")
    if not wsl_path(renderer).is_file() or not python.is_file():
        sys.exit(f"denoise_check: the renderer is not installed in {install}: run render-core/tools/install_windows.sh")
    high = json.loads(TUNABLES.read_text(encoding="utf-8"))["presets"][PRESET]
    ssim = load_ssim()

    run = compare / ("denoise-" + time.strftime("%Y%m%d-%H%M%S"))
    package = run / "package"
    package.mkdir(parents=True)
    log(f"run folder {windows_path(run)}, package from {windows_path(source.parent)}")
    document = json.loads(source.read_text(encoding="utf-8"))
    for name in (source.name, document["gltf"]["uri"]):
        shutil.copyfile(source.parent / name, package / name)
    scene = package / source.name

    renders, problems = {}, []
    try:
        cli = ["cmd.exe", "/c", "call", renderer, "render"]
        renders["high"] = render_setting(package, scene, "high", run, [*cli, windows_path(scene), "--preset", PRESET],
                                         f"CLI render --preset {PRESET}")
        reference_scene = package / "reference.sh3d_render.json"
        reference_document = json.loads(json.dumps(document))
        reference_document["quality"] |= {
            "preset": "custom", "haltSamples": FACTOR * renders["high"]["samples"],
            "haltTime_s": FACTOR * high["haltTime_s"], "maxPathDepth": high["maxPathDepth"], "denoise": True}
        reference_scene.write_text(json.dumps(reference_document, indent=2), encoding="utf-8")
        renders["high-no-denoise"] = render_setting(
            package, scene, "high-no-denoise", run, [*cli, windows_path(scene), "--preset", PRESET, "--no-denoise"],
            f"CLI render --preset {PRESET} --no-denoise")
        if args.reference_seed is None:
            renders["reference"] = render_setting(package, reference_scene, "reference", run,
                                                  [*cli, windows_path(reference_scene)],
                                                  "CLI render, LuxCore's own seed")
        else:
            renders["reference"] = render_setting(
                package, reference_scene, "reference", run,
                [str(python), "-X", "utf8", windows_path(Path(__file__).resolve()), "--worker",
                 windows_path(reference_scene), str(args.reference_seed)],
                f"worker render, LuxCore seed {args.reference_seed}")
    except RuntimeError as error:
        sys.exit(f"denoise_check: {error}")

    for name, done in renders.items():
        if done["stopped"] or done["device"] != "gpu":
            problems.append(f"{name}: stopped {done['stopped']}, device {done['device']}")
    if not renders["high"]["times"]["denoise_s"] > 0:
        problems.append("high: done.times.denoise_s is 0, so the default render was not denoised")
    if renders["high-no-denoise"]["times"]["denoise_s"] != 0:
        problems.append(f"high-no-denoise: done.times.denoise_s is {renders['high-no-denoise']['times']['denoise_s']}, "
                        "not 0: --no-denoise did not turn denoising off")
    if not renders["reference"]["times"]["denoise_s"] > 0:
        problems.append("reference: done.times.denoise_s is 0, so it was not denoised")
    if renders["reference"]["samples"] < FACTOR * renders["high"]["samples"]:
        problems.append(f"reference: {renders['reference']['samples']} samples, fewer than {FACTOR} x High's "
                        f"{renders['high']['samples']}")

    reference = luma(run / "reference" / "final.png")
    scores = {name: round(float(ssim(luma(run / name / "final.png"), reference)), 4)
              for name in ("high", "high-no-denoise")}
    tunables = json.loads(TUNABLES.read_text(encoding="utf-8"))
    target = renders["reference"]["exposure"]["auto_EV"] + renders["reference"]["exposure"]["exposure_EV"]
    fixed = {name: round(float(ssim(luma_at(run / name / "final.npz", renders[name]["exposure"], target, tunables),
                                    reference)), 4) for name in scores}
    report = {
        "runFolder": windows_path(run), "package": windows_path(source.parent), "case": args.case,
        "preset": PRESET, "referenceFactor": FACTOR,
        "referenceSeed": "default" if args.reference_seed is None else args.reference_seed,
        "formula": "bench/lux/compare.py ssim on the luma of final.png",
        "renders": {name: {"device": done["device"], "deviceName": done["deviceName"], "samples": done["samples"],
                           "times": done["times"], "exposure": done["exposure"], "notes": done["notes"],
                           "folder": windows_path(run / name)} for name, done in renders.items()},
        "ssim": scores,
        "ssimAtReferenceExposure": fixed,
        "samplesOverHigh": round(renders["reference"]["samples"] / renders["high"]["samples"], 3),
        "proposedTH13c": round_down(scores["high"]),
        "problems": problems}
    print(json.dumps(report, indent=2, ensure_ascii=False))
    log(f"{'setting':<18}{'samples':>8}{'render_s':>10}{'denoise_s':>11}{'auto_EV':>9}{'SSIM':>8}{'SSIM, ref. EV':>15}")
    for name, done in renders.items():
        log(f"{name:<18}{done['samples']:>8}{done['times']['render_s']:>10}{done['times']['denoise_s']:>11}"
            f"{done['exposure']['auto_EV']:>9.3f}{scores.get(name, ''):>8}{fixed.get(name, ''):>15}")
    for problem in problems:
        log("PROBLEM " + problem)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
