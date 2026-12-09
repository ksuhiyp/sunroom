# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The ground re-meshed at load into small tiles near the scene (renderer 0.10.3, BL-115).

The scene contract's ground (G3) is a square of 1E5 m, its top 1 mm under the floor. On the GPU a ray at the floor can
hit that ground instead, because the float32 triangle test on a triangle 1E5 m across is 6 mm coarse (Plan 9 Task 4). The
renderer keeps the ground where the contract puts it (`geometry.groundGap_m` 0.001) and cuts it along a grid so that the
triangles near the scene are small: no edge longer than `geometry.groundTile_m` within the scene's box. The cuts are the
same lines on every ground primitive and each crossing is worked out from the edge, not the triangle, so the pieces meet
without a crack (no T-junction). These tests read the meshes back from the built LuxCore scene (`Scene.SaveMesh`)."""
import collections
import dataclasses
import math
from pathlib import Path

import numpy as np
import pytest

import fixturegen
from sunroom_render import ground_tiles
from sunroom_render.config import load_config
from sunroom_render.contract import load_package
from sunroom_render.glb import Primitive, area
from sunroom_render.scene_loader import build_scene

from test_ground_gap import drawn, ground_index

CONFIG = load_config()
GEOMETRY = CONFIG.tunables["geometry"]
TILE = GEOMETRY["groundTile_m"]
EDGE_SLACK = 1.0 + 1e-9


def config_with(**geometry):
    return type(CONFIG)(CONFIG.thresholds, {**CONFIG.tunables, "geometry": {**GEOMETRY, **geometry}})


def build(tmp_path, config=CONFIG):
    package = load_package(fixturegen.make_package(tmp_path / "package"))
    scene, stats = build_scene(package, tmp_path / "work", config)
    return package, scene, stats


def faces_of(scene, index, folder):
    """The (vertices, triangles) LuxCore holds for mesh `s<index>`: positions (N, 3) and corner indices (M, 3)."""
    path = folder / f"s{index}.ply"
    scene.SaveMesh(f"s{index}", str(path))
    data = path.read_bytes()
    header, _, body = data.partition(b"end_header\n")
    lines = header.decode("ascii").splitlines()
    count = int(next(line.split()[2] for line in lines if line.startswith("element vertex")))
    faces = int(next(line.split()[2] for line in lines if line.startswith("element face")))
    properties = [line.split()[2] for line in lines[lines.index(f"element vertex {count}") + 1:]
                  if line.startswith("property float")]
    table = np.frombuffer(body, dtype="<f4", count=count * len(properties)).reshape(count, len(properties))
    rest = body[count * len(properties) * 4:]
    # faces: uchar 3, then three uint32 each
    rows = np.frombuffer(rest, dtype=np.dtype([("n", "u1"), ("v", "<u4", 3)]), count=faces)
    return table[:, :3].astype(np.float64), rows["v"].astype(np.int64)


def edge_counts(positions, triangles):
    """Undirected edge (as two float32 position tuples) -> the number of triangles that have it."""
    keys = [tuple(map(tuple, positions[face].astype(np.float32).tolist())) for face in triangles]
    count = collections.Counter()
    for corners in keys:
        for a, b in ((0, 1), (1, 2), (2, 0)):
            count[frozenset((corners[a], corners[b]))] += 1
    return count


def on_outline(point, outlines, tolerance=1e-3):
    """Whether `point` (x, y) lies on one of the rectangle outlines [(x0, y0, x1, y1), ...]."""
    x, y = point
    for x0, y0, x1, y1 in outlines:
        inside_x, inside_y = x0 - tolerance <= x <= x1 + tolerance, y0 - tolerance <= y <= y1 + tolerance
        if inside_y and (abs(x - x0) <= tolerance or abs(x - x1) <= tolerance):
            return True
        if inside_x and (abs(y - y0) <= tolerance or abs(y - y1) <= tolerance):
            return True
    return False


def assert_conforming(positions, triangles, outlines):
    """Every edge is in two triangles, or lies on an outline (the surface's own boundary): no crack, no T-junction."""
    for edge, n in edge_counts(positions, triangles).items():
        assert n <= 2, f"edge {sorted(edge)} is in {n} triangles"
        if n == 1:
            a, b = sorted(edge)
            middle = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            assert on_outline(a[:2], outlines) and on_outline(b[:2], outlines) and on_outline(middle, outlines), \
                f"edge {a} - {b} is in one triangle and not on the surface's boundary: a T-junction"


def xy_area(positions, triangles):
    corners = positions[triangles]
    a, b = corners[:, 1, :2] - corners[:, 0, :2], corners[:, 2, :2] - corners[:, 0, :2]
    return 0.5 * float(np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]).sum())


