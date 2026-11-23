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
    agx = tone.display(image, 0.0, tunables, curve="agx")[0].astype(int)
    matched = look_pages.neutral_image(image, tunables, matched=True).astype(int)
    plain = look_pages.neutral_image(image, tunables, matched=False).astype(int)
    assert abs(np.median(agx) - np.median(matched)) <= 1, (np.median(agx), np.median(matched))
    assert abs(np.median(agx) - 127) <= 1
    assert abs(np.median(plain) - 105) <= 1.5
    # since Suhayb's pick (Task 16) the shipped image is PBR Neutral, unmatched: mid-grey at 105
    assert abs(np.median(look_pages.new_image(image, tunables)) - 105) <= 1.5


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
    expected_new = tone.dither_quantise(tone.srgb_encode(tone.pbr_neutral(scaled * np.float32(2.0 ** ev))) * 255)
    np.testing.assert_array_equal(look_pages.matched_image(image, TUNABLES, "new", ev), expected_new)
    np.testing.assert_array_equal(look_pages.matched_image(image, TUNABLES, "today", ev),
                                  tone.display(replace(image, tonemap="filmic"), ev, TUNABLES)[0])
    expected_other = tone.dither_quantise(tone.agx(scaled * np.float32(2.0 ** ev)) * 255)  # the other curve: AgX
    np.testing.assert_array_equal(look_pages.matched_image(image, TUNABLES, "other", ev), expected_other)
    unbalanced = tone.dither_quantise(tone.srgb_encode(tone.pbr_neutral(image.radiance * np.float32(2.0 ** ev))) * 255)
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


# ---- Plan 3 Task 12: rule pages, teaching page, curve round page ----

import re  # noqa: E402

from PIL import Image  # noqa: E402

RULEBOOK = """# Look rules

## A. Colour and white balance
### CW5 Sun colour depends on elevation
- **You should see:** a warmer sun when it is low.
- **You should not see:** a white noon sun at dusk.
- **Why:** the atmosphere filters blue more at low sun.
- **Owner:** MATERIAL
- **Check:** EYE
- **Source:** [CT]
### CW7 The colour of an object must look like the object
- **You should see:** red bricks look red.
- **You should not see:** bricks turned orange-yellow.
- **Why:** the eye knows the colour of known objects.
- **Numbers:** ColorChecker dE2000 reported.
- **Owner:** MATERIAL+TONE
- **Check:** AUTO `colourChart` / EYE
- **Source:** [KH-README]

## D. Materials
### MT3 Fresnel on dielectrics
- **You should see:** reflections rise at grazing angles.
- **You should not see:** a floor as shiny head-on as at grazing.
- **Why:** Fresnel.
- **Owner:** MATERIAL
- **Check:** EYE
- **Source:** [PBR]
### MT8 Mirrors
- **You should see:** a sharp mirror.
- **You should not see:** a blurred mirror.
- **Why:** mirrors are smooth.
- **Owner:** MATERIAL
- **Check:** EYE
- **Source:** [PBR]
"""
FIXTURE_CROPS = {"crops": [
    {"id": "c1-wall", "case": "c1", "box": [2, 2, 30, 20], "title": "Case 1: wall", "rules": ["CW7", "CW5", "MT3"],
     "curveRound": True, "teach": [{"rule": "MT3", "column": "sunflow", "verdict": "fail", "caption": "flat shine"},
                                   {"rule": "MT3", "column": "new", "verdict": "pass", "caption": "grazing shine"}]},
    {"id": "c2-floor", "case": "c2", "box": [10, 10, 40, 30], "title": "Case 2: floor", "rules": ["CW7"],
     "curveRound": True, "teach": []}]}
WINDOWS = "C:\\Users\\Suhayb\\AppData\\Local\\Sunroom\\compare\\fixture"


