# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The sky picture along each pixel's camera ray (AC-12-3, BL-008, design section 6.3): what the image shows where the
camera sees the sky by day, the picture's own colour, painted by the tone step (tone.display) over the sky LuxCore renders.

The camera is the job's lens as the scene loader gives it to LuxCore (`apply_camera`, `lenses.camera_props`), at
`camera.position` looking along `camera.forward`, its frame made square as LuxCore's look-at makes it (right = forward x
up, then up = right x forward), pixel centres at half pixels, the top row first. The lenses the sky code maps are
MAPPED_LENSES (`lenses.rendered_lens`: the Fisheye is the Default lens); a lens outside them raises, and the engine gives
such a job no sky layers.

- Pinhole, Depth of field (`normal`) and the Fisheye: LuxCore's perspective camera, a pinhole's directions (the thin lens
  blurs the image, not the directions' mean), the contract's field of view across the image's width at every shape
  (LuxCore applies `fieldofview` to the longer side, and the scene loader turns it into the vertical one for a portrait
  image). The screen window's one-pixel shift (lenses.screen_window, R-T8b) only puts LuxCore's image back on this pinhole
  projection (test_edges_land_on_the_pinhole_projection), so it does not appear here.
- Spherical: LuxCore's environment camera at 360 degrees (audit 2026-11-28-luxcore-lens-tools section 2): the centre of the
  image forward, x to the right, rows from up to down, `lon = 360 degrees (((c + 0.5) / W) - 0.5)` for column c, `lat = 90
  degrees - 180 degrees (r + 0.5) / H` for row r, the ray cos lat sin lon right + sin lat up + cos lat cos lon forward. The
  rows are the GPU's (spike D5): the CPU's rays are one row too high, so a CPU render differs from this mapping by that row
  and no more, and nothing here is shifted to fit it. A square image maps both axes the same (the whole turn across the
  width, the whole half turn down the height).

The picture faces as the scene loader's `infinite` light does (scene_loader.SKY_TEXTURE_TRANSFORMATION): a direction d of
frame C reads the map at u = atan2(-d.y, d.x) / 2 pi (from 0 to 1, left to right: the centre along -X, a quarter of the
width along -Y) and v = acos(d.z) / pi (the top row towards +Z), bilinearly between texel centres, the columns wrapping
round the seam and the rows held at the top and the bottom (LuxCore's own lookup blends the top row with the bottom one
at the zenith; the picture's colour there is its top row's).
"""
import math

import numpy as np

from sunroom_render import lenses

# lenses.rendered_lens of a camera whose rays are mapped here
MAPPED_LENSES = (lenses.PINHOLE, lenses.NORMAL, lenses.SPHERICAL)


def camera_rays(camera: dict, width: int, height: int) -> np.ndarray:
    """The unit direction, in frame C, of each pixel's camera ray: (height, width, 3) float64, top row first.
    `camera` is the package's `camera` block (`forward`, `up`, `horizontalFov_deg`, `lens`: a camera with no lens is the
    Default lens). Raises `ValueError` naming the lens when it is not one of MAPPED_LENSES."""
    lens = lenses.rendered_lens(camera)
    if lens not in MAPPED_LENSES:
        raise ValueError(f"the sky code has no mapping for the {lens} lens")
    forward = _unit(np.asarray(camera["forward"], dtype=np.float64))
    right = _unit(np.cross(forward, np.asarray(camera["up"], dtype=np.float64)))
    up = np.cross(right, forward)
    if lens == lenses.SPHERICAL:
        lon = 2 * math.pi * ((np.arange(width) + 0.5) / width - 0.5)
        lat = math.pi * (0.5 - (np.arange(height) + 0.5) / height)
        return (np.cos(lat)[:, None, None] * np.sin(lon)[None, :, None] * right + np.sin(lat)[:, None, None] * up
                + (np.cos(lat)[:, None] * np.cos(lon)[None, :])[..., None] * forward)
    half = math.tan(math.radians(camera["horizontalFov_deg"]) / 2)
    across = (2 * (np.arange(width) + 0.5) / width - 1) * half
    down = (1 - 2 * (np.arange(height) + 0.5) / height) * half * height / width
    rays = forward + across[None, :, None] * right + down[:, None, None] * up
    return rays / np.linalg.norm(rays, axis=2, keepdims=True)


def picture_along(equirect: np.ndarray, rays: np.ndarray) -> np.ndarray:
    """The picture's value along each of `rays` (..., 3), as float32 of shape (..., channels): an 8-bit picture's values
    / 255 (sRGB, 0 to 1), any other picture's values as they are."""
    rows, columns = equirect.shape[:2]
    values = equirect.astype(np.float32) / (np.float32(255) if equirect.dtype == np.uint8 else np.float32(1))
    u = np.mod(np.arctan2(-rays[..., 1], rays[..., 0]) / (2 * math.pi), 1.0)
    v = np.arccos(np.clip(rays[..., 2], -1.0, 1.0)) / math.pi
    x = u * columns - 0.5
    y = np.clip(v * rows - 0.5, 0, rows - 1)
    x0, y0 = np.floor(x), np.floor(y)
    fx, fy = (x - x0)[..., None].astype(np.float32), (y - y0)[..., None].astype(np.float32)
    left, right = x0.astype(np.intp) % columns, (x0.astype(np.intp) + 1) % columns
    top, bottom = y0.astype(np.intp), np.minimum(y0.astype(np.intp) + 1, rows - 1)
    upper = values[top, left] * (1 - fx) + values[top, right] * fx
    lower = values[bottom, left] * (1 - fx) + values[bottom, right] * fx
    return (upper * (1 - fy) + lower * fy).astype(np.float32)


def sky_colour_image(equirect: np.ndarray, camera: dict, width: int, height: int) -> np.ndarray:
    """The picture's colour along each pixel's camera ray: (height, width, 3) float32, top row first; for the 8-bit sky
    picture (rows, columns, 3) its sRGB colour from 0 to 1 (picture_along)."""
    return picture_along(equirect, camera_rays(camera, width, height))


def _unit(vector: np.ndarray) -> np.ndarray:
    return vector / np.linalg.norm(vector)
