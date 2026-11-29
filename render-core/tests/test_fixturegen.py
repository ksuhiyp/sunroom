# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Every later test stands on the fixture writer: check it writes valid, well-formed packages."""
import hashlib
import json
import math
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


# -- the lamp bodies, sources and cameras of Plan 4 (AC-11-4) ---------------------------------------------------------------

LAMP_OBJECT = "pieceOfFurniture-lamp-1"


def lamp_parts(gltf, render):
    """The primitives of the lamp object's own mesh node ("lampbody"), in order."""
    (obj,) = [o for o in render["objects"] if o["id"] == LAMP_OBJECT]
    return [p for p in gltf.primitives if p.node in obj["nodes"]]


@pytest.mark.parametrize("body", sorted(fixturegen.LAMP_BODIES))
def test_AC_11_4_every_lamp_body_makes_a_contract_valid_package_with_its_nodes(tmp_path, body):
    sources = 2 if body == "two-globes" else 1
    render, gltf = load(fixturegen.make_package(tmp_path, sun=False, lamp_body=body, lamp_sources=sources))
    jsonschema.Draft202012Validator(SCHEMA).validate(render)
    (obj,) = [o for o in render["objects"] if o["id"] == LAMP_OBJECT]
    assert [gltf.json["nodes"][n]["name"] for n in obj["nodes"]] == ["lamp", "lampbody"]
    parts = lamp_parts(gltf, render)
    assert parts and all(len(p.indices) > 0 and p.normals is not None for p in parts)
    assert len(render["lights"]["point"]) == sources


def test_AC_11_4_without_a_lamp_body_the_lamp_object_has_its_light_node_only(tmp_path):
    render, gltf = load(fixturegen.make_package(tmp_path, sun=False))
    (obj,) = [o for o in render["objects"] if o["id"] == LAMP_OBJECT]
    assert [gltf.json["nodes"][n]["name"] for n in obj["nodes"]] == ["lamp"] and not lamp_parts(gltf, render)
    with pytest.raises(ValueError, match="unknown lamp body"):
        fixturegen.make_package(tmp_path / "x", lamp_body="chandelier")


def _edges_are_shared_by_two_triangles(indices) -> bool:
    edges = {}
    for tri in indices:
        for a, b in ((0, 1), (1, 2), (2, 0)):
            key = tuple(sorted((int(tri[a]), int(tri[b]))))
            edges[key] = edges.get(key, 0) + 1
    return set(edges.values()) == {2}


@pytest.mark.parametrize("body, radius", [("glass", 0.08), ("sits-on", 0.024)])
def test_AC_11_4_a_sphere_body_is_closed_wound_outward_and_the_size_the_brief_says(tmp_path, body, radius):
    render, gltf = load(fixturegen.make_package(tmp_path, sun=False, lamp_body=body))
    (ball,) = lamp_parts(gltf, render)
    assert len(ball.indices) == 320 and _edges_are_shared_by_two_triangles(ball.indices)
    positions = ball.positions.astype(np.float64)
    centre = (positions.min(axis=0) + positions.max(axis=0)) / 2
    assert np.linalg.norm(positions - centre, axis=1) == pytest.approx(radius, abs=1e-6)
    corner = positions[ball.indices[:, 0]]
    normal = np.cross(positions[ball.indices[:, 1]] - corner, positions[ball.indices[:, 2]] - corner)
    assert (np.einsum("ij,ij->i", normal, corner - centre) > 0).all()
    if body == "sits-on":  # the source stands on the sphere's surface
        assert np.linalg.norm(np.array(render["lights"]["point"][0]["position"]) - centre) == pytest.approx(radius, abs=1e-6)


def test_AC_11_4_the_lamp_materials_are_the_windows_glass_in_the_asked_colour_and_matte_grey(tmp_path):
    colour = (0.9, 0.2, 0.1)
    _, gltf = load(fixturegen.make_package(tmp_path, sun=False, lamp_body="glass-opaque", lamp_glass_colour=colour))
    glass = [m for m in gltf.json["materials"] if m["name"] == "lampglass"]
    (glass,), (shade,) = glass, [m for m in gltf.json["materials"] if m["name"] == "lampshade"]
    assert glass["pbrMetallicRoughness"]["baseColorFactor"] == [*colour, 1]
    assert glass["extensions"]["KHR_materials_transmission"]["transmissionFactor"] == 1
    assert "KHR_materials_transmission" not in shade.get("extensions", {})
    assert {"KHR_materials_transmission", "KHR_materials_ior"} <= set(gltf.json["extensionsUsed"])


