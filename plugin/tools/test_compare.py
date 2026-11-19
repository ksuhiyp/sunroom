# SPDX-License-Identifier: GPL-2.0-or-later
"""compare.py's numbers (UC-31): the EV that matches a GPU image to its SunFlow reference, and the patch ratios.
Run with render-core/.venv/bin/pytest (NumPy and Pillow come from that venv)."""
import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

import compare
from sunroom_render import tone

HEIGHT, WIDTH = 48, 64
EV_TOLERANCE = 0.01


def sunflow_image(seed=31):
    """A SunFlow-like 8-bit image: every channel between 10 and 200, so nothing is black or clipped."""
    return np.random.default_rng(seed).integers(10, 200, size=(HEIGHT, WIDTH, 3), dtype=np.uint8)


def test_UC_31_lin_is_the_srgb_decode():
    decoded = compare.lin(np.array([0, 10, 11, 128, 255], dtype=np.uint8))
    assert decoded[0] == 0 and decoded[-1] == pytest.approx(1.0)
    assert decoded[1] == pytest.approx(10 / 255 / 12.92)  # the linear toe, up to 0.04045
    assert decoded[2] == pytest.approx(((11 / 255 + 0.055) / 1.055) ** 2.4)
    assert decoded[3] == pytest.approx(0.2158605, abs=1e-6)


def test_UC_31_matched_ev_of_an_image_four_times_as_bright_is_minus_two():
    sunflow = sunflow_image()
    assert compare.matched_ev(4 * compare.lin(sunflow), sunflow) == pytest.approx(-2.0, abs=EV_TOLERANCE)
    assert compare.matched_ev(compare.lin(sunflow) / 8, sunflow) == pytest.approx(3.0, abs=EV_TOLERANCE)


def test_UC_31_matched_ev_leaves_clipped_sunflow_pixels_out():
    sunflow = sunflow_image()
    gpu = 4 * compare.lin(sunflow)
    for channel in range(3):  # a pixel is clipped when any one channel reaches 250
        clipped_sunflow = sunflow.copy()
        clipped_sunflow[:10, :16, channel] = 250
        clipped_gpu = gpu.copy()
        clipped_gpu[:10, :16] = 1000.0  # wildly off there: counted, it would move the EV by many stops
        assert compare.matched_ev(clipped_gpu, clipped_sunflow) == pytest.approx(-2.0, abs=EV_TOLERANCE)


def test_UC_31_matched_ev_keeps_a_pixel_at_249_and_drops_one_at_250():
    sunflow = np.full((HEIGHT, WIDTH, 3), 100, dtype=np.uint8)
    gpu = 4 * compare.lin(sunflow)
    sunflow[0, 0] = 249  # kept: it is dim in the GPU image, so the EV moves a little
    gpu[0, 0] = 0.0
    with_249 = compare.matched_ev(gpu, sunflow)
    sunflow[0, 0] = 250  # dropped: the other pixels agree exactly
    assert compare.matched_ev(gpu, sunflow) == pytest.approx(-2.0, abs=1e-9)
    assert with_249 > -2.0


def test_UC_31_matched_ev_of_nothing_to_compare_is_an_error():
    clipped = np.full((HEIGHT, WIDTH, 3), 255, dtype=np.uint8)
    with pytest.raises(ValueError, match="clipped"):
        compare.matched_ev(np.ones((HEIGHT, WIDTH, 3), dtype=np.float32), clipped)
    with pytest.raises(ValueError, match="black"):
        compare.matched_ev(np.zeros((HEIGHT, WIDTH, 3), dtype=np.float32), sunflow_image())
    with pytest.raises(ValueError, match="shape"):
        compare.matched_ev(np.ones((HEIGHT, WIDTH + 1, 3), dtype=np.float32), sunflow_image())


def test_UC_31_patch_ratios_of_identical_images_are_all_one():
    sunflow = sunflow_image()
    ratios = compare.patch_ratios(compare.lin(sunflow), 0.0, sunflow)
    assert len(ratios) == 3 and all(len(row) == 4 for row in ratios)  # grid (4, 3): 4 columns, 3 rows
    assert ratios == [[pytest.approx(1.0)] * 4] * 3
    # the matched EV carries the brightness difference away, so a GPU image 4x as bright at EV -2 is identical too
    assert compare.patch_ratios(4 * compare.lin(sunflow), -2.0, sunflow) == ratios


