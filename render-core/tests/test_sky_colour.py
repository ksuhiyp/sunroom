# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""sky_colour (AC-12-3): the sky picture's colour along each pixel's camera ray, mapped as the scene loader's `infinite`
light maps the picture (scene_loader.SKY_TEXTURE_TRANSFORMATION): its horizontal centre along -X, a quarter of its width
along -Y, its top row towards +Z. Pure NumPy; test_scene_loader checks it against what LuxCore renders."""
import math

import numpy as np
import pytest

from sunroom_render import sky_colour
from sunroom_render.sky_colour import camera_rays, sky_colour_image

RED, GREEN, BLUE, GREY = (255, 0, 0), (0, 255, 0), (0, 0, 255), (128, 128, 128)
LEVELS = 2  # the brief: within 2 levels of 255


def equirect(width=64, height=32):
    """A grey map with a red block at its horizontal centre and a green one at a quarter of its width, both on the
    horizon (the middle rows), and its top quarter blue (45 degrees and more above the horizon), as test_scene_loader's
    `sky_map`."""
    pixels = np.full((height, width, 3), GREY, dtype=np.uint8)
    rows = slice(height // 2 - height // 8, height // 2 + height // 8)
    for column, colour in ((width // 2, RED), (width // 4, GREEN)):
        pixels[rows, column - width // 16:column + width // 16] = colour
    pixels[:height // 4] = BLUE
    return pixels


def camera(forward, up=(0, 0, 1), fov_deg=10.0):
    return {"position": [0, 0, 1.5], "forward": list(forward), "up": list(up), "horizontalFov_deg": fov_deg}


def seen(forward, up=(0, 0, 1), picture=None):
    """The 8-bit colour sky_colour_image gives the centre pixel of a narrow 9 x 9 view along `forward`."""
    image = sky_colour_image(equirect() if picture is None else picture, camera(forward, up), 9, 9)
    return image[4, 4] * 255


def test_AC_12_3_the_picture_faces_as_the_sky_light_does():
    """The brief: an equirect with red at its centre, green at a quarter and blue in its top rows: a camera along -X gets
    red, along -Y green, looking up blue; +X, +Y and down see grey (+Y green would be the picture mirrored)."""
    level = (0, 0, 1)
    assert seen((-1, 0, 0), level) == pytest.approx(RED, abs=LEVELS), "the centre"
    assert seen((0, -1, 0), level) == pytest.approx(GREEN, abs=LEVELS), "a quarter of the width"
    assert seen((1, 0, 0), level) == pytest.approx(GREY, abs=LEVELS), "the picture's edge"
    assert seen((0, 1, 0), level) == pytest.approx(GREY, abs=LEVELS), "three quarters"
    assert seen((-1, 0, 2), level) == pytest.approx(BLUE, abs=LEVELS), "63 degrees up"
    assert seen((0, 0, 1), (1, 0, 0)) == pytest.approx(BLUE, abs=LEVELS), "straight up: the top row, not blended"
    assert seen((-1, 0, -2), level) == pytest.approx(GREY, abs=LEVELS), "63 degrees down"


def test_an_8_bit_picture_gives_its_srgb_values_from_0_to_1():
    """The picture's own colour, as SH3D has it: its 8-bit values / 255, not decoded to linear."""
    picture = np.empty((16, 32, 3), dtype=np.uint8)
    picture[:] = (200, 100, 50)
    image = sky_colour_image(picture, camera((-1, 0.3, 0.2), fov_deg=70.0), 12, 8)
    assert image.shape == (8, 12, 3) and image.dtype == np.float32
    assert np.abs(image - np.array([200, 100, 50]) / 255).max() <= 1e-6


def test_a_float_picture_is_sampled_as_it_is():
    """Any values: a linear picture gives linear values (what the engine's checks compare with LuxCore's radiance)."""
    picture = np.full((16, 32, 3), 7.5, dtype=np.float32)
    assert sky_colour_image(picture, camera((-1, 0, 0)), 4, 4) == pytest.approx(7.5)


def test_texels_blend_bilinearly_between_their_centres():
    """Along -X (u = 0.5) the ray falls between the centres of columns 3 and 4 of an 8-wide picture: their mean. On the
    seam (+X, u = 0) the columns wrap: the mean of the last column and the first."""
    picture = np.zeros((4, 8, 3), dtype=np.float32)
    picture[:, :, 0] = np.arange(8) * 10.0
    assert seen((-1, 0, 0), picture=picture)[0] / 255 == pytest.approx(35.0, abs=1e-3)
    assert seen((1, 0, 0), picture=picture)[0] / 255 == pytest.approx(35.0, abs=1e-3)  # (70 + 0) / 2


