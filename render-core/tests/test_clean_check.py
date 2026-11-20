# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""tools/clean_check.py's numbers (UC-20): the speckle count and the grain, the same as the plugin's ImageMetrics, and
gridPeak, on drawn images; measuring a render folder, dark or incomplete; and its settings."""
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from sunroom_render.linear_image import LinearImage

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


@pytest.mark.parametrize("above, count", [(96, 0), (97, 1)])
def test_UC_20_the_speckle_step_is_more_than_96_above_the_brightest_neighbour(above, count):
    """The 96 of the metric's definition, pinned as ImageMetricsTest pins it: a grey pixel exactly 96 of 255 above
    the brightest of its 8 neighbours is no speckle, 97 above is one (the luma of a grey is exact: its value times
    10000)."""
    image = np.full((30, 40, 3), 100, dtype=np.uint8)
    image[12, 21] = 110  # the brightest of the pixel's neighbours; the other seven are 100
    image[12, 20] = 110 + above
    assert clean_check.speckles(image) == count


def test_UC_20_a_white_pixel_on_the_border_is_no_speckle():
    """The border rows and columns have no full neighbourhood and are never counted, as in ImageMetricsTest."""
    image = grey()
    for y, x in ((0, 5), (29, 17), (13, 0), (8, 39), (0, 0)):
        image[y, x] = WHITE
    assert clean_check.speckles(image) == 0


def test_UC_20_grain_of_a_flat_grey_is_zero():
    """ImageMetricsTest's flat grey: nothing varies, so every tile is flat and its residual is 0."""
    assert clean_check.grain(grey(96, 128)) == 0.0


@pytest.mark.parametrize("sigma, low, high", [(4, 3.0, 4.5), (2, 1.5, 2.3)])
def test_UC_20_grain_of_gaussian_noise_follows_sigma(sigma, low, high):
    """Grey 128 plus seeded Gaussian noise of deviation sigma, the same in all three channels: the residual of a
    pixel from its 3 x 3 mean has deviation sigma x sqrt(8/9), so the grain is a little under sigma (rounding to
    8 bits adds a little back)."""
    noise = np.rint(128 + np.random.default_rng(20).normal(0, sigma, (96, 128))).astype(np.uint8)
    assert low <= clean_check.grain(np.repeat(noise[..., None], 3, axis=-1)) <= high


def test_UC_20_edges_are_not_grain():
    """A black and white checker of 16 px squares (period 32 px) offset by 8 px in both directions: every 16 x 16 tile
    straddles an edge in x and in y, so its 4 x 4 block means differ by 255 and no tile is flat. The grain is 0, not
    the edges' large residual."""
    squares = (np.arange(96)[:, None] + 8) // 16 + (np.arange(128)[None, :] + 8) // 16
    checker = np.where(squares % 2 == 0, 0, 255).astype(np.uint8)
    assert clean_check.grain(np.repeat(checker[..., None], 3, axis=-1)) == 0.0


def test_UC_20_partial_tiles_at_the_right_and_bottom_edges_are_dropped():
    """A 40 x 40 grey whose only noise lies in the last 6 columns and rows, more than a pixel beyond the two full
    tiles each way (0..32): those partial tiles are dropped, so the grain is 0."""
    noise = np.random.default_rng(3).integers(100, 156, (40, 40)).astype(np.uint8)
    image = np.full((40, 40), GREY, dtype=np.uint8)
    image[34:, :] = noise[34:, :]
    image[:, 34:] = noise[:, 34:]
    assert clean_check.grain(np.repeat(image[..., None], 3, axis=-1)) == 0.0


def test_UC_20_an_image_smaller_than_a_tile_has_no_grain():
    assert clean_check.grain(grey(15, 40)) == 0.0
    assert clean_check.grain(grey(40, 15)) == 0.0


#: ImageMetricsTest.PINNED_CHECKER_GRAIN: the one value both languages give for the 64 x 48 image of grey 128 with a
#: 1-px checker of +-4 levels, worked out once by a plain-loop reference of the definition (no NumPy).
PINNED_CHECKER_GRAIN = 3.6708664395026194


def test_UC_20_java_and_numpy_agree():
    """The same image, built the same way in ImageMetricsTest (grey 128, 132 where x + y is even, 124 where odd): both
    tests pin the same value, so the two implementations of the one definition cannot drift apart. (Away from the
    border the residual of every pixel is 32/9; the tiles on the border see replicated edge pixels, which is why the
    90th percentile is higher.)"""
    levels = np.where((np.arange(48)[:, None] + np.arange(64)[None, :]) % 2 == 0, 132, 124).astype(np.uint8)
    assert clean_check.grain(np.repeat(levels[..., None], 3, axis=-1)) == pytest.approx(PINNED_CHECKER_GRAIN, abs=1e-9)


def write_render(folder: Path, rgb8, radiance=None) -> Path:
    """`final.png` (and, with `radiance`, `final.npz`) of a render in `folder`, as clean_check moves them there."""
    folder.mkdir(parents=True, exist_ok=True)
    Image.fromarray(np.asarray(rgb8, dtype=np.uint8)).save(folder / "final.png")
    if radiance is not None:
        LinearImage(np.asarray(radiance, dtype=np.float32), None, None, "auto").save(folder / "final.npz")
    return folder


def test_UC_20_a_dark_render_has_no_grid_region_and_is_still_measured(tmp_path):
    """A night render can have no flat mid-grey region (flattest_region raises): gridPeak is null with a note, and
    the speckles and the brightest 1 % are measured all the same, so a run of night packages goes on."""
    image = np.full((96, 128, 3), 12, dtype=np.uint8)
    image[40, 60] = WHITE
    radiance = np.full((96, 128, 3), 0.01, dtype=np.float32)
    with pytest.raises(ValueError):
        clean_check.flattest_region(image)
    result = clean_check.measure(write_render(tmp_path / "night", image, radiance), None)
    assert result["speckles"] == 1
    assert result["gridPeak"] is None and result["gridRegion"] is None
    assert result["brightest1pct"] == pytest.approx(0.01)
    assert any(note.startswith("gridPeak: ValueError") for note in result["measureNotes"])
    given = clean_check.measure(tmp_path / "night", (0, 0, 64, 64))  # --region: measured on the dark region anyway
    assert given["gridPeak"] is not None and given["gridRegion"] == [0, 0, 64, 64] and "measureNotes" not in given


def test_UC_20_a_render_with_missing_images_is_a_note_not_a_crash(tmp_path):
    """measure() never raises: a missing final.npz loses brightest1pct, a missing final.png the image's numbers."""
    no_npz = clean_check.measure(write_render(tmp_path / "no-npz", grey(96, 128)), None)
    assert no_npz["speckles"] == 0 and no_npz["gridPeak"] is not None and "brightest1pct" not in no_npz
    assert [note.split(":")[0] for note in no_npz["measureNotes"]] == ["brightest1pct"]
    (tmp_path / "empty").mkdir()
    nothing = clean_check.measure(tmp_path / "empty", None)
    assert set(nothing) == {"measureNotes"} and len(nothing["measureNotes"]) == 2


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
    assert clean_check.parse_tag("night") == "night"
    for bad in ("", "a/b", "..", "nuit ω", "two words"):
        with pytest.raises(Exception):
            clean_check.parse_tag(bad)
