# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The window seen in a mirror (MT8, P2-10 Task 6c): the window layer, read from the film's first-hit MATERIAL_ID, missed a
door's or window's glass seen in a mirror, so the garden in Tiny Flat's mirror was toned at the room's exposure. A day job
whose scene has window glass and a mirror now runs `mirror_view.window_layer`, a one-sample CPU pass on its own scene, and its
window layer covers the mirror's pixels that show window glass. CPU renders of the fixture room with a full-length mirror on
the north wall, seen with the window behind the camera (fixturegen.NORTH_MIRROR_CAMERA)."""
import math
import subprocess
import sys

import numpy as np
import pyluxcore
import pytest
from PIL import Image

import fixturegen
from sunroom_render import devices, mirror_view, tone
from sunroom_render.config import load_config
from sunroom_render.contract import load_package
from sunroom_render.devices import Probe
from sunroom_render.engine import RenderJob, RenderRequest
from sunroom_render.linear_image import LinearImage
from sunroom_render.scene_cache import SceneCache
from sunroom_render.scene_loader import build_scene

CONFIG = load_config()
WIDTH, HEIGHT = 128, 96  # the fixture's 64 x 48 shows the window in the mirror about 17 px wide: too few to judge
NO_GPU = Probe(luxcore=pyluxcore.Version(), devices=[], optix=False, notes=[])
NORTH = {"mirror": True, "mirror_wall": "north", "window_glass": True, "camera": fixturegen.NORTH_MIRROR_CAMERA,
         "width": WIDTH, "height": HEIGHT}


def mirrored_pane_box():
    """The window's box in pixels, (x0, x1, y0, y1), as NORTH_MIRROR_CAMERA sees it in the north mirror: the window seen
    from the camera's image in the mirror's plane, so at the camera's distance to the mirror plus the plane's to the
    window, (D - MIRROR_Y) - y + (D - MIRROR_Y). The whole window lies inside the mirror's reflection (NORTH_MIRROR)."""
    cx, cy, cz = fixturegen.NORTH_MIRROR_CAMERA["position"]
    plane = fixturegen.ROOM[1] - fixturegen.MIRROR_Y
    distance = (plane - cy) + plane
    focal = (WIDTH / 2) / math.tan(math.radians(fixturegen.NORTH_MIRROR_CAMERA["fov_deg"]) / 2)
    x0, x1, z0, z1 = fixturegen.WINDOW
    def u(x): return WIDTH / 2 + focal * (x - cx) / distance  # the camera looks along +Y: +X is to its right
    def v(z): return HEIGHT / 2 - focal * (z - cz) / distance
    return u(x0), u(x1), v(z1), v(z0)


def regions(box):
    """(inside the box shrunk by 2 px, 5 px or more outside it), boolean (HEIGHT, WIDTH) arrays of pixel centres, as
    test_window_layer.regions draws them (the pixel filter's 2 px spread and window_coverage's 3 px reach)."""
    x0, x1, y0, y1 = box
    xs, ys = np.meshgrid(np.arange(WIDTH) + 0.5, np.arange(HEIGHT) + 0.5)
    inside = (xs >= x0 + 2) & (xs <= x1 - 2) & (ys >= y0 + 2) & (ys <= y1 - 2)
    near = (xs > x0 - 5) & (xs < x1 + 5) & (ys > y0 - 5) & (ys < y1 + 5)
    return inside, ~near


def run_cli(json_path, *extra):
    run = subprocess.run([sys.executable, "-m", "sunroom_render", "render", str(json_path), "--device", "cpu", *extra],
                         capture_output=True, text=True, timeout=600)
    assert run.returncode == 0, run.stdout[-500:] + run.stderr[-500:]
    return json_path.parent


@pytest.fixture(scope="module")
def mirror_job(tmp_path_factory):
    return run_cli(fixturegen.make_package(tmp_path_factory.mktemp("mirror"), **NORTH))


def test_MT8_the_window_seen_only_in_a_mirror_gets_the_window_layer(mirror_job):
    image = LinearImage.load(mirror_job / "final.npz")
    assert image.window_mask is not None
    inside, outside = regions(mirrored_pane_box())
    assert inside.sum() > 300
    assert image.window_mask[inside].min() >= 0.99
    assert outside.sum() > 5000 and image.window_mask[outside].max() == 0
    assert image.tone_record["viewFactor"] is not None and image.tone_record["viewFactor"] < 1
    assert "mirror view:" in (mirror_job / "renderer.log").read_text(encoding="utf-8")


def test_MT8_a_retone_of_the_final_npz_gives_the_final_png(mirror_job):
    """The stored window_mask is the one final.png was toned with: a re-tone reproduces it byte for byte."""
    image = LinearImage.load(mirror_job / "final.npz")
    rgb, _ = tone.display(image, image.tone_record["exposureEV"], CONFIG.tunables)
    np.testing.assert_array_equal(rgb, np.asarray(Image.open(mirror_job / "final.png").convert("RGB")))


def test_MT8_a_pane_seen_directly_adds_nothing(tmp_path):
    """The default camera sees the window directly, with the south mirror in front of part of it showing the room: the
    pass finds no window in a mirror, so the window layer is the job's own MATERIAL_ID's, as without the pass."""
    package = load_package(fixturegen.make_package(tmp_path / "south", mirror=True, window_glass=True,
                                                   width=WIDTH, height=HEIGHT))
    scene, stats = build_scene(package, tmp_path / "work", CONFIG)
    assert stats.mirror and stats.window_glass
    layer = mirror_view.window_layer(scene, WIDTH, HEIGHT, 8, tmp_path)
    assert layer.shape == (HEIGHT, WIDTH) and layer.dtype == np.float32
    assert layer.max() == 0