def scene_box(package):
    ground = ground_index(package)
    points = np.concatenate([prim.positions for i, prim in enumerate(package.gltf.primitives)
                             if i != ground and len(prim.indices)]).astype(np.float64)
    return points[:, :2].min(0), points[:, :2].max(0)


def longest_edge_in_box(positions, triangles, lo, hi):
    """The longest edge of a triangle that overlaps the box [lo, hi] (x, y): its own box meets the scene's."""
    corners = positions[triangles]
    inside = np.all((corners[:, :, :2].max(axis=1) >= lo) & (corners[:, :, :2].min(axis=1) <= hi), axis=1)
    assert inside.any()
    c = corners[inside]
    edges = np.concatenate([np.linalg.norm(c[:, 1] - c[:, 0], axis=1), np.linalg.norm(c[:, 2] - c[:, 1], axis=1),
                            np.linalg.norm(c[:, 0] - c[:, 2], axis=1)])
    return float(edges.max())


# ---- the scene: the fixture room through `build_scene` ----

def test_the_tiled_ground_top_is_where_the_contract_puts_it(tmp_path):
    """The ground stays 1 mm under the floor (G3): after the tiling the highest and the lowest vertex are at -0.001."""
    package, scene, _ = build(tmp_path)
    ground = drawn(scene, ground_index(package), tmp_path)
    assert GEOMETRY["groundGap_m"] == 0.001
    assert ground[:, 2].max() == pytest.approx(-0.001, abs=1e-9)
    assert ground[:, 2].min() == pytest.approx(-0.001, abs=1e-9)


def test_the_tiled_ground_covers_the_same_extent_and_area(tmp_path):
    """The square's corners stay where they were (1E5 m across, centred), and its area is conserved."""
    package, scene, _ = build(tmp_path)
    positions, triangles = faces_of(scene, ground_index(package), tmp_path)
    half = fixturegen.GROUND_SIDE_M / 2
    assert positions[:, 0].min() == -half and positions[:, 0].max() == half
    assert positions[:, 1].min() == -half and positions[:, 1].max() == half
    assert xy_area(positions, triangles) == pytest.approx(fixturegen.GROUND_SIDE_M ** 2, rel=1e-6)
    own = package.gltf.primitives[ground_index(package)]
    assert len(triangles) > len(own.indices)  # it is tiled


def test_no_ground_edge_in_the_scene_box_is_longer_than_the_tile(tmp_path):
    """The point of it: within the scene's box (and the cell beyond it) every ground triangle's edges are at most
    `groundTile_m`, so the float32 error of a hit there, edge x 2^-23, is far under the 1 mm to the floor."""
    package, scene, _ = build(tmp_path)
    positions, triangles = faces_of(scene, ground_index(package), tmp_path)
    lo, hi = scene_box(package)
    assert longest_edge_in_box(positions, triangles, lo, hi) <= TILE * EDGE_SLACK
    # and the float32 bound the tile is chosen by: under 1 % of the gap
    assert TILE * 2.0 ** -23 <= 0.01 * GEOMETRY["groundGap_m"]


