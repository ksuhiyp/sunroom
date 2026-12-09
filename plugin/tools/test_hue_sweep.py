# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The hue sweep (plan 2026-12-08 Task 6, BL-158): W = W_t against a coloured bounce."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

import hue_sweep
from sunroom_render import colorimetry
from sunroom_render.config import load_config, merge_overrides

TUNABLES = load_config().tunables
OLD_CAP = 0.010  # the 24 Nov rule's cap on W's move, `tone.skyBounceMoveMax` until renderer 0.10.0 (docs/phase2-log.md)


def test_the_sweep_covers_16_hues_5_shares_3_lights():
    rows = hue_sweep.sweep(TUNABLES)
    assert len(rows) == 240
    assert len({row["hue"] for row in rows}) == 16 and len({row["share"] for row in rows}) == 5
    assert len({row["light"] for row in rows}) == 3
    assert set(rows[0]) == {"hue", "share", "light", "duv_moved", "cct", "duv"}


def test_AC_31_5_under_w_t_a_saturated_bounce_moves_w_further_than_the_cap():
    """W = W_t follows the bounce: a saturated blue room moves W past the 24 Nov cap, and for every hue and light W
    moves further the more of the light the bounce carries (what the sweep is there to show)."""
    rows = hue_sweep.sweep(TUNABLES)
    row = next(r for r in rows if r["hue"] == "blue" and r["share"] == 0.9 and r["light"] == "4600K")
    assert row["duv_moved"] > OLD_CAP
    for hue in hue_sweep.HUES:
        for light in hue_sweep.LIGHTS:
            moved = [r["duv_moved"] for r in rows if r["hue"] == hue and r["light"] == light]
            assert moved == sorted(moved), (hue, light, moved)


def test_the_cli_prints_the_rows_and_takes_tunables(tmp_path):
    overrides = tmp_path / "floor.json"
    overrides.write_text('{"tone.directLightFloor": 0.5}', encoding="utf-8")
    tool = Path(hue_sweep.__file__)
    run = subprocess.run([sys.executable, str(tool), "--tunables", str(overrides)], capture_output=True, text=True,
                         check=True)
    rows = json.loads(run.stdout)
    assert rows == json.loads(json.dumps(hue_sweep.sweep(merge_overrides(TUNABLES, {"tone.directLightFloor": 0.5}))))
    assert rows != json.loads(json.dumps(hue_sweep.sweep(TUNABLES)))  # the override reached the sweep
