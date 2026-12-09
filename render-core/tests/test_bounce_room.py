# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""tools/bounce_room.py (BL-115): the test room of the bounced-light checks is a valid contract package with one mesh
light and no point light, its two floor probes lie in the image and apart, and the camera sees the floor in them.
CPU renders of 320 x 240 at the draft preset."""
import json
import sys
from pathlib import Path

import jsonschema
import numpy as np
import pyluxcore
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import bounce_room  # noqa: E402
from sunroom_render.config import load_config  # noqa: E402
from sunroom_render.contract import load_package, read_package  # noqa: E402
from sunroom_render.devices import Probe  # noqa: E402
from sunroom_render.engine import RenderJob, RenderRequest  # noqa: E402
from sunroom_render.scene_loader import build_scene  # noqa: E402

SCHEMA = json.loads(
    (Path(__file__).resolve().parents[2] / "schema" / "sh3d_render.schema.json").read_text(encoding="utf-8"))
CONFIG = load_config()
NO_GPU = Probe(luxcore=pyluxcore.Version(), devices=[], optix=False, notes=[])
LIGHTINGS = ("ceiling", "bounce")
FLOOR_ALBEDO = {"ceiling": bounce_room.CEILING_FLOOR_ALBEDO, "bounce": bounce_room.Room().reflectance}
ALBEDO_TOLERANCE = 0.01  # of the linear albedo a pixel of a probe may differ from the floor's
PROBE_SHARE_MIN = 0.95  # of a probe's pixels that must show the floor's albedo
MIN_BOX_PX = 4  # a probe's box is at least this many pixels on each side
ROW_MARGIN = 2  # rows either side of the far wall's foot that the projection test leaves out


def floor_material(package):
    (floor,) = [m for m in package.gltf.json["materials"] if m["name"] == "floor"]
    return floor["pbrMetallicRoughness"]["baseColorFactor"]


@pytest.fixture(scope="module")
def rendered(tmp_path_factory):
    """Each lighting's package rendered once on the CPU (draft, no denoise, --measure): its path and measure.npz."""
    renders = {}
    for lighting in LIGHTINGS:
        folder = tmp_path_factory.mktemp(lighting)
        path = bounce_room.make_room(folder, lighting)
        job = RenderJob(RenderRequest(path, device="cpu", preset="draft", denoise=False, measure=True),
                        lambda event: None, CONFIG, NO_GPU)
        result = job.run()
        assert result["type"] == "done", result
        with np.load(folder / "measure.npz") as layers:
            renders[lighting] = (path, {name: layers[name] for name in layers.files})
    return renders


@pytest.mark.parametrize("lighting", LIGHTINGS)
def test_room_package_is_valid(tmp_path, lighting):
    path = bounce_room.make_room(tmp_path, lighting)
    assert path == tmp_path / f"{lighting}.sh3d_render.json"
    jsonschema.Draft202012Validator(SCHEMA).validate(json.loads(path.read_text(encoding="utf-8")))
    package = load_package(path)  # the schema again, the .glb's hash, and the glTF read
    assert len(package.render["lights"]["mesh"]) == 1
    assert package.render["lights"]["point"] == []
    assert package.render["environment"]["sun"]["enabled"] is False
    assert package.render["environment"]["sky"]["mode"] == "none"
    assert (package.render["image"]["width"], package.render["image"]["height"]) == (320, 240)
    _, stats = build_scene(package, tmp_path, CONFIG)  # LuxCore takes the scene: the light matches geometry
    assert (stats.mesh_lights, stats.point_lights, stats.sun) == (1, 0, False)
    assert stats.notes == ()


@pytest.mark.parametrize("lighting", LIGHTINGS)
def test_the_light_faces_into_the_room(tmp_path, lighting):
    """LuxCore emits from the front face only: the ceiling light faces down, the cove strip faces up."""
    package = load_package(bounce_room.make_room(tmp_path, lighting))
    (light,) = package.render["lights"]["mesh"]
    assert light["visibleToCamera"] is False
    prims = [p for p in package.gltf.primitives if p.node == light["node"] and p.material == light["material"]]
    assert len(prims) == 1
    faces = prims[0].positions[prims[0].indices]
    geometric = np.cross(faces[:, 1] - faces[:, 0], faces[:, 2] - faces[:, 0])
    sign = {"ceiling": -1, "bounce": 1}[lighting]
    assert np.all(sign * geometric[:, 2] > 0) and np.all(sign * prims[0].normals[:, 2] > 0.99)


