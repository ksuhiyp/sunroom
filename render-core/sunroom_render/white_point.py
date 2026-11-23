# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The white point and the incident meter (spec §5.2, §5.3), from LuxCore's raw ALBEDO, DIRECT_DIFFUSE and EMISSION
film outputs.

The white point W is the colour of the light the scene's sources send straight to the visible surfaces: per pixel,
e = S / A (DIRECT_DIFFUSE over ALBEDO, the surface's own colour divided out; direct light has hit no other surface), and
W the mean of e's chromaticities weighted by Y(A) x sqrt(Y(e)), so a shaded pixel adds nothing and a sun patch counts
more without deciding alone (never sum(S) / sum(A), which puts a shaded wall's colour in the denominator only). Only
pixels that are not sky-seen, not unlit, not a lamp face and whose albedo's lowest channel is above `tone.albedoFloor`
count (`light_mask`).

The meter reads the light falling on those surfaces: the log-average of Y(white-balanced radiance) / Y(albedo) over the
same mask, times GREY_CARD, so it is in grey-card units: an 18 % card under the measured light reads it, and the
exposure puts that card on the key (docs/decisions.md, 22 Nov 2026).
"""
from dataclasses import dataclass

import numpy as np

from sunroom_render.colorimetry import REC709_Y, adapt

GREY_CARD = 0.18  # the reflectance the meter is calibrated to: a card of it reads the light's luminance x 0.18
_COVERED = 0.5  # a pixel whose sky or unlit coverage reaches this is a picture, not a lit surface
_TOP_PERCENTILE = 99  # tone.directLightFloor is a share of this percentile of Y(e)
# per-pixel work runs in float32 (a 1024 x 768 preview meters within TH-04/4); only the sums are float64
_Y32 = REC709_Y.astype(np.float32)
_ONES = np.ones(3, dtype=np.float32)


@dataclass(frozen=True)
class Metering:
    """What `meter` measured. `white`: (3,), linear Rec. 709, luminance 1, unadapted, or None when nothing in view
    could be measured; `luminance`: the meter reading in grey-card units, or None; `pixels`: how many pixels the mask
    kept."""
    white: np.ndarray | None
    luminance: float | None
    pixels: int


def light_mask(direct: np.ndarray, albedo: np.ndarray, emission: np.ndarray | None, sky_mask: np.ndarray | None,
               unlit_mask: np.ndarray | None, tunables: dict) -> np.ndarray:
    """(height, width) booleans: the pixels the white point and the meter read. A pixel is kept when S and A are
    finite, its sky and unlit coverage (whichever masks are given) are below 0.5, every EMISSION channel is exactly 0
    (no lamp face) and its albedo's lowest channel is above `tone.albedoFloor` (a luminance floor would let a saturated
    red through, whose blue ratio is noise)."""
    floor = tunables["tone"]["albedoFloor"]
    keep = (albedo[..., 0] > floor) & (albedo[..., 1] > floor) & (albedo[..., 2] > floor)  # NaN is not above it
    keep &= np.isfinite(albedo @ _ONES) & np.isfinite(direct @ _ONES)  # a NaN or infinite channel spoils the sum
    for coverage in (sky_mask, unlit_mask):
        if coverage is not None:
            keep &= coverage < _COVERED  # a NaN coverage is not below: left out
    if emission is not None:
        keep &= (emission[..., 0] == 0) & (emission[..., 1] == 0) & (emission[..., 2] == 0)
    return keep


def _enough(mask: np.ndarray, tunables: dict) -> bool:
    count = np.count_nonzero(mask)
    return count > 0 and count >= tunables["tone"]["meterMinShare"] * mask.size


def estimate_white(direct: np.ndarray, albedo: np.ndarray, mask: np.ndarray, tunables: dict) -> np.ndarray | None:
    """W, float32 (3,), luminance 1, from the masked pixels (see the module docstring); None when the mask holds less
    than `tone.meterMinShare` of the image or no pixel has direct light above `tone.directLightFloor` x the 99th
    percentile of Y(e)."""
    if not _enough(mask, tunables):
        return None
    with np.errstate(divide="ignore", invalid="ignore"):  # outside the mask: replaced by 0 below
        e = np.where(mask[..., None], direct / albedo, np.float32(0))  # the light's colour: the surface's divided out
    ye = e @ _Y32
    measured = mask & np.isfinite(ye)
    if not measured.any():
        return None
    top = np.percentile(ye[measured], _TOP_PERCENTILE)
    lit = measured & (ye > tunables["tone"]["directLightFloor"] * top)
    with np.errstate(divide="ignore", invalid="ignore"):  # outside `lit`: replaced by 0
        # w = Y(A) x sqrt(Y(e)), sub-linear in the light: a sun patch counts more but cannot decide alone; divided by
        # Y(e), it weights e into its chromaticity e / Y(e)
        w = np.where(lit, (albedo @ _Y32) * np.sqrt(ye), np.float32(0))
        per_e = np.where(lit, w / ye, np.float32(0))
    total = w.sum(dtype=np.float64)
    if not total > 0:
        return None
    e = np.where(lit[..., None], e, np.float32(0))  # no NaN or infinity outside `lit` into the sum
    c = per_e.ravel().astype(np.float64) @ e.reshape(-1, 3).astype(np.float64) / total  # mean chromaticity, never sum(S) / sum(A)
    return (c / (c @ REC709_Y)).astype(np.float32)


def meter(direct: np.ndarray, albedo: np.ndarray, emission: np.ndarray | None, radiance: np.ndarray,
          sky_mask: np.ndarray | None, unlit_mask: np.ndarray | None, tunables: dict) -> Metering:
    """The white point and the incident reading of one image. The reading is GREY_CARD x exp(mean(log(max(
    Y(adapt(radiance, W, D)) / Y(albedo), tone.luminanceFloor)))) over the light mask, D = `tone.whiteBalanceDegree`
    (no white point: unadapted), where the radiance is finite; None when the mask holds less than
    `tone.meterMinShare` of the image."""
    mask = light_mask(direct, albedo, emission, sky_mask, unlit_mask, tunables)
    white = estimate_white(direct, albedo, mask, tunables)
    if not _enough(mask, tunables):
        return Metering(white, None, int(np.count_nonzero(mask)))
    tone = tunables["tone"]
    with np.errstate(invalid="ignore", over="ignore"):  # a NaN or infinite radiance is left out below
        light = adapt(radiance.astype(np.float32, copy=False), white, tone["whiteBalanceDegree"]) @ _Y32
    used = mask & np.isfinite(light)
    if not _enough(used, tunables):
        return Metering(white, None, int(np.count_nonzero(mask)))
    ratio = np.maximum(light[used] / (albedo @ _Y32)[used], np.float32(tone["luminanceFloor"]))
    return Metering(white, float(GREY_CARD * np.exp(np.log(ratio).mean(dtype=np.float64))), int(np.count_nonzero(mask)))
