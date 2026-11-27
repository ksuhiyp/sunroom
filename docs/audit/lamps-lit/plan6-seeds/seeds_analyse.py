# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Plan 6 Task 11A, [TH-50] over several seeds (adapted from docs/audit/lamps-lit/stop-glass/seeds.py): for a home's patches,
glow on over glow off (V1/V0, each pair of one seed) at the calibration run's own render (the default seed) and at the seeds
rendered into FOLDER; the mean and spread, against `checks.lampLightChangeMax`.

    seeds_analyse.py FOLDER SOURCE_RUN CASE [--reference-mean PATCH=MEAN ...]  >  seeds.json
    (Plan 6: seeds_analyse.py C/plan6-seeds-20261127-044922 C/20261127-035856-calibration calib-lamp-bare
     --reference-mean ceiling=1.067 --reference-mean wall=0.999, after the driver.py command for the 5-seed rule)
A patch's luminance is the Rec. 709 luminance of its box's mean linear radiance (`compare.measure_patches`).
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO / "render-core"))
from sunroom_render.config import load_config  # noqa: E402
from sunroom_render.linear_image import LinearImage  # noqa: E402

REC709 = np.array([0.2126, 0.7152, 0.0722])
parser = argparse.ArgumentParser()
parser.add_argument("folder", type=Path)
parser.add_argument("source_run", type=Path)
parser.add_argument("case")
parser.add_argument("--reference-mean", action="append", default=[], help="PATCH=MEAN: renderer 0.6.0's own mean ratio")
args = parser.parse_args()
bar = float(load_config().tunables["checks"]["lampLightChangeMax"])
reference = {k: float(v) for k, v in (item.split("=") for item in args.reference_mean)}
case = args.folder / args.case
patches = json.loads((args.source_run / args.case / "gpu" / "patches.json").read_text())["patches"]
pairs = {"default": (args.source_run / args.case / "gpu", args.source_run / args.case / "gpu-noglow")}
for folder in sorted(case.glob("V1-s*")):
    seed = folder.name.split("-s")[1]
    if (case / f"V0-s{seed}" / "final.npz").exists() and (folder / "final.npz").exists():
        pairs[f"seed {seed}"] = (folder, case / f"V0-s{seed}")
out = {"bar": bar, "case": args.case, "seeds": list(pairs), "patches": {}, "samples": {}}
for label, (on, off) in pairs.items():
    images = {k: LinearImage.load(f / "final.npz").radiance.astype(np.float64) for k, f in (("on", on), ("off", off))}
    for p in patches:
        x, y, w, h = p["box"]
        ys = {k: float(images[k][y:y + h, x:x + w].reshape(-1, 3).mean(axis=0) @ REC709) for k in images}
        out["patches"].setdefault(p["name"], {"ratios": [], "on": [], "off": []})
        row = out["patches"][p["name"]]
        row["ratios"].append(ys["on"] / ys["off"] if ys["off"] > 0 else None)
        row["on"].append(ys["on"])
        row["off"].append(ys["off"])
for name, row in out["patches"].items():
    r = np.array([v for v in row["ratios"] if v is not None])
    row.update(mean=float(r.mean()), sd=float(r.std(ddof=1)) if len(r) > 1 else 0.0, n=len(r),
               meanWithinBar=bool(abs(r.mean() - 1) <= bar), reference060=reference.get(name))
    if name in reference:
        row["noFurtherFrom1Than060"] = bool(abs(r.mean() - 1) <= abs(reference[name] - 1))
    row["verdict"] = ("pass: the mean is within the bar" if row["meanWithinBar"] else
                      "pass: no further from 1 than 0.6.0's mean" if row.get("noFurtherFrom1Than060") else "stop")
print(json.dumps(out, indent=1))
