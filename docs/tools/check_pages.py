#!/usr/bin/env python3
"""Check docs/backlog.html and docs/roadmap.html: fields, cross-references, the plan budget.

Each page is self-contained and holds its data as one JSON block,
`<script type="application/json" id="data">`. This checker keeps that data consistent and
the pages safe to open from a file:// path (no internet, nothing that turns text into markup).

Usage (from the repo root; standard library only):
    python3 docs/tools/check_pages.py                      # docs/backlog.html + docs/roadmap.html
    python3 docs/tools/check_pages.py BACKLOG.html ROADMAP.html   # two named pages

Every problem is printed on its own line, prefixed by the page's file name. A clean run
prints `pages: ok` and exits 0; any problem exits 1; wrong arguments exit 2.

The pages' non-JSON inline scripts are also run through `node --check`. Node is looked up on
PATH, then in the newest ~/.nvm/versions/node/*/bin; without it a note is printed and the
syntax check is skipped. The scripts are written to one temporary `<page>.js`, padded so a
line number in node's message is the line in the page.

Public functions (the tests and the page-editing workflow rely on these names):
    page_data(html)                        -> dict, the parsed data block (ValueError if unusable)
    write_page_data(path, data)            -> replaces the page's data block, in the pages' layout
    page_problems(html)                    -> offline and text-safety problems
    backlog_problems(backlog)              -> problems in the backlog data
    roadmap_problems(roadmap, backlog)     -> problems in the roadmap data and against the backlog
    main(argv=None)                        -> exit code

Editing a page (the two lines that keep its layout; see CLAUDE.md, "Editing the pages"):
    data = page_data(Path(path).read_text(encoding="utf-8"))   # change `data` in Python, then
    write_page_data(path, data)     # one record per line, every < written as \\u003c, the rest of the page untouched
"""

import datetime
import json
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

# ----------------------------------------------------------------- the data block

# One `<script type="application/json" id="data">...</script>`, attributes in either order.
_DATA_BLOCK = re.compile(
    r'<script\b(?=[^>]*\btype="application/json")(?=[^>]*\bid="data")[^>]*>(.*?)</script\s*>',
    re.I | re.S,
)


def _only_block(html):
    """The match of the page's single data block; ValueError if there is none or more than one."""
    blocks = list(_DATA_BLOCK.finditer(html))
    if not blocks:
        raise ValueError('no data block: expected one <script type="application/json" id="data">')
    if len(blocks) > 1:
        raise ValueError(f"{len(blocks)} data blocks: expected exactly one")
    return blocks[0]


def page_data(html):
    """The parsed JSON of the page's single data block; ValueError naming the problem."""
    block = _only_block(html)
    try:
        data = json.loads(block.group(1))
    except json.JSONDecodeError as err:
        line = html.count("\n", 0, block.start(1)) + err.lineno
        raise ValueError(f"invalid JSON in the data block at line {line}: {err.msg}") from None
    if not isinstance(data, dict):
        raise ValueError("the data block must hold a JSON object")
    return data


def _dump(value):
    return json.dumps(value, ensure_ascii=False)


def _is_record_list(value):
    """A non-empty list of objects: the lists the pages lay out one record per line."""
    return isinstance(value, list) and bool(value) and all(isinstance(v, dict) for v in value)


def _record_text(record):
    """One record on one line, with json.dumps' separators. A list of records inside it (a
    phase's plans) opens on that line and puts each of its own records on a line of its own."""
    fields = []
    for key, value in record.items():
        if _is_record_list(value):
            value = "[\n" + ",\n".join(_record_text(r) for r in value) + "\n]"
        else:
            value = _dump(value)
        fields.append(f"{_dump(key)}: {value}")
    return "{" + ", ".join(fields) + "}"


