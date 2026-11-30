# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The lenses (AC-16-1, AC-16-2, AC-05-1): which of the contract's lenses LuxCore draws and with which camera properties,
the pixel angle and the blur at infinity, the notes, and the horizon `tools/lens_check.py` expects."""
import json
import math
import sys
from pathlib import Path

import numpy as np
import pytest

from sunroom_render import lenses, sky_colour
from sunroom_render.config import load_config
from sunroom_render.lenses import (FISHEYE, FISHEYE_NOTE, NORMAL, PINHOLE, SPHERICAL, blur_at_infinity_px, camera_props,
                                   lens_notes, pixel_angle_rad, rendered_lens)

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import lens_check  # noqa: E402  (the horizon scene and where its horizon lies, on the CPU and the GPU)

CONFIG = load_config()
IMAGE = {"width": 1024, "height": 768}
DOF = {"focusDistance_m": 2.5, "lensRadius_m": 0.01}  # SH3D's defaults, as the exporter writes them
POSITION, FORWARD, UP = [1.0, -2.0, 1.5], [0.0, -1.0, 0.0], [0.0, 0.0, 1.0]


def camera(lens, dof=None):
    """The package's `camera` block, 63 degrees across, with `dof` for the normal lens (the schema's rule)."""
    block = {"lens": lens, "position": POSITION, "forward": FORWARD, "up": UP, "horizontalFov_deg": 63.0}
    if lens == NORMAL:
        block["dof"] = dict(DOF if dof is None else dof)
    return block


def test_AC_16_1_the_normal_lens_is_the_perspective_camera_with_the_packages_thin_lens():
    pinhole = camera_props(camera(PINHOLE), IMAGE)
    props = camera_props(camera(NORMAL), IMAGE)
    assert props["type"] == "perspective"
    assert props["lensradius"] == DOF["lensRadius_m"]
    assert props["focaldistance"] == DOF["focusDistance_m"]
    assert props["autofocus.enable"] is False
    assert not [name for name in props if name.startswith("bokeh")]  # a round aperture
    # everything else is the pinhole's, the field of view and the one-pixel screen window included
    assert props["fieldofview"] == pinhole["fieldofview"] == 63.0
    assert props["screenwindow"] == pinhole["screenwindow"]
    for name in ("lookat.orig", "lookat.target", "up"):
        assert props[name] == pinhole[name]
    assert set(props) - set(pinhole) == {"focaldistance", "autofocus.enable"}


@pytest.mark.parametrize("lens", [PINHOLE, FISHEYE])
def test_AC_16_1_every_other_lens_sets_the_lens_radius_to_0(lens):
    """Set, not left out: a scene kept from a depth-of-field job loses its blur with the next job's camera."""
    props = camera_props(camera(lens), IMAGE)
    assert props["lensradius"] == 0.0
    assert props["type"] == "perspective"
    assert {name: value for name, value in props.items() if name != "lensradius"} == {
        "type": "perspective", "lookat.orig": POSITION, "lookat.target": [1.0, -3.0, 1.5], "up": UP,
        "fieldofview": 63.0, "screenwindow": lenses.screen_window(1024, 768)}


def test_AC_16_2_the_spherical_lens_is_lux_cores_environment_camera_at_360_degrees():
    props = camera_props(camera(SPHERICAL), {"width": 64, "height": 32})
    assert props == {"type": "environment", "environment.degrees": 360.0, "lookat.orig": POSITION,
                     "lookat.target": [1.0, -3.0, 1.5], "up": UP}
    for name in ("fieldofview", "screenwindow", "lensradius", "focaldistance"):
        assert name not in props


def test_AC_05_1_the_fisheye_renders_as_the_default_lens_with_its_note():
    assert FISHEYE_NOTE == "fisheye lens rendered as pinhole"
    assert rendered_lens(camera(FISHEYE)) == PINHOLE
    assert camera_props(camera(FISHEYE), IMAGE) == camera_props(camera(PINHOLE), IMAGE)
    assert lens_notes({"camera": camera(FISHEYE)}) == [FISHEYE_NOTE]
    for lens in (PINHOLE, NORMAL, SPHERICAL):
        assert rendered_lens(camera(lens)) == lens
        assert lens_notes({"camera": camera(lens)}) == []


def test_AC_05_1_a_camera_with_no_lens_is_the_default_lens():
    """The schema requires `camera.lens`; the hand-built packages of the loader's tests leave it out."""
    bare = {key: value for key, value in camera(PINHOLE).items() if key != "lens"}
    assert rendered_lens(bare) == PINHOLE
    assert camera_props(bare, IMAGE) == camera_props(camera(PINHOLE), IMAGE)
    assert lens_notes({"camera": bare}) == [] and blur_at_infinity_px(bare, IMAGE) == 0


def test_AC_16_1_the_blur_at_infinity_is_the_lens_radius_over_the_focus_in_pixels():
    # 0.01 m over 2.5 m is 4 mrad; a pixel of 63 degrees over 1024 is 1.07 mrad: 3.7 pixels, rounded up
    assert blur_at_infinity_px(camera(NORMAL), IMAGE) == 4
    assert blur_at_infinity_px(camera(NORMAL, {"focusDistance_m": 2.5, "lensRadius_m": 0.1}), IMAGE) == 38
    assert blur_at_infinity_px(camera(PINHOLE), IMAGE) == 0
    assert blur_at_infinity_px(camera(FISHEYE), IMAGE) == 0
    assert blur_at_infinity_px(camera(SPHERICAL), IMAGE) == 0
    assert blur_at_infinity_px(camera(NORMAL, {"focusDistance_m": 2.5, "lensRadius_m": 0.0}), IMAGE) == 0


