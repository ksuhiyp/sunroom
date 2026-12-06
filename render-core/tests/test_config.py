# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
import json
from pathlib import Path

from sunroom_render import config, lamps, materials, scene_loader, sky_layers, white_point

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
    ("whitePoint", "fade"): 2,
    ("sceneLoader", "reversedCopyOffset_m"): 1e-4,
    ("lamps", "insideGlassMin"): 0.50,
    ("lamps", "openShadeMissMin"): 0.10,
    ("render", "sobolBucketSize"): 1,
}
# The constants those keys replaced, by module: none may be left in code (a second copy of a setting would drift)
REMOVED_NAMES = {
    materials: ("DIELECTRIC_F0", "SPECULAR_EXPONENT", "SPECULAR_DIVISOR"),
    sky_layers: ("SETTLE_RADIUS_PX", "SETTLE_FLOOR", "SETTLE_EDGE", "SETTLE_NEAR", "SETTLE_NOISE", "REBASE_RADIUS_PX",
                 "SUN_MARGIN_PX"),
    white_point: ("_COVERED", "_TOP_PERCENTILE", "_FADE"),
    scene_loader: ("REVERSED_COPY_OFFSET_M",),
    lamps: ("INSIDE_GLASS_MIN", "OPEN_SHADE_MISS_MIN"),
}


def test_BL_135_moved_constants_are_tunables():
    tunables = config.load_config().tunables
    for (block, key), value in MOVED_CONSTANTS.items():
        found = tunables[block][key]
        assert found == value and type(found) is type(value), f"{block}.{key} is {found!r}, expected {value!r}"
    for module, names in REMOVED_NAMES.items():
        for name in names:
            assert not hasattr(module, name), f"{module.__name__}.{name} is still in code"
