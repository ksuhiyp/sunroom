# SPDX-License-Identifier: GPL-2.0-or-later
"""lamp_views.py (UC-41, AC-11-4): the SH3D view to camera conversion, a lamp's height in pixels and how much of it a
camera sees, and the coverage of the lamp classes across views. Run with render-core/.venv/bin/pytest (NumPy and
sunroom_render come from that venv; the fixture packages from render-core/tests/fixturegen.py)."""
import json
import math
import sys
from pathlib import Path

import numpy as np
import pytest

import lamp_views

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "render-core" / "tests"))
import fixturegen  # noqa: E402

PREV_RUN = "AppData/Local/Sunroom/compare/20261123-005036"  # the 23 Nov run, read only, in any Windows user's profile
PREV = next(iter(sorted(Path("/mnt/c/Users").glob("*/" + PREV_RUN))), Path("/mnt/c/Users/<user>") / PREV_RUN)
WIDTH, HEIGHT = 1024, 768  # the comparison's image size
# A camera in the fixture room that looks south along -Y at the bare lamp's stick, 1.5 m away (2.0, 2.0, 2.3 is its source)
STICK_CAMERA = {"position": [2.0, 3.5, 2.21], "forward": [0.0, -1.0, 0.0], "up": [0.0, 0.0, 1.0], "horizontalFov_deg": 63.0}
STICK_HEIGHT_M = 0.15  # the bare stick runs from 15 cm to 1.5 cm under the source
STICK_FACES_M = (1.49, 1.51)  # the stick's near and far faces from the camera, which looks at its 2 cm square
TUNABLES = None  # loaded once by `tunables()`


def tunables():
    global TUNABLES
    if TUNABLES is None:
        from sunroom_render.config import load_config
        TUNABLES = load_config().tunables
    return TUNABLES


def camera_from_sh3d(block: dict) -> dict:
    """What lamp_views makes of the `camera.sh3d` block a package carries."""
    return lamp_views.sh3d_view_to_camera(block["x_cm"], block["y_cm"], block["z_cm"], block["yaw_rad"], block["pitch_rad"],
                                          block["fieldOfView_rad"])


def assert_same_camera(made: dict, camera: dict, label: str):
    assert made["position"] == pytest.approx(camera["position"], abs=1e-9), label
    assert made["forward"] == pytest.approx(camera["forward"], abs=1e-9), label
    assert made["up"] == pytest.approx(camera["up"], abs=1e-9), label
    assert made["horizontalFov_deg"] == pytest.approx(camera["horizontalFov_deg"], abs=1e-9), label


def test_UC_41_the_view_conversion_matches_the_fixture(tmp_path):
    for name, options in (("default", {}), ("lamp camera", {"camera": fixturegen.LAMP_CAMERA})):
        render = json.loads(fixturegen.make_package(tmp_path / name.replace(" ", "-"), **options).read_text())
        assert_same_camera(camera_from_sh3d(render["camera"]["sh3d"]), render["camera"], name)


def test_UC_41_the_view_conversion_is_SH3Ds_own_formula():
    # x, y, z in centimetres (y is SH3D's, south positive); yaw, pitch and the field of view in radians, as SH3D stores them
    camera = lamp_views.sh3d_view_to_camera(100.0, 250.0, 160.0, math.pi / 2, math.radians(10), math.radians(80))
    assert camera["position"] == pytest.approx([1.0, -2.5, 1.6])
    pitch = math.radians(10)
    assert camera["forward"] == pytest.approx([-math.cos(pitch), 0.0, -math.sin(pitch)], abs=1e-12)  # yaw 90 degrees: -X
    assert np.dot(camera["up"], camera["forward"]) == pytest.approx(0.0, abs=1e-12)
    assert np.linalg.norm(camera["up"]) == pytest.approx(1.0) and camera["up"][2] > 0
    assert camera["horizontalFov_deg"] == pytest.approx(80.0)
    with pytest.raises(ValueError, match="straight up or down"):
        lamp_views.sh3d_view_to_camera(0, 0, 100, 0.3, math.pi / 2, 1.0)


@pytest.mark.skipif(not PREV.is_dir(), reason="the 23 Nov comparison run is not on this machine")
def test_UC_41_the_view_conversion_matches_the_golden_packages_of_the_23_Nov_run():
    packages = sorted(PREV.glob("*/gpu/scene.sh3d_render.json"))
    assert len(packages) >= 4
    for path in packages:
        camera = json.loads(path.read_text(encoding="utf-8"))["camera"]
        assert_same_camera(camera_from_sh3d(camera["sh3d"]), camera, path.parts[-3])


