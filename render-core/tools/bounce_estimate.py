# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Test utility, not product code: an estimate of the test room's floor irradiance made without LuxCore (BL-115), the
reference LuxCore's bounced light is checked against.

    from bounce_room import Room
    from bounce_estimate import analytic_ceiling_ratio, estimate
    analytic_ceiling_ratio(Room())                                  # under / open, the ceiling lighting's direct light
    estimate(Room(), "bounce", depth=None, paths=200_000, seed=1)  # {"under", "open", "ratio", "ratioSE", ...}

The room is `bounce_room`'s, modelled as it builds it (`bounce_room.make_room`): the room's box (floor, ceiling, walls),
the table top (a closed box `TABLE_THICKNESS_M` thick under `Room.top`'s height; `Room.top` None: no table) and, in the
`bounce` lighting only, the ledge box and the cove quad. Every surface is a two-sided Lambertian reflector of the
reflectance LuxCore receives: in `ceiling` the floor is `CEILING_FLOOR_ALBEDO` and the rest black, in `bounce` all are
`Room.reflectance`. The emitter, of radiance 1, emits from one side only: the ceiling downward, or the cove upward.

Irradiance E (W/m2 per unit radiance) at a floor point is all the light reaching it, up to the depth cap; a uniform
emitter seen whole gives E = pi F, F its form factor.

`analytic_ceiling_ratio`: the ceiling lighting's direct light, the ceiling's form factor (corner rectangles, signed) less
the table's: the table box's central projection from the point onto the ceiling plane (the convex hull of its 8 corners'
projections; for a point under the top that is the underside's projection), clipped to the ceiling, by Lambert's contour
formula. Averaged over each probe square on a 5 x 5 grid of cell centres.

`estimate`: a path tracer vectorised over paths, float64. At each diffuse vertex the emitter is sampled (next-event
estimation, uniform over the emitter rectangle, a shadow ray); the next vertex is found by a cosine-weighted direction, and a
hit on the emitter adds no emission (it only reflects): the emitter's light is counted by next-event estimation alone, so
nothing is counted twice. `depth` counts diffuse vertices as LuxCore's `path.pathdepth.diffuse` does: depth 1 is the light
leaving the emitter straight onto the floor point, depth 2 adds one bounce. None: no cap, Russian roulette from the 8th
vertex on, survival = the reflectance of the surface hit. Each probe's points are uniform over its square.
"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bounce_room import CEILING_FLOOR_ALBEDO, LIGHTINGS, TABLE_THICKNESS_M, Room  # noqa: E402

BATCHES = 16  # the standard error of the ratio is the spread of the ratios of this many equal batches of paths
GRID = 5  # the analytic average's grid over a probe square, per side
ROULETTE_FROM = 8  # with no depth cap, Russian roulette decides whether a path goes on past this many vertices
EPS = 1e-9  # metres: a ray leaves its surface this far along the normal, and hits nearer than this are ignored


# --- the analytic form factor ------------------------------------------------------------------------------------------

def _corner(a: float, b: float) -> float:
    """The form factor from a floor point to a parallel rectangle with sides a, b (over its height) and a corner straight
    above the point; 1/4 for an infinite quadrant."""
    sa, sb = math.sqrt(1 + a * a), math.sqrt(1 + b * b)
    return (a / sa * math.atan(b / sa) + b / sb * math.atan(a / sb)) / (2 * math.pi)


def _rectangle_form_factor(point, lo, hi, height: float) -> float:
    """A floor point's form factor to the rectangle lo..hi of a parallel plane `height` above: the signed sum of the four
    corner rectangles."""
    total = 0.0
    for x, sx in ((hi[0], 1), (lo[0], -1)):
        for y, sy in ((hi[1], 1), (lo[1], -1)):
            dx, dy = x - point[0], y - point[1]
            total += sx * sy * math.copysign(1, dx) * math.copysign(1, dy) * _corner(abs(dx) / height, abs(dy) / height)
    return total


def polygon_form_factor(point, polygon, height: float) -> float:
    """A floor point's (normal +Z) form factor to a simple polygon (x, y vertices, either order) on the plane `height`
    above: Lambert's contour formula, F = |sum gamma_i (n . unit(R_i x R_i+1))| / 2 pi."""
    if len(polygon) < 3:
        return 0.0
    r = np.array([(x - point[0], y - point[1], height) for x, y in polygon], dtype=np.float64)
    total = 0.0
    for i in range(len(r)):
        a, b = r[i], r[(i + 1) % len(r)]
        cross = np.cross(a, b)
        norm = np.linalg.norm(cross)
        if norm == 0:
            continue
        gamma = math.atan2(norm, float(a @ b))
        total += gamma * cross[2] / norm
    return abs(total) / (2 * math.pi)


def _hull(points):
    """The convex hull of 2-D points, counter-clockwise (monotone chain)."""
    pts = sorted(set(points))

    def turn(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and turn(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and turn(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def _clip(polygon, lo, hi):
    """Sutherland-Hodgman: the polygon clipped to the rectangle lo..hi."""
    for axis, bound, keep_below in ((0, lo[0], False), (0, hi[0], True), (1, lo[1], False), (1, hi[1], True)):
        inside = (lambda p: p[axis] <= bound) if keep_below else (lambda p: p[axis] >= bound)
        out = []
        for i, cur in enumerate(polygon):
            prev = polygon[i - 1]
            if inside(cur) != inside(prev):
                t = (bound - prev[axis]) / (cur[axis] - prev[axis])
                out.append(tuple(prev[k] + t * (cur[k] - prev[k]) for k in range(2)))
            if inside(cur):
                out.append(cur)
        polygon = out
        if not polygon:
            break
    return polygon


def ceiling_form_factor(room: Room, point) -> float:
    """The form factor from the floor point (x, y) to the part of the ceiling it sees past the table."""
    width, depth, height = room.size
    total = _rectangle_form_factor(point, (0.0, 0.0), (width, depth), height)
    if room.top is None:
        return total
    (x0, y0), (x1, y1), top = room.top
    projected = []
    for z in (top - TABLE_THICKNESS_M, top):
        scale = height / z
        projected += [(point[0] + (x - point[0]) * scale, point[1] + (y - point[1]) * scale)
                      for x in (x0, x1) for y in (y0, y1)]
    shadow = _clip(_hull(projected), (0.0, 0.0), (width, depth))
    return total - polygon_form_factor(point, shadow, height)


def _grid_mean(room: Room, centre) -> float:
    offsets = (np.arange(GRID) + 0.5) / GRID * room.probe - room.probe / 2
    return float(np.mean([ceiling_form_factor(room, (centre[0] + dx, centre[1] + dy)) for dx in offsets
                          for dy in offsets]))


def analytic_ceiling_ratio(room: Room) -> float:
    """Under over open: each probe's direct irradiance from a uniform Lambertian ceiling, the table's shadow subtracted,
    averaged over the probe square on a 5 x 5 grid."""
    return _grid_mean(room, room.under) / _grid_mean(room, room.open)


# --- the path tracer ---------------------------------------------------------------------------------------------------

class _Scene:
    """The room's boxes and quads in the lighting's materials; the emitter rectangle."""

    def __init__(self, room: Room, lighting: str):
        if lighting not in LIGHTINGS:
            raise ValueError(f"unknown lighting {lighting!r}, not one of {LIGHTINGS}")
        self.size = np.asarray(room.size, dtype=np.float64)
        ceiling_light = lighting == "ceiling"
        surface = 0.0 if ceiling_light else room.reflectance
        self.floor_rho = CEILING_FLOOR_ALBEDO if ceiling_light else room.reflectance
        self.room_rho = surface  # walls and ceiling
        self.boxes = []  # (lo, hi, reflectance): closed boxes, the table and the ledge
        self.quads = []  # (z, (x0, y0), (x1, y1), reflectance): horizontal two-sided quads, the cove
        if room.top is not None:
            (x0, y0), (x1, y1), top = room.top
            self.boxes.append((np.array([x0, y0, top - TABLE_THICKNESS_M]), np.array([x1, y1, top]), surface))
        if ceiling_light:
            self.emitter = ((0.0, 0.0), (room.size[0], room.size[1]), room.size[2], -1.0)
        else:
            (bx0, by0), (bx1, by1), bz0, bz1 = room.ledge
            self.boxes.append((np.array([bx0, by0, bz0]), np.array([bx1, by1, bz1]), surface))
            (lx0, ly0), (lx1, ly1), cove_z = room.cove
            self.quads.append((cove_z, (lx0, ly0), (lx1, ly1), surface))
            self.emitter = ((lx0, ly0), (lx1, ly1), cove_z, 1.0)  # lo, hi, z, the side it emits to (+Z)
        (ex0, ey0), (ex1, ey1), _, _ = self.emitter
        self.emitter_area = (ex1 - ex0) * (ey1 - ey0)

    @staticmethod
    def _slab(o, d, lo, hi):
        """Entry distance into the box lo..hi (inf for a miss) and the entry axis."""
        with np.errstate(divide="ignore", invalid="ignore"):
            inv = 1.0 / d
            t1, t2 = (lo - o) * inv, (hi - o) * inv
        near, far = np.minimum(t1, t2), np.maximum(t1, t2)
        near = np.where(np.isnan(near), -np.inf, near)
        far = np.where(np.isnan(far), np.inf, far)
        t_near, axis = near.max(axis=1), near.argmax(axis=1)
        t_far = far.min(axis=1)
        hit = (t_far >= t_near) & (t_near > EPS)
        return np.where(hit, t_near, np.inf), axis

    @staticmethod
    def _quad(o, d, z, lo, hi):
        with np.errstate(divide="ignore", invalid="ignore"):
            t = (z - o[:, 2]) / d[:, 2]
        x, y = o[:, 0] + t * d[:, 0], o[:, 1] + t * d[:, 1]
        hit = (t > EPS) & (x >= lo[0]) & (x <= hi[0]) & (y >= lo[1]) & (y <= hi[1])
        return np.where(hit, t, np.inf)

    def hit(self, o, d):
        """The nearest surface along each ray (all rays start inside the room): distance, the normal facing the ray's
        origin, the reflectance."""
        n = len(o)
        with np.errstate(divide="ignore", invalid="ignore"):
            exits = np.where(d > 0, (self.size - o) / d, np.where(d < 0, -o / d, np.inf))
        t, axis = exits.min(axis=1), exits.argmin(axis=1)
        rows = np.arange(n)
        is_floor = (axis == 2) & (d[:, 2] < 0)
        rho = np.where(is_floor, self.floor_rho, self.room_rho)
        normal = np.zeros((n, 3))
        normal[rows, axis] = -np.sign(d[rows, axis])
        for lo, hi, box_rho in self.boxes:
            tb, box_axis = self._slab(o, d, lo, hi)
            closer = tb < t
            if closer.any():
                t = np.where(closer, tb, t)
                rho = np.where(closer, box_rho, rho)
                normal[closer] = 0
                normal[rows[closer], box_axis[closer]] = -np.sign(d[rows[closer], box_axis[closer]])
        for z, lo, hi, quad_rho in self.quads:
            tq = self._quad(o, d, z, lo, hi)
            closer = tq < t
            if closer.any():
                t = np.where(closer, tq, t)
                rho = np.where(closer, quad_rho, rho)
                normal[closer] = 0
                normal[closer, 2] = -np.sign(d[closer, 2])
        return t, normal, rho

    def blocked(self, o, d):
        """Whether the segment o .. o + d meets the table or the ledge (the cove never shades its own light: a point
        that sees its emitting side is above its plane)."""
        out = np.zeros(len(o), dtype=bool)
        for lo, hi, _ in self.boxes:
            tb, _ = self._slab(o, d, lo, hi)
            out |= tb < 1.0
        return out

    def next_event(self, x, normal, rng):
        """One sample of the irradiance the emitter (radiance 1) sends straight to each point x with its normal."""
        (ex0, ey0), (ex1, ey1), ez, side = self.emitter
        n = len(x)
        y = np.column_stack([rng.uniform(ex0, ex1, n), rng.uniform(ey0, ey1, n), np.full(n, ez)])
        w = y - x
        r2 = np.einsum("ij,ij->i", w, w)
        r = np.sqrt(r2)
        cos_x = np.einsum("ij,ij->i", w, normal) / r
        cos_e = -side * w[:, 2] / r
        value = np.where((cos_x > 0) & (cos_e > 0), cos_x * cos_e / r2 * self.emitter_area, 0.0)
        live = value > 0
        if live.any():
            origin = x[live] + EPS * normal[live]
            blocked = self.blocked(origin, y[live] - origin)
            value[np.flatnonzero(live)[blocked]] = 0.0
        return value


def _cosine_directions(normal, rng):
    """Cosine-weighted directions about each (unit, axis-aligned or not) normal."""
    n = len(normal)
    u1, u2 = rng.random(n), rng.random(n)
    radius, phi = np.sqrt(u1), 2 * math.pi * u2
    local = np.column_stack([radius * np.cos(phi), radius * np.sin(phi), np.sqrt(np.maximum(0.0, 1 - u1))])
    # an orthonormal basis about each normal (Duff et al. 2017)
    sign = np.where(normal[:, 2] >= 0, 1.0, -1.0)
    a = -1.0 / (sign + normal[:, 2])
    b = normal[:, 0] * normal[:, 1] * a
    t = np.column_stack([1 + sign * normal[:, 0] ** 2 * a, sign * b, -sign * normal[:, 0]])
    s = np.column_stack([b, sign + normal[:, 1] ** 2 * a, -normal[:, 1]])
    return local[:, :1] * t + local[:, 1:2] * s + local[:, 2:] * normal


def _irradiance(scene: _Scene, centre, side: float, depth, paths: int, rng) -> np.ndarray:
    """One irradiance sample per path at a uniform point of the probe square about `centre`."""
    total = np.zeros(paths)
    x = np.column_stack([centre[0] + (rng.random(paths) - 0.5) * side, centre[1] + (rng.random(paths) - 0.5) * side,
                         np.zeros(paths)])
    normal = np.tile([0.0, 0.0, 1.0], (paths, 1))
    weight = np.ones(paths)
    index = np.arange(paths)
    vertex = 1
    while index.size:
        total[index] += weight * scene.next_event(x, normal, rng)
        if depth is not None and vertex >= depth:
            break
        d = _cosine_directions(normal, rng)
        origin = x + EPS * normal
        t, normal, rho = scene.hit(origin, d)
        x = origin + t[:, None] * d
        if depth is None and vertex >= ROULETTE_FROM:
            keep = rng.random(len(rho)) < rho  # survival = reflectance, so the weight stays as it is
        else:
            weight = weight * rho
            keep = weight > 0
        index, x, normal, weight = index[keep], x[keep], normal[keep], weight[keep]
        vertex += 1
    return total


def estimate(room: Room, lighting: str, *, depth: int | None, paths: int, seed: int) -> dict:
    """The floor irradiance (emitter radiance 1) under the table and in the open, `paths` paths per probe, and their ratio
    with its standard error from `BATCHES` batches."""
    if depth is not None and depth < 1:
        raise ValueError(f"depth {depth} is not 1 or more, nor None")
    if paths < BATCHES:
        raise ValueError(f"paths {paths} fewer than the {BATCHES} batches")
    rng = np.random.default_rng(seed)
    scene = _Scene(room, lighting)
    samples = {name: _irradiance(scene, centre, room.probe, depth, paths, rng)
               for name, centre in (("under", room.under), ("open", room.open))}
    under, open_ = float(samples["under"].mean()), float(samples["open"].mean())
    batch_u = np.array([b.mean() for b in np.array_split(samples["under"], BATCHES)])
    batch_o = np.array([b.mean() for b in np.array_split(samples["open"], BATCHES)])
    if open_ > 0 and (batch_o > 0).all():
        ratio = under / open_
        ratio_se = float(np.std(batch_u / batch_o, ddof=1) / math.sqrt(BATCHES))
    else:
        ratio = ratio_se = float("nan")
    return {"under": under, "open": open_, "ratio": ratio, "ratioSE": ratio_se, "paths": paths, "depth": depth}
