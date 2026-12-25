# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
import json
from pathlib import Path

from sunroom_render import config, devices, lamps, materials, scene_loader, sky_layers, white_point

REPO_CONFIG = Path(__file__).resolve().parents[2] / "config"


def test_tunables_and_thresholds_load():
    cfg = config.load_config()
    expected = json.loads((REPO_CONFIG / "thresholds.json").read_text(encoding="utf-8"))
    assert cfg.thresholds["TH-04"]["value"] == expected["thresholds"]["TH-04"]["value"]
    assert set(cfg.tunables["presets"]) == {"draft", "standard", "high"}


def test_data_folder_wins_per_file(tmp_path, monkeypatch):
    """data/ overrides config/ file by file: here only tunables.json is installed in data/."""
    package = tmp_path / "render-core" / "sunroom_render"
    (package / "data").mkdir(parents=True)
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "thresholds.json").write_text('{"thresholds": {"A": 1}}', encoding="utf-8")
    (tmp_path / "config" / "tunables.json").write_text('{"from": "config"}', encoding="utf-8")
    (package / "data" / "tunables.json").write_text('{"from": "data"}', encoding="utf-8")
    monkeypatch.setattr(config, "_PACKAGE", package)
    cfg = config.load_config()
    assert cfg.thresholds == {"A": 1}
    assert cfg.tunables == {"from": "data"}


# BL-135: the renderer's code constants moved into config/tunables.json at the values they had, so every render setting is
# in one file (renderer 0.8.2 renders exactly as 0.8.1). Each entry is (block, key) -> the value the constant had.
MOVED_CONSTANTS = {
    ("materials", "dielectricF0"): 0.04,
    ("materials", "specularExponent"): 0.5,
    ("materials", "specularDivisor"): 2.0,
    ("skyLayers", "settleRadius_px"): 7,
    ("skyLayers", "settleReach_px"): 4,
    ("skyLayers", "settleFloor"): 0.05,
    ("skyLayers", "settleEdge"): 0.25,
    ("skyLayers", "settleNear"): 0.9,
    ("skyLayers", "settleNoise"): 0.005,
    ("skyLayers", "rebaseRadius_px"): 3,
    ("skyLayers", "sunMargin_px"): 2,
    ("whitePoint", "covered"): 0.5,
    ("whitePoint", "topPercentile"): 99,
    ("sceneLoader", "reversedCopyOffset_m"): 1e-4,
    ("lamps", "insideGlassMin"): 0.50,
    ("lamps", "openShadeMissMin"): 0.10,
    ("render", "sobolBucketSize"): 1,
    ("client", "nvidiaSmiTimeout_s"): 10,  # ruling R35 (P3-3 final review): the client adds it to its pre-status deadline
}
# The constants those keys replaced, by module: none may be left in code (a second copy of a setting would drift)
REMOVED_NAMES = {
    materials: ("DIELECTRIC_F0", "SPECULAR_EXPONENT", "SPECULAR_DIVISOR"),
    sky_layers: ("SETTLE_RADIUS_PX", "SETTLE_FLOOR", "SETTLE_EDGE", "SETTLE_NEAR", "SETTLE_NOISE", "REBASE_RADIUS_PX",
                 "SUN_MARGIN_PX"),
    white_point: ("_COVERED", "_TOP_PERCENTILE", "_FADE"),
    scene_loader: ("REVERSED_COPY_OFFSET_M",),
    lamps: ("INSIDE_GLASS_MIN", "OPEN_SHADE_MISS_MIN"),
    devices: ("_NVIDIA_SMI_TIMEOUT_S",),
}


def test_BL_135_moved_constants_are_tunables():
    tunables = config.load_config().tunables
    for (block, key), value in MOVED_CONSTANTS.items():
        found = tunables[block][key]
        assert found == value and type(found) is type(value), f"{block}.{key} is {found!r}, expected {value!r}"
    for module, names in REMOVED_NAMES.items():
        for name in names:
            assert not hasattr(module, name), f"{module.__name__}.{name} is still in code"


# ---- BL-135: render --tunables, the dotted-key overrides (renderer 0.8.2, tools only) ----

def test_BL_135_merge_overrides_sets_nested_key():
    tunables = config.load_config().tunables
    merged = config.merge_overrides(tunables, {"whitePoint.covered": 0.4, "presets.draft.haltSamples": 4})
    assert merged["whitePoint"]["covered"] == 0.4
    assert merged["presets"]["draft"]["haltSamples"] == 4
    assert merged["presets"]["draft"]["haltTime_s"] == tunables["presets"]["draft"]["haltTime_s"]  # the rest stays
    assert merged["presets"]["standard"] == tunables["presets"]["standard"]
    assert config.merge_overrides(tunables, {}) == tunables


def test_BL_135_merge_overrides_reaches_keys_that_hold_dots():
    """`sky.elevationFactors` has the rows "0.1" and "7.5": a dotted path may run through them."""
    tunables = config.load_config().tunables
    merged = config.merge_overrides(tunables, {"sky.elevationFactors.7.5": 0.5, "sky.elevationFactors.45": 1.1})
    assert merged["sky"]["elevationFactors"]["7.5"] == 0.5 and merged["sky"]["elevationFactors"]["45"] == 1.1
    assert merged["sky"]["elevationFactors"]["10"] == tunables["sky"]["elevationFactors"]["10"]