def fixture_run(tmp_path):
    """A run folder as compare.py leaves it: two cases, each with sunflow.png, gpu/final.npz (a white point and a
    reading) and gpu/measure.npz; c1 has yafaray.png, c2 has none and report.json says why."""
    run = tmp_path / "run"
    rng = np.random.default_rng(5)
    for case in ("c1", "c2"):
        (run / case / "gpu").mkdir(parents=True)
        albedo = (0.2 + 0.6 * rng.random((48, 64, 3))).astype(np.float32)
        light = np.float32([1.0, 0.8, 0.6]) * 40
        direct = albedo * light
        w = light / (colorimetry.REC709_Y @ light)
        LinearImage(direct * 1.4, None, None, "auto", white_point=w.astype(np.float32),
                    metered_luminance=7.0).save(run / case / "gpu" / "final.npz")
        with open(run / case / "gpu" / "measure.npz", "wb") as file:
            np.savez(file, direct=direct, albedo=albedo, emission=np.zeros_like(albedo))
        Image.fromarray(np.full((48, 64, 3), 110, dtype=np.uint8)).save(run / case / "sunflow.png")
    Image.fromarray(np.full((48, 64, 3), 90, dtype=np.uint8)).save(run / "c1" / "yafaray.png")
    (run / "report.json").write_text(json.dumps({"cases": {"c1": {"notes": []}, "c2": {"notes": [
        "YafaRay: not available (UnsatisfiedLinkError: no yafarayjni in java.library.path)"]}}}), encoding="utf-8")
    return run


def windows_of(path):
    return WINDOWS + "\\" + str(path).replace("/", "\\")


def build(tmp_path, seed=3):
    run = fixture_run(tmp_path)
    out = run / "look"
    result = look_pages.build_pages(run, look_pages.parse_rules(RULEBOOK), FIXTURE_CROPS, TUNABLES, out, seed,
                                    windows=windows_of)
    return run, out, result


def test_AC_41_2_parse_rules_reads_every_field_and_names_a_broken_rule():
    rules = look_pages.parse_rules(RULEBOOK)
    assert [rule.id for rule in rules] == ["CW5", "CW7", "MT3", "MT8"]
    cw7 = rules[1]
    assert cw7.title == "The colour of an object must look like the object"
    assert cw7.section == "A. Colour and white balance"
    assert cw7.see == "red bricks look red." and cw7.not_see == "bricks turned orange-yellow."
    assert cw7.why == "the eye knows the colour of known objects."
    assert cw7.numbers == "ColorChecker dE2000 reported." and rules[0].numbers is None
    assert cw7.owner == "MATERIAL+TONE" and cw7.check == "AUTO `colourChart` / EYE"
    assert cw7.eye and rules[0].eye
    broken = RULEBOOK.replace("- **Why:** Fresnel.\n", "")
    with pytest.raises(ValueError, match="MT3"):
        look_pages.parse_rules(broken)


def test_AC_41_2_pages_open_offline(tmp_path):
    _, out, _ = build(tmp_path)
    pages = sorted(out.glob("*.html"))
    assert {page.name for page in pages} >= {"index.html", "1-colour.html", "4-materials.html", "look-rules.html",
                                             "curve-round.html"}
    for page in pages:
        for link in re.findall(r'(?:src|href)="([^"]+)"', page.read_text(encoding="utf-8")):
            if link.startswith("#"):
                continue
            target = (out / link.split("#")[0]).resolve()
            assert target.is_file() and out.resolve() in target.parents, (page.name, link)


def captions(html_text):
    return re.findall(r"<figcaption>(.*?)</figcaption>", html_text, flags=re.S)


def rule_block(html_text, rule_id):
    start = html_text.index(f'id="{rule_id}"')
    end = html_text.find('<section class="rule"', start)
    return html_text[start:end if end > 0 else len(html_text)]


