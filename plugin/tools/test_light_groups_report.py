# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The light-group report (BL-115, Plan 9 Task 5): how much of each kind of light reaches the floor under the furniture, as
against the open floor nearby. Synthetic arrays; the Windows renders are `light_groups.py render`'s."""
import json
import re
import warnings
from pathlib import Path

import numpy as np
import pytest

import light_groups

BOXES = {"under": [0, 0, 4, 4], "open": [4, 0, 8, 4], "seen": "2026-12-09"}
SHAPE = (4, 8, 3)  # height, width, channels: the under box is the left half, the open box the right half


def plane(under: float, open_: float, shape=SHAPE) -> np.ndarray:
    """An array of one value under the left half and another under the right half (every channel)."""
    array = np.empty(shape, dtype=np.float32)
    array[:, :4] = under
    array[:, 4:] = open_
    return array


def floor(albedo: float = 0.5, shape=SHAPE) -> np.ndarray:
    return np.full(shape, albedo, dtype=np.float32)


def test_a_group_twice_as_bright_on_open_as_under_gives_a_dip_of_one_half():
    result = light_groups.report({"sun": plane(1.0, 2.0)}, floor(), BOXES)
    assert result["groups"]["sun"]["dip"] == pytest.approx(0.5)
    assert result["total"]["dip"] == pytest.approx(0.5)


def test_shares_of_the_groups_sum_to_one_on_each_box():
    groups = {"room": plane(0.3, 0.4), "sun": plane(1.0, 2.0), "sky": plane(0.5, 0.5), "lamps": plane(0.0, 0.1)}
    result = light_groups.report(groups, floor(), BOXES)
    assert sum(g["shareOpen"] for g in result["groups"].values()) == pytest.approx(1.0)
    assert sum(g["shareUnder"] for g in result["groups"].values()) == pytest.approx(1.0)
    assert result["groups"]["sun"]["shareOpen"] == pytest.approx(2.0 / 3.0)
    assert result["groups"]["sun"]["shareUnder"] == pytest.approx(1.0 / 1.8)


def test_the_total_dip_is_the_shares_weighted_by_the_group_dips():
    groups = {"sun": plane(0.0, 3.0), "sky": plane(1.0, 1.0)}  # the sun is blocked under, the sky is not
    result = light_groups.report(groups, floor(), BOXES)
    assert result["groups"]["sun"]["dip"] == pytest.approx(0.0)
    assert result["groups"]["sky"]["dip"] == pytest.approx(1.0)
    assert result["total"]["dip"] == pytest.approx(1.0 / 4.0)


def test_an_all_zero_group_has_a_null_dip_and_raises_no_warning():
    groups = {"sun": plane(0.0, 0.0), "sky": plane(1.0, 2.0)}
    with warnings.catch_warnings():
        warnings.simplefilter("error")  # a division of 0 by 0 would warn
        with np.errstate(all="raise"):
            result = light_groups.report(groups, floor(), BOXES)
    assert result["groups"]["sun"]["dip"] is None
    assert result["groups"]["sun"]["shareOpen"] == 0.0 and result["groups"]["sun"]["shareUnder"] == 0.0
    assert result["groups"]["sky"]["shareOpen"] == pytest.approx(1.0)


def test_a_group_with_light_under_but_none_in_the_open_has_a_null_dip():
    """Under over 0 is undefined, not infinite: JSON cannot carry an infinity."""
    result = light_groups.report({"lamps": plane(1.0, 0.0), "sky": plane(1.0, 1.0)}, floor(), BOXES)
    assert result["groups"]["lamps"]["dip"] is None
    json.dumps(result, allow_nan=False)


def test_the_light_is_divided_by_the_albedo_so_a_darker_floor_is_not_a_shadow():
    """The same irradiance on a floor of albedo 0.5 under and 0.25 in the open reads radiance 1.0 and 0.5: dip 1."""
    albedo = plane(0.5, 0.25)
    result = light_groups.report({"sun": plane(1.0, 0.5)}, albedo, BOXES)
    assert result["groups"]["sun"]["dip"] == pytest.approx(1.0)
    assert result["groups"]["sun"]["irradianceUnder"] == pytest.approx(2.0)


