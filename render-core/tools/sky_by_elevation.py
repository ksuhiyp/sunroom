# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""LuxCore's own sky by sun elevation (AC-12-3, TH-11; design §6.5): k(e) = Y(e) / Y(45 deg), the rows of
`sky.elevationFactors` in `config/tunables.json`.

    render-core/.venv/bin/python render-core/tools/sky_by_elevation.py [--turbidity 6] [--rows SPEC] [--samples 512]
        [--seed N] [--check]

Per row, a scene of a white matte plane (kd 1) seen from 1 m above, lit by `sky2` alone (no sun light) at the sun
elevation, rendered by PATHCPU (pathdepth 2: the sky's direct light on the plane; WSL CPU, no GPU needed). Y is the Rec. 709
luminance of the mean linear colour of the film; k is Y over the same at 45 degrees. `--turbidity` is `sky2`'s (6, the one
the exporter wrote until plugin 0.4.2 and `sky.elevationFactors` was measured at; since 0.4.3 it writes `sky.sunTurbidity`, 2.8); `--rows` a comma-separated list of elevations in degrees (default: DEFAULT_ROWS);
`--samples` the samples per pixel; `--seed` LuxCore's `renderengine.seed` (the noise check renders again at another).

Prints one JSON object: `{"turbidity": 6, "samples": 512, "seed": 1, "elevationFactors": {"0": k, ..., "90": k},
"check": [...]}`, factors to 4 significant digits (the value `tunables.json` holds); `check` is empty without `--check`.
`--check` also renders every midpoint between two rows and compares the measurement with the straight line between the
two printed rows: one entry per midpoint (`between`, `elevation`, `measured`, `interpolated`, `error`: the relative miss),
and the exit code is 1 when any miss is above `MIDPOINT_TOLERANCE` (1 %, the bar of design §6.5), 0 otherwise. One
interval is exempt, and marked `"exempt"` in its entry: the first, when it ends within `HORIZON_CUSP_DEG` of the horizon.
LuxCore's sky has a cusp there: Y is 0.0835 of the 45 degree sky at exactly 0 degrees (and below), 0.0861 at a millionth of
a degree, 0.0952 at a thousandth, 0.1000 at 0.01 and 0.0963 at 0.2, so no straight line from the row at 0 is within 1 %
(the miss is 8.7 % at its midpoint), and a row close enough to 0 to be within 1 % would make the table a step that
`sky_factors` could not interpolate continuously. A render takes under a second: the default rows with `--check` take
about 10 seconds.
"""
import argparse
import json
import math
import os
import sys
import time

# Rows chosen by this tool's own midpoint check (measured 27 Nov 2026; every midpoint within 0.45 %, past the horizon cusp).
DEFAULT_ROWS = (0, 0.1, 0.2, 0.3, 0.5, 0.75, 1, 2, 3, 4, 5, 6, 7.5, 10, 12.5, 15, 20, 25, 30, 35, 40, 45, 50, 60, 70, 80, 85, 90)
MIDPOINT_TOLERANCE = 0.01
HORIZON_CUSP_DEG = 0.25  # the first interval, from the horizon to a row at or below this, is not held to the tolerance
REFERENCE_ELEVATION_DEG = 45.0
DEFAULT_TURBIDITY = 6.0
DEFAULT_SAMPLES = 512
DEFAULT_SEED = 1
PLANE_HALF_SIDE_M = 1000.0
FILM_SIDE = 16
REC709 = (0.2126, 0.7152, 0.0722)


def parse_rows(spec: str) -> list[float]:
    """`"0,0.5,45"` -> [0.0, 0.5, 45.0], sorted; elevations are degrees in [0, 90]; at least two, no repeats."""
    try:
        rows = sorted(float(part) for part in spec.split(",") if part.strip())
    except ValueError as error:
        raise ValueError(f"--rows takes comma-separated numbers: {error}") from None
    if len(rows) < 2 or len(set(rows)) != len(rows) or rows[0] < 0 or rows[-1] > 90:
        raise ValueError(f"--rows needs two or more different elevations between 0 and 90 degrees, got {spec!r}")
    return rows


def key(elevation_deg: float) -> str:
    """The table key of an elevation: a decimal string with no trailing zeros ("0", "0.5", "7.5", "45")."""
    return f"{elevation_deg:g}"


def significant(value: float, digits: int = 4) -> float:
    return float(f"{value:.{digits}g}")


def midpoint_check(rows: list[float], factors: list[float], measure) -> list[dict]:
    """For each pair of neighbouring rows, `measure(midpoint)` against the straight line between the two rows' factors."""
    entries = []
    for (e0, e1), (k0, k1) in zip(zip(rows, rows[1:]), zip(factors, factors[1:])):
        middle = (e0 + e1) / 2
        measured, interpolated = measure(middle), (k0 + k1) / 2
        entry = {"between": [key(e0), key(e1)], "elevation": key(middle), "measured": significant(measured),
                 "interpolated": significant(interpolated), "error": round(abs(interpolated - measured) / measured, 5)}
        if e0 == 0 and e1 <= HORIZON_CUSP_DEG:
            entry["exempt"] = "horizon cusp"
        entries.append(entry)
    return entries