def _block_text(data):
    """The data block's text. Top-level values that are not lists of records stay compact on the
    first line; each list of records is one record per line. The backlog's one list opens on the
    first line (`{"version":1,"items":[`); with several lists (the roadmap's) each starts a line."""
    several = sum(_is_record_list(v) for v in data.values()) > 1
    text = ""
    for index, (key, value) in enumerate(data.items()):
        listed = _is_record_list(value)
        if index:
            text += "," + ("\n" if listed and several else "")
        if listed:
            text += f'{_dump(key)}:[\n' + ",\n".join(_record_text(r) for r in value) + "\n]"
        else:
            text += f"{_dump(key)}:{_dump(value)}"
    return "\n{" + text + "}\n"


def write_page_data(path, data):
    """Replace the page's data block with `data`, written in the layout both pages use: one backlog
    item, plan, done plan, change-log line and back-test line per line, and every `<` in a string
    as \\u003c. Everything outside the block stays byte for byte as it was. ValueError, and the
    page untouched, if the page has no single data block."""
    path = Path(path)
    html = path.read_bytes().decode("utf-8")
    block = _only_block(html)
    text = _block_text(data).replace("<", "\\u003c")
    path.write_bytes((html[: block.start(1)] + text + html[block.end(1):]).encode("utf-8"))


# ----------------------------------------------------------------- offline and text safety

# (construct, pattern). The data block is inert text and is blanked out before these run,
# so a note may mention fetch( or innerHTML. An outside address is http:, https: or
# protocol-relative (`//host`: from a file:// page it is a Windows network path).
_BANNED = [
    ("<script src=", re.compile(r"<script\b[^>]*\bsrc\s*=", re.I)),
    ("<link to http:, https: or //",
     re.compile(r"<link\b[^>]*?(?:\bhttps?:|\bhref\s*=\s*[\"']?//)[^\s\"'>]*", re.I)),
    ("@import of http:, https: or //",
     re.compile(r"@import\s*(?:url\(\s*)?[\"']?(?:https?:|//)[^\s\"')]*", re.I)),
    ("url( to http:, https: or //", re.compile(r"\burl\(\s*[\"']?(?:https?:|//)[^\s\"')]*", re.I)),
    ("fetch(", re.compile(r"\bfetch\s*\(")),
    ("XMLHttpRequest", re.compile(r"XMLHttpRequest")),
    ("innerHTML", re.compile(r"innerHTML")),
    ("outerHTML", re.compile(r"outerHTML")),
    ("insertAdjacentHTML", re.compile(r"insertAdjacentHTML")),
    ("document.write", re.compile(r"\bdocument\s*\.\s*write")),
]


def _line_of(text, offset):
    return text.count("\n", 0, offset) + 1


def page_problems(html):
    """Offline and text-safety problems: nothing external, nothing that turns text into markup,
    and no raw `<` inside the data block: writers escape every `<` in JSON strings as \\u003c.
    (`</script>` would end the block, and `<!--` followed by `<script` would make the browser's
    script parser ignore the block's own `</script>`; neither contains anything but `<`.)"""
    problems = []
    for block in _DATA_BLOCK.finditer(html):
        text = block.group(1)
        if "<" in text:
            line = _line_of(html, block.start(1) + text.index("<"))
            problems.append(
                f"data block contains a raw '<' at line {line}; write every < in its strings as \\u003c"
            )
    # Blank the data blocks (keeping their newlines) so line numbers still match the page.
    code = _DATA_BLOCK.sub(lambda m: "\n" * m.group(0).count("\n"), html)
    for construct, pattern in _BANNED:
        found = pattern.search(code)
        if found:
            problems.append(
                f"{construct} is not allowed (line {_line_of(code, found.start())}): "
                f"{found.group(0)[:80]!r}"
            )
    return problems


# ----------------------------------------------------------------- field checks

_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_WEEK = re.compile(r"\d{4}-W(?:0[1-9]|[1-4]\d|5[0-3])")
_COMMIT = re.compile(r"[0-9a-fA-F]{7,40}")


def _is_date(value):
    if not (isinstance(value, str) and _DATE.fullmatch(value)):
        return False
    try:
        datetime.date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _is_int(value, low, high):
    return isinstance(value, int) and not isinstance(value, bool) and low <= value <= high


