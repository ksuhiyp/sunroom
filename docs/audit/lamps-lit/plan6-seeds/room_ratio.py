# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Plan 6 Task 11A, [TH-50] whole frame: each lamp case's and Tiny Flat's `room` light, glow on over glow off
(`compare.against_previous(<case>/gpu, <case>/gpu-noglow)["room"]`: the ratio of mean luma of final.npz over the pixels where
neither measure.npz's emission is above 0), against `checks.lampLightChangeMax`.

    room_ratio.py RUN [CASE ...]  >  room-ratio.json
"""
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO / "plugin" / "tools"))
sys.path.insert(0, str(REPO / "render-core"))
import compare  # noqa: E402
from sunroom_render.config import load_config  # noqa: E402

run = Path(sys.argv[1])
bar = float(load_config().tunables["checks"]["lampLightChangeMax"])
cases = sys.argv[2:] or sorted(p.name for p in run.iterdir() if (p / "gpu-noglow" / "final.npz").exists())
out = {"bar": bar, "run": str(run), "cases": {}}
for case in cases:
    figures = compare.against_previous(run / case / "gpu", run / case / "gpu-noglow")
    room = figures["room"]
    out["cases"][case] = {**figures, "withinBar": room is not None and abs(room - 1) <= bar}
print(json.dumps(out, indent=1))
