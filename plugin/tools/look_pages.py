# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The look pages (UC-41, AC-41-1, AC-41-2; spec §5.6): rule pages, a teaching page and the AgX-vs-PBR-Neutral round,
built from a comparison run folder (plugin/tools/compare.py) so that Suhayb judges the GPU image against the rules of
docs/look-rules.md, with SunFlow and YafaRay beside it for comparison only.

Every GPU column is re-toned from the same render, `<run>/<case>/gpu/final.npz` (no re-render):

- **GPU new**: `auto` as the renderer ships it (white balance, the incident meter, AgX);
- **GPU today**: GPU Photo 0.3.0's look, the `filmic` curve at today's reflected automatic exposure, unbalanced. The
  `filmic` tonemap applies no automatic exposure, so the tool computes it with TODAY_TONE, the tone block frozen here
  because it leaves config/tunables.json with Plan 3; without it the column is a white frame;
- **PBR Neutral**: `auto` with the Khronos curve, shown on the colour rules; for the curve round, exposed so that scene
  mid-grey lands on AgX's code (tone.neutral_matching_ev), since the brighter image tends to win an A/B;
- **GPU new at D = 0**: `auto` without white balance, for CW5 and LuxCore's warm turbidity-6 sun, which white balance
  would hide.

The pages' toggle shows each column at its automatic exposure (as GPU Photo shows it) or at one fixed exposure that
matches SunFlow's mean (compare.matched_ev; comparison only). Crops come from look_crops.json.
"""
import json
import random
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np

from sunroom_render import tone
from sunroom_render.linear_image import LinearImage

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compare  # noqa: E402

# Today's tone block (config/tunables.json before Plan 3: the look fixes' fix wave), frozen for the GPU today column
TODAY_TONE = {"key": 0.1275, "adaptation": 0.82, "referenceLuminance": 208.13, "luminanceFloor": 0.0001}
COLUMNS = ("new", "today", "neutral", "unbalanced")  # the re-toned GPU columns
CURVE_ROUND_RULES = ("CW7", "CW8", "TM3", "EX2")  # the colour rules the curve round's crops come from (spec §5.4)
CURVE_ROUND_MAX = 8  # crops in the curve round
CROP_SCALE = 2  # crops are shown at twice their size, nearest neighbour (pixels stay pixels)


def _auto(image: LinearImage) -> LinearImage:
    return image if image.tonemap == "auto" else replace(image, tonemap="auto")


def _unbalanced(tunables: dict) -> dict:
    return {**tunables, "tone": {**tunables["tone"], "whiteBalanceDegree": 0.0}}


def today_image(image: LinearImage, tunables: dict) -> np.ndarray:
    """GPU Photo 0.3.0's look of `image`: filmic at today's reflected automatic exposure (TODAY_TONE), unbalanced,
    dithered as every image now is."""
    ev = tone.auto_ev(image.radiance, {"tone": TODAY_TONE}, tone.left_out(image))
    return tone.display(replace(image, tonemap="filmic"), ev, tunables)[0]


def new_image(image: LinearImage, tunables: dict) -> np.ndarray:
    """`image` as the renderer ships it: `auto` with white balance, the incident meter and AgX."""
    return tone.display(_auto(image), 0.0, tunables)[0]


def neutral_image(image: LinearImage, tunables: dict, matched: bool) -> np.ndarray:
    """`auto` with PBR Neutral; `matched` adds tone.neutral_matching_ev, so mid-grey reads as under AgX."""
    return tone.display(_auto(image), tone.neutral_matching_ev() if matched else 0.0, tunables, curve="neutral")[0]


def unbalanced_image(image: LinearImage, tunables: dict) -> np.ndarray:
    """`auto` at white balance degree 0: the light's own colour, for CW5 and LuxCore's sun colour."""
    return tone.display(_auto(image), 0.0, _unbalanced(tunables))[0]


def matched_image(image: LinearImage, tunables: dict, column: str, ev: float) -> np.ndarray:
    """`column` (one of COLUMNS) of `image` with its automatic EV replaced by `ev`: the radiance scaled by 2^ev whatever
    the column's own exposure. For the toggle, `ev` is compare.matched_ev against SunFlow's mean (comparison only)."""
    if column == "today":
        return tone.display(replace(image, tonemap="filmic"), ev, tunables)[0]
    if column not in COLUMNS:
        raise ValueError(f"unknown column {column!r}")
    own = _unbalanced(tunables) if column == "unbalanced" else tunables
    curve = "neutral" if column == "neutral" else None
    auto = tone.display(_auto(image), 0.0, own, curve=curve)[1]
    return tone.display(_auto(image), ev - auto, own, curve=curve)[0]


def column_image(image: LinearImage, tunables: dict, column: str) -> np.ndarray:
    """`column` of `image` at its own automatic exposure (the curve round's Neutral is matched to AgX's mid-grey)."""
    if column == "new":
        return new_image(image, tunables)
    if column == "today":
        return today_image(image, tunables)
    if column == "neutral":
        return neutral_image(image, tunables, matched=False)
    if column == "unbalanced":
        return unbalanced_image(image, tunables)
    raise ValueError(f"unknown column {column!r}")


def crop(rgb8: np.ndarray, box, scale: int = CROP_SCALE) -> np.ndarray:
    """The (x0, y0, x1, y1) box of an 8-bit image, enlarged `scale` times by repeating pixels (nearest neighbour)."""
    x0, y0, x1, y1 = box
    return rgb8[y0:y1, x0:x1].repeat(scale, axis=0).repeat(scale, axis=1)


def curve_pairs(crop_ids: list[str], seed: int) -> tuple[list[tuple[str, str, str]], dict]:
    """The curve round's pairs: for each crop, (id, left, right) with AgX and Neutral on the two sides, half of the
    crops each way, in an order a seeded generator shuffles (so the same seed gives the same round, and both orders
    occur whenever there are two crops or more). The key says, per crop, which side is AgX: `left` or `right`."""
    sides = ["left"] * (len(crop_ids) // 2) + ["right"] * (len(crop_ids) - len(crop_ids) // 2)
    random.Random(seed).shuffle(sides)
    pairs, key = [], {}
    for crop_id, side in zip(crop_ids, sides):
        pairs.append((crop_id, "agx", "neutral") if side == "left" else (crop_id, "neutral", "agx"))
        key[crop_id] = side
    return pairs, key


def load_crops(path: Path) -> dict:
    """look_crops.json: {"crops": [{"id", "case", "box": [x0, y0, x1, y1], "rules", "curveRound", "teach": [{"rule",
    "column", "verdict", "caption"}]}]} (boxes in the 1024 x 768 comparison images)."""
    return json.loads(Path(path).read_text(encoding="utf-8"))