def luminance(pyluxcore, elevation_deg: float, turbidity: float, samples: int, seed: int) -> float:
    """Y of a white plane under sky2 alone at `elevation_deg` (the sun direction, +X at 0 degrees, +Z at 90)."""
    import numpy as np
    e = math.radians(elevation_deg)
    direction = [math.cos(e), 0.0, math.sin(e)]
    s = PLANE_HALF_SIDE_M
    scene = pyluxcore.Scene()
    scene.DefineMesh("plane", [(-s, -s, 0), (s, -s, 0), (s, s, 0), (-s, s, 0)], [(0, 1, 2), (0, 2, 3)], None, None, None, None)
    p = pyluxcore.Properties()
    for name, value in {
        "scene.camera.type": "perspective", "scene.camera.lookat.orig": [0.0, 0.0, 1.0],
        "scene.camera.lookat.target": [0.0, 0.0, 0.0], "scene.camera.up": [0.0, 1.0, 0.0],
        "scene.camera.fieldofview": 10.0, "scene.materials.white.type": "matte", "scene.materials.white.kd": [1.0, 1.0, 1.0],
        "scene.objects.plane.shape": "plane", "scene.objects.plane.material": "white",
        "scene.lights.sky.type": "sky2", "scene.lights.sky.dir": direction, "scene.lights.sky.turbidity": float(turbidity),
    }.items():
        p.Set(pyluxcore.Property(name, value))
    scene.Parse(p)
    c = pyluxcore.Properties()
    for name, value in {"renderengine.type": "PATHCPU", "renderengine.seed": seed, "sampler.type": "SOBOL",
                        "film.width": FILM_SIDE, "film.height": FILM_SIDE, "film.outputs.0.type": "RGB",
                        "film.outputs.0.filename": "sky_by_elevation.exr", "batch.haltspp": samples,
                        "path.pathdepth.total": 2}.items():
        c.Set(pyluxcore.Property(name, value))
    session = pyluxcore.RenderSession(pyluxcore.RenderConfig(c, scene))
    session.Start()
    while not session.HasDone():
        time.sleep(0.05)
        session.UpdateStats()
    session.Stop()
    buffer = np.zeros((FILM_SIDE, FILM_SIDE, 3), dtype=np.float32)
    session.GetFilm().GetOutputFloat(pyluxcore.FilmOutputType.RGB, buffer)
    rgb = buffer.reshape(-1, 3).mean(axis=0)
    return float(sum(w * float(v) for w, v in zip(REC709, rgb)))


def run(rows: list[float], turbidity: float, samples: int, seed: int, check: bool) -> tuple[dict, bool]:
    import pyluxcore
    pyluxcore.Init(lambda message: None)

    measured = {}  # an elevation is rendered once: the reference row is exactly 1, not 0.9998 from a second render

    def y(elevation_deg: float) -> float:
        if elevation_deg not in measured:
            measured[elevation_deg] = luminance(pyluxcore, elevation_deg, turbidity, samples, seed)
            print(f"sky_by_elevation: {elevation_deg:g} deg Y {measured[elevation_deg]:.6g}", file=sys.stderr, flush=True)
        return measured[elevation_deg]

    reference = y(REFERENCE_ELEVATION_DEG)
    factors = [significant(y(e) / reference) for e in rows]
    entries = midpoint_check(rows, factors, lambda e: y(e) / reference) if check else []
    result = {"turbidity": turbidity, "samples": samples, "seed": seed,
              "elevationFactors": {key(e): k for e, k in zip(rows, factors)}, "check": entries}
    return result, all(entry["error"] <= MIDPOINT_TOLERANCE for entry in entries if "exempt" not in entry)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="LuxCore's sky2 by sun elevation: k(e) = Y(e) / Y(45 deg).")
    parser.add_argument("--turbidity", type=float, default=DEFAULT_TURBIDITY)
    parser.add_argument("--rows", default=",".join(key(e) for e in DEFAULT_ROWS),
                        help="comma-separated elevations in degrees (default: %(default)s)")
    parser.add_argument("--samples", type=int, default=DEFAULT_SAMPLES)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--check", action="store_true",
                        help="also measure every midpoint; exit 1 above 1 %% (the first interval, at the horizon cusp, is exempt)")
    args = parser.parse_args(argv)
    try:
        rows = parse_rows(args.rows)
    except ValueError as error:
        parser.error(str(error))
    result, ok = run(rows, args.turbidity, args.samples, args.seed, args.check)
    print(json.dumps(result, indent=1))
    return 0 if ok else 1


if __name__ == "__main__":
    code = main()
    # pyluxcore 2.10.1 segfaults when Python shuts down after `Init` (even with nothing rendered), turning exit 0 into 139:
    # end the process here, as the renderer's own `exit_process` does (protocol.py).
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)
