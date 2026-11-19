# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Package loader: schema, `.glb` hash and every `.glb` failure surface as ContractError "bad-scene"."""
import hashlib
import json
from pathlib import Path

import pytest

import fixturegen
from sunroom_render.contract import ContractError, Package, load_package
from sunroom_render.glb import split_chunks  # the test rebuilds a .glb with one node changed

REPO = Path(__file__).resolve().parents[2]
BUNDLED_SCHEMA = REPO / "render-core" / "sunroom_render" / "data" / "sh3d_render.schema.json"


def edit_json(path, change):
    render = json.loads(path.read_text(encoding="utf-8"))
    change(render)
    path.write_text(json.dumps(render), encoding="utf-8")


def replace_glb(path, glb):
    """Swap the package's .glb and update the hash in the JSON, so only the .glb content is at fault."""
    render = json.loads(path.read_text(encoding="utf-8"))
    (path.parent / render["gltf"]["uri"]).write_bytes(glb)
    edit_json(path, lambda r: r["gltf"].update(sha256=hashlib.sha256(glb).hexdigest()))


def assert_bad_scene(path, text=None):
    with pytest.raises(ContractError) as caught:
        load_package(path)
    assert caught.value.code == "bad-scene"
    assert str(caught.value) and (text is None or text in str(caught.value))


def test_valid_fixture_loads(tmp_path):
    path = fixturegen.make_package(tmp_path)
    package = load_package(path)
    assert isinstance(package, Package)
    assert package.folder == tmp_path
    assert package.render["gltf"]["uri"] == "room.glb"
    assert sum(len(p.indices) for p in package.gltf.primitives) == fixturegen.TRIANGLES


def test_schema_copy_matches_repo():
    assert BUNDLED_SCHEMA.read_bytes() == (REPO / "schema" / "sh3d_render.schema.json").read_bytes()


def test_hash_mismatch_is_bad_scene(tmp_path):
    path = fixturegen.make_package(tmp_path)
    glb = tmp_path / "room.glb"
    data = bytearray(glb.read_bytes())
    data[-1] ^= 0xFF
    glb.write_bytes(bytes(data))
    assert_bad_scene(path, "sha256")


def test_schema_violation_is_bad_scene(tmp_path):
    path = fixturegen.make_package(tmp_path)
    edit_json(path, lambda r: r["units"].update(length="cm"))
    assert_bad_scene(path, "length")


def test_json_that_is_not_json_is_bad_scene(tmp_path):
    path = fixturegen.make_package(tmp_path)
    path.write_text("{not json", encoding="utf-8")
    assert_bad_scene(path)


def test_missing_glb_is_bad_scene(tmp_path):
    path = fixturegen.make_package(tmp_path)
    (tmp_path / "room.glb").unlink()
    assert_bad_scene(path, "room.glb")


def test_truncated_glb_with_matching_hash_is_bad_scene(tmp_path):
    """R8: a damaged .glb whose hash was updated passes the hash check, then read_glb fails: still bad-scene."""
    path = fixturegen.make_package(tmp_path)
    glb = (tmp_path / "room.glb").read_bytes()
    replace_glb(path, glb[:len(glb) // 2])
    assert_bad_scene(path)


def test_singular_node_transform_is_bad_scene(tmp_path):
    """R8: numpy's LinAlgError (normals need the inverse of a zero-scale node) is bad-scene too."""
    path = fixturegen.make_package(tmp_path)
    document, binary = split_chunks((tmp_path / "room.glb").read_bytes())
    document["nodes"][1]["scale"] = [0, 0, 0]  # node 1 is the floor, which has normals
    replace_glb(path, fixturegen.pack_glb(document, binary))
    assert_bad_scene(path)


def test_structurally_odd_gltf_json_is_bad_scene(tmp_path):
    """R8 (clarified): TypeError and AttributeError from read_glb are bad-scene too; a node that is a string."""
    path = fixturegen.make_package(tmp_path)
    document, binary = split_chunks((tmp_path / "room.glb").read_bytes())
    document["nodes"][1] = "x"
    replace_glb(path, fixturegen.pack_glb(document, binary))
    assert_bad_scene(path)


def test_uri_with_an_embedded_nul_is_bad_scene(tmp_path):
    """The schema allows "a\\u0000.glb"; opening such a path raises ValueError, which must not escape."""
    path = fixturegen.make_package(tmp_path)
    edit_json(path, lambda r: r["gltf"].update(uri="a\u0000.glb"))
    assert_bad_scene(path)


def test_root_node_outside_the_glb_is_bad_scene(tmp_path):
    """R8: an IndexError inside read_glb is bad-scene too, not an internal error."""
    path = fixturegen.make_package(tmp_path)
    edit_json(path, lambda r: r["gltf"].update(rootNode=10_000))
    assert_bad_scene(path)


@pytest.mark.parametrize("damage", fixturegen.FLOOR_DAMAGES)
def test_arrays_that_disagree_with_a_matching_hash_are_bad_scene(tmp_path, damage):
    """R8 (review Minor 1): a `.glb` whose NORMAL or TEXCOORD_0 count differs from POSITION's, or with an index past
    the last vertex, and whose hash was updated, is bad-scene."""
    path = fixturegen.make_package(tmp_path)
    replace_glb(path, fixturegen.damage_floor((tmp_path / "room.glb").read_bytes(), damage))
    assert_bad_scene(path, "room.glb cannot be read: GlbError")