def _is_text(value):
    return isinstance(value, str) and bool(value.strip())


def _keys(obj, expected, label, problems):
    """Report missing and unexpected keys of `obj`; False (and a problem) if it is no object."""
    if not isinstance(obj, dict):
        problems.append(f"{label}: must be an object")
        return False
    missing = [k for k in expected if k not in obj]
    extra = [k for k in obj if k not in expected]
    if missing:
        problems.append(f"{label}: missing {', '.join(missing)}")
    if extra:
        problems.append(f"{label}: unexpected {', '.join(extra)}")
    return True


def _text(obj, key, label, problems):
    if key in obj and not _is_text(obj[key]):
        problems.append(f"{label}: {key} must be a non-empty string")


def _choice(obj, key, allowed, label, problems):
    if key in obj and obj[key] not in allowed:
        problems.append(f"{label}: {key} {obj[key]!r} must be one of {', '.join(allowed)}")


def _date(obj, key, label, problems):
    if key in obj and not _is_date(obj[key]):
        problems.append(f"{label}: {key} {obj[key]!r} must be a date, YYYY-MM-DD")


def _list(obj, key, label, problems):
    """obj[key] if it is a list, else [] (with a problem unless the key is missing: _keys said so)."""
    value = obj.get(key, [])
    if isinstance(value, list):
        return value
    problems.append(f"{label}: {key} must be a list")
    return []


# ----------------------------------------------------------------- backlog

_BL_ID = re.compile(r"BL-\d{3}")
_REQ = re.compile(r"UC-\d+|AC-\d+-\d+|TH-\d+|[GT]\d+")
_BL_KEYS = ("id", "title", "kind", "area", "phase", "priority", "size", "status", "slot", "reqs",
            "source", "note")
_KINDS = ("feature", "bug", "debt", "tool", "records")
_PRIORITIES = ("P1", "P2", "P3")
_SIZES = ("S", "M", "L")
# The last phase: 5 since the Phase 3 design (17 Dec 2026) put Video in Phase 4 and the cloud in Phase 5.
LAST_PHASE = 5

_STATUSES = ("open", "planned", "in plan", "done", "dropped")
_NOT_FINISHED = ("open", "planned", "in plan")
_FINISHED = ("done", "dropped")


def backlog_problems(backlog):
    """Problems in `{"version": 1, "items": [...]}`: fields, values, unique ids, slots."""
    problems = []
    if not _keys(backlog, ("version", "items"), "backlog", problems):
        return problems
    if "version" in backlog and backlog["version"] != 1:
        problems.append(f"backlog: version {backlog['version']!r} must be 1")
    seen = set()
    for index, item in enumerate(_list(backlog, "items", "backlog", problems)):
        ident = item.get("id") if isinstance(item, dict) else None
        label = ident if isinstance(ident, str) and ident else f"items[{index}]"
        if not _keys(item, _BL_KEYS, label, problems):
            continue
        if "id" in item:
            if not (isinstance(ident, str) and _BL_ID.fullmatch(ident)):
                problems.append(f"{label}: id {ident!r} must look like BL-001")
            elif ident in seen:
                problems.append(f"{label}: duplicate id (items[{index}])")
            else:
                seen.add(ident)
        _choice(item, "kind", _KINDS, label, problems)
        _choice(item, "priority", _PRIORITIES, label, problems)
        _choice(item, "size", _SIZES, label, problems)
        _choice(item, "status", _STATUSES, label, problems)
        if "phase" in item and not _is_int(item["phase"], 2, LAST_PHASE):
            problems.append(f"{label}: phase {item['phase']!r} must be an integer from 2 to {LAST_PHASE}")
        for key in ("area", "title", "source", "note"):
            _text(item, key, label, problems)
        if "reqs" in item:
            reqs = item["reqs"]
            if not isinstance(reqs, list):
                problems.append(f"{label}: reqs must be a list")
            else:
                for req in reqs:
                    if not (isinstance(req, str) and _REQ.fullmatch(req)):
                        problems.append(
                            f"{label}: reqs entry {req!r} must look like UC-41, AC-11-4, TH-50, G1 or T2"
                        )
        if "slot" in item and item["slot"] is not None and not isinstance(item["slot"], str):
            problems.append(f"{label}: slot must be a string or null")
        if item.get("status") in ("planned", "in plan") and not item.get("slot"):
            problems.append(f"{label}: status {item['status']!r} needs a slot")
    return problems


