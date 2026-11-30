# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""LinearImage: the linear image file of a job (`final.npz`), saved whole or not at all (UC-31)."""
import os
import zipfile

import numpy as np
import pytest

from sunroom_render.linear_image import LinearImage

HEIGHT, WIDTH = 6, 8


def full_image(tonemap="auto"):
    """An image with every layer, from a seeded generator (values that float32 rounds, so equality means bit for bit)."""
    rng = np.random.default_rng(31)
    return LinearImage(
        radiance=(rng.random((HEIGHT, WIDTH, 3)) * 40).astype(np.float32),
        unlit_mask=(rng.random((HEIGHT, WIDTH)) > 0.5).astype(np.float32),
        unlit_colour=rng.random((HEIGHT, WIDTH, 3)).astype(np.float32),
        tonemap=tonemap,
        sky_mask=rng.random((HEIGHT, WIDTH)).astype(np.float32),
        sky_colour=rng.random((HEIGHT, WIDTH, 3)).astype(np.float32),
        sky_radiance=(rng.random((HEIGHT, WIDTH, 3)) * 4e4).astype(np.float32),
        sky_transmission=rng.random((HEIGHT, WIDTH)).astype(np.float32))


LAYERS = ("radiance", "unlit_mask", "unlit_colour", "sky_mask", "sky_colour", "sky_radiance", "sky_transmission")


def assert_same(loaded, saved):
    assert loaded.tonemap == saved.tonemap
    for name in LAYERS:
        wanted, got = getattr(saved, name), getattr(loaded, name)
        if wanted is None:
            assert got is None, name
        else:
            assert got.dtype == wanted.dtype and got.shape == wanted.shape, name
            assert got.tobytes() == wanted.tobytes(), name  # bit for bit, NaNs and -0.0 included


def test_save_then_load_round_trips_every_field(tmp_path):
    image = full_image("filmic")
    image.save(tmp_path / "final.npz")
    assert_same(LinearImage.load(tmp_path / "final.npz"), image)


def test_layers_that_are_none_stay_none(tmp_path):
    image = LinearImage(np.ones((HEIGHT, WIDTH, 3), dtype=np.float32), None, None, "linear")
    image.save(tmp_path / "final.npz")
    loaded = LinearImage.load(tmp_path / "final.npz")
    assert all(getattr(loaded, name) is None for name in LAYERS[1:])
    assert_same(loaded, image)


def test_the_sky_layers_alone_round_trip(tmp_path):
    """AC-12-3: a day job with a sky picture and no unlit materials carries the four sky layers only."""
    image = full_image()
    image.unlit_mask = image.unlit_colour = None
    image.save(tmp_path / "final.npz")
    assert_same(LinearImage.load(tmp_path / "final.npz"), image)


def test_a_plan2_file_loads_without_sky_layers(tmp_path):
    """Review focus 4: a final.npz written by renderer 0.2.0 (radiance, tonemap and the unlit layers) loads with the sky
    layers None, so it re-tones as it did."""
    rng = np.random.default_rng(7)
    layers = {"radiance": rng.random((HEIGHT, WIDTH, 3)).astype(np.float32), "tonemap": np.array("auto"),
              "unlit_mask": np.ones((HEIGHT, WIDTH), dtype=np.float32),
              "unlit_colour": rng.random((HEIGHT, WIDTH, 3)).astype(np.float32)}
    with open(tmp_path / "final.npz", "wb") as file:
        np.savez(file, **layers)
    loaded = LinearImage.load(tmp_path / "final.npz")
    assert loaded.sky_mask is None and loaded.sky_colour is None and loaded.sky_radiance is None
    assert loaded.sky_transmission is None
    assert loaded.unlit_mask.tobytes() == layers["unlit_mask"].tobytes() and loaded.tonemap == "auto"


