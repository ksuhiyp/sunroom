# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""tools/clean_check.py's numbers (UC-20): the speckle count and the grain, the same as the plugin's ImageMetrics, and
gridPeak, on drawn images; measuring a render folder, dark or incomplete; and its settings."""
import math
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


# ---- light loss: what a clamp takes out of a day image (UC-20, look fixes design §6.2) ----

def lit(height=8, width=10, value=2.0, sky_columns=0, sky=50000.0):
    """A linear image of `value` everywhere, its left `sky_columns` columns the sky (radiance `sky`, sky_mask 1)."""
    radiance = np.full((height, width, 3), value, dtype=np.float32)
    mask = np.zeros((height, width), dtype=np.float32)
    radiance[:, :sky_columns] = sky
    mask[:, :sky_columns] = 1.0
    colour = np.zeros((height, width, 3), dtype=np.float32)
    return LinearImage(radiance, None, None, "auto", mask, colour, radiance * mask[..., None])


def test_UC_20_the_light_loss_of_identical_images_is_zero():
    image = lit(sky_columns=5)
    assert clean_check.light_loss(image, lit(sky_columns=5), clean_check.sky_exclude(image)) == 0.0
    assert clean_check.light_loss(image, image, None) == 0.0


def test_UC_20_the_light_loss_of_an_image_whose_room_is_2_percent_darker_is_0_02():
    """Half the image is sky, left out; the other half is 2 % darker clamped than unclamped: 2 % of the light lost."""
    unclamped = lit(sky_columns=5)
    clamped = lit(value=2.0 * 0.98, sky_columns=5)
    loss = clean_check.light_loss(clamped, unclamped, clean_check.sky_exclude(unclamped))
    assert loss == pytest.approx(0.02, abs=1e-6)


def test_UC_20_excluded_pixels_do_not_count_in_the_light_loss():
    """The clamp cuts the sky seen through the window to a tenth: with the sky left out the room alone counts (no loss);
    without `exclude` the sky's light dominates the mean."""
    unclamped = lit(sky_columns=5)
    clamped = lit(sky_columns=5, sky=5000.0)
    assert clean_check.light_loss(clamped, unclamped, clean_check.sky_exclude(unclamped, clamped)) == 0.0
    assert clean_check.light_loss(clamped, unclamped, None) == pytest.approx(1 - 5002 / 50002, abs=1e-6)


def test_UC_20_the_sky_left_out_is_where_either_image_has_half_coverage_or_more():
    """sky_mask >= 0.5 in either image (the two renders' masks can differ by noise at a window's edge); None when
    neither image has a sky layer (a physical sky, a night)."""
    one, other = lit(sky_columns=3), lit(sky_columns=3)
    one.sky_mask[0, 3], other.sky_mask[1, 3], one.sky_mask[2, 3] = 0.5, 0.7, 0.49
    exclude = clean_check.sky_exclude(one, other)
    assert exclude.dtype == bool and exclude[:, :3].all()
    assert exclude[0, 3] and exclude[1, 3] and not exclude[2, 3] and not exclude[:, 4:].any()
    plain = LinearImage(np.ones((8, 10, 3), np.float32), None, None, "auto")
    assert clean_check.sky_exclude(plain, plain) is None
    assert clean_check.sky_exclude(plain, one)[0, 3]


def test_UC_20_measure_reports_the_light_loss_against_the_unclamped_render(tmp_path):
    """With the unclamped render's folder, measure() gives `lightLoss` (6 decimals), sky pixels left out; without it,
    none; an unreadable reference is a note."""
    lit(sky_columns=5).save(write_render(tmp_path / "off", grey(8, 10)) / "final.npz")
    lit(value=1.96, sky_columns=5, sky=100.0).save(write_render(tmp_path / "clamp", grey(8, 10)) / "final.npz")
    assert clean_check.measure(tmp_path / "clamp", None, tmp_path / "off")["lightLoss"] == pytest.approx(0.02)
    assert "lightLoss" not in clean_check.measure(tmp_path / "clamp", None)
    broken = clean_check.measure(tmp_path / "clamp", None, tmp_path / "missing")
    assert "lightLoss" not in broken and any(note.startswith("lightLoss") for note in broken["measureNotes"])


def test_UC_20_the_unclamped_render_comes_first_so_the_others_measure_their_light_loss_against_it():
    assert clean_check.clamps_in_order(["24158.1", "0", "50000"]) == ["0", "24158.1", "50000"]
    assert clean_check.clamps_in_order(["0x", "100x"]) == ["0x", "100x"]
    assert clean_check.clamps_in_order(None) == [None]
    assert clean_check.is_off("0") and clean_check.is_off("0.0x") and not clean_check.is_off("1600")


