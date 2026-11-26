# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The sky's light by sun elevation (AC-12-3, TH-11; design §6.5): k(e), LuxCore's own sky by elevation (measured by
render-core/tools/sky_by_elevation.py), and t(e), the twilight factor below the horizon (the cited curve of
docs/audit/lamps-lit/twilight-source.json), read from `config/tunables.json` by sky_factors.py. Also the fixture helper
`fixturegen.sun_at`, which sets a package's sun the way the exporter writes it."""
import json
import math
from pathlib import Path

import pytest

import fixturegen
from sunroom_render import sky_factors
from sunroom_render.config import load_config

CONFIG = load_config()
TUNABLES = CONFIG.tunables
TH_11 = CONFIG.thresholds["TH-11"]["value"]  # sin(elevation) below which the sun is off (SunSky.java:65)
SOURCE = json.loads((Path(__file__).resolve().parents[2] / "docs" / "audit" / "lamps-lit" / "twilight-source.json")
                    .read_text(encoding="utf-8"))
TWILIGHT_ROWS = sorted(float(e) for e in TUNABLES["sky"]["twilightFactors"])  # degrees, lowest first, ends at 0


def f(elevation_deg: float) -> float:
    return sky_factors.sky_factor(elevation_deg, TUNABLES)


def test_AC_12_3_k_is_1_at_45_degrees_and_matches_the_measured_sky():
    # The figures are the audit's measurements (docs/audit/2026-11-26-luxcore-lamp-tools.md, `sky2` alone, turbidity 6).
    assert sky_factors.elevation_factor(45.0, TUNABLES) == 1.0
    for elevation, measured in [(42.85, 0.987), (15, 0.605), (3.87, 0.271), (0, 0.0835)]:
        assert sky_factors.elevation_factor(elevation, TUNABLES) == pytest.approx(measured, rel=0.02), elevation
    assert sky_factors.elevation_factor(-3, TUNABLES) == sky_factors.elevation_factor(0, TUNABLES)


def test_AC_12_3_the_twilight_table_is_the_cited_source_over_its_0_degree_value():
    values = SOURCE["values"]
    assert TWILIGHT_ROWS[0] <= -6 and TWILIGHT_ROWS[-1] == 0  # down to civil twilight's end, at least
    for key in TUNABLES["sky"]["twilightFactors"]:
        assert sky_factors.twilight_factor(float(key), TUNABLES) == pytest.approx(values[key] / values["0"], rel=5e-4), key


def test_AC_12_3_t_is_1_at_and_above_0_and_log_linear_between_rows():
    assert sky_factors.twilight_factor(0, TUNABLES) == 1 == sky_factors.twilight_factor(10, TUNABLES)
    for below, above in zip(TWILIGHT_ROWS, TWILIGHT_ROWS[1:]):
        t_below = sky_factors.twilight_factor(below, TUNABLES)
        t_above = sky_factors.twilight_factor(above, TUNABLES)
        assert sky_factors.twilight_factor((below + above) / 2, TUNABLES) == pytest.approx(math.sqrt(t_below * t_above),
                                                                                           rel=1e-9, abs=0), (below, above)


def test_AC_12_3_the_sky_factor_is_continuous_from_TH_11_to_90_degrees():
    start = math.degrees(math.asin(TH_11))
    steps = int((90 - start) / 0.01)
    previous = f(start)
    for i in range(1, steps + 1):
        current = f(start + 0.01 * i)
        assert abs(math.log(current) - math.log(previous)) < 0.02, start + 0.01 * i
        previous = current
    assert f(-1e-9) == pytest.approx(sky_factors.elevation_factor(0, TUNABLES), rel=0, abs=1e-6)


def test_AC_12_3_an_elevation_outside_the_rows_is_held_at_the_end_row():
    assert sky_factors.elevation_factor(95, TUNABLES) == sky_factors.elevation_factor(90, TUNABLES)
    lowest = TWILIGHT_ROWS[0]
    assert sky_factors.twilight_factor(lowest - 1, TUNABLES) == sky_factors.twilight_factor(lowest, TUNABLES)
    assert f(lowest - 1) == f(lowest)  # the sun still on below the lowest row: held, never raised
    assert sky_factors.paint_factor(lowest - 1, TUNABLES) == sky_factors.twilight_factor(lowest, TUNABLES)


def test_AC_12_3_a_broken_factor_table_names_the_bad_key():
    with pytest.raises(ValueError, match="x"):
        sky_factors.factor_table({"0": 1, "x": 2})
    for bad in (0, -1, "1", None):
        with pytest.raises(ValueError, match="'5'"):
            sky_factors.factor_table({"0": 1, "5": bad})
    elevations, values = sky_factors.factor_table({"10": 2, "0": 1.5})  # sorted by elevation, whatever the order written
    assert list(elevations) == [0.0, 10.0] and list(values) == [1.5, 2.0]