def test_AC_41_2_columns_are_new_today_sunflow_yafaray_with_neutral_on_colour_rules(tmp_path):
    _, out, _ = build(tmp_path)
    colour = (out / "1-colour.html").read_text(encoding="utf-8")
    cw7 = " ".join(captions(rule_block(colour, "CW7")))
    assert look_pages.LABELS["other"] == "AgX"  # the curve that does not ship, beside the one that does
    for label in ("GPU new", "GPU today", "SunFlow", "YafaRay", "AgX"):
        assert label in cw7, label
    cw5 = rule_block(colour, "CW5")
    assert "GPU new at D = 0" in " ".join(captions(cw5)) and "K" in cw5  # W's colour temperature beside it
    materials = (out / "4-materials.html").read_text(encoding="utf-8")
    mt3 = " ".join(captions(rule_block(materials, "MT3")))
    assert "GPU new" in mt3 and "AgX" not in mt3 and "D = 0" not in mt3
    assert "automatic (as GPU Photo shows it)" in colour
    assert "matched to SunFlow's brightness (comparison only)" in colour


def test_AC_41_2_a_missing_yafaray_image_says_not_available_with_the_reason(tmp_path):
    _, out, _ = build(tmp_path)
    colour = (out / "1-colour.html").read_text(encoding="utf-8")
    assert "not available: UnsatisfiedLinkError: no yafarayjni in java.library.path" in colour


def test_AC_41_1_the_teaching_page_shows_every_eye_rule_with_a_labelled_crop(tmp_path):
    _, out, _ = build(tmp_path)
    teach = (out / "look-rules.html").read_text(encoding="utf-8")
    for rule_id in ("CW5", "CW7", "MT3", "MT8"):
        assert f'id="{rule_id}"' in teach, rule_id
    mt3 = rule_block(teach, "MT3")
    assert "MT3 fail" in mt3 and "MT3 pass" in mt3 and "flat shine" in mt3
    assert "no crop yet" in rule_block(teach, "MT8")


def test_AC_41_2_the_curve_round_page_names_no_curve_and_the_key_sits_outside_look(tmp_path):
    run, out, result = build(tmp_path)
    page = (out / "curve-round.html").read_text(encoding="utf-8")
    assert not re.search(r"agx|neutral", page, flags=re.I)
    assert captions(page).count("Left") == 2 and captions(page).count("Right") == 2
    assert "1." in page and "2." in page
    key = json.loads((run / "curve-round-key.json").read_text(encoding="utf-8"))
    assert not (out / "curve-round-key.json").exists() and result["key"] == windows_of(run / "curve-round-key.json")
    _, expected = look_pages.curve_pairs(["c1-wall", "c2-floor"], 3)
    assert key["agx"] == expected
    linked = re.findall(r'(?:src|href)="([^"]+)"', page)  # the round's images name no curve either
    assert linked and not [link for link in linked if re.search(r"agx|neutral", link, flags=re.I)]


def test_AC_41_2_every_page_carries_its_full_windows_path(tmp_path):
    _, out, result = build(tmp_path)
    for page in out.glob("*.html"):
        assert windows_of(page) in page.read_text(encoding="utf-8"), page.name
    assert sorted(result["pages"]) == sorted(windows_of(page) for page in out.glob("*.html"))


def test_AC_41_2_a_crop_may_set_its_own_scale(tmp_path):
    """A whole-frame view (Plan 3 Task 17: CW1, CW2, CW4 judge the whole frame) is shown at 1x, not the crops' 2x."""
    run = fixture_run(tmp_path)
    crops = {"crops": [{"id": "c1-full", "case": "c1", "box": [0, 0, 64, 48], "title": "Case 1: whole frame",
                        "rules": ["CW7"], "curveRound": False, "teach": [], "scale": 1}]}
    out = run / "look"
    look_pages.build_pages(run, look_pages.parse_rules(RULEBOOK), crops, TUNABLES, out, 3, windows=windows_of)
    assert Image.open(out / "img" / "c1-full-new-a.png").size == (64, 48)
