# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The look page tool (UC-41, AC-41-1, AC-41-2; Plan 3 Tasks 11-12): tone columns re-toned from one render, crops,
the AgX-vs-PBR-Neutral round's pairs, and the rule pages."""
import html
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
        wraps = crop["case"] == "example7-panorama" and -width < x0 < 0  # a seam crop wraps round the edge (BL-096)
        assert (wraps or 0 <= x0 < x1) and 0 <= x1 <= width and 0 <= y0 < y1 <= height, crop["id"]
        assert crop["rules"] or crop.get("verdict"), crop["id"]  # a Plan 7 verdict crop is judged on its verdict page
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
                                   {"rule": "MT3", "column": "new", "verdict": "pass", "caption": "grazing shine"},
                                   {"rule": "MT3", "column": "before", "verdict": "fail", "caption": "dull shine"},
                                   {"rule": "MT3", "column": "today", "verdict": "fail", "caption": "0.3.0 shine"}]},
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


def stored_image(folder, seed, shape=(48, 64)):
    """A linear image in `folder`/final.npz with a white point of its own, as a renderer 0.4.0 job stores one: tone
    record included, written the way the 23 Nov run's files are (AgX, the look fixes' reference luminance)."""
    folder.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)
    light = np.float32([0.7, 0.9, 1.2]) * (30 + seed)
    image = LinearImage((light * (0.2 + 0.6 * rng.random((*shape, 3)))).astype(np.float32), None, None, "auto",
                        white_point=(light / (colorimetry.REC709_Y @ light)).astype(np.float32),
                        metered_luminance=5.0 + seed,
                        tone_record={"curve": "agx", "key": 0.18, "adaptation": 0.82, "referenceLuminance": 208.13,
                                     "whiteBalanceDegree": 0.85})
    image.save(folder / "final.npz")
    return image


def previous_run(tmp_path, name="20261125-024031"):
    """A previous run as far as the fixture goes: c1 has an image, c2 is a case that did not exist then. Its folder is
    named as a comparison run's is (`yyyyMMdd-HHmmss`; this one is Plan 4's of 25 Nov)."""
    previous = tmp_path / name
    return previous, stored_image(previous / "c1" / "gpu", seed=21)


def build(tmp_path, seed=3, previous=None, crops=FIXTURE_CROPS, renderer=None):
    run = fixture_run(tmp_path)
    out = run / "look"
    result = look_pages.build_pages(run, look_pages.parse_rules(RULEBOOK), crops, TUNABLES, out, seed,
                                    windows=windows_of, previous=previous, previous_renderer=renderer)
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


def test_AC_41_2_columns_are_new_before_sunflow_yafaray_with_neutral_on_colour_rules(tmp_path):
    # Plan 4 Task 13, on purpose: "GPU before" (the 23 Nov image, or the lamps not glowing) replaces 0.3.0's "GPU today"
    # on the rule pages, because Plan 4's question is whether the new image is a regression against the last one Suhayb
    # judged; the 0.3.0 look is kept for the teaching page only (test below).
    previous, _ = previous_run(tmp_path)
    _, out, _ = build(tmp_path, previous=previous)
    colour = (out / "1-colour.html").read_text(encoding="utf-8")
    cw7 = " ".join(captions(rule_block(colour, "CW7")))
    assert look_pages.LABELS["other"] == "AgX"  # the curve that does not ship, beside the one that does
    for label in ("GPU new", "GPU before", "SunFlow", "YafaRay", "AgX"):
        assert label in cw7, label
    assert cw7.index("GPU new") < cw7.index("GPU before") < cw7.index("SunFlow") < cw7.index("YafaRay")
    assert "GPU today" not in colour
    cw5 = rule_block(colour, "CW5")
    assert "GPU new at D = 0" in " ".join(captions(cw5)) and "K" in cw5  # W's colour temperature beside it
    materials = (out / "4-materials.html").read_text(encoding="utf-8")
    mt3 = " ".join(captions(rule_block(materials, "MT3")))
    assert "GPU new" in mt3 and "GPU before" in mt3 and "AgX" not in mt3 and "D = 0" not in mt3
    assert "GPU today" not in materials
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


# ---- Plan 4 Task 13: the "GPU before" column ----


def figure_of(html_text, rule_id, case_id, label):
    """The <figure> of the column captioned `label` in the row of `case_id` under `rule_id`."""
    block = rule_block(html_text, rule_id)
    row = block[block.index(f"({case_id})"):]
    row = row[:row.find("<h3>") if "<h3>" in row else len(row)]
    return next(figure for figure in re.findall(r"<figure>.*?</figure>", row, flags=re.S) if label in figure)


def test_AC_41_2_before_is_the_previous_runs_image_as_it_was_toned(tmp_path):
    previous, image = previous_run(tmp_path)
    run, out, _ = build(tmp_path, previous=previous, renderer="0.5.0")
    box = FIXTURE_CROPS["crops"][0]["box"]
    # the stored white point and meter reading are used as they are (a 0.4.0 file), toned as the new column is
    expected = look_pages.crop(look_pages.new_image(LinearImage.load(previous / "c1" / "gpu" / "final.npz"), TUNABLES),
                               box)
    shown = np.asarray(Image.open(out / "img" / "c1-wall-before-a.png"))
    np.testing.assert_array_equal(shown, expected)
    assert not np.array_equal(shown, np.asarray(Image.open(out / "img" / "c1-wall-new-a.png")))
    unbalanced = look_pages.crop(look_pages.new_image(replace(image, white_point=None), TUNABLES), box)
    assert not np.array_equal(shown, unbalanced)  # its own W, not a neutral one
    # coordinator's ruling: today's curve (PBR Neutral, 159.71), not the tone_record's (AgX, 208.13: the 23 Nov look)
    record = image.tone_record
    own = {**TUNABLES, "tone": {**TUNABLES["tone"], "key": record["key"], "adaptation": record["adaptation"],
                                "referenceLuminance": record["referenceLuminance"]}}
    assert not np.array_equal(shown, look_pages.crop(tone.display(look_pages._auto(image), 0.0, own,
                                                                  curve=record["curve"])[0], box))
    # the toggle's other mode: the same render at the exposure that matches SunFlow's mean, as the other GPU columns
    sunflow = np.asarray(Image.open(run / "c1" / "sunflow.png").convert("RGB"))
    ev = compare.matched_ev(image.radiance, sunflow)
    np.testing.assert_array_equal(np.asarray(Image.open(out / "img" / "c1-wall-before-f.png")),
                                  look_pages.crop(look_pages.matched_image(image, TUNABLES, "before", ev), box))
    colour = (out / "1-colour.html").read_text(encoding="utf-8")
    before = figure_of(colour, "CW7", "c1", "GPU before")
    assert "25 Nov (renderer 0.5.0)" in before and 'src="img/c1-wall-before-a.png"' in before
    assert html.escape("today's curve") in before and "not available" not in before
    # the index tells Suhayb what GPU before is, so a curve difference is not taken for a regression
    index = (out / "index.html").read_text(encoding="utf-8")
    assert "GPU before: the render of the previous run, 25 Nov (renderer 0.5.0)" in index  # (index lines are not escaped)
    assert windows_of(previous) in index
    assert "toned with today's curve (PBR Neutral)" in index and "not the curve it was first toned with" in index
    assert "lamps not glowing" in index


