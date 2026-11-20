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


CEILING_SPHERE = {"kind": "ceilingLight", "roomId": "room-1", "position": [2, -2, 2.25], "radius_m": 0.2, "power_W": 27.0,
                  "color": [1, 1, 1], "visibleToCamera": False}
PLAN2_AREA_LIGHT = {"kind": "ceilingLight", "roomId": "room-1", "polygon": [[0, 0, 2.49], [4, 0, 2.49], [4, -4, 2.49]],
                    "normal": [0, 0, -1], "power_W": 27.0, "color": [1, 1, 1], "oneSided": True, "visibleToCamera": False}


def test_AC_19_1_a_package_with_ceiling_spheres_loads(tmp_path):
    path = fixturegen.make_package(tmp_path)
    edit_json(path, lambda r: r["lights"].update(ceiling=[CEILING_SPHERE]))
    assert load_package(path).render["lights"]["ceiling"] == [CEILING_SPHERE]


def test_AC_19_1_a_plan2_package_has_area_lights_and_no_ceiling_array_and_loads(tmp_path):
    """Review Focus 4: `lights.ceiling` is optional and `lights.area` stays in the schema."""
    path = fixturegen.make_package(tmp_path)
    assert "ceiling" not in load_package(path).render["lights"]
    edit_json(path, lambda r: r["lights"].update(area=[PLAN2_AREA_LIGHT]))
    assert load_package(path).render["lights"]["area"] == [PLAN2_AREA_LIGHT]


@pytest.mark.parametrize("change", [
    {"polygon": [[0, 0, 2.49], [4, 0, 2.49], [4, -4, 2.49]]},  # a Plan 2 key: no extra key
    {"radius_m": 0},
    {"power_W": 0},
    {"position": [2, -2]},
    {"color": [1, 1]},
    {"kind": "lamp"},
], ids=["extra-key", "radius", "power", "position", "colour", "kind"])
def test_a_ceiling_sphere_the_schema_cannot_hold_is_bad_scene(tmp_path, change):
    path = fixturegen.make_package(tmp_path)
    edit_json(path, lambda r: r["lights"].update(ceiling=[{**CEILING_SPHERE, **change}]))
    assert_bad_scene(path, "lights/ceiling")


def test_a_ceiling_sphere_without_visible_to_camera_is_bad_scene(tmp_path):
    path = fixturegen.make_package(tmp_path)
    broken = {key: value for key, value in CEILING_SPHERE.items() if key != "visibleToCamera"}
    edit_json(path, lambda r: r["lights"].update(ceiling=[broken]))
    assert_bad_scene(path, "visibleToCamera")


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
