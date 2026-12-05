# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The subject check of the eye-verdict bank's boxes (AC-41-2; Phase 2 Plan 9 spec §4.1). A box's subject is what the
question asks the viewer to look at. A MEASURED kind is checked here against the case's own layers: the share of the
box's pixels that show it must reach `shareMin`, or the question would ask about something the box does not hold. A
LOOKED kind has no layer to read: `check_bank` lists those boxes whose `seen` is null, for Claude to look at their crops
(`toLook`); `whole-frame` is a LOOKED kind that needs no look, only a box that is the whole image.

The layers are a case folder's `gpu/final.npz` (radiance and the sky mask) and `gpu/measure.npz` (the raw film's `direct`,
`albedo` and `emission`). A box with x0 < 0 wraps round a panorama's edges as `look_pages.crop` does (BL-096)."""
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from sunroom_render.linear_image import LinearImage

MEASURED = ("window-view", "lamp-lit", "wall-white", "sun-patch")
LOOKED = ("wall", "floor", "glass", "mirror", "metal", "wood", "fabric", "sheer-curtain", "lamp-unlit", "shade", "plant",
          "brick", "shadow-contact", "ceiling-join", "dark-corner", "whole-frame")
KINDS = MEASURED + LOOKED

SKY = 0.5  # a pixel with sky_mask at least this shows the sky (the same line the look checks draw)
REC709 = np.array([0.2126, 0.7152, 0.0722])  # Rec. 709 luminance weights
CROP_FOLDER = "look/boxes"  # where verdict_page.py writes each box's crop, under the run folder


@dataclass
class Layers:
    """A case's layers, each (height, width[, 3]) linear float32; `sky_mask` is None for a case with no sky layer."""
    radiance: np.ndarray
    sky_mask: np.ndarray | None
    direct: np.ndarray
    albedo: np.ndarray
    emission: np.ndarray


def load_layers(case_folder: Path) -> Layers:
    """The layers of `case_folder` (`<run>/<case>`): `gpu/final.npz` and `gpu/measure.npz`."""
    gpu = Path(case_folder) / "gpu"
    image = LinearImage.load(gpu / "final.npz")
    with np.load(gpu / "measure.npz", allow_pickle=False) as measure:
        return Layers(image.radiance, image.sky_mask, measure["direct"], measure["albedo"], measure["emission"])


def _luma(rgb: np.ndarray) -> np.ndarray:
    return rgb @ REC709


def _part(layer: np.ndarray, box) -> np.ndarray:
    """The (x0, y0, x1, y1) box of a layer; with x0 < 0 the columns x0 … -1 from the right edge, then 0 … x1."""
    x0, y0, x1, y1 = (int(value) for value in box)
    if x0 < 0:
        return np.concatenate([layer[y0:y1, x0:], layer[y0:y1, :x1]], axis=1)
    return layer[y0:y1, x0:x1]


def _share(shows: np.ndarray) -> float:
    return float(shows.mean()) if shows.size else 0.0


def _sky(layers: Layers) -> np.ndarray:
    """Where the camera sees the sky, over the whole frame (all False without a sky layer)."""
    if layers.sky_mask is None:
        return np.zeros(layers.radiance.shape[:2], dtype=bool)
    return layers.sky_mask >= SKY


def _sun_threshold(layers: Layers, values: dict) -> float:
    """`sunPatchFactor` times the median direct light over the frame's non-sky pixels (inf when there are none)."""
    direct = _luma(layers.direct)
    direct = direct[~_sky(layers) & np.isfinite(direct)]
    return float(values["sunPatchFactor"] * np.median(direct)) if direct.size else float("inf")


def subject_share(kind: str, layers: Layers, box: list[int], values: dict) -> float:
    """The share of the box's pixels that show `kind`, 0 to 1 (`values` is the bank's `subjectCheck`). Only a MEASURED
    kind has a measure; a LOOKED one raises ValueError. `sun-patch` also needs some direct light (a frame with none,
    a night render, has no patch, whatever its median)."""
    if kind not in MEASURED:
        raise ValueError(f"{kind!r} is not a measured kind ({', '.join(MEASURED)}): it is looked at, not measured")
    sky = _part(_sky(layers), box)
    if kind == "window-view":
        return _share(sky)
    if kind == "lamp-lit":
        return _share((_luma(_part(layers.emission, box)) > 0) & ~sky)
    if kind == "wall-white":
        albedo = _part(layers.albedo, box)
        white = ((_luma(albedo) >= values["whiteAlbedoMin"])
                 & (albedo.max(axis=-1) - albedo.min(axis=-1) <= values["whiteChromaMax"]))
        return _share(white & ~sky)
    direct = _luma(_part(layers.direct, box))
    return _share((direct > 0) & (direct >= _sun_threshold(layers, values)))


def _whole_frame_share(layers: Layers, box) -> float:
    """How far the box is the whole image: its overlap with the frame over their union (1.0 only for [0, 0, W, H])."""
    height, width = layers.radiance.shape[:2]
    x0, y0, x1, y1 = box
    inside = max(0, min(x1, width) - max(x0, 0)) * max(0, min(y1, height) - max(y0, 0))
    union = width * height + (x1 - x0) * (y1 - y0) - inside
    return inside / union if union > 0 else 0.0


def _boxes(question: dict):
    """(case, box entry, is beside) of every box a question holds: its own on the picture's case (case None), those of
    `beside` on its own case."""
    for entry in question.get("boxes") or []:
        yield None, entry, False
    beside = question.get("beside")
    if isinstance(beside, dict):
        for entry in beside.get("boxes") or []:
            yield beside.get("case"), entry, True


def check_bank(bank: dict, run: Path) -> dict:
    """Measures every MEASURED box of `bank` on the layers of its case in the run folder `run`. `failed` lists each box
    whose share is below `subjectCheck.shareMin`, and each `whole-frame` box that is not the whole image (its share is
    how much it overlaps the frame); `toLook` lists every other LOOKED box whose `seen` is null, with the crop
    `verdict_page.py` writes for it (relative to `run`: `look/boxes/<question>-<label>.png`, and for a `beside` box
    `look/boxes/<question>-beside-<label>.png`, so it never meets a box of the question's own with the same label).
    A case's layers are read once, and only when a box needs them."""
    run = Path(run)
    values = bank["subjectCheck"]
    cache: dict[str, Layers] = {}

    def layers_of(case: str) -> Layers:
        if case not in cache:
            cache[case] = load_layers(run / case)
        return cache[case]

    failed, to_look = [], []
    for picture in bank.get("pictures") or []:
        for question in picture.get("questions") or []:
            for case, entry, is_beside in _boxes(question):
                kind, label = entry["subject"], entry["label"]
                where = {"question": question["id"], "label": label, "subject": kind}
                if kind in MEASURED:
                    share = subject_share(kind, layers_of(case or picture["case"]), entry["box"], values)
                    if share < values["shareMin"]:
                        failed.append({**where, "share": share})
                elif kind == "whole-frame":
                    share = _whole_frame_share(layers_of(case or picture["case"]), entry["box"])
                    if share < 1.0:
                        failed.append({**where, "share": share})
                elif entry.get("seen") is None:
                    stem = f"{question['id']}-beside-{label}" if is_beside else f"{question['id']}-{label}"
                    to_look.append({**where, "crop": f"{CROP_FOLDER}/{stem}.png"})
    return {"failed": failed, "toLook": to_look}
