# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""[TH-54] (AC-11-4, Phase 2 Plan 6): every glow the camera sees, at its planned brightness. Run on the comparison run (and
`--also` the calibration run) read only; WSL, `render-core/.venv/bin/python`.

    glow_at_plan.py RUN [--also CALIB_RUN ...] [--out glow-at-plan.json] [--crops DIR] [--cases a,b] [--reference DIR]

For every case folder that holds `gpu\\` and `gpu-noglow\\` (the lamp cases, the lamp calibration homes, Tiny Flat once a
glow-off render was made for it): the package is planned as the renderer plans it (`lamps.plan_lamps`, `lamps.plan_glows`;
a sphere bulb is `lamps.icosphere` at the light), and each glowing primitive and sphere bulb is a unit with its planned
radiance (`lamps.planned_radiance`: the colour x watts x efficacy / (pi x the glowing triangles' area; a sphere's 4 pi r^2)).
A unit's pixels are the glow mask (the `emission` layer of `gpu\\measure.npz` minus that of `gpu-noglow\\`, in luminance,
above `MASK_SHARE` of the smallest planned luminance of the case, the sky picture dilated `SKY_DILATE_PX` left out) inside
the footprint of its triangles projected through the package's camera, less any other lamp's footprint; fewer than
`MIN_VISIBLE_PX` such pixels and the unit is not seen (hidden, or out of frame). The figures, each over the unit's planned
luminance:
  coreMean    the mean over the core, those pixels eroded `CORE_ERODE_PX` (the Choices row's measure); None when the core has
              fewer than `MIN_CORE_PX` pixels (a glow a few pixels wide is all edge, and an edge pixel is part covered);
  coreMean4   the same eroded `WIDE_ERODE_PX`: the filter's slope can reach deeper than the first erosion;
  coreMedian  the median over the core (the spike's figure);
  plateau     the mean of the unit's pixels at or above `PLATEAU_SHARE` of its brightest: the full-coverage pixels, whatever
              the unit's size;
  reference   with `--reference DIR` (`DIR/<case>/VP/measure.npz`: the same case rendered with every glow drawn matte black
              and the clamp off, Plan 4's reference, whose pixels are the plan seen through the same filter), the unit's
              glow emission over the reference's over the unit's pixels, for a glow too thin for any pixel to reach its plan.
              Plan 6's one such render is `%LOCALAPPDATA%\\Sunroom\\compare\\plan6-seeds-20261127-044922\\calib-lamp-glass\\VP`,
              made with (WSL, from the repo root; C is the compare folder as /mnt/c/Users/<user>/AppData/Local/Sunroom/compare)
                render-core/.venv/bin/python docs/audit/lamps-lit/plan6-seeds/driver.py C/plan6-seeds-20261127-044922 \\
                  C/20261127-035856-calibration calib-lamp-glass --variants VP --seeds default --clamp 0
              (driver.py and worker.py are in `plan6-seeds/`; the figures are `glow_at_plan.py C/20261127-041543 --also
              C/20261127-035856-calibration --reference C/plan6-seeds-20261127-044922`). The exit code is 1 when a seen unit is
              outside the bar, a case could not be measured, no case was found, or a glow-mask pixel lies in no unit's footprint.
The mark is `coreMean` against `checks.glowPlannedMin` and `checks.glowPlannedMax`; when it misses, `coreMean4`; a unit with no
core is marked by `plateau`, and when that misses too, by `reference`. The basis of each mark is in the output. An inner glow
(seen only through another glass of its lamp) is left out of its outer glow's pixels and is not marked: `emission` holds a
camera ray's first hit only (there the pixel is the outer glow's plan alone), so it can only be read on the denoised final
image, where the camera ray crosses the outer glass first (the pixel is the outer glow plus the inner one through the
outer's `kt`) and the filter and the denoiser flatten an object a few pixels wide; its `innerPeak` is the plateau of what is
over the outer's plan, over the inner's plan times that `kt`'s luminance.

The night variance clamp caps an emitter pixel at about `render.radianceClampNight` x (1 + ln n) (the day clamp likewise,
`radianceClamp`; docs/decisions.md, 27 Nov, Plan 6 Task 2), n the samples per pixel (`batch.haltspp` of the job's
`renderer.log`): a unit planned above that reach shows below plan, so each unit is reported with both and `clampLimited` says
whether its planned luminance is over the reach. (Measured: calib-lamp-bare's bulbs, planned 7,392 to 8,414 against a reach of
9,363, read at plan; a pixel planned over the reach is what the clamp cuts.)
"""
import argparse
import json
import math
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "render-core"))
from sunroom_render import lamps  # noqa: E402
from sunroom_render.config import load_config  # noqa: E402
from sunroom_render.contract import load_package  # noqa: E402
from sunroom_render.linear_image import LinearImage  # noqa: E402
from sunroom_render.materials import material_props  # noqa: E402

REC709 = np.array([0.2126, 0.7152, 0.0722])
MASK_SHARE = 0.05  # the glow mask: the glow-on minus glow-off emission above this share of the case's smallest planned luminance
SKY_DILATE_PX = 2  # the sky picture's pixels, dilated this much, are left out
CORE_ERODE_PX = 2  # a unit's core is its pixels eroded this much (the edge's partly covered pixels leave it)
WIDE_ERODE_PX = 4  # the second, wider erosion of a unit's pixels
PLATEAU_SHARE = 0.9  # the plateau is the pixels at or above this share of the unit's brightest pixel
FOOTPRINT_DILATE_PX = 2  # a unit's projected triangles, dilated this much, are where its pixels may be (the filter's tails)
MIN_VISIBLE_PX = 20  # fewer pixels than this and the unit is not seen (the spike's rule)
MIN_CORE_PX = 10  # a core smaller than this is the unit's whole mask, marked "edge only"
NEAR_DEPTH_M = 0.01  # a triangle with a corner nearer than this to the camera plane is not projected


def Y(rgb):
    return np.asarray(rgb, dtype=np.float64)[..., :3] @ REC709


def dilate(mask, r):
    out = mask.copy()
    h, w = mask.shape
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            out[max(0, dy):h - max(0, -dy), max(0, dx):w - max(0, -dx)] |= \
                mask[max(0, -dy):h - max(0, dy), max(0, -dx):w - max(0, dx)]
    return out


def erode(mask, r):
    return ~dilate(~mask, r)


def projector(camera, image):
    """A function from world points (N, 3) to (x, y, depth) arrays through the package's pinhole camera."""
    pos, fwd, up = (np.asarray(camera[k], dtype=np.float64) for k in ("position", "forward", "up"))
    fwd = fwd / np.linalg.norm(fwd)
    right = np.cross(fwd, up)
    right /= np.linalg.norm(right)
    true_up = np.cross(right, fwd)
    w, h = image["width"], image["height"]
    f = (w / 2) / math.tan(math.radians(camera["horizontalFov_deg"]) / 2)

    def project(points):
        v = np.asarray(points, dtype=np.float64) - pos
        depth = v @ fwd
        safe = np.where(depth > NEAR_DEPTH_M, depth, np.nan)
        return w / 2 + f * (v @ right) / safe, h / 2 - f * (v @ true_up) / safe, depth

    return project


def footprint(project, tris, h, w):
    """(mask (h, w), bounding box (x0, y0, x1, y1) or None) of the triangles `tris` (T, 3, 3) projected through the camera and
    filled, dilated `FOOTPRINT_DILATE_PX`; the triangles with a corner behind the camera are left out."""
    x, y, _ = project(tris.reshape(-1, 3))
    x, y = x.reshape(-1, 3), y.reshape(-1, 3)
    ok = np.isfinite(x).all(axis=1) & np.isfinite(y).all(axis=1)
    canvas = Image.new("L", (w, h), 0)
    draw = ImageDraw.Draw(canvas)
    for tx, ty in zip(x[ok], y[ok]):
        draw.polygon([(float(a), float(b)) for a, b in zip(tx, ty)], fill=1, outline=1)
    mask = np.asarray(canvas, dtype=bool)
    if not mask.any():
        return mask, None
    ys, xs = np.nonzero(mask)
    return dilate(mask, FOOTPRINT_DILATE_PX), (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)


def log_numbers(case_gpu: Path):
    """(`batch.haltspp`, `path.clamping.variance.maxvalue`) of the job's renderer.log, None where absent."""
    text = (case_gpu / "renderer.log").read_text(encoding="utf-8", errors="replace") if (case_gpu / "renderer.log").exists() else ""
    values = {}
    for key in ("batch.haltspp", "path.clamping.variance.maxvalue"):
        found = re.findall(re.escape(key) + r" = (\S+)", text)
        values[key] = float(found[-1]) if found else None
    notes = re.findall(r"^lamps: (\d+) glowing covers, (\d+) bulbs", text, re.M)
    return values["batch.haltspp"], values["path.clamping.variance.maxvalue"], (tuple(map(int, notes[-1])) if notes else None)


def units_of(pkg, tunables):
    """The package's glowing units, as the renderer draws them: dicts with `id`, `kind` (glass, bulb-mesh or sphere), `lamp`
    (the light object's id), `inner`, `tris` (T, 3, 3), `area`, `planned` (rgb) and `kt` (glass), plus the plan's counts."""
    lights = pkg.render["lights"].get("point", [])
    efficacy = float(tunables["lightUnits"]["luminousEfficacy_lm_per_W"])
    plans, covers = lamps.plan_lamps(pkg, tunables)
    glows = lamps.plan_glows(pkg, plans, covers, tunables)
    materials = pkg.gltf.json.get("materials", [])
    units = []
    for g in glows:
        prim = pkg.gltf.primitives[g.primitive]
        tris = prim.positions[prim.indices[g.triangles]].astype(np.float64)
        area = float(0.5 * np.linalg.norm(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]), axis=1).sum())
        name = f"g{g.primitive}"
        props = material_props(name, {} if prim.material is None else materials[prim.material], {}, tunables)
        kt = props.get(f"scene.materials.{name}.kt")
        units.append({"id": name, "kind": "bulb-mesh" if g.bulb else "glass", "lamp": lights[g.sources[0]].get("objectId"),
                      "sources": list(g.sources), "inner": bool(g.inner), "tris": tris, "area": area,
                      "planned": lamps.planned_radiance(g.colour, g.power_W, area, efficacy),
                      "kt": None if kt is None else [float(c) for c in kt], "opaque": props.get(f"scene.materials.{name}.type") not in ("archglass", "glass")})
    for p in plans:
        if p.kind == lamps.BULB and not p.off and p.bulb_radius_m is not None:
            light = lights[p.index]
            positions, indices = lamps.icosphere(light["position"], p.bulb_radius_m, tunables["lamps"]["bulbSubdivisions"])
            area = 4 * math.pi * p.bulb_radius_m ** 2
            units.append({"id": f"b{p.index}", "kind": "sphere", "lamp": light.get("objectId"), "sources": [p.index],
                          "inner": False, "tris": positions[indices].astype(np.float64), "area": area,
                          "planned": lamps.planned_radiance(light["color"], light["power_W"], area, efficacy), "kt": None,
                          "opaque": False})
    covers_n = len({tuple(u["sources"]) for u in units if u["kind"] == "glass"})
    bulbs_n = len({s for u in units if u["kind"] != "glass" for s in u["sources"]})
    return units, (covers_n, bulbs_n)


def measure_case(folder: Path, tunables: dict, crops: Path | None, reference: Path | None = None) -> dict:
    gpu, off = folder / "gpu", folder / "gpu-noglow"
    pkg = load_package(gpu / "scene.sh3d_render.json")
    camera, image = pkg.render["camera"], pkg.render["image"]
    h, w = image["height"], image["width"]
    bar_min, bar_max = float(tunables["checks"]["glowPlannedMin"]), float(tunables["checks"]["glowPlannedMax"])
    units, plan_counts = units_of(pkg, tunables)
    n, clamp, drawn = log_numbers(gpu)
    reach = clamp * (1 + math.log(n)) if clamp and n else None
    out = {"folder": str(folder), "sunEnabled": bool(pkg.render["environment"]["sun"]["enabled"]), "samplesPerPixel": n,
           "clamp": clamp, "clampReach": reach, "planned": {"covers": plan_counts[0], "bulbs": plan_counts[1]},
           "drawnInLog": None if drawn is None else {"covers": drawn[0], "bulbs": drawn[1]}, "units": [], "notes": []}
    if drawn is not None and tuple(drawn) != tuple(plan_counts):
        out["notes"].append(f"the log draws {drawn} glowing covers and bulbs, the planning here {plan_counts} (a mesh light?)")
    if not units:
        out["notes"].append("no glowing unit in this package")
        return out
    with np.load(gpu / "measure.npz") as m:
        e_on = Y(m["emission"])
    with np.load(off / "measure.npz") as m:
        e_off = Y(m["emission"])
    e_ref = None
    if reference is not None and (reference / folder.name / "VP" / "measure.npz").exists():
        with np.load(reference / folder.name / "VP" / "measure.npz") as m:
            e_ref = Y(m["emission"]) - e_off
    final_on, final_off = LinearImage.load(gpu / "final.npz"), LinearImage.load(off / "final.npz")
    sky = final_on.sky_mask
    sky = np.zeros((h, w), bool) if sky is None else dilate(np.asarray(sky) >= 0.5, SKY_DILATE_PX)
    smallest = min(float(Y(u["planned"])) for u in units)
    mask = ((e_on - e_off) > MASK_SHARE * smallest) & ~sky
    out["glowMaskPixels"] = int(mask.sum())
    seen_through = Y(final_on.radiance) - Y(final_off.radiance)  # the denoised image: where an inner glow can be seen
    project = projector(camera, image)
    for u in units:
        u["footprint"], u["bbox"] = footprint(project, u["tris"], h, w)
    bar = lambda x: x is not None and bar_min <= x <= bar_max  # noqa: E731
    for u in units:
        planned_y = float(Y(u["planned"]))
        row = {"unit": u["id"], "kind": u["kind"], "lamp": u["lamp"], "inner": u["inner"], "opaque": u["opaque"],
               "areaM2": u["area"], "plannedY": planned_y, "plannedRGB": [float(c) for c in u["planned"]], "reach": reach,
               "clampLimited": bool(reach is not None and planned_y > reach), "bbox": u["bbox"]}
        out["units"].append(row)
        if u["bbox"] is None:
            row["status"] = "not in view (no triangle in front of the camera lands in the frame)"
            continue
        mine = mask & u["footprint"]
        for v in units:
            if v is u or v["footprint"] is None:
                continue
            nested = v["lamp"] == u["lamp"] and v["sources"] == u["sources"]  # the other glass of this source
            if not nested or (v["inner"] and not u["inner"]):  # an outer glow leaves its inner glows' footprints out too
                mine = mine & ~v["footprint"]
        row["pixels"] = int(mine.sum())
        if mine.sum() < MIN_VISIBLE_PX:
            row["status"] = f"not seen ({int(mine.sum())} glow pixels in its footprint, fewer than {MIN_VISIBLE_PX})"
            continue
        row["status"] = "seen"
        if u["inner"]:
            outer = [v for v in units if v["lamp"] == u["lamp"] and not v["inner"] and v["sources"] == u["sources"]]
            outer = max(outer, key=lambda v: v["area"], default=None)
            if outer is None or outer["kt"] is None:
                row.update(status="seen", innerPeak=None, pass_=None, measuredOn=None,
                           basis="inner glow, no outer glass to weigh it by: not marked")
                row["pass"] = row.pop("pass_")
                continue
            kt_y, outer_y = float(Y(outer["kt"])), float(Y(outer["planned"]))
            over = (seen_through - outer_y)[u["footprint"] & mask] / (kt_y * planned_y)
            row.update(outer=outer["id"], outerPlannedY=outer_y, outerKtY=kt_y, regionPixels=int(over.size),
                       innerPeak=float(over[over >= PLATEAU_SHARE * over.max()].mean()), measuredOn="final radiance (denoised)",
                       basis="inner glow: not marked (see the module note)")
            row["pass"] = None
            continue
        values = e_on[mine]
        top = values[values >= PLATEAU_SHARE * values.max()]
        core2, core4 = erode(mine, CORE_ERODE_PX), erode(mine, WIDE_ERODE_PX)
        row.update(measuredOn="emission", plateau=float(top.mean() / planned_y), plateauPixels=int(top.size),
                   corePixels=int(core2.sum()), coreMean=None, coreMean4=None, coreMedian=None, coreCV=None, reference=None)
        row["edgeOnly"] = bool(core2.sum() < MIN_CORE_PX)
        if not row["edgeOnly"]:
            cv = e_on[core2]
            row.update(coreMean=float(cv.mean() / planned_y), coreMedian=float(np.median(cv) / planned_y),
                       coreCV=float(cv.std() / cv.mean()) if cv.mean() > 0 else None)
            if core4.sum() >= MIN_CORE_PX:
                row["coreMean4"] = float(e_on[core4].mean() / planned_y)
        if e_ref is not None:
            row["reference"] = float((e_on - e_off)[mine].sum() / e_ref[mine].sum())
        if bar(row["coreMean"]):
            row["ratio"], row["pass"], row["basis"] = row["coreMean"], True, "core mean"
        elif not row["edgeOnly"] and bar(row["coreMean4"]):
            row["ratio"], row["pass"], row["basis"] = row["coreMean4"], True, "soft edge: the core mean misses, the core eroded 4 px passes"
        elif row["edgeOnly"] and bar(row["plateau"]):
            row["ratio"], row["pass"], row["basis"] = row["plateau"], True, "plateau (no core: all edge pixels)"
        elif row["edgeOnly"] and bar(row["reference"]):
            row["ratio"], row["pass"], row["basis"] = row["reference"], True, "matte-black reference (no core, no plateau at plan: too thin)"
        else:
            row["ratio"] = row["coreMean"] if row["coreMean"] is not None else row["plateau"]
            row["pass"], row["basis"] = False, "core mean" if row["coreMean"] is not None else "plateau (no core)"
            if row["edgeOnly"] and e_ref is None:  # the one unit that could still be passed by a reference
                out["notes"].append(f"{u['id']}: no pixel reaches its plan and there is no matte-black reference for it "
                                    f"({'--reference gave no ' + folder.name + '/VP/measure.npz' if reference else 'no --reference given'})")
        if crops is not None and not row["pass"]:
            row["crop"] = save_crop(folder, u, mine, core2 if not row["edgeOnly"] else mine, crops)
    covered = np.zeros((h, w), bool)
    for u in units:
        if u["footprint"] is not None:
            covered |= u["footprint"]
    out["maskPixelsInNoFootprint"] = int((mask & ~covered).sum())  # a glow this audit does not account for, if not 0
    lamps_seen = {}
    for row in out["units"]:
        if row.get("status", "").startswith("seen"):
            lamps_seen.setdefault(row["lamp"], []).append(row)
    out["lamps"] = [{"lamp": key, "glows": [r["unit"] for r in rows], "marked": [r["unit"] for r in rows if r.get("pass") is not None],
                     "pass": all(r.get("pass") is not False for r in rows)} for key, rows in lamps_seen.items()]
    return out


def save_crop(folder: Path, unit: dict, mine, core, crops: Path) -> str:
    """glow off | glow on (final.png of each) | the unit's pixels (white) and core (red), 4x, round the unit's box."""
    x0, y0, x1, y1 = unit["bbox"]
    pad = max(24, int(0.5 * max(x1 - x0, y1 - y0)))
    with Image.open(folder / "gpu-noglow" / "final.png") as a, Image.open(folder / "gpu" / "final.png") as b:
        a, b = np.asarray(a.convert("RGB")), np.asarray(b.convert("RGB"))
    h, w = a.shape[:2]
    x0, y0, x1, y1 = max(0, x0 - pad), max(0, y0 - pad), min(w, x1 + pad), min(h, y1 + pad)
    third = np.zeros((y1 - y0, x1 - x0, 3), np.uint8)
    third[mine[y0:y1, x0:x1]] = (255, 255, 255)
    third[core[y0:y1, x0:x1]] = (255, 0, 0)
    tiles = [t[y0:y1, x0:x1] for t in (a, b)] + [third]
    zoom = max(1, 256 // max(1, max(x1 - x0, y1 - y0)))
    gap = np.full(((y1 - y0) * zoom, 4, 3), 128, np.uint8)
    strip = np.concatenate([part for t in tiles for part in (t.repeat(zoom, 0).repeat(zoom, 1), gap)][:-1], axis=1)
    crops.mkdir(parents=True, exist_ok=True)
    path = crops / f"{folder.parent.name}-{folder.name}-{unit['id']}.png"
    Image.fromarray(strip).save(path)
    return str(path)


def lamp_cases(run: Path):
    return sorted(p for p in run.iterdir() if (p / "gpu" / "measure.npz").exists() and (p / "gpu-noglow" / "measure.npz").exists())


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("run", type=Path)
    parser.add_argument("--also", type=Path, action="append", default=[], help="another run folder (the calibration run)")
    parser.add_argument("--out", type=Path, default=Path("glow-at-plan.json"))
    parser.add_argument("--crops", type=Path, help="folder for the crops of a unit outside the bar")
    parser.add_argument("--cases", help="only these case folder names")
    parser.add_argument("--reference", type=Path, help="DIR/<case>/VP/measure.npz: the matte-black reference renders")
    args = parser.parse_args()
    tunables = load_config().tunables
    only = set(args.cases.split(",")) if args.cases else None
    result = {"bar": {"min": tunables["checks"]["glowPlannedMin"], "max": tunables["checks"]["glowPlannedMax"]},
              "runs": [str(args.run), *map(str, args.also)], "cases": {}}
    problems = []  # each one makes the exit code 1: an audit that cannot pass silently
    for run in [args.run, *args.also]:
        if not run.is_dir():
            problems.append(f"{run} is not a folder")
            continue
        for folder in lamp_cases(run):
            if only and folder.name not in only:
                continue
            key = folder.name if run == args.run else f"{run.name}/{folder.name}"
            try:
                result["cases"][key] = measure_case(folder, tunables, args.crops, args.reference)
            except Exception as error:  # one case does not stop the others, and is a problem
                result["cases"][key] = {"folder": str(folder), "error": f"{type(error).__name__}: {error}"}
                problems.append(f"{key}: {type(error).__name__}: {error}")
            print(f"measured {key}", file=sys.stderr, flush=True)
    if not result["cases"]:
        problems.append("no case measured: no folder with gpu\\measure.npz and gpu-noglow\\measure.npz"
                        + (f" among {sorted(only)}" if only else "") + f" in {', '.join(result['runs'])}")
    if only and not only <= {key.split("/")[-1] for key in result["cases"]}:
        problems.append(f"requested cases not found: {sorted(only - {key.split('/')[-1] for key in result['cases']})}")
    args.out.write_text(json.dumps(result, indent=1, default=float))
    fails = 0
    fmt = lambda x: "-" if x is None else f"{x:.3f}"  # noqa: E731
    for key, case in result["cases"].items():
        print(f"\n{key}: n={case.get('samplesPerPixel')} clamp={case.get('clamp')} reach="
              f"{case.get('clampReach') and round(case['clampReach'])} glow-mask pixels {case.get('glowMaskPixels')}, {case.get('maskPixelsInNoFootprint')} in no unit's footprint"
              + (f" ERROR {case['error']}" if "error" in case else ""))
        if case.get("maskPixelsInNoFootprint"):
            problems.append(f"{key}: {case['maskPixelsInNoFootprint']} glow-mask pixels in no unit's footprint (a glow this audit does not account for)")
        for note in case.get("notes", []):
            print(f"  note: {note}")
        rows = {u["unit"]: u for u in case.get("units", [])}
        for lamp in case.get("lamps", []):
            print(f"  lamp {lamp['lamp']}: {'ok' if lamp['pass'] else 'FAIL'}")
            for name in lamp["glows"]:
                u = rows[name]
                head = (f"    {name:>6} {u['kind']:<9}{' inner' if u['inner'] else '      '} plan {u['plannedY']:9.1f} reach "
                        f"{u['reach'] and round(u['reach'])}{' CLAMP-LIMITED' if u['clampLimited'] else ''}")
                if u["inner"]:
                    print(f"{head} innerPeak {fmt(u.get('innerPeak'))} [{u.get('basis')}]")
                else:
                    fails += 0 if u.get("pass") else 1
                    print(f"{head} {'ok  ' if u.get('pass') else 'FAIL'} ratio {fmt(u.get('ratio'))} [{u.get('basis')}] core {fmt(u.get('coreMean'))} core4 "
                          f"{fmt(u.get('coreMean4'))} median {fmt(u.get('coreMedian'))} plateau {fmt(u.get('plateau'))} ref {fmt(u.get('reference'))}"
                          f" ({u.get('corePixels')} core px)")
        unseen = [u for u in case.get("units", []) if not u.get("status", "").startswith("seen")]
        hidden = sum(1 for u in unseen if u["status"].startswith("not seen"))
        print(f"  {len(unseen)} of {len(case.get('units', []))} glowing units not seen: {hidden} hidden or too small, "
              f"{len(unseen) - hidden} out of frame")
    if args.reference is not None:
        found = [key for key in result["cases"] if (args.reference / key.split("/")[-1] / "VP" / "measure.npz").exists()]
        print(f"\n--reference {args.reference}: a VP render for {found or 'no case'}; the other cases need none unless a "
              f"note above says a unit did")
    print(f"\n{fails} seen unit(s) outside [{result['bar']['min']}, {result['bar']['max']}]")
    for problem in problems:
        print(f"PROBLEM: {problem}", file=sys.stderr)
    if problems:
        print(f"{len(problems)} problem(s): the audit did not pass", file=sys.stderr)
    return 1 if fails or problems else 0


if __name__ == "__main__":
    sys.exit(main())
