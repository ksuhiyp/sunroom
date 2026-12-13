# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The gate page's roll-up (BL-005, AC-24-1; Phase 2 Plan 8, spec 2026-12-03 §6.3, §6.4, §6.6, §6.9).

Pure functions over the tools' JSON: the accepted-marks ledger (`config/gate-accepted.json`) and each mark's status,
the criteria map (`config/gate-criteria.json`), the eye-rule rows from the verdicts, the questions for the verdict round,
and the writers of `gate.html`, `questions.json` and `fails.md`. `gate_check.py` runs the tools; nothing here does.
"""
import html
import json
import math
import re
from datetime import date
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


def _crosses(figure: float, accepted: float, bar, absolute: bool = False) -> bool:
    """True when `figure` and the accepted figure lie outside a two-sided bar ([low, high], or {"min", "max"}) on
    opposite sides: a ledger entry accepts the side it was accepted on, never the other."""
    low, high = (bar.get("min"), bar.get("max")) if isinstance(bar, dict) else bar if isinstance(bar, (list, tuple)) \
        else (None, None)
    if low is None or high is None:
        return False
    if absolute:
        figure, accepted = abs(figure), abs(accepted)
    return (figure < low and accepted > high) or (figure > high and accepted < low)


def mark_status(name: str, check: dict, ledger: dict) -> dict:
    """One mark's status on the gate page (spec §6.4). `check` is one `checks[name]` of `compare.py --summary`
    ({"value", "bar", "pass"}). Pass True → "pass"; pass None → "n/a"; pass False → "accepted" when the mark is on the
    ledger and its distance outside the bar is at most the accepted figure's distance plus its kind's tolerance (both
    against the current bar and on the same side of a two-sided bar), else "fail". A dict value is read at the ledger
    entry's `field`; its other fields must be inside their own bars, or the mark fails (the ledger accepted one figure,
    never the others)."""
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
    if _crosses(figure, entry["figure"], field_bar, tolerance["absolute"]):
        return result
    now = distance_outside(figure, field_bar, tolerance["absolute"])
    then = distance_outside(entry["figure"], field_bar, tolerance["absolute"])
    if now <= then + tolerance["value"] + 1e-12:
        result["status"] = "accepted"
        result["accepted"] = {"date": entry["date"], "figure": entry["figure"], "tolerance": tolerance["value"],
                              "source": entry["source"]}
    return result


# ---- the roll-up (spec §6.3, §6.6) ----

CRITERIA = CONFIG / "gate-criteria.json"
GATE_STEPS = ("preflight", "build", "windows-tests", "packages", "renders", "calibration-packages",
              "calibration-renders", "marks", "checks", "look-pages", "page")  # gate_check.STEPS
KILL = {"max": 3, "by": "2026-12-11"}  # the council's first kill criterion: more than 3 eye fails by 11 Dec; the
# criteria file's `kill` replaces it (Plan 9: the date moves when the verdict page is ready)
RAN = ("pass", "flake", "fail-recorded")  # a step that ran to its end; "error" did not
EYE_OPTIONS = ["Pass", "Fail: say where", "Can't tell"]
MARK_OPTIONS = ["Accept", "Fail for P2-9", "It is a bar question (P2-9 decides the bar)"]
ORDER = ("fail", "verdict", "flake", "accepted", "n/a", "notEye", "notInPack", "pass")  # the verdict figure's order


def rule_page(rule) -> str:
    """The look page of a rule, `<page>.html#<ID>`, as `look_pages.build_pages` writes it (by its section's letter)."""
    import look_pages
    page = look_pages.SECTION_PAGES.get(rule.section[:1], ("index", ""))[0]
    return f"{page}.html#{rule.id}"


def _step_status(gate: dict, ref: str) -> str:
    """The status of `<step>` or `<step>:<part>` in gate.json, mapped for a criterion: pass, flake, fail, or n/a when
    it did not run."""
    step, _, part = ref.partition(":")
    record = gate.get("steps", {}).get(step)
    if record is None:
        return "n/a"
    status = (record.get("parts", {}).get(part) or {}).get("status") if part else record.get("status")
    if status is None:
        return "n/a"
    return {"pass": "pass", "flake": "flake"}.get(status, "fail")


def _combine(statuses) -> str:
    statuses = list(statuses)
    for status in ("fail", "verdict", "n/a", "flake", "accepted"):
        if status in statuses:
            return status
    return "pass"


def _lookup(data, path: str) -> list:
    """Every value at a dotted `path` of `data`, `*` standing for each key of a dict."""
    values = [data]
    for key in path.split("."):
        found = []
        for value in values:
            if not isinstance(value, dict):
                continue
            found += list(value.values()) if key == "*" else ([value[key]] if key in value else [])
        values = found
    return [value for value in values if isinstance(value, (int, float)) and not isinstance(value, bool)]


def _is_date(value) -> bool:
    """A `YYYY-MM-DD` day that exists (a `not-eye` verdict's `agreed`)."""
    if not (isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value)):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _eye_rows(rules, look: dict, verdicts: dict) -> list[dict]:
    not_in_pack = {entry["rule"]: entry for entry in look.get("notInPack", [])}
    whole = {entry["rule"]: entry for entry in look.get("wholeFrames", [])}
    rows = []
    for rule in rules:
        if "EYE" not in rule.check:
            continue
        cases = []
        for crop in look.get("crops", []):
            if rule.id in crop.get("rules", []) and crop["case"] not in cases:
                cases.append(crop["case"])
        for case in whole.get(rule.id, {}).get("cases", []):
            if case not in cases:
                cases.append(case)
        row = {"id": rule.id, "title": rule.title, "page": rule_page(rule), "cases": cases,
               "look": whole.get(rule.id, {}).get("look"), "status": "verdict", "words": ""}
        verdict = verdicts.get(rule.id)
        if rule.id in not_in_pack:
            entry = not_in_pack[rule.id]
            row.update(status="notInPack", words=f"not in the pack: {entry['why']}; passed on {entry['passed']}")
        elif verdict and verdict["answer"] in ("pass", "fail"):
            row.update(status=verdict["answer"], words=verdict.get("words", ""), date=verdict.get("date"))
        elif verdict and verdict["answer"] == "not-eye":
            row.update(status="notEye", words=verdict.get("words", ""))  # judged by no eye: no pass, no fail
        elif verdict:
            row["words"] = verdict.get("words", "")
        rows.append(row)
    return rows


