# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""tools/bounce_room.py (BL-115): the test room of the bounced-light checks is a valid contract package with one mesh
light and no point light, its two floor probes lie in the image and apart, and the camera sees the floor in them
(CPU renders of 320 x 240 at the draft preset); the verdict on a set of ratios against an estimate, the ratio read from
a render's layers, and `run` end to end on the CPU at two seeds."""
import json
import sys
from pathlib import Path

import jsonschema
import numpy as np
import pyluxcore
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import bounce_room  # noqa: E402
from sunroom_render.config import load_config  # noqa: E402
from sunroom_render.contract import load_package  # noqa: E402
from sunroom_render.devices import Probe  # noqa: E402
from sunroom_render.engine import RenderJob, RenderRequest  # noqa: E402
from sunroom_render.scene_loader import build_scene  # noqa: E402

SCHEMA = json.loads(
    (Path(__file__).resolve().parents[2] / "schema" / "sh3d_render.schema.json").read_text(encoding="utf-8"))
CONFIG = load_config()
NO_GPU = Probe(luxcore=pyluxcore.Version(), devices=[], optix=False, notes=[])
LIGHTINGS = ("ceiling", "bounce")
FLOOR_ALBEDO = {"ceiling": bounce_room.CEILING_FLOOR_ALBEDO, "bounce": bounce_room.Room().reflectance}
ALBEDO_TOLERANCE = 0.01  # of the linear albedo a pixel of a probe may differ from the floor's
PROBE_SHARE_MIN = 0.95  # of a probe's pixels that must show the floor's albedo
MIN_BOX_PX = 4  # a probe's box is at least this many pixels on each side
ROW_MARGIN = 2  # rows either side of the far wall's foot that the projection test leaves out


def floor_material(package):
    (floor,) = [m for m in package.gltf.json["materials"] if m["name"] == "floor"]
    return floor["pbrMetallicRoughness"]["baseColorFactor"]


@pytest.fixture(scope="module")
def rendered(tmp_path_factory):
    """Each lighting's package rendered once on the CPU (draft, no denoise, --measure): its path and measure.npz."""
    renders = {}
    for lighting in LIGHTINGS:
        folder = tmp_path_factory.mktemp(lighting)
        path = bounce_room.make_room(folder, lighting)
        job = RenderJob(RenderRequest(path, device="cpu", preset="draft", denoise=False, measure=True),
                        lambda event: None, CONFIG, NO_GPU)
        result = job.run()
        assert result["type"] == "done", result
        with np.load(folder / "measure.npz") as layers:
            renders[lighting] = (path, {name: layers[name] for name in layers.files})
    return renders


@pytest.mark.parametrize("lighting", LIGHTINGS)
def test_room_package_is_valid(tmp_path, lighting):
    path = bounce_room.make_room(tmp_path, lighting)
    assert path == tmp_path / f"{lighting}.sh3d_render.json"
    jsonschema.Draft202012Validator(SCHEMA).validate(json.loads(path.read_text(encoding="utf-8")))
    package = load_package(path)  # the schema again, the .glb's hash, and the glTF read
    assert len(package.render["lights"]["mesh"]) == 1
    assert package.render["lights"]["point"] == []
    assert package.render["environment"]["sun"]["enabled"] is False
    assert package.render["environment"]["sky"]["mode"] == "none"
    assert (package.render["image"]["width"], package.render["image"]["height"]) == (320, 240)
    _, stats = build_scene(package, tmp_path, CONFIG)  # LuxCore takes the scene: the light matches geometry
    assert (stats.mesh_lights, stats.point_lights, stats.sun) == (1, 0, False)
    assert stats.notes == ()


