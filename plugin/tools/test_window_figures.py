# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The window view's figures (look rules EX2 and MT7; Phase 2 Plan 9 spec sections 3.1 and 3.2): the share of the view at
code 250 or above, its contrast, the reflection's share of its light, and the report over a new and an old run. Synthetic
PNGs and arrays; the GPU runs are `compare.py`'s."""
import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

import window_figures
from sunroom_render.linear_image import LinearImage

SIZE = (16, 24)  # height, width
VIEW = np.zeros(SIZE, dtype=bool)
VIEW[4:12, 6:18] = True  # the window: 8 x 12 = 96 pixels


def write_job(folder: Path, codes: np.ndarray, reflection: np.ndarray | None = None, mask: np.ndarray | None = None,
              radiance: np.ndarray | None = None) -> Path:
    """`folder/final.png` (the 8-bit codes) and `folder/final.npz` (a LinearImage with the optional layers given)."""
    folder.mkdir(parents=True, exist_ok=True)
    Image.fromarray(codes.astype(np.uint8)).save(folder / "final.png")
    if radiance is None:
        radiance = np.ones(codes.shape, dtype=np.float32)
    LinearImage(radiance.astype(np.float32), None, None, "auto",
                window_mask=None if mask is None else mask.astype(np.float32),
                sky_reflection=None if reflection is None else reflection.astype(np.float32)).save(folder / "final.npz")
    return folder / "final.npz"


def flat(code: int) -> np.ndarray:
    return np.full(SIZE + (3,), code, dtype=np.uint8)


def checkerboard(low: int, high: int) -> np.ndarray:
    rows, columns = np.indices(SIZE)
    return np.where(((rows + columns) % 2 == 0)[..., None], high, low).astype(np.uint8) * np.ones(3, dtype=np.uint8)


def test_EX2_a_flat_white_view_is_all_clipped_and_has_no_contrast(tmp_path):
    npz = write_job(tmp_path, flat(255))
    figures = window_figures.figures(tmp_path / "final.png", npz, VIEW)
    assert figures["viewPixels"] == 96
    assert figures["share250"] == 1
    assert figures["contrast"] == pytest.approx(0, abs=1e-9)


def test_EX2_a_checkerboard_view_is_not_clipped_and_has_contrast(tmp_path):
    npz = write_job(tmp_path, checkerboard(40, 200))
    figures = window_figures.figures(tmp_path / "final.png", npz, VIEW)
    assert figures["share250"] == 0
    assert figures["contrast"] > 50  # half the pixels 160 codes apart: a standard deviation of 80


def test_EX2_the_share_counts_a_pixel_only_when_every_channel_is_250_or_more(tmp_path):
    codes = flat(255)
    codes[4:8, 6:18, 2] = 249  # the top half of the view has its blue channel one code short
    npz = write_job(tmp_path, codes)
    assert window_figures.figures(tmp_path / "final.png", npz, VIEW)["share250"] == pytest.approx(0.5)


def test_MT7_an_npz_without_sky_reflection_gives_a_reflection_share_of_0(tmp_path):
    npz = write_job(tmp_path, flat(128), reflection=None)
    assert window_figures.figures(tmp_path / "final.png", npz, VIEW)["reflectionShare"] == 0


def test_MT7_the_reflection_share_is_the_reflections_luminance_over_the_images_over_the_view(tmp_path):
    radiance = np.full(SIZE + (3,), 2.0, dtype=np.float32)  # Y = 2 everywhere
    reflection = np.zeros(SIZE + (3,), dtype=np.float32)
    reflection[VIEW] = (0.5, 0.5, 0.5)  # Y = 0.5 on the view, a quarter of the light
    reflection[0, 0] = (9, 9, 9)  # outside the view: not counted
    npz = write_job(tmp_path, flat(128), reflection=reflection, radiance=radiance)
    assert window_figures.figures(tmp_path / "final.png", npz, VIEW)["reflectionShare"] == pytest.approx(0.25)


def test_a_case_with_no_window_mask_is_listed_with_a_note(tmp_path):
    for run in ("new", "old"):
        write_job(tmp_path / run / "bedroom" / "gpu", flat(200))  # no mask in either run
    report = window_figures.measure_runs(tmp_path / "new", tmp_path / "old", ["bedroom"])
    assert report["bedroom"]["new"] is None and report["bedroom"]["old"] is None
    assert any("window_mask" in note for note in report["bedroom"]["notes"])


def test_both_runs_are_measured_over_the_new_runs_mask(tmp_path):
    write_job(tmp_path / "new" / "example7" / "gpu", flat(255), mask=VIEW)
    write_job(tmp_path / "old" / "example7" / "gpu", checkerboard(40, 200))  # an old run has no mask
    report = window_figures.measure_runs(tmp_path / "new", tmp_path / "old", ["example7"])["example7"]
    assert report["new"]["viewPixels"] == report["old"]["viewPixels"] == 96
    assert report["new"]["share250"] == 1 and report["old"]["share250"] == 0
    assert report["old"]["contrast"] > 50
    assert not report.get("notes")


def test_an_old_image_of_another_size_gets_a_note_and_no_figures(tmp_path):
    write_job(tmp_path / "new" / "example7" / "gpu", flat(255), mask=VIEW)
    small = np.full((8, 12, 3), 255, dtype=np.uint8)
    write_job(tmp_path / "old" / "example7" / "gpu", small)
    report = window_figures.measure_runs(tmp_path / "new", tmp_path / "old", ["example7"])["example7"]
    assert report["new"]["share250"] == 1
    assert report["old"] is None
    assert any("size" in note for note in report["notes"])


def test_a_case_the_old_run_lacks_keeps_its_new_figures_and_gets_a_note(tmp_path):
    write_job(tmp_path / "new" / "example7" / "gpu", flat(255), mask=VIEW)
    (tmp_path / "old").mkdir()
    report = window_figures.measure_runs(tmp_path / "new", tmp_path / "old", ["example7"])["example7"]
    assert report["new"]["share250"] == 1
    assert report["old"] is None
    assert any("old run" in note for note in report["notes"])


def test_the_command_line_writes_one_json_line_per_case(tmp_path, capsys):
    for case in ("example7", "bedroom"):
        write_job(tmp_path / "new" / case / "gpu", flat(255), mask=VIEW)
        write_job(tmp_path / "old" / case / "gpu", flat(255))
    assert window_figures.main(["--new", str(tmp_path / "new"), "--old", str(tmp_path / "old"),
                                "--cases", "example7,bedroom"]) == 0
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert [line["case"] for line in lines] == ["example7", "bedroom"]
    assert lines[0]["new"]["viewPixels"] == 96 and lines[0]["old"]["share250"] == 1