def test_AC_16_1_a_lens_radius_of_0_is_the_pinhole_and_divides_by_nothing():
    """Review focus 4: the schema allows `dof.lensRadius_m` 0 (a minimum, not an exclusive one)."""
    flat = camera(NORMAL, {"focusDistance_m": 2.5, "lensRadius_m": 0.0})
    with np.errstate(all="raise"):
        assert blur_at_infinity_px(flat, IMAGE) == 0
        props = camera_props(flat, IMAGE)
    assert props["lensradius"] == 0.0
    assert props == camera_props(camera(PINHOLE), IMAGE)  # no focus distance, no autofocus: the pinhole's own


def test_AC_16_1_a_pixel_is_the_horizontal_field_of_view_over_the_width_and_a_panoramas_is_a_turn_over_it():
    assert pixel_angle_rad(camera(PINHOLE), IMAGE) == pytest.approx(math.radians(63.0) / 1024)
    assert pixel_angle_rad(camera(NORMAL), IMAGE) == pixel_angle_rad(camera(PINHOLE), IMAGE)
    assert pixel_angle_rad(camera(FISHEYE), IMAGE) == pixel_angle_rad(camera(PINHOLE), IMAGE)
    assert pixel_angle_rad(camera(SPHERICAL), {"width": 64, "height": 32}) == pytest.approx(2 * math.pi / 64)


def test_AC_16_2_the_horizon_lies_where_lens_check_expects_on_the_cpu():
    """The environment camera puts the horizon one row below the middle row on the CPU (the GPU's is exact: the same
    tool checks it on Windows). The scene is `lens_check`'s, drawn through `scene_loader.apply_camera`."""
    assert lens_check.HORIZON_ROW_OFFSET == {"gpu": 0, "cpu": 1}
    assert lens_check.expected_row("cpu", 64) == 17.0 == lens_check.expected_row("gpu", 64) + 1
    bar = CONFIG.tunables["checks"]["horizonErrorMax_rows"]
    assert lens_check.horizon_row("cpu", 64) == pytest.approx(lens_check.expected_row("cpu", 64), abs=bar)


def test_BL_008_the_sky_colour_error_is_the_panoramas_picture_against_sky_colour_image_on_the_cpu():
    """`lens_check.sky_colour_error`: the sky picture seen through the environment camera against `sky_colour_image` (the
    pixels inside the colour blocks, as test_BL_008_AC_12_3_the_equirect_sky_colour_matches_the_rendered_sky measures it):
    a few thousandths on the CPU at 64 x 32, far inside `checks.skyColourErrorMax`."""
    error = lens_check.sky_colour_error("cpu", 64)
    assert 0 <= error <= CONFIG.tunables["checks"]["skyColourErrorMax"]


def test_BL_008_the_sky_colour_error_ignores_a_pixel_the_film_gave_an_extra_sample_and_counts_a_shared_one():
    """LuxCore's film now and then reads one pixel at (1 + 1/32) of its colour (an extra sample at 32 samples): an error of
    0.03125 of full scale on a blue pixel, which is no mapping fault. `shared_error` counts an error only where the pixels
    beside it carry it too: one pixel is 0, a 3 x 3 patch counts in full, and only the pixels inside a block count."""
    error = np.zeros((20, 30))
    inside = np.ones((20, 30), dtype=bool)
    error[8, 12] = 0.03125
    assert lens_check.shared_error(error, inside) == 0.0
    error[7:10, 11:14] = 0.03125  # a whole 3 x 3 neighbourhood
    assert lens_check.shared_error(error, inside) == 0.03125
    error[:] = 0
    error[0, 0] = error[0, 1] = error[1, 0] = error[1, 1] = 0.5  # a corner patch: the image's edge stands for what lies beyond
    assert lens_check.shared_error(error, inside) == 0.5
    outside = inside.copy()
    outside[7:10, 11:14] = False
    error[:] = 0
    error[7:10, 11:14] = 0.2  # an error only where nothing counts
    assert lens_check.shared_error(error, outside) == 0.0
    assert math.isnan(lens_check.shared_error(error, np.zeros((20, 30), dtype=bool)))


def test_BL_008_the_sky_colour_error_is_the_mapping_and_colour_error_and_not_the_films_stray_pixels():
    """The error of the picture through the environment camera against `sky_colour_image` is about 1e-4 of full scale, run after
    run, at 64 x 32 (the maximum over every pixel inside a block was 0.002 to 0.004 and one run in twenty 0.18: LuxCore's film
    gives a pixel an extra sample now and then), and a mapping off by anything the pixels share (rows mirrored) is far over the
    bar."""
    for _ in range(20):
        assert lens_check.sky_colour_error("cpu", 64) <= 0.001


def test_BL_008_a_wrong_mapping_is_far_over_the_sky_colour_bar(monkeypatch):
    real = sky_colour.camera_rays
    monkeypatch.setattr(sky_colour, "camera_rays", lambda camera, width, height: real(camera, width, height)[::-1])
    assert lens_check.sky_colour_error("cpu", 64) > 10 * CONFIG.tunables["checks"]["skyColourErrorMax"]


def test_BL_008_lens_check_passes_on_the_cpu(capsys):
    """The tool's own run: `main(["--device", "cpu", "--width", "64"])` returns 0 and its JSON line marks every check
    passed (the shape, the horizon and, since BL-008, the sky colour)."""
    assert lens_check.main(["--device", "cpu", "--width", "64"]) == 0
    report = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert report["device"] == "cpu" and set(report["checks"]) == {"shape", "horizon", "skyColour"}
    assert all(check["pass"] is True for check in report["checks"].values()), report
    assert report["checks"]["skyColour"]["bar"] == CONFIG.tunables["checks"]["skyColourErrorMax"]
    assert report["checks"]["skyColour"]["error"] <= report["checks"]["skyColour"]["bar"]
