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


def subset_bank():
    """The make_bank bank cut down to its one MT8 question: CW5, CW7 and MT3 (EYE rules) are left unasked."""
    bank = make_bank()
    bank["pictures"] = [bank["pictures"][1]]
    return bank


def test_AC_41_2_a_bank_cut_down_is_refused_as_a_whole_bank():
    lines = problems(subset_bank(), criteria=CRITERIA_ASKED)
    assert {line.split()[1] for line in lines if line.startswith("rule ")} == {"CW5", "CW7", "MT3"}
    assert any(line.startswith("criterion AC-19-1") for line in lines)


def test_AC_41_2_a_subset_bank_need_not_serve_every_rule_or_criterion():
    bank = subset_bank()
    bank["subset"] = True
    assert eye_questions.validate_bank(bank, RULES, CRITERIA_ASKED) is None
    assert eye_questions.served(bank) == {"MT8": ["p2-mirror"]}


def test_AC_41_2_a_subset_bank_is_still_checked_question_by_question(tmp_path):
    bank = subset_bank()
    bank["subset"] = True
    mirror = question(bank, "p2-mirror")
    mirror["text"] = "Is MT8 sharp in box A?"  # a rule id in the wording
    mirror["rules"].append("ZZ9")  # an unknown rule
    mirror["boxes"][0]["box"] = [0, 0, 5000, 10]  # outside the image
    bank["notEye"] = [{"rule": "ZZ9", "why": "x", "agreed": None}]
    lines = problems(bank)
    assert len(lines) == 4
    for needle in ("MT8", "ZZ9", "outside", "notEye"):
        assert any(needle in line for line in lines), (needle, lines)
    path = tmp_path / "bank.json"  # load_bank reads it the same way
    path.write_text(json.dumps(bank), encoding="utf-8")
    with pytest.raises(ValueError, match="outside"):
        eye_questions.load_bank(path, rules=RULES, criteria=CRITERIA)


@pytest.mark.parametrize("value", [False, "yes", 1, None])
def test_AC_41_2_subset_must_be_true_or_left_out(value):
    bank = subset_bank()
    bank["subset"] = value
    lines = problems(bank)
    assert any(line.startswith("bank: subset must be true") for line in lines)


def test_AC_41_2_a_subset_banks_answers_decide_only_the_rules_it_serves():
    bank = subset_bank()
    bank["subset"] = True
    verdicts = eye_questions.to_verdicts(bank, {"p2-mirror": answer("off", "soft")}, KEY, "2026-12-13")
    assert set(verdicts) == {"MT8"} and verdicts["MT8"]["answer"] == "fail"


def test_AC_41_2_the_small_items_bank_is_a_subset_of_the_main_bank():
    """P2-9's three questions are copied unchanged from the main bank, and the subset bank validates on the real
    rulebook and criteria (the main bank's own coverage check is untouched)."""
    folder = Path(eye_questions.BANK).parent
    small = eye_questions.load_bank(folder / "eye_questions_small.json")
    main = {q["id"]: (p["id"], p["case"], q) for p in eye_questions.load_bank()["pictures"] for q in p["questions"]}
    assert small["subset"] is True
    assert [q["id"] for p in small["pictures"] for q in p["questions"]] == ["dof-contact", "l7n-join", "tf-stripes"]
    for picture in small["pictures"]:
        for asked in picture["questions"]:
            assert main[asked["id"]] == (picture["id"], picture["case"], asked)


def test_AC_41_2_the_main_bank_is_a_whole_bank_and_has_no_subset_key():
    """The subset flag is for small banks only (P2-9, cdd5512): the main bank, which the gate asks as a whole, never
    carries it, so its coverage rules always apply."""
    raw = json.loads(Path(eye_questions.BANK).read_text(encoding="utf-8"))
    assert "subset" not in raw
    assert "subset" not in eye_questions.load_bank()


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


def test_AC_41_2_through_glass_is_a_bool_on_a_kind_that_leaves_glass_out():
    """BL-187: `throughGlass` is true or false, and only on wall-white or sun-patch (the kinds that leave glass out)."""
    bank = make_bank()
    question(bank, "p1-sun")["boxes"][0]["throughGlass"] = True
    eye_questions.validate_bank(bank, RULES, CRITERIA)
    question(bank, "p1-sun")["boxes"][0]["throughGlass"] = "yes"
    lines = problems(bank)
    assert len(lines) == 1 and "p1-sun" in lines[0] and "throughGlass" in lines[0]
    bank = make_bank()
    question(bank, "p2-mirror")["boxes"][0]["throughGlass"] = True
    lines = problems(bank)
    assert len(lines) == 1 and "p2-mirror" in lines[0] and "throughGlass" in lines[0]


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


# --- Task 3: answers to rule verdicts, the import into verdicts.json, the agreement, the CLI (AC-41-2, AC-24-1) ---

TODAY = "2026-12-05"
KEY = {"p1-floor": {"gpu": "left"}}


def answer(choice, words=""):
    return {"choice": choice, "words": words, "at": "2026-12-05T10:00:00"}


def two_wall_bank():
    """make_bank() plus a second CW7 question, on the second picture ("Modern Flat")."""
    bank = make_bank()
    bank["pictures"][1]["questions"].append({"id": "p2-wall", "kind": "looks", "text": "Is the white wall in box A white?",
                                             "boxes": [box()], "rules": ["CW7"]})
    return bank


def verdicts_of(bank, answers, key=KEY):
    return eye_questions.to_verdicts(bank, answers, key, TODAY)


@pytest.mark.parametrize("kind, choice, expected_outcome", [
    ("looks", "right", "ok"), ("looks", "off", "off"), ("looks", "cant-see", "cant-see"), ("looks", "not-sure", "unsure"),
    ("looks", "warm", "unsure"), ("looks", "", "open"),
    ("which", "warm", "ok"), ("which", "cool", "off"), ("which", "cant-see", "cant-see"), ("which", "not-sure", "unsure"),
    ("which", "left", "unsure"),
    ("pair", "left", "ok"), ("pair", "right", "off"), ("pair", "cant-see", "cant-see"), ("pair", "not-sure", "unsure"),
    ("pair", "middle", "unsure")])