@pytest.mark.parametrize("lighting", LIGHTINGS)
def test_the_light_faces_into_the_room(tmp_path, lighting):
    """LuxCore emits from the front face only: the ceiling light faces down, the cove strip faces up."""
    package = load_package(bounce_room.make_room(tmp_path, lighting))
    (light,) = package.render["lights"]["mesh"]
    assert light["visibleToCamera"] is False
    prims = [p for p in package.gltf.primitives if p.node == light["node"] and p.material == light["material"]]
    assert len(prims) == 1
    faces = prims[0].positions[prims[0].indices]
    geometric = np.cross(faces[:, 1] - faces[:, 0], faces[:, 2] - faces[:, 0])
    sign = {"ceiling": -1, "bounce": 1}[lighting]
    assert np.all(sign * geometric[:, 2] > 0) and np.all(sign * prims[0].normals[:, 2] > 0.99)


def test_floor_albedo_defaults_and_override(tmp_path):
    """None keeps the lighting's own floor (0.5 under the ceiling light, the reflectance in the bounce room); a number
    replaces it. The other surfaces are black under the ceiling light and the reflectance in the bounce room."""
    room = bounce_room.Room()
    for lighting, floor in (("ceiling", 0.5), ("bounce", room.reflectance)):
        assert floor_material(load_package(bounce_room.make_room(tmp_path / lighting, lighting)))[:3] == [floor] * 3
    assert floor_material(load_package(bounce_room.make_room(tmp_path / "c3", "ceiling", floor_albedo=0.3)))[:3] == [0.3] * 3
    assert floor_material(load_package(bounce_room.make_room(tmp_path / "b3", "bounce", floor_albedo=0.3)))[:3] == [0.3] * 3
    colours = {lighting: {m["name"]: m["pbrMetallicRoughness"]["baseColorFactor"][:3]
                          for m in load_package(bounce_room.make_room(tmp_path / f"all-{lighting}", lighting)).gltf.json["materials"]}
               for lighting in LIGHTINGS}
    assert all(c == [0, 0, 0] for name, c in colours["ceiling"].items() if name not in ("floor", "ground"))
    assert all(c == [room.reflectance] * 3 for name, c in colours["bounce"].items() if name != "ground")
    with pytest.raises(ValueError):
        bounce_room.make_room(tmp_path / "x", "sunny")


@pytest.mark.parametrize("lighting", LIGHTINGS)
def test_probe_boxes_lie_in_the_image_and_apart(tmp_path, lighting):
    path = bounce_room.make_room(tmp_path, lighting)
    boxes = bounce_room.probe_boxes(path)
    assert set(boxes) == {"under", "open"}
    for x0, y0, x1, y1 in boxes.values():
        assert 0 <= x0 and x1 <= 320 and 0 <= y0 and y1 <= 240
        assert x1 - x0 >= MIN_BOX_PX and y1 - y0 >= MIN_BOX_PX
    (ax0, ay0, ax1, ay1), (bx0, by0, bx1, by1) = boxes["under"], boxes["open"]
    assert ax1 <= bx0 or bx1 <= ax0 or ay1 <= by0 or by1 <= ay0, "the boxes overlap"


def test_the_far_wall_meets_the_floor_where_the_camera_says(rendered):
    """Under the ceiling light the floor is the only surface with an albedo (0.5, the walls are black), so the foot of
    the far wall shows in the albedo layer as a step from 0.5 to 0 at the row the camera projects it to: the projection
    `probe_boxes` rests on matches LuxCore's pinhole."""
    path, layers = rendered["ceiling"]
    room = bounce_room.Room()
    (column, row), = bounce_room.project_points(path, [(room.size[0], room.under[1], 0.0)])
    albedo = layers["albedo"][..., 0]
    middle = int(column)
    floor_side, wall_side = albedo[int(row) + ROW_MARGIN:, middle], albedo[:int(row) - ROW_MARGIN, middle]
    assert 0 < int(row) - ROW_MARGIN and int(row) + ROW_MARGIN < albedo.shape[0], "the wall's foot is in the image"
    assert np.all(np.abs(floor_side - bounce_room.CEILING_FLOOR_ALBEDO) < ALBEDO_TOLERANCE), (row, floor_side)
    assert np.all(wall_side < ALBEDO_TOLERANCE), (row, wall_side)


