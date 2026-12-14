# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The gate page's roll-up (BL-005, AC-24-1; Phase 2 Plan 8): the accepted-marks ledger and each mark's status, the
criteria, eye-rule and mark rows, the questions, the gate page and fails.md."""
import json

import pytest

import gate_page

BL_094 = ("tm5:example7-dof", "cw1:example7-panorama", "whiteWall:example7-panorama", "cw1:example7-pendant-day")
# accepted, or re-accepted at renderer 0.9.0's figures, on 7 Dec 2026 (BL-135, BL-130: the settings review's base run)
BL_135 = ("whiteWall:example7", "whiteWall:example7-dusk", "whiteWall:example7-low-sun", "whiteWall:example7-twilight",
          "whiteWall:modern-flat", "whiteWall:modern-flat-ceiling-off", "whiteWall:modern-office", "wallB:example7-dusk",
          "wallB:example7-twilight", "tm5:example7-night", "tm5:example7-lamps-night", "tm5:example7-dof",
          "b:example7-night", "tm5:modern-office-view2-night", "cw1:rent-A9",
          # the second round: cw1 after the dropped neutral-albedo-ratio default
          "cw1:example7", "cw1:example7-dof", "cw1:example7-dusk", "cw1:example7-lamps-day", "cw1:example7-low-sun",
          "cw1:example7-twilight", "cw1:modern-flat", "cw1:tiny-flat-35m2")
# the 10 first accepted on 7 Dec (the other 13 had earlier figures)
BL_135_NEW = BL_135[:3] + BL_135[4:7] + BL_135[13:17]
# BL-158: accepted at renderer 0.10.0's figures, 9 Dec 2026 (the white point by day; tm5:example7-low-sun re-accepted)
BL_158 = ("tm5:example7-low-sun", "tm5:tiny-flat-35m2", "tm5:example7-panorama", "cw1:modern-office-view2")
# BL-162: accepted marks re-accepted at renderer 0.10.0's figures, 9 Dec 2026 (past their tolerance after BL-158)
BL_162 = ("tm5:example7-dusk", "tm5:example7-twilight", "cw1:example7", "cw1:example7-dof", "cw1:example7-lamps-day",
          "cw1:example7-low-sun", "cw1:example7-twilight", "whiteWall:alps-hotel", "whiteWall:example7-twilight")


def ledger_before_the_round() -> dict:
    """The ledger as Plan 8 began it: the 23 marks accepted before, without BL-094's four, which Suhayb accepted in
    Plan 8's verdict round (4 Dec 2026), without BL-135's 10 new marks (7 Dec 2026) and without BL-158's 3 new (9 Dec
    2026; TH-50's lamp mark of 13 Dec 2026 is not on the ledger any more, BL-190); the roll-up tests use BL-094's four
    as marks not on the ledger.
    BL-135's 13 re-accepted marks stay, at their 7 Dec figures, and tm5:example7-low-sun at its 9 Dec figure."""
    real = gate_page.load_ledger()
    return {**real, "accepted": [entry for entry in real["accepted"]
                                 if entry["mark"] not in BL_094 + BL_135_NEW + BL_158[1:]]}


@pytest.fixture(scope="module")
def ledger():
    return ledger_before_the_round()


def test_BL_005_the_ledger_holds_the_23_accepted_marks_and_bl_094s_four_from_the_round(ledger, tmp_path):
    real = [entry["mark"] for entry in gate_page.load_ledger()["accepted"]]
    assert len(real) == 40 and len(set(real)) == 40
    assert set(BL_158) <= set(real)
    assert not [name for name in real if name.startswith("lamp:")]  # TH-50's 13 Dec acceptance is void (BL-190)
    assert set(BL_094) <= set(real)  # accepted in Plan 8's verdict round, 4 Dec 2026
    assert set(BL_135) <= set(real)  # BL-135: 10 new and 13 re-accepted at renderer 0.9.0's figures, 7 Dec 2026
    for entry in gate_page.load_ledger()["accepted"]:
        if entry["mark"] in BL_158 + BL_162:
            assert entry["date"] == "2026-12-09"
        elif entry["mark"] in BL_135:
            assert entry["date"] == "2026-12-07"
        elif entry["mark"] in BL_094:
            assert entry["date"] == "2026-12-04"
    names = [entry["mark"] for entry in ledger["accepted"]]
    assert len(names) == 23
    assert not set(BL_094) & set(names)
    assert {name.split(":")[0] for name in names} <= set(ledger["tolerances"])
    raw = json.loads(gate_page.LEDGER.read_text(encoding="utf-8"))
    raw["accepted"].append({"mark": "grain:example7", "field": None, "figure": 1.0, "bar": 0.5,
                            "date": "2026-12-03", "source": "test"})
    bad = tmp_path / "ledger.json"
    bad.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(ValueError, match="grain:example7"):
        gate_page.load_ledger(bad)
    raw["accepted"][-1] = {"mark": "tm5:example7", "figure": 1.0}
    bad.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(ValueError, match="tm5:example7"):
        gate_page.load_ledger(bad)


def test_BL_005_distance_outside_reads_every_bar_form():
    assert gate_page.distance_outside(1.21, [2, 25]) == pytest.approx(0.79)
    assert gate_page.distance_outside(30.0, [2, 25]) == pytest.approx(5.0)
    assert gate_page.distance_outside(0.3, 0.25) == pytest.approx(0.05)
    assert gate_page.distance_outside(-9.6, {"min": -8}) == pytest.approx(1.6)
    assert gate_page.distance_outside(5.0, {"max": 4}) == pytest.approx(1.0)
    assert gate_page.distance_outside(-1.079, 0.75, absolute=True) == pytest.approx(0.329)
    assert gate_page.distance_outside(10.0, [2, 25]) == 0
    assert gate_page.distance_outside(0.2, 0.25) == 0
    assert gate_page.distance_outside(-7.0, {"min": -8}) == 0
    assert gate_page.distance_outside(-0.5, 0.75, absolute=True) == 0


def test_BL_005_a_mark_inside_its_tolerance_is_accepted_and_beyond_it_fails(ledger):
    status = gate_page.mark_status("tm5:example7", {"value": 1.15, "bar": [2, 25], "pass": False}, ledger)
    assert status["status"] == "accepted"
    assert status["accepted"]["date"] == "2026-11-25"
    assert status["accepted"]["figure"] == 1.21
    assert status["accepted"]["tolerance"] == 0.07
    assert status["figure"] == 1.15
    assert gate_page.mark_status("tm5:example7", {"value": 1.10, "bar": [2, 25], "pass": False},
                                 ledger)["status"] == "fail"


