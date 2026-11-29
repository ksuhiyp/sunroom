# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The sky layers' arithmetic (AC-12-3, sky_layers.py) on synthetic marks: the coverage of each pixel kept apart from the
transmission of the glass it is seen through (final review C1, ruling R20), and the background a denoised image gives
the pixels the sky covers in part. Real renders of the same are in test_engine.py and test_scene_loader.py."""
import numpy as np
import pytest

from sunroom_render import sky_layers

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
    coverage, transmission = sky_layers.coverage_and_transmission(seen)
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
    coverage, transmission = sky_layers.coverage_and_transmission(seen)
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
    coverage, transmission = sky_layers.coverage_and_transmission(seen)
    assert np.array_equal(coverage, covered)
    assert transmission[covered > 0] == pytest.approx(1.0)


def test_AC_12_3_small_panes_between_mullions_are_fully_covered_inside():
    """Panes under 9 px (6 x 6 between bars two pixels wide; Task 3 M5, M16): no pixel of them is 4 px from a bar, so
    none can be settled the way a large window is; the pixels with no bar beside them still take coverage 1, and the
    transmission is still the glass's."""
    rng = np.random.default_rng(23)
    seen, covered = marks_through((0.6, 0.6, 0.6), rng, panes=(6, 6))
    coverage, transmission = sky_layers.coverage_and_transmission(seen)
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
    coverage, transmission = sky_layers.coverage_and_transmission(seen)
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
    sky_layers.rebase_on_denoised(mask, sky_radiance, denoised, raw)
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
    sky_layers.rebase_on_denoised(mask, sky_radiance, denoised, raw)
    assert (denoised - sky_radiance)[PANE] == pytest.approx(0.0, abs=1e-2)


def test_AC_12_3_a_non_finite_mark_leaves_the_split_as_it_is():
    """Fix-wave re-review N3: one NaN (or infinite) mark inside a pane is no sky at that pixel and changes nothing else:
    the box sums the transmission is taken from used to carry it to every pixel within reach (NaN x weight 0 is NaN),
    and the pane fell back to its raw marks as coverage and a transmission of 1 (960 fully covered pixels down to 72)."""
    rng = np.random.default_rng(25)
    seen, covered = marks_through((0.6, 0.6, 0.6), rng)
    clean, _ = sky_layers.coverage_and_transmission(seen)
    rows, columns = PANE
    damaged = seen.copy()
    damaged[rows.start + 10, columns.start + 20] = np.nan
    damaged[rows.start + 5, columns.start + 5, 1] = np.inf
    coverage, transmission = sky_layers.coverage_and_transmission(damaged)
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
    coverage, transmission, past = sky_layers.settle_marks(window, stop)
    grow = lambda where: sky_layers._spread(where.astype(np.float32), np.maximum) > 0  # noqa: E731
    ring = grow(disc) & ~disc  # the window's pixels next to the disc
    inner = disc & ~grow(~disc)  # the disc less its rim
    window_inside = pane & ~grow(~pane) & ~grow(grow(disc))  # the window less its rims
    assert coverage[inner].min() == 1.0 and coverage[window_inside].min() == 1.0
    assert transmission[inner] == pytest.approx(0.48, abs=0.01)
    assert transmission[window_inside] == pytest.approx(0.8, abs=0.02)  # fewer settled marks at the corners
    assert transmission[ring] == pytest.approx(0.8, abs=0.01)
    assert past[disc].min() > 0 and past[~disc].max() == 0
    _, mixed = sky_layers.coverage_and_transmission(window + stop)  # the two marks as one: the ring takes the disc's in
    assert mixed[ring].min() < 0.75


def test_BL_001_without_a_stop_glass_mark_the_layers_are_the_windows_alone():
    rng = np.random.default_rng(23)
    seen, _ = marks_through((0.6, 0.7, 0.8), rng)
    coverage, transmission, past = sky_layers.settle_marks(seen)
    expected = sky_layers.coverage_and_transmission(seen)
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
    layers = sky_layers.read_sky_layers(film, view, behind_glass=True)
    assert layers.mask[ring] == pytest.approx(0.5, abs=0.01)
    import pyluxcore

    radiance = film.layers[(pyluxcore.FilmOutputType.RGB, 0)]  # what a preview's pixels are
    tunables = load_config().tunables
    rgb, _ = tone.display(LinearImage(radiance, None, None, "filmic", *layers[:4], sky_glow=layers.glow), 0.0, tunables)
    whole, _ = tone.display(LinearImage(np.full((HEIGHT, WIDTH, 3), wall, np.float32), None, None, "filmic"), 0.0,
                            tunables)
    print(f"ring codes {rgb[ring].min()}..{rgb[ring].max()}, the wall {whole[0, 0]}")
    assert rgb[ring].astype(int).min() >= int(whole[0, 0, 0]) - 1