def test_the_albedo_is_pooled_over_the_channels_so_a_channel_near_zero_does_not_blow_up_the_irradiance():
    """A floor with a blue albedo of 0.001: per-channel division would give a blue irradiance of 1000 times the red's."""
    albedo = np.empty(SHAPE, dtype=np.float32)
    albedo[..., 0], albedo[..., 1], albedo[..., 2] = 0.6, 0.4, 0.001
    radiance = albedo * 3.0  # a white light of irradiance 3 on every channel
    result = light_groups.report({"sun": radiance}, albedo, BOXES)
    assert result["groups"]["sun"]["irradianceOpen"] == pytest.approx(3.0, rel=1e-5)


def test_pixels_with_no_albedo_are_left_out_and_counted():
    albedo = floor()
    albedo[0, 0] = 0.0  # one pixel of the under box is not a surface (an emitter, the sky)
    radiance = plane(1.0, 2.0)
    radiance[0, 0] = 1000.0
    result = light_groups.report({"sun": radiance}, albedo, BOXES)
    assert result["pixels"] == {"under": 15, "open": 16}
    assert result["dropped"] == {"under": 1, "open": 0}
    assert result["groups"]["sun"]["dip"] == pytest.approx(0.5)


def test_a_box_that_is_mostly_no_albedo_is_refused_as_not_the_floor():
    albedo = floor()
    albedo[:3, :4] = 0.0
    with pytest.raises(ValueError, match="under"):
        light_groups.report({"sun": plane(1.0, 2.0)}, albedo, BOXES)


def test_a_box_outside_the_image_or_empty_is_refused():
    for box in ([0, 0, 4, 9], [6, 0, 12, 4], [3, 3, 3, 4], [-1, 0, 4, 4]):
        with pytest.raises(ValueError, match="open|under"):
            light_groups.report({"sun": plane(1.0, 2.0)}, floor(), {"under": [0, 0, 4, 4], "open": box})


def test_the_report_names_the_boxes_and_the_floor_albedo_of_each():
    result = light_groups.report({"sun": plane(1.0, 2.0)}, plane(0.5, 0.4), BOXES)
    assert result["boxes"] == {"under": [0, 0, 4, 4], "open": [4, 0, 8, 4]}
    assert result["albedo"]["under"] == pytest.approx(0.5) and result["albedo"]["open"] == pytest.approx(0.4)


def test_the_direct_and_indirect_layers_split_the_same_way_as_the_groups():
    """`report` takes any dict of radiance arrays: the layers `direct` and `indirect` split the total by how it came."""
    result = light_groups.report({"direct": plane(0.1, 1.0), "indirect": plane(2.0, 2.0)}, floor(), BOXES)
    assert result["groups"]["direct"]["dip"] == pytest.approx(0.1)
    assert result["groups"]["indirect"]["dip"] == pytest.approx(1.0)
    assert result["groups"]["indirect"]["shareOpen"] == pytest.approx(2.0 / 3.0)


# ---- the 8-group check and the sum ----

def groups_of(value: float = 1.0) -> dict:
    return {kind: np.full(SHAPE, value, dtype=np.float32) for kind in light_groups.GROUP_KINDS}


def test_the_group_check_passes_for_six_present_finite_non_negative_arrays():
    check = light_groups.check_groups(groups_of())
    assert check["ok"] is True
    assert check["missing"] == [] and check["negativePixels"] == 0 and check["nonFinitePixels"] == 0


def test_the_group_check_names_a_missing_group_a_negative_pixel_and_a_nan():
    groups = groups_of()
    del groups["sky"]
    groups["sun"][0, 0, 0] = -0.5
    groups["lamps"][1, 1, 2] = np.nan
    check = light_groups.check_groups(groups)
    assert check["ok"] is False
    assert check["missing"] == ["sky"]
    assert check["negativePixels"] == 1 and check["nonFinitePixels"] == 1
    assert check["minimum"] == pytest.approx(-0.5)