def test_BL_005_a_ledger_mark_that_moved_toward_its_bar_stays_accepted_and_one_that_passes_is_pass(ledger):
    toward = gate_page.mark_status("cw1:modern-flat", {"value": 1.20, "bar": 0.25, "pass": False}, ledger)
    assert toward["status"] == "accepted"
    passed = gate_page.mark_status("cw1:modern-flat", {"value": 0.2, "bar": 0.25, "pass": True}, ledger)
    assert passed["status"] == "pass"
    assert passed["accepted"] is None


def test_BL_005_a_failed_mark_not_on_the_ledger_fails(ledger):
    status = gate_page.mark_status("tm5:example7-dof", {"value": 0.9318, "bar": [2, 25], "pass": False}, ledger)
    assert status["status"] == "fail"
    assert status["accepted"] is None
    assert gate_page.mark_status("tm5:example7-dof", {"value": None, "bar": [2, 25], "pass": None},
                                 ledger)["status"] == "n/a"


def test_BL_089_the_sky_behind_glow_mark_is_read_at_its_field(ledger):
    bar = {"maskDifference": 0.05, "darkerShare": 0.01}
    name = "skyBehindGlow:example7-pendant-day"
    accepted = gate_page.mark_status(name, {"value": {"maskDifference": 0.01, "darkerShare": 0.2}, "bar": bar,
                                            "pass": False}, ledger)
    assert accepted["status"] == "accepted"
    assert accepted["figure"] == 0.2
    assert gate_page.mark_status(name, {"value": {"maskDifference": 0.01, "darkerShare": 0.27}, "bar": bar,
                                        "pass": False}, ledger)["status"] == "fail"


def test_BL_005_a_ledger_mark_never_hides_a_fail_in_a_field_the_ledger_did_not_accept(ledger):
    """The ledger accepted skyBehindGlow's darkerShare only: a mask difference past its own bar is a fail."""
    bar = {"maskDifference": 0.05, "darkerShare": 0.01}
    status = gate_page.mark_status("skyBehindGlow:example7-pendant-day",
                                   {"value": {"maskDifference": 0.2, "darkerShare": 0.2}, "bar": bar, "pass": False},
                                   ledger)
    assert status["status"] == "fail"


# ---- Task 2: the roll-up, the questions, the gate page and fails.md ----

import re

import look_pages

REPO = gate_page.CONFIG.parent
GATE_STEPS = ("preflight", "build", "windows-tests", "packages", "renders", "calibration-packages",
              "calibration-renders", "marks", "checks", "look-pages", "page")
SECTION_8 = {"AC-05-2", "AC-05-1", "AC-16-1", "AC-16-2", "AC-11-2", "AC-11-3", "AC-19-1", "AC-12-1", "AC-12-2",
             "AC-13-2", "AC-18-1", "AC-12-3", "AC-13-1", "AC-13-3", "AC-14-1", "AC-15-2", "AC-17-1", "AC-15-1",
             "AC-15-3", "AC-20-1", "AC-40-1", "AC-40-2", "AC-31-1", "AC-31-2", "AC-24-1", "AC-04-1", "AC-06-1",
             "AC-07-1", "TH-33", "TH-34"}
STATUSES = {"pass", "fail", "accepted", "verdict", "flake", "notInPack", "n/a"}


def rule(rule_id, section="A. Colour and white balance", check="EYE"):
    return look_pages.Rule(rule_id, f"Rule {rule_id}", section, "see", "not see", "why", None, "owner", check, "src")


RULES = [rule("CW9"), rule("TM9", "B. Tone mapping"), rule("MT99", "D. Materials")]
LOOK = {"crops": [{"id": "x", "case": "c1", "box": [0, 0, 4, 4], "title": "x", "rules": ["CW9", "TM9"]}],
        "wholeFrames": [{"rule": "MT99", "cases": ["c1", "c2"], "look": "the mirror"}], "notInPack": []}


def gate_fixture(**changes):
    steps = {step: {"status": "pass", "parts": {}, "outputs": {}} for step in GATE_STEPS if step != "page"}
    steps["build"]["parts"] = {"gradle": {"status": "pass", "log": "logs/build-gradle.log"},
                               "pytest": {"status": "pass", "log": "logs/build-pytest.log"}}
    steps["checks"]["parts"] = {part: {"status": "pass", "log": f"logs/checks-{part}.log"}
                                for part in ("lens", "denoise", "m3-golden", "win_e2e")}
    steps["windows-tests"]["parts"] = {part: {"status": "pass", "log": f"logs/{part}.log"}
                                       for part in ("AlignmentWinTest", "SunShadowWinTest", "GpuPhotoWinTest")}
    for key, status in changes.items():
        step, _, part = key.replace("_", "-").partition(":")
        if part:
            steps[step]["parts"][part]["status"] = status
        else:
            steps[step]["status"] = status
    return {"run": "test", "steps": steps}


SUMMARY = {"checks": {"tm5:example7": {"value": 1.15, "bar": [2, 25], "pass": False},
                      "tm5:example7-dof": {"value": 0.93, "bar": [2, 25], "pass": False},
                      "tm6:example7": {"value": 0.1, "bar": 0.5, "pass": True}},
           "failed": ["tm5:example7", "tm5:example7-dof"]}
CRITERIA = {"criteria": [
    {"id": "AC-05-2", "how": "align", "steps": ["windows-tests:AlignmentWinTest"], "rules": [], "question": None,
     "extra": False},
    {"id": "AC-12-3", "how": "eye", "steps": ["build:gradle"], "rules": ["CW9"], "question": None, "extra": False},
    {"id": "AC-19-1", "how": "a/b", "steps": ["build:gradle"], "rules": [], "question": "Ceiling?", "extra": False,
     "page": "7-lenses.html#ceiling"},
    {"id": "AC-24-1", "how": "the gate", "steps": [], "rules": [], "question": None, "extra": False,
     "allSteps": True}]}


def roll(gate=None, verdicts=None, previous=SUMMARY, criteria=CRITERIA, rules=RULES, look=LOOK, ledger=None):
    return gate_page.roll_up(gate or gate_fixture(), SUMMARY, previous, ledger or ledger_before_the_round(), criteria,
                             rules, look, verdicts or {})


def test_BL_005_every_section_8_criterion_has_one_row():
    criteria = json.loads(gate_page.CRITERIA.read_text(encoding="utf-8"))["criteria"]
    ids = [row["id"] for row in criteria]
    assert len(ids) == len(set(ids))
    assert SECTION_8 <= set(ids)
    eye = {r.id for r in look_pages.parse_rules((REPO / "docs" / "look-rules.md").read_text(encoding="utf-8"))
           if "EYE" in r.check}
    assert len(eye) == 44
    for row in criteria:
        for ref in row["steps"]:
            assert ref.partition(":")[0] in GATE_STEPS, (row["id"], ref)
        assert set(row["rules"]) <= eye, row["id"]
        assert row["rules"] or row["question"] or row["steps"] or row.get("allSteps") or row.get("pack"), row["id"]
    golden = {"AC-12-3", "AC-13-1", "AC-13-3", "AC-14-1", "AC-15-2", "AC-17-1"}
    for row in criteria:
        if row["id"] in golden:
            assert row["rules"] or row["question"], row["id"]
        if row["id"] in ("AC-16-2", "AC-19-1"):
            assert row["question"], row["id"]
    assert gate_page.GATE_STEPS == GATE_STEPS


