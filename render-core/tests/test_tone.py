# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Toning (UC-31): automatic exposure with partial adaptation, then the filmic curve, then sRGB, in one function for
previews, the final image and re-tones. The tone values come from config/tunables.json (`tone`), never from here."""
import math
import warnings

import numpy as np
import pytest

from sunroom_render import tone
from sunroom_render.config import load_config
from sunroom_render.linear_image import LinearImage

TUNABLES = load_config().tunables
TONE = TUNABLES["tone"]
SHAPE = (4, 6)  # height, width of the small test images
RAMP = (0.1, 30)  # the brief: from a tenth of the key to 30 times it, after exposure
RAMP_STEPS = 16  # about half a stop apart: the curve keeps them apart in 8 bits up to 30 times the key
NIGHT_RATIO = 100  # the brief: a night image 100 times darker than the day one
EV_TOLERANCE = 0.01  # the brief
PATCH = 8  # pixels a side of one ramp step: the dither moves single pixels by a code


def grey(luminance, shape=SHAPE):
    """A uniform grey image: R = G = B, so its Rec. 709 luminance is `luminance`."""
    return np.full((*shape, 3), luminance, dtype=np.float32)


def image(radiance, tonemap="auto"):
    return LinearImage(radiance, None, None, tonemap)


def test_AC_31_1_highlights_are_not_clipped_flat():
    """A bright window is not a flat 255: a grey ramp from a tenth of the key to 30 times it, after exposure, keeps
    distinct and increasing 8-bit values, and none reaches 255. The automatic exposure is cancelled by the exposure
    offset, so the ramp is the image after exposure. LuxCore's linear tone with a clip made the top of it flat.
    Changed on purpose in Plan 3: `auto` is AgX, dithered, so each step is a patch of pixels and its mean must rise
    strictly (a single dithered pixel may not); none may reach 255."""
    ramp = TONE["key"] * np.geomspace(*RAMP, RAMP_STEPS)
    radiance = np.repeat(np.repeat(ramp[None, :, None], 3, axis=2), PATCH, axis=1).astype(np.float32)
    radiance = np.repeat(radiance, PATCH, axis=0)  # PATCH x PATCH grey pixels per step
    offset = -tone.auto_ev(radiance, TUNABLES)
    rgb, auto = tone.display(image(radiance), offset, TUNABLES)
    assert auto + offset == 0.0
    assert np.abs(rgb.astype(int) - rgb[..., :1]).max() <= 1  # grey stays grey (AgX's matrices: within a code, TM2)
    values = rgb[..., 0].reshape(PATCH, RAMP_STEPS, PATCH).mean(axis=(0, 2))
    assert np.all(np.diff(values) > 0), values
    # PBR Neutral (Suhayb's pick, Task 16) rolls off shorter than AgX: the top step sits at 253.6, where the dither
    # lifts single pixels by a code; the patches stay apart and below 255
    assert values.max() < 255, values
    clipped, _ = tone.display(image(radiance, "linear"), 0.0, TUNABLES)
    assert (clipped[0, :, 0] == 255).sum() > 1  # without the curve the highlights are flat


def test_AC_31_1_night_is_darker_but_adapts_partly():
    """The automatic exposure follows a darker image only partly: for an image 100 times darker it rises by
    log2(100^adaptation), so the night is brighter than at a fixed exposure and still darker than the day. Changed on
    purpose in Plan 3: the rule is `exposure_for`, of a metered or reflected average; a uniform grey's average is its
    luminance."""
    day_luminance = 10 * TONE["referenceLuminance"]
    night_luminance = day_luminance / NIGHT_RATIO
    assert night_luminance > 10 * TONE["luminanceFloor"]  # the floor plays no part here
    day_ev, night_ev = tone.exposure_for(day_luminance, TUNABLES), tone.exposure_for(night_luminance, TUNABLES)
    assert day_ev == pytest.approx(tone.auto_ev(grey(day_luminance), TUNABLES), abs=1e-5)
    assert night_ev - day_ev == pytest.approx(math.log2(NIGHT_RATIO ** TONE["adaptation"]), abs=EV_TOLERANCE)
    day, _ = tone.display(image(grey(day_luminance)), 0.0, TUNABLES)
    night, _ = tone.display(image(grey(night_luminance)), 0.0, TUNABLES)
    assert 0 < night.mean() < day.mean()


def test_auto_ev_is_log2_of_the_scale_k():
    """The plan's ruling: k = key / (L̄^a · L_ref^(1 − a)); for a uniform image L̄ is its luminance."""
    luminance = 3 * TONE["referenceLuminance"]
    a = TONE["adaptation"]
    k = TONE["key"] / (luminance ** a * TONE["referenceLuminance"] ** (1 - a))
    assert tone.auto_ev(grey(luminance), TUNABLES) == pytest.approx(math.log2(k), abs=1e-5)


@pytest.mark.parametrize("tonemap, curve", [("linear", lambda x: np.clip(x, 0, 1)), ("filmic", tone.filmic)])
def test_exposure_ev_plus_one_doubles_the_scale_before_the_curve(tonemap, curve):
    """`linear` and `filmic` scale by 2^exposure_EV, then apply their curve (a clip, or the filmic curve), then sRGB:
    +1 EV doubles the mid grey before the curve. Changed on purpose in Plan 3: every tonemap is dithered once to 8 bits,
    so the expected codes go through the same dither."""
    mid_grey = TONE["key"]
    for exposure_ev, factor in ((0.0, 1), (1.0, 2)):
        rgb, auto = tone.display(image(grey(mid_grey), tonemap), exposure_ev, TUNABLES)
        expected = tone.dither_quantise(255 * tone.srgb_encode(curve(grey(factor * mid_grey))))
        assert (rgb == expected).all(), (exposure_ev, rgb[0, 0], expected)
        assert auto == 0.0


def test_display_returns_the_auto_ev_only_for_auto():
    """`display` returns the automatic EV it used for `auto`, and 0.0 for `linear` and `filmic`. Changed on purpose in
    Plan 3: `auto` is no longer `filmic` at auto_EV + exposure_EV but AgX at that exposure (no white point here, so no
    white balance; no meter reading, so the reflected average)."""
    radiance = grey(TONE["referenceLuminance"])
    radiance[:, :2] *= 20  # some light and some shade
    for tonemap in ("linear", "filmic"):
        assert tone.display(image(radiance, tonemap), 0.5, TUNABLES)[1] == 0.0
    rgb, auto = tone.display(image(radiance), 0.5, TUNABLES)
    assert auto == tone.auto_ev(radiance, TUNABLES) != 0.0
    # the product curve: PBR Neutral since Suhayb's curve round (Plan 3 Task 16)
    assert np.array_equal(rgb, tone.dither_quantise(tone.srgb_encode(tone.pbr_neutral(
        radiance * np.float32(2.0 ** (auto + 0.5)))) * 255))


def test_unlit_excluded_pixels_do_not_move_auto_ev():
    """Pixels whose `exclude` value is 0.5 or more (the unlit materials, Task 9) are left out of L̄; below 0.5 they
    count."""
    luminance = TONE["referenceLuminance"]
    radiance = grey(luminance)
    with_panel = radiance.copy()
    with_panel[:, :2] = 1000 * luminance  # a bright unlit panel
    mask = np.zeros(SHAPE, dtype=np.float32)
    mask[:, :2] = 1.0
    alone = tone.auto_ev(radiance, TUNABLES)
    assert tone.auto_ev(with_panel, TUNABLES, mask) == pytest.approx(alone, abs=1e-6)
    assert tone.auto_ev(with_panel, TUNABLES, 0.5 * mask) == pytest.approx(alone, abs=1e-6)
    assert tone.auto_ev(with_panel, TUNABLES, 0.49 * mask) < alone - 1  # counted: the panel darkens the exposure
    assert tone.auto_ev(with_panel, TUNABLES) < alone - 1


def test_log_average_luminance_is_the_geometric_mean_with_a_floor():
    """`log_average_luminance` is the L̄ of auto_ev: exp(mean(log(max(Y, luminanceFloor)))), Y the Rec. 709
    luminance; a black pixel counts as the floor."""
    floor = TONE["luminanceFloor"]
    radiance = grey(0.02)
    radiance[:, :3] = 0.5  # half the pixels
    assert tone.log_average_luminance(radiance, TUNABLES) == pytest.approx(math.sqrt(0.02 * 0.5), rel=1e-5)
    assert tone.log_average_luminance(grey(0.0), TUNABLES) == pytest.approx(floor, rel=1e-5)
    red = np.zeros((*SHAPE, 3), dtype=np.float32)
    red[..., 0] = 1.0
    assert tone.log_average_luminance(red, TUNABLES) == pytest.approx(0.2126, rel=1e-5)  # Rec. 709's weight of red