def test_AC_41_2_before_of_a_new_lamp_case_is_its_glow_off_render(tmp_path):
    previous, _ = previous_run(tmp_path)
    run = fixture_run(tmp_path)  # c2 is not in the previous run; Task 9 renders its glow-off image beside its `gpu`
    glow_off = stored_image(run / "c2" / compare.NO_GLOW, seed=33)
    out = run / "look"
    look_pages.build_pages(run, look_pages.parse_rules(RULEBOOK), FIXTURE_CROPS, TUNABLES, out, 3,
                           windows=windows_of, previous=previous)
    box = FIXTURE_CROPS["crops"][1]["box"]
    np.testing.assert_array_equal(np.asarray(Image.open(out / "img" / "c2-floor-before-a.png")),
                                  look_pages.crop(look_pages.new_image(glow_off, TUNABLES), box))
    colour = (out / "1-colour.html").read_text(encoding="utf-8")
    c2 = figure_of(colour, "CW7", "c2", "GPU before")
    assert "lamps not glowing" in c2 and "25 Nov" not in c2 and "not available" not in c2
    assert "lamps not glowing" not in figure_of(colour, "CW7", "c1", "GPU before")  # c1 keeps the previous run's image


def test_AC_41_2_before_of_a_case_with_neither_says_not_available_new_case(tmp_path):
    previous, _ = previous_run(tmp_path)
    _, out, _ = build(tmp_path, previous=previous)  # c2: not in the previous run, no glow-off render
    colour = (out / "1-colour.html").read_text(encoding="utf-8")
    assert "not available: new case" in figure_of(colour, "CW7", "c2", "GPU before")
    assert not (out / "img" / "c2-floor-before-a.png").exists()


def test_AC_41_2_without_a_previous_run_before_is_only_the_glow_off_render(tmp_path):
    _, out, _ = build(tmp_path)  # no previous, no glow-off render: not "new case", which would be untrue
    colour = (out / "1-colour.html").read_text(encoding="utf-8")
    for case in ("c1", "c2"):
        assert "not available: no previous run was given" in figure_of(colour, "CW7", case, "GPU before")
    index = (out / "index.html").read_text(encoding="utf-8")
    assert "No previous run was given" in index and "today's curve (PBR Neutral)" in index


def test_AC_41_2_a_previous_image_of_another_size_is_not_shown(tmp_path):
    previous = tmp_path / "previous"
    stored_image(previous / "c1" / "gpu", seed=21, shape=(24, 32))
    _, out, _ = build(tmp_path, previous=previous)
    colour = (out / "1-colour.html").read_text(encoding="utf-8")
    assert html.escape("not available: the previous run's image is another size") in figure_of(colour, "CW7", "c1",
                                                                                                "GPU before")


def test_AC_41_1_the_teaching_page_keeps_today_and_shows_a_before_lesson(tmp_path):
    previous, image = previous_run(tmp_path)
    _, out, _ = build(tmp_path, previous=previous, renderer="0.5.0")
    teach = (out / "look-rules.html").read_text(encoding="utf-8")
    mt3 = rule_block(teach, "MT3")
    box = FIXTURE_CROPS["crops"][0]["box"]
    before = look_pages.crop(look_pages.new_image(image, TUNABLES), box, 2)  # the teaching page's crops are at 2x
    own = LinearImage.load(out.parent / "c1" / "gpu" / "final.npz")  # 0.3.0's look is of this run's own render
    today = look_pages.crop(look_pages.today_image(own, TUNABLES), box, 2)
    np.testing.assert_array_equal(np.asarray(Image.open(out / "img" / "teach-c1-wall-MT3-before.png")), before)
    np.testing.assert_array_equal(np.asarray(Image.open(out / "img" / "teach-c1-wall-MT3-today.png")), today)
    assert "dull shine" in mt3 and "GPU before" in mt3 and "25 Nov (renderer 0.5.0)" in mt3
    assert "0.3.0 shine" in mt3 and "GPU today" in mt3  # kept here, and only here
    # with no previous run the lesson says so instead of failing
    _, bare, _ = build(tmp_path / "bare")
    assert "not available" in rule_block((bare / "look-rules.html").read_text(encoding="utf-8"), "MT3")


def noglow_crops(*columns):
    """c1's crop with one MT3 lesson per column given (all fails), for the glow-off lesson column."""
    lessons = [{"rule": "MT3", "column": column, "verdict": "fail", "caption": f"lesson {column}"} for column in columns]
    return {"crops": [{**FIXTURE_CROPS["crops"][0], "teach": lessons}]}


