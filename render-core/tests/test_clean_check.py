# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""tools/clean_check.py's numbers (UC-20): the speckle count, the same as the plugin's ImageMetrics, and gridPeak, on
drawn images; and its settings."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import clean_check  # noqa: E402

GREY, WHITE = 128, 255


def grey(height=30, width=40):
    return np.full((height, width, 3), GREY, dtype=np.uint8)


def test_UC_20_three_white_pixels_on_grey_are_three_speckles():
    """ImageMetricsTest's first case, which the NumPy count must give too."""
    image = grey()
    for y, x in ((5, 5), (12, 20), (24, 33)):
        image[y, x] = WHITE
    assert clean_check.speckles(image) == 3


def test_UC_20_a_white_two_by_two_block_is_no_speckle():
    """ImageMetricsTest's second case."""
    image = grey()
    image[10:12, 10:12] = WHITE
    assert clean_check.speckles(image) == 0


def test_UC_20_grid_peak_sees_a_lattice_and_not_a_gradient_or_noise():
    """A 4 x 4 lattice of darker pixels (the GPU's unsampled pixels before Task 5's fix) on a lit wall stands far above
    the bar; a light gradient across the region with mild noise does not."""
    rng = np.random.default_rng(1)
    rows, columns = np.mgrid[0:64, 0:64]
    wall = 110 + 0.4 * columns + 0.2 * rows + rng.normal(0, 2, (64, 64))
    lattice = wall.copy()
    lattice[::4, 3::4] -= 40
    region = (0, 0, 64, 64)

    def peak(luma):
        return clean_check.grid_peak(np.repeat(np.clip(luma, 0, 255).astype(np.uint8)[..., None], 3, axis=-1), region)

    assert peak(wall) < 0.003
    assert peak(lattice) > 0.01


def test_brightest_mean_is_the_mean_of_the_brightest_share():
    radiance = np.zeros((10, 10, 3), dtype=np.float32)
    radiance[0, 0] = 100.0  # one pixel of 100: the brightest 1 % of 100 pixels
    assert clean_check.brightest_mean(radiance) == pytest.approx(100.0)
    radiance[0, 1] = np.nan
    assert clean_check.brightest_mean(radiance) == pytest.approx(100.0)


def test_sampler_specs_and_clamps_are_read_as_given():
    assert clean_check.parse_spec("default") == {}
    spec = "sampler.type=RANDOM,batch.haltspp=64,film.imagepipelines.1.0.prefilter.enable=true"
    assert clean_check.parse_spec(spec) == {"sampler.type": "RANDOM", "batch.haltspp": 64,
                                            "film.imagepipelines.1.0.prefilter.enable": True}
    assert clean_check.parse_clamp("100x") == "100x" and clean_check.parse_clamp("2415.8") == "2415.8"
    with pytest.raises(Exception):
        clean_check.parse_spec("sampler.type")
    with pytest.raises(Exception):
        clean_check.parse_clamp("lots")