# ----------------------------------------------------------------- roadmap

_ROADMAP_KEYS = ("version", "updated", "phases", "done", "changelog", "backtest")
_PHASE_KEYS = ("phase", "title", "milestone", "gatePassed", "budget", "plans")
_BUDGET_KEYS = ("plans", "setBy", "date")
_PLAN_KEYS = ("id", "title", "goal", "items", "size", "targetWeek", "status")
_DONE_KEYS = ("id", "title", "phase", "started", "merged", "commit", "origin")
_PLAN_STATUSES = ("next", "planned", "proposed")
_ORIGINS = ("roadmap plan", "finding plan")


def _phase_label(phase, index):
    number = phase.get("phase") if isinstance(phase, dict) else None
    return f"Phase {number}" if _is_int(number, 0, LAST_PHASE) else f"phases[{index}]"


def _check_budget(budget, label, problems):
    if budget is None:
        return
    if not isinstance(budget, dict):
        problems.append(f"{label}: budget must be null or an object")
        return
    where = f"{label}: budget"
    _keys(budget, _BUDGET_KEYS, where, problems)
    ids = _list(budget, "plans", where, problems)
    if not all(isinstance(i, str) and i for i in ids):
        problems.append(f"{where} plans must be a list of plan ids")
    _text(budget, "setBy", where, problems)
    if "date" in budget and not _is_date(budget["date"]):
        problems.append(f"{where} date {budget['date']!r} must be a date, YYYY-MM-DD")


def _check_plan(plan, label, problems):
    if not _keys(plan, _PLAN_KEYS, label, problems):
        return
    for key in ("title", "goal"):
        _text(plan, key, label, problems)
    _choice(plan, "size", _SIZES, label, problems)
    _choice(plan, "status", _PLAN_STATUSES, label, problems)
    if "targetWeek" in plan and not (
        isinstance(plan["targetWeek"], str) and _WEEK.fullmatch(plan["targetWeek"])
    ):
        problems.append(f"{label}: targetWeek {plan['targetWeek']!r} must be a week, YYYY-Www")
    for item in _list(plan, "items", label, problems):
        if not (isinstance(item, str) and _BL_ID.fullmatch(item)):
            problems.append(f"{label}: items entry {item!r} must look like BL-001")


def _check_done_plan(plan, label, problems):
    if not _keys(plan, _DONE_KEYS, label, problems):
        return
    _text(plan, "title", label, problems)
    if "phase" in plan and not _is_int(plan["phase"], 0, LAST_PHASE):
        problems.append(f"{label}: phase {plan['phase']!r} must be an integer from 0 to {LAST_PHASE}")
    for key in ("started", "merged"):
        _date(plan, key, label, problems)
    if "commit" in plan and not (isinstance(plan["commit"], str) and _COMMIT.fullmatch(plan["commit"])):
        problems.append(f"{label}: commit {plan['commit']!r} must be 7 to 40 hex characters")
    _choice(plan, "origin", _ORIGINS, label, problems)


