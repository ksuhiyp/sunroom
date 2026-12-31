# SPDX-License-Identifier: GPL-2.0-or-later
"""compare.py's numbers (UC-31): the EV that matches a GPU image to its SunFlow reference, and the patch ratios; the
grain it reports per case (UC-20).
Run with render-core/.venv/bin/pytest (NumPy and Pillow come from that venv)."""
import itertools
import json
import math
import shutil
import statistics
import sys
import warnings
import zipfile
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

import compare
from sunroom_render import tone

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "render-core" / "tools"))
import clean_check  # noqa: E402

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

def gpu_notes(notes):
    """A report's notes but the YafaRay one (a case without a YafaRay reference says so since Plan 3)."""
    return [note for note in notes if not note.startswith("YafaRay")]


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


def test_UC_31_a_case_with_a_missing_reference_is_rendered_and_says_so(tmp_path):
    """Since Plan 8 (BL-006) a case without its SunFlow image is rendered and judged without the SunFlow figures."""
    calls = []
    package = write_package(tmp_path / "in" / "c1", "c1")
    report = compare.compare_case(compare.Case("c1", package, tmp_path / "no.png", {}), tmp_path / "run",
                                  fake_renderer(calls, np.full((HEIGHT, WIDTH, 3), 0.2, dtype=np.float32)))
    assert calls == [("c1", "gpu", "on")]
    assert report["matchedEV"] is None and report["patchRatios"] is None
    assert any(note.startswith("no reference: no sunflow.png") for note in report["notes"])
    assert not compare.case_failed("c1", report)


def test_BL_006_a_case_with_no_sunflow_reference_is_rendered_and_not_failed(tmp_path):
    case = tmp_path / "packages" / "rent-A9"
    write_package(case, "scene")
    (case / "case.json").write_text(json.dumps({
        "id": "rent-A9", "homeSha256": "ab", "sunflowPng": None, "sunflowJson": None,
        "sunflowNote": "no SunFlow reference (sunroom.compare.noSunflow)", "yafarayPng": None,
        "yafarayNote": "YafaRay failed"}), encoding="utf-8")
    [read] = compare.read_cases(tmp_path / "packages", convert=lambda windows: pytest.fail("no path to convert"))
    assert read.sunflow_png is None
    calls = []
    radiance = np.full((HEIGHT, WIDTH, 3), 0.2, dtype=np.float32)
    report = compare.compare_case(read, tmp_path / "run", fake_renderer(calls, radiance))
    assert calls == [("rent-A9", "gpu", "on")]
    assert report["matchedEV"] is None and report["patchRatios"] is None
    assert report["render_s"] == 3.0 and report["logAverageLuminance"] is not None
    assert "no reference: no SunFlow reference (sunroom.compare.noSunflow)" in report["notes"]
    assert not (tmp_path / "run" / "rent-A9" / "sunflow.png").exists()
    assert (tmp_path / "run" / "rent-A9" / "gpu-auto.png").is_file()
    assert not compare.case_failed("rent-A9", report)
    assert compare.missing_references({"rent-A9": report, "c1": {"notes": []}}) == ["rent-A9"]
    failed = compare.compare_case(read, tmp_path / "run2", lambda package, folder: (_ for _ in ()).throw(
        RuntimeError("the renderer ended with error")))
    assert compare.case_failed("rent-A9", failed)  # its GPU render failed
    compare.write_index(tmp_path / "run", {"rent-A9": report})
    assert "no SunFlow reference" in (tmp_path / "run" / "index.html").read_text(encoding="utf-8")


def test_BL_006_the_summary_keeps_a_case_with_no_sunflow_reference(tmp_path):
    run = tmp_path / "run"
    radiance, _ = lit_room()
    write_case(run, "example7", radiance, white_point=warm(), metered=30.0)
    write_case(run, "rent-A9", radiance, white_point=warm(), metered=30.0)
    (run / "rent-A9" / "sunflow.png").unlink()
    summary = compare.look_summary(run, TUNABLES_FOR_LOOK)
    assert "tm5:rent-A9" in summary["checks"] and "cw1:rent-A9" in summary["checks"]
    assert summary["meanDisplayLuminance"]["rent-A9"]["sunflow"] is None
    assert summary["meanDisplayLuminance"]["rent-A9"]["ratio"] is None
    assert summary["meanDisplayLuminance"]["example7"]["ratio"] is not None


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
    assert report["render_s"] == 12.5 and gpu_notes(report["notes"]) == ["a note"]
    assert report["logAverageLuminance"] == pytest.approx(compare.log_average_luminance(radiance))
    assert len(report["patchRatios"]) == 3 and report["patchRatios"][0][0] == pytest.approx(1.0, abs=0.01)
    assert np.array_equal(np.asarray(Image.open(folder / "sunflow.png")), sunflow)
    assert (np.asarray(Image.open(folder / "gpu-auto.png")) == 7).all()
    fixed = np.asarray(Image.open(folder / "gpu-fixed.png"))
    assert fixed.shape == sunflow.shape and abs(int(fixed.astype(int).mean()) - int(sunflow.astype(int).mean())) <= 3


def test_UC_31_the_report_records_the_renderers_samples_times_device_and_wall_time(tmp_path, monkeypatch):
    package = write_package(tmp_path / "in" / "c1", "c1")
    clock = iter([10.0, 14.25])
    monkeypatch.setattr(compare.time, "perf_counter", lambda: next(clock))
    times = {"load_s": 1.0, "render_s": 3.0, "denoise_s": 0.5}

    def render(source: Path, folder: Path) -> dict:
        from sunroom_render.linear_image import LinearImage
        LinearImage(np.full((HEIGHT, WIDTH, 3), 0.2, dtype=np.float32), None, None, "auto").save(folder / "final.npz")
        Image.fromarray(np.full((HEIGHT, WIDTH, 3), 7, dtype=np.uint8)).save(folder / "final.png")
        return {"samples": 128, "times": times, "deviceName": "a GPU", "notes": []}

    report = compare.compare_case(compare.Case("c1", package, tmp_path / "no.png", {}), tmp_path / "run", render)
    assert report["samples"] == 128 and report["times"] == times
    assert report["deviceName"] == "a GPU" and report["wall_s"] == 4.25


def test_UC_31_a_job_without_final_npz_says_the_renderer_is_too_old(tmp_path):
    Image.fromarray(sunflow_image()).save(tmp_path / "sf.png")
    package = write_package(tmp_path / "in" / "c1", "c1")

    def old_renderer(source: Path, folder: Path) -> dict:  # a renderer from before UC-31: final.png and no final.npz
        Image.fromarray(np.full((HEIGHT, WIDTH, 3), 7, dtype=np.uint8)).save(folder / "final.png")
        return {"times": {"render_s": 1.0}, "notes": []}

    report = compare.compare_case(compare.Case("c1", package, tmp_path / "sf.png", {}), tmp_path / "run",
                                  render=old_renderer)
    assert report["matchedEV"] is None
    notes = gpu_notes(report["notes"])
    assert len(notes) == 1
    assert "too old" in notes[0] and "install_windows.sh" in notes[0]
    assert "FileNotFoundError" not in notes[0]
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


# ---- calibration (contract §8, AC-11-3, AC-19-1) ----

ROOM = {"side_cm": 400, "height_cm": 250, "surface": "#1F1F1F"}


def point_light(power, colour, at=(200, 200, 225)):
    return {"type": "point", "power": power, "colour": colour, "centre_cm": list(at)}


def mesh_light(power):
    return {"type": "mesh", "power": power, "diffuse": [1.0, 0.88, 0.72], "materials": ["Lamp"], "at_cm": [200, 200]}


def ceiling_light(area_m2):
    return {"type": "ceiling", "colour": "#D0D0D0", "area_m2": area_m2}


def test_AC_11_3_measure_patches_takes_box_means_and_flags_sunflow_clipping():
    sunflow = np.full((HEIGHT, WIDTH, 3), 100, dtype=np.uint8)
    sunflow[10:14, 20:24] = (200, 120, 60)
    sunflow[30:34, 40:44] = (249, 10, 10)
    sunflow[30, 43] = (10, 250, 10)  # one channel of one pixel at 250: the whole patch is clipped
    radiance = np.zeros((HEIGHT, WIDTH, 3), dtype=np.float32)
    radiance[10:14, 20:24] = (3.0, 2.0, 1.0)
    patches = [{"name": "floor", "box": [20, 10, 4, 4]}, {"name": "wall", "box": [40, 30, 4, 4]}]

    measured = compare.measure_patches(sunflow, radiance, patches)

    floor = measured["floor"]
    assert floor["sunflow"]["rgb"] == pytest.approx(list(compare.lin(np.array([200, 120, 60]))))
    assert floor["sunflow"]["Y"] == pytest.approx(float(compare.luminance(compare.lin(np.array([200, 120, 60])))))
    assert floor["sunflow"]["clipped"] is False
    assert floor["gpu"]["rgb"] == pytest.approx([3.0, 2.0, 1.0])
    assert floor["gpu"]["Y"] == pytest.approx(0.2126 * 3 + 0.7152 * 2 + 0.0722)
    assert measured["wall"]["sunflow"]["clipped"] is True


def test_AC_11_3_colour_factors_are_lin_c_over_c_of_each_light():
    """Expected GPU ratio = SunFlow's x lin(c)/c (ruling): SunFlow scales a light by its colour bytes c (a point
    source's colour, a mesh light's diffuse, the ceiling light's colour / 0xD0), the contract by lin(c)."""
    assert compare.light_colours(point_light(1, "#FFFFFF")) == (pytest.approx([1, 1, 1]), pytest.approx([1, 1, 1]))
    sunflow, contract = compare.light_colours(point_light(1, "#FFC080"))
    assert sunflow == pytest.approx([1, 0xC0 / 255, 0x80 / 255])
    assert contract == pytest.approx(list(compare.lin(np.array([255, 0xC0, 0x80]))))
    sunflow, contract = compare.light_colours(mesh_light(1))
    assert sunflow == pytest.approx([1.0, 0.88, 0.72])
    assert contract == pytest.approx([1.0, ((0.88 + 0.055) / 1.055) ** 2.4, ((0.72 + 0.055) / 1.055) ** 2.4])
    assert compare.light_colours(ceiling_light(16)) == (pytest.approx([1, 1, 1]), pytest.approx([1, 1, 1]))
    warm = compare.luminance_factor([point_light(1, "#FFC080")])
    assert warm == pytest.approx(float(compare.luminance(compare.lin(np.array([255, 0xC0, 0x80])))
                                       / compare.luminance(np.array([1, 0xC0 / 255, 0x80 / 255]))))
    assert compare.luminance_factor([point_light(1, "#FFFFFF")]) == pytest.approx(1.0)


def fake_case(lights, sunflow_y, rgb=(1.0, 1.0, 1.0), clipped=(), room=ROOM):
    """A measured case whose patches have SunFlow luminance `sunflow_y` and the GPU luminance a GPU that follows the
    contract gives (SunFlow's x the lights' luminance factor), both in colour `rgb`; patches where CalibrationScenes
    puts them."""
    factor = compare.luminance_factor(lights)
    scale = float(compare.luminance(np.array(rgb)))
    side = room["side_cm"]
    world = {"floor": [side / 2, side / 2, 0], "wall": [side / 2, side, 125], "floor-point": [130, 270, 0],
             "floor-mesh": [270, 130, 0]}
    patches = {}
    for name, y in sunflow_y.items():
        patches[name] = {"world_cm": world[name],
                         "sunflow": {"rgb": [y * c / scale for c in rgb], "Y": y, "clipped": name in clipped},
                         "gpu": {"rgb": [y * factor * c / scale for c in rgb], "Y": y * factor}}
    return {"lights": lights, "room": room, "patches": patches}


def calibration_run(gpu_mesh_factor=1.0, clipped_mesh=False):
    """Every calibration case, SunFlow following the P² law and the GPU the contract (its mesh lamp off by a factor)."""
    cases = {}
    for power in (0.25, 0.5, 1):
        name = compare.power_name(power)
        for colour, hex_colour in (("white", "#FFFFFF"), ("red", "#FF0000"), ("warm", "#FFC080")):
            rgb = compare.light_colours(point_light(power, hex_colour))[1]
            cases[f"calib-point-{name}-{colour}"] = fake_case(
                [point_light(power, hex_colour)], {"floor": 0.4 * power ** 2, "wall": 0.2 * power ** 2}, rgb=rgb)
        mesh = fake_case([mesh_light(power)], {"floor": 1.6 * power ** 2, "wall": 0.3 * power ** 2},
                         rgb=compare.light_colours(mesh_light(power))[1],
                         clipped=("floor",) if clipped_mesh and power == 1 else ())
        for patch in mesh["patches"].values():
            patch["gpu"]["Y"] *= gpu_mesh_factor
            patch["gpu"]["rgb"] = [value * gpu_mesh_factor for value in patch["gpu"]["rgb"]]
        cases[f"calib-mesh-{name}"] = mesh
    for area in (9, 16, 36):
        room = {"side_cm": round(math.sqrt(area) * 100), "height_cm": 250, "surface": "#1F1F1F"}
        cases[f"calib-ceiling-{area}"] = fake_case([ceiling_light(area)], {"floor": 0.01 * math.sqrt(area),
                                                                           "wall": 0.005 * math.sqrt(area)}, room=room)
    cases["calib-mixed"] = fake_case([point_light(0.5, "#FFE0B8", (130, 270, 225)), mesh_light(0.5)],
                                     {"floor-point": 0.2, "floor-mesh": 0.45, "wall": 0.1})
    return cases


def test_AC_11_3_AC_19_1_a_gpu_that_follows_the_contract_passes_every_row():
    rows = compare.calibration_rows(calibration_run())
    checks = {row["check"] for row in rows}
    for check in ("P² law", "mesh vs point", "mixed: mesh vs point", "ceiling vs point", "√area", "colour vs white",
                  "hue"):
        assert check in checks, check
    for row in rows:
        assert row["within"], row
    p2 = [row for row in rows if row["check"] == "P² law" and row["light"] == "point white" and row["patch"] == "floor"]
    assert [row["pair"] for row in p2] == ["P 1 / 0.5", "P 0.5 / 0.25"]
    assert p2[0]["sunflow"] == pytest.approx(4.0) and p2[0]["expected"] == pytest.approx(4.0)
    mesh = next(row for row in rows if row["check"] == "mesh vs point" and row["pair"] == "P 0.5")
    assert mesh["expected"] == pytest.approx(mesh["sunflow"] * compare.luminance_factor([mesh_light(1)]))


def test_AC_11_3_a_mesh_light_off_by_more_than_10_percent_misses_its_rows():
    rows = compare.calibration_rows(calibration_run(gpu_mesh_factor=0.8))
    missed = {row["check"] for row in rows if row["within"] is False}
    assert missed == {"mesh vs point"}
    mesh = next(row for row in rows if row["check"] == "mesh vs point" and row["patch"] == "wall")
    assert mesh["error"] == pytest.approx(-0.2)


def test_AC_11_3_a_clipped_sunflow_patch_is_left_out_and_said():
    rows = compare.calibration_rows(calibration_run(clipped_mesh=True))
    left_out = [row for row in rows if row["leftOut"]]
    assert left_out and all("calib-mesh-1 floor" in row["leftOut"] for row in left_out)
    assert all(row["error"] is None and row["within"] is None for row in left_out)
    assert {row["check"] for row in left_out} == {"P² law", "mesh vs point"}
    # A hue row compares the GPU with the contract, not with SunFlow: it stays, without SunFlow's clipped chroma
    hue = [row for row in rows if row["check"] == "hue" and row["cases"] == "calib-mesh-1" and row["patch"] == "floor"]
    assert hue and all(row["sunflow"] is None and row["within"] and "clipped" in row["note"] for row in hue)


def test_AC_11_3_hue_rows_compare_the_gpu_chroma_with_the_contracts_linear_colour():
    rows = [row for row in compare.calibration_rows(calibration_run()) if row["check"] == "hue"]
    warm = next(row for row in rows if row["light"] == "point warm" and row["pair"] == "r/g")
    lin_warm = compare.lin(np.array([255, 0xC0, 0x80]))
    assert warm["expected"] == pytest.approx(lin_warm[0] / lin_warm[1])
    assert warm["gpu"] == pytest.approx(lin_warm[0] / lin_warm[1])
    red = [row for row in rows if row["light"] == "point red"]
    assert {row["pair"] for row in red} == {"g/r", "b/r"}  # green is 0: chroma against red
    assert all(row["expected"] == 0 and row["error"] == pytest.approx(0) for row in red)


def test_AC_19_1_the_ceiling_rows_compare_one_light_shape_in_both_engines():
    """The GPU's ceiling light is SunFlow's sphere (look fixes, Task 4): a ceiling row's expected ratio is SunFlow's
    times the colour factor alone, with no light-shape factor, and the table has no Geometry or Equal-flux columns (they
    described Plan 2's polygon light against SunFlow's sphere)."""
    rows = compare.calibration_rows(calibration_run())
    ceiling = [row for row in rows if row["light"].startswith("ceiling")]
    assert {row["check"] for row in ceiling} == {"ceiling vs point", "√area"}
    for row in ceiling:
        assert row["expected"] == pytest.approx(row["sunflow"]) and row["within"], row
        assert not {"geometry", "expectedEqualFlux", "errorEqualFlux"} & set(row), row
    header = compare.calibration_table(rows).splitlines()[0]
    assert "Geometry" not in header and "Equal-flux" not in header
    assert not hasattr(compare, "irradiance_per_watt_ceiling") and not hasattr(compare, "GPU_CEILING_DROP_CM")


def test_AC_11_3_write_calibration_writes_strict_json_and_the_table(tmp_path):
    rows = compare.write_calibration(tmp_path, calibration_run(clipped_mesh=True))
    loaded = json.loads((tmp_path / "calibration.json").read_text(encoding="utf-8"), parse_constant=pytest.fail)
    assert len(loaded["rows"]) == len(rows) and loaded["run"] == tmp_path.name
    assert all(isinstance(row["within"], (bool, type(None))) for row in loaded["rows"])
    assert (tmp_path / "calibration.md").read_text(encoding="utf-8") == compare.calibration_table(rows)


def test_AC_11_3_the_calibration_table_is_markdown_with_one_line_per_row():
    rows = compare.calibration_rows(calibration_run(clipped_mesh=True))
    lines = compare.calibration_table(rows).strip().splitlines()
    assert lines[0].startswith("| Check |") and set(lines[1]) <= set("|- :")
    assert len(lines) == len(rows) + 2
    assert any("left out" in line for line in lines)


def black_patch(case, name, engine):
    patch = case["patches"][name][engine]
    patch["rgb"], patch["Y"] = [0.0, 0.0, 0.0], 0.0


def test_AC_11_3_a_black_patch_fails_its_rows_with_a_note_instead_of_raising():
    cases = calibration_run()
    black_patch(cases["calib-point-0.5-white"], "floor", "gpu")  # the denominator of P² and mesh vs point rows
    black_patch(cases["calib-mesh-0.25"], "wall", "sunflow")
    rows = compare.calibration_rows(cases)

    failed = [row for row in rows if row["within"] is False]
    assert failed and all("black" in row["note"] for row in failed)
    assert {row["check"] for row in failed} == {"P² law", "colour vs white", "mesh vs point", "ceiling vs point",
                                                "hue"}
    hue = [row for row in failed if row["check"] == "hue"]
    assert hue and all(row["cases"] == "calib-point-0.5-white" and row["patch"] == "floor" for row in hue)
    assert all(row["error"] is None for row in failed)
    mesh_wall = next(row for row in rows if row["check"] == "mesh vs point" and row["pair"] == "P 0.25"
                     and row["patch"] == "wall")
    assert mesh_wall["within"] is False and "SunFlow" in mesh_wall["note"]
    compare.calibration_table(rows)  # and the table is still written


def test_AC_11_3_a_case_that_cannot_be_measured_is_a_note_and_the_batch_goes_on(tmp_path):
    folder = tmp_path / "calib-x"
    (folder / "gpu").mkdir(parents=True)
    (folder / compare.PATCHES_FILE).write_text("{not json", encoding="utf-8")
    report = {"notes": []}
    assert compare.measure_case_safely(folder, report) is None
    assert len(report["notes"]) == 1 and "calib-x" in report["notes"][0] and "measure" in report["notes"][0]