@pytest.mark.parametrize("lighting", LIGHTINGS)
def test_probes_see_the_floor(rendered, lighting):
    path, layers = rendered[lighting]
    albedo = layers["albedo"]
    for name, (x0, y0, x1, y1) in bounce_room.probe_boxes(path).items():
        box = albedo[y0:y1, x0:x1]
        on_floor = np.all(np.abs(box - FLOOR_ALBEDO[lighting]) <= ALBEDO_TOLERANCE, axis=-1)
        assert on_floor.mean() >= PROBE_SHARE_MIN, (lighting, name, on_floor.mean(), box.reshape(-1, 3)[:3])


# --- the run: ratios from layers, the verdict, the whole command ---------------------------------------------------------

def test_compare_ratios():
    """Four renders' ratios against an estimate: within twice their combined standard error it agrees; far from it the
    verdict is `differs`, with the gap in units of that bar (above 1 means outside it)."""
    agree = bounce_room.compare_ratios([0.70, 0.72, 0.71, 0.69], 0.705, 0.004)
    assert agree["verdict"] == "agree" and agree["gap"] < 1
    assert agree["mean"] == pytest.approx(0.705) and agree["n"] == 4
    assert agree["sd"] == pytest.approx(0.012910, abs=1e-6)
    assert agree["bar"] == pytest.approx(2 * (0.012910 ** 2 / 4 + 0.004 ** 2) ** 0.5, abs=1e-6)
    far = bounce_room.compare_ratios([0.70, 0.72, 0.71, 0.69], 0.80, 0.004)
    assert far["verdict"] == "differs" and far["gap"] > 2
    # the edge: |mean - expected| exactly at the bar agrees, just beyond it does not
    edge = bounce_room.compare_ratios([0.70, 0.72], 0.71 + 2 * (0.0141421356 ** 2 / 2 + 0.01 ** 2) ** 0.5 - 1e-6, 0.01)
    assert edge["verdict"] == "agree"
    assert bounce_room.compare_ratios([0.70, 0.72], 0.71 + 2 * (0.0141421356 ** 2 / 2 + 0.01 ** 2) ** 0.5 + 1e-3,
                                      0.01)["verdict"] == "differs"


def test_compare_ratios_needs_two_renders_and_a_number():
    with pytest.raises(ValueError):
        bounce_room.compare_ratios([0.7], 0.7, 0.01)
    with pytest.raises(ValueError):
        bounce_room.compare_ratios([0.7, float("nan")], 0.7, 0.01)


def test_probe_ratio_divides_by_the_albedo_and_counts_direct_and_indirect():
    """The ratio is (direct + indirect) / albedo, the mean over each probe box, under over open; the direct-only ratio is
    given beside it."""
    height, width = 20, 30
    direct, indirect = np.zeros((height, width, 3), np.float32), np.zeros((height, width, 3), np.float32)
    albedo = np.full((height, width, 3), 0.5, np.float32)
    boxes = {"under": (2, 3, 6, 8), "open": (20, 10, 26, 15)}
    direct[3:8, 2:6], direct[10:15, 20:26] = 0.1, 0.4      # under 0.1, open 0.4 (direct)
    indirect[3:8, 2:6], indirect[10:15, 20:26] = 0.3, 0.2  # under 0.3, open 0.2 (indirect)
    direct[0, 0] = 9.0                                      # outside both boxes: ignored
    ratios = bounce_room.probe_ratios({"direct": direct, "indirect": indirect, "albedo": albedo}, boxes)
    assert ratios["under"] == pytest.approx((0.1 + 0.3) / 0.5) and ratios["open"] == pytest.approx((0.4 + 0.2) / 0.5)
    assert ratios["ratio"] == pytest.approx(0.4 / 0.6)
    assert ratios["directRatio"] == pytest.approx(0.1 / 0.4)
    albedo[3:8, 2:6] = 0.25  # a different albedo under the table: the division is per pixel
    again = bounce_room.probe_ratios({"direct": direct, "indirect": indirect, "albedo": albedo}, boxes)
    assert again["under"] == pytest.approx(0.4 / 0.25)