def test_BL_005_every_row_has_a_status():
    rollup = roll()
    rows = rollup["criteria"] + rollup["marks"] + rollup["eye"]
    assert rows
    assert all(row["status"] in STATUSES for row in rows)
    assert sum(rollup["counts"].values()) == len(rows)
    real = gate_page.roll_up(gate_fixture(), SUMMARY, None, ledger_before_the_round(),
                             json.loads(gate_page.CRITERIA.read_text(encoding="utf-8")),
                             look_pages.parse_rules((REPO / "docs" / "look-rules.md").read_text(encoding="utf-8")),
                             json.loads((REPO / "plugin" / "tools" / "look_crops.json").read_text(encoding="utf-8")),
                             {})
    assert all(row["status"] in STATUSES for row in real["criteria"] + real["marks"] + real["eye"])
    assert len(real["eye"]) == 44


def test_BL_005_cant_tell_stays_a_verdict_and_only_fails_count_toward_the_kill_criterion():
    verdicts = {"CW9": {"answer": "pass", "words": "", "date": "2026-12-04"},
                "TM9": {"answer": "cant-tell", "words": "too small", "date": "2026-12-04"},
                "MT99": {"answer": "fail", "words": "the mirror is grey", "date": "2026-12-04"}}
    rollup = roll(verdicts=verdicts)
    eye = {row["id"]: row for row in rollup["eye"]}
    assert [eye[i]["status"] for i in ("CW9", "TM9", "MT99")] == ["pass", "verdict", "fail"]
    assert eye["MT99"]["words"] == "the mirror is grey"
    assert rollup["eyeFails"] == 1
    assert rollup["killCriterion"] == {"fails": 1, "max": 3, "by": "2026-12-11", "over": False}
    rules = [rule(f"CW{n}") for n in range(1, 5)]
    fails = {f"CW{n}": {"answer": "fail", "words": "x", "date": "2026-12-04"} for n in range(1, 5)}
    over = roll(verdicts=fails, rules=rules, look={"crops": [], "wholeFrames": [], "notInPack": []})
    assert over["eyeFails"] == 4 and over["killCriterion"]["over"] is True


def test_BL_005_a_rule_not_in_the_pack_carries_its_23_nov_pass_and_is_not_asked():
    look = dict(LOOK, notInPack=[{"rule": "MT99", "passed": "2026-11-23", "why": "no mirror in the pack"}],
                wholeFrames=[])
    rollup = roll(look=look)
    row = next(row for row in rollup["eye"] if row["id"] == "MT99")
    assert row["status"] == "notInPack" and "2026-11-23" in row["words"]
    assert "MT99" not in [q["id"] for q in gate_page.questions(rollup, look, "../run")]


def test_BL_005_a_criterion_fails_when_a_step_part_failed_and_is_a_flake_when_its_rerun_passed():
    verdicts = {"CW9": {"answer": "pass", "words": "", "date": "2026-12-04"},
                "AC-19-1": {"answer": "pass", "words": "", "date": "2026-12-04"}}
    rows = {row["id"]: row for row in roll(verdicts=verdicts)["criteria"]}
    assert rows["AC-05-2"]["status"] == "pass"
    assert rows["AC-12-3"]["status"] == "pass"
    assert rows["AC-19-1"]["status"] == "pass"
    assert rows["AC-24-1"]["status"] == "pass"
    failed = {row["id"]: row for row in roll(gate_fixture(**{"windows-tests:AlignmentWinTest": "fail-recorded"}),
                                             verdicts=verdicts)["criteria"]}
    assert failed["AC-05-2"]["status"] == "fail"
    assert failed["AC-24-1"]["status"] == "pass"  # a recorded fail still ran
    flaky = {row["id"]: row for row in roll(gate_fixture(**{"windows-tests:AlignmentWinTest": "flake"}),
                                            verdicts=verdicts)["criteria"]}
    assert flaky["AC-05-2"]["status"] == "flake"
    unanswered = {row["id"]: row for row in roll()["criteria"]}
    assert unanswered["AC-12-3"]["status"] == "verdict"  # its rule is not answered yet
    assert unanswered["AC-19-1"]["status"] == "verdict"  # its question is not answered yet
    rule_failed = {row["id"]: row for row in roll(verdicts={"CW9": {"answer": "fail", "words": "w",
                                                                    "date": "2026-12-04"}})["criteria"]}
    assert rule_failed["AC-12-3"]["status"] == "fail"
    errored = gate_fixture(renders="error")
    del errored["steps"]["look-pages"]
    stopped = {row["id"]: row for row in roll(errored, verdicts=verdicts)["criteria"]}
    assert stopped["AC-24-1"]["status"] == "fail"


def test_BL_005_a_mark_missing_from_the_previous_summary_shows_new_case():
    previous = {"checks": {"tm5:example7": {"value": 1.14, "bar": [2, 25], "pass": False}}, "failed": []}
    marks = {row["id"]: row for row in roll(previous=previous)["marks"]}
    assert set(marks) == {"tm5:example7", "tm5:example7-dof"}
    assert marks["tm5:example7"]["previous"] == 1.14
    assert marks["tm5:example7"]["status"] == "accepted"
    assert marks["tm5:example7-dof"]["previous"] == "new case"
    assert marks["tm5:example7-dof"]["status"] == "fail"
    assert {row["id"]: row for row in roll(previous=None)["marks"]}["tm5:example7"]["previous"] == "new case"


def test_BL_005_a_mark_he_accepts_in_the_round_is_accepted_and_a_bar_question_stays_a_fail():
    verdicts = {"tm5:example7-dof": {"answer": "accept", "words": "", "date": "2026-12-05"}}
    mark = next(row for row in roll(verdicts=verdicts)["marks"] if row["id"] == "tm5:example7-dof")
    assert mark["status"] == "accepted" and mark["accepted"]["date"] == "2026-12-05"
    verdicts = {"tm5:example7-dof": {"answer": "bar-question", "words": "", "date": "2026-12-05"}}
    mark = next(row for row in roll(verdicts=verdicts)["marks"] if row["id"] == "tm5:example7-dof")
    assert mark["status"] == "fail" and mark["barQuestion"] is True


