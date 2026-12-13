# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Light groups on the real homes (BL-115, Plan 9 Task 5): which kind of light reaches the floor under the furniture, and how
much less of it than reaches the open floor nearby. A measuring tool, not product code.

    light_groups.py render --cases-root DIR --cases A,B --out FOLDER [--preset standard] [--denoise] [--seeds 1,7,11,17]
    light_groups.py report FOLDER --boxes contact_boxes.json [--without FOLDER]
    light_groups.py check FOLDER CASE...
    light_groups.py strip PACKAGE --node NAME[,NAME...] --out DIR

`render` renders each case's package (`DIR/<case>/scene.sh3d_render.json` and its `.glb`, a settings-review or comparison
export) one at a time on the installed Windows renderer, on the GPU, with `--measure --light-groups` (renderer 0.10.1; the
groups go into `measure.npz` as `group_<kind>`, one radiance array of each kind in `scene_loader.LIGHT_GROUPS`: room, glow,
sun, sky, lamps, ceiling), into `FOLDER/<case>/` (a folder on a Windows drive, under `%LOCALAPPDATA%\\Sunroom\\compare\\`, never
`jobs\\`), keeps the `done` event as `done.json` and slims the folder: the scene copy, the EXRs, `preview.png` and `lux\\` go,
`measure.npz` and `final.npz` stay. Without `--denoise` the job does not denoise (`--no-denoise`), so that its `final.npz` is the
raw film the groups add up to (`sum_check`); with it the job is the plugin's, denoised, and the sum is not checked.
Before each render it waits for the GPU to be under `GPU_IDLE_PERCENT` % busy (`nvidia-smi.exe`), checking every
`GPU_POLL_S` s for up to `GPU_WAIT_LIMIT_S`, then raises.

`render --seeds 1,7,11,17` renders each case once per LuxCore seed into `FOLDER/<case>/seed-<N>/` (the first seed keeps `final.png`
and `final.npz`, the others only `measure.npz`, written compressed: a 97 MB file is 30 to 45 MB), the same camera and scene.

