"""The white point from the direct light over the albedo, and the incident meter (spec §5.2, §5.3; Plan 3 Task 4):
W is the colour of the light the sources send straight to the visible surfaces, never the surfaces' own colour; the
meter reads the light falling on the surfaces in grey-card units, never how much they reflect."""
import warnings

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


# ---- Plan 4 Task 4: the white point counts the sky's bounce (spec §5.5; pre-flight F1, F17) ----

BAR = TUNABLES["checks"]["neutralWhiteDeltaUvMax"]  # [TH-49]'s value: the guard tests' bar
BAND = TUNABLES["tone"]["skyBounceDuvMax"]
MOVE = TUNABLES["tone"]["skyBounceMoveMax"]
# The reviewed defaults (BL-135) switch three guards off that stay in the code: the lit floor (`tone.directLightFloor` 0),
# the least share of the image the meter's mask must hold (`tone.meterMinShare` 0) and the near-neutral filter
# (`tone.neutralAlbedoRatioMax` 1e9). The tests below that exercise them pass the values they were fitted to.
FITTED = {**TUNABLES, "tone": {**TUNABLES["tone"], "directLightFloor": 0.001, "meterMinShare": 0.01,
                               "neutralAlbedoRatioMax": 1.1}}
FADE = TUNABLES["whitePoint"]["fade"]  # the gain is gone at FADE x BAND off W_d's Duv
SUN = colorimetry.white_at(4600, 0.003)
SKY = colorimetry.white_at(9000, 0.003)
WHITE_ALBEDO = 0.8
MAGENTA = (0.5, 0.1, 0.5)
SHARES = (0.1, 0.3, 0.6)  # the bounce's share of a white surface's light, by luminance; F1: at least 30 % covered
BLUE = (0.1, 0.2, 0.6)
WITHIN_CAP_K = 5100  # a W_t this cool moves W from SUN by less than MOVE (each test that uses it checks so)


def bounce_onto(albedo, light, colour, share, where):
    """The indirect light on the pixels `where`: `light` bounced off surfaces of `colour`, `share` of their light by
    luminance beside a direct light of `light` x 3 x ramp() (the coloured rooms below), zero elsewhere."""
    bounced = unit_y(np.asarray(light) * colour) * (colorimetry.REC709_Y @ np.asarray(light))
    indirect = albedo * bounced.astype(np.float32) * 3 * ramp() * np.float32(share / (1 - share))
    indirect[~where] = 0
    return indirect


def coloured_room(colour, light, share):
    """A white ceiling (the top quarter) over walls of `colour`, all in `light`; the walls bounce `share` of the
    ceiling's light onto it, and their own bounce onto each other. Returns (direct, albedo, indirect)."""
    albedo = field(colour)
    rows = np.arange(N)[:, None] < N // 4
    albedo[rows[:, 0]] = WHITE_ALBEDO
    direct = albedo * np.asarray(light, dtype=np.float32) * 3 * ramp()
    everywhere = np.ones((N, N), dtype=bool)
    return direct, albedo, bounce_onto(albedo, light, colour, share, everywhere)


# The 24 Nov rule (W = sky_bounce_white(W_d, W_t) by day), kept behind `whitePoint.dayFollowsTotal` false until Suhayb's
# verdict on W = W_t (plan 2026-12-08 Task 8): the tests of Plan 4 Task 4 pin that rule, so they run with the switch off
OLD_RULE = {**FITTED, "whitePoint": {**FITTED["whitePoint"], "dayFollowsTotal": False}}


def metered(direct, albedo, indirect, daylight, radiance=None, sky=None):
    """The meter under the 24 Nov rule (OLD_RULE)."""
    radiance = direct + indirect if radiance is None else radiance
    return white_point.meter(direct, albedo, no_emission(), radiance, sky, None, OLD_RULE, indirect=indirect,
                             daylight=daylight)


def assert_keeps_the_direct_white(metering, light):
    assert colorimetry.delta_uv(metering.white_direct, light) <= 1e-4
    assert colorimetry.delta_uv(metering.white, metering.white_direct) <= BAR


