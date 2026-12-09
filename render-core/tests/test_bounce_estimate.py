# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""tools/bounce_estimate.py (BL-115): the independent estimate of the floor's irradiance under the test room's table and in
the open, without LuxCore. The analytic form factor agrees with the closed form; the path tracer at depth 1 agrees with the
analytic value; it is seed-stable; and with no table, two probes mirrored about the cove read the same."""
import dataclasses
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import bounce_estimate  # noqa: E402
from bounce_room import Room  # noqa: E402

ROOM = Room()
NO_TABLE = dataclasses.replace(ROOM, top=None)


def corner_form_factor(a: float, b: float) -> float:
    """A floor point's form factor to a parallel rectangle a x b (in units of its height) with a corner straight above."""
    return (1 / (2 * math.pi)) * (a / math.sqrt(1 + a * a) * math.atan(b / math.sqrt(1 + a * a))
                                  + b / math.sqrt(1 + b * b) * math.atan(a / math.sqrt(1 + b * b)))


def closed_form_ceiling(x: float, y: float) -> float:
    """The form factor from (x, y, 0) to the whole 4 x 4 ceiling 2.6 m up: four corner rectangles."""
    h = ROOM.size[2]
    return sum(corner_form_factor(dx / h, dy / h) for dx in (x, ROOM.size[0] - x) for dy in (y, ROOM.size[1] - y))


def grid_mean(centre) -> float:
    offsets = (np.arange(5) + 0.5) / 5 * ROOM.probe - ROOM.probe / 2
    return float(np.mean([closed_form_ceiling(centre[0] + dx, centre[1] + dy) for dx in offsets for dy in offsets]))


def test_analytic_open_ceiling_matches_the_closed_form():
    h = ROOM.size[2]
    a = b = 2 / h
    centre = (2 / math.pi) * (a / math.sqrt(1 + a * a) * math.atan(b / math.sqrt(1 + a * a))
                              + b / math.sqrt(1 + b * b) * math.atan(a / math.sqrt(1 + b * b)))
    assert math.isclose(bounce_estimate.ceiling_form_factor(NO_TABLE, (2.0, 2.0)), centre, rel_tol=1e-12)
    # an infinite ceiling: the prefactor's limit
    assert math.isclose(4 * corner_form_factor(1e9, 1e9), 1.0, rel_tol=1e-6)
    expected = grid_mean(ROOM.under) / grid_mean(ROOM.open)
    assert math.isclose(bounce_estimate.analytic_ceiling_ratio(NO_TABLE), expected, rel_tol=1e-12)


def test_polygon_form_factor_matches_the_corner_formula():
    h = ROOM.size[2]
    point = (1.3, 0.7)
    rect = (0.2, 0.4, 2.9, 3.1)
    corners = [(rect[0], rect[1]), (rect[2], rect[1]), (rect[2], rect[3]), (rect[0], rect[3])]
    signed = 0.0
    for x, sx in ((rect[2], 1), (rect[0], -1)):
        for y, sy in ((rect[3], 1), (rect[1], -1)):
            dx, dy = x - point[0], y - point[1]
            signed += sx * sy * math.copysign(1, dx) * math.copysign(1, dy) * corner_form_factor(abs(dx) / h, abs(dy) / h)
    assert math.isclose(bounce_estimate.polygon_form_factor(point, corners, h), signed, rel_tol=1e-10)


def test_the_table_shades_both_probes_analytically():
    """The open probe sees part of the table too (its projection reaches the ceiling's west edge), so neither probe's form
    factor is the bare ceiling's."""
    for centre in (ROOM.under, ROOM.open):
        assert bounce_estimate.ceiling_form_factor(ROOM, centre) < bounce_estimate.ceiling_form_factor(NO_TABLE, centre)


def test_depth_one_is_the_analytic_direct_light():
    result = bounce_estimate.estimate(ROOM, "ceiling", depth=1, paths=200_000, seed=1)
    analytic = bounce_estimate.analytic_ceiling_ratio(ROOM)
    assert abs(result["ratio"] - analytic) < 3 * result["ratioSE"], (result, analytic)
    assert result["paths"] == 200_000 and result["depth"] == 1


