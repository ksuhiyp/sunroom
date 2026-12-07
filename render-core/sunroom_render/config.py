# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Thresholds and tunables: the only place numbers like TH-04 or the quality presets come from."""
import copy
import json
from dataclasses import dataclass, field
from pathlib import Path

_PACKAGE = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Config:
    thresholds: dict  # TH id -> {"parameter", "value", "unit", "status"}, from thresholds.json
    tunables: dict  # contents of tunables.json, with `overrides` merged in when there are any
    overrides: dict = field(default_factory=dict)  # dotted key -> value, from `render --tunables` (tools only): for the log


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


def load_overrides(path: Path) -> dict:
    """The dotted-key overrides of `render --tunables FILE`: one JSON object, e.g. {"whitePoint.covered": 0.4}.
    ValueError, naming the file, for one that cannot be read or is not an object."""
    try:
        overrides = json.loads(Path(path).read_text(encoding="utf-8-sig"))  # -sig: a BOM from a Windows editor
    except OSError as error:
        raise ValueError(f"cannot read {path}: {error.strerror or error}") from error
    except ValueError as error:  # JSONDecodeError, UnicodeDecodeError
        raise ValueError(f"{path} is not JSON: {error}") from error
    if not isinstance(overrides, dict):
        raise ValueError(f"{path} must hold one JSON object of dotted keys, such as {{\"whitePoint.covered\": 0.4}}")
    return overrides


def _kind(value: object) -> str:
    """What an override may replace: a bool is not a number (True for a count is a mistake, not a 1); int and float are
    one kind; a dict replaces a dict, a list a list, a string a string, a null a null."""
    if isinstance(value, bool):
        return "bool"
    return "number" if isinstance(value, (int, float)) else type(value).__name__


def _paths(node: object, rest: str) -> list[tuple[str, ...]]:
    """Every key path under `node` that the dotted `rest` names. A key may itself hold dots (the rows "0.1" and "7.5" of
    `sky.elevationFactors`), so `rest` is matched against whole keys and a path is not simply split at its dots."""
    if not isinstance(node, dict):
        return []
    found = []
    for key, child in node.items():
        if rest == key:
            found.append((key,))
        elif rest.startswith(key + "."):
            found += [(key, *tail) for tail in _paths(child, rest[len(key) + 1:])]
    return found


def merge_overrides(tunables: dict, overrides: dict[str, object]) -> dict:
    """A copy of `tunables` with each dotted key of `overrides` set to its value (applied in order). A key must name an
    existing key (a misspelt one would otherwise change nothing and look as if it had) and its value must be of the
    same kind as the one it replaces (`_kind`): int and float are interchangeable, a bool is neither, a dict replaces a
    dict whole. ValueError, naming the key, otherwise. `tunables` is never changed."""
    merged = copy.deepcopy(tunables)
    for dotted, value in overrides.items():
        paths = _paths(merged, dotted)
        if not paths:
            raise ValueError(f"{dotted!r} is not a key of tunables.json")
        if len(paths) > 1:
            raise ValueError(f"{dotted!r} names more than one key of tunables.json")
        *parents, leaf = paths[0]
        holder = merged
        for key in parents:
            holder = holder[key]
        if _kind(holder[leaf]) != _kind(value):
            raise ValueError(f"{dotted!r} is a {_kind(holder[leaf])} in tunables.json, the override is a {_kind(value)}")
        holder[leaf] = copy.deepcopy(value)
    return merged
