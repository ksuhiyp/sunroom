"""The colour maths of white balance and the look checks (Plan 3 Task 2): CAT16 adaptation, CIELAB, Oklab, CIEDE2000
and colour temperature, pinned by their published reference values."""
import numpy as np
import pytest

from sunroom_render import colorimetry as cm

ONES = np.ones(3)
WARM_3000K = np.array([1.0, 0.48, 0.15])  # linear Rec. 709 of a 3000 K light (evidence CW3)


def unit_y(rgb):
    rgb = np.asarray(rgb, dtype=float)
    return rgb / (cm.REC709_TO_XYZ[1] @ rgb)


def test_AC_31_3_cat16_is_the_identity_at_d65_or_degree_0():
    np.testing.assert_allclose(cm.adaptation_matrix(ONES, 0.85), np.eye(3), atol=1e-6)
    np.testing.assert_allclose(cm.adaptation_matrix(unit_y([1.3, 1.0, 0.6]), 0.0), np.eye(3), atol=1e-6)


def test_AC_31_3_full_adaptation_maps_the_illuminant_to_white():
    w = unit_y(WARM_3000K)
    np.testing.assert_allclose(cm.adaptation_matrix(w, 1.0) @ w, ONES, atol=1e-5)


def test_AC_31_3_partial_adaptation_keeps_one_minus_d_of_the_tint():
    w = unit_y(WARM_3000K)
    np.testing.assert_allclose(cm.adaptation_matrix(w, 0.85) @ w, 0.85 * ONES + 0.15 * w, atol=1e-5)


def test_AC_31_3_the_white_must_have_unit_luminance():
    with pytest.raises(AssertionError):
        cm.adaptation_matrix(WARM_3000K, 0.85)  # Y = 0.57, not 1


def test_AC_31_3_adapt_returns_the_input_when_off_and_clips_negatives():
    rgb = np.random.default_rng(1).uniform(0, 5, (4, 5, 3)).astype(np.float32)
    assert cm.adapt(rgb, None, 0.85) is rgb
    assert cm.adapt(rgb, unit_y(WARM_3000K), 0.0) is rgb
    adapted = cm.adapt(rgb, unit_y(WARM_3000K), 0.85)
    m = cm.adaptation_matrix(unit_y(WARM_3000K), 0.85)
    np.testing.assert_allclose(adapted, np.maximum(rgb @ m.T, 0), rtol=1e-5, atol=1e-6)
    saturated = np.array([[[0.0, 0.0, 1.0]]], dtype=np.float32)  # pure blue goes negative in red under a warm W
    assert (saturated @ m.T).min() < 0
    assert cm.adapt(saturated, unit_y(WARM_3000K), 0.85).min() == 0
    assert adapted.dtype == np.float32


@pytest.mark.parametrize("lab1, lab2, expected", [
    ((50, 2.6772, -79.7751), (50, 0, -82.7485), 2.0425),
    ((50, 0, 0), (50, -1, 2), 2.3669),
    ((50, 2.5, 0), (73, 25, -18), 27.1492),
])
def test_delta_e2000_matches_sharma_wu_dalal(lab1, lab2, expected):
    """G. Sharma, W. Wu, E. N. Dalal, "The CIEDE2000 color-difference formula: implementation notes, supplementary test
    data, and mathematical observations", Color Res. Appl. 30 (2005), Table 1."""
    assert cm.delta_e2000(np.array(lab1, float), np.array(lab2, float)) == pytest.approx(expected, abs=1e-4)
    assert cm.delta_e2000(np.array(lab2, float), np.array(lab1, float)) == pytest.approx(expected, abs=1e-4)


def test_oklab_of_white_and_cct_of_d65_and_3000_k():
    np.testing.assert_allclose(cm.oklab(ONES), [1, 0, 0], atol=1e-4)
    assert cm.cct(ONES) == pytest.approx(6504, abs=10)
    assert cm.cct(WARM_3000K) == pytest.approx(3000, abs=150)