def _criterion_rows(gate: dict, criteria: dict, eye: list[dict], verdicts: dict, tools: dict,
                    accepted_parts=()) -> list[dict]:
    """`accepted_parts`: step parts whose recorded fail the ledger accepts (`LAMP_PART`), read as "accepted"."""
    eye_status = {row["id"]: row["status"] for row in eye}
    rows = []
    for criterion in criteria["criteria"]:
        parts = {ref: "accepted" if ref in accepted_parts and _step_status(gate, ref) == "fail"
                 else _step_status(gate, ref) for ref in criterion["steps"]}
        statuses = list(parts.values())
        if criterion.get("allSteps"):
            ran = all(gate.get("steps", {}).get(step, {}).get("status") in RAN for step in GATE_STEPS if step != "page")
            statuses.append("pass" if ran else "fail")
        for rule_id in criterion["rules"]:
            status = eye_status.get(rule_id, "verdict")
            if status == "notEye":  # a rule no eye judges holds its criterion until Suhayb agrees it is not one
                status = "pass" if _is_date((verdicts.get(rule_id) or {}).get("agreed")) else "verdict"
            statuses.append({"notInPack": "pass"}.get(status, status))
        answer = None
        if criterion.get("question"):
            verdict = verdicts.get(criterion["id"])
            answer = verdict if verdict and verdict["answer"] in ("pass", "fail") else None
            statuses.append(answer["answer"] if answer else "verdict")
        missing = None
        if criterion.get("pack"):
            missing = (tools.get("pack") or {}).get("missing")
            statuses.append("n/a" if missing is None else "fail" if missing else "pass")
        figures = []
        for figure in criterion.get("figures", []):
            values = _lookup(tools.get(figure["part"], {}), figure["path"])
            figures.append({**figure, "value": max(values) if values else None})
        rows.append({"id": criterion["id"], "how": criterion["how"], "parts": parts, "rules": criterion["rules"],
                     "question": criterion.get("question"), "page": criterion.get("page"), "figures": figures,
                     "words": answer.get("words", "") if answer else "", "extra": criterion.get("extra", False),
                     "status": _combine(statuses), **({"missing": missing} if criterion.get("pack") else {})})
    return rows