def test_AC_24_1_the_gate_page_opens_offline(tmp_path):
    rollup = roll(verdicts={"MT99": {"answer": "fail", "words": "grey <mirror>", "date": "2026-12-04"}})
    gate_page.write_gate(tmp_path, rollup, "../20261204-010203")
    text = (tmp_path / "gate.html").read_text(encoding="utf-8")
    assert "http:" not in text and "https:" not in text
    hrefs = re.findall(r'(?:href|src)="([^"]*)"', text)
    assert hrefs
    assert all(not href.startswith("/") and ":" not in href.split("#")[0] for href in hrefs)
    assert "grey &lt;mirror&gt;" in text
    assert "../20261204-010203/look/4-materials.html#MT99" in text
    for name in ("questions.json", "fails.md"):
        assert (tmp_path / name).is_file()


def test_BL_005_questions_are_one_per_unanswered_rule_criterion_and_failed_mark():
    verdicts = {"CW9": {"answer": "pass", "words": "", "date": "2026-12-04"}}
    rollup = roll(verdicts=verdicts)
    asked = gate_page.questions(rollup, LOOK, "../run")
    by_kind = {}
    for question in asked:
        by_kind.setdefault(question["kind"], []).append(question)
    assert [q["id"] for q in by_kind["eye"]] == ["TM9", "MT99"]
    assert by_kind["eye"][0]["options"] == ["Pass", "Fail: say where", "Can't tell"]
    assert by_kind["eye"][0]["page"] == "../run/look/2-tone.html#TM9"
    assert "c1" in by_kind["eye"][1]["text"] and "the mirror" in by_kind["eye"][1]["text"]
    assert [q["id"] for q in by_kind["criterion"]] == ["AC-19-1"]
    assert by_kind["criterion"][0]["page"] == "../run/look/7-lenses.html#ceiling"
    assert [q["id"] for q in by_kind["mark"]] == ["tm5:example7-dof"]
    assert by_kind["mark"][0]["options"] == ["Accept", "Fail for P2-9", "It is a bar question (P2-9 decides the bar)"]
    assert len(asked) == 4


def test_BL_005_fails_md_lists_each_fail_with_its_evidence(tmp_path):
    verdicts = {"MT99": {"answer": "fail", "words": "the mirror is grey", "date": "2026-12-04"},
                "tm5:example7-dof": {"answer": "bar-question", "words": "", "date": "2026-12-04"}}
    rollup = roll(gate_fixture(**{"windows-tests:AlignmentWinTest": "fail-recorded"}), verdicts=verdicts)
    gate_page.write_gate(tmp_path, rollup, "../run")
    text = (tmp_path / "fails.md").read_text(encoding="utf-8")
    lines = [line for line in text.splitlines() if line.startswith("- ")]
    assert len(lines) == 3
    assert any("eye" in line and "MT99" in line and "the mirror is grey" in line and "4-materials.html#MT99" in line
               for line in lines)
    assert any("criterion" in line and "AC-05-2" in line and "AlignmentWinTest" in line for line in lines)
    assert any("mark" in line and "tm5:example7-dof" in line and "0.93" in line and "bar question" in line
               for line in lines)
    assert json.loads((tmp_path / "questions.json").read_text(encoding="utf-8"))


def test_BL_005_a_mark_answered_fail_for_p2_9_without_words_is_not_asked_again():
    verdicts = {"tm5:example7-dof": {"answer": "fail-p2-9", "words": "", "date": "2026-12-05"}}
    rollup = roll(verdicts=verdicts)
    assert next(row for row in rollup["marks"] if row["id"] == "tm5:example7-dof")["status"] == "fail"
    assert "tm5:example7-dof" not in [q["id"] for q in gate_page.questions(rollup, LOOK, "../run")]


# ---- Plan 8 final review fixes ----

def test_TH_50_the_calibration_criteria_read_their_own_parts():
    """The ratio table fails AC-11-2, AC-11-3 and AC-19-1; a lamp patch over TH-50 fails its own row (C1)."""
    criteria = {row["id"]: row for row in json.loads(gate_page.CRITERIA.read_text(encoding="utf-8"))["criteria"]}
    for criterion in ("AC-11-2", "AC-11-3", "AC-19-1"):
        assert "calibration-renders:ratios" in criteria[criterion]["steps"]
        assert "calibration-renders" not in criteria[criterion]["steps"]
    assert criteria["TH-50"]["steps"] == ["calibration-renders:lamp"]
    gate = gate_fixture()
    gate["steps"]["calibration-renders"]["parts"] = {"ratios": {"status": "pass"},
                                                     "lamp": {"status": "fail-recorded", "missed": ["bare +6.6 %"]}}
    rows = {row["id"]: row for row in gate_page.roll_up(
        gate, SUMMARY, SUMMARY, ledger_before_the_round(), {"criteria": [criteria["TH-50"], criteria["AC-11-2"]]},
        RULES, LOOK, {})["criteria"]}
    assert rows["TH-50"]["status"] == "fail"
    assert rows["AC-11-2"]["status"] == "pass"


def test_BL_005_every_step_part_not_passed_is_on_the_page_and_in_fails_md(tmp_path):
    """A step no criterion reads (packages, look-pages) still shows: a steps table on the page, a line in fails.md
    (C2)."""
    gate = gate_fixture(**{"packages": "fail-recorded", "look-pages": "fail-recorded"})
    gate["steps"]["packages"]["parts"] = {"ComparisonWinTest": {"status": "fail-recorded",
                                                                "log": "logs/packages-ComparisonWinTest.log",
                                                                "failed": ["UC_31_AC_11_3_x"]}}
    rollup = roll(gate)
    assert {"step": "packages", "part": "ComparisonWinTest", "status": "fail-recorded",
            "log": "logs/packages-ComparisonWinTest.log", "failed": ["UC_31_AC_11_3_x"]} in rollup["steps"]
    gate_page.write_gate(tmp_path, rollup, "../run")
    page = (tmp_path / "gate.html").read_text(encoding="utf-8")
    assert "<h2>Steps</h2>" in page and "ComparisonWinTest" in page
    lines = (tmp_path / "fails.md").read_text(encoding="utf-8").splitlines()
    assert any(line.startswith("- step packages:ComparisonWinTest") and "UC_31_AC_11_3_x" in line for line in lines)
    assert any(line.startswith("- step look-pages") for line in lines)


def test_BL_005_a_case_missing_from_the_pack_fails_the_pack_row(tmp_path):
    criteria = {"criteria": CRITERIA["criteria"] + [{"id": "pack", "how": "every case", "steps": [], "rules": [],
                                                     "extra": True, "pack": True}]}
    rollup = gate_page.roll_up(gate_fixture(), SUMMARY, SUMMARY, ledger_before_the_round(), criteria, RULES, LOOK, {},
                               {"pack": {"missing": ["rent-A9"]}})
    row = next(r for r in rollup["criteria"] if r["id"] == "pack")
    assert row["status"] == "fail" and row["missing"] == ["rent-A9"]
    gate_page.write_gate(tmp_path, rollup, "../run")
    assert any("pack" in line and "rent-A9" in line
               for line in (tmp_path / "fails.md").read_text(encoding="utf-8").splitlines())
    fine = gate_page.roll_up(gate_fixture(), SUMMARY, SUMMARY, ledger_before_the_round(), criteria, RULES, LOOK, {},
                             {"pack": {"missing": []}})
    assert next(r for r in fine["criteria"] if r["id"] == "pack")["status"] == "pass"
    config = json.loads(gate_page.CRITERIA.read_text(encoding="utf-8"))
    assert len(config["pack"]) == 18 and "rent-A9" in config["pack"]
    assert any(row.get("pack") for row in config["criteria"])


