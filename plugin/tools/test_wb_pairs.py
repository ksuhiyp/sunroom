# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Blind today-or-new pairs of the white point (Phase 2 Plan 9, BL-158; plan 2026-12-08 Task 8)."""
import json

import numpy as np
import pytest
from PIL import Image

import compare
import wb_pairs

CASES = ("example7", "tiny-flat-35m2", "example7-night")


def fake_run(root, name, shade):
    run = root / name
    for case in CASES:
        folder = run / case / "gpu"
        folder.mkdir(parents=True)
        Image.fromarray(np.full((24, 32, 3), shade, dtype=np.uint8)).save(folder / "final.png")
    return run


def test_the_pairs_are_blind_and_read_back(tmp_path, monkeypatch):
    monkeypatch.setattr(compare, "windows_path", lambda path: "C:\\Sunroom\\" + path.name)
    today, new = fake_run(tmp_path, "base", 100), fake_run(tmp_path, "wp-total", 140)
    out = tmp_path / "wb-pairs"
    wb_pairs.build(today, new, list(CASES), out, seed=3)

    bank_text = (out / "bank.json").read_text(encoding="utf-8")
    bank = json.loads(bank_text)
    assert [p["questions"][0]["id"] for p in bank["pictures"]] == list(CASES)
    for word in ("today", "new", "base", "wp-total", "0.9", "0.10"):
        assert word not in json.dumps([p["questions"] for p in bank["pictures"]])  # the bank names no side
    assert (out / "look" / "verdicts.html").is_file()
    key = json.loads((out / "look" / "verdicts-key.json").read_text(encoding="utf-8"))
    assert {entry["question"] for entry in key.values()} == set(CASES)
    # the new render is the pair's `gpu` side, today's the `default` one
    assert np.asarray(Image.open(out / "example7" / "gpu" / "final.png"))[0, 0, 0] == 140
    assert np.asarray(Image.open(out / "example7" / "default" / "final.png"))[0, 0, 0] == 100

    by_case = {entry["question"]: (page_id, entry["gpu"]) for page_id, entry in key.items()}
    other = {"left": "right", "right": "left"}
    wanted = {"example7": by_case["example7"][1],  # the new side
              "tiny-flat-35m2": other[by_case["tiny-flat-35m2"][1]],  # today's side
              "example7-night": "same"}
    answers = {by_case[case][0]: {"choice": choice, "words": ""} for case, choice in wanted.items()}
    answered = tmp_path / "answers-wb-pairs.json"
    answered.write_text(json.dumps({"run": "wb-pairs", "answers": answers}), encoding="utf-8")

    picks = wb_pairs.answers(answered, out)
    assert picks == {"example7": "new", "tiny-flat-35m2": "today", "example7-night": "same"}
    assert json.loads((out / "picks.json").read_text(encoding="utf-8")) == picks


def test_build_takes_a_question_text(tmp_path, monkeypatch):
    monkeypatch.setattr(compare, "windows_path", lambda path: "C:\\Sunroom\\" + path.name)
    today, new = fake_run(tmp_path, "base", 100), fake_run(tmp_path, "wp-total", 140)
    asked = "Which picture shows the view through the windows more naturally?"
    wb_pairs.build(today, new, list(CASES), tmp_path / "asked", seed=3, text=asked)
    wb_pairs.build(today, new, list(CASES), tmp_path / "default", seed=3)

    def texts(folder):
        bank = json.loads((folder / "bank.json").read_text(encoding="utf-8"))
        return {p["questions"][0]["text"] for p in bank["pictures"]}

    assert texts(tmp_path / "asked") == {asked}
    assert texts(tmp_path / "default") == {wb_pairs.TEXT}
    assert asked in (tmp_path / "asked" / "look" / "verdicts.html").read_text(encoding="utf-8")


def test_a_missing_render_stops_the_build(tmp_path):
    today, new = fake_run(tmp_path, "base", 100), fake_run(tmp_path, "wp-total", 140)
    (new / "example7" / "gpu" / "final.png").unlink()
    with pytest.raises(wb_pairs.PairsError, match="example7"):
        wb_pairs.build(today, new, list(CASES), tmp_path / "wb-pairs")
    assert not (tmp_path / "wb-pairs").exists()
