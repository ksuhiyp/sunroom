# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The window view's own exposure (Plan 9, spec section 3.2, look rule EX2): the pixels seen through flagged window glass
get f = min(1, 2^N_d x L̄ / L_v), so a too-bright view lands N_d stops above the room's grey card, never brighter than
the room's own exposure would show it."""
import dataclasses
import math
import warnings
from pathlib import Path

import numpy as np
import pytest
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
    0.10.3 does by default); without its window_mask it is a 0.10.3 file, and re-tones to its own final.png. This pins
    `tone.display` given the reference luminance the file was toned with (124.09); the product (`engine.retone`) re-tones
    with the installed tunables, so since renderer 0.11.2 (163.38) such a file re-tones about 0.073 EV darker in exposure
    (test_an_older_file_retones_darker_since_0_11_2)."""
    expected = np.asarray(Image.open(BEFORE / "final.png").convert("RGB"))
    image = LinearImage.load(BEFORE / "final.npz")
    image.window_mask = None
    image.save(tmp_path / "final.npz")  # written with no window_mask key, as 0.10.3 wrote it, and read back
    image = LinearImage.load(tmp_path / "final.npz")
    assert image.window_mask is None
    info = {}
    tunables = {**TUNABLES, "tone": {**TUNABLES["tone"], "referenceLuminance": image.tone_record["referenceLuminance"]}}
    rgb, _ = tone.display(image, image.tone_record["exposureEV"], tunables, info=info)  # toned with 124.09, 0.11.0's
    np.testing.assert_array_equal(rgb, expected)
    assert info["viewFactor"] is None



def test_an_older_file_retones_darker_since_0_11_2():
    """Renderer 0.11.2 re-measured tone.referenceLuminance (124.09 → 163.38, Suhayb, 13 Dec 2026). The product re-tone
    reads the installed tunables, not the file's tone record, so a file toned before 0.11.2 re-tones darker: its
    automatic exposure moves by −(1 − adaptation) · log2(today / recorded), −0.073 EV for 163.38 against 124.09 (to
    1e-9), and its image is no longer its final.png and is darker. Through the curve the display's mean linear luminance
    falls less than the exposure (−0.027 EV measured on this file on 13 Dec 2026), so it is pinned between that
    exposure shift and 0."""
    image = LinearImage.load(BEFORE / "final.npz")
    image.window_mask = None
    recorded = image.tone_record["referenceLuminance"]
    today = TUNABLES["tone"]["referenceLuminance"]
    assert recorded == 124.09 and today > recorded
    shift = -(1 - TUNABLES["tone"]["adaptation"]) * math.log2(today / recorded)
    then = {**TUNABLES, "tone": {**TUNABLES["tone"], "referenceLuminance": recorded}}
    metered = float(image.metered_luminance)
    assert math.isclose(tone.exposure_for(metered, TUNABLES) - tone.exposure_for(metered, then), shift, abs_tol=1e-9)
    assert math.isclose(tone.exposure_for(metered, then), image.tone_record["autoEV"], abs_tol=1e-6)
    expected = np.asarray(Image.open(BEFORE / "final.png").convert("RGB"))
    rgb, _ = tone.display(image, image.tone_record["exposureEV"], TUNABLES)
    assert not np.array_equal(rgb, expected)

    def mean_y(codes):
        c = codes / 255.0
        lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
        return float((lin @ [0.2126, 0.7152, 0.0722]).mean())

    displayed = math.log2(mean_y(rgb) / mean_y(expected))
    assert shift - 0.01 <= displayed < 0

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


@pytest.mark.parametrize("tonemap", ["filmic", "linear"])
def test_a_file_with_a_window_layer_and_a_reflection_tones_under_filmic_and_linear_with_no_view_factor(tonemap):
    """The window view's exposure is `auto`'s alone (display: `image.tonemap == "auto"`): a final.npz with `sky_reflection`
    and `window_mask` whose package asks for `filmic` or `linear` tones without error, its window layer changes no pixel,
    `viewFactor` is None in display's info and in the tone record, and the reflection is added on top as in any tonemap."""
    window = np.zeros((SIZE, SIZE), dtype=np.float32)
    window[:, SIZE // 2:] = 1
    sky = np.zeros_like(window)
    sky[:SIZE // 2, SIZE // 2:] = 1  # the pane's top half painted sky, the bottom half the 3D view
    reflection = np.zeros((SIZE, SIZE, 3), dtype=np.float32)
    reflection[sky > 0] = 30.0
    image = _image(window=window, sky_mask=sky, sky_colour=np.full((SIZE, SIZE, 3), 0.4, dtype=np.float32),
                   sky_radiance=np.where(sky[..., None] > 0, np.float32(VIEW), np.float32(0)), sky_reflection=reflection)
    image = dataclasses.replace(image, tonemap=tonemap)
    assert image.window_mask is not None and image.sky_reflection is not None
    info = {}
    rgb, auto = tone.display(image, 0.0, TUNABLES, info=info)
    assert rgb.shape == (SIZE, SIZE, 3) and rgb.dtype == np.uint8 and auto == 0.0
    assert info["viewFactor"] is None
    assert tone.record(image, auto, 0.0, TUNABLES, view_factor=info["viewFactor"])["viewFactor"] is None
    without_window, _ = tone.display(dataclasses.replace(image, window_mask=None), 0.0, TUNABLES)
    np.testing.assert_array_equal(rgb, without_window)  # the window layer is read by `auto` only
    without_reflection, _ = tone.display(dataclasses.replace(image, sky_reflection=None), 0.0, TUNABLES)
    painted = sky > 0
    assert not np.array_equal(rgb[painted], without_reflection[painted])  # the reflection is still added
    np.testing.assert_array_equal(rgb[~painted], without_reflection[~painted])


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
    # a pane half covered by window glass: the 3D view is blended by 1 - w + w f, the painted sky behind the glass is
    # dimmed by f all the same (Task 13's fix: the painted sky dims evenly behind any glass)
    half = _half_painted(window_value=0.5)
    f_half = _f(half)
    rgb, _ = tone.display(half, 0.0, TUNABLES)
    dimmed = tone.srgb_encode(np.float32(f_half) * tone.srgb_decode(np.float32(0.6)))
    assert np.abs(rgb[painted].astype(float) - dimmed * 255).max() <= 1


def _speckled_pane(seed=5, share=0.1, **layers):
    """A 16 x 16 room whose right half is a window (w = 1): its top half painted sky (s = 1, D 0.6, seen through glass that
    passes 0.6, `sky_transmission`), its bottom half the 3D view, bright enough for f = 0.1. On `share` of the painted
    pixels, at random, w is below 1 (half of them 0): sky seen through glass that is not a window's, or a hole in the
    window layer."""
    size = 16
    window = np.zeros((size, size), dtype=np.float32)
    window[:, size // 2:] = 1
    sky = np.zeros_like(window)
    sky[:size // 2, size // 2:] = 1
    rng = np.random.default_rng(seed)
    speckled = (sky > 0) & (rng.random(sky.shape) < share)
    window[speckled] = np.where(rng.random(int(speckled.sum())) < 0.5, 0.0, 0.4)
    radiance = np.full((size, size, 3), ROOM, dtype=np.float32)
    radiance[size // 2:, size // 2:] = 2 ** N_D * ROOM / 0.1  # the view: f = 0.1
    radiance[sky > 0] = VIEW
    fields = {"sky_mask": sky, "sky_colour": np.where(sky[..., None] > 0, np.float32(0.6), np.float32(0)),
              "sky_radiance": np.where(sky[..., None] > 0, np.float32(VIEW), np.float32(0)),
              "sky_transmission": np.where(sky > 0, np.float32(0.6), np.float32(0))}
    fields.update(layers)
    image = LinearImage(radiance, None, None, "auto", metered_luminance=ROOM, window_mask=window, **fields)
    return image, speckled


def test_painted_sky_dims_evenly_behind_any_glass():
    """Pane noise (Task 13's fix): the painted sky seen through glass, s 1, is dimmed by f wherever w is, so a pane whose window
    layer has holes (w < 1 on 10 % of it) shows the same codes as one with w = 1 everywhere: no bright dots."""
    image, speckled = _speckled_pane()
    assert speckled.sum() >= 5 and (image.window_mask[speckled] == 0).any()
    f = _f(image)
    assert math.isclose(f, 0.1, rel_tol=1e-3)
    rgb, _ = tone.display(image, 0.0, TUNABLES)
    whole = image.window_mask.copy()
    whole[image.sky_mask > 0] = 1
    even, _ = tone.display(dataclasses.replace(image, window_mask=whole), 0.0, TUNABLES)
    painted = image.sky_mask > 0
    np.testing.assert_array_equal(rgb[painted], even[painted])
    dimmed = tone.srgb_encode(np.float32(f) * tone.srgb_decode(np.float32(0.6))) * 255
    assert np.abs(rgb[painted].astype(float) - dimmed).max() <= 1  # the dither's step, no more
    assert rgb[painted].astype(float).std() <= 0.6  # the triangular dither's own spread (about 0.41 code)


def test_glass_in_front_is_any_glass_the_sky_is_seen_through():
    """The painted sky has glass in front where the glass passes less than all (`sky_transmission` below 1: window glass,
    other glass), where a lamp's glowing glass is before it (`sky_glow` above 0, whatever it passes), or where the window
    layer covers it; an open doorway (passes all, no glow, w 0) has none."""
    image, _ = _speckled_pane()
    sky = image.sky_mask > 0
    np.testing.assert_array_equal(tone.glass_in_front(image), sky)
    open_sky = dataclasses.replace(image, sky_transmission=np.where(sky, np.float32(1), np.float32(0)),
                                   window_mask=np.zeros_like(image.window_mask))
    assert not tone.glass_in_front(open_sky).any()
    glow = np.zeros(image.radiance.shape, dtype=np.float32)
    glow[:2, 8:10] = 5.0  # a lamp's glass before the sky: passes all here, w 0
    stop = dataclasses.replace(open_sky, sky_glow=glow)
    np.testing.assert_array_equal(tone.glass_in_front(stop), glow.max(axis=-1) > 0)
    window_only = dataclasses.replace(open_sky, window_mask=image.window_mask, sky_transmission=None)
    np.testing.assert_array_equal(tone.glass_in_front(window_only), sky & (image.window_mask > 0))


def test_painted_sky_with_no_glass_in_front_keeps_the_room_exposure():
    """An open doorway's painted sky (no glass in front) is not dimmed at f < 1: the spec's known gap."""
    image, _ = _speckled_pane()
    sky = image.sky_mask > 0
    doorway = dataclasses.replace(image, sky_transmission=np.where(sky, np.float32(1), np.float32(0)))
    doorway.window_mask[sky] = 0
    assert _f(doorway) < 1
    rgb, _ = tone.display(doorway, 0.0, TUNABLES)
    today, _ = tone.display(dataclasses.replace(doorway, window_mask=None), 0.0, TUNABLES)
    np.testing.assert_array_equal(rgb[sky], today[sky])


def test_painted_sky_behind_glass_at_f_1_is_unchanged():
    image, _ = _speckled_pane()
    image.radiance[8:, 8:] = 10.0  # a view dimmer than the room: f = 1
    assert _f(image) == 1.0
    rgb, _ = tone.display(image, 0.0, TUNABLES)
    today, _ = tone.display(dataclasses.replace(image, window_mask=None), 0.0, TUNABLES)
    np.testing.assert_array_equal(rgb, today)


def test_the_panes_rim_keeps_the_window_blend():
    """The rim (s below tone.EVEN_DIMMING_SKY_MIN, 0.5): the painted sky there keeps Task 11's 1 - w + w f, so a frame
    pixel at the room's exposure beside rim sky pixels (s 0.3, w 0, glass in front) at f 0.06 is not left an isolated
    dot (67 codes above its brightest neighbour; 112, over clean_check.SPECKLE_STEP 96, with the rim dimmed by f)
    (bedroom-view2, Task 13: 19 speckles when the rim was dimmed by f as well)."""
    assert tone.EVEN_DIMMING_SKY_MIN == 0.5
    size = 16
    window = np.zeros((size, size), dtype=np.float32)
    window[:, size // 2:] = 1
    sky = np.zeros_like(window)
    sky[:size // 2, size // 2 + 2:] = 1  # the pane's painted sky
    sky[:size // 2, size // 2 - 3:size // 2 - 1] = 0.3  # its rim, beyond the window layer (w 0)
    sky[:size // 2, size // 2:size // 2 + 2] = 0.3
    window[:size // 2, size // 2:size // 2 + 2] = 0  # w 0 there too
    sky[:size // 2, size // 2 - 1] = 0.3
    frame = (slice(4, 5), slice(size // 2 - 1, size // 2))  # a frame pixel among the rim pixels, s 0 and w 0
    sky[frame] = 0
    radiance = np.full((size, size, 3), ROOM, dtype=np.float32)
    radiance[size // 2:, size // 2:] = 2 ** N_D * ROOM / 0.06  # the view: f = 0.06
    radiance[sky > 0] = VIEW
    radiance[frame] = 1.5 * ROOM  # a light frame: an isolated dot were its rim neighbours dimmed by f
    image = LinearImage(radiance, None, None, "auto", metered_luminance=ROOM, window_mask=window, sky_mask=sky,
                        sky_colour=np.where(sky[..., None] > 0, np.float32(0.8), np.float32(0)),
                        sky_radiance=np.where(sky[..., None] > 0, np.float32(VIEW), np.float32(0)),
                        sky_transmission=np.where(sky > 0, np.float32(0.6), np.float32(0)))
    f = _f(image)
    assert math.isclose(f, 0.06, rel_tol=1e-3)
    assert tone.glass_in_front(image)[sky > 0].all()
    rgb, _ = tone.display(image, 0.0, TUNABLES)
    rim = (sky > 0) & (sky < 0.5)
    # the frame pixel is not an isolated dot: a rim neighbour is within clean_check's SPECKLE_STEP (96) of it
    y, x = 4, size // 2 - 1
    luma = rgb.astype(float) @ np.array([0.2126, 0.7152, 0.0722])
    neighbours = np.delete(luma[y - 1:y + 2, x - 1:x + 2].ravel(), 4)
    assert luma[y, x] - neighbours.max() <= 96
    # the rim's codes are Task 11's: 1 - w + w f with w 0 there is 1, the painted sky at the room's exposure
    no_view, _ = tone.display(dataclasses.replace(image, window_mask=None), 0.0, TUNABLES)
    np.testing.assert_array_equal(rgb[rim], no_view[rim])
    # and the pane's inside (s 1) is dimmed by f evenly
    inside = sky >= 1
    dimmed = tone.srgb_encode(np.float32(f) * tone.srgb_decode(np.float32(0.8))) * 255
    assert np.abs(rgb[inside].astype(float) - dimmed).max() <= 1

