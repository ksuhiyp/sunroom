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


#: Where the dots of `with_dots` go in each 16 x 16 tile: (row, column) inside the tile's 14 x 14 interior, one per
#: 4 x 4 block of the tile, none beside another.
DOT_PLACES = ((2, 2), (6, 10), (10, 6), (13, 13))


def with_dots(image, per_tile, step=60, tile=16):
    """A copy of the grey `image` (height, width, 3) with `per_tile` (at most 4) bright dots, each `step` levels above
    the grey, in every full tile. A dot is `step` x 8/9 above the mean of its 3 x 3 box."""
    dotted = image.copy()
    for y in range(0, image.shape[0] - tile + 1, tile):
        for x in range(0, image.shape[1] - tile + 1, tile):
            for row, column in DOT_PLACES[:per_tile]:
                dotted[y + row, x + column] += step
    return dotted


def test_UC_20_grain_of_a_flat_grey_is_zero():
    """ImageMetricsTest's flat grey: every tile is flat and has no dot."""
    assert clean_check.grain(grey(96, 128)) == 0.0


@pytest.mark.parametrize("per_tile", [1, 2, 4])
def test_UC_20_grain_is_the_share_of_flat_pixels_that_are_bright_dots(per_tile):
    """Isolated dots 60 levels above a grey (53.3 above their box mean, over the 32 of the definition) at a known
    density: `per_tile` in each of the 48 tiles, each tile still flat, and each tile's 14 x 14 interior (196 pixels)
    the pixels counted, so the grain is per_tile / 196."""
    assert clean_check.grain(with_dots(grey(96, 128), per_tile)) == pytest.approx(per_tile / 196, abs=1e-12)


def test_UC_20_a_dot_counts_from_32_levels_above_the_mean_of_its_3x3_box():
    """The dot level of the definition, pinned as exact integers: a dot D above a flat grey is 8 D / 9 above its box
    mean, so 35 gives 31.1 (no dot) and 36 gives exactly 32 (a dot: at least 32, in both languages). One dot in a
    32 x 32 image of four flat tiles."""
    for step, dots in ((35, 0), (36, 1)):
        image = grey(32, 32)
        image[5, 5] += step
        assert clean_check.grain(image) == pytest.approx(dots / (4 * 196), abs=1e-12)


def test_UC_20_noise_is_not_grain_but_dots_in_noise_are():
    """Grey 128 plus seeded Gaussian noise of deviation 4 (the same in the three channels): its tiles are flat (the
    block means vary by about 1) and its residual deviation is 3.8, nowhere near 32, so the grain is 0. One dot of 60
    in every tile of the same noise still stands out: 1 / 196."""
    noise = np.rint(128 + np.random.default_rng(20).normal(0, 4, (96, 128))).astype(np.uint8)
    image = np.repeat(noise[..., None], 3, axis=-1)
    assert clean_check.grain(image) == 0.0
    assert clean_check.grain(with_dots(image, 1)) == pytest.approx(1 / 196, abs=1e-12)


def test_UC_20_edges_are_not_grain():
    """A black and white checker of 16 px squares (period 32 px) offset by 8 px in both directions: every 16 x 16 tile
    straddles an edge in x and in y, so its 4 x 4 block means differ by 255 and no tile is flat. The grain is 0, not
    the edges' large residual."""
    squares = (np.arange(96)[:, None] + 8) // 16 + (np.arange(128)[None, :] + 8) // 16
    checker = np.where(squares % 2 == 0, 0, 255).astype(np.uint8)
    assert clean_check.grain(np.repeat(checker[..., None], 3, axis=-1)) == 0.0


def test_UC_20_an_edge_beside_a_flat_tile_is_not_grain_either():
    """A checker of 32 px squares on the tile grid: every tile is flat and beside an edge, and the pixels next to an
    edge are 85 levels off their box mean. They lie on the tile's outer ring, which is not counted (the box of every
    counted pixel stays inside the tile), so the grain is 0."""
    squares = np.arange(96)[:, None] // 32 + np.arange(128)[None, :] // 32
    checker = np.where(squares % 2 == 0, 0, 255).astype(np.uint8)
    assert clean_check.grain(np.repeat(checker[..., None], 3, axis=-1)) == 0.0


def test_UC_20_partial_tiles_at_the_right_and_bottom_edges_are_dropped():
    """A 40 x 40 grey with dots only in the last 8 columns and rows: those partial tiles are dropped, so the grain is
    0, while the same dot inside a full tile counts."""
    image = grey(40, 40)
    image[5, 37] += 60
    image[37, 5] += 60
    assert clean_check.grain(image) == 0.0
    image[5, 5] += 60
    assert clean_check.grain(image) == pytest.approx(1 / (4 * 196), abs=1e-12)


