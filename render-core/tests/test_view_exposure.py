# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The window view's own exposure (Plan 9, spec section 3.2, look rule EX2): the pixels seen through flagged window glass
get f = min(1, 2^N_d x L̄ / L_v), so a too-bright view lands N_d stops above the room's grey card, never brighter than
the room's own exposure would show it."""
import dataclasses
import math
import warnings
from pathlib import Path

import numpy as np
from PIL import Image

from sunroom_render import tone
from sunroom_render.engine import window_coverage
from sunroom_render.config import load_config
from sunroom_render.linear_image import LinearImage

CONFIG = load_config()
TUNABLES = CONFIG.tunables
N_D = TUNABLES["tone"]["windowViewStops"]
# The final.npz and final.png of renderer 0.10.4's code (6d4094b, which renders as 0.10.3 does by default), kept for
# Task 9's byte-for-byte test: reused here, its window_mask dropped as a 0.10.3 file has none
BEFORE = Path(__file__).parent / "data" / "sky_reflection_before"
ROOM, VIEW = 100.0, 10000.0
SIZE = 8


def _image(view=VIEW, window=None, **layers):
    """An 8 x 8 grey room at radiance ROOM metered at L̄ ROOM (incident), its right half a window of radiance `view`
    (w = 1 there unless `window` is given; no mask when `window` is False)."""
    radiance = np.full((SIZE, SIZE, 3), ROOM, dtype=np.float32)
    radiance[:, SIZE // 2:] = view
    if window is None:
        window = np.zeros((SIZE, SIZE), dtype=np.float32)
        window[:, SIZE // 2:] = 1
    return LinearImage(radiance, None, None, "auto", metered_luminance=ROOM,
                       window_mask=None if window is False else window, **layers)


def _scale(image):
    return np.float32(2.0 ** tone.exposure_for(image.metered_luminance, TUNABLES))


def _f(image):
    scale = _scale(image)
    sky = None if image.sky_mask is None else np.clip(image.sky_mask, 0, 1)
    return tone.view_factor(image.radiance * scale, image.window_mask, sky, float(scale), image.metered_luminance,
                            TUNABLES)


def test_view_lands_N_d_above_the_room():
    image = _image()
    f = _f(image)
    assert f < 1
    scale = float(_scale(image))
    exposed = f * scale * tone.log_average_luminance(image.radiance, TUNABLES, exclude=1 - image.window_mask)
    assert math.isclose(exposed, 2 ** N_D * scale * ROOM, rel_tol=1e-4)
    # display exposes the view by f: as the same image without a mask whose view is f x VIEW
    rgb, _ = tone.display(image, 0.0, TUNABLES)
    plain, _ = tone.display(_image(view=VIEW * f, window=False), 0.0, TUNABLES)
    assert np.abs(rgb.astype(int) - plain.astype(int)).max() <= 1
    info = {}
    tone.display(image, 0.0, TUNABLES, info=info)
    assert info["viewFactor"] == f
    assert tone.record(image, 0.0, 0.0, TUNABLES, view_factor=f)["viewFactor"] == f
    assert tone.record(_image(window=False), 0.0, 0.0, TUNABLES)["viewFactor"] is None


def test_view_is_never_brighter_than_the_room_exposure():
    """Review Focus 5: a view dimmer than the room is not brightened."""
    image = _image(view=10.0)
    assert _f(image) == 1.0
    rgb, _ = tone.display(image, 0.0, TUNABLES)
    plain, _ = tone.display(_image(view=10.0, window=False), 0.0, TUNABLES)
    np.testing.assert_array_equal(rgb, plain)


def test_room_pixels_keep_one_exposure():
    image = _image()
    rgb, _ = tone.display(image, 0.0, TUNABLES)
    today, _ = tone.display(dataclasses.replace(image, window_mask=None), 0.0, TUNABLES)
    room = image.window_mask == 0
    np.testing.assert_array_equal(rgb[room], today[room])
    assert not np.array_equal(rgb[~room], today[~room])  # the view did change


def test_all_painted_window_has_no_view_exposure():
    """Review Focus 4: every window pixel painted sky, so no view pixel: f = 1, no NaN, the image as today's."""
    window = np.zeros((SIZE, SIZE), dtype=np.float32)
    window[:, SIZE // 2:] = 1
    colour = np.full((SIZE, SIZE, 3), 0.6, dtype=np.float32)
    image = _image(window=window, sky_mask=window.copy(), sky_colour=colour,
                   sky_radiance=np.where(window[..., None] > 0, np.float32(VIEW), np.float32(0)))
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        f = _f(image)
        rgb, _ = tone.display(image, 0.0, TUNABLES)
    assert f == 1.0
    today, _ = tone.display(dataclasses.replace(image, window_mask=None), 0.0, TUNABLES)
    np.testing.assert_array_equal(rgb, today)


def test_old_npz_retones_byte_for_byte(tmp_path):
    """Review Focus 4: a file of 0.10.3 has no window_mask. The pinned file is 0.10.4's code (6d4094b, which renders as
    0.10.3 does by default); without its window_mask it is a 0.10.3 file, and re-tones to its own final.png."""
    expected = np.asarray(Image.open(BEFORE / "final.png").convert("RGB"))
    image = LinearImage.load(BEFORE / "final.npz")
    image.window_mask = None
    image.save(tmp_path / "final.npz")  # written with no window_mask key, as 0.10.3 wrote it, and read back
    image = LinearImage.load(tmp_path / "final.npz")
    assert image.window_mask is None
    info = {}
    rgb, _ = tone.display(image, image.tone_record["exposureEV"], TUNABLES, info=info)
    np.testing.assert_array_equal(rgb, expected)
    assert info["viewFactor"] is None


def test_partial_window_pixels_blend():
    window = np.zeros((SIZE, SIZE), dtype=np.float32)
    window[:, SIZE // 2:] = 1
    window[:, SIZE // 2] = 0.5  # the frame's edge: half covered, still in the meter (w >= 0.5)
    image = _image(window=window)
    f = _f(image)
    assert f < 1
    rgb, _ = tone.display(image, 0.0, TUNABLES)
    expected = _image(view=VIEW * f, window=False)
    expected.radiance[:, SIZE // 2] = VIEW * (1 + f) / 2
    plain, _ = tone.display(expected, 0.0, TUNABLES)
    assert np.abs(rgb.astype(int) - plain.astype(int)).max() <= 1


def test_reflection_keeps_the_room_exposure():
    """R is added last at the room's scale: where the sky covers the pane fully the codes with R are those of the same
    image without the view exposure whose painted sky is already dimmed by f (test_painted_sky_follows_the_view_exposure),
    so R itself is not re-exposed (and R does show there)."""
    window = np.zeros((SIZE, SIZE), dtype=np.float32)
    window[:, SIZE // 2:] = 1
    sky = np.zeros_like(window)
    sky[:SIZE // 2, SIZE // 2:] = 1  # the pane's top half painted sky, the bottom half the 3D view (f < 1)
    colour = np.full((SIZE, SIZE, 3), 0.4, dtype=np.float32)
    reflection = np.zeros((SIZE, SIZE, 3), dtype=np.float32)
    reflection[sky > 0] = 30.0
    image = _image(window=window, sky_mask=sky, sky_colour=colour,
                   sky_radiance=np.where(sky[..., None] > 0, np.float32(VIEW), np.float32(0)), sky_reflection=reflection)
    f = _f(image)
    assert f < 1
    with_view, _ = tone.display(image, 0.0, TUNABLES)
    dimmed = tone.srgb_encode(np.float32(f) * tone.srgb_decode(colour))
    without_view, _ = tone.display(dataclasses.replace(image, window_mask=None, sky_colour=dimmed), 0.0, TUNABLES)
    no_reflection, _ = tone.display(dataclasses.replace(image, sky_reflection=None), 0.0, TUNABLES)
    painted = sky > 0
    np.testing.assert_array_equal(with_view[painted], without_view[painted])
    assert not np.array_equal(with_view[painted], no_reflection[painted])


def test_frame_rim_keeps_the_room_exposure():
    """D5, no halo or seam: the window coverage of a pane (window_coverage, as a job makes it) does not grow the pane, so at
    f = 0.1 the room 2 px or more outside it tones as today, and the frame's first pixel is darkened by at most a third
    of what the view is."""
    size = 16
    pane = np.zeros((size, size), dtype=np.float32)
    pane[:, size // 2:] = 1  # the pane from column 8 to the frame's right edge
    window = window_coverage(pane)
    radiance = np.full((size, size, 3), ROOM, dtype=np.float32)
    radiance[:, size // 2:] = 2 ** N_D * ROOM / 0.1  # so f = 0.1
    image = LinearImage(radiance, None, None, "auto", metered_luminance=ROOM, window_mask=window)
    f = _f(image)
    assert math.isclose(f, 0.1, rel_tol=1e-4)
    rgb, _ = tone.display(image, 0.0, TUNABLES)
    today, _ = tone.display(dataclasses.replace(image, window_mask=None), 0.0, TUNABLES)
    np.testing.assert_array_equal(rgb[:, :size // 2 - 1], today[:, :size // 2 - 1])  # 2 px and more outside
    rim = window[:, size // 2 - 1]
    assert (1 - rim + rim * f).min() >= 1 - (1 - f) / 3 - 1e-6


def _half_painted(view=VIEW, window_value=1.0):
    """The pane's top half painted sky D (0.6), its bottom half the 3D view; `window_value` the pane's w."""
    window = np.zeros((SIZE, SIZE), dtype=np.float32)
    window[:, SIZE // 2:] = window_value
    sky = np.zeros((SIZE, SIZE), dtype=np.float32)
    sky[:SIZE // 2, SIZE // 2:] = 1
    colour = np.where(sky[..., None] > 0, np.float32(0.6), np.float32(0)).astype(np.float32)
    return _image(view=view, window=window, sky_mask=sky, sky_colour=colour,
                  sky_radiance=np.where(sky[..., None] > 0, np.float32(VIEW), np.float32(0)))


def test_painted_sky_follows_the_view_exposure():
    """EX2, the horizon line (Plan 9 Task 11): the painted sky D seen through window glass is dimmed with the view, D at
    w = 1 shown as srgb(f x lin(D)), so the painted sky and the view below it share one exposure; at f = 1 it is
    unchanged, byte for byte."""
    image = _half_painted()
    f = _f(image)
    assert f < 1
    rgb, _ = tone.display(image, 0.0, TUNABLES)
    dimmed = tone.srgb_encode(np.float32(f) * tone.srgb_decode(np.float32(0.6)))
    painted = image.sky_mask > 0
    assert np.abs(rgb[painted].astype(float) - dimmed * 255).max() <= 1
    # at f = 1 (a view no brighter than the room) the painted sky is as today's, byte for byte
    dim_view = _half_painted(view=10.0)
    assert _f(dim_view) == 1.0
    rgb, _ = tone.display(dim_view, 0.0, TUNABLES)
    today, _ = tone.display(dataclasses.replace(dim_view, window_mask=None), 0.0, TUNABLES)
    np.testing.assert_array_equal(rgb, today)
    # a pane half covered by window glass dims D by 1 - w + w f in linear light, as the view's radiance
    half = _half_painted(window_value=0.5)
    f_half = _f(half)
    rgb, _ = tone.display(half, 0.0, TUNABLES)
    blended = tone.srgb_encode(np.float32(0.5 + 0.5 * f_half) * tone.srgb_decode(np.float32(0.6)))
    assert np.abs(rgb[painted].astype(float) - blended * 255).max() <= 1
