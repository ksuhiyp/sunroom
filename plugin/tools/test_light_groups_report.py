# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The light-group report (BL-115, Plan 9 Task 5): how much of each kind of light reaches the floor under the furniture, as
against the open floor nearby. Synthetic arrays; the Windows renders are `light_groups.py render`'s."""
import hashlib
import json
import re
import struct
import sys
import warnings
from pathlib import Path

import numpy as np
import pytest

import light_groups

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "render-core" / "tests"))
import fixturegen  # noqa: E402  (pack_glb: a .glb container)
from sunroom_render import glb as glb_reader  # noqa: E402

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
    """The same irradiance on a floor of albedo 0.5 under and 0.42 in the open reads radiance 1.0 and 0.84: dip 1."""
    albedo = plane(0.5, 0.42)
    result = light_groups.report({"sun": plane(1.0, 0.84)}, albedo, BOXES)
    assert result["groups"]["sun"]["dip"] == pytest.approx(1.0)
    assert result["groups"]["sun"]["irradianceUnder"] == pytest.approx(2.0)


def test_boxes_on_floors_of_different_albedo_are_refused_beyond_25_percent():
    """A dip between two different materials is the material's, not a shadow: the boxes' mean albedos may differ by at
    most `MAX_ALBEDO_DIFFERENCE` (the larger over the smaller, less 1)."""
    assert light_groups.MAX_ALBEDO_DIFFERENCE == pytest.approx(0.25)
    light_groups.report({"sun": plane(1.0, 2.0)}, plane(0.5, 0.41), BOXES)  # 22 %: fine
    with pytest.raises(ValueError, match="albedo"):
        light_groups.report({"sun": plane(1.0, 2.0)}, plane(0.5, 0.39), BOXES)  # 28 %
    with pytest.raises(ValueError, match="albedo"):
        light_groups.report({"sun": plane(1.0, 2.0)}, plane(0.39, 0.5), BOXES)  # either way round


def test_the_albedo_is_pooled_over_the_channels_so_a_channel_near_zero_does_not_blow_up_the_irradiance():
    """A floor with a blue albedo of 0.001 and a little blue light more than a white light's (0.01): the pooled irradiance is
    (3 * 1.001 + 0.01) / 1.001 = 3.0099; dividing channel by channel gives (3 + 3 + 13) / 3 = 6.33 (blue: 0.013 / 0.001)."""
    albedo = np.empty(SHAPE, dtype=np.float32)
    albedo[..., 0], albedo[..., 1], albedo[..., 2] = 0.6, 0.4, 0.001
    radiance = albedo * 3.0  # a white light of irradiance 3 on every channel
    radiance[..., 2] += 0.01
    result = light_groups.report({"sun": radiance}, albedo, BOXES)
    assert result["groups"]["sun"]["irradianceOpen"] == pytest.approx(3.01, rel=1e-3)
    assert result["groups"]["sun"]["irradianceOpen"] < 4.0  # not 6.33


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
    result = light_groups.report({"sun": plane(1.0, 2.0)}, plane(0.5, 0.45), BOXES)
    assert result["boxes"] == {"under": [0, 0, 4, 4], "open": [4, 0, 8, 4]}
    assert result["albedo"]["under"] == pytest.approx(0.5) and result["albedo"]["open"] == pytest.approx(0.45)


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


def test_contact_boxes_json_names_the_four_cases_with_two_boxes_the_piece_to_strip_and_the_day_seen():
    boxes = json.loads((Path(__file__).with_name("contact_boxes.json")).read_text(encoding="utf-8"))
    assert set(boxes) == {"modern-flat", "tiny-flat-35m2", "example7-night", "modern-office"}
    for case, entry in boxes.items():
        assert set(entry) == {"under", "open", "strip", "seen"}, case
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", entry["seen"]), case
        assert entry["strip"] and all(isinstance(name, str) and name for name in entry["strip"]), case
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