def test_the_tiled_ground_has_no_cracks(tmp_path):
    """Every interior edge is in exactly two triangles; the only edges in one are on the square's outline."""
    package, scene, _ = build(tmp_path)
    positions, triangles = faces_of(scene, ground_index(package), tmp_path)
    half = fixturegen.GROUND_SIDE_M / 2
    assert_conforming(positions, triangles, [(-half, -half, half, half)])


def test_the_top_faces_still_face_up(tmp_path):
    package, scene, _ = build(tmp_path)
    positions, triangles = faces_of(scene, ground_index(package), tmp_path)
    corners = positions[triangles]
    normal = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    assert (normal[:, 2] > 0).all()


def test_tile_zero_leaves_the_ground_as_exported(tmp_path):
    """`groundTile_m` 0 is off: the package's two triangles, as before 0.10.3."""
    package, scene, _ = build(tmp_path, config_with(groundTile_m=0))
    positions, triangles = faces_of(scene, ground_index(package), tmp_path)
    own = package.gltf.primitives[ground_index(package)]
    assert len(triangles) == len(own.indices) == 2
    assert np.array_equal(positions, own.positions.astype(np.float64))


def test_the_tile_is_the_tunable(tmp_path):
    """The edge bound is `geometry.groundTile_m`, not a number of the code: asked 8 m, no edge in the box is longer."""
    package, scene, _ = build(tmp_path, config_with(groundTile_m=8))
    positions, triangles = faces_of(scene, ground_index(package), tmp_path)
    lo, hi = scene_box(package)
    assert longest_edge_in_box(positions, triangles, lo, hi) <= 8 * EDGE_SLACK
    assert len(triangles) > 100  # the finer grid has more of them than the default's
    default_package, default_scene, _ = build(tmp_path / "d")
    assert len(triangles) > len(faces_of(default_scene, ground_index(default_package), tmp_path)[1])


def test_the_triangle_count_stays_small(tmp_path):
    """The room is 4 m across, so the grid within its box is a few cells and the rings out to 5E4 m a few dozen."""
    package, scene, _ = build(tmp_path)
    _, triangles = faces_of(scene, ground_index(package), tmp_path)
    assert len(triangles) < 2000


def test_the_other_primitives_are_not_touched(tmp_path):
    package, scene, _ = build(tmp_path)
    ground = ground_index(package)
    for index, prim in enumerate(package.gltf.primitives):
        if index != ground and len(prim.indices):
            assert np.array_equal(drawn(scene, index, tmp_path), prim.positions.astype(np.float64))


def test_the_stats_count_the_package_triangles(tmp_path):
    """`SceneStats.triangles` is the package's own count: the tiling adds none to it."""
    package, _, stats = build(tmp_path)
    assert stats.triangles == sum(len(prim.indices) for prim in package.gltf.primitives)


def test_a_package_with_no_other_geometry_keeps_its_ground(tmp_path):
    """Nothing near the ground, no box: `scene_box` is None, and the ground is drawn as exported."""
    package = load_package(fixturegen.make_package(tmp_path / "package"))
    node = package.gltf.primitives[ground_index(package)].node
    lo, hi = ground_tiles.scene_box(package.gltf.primitives, frozenset({node}))  # the room is there
    assert lo[0] == 0 and hi[0] == fixturegen.ROOM[0]
    only = [prim for prim in package.gltf.primitives if prim.node == node]
    assert ground_tiles.scene_box(only, frozenset({node})) is None

    def drop(pkg):
        pkg.gltf.primitives[:] = only
    package = load_package(fixturegen.make_package(tmp_path / "bare"))
    drop(package)
    scene, _ = build_scene(package, tmp_path / "work", CONFIG)
    positions, triangles = faces_of(scene, 0, tmp_path)
    assert len(triangles) == 2


# ---- the pure functions ----

def quad(x0, y0, x1, y1, z=-0.001):
    return [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)]


