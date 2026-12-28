# SPDX-License-Identifier: Apache-2.0 AND MIT
# Copyright (C) 2026 Suhayb.
# SPDX-FileCopyrightText: 2024 The Khronos Group Inc. (pbr_neutral follows its PBR Neutral reference, Apache-2.0)
# SPDX-FileCopyrightText: 2024 Missing Deadlines (Benjamin Wrensch) (agx uses his fitted AgX curve, MIT)
"""Toning: a job's linear image to the 8-bit sRGB image people see, in one place for previews, final.png and re-tones
(docs/scene-contract.md section 13). LuxCore only renders linear images; nothing here touches it.

For the package's `imagePipeline.tonemap` `auto` (what GPU Photo writes; renderer 0.4.0, spec §5.4), `display` does, in
this order: white balance (the radiance and the sky's radiance adapted to the image's measured white point W in CAT16
cone space at `tone.whiteBalanceDegree`, colorimetry.adapt; none when the image has no W, as files before 0.4.0), the
exposure scale 2^(auto_EV + exposure_EV), the sky take-out and the background un-weighting, the curve (PRODUCT_CURVE:
PBR Neutral then sRGB, Suhayb's pick; or AgX, display-encoded with no second encode, for `curve="agx"`), the unlit
and sky pictures put
back in display space (never white-balanced), and one dithered quantisation to 8 bits (dither_quantise). `filmic` and
`linear` scale by 2^exposure_EV only, apply the filmic curve or a clip to [0, 1] and the sRGB encoding, with no white
balance and no meter, then the same dither. The automatic exposure follows the image only partly:

    k = key / (L̄^a · L_ref^(1 − a)),    auto_EV = log2(k)    (exposure_for)

where L̄ is the image's incident meter reading (white_point.meter: the light falling on the surfaces, in grey-card units)
when it has one, else the log-average Rec. 709 luminance of the white-balanced image, exp(mean(log(max(Y,
luminanceFloor)))), over the pixels not excluded (those the unlit materials or the sky cover by half or more) — the
reflected meter of files before 0.4.0. `a` is the adaptation (1: every image as bright as the key, a night render as
bright as a day one; 0: one fixed exposure for all) and L_ref the reference luminance (the median reading of the day
homes). The values are `tone` in config/tunables.json.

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
srgb(T x lin(D)). Below the horizon (Plan 6, spec §6.6) the image carries the twilight factor f its sun leaves
(`sky_paint_factor`, sky_factors.paint_factor, recorded in final.npz so a re-tone reproduces it): D is then dimmed by f in
linear light too, srgb(f x lin(D)), after the glass variant; at f = 1, or with no factor (every file of 0.6.0 and before),
D is shown as it is.

Behind a lamp's glowing glass before a window (BL-001, renderer 0.8.0) the sky is painted as behind a window's glass: the
sky layers cover the glass's pixels with the picture's colour in the glass's hue, and S there is the radiance less the
glow. The image carries that glow G (`sky_glow`, sky_layers.read_sky_layers). G is white-balanced with the radiance (M,
the same adaptation), taken out of the radiance (after the exposure: scale x M x G) before the sky's take-out, so the
background of a pixel the glass covers in part is toned without it, and added back after the sky is painted, toned by the
same curve and added in display-linear light, clipped at 1:

    c = 255 · srgb(min(1, lin(c / 255) + lin(curve(scale · M · G))))

so the glass is never darker than the painted sky alone, the glow still shows on it, and only the pixels where G is above
0 are touched (an image whose G is 0 everywhere, or None, tones as before, byte for byte).

The glass's own reflection (Plan 9, spec section 3.1, look rule MT7) is put back the same way, last: where the camera sees
the sky picture through glass the image carries R (`sky_reflection`, sky_layers.sky_reflection), what the glass reflects of
the room, which the painted sky would otherwise hide. R is white-balanced with the radiance (M) and exposed with the room's
`scale`, and added after the window pixel is toned (the painted sky, then the glow), by the glow's formula with R for G
(_add_the_reflection). Only the pixels where R is above 0 are touched: an image without R, or with R 0 everywhere, tones
as before, byte for byte.

The window view gets its own exposure (Plan 9, spec section 3.2, look rule EX2; decision D5 of 22 Nov 2026: the daytime view
through a window is a separately exposed backdrop, brighter than the room). Where the image carries `window_mask` w (the
coverage of the glass of SH3D's doors and windows, closed, so a preview's holes do not dot the pane), the exposed
radiance, after the sky take-out and the un-weighting and before the curve, is multiplied by 1 - w + w f, with

    f = min(1, 2^N_d · L̄ / L_v)    (view_factor)

L̄ the room's meter reading that exposure_for was given and L_v the log-average luminance of the view: the pixels with
w >= 0.5 and a sky coverage below 0.5 (the painted sky is not the view). So a view brighter than the room's grey card by
more than N_d stops (`tone.windowViewStops`) lands N_d stops above it, and a dimmer view is never brightened (f <= 1). With
no view pixel, f = 1. The painted sky D seen through glass is dimmed with the view in linear light, srgb(f x lin(D))
(after the paint factor), so it meets the view below it at one exposure (Plan 9 Task 11: on Example7 the line where they
met was the view's exposure's, not the picture's). It is dimmed by f evenly wherever glass is in front of it
(glass_in_front: a window's, any other glass, a lamp's glowing glass) where the sky covers at least half the pixel
(EVEN_DIMMING_SKY_MIN), whatever w is there: weighted by w, as Task 11 first did, the pixels where the window layer has
holes or the sky is seen through other glass (w below 1 on 0.6 to 36.6 % of the pane on the pack) stayed bright, dots
and patches of pane noise (Task 13's fix). On the pane's rim (the sky below half the pixel) it keeps Task 11's
srgb((1 - w + w f) x lin(D)): dimmed by f there too, the frame's pixels beside the rim were left as isolated dots. Painted sky
with no glass in front (an open doorway) keeps the room's exposure (the spec's known gap). The reflection R is added
last at the room's exposure. An image without `window_mask` (every file of 0.10.x and before, a scene with no window
glass, a job whose sun is off: the window view's exposure is the daytime view's, spec D5) tones as before, byte for
byte.
"""
import math

