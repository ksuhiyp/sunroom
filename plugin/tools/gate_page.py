# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The gate page's roll-up (BL-005, AC-24-1; Phase 2 Plan 8, spec 2026-12-03 §6.3, §6.4, §6.6, §6.9).

Pure functions over the tools' JSON: the accepted-marks ledger (`config/gate-accepted.json`) and each mark's status,
the criteria map (`config/gate-criteria.json`), the eye-rule rows from the verdicts, the questions for the verdict round,
and the writers of `gate.html`, `questions.json` and `fails.md`. `gate_check.py` runs the tools; nothing here does.
"""
import json
import math
from pathlib import Path

CONFIG = Path(__file__).resolve().parents[2] / "config"
LEDGER = CONFIG / "gate-accepted.json"

_ENTRY_KEYS = ("mark", "field", "figure", "bar", "date", "source")
_TOLERANCE_KEYS = ("value", "absolute", "source", "call")


def load_ledger(path: Path = LEDGER) -> dict:
    """The accepted-marks ledger: {"tolerances": {kind: {value, absolute, source, call}}, "accepted": [{mark, field,
    figure, bar, date, source}]}. Raises ValueError naming the entry when it lacks a key or its kind (the part of its
    mark before the colon) has no tolerance."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    tolerances = data.get("tolerances", {})
    for kind, tolerance in tolerances.items():
        missing = [key for key in _TOLERANCE_KEYS if key not in tolerance]
        if missing:
            raise ValueError(f"tolerance {kind!r} lacks {', '.join(missing)}")
    for entry in data.get("accepted", []):
        name = entry.get("mark", "<no mark>")
        missing = [key for key in _ENTRY_KEYS if key not in entry]
        if missing:
            raise ValueError(f"accepted mark {name}: lacks {', '.join(missing)}")
        if name.split(":")[0] not in tolerances:
            raise ValueError(f"accepted mark {name}: its kind {name.split(':')[0]!r} has no tolerance")
    return {"tolerances": tolerances, "accepted": data.get("accepted", [])}


def distance_outside(value: float, bar, absolute: bool = False) -> float:
    """How far `value` lies outside `bar` (0 inside), for the bar forms of `compare._mark`: a number (at most it),
    [low, high], {"min": low} and/or {"max": high}. `absolute` compares |value|, as `compare._mark` does."""
    if absolute:
        value = abs(value)
    if isinstance(bar, dict):
        low, high = bar.get("min", -math.inf), bar.get("max", math.inf)
    elif isinstance(bar, (list, tuple)):
        low, high = bar
    else:
        low, high = -math.inf, bar
    if value < low:
        return float(low - value)
    if value > high:
        return float(value - high)
    return 0.0


def _field_bar(bar, field):
    """The bar of one field of a mark whose value is a dict ({field: bar}, as `skyBehindGlow`'s)."""
    return bar[field] if isinstance(bar, dict) and field in bar else bar


def mark_status(name: str, check: dict, ledger: dict) -> dict:
    """One mark's status on the gate page (spec §6.4). `check` is one `checks[name]` of `compare.py --summary`
    ({"value", "bar", "pass"}). Pass True → "pass"; pass None → "n/a"; pass False → "accepted" when the mark is on the
    ledger and its distance outside the bar is at most the accepted figure's distance plus its kind's tolerance (both
    against the current bar), else "fail". A dict value is read at the ledger entry's `field`; its other fields must be
    inside their own bars, or the mark fails (the ledger accepted one figure, never the others)."""
    entry = next((e for e in ledger["accepted"] if e["mark"] == name), None)
    value, bar = check.get("value"), check.get("bar")
    field = entry.get("field") if entry else None
    figure = value[field] if field and isinstance(value, dict) and field in value else value
    result = {"status": None, "accepted": None, "figure": figure}
    if check.get("pass") is True:
        result["status"] = "pass"
        return result
    if check.get("pass") is None:
        result["status"] = "n/a"
        return result
    result["status"] = "fail"
    if entry is None or figure is None or isinstance(figure, dict):
        return result
    tolerance = ledger["tolerances"][name.split(":")[0]]
    if isinstance(value, dict):
        for other, other_value in value.items():
            if other != field and isinstance(bar, dict) and other in bar and other_value is not None \
                    and distance_outside(other_value, bar[other], tolerance["absolute"]) > 0:
                return result
    field_bar = _field_bar(bar, field)
    now = distance_outside(figure, field_bar, tolerance["absolute"])
    then = distance_outside(entry["figure"], field_bar, tolerance["absolute"])
    if now <= then + tolerance["value"] + 1e-12:
        result["status"] = "accepted"
        result["accepted"] = {"date": entry["date"], "figure": entry["figure"], "tolerance": tolerance["value"],
                              "source": entry["source"]}
    return result
