# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The white point and the incident meter (spec §5.2, §5.3), from LuxCore's raw ALBEDO, DIRECT_DIFFUSE and EMISSION
film outputs, and by day INDIRECT_DIFFUSE (Plan 4 spec §5.5).

The direct white point W_d is the colour of the light the scene's sources send straight to the visible surfaces: per
pixel, e = S / A (DIRECT_DIFFUSE over ALBEDO, the surface's own colour divided out; direct light has hit no other
surface), and W_d the mean of e's chromaticities weighted by Y(A) x sqrt(Y(e)), so a shaded pixel adds nothing and a
sun patch counts more without deciding alone (never sum(S) / sum(A), which puts a shaded wall's colour in the
denominator only). Only pixels that are not sky-seen, not unlit, not a lamp face and whose albedo's lowest channel is
above `tone.albedoFloor` count (`light_mask`).

By day the picture is balanced to the light that lights the room (Suhayb, 8 Dec 2026; BL-158): W = W_t, the same
weighted mean of t = (DIRECT_DIFFUSE + INDIRECT_DIFFUSE) / A over the near-neutral pixels (`neutral_mask`;
`total_light_region`), the white point of all the light on the visible surfaces, direct and bounced. It is computed
whether or not there is direct light to measure W_d on, so a room lit only by bounce is balanced too; W_d is the
fallback when W_t cannot be measured. This is adaptation, not a correction of the light: a green lawn's bounce is
balanced away by the degree D, not removed. With `whitePoint.dayFollowsTotal` false the 24 Nov rule applies instead
(`sky_bounce_white`): W moves from W_d only toward a higher correlated colour temperature, keeping W_d's Duv, only
while W_t's Duv is near W_d's, and at most `tone.skyBounceMoveMax` in CIE 1960 uv. At night W = W_d exactly: the
lamps keep their author's colour.