# ---- the look summary (Task 11 step 3: AC-31-1, AC-12-3) ----

def srgb8(linear):
    return compare.srgb(np.clip(np.asarray(linear, dtype=np.float64), 0, 1))


def older_notes(notes):
    """The notes other than Plan 3's (a case without measure.npz; a golden day case metered reflected)."""
    return [note for note in notes if "measure.npz" not in note and "metered reflected" not in note]


def write_look_case(run: Path, case: str, gpu: np.ndarray, sunflow: np.ndarray, sun=None, metered=None):
    """A case folder as compare.py lays it out: sunflow.png and gpu/final.npz (tonemap linear, so the GPU's display
    image is the sRGB of the clipped radiance, dithered); with `sun` (True or False) also the package's JSON, which
    holds the sun setting (`environment.sun.enabled`) the look summary reads; `metered` is the npz's incident reading."""
    from sunroom_render.linear_image import LinearImage
    (run / case / "gpu").mkdir(parents=True)
    if sun is not None:
        (run / case / "gpu" / "scene.sh3d_render.json").write_text(
            json.dumps({"environment": {"sun": {"enabled": sun}}}), encoding="utf-8")
    Image.fromarray(sunflow).save(run / case / "sunflow.png")
    radiance = np.ascontiguousarray(gpu, dtype=np.float32)
    LinearImage(radiance, None, None, "linear", metered_luminance=metered).save(run / case / "gpu" / "final.npz")


def look_image(value, boxes=(), inside=None):
    width, height = compare.LOOK_IMAGE_SIZE
    image = np.full((height, width, 3), value, dtype=np.float64)
    for x0, y0, x1, y1 in boxes:
        image[y0:y1, x0:x1] = inside
    return image


METERED = {"example7": 31.0, "modern-flat": 12.0, "tiny-flat-35m2": 55.0, "alps-hotel": 20.0}  # incident readings
# a mean of dithered codes keeps the true value; the oracle's srgb8 rounds to a code, up to half a code off (about
# 0.6 % of the value at these levels)
DITHER_REL = 1e-2


def test_AC_31_1_AC_12_3_the_look_summary_computes_the_tone_sky_and_night_figures(tmp_path):
    run = tmp_path / "run"
    grey = srgb8(look_image(0.2))  # SunFlow: linear 0.2 everywhere but in the sky boxes
    window, sky = compare.LOOK_BOXES["window"], compare.LOOK_BOXES["sky"]
    day_ratios = {"example7": 1.5, "modern-flat": 0.9, "tiny-flat-35m2": 0.4, "alps-hotel": 0.5,
                  "modern-flat-ceiling-off": 1.4}  # GPU over SunFlow outside the sky: median 0.9 (Modern Flat)
    for case, ratio in day_ratios.items():
        gpu, sunflow = look_image(0.2 * ratio), grey
        if case in sky:  # the sky seen through the windows: the GPU at twice SunFlow's linear 0.25
            gpu = look_image(0.2 * ratio, sky[case], 0.5)
            sunflow = srgb8(look_image(0.2, sky[case], 0.25))
        if case == "tiny-flat-35m2":  # 1000 pixels at 255 inside its window box, 500 more outside every box
            x0, y0 = window[case][0][:2]
            gpu[y0 + 100:y0 + 110, x0 + 20:x0 + 120] = 3.0
            gpu[700:705, 900:1000] = 3.0
        write_look_case(run, case, gpu, sunflow, sun=True, metered=METERED.get(case))
    # Example7 at night: its sky a quarter of its lamp-lit wall; Modern Flat's night a third of its day
    night = look_image(0.15, compare.LOOK_BOXES["wall"]["example7-night"], 0.4)
    night[8:100, 200:310] = 0.1  # inside Example7's sky box (200, 8, 310, 100)
    write_look_case(run, "example7-night", night, grey, sun=False)
    write_look_case(run, "modern-flat-night", look_image(0.2 * 0.9 / 3), grey, sun=False)
    # Modern Flat at night with its ceiling light off: a quarter of its day with the ceiling light off
    write_look_case(run, "modern-flat-night-ceiling-off", look_image(0.2 * 1.4 / 4), grey, sun=False)
    write_look_case(run, "rent-A9", look_image(0.05), grey, sun=False)
    # The same night without its sky: the sky box black, the room outside the glazed area 2 % darker
    without = night.copy()
    without[8:100, 200:310] = 0.0
    room = np.ones(without.shape[:2], bool)
    for x0, y0, x1, y1 in window["example7"]:
        room[y0:y1, x0:x1] = False
    without[room] /= 1.02
    write_look_case(tmp_path, "no-sky", without, grey)
    before = sorted(str(path) for path in run.rglob("*"))

    summary = compare.look_summary(run, TUNABLES_FOR_LOOK, no_sky=tmp_path / "no-sky")

    assert sorted(str(path) for path in run.rglob("*")) == before  # it writes nothing in the run folder
    assert "a" not in summary  # band (a), GPU over SunFlow, is gone (spec §5.3, Plan 3)
    assert summary["b"]["modern-flat-night"] == pytest.approx(1 / 3, rel=0.02)
    assert summary["b"]["modern-flat-night-ceiling-off"] == pytest.approx(1 / 4, rel=0.02)
    assert set(summary["b"]) == {"example7-night", "modern-flat-night", "modern-flat-night-ceiling-off"}
    assert summary["c"]["tiny-flat-35m2"]["window"] == pytest.approx(1000 / (1024 * 768))
    assert summary["c"]["tiny-flat-35m2"]["image"] == pytest.approx(1500 / (1024 * 768))
    assert summary["c"]["example7"] == {"window": 0.0, "image": 0.0}
    assert summary["sky"]["tiny-flat-35m2"] == pytest.approx(2.0, rel=0.02)
    assert summary["sky"]["example7"] == pytest.approx(2.0, rel=0.02)
    night_sky = summary["nightSky"]
    shown = [float(compare.luminance(compare.lin(srgb8(np.full(3, value))))) for value in (0.1, 0.4)]
    assert night_sky["sky"] == pytest.approx(shown[0], rel=DITHER_REL)
    assert night_sky["wall"] == pytest.approx(shown[1], rel=DITHER_REL)
    assert night_sky["skyOverWall"] == pytest.approx(shown[0] / shown[1], rel=2 * DITHER_REL)
    assert night_sky["noSky"]["sky"] == 0.0
    assert night_sky["roomMeanIncrease"] == pytest.approx(0.02, rel=1e-3)
    assert summary["meanDisplayLuminance"]["rent-A9"]["ratio"] == pytest.approx(0.25, rel=0.02)
    # L_ref's figure is the median of the day homes' incident readings now (Plan 3), not of their reflected L-bar
    assert summary["referenceLuminance"]["median"] == pytest.approx(statistics.median(METERED.values()))
    assert older_notes(summary["notes"]) == []
    assert compare.look_summary(run, TUNABLES_FOR_LOOK)["nightSky"].get("roomMeanIncrease") is None
    # Every image here is flat, so every case has grain 0 and there is no night over day figure (the day maximum is 0)
    assert set(summary["grain"]) == set(compare.DAY_CASES) | {"example7-night", "modern-flat-night",
                                                             "modern-flat-night-ceiling-off", "rent-A9"}
    assert set(summary["grain"].values()) == {0.0}
    assert summary["nightGrainOverDay"] is None


DOT_PLACES = ((2, 2), (6, 10), (10, 6), (13, 13))  # where a tile's bright dots go: its 14 x 14 interior, 4 x 4 blocks


def dotty_case(run: Path, case: str, per_tile: int, sun: bool) -> np.ndarray:
    """A case of grey 128 with `per_tile` (at most 4) bright dots, 60 levels up, in every 16 x 16 tile, in whole levels
    so the GPU's display image is exactly these 8-bit values (the radiance is their sRGB decode); its grain is
    per_tile / 196. Returns that image."""
    width, height = compare.LOOK_IMAGE_SIZE
    rgb8 = np.full((height, width, 3), 128, dtype=np.uint8)
    for y in range(0, height - 15, 16):
        for x in range(0, width - 15, 16):
            for row, column in DOT_PLACES[:per_tile]:
                rgb8[y + row, x + column] += 60
    write_look_case(run, case, compare.lin(rgb8), srgb8(look_image(0.2)), sun=sun)
    return rgb8


def test_UC_20_the_look_summary_reports_grain_per_case_and_the_night_over_day_figure(tmp_path):
    """`grain` is clean_check.grain of each case's GPU display image; `nightGrainOverDay` is the largest grain of the
    cases whose package has the sun off (rent-A9, a night home outside NIGHT_PAIRS, among them) over the largest of
    the DAY_CASES; a case with the sun on that is not in DAY_CASES counts on neither side."""
    run = tmp_path / "run"
    per_tile = {"example7": 1, "modern-flat": 2, "tiny-flat-35m2": 1, "alps-hotel": 1,
                "modern-flat-ceiling-off": 1,  # the day cases; the grainiest is Modern Flat, 2 dots in 196 pixels
                "example7-night": 3, "modern-flat-night": 3, "rent-A9": 4,  # the nights; rent-A9 the grainiest
                "other-day-home": 4}  # sun on but not a DAY_CASE: left out of the figure
    images = {case: dotty_case(run, case, dots, sun=not case.endswith("night") and case != "rent-A9")
              for case, dots in per_tile.items()}

    summary = compare.look_summary(run, TUNABLES_FOR_LOOK)

    assert set(summary["grain"]) == set(per_tile)
    for case, image in images.items():
        assert summary["grain"][case] == pytest.approx(clean_check.grain(image), abs=1e-12)
        assert summary["grain"][case] == pytest.approx(per_tile[case] / 196, abs=1e-12)
    assert summary["nightGrainOverDay"] == pytest.approx(4 / 2)  # rent-A9's 4 over Modern Flat's 2


def test_UC_20_the_night_over_day_grain_figure_is_null_without_night_cases_or_without_day_cases(tmp_path):
    only_day, only_night, clean_day = tmp_path / "day", tmp_path / "night", tmp_path / "clean-day"
    dotty_case(only_day, "example7", 2, sun=True)
    dotty_case(only_night, "rent-A9", 2, sun=False)
    dotty_case(clean_day, "example7", 0, sun=True)  # a day maximum of 0: no ratio
    dotty_case(clean_day, "rent-A9", 2, sun=False)
    for run, grain_cases in ((only_day, {"example7"}), (only_night, {"rent-A9"}), (clean_day, {"example7", "rent-A9"})):
        summary = compare.look_summary(run, TUNABLES_FOR_LOOK)
        assert set(summary["grain"]) == grain_cases
        assert summary["nightGrainOverDay"] is None


def test_UC_20_a_case_whose_package_cannot_be_read_is_a_note_and_not_a_night_case(tmp_path):
    dotty_case(tmp_path, "example7", 2, sun=True)
    dotty_case(tmp_path, "rent-A9", 2, sun=False)
    (tmp_path / "rent-A9" / "gpu" / "scene.sh3d_render.json").write_text("{not json", encoding="utf-8")
    summary = compare.look_summary(tmp_path, TUNABLES_FOR_LOOK)
    notes = older_notes(summary["notes"])
    assert len(notes) == 1 and notes[0].startswith("rent-A9: cannot read the sun setting")
    assert summary["nightGrainOverDay"] is None and "rent-A9" in summary["grain"]


def test_AC_12_3_the_look_summary_reports_the_pane_noise_of_the_gpu_image_and_of_sunflows(tmp_path):
    """`paneNoise` per case with a sky layer: clean_check.pane_noise of the GPU's display image and of SunFlow's PNG,
    both over the GPU job's sky_mask (the same camera and size), so the two are measured on the same pixels; a case
    without a sky layer (a physical sky, a night, a Plan 2 job) has none."""
    from sunroom_render.linear_image import LinearImage
    width, height = compare.LOOK_IMAGE_SIZE
    run = tmp_path / "run"
    pane = (slice(100, 300), slice(200, 500))
    mask = np.zeros((height, width), dtype=np.float32)
    mask[pane] = 1.0
    colour = np.zeros((height, width, 3), dtype=np.float32)
    colour[pane] = 100 / 255
    colour[150, 300] = 172 / 255  # one pixel 72 levels up in the GPU's pane
    radiance = np.full((height, width, 3), 0.2, dtype=np.float32)
    sunflow = srgb8(look_image(0.2))
    sunflow[pane] = 100
    sunflow[200, 400] = 172  # and one in SunFlow's
    sunflow[210, 400] = 172
    (run / "example7" / "gpu").mkdir(parents=True)
    LinearImage(radiance, None, None, "linear", mask, colour, radiance * mask[..., None]).save(
        run / "example7" / "gpu" / "final.npz")
    Image.fromarray(sunflow).save(run / "example7" / "sunflow.png")
    write_look_case(run, "modern-flat", look_image(0.2), srgb8(look_image(0.2)), sun=True)

    summary = compare.look_summary(run, TUNABLES_FOR_LOOK)

    one = (72 + 8 * 9) / clean_check.pane_region(mask).sum()
    assert set(summary["paneNoise"]) == {"example7"}
    assert summary["paneNoise"]["example7"]["gpu"] == pytest.approx(one, abs=1e-9)
    assert summary["paneNoise"]["example7"]["sunflow"] == pytest.approx(2 * one, abs=1e-9)


def test_AC_31_1_the_look_summary_names_an_image_that_is_not_the_size_its_boxes_refer_to(tmp_path):
    small = np.full((HEIGHT, WIDTH, 3), 0.2)
    write_look_case(tmp_path, "modern-flat", small, srgb8(small))
    summary = compare.look_summary(tmp_path, TUNABLES_FOR_LOOK)
    assert older_notes(summary["notes"]) == [f"modern-flat: {WIDTH} x {HEIGHT}, not the 1024 x 768 the boxes refer to"]
    # band (a) is gone (Plan 3); the GPU over SunFlow ratio stays a comparison figure
    assert summary["meanDisplayLuminance"]["modern-flat"]["ratio"] == pytest.approx(1.0, rel=0.01)

TUNABLES_FOR_LOOK = json.loads(compare.TUNABLES.read_text(encoding="utf-8"))


# ---- Plan 3 Task 8: pass marks from config, EX1, TM5, TM6, CW1, the white point ----

from sunroom_render import colorimetry, white_point  # noqa: E402
from sunroom_render.linear_image import LinearImage  # noqa: E402

SMALL = (48, 64)  # height, width of the synthetic cases that need no look box
CHECKS = TUNABLES_FOR_LOOK["checks"]


def warm(y=1.0):
    rgb = np.array([1.0, 0.7, 0.45])
    return (rgb / (colorimetry.REC709_Y @ rgb) * y).astype(np.float32)


def write_case(run: Path, case: str, radiance, white_point=None, metered=None, auto_ev=0.0, sun=True, layers=None,
               sky_mask=None, tonemap="auto"):
    """A Plan 3 case folder: sunflow.png, gpu/final.npz (with the white point, the reading and a tone record), the
    package's JSON (its sun setting) and, with `layers` (direct, albedo, emission and, from renderer 0.5.0, indirect,
    from 0.10.0 glass), gpu/measure.npz."""
    folder = run / case / "gpu"
    folder.mkdir(parents=True)
    (folder / "scene.sh3d_render.json").write_text(json.dumps({"environment": {"sun": {"enabled": sun}}}),
                                                   encoding="utf-8")
    radiance = np.ascontiguousarray(radiance, dtype=np.float32)
    Image.fromarray(np.full(radiance.shape, 120, dtype=np.uint8)).save(run / case / "sunflow.png")
    sky_colour = None if sky_mask is None else np.ones(radiance.shape, dtype=np.float32)
    record = {"meter": "incident" if metered is not None else "reflected", "autoEV": auto_ev,
              "meteredLuminance": metered}
    LinearImage(radiance, None, None, tonemap, sky_mask, sky_colour, None if sky_mask is None else radiance * 0,
                white_point=white_point, metered_luminance=metered, tone_record=record).save(folder / "final.npz")
    if layers is not None:
        named = dict(zip(("direct", "albedo", "emission", "indirect", "glass"),
                         (np.ascontiguousarray(layer, dtype=np.float32) for layer in layers)))
        with open(folder / "measure.npz", "wb") as file:
            np.savez(file, **named)


def lit_room(shape=SMALL, albedo=(0.5, 0.5, 0.5), light=None, scale=50.0):
    """(radiance, (direct, albedo, emission)) of a room whose every surface is `albedo` under `light`."""
    light = warm() if light is None else light
    a = np.broadcast_to(np.float32(albedo), (*shape, 3)).copy()
    direct = a * light * np.float32(scale)
    return direct * 1.5, (direct, a, np.zeros_like(a))


def tunables_with(**changes):
    out = json.loads(json.dumps(TUNABLES_FOR_LOOK))
    for path, value in changes.items():
        section, key = path.split("__")
        if value is None:
            out[section].pop(key, None)
        else:
            out[section][key] = value
    return out


def test_AC_31_1_band_b_is_marked_against_config(tmp_path):
    for ratio, passes in ((0.30, False), (0.50, True)):
        run = tmp_path / f"run-{ratio}"
        write_look_case(run, "modern-flat", np.full((*SMALL, 3), 0.4), srgb8(np.full((*SMALL, 3), 0.4)), sun=True)
        write_look_case(run, "modern-flat-night", np.full((*SMALL, 3), 0.4 * ratio), srgb8(np.full((*SMALL, 3), 0.4)),
                        sun=False)
        check = compare.look_summary(run, TUNABLES_FOR_LOOK)["checks"]["b:modern-flat-night"]
        assert check["bar"] == [CHECKS["nightOverDayMin"], CHECKS["nightOverDayMax"]]
        assert check["value"] == pytest.approx(ratio, rel=0.03) and check["pass"] is passes


def test_AC_31_1_band_c_is_marked_against_config(tmp_path):
    x0, y0 = compare.LOOK_BOXES["window"]["tiny-flat-35m2"][0][:2]
    for pixels, passes in ((100 * 100, False), (10 * 10, True)):
        run = tmp_path / f"run-{pixels}"
        gpu = look_image(0.2)
        side = int(math.sqrt(pixels))
        gpu[y0:y0 + side, x0:x0 + side] = 3.0
        write_look_case(run, "tiny-flat-35m2", gpu, srgb8(look_image(0.2)), sun=True)
        check = compare.look_summary(run, TUNABLES_FOR_LOOK)["checks"]["c:tiny-flat-35m2"]
        assert check["bar"] == CHECKS["windowClipMax"]
        assert check["value"] == pytest.approx(pixels / (1024 * 768)) and check["pass"] is passes


def test_AC_31_1_band_a_is_gone(tmp_path):
    run = tmp_path / "run"
    write_look_case(run, "room", np.full((*SMALL, 3), 0.4), srgb8(np.full((*SMALL, 3), 0.2)), sun=True)
    summary = compare.look_summary(run, TUNABLES_FOR_LOOK)
    assert "a" not in summary
    assert not [name for name in summary["checks"] if name.startswith("a:") or "sunflow" in name.lower()]
    assert "sunflow" in summary["meanDisplayLuminance"]["room"]  # still shown, as a comparison figure


def test_AC_41_3_ex1_is_the_grey_card_reading_after_exposure(tmp_path):
    run = tmp_path / "run"
    radiance, layers = lit_room()
    write_case(run, "room", radiance, warm(), metered=50.0, auto_ev=-8.0, layers=layers)
    tunables = tunables_with(tone__adaptation=1.0, tone__key=50.0 / 256)  # so the automatic EV is -8
    ex1 = compare.look_summary(run, tunables)["ex1"]["room"]
    assert ex1["cardAfterExposure"] == pytest.approx(50.0 * 2 ** -8)
    assert ex1["stops"] == pytest.approx(math.log2(50.0 * 2 ** -8 / 0.18))