# Marks made against the previous run itself: their own figure is the comparison, so the column shows none.
AGAINST_PREVIOUS = ("noise", "nightW")


def lamp_marks(rows: list, bar: float | None = None) -> dict:
    """[TH-50], the lamp homes' rows that miss their bar (`calibration.json`'s `lampRows`, `compare.lamp_rows`), as marks
    the ledger can accept: {"checks": {name: {value, bar, pass}}, "failed": [name]}, `name` being
    `lamp:<home>:<patch>`, `value` the glow-on over glow-off ratio and `bar` [1 - b, 1 + b] for `b` =
    `checks.lampLightChangeMax` of `config/tunables.json` (or `bar`). Rows within the bar or left out make none."""
    if bar is None:
        bar = json.loads((CONFIG / "tunables.json").read_text(encoding="utf-8"))["checks"]["lampLightChangeMax"]
    checks = {f"lamp:{row['home']}:{row['patch']}": {"value": row["ratio"], "bar": [1 - bar, 1 + bar], "pass": False}
              for row in rows if row.get("within") is False and row.get("ratio") is not None}
    return {"checks": checks, "failed": list(checks)}


LAMP_PART = "calibration-renders:lamp"  # the gate step part whose misses `lamp_marks` judges (criterion TH-50)
# A lamp mark's evidence when the roll-up has no calibration run's `calibration.json` to point at (`tools["lampEvidence"]`)
LAMP_EVIDENCE = "gate.json → calibration-renders"


def _previous_figure(name: str, previous: dict, left_out) -> object:
    kind, _, case = name.partition(":")
    if kind in AGAINST_PREVIOUS or kind == "lamp":  # a lamp row is glow on against glow off of one run
        return "—"
    if case in left_out:
        return "left out: its home changed"
    return previous[name]["value"] if name in previous else "new case"


def _mark_rows(summary: dict, previous_summary: dict | None, ledger: dict, verdicts: dict, left_out=(),
               lamp_evidence: str = LAMP_EVIDENCE) -> list[dict]:
    checks = summary.get("checks", {})
    previous = (previous_summary or {}).get("checks", {})
    rows = []
    for name in summary.get("failed", []):
        check = checks[name]
        status = mark_status(name, check, ledger)
        row = {"id": name, "figure": status["figure"], "value": check.get("value"), "bar": check.get("bar"),
               "status": status["status"], "accepted": status["accepted"], "barQuestion": False, "words": "", "answer": None,
               "previous": _previous_figure(name, previous, left_out),
               "evidence": lamp_evidence if name.startswith("lamp:") else "summary.json"}
        verdict = verdicts.get(name)
        if row["status"] == "fail" and verdict:
            row["words"], row["answer"] = verdict.get("words", ""), verdict["answer"]
            if verdict["answer"] == "accept":
                row.update(status="accepted", accepted={"date": verdict["date"], "figure": status["figure"],
                                                        "tolerance": None, "source": "verdict round"})
            elif verdict["answer"] == "bar-question":
                row["barQuestion"] = True
        rows.append(row)
    return rows