def test_AC_12_3_a_twilight_table_that_does_not_end_at_1_at_0_degrees_is_refused():
    """t is a ratio to the value at 0 degrees: a table without that row at 1 would step at the horizon."""
    for twilight in ({"0": 0.9, "-6": 0.01}, {"-1": 0.4, "-6": 0.01}):
        broken = {"sky": {**TUNABLES["sky"], "twilightFactors": twilight}}
        with pytest.raises(ValueError, match="'0'"):
            sky_factors.twilight_factor(-1, broken)
        assert sky_factors.twilight_factor(5, broken) == 1.0  # nothing is read above the horizon


def test_AC_12_3_the_suns_elevation_comes_from_its_direction():
    direction = [0, -math.cos(math.radians(30)), math.sin(math.radians(30))]
    assert sky_factors.sun_elevation_deg({"direction": direction}) == pytest.approx(30)  # `elevation_deg` absent: fine
    assert sky_factors.sun_elevation_deg({"direction": [3 * v for v in direction]}) == pytest.approx(30)  # not a unit vector
    assert sky_factors.sun_elevation_deg({"direction": direction, "elevation_deg": 99.0}) == pytest.approx(30)  # direction wins
    assert sky_factors.sun_elevation_deg({"direction": [0, 0, -1]}) == pytest.approx(-90)
    with pytest.raises(ValueError, match="direction"):
        sky_factors.sun_elevation_deg({"direction": [0, 0, 0]})


def test_AC_12_3_sun_at_sets_the_direction_the_flag_and_the_sky_mode_as_the_exporter_does(tmp_path):
    """TH-11 is compared with sin(elevation) (SunSky.java:65): -4.2 degrees is on, -4.4 off; a package with a sky picture
    keeps mode "texture" either way (SunSky.java:82)."""
    day = json.loads(fixturegen.make_package(tmp_path / "day").read_text(encoding="utf-8"))
    for elevation in (60, 4.2, 0, -4.2, -4.4, -30):
        render = json.loads(json.dumps(day))
        assert fixturegen.sun_at(render, elevation) is render
        sun = render["environment"]["sun"]
        on = math.sin(math.radians(elevation)) > TH_11
        assert sun["direction"] == pytest.approx([0, -math.cos(math.radians(elevation)), math.sin(math.radians(elevation))])
        assert sun["elevation_deg"] == elevation and sun["enabled"] is on
        assert render["environment"]["sky"]["mode"] == ("physical" if on else "none")
        assert sky_factors.sun_elevation_deg(sun) == pytest.approx(elevation)
    assert fixturegen.sun_at(json.loads(json.dumps(day)), -4.2)["environment"]["sun"]["enabled"] is True
    assert fixturegen.sun_at(json.loads(json.dumps(day)), -4.4)["environment"]["sun"]["enabled"] is False
    picture = json.loads(fixturegen.make_package(tmp_path / "picture", sky_texture=fixturegen._png()).read_text(encoding="utf-8"))
    for elevation in (30, -4.4):
        assert fixturegen.sun_at(picture, elevation)["environment"]["sky"]["mode"] == "texture"


def test_AC_12_3_the_twilight_values_follow_from_the_sources_published_coefficients():
    """The circular prints its curve as a graph and as code: `values` of twilight-source.json are that code run at the
    rows' geometric altitudes, without its refraction correction (the sun, LuxCore's and SH3D's, is geometric), so this
    runs it again from the coefficients the file holds, and with the correction for the circular's own printed output."""
    c = SOURCE["coefficients"]

    def illuminance(altitude_deg: float, refracted: bool = False) -> float:
        apparent = altitude_deg
        if refracted and altitude_deg >= c["refractionThreshold_deg"]:
            apparent += 1 / math.tan(math.radians(altitude_deg + c["refractionA_deg"] / (altitude_deg + c["refractionB_deg"]))) / 60
        u = math.sin(math.radians(apparent))
        s = math.asin(c["airMassX"] * math.cos(math.radians(apparent)) / (c["airMassX"] + 1))
        air = c["airMassX"] * (math.cos(s) - u) + math.cos(s)
        m = (math.exp(-c["directExtinction"] * air) * u + c["skyTermScale"] * math.exp(-c["skyTermExtinction"] * air)
             * (1 + (apparent + c["skyTermAltitudeOffset_deg"]) * u / c["skyTermAltitudeScale_deg"]))
        return c["illuminanceZenithScale_lux"] * m

    for key, value in SOURCE["values"].items():
        assert illuminance(float(key)) == pytest.approx(value, rel=1e-5), key
    zenith, sunset, below = SOURCE["printedChecks"]
    assert illuminance(zenith["altitude_deg"]) == pytest.approx(zenith["illuminance_lux"], rel=1e-3)
    low, high = sunset["computedWithRefraction_lux_between"]  # the program's own output, refraction included
    assert low <= sunset["illuminance_lux"] <= high
    assert illuminance(-5 / 6, refracted=True) == pytest.approx(low, abs=0.5)
    assert illuminance(0.01, refracted=True) == pytest.approx(high, abs=0.5)
    low, high = sorted(below["computedHere_lux_between"])
    assert low <= below["illuminance_lux"] <= high