def test_a_black_or_fully_excluded_image_gets_a_finite_exposure():
    """A black image (a night without lights, a job stopped before it rendered) stays black, and its auto_EV is a
    finite number, which JSON can carry. With every pixel excluded there is nothing to measure: L̄ is the reference
    luminance."""
    rgb, auto = tone.display(image(grey(0.0)), 0.0, TUNABLES)
    assert rgb.max() == 0 and math.isfinite(auto)
    everything = np.ones(SHAPE, dtype=np.float32)
    assert tone.auto_ev(grey(5.0), TUNABLES, everything) == pytest.approx(
        tone.auto_ev(grey(TONE["referenceLuminance"]), TUNABLES), abs=1e-5)


def with_bad_pixels(radiance):
    """A copy of `radiance` with a NaN pixel and an infinite one in its first row."""
    bad = radiance.copy()
    bad[0, 0] = np.nan
    bad[0, 1] = np.inf
    return bad


def test_non_finite_pixels_are_left_out_of_the_log_average():
    """One NaN or infinite pixel says nothing about the image's light: it is left out of L̄, instead of sending the
    whole measure back to L_ref."""
    reference = TONE["referenceLuminance"]
    radiance = grey(reference / 10)
    radiance[1:, :] = 10 * reference  # L̄ of the finite pixels is about 4 times L_ref, far from the fallback
    finite = np.ones(SHAPE, dtype=np.float32)
    finite[0, :2] = 0.0
    measured = tone.log_average_luminance(with_bad_pixels(radiance), TUNABLES)
    assert measured == pytest.approx(tone.log_average_luminance(radiance, TUNABLES, exclude=1 - finite), rel=1e-6)
    assert tone.auto_ev(with_bad_pixels(radiance), TUNABLES) == pytest.approx(
        tone.auto_ev(radiance, TUNABLES, exclude=1 - finite), abs=1e-6)
    assert tone.auto_ev(with_bad_pixels(radiance), TUNABLES) != pytest.approx(
        tone.auto_ev(grey(reference), TUNABLES), abs=0.5)  # not the nothing-to-measure fallback


@pytest.mark.parametrize("tonemap", tone.TONEMAPS)
def test_non_finite_pixels_tone_as_black(tonemap):
    """A NaN or infinite pixel tones as 0, so the 8-bit cast is defined (numpy would warn and give any value); the
    other pixels are toned as without it."""
    radiance = grey(TONE["referenceLuminance"])
    with warnings.catch_warnings():
        warnings.simplefilter("error")  # "invalid value encountered in cast" fails the test
        rgb, auto = tone.display(image(with_bad_pixels(radiance), tonemap), 0.5, TUNABLES)
    assert (rgb[0, :2] == 0).all()
    expected, _ = tone.display(image(radiance, tonemap), 0.5, TUNABLES)
    assert np.array_equal(rgb[0, 2:], expected[0, 2:]) and np.array_equal(rgb[1:], expected[1:])
    assert math.isfinite(auto)


def test_display_is_8_bit_rgb_top_row_first():
    radiance = grey(TONE["referenceLuminance"], (2, 3))
    radiance[0] *= 4  # the top row is the bright one
    rgb, _ = tone.display(image(radiance), 0.0, TUNABLES)
    assert rgb.shape == (2, 3, 3) and rgb.dtype == np.uint8
    assert (rgb[0] > rgb[1]).all()


def test_curves_at_known_points():
    """sRGB is IEC 61966-2-1's curve (linear below 0.0031308); filmic is Narkowicz's ACES fit, 0 at 0 and clipped to
    1."""
    assert tone.srgb_encode(np.float32(0.0)) == 0.0
    assert tone.srgb_encode(np.float32(1.0)) == pytest.approx(1.0, abs=1e-6)
    assert tone.srgb_encode(np.float32(0.0031308)) == pytest.approx(0.04045, abs=1e-5)  # both pieces meet here
    assert tone.srgb_encode(np.float32(0.5)) == pytest.approx(0.735357, abs=1e-5)
    assert tone.srgb_encode(np.float32(0.001)) == pytest.approx(0.01292, abs=1e-7)
    assert tone.filmic(np.float32(0.0)) == 0.0
    assert tone.filmic(np.float32(1.0)) == pytest.approx(2.54 / 3.16, abs=1e-6)
    assert tone.filmic(np.float32(100.0)) == 1.0


# Unlit materials (T11, AC-15-3): `display` puts their own colour back after toning, weighted by their coverage.
PANEL = (slice(1, 3), slice(2, 5))  # rows and columns of the unlit panel in the 4 x 6 test image
OWN = (0.9, 0.3, 0.1)  # the panel's colour, linear


def with_panel(radiance, coverage=1.0, colour=OWN, tonemap="auto"):
    """An image of `radiance` with a panel of this coverage and colour: the renderer's unlit layers, `radiance` as
    it is (the panel's own pixels are whatever the caller put there)."""
    mask = np.zeros(SHAPE, dtype=np.float32)
    mask[PANEL] = coverage
    paint = np.zeros((*SHAPE, 3), dtype=np.float32)
    paint[PANEL] = colour
    return LinearImage(radiance, mask, paint, tonemap)


def own_colour_8_bit(colour):
    """The brief's expected pixel: sRGB(colour) x 255, rounded."""
    return np.rint(tone.srgb_encode(np.clip(np.array(colour, dtype=np.float32), 0, 1)) * 255).astype(int)


@pytest.mark.parametrize("tonemap", tone.TONEMAPS)
@pytest.mark.parametrize("offset", [-1.0, 0.0, 1.0])
def test_AC_15_3_unlit_pixels_are_their_own_colour_at_any_exposure(tonemap, offset):
    """The panel's pixels are srgb_encode(colour) x 255 (within 2) whatever the exposure and the tonemap, and the
    pixels beside it are toned as without the panel."""
    radiance = grey(0.5)
    radiance[1:3, 2:5] = 1e-4  # a black unlit panel in the radiance: its own light is faint
    rgb, _ = tone.display(with_panel(radiance, tonemap=tonemap), offset, TUNABLES)
    assert np.abs(rgb[PANEL].astype(int) - own_colour_8_bit(OWN)).max() <= 2
    lit_only = grey(0.5)
    expected, _ = tone.display(image(lit_only, tonemap), offset, TUNABLES)
    outside = np.ones(SHAPE, dtype=bool)
    outside[PANEL] = False
    assert np.array_equal(rgb[outside], expected[outside])  # the panel does not take part in the exposure either


def test_AC_15_3_unlit_colour_is_clipped_to_the_display_range():
    """The colour is a display colour: above 1 it clips (5 is white, not an overflow), and a negative or non-finite
    value is black."""
    radiance = grey(0.5)
    rgb, _ = tone.display(with_panel(radiance, colour=(5.0, 0.3, 0.1)), 0.0, TUNABLES)
    assert np.abs(rgb[1, 2].astype(int) - own_colour_8_bit((1.0, 0.3, 0.1))).max() <= 1
    rgb, _ = tone.display(with_panel(radiance, colour=(-1.0, 0.3, np.nan)), 0.0, TUNABLES)
    assert np.abs(rgb[1, 2].astype(int) - own_colour_8_bit((0.0, 0.3, 0.0))).max() <= 1


@pytest.mark.parametrize("tonemap", ["filmic", "linear"])
@pytest.mark.parametrize("coverage", [0.25, 0.5, 0.75])
def test_AC_15_3_unlit_coverage_blends_over_the_true_background(tonemap, coverage):
    """R21. A pixel the unlit surface covers by m shows (1 - m) of the toned background and m of its colour. The film's
    radiance there is already (1 - m) x the background, so the background is toned un-weighted (radiance / (1 - m)) before
    the blend: weighted twice, an m = 0.5 edge came out 8 to 10 levels too dark. The exposure is fixed, so that covered
    pixels taking part in an automatic exposure (m below 0.5) change nothing."""
    background = 0.4  # linear, in the curve's middle for both tonemaps
    radiance = grey(background)
    radiance[PANEL] = (1 - coverage) * background  # what the film holds at a partly covered pixel
    rgb, _ = tone.display(with_panel(radiance, coverage, tonemap=tonemap), 0.0, TUNABLES)
    toned, _ = tone.display(image(grey(background), tonemap), 0.0, TUNABLES)  # the background alone, toned
    expected = (1 - coverage) * toned[PANEL].astype(float) + coverage * own_colour_8_bit(OWN)
    assert np.abs(rgb[PANEL] - expected).max() <= 1.0, (tonemap, coverage)
    outside = np.ones(SHAPE, dtype=bool)
    outside[PANEL] = False
    assert np.array_equal(rgb[outside], toned[outside])  # beside the surface nothing changes