def _step_rows(gate: dict) -> list[dict]:
    """Every step and part of gate.json with its status, the gate page's steps table: a step no criterion reads still
    shows (final review C2). A part's `failed` or `missed` list is carried."""
    rows = []
    for step in GATE_STEPS:
        record = gate.get("steps", {}).get(step)
        if record is None:
            rows.append({"step": step, "part": None, "status": "not run"})
            continue
        rows.append({"step": step, "part": None, "status": record.get("status"),
                     **({"error": record["error"]} if record.get("error") else {})})
        for part, entry in record.get("parts", {}).items():
            row = {"step": step, "part": part, "status": entry.get("status"), "log": entry.get("log")}
            for key in ("failed", "missed"):
                if entry.get(key):
                    row[key] = entry[key]
            if entry.get("note"):  # a part that did not run says why (the verdict page without its bank)
                row["note"] = entry["note"]
            rows.append(row)
    return rows


def roll_up(gate: dict, summary: dict, previous_summary: dict | None, ledger: dict, criteria: dict, rules: list,
            look: dict, verdicts: dict, tools: dict | None = None, previous_rollup: dict | None = None) -> dict:
    """The gate page's rows (spec §6.3): criteria (from gate.json's step statuses, their eye rules and questions), marks
    (`summary["failed"]` with `mark_status`, a verdict-round answer and the previous run's figure, and the lamp rows
    that miss TH-50, `lamp_marks` of `tools["lampRows"]`, their evidence `tools["lampEvidence"]` (the calibration run's
    `calibration.json` from the gate folder, else `LAMP_EVIDENCE`); when the ledger or a verdict accepts all of them the
    criterion reading `LAMP_PART` is "accepted") and the EYE rules
    (notInPack, the verdict's pass or fail, `notEye` for a `not-eye` answer, else verdict; "Can't tell" stays
    verdict). The kill criterion is the criteria file's `kill`, else `KILL`. `tools` holds each check part's
    JSON (`"checks:<part>"`) for a criterion's `figures`; `previous_rollup` the last gate run's roll-up, for `changed`."""
    eye = _eye_rows(rules, look, verdicts)
    left_out = gate.get("steps", {}).get("preflight", {}).get("outputs", {}).get("leftOut", [])
    lamp = lamp_marks((tools or {}).get("lampRows") or [])
    marked = {**summary, "checks": {**summary.get("checks", {}), **lamp["checks"]},
              "failed": [*summary.get("failed", []), *lamp["failed"]]}
    marks = _mark_rows(marked, previous_summary, ledger, verdicts, left_out,
                       (tools or {}).get("lampEvidence") or LAMP_EVIDENCE)
    lamp_accepted = bool(lamp["failed"]) and all(row["status"] == "accepted" for row in marks
                                                 if row["id"] in lamp["failed"])
    rows = {"criteria": _criterion_rows(gate, criteria, eye, verdicts, tools or {},
                                        (LAMP_PART,) if lamp_accepted else ()),
            "marks": marks, "eye": eye}
    counts = {}
    for row in rows["criteria"] + rows["marks"] + rows["eye"]:
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    eye_fails = sum(row["status"] == "fail" for row in eye)
    kill = criteria.get("kill", KILL)
    changed = []
    if previous_rollup:
        before = {(kind, row["id"]): row["status"] for kind in ("criteria", "marks", "eye")
                  for row in previous_rollup.get(kind, [])}
        for kind in ("criteria", "marks", "eye"):
            for row in rows[kind]:
                was = before.get((kind, row["id"]), "absent")
                if was != row["status"]:
                    changed.append({"kind": kind, "id": row["id"], "was": was, "now": row["status"]})
    return {**rows, "steps": _step_rows(gate), "counts": counts, "eyeFails": eye_fails,
            "killCriterion": {"fails": eye_fails, "max": kill["max"], "by": kill["by"], "over": eye_fails > kill["max"]},
            "missingReferences": list(gate.get("steps", {}).get("renders", {}).get("outputs", {})
                                      .get("missingReferences", [])),
            "changed": changed, "tolerances": ledger.get("tolerances", {})}


# ---- the questions, the page, fails.md (spec §6.6, §6.9) ----