`report` reads `FOLDER/<case>/` (or its `seed-<N>/` folders; the two-box figures are then of the seeds' mean) for each case of the
boxes file and prints one JSON object. The boxes file is `contact_boxes.json`: per case `under` and `open`, pixel boxes
`[x0, y0, x1, y1]` of the case's frame, floor in the shade of a piece of furniture and open floor of the same material nearby, with
mean albedos within `MAX_ALBEDO_DIFFERENCE` of each other, chosen by looking at the frame; `strip`, the names of the glb nodes of the
piece over the `under` box (`strip` below removes them); and `seen`, the day Claude looked.
Per case (`report`): for each group the irradiance on each box, `shareOpen` and `shareUnder` (the group's share of the total
irradiance there) and `dip` (the group's irradiance under over its irradiance in the open: 1 is no shadow, 0 is none of that
light under the furniture); `total` the same for all the groups together; `layers` the same for DIRECT_DIFFUSE and
INDIRECT_DIFFUSE of `measure.npz`, which split the total by how the light came (the groups cannot be split that way: each
RADIANCE_GROUP holds a kind's direct and bounced light together); `check` (`check_groups`) and `sum` (`sum_check`). `check` prints
those two alone, for renders that have no boxes (the 8-group render).

The irradiance is the radiance over the albedo, per pixel, as `bounce_room.probe_ratios` does it, with one difference: the
albedo is pooled over the three channels (E = (L_r + L_g + L_b) / (a_r + a_g + a_b)), not divided channel by channel. A floor with
a blue albedo of 0.01 would otherwise read a blue irradiance 60 times its red one from the same light. A pixel whose pooled
albedo is at most `ALBEDO_EPSILON` is not a surface (the sky, an emitter, a hole): it is left out and counted in `dropped`, and a
box that is more than `MAX_DROPPED_SHARE` of such pixels is refused as not floor.
"""
import argparse
import hashlib
import json
import shutil
import struct
import subprocess
import sys
import time
from collections.abc import Sequence
from pathlib import Path

import numpy as np

from sunroom_render import glb as glb_reader
from sunroom_render.scene_loader import LIGHT_GROUPS

REPO = Path(__file__).resolve().parents[2]
GROUP_KINDS = tuple(LIGHT_GROUPS)  # room, glow, sun, sky, lamps, ceiling: `group_<kind>` in measure.npz
BOX_NAMES = ("under", "open")
SEED_FOLDER = "seed-"  # `render --seeds`: `FOLDER/<case>/seed-<N>/`
ALBEDO_EPSILON = 1e-4  # pooled albedo (3 channels) at or below this is no surface: float noise, not a floor
MAX_DROPPED_SHARE = 0.5  # a box with more pixels than this that are no surface is not the floor
MAX_ALBEDO_DIFFERENCE = 0.25  # boxes whose mean albedos differ by more than this (larger over smaller, less 1) are not one material
GPU_IDLE_PERCENT = 20  # the GPU runs a render only while nvidia-smi says it is busy for less than this
GPU_WAIT_LIMIT_S = 1800
GPU_POLL_S = 60
PACKAGE = "scene.sh3d_render.json"  # the package's name in a settings-review or comparison case folder
DONE_FIELDS = ("type", "device", "deviceName", "samples", "times", "vramPeakMB", "notes", "stopped")
SLIM_GLOBS = ("*.glb", "*.exr", "preview.png")  # what a render folder does not keep: the scene copy and the big images
SLIM_FOLDERS = ("lux",)


# ---- the arithmetic ----

def _check_box(name: str, box, height: int, width: int) -> tuple[int, int, int, int]:
    x0, y0, x1, y1 = (int(value) for value in box)
    if not (0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height):
        raise ValueError(f"the {name} box {[x0, y0, x1, y1]} is empty or outside the {width} x {height} image")
    return x0, y0, x1, y1


def report(groups: dict[str, np.ndarray], albedo: np.ndarray, boxes: dict) -> dict:
    """What the radiance arrays `groups` (each (height, width, 3), by name: the light groups, or any layers) say of the floor in
    the boxes `boxes["under"]` and `boxes["open"]` (pixels `[x0, y0, x1, y1]`; other keys, `seen`, are ignored): per name
    `irradianceUnder` and `irradianceOpen` (the mean over the box of the pixel's radiance over its albedo, `albedo` being the
    film's ALBEDO output), `shareOpen` and `shareUnder` (that irradiance over the sum of all the names', None when the sum is 0)
    and `dip` (under over open; None when the open irradiance is 0, which covers the group that is 0 in both) with `dipSE`, its
    standard error from the pixels' spread, which counts noise and the floor's own gradient across a box but not that the
    two boxes lie in different places. That SE assumes pixels that are independent and not heavy-tailed: a firefly (one sample
    carrying several times a box's light: 27 % of `example7-night`'s old under box) makes the standard deviation, and so the SE,
    unreliable, as an estimate of a mean it is not a bound; the SE across seeds (`shade_seeds`) is the one to read. `total` is the
    sum of the names, with its `dip` and `dipSE`. Also `boxes`, `pixels` (those used) and `dropped` (the no-surface pixels left out)
    per box, and `albedo`, each box's mean. ValueError for a box outside the image, one that is mostly no surface, or two boxes
    whose mean albedos differ by more than `MAX_ALBEDO_DIFFERENCE` (not the same material: a dip would be the material's)."""
    albedo = np.asarray(albedo, dtype=np.float64)
    height, width = albedo.shape[:2]
    pooled = albedo.sum(axis=2)
    irradiance: dict[str, dict[str, float]] = {name: {} for name in groups}
    spread: dict[str, dict[str, float]] = {name: {} for name in groups}  # standard error of each mean, pixels as independent
    totals = {box_name: None for box_name in BOX_NAMES}  # each box's per-pixel total irradiance
    used, dropped, mean_albedo, checked = {}, {}, {}, {}
    for box_name in BOX_NAMES:
        x0, y0, x1, y1 = checked[box_name] = _check_box(box_name, boxes[box_name], height, width)
        surface = pooled[y0:y1, x0:x1]
        valid = surface > ALBEDO_EPSILON
        used[box_name], dropped[box_name] = int(valid.sum()), int(valid.size - valid.sum())
        if dropped[box_name] > MAX_DROPPED_SHARE * valid.size:
            raise ValueError(f"the {box_name} box {[x0, y0, x1, y1]} is {dropped[box_name]} of {valid.size} pixels with no albedo: "
                             "it is not the floor")
        mean_albedo[box_name] = float(surface[valid].mean() / 3)
        for name, array in groups.items():
            light = np.asarray(array, dtype=np.float64)[y0:y1, x0:x1].sum(axis=2)
            pixels = light[valid] / surface[valid]
            irradiance[name][box_name] = float(pixels.mean())
            spread[name][box_name] = float(pixels.std() / np.sqrt(pixels.size))
            totals[box_name] = pixels if totals[box_name] is None else totals[box_name] + pixels
    low, high = sorted(mean_albedo.values())
    if high / low - 1 > MAX_ALBEDO_DIFFERENCE:
        raise ValueError(f"the boxes' mean albedos are {mean_albedo['under']:.3f} (under) and {mean_albedo['open']:.3f} (open): they "
                         f"differ by {high / low - 1:.0%}, more than {MAX_ALBEDO_DIFFERENCE:.0%}, so a dip between them would be "
                         "the material's, not a shadow")
    total = {box_name: sum(irradiance[name][box_name] for name in groups) for box_name in BOX_NAMES}
    total_se = {box_name: float(totals[box_name].std() / np.sqrt(totals[box_name].size)) if totals[box_name] is not None else 0.0
                for box_name in BOX_NAMES}

    def share(value: float, box_name: str) -> float | None:
        return value / total[box_name] if total[box_name] != 0 else None

    def dip(under: float, open_: float) -> float | None:
        return under / open_ if open_ != 0 else None

    def dip_se(under: float, open_: float, under_se: float, open_se: float) -> float | None:
        """The dip's standard error by first-order propagation of the two means' (independent); None when the dip is."""
        if open_ == 0:
            return None
        if under == 0:  # a dip of 0: the open mean's error multiplies 0
            return under_se / abs(open_)
        return abs(under / open_) * float(np.hypot(under_se / under, open_se / open_))

    return {
        "boxes": {box_name: list(checked[box_name]) for box_name in BOX_NAMES},
        "pixels": used, "dropped": dropped, "albedo": mean_albedo,
        "groups": {name: {"irradianceUnder": values["under"], "irradianceOpen": values["open"],
                          "shareUnder": share(values["under"], "under"), "shareOpen": share(values["open"], "open"),
                          "dip": dip(values["under"], values["open"]),
                          "dipSE": dip_se(values["under"], values["open"], spread[name]["under"], spread[name]["open"])}
                   for name, values in irradiance.items()},
        "total": {"irradianceUnder": total["under"], "irradianceOpen": total["open"],
                  "dip": dip(total["under"], total["open"]),
                  "dipSE": dip_se(total["under"], total["open"], total_se["under"], total_se["open"])},
    }


def check_groups(groups: dict[str, np.ndarray]) -> dict:
    """The GPU check of Task 3's light groups: every kind of `GROUP_KINDS` is in `groups`, and every array is finite and not
    negative. `missing` the kinds that are not, `negativePixels` and `nonFinitePixels` the pixels (any channel) that are, `minimum`
    the smallest finite value, `empty` the kinds whose array is 0 everywhere (a light the scene lacks), `means` each kind's mean
    over the frame (the share of the film's light that falls in `room`, LuxCore's default group, is the light no kind claimed),
    `ok` all of it."""
    missing = [kind for kind in GROUP_KINDS if kind not in groups]
    negative = non_finite = 0
    minimum = None
    empty, means = [], {}
    for kind, array in groups.items():
        array = np.asarray(array)
        finite = np.isfinite(array)
        means[kind] = float(array[finite].mean()) if finite.any() else None
        non_finite += int((~finite).any(axis=2).sum())
        negative += int((array < 0).any(axis=2).sum())
        if finite.any():
            low = float(array[finite].min())
            minimum = low if minimum is None else min(minimum, low)
        if not (array != 0).any():
            empty.append(kind)
    return {"ok": not missing and negative == 0 and non_finite == 0, "missing": missing, "negativePixels": negative,
            "nonFinitePixels": non_finite, "minimum": minimum, "empty": empty, "means": means}


def sum_check(groups: dict[str, np.ndarray], film: np.ndarray) -> dict:
    """How far the groups' sum is from the film's RGB (`film`, (height, width, 3), the raw film: a job that did not denoise has
    it in `final.npz`): `maxAbs` the largest difference of any value, `p99Abs` its 99th percentile, `meanRelative` the mean
    absolute difference over the film's mean, `meanSigned` the signed mean difference over the film's mean (groups less film: a
    light no group claims is negative) and `film` the film's mean. The sky markers' 1e-4 where they are seen is in the film and
    in no output."""
    film = np.asarray(film, dtype=np.float64)
    total = sum(np.asarray(array, dtype=np.float64) for array in groups.values())
    difference = total - film
    mean = float(film.mean())
    return {"maxAbs": float(np.abs(difference).max()), "p99Abs": float(np.percentile(np.abs(difference), 99)),
            "meanRelative": float(np.abs(difference).mean() / mean) if mean > 0 else None,
            "meanSigned": float(difference.mean() / mean) if mean > 0 else None, "film": mean}


# ---- the shade: the same floor with and without the piece ----

def shade(groups_with: dict[str, np.ndarray], groups_without: dict[str, np.ndarray], albedo_with: np.ndarray,
          albedo_without: np.ndarray, box) -> dict:
    """One seed pair: what the radiance arrays `groups_with` (a render of the home) and `groups_without` (a render of the package
    stripped of one piece of furniture, the same camera and size; the same names, each (height, width, 3)) say of the floor in the
    pixel box `box` (`[x0, y0, x1, y1]`, the floor under the piece). Per name the box's mean irradiance, `with` and `without`,
    each arm's radiance (summed over the channels) over its own film's ALBEDO (summed over the channels) as `report` does it, over the
    pixels that are a surface in both renders; `total` the sum of the names; `pixels` and `dropped` those used and left out;
    `albedo` each arm's mean. ValueError for a box outside the image, one that is mostly no surface, or one whose mean albedo is not
    the same in the two renders to within `MAX_ALBEDO_DIFFERENCE` (the piece sat on it, or the box is not the floor)."""
    albedo_with = np.asarray(albedo_with, dtype=np.float64)
    albedo_without = np.asarray(albedo_without, dtype=np.float64)
    height, width = albedo_with.shape[:2]
    x0, y0, x1, y1 = _check_box("under", box, height, width)
    pooled_with, pooled_without = albedo_with[y0:y1, x0:x1].sum(axis=2), albedo_without[y0:y1, x0:x1].sum(axis=2)
    valid = (pooled_with > ALBEDO_EPSILON) & (pooled_without > ALBEDO_EPSILON)
    dropped = int(valid.size - valid.sum())
    if dropped > MAX_DROPPED_SHARE * valid.size:
        raise ValueError(f"the under box {[x0, y0, x1, y1]} is {dropped} of {valid.size} pixels with no albedo in one of the "
                         "renders: it is not the floor")
    mean_with, mean_without = float(pooled_with[valid].mean() / 3), float(pooled_without[valid].mean() / 3)
    low, high = sorted((mean_with, mean_without))
    if high / low - 1 > MAX_ALBEDO_DIFFERENCE:
        raise ValueError(f"the under box's mean albedo is {mean_with:.3f} with the piece and {mean_without:.3f} without it: it "
                         f"differs by {high / low - 1:.0%}, more than {MAX_ALBEDO_DIFFERENCE:.0%}, so the box is not the same "
                         "floor in both renders")
    missing = [name for name in groups_with if name not in groups_without]
    if missing:
        raise ValueError(f"the render without the piece has no {', '.join(missing)}")
    irradiance = {}
    for name, array in groups_with.items():
        light_with = np.asarray(array, dtype=np.float64)[y0:y1, x0:x1].sum(axis=2)
        light_without = np.asarray(groups_without[name], dtype=np.float64)[y0:y1, x0:x1].sum(axis=2)
        irradiance[name] = {"with": float((light_with[valid] / pooled_with[valid]).mean()),
                            "without": float((light_without[valid] / pooled_without[valid]).mean())}
    return {"box": [x0, y0, x1, y1], "pixels": int(valid.sum()), "dropped": dropped,
            "albedo": {"with": mean_with, "without": mean_without}, "irradiance": irradiance,
            "total": {arm: sum(values[arm] for values in irradiance.values()) for arm in ("with", "without")}}


def _shade_of(series: list[tuple[float, float]]) -> dict:
    """`irradianceWith` and `irradianceWithout` (the means over the seeds), `shade` (the mean over the seeds of with over
    without; a seed whose without is 0 has no ratio and is left out, `seedsUsed` counting those used; None when none has),
    `shadeSE` (the sample standard deviation of those ratios over the square root of their number: None for fewer than two) and
    `shadeOfMeans` (the mean with over the mean without: None when that is 0) of `series`, one (with, without) per seed."""
    mean_with = float(np.mean([w for w, _ in series]))
    mean_without = float(np.mean([o for _, o in series]))
    ratios = [w / o for w, o in series if o != 0]
    return {"irradianceWith": mean_with, "irradianceWithout": mean_without,
            "shade": float(np.mean(ratios)) if ratios else None,
            "shadeSE": float(np.std(ratios, ddof=1) / np.sqrt(len(ratios))) if len(ratios) > 1 else None,
            "shadeOfMeans": mean_with / mean_without if mean_without != 0 else None, "seedsUsed": len(ratios)}


def shade_seeds(pairs: list[dict]) -> dict:
    """`{"seeds", "box", "pixels", "albedo", "groups", "total"}` over the seed pairs `pairs` (each a `shade` result of the same
    names): per name and for `total`, `_shade_of` the seeds' irradiances. A shade of 1 is no shadow."""
    if not pairs:
        raise ValueError("no seed pair to take a shade from")
    names = list(pairs[0]["irradiance"])
    return {"seeds": len(pairs), "box": pairs[0]["box"], "pixels": pairs[0]["pixels"],
            "albedo": {arm: float(np.mean([pair["albedo"][arm] for pair in pairs])) for arm in ("with", "without")},
            "groups": {name: _shade_of([(pair["irradiance"][name]["with"], pair["irradiance"][name]["without"]) for pair in pairs])
                       for name in names},
            "total": _shade_of([(pair["total"]["with"], pair["total"]["without"]) for pair in pairs])}


# ---- the report over a folder ----

def _layers(measure, where: Path | str = "measure.npz") -> dict[str, np.ndarray]:
    """The light layers `direct` and `indirect` of an open `measure.npz`. ValueError, naming the file, when `indirect` is not in it:
    renderer 0.5.0 added it (`INDIRECT_DIFFUSE`), so the file is from an older renderer or from a job that did not ask for it."""
    missing = [key for key in ("direct", "indirect", "albedo") if key not in measure.files]
    if missing:
        raise ValueError(f"{where} has no {', '.join(missing)}: `indirect` is in measure.npz from renderer 0.5.0 on, so this file "
                         "is from an older renderer (or not a render with --measure); render it again")
    return {"direct": measure["direct"], "indirect": measure["indirect"]}


def _read_case(where: Path) -> tuple[dict, dict, np.ndarray, dict]:
    """`(groups, layers, albedo, done)` of the case folder `where`: its `measure.npz` and `done.json` (`{}` without one)."""
    with np.load(where / "measure.npz") as measure:
        groups = {kind: measure[f"group_{kind}"] for kind in GROUP_KINDS if f"group_{kind}" in measure.files}
        layers, albedo = _layers(measure, where / "measure.npz"), measure["albedo"]
    done = json.loads((where / "done.json").read_text(encoding="utf-8")) if (where / "done.json").is_file() else {}
    return groups, layers, albedo, done


def _checks(where: Path, groups: dict, done: dict) -> dict:
    """`check`, `sum` (None, with `sumNote`, when the job denoised: its `final.npz` is not the film the groups add up to) and the
    case's `done` event, cut to `DONE_FIELDS`."""
    result = {"check": check_groups(groups), "done": {key: done[key] for key in DONE_FIELDS if key in done},
              "sum": None, "sumNote": None}
    if (done.get("times") or {}).get("denoise_s", 0.0) > 0:
        result["sumNote"] = "the job was denoised: final.npz is the denoised film, not the raw one the groups add up to"
    elif not (where / "final.npz").is_file():
        result["sumNote"] = "no final.npz"
    else:
        with np.load(where / "final.npz") as final:
            result["sum"] = sum_check(groups, final["radiance"])
    return result


def _runs(where: Path) -> list[tuple[int | None, Path]]:
    """The renders of a case folder as `(seed, folder)`: `[(None, where)]` when `where/measure.npz` is there, else the
    `where/seed-<N>/` folders that have a `measure.npz`, by seed; `[]` when there is none."""
    if (where / "measure.npz").is_file():
        return [(None, where)]
    found = []
    for folder in where.glob(f"{SEED_FOLDER}*"):
        tail = folder.name[len(SEED_FOLDER):]
        if tail.isdigit() and (folder / "measure.npz").is_file():
            found.append((int(tail), folder))
    return sorted(found)


def _average(runs: list[tuple[int | None, Path]]) -> tuple[dict, dict, np.ndarray]:
    """`(groups, layers, albedo)` of the renders of `runs`, each array the mean over the seeds (one read at a time)."""
    sums: dict[str, dict[str, np.ndarray]] = {"groups": {}, "layers": {}}
    albedo = 0.0
    for _, folder in runs:
        groups, layers, this_albedo, _ = _read_case(folder)
        for part, arrays in (("groups", groups), ("layers", layers)):
            for name, array in arrays.items():
                sums[part][name] = sums[part].get(name, 0.0) + np.asarray(array, dtype=np.float64)
        albedo = albedo + np.asarray(this_albedo, dtype=np.float64)
    count = len(runs)
    return ({n: a / count for n, a in sums["groups"].items()}, {n: a / count for n, a in sums["layers"].items()}, albedo / count)


def _shade_case(runs: list[tuple[int | None, Path]], runs_without: list[tuple[int | None, Path]], entry: dict) -> dict:
    """`shade_seeds` of the `under` box of `entry` over the seed pairs of `runs` and `runs_without` (the same seed in both; a
    folder with no seed folders pairs with one the same). ValueError when there is no pair, or when a box is not the same floor in
    both renders (`shade`). `layers` holds the same for the direct and indirect layers, `directPlusIndirect` their total."""
    without = dict(runs_without)
    seeds = [seed for seed, _ in runs if seed in without]
    if not seeds:
        raise ValueError(f"no seed in common: with has {[seed for seed, _ in runs]}, without has {sorted(without, key=str)}"
                         if without else "no render without the piece: no measure.npz")
    with_folders = dict(runs)
    pairs, layer_pairs = [], []
    for seed in seeds:
        groups, layers, albedo, _ = _read_case(with_folders[seed])
        groups_o, layers_o, albedo_o, _ = _read_case(without[seed])
        pairs.append(shade(groups, groups_o, albedo, albedo_o, entry["under"]))
        layer_pairs.append(shade(layers, layers_o, albedo, albedo_o, entry["under"]))
    result = shade_seeds(pairs)
    split = shade_seeds(layer_pairs)
    result["layers"] = split["groups"] | {"directPlusIndirect": split["total"]}
    result["seedList"] = [seed for seed in seeds if seed is not None]
    return result


def report_folder(folder: Path, boxes_path: Path, without: Path | None = None) -> dict:
    """`{"cases": {case: ...}}`: for each case of the boxes file, `report` of its groups in `folder/<case>/measure.npz` (or the mean
    of its `seed-<N>/` folders, `seeds` listing them), plus `layers` (`report` of the direct and indirect layers;
    `directPlusIndirect` their total, which leaves out light that left the surface glossy or specular and any emission), `check`,
    `sum`, `sumNote` and `done` (`_checks`, of the first render), and `strip`, the case's piece of furniture. With `without` (the
    folder of the renders of the stripped packages) also `shade` (`_shade_case`), or `shadeError` when it cannot be taken. A case
    with no `measure.npz` is `{"error": ...}`."""
    folder = Path(folder)
    boxes = json.loads(Path(boxes_path).read_text(encoding="utf-8"))
    cases = {}
    for case, entry in boxes.items():
        where = folder / case
        runs = _runs(where)
        if not runs:
            cases[case] = {"error": f"not rendered: no measure.npz in {where}"}
            continue
        groups, layers, albedo, done = _read_case(runs[0][1])
        if len(runs) > 1:
            groups, layers, albedo = _average(runs)
        result = report(groups, albedo, entry)
        split = report(layers, albedo, entry)
        result["layers"] = split["groups"] | {"directPlusIndirect": split["total"]}
        first_groups = _read_case(runs[0][1])[0] if len(runs) > 1 else groups
        result |= _checks(runs[0][1], first_groups, done)
        result["strip"] = entry.get("strip")
        if len(runs) > 1 or runs[0][0] is not None:
            result["seeds"] = [seed for seed, _ in runs]
        if without is not None:
            try:
                result["shade"] = _shade_case(runs, _runs(Path(without) / case), entry)
            except ValueError as error:
                result["shadeError"] = str(error)
        cases[case] = result
    return {"cases": cases}


def check_folder(folder: Path, cases: list[str]) -> dict:
    """`{"cases": {case: {"check", "sum", "sumNote", "done"}}}` for `cases` of `folder`, with no boxes: the GPU check of the light
    groups (all present, finite, not negative; their sum against the film) on a render that needs no contact boxes."""
    folder = Path(folder)
    result = {}
    for case in cases:
        where = folder / case
        if not (where / "measure.npz").is_file():
            result[case] = {"error": f"not rendered: no measure.npz in {where}"}
            continue
        groups, _, _, done = _read_case(where)
        result[case] = _checks(where, groups, done)
    return {"cases": result}


# ---- strip: a package without one piece of furniture ----

_GLB_HEADER = struct.Struct("<III")
_CHUNK_HEADER = struct.Struct("<II")
_JSON_CHUNK = 0x4E4F534A


def strip_glb(data: bytes, names: list[str], root_node: int) -> bytes:
    """The `.glb` `data` without the nodes named `names` (the glTF `name` of the nodes: the SH3D exporter names a piece of furniture
    after its id): each is taken out of its parent's `children` (and of the scenes' `nodes`), so that the node, with the mesh and
    the nodes below it, is no longer reached from the root and is not drawn. Nothing else changes: node, mesh and accessor indices
    stay, the JSON chunk is the one difference, and the binary chunk and the geometry are byte for byte as they were (an unused mesh
    stays in the file). ValueError for a name no node has, a name two nodes have, a name given twice, the root (`root_node`) or a
    camera."""
    document, _ = glb_reader.split_chunks(data)
    nodes = document["nodes"]
    removed: list[int] = []
    for name in names:
        found = [index for index, node in enumerate(nodes) if node.get("name") == name]
        if not found:
            raise ValueError(f"no node named {name!r} in the glb")
        if len(found) > 1:
            raise ValueError(f"{len(found)} nodes are named {name!r} (indices {found}): the name does not say which")
        if found[0] in removed:
            raise ValueError(f"the node {name!r} is named twice")
        if found[0] == root_node:
            raise ValueError(f"{name!r} is the root node: it cannot be stripped")
        if "camera" in nodes[found[0]]:
            raise ValueError(f"{name!r} carries the camera: it cannot be stripped")
        removed.append(found[0])
    for holder in nodes + document.get("scenes", []):
        key = "children" if "children" in holder else "nodes"
        if key in holder:
            kept = [child for child in holder[key] if child not in removed]
            if kept:
                holder[key] = kept
            else:
                del holder[key]  # glTF does not allow an empty list
    length = _GLB_HEADER.unpack_from(data)[2]
    chunks, offset = [], _GLB_HEADER.size
    while offset + _CHUNK_HEADER.size <= length:
        size, kind = _CHUNK_HEADER.unpack_from(data, offset)
        payload = data[offset + _CHUNK_HEADER.size:offset + _CHUNK_HEADER.size + size]
        if kind == _JSON_CHUNK:
            payload = json.dumps(document, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
            payload += b" " * (-len(payload) % 4)
        chunks.append(_CHUNK_HEADER.pack(len(payload), kind) + payload)
        offset += _CHUNK_HEADER.size + size
    body = b"".join(chunks)
    return _GLB_HEADER.pack(0x46546C67, 2, _GLB_HEADER.size + len(body)) + body


def strip_package(package: Path, names: list[str], out: Path) -> Path:
    """Writes into the folder `out` (made if missing) a copy of the package whose JSON is `package` (`*.sh3d_render.json`, with the
    `.glb` it names beside it) without the glb nodes `names` (`strip_glb`): the new `.glb` under its own name and the package's JSON
    byte for byte, but for `gltf.sha256`, which is the new file's. Returns the new JSON's path. ValueError when `out` is the
    package's own folder (the source is never written), when the source `.glb` does not match its hash or when `strip_glb` refuses
    a name; nothing is written then."""
    package, out = Path(package), Path(out)
    if out.resolve() == package.resolve().parent:
        raise ValueError(f"{out} is the source package's own folder: strip writes a copy elsewhere")
    raw = package.read_bytes()
    render = json.loads(raw.decode("utf-8"))
    gltf = render["gltf"]
    data = (package.parent / gltf["uri"]).read_bytes()
    if hashlib.sha256(data).hexdigest() != gltf["sha256"]:
        raise ValueError(f"{gltf['uri']} does not match the sha256 in {package.name}")
    stripped = strip_glb(data, names, gltf["rootNode"])
    old, new = gltf["sha256"].encode("ascii"), hashlib.sha256(stripped).hexdigest().encode("ascii")
    if raw.count(old) != 1:
        raise ValueError(f"the hash of the glb is written {raw.count(old)} times in {package.name}, not once")
    out.mkdir(parents=True, exist_ok=True)
    (out / gltf["uri"]).write_bytes(stripped)
    (out / package.name).write_bytes(raw.replace(old, new))
    return out / package.name


# ---- the renders (Windows GPU) ----

def log(message: str) -> None:
    print(f"light_groups: {message}", file=sys.stderr, flush=True)


def render_command(renderer: str, scene: str, preset: str, *, denoise: bool = False, seed: int | None = None,
                   extra: Sequence[str] = ()) -> list[str]:
    """The command of one render, on the GPU, asking for `measure.npz` and the light groups. `denoise` False adds
    `--no-denoise`; True leaves the package's own setting (denoised: its `quality.denoise`). `seed` (None: LuxCore's own) is
    `--seed`. `extra` (more `render` options, e.g. `--sky-light physical`) goes at the end."""
    command = ["cmd.exe", "/c", "call", renderer, "render", scene, "--device", "gpu", "--preset", preset, "--measure",
               "--light-groups"]
    if not denoise:
        command.append("--no-denoise")
    if seed is not None:
        command += ["--seed", str(seed)]
    return command + list(extra)


def wait_for_idle_gpu(poll_s: float = GPU_POLL_S, limit_s: float = GPU_WAIT_LIMIT_S) -> int:
    """Returns the GPU's busy percentage once `nvidia-smi.exe` says it is under `GPU_IDLE_PERCENT`; checks every `poll_s`
    seconds for up to `limit_s` and then raises RuntimeError."""
    waited = 0.0
    while True:
        busy = int(subprocess.run(["nvidia-smi.exe", "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"],
                                  capture_output=True, check=True, text=True, stdin=subprocess.DEVNULL,
                                  cwd="/mnt/c").stdout.split()[0])
        if busy < GPU_IDLE_PERCENT:
            return busy
        if waited >= limit_s:
            raise RuntimeError(f"the GPU stayed busy ({busy} %) for {limit_s:.0f} s")
        log(f"the GPU is {busy} % busy: waiting")
        time.sleep(poll_s)
        waited += poll_s


def slim(folder: Path, keep_final: bool = True, compress: bool = False) -> None:
    """Deletes what a case folder does not keep: the package's scene copy, the EXRs and preview, LuxCore's `lux` folder, and
    (`keep_final` False) `final.png` and `final.npz`. `compress` writes `measure.npz` again with `np.savez_compressed` (the same
    arrays: 97 MB becomes 30 to 45 MB)."""
    for pattern in SLIM_GLOBS:
        for item in folder.glob(pattern):
            item.unlink()
    for name in SLIM_FOLDERS:
        shutil.rmtree(folder / name, ignore_errors=True)
    if not keep_final:
        for name in ("final.png", "final.npz"):
            (folder / name).unlink(missing_ok=True)
    if compress and (folder / "measure.npz").is_file():
        with np.load(folder / "measure.npz") as measure:
            arrays = {key: measure[key] for key in measure.files}
        np.savez_compressed(folder / "measure.tmp.npz", **arrays)
        (folder / "measure.tmp.npz").replace(folder / "measure.npz")


def render_case(source: Path, folder: Path, renderer: str, preset: str, denoise: bool, seed: int | None = None,
                keep_final: bool = True, compress: bool = False, extra: Sequence[str] = ()) -> dict:
    """Copies the package of `source` (every file of its folder but case.json) into `folder`, renders it there on the GPU with
    the light groups (LuxCore's `seed`, when given), writes the `done` event as `folder/done.json` and slims the folder
    (`slim`: `keep_final`, `compress`); returns the event. `extra` goes at the end of the command (`render_command`).
    RuntimeError when the render ends in anything but `done` on the GPU. The renderer's stderr goes to
    `folder/renderer-stderr.log`. The source folder is only read."""
    import compare  # lazy: the report needs none of the Windows helpers
    folder.mkdir(parents=True, exist_ok=True)
    for item in source.parent.iterdir():
        if item.is_file() and item.name != "case.json":
            shutil.copy2(item, folder / item.name)
    scene = compare.windows_path(folder / source.name)
    last, started = None, time.monotonic()
    with (folder / "renderer-stderr.log").open("wb") as stderr:
        process = subprocess.Popen(render_command(renderer, scene, preset, denoise=denoise, seed=seed, extra=extra), cwd="/mnt/c",
                                   stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=stderr)
        try:
            for raw in process.stdout:
                try:
                    event = json.loads(raw.decode("utf-8"))
                except ValueError:
                    continue
                last = event
                if event.get("type") == "status":
                    log(f"  {event.get('phase')} ({time.monotonic() - started:.0f} s)")
            process.wait()
        except BaseException:
            compare.kill_windows_processes(scene)
            process.kill()
            raise
    (folder / "done.json").write_text(json.dumps(last), encoding="utf-8")
    if last is None or last.get("type") != "done":
        raise RuntimeError(f"{folder.name}: the renderer ended with {last or 'no output'} (exit {process.returncode}); "
                           f"stderr in {folder / 'renderer-stderr.log'}")
    if last.get("device") != "gpu":
        raise RuntimeError(f"{folder.name}: rendered on {last.get('device')}, not the GPU: {last.get('notes')}")
    slim(folder, keep_final, compress)
    return last


def render_cases(cases_root: Path, cases: list[str], out: Path, preset: str = "standard", denoise: bool = False,
                 seeds: list[int] | None = None) -> int:
    """Renders `cases` of `cases_root` one at a time into `out/<case>/` (`render_case`), or, with `seeds`, once per seed into
    `out/<case>/seed-<N>/` (the first seed keeps `final.png` and `final.npz`, every `measure.npz` is compressed); 1 when a render
    failed, else 0."""
    import bounce_room  # lazy, as compare is: the Windows helpers
    bounce_room.require_windows_drive(out)
    renderer = bounce_room.installed_renderer()
    failed = 0
    for case in cases:
        package = cases_root / case / PACKAGE
        if not package.is_file():
            log(f"{case}: no {package}")
            failed += 1
            continue
        for number, seed in enumerate(seeds or [None]):
            label = case if seed is None else f"{case} seed {seed}"
            folder = out / case if seed is None else out / case / f"{SEED_FOLDER}{seed}"
            busy = wait_for_idle_gpu()
            log(f"{label}: rendering (GPU {busy} % busy)")
            try:
                done = render_case(package, folder, renderer, preset, denoise, seed, keep_final=number == 0,
                                   compress=seed is not None)
            except (RuntimeError, OSError) as error:
                log(f"{label}: {error}")
                failed += 1
                continue
            log(f"{label}: done, {done.get('samples')} samples on {done.get('deviceName')}, {done.get('times')}")
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    sys.path.insert(0, str(REPO / "plugin" / "tools"))
    sys.path.insert(0, str(REPO / "render-core" / "tools"))
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    render = commands.add_parser("render", help="render cases with --measure --light-groups on the Windows GPU")
    render.add_argument("--cases-root", type=Path, required=True,
                        help="folder of case folders (settings-review packages or a comparison export), WSL or Windows path")
    render.add_argument("--cases", required=True, help="case ids, comma-separated")
    render.add_argument("--out", type=Path, required=True, help="the folder to render into, on a Windows drive")
    render.add_argument("--preset", default="standard")
    render.add_argument("--denoise", action="store_true", help="denoise as the package says (default: no denoise)")
    render.add_argument("--seeds", help="LuxCore seeds, comma-separated: one render of each case per seed, in seed-N folders")
    summary = commands.add_parser("report", help="print the report of a folder of renders")
    summary.add_argument("folder", type=Path)
    summary.add_argument("--boxes", type=Path, required=True)
    summary.add_argument("--without", type=Path, help="the folder of the renders of the stripped packages: adds `shade`")
    strip = commands.add_parser("strip", help="write a copy of a package without some glb nodes")
    strip.add_argument("package", type=Path, help="the package's .sh3d_render.json")
    strip.add_argument("--node", required=True, help="glb node names, comma-separated")
    strip.add_argument("--out", type=Path, required=True, help="the folder to write the copy into (never the package's own)")
    checks = commands.add_parser("check", help="print the light-group check and the sum of renders that have no boxes")
    checks.add_argument("folder", type=Path)
    checks.add_argument("cases", nargs="+")
    args = parser.parse_args(argv)
    if args.command == "check":
        print(json.dumps(check_folder(args.folder, args.cases), indent=1, allow_nan=False))
        return 0
    if args.command == "report":
        print(json.dumps(report_folder(args.folder, args.boxes, args.without), indent=1, allow_nan=False))
        return 0
    if args.command == "strip":
        try:
            written = strip_package(args.package, [name for name in args.node.split(",") if name], args.out)
        except ValueError as error:
            print(f"light_groups: {error}", file=sys.stderr)
            return 2
        print(written)
        return 0
    import bounce_room
    root, out = bounce_room.local_path(str(args.cases_root)), bounce_room.local_path(str(args.out))
    seeds = [int(seed) for seed in args.seeds.split(",") if seed] if args.seeds else None
    return render_cases(root, [c for c in args.cases.split(",") if c], out, args.preset, args.denoise, seeds)


if __name__ == "__main__":
    sys.exit(main())
