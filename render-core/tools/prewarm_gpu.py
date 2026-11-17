# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Compile and cache LuxCore's GPU kernels with the installed renderer (ruling R16b); run by the installer.

    python.exe render-core/tools/prewarm_gpu.py        (the installed python.exe)

The first GPU render with a LuxCore version compiles its CUDA/OptiX kernels: about 2 minutes on the target PC, and
`RenderSession.Start()` cannot be interrupted meanwhile. This renders the test fixture package (tests/fixturegen.py)
twice with the installed `sunroom_render`, on the GPU at the draft preset with denoising: the first run compiles,
the second proves the cache works. Whether a run was cold is what the engine reports: it sends `preparing-gpu` when
`RenderConfig.HasCachedKernels()` is false.

Prints one JSON line on stdout, progress on stderr. Exit code 0: the kernels are cached, or there is no CUDA GPU
and nothing to cache (`"gpu": false`). Exit code 1: the pre-warm failed (the line has an `error` field).
"""
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

TESTS = Path(__file__).resolve().parents[1] / "tests"  # fixturegen: test utility, used here to make a scene
PRESET = "draft"  # the cached kernels serve every preset, denoise on or off and the fixture variants (docs/phase1-log.md, M1)


def log(message: str) -> None:
    print(f"prewarm_gpu: {message}", file=sys.stderr, flush=True)


def render_once(json_path: Path, probe, config) -> tuple[dict, list[str], float]:
    """(result, status phases, seconds) of one GPU render of the package."""
    from sunroom_render.engine import RenderJob, RenderRequest

    phases: list[str] = []

    def emit(event: dict) -> None:
        if event["type"] == "status":
            phases.append(event["phase"])
            if event["phase"] == "preparing-gpu":
                log("compiling the GPU kernels (about 2 minutes the first time)")

    began = time.monotonic()
    result = RenderJob(RenderRequest(json_path, "gpu", PRESET, True), emit, config, probe).run()
    return result, phases, round(time.monotonic() - began, 2)


def prewarm() -> dict:
    sys.path.insert(0, str(TESTS))
    import fixturegen
    import sunroom_render
    from sunroom_render import devices
    from sunroom_render.config import load_config

    config = load_config()
    probe = devices.probe()
    report = {"luxcore": probe.luxcore, "package": str(Path(sunroom_render.__file__).parent), "gpu": bool(probe.devices),
              "notes": probe.notes}
    if not probe.devices:
        return report
    report |= {"device": probe.devices[0].name, "optix": probe.optix}

    folder = Path(tempfile.mkdtemp(prefix="sunroom-prewarm-"))
    try:
        json_path = fixturegen.make_package(folder)
        for key, label in (("first", "cold"), ("second", "warm")):
            result, phases, seconds = render_once(json_path, probe, config)
            if result["type"] != "done" or result["device"] != "gpu":
                raise RuntimeError(f"the {label} render did not finish on the GPU: {json.dumps(result)}")
            report[key + "Run_s"] = seconds
            report[key + "RunCold"] = "preparing-gpu" in phases
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    th03 = config.thresholds["TH-03"]
    th03_s = th03["value"] * {"s": 1, "min": 60}[th03["unit"]]
    report |= {"coldBefore": report.pop("firstRunCold"), "warmAfter": not report.pop("secondRunCold"),
               "th03_s": th03_s, "withinTh03": report["firstRun_s"] <= th03_s}
    return report


def main() -> int:
    try:
        report = prewarm()
        failure = None if report["gpu"] is False or report["warmAfter"] else "the second render still had to compile kernels"
    except Exception as error:  # the installer reads one JSON line whatever happens
        report, failure = {}, f"{type(error).__name__}: {error}"
    if failure:
        report["error"] = failure
    print(json.dumps(report), flush=True)
    return 1 if failure else 0


if __name__ == "__main__":
    sys.exit(main())
