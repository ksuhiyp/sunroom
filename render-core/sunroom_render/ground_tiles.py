# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The ground cut into small tiles near the scene (renderer 0.10.3, BL-115, scene contract G3).

The contract's ground is a square 1E5 m across, its top 1 mm under the floor. The GPU's float32 triangle test is coarse by
about (the operand's size: a triangle's edge plus the ray's length, or the distance from the origin) x 2^-23. On the
ground's 1E5 m that is 12 mm (its half-size, 5E4 m, 6 mm): a ray at the floor can hit the ground a millimetre under it,
and the floor's albedo and bounced light come out wrong (Plan 9 Task 4). Here the ground is re-meshed at load, keeping its
top where the package has it and its outline as it is: it is cut along a grid of lines (`grid_lines`), fine over the
scene's box and doubling in ring after ring out to the ground's edge, so that no triangle near the scene has an edge longer
than `geometry.groundTile_m`.

The cuts are the same lines for every primitive of the ground (SH3D's ground is several: an outer frame, an inner piece
with holes under the rooms) and each crossing is worked out from the edge it lies on, ordered by its end points, never from
the triangle: two triangles that share an edge get the same new vertices on it, so the pieces meet without a crack (a
T-junction would let light through). The faces are cut in 3D by planes x = c and y = c, so a primitive that holds more
than a top face (the walls of a hole below ground) is cut alike and stays closed.

The grid over the scene's box is quadratic in the box: `MAX_NEAR_CELLS` caps its cells, and the cell doubles until the
grid fits (`near_cell`), so a scene box of kilometres (a stray vertex, a campus) loads in about a second, never in
minutes that nothing can stop. The tiling polls a `check` that raises to stop.
"""
import math
from bisect import bisect_left, bisect_right
from typing import Callable

import numpy as np

from .glb import Primitive

# The most cells the fine grid over the scene's box may have. Chosen from the cost, not the geometry: `tile` takes 10 to
# 12.5 us per output triangle on the CPU (measured on the contract's ground: a 4,000 m box makes 553,352 triangles in
# 7.1 s), and the ground has 2.8 triangles per cell all in (16,384 cells, 128 x 128: 46,208 triangles), so a grid at the
# cap takes 0.5 to 0.6 s: a sixteenth of `checks.sceneLoadMax_s` (10 s), which is the whole
# load. 128 cells of 16 m is a box of 2 km (the 30 homes of the settings review are 6 to 34 m across); beyond it the
# cell doubles (the first, 32 m, has a diagonal of 45 m, still under the 84 m of `geometry.groundTile_m`'s float32
# bound), and a note says so.
MAX_NEAR_CELLS = 16384


def _never() -> None:
    """The `check` of a tiling nobody stops."""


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


def _span(low: float, high: float, cell: float) -> tuple[float, float]:
    """The first and the last line of the fine grid over [`low`, `high`]: the multiples of `cell` one cell beyond each end."""
    return math.floor((low - cell) / cell) * cell, math.ceil((high + cell) / cell) * cell


def fine_cells(box: tuple[np.ndarray, np.ndarray], cell: float) -> int:
    """The cells of the fine grid (`grid_lines`' lines at `cell`, before the rings) over `box` ((low, high), x and y)."""
    count = 1
    for axis in (0, 1):
        first, last = _span(float(box[0][axis]), float(box[1][axis]), cell)
        count *= round((last - first) / cell)
    return count


def near_cell(box: tuple[np.ndarray, np.ndarray], cell: float) -> float:
    """`cell` doubled until the fine grid over `box` has at most `MAX_NEAR_CELLS` cells: `cell` itself for a scene of
    ordinary size."""
    while fine_cells(box, cell) > MAX_NEAR_CELLS:
        cell *= 2
    return cell


def grid_lines(low: float, high: float, cell: float, reach_low: float, reach_high: float) -> np.ndarray:
    """The sorted cut lines on one axis: a line every `cell` metres, on the multiples of `cell`, over [`low`, `high`] and
    one cell beyond it each side, then rings outward that double: the next lines `cell`, 2 `cell`, 4 `cell`, ... apart,
    until a line is at or past `reach_low` and `reach_high` (the ground's extent). The lines are float64 numbers, and a
    cut puts each on the new vertices of both triangles that share the edge it crosses, which round to the same float32:
    that is why the pieces meet, whatever the cell (a power of two, as `groundTile_m` / 2 is, also makes the lines exact in
    float32 over the ground's extent, which conformity does not need)."""
    first, last = _span(low, high, cell)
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


def tile_ground(primitives: dict[int, Primitive], box: tuple[np.ndarray, np.ndarray], tile_m: float,
                check: Callable[[], None] = _never) -> tuple[dict[int, Primitive], float]:
    """Each primitive of `primitives` (index -> primitive, all the ground's) cut as `tile` does, by the lines of one grid:
    cells of `tile_m` / 2 over `box` (the scene's), so that a cell's diagonal, the longest edge a triangle in it can have,
    is under `tile_m`; the cell doubles when the grid would pass `MAX_NEAR_CELLS` cells (`near_cell`). The same lines for
    all, over their joint extent, and `box` is cut down to that extent first: a vertex far outside the ground makes no line.
    Returns (the tiles, the cell used: `tile_m` / 2 unless it was doubled). `check()` is called for every face and raises
    to stop."""
    reach = np.concatenate([prim.positions[:, :2] for prim in primitives.values()]).astype(np.float64)
    reach_low, reach_high = reach.min(axis=0), reach.max(axis=0)
    clipped = (np.clip(box[0], reach_low, reach_high), np.clip(box[1], reach_low, reach_high))
    cell = near_cell(clipped, tile_m / 2)
    x_lines = grid_lines(clipped[0][0], clipped[1][0], cell, float(reach_low[0]), float(reach_high[0]))
    y_lines = grid_lines(clipped[0][1], clipped[1][1], cell, float(reach_low[1]), float(reach_high[1]))
    return {index: tile(prim, x_lines, y_lines, check) for index, prim in primitives.items()}, cell


def tile(prim: Primitive, x_lines: np.ndarray, y_lines: np.ndarray, check: Callable[[], None] = _never) -> Primitive:
    """`prim` with its triangles cut along the lines x = `x_lines` and y = `y_lines` (sorted): the winding, the material and
    the node kept, positions, normals (renormalised where they were interpolated) and UVs of the new vertices those of the
    cut edge; vertices that are the same are one. A triangle that crosses no line comes out as it was. A piece the float32
    rounding collapses to an edge is dropped. `check()` is called before each face: it raises to stop the tiling."""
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
        check()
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
