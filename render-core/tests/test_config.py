# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
import json
from pathlib import Path

from sunroom_render import config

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
