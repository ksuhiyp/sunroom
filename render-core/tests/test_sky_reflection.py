# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The glass's reflection over the painted sky (Plan 9, window and sky, Task 9; spec §3.1, look rule MT7): where the camera
sees the sky picture through a window, tone.display paints the picture's colour, and the glass's own reflection of the room
(LuxCore's archglass) is kept as a layer R, `sky_reflection`, and added back on top in display-linear light, as the glow
is. The arithmetic on synthetic arrays, and CPU renders of the fixture room with a light panel behind the camera that the
window glass reflects."""
import math
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

import fixturegen
from sunroom_render import engine, sky_layers, tone
from sunroom_render.config import load_config
from sunroom_render.linear_image import LinearImage
from test_engine import sky_picture

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import clean_check  # noqa: E402

CONFIG = load_config()
BEFORE = Path(__file__).parent / "data" / "sky_reflection_before"  # rendered by the code before this task (6d4094b)
PANEL_W = 20000  # the light panel's power: its reflection is far brighter than the room's
TINT = (0.7, 0.85, 0.8)  # the tinted glass of the split measurement (spec §3.1)
WIDTH, HEIGHT = 128, 96  # room for the reflection's smoothing window between the panel's reflection and the empty pane
FOCAL = (WIDTH / 2) / math.tan(math.radians(fixturegen.HORIZONTAL_FOV_DEG) / 2)


def _column(x):
    """The image column of a point of the window's plane (y = 0) at `x`: the default camera looks south (-Y), so +X runs to
    the image's left."""
    cx, cy, _ = fixturegen.CAMERA
    return WIDTH / 2 + FOCAL * (cx - x) / cy


def _row(z):
    _, cy, cz = fixturegen.CAMERA
    return HEIGHT / 2 - FOCAL * (z - cz) / cy


def _in_glass(x, z):
    """Where the line from the camera to the mirror image of (x, LIGHT_PANEL_Y, z) in the window's plane crosses it."""
    cx, cy, cz = fixturegen.CAMERA
    t = cy / (cy + fixturegen.LIGHT_PANEL_Y)
    return cx + (x - cx) * t, cz + (z - cz) * t


def boxes(image):
    """(the panel's reflection, a part of the pane with nothing in front), boolean (height, width): pixels inside the
    pane the sky fully covers, 2 px in from the reflection's geometric box and 6 px (the smoothing's window and one more)
    away from it."""
    x0, x1, z0, z1 = fixturegen.LIGHT_PANEL
    (gx0, gz0), (gx1, gz1) = _in_glass(x0, z0), _in_glass(x1, z1)
    columns = np.arange(WIDTH)[None, :] + 0.5
    rows = np.arange(HEIGHT)[:, None] + 0.5
    full = np.asarray(image.sky_mask) >= 1
    left, right = _column(gx1), _column(gx0)  # +X runs left
    panel = full & (columns > left + 2) & (columns < right - 2) & (rows > _row(gz1) + 2) & (rows < _row(gz0) - 2)
    empty = full & (columns < left - 6) & (columns > _column(fixturegen.WINDOW[1]) + 2)
    return panel, empty


def luminance(values):
    return np.asarray(values, dtype=np.float64) @ np.array([0.2126, 0.7152, 0.0722])


def run_cli(json_path, *extra):
    run = subprocess.run([sys.executable, "-m", "sunroom_render", "render", str(json_path), "--device", "cpu", *extra],
                         capture_output=True, text=True, timeout=600)
    assert run.returncode == 0, run.stdout[-500:] + run.stderr[-500:]
    return json_path.parent


@pytest.fixture(scope="module")
def panel_job(tmp_path_factory):
    """The fixture room by day with a sky picture, window glass and the light panel, 128 x 96, High, denoised, CPU."""
    path = fixturegen.make_package(tmp_path_factory.mktemp("panel"), window_glass=True, sky_texture=sky_picture(),
                                   light_panel=PANEL_W, width=WIDTH, height=HEIGHT)
    return run_cli(path, "--preset", "high", "--seed", "7")


def png_rgb(path):
    return np.asarray(Image.open(path).convert("RGB"))


def test_reflection_formula():
    mask = np.array([[1.0, 0.5, 0.0, 1.0]], dtype=np.float32)
    radiance = np.array([[[10, 20, 30], [10, 20, 30], [10, 20, 30], [1, 1, 1]]], dtype=np.float32)
    emission = np.array([[[4, 5, 6], [2, 2, 2], [0, 0, 0], [3, 3, 3]]], dtype=np.float32)
    background = np.array([[[1, 1, 1], [3, 4, 5], [10, 20, 30], [0, 0, 0]]], dtype=np.float64)
    reflection = sky_layers.sky_reflection(mask, emission, radiance, background)
    assert reflection.dtype == np.float32 and reflection.shape == radiance.shape
    np.testing.assert_array_equal(reflection, np.array([[[5, 14, 23], [5, 14, 23], [0, 0, 0], [0, 0, 0]]]))


def test_preview_partial_pixels_keep_it_in_the_background():
    mask = np.array([[1.0, 0.5, 0.2, 0.0]], dtype=np.float32)
    radiance = np.full((1, 4, 3), 10, dtype=np.float32)
    emission = np.full((1, 4, 3), 4, dtype=np.float32)
    reflection = sky_layers.sky_reflection(mask, emission, radiance, None)
    assert reflection.dtype == np.float32
    np.testing.assert_array_equal(reflection[0, 0], [6, 6, 6])
    assert not reflection[0, 1:].any()


def test_reflection_is_smoothed_over_the_fully_covered_pixels():
    """The engine's R is smoothed by a guided filter over the fully covered pixels (the raw film's reflection is grainy):
    against a flat guide a pane of alternating 0 and 2 becomes about 1; a rim or wall pixel stays 0 and does not count."""
    mask = np.zeros((30, 30), dtype=np.float32)
    mask[4:26, 4:26] = 1
    mask[3, 4:26] = 0.5
    reflection = np.zeros((30, 30, 3), dtype=np.float32)
    reflection[4:26, 4:26] = (np.indices((22, 22)).sum(axis=0) % 2 * 2)[..., None]
    reflection[3, 4:26] = 50  # a rim value (the engine's is 0) is never averaged in
    smooth = sky_layers.smooth_reflection(reflection, mask, np.full((30, 30, 3), 100, dtype=np.float32))
    assert smooth.dtype == np.float32
    assert not smooth[mask < 1].any()
    assert np.abs(smooth[10:20, 10:20] - 1).max() < 0.02
    assert smooth[4:26, 4:26].max() < 1.2


def test_a_reflection_the_image_shows_keeps_its_edge():
    """Where the image shows a bright reflection (an edge in the guide), the smoothed R keeps the edge: its grain goes,
    its step stays within a pixel (the guided filter lifts the dim side within two windows' reach of the edge: a soft halo)."""
    rng = np.random.default_rng(3)
    mask = np.ones((30, 40), dtype=np.float32)
    guide = np.full((30, 40, 3), 6000, dtype=np.float32)
    guide[:, 20:] += 3000
    truth = np.where(np.arange(40) >= 20, 3000.0, 150.0)[None, :, None] * np.ones((30, 1, 3))
    raw = np.maximum(truth * (1 + 0.5 * rng.standard_normal((30, 40, 1))), 0).astype(np.float32)
    smooth = sky_layers.smooth_reflection(raw, mask, guide)
    assert np.abs(smooth[5:25, 0:9] - 150).max() < 30  # beyond the halo: two windows' reach (10 px) from the edge
    assert np.abs(smooth[5:25, 31:40] - 3000).max() < 300
    assert smooth[5:25, 19].mean() < 600 and smooth[5:25, 20].mean() > 2400


def test_no_reflection_tones_byte_for_byte():
    """An image of renderer 0.10.x (no `sky_reflection`), and the same with an all-zero one, tone to the final.png the
    code before this task wrote for it."""
    expected = png_rgb(BEFORE / "final.png")
    image = LinearImage.load(BEFORE / "final.npz")
    assert image.sky_reflection is None and image.sky_mask is not None and image.window_mask is not None
    rgb, _ = tone.display(image, image.tone_record["exposureEV"], CONFIG.tunables)
    np.testing.assert_array_equal(rgb, expected)
    image.sky_reflection = np.zeros_like(image.radiance)
    rgb, _ = tone.display(image, image.tone_record["exposureEV"], CONFIG.tunables)
    np.testing.assert_array_equal(rgb, expected)


def test_no_reflection_is_left_out_of_the_file(tmp_path):
    image = LinearImage.load(BEFORE / "final.npz")
    image.save(tmp_path / "final.npz")
    with np.load(tmp_path / "final.npz") as archive:
        assert "sky_reflection" not in archive.files
    image.sky_reflection = np.ones_like(image.radiance)
    image.save(tmp_path / "final.npz")
    assert LinearImage.load(tmp_path / "final.npz").sky_reflection.dtype == np.float32


def test_bright_object_reflects_in_the_pane(panel_job, tmp_path):
    image = LinearImage.load(panel_job / "final.npz")
    reflection = image.sky_reflection
    assert reflection is not None and reflection.dtype == np.float32 and reflection.shape == image.radiance.shape
    assert not reflection[np.asarray(image.sky_mask) <= 0].any()  # only where the sky is seen
    panel, empty = boxes(image)
    assert panel.sum() >= 6 and empty.sum() >= 12
    shine, plain = luminance(reflection[panel]).mean(), luminance(reflection[empty]).mean()
    print(f"R: panel box {shine:.1f}, empty pane {plain:.1f}")
    assert shine > 10 * plain
    with_r, _ = tone.display(image, 0.0, CONFIG.tunables)
    np.testing.assert_array_equal(with_r, png_rgb(panel_job / "final.png"))
    today = LinearImage.load(panel_job / "final.npz")
    today.sky_reflection = None
    without_r, _ = tone.display(today, 0.0, CONFIG.tunables)
    assert luminance(with_r[panel]).mean() > luminance(without_r[panel]).mean() + 10
    # a re-tone applies R as the final did
    job = tmp_path / "job"
    shutil.copytree(panel_job, job)
    assert engine.retone(job, 0.0, CONFIG)["image"] is not None
    np.testing.assert_array_equal(png_rgb(job / "final.png"), with_r)


def test_reflection_adds_no_pane_grain(panel_job):
    """Review Focus 1: the pane with nothing in front of it is no grainier with R than without (High, denoised)."""
    image = LinearImage.load(panel_job / "final.npz")
    _, empty = boxes(image)
    columns = np.flatnonzero(empty.any(axis=0))
    region = np.zeros_like(image.sky_mask)
    region[:, columns[0]:columns[-1] + 1] = image.sky_mask[:, columns[0]:columns[-1] + 1]
    with_r, _ = tone.display(image, 0.0, CONFIG.tunables)
    image.sky_reflection = None
    without_r, _ = tone.display(image, 0.0, CONFIG.tunables)
    grain_with, grain_without = clean_check.pane_noise(with_r, region), clean_check.pane_noise(without_r, region)
    print(f"pane noise: with R {grain_with:.3f}, without {grain_without:.3f}")
    assert grain_with is not None and grain_without is not None
    assert grain_with <= grain_without + 1.0


def test_tinted_glass_leaves_the_tint_out_of_the_reflection(tmp_path):
    """Spec §3.1, the split where the glass tints S: with tinted glass the empty pane's R stays under 5 % of S there."""
    path = fixturegen.make_package(tmp_path / "tinted", window_glass=True, sky_texture=sky_picture(),
                                   light_panel=PANEL_W, glass_colour=TINT, width=WIDTH, height=HEIGHT)
    image = LinearImage.load(run_cli(path, "--preset", "high", "--seed", "7", "--no-denoise") / "final.npz")
    panel, empty = boxes(image)
    plain = luminance(image.sky_reflection[empty]).mean()
    sky = luminance(image.sky_radiance[empty]).mean()
    print(f"tinted: R empty {plain:.1f}, R panel {luminance(image.sky_reflection[panel]).mean():.1f}, S {sky:.1f}")
    assert plain < 0.05 * sky
