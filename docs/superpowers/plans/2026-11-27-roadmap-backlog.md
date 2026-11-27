# Roadmap and Backlog Pages — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Status:** **approved by Suhayb on 27 Nov 2026** (design approved the same day). Execution (his standing preference):
subagent-driven, on its own worktree branch `roadmap-backlog`, merged into `main` only on his explicit OK.

**Goal:** Two self-contained pages, `docs/backlog.html` (every open item) and `docs/roadmap.html` (phases, plan budgets,
done plans), a stdlib checker that keeps their data consistent, and the CLAUDE.md rules that make every session follow them.

**Architecture:** Each page holds its data as one JSON block (`<script type="application/json" id="data">`) that Claude
edits, and a small inline script that draws it with DOM text nodes. `docs/tools/check_pages.py` reads both pages, checks the
data against the design's fields and cross-references, and checks the pages stay offline-safe; its tests are stdlib
`unittest`. The first content consolidates the seven per-plan backlog files and builds the roadmap from the project's goals.

**Tech Stack:** HTML, CSS and plain JavaScript (no libraries); Python 3 standard library (`json`, `re`, `html.parser`,
`unittest`, `subprocess`); `node --check` (Node 24 is installed) for the pages' scripts.

**Spec:** `docs/superpowers/specs/2026-11-27-roadmap-backlog-design.md` (approved 27 Nov 2026, commit `cc98eb0`), with its
council review `2026-11-27-roadmap-backlog-design-review.md`.

## Global Constraints

- Pages: self-contained, no internet, no libraries, no build step; they open from
  `\\wsl.localhost\Arch\home\suhayb\repos\sh3d\sh3d-gpu-starter\sh3d-gpu\docs\<page>.html` with Win+R in Edge or Chrome.
- Each page has exactly one `<script type="application/json" id="data">` block, one item per line; Claude edits only that
  block after Task 2.
- Field names and values verbatim from the design: backlog item `id` (`BL-001`…), `title`, `kind` (feature, bug, debt, tool,
  records), `area`, `phase`, `priority` (P1, P2, P3), `size` (S, M, L), `status` (open, planned, in plan, done, dropped),
  `slot`, `reqs`, `source`, `note`.
- Priority orders work and never adds a plan: P1 = breaks something that worked, goes into the next plan of the budget; P2 =
  serves this phase's goal or gate, a budget plan if one has room, else the next phase; P3 = later.
- Phase 2's budget (Suhayb, 27 Nov 2026): lenses → gate dry run → one fix plan → the gate; open items at the gate move to
  Phase 3; a no-go gets one plan for its fails; only Suhayb changes a budget.
- The checker and its tests use the Python standard library only.
- Nothing under `render-core/`, `plugin/`, `config/`, `schema/` or the requirements workbook changes.
- The seven `docs/superpowers/plans/*-backlog.md` files get one pointer line at the top and are never edited again.
- Commits: one concern each, ending with the committing model's `Co-Authored-By:` line.

## Review Focus