def test_UC_41_height_in_pixels_of_a_known_box(tmp_path):
    path = fixturegen.make_package(tmp_path, lamp_body="bare", sun=False, width=WIDTH, height=HEIGHT)
    lamps = lamp_views.lamp_report(path, STICK_CAMERA, tunables())
    assert [lamp["objectId"] for lamp in lamps] == ["pieceOfFurniture-lamp-1"]
    focal_px = (WIDTH / 2) / math.tan(math.radians(63.0) / 2)
    near, far = STICK_FACES_M
    assert lamps[0]["inView"]
    # a 15 cm stick at 1.49 to 1.51 m: its box is as tall as its nearest face shows it, within the 2 cm of its depth
    assert focal_px * STICK_HEIGHT_M / far - 0.01 <= lamps[0]["heightPx"] <= focal_px * STICK_HEIGHT_M / near + 0.01
    # the same stick twice as far away is half as tall
    farther = {**STICK_CAMERA, "position": [2.0, 5.0, 2.21]}
    assert lamp_views.lamp_report(path, farther, tunables())[0]["heightPx"] == pytest.approx(lamps[0]["heightPx"] / 2, rel=0.03)
    # a package with fewer pixels has fewer: the image size is the package's
    small = fixturegen.make_package(tmp_path / "small", lamp_body="bare", sun=False, width=WIDTH // 2, height=HEIGHT // 2)
    assert lamp_views.lamp_report(small, STICK_CAMERA, tunables())[0]["heightPx"] == pytest.approx(lamps[0]["heightPx"] / 2, abs=0.01)  # heightPx is rounded to 0.01 px


def test_UC_41_a_lamp_behind_a_wall_is_not_visible(tmp_path):
    path = fixturegen.make_package(tmp_path, lamp_body="glass", sun=False, width=WIDTH, height=HEIGHT)
    inside = {"position": [2.0, 3.5, 1.5], "forward": [0.0, -1.5, 0.8], "up": [0.0, 0.0, 1.0], "horizontalFov_deg": 63.0}
    seen = lamp_views.lamp_report(path, inside, tunables())[0]
    assert seen["inView"] and seen["visible"] >= 0.9, seen
    # the same lamp from outside the north wall (y = 4), the wall between: in the frame, not seen
    outside = {"position": [2.0, 6.0, 2.0], "forward": [0.0, -1.0, 0.05], "up": [0.0, 0.0, 1.0], "horizontalFov_deg": 63.0}
    hidden = lamp_views.lamp_report(path, outside, tunables())[0]
    assert hidden["inView"] and hidden["visible"] == 0.0, hidden
    # a camera that looks away from it sees none of it, and says so
    away = {**inside, "forward": [0.0, 1.0, 0.0]}
    gone = lamp_views.lamp_report(path, away, tunables())[0]
    assert not gone["inView"] and gone["visible"] == 0.0 and gone["heightPx"] == 0.0, gone


def test_UC_41_a_report_names_the_lamp_its_class_and_its_sources_kinds(tmp_path):
    path = fixturegen.make_package(tmp_path, lamp_body="two-globes", lamp_sources=2, sun=False)
    lamp = lamp_views.lamp_report(path, None, tunables())[0]  # None: the package's own camera
    assert lamp["objectId"] == "pieceOfFurniture-lamp-1"
    assert lamp["kinds"] == ["cover", "cover"]
    assert lamp["detail"] == "inside glass"
    assert set(lamp) >= {"objectId", "name", "detail", "kinds", "heightPx", "inView", "visible"}


def row(object_id, detail, height_px, visible):
    return {"objectId": object_id, "name": object_id, "detail": detail, "kinds": ["cover"], "heightPx": height_px,
            "inView": True, "visible": visible}


def test_UC_41_coverage_counts_lamps_per_class_across_views():
    glass, mixed, shade = "inside glass", "glass plus opaque", "open shade or hood"
    views = [
        [row("a", glass, 55.0, 0.8), row("b", glass, 39.9, 0.9), row("c", mixed, 120.0, 0.49), row("d", shade, 40.0, 0.5)],
        [row("a", glass, 90.0, 1.0), row("e", glass, 41.0, 0.6), row("c", mixed, 60.0, 0.5), row("f", shade, 20.0, 1.0)],
        [row("g", glass, 80.0, 0.2), row("g", glass, 10.0, 0.9)],  # big and hidden in one view, seen but small in the other
    ]
    counted = lamp_views.coverage(views)
    assert counted == {glass: ["a", "e"], mixed: ["c"], shade: ["d"], "bare": [], "nearly closed": []}
    assert lamp_views.LAMP_MIN_PX == 40 and lamp_views.LAMP_VISIBLE_MIN == 0.5  # spec 5.7, and the recon's visible share


def test_UC_41_the_command_line_takes_views_in_radians_and_prints_the_reports(tmp_path, capsys):
    path = fixturegen.make_package(tmp_path, lamp_body="glass", sun=False, width=WIDTH, height=HEIGHT)
    view = "200,-350,150,0,-0.4,1.0995574"  # x, y, z in cm, yaw, pitch (negative looks up), field of view in radians
    assert lamp_views.parse_view(view) == pytest.approx((200, -350, 150, 0, -0.4, 1.0995574))
    with pytest.raises(ValueError, match="six numbers"):
        lamp_views.parse_view("1,2,3")
    assert lamp_views.main([str(path.parent), "--view", view, "--view", "200,-350,150,3.14159,-0.4,1.0995574"]) == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["image"] == {"width": WIDTH, "height": HEIGHT}
    assert [v["view"] for v in printed["views"]] == [
        {"x_cm": 200, "y_cm": -350, "z_cm": 150, "yaw": 0, "pitch": -0.4, "fov": 1.0995574},
        {"x_cm": 200, "y_cm": -350, "z_cm": 150, "yaw": 3.14159, "pitch": -0.4, "fov": 1.0995574}]
    assert printed["views"][0]["camera"]["position"] == pytest.approx([2.0, 3.5, 1.5])
    assert printed["views"][0]["lamps"][0]["inView"] and not printed["views"][1]["lamps"][0]["inView"]
    assert printed["coverage"].keys() >= {"inside glass", "bare"}
