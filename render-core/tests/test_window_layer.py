# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The window id and the window layer (Plan 9, window and sky, Task 8; spec §3.2, decision D6): the glass of doors and
windows (`extras.sh3d.windowGlass`, plugin 0.4.2) gets its own material id, `materials.WINDOW_GLASS_ID`, every other glass
keeps `materials.GLASS_ID`; the white point's glass layer counts both, and a job whose scene has window glass carries
`window_mask`, the window coverage (`engine.window_coverage`), in its images. CPU Draft renders of the tiny fixture room."""
import math
import subprocess
import sys

import numpy as np
import pytest

import fixturegen
from sunroom_render import materials
from sunroom_render.config import load_config
from sunroom_render.contract import load_package
from sunroom_render.engine import window_coverage
from sunroom_render.linear_image import LinearImage
from sunroom_render.scene_loader import build_scene

CONFIG = load_config()
GLASS = {"pbrMetallicRoughness": {"baseColorFactor": [0.82, 0.82, 0.82, 1.0]},
         "extensions": {"KHR_materials_transmission": {"transmissionFactor": 1.0}},
         "extras": {"sh3d": {"kind": "glass"}}}


def pane_box(width=fixturegen.WIDTH, height=fixturegen.HEIGHT):
    """The fixture window's box in pixels, (x0, x1, y0, y1), from the default camera (pinhole, looking south along -Y)."""
    cx, cy, cz = fixturegen.CAMERA
    focal = (width / 2) / math.tan(math.radians(fixturegen.HORIZONTAL_FOV_DEG) / 2)
    x0, x1, z0, z1 = fixturegen.WINDOW
    def u(x): return width / 2 + focal * (x - cx) / cy
    def v(z): return height / 2 - focal * (z - cz) / cy
    return u(x0), u(x1), v(z1), v(z0)


# LuxCore's pixel filter splats each sample into the pixels round it, MATERIAL_ID's too, so the film sees a pane up to this
# many pixels wider than its geometric box on every side (the figure sky_layers' `sunMargin_px` uses for the sun's disc;
# measured here: the fixture's window id reached 1.6 px past the box at Draft)
FILTER_SPREAD_PX = 2


def regions(box, width=fixturegen.WIDTH, height=fixturegen.HEIGHT):
    """(inside the box shrunk by 2 px, 3 px or more outside the pane as the film sees it: the box grown by
    FILTER_SPREAD_PX), as boolean (height, width) arrays of pixel centres."""
    x0, x1, y0, y1 = box
    xs, ys = np.meshgrid(np.arange(width) + 0.5, np.arange(height) + 0.5)
    inside = (xs >= x0 + 2) & (xs <= x1 - 2) & (ys >= y0 + 2) & (ys <= y1 - 2)
    margin = 3 + FILTER_SPREAD_PX
    near = (xs > x0 - margin) & (xs < x1 + margin) & (ys > y0 - margin) & (ys < y1 + margin)
    return inside, ~near


def run_cli(json_path, *extra):
    run = subprocess.run([sys.executable, "-m", "sunroom_render", "render", str(json_path), "--device", "cpu", *extra],
                         capture_output=True, text=True, timeout=600)
    assert run.returncode == 0, run.stdout[-500:] + run.stderr[-500:]
    return json_path.parent


@pytest.fixture(scope="module")
def flagged_job(tmp_path_factory):
    path = fixturegen.make_package(tmp_path_factory.mktemp("flagged"), window_glass=True)
    return run_cli(path, "--measure")


def test_window_glass_gets_its_own_id():
    flagged = {**GLASS, "extras": {"sh3d": {"kind": "glass", "windowGlass": True}}}
    assert materials.material_props("w", flagged, {}, CONFIG.tunables)["scene.materials.w.id"] == 4245
    assert materials.material_props("g", GLASS, {}, CONFIG.tunables)["scene.materials.g.id"] == 4244
    assert materials.WINDOW_GLASS_ID == 4245 and materials.GLASS_ID == 4244


@pytest.mark.parametrize("extras", [None, [], ["windowGlass"], "sh3d", 7, {"sh3d": None}, {"sh3d": ["windowGlass"]},
                                    {"sh3d": "windowGlass"}, {"sh3d": 7}, {"sh3d": {}}])
