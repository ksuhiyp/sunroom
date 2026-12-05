# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The eye-verdict question bank's format and validation (AC-41-2; Phase 2 Plan 9 spec §4.1, §2 anti-goals)."""
import copy
import json
from pathlib import Path

import pytest

import eye_questions
import look_pages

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
### MT9 Numbers only
- **You should see:** a number inside its bar.
- **You should not see:** a number outside its bar.
- **Why:** a measure.
- **Owner:** MATERIAL
- **Check:** AUTO `bar`
- **Source:** [PBR]
"""
RULES = look_pages.parse_rules(RULEBOOK)
CRITERIA = {"criteria": [{"id": "AC-05-2", "question": None}]}
CRITERIA_ASKED = {"criteria": [*CRITERIA["criteria"], {"id": "AC-19-1", "question": "Look at the ceiling light."}]}
CROPS = {"crops": [{"id": "e7-bricks", "teach": [{"rule": "CW7", "column": "new", "verdict": "pass"},
                                                  {"rule": "CW7", "column": "today", "verdict": "fail"}]},
                   {"id": "e7-half", "teach": [{"rule": "CW7", "column": "new", "verdict": "pass"}]}]}


def box(label="A", subject="wall-white", rect=(100, 100, 300, 300)):
    return {"label": label, "box": list(rect), "subject": subject, "seen": None}


def make_bank():
    """Four EYE rules, each asked once: CW7 (looks), CW5 (which), MT3 (pair), MT8 (looks); MT9 is not an EYE rule."""
    return {
        "run": "20261203-160240",
        "subjectCheck": {"shareMin": 0.5, "whiteAlbedoMin": 0.6, "whiteChromaMax": 0.1, "sunPatchFactor": 4.0},
        "notEye": [],
        "pictures": [
            {"id": "p1", "case": "example7", "title": "Example7 by day", "questions": [
                {"id": "p1-wall", "kind": "looks", "text": "The white wall in box A: does it look white?",
                 "boxes": [box()], "rules": ["CW7"]},
                {"id": "p1-sun", "kind": "which", "text": "What colour is the sun patch in box A?",
                 "boxes": [box(subject="sun-patch")], "rules": ["CW5"],
                 "choices": ["white", "warm", "cool"], "expected": "warm"},
                {"id": "p1-floor", "kind": "pair", "text": "Which floor looks more like polished wood?",
                 "boxes": [box(subject="floor")], "rules": ["MT3"], "against": "sunflow"}]},
            {"id": "p2", "case": "modern-flat", "title": "Modern Flat", "questions": [
                {"id": "p2-mirror", "kind": "looks", "text": "Is the mirror in box A sharp?",
                 "boxes": [box(subject="mirror")], "rules": ["MT8"]}]}]}


def questions(bank):
    return [q for picture in bank["pictures"] for q in picture["questions"]]


def question(bank, question_id):
    return next(q for q in questions(bank) if q["id"] == question_id)


def problems(bank, rules=RULES, criteria=CRITERIA, **kwargs):
    with pytest.raises(ValueError) as error:
        eye_questions.validate_bank(bank, rules, criteria, **kwargs)
    return str(error.value).splitlines()


def test_AC_41_2_a_valid_bank_loads(tmp_path):
    bank = make_bank()
    assert eye_questions.validate_bank(bank, RULES, CRITERIA) is None
    assert eye_questions.served(bank)["CW7"] == ["p1-wall"]
    assert eye_questions.served(bank)["MT3"] == ["p1-floor"]
    path = tmp_path / "bank.json"
    path.write_text(json.dumps(bank), encoding="utf-8")
    assert eye_questions.load_bank(path, rules=RULES, criteria=CRITERIA) == bank


def test_AC_41_2_load_bank_validates_what_it_reads(tmp_path):
    bank = make_bank()
    bank["pictures"][1]["questions"] = []
    path = tmp_path / "bank.json"
    path.write_text(json.dumps(bank), encoding="utf-8")
    with pytest.raises(ValueError, match="MT8"):
        eye_questions.load_bank(path, rules=RULES, criteria=CRITERIA)


def test_AC_41_2_load_bank_reads_the_real_rulebook_and_criteria_by_default():
    rules, criteria = eye_questions.read_rules(), eye_questions.read_criteria()
    assert sum(1 for rule in rules if rule.eye) >= 40 and {"CW7", "MT3"} <= {rule.id for rule in rules}
    assert criteria["criteria"] and all("id" in criterion for criterion in criteria["criteria"])


def test_AC_41_2_a_rule_neither_asked_nor_not_eye_is_named():
    bank = make_bank()
    bank["pictures"][0]["questions"].remove(question(bank, "p1-floor"))
    lines = problems(bank)
    assert len(lines) == 1 and "MT3" in lines[0]


def test_AC_41_2_a_not_eye_rule_needs_no_question():
    bank = make_bank()
    bank["pictures"][0]["questions"].remove(question(bank, "p1-floor"))
    bank["notEye"] = [{"rule": "MT3", "why": "a shine is measured, not looked at", "agreed": None}]
    eye_questions.validate_bank(bank, RULES, CRITERIA)


def test_AC_41_2_not_eye_entries_name_a_known_rule_and_a_reason():
    bank = make_bank()
    bank["notEye"] = [{"rule": "ZZ9", "why": "x", "agreed": None}, {"rule": "MT3", "why": "", "agreed": None}]
    lines = problems(bank)
    assert len(lines) == 2 and "ZZ9" in lines[0] and "MT3" in lines[1]


def test_AC_41_2_a_criterion_with_a_question_must_be_served():
    bank = make_bank()
    lines = problems(bank, criteria=CRITERIA_ASKED)
    assert len(lines) == 1 and "AC-19-1" in lines[0]
    question(bank, "p2-mirror")["rules"].append("AC-19-1")
    eye_questions.validate_bank(bank, RULES, CRITERIA_ASKED)
    assert eye_questions.served(bank)["AC-19-1"] == ["p2-mirror"]


def test_AC_41_2_a_question_names_only_known_rules_and_criteria():
    bank = make_bank()
    question(bank, "p1-wall")["rules"].append("ZZ9")
    lines = problems(bank)
    assert len(lines) == 1 and "p1/p1-wall" in lines[0] and "ZZ9" in lines[0]


@pytest.mark.parametrize("text, word", [("CW1: the wall", "CW1"), ("Is the Fresnel shine right?", "Fresnel"),
                                        ("Is the key light too bright?", "key"), ("Does the white point look off?", "white point"),
                                        ("Is the TONE CURVE soft?", "tone curve"), ("Is the roll-off smooth?", "roll-off"),
                                        ("Is the wall albedo right?", "albedo"), ("Has the eye adaptation settled?", "adaptation"),
                                        ("Is the luminance even?", "luminance"),
                                        # spelling variants and plurals (spaced, hyphenated, any case, with an s)
                                        ("Is the roll off smooth?", "roll-off"), ("Is the ROLL-OFF kind?", "roll-off"),
                                        ("Is the White-Point warm?", "white point"),
                                        ("Does the white  point look off?", "white point"),
                                        ("Is the tone-curve soft?", "tone curve"), ("Are the tone curves alike?", "tone curve"),
                                        ("Which keys are lit?", "key"), ("Is the key-light harsh?", "key"),
                                        # rule ids as written, in prose or in brackets
                                        ("Does TM5 hold?", "TM5"), ("Is the sofa fine (CW1)?", "CW1")])
def test_AC_41_2_question_text_has_no_rule_id_or_banned_word(text, word):
    bank = make_bank()
    question(bank, "p1-wall")["text"] = text
    lines = problems(bank)
    assert len(lines) == 1 and "p1-wall" in lines[0] and word.lower() in lines[0].lower()


def test_AC_41_2_a_rule_id_is_flagged_only_as_a_whole_word():
    bank = make_bank()
    question(bank, "p1-wall")["text"] = "Does the SH3D model look right on a HDR10 screen, in 4K or 8K?"
    eye_questions.validate_bank(bank, RULES, CRITERIA)
    question(bank, "p1-wall")["text"] = "On a HDR10 screen, does TM5 or CW1: hold?"
    lines = problems(bank)
    assert len(lines) == 2 and "TM5" in lines[0] and "CW1" in lines[1]


def test_AC_41_2_picture_and_beside_titles_are_held_to_plain_wording():
    bank = make_bank()
    bank["pictures"][0]["title"] = "The Fresnel room"
    lines = problems(bank)
    assert len(lines) == 1 and lines[0].startswith("p1: title") and "fresnel" in lines[0]
    bank["pictures"][0]["title"] = "Example7 by day"
    question(bank, "p1-wall")["beside"] = {"case": "example7-low-sun", "title": "TM5 at a low sun", "boxes": [box()]}
    lines = problems(bank)
    assert len(lines) == 1 and "p1/p1-wall" in lines[0] and "beside title" in lines[0] and "TM5" in lines[0]


def test_AC_41_2_plain_words_are_whole_words_and_choices_count():
    bank = make_bank()
    question(bank, "p1-wall")["text"] = "Is the keyboard on the desk in focus? The monkey too."
    eye_questions.validate_bank(bank, RULES, CRITERIA)
    question(bank, "p1-sun")["choices"] = ["white", "warm", "the key colour"]
    lines = problems(bank)
    assert len(lines) == 1 and "p1-sun" in lines[0] and "key" in lines[0]


KIND_FIELD_CASES = {
    "which-without-expected": (lambda b: question(b, "p1-sun").pop("expected"), "p1-sun", "expected"),
    "expected-not-in-choices": (lambda b: question(b, "p1-sun").update(expected="purple"), "p1-sun", "expected"),
    "which-without-choices": (lambda b: question(b, "p1-sun").pop("choices"), "p1-sun", "choices"),
    "pair-without-against": (lambda b: question(b, "p1-floor").pop("against"), "p1-floor", "against"),
    "pair-against-unknown": (lambda b: question(b, "p1-floor").update(against="yafaray"), "p1-floor", "against"),
    "looks-with-choices": (lambda b: question(b, "p1-wall").update(choices=["a", "b"]), "p1-wall", "choices"),
    "looks-with-expected": (lambda b: question(b, "p1-wall").update(expected="a"), "p1-wall", "expected"),
    "looks-with-against": (lambda b: question(b, "p1-wall").update(against="before"), "p1-wall", "against"),
    "which-with-against": (lambda b: question(b, "p1-sun").update(against="before"), "p1-sun", "against"),
    "unknown-kind": (lambda b: question(b, "p1-wall").update(kind="rank"), "p1-wall", "kind"),
    "duplicate-question-id": (lambda b: question(b, "p2-mirror").update(id="p1-wall"), "p1-wall", "duplicate"),
    "box-right-edge": (lambda b: question(b, "p1-wall")["boxes"][0].update(box=[900, 100, 1025, 300]), "p1-wall", "box"),
    "box-bottom-edge": (lambda b: question(b, "p1-wall")["boxes"][0].update(box=[100, 100, 300, 769]), "p1-wall", "box"),
    "box-left-of-wrap": (lambda b: question(b, "p1-wall")["boxes"][0].update(box=[-1025, 100, 300, 300]), "p1-wall", "box"),
    "box-empty": (lambda b: question(b, "p1-wall")["boxes"][0].update(box=[300, 100, 300, 300]), "p1-wall", "box"),
    "box-not-four-numbers": (lambda b: question(b, "p1-wall")["boxes"][0].update(box=[1, 2, 3]), "p1-wall", "box"),
    "no-boxes": (lambda b: question(b, "p1-wall").update(boxes=[]), "p1-wall", "boxes"),
    "no-rules": (lambda b: (question(b, "p1-wall").update(rules=[]), question(b, "p2-mirror")["rules"].append("CW7")),
                 "p1-wall", "rules"),
    "empty-text": (lambda b: question(b, "p1-wall").update(text=" "), "p1-wall", "text"),
    "seen-not-a-date": (lambda b: question(b, "p1-wall")["boxes"][0].update(seen="yesterday"), "p1-wall", "seen"),
    "seen-impossible-date": (lambda b: question(b, "p1-wall")["boxes"][0].update(seen="2026-13-45"), "p1-wall", "seen"),
    "beside-box-outside": (lambda b: question(b, "p1-wall").update(
        beside={"case": "example7-low-sun", "title": "Low sun", "boxes": [box(rect=(0, 0, 2000, 10))]}), "p1-wall", "box"),
    "column-unknown": (lambda b: question(b, "p1-wall").update(columns=["sepia"]), "p1-wall", "column"),
    "duplicate-picture-id": (lambda b: b["pictures"][1].update(id="p1"), "p1", "duplicate"),
}


@pytest.mark.parametrize("name", KIND_FIELD_CASES)
def test_AC_41_2_kind_fields_are_checked(name):
    change, where, word = KIND_FIELD_CASES[name]
    bank = make_bank()
    change(bank)
    lines = problems(bank)
    assert len(lines) == 1, lines
    assert where in lines[0] and word in lines[0]


def test_AC_41_2_a_panorama_box_may_wrap_and_a_good_extra_is_accepted():
    bank = make_bank()
    wall = question(bank, "p1-wall")
    wall["boxes"][0]["box"] = [-100, 100, 100, 300]
    wall["boxes"][0]["seen"] = "2026-12-05"
    wall["columns"] = ["unbalanced", "noglow"]
    wall["beside"] = {"case": "example7-low-sun", "title": "Low sun", "boxes": [box()]}
    wall["example"] = {"crop": "e7-bricks", "rule": "CW7"}
    eye_questions.validate_bank(bank, RULES, CRITERIA, crops=CROPS)


def test_AC_41_2_an_example_needs_a_crop_with_a_pass_and_a_fail_for_its_rule():
    bank = make_bank()
    question(bank, "p1-wall")["example"] = {"crop": "e7-half", "rule": "CW7"}
    lines = problems(bank, crops=CROPS)
    assert len(lines) == 1 and "p1-wall" in lines[0] and "e7-half" in lines[0]
    question(bank, "p1-wall")["example"] = {"crop": "nowhere", "rule": "CW7"}
    lines = problems(bank, crops=CROPS)
    assert len(lines) == 1 and "nowhere" in lines[0]


def test_AC_41_2_subject_must_be_a_known_kind():
    bank = make_bank()
    question(bank, "p1-wall")["boxes"][0]["subject"] = "unicorn"
    lines = problems(bank)
    assert len(lines) == 1 and "p1-wall" in lines[0] and "unicorn" in lines[0]
    assert "wall-white" in eye_questions.subject_check.KINDS


def test_AC_41_2_every_problem_is_listed_not_only_the_first():
    bank = make_bank()
    question(bank, "p1-wall")["text"] = "CW1: the wall"
    question(bank, "p1-sun").pop("expected")
    question(bank, "p2-mirror")["boxes"][0]["subject"] = "unicorn"
    bank["pictures"][0]["questions"].remove(question(bank, "p1-floor"))
    lines = problems(bank)
    assert len(lines) == 4
    assert [word in "\n".join(lines) for word in ("p1-wall", "p1-sun", "p2-mirror", "MT3")] == [True] * 4


def test_AC_41_2_the_banned_words_are_the_specs():
    assert eye_questions.ANSWER_KINDS == ("looks", "which", "pair")
    assert eye_questions.PLAIN_BANNED == ("fresnel", "albedo", "key", "roll-off", "adaptation", "luminance", "white point",
                                          "tone curve")
    assert eye_questions.BANK == Path(eye_questions.__file__).with_name("eye_questions.json")
    assert (eye_questions.REPO / "docs" / "look-rules.md").is_file()


def test_AC_41_2_served_lists_question_ids_in_bank_order():
    bank = make_bank()
    question(bank, "p2-mirror")["rules"] = ["MT8", "CW7"]
    assert eye_questions.served(bank) == {"CW7": ["p1-wall", "p2-mirror"], "CW5": ["p1-sun"], "MT3": ["p1-floor"],
                                          "MT8": ["p2-mirror"]}
    assert copy.deepcopy(bank) == bank  # served() reads only


def test_AC_41_2_not_eye_may_be_null_or_missing_but_not_something_else():
    bank = make_bank()
    bank["notEye"] = None
    eye_questions.validate_bank(bank, RULES, CRITERIA)
    del bank["notEye"]
    eye_questions.validate_bank(bank, RULES, CRITERIA)
    bank["notEye"] = "MT3"
    lines = problems(bank)
    assert len(lines) == 1 and "notEye" in lines[0]


def test_AC_41_2_a_criterion_without_an_id_is_a_line_not_a_crash():
    lines = problems(make_bank(), criteria={"criteria": [{"question": "Look."}, "AC-05-2", {"id": "AC-05-2", "question": None}]})
    assert len(lines) == 2 and all(line.startswith("criteria:") for line in lines)


@pytest.mark.parametrize("bank", [[], "bank", None, 3])
def test_AC_41_2_a_bank_that_is_not_an_object_is_one_line(bank):
    lines = problems(bank)
    assert len(lines) == 1 and "bank" in lines[0]


ODD_VALUE_CASES = {
    "unhashable-rule": lambda b: question(b, "p1-wall").update(rules=[["CW7"]]),
    "unhashable-question-id": lambda b: question(b, "p1-wall").update(id=["x"]),
    "unhashable-column": lambda b: question(b, "p1-wall").update(columns=[["new"]]),
    "example-not-an-object": lambda b: question(b, "p1-wall").update(example=5),
    "example-crop-unhashable": lambda b: question(b, "p1-wall").update(example={"crop": ["x"], "rule": ["CW7"]}),
    "not-eye-unhashable": lambda b: b.update(notEye=[{"rule": ["MT3"], "why": "x"}, 7]),
    "choices-not-a-list": lambda b: question(b, "p1-wall").update(choices=5),
    "which-choices-not-a-list": lambda b: question(b, "p1-sun").update(choices=5),
    "boxes-hold-nulls": lambda b: question(b, "p1-wall").update(boxes=[None, 4, {}]),
    "picture-not-an-object": lambda b: b["pictures"].append(7),
    "question-not-an-object": lambda b: b["pictures"][0]["questions"].append("q"),
    "beside-not-an-object": lambda b: question(b, "p1-wall").update(beside="low sun"),
    "pictures-null": lambda b: b.update(pictures=None),
    "sub-check-null": lambda b: b.update(subjectCheck=None),
}


@pytest.mark.parametrize("name", ODD_VALUE_CASES)
def test_AC_41_2_odd_values_give_error_lines_not_exceptions(name):
    bank = make_bank()
    ODD_VALUE_CASES[name](bank)
    assert problems(bank)
    assert isinstance(eye_questions.served(bank), dict)