def test_BL_135_merge_overrides_rejects_unknown_key():
    tunables = config.load_config().tunables
    for key in ("lamps.bulbMeshRadiusFactr", "whitePoint.covered.deeper", "nothing", "", "sky.elevationFactors.7"):
        try:
            config.merge_overrides(tunables, {"whitePoint.covered": 0.4, key: 1})
        except ValueError as error:
            assert repr(key) in str(error)
        else:
            raise AssertionError(f"{key!r} was accepted")


def test_BL_135_merge_overrides_rejects_type_change():
    """int and float are interchangeable; a bool is neither; a dict replaces a dict, a list a list."""
    tunables = {"n": 1, "x": 0.5, "flag": True, "name": "a", "block": {"k": 1}, "rows": [1, 2], "none": None}
    for key, value in (("n", True), ("x", False), ("flag", 1), ("flag", 0.0), ("name", 1), ("n", "1"), ("block", 3),
                       ("block", [1]), ("rows", {"k": 1}), ("rows", 5), ("none", 0), ("n", None)):
        try:
            config.merge_overrides(tunables, {key: value})
        except ValueError as error:
            assert repr(key) in str(error), error
        else:
            raise AssertionError(f"{key!r} = {value!r} was accepted")
    merged = config.merge_overrides(tunables, {"n": 2.5, "x": 3, "flag": False, "name": "b", "block": {"j": 2},
                                               "rows": [9], "none": None})
    assert merged == {"n": 2.5, "x": 3, "flag": False, "name": "b", "block": {"j": 2}, "rows": [9], "none": None}
    real = config.load_config().tunables
    try:
        config.merge_overrides(real, {"presets.draft": 3})
    except ValueError as error:
        assert "'presets.draft'" in str(error)
    else:
        raise AssertionError("a number replaced a preset")
    assert config.merge_overrides(real, {"presets.draft": {"haltSamples": 1}})["presets"]["draft"] == {"haltSamples": 1}


def test_BL_135_merge_overrides_rejects_a_path_with_two_readings():
    try:
        config.merge_overrides({"a": {"b.c": 1, "b": {"c": 2}}}, {"a.b.c": 3})
    except ValueError as error:
        assert "'a.b.c'" in str(error) and "more than one" in str(error)
    else:
        raise AssertionError("an ambiguous path was accepted")


def test_BL_135_merge_leaves_input_unchanged():
    tunables = config.load_config().tunables
    before = json.loads(json.dumps(tunables))
    value = {"haltSamples": 1}
    merged = config.merge_overrides(tunables, {"whitePoint.covered": 0.4, "presets.draft": value})
    assert tunables == before
    assert merged is not tunables and merged["presets"] is not tunables["presets"]
    value["haltSamples"] = 2
    assert merged["presets"]["draft"] == {"haltSamples": 1}  # the override's own value is copied, too
    assert config.merge_overrides(tunables, {}) is not tunables


def test_BL_135_load_overrides_reads_one_json_object(tmp_path):
    good = tmp_path / "good.json"
    good.write_text('{"whitePoint.covered": 0.4}', encoding="utf-8-sig")  # a BOM, as Windows editors write it
    assert config.load_overrides(good) == {"whitePoint.covered": 0.4}
    for name, text in (("missing.json", None), ("broken.json", "{"), ("list.json", "[1]"), ("scalar.json", "3")):
        path = tmp_path / name
        if text is not None:
            path.write_text(text, encoding="utf-8")
        try:
            config.load_overrides(path)
        except ValueError as error:
            assert str(path) in str(error)
        else:
            raise AssertionError(f"{name} was accepted")


# P3-3 Task 2: the memory model and stop deadlines as tunables, the spike's `fit.proposed` as their source.
def test_the_memory_block_holds_the_spikes_figures():
    tunables = config.load_config().tunables
    spike = json.loads((REPO_CONFIG.parent / "docs" / "audit" / "p3-3-vram-model.json").read_text(encoding="utf-8"))
    fit = spike["fit"]
    memory, client = tunables["memory"], tunables["client"]
    expected = dict(fit["proposed"]["memory"])
    # R11: nvidia-smi's memory.used leaves out the driver's reserved memory, and the check with no nvidia-smi uses
    # total - assumed, so the assumed figure holds that memory too.
    expected["assumedInUseMB"] += round(fit["smiLeavesOutMB"])
    expected.update(textureFloorPx=512, freeRoundMB=256)
    assert memory == expected
    assert {key: client[key] for key in fit["proposed"]["client"]} == fit["proposed"]["client"]
    assert client["slowPcMargin"] == 4
    figures = list(client.values())
    for name, value in memory.items():
        if name != "reserveShare":
            figures += value.values() if isinstance(value, dict) else [value]
    assert all(value > 0 for value in figures)
    assert memory["reserveShare"] >= 0