def test_the_dip_and_its_standard_error_have_the_exact_values_of_a_known_case():
    """Under: pixels alternate 1 and 3 (mean 2, population SD 1, SE 1 / sqrt(16) = 0.25); open: 4 everywhere (SE 0). The dip is
    2 / 4 = 0.5 and its SE by first-order propagation 0.5 * sqrt((0.25 / 2) ** 2 + 0) = 0.0625. The albedo of 1/3 per channel
    makes the pooled albedo 1, so the irradiance is the radiance summed over the channels."""
    radiance = np.full(SHAPE, 4.0 / 3.0, dtype=np.float64)
    under = np.full((4, 4), 1.0)
    under[(np.indices((4, 4)).sum(axis=0) % 2) == 1] = 3.0
    radiance[:, :4] = (under / 3.0)[..., None]
    result = light_groups.report({"sun": radiance}, floor(1.0 / 3.0), BOXES)
    sun = result["groups"]["sun"]
    assert sun["irradianceUnder"] == pytest.approx(2.0, rel=1e-6) and sun["irradianceOpen"] == pytest.approx(4.0, rel=1e-6)
    assert sun["dip"] == pytest.approx(0.5, rel=1e-6)
    assert sun["dipSE"] == pytest.approx(0.0625, rel=1e-5)
    assert result["total"]["dipSE"] == pytest.approx(0.0625, rel=1e-5)


def test_a_measure_file_without_the_indirect_layer_is_refused_with_a_clear_message(tmp_path):
    """measure.npz gains `indirect` in renderer 0.5.0: an older file has none, and the report says so, not `KeyError`."""
    folder = tmp_path / "old"
    folder.mkdir()
    np.savez(folder / "measure.npz", direct=plane(1.0, 1.0), albedo=floor(), emission=np.zeros(SHAPE, np.float32),
             group_sun=plane(1.0, 1.0))
    boxes = tmp_path / "boxes.json"
    boxes.write_text(json.dumps({"old": BOXES}), encoding="utf-8")
    with pytest.raises(ValueError, match="indirect.*0.5.0|0.5.0.*indirect"):
        light_groups.report_folder(tmp_path, boxes)


# ---- strip: a package without one piece of furniture ----

def _node_package(folder: Path, name: str = "scene") -> Path:
    """A package of a root `SH3D_world` (node 0) with a camera (1), a floor (2) and two pieces of furniture, `chair` (3, which has
    a child `chair leg` with a mesh of its own, 5) and `table` (4), each a triangle at its own place; the root's child list is
    [1, 2, 3, 4]. Returns the package's JSON path."""
    def tri(x: float, z: float) -> list:
        return [[x, 0.0, z], [x + 1.0, 0.0, z], [x, 1.0, z]]
    positions = [tri(0.0, 0.0), tri(10.0, 0.0), tri(20.0, 0.0), tri(30.0, 0.0)]  # floor, chair, table, chair leg
    binary = b"".join(np.array(p, dtype="<f4").tobytes() for p in positions) + np.array([0, 1, 2], dtype="<u2").tobytes() + b"\0\0"
    views = [{"buffer": 0, "byteOffset": 36 * i, "byteLength": 36} for i in range(4)] + [
        {"buffer": 0, "byteOffset": 144, "byteLength": 6}]
    accessors = [{"bufferView": i, "componentType": 5126, "count": 3, "type": "VEC3",
                  "min": [min(c[a] for c in positions[i]) for a in range(3)],
                  "max": [max(c[a] for c in positions[i]) for a in range(3)]} for i in range(4)] + [
        {"bufferView": 4, "componentType": 5123, "count": 3, "type": "SCALAR"}]
    document = {
        "asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}],
        "nodes": [{"name": "SH3D_world", "children": [1, 2, 3, 4]}, {"name": "camera", "camera": 0}, {"name": "floor", "mesh": 0},
                  {"name": "chair", "mesh": 1, "children": [5]}, {"name": "table", "mesh": 2},
                  {"name": "chair leg", "mesh": 3}],
        "cameras": [{"type": "perspective", "perspective": {"yfov": 0.8, "znear": 0.1}}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": i}, "indices": 4}]} for i in range(4)],
        "accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": len(binary)}],
    }
    folder.mkdir(parents=True, exist_ok=True)
    glb = fixturegen.pack_glb(document, binary)
    (folder / f"{name}.glb").write_bytes(glb)
    package = {"contractVersion": "1.0", "gltf": {"uri": f"{name}.glb", "sha256": hashlib.sha256(glb).hexdigest(), "rootNode": 0},
               "objects": [{"id": "chair", "type": "furniture", "nodes": [3, 5]}], "note": "not touched"}
    path = folder / f"{name}.sh3d_render.json"
    path.write_text(json.dumps(package, indent=1), encoding="utf-8")
    return path


