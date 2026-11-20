# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Planar polygons, for the ceiling lights (contract section 8, T3): a room's outline, `lights.area[].polygon`, as
triangles LuxCore can emit from. NumPy only.

A polygon is an (N, 3) array of points in one plane, its first point not repeated, wound either way. Its normal is
Newell's (the sum of its edges' cross products, twice its area long), which points the way the polygon winds round
counter-clockwise. `triangulate` clips ears in the polygon's own plane, so a concave outline (an L or U shaped room)
works, and gives the triangles the polygon's winding: each faces the polygon's normal.
"""
import numpy as np

# A corner whose triangle has less area than this fraction of the polygon's square extent is a straight one
_FLAT = 1e-12


def normal(points) -> np.ndarray:
    """Newell's normal of the polygon: perpendicular to its plane, on the side it winds counter-clockwise round, twice
    its area long."""
    p = np.asarray(points, dtype=np.float64)
    q = np.roll(p, -1, axis=0)
    return np.array([np.sum((p[:, 1] - q[:, 1]) * (p[:, 2] + q[:, 2])),
                     np.sum((p[:, 2] - q[:, 2]) * (p[:, 0] + q[:, 0])),
                     np.sum((p[:, 0] - q[:, 0]) * (p[:, 1] + q[:, 1]))])


def area(points) -> float:
    """The polygon's area, in the square of its unit, whichever way it winds."""
    return 0.5 * float(np.linalg.norm(normal(points)))


def triangulate(points) -> np.ndarray:
    """(M, 3) indices into `points`, the triangles of a simple planar polygon by ear clipping, each wound as the polygon
    is (M is N - 2 when no corner is straight). Straight corners (on a straight edge, or a spike back along an edge) are
    clipped without a triangle; a polygon of no area has none.

    The polygon must be simple (its edges meet only at its corners), as the exporter's outlines are: each is one closed
    outline of a `java.awt.geom.Area`. For any other (an outline that crosses or touches itself) the clipping can run out
    of ears; it then clips its most convex corner anyway, so it always ends, but the triangles are unspecified: they may
    overlap, or leave part of the polygon uncovered."""
    p = np.asarray(points, dtype=np.float64)
    n = normal(p)
    length = np.linalg.norm(n)
    if len(p) < 3 or length == 0:
        return np.zeros((0, 3), dtype=np.int64)
    xy = _in_plane(p, n / length)  # counter-clockwise, as the polygon winds round its own normal
    flat = _FLAT * float(np.ptp(xy, axis=0).max()) ** 2
    remaining = list(range(len(p)))
    triangles = []
    while len(remaining) > 3:
        ear = _find_ear(xy, remaining, flat)
        if ear is None:  # no ear left (a polygon that is not simple): clip the most convex corner, result unspecified
            ear = max(range(len(remaining)), key=lambda i: _cross(xy, *_corner(remaining, i)))
        a, b, c = _corner(remaining, ear)
        if _cross(xy, a, b, c) > flat:
            triangles.append((a, b, c))
        del remaining[ear]
    if _cross(xy, *remaining) > flat:
        triangles.append(tuple(remaining))
    return np.array(triangles, dtype=np.int64).reshape(-1, 3)


def _in_plane(p: np.ndarray, unit_normal: np.ndarray) -> np.ndarray:
    """The points in 2-D axes (u, v) of their plane with u x v = the normal, so the polygon is counter-clockwise."""
    helper = np.eye(3)[int(np.argmin(np.abs(unit_normal)))]  # the axis least along the normal
    u = np.cross(helper, unit_normal)
    u /= np.linalg.norm(u)
    v = np.cross(unit_normal, u)
    return np.stack([p @ u, p @ v], axis=1)


def _corner(remaining: list[int], i: int) -> tuple[int, int, int]:
    return remaining[i - 1], remaining[i], remaining[(i + 1) % len(remaining)]


def _cross(xy: np.ndarray, a: int, b: int, c: int) -> float:
    """Twice the signed area of triangle (a, b, c): positive when it turns left (a convex corner at b)."""
    ab, ac = xy[b] - xy[a], xy[c] - xy[a]
    return float(ab[0] * ac[1] - ab[1] * ac[0])


def _find_ear(xy: np.ndarray, remaining: list[int], flat: float) -> int | None:
    """The position in `remaining` of a corner to clip: a straight corner, else a convex one whose triangle holds no
    other remaining point (on its edges included, a point at one of its own corners excluded)."""
    for i in range(len(remaining)):
        a, b, c = _corner(remaining, i)
        turn = _cross(xy, a, b, c)
        if abs(turn) <= flat:
            return i  # straight: no area to lose
        if turn < 0:
            continue  # reflex
        others = np.array([k for k in remaining if k not in (a, b, c)], dtype=np.int64)
        if len(others) == 0:
            return i
        q = xy[others]
        q = q[~(np.all(q == xy[a], axis=1) | np.all(q == xy[b], axis=1) | np.all(q == xy[c], axis=1))]
        if not np.any(_inside(xy[a], xy[b], xy[c], q, flat)):
            return i
    return None


def _inside(a, b, c, q: np.ndarray, flat: float) -> np.ndarray:
    """Whether each point of q lies in the counter-clockwise triangle (a, b, c), its edges included."""
    def side(p0, p1):
        return (p1[0] - p0[0]) * (q[:, 1] - p0[1]) - (p1[1] - p0[1]) * (q[:, 0] - p0[0])
    return (side(a, b) >= -flat) & (side(b, c) >= -flat) & (side(c, a) >= -flat)
