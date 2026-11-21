# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Toning: a job's linear image to the 8-bit sRGB image people see, in one place for previews, final.png and re-tones
(docs/scene-contract.md section 13). LuxCore only renders linear images; nothing here touches it.

`display` scales the radiance by 2^(auto_EV + exposure_EV) for the package's `imagePipeline.tonemap` `auto`, and by
2^exposure_EV for `filmic` and `linear`; then applies the filmic curve (`auto`, `filmic`) or a clip to [0, 1]
(`linear`), then the sRGB encoding, and rounds to 8 bits. The automatic exposure follows the image only partly:

    k = key / (L̄^a · L_ref^(1 − a)),    auto_EV = log2(k)

where L̄ is the log-average Rec. 709 luminance of the image, exp(mean(log(max(Y, luminanceFloor)))), over the pixels
not excluded (those the unlit materials or the sky cover by half or more), `a` the adaptation (1: every image as bright as the key,
a night render as bright as a day one; 0: one fixed exposure for all) and L_ref the reference luminance (the L̄ of a
typical day home). The four values are `tone` in config/tunables.json.

Unlit materials (T11, AC-15-3) take no part in any of it. The image carries two more layers for them, their coverage m
of each pixel and their own colour c. At a pixel they cover in part the film's radiance is already (1 - m) x the
background (they add almost nothing of their own), so the background is toned un-weighted, from radiance / (1 - m)
(R21: weighted twice, an m = 0.5 edge came out 8 to 10 levels too dark); after the exposure, the curve and the sRGB
encoding, the pixel is (1 - m) x the toned background + m x sRGB(clip(c, 0, 1)): the colour as SH3D has it, at every
exposure. At m = 0 and m = 1 that changes nothing: the pixel as it is, or the colour.