def test_UC_31_patch_ratios_name_the_cell_that_differs():
    sunflow = sunflow_image()
    gpu = compare.lin(sunflow)
    gpu[HEIGHT // 3 * 2:, WIDTH // 4 * 3:] *= 2  # bottom row, right-most column: twice the SunFlow luminance
    ratios = compare.patch_ratios(gpu, 0.0, sunflow)
    assert ratios[2][3] == pytest.approx(2.0)
    assert [value for row in ratios for value in row].count(pytest.approx(1.0)) == 11
    assert len(compare.patch_ratios(gpu, 0.0, sunflow, grid=(2, 2))) == 2


def test_UC_31_patch_ratios_of_a_black_sunflow_cell_are_not_numbers():
    sunflow = sunflow_image()
    sunflow[:HEIGHT // 3, :WIDTH // 4] = 0
    ratios = compare.patch_ratios(compare.lin(sunflow), 0.0, sunflow)
    assert np.isnan(ratios[0][0])
    assert ratios[0][1] == pytest.approx(1.0)


def test_UC_31_gpu_fixed_is_the_srgb_of_the_clipped_scaled_radiance():
    radiance = np.array([[[0.0, 0.001, 0.2], [0.5, 1.0, 100.0]]], dtype=np.float32)
    fixed = compare.gpu_fixed(radiance, ev=1.0)  # x2: 0, 0.002, 0.4 / 1.0, 2.0, 200.0, the last three clipped to 1
    assert fixed.dtype == np.uint8 and fixed.shape == (1, 2, 3)
    assert fixed[0, 0, 0] == 0
    assert fixed[0, 0, 1] == round(255 * 12.92 * 0.002)  # the linear toe
    assert fixed[0, 0, 2] == round(255 * (1.055 * 0.4 ** (1 / 2.4) - 0.055))  # the power curve
    assert (fixed[0, 1] == 255).all()


def test_UC_31_log_average_luminance_is_the_l_bar_of_the_automatic_exposure():
    """The report's logAverageLuminance is the renderer's own L̄ (tone.log_average_luminance with the repo's tunables),
    so tone.referenceLuminance can be set from it: black pixels count as the luminance floor, not left out."""
    tunables = json.loads(compare.TUNABLES.read_text(encoding="utf-8"))
    floor = tunables["tone"]["luminanceFloor"]
    radiance = np.zeros((2, 2, 3), dtype=np.float32)
    radiance[0, 0] = 0.5  # Rec. 709 weights sum to 1, so a grey pixel's luminance is its value
    radiance[0, 1] = 2.0
    assert compare.log_average_luminance(radiance) == pytest.approx((0.5 * 2.0 * floor * floor) ** 0.25)
    assert compare.log_average_luminance(radiance) == pytest.approx(
        tone.log_average_luminance(radiance, tunables), rel=1e-9)
    assert compare.log_average_luminance(np.zeros((2, 2, 3), dtype=np.float32)) == pytest.approx(floor)


# ---- the report, from fake renders ----

def write_package(folder: Path, name: str = "scene") -> Path:
    folder.mkdir(parents=True)
    (folder / f"{name}.glb").write_bytes(b"glTF")
    path = folder / f"{name}.sh3d_render.json"
    path.write_text(json.dumps({"gltf": {"uri": f"{name}.glb"}}), encoding="utf-8")
    return path


def test_UC_31_case_json_is_read_and_its_windows_paths_converted(tmp_path):
    case = tmp_path / "c1"
    write_package(case, "c1")
    (case / "case.json").write_text(json.dumps({
        "id": "c1", "variant": "day", "ceiling": "on", "width": 64, "height": 48, "lens": "pinhole",
        "homeSha256": "ab", "sunflowPng": r"C:\Users\x\sf.png", "sunflowJson": r"C:\Users\x\sf.json"}), encoding="utf-8")
    cases = compare.read_cases(tmp_path, convert=lambda windows: Path("/mnt/c") / windows[3:].replace("\\", "/"))
    assert [c.id for c in cases] == ["c1"]
    assert cases[0].sunflow_png == Path("/mnt/c/Users/x/sf.png")
    assert cases[0].package == case / "c1.sh3d_render.json"
    assert compare.read_cases(tmp_path, ids=["nope"], convert=str) == []


def test_UC_31_a_case_with_a_missing_reference_is_reported_not_fatal(tmp_path):
    report = compare.compare_case(
        compare.Case("c1", tmp_path / "missing" / "c1.sh3d_render.json", tmp_path / "no.png", {}),
        tmp_path / "run", render=lambda package, folder: pytest.fail("rendered without a reference"))
    assert report["matchedEV"] is None and report["patchRatios"] is None
    assert "SunFlow reference" in report["notes"][0]


def test_UC_31_compare_case_writes_the_three_images_and_the_numbers(tmp_path):
    sunflow = sunflow_image()
    Image.fromarray(sunflow).save(tmp_path / "sf.png")
    package = write_package(tmp_path / "in" / "c1", "c1")
    radiance = np.ascontiguousarray(4 * compare.lin(sunflow), dtype=np.float32)

    def render(source: Path, folder: Path) -> dict:  # what the renderer leaves in the job folder
        assert source == package and folder == tmp_path / "run" / "c1" / "gpu"
        from sunroom_render.linear_image import LinearImage
        LinearImage(radiance, None, None, "auto").save(folder / "final.npz")
        Image.fromarray(np.full((HEIGHT, WIDTH, 3), 7, dtype=np.uint8)).save(folder / "final.png")
        return {"times": {"render_s": 12.5}, "notes": ["a note"]}

    report = compare.compare_case(compare.Case("c1", package, tmp_path / "sf.png", {}), tmp_path / "run",
                                  render=render)
    folder = tmp_path / "run" / "c1"
    assert report["matchedEV"] == pytest.approx(-2.0, abs=EV_TOLERANCE)
    assert report["render_s"] == 12.5 and report["notes"] == ["a note"]
    assert report["logAverageLuminance"] == pytest.approx(compare.log_average_luminance(radiance))
    assert len(report["patchRatios"]) == 3 and report["patchRatios"][0][0] == pytest.approx(1.0, abs=0.01)
    assert np.array_equal(np.asarray(Image.open(folder / "sunflow.png")), sunflow)
    assert (np.asarray(Image.open(folder / "gpu-auto.png")) == 7).all()
    fixed = np.asarray(Image.open(folder / "gpu-fixed.png"))
    assert fixed.shape == sunflow.shape and abs(int(fixed.astype(int).mean()) - int(sunflow.astype(int).mean())) <= 3


def test_UC_31_a_job_without_final_npz_says_the_renderer_is_too_old(tmp_path):
    Image.fromarray(sunflow_image()).save(tmp_path / "sf.png")
    package = write_package(tmp_path / "in" / "c1", "c1")

    def old_renderer(source: Path, folder: Path) -> dict:  # a renderer from before UC-31: final.png and no final.npz
        Image.fromarray(np.full((HEIGHT, WIDTH, 3), 7, dtype=np.uint8)).save(folder / "final.png")
        return {"times": {"render_s": 1.0}, "notes": []}

    report = compare.compare_case(compare.Case("c1", package, tmp_path / "sf.png", {}), tmp_path / "run",
                                  render=old_renderer)
    assert report["matchedEV"] is None
    assert len(report["notes"]) == 1
    assert "too old" in report["notes"][0] and "install_windows.sh" in report["notes"][0]
    assert "FileNotFoundError" not in report["notes"][0]
    assert (tmp_path / "run" / "c1" / "gpu-auto.png").is_file()  # what the job did write is still laid out


def test_UC_31_index_html_lays_the_three_images_side_by_side_with_the_numbers(tmp_path):
    reports = {"c1": {"matchedEV": -1.25, "patchRatios": [[1.0, float("nan")]], "logAverageLuminance": 0.5,
                      "render_s": 30.0, "notes": ["<b>x</b>"]}}
    compare.write_index(tmp_path, reports)
    page = (tmp_path / "index.html").read_text(encoding="utf-8")
    for image in ("c1/sunflow.png", "c1/gpu-fixed.png", "c1/gpu-auto.png"):
        assert f'src="{image}"' in page
    assert page.index("c1/sunflow.png") < page.index("c1/gpu-fixed.png") < page.index("c1/gpu-auto.png")
    assert "-1.25" in page and "&lt;b&gt;x&lt;/b&gt;" in page  # notes are escaped
    compare.write_report(tmp_path, reports, "standard")
    loaded = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"), parse_constant=pytest.fail)  # no NaN
    assert loaded["preset"] == "standard" and loaded["run"] == tmp_path.name
    assert loaded["cases"]["c1"]["patchRatios"] == [[1.0, None]]