import numpy as np

from sunroom_render.colorimetry import adaptation_matrix
from sunroom_render.linear_image import LinearImage

TONEMAPS = ("auto", "filmic", "linear")  # imagePipeline.tonemap (schema)
CURVES = ("agx", "neutral")  # the curves of `auto`
# PBR Neutral ships: Suhayb's curve round of 23 Nov 2026 (Plan 3 Task 16) picked it over AgX on 5 pairs of 7 (2 can't
# tell); AgX stays for the pages' comparison column
PRODUCT_CURVE = "neutral"
_REC709 = np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)  # luminance of linear Rec. 709 (sRGB) primaries
_SRGB_KNEE = 0.0031308  # IEC 61966-2-1: the curve is linear below this
# Ruling R20: the sky seen through glass shows the picture's colour with the glass's hue only, undimmed (design section 8,
# "through glass shows those colours"). True shows the physical variant instead, the colour dimmed by what the glass passes
# in linear light, srgb(T x lin(D)) (the image's sky_transmission layer; an image without it is not dimmed). The one switch.
GLASS_DIMS_THE_SKY = False
# The 8-bit quantisation is dithered (IQ7: smooth gradients do not band). Tools may turn it off to measure what it adds;
# the product never does.
DITHER = True

# AgX (T. Sobotka's analytic recipe as B. Wrensch fitted it; evidence file "AgX engineer's recipe"), linear Rec. 709 in,
# display-encoded out (about gamma 2.2): the inset matrix, a log2 range of 16.5 stops about 0.18, a 6th-order sigmoid
AGX_INSET = np.array([[0.842479062253094, 0.0784336, 0.0792237451477643],
                      [0.0423282422610123, 0.878468636469772, 0.0791661274605434],
                      [0.0423756549057051, 0.0784336, 0.879142973793104]])