def questions(rollup: dict, look: dict, run_rel: str, bank: dict | None = None) -> list[dict]:
    """The verdict round's questions: one per eye rule still `verdict`, one per criterion question not answered, one per
    failed mark not answered. `page` is relative to the gate folder (`run_rel` is the run folder from it).

    With a `bank` (the eye-verdict question bank, `eye_questions.load_bank`), the eye rules and criterion questions
    whose id the bank serves (`eye_questions.served`) are not asked one by one: they become one question, `eye-round`,
    which points at `look/verdicts.html` and counts those still open. A rule the bank declares `notEye` is settled by
    the answers' import (it becomes a `not-eye` verdict), so it is neither asked nor counted. The marks are asked as
    before."""
    asked, in_round = [], 0
    served, not_eye = set(), set()
    if bank is not None:
        import eye_questions
        served = set(eye_questions.served(bank))
        not_eye = {entry["rule"] for entry in bank.get("notEye") or [] if isinstance(entry, dict) and "rule" in entry}
    for row in rollup["eye"]:
        if row["status"] != "verdict":
            continue
        if row["id"] in served:
            in_round += 1
            continue
        if row["id"] in not_eye:
            continue
        where = f"; whole frames: {row['look']}" if row.get("look") else ""
        asked.append({"id": row["id"], "kind": "eye",
                      "text": f"{row['id']} {row['title']} (cases: {', '.join(row['cases']) or 'none'}{where})",
                      "page": f"{run_rel}/look/{row['page']}", "options": list(EYE_OPTIONS)})
    for row in rollup["criteria"]:
        if row.get("question") and not row["words"] and row["status"] == "verdict":
            if row["id"] in served:
                in_round += 1
                continue
            asked.append({"id": row["id"], "kind": "criterion", "text": f"{row['id']}: {row['question']}",
                          "page": f"{run_rel}/look/{row['page']}" if row.get("page") else None,
                          "options": list(EYE_OPTIONS)})
    if in_round:
        open_now = "1 rule or criterion" if in_round == 1 else f"{in_round} rules and criteria"
        asked.insert(0, {"id": "eye-round", "kind": "eye", "options": [], "page": f"{run_rel}/look/verdicts.html",
                         "text": f"Answer the open questions on verdicts.html ({open_now} open)"})
    for row in rollup["marks"]:
        if row["status"] == "fail" and row["answer"] is None:
            asked.append({"id": row["id"], "kind": "mark",
                          "text": f"{row['id']} is {_fmt(row['figure'])} against its bar {_fmt(row['bar'])}",
                          "page": f"{run_rel}/look/index.html", "options": list(MARK_OPTIONS)})
    return asked


def _fmt(value) -> str:
    if isinstance(value, float):
        return f"{value:.4g}"
    if isinstance(value, dict):
        return "{" + ", ".join(f"{k} {_fmt(v)}" for k, v in value.items()) + "}"
    if isinstance(value, list):
        return "[" + ", ".join(_fmt(v) for v in value) + "]"
    return "" if value is None else str(value)