The sky by day (AC-12-3, design section 6.3) is put back the same way, after the unlit materials: where the camera sees the
sky picture, directly or through architectural glass, the image carries the sky's coverage s (whatever the glass passes:
1 inside a window), the picture's own colour D (sRGB, 0 to 1, through glass with the glass's hue only, undimmed: ruling
R20) and the radiance the sky puts in the pixel, S, and the glass's transmission T. Unlike an unlit surface
the sky adds a great deal of its own (10^4 and more, far above a room), so S is taken out first: the background is
(radiance - S) / (1 - u - s), u the unlit coverage of the same pixel, and the pixel is (1 - u - s) x the toned background
+ u x the unlit colour + s x D x 255. Left in, the sky would tone a window frame's edge pixels white (a halo). D is shown as
it is, with no curve: the picture is an sRGB image already. Where u + s would pass 1 the sky gets what the unlit surface
leaves (1 - u). The sky's light in the room is not touched: only how the sky itself looks where the camera sees it.
GLASS_DIMS_THE_SKY switches to the physical variant shown to Suhayb beside it: D dimmed by the glass in linear light,
srgb(T x lin(D)).
"""
import math

import numpy as np

from sunroom_render.linear_image import LinearImage

TONEMAPS = ("auto", "filmic", "linear")  # imagePipeline.tonemap (schema)
_REC709 = np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)  # luminance of linear Rec. 709 (sRGB) primaries
_SRGB_KNEE = 0.0031308  # IEC 61966-2-1: the curve is linear below this
# Ruling R20: the sky seen through glass shows the picture's colour with the glass's hue only, undimmed (design section 8,
# "through glass shows those colours"). True shows the physical variant instead, the colour dimmed by what the glass passes
# in linear light, srgb(T x lin(D)) (the image's sky_transmission layer; an image without it is not dimmed). The one switch.
GLASS_DIMS_THE_SKY = False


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


def srgb_decode(x):
    """The inverse of srgb_encode: sRGB values in [0, 1] to linear ones."""
    return np.where(x <= 12.92 * _SRGB_KNEE, x / 12.92, np.power((np.maximum(x, 12.92 * _SRGB_KNEE) + 0.055) / 1.055, 2.4))


def display(image: LinearImage, exposure_ev: float, tunables: dict) -> tuple[np.ndarray, float]:
    """`image` toned for display: (8-bit sRGB, (height, width, 3), top row first; the automatic EV used, 0.0 unless
    the tonemap is `auto`). `exposure_ev` is the brightness offset on top of the automatic exposure for `auto`, and
    the whole exposure for `filmic` and `linear`. A pixel that is NaN or infinite is toned as 0 (black), so the 8-bit
    values are always defined. Unlit pixels, then the sky, are put back as the module docstring says (their background
    un-weighted first, then blended); an image without those layers is toned exactly as renderer 0.2.0 toned it."""
    if image.tonemap not in TONEMAPS:
        raise ValueError(f"unknown tonemap {image.tonemap!r}")
    unlit = image.unlit_mask is not None and image.unlit_colour is not None
    sky = image.sky_mask is not None and image.sky_colour is not None
    auto = auto_ev(image.radiance, tunables, left_out(image)) if image.tonemap == "auto" else 0.0
    scale = np.float32(2.0 ** (auto + exposure_ev))
    scaled = image.radiance * scale
    np.nan_to_num(scaled, copy=False, nan=0.0, posinf=0.0, neginf=0.0)
    unlit_coverage = np.clip(image.unlit_mask, 0, 1) if unlit else None  # a NaN stays NaN: it covers nothing below
    coverage = unlit_coverage
    if sky:
        sky_coverage, coverage = _sky_coverage(image.sky_mask, unlit_coverage)
        _take_out_the_sky(scaled, sky_coverage, image.sky_radiance, scale)
    if coverage is not None:
        _unweight_background(scaled, coverage)
    curved = np.clip(scaled, 0, 1) if image.tonemap == "linear" else filmic(scaled)
    encoded = srgb_encode(curved) * 255
    if sky:
        seen = sky_coverage > 0
        background = encoded[seen]  # a copy: the toned background, before the unlit colour goes in
    if unlit:
        _put_back_unlit(encoded, unlit_coverage, image.unlit_colour)
    if sky:
        _put_back_sky(encoded, seen, sky_coverage, background, _sky_colour(image))
    return (encoded + 0.5).astype(np.uint8), auto


def left_out(image: LinearImage) -> np.ndarray | None:
    """What the automatic exposure leaves out of an image (auto_ev's `exclude`: the pixels at 0.5 and more): the unlit
    materials' coverage and the sky's, whichever the image has (a NaN in either leaves the pixel out); None when it has
    neither. plugin/tools/compare.py takes L̄ over the same pixels."""
    unlit, sky = image.unlit_mask, image.sky_mask
    if sky is None or image.sky_colour is None:
        return unlit
    return sky if unlit is None or image.unlit_colour is None else np.maximum(unlit, sky)


def _sky_colour(image: LinearImage) -> np.ndarray:
    """The colour the composite shows where the sky covers the pixel: the image's sky_colour (the picture's, with the
    glass's hue), or with GLASS_DIMS_THE_SKY that colour dimmed by the glass's transmission in linear light."""
    if not GLASS_DIMS_THE_SKY or image.sky_transmission is None:
        return image.sky_colour
    passes = np.clip(np.nan_to_num(image.sky_transmission, nan=1.0), 0, 1)[..., None]
    return srgb_encode(passes * srgb_decode(np.clip(np.nan_to_num(image.sky_colour, nan=0.0), 0, 1)))


def _sky_coverage(sky_mask: np.ndarray, unlit_coverage: np.ndarray | None) -> tuple[np.ndarray, np.ndarray]:
    """(the sky's coverage s, the pixel's whole coverage u + s), s in [0, 1] and at most what the unlit surface leaves,
    1 - u (a NaN unlit coverage leaves it all). A NaN sky coverage stays NaN, unlit layer or not: it covers nothing below
    (np.fmin had taken 1 - u for it, the picture's colour in full: T3 M1)."""
    sky_coverage = np.clip(sky_mask, 0, 1)
    if unlit_coverage is None:
        return sky_coverage, sky_coverage
    sky_coverage = np.where(np.isnan(unlit_coverage), sky_coverage, np.minimum(sky_coverage, 1 - unlit_coverage))
    return sky_coverage, np.where(np.isnan(unlit_coverage), sky_coverage, unlit_coverage + sky_coverage)


def _take_out_the_sky(scaled: np.ndarray, sky_coverage: np.ndarray, sky_radiance: np.ndarray | None,
                      scale: np.float32) -> None:
    """Takes the sky's own radiance (`sky_radiance` x `scale`, the exposure) out of `scaled` (changed in place) where the
    sky covers the pixel in part (0 < s < 1): what is left is (1 - s) x the background, which _unweight_background then
    un-weights. Not at s = 1 (the background has no weight). A sky radiance that is NaN or infinite takes nothing out; the
    result is never below 0."""
    if sky_radiance is None:
        return
    partly = (sky_coverage > 0) & (sky_coverage < 1)
    if partly.any():
        own = np.nan_to_num(sky_radiance[partly], nan=0.0, posinf=0.0, neginf=0.0) * scale
        scaled[partly] = np.maximum(scaled[partly] - own, 0)


def _put_back_sky(encoded: np.ndarray, seen: np.ndarray, sky_coverage: np.ndarray, background: np.ndarray,
                  colour: np.ndarray) -> None:
    """Blends the picture's own colour D into `encoded` (sRGB x 255, float, changed in place) at the pixels the sky covers
    (`seen`), by its coverage s, in place of s of the toned `background` (those pixels' toned background, taken before the
    unlit colour went in): pixel + s x (D x 255 - background). With no unlit surface in the pixel that is (1 - s) x the
    background + s x D x 255. A colour that is NaN or infinite is black, D is clipped to [0, 1]."""
    if not seen.any():
        return
    weight = sky_coverage[seen][:, None]
    own = np.clip(np.nan_to_num(colour[seen], nan=0.0, posinf=0.0, neginf=0.0), 0, 1) * 255
    encoded[seen] += weight * (own - background)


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