def _check_shapes(roadmap, problems):
    """Field-level checks. Returns (open plans as (phase number, plan), done plans)."""
    if not _keys(roadmap, _ROADMAP_KEYS, "roadmap", problems):
        return [], []
    if "version" in roadmap and roadmap["version"] != 1:
        problems.append(f"roadmap: version {roadmap['version']!r} must be 1")
    _date(roadmap, "updated", "roadmap", problems)

    open_plans, numbers = [], Counter()
    for index, phase in enumerate(_list(roadmap, "phases", "roadmap", problems)):
        label = _phase_label(phase, index)
        if not _keys(phase, _PHASE_KEYS, label, problems):
            continue
        number = phase.get("phase")
        if "phase" in phase and not _is_int(number, 0, LAST_PHASE):
            problems.append(f"{label}: phase {number!r} must be an integer from 0 to {LAST_PHASE}")
        if _is_int(number, 0, LAST_PHASE):
            numbers[number] += 1
        for key in ("title", "milestone"):
            _text(phase, key, label, problems)
        if phase.get("gatePassed") is not None and not _is_date(phase["gatePassed"]):
            problems.append(
                f"{label}: gatePassed {phase['gatePassed']!r} must be a date, YYYY-MM-DD, or null"
            )
        _check_budget(phase.get("budget"), label, problems)
        for j, plan in enumerate(_list(phase, "plans", label, problems)):
            pid = plan.get("id") if isinstance(plan, dict) else None
            plan_label = f"plan {pid}" if _is_text(pid) else f"{label} plans[{j}]"
            _check_plan(plan, plan_label, problems)
            if isinstance(plan, dict):
                open_plans.append((number, plan))
    for number, count in numbers.items():
        if count > 1:
            problems.append(f"Phase {number} appears more than once in phases")

    done = []
    for index, plan in enumerate(_list(roadmap, "done", "roadmap", problems)):
        pid = plan.get("id") if isinstance(plan, dict) else None
        _check_done_plan(plan, f"done plan {pid}" if _is_text(pid) else f"done[{index}]", problems)
        if isinstance(plan, dict):
            done.append(plan)

    for index, line in enumerate(_list(roadmap, "changelog", "roadmap", problems)):
        label = f"changelog[{index}]"
        if _keys(line, ("date", "text"), label, problems):
            _date(line, "date", label, problems)
            _text(line, "text", label, problems)

    for index, line in enumerate(_list(roadmap, "backtest", "roadmap", problems)):
        label = f"backtest[{index}]"
        if not _keys(line, ("plan", "finding", "gateCriterion", "wouldFail", "note"), label, problems):
            continue
        for key in ("plan", "finding", "note"):
            _text(line, key, label, problems)
        if "gateCriterion" in line and line["gateCriterion"] is not None and not _is_text(
            line["gateCriterion"]
        ):
            problems.append(f"{label}: gateCriterion must be a non-empty string or null")
        if "wouldFail" in line and not isinstance(line["wouldFail"], bool):
            problems.append(f"{label}: wouldFail must be true or false")
    return open_plans, done


def _plan_ids(plans):
    return [p["id"] for p in plans if _is_text(p.get("id"))]


def _items_of(plan):
    items = plan.get("items")
    return [i for i in items if isinstance(i, str)] if isinstance(items, list) else []


def _check_budgets(phases, open_plans, done_ids, problems):
    """The plan ids of a phase with a budget and `budget.plans` are the same set. A finished plan
    lives only in `done`, so a budget may still name it."""
    for index, phase in enumerate(phases):
        budget = phase.get("budget") if isinstance(phase, dict) else None
        if not (isinstance(budget, dict) and isinstance(budget.get("plans"), list)):
            continue
        label = _phase_label(phase, index)
        in_phase = _plan_ids([p for n, p in open_plans if n == phase.get("phase")])
        for pid in in_phase:
            if pid not in budget["plans"]:
                problems.append(f"plan {pid} is in {label} but not in its approved budget")
        for pid in budget["plans"]:
            if isinstance(pid, str) and pid not in in_phase and pid not in done_ids:
                problems.append(f"plan {pid} is in the {label} approved budget but not in its plans")


def _duplicate_plan_ids(open_plans, done, problems):
    where = {}
    for number, plan in open_plans:
        if _is_text(plan.get("id")):
            where.setdefault(plan["id"], []).append(f"Phase {number}")
    for pid in _plan_ids(done):
        where.setdefault(pid, []).append("done")
    for pid, places in where.items():
        if len(places) > 1:
            problems.append(f"plan {pid} is defined more than once ({', '.join(places)})")