def test_BL_006_the_previous_column_says_left_out_and_shows_no_figure_for_marks_made_against_the_previous_run():
    """Noise and night white point marks are themselves against the previous run; a case preflight left out (its home
    changed) has no previous figure (I3)."""
    summary = {"checks": {"noise:example7": {"value": {"grain": 1}, "bar": {"grain": 0}, "pass": False},
                          "tm5:rent-A9": {"value": 30, "bar": [2, 25], "pass": False},
                          "tm5:example7-dof": {"value": 0.93, "bar": [2, 25], "pass": False}},
               "failed": ["noise:example7", "tm5:rent-A9", "tm5:example7-dof"]}
    previous = {"checks": {"tm5:rent-A9": {"value": 20, "bar": [2, 25], "pass": True}}, "failed": []}
    gate = gate_fixture()
    gate["steps"]["preflight"]["outputs"] = {"leftOut": ["rent-A9"]}
    marks = {row["id"]: row for row in gate_page.roll_up(gate, summary, previous, ledger_before_the_round(), CRITERIA,
                                                         RULES, LOOK, {})["marks"]}
    assert marks["noise:example7"]["previous"] == "—"
    assert marks["tm5:rent-A9"]["previous"] == "left out: its home changed"
    assert marks["tm5:example7-dof"]["previous"] == "new case"


def test_BL_005_fails_md_carries_a_failed_parts_figures_and_leaves_out_marks_and_the_page_step(tmp_path):
    """The marks step fail-records whenever a mark fails, which the mark rows judge against the ledger; the page step is
    `running` while it rolls up; a criterion's failed part carries its misses (the dry run's TH-50 line lacked +8.4 %)."""
    gate = gate_fixture(**{"marks": "fail-recorded"})
    gate["steps"]["marks"]["parts"] = {"summary": {"status": "fail-recorded", "log": "logs/marks-summary.log"}}
    gate["steps"]["page"] = {"status": "running", "parts": {}, "outputs": {}}
    gate["steps"]["calibration-renders"]["parts"] = {"lamp": {"status": "fail-recorded", "missed": ["bare +8.4 %"]}}
    criteria = {"criteria": [{"id": "TH-50", "how": "lamp", "steps": ["calibration-renders:lamp"], "rules": [],
                              "question": None, "extra": True}]}
    rollup = gate_page.roll_up(gate, SUMMARY, SUMMARY, ledger_before_the_round(), criteria, RULES, LOOK, {})
    gate_page.write_gate(tmp_path, rollup, "../run")
    lines = (tmp_path / "fails.md").read_text(encoding="utf-8").splitlines()
    assert not any(line.startswith("- step marks") or line.startswith("- step page") for line in lines)
    assert any(line.startswith("- criterion TH-50") and "bare +8.4 %" in line for line in lines)


# ---- Plan 9 Task 6: the eye-verdict page (spec §4.5, §6) ----

def a_bank(*rule_ids, not_eye=()):
    """The smallest bank the gate page reads: one picture whose question serves `rule_ids` (`eye_questions.served`),
    and the rules declared `notEye`."""
    return {"pictures": [{"id": "p", "questions": [{"id": "q1", "rules": list(rule_ids)}]}],
            "notEye": [{"rule": rule_id, "why": "w"} for rule_id in not_eye]}


def test_AC_24_1_a_not_eye_rule_counts_neither_pass_nor_fail():
    verdicts = {"MT99": {"answer": "not-eye", "words": "a plain dot is no judgment of the eye", "agreed": None}}
    rollup = roll(verdicts=verdicts)
    row = next(row for row in rollup["eye"] if row["id"] == "MT99")
    assert row["status"] == "notEye" and row["words"] == "a plain dot is no judgment of the eye"
    assert rollup["eyeFails"] == 0 and rollup["killCriterion"]["fails"] == 0
    assert rollup["counts"]["notEye"] == 1
    # a criterion that rests on the rule waits for the agreement: not pass, not fail
    criteria = {"criteria": [{"id": "AC-13-1", "how": "eye", "steps": [], "rules": ["MT99"], "question": None,
                              "extra": False}]}
    waiting = next(r for r in roll(verdicts=verdicts, criteria=criteria)["criteria"] if r["id"] == "AC-13-1")
    assert waiting["status"] == "verdict"
    agreed = {"MT99": {"answer": "not-eye", "words": "w", "agreed": "2026-12-12"}}
    settled = next(r for r in roll(verdicts=agreed, criteria=criteria)["criteria"] if r["id"] == "AC-13-1")
    assert settled["status"] == "pass"
    for odd in ("", "soon", "12 Dec 2026", "2026-13-40", 20261212, True):
        text = {"MT99": {"answer": "not-eye", "words": "w", "agreed": odd}}
        assert next(r for r in roll(verdicts=text, criteria=criteria)["criteria"]
                    if r["id"] == "AC-13-1")["status"] == "verdict", odd
    # a not-eye rule with another rule failing still fails the criterion; with a passing one, it waits
    two = {"criteria": [{"id": "AC-X", "how": "eye", "steps": [], "rules": ["MT99", "CW9"], "question": None,
                         "extra": False}]}
    mixed = {**agreed, "CW9": {"answer": "fail", "words": "w", "date": "2026-12-05"}}
    assert next(r for r in roll(verdicts=mixed, criteria=two)["criteria"] if r["id"] == "AC-X")["status"] == "fail"
    mixed = {**verdicts, "CW9": {"answer": "pass", "words": "", "date": "2026-12-05"}}
    assert next(r for r in roll(verdicts=mixed, criteria=two)["criteria"] if r["id"] == "AC-X")["status"] == "verdict"


def test_AC_24_1_notEye_comes_after_n_a_in_the_figure_and_is_neither_a_fail_nor_asked(tmp_path):
    order = gate_page.ORDER
    assert order.index("n/a") + 1 == order.index("notEye") < order.index("notInPack")
    verdicts = {"MT99": {"answer": "not-eye", "words": "w", "agreed": None}}
    rollup = roll(verdicts=verdicts)
    assert "MT99" not in [q["id"] for q in gate_page.questions(rollup, LOOK, "../run")]
    gate_page.write_gate(tmp_path, rollup, "../run")
    assert "notEye 1" in (tmp_path / "gate.html").read_text(encoding="utf-8")
    assert "MT99" not in (tmp_path / "fails.md").read_text(encoding="utf-8")


