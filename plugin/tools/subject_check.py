# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The subject check of the eye-verdict bank's boxes (AC-41-2; Phase 2 Plan 9 spec §4.1). A box's subject is what the
question asks the viewer to look at. A MEASURED kind is checked here against the case's own layers: the share of the
box's pixels that show it must reach `shareMin`, or the question would ask about something the box does not hold. A
LOOKED kind has no layer to read: `check_bank` lists those boxes whose `seen` is null, for Claude to look at their crops
(`toLook`); `whole-frame` is a LOOKED kind that needs no look, only a box that is the whole image.

The layers are a case folder's `gpu/final.npz` (the image's size and the sky mask), `gpu/measure.npz` (the raw film's
`direct`, `albedo` and `emission`) and its package `gpu/*.sh3d_render.json` (`environment.sun.enabled`: a frame with the
sun off has no sun patch, whatever its `direct` layer shows). Pixels seen through glass (measure.npz's `glass` layer)
are not the room's and do not count for `wall-white` or `sun-patch` (BL-157), unless the box says `"throughGlass": true`:
its question asks about what lies behind the glass, which the eye sees through it (BL-187). A box with x0 < 0 wraps round a panorama's edges as
`look_pages.crop` does (BL-096); a box that does not fit the case's real image fails rather than being clipped."""
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

MEASURED = ("window-view", "lamp-lit", "wall-white", "sun-patch")
LOOKED = ("wall", "floor", "glass", "mirror", "metal", "wood", "fabric", "sheer-curtain", "lamp-unlit", "shade", "plant",
          "brick", "shadow-contact", "ceiling-join", "dark-corner", "whole-frame")
KINDS = MEASURED + LOOKED
GLASS_KINDS = ("wall-white", "sun-patch")  # the measured kinds that leave glass out, and so may take `throughGlass`

SKY = 0.5  # a pixel with sky_mask at least this shows the sky (the same line the look checks draw)
GLASS = 0.5  # a pixel with the glass layer at least this is seen through glass (whitePoint.covered's line, BL-157)
REC709 = np.array([0.2126, 0.7152, 0.0722])  # Rec. 709 luminance weights
CROP_FOLDER = "look/boxes"  # where verdict_page.py writes each box's crop, under the run folder


@dataclass
class Layers:
    """A case's layers: `direct`, `albedo` and `emission` are (height, width, 3) linear float32, `sky_mask` is (height,
    width) or None for a case with no sky layer, `size` is the image's (width, height) and `sun` the package's
    `environment.sun.enabled`; `glass` (height, width) is measure.npz's glass layer (renderer 0.10.0, BL-157) or None.
    The radiance is not kept: nothing here reads it beyond its size."""
    size: tuple[int, int]
    sky_mask: np.ndarray | None
    direct: np.ndarray
    albedo: np.ndarray
    emission: np.ndarray
    sun: bool = True
    glass: np.ndarray | None = None


def load_layers(case_folder: Path) -> Layers:
    """The layers of `case_folder` (`<run>/<case>`): `gpu/final.npz`, `gpu/measure.npz` and the package
    `gpu/*.sh3d_render.json`. A missing file raises FileNotFoundError; two packages, ValueError."""
    gpu = Path(case_folder) / "gpu"
    with np.load(gpu / "final.npz", allow_pickle=False) as final:
        height, width = final["radiance"].shape[:2]
        sky_mask = final["sky_mask"] if "sky_mask" in final.files else None
    with np.load(gpu / "measure.npz", allow_pickle=False) as measure:
        direct, albedo, emission = measure["direct"], measure["albedo"], measure["emission"]
        glass = measure["glass"] if "glass" in measure.files else None
    packages = sorted(gpu.glob("*.sh3d_render.json"))
    if not packages:
        raise FileNotFoundError(f"no *.sh3d_render.json in {gpu}")
    if len(packages) > 1:
        raise ValueError(f"more than one *.sh3d_render.json in {gpu}: {', '.join(path.name for path in packages)}")
    sun = bool(json.loads(packages[0].read_text(encoding="utf-8"))["environment"]["sun"]["enabled"])
    return Layers((width, height), sky_mask, direct, albedo, emission, sun, glass)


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
        return np.zeros(layers.size[::-1], dtype=bool)
    return layers.sky_mask >= SKY


def _glass(layers: Layers) -> np.ndarray:
    """Where the camera sees through glass, over the whole frame (all False without a glass layer): what lies behind
    the glass is not the room's (its sunlit lawn is no sun patch, its white walls no white wall of the room)."""
    if layers.glass is None:
        return np.zeros(layers.size[::-1], dtype=bool)
    return layers.glass >= GLASS


def _sun_threshold(layers: Layers, values: dict) -> float:
    """`sunPatchFactor` times the median direct light over the frame's pixels seen neither as sky nor through glass
    (inf when there are none)."""
    direct = _luma(layers.direct)
    direct = direct[~_sky(layers) & ~_glass(layers) & np.isfinite(direct)]
    return float(values["sunPatchFactor"] * np.median(direct)) if direct.size else float("inf")


def _fits(box, size: tuple[int, int]) -> bool:
    """Whether the box lies inside an image of `size` (width, height): x0 may go left of the edge, down to -width, for a
    panorama's wrap (BL-096), and the box is not empty."""
    width, height = size
    x0, y0, x1, y1 = box
    return -width <= x0 < x1 <= width and 0 <= y0 < y1 <= height


def subject_share(kind: str, layers: Layers, box: list[int], values: dict, through_glass: bool = False) -> float:
    """The share of the box's pixels that show `kind`, 0 to 1 (`values` is the bank's `subjectCheck`). Only a MEASURED
    kind has a measure; a LOOKED one raises ValueError. A box that does not fit the image shows nothing (0.0), it is
    not clipped. `sun-patch` needs the package's sun on and some direct light, so a frame with the sun off has none,
    whatever its `direct` layer shows. `wall-white` and `sun-patch` leave pixels seen through glass out, unless
    `through_glass` (the box's `throughGlass`: its question is about what lies behind the glass, BL-187); the sun
    patch's threshold is the room's either way (`_sun_threshold`)."""
    if kind not in MEASURED:
        raise ValueError(f"{kind!r} is not a measured kind ({', '.join(MEASURED)}): it is looked at, not measured")
    if not _fits(box, layers.size):
        return 0.0
    sky = _part(_sky(layers), box)
    room = np.ones_like(sky) if through_glass else ~_part(_glass(layers), box)  # the pixels that may count
    if kind == "window-view":
        return _share(sky)
    if kind == "lamp-lit":
        return _share((_luma(_part(layers.emission, box)) > 0) & ~sky)
    if kind == "wall-white":
        albedo = _part(layers.albedo, box)
        white = ((_luma(albedo) >= values["whiteAlbedoMin"])
                 & (albedo.max(axis=-1) - albedo.min(axis=-1) <= values["whiteChromaMax"]))
        return _share(white & ~sky & room)
    if not layers.sun:
        return 0.0
    direct = _luma(_part(layers.direct, box))
    return _share((direct > 0) & (direct >= _sun_threshold(layers, values)) & room)


def _whole_frame_share(layers: Layers, box) -> float:
    """How far the box is the whole image: its overlap with the frame over their union (1.0 only for [0, 0, W, H])."""
    width, height = layers.size
    x0, y0, x1, y1 = box
    inside = max(0, min(x1, width) - max(x0, 0)) * max(0, min(y1, height) - max(y0, 0))
    union = width * height + (x1 - x0) * (y1 - y0) - inside
    return inside / union if union > 0 else 0.0


def _boxes(picture: dict):
    """(question id, case, box entry, is beside) of every box of a picture, in bank order: a question's own boxes on the
    picture's case, then those of its `beside` on the beside case."""
    for question in picture.get("questions") or []:
        for entry in question.get("boxes") or []:
            yield question["id"], picture["case"], entry, False
        beside = question.get("beside")
        if isinstance(beside, dict):
            for entry in beside.get("boxes") or []:
                yield question["id"], beside["case"], entry, True


def check_bank(bank: dict, run: Path) -> dict:
    """Measures every MEASURED box of `bank` on the layers of its case in the run folder `run`. `failed` lists each box
    whose share is below `subjectCheck.shareMin`, a box that does not fit the case's real image (share 0.0 and
    `"reason": "outside the image"`), and each `whole-frame` box that is not the whole image (its share is how much it
    overlaps the frame), each with `beside`, true for a box of a question's `beside`. `toLook` lists every other LOOKED
    box whose `seen` is null, with the crop `verdict_page.py` writes for it (relative to `run`:
    `look/boxes/<question>-<label>.png`, and for a `beside` box `look/boxes/<question>-beside-<label>.png`, so it never
    meets a box of the question's own with the same label). Both lists are in bank order. Boxes are measured case by
    case: a case's layers are read once, only when a box needs them, and only one case's are in memory at a time."""
    run = Path(run)
    values = bank["subjectCheck"]
    items = [item for picture in bank.get("pictures") or [] for item in _boxes(picture)]
    needing: dict[str, list[int]] = {}  # case -> the items that need its layers, by index
    for index, (_, case, entry, _) in enumerate(items):
        if entry["subject"] in MEASURED or entry["subject"] == "whole-frame":
            needing.setdefault(case, []).append(index)
    outcome: dict[int, dict] = {}  # item index -> the `failed` entry, for a box that fails
    for case, indices in needing.items():
        layers = load_layers(run / case)
        for index in indices:
            question, _, entry, is_beside = items[index]
            kind = entry["subject"]
            where = {"question": question, "label": entry["label"], "subject": kind}
            fits = _fits(entry["box"], layers.size)
            if kind == "whole-frame":
                share = _whole_frame_share(layers, entry["box"])
                failing = share < 1.0
            else:
                share = subject_share(kind, layers, entry["box"], values, bool(entry.get("throughGlass", False)))
                failing = share < values["shareMin"]
            if failing:
                outcome[index] = {**where, "share": share, **({} if fits else {"reason": "outside the image"}),
                                  "beside": is_beside}
        del layers  # before the next case is read
    failed, to_look = [], []
    for index, (question, _, entry, is_beside) in enumerate(items):
        if index in outcome:
            failed.append(outcome[index])
        elif entry["subject"] in LOOKED and entry["subject"] != "whole-frame" and entry.get("seen") is None:
            stem = f"{question}-beside-{entry['label']}" if is_beside else f"{question}-{entry['label']}"
            to_look.append({"question": question, "label": entry["label"], "subject": entry["subject"],
                            "crop": f"{CROP_FOLDER}/{stem}.png"})
    return {"failed": failed, "toLook": to_look}
