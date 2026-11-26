# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The sky's light by the sun's elevation (AC-12-3, TH-11; design §6.5): how much of the 45 degree sky a package's sun
height leaves, read from the tables of `sky` in `config/tunables.json`. Arithmetic only; nothing here touches LuxCore.

- k(e), `sky.elevationFactors`: LuxCore's own physical sky (`sky2`, turbidity `sky.elevationFactorsTurbidity`, the one the
  exporter writes) by elevation, over its value at 45 degrees, measured by `render-core/tools/sky_by_elevation.py`. Linear
  in elevation between rows; at or below the horizon k is k(0), as `sky2` is flat below it; above the top row, the top row.
- t(e), `sky.twilightFactors`: below the horizon, a published twilight curve (the U.S. Naval Observatory's, USNO Circular
  171, at the Sun's geometric altitude, `docs/audit/lamps-lit/twilight-source.json`) over its value at 0 degrees,
  interpolated log-linearly between rows,
  1 at and above 0, the lowest row's value below the lowest row (the sun is still on there: held, never raised).
- The sky's light is k(max(e, 0)) x t(e); the painted sky takes t(e) alone (the picture already carries k).

The elevation is the sun direction's (what LuxCore's sun and `sky2` use, and what the exporter compares with TH-11,
`SunSky.java:65`), never `environment.sun.elevation_deg`. The sun flag, not the elevation, decides day or night: a caller
asks for these factors only of a package whose sun is on.
"""
import math

import numpy as np


def factor_table(block: dict) -> tuple[np.ndarray, np.ndarray]:
    """A table of `tunables.json` (an object keyed by elevation in degrees, written as a decimal string) as sorted
    elevations and their values. `ValueError` names the key of a key that is not a number, a value that is not a number
    above 0, or an elevation written twice."""
    if not isinstance(block, dict):
        raise ValueError(f"a factor table is an object keyed by elevation in degrees, not {type(block).__name__}")
    rows = {}
    for key, value in block.items():
        try:
            elevation = float(key)
        except (TypeError, ValueError):
            elevation = math.nan
        if not math.isfinite(elevation):
            raise ValueError(f"factor table key {key!r} is not a number of degrees")
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not value > 0:
            raise ValueError(f"factor table value of key {key!r} must be a number above 0, not {value!r}")
        if elevation in rows:
            raise ValueError(f"factor table key {key!r} repeats the elevation {elevation:g}")
        rows[elevation] = float(value)
    if not rows:
        raise ValueError("a factor table has no rows")
    elevations = sorted(rows)
    return np.array(elevations), np.array([rows[e] for e in elevations])


def sun_elevation_deg(sun: dict) -> float:
    """The sun's elevation in degrees, from `sun["direction"]` (contract section 7: Z up, so the elevation is the arcsine
    of z over the vector's length; the vector need not be a unit one). `elevation_deg` is not read."""
    x, y, z = (float(v) for v in sun["direction"])
    length = math.sqrt(x * x + y * y + z * z)
    if not length > 0:
        raise ValueError(f"the sun's direction {sun['direction']!r} has no length")
    return math.degrees(math.asin(max(-1.0, min(1.0, z / length))))


def elevation_factor(elevation_deg: float, tunables: dict) -> float:
    """k: linear in `sky.elevationFactors` at max(e, 0), held at the end rows."""
    elevations, values = factor_table(tunables["sky"]["elevationFactors"])
    return float(np.interp(max(elevation_deg, 0.0), elevations, values))


def twilight_factor(elevation_deg: float, tunables: dict) -> float:
    """t: 1 at e >= 0, log-linear between the rows of `sky.twilightFactors` below 0, held at the lowest row. The table
    must end at its row "0", which is 1 (a ratio to the value at 0 degrees), or the sky would step at the horizon."""
    if elevation_deg >= 0:
        return 1.0
    elevations, values = factor_table(tunables["sky"]["twilightFactors"])
    if elevations[-1] != 0 or values[-1] != 1:
        raise ValueError("sky.twilightFactors must end at the row '0' with the value 1 (the ratio to the value at 0 degrees)")
    return float(np.exp(np.interp(elevation_deg, elevations, np.log(values))))


def sky_factor(elevation_deg: float, tunables: dict) -> float:
    """The sky's light by day: k(max(e, 0)) x t(e)."""
    return elevation_factor(elevation_deg, tunables) * twilight_factor(elevation_deg, tunables)


def paint_factor(elevation_deg: float, tunables: dict) -> float:
    """The painted sky's factor: t(e), 1 above the horizon (the picture already carries k)."""
    return twilight_factor(elevation_deg, tunables)
