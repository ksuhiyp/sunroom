# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The sky layers' arithmetic (AC-12-3, sky_layers.py) on synthetic marks: the coverage of each pixel kept apart from the
transmission of the glass it is seen through (final review C1, ruling R20), and the background a denoised image gives
the pixels the sky covers in part. Real renders of the same are in test_engine.py and test_scene_loader.py."""
import numpy as np
import pytest

from sunroom_render import sky_layers
from sunroom_render.config import load_config

TUNABLES = load_config().tunables
SUN_MARGIN_PX = TUNABLES["skyLayers"]["sunMargin_px"]  # the settings under test, as config/tunables.json has them (BL-135)
REBASE_RADIUS_PX = TUNABLES["skyLayers"]["rebaseRadius_px"]
HEIGHT, WIDTH = 40, 60
PANE = (slice(8, 32), slice(10, 50))  # a window 24 x 40 px in a wall


def marks_through(transmission, rng, noise=0.14, panes=None):
    """The marker's light group over its radiance, per pixel and channel, as LuxCore leaves it: 0 on the wall, the
    glass's `transmission` x a random factor (archglass passes a camera ray at random: about 14 % from pixel to pixel at
    64 samples for glass that passes 0.6) inside the window, the edges anti-aliased by the pixel filter (a column and a
    row at half coverage). `panes` (columns, rows) cuts the window with bars two pixels wide."""
    covered = np.zeros((HEIGHT, WIDTH), dtype=np.float32)
    covered[PANE] = 1.0
    rows, columns = PANE
    covered[rows.start - 1, columns], covered[rows.stop, columns] = 0.5, 0.5
    covered[rows, columns.start - 1], covered[rows, columns.stop] = 0.5, 0.5
    if panes is not None:
        for x in range(columns.start + panes[0], columns.stop - 1, panes[0] + 2):
            covered[rows, x:x + 2] = 0.0
            covered[rows, x - 1] *= 0.5
            covered[rows, x + 2] *= 0.5
        for y in range(rows.start + panes[1], rows.stop - 1, panes[1] + 2):
            covered[y:y + 2, columns] = 0.0
    factor = np.clip(1 + noise * rng.standard_normal((HEIGHT, WIDTH)), 0, None).astype(np.float32)
    return covered[..., None] * factor[..., None] * np.asarray(transmission, dtype=np.float32), covered


def test_AC_12_3_coverage_is_kept_apart_from_the_glass_transmission():
    """C1: inside a window of glass that passes 0.6, the coverage is 1 (not 0.6, which the composite took as coverage and
    so put the glass's undenoised reflection back at weight 0.4: every pane speckled) and the transmission is the glass's
    0.6 per channel, the window's mean mark (a mean over the 15 x 15 box: within 0.04 of 0.6 with marks this noisy,
    fewer of them near the window's corners); the wall stays at coverage 0; an edge pixel keeps its part coverage."""
    rng = np.random.default_rng(20)
    seen, covered = marks_through((0.6, 0.6, 0.6), rng)
    coverage, transmission = sky_layers.coverage_and_transmission(seen, TUNABLES)
    rows, columns = PANE
    inside = (slice(rows.start + 1, rows.stop - 1), slice(columns.start + 1, columns.stop - 1))
    assert coverage[inside].min() == 1.0
    assert transmission[inside] == pytest.approx(0.6, abs=0.04)
    assert transmission[inside].mean() == pytest.approx(0.6, abs=0.01)
    assert coverage[covered == 0].max() == 0
    edge = coverage[rows, columns.start - 1]
    assert 0.3 < edge.mean() < 0.7 and edge.max() < 1


def test_AC_12_3_tinted_glass_keeps_its_tint_as_transmission():
    """A tinted pane (0.5, 0.8, 0.5): the transmission carries the tint per channel; the coverage stays 1 inside."""
    rng = np.random.default_rng(21)
    seen, _ = marks_through((0.5, 0.8, 0.5), rng)
    coverage, transmission = sky_layers.coverage_and_transmission(seen, TUNABLES)
    rows, columns = PANE
    inside = (slice(rows.start + 1, rows.stop - 1), slice(columns.start + 1, columns.stop - 1))
    assert coverage[inside].min() == 1.0
    assert transmission[inside].reshape(-1, 3).mean(axis=0) == pytest.approx([0.5, 0.8, 0.5], abs=0.01)
    hue = transmission[inside] / transmission[inside].max(axis=-1, keepdims=True)
    assert hue.reshape(-1, 3) == pytest.approx(np.tile([0.625, 1.0, 0.625], (hue.size // 3, 1)), abs=1e-5)  # exact


def test_AC_12_3_an_open_window_keeps_its_exact_coverage():
    """An open window's mark has no noise (the ray reaches the sky or not): inside it the coverage is 1, at its
    anti-aliased edges the mark itself, and the transmission is 1."""
    seen, covered = marks_through((1.0, 1.0, 1.0), np.random.default_rng(22), noise=0.0)
    coverage, transmission = sky_layers.coverage_and_transmission(seen, TUNABLES)
    assert np.array_equal(coverage, covered)
    assert transmission[covered > 0] == pytest.approx(1.0)


def test_AC_12_3_small_panes_between_mullions_are_fully_covered_inside():
    """Panes under 9 px (6 x 6 between bars two pixels wide; Task 3 M5, M16): no pixel of them is 4 px from a bar, so
    none can be settled the way a large window is; the pixels with no bar beside them still take coverage 1, and the
    transmission is still the glass's."""
    rng = np.random.default_rng(23)
    seen, covered = marks_through((0.6, 0.6, 0.6), rng, panes=(6, 6))
    coverage, transmission = sky_layers.coverage_and_transmission(seen, TUNABLES)
    bar = covered < 0.25
    padded = np.pad(bar, 1, mode="edge")
    beside_a_bar = np.any([padded[r:r + HEIGHT, c:c + WIDTH] for r in range(3) for c in range(3)], axis=0)
    clear_inside = (covered == 1) & ~beside_a_bar
    assert clear_inside.sum() > 100
    assert coverage[clear_inside].min() == 1.0
    assert transmission[clear_inside] == pytest.approx(0.6, abs=0.05)
    assert coverage[covered == 0].max() == 0


def test_AC_12_3_no_mark_is_no_sky():
    seen = np.zeros((HEIGHT, WIDTH, 3), dtype=np.float32)
    coverage, transmission = sky_layers.coverage_and_transmission(seen, TUNABLES)
    assert coverage.max() == 0 and coverage.shape == (HEIGHT, WIDTH) and transmission.shape == (HEIGHT, WIDTH, 3)


def test_AC_12_3_a_non_finite_denoised_pixel_spreads_to_no_rim():
    """T3 M10: the background of a rim pixel is the mean of the denoised pixels beside it with no sky; one NaN or infinite
    denoised pixel among them is left out of that mean instead of turning every rim pixel within reach non-finite."""
    mask = np.zeros((HEIGHT, WIDTH), dtype=np.float32)
    mask[PANE] = 1.0
    rows, columns = PANE
    mask[rows, columns.start - 1] = 0.5  # a rim column
    denoised = np.full((HEIGHT, WIDTH, 3), 2.0, dtype=np.float32)
    denoised[mask > 0] = 1e4
    raw = denoised.copy()
    sky_radiance = np.repeat(1e4 * mask[..., None], 3, axis=2).astype(np.float32)
    denoised[rows.start + 3, columns.start - 3] = np.nan
    denoised[rows.start + 9, columns.start - 2] = np.inf
    sky_layers.rebase_on_denoised(mask, sky_radiance, denoised, raw, REBASE_RADIUS_PX)
    rim = (slice(rows.start, rows.stop), columns.start - 1)
    assert np.isfinite(sky_radiance[rim]).all()
    background = (denoised[rim] - sky_radiance[rim]) / (1 - mask[rim])[:, None]
    assert background == pytest.approx(2.0, abs=1e-3)  # the wall beside, as the denoiser left it


def test_AC_12_3_a_fully_covered_pixel_takes_no_background():
    """C1: a pixel the sky covers fully (coverage 1, whatever the glass passes) keeps none of the film's remainder (the
    glass's undenoised reflection): the radiance minus the sky's share is 0 there."""
    mask = np.zeros((HEIGHT, WIDTH), dtype=np.float32)
    mask[PANE] = 1.0
    rng = np.random.default_rng(24)
    raw = (1e4 * mask[..., None] + 50 * rng.random((HEIGHT, WIDTH, 3))).astype(np.float32)
    denoised = np.repeat(1e4 * mask[..., None] + 25, 3, axis=2).astype(np.float32)
    sky_radiance = np.repeat(1e4 * mask[..., None], 3, axis=2).astype(np.float32)
    sky_layers.rebase_on_denoised(mask, sky_radiance, denoised, raw, REBASE_RADIUS_PX)
    assert (denoised - sky_radiance)[PANE] == pytest.approx(0.0, abs=1e-2)


def test_AC_12_3_a_non_finite_mark_leaves_the_split_as_it_is():
    """Fix-wave re-review N3: one NaN (or infinite) mark inside a pane is no sky at that pixel and changes nothing else:
    the box sums the transmission is taken from used to carry it to every pixel within reach (NaN x weight 0 is NaN),
    and the pane fell back to its raw marks as coverage and a transmission of 1 (960 fully covered pixels down to 72)."""
    rng = np.random.default_rng(25)
    seen, covered = marks_through((0.6, 0.6, 0.6), rng)
    clean, _ = sky_layers.coverage_and_transmission(seen, TUNABLES)
    rows, columns = PANE
    damaged = seen.copy()
    damaged[rows.start + 10, columns.start + 20] = np.nan
    damaged[rows.start + 5, columns.start + 5, 1] = np.inf
    coverage, transmission = sky_layers.coverage_and_transmission(damaged, TUNABLES)
    assert np.isfinite(coverage).all() and np.isfinite(transmission).all()
    assert (coverage == 1).sum() >= (clean == 1).sum() - 9  # at most the NaN pixel and the 8 round it (now an edge)
    inside = (slice(rows.start + 1, rows.stop - 1), slice(columns.start + 1, columns.stop - 1))
    assert np.median(transmission[inside]) == pytest.approx(0.6, abs=0.02)


# -- the sky behind glowing glass (BL-001) ----------------------------------------------------------------------------------

def test_BL_001_the_stop_glass_mark_is_the_second_mark_past_the_first_in_the_share():
    """max(m2 - m1, 0) where the stop-glass covers the pixel: open sky marks both markers alike (and has no share), behind
    the glass only the second marker is seen, a mirror shows the second marker after its bounce but has no stop-glass, the
    floor's faint leak has none either, and a pixel half glass, half open sky keeps the glass's half."""
    cases = {"open sky": (1.0, 1.0, 0.0, 0.0), "behind glass": (0.0, 0.6, 1.0, 0.6), "mirror": (0.0, 0.9, 0.0, 0.0),
             "floor": (0.0, 0.08, 0.0, 0.0), "half glass, half open sky": (0.5, 0.8, 0.5, 0.3)}
    first = np.array([[c[0]] * 3 for c in cases.values()], dtype=np.float32)[None]
    second = np.array([[c[1]] * 3 for c in cases.values()], dtype=np.float32)[None]
    share = np.array([[c[2] for c in cases.values()]], dtype=np.float32)
    mark = sky_layers.stop_glass_mark(first, second, share)
    assert mark.shape == first.shape and mark.dtype == np.float32
    for index, (name, (*_, expected)) in enumerate(cases.items()):
        assert mark[0, index] == pytest.approx([expected] * 3, abs=1e-6), name


def test_BL_001_a_window_and_the_lamp_glass_before_it_are_settled_apart():
    """A window of glass that passes 0.8 with a lamp's disc of kt 0.6 before it (its stop-glass mark 0.48; the first marker
    is blind there): settled apart and merged, the coverage is 1 inside both, the transmission 0.8 on the window and 0.48 on
    the disc, and the window's pixels next to the disc keep 0.8, where one 15 x 15 mean of the two marks would mix them."""
    rng = np.random.default_rng(22)
    height, width = 60, 100
    rows, columns = np.mgrid[:height, :width]
    pane = (rows >= 6) & (rows < 54) & (columns >= 6) & (columns < 94)  # a pane large enough to settle round the disc
    disc = (rows - 30) ** 2 + (columns - 50) ** 2 <= 7 ** 2
    noisy = lambda: np.clip(1 + 0.05 * rng.standard_normal((height, width)), 0, None)  # noqa: E731 - the glass's grain
    window = np.where(pane & ~disc, 0.8 * noisy(), 0).astype(np.float32)[..., None].repeat(3, axis=2)
    stop = np.where(disc, 0.48 * noisy(), 0).astype(np.float32)[..., None].repeat(3, axis=2)
    coverage, transmission, past = sky_layers.settle_marks(window, TUNABLES, stop)
    grow = lambda where: sky_layers._spread(where.astype(np.float32), np.maximum) > 0  # noqa: E731
    ring = grow(disc) & ~disc  # the window's pixels next to the disc
    inner = disc & ~grow(~disc)  # the disc less its rim
    window_inside = pane & ~grow(~pane) & ~grow(grow(disc))  # the window less its rims
    assert coverage[inner].min() == 1.0 and coverage[window_inside].min() == 1.0
    assert transmission[inner] == pytest.approx(0.48, abs=0.01)
    assert transmission[window_inside] == pytest.approx(0.8, abs=0.02)  # fewer settled marks at the corners
    assert transmission[ring] == pytest.approx(0.8, abs=0.01)
    assert past[disc].min() > 0 and past[~disc].max() == 0
    _, mixed = sky_layers.coverage_and_transmission(window + stop, TUNABLES)  # the two marks as one: the ring takes the disc's in
    assert mixed[ring].min() < 0.75


def test_BL_001_without_a_stop_glass_mark_the_layers_are_the_windows_alone():
    rng = np.random.default_rng(23)
    seen, _ = marks_through((0.6, 0.7, 0.8), rng)
    coverage, transmission, past = sky_layers.settle_marks(seen, TUNABLES)
    expected = sky_layers.coverage_and_transmission(seen, TUNABLES)
    assert past is None
    assert np.array_equal(coverage, expected[0]) and np.array_equal(transmission, expected[1])


class FakeFilm:
    """A film of synthetic layers, read as LuxCore's: (kind, index) -> (height, width[, 3]) top row first, handed back
    bottom-up as GetOutputFloat does."""

    def __init__(self, layers):
        self.layers = layers
        self.height, self.width = next(iter(layers.values())).shape[:2]

    def GetHeight(self):
        return self.height

    def GetWidth(self):
        return self.width

    def GetOutputFloat(self, kind, out, index=0):
        out[...] = self.layers[(kind, index)][::-1]


def glass_over_a_wall():
    """A lamp's glowing glass disc (kt 0.6, glow 0.3) seen against the sky, in a wall of radiance 0.4, every channel; the
    pixel filter leaves a ring of pixels half glass, half wall round it. Returns the film and the ring."""
    import pyluxcore

    from sunroom_render.scene_loader import GLOW_GROUP, SKY_MARKER2_GROUP, SKY_MARKER_GROUP, SKY_MARKER_RADIANCE

    rows, columns = np.mgrid[:HEIGHT, :WIDTH]
    distance = np.hypot(rows - 20, columns - 30)
    share = np.where(distance <= 8, 1.0, np.where(distance <= 9, 0.5, 0.0)).astype(np.float32)
    ring = (share == 0.5)
    kt, sky, glow, wall = 0.6, 2e4, 0.3, 0.4
    three = lambda layer: np.repeat(layer[..., None], 3, axis=2).astype(np.float32)  # noqa: E731
    kinds = pyluxcore.FilmOutputType
    film = FakeFilm({(kinds.RADIANCE_GROUP, SKY_MARKER_GROUP): three(np.zeros_like(share)),
                     (kinds.RADIANCE_GROUP, SKY_MARKER2_GROUP): three(share * kt * SKY_MARKER_RADIANCE),
                     (kinds.OBJECT_ID_MASK, 0): share,
                     (kinds.RADIANCE_GROUP, GLOW_GROUP): three(share * glow),
                     (kinds.EMISSION, 0): three(share * glow),
                     (kinds.RGB, 0): three(share * (kt * sky + glow) + (1 - share) * wall)})
    return film, ring, wall


def test_BL_001_a_rim_pixel_of_glass_over_a_wall_keeps_its_wall_on_a_preview():
    """A preview (or a final that is not denoised) of the glass over the wall: a ring pixel, half glass with the sky
    behind and half wall, tones no darker than the wall seen whole, within one code (the dither's: the synthetic layers
    have no grain, and the wall beside the ring is uniform). Its background is the wall beside it, not the 0 left by
    S = RGB - G over the whole pixel; the glass's pixels are painted bright, so the blend is at least the wall."""
    from sunroom_render import tone
    from sunroom_render.config import load_config
    from sunroom_render.linear_image import LinearImage

    film, ring, wall = glass_over_a_wall()
    view = sky_layers.SkyView(np.full((HEIGHT, WIDTH, 3), 0.9, dtype=np.float32), np.ones((HEIGHT, WIDTH), np.float32))
    layers = sky_layers.read_sky_layers(film, view, TUNABLES, behind_glass=True)
    assert layers.mask[ring] == pytest.approx(0.5, abs=0.01)
    import pyluxcore

    radiance = film.layers[(pyluxcore.FilmOutputType.RGB, 0)]  # what a preview's pixels are
    tunables = load_config().tunables
    rgb, _ = tone.display(LinearImage(radiance, None, None, "filmic", *layers[:4], sky_glow=layers.glow), 0.0, tunables)
    whole, _ = tone.display(LinearImage(np.full((HEIGHT, WIDTH, 3), wall, np.float32), None, None, "filmic"), 0.0,
                            tunables)
    print(f"ring codes {rgb[ring].min()}..{rgb[ring].max()}, the wall {whole[0, 0]}")
    assert rgb[ring].astype(int).min() >= int(whole[0, 0, 0]) - 1


# -- the sky for the lenses (BL-008, AC-16-1) -------------------------------------------------------------------------------

def sky_png(width=64, height=32):
    """A sky picture (PNG bytes): blue above the horizon, green below."""
    import io

    from PIL import Image

    pixels = np.empty((height, width, 3), dtype=np.uint8)
    pixels[:height // 2], pixels[height // 2:] = (90, 140, 220), (70, 100, 70)
    out = io.BytesIO()
    Image.fromarray(pixels).save(out, format="PNG")
    return out.getvalue()


def lens_render(lens, width, height, sun, forward=(0.0, -1.0, 0.0), **dof):
    """The package's `render` block, as sky_view reads it: a camera at 1.5 m looking along `forward`, 63 degrees across,
    with a thin lens for `normal`, and the sun (`sun`: its direction) on."""
    camera = {"lens": lens, "position": [0, 0, 1.5], "forward": list(forward), "up": [0, 0, 1], "horizontalFov_deg": 63.0}
    if dof:
        camera["dof"] = dof
    return {"camera": camera, "image": {"width": width, "height": height},
            "environment": {"sun": {"enabled": True, "direction": list(sun), "turbidity": 6}}}


def angles_deg(render, direction):
    """The angle in degrees between each pixel's ray and `direction`, of the camera rays sky_view uses."""
    from sunroom_render.sky_colour import camera_rays

    rays = camera_rays(render["camera"], render["image"]["width"], render["image"]["height"])
    return np.degrees(np.arccos(np.clip(rays @ (np.asarray(direction) / np.linalg.norm(direction)), -1, 1)))


def test_BL_008_a_window_cut_by_the_panorama_seam_is_measured_as_two():
    """A Spherical image's left and right edges are one seam, but the marks are settled as an image's: a pane that the seam
    cuts is two panes, the box sums and the distances stopping at the image's edges. A pane of T 0.6 in the first six
    columns and another of T 0.9 in the last six each keep their own transmission (nothing of one is averaged into the other),
    and each is covered fully where the pixels are settled."""
    rng = np.random.default_rng(30)
    rows = slice(8, 32)
    seen = np.zeros((HEIGHT, WIDTH, 3), dtype=np.float32)
    for columns, transmission in ((slice(0, 6), 0.6), (slice(WIDTH - 6, WIDTH), 0.9)):
        factor = np.clip(1 + 0.14 * rng.standard_normal((HEIGHT, 6)), 0, None).astype(np.float32)
        seen[:, columns] = transmission * factor[..., None]
    seen[:8] = 0
    seen[32:] = 0
    coverage, transmission = sky_layers.coverage_and_transmission(seen, TUNABLES)
    left, right = (rows, slice(0, 2)), (rows, slice(WIDTH - 2, WIDTH))  # beyond 4 px of the pane's inner edge
    assert transmission[left] == pytest.approx(0.6, abs=0.06)
    assert transmission[right] == pytest.approx(0.9, abs=0.09)
    assert transmission[left].mean() == pytest.approx(0.6, abs=0.02)
    assert transmission[right].mean() == pytest.approx(0.9, abs=0.02)
    assert coverage[(slice(12, 28), slice(0, 2))].min() == 1.0 and coverage[(slice(12, 28), slice(WIDTH - 2, WIDTH))].min() == 1.0
    assert coverage[:, 6:WIDTH - 6].max() == 0


@pytest.mark.parametrize("width, height", [(64, 32), (48, 48)])
def test_BL_008_the_sun_behind_a_panoramas_camera_is_left_out_at_both_edges(width, height):
    """Review focus 2. The sun straight behind a Spherical camera sits on the seam: its disc is left out of the sky at the
    image's first and last columns alike. The margin is the sun's angular radius plus `skyLayers.sunMargin_px` pixels of the panorama's
    own pixel, 360 degrees over the width (the pinhole's field of view over the width, 63 degrees here, would leave a margin
    of a fifth of it), and every pixel inside it is left out, every pixel outside it is not."""
    forward = (0.0, -1.0, 0.0)
    behind = (0.0, 1.0, 0.0)
    render = lens_render("spherical", width, height, behind, forward)
    view = sky_layers.sky_view(sky_png(), render, TUNABLES)
    assert view.rim_px == 0
    margin = sky_layers.SUN_HALF_ANGLE_DEG + SUN_MARGIN_PX * 360 / width
    angle = angles_deg(render, behind)
    assert (view.beside_sun[angle <= margin - 1e-6] == 0).all()
    assert (view.beside_sun[angle >= margin + 1e-6] == 1).all()
    middle = height // 2
    for row in (middle - 1, middle):  # the rows at the horizon, 2.8 or 3.75 degrees off it
        assert view.beside_sun[row, 0] == 0 and view.beside_sun[row, width - 1] == 0
        assert view.beside_sun[row, width // 2] == 1  # straight ahead
    assert (view.beside_sun == 0).sum() > 8


def test_AC_16_1_the_rim_settings_grow_by_the_blur_at_infinity():
    """A normal lens blurring what lies at infinity by 3 pixels (a lens radius 0.08 m, focus 2.5 m, pixels of 63 degrees
    over 96: 2.8 of them, rounded up): the sky view carries rim_px 3, the sun's margin grows from `skyLayers.sunMargin_px` to 3 more
    pixels, and the settle reach from 4 to 7 pixels. A Default lens's view has rim_px 0, its sun margin the pinhole's as it
    was, and its layers are what they were."""
    from sunroom_render import lenses

    width, height = 96, 72
    sun = (0.2, -1.0, 0.3)
    thin = lens_render("normal", width, height, sun, focusDistance_m=2.5, lensRadius_m=0.08)
    assert lenses.blur_at_infinity_px(thin["camera"], thin["image"]) == 3
    view = sky_layers.sky_view(sky_png(), thin, TUNABLES)
    assert view.rim_px == 3
    pixel = 63.0 / width
    margin = sky_layers.SUN_HALF_ANGLE_DEG + (SUN_MARGIN_PX + 3) * pixel
    angle = angles_deg(thin, sun)
    assert (angle <= margin - 1e-6).sum() > 20 and (view.beside_sun == 0).sum() == (angle <= margin).sum()
    assert (view.beside_sun[angle <= margin - 1e-6] == 0).all() and (view.beside_sun[angle >= margin + 1e-6] == 1).all()

    pinhole = lens_render("pinhole", width, height, sun)
    plain = sky_layers.sky_view(sky_png(), pinhole, TUNABLES)
    assert plain.rim_px == 0
    old = np.ones((height, width), dtype=np.float32)  # the margin as 0.7.0 worked it out: a pixel's angle at the centre
    old[angles_deg(pinhole, sun) <= sky_layers.SUN_HALF_ANGLE_DEG + SUN_MARGIN_PX * pixel] = 0
    assert np.array_equal(plain.beside_sun, old)

    rng = np.random.default_rng(31)
    seen, _ = marks_through((0.6, 0.6, 0.6), rng)
    explicit = sky_layers.coverage_and_transmission(seen, TUNABLES, rim_px=0)
    default = sky_layers.coverage_and_transmission(seen, TUNABLES)
    assert np.array_equal(explicit[1], default[1])
    assert np.array_equal(explicit[0], default[0])


def soft_band():
    """The pixels of PANE 4 to 6 pixels in from its edge, as a boolean (HEIGHT, WIDTH) mask."""
    rows, columns = PANE
    pixel_rows, pixel_columns = np.mgrid[:HEIGHT, :WIDTH]
    distance = np.minimum.reduce([pixel_rows - rows.start, rows.stop - 1 - pixel_rows,
                                  pixel_columns - columns.start, columns.stop - 1 - pixel_columns])
    return (distance >= 4) & (distance <= 6)


def test_AC_16_1_the_settled_pixels_keep_4_plus_the_rim_from_the_unmarked():
    """A pane whose first pixels in are softer than the glass (a blurred edge: the marks at 4 to 6 pixels in are half the
    glass's, which a pinhole's edge does not have) settles its transmission on the pixels 4 + rim_px or more from the
    unmarked ones. At rim_px 0 the soft band is in the mean (0.5 at the pane's middle, where the glass passes 0.6); at 3 the
    mean is the glass's, 0.6. settle_marks passes the reach on to the window's mark and the stop-glass's."""
    rows, columns = PANE
    seen = np.zeros((HEIGHT, WIDTH, 3), dtype=np.float32)
    seen[PANE] = 0.6
    seen[soft_band()] = 0.3
    middle = (20, 30)
    _, plain = sky_layers.coverage_and_transmission(seen, TUNABLES)
    _, wider = sky_layers.coverage_and_transmission(seen, TUNABLES, rim_px=3)
    assert plain[middle] == pytest.approx(0.5, abs=0.01)
    assert wider[middle] == pytest.approx(0.6, abs=1e-3)
    coverage, transmission, past = sky_layers.settle_marks(seen, TUNABLES, seen, 3)
    assert transmission[middle] == pytest.approx(0.6, abs=1e-3) and past[middle] == 1.0
    assert coverage[middle] == 1.0


def test_AC_16_1_the_film_is_read_with_the_views_rim():
    """read_sky_layers settles the marks with the view's rim_px (the sky view of the job's own lens)."""
    import pyluxcore

    from sunroom_render.scene_loader import SKY_MARKER_GROUP, SKY_MARKER_RADIANCE

    seen = np.zeros((HEIGHT, WIDTH, 3), dtype=np.float32)
    seen[PANE] = 0.6
    seen[soft_band()] = 0.3
    kinds = pyluxcore.FilmOutputType
    film = FakeFilm({(kinds.RADIANCE_GROUP, SKY_MARKER_GROUP): seen * np.float32(SKY_MARKER_RADIANCE),
                     (kinds.EMISSION, 0): seen * np.float32(1e4)})
    colour, sun = np.full((HEIGHT, WIDTH, 3), 0.5, dtype=np.float32), np.ones((HEIGHT, WIDTH), dtype=np.float32)
    for rim in (0, 3):
        layers = sky_layers.read_sky_layers(film, sky_layers.SkyView(colour, sun, rim), TUNABLES)
        assert layers.transmission[20, 30] == pytest.approx(coverage_transmission_clearest(seen, rim), abs=1e-6), rim
    assert coverage_transmission_clearest(seen, 0) < 0.55 and coverage_transmission_clearest(seen, 3) > 0.59


def coverage_transmission_clearest(seen, rim_px):
    return sky_layers.coverage_and_transmission(seen, TUNABLES, rim_px)[1][20, 30].max()


def test_AC_16_1_the_rebase_reaches_as_far_as_the_rim_does():
    """rebase_on_denoised takes a rim pixel's background from the sky-free pixels within `radius` (`skyLayers.rebaseRadius_px`, 3,
    unless the job's lens blurs wider). A coverage ramp over six columns, the wall at 0.4 beyond it: the first ramp pixel
    (coverage 0.9) has its nearest wall pixel 6 columns away, out of reach at 3 (it takes the raw remainder of the pixels
    that are less than half covered) and within reach at 6 (the denoised wall beside it, x (1 - coverage))."""
    mask = np.zeros((1, 24), dtype=np.float32)
    mask[0, :8] = 1.0
    mask[0, 8:14] = (0.9, 0.7, 0.5, 0.3, 0.2, 0.1)
    wall = 0.4
    sky = 1e4
    denoised = (mask[..., None] * sky + (1 - mask[..., None]) * wall).repeat(3, axis=2).astype(np.float32)
    raw = denoised.copy()
    raw[0, 8:14] += 7.0  # the raw film's grain on the rim: it is what a far rim takes as its background
    narrow, wide = (np.repeat(mask[..., None] * sky, 3, axis=2).astype(np.float32) for _ in range(2))
    sky_layers.rebase_on_denoised(mask, narrow, denoised, raw, radius=REBASE_RADIUS_PX)
    sky_layers.rebase_on_denoised(mask, wide, denoised, raw, radius=9)
    first = (0, 8)
    assert denoised[first] - wide[first] == pytest.approx((1 - 0.9) * wall, abs=1e-3)
    assert not np.allclose(denoised[first] - narrow[first], (1 - 0.9) * wall, atol=1e-3)


def test_AC_16_1_the_settle_step_gives_what_it_gave_when_it_kept_every_dilation_level():
    """coverage_and_transmission used to keep every level of the dilation of the unmarked pixels (a list as long as the reach,
    4 + rim_px: 0.52 s and 276 MiB at rim 0 on a 2048 x 1536 pane, 0.74 s and 398 MiB at rim 15) and read two of them; it keeps
    those two only. Its output at rim_px 0 and 5 for a window with 12 x 8 px panes (settled at rim 0, between bars at rim 5) and
    one without panes is what the old code gave, stored in data/settle_golden.npz with the inputs (generated from the code at
    7a6c180)."""
    from pathlib import Path

    golden = np.load(Path(__file__).parent / "data" / "settle_golden.npz")
    for name in ("paned", "plain"):
        for rim in (0, 5):
            coverage, transmission = sky_layers.coverage_and_transmission(golden[f"{name}_seen"], TUNABLES, rim)
            assert np.array_equal(coverage, golden[f"{name}_rim{rim}_coverage"]), (name, rim)
            assert np.array_equal(transmission, golden[f"{name}_rim{rim}_transmission"]), (name, rim)
    assert not np.array_equal(golden["paned_rim0_coverage"], golden["paned_rim5_coverage"])  # the two cases differ


def _synthetic_window():
    """A 20 x 20 frame holding a window: inner mark 0.8 (glass passing 0.8, bluish), a half-covered edge column at 0.4
    and a row of the pixel filter's tail at 0.02 below it."""
    seen = np.zeros((20, 20, 3), dtype=np.float32)
    seen[4:14, 4:14] = (0.8, 0.8, 0.7)
    seen[4:14, 14] = (0.4, 0.4, 0.35)
    seen[14, 4:14] = (0.02, 0.02, 0.0175)
    return seen


def test_BL_135_settle_off_gives_the_mark_as_coverage():
    seen = _synthetic_window()
    off = {**TUNABLES, "skyLayers": {**TUNABLES["skyLayers"], "settleRadius_px": 0}}
    coverage, transmission = sky_layers.coverage_and_transmission(seen, off)
    largest = seen.max(axis=2)
    assert np.array_equal(coverage, np.clip(largest, 0, 1))
    some = largest > 0
    assert np.allclose(transmission[some], seen[some] / largest[some][:, None])
    assert np.all(transmission[~some] == 1)
    # today's settle differs: the faint tail is not painted as full sky
    today, _ = sky_layers.coverage_and_transmission(seen, TUNABLES)
    assert today[14, 8] < 0.1 and today[8, 8] == 1