def frame_primitive(outer, hole, uv=False):
    """A flat square frame: the rectangle `outer` (x0, y0, x1, y1) with the rectangle `hole` cut out, eight triangles, up."""
    ox0, oy0, ox1, oy1 = outer
    hx0, hy0, hx1, hy1 = hole
    points = quad(*outer) + quad(*hole)
    triangles = [(0, 1, 5), (0, 5, 4), (1, 2, 6), (1, 6, 5), (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7)]
    positions = np.array(points, dtype=np.float32)
    normals = np.tile(np.array([0, 0, 1], dtype=np.float32), (8, 1))
    uvs = (positions[:, :2] * np.array([0.25, -0.5], dtype=np.float32) + 3).astype(np.float32) if uv else None
    return Primitive(positions, normals, uvs, np.array(triangles, dtype=np.uint32), 0, 5)


def filler_primitive(hole, holes_inside=()):
    """The rectangle `hole` as two triangles: what fills a frame's hole."""
    x0, y0, x1, y1 = hole
    positions = np.array(quad(x0, y0, x1, y1), dtype=np.float32)
    return Primitive(positions, np.tile(np.array([0, 0, 1], dtype=np.float32), (4, 1)), None,
                     np.array([(0, 1, 2), (0, 2, 3)], dtype=np.uint32), 0, 5)


def tiled(prims, box, cell=4.0):
    reach = (min(float(p.positions[:, 0].min()) for p in prims), max(float(p.positions[:, 0].max()) for p in prims),
             min(float(p.positions[:, 1].min()) for p in prims), max(float(p.positions[:, 1].max()) for p in prims))
    x_lines = ground_tiles.grid_lines(box[0][0], box[1][0], cell, reach[0], reach[1])
    y_lines = ground_tiles.grid_lines(box[0][1], box[1][1], cell, reach[2], reach[3])
    return [ground_tiles.tile(p, x_lines, y_lines) for p in prims]


def test_grid_lines_are_fine_over_the_box_and_double_beyond_it():
    lines = ground_tiles.grid_lines(1.0, 9.0, 4.0, -1000.0, 1000.0)
    assert lines[0] <= -1000.0  # reaches the extent on both sides
    assert lines[-1] >= 1000.0
    fine = [x for x in lines if -4.0 <= x <= 16.0]
    assert np.allclose(np.diff(fine), 4.0)  # box 1..9 plus a cell each side, on multiples of the cell
    assert all(x % 4.0 == 0 for x in fine)
    assert (np.diff(lines) > 0).all()
    assert np.diff(lines).min() == 4.0
    for tail in (lines[lines >= 16.0], -lines[lines <= -4.0]):  # each side outward from the fine region
        widths = np.diff(np.sort(tail))
        assert widths[0] == 4.0 and np.allclose(widths[1:] / widths[:-1], 2.0)  # each ring twice the one before


def test_a_frame_and_its_filler_tile_without_cracks_across_primitives():
    """The real ground is several primitives (an outer frame, an inner piece with holes): cut by the same lines they
    meet in the same vertices, so the union has no T-junction, whatever the hole's position against the grid."""
    outer, hole = (-100.0, -100.0, 100.0, 100.0), (-7.3, -3.2, 11.1, 5.9)
    frame, filler = frame_primitive(outer, hole), filler_primitive(hole)
    pieces = tiled([frame, filler], (np.array([-8.0, -4.0]), np.array([12.0, 6.0])))
    positions = np.concatenate([p.positions for p in pieces]).astype(np.float64)
    offsets = np.cumsum([0] + [len(p.positions) for p in pieces[:-1]])
    triangles = np.concatenate([p.indices.astype(np.int64) + o for p, o in zip(pieces, offsets)])
    assert xy_area(positions, triangles) == pytest.approx(200.0 * 200.0, rel=1e-6)
    assert_conforming(positions, triangles, [outer])
    for p in pieces:
        assert (p.positions[:, 2] == np.float32(-0.001)).all()
        c = p.positions[p.indices].astype(np.float64)
        assert (np.cross(c[:, 1] - c[:, 0], c[:, 2] - c[:, 0])[:, 2] > 0).all()  # still up, none degenerate