def test_the_sum_check_finds_no_residual_when_the_groups_add_up_to_the_film():
    groups = {"room": np.full(SHAPE, 0.25, np.float32), "sun": np.full(SHAPE, 0.5, np.float32),
              "sky": np.full(SHAPE, 0.25, np.float32)}
    check = light_groups.sum_check(groups, np.full(SHAPE, 1.0, np.float32))
    assert check["maxAbs"] == pytest.approx(0.0, abs=1e-7) and check["meanRelative"] == pytest.approx(0.0, abs=1e-7)


def test_the_sum_check_reports_a_light_that_fell_out_of_every_group():
    groups = {"sun": np.full(SHAPE, 0.5, np.float32)}
    film = np.full(SHAPE, 0.5, np.float32)
    film[0, 0] = 0.6  # a light no group claims
    check = light_groups.sum_check(groups, film)
    assert check["maxAbs"] == pytest.approx(0.1, abs=1e-6)
    assert check["meanRelative"] > 0.0
    assert check["film"] == pytest.approx(float(film.mean()))


# ---- the command, the boxes file and the report folder ----

def test_the_render_command_asks_for_the_measure_layers_and_the_light_groups():
    command = light_groups.render_command("C:\\r\\sunroom-render.cmd", "C:\\j\\scene.sh3d_render.json", "standard", denoise=False)
    assert command[:5] == ["cmd.exe", "/c", "call", "C:\\r\\sunroom-render.cmd", "render"]
    assert "--measure" in command and "--light-groups" in command and "--no-denoise" in command
    assert command[command.index("--preset") + 1] == "standard"
    assert "--no-glow" not in command and "--dark-glow" not in command
    denoised = light_groups.render_command("r", "s", "standard", denoise=True)
    assert "--no-denoise" not in denoised and "--denoise" not in denoised  # the package's own setting


def test_contact_boxes_json_names_the_four_cases_with_two_boxes_and_the_day_seen():
    boxes = json.loads((Path(__file__).with_name("contact_boxes.json")).read_text(encoding="utf-8"))
    assert set(boxes) == {"modern-flat", "tiny-flat-35m2", "example7-night", "modern-office"}
    for case, entry in boxes.items():
        assert set(entry) == {"under", "open", "seen"}, case
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", entry["seen"]), case
        for name in ("under", "open"):
            x0, y0, x1, y1 = entry[name]
            assert 0 <= x0 < x1 <= 1024 and 0 <= y0 < y1 <= 768, (case, name)
        u, o = entry["under"], entry["open"]
        assert u[2] <= o[0] or o[2] <= u[0] or u[3] <= o[1] or o[3] <= u[1], f"{case}: the boxes overlap"


def write_case(folder: Path, groups: dict, direct, indirect, albedo, film, done: dict | None = None) -> None:
    folder.mkdir(parents=True)
    np.savez(folder / "measure.npz", direct=direct, indirect=indirect, albedo=albedo,
             emission=np.zeros(SHAPE, np.float32), **{f"group_{kind}": array for kind, array in groups.items()})
    np.savez(folder / "final.npz", radiance=film)
    (folder / "done.json").write_text(json.dumps(done or {"type": "done", "device": "gpu", "samples": 64,
                                                         "times": {"denoise_s": 0.0}, "notes": []}), encoding="utf-8")