def test_unlit_coverage_of_zero_and_one_change_nothing_else():
    """R21 at the ends: m = 1 shows the colour whatever the radiance there (even a huge or a NaN one: the background is
    not divided by 1 - m = 0), m just below 1 is the colour to within a level, and m = 0 is the image as it is."""
    radiance = grey(0.4)
    radiance[1, 2] = 1e6
    radiance[1, 3] = np.nan
    radiance[1, 4] = 0.4 * 1e-4  # almost covered: radiance / (1 - m) must not blow up
    mask = np.zeros(SHAPE, dtype=np.float32)
    mask[1, 2:4] = 1.0
    mask[1, 4] = 1.0 - 1e-4
    paint = np.zeros((*SHAPE, 3), dtype=np.float32)
    paint[1, 2:5] = OWN
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        rgb, _ = tone.display(LinearImage(radiance, mask, paint, "filmic"), 0.0, TUNABLES)
    for column in (2, 3, 4):
        assert np.abs(rgb[1, column].astype(int) - own_colour_8_bit(OWN)).max() <= 1, column
    untouched, _ = tone.display(image(grey(0.4), "filmic"), 0.0, TUNABLES)
    keep = np.ones(SHAPE, dtype=bool)
    keep[1, 2:5] = False
    assert np.array_equal(rgb[keep], untouched[keep])


def test_an_all_zero_mask_tones_as_an_image_without_unlit_layers():
    """A job whose scene has unlit materials that the camera does not see tones exactly as one without them."""
    radiance = grey(TONE["referenceLuminance"])
    radiance[0] *= 7
    empty = LinearImage(radiance, np.zeros(SHAPE, dtype=np.float32), np.zeros((*SHAPE, 3), dtype=np.float32), "auto")
    assert np.array_equal(tone.display(empty, 0.3, TUNABLES)[0], tone.display(image(radiance), 0.3, TUNABLES)[0])
    assert tone.display(empty, 0.3, TUNABLES)[1] == tone.display(image(radiance), 0.3, TUNABLES)[1]


def test_unlit_layers_in_a_non_contiguous_image_tone_the_same():
    """The renderer hands over the film's rows flipped (views with a negative stride): the composite must not care."""
    flat = with_panel(grey(0.5))
    stored = [np.ascontiguousarray(layer[::-1]) for layer in (flat.radiance, flat.unlit_mask, flat.unlit_colour)]
    views = LinearImage(stored[0][::-1], stored[1][::-1], stored[2][::-1], "auto")
    assert not views.unlit_colour.flags.c_contiguous
    assert np.array_equal(tone.display(views, 0.0, TUNABLES)[0], tone.display(flat, 0.0, TUNABLES)[0])


def test_non_finite_unlit_layers_tone_as_defined_pixels():
    """The 8-bit cast must stay defined for a NaN or infinite colour or mask (as for the radiance)."""
    radiance = grey(0.5)
    damaged = with_panel(radiance)
    damaged.unlit_colour[1, 2] = np.nan
    damaged.unlit_colour[1, 3] = np.inf
    damaged.unlit_mask[2, 2] = np.nan
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        rgb, auto = tone.display(damaged, 0.0, TUNABLES)
    assert rgb.dtype == np.uint8 and math.isfinite(auto)


# The sky at its own colour (AC-12-3): where the camera sees the sky picture (directly or through glass) the image carries
# its coverage s, the picture's own colour D (sRGB, 0 to 1) and the radiance the sky puts in the pixel, S. The sky is
# toned out of the pixel and D put in, as the unlit materials' colour is, after them.
WINDOW = (slice(0, 2), slice(1, 4))  # rows and columns of the sky in the 4 x 6 test image
PICTURE = (0.3, 0.55, 0.9)  # the picture's colour there, sRGB
SKY_RADIANCE = 2e4  # the sky's radiance through a window by day, linear: far above the room's


def with_sky(radiance, coverage=1.0, sky=SKY_RADIANCE, colour=PICTURE, tonemap="auto", unlit=None):
    """`radiance` as it is, with the sky layers over WINDOW: coverage s, colour D and radiance S = s x `sky` (the sky's
    share of the pixel). `unlit` is (mask, colour) layers to add, or None."""
    mask = np.zeros(SHAPE, dtype=np.float32)
    mask[WINDOW] = coverage
    picture = np.zeros((*SHAPE, 3), dtype=np.float32)
    picture[WINDOW] = colour
    seen = np.zeros((*SHAPE, 3), dtype=np.float32)
    seen[WINDOW] = coverage * sky
    unlit_mask, unlit_colour = (None, None) if unlit is None else unlit
    return LinearImage(radiance, unlit_mask, unlit_colour, tonemap, mask, picture, seen)


def picture_8_bit(colour=PICTURE):
    """The brief's expected pixel: the picture's own sRGB colour x 255, rounded."""
    return np.rint(np.clip(np.array(colour, dtype=np.float32), 0, 1) * 255).astype(int)


@pytest.mark.parametrize("tonemap", tone.TONEMAPS)
@pytest.mark.parametrize("offset", [-1.0, 0.0, 1.0])
def test_AC_12_3_sky_pixels_are_the_pictures_colour_at_any_exposure(tonemap, offset):
    """Where the sky covers the pixel the image shows the picture's colour as it is (no curve), within a level, whatever
    the exposure and the tonemap; the pixels beside it are toned as without the sky, which takes no part in the automatic
    exposure either."""
    radiance = grey(0.5)
    radiance[WINDOW] = SKY_RADIANCE
    rgb, _ = tone.display(with_sky(radiance, tonemap=tonemap), offset, TUNABLES)
    assert np.abs(rgb[WINDOW].astype(int) - picture_8_bit()).max() <= 1
    expected, _ = tone.display(image(grey(0.5), tonemap), offset, TUNABLES)
    outside = np.ones(SHAPE, dtype=bool)
    outside[WINDOW] = False
    assert np.array_equal(rgb[outside], expected[outside])


@pytest.mark.parametrize("tonemap", ["filmic", "linear"])
@pytest.mark.parametrize("coverage", [0.25, 0.5, 0.75])
def test_AC_12_3_sky_coverage_blends_over_the_true_background(tonemap, coverage):
    """Review focus 2: a pixel a window frame covers in part holds (1 - s) x the frame and s x the sky; the sky's share S
    is taken out before the frame is un-weighted, so the pixel shows (1 - s) of the toned frame and s of the picture's
    colour, within a level. Left in, the sky (10^5 times the frame) would tone the pixel white: a halo round every
    frame."""
    frame = 0.4  # linear, in the curve's middle for both tonemaps
    radiance = grey(frame)
    radiance[WINDOW] = (1 - coverage) * frame + coverage * SKY_RADIANCE
    rgb, _ = tone.display(with_sky(radiance, coverage, tonemap=tonemap), 0.0, TUNABLES)
    toned, _ = tone.display(image(grey(frame), tonemap), 0.0, TUNABLES)
    expected = (1 - coverage) * toned[WINDOW].astype(float) + coverage * picture_8_bit()
    assert np.abs(rgb[WINDOW] - expected).max() <= 1.0, (tonemap, coverage)
    halo = with_sky(radiance, coverage, tonemap=tonemap)
    halo.sky_radiance = None  # nothing taken out: what the test guards against
    assert (tone.display(halo, 0.0, TUNABLES)[0][WINDOW] - expected).min() > 10  # brighter: toward white


def test_AC_12_3_the_sky_comes_after_the_unlit_layer():
    """A pixel shared by an unlit surface (u), the sky (s) and a frame: (1 - u - s) x the toned frame + u x the unlit
    colour + s x the picture's colour; the un-weighting divides by 1 - u - s."""
    frame, u, s = 0.4, 0.3, 0.5
    radiance = grey(frame)
    radiance[WINDOW] = (1 - u - s) * frame + s * SKY_RADIANCE  # the unlit surface adds nothing of its own
    unlit_mask = np.zeros(SHAPE, dtype=np.float32)
    unlit_mask[WINDOW] = u
    unlit_colour = np.zeros((*SHAPE, 3), dtype=np.float32)
    unlit_colour[WINDOW] = OWN
    rgb, _ = tone.display(with_sky(radiance, s, tonemap="filmic", unlit=(unlit_mask, unlit_colour)), 0.0, TUNABLES)
    toned, _ = tone.display(image(grey(frame), "filmic"), 0.0, TUNABLES)
    expected = (1 - u - s) * toned[WINDOW].astype(float) + u * own_colour_8_bit(OWN) + s * picture_8_bit()
    assert np.abs(rgb[WINDOW] - expected).max() <= 1.0


