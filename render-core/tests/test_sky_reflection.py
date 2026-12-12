# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The glass's reflection over the painted sky (Plan 9, window and sky, Task 9; spec §3.1, look rule MT7): where the camera
sees the sky picture through a window, tone.display paints the picture's colour, and the glass's own reflection of the room
(LuxCore's archglass) is kept as a layer R, `sky_reflection`, and added back on top in display-linear light, as the glow
is. The arithmetic on synthetic arrays, and CPU renders of the fixture room with a light panel behind the camera that the
window glass reflects."""
import io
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


def checker_picture(width=720, height=360, square=8):
    """A textured sky picture (PNG bytes): a checker of light and dark squares 4 degrees across (about 8 px in the view at
    128 x 96), the view's edges a smoothing guided by the image would trip on."""
    light, dark = np.array((235, 235, 245)), np.array((40, 60, 120))
    cells = (np.indices((height, width)) // square).sum(axis=0) % 2
    pixels = np.where(cells[..., None] == 1, light, dark).astype(np.uint8)
    out = io.BytesIO()
    Image.fromarray(pixels).save(out, format="PNG")
    return out.getvalue()


@pytest.fixture(scope="module")
def checker_job(tmp_path_factory):
    """The panel job's scene with the checker as its sky picture."""
    path = fixturegen.make_package(tmp_path_factory.mktemp("checker"), window_glass=True, sky_texture=checker_picture(),
                                   light_panel=PANEL_W, width=WIDTH, height=HEIGHT)
    return run_cli(path, "--preset", "high", "--seed", "7")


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


@pytest.mark.parametrize("job", ["panel_job", "checker_job"], ids=["flat sky", "checker sky"])
def test_reflection_adds_no_pane_grain(job, request):
    """Review Focus 1: the pane with nothing in front of it is no grainier with R than without (High, denoised), with the
    flat test picture and with a checker (whose own edges dominate its pane noise: about 29 levels either way)."""
    image = LinearImage.load(request.getfixturevalue(job) / "final.npz")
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


def test_the_view_is_not_stamped_onto_the_reflection(checker_job):
    """The smoothing is guided by the image with the painted sky's own pattern divided out, so R in the empty pane does not
    follow the checker: its means on the light squares and on the dark ones differ by less than 12 % of their mean
    (measured on seeds 1 to 8: -4.8 to +8.5 %, of both signs, which is noise: the raw, unsmoothed R gave -11.9 to +6.7 %;
    guided by the image's luminance alone, up to 17 %, the dark squares higher). Only pixels beyond the smoothing's reach
    of the panel's reflection (two windows, 10 px, and 2 more) count: within it the halo lifts the dark squares more."""
    image = LinearImage.load(checker_job / "final.npz")
    _, empty = boxes(image)
    edge = _column(_in_glass(fixturegen.LIGHT_PANEL[1], 0)[0])
    far = empty & (np.arange(WIDTH)[None, :] + 0.5 < edge - 2 * sky_layers.REFLECTION_RADIUS_PX - 2)
    painted = luminance(image.sky_colour)
    light, dark = far & (painted > np.median(painted[far])), far & (painted <= np.median(painted[far]))
    assert light.sum() >= 100 and dark.sum() >= 100
    on_light, on_dark = luminance(image.sky_reflection[light]).mean(), luminance(image.sky_reflection[dark]).mean()
    print(f"R on the light squares {on_light:.1f}, on the dark {on_dark:.1f}")
    assert abs(on_light - on_dark) < 0.12 * (on_light + on_dark) / 2


def test_smoothing_the_window_alone_equals_the_whole_frame():
    """smooth_reflection works on the bounding box of the fully covered pixels: its result is that of the same guided
    filter over the whole frame (worked out here)."""
    rng = np.random.default_rng(5)
    height, width, radius = 60, 80, 5
    mask = np.zeros((height, width), dtype=np.float32)
    mask[20:44, 30:70] = 1
    mask[19, 30:70] = 0.4
    reflection = np.where(mask[..., None] >= 1, rng.random((height, width, 3)) * 100, 0).astype(np.float32)
    guide = (5000 + 1000 * rng.random((height, width, 3))).astype(np.float32)
    colour = rng.random((height, width, 3)).astype(np.float32)
    got = sky_layers.smooth_reflection(reflection, mask, guide, colour)
    full = mask >= 1
    count = np.maximum(sky_layers._box_sum(full.astype(np.float64), radius), 1)
    def mean(values):
        return sky_layers._box_sum(np.where(full, values, 0), radius) / count
    y = tone.luminance(guide.astype(np.float64)) / np.maximum(tone.luminance(tone.srgb_decode(colour).astype(np.float64)),
                                                             1e-3)
    y_mean, eps = mean(y), (sky_layers.REFLECTION_EDGE_SHARE * float(np.median(y[full]))) ** 2 + 1e-30
    variance = mean(y * y) - y_mean * y_mean
    expected = np.zeros_like(reflection)
    for channel in range(3):
        r = reflection[..., channel].astype(np.float64)
        a = (mean(y * r) - y_mean * mean(r)) / (np.maximum(variance, 0) + eps)
        smoothed = mean(a) * y + mean(mean(r) - a * y_mean)
        expected[..., channel][full] = np.maximum(smoothed[full], 0)
    np.testing.assert_allclose(got, expected, rtol=1e-5, atol=1e-4)
    assert not got[~full].any()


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