def test_UC_41_a_lessons_noglow_column_is_the_glow_off_render_even_when_the_previous_run_holds_the_case(tmp_path):
    """Final review finding 1: the previous run (Plan 4's) holds the lamp cases, so GPU before is its render, with the
    glow. The lesson that must show a lamp drawn dark reads `<case>/gpu-noglow/final.npz` whatever run is given, and its
    caption says what it is; the verdict pages' GPU before stays the previous run's render."""
    previous, prev_image = previous_run(tmp_path)  # holds c1, with the glow
    run = fixture_run(tmp_path)
    glow_off = stored_image(run / "c1" / compare.NO_GLOW, seed=33)
    out = run / "look"
    crops = noglow_crops("before", "noglow")
    look_pages.build_pages(run, look_pages.parse_rules(RULEBOOK), crops, TUNABLES, out, 3, windows=windows_of,
                           previous=previous, previous_renderer="0.5.0")
    box = crops["crops"][0]["box"]
    shown = np.asarray(Image.open(out / "img" / "teach-c1-wall-MT3-noglow.png"))
    np.testing.assert_array_equal(shown, look_pages.crop(look_pages.new_image(glow_off, TUNABLES), box, 2))
    before = np.asarray(Image.open(out / "img" / "teach-c1-wall-MT3-before.png"))
    np.testing.assert_array_equal(before, look_pages.crop(look_pages.new_image(prev_image, TUNABLES), box, 2))
    assert not np.array_equal(shown, before)
    mt3 = rule_block((out / "look-rules.html").read_text(encoding="utf-8"), "MT3")
    noglow_figure = next(figure for figure in re.findall(r"<figure>.*?</figure>", mt3, flags=re.S)
                         if "lesson noglow" in figure)
    assert "GPU glow off" in noglow_figure and "lamps not glowing" in noglow_figure and "25 Nov" not in noglow_figure
    # the verdict pages keep the previous run's render as GPU before, and have no glow-off column
    colour = (out / "1-colour.html").read_text(encoding="utf-8")
    assert "25 Nov (renderer 0.5.0)" in figure_of(colour, "CW7", "c1", "GPU before")
    assert "GPU glow off" not in colour
    np.testing.assert_array_equal(np.asarray(Image.open(out / "img" / "c1-wall-before-a.png")),
                                  look_pages.crop(look_pages.new_image(prev_image, TUNABLES), box))
    # the 'with a previous run' index no longer says a lamp case's GPU before is its glow-off render
    index = (out / "index.html").read_text(encoding="utf-8")
    assert "which has no image there" not in index
    assert "a case the previous run lacks shows its own render with the lamps not glowing" in index
    assert "a lamp case the previous run holds shows the previous run's render" in index


def test_UC_41_the_noglow_lesson_of_a_case_with_no_glow_off_render_says_so(tmp_path):
    run = fixture_run(tmp_path)  # no gpu-noglow folder
    out = run / "look"
    look_pages.build_pages(run, look_pages.parse_rules(RULEBOOK), noglow_crops("noglow"), TUNABLES, out, 3,
                           windows=windows_of)
    mt3 = rule_block((out / "look-rules.html").read_text(encoding="utf-8"), "MT3")
    assert "not available: no glow-off render of this case" in mt3
    assert not (out / "img" / "teach-c1-wall-MT3-noglow.png").exists()


def test_UC_41_the_noglow_lesson_of_another_size_than_the_case_is_not_shown(tmp_path):
    run = fixture_run(tmp_path)
    stored_image(run / "c1" / compare.NO_GLOW, seed=33, shape=(24, 32))
    out = run / "look"
    look_pages.build_pages(run, look_pages.parse_rules(RULEBOOK), noglow_crops("noglow"), TUNABLES, out, 3,
                           windows=windows_of)
    mt3 = rule_block((out / "look-rules.html").read_text(encoding="utf-8"), "MT3")
    assert html.escape("not available: the glow-off render is another size") in mt3


def test_AC_41_2_the_command_line_takes_a_previous_run(tmp_path, monkeypatch):
    previous, _ = previous_run(tmp_path)
    run = fixture_run(tmp_path)
    (tmp_path / "rules.md").write_text(RULEBOOK, encoding="utf-8")
    (tmp_path / "crops.json").write_text(json.dumps(FIXTURE_CROPS), encoding="utf-8")
    monkeypatch.setattr(compare, "windows_path", windows_of)
    assert look_pages.main([str(run), "--rules", str(tmp_path / "rules.md"), "--crops", str(tmp_path / "crops.json"),
                            "--previous", str(previous)]) == 0
    assert (run / "look" / "img" / "c1-wall-before-a.png").is_file()


# ---- UC-41: GPU before names the previous run as it is, not as the 23 Nov run of Plan 4 ----

def before_caption(tmp_path, name, renderer):
    """The caption under c1's GPU before on the colour page, and the index page, for a previous run folder `name`."""
    previous, _ = previous_run(tmp_path, name)
    _, out, _ = build(tmp_path, previous=previous, renderer=renderer)
    figure = figure_of((out / "1-colour.html").read_text(encoding="utf-8"), "CW7", "c1", "GPU before")
    return figure, (out / "index.html").read_text(encoding="utf-8")


def test_UC_41_the_before_caption_names_the_previous_run_by_its_own_date_and_renderer(tmp_path):
    figure, index = before_caption(tmp_path, "20261125-024031", "0.5.0")
    assert html.escape("25 Nov (renderer 0.5.0), today's curve") in figure
    assert "23 Nov" not in figure and "0.4.0" not in figure
    assert "the render of the previous run, 25 Nov (renderer 0.5.0)" in index
    assert "23 Nov" not in index and "0.4.0" not in index


def test_UC_41_the_before_caption_of_plan_4s_own_previous_run_still_reads_23_nov(tmp_path):
    figure, _ = before_caption(tmp_path, "20261123-005036", "0.4.0")
    assert html.escape("23 Nov (renderer 0.4.0), today's curve") in figure


def test_UC_41_a_folder_name_that_is_no_date_is_the_caption_as_it_is(tmp_path):
    figure, index = before_caption(tmp_path, "plan5-trial", "0.5.0")
    assert html.escape("plan5-trial (renderer 0.5.0), today's curve") in figure
    assert "the render of the previous run, plan5-trial (renderer 0.5.0)" in index
    # a calibration run's folder has a suffix after its time: not a date either, so its own name
    assert look_pages.previous_label(Path("/runs/20261126-004750-calibration")) == "20261126-004750-calibration"
    assert look_pages.previous_label(Path("/runs/20261340-024031")) == "20261340-024031"  # no 40th of November


def test_UC_41_a_renderer_version_that_is_not_known_is_left_out_of_the_caption(tmp_path):
    figure, index = before_caption(tmp_path, "20261125-024031", None)
    assert html.escape("25 Nov, today's curve") in figure and "renderer" not in figure
    assert "the render of the previous run, 25 Nov," in index
    assert look_pages.previous_label(Path("/runs/20261125-024031"), "") == "25 Nov"  # an empty version is none