def test_lab_of_white_is_neutral_and_chroma_hue_of_a_red():
    np.testing.assert_allclose(cm.lab_from_rgb(ONES), [100, 0, 0], atol=1e-6)
    c, h = cm.chroma_hue(cm.lab_from_rgb(np.array([1.0, 0.0, 0.0])))
    assert c > 50 and 0 < h < 90  # sRGB red sits at about 40 degrees in CIELAB


def test_delta_uv_is_zero_for_the_same_chromaticity_and_grows_with_tint():
    assert cm.delta_uv(ONES, 3 * ONES) == pytest.approx(0, abs=1e-12)
    assert cm.delta_uv(ONES, WARM_3000K) > 0.02


def test_colorchecker_has_24_srgb8_patches():
    assert cm.COLORCHECKER_SRGB8.shape == (24, 3) and cm.COLORCHECKER_SRGB8.dtype == np.uint8
    np.testing.assert_array_equal(cm.COLORCHECKER_SRGB8[18], [243, 243, 242])  # white 9.5
    np.testing.assert_array_equal(cm.COLORCHECKER_SRGB8[23], [52, 52, 52])  # black 2


def test_AC_31_5_planck_uv_matches_illuminant_a():
    """CIE standard illuminant A is a 2856 K Planckian radiator: x, y = 0.44757, 0.40745, which is u, v = 0.2560,
    0.3495 in CIE 1960 (CIE 15:2004 Table T.1; Krystek 1985 fits the locus to this accuracy)."""
    u, v = cm.planck_uv(2856.0)
    assert u == pytest.approx(0.2560, abs=2e-4)
    assert v == pytest.approx(0.3495, abs=2e-4)


def test_AC_31_5_planck_uv_takes_an_array_of_temperatures():
    uv = cm.planck_uv(np.array([2856.0, 6500.0]))
    assert uv.shape == (2, 2)
    np.testing.assert_allclose(uv[0], cm.planck_uv(2856.0))


def test_AC_31_5_cct_duv_of_d65():
    """D65 sits at 6504 K and 0.0032 above the Planckian locus (CIE 15:2004; Ohno 2014 gives Duv +0.0032)."""
    temperature, duv = cm.cct_duv(ONES)
    assert temperature == pytest.approx(6504, abs=15)
    assert duv == pytest.approx(0.0032, abs=0.0003)


def test_AC_31_5_a_white_on_the_locus_has_duv_0():
    temperature, duv = cm.cct_duv(cm.white_at(3000.0, 0.0))
    assert temperature == pytest.approx(3000, abs=2)
    assert duv == pytest.approx(0, abs=1e-5)


@pytest.mark.parametrize("temperature, duv", [(2700.0, 0.002), (6500.0, -0.003), (10000.0, 0.0)])
def test_AC_31_5_white_at_round_trips_through_cct_duv(temperature, duv):
    white = cm.white_at(temperature, duv)
    assert cm.REC709_Y @ white == pytest.approx(1, abs=1e-6)
    got_temperature, got_duv = cm.cct_duv(white)
    assert got_temperature == pytest.approx(temperature, rel=1e-3)
    assert got_duv == pytest.approx(duv, abs=1e-5)


def test_AC_31_5_a_positive_duv_is_greener_and_a_negative_one_pinker():
    def green_share(white):
        return white[1] / (white[0] + white[2])

    assert green_share(cm.white_at(4000.0, 0.01)) > green_share(cm.white_at(4000.0, 0.0)) \
        > green_share(cm.white_at(4000.0, -0.01))


def test_AC_31_5_a_white_bluer_than_the_range_is_clamped_and_finite():
    temperature, duv = cm.cct_duv(np.array([0.6, 0.8, 1.6]))
    assert temperature == pytest.approx(cm.CCT_RANGE_K[1], abs=1e-6)
    assert np.isfinite(duv)


def test_AC_31_5_a_white_warmer_than_the_range_is_clamped_at_its_lower_end():
    temperature, duv = cm.cct_duv(np.array([1.0, 0.0, 0.0]))  # sRGB red: its nearest locus point lies past the 1000 K end
    assert temperature == pytest.approx(cm.CCT_RANGE_K[0], abs=1e-6)
    assert np.isfinite(duv)
