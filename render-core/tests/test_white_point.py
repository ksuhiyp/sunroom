"""The white point from the direct light over the albedo, and the incident meter (spec §5.2, §5.3; Plan 3 Task 4):
W is the colour of the light the sources send straight to the visible surfaces, never the surfaces' own colour; the
meter reads the light falling on the surfaces in grey-card units, never how much they reflect."""
import numpy as np
import pytest

from sunroom_render import colorimetry, tone, white_point
from sunroom_render.config import load_config

TUNABLES = load_config().tunables
D = TUNABLES["tone"]["whiteBalanceDegree"]
N = 64  # synthetic images are N x N
GREEN = (0.1, 0.5, 0.1)
WOOD = (0.4, 0.25, 0.12)
DARK_WOOD = (0.25, 0.15, 0.08)
WARM = np.array([1.0, 0.48, 0.15])  # a 3000 K light (evidence CW3)
RED_LAMP = np.array([1.0, 0.05, 0.02])
NEUTRAL = np.ones(3)


def unit_y(rgb):
    rgb = np.asarray(rgb, dtype=float)
    return rgb / (colorimetry.REC709_Y @ rgb)


def field(colour, shape=(N, N)):
    return np.broadcast_to(np.asarray(colour, dtype=np.float32), (*shape, 3)).copy()


def ramp(shape=(N, N), lo=0.05, hi=1.0):
    """A shading ramp across the image, (h, w, 1): direct light from a grazing to a full angle."""
    return np.linspace(lo, hi, shape[0] * shape[1], dtype=np.float32).reshape(*shape, 1)


def no_emission(shape=(N, N)):
    return np.zeros((*shape, 3), dtype=np.float32)


def white(direct, albedo, emission=None, sky=None, unlit=None):
    emission = no_emission(direct.shape[:2]) if emission is None else emission
    mask = white_point.light_mask(direct, albedo, emission, sky, unlit, TUNABLES)
    return white_point.estimate_white(direct, albedo, mask, TUNABLES)


def test_AC_31_3_a_closed_green_room_under_white_light_keeps_w_neutral():
    albedo = field(GREEN)
    np.testing.assert_allclose(white(albedo * 3 * ramp(), albedo), NEUTRAL, atol=1e-3)


def test_AC_31_3_a_warm_wood_floor_under_white_light_keeps_w_neutral():
    albedo = field(WOOD)
    np.testing.assert_allclose(white(albedo * 3 * ramp(), albedo), NEUTRAL, atol=1e-3)