The meter reads the light falling on those surfaces: the log-average of Y(white-balanced radiance) / Y(albedo) over the
same mask, white-balanced to the final W, times GREY_CARD, so it is in grey-card units: an 18 % card under the measured
light reads it, and the exposure puts that card on the key (docs/decisions.md, 22 Nov 2026).
"""
from dataclasses import dataclass

import numpy as np

from sunroom_render.colorimetry import REC709_Y, adapt, cct_duv, delta_uv, white_at

GREY_CARD = 0.18  # the reflectance the meter is calibrated to: a card of it reads the light's luminance x 0.18
# `whitePoint` of config/tunables.json: `covered` (0.5), a pixel whose sky or unlit coverage reaches this is a picture, not
# a lit surface; `topPercentile` (99), tone.directLightFloor is a share of this percentile of Y(e); `fade` (2), the sky
# bounce's CCT gain fades from full at tone.skyBounceDuvMax off W_d's Duv to none at `fade` times it
_CAP_MIRED_TOLERANCE = 1e-3  # the cap's search along W's path stops when its bracket is this narrow, in mired
# per-pixel work runs in float32 (a 1024 x 768 preview meters within TH-04/4); only the sums are float64
_Y32 = REC709_Y.astype(np.float32)
_ONES = np.ones(3, dtype=np.float32)


@dataclass(frozen=True)
class Metering:
    """What `meter` measured. `white`: (3,), linear Rec. 709, luminance 1, unadapted, or None when nothing in view
    could be measured; `luminance`: the meter reading in grey-card units, or None; `pixels`: how many pixels the mask
    kept; `white_direct`: W_d, the white point of the direct light alone (for tools; `white` when no bounce moved
    it)."""
    white: np.ndarray | None
    luminance: float | None
    pixels: int
    white_direct: np.ndarray | None = None


def light_mask(direct: np.ndarray, albedo: np.ndarray, emission: np.ndarray | None, sky_mask: np.ndarray | None,
               unlit_mask: np.ndarray | None, tunables: dict, *, glass_mask: np.ndarray | None = None) -> np.ndarray:
    """(height, width) booleans: the pixels the white point and the meter read. A pixel is kept when S and A are
    finite, its sky, unlit and glass coverage (whichever masks are given) are below `whitePoint.covered`, every EMISSION
    channel is exactly 0 (no lamp face) and its albedo's lowest channel is above `tone.albedoFloor` (a luminance floor
    would let a saturated red through, whose blue ratio is noise). A surface seen through glass (`glass_mask`, BL-157)
    is left out because LuxCore's ALBEDO there blends it with the room reflected in the glass, so S / A is not the
    light's colour; whether the caller passes it is the caller's switch (`meter`)."""
    floor = tunables["tone"]["albedoFloor"]
    covered = tunables["whitePoint"]["covered"]
    keep = (albedo[..., 0] > floor) & (albedo[..., 1] > floor) & (albedo[..., 2] > floor)  # NaN is not above it
    keep &= np.isfinite(albedo @ _ONES) & np.isfinite(direct @ _ONES)  # a NaN or infinite channel spoils the sum
    for coverage in (sky_mask, unlit_mask, glass_mask):
        if coverage is not None:
            keep &= coverage < covered  # a NaN coverage is not below: left out
    if emission is not None:
        keep &= (emission[..., 0] == 0) & (emission[..., 1] == 0) & (emission[..., 2] == 0)
    return keep


def neutral_mask(albedo: np.ndarray, mask: np.ndarray, tunables: dict) -> np.ndarray:
    """(height, width) booleans: the pixels of `mask` whose albedo is near-neutral, its highest channel over its lowest
    at most `tone.neutralAlbedoRatioMax` (a NaN or a zero lowest channel is not)."""
    low = np.minimum(np.minimum(albedo[..., 0], albedo[..., 1]), albedo[..., 2])
    high = np.maximum(np.maximum(albedo[..., 0], albedo[..., 1]), albedo[..., 2])
    return mask & (low > 0) & (high <= tunables["tone"]["neutralAlbedoRatioMax"] * low)


def _enough(mask: np.ndarray, tunables: dict) -> bool:
    count = np.count_nonzero(mask)
    return count > 0 and count >= tunables["tone"]["meterMinShare"] * mask.size


def _lit(light: np.ndarray, albedo: np.ndarray, mask: np.ndarray,
         tunables: dict) -> tuple[np.ndarray, np.ndarray, np.ndarray] | None:
    """(e, Y(e), lit) for estimate_white, e = light / albedo on the masked pixels (0 elsewhere) and `lit` the pixels W
    is weighted over: masked, Y(e) finite and above `tone.directLightFloor` x the `whitePoint.topPercentile` percentile of
    Y(e). None when the mask holds less than `tone.meterMinShare` of the image or no masked pixel is finite."""
    if not _enough(mask, tunables):
        return None
    with np.errstate(divide="ignore", invalid="ignore"):  # outside the mask: replaced by 0 below
        e = np.where(mask[..., None], light / albedo, np.float32(0))  # the light's colour: the surface's divided out
    ye = e @ _Y32
    measured = mask & np.isfinite(ye)
    if not measured.any():
        return None
    top = np.percentile(ye[measured], tunables["whitePoint"]["topPercentile"])
    return e, ye, measured & (ye > tunables["tone"]["directLightFloor"] * top)


def estimate_white(light: np.ndarray, albedo: np.ndarray, mask: np.ndarray, tunables: dict) -> np.ndarray | None:
    """W, float32 (3,), luminance 1, of `light` (DIRECT_DIFFUSE for W_d, the total light for W_t) over the masked
    pixels (see the module docstring); None when the mask holds less than `tone.meterMinShare` of the image or no pixel
    has light above `tone.directLightFloor` x the `whitePoint.topPercentile` percentile of Y(e)."""
    found = _lit(light, albedo, mask, tunables)
    if found is None:
        return None
    e, ye, lit = found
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


def _total_light(direct: np.ndarray, indirect: np.ndarray, albedo: np.ndarray, mask: np.ndarray,
                 tunables: dict) -> tuple[np.ndarray, np.ndarray]:
    """The total light t = direct + indirect, and the pixels of `mask` W_t is measured on before the lit floor:
    near-neutral, with a finite indirect light."""
    with np.errstate(invalid="ignore", over="ignore"):  # a NaN or infinite indirect pixel is left out
        total = direct + indirect
    return total, neutral_mask(albedo, mask & np.isfinite(indirect @ _ONES), tunables)


def total_light_region(direct: np.ndarray, indirect: np.ndarray, albedo: np.ndarray, emission: np.ndarray | None,
                       sky_mask: np.ndarray | None, unlit_mask: np.ndarray | None, tunables: dict, *,
                       glass_mask: np.ndarray | None = None) -> np.ndarray:
    """(height, width) booleans: the pixels W_t is measured on, exactly those `meter` weights: light_mask's pixels
    (the glass left out when `whitePoint.maskGlass`, as for the white point) that are near-neutral (neutral_mask), have
    a finite INDIRECT_DIFFUSE and are lit, Y(t / A) above `tone.directLightFloor` x its `whitePoint.topPercentile`
    percentile. All False when too few are near-neutral (`tone.meterMinShare`)."""
    mask = light_mask(direct, albedo, emission, sky_mask, unlit_mask, tunables,
                      glass_mask=_white_glass(glass_mask, tunables))
    total, candidates = _total_light(direct, indirect, albedo, mask, tunables)
    found = _lit(total, albedo, candidates, tunables)
    return np.zeros(mask.shape, dtype=bool) if found is None else found[2]


def _white_glass(glass_mask: np.ndarray | None, tunables: dict) -> np.ndarray | None:
    """The glass coverage the white point leaves out: `glass_mask` when `whitePoint.maskGlass`, else None."""
    return glass_mask if tunables["whitePoint"]["maskGlass"] else None


def sky_bounce_white(white_direct: np.ndarray | None, white_total: np.ndarray | None,
                     tunables: dict) -> np.ndarray | None:
    """W from W_d and W_t (spec §5.5: only the sky's bounce moves W, toward a higher colour temperature). W_d itself
    when either is None, W_t is black or not finite, or CCT(W_t) is not above CCT(W_d) (`colorimetry.cct_duv`,
    Krystek's locus in CIE 1960 uv). Else the point at W_d's Duv whose CCT moves from W_d's toward W_t's in mired by
    a weight: 1 while |Duv(W_t) - Duv(W_d)| is at most `tone.skyBounceDuvMax`, falling linearly to 0 at twice it, so
    a W_t tinted off the curves (a green or magenta room) leaves W_d, and W does not jump as a preview's noise crosses
    the band. Along that path W moves at most `tone.skyBounceMoveMax` from W_d in CIE 1960 uv (delta_uv), which bounds
    a blue room's bounce, cooler and on W_d's Duv like the sky's. float32 (3,), luminance 1."""
    if white_direct is None or white_total is None:
        return white_direct
    if not (np.all(np.isfinite(white_total)) and REC709_Y @ white_total > 0):
        return white_direct  # no chromaticity to read (cct_duv would give Duv nan)
    cct_d, duv_d = cct_duv(white_direct)
    cct_t, duv_t = cct_duv(white_total)
    if not cct_t > cct_d:
        return white_direct
    tone = tunables["tone"]
    band = tone["skyBounceDuvMax"]
    fade = tunables["whitePoint"]["fade"]
    weight = min(1.0, max(0.0, (fade * band - abs(duv_t - duv_d)) / ((fade - 1) * band)))
    if weight == 0:
        return white_direct
    start = 1e6 / cct_d
    mired = start + weight * (1e6 / cct_t - start)
    white = white_at(1e6 / mired, duv_d)
    cap = tone["skyBounceMoveMax"]
    if delta_uv(white, white_direct) > cap:
        # back along the same path to the point `cap` from W_d: the distance grows as the mired falls from `start`
        near, far = start, mired
        while near - far > _CAP_MIRED_TOLERANCE:
            middle = (near + far) / 2
            if delta_uv(white_at(1e6 / middle, duv_d), white_direct) > cap:
                far = middle
            else:
                near = middle
        white = white_at(1e6 / near, duv_d)
    return white.astype(np.float32)


def meter(direct: np.ndarray, albedo: np.ndarray, emission: np.ndarray | None, radiance: np.ndarray,
          sky_mask: np.ndarray | None, unlit_mask: np.ndarray | None, tunables: dict, *,
          indirect: np.ndarray | None = None, daylight: bool = False,
          glass_mask: np.ndarray | None = None) -> Metering:
    """The white point and the incident reading of one image. W_d is estimate_white of `direct` over light_mask. When
    `daylight` (the scene's sun is on) and `indirect` (INDIRECT_DIFFUSE) is given, W_t is estimate_white of the total
    light over the near-neutral pixels with a finite indirect light, so it is weighted over exactly
    total_light_region's pixels, whether or not W_d exists, and W = W_t (`whitePoint.dayFollowsTotal`; W_d when W_t is
    None), or sky_bounce_white(W_d, W_t) with the switch off; otherwise W = W_d. The reading is
    GREY_CARD x exp(mean(log(max(Y(adapt(radiance, W, D)) / Y(albedo), tone.luminanceFloor)))) over the light mask,
    D = `tone.whiteBalanceDegree` (no white point: unadapted), where the radiance is finite; None when the mask holds
    less than `tone.meterMinShare` of the image. `glass_mask` (height, width), the share of each pixel seen through
    glass, or None: the white point's mask leaves those pixels out when `whitePoint.maskGlass`, the meter's when
    `tone.meterMasksGlass` (two switches: the reading's calibration, `tone.referenceLuminance`, was measured without it).
    `pixels` counts the meter's mask."""
    mask = light_mask(direct, albedo, emission, sky_mask, unlit_mask, tunables,
                      glass_mask=_white_glass(glass_mask, tunables))
    white_direct = white = estimate_white(direct, albedo, mask, tunables)
    if daylight and indirect is not None:
        total, candidates = _total_light(direct, indirect, albedo, mask, tunables)
        white_total = estimate_white(total, albedo, candidates, tunables)  # on its own: a bounce-lit view has no W_d
        if tunables["whitePoint"]["dayFollowsTotal"]:
            white = white_direct if white_total is None else white_total
        else:  # the 24 Nov rule (renderer 0.9.0), kept for the comparison runs until the verdict on W_t
            white = sky_bounce_white(white_direct, white_total, tunables)
    if glass_mask is not None and tunables["whitePoint"]["maskGlass"] != tunables["tone"]["meterMasksGlass"]:
        mask = light_mask(direct, albedo, emission, sky_mask, unlit_mask, tunables,
                          glass_mask=glass_mask if tunables["tone"]["meterMasksGlass"] else None)
    pixels = int(np.count_nonzero(mask))
    if not _enough(mask, tunables):
        return Metering(white, None, pixels, white_direct)
    tone = tunables["tone"]
    with np.errstate(invalid="ignore", over="ignore"):  # a NaN or infinite radiance is left out below
        light = adapt(radiance.astype(np.float32, copy=False), white, tone["whiteBalanceDegree"]) @ _Y32
    used = mask & np.isfinite(light)
    if not _enough(used, tunables):
        return Metering(white, None, pixels, white_direct)
    ratio = np.maximum(light[used] / (albedo @ _Y32)[used], np.float32(tone["luminanceFloor"]))
    return Metering(white, float(GREY_CARD * np.exp(np.log(ratio).mean(dtype=np.float64))), pixels, white_direct)