def test_probe_ratio_has_no_direct_ratio_without_direct_light():
    """The bounce room's strip is hidden from the floor: no direct light on the open probe is a null ratio, not a division
    by zero; no light at all on it is an error."""
    layers = {name: np.zeros((10, 10, 3), np.float32) for name in ("direct", "indirect")}
    layers["albedo"] = np.full((10, 10, 3), 0.5, np.float32)
    layers["indirect"][1:4, 1:4], layers["indirect"][6:9, 6:9] = 0.1, 0.2
    ratios = bounce_room.probe_ratios(layers, {"under": (1, 1, 4, 4), "open": (6, 6, 9, 9)})
    assert ratios["directRatio"] is None and ratios["ratio"] == pytest.approx(0.5)
    layers["indirect"][6:9, 6:9] = 0.0
    with pytest.raises(ValueError):
        bounce_room.probe_ratios(layers, {"under": (1, 1, 4, 4), "open": (6, 6, 9, 9)})


def test_probe_ratio_allows_a_dark_open_probe_when_asked():
    layers = {name: np.zeros((10, 10, 3), np.float32) for name in ("direct", "indirect")}
    layers["albedo"] = np.full((10, 10, 3), 0.5, np.float32)
    layers["indirect"][1:4, 1:4] = 0.1
    ratios = bounce_room.probe_ratios(layers, {"under": (1, 1, 4, 4), "open": (6, 6, 9, 9)}, allow_dark=True)
    assert ratios["ratio"] is None and ratios["open"] == 0 and ratios["under"] == pytest.approx(0.2)


def test_probe_ratio_refuses_a_box_off_the_floor():
    """A probe box with a pixel whose albedo is 0 (not the floor) is an error, not a quiet infinity."""
    layers = {name: np.ones((10, 10, 3), np.float32) for name in ("direct", "indirect", "albedo")}
    layers["albedo"][2, 2] = 0.0
    with pytest.raises(ValueError):
        bounce_room.probe_ratios(layers, {"under": (1, 1, 4, 4), "open": (6, 6, 9, 9)})


def test_the_zero_clamp_overrides_both_clamps():
    """`--tunables`' file of the clamp-off renders: both firefly clamps (day and night) at 0, so the package's sun state
    does not matter; the tunables file must accept it (a key that exists, a number)."""
    overrides = bounce_room.clamp_off_tunables()
    assert overrides == {"render.radianceClamp": 0, "render.radianceClampNight": 0}
    for key in overrides:
        _, name = key.split(".")
        assert name in CONFIG.tunables["render"]


def test_run_end_to_end_on_the_cpu(tmp_path):
    """`run` on the CPU, two seeds, the Standard preset, small estimates: a report with a row per render (2 lightings x 2
    clamps x 2 seeds), the estimates, a verdict per lighting, preset and clamp, and the folders slimmed to the records."""
    out = tmp_path / "run"
    report = bounce_room.run(out, "cpu", seeds=2, presets=("standard",), width=320, height=240, paths=20_000)
    assert report["device"] == "cpu" and report["size"] == [320, 240]
    assert len(report["rows"]) == 8 and len(report["summary"]) == 4
    assert {(r["lighting"], r["clamp"]) for r in report["rows"]} == {(l, c) for l in LIGHTINGS for c in ("shipped", "off")}
    assert (out / "report.json").is_file() and json.loads((out / "report.json").read_text())["rows"] == report["rows"]
    assert {r["seed"] for r in report["rows"]} == {1, 2}
    for row in report["rows"]:
        assert row["done"]["type"] == "done" and row["done"]["device"] == "cpu" and row["done"]["samples"] > 0
        assert 0 < row["ratio"] < 1.5
        assert (row["directRatio"] is None) == (row["lighting"] == "bounce")  # the strip is hidden from the floor
        folder = out / row["folder"]
        assert (folder / "measure.npz").is_file() and (folder / "final.npz").is_file()
        assert not list(folder.glob("*.exr")) and not list(folder.glob("*.glb")) and not (folder / "preview.png").exists()
        assert not (folder / "lux").exists()
    for entry in report["summary"]:
        assert entry["verdict"] in ("agree", "differs") and entry["against"] in ("analytic", "estimate")
        assert (entry["against"] == "analytic") == (entry["lighting"] == "ceiling")