def test_a_task3_file_loads_without_the_transmission_layer(tmp_path):
    """A final.npz of the look fixes before the fix wave (three sky layers, no transmission) loads with it None: it
    re-tones as it did, the picture's colour shown as it is."""
    image = full_image()
    image.sky_transmission = None
    image.save(tmp_path / "final.npz")
    loaded = LinearImage.load(tmp_path / "final.npz")
    assert loaded.sky_transmission is None
    assert_same(loaded, image)


def test_AC_12_3_the_paint_factor_round_trips_and_an_older_file_has_none(tmp_path):
    """Renderer 0.7.0 records the factor the windows' painted sky is dimmed by (0-d float64, left out when None): saved
    with 0.5 it loads 0.5; saved with None the archive has no `sky_paint_factor` entry and it loads None, as every file
    of 0.6.0 and before does."""
    image = full_image()
    image.sky_paint_factor = 0.5
    image.save(tmp_path / "final.npz")
    with np.load(tmp_path / "final.npz", allow_pickle=False) as archive:
        assert archive["sky_paint_factor"].dtype == np.float64 and archive["sky_paint_factor"].shape == ()
    loaded = LinearImage.load(tmp_path / "final.npz")
    assert loaded.sky_paint_factor == 0.5 and isinstance(loaded.sky_paint_factor, float)
    assert_same(loaded, image)
    image.sky_paint_factor = None
    image.save(tmp_path / "older.npz")
    with np.load(tmp_path / "older.npz", allow_pickle=False) as archive:
        assert "sky_paint_factor" not in archive.files
    assert LinearImage.load(tmp_path / "older.npz").sky_paint_factor is None


def test_one_unlit_layer_alone_stays_alone(tmp_path):
    image = full_image()
    image.unlit_colour = None
    image.save(tmp_path / "final.npz")
    assert_same(LinearImage.load(tmp_path / "final.npz"), image)


def test_save_is_uncompressed_and_leaves_no_temporary_file(tmp_path):
    image = full_image()
    image.save(tmp_path / "final.npz")
    assert [path.name for path in tmp_path.iterdir()] == ["final.npz"]
    with zipfile.ZipFile(tmp_path / "final.npz") as archive:  # np.savez: a zip with one member per layer
        assert {info.filename for info in archive.infolist()} == {
            "radiance.npy", "tonemap.npy", "unlit_mask.npy", "unlit_colour.npy", "sky_mask.npy", "sky_colour.npy",
            "sky_radiance.npy", "sky_transmission.npy"}
        assert all(info.compress_type == zipfile.ZIP_STORED for info in archive.infolist())  # np.savez_compressed: DEFLATED
    with np.load(tmp_path / "final.npz", allow_pickle=False) as archive:  # no pickled objects
        assert "radiance" in archive.files


def test_saving_over_an_existing_file_replaces_it_in_one_step(tmp_path, monkeypatch):
    """A reader never sees a half-written file: the new content is written next to it and moved over it."""
    path = tmp_path / "final.npz"
    old, new = full_image("linear"), full_image("filmic")
    old.save(path)
    moves = []
    real_replace = os.replace

    def replace(source, destination):
        moves.append((source, destination))
        assert_same(LinearImage.load(source), new)  # when it is moved, it is complete
        assert_same(LinearImage.load(path), old)  # and the old file was still there, whole
        real_replace(source, destination)

    monkeypatch.setattr("sunroom_render.linear_image.os.replace", replace)
    new.save(path)
    assert len(moves) == 1 and moves[0][1] == path and moves[0][0] != path
    assert_same(LinearImage.load(path), new)
    assert [entry.name for entry in tmp_path.iterdir()] == ["final.npz"]


def test_a_failed_save_keeps_the_old_file_and_leaves_no_temporary_one(tmp_path, monkeypatch):
    path = tmp_path / "final.npz"
    old = full_image("linear")
    old.save(path)

    def refuse(source, destination):
        raise PermissionError("a reader holds the file open")

    monkeypatch.setattr("sunroom_render.linear_image.os.replace", refuse)
    with pytest.raises(PermissionError):
        full_image("filmic").save(path)
    assert_same(LinearImage.load(path), old)
    assert [entry.name for entry in tmp_path.iterdir()] == ["final.npz"]