def test_AC_12_3_sky_pixels_leave_the_automatic_exposure():
    """auto_EV leaves out the pixels the sky covers by half or more, as it does unlit ones: the image's exposure is that
    of the room alone. A pixel covered by less than half still counts."""
    room = grey(TONE["referenceLuminance"] / 7)
    radiance = room.copy()
    radiance[WINDOW] = SKY_RADIANCE
    _, auto = tone.display(with_sky(radiance), 0.0, TUNABLES)
    assert auto == pytest.approx(tone.auto_ev(room, TUNABLES))
    _, auto_partly = tone.display(with_sky(radiance, coverage=0.4), 0.0, TUNABLES)
    assert auto_partly < auto - 1  # the bright pixels now count: a darker exposure


def test_a_sky_mask_of_zero_tones_as_an_image_without_sky_layers():
    """A day job whose camera sees no sky (an inside view) tones exactly as one without the layers."""
    radiance = grey(TONE["referenceLuminance"])
    radiance[0] *= 7
    empty = with_sky(radiance, coverage=0.0)
    assert np.array_equal(tone.display(empty, 0.3, TUNABLES)[0], tone.display(image(radiance), 0.3, TUNABLES)[0])
    assert tone.display(empty, 0.3, TUNABLES)[1] == tone.display(image(radiance), 0.3, TUNABLES)[1]


def test_non_finite_sky_layers_tone_as_defined_pixels():
    """The 8-bit cast stays defined for a NaN or infinite sky colour, radiance or mask."""
    radiance = grey(0.5)
    radiance[WINDOW] = SKY_RADIANCE
    damaged = with_sky(radiance, coverage=0.6)
    damaged.sky_colour[0, 1] = np.nan
    damaged.sky_colour[0, 2] = np.inf
    damaged.sky_radiance[1, 1] = np.nan
    damaged.sky_radiance[1, 2] = -np.inf
    damaged.sky_mask[1, 3] = np.nan
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        rgb, auto = tone.display(damaged, 0.0, TUNABLES)
    assert rgb.dtype == np.uint8 and math.isfinite(auto)


def test_srgb_decode_undoes_srgb_encode():
    """The engine tints the picture's colour through glass in linear light: decode, scale, encode."""
    values = np.linspace(0, 1, 101, dtype=np.float32)
    assert tone.srgb_encode(tone.srgb_decode(values)) == pytest.approx(values, abs=1e-6)
    assert tone.srgb_decode(np.float32(0.5)) == pytest.approx(0.214041, abs=1e-6)


def test_left_out_names_the_pixels_the_automatic_exposure_leaves_out():
    """tone.left_out (also compare.py's L-bar): the unlit coverage alone as before, the sky's alone, or the larger of
    the two; None for an image with neither."""
    unlit = with_panel(grey(0.5))
    assert tone.left_out(unlit) is unlit.unlit_mask
    sky = with_sky(grey(0.5), coverage=0.7)
    assert tone.left_out(sky) is sky.sky_mask
    both = with_sky(grey(0.5), coverage=0.7, unlit=(unlit.unlit_mask, unlit.unlit_colour))
    assert np.array_equal(tone.left_out(both), np.maximum(unlit.unlit_mask, both.sky_mask))
    assert tone.left_out(image(grey(0.5))) is None


def test_AC_12_3_a_nan_sky_coverage_covers_nothing_beside_an_unlit_layer():
    """T3 M1: with an unlit layer in the image, a sky coverage that is NaN covers nothing (the pixel keeps its toned
    background), as without one; np.fmin had taken the unlit surface's leftover, 1 - u, for it: the picture's colour
    in full."""
    radiance = grey(0.4)
    unlit_mask = np.zeros(SHAPE, dtype=np.float32)
    unlit_colour = np.zeros((*SHAPE, 3), dtype=np.float32)
    damaged = with_sky(radiance, coverage=0.0, tonemap="filmic", unlit=(unlit_mask, unlit_colour))
    damaged.sky_mask[0, 1] = np.nan
    rgb, _ = tone.display(damaged, 0.0, TUNABLES)
    plain, _ = tone.display(image(grey(0.4), "filmic"), 0.0, TUNABLES)
    assert np.array_equal(rgb[0, 1], plain[0, 1])


def with_glass(radiance, transmission, colour=PICTURE):
    """`radiance` with the sky layers over WINDOW seen through glass that passes `transmission` (its clearest channel):
    coverage 1, the picture's colour through the glass's hue (here grey glass: the picture's own) and the transmission
    layer."""
    seen = with_sky(radiance, colour=colour)
    glass = np.zeros(SHAPE, dtype=np.float32)
    glass[WINDOW] = transmission
    seen.sky_transmission = glass
    return seen


def test_AC_12_3_glass_shows_the_pictures_colour_undimmed_unless_switched_to_the_physical_variant(monkeypatch):
    """Ruling R20: through glass the composite shows the picture's colour with the glass's hue only (the transmission
    layer is not applied); tone.GLASS_DIMS_THE_SKY, the one-line switch for the physical variant Suhayb was shown, dims
    it by the glass in linear light, srgb(T x lin(D)), within a level. An image without the transmission layer (Task 3's
    final.npz) shows the colour as it is either way."""
    radiance = grey(0.5)
    radiance[WINDOW] = SKY_RADIANCE
    rgb, _ = tone.display(with_glass(radiance, 0.6), 0.0, TUNABLES)
    assert np.abs(rgb[WINDOW].astype(int) - picture_8_bit()).max() <= 1
    monkeypatch.setattr(tone, "GLASS_DIMS_THE_SKY", True)
    dimmed, _ = tone.display(with_glass(radiance, 0.6), 0.0, TUNABLES)
    physical = tone.srgb_encode(0.6 * tone.srgb_decode(np.array(PICTURE))) * 255
    assert np.abs(dimmed[WINDOW] - physical).max() <= 1
    older, _ = tone.display(with_sky(radiance), 0.0, TUNABLES)
    assert np.abs(older[WINDOW].astype(int) - picture_8_bit()).max() <= 1


# ---- Plan 3 Task 3: AgX, PBR Neutral, the dither (AC-31-4) ----

from sunroom_render import colorimetry  # noqa: E402

AGX_OUTSET_EVIDENCE = [[1.19687900512017, -0.0980208811401368, -0.0990297440797205],
                       [-0.0528968517574562, 1.15190312990417, -0.0989611768448433],
                       [-0.0529716355144438, -0.0980434501171241, 1.15107367264116]]  # evidence "AgX engineer's recipe"
TM5_ANCHORS = {-8: 3, -6: 9, -4: 27, -2: 68, 0: 127, 2: 188, 4: 232, 6: 251}  # stops from 0.18 -> code (evidence TM5)
ANCHOR_TOLERANCE = 2  # codes
TOP_OF_RANGE = 16.3  # 0.18 x 2^6.5, the top of AgX's log range: it must reach (nearly) 255
HUE_SWEEP_STOPS = np.arange(-3, 5.01, 0.5)  # stops from 0.18, in half stops (spec §5.6)
HUE_SWEEP_COLOURS = {"R": (1, 0, 0), "G": (0, 1, 0), "B": (0, 0, 1), "C": (0, 1, 1), "M": (1, 0, 1), "Y": (1, 1, 0),
                     "orange": (1, 0.35, 0.05)}
# the hue measure: only steps whose Oklab chroma is at least this count, because the correct fade to white is not drift
HUE_CHROMA_FLOOR = 0.02


def sweep(colour):
    """`colour` scaled to luminance 0.18 x 2^s for each s of HUE_SWEEP_STOPS, (steps, 3)."""
    c = np.asarray(colour, dtype=float)
    c = c / (colorimetry.REC709_Y @ c)
    return np.array([0.18 * 2.0 ** s * c for s in HUE_SWEEP_STOPS])


# each curve of `auto` as display values: AgX is display-encoded; PBR Neutral is linear and gets sRGB (the final review:
# the automatic TM2, TM4 and CW8 checks must guard the curve that ships, PBR Neutral, as well as AgX)
CURVE_DISPLAY = {"agx": tone.agx, "neutral": lambda x: tone.srgb_encode(tone.pbr_neutral(x))}