def test_UC_20_an_image_smaller_than_a_tile_has_no_grain():
    assert clean_check.grain(grey(15, 40)) == 0.0
    assert clean_check.grain(grey(40, 15)) == 0.0


def pinned_image() -> np.ndarray:
    """ImageMetricsTest.pinnedImage, the same 64 x 48 image built the same way: grey 132 where x + y is even and 124
    where it is odd (a 1-px checker of +-4 levels); the last tile column (x from 48) in 8 px vertical stripes of black
    and white, which is not flat; and one coloured dot (255, 200, 100) wherever (31 x + 17 y) mod 83 is 0."""
    y, x = np.mgrid[0:48, 0:64]
    image = np.repeat(np.where((x + y) % 2 == 0, 132, 124).astype(np.uint8)[..., None], 3, axis=-1)
    image[(31 * x + 17 * y) % 83 == 0] = (255, 200, 100)
    image[x >= 48] = np.where((x[x >= 48] // 8 % 2 == 0)[:, None], 0, 255)
    return image


#: ImageMetricsTest.PINNED_GRAIN: the one value both languages give for `pinned_image()`: 18 dots in the interiors of
#: its 8 flat tiles (the 4 stripe tiles are not flat, and one more has too many dots), 18 / (8 x 196). Worked out once
#: by a plain-loop reference of the definition in floats (no NumPy, not the integer arithmetic used here).
PINNED_GRAIN = 0.011479591836734694


def test_UC_20_java_and_numpy_agree():
    """Both languages pin the same value for the same image, so the two implementations of the one definition cannot
    drift apart. The definition is exact integer arithmetic (the luma times 10000), so the pin is exact."""
    assert clean_check.grain(pinned_image()) == pytest.approx(PINNED_GRAIN, abs=1e-12)


def write_render(folder: Path, rgb8, radiance=None) -> Path:
    """`final.png` (and, with `radiance`, `final.npz`) of a render in `folder`, as clean_check moves them there."""
    folder.mkdir(parents=True, exist_ok=True)
    Image.fromarray(np.asarray(rgb8, dtype=np.uint8)).save(folder / "final.png")
    if radiance is not None:
        LinearImage(np.asarray(radiance, dtype=np.float32), None, None, "auto").save(folder / "final.npz")
    return folder


def test_UC_20_measure_reports_the_grain_beside_the_speckles(tmp_path):
    """measure() puts the grain of final.png in the per-render JSON next to the speckles: one dot of 60 in every tile of
    a grey image is a grain of 1 / 196 (6 decimals) and no speckle (60 is under the 96 step)."""
    result = clean_check.measure(write_render(tmp_path / "dots", with_dots(grey(96, 128), 1)), None)
    assert result["speckles"] == 0
    assert result["grain"] == pytest.approx(1 / 196, abs=1e-6)
    assert list(result)[:2] == ["speckles", "grain"]


def test_UC_20_a_dark_render_has_no_grid_region_and_is_still_measured(tmp_path):
    """A night render can have no flat mid-grey region (flattest_region raises): gridPeak is null with a note, and
    the speckles and the brightest 1 % are measured all the same, so a run of night packages goes on."""
    image = np.full((96, 128, 3), 12, dtype=np.uint8)
    image[40, 60] = WHITE
    radiance = np.full((96, 128, 3), 0.01, dtype=np.float32)
    with pytest.raises(ValueError):
        clean_check.flattest_region(image)
    result = clean_check.measure(write_render(tmp_path / "night", image, radiance), None)
    assert result["speckles"] == 1 and result["grain"] == 0.0  # the dot's own tile is not flat, the others have none
    assert result["gridPeak"] is None and result["gridRegion"] is None
    assert result["brightest1pct"] == pytest.approx(0.01)
    assert any(note.startswith("gridPeak: ValueError") for note in result["measureNotes"])
    given = clean_check.measure(tmp_path / "night", (0, 0, 64, 64))  # --region: measured on the dark region anyway
    assert given["gridPeak"] is not None and given["gridRegion"] == [0, 0, 64, 64] and "measureNotes" not in given


def test_UC_20_a_render_with_missing_images_is_a_note_not_a_crash(tmp_path):
    """measure() never raises: a missing final.npz loses brightest1pct, a missing final.png the image's numbers."""
    no_npz = clean_check.measure(write_render(tmp_path / "no-npz", grey(96, 128)), None)
    assert no_npz["speckles"] == 0 and no_npz["grain"] == 0.0 and no_npz["gridPeak"] is not None
    assert "brightest1pct" not in no_npz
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