def test_AC_41_2_outcome_of_each_kind_of_answer(kind, choice, expected_outcome):
    bank = make_bank()
    asked = {"looks": question(bank, "p1-wall"), "which": question(bank, "p1-sun"), "pair": question(bank, "p1-floor")}[kind]
    assert eye_questions.outcome(asked, answer(choice) if choice else {"choice": ""}, KEY) == expected_outcome


def test_AC_41_2_outcome_without_an_answer_is_open():
    bank = make_bank()
    for asked in questions(bank):
        assert eye_questions.outcome(asked, None, KEY) == "open"


def test_AC_41_2_a_pair_answer_with_no_key_entry_is_unsure():
    asked = question(make_bank(), "p1-floor")
    assert eye_questions.outcome(asked, answer("left"), {}) == "unsure"
    assert eye_questions.outcome(asked, answer("right"), {"other": {"gpu": "left"}}) == "unsure"
    assert eye_questions.outcome(asked, answer("cant-see"), {}) == "cant-see"  # what he said still counts


def test_AC_41_2_any_off_fails_the_rule_and_says_where():
    bank = two_wall_bank()
    verdict = verdicts_of(bank, {"p1-wall": answer("right"), "p2-wall": answer("off", "bluish")})["CW7"]
    assert verdict["answer"] == "fail" and verdict["date"] == TODAY
    assert "Modern Flat" in verdict["words"] and "bluish" in verdict["words"] and "Is the white wall in box A white?" in verdict["words"]
    assert "Example7 by day" not in verdict["words"]  # only the miss is named
    both = verdicts_of(bank, {"p1-wall": answer("off", "yellow"), "p2-wall": answer("off", "bluish")})["CW7"]
    assert both["answer"] == "fail" and both["words"].count(" | ") == 1 and "yellow" in both["words"] and "bluish" in both["words"]


def test_AC_41_2_an_off_answer_without_words_still_says_where():
    verdict = verdicts_of(two_wall_bank(), {"p1-wall": answer("off"), "p2-wall": answer("right")})["CW7"]
    assert verdict["answer"] == "fail" and "Example7 by day" in verdict["words"]


def test_AC_41_2_cant_see_or_not_sure_keeps_the_rule_open():
    bank = two_wall_bank()
    verdict = verdicts_of(bank, {"p1-wall": answer("right"), "p2-wall": answer("cant-see")})["CW7"]
    assert verdict["answer"] == "cant-tell" and verdict["date"] == TODAY
    assert "Modern Flat" in verdict["words"] and "Example7 by day" not in verdict["words"]
    assert verdicts_of(bank, {"p1-wall": answer("right"), "p2-wall": answer("not-sure")})["CW7"]["answer"] == "cant-tell"
    passing = verdicts_of(bank, {"p1-wall": answer("right"), "p2-wall": answer("right")})["CW7"]
    assert passing == {"answer": "pass", "words": "", "date": TODAY}
    unanswered = verdicts_of(bank, {"p1-wall": answer("right")})["CW7"]
    assert unanswered["answer"] == "cant-tell" and "Modern Flat" in unanswered["words"]


def test_AC_41_2_off_beats_cant_see_and_only_the_off_is_named():
    verdict = verdicts_of(two_wall_bank(), {"p1-wall": answer("cant-see"), "p2-wall": answer("off", "bluish")})["CW7"]
    assert verdict["answer"] == "fail" and "bluish" in verdict["words"] and "Example7 by day" not in verdict["words"]


def test_AC_41_2_which_compares_with_the_expected_answer():
    bank = make_bank()
    question(bank, "p1-sun")["expected"] = "white"
    verdict = verdicts_of(bank, {"p1-sun": answer("cool")})["CW5"]
    assert verdict["answer"] == "fail" and "said cool, expected white" in verdict["words"]
    assert verdicts_of(bank, {"p1-sun": answer("white")})["CW5"]["answer"] == "pass"
    assert verdicts_of(bank, {"p1-sun": answer("white")})["CW5"]["words"] == ""


def test_AC_41_2_a_pair_decides_only_a_rule_served_by_pairs_alone():
    bank = make_bank()
    question(bank, "p1-wall")["rules"] = ["CW7", "MT3"]  # MT3 is now served by a looks question and a pair
    picked_sunflow = {"p1-wall": answer("right"), "p1-floor": answer("right")}  # the GPU is left in KEY
    assert verdicts_of(bank, picked_sunflow)["MT3"]["answer"] == "pass"
    assert verdicts_of(bank, {"p1-wall": answer("off", "flat"), "p1-floor": answer("left")})["MT3"]["answer"] == "fail"
    only_pair = make_bank()
    fail = verdicts_of(only_pair, {"p1-floor": answer("right")})["MT3"]
    assert fail["answer"] == "fail" and "picked SunFlow" in fail["words"] and "Example7 by day" in fail["words"]
    assert verdicts_of(only_pair, {"p1-floor": answer("left")})["MT3"]["answer"] == "pass"
    assert verdicts_of(only_pair, {"p1-floor": answer("right")}, {"p1-floor": {"gpu": "right"}})["MT3"]["answer"] == "pass"
    before = make_bank()
    question(before, "p1-floor")["against"] = "before"
    assert "picked SunFlow" not in verdicts_of(before, {"p1-floor": answer("right")})["MT3"]["words"]
    assert verdicts_of(before, {"p1-floor": answer("right")})["MT3"]["answer"] == "fail"


def mixed_bank(against="sunflow"):
    """MT3 served by a looks question and a pair (p1-floor, against SunFlow or the earlier GPU render)."""
    bank = make_bank()
    question(bank, "p1-wall")["rules"] = ["CW7", "MT3"]
    question(bank, "p1-floor")["against"] = against
    return bank


PAIR_TEXT = "Example7 by day, Which floor looks more like polished wood?"