def _drawn_nodes(glb_path: Path, root: int = 0) -> set[int]:
    return {primitive.node for primitive in glb_reader.read_glb(glb_path, root).primitives}


def test_strip_removes_the_named_piece_and_what_hangs_below_it(tmp_path):
    package = _node_package(tmp_path / "in")
    out = tmp_path / "out"
    assert light_groups.main(["strip", str(package), "--node", "chair", "--out", str(out)]) == 0
    assert _drawn_nodes(package.with_name("scene.glb")) == {2, 3, 4, 5}
    assert _drawn_nodes(out / "scene.glb") == {2, 4}  # the chair and its leg are gone, the floor and the table are not


def test_strip_leaves_the_geometry_the_binary_chunk_and_the_package_as_they_were_but_the_hash(tmp_path):
    package = _node_package(tmp_path / "in")
    out = tmp_path / "out"
    light_groups.main(["strip", str(package), "--node", "chair", "--out", str(out)])
    before, after = package.with_name("scene.glb").read_bytes(), (out / "scene.glb").read_bytes()
    _, binary_before = glb_reader.split_chunks(before)
    _, binary_after = glb_reader.split_chunks(after)
    assert binary_after == binary_before  # the vertex and index data are byte for byte the same
    kept = {p.node: p.positions for p in glb_reader.read_glb(package.with_name("scene.glb"), 0).primitives}
    now = {p.node: p.positions for p in glb_reader.read_glb(out / "scene.glb", 0).primitives}
    assert all(np.array_equal(now[node], kept[node]) for node in now)
    # the package differs in the hash alone
    original = json.loads(package.read_text(encoding="utf-8"))
    stripped = json.loads((out / package.name).read_text(encoding="utf-8"))
    assert stripped["gltf"]["sha256"] == hashlib.sha256(after).hexdigest() != original["gltf"]["sha256"]
    original["gltf"]["sha256"] = stripped["gltf"]["sha256"]
    assert stripped == original
    # the glTF document differs in the root's child list alone (and a name with an accent is still one)
    document_before, document_after = glb_reader.split_chunks(before)[0], glb_reader.split_chunks(after)[0]
    document_before["nodes"][0]["children"] = [1, 2, 4]
    assert document_after == document_before and before != after


def test_strip_names_several_pieces_and_refuses_unknown_ambiguous_or_forbidden_names(tmp_path):
    package = _node_package(tmp_path / "in")
    out = tmp_path / "out"
    light_groups.main(["strip", str(package), "--node", "chair,table", "--out", str(out)])
    assert _drawn_nodes(out / "scene.glb") == {2}
    for bad, message in (("sofa", "no node"), ("SH3D_world", "root"), ("camera", "camera"), ("floor,floor", "twice")):
        with pytest.raises(ValueError, match=message):
            light_groups.strip_package(package, bad.split(","), tmp_path / "bad")
    assert not (tmp_path / "bad").exists()  # nothing is written for a refused strip
    with pytest.raises(ValueError, match="source"):
        light_groups.strip_package(package, ["chair"], package.parent)  # never write over the package's own folder


def test_a_stripped_real_package_loads_through_the_renderers_own_contract_and_has_one_piece_less(tmp_path):
    """The schema, the hash check and the glb reader of the renderer accept the stripped fixture room, which has no glass."""
    from sunroom_render import contract
    package = fixturegen.make_package(tmp_path / "in")
    whole = contract.load_package(package)
    out = light_groups.strip_package(package, ["glass"], tmp_path / "out")
    stripped = contract.load_package(out)  # the sha256 and the schema are checked on the way
    assert out.name == package.name and (tmp_path / "out" / "room.glb").is_file()
    assert len(stripped.gltf.primitives) == len(whole.gltf.primitives) - 1
    assert {p.node for p in whole.gltf.primitives} - {p.node for p in stripped.gltf.primitives} == {4}  # the node named "glass"
    glb_bytes = (tmp_path / "out" / "room.glb").read_bytes()
    assert len(glb_bytes) == struct.unpack_from("<I", glb_bytes, 8)[0] and len(glb_bytes) % 4 == 0


