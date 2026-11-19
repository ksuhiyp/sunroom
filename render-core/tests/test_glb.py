# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""GLB reader: geometry arrives in the contract frame C (metres, Z-up), root transform dropped."""
import json

import numpy as np
import pytest

import fixturegen
from sunroom_render.glb import GlbError, parse_glb, read_glb

TOLERANCE = 1e-6


@pytest.fixture
def package(tmp_path):
    render = json.loads(fixturegen.make_package(tmp_path).read_text(encoding="utf-8"))
    gltf = read_glb(tmp_path / render["gltf"]["uri"], render["gltf"]["rootNode"])
    return render, gltf


def primitive_named(gltf, name):
    """The primitive of the node called `name` (the fixture gives each part its own node)."""
    (found,) = [p for p in gltf.primitives if gltf.json["nodes"][p.node]["name"] == name]
    return found


def test_reads_fixture_in_contract_frame(package):
    _, gltf = package
    floor = primitive_named(gltf, "floor")
    assert floor.positions.dtype == np.float32 and floor.positions.shape[1] == 3
    assert np.abs(floor.positions[:, 2]).max() < TOLERANCE
    for axis in (0, 1):
        assert abs(floor.positions[:, axis].min()) < TOLERANCE
        assert abs(floor.positions[:, axis].max() - fixturegen.ROOM[axis]) < TOLERANCE
    assert floor.normals is not None and floor.uvs is not None
    assert floor.indices.dtype == np.uint32 and floor.indices.shape[1] == 3
    assert sum(len(p.indices) for p in gltf.primitives) == fixturegen.TRIANGLES


def test_root_rotation_not_applied(package):
    render, gltf = package
    root = gltf.json["nodes"][render["gltf"]["rootNode"]]
    assert root["name"] == "SH3D_world"
    assert root["rotation"] == [-0.70710678, 0, 0, 0.70710678]
    ceiling = primitive_named(gltf, "ceiling")
    assert np.abs(ceiling.positions[:, 2] - fixturegen.ROOM[2]).max() < TOLERANCE


def test_strided_normals_are_unit_and_face_inward(package):
    """The fixture interleaves positions and normals (byteStride 24); the reader must unpick them."""
    _, gltf = package
    walls = primitive_named(gltf, "walls")
    assert np.abs(np.linalg.norm(walls.normals, axis=1) - 1).max() < TOLERANCE
    to_centre = np.array(fixturegen.ROOM, dtype=np.float32) / 2 - walls.positions
    assert (np.einsum("ij,ij->i", to_centre, walls.normals) > 0).all()


def test_node_transforms_compose_and_a_mirror_flips_winding(tmp_path):
    """root > parent (move 1,0,0; turn 90 deg about Z) > child (move 0,2,0; scale -2,1,1) > one triangle."""
    positions = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], dtype="<f4")
    normals = np.tile(np.array([1, 1, 0]) / np.sqrt(2), (3, 1)).astype("<f4")
    binary = positions.tobytes() + normals.tobytes() + np.array([0, 1, 2], dtype="<u4").tobytes()
    document = {
        "asset": {"version": "2.0"},
        "nodes": [
            {"name": "SH3D_world", "rotation": [-0.70710678, 0, 0, 0.70710678], "children": [1]},
            {"translation": [1, 0, 0], "rotation": [0, 0, 0.70710678, 0.70710678], "children": [2]},
            {"translation": [0, 2, 0], "scale": [-2, 1, 1], "mesh": 0},
        ],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "NORMAL": 1}, "indices": 2}]}],
        "accessors": [
            {"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3"},
            {"bufferView": 1, "componentType": 5126, "count": 3, "type": "VEC3"},
            {"bufferView": 2, "componentType": 5125, "count": 3, "type": "SCALAR"},
        ],
        "bufferViews": [
            {"buffer": 0, "byteOffset": 0, "byteLength": 36},
            {"buffer": 0, "byteOffset": 36, "byteLength": 36},
            {"buffer": 0, "byteOffset": 72, "byteLength": 12},
        ],
        "buffers": [{"byteLength": len(binary)}],
    }
    path = tmp_path / "mirror.glb"
    path.write_bytes(fixturegen.pack_glb(document, binary))
    (prim,) = read_glb(path, 0).primitives
    # Worked by hand: scale, then move 0,2,0, then turn 90 deg about Z, then move 1,0,0.
    assert np.allclose(prim.positions, [[-1, 0, 0], [-1, -2, 0], [-2, 0, 0]], atol=TOLERANCE)
    # Normals use the inverse transpose of the scale (-0.5, 1, 1), then the turn.
    assert np.allclose(prim.normals, [[-0.8944272, -0.4472136, 0]] * 3, atol=TOLERANCE)
    # A negative determinant reverses front faces, so the reader swaps two indices to keep them.
    assert prim.indices.tolist() == [[0, 2, 1]]