def hue_drift(colour, curve="agx") -> float:
    """The largest Oklab hue change of `colour`'s sweep through `curve`, against its hue at the first step, in degrees,
    over the steps whose chroma is at least HUE_CHROMA_FLOOR."""
    lab = colorimetry.oklab(tone.srgb_decode(CURVE_DISPLAY[curve](sweep(colour))))
    chroma = np.hypot(lab[:, 1], lab[:, 2])
    hue = np.degrees(np.arctan2(lab[:, 2], lab[:, 1]))
    drift = (hue - hue[0] + 180) % 360 - 180
    return float(np.abs(drift[chroma >= HUE_CHROMA_FLOOR]).max())


def test_AC_31_4_agx_outset_matches_the_evidence():
    np.testing.assert_allclose(tone.AGX_OUTSET, AGX_OUTSET_EVIDENCE, rtol=0, atol=1e-9)


def test_AC_31_4_tm7_mid_grey_reads_127_once_encoded():
    """AgX's output is already display-encoded, about gamma 2.2 (not the piecewise sRGB curve): 18 % grey reads 127.
    Encoding it again with sRGB would read at least 180, so a double encode cannot hide (TM7)."""
    once = tone.agx(np.full(3, 0.18))
    assert abs(once * 255 - 127).max() <= 1, once * 255
    assert (tone.srgb_encode(once) * 255).min() >= 180


def test_AC_31_4_tm5_tm6_grey_ramp_follows_the_agx_anchors():
    for stops, code in TM5_ANCHORS.items():
        got = tone.agx(np.full(3, 0.18 * 2.0 ** stops)) * 255
        assert abs(got - code).max() <= ANCHOR_TOLERANCE, (stops, got, code)
    assert (tone.agx(np.full(3, TOP_OF_RANGE)) * 255).min() >= 254.5


@pytest.mark.parametrize("curve", tone.CURVES)
def test_AC_31_4_tm2_greys_stay_grey(curve):
    greys = np.repeat(np.geomspace(1e-4, 100, 256)[None, :, None], 3, axis=2)  # one row of 256 grey pixels
    codes = tone.dither_quantise(CURVE_DISPLAY[curve](greys) * 255).astype(int)
    assert max(np.abs(codes[..., 0] - codes[..., 1]).max(), np.abs(codes[..., 1] - codes[..., 2]).max()) <= 2


@pytest.mark.parametrize("curve", tone.CURVES)
def test_AC_31_4_tm4_cw8_hue_drift_stays_within_the_limit(curve):
    limit = TUNABLES["checks"]["hueDriftMax_deg"]
    drifts = {name: hue_drift(colour, curve) for name, colour in HUE_SWEEP_COLOURS.items()}
    print(f"{curve} hue drift, degrees:", {name: round(d, 2) for name, d in drifts.items()})
    assert max(drifts.values()) <= limit, drifts


@pytest.mark.parametrize("curve", tone.CURVES)
def test_AC_31_4_cw8_orange_goes_pale_not_yellow(curve):
    """Across the sweep orange brightens in every channel and keeps R >= G >= B: it fades toward white. Plain clipping
    gives (255, 255, 106) at +4 stops, a yellow."""
    codes = CURVE_DISPLAY[curve](sweep(HUE_SWEEP_COLOURS["orange"]))
    assert np.all(np.diff(codes, axis=0) >= 0), codes
    assert np.all(codes[:, 0] >= codes[:, 1]) and np.all(codes[:, 1] >= codes[:, 2]), codes


def test_AC_31_4_pbr_neutral_anchors():
    assert abs(tone.srgb_encode(tone.pbr_neutral(np.full(3, 0.18))) * 255 - 105).max() <= 1
    base = np.array([0.5, 0.2, 0.1])  # every channel in 0.08-0.76: reproduced, less the 4 % specular offset
    np.testing.assert_allclose(tone.pbr_neutral(base), base - 0.04, atol=1e-12)
    assert abs(np.round(tone.srgb_encode(tone.pbr_neutral(np.full(3, 1.44))) * 255) - 248).max() <= 1


def test_AC_31_4_neutral_matching_ev_matches_agx_mid_grey():
    ev = tone.neutral_matching_ev()
    assert 0.4 <= ev <= 0.8, ev
    neutral = tone.srgb_encode(tone.pbr_neutral(np.full(3, 0.18 * 2.0 ** ev))) * 255
    assert abs(neutral - tone.agx(np.full(3, 0.18)) * 255).max() <= 0.5


def test_AC_31_4_iq7_the_dither_is_present_unbiased_and_deterministic(monkeypatch):
    flat = np.full((128, 128, 3), 100.3)
    once = tone.dither_quantise(flat)
    assert once.dtype == np.uint8
    assert abs(once.mean() - 100.3) <= 0.05, once.mean()
    assert set(np.unique(once)) <= {99, 100, 101} and len(np.unique(once)) > 1
    assert np.all(once[..., 0] == once[..., 1]) and np.all(once[..., 1] == once[..., 2])  # one value per pixel
    np.testing.assert_array_equal(tone.dither_quantise(flat), once)
    codes = np.random.default_rng(3).uniform(0, 255, (70, 90, 3))
    np.testing.assert_array_equal(tone.dither_quantise(codes, np.ones((70, 90))), (codes + 0.5).astype(np.uint8))
    monkeypatch.setattr(tone, "DITHER", False)
    np.testing.assert_array_equal(tone.dither_quantise(codes), (codes + 0.5).astype(np.uint8))


def test_AC_31_4_iq7_the_dither_keeps_black_black_and_clipped_white_white():
    """A pixel that is black in every channel (a job stopped before it rendered, a night without light) stays exactly 0,
    and one at 255 in every channel stays 255: the dither has nothing to smooth there, and noise would only lift black
    or dim a clipped white."""
    codes = np.full((70, 90, 3), 0.0)
    codes[:, 45:] = 255.0
    np.testing.assert_array_equal(tone.dither_quantise(codes), codes.astype(np.uint8))
    clipped = tone.srgb_encode(np.ones((70, 90, 3), dtype=np.float32)) * 255  # float32 rounding: 254.99998, not 255
    assert np.all(tone.dither_quantise(clipped) == 255)


# ---- Plan 3 Task 5: display() for auto is white balance, the incident meter, AgX, put-back, dither ----

from dataclasses import replace  # noqa: E402

from sunroom_render import white_point  # noqa: E402

D = TONE["whiteBalanceDegree"]
NEUTRAL_MID_GREY = 105  # PBR Neutral's code for 18 % grey (evidence TM7): 0.18 - 0.04 = 0.14, sRGB-encoded
# PBR Neutral's grey ramp (its formula, then sRGB): stops from 0.18 -> code, the product curve's TM5/TM6 anchors
NEUTRAL_ANCHORS = {-4: 3, -2: 30, 0: 105, 2: 215, 3: 248, 4: 252, 6: 254}


def product(x):
    """The product curve's display values (PBR Neutral, sRGB-encoded), for the oracles of `auto`."""
    return tone.srgb_encode(tone.pbr_neutral(x))


def test_AC_31_4_pbr_neutral_ships_as_the_product_curve():
    """Suhayb's curve round (Plan 3 Task 16, 23 Nov 2026): PBR Neutral won 5 pairs to AgX's 0 (2 can't tell)."""
    assert tone.PRODUCT_CURVE == "neutral"


def test_AC_31_4_tm5_tm6_tm7_the_product_grey_ramp_follows_the_neutral_anchors():
    """A grey card at each stop from 0.18, metered at the reference light, through `display` (dithered): within 1 code
    of PBR Neutral's anchors; +3 stops (1.44) reads 248."""
    reference = 50.0
    tunables = tunables_with(referenceLuminance=reference)
    for stops, code in NEUTRAL_ANCHORS.items():
        card = grey(reference * 2.0 ** stops, (16, 16))  # after exposure: 0.18 x 2^stops
        rgb, _ = tone.display(replace(image(card), metered_luminance=reference), 0.0, tunables)
        assert abs(rgb.astype(float).mean() - code) <= 1, (stops, rgb.mean(), code)


COOL_WHITE = np.array([1.2, 1.0, 0.7])  # not neutral; scaled to Y = 1 where used


def unit_y(rgb):
    rgb = np.asarray(rgb, dtype=float)
    return (rgb / (colorimetry.REC709_Y @ rgb)).astype(np.float32)


def tunables_with(**tone_values):
    return {**TUNABLES, "tone": {**TONE, **tone_values}}


def random_radiance(shape=(16, 16), scale=300.0, seed=5):
    return (np.random.default_rng(seed).random((*shape, 3)) * scale).astype(np.float32)