@pytest.mark.parametrize("share", SHARES)
@pytest.mark.parametrize("colour", [GREEN, MAGENTA], ids=["green", "magenta"])
def test_AC_31_5_a_white_ceiling_in_a_green_room_keeps_the_direct_white_under_white_light(colour, share):
    """Spec §3 goal 4, F1: a green or magenta bounce is tinted off the curves, so it leaves W = W_d (the magenta one
    raises CCT(W_t) under white light)."""
    assert_keeps_the_direct_white(metered(*coloured_room(colour, NEUTRAL, share), daylight=True), NEUTRAL)


@pytest.mark.parametrize("share", SHARES)
@pytest.mark.parametrize("colour", [GREEN, MAGENTA], ids=["green", "magenta"])
def test_AC_31_5_a_white_ceiling_in_a_green_room_keeps_the_direct_white_under_the_sun(colour, share):
    """F1: under a 4,600 K sun a green bounce raises CCT(W_t) (isotemperature lines slope), so only the Duv band
    keeps W at W_d."""
    assert_keeps_the_direct_white(metered(*coloured_room(colour, SUN, share), daylight=True), SUN)


@pytest.mark.parametrize("share", SHARES)
@pytest.mark.parametrize("light", [NEUTRAL, SUN], ids=["white light", "sun"])
def test_AC_31_5_white_walls_over_a_large_wood_floor_keep_the_direct_white(light, share):
    albedo = field(WHITE_ALBEDO)
    floor = np.arange(N) >= N // 2  # the bottom half
    albedo[floor] = WOOD
    direct = albedo * np.asarray(light, dtype=np.float32) * 3 * ramp()
    indirect = bounce_onto(albedo, light, WOOD, share, ~floor[:, None] & np.ones((N, N), dtype=bool))
    assert_keeps_the_direct_white(metered(direct, albedo, indirect, daylight=True), light)