# ---- pane noise: grain inside the windows where the camera sees the sky picture (AC-12-3, final review C1) ----

def window(height=40, width=60, pane=(slice(8, 32), slice(10, 50)), level=150, frame=30):
    """An 8-bit image of a dark frame round a pane of `level`, and its sky_mask: 1 in the pane, 0.5 on a one-pixel rim
    round it, 0 elsewhere."""
    rgb = np.full((height, width, 3), frame, dtype=np.uint8)
    rgb[pane] = level
    mask = np.zeros((height, width), dtype=np.float32)
    rows, columns = pane
    mask[rows.start - 1:rows.stop + 1, columns.start - 1:columns.stop + 1] = 0.5
    mask[pane] = 1.0
    return rgb, mask


def test_AC_12_3_a_flat_pane_has_no_pane_noise_and_its_edges_do_not_count():
    """The pane's own edges (the frame beside it) are left out: the region is the pixels whose 5 x 5 neighbourhood lies
    wholly at sky_mask 0.5 or more, so a flat pane in a dark frame measures 0."""
    rgb, mask = window()
    assert clean_check.pane_noise(rgb, mask) == 0.0
    region = clean_check.pane_region(mask)
    assert region.dtype == bool and region.sum() == (24 - 2) * (40 - 2)  # the 0.5 rim is in; 2 px from the frame


def test_AC_12_3_pane_noise_is_the_mean_luma_difference_from_the_8_neighbours():
    """Seeded Gaussian noise of sigma 4 levels in the pane: the mean |luma - mean of the 8 neighbours| is
    sigma x sqrt(9 / 8) x sqrt(2 / pi), about 3.38; a single pixel 72 levels up in a flat pane adds 72 + 8 x 9 over the
    region's pixels."""
    rgb, mask = window()
    noisy = rgb.astype(np.float64)
    rng = np.random.default_rng(4)
    noisy[8:32, 10:50] += rng.normal(0, 4, (24, 40))[..., None]
    value = clean_check.pane_noise(np.clip(noisy + 0.5, 0, 255).astype(np.uint8), mask)
    assert value == pytest.approx(4 * math.sqrt(9 / 8) * math.sqrt(2 / math.pi), rel=0.08)
    dotted = rgb.copy()
    dotted[20, 30] += 72
    assert clean_check.pane_noise(dotted, mask) == pytest.approx((72 + 8 * 9) / clean_check.pane_region(mask).sum())


def test_AC_12_3_no_sky_is_no_pane_noise():
    rgb, mask = window()
    assert clean_check.pane_noise(rgb, np.zeros_like(mask)) is None
    assert clean_check.pane_noise(rgb, None) is None


def test_AC_12_3_measure_reports_the_pane_noise_of_a_sky_picture_render(tmp_path):
    """measure() puts `paneNoise` (3 decimals) in the per-render JSON from final.png and final.npz's sky_mask; null, with
    no note, for a render without a sky layer (a physical sky, a night: nothing to measure)."""
    rgb, mask = window(96, 128, (slice(20, 70), slice(20, 100)))
    noisy = rgb.copy()
    noisy[40, 60] += 72
    folder = write_render(tmp_path / "day", noisy)
    radiance = np.ones((96, 128, 3), dtype=np.float32)
    colour = np.zeros((96, 128, 3), dtype=np.float32)
    LinearImage(radiance, None, None, "auto", mask, colour, radiance * mask[..., None]).save(folder / "final.npz")
    result = clean_check.measure(folder, None)
    assert result["paneNoise"] == pytest.approx((72 + 8 * 9) / clean_check.pane_region(mask).sum(), abs=1e-3)
    plain = clean_check.measure(write_render(tmp_path / "night", grey(96, 128), np.ones((96, 128, 3))), None)
    assert plain["paneNoise"] is None and "measureNotes" not in plain


# ---- dots and light flat albedo (UC-41): the figures compare.py --summary reports per case (Plan 5 Task 4) ----

def test_UC_41_a_dot_is_a_pixel_more_than_step_codes_above_its_5x5_median():
    """A grey 9 x 9 image with one pixel 17 codes up and one 16 up: with step 16 only the first is a dot (strictly
    more than the step). Grey 128 is the case float arithmetic gets wrong: the luma of 144 is 144.00000000000003, so
    its excess over 128 is 16.00000000000003 and a float comparison would count it."""
    image = grey(9, 9)
    image[2, 2] += 17
    image[6, 6] += 16
    mask = clean_check.dot_mask(image, 16)
    assert mask.dtype == bool and mask.shape == (9, 9)
    assert [tuple(point) for point in np.argwhere(mask)] == [(2, 2)]
    assert [tuple(point) for point in np.argwhere(clean_check.dot_mask(image, 15))] == [(2, 2), (6, 6)]
    assert not clean_check.dot_mask(image, 17).any()