def test_estimates_are_read_back_from_their_cache(tmp_path, monkeypatch):
    """A second `estimates_for` with the same room, paths and seed reads the file the first wrote (the CPU run reuses the
    GPU run's estimates): no estimate is made, whatever the JSON did to the room's tuples."""
    import bounce_estimate
    cache = tmp_path / "estimates.json"
    first = bounce_room.estimates_for(bounce_room.Room(), [2, None], 2_000, 1, cache)
    cache.write_text(json.dumps(first), encoding="utf-8")
    monkeypatch.setattr(bounce_estimate, "estimate", lambda *a, **k: pytest.fail("estimated again"))
    again = bounce_room.estimates_for(bounce_room.Room(), [2, None], 2_000, 1, cache)
    assert again["estimates"] == first["estimates"] and again["analytic"] == first["analytic"]
    other_seed = {**first, "seed": 2}
    cache.write_text(json.dumps(other_seed), encoding="utf-8")
    with pytest.raises(pytest.fail.Exception):
        bounce_room.estimates_for(bounce_room.Room(), [2, None], 2_000, 1, cache)  # a different seed is not reused


def test_estimates_are_made_again_when_the_estimator_changed(tmp_path, monkeypatch):
    """The cache is keyed on `bounce_estimate.py` too (its SHA-256, `estimator`): a cache made by another version of the
    file, or by one that stored none (an older cache), is not read."""
    import bounce_estimate
    cache = tmp_path / "estimates.json"
    first = bounce_room.estimates_for(bounce_room.Room(), [2], 2_000, 1, cache)
    assert len(first["estimator"]) == 64
    made = []
    real = bounce_estimate.estimate
    monkeypatch.setattr(bounce_estimate, "estimate", lambda *a, **k: made.append(1) or real(*a, **k))
    for stale in ({**first, "estimator": "0" * 64}, {key: value for key, value in first.items() if key != "estimator"}):
        made.clear()
        cache.write_text(json.dumps(stale), encoding="utf-8")
        again = bounce_room.estimates_for(bounce_room.Room(), [2], 2_000, 1, cache)
        assert len(made) == len(LIGHTINGS) and again["estimator"] == first["estimator"]


def test_sweep_end_to_end_on_the_cpu(tmp_path):
    """`sweep` on the CPU: the bounce lighting at two depths, each against the estimate at the same depth; the render and
    the estimate share one scale (irradiance of radiance 1), so each depth has an `underScale` and an `openScale`."""
    report = bounce_room.sweep(tmp_path / "sweep", "cpu", [2, 4], seeds=2, width=320, height=240, paths=20_000)
    assert [e["depth"] for e in report["summary"]] == [2, 4] and len(report["rows"]) == 4
    assert (tmp_path / "sweep" / "sweep.json").is_file()
    for entry in report["summary"]:
        assert entry["verdict"] in ("agree", "differs", "dark") and entry["n"] == 2
        assert entry["underScale"] >= 0 and entry["openScale"] >= 0
    assert report["summary"][1]["verdict"] != "dark" and report["summary"][1]["openScale"] > 0


def test_room_options_move_the_probes():
    import argparse
    room = bounce_room._room_of(argparse.Namespace(under=(2.0, 2.3), open_=None))
    assert room.under == (2.0, 2.3) and room.open == bounce_room.Room().open
    assert bounce_room._room_of(argparse.Namespace(under=None, open_=None)) == bounce_room.Room()