def test_AC_41_3_tm5_is_the_first_percentile_of_display_luma(tmp_path):
    run = tmp_path / "run"
    radiance, layers = lit_room()
    radiance[: SMALL[0] // 4] *= 0.001  # a dark quarter
    write_case(run, "room", radiance, warm(), metered=40.0, layers=layers)
    summary = compare.look_summary(run, TUNABLES_FOR_LOOK)
    rgb = tone.display(LinearImage.load(run / "room" / "gpu" / "final.npz"), 0.0, TUNABLES_FOR_LOOK)[0]
    expected = float(np.percentile(rgb.astype(float) @ compare.LUMA, compare.TM5_PERCENTILE))
    assert summary["tm5"]["room"] == pytest.approx(expected)
    check = summary["checks"]["tm5:room"]
    assert check["bar"] == [CHECKS["blackPercentileMin"], CHECKS["blackPercentileMax"]]
    assert check["pass"] is bool(CHECKS["blackPercentileMin"] <= expected <= CHECKS["blackPercentileMax"])


def test_AC_41_3_tm6_counts_flat_white_outside_lamps_sun_patches_and_windows(tmp_path):
    run = tmp_path / "run"
    height, width = SMALL
    albedo = np.full((height, width, 3), 0.5, dtype=np.float32)
    direct = albedo * 2.0
    emission = np.zeros_like(albedo)
    radiance = np.full((height, width, 3), 0.3, dtype=np.float32)  # linear tonemap: 0.3 is not white
    sky = np.zeros((height, width), dtype=np.float32)
    radiance[0:4] = 5.0
    emission[0:4] = 3.0  # a lamp face: white, not counted
    radiance[4:8] = 5.0
    direct[4:8] = albedo[4:8] * 500  # a sun patch: white, not counted
    radiance[8:12] = 5.0
    sky[8:12] = 1.0  # a window: white, not counted
    radiance[20, :30] = 5.0  # 30 flat-white pixels that count
    write_case(run, "room", radiance, sun=True, layers=(direct, albedo, emission), sky_mask=sky, tonemap="linear")
    summary = compare.look_summary(run, TUNABLES_FOR_LOOK)
    assert summary["tm6"]["room"] == pytest.approx(30 / (height * width))
    check = summary["checks"]["tm6:room"]
    assert check["bar"] == CHECKS["flatWhiteMax"] and check["pass"] is (30 / (height * width) <= CHECKS["flatWhiteMax"])


def test_AC_41_3_cw1_bar_is_one_minus_d_plus_the_slack(tmp_path):
    run = tmp_path / "run"
    radiance, layers = lit_room(albedo=(0.7, 0.7, 0.7), light=warm())
    write_case(run, "room", radiance, warm(), metered=40.0, layers=layers)
    summary = compare.look_summary(run, TUNABLES_FOR_LOOK)
    degree = TUNABLES_FOR_LOOK["tone"]["whiteBalanceDegree"]
    image = LinearImage.load(run / "room" / "gpu" / "final.npz")

    def chroma(tunables):
        rgb = tone.display(image, 0.0, tunables)[0]
        mean = compare.lin(rgb).reshape(-1, 3).mean(axis=0)
        return colorimetry.chroma_hue(colorimetry.lab_from_rgb(mean))[0]

    expected = chroma(TUNABLES_FOR_LOOK) / chroma(tunables_with(tone__whiteBalanceDegree=0.0))
    assert summary["cw1"]["room"] == pytest.approx(expected, rel=1e-6)
    check = summary["checks"]["cw1:room"]
    assert check["bar"] == pytest.approx(1 - degree + CHECKS["neutralChromaSlack"])
    assert check["pass"] is bool(expected <= 1 - degree + CHECKS["neutralChromaSlack"])
    write_case(run, "room-night", radiance, warm(), metered=40.0, sun=False, layers=layers)
    assert "room-night" not in compare.look_summary(run, TUNABLES_FOR_LOOK)["cw1"]  # day cases only


def test_AC_41_3_the_white_point_its_temperature_and_its_sensitivity(tmp_path):
    height, width = SMALL
    albedo = np.full((height, width, 3), 0.6, dtype=np.float32)
    split = np.concatenate([np.broadcast_to(warm(), (height, width // 2, 3)),
                            np.broadcast_to(np.float32([0.8, 0.9, 1.0]), (height, width // 2, 3))], axis=1)
    mask = np.ones((height, width), dtype=bool)
    two = compare.white_point_sensitivity(albedo * split * 30, albedo, mask, TUNABLES_FOR_LOOK)
    assert two["maxDeltaUv"] > 0.01 and two["cctRange_K"] > 0
    one = compare.white_point_sensitivity(albedo * warm() * 30, albedo, mask, TUNABLES_FOR_LOOK)
    assert one["maxDeltaUv"] < 1e-6
    run = tmp_path / "run"
    radiance, layers = lit_room()
    w = white_point.estimate_white(layers[0], layers[1], np.ones(SMALL, bool), TUNABLES_FOR_LOOK)
    write_case(run, "room", radiance, w, metered=40.0, layers=layers)
    figure = compare.look_summary(run, TUNABLES_FOR_LOOK)["whitePoint"]["room"]
    assert figure["rgb"] == pytest.approx(w.tolist())
    assert figure["cct_K"] == pytest.approx(colorimetry.cct(w))
    assert figure["sensitivity"]["maxDeltaUv"] < 1e-6


def test_AC_41_3_the_white_wall_value_is_the_mean_code_of_neutral_bright_albedo(tmp_path):
    run = tmp_path / "run"
    radiance, (direct, albedo, emission) = lit_room(albedo=(0.3, 0.2, 0.1))
    albedo[: SMALL[0] // 2] = 0.8  # the top half: a white wall, 1536 pixels
    radiance = direct * 1.5
    write_case(run, "room", radiance, warm(), metered=40.0, layers=(direct, albedo, emission))
    summary = compare.look_summary(run, TUNABLES_FOR_LOOK)
    rgb = tone.display(LinearImage.load(run / "room" / "gpu" / "final.npz"), 0.0, TUNABLES_FOR_LOOK)[0]
    assert summary["whiteWall"]["room"] == pytest.approx(rgb[: SMALL[0] // 2].astype(float).mean())
    small = tmp_path / "small"
    radiance, (direct, albedo, emission) = lit_room(albedo=(0.3, 0.2, 0.1))
    albedo[:2, :100] = 0.8  # 128 pixels: too few
    write_case(small, "room", direct * 1.5, warm(), metered=40.0, layers=(direct, albedo, emission))
    assert compare.look_summary(small, TUNABLES_FOR_LOOK)["whiteWall"]["room"] is None


def test_AC_41_3_the_colour_chart_is_reported_without_a_pass_mark(tmp_path):
    run = tmp_path / "run"
    radiance, layers = lit_room()
    write_case(run, "room", radiance, warm(), metered=40.0, layers=layers)
    summary = compare.look_summary(run, TUNABLES_FOR_LOOK)
    for curve in ("agx", "neutral"):
        figures = summary["colourChart"][curve]
        assert math.isfinite(figures["meanDeltaE"]) and figures["maxDeltaE"] >= figures["meanDeltaE"] > 0
    assert not [name for name in summary["checks"] if "chart" in name.lower() or "cw7" in name.lower()]


def test_AC_41_3_ex1_and_white_wall_get_bars_once_config_has_them(tmp_path):
    run = tmp_path / "run"
    radiance, (direct, albedo, emission) = lit_room(albedo=(0.8, 0.8, 0.8))
    write_case(run, "room", direct * 1.5, warm(), metered=40.0, layers=(direct, albedo, emission))
    without = compare.look_summary(run, tunables_with(checks__dayCardStopsMax=None, checks__whiteWallMin=None,
                                                      checks__whiteWallMax=None))["checks"]
    assert without["ex1:room"]["bar"] is None and without["ex1:room"]["pass"] is None
    assert without["whiteWall:room"]["bar"] is None and without["whiteWall:room"]["pass"] is None
    with_bars = compare.look_summary(run, tunables_with(checks__dayCardStopsMax=0.01, checks__whiteWallMin=0,
                                                        checks__whiteWallMax=255))
    assert with_bars["checks"]["ex1:room"]["bar"] == 0.01
    assert with_bars["checks"]["ex1:room"]["pass"] is (abs(with_bars["ex1"]["room"]["stops"]) <= 0.01)
    assert with_bars["checks"]["whiteWall:room"] == {"value": with_bars["whiteWall"]["room"], "bar": [0, 255],
                                                         "pass": True}


def test_AC_41_3_a_failed_mark_makes_summary_exit_1(tmp_path, capsys):
    run = tmp_path / "run"
    write_look_case(run, "modern-flat", np.full((*SMALL, 3), 0.4), srgb8(np.full((*SMALL, 3), 0.4)), sun=True)
    write_look_case(run, "modern-flat-night", np.full((*SMALL, 3), 0.04), srgb8(np.full((*SMALL, 3), 0.4)), sun=False)
    assert compare.main(["--summary", str(run)]) == 1
    printed = json.loads(capsys.readouterr().out)
    assert "b:modern-flat-night" in printed["failed"]


def test_UC_41_the_renderer_is_asked_for_the_measure_layers(tmp_path, monkeypatch):
    command = compare.renderer_command("C:\\renderer\\sunroom-render.cmd", "C:\\run\\scene.sh3d_render.json", "standard")
    assert command[-1] == "--measure" and command[:5] == ["cmd.exe", "/c", "call", "C:\\renderer\\sunroom-render.cmd",
                                                         "render"]
    asked = []

    class Stop(Exception):
        pass

    def popen(args, **kwargs):
        asked.append(args)
        raise Stop

    monkeypatch.setattr(compare.subprocess, "Popen", popen)
    monkeypatch.setattr(compare, "windows_path", lambda path: "C:\\run\\scene.sh3d_render.json")
    source = write_package(tmp_path / "source")
    (tmp_path / "out").mkdir()
    with pytest.raises(Stop):
        compare.render_on_windows(source, tmp_path / "out", "C:\\renderer\\sunroom-render.cmd", "standard")
    assert asked == [compare.renderer_command("C:\\renderer\\sunroom-render.cmd", "C:\\run\\scene.sh3d_render.json",
                                              "standard")]


# ---- Plan 3 Task 9: YafaRay as a comparison column ----

def test_UC_41_compare_case_copies_the_yafaray_reference_or_notes_why_not(tmp_path):
    sunflow = sunflow_image()
    Image.fromarray(sunflow).save(tmp_path / "sf.png")
    yafaray = np.full(sunflow.shape, 90, dtype=np.uint8)
    Image.fromarray(yafaray).save(tmp_path / "yf.png")
    radiance = np.ascontiguousarray(4 * compare.lin(sunflow), dtype=np.float32)

    def render(source: Path, folder: Path) -> dict:
        LinearImage(radiance, None, None, "auto").save(folder / "final.npz")
        Image.fromarray(np.full((HEIGHT, WIDTH, 3), 7, dtype=np.uint8)).save(folder / "final.png")
        return {"times": {"render_s": 1.0}, "notes": []}

    case_json = tmp_path / "cases" / "c1" / "case.json"
    write_package(case_json.parent, "c1")
    case_json.write_text(json.dumps({"id": "c1", "sunflowPng": "C:\\sf.png", "yafarayPng": "C:\\yf.png",
                                     "yafarayNote": None}), encoding="utf-8")
    paths = {"C:\\sf.png": tmp_path / "sf.png", "C:\\yf.png": tmp_path / "yf.png"}
    (case,) = compare.read_cases(tmp_path / "cases", convert=paths.__getitem__)
    assert case.yafaray_png == tmp_path / "yf.png"
    report = compare.compare_case(case, tmp_path / "run", render=render)
    assert np.array_equal(np.asarray(Image.open(tmp_path / "run" / "c1" / "yafaray.png")), yafaray)
    assert not [note for note in report["notes"] if note.startswith("YafaRay")]

    case_json.write_text(json.dumps({"id": "c1", "sunflowPng": "C:\\sf.png", "yafarayPng": None,
                                     "yafarayNote": "UnsatisfiedLinkError: no yafarayjni"}), encoding="utf-8")
    (case,) = compare.read_cases(tmp_path / "cases", convert=paths.__getitem__)
    report = compare.compare_case(case, tmp_path / "run2", render=render)
    assert not (tmp_path / "run2" / "c1" / "yafaray.png").exists()
    assert "YafaRay: not available (UnsatisfiedLinkError: no yafarayjni)" in report["notes"]
    assert report["matchedEV"] is not None  # a YafaRay failure never fails the case

    case_json.write_text(json.dumps({"id": "c1", "sunflowPng": "C:\\sf.png"}), encoding="utf-8")  # before Plan 3
    (case,) = compare.read_cases(tmp_path / "cases", convert=paths.__getitem__)
    assert case.yafaray_png is None
    report = compare.compare_case(case, tmp_path / "run3", render=render)
    assert [note for note in report["notes"] if note.startswith("YafaRay: not available")]


def test_UC_41_compare_case_keeps_case_json_and_yafarays_facts_in_the_run_folder(tmp_path):
    case_json = tmp_path / "cases" / "c1" / "case.json"
    write_package(case_json.parent, "c1")
    case_json.write_text(json.dumps({"id": "c1", "export_s": 2.5, "yafarayJson": "C:\\yf.json"}), encoding="utf-8")
    (tmp_path / "yf.json").write_text('{"seconds": 9.0}', encoding="utf-8")
    (case,) = compare.read_cases(tmp_path / "cases", convert={"C:\\yf.json": tmp_path / "yf.json"}.__getitem__)
    assert case.yafaray_json == tmp_path / "yf.json"
    radiance = np.full((HEIGHT, WIDTH, 3), 0.2, dtype=np.float32)
    compare.compare_case(case, tmp_path / "run", fake_renderer([], radiance))
    assert (tmp_path / "run" / "c1" / "case.json").read_bytes() == case_json.read_bytes()
    assert (tmp_path / "run" / "c1" / "yafaray.json").read_bytes() == (tmp_path / "yf.json").read_bytes()

    (tmp_path / "yf.json").unlink()  # named but not there: nothing is copied, nothing fails
    report = compare.compare_case(case, tmp_path / "run2", fake_renderer([], radiance))
    assert not (tmp_path / "run2" / "c1" / "yafaray.json").exists()
    assert not compare.case_failed("c1", report)


def test_AC_41_3_the_white_wall_is_marked_on_day_cases_only(tmp_path):
    """The white wall's bars come from the day cases (Plan 3 Task 14): a night case's wall is darker by design, so it
    gets the figure but no mark."""
    run = tmp_path / "run"
    radiance, layers = lit_room(albedo=(0.8, 0.8, 0.8))
    write_case(run, "room", radiance, warm(), metered=40.0, layers=layers)
    write_case(run, "room-night", radiance * 0.05, warm(), metered=2.0, sun=False, layers=layers)
    summary = compare.look_summary(run, tunables_with(checks__whiteWallMin=0, checks__whiteWallMax=255))
    assert summary["whiteWall"]["room-night"] is not None
    assert "whiteWall:room" in summary["checks"] and "whiteWall:room-night" not in summary["checks"]


# ---- Plan 4 Task 9: glow-off renders, the TH-50 rows, CW1 where W is measured, the wall box, noise marks ----

def test_UC_41_the_renderer_is_asked_for_no_glow_only_when_told(tmp_path, monkeypatch):
    renderer, scene = "C:\\renderer\\sunroom-render.cmd", "C:\\run\\scene.sh3d_render.json"
    assert "--no-glow" not in compare.renderer_command(renderer, scene, "standard")
    assert "--no-glow" not in compare.renderer_command(renderer, scene, "standard", glow="on")
    off = compare.renderer_command(renderer, scene, "standard", glow="off")
    assert off.count("--no-glow") == 1 and "--measure" in off  # the layers are still asked for
    assert off[:len(compare.renderer_command(renderer, scene, "standard"))] == compare.renderer_command(
        renderer, scene, "standard")  # nothing else changes
    asked = []

    class Stop(Exception):
        pass

    def popen(args, **kwargs):
        asked.append(args)
        raise Stop

    monkeypatch.setattr(compare.subprocess, "Popen", popen)
    monkeypatch.setattr(compare, "windows_path", lambda path: scene)
    source = write_package(tmp_path / "source")
    (tmp_path / "out").mkdir()
    for glow in ("on", "off"):
        with pytest.raises(Stop):
            compare.render_on_windows(source, tmp_path / "out", renderer, "standard", glow=glow)
    assert asked == [compare.renderer_command(renderer, scene, "standard", glow="on"),
                     compare.renderer_command(renderer, scene, "standard", glow="off")]


def fake_renderer(calls, radiance, fail_without_glow=False, fail_dark=False):
    """A `render` that records (case, folder name, glow) and leaves what the renderer leaves."""
    def render(source: Path, folder: Path, glow: str = "on") -> dict:
        calls.append((folder.parent.name, folder.name, glow))
        if fail_without_glow and glow == "off" or fail_dark and glow == "dark":
            raise RuntimeError("the renderer ended with error")
        LinearImage(radiance, None, None, "auto").save(folder / "final.npz")
        Image.fromarray(np.full((HEIGHT, WIDTH, 3), 7, dtype=np.uint8)).save(folder / "final.png")
        return {"times": {"render_s": {"on": 3.0, "off": 2.0, "dark": 1.0}[glow]},
                "notes": {"on": [], "off": ["glow off"], "dark": ["glow dark"]}[glow]}
    return render


def test_AC_11_4_lamp_cases_and_lamp_homes_are_rendered_a_second_time_without_the_glow(tmp_path):
    sunflow = sunflow_image()
    Image.fromarray(sunflow).save(tmp_path / "sf.png")
    package = write_package(tmp_path / "in" / "pkg", "pkg")
    radiance = np.ascontiguousarray(4 * compare.lin(sunflow), dtype=np.float32)
    assert compare.LAMP_CASES == ("example7-lamps-night", "example7-lamps-day", "modern-flat-lamps-night",
                                  "alps-hotel-lamps-night", "example7-pendant-day")
    assert compare.LAMP_HOME_PREFIX == "calib-lamp-" and compare.NO_GLOW == "gpu-noglow"
    run = tmp_path / "run"
    calls = []
    ids = [*compare.LAMP_CASES, "calib-lamp-glass", "calib-lamp-bare", "example7", "calib-point-1-white",
           "example7-night"]
    reports = {case_id: compare.compare_case(compare.Case(case_id, package, tmp_path / "sf.png", {}), run,
                                             fake_renderer(calls, radiance)) for case_id in ids}

    lamp = [*compare.LAMP_CASES, "calib-lamp-glass", "calib-lamp-bare"]
    expected = []
    for case_id in ids:
        expected.append((case_id, "gpu", "on"))
        if case_id in lamp:
            expected.append((case_id, "gpu-noglow", "off"))
    assert calls == expected  # in this order: glow on first, glow off after, only for lamps
    for case_id in lamp:
        assert (run / case_id / "gpu-noglow" / "final.npz").is_file()
        assert reports[case_id]["render_s"] == 3.0  # the report's figures are the glow-on render's
        assert reports[case_id]["noGlow"] == {"render_s": 2.0}
    for case_id in set(ids) - set(lamp):
        assert not (run / case_id / "gpu-noglow").exists() and reports[case_id].get("noGlow") is None
    # a glow-off render that fails is a note: the glow-on comparison stands
    failing = compare.compare_case(compare.Case("example7-lamps-day", package, tmp_path / "sf.png", {}),
                                   tmp_path / "run2", fake_renderer([], radiance, fail_without_glow=True))
    assert failing["matchedEV"] is not None and failing["noGlow"] is None
    assert any("glow" in note and "RuntimeError" in note and "counts as failed" in note for note in failing["notes"])
    assert compare.case_failed("example7-lamps-day", failing)  # no baseline for the lamp checks: the exit code is 1
    assert not compare.case_failed("example7-lamps-day", reports["example7-lamps-day"])
    assert not compare.case_failed("example7", reports["example7"])  # a plain case never has a glow-off render
    assert compare.case_failed("example7", {**reports["example7"], "matchedEV": None})


def fake_lamp_home(layers=None, **ys):
    """A measured lamp home: patch name -> the GPU's (denoised) luminance (the SunFlow side is not used by the lamp
    rows). `layers`, patch name -> the patch median of measure.npz's direct + indirect luminance, as `measure_case`
    records it (`patch["layers"]`); without it the home has no measure.npz, as in an old run."""
    home = {"lights": [{"kind": "lamp", "catalogId": "x", "class": "inside glass", "power": 1, "colours": ["#FFFFFF"],
                        "centre_cm": [200, 200, 100]}], "room": ROOM,
            "patches": {name: {"world_cm": [0, 0, 0], "sunflow": {"rgb": [y] * 3, "Y": y, "clipped": False},
                               "gpu": {"rgb": [y] * 3, "Y": y}} for name, y in ys.items()}}
    for name, patch in home["patches"].items():
        patch["layers"] = {"Y": layers[name]} if layers and name in layers else None
    return home


LAMP_BAR = CHECKS["lampLightChangeMax"]
LAMP_ROW_KEYS = {"home", "patch", "on", "off", "ratio", "within", "leftOut", "measuredBy", "denoisedRatio", "note"}


def lamp_measurements():
    """Glow-off luminances as the Task 11 probe measured them (ceiling, wall); the glow-on side changes the light by
    +60 % of the bar, -160 % of it, and a dim patch by far more (it is left out)."""
    off = {"calib-lamp-glass-opaque": fake_lamp_home(ceiling=0.2707, wall=0.0168),
           "calib-lamp-shade": fake_lamp_home(ceiling=0.3191, wall=0.0201),
           "calib-lamp-bare": fake_lamp_home(ceiling=0.0296, wall=0.0004)}  # the wall: 1.4 % of the ceiling
    on = {"calib-lamp-glass-opaque": fake_lamp_home(ceiling=0.2707 * (1 + 0.6 * LAMP_BAR),
                                                    wall=0.0168 * (1 - 1.6 * LAMP_BAR)),
          "calib-lamp-shade": fake_lamp_home(ceiling=0.3191 * (1 - 0.6 * LAMP_BAR), wall=0.0201 * (1 + 1.6 * LAMP_BAR)),
          "calib-lamp-bare": fake_lamp_home(ceiling=0.0296, wall=0.0004 * 3)}
    return on, off


def test_AC_11_4_TH_50_lamp_rows_compare_glow_on_with_glow_off_per_patch():
    assert compare.LAMP_PATCH_MIN_SHARE == 0.05
    on, off = lamp_measurements()
    rows = compare.lamp_rows(on, off)
    by = {(row["home"], row["patch"]): row for row in rows}
    assert set(by) == {(home, patch) for home in off for patch in ("ceiling", "wall")}
    assert all(set(row) == LAMP_ROW_KEYS for row in rows)
    row = by["calib-lamp-glass-opaque", "ceiling"]
    assert (row["on"], row["off"]) == (on["calib-lamp-glass-opaque"]["patches"]["ceiling"]["gpu"]["Y"], 0.2707)
    assert row["ratio"] == pytest.approx(1 + 0.6 * LAMP_BAR) and row["within"] is True and row["leftOut"] == ""
    assert by["calib-lamp-glass-opaque", "wall"]["ratio"] == pytest.approx(1 - 1.6 * LAMP_BAR)
    assert by["calib-lamp-glass-opaque", "wall"]["within"] is False  # the wall is 6.2 % of the ceiling: counted
    assert by["calib-lamp-shade", "ceiling"]["within"] is True and by["calib-lamp-shade", "wall"]["within"] is False
    dim = by["calib-lamp-bare", "wall"]  # 1.4 % of the brightest patch with the glow off: below the 5 % share
    assert dim["within"] is None and "left out" in dim["leftOut"] and "5 %" in dim["leftOut"]
    assert dim["ratio"] == pytest.approx(3.0)  # still reported, never marked
    assert by["calib-lamp-bare", "ceiling"]["within"] is True
    # the bar is the config's: a tighter one fails the +60 % row
    tight = compare.lamp_rows(on, off, tunables_with(checks__lampLightChangeMax=0.5 * LAMP_BAR))
    assert {(row["home"], row["patch"]): row["within"] for row in tight}["calib-lamp-glass-opaque", "ceiling"] is False
    # a patch only one render measured gives no row; a home with a glow-on render only gives none
    on["calib-lamp-extra"] = fake_lamp_home(ceiling=1.0)
    del off["calib-lamp-shade"]["patches"]["wall"]
    assert {(row["home"], row["patch"]) for row in compare.lamp_rows(on, off)} == {
        (home, patch) for home in off for patch in ("ceiling", "wall") if (home, patch) != ("calib-lamp-shade", "wall")}


def test_AC_11_4_TH_50_a_home_with_no_light_on_any_patch_is_left_out_and_a_dark_glow_on_fails():
    rows = compare.lamp_rows({"calib-lamp-glass": fake_lamp_home(floor=0.0, wall=0.0)},
                             {"calib-lamp-glass": fake_lamp_home(floor=0.0, wall=0.0)})
    assert [row["within"] for row in rows] == [None, None] and all(row["leftOut"] for row in rows)
    assert all(row["ratio"] is None for row in rows)
    rows = compare.lamp_rows({"calib-lamp-glass": fake_lamp_home(floor=0.0, wall=0.001)},
                             {"calib-lamp-glass": fake_lamp_home(floor=0.1, wall=0.002)})
    assert {row["patch"]: row["within"] for row in rows} == {"floor": False, "wall": None}  # on is black: a miss


def write_lamp_home_folder(run: Path, home: str, off: dict, on: dict, measure=None):
    """A lamp home as `--calibration` leaves it: patches.json, sunflow.png, gpu/ and gpu-noglow/ (final.npz). `measure`,
    {"on": (direct, indirect), "off": (direct, indirect)} of {patch: value} (a value, or a callable that fills the
    patch's (h, w) box of the layer), adds each render's measure.npz, whose layers are 0.001 outside the patches."""
    folder = run / home
    boxes = {name: [8 + 12 * index, 8, 4, 4] for index, name in enumerate(off)}
    (folder / "gpu").mkdir(parents=True)
    (folder / compare.NO_GLOW).mkdir()
    (folder / compare.PATCHES_FILE).write_text(json.dumps({
        "lights": fake_lamp_home()["lights"], "room": ROOM,
        "patches": [{"name": name, "box": box, "world_cm": [0, 0, 0], "lamp": True} for name, box in boxes.items()]}),
        encoding="utf-8")
    Image.fromarray(np.full((HEIGHT, WIDTH, 3), 90, dtype=np.uint8)).save(folder / "sunflow.png")
    for subfolder, values in (("gpu", on), (compare.NO_GLOW, off)):
        radiance = np.full((HEIGHT, WIDTH, 3), 0.001, dtype=np.float32)
        for name, (x, y, width, height) in boxes.items():
            radiance[y:y + height, x:x + width] = values[name]
        LinearImage(radiance, None, None, "auto").save(folder / subfolder / "final.npz")
        if measure:
            layers = {}
            for layer, given in zip(("direct", "indirect"), measure["on" if subfolder == "gpu" else "off"]):
                values = np.full((HEIGHT, WIDTH, 3), 0.001, dtype=np.float32)
                for name, (x, y, width, height) in boxes.items():
                    if callable(given[name]):
                        given[name](values[y:y + height, x:x + width])
                    else:
                        values[y:y + height, x:x + width] = given[name]
                layers[layer] = values
            np.savez(folder / subfolder / compare.MEASURE, albedo=np.ones((HEIGHT, WIDTH, 3), dtype=np.float32),
                     emission=np.zeros((HEIGHT, WIDTH, 3), dtype=np.float32), **layers)


def test_AC_11_4_the_calibration_keeps_lamp_rows_apart_from_the_sunflow_rows(tmp_path, capsys):
    cases = calibration_run()
    plain = compare.calibration_rows(cases)
    on, off = lamp_measurements()
    both = compare.calibration_rows({**cases, **on})  # lamp homes among the others: skipped, no KeyError
    assert both == plain and not any(row.get("home") for row in both)
    lamp = compare.lamp_rows(on, off)
    rows = compare.write_calibration(tmp_path, {**cases, **on}, off)
    assert rows == plain
    loaded = json.loads((tmp_path / "calibration.json").read_text(encoding="utf-8"), parse_constant=pytest.fail)
    assert len(loaded["rows"]) == len(plain) and len(loaded["lampRows"]) == len(lamp)
    assert all(set(row) == LAMP_ROW_KEYS for row in loaded["lampRows"])
    table = (tmp_path / "calibration.md").read_text(encoding="utf-8")
    assert table.startswith(compare.calibration_table(rows))  # the SunFlow table is unchanged...
    lamp_section = table[len(compare.calibration_table(rows)):]
    assert "calib-lamp-shade" in lamp_section and "left out" in lamp_section  # ...the lamp table follows it
    summary = compare._calibration_summary(tmp_path, rows, lamp)
    assert summary["lampMissed"] == [f"{row['home']} {row['patch']}: {(row['ratio'] - 1) * 100:+.1f} %"
                                     for row in lamp if row["within"] is False]
    assert len(summary["lampMissed"]) == 2 and len(summary["lampLeftOut"]) == 1
    assert summary["lampPatches"] == {
        "calib-lamp-glass-opaque": {"measured": ["ceiling", "wall"], "leftOut": []},
        "calib-lamp-shade": {"measured": ["ceiling", "wall"], "leftOut": []},
        "calib-lamp-bare": {"measured": ["ceiling"], "leftOut": ["wall"]}}
    assert summary["rows"] == len(plain) and "lampMissed" in json.loads(json.dumps(summary))
    # without lamp homes the summary and the tables are as before
    assert "lampMissed" not in compare._calibration_summary(tmp_path, rows)
    (tmp_path / "x").mkdir()
    compare.write_calibration(tmp_path / "x", cases)
    assert (tmp_path / "x" / "calibration.md").read_text(encoding="utf-8") == compare.calibration_table(plain)

    # --calibration --from RUN measures the lamp homes from both folders and does not crash
    run = tmp_path / "run"
    write_lamp_home_folder(run, "calib-lamp-glass", {"floor": 0.2, "wall": 0.1}, {"floor": 0.2 * 1.02, "wall": 0.1 * 1.2})
    write_lamp_home_folder(run, "calib-lamp-shade", {"ceiling": 0.3, "wall": 0.0}, {"ceiling": 0.3, "wall": 0.0})
    assert compare.main(["--calibration", "--from", str(run)]) == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["rows"] == 0 and printed["notes"] == []
    assert printed["lampMissed"] == [f"calib-lamp-glass wall: +20.0 %"]
    assert printed["lampPatches"]["calib-lamp-glass"] == {"measured": ["floor", "wall"], "leftOut": []}
    assert printed["lampPatches"]["calib-lamp-shade"] == {"measured": ["ceiling"], "leftOut": ["wall"]}
    saved = json.loads((run / "calibration.json").read_text(encoding="utf-8"))
    assert {row["home"] for row in saved["lampRows"]} == {"calib-lamp-glass", "calib-lamp-shade"}
    # a lamp home with no glow-off render is a note (and exit 1), never an exception
    write_lamp_home_folder(tmp_path / "run3", "calib-lamp-bare", {"ceiling": 0.3}, {"ceiling": 0.3})
    shutil.rmtree(tmp_path / "run3" / "calib-lamp-bare" / compare.NO_GLOW)
    assert compare.main(["--calibration", "--from", str(tmp_path / "run3")]) == 1
    assert "calib-lamp-bare" in json.loads(capsys.readouterr().out)["notes"][0]


def test_AC_31_5_cw1_is_measured_on_the_pixels_w_is_measured_on(tmp_path):
    """Grey walls (albedo 0.25, neutral) lit only by the sky's bounce, and a sunlit coloured floor that gives the direct
    light: the old region, neutral pixels of albedo 0.3 or more among the brightest direct, is empty (null). W counts
    the walls now (total light, `white_point.meter`), so CW1 reads them, and passes the bar at that W. The near-neutral
    filter, which keeps the coloured floor out of W_t, is passed in with the value it was fitted to
    (`tone.neutralAlbedoRatioMax` 1.1, the lit floor and the least share too): the reviewed defaults switch all three off
    (BL-135)."""
    height, width = SMALL
    fitted = tunables_with(tone__neutralAlbedoRatioMax=1.1, tone__directLightFloor=0.001, tone__meterMinShare=0.01)
    sun = colorimetry.white_at(4658, 0.0015).astype(np.float32)
    sky = colorimetry.white_at(4865, 0.0001).astype(np.float32)
    albedo = np.full((height, width, 3), 0.25, dtype=np.float32)
    direct = np.zeros_like(albedo)
    indirect = albedo * sky * np.float32(10.0)
    albedo[:10, :20] = (0.6, 0.4, 0.2)  # the floor, in the sun: not neutral
    direct[:10, :20] = albedo[:10, :20] * sun * np.float32(60.0)
    indirect[:10, :20] = 0.0
    emission = np.zeros_like(albedo)
    radiance = direct + indirect
    metering = white_point.meter(direct, albedo, emission, radiance, None, None, fitted, indirect=indirect,
                                 daylight=True)
    assert colorimetry.cct_duv(metering.white)[0] > colorimetry.cct_duv(metering.white_direct)[0]  # the bounce moved W
    run = tmp_path / "run"
    write_case(run, "room", radiance, metering.white, metered=metering.luminance,
               layers=(direct, albedo, emission, indirect))

    summary = compare.look_summary(run, fitted)

    region = white_point.total_light_region(direct, indirect, albedo, emission, None, None, fitted)
    assert region.sum() > 0.8 * region.size and not region[:10, :20].any()  # the walls, not the floor
    image = LinearImage.load(run / "room" / "gpu" / "final.npz")
    plain = tunables_with(tone__whiteBalanceDegree=0.0)

    def chroma(tunables):
        mean = compare.lin(tone.display(image, 0.0, tunables)[0])[region].mean(axis=0)
        return colorimetry.chroma_hue(colorimetry.lab_from_rgb(mean))[0]

    assert chroma(plain) >= compare.CW1_CHROMA_MIN
    assert summary["cw1"]["room"] == pytest.approx(chroma(fitted) / chroma(plain), rel=1e-6)
    mark = summary["checks"]["cw1:room"]
    degree = fitted["tone"]["whiteBalanceDegree"]
    assert mark["bar"] == pytest.approx(1 - degree + CHECKS["neutralChromaSlack"]) and mark["pass"] is True
    assert not [note for note in summary["notes"] if "indirect" in note]  # the layer is there: no note
    assert "CW1_ALBEDO_Y_MIN" not in dir(compare)  # the albedo cut went with the old region


def test_AC_31_5_a_measure_npz_without_indirect_gives_the_direct_white_and_a_note(tmp_path):
    """Review Focus 3: an older measure.npz (renderer 0.4.0, no `indirect`) gives the tools the direct-light W, as
    white_point.meter measures it without the layer, a CW1 over the direct-light region and a note that says so."""
    sun = colorimetry.white_at(4658, 0.0015).astype(np.float32)
    radiance, (direct, albedo, emission) = lit_room(albedo=(0.7, 0.7, 0.7), light=sun)
    old, new = tmp_path / "old", tmp_path / "new"
    write_case(old, "room", radiance, warm(), metered=40.0, layers=(direct, albedo, emission))
    indirect = albedo * colorimetry.white_at(6500, 0.0015).astype(np.float32) * np.float32(80.0)  # a sky, cooler
    write_case(new, "room", radiance, warm(), metered=40.0, layers=(direct, albedo, emission, indirect))

    summary = compare.look_summary(old, TUNABLES_FOR_LOOK)
    newer = compare.look_summary(new, TUNABLES_FOR_LOOK)

    measured = summary["whitePoint"]["room"]["measured"]
    mask = white_point.light_mask(direct, albedo, emission, None, None, TUNABLES_FOR_LOOK)
    w_d = white_point.estimate_white(direct, albedo, mask, TUNABLES_FOR_LOOK)
    assert measured["indirect"] is False
    assert measured["rgb"] == pytest.approx(w_d.tolist()) and measured["direct"]["rgb"] == pytest.approx(w_d.tolist())
    assert measured["cct_K"] == pytest.approx(colorimetry.cct_duv(w_d)[0])  # Krystek's, as the renderer's rule
    assert measured["duv"] == pytest.approx(colorimetry.cct_duv(w_d)[1])
    notes = [note for note in summary["notes"] if "indirect" in note]
    assert len(notes) == 1 and notes[0].startswith("room:") and "direct" in notes[0]
    # the CW1 region is then the direct-light one: the lit near-neutral pixels
    region = white_point.total_light_region(direct, np.zeros_like(direct), albedo, emission, None, None,
                                            TUNABLES_FOR_LOOK)
    assert region.all()
    image = LinearImage.load(old / "room" / "gpu" / "final.npz")

    def chroma(tunables):
        mean = compare.lin(tone.display(image, 0.0, tunables)[0])[region].mean(axis=0)
        return colorimetry.chroma_hue(colorimetry.lab_from_rgb(mean))[0]

    assert summary["cw1"]["room"] == pytest.approx(chroma(TUNABLES_FOR_LOOK) / chroma(tunables_with(
        tone__whiteBalanceDegree=0.0)), rel=1e-6)
    # with the layer: W is the total light's (never cooler than the sun's cap), no note
    assert newer["whitePoint"]["room"]["measured"]["indirect"] is True
    assert newer["whitePoint"]["room"]["measured"]["cct_K"] > measured["cct_K"]
    assert newer["whitePoint"]["room"]["measured"]["direct"]["rgb"] == pytest.approx(w_d.tolist())
    assert not [note for note in newer["notes"] if "indirect" in note]
    # a night case never uses the layer, so its old file is no cause for a note
    write_case(old, "room-night", radiance, warm(), metered=2.0, sun=False, layers=(direct, albedo, emission))
    again = compare.look_summary(old, TUNABLES_FOR_LOOK)
    assert [note for note in again["notes"] if "indirect" in note] == notes
    night = again["whitePoint"]["room-night"]["measured"]
    assert night["rgb"] == pytest.approx(w_d.tolist()) and night["indirect"] is False


def wall_box_image(b_star_sign, size=compare.LOOK_IMAGE_SIZE):
    """A linear image of a grey room whose wall box (x 380-560, y 10-150) is neutral or bluish."""
    width, height = size
    image = np.full((height, width, 3), 0.3)
    x0, y0, x1, y1 = compare.LOOK_BOXES["wallBox"]["example7"][0]
    image[y0:y1, x0:x1] = (0.45, 0.5, 0.5) if b_star_sign == 0 else (0.4, 0.5, 0.75)
    return image


def test_UC_41_the_twilight_case_is_measured_in_the_wall_box_after_dusk():
    """Plan 6 spec 6.8: `example7-twilight` is judged in the box the dusk case is (Example7's white wall)."""
    assert "example7-twilight" in compare.LOOK_BOXES["wallBox"]
    assert compare.LOOK_BOXES["wallBox"]["example7-twilight"] == compare.LOOK_BOXES["wallBox"]["example7-dusk"]


def test_AC_31_5_TH_51_the_wall_box_b_star_is_marked(tmp_path):
    assert compare.LOOK_BOXES["wallBox"] == {case: ((380, 10, 560, 150),) for case in
                                             ("example7", "example7-low-sun", "example7-dusk", "example7-twilight")}
    run = tmp_path / "run"
    grey = srgb8(look_image(0.2))
    write_look_case(run, "example7", wall_box_image(0), grey, sun=True)  # a neutral wall
    write_look_case(run, "example7-dusk", wall_box_image(1), grey, sun=True)  # a bluish wall
    write_look_case(run, "example7-low-sun", wall_box_image(0), grey, sun=True)
    write_look_case(run, "example7-twilight", wall_box_image(1), grey, sun=True)  # Plan 6: marked like the dusk case
    write_look_case(run, "modern-flat", wall_box_image(1), grey, sun=True)  # no wall box for this home

    summary = compare.look_summary(run, TUNABLES_FOR_LOOK)

    def b_star(case):
        rgb = tone.display(LinearImage.load(run / case / "gpu" / "final.npz"), 0.0, TUNABLES_FOR_LOOK)[0]
        mean = compare.lin(rgb[10:150, 380:560]).reshape(-1, 3).mean(axis=0)
        return float(colorimetry.lab_from_rgb(mean)[2])

    minimum = CHECKS["wallBoxBStarMin"]
    assert set(summary["wallBox"]) == {"example7", "example7-dusk", "example7-low-sun", "example7-twilight"}
    assert b_star("example7-dusk") < minimum <= b_star("example7")  # the images tell the two apart
    for case in summary["wallBox"]:
        assert summary["wallBox"][case] == pytest.approx(b_star(case), abs=1e-6)
        mark = summary["checks"][f"wallB:{case}"]
        assert mark["value"] == pytest.approx(b_star(case), abs=1e-6)
        assert mark["bar"] == {"min": minimum}  # one-sided: no infinity to print as null
        assert mark["pass"] is bool(b_star(case) >= minimum)
    assert "wallB:modern-flat" not in summary["checks"]
    assert {"wallB:example7-dusk", "wallB:example7-twilight"} <= set(summary["failed"])
    assert "wallB:example7" not in summary["failed"]
    printed = json.dumps(compare._json_safe(summary["checks"]["wallB:example7"]))
    assert "null" not in printed and "Infinity" not in printed
    rgb8 = srgb8(wall_box_image(1))
    boxes = compare.LOOK_BOXES["wallBox"]["example7"]
    assert compare.wall_box_b_star(rgb8, boxes) == pytest.approx(
        colorimetry.lab_from_rgb(compare.lin(rgb8[10:150, 380:560]).reshape(-1, 3).mean(axis=0))[2])
    # an image too small for the box has no b*, and no mark either way (the notes say its size)
    small = tmp_path / "small"
    write_look_case(small, "example7", np.full((*SMALL, 3), 0.3), srgb8(np.full((*SMALL, 3), 0.3)), sun=True)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # the home's other boxes are empty at this size too
        tiny = compare.look_summary(small, TUNABLES_FOR_LOOK)
    assert tiny["wallBox"]["example7"] is None and tiny["checks"]["wallB:example7"]["pass"] is None
    assert "wallB:example7" not in tiny["failed"]
    # the bar is a one-sided form of _mark, a minimum, a maximum or both
    assert compare._mark(-7.0, {"min": -8})["pass"] is True and compare._mark(-9.0, {"min": -8})["pass"] is False
    assert compare._mark(3.0, {"max": 2})["pass"] is False and compare._mark(1.0, {"max": 2})["pass"] is True
    assert compare._mark(None, {"min": -8})["pass"] is None


def noisy_image(speckles=0, dot_tiles=0, per_tile=1):
    """An 8-bit image of flat grey 128 (width x height of LOOK_IMAGE_SIZE) with `speckles` isolated white pixels (more
    than 96 levels up: `clean_check.speckles` counts each) and `per_tile` grain dots (60 levels up: grain counts them,
    speckles do not) in each of the first `dot_tiles` 16 x 16 tiles."""
    width, height = compare.LOOK_IMAGE_SIZE
    rgb8 = np.full((height, width, 3), 128, dtype=np.uint8)
    for k in range(speckles):
        rgb8[3 + 12 * (k // 120), 3 + 8 * (k % 120)] = 255
    for tile in range(dot_tiles):
        y, x = 16 * (tile // (width // 16)), 16 * (tile % (width // 16))
        for row, column in DOT_PLACES[:per_tile]:
            rgb8[y + row, x + column] += 60
    return rgb8


def noise_figures(rgb8):
    return clean_check.speckles(rgb8), clean_check.grain(rgb8)


def write_rgb8_case(run: Path, case: str, rgb8, sun=True, folder="gpu"):
    """`rgb8` as a case's GPU image (whole levels, so the toned image is exactly it); `folder` is gpu (the case itself)
    or gpu-noglow (a second render of a case that exists)."""
    if folder == "gpu":
        write_look_case(run, case, compare.lin(rgb8), srgb8(look_image(0.2)), sun=sun)
        return
    (run / case / folder).mkdir(parents=True, exist_ok=True)
    LinearImage(np.ascontiguousarray(compare.lin(rgb8), dtype=np.float32), None, None, "linear").save(
        run / case / folder / "final.npz")


def noise_mark(tmp_path, before, after, name="room", sun=True, tag=""):
    previous, run = tmp_path / f"previous{tag}", tmp_path / f"run{tag}"
    write_rgb8_case(previous, name, before, sun)
    write_rgb8_case(run, name, after, sun)
    summary = compare.look_summary(run, TUNABLES_FOR_LOOK, previous=previous)
    return summary["checks"][f"noise:{name}"], summary


def test_UC_20_noise_marks_compare_with_the_previous_run_or_the_glow_off_render(tmp_path):
    rate, speckle_allowance = CHECKS["noiseIncreaseMax"], CHECKS["noiseSpeckleAllowance"]
    grain_allowance = CHECKS["noiseGrainAllowance"]
    flat_pixels = (compare.LOOK_IMAGE_SIZE[0] // 16) * (compare.LOOK_IMAGE_SIZE[1] // 16) * 14 * 14

    # speckles: a clean case may gain `allowance` of them, never a division by its 0
    clean = noisy_image()
    assert noise_figures(clean) == (0, 0.0)
    for count, passes in ((0, True), (speckle_allowance, True), (speckle_allowance + 1, False)):
        mark, _ = noise_mark(tmp_path, clean, noisy_image(speckles=count), tag=f"-s{count}")
        assert mark["pass"] is passes, count
        assert mark["value"]["speckles"] == count
        assert mark["bar"]["speckles"] == pytest.approx(speckle_allowance)
    # ... a case with 100 may gain 10 % and the allowance
    limit = math.floor(100 * (1 + rate) + speckle_allowance)
    for count, passes in ((limit, True), (limit + 1, False)):
        mark, summary = noise_mark(tmp_path, noisy_image(speckles=100), noisy_image(speckles=count), tag=f"-t{count}")
        assert mark["pass"] is passes
        assert mark["bar"]["speckles"] == pytest.approx(100 * (1 + rate) + speckle_allowance)
        assert summary["noise"]["room"]["against"] == "previous"
        assert summary["noise"]["room"]["speckles"]["before"] == noise_figures(noisy_image(speckles=100))[0]

    # grain, the same way: a share, from a flat 0.0 case
    dots = math.floor(grain_allowance * flat_pixels)
    assert 1 <= dots < flat_pixels * rate  # the allowance is a few dots, not a regression
    for count, passes in ((dots, True), (dots + 1, False)):
        after = noisy_image(dot_tiles=count)
        mark, _ = noise_mark(tmp_path, clean, after, tag=f"-g{count}")
        assert mark["value"]["grain"] == pytest.approx(clean_check.grain(after)) and mark["pass"] is passes, count
    every_tile = noisy_image(dot_tiles=3072)  # one dot in each tile: grain 1/196
    assert clean_check.grain(every_tile) == pytest.approx(1 / 196)
    same, _ = noise_mark(tmp_path, every_tile, every_tile, tag="-same")
    assert same["pass"] is True
    twice, _ = noise_mark(tmp_path, every_tile, noisy_image(dot_tiles=3072, per_tile=2), tag="-twice")
    assert twice["pass"] is False
    assert twice["bar"]["grain"] == pytest.approx(clean_check.grain(every_tile) * (1 + rate) + grain_allowance)
    # either metric failing fails the mark; the toned image is what is measured
    both, _ = noise_mark(tmp_path, clean, noisy_image(speckles=speckle_allowance + 5), tag="-both")
    assert both["pass"] is False

    # a case in only one run has no mark; lamp cases compare with their own glow-off render, never the previous run
    previous, run = tmp_path / "prev-lamps", tmp_path / "run-lamps"
    write_rgb8_case(previous, "only-before", clean)
    write_rgb8_case(previous, "example7-lamps-night", noisy_image(speckles=500), sun=False)  # a noisy 23 Nov: unused
    write_rgb8_case(run, "only-after", clean)
    quiet, grainy = noisy_image(speckles=100), noisy_image(speckles=200)
    write_rgb8_case(run, "example7-lamps-night", quiet, sun=False)
    write_rgb8_case(run, "example7-lamps-night", quiet, folder=compare.NO_GLOW)
    write_rgb8_case(run, "modern-flat-lamps-night", grainy, sun=False)  # twice its glow-off render's speckles
    write_rgb8_case(run, "modern-flat-lamps-night", quiet, folder=compare.NO_GLOW)
    write_rgb8_case(run, "alps-hotel-lamps-night", quiet, sun=False)  # no glow-off render: a failed mark, not none
    summary = compare.look_summary(run, TUNABLES_FOR_LOOK, previous=previous)
    assert {name for name in summary["checks"] if name.startswith("noise:")} == {
        "noise:example7-lamps-night", "noise:modern-flat-lamps-night", "noise:alps-hotel-lamps-night"}
    assert summary["checks"]["noise:example7-lamps-night"]["pass"] is True
    assert summary["noise"]["example7-lamps-night"]["against"] == "glow-off"
    assert summary["checks"]["noise:modern-flat-lamps-night"]["pass"] is False
    assert "noise:modern-flat-lamps-night" in summary["failed"]
    assert summary["checks"]["noise:modern-flat-lamps-night"]["value"]["speckles"] == noise_figures(grainy)[0]
    # without --previous the lamp cases still have their glow-off marks, and no other case has one
    alone = compare.look_summary(run, TUNABLES_FOR_LOOK)
    assert {name for name in alone["checks"] if name.startswith("noise:")} == {
        "noise:example7-lamps-night", "noise:modern-flat-lamps-night", "noise:alps-hotel-lamps-night"}
    # the previous run is read, never written
    before = sorted(str(path) for path in previous.rglob("*"))
    compare.look_summary(run, TUNABLES_FOR_LOOK, previous=previous)
    assert sorted(str(path) for path in previous.rglob("*")) == before


def test_UC_41_a_lamp_case_without_a_glow_off_render_fails_its_noise_mark_and_says_so(tmp_path, capsys):
    """Task 9's minor: with no gpu-noglow render the anti-goal mark could not be made and the case passed by default."""
    clean = noisy_image()
    run = tmp_path / "run"
    write_rgb8_case(run, "example7-lamps-night", clean, sun=False)
    write_rgb8_case(run, "example7-lamps-night", clean, folder=compare.NO_GLOW)
    write_rgb8_case(run, "alps-hotel-lamps-night", clean, sun=False)  # its glow-off render is missing

    for previous in (None, tmp_path / "previous"):  # with a previous run, which is never the lamp case's baseline
        if previous is not None:
            write_rgb8_case(previous, "alps-hotel-lamps-night", clean, sun=False)
        summary = compare.look_summary(run, TUNABLES_FOR_LOOK, previous=previous)
        mark = summary["checks"]["noise:alps-hotel-lamps-night"]
        assert mark == {"value": None, "bar": None, "pass": False}
        assert "noise:alps-hotel-lamps-night" in summary["failed"]
        assert summary["checks"]["noise:example7-lamps-night"]["pass"] is True
        assert "noise:example7-lamps-night" not in summary["failed"]
        assert "alps-hotel-lamps-night" not in summary["noise"]  # there are no figures
        (note,) = [note for note in summary["notes"] if note.startswith("alps-hotel-lamps-night: no gpu-noglow")]
        assert "counts as failed" in note and "noise" in note
    assert compare.main(["--summary", str(run)]) == 1  # the exit code carries it
    assert "noise:alps-hotel-lamps-night" in json.loads(capsys.readouterr().out)["failed"]


def test_UC_41_a_case_missing_from_the_previous_run_gets_a_note_naming_the_marks_it_lacks(tmp_path):
    """Task 9's minor: a case with no baseline in the previous run used to drop its noise and nightW marks silently."""
    clean = noisy_image()
    previous, run = tmp_path / "previous", tmp_path / "run"
    write_rgb8_case(previous, "in-both", clean)
    write_rgb8_case(previous, "in-both-night", clean, sun=False)
    for case, sun in (("in-both", True), ("in-both-night", False), ("only-after", True), ("only-after-night", False),
                      ("example7-lamps-day", True), ("alps-hotel-lamps-night", False)):
        write_rgb8_case(run, case, clean, sun=sun)
    for case in ("example7-lamps-day", "alps-hotel-lamps-night"):  # their baseline is their own glow-off render
        write_rgb8_case(run, case, clean, folder=compare.NO_GLOW)

    summary = compare.look_summary(run, TUNABLES_FOR_LOOK, previous=previous)

    notes = {case: [note for note in summary["notes"] if note.startswith(f"{case}: not in the previous run")]
             for case in summary["grain"]}
    assert notes["in-both"] == notes["in-both-night"] == []
    assert notes["example7-lamps-day"] == []  # a day lamp case: glow-off noise baseline, no night white point
    (day,) = notes["only-after"]
    assert "no noise mark" in day and "night white point" not in day
    (night,) = notes["only-after-night"]
    assert "no noise mark" in night and "no night white point mark" in night
    (lamp,) = notes["alps-hotel-lamps-night"]
    assert "no night white point mark" in lamp and "noise" not in lamp
    for case in ("only-after", "only-after-night"):  # a note, not an invented mark
        assert f"noise:{case}" not in summary["checks"]
    assert "nightW:only-after-night" not in summary["checks"]
    # without --previous nothing is compared with it, so nothing is said about it
    assert not [note for note in compare.look_summary(run, TUNABLES_FOR_LOOK)["notes"] if "previous run" in note]


def test_UC_41_summary_refuses_a_previous_run_that_is_not_a_folder(tmp_path, capsys):
    """Task 9's minor: a mistyped --previous gave a summary with no noise or nightW mark and `failed` empty."""
    run = tmp_path / "run"
    run.mkdir()
    (tmp_path / "a-file").write_text("not a run", encoding="utf-8")
    for previous in (tmp_path / "mistyped", tmp_path / "a-file"):
        with pytest.raises(SystemExit) as stop:
            compare.main(["--summary", str(run), "--previous", str(previous)])
        assert stop.value.code == 2  # argparse's own error exit
        error = capsys.readouterr().err
        assert "--previous" in error and "not a folder" in error and str(previous) in error


def test_AC_31_5_night_white_points_are_marked_against_the_previous_run(tmp_path):
    height, width = SMALL
    radiance = np.full((height, width, 3), 0.3)
    bar = CHECKS["neutralWhiteDeltaUvMax"]
    w_before = colorimetry.white_at(4814, 0.0054)
    near = colorimetry.white_at(4814 + 40, 0.0054)  # a few mired: well inside the bar
    far = colorimetry.white_at(4814 + 900, 0.0054)
    assert colorimetry.delta_uv(w_before, near) < bar < colorimetry.delta_uv(w_before, far)
    previous = tmp_path / "previous"
    for case, sun in (("room-night", False), ("other-night", False), ("room-day", True),
                      ("only-before-night", False)):
        write_case(previous, case, radiance, w_before, sun=sun)
    run = tmp_path / "run"
    write_case(run, "room-night", radiance, near, sun=False)
    write_case(run, "other-night", radiance, far, sun=False)
    write_case(run, "room-day", radiance, far, sun=True)  # a day case: its W moves on purpose
    write_case(run, "only-after-night", radiance, far, sun=False)  # not in the previous run

    summary = compare.look_summary(run, TUNABLES_FOR_LOOK, previous=previous)

    marks = {name: mark for name, mark in summary["checks"].items() if name.startswith("nightW:")}
    assert set(marks) == {"nightW:room-night", "nightW:other-night"}
    ok, bad = marks["nightW:room-night"], marks["nightW:other-night"]
    assert ok["value"] == pytest.approx(colorimetry.delta_uv(near, w_before), abs=1e-6) and ok["bar"] == bar
    assert ok["pass"] is True
    assert bad["value"] == pytest.approx(colorimetry.delta_uv(far, w_before), abs=1e-6) and bad["pass"] is False
    assert "nightW:other-night" in summary["failed"]
    assert "nightW:room-night" not in summary["failed"]
    assert not [name for name in compare.look_summary(run, TUNABLES_FOR_LOOK)["checks"] if name.startswith("nightW")]


def test_UC_20_lamp_cases_stay_out_of_the_night_over_day_grain_figure(tmp_path):
    """The lamp cases are night views chosen to show lamps, with a glow that can add dots: the figure that pins the
    night's grain against the day's keeps its 23 Nov case set."""
    run = tmp_path / "run"
    per_tile = {"example7": 1, "modern-flat": 2, "example7-night": 3, "modern-flat-night": 3}
    for case, dots in per_tile.items():
        dotty_case(run, case, dots, sun=not case.endswith("night"))
    for case in compare.LAMP_CASES:  # the grainiest of all, by day and by night
        dotty_case(run, case, 4, sun=case == "example7-lamps-day")
    summary = compare.look_summary(run, TUNABLES_FOR_LOOK)
    assert set(compare.LAMP_CASES) <= set(summary["grain"])
    assert summary["nightGrainOverDay"] == pytest.approx(3 / 2)  # the night 3 over Modern Flat's 2, lamp cases out
    only_lamps = tmp_path / "only-lamps"
    dotty_case(only_lamps, "example7", 1, sun=True)
    for case in compare.LAMP_CASES[2:]:
        dotty_case(only_lamps, case, 4, sun=False)
    assert compare.look_summary(only_lamps, TUNABLES_FOR_LOOK)["nightGrainOverDay"] is None


def test_AC_11_4_a_calibration_run_renders_each_lamp_home_twice_and_writes_the_lamp_rows(tmp_path, monkeypatch, capsys):
    """main --calibration end to end with a fake renderer: the lamp home is rendered glow on then glow off, the plain
    home once, and calibration.json / .md / the printed summary carry the lamp rows beside the SunFlow ones."""
    cases = tmp_path / "cases"
    boxes = {"floor": [8, 8, 4, 4], "wall": [20, 8, 4, 4]}
    for case_id in ("calib-lamp-glass", "calib-point-1-white"):
        write_package(cases / case_id, case_id)
        Image.fromarray(np.full((HEIGHT, WIDTH, 3), 90, dtype=np.uint8)).save(tmp_path / f"{case_id}.png")
        lights = fake_lamp_home()["lights"] if case_id.startswith("calib-lamp") else [point_light(1, "#FFFFFF")]
        (cases / case_id / compare.PATCHES_FILE).write_text(json.dumps({
            "lights": lights, "room": ROOM,
            "patches": [{"name": name, "box": box, "world_cm": [0, 0, 0]} for name, box in boxes.items()]}),
            encoding="utf-8")
        (cases / case_id / "case.json").write_text(json.dumps({"id": case_id, "sunflowPng": f"{tmp_path / case_id}.png"}),
                                                   encoding="utf-8")
    local = tmp_path / "local"
    renderer = local / "Sunroom" / "renderer" / "sunroom-render.cmd"
    renderer.parent.mkdir(parents=True)
    renderer.write_text("", encoding="utf-8")
    calls = []

    def render(source, folder, renderer, preset, glow="on"):
        calls.append((folder.parent.name, folder.name, glow, preset))
        radiance = np.full((HEIGHT, WIDTH, 3), 0.001, dtype=np.float32)
        for name, (x, y, width, height) in boxes.items():  # the glow raises the wall's light by 20 %, not the floor's
            radiance[y:y + height, x:x + width] = 0.2 * (1.2 if name == "wall" and glow == "on" else 1.0)
        LinearImage(radiance, None, None, "auto").save(folder / "final.npz")
        Image.fromarray(np.full((HEIGHT, WIDTH, 3), 7, dtype=np.uint8)).save(folder / "final.png")
        return {"times": {"render_s": 1.0}, "notes": []}

    monkeypatch.setattr(compare, "CASES", cases)
    monkeypatch.setattr(compare, "render_on_windows", render)
    monkeypatch.setattr(compare, "powershell", lambda command: str(local))
    monkeypatch.setattr(compare, "wsl_path", lambda windows: Path(windows.replace("\\", "/")))
    monkeypatch.setattr(compare, "windows_path", str)

    assert compare.main(["--calibration"]) == 0
    printed = json.loads(capsys.readouterr().out)

    assert calls == [("calib-lamp-glass", "gpu", "on", "standard"), ("calib-lamp-glass", "gpu-noglow", "off", "standard"),
                     ("calib-point-1-white", "gpu", "on", "standard")]
    summary = printed["calibration"]
    assert summary["lampMissed"] == ["calib-lamp-glass wall: +20.0 %"]
    assert summary["lampPatches"] == {"calib-lamp-glass": {"measured": ["floor", "wall"], "leftOut": []}}
    run = Path(printed["runFolderWsl"])
    assert (run / "calib-lamp-glass" / "gpu-noglow" / "final.npz").is_file()
    assert not (run / "calib-point-1-white" / "gpu-noglow").exists()
    saved = json.loads((run / "calibration.json").read_text(encoding="utf-8"))
    assert {row["patch"]: row["within"] for row in saved["lampRows"]} == {"floor": True, "wall": False}
    assert set(saved["cases"]) == {"calib-lamp-glass", "calib-point-1-white"}
    assert saved["rows"] and {row["cases"] for row in saved["rows"]} == {"calib-point-1-white"}  # SunFlow rows: the point
    assert "calib-lamp-glass" in (run / "calibration.md").read_text(encoding="utf-8")
    report = json.loads((run / "report.json").read_text(encoding="utf-8"))["cases"]
    assert report["calib-lamp-glass"]["noGlow"] == {"render_s": 1.0} and report["calib-point-1-white"]["noGlow"] is None


def test_UC_41_main_exits_1_when_a_lamp_case_has_no_glow_off_render(tmp_path, monkeypatch, capsys):
    """main end to end with a fake renderer: the glow-on comparison stands, the note says what is missing, and the exit
    code is 1 for a lamp case whose glow-off render failed (it was 0)."""
    cases = tmp_path / "cases"
    sunflow = sunflow_image()
    radiance = np.ascontiguousarray(4 * compare.lin(sunflow), dtype=np.float32)
    for case_id in ("example7-lamps-night", "example7"):
        write_package(cases / case_id, case_id)
        Image.fromarray(sunflow).save(tmp_path / f"{case_id}.png")
        (cases / case_id / "case.json").write_text(json.dumps({"id": case_id, "sunflowPng": f"{tmp_path / case_id}.png"}),
                                                   encoding="utf-8")
    local = tmp_path / "local"
    renderer = local / "Sunroom" / "renderer" / "sunroom-render.cmd"
    renderer.parent.mkdir(parents=True)
    renderer.write_text("", encoding="utf-8")
    failing = {"glow-off": False}

    def render(source, folder, renderer, preset, glow="on"):
        return fake_renderer([], radiance, fail_without_glow=failing["glow-off"])(source, folder, glow=glow)

    monkeypatch.setattr(compare, "CASES", cases)
    monkeypatch.setattr(compare, "render_on_windows", render)
    monkeypatch.setattr(compare, "powershell", lambda command: str(local))
    monkeypatch.setattr(compare, "wsl_path", lambda windows: Path(windows.replace("\\", "/")))
    monkeypatch.setattr(compare, "windows_path", str)
    stamps = itertools.count()  # the run folder is named by the second: three runs in one test need three names
    monkeypatch.setattr(compare.time, "strftime", lambda form: f"run-{next(stamps)}")

    assert compare.main(["--cases", "example7-lamps-night,example7"]) == 0
    capsys.readouterr()
    failing["glow-off"] = True
    assert compare.main(["--cases", "example7-lamps-night,example7"]) == 1
    printed = json.loads(capsys.readouterr().out)["cases"]
    assert printed["example7-lamps-night"]["matchedEV"] is not None and printed["example7-lamps-night"]["noGlow"] is None
    assert any("counts as failed" in note for note in printed["example7-lamps-night"]["notes"])
    assert printed["example7"]["matchedEV"] is not None
    assert compare.main(["--cases", "example7"]) == 0  # the plain case alone is unaffected


# ---- Plan 5 Task 4: the dots per case, and the light against the previous run (UC-41) ----

def dots_image(faint=0, strong=0, per_row=40):
    """An 8-bit grey 128 image (LOOK_IMAGE_SIZE) with `faint` dots 20 codes up (dots at 16, not at 32) and `strong` ones
    40 up (dots at both), 8 px apart in rows 12 px apart, so no 5 x 5 window holds two."""
    width, height = compare.LOOK_IMAGE_SIZE
    rgb8 = np.full((height, width, 3), 128, dtype=np.uint8)
    for k in range(faint + strong):
        rgb8[10 + 12 * (k // per_row), 10 + 8 * (k % per_row)] += 20 if k < faint else 40
    return rgb8


def add_measure(run: Path, case: str, albedo, emission=None):
    """A gpu/measure.npz for a case folder: direct light (albedo x 10), `albedo`, `emission` (none by default) and a
    zero indirect layer, as float32 (height, width, 3)."""
    albedo = np.ascontiguousarray(albedo, dtype=np.float32)
    layers = {"direct": albedo * 10, "albedo": albedo,
              "emission": np.zeros_like(albedo) if emission is None else np.ascontiguousarray(emission, np.float32),
              "indirect": np.zeros_like(albedo)}
    with open(run / case / "gpu" / "measure.npz", "wb") as file:
        np.savez(file, **layers)


def test_UC_41_the_summary_reports_the_dots_per_case_and_the_light_flat_ones_when_there_is_a_measure(tmp_path):
    """dots[case] = {frame16, frame32, lightFlat16}: the dots of the GPU display image at 16 and at 32 codes over the
    whole frame, and the 16-code ones on the light flat albedo (clean_check.light_flat_mask of measure.npz's albedo);
    lightFlat16 is None for a case without measure.npz."""
    run = tmp_path / "run"
    width, height = compare.LOOK_IMAGE_SIZE
    image = dots_image(faint=30, strong=50)  # 80 dots at 16 codes, 50 of them at 32; rows 10..70 of the image
    write_rgb8_case(run, "no-measure", image)
    write_rgb8_case(run, "with-measure", image)
    albedo = np.full((height, width, 3), 0.8, dtype=np.float32)  # a light flat wall ...
    albedo[:, width // 2:] = 0.1  # ... on the left half; a dark surface on the right
    add_measure(run, "with-measure", albedo)
    wide = dots_image()  # 60 dots 30 codes up (dots at 16, not at 32) in one row, 16 px apart from x = 10 to 954:
    for k in range(60):  # 32 on the wall (x < 512), 28 on the dark surface ...
        wide[100, 10 + 16 * k] += 30
    wide[100, 510] += 30  # ... and one two pixels from where they meet: its window holds both, so it is not flat
    write_rgb8_case(run, "straddles", wide)
    add_measure(run, "straddles", albedo)

    summary = compare.look_summary(run, TUNABLES_FOR_LOOK)

    assert set(summary["dots"]) == {"no-measure", "with-measure", "straddles"}
    assert summary["dots"]["no-measure"] == {"frame16": 80, "frame32": 50, "lightFlat16": None}
    assert summary["dots"]["with-measure"] == {"frame16": 80, "frame32": 50, "lightFlat16": 80}  # all on the wall
    mask = clean_check.dot_mask(wide, 16)
    on_wall = int((mask & clean_check.light_flat_mask(albedo)).sum())
    assert summary["dots"]["straddles"] == {"frame16": int(mask.sum()), "frame32": 0, "lightFlat16": on_wall}
    assert int(mask.sum()) == 61 and on_wall == 32
    assert [note for note in summary["notes"] if note.startswith("no-measure: no measure.npz")]  # said already
    assert not [name for name in summary["checks"] if name.startswith("dots")]  # a figure, not a mark


def test_UC_41_the_dots_are_those_of_the_toned_image_and_none_in_a_flat_one(tmp_path):
    run = tmp_path / "run"
    image = dotty_case(run, "dotty", 2, sun=True)
    write_rgb8_case(run, "flat", noisy_image())
    summary = compare.look_summary(run, TUNABLES_FOR_LOOK)
    assert summary["dots"]["dotty"] == {"frame16": 2 * 3072, "frame32": 2 * 3072, "lightFlat16": None}
    assert summary["dots"]["dotty"]["frame16"] == int(clean_check.dot_mask(image, 16).sum())
    assert summary["dots"]["flat"] == {"frame16": 0, "frame32": 0, "lightFlat16": None}


def test_UC_41_against_previous_is_the_light_of_the_new_render_over_the_previous_ones(tmp_path):
    """meanLuminance: the mean Rec. 709 luma of this render's final.npz radiance over the previous render's; emitters:
    the same ratio over the pixels where this render's measure.npz emission luma is above 0 (None when there are none,
    or no measure.npz). The function takes the two job folders, so Task 6 can call it on calibration cases."""
    height, width = SMALL
    rng = np.random.default_rng(5)
    before = rng.uniform(0.1, 2.0, (height, width, 3)).astype(np.float32)
    emission = np.zeros((height, width, 3), dtype=np.float32)
    emission[:10, :12] = (3.0, 2.0, 1.0)  # the emitter pixels: the top left corner
    layers = (before * 10, np.full_like(before, 0.5), emission)
    after = before * np.float32(1.02)
    after[:10, :12] *= np.float32(0.95 / 1.02)  # the emitters 5 % darker, the rest 2 % brighter
    previous, run = tmp_path / "previous", tmp_path / "run"
    write_case(previous, "room", before, layers=layers)
    write_case(run, "room", after, layers=layers)

    figures = compare.against_previous(run / "room" / "gpu", previous / "room" / "gpu")

    assert set(figures) == {"meanLuminance", "emitters", "room"}
    y_before, y_after = compare.luminance(before), compare.luminance(after)
    assert figures["meanLuminance"] == pytest.approx(y_after.mean() / y_before.mean())
    assert figures["emitters"] == pytest.approx(y_after[:10, :12].mean() / y_before[:10, :12].mean())
    assert figures["emitters"] == pytest.approx(0.95, abs=1e-6)
    assert figures["room"] == pytest.approx(1.02, abs=1e-6)  # Plan 6: the pixels that are no emitter in either run
    # the emitters' emission is this run's: the previous run's measure.npz is not read (it may have none, as a 0.4.0
    # job), so `emitters` and `meanLuminance` do not need it (`room` does: None without it)
    (previous / "room" / "gpu" / "measure.npz").unlink()
    assert compare.against_previous(run / "room" / "gpu", previous / "room" / "gpu") == {
        **figures, "room": None}
    # no emitter pixels, or no measure.npz: no emitter figure, the mean's all the same
    write_case(tmp_path / "dark-run", "room", after, layers=(layers[0], layers[1], np.zeros_like(emission)))
    assert compare.against_previous(tmp_path / "dark-run" / "room" / "gpu", previous / "room" / "gpu") == {
        "meanLuminance": pytest.approx(figures["meanLuminance"]), "emitters": None, "room": None}
    write_case(tmp_path / "bare-run", "room", after)
    assert compare.against_previous(tmp_path / "bare-run" / "room" / "gpu", previous / "room" / "gpu") == {
        "meanLuminance": pytest.approx(figures["meanLuminance"]), "emitters": None, "room": None}
    # a previous render of no light, or of another size, gives no ratio rather than a division by 0 or a broadcast error
    write_case(tmp_path / "black", "room", np.zeros_like(before), layers=layers)
    assert compare.against_previous(run / "room" / "gpu", tmp_path / "black" / "room" / "gpu") == {
        "meanLuminance": None, "emitters": None, "room": None}
    write_case(tmp_path / "other-size", "room", np.full((20, 30, 3), 0.5, dtype=np.float32))
    other = compare.against_previous(run / "room" / "gpu", tmp_path / "other-size" / "room" / "gpu")
    assert other["meanLuminance"] == pytest.approx(y_after.mean() / (0.5 * 1.0)) and other["emitters"] is None
    assert other["room"] is None


def test_UC_41_room_light_against_the_previous_run_leaves_emitters_out(tmp_path):
    """`room` (Plan 6): the mean luma ratio over the pixels where neither run's measure.npz emission is above 0, so the
    glows (4 x brighter) and the sky seen directly do not hide the room's light in `meanLuminance`. Two runs whose
    emitter pixels differ 4 x and whose other pixels are equal: room 1.0, meanLuminance above 1. A run without
    measure.npz (either one) gives room None."""
    height, width = SMALL
    rng = np.random.default_rng(12)
    before = rng.uniform(0.1, 2.0, (height, width, 3)).astype(np.float32)
    emission_now = np.zeros((height, width, 3), dtype=np.float32)
    emission_now[:10, :12] = 1.0  # the new run's emitters: the top left corner
    emission_before = np.zeros_like(emission_now)
    emission_before[-8:, -9:] = 1.0  # the previous run's: the bottom right corner, a place the new run's are not
    after = before.copy()
    after[:10, :12] *= np.float32(4)  # the new run's emitters four times brighter ...
    after[-8:, -9:] *= np.float32(3)  # ... and the pixels that were the previous run's, 3 x: neither is the room
    albedo = np.full_like(before, 0.5)
    previous, run = tmp_path / "previous", tmp_path / "run"
    write_case(previous, "room", before, layers=(before * 10, albedo, emission_before))
    write_case(run, "room", after, layers=(after * 10, albedo, emission_now))

    figures = compare.against_previous(run / "room" / "gpu", previous / "room" / "gpu")

    assert figures["room"] == pytest.approx(1.0, abs=1e-6)
    assert figures["meanLuminance"] > 1.0  # the glows are in this one
    assert figures["emitters"] == pytest.approx(4.0, abs=1e-6)
    # a run without measure.npz, new or previous: no room figure, the other two as they were
    write_case(tmp_path / "bare-run", "room", after)
    bare = compare.against_previous(tmp_path / "bare-run" / "room" / "gpu", previous / "room" / "gpu")
    assert bare["room"] is None and bare["emitters"] is None and bare["meanLuminance"] == figures["meanLuminance"]
    write_case(tmp_path / "bare-previous", "room", before)
    bare = compare.against_previous(run / "room" / "gpu", tmp_path / "bare-previous" / "room" / "gpu")
    assert bare["room"] is None and bare["emitters"] == pytest.approx(4.0, abs=1e-6)


def test_UC_41_the_summary_reports_against_previous_per_case_in_both_runs_and_it_is_no_mark(tmp_path):
    """With --previous: identical runs give 1.0 and a run whose radiance is scaled by 1.02 gives 1.02; a case missing
    from the previous run has no entry; without --previous there is no `againstPrevious`. Neither it nor `dots` adds a
    mark, so a run that is 3 times darker than the previous one fails nothing new."""
    height, width = SMALL
    radiance = np.random.default_rng(8).uniform(0.2, 1.0, (height, width, 3)).astype(np.float32)
    emission = np.zeros_like(radiance)
    emission[:8, :8] = 1.0
    layers = (radiance * 10, np.full_like(radiance, 0.5), emission)
    previous, same, brighter, darker = (tmp_path / name for name in ("previous", "same", "brighter", "darker"))
    for folder, scale in ((previous, 1.0), (same, 1.0), (brighter, 1.02), (darker, 1 / 3)):
        write_case(folder, "room", radiance * np.float32(scale), layers=layers, tonemap="linear")
    write_case(previous, "night-room", radiance, layers=layers, sun=False, tonemap="linear")
    for folder in (same, brighter, darker):
        write_case(folder, "only-here", radiance, layers=layers, tonemap="linear")

    results = {folder.name: compare.look_summary(folder, TUNABLES_FOR_LOOK, previous=previous)
               for folder in (same, brighter, darker)}

    assert results["same"]["againstPrevious"]["room"] == {"meanLuminance": pytest.approx(1.0),
                                                          "emitters": pytest.approx(1.0),
                                                          "room": pytest.approx(1.0)}
    assert results["brighter"]["againstPrevious"]["room"] == {"meanLuminance": pytest.approx(1.02, abs=1e-6),
                                                              "emitters": pytest.approx(1.02, abs=1e-6),
                                                              "room": pytest.approx(1.02, abs=1e-6)}
    assert results["darker"]["againstPrevious"]["room"]["meanLuminance"] == pytest.approx(1 / 3, abs=1e-6)
    for result in results.values():
        assert set(result["againstPrevious"]) == {"room"}  # only-here is in no previous run, night-room in no new one
    assert "againstPrevious" not in compare.look_summary(same, TUNABLES_FOR_LOOK)
    for result in results.values():
        assert not [name for name in result["checks"] if name.startswith(("againstPrevious", "dots"))]
        assert not [name for name in result["failed"] if name.startswith(("againstPrevious", "dots"))]
    assert results["darker"]["failed"] == results["same"]["failed"]  # a third of the light moves no mark


# ---- Plan 7 Task 11: the sky behind glowing glass, the lens cases (UC-41, BL-001, TH-55, TH-56) ----

def test_BL_001_the_pendant_case_is_a_lamp_case_rendered_without_its_glow_too(tmp_path):
    assert compare.renders_without_glow("example7-pendant-day")
    assert "example7-pendant-day" in compare.LAMP_CASES
    assert "example7-pendant-day" not in compare.DAY_CASES  # a day case by its sun; the grain's day list stays Plan 6's
    sunflow = sunflow_image()
    Image.fromarray(sunflow).save(tmp_path / "sf.png")
    package = write_package(tmp_path / "in" / "pkg", "pkg")
    radiance = np.ascontiguousarray(4 * compare.lin(sunflow), dtype=np.float32)
    calls = []
    report = compare.compare_case(compare.Case("example7-pendant-day", package, tmp_path / "sf.png", {}),
                                  tmp_path / "run", fake_renderer(calls, radiance))
    assert calls == [("example7-pendant-day", "gpu", "on"), ("example7-pendant-day", "gpu-noglow", "off")]
    assert report["noGlow"] == {"render_s": 2.0} and not compare.case_failed("example7-pendant-day", report)


PENDANT = "example7-pendant-day"
SHADE_ROWS, SHADE_COLUMNS = slice(10, 20), slice(10, 30)  # the shade before the sky: 200 pixels
WALL_ROWS = slice(30, 35)  # the shade before a wall: 100 pixels, whose glow-off sky_mask is 0
DIM_ROWS, DIM_COLUMNS = slice(40, 45), slice(40, 50)  # a glow that changes the emission by less than half: not counted
SHADE_PIXELS, WALL_PIXELS = 200, 100
GLOW_CODE = 120  # the code of the sky seen through the shade, glow off


def glow_render(folder: Path, *, mask_before_sky=1.0, code_before_sky=GLOW_CODE, darker_pixels=0, glow=True,
                measure=True, sky=True):
    """One render of the pendant case: `gpu/` (glow on) or `gpu-noglow/` (glow off), as the renderer leaves them: a
    `final.npz` (tonemap linear, so the display image is the sRGB of the radiance) with a `sky_mask` and, for a glow-on
    render, a `measure.npz` whose emission differs on the shade (the glow) and on the dim patch (by less than half). The
    shade before the sky has `mask_before_sky` as its sky_mask and `code_before_sky` as its display code; the first
    `darker_pixels` of its pixels are given that code. Everything else reads GLOW_CODE, so the two renders are equal there."""
    folder.mkdir(parents=True)
    height, width = SMALL
    code = np.full((height, width, 3), GLOW_CODE, dtype=np.float64)
    code[SHADE_ROWS, SHADE_COLUMNS] = code_before_sky
    shade = np.arange(SHADE_PIXELS).reshape(10, 20) < darker_pixels
    code[SHADE_ROWS, SHADE_COLUMNS][shade] = GLOW_CODE - 10 if glow else GLOW_CODE
    sky_mask = np.zeros((height, width), dtype=np.float32)
    sky_mask[SHADE_ROWS, SHADE_COLUMNS] = mask_before_sky if glow else 1.0
    sky_mask[DIM_ROWS, DIM_COLUMNS] = 1.0
    radiance = np.ascontiguousarray(compare.lin(code), dtype=np.float32)
    LinearImage(radiance, None, None, "linear", sky_mask if sky else None).save(folder / "final.npz")
    emission = np.zeros((height, width, 3), dtype=np.float32)
    if glow:
        emission[SHADE_ROWS, SHADE_COLUMNS] = 2.0
        emission[WALL_ROWS, SHADE_COLUMNS] = 2.0
        emission[DIM_ROWS, DIM_COLUMNS] = 1.0
    else:
        emission[DIM_ROWS, DIM_COLUMNS] = 0.8  # 0.2 apart, less than half of 1.0
    if measure:
        with open(folder / "measure.npz", "wb") as file:
            np.savez(file, direct=radiance, albedo=np.full_like(radiance, 0.5), emission=emission)


def glow_pair(run: Path, case=PENDANT, **on):
    """`run/<case>/gpu` and `gpu-noglow` (and sunflow.png and the package's sun setting, so the look summary reads the case)."""
    glow_render(run / case / "gpu", glow=True, **on)
    glow_render(run / case / compare.NO_GLOW, glow=False)
    (run / case / "gpu" / "scene.sh3d_render.json").write_text(
        json.dumps({"environment": {"sun": {"enabled": True}}}), encoding="utf-8")
    Image.fromarray(np.full((*SMALL, 3), 120, dtype=np.uint8)).save(run / case / "sunflow.png")
    return run / case / "gpu", run / case / compare.NO_GLOW


def test_BL_001_TH_55_TH_56_sky_behind_glow_marks_a_shade_whose_sky_is_lost(tmp_path):
    def read(name, **on):
        run = tmp_path / name
        on_folder, off_folder = glow_pair(run, **on)
        figures = compare.sky_behind_glow(on_folder, off_folder, TUNABLES_FOR_LOOK)
        return figures, compare.look_summary(run, TUNABLES_FOR_LOOK)

    # the glow-on render keeps the painted sky behind the shade, a little brighter: passes; `pixels` and `of` are counted
    figures, summary = read("kept", code_before_sky=GLOW_CODE + 10)
    assert figures["of"] == SHADE_PIXELS + WALL_PIXELS  # the emission differs by more than half: the dim patch is out
    assert figures["pixels"] == SHADE_PIXELS  # of those, the glow-off render has the painted sky behind 200
    assert figures["maskDifference"] == 0.0 and figures["darkerShare"] == 0.0
    mark = summary["checks"][f"skyBehindGlow:{PENDANT}"]
    assert mark["pass"] is True and f"skyBehindGlow:{PENDANT}" not in summary["failed"]
    assert mark["value"] == {"maskDifference": 0.0, "darkerShare": 0.0}
    assert mark["bar"] == {"maskDifference": CHECKS["skyBehindGlowMaskMax"],
                           "darkerShare": CHECKS["skyBehindGlowDarkerShareMax"]}
    assert summary["skyBehindGlow"][PENDANT] == {**figures, "baseline": "glow-off"}

    # 0.7.0's loss: the glow-off sky_mask is 1 on the shade and the glow-on one 0: fails on maskDifference alone
    figures, summary = read("lost", mask_before_sky=0.0)
    assert figures["maskDifference"] == pytest.approx(1.0) and figures["darkerShare"] == 0.0
    mark = summary["checks"][f"skyBehindGlow:{PENDANT}"]
    assert mark["pass"] is False and f"skyBehindGlow:{PENDANT}" in summary["failed"]
    assert mark["value"]["maskDifference"] > mark["bar"]["maskDifference"]
    assert mark["value"]["darkerShare"] <= mark["bar"]["darkerShare"]
    # a part of the mask: the mean difference over the 200 pixels, whatever the rest of the frame is
    figures, _ = read("half", mask_before_sky=0.5)
    assert figures["maskDifference"] == pytest.approx(0.5)
    figures, _ = read("a-little", mask_before_sky=1 - CHECKS["skyBehindGlowMaskMax"] / 2)
    assert figures["maskDifference"] == pytest.approx(CHECKS["skyBehindGlowMaskMax"] / 2)
    assert read("a-little-2", mask_before_sky=1 - CHECKS["skyBehindGlowMaskMax"] / 2)[1]["checks"][
        f"skyBehindGlow:{PENDANT}"]["pass"] is True

    # equal masks, the glow-on render 10 codes darker on 5 % of the shade's pixels: fails on darkerShare alone
    dark = round(0.05 * SHADE_PIXELS)
    figures, summary = read("darker", darker_pixels=dark)
    assert figures["maskDifference"] == 0.0 and figures["darkerShare"] == pytest.approx(0.05)
    mark = summary["checks"][f"skyBehindGlow:{PENDANT}"]
    assert mark["pass"] is False and mark["value"]["maskDifference"] <= mark["bar"]["maskDifference"]
    assert mark["value"]["darkerShare"] > mark["bar"]["darkerShare"]
    # a share at the bar passes (2 of 200 pixels is 1 %); one more fails
    assert read("at-the-bar", darker_pixels=2)[1]["checks"][f"skyBehindGlow:{PENDANT}"]["pass"] is True
    assert read("over-the-bar", darker_pixels=3)[1]["checks"][f"skyBehindGlow:{PENDANT}"]["pass"] is False
    # a few codes darker everywhere (noise) is not darker: the bar is more than `skyBehindGlowDarkerCodes`
    figures, _ = read("noise", code_before_sky=GLOW_CODE - CHECKS["skyBehindGlowDarkerCodes"] + 1)
    assert figures["darkerShare"] == 0.0
    figures, _ = read("clearly-darker", code_before_sky=GLOW_CODE - 2 * CHECKS["skyBehindGlowDarkerCodes"])
    assert figures["darkerShare"] == 1.0

    # no measure.npz in either render, or no sky layer in either: no figures and no mark (None, not a failure)
    for name, spoil in (("no-on-measure", lambda on, off: (on / "measure.npz").unlink()),
                        ("no-off-measure", lambda on, off: (off / "measure.npz").unlink()),
                        ("no-on-sky", lambda on, off: glow_render_again(on, glow=True, sky=False)),
                        ("no-off-sky", lambda on, off: glow_render_again(off, glow=False, sky=False))):
        run = tmp_path / name
        on_folder, off_folder = glow_pair(run)
        spoil(on_folder, off_folder)
        assert compare.sky_behind_glow(on_folder, off_folder, TUNABLES_FOR_LOOK) is None, name
        summary = compare.look_summary(run, TUNABLES_FOR_LOOK)
        assert f"skyBehindGlow:{PENDANT}" not in summary["checks"], name
        assert PENDANT not in summary["skyBehindGlow"], name

    # only the lamp cases have the mark
    run = tmp_path / "plain"
    glow_pair(run, case="modern-flat")
    assert "skyBehindGlow:modern-flat" not in compare.look_summary(run, TUNABLES_FOR_LOOK)["checks"]


def glow_render_again(folder: Path, glow: bool, sky: bool):
    shutil.rmtree(folder)
    glow_render(folder, glow=glow, sky=sky)


def test_BL_001_a_shade_before_no_sky_fails_the_pendants_mark_and_leaves_other_lamp_cases_without_a_verdict(tmp_path):
    """`pixels` 0: the glow-off render has no painted sky behind any pixel the glow changes. The pendant case exists to
    show BL-001, so a broken view or fix must not pass silently: its mark fails, with a note; any other lamp case has no
    verdict (pass None) and no note."""
    for case in (PENDANT, "example7-lamps-day"):
        run = tmp_path / case
        on_folder, off_folder = glow_pair(run, case=case)
        with np.load(off_folder / "final.npz") as archive:
            layers = {name: archive[name] for name in archive.files}
        layers["sky_mask"] = np.zeros_like(layers["sky_mask"])
        with open(off_folder / "final.npz", "wb") as file:
            np.savez(file, **layers)
        figures = compare.sky_behind_glow(on_folder, off_folder, TUNABLES_FOR_LOOK)
        assert figures["pixels"] == 0 and figures["of"] == SHADE_PIXELS + WALL_PIXELS
        assert figures["maskDifference"] is None and figures["darkerShare"] is None
        summary = compare.look_summary(run, TUNABLES_FOR_LOOK)
        mark = summary["checks"][f"skyBehindGlow:{case}"]
        notes = [note for note in summary["notes"] if "covered no sky pixel" in note]
        if case == PENDANT:
            assert mark["pass"] is False and f"skyBehindGlow:{case}" in summary["failed"]
            assert mark["value"] == {"maskDifference": None, "darkerShare": None}
            assert len(notes) == 1 and notes[0].startswith(f"{case}: the shade covered no sky pixel")
        else:
            assert mark["pass"] is None and f"skyBehindGlow:{case}" not in summary["failed"]
            assert notes == []


LENS_NOTE = "{}: a lens case: the box marks (window, sky, wall, wallBox) do not apply"


def test_UC_41_the_lens_cases_get_a_note_instead_of_the_box_marks(tmp_path):
    assert compare.LENS_CASES == ("example7-dof", "example7-panorama")
    run = tmp_path / "run"
    width, height = compare.LOOK_IMAGE_SIZE
    panorama = np.full((height // 2, width, 3), 0.2)  # 1024 x 512: SH3D's Spherical image is twice as wide as high
    write_look_case(run, "example7-panorama", panorama, srgb8(panorama), sun=True)
    write_look_case(run, "example7-dof", look_image(0.2), srgb8(look_image(0.2)), sun=True)
    write_look_case(run, "example7", look_image(0.2), srgb8(look_image(0.2)), sun=True)  # a case with its boxes

    summary = compare.look_summary(run, TUNABLES_FOR_LOOK)

    for case in compare.LENS_CASES:
        assert LENS_NOTE.format(case) in summary["notes"]
        for figure in ("c", "sky", "wallBox"):
            assert case not in summary[figure], (case, figure)
        assert f"c:{case}" not in summary["checks"] and f"wallB:{case}" not in summary["checks"]
        # every other mark applies
        assert case in summary["tm5"] and f"tm5:{case}" in summary["checks"] and f"tm6:{case}" in summary["checks"]
        assert f"cw1:{case}" in summary["checks"] and f"ex1:{case}" in summary["checks"]
        assert case in summary["grain"] and case in summary["speckles"] and case in summary["dots"]
    assert not [note for note in summary["notes"] if "the boxes refer to" in note]  # the lens note says it already
    assert not [note for note in summary["notes"] if "example7:" in note and "lens case" in note]
    assert "example7" in summary["c"] and "example7" in summary["wallBox"]  # the boxes still apply to Example7
    # a case that is a lens case in no run has no note, and a plain case of another size still gets its size note
    other = tmp_path / "other"
    write_look_case(other, "modern-flat", np.full((HEIGHT, WIDTH, 3), 0.2), srgb8(np.full((HEIGHT, WIDTH, 3), 0.2)))
    notes = compare.look_summary(other, TUNABLES_FOR_LOOK)["notes"]
    assert older_notes(notes) == [f"modern-flat: {WIDTH} x {HEIGHT}, not the 1024 x 768 the boxes refer to"]


# ---- Plan 8 Task 7: TH-55 and TH-56 against a render with the glow dark (BL-089) ----

def sun_package(folder: Path, name: str, sun: bool) -> Path:
    path = write_package(folder, name)
    path.write_text(json.dumps({"gltf": {"uri": f"{name}.glb"}, "environment": {"sun": {"enabled": sun}}}),
                    encoding="utf-8")
    return path


def test_BL_089_a_day_lamp_case_is_rendered_a_third_time_with_the_glow_dark(tmp_path):
    renderer, scene = "C:\\renderer\\sunroom-render.cmd", "C:\\run\\scene.sh3d_render.json"
    dark = compare.renderer_command(renderer, scene, "standard", glow="dark")
    assert dark.count("--dark-glow") == 1 and "--measure" in dark and "--no-glow" not in dark
    assert compare.DARK_GLOW == "gpu-darkglow"
    sunflow = sunflow_image()
    Image.fromarray(sunflow).save(tmp_path / "sf.png")
    radiance = np.ascontiguousarray(4 * compare.lin(sunflow), dtype=np.float32)
    day = sun_package(tmp_path / "in" / "day", "day", True)
    night = sun_package(tmp_path / "in" / "night", "night", False)
    assert compare.renders_dark_glow("example7-lamps-day", json.loads(day.read_text(encoding="utf-8")))
    assert not compare.renders_dark_glow("example7-lamps-night", json.loads(night.read_text(encoding="utf-8")))
    assert not compare.renders_dark_glow("example7", json.loads(day.read_text(encoding="utf-8")))
    calls = []
    run = tmp_path / "run"
    reports = {case_id: compare.compare_case(compare.Case(case_id, package, tmp_path / "sf.png", {}), run,
                                             fake_renderer(calls, radiance))
               for case_id, package in (("example7-pendant-day", day), ("example7-lamps-night", night))}
    assert calls == [("example7-pendant-day", "gpu", "on"), ("example7-pendant-day", "gpu-noglow", "off"),
                     ("example7-pendant-day", "gpu-darkglow", "dark"),
                     ("example7-lamps-night", "gpu", "on"), ("example7-lamps-night", "gpu-noglow", "off")]
    assert reports["example7-pendant-day"]["darkGlow"] == {"render_s": 1.0}
    assert "dark glow: glow dark" in reports["example7-pendant-day"]["notes"]
    assert "darkGlow" not in reports["example7-lamps-night"]
    assert not compare.case_failed("example7-pendant-day", reports["example7-pendant-day"])
    failing = compare.compare_case(compare.Case("example7-pendant-day", day, tmp_path / "sf.png", {}),
                                   tmp_path / "run2", fake_renderer([], radiance, fail_dark=True))
    assert failing["darkGlow"] is None and compare.case_failed("example7-pendant-day", failing)
    assert any(note.startswith("dark glow: RuntimeError") for note in failing["notes"])


def dark_glow_render(run: Path, case=PENDANT):
    """`run/<case>/gpu-darkglow`: the glow-on image itself (the same glass, the same hue at the shade's rim) with the
    glow-off render's emission and sky_mask (the glow dark, the painted sky behind it)."""
    folder = run / case / compare.DARK_GLOW
    glow_render(folder, glow=False)
    on = LinearImage.load(run / case / "gpu" / "final.npz")
    off = LinearImage.load(folder / "final.npz")
    LinearImage(on.radiance, None, None, "linear", off.sky_mask).save(folder / "final.npz")


def test_BL_089_TH_55_TH_56_read_the_dark_glow_render_when_there_is_one(tmp_path):
    run = tmp_path / "run"
    glow_pair(run, darker_pixels=60)  # the glow-off render differs at 60 pixels of the shade: TH-56 would fail
    against_off = compare.sky_behind_glow(run / PENDANT / "gpu", run / PENDANT / compare.NO_GLOW, TUNABLES_FOR_LOOK)
    assert against_off["darkerShare"] > CHECKS["skyBehindGlowDarkerShareMax"]
    dark_glow_render(run)
    summary = compare.look_summary(run, TUNABLES_FOR_LOOK)
    figures = summary["skyBehindGlow"][PENDANT]
    assert figures["baseline"] == "dark-glow"
    assert figures["darkerShare"] == 0.0 and figures["maskDifference"] == 0.0 and figures["pixels"] > 0
    assert summary["checks"][f"skyBehindGlow:{PENDANT}"]["pass"] is True


def test_BL_089_without_a_dark_glow_render_the_mark_says_which_baseline_it_used(tmp_path):
    run = tmp_path / "run"
    glow_pair(run)
    summary = compare.look_summary(run, TUNABLES_FOR_LOOK)
    assert summary["skyBehindGlow"][PENDANT]["baseline"] == "glow-off"
    assert f"{PENDANT}: skyBehindGlow measured against the glow-off render (no dark-glow render)" in summary["notes"]


def test_BL_006_the_report_records_each_case_home_hash(tmp_path):
    sunflow = sunflow_image()
    Image.fromarray(sunflow).save(tmp_path / "sf.png")
    package = write_package(tmp_path / "in" / "pkg", "pkg")
    radiance = np.ascontiguousarray(4 * compare.lin(sunflow), dtype=np.float32)
    report = compare.compare_case(compare.Case("example7", package, tmp_path / "sf.png", {"homeSha256": "c" * 64}),
                                  tmp_path / "run", fake_renderer([], radiance))
    assert report["homeSha256"] == "c" * 64
    bare = compare.compare_case(compare.Case("example7", package, tmp_path / "sf.png", {}), tmp_path / "run2",
                                fake_renderer([], radiance))
    assert bare["homeSha256"] is None


# ---- Plan 9 part 3 Task 4: a comparison run with its own settings (BL-135) ----

def test_BL_135_renderer_command_passes_tunables_and_seed():
    renderer, scene, override = "C:\\renderer\\sunroom-render.cmd", "C:\\run\\scene.sh3d_render.json", "C:\\run\\t.json"
    plain = compare.renderer_command(renderer, scene, "standard")
    assert "--tunables" not in plain and "--seed" not in plain  # a plain run's command is as it was
    both = compare.renderer_command(renderer, scene, "standard", tunables=override, seed=7)
    assert both[:len(plain)] == plain and both[len(plain):] == ["--tunables", override, "--seed", "7"]
    assert compare.renderer_command(renderer, scene, "standard", tunables=override)[len(plain):] == ["--tunables", override]
    assert compare.renderer_command(renderer, scene, "standard", seed=0)[len(plain):] == ["--seed", "0"]  # 0 is a seed
    for glow in ("off", "dark"):  # the glow flag stays where it was, the settings follow it
        command = compare.renderer_command(renderer, scene, "standard", glow=glow, tunables=override, seed=7)
        base = compare.renderer_command(renderer, scene, "standard", glow=glow)
        assert command == base + ["--tunables", override, "--seed", "7"]


def test_BL_135_render_on_windows_asks_the_renderer_with_the_settings(tmp_path, monkeypatch):
    asked = []

    class Stop(Exception):
        pass

    def popen(args, **kwargs):
        asked.append(args)
        raise Stop

    monkeypatch.setattr(compare.subprocess, "Popen", popen)
    monkeypatch.setattr(compare, "windows_path", lambda path: "C:\\run\\scene.sh3d_render.json")
    source = write_package(tmp_path / "source")
    (tmp_path / "out").mkdir()
    renderer = "C:\\renderer\\sunroom-render.cmd"
    with pytest.raises(Stop):
        compare.render_on_windows(source, tmp_path / "out", renderer, "standard", tunables="C:\\run\\t.json", seed=3)
    assert asked == [compare.renderer_command(renderer, "C:\\run\\scene.sh3d_render.json", "standard",
                                              tunables="C:\\run\\t.json", seed=3)]


class RunHarness:
    """compare.py's `main` end to end with a fake renderer: two cases (a day lamp case, which is rendered with the glow
    on, off and dark, and a plain one) in a cases folder of the test's own."""

    def __init__(self, tmp_path, monkeypatch, capture_settings=True):
        self.tmp_path = tmp_path
        self.cases = tmp_path / "cases"
        sunflow = sunflow_image()
        self.radiance = np.ascontiguousarray(4 * compare.lin(sunflow), dtype=np.float32)
        for case_id in ("example7-lamps-day", "example7"):
            sun_package(self.cases / case_id, case_id, True)
            Image.fromarray(sunflow).save(tmp_path / f"{case_id}.png")
            (self.cases / case_id / "case.json").write_text(
                json.dumps({"id": case_id, "sunflowPng": f"{tmp_path / case_id}.png"}), encoding="utf-8")
        local = tmp_path / "local"
        renderer = local / "Sunroom" / "renderer" / "sunroom-render.cmd"
        renderer.parent.mkdir(parents=True)
        renderer.write_text("", encoding="utf-8")
        self.renders = []  # (case, folder name, glow, the settings kwargs the render got, the override file's text then)
        monkeypatch.setattr(compare, "CASES", tmp_path / "not-the-cases")  # --cases-root must be what is read
        monkeypatch.setattr(compare, "render_on_windows", self.render)
        monkeypatch.setattr(compare, "powershell", lambda command: str(local))
        monkeypatch.setattr(compare, "wsl_path", lambda windows: Path(windows.replace("\\", "/")))
        monkeypatch.setattr(compare, "windows_path", str)
        monkeypatch.setattr(compare.time, "strftime", lambda form: "20261207-010203")
        self.local = local

    def render(self, source, folder, renderer, preset, glow="on", **settings):
        override = settings.get("tunables")
        self.renders.append((folder.parent.name, folder.name, glow, settings,
                             Path(override).read_text(encoding="utf-8") if override else None))
        fake_renderer([], self.radiance)(source, folder, glow=glow)
        return {"times": {"render_s": 1.0}, "notes": []}

    def run(self, *args):
        return compare.main(["--cases-root", str(self.cases), *args])


def test_BL_135_run_folder_records_override(tmp_path, monkeypatch, capsys):
    harness = RunHarness(tmp_path, monkeypatch)
    overrides = tmp_path / "mine.json"
    overrides.write_text(json.dumps({"whitePoint.covered": 0.4, "tone.key": 0.09}), encoding="utf-8")
    assert harness.run("--tunables", str(overrides), "--seed", "7", "--tag", "trial") == 0
    printed = json.loads(capsys.readouterr().out)
    run = Path(printed["runFolderWsl"])
    assert run == harness.local / "Sunroom" / "compare" / "20261207-010203-trial"
    copy = run / "tunables-override.json"
    assert json.loads(copy.read_text(encoding="utf-8")) == {"whitePoint.covered": 0.4, "tone.key": 0.09}
    assert json.loads((run / "seed.json").read_text(encoding="utf-8")) == {"seed": 7}
    report = json.loads((run / "report.json").read_text(encoding="utf-8"))
    assert report["tunablesOverride"] == {"whitePoint.covered": 0.4, "tone.key": 0.09} and report["seed"] == 7
    # every render (glow on, off, dark) got the run's own copy, which was there before the first render, and the seed
    assert [(case, name, glow) for case, name, glow, *_ in harness.renders] == [  # the cases in id order
        ("example7", "gpu", "on"), ("example7-lamps-day", "gpu", "on"), ("example7-lamps-day", "gpu-noglow", "off"),
        ("example7-lamps-day", "gpu-darkglow", "dark")]
    for *_, settings, text in harness.renders:
        assert settings == {"tunables": str(copy), "seed": 7}
        assert json.loads(text) == {"whitePoint.covered": 0.4, "tone.key": 0.09}


def test_BL_135_a_plain_run_records_no_override_and_asks_for_none(tmp_path, monkeypatch, capsys):
    harness = RunHarness(tmp_path, monkeypatch)
    assert harness.run() == 0
    run = Path(json.loads(capsys.readouterr().out)["runFolderWsl"])
    assert run.name == "20261207-010203"  # no tag: the name is as before
    assert json.loads((run / "tunables-override.json").read_text(encoding="utf-8")) == {}
    assert json.loads((run / "seed.json").read_text(encoding="utf-8")) == {"seed": None}
    report = json.loads((run / "report.json").read_text(encoding="utf-8"))
    assert report["tunablesOverride"] == {} and report["seed"] is None
    assert [settings for *_, settings, _text in harness.renders] == [{}] * 4  # no --tunables, no --seed: as today


def test_BL_135_a_bad_override_stops_the_run_before_any_render(tmp_path, monkeypatch, capsys):
    harness = RunHarness(tmp_path, monkeypatch)
    for text, naming in ((json.dumps({"tone.nonsense": 1}), "tone.nonsense"),
                         (json.dumps({"tone.key": "high"}), "tone.key"),
                         ("[1, 2]", "mine.json")):
        (tmp_path / "mine.json").write_text(text, encoding="utf-8")
        with pytest.raises(SystemExit) as stop:
            harness.run("--tunables", str(tmp_path / "mine.json"))
        assert stop.value.code == 2 and naming in capsys.readouterr().err
    with pytest.raises(SystemExit) as stop:
        harness.run("--seed", str(2 ** 32))
    assert stop.value.code == 2 and "seed" in capsys.readouterr().err
    with pytest.raises(SystemExit) as stop:
        harness.run("--tag", "no/slash")
    assert stop.value.code == 2 and "--tag" in capsys.readouterr().err
    assert harness.renders == [] and not (harness.local / "Sunroom" / "compare").exists()


def test_BL_135_the_run_settings_options_are_for_rendering_runs_only(tmp_path, monkeypatch, capsys):
    harness = RunHarness(tmp_path, monkeypatch)
    for option, value in (("--tunables", str(tmp_path / "mine.json")), ("--seed", "1"), ("--tag", "x")):
        for mode in (["--summary", str(tmp_path)], ["--calibration", "--from", str(tmp_path)]):
            with pytest.raises(SystemExit) as stop:
                compare.main([*mode, option, value])
            assert stop.value.code == 2 and option in capsys.readouterr().err
    assert harness.renders == []


def test_BL_135_calibration_runs_take_the_tag_and_keep_their_folder_name(tmp_path, monkeypatch, capsys):
    harness = RunHarness(tmp_path, monkeypatch)
    for case_id in ("example7-lamps-day", "example7"):
        (harness.cases / case_id / compare.PATCHES_FILE).write_text(
            json.dumps({"lights": [], "room": ROOM, "patches": []}), encoding="utf-8")
    harness.run("--calibration", "--cases", "example7")
    assert Path(json.loads(capsys.readouterr().out)["runFolderWsl"]).name == "20261207-010203-calibration"
    assert [settings for *_, settings, _text in harness.renders] == [{}]


def summary_run(tmp_path, override=None):
    """A run folder with one case, and the `--summary` of it with `look_summary` replaced by a recorder."""
    run = tmp_path / "run"
    write_look_case(run, "modern-flat", np.full((*SMALL, 3), 0.4), srgb8(np.full((*SMALL, 3), 0.4)), sun=True)
    if override is not None:
        (run / "tunables-override.json").write_text(json.dumps(override), encoding="utf-8")
    return run


def test_BL_135_summary_uses_run_override(tmp_path, monkeypatch, capsys):
    run = summary_run(tmp_path, {"tone.key": 0.09, "tone.adaptation": 0.5})
    seen = []

    def look_summary(run_folder, tunables, no_sky=None, previous=None):
        seen.append(tunables)
        return {"failed": [], "cases": ["modern-flat"]}

    monkeypatch.setattr(compare, "look_summary", look_summary)
    assert compare.main(["--summary", str(run)]) == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["tunablesOverride"] == {"tone.key": 0.09, "tone.adaptation": 0.5}
    assert seen[0]["tone"]["key"] == 0.09 and seen[0]["tone"]["adaptation"] == 0.5
    assert seen[0]["tone"]["referenceLuminance"] == TUNABLES_FOR_LOOK["tone"]["referenceLuminance"]  # the rest as is
    assert TUNABLES_FOR_LOOK["tone"]["key"] != 0.09  # the repo's tunables were not changed


def test_BL_135_summary_without_override_unchanged(tmp_path, monkeypatch, capsys):
    run = summary_run(tmp_path)
    seen = []

    def look_summary(run_folder, tunables, no_sky=None, previous=None):
        seen.append(tunables)
        return {"failed": []}

    monkeypatch.setattr(compare, "look_summary", look_summary)
    assert compare.main(["--summary", str(run)]) == 0
    assert seen == [TUNABLES_FOR_LOOK]
    assert json.loads(capsys.readouterr().out)["tunablesOverride"] == {}
    # the real summary of such a folder reads the same figures with or without an empty override file
    monkeypatch.undo()
    plain = compare.look_summary(run, TUNABLES_FOR_LOOK)
    (run / "tunables-override.json").write_text("{}", encoding="utf-8")
    assert compare.main(["--summary", str(run)]) == (1 if plain["failed"] else 0)
    printed = json.loads(capsys.readouterr().out)
    assert printed.pop("tunablesOverride") == {}
    assert printed == json.loads(json.dumps(compare._json_safe(plain)))


def test_BL_135_summary_with_a_bad_run_override_names_the_key(tmp_path, capsys):
    run = summary_run(tmp_path, {"tone.nonsense": 1})
    with pytest.raises(SystemExit) as stop:
        compare.main(["--summary", str(run)])
    assert stop.value.code == 2 and "tone.nonsense" in capsys.readouterr().err



# ---- Plan 9 (8 Dec 2026, BL-157): the glass layer of measure.npz, when there is one ----

def glazed_case(green_block=True):
    """A white room under a near-neutral sun with a block (top-left quarter) whose DIRECT/ALBEDO is green: the lawn seen
    through a window. Returns (radiance, direct, albedo, emission, indirect, glass) with the glass covering the block."""
    sun = colorimetry.white_at(5600, 0.001).astype(np.float32)
    radiance, (direct, albedo, emission) = lit_room(albedo=(0.7, 0.7, 0.7), light=sun)
    glass = np.zeros(SMALL, dtype=np.float32)
    glass[: SMALL[0] // 2, : SMALL[1] // 2] = 1.0
    if green_block:
        block = glass > 0
        albedo[block] = (0.10, 0.14, 0.08)
        direct[block] = np.float32([0.10, 0.20, 0.03]) * np.float32(400.0)
    indirect = albedo * sun * np.float32(5.0)
    return radiance, direct, albedo, emission, indirect, glass


def test_AC_13_1_the_summary_reads_the_glass_layer(tmp_path):
    radiance, direct, albedo, emission, indirect, glass = glazed_case()
    write_case(tmp_path, "room", radiance, warm(), metered=40.0, layers=(direct, albedo, emission, indirect, glass))
    measured = compare.look_summary(tmp_path, TUNABLES_FOR_LOOK)["whitePoint"]["room"]["measured"]
    expected = white_point.meter(direct, albedo, emission, radiance, None, None, TUNABLES_FOR_LOOK, indirect=indirect,
                                 daylight=True, glass_mask=glass)
    unmasked = white_point.meter(direct, albedo, emission, radiance, None, None, TUNABLES_FOR_LOOK, indirect=indirect,
                                 daylight=True)
    assert measured["rgb"] == pytest.approx(expected.white.tolist(), abs=1e-6)
    assert colorimetry.delta_uv(expected.white, unmasked.white) > 0.005  # the block left out


def test_AC_13_1_an_old_measure_npz_is_measured_as_before(tmp_path):
    """Review Focus 3: a measure.npz without `glass` (every run before renderer 0.10.0) gives the 0.9.0 computation."""
    radiance, direct, albedo, emission, indirect, _ = glazed_case()
    write_case(tmp_path, "room", radiance, warm(), metered=40.0, layers=(direct, albedo, emission, indirect))
    measured = compare.look_summary(tmp_path, TUNABLES_FOR_LOOK)["whitePoint"]["room"]["measured"]
    expected = white_point.meter(direct, albedo, emission, radiance, None, None, TUNABLES_FOR_LOOK, indirect=indirect,
                                 daylight=True)
    assert measured["rgb"] == pytest.approx(expected.white.tolist(), abs=1e-6)


# ---- P2-10 (BL-190, BL-186): [TH-50] is the patch median of the light layers, not the denoised patch mean ----

def with_firefly(base, value, at=(1, 1)):
    """The fill of one patch box: `base` everywhere but the pixel `at`, which is `value`."""
    def fill(box):
        box[...] = base
        box[at] = value
    return fill


def measured_lamp_run(tmp_path, home="calib-lamp-bare"):
    """A lamp home with measure.npz in both renders. Glow on and off have equal direct and indirect layers, but for one
    firefly pixel of the 4 x 4 ceiling patch in the glow-on indirect layer (BL-190: the stop-glass's double-counted
    paths); the denoised images differ by 6.92 % there, as the gate's 14 Dec run read."""
    run = tmp_path / "run"
    layers = {"direct": {"ceiling": 0.03, "wall": 0.015}, "indirect": {"ceiling": 0.01, "wall": 0.005}}
    on_indirect = {"ceiling": with_firefly(0.01, 0.01 + 0.5 * 16 * 0.04), "wall": 0.005}
    write_lamp_home_folder(run, home, {"ceiling": 0.04, "wall": 0.02}, {"ceiling": 0.04 * 1.0692, "wall": 0.02},
                           measure={"on": (layers["direct"], on_indirect), "off": (layers["direct"], layers["indirect"])})
    return run


def test_TH_50_the_ratio_is_the_patch_median_of_direct_plus_indirect_and_one_firefly_does_not_move_it(tmp_path, capsys):
    run = measured_lamp_run(tmp_path)
    assert compare.main(["--calibration", "--from", str(run)]) == 0
    capsys.readouterr()
    saved = json.loads((run / "calibration.json").read_text(encoding="utf-8"))
    rows = {row["patch"]: row for row in saved["lampRows"]}
    ceiling = rows["ceiling"]
    assert set(ceiling) == LAMP_ROW_KEYS
    assert ceiling["measuredBy"] == "layers-median" and ceiling["note"] == ""
    assert ceiling["ratio"] == pytest.approx(1.0, abs=1e-6) and ceiling["within"] is True
    assert ceiling["on"] == pytest.approx(0.04, abs=1e-6) and ceiling["off"] == pytest.approx(0.04, abs=1e-6)
    # today's figure, the denoised patch mean's ratio, stays beside it and is never marked
    assert ceiling["denoisedRatio"] == pytest.approx(1.0692, abs=1e-6)
    # the patch mean of the same layers would have failed: one pixel at 0.36 among 15 at 0.04 is 1.5 times the
    # glow off's mean
    on = np.load(run / "calib-lamp-bare" / "gpu" / compare.MEASURE)
    off = np.load(run / "calib-lamp-bare" / compare.NO_GLOW / compare.MEASURE)
    box = np.s_[8:12, 8:12]
    mean_ratio = ((on["direct"] + on["indirect"])[box] @ compare._REC709).mean() / \
        ((off["direct"] + off["indirect"])[box] @ compare._REC709).mean()
    assert mean_ratio == pytest.approx(1.5, abs=0.01) and abs(mean_ratio - 1) > LAMP_BAR
    assert rows["wall"]["ratio"] == pytest.approx(1.0, abs=1e-6)


def test_TH_50_the_calibration_table_shows_both_figures_and_how_each_row_was_measured(tmp_path, capsys):
    run = measured_lamp_run(tmp_path)
    assert compare.main(["--calibration", "--from", str(run)]) == 0
    capsys.readouterr()
    table = (run / "calibration.md").read_text(encoding="utf-8")
    header = next(line for line in table.splitlines() if line.startswith("| Home"))
    assert "On / off" in header and "Denoised on / off" in header and "Measured by" in header
    line = next(line for line in table.splitlines() if line.startswith("| calib-lamp-bare | ceiling"))
    assert "1.000" in line and "1.069" in line and "layers-median" in line


def test_TH_50_lamp_rows_from_the_layers_medians_and_the_dim_share_is_judged_on_them():
    """lamp_rows reads each patch's `layers` figures when both renders have them: the ratio, on and off are theirs, and
    the denoised ratio is kept; the left-out rule (a patch under LAMP_PATCH_MIN_SHARE of the brightest) reads them too."""
    on = {"calib-lamp-bare": fake_lamp_home(ceiling=0.0316, wall=0.0004, layers={"ceiling": 0.0296, "wall": 0.0004})}
    off = {"calib-lamp-bare": fake_lamp_home(ceiling=0.0296, wall=0.0004, layers={"ceiling": 0.0296, "wall": 0.0004})}
    by = {row["patch"]: row for row in compare.lamp_rows(on, off)}
    assert by["ceiling"]["measuredBy"] == "layers-median" and by["ceiling"]["ratio"] == pytest.approx(1.0)
    assert by["ceiling"]["denoisedRatio"] == pytest.approx(0.0316 / 0.0296) and by["ceiling"]["within"] is True
    assert by["wall"]["within"] is None and "left out" in by["wall"]["leftOut"]


def test_TH_50_a_job_without_measure_npz_falls_back_to_the_denoised_mean_and_says_so(tmp_path, capsys):
    """An old run has no measure.npz: the row is today's denoised mean ratio, `measuredBy` "denoised-mean", a note says
    why, and it is not a note of the run (the exit code stays 0): an old calibration run still measures."""
    run = tmp_path / "run"
    write_lamp_home_folder(run, "calib-lamp-bare", {"ceiling": 0.04}, {"ceiling": 0.04 * 1.0692})
    assert compare.main(["--calibration", "--from", str(run)]) == 0
    assert json.loads(capsys.readouterr().out)["notes"] == []
    [row] = json.loads((run / "calibration.json").read_text(encoding="utf-8"))["lampRows"]
    assert row["measuredBy"] == "denoised-mean" and "measure.npz" in row["note"]
    assert row["ratio"] == pytest.approx(1.0692) and row["denoisedRatio"] == pytest.approx(1.0692)
    assert row["within"] is False
    # one render with the layers and one without is no pair of medians either
    layers = {"ceiling": 0.04}
    on_only = tmp_path / "half"
    write_lamp_home_folder(on_only, "calib-lamp-bare", {"ceiling": 0.04}, {"ceiling": 0.04},
                           measure={"on": (layers, layers), "off": (layers, layers)})
    (on_only / "calib-lamp-bare" / compare.NO_GLOW / compare.MEASURE).unlink()
    assert compare.main(["--calibration", "--from", str(on_only)]) == 0
    capsys.readouterr()
    [row] = json.loads((on_only / "calibration.json").read_text(encoding="utf-8"))["lampRows"]
    assert row["measuredBy"] == "denoised-mean" and compare.NO_GLOW in row["note"]


def test_TH_50_a_measure_npz_with_no_indirect_layer_is_an_old_renderers_and_falls_back(tmp_path, capsys):
    run = measured_lamp_run(tmp_path)
    for folder in ("gpu", compare.NO_GLOW):
        path = run / "calib-lamp-bare" / folder / compare.MEASURE
        with np.load(path) as layers:
            kept = {name: layers[name] for name in layers.files if name != "indirect"}
        np.savez(path, **kept)
    assert compare.main(["--calibration", "--from", str(run)]) == 0
    capsys.readouterr()
    rows = json.loads((run / "calibration.json").read_text(encoding="utf-8"))["lampRows"]
    assert {row["measuredBy"] for row in rows} == {"denoised-mean"}
    assert all("indirect" in row["note"] for row in rows)


def test_TH_50_a_measure_npz_of_another_size_than_its_render_is_a_note_not_a_wrong_patch(tmp_path, capsys):
    run = measured_lamp_run(tmp_path)
    path = run / "calib-lamp-bare" / "gpu" / compare.MEASURE
    with np.load(path) as layers:
        small = {name: layers[name][: HEIGHT // 2] for name in layers.files}
    np.savez(path, **small)
    assert compare.main(["--calibration", "--from", str(run)]) == 1
    assert "calib-lamp-bare" in json.loads(capsys.readouterr().out)["notes"][0]


# ---- P2-10 final review (14 Dec 2026): a bad measure.npz loses its layers only, and only lamp homes read them ----

def spoil_to_garbage(path):
    path.write_bytes(b"PK\x03\x04 not an archive")


def spoil_by_truncation(path):
    path.write_bytes(path.read_bytes()[: path.stat().st_size // 2])


@pytest.mark.parametrize("spoil", [spoil_to_garbage, spoil_by_truncation])
def test_TH_50_a_corrupt_measure_npz_loses_its_layers_and_the_run_goes_on(tmp_path, capsys, spoil):
    """np.load raises zipfile.BadZipFile on a truncated or garbage measure.npz: the case is still measured on its
    denoised patch means, `layers` None and `layersNote` naming the file, and a calibration run does not abort."""
    run = measured_lamp_run(tmp_path)
    folder = run / "calib-lamp-bare"
    spoil(folder / "gpu" / compare.MEASURE)
    case = compare.measure_case(folder)
    assert case["patches"] and all(patch["layers"] is None for patch in case["patches"].values())
    assert "gpu/measure.npz" in case["layersNote"] and "unreadable" in case["layersNote"]
    report = {"notes": []}
    assert compare.measure_case_safely(folder, report) is not None and report["notes"] == []
    assert compare.main(["--calibration", "--from", str(run)]) == 0
    assert json.loads(capsys.readouterr().out)["notes"] == []
    rows = json.loads((run / "calibration.json").read_text(encoding="utf-8"))["lampRows"]
    assert {row["measuredBy"] for row in rows} == {"denoised-mean"}
    assert all("unreadable" in row["note"] for row in rows)


def test_TH_50_a_bad_zip_from_anywhere_in_measuring_a_case_is_a_note_and_the_batch_goes_on(tmp_path, monkeypatch):
    """The backstop: should a BadZipFile come from elsewhere in `measure_case`, it is a note, as an OSError is."""
    def broken(folder, gpu="gpu"):
        raise zipfile.BadZipFile("File is not a zip file")
    monkeypatch.setattr(compare, "measure_case", broken)
    report = {"notes": []}
    assert compare.measure_case_safely(tmp_path / "calib-lamp-bare", report) is None
    assert len(report["notes"]) == 1 and "BadZipFile" in report["notes"][0]


def test_TH_50_the_layers_are_read_for_lamp_homes_only_so_a_non_lamp_homes_bad_layers_cost_nothing(tmp_path):
    """A non-lamp home's measure.npz is not read: one of another size than its final.npz, a ValueError for a lamp home
    (`..._is_a_note_not_a_wrong_patch`), no longer drops that home's SunFlow rows."""
    run = tmp_path / "run"
    layers = {"ceiling": 0.04}
    write_lamp_home_folder(run, "calib-point-0.5-white", {"ceiling": 0.04}, {"ceiling": 0.04},
                           measure={"on": (layers, layers), "off": (layers, layers)})
    path = run / "calib-point-0.5-white" / "gpu" / compare.MEASURE
    with np.load(path) as saved:
        small = {name: saved[name][: HEIGHT // 2] for name in saved.files}
    np.savez(path, **small)
    folder = run / "calib-point-0.5-white"
    assert not compare.is_lamp_home(folder.name)
    report = {"notes": []}
    case = compare.measure_case_safely(folder, report)
    assert case is not None and report["notes"] == []
    assert set(case["patches"]) == {"ceiling"} and case["patches"]["ceiling"]["layers"] is None
    assert case["patches"]["ceiling"]["sunflow"] is not None and "lamp homes only" in case["layersNote"]
    # the lamp home of the same files is still a note: its layers are read, and they do not fit
    lamp = run / "calib-lamp-bare"
    shutil.copytree(folder, lamp)
    assert compare.measure_case_safely(lamp, report) is None and "calib-lamp-bare" in report["notes"][0]