def test_AC_31_3_a_sunlit_white_floor_beside_a_shaded_green_wall_keeps_w_neutral():
    """The design review's case: summing S and A separately puts the shaded wall's colour in the denominator only."""
    albedo = field(GREEN)
    direct = albedo * 5
    floor = np.zeros((N, N), dtype=bool)
    floor[: N // 10] = True  # 10 % of the pixels: a sunlit white floor
    albedo[floor] = 0.8
    direct[floor] = 0.8 * 1000
    np.testing.assert_allclose(white(direct, albedo), NEUTRAL, atol=1e-3)
    summed = direct.reshape(-1, 3).sum(axis=0) / albedo.reshape(-1, 3).sum(axis=0)
    assert np.abs(unit_y(summed) - 1).max() > 0.05  # the review's bug would be caught


def test_AC_31_3_swapping_wall_colours_under_two_lights_leaves_w_unchanged():
    red = np.array([0.6, 0.1, 0.1])
    blue = np.array([0.1, 0.2, 0.0])
    blue[2] = (colorimetry.REC709_Y @ red - colorimetry.REC709_Y @ blue) / colorimetry.REC709_Y[2]  # equal Y(A)
    assert colorimetry.REC709_Y @ red == pytest.approx(colorimetry.REC709_Y @ blue)

    def scene(first, second, light1, light2):
        albedo = np.concatenate([field(first, (N // 2, N)), field(second, (N // 2, N))])
        light = np.concatenate([field(light1, (N // 2, N)) * 40, field(light2, (N // 2, N)) * 7])
        return albedo * light * ramp(albedo.shape[:2], 0.2, 1.0), albedo

    light1, light2 = np.array([1.0, 0.6, 0.3]), np.array([0.8, 0.9, 1.0])
    one = white(*scene(red, blue, light1, light2))
    two = white(*scene(blue, red, light1, light2))
    np.testing.assert_allclose(one, two, atol=1e-6)
    np.testing.assert_allclose(white(*scene(red, blue, NEUTRAL, NEUTRAL)), NEUTRAL, atol=1e-3)


def test_AC_31_3_a_known_illuminant_is_measured_and_adapts_to_the_d_remainder():
    albedo = field(WOOD)
    albedo[: N // 2] = 0.7
    direct = albedo * WARM.astype(np.float32) * 20 * ramp()
    w = white(direct, albedo)
    np.testing.assert_allclose(w, unit_y(WARM), atol=1e-4)
    wall = 0.7 * 20 * WARM  # a white surface under that light; its luminance is Y
    y = colorimetry.REC709_Y @ wall
    np.testing.assert_allclose(colorimetry.adapt(wall, w, 0.85), y * (0.85 * NEUTRAL + 0.15 * w), rtol=1e-4)


def test_AC_31_3_sky_unlit_lamp_faces_and_dark_albedos_do_not_count():
    albedo = field(WOOD)
    direct = albedo * 3 * ramp()
    reference = white(direct, albedo)
    magenta = np.array([50.0, 0.0, 50.0], dtype=np.float32)
    sky, unlit, emission = np.zeros((N, N)), np.zeros((N, N)), no_emission()
    rows = np.arange(N)
    direct[rows < 4] = magenta
    sky[rows < 4] = 1.0
    direct[(rows >= 4) & (rows < 8)] = magenta
    unlit[(rows >= 4) & (rows < 8)] = 1.0
    direct[(rows >= 8) & (rows < 12)] = magenta
    emission[(rows >= 8) & (rows < 12)] = 5.0
    direct[(rows >= 12) & (rows < 16)] = magenta
    albedo[(rows >= 12) & (rows < 16)] = (0.01, 0.5, 0.5)
    got = white(direct, albedo, emission, sky, unlit)
    np.testing.assert_allclose(got, reference, atol=1e-6)


def test_AC_31_3_non_finite_layers_are_left_out():
    """Review Focus 2: NaN or infinite values in S or A leave those pixels out; W stays finite and the same."""
    albedo = field(WOOD)
    albedo[: N // 2] = 0.6
    direct = albedo * WARM.astype(np.float32) * 8 * ramp()
    bad = np.zeros((N, N), dtype=bool)
    bad[::10] = True  # every tenth row: 10 % of the pixels
    clean_mask = white_point.light_mask(direct, albedo, no_emission(), None, None, TUNABLES) & ~bad
    without = white_point.estimate_white(direct, albedo, clean_mask, TUNABLES)
    direct[bad[:, 0] & (np.arange(N) % 20 == 0)] = np.nan
    albedo[bad[:, 0] & (np.arange(N) % 20 == 10)] = np.inf
    got = white(direct, albedo)
    assert np.all(np.isfinite(got))
    np.testing.assert_allclose(got, without, atol=1e-6)


@pytest.mark.parametrize("case", ["all sky", "all dark albedo", "blank job"])
def test_AC_31_3_nothing_to_measure_gives_no_white_point_and_no_reading(case):
    """Review Focus 1: nothing in view to meter gives no white point and no reading, and no numpy warning."""
    albedo, direct = field(WOOD), field(WOOD) * 3
    radiance, sky, emission = direct * 1.5, None, no_emission()
    if case == "all sky":
        sky = np.ones((N, N))
    elif case == "all dark albedo":
        albedo = field((0.01, 0.02, 0.03))
    else:
        albedo, direct, radiance = np.zeros_like(albedo), np.zeros_like(direct), np.zeros_like(radiance)
    with np.errstate(all="raise"):
        metering = white_point.meter(direct, albedo, emission, radiance, sky, None, TUNABLES)
    assert metering.white is None and metering.luminance is None


def test_AC_31_3_a_room_lit_only_by_a_red_lamp_stays_red_and_finite():
    """Review Focus 3: SH3D lets a user pick a red light. D = 0.85 keeps 15 % of the tint in cone space."""
    albedo = field((0.8, 0.8, 0.8))
    direct = albedo * RED_LAMP.astype(np.float32) * 30 * ramp()
    w = white(direct, albedo)
    np.testing.assert_allclose(w, unit_y(RED_LAMP), rtol=1e-4)
    wall = colorimetry.adapt((0.8 * 30 * RED_LAMP).astype(np.float32), w, 0.85)
    assert wall[0] / wall[1] >= 1.5
    radiance = direct * 1.3
    adapted = colorimetry.adapt(radiance, w, 0.85)
    assert np.all(np.isfinite(adapted)) and adapted.min() >= 0


def test_AC_31_1_the_meter_reads_the_light_not_the_surfaces():
    light = np.float32(50.0)  # the same white light on both rooms
    readings, reflected = [], []
    for colour in ((0.8, 0.8, 0.8), DARK_WOOD):
        albedo = field(colour)
        radiance = albedo * light
        metering = white_point.meter(albedo * light * 0.6, albedo, no_emission(), radiance, None, None, TUNABLES)
        readings.append(metering.luminance)
        reflected.append(tone.log_average_luminance(radiance, TUNABLES))
    assert readings[0] == pytest.approx(readings[1], rel=1e-5)
    assert readings[0] == pytest.approx(white_point.GREY_CARD * light, rel=1e-5)
    assert reflected[0] / reflected[1] > 3


def test_AC_31_1_the_meter_reads_the_white_balanced_light():
    albedo = field(WOOD)
    albedo[: N // 2] = (0.2, 0.6, 0.3)
    light = WARM.astype(np.float32) * 40
    direct = albedo * light * ramp()
    radiance = direct * 1.4
    metering = white_point.meter(direct, albedo, no_emission(), radiance, None, None, TUNABLES)
    expected = white_point.GREY_CARD * np.exp(np.mean(np.log(
        colorimetry.REC709_Y @ colorimetry.adapt(radiance.reshape(-1, 3), metering.white, D).T
        / (albedo.reshape(-1, 3) @ colorimetry.REC709_Y))))
    assert metering.luminance == pytest.approx(expected, rel=1e-5)
    assert metering.pixels == N * N
