# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The subject check: a box's named subject measured on the case's own layers (AC-41-2; Phase 2 Plan 9 spec §4.1)."""
import json
from pathlib import Path

import numpy as np
import pytest

import subject_check
from sunroom_render.linear_image import LinearImage

WIDTH, HEIGHT = 64, 48
VALUES = {"shareMin": 0.5, "whiteAlbedoMin": 0.6, "whiteChromaMax": 0.1, "sunPatchFactor": 4.0}


def layers(sky=None, direct=1.0, albedo=(0.8, 0.8, 0.8), emission=0.0, sun=True):
    """Synthetic 64 x 48 layers: `sky` a (48, 64) array or None; the others a number or a colour for the whole frame."""
    def full(value):
        return np.broadcast_to(np.asarray(value, dtype=np.float32), (HEIGHT, WIDTH, 3)).copy()
    return subject_check.Layers(size=(WIDTH, HEIGHT), sky_mask=sky, direct=full(direct), albedo=full(albedo),
                                emission=full(emission), sun=sun)


def left_half_sky():
    sky = np.zeros((HEIGHT, WIDTH), dtype=np.float32)
    sky[:, :WIDTH // 2] = 1.0
    return sky


def test_AC_41_2_window_view_share_is_the_sky_masks():
    sky = layers(sky=left_half_sky())
    assert subject_check.subject_share("window-view", sky, [0, 0, 32, 48], VALUES) == 1.0
    assert subject_check.subject_share("window-view", sky, [16, 0, 48, 48], VALUES) == pytest.approx(0.5, abs=0.01)
    assert subject_check.subject_share("window-view", layers(sky=None), [0, 0, 32, 48], VALUES) == 0.0


def test_AC_41_2_lamp_lit_leaves_the_sky_out():
    lit = layers(sky=left_half_sky(), emission=5.0)
    assert subject_check.subject_share("lamp-lit", lit, [0, 0, 32, 48], VALUES) == 0.0
    assert subject_check.subject_share("lamp-lit", lit, [32, 0, 64, 48], VALUES) == 1.0
    assert subject_check.subject_share("lamp-lit", layers(emission=5.0), [0, 0, 64, 48], VALUES) == 1.0
    assert subject_check.subject_share("lamp-lit", layers(emission=0.0), [0, 0, 64, 48], VALUES) == 0.0


def test_AC_41_2_white_wall_needs_light_and_neutral_albedo():
    box = [0, 0, 64, 48]
    assert subject_check.subject_share("wall-white", layers(albedo=(0.8, 0.8, 0.8)), box, VALUES) == 1.0
    assert subject_check.subject_share("wall-white", layers(albedo=(0.8, 0.6, 0.6)), box, VALUES) == 0.0
    assert subject_check.subject_share("wall-white", layers(albedo=(0.4, 0.4, 0.4)), box, VALUES) == 0.0
    sky = layers(sky=left_half_sky())
    assert subject_check.subject_share("wall-white", sky, box, VALUES) == pytest.approx(0.5, abs=0.01)


def test_AC_41_2_sun_patch_is_well_above_the_frames_median_direct():
    direct = np.ones((HEIGHT, WIDTH, 3), dtype=np.float32)
    direct[:HEIGHT // 2, :WIDTH // 2] = 10.0
    lit = layers()
    lit.direct = direct
    assert subject_check.subject_share("sun-patch", lit, [0, 0, 32, 24], VALUES) == 1.0
    assert subject_check.subject_share("sun-patch", lit, [32, 24, 64, 48], VALUES) == 0.0
    dark = layers(direct=0.0)  # no direct light anywhere: nothing is a patch
    assert subject_check.subject_share("sun-patch", dark, [0, 0, 64, 48], VALUES) == 0.0


def test_AC_41_2_a_wrapped_box_measures_both_edges():
    sky = np.zeros((HEIGHT, WIDTH), dtype=np.float32)
    sky[:, :8] = 1.0
    sky[:, -8:] = 1.0
    panorama = layers(sky=sky)
    assert subject_check.subject_share("window-view", panorama, [-8, 0, 8, 48], VALUES) == 1.0
    assert subject_check.subject_share("window-view", panorama, [0, 0, 16, 48], VALUES) == 0.5


def test_AC_41_2_a_looked_kind_is_not_measured():
    for kind in subject_check.LOOKED:
        with pytest.raises(ValueError, match=kind):
            subject_check.subject_share(kind, layers(), [0, 0, 8, 8], VALUES)


def write_case(run: Path, case: str, sky=None, emission=0.0, size=(WIDTH, HEIGHT), sun=True):
    width, height = size
    folder = run / case / "gpu"
    folder.mkdir(parents=True)
    (folder / "scene.sh3d_render.json").write_text(json.dumps({"environment": {"sun": {"enabled": sun}}}))
    LinearImage(np.ones((height, width, 3), dtype=np.float32), None, None, "auto", sky_mask=sky).save(folder / "final.npz")
    full = lambda value: np.full((height, width, 3), value, dtype=np.float32)  # noqa: E731
    np.savez(folder / "measure.npz", direct=full(1.0), albedo=full(0.8), emission=full(emission))


def bank_with(boxes, beside=None):
    question = {"id": "q1", "boxes": boxes}
    if beside is not None:
        question["beside"] = beside
    return {"subjectCheck": VALUES, "pictures": [{"id": "p1", "case": "kitchen", "title": "Kitchen",
                                                  "questions": [question]}]}


def test_AC_41_2_load_layers_reads_the_cases_final_and_measure_files(tmp_path):
    sky = left_half_sky()
    write_case(tmp_path, "kitchen", sky=sky, emission=2.0)
    loaded = subject_check.load_layers(tmp_path / "kitchen")
    assert loaded.size == (WIDTH, HEIGHT) and loaded.sun is True
    np.testing.assert_array_equal(loaded.sky_mask, sky)
    assert float(loaded.emission.max()) == 2.0 and float(loaded.albedo.max()) == pytest.approx(0.8)
    write_case(tmp_path, "hall", sun=False)
    hall = subject_check.load_layers(tmp_path / "hall")
    assert hall.sky_mask is None and hall.sun is False


def test_AC_41_2_check_bank_reports_failures_and_boxes_to_look_at(tmp_path):
    write_case(tmp_path, "kitchen")  # no sky layer: a window-view box shows no sky
    boxes = [{"label": "window", "box": [0, 0, 32, 24], "subject": "window-view", "seen": None},
             {"label": "wall", "box": [0, 0, 32, 24], "subject": "wall-white", "seen": None},
             {"label": "mirror", "box": [8, 8, 24, 24], "subject": "mirror", "seen": None},
             {"label": "metal", "box": [8, 8, 24, 24], "subject": "metal", "seen": "2026-12-06"},
             {"label": "whole", "box": [0, 0, WIDTH, HEIGHT], "subject": "whole-frame", "seen": None}]
    report = subject_check.check_bank(bank_with(boxes), tmp_path)
    assert report["failed"] == [{"question": "q1", "label": "window", "subject": "window-view", "share": 0.0,
                                 "beside": False}]
    assert report["toLook"] == [{"question": "q1", "label": "mirror", "subject": "mirror",
                                 "crop": "look/boxes/q1-mirror.png"}]


def test_AC_41_2_check_bank_measures_a_beside_box_on_its_own_case(tmp_path):
    write_case(tmp_path, "kitchen")
    write_case(tmp_path, "hall", sky=left_half_sky())
    own = [{"label": "window", "box": [0, 0, 32, 48], "subject": "window-view", "seen": None}]
    beside = {"case": "hall", "title": "Hall", "boxes": [
        {"label": "window", "box": [0, 0, 32, 48], "subject": "window-view", "seen": None},
        {"label": "far", "box": [32, 0, 64, 48], "subject": "window-view", "seen": None}]}
    report = subject_check.check_bank(bank_with(own, beside), tmp_path)
    assert [(entry["label"], entry["share"]) for entry in report["failed"]] == [("window", 0.0), ("far", 0.0)]
    assert report["failed"][0]["question"] == "q1"
    assert [entry["beside"] for entry in report["failed"]] == [False, True]


def test_AC_41_2_check_bank_passes_what_the_layers_show(tmp_path):
    write_case(tmp_path, "kitchen", sky=left_half_sky(), emission=3.0)
    boxes = [{"label": "window", "box": [0, 0, 32, 48], "subject": "window-view", "seen": None},
             {"label": "lamp", "box": [32, 0, 64, 48], "subject": "lamp-lit", "seen": None}]
    assert subject_check.check_bank(bank_with(boxes), tmp_path) == {"failed": [], "toLook": []}


def test_AC_41_2_check_bank_holds_a_whole_frame_box_to_the_whole_image(tmp_path):
    write_case(tmp_path, "kitchen", size=(WIDTH, HEIGHT // 2))  # a 2:1 panorama-like frame
    boxes = [{"label": "whole", "box": [0, 0, WIDTH, HEIGHT], "subject": "whole-frame", "seen": None}]
    report = subject_check.check_bank(bank_with(boxes), tmp_path)
    assert [(entry["label"], entry["subject"]) for entry in report["failed"]] == [("whole", "whole-frame")]
    assert report["failed"][0]["share"] == pytest.approx(0.5)  # box and frame overlap on half of their union
    assert report["toLook"] == []


def test_AC_41_2_a_beside_box_has_its_own_crop_name(tmp_path):
    write_case(tmp_path, "kitchen")
    write_case(tmp_path, "hall")
    own = [{"label": "left", "box": [0, 0, 32, 48], "subject": "mirror", "seen": None}]
    beside = {"case": "hall", "title": "Hall", "boxes": [
        {"label": "left", "box": [0, 0, 32, 48], "subject": "mirror", "seen": None},
        {"label": "seen", "box": [32, 0, 64, 48], "subject": "mirror", "seen": "2026-12-06"}]}
    report = subject_check.check_bank(bank_with(own, beside), tmp_path)
    assert [entry["crop"] for entry in report["toLook"]] == ["look/boxes/q1-left.png", "look/boxes/q1-beside-left.png"]


def test_AC_41_2_sun_patch_is_none_in_a_frame_whose_sun_is_off():
    direct = np.ones((HEIGHT, WIDTH, 3), dtype=np.float32)
    direct[:HEIGHT // 2, :WIDTH // 2] = 10.0
    night = layers(sun=False)
    night.direct = direct  # a night frame's lamps can still make a bright spot in `direct`: it is no sun patch
    assert subject_check.subject_share("sun-patch", night, [0, 0, 32, 24], VALUES) == 0.0
    night.sun = True
    assert subject_check.subject_share("sun-patch", night, [0, 0, 32, 24], VALUES) == 1.0


def test_AC_41_2_load_layers_reads_the_packages_sun_flag(tmp_path):
    write_case(tmp_path, "day", sun=True)
    write_case(tmp_path, "night", sun=False)
    assert subject_check.load_layers(tmp_path / "day").sun is True
    assert subject_check.load_layers(tmp_path / "night").sun is False
    (tmp_path / "night" / "gpu" / "scene.sh3d_render.json").unlink()
    with pytest.raises(FileNotFoundError, match="sh3d_render.json"):
        subject_check.load_layers(tmp_path / "night")


def test_AC_41_2_load_layers_needs_the_measure_file(tmp_path):
    write_case(tmp_path, "kitchen")
    (tmp_path / "kitchen" / "gpu" / "measure.npz").unlink()
    with pytest.raises(FileNotFoundError, match="measure.npz"):
        subject_check.load_layers(tmp_path / "kitchen")


def test_AC_41_2_the_sun_patch_median_ignores_nan_pixels():
    direct = np.ones((HEIGHT, WIDTH, 3), dtype=np.float32)
    direct[:HEIGHT // 2, :WIDTH // 2] = 10.0
    direct[HEIGHT // 2:, WIDTH // 2:] = np.nan  # a quarter of the frame has no reading
    holed = layers()
    holed.direct = direct
    assert subject_check.subject_share("sun-patch", holed, [0, 0, 32, 24], VALUES) == 1.0
    assert subject_check.subject_share("sun-patch", holed, [0, 24, 32, 48], VALUES) == 0.0
    assert subject_check.subject_share("sun-patch", holed, [32, 24, 64, 48], VALUES) == 0.0  # NaN is no patch


def test_AC_41_2_the_sun_patch_median_leaves_the_sky_out():
    sky = np.zeros((HEIGHT, WIDTH), dtype=np.float32)
    sky[:, :48] = 1.0  # three quarters of the frame is sky, and very bright in `direct`
    direct = np.ones((HEIGHT, WIDTH, 3), dtype=np.float32)
    direct[:, :48] = 100.0
    direct[:HEIGHT // 2, 48:56] = 10.0  # a patch on a quarter of the wall: well above the wall's own median of 1
    framed = layers(sky=sky)
    framed.direct = direct
    assert subject_check.subject_share("sun-patch", framed, [48, 0, 56, 24], VALUES) == 1.0


def test_AC_41_2_a_box_outside_the_real_image_fails_with_its_reason(tmp_path):
    write_case(tmp_path, "kitchen", sky=np.ones((HEIGHT // 2, WIDTH), dtype=np.float32), size=(WIDTH, HEIGHT // 2))
    window = "window-view"
    boxes = [{"label": "tall", "box": [0, 0, WIDTH, HEIGHT], "subject": window, "seen": None},  # y1 > 32
             {"label": "wide", "box": [0, 0, WIDTH + 8, 16], "subject": window, "seen": None},  # x1 > 64
             {"label": "far", "box": [-WIDTH - 8, 0, 8, 16], "subject": window, "seen": None},  # x0 < -64
             {"label": "inside", "box": [0, 0, WIDTH, HEIGHT // 2], "subject": window, "seen": None},
             {"label": "wrapped", "box": [-8, 0, 8, 16], "subject": window, "seen": None}]
    report = subject_check.check_bank(bank_with(boxes), tmp_path)
    assert report["failed"] == [{"question": "q1", "label": label, "subject": window, "share": 0.0,
                                 "reason": "outside the image", "beside": False} for label in ("tall", "wide", "far")]
    assert subject_check.subject_share(window, layers(sky=np.ones((HEIGHT, WIDTH), dtype=np.float32)),
                                       [0, 0, WIDTH, HEIGHT + 8], VALUES) == 0.0


def test_AC_41_2_a_too_small_whole_frame_box_fails(tmp_path):
    write_case(tmp_path, "kitchen")
    boxes = [{"label": "part", "box": [0, 0, WIDTH // 2, HEIGHT // 2], "subject": "whole-frame", "seen": None}]
    report = subject_check.check_bank(bank_with(boxes), tmp_path)
    assert [(entry["label"], entry["subject"], entry["beside"]) for entry in report["failed"]] == [
        ("part", "whole-frame", False)]
    assert report["failed"][0]["share"] == pytest.approx(0.25)
    assert report["toLook"] == []


def test_AC_41_2_check_bank_holds_one_case_in_memory_at_a_time(tmp_path, monkeypatch):
    for case in ("kitchen", "hall"):
        write_case(tmp_path, case, sky=left_half_sky())
    own = [{"label": "window", "box": [0, 0, 32, 48], "subject": "window-view", "seen": None}]
    beside = {"case": "hall", "title": "Hall", "boxes": [
        {"label": "window", "box": [0, 0, 32, 48], "subject": "window-view", "seen": None}]}
    bank = bank_with(own, beside)
    bank["pictures"][0]["questions"].append({"id": "q2", "boxes": own, "beside": beside})
    loaded, alive = [], []
    real = subject_check.load_layers

    def counting(folder):
        import gc
        gc.collect()
        alive.append(sum(isinstance(obj, subject_check.Layers) for obj in gc.get_objects()))
        loaded.append(folder.name)
        return real(folder)

    monkeypatch.setattr(subject_check, "load_layers", counting)
    assert subject_check.check_bank(bank, tmp_path) == {"failed": [], "toLook": []}
    assert sorted(loaded) == ["hall", "kitchen"]  # each case read once, though two questions use both
    assert alive == [0, 0]  # the first case's layers are gone before the second is read



def test_the_glass_layer_is_passed_on(tmp_path):
    """BL-157: a pixel seen through glass is no white wall and no sun patch of the room (the sunlit lawn outside is not
    a patch on the floor); load_layers reads measure.npz's `glass` when it is there, None when not."""
    glazed = layers(albedo=(0.8, 0.8, 0.8))
    glazed.glass = np.zeros((HEIGHT, WIDTH), dtype=np.float32)
    glazed.glass[:, : WIDTH // 2] = 1.0
    box = [0, 0, 64, 48]
    assert subject_check.subject_share("wall-white", glazed, box, VALUES) == pytest.approx(0.5)
    direct = np.ones((HEIGHT, WIDTH, 3), dtype=np.float32)
    direct[:, : WIDTH // 4] = 10.0  # the lawn, sunlit, through the glass
    glazed.direct = direct
    assert subject_check.subject_share("sun-patch", glazed, [0, 0, 16, 48], VALUES) == 0.0
    write_case(tmp_path, "kitchen")
    assert subject_check.load_layers(tmp_path / "kitchen").glass is None
    with np.load(tmp_path / "kitchen" / "gpu" / "measure.npz") as old:
        kept = dict(old)
    np.savez(tmp_path / "kitchen" / "gpu" / "measure.npz", **kept, glass=glazed.glass)
    np.testing.assert_array_equal(subject_check.load_layers(tmp_path / "kitchen").glass, glazed.glass)


def test_AC_41_2_a_through_glass_box_counts_what_the_glass_shows():
    """BL-187: a box whose question is about what lies behind the glass (`throughGlass`, the sunlit paving outside the
    garden door) counts the pixels seen through it, as the eye does; the sun patch's threshold stays the room's, so the
    paving must still be sunlit against the room's own light, and a box without the flag leaves glass out (BL-157)."""
    glazed = layers()
    glazed.glass = np.zeros((HEIGHT, WIDTH), dtype=np.float32)
    glazed.glass[:, : WIDTH // 2] = 1.0
    direct = np.ones((HEIGHT, WIDTH, 3), dtype=np.float32)
    direct[:, : WIDTH // 4] = 10.0  # the paving, sunlit, through the glass
    glazed.direct = direct
    paving, shade = [0, 0, 16, 48], [16, 0, 32, 48]  # both through glass; only the first sunlit
    assert subject_check.subject_share("sun-patch", glazed, paving, VALUES) == 0.0
    assert subject_check.subject_share("sun-patch", glazed, paving, VALUES, through_glass=True) == 1.0
    assert subject_check.subject_share("sun-patch", glazed, shade, VALUES, through_glass=True) == 0.0
    assert subject_check.subject_share("wall-white", glazed, [0, 0, 64, 48], VALUES, through_glass=True) == 1.0
    # the threshold leaves the glass out either way: 4 x the median of the unglazed half (1.0), not of the whole frame
    assert subject_check._sun_threshold(glazed, VALUES) == pytest.approx(4.0)


def test_AC_41_2_check_bank_reads_a_boxs_through_glass_flag(tmp_path):
    write_case(tmp_path, "kitchen")
    folder = tmp_path / "kitchen" / "gpu"
    with np.load(folder / "measure.npz") as old:
        kept = dict(old)
    kept["direct"][:, : WIDTH // 4] = 10.0
    glass = np.zeros((HEIGHT, WIDTH), dtype=np.float32)
    glass[:, : WIDTH // 2] = 1.0
    np.savez(folder / "measure.npz", **kept, glass=glass)
    outside = {"label": "A", "box": [0, 0, 16, 48], "subject": "sun-patch", "seen": None}
    report = subject_check.check_bank(bank_with([outside]), tmp_path)
    assert [entry["label"] for entry in report["failed"]] == ["A"]
    report = subject_check.check_bank(bank_with([{**outside, "throughGlass": True}]), tmp_path)
    assert report == {"failed": [], "toLook": []}