def test_a_probe_box_outside_the_image_is_refused():
    """A probe whose box leaves the image (a probe moved off the camera's view) would be read from a few rows of it."""
    bounce_room.check_boxes({"under": (10, 10, 20, 20), "open": (30, 30, 40, 40)}, 64, 48)
    for bad in ((-1, 10, 20, 20), (10, 10, 20, 49), (10, 10, 65, 20), (10, 10, 10, 20)):
        with pytest.raises(ValueError):
            bounce_room.check_boxes({"under": bad, "open": (30, 30, 40, 40)}, 64, 48)


def ground_top(package) -> float:
    """The highest point of the package's ground node (its upper face), metres."""
    node = package.render["environment"]["ground"]["node"]
    (prim,) = [p for p in package.gltf.primitives if p.node == node]
    return float(prim.positions[:, 2].max())


def test_ground_gap_is_the_ground_s_depth_below_the_floor(tmp_path):
    """`ground_gap` is the distance from the floor's top to the ground's top: contract G3's 1 mm by default, any other
    value moves the ground node (the package's JSON keeps `topElevation_m` -0.001, the schema's constant)."""
    assert bounce_room.GROUND_GAP_M == 0.001
    for gap in (None, 0.001, 1.0, 0.25):
        kwargs = {} if gap is None else {"ground_gap": gap}
        package = load_package(bounce_room.make_room(tmp_path / f"gap-{gap}", "bounce", **kwargs))
        assert ground_top(package) == pytest.approx(-(0.001 if gap is None else gap), abs=1e-6)
        assert package.render["environment"]["ground"]["topElevation_m"] == -0.001
    for bad in (0.0, -0.5):
        with pytest.raises(ValueError):
            bounce_room.make_room(tmp_path / "bad", "bounce", ground_gap=bad)


def test_the_ground_gap_option_reaches_the_room(tmp_path):
    import argparse
    parser = argparse.ArgumentParser()
    bounce_room._room_options(parser)
    assert parser.parse_args([]).ground_gap == bounce_room.GROUND_GAP_M
    assert parser.parse_args(["--ground-gap", "1"]).ground_gap == 1.0


def test_the_tunables_option_reaches_the_run(tmp_path, monkeypatch):
    """`run --tunables FILE` (dotted keys, as `render --tunables`) goes to `run` as `extra_tunables`: an A/B of one setting."""
    seen = {}
    monkeypatch.setattr(bounce_room, "run", lambda *args, **kwargs: seen.update(kwargs) or {"summary": []})
    file = tmp_path / "t.json"
    file.write_text('{"geometry.groundTile_m": 0}', encoding="utf-8")
    assert bounce_room.main(["run", "--out", str(tmp_path / "o"), "--device", "cpu", "--tunables", str(file)]) == 0
    assert seen["extra_tunables"] == {"geometry.groundTile_m": 0}
    seen.clear()
    assert bounce_room.main(["run", "--out", str(tmp_path / "o"), "--device", "cpu"]) == 0
    assert seen["extra_tunables"] is None


def test_a_kept_render_of_another_size_is_refused(tmp_path):
    """`render_cached` reads the stored layers of a render folder it finds: layers of another size than the run's are an
    error, not stale arrays."""
    folder = tmp_path / "bounce" / "standard-shipped-seed1"
    folder.mkdir(parents=True)
    (folder / "result.json").write_text(json.dumps({"done": {}, "wall_s": 0}), encoding="utf-8")
    np.savez(folder / "measure.npz", **{name: np.ones((48, 64, 3), np.float32) for name in ("direct", "indirect", "albedo")})
    package = tmp_path / "bounce.sh3d_render.json"
    boxes = {"under": (10, 10, 20, 20), "open": (30, 30, 40, 40)}
    result, seen = bounce_room.render_cached(folder, package, boxes, (64, 48), "cpu", None, "standard", 1, None, False)
    assert seen["ratio"] == pytest.approx(1.0)
    with pytest.raises(ValueError, match="64 x 48|640 x 480"):
        bounce_room.render_cached(folder, package, boxes, (640, 480), "cpu", None, "standard", 1, None, False)