def test_AC_31_4_auto_is_white_balance_exposure_agx_then_dither():
    radiance = random_radiance()
    w, metered, ev = unit_y(COOL_WHITE), 42.0, 0.4
    img = replace(image(radiance), white_point=w, metered_luminance=metered)
    rgb, auto = tone.display(img, ev, TUNABLES)
    assert auto == tone.exposure_for(metered, TUNABLES)
    scaled = colorimetry.adapt(radiance, w, D) * np.float32(2.0 ** (tone.exposure_for(metered, TUNABLES) + ev))
    np.testing.assert_array_equal(rgb, tone.dither_quantise(tone.srgb_encode(tone.pbr_neutral(scaled)) * 255, None))


def test_AC_31_3_without_a_white_point_auto_tones_unbalanced():
    radiance = random_radiance()
    without, auto_without = tone.display(image(radiance), 0.0, TUNABLES)
    neutral, auto_neutral = tone.display(replace(image(radiance), white_point=np.ones(3, dtype=np.float32)), 0.0,
                                         TUNABLES)
    np.testing.assert_array_equal(without, neutral)
    assert auto_without == pytest.approx(auto_neutral, abs=1e-6)


def test_AC_31_3_exposure_for_is_the_partial_adaptation_formula_and_nan_counts_as_l_ref():
    a, reference, key = TONE["adaptation"], TONE["referenceLuminance"], TONE["key"]
    assert tone.exposure_for(50.0, TUNABLES) == pytest.approx(
        math.log2(key) - a * math.log2(50.0) - (1 - a) * math.log2(reference))
    assert tone.exposure_for(math.nan, TUNABLES) == pytest.approx(math.log2(key / reference))
    assert tone.auto_ev(grey(50.0), TUNABLES) == pytest.approx(tone.exposure_for(50.0, TUNABLES), abs=1e-5)


def frame_pixel_image(coverage, background, sky_light, sky_colour, w, metered):
    shape = (4, 6)
    sky = np.full(shape, coverage, dtype=np.float32)
    radiance = ((1 - coverage) * np.broadcast_to(background, (*shape, 3)) + sky_light).astype(np.float32)
    return LinearImage(radiance, None, None, "auto", sky, np.broadcast_to(sky_colour, (*shape, 3)).astype(np.float32),
                       np.broadcast_to(sky_light, (*shape, 3)).astype(np.float32), np.ones(shape, dtype=np.float32),
                       white_point=w, metered_luminance=metered)


def test_AC_12_3_a_partly_covered_frame_pixel_tones_like_its_balanced_background():
    """Spec §5.2: white balance adapts the radiance and the sky's radiance alike, so the sky take-out stays M(R - S).
    Taking the unadapted S out would leave (M - I)S, a coloured fringe round the frames."""
    coverage, metered = 0.4, 30.0
    background = np.array([40.0, 30.0, 20.0], dtype=np.float32)
    sky_light = np.array([9000.0, 12000.0, 16000.0], dtype=np.float32)
    sky_colour = np.array([0.4, 0.6, 0.9], dtype=np.float32)
    w = unit_y(COOL_WHITE)
    img = frame_pixel_image(coverage, background, sky_light, sky_colour, w, metered)
    rgb, auto = tone.display(img, 0.0, TUNABLES)
    scale = np.float32(2.0 ** auto)
    expected = (1 - coverage) * product(colorimetry.adapt(background, w, D) * scale) * 255 + coverage * sky_colour * 255
    assert np.abs(rgb.astype(float) - expected).max() <= 1, (rgb[0, 0], expected)
    m = colorimetry.adaptation_matrix(w, D)
    wrong_rest = np.maximum(m @ ((1 - coverage) * background + sky_light) - sky_light, 0) * scale / (1 - coverage)
    wrong = (1 - coverage) * product(wrong_rest) * 255 + coverage * sky_colour * 255
    assert np.abs(wrong - expected).max() >= 3, (wrong, expected)  # the values chosen tell the two apart


def test_AC_31_3_sky_and_unlit_pictures_are_not_white_balanced():
    shape = (4, 6)
    w = unit_y(COOL_WHITE)
    radiance = random_radiance(shape)
    unlit_mask = np.zeros(shape, dtype=np.float32)
    unlit_mask[:2] = 1.0
    unlit_colour = np.broadcast_to(np.float32([0.7, 0.2, 0.05]), (*shape, 3)).copy()
    sky_mask = np.zeros(shape, dtype=np.float32)
    sky_mask[2:] = 1.0
    sky_colour = np.broadcast_to(np.float32([0.3, 0.55, 0.85]), (*shape, 3)).copy()
    img = LinearImage(radiance, unlit_mask, unlit_colour, "auto", sky_mask, sky_colour, radiance * 0.9,
                      np.ones(shape, dtype=np.float32), white_point=w, metered_luminance=20.0)
    rgb, _ = tone.display(img, 0.0, TUNABLES)
    np.testing.assert_array_equal(rgb[:2], np.floor(tone.srgb_encode(unlit_colour[:2]) * 255 + 0.5))
    np.testing.assert_array_equal(rgb[2:], np.floor(sky_colour[2:] * 255 + 0.5))


@pytest.mark.parametrize("adaptation", [0.0, 0.5, 1.0])
def test_AC_31_1_an_18_percent_card_at_the_reference_light_reads_mid_grey(adaptation):
    """Under the product curve, PBR Neutral since Suhayb's pick (key 0.18 stays: the mid-grey rule is on scene-linear
    values), an 18 % card under the reference light reads 105 (TM7 for Neutral; AgX read it 127)."""
    light = 60.0
    reading = white_point.GREY_CARD * light
    card = grey(0.18 * light, (16, 16))
    tunables = tunables_with(adaptation=adaptation, referenceLuminance=reading)
    rgb, _ = tone.display(replace(image(card), metered_luminance=reading), 0.0, tunables)
    assert abs(rgb.astype(int) - NEUTRAL_MID_GREY).max() <= 1, np.unique(rgb)


def test_AC_31_1_white_paint_reads_lighter_than_dark_wood_under_the_same_light():
    light, shape = np.float32(50.0), (32, 32)
    means = []
    for colour in ((0.8, 0.8, 0.8), (0.25, 0.15, 0.08)):
        albedo = np.broadcast_to(np.float32(colour), (*shape, 3)).copy()
        radiance = albedo * light
        metering = white_point.meter(radiance * 0.5, albedo, np.zeros_like(albedo), radiance, None, None, TUNABLES)
        img = replace(image(radiance), white_point=metering.white, metered_luminance=metering.luminance)
        rgb, _ = tone.display(img, 0.0, TUNABLES)
        means.append(float(tone.luminance(tone.srgb_decode(rgb / 255.0)).mean()))
    assert means[0] >= 2 * means[1], means


def test_AC_31_4_the_curve_keyword_tones_auto_with_pbr_neutral():
    radiance = random_radiance()
    img = replace(image(radiance), metered_luminance=25.0)
    rgb, auto = tone.display(img, -0.3, TUNABLES, curve="neutral")
    scaled = radiance * np.float32(2.0 ** (auto - 0.3))
    np.testing.assert_array_equal(rgb, tone.dither_quantise(tone.srgb_encode(tone.pbr_neutral(scaled)) * 255))
    np.testing.assert_array_equal(tone.display(img, -0.3, TUNABLES, curve="neutral")[0],
                                  tone.display(img, -0.3, TUNABLES)[0])  # the product curve since Task 16
    with pytest.raises(ValueError):
        tone.display(img, 0.0, TUNABLES, curve="aces")


def test_AC_31_4_cw7_colour_chart_is_reported():
    """Spec §5.6: the 24 ColorChecker patches through `display` at scale 1. Reported, no pass mark: AgX desaturates
    mid-tone colours by design, PBR Neutral keeps them (the eye verdict decides, CW7)."""
    block = 8
    chart = tone.srgb_decode(colorimetry.COLORCHECKER_SRGB8 / 255.0).astype(np.float32)
    radiance = np.repeat(np.repeat(chart[None, :, :], block, axis=0), block, axis=1)  # (8, 24 x 8, 3)
    key = TONE["key"]
    img = replace(image(radiance), metered_luminance=key)
    tunables = tunables_with(referenceLuminance=key)
    truth = colorimetry.lab_from_rgb(chart)
    means = {}
    for curve in ("agx", "neutral"):
        rgb, auto = tone.display(img, 0.0, tunables, curve=curve)
        assert auto == pytest.approx(0.0, abs=1e-12)
        patches = rgb.reshape(block, 24, block, 3).mean(axis=(0, 2)) / 255.0
        delta = colorimetry.delta_e2000(colorimetry.lab_from_rgb(tone.srgb_decode(patches)), truth)
        assert np.all(np.isfinite(delta))
        means[curve] = (float(delta.mean()), float(delta.max()))
    print("CW7 colour chart, mean / max dE2000:", means)
    assert means["neutral"][0] < means["agx"][0]