def test_UC_41_a_previous_run_given_as_the_current_folder_is_named_by_that_folder(tmp_path, monkeypatch):
    """`--previous .` from inside the run folder: the caption names the folder, not an empty name."""
    folder = tmp_path / "20261125-024031"
    folder.mkdir()
    monkeypatch.chdir(folder)
    assert look_pages.previous_label(Path("."), "0.5.0") == "25 Nov (renderer 0.5.0)"
    assert look_pages.previous_label(Path(".")) == "25 Nov"


def test_UC_41_the_day_has_no_leading_zero_and_the_month_is_english_whatever_the_locale():
    assert look_pages.previous_label(Path("20261205-010203"), "0.6.0") == "5 Dec (renderer 0.6.0)"
    assert look_pages.previous_label(Path("20260301-235959")) == "1 Mar"


def test_UC_41_the_command_line_takes_the_previous_runs_renderer(tmp_path, monkeypatch):
    previous, _ = previous_run(tmp_path)
    run = fixture_run(tmp_path)
    (tmp_path / "rules.md").write_text(RULEBOOK, encoding="utf-8")
    (tmp_path / "crops.json").write_text(json.dumps(FIXTURE_CROPS), encoding="utf-8")
    monkeypatch.setattr(compare, "windows_path", windows_of)
    args = [str(run), "--rules", str(tmp_path / "rules.md"), "--crops", str(tmp_path / "crops.json"),
            "--previous", str(previous)]
    assert look_pages.main(args + ["--previous-renderer", "0.5.0"]) == 0
    assert "25 Nov (renderer 0.5.0), today" in (run / "look" / "1-colour.html").read_text(encoding="utf-8")
    assert look_pages.main(args) == 0
    colour = (run / "look" / "1-colour.html").read_text(encoding="utf-8")
    assert "25 Nov, today" in colour and "renderer 0.5.0" not in colour


# ---- Plan 4 Task 13: the lamp cases' whole frames ----

LAMP_NIGHT_RULES = {"MT10", "CW1", "CW2", "CW4", "EX5", "TM3", "LT1", "MT7", "IQ2",
                    "LT6", "LT7"}  # Plan 8's verdict round: LT6 and LT7 asked again on whole frames
LAMP_DAY_RULES = {"MT10", "CW1", "CW6", "EX3", "TM3"}
PLAN_7_LAMP_CASE = "example7-pendant-day"  # Plan 7's: a lamp case with no rule, only a verdict
# Suhayb, 25 Nov 2026: modern-flat-lamps-night is left out of Plan 4 (its SunFlow reference cannot finish in 10 h), so
# it has no crop and the comparison run has no folder for it.
LAMP_CASES_LEFT_OUT = {"modern-flat-lamps-night"}


def test_AC_41_2_each_lamp_case_has_a_whole_frame_crop_for_its_rules():
    """Detail crops come after the real renders (Task 16); until then each lamp case is judged on its whole frame, at
    1x, which MT10 and the white-balance rules need. A case left out of the plan has no crop at all."""
    crops = json.loads(CROPS.read_text(encoding="utf-8"))["crops"]
    width, height = compare.LOOK_IMAGE_SIZE
    assert set(compare.LAMP_CASES) == {"example7-lamps-night", "example7-lamps-day", "modern-flat-lamps-night",
                                       "alps-hotel-lamps-night", PLAN_7_LAMP_CASE}
    assert not [crop["id"] for crop in crops if crop["case"] in LAMP_CASES_LEFT_OUT]
    for case in (case for case in compare.LAMP_CASES if case not in LAMP_CASES_LEFT_OUT):
        frames = [crop for crop in crops if crop["case"] == case and crop["box"] == [0, 0, width, height]]
        assert len(frames) == 1, case
        assert frames[0]["scale"] == 1 and not frames[0]["curveRound"] and frames[0]["teach"] == []
        if case == PLAN_7_LAMP_CASE:  # judged on its verdict page (7-lenses.html), not on a rule's
            assert frames[0]["rules"] == [] and frames[0]["verdict"] == "pendant"
            continue
        assert set(frames[0]["rules"]) == (LAMP_DAY_RULES if case.endswith("-day") else LAMP_NIGHT_RULES), case


def test_AC_41_2_example7_at_night_has_whole_frames_for_iq2_so_its_verdict_shows_the_23_nov_image():
    """Pre-flight F26: IQ2 had no crops; example7-night has 128 speckles on 23 Nov and is in the previous run."""
    crops = json.loads(CROPS.read_text(encoding="utf-8"))["crops"]
    frames = [crop for crop in crops if crop["case"] == "example7-night" and "IQ2" in crop["rules"]
              and crop["box"] == [0, 0, *compare.LOOK_IMAGE_SIZE]]  # (Task 16 added detail crops beside the frames)
    assert frames and all(crop["scale"] == 1 for crop in frames)


def test_AC_41_2_every_rule_a_crop_names_is_in_the_rulebook():
    rulebook = {rule.id for rule in look_pages.parse_rules((compare.REPO / "docs" / "look-rules.md")
                                                           .read_text(encoding="utf-8"))}
    crops = json.loads(CROPS.read_text(encoding="utf-8"))["crops"]
    for crop in crops:
        assert set(crop["rules"]) <= rulebook, (crop["id"], set(crop["rules"]) - rulebook)
        for lesson in crop["teach"]:
            assert lesson["rule"] in rulebook and lesson["column"] in ("new", "before", "noglow", "today", "sunflow", "yafaray")


# ---- Plan 4 Task 16: the detail crops and the verdict round's rules ----

VERDICT_ROUND_RULES = ("CW1", "CW2", "CW4", "CW5", "CW6", "EX3", "EX5", "TM3", "MT10", "MT6", "MT7", "LT1", "LT6",
                       "IQ2")
WHOLE_FRAME_RULES = ("CW1", "CW2", "CW4", "CW5", "CW6", "EX3", "EX5", "MT10")  # judged on the whole frame
WHOLE_FRAME_ONLY_RULES = ("CW2", "EX3")  # judged on nothing smaller: no detail crop of them is meant
BULB_CROP_CASES = {"calib-lamp-bare", "calib-lamp-shade"}  # the bulbs glow only in the calibration homes' views