AGX_OUTSET = np.linalg.inv(AGX_INSET)
AGX_LOG2_RANGE = (-12.47393, 4.026069)
_AGX_SPAN = 16.5  # stops: (hi - lo) of AGX_LOG2_RANGE, as the recipe writes it
_AGX_FLOOR = 1e-10  # below this a channel is black to the log
# Khronos PBR Neutral (evidence file "Khronos PBR Neutral"): compression starts at 0.8 - 0.04, desaturation 0.15
_NEUTRAL_START = 0.76
_NEUTRAL_DESATURATION = 0.15
_NEUTRAL_MATCH_RANGE = (-2.0, 2.0)  # EV, where neutral_matching_ev looks
_DITHER_TILE_SIZE = 64
_DITHER_SEED = 2026
_WHITE_CODE = 255 - 1e-3  # a clipped white: float32 sRGB of 1.0 x 255 is 254.99998, not 255
# The sky is seen through glass where the glass passes less than all: an open window's mark has no noise (the ray reaches
# the sky or not), so its transmission T, the mean of its marks, is 1 but for float32 rounding of the box mean (0.9999992
# on factory-house-view2's open view); every glass of the pack passes 0.93 or less (Task 13: the 30 cases of renderer
# 0.11.0, none between 0.93 and 0.9999). Below this T the sky has glass in front (glass_in_front)
_OPEN_SKY_TRANSMISSION = 1 - 1e-3
# The painted sky is dimmed by the view factor f evenly where glass is in front and the sky covers at least this share of the
# pixel; on the pane's rim, below it, it keeps Plan 9 Task 11's 1 - w + w f. Controller ruling of 12 Dec 2026 (Task 13-fix),
# from the rim analysis on bedroom-view2: dimmed by f on the rim too, the frame's pixels beside it (at the room's exposure)
# were left as 19 isolated dots at f 0.059 (noise:bedroom-view2 failed); with the rim on Task 11's blend, 1 dot, the pane
# noise unchanged
EVEN_DIMMING_SKY_MIN = 0.5
_u = np.random.default_rng(_DITHER_SEED).random((2, _DITHER_TILE_SIZE, _DITHER_TILE_SIZE))
_DITHER_TILE = (_u[0] + _u[1] - 1).astype(np.float32)  # triangular noise in (-1, +1) code: unbiased rounding
del _u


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


def exposure_for(average: float, tunables: dict) -> float:
    """log2 of the automatic exposure's scale k for an image whose L̄ is `average` (module docstring). A NaN or
    infinite average (nothing to measure) counts as L_ref, so the result is always a finite number."""
    tone = tunables["tone"]
    reference = tone["referenceLuminance"]
    if average is None or not math.isfinite(average):
        average = reference
    a = tone["adaptation"]
    return math.log2(tone["key"]) - a * math.log2(average) - (1 - a) * math.log2(reference)


def auto_ev(radiance: np.ndarray, tunables: dict, exclude: np.ndarray | None = None) -> float:
    """exposure_for of the reflected log-average of `radiance` (what files before renderer 0.4.0, and the pages'
    frozen "GPU today" column, are exposed by). An image with nothing to measure gets L̄ = L_ref."""
    return exposure_for(log_average_luminance(radiance, tunables, exclude), tunables)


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


def agx(x: np.ndarray) -> np.ndarray:
    """AgX of linear Rec. 709 colours (..., 3): display-encoded values in [0, 1], about gamma 2.2 rather than the
    piecewise sRGB curve, so never sRGB-encode the result again (TM7). 18 % grey reads 127; bright colours fade toward
    white. Clipped to [0, 1] after the outset, which saturated inputs leave."""
    x = np.asarray(x)
    dtype = np.float32 if x.dtype == np.float32 else np.float64
    lo, hi = AGX_LOG2_RANGE
    v = x @ AGX_INSET.T.astype(dtype)
    v = (np.clip(np.log2(np.maximum(v, dtype(_AGX_FLOOR))), lo, hi) - dtype(lo)) / dtype(_AGX_SPAN)
    v2 = v * v
    v4 = v2 * v2
    v = (15.5 * v4 * v2 - 40.14 * v4 * v + 31.96 * v4 - 6.868 * v2 * v + 0.4298 * v2 + 0.1191 * v - 0.00232).astype(dtype)
    return np.clip(v @ AGX_OUTSET.T.astype(dtype), 0, 1)