def test_AC_24_1_a_cant_tell_answer_stays_a_verdict_for_a_rule_and_a_criterion():
    verdicts = {"CW9": {"answer": "cant-tell", "words": "the sofa is too small", "date": "2026-12-05"},
                "AC-19-1": {"answer": "cant-tell", "words": "not sure", "date": "2026-12-05"}}
    rollup = roll(verdicts=verdicts)
    assert next(row for row in rollup["eye"] if row["id"] == "CW9")["status"] == "verdict"
    assert next(row for row in rollup["criteria"] if row["id"] == "AC-19-1")["status"] == "verdict"


def test_AC_24_1_the_kill_criterion_comes_from_the_criteria_file():
    criteria = {**CRITERIA, "kill": {"max": 5, "by": "2026-12-20"}}
    fails = {f"CW{n}": {"answer": "fail", "words": "x", "date": "2026-12-04"} for n in range(1, 5)}
    rules = [rule(f"CW{n}") for n in range(1, 5)]
    rollup = roll(criteria=criteria, verdicts=fails, rules=rules, look={"crops": [], "wholeFrames": [], "notInPack": []})
    assert rollup["killCriterion"] == {"fails": 4, "max": 5, "by": "2026-12-20", "over": False}
    assert roll()["killCriterion"]["by"] == "2026-12-11"  # a criteria file without one keeps the council's
    config = json.loads(gate_page.CRITERIA.read_text(encoding="utf-8"))
    assert config["kill"] == {"max": 3, "by": "2026-12-12"}


def test_AC_24_1_the_page_prints_the_kill_criterion_it_was_given(tmp_path):
    rollup = roll(criteria={**CRITERIA, "kill": {"max": 5, "by": "2026-12-20"}})
    gate_page.write_gate(tmp_path, rollup, "../run")
    text = (tmp_path / "gate.html").read_text(encoding="utf-8")
    assert "kill criterion's 5 by 2026-12-20" in text


def test_AC_24_1_eye_questions_become_one_pointer_to_the_verdict_page():
    rollup = roll()
    open_before = [q["id"] for q in gate_page.questions(rollup, LOOK, "../run")]
    assert open_before == ["CW9", "TM9", "MT99", "AC-19-1", "tm5:example7-dof"]
    asked = gate_page.questions(rollup, LOOK, "../run", bank=a_bank("CW1", "AC-19-1", "CW9", "TM9", "MT99"))
    eye = [q for q in asked if q["kind"] in ("eye", "criterion")]
    assert eye == [{"id": "eye-round", "kind": "eye", "options": [], "page": "../run/look/verdicts.html",
                    "text": "Answer the open questions on verdicts.html (4 rules and criteria open)"}]
    assert [q["id"] for q in asked if q["kind"] == "mark"] == ["tm5:example7-dof"]
    assert asked[-1] == next(q for q in gate_page.questions(rollup, LOOK, "../run") if q["kind"] == "mark")


def test_AC_24_1_the_pointer_counts_the_open_rules_and_criteria_the_bank_serves_and_asks_the_rest_as_before():
    verdicts = {"CW9": {"answer": "pass", "words": "", "date": "2026-12-05"}}
    rollup = roll(verdicts=verdicts)
    bank = a_bank("CW9", "AC-19-1", "TM9")  # CW9 is answered; MT99 is not served
    asked = gate_page.questions(rollup, LOOK, "../run", bank=bank)
    assert [q["id"] for q in asked] == ["eye-round", "MT99", "tm5:example7-dof"]
    assert asked[0]["text"] == "Answer the open questions on verdicts.html (2 rules and criteria open)"
    assert asked[1]["options"] == ["Pass", "Fail: say where", "Can't tell"]
    # everything the bank serves is answered: no pointer
    done = {rule_id: {"answer": "pass", "words": "", "date": "2026-12-05"} for rule_id in ("CW9", "TM9", "AC-19-1")}
    none_open = gate_page.questions(roll(verdicts=done), LOOK, "../run", bank=bank)
    assert "eye-round" not in [q["id"] for q in none_open]
    # a rule the bank declares notEye is settled by the import, not asked one by one
    settled = gate_page.questions(rollup, LOOK, "../run", bank=a_bank("TM9", not_eye=("MT99",)))
    assert [q["id"] for q in settled] == ["eye-round", "AC-19-1", "tm5:example7-dof"]
    assert settled[0]["text"] == "Answer the open questions on verdicts.html (1 rule or criterion open)"
    # no bank: as today
    assert gate_page.questions(rollup, LOOK, "../run", bank=None) == gate_page.questions(rollup, LOOK, "../run")


def test_AC_24_1_questions_json_carries_the_pointer_when_the_page_is_written_with_a_bank(tmp_path):
    rollup = roll()
    gate_page.write_gate(tmp_path, rollup, "../run", "test", bank=a_bank("CW9", "TM9", "MT99", "AC-19-1"))
    asked = json.loads((tmp_path / "questions.json").read_text(encoding="utf-8"))
    assert [q["id"] for q in asked] == ["eye-round", "tm5:example7-dof"]
    assert asked[0]["page"] == "../run/look/verdicts.html"
    gate_page.write_gate(tmp_path, rollup, "../run", "test")
    assert "eye-round" not in (tmp_path / "questions.json").read_text(encoding="utf-8")


# ---- TH-50's lamp marks. P2-9 accepted the bare lamp's ceiling at 1.0692 on 13 Dec 2026 (20 denoised patch means, sd 0.03);
# BL-190 (P2-10) measures the ratio as the patch median of the light layers (sd 0.0001), so that acceptance is void: the
# ledger has no lamp entry and no `lamp` tolerance, and a lamp miss is a fail until accepted again in a verdict round or
# on a ledger entry with a tolerance that has its own source ----

LAMP_BAR = json.loads((REPO / "config" / "tunables.json").read_text(encoding="utf-8"))["checks"]["lampLightChangeMax"]


def lamp_row(ratio, home="calib-lamp-bare", patch="ceiling"):
    """One of calibration.json's `lampRows` (`compare.lamp_rows`): `within` as compare.py judges it against TH-50."""
    return {"home": home, "patch": patch, "on": ratio * 0.032, "off": 0.032, "ratio": ratio,
            "within": abs(ratio - 1) <= LAMP_BAR, "leftOut": "", "measuredBy": "layers-median",
            "denoisedRatio": ratio, "note": ""}


