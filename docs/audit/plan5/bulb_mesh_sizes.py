# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""How large the meshes are that a bulb-kind light sits on, against the light's radius (Phase 2 Plan 5 Task 3, AC-11-4): the
measurement `lamps.bulbMeshRadiusFactor` is picked from, kept so the figures can be made again.

    render-core/.venv/bin/python docs/audit/plan5/bulb_mesh_sizes.py [--prev DIR] [--calib DIR] > bulb-sizes.txt

Runs `lamps.plan_lamps` with the config's tunables on every package of `--prev` (a comparison run folder: `<case>/gpu/
scene.sh3d_render.json`) and of the four lamp homes of `--calib` (the calibration run folder). For every source that sits
on a mesh (`SourcePlan.sits_on`) it prints each such primitive's ratio, `lamps._bounding_radius` of its triangles over the
light's `radius_m`, and whether the plan makes it the bulb (`bulb_mesh`); for contrast it prints the same ratio of the other
primitives of the bodies of the sources that have a bulb mesh (a shade, a base: what must not glow). The lines that begin
`bulb-mesh` are the ones to compare between two runs (`diff` of `grep '^bulb-mesh'`): a mesh glows as the bulb in one and not
in the other. The end of the output has the largest ratio, the next ones and the factor the rule picks:

    factor = the larger of 2.0 and 1.5 x the largest bulb-mesh ratio, rounded up to a multiple of 0.5.

Read only: nothing under `--prev` or `--calib` is written. A home's lamp survey is the owner's: print it to a scratch file, and
let only the single largest ratio of a private home out of it (docs/decisions.md, Plan 4's privacy rule). Needs NumPy and
`sunroom_render`, both in `render-core/.venv`.
"""
import argparse
import math
import sys
from pathlib import Path

import numpy as np

from sunroom_render import lamps
from sunroom_render.config import load_config
from sunroom_render.contract import load_package

PREV = Path("/mnt/c/Users/Suhayb/AppData/Local/Sunroom/compare/20261125-024031")
PREV_CALIB = Path("/mnt/c/Users/Suhayb/AppData/Local/Sunroom/compare/20261125-023213-calibration")
CALIB_LAMP_HOMES = ("calib-lamp-bare", "calib-lamp-glass", "calib-lamp-glass-opaque", "calib-lamp-shade")
PACKAGE = Path("gpu") / "scene.sh3d_render.json"
FACTOR_FLOOR = 2.0  # the rule's smallest factor
FACTOR_MARGIN = 1.5  # ... and its margin over the largest bulb-mesh ratio
FACTOR_STEP = 0.5  # ... in steps of this
NEXT_RATIOS = 6  # how many of the largest ratios the summary lists


def packages(prev: Path, calib: Path) -> list[tuple[str, Path]]:
    """(name, package JSON) of every case folder of `prev` that has one, then of the lamp homes of `calib`."""
    found = [(folder.name, folder / PACKAGE) for folder in sorted(prev.iterdir()) if (folder / PACKAGE).is_file()]
    found += [(name, calib / name / PACKAGE) for name in CALIB_LAMP_HOMES if (calib / name / PACKAGE).is_file()]
    return found


def ratio(radius: float, radius_m: float) -> float:
    return radius / radius_m if radius_m > 0 else math.inf


def survey(name: str, path: Path, tunables: dict, out) -> tuple[list[tuple], list[float]]:
    """Prints the sources of one package that sit on a mesh and returns (bulb-mesh rows, contrast ratios): a row is (ratio,
    case, source index, object name, primitive)."""
    pkg = load_package(path)
    plans, _ = lamps.plan_lamps(pkg, tunables)
    world = lamps._World(pkg)
    lights = pkg.render["lights"].get("point", [])
    bulb_rows, contrast = [], []
    for plan in plans:
        if not plan.sits_on:
            continue
        light = lights[plan.index]
        body = world.body(light.get("objectId"))
        label = (world.objects.get(light.get("objectId"), {}).get("name") or "").replace("\n", " ")
        radius_m = float(light["radius_m"])
        size = {k: lamps._bounding_radius(body.tris[body.owner == k]) for k in range(len(body.primitives))}
        print(f"{name}: source {plan.index} {label!r} kind {plan.kind} radius_m {radius_m:.4f}, sits on "
              f"{list(plan.sits_on)}, bulb mesh {list(plan.bulb_mesh)}", file=out)
        for k, primitive in enumerate(body.primitives):
            if primitive not in plan.sits_on:
                continue
            r = ratio(size[k], radius_m)
            if primitive in plan.bulb_mesh:
                bulb_rows.append((r, name, plan.index, label, primitive))
                print(f"bulb-mesh  {name}  source {plan.index}  prim {primitive}  radius {size[k]:.4f} m  ratio {r:.3f}", file=out)
            else:
                print(f"sits-on-not-bulb  {name}  source {plan.index}  prim {primitive}  radius {size[k]:.4f} m  ratio {r:.3f}", file=out)
        if plan.bulb_mesh:
            others = [(primitive, ratio(size[k], radius_m)) for k, primitive in enumerate(body.primitives)
                      if primitive not in plan.bulb_mesh]
            contrast += [r for _, r in others]
            print("  contrast, the body's other primitives (prim:ratio): "
                  + (" ".join(f"{p}:{r:.2f}" for p, r in others) or "none"), file=out)
    return bulb_rows, contrast


def pick_factor(largest: float) -> float:
    """The larger of `FACTOR_FLOOR` and `FACTOR_MARGIN` x `largest`, rounded up to a multiple of `FACTOR_STEP`."""
    return max(FACTOR_FLOOR, math.ceil(round(FACTOR_MARGIN * largest / FACTOR_STEP, 6)) * FACTOR_STEP)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--prev", type=Path, default=PREV, help="a comparison run folder (default: %(default)s)")
    parser.add_argument("--calib", type=Path, default=PREV_CALIB, help="the calibration run folder (default: %(default)s)")
    args = parser.parse_args(argv)
    tunables = load_config().tunables
    rows, contrast, failed = [], [], 0
    for name, path in packages(args.prev, args.calib):
        print(f"== {name}: {path}", flush=True)
        try:
            bulb_rows, others = survey(name, path, tunables, sys.stdout)
        except Exception as error:  # one unreadable package must not hide the others
            failed += 1
            print(f"error {name}: {type(error).__name__}: {error}", flush=True)
            continue
        rows += bulb_rows
        contrast += others
        sys.stdout.flush()
    print("\n== summary")
    print(f"lamps.sitsOnGlows {tunables['lamps']['sitsOnGlows']}, packages that failed: {failed}")
    rows.sort(key=lambda row: -row[0])
    print(f"bulb meshes: {len(rows)}")
    if rows:
        for r, name, source, label, primitive in rows[:NEXT_RATIOS]:
            print(f"largest bulb-mesh ratio {r:.3f}: {name}, lights.point[{source}] {label!r}, primitive {primitive}")
        print(f"the rule picks bulbMeshRadiusFactor {pick_factor(rows[0][0]):.1f}")
    if contrast:
        spread = np.percentile(contrast, [0, 10, 50, 90, 100])
        print(f"contrast, the other primitives of those bodies: {len(contrast)}; ratio min {spread[0]:.2f}, 10% {spread[1]:.2f}, "
              f"median {spread[2]:.2f}, 90% {spread[3]:.2f}, max {spread[4]:.2f}; under 3.0: {sum(r < 3.0 for r in contrast)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