@pytest.mark.parametrize("width, height", [(96, 64), (64, 96), (33, 33)])
def test_rays_follow_the_pinhole_camera(width, height):
    """The contract's field of view is horizontal at every image shape; pixel centres sit at half pixels; the image's
    right is forward x up, its top row above the centre. The outermost pixel centres are (1 - 1/width) of the half
    width out."""
    fov_deg = 63.0
    rays = camera_rays(camera((-1, 0, 0), fov_deg=fov_deg), width, height)
    assert rays.shape == (height, width, 3)
    assert np.linalg.norm(rays, axis=2) == pytest.approx(1.0, abs=1e-9)
    half = math.tan(math.radians(fov_deg) / 2)
    left, right = rays[height // 2, 0], rays[height // 2, -1]
    if height % 2:
        assert left[2] == pytest.approx(0, abs=1e-9)  # the middle row is level
    assert right[1] / -right[0] == pytest.approx(half * (1 - 1 / width), rel=1e-9)  # right is +Y looking along -X
    assert left[1] / -left[0] == pytest.approx(-half * (1 - 1 / width), rel=1e-9)
    top = rays[0, width // 2]
    assert top[2] / -top[0] == pytest.approx(half * height / width * (1 - 1 / height), rel=1e-9)
    if width % 2 and height % 2:
        assert rays[height // 2, width // 2] == pytest.approx([-1, 0, 0], abs=1e-12)


def test_an_up_vector_off_square_is_made_square():
    """A camera looking down with the world's up still has an upright image: the middle column's rays have no sideways
    part, and the top row looks higher than the bottom one."""
    rays = camera_rays(camera((-1, 0, -0.5), up=(0, 0, 1), fov_deg=40.0), 9, 7)
    assert rays[:, 4, 1] == pytest.approx(0, abs=1e-12)
    assert rays[0, 4, 2] > rays[3, 4, 2] > rays[6, 4, 2]


def panorama_camera(forward=(-1, -0.5, 0.3), up=(0, 0, 1)):
    """A Spherical camera (the 360 degrees of the environment camera; its field of view is not used)."""
    return {"lens": "spherical", "position": [0, 0, 1.5], "forward": list(forward), "up": list(up), "horizontalFov_deg": 63.0}


def angle_deg(a, b):
    return math.degrees(math.acos(float(np.clip(np.dot(a, b), -1, 1))))


def test_BL_008_the_environment_cameras_rays_follow_its_mapping():
    """Audit 2026-11-28 section 2: column c from the left, row r from the top, W x H pixels at their centres,
    lon = 360 degrees (((c + 0.5) / W) - 0.5), lat = 90 degrees - 180 degrees (r + 0.5) / H, the ray cos lat sin lon right +
    sin lat up + cos lat cos lon forward, right = forward x up and up made square. At 64 x 32 a pixel is 5.625 degrees: the
    centre of the image lies between its two middle columns and rows, column 0 and column 63 are 2.8125 degrees from the
    seam straight behind the camera, row 0 is 2.8125 degrees from up."""
    width, height = 64, 32
    camera = panorama_camera()
    rays = camera_rays(camera, width, height)
    assert rays.shape == (height, width, 3)
    assert np.linalg.norm(rays, axis=2) == pytest.approx(1.0, abs=1e-9)
    forward = np.asarray(camera["forward"], dtype=np.float64)
    forward /= np.linalg.norm(forward)
    right = np.cross(forward, camera["up"])
    right /= np.linalg.norm(right)
    up = np.cross(right, forward)
    pixel = 360 / width
    for row, column in ((0, 0), (0, 63), (5, 17), (16, 40), (31, 12), (15, 31), (16, 32), (10, 63)):
        lon, lat = math.radians(360 * ((column + 0.5) / width - 0.5)), math.radians(90 - 180 * (row + 0.5) / height)
        expected = math.cos(lat) * math.sin(lon) * right + math.sin(lat) * up + math.cos(lat) * math.cos(lon) * forward
        assert rays[row, column] == pytest.approx(expected, abs=1e-9), (row, column)
    middle = rays[15:17, 31:33].reshape(-1, 3)  # the four pixels round the centre look forward, half a pixel either side
    assert (middle.mean(axis=0) / np.linalg.norm(middle.mean(axis=0))) == pytest.approx(forward, abs=1e-9)
    assert all(angle_deg(ray, forward) == pytest.approx(math.hypot(pixel / 2, pixel / 2), abs=0.05) for ray in middle)
    for column, side in ((0, -1), (63, 1)):
        ray = rays[15, column]  # the equator's rows are 2.8125 degrees off it: leave them out of the longitude
        lon = math.degrees(math.atan2(np.dot(ray, right), np.dot(ray, forward)))
        assert lon == pytest.approx(side * (180 - pixel / 2), abs=1e-6)
    assert angle_deg(rays[0, 20], up) == pytest.approx(pixel / 2, abs=1e-6)
    assert angle_deg(rays[31, 20], -up) == pytest.approx(pixel / 2, abs=1e-6)


def test_BL_008_a_lens_the_sky_code_does_not_map_raises():
    assert sky_colour.MAPPED_LENSES == ("pinhole", "normal", "spherical")
    with pytest.raises(ValueError, match="orthographic"):
        camera_rays({**camera((-1, 0, 0)), "lens": "orthographic"}, 8, 8)


def test_BL_008_the_default_the_depth_of_field_and_the_fisheye_lenses_are_mapped_as_the_pinhole():
    """The sky code draws the pinhole's directions for every lens the loader draws as a perspective camera, and for a camera
    with no lens (the loader's hand-built test packages)."""
    bare = camera((-1, 0.2, 0.1), fov_deg=63.0)
    expected = camera_rays(bare, 20, 12)
    for lens in ("pinhole", "normal", "fisheye"):
        assert np.array_equal(camera_rays({**bare, "lens": lens}, 20, 12), expected), lens