def pbr_neutral(x: np.ndarray) -> np.ndarray:
    """Khronos PBR Neutral of linear Rec. 709 colours (..., 3): linear values in [0, 1], to be sRGB-encoded by the
    caller. A colour whose channels lie in 0.08-0.76 comes out as itself less the 4 % specular offset; brighter ones are
    compressed toward white without a hue shift. A negative value is black. Float32 in, float32 out (a 1024 x 768
    preview tones within TH-04/4); the compression runs on the pixels that need it only."""
    x = np.asarray(x)
    dtype = np.float32 if x.dtype == np.float32 else np.float64
    c = np.maximum(x.astype(dtype, copy=True), 0)
    low = np.minimum(np.minimum(c[..., 0], c[..., 1]), c[..., 2])
    c -= np.where(low < 0.08, low - dtype(6.25) * low * low, dtype(0.04))[..., None]
    peak = np.maximum(np.maximum(c[..., 0], c[..., 1]), c[..., 2])
    compress = peak >= _NEUTRAL_START
    if compress.any():
        top = peak[compress]
        d = dtype(1 - _NEUTRAL_START)
        new_peak = 1 - d * d / (top + d - dtype(_NEUTRAL_START))
        g = 1 - 1 / (dtype(_NEUTRAL_DESATURATION) * (top - new_peak) + 1)
        c[compress] = c[compress] * (new_peak / top * (1 - g))[:, None] + (new_peak * g)[:, None]
    return np.clip(c, 0, 1)