def test_sweep_refuses_a_gpu_folder_off_the_windows_drives(tmp_path, monkeypatch):
    """The Windows renderer cannot write to a WSL folder: `run` and `sweep` both say so before rendering anything."""
    monkeypatch.setattr(bounce_room, "installed_renderer", lambda: "renderer.cmd")
    monkeypatch.setattr(bounce_room, "windows_path", lambda path: "\\\\wsl.localhost\\Arch" + str(path))
    with pytest.raises(ValueError, match="Windows drive"):
        bounce_room.sweep(tmp_path / "s", "gpu", [3], seeds=2)
    with pytest.raises(ValueError, match="Windows drive"):
        bounce_room.run(tmp_path / "r", "gpu", 2)
    assert not (tmp_path / "s").exists() and not (tmp_path / "r").exists()  # the refusal leaves no folder behind


def test_a_kept_render_of_another_package_is_refused(tmp_path):
    """A render folder keeps its package's JSON; one that holds a render of a package with another `.glb` (the same run
    folder reused with another `--ground-gap`) is an error, not a quiet reuse of the old render."""
    first = bounce_room.make_room(tmp_path / "a", "bounce")
    second = bounce_room.make_room(tmp_path / "b", "bounce", ground_gap=1.0)
    folder = tmp_path / "bounce" / "standard-shipped-seed1"
    folder.mkdir(parents=True)
    (folder / first.name).write_bytes(first.read_bytes())
    (folder / "result.json").write_text(json.dumps({"done": {}, "wall_s": 0}), encoding="utf-8")
    np.savez(folder / "measure.npz", **{name: np.ones((240, 320, 3), np.float32) for name in ("direct", "indirect", "albedo")})
    boxes = {"under": (10, 10, 20, 20), "open": (30, 30, 40, 40)}
    bounce_room.render_cached(folder, first, boxes, (320, 240), "cpu", None, "standard", 1, None, False)
    with pytest.raises(ValueError, match="another package"):
        bounce_room.render_cached(folder, second, boxes, (320, 240), "cpu", None, "standard", 1, None, False)


class _Stopped(Exception):
    """Raised by a stub to end `run` once the part under test has happened."""


def test_the_extra_tunables_are_merged_into_the_clamp_off_file(tmp_path, monkeypatch):
    """`run`'s `extra_tunables` go into both tunables files: alone in `tunables-extra.json` (the shipped-clamp renders)
    and over the two clamp overrides in `tunables-clamp-off.json` (the clamp-off ones, which must not lose them), and
    `render_cached` is told the extras, which it stores with each render."""
    calls = []

    def render_cached(*args, **kwargs):
        calls.append((args, kwargs))
        raise _Stopped

    monkeypatch.setattr(bounce_room, "estimates_for", lambda *a, **k: {"estimates": {}, "analytic": 0.0})
    monkeypatch.setattr(bounce_room, "render_cached", render_cached)
    extra = {"geometry.groundTile_m": 0, "tone.key": 0.2}
    with pytest.raises(_Stopped):
        bounce_room.run(tmp_path / "with", "cpu", seeds=2, width=320, height=240, extra_tunables=extra)
    folder = tmp_path / "with"
    assert json.loads((folder / "tunables-extra.json").read_text()) == extra
    assert json.loads((folder / "tunables-clamp-off.json").read_text()) == {**bounce_room.clamp_off_tunables(), **extra}
    assert calls[0][1]["extras"] == extra
    with pytest.raises(_Stopped):
        bounce_room.run(tmp_path / "without", "cpu", seeds=2, width=320, height=240)
    folder = tmp_path / "without"
    assert not (folder / "tunables-extra.json").exists()
    assert json.loads((folder / "tunables-clamp-off.json").read_text()) == bounce_room.clamp_off_tunables()
    assert calls[1][1]["extras"] == {}