def _numbered_phases(phases):
    """(number, phase) for each phase with a usable number, lowest first."""
    usable = [(p["phase"], p) for p in phases if isinstance(p, dict) and _is_int(p.get("phase"), 0, LAST_PHASE)]
    return sorted(usable, key=lambda pair: pair[0])


def _budget_plans(phase):
    """The plan ids of the phase's approved budget, or None if it has none."""
    budget = phase.get("budget")
    if not isinstance(budget, dict):
        return None
    ids = budget.get("plans")
    return [i for i in ids if isinstance(i, str)] if isinstance(ids, list) else []


def _gate_problems(numbered, open_plans, problems):
    """Gates pass in order, and a phase whose gate passed has no open plan. Returns the current
    phase: the lowest whose gate has not passed (`gatePassed` null), or None if all have."""
    current, last = None, None  # last: (number, date) of the latest gate passed so far
    for number, phase in numbered:
        date = phase.get("gatePassed")
        if date is None:
            current = number if current is None else current
            continue
        label = f"Phase {number}"
        if current is not None:
            problems.append(f"{label} gatePassed is set but the Phase {current} gate has not passed")
        for pid in _plan_ids([p for n, p in open_plans if n == number]):
            problems.append(f"plan {pid} is still open in {label}, whose gate passed on {date}")
        if _is_date(date):
            if last is not None and date < last[1]:
                problems.append(f"{label} gatePassed {date} is before Phase {last[0]}'s, {last[1]}")
            last = (number, date)
    return current


def _unbudgeted_plan_problems(open_plans, budgets, problems):
    """A phase without an approved budget holds proposed plans only: a plan is `planned` or
    `next` only inside a budget."""
    for number, plan in open_plans:
        status = plan.get("status")
        if (_is_int(number, 0, LAST_PHASE) and budgets.get(number) is None and _is_text(plan.get("id"))
                and status in ("next", "planned")):
            problems.append(
                f"plan {plan['id']} is in Phase {number}, which has no approved budget: "
                f"its status must be proposed, not {status}"
            )


def _first_unfinished(open_plans, current, budget_ids):
    """The first plan of the current phase's budget that is not done, or None: the gate is next
    (every budget plan is done), the phase has no budget, or no phase is current."""
    if budget_ids is None:
        return None
    in_phase = set(_plan_ids([p for n, p in open_plans if n == current]))
    return next((i for i in budget_ids if i in in_phase), None)


def _next_plan_problems(open_plans, budgets, current, first, problems):
    """`next` marks the first unfinished plan of the current phase's budget, and nothing else: once
    that budget is all done the gate is next, and before a budget exists there is no plan to start.
    (A plan in a phase without a budget is reported by _unbudgeted_plan_problems.)"""
    next_ids = [p["id"] for n, p in open_plans if p.get("status") == "next" and _is_text(p.get("id"))
                and budgets.get(n) is not None]
    if first is None:
        if current is None:
            why = "every phase gate has passed"
        elif budgets.get(current) is None:
            why = f"Phase {current}, the current phase, has no approved budget"
        else:
            why = f"every plan of the Phase {current} budget is done, so the gate is next"
        for pid in next_ids:
            problems.append(f"plan {pid} has status next but {why}")
    elif len(next_ids) != 1:
        problems.append(
            "exactly one plan must have status next, found "
            + (", ".join(next_ids) if next_ids else "none")
        )
    elif next_ids[0] != first:
        problems.append(
            f"plan {next_ids[0]} has status next but the first unfinished plan of the "
            f"Phase {current} budget is {first}"
        )


def _slot_text(slot):
    return "null" if slot is None else str(slot)


