# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The daylight check (BL-165, Phase 2 Plan 9, step L1): the cited clear-sky source it compares LuxCore's sun and sky2
with. `render-core/tools/daylight_source.json` holds the source's diffuse share E_diff / E_glob of horizontal
illuminance and the CIE xy of the direct, diffuse and global daylight by solar elevation, its turbidity and the band of
agreement, written before any render (spec `docs/superpowers/specs/2026-12-12-phase2-plan9-window-sky-design.md`
§4.1)."""
import io
import json
import math
import pathlib
import sys

import numpy as np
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


# The check itself (`daylight_check.py`, Plan 9 Task 2): small CPU renders of the white patch, 64 samples per pixel.

def _check():
    sys.path.insert(0, str(SOURCE.parent))
    import daylight_check
    return daylight_check


def test_sun_irradiance_follows_the_sine_of_elevation():
    """The horizontal sun irradiance is E(e) = DNI(e) x sin e. LuxCore's sun dims through the air mass, so the plain
    ratio E(30) / E(60) is not sin 30 / sin 60 (0.343 against 0.577 at turbidity 6, measured 12 Dec 2026): the sine is
    checked through Beer-Lambert instead. With the patch's geometry right, DNI = E / sin e falls with the air mass m
    (Kasten and Young 1989) at one optical depth tau = -ln(DNI(a) / DNI(b)) / (m(a) - m(b)), so two disjoint pairs give
    the same tau within 2 % (measured: 0.618 and 0.612 at turbidity 6, 0.307 and 0.299 at 2.8)."""
    check = _check()
    air_mass = lambda e: 1 / (math.sin(math.radians(e)) + 0.50572 * (e + 6.07995) ** -1.6364)
    dni = {e: check.luminance(check.irradiance("sun", e, 6.0, samples=64, seed=1)) / math.sin(math.radians(e))
           for e in (30.0, 45.0, 60.0, 90.0)}
    assert dni[30.0] < dni[45.0] < dni[60.0] < dni[90.0], dni
    tau = lambda a, b: -math.log(dni[a] / dni[b]) / (air_mass(a) - air_mass(b))
    assert abs(tau(30.0, 60.0) / tau(45.0, 90.0) - 1) <= 0.02, (tau(30.0, 60.0), tau(45.0, 90.0))


def test_patch_is_lit_by_nothing_else():
    """Ruling R1: `sky_factors.twilight_factor` is never 0 (below the lowest row of `sky.twilightFactors` it holds that
    row's value, 0.003955), so no elevation turns sky2 off through it. The intent, that nothing but the asked light
    reaches the patch, is tested at -5 degrees with the light's gain at 0, and with the sun below the horizon."""
    check = _check()
    assert check.luminance(check.irradiance("sky2", -5.0, 6.0, gain=0.0, samples=64, seed=1)) == 0.0
    assert check.luminance(check.irradiance("sun", -5.0, 6.0, samples=64, seed=1)) == 0.0
    # the twilight factor applies to sky2 below the horizon, as the renderer's scene_loader does
    below = check.luminance(check.irradiance("sky2", -5.0, 6.0, samples=64, seed=1))
    at_horizon = check.luminance(check.irradiance("sky2", 0.0, 6.0, samples=64, seed=1))
    assert below == pytest.approx(at_horizon * check.twilight(-5.0), rel=0.03)


def _band():
    return {"diffuseShareRel": 0.25, "duv": 0.005}


def test_band_verdicts():
    check = _check()
    sun, sky = np.array([3.0, 3.0, 3.0]), np.array([1.0, 1.0, 1.0])  # share 0.25, colour D65 (x 0.3127, y 0.3290)
    d65 = {"x": 0.3127, "y": 0.3290}

    def source(share):
        return {"elevation": 30, "diffuseShare": share, "direct": d65, "diffuse": d65, "global": d65}

    measured = 0.25
    far = check.row(30.0, 6.0, source(measured / 1.3), band=_band(), sun_rgb=sun, sky_rgb=sky)
    near = check.row(30.0, 6.0, source(measured / 1.2), band=_band(), sun_rgb=sun, sky_rgb=sky)
    assert far["diffuseShare"] == pytest.approx(0.25)
    assert far["agree"]["diffuseShare"] is False and near["agree"]["diffuseShare"] is True
    assert near["agree"]["direct"] is True and near["agree"]["global"] is True
    # the band is relative to the source: |share / source - 1| (a source 1.3 x the measured share is 0.23 off)
    assert check.row(30.0, 6.0, source(measured * 1.3), band=_band(), sun_rgb=sun, sky_rgb=sky)["agree"]["diffuseShare"]
    # a colour 0.01 off in uv misses; a null source gives null verdicts
    off = check.row(30.0, 6.0, {**source(0.25), "diffuse": {"x": 0.33, "y": 0.33}}, band=_band(), sun_rgb=sun, sky_rgb=sky)
    assert off["agree"]["diffuse"] is False and off["agree"]["direct"] is True
    none = check.row(30.0, 6.0, None, band=_band(), sun_rgb=sun, sky_rgb=sky)
    assert none["source"] is None and set(none["agree"].values()) == {None}


def test_source_row_interpolates_between_rows():
    check = _check()
    rows = [{"elevation": 10, "diffuseShare": 0.6, "direct": {"x": 0.40, "y": 0.40}, "diffuse": {"x": 0.29, "y": 0.30},
             "global": {"x": 0.32, "y": 0.33}},
            {"elevation": 20, "diffuseShare": 0.4, "direct": {"x": 0.36, "y": 0.38}, "diffuse": {"x": 0.29, "y": 0.30},
             "global": {"x": 0.32, "y": 0.33}}]
    exact = check.source_row(10.0, rows)
    assert exact["interpolated"] is False and exact["diffuseShare"] == 0.6
    middle = check.source_row(12.5, rows)
    assert middle["interpolated"] is True
    assert middle["diffuseShare"] == pytest.approx(0.55) and middle["direct"]["x"] == pytest.approx(0.39)
    assert check.source_row(5.0, rows) is None and check.source_row(25.0, rows) is None


def test_picture_row_uses_gain_and_factor(tmp_path):
    check = _check()
    from PIL import Image
    buffer = io.BytesIO()
    Image.fromarray(np.full((32, 64, 3), 128, dtype=np.uint8)).save(buffer, format="PNG")
    picture = buffer.getvalue()
    one = check.luminance(check.irradiance("picture", 30.0, 6.0, picture=picture, gain=1.0, samples=64, seed=1))
    three = check.luminance(check.irradiance("picture", 30.0, 6.0, picture=picture, gain=3.0, samples=64, seed=1))
    assert one > 0
    assert abs(three / one / 3 - 1) <= 0.02, (one, three)
    # a uniform sky of radiance L gives E = pi L on a horizontal patch: grey 128 at gamma 2.2 is 0.2158
    assert one == pytest.approx(math.pi * (128 / 255) ** 2.2, rel=0.02)