def test_AC_41_2_every_rule_of_the_verdict_round_has_detail_crops_and_the_whole_frame_rules_have_whole_frames():
    crops = json.loads(CROPS.read_text(encoding="utf-8"))["crops"]
    full = [crop["box"] == [0, 0, *compare.LOOK_IMAGE_SIZE] for crop in crops]
    for rule in VERDICT_ROUND_RULES:
        mine = [(crop, whole) for crop, whole in zip(crops, full) if rule in crop["rules"]]
        assert rule in WHOLE_FRAME_ONLY_RULES or any(not whole for _, whole in mine), f"{rule} has no detail crop"
        if rule in WHOLE_FRAME_RULES:
            assert any(whole for _, whole in mine), f"{rule} has no whole frame"


def test_AC_41_2_lamp_detail_crops_cover_two_glowing_bulbs_and_two_glowing_covers_and_both_lamp_times():
    crops = json.loads(CROPS.read_text(encoding="utf-8"))["crops"]
    mt10 = [crop for crop in crops if "MT10" in crop["rules"] and crop["box"] != [0, 0, *compare.LOOK_IMAGE_SIZE]]
    assert {crop["case"] for crop in mt10} >= BULB_CROP_CASES | {"example7-lamps-night", "example7-lamps-day"}
    assert sum(crop["case"] == "example7-lamps-night" for crop in mt10) >= 2  # glowing covers
    assert {crop["case"] for crop in crops if "TM3" in crop["rules"]} >= BULB_CROP_CASES  # a bulb's core clipping
    assert {crop["case"] for crop in crops if "CW1" in crop["rules"] and crop["box"] == [380, 10, 560, 150]} \
        == {"example7", "example7-low-sun", "example7-dusk"}  # the bounce-lit wall box, day, low sun and dusk


def test_AC_41_1_mt10_teaches_a_pass_from_the_lamp_night_new_column_and_a_fail_from_its_glow_off_column():
    """The fail is a lamp drawn dark: the `noglow` column, which is always the glow-off render. `before` is not it,
    because the previous run (Plan 4's, with the glow) holds the lamp cases (the final review's finding 1)."""
    crops = json.loads(CROPS.read_text(encoding="utf-8"))["crops"]
    lessons = [(crop["case"], lesson["column"], lesson["verdict"]) for crop in crops for lesson in crop["teach"]
               if lesson["rule"] == "MT10"]
    assert ("example7-lamps-night", "new", "pass") in lessons and ("example7-lamps-night", "noglow", "fail") in lessons
    assert all(column != "before" for _, column, verdict in lessons if verdict == "fail")


def test_AC_41_2_iq2_has_crops_on_a_day_case_and_on_example7_night_that_both_have_a_23_nov_image():
    """Pre-flight F26: its question is 'compared with GPU before', so GPU before must be the 23 Nov image, not only a
    lamp case's glow-off render: the day case and the night case are in the 23 Nov run."""
    crops = json.loads(CROPS.read_text(encoding="utf-8"))["crops"]
    iq2 = {crop["case"] for crop in crops if "IQ2" in crop["rules"]}
    assert {"example7-night", "modern-flat"} <= iq2
    whole = [0, 0, *compare.LOOK_IMAGE_SIZE]
    detail = {crop["case"] for crop in crops if "IQ2" in crop["rules"] and crop["box"] != whole}
    assert detail >= {"example7-night", "modern-flat"}


# ---- Plan 5 Task 4: full-size noise crops (UC-41, UC-20) ----

def test_AC_41_2_the_noise_crops_are_shown_at_3x_for_the_noise_rules_and_iq3_is_on_the_sofas():
    """Suhayb sees white dots when he zooms on walls, sofas and window frames: IQ1 to IQ3 have four crops at 3x (a dot
    is judged at full size, where a 2x crop is still small), two on Example7 and two on Modern Flat by day, and the two
    sofa crops that carried IQ1 and IQ2 carry IQ3 too."""
    crops = {crop["id"]: crop for crop in json.loads(CROPS.read_text(encoding="utf-8"))["crops"]}
    wanted = {"e7n-wall-dots": ("example7-night", [380, 10, 560, 150]), "e7-window-frame": ("example7", [100, 0, 260, 120]),
              "mf-wall-dots": ("modern-flat", None), "mf-sofa-weave": ("modern-flat", None)}
    for crop_id, (case, box) in wanted.items():
        crop = crops[crop_id]
        assert crop["case"] == case and crop["rules"] == ["IQ1", "IQ2", "IQ3"] and crop["scale"] == 3, crop_id
        assert crop["teach"] == [] and crop["curveRound"] is False, crop_id
        assert box is None or crop["box"] == box, crop_id
    assert crops["mf-sofa-weave"]["box"][1] >= 650 and crops["mf-sofa-weave"]["box"][2] <= 760  # in the foreground sofa
    assert "IQ3" in crops["e7n-sofa"]["rules"] and "IQ3" in crops["e7-sofa"]["rules"]


# ---- Plan 6 Task 8: the twilight case's crops (UC-41, AC-41-2) ----

def test_AC_41_2_the_twilight_case_has_the_dusk_lampwall_box_and_a_whole_frame():
    """`tw-lampwall` is `dk-lampwall`'s box on `example7-twilight`; EX5 (a twilight interior) is judged on one whole
    frame of that case at 1x, and the dusk case's whole frame holds EX5 too (verdict pages need whole frames)."""
    crops = {crop["id"]: crop for crop in json.loads(CROPS.read_text(encoding="utf-8"))["crops"]}
    assert crops["tw-lampwall"]["case"] == "example7-twilight"
    assert crops["tw-lampwall"]["box"] == crops["dk-lampwall"]["box"] == [760, 100, 1020, 400]
    assert set(crops["tw-lampwall"]["rules"]) == {"CW1", "CW4", "EX5", "LT6"}
    assert crops["tw-lampwall"]["curveRound"] is False and crops["tw-lampwall"]["teach"] == []
    whole = [0, 0, *compare.LOOK_IMAGE_SIZE]
    frames = [crop for crop in crops.values() if crop["case"] == "example7-twilight" and crop["box"] == whole]
    assert [crop["id"] for crop in frames] == ["tw-full"]
    assert frames[0]["scale"] == 1 and "EX5" in frames[0]["rules"] and not frames[0]["curveRound"]
    assert set(frames[0]["rules"]) == {"CW1", "CW2", "CW4", "CW5", "CW6", "EX5"} and frames[0]["teach"] == []
    assert "EX5" in crops["dk-full"]["rules"] and crops["dk-full"]["case"] == "example7-dusk"
    source = json.loads(CROPS.read_text(encoding="utf-8"))["source"]
    assert "tw-lampwall" in source and "tw-full" in source  # the source text names the twilight crops