def test_floor_albedo_defaults_and_override(tmp_path):
    """None keeps the lighting's own floor (0.5 under the ceiling light, the reflectance in the bounce room); a number
    replaces it. The other surfaces are black under the ceiling light and the reflectance in the bounce room."""
    room = bounce_room.Room()
    for lighting, floor in (("ceiling", 0.5), ("bounce", room.reflectance)):
        assert floor_material(load_package(bounce_room.make_room(tmp_path / lighting, lighting)))[:3] == [floor] * 3
    assert floor_material(load_package(bounce_room.make_room(tmp_path / "c3", "ceiling", floor_albedo=0.3)))[:3] == [0.3] * 3
    assert floor_material(load_package(bounce_room.make_room(tmp_path / "b3", "bounce", floor_albedo=0.3)))[:3] == [0.3] * 3
    colours = {lighting: {m["name"]: m["pbrMetallicRoughness"]["baseColorFactor"][:3]
                          for m in load_package(bounce_room.make_room(tmp_path / f"all-{lighting}", lighting)).gltf.json["materials"]}
               for lighting in LIGHTINGS}
    assert all(c == [0, 0, 0] for name, c in colours["ceiling"].items() if name not in ("floor", "ground"))
    assert all(c == [room.reflectance] * 3 for name, c in colours["bounce"].items() if name != "ground")
    with pytest.raises(ValueError):
        bounce_room.make_room(tmp_path / "x", "sunny")


@pytest.mark.parametrize("lighting", LIGHTINGS)
def test_probe_boxes_lie_in_the_image_and_apart(tmp_path, lighting):
    path = bounce_room.make_room(tmp_path, lighting)
    boxes = bounce_room.probe_boxes(path)
    assert set(boxes) == {"under", "open"}
    for x0, y0, x1, y1 in boxes.values():
        assert 0 <= x0 and x1 <= 320 and 0 <= y0 and y1 <= 240
        assert x1 - x0 >= MIN_BOX_PX and y1 - y0 >= MIN_BOX_PX
    (ax0, ay0, ax1, ay1), (bx0, by0, bx1, by1) = boxes["under"], boxes["open"]
    assert ax1 <= bx0 or bx1 <= ax0 or ay1 <= by0 or by1 <= ay0, "the boxes overlap"


def test_the_far_wall_meets_the_floor_where_the_camera_says(rendered):
    """Under the ceiling light the floor is the only surface with an albedo (0.5, the walls are black), so the foot of
    the far wall shows in the albedo layer as a step from 0.5 to 0 at the row the camera projects it to: the projection
    `probe_boxes` rests on matches LuxCore's pinhole."""
    path, layers = rendered["ceiling"]
    room = bounce_room.Room()
    (column, row), = bounce_room.project_points(path, [(room.size[0], room.under[1], 0.0)])
    albedo = layers["albedo"][..., 0]
    middle = int(column)
    floor_side, wall_side = albedo[int(row) + ROW_MARGIN:, middle], albedo[:int(row) - ROW_MARGIN, middle]
    assert 0 < int(row) - ROW_MARGIN and int(row) + ROW_MARGIN < albedo.shape[0], "the wall's foot is in the image"
    assert np.all(np.abs(floor_side - bounce_room.CEILING_FLOOR_ALBEDO) < ALBEDO_TOLERANCE), (row, floor_side)
    assert np.all(wall_side < ALBEDO_TOLERANCE), (row, wall_side)


@pytest.mark.parametrize("lighting", LIGHTINGS)
def test_probes_see_the_floor(rendered, lighting):
    path, layers = rendered[lighting]
    albedo = layers["albedo"]
    for name, (x0, y0, x1, y1) in bounce_room.probe_boxes(path).items():
        box = albedo[y0:y1, x0:x1]
        on_floor = np.all(np.abs(box - FLOOR_ALBEDO[lighting]) <= ALBEDO_TOLERANCE, axis=-1)
        assert on_floor.mean() >= PROBE_SHARE_MIN, (lighting, name, on_floor.mean(), box.reshape(-1, 3)[:3])