def neutral_matching_ev() -> float:
    """The EV that puts scene 0.18 grey, through PBR Neutral and sRGB, on AgX's code for 0.18 (about +0.5): the curve
    round shows the two at the same mid-grey (spec §5.7), since the brighter image tends to win an A/B."""
    target = float(agx(np.full(3, 0.18)).mean())
    lo, hi = _NEUTRAL_MATCH_RANGE
    for _ in range(60):
        mid = (lo + hi) / 2
        if srgb_encode(pbr_neutral(np.full(3, 0.18 * 2.0 ** mid))).mean() < target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def dither_quantise(codes: np.ndarray, pictures: np.ndarray | None = None) -> np.ndarray:
    """8-bit values of `codes` ((height, width, 3) floats, 0-255): a fixed tile of triangular noise in (-1, +1) code is
    added before rounding, one value per pixel shared by its three channels (greys stay grey), tiled by the pixel's
    position, so the output is byte-reproducible (IQ7). `pictures` (height, width), the unlit plus sky coverage in
    [0, 1], scales the noise by 1 - coverage: a pixel that is wholly a picture keeps its exact colour (AC-15-3). A pixel
    at 0 or below in every channel, or at 255 or above in every channel, gets no noise: black stays black and a clipped
    white stays white (there is no gradient to smooth, only black to lift). With DITHER off, plain rounding."""
    if not DITHER:
        return (codes + 0.5).astype(np.uint8)
    height, width = codes.shape[:2]
    reps = (-(-height // _DITHER_TILE_SIZE), -(-width // _DITHER_TILE_SIZE))
    noise = np.tile(_DITHER_TILE, reps)[:height, :width]
    noise = np.where((codes.max(axis=-1) <= 0) | (codes.min(axis=-1) >= _WHITE_CODE), np.float32(0), noise)
    if pictures is not None:
        noise = noise * (1 - np.clip(np.nan_to_num(pictures, nan=0.0), 0, 1)).astype(np.float32)
    return np.clip(np.floor(codes + noise[..., None] + 0.5), 0, 255).astype(np.uint8)


def view_factor(scaled: np.ndarray, window: np.ndarray, sky_coverage: np.ndarray | None, scale: float,
                room_average: float, tunables: dict) -> float:
    """The window view's exposure factor f = min(1, 2^N_d x room_average / L_v) (module docstring): `scaled` the exposed
    radiance (height, width, 3), `window` the window glass's coverage w, `sky_coverage` the sky's s (None without sky
    layers), `scale` the room's exposure scale and `room_average` the L̄ exposure_for was given. L_v is the log-average
    luminance of scaled / scale over the pixels with w >= 0.5 and s < 0.5. 1.0 when there is no such pixel, or when L_v
    or the result is not a finite number."""
    view = np.nan_to_num(np.asarray(window), nan=0.0) >= 0.5
    if sky_coverage is not None:
        view &= ~(np.nan_to_num(np.asarray(sky_coverage), nan=0.0) >= 0.5)
    if not view.any() or not scale or not math.isfinite(room_average):
        return 1.0
    view_average = log_average_luminance(scaled[view] / np.float32(scale), tunables)
    if not math.isfinite(view_average) or view_average <= 0:
        return 1.0
    f = 2.0 ** tunables["tone"]["windowViewStops"] * room_average / view_average
    return min(1.0, f) if math.isfinite(f) else 1.0


def display(image: LinearImage, exposure_ev: float, tunables: dict, *,
            curve: str | None = None, info: dict | None = None) -> tuple[np.ndarray, float]:
    """`image` toned for display: (8-bit sRGB, (height, width, 3), top row first; the automatic EV used, 0.0 unless
    the tonemap is `auto`). `exposure_ev` is the brightness offset on top of the automatic exposure for `auto`, and
    the whole exposure for `filmic` and `linear`. `curve` picks `auto`'s curve (CURVES; PRODUCT_CURVE when None); an
    unknown one raises ValueError. A pixel that is NaN or infinite is toned as 0 (black), so the 8-bit values are always
    defined. The order of the steps, and how unlit pixels and the sky are put back, is the module docstring's. When
    `info` is a dict, display sets its "viewFactor" to the window view's f (view_factor; None when the image has no
    window mask or its tonemap is not `auto`), which record takes."""
    if image.tonemap not in TONEMAPS:
        raise ValueError(f"unknown tonemap {image.tonemap!r}")
    if curve is not None and curve not in CURVES:
        raise ValueError(f"unknown curve {curve!r}")
    unlit = image.unlit_mask is not None and image.unlit_colour is not None
    sky = image.sky_mask is not None and image.sky_colour is not None
    radiance, sky_radiance, auto = image.radiance, image.sky_radiance, 0.0
    glow = image.sky_glow if sky else None
    glowing = None
    if glow is not None:
        glow = np.nan_to_num(glow, nan=0.0, posinf=0.0, neginf=0.0)  # a G that is NaN or infinite is no glow
        glowing = glow.max(axis=-1) > 0
        glow = glow[glowing] if glowing.any() else None  # only those pixels are touched: the rest tone as without it
    reflection, reflecting = _touched(image.sky_reflection if sky else None)
    if image.tonemap == "auto":
        degree = _degree(image, tunables)
        if degree:
            # the radiance and the sky's radiance adapted alike and not clipped yet, so the take-out is M(R - S)
            # exactly (spec §5.2): clipping M S apart puts the sky's out-of-gamut part into the window rims
            m = adaptation_matrix(image.white_point, degree).T.astype(np.float32)
            radiance = radiance @ m
            if sky and sky_radiance is not None:
                sky_radiance = sky_radiance @ m
            if glow is not None:
                glow = glow @ m
            if reflection is not None:
                reflection = reflection @ m
        average = image.metered_luminance
        if average is None:
            average = log_average_luminance(np.maximum(radiance, 0), tunables, left_out(image))
        if average is None or not math.isfinite(average):
            average = tunables["tone"]["referenceLuminance"]  # what exposure_for counts a missing reading as
        auto = exposure_for(average, tunables)
    scale = np.float32(2.0 ** (auto + exposure_ev))
    scaled = radiance * scale
    np.nan_to_num(scaled, copy=False, nan=0.0, posinf=0.0, neginf=0.0)
    if glow is not None:
        glow = glow * scale
        scaled[glowing] = np.maximum(scaled[glowing] - glow, 0)
    unlit_coverage = np.clip(image.unlit_mask, 0, 1) if unlit else None  # a NaN stays NaN: it covers nothing below
    coverage = unlit_coverage
    if sky:
        sky_coverage, coverage = _sky_coverage(image.sky_mask, unlit_coverage)
        _take_out_the_sky(scaled, sky_coverage, sky_radiance, scale)
    if coverage is not None:
        _unweight_background(scaled, coverage)
    np.maximum(scaled, 0, out=scaled)  # what white balance took out of the gamut is black (colorimetry.adapt)
    factor = None
    if image.tonemap == "auto" and image.window_mask is not None:
        window = np.clip(np.nan_to_num(image.window_mask, nan=0.0), 0, 1)
        factor = view_factor(scaled, window, sky_coverage if sky else None, float(scale), average, tunables)
        if factor < 1:
            seen_through = window > 0
            scaled[seen_through] *= (1 - window[seen_through] + window[seen_through] * np.float32(factor))[:, None]
    if info is not None:
        info["viewFactor"] = factor
    encoded = _curve(scaled, image.tonemap, curve) * 255
    if sky:
        seen = sky_coverage > 0
        background = encoded[seen]  # a copy: the toned background, before the unlit colour goes in
    if unlit:
        _put_back_unlit(encoded, unlit_coverage, image.unlit_colour)
    if sky:
        _put_back_sky(encoded, seen, sky_coverage, background, _sky_colour(image, factor))
    if glow is not None:
        _add_the_glow(encoded, glowing, glow, image.tonemap, curve)
    if reflection is not None:
        _add_the_reflection(encoded, reflecting, reflection * scale, image.tonemap, curve)
    return dither_quantise(encoded, coverage), auto


def record(image: LinearImage, auto_ev: float, exposure_ev: float, tunables: dict, curve: str | None = None,
           view_factor: float | None = None) -> dict:
    """How `image` was toned (final.npz's `tone_record`), so a re-tone or the page tool can reproduce a job's look:
    the curve, the tone values, the white balance's degree, the meter and its reading, the white point (unadapted), the
    two EVs and, since renderer 0.7.0, `skyPaintFactor` (the factor the painted sky was dimmed by below the horizon,
    `image.sky_paint_factor`; None for an image without one, which is the picture as it is) and, since Plan 9 (window
    and sky), `viewFactor`, the window view's exposure factor f display gave (its `info`; None without a window mask)."""
    tone = tunables["tone"]
    auto = image.tonemap == "auto"
    metered = None if image.metered_luminance is None else float(image.metered_luminance)
    return {"curve": (curve or PRODUCT_CURVE) if auto else image.tonemap, "key": tone["key"],
            "adaptation": tone["adaptation"], "referenceLuminance": tone["referenceLuminance"],
            "whiteBalanceDegree": _degree(image, tunables) if auto else 0.0, "meteredLuminance": metered,
            "meter": "incident" if auto and metered is not None else "reflected",
            "whitePoint": None if image.white_point is None else [float(c) for c in image.white_point],
            "autoEV": auto_ev, "exposureEV": exposure_ev,
            "skyPaintFactor": None if image.sky_paint_factor is None else float(image.sky_paint_factor),
            "viewFactor": None if view_factor is None else float(view_factor)}


def _degree(image: LinearImage, tunables: dict) -> float:
    """The degree of white balance an `auto` image gets: `tone.whiteBalanceDegree` with a measured white point, else 0
    (files before renderer 0.4.0, or nothing in view to measure the light on)."""
    return float(tunables["tone"]["whiteBalanceDegree"]) if image.white_point is not None else 0.0


def _curve(scaled: np.ndarray, tonemap: str, curve: str | None) -> np.ndarray:
    """Display values in [0, 1] of the exposed radiance: AgX (already display-encoded) or PBR Neutral then sRGB for
    `auto`; the filmic curve then sRGB; a clip then sRGB for `linear`."""
    if tonemap == "linear":
        return srgb_encode(np.clip(scaled, 0, 1))
    if tonemap == "filmic":
        return srgb_encode(filmic(scaled))
    if (curve or PRODUCT_CURVE) == "agx":
        return agx(scaled)
    return srgb_encode(pbr_neutral(scaled))


def left_out(image: LinearImage) -> np.ndarray | None:
    """What the automatic exposure leaves out of an image (auto_ev's `exclude`: the pixels at 0.5 and more): the unlit
    materials' coverage and the sky's, whichever the image has (a NaN in either leaves the pixel out); None when it has
    neither. plugin/tools/compare.py takes L̄ over the same pixels."""
    unlit, sky = image.unlit_mask, image.sky_mask
    if sky is None or image.sky_colour is None:
        return unlit
    return sky if unlit is None or image.unlit_colour is None else np.maximum(unlit, sky)


def _sky_colour(image: LinearImage, view_factor: float | None = None) -> np.ndarray:
    """The colour the composite shows where the sky covers the pixel: the image's sky_colour (the picture's, with the
    glass's hue), or with GLASS_DIMS_THE_SKY that colour dimmed by the glass's transmission in linear light; then, when
    the image carries a paint factor p below 1 (`sky_paint_factor`: the sun is below the horizon, AC-12-3), srgb(p x
    lin(colour)), the picture dimmed by the twilight in linear light; then, when `view_factor` f (display's view_factor)
    is below 1 and the image carries `window_mask` w, srgb(f x lin(colour)) where glass is in front of the sky
    (glass_in_front, whatever w is there) and the sky covers at least EVEN_DIMMING_SKY_MIN of the pixel, and
    srgb((1 - w + w f) x lin(colour)) on the pane's rim below it (Task 11's blend), the painted sky dimmed with the
    window view it is seen beside (EX2, the horizon line: Plan 9 Task 11 measured on Example7 that the line where the painted sky meets
    the view came from the view's exposure, not from the picture); with no glass in front it keeps the room's exposure.
    Without a factor below 1 nothing changes. The factors are worked out only where the sky covers the pixel (the other
    pixels stay zero and are never read), so a preview computes on the window, not on the frame (it still allocates
    frame-sized arrays, and glass_in_front reads the frame); a colour that is NaN or infinite stays black."""
    colour = image.sky_colour
    if GLASS_DIMS_THE_SKY and image.sky_transmission is not None:
        passes = np.clip(np.nan_to_num(image.sky_transmission, nan=1.0), 0, 1)[..., None]
        colour = srgb_encode(passes * srgb_decode(np.clip(np.nan_to_num(colour, nan=0.0), 0, 1)))
    paint = image.sky_paint_factor
    paint = None if paint is None or not paint < 1 else np.float32(max(paint, 0.0))
    view = view_factor is not None and view_factor < 1 and image.window_mask is not None
    if paint is None and not view:
        return colour
    seen = np.nan_to_num(image.sky_mask, nan=0.0) > 0
    dimming = np.ones(int(seen.sum()), dtype=np.float32) if paint is None else np.full(int(seen.sum()), paint, np.float32)
    if view:
        weight = np.clip(np.nan_to_num(image.window_mask[seen], nan=0.0), 0, 1).astype(np.float32)
        # The raw sky_mask on purpose, not display's _sky_coverage (s less the unlit surface): this function sees the
        # image alone, its `seen` (s > 0) holds every pixel the composite reads, and the two differ only where an unlit
        # layer also covers the pixel (s + u > 1); none of the 30 cases of the window-view-3 run (renderer 0.11.0)
        # holds both an unlit and a sky layer, so there the two tests are the same
        weight[glass_in_front(image)[seen] & (np.nan_to_num(image.sky_mask[seen], nan=0.0) >= EVEN_DIMMING_SKY_MIN)] = 1
        dimming *= 1 - weight + weight * np.float32(view_factor)
    dimmed = np.zeros(colour.shape, dtype=np.float32)
    clean = np.clip(np.nan_to_num(colour[seen], nan=0.0, posinf=0.0, neginf=0.0), 0, 1)
    dimmed[seen] = srgb_encode(dimming[:, None] * srgb_decode(clean))
    return dimmed


def glass_in_front(image: LinearImage) -> np.ndarray:
    """Where the camera sees the sky picture through glass, (height, width) bool: the sky covers the pixel (`sky_mask`
    above 0) and the glass passes less than all (`sky_transmission` below _OPEN_SKY_TRANSMISSION: a window's glass or any
    other), or a lamp's glowing glass is before it (`sky_glow` above 0 in a channel; behind it the transmission is the
    lamp's and the window's mixed, and may read 1), or the window layer covers it (`window_mask` above 0). The same
    layers in a preview, a final and a re-toned final.npz. False everywhere for an image without sky layers."""
    if image.sky_mask is None:
        return np.zeros(image.radiance.shape[:2], dtype=bool)
    glass = np.zeros(image.sky_mask.shape, dtype=bool)
    if image.sky_transmission is not None:
        glass |= np.nan_to_num(image.sky_transmission, nan=1.0) < _OPEN_SKY_TRANSMISSION
    if image.sky_glow is not None:
        glass |= np.nan_to_num(image.sky_glow, nan=0.0, posinf=0.0, neginf=0.0).max(axis=-1) > 0
    if image.window_mask is not None:
        glass |= np.nan_to_num(image.window_mask, nan=0.0) > 0
    return glass & (np.nan_to_num(image.sky_mask, nan=0.0) > 0)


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


def _touched(layer: np.ndarray | None) -> tuple[np.ndarray | None, np.ndarray | None]:
    """(the values of `layer` (height, width, 3) at the pixels where it is above 0 in some channel, those pixels as
    booleans (height, width)); (None, None) when `layer` is None or above 0 nowhere. A value that is NaN or infinite is
    0."""
    if layer is None:
        return None, None
    layer = np.nan_to_num(layer, nan=0.0, posinf=0.0, neginf=0.0)
    where = layer.max(axis=-1) > 0
    return (layer[where], where) if where.any() else (None, None)


def _add_the_glow(encoded: np.ndarray, glowing: np.ndarray, glow: np.ndarray, tonemap: str, curve: str | None) -> None:
    """Adds the glow of a lamp's glass back over the painted sky (BL-001, module docstring): at the `glowing` pixels of
    `encoded` (sRGB x 255, float, changed in place), c = 255 srgb(min(1, lin(c / 255) + lin(curve(glow)))), `glow` the
    exposed, white-balanced glow of those pixels (scale x M x G), toned by the image's own curve."""
    _add_in_display_light(encoded, glowing, glow, tonemap, curve)


def _add_the_reflection(encoded: np.ndarray, reflecting: np.ndarray, reflection: np.ndarray, tonemap: str,
                        curve: str | None) -> None:
    """Adds the glass's reflection over the toned window pixel (MT7, module docstring), the last step before the
    quantisation: at the `reflecting` pixels of `encoded` (sRGB x 255, float, changed in place), the glow's formula with
    `reflection`, the exposed, white-balanced R of those pixels (scale x M x R), for G."""
    _add_in_display_light(encoded, reflecting, reflection, tonemap, curve)


def _add_in_display_light(encoded: np.ndarray, where: np.ndarray, light: np.ndarray, tonemap: str,
                          curve: str | None) -> None:
    """c = 255 srgb(min(1, lin(c / 255) + lin(curve(light)))) at the `where` pixels of `encoded`, `light` exposed linear
    radiance of those pixels toned by the image's own curve."""
    toned = srgb_decode(_curve(np.maximum(light, 0), tonemap, curve))
    here = srgb_decode(np.clip(encoded[where] / 255, 0, 1))
    encoded[where] = srgb_encode(np.minimum(1, here + toned)) * 255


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
