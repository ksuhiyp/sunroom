# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Toning: a job's linear image to the 8-bit sRGB image people see, in one place for previews, final.png and re-tones
(docs/scene-contract.md section 13). LuxCore only renders linear images; nothing here touches it.

`display` scales the radiance by 2^(auto_EV + exposure_EV) for the package's `imagePipeline.tonemap` `auto`, and by
2^exposure_EV for `filmic` and `linear`; then applies the filmic curve (`auto`, `filmic`) or a clip to [0, 1]
(`linear`), then the sRGB encoding, and rounds to 8 bits. The automatic exposure follows the image only partly:

    k = key / (L̄^a · L_ref^(1 − a)),    auto_EV = log2(k)

where L̄ is the log-average Rec. 709 luminance of the image, exp(mean(log(max(Y, luminanceFloor)))), over the pixels
not excluded (those the unlit materials cover by half or more), `a` the adaptation (1: every image as bright as the key,
a night render as bright as a day one; 0: one fixed exposure for all) and L_ref the reference luminance (the L̄ of a
typical day home). The four values are `tone` in config/tunables.json.

Unlit materials (T11, AC-15-3) take no part in any of it. The image carries two more layers for them, their coverage m
of each pixel and their own colour c. At a pixel they cover in part the film's radiance is already (1 - m) x the
background (they add almost nothing of their own), so the background is toned un-weighted, from radiance / (1 - m)
(R21: weighted twice, an m = 0.5 edge came out 8 to 10 levels too dark); after the exposure, the curve and the sRGB
encoding, the pixel is (1 - m) x the toned background + m x sRGB(clip(c, 0, 1)): the colour as SH3D has it, at every
exposure. At m = 0 and m = 1 that changes nothing: the pixel as it is, or the colour.
"""
import math

import numpy as np

from sunroom_render.linear_image import LinearImage

TONEMAPS = ("auto", "filmic", "linear")  # imagePipeline.tonemap (schema)
_REC709 = np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)  # luminance of linear Rec. 709 (sRGB) primaries
_SRGB_KNEE = 0.0031308  # IEC 61966-2-1: the curve is linear below this


def luminance(radiance: np.ndarray) -> np.ndarray:
    """Rec. 709 luminance Y of (..., 3) linear RGB."""
    return radiance @ _REC709


def log_average_luminance(radiance: np.ndarray, tunables: dict, exclude: np.ndarray | None = None) -> float:
    """L̄ of the automatic exposure: exp(mean(log(max(Y, tone.luminanceFloor)))) over the pixels whose `exclude` value
    is below 0.5 (all of them when `exclude` is None) and whose luminance is finite (a NaN or infinite pixel says
    nothing about the image's light). NaN when no pixel is left."""
    y = luminance(radiance)
    keep = np.isfinite(y)
    if exclude is not None:
        keep &= np.asarray(exclude) < 0.5
    if not keep.all():
        y = y[keep]
    if y.size == 0:
        return math.nan
    logs = np.log(np.maximum(y, np.float32(tunables["tone"]["luminanceFloor"])))
    return float(np.exp(np.mean(logs, dtype=np.float64)))


def auto_ev(radiance: np.ndarray, tunables: dict, exclude: np.ndarray | None = None) -> float:
    """log2 of the automatic exposure's scale k (module docstring). An image with nothing to measure (every pixel
    excluded or not finite) gets L̄ = L_ref, so the result is always a finite number."""
    tone = tunables["tone"]
    reference = tone["referenceLuminance"]
    average = log_average_luminance(radiance, tunables, exclude)
    if not math.isfinite(average):
        average = reference
    a = tone["adaptation"]
    return math.log2(tone["key"]) - a * math.log2(average) - (1 - a) * math.log2(reference)


def filmic(x):
    """Narkowicz's fit of the ACES filmic curve (2015), per channel, clipped to [0, 1]. A negative value (OIDN can
    leave a little) is black: the fit itself would turn a large negative value white."""
    x = np.maximum(x, 0)
    return np.clip((x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14), 0, 1)


def srgb_encode(x):
    """The sRGB transfer curve (IEC 61966-2-1) of linear values in [0, 1]."""
    return np.where(x <= _SRGB_KNEE, 12.92 * x, 1.055 * np.power(np.maximum(x, _SRGB_KNEE), 1 / 2.4) - 0.055)


def display(image: LinearImage, exposure_ev: float, tunables: dict) -> tuple[np.ndarray, float]:
    """`image` toned for display: (8-bit sRGB, (height, width, 3), top row first; the automatic EV used, 0.0 unless
    the tonemap is `auto`). `exposure_ev` is the brightness offset on top of the automatic exposure for `auto`, and
    the whole exposure for `filmic` and `linear`. A pixel that is NaN or infinite is toned as 0 (black), so the 8-bit
    values are always defined. Unlit pixels are put back as the module docstring says (their background un-weighted
    first, then blended)."""
    if image.tonemap not in TONEMAPS:
        raise ValueError(f"unknown tonemap {image.tonemap!r}")
    auto = auto_ev(image.radiance, tunables, image.unlit_mask) if image.tonemap == "auto" else 0.0
    scaled = image.radiance * np.float32(2.0 ** (auto + exposure_ev))
    np.nan_to_num(scaled, copy=False, nan=0.0, posinf=0.0, neginf=0.0)
    unlit = image.unlit_mask is not None and image.unlit_colour is not None
    coverage = np.clip(image.unlit_mask, 0, 1) if unlit else None  # a NaN stays NaN: it covers nothing below
    if unlit:
        _unweight_background(scaled, coverage)
    curved = np.clip(scaled, 0, 1) if image.tonemap == "linear" else filmic(scaled)
    encoded = srgb_encode(curved) * 255
    if unlit:
        _put_back_unlit(encoded, coverage, image.unlit_colour)
    return (encoded + 0.5).astype(np.uint8), auto


def _unweight_background(scaled: np.ndarray, coverage: np.ndarray) -> None:
    """Divides `scaled` (the exposed radiance, changed in place) by 1 - m at the pixels the unlit materials cover in part
    (0 < m < 1): there the film holds (1 - m) x the background, and the background is what gets toned. Not at m = 0
    (nothing to undo) or m = 1 (the background has no weight, and 1 - m is 0). `coverage` is m in [0, 1] or NaN."""
    partly = (coverage > 0) & (coverage < 1)
    if partly.any():
        scaled[partly] /= (1 - coverage[partly])[:, None]


def _put_back_unlit(encoded: np.ndarray, coverage: np.ndarray, colour: np.ndarray) -> None:
    """Blends the unlit materials' own colour into `encoded` (sRGB x 255, float, changed in place) by their coverage m
    (in [0, 1] or NaN): (1 - m) x the pixel + m x sRGB(clip(colour, 0, 1)) x 255. Only the covered pixels are touched (a
    few of the image), so it costs little at full size; a colour that is NaN or infinite is black, and a coverage that is
    NaN covers nothing."""
    covered = coverage > 0
    if not covered.any():
        return
    weight = coverage[covered][:, None]
    own = np.nan_to_num(colour[covered], nan=0.0, posinf=0.0, neginf=0.0)
    encoded[covered] = (1 - weight) * encoded[covered] + weight * (srgb_encode(np.clip(own, 0, 1)) * 255)
