# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The gate page's roll-up (BL-005, AC-24-1; Phase 2 Plan 8): the accepted-marks ledger and each mark's status, the
criteria, eye-rule and mark rows, the questions, the gate page and fails.md."""
import json

import pytest

import gate_page

BL_094 = ("tm5:example7-dof", "cw1:example7-panorama", "whiteWall:example7-panorama", "cw1:example7-pendant-day")


@pytest.fixture(scope="module")
def ledger():
    return gate_page.load_ledger()


def test_BL_005_the_ledger_holds_the_23_accepted_marks_and_none_of_bl_094s(ledger, tmp_path):
    names = [entry["mark"] for entry in ledger["accepted"]]
    assert len(names) == 23
    assert len(set(names)) == 23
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
