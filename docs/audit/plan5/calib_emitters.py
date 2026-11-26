# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The bright-point bar for the four calibration lamp homes (Phase 2 Plan 5 Task 6, spec §4, UC-41, AC-11-4): a calibration run's
GPU jobs against the earlier run's, with the definition of the summary's `emitters` (`compare.against_previous`).

    render-core/.venv/bin/python docs/audit/plan5/calib_emitters.py [--run DIR] [--previous DIR] [--bar 0.90]

For each lamp home it calls `compare.against_previous(<run>/<home>/gpu, <previous>/<home>/gpu)`: `meanLuminance` is the mean
luma of the new job's `final.npz` over the old one's, `emitters` the same ratio over the pixels where the new job's own
`measure.npz` emission luma is above 0 (the lamp's glow and bulb the camera sees). One line per home and a JSON object on stdout.
A ratio of None is not a pass: the line says why (no `measure.npz`, no emitter pixel, a different image size, or an old job with no
light there). Exit 1 when an `emitters` ratio is below `--bar` or is None. Read only: nothing under either folder is written.
Needs NumPy and `sunroom_render`, both in `render-core/.venv`.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "plugin" / "tools"))
import compare  # noqa: E402

RUN = Path("/mnt/c/Users/Suhayb/AppData/Local/Sunroom/compare/20261126-004750-calibration")
PREVIOUS = Path("/mnt/c/Users/Suhayb/AppData/Local/Sunroom/compare/20261125-023213-calibration")
HOMES = ("calib-lamp-bare", "calib-lamp-glass", "calib-lamp-glass-opaque", "calib-lamp-shade")
BAR = 0.90  # the emitter pixels' mean at least this share of the previous run's (spec §4)


def why_none(gpu: Path, previous: Path) -> str:
    """Why `compare.against_previous` gave None for `emitters` between two job folders."""
    if not (gpu / compare.MEASURE).is_file():
        return f"no {compare.MEASURE} in {gpu}"
    with np.load(gpu / compare.MEASURE, allow_pickle=False) as layers:
        seen = compare.luminance(layers["emission"]) > 0
    if not seen.any():
        return "no pixel with emission in the new job's measure.npz (no lamp glow or bulb in view)"
    now = compare.LinearImage.load(gpu / "final.npz").radiance
    before = compare.LinearImage.load(previous / "final.npz").radiance
    if now.shape != before.shape:
        return f"image sizes differ ({now.shape} against {before.shape})"
    return "the previous job has no light on those pixels (a division by 0)"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--run", type=Path, default=RUN, help="the calibration run folder (default: %(default)s)")
    parser.add_argument("--previous", type=Path, default=PREVIOUS, help="the earlier calibration run folder (default: %(default)s)")
    parser.add_argument("--bar", type=float, default=BAR, help="the least `emitters` ratio (default: %(default)s)")
    parser.add_argument("homes", nargs="*", default=list(HOMES), help="the homes (default: the four lamp homes)")
    args = parser.parse_args(argv)
    figures, problems = {}, 0
    for home in args.homes:
        gpu, previous = args.run / home / "gpu", args.previous / home / "gpu"
        figures[home] = compare.against_previous(gpu, previous)
        emitters = figures[home]["emitters"]
        if emitters is None:
            problems += 1
            print(f"{home}: emitters None, {why_none(gpu, previous)}", file=sys.stderr)
        elif emitters < args.bar:
            problems += 1
            print(f"{home}: emitters {emitters:.4f} is under the bar {args.bar}", file=sys.stderr)
        else:
            print(f"{home}: emitters {emitters:.4f}, mean luminance {figures[home]['meanLuminance']:.4f}", file=sys.stderr)
    print(json.dumps({"run": str(args.run), "previous": str(args.previous), "bar": args.bar, "homes": figures}, indent=2))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
