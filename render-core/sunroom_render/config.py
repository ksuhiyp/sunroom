# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Thresholds and tunables: the only place numbers like TH-04 or the quality presets come from."""
import json
from dataclasses import dataclass
from pathlib import Path

_PACKAGE = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Config:
    thresholds: dict  # TH id -> {"parameter", "value", "unit", "status"}, from thresholds.json
    tunables: dict  # contents of tunables.json


def _read(name: str) -> dict:
    """`data/<name>` next to the code (an installed renderer), else the repo's `config/<name>`."""
    candidates = [_PACKAGE / "data" / name, _PACKAGE.parents[1] / "config" / name]
    for path in candidates:
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8"))
    raise FileNotFoundError(f"{name} not found; looked in " + ", ".join(str(p) for p in candidates))


def load_config() -> Config:
    """Each file falls back on its own, so an install can ship one and leave the other to `config/`."""
    return Config(thresholds=_read("thresholds.json")["thresholds"], tunables=_read("tunables.json"))
