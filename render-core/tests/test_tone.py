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


def grey(luminance, shape=SHAPE):
    """A uniform grey image: R = G = B, so its Rec. 709 luminance is `luminance`."""
    return np.full((*shape, 3), luminance, dtype=np.float32)


def image(radiance, tonemap="auto"):
    return LinearImage(radiance, None, None, tonemap)


def test_AC_31_1_highlights_are_not_clipped_flat():
    """A bright window is not a flat 255: a grey ramp from a tenth of the key to 30 times it, after exposure, keeps
    distinct and increasing 8-bit values, and none reaches 255. The automatic exposure is cancelled by the exposure
    offset, so the ramp is the image after exposure. LuxCore's linear tone with a clip made the top of it flat."""
    ramp = TONE["key"] * np.geomspace(*RAMP, RAMP_STEPS)
    radiance = np.repeat(ramp[None, :, None], 3, axis=2).astype(np.float32)  # one row of grey pixels
    offset = -tone.auto_ev(radiance, TUNABLES)
    rgb, auto = tone.display(image(radiance), offset, TUNABLES)
    assert auto + offset == 0.0
    assert (rgb == rgb[..., :1]).all()  # grey stays grey
    values = rgb[0, :, 0].astype(int)
    assert np.all(np.diff(values) > 0), values
    assert values.max() < 255, values
    clipped, _ = tone.display(image(radiance, "linear"), 0.0, TUNABLES)
    assert (clipped[0, :, 0] == 255).sum() > 1  # without the curve the highlights are flat


def test_AC_31_1_night_is_darker_but_adapts_partly():
    """The automatic exposure follows a darker image only partly: for an image 100 times darker it rises by
    log2(100^adaptation), so the night is brighter than at a fixed exposure and still darker than the day."""
    day_luminance = 10 * TONE["referenceLuminance"]
    night_luminance = day_luminance / NIGHT_RATIO
    assert night_luminance > 10 * TONE["luminanceFloor"]  # the floor plays no part here
    day_ev, night_ev = tone.auto_ev(grey(day_luminance), TUNABLES), tone.auto_ev(grey(night_luminance), TUNABLES)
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
    +1 EV doubles the mid grey before the curve."""
    mid_grey = TONE["key"]
    for exposure_ev, factor in ((0.0, 1), (1.0, 2)):
        rgb, auto = tone.display(image(grey(mid_grey), tonemap), exposure_ev, TUNABLES)
        expected = np.floor(255 * tone.srgb_encode(curve(np.float32(factor * mid_grey))) + 0.5)
        assert (rgb == expected).all(), (exposure_ev, rgb[0, 0], expected)
        assert auto == 0.0


def test_display_returns_the_auto_ev_only_for_auto():
    """`display` returns the automatic EV it used for `auto`, and 0.0 for `linear` and `filmic`; `auto` is `filmic`
    with the exposure auto_EV + exposure_EV."""
    radiance = grey(TONE["referenceLuminance"])
    radiance[:, :2] *= 20  # some light and some shade
    for tonemap in ("linear", "filmic"):
        assert tone.display(image(radiance, tonemap), 0.5, TUNABLES)[1] == 0.0
    rgb, auto = tone.display(image(radiance), 0.5, TUNABLES)
    assert auto == tone.auto_ev(radiance, TUNABLES) != 0.0
    assert np.array_equal(rgb, tone.display(image(radiance, "filmic"), auto + 0.5, TUNABLES)[0])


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