# ---- shade: the same floor with and without the piece ----

def seed_pair(with_value: float, without_value: float, albedo_with: float = 0.5, albedo_without: float = 0.5) -> dict:
    """`light_groups.shade` of one seed: a sun group whose radiance is `with_value` with the piece and `without_value` without."""
    return light_groups.shade({"sun": plane(with_value, with_value)}, {"sun": plane(without_value, without_value)},
                              floor(albedo_with), floor(albedo_without), [0, 0, 4, 4])


def test_half_the_light_with_the_piece_gives_a_shade_of_one_half():
    result = light_groups.shade_seeds([seed_pair(1.0, 2.0)])
    assert result["groups"]["sun"]["shade"] == pytest.approx(0.5)
    assert result["total"]["shade"] == pytest.approx(0.5)
    assert result["groups"]["sun"]["irradianceWith"] == pytest.approx(2.0) and result["groups"]["sun"]["irradianceWithout"] == pytest.approx(4.0)
    assert result["groups"]["sun"]["shadeSE"] is None and result["seeds"] == 1  # one seed has no spread


def test_the_shade_is_the_mean_of_the_seeds_ratios_with_their_standard_error_across_seeds():
    """Ratios 0.4, 0.5 and 0.6: mean 0.5, sample SD 0.1, SE 0.1 / sqrt(3) = 0.05774."""
    result = light_groups.shade_seeds([seed_pair(0.8, 2.0), seed_pair(1.0, 2.0), seed_pair(1.2, 2.0)])
    sun = result["groups"]["sun"]
    assert sun["shade"] == pytest.approx(0.5) and sun["shadeSE"] == pytest.approx(0.1 / np.sqrt(3.0), rel=1e-6)
    assert sun["shadeOfMeans"] == pytest.approx(0.5) and result["seeds"] == 3
    assert result["total"]["shadeSE"] == pytest.approx(0.1 / np.sqrt(3.0), rel=1e-6)


def test_the_shade_divides_by_the_albedo_and_looks_only_at_the_under_box():
    """1.0 over albedo 0.5 with the piece and 1.1 over 0.55 without it is the same irradiance: shade 1. The right half of the
    frame (50 and 7) is the open floor's and is not read."""
    pair = light_groups.shade({"sun": plane(1.0, 50.0)}, {"sun": plane(1.1, 7.0)}, floor(0.5), floor(0.55), [0, 0, 4, 4])
    assert light_groups.shade_seeds([pair])["groups"]["sun"]["shade"] == pytest.approx(1.0)


def test_a_group_with_no_light_without_the_piece_has_no_shade_and_the_total_adds_the_groups():
    seeds = [light_groups.shade({"sun": plane(0.0, 0.0), "sky": plane(1.0, 1.0)}, {"sun": plane(0.0, 0.0), "sky": plane(2.0, 2.0)},
                                floor(), floor(), [0, 0, 4, 4])]
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        result = light_groups.shade_seeds(seeds)
    assert result["groups"]["sun"]["shade"] is None and result["groups"]["sky"]["shade"] == pytest.approx(0.5)
    assert result["total"]["shade"] == pytest.approx(0.5)
    json.dumps(result, allow_nan=False)


def test_a_box_that_is_not_the_same_floor_in_both_renders_is_refused():
    """The piece sat on the box in one render (its albedo is not the floor's) or the box is mostly no surface."""
    with pytest.raises(ValueError, match="albedo"):
        seed_pair(1.0, 2.0, albedo_with=0.2, albedo_without=0.5)
    albedo = floor()
    albedo[:3, :4] = 0.0
    with pytest.raises(ValueError, match="no albedo"):
        light_groups.shade({"sun": plane(1.0, 1.0)}, {"sun": plane(2.0, 2.0)}, albedo, floor(), [0, 0, 4, 4])