def test_AC_24_1_a_pair_beside_deciding_questions_is_evidence_in_the_rules_words():
    """Spec §4.4: a rule judged by a non-pair question also shows what he picked in its pair, as evidence."""
    bank = mixed_bank()
    passing = verdicts_of(bank, {"p1-wall": answer("right"), "p1-floor": answer("left", "the wood is deeper")})["MT3"]
    assert passing["answer"] == "pass"  # a pair never decides beside a non-pair question
    assert passing["words"] == f"evidence: {PAIR_TEXT}: picked the GPU render; the wood is deeper"
    losing = verdicts_of(bank, {"p1-wall": answer("off", "flat"), "p1-floor": answer("right")})["MT3"]
    assert losing["answer"] == "fail"
    assert losing["words"] == (f"Example7 by day, The white wall in box A: does it look white?: flat"
                               f" | evidence: {PAIR_TEXT}: picked SunFlow")
    earlier = verdicts_of(mixed_bank("before"), {"p1-wall": answer("cant-see"), "p1-floor": answer("right")})["MT3"]
    assert earlier["answer"] == "cant-tell"
    assert earlier["words"] == (f"Example7 by day, The white wall in box A: does it look white?: can't see that thing"
                                f" | evidence: {PAIR_TEXT}: picked the earlier GPU render")
    assert verdicts_of(bank, {"p1-wall": answer("right"), "p1-floor": answer("not-sure")})["MT3"]["words"] \
        == f"evidence: {PAIR_TEXT}: not sure"
    assert verdicts_of(bank, {"p1-wall": answer("right"), "p1-floor": answer("left")}, {})["MT3"]["words"] \
        == f"evidence: {PAIR_TEXT}: no pair key, so the sides are unknown"


def test_AC_24_1_an_open_pair_adds_no_evidence_and_a_rule_without_a_pair_none():
    bank = mixed_bank()
    assert verdicts_of(bank, {"p1-wall": answer("right")})["MT3"] == {"answer": "pass", "words": "", "date": TODAY}
    assert verdicts_of(bank, {"p1-wall": answer("off", "flat")})["MT3"]["words"].count("evidence") == 0
    assert verdicts_of(make_bank(), {"p1-wall": answer("off", "x")})["CW7"]["words"].count("evidence") == 0
    # a rule judged by its pair alone names the pair as before, not twice
    alone = verdicts_of(make_bank(), {"p1-floor": answer("right")})["MT3"]
    assert alone["answer"] == "fail" and "evidence" not in alone["words"] and "picked SunFlow" in alone["words"]


def test_AC_41_2_a_pair_with_no_key_leaves_its_rule_open():
    verdict = verdicts_of(make_bank(), {"p1-floor": answer("left")}, {})["MT3"]
    assert verdict["answer"] == "cant-tell"


def test_AC_41_2_a_not_eye_rule_is_recorded_as_such():
    bank = make_bank()
    bank["pictures"][0]["questions"].remove(question(bank, "p1-floor"))
    why = "a shine is measured, not looked at"
    bank["notEye"] = [{"rule": "MT3", "why": why, "agreed": None}, {"rule": "MT9", "why": "a number", "agreed": "2026-12-05"}]
    verdicts = verdicts_of(bank, {})
    assert verdicts["MT3"] == {"answer": "not-eye", "words": why, "agreed": None}
    assert verdicts["MT9"] == {"answer": "not-eye", "words": "a number", "agreed": "2026-12-05"}


def test_AC_41_2_a_criterion_a_question_serves_gets_a_verdict_too():
    bank = make_bank()
    question(bank, "p2-mirror")["rules"].append("AC-19-1")
    verdicts = verdicts_of(bank, {"p2-mirror": answer("off", "blurred")})
    assert verdicts["AC-19-1"]["answer"] == "fail" and verdicts["MT8"]["answer"] == "fail"
    assert set(verdicts_of(make_bank(), {})) == {"CW7", "CW5", "MT3", "MT8"}  # every served id, answered or not


def test_AC_41_2_to_verdicts_does_not_change_its_inputs():
    bank, answers = two_wall_bank(), {"p1-wall": answer("right"), "p2-wall": answer("off", "bluish")}
    before = copy.deepcopy((bank, answers, KEY))
    verdicts_of(bank, answers)
    assert (bank, answers, KEY) == before


# the import