def _reference_problems(plans_by_id, items, done_ids, problems):
    """Plans and backlog items refer to each other: items exist, slots name plans, both agree.
    A slot is null, or names an open plan that lists the item, or (done/dropped items) a done plan."""
    for pid, plan in plans_by_id.items():
        for bl_id in _items_of(plan):
            if bl_id not in items:
                problems.append(f"plan {pid} lists {bl_id} which is not in the backlog")
            elif items[bl_id].get("slot") != pid:
                problems.append(
                    f"plan {pid} lists {bl_id} but its slot is {_slot_text(items[bl_id].get('slot'))}"
                )
    for bl_id, item in items.items():
        slot = item.get("slot")
        if not isinstance(slot, str):
            continue
        if slot in plans_by_id:
            if bl_id not in _items_of(plans_by_id[slot]):
                problems.append(f"{bl_id} has slot {slot} but plan {slot} does not list it")
        elif slot in done_ids:
            # A done plan has no items list; a finished item keeps its slot as the history of
            # which plan closed it. An unfinished item cannot be in a plan that is over.
            if item.get("status") not in _FINISHED:
                problems.append(
                    f"{bl_id} has slot {slot} but that plan is already done "
                    f"(only a done or dropped item keeps a done plan's slot)"
                )
        else:
            problems.append(f"{bl_id} has slot {slot} but no plan {slot} exists")


def _slot_problems(items, open_plans, budgets, problems):
    """An open item is not slotted. A planned or in-plan item's slot names a plan of its phase's
    approved budget (a proposed plan of a phase with no budget takes no items yet)."""
    home = {p["id"]: n for n, p in open_plans if _is_text(p.get("id"))}
    for bl_id, item in items.items():
        status, slot = item.get("status"), item.get("slot")
        if status == "open" and slot is not None:
            problems.append(
                f"{bl_id} is open but has slot {_slot_text(slot)}: only a planned or in plan item "
                f"is slotted, an open item has slot null"
            )
        elif status in ("planned", "in plan") and isinstance(slot, str) and slot in home:
            budget_ids = budgets.get(home[slot])
            if budget_ids is None:
                problems.append(
                    f"{bl_id} has slot {slot} but Phase {home[slot]} has no approved budget, "
                    f"so its plans take no items yet"
                )
            elif slot not in budget_ids:
                problems.append(f"{bl_id} has slot {slot} but plan {slot} is not in the "
                                f"Phase {home[slot]} budget")


def _backlog_items_by_id(backlog):
    listed = backlog.get("items") if isinstance(backlog, dict) else None
    if not isinstance(listed, list):
        return {}
    return {i["id"]: i for i in listed if isinstance(i, dict) and isinstance(i.get("id"), str)}


def roadmap_problems(roadmap, backlog):
    """Problems in the roadmap data, and in how it and the backlog refer to each other."""
    problems = []
    if not isinstance(roadmap, dict):
        return ["roadmap: must be an object"]
    open_plans, done = _check_shapes(roadmap, problems)
    done_ids = set(_plan_ids(done))
    phases = roadmap["phases"] if isinstance(roadmap.get("phases"), list) else []

    _duplicate_plan_ids(open_plans, done, problems)
    _check_budgets(phases, open_plans, done_ids, problems)

    # The current phase is the lowest whose gate has not passed. Its budget's first unfinished plan
    # is `next`; with every budget plan done the gate is next, and a phase without a budget (its
    # design not yet approved) holds proposed plans only.
    numbered = _numbered_phases(phases)
    budgets = {n: _budget_plans(p) for n, p in numbered}
    current = _gate_problems(numbered, open_plans, problems)
    first = _first_unfinished(open_plans, current, budgets.get(current))
    _unbudgeted_plan_problems(open_plans, budgets, problems)
    _next_plan_problems(open_plans, budgets, current, first, problems)

    items = _backlog_items_by_id(backlog)
    plans_by_id = {p["id"]: p for _, p in open_plans if _is_text(p.get("id"))}
    _reference_problems(plans_by_id, items, done_ids, problems)
    _slot_problems(items, open_plans, budgets, problems)

    # P1 breaks something that worked: it goes into the next plan of the budget, which is the
    # budget's first unfinished plan, whatever the `next` flags say. With no such plan (the gate
    # is next, or the phase has no budget) it moves at the gate, or into the no-go plan.
    for bl_id, item in items.items():
        if (first is not None and item.get("priority") == "P1" and item.get("phase") == current
                and item.get("status") in _NOT_FINISHED and item.get("slot") != first):
            problems.append(
                f"{bl_id} is an open P1 of Phase {current} but its slot is "
                f"{_slot_text(item.get('slot'))}, not the next plan of its budget, {first}"
            )
    return problems