def test_AC_11_4_sources_stand_in_a_row_two_centimetres_apart_each_with_its_own_node_and_power(tmp_path):
    render, gltf = load(fixturegen.make_package(tmp_path, sun=False, lamp_body="glass", lamp_sources=3, lamp_power_W=12.5))
    points = render["lights"]["point"]
    assert [p["sourceIndex"] for p in points] == [0, 1, 2] and len({p["node"] for p in points}) == 3
    assert [p["power_W"] for p in points] == [12.5] * 3
    x = [p["position"][0] for p in points]
    assert np.diff(x) == pytest.approx(fixturegen.SOURCE_SPACING_M) and x[1] == pytest.approx(fixturegen.LAMP[0])
    for p in points:
        assert gltf.json["nodes"][p["node"]]["translation"] == p["position"]
        assert "KHR_lights_punctual" in gltf.json["nodes"][p["node"]]["extensions"]
    jsonschema.Draft202012Validator(SCHEMA).validate(render)
    single, _ = load(fixturegen.make_package(tmp_path / "one", sun=False, lamp_body="glass"))
    assert single["lights"]["point"][0]["position"] == list(fixturegen.LAMP)  # one source stays exactly where it was


def test_AC_11_4_the_two_globes_have_a_source_in_the_middle_of_each(tmp_path):
    render, gltf = load(fixturegen.make_package(tmp_path, sun=False, lamp_body="two-globes", lamp_sources=2))
    globes = lamp_parts(gltf, render)
    assert len(globes) == 2
    for globe, point in zip(globes, render["lights"]["point"]):
        positions = globe.positions.astype(np.float64)
        assert (positions.min(axis=0) + positions.max(axis=0)) / 2 == pytest.approx(point["position"], abs=1e-6)
    with pytest.raises(ValueError, match="2 sources"):
        fixturegen.make_package(tmp_path / "x", lamp_body="two-globes")


def test_BL_001_lamp_at_moves_the_light_and_its_body_together(tmp_path):
    """`lamp_at` puts the lamp somewhere else: every source's position (and its glTF node's translation) and every vertex of
    the body move by `lamp_at - LAMP`, the body's shape and the lights' other fields as they were. `lamp_at` None, and
    `lamp_at` LAMP itself, write the package `make_package` always wrote, byte for byte."""
    lamp_at = (2.0, 1.0, 1.2)
    offset = np.array(lamp_at) - np.array(fixturegen.LAMP)
    options = {"sun": False, "lamp_body": "bulb-in-band", "lamp_sources": 2}
    here, there = tmp_path / "here", tmp_path / "there"
    render, gltf = load(fixturegen.make_package(here, **options))
    moved_render, moved = load(fixturegen.make_package(there, lamp_at=lamp_at, **options))
    jsonschema.Draft202012Validator(SCHEMA).validate(moved_render)
    assert len(moved_render["lights"]["point"]) == 2
    for before, after in zip(render["lights"]["point"], moved_render["lights"]["point"]):
        assert after["position"] == pytest.approx(np.array(before["position"]) + offset)
        assert moved.json["nodes"][after["node"]]["translation"] == after["position"]
        assert {k: v for k, v in after.items() if k != "position"} == {k: v for k, v in before.items() if k != "position"}
    old, new = lamp_parts(gltf, render), lamp_parts(moved, moved_render)
    assert len(old) == len(new) == 2 and sum(len(p.positions) for p in old) > 0
    for before, after in zip(old, new):
        assert after.positions.astype(np.float64) == pytest.approx(before.positions.astype(np.float64) + offset, abs=1e-6)
        assert np.array_equal(after.indices, before.indices) and np.array_equal(after.normals, before.normals)
    lamp = {id(p) for p in old + new}
    rest = [(a, b) for a, b in zip(gltf.primitives, moved.primitives) if id(a) not in lamp and id(b) not in lamp]
    assert rest and all(np.array_equal(a.positions, b.positions) for a, b in rest)  # the room stays where it was
    plain, none, same = tmp_path / "plain", tmp_path / "none", tmp_path / "same"
    for folder, extra in ((plain, {}), (none, {"lamp_at": None}), (same, {"lamp_at": fixturegen.LAMP})):
        fixturegen.make_package(folder, **options, **extra)
    for name in ("room.glb", "room.sh3d_render.json"):
        assert (none / name).read_bytes() == (plain / name).read_bytes() == (same / name).read_bytes()


def _project(render, point):
    """(horizontal, vertical) tangents of `point` seen from the package's camera; None when behind it."""
    camera = render["camera"]
    forward, up = np.array(camera["forward"]), np.array(camera["up"])
    right = np.cross(forward, up)
    d = np.array(point, dtype=np.float64) - camera["position"]
    depth = d @ forward
    return None if depth <= 0 else (d @ right / depth, d @ up / depth)


