# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The hue sweep (plan 2026-12-08 Task 6, BL-158): W against a coloured bounce, the 24 Nov rule's or W = W_t."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

import hue_sweep
from sunroom_render import colorimetry
from sunroom_render.config import load_config

TUNABLES = load_config().tunables
OLD_RULE = {**TUNABLES, "whitePoint": {**TUNABLES["whitePoint"], "dayFollowsTotal": False}}


def test_the_sweep_covers_16_hues_5_shares_3_lights():
    rows = hue_sweep.sweep(TUNABLES)
    assert len(rows) == 240
    assert len({row["hue"] for row in rows}) == 16 and len({row["share"] for row in rows}) == 5
    assert len({row["light"] for row in rows}) == 3
    assert set(rows[0]) == {"hue", "share", "light", "duv_moved", "cct", "duv"}


def test_AC_31_5_the_sweep_reproduces_the_24_Nov_cap():
    """24 Nov: under the old rule no bounce moves W further than the cap (a tinted one, off the Duv band, not at all)."""
    rows = hue_sweep.sweep(OLD_RULE)
    assert max(row["duv_moved"] for row in rows) <= TUNABLES["tone"]["skyBounceMoveMax"] + 1e-6
    assert max(row["duv_moved"] for row in rows) > 0.005  # some bounce moves it: the rule is on


def test_AC_31_5_under_w_t_a_saturated_bounce_moves_w_further_than_the_cap():
    """W = W_t follows the bounce: a saturated blue room moves W past the 24 Nov cap, and for every hue and light W
    moves further the more of the light the bounce carries (what the sweep is there to show)."""
    rows = hue_sweep.sweep(TUNABLES)
    row = next(r for r in rows if r["hue"] == "blue" and r["share"] == 0.9 and r["light"] == "4600K")
    assert row["duv_moved"] > TUNABLES["tone"]["skyBounceMoveMax"]
    for hue in hue_sweep.HUES:
        for light in hue_sweep.LIGHTS:
            moved = [r["duv_moved"] for r in rows if r["hue"] == hue and r["light"] == light]
            assert moved == sorted(moved), (hue, light, moved)


def test_the_cli_prints_the_rows_and_takes_tunables(tmp_path):
    overrides = tmp_path / "old.json"
    overrides.write_text('{"whitePoint.dayFollowsTotal": false}', encoding="utf-8")
    tool = Path(hue_sweep.__file__)
    run = subprocess.run([sys.executable, str(tool), "--tunables", str(overrides)], capture_output=True, text=True,
                         check=True)
    rows = json.loads(run.stdout)
    assert rows == json.loads(json.dumps(hue_sweep.sweep(OLD_RULE)))