def test_AC_31_3_white_point_metered_luminance_and_tone_record_round_trip(tmp_path):
    """Plan 3: final.npz records the measured, unadapted W, the meter reading and how the job was toned, so a re-tone
    and the page tool can reproduce its look. Stored without pickle: W float32 (3,), the reading a 0-d float64, the
    record a 0-d unicode array of JSON."""
    saved = full_image()
    saved.white_point = np.array([1.2, 0.95, 0.7], dtype=np.float32)
    saved.metered_luminance = 37.25
    saved.tone_record = {"curve": "agx", "key": 0.18, "whitePoint": [1.2, 0.95, 0.7], "meter": "incident"}
    saved.save(tmp_path / "final.npz")
    with np.load(tmp_path / "final.npz", allow_pickle=False) as archive:
        assert archive["white_point"].dtype == np.float32 and archive["white_point"].shape == (3,)
        assert archive["metered_luminance"].dtype == np.float64 and archive["metered_luminance"].shape == ()
        assert archive["tone_record"].dtype.kind == "U" and archive["tone_record"].shape == ()
    loaded = LinearImage.load(tmp_path / "final.npz")
    assert_same(loaded, saved)
    np.testing.assert_array_equal(loaded.white_point, saved.white_point)
    assert loaded.metered_luminance == 37.25 and isinstance(loaded.metered_luminance, float)
    assert loaded.tone_record == saved.tone_record


def test_files_of_0_2_0_and_0_3_0_load_without_them(tmp_path):
    """Files of renderer 0.2.0 (no sky layers) and 0.3.0 (sky layers) have no W, reading or record: they load as None,
    and an image saved without them writes none."""
    rng = np.random.default_rng(3)
    radiance = (rng.random((HEIGHT, WIDTH, 3)) * 40).astype(np.float32)
    with open(tmp_path / "v020.npz", "wb") as file:
        np.savez(file, radiance=radiance, tonemap=np.array("auto"))
    old = full_image()
    with open(tmp_path / "v030.npz", "wb") as file:
        np.savez(file, **{name: getattr(old, name) for name in LAYERS}, tonemap=np.array("auto"))
    for name in ("v020.npz", "v030.npz"):
        loaded = LinearImage.load(tmp_path / name)
        assert loaded.white_point is None and loaded.metered_luminance is None and loaded.tone_record is None
    full_image().save(tmp_path / "plain.npz")
    with np.load(tmp_path / "plain.npz") as archive:
        assert not {"white_point", "metered_luminance", "tone_record"} & set(archive.files)


def test_BL_001_sky_glow_round_trips_and_an_older_file_has_none(tmp_path):
    """Renderer 0.8.0 records the glow of a lamp's glass before the sky (`sky_glow`, (height, width, 3) float32, left out
    when None): saved with one it loads equal, bit for bit; saved with None the archive has no `sky_glow` entry and it
    loads None, as every file of 0.7.0 and before does."""
    image = full_image()
    glow = np.zeros((HEIGHT, WIDTH, 3), dtype=np.float32)
    glow[1:3, 2:5] = np.random.default_rng(32).random((2, 3, 3)).astype(np.float32) * 900
    image.sky_glow = glow
    image.save(tmp_path / "final.npz")
    loaded = LinearImage.load(tmp_path / "final.npz")
    assert loaded.sky_glow.dtype == np.float32 and loaded.sky_glow.tobytes() == glow.tobytes()
    assert_same(loaded, image)
    image.sky_glow = None
    image.save(tmp_path / "older.npz")
    with np.load(tmp_path / "older.npz", allow_pickle=False) as archive:
        assert "sky_glow" not in archive.files
    assert LinearImage.load(tmp_path / "older.npz").sky_glow is None
