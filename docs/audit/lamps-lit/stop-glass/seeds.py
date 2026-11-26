# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""TH-50 patches over several sampler seeds: per seed V1/V0 and V2/V0 (the same seed), their mean and spread."""
import json
import sys
from pathlib import Path

import numpy as np
from sunroom_render.linear_image import LinearImage

R = np.array([0.2126, 0.7152, 0.0722])
run = Path(sys.argv[1])
for case in sys.argv[2].split(","):
    c = run / case
    patches = json.loads((c / "patches.json").read_text())["patches"]
    seeds = [("", "default")] + [(f"-s{s}", f"seed {s}") for s in (2, 3, 4, 5)]
    rows = {}
    for tag, label in seeds:
        imgs = {}
        for v in ("V0", "V1", "V2"):
            f = c / (v + tag) / "final.npz"
            if f.exists():
                imgs[v] = LinearImage.load(f).radiance @ R
        if "V0" not in imgs:
            continue
        for p in patches:
            x, y, w, h = p["box"]
            base = imgs["V0"][y:y + h, x:x + w].mean()
            for v in ("V1", "V2"):
                if v in imgs:
                    rows.setdefault((p["name"], v), []).append(float(imgs[v][y:y + h, x:x + w].mean() / base))
    for (patch, v), values in sorted(rows.items()):
        a = np.array(values)
        print(f"{case} {patch} {v}/V0 per seed {[round(x, 3) for x in values]} mean {a.mean():.3f} sd {a.std(ddof=1) if len(a) > 1 else 0:.3f}")
