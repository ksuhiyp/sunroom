# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The sky arms (CW6, BL-165; Phase 2 Plan 9 spec §4.1 "The two-arm measurement", §4.2 the decision): does the light of the
sky move the shade's colour against the sunlit floor enough to be seen? A measuring tool, not product code.

    sky_arms.py run --cases-root DIR --cases ID,... --out FOLDER --turbidity T [--seeds 1,7,11,17] [--preset standard]
    sky_arms.py place FOLDER --boxes cw6_boxes.json
    sky_arms.py report FOLDER --boxes cw6_boxes.json [--daylight REPORT]

`run` renders each case three ways, each once per LuxCore seed, on the installed Windows renderer's GPU, with `--measure
--light-groups --seed N` (`light_groups.render_case`), into `FOLDER/<case>/<arm>/seed-<N>/` (a folder on a Windows drive,
under `%LOCALAPPDATA%\\Sunroom\\compare\\`, never `jobs\\`):
- `base`: the case's package as it is;
- `T`: a copy of it whose `environment.sun.turbidity` is `--turbidity` (the cited clear sky's; only the sun changes, the
  picture light's k(e) stays);
- `S`: the package as it is, rendered with `--sky-light physical` (renderer 0.10.4: LuxCore's sun and sky2 light the room
  behind the sky marker, the painted view kept; only the light changes).
A case whose sky is already physical (`environment.sky.mode` not `texture`: Modern Flat) gets no `S`, and a case whose own
turbidity is `--turbidity` gets no `T`; `FOLDER/<case>/arms.json` says which arms ran and why one did not. The package is
`DIR/<case>/gpu/*.sh3d_render.json` (a comparison run's case) or `DIR/<case>/*.sh3d_render.json` (a comparison export), with
the `.glb` it names beside it: a slimmed run folder has none, and its case fails with that said. The jobs denoise as the
package says (the plugin's image: CW6 is about what the eye sees); every seed keeps `final.png`, `final.npz` and a
compressed `measure.npz`.

`place` writes into the boxes file a `shade` and a `sun` box (`place_boxes`, `placedBy` "rule", `seen` null) for every case
of `FOLDER` that has none, from its `base` seeds' `measure.npz` averaged and its first seed's sky mask; a case already in the
file (the bank's `example7-dof`) is kept.

`report` writes `FOLDER/report.json`: per case and arm `figure` (D3: CW6's relative colour, `relative_colour`, its ΔE00 against
the baseline less the baseline's seed noise, `figure`), `shares` (each light group's share of the irradiance on the shade box
and on the sun box, `light_groups.report` with the shade box as `under` and the sun box as `open`, over the mean of the seeds),
`bounceShareShade` (INDIRECT_DIFFUSE over DIRECT_DIFFUSE + INDIRECT_DIFFUSE on the shade box) and, on `base`, `sunPatch`
(`subject_check`'s `sun-patch` share of the sun box). `decision` reads spec §4.2 mechanically on the CW6 cases (`decision`; Modern Flat is reported as the IQ6
case, `iq6`, and not read); with `--daylight` (`render-core/tools/daylight_check.py`'s report) a sky2 band miss there makes it
`stop`, whatever the arms say, and a CW6 case that cannot be read makes it `incomplete` (`incomplete` lists why). `unseen`
lists the cases whose boxes no one has looked at (`seen` null); it does not change the decision.
"""
import argparse
import itertools
import json
import shutil
import sys
from pathlib import Path

import numpy as np
from PIL import Image

import compare
import light_groups
import subject_check
from sunroom_render import colorimetry

REPO = Path(__file__).resolve().parents[2]
ARMS = ("base", "T", "S")
ARM_FLAGS = {"base": [], "T": [], "S": ["--sky-light", "physical"]}
SEEDS = (1, 7, 11, 17)
# The visibility floor, ΔE00 3 after the seed noise (spec §4.2): the settings review's threshold, `delta_e.visible_share`'s
# default (config/settings-ledger.json; docs/decisions.md, 7 Dec 2026).
FLOOR_DE00 = 3.0
GREY_Y = 0.18  # the relative colour is rescaled to this luminance, so only its chromaticity is compared (D3)
REC709 = subject_check.REC709  # Rec. 709 luminance weights: Y of linear Rec. 709 RGB
decode = compare.lin  # the sRGB decode of 8-bit values
BOX_SIZE = 48  # px, each placed box's side
BOX_STRIDE = 4  # px between the positions `place_boxes` tries
SUN_SHARE_MIN = 0.5  # a sun box gets at least this share of its light from the sun group, and at least this direct share
SHADE_SHARE_MAX = 0.05  # a shade box gets at most this direct share (DIRECT_DIFFUSE over DIRECT + INDIRECT_DIFFUSE)
ALBEDO_MATCH = 0.02  # the shade box's mean albedo is within this of the sun box's, per channel (the same floor)
CW6_CASES = ("example7-dof", "example7-low-sun", "example7")  # the cases the decision reads (spec §4.1, D4)
IQ6_CASES = ("modern-flat",)  # reported beside them (sky2 already; spec §4.1 "the IQ6 case"), not read by the decision
BANK = Path(__file__).resolve().parent / "eye_questions.json"  # `subjectCheck`: the sun-patch measure's values


def log(message: str) -> None:
    print(f"sky_arms: {message}", file=sys.stderr, flush=True)


# ---- the packages ----

def find_package(root: Path, case: str) -> Path:
    """The case's `*.sh3d_render.json`: in `root/<case>/gpu/` (a comparison run) or else `root/<case>/` (an export).
    ValueError when there is none, more than one, or its `.glb` is missing (a slimmed run folder)."""
    for folder in (Path(root) / case / "gpu", Path(root) / case):
        found = sorted(folder.glob("*.sh3d_render.json"))
        if len(found) > 1:
            raise ValueError(f"{case}: more than one package in {folder}: {', '.join(p.name for p in found)}")
        if found:
            uri = json.loads(found[0].read_text(encoding="utf-8"))["gltf"]["uri"]
            if not (folder / uri).is_file():
                raise ValueError(f"{case}: {found[0]} names {uri}, which is not beside it (a slimmed run folder?): "
                                 "use a case root whose packages keep their .glb")
            return found[0]
    raise ValueError(f"{case}: no *.sh3d_render.json in {Path(root) / case / 'gpu'} or {Path(root) / case}")


def arm_package(source: Path, out: Path, arm: str, turbidity: float | None) -> Path:
    """Copies the package `source` (the JSON and the `.glb` it names, nothing else of its folder) into the folder `out` and
    returns the copy's JSON. For arm `T` the copy's `environment.sun.turbidity` is `turbidity`; `base` and `S` are copied as
    they are (`S` differs by its render flags, `ARM_FLAGS`)."""
    if arm not in ARMS:
        raise ValueError(f"unknown arm {arm!r}: one of {', '.join(ARMS)}")
    source, out = Path(source), Path(out)
    if out.resolve() == source.resolve().parent:
        raise ValueError(f"{out} is the source package's own folder: the arm is a copy elsewhere")
    out.mkdir(parents=True, exist_ok=True)
    raw = source.read_text(encoding="utf-8")
    package = json.loads(raw)
    shutil.copy2(source.parent / package["gltf"]["uri"], out / package["gltf"]["uri"])
    target = out / source.name
    if arm == "T":
        if turbidity is None:
            raise ValueError("arm T needs a turbidity")
        package["environment"]["sun"]["turbidity"] = turbidity
        target.write_text(json.dumps(package, indent=1, ensure_ascii=False), encoding="utf-8")
    else:
        target.write_text(raw, encoding="utf-8")
    return target


def arms_of(package: dict, turbidity: float) -> tuple[list[str], dict[str, str]]:
    """The arms a package gets and, for each one it does not, why."""
    arms, skipped = ["base"], {}
    own = package["environment"]["sun"].get("turbidity")
    if own is not None and float(own) == float(turbidity):
        skipped["T"] = f"the package's own turbidity is already {own:g}, the cited value: arm T would be the baseline"
    else:
        arms.append("T")
    mode = package["environment"].get("sky", {}).get("mode")
    if mode != "texture":
        skipped["S"] = f"the package's sky is {mode!r}, not a picture: it is lit by sky2 already"
    else:
        arms.append("S")
    return arms, skipped


# ---- CW6's figure (D3) ----

def _box_mean(linear: np.ndarray, keep: np.ndarray, box, name: str) -> np.ndarray:
    x0, y0, x1, y1 = (int(v) for v in box)
    pixels = linear[y0:y1, x0:x1][keep[y0:y1, x0:x1]]
    if pixels.size == 0:
        raise ValueError(f"the {name} box {[x0, y0, x1, y1]} has no pixel left once the glass and sky are masked out")
    return pixels.mean(axis=0)


def relative_colour(png: Path, boxes: dict, mask: np.ndarray) -> np.ndarray:
    """D3's r: the shade box's mean linear colour over the sun box's, per channel, in `png` (sRGB-decoded), the pixels where
    `mask` (height, width) is True (glass, sky) left out; rescaled to luminance `GREY_Y`."""
    with Image.open(png) as image:
        linear = decode(np.asarray(image.convert("RGB")))
    keep = ~np.asarray(mask, dtype=bool)
    if keep.shape != linear.shape[:2]:
        raise ValueError(f"the mask is {keep.shape[1]} x {keep.shape[0]}, {png} is {linear.shape[1]} x {linear.shape[0]}")
    sun = _box_mean(linear, keep, boxes["sun"], "sun")
    if np.any(sun <= 0):
        raise ValueError(f"the sun box {boxes['sun']} is black in a channel of {png}")
    r = _box_mean(linear, keep, boxes["shade"], "shade") / sun
    return r * (GREY_Y / float(r @ REC709))


def figure(base: list[np.ndarray], arm: list[np.ndarray]) -> dict:
    """CW6's figure of an arm: `dE`, the ΔE00 between the Labs of the mean r of the arm's seeds and of the baseline's;
    `noise`, the mean pairwise ΔE00 of the baseline's seeds' Labs (0 with one seed: no spread to read); `net`, `dE` less the
    noise, never below 0; `visible`, `net` at or above `FLOOR_DE00`."""
    lab = colorimetry.lab_from_rgb
    base_lab, arm_lab = lab(np.mean(base, axis=0)), lab(np.mean(arm, axis=0))
    delta = float(colorimetry.delta_e2000(arm_lab, base_lab))
    pairs = [float(colorimetry.delta_e2000(lab(a), lab(b))) for a, b in itertools.combinations(base, 2)]
    noise = float(np.mean(pairs)) if pairs else 0.0
    net = max(delta - noise, 0.0)
    return {"dE": delta, "noise": noise, "net": net, "visible": bool(net >= FLOOR_DE00), "seedsBase": len(base),
            "seedsArm": len(arm), "labBase": base_lab.tolist(), "labArm": arm_lab.tolist()}


# ---- the boxes ----

def _window_sums(array: np.ndarray, size: int) -> np.ndarray:
    """The sum of `array` (height, width[, channels]) over every size x size window, indexed by its top-left corner."""
    padded = np.zeros((array.shape[0] + 1, array.shape[1] + 1) + array.shape[2:], dtype=np.float64)
    padded[1:, 1:] = np.cumsum(np.cumsum(array, axis=0, dtype=np.float64), axis=1)
    return padded[size:, size:] - padded[:-size, size:] - padded[size:, :-size] + padded[:-size, :-size]


def place_boxes(measure, final_png: Path, size: int = BOX_SIZE) -> dict:
    """CW6's two boxes by a fixed rule, never by looking: squares of `size` px whose every pixel is neither glass
    (`measure.npz` `glass` 0) nor sky (`final.npz` beside `final_png`, `sky_mask` 0; either layer may be absent), judged by
    their means over the box, the channels summed. `measure` is one `measure.npz` or a list of them (the seeds of one
    render), whose layers are averaged. A box's direct share is its `direct` over its `direct` + `indirect`; its sun share
    its `group_sun` over the sum of the groups. `sun`: sun share and direct share both at least `SUN_SHARE_MIN`. `shade`:
    direct share at most `SHADE_SHARE_MAX`, its mean `albedo` within `ALBEDO_MATCH` per channel of the sun box's, nearest
    to it (centre to centre). The sun box is the one with the highest sun share that has such a shade box (ties: top first,
    then left). Why means and the direct share: the sun group counts the sun's bounced light too, so a floor in shade lit
    by bounce reads about half "sun" and never 0.05; and a pixel's share at 64 samples is noise (0.00 to 0.87 across one
    shaded box of `example7-dof`), so no square passes a test on every pixel (12 Dec 2026, the first run).
    Returns `{"shade": [x0, y0, x1, y1], "sun": [...]}`; ValueError naming what is missing."""
    paths = [Path(m) for m in measure] if isinstance(measure, (list, tuple)) else [Path(measure)]
    groups: dict = {}
    sums: dict = {}
    glass = None
    for path in paths:
        with np.load(path) as layers:
            for name in layers.files:
                if name.startswith("group_"):
                    key = name[len("group_"):]
                    groups[key] = groups.get(key, 0.0) + np.asarray(layers[name], dtype=np.float64).sum(axis=2)
            for name in ("albedo", "direct", "indirect"):
                if name in layers.files:
                    sums[name] = sums.get(name, 0.0) + np.asarray(layers[name], dtype=np.float64)
            if "glass" in layers.files:
                g = np.asarray(layers["glass"]) != 0
                glass = g if glass is None else glass | g
    if "sun" not in groups:
        raise ValueError(f"{paths[0]} has no group_sun: no sun box can be placed (render with --light-groups, sun on)")
    count = len(paths)
    albedo = sums["albedo"] / count
    direct = sums["direct"].sum(axis=2) / count
    indirect = sums["indirect"].sum(axis=2) / count
    sun = groups["sun"] / count
    total = sum(groups.values()) / count
    height, width = albedo.shape[:2]
    clear = np.ones((height, width), dtype=bool)
    if glass is not None:
        clear &= ~glass
    final = Path(final_png).with_name("final.npz")
    if final.is_file():
        with np.load(final) as layers:
            if "sky_mask" in layers.files:
                clear &= np.asarray(layers["sky_mask"]) == 0
    full = size * size

    def windows(array: np.ndarray) -> np.ndarray:
        return _window_sums(array, size)[::BOX_STRIDE, ::BOX_STRIDE]

    all_clear = windows(clear.astype(np.float64)) == full
    sun_sum, total_sum = windows(sun), windows(total)
    direct_sum, diffuse_sum = windows(direct), windows(direct + indirect)
    with np.errstate(divide="ignore", invalid="ignore"):
        sun_share = np.where(total_sum > 0, sun_sum / total_sum, np.nan)
        direct_share = np.where(diffuse_sum > 0, direct_sum / diffuse_sum, np.nan)
    sun_ok = all_clear & (sun_share >= SUN_SHARE_MIN) & (direct_share >= SUN_SHARE_MIN)
    shade_ok = all_clear & (direct_share <= SHADE_SHARE_MAX)
    if not sun_ok.any():
        raise ValueError(f"no {size} px box in {paths[0]} is sunlit (mean sun share and direct share >= {SUN_SHARE_MIN}): "
                         "no sun box")
    if not shade_ok.any():
        raise ValueError(f"no {size} px box in {paths[0]} is in shade (mean direct share <= {SHADE_SHARE_MAX}): no shade box")
    mean_albedo = windows(albedo) / full
    sun_rows, sun_cols = np.nonzero(sun_ok)
    order = np.lexsort((sun_cols, sun_rows, -sun_share[sun_rows, sun_cols]))
    shade_rows, shade_cols = np.nonzero(shade_ok)
    shade_albedo = mean_albedo[shade_rows, shade_cols]
    for index in order:
        row, col = sun_rows[index], sun_cols[index]
        same = np.all(np.abs(shade_albedo - mean_albedo[row, col]) <= ALBEDO_MATCH, axis=1)
        if not same.any():
            continue
        distance = np.hypot(shade_rows[same] - row, shade_cols[same] - col)
        nearest = int(np.argmin(distance))
        y, x = int(shade_rows[same][nearest]) * BOX_STRIDE, int(shade_cols[same][nearest]) * BOX_STRIDE
        sy, sx = int(row) * BOX_STRIDE, int(col) * BOX_STRIDE
        return {"shade": [x, y, x + size, y + size], "sun": [sx, sy, sx + size, sy + size]}
    raise ValueError(f"no shade box in {paths[0]} is on the same floor as a sun box (mean albedo within {ALBEDO_MATCH} per "
                     "channel): no shade box")


# ---- the report ----

def band_misses(daylight: Path) -> list:
    """The `bandMisses` of a `daylight_check.py` report: the sky2 rows outside the cited source's band. ValueError when the
    report has none (not that tool's report)."""
    report = json.loads(Path(daylight).read_text(encoding="utf-8"))
    if "bandMisses" not in report:
        raise ValueError(f"{daylight} has no bandMisses: it is not a daylight_check.py report")
    return report["bandMisses"]


def incomplete_reasons(cases: dict) -> list[str]:
    """Why the CW6 cases of a report (`CW6_CASES`, those present) cannot be decided on: a case with no boxes, an arm with no
    figure (not rendered, or an error), a base whose sun box fails the `sun-patch` subject check (D4) or has none, and an
    arm whose shares were refused (`sharesError`: the shade and sun boxes are not one material). `[]` when none."""
    reasons = []
    for case in CW6_CASES:
        entry = cases.get(case)
        if entry is None:
            continue
        if "error" in entry:
            reasons.append(f"{case}: {entry['error']}")
            continue
        arms = entry.get("arms") or {}
        for arm, result in arms.items():
            if "figure" not in result:
                reasons.append(f"{case}/{arm}: no figure ({result.get('error', 'no base render to compare with')})")
            if "sharesError" in result:
                reasons.append(f"{case}/{arm}: {result['sharesError']}")
        sun_patch = (arms.get("base") or {}).get("sunPatch")
        if sun_patch is None:
            why = (arms.get("base") or {}).get("sunPatchError", "no base render")
            reasons.append(f"{case}: the sun box's sun-patch check did not run ({why})")
        elif not sun_patch.get("ok"):
            reasons.append(f"{case}: the sun box is not a sun patch (share {sun_patch.get('share')}, under "
                           f"{sun_patch.get('shareMin')})")
    return reasons


def decision(cases: dict, band_misses: list) -> str:
    """Spec §4.2 read mechanically from `cases` (`{case: {"arms": {arm: {"figure": {"visible": bool}}}}}`): `stop` when the
    daylight check has a sky2 band miss, whatever the arms say; else `incomplete` when a CW6 case cannot be read
    (`incomplete_reasons`); else, an arm moving CW6's figure when it reaches the floor on any of `CW6_CASES` (Modern Flat,
    the IQ6 case, is reported and not read), `L2` (S moves it), `L2+T` (S and T), `L2prime` (T only) or `none` (neither)."""
    if band_misses:
        return "stop"
    if incomplete_reasons(cases):
        return "incomplete"

    def moves(arm: str) -> bool:
        return any(bool(((cases[case].get("arms") or {}).get(arm) or {}).get("figure", {}).get("visible"))
                   for case in CW6_CASES if case in cases)

    s, t = moves("S"), moves("T")
    if s:
        return "L2+T" if t else "L2"
    return "L2prime" if t else "none"


def _mask(folder: Path) -> np.ndarray:
    """Where a render shows glass or sky (`subject_check`'s lines), from its `measure.npz` and `final.npz`."""
    with np.load(folder / "measure.npz") as measure:
        height, width = measure["albedo"].shape[:2]
        mask = np.zeros((height, width), dtype=bool)
        if "glass" in measure.files:
            mask |= np.asarray(measure["glass"]) >= subject_check.GLASS
    if (folder / "final.npz").is_file():
        with np.load(folder / "final.npz") as final:
            if "sky_mask" in final.files:
                mask |= np.asarray(final["sky_mask"]) >= subject_check.SKY
    return mask


def _bounce_share(layers: dict, mask: np.ndarray, box) -> float | None:
    x0, y0, x1, y1 = (int(v) for v in box)
    keep = ~mask[y0:y1, x0:x1]
    direct = float(np.asarray(layers["direct"])[y0:y1, x0:x1][keep].sum())
    indirect = float(np.asarray(layers["indirect"])[y0:y1, x0:x1][keep].sum())
    return indirect / (direct + indirect) if direct + indirect > 0 else None


def _sun_patch(folder: Path, box) -> dict:
    """`subject_check`'s `sun-patch` share of the sun box in one render, against the bank's `shareMin`."""
    values = json.loads(BANK.read_text(encoding="utf-8"))["subjectCheck"]
    with np.load(folder / "measure.npz") as measure:
        direct, albedo, emission = measure["direct"], measure["albedo"], measure["emission"]
        glass = measure["glass"] if "glass" in measure.files else None
    sky = None
    if (folder / "final.npz").is_file():
        with np.load(folder / "final.npz") as final:
            sky = final["sky_mask"] if "sky_mask" in final.files else None
    packages = sorted(folder.glob("*.sh3d_render.json"))
    sun = bool(json.loads(packages[0].read_text(encoding="utf-8"))["environment"]["sun"]["enabled"]) if packages else True
    layers = subject_check.Layers((direct.shape[1], direct.shape[0]), sky, direct, albedo, emission, sun, glass)
    share = subject_check.subject_share("sun-patch", layers, box, values)
    return {"share": share, "shareMin": values["shareMin"], "ok": share >= values["shareMin"]}


def _arm(folder: Path, boxes: dict) -> tuple[dict, list[np.ndarray]]:
    """One arm's figures but the ΔE00 (`shares`, `bounceShareShade`, `seeds`) and its seeds' relative colours."""
    runs = light_groups._runs(folder)
    if not runs:
        raise ValueError(f"not rendered: no measure.npz in {folder}")
    colours, masks = [], []
    for _, where in runs:
        mask = _mask(where)
        masks.append(mask)
        colours.append(relative_colour(where / "final.png", boxes, mask))
    groups, layers, albedo = light_groups._average(runs)
    result: dict = {"seeds": [seed for seed, _ in runs], "relativeColour": [c.tolist() for c in colours]}
    try:
        split = light_groups.report(groups, albedo, {"under": boxes["shade"], "open": boxes["sun"]})
        result["shares"] = {kind: {"shade": g["shareUnder"], "sun": g["shareOpen"]} for kind, g in split["groups"].items()}
    except ValueError as error:
        result["sharesError"] = str(error)
    result["bounceShareShade"] = _bounce_share(layers, np.logical_or.reduce(masks), boxes["shade"])
    return result, colours


def report_folder(folder: Path, boxes_path: Path, daylight: Path | None = None) -> dict:
    """The report of `folder` (see the module's docstring); every case of the folder with an `arms.json`."""
    folder = Path(folder)
    boxes = json.loads(Path(boxes_path).read_text(encoding="utf-8"))
    cases: dict = {}
    errors = []
    for arms_file in sorted(folder.glob("*/arms.json")):
        case = arms_file.parent.name
        arms = json.loads(arms_file.read_text(encoding="utf-8"))
        entry: dict = {"turbidity": arms.get("turbidity"), "packageTurbidity": arms.get("packageTurbidity"),
                       "skipped": arms.get("skipped", {}), "arms": {}, "iq6": case in IQ6_CASES,
                       "cw6": case in CW6_CASES}
        cases[case] = entry
        if case not in boxes:
            entry["error"] = f"no boxes for {case} in {boxes_path}: run `sky_arms.py place` first"
            errors.append(case)
            continue
        entry["boxes"] = boxes[case]
        colours: dict = {}
        for arm in arms.get("arms", []):
            try:
                entry["arms"][arm], colours[arm] = _arm(folder / case / arm, boxes[case])
            except (ValueError, OSError, KeyError) as error:
                entry["arms"][arm] = {"error": str(error)}
                errors.append(f"{case}/{arm}")
        if "base" not in colours:
            continue
        for arm, seeds in colours.items():
            entry["arms"][arm]["figure"] = figure(colours["base"], seeds)
        try:
            entry["arms"]["base"]["sunPatch"] = _sun_patch(light_groups._runs(folder / case / "base")[0][1],
                                                           boxes[case]["sun"])
        except (ValueError, OSError, KeyError) as error:
            entry["arms"]["base"]["sunPatchError"] = str(error)
    misses = band_misses(daylight) if daylight is not None else []
    unseen = sorted(case for case, entry in boxes.items() if case in cases and entry.get("seen") is None)
    return {"tool": "plugin/tools/sky_arms.py", "bl": "BL-165", "floorDE00": FLOOR_DE00, "cases": cases,
            "daylight": str(daylight) if daylight is not None else None, "bandMisses": misses,
            "decision": decision(cases, misses), "incomplete": incomplete_reasons(cases), "errors": errors,
            "unseen": unseen}