def write_seeds(folder: Path, case: str, values: dict[int, tuple], albedo=None) -> None:
    """Seed folders `folder/case/seed-N/` each with a measure.npz: `values[N]` is (sun under, sun open, indirect under, indirect open)."""
    for seed, (sun_u, sun_o, ind_u, ind_o) in values.items():
        groups = {kind: np.zeros(SHAPE, np.float32) for kind in light_groups.GROUP_KINDS}
        groups["sun"] = plane(sun_u, sun_o)
        write_case(folder / case / f"seed-{seed}", groups, direct=plane(sun_u, sun_o), indirect=plane(ind_u, ind_o),
                   albedo=floor() if albedo is None else albedo, film=sum(groups.values()))


def test_the_folder_report_with_a_without_folder_reads_each_seed_and_gives_the_shade_and_the_two_box_dip(tmp_path):
    write_seeds(tmp_path / "with", "flat", {1: (0.8, 2.0, 0.5, 1.0), 7: (1.0, 2.0, 0.5, 1.0), 11: (1.2, 2.0, 0.5, 1.0)})
    write_seeds(tmp_path / "without", "flat", {1: (2.0, 2.0, 1.0, 1.0), 7: (2.0, 2.0, 1.0, 1.0), 11: (2.0, 2.0, 1.0, 1.0)})
    boxes = tmp_path / "boxes.json"
    boxes.write_text(json.dumps({"flat": dict(BOXES, strip=["chair"])}), encoding="utf-8")
    flat = light_groups.report_folder(tmp_path / "with", boxes, without=tmp_path / "without")["cases"]["flat"]
    assert flat["seeds"] == [1, 7, 11] and flat["strip"] == ["chair"]
    assert flat["shade"]["groups"]["sun"]["shade"] == pytest.approx(0.5)
    assert flat["shade"]["groups"]["sun"]["shadeSE"] == pytest.approx(0.1 / np.sqrt(3.0), rel=1e-5)
    assert flat["shade"]["layers"]["indirect"]["shade"] == pytest.approx(0.5)
    assert flat["shade"]["layers"]["direct"]["shade"] == pytest.approx(0.5)
    assert flat["shade"]["total"]["shade"] == pytest.approx(0.5)
    assert flat["groups"]["sun"]["dip"] == pytest.approx(0.5)  # the two-box dip, on the seeds' mean: (0.8 + 1.0 + 1.2) / 3 over 2.0
    json.dumps(flat, allow_nan=False)


def test_the_folder_report_without_a_matching_render_says_which_one_is_missing(tmp_path):
    write_seeds(tmp_path / "with", "flat", {1: (1.0, 2.0, 0.5, 1.0)})
    write_seeds(tmp_path / "without", "flat", {7: (2.0, 2.0, 1.0, 1.0)})
    boxes = tmp_path / "boxes.json"
    boxes.write_text(json.dumps({"flat": dict(BOXES, strip=["chair"]), "other": dict(BOXES, strip=["x"])}), encoding="utf-8")
    result = light_groups.report_folder(tmp_path / "with", boxes, without=tmp_path / "without")["cases"]
    assert "seed" in result["flat"]["shadeError"] and result["flat"]["groups"]["sun"]["dip"] == pytest.approx(0.5)
    assert result["other"]["error"].startswith("not rendered")


def test_the_render_command_takes_a_seed_and_the_report_command_a_without_folder(tmp_path, capsys):
    command = light_groups.render_command("r", "s", "standard", seed=11)
    assert command[command.index("--seed") + 1] == "11"
    assert "--seed" not in light_groups.render_command("r", "s", "standard")
    write_seeds(tmp_path / "with", "flat", {1: (1.0, 2.0, 0.5, 1.0)})
    write_seeds(tmp_path / "without", "flat", {1: (2.0, 2.0, 1.0, 1.0)})
    boxes = tmp_path / "boxes.json"
    boxes.write_text(json.dumps({"flat": dict(BOXES, strip=["chair"])}), encoding="utf-8")
    assert light_groups.main(["report", str(tmp_path / "with"), "--boxes", str(boxes), "--without", str(tmp_path / "without")]) == 0
    assert json.loads(capsys.readouterr().out)["cases"]["flat"]["shade"]["total"]["shade"] == pytest.approx(0.5)