def test_a_frame_alone_keeps_its_hole():
    """The hole of a frame (the rooms' holes in SH3D's ground) is not filled by the tiling: area and boundary."""
    outer, hole = (-100.0, -100.0, 100.0, 100.0), (-7.3, -3.2, 11.1, 5.9)
    [piece] = tiled([frame_primitive(outer, hole)], (np.array([-8.0, -4.0]), np.array([12.0, 6.0])))
    positions, triangles = piece.positions.astype(np.float64), piece.indices.astype(np.int64)
    assert xy_area(positions, triangles) == pytest.approx(200.0 * 200.0 - (18.4 * 9.1), rel=1e-6)
    assert_conforming(positions, triangles, [outer, hole])


def test_the_triangles_near_the_box_are_small_and_the_corners_stay():
    outer, hole = (-1000.0, -1000.0, 1000.0, 1000.0), (-50.0, -50.0, 50.0, 50.0)
    box = (np.array([-8.0, -4.0]), np.array([12.0, 6.0]))
    [piece] = tiled([frame_primitive(outer, hole)], box)
    # the frame's own triangles start at the hole, away from the box: they are cut by the rings only
    assert piece.positions[:, :2].min() == -1000.0 and piece.positions[:, :2].max() == 1000.0
    [filler] = tiled([filler_primitive(hole)], box)
    corners = filler.positions[filler.indices].astype(np.float64)
    inside = np.all((corners[:, :, :2].max(axis=1) >= box[0]) & (corners[:, :, :2].min(axis=1) <= box[1]), axis=1)
    edges = np.linalg.norm(corners[inside] - np.roll(corners[inside], 1, axis=1), axis=2)
    assert edges.max() <= 4.0 * math.sqrt(2) * EDGE_SLACK  # a cell's diagonal at most


def test_uvs_and_normals_follow_the_cuts():
    """A textured ground's UVs are linear in position, so a new vertex gets the UV of its place; normals stay unit."""
    outer, hole = (-100.0, -100.0, 100.0, 100.0), (-7.3, -3.2, 11.1, 5.9)
    [piece] = tiled([frame_primitive(outer, hole, uv=True)], (np.array([-8.0, -4.0]), np.array([12.0, 6.0])))
    expected = piece.positions[:, :2].astype(np.float64) * np.array([0.25, -0.5]) + 3
    assert np.abs(piece.uvs.astype(np.float64) - expected).max() < 1e-3
    assert np.allclose(np.linalg.norm(piece.normals, axis=1), 1.0, atol=1e-6)
    assert (piece.normals[:, 2] > 0.999).all()


def test_a_primitive_with_vertical_faces_is_cut_alike():
    """The ground may hold more than its top face (the walls of a hole under a room below ground): those are cut by the
    same lines, so a closed box of them stays closed (every edge in two triangles)."""
    x0, y0, x1, y1, z0, z1 = -30.3, -21.7, 41.2, 17.9, -2.1, -0.001
    c = [(x, y, z) for z in (z0, z1) for y in (y0, y1) for x in (x0, x1)]
    #        0:x0y0z0 1:x1y0z0 2:x0y1z0 3:x1y1z0 4:x0y0z1 5:x1y0z1 6:x0y1z1 7:x1y1z1
    faces = [(0, 2, 3), (0, 3, 1), (4, 5, 7), (4, 7, 6), (0, 1, 5), (0, 5, 4), (2, 6, 7), (2, 7, 3),
             (0, 4, 6), (0, 6, 2), (1, 3, 7), (1, 7, 5)]
    prim = Primitive(np.array(c, dtype=np.float32), None, None, np.array(faces, dtype=np.uint32), 0, 5)
    [piece] = tiled([prim], (np.array([-8.0, -4.0]), np.array([12.0, 6.0])))
    positions, triangles = piece.positions.astype(np.float64), piece.indices.astype(np.int64)
    assert len(triangles) > 12
    for edge, n in edge_counts(positions, triangles).items():
        assert n == 2, f"edge {sorted(edge)} is in {n} triangles"
    assert area(piece) == pytest.approx(area(prim), rel=1e-5)


