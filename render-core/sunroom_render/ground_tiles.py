# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The ground cut into small tiles near the scene (renderer 0.10.3, BL-115, scene contract G3).

The contract's ground is a square 1E5 m across, its top 1 mm under the floor. The GPU's float32 triangle test is coarse by
about (a triangle's edge or its distance from the ray's origin) x 2^-23, which on a triangle 1E5 m across is 6 mm: a ray
at the floor can hit the ground a millimetre under it, and the floor's albedo and bounced light come out wrong (Plan 9
Task 4). Here the ground is re-meshed at load, keeping its top where the package has it and its outline as it is: it is cut
along a grid of lines (`grid_lines`), fine over the scene's box and doubling in ring after ring out to the ground's edge, so
that no triangle near the scene has an edge longer than `geometry.groundTile_m`.

The cuts are the same lines for every primitive of the ground (SH3D's ground is several: an outer frame, an inner piece
with holes under the rooms) and each crossing is worked out from the edge it lies on, ordered by its end points, never from
the triangle: two triangles that share an edge get the same new vertices on it, so the pieces meet without a crack (a
T-junction would let light through). The faces are cut in 3D by planes x = c and y = c, so a primitive that holds more
than a top face (the walls of a hole below ground) is cut alike and stays closed.
"""
import math
from bisect import bisect_left, bisect_right

import numpy as np

from .glb import Primitive


def scene_box(primitives, skip_nodes: frozenset[int]) -> tuple[np.ndarray, np.ndarray] | None:
    """The (low, high) corners, (x, y) in metres, of every primitive with triangles that is not of a node in `skip_nodes`
    (the ground's); None when there is none: nothing is near the ground."""
    low = np.full(2, np.inf)
    high = np.full(2, -np.inf)
    for prim in primitives:
        if len(prim.indices) and prim.node not in skip_nodes:
            for axis in (0, 1):  # a column at a time: a (N, 2) reduction over axis 0 is slow for millions of vertices
                column = prim.positions[:, axis]
                low[axis] = min(low[axis], float(column.min()))
                high[axis] = max(high[axis], float(column.max()))
    return None if low[0] == np.inf else (low, high)


def grid_lines(low: float, high: float, cell: float, reach_low: float, reach_high: float) -> np.ndarray:
    """The sorted cut lines on one axis: a line every `cell` metres, on the multiples of `cell`, over [`low`, `high`] and
    one cell beyond it each side (so the lines are exact in float32 whatever the cell, and the box has a margin), then rings
    outward that double: the next lines `cell`, 2 `cell`, 4 `cell`, ... apart, until a line is at or past `reach_low` and
    `reach_high` (the ground's extent)."""
    first = math.floor((low - cell) / cell) * cell
    last = math.ceil((high + cell) / cell) * cell
    lines = [first + i * cell for i in range(round((last - first) / cell) + 1)]
    width, edge = cell, first
    while edge > reach_low:
        edge -= width
        lines.insert(0, edge)
        width *= 2
    width, edge = cell, last
    while edge < reach_high:
        edge += width
        lines.append(edge)
        width *= 2
    return np.array(lines, dtype=np.float64)


def tile_ground(primitives: dict[int, Primitive], box: tuple[np.ndarray, np.ndarray], tile_m: float
                ) -> dict[int, Primitive]:
    """Each primitive of `primitives` (index -> primitive, all the ground's) cut as `tile` does, by the lines of one grid:
    cells of `tile_m` / 2 over `box` (the scene's), so that a cell's diagonal, the longest edge a triangle in it can have,
    is under `tile_m`. The same lines for all, over their joint extent."""
    cell = tile_m / 2
    reach = np.concatenate([prim.positions[:, :2] for prim in primitives.values()]).astype(np.float64)
    x_lines = grid_lines(box[0][0], box[1][0], cell, float(reach[:, 0].min()), float(reach[:, 0].max()))
    y_lines = grid_lines(box[0][1], box[1][1], cell, float(reach[:, 1].min()), float(reach[:, 1].max()))
    return {index: tile(prim, x_lines, y_lines) for index, prim in primitives.items()}


def tile(prim: Primitive, x_lines: np.ndarray, y_lines: np.ndarray) -> Primitive:
    """`prim` with its triangles cut along the lines x = `x_lines` and y = `y_lines` (sorted): the winding, the material and
    the node kept, positions, normals (renormalised where they were interpolated) and UVs of the new vertices those of the
    cut edge; vertices that are the same are one. A triangle that crosses no line comes out as it was. A piece the float32
    rounding collapses to an edge is dropped."""
    if len(prim.indices) == 0:
        return prim
    columns = [prim.positions]
    if prim.normals is not None:
        columns.append(prim.normals)
    if prim.uvs is not None:
        columns.append(prim.uvs)
    table = np.hstack(columns).astype(np.float64)
    has_normals = prim.normals is not None
    x_list, y_list = x_lines.tolist(), y_lines.tolist()
    triangles = []
    for face in prim.indices:
        for column in _cut(table[face], 0, x_list, has_normals):
            for cell in _cut(column, 1, y_list, has_normals):
                triangles.extend(_fan(cell))
    rows = np.array(triangles, dtype=np.float64).reshape(-1, 3, table.shape[1])
    flat = rows.reshape(-1, table.shape[1]).astype(np.float32)
    vertices, inverse = np.unique(flat, axis=0, return_inverse=True)
    indices = inverse.reshape(-1, 3)
    kept = (indices[:, 0] != indices[:, 1]) & (indices[:, 1] != indices[:, 2]) & (indices[:, 2] != indices[:, 0])
    used = np.unique(indices[kept])
    remap = np.zeros(len(vertices), dtype=np.int64)
    remap[used] = np.arange(len(used))
    vertices = vertices[used]
    offset = 3
    normals = uvs = None
    if prim.normals is not None:
        normals = np.ascontiguousarray(vertices[:, offset:offset + 3])
        offset += 3
    if prim.uvs is not None:
        uvs = np.ascontiguousarray(vertices[:, offset:offset + 2])
    return Primitive(np.ascontiguousarray(vertices[:, :3]), normals, uvs, remap[indices[kept]].astype(np.uint32),
                     prim.material, prim.node)


def _cut(polygon: np.ndarray, axis: int, lines: list[float], has_normals: bool) -> list[np.ndarray]:
    """`polygon` (corners x attributes, convex) cut by the lines of `lines` that run strictly through it, along `axis`
    (0: x, 1: y), left to right: the pieces, each a polygon of 3 corners or more."""
    coordinates = polygon[:, axis]
    first = bisect_right(lines, float(coordinates.min()))
    last = bisect_left(lines, float(coordinates.max()))
    pieces = []
    rest = polygon
    for line in lines[first:last]:
        low, rest = _split(rest, axis, line, has_normals)
        pieces.append(low)
    pieces.append(rest)
    return pieces


def _split(polygon: np.ndarray, axis: int, line: float, has_normals: bool) -> tuple[np.ndarray, np.ndarray]:
    """The part of `polygon` at or below `line` along `axis` and the part at or above it. The line runs strictly through
    the polygon, so each part has a corner strictly on its side and at least three corners. A corner on the line is in
    both; an edge that crosses it gets one new corner, in both (`_crossing`)."""
    below, above = [], []
    count = len(polygon)
    for i in range(count):
        p, q = polygon[i], polygon[(i + 1) % count]
        dp, dq = p[axis] - line, q[axis] - line
        if dp <= 0:
            below.append(p)
        if dp >= 0:
            above.append(p)
        if (dp < 0 < dq) or (dq < 0 < dp):
            new = _crossing(p, q, axis, line, has_normals)
            below.append(new)
            above.append(new)
    return np.array(below), np.array(above)


def _crossing(p: np.ndarray, q: np.ndarray, axis: int, line: float, has_normals: bool) -> np.ndarray:
    """Where the edge p - q crosses `line` on `axis`, worked out from the end points in a fixed order (lowest position
    first), so that the triangle on the other side of the edge, which lists it the other way round, gets the very same
    point. The coordinate on the line is the line's; the UV is interpolated alike and the normal, if there is one,
    renormalised."""
    if tuple(p[:3]) > tuple(q[:3]):
        p, q = q, p
    t = (line - p[axis]) / (q[axis] - p[axis])
    new = p + t * (q - p)
    new[axis] = line
    if has_normals:
        length = float(np.linalg.norm(new[3:6]))
        if length > 0:
            new[3:6] /= length
    return new


def _fan(polygon: np.ndarray) -> list[np.ndarray]:
    """The triangles of a convex `polygon`, as (3, attributes) arrays, in its winding: a fan from the corner that leaves the
    smallest triangle the largest, so that a corner in the middle of a straight side (a vertex a neighbour needs) never
    makes a triangle of no area when another apex would not."""
    count = len(polygon)
    if count == 3:
        return [polygon]
    corners = polygon[:, :3].tolist()
    best, best_apex = -1.0, 0
    for apex in range(count):
        ax, ay, az = corners[apex]
        smallest = math.inf
        for j in range(1, count - 1):
            bx, by, bz = corners[(apex + j) % count]
            cx, cy, cz = corners[(apex + j + 1) % count]
            ux, uy, uz, vx, vy, vz = bx - ax, by - ay, bz - az, cx - ax, cy - ay, cz - az
            nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
            smallest = min(smallest, nx * nx + ny * ny + nz * nz)  # twice the area, squared
        if smallest > best:
            best, best_apex = smallest, apex
    return [polygon[[best_apex, (best_apex + j) % count, (best_apex + j + 1) % count]] for j in range(1, count - 1)]
