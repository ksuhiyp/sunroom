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
