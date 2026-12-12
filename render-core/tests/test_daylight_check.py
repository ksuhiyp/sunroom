# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The daylight check (BL-165, Phase 2 Plan 9, step L1): the cited clear-sky source it compares LuxCore's sun and sky2
with. `render-core/tools/daylight_source.json` holds the source's diffuse share E_diff / E_glob of horizontal
illuminance and the CIE xy of the direct, diffuse and global daylight by solar elevation, its turbidity and the band of
agreement, written before any render (spec `docs/superpowers/specs/2026-12-12-phase2-plan9-window-sky-design.md`
§4.1)."""
import json
import pathlib
import sys

import pytest

SOURCE = pathlib.Path(__file__).resolve().parents[1] / "tools" / "daylight_source.json"


def _xy_ok(value):
    if value is None:
        return True
    return set(value) >= {"x", "y"} and all(0.2 < value[k] < 0.5 for k in ("x", "y"))


def test_daylight_source_is_complete():
    data = json.loads(SOURCE.read_text(encoding="utf-8"))
    assert {"citation", "url", "turbidity", "band", "rows"} <= set(data)
    assert isinstance(data["citation"], str) and data["citation"].strip()
    assert {"value", "range", "linke", "note"} <= set(data["turbidity"])
    assert data["turbidity"]["note"].strip()
    band = data["band"]
    assert {"diffuseShareRel", "duv", "source"} <= set(band)
    assert band["diffuseShareRel"] > 0 and band["duv"] > 0 and band["source"].strip()
    rows = data["rows"]
    assert rows
    elevations = [row["elevation"] for row in rows]
    assert all(b > a for a, b in zip(elevations, elevations[1:])), elevations
    for row in rows:
        assert {"elevation", "diffuseShare", "direct", "diffuse", "global"} <= set(row), row
        assert 0 < row["diffuseShare"] < 1, row
        for part in ("direct", "diffuse", "global"):
            assert _xy_ok(row[part]), row


def test_daylight_source_rebuilds():
    """The rows are what `daylight_source_build.py` computes from the cited inputs (tools-only dependencies)."""
    pytest.importorskip("pvlib")
    pytest.importorskip("colour")
    sys.path.insert(0, str(SOURCE.parent))
    import daylight_source_build

    stored = json.loads(SOURCE.read_text(encoding="utf-8"))["rows"]
    rebuilt = [daylight_source_build.row(row["elevation"]) for row in stored]
    assert [r["elevation"] for r in rebuilt] == list(daylight_source_build.ELEVATIONS)
    for old, new in zip(stored, rebuilt):
        assert abs(old["diffuseShare"] - new["diffuseShare"]) <= 1e-4, (old, new)
        for part in ("direct", "diffuse", "global"):
            for k in ("x", "y"):
                assert abs(old[part][k] - new[part][k]) <= 1e-4, (part, old, new)