def test_filmic_and_linear_ignore_the_white_point_and_the_meter():
    radiance = random_radiance()
    for tonemap in ("filmic", "linear"):
        plain = tone.display(image(radiance, tonemap), -6.0, TUNABLES)
        recorded = tone.display(replace(image(radiance, tonemap), white_point=unit_y(COOL_WHITE),
                                        metered_luminance=5.0), -6.0, TUNABLES)
        np.testing.assert_array_equal(plain[0], recorded[0])
        assert plain[1] == recorded[1] == 0.0


def test_AC_31_3_record_says_how_the_image_was_toned():
    w = unit_y(COOL_WHITE)
    incident = tone.record(replace(image(random_radiance()), white_point=w, metered_luminance=12.5), -5.0, 0.3,
                           TUNABLES)
    assert incident == {"curve": tone.PRODUCT_CURVE, "key": TONE["key"], "adaptation": TONE["adaptation"],
                        "referenceLuminance": TONE["referenceLuminance"], "whiteBalanceDegree": D,
                        "meteredLuminance": 12.5, "meter": "incident", "whitePoint": w.tolist(), "autoEV": -5.0,
                        "exposureEV": 0.3, "skyPaintFactor": None, "viewFactor": None}
    reflected = tone.record(image(random_radiance()), -4.0, 0.0, TUNABLES, curve="neutral")
    assert reflected["meter"] == "reflected" and reflected["whitePoint"] is None
    assert reflected["whiteBalanceDegree"] == 0.0 and reflected["curve"] == "neutral"


def test_AC_12_3_a_frame_pixel_before_a_saturated_sky_tones_like_its_balanced_background():
    """The take-out is M(R - S) exactly, even where M S leaves the gamut: a saturated blue sky under a warm white point
    gets a negative red after adaptation, and clipping M R and M S apart before subtracting puts the sky's clipped part
    into the background (the window rims' halo, Plan 3 Task 6). Negatives are clipped after the take-out."""
    coverage, metered = 0.4, 30.0
    background = np.array([40.0, 30.0, 20.0], dtype=np.float32)
    sky_light = np.array([100.0, 2500.0, 20000.0], dtype=np.float32)
    sky_colour = np.array([0.2, 0.4, 0.95], dtype=np.float32)
    w = unit_y(COOL_WHITE)
    m = colorimetry.adaptation_matrix(w, D)
    assert (m @ sky_light).min() < 0  # the case this test is about
    img = frame_pixel_image(coverage, background, sky_light, sky_colour, w, metered)
    rgb, auto = tone.display(img, 0.0, TUNABLES)
    scale = np.float32(2.0 ** auto)
    expected = (1 - coverage) * product(colorimetry.adapt(background, w, D) * scale) * 255 + coverage * sky_colour * 255
    assert np.abs(rgb.astype(float) - expected).max() <= 1, (rgb[0, 0], expected)


# ---- Plan 6 Task 6: the painted sky below the horizon (AC-12-3, TH-11) ----
# Below the horizon the sky picture the windows show is dimmed by the twilight factor t(e), a factor of `final.npz`
# (`sky_paint_factor`); above it, and in a file that has none (renderer 0.6.0 and before), it is the picture as it is.
PAINT_FACTOR = 0.25  # any factor below 1: the test is of the arithmetic, the engine test reads t(e) from the tables


def code_to_linear(code):
    return tone.srgb_decode(code.astype(np.float64) / 255)


def test_AC_12_3_the_painted_sky_is_dimmed_by_the_paint_factor_in_linear_light():
    """One image with sky layers toned at factor 1.0 and at 0.25: where the sky covers the pixel the picture's linear
    light is 0.25 of what it was (within one code), where it does not the codes are equal (the room keeps its
    exposure: the sky is left out of the automatic one). A factor of 1 or more is the picture as it is."""
    radiance = grey(0.5)
    radiance[WINDOW] = SKY_RADIANCE
    plain = tone.display(replace(with_sky(radiance), sky_paint_factor=1.0), 0.0, TUNABLES)[0]
    dimmed = tone.display(replace(with_sky(radiance), sky_paint_factor=PAINT_FACTOR), 0.0, TUNABLES)[0]
    assert np.abs(plain[WINDOW].astype(int) - picture_8_bit()).max() <= 1
    wanted = tone.srgb_encode(PAINT_FACTOR * code_to_linear(plain[WINDOW])) * 255
    assert np.abs(dimmed[WINDOW].astype(float) - wanted).max() <= 1
    assert (dimmed[WINDOW].astype(int) < plain[WINDOW].astype(int)).all()  # it really is darker
    outside = np.ones(SHAPE, dtype=bool)
    outside[WINDOW] = False
    assert np.array_equal(dimmed[outside], plain[outside])
    for factor in (1.0, 1.5, None):
        assert np.array_equal(tone.display(replace(with_sky(radiance), sky_paint_factor=factor), 0.0, TUNABLES)[0], plain)


def test_AC_12_3_the_paint_factor_and_the_glass_variant_multiply_in_linear_light(monkeypatch):
    """The glass variant's own dimming (tone.GLASS_DIMS_THE_SKY, when switched on) comes first, then the paint factor:
    the two multiply in linear light."""
    radiance = grey(0.5)
    radiance[WINDOW] = SKY_RADIANCE
    one = tone.display(replace(with_glass(radiance, 0.6), sky_paint_factor=1.0), 0.0, TUNABLES)[0]
    monkeypatch.setattr(tone, "GLASS_DIMS_THE_SKY", True)
    glass_only = tone.display(replace(with_glass(radiance, 0.6), sky_paint_factor=1.0), 0.0, TUNABLES)[0]
    both = tone.display(replace(with_glass(radiance, 0.6), sky_paint_factor=PAINT_FACTOR), 0.0, TUNABLES)[0]
    wanted = tone.srgb_encode(PAINT_FACTOR * 0.6 * tone.srgb_decode(np.array(PICTURE))) * 255
    assert np.abs(both[WINDOW].astype(float) - wanted).max() <= 1
    assert (glass_only[WINDOW].astype(int) < one[WINDOW].astype(int)).all()


def test_AC_12_3_a_0_6_0_final_npz_retones_as_before():
    """Files of renderer 0.6.0 and before have no paint factor: it loads None, and the image tones byte for byte as the
    same image with the factor 1.0; the tone record says None."""
    radiance = random_radiance(SHAPE)
    radiance[WINDOW] = SKY_RADIANCE
    for exposure in (-1.0, 0.0, 0.7):
        older = with_sky(radiance, coverage=0.6)
        assert older.sky_paint_factor is None
        assert np.array_equal(tone.display(older, exposure, TUNABLES)[0],
                              tone.display(replace(with_sky(radiance, coverage=0.6), sky_paint_factor=1.0), exposure,
                                           TUNABLES)[0])
    assert tone.record(with_sky(radiance), -3.0, 0.0, TUNABLES)["skyPaintFactor"] is None
    assert tone.record(replace(with_sky(radiance), sky_paint_factor=PAINT_FACTOR), -3.0, 0.0,
                       TUNABLES)["skyPaintFactor"] == PAINT_FACTOR
    assert tone.record(image(radiance), -3.0, 0.0, TUNABLES)["skyPaintFactor"] is None


def test_AC_12_3_a_non_finite_colour_stays_black_when_the_paint_factor_dims_it():
    """A picture colour that is NaN or infinite is black whatever the factor (the composite's own rule)."""
    radiance = grey(0.5)
    radiance[WINDOW] = SKY_RADIANCE
    spoiled = with_sky(radiance)
    spoiled.sky_colour[0, 1], spoiled.sky_colour[0, 2] = np.nan, np.inf
    plain = tone.display(replace(spoiled, sky_paint_factor=1.0), 0.0, TUNABLES)[0]
    dimmed = tone.display(replace(spoiled, sky_paint_factor=PAINT_FACTOR), 0.0, TUNABLES)[0]
    assert (plain[0, 1:3] == 0).all() and (dimmed[0, 1:3] == 0).all()


# ---- Plan 7 Task 3: the glow of a lamp's glass over the painted sky (BL-001) ----
GLOW = (0.6, 0.4, 0.2)  # a warm glow G, linear: it shows over the picture at the test's exposures, unclipped
GLOWING = (slice(0, 1), slice(1, 4))  # the window's first row glows, its second does not