# ---- Plan 4 Task 16 fix round 1: case folders from other runs (--also), and the crops a build skips ----

import shutil  # noqa: E402

LAMP_CROP = {"id": "c3-lamp", "case": "c3", "box": [4, 4, 30, 20], "title": "Case 3: lamp", "rules": ["CW7"],
             "curveRound": False, "teach": []}
FAR_CROP = {**LAMP_CROP, "id": "c4-lamp", "case": "c4", "title": "Case 4: lamp"}


def other_run(tmp_path, name, case, run):
    """A second run folder (as the calibration run is, beside the comparison run) holding one case the first lacks: a
    copy of c2's folder named `case`."""
    other = tmp_path / name
    shutil.copytree(run / "c2", other / case)
    return other


def test_AC_41_2_also_takes_a_case_folder_from_a_second_run(tmp_path):
    run = fixture_run(tmp_path)
    other = other_run(tmp_path, "other", "c3", run)
    crops = {"crops": [*FIXTURE_CROPS["crops"], LAMP_CROP]}
    out = run / "look"
    result = look_pages.build_pages(run, look_pages.parse_rules(RULEBOOK), crops, TUNABLES, out, 3,
                                    windows=windows_of, also=[other])
    assert result["skipped"] == []
    colour = (out / "1-colour.html").read_text(encoding="utf-8")
    assert "GPU new" in figure_of(colour, "CW7", "c3", "GPU new")
    assert (out / "img" / "c3-lamp-new-a.png").is_file()
    assert "c3" in (out / "index.html").read_text(encoding="utf-8")


def test_AC_41_2_a_crop_whose_case_is_in_no_run_is_reported_by_name_and_the_other_pages_are_built(tmp_path):
    run = fixture_run(tmp_path)
    crops = {"crops": [*FIXTURE_CROPS["crops"], LAMP_CROP]}
    out = run / "look"
    result = look_pages.build_pages(run, look_pages.parse_rules(RULEBOOK), crops, TUNABLES, out, 3,
                                    windows=windows_of)
    assert len(result["skipped"]) == 1
    assert "c3-lamp" in result["skipped"][0] and "c3" in result["skipped"][0]  # the crop and the case
    assert not (out / "img" / "c3-lamp-new-a.png").exists()
    assert (out / "img" / "c1-wall-new-a.png").is_file()  # the rest is built


def test_AC_41_2_the_command_line_takes_each_also_and_exits_1_naming_a_skipped_crop(tmp_path, monkeypatch, capsys):
    run = fixture_run(tmp_path)
    first, second = other_run(tmp_path, "first", "c3", run), other_run(tmp_path, "second", "c4", run)
    (tmp_path / "rules.md").write_text(RULEBOOK, encoding="utf-8")
    (tmp_path / "crops.json").write_text(json.dumps({"crops": [*FIXTURE_CROPS["crops"], LAMP_CROP, FAR_CROP]}),
                                         encoding="utf-8")
    monkeypatch.setattr(compare, "windows_path", windows_of)
    command = [str(run), "--rules", str(tmp_path / "rules.md"), "--crops", str(tmp_path / "crops.json")]
    assert look_pages.main([*command, "--also", str(first), "--also", str(second)]) == 0  # repeatable
    assert all((run / "look" / "img" / f"{crop}-new-a.png").is_file() for crop in ("c3-lamp", "c4-lamp"))
    capsys.readouterr()
    assert look_pages.main([*command, "--also", str(first)]) == 1  # c4 is in no run
    message = capsys.readouterr().err
    assert "c4-lamp" in message and "c4" in message and "c3-lamp" not in message
    assert (run / "look" / "index.html").is_file()  # the pages are still written


# ---- Plan 7 Task 11: the verdict page (UC-41, AC-41-2) ----

PLAN_7_IDS = ("pendant", "dof", "panorama", "ceiling")  # Plan 8 adds the ceiling light's A/B
PLAN_7_CROPS = {"p7-pendant": "pendant", "p7-pendant-full": "pendant", "p7-dof-near": "dof", "p7-dof-far": "dof",
                "p7-dof-full": "dof", "p7-pano-horizon": "panorama", "p7-pano-windows": "panorama",
                "p7-pano-full": "panorama", "p7-pano-seam": "panorama",  # Plan 8: the seam crop (BL-096)
                **{f"ceil-{case}": "ceiling" for case in ("modern-flat", "modern-flat-ceiling-off", "modern-flat-night",
                                                         "modern-flat-night-ceiling-off")}}  # Plan 8: AC-19-1's A/B
CEILING_CASES = ("modern-flat", "modern-flat-ceiling-off", "modern-flat-night", "modern-flat-night-ceiling-off")
PLAN_7_CASES = {"pendant": ("example7-pendant-day",), "dof": ("example7-dof",), "panorama": ("example7-panorama",),
                "ceiling": CEILING_CASES}
PLAN_7_FRAMES = {"p7-pendant-full": [0, 0, 1024, 768], "p7-dof-full": [0, 0, 1024, 768],
                 "p7-pano-full": [0, 0, 1024, 512],  # a Spherical image is twice as wide as high
                 **{f"ceil-{case}": [0, 0, 1024, 768] for case in CEILING_CASES}}