def place_folder(folder: Path, boxes_path: Path) -> dict:
    """Adds to the boxes file a rule-placed `shade` and `sun` box for every case of `folder` it lacks; returns the file's
    content. A case that cannot be placed is reported on stderr and left out."""
    boxes_path = Path(boxes_path)
    boxes = json.loads(boxes_path.read_text(encoding="utf-8")) if boxes_path.is_file() else {}
    for arms_file in sorted(Path(folder).glob("*/arms.json")):
        case = arms_file.parent.name
        if case in boxes:
            continue
        runs = light_groups._runs(arms_file.parent / "base")
        if not runs:
            log(f"{case}: no base render to place its boxes on")
            continue
        where = runs[0][1]
        try:
            placed = place_boxes([folder_ / "measure.npz" for _, folder_ in runs], where / "final.png")
        except ValueError as error:
            log(f"{case}: {error}")
            continue
        boxes[case] = placed | {"placedBy": "rule", "seen": None}
        log(f"{case}: shade {placed['shade']}, sun {placed['sun']}")
    boxes_path.write_text(json.dumps(boxes, indent=1) + "\n", encoding="utf-8")
    return boxes


# ---- the renders (Windows GPU) ----

def run_cases(cases_root: Path, cases: list[str], out: Path, turbidity: float, seeds: list[int],
              preset: str = "standard") -> int:
    """Renders each case's arms (`arms_of`) once per seed into `out/<case>/<arm>/seed-<N>/`; 1 when a case or render failed,
    else 0. A render whose folder already holds `done.json`, `measure.npz` and `final.png` is not rendered again."""
    import bounce_room  # lazy: the Windows helpers
    bounce_room.require_windows_drive(out)
    renderer = bounce_room.installed_renderer()
    failed = 0
    for case in cases:
        try:
            source = find_package(cases_root, case)
        except ValueError as error:
            log(str(error))
            failed += 1
            continue
        package = json.loads(source.read_text(encoding="utf-8"))
        arms, skipped = arms_of(package, turbidity)
        (out / case).mkdir(parents=True, exist_ok=True)
        (out / case / "arms.json").write_text(json.dumps(
            {"arms": arms, "skipped": skipped, "turbidity": turbidity,
             "packageTurbidity": package["environment"]["sun"].get("turbidity"), "package": str(source), "seeds": seeds,
             "preset": preset}, indent=1), encoding="utf-8")
        for reason in skipped.values():
            log(f"{case}: {reason}")
        for arm in arms:
            copy = arm_package(source, out / case / arm / "package", arm, turbidity)
            for seed in seeds:
                folder = out / case / arm / f"{light_groups.SEED_FOLDER}{seed}"
                if all((folder / name).is_file() for name in ("done.json", "measure.npz", "final.png")):
                    continue
                busy = light_groups.wait_for_idle_gpu()
                log(f"{case} {arm} seed {seed}: rendering (GPU {busy} % busy)")
                try:
                    done = light_groups.render_case(copy, folder, renderer, preset, denoise=True, seed=seed,
                                                    keep_final=True, compress=True, extra=ARM_FLAGS[arm])
                except (RuntimeError, OSError) as error:
                    log(f"{case} {arm} seed {seed}: {error}")
                    failed += 1
                    continue
                log(f"{case} {arm} seed {seed}: done, {done.get('samples')} samples, {done.get('times')}")
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    sys.path.insert(0, str(REPO / "render-core" / "tools"))
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="render the base, T and S arms of cases on the Windows GPU")
    run.add_argument("--cases-root", required=True, help="a comparison run or export folder, WSL or Windows path")
    run.add_argument("--cases", required=True, help="case ids, comma-separated")
    run.add_argument("--out", required=True, help="the folder to render into, on a Windows drive")
    run.add_argument("--turbidity", type=float, required=True, help="arm T's sun turbidity (the cited clear sky's)")
    run.add_argument("--seeds", default=",".join(str(s) for s in SEEDS), help="LuxCore seeds, comma-separated")
    run.add_argument("--preset", default="standard")
    place = commands.add_parser("place", help="place the boxes of the cases that have none, by the fixed rule")
    place.add_argument("folder")
    place.add_argument("--boxes", type=Path, required=True)
    summary = commands.add_parser("report", help="write FOLDER/report.json")
    summary.add_argument("folder")
    summary.add_argument("--boxes", type=Path, required=True)
    summary.add_argument("--daylight", type=Path, help="daylight_check.py's report: a sky2 band miss makes the decision stop")
    args = parser.parse_args(argv)
    import bounce_room
    if args.command == "run":
        seeds = [int(seed) for seed in args.seeds.split(",") if seed]
        return run_cases(bounce_room.local_path(args.cases_root), [c for c in args.cases.split(",") if c],
                         bounce_room.local_path(args.out), args.turbidity, seeds, args.preset)
    folder = bounce_room.local_path(args.folder)
    if args.command == "place":
        place_folder(folder, args.boxes)
        return 0
    result = report_folder(folder, args.boxes, args.daylight)
    (folder / "report.json").write_text(json.dumps(result, indent=1, allow_nan=False), encoding="utf-8")
    print(json.dumps({"report": str(folder / "report.json"), "decision": result["decision"],
                      "incomplete": result["incomplete"]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