def test_a_material_whose_extras_are_not_objects_is_not_window_glass_and_does_not_raise(extras):
    """`extras` and `extras.sh3d` of a package from elsewhere may be any JSON: the flag is read where it is an object,
    and a malformed one is no flag (plugin/tools/validate_package.py names such a material), not an AttributeError."""
    mat = {**GLASS, "extras": extras}
    assert materials.is_window_glass(mat) is False
    assert materials._is_mirror(mat) is False
    assert materials.material_props("m", mat, {}, CONFIG.tunables)["scene.materials.m.id"] == 4244


def test_a_material_without_extras_is_not_window_glass():
    bare = {key: value for key, value in GLASS.items() if key != "extras"}
    assert materials.is_window_glass(bare) is False and materials._is_mirror(bare) is False
    assert materials.is_window_glass({**GLASS, "extras": {"sh3d": {"kind": "glass", "windowGlass": 1}}}) is False


def test_only_window_glass_scene_still_has_glass(tmp_path, flagged_job):
    package = load_package(fixturegen.make_package(tmp_path / "package", window_glass=True))
    _, stats = build_scene(package, tmp_path / "work", CONFIG)
    assert stats.glass and stats.window_glass
    _, plain = build_scene(load_package(fixturegen.make_package(tmp_path / "plain")), tmp_path / "work2", CONFIG)
    assert plain.glass and not plain.window_glass
    with np.load(flagged_job / "measure.npz") as measure:
        glass = measure["glass"]
    inside, outside = regions(pane_box())
    assert inside.sum() > 100
    assert glass[inside].min() == 1  # the white point's glass layer: the pane is left out of W as before


def test_window_mask_covers_the_pane_only(flagged_job):
    image = LinearImage.load(flagged_job / "final.npz")
    assert image.window_mask is not None
    assert image.window_mask.shape == (fixturegen.HEIGHT, fixturegen.WIDTH) and image.window_mask.dtype == np.float32
    inside, outside = regions(pane_box())
    assert image.window_mask[inside].min() >= 0.99
    assert outside.sum() > 1000 and image.window_mask[outside].max() == 0


def test_window_coverage_fills_preview_holes():
    rng = np.random.default_rng(11)
    truth = np.zeros((48, 64), dtype=np.float32)
    truth[10:40, 8:56] = 1
    thinned = truth * (rng.random(truth.shape) > 0.15)
    coverage = window_coverage(thinned)
    assert coverage.dtype == np.float32 and coverage.shape == truth.shape
    assert coverage.min() >= 0 and coverage.max() <= 1
    assert coverage[12:38, 10:54].min() >= 0.99  # the pane shrunk by 2 px
    far = np.ones_like(truth, dtype=bool)
    far[7:43, 5:59] = False  # 3 px or more outside the pane
    assert coverage[far].max() == 0


def test_unflagged_package_has_no_window_mask(tmp_path):
    folder = run_cli(fixturegen.make_package(tmp_path / "plain"))
    with np.load(folder / "final.npz") as archive:
        assert "window_mask" not in archive.files
    assert LinearImage.load(folder / "final.npz").window_mask is None


def test_a_night_job_has_no_view_exposure(tmp_path):
    """Spec D5 and section 3.2 are the daytime view: a job whose sun is off (`environment.sun.enabled` false) records no
    window_mask, so its final.png, its previews and any re-tone of its final.npz tone as an image without window glass
    does, byte for byte (`viewFactor` None, as for a scene without window glass)."""
    folder = run_cli(fixturegen.make_package(tmp_path / "night", sun=False, window_glass=True))
    with np.load(folder / "final.npz") as archive:
        assert "window_mask" not in archive.files
    image = LinearImage.load(folder / "final.npz")
    assert image.tone_record["viewFactor"] is None
    from PIL import Image
    from sunroom_render import tone
    rgb, _ = tone.display(image, image.tone_record["exposureEV"], CONFIG.tunables)
    np.testing.assert_array_equal(rgb, np.asarray(Image.open(folder / "final.png").convert("RGB")))


def test_engine_keeps_the_window_layer_by_day_only():
    from sunroom_render.engine import LightLayers, window_mask_of
    window = np.ones((2, 2), dtype=np.float32)
    zeros = np.zeros((2, 2, 3), dtype=np.float32)
    light = LightLayers(zeros, zeros, zeros, zeros, window=window)
    assert window_mask_of(light, daylight=True) is window
    assert window_mask_of(light, daylight=False) is None
    assert window_mask_of(None, daylight=True) is None