def _fails(rollup: dict, run_rel: str) -> list[str]:
    lines = []
    for row in rollup["eye"]:
        if row["status"] == "fail":
            lines.append(f"- eye {row['id']} {row['title']}: “{row['words']}” — {run_rel}/look/{row['page']}")
    for row in rollup["criteria"]:
        if row["status"] == "fail":
            failed = [ref for ref, status in row["parts"].items() if status == "fail"]
            details = {f"{step['step']}:{step['part']}": step.get("failed", []) + step.get("missed", [])
                       for step in rollup.get("steps", []) if step["part"]}
            failed = [ref + (f" ({', '.join(details[ref])})" if details.get(ref) else "") for ref in failed]
            what = ", ".join(failed) or (f"“{row['words']}”" if row["words"] else "its eye rules")
            if row.get("missing"):
                what = "missing cases " + ", ".join(row["missing"])
            logs = "gate.json" if failed else (f"{run_rel}/look/{row['page']}" if row.get("page") else "gate.html")
            lines.append(f"- criterion {row['id']}: {what} — {logs}")
    named = {ref for row in rollup["criteria"] if row["status"] == "fail"
             for ref, status in row["parts"].items() if status == "fail"}
    with_parts = {row["step"] for row in rollup.get("steps", []) if row["part"]}
    for row in rollup.get("steps", []):
        ref = row["step"] + (f":{row['part']}" if row["part"] else "")
        # marks: each failed mark has its own row, judged against the ledger; page: this roll-up is its run
        if (row["status"] in ("pass", "flake") or ref in named or row["step"] in ("marks", "page")
                or (ref == LAMP_PART and row["status"] == "fail-recorded")  # its misses are marks of their own
                or (not row["part"] and row["step"] in with_parts and row["status"] != "error")):
            continue
        where = row["step"] + (f":{row['part']}" if row["part"] else "")
        detail = ", ".join(row.get("failed", []) + row.get("missed", [])) or row.get("error", "")
        lines.append(f"- step {where}: {row['status']}{' — ' + detail if detail else ''} — {row.get('log') or 'gate.json'}")
    for row in rollup["marks"]:
        if row["status"] == "fail":
            tag = " (bar question)" if row["barQuestion"] else ""
            lines.append(f"- mark {row['id']}{tag}: {_fmt(row['figure'])} against {_fmt(row['bar'])} — {row['evidence']}")
    return lines


E = html.escape


def _link(href, text) -> str:
    return f'<a href="{E(href)}">{E(text)}</a>' if href else E(text)


def _criterion_tr(row: dict, run_rel: str) -> str:
    figure = ", ".join(f"{ref} {status}" for ref, status in row["parts"].items())
    figure += "".join(f" · {f['path']} {_fmt(f['value'])} {f.get('unit', '')}" for f in row["figures"])
    if row["rules"]:
        figure += " · rules " + ", ".join(row["rules"])
    if row["words"]:
        figure += " · " + row["words"]
    evidence = f"{run_rel}/look/{row['page']}" if row.get("page") else "gate.json"
    return (f"<tr class={E(row['status'])}><td>{E(row['id'])}{' *' if row['extra'] else ''}</td><td>{E(row['how'])}</td>"
            f"<td>{E(figure)}</td><td>{E(row['status'])}</td><td>{_link(evidence, 'evidence')}</td></tr>")


def _mark_tr(row: dict) -> str:
    status = row["status"] + (" " + row["accepted"]["date"] if row["accepted"] else "")
    status += " (bar question)" if row["barQuestion"] else ""
    return (f"<tr class={E(row['status'])}><td>{E(row['id'])}</td><td>{E(_fmt(row['figure']))}</td>"
            f"<td>{E(_fmt(row['bar']))}</td><td>{E(status)}</td><td>{E(_fmt(row['previous']))}</td>"
            f"<td>{_evidence_link(row['evidence'])}</td></tr>")


def _evidence_link(evidence: str) -> str:
    """A mark's evidence as a link: `summary.json` as `summary`, a calibration run's `.../calibration.json` as
    `calibration`, and `gate.json → calibration-renders` as a link to gate.json with the step named."""
    href, _, step = evidence.partition(" → ")
    return _link(href, href.rsplit("/", 1)[-1].removesuffix(".json") + (f" → {step}" if step else ""))


def _eye_tr(row: dict, run_rel: str) -> str:
    return (f"<tr class={E(row['status'])}><td>{E(row['id'])} {E(row['title'])}</td><td>{E(', '.join(row['cases']))}</td>"
            f"<td>{_link(f'{run_rel}/look/{row['page']}', 'page')}</td><td>{E(row['status'])}</td>"
            f"<td>{E(row['words'])}</td></tr>")


def _step_tr(row: dict) -> str:
    status = row["status"] or ""
    css = {"fail-recorded": "fail", "error": "fail", "not run": "verdict"}.get(status, status)
    detail = ", ".join(row.get("failed", []) + row.get("missed", [])) or row.get("error", "") or row.get("note", "")
    return (f"<tr class={E(css)}><td>{E(row['step'])}</td><td>{E(row['part'] or '')}</td><td>{E(status)}</td>"
            f"<td>{E(detail)}</td><td>{_link(row.get('log'), 'log') if row.get('log') else ''}</td></tr>")


