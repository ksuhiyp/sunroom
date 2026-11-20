# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Every later test stands on the fixture writer: check it writes valid, well-formed packages."""
import hashlib
import json
from pathlib import Path

import jsonschema
import numpy as np
import pytest

import fixturegen
from sunroom_render.glb import read_glb

SCHEMA = json.loads(
    (Path(__file__).resolve().parents[2] / "schema" / "sh3d_render.schema.json").read_text(encoding="utf-8"))


def load(path):
    render = json.loads(path.read_text(encoding="utf-8"))
    return render, read_glb(path.parent / render["gltf"]["uri"], render["gltf"]["rootNode"])


@pytest.mark.parametrize("options", [
    {},
    {"glass": False, "point_light": False, "sun": False},
    {"texture": b"png", "width": 48, "height": 64},
    {"texture": b"corrupt"},
    {"unlit_panel": True},
    {"sky_texture": b"\x89PNG not decoded here"},
    {"sky_texture": b"\x89PNG not decoded here", "sun": False},
])
def test_package_is_contract_valid(tmp_path, options):
    render, _ = load(fixturegen.make_package(tmp_path, **options))
    jsonschema.Draft202012Validator(SCHEMA).validate(render)
    glb_bytes = (tmp_path / render["gltf"]["uri"]).read_bytes()
    assert render["gltf"]["sha256"] == hashlib.sha256(glb_bytes).hexdigest()
    assert (render["image"]["width"], render["image"]["height"]) == (
        options.get("width", fixturegen.WIDTH), options.get("height", fixturegen.HEIGHT))


def test_folder_may_have_spaces_and_non_ascii(tmp_path):
    folder = tmp_path / "jöb Ω 1"
    render, gltf = load(fixturegen.make_package(folder))
    assert folder.is_dir() and gltf.primitives


def test_default_room_has_glass_light_and_sun(tmp_path):
    render, gltf = load(fixturegen.make_package(tmp_path))
    (glass,) = [m for m in gltf.json["materials"] if "KHR_materials_transmission" in m.get("extensions", {})]
    assert glass["extensions"]["KHR_materials_transmission"]["transmissionFactor"] == 1
    assert "KHR_materials_ior" in glass["extensions"]
    (point,) = render["lights"]["point"]
    assert "KHR_lights_punctual" in gltf.json["nodes"][point["node"]]["extensions"]
    assert render["environment"]["sun"]["enabled"] is True
    assert gltf.images == []


def test_options_remove_glass_light_and_sun(tmp_path):
    render, gltf = load(fixturegen.make_package(tmp_path, glass=False, point_light=False, sun=False))
    assert not any("KHR_materials_transmission" in m.get("extensions", {}) for m in gltf.json["materials"])
    assert render["lights"]["point"] == []
    assert "KHR_lights_punctual" not in gltf.json.get("extensions", {})
    assert render["environment"]["sun"]["enabled"] is False


def test_texture_option_sets_the_floor_texture_bytes(tmp_path):
    _, gltf = load(fixturegen.make_package(tmp_path / "png", texture=b"png"))
    assert gltf.images[0].startswith(b"\x89PNG")
    assert any("baseColorTexture" in m["pbrMetallicRoughness"] for m in gltf.json["materials"])
    _, gltf = load(fixturegen.make_package(tmp_path / "bad", texture=b"corrupt"))
    assert gltf.images == [b"corrupt"]


def test_every_triangle_faces_into_the_room(tmp_path):
    """Hand-built winding is easy to get wrong: each triangle's normal must point at the room centre."""
    _, gltf = load(fixturegen.make_package(tmp_path))
    centre = np.array(fixturegen.ROOM, dtype="float64") / 2
    for prim in gltf.primitives:
        corner = prim.positions[prim.indices[:, 0]].astype("float64")
        edge1 = prim.positions[prim.indices[:, 1]] - corner
        edge2 = prim.positions[prim.indices[:, 2]] - corner
        assert np.einsum("ij,ij->i", centre - corner, np.cross(edge1, edge2)).min() > 0


def test_unlit_panel_is_unlit_and_faces_the_camera(tmp_path):
    """`unlit_panel` writes SH3D's "lighting disabled" material as the exporter does, on a quad whose front side is
    the camera's; the default room has none."""
    _, plain = load(fixturegen.make_package(tmp_path / "plain"))
    assert not any("KHR_materials_unlit" in m.get("extensions", {}) for m in plain.json["materials"])
    render, gltf = load(fixturegen.make_package(tmp_path / "panel", unlit_panel=True))
    (screen,) = [m for m in gltf.json["materials"] if "KHR_materials_unlit" in m.get("extensions", {})]
    assert screen["pbrMetallicRoughness"]["baseColorFactor"] == fixturegen.PANEL_COLOUR + [1]
    assert "KHR_materials_unlit" in gltf.json["extensionsUsed"]
    (panel,) = [p for p in gltf.primitives if gltf.json["materials"][p.material] is screen]
    assert len(panel.indices) == 2
    corner = panel.positions[panel.indices[:, 0]].astype("float64")
    normal = np.cross(panel.positions[panel.indices[:, 1]] - corner, panel.positions[panel.indices[:, 2]] - corner)
    assert (normal @ (np.array(render["camera"]["position"]) - corner[0]) > 0).all()  # the camera sees its front
    assert sum(len(p.indices) for p in gltf.primitives) == fixturegen.TRIANGLES + 2