def test_UC_41_the_median_of_the_5x5_neighbourhood_is_robust_to_a_second_dot_and_pads_by_reflection():
    """The median includes the centre and 24 neighbours: two dots in one 5 x 5 window do not hide each other (a mean
    would), and a dot in the corner still has a full window (reflect padding), so it counts."""
    image = grey(9, 9)
    image[0, 0] += 40  # the corner
    image[4, 4] += 40
    image[4, 5] += 40  # two neighbours: 2 of 25 values, the median stays grey
    assert {tuple(point) for point in np.argwhere(clean_check.dot_mask(image, 32))} == {(0, 0), (4, 4), (4, 5)}
    block = grey(9, 9)
    block[3:6, 3:6] += 40  # a 3 x 3 patch: 9 of 25 values, still under the half: the patch is dots
    assert clean_check.dot_mask(block, 32).sum() == 9
    big = grey(9, 9)
    big[2:7, 2:7] += 40  # a 5 x 5 patch: its centre's window is all patch, so the centre is no dot
    assert not clean_check.dot_mask(big, 32)[4, 4]


def test_UC_41_the_luma_of_a_dot_is_the_rec709_luma_of_its_codes():
    """A red pixel (200, 128, 128) over grey 128: its luma is 128 + 72 x 0.2126 = 143.31, 15.3 up: no dot at 16, and a
    dot at 15. A green one (128, 200, 128) is 128 + 72 x 0.7152 = 179.5, 51.5 up."""
    image = grey(9, 9)
    image[2, 2] = (200, 128, 128)
    image[6, 6] = (128, 200, 128)
    assert {tuple(point) for point in np.argwhere(clean_check.dot_mask(image, 16))} == {(6, 6)}
    assert {tuple(point) for point in np.argwhere(clean_check.dot_mask(image, 15))} == {(2, 2), (6, 6)}
    assert {tuple(point) for point in np.argwhere(clean_check.dot_mask(image, 51))} == {(6, 6)}
    assert not clean_check.dot_mask(image, 52).any()


def test_UC_41_a_flat_grey_has_no_dots_and_an_image_smaller_than_the_window_is_read_by_reflection():
    assert not clean_check.dot_mask(grey(30, 40), 0).any()
    assert not clean_check.dot_mask(grey(2, 3), 0).any()


def test_UC_41_light_flat_albedo_is_bright_and_even():
    """A white even patch passes; a white patch with a 0.1 step inside does not (where a 5 x 5 window holds the step:
    its range 0.1 is not under 10 % of the mean 0.95); a dark even patch does not."""
    white = np.full((12, 16, 3), 0.9, dtype=np.float32)
    assert clean_check.light_flat_mask(white).all()
    stepped = white.copy()
    stepped[:, 8:] = 1.0
    mask = clean_check.light_flat_mask(stepped)
    assert mask.dtype == bool and mask.shape == (12, 16)
    assert not mask[:, 6:10].any()  # the windows that hold both sides: columns 6 to 9 (2 either side of the step)
    assert mask[:, :6].all() and mask[:, 10:].all()
    assert not clean_check.light_flat_mask(np.full((12, 16, 3), 0.3, dtype=np.float32)).any()


def test_UC_41_light_flat_albedo_edges_of_the_definition():
    """Brighter than 0.5 is strict, the luma is Rec. 709, and the evenness limit is 10 % of the window's mean: a pixel
    0.03 over a 0.55 surface is even, 0.07 over it is not."""
    assert not clean_check.light_flat_mask(np.full((8, 8, 3), 0.5, dtype=np.float32)).any()  # not above 0.5
    assert clean_check.light_flat_mask(np.full((8, 8, 3), 0.51, dtype=np.float32)).all()
    red = np.zeros((8, 8, 3), dtype=np.float32)
    red[..., 0] = 1.0  # luma 0.2126
    green = np.zeros((8, 8, 3), dtype=np.float32)
    green[..., 1] = 1.0  # luma 0.7152
    assert not clean_check.light_flat_mask(red).any() and clean_check.light_flat_mask(green).all()
    ripple = np.full((8, 8), 0.55, dtype=np.float32)
    ripple[3, 3] += 0.03
    assert clean_check.light_flat_mask(np.repeat(ripple[..., None], 3, axis=-1))[3, 3]  # 0.03 < 0.1 x 0.55
    ripple[3, 3] += 0.04  # 0.07 over its neighbours: more than 10 % of the window's mean, about 0.055
    assert not clean_check.light_flat_mask(np.repeat(ripple[..., None], 3, axis=-1))[3, 3]