def with_glow(radiance, coverage=1.0, glow=GLOW, tonemap="auto", sky=SKY_RADIANCE):
    """`radiance` + G over GLOWING, with the sky layers over WINDOW (`with_sky`) and `sky_glow` G there (0 elsewhere)."""
    layer = np.zeros((*SHAPE, 3), dtype=np.float32)
    layer[GLOWING] = glow
    glowing = radiance.copy()
    glowing[GLOWING] += layer[GLOWING]
    return replace(with_sky(glowing, coverage, sky=sky, tonemap=tonemap), sky_glow=layer)


def glow_over(codes, glow, scale, tonemap="filmic"):
    """The composite's formula (module docstring): 255 srgb(min(1, lin(c / 255) + lin(curve(scale G))))."""
    toned = tone.srgb_decode(tone._curve(np.float32(scale) * np.asarray(glow, dtype=np.float32), tonemap, None))
    return tone.srgb_encode(np.minimum(1, tone.srgb_decode(codes.astype(np.float64) / 255) + toned)) * 255


@pytest.mark.parametrize("tonemap", tone.TONEMAPS)
def test_BL_001_the_glow_is_added_over_the_painted_sky_and_never_darkens_it(tonemap):
    """At coverage 1 every channel's code is at least the painted sky's alone (`sky_glow` zero), and above it where G is
    above 0, by the composite's formula (within a code); at coverage 0.5 the background is toned from the radiance less G
    (and less S), then the glow added over the blend; a `sky_glow` of 0 everywhere tones byte for byte as None; and below
    the horizon the painted sky behind the glass is dimmed in linear light as a window's is (spec section 6.1 step 4),
    the glow added over it."""
    radiance = grey(0.5)
    radiance[WINDOW] = SKY_RADIANCE
    glowing = with_glow(radiance, tonemap=tonemap)
    alone = replace(glowing, sky_glow=np.zeros((*SHAPE, 3), dtype=np.float32))
    for exposure in (-1.0, 0.0, 1.0):
        rgb, auto = tone.display(glowing, exposure, TUNABLES)
        painted, _ = tone.display(alone, exposure, TUNABLES)
        assert (rgb.astype(int) >= painted.astype(int)).all()
        assert (rgb[GLOWING].astype(int).sum(axis=-1) > painted[GLOWING].astype(int).sum(axis=-1)).all()  # it shows
        assert np.array_equal(rgb[1, 1:4], painted[1, 1:4])  # no glow there: the painted sky as it is
        wanted = glow_over(painted[GLOWING], GLOW, 2.0 ** (auto + exposure), tonemap)
        assert np.abs(rgb[GLOWING].astype(float) - wanted).max() <= 1, (tonemap, exposure)
        plain = replace(glowing, radiance=radiance, sky_glow=None)
        assert np.array_equal(painted, tone.display(plain, exposure, TUNABLES)[0])  # G 0 everywhere: as without it

    if tonemap != "auto":  # auto's exposure is the image's own; the formula at part coverage is checked on the other two
        frame, coverage = 0.4, 0.5
        radiance = grey(frame)
        radiance[WINDOW] = (1 - coverage) * frame + coverage * SKY_RADIANCE
        rgb, _ = tone.display(with_glow(radiance, coverage, tonemap=tonemap), 0.0, TUNABLES)
        toned, _ = tone.display(image(grey(frame), tonemap), 0.0, TUNABLES)
        blend = (1 - coverage) * toned[GLOWING].astype(float) + coverage * picture_8_bit()
        assert np.abs(rgb[GLOWING] - glow_over(blend, GLOW, 1.0, tonemap)).max() <= 1.0, tonemap
        assert np.abs(rgb[1, 1:4] - ((1 - coverage) * toned[1, 1:4].astype(float) + coverage * picture_8_bit())).max() <= 1.0

    radiance = grey(0.5)
    radiance[WINDOW] = SKY_RADIANCE
    plain = replace(with_glow(radiance, tonemap=tonemap), sky_paint_factor=1.0)
    dimmed = replace(with_glow(radiance, tonemap=tonemap), sky_paint_factor=PAINT_FACTOR)
    window = tone.display(replace(with_sky(radiance, tonemap=tonemap), sky_paint_factor=PAINT_FACTOR), 0.0, TUNABLES)[0]
    rgb, auto = tone.display(dimmed, 0.0, TUNABLES)
    assert np.array_equal(rgb[1, 1:4], window[1, 1:4])  # behind the glass where it does not glow: a window's dimming
    wanted = glow_over(window[GLOWING], GLOW, 2.0 ** auto, tonemap)
    assert np.abs(rgb[GLOWING].astype(float) - wanted).max() <= 1
    assert (rgb[GLOWING].astype(int) <= tone.display(plain, 0.0, TUNABLES)[0][GLOWING].astype(int)).all()


def test_BL_001_the_glow_is_white_balanced_with_the_radiance():
    """With a white point the glow is adapted as the radiance is (M G): a warm glow over a warm white point comes out as
    the same glow's radiance adapted, within a code of the formula."""
    radiance = grey(0.5)
    radiance[WINDOW] = SKY_RADIANCE
    w = np.float32([1.2, 1.0, 0.7])
    w /= np.float32(tone._REC709) @ w
    glowing = replace(with_glow(radiance), white_point=w, metered_luminance=0.18)
    alone = replace(glowing, sky_glow=np.zeros((*SHAPE, 3), dtype=np.float32))
    rgb, auto = tone.display(glowing, 0.0, TUNABLES)
    painted, _ = tone.display(alone, 0.0, TUNABLES)
    m = tone.adaptation_matrix(w, D).T.astype(np.float32)
    wanted = glow_over(painted[GLOWING], np.float32(GLOW) @ m, 2.0 ** auto, "auto")
    assert np.abs(rgb[GLOWING].astype(float) - wanted).max() <= 1


V070_TONED = {-0.5: "fd7385cc29c6a234c505683ebcac2eefc1eb0692bc7a897564cc95d42e48a903",
              0.0: "4923ca10c83d06cbc523c572464153ae0b5cfcfe3f960a758cd68b1da7abe789",
              0.8: "b0bd149f994b59fe00e6c3af263fb5eb9e5999276aae0e8ba6ec74a3a5ec4080"}  # renderer 0.7.0's final.png


def v070_layers():
    """A renderer 0.7.0 final.npz: sky layers with part-covered rims, a white point, a reading, a paint factor; no glow."""
    rng = np.random.default_rng(707)
    height, width = 24, 32
    sky = np.zeros((height, width), dtype=np.float32)
    sky[4:12, 6:20], sky[3, 6:20], sky[12, 6:20] = 1.0, 0.4, 0.7
    w = np.float32([1.1, 1.0, 0.8])
    w /= np.float32([0.2126, 0.7152, 0.0722]) @ w
    return {"radiance": (rng.random((height, width, 3)) * 300).astype(np.float32), "tonemap": np.array("auto"),
            "sky_mask": sky, "sky_colour": np.broadcast_to(np.float32([0.4, 0.6, 0.9]), (height, width, 3)).copy(),
            "sky_radiance": (sky[..., None] * np.float32([9000, 12000, 16000])).astype(np.float32),
            "sky_transmission": (sky > 0).astype(np.float32), "white_point": w.astype(np.float32),
            "metered_luminance": np.array(120.0), "sky_paint_factor": np.array(0.6)}


def test_BL_001_a_0_7_0_final_npz_retones_as_before(tmp_path):
    """A final.npz of renderer 0.7.0 (no `sky_glow`) loads it as None, and engine.retone writes the final.png 0.7.0 wrote
    from it (its digests, taken with 0.7.0's code), at every exposure."""
    import hashlib

    from PIL import Image

    from sunroom_render import engine
    from sunroom_render.config import load_config

    folder = tmp_path / "v070"
    folder.mkdir()
    with open(folder / "final.npz", "wb") as file:
        np.savez(file, **v070_layers())
    assert LinearImage.load(folder / "final.npz").sky_glow is None
    config = load_config()  # 0.7.0's referenceLuminance (BL-135: renderer 0.9.0 ships 124.09, re-measured)
    config = replace(config, tunables={**config.tunables, "tone": {**config.tunables["tone"], "referenceLuminance": 159.71}})
    for exposure, digest in V070_TONED.items():
        assert engine.retone(folder, exposure, config)["image"] == str(folder / "final.png")
        with Image.open(folder / "final.png") as png:
            assert hashlib.sha256(np.asarray(png.convert("RGB")).tobytes()).hexdigest() == digest, exposure