1. **Text with `<`, `>`, `&` or `</script>`** (the repo's notes are full of `<case>`, `<RUN>`, `<id>`) shows as text and
   breaks neither the page nor its data block → Task 1 (checker rule and test), Task 2 (drawn with text nodes).
2. **Opened from `\\wsl.localhost\...` (a `file://` page)**: no `fetch`, no external script, style or font → Task 1.
3. **A finding added as a new plan to the current phase** (the tunnel's way back in): the checker names the plan that is not
   in the phase's approved budget → Task 1.
4. **Dangling references**: a slot naming no plan, a plan listing a missing item, an item slotted but not listed by its plan →
   Task 1, each named in the error.
5. **An open P1 of the current phase not in the next unfinished budget plan** → Task 1.

---

## Before you start (coordinator, once)

```bash
cd /home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu
git worktree add -b roadmap-backlog .claude/worktrees/roadmap-backlog main
```

Then EnterWorktree by path. No symlinks and no render-core venv are needed (nothing here reads `vendor/`, the golden scenes
or LuxCore). `$CHECK` below is `python3 docs/tools/check_pages.py`; `$TESTS` is
`python3 -m unittest discover -s docs/tools -p 'test_*.py' -v`.
Teardown after the merge: `git worktree remove .claude/worktrees/roadmap-backlog`, then `git branch -d roadmap-backlog`.

### Task 1: The page checker

**Model:** sonnet.

**Files:**
- Create: `docs/tools/check_pages.py`, `docs/tools/test_check_pages.py`

**Interfaces:**
- Produces, in `check_pages.py`:
  - `page_data(html: str) -> dict`: the parsed JSON of the single data block; `ValueError` naming the problem (no block, more
    than one, invalid JSON with its line).
  - `page_problems(html: str) -> list[str]`: offline and text-safety rules: no `<script src=`; no `<link`, `@import` or
    `url(` to `http:`/`https:`; no `fetch(` or `XMLHttpRequest`; no `innerHTML`, `outerHTML`, `insertAdjacentHTML` or
    `document.write`; the data block contains no `</` (writers escape `<` in JSON strings as `<`).
  - `backlog_problems(backlog: dict) -> list[str]`: `{"version": 1, "items": [...]}`; every item has exactly the design's
    keys; `id` matches `^BL-\d{3}$` and is unique; `kind`, `priority`, `size`, `status` in the Global Constraints' values;
    `phase` an int from 2 to 4; `area`, `title`, `source`, `note` non-empty strings; `reqs` a list of strings matching
    `^(UC-\d+|AC-\d+-\d+|TH-\d+|[GT]\d+)$`; `slot` a string or null; status `planned` or `in plan` requires a slot.
  - `roadmap_problems(roadmap: dict, backlog: dict) -> list[str]`, roadmap shape:
    `{"version": 1, "updated": "YYYY-MM-DD", "phases": [...], "done": [...], "changelog": [...], "backtest": [...]}`;
    a phase `{"phase": int, "title", "milestone", "budget": {"plans": [ids], "setBy": str, "date": "YYYY-MM-DD"} | null,
    "plans": [{"id", "title", "goal", "items": [BL ids], "size": S|M|L, "targetWeek": "YYYY-Www", "status": next|planned|proposed}]}`;
    a done plan `{"id", "title", "phase", "started", "merged" (dates), "commit" (7-40 hex), "origin": "roadmap plan"|"finding plan"}`;
    a change-log line `{"date", "text"}`; a back-test line `{"plan", "finding", "gateCriterion": str | null, "wouldFail": bool, "note"}`.
    Rules: plan ids unique across phases and `done`; in a phase with a budget, its plan ids and `budget.plans` are the same
    set ("plan <id> is in Phase <n> but not in its approved budget" / the reverse); the current phase (the lowest phase with
    a plan not done) has a budget; exactly one plan has status `next`, the first unfinished plan of the current phase's
    budget; every id in a plan's `items` exists in the backlog; every backlog `slot` names an existing plan and that plan
    lists the item, and every listed item has that slot; an open P1 item of the current phase has the `next` plan as its slot.
  - `main(argv: list[str] | None = None) -> int`: checks `docs/backlog.html` and `docs/roadmap.html` (paths relative to the
    repo root found from the script's location, or two paths given), prints each problem on its own line prefixed by the
    page's name, runs `node --check` on each page's non-JSON inline scripts written to a temporary file (prints a note and
    skips when `node` is not on PATH), prints `pages: ok` and returns 0 when clean, else 1.

- [ ] **Step 1: Write the failing tests** in `test_check_pages.py`, building small pages and data in the test (a helper
  `page(data: dict, script: str = "") -> str`). One test per rule above, each asserting the problem list names the offending
  id or construct; and `test_a_note_with_angle_brackets_round_trips`: data whose note is `"render <case></script>"`
  written with `<` escaped passes `page_problems` and `page_data` returns the note unchanged; and
  `test_a_clean_pair_has_no_problems` (a three-plan budget, one P1 slotted into the `next` plan, one done plan).
- [ ] **Step 2: Run** `$TESTS`: FAIL (module missing).
- [ ] **Step 3: Implement** `check_pages.py` (stdlib only; module docstring with usage).
- [ ] **Step 4: Run** `$TESTS`: all pass, no warnings.
- [ ] **Step 5: Commit** — `docs/tools/check_pages.py checks the roadmap and backlog pages: fields, cross-references, the plan budget, offline-safe`.

### Task 2: The two pages

**Model:** sonnet.

**Files:**
- Create: `docs/backlog.html`, `docs/roadmap.html` (each with a small sample data set that passes `$CHECK`)

**Interfaces:**
- Consumes: the data shapes of Task 1.
- Produces: the drawing scripts; later tasks change only the data blocks.

- [ ] **Step 1: Backlog page.** A summary line (open items by priority and by phase); filters for status, priority, phase,
  kind and area; a search box over title, note and source; a table of every field, sortable by clicking a header; done and
  dropped hidden unless "show done and dropped" is ticked; each `slot` and the link to `roadmap.html` relative.
- [ ] **Step 2: Roadmap page.** At the top, the current phase, its milestone and the `next` plan; a week-by-week timeline (done
  plans as bars from `started` to `merged`, budget plans at their `targetWeek`, a marker for this week); per phase its
  budget in order (with "budget set by … on …") and its proposed plans; the done table with `origin`; the back-test table;
  the change log, newest first; a link to `backlog.html`.
- [ ] **Step 3: Style.** Readable on a laptop and in print; colours as CSS variables with a `prefers-color-scheme: dark`
  set; text drawn with `textContent` / `createTextNode` only.
- [ ] **Step 4: Run** `$CHECK`: `pages: ok`. Open both pages in a browser from the WSL path or with
  `cmd.exe /c start "" "$(wslpath -w docs/roadmap.html)"` and check that each part draws; describe what you saw in the report.
- [ ] **Step 5: Commit** — `The roadmap and backlog pages: self-contained HTML drawn from one JSON block each`.

### Task 3: The backlog's first content

**Model:** sonnet.

**Files:**
- Modify: `docs/backlog.html` (data block only), the seven `docs/superpowers/plans/*-backlog.md` (one pointer line each)

- [ ] **Step 1: Gather.** Read the seven backlog files, newest first, and the follow-ups the plan reviews left worth doing
  (`docs/phase2-log.md`, Plan 6's "For Suhayb's judgement" and "Minors the reviews parked"). One item per open thing; merge
  repeats (keep the earliest `source`, mention the others in `note`); leave out what a later file marks done or overtaken;
  `source` names the file and section; `note` is one or two sentences and the evidence's path.
- [ ] **Step 2: Classify** each by the design's definitions: `phase` 2 for work that serves the Phase 2 gate, else 3 or 4 by
  CLAUDE.md's phase plan; `priority` P1 only for a regression of something that worked (Plan 6's sky behind glowing glass is
  one); `size`; `status` open; `slot` empty (Task 4 slots them).
- [ ] **Step 3: Freeze** the seven files: as their first line, `> **Frozen 27 Nov 2026.** Open items moved to
  \`docs/backlog.html\` (BL ids in its \`source\` field); this file is history and is not edited.`
- [ ] **Step 4: Run** `$CHECK` (the sample roadmap may report slots; only backlog problems must be zero) and write the item
  count by priority, phase and source file into the report.
- [ ] **Step 5: Commit** — `Backlog: the open items of the seven plan backlogs in one page; the old files frozen`.

### Task 4: The roadmap's first content

**Model:** sonnet.

**Files:**
- Modify: `docs/roadmap.html` (data block only), `docs/backlog.html` (slots and statuses only)

- [ ] **Step 1: Phases.** Phases 0 to 4 from `docs/rnd.md`, CLAUDE.md's phase plan and the use cases by phase in
  `docs/requirements/requirements.md` (the workbook's read view; a phase's open use cases go in its plans' goals), each with its milestone (Phase 2: the
  gate as Phase 2 design §8 defines it). Phase 2's budget: `P2-7 Lenses` (fisheye, panorama, depth of field, with the
  sky-colour guard for non-pinhole cameras), `P2-8 Gate dry run`, `P2-9 Gate fixes`, `budget.setBy` "Suhayb",
  `budget.date` "2026-11-27"; the gate itself is the phase's milestone, not a plan. Phases 3 and 4 get `proposed` plans from
  their phase-plan lines and no budget.
- [ ] **Step 2: Done.** Every past plan with its dates and merge commit (from `git log`, the plan files and
  `docs/phase1-log.md`, `docs/phase2-log.md`), and `origin`: a plan is a finding plan when its design says it started from a
  previous plan's findings (Phase 2 Plans 3 to 6 were, per the council review; judge the look fixes and the rest the same way
  and say why in the report).
- [ ] **Step 3: Back-test.** For each finding that started Phase 2 Plans 3 to 6, whether it fails a criterion of Phase 2
  design §8 (name it, or null) and a one-line note (the council's record of how the tunnel happened).
- [ ] **Step 4: Slots and weeks.** Slot open Phase 2 items: P1 into `P2-7` (the `next` plan); P2 into `P2-8`/`P2-9` where the
  dry run or the fixes take them, else phase 3; list each slotted id in its plan's `items`. Target weeks from the actual pace
  (Phase 2 Plans 1 to 6 took 19 to 27 Nov). The first change-log line says the roadmap was built and from what.
- [ ] **Step 5: Run** `$CHECK`: `pages: ok`. Commit — `Roadmap: phases, Phase 2's plan budget (lenses, gate dry run, gate fixes), every past plan, the back-test`.

### Task 5: The workflow in CLAUDE.md

**Model:** sonnet.

**Files:**
- Modify: `CLAUDE.md` (a new "Workflow" section after "Phase plan"; the repository layout's `docs/` line; a Commands row)

- [ ] **Step 1: Write** the section with the design's five rules (§4 "The rules"), the plan budget's meaning, the priority
  definitions and where the pages are; add `roadmap.html` and `backlog.html` to the layout's `docs/` line; add a Commands row
  "Roadmap and backlog" with `$CHECK` and `$TESTS` and the Win+R path. In "Phase plan", one line: the order of plans and each
  phase's budget live in `docs/roadmap.html`.
- [ ] **Step 2: Run** `$CHECK` and `$TESTS`; commit — `CLAUDE.md: the workflow (roadmap decides the next plan, plan budgets, the checkpoint after every plan)`.

### Task 6: Suhayb's look at the first roadmap (coordinator)

- [ ] **Step 1:** Ask, as multiple choice, with the Win+R paths of both pages: whether Phase 2's order and contents look right
  (the sky-behind-glass P1 inside the lenses plan included), whether the target weeks are fine, and anything he wants moved.
- [ ] **Step 2:** Apply his answers to the data blocks, `$CHECK`, a change-log line, commit; then the whole-branch review and
  the merge question (the merge message says this was a roadmap plan).