def test_images_come_from_buffer_views(tmp_path):
    render = json.loads(fixturegen.make_package(tmp_path, texture=b"png").read_text(encoding="utf-8"))
    gltf = read_glb(tmp_path / render["gltf"]["uri"], render["gltf"]["rootNode"])
    assert len(gltf.images) == 1 and gltf.images[0].startswith(b"\x89PNG")


def test_rejects_a_file_that_is_not_glb(tmp_path):
    path = tmp_path / "bad.glb"
    path.write_bytes(b"not a glb file at all")
    with pytest.raises(GlbError):
        read_glb(path, 0)


def _triangle_glb(path, *, position_type=5126, uv_type=5126, uv_normalized=False):
    """One triangle with POSITION and TEXCOORD_0; the arguments let a test damage the accessors."""
    positions = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], dtype="<f4")
    uvs = np.array([[0, 0], [1, 0], [0, 1]], dtype="<f4")
    binary = positions.tobytes() + uvs.tobytes() + np.array([0, 1, 2], dtype="<u4").tobytes()
    uv_accessor = {"bufferView": 1, "componentType": uv_type, "count": 3, "type": "VEC2"}
    if uv_normalized:
        uv_accessor["normalized"] = True
    document = {
        "asset": {"version": "2.0"},
        "nodes": [{"name": "SH3D_world", "children": [1]}, {"mesh": 0}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "TEXCOORD_0": 1}, "indices": 2}]}],
        "accessors": [
            {"bufferView": 0, "componentType": position_type, "count": 3, "type": "VEC3"},
            uv_accessor,
            {"bufferView": 2, "componentType": 5125, "count": 3, "type": "SCALAR"},
        ],
        "bufferViews": [
            {"buffer": 0, "byteOffset": 0, "byteLength": 36},
            {"buffer": 0, "byteOffset": 36, "byteLength": 24},
            {"buffer": 0, "byteOffset": 60, "byteLength": 12},
        ],
        "buffers": [{"byteLength": len(binary)}],
    }
    path.write_bytes(fixturegen.pack_glb(document, binary))
    return path


def test_triangle_helper_reads_when_undamaged(tmp_path):
    """Guards the rejection tests below: without damage the same file reads fine."""
    (prim,) = read_glb(_triangle_glb(tmp_path / "ok.glb"), 0).primitives
    assert prim.uvs.shape == (3, 2)


def test_rejects_a_normalized_accessor(tmp_path):
    path = _triangle_glb(tmp_path / "bad.glb", uv_type=5123, uv_normalized=True)
    with pytest.raises(GlbError, match="normalized"):
        read_glb(path, 0)


@pytest.mark.parametrize("damage", [{"position_type": 5123}, {"uv_type": 5121}])
def test_rejects_integer_positions_and_uvs(tmp_path, damage):
    """Only FLOAT is read for POSITION, NORMAL and TEXCOORD_0; indices stay integer."""
    with pytest.raises(GlbError, match="FLOAT"):
        read_glb(_triangle_glb(tmp_path / "bad.glb", **damage), 0)


@pytest.mark.parametrize("damage, problem", [("normals", "NORMAL"), ("uvs", "TEXCOORD_0"), ("indices", "index")])
def test_rejects_arrays_that_disagree(tmp_path, damage, problem):
    """R8 (review Minor 1): NORMAL or TEXCOORD_0 with another count than POSITION, or an index past the last vertex,
    would have LuxCore read outside the arrays it is handed, so the reader refuses them."""
    render = json.loads(fixturegen.make_package(tmp_path).read_text(encoding="utf-8"))
    glb = fixturegen.damage_floor((tmp_path / render["gltf"]["uri"]).read_bytes(), damage)
    with pytest.raises(GlbError, match=problem):
        parse_glb(glb, render["gltf"]["rootNode"])