def lamp_ledger(**entry):
    """The real ledger with a synthetic `lamp` tolerance and, from `entry` (mark, figure, date), one lamp entry: the
    mechanism the real ledger no longer uses (a test of `mark_status` on a lamp mark, not of a figure we accept)."""
    real = gate_page.load_ledger()
    tolerance = {"value": 0.01, "absolute": False, "source": "a test's own", "call": False}
    return {"tolerances": {**real["tolerances"], "lamp": tolerance},
            "accepted": [*real["accepted"], {"field": None, "bar": [1 - LAMP_BAR, 1 + LAMP_BAR], "source": "a test's own",
                                             "mark": "lamp:calib-lamp-bare:ceiling", "figure": 1.07,
                                             "date": "2026-12-20", **entry}]}


def lamp_status(ratio, ledger=None, **row):
    marks = gate_page.lamp_marks([lamp_row(ratio, **row)])
    name = next(iter(marks["checks"]), None)
    if name is None:
        return None
    return gate_page.mark_status(name, marks["checks"][name], ledger or gate_page.load_ledger())


def test_TH_50_a_lamp_row_over_the_bar_is_a_mark_named_for_its_home_and_patch():
    marks = gate_page.lamp_marks([lamp_row(1.0692), lamp_row(1.02), lamp_row(0.9974, patch="wall"),
                                  {**lamp_row(1.5, patch="floor"), "within": None, "leftOut": "left out: dark"}])
    assert marks["failed"] == ["lamp:calib-lamp-bare:ceiling"]
    check = marks["checks"]["lamp:calib-lamp-bare:ceiling"]
    assert check["value"] == 1.0692 and check["pass"] is False
    assert check["bar"] == pytest.approx([1 - LAMP_BAR, 1 + LAMP_BAR])


def test_TH_50_the_13_dec_acceptance_of_the_bare_lamps_ceiling_is_void_and_its_tolerance_kind_is_gone():
    """BL-190: 1.0692 was the worst of 20 denoised patch means (mean 1.036, sd 0.03); the ratio is now the patch median
    of the light layers (1.0000 with sd 0.0001), so the figure and its tolerance (0.031, from that scatter) mean
    nothing: every lamp miss fails, 1.0692 as 1.12. A ledger entry for a lamp mark is refused until a tolerance of its
    own, with its source, is on the ledger."""
    ledger = gate_page.load_ledger()
    assert "lamp" not in ledger["tolerances"]
    assert not [e for e in ledger["accepted"] if e["mark"].startswith("lamp:")]
    for ratio in (1.0692, 1.0556, 1.0999, 1.12):
        assert lamp_status(ratio)["status"] == "fail"
    assert lamp_status(1.0692, patch="wall")["status"] == "fail"


def test_TH_50_a_ledger_entry_for_a_lamp_mark_needs_a_lamp_tolerance(tmp_path):
    raw = json.loads(gate_page.LEDGER.read_text(encoding="utf-8"))
    raw["accepted"].append({"mark": "lamp:calib-lamp-bare:ceiling", "field": None, "figure": 1.07,
                            "bar": [0.95, 1.05], "date": "2026-12-20", "source": "test"})
    bad = tmp_path / "ledger.json"
    bad.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(ValueError, match="lamp:calib-lamp-bare:ceiling.*'lamp'.*no tolerance"):
        gate_page.load_ledger(bad)


def test_TH_50_an_accepted_lamp_figure_is_never_the_dimmer_side_nor_another_patch_nor_another_lamp():
    """The mechanism on a lamp mark (a ledger with a lamp tolerance and entry, as a later acceptance would add): the
    accepted 1.07 takes a reading within its tolerance, not the dimmer side of the bar, another patch or another lamp."""
    ledger = lamp_ledger()
    assert lamp_status(1.07, ledger)["status"] == "accepted"
    assert lamp_status(1.0799, ledger)["status"] == "accepted"
    assert lamp_status(1.09, ledger)["status"] == "fail"
    assert lamp_status(1.07, ledger, patch="wall")["status"] == "fail"
    assert lamp_status(1.07, ledger, home="calib-lamp-glass")["status"] == "fail"
    assert lamp_status(0.93, ledger)["status"] == "fail"


def test_BL_005_a_ledger_mark_never_crosses_to_the_other_side_of_a_two_sided_bar(ledger):
    """tm5:example7 was accepted at 1.21 (below its bar [2, 25]): 25.2 is 0.2 above the bar's top, a shorter distance
    than the accepted 0.79, yet not the figure the ledger accepted."""
    assert gate_page.mark_status("tm5:example7", {"value": 25.2, "bar": [2, 25], "pass": False},
                                 ledger)["status"] == "fail"
    assert gate_page.mark_status("tm5:example7", {"value": 1.5, "bar": [2, 25], "pass": False},
                                 ledger)["status"] == "accepted"
    assert gate_page.mark_status("wallB:example7-dusk", {"value": -10.0, "bar": {"min": -8}, "pass": False},
                                 ledger)["status"] == "accepted"
    # accepted above the bar (25.0809), now 0.1 below it: within the distance and tolerance, on the other side
    assert gate_page.mark_status("tm5:example7-panorama", {"value": 1.9, "bar": [2, 25], "pass": False},
                                 gate_page.load_ledger())["status"] == "fail"
    assert gate_page.mark_status("tm5:example7-panorama", {"value": 25.1, "bar": [2, 25], "pass": False},
                                 gate_page.load_ledger())["status"] == "accepted"


def lamp_roll(*rows, verdicts=None, ledger=None):
    """The roll-up of a gate whose lamp part recorded a miss, on the real ledger (or `ledger`), with TH-50's own
    criterion."""
    criterion = next(row for row in json.loads(gate_page.CRITERIA.read_text(encoding="utf-8"))["criteria"]
                     if row["id"] == "TH-50")
    gate = gate_fixture()
    gate["steps"]["calibration-renders"]["parts"] = {
        "ratios": {"status": "pass"},
        "lamp": {"status": "fail-recorded", "missed": [f"{row['home']} {row['patch']}: {(row['ratio'] - 1) * 100:+.1f} %"
                                                       for row in rows], "log": "logs/calibration-renders-compare.log"}}
    return gate_page.roll_up(gate, SUMMARY, SUMMARY, ledger or gate_page.load_ledger(), {"criteria": [criterion]}, RULES,
                             LOOK, verdicts or {}, {"lampRows": list(rows)})


def lamp_marks_of(rollup):
    return [row for row in rollup["marks"] if row["id"].startswith("lamp:")]


