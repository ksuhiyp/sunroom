# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Planar polygons of the ceiling lights (contract section 8, T3): area and ear clipping, NumPy only."""
import math

import numpy as np
import pytest

from sunroom_render import polygons

TOLERANCE = 1e-12

# Rooms on a 2.49 m high plane, as the exporter writes them: counter-clockwise seen from below (normal -Z)
L_SHAPE = [(0, 0), (6, 0), (6, -3), (3, -3), (3, -6), (0, -6)]  # 6 x 6 m less a 3 x 3 m notch: 27 m2
U_SHAPE = [(0, 0), (1.5, 0), (1.5, -2.5), (3.5, -2.5), (3.5, 0), (5, 0), (5, -4), (0, -4)]  # 20 - 5 = 15 m2


def at_height(points_2d, z=2.49):
    return np.array([(x, y, z) for x, y in points_2d], dtype=np.float64)


def triangle_normals(points, triangles):
    """The (unnormalised) right-hand normal of each triangle: its corners' winding."""
    corners = points[triangles]
    return np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])


def triangulated_area(points, triangles):
    return 0.5 * float(np.linalg.norm(triangle_normals(points, triangles), axis=1).sum())


def test_the_area_of_a_square_and_of_the_l_and_u_shapes():
    assert polygons.area(at_height([(0, 0), (0, -2), (2, -2), (2, 0)])) == pytest.approx(4, abs=TOLERANCE)
    assert polygons.area(at_height(L_SHAPE)) == pytest.approx(27, abs=TOLERANCE)
    assert polygons.area(at_height(U_SHAPE)) == pytest.approx(15, abs=TOLERANCE)


def test_the_area_does_not_depend_on_the_winding():
    assert polygons.area(at_height(L_SHAPE[::-1])) == pytest.approx(27, abs=TOLERANCE)


@pytest.mark.parametrize("shape, expected", [(L_SHAPE, 27), (U_SHAPE, 15)], ids=["L", "U"])
def test_AC_19_1_a_concave_room_triangulates_to_its_area_exactly(shape, expected):
    """Ear clipping covers a concave outline once: the triangles' areas add up to the polygon's, with no triangle over
    the notch (one would add its area) and none missing."""
    points = at_height(shape)
    triangles = polygons.triangulate(points)
    assert triangles.shape == (len(shape) - 2, 3)  # a simple polygon of n corners: n - 2 triangles
    assert triangles.dtype.kind in "iu"
    assert triangulated_area(points, triangles) == pytest.approx(expected, abs=1e-9)
    assert set(triangles.ravel()) <= set(range(len(shape)))


@pytest.mark.parametrize("shape", [L_SHAPE, U_SHAPE], ids=["L", "U"])
def test_every_triangle_faces_the_polygons_normal(shape):
    """The triangles wind as the polygon does: counter-clockwise seen from below makes every one face down (-Z), the
    side a LuxCore emitter lights; wound the other way, every one faces up."""
    down = at_height(shape)
    normals = triangle_normals(down, polygons.triangulate(down))
    assert np.all(normals[:, 2] < 0) and np.allclose(normals[:, :2], 0)
    up = at_height(shape[::-1])
    assert np.all(triangle_normals(up, polygons.triangulate(up))[:, 2] > 0)


def test_a_tilted_polygon_triangulates_in_its_own_plane():
    """The polygon need not be horizontal: the L turned 30 degrees about X keeps its area and its triangles face its
    normal."""
    turn = math.radians(30)
    rotation = np.array([[1, 0, 0], [0, math.cos(turn), -math.sin(turn)], [0, math.sin(turn), math.cos(turn)]])
    points = at_height(L_SHAPE) @ rotation.T
    triangles = polygons.triangulate(points)
    assert triangulated_area(points, triangles) == pytest.approx(27, abs=1e-9)
    normal = rotation @ np.array([0, 0, -1.0])
    assert np.all(triangle_normals(points, triangles) @ normal > 0)


def test_a_triangle_is_itself():
    points = at_height([(0, 0), (2, -2), (4, 0)])
    assert polygons.triangulate(points).tolist() == [[0, 1, 2]]


def test_points_on_a_straight_edge_add_no_triangle_without_area():
    """Rooms often have a corner point on a straight wall: it is clipped away without a triangle of no area."""
    points = at_height([(0, 0), (0, -2), (1, -2), (2, -2), (2, 0), (1, 0)])
    triangles = polygons.triangulate(points)
    assert triangulated_area(points, triangles) == pytest.approx(4, abs=1e-12)
    assert np.all(np.linalg.norm(triangle_normals(points, triangles), axis=1) > 1e-9)


def test_a_polygon_without_area_has_no_triangles():
    points = at_height([(0, 0), (1, 0), (3, 0)])
    assert polygons.area(points) == 0
    assert polygons.triangulate(points).shape == (0, 3)


def test_many_corners_triangulate_quickly_and_exactly():
    """A round room of 400 corners (SH3D draws arcs as many points): ear clipping in NumPy stays fast."""
    angles = np.linspace(0, 2 * math.pi, 400, endpoint=False)
    circle = [(3 * math.cos(a), -3 * math.sin(a)) for a in angles]  # clockwise seen from above, as the exporter's
    points = at_height(circle)
    triangles = polygons.triangulate(points)
    assert len(triangles) == 398
    assert triangulated_area(points, triangles) == pytest.approx(polygons.area(points), rel=1e-12)


def test_a_polygon_that_is_not_simple_still_ends():
    """An outline that crosses itself (the exporter never sends one: it splits them, CeilingLights) runs out of ears;
    the clipping still ends, with triangles of its own corners, at most n - 2 of them, whose area is unspecified."""
    points = at_height([(4, 3), (1, 1), (2, 1), (3, 2), (0, 4)])  # crosses itself; clipping finds no ear after one
    calls = []
    find_ear = polygons._find_ear

    def spy(*args):
        calls.append(find_ear(*args))
        return calls[-1]

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(polygons, "_find_ear", spy)
        triangles = polygons.triangulate(points)
    assert None in calls  # the fallback ran
    assert len(triangles) <= len(points) - 2
    assert set(triangles.ravel()) <= set(range(len(points)))