def _fake_renders(monkeypatch):
    """`render_one` stubbed: writes a small `measure.npz` and returns a `done` record; the list says how often it ran."""
    ran = []

    def render_one(command, folder, device):
        ran.append(command)
        np.savez(folder / "measure.npz", **{name: np.ones((240, 320, 3), np.float32) for name in ("direct", "indirect", "albedo")})
        return {"done": {"type": "done", "device": device, "samples": 1}, "wall_s": 0.1}

    monkeypatch.setattr(bounce_room, "render_one", render_one)
    return ran


BOXES = {"under": (10, 10, 20, 20), "open": (30, 30, 40, 40)}


def test_a_kept_render_stores_its_extras_and_is_reused_for_the_same(tmp_path, monkeypatch):
    ran = _fake_renders(monkeypatch)
    package = bounce_room.make_room(tmp_path / "p", "bounce")
    folder = tmp_path / "bounce" / "standard-shipped-seed1"
    extras = {"geometry.groundTile_m": 0}
    result, _ = bounce_room.render_cached(folder, package, BOXES, (320, 240), "cpu", None, "standard", 1, None, False,
                                          extras=extras)
    assert json.loads((folder / "result.json").read_text())["extras"] == extras and result["extras"] == extras
    bounce_room.render_cached(folder, package, BOXES, (320, 240), "cpu", None, "standard", 1, None, False, extras=extras)
    assert len(ran) == 1  # the second read the kept render


def test_a_kept_render_made_with_other_tunables_is_refused(tmp_path, monkeypatch):
    """The same run folder reused with another `--tunables` (a render of the A arm kept in the B arm's folder) is an error,
    as another package's is, not a quiet reuse of the old render."""
    ran = _fake_renders(monkeypatch)
    package = bounce_room.make_room(tmp_path / "p", "bounce")
    folder = tmp_path / "bounce" / "standard-shipped-seed1"
    bounce_room.render_cached(folder, package, BOXES, (320, 240), "cpu", None, "standard", 1, None, False,
                              extras={"geometry.groundTile_m": 0})
    for other in ({}, {"geometry.groundTile_m": 8}, {"geometry.groundTile_m": 0, "tone.key": 0.2}):
        with pytest.raises(ValueError, match="--tunables"):
            bounce_room.render_cached(folder, package, BOXES, (320, 240), "cpu", None, "standard", 1, None, False,
                                      extras=other)
    with pytest.raises(ValueError, match="--tunables"):  # none given is {}
        bounce_room.render_cached(folder, package, BOXES, (320, 240), "cpu", None, "standard", 1, None, False)
    assert len(ran) == 1


def test_an_old_record_without_extras_counts_as_none(tmp_path, monkeypatch):
    """A `result.json` from before the extras were stored has none: it is the run with no extras (`{}`), reused for that
    and refused for a run that has some."""
    ran = _fake_renders(monkeypatch)
    package = bounce_room.make_room(tmp_path / "p", "bounce")
    folder = tmp_path / "bounce" / "standard-shipped-seed1"
    folder.mkdir(parents=True)
    (folder / "result.json").write_text(json.dumps({"done": {}, "wall_s": 0}), encoding="utf-8")
    np.savez(folder / "measure.npz", **{name: np.ones((240, 320, 3), np.float32) for name in ("direct", "indirect", "albedo")})
    bounce_room.render_cached(folder, package, BOXES, (320, 240), "cpu", None, "standard", 1, None, False)
    bounce_room.render_cached(folder, package, BOXES, (320, 240), "cpu", None, "standard", 1, None, False, extras={})
    with pytest.raises(ValueError, match="--tunables"):
        bounce_room.render_cached(folder, package, BOXES, (320, 240), "cpu", None, "standard", 1, None, False,
                                  extras={"geometry.groundTile_m": 0})
    assert not ran
