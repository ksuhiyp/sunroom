# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The sky layers of a day job with a sky picture (AC-12-3, design section 6.3; docs/scene-contract.md section 7): where
the camera sees the sky picture, directly or through architectural glass, how much of each pixel it covers, the
picture's own colour there, the radiance the sky puts in the pixel and the transmission of the glass it is seen through.
tone.display puts the picture's colour back there, as it puts back the unlit materials'. Nothing here changes the light.

The mark: the scene loader adds `skymark` (scene_loader.SKY_MARKER_*), a `constantinfinite` light that only camera rays
see, in its own light group; the film's RADIANCE_GROUP for that group over its radiance is, per pixel and channel, the
share of the pixel's camera paths that reach the environment directly or through glass, times the glass's transmission
in that channel. That product is split in two (the look fixes' final review C1): the glass's transmission T, the
window's mean mark (`coverage_and_transmission`), and the coverage, the mark over T, 1 inside a window whatever the
glass passes. The composite blends the picture's colour in by the coverage; the glass gives the colour its hue only
(ruling R20), and the transmission layer keeps T for the physical variant (tone.GLASS_DIMS_THE_SKY). Taken as the
coverage, the product (about 0.6 behind SH3D's window glass) had put the glass's undenoised reflection of the room back
at weight 0.4 in every pane: grain of 18.5 levels on Example7's pane and 8.2 on Tiny Flat's, where Plan 2 and SunFlow
show about 0.3.

Behind a lamp's glowing glass (BL-001; Plan 7 spec section 6.1): a camera ray that crosses stop-glass counts as bounced, so
the first marker is blind past it. When the scene draws its sky picture by day and has stop-glass, the loader adds a second
marker (scene_loader.SKY_MARKER2_*) that a camera ray sees after a specular event too, gives every stop-glass object the
id materials.STOP_GLASS_ID and every glow the light group scene_loader.GLOW_GROUP; the job reads three more outputs
(`behind_glass_film_outputs`). The second marker is seen by every ray that never bounced as well, so the stop-glass part of
the mark is the second mark past the first, where the stop-glass covers the pixel (`stop_glass_mark`). The window's mark
and the stop-glass mark are settled apart (`coverage_and_transmission` on each: a lamp's kt x T and the window's T are not
averaged in one box) and merged: the coverages add, clipped to 1, the transmission is their coverage-weighted mean. Behind
the glass the sky's radiance S is the film's radiance less the glow G (EMISSION there is the glass's own glow, and the sky
past it is not in EMISSION), and G is a layer of its own, which tone.display adds back over the painted sky.

The lenses (BL-008, AC-16-1; Plan 7 spec section 6.2): the sky picture is painted along the rays of the job's own lens
(`sky_colour.camera_rays`: the pinhole's, or the environment camera's for Spherical). A thin lens (Depth of field) blurs the
window's edges and the sky's mark with them: the marks of an edge spread over the blur at infinity, `SkyView.rim_px` pixels
(`lenses.blur_at_infinity_px`, 0 for every other lens), so the sun's margin and the settle reach (`coverage_and_transmission`)
and the rebase's (`rebase_on_denoised`) grow by it. At `rim_px` 0 everything is as it was in 0.7.0. The marks are settled as
an image's: a Spherical image's first and last columns are one seam, but a window the seam cuts is measured as two panes (the
box sums and the distances stop at the image's edges), and the sun on the seam is left out at both edges.
"""
import functools
import io
import math
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

import numpy as np
import pyluxcore
from PIL import Image

from sunroom_render import lenses, tone
from sunroom_render.materials import STOP_GLASS_ID
from sunroom_render.scene_loader import GLOW_GROUP, SKY_MARKER2_GROUP, SKY_MARKER_GROUP, SKY_MARKER_RADIANCE
from sunroom_render.sky_colour import camera_rays, picture_along

# The sun's disc is not sky (design section 6.3): LuxCore 2.10.1's `sun` at relsize 1 has the angular radius asin(sun
# radius / mean distance) = asin(695500 / 149600000) (its source's two constants, in km); the pixel filter spreads the disc
# by up to `skyLayers.sunMargin_px` pixels (test_AC_12_3_the_sun_seen_directly_is_not_sky measures it)
SUN_HALF_ANGLE_DEG = math.degrees(math.asin(695500 / 149600000))
# The glass's reflection R (spec section 3.1, MT7) is the raw film's, whose few reflected samples are grainy: it is smoothed
# by a guided filter (He, Sun and Tang 2010) over the fully covered pixels, its guide the image's own luminance there divided
# by the painted sky's (the view's own pattern taken out), so the reflection of a bright object keeps its edges. A window of
# REFLECTION_RADIUS_PX (11 x 11 pixels); edges in the guide weaker than REFLECTION_EDGE_SHARE of the pane's median are
# smoothed over. Measured (docs/phase2-log.md, Plan 9: window and sky, "The reflection"): the largest pane noise at +1 EV of
# the fixture's 0.6 and tinted glass at 64 samples, sixteen renders, 1.29 with a plain 7 x 7 mean, 0.42 with these (one
# render unsmoothed: 5.37; checks.paneNoiseMax 1.0). Measured on the test fixture only (render-core/tests/fixturegen.py);
# re-measured on the pack at Task 13
REFLECTION_RADIUS_PX = 5
REFLECTION_EDGE_SHARE = 0.1
_PICTURE_FLOOR = 1e-3  # the painted sky's linear luminance the guide is divided by is at least this: a division guard
_TINT_EPSILON = 1e-3  # a glass whose channels pass within this of each other is clear: the picture's colour as it is
# `skyLayers` of config/tunables.json (the painted sky's detection settings), at their values of renderer 0.8.1:
#   sunMargin_px 2         the pixel filter spreads the sun's disc by up to this many pixels
#   settleRadius_px 7      a window's transmission is the mean mark over a 15 x 15 box (coverage_and_transmission); 0: no settle
#   settleReach_px 4       a settled pixel has no unmarked pixel within this many pixels (plus the lens's rim_px)
#   settleFloor 0.05       a mark below this is no sky: a wall, a frame, the pixel filter's tail beside them
#   settleEdge 0.25        a mark below this share of the window's transmission is a frame, a bar or a wall, not glass
#   settleNear 0.9         through glass, a mark this close to the window's transmission is a pixel the sky covers fully
#   settleNoise 0.005      marks that vary by more than this share of their mean are seen through glass; an open window's do not
#   rebaseRadius_px 3      a rim pixel of a denoised image takes its background from the pixels beside it within this


def sky_film_outputs(first: int, folder: Path) -> dict[str, object]:
    """LuxCore film output `film.outputs.<first>` for the sky by day (AC-12-3): RADIANCE_GROUP for the sky marker's group
    (scene_loader.SKY_MARKER_GROUP), the marker's radiance x the share of each pixel's camera paths that reach the
    environment directly or through architectural glass (x the glass's transmission); `read_sky_layers` reads it with
    EMISSION, the radiance of the lights the camera sees there, which every job's film has since Plan 3
    (engine.film_outputs numbers both). `first` must be above the numbers of the outputs the job already has. It is never
    written (the engine saves its own images), but LuxCore wants a file name in a format it can write: `.exr`."""
    return {
        f"film.outputs.{first}.type": "RADIANCE_GROUP",
        f"film.outputs.{first}.id": SKY_MARKER_GROUP,
        f"film.outputs.{first}.filename": str(Path(folder) / "sky-mark.exr"),
    }


def behind_glass_film_outputs(first: int, folder: Path) -> dict[str, object]:
    """LuxCore film outputs `film.outputs.<first>` to `<first + 2>` for the sky behind glowing glass (BL-001), for a scene
    whose SceneStats.sky_behind_glass is set: RADIANCE_GROUP for the second marker's group (scene_loader.SKY_MARKER2_GROUP),
    OBJECT_ID_MASK for materials.STOP_GLASS_ID (the stop-glass's share of each pixel: an object id, since PATHOCL takes one
    MATERIAL_ID_MASK and the unlit layers have it; spike D3) and RADIANCE_GROUP for scene_loader.GLOW_GROUP (the glow alone).
    `read_sky_layers(..., behind_glass=True)` reads them with the sky's and the film's RGB. No INDIRECT_SPECULAR_TRANSMIT
    (spike D4: S is the radiance less the glow; and PATHCPU crashes at Start() with it while the clamp is on). `first` must be
    above the numbers of the outputs the job already has; the files are never written."""
    folder = Path(folder)
    values: dict[str, object] = {}
    for number, (kind, ident, name) in enumerate((("RADIANCE_GROUP", SKY_MARKER2_GROUP, "sky-mark2.exr"),
                                                  ("OBJECT_ID_MASK", STOP_GLASS_ID, "stop-glass-mask.exr"),
                                                  ("RADIANCE_GROUP", GLOW_GROUP, "glow.exr")), first):
        values |= {f"film.outputs.{number}.type": kind, f"film.outputs.{number}.id": ident,
                   f"film.outputs.{number}.filename": str(folder / name)}
    return values


@dataclass(frozen=True)
class SkyView:
    """The sky picture as a job's camera sees it, worked out once per job (the camera is fixed) and used for every preview
    and the final image."""
    colour: np.ndarray  # (height, width, 3) float32, top row first: the picture's sRGB colour along each pixel's ray
    beside_sun: np.ndarray  # (height, width) float32: 0 where the ray meets the sun's disc (it is not sky), else 1
    rim_px: int = 0  # how far the job's lens blurs an edge at infinity, in pixels (lenses.blur_at_infinity_px; 0: no blur)


def sky_view(picture: bytes, render: dict, tunables: dict) -> SkyView:
    """The SkyView of the sky picture `picture` (encoded image bytes, SceneStats.sky_picture) for the package's camera and
    image size (sky_colour: the job's lens, one of sky_colour.MAPPED_LENSES). By day, the pixels whose ray passes within the
    sun's angular radius plus `skyLayers.sunMargin_px` pixels of `environment.sun.direction` are the sun's, not the sky's.
    A pixel is `lenses.pixel_angle_rad` (the field of view over the width, the whole turn over it for the panorama; the
    largest, at the centre of a perspective image), and the margin grows by `rim_px`, the blur of the job's thin lens at
    infinity."""
    with Image.open(io.BytesIO(picture)) as image:
        pixels = np.asarray(image.convert("RGB"))
    camera, size = render["camera"], render["image"]
    rays = camera_rays(camera, size["width"], size["height"])
    rim_px = lenses.blur_at_infinity_px(camera, size)
    beside_sun = np.ones(rays.shape[:2], dtype=np.float32)
    sun = render["environment"]["sun"]
    if sun["enabled"]:
        towards = np.asarray(sun["direction"], dtype=np.float64)
        pixel = lenses.pixel_angle_rad(camera, size)
        margin_px = tunables["skyLayers"]["sunMargin_px"]
        limit = math.cos(math.radians(SUN_HALF_ANGLE_DEG) + (margin_px + rim_px) * pixel)
        beside_sun[rays @ (towards / np.linalg.norm(towards)) >= limit] = 0
    return SkyView(picture_along(pixels, rays), beside_sun, rim_px)


class SkyLayers(NamedTuple):
    """The sky layers of a film (`read_sky_layers`), float32, top row first; LinearImage's sky_mask, sky_colour,
    sky_radiance, sky_transmission and sky_glow."""
    mask: np.ndarray
    colour: np.ndarray
    radiance: np.ndarray
    transmission: np.ndarray
    glow: np.ndarray | None


def read_sky_layers(film, view: SkyView, tunables: dict, emission: np.ndarray | None = None,
                    behind_glass: bool = False) -> SkyLayers:
    """The sky layers of a film that has `sky_film_outputs` and an EMISSION output (and `behind_glass_film_outputs` and RGB
    when `behind_glass`). `emission` is that EMISSION already read, top row first (engine.read_light_layers), or None to read
    it here. The marks are settled with `view.rim_px`, the blur of the job's lens at infinity (`coverage_and_transmission`).

    `mask` (height, width) is how much of each pixel the sky covers, 0 to 1, whatever the glass passes
    (`coverage_and_transmission`), and 0 at the sun. `colour` (height, width, 3) is the picture's colour from `view`, through
    tinted glass with the glass's hue (ruling R20: its transmission normalised so that its clearest channel is 1, applied
    in linear light, `_through_glass`); undimmed. `radiance` (height, width, 3) is the film's EMISSION where the mask is
    above 0 and 0 elsewhere: the radiance the sky puts in the pixel, sample for sample the part of the raw film's radiance
    it accounts for (lamps the camera sees are in EMISSION too, and are left out with the mask). `transmission` (height,
    width) is what the glass passes in its clearest channel where the mask is above 0 (1 for an open window) and 0
    elsewhere: the physical variant (tone.GLASS_DIMS_THE_SKY) dims the colour by it. `glow` is None without `behind_glass`.

    With `behind_glass` (BL-001) the stop-glass mark (`stop_glass_mark`: the second marker past the first, where the
    OBJECT_ID_MASK of STOP_GLASS_ID, read at index 0, is above 0) is settled apart from the window's mark, each by
    `coverage_and_transmission`, and the two merged: the coverage is their sum, clipped to 1, the transmission their
    coverage-weighted mean, per channel. Where the stop-glass coverage is above 0 (and the ray misses the sun) `radiance`
    is S = max(RGB - G, 0), G the glow's RADIANCE_GROUP (scene_loader.GLOW_GROUP; spike D4), and `glow` (height, width, 3)
    is G; elsewhere `glow` is 0. RGB is the film's raw RGB output, the radiance the engine reads for a preview's and an
    undenoised final's pixels. That S holds the whole pixel, so where the glass covers a pixel in part (a rim over a wall,
    a frame, the lamp's metal) S is rebased as a denoised final's is (`rebase_on_denoised`, on RGB - G both ways): the
    rest of the pixel is the sky-free pixels beside it, not 0 (`_rebase_rims_behind_glass`)."""
    height, width = film.GetHeight(), film.GetWidth()
    if emission is None:
        emission = _read(film, pyluxcore.FilmOutputType.EMISSION, 3)
    seen = _read(film, pyluxcore.FilmOutputType.RADIANCE_GROUP, 3, SKY_MARKER_GROUP) / np.float32(SKY_MARKER_RADIANCE)
    stop = None
    if behind_glass:
        seen2 = _read(film, pyluxcore.FilmOutputType.RADIANCE_GROUP, 3, SKY_MARKER2_GROUP) / np.float32(SKY_MARKER_RADIANCE)
        stop = stop_glass_mark(seen, seen2, _read(film, pyluxcore.FilmOutputType.OBJECT_ID_MASK, 1))
    coverage, transmission, past = settle_marks(seen, tunables, stop, view.rim_px)
    mask = coverage * view.beside_sun
    sky = mask > 0
    radiance = np.zeros((height, width, 3), dtype=np.float32)
    radiance[sky] = emission[sky]
    glow = None
    if behind_glass:
        behind = (past * view.beside_sun) > 0
        glowing = _read(film, pyluxcore.FilmOutputType.RADIANCE_GROUP, 3, GLOW_GROUP)
        rgb = _read(film, pyluxcore.FilmOutputType.RGB, 3)
        radiance[behind] = np.maximum(rgb[behind] - glowing[behind], 0)
        glow = np.zeros((height, width, 3), dtype=np.float32)
        glow[behind] = glowing[behind]
        _rebase_rims_behind_glass(mask, radiance, rgb - glow, behind,
                                  int(tunables["skyLayers"]["rebaseRadius_px"]) + view.rim_px)
    clearest = _largest(transmission)
    glass = np.where(sky, clearest, 0).astype(np.float32)
    tint = transmission / np.maximum(clearest, np.float32(1e-30))[..., None]
    return SkyLayers(np.ascontiguousarray(mask, dtype=np.float32), _through_glass(view.colour, tint, sky), radiance,
                     np.ascontiguousarray(glass), glow)


def _rebase_rims_behind_glass(mask: np.ndarray, radiance: np.ndarray, rest: np.ndarray, behind: np.ndarray,
                              radius: int) -> None:
    """Changes `radiance` (S, in place) at the pixels behind stop-glass the sky covers in part (`behind`, mask below 1) to
    what `rebase_on_denoised(mask, S, rest, rest, radius)` gives them, `rest` the film's RGB less the glow: their background is
    the sky-free pixels beside them within `radius`, the same reach as the denoised final's (the job's lens grows it, as it
    grows the rim: read_sky_layers passes `skyLayers.rebaseRadius_px` + `SkyView.rim_px`). Worked on the rectangle round
    those pixels only (a lamp is a small part of an image), and no other pixel changes, so a window's layers stay as they
    were."""
    rim = behind & (mask < 1)
    if not rim.any():
        return
    rows, columns = np.flatnonzero(rim.any(axis=1)), np.flatnonzero(rim.any(axis=0))
    margin = 2 * radius + 1  # the rebase's reach, and the reach of the pixels it averages
    part = (slice(max(rows[0] - margin, 0), rows[-1] + margin + 1),
            slice(max(columns[0] - margin, 0), columns[-1] + margin + 1))
    sky = radiance[part].copy()
    rebase_on_denoised(mask[part], sky, rest[part], rest[part], radius)
    here = rim[part]
    radiance[part][here] = sky[here]


def _read(film, kind, channels: int, index: int = 0) -> np.ndarray:
    """Film output `kind` at `index`, (height, width, `channels`) or (height, width) for one channel, top row first."""
    shape = (film.GetHeight(), film.GetWidth()) + ((channels,) if channels > 1 else ())
    layer = np.empty(shape, dtype=np.float32)
    film.GetOutputFloat(kind, layer, index)
    return np.ascontiguousarray(layer[::-1])  # LuxCore's rows run bottom-up


def settle_marks(seen: np.ndarray, tunables: dict, stop: np.ndarray | None = None,
                 rim_px: int = 0) -> tuple[np.ndarray, np.ndarray, np.ndarray | None]:
    """(coverage (height, width), transmission (height, width, 3), the stop-glass's coverage or None) of the window's mark
    `seen` and the stop-glass mark `stop` (`stop_glass_mark`; None: a scene without it, whose coverage and transmission are
    `coverage_and_transmission(seen, tunables)`'s). The two marks are settled apart, each by `coverage_and_transmission` (a lamp's
    kt x T and the window's T beside it are not averaged in one box), each with the job's `rim_px`, and merged: the coverage
    is their sum, clipped to 1, the transmission their coverage-weighted mean, per channel (1 where neither covers the pixel)."""
    coverage, transmission = coverage_and_transmission(seen, tunables, rim_px)
    if stop is None:
        return coverage, transmission, None
    past, through = coverage_and_transmission(stop, tunables, rim_px)
    both = coverage + past
    some = both > 0
    merged = np.ones(transmission.shape, dtype=np.float32)
    merged[some] = (coverage[some, None] * transmission[some] + past[some, None] * through[some]) / both[some, None]
    return np.clip(both, 0, 1).astype(np.float32), merged, past


def stop_glass_mark(seen: np.ndarray, seen2: np.ndarray, share: np.ndarray) -> np.ndarray:
    """The stop-glass part of the mark (BL-001), (height, width, 3): max(`seen2` - `seen`, 0) where `share` (height, width,
    the stop-glass's coverage of the pixel) is above 0, else 0. `seen` and `seen2` are the first and the second marker over
    SKY_MARKER_RADIANCE: the second is seen past stop-glass and by every ray that never bounced, the first by the latter
    only, so open sky marks both alike and a mirror (the second marker seen after its specular bounce) has no stop-glass."""
    part = np.maximum(seen2 - seen, 0)
    return np.where((share > 0)[..., None], part, 0).astype(np.float32)


def coverage_and_transmission(seen: np.ndarray, tunables: dict, rim_px: int = 0) -> tuple[np.ndarray, np.ndarray]:
    """(coverage (height, width), transmission (height, width, 3)) from the mark `seen` (height, width, 3, not clipped):
    the mark is the coverage x the glass's transmission per channel, and noisy through glass. `rim_px` is how far the job's
    lens blurs an edge at infinity (SkyView.rim_px: a thin lens spreads a window's edge over that many pixels more); 0
    for every other lens, and then everything below is as it was.

    LuxCore passes a camera ray through architectural glass at random (three times in four for glass that passes all,
    weighted by 4/3; less often for glass that passes less), so the mark through glass varies from pixel to pixel: a
    standard deviation of 2 to 6 % at 64 to 512 samples for clear glass (Task 3), about 14 % at 64 for glass that passes
    0.6, which the denoiser leaves as it is (measured: 8.9 % before it, 8.3 % after, in panes of 6 px). An open window's
    mark has none: the ray reaches the sky or not. So:

    - The transmission T is the window's mean mark, per channel: over the window's settled pixels (marked, at least
      `skyLayers.settleFloor`, with no unmarked pixel within `skyLayers.settleReach_px` (4) + `rim_px` pixels: the pixel
      filter spreads an edge over two or three, a thin lens over `rim_px` more, and a mean taken there came out 1 % low at
      a window's corners) in the (2 `skyLayers.settleRadius_px` + 1)^2 box round a pixel; for a pane too small to hold one
      (under 9 px, between mullions), over its marked pixels with no unmarked pixel next to them.
      A marked pixel with neither in reach (a slit) keeps its own mark as the coverage and the mark's hue as its tint, as
      before the split.
    - The coverage is the mark's largest channel over T's, clipped to [0, 1], also at an unmarked pixel (the pixel
      filter spreads the sky's samples a pixel or two over a frame or a bar: their faint share of the sky's radiance has
      to come out of them as it does elsewhere).
    - Through glass (the marks the mean is taken over vary by more than `skyLayers.settleNoise` of it), a pixel with no edge
      pixel next to it (unmarked, or marked below `skyLayers.settleEdge` x T: a frame, a bar, a wall), or whose mark is at
      least `skyLayers.settleNear` x T, is fully covered (1): the sky covers it, whatever the glass passes, and no noise is
      left there. The pixels at an edge keep their part coverage, with the noise of the mark: a rim a pixel or two wide. An
      open window's coverage is its mark, exactly.

    Windows of different glass within the box's reach are averaged together. A mark that is not finite counts as no
    sky. Only the rectangle round the marked pixels is worked on (a window is a small part of most images)."""
    settings = tunables["skyLayers"]
    floor, edge_share = settings["settleFloor"], settings["settleEdge"]
    near_share, noisy = settings["settleNear"], settings["settleNoise"]
    radius = int(settings["settleRadius_px"])
    reach = int(settings["settleReach_px"]) + rim_px  # a settled pixel has no unmarked pixel within this
    if not np.isfinite(seen).all():  # a NaN or infinite mark is no sky; left in, the box sums carry it to every pixel
        seen = np.where(np.isfinite(seen), seen, 0).astype(np.float32)  # within reach (re-review N3)
    largest = _largest(seen)
    if radius == 0:  # `settleRadius_px` 0, the settle off (BL-135's default): the coverage is the mark, the hue its own
        return _unsettled(seen, largest)
    marked = largest >= floor
    coverage = np.clip(largest, 0, 1).astype(np.float32)
    transmission = np.ones(seen.shape, dtype=np.float32)
    if not marked.any():
        return coverage, transmission
    rows, columns = np.flatnonzero(marked.any(axis=1)), np.flatnonzero(marked.any(axis=0))
    margin = radius + reach  # pixels round the rectangle, where the image has them, for the distances and the box
    part = (slice(max(rows[0] - margin, 0), rows[-1] + margin + 1),
            slice(max(columns[0] - margin, 0), columns[-1] + margin + 1))
    seen, largest, marked = seen[part], largest[part], marked[part]
    # near[k]: an unmarked pixel within k pixels. Only two levels are read, next to the pixel (k = 1) and at the reach, so only
    # those are kept: the dilation is worked level by level and the earlier ones dropped (the cost does not grow with rim_px)
    near_one = near_reach = (~marked).astype(np.float32)
    for level in range(1, reach + 1):
        near_reach = _spread(near_reach, np.maximum)
        if level == 1:
            near_one = near_reach
    mean = np.full(seen.shape, np.nan)  # T per channel
    noise = np.zeros(largest.shape)  # the standard deviation of the marks T is the mean of, over T

    def window_mean(wanted, weight):  # T and its noise at the `wanted` pixels with a `weight` pixel in the box
        weight = weight.astype(np.float64)
        count = _box_sum(weight, radius)
        found = wanted & (count > 0)
        for channel in range(3):
            mean[..., channel][found] = (_box_sum(seen[..., channel] * weight, radius)[found]
                                         / count[found])
        average = _box_sum(largest * weight, radius)[found] / count[found]
        squares = _box_sum(np.square(largest, dtype=np.float64) * weight, radius)[found] / count[found]
        noise[found] = np.sqrt(np.maximum(squares - average ** 2, 0)) / np.maximum(average, 1e-30)
        return found

    some = largest > 0  # a pixel with any mark: marked, or a faint tail of the pixel filter beside a window
    window_mean(some, (near_reach == 0) & marked)  # the settled pixels
    small = some & np.isnan(mean[..., 0])
    if small.any():  # panes under 9 px: their pixels with no unmarked pixel next to them, then with no dim one
        found = window_mean(small, (near_one == 0) & marked)
        if found.any():  # a bar's blurred pixels are often above settleFloor: leave out the pixels next to any pixel
            first = np.where(found, _largest(mean), 0)  # marked under half the first estimate as well
            dim = ~marked | (largest < 0.5 * first)
            window_mean(found, (_spread(dim.astype(np.float32), np.maximum) == 0) & marked)
    estimated = np.isfinite(mean[..., 0])  # marked or a faint tail: its mark is a share of T too
    known = marked & estimated
    clear = np.where(estimated, _largest(mean), 1.0)
    own = coverage[part]
    own[estimated] = np.clip(largest[estimated] / clear[estimated], 0, 1)
    edge = ~marked | (known & (largest < edge_share * clear))
    full = known & (noise > noisy) & ((_spread(edge.astype(np.float32), np.maximum) == 0)
                                      | (largest >= near_share * clear))
    own[full] = 1.0
    passes = transmission[part]
    passes[estimated] = np.clip(mean[estimated], 0, 1)
    alone = marked & ~estimated  # a slit: its own mark's hue, its coverage the mark itself
    passes[alone] = seen[alone] / np.maximum(largest[alone], np.float32(1e-30))[:, None]
    return coverage, transmission


def _unsettled(seen: np.ndarray, largest: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(coverage, transmission) with no settle (`skyLayers.settleRadius_px` 0): the coverage is each pixel's own mark,
    clipped to 1, and the transmission its own hue, the mark over its largest channel (1 where nothing marks the pixel),
    as the slits of `coverage_and_transmission` take it. The settle family's code path off (config/settings-ledger.json)."""
    coverage = np.clip(largest, 0, 1).astype(np.float32)
    transmission = np.ones(seen.shape, dtype=np.float32)
    some = largest > 0
    transmission[some] = seen[some] / largest[some][:, None]
    return coverage, transmission


def _largest(colours: np.ndarray) -> np.ndarray:
    """The largest of the three channels of (height, width, 3) values (a NaN channel gives NaN): several times faster
    than .max(axis=2) on a full image, which NumPy reduces one pixel at a time."""
    return np.maximum(np.maximum(colours[..., 0], colours[..., 1]), colours[..., 2])


def _spread(values: np.ndarray, pick) -> np.ndarray:
    """`pick` (np.maximum, say) of the 3 x 3 pixels round each pixel; the image's edge pixels stand for the ones beyond
    it."""
    height, width = values.shape
    padded = np.pad(values, 1, mode="edge")
    return functools.reduce(pick, [padded[row:row + height, column:column + width]
                                   for row in range(3) for column in range(3)])


def _box_sum(values: np.ndarray, radius: int) -> np.ndarray:
    """The sum of `values` (float64) over the (2 radius + 1)^2 box round each pixel, cut at the image's edges (running
    sums down the columns, then along the rows, of `values` with `radius` zeros round it: the cost does not grow with
    the box; half the time of a summed-area table read at the four corners)."""
    side = 2 * radius + 1
    height, width = values.shape
    down = np.zeros((height + side, width + 2 * radius))
    np.cumsum(np.pad(values, radius), axis=0, out=down[1:])
    rows = down[side:] - down[:-side]
    across = np.zeros((height, width + side))
    np.cumsum(rows, axis=1, out=across[:, 1:])
    return across[:, side:] - across[:, :-side]


def _through_glass(colour: np.ndarray, tint: np.ndarray, sky: np.ndarray) -> np.ndarray:
    """`colour` (sRGB) with the glass's hue at the `sky` pixels seen through tinted glass: `tint` (height, width, 3) is the
    glass's transmission over its clearest channel, applied in linear light (ruling R20: the hue only, undimmed). Open
    windows and clear glass (the channels within _TINT_EPSILON) keep the picture's colour as it is; when no pixel is
    tinted `colour` itself is returned, shared by the job's images (nothing changes it)."""
    tinted = sky & (np.minimum(np.minimum(tint[..., 0], tint[..., 1]), tint[..., 2]) < 1 - _TINT_EPSILON)
    if not tinted.any():
        return colour
    result = colour.copy()
    result[tinted] = tone.srgb_encode(np.clip(tint[tinted], 0, 1) * tone.srgb_decode(colour[tinted]))
    return result


def sky_reflection(mask: np.ndarray, emission: np.ndarray, radiance: np.ndarray,
                   background: np.ndarray | None) -> np.ndarray:
    """R, the glass's reflection where the camera sees the sky picture (spec section 3.1, look rule MT7), (height, width, 3)
    float32: max(radiance - emission - background, 0) where `mask` (the sky's coverage s) is above 0, and 0 elsewhere.
    `emission` is S, the radiance the sky puts in the pixel as read_sky_layers reads it (before any rebase); `background` is
    the (1 - s)-weighted background the pixel holds besides the sky, as rebase_on_denoised returns it (0 where s is 1), so R
    is the spec's max(radiance - S - (1 - s) x background, 0). With `background` None the radiance is the raw film's, whose
    remainder at a pixel the sky covers in part is its background (tone.display un-weights it as such): R is
    max(radiance - emission, 0) where s is 1, and 0 where 0 < s < 1. A value that is not finite gives 0. The engine uses
    the None form only; the `background` form is kept for the spec's own form of R and its tests.

    The engine passes the raw film and None for every image, the denoised final's too: raw - S is the reflected samples'
    radiance, sample for sample, while the denoised radiance less the raw S is S's own noise (archglass passes a camera ray
    at random), which reads as grain in every pane (docs/phase2-log.md, Plan 9: window and sky, "The reflection")."""
    sky = mask > 0
    if background is None:
        sky = mask >= 1
        rest = radiance[sky].astype(np.float64) - emission[sky]
    else:
        rest = radiance[sky].astype(np.float64) - emission[sky] - background[sky]
    reflection = np.zeros(radiance.shape, dtype=np.float32)
    reflection[sky] = np.maximum(np.nan_to_num(rest, nan=0.0, posinf=0.0, neginf=0.0), 0)
    return reflection


def smooth_reflection(reflection: np.ndarray, mask: np.ndarray, guide: np.ndarray, colour: np.ndarray | None = None,
                      radius: int = REFLECTION_RADIUS_PX, edge_share: float = REFLECTION_EDGE_SHARE) -> np.ndarray:
    """`reflection` (sky_reflection's R, (height, width, 3)) smoothed at the pixels the sky covers fully (`mask` 1) by a guided
    filter (He, Sun and Tang 2010) over those pixels alone, within `radius`: per channel, in each window R is fitted as
    a x Y + b, and the fits' mean a and b give the result, with eps = (`edge_share` x the median Y of those pixels)^2. Y is
    the luminance of `guide` ((height, width, 3), the image's radiance) divided by that of the painted sky, `colour` (the
    sky layers' colour, sRGB; None: not divided), floored at _PICTURE_FLOOR: the picture's own pattern is taken out of the
    guide, so a textured sky is not stamped onto R and does not stop the smoothing. R is taken from the raw film, whose
    reflected samples are few, so it is grainy; a reflection the image shows (a bright object's) is an edge in Y and stays
    sharp, the rest is averaged. 0 elsewhere, never below 0; float32. Worked on the bounding box of those pixels grown by
    `radius` only (pixels outside it carry no weight): the result is the same as over the whole frame."""
    full = mask >= 1
    result = np.zeros(reflection.shape, dtype=np.float32)
    if not full.any():
        return result
    rows, columns = np.flatnonzero(full.any(axis=1)), np.flatnonzero(full.any(axis=0))
    part = (slice(max(rows[0] - radius, 0), rows[-1] + radius + 1),
            slice(max(columns[0] - radius, 0), columns[-1] + radius + 1))
    full = full[part]
    weight = full.astype(np.float64)
    count = np.maximum(_box_sum(weight, radius), 1)

    def mean(values):
        return _box_sum(np.where(full, values, 0), radius) / count

    y = tone.luminance(np.asarray(guide[part], dtype=np.float64))
    if colour is not None:
        painted = tone.luminance(tone.srgb_decode(np.clip(np.nan_to_num(colour[part], nan=0.0), 0, 1)).astype(np.float64))
        y = y / np.maximum(painted, _PICTURE_FLOOR)
    y = np.nan_to_num(y, nan=0.0, posinf=0.0, neginf=0.0)
    y_mean = mean(y)
    variance = mean(y * y) - y_mean * y_mean
    eps = (edge_share * float(np.median(y[full]))) ** 2 + 1e-30
    for channel in range(3):
        r = reflection[part][..., channel].astype(np.float64)
        r_mean = mean(r)
        a = (mean(y * r) - y_mean * r_mean) / (np.maximum(variance, 0) + eps)
        b = r_mean - a * y_mean
        smoothed = mean(a) * y + mean(b)
        result[part][..., channel][full] = np.maximum(smoothed[full], 0)
    return result


def rebase_on_denoised(mask: np.ndarray, sky_radiance: np.ndarray, denoised: np.ndarray, raw: np.ndarray,
                       radius: int) -> np.ndarray:
    """For a denoised final image: changes `sky_radiance` (in place, at the pixels the sky covers) so that the denoised
    radiance minus it is the background tone.display puts back (it un-weights that by 1 - the coverage and blends it in
    at 1 - the coverage). `mask` is the coverage; `denoised` and `raw` are top row first. `radius` is how far a rim pixel
    looks for the pixels beside it (`skyLayers.rebaseRadius_px`; the engine grows it by the job's `SkyView.rim_px`: a thin
    lens's rim is that many pixels wider).

    - A pixel the sky covers fully (coverage 1) has no background: the radiance minus the sky's share is 0 there. Through
      glass the raw film's remainder there is the glass's reflection of the room, undenoised and noisy (the denoiser
      leaves the glass's random pass-through as it is); the composite shows the picture's colour instead (final review C1).
    - A pixel the sky covers in part with a pixel beside it that the sky does not touch (coverage 0) within
      `radius`: the frame, the bar or the wall beside it, as the denoiser left them; its background is their mean
      denoised radiance. The denoiser moves light across a window's edges, so the denoised radiance minus the raw film's
      sky share left halos and black specks there, and the raw remainder the raw grain (Task 3, fix round 1). A pixel
      beside it that is not finite is left out of the mean (T3 M10: one would have made every rim pixel within reach
      non-finite).
    - Any other pixel the sky covers in part (no sky-free pixel within reach: a bar between small panes, whose pixels
      all hold the faint share of the sky the pixel filter spreads over them, or a pixel under a slit) takes the mean of
      the raw remainder (raw - EMISSION) over the pixels within `radius` the sky covers by less than half (the
      bar), un-weighted by their mean 1 - coverage: the raw film's grain averaged over up to 49 pixels. The denoised
      radiance there holds that faint share of the sky smoothed in (a bar showed pale, 100 levels of luma for its 40),
      and the raw remainder alone holds the raw grain. With no such pixel in reach, the pixel's own raw remainder.

    Previews are not denoised and keep the raw remainder as their background (it is exact there).

    Returns the background it used, (height, width, 3) float64: already weighted by 1 - the coverage (the (1 - s) x
    background of spec section 3.1), 0 where the sky covers the pixel fully and where it is not seen. The engine does not
    use it (its R is the raw film's, sky_reflection with `background` None); it is kept for the spec's form and the tests."""
    sky = mask > 0
    if not sky.any():
        return np.zeros(denoised.shape, dtype=np.float64)
    coverage = mask.astype(np.float64)
    finite = np.isfinite(denoised).all(axis=2)
    weight = ((mask == 0) & finite).astype(np.float64)
    count = _box_sum(weight, radius)
    clean = np.where(finite[..., None], denoised, 0).astype(np.float64)
    beside = np.stack([_box_sum(clean[..., channel] * weight, radius) for channel in range(3)], axis=2)
    beside /= np.maximum(count, 1)[..., None]
    part = sky & (mask < 1)
    partly = part & (count > 0)
    background = np.zeros(denoised.shape, dtype=np.float64)
    background[partly] = (1 - coverage[partly])[:, None] * beside[partly]
    inner = part & (count == 0)
    if inner.any():
        rest = (raw - sky_radiance).astype(np.float64)
        usable = sky & (mask < 0.5) & np.isfinite(rest).all(axis=2)
        open_share = _box_sum(np.where(usable, 1 - coverage, 0), radius)
        alone = inner & (open_share <= 0)
        inner &= open_share > 0
        for channel in range(3):
            summed = _box_sum(np.where(usable, rest[..., channel], 0), radius)
            background[..., channel][inner] = (1 - coverage[inner]) * summed[inner] / open_share[inner]
        background[alone] = rest[alone]
    sky_radiance[sky] = (denoised[sky] - background[sky]).astype(np.float32)
    return background