STYLE = ("body{font-family:sans-serif;margin:1.5em}table{border-collapse:collapse}td,th{border:1px solid #ccc;"
         "padding:3px 6px;vertical-align:top}.fail td{background:#fdd}.verdict td{background:#ffd}"
         ".accepted td{background:#eef}.flake td{background:#fed}.notEye td{background:#eee}.figure{font-size:1.2em}")


def write_gate(folder: Path, rollup: dict, run_rel: str, run_name: str = "", bank: dict | None = None) -> None:
    """Writes `gate.html` (offline: relative links only), `questions.json` and `fails.md` into the gate folder.
    `run_rel` is the comparison run folder relative to the gate folder (`../<RUN>`); `bank`, the eye-verdict question
    bank, turns the eye questions of `questions.json` into one pointer to `verdicts.html` (`questions`)."""
    folder = Path(folder)
    counts = " · ".join(f"{status} {rollup['counts'][status]}" for status in ORDER if status in rollup["counts"])
    kill = rollup["killCriterion"]
    over = " — <b>over</b>" if kill["over"] else ""
    head = (f"<h1>Phase 2 gate {E(run_name)}</h1><p class=figure>{E(counts)}</p>"
            f"<p class=figure>Eye-rule fails: <b>{kill['fails']}</b> of {len(rollup['eye'])} against the kill "
            f"criterion's {kill['max']} by {E(kill['by'])}{over}</p>")
    if rollup["missingReferences"]:
        head += f"<p>No SunFlow reference (not a fail): {E(', '.join(rollup['missingReferences']))}</p>"
    changed = "".join(f"<li>{E(c['kind'])} {E(c['id'])}: {E(c['was'])} → {E(c['now'])}</li>" for c in rollup["changed"])
    calls = "".join(f"<li>{E(kind)}: {t['value']} — {E(t['source'])}</li>"
                    for kind, t in rollup.get("tolerances", {}).items() if t.get("call"))
    body = (head
            + "<h2>Criteria</h2><table><tr><th>Id</th><th>How shown</th><th>Figure</th><th>Status</th><th>Evidence</th></tr>"
            + "".join(_criterion_tr(row, run_rel) for row in rollup["criteria"])
            + "</table><p>* beyond the Phase 2 design's §8</p>"
            + "<h2>Marks</h2><table><tr><th>Mark</th><th>Figure</th><th>Bar</th><th>Status</th><th>Previous run</th>"
            + "<th>Evidence</th></tr>" + "".join(_mark_tr(row) for row in rollup["marks"]) + "</table>"
            + "<h2>Eye rules</h2><table><tr><th>Rule</th><th>Cases</th><th>Page</th><th>Status</th><th>His words</th></tr>"
            + "".join(_eye_tr(row, run_rel) for row in rollup["eye"]) + "</table>"
            + "<h2>Steps</h2><table><tr><th>Step</th><th>Part</th><th>Status</th><th>Failed</th><th>Log</th></tr>"
            + "".join(_step_tr(row) for row in rollup.get("steps", [])) + "</table>"
            + f"<h2>Changed since the previous gate run</h2>{'<ul>' + changed + '</ul>' if changed else '<p>None.</p>'}"
            + f"<h2>Tolerance calls</h2><ul>{calls}</ul>")
    (folder / "gate.html").write_text(
        f"<!DOCTYPE html><html><head><meta charset=utf-8><title>Phase 2 gate {E(run_name)}</title>"
        f"<style>{STYLE}</style></head><body>{body}</body></html>\n", encoding="utf-8")
    asked = questions(rollup, {}, run_rel, bank)
    (folder / "questions.json").write_text(json.dumps(asked, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    fails = _fails(rollup, run_rel)
    (folder / "fails.md").write_text(f"# Gate fails {run_name} ({date.today().isoformat()})\n\n"
                                     + ("\n".join(fails) if fails else "None.") + "\n", encoding="utf-8")