def test_TH_50_an_accepted_lamp_miss_shows_as_accepted_in_marks_and_criterion_and_is_not_a_fail(tmp_path):
    """On a ledger that accepts the lamp mark (a test's own: the real one has none, BL-190)."""
    rollup = lamp_roll(lamp_row(1.07), ledger=lamp_ledger())
    [mark] = lamp_marks_of(rollup)
    assert mark["id"] == "lamp:calib-lamp-bare:ceiling" and mark["figure"] == 1.07
    assert mark["status"] == "accepted" and mark["accepted"]["date"] == "2026-12-20"
    assert mark["previous"] == "—" and mark["evidence"] == "gate.json → calibration-renders"
    [criterion] = rollup["criteria"]
    assert criterion["id"] == "TH-50" and criterion["status"] == "accepted"
    assert criterion["parts"] == {"calibration-renders:lamp": "accepted"}
    assert rollup["counts"]["accepted"] >= 2
    gate_page.write_gate(tmp_path, rollup, "../run")
    fails = (tmp_path / "fails.md").read_text(encoding="utf-8")
    assert "lamp" not in fails and "TH-50" not in fails
    assert "lamp:calib-lamp-bare:ceiling" not in [q["id"] for q in gate_page.questions(rollup, LOOK, "../run")]
    page = (tmp_path / "gate.html").read_text(encoding="utf-8")
    assert "lamp:calib-lamp-bare:ceiling" in page and "accepted 2026-12-20" in page
    assert "http:" not in page and "https:" not in page


def test_TH_50_a_lamp_miss_the_13_dec_ledger_accepted_fails_now():
    rollup = lamp_roll(lamp_row(1.0692))
    [mark] = lamp_marks_of(rollup)
    assert mark["status"] == "fail" and mark["figure"] == 1.0692
    assert rollup["criteria"][0]["status"] == "fail"


def test_TH_50_a_lamp_miss_fails_its_mark_and_its_criterion_and_is_asked(tmp_path):
    rollup = lamp_roll(lamp_row(1.12))
    [mark] = lamp_marks_of(rollup)
    assert mark["status"] == "fail" and mark["figure"] == 1.12
    assert rollup["criteria"][0]["status"] == "fail"
    assert rollup["criteria"][0]["parts"] == {"calibration-renders:lamp": "fail"}
    assert "lamp:calib-lamp-bare:ceiling" in [q["id"] for q in gate_page.questions(rollup, LOOK, "../run")
                                              if q["kind"] == "mark"]
    gate_page.write_gate(tmp_path, rollup, "../run")
    lines = [line for line in (tmp_path / "fails.md").read_text(encoding="utf-8").splitlines() if "lamp" in line]
    assert any(line.startswith("- criterion TH-50") for line in lines)
    assert any(line.startswith("- mark lamp:calib-lamp-bare:ceiling") and "1.12" in line for line in lines)


def test_TH_50_one_accepted_row_never_hides_another_lamp_row_that_fails():
    rollup = lamp_roll(lamp_row(1.07), lamp_row(1.2, home="calib-lamp-glass", patch="wall"), ledger=lamp_ledger())
    status = {row["id"]: row["status"] for row in lamp_marks_of(rollup)}
    assert status == {"lamp:calib-lamp-bare:ceiling": "accepted", "lamp:calib-lamp-glass:wall": "fail"}
    assert rollup["criteria"][0]["status"] == "fail"


def test_TH_50_a_lamp_mark_he_accepts_in_the_round_accepts_the_criterion():
    verdicts = {"lamp:calib-lamp-bare:ceiling": {"answer": "accept", "words": "", "date": "2026-12-14"}}
    rollup = lamp_roll(lamp_row(1.12), verdicts=verdicts)
    assert lamp_marks_of(rollup)[0]["status"] == "accepted"
    assert rollup["criteria"][0]["status"] == "accepted"


def test_TH_50_a_lamp_marks_evidence_is_the_calibration_runs_calibration_json(tmp_path):
    """With the calibration run in the roll-up's tools (gate_check's page step, relative to the gate folder), a lamp
    mark's evidence is that run's calibration.json, on the page and in fails.md alike."""
    criterion = next(row for row in json.loads(gate_page.CRITERIA.read_text(encoding="utf-8"))["criteria"]
                     if row["id"] == "TH-50")
    gate = gate_fixture()
    gate["steps"]["calibration-renders"]["parts"] = {"lamp": {"status": "fail-recorded", "missed": ["bare +12.0 %"]}}
    evidence = "../20261213-120000-calibration/calibration.json"
    rollup = gate_page.roll_up(gate, SUMMARY, SUMMARY, gate_page.load_ledger(), {"criteria": [criterion]}, RULES, LOOK,
                               {}, {"lampRows": [lamp_row(1.12)], "lampEvidence": evidence})
    [mark] = lamp_marks_of(rollup)
    assert mark["evidence"] == evidence
    gate_page.write_gate(tmp_path, rollup, "../run")
    assert f"- mark lamp:calib-lamp-bare:ceiling: 1.12 against [0.95, 1.05] — {evidence}" in (
        tmp_path / "fails.md").read_text(encoding="utf-8").splitlines()
    assert f'<a href="{evidence}">calibration</a>' in (tmp_path / "gate.html").read_text(encoding="utf-8")


def test_TH_50_a_gate_with_no_lamp_rows_reads_its_lamp_part_as_before():
    rollup = lamp_roll()
    assert lamp_marks_of(rollup) == []
    assert rollup["criteria"][0]["status"] == "fail"  # the part's recorded fail, no row to judge it by


def test_TH_50_a_failing_lamp_marks_line_in_fails_md_points_to_its_own_evidence(tmp_path):
    gate_page.write_gate(tmp_path, lamp_roll(lamp_row(1.12)), "../run")
    lines = (tmp_path / "fails.md").read_text(encoding="utf-8").splitlines()
    assert [line for line in lines if line.startswith("- mark lamp:calib-lamp-bare:ceiling")] == [
        "- mark lamp:calib-lamp-bare:ceiling: 1.12 against [0.95, 1.05] — gate.json → calibration-renders"]
    page = (tmp_path / "gate.html").read_text(encoding="utf-8")
    assert '<a href="gate.json">gate → calibration-renders</a>' in page
    plain = tmp_path / "plain"
    plain.mkdir()
    gate_page.write_gate(plain, roll(), "../run")  # a summary mark is still read from summary.json
    assert any(line.startswith("- mark tm5:example7-dof") and line.endswith("— summary.json")
               for line in (plain / "fails.md").read_text(encoding="utf-8").splitlines())


def test_TH_50_only_a_fail_recorded_lamp_part_is_left_out_of_fails_md_an_error_stays_listed(tmp_path):
    """A `fail-recorded` lamp part has mark rows for its misses; one that ended in `error` has none, so its step line
    stays, with its log, even where no criterion names it."""
    def folder(status, name):
        gate = gate_fixture()
        gate["steps"]["calibration-renders"]["parts"] = {
            "lamp": {"status": status, "log": "logs/calibration-renders-compare.log"}}
        target = tmp_path / name
        target.mkdir()
        gate_page.write_gate(target, roll(gate), "../run")
        return [line for line in (target / "fails.md").read_text(encoding="utf-8").splitlines()
                if line.startswith("- step calibration-renders:lamp")]
    assert folder("fail-recorded", "recorded") == []
    assert folder("error", "error") == ["- step calibration-renders:lamp: error — logs/calibration-renders-compare.log"]