def make_gate(tmp_path, existing=None):
    gate = tmp_path / "gate"
    gate.mkdir()
    if existing is not None:
        (gate / "verdicts.json").write_text(json.dumps(existing, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return gate


def write_answers(tmp_path, answers, run="20261203-160240", name="answers.json"):
    path = tmp_path / name
    path.write_text(json.dumps({"run": run, "build": "b1", "answers": answers}), encoding="utf-8")
    return path


OLD_VERDICTS = {"window:example7": {"answer": "accept"},
                "CW7": {"answer": "fail", "words": "old words", "date": "2026-12-03"}}


@pytest.fixture
def fixture_bank(monkeypatch, tmp_path):
    """The fixture rulebook, criteria and crops stand in for the repo's own, so the CLI loads a fixture bank file."""
    monkeypatch.setattr(eye_questions, "read_rules", lambda: RULES)
    monkeypatch.setattr(eye_questions, "read_criteria", lambda: CRITERIA)
    monkeypatch.setattr(eye_questions, "read_crops", lambda: CROPS)
    path = tmp_path / "bank.json"
    path.write_text(json.dumps(two_wall_bank()), encoding="utf-8")
    return path


def make_run(tmp_path, key=KEY, name="20261203-160240"):
    run = tmp_path / name
    (run / "look").mkdir(parents=True)
    if key is not None:
        (run / "look" / "verdicts-key.json").write_text(json.dumps(key), encoding="utf-8")
    return run


def test_AC_24_1_import_refuses_another_runs_answers(tmp_path, fixture_bank, capsys):
    run = make_run(tmp_path)
    gate = make_gate(tmp_path, OLD_VERDICTS)
    before = (gate / "verdicts.json").read_bytes()
    answers = write_answers(tmp_path, {"p1-wall": answer("right")}, run="20261104-000000")
    code = eye_questions.main(["import", str(answers), "--gate", str(gate), "--run", str(run), "--bank", str(fixture_bank)])
    assert code == 1
    assert (gate / "verdicts.json").read_bytes() == before
    assert sorted(path.name for path in gate.iterdir()) == ["verdicts.json"]  # no backup either
    assert "20261104-000000" in capsys.readouterr().err
    with pytest.raises(ValueError, match="20261104-000000"):
        eye_questions.import_answers(answers, gate, two_wall_bank(), KEY, TODAY, run="20261203-160240")
    assert (gate / "verdicts.json").read_bytes() == before


def test_AC_24_1_import_keeps_marks_and_backs_up_once(tmp_path):
    gate = make_gate(tmp_path, OLD_VERDICTS)
    original = (gate / "verdicts.json").read_bytes()
    answers = write_answers(tmp_path, {"p1-wall": answer("right"), "p2-wall": answer("right"), "p1-sun": answer("warm"),
                                       "p1-floor": answer("left"), "p2-mirror": answer("right")})
    result = eye_questions.import_answers(answers, gate, two_wall_bank(), KEY, TODAY)
    assert result == {"written": 4, "unknown": [], "cantSee": []}
    merged = json.loads((gate / "verdicts.json").read_text(encoding="utf-8"))
    assert merged["window:example7"] == {"answer": "accept"}  # the mark stays
    assert merged["CW7"] == {"answer": "pass", "words": "", "date": TODAY}
    assert set(merged) == {"window:example7", "CW7", "CW5", "MT3", "MT8"}
    backup = gate / "verdicts-20261203.json"
    assert backup.read_bytes() == original
    # a second import the same day leaves the backup (and every other backup name) alone
    answers = write_answers(tmp_path, {"p1-wall": answer("off", "yellow")}, name="again.json")
    eye_questions.import_answers(answers, gate, two_wall_bank(), KEY, TODAY)
    assert backup.read_bytes() == original
    assert sorted(path.name for path in gate.iterdir()) == ["verdicts-20261203.json", "verdicts.json"]
    assert json.loads((gate / "verdicts.json").read_text(encoding="utf-8"))["window:example7"] == {"answer": "accept"}


def test_AC_24_1_import_backs_up_the_verdicts_it_replaces_even_when_a_mark_was_written_today(tmp_path):
    existing = {**OLD_VERDICTS, "tm5:example7-dof": {"answer": "accept", "words": "Accept", "date": TODAY}}
    gate = make_gate(tmp_path, existing)
    original = (gate / "verdicts.json").read_bytes()
    eye_questions.import_answers(write_answers(tmp_path, {}), gate, two_wall_bank(), KEY, TODAY)
    assert (gate / "verdicts-20261203.json").read_bytes() == original
    assert json.loads((gate / "verdicts.json").read_text(encoding="utf-8"))["tm5:example7-dof"] == existing["tm5:example7-dof"]


def test_AC_24_1_import_does_not_rewrite_an_existing_backup(tmp_path):
    gate = make_gate(tmp_path, OLD_VERDICTS)
    (gate / "verdicts-20261203.json").write_text("older backup", encoding="utf-8")
    eye_questions.import_answers(write_answers(tmp_path, {}), gate, two_wall_bank(), KEY, TODAY)
    assert (gate / "verdicts-20261203.json").read_text(encoding="utf-8") == "older backup"


def test_AC_24_1_import_into_a_gate_with_no_verdicts_makes_the_file_and_no_backup(tmp_path):
    gate = make_gate(tmp_path)
    result = eye_questions.import_answers(write_answers(tmp_path, {"p1-wall": answer("off", "bluish")}), gate,
                                          two_wall_bank(), KEY, TODAY)
    assert result["written"] == 4
    merged = json.loads((gate / "verdicts.json").read_text(encoding="utf-8"))
    assert merged["CW7"]["answer"] == "fail" and merged["CW5"]["answer"] == "cant-tell"
    assert [path.name for path in gate.iterdir()] == ["verdicts.json"]


def test_AC_24_1_import_writes_the_files_own_format(tmp_path):
    gate = make_gate(tmp_path, {"window:example7": {"answer": "accept", "words": "Accept ° ok", "date": "2026-12-03"}})
    eye_questions.import_answers(write_answers(tmp_path, {}), gate, two_wall_bank(), KEY, TODAY)
    text = (gate / "verdicts.json").read_text(encoding="utf-8")
    assert text.endswith("}\n") and '\n "window:example7": {' in text and "°" in text  # indent 1, no \u escapes


def test_AC_24_1_import_lists_unknown_question_ids(tmp_path):
    gate = make_gate(tmp_path, OLD_VERDICTS)
    answers = write_answers(tmp_path, {"p1-wall": answer("right"), "p2-wall": answer("right"), "p9-ghost": answer("off", "x")})
    result = eye_questions.import_answers(answers, gate, two_wall_bank(), KEY, TODAY)
    assert result["unknown"] == ["p9-ghost"] and result["written"] == 4
    merged = json.loads((gate / "verdicts.json").read_text(encoding="utf-8"))
    assert set(merged) == {"window:example7", "CW7", "CW5", "MT3", "MT8"}  # no entry for the ghost
    assert "p9-ghost" not in json.dumps(merged)
    assert merged["CW7"]["answer"] == "pass"


def test_AC_24_1_import_lists_the_questions_he_could_not_see(tmp_path):
    gate = make_gate(tmp_path)
    answers = write_answers(tmp_path, {"p1-wall": answer("cant-see"), "p1-sun": answer("not-sure"), "p2-mirror": answer("cant-see")})
    result = eye_questions.import_answers(answers, gate, two_wall_bank(), KEY, TODAY)
    assert result["cantSee"] == ["p1-wall", "p2-mirror"]  # bank order; not-sure is no page bug
    assert json.loads((gate / "verdicts.json").read_text(encoding="utf-8"))["CW7"]["answer"] == "cant-tell"


def test_AC_24_1_import_cli_reads_the_pair_key_of_the_run_and_prints_the_result(tmp_path, fixture_bank, capsys):
    run = make_run(tmp_path, key={"p1-floor": {"gpu": "right"}})
    gate = make_gate(tmp_path, OLD_VERDICTS)
    answers = write_answers(tmp_path, {"p1-floor": answer("right")})
    code = eye_questions.main(["import", str(answers), "--gate", str(gate), "--run", str(run), "--bank", str(fixture_bank)])
    assert code == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed == {"written": 4, "unknown": [], "cantSee": []}
    assert json.loads((gate / "verdicts.json").read_text(encoding="utf-8"))["MT3"]["answer"] == "pass"  # right is the GPU


def test_AC_24_1_import_warns_in_one_line_when_questions_are_left_unanswered(tmp_path, fixture_bank, capsys):
    run = make_run(tmp_path)
    warning = ["eye_questions: 4 of 5 questions unanswered; their rules become can't-tell"]

    def run_import(answers, name):
        folder = tmp_path / name
        folder.mkdir()
        gate = make_gate(folder)
        code = eye_questions.main(["import", str(answers), "--gate", str(gate), "--run", str(run),
                                   "--bank", str(fixture_bank)])
        captured = capsys.readouterr()
        return code, captured.out, [line for line in captured.err.splitlines() if line.strip()], gate

    code, out, err, gate = run_import(write_answers(tmp_path, {"p1-wall": answer("right")}), "one")  # 1 of 5
    assert code == 0 and err == warning  # still imported
    assert json.loads(out) == {"written": 4, "unknown": [], "cantSee": []}  # stdout is unchanged
    assert json.loads((gate / "verdicts.json").read_text(encoding="utf-8"))["CW7"]["answer"] == "cant-tell"
    # an unknown id is no answer, and an empty choice leaves a question open
    both = write_answers(tmp_path, {"p1-wall": answer("right"), "p9-ghost": answer("off"), "p1-sun": {"choice": ""}},
                         name="both.json")
    code, _, err, _ = run_import(both, "two")
    assert code == 0 and err == warning


def test_AC_24_1_import_says_nothing_when_every_question_is_answered(tmp_path, fixture_bank, capsys):
    run = make_run(tmp_path)
    gate = make_gate(tmp_path)
    every = {"p1-wall": answer("right"), "p1-sun": answer("warm"), "p1-floor": answer("left"),
             "p2-mirror": answer("right"), "p2-wall": answer("right")}
    answers = write_answers(tmp_path, every)
    assert eye_questions.main(["import", str(answers), "--gate", str(gate), "--run", str(run),
                               "--bank", str(fixture_bank)]) == 0
    assert stderr_lines(capsys) == []


def test_AC_24_1_import_cli_with_no_key_file_leaves_a_pair_unsure(tmp_path, fixture_bank, capsys):
    run = make_run(tmp_path, key=None)
    gate = make_gate(tmp_path)
    answers = write_answers(tmp_path, {"p1-floor": answer("left")})
    code = eye_questions.main(["import", str(answers), "--gate", str(gate), "--run", str(run), "--bank", str(fixture_bank)])
    assert code == 0
    assert json.loads((gate / "verdicts.json").read_text(encoding="utf-8"))["MT3"]["answer"] == "cant-tell"
    assert "verdicts-key.json" in capsys.readouterr().err


def test_AC_24_1_import_cli_takes_windows_paths(tmp_path, fixture_bank, monkeypatch):
    run = make_run(tmp_path)
    gate = make_gate(tmp_path)
    answers = write_answers(tmp_path, {"p1-wall": answer("right")})
    seen = []
    monkeypatch.setattr(eye_questions.compare, "wsl_path", lambda text: (seen.append(text), Path(text.split("|", 1)[1]))[1])
    code = eye_questions.main(["import", f"C:|{answers}", "--gate", f"C:|{gate}", "--run", f"C:|{run}",
                               "--bank", f"C:|{fixture_bank}"])
    assert code == 0 and len(seen) == 4
    assert (gate / "verdicts.json").is_file()


def test_AC_24_1_import_cli_reports_a_bad_answers_file_in_one_line(tmp_path, fixture_bank, capsys):
    run = make_run(tmp_path)
    gate = make_gate(tmp_path)
    bad = tmp_path / "bad.json"
    bad.write_text("[1, 2]", encoding="utf-8")
    assert eye_questions.main(["import", str(bad), "--gate", str(gate), "--run", str(run), "--bank", str(fixture_bank)]) == 1
    assert "answers" in capsys.readouterr().err
    assert not (gate / "verdicts.json").exists()


# the agreement of the blind AI pass with Suhayb

def test_AC_41_2_agreement_counts_by_subject_and_kind():
    bank = make_bank()
    question(bank, "p2-mirror")["boxes"][0]["subject"] = "lamp-lit"
    key = {"p1-floor": {"gpu": "left"}}
    ai = {"p2-mirror": answer("right"), "p1-sun": answer("warm"), "p1-floor": answer("not-sure")}
    human = {"p2-mirror": answer("right"), "p1-sun": answer("warm"), "p1-floor": answer("left")}
    result = eye_questions.agreement(bank, ai, human, key)
    assert result["bySubject"]["lamp-lit"] == {"agree": 1, "of": 1}
    assert result["bySubject"]["sun-patch"] == {"agree": 1, "of": 1}
    assert "floor" not in result["bySubject"]  # the AI was not sure: counted in neither
    assert result["byKind"] == {"looks": {"agree": 1, "of": 1}, "which": {"agree": 1, "of": 1}}
    assert result["aiNotSure"] == ["p1-floor"] and result["disagree"] == []
    # a differing answer is listed, and still counts in `of`
    ai["p2-mirror"] = answer("off", "blurred")
    result = eye_questions.agreement(bank, ai, human, key)
    assert result["bySubject"]["lamp-lit"] == {"agree": 0, "of": 1}
    assert result["byKind"]["looks"] == {"agree": 0, "of": 1}
    assert result["disagree"] == [{"question": "p2-mirror", "ai": "off", "human": "ok"}]


def test_AC_41_2_agreement_uses_outcomes_and_the_first_boxs_subject_and_skips_his_unsure():
    bank = make_bank()
    question(bank, "p1-sun")["boxes"] = [box(subject="wall-white"), box(label="B", subject="sun-patch")]
    ai = {"p1-sun": answer("cool"), "p1-wall": answer("right"), "p2-mirror": answer("off", "x")}
    human = {"p1-sun": answer("white"), "p1-wall": answer("cant-see"), "p2-mirror": answer("not-sure")}
    result = eye_questions.agreement(bank, ai, human, KEY)
    # cool and white are both off for an expected "warm": the outcomes are equal
    assert result["bySubject"] == {"wall-white": {"agree": 1, "of": 1}}
    assert result["byKind"] == {"which": {"agree": 1, "of": 1}}
    assert result["aiNotSure"] == [] and result["disagree"] == []  # his unsure and open count nowhere


def test_AC_41_2_agreement_lists_ai_cant_see_as_not_sure_and_leaves_open_ones_out():
    bank = make_bank()
    ai = {"p1-wall": answer("cant-see"), "p1-sun": answer("not-sure")}
    human = {"p1-wall": answer("right"), "p1-sun": answer("warm"), "p2-mirror": answer("right")}
    result = eye_questions.agreement(bank, ai, human, KEY)
    assert result["aiNotSure"] == ["p1-wall", "p1-sun"]
    assert result["bySubject"] == {} and result["byKind"] == {}


# the CLI: check and agree

def test_AC_41_2_check_cli_prints_a_clean_report_and_exits_0(tmp_path, fixture_bank, monkeypatch, capsys):
    run = make_run(tmp_path)
    calls = []
    monkeypatch.setattr(eye_questions.subject_check, "check_bank", lambda bank, folder: (calls.append((bank, folder)),
                                                                                         {"failed": [], "toLook": []})[1])
    assert eye_questions.main(["check", str(run), "--bank", str(fixture_bank)]) == 0
    assert json.loads(capsys.readouterr().out) == {"errors": [], "failed": [], "toLook": []}
    assert calls[0][1] == run and calls[0][0]["run"] == "20261203-160240"


@pytest.mark.parametrize("report", [{"failed": [{"question": "p1-wall", "label": "A", "subject": "wall-white", "share": 0.1}],
                                     "toLook": []},
                                    {"failed": [], "toLook": [{"question": "p1-sun", "label": "A", "subject": "lamp-lit",
                                                               "crop": "look/boxes/p1-sun-A.png"}]}])
def test_AC_41_2_check_cli_exits_1_on_a_failed_or_unseen_box(tmp_path, fixture_bank, monkeypatch, capsys, report):
    run = make_run(tmp_path)
    monkeypatch.setattr(eye_questions.subject_check, "check_bank", lambda bank, folder: report)
    assert eye_questions.main(["check", str(run), "--bank", str(fixture_bank)]) == 1
    printed = json.loads(capsys.readouterr().out)
    assert printed["failed"] == report["failed"] and printed["toLook"] == report["toLook"]


def test_AC_41_2_check_cli_exits_1_on_a_validation_error_and_does_not_measure(tmp_path, fixture_bank, monkeypatch, capsys):
    run = make_run(tmp_path)
    bank = two_wall_bank()
    question(bank, "p1-wall")["text"] = "CW1: the wall"
    fixture_bank.write_text(json.dumps(bank), encoding="utf-8")
    monkeypatch.setattr(eye_questions.subject_check, "check_bank", lambda bank, folder: pytest.fail("measured an invalid bank"))
    assert eye_questions.main(["check", str(run), "--bank", str(fixture_bank)]) == 1
    printed = json.loads(capsys.readouterr().out)
    assert len(printed["errors"]) == 1 and "p1-wall" in printed["errors"][0]


def test_AC_41_2_check_cli_exits_1_when_the_run_folder_is_missing(tmp_path, fixture_bank, capsys):
    assert eye_questions.main(["check", str(tmp_path / "no-run"), "--bank", str(fixture_bank)]) == 1
    assert "no-run" in json.loads(capsys.readouterr().out)["errors"][0]


def test_AC_41_2_agree_cli_prints_the_agreement(tmp_path, fixture_bank, capsys):
    run = make_run(tmp_path)
    ai = write_answers(tmp_path, {"p1-wall": answer("right"), "p2-wall": answer("off", "x")}, name="ai.json")
    human = write_answers(tmp_path, {"p1-wall": answer("right"), "p2-wall": answer("right")}, name="human.json")
    assert eye_questions.main(["agree", str(ai), str(human), "--run", str(run), "--bank", str(fixture_bank)]) == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["byKind"] == {"looks": {"agree": 1, "of": 2}}
    assert printed["disagree"] == [{"question": "p2-wall", "ai": "off", "human": "ok"}]


# --- the answers files, the key, the gate, the check's missing cases and the names are checked before use ---

def stderr_lines(capsys):
    return [line for line in capsys.readouterr().err.splitlines() if line.strip()]


@pytest.mark.parametrize("which", ["ai", "human"])
def test_AC_41_2_agree_refuses_answers_of_another_run(tmp_path, fixture_bank, capsys, which):
    run = make_run(tmp_path)
    same = write_answers(tmp_path, {"p1-wall": answer("right")}, name="same.json")
    other = write_answers(tmp_path, {"p1-wall": answer("right")}, run="20261104-000000", name="other.json")
    files = {"ai": same, "human": same}
    files[which] = other
    code = eye_questions.main(["agree", str(files["ai"]), str(files["human"]), "--run", str(run), "--bank", str(fixture_bank)])
    captured = capsys.readouterr()
    assert code == 1 and captured.out == ""
    assert "20261104-000000" in captured.err and "other.json" in captured.err and len(captured.err.splitlines()) == 1


def test_AC_41_2_read_answers_can_demand_a_run(tmp_path):
    path = write_answers(tmp_path, {"p1-wall": answer("right")})
    assert eye_questions.read_answers(path, run="20261203-160240")["run"] == "20261203-160240"
    with pytest.raises(ValueError, match="20261203-160241"):
        eye_questions.read_answers(path, run="20261203-160241")
    assert eye_questions.read_answers(path)["answers"]["p1-wall"]["choice"] == "right"  # no run asked: no run checked


BAD_ANSWERS = {
    "answer-not-an-object": {"p1-wall": "right"},
    "answer-is-null": {"p1-wall": None},
    "no-choice": {"p1-wall": {"words": "x"}},
    "choice-not-text": {"p1-wall": {"choice": 5}},
    "choice-null": {"p1-wall": {"choice": None}},
    "words-not-text": {"p1-wall": {"choice": "off", "words": 5}},
    "words-null": {"p1-wall": {"choice": "off", "words": None}},
}


@pytest.mark.parametrize("name", BAD_ANSWERS)
def test_AC_24_1_read_answers_names_a_badly_shaped_answer_in_one_line(tmp_path, name):
    path = write_answers(tmp_path, {"p2-wall": answer("right"), **BAD_ANSWERS[name]})
    with pytest.raises(ValueError) as error:
        eye_questions.read_answers(path)
    assert "\n" not in str(error.value) and "p1-wall" in str(error.value) and "p2-wall" not in str(error.value)


@pytest.mark.parametrize("answers", [[], "right", None, 3])
def test_AC_24_1_read_answers_wants_a_mapping_of_answers(tmp_path, answers):
    path = tmp_path / "answers.json"
    path.write_text(json.dumps({"run": "20261203-160240", "answers": answers}), encoding="utf-8")
    with pytest.raises(ValueError) as error:
        eye_questions.read_answers(path)
    assert "\n" not in str(error.value) and "answers" in str(error.value)


def test_AC_24_1_read_answers_accepts_a_missing_or_empty_words_field(tmp_path):
    path = write_answers(tmp_path, {"p1-wall": {"choice": "right"}, "p2-wall": {"choice": "off", "words": ""},
                                    "p1-sun": {"choice": "warm", "words": "yes", "at": "now", "extra": 1}})
    assert set(eye_questions.read_answers(path)["answers"]) == {"p1-wall", "p2-wall", "p1-sun"}


@pytest.mark.parametrize("name", ["answer-not-an-object", "choice-not-text", "words-not-text"])
def test_AC_24_1_import_cli_refuses_a_badly_shaped_answer_and_writes_nothing(tmp_path, fixture_bank, capsys, name):
    run = make_run(tmp_path)
    gate = make_gate(tmp_path, OLD_VERDICTS)
    before = (gate / "verdicts.json").read_bytes()
    answers = write_answers(tmp_path, BAD_ANSWERS[name])
    assert eye_questions.main(["import", str(answers), "--gate", str(gate), "--run", str(run), "--bank", str(fixture_bank)]) == 1
    assert len(stderr_lines(capsys)) == 1 and (gate / "verdicts.json").read_bytes() == before
    assert sorted(path.name for path in gate.iterdir()) == ["verdicts.json"]


@pytest.mark.parametrize("key_text", ["[1, 2]", '"left"', "null", '{"p1-floor": "left"}', '{"p1-floor": null}', "{not json"])
@pytest.mark.parametrize("command", ["import", "agree"])
def test_AC_24_1_a_key_file_that_is_not_a_mapping_of_sides_is_one_line(tmp_path, fixture_bank, capsys, key_text, command):
    run = make_run(tmp_path, key=None)
    (run / "look" / "verdicts-key.json").write_text(key_text, encoding="utf-8")
    gate = make_gate(tmp_path, OLD_VERDICTS)
    answers = write_answers(tmp_path, {"p1-floor": answer("left")})
    argv = ["import", str(answers), "--gate", str(gate)] if command == "import" else ["agree", str(answers), str(answers)]
    assert eye_questions.main([*argv, "--run", str(run), "--bank", str(fixture_bank)]) == 1
    lines = stderr_lines(capsys)
    assert len(lines) == 1 and "verdicts-key.json" in lines[0]
    assert (gate / "verdicts.json").read_text(encoding="utf-8") == json.dumps(OLD_VERDICTS, indent=1) + "\n"


def test_AC_24_1_import_into_a_missing_gate_folder_is_one_line(tmp_path, fixture_bank, capsys):
    run = make_run(tmp_path)
    gate = tmp_path / "no-gate"
    answers = write_answers(tmp_path, {"p1-wall": answer("right")})
    assert eye_questions.main(["import", str(answers), "--gate", str(gate), "--run", str(run), "--bank", str(fixture_bank)]) == 1
    lines = stderr_lines(capsys)
    assert len(lines) == 1 and "no-gate" in lines[0] and not gate.exists()
    with pytest.raises(ValueError, match="no-gate"):
        eye_questions.import_answers(answers, gate, two_wall_bank(), KEY, TODAY)


def test_AC_41_2_a_pair_with_no_key_says_not_sure_or_cant_see_unless_he_picked_a_side():
    bank = make_bank()
    for choice, words in (("not-sure", "not sure"), ("cant-see", "can't see")):
        verdict = verdicts_of(bank, {"p1-floor": answer(choice)}, {})["MT3"]
        assert verdict["answer"] == "cant-tell" and words in verdict["words"] and "no pair key" not in verdict["words"]
    verdict = verdicts_of(bank, {"p1-floor": answer("left")}, {})["MT3"]
    assert verdict["answer"] == "cant-tell" and "no pair key" in verdict["words"]
    keyed = verdicts_of(bank, {"p1-floor": answer("not-sure")}, KEY)["MT3"]
    assert keyed["answer"] == "cant-tell" and "not sure" in keyed["words"] and "no pair key" not in keyed["words"]


def test_AC_41_2_check_cli_reports_a_missing_case_folder_in_the_errors(tmp_path, fixture_bank, capsys):
    run = make_run(tmp_path)  # a run folder with no case folders: the real check_bank finds no layers
    assert eye_questions.main(["check", str(run), "--bank", str(fixture_bank)]) == 1
    printed = json.loads(capsys.readouterr().out)
    assert len(printed["errors"]) == 1 and "example7" in printed["errors"][0] and printed["failed"] == printed["toLook"] == []


@pytest.mark.parametrize("raised", [FileNotFoundError("no *.sh3d_render.json in run/example7/gpu"),
                                    ValueError("more than one *.sh3d_render.json in run/example7/gpu: a, b")])
def test_AC_41_2_check_cli_reports_an_unreadable_case_in_the_errors(tmp_path, fixture_bank, monkeypatch, capsys, raised):
    run = make_run(tmp_path)

    def broken(bank, folder):
        raise raised
    monkeypatch.setattr(eye_questions.subject_check, "check_bank", broken)
    assert eye_questions.main(["check", str(run), "--bank", str(fixture_bank)]) == 1
    printed = json.loads(capsys.readouterr().out)
    assert len(printed["errors"]) == 1 and str(raised) in printed["errors"][0]


# names that become file names: look/boxes/<question>-<label>.png

@pytest.mark.parametrize("label", ["A b", "A/B", "..", "é", "A.png", "A\n", "a:b", "", " "])
def test_AC_41_2_a_box_label_is_letters_digits_dash_and_underscore(label):
    bank = make_bank()
    question(bank, "p1-wall")["boxes"][0]["label"] = label
    lines = problems(bank)
    assert len(lines) == 1 and "p1/p1-wall" in lines[0] and "label" in lines[0]


@pytest.mark.parametrize("label", ["A", "wall_2", "left-wall", "B2", "x"])
def test_AC_41_2_good_box_labels_pass(label):
    bank = make_bank()
    question(bank, "p1-wall")["boxes"][0]["label"] = label
    eye_questions.validate_bank(bank, RULES, CRITERIA)


def test_AC_41_2_box_labels_are_unique_within_a_questions_own_boxes():
    bank = make_bank()
    question(bank, "p1-wall")["boxes"] = [box("A"), box("B"), box("A")]
    lines = problems(bank)
    assert len(lines) == 1 and "p1-wall" in lines[0] and "duplicate" in lines[0] and "A" in lines[0]


def test_AC_41_2_box_labels_are_unique_within_a_questions_beside_boxes_but_may_repeat_the_own_ones():
    bank = make_bank()
    wall = question(bank, "p1-wall")
    wall["beside"] = {"case": "example7-low-sun", "title": "Low sun", "boxes": [box("A"), box("B")]}
    eye_questions.validate_bank(bank, RULES, CRITERIA)  # the own box A and the beside box A have different crop names
    wall["beside"]["boxes"] = [box("B"), box("B")]
    lines = problems(bank)
    assert len(lines) == 1 and "beside" in lines[0] and "duplicate" in lines[0]
    wall["beside"]["boxes"] = [box("B"), box("b c")]
    lines = problems(bank)
    assert len(lines) == 1 and "beside" in lines[0] and "label" in lines[0]


def test_AC_41_2_a_box_with_no_label_is_one_line_not_two():
    bank = make_bank()
    del question(bank, "p1-wall")["boxes"][0]["label"]
    lines = problems(bank)
    assert len(lines) == 1 and "no label" in lines[0]


@pytest.mark.parametrize("question_id", ["p1 wall", "p1/wall", "../x", "é", "p1.wall", "p1\n"])
def test_AC_41_2_a_question_id_is_letters_digits_dash_and_underscore(question_id):
    bank = make_bank()
    question(bank, "p1-wall")["id"] = question_id
    lines = problems(bank)
    assert len(lines) == 1 and "id" in lines[0] and "p1" in lines[0]


def test_AC_41_2_a_bad_question_id_is_reported_for_each_question_that_has_it():
    bank = make_bank()
    question(bank, "p1-wall")["id"] = "a b"
    question(bank, "p2-mirror")["id"] = "a b"
    lines = problems(bank)
    assert len(lines) == 2 and all("id" in line for line in lines)


def test_AC_41_2_the_shipped_bank_covers_the_rulebook():
    """The checked-in bank loads against the real rulebook, criteria and look crops, at the spec's size (§4.1: about
    12 pictures, about 45 questions)."""
    bank = eye_questions.load_bank(eye_questions.BANK)
    assert bank["run"] == "20261203-160240"
    assert 10 <= len(bank["pictures"]) <= 15
    assert 35 <= len(questions(bank)) <= 65


# --- the settings bank (BL-135, Phase 2 Plan 9 part 3): today-or-default pairs, no rule behind any question ---

def frame_box(width=1024, height=768):
    return {"label": "A", "box": [0, 0, width, height], "subject": "frame"}


def make_settings_bank(count=2):
    """`count` pictures of one blind pair each, as `settings_review.py pairs` writes them: no rules, no subjectCheck."""
    return {"run": "pairs-1", "mode": "settings", "pictures": [
        {"id": f"pair-{index:02d}", "case": f"adaptation--c{index}", "title": "Two versions of one room", "questions": [
            {"id": f"adaptation--c{index}", "kind": "pair", "against": "default",
             "text": "Which picture looks more like a real room?", "boxes": [frame_box()]}]}
        for index in range(1, count + 1)]}


def test_AC_41_2_settings_bank_validates_without_rule_coverage():
    bank = make_settings_bank()
    # no rule or criterion is asked, no notEye, no subjectCheck: the eye bank's coverage rules do not apply
    assert eye_questions.validate_bank(bank, RULES, CRITERIA_ASKED, crops=CROPS) is None
    assert eye_questions.served(bank) == {}


def test_AC_41_2_eye_bank_still_needs_coverage():
    bank = make_bank()
    bank["pictures"][1]["questions"] = []  # MT8 is no longer asked
    assert any("MT8" in line for line in problems(bank))
    no_mode = make_bank()
    del no_mode["subjectCheck"]
    assert any("subjectCheck" in line for line in problems(no_mode))
    # the frame subject belongs to the settings mode only
    framed = make_bank()
    question(framed, "p1-wall")["boxes"] = [frame_box()]
    lines = problems(framed)
    assert len(lines) == 1 and "subject" in lines[0] and "frame" in lines[0]
    # a mode the validator does not know leaves the eye rules in force
    other = make_bank()
    other["mode"] = "eye"
    assert eye_questions.validate_bank(other, RULES, CRITERIA) is None


def test_AC_41_2_settings_bank_lists_what_a_pair_may_not_be():
    bank = make_settings_bank(1)
    ask = question(bank, "adaptation--c1")
    ask.update({"kind": "looks", "rules": ["CW7"], "choices": ["a", "b"], "columns": ["new"], "against": "sunflow"})
    ask["boxes"] = [box()]
    text = "\n".join(problems(bank))
    for needle in ("pair", "against", "rules", "subject", "choices", "columns"):
        assert needle in text, (needle, text)
    plain = make_settings_bank(1)
    question(plain, "adaptation--c1")["text"] = "Is the white point right?"
    assert any("white point" in line for line in problems(plain))
    again = make_settings_bank(2)
    again["pictures"][1]["questions"][0]["id"] = "adaptation--c1"
    assert any("duplicate" in line for line in problems(again))
    rough = make_settings_bank(1)
    question(rough, "adaptation--c1")["boxes"] = [{"label": "A", "box": [0, 0, 2000, 768], "subject": "frame"}]
    assert any("outside" in line for line in problems(rough))
    empty = make_settings_bank(1)
    empty["pictures"] = []
    assert any("pictures" in line for line in problems(empty))
    unnamed = make_settings_bank(1)
    unnamed["run"] = ""
    assert any("run" in line for line in problems(unnamed))


def test_AC_41_2_check_cli_skips_the_subject_check_for_a_settings_bank(tmp_path, monkeypatch, capsys):
    path = tmp_path / "bank.json"
    path.write_text(json.dumps(make_settings_bank()), encoding="utf-8")

    def never(*args):
        raise AssertionError("the subject check ran on a settings bank")

    monkeypatch.setattr(eye_questions.subject_check, "check_bank", never)
    assert eye_questions.main(["check", str(tmp_path), "--bank", str(path)]) == 0
    assert json.loads(capsys.readouterr().out) == {"errors": [], "failed": [], "toLook": []}