def sky_lit_room(sky=20):
    """The sun lights a white floor patch (10 % of the pixels); the white walls get only the sky's bounce, `sky` x
    ramp() (20: W_t about 5,900 K, past the cap; 3.5: about 5,200 K, within it)."""
    albedo = field(WHITE_ALBEDO)
    patch = np.zeros((N, N), dtype=bool)
    patch[-N // 10:] = True
    direct = np.zeros((N, N, 3), dtype=np.float32)
    direct[patch] = WHITE_ALBEDO * SUN.astype(np.float32) * 1000
    indirect = albedo * SKY.astype(np.float32) * np.float32(sky) * ramp()
    indirect[patch] = 0
    return direct, albedo, indirect


def sky_whites(sky):
    """(metering, W_t) of sky_lit_room(sky) by day."""
    direct, albedo, indirect = sky_lit_room(sky)
    region = white_point.total_light_region(direct, indirect, albedo, no_emission(), None, None, FITTED)
    return (metered(direct, albedo, indirect, daylight=True),
            white_point.estimate_white(direct + indirect, albedo, region, FITTED))


def test_AC_31_5_white_walls_lit_by_skylight_bounce_move_w_toward_the_sky():
    metering, white_total = sky_whites(3.5)
    cct_d, duv_d = colorimetry.cct_duv(metering.white_direct)
    cct_t, _ = colorimetry.cct_duv(white_total)
    cct, duv = colorimetry.cct_duv(metering.white)
    assert colorimetry.delta_uv(metering.white_direct, SUN) <= 1e-4
    assert colorimetry.delta_uv(colorimetry.white_at(cct_t, duv_d), metering.white_direct) < MOVE  # within the cap
    assert cct == pytest.approx(cct_t, rel=0.01)
    assert cct >= cct_d + 500
    assert duv == pytest.approx(duv_d, abs=1e-4)


def test_AC_31_5_a_strong_sky_bounce_moves_w_only_as_far_as_the_cap():
    """Review fix round 1: W moves from W_d along the rule's own path (W_d's Duv, toward W_t's CCT) by at most
    `tone.skyBounceMoveMax` in CIE 1960 uv."""
    metering, white_total = sky_whites(20)
    cct_d, duv_d = colorimetry.cct_duv(metering.white_direct)
    cct, duv = colorimetry.cct_duv(metering.white)
    assert colorimetry.delta_uv(colorimetry.white_at(colorimetry.cct_duv(white_total)[0], duv_d),
                                metering.white_direct) > MOVE  # uncapped, W would move further
    assert colorimetry.delta_uv(metering.white, metering.white_direct) == pytest.approx(MOVE, abs=1e-5)
    assert cct_d < cct < colorimetry.cct_duv(white_total)[0]
    assert duv == pytest.approx(duv_d, abs=1e-4)


@pytest.mark.parametrize("share", (0.3, 0.6, 0.9))
@pytest.mark.parametrize("light", [NEUTRAL, SUN], ids=["white light", "sun"])
def test_AC_31_5_a_blue_room_by_day_moves_w_at_most_the_cap(light, share):
    """Review fix round 1: a blue room's bounce has the sky's chromaticity (cooler, on W_d's Duv), so the band cannot
    stop it; the cap bounds it. Uncapped, a saturated blue room under the sun moved W to the 15,000 K clamp."""
    metering = metered(*coloured_room(BLUE, light, share), daylight=True)
    _, duv_d = colorimetry.cct_duv(metering.white_direct)
    assert colorimetry.delta_uv(metering.white_direct, light) <= 1e-4
    assert colorimetry.delta_uv(metering.white, metering.white_direct) <= MOVE + 1e-6
    assert colorimetry.cct_duv(metering.white)[1] == pytest.approx(duv_d, abs=1e-4)


def test_AC_31_5_a_night_room_of_warm_lamps_over_wood_keeps_the_direct_white():
    albedo = field(WHITE_ALBEDO)
    floor = np.arange(N) >= N // 2
    albedo[floor] = WOOD
    direct = albedo * WARM.astype(np.float32) * 3 * ramp()
    indirect = bounce_onto(albedo, WARM, WOOD, 0.5, ~floor[:, None] & np.ones((N, N), dtype=bool))
    metering = metered(direct, albedo, indirect, daylight=False)
    np.testing.assert_array_equal(metering.white, metering.white_direct)
    np.testing.assert_allclose(metering.white_direct, unit_y(WARM), atol=1e-4)


def test_AC_31_5_a_night_room_whose_bounce_reads_cooler_keeps_the_direct_white():
    """Spec §5.5 Night: white lamps whose bounce reads cooler (by noise) leave W exactly W_d; by day the same layers
    would move it, so the day gate does the work."""
    albedo = field(WHITE_ALBEDO)
    direct = albedo * 3 * ramp()
    indirect = albedo * np.float32([0.95, 1.0, 1.08]) * 3 * ramp()
    night = metered(direct, albedo, indirect, daylight=False)
    np.testing.assert_array_equal(night.white, night.white_direct)
    np.testing.assert_allclose(night.white_direct, NEUTRAL, atol=1e-4)
    day = metered(direct, albedo, indirect, daylight=True)
    assert colorimetry.cct_duv(day.white)[0] > colorimetry.cct_duv(day.white_direct)[0] + 100


@pytest.mark.parametrize("offset", [-0.5, 0.5])
def test_AC_31_5_a_cooler_but_tinted_bounce_within_the_band_counts_only_its_cooler_part(offset):
    """W_t cooler and a little off W_d's Duv (within `tone.skyBounceDuvMax`): W takes W_t's CCT and keeps W_d's Duv."""
    _, duv_d = colorimetry.cct_duv(SUN)
    assert colorimetry.delta_uv(colorimetry.white_at(WITHIN_CAP_K, duv_d), SUN) < MOVE
    white_total = colorimetry.white_at(WITHIN_CAP_K, duv_d + offset * BAND)
    w = white_point.sky_bounce_white(SUN.astype(np.float32), white_total.astype(np.float32), FITTED)
    cct, duv = colorimetry.cct_duv(w)
    assert cct == pytest.approx(WITHIN_CAP_K, rel=0.01)
    assert duv == pytest.approx(duv_d, abs=1e-4)
    assert colorimetry.REC709_Y @ w == pytest.approx(1, abs=1e-5) and w.dtype == np.float32


def test_AC_31_5_a_cooler_but_magenta_bounce_counts_only_its_cooler_part():
    """The brief's case: W_t cooler with Duv −0.01. W keeps W_d's Duv and gains at most W_t's CCT (past FADE x
    BAND none: the fade test)."""
    _, duv_d = colorimetry.cct_duv(SUN)
    w = white_point.sky_bounce_white(SUN.astype(np.float32), colorimetry.white_at(7000, -0.01), FITTED)
    cct, duv = colorimetry.cct_duv(w)
    assert duv == pytest.approx(duv_d, abs=1e-4)
    assert cct <= 7000


def test_AC_31_5_a_bounce_tinted_past_the_band_counts_less_and_past_the_fade_nothing():
    """F1: the CCT gain fades from full at `tone.skyBounceDuvMax` off W_d's Duv to none at FADE times it, linearly
    in mired, so W never jumps as a preview's noise crosses the band's edge."""
    cct_d, duv_d = colorimetry.cct_duv(SUN)
    sun = SUN.astype(np.float32)
    middle = (FADE + 1) / 2  # half way through the fade: half the gain
    half = white_point.sky_bounce_white(sun, colorimetry.white_at(WITHIN_CAP_K, duv_d + middle * BAND), FITTED)
    expected_mired = (1e6 / cct_d + 1e6 / WITHIN_CAP_K) / 2
    assert 1e6 / colorimetry.cct_duv(half)[0] == pytest.approx(expected_mired, abs=0.5)
    for tint in (-1, 1):
        past = white_point.sky_bounce_white(sun, colorimetry.white_at(7000, duv_d + tint * 1.01 * FADE * BAND),
                                            FITTED)
        np.testing.assert_array_equal(past, sun)


def test_AC_31_5_a_black_total_white_leaves_the_direct_white():
    """Review minor 2: a black W_t has no chromaticity (cct_duv gives Duv nan), so it is ignored, with no warning."""
    sun = SUN.astype(np.float32)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        np.testing.assert_array_equal(white_point.sky_bounce_white(sun, np.zeros(3, np.float32), FITTED), sun)


def test_AC_31_5_a_warmer_bounce_by_day_leaves_w_alone():
    albedo = field(WHITE_ALBEDO)
    direct = albedo * SUN.astype(np.float32) * 3 * ramp()
    indirect = albedo * WARM.astype(np.float32) * 3 * ramp()
    metering = metered(direct, albedo, indirect, daylight=True)
    np.testing.assert_array_equal(metering.white, metering.white_direct)
    sun = SUN.astype(np.float32)
    np.testing.assert_array_equal(white_point.sky_bounce_white(sun, unit_y(WARM), FITTED), sun)


def test_AC_31_5_too_few_neutral_pixels_leave_the_direct_white():
    albedo = field(GREEN)
    few = int(FITTED["tone"]["meterMinShare"] * N * N) // 2  # half of what W_t needs
    neutral = np.zeros(N * N, dtype=bool)
    neutral[:few] = True
    neutral = neutral.reshape(N, N)
    albedo[neutral] = WHITE_ALBEDO
    direct = albedo * SUN.astype(np.float32) * 3 * ramp()
    indirect = albedo * SKY.astype(np.float32) * 30 * ramp()
    metering = metered(direct, albedo, indirect, daylight=True)
    assert metering.white_direct is not None
    np.testing.assert_array_equal(metering.white, metering.white_direct)
    assert not white_point.total_light_region(direct, indirect, albedo, no_emission(), None, None, FITTED).any()


def test_AC_31_5_a_non_finite_indirect_pixel_is_left_out():
    direct, albedo, indirect = sky_lit_room()
    bad = np.zeros((N, N), dtype=bool)
    bad[1::10] = True  # every tenth row: 10 % of the pixels, on the walls but row 61, in the sun patch
    corrupt = indirect.copy()
    corrupt[bad & (np.arange(N)[None, :] % 2 == 0)] = np.nan
    corrupt[bad & (np.arange(N)[None, :] % 2 == 1)] = (np.inf, 0, 0)
    w_d = white_point.estimate_white(direct, albedo, np.ones((N, N), dtype=bool), FITTED)
    clean = white_point.neutral_mask(albedo, ~bad, FITTED)
    without = white_point.sky_bounce_white(w_d, white_point.estimate_white(direct + indirect, albedo, clean, FITTED),
                                           FITTED)
    got = metered(direct, albedo, corrupt, daylight=True, radiance=direct + indirect).white
    assert np.all(np.isfinite(got))
    assert colorimetry.delta_uv(without, w_d) > BAR  # the bounce moved W: the pixels left out mattered
    np.testing.assert_allclose(got, without, atol=1e-6)


def test_AC_31_5_the_meter_reads_with_the_final_white():
    direct, albedo, indirect = sky_lit_room()
    radiance = (direct + indirect) * 1.3
    metering = metered(direct, albedo, indirect, daylight=True, radiance=radiance)
    assert colorimetry.delta_uv(metering.white, metering.white_direct) > BAR  # W moved
    w_d = white_point.estimate_white(direct, albedo, np.ones((N, N), dtype=bool), FITTED)
    np.testing.assert_array_equal(metering.white_direct, w_d)
    expected = white_point.GREY_CARD * np.exp(np.mean(np.log(
        colorimetry.REC709_Y @ colorimetry.adapt(radiance.reshape(-1, 3), metering.white, D).T
        / (albedo.reshape(-1, 3) @ colorimetry.REC709_Y))))
    assert metering.luminance == pytest.approx(expected, rel=1e-5)


def test_AC_31_5_w_t_is_the_white_estimator_over_the_total_light_region():
    """F17: the meter's W_t is estimate_white over exactly total_light_region (Task 9's cw1 reads that region), and
    the region is light_mask's pixels that are near-neutral, have a finite indirect light and are lit above
    `tone.directLightFloor` x the 99th percentile of Y(t)."""
    direct, albedo, indirect = sky_lit_room()
    rows = np.arange(N)
    sky, emission = np.zeros((N, N)), no_emission()
    sky[rows < 3] = 1.0
    emission[(rows >= 3) & (rows < 6)] = 4.0
    albedo[(rows >= 6) & (rows < 12)] = (0.8, 0.8, 0.6)  # not near-neutral
    indirect[(rows >= 12) & (rows < 15)] = np.nan
    indirect[(rows >= 15) & (rows < 18)] *= 1e-7  # under the lit floor
    region = white_point.total_light_region(direct, indirect, albedo, emission, sky, None, FITTED)
    tone_ = FITTED["tone"]
    t = (direct + indirect) / albedo @ colorimetry.REC709_Y
    low, high = albedo.min(axis=-1), albedo.max(axis=-1)
    expected = (rows[:, None] >= 6) & (high <= tone_["neutralAlbedoRatioMax"] * low) & np.isfinite(t)
    expected &= t > tone_["directLightFloor"] * np.percentile(t[expected], 99)
    np.testing.assert_array_equal(region, expected)
    assert region.sum() > 0.5 * N * N
    metering = white_point.meter(direct, albedo, emission, direct + indirect, sky, None, OLD_RULE, indirect=indirect,
                                 daylight=True)
    w_t = white_point.estimate_white(direct + indirect, albedo, region, FITTED)
    np.testing.assert_allclose(metering.white, white_point.sky_bounce_white(metering.white_direct, w_t, FITTED),
                               atol=1e-6)


def test_AC_31_5_near_neutral_is_the_highest_albedo_channel_over_the_lowest_at_most_the_tunable():
    ratio = FITTED["tone"]["neutralAlbedoRatioMax"]
    albedo = np.float32([[[0.5, 0.5, 0.5], [0.5, 0.5 * ratio * 0.99, 0.5], [0.5, 0.5, 0.5 * ratio * 1.01],
                          [0.0, 0.0, 0.0], [np.nan, 0.5, 0.5], [0.5, 0.5, 0.5]]])
    mask = np.array([[True, True, True, True, True, False]])
    np.testing.assert_array_equal(white_point.neutral_mask(albedo, mask, FITTED),
                                  [[True, True, False, False, False, False]])


def test_BL_135_the_shipped_defaults_switch_the_lit_floor_the_least_share_and_the_neutral_filter_off():
    """The settings review's defaults: a lit pixel of any brightness counts (`tone.directLightFloor` 0), one masked pixel is
    enough to meter (`tone.meterMinShare` 0), and every albedo is near-neutral (`tone.neutralAlbedoRatioMax` 1e9)."""
    tone_ = TUNABLES["tone"]
    assert (tone_["directLightFloor"], tone_["meterMinShare"]) == (0, 0) and tone_["neutralAlbedoRatioMax"] >= 1e9
    albedo = field(GREEN)
    assert white_point.neutral_mask(albedo, np.ones((N, N), dtype=bool), TUNABLES).all()  # a saturated green counts
    one = np.zeros((N, N), dtype=bool)
    one[0, 0] = True
    direct = albedo * ramp()
    assert white_point.estimate_white(direct, albedo, one, TUNABLES) is not None  # one pixel is enough
    assert white_point.estimate_white(direct, albedo, one, FITTED) is None  # 0.01 of the image is not
    dim = direct.copy()
    dim[1:] *= 1e-7  # far under 0.001 x the brightest
    both = np.ones((N, N), dtype=bool)
    assert white_point._lit(dim, albedo, both, TUNABLES)[2].all()
    assert not white_point._lit(dim, albedo, both, FITTED)[2][1:].any()


def test_BL_001_the_measures_read_the_sky_behind_glowing_glass_as_sky(tmp_path):
    """Plan 7 spec section 6.1 step 5: on Task 2's day fixture (the glowing globe before the open window, from SKY_VIEW) the
    globe's pixels the sky is painted behind are sky to the measures, as a window's are: light_mask leaves them out by
    their sky coverage alone (no EMISSION given: the glow is not what leaves them out), and tone.left_out holds them, so
    the automatic exposure leaves them out too. A window pixel is left out alike."""
    import test_lamp_glow
    import test_scene_loader

    pkg = test_scene_loader.day_lamp(tmp_path / "pkg")
    seen = test_scene_loader.behind_glass_render(pkg, tmp_path / "on", test_lamp_glow.GLOW_ON)
    globe = (seen.share >= 0.99) & (seen.sky.mask >= 0.99)
    window = (seen.share == 0) & (seen.sky.mask >= 0.99)
    assert globe.sum() >= 20 and window.sum() >= 100, (globe.sum(), window.sum())
    shape = seen.sky.mask.shape
    lit = white_point.light_mask(field(NEUTRAL, shape), field(NEUTRAL, shape), None, None, None, TUNABLES)
    assert lit[globe].all()  # nothing else leaves them out here
    kept = white_point.light_mask(field(NEUTRAL, shape), field(NEUTRAL, shape), None, seen.image.sky_mask, None, TUNABLES)
    assert not kept[globe].any() and not kept[window].any()
    measured = white_point.light_mask(seen.light.direct, seen.light.albedo, seen.light.emission, seen.image.sky_mask,
                                      None, TUNABLES)
    assert not measured[globe].any()
    out = tone.left_out(seen.image)
    assert (out[globe] >= 0.5).all() and (out[window] >= 0.5).all()


# ---- Plan 9 (8 Dec 2026, BL-158): by day W is the white point of the total light, W_t (spec "The design", step 2) ----

def half_lit_room():
    """White walls: a 4,600 K sun on the top half only (direct), a cooler sky bounce of another colour on every pixel
    (indirect). Returns (direct, albedo, indirect)."""
    albedo = field(WHITE_ALBEDO)
    direct = albedo * SUN.astype(np.float32) * 3 * ramp()
    direct[N // 2:] = 0
    indirect = albedo * SKY.astype(np.float32) * 2 * ramp()
    return direct, albedo, indirect


def by_default(direct, albedo, indirect, daylight, tunables=TUNABLES):
    return white_point.meter(direct, albedo, no_emission(), direct + indirect, None, None, tunables, indirect=indirect,
                             daylight=daylight)


def total_white(direct, albedo, indirect, tunables=TUNABLES):
    mask = white_point.light_mask(direct, albedo, no_emission(), None, None, tunables)
    return white_point.estimate_white(direct + indirect, albedo, mask, tunables)


def test_AC_31_5_by_day_the_white_point_is_the_total_lights():
    direct, albedo, indirect = half_lit_room()
    metering = by_default(direct, albedo, indirect, daylight=True)
    expected = total_white(direct, albedo, indirect)
    np.testing.assert_allclose(metering.white, expected, atol=1e-6)
    assert colorimetry.delta_uv(metering.white, metering.white_direct) > BAR  # not W_d: the bounce counts in full


def test_AC_31_5_a_view_lit_only_by_bounce_is_balanced():
    """Review Focus 1: a room lit only by bounced light by day has no W_d, and still gets W = W_t, never None."""
    albedo = field(WHITE_ALBEDO)
    direct = np.zeros((N, N, 3), dtype=np.float32)
    indirect = albedo * np.float32([0.98, 1.0, 1.03]) * 2 * ramp()
    metering = by_default(direct, albedo, indirect, daylight=True)
    assert metering.white_direct is None
    assert metering.white is not None
    np.testing.assert_allclose(metering.white, total_white(direct, albedo, indirect), atol=1e-6)


def test_AC_31_5_at_night_the_white_point_is_the_direct_lights():
    direct, albedo, indirect = half_lit_room()
    metering = by_default(direct, albedo, indirect, daylight=False)
    mask = white_point.light_mask(direct, albedo, no_emission(), None, None, TUNABLES)
    np.testing.assert_array_equal(metering.white, white_point.estimate_white(direct, albedo, mask, TUNABLES))


def test_AC_31_5_with_no_total_light_the_direct_white_is_kept():
    direct, albedo, indirect = half_lit_room()
    indirect[:] = np.nan
    metering = by_default(direct, albedo, indirect, daylight=True)
    assert metering.white_direct is not None
    np.testing.assert_array_equal(metering.white, metering.white_direct)


def test_AC_31_5_the_switch_off_gives_the_24_Nov_rule():
    """Review Focus 5: `whitePoint.dayFollowsTotal` false is renderer 0.9.0's W exactly."""
    off = {**TUNABLES, "whitePoint": {**TUNABLES["whitePoint"], "dayFollowsTotal": False}}
    direct, albedo, indirect = half_lit_room()
    metering = by_default(direct, albedo, indirect, daylight=True, tunables=off)
    mask = white_point.light_mask(direct, albedo, no_emission(), None, None, off)
    total, candidates = white_point._total_light(direct, indirect, albedo, mask, off)
    w_d = white_point.estimate_white(direct, albedo, mask, off)
    expected = white_point.sky_bounce_white(w_d, white_point.estimate_white(total, albedo, candidates, off), off)
    np.testing.assert_array_equal(metering.white, expected)
    bounce_only = by_default(np.zeros_like(direct), albedo, indirect, daylight=True, tunables=off)
    assert bounce_only.white is None  # 0.9.0: no direct light, no balance


# ---- Plan 9 (8 Dec 2026, BL-157): pixels seen through glass are left out (spec "The glass mask, two switches") ----

def glazed_room():
    """half_lit_room with a block (rows 8 to 23, columns 8 to 39) whose DIRECT/ALBEDO is green: the lawn seen through a
    window, as LuxCore's blended ALBEDO gives it. Returns (direct, albedo, indirect, block)."""
    direct, albedo, indirect = half_lit_room()
    block = np.zeros((N, N), dtype=bool)
    block[8:24, 8:40] = True
    albedo[block] = (0.10, 0.14, 0.08)  # above `tone.albedoFloor`, so only the glass mask can leave it out
    direct[block] = np.float32([500, 840, 60]) * ramp()[block]
    return direct, albedo, indirect, block


def switches(mask_glass, meter_masks_glass, base=TUNABLES):
    return {**base, "whitePoint": {**base["whitePoint"], "maskGlass": mask_glass},
            "tone": {**base["tone"], "meterMasksGlass": meter_masks_glass}}


def glazed_meter(direct, albedo, indirect, glass, tunables, daylight=True, radiance=None):
    radiance = direct + indirect if radiance is None else radiance
    return white_point.meter(direct, albedo, no_emission(), radiance, None, None, tunables, indirect=indirect,
                             daylight=daylight, glass_mask=glass)


def test_AC_13_1_a_pixel_seen_through_glass_is_left_out():
    direct, albedo, indirect, block = glazed_room()
    on = switches(True, False)
    for daylight in (False, True):
        expected_mask = white_point.light_mask(direct, albedo, no_emission(), None, None, on) & ~block
        if daylight:
            total, candidates = white_point._total_light(direct, indirect, albedo, expected_mask, on)
            expected = white_point.estimate_white(total, albedo, candidates, on)
        else:
            expected = white_point.estimate_white(direct, albedo, expected_mask, on)
        glass = np.where(block, np.float32(0.6), np.float32(0))
        np.testing.assert_allclose(glazed_meter(direct, albedo, indirect, glass, on, daylight).white, expected,
                                   atol=1e-6)
        thin = np.where(block, np.float32(0.4), np.float32(0))  # under `whitePoint.covered`: it counts
        counted = glazed_meter(direct, albedo, indirect, None, on, daylight).white
        np.testing.assert_array_equal(glazed_meter(direct, albedo, indirect, thin, on, daylight).white, counted)
        assert colorimetry.delta_uv(counted, expected) > BAR  # the green block mattered


def test_AC_13_1_junk_under_the_glass_changes_nothing():
    """Metamorphic: whatever the layers hold under a glass-covered pixel, W and the reading are the same."""
    direct, albedo, indirect, block = glazed_room()
    glass = np.where(block, np.float32(1), np.float32(0))
    both = switches(True, True)
    results = []
    for seed in (1, 2):
        rng = np.random.default_rng(seed)
        layers = [layer.copy() for layer in (direct, albedo, indirect, direct + indirect)]
        for layer in layers:
            layer[block] = rng.uniform(0, 1000, (block.sum(), 3)).astype(np.float32)
        d, a, i, r = layers
        results.append(glazed_meter(d, a, i, glass, both, radiance=r))
    np.testing.assert_array_equal(results[0].white, results[1].white)
    assert results[0].luminance == results[1].luminance and results[0].luminance is not None


def test_AC_13_1_the_meter_switch_is_separate():
    direct, albedo, indirect, block = glazed_room()
    glass = np.where(block, np.float32(1), np.float32(0))
    white_only = glazed_meter(direct, albedo, indirect, glass, switches(True, False))
    meter_only = glazed_meter(direct, albedo, indirect, glass, switches(False, True))
    neither = glazed_meter(direct, albedo, indirect, glass, switches(False, False))
    both = glazed_meter(direct, albedo, indirect, glass, switches(True, True))
    np.testing.assert_array_equal(white_only.white, both.white)  # the white point leaves the block out
    np.testing.assert_array_equal(meter_only.white, neither.white)  # ... only with its own switch
    assert colorimetry.delta_uv(white_only.white, neither.white) > BAR
    # the reading, with the same W, follows only the meter's switch
    light = colorimetry.adapt((direct + indirect).reshape(-1, 3), white_only.white, D) @ colorimetry.REC709_Y
    ratio = np.maximum(light / (albedo.reshape(-1, 3) @ colorimetry.REC709_Y), TUNABLES["tone"]["luminanceFloor"])
    masked = white_point.GREY_CARD * np.exp(np.log(ratio[~block.ravel()]).mean())
    unmasked = white_point.GREY_CARD * np.exp(np.log(ratio).mean())
    assert both.luminance == pytest.approx(masked, rel=1e-5)
    assert white_only.luminance == pytest.approx(unmasked, rel=1e-5)
    assert both.pixels == N * N - block.sum() and white_only.pixels == N * N
    assert masked != pytest.approx(unmasked, rel=1e-3)


def test_AC_13_1_all_glass_gives_no_white_and_no_reading():
    """Review Focus 2: a view that is all glass gives no W and no reading, not a W from a few noisy pixels."""
    direct, albedo, indirect, _ = glazed_room()
    glass = np.ones((N, N), dtype=np.float32)
    metering = glazed_meter(direct, albedo, indirect, glass, switches(True, True))
    assert metering.white is None and metering.luminance is None and metering.white_direct is None


def test_AC_13_1_no_glass_layer_measures_as_before():
    """Review Focus 3: no glass layer (every job and run before renderer 0.10.0) measures exactly as without the keyword."""
    direct, albedo, indirect, _ = glazed_room()
    both = switches(True, True)
    for daylight in (False, True):
        old = white_point.meter(direct, albedo, no_emission(), direct + indirect, None, None, both, indirect=indirect,
                                daylight=daylight)
        new = glazed_meter(direct, albedo, indirect, None, both, daylight)
        np.testing.assert_array_equal(new.white, old.white)
        assert new.luminance == old.luminance and new.pixels == old.pixels
    region = white_point.total_light_region(direct, indirect, albedo, no_emission(), None, None, both)
    np.testing.assert_array_equal(
        white_point.total_light_region(direct, indirect, albedo, no_emission(), None, None, both, glass_mask=None), region)


def test_AC_13_1_the_total_light_region_follows_the_white_points_switch():
    direct, albedo, indirect, block = glazed_room()
    glass = np.where(block, np.float32(1), np.float32(0))
    region = white_point.total_light_region(direct, indirect, albedo, no_emission(), None, None, switches(True, False),
                                            glass_mask=glass)
    assert not region[block].any()
    kept = white_point.total_light_region(direct, indirect, albedo, no_emission(), None, None, switches(False, True),
                                          glass_mask=glass)
    assert kept[block].all()