def test_the_folder_report_reads_each_cases_layers_and_prints_one_object(tmp_path):
    groups = {kind: np.zeros(SHAPE, np.float32) for kind in light_groups.GROUP_KINDS}
    groups["sun"], groups["sky"] = plane(0.0, 1.0), plane(0.5, 0.5)
    film = sum(groups.values())
    write_case(tmp_path / "flat", groups, direct=plane(0.0, 0.5), indirect=plane(0.5, 1.0), albedo=floor(), film=film)
    boxes = tmp_path / "boxes.json"
    boxes.write_text(json.dumps({"flat": BOXES, "missing": BOXES}), encoding="utf-8")
    result = light_groups.report_folder(tmp_path, boxes)
    flat = result["cases"]["flat"]
    assert flat["groups"]["sun"]["dip"] == pytest.approx(0.0)
    assert flat["groups"]["sky"]["dip"] == pytest.approx(1.0)
    assert flat["total"]["dip"] == pytest.approx(0.5 / 1.5)
    assert flat["layers"]["direct"]["dip"] == pytest.approx(0.0)
    assert flat["check"]["ok"] is True and flat["sum"]["maxAbs"] == pytest.approx(0.0, abs=1e-6)
    assert flat["done"]["device"] == "gpu" and flat["done"]["samples"] == 64
    assert result["cases"]["missing"] == {"error": "not rendered: no measure.npz in " + str(tmp_path / "missing")}
    json.dumps(result, allow_nan=False)


def test_the_folder_report_skips_the_sum_check_of_a_denoised_job(tmp_path):
    """final.npz of a denoised job is the denoised film, not the raw one the groups add up to."""
    groups = {kind: np.zeros(SHAPE, np.float32) for kind in light_groups.GROUP_KINDS}
    groups["sun"] = plane(1.0, 1.0)
    done = {"type": "done", "device": "gpu", "samples": 64, "times": {"denoise_s": 2.5}, "notes": []}
    write_case(tmp_path / "flat", groups, plane(1.0, 1.0), plane(0.0, 0.0), floor(), plane(0.9, 0.9), done)
    boxes = tmp_path / "boxes.json"
    boxes.write_text(json.dumps({"flat": BOXES}), encoding="utf-8")
    flat = light_groups.report_folder(tmp_path, boxes)["cases"]["flat"]
    assert flat["sum"] is None and "denoised" in flat["sumNote"]


def test_the_check_command_prints_the_check_and_the_sum_without_boxes(tmp_path, capsys):
    groups = {kind: np.zeros(SHAPE, np.float32) for kind in light_groups.GROUP_KINDS}
    groups["sun"], groups["room"] = plane(1.0, 1.0), plane(0.25, 0.25)
    write_case(tmp_path / "eight", groups, plane(1.0, 1.0), plane(0.0, 0.0), floor(), sum(groups.values()))
    assert light_groups.main(["check", str(tmp_path), "eight", "nothing"]) == 0
    printed = json.loads(capsys.readouterr().out)["cases"]
    assert printed["eight"]["check"]["ok"] is True and printed["eight"]["sum"]["maxAbs"] == pytest.approx(0.0, abs=1e-6)
    assert printed["eight"]["check"]["means"]["room"] == pytest.approx(0.25)
    assert printed["eight"]["check"]["empty"] == ["glow", "sky", "lamps", "ceiling"]
    assert printed["nothing"]["error"].startswith("not rendered")


def test_the_dip_comes_with_a_standard_error_that_is_zero_for_a_flat_floor_and_grows_with_noise():
    flat = light_groups.report({"sun": plane(1.0, 2.0)}, floor(), BOXES)["total"]
    assert flat["dipSE"] == pytest.approx(0.0, abs=1e-6)
    rng = np.random.default_rng(1)
    noisy = plane(1.0, 2.0) * rng.uniform(0.5, 1.5, SHAPE).astype(np.float32)
    total = light_groups.report({"sun": noisy}, floor(), BOXES)["total"]
    assert 0.0 < total["dipSE"] < 0.5 * total["dip"]
    # a group with no light anywhere has neither a dip nor an error to give
    zero = light_groups.report({"sun": plane(0.0, 0.0), "sky": plane(1.0, 1.0)}, floor(), BOXES)["groups"]["sun"]
    assert zero["dip"] is None and zero["dipSE"] is None
