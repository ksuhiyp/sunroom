# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""CIEDE2000 and the visible share of two renders (BL-135, the settings review).

`ciede2000` is the renderer's own `colorimetry.delta_e2000` (CIE 142-2001, k_L = k_C = k_H = 1, numpy only, pinned by
Sharma, Wu and Dalal's Table 1 in `render-core/tests/test_colorimetry.py` and, all 34 pairs, in `test_delta_e.py`), not a
second copy of it. `visible_share` is the share of pixels of two same-sized 8-bit sRGB PNGs whose difference is above a
threshold: how much of a picture a setting's change moves enough to be seen. The default threshold, 3.0, is the
brief's; the review's own bar for "visible" is set where the settings ledger uses it."""
from pathlib import Path

import numpy as np
from PIL import Image

import compare
from sunroom_render import colorimetry


def ciede2000(lab1: np.ndarray, lab2: np.ndarray) -> np.ndarray:
    """The CIEDE2000 difference of CIELAB colours (..., 3) and (..., 3): an array of the shape (...,)."""
    return colorimetry.delta_e2000(lab1, lab2)


def lab_of_png(path: Path) -> np.ndarray:
    """The CIELAB (D65) of an 8-bit sRGB PNG, (height, width, 3); an alpha channel is dropped, not composited."""
    with Image.open(path) as image:
        rgb8 = np.asarray(image.convert("RGB"))
    return colorimetry.lab_from_rgb(compare.lin(rgb8))


def visible_share(png_a: Path, png_b: Path, threshold: float = 3.0) -> float:
    """The share of pixels, 0 to 1, whose CIEDE2000 difference between the two PNGs is above `threshold`.
    `ValueError` when the two images are not the same size."""
    lab_a, lab_b = lab_of_png(png_a), lab_of_png(png_b)
    if lab_a.shape != lab_b.shape:
        raise ValueError(f"the images differ in size: {png_a} is {lab_a.shape[1]} x {lab_a.shape[0]}, "
                         f"{png_b} is {lab_b.shape[1]} x {lab_b.shape[0]}")
    return float(np.mean(ciede2000(lab_a, lab_b) > threshold))