@pytest.mark.parametrize("panel", [None, 50.0])
def test_MT8_the_pass_leaves_the_scene_as_it_was(tmp_path, monkeypatch, panel):
    """The kept scene is the loader's after the pass, and after a pass that failed: every object on its own material,
    the pass's three materials gone (a re-render of the unchanged home reuses it, test below). With a light panel (a mesh
    light, `light_panel`) its triangle lights, taken away while the panel is matte black, come back with it."""
    devices.init_luxcore()
    scene, _ = build_scene(load_package(fixturegen.make_package(tmp_path / "north", light_panel=panel, **NORTH)),
                           tmp_path / "work", CONFIG)
    lights = scene.GetLightCount()
    before = scene.ToProperties().ToString()
    assert mirror_view.window_layer(scene, WIDTH, HEIGHT, 8, tmp_path).max() == 1
    assert scene.ToProperties().ToString() == before

    def fails(*args):
        raise RuntimeError("the pass failed")
    monkeypatch.setattr(mirror_view, "_render", fails)
    with pytest.raises(RuntimeError, match="the pass failed"):
        mirror_view.window_layer(scene, WIDTH, HEIGHT, 8, tmp_path)
    assert scene.ToProperties().ToString() == before
    assert scene.GetLightCount() == lights


def test_MT8_a_pass_whose_materials_fail_to_parse_leaves_nothing_behind(tmp_path, monkeypatch):
    """A definition LuxCore rejects raises after the restore: no material of the pass is left in the kept scene."""
    devices.init_luxcore()
    scene, _ = build_scene(load_package(fixturegen.make_package(tmp_path / "north", **NORTH)), tmp_path / "work", CONFIG)
    before = scene.ToProperties().ToString()
    good = mirror_view._definitions
    monkeypatch.setattr(mirror_view, "_definitions",
                        lambda: {**good(), f"scene.materials.{mirror_view._MIRROR}.type": "no-such-type"})
    with pytest.raises(Exception):
        mirror_view.window_layer(scene, WIDTH, HEIGHT, 8, tmp_path)
    assert scene.ToProperties().ToString() == before


def test_MT8_a_stop_during_the_pass_ends_it_without_a_layer(tmp_path):
    """The pass asks the job's stop flag as it polls: a stop ends it, no layer, the scene put back."""
    devices.init_luxcore()
    scene, _ = build_scene(load_package(fixturegen.make_package(tmp_path / "north", **NORTH)), tmp_path / "work", CONFIG)
    before = scene.ToProperties().ToString()
    assert mirror_view.window_layer(scene, WIDTH, HEIGHT, 8, tmp_path, should_stop=lambda: True) is None
    assert scene.ToProperties().ToString() == before


def test_MT8_a_job_stopped_during_the_pass_stops_as_before(tmp_path, monkeypatch):
    real = mirror_view.window_layer
    job = None

    def stopped_during(*args, should_stop):
        job.stop()  # the stop arrives while the pass runs
        return real(*args, should_stop=should_stop)
    monkeypatch.setattr(mirror_view, "window_layer", stopped_during)
    path = fixturegen.make_package(tmp_path / "job", **NORTH)
    job = RenderJob(RenderRequest(path, device="cpu"), lambda event: None, CONFIG, NO_GPU)
    result = job.run()
    assert result["type"] == "done" and result["stopped"] is True and result["samples"] == 0
    assert "mirror view: stopped" in (path.parent / "renderer.log").read_text(encoding="utf-8")


def test_MT8_a_kept_scene_is_reused_and_its_mirror_still_shows_the_window(tmp_path):
    cache = SceneCache()
    inside, _ = regions(mirrored_pane_box())
    for name, reused in (("first", False), ("second", True)):
        path = fixturegen.make_package(tmp_path / name, **NORTH)
        result = RenderJob(RenderRequest(path, device="cpu"), lambda event: None, CONFIG, NO_GPU, cache).run()
        assert result["type"] == "done" and result["sceneReused"] is reused
        assert LinearImage.load(path.parent / "final.npz").window_mask[inside].min() >= 0.99


@pytest.mark.parametrize("fixture, runs", [
    ({**NORTH, "mirror": False}, False),  # no mirror
    ({**NORTH, "window_glass": False}, False),  # no window glass (its glass is GLASS_ID's)
    ({**NORTH, "sun": False}, False),  # a night job: the window view's exposure is the daytime view's
    (NORTH, True),
])
def test_MT8_only_a_day_job_with_a_mirror_and_window_glass_runs_the_pass(tmp_path, monkeypatch, fixture, runs):
    calls = []
    real = mirror_view.window_layer
    monkeypatch.setattr(mirror_view, "window_layer",
                        lambda *args, **kwargs: calls.append(args) or real(*args, **kwargs))
    path = fixturegen.make_package(tmp_path / "job", **fixture)
    result = RenderJob(RenderRequest(path, device="cpu"), lambda event: None, CONFIG, NO_GPU).run()
    assert result["type"] == "done"
    assert bool(calls) is runs
    assert ("mirror view:" in (path.parent / "renderer.log").read_text(encoding="utf-8")) is runs