def test_a_triangle_off_the_grid_is_left_alone():
    """A triangle that crosses no line comes out as it was, with its vertices."""
    prim = Primitive(np.array([(1.0, 1.0, 0.0), (2.0, 1.0, 0.0), (1.0, 2.0, 0.0)], dtype=np.float32), None, None,
                     np.array([(0, 1, 2)], dtype=np.uint32), 0, 5)
    [piece] = tiled([prim], (np.array([-8.0, -4.0]), np.array([12.0, 6.0])))
    assert len(piece.indices) == 1
    assert set(map(tuple, piece.positions.tolist())) == set(map(tuple, prim.positions.tolist()))


def test_a_crossing_is_the_same_from_either_side():
    """Two triangles that share an edge and are cut by the same lines get the same new vertices on it, though the second
    lists the shared edge the other way round: the shared edge is then in two triangles all along, never in one."""
    a = Primitive(np.array([(-10.0, 0.0, 0.0), (10.0, 1.0, 0.0), (0.0, 5.0, 0.0)], dtype=np.float32), None, None,
                  np.array([(0, 1, 2)], dtype=np.uint32), 0, 5)
    b = Primitive(np.array([(10.0, 1.0, 0.0), (-10.0, 0.0, 0.0), (0.0, -5.0, 0.0)], dtype=np.float32), None, None,
                  np.array([(0, 1, 2)], dtype=np.uint32), 0, 5)
    pieces = tiled([a, b], (np.array([-1.0, -1.0]), np.array([1.0, 1.0])), cell=4.0)
    positions = np.concatenate([p.positions for p in pieces]).astype(np.float64)
    offsets = np.cumsum([0] + [len(p.positions) for p in pieces[:-1]])
    triangles = np.concatenate([p.indices.astype(np.int64) + o for p, o in zip(pieces, offsets)])
    shared = 0
    kite = [((-10.0, 0.0), (0.0, 5.0)), ((0.0, 5.0), (10.0, 1.0)), ((10.0, 1.0), (0.0, -5.0)), ((0.0, -5.0), (-10.0, 0.0))]

    def near_segment(point, a_, b_):
        a_, b_ = np.array(a_), np.array(b_)
        t = np.clip(np.dot(point - a_, b_ - a_) / np.dot(b_ - a_, b_ - a_), 0, 1)
        return np.linalg.norm(point - (a_ + t * (b_ - a_))) < 1e-4

    for edge, n in edge_counts(positions, triangles).items():
        p, q = sorted(edge)
        middle = np.array([(p[0] + q[0]) / 2, (p[1] + q[1]) / 2])
        on_shared = abs(middle[1] - (middle[0] + 10.0) / 20.0) < 1e-6 and -10.0 <= middle[0] <= 10.0
        if on_shared:
            assert n == 2, f"the shared edge piece {p} - {q} is in {n} triangle(s)"
            shared += 1
        elif n == 1:  # only the kite's four outer sides (cut by the grid) may be in one triangle
            assert any(near_segment(middle, a_, b_) for a_, b_ in kite), f"{p} - {q} is a crack inside the kite"
    assert shared >= 5  # the grid lines at x = -8, -4, 0, 4, 8 cut it


def test_the_gap_and_the_tiles_work_together(tmp_path):
    """The fallback gap on top of the tiling: tiled, and the top at -gap."""
    package, scene, _ = build(tmp_path, config_with(groundGap_m=0.03))
    positions, triangles = faces_of(scene, ground_index(package), tmp_path)
    assert positions[:, 2].max() == pytest.approx(-0.03, abs=1e-6)
    assert len(triangles) > 2