# ----------------------------------------------------------------- node --check

_SCRIPT = re.compile(r"<script\b([^>]*)>(.*?)</script\s*>", re.I | re.S)
_TYPE_ATTR = re.compile(r"""\btype\s*=\s*["']?([^"'\s>]+)""", re.I)


def _find_node():
    """node on PATH, else the newest ~/.nvm/versions/node/*/bin/node, else None."""
    on_path = shutil.which("node")
    if on_path:
        return on_path

    def version(path):
        return tuple(int(n) for n in re.findall(r"\d+", path.parts[-3]))

    candidates = list(Path.home().glob(".nvm/versions/node/*/bin/node"))
    return str(max(candidates, key=version)) if candidates else None


def _inline_scripts(html):
    """The page's non-JSON inline scripts, as one text padded so its line numbers are the page's."""
    out = ""
    for script in _SCRIPT.finditer(html):
        attrs, text = script.group(1), script.group(2)
        kind = _TYPE_ATTR.search(attrs)
        if re.search(r"\bsrc\s*=", attrs, re.I) or (kind and "json" in kind.group(1).lower()):
            continue
        if text.strip():
            line = html.count("\n", 0, script.start(2))
            out += "\n" * max(line - out.count("\n"), 0) + text
    return out


def _node_problems(name, html, node):
    script = _inline_scripts(html)
    if not script:
        return []
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp, f"{name}.js")
        path.write_text(script, encoding="utf-8")
        result = subprocess.run([node, "--check", str(path)], capture_output=True, text=True)
    if result.returncode == 0:
        return []
    detail = [line for line in result.stderr.splitlines()
              if line.strip() and not line.startswith(("    at ", "Node.js v"))]
    return ["node --check failed:"] + detail


# ----------------------------------------------------------------- main


def _default_paths():
    root = Path(__file__).resolve().parents[2]
    return [root / "docs" / "backlog.html", root / "docs" / "roadmap.html"]


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) not in (0, 2):
        print("usage: check_pages.py [BACKLOG.html ROADMAP.html]")
        return 2
    paths = [Path(a) for a in argv] if argv else _default_paths()

    report = []  # (page name, problem)
    texts, data = {}, {}
    for path in paths:
        try:
            texts[path] = path.read_text(encoding="utf-8")
        except OSError as err:
            reason = "file not found" if isinstance(err, FileNotFoundError) else "cannot read"
            report.append((path.name, f"{reason}: {path}"))
            continue
        report += [(path.name, p) for p in page_problems(texts[path])]
        try:
            data[path] = page_data(texts[path])
        except ValueError as err:
            report.append((path.name, str(err)))

    backlog_path, roadmap_path = paths
    if backlog_path in data:
        report += [(backlog_path.name, p) for p in backlog_problems(data[backlog_path])]
    if roadmap_path in data:
        if backlog_path in data:
            report += [(roadmap_path.name, p)
                       for p in roadmap_problems(data[roadmap_path], data[backlog_path])]
        else:
            report.append((roadmap_path.name,
                           f"cross-references not checked: {backlog_path.name} has no usable data"))

    notes = []
    scripted = [(path, html) for path, html in texts.items() if _inline_scripts(html)]
    if scripted:
        node = _find_node()
        if node is None:
            notes.append("node not found: skipping the script syntax check")
        for path, html in scripted if node else []:
            report += [(path.name, p) for p in _node_problems(path.name, html, node)]

    for name, problem in report:
        print(f"{name}: {problem}")
    for note in notes:
        print(note)
    if report:
        return 1
    print("pages: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
