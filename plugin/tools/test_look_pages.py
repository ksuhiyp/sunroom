# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The look page tool (UC-41, AC-41-1, AC-41-2; Plan 3 Tasks 11-12): tone columns re-toned from one render, crops,
the AgX-vs-PBR-Neutral round's pairs, and the rule pages."""
import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

import compare
import look_pages
from sunroom_render import colorimetry, tone
from sunroom_render.linear_image import LinearImage

TUNABLES = json.loads(compare.TUNABLES.read_text(encoding="utf-8"))
CROPS = Path(look_pages.__file__).with_name("look_crops.json")


def tunables_with(**tone_values):
    return {**TUNABLES, "tone": {**TUNABLES["tone"], **tone_values}}


def day_image(shape=(24, 32), level=200.0, seed=11):
    rng = np.random.default_rng(seed)
    radiance = (level * (0.3 + 1.4 * rng.random((*shape, 3)))).astype(np.float32)
    w = np.array([1.15, 1.0, 0.8])
    return LinearImage(radiance, None, None, "auto", white_point=(w / (colorimetry.REC709_Y @ w)).astype(np.float32),
                       metered_luminance=level * 0.18)


def test_AC_41_2_today_is_filmic_at_todays_reflected_exposure():
    """GPU Photo 0.3.0's look: filmic, unbalanced, at today's reflected automatic exposure (the frozen tone block),
    dithered as everything now is. Without that exposure a filmic column would be a white frame."""
    image = day_image()
    ev = tone.auto_ev(image.radiance, {"tone": look_pages.TODAY_TONE}, tone.left_out(image))
    expected = tone.display(replace(image, tonemap="filmic"), ev, TUNABLES)[0]
    np.testing.assert_array_equal(look_pages.today_image(image, TUNABLES), expected)
    assert 40 <= look_pages.today_image(image, TUNABLES).mean() <= 220
    assert tone.display(replace(image, tonemap="filmic"), 0.0, TUNABLES)[0].mean() > 250  # unexposed: white


def test_AC_41_2_the_matched_neutral_puts_mid_grey_on_agxs_code():
    level = 40.0  # a grey of this luminance metered at it, with L_ref at it: 0.18 after exposure
    tunables = tunables_with(referenceLuminance=level)
    image = LinearImage(np.full((16, 16, 3), level, dtype=np.float32), None, None, "auto", metered_luminance=level)
    new = look_pages.new_image(image, tunables).astype(int)
    matched = look_pages.neutral_image(image, tunables, matched=True).astype(int)
    plain = look_pages.neutral_image(image, tunables, matched=False).astype(int)
    assert abs(np.median(new) - np.median(matched)) <= 1, (np.median(new), np.median(matched))
    assert abs(np.median(new) - 127) <= 1
    assert abs(np.median(plain) - 105) <= 1.5


def test_AC_41_2_unbalanced_is_auto_at_degree_0():
    image = day_image()
    expected = tone.display(image, 0.0, tunables_with(whiteBalanceDegree=0.0))[0]
    np.testing.assert_array_equal(look_pages.unbalanced_image(image, TUNABLES), expected)
    assert not np.array_equal(look_pages.unbalanced_image(image, TUNABLES), look_pages.new_image(image, TUNABLES))


def test_AC_41_2_matched_columns_take_the_given_exposure():
    """The toggle's 'matched to SunFlow's brightness' columns: each column's automatic EV replaced by the given one, so
    the scale is 2^ev whatever the column's own exposure would have been."""
    image, ev = day_image(), -7.25
    scaled = colorimetry.adapt(image.radiance, image.white_point, TUNABLES["tone"]["whiteBalanceDegree"])
    expected_new = tone.dither_quantise(tone.agx(scaled * np.float32(2.0 ** ev)) * 255)
    np.testing.assert_array_equal(look_pages.matched_image(image, TUNABLES, "new", ev), expected_new)
    np.testing.assert_array_equal(look_pages.matched_image(image, TUNABLES, "today", ev),
                                  tone.display(replace(image, tonemap="filmic"), ev, TUNABLES)[0])
    expected_neutral = tone.dither_quantise(tone.srgb_encode(tone.pbr_neutral(scaled * np.float32(2.0 ** ev))) * 255)
    np.testing.assert_array_equal(look_pages.matched_image(image, TUNABLES, "neutral", ev), expected_neutral)
    unbalanced = tone.dither_quantise(tone.agx(image.radiance * np.float32(2.0 ** ev)) * 255)
    np.testing.assert_array_equal(look_pages.matched_image(image, TUNABLES, "unbalanced", ev), unbalanced)
    with pytest.raises(ValueError):
        look_pages.matched_image(image, TUNABLES, "sunflow", ev)


def test_AC_41_2_crop_is_nearest_neighbour():
    rgb = np.arange(4 * 6 * 3, dtype=np.uint8).reshape(4, 6, 3)
    out = look_pages.crop(rgb, (1, 1, 4, 3), scale=2)
    assert out.shape == (4, 6, 3)
    np.testing.assert_array_equal(out[::2, ::2], rgb[1:3, 1:4])
    np.testing.assert_array_equal(out[1::2, 1::2], rgb[1:3, 1:4])


def test_AC_41_2_curve_pairs_are_seeded_and_the_key_names_agx():
    ids = [f"crop{i}" for i in range(8)]
    pairs, key = look_pages.curve_pairs(ids, seed=7)
    again, key_again = look_pages.curve_pairs(ids, seed=7)
    assert pairs == again and key == key_again
    assert [pair[0] for pair in pairs] == ids
    assert {(pair[1], pair[2]) for pair in pairs} == {("agx", "neutral"), ("neutral", "agx")}  # both orders occur
    for crop_id, left, right in pairs:
        assert {left, right} == {"agx", "neutral"}
        assert key[crop_id] == ("left" if left == "agx" else "right")


def test_AC_41_2_every_crop_box_lies_inside_its_case_image():
    crops = json.loads(CROPS.read_text(encoding="utf-8"))["crops"]
    width, height = compare.LOOK_IMAGE_SIZE
    assert len({crop["id"] for crop in crops}) == len(crops)
    for crop in crops:
        x0, y0, x1, y1 = crop["box"]
        assert 0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height, crop["id"]
        assert crop["rules"], crop["id"]
    curve_round = [crop for crop in crops if crop["curveRound"]]
    assert 0 < len(curve_round) <= look_pages.CURVE_ROUND_MAX
    for crop in curve_round:
        assert set(crop["rules"]) & set(look_pages.CURVE_ROUND_RULES), crop["id"]
    teach = {(lesson["rule"], lesson["column"], lesson["verdict"]) for crop in crops for lesson in crop["teach"]}
    assert ("TM4", "today", "fail") in teach and ("MT1", "sunflow", "fail") in teach