def test_AC_41_2_every_plan_7_crop_names_a_verdict_and_a_case():
    source = json.loads(CROPS.read_text(encoding="utf-8"))
    crops = {crop["id"]: crop for crop in source["crops"] if "verdict" in crop}
    assert set(crops) == set(PLAN_7_CROPS)  # Plan 7's eight crops and Plan 8's five
    verdicts = {verdict["id"]: verdict for verdict in source["verdicts"]}
    assert tuple(verdicts) == PLAN_7_IDS  # in the order Task 14 asks them
    for verdict in verdicts.values():
        assert all(isinstance(verdict[key], str) and verdict[key].strip() for key in ("title", "see", "notSee"))
    for crop_id, crop in crops.items():
        assert crop["verdict"] == PLAN_7_CROPS[crop_id] and crop["case"] in PLAN_7_CASES[crop["verdict"]], crop_id
        assert crop["rules"] == [] and crop["curveRound"] is False and crop["teach"] == [], crop_id
        assert crop["title"].strip(), crop_id
    for crop_id, box in PLAN_7_FRAMES.items():
        assert crops[crop_id]["box"] == box and crops[crop_id]["scale"] == 1, crop_id  # the whole frame, at scale 1
    width, height = 1024, 512  # the panorama's image; the others are 1024 x 768
    for crop_id, crop in crops.items():
        x0, y0, x1, y1 = crop["box"]
        size = (width, height) if crop["case"] == "example7-panorama" else compare.LOOK_IMAGE_SIZE
        wraps = crop["case"] == "example7-panorama" and -size[0] < x0 < 0  # the seam crop wraps (BL-096)
        assert (wraps or 0 <= x0 < x1) and x1 <= size[0] and 0 <= y0 < y1 <= size[1], crop_id
    assert crops["p7-pano-seam"]["box"][0] < 0  # it shows the right edge, then the left
    pendant = crops["p7-pendant"]["box"]  # the spike's pendant pixels (358, 354) to (627, 443), 20 px more on each side
    assert pendant == [338, 334, 648, 464]
    assert "p7-" in source["source"]  # the source text names Plan 7's crops
    assert "verdict" not in {key for crop in source["crops"] if crop["id"] not in PLAN_7_CROPS for key in crop}


PLAN_7_FIXTURE_VERDICTS = [
    {"id": "pendant", "title": "Pendant (BL-001)", "see": "the garden behind the teal shade", "notSee": "a flat pale patch"},
    {"id": "dof", "title": "Depth of field (AC-16-1)", "see": "blur nearer and farther", "notSee": "a halo at the window"},
    {"id": "panorama", "title": "Panorama (AC-16-2)", "see": "a level horizon", "notSee": "a visible seam"}]


def plan_7_fixture_crops():
    """Plan 7's crops on the fixture's cases: the pendant on c1 (which gets a glow-off render), the lenses on c2."""
    def crop(crop_id, case, box, verdict, **extra):
        return {"id": crop_id, "case": case, "box": box, "title": f"{crop_id} title", "rules": [], "curveRound": False,
                "teach": [], "verdict": verdict, **extra}
    full = [0, 0, 64, 48]
    return {"verdicts": PLAN_7_FIXTURE_VERDICTS, "crops": [
        crop("p7-pendant", "c1", [4, 4, 40, 30], "pendant"), crop("p7-pendant-full", "c1", full, "pendant", scale=1),
        crop("p7-dof-near", "c2", [0, 24, 30, 48], "dof"), crop("p7-dof-far", "c2", [30, 0, 64, 20], "dof"),
        crop("p7-dof-full", "c2", full, "dof", scale=1), crop("p7-pano-horizon", "c2", [0, 10, 30, 38], "panorama"),
        crop("p7-pano-windows", "c2", [20, 4, 50, 30], "panorama"), crop("p7-pano-full", "c2", full, "panorama", scale=1),
        *FIXTURE_CROPS["crops"]]}


def verdict_block(html_text, verdict_id):
    start = html_text.index(f'id="{verdict_id}"')
    end = html_text.find("<section", start)
    return html_text[start:end if end > 0 else len(html_text)]


def test_AC_41_2_the_plan_7_page_shows_each_verdict_with_a_whole_frame(tmp_path):
    run = fixture_run(tmp_path)
    stored_image(run / "c1" / compare.NO_GLOW, seed=33)  # the pendant case's own glow-off render
    previous, _ = previous_run(tmp_path)
    out = run / "look"
    crops = plan_7_fixture_crops()
    result = look_pages.build_pages(run, look_pages.parse_rules(RULEBOOK), crops, TUNABLES, out, 3, windows=windows_of,
                                    previous=previous)
    assert result["skipped"] == []
    page = (out / "7-lenses.html").read_text(encoding="utf-8")
    assert "Verdicts: lenses, the pendant, the ceiling light" in page and windows_of(out / "7-lenses.html") in page
    assert windows_of(out / "7-lenses.html") in result["pages"]

    columns = {"pendant": ["GPU new", "GPU before", "GPU glow off", "SunFlow", "YafaRay"],
               "dof": ["GPU new", "GPU before", "SunFlow", "YafaRay"],
               "panorama": ["GPU new", "GPU before", "SunFlow", "YafaRay"]}
    for verdict in PLAN_7_FIXTURE_VERDICTS:
        block = verdict_block(page, verdict["id"])
        assert verdict["title"] in block and verdict["see"] in block and verdict["notSee"] in block
        mine = [crop for crop in crops["crops"] if crop.get("verdict") == verdict["id"]]
        assert block.count("<h3>") == len(mine) >= 2
        for crop in mine:  # a row per crop, its columns in order, the glow-off one for the pendant only
            row = block[block.index(f'<h3>{crop["id"]} title'):]
            row = row[:row.find("<h3>", 1) if "<h3>" in row[1:] else len(row)]
            shown = captions(row)
            assert len(shown) == len(columns[verdict["id"]]), (crop["id"], shown)
            positions = [next(i for i, caption in enumerate(shown) if label in caption) for label in columns[verdict["id"]]]
            assert positions == sorted(positions), crop["id"]
        whole = [crop for crop in mine if crop["id"].endswith("-full")]
        assert len(whole) == 1  # the whole frame, at scale 1: the image is the case's own size
        assert Image.open(out / "img" / f"{whole[0]['id']}-new-a.png").size == (64, 48)
        detail = next(crop for crop in mine if not crop["id"].endswith("-full"))
        x0, y0, x1, y1 = detail["box"]
        assert Image.open(out / "img" / f"{detail['id']}-new-a.png").size == (2 * (x1 - x0), 2 * (y1 - y0))
    assert "GPU glow off" not in verdict_block(page, "dof") + verdict_block(page, "panorama")
    # the pendant's glow-off column is the case's own glow-off render, toned as GPU new is
    glow_off = LinearImage.load(run / "c1" / compare.NO_GLOW / "final.npz")
    np.testing.assert_array_equal(np.asarray(Image.open(out / "img" / "p7-pendant-full-noglow-a.png")),
                                  look_pages.new_image(glow_off, TUNABLES))
    # the page is offline like the others, and the index links it, with the rule pages' links before it
    for link in re.findall(r'(?:src|href)="([^"]+)"', page):
        assert link.startswith("#") or (out / link.split("#")[0]).is_file(), link
    index = (out / "index.html").read_text(encoding="utf-8")
    assert '<a href="7-lenses.html">7-lenses.html</a>' in index
    assert index.index("6-quality.html") < index.index("7-lenses.html")
    # the rule pages do not show a verdict crop, whose rules are none
    assert "p7-" not in (out / "1-colour.html").read_text(encoding="utf-8")