def test_depth_one_irradiance_is_pi_times_the_form_factor():
    """Radiance 1 from the ceiling: E = pi F, in absolute terms, not only the ratio."""
    result = bounce_estimate.estimate(NO_TABLE, "ceiling", depth=1, paths=64_000, seed=3)
    assert math.isclose(result["open"], math.pi * grid_mean(ROOM.open), rel_tol=0.01)


def test_estimate_is_seed_stable():
    one = bounce_estimate.estimate(ROOM, "bounce", depth=4, paths=32_000, seed=1)
    two = bounce_estimate.estimate(ROOM, "bounce", depth=4, paths=32_000, seed=2)
    assert abs(one["ratio"] - two["ratio"]) < 3 * math.hypot(one["ratioSE"], two["ratioSE"]), (one, two)


def test_bounce_without_table_is_even():
    """Coordinator ruling R4: probes mirrored about the cove's centre (x 2.0 -/+ 0.6, y 2), the table removed."""
    room = dataclasses.replace(NO_TABLE, under=(1.4, 2.0), open=(2.6, 2.0))
    result = bounce_estimate.estimate(room, "bounce", depth=None, paths=48_000, seed=5)
    assert abs(result["ratio"] - 1.0) < 3 * result["ratioSE"], result


def test_bounce_depth_one_has_no_direct_light():
    """The ledge and the cove's upward face keep the cove's light off the floor: depth 1 is dark."""
    result = bounce_estimate.estimate(ROOM, "bounce", depth=1, paths=1_600, seed=1)
    assert result["under"] == 0 and result["open"] == 0


def emitter_hits_only(room, lighting, depth, paths, seed, centre):
    """The irradiance at the probe by a tracer with no next-event estimation: light counts only when a cosine-sampled ray
    hits the emitter's emitting side (E = pi x the mean radiance seen). Unbiased, independent of the shadow rays."""
    rng = np.random.default_rng(seed)
    scene = bounce_estimate._Scene(room, lighting)
    (ex0, ey0), (ex1, ey1), ez, side = scene.emitter
    x = np.column_stack([centre[0] + (rng.random(paths) - 0.5) * room.probe,
                         centre[1] + (rng.random(paths) - 0.5) * room.probe, np.zeros(paths)])
    normal, weight, total, index = np.tile([0.0, 0.0, 1.0], (paths, 1)), np.ones(paths), np.zeros(paths), np.arange(paths)
    for _ in range(depth):
        d = bounce_estimate._cosine_directions(normal, rng)
        origin = x + bounce_estimate.EPS * normal
        t, normal, rho = scene.hit(origin, d)
        x = origin + t[:, None] * d
        on = ((np.abs(x[:, 2] - ez) < 1e-9) & (x[:, 0] >= ex0) & (x[:, 0] <= ex1) & (x[:, 1] >= ey0) & (x[:, 1] <= ey1)
              & (side * d[:, 2] < 0))
        total[index] += weight * math.pi * on
        weight = weight * rho
        keep = weight > 0
        index, x, normal, weight = index[keep], x[keep], normal[keep], weight[keep]
    return total


def test_next_event_estimation_counts_each_path_once():
    """Next-event estimation and an emitter-hits-only tracer agree in the bounce room: no light counted twice or lost."""
    brute = emitter_hits_only(ROOM, "bounce", 3, 600_000, 9, ROOM.open)
    nee = bounce_estimate._irradiance(bounce_estimate._Scene(ROOM, "bounce"), ROOM.open, ROOM.probe, 3, 64_000,
                                      np.random.default_rng(4))
    se = math.hypot(brute.std() / math.sqrt(len(brute)), nee.std() / math.sqrt(len(nee)))
    assert abs(brute.mean() - nee.mean()) < 3 * se, (brute.mean(), nee.mean(), se)