def _half_fov(render):
    """Tangents of the camera's half horizontal and half vertical field of view."""
    half_h = math.tan(math.radians(render["camera"]["horizontalFov_deg"]) / 2)
    return half_h, half_h * render["image"]["height"] / render["image"]["width"]


def test_AC_11_4_the_lamp_camera_sees_the_lamp_and_the_floor_under_it(tmp_path):
    render, gltf = load(fixturegen.make_package(tmp_path, sun=False, camera=fixturegen.LAMP_CAMERA))
    jsonschema.Draft202012Validator(SCHEMA).validate(render)
    half_h, half_v = _half_fov(render)
    for point in (fixturegen.LAMP, (fixturegen.LAMP[0], fixturegen.LAMP[1], 0.0)):
        h, v = _project(render, point)
        assert abs(h) < half_h and abs(v) < half_v
    default, _ = load(fixturegen.make_package(tmp_path / "default", sun=False))  # the default camera sees neither (F8)
    half_h, half_v = _half_fov(default)
    assert abs(_project(default, fixturegen.LAMP)[1]) > half_v
    assert abs(_project(default, (fixturegen.LAMP[0], fixturegen.LAMP[1], 0.0))[1]) > half_v


@pytest.mark.parametrize("camera", [fixturegen.LAMP_CAMERA, {"position": (1.0, 0.5, 1.8), "forward": (0.3, 1.0, -0.2)},
                                    {"position": (2.0, 2.5, 1.2), "forward": (0.0, -0.5, 1.1)}])
def test_AC_11_4_the_camera_node_looks_where_the_json_says(tmp_path, camera):
    """The glTF camera node looks along its -Z with +Y up; its quaternion must turn that to the package's `forward` and `up`."""
    render, gltf = load(fixturegen.make_package(tmp_path, camera=camera))
    node = gltf.json["nodes"][render["camera"]["node"]]
    x, y, z, w = node["rotation"]
    rotation = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                         [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                         [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    assert rotation @ (0, 0, -1) == pytest.approx(render["camera"]["forward"], abs=1e-9)
    assert rotation @ (0, 1, 0) == pytest.approx(render["camera"]["up"], abs=1e-9)
    assert node["translation"] == render["camera"]["position"] == list(camera["position"])
    assert np.linalg.norm(render["camera"]["forward"]) == pytest.approx(1) and np.linalg.norm(render["camera"]["up"]) == pytest.approx(1)
    sh3d = render["camera"]["sh3d"]  # the raw SH3D values recompute the pose (AC-05-2): forward = (-sin yaw cos pitch, -cos yaw cos pitch, -sin pitch)
    forward = (-math.sin(sh3d["yaw_rad"]) * math.cos(sh3d["pitch_rad"]), -math.cos(sh3d["yaw_rad"]) * math.cos(sh3d["pitch_rad"]),
               -math.sin(sh3d["pitch_rad"]))
    assert forward == pytest.approx(render["camera"]["forward"], abs=1e-9)
    assert (sh3d["x_cm"], sh3d["y_cm"], sh3d["z_cm"]) == pytest.approx(
        (camera["position"][0] * 100, -camera["position"][1] * 100, camera["position"][2] * 100))


def test_AC_11_4_a_camera_cannot_look_straight_up(tmp_path):
    with pytest.raises(ValueError, match="straight up or down"):
        fixturegen.make_package(tmp_path, camera={"position": (2, 2, 1), "forward": (0, 0, 1)})


@pytest.mark.parametrize("lens", ["pinhole", "normal", "fisheye", "spherical"])
def test_AC_16_1_the_lens_is_written_and_the_dof_only_for_the_normal_lens(tmp_path, lens):
    """`make_package(lens=...)` writes `camera.lens`, and `camera.dof` (the options' lens radius and focus distance) for the
    normal lens only, as the schema asks; every package is schema-valid, a Spherical one at its 2:1 size."""
    render, _ = load(fixturegen.make_package(tmp_path, lens=lens, lens_radius_m=0.05, focus_distance_m=3.0, width=64, height=32))
    jsonschema.Draft202012Validator(SCHEMA).validate(render)
    assert render["camera"]["lens"] == lens
    if lens == "normal":
        assert render["camera"]["dof"] == {"focusDistance_m": 3.0, "lensRadius_m": 0.05}
    else:
        assert "dof" not in render["camera"]
    assert (render["image"]["width"], render["image"]["height"]) == (64, 32)


def test_AC_16_1_the_default_package_is_a_pinhole_with_no_dof(tmp_path):
    render, _ = load(fixturegen.make_package(tmp_path))
    assert render["camera"]["lens"] == "pinhole" and "dof" not in render["camera"]