def test_AC_41_2_a_run_with_no_verdicts_has_no_plan_7_page_and_a_verdict_crop_with_no_case_says_so(tmp_path):
    _, out, _ = build(tmp_path)  # the fixture's crops have no `verdicts`
    assert not (out / "7-lenses.html").exists()
    assert "7-lenses" not in (out / "index.html").read_text(encoding="utf-8")
    run = fixture_run(tmp_path / "second")
    crops = plan_7_fixture_crops()
    crops["crops"] = [{**crop, "case": "gone"} if crop.get("verdict") == "dof" else crop for crop in crops["crops"]]
    result = look_pages.build_pages(run, look_pages.parse_rules(RULEBOOK), crops, TUNABLES, run / "look", 3,
                                    windows=windows_of)
    assert len(result["skipped"]) == 3 and all("gone" in message for message in result["skipped"])
    page = (run / "look" / "7-lenses.html").read_text(encoding="utf-8")
    assert "no crop yet" in verdict_block(page, "dof") and "no crop yet" not in verdict_block(page, "pendant")
    bad = {**plan_7_fixture_crops(), "verdicts": PLAN_7_FIXTURE_VERDICTS[:2]}  # a crop whose verdict is not described
    third = fixture_run(tmp_path / "third")
    with pytest.raises(ValueError, match="panorama"):
        look_pages.build_pages(third, look_pages.parse_rules(RULEBOOK), bad, TUNABLES, third / "look", 3,
                               windows=windows_of)


def test_AC_41_2_a_case_with_no_sunflow_reference_shows_that_in_its_column(tmp_path):
    """BL-006: a case rendered without a SunFlow reference is not skipped; its SunFlow column says why there is none and
    its GPU columns show the image (the fixed exposure, matched to SunFlow, falls back to the automatic one)."""
    run = fixture_run(tmp_path)
    (run / "c2" / "sunflow.png").unlink()
    out = run / "look"
    result = look_pages.build_pages(run, look_pages.parse_rules(RULEBOOK), FIXTURE_CROPS, TUNABLES, out, 3,
                                    windows=windows_of)
    assert result["skipped"] == []
    page = (out / "1-colour.html").read_text(encoding="utf-8")
    assert "not available: no SunFlow reference" in page
    assert (out / "img" / "c2-floor-new-a.png").is_file()
    np.testing.assert_array_equal(np.asarray(Image.open(out / "img" / "c2-floor-new-f.png")),
                                  np.asarray(Image.open(out / "img" / "c2-floor-new-a.png")))


# ---- Plan 8 Task 8: wrapping crops, whole frames for crop-less rules, rules not in the pack (BL-007, BL-096) ----

def test_BL_096_a_crop_box_left_of_zero_wraps_round_the_panorama():
    image = np.zeros((8, 16, 3), dtype=np.uint8)
    image[:, :, 0] = np.arange(16, dtype=np.uint8)  # each column its own value
    seam = look_pages.crop(image, [-4, 0, 4, 8], scale=1)
    assert seam.shape == (8, 8, 3)
    assert list(seam[0, :, 0]) == [12, 13, 14, 15, 0, 1, 2, 3]
    assert list(look_pages.crop(image, [2, 0, 5, 8], scale=1)[0, :, 0]) == [2, 3, 4]  # an ordinary box is as before


def test_AC_41_2_a_rule_with_no_crop_shows_its_whole_frames(tmp_path):
    crops = {**FIXTURE_CROPS, "wholeFrames": [{"rule": "MT8", "cases": ["c1"], "look": "the mirror on the left wall"}]}
    _, out, _ = build(tmp_path, crops=crops)
    mt8 = rule_block((out / "4-materials.html").read_text(encoding="utf-8"), "MT8")
    assert "Whole frames: the mirror on the left wall" in mt8 and "no crop yet" not in mt8
    labels = " ".join(captions(mt8))
    for label in ("GPU new", "GPU before", "SunFlow", "YafaRay"):
        assert label in labels, label
    first = re.search(r'<img src="([^"]+)"', mt8).group(1)
    with Image.open(out / first) as image:
        assert image.size == (64, 48)  # the whole frame, at 1x


def test_AC_41_2_a_rule_not_in_the_pack_says_so_with_its_23_nov_pass(tmp_path):
    crops = {**FIXTURE_CROPS, "notInPack": [{"rule": "MT8", "passed": "2026-11-23", "why": "no case shows a mirror"}]}
    _, out, _ = build(tmp_path, crops=crops)
    mt8 = rule_block((out / "4-materials.html").read_text(encoding="utf-8"), "MT8")
    assert "Not in the pack: no case shows a mirror. Passed on 23 Nov 2026; not asked." in mt8
    assert "no crop yet" not in mt8 and "<figure>" not in mt8


def test_AC_41_2_every_eye_rule_is_shown_or_marked_not_in_the_pack():
    rules = look_pages.parse_rules((Path(look_pages.__file__).parents[2] / "docs" / "look-rules.md")
                                   .read_text(encoding="utf-8"))
    crops = json.loads(CROPS.read_text(encoding="utf-8"))
    shown = {rule for crop in crops["crops"] for rule in crop["rules"]}
    shown |= {entry["rule"] for entry in crops.get("wholeFrames", [])}
    shown |= {entry["rule"] for entry in crops.get("notInPack", [])}
    missing = [rule.id for rule in rules if rule.eye and rule.id not in shown]
    assert missing == []
