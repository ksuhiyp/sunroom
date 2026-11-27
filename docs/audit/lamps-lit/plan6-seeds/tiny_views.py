# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Plan 6 Task 11A: Tiny Flat's three bulb meshes are behind the comparison case's camera, so none is in view. This makes, beside
the seeds folder, a source folder `tiny-views/<name>/gpu/` holding Tiny Flat's package from RUN with a camera aimed at them (and,
for `tiny-bulbs-night`, the sun flag off, as the night cases are made), for driver.py (`--variants V0,V1`).

    tiny_views.py RUN SEEDS_FOLDER
"""
import json
import math
import shutil
import sys
from pathlib import Path

import numpy as np

run, folder = Path(sys.argv[1]), Path(sys.argv[2])
src = run / "tiny-flat-35m2" / "gpu"
render = json.loads((src / "scene.sh3d_render.json").read_text(encoding="utf-8"))
target = np.array([3.71, -4.166, 1.93])  # the middle bulb mesh
position = np.array([2.84, -2.55, 1.5])  # the comparison case's own position, turned round
forward = (target - position) / np.linalg.norm(target - position)
right = np.cross(forward, [0.0, 0.0, 1.0])
right /= np.linalg.norm(right)
up = np.cross(right, forward)
for name, night in (("tiny-bulbs-day", False), ("tiny-bulbs-night", True)):
    package = json.loads(json.dumps(render))
    package["camera"] = {**package["camera"], "position": position.tolist(), "forward": forward.tolist(), "up": up.tolist(),
                         "horizontalFov_deg": 80.0}
    if night:
        package["environment"]["sun"]["enabled"] = False
        direction = np.array(package["environment"]["sun"]["direction"])
        package["environment"]["sun"]["direction"] = [float(direction[0]), float(direction[1]), -abs(float(direction[2]))]
    out = folder / "tiny-views" / name / "gpu"
    out.mkdir(parents=True, exist_ok=True)
    (out / "scene.sh3d_render.json").write_text(json.dumps(package, indent=1), encoding="utf-8")
    shutil.copyfile(src / render["gltf"]["uri"], out / render["gltf"]["uri"])
    print(out)
