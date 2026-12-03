# Phase 2 · Plan 8 (P2-8): the Gate Dry Run — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Status: approved by Suhayb on 3 Dec 2026** (execution: subagent-driven, on its own worktree branch, merged only on his OK). Written from the approved design (3 Dec 2026, commit `e924462`). Every file, function, test helper, config key, Java name and run folder it names was checked against `main` at `e924462` on 3 Dec 2026, or is created by the task that names it in its **Files**. Execution method (Suhayb's standing preference): **subagent-driven development, on its own worktree branch `phase2-plan8-gate-dry-run`, merged into `main` only after Suhayb's explicit OK.** A fresh session runs it: everything it needs is here or in the files named. P2-8 is a **roadmap plan** (the second of Phase 2's budget: lenses → gate dry run → one fix plan → the gate).

**Goal:** One command, `plugin/tools/gate_check.py`, runs every step of Phase 2's gate and writes one gate page; its first run is the dry run, judged as the gate will be, and its output is the list of fails that P2-9 fixes (BL-005, with BL-006, BL-007, BL-010, BL-089, BL-096).

**Architecture:**
- **The gate command** (`gate_check.py`): eleven steps (preflight → build → Windows tests → comparison packages → renders → calibration packages → calibration renders → marks → checks → look pages → gate page), each a subprocess of an existing tool called as its Commands row does; `gate.json` in its own folder `%LOCALAPPDATA%\Sunroom\compare\gate-[NAME-]<yyyyMMdd-HHmmss>\` records each step's exit, duration, attempts and output folders, so `--from` resumes and `--only page` rebuilds the page after the verdicts. Known flakes are rerun once (`config/gate-flakes.json`).
- **The roll-up** (`plugin/tools/gate_page.py`): reads the tools' JSON (never only their exit codes), the accepted-marks ledger (`config/gate-accepted.json`), the criteria map (`config/gate-criteria.json`) and `verdicts.json`, and writes `gate.html`, `questions.json` and `fails.md`. Pure functions, WSL-tested on fixtures.
- **rent-A9** (BL-006): a frozen copy in `compare\homes\` registered in `golden/local-scenes.json` by `plugin/tools/freeze_home.py`; `ComparisonWinTest`'s hash failure explains itself; a case without a SunFlow reference still renders and is judged (spec §6.5 item 5).
- **BL-089:** renderer **0.8.1** adds `render --dark-glow` (tools only): the lamps planned and drawn exactly as with the glow, the glow's emission gain 0. `compare.py` renders a day lamp case a third time into `gpu-darkglow\` and measures TH-55 and TH-56 against it.
- **Look pages:** EX4 crops (BL-007), the panorama's horizon and seam crops (BL-096, a crop box may wrap round a panorama's edge), whole frames for the eye rules with no crop, `notInPack` for a rule no case shows, the ceiling-light A/B frames.

**Tech Stack:** Python 3.13 (standard library, NumPy, Pillow), pytest (`plugin/tools`, `render-core`), pyluxcore 2.10.1; Java 11 toolchain, `--release 8`, JUnit 5 (`plugin/src/windowsTest`). Windows runs through `plugin/tools/windows_test.sh`, the installed renderer and the tools of `CLAUDE.md`'s Commands table.

**Spec:** `docs/superpowers/specs/2026-12-03-phase2-plan8-gate-dry-run-design.md` (approved 3 Dec 2026, commit `e924462`). Binding: its §1 intent, §3 goals, non-goals and anti-goals, §5 constraints, §6 design, §7 testing, §8 records, §9 calls. Binding where the spec is silent: the Phase 2 design §8 (`2026-11-18-phase2-visual-quality-design.md:289-312`, the gate's criteria), `docs/look-rules.md`, `CLAUDE.md` (hard rules, requirement IDs, Commands, **Workflow**, The gate), `2026-11-27-roadmap-backlog-design.md`.

## Before you start (coordinator, once)

**Worktree** (memory `sh3d-worktree-setup`). Check that the main checkout still has `vendor/`, `.venv/`, `golden/scenes/`, `golden/local-scenes.json` and `plugin/tools/gltf-validator/node_modules/` (`ls -d` each), then:

```bash
cd /home/suhayb/repos/sh3d
W=.claude/worktrees/phase2-plan8-gate-dry-run
git worktree add -b phase2-plan8-gate-dry-run $W main
ln -s /home/suhayb/repos/sh3d/vendor $W/vendor
ln -s /home/suhayb/repos/sh3d/.venv $W/.venv
ln -s /home/suhayb/repos/sh3d/golden/scenes $W/golden/scenes
ln -s /home/suhayb/repos/sh3d/golden/local-scenes.json $W/golden/local-scenes.json
ln -s /home/suhayb/repos/sh3d/plugin/tools/gltf-validator/node_modules $W/plugin/tools/gltf-validator/node_modules
cd $W
uv venv --python 3.13 render-core/.venv && uv pip install --python render-core/.venv/bin/python -e 'render-core[test]'
FLAKY='not (sky_layer_marks and gpu) and not sky_colour_image_matches_the_rendered_sky and not the_sphere_is_not_seen'
render-core/.venv/bin/pytest -q render-core/tests plugin/tools/test_compare.py plugin/tools/test_look_pages.py plugin/tools/test_lamp_views.py -k "$FLAKY" > <scratch>/baseline.txt 2>&1; tail -3 <scratch>/baseline.txt
```

Record the baseline count (passed, deselected) in `<scratch>/baseline.txt`'s last line; Task 16 compares with it. Then EnterWorktree by path. Never symlink `render-core/.venv`. `golden/local-scenes.json` is a symlink to main's (git-ignored) file: Task 11 rewrites main's file through it, which is intended (it is Suhayb's machine's registration, not branch state).

**Commands used below**
- `$SUITE`: `render-core/.venv/bin/pytest -q render-core/tests plugin/tools/test_compare.py plugin/tools/test_look_pages.py plugin/tools/test_lamp_views.py plugin/tools/test_gate_page.py plugin/tools/test_gate_check.py plugin/tools/test_freeze_home.py -k "$FLAKY"` (the three new test files exist from Tasks 1, 3 and 4; until then leave out the missing ones). pytest's rootdir is `render-core/`: leave flaky tests out with `-k`, never `--deselect` (memory `sh3d-pytest-node-ids`).
- `$EXPORTCONFIG` (after any edit of `config/tunables.json`): `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew test --tests '*ExportConfigTest*'`.
- `$GRADLE`: `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew build` (BUILD SUCCESSFUL).
- `$PAGES`: `python3 docs/tools/check_pages.py` (→ `pages: ok`) and `python3 -m unittest discover -s docs/tools -p 'test_*.py'`.
- `$R`: `A=$(cmd.exe /c 'echo %LOCALAPPDATA%' 2>/dev/null); R="$(wslpath -u "${A%$'\r'}")/Sunroom/renderer"`.

**Paths**
- `<scratch>`: the coordinator's session scratchpad; reports and long outputs go there.
- `PLAN7_RUN`: Plan 7's comparison run `%LOCALAPPDATA%\Sunroom\compare\20261129-231803` (renderer 0.8.0, 18 cases; WSL `/mnt/c/Users/Suhayb/AppData/Local/Sunroom/compare/20261129-231803`); `PLAN7_CALIB`: `...\compare\20261129-225224-calibration`. Read only. The dry run's default previous run (spec §9 item 7).
- `GATE`: the dry run's gate folder (Task 12), `...\compare\gate-dryrun-<yyyyMMdd-HHmmss>\`; `RUN` and `CALIB_RUN`: the comparison and calibration run folders it records in `gate.json`.

**Records at the start** (Workflow, item status): on the branch, with `write_page_data` (`docs/tools/check_pages.py`), BL-005, BL-006, BL-007, BL-010, BL-089 and BL-096 go from `planned` to `in plan`; `$PAGES`; commit — `Backlog: P2-8's items are in plan`.

**Teardown, after the merge only (Task 17):** `rm` the five symlinks by their literal absolute paths (never through a variable), then `git worktree remove .claude/worktrees/phase2-plan8-gate-dry-run`, then `git branch -d phase2-plan8-gate-dry-run`.

## How the coordinator runs this plan

- **Dispatch:** each task to a fresh subagent with the task's text, the Global Constraints, the Review Focus and the Choices table; then a fresh reviewer (a cheaper model may review, except for opus tasks). Use the task's **Model:** line (memory `coordinator-context-and-model-economy`). Subagents return their reports as text, at most 40 lines; the coordinator saves them in `<scratch>` (memory `subagent-report-files-blocked`). Keep everyone under about 70 % of context: long output to files, read tails.
- **Order:** 1 → 2 → 3 (the gate's code), 4 → **11** (rent-A9's references run overnight on Windows as soon as Task 4 is reviewed; Tasks 5–10 go on in WSL meanwhile), 5, 6 → 7, 8 → 9, 10; then 12 → 13 → 14 → 15 → 16 → 17. Tasks 6 and 7 touch `config/tunables.json` (6 only); Tasks 5 and 7 both edit `compare.py` (5 first); Tasks 8 and 9 both edit `look_crops.json` (8 first).
- **Windows is one job at a time** (SH3D's `javaw.exe` or the GPU): Task 11, Task 12, any re-render. While Task 11's SunFlow reference runs (up to 4 h) no other Windows step starts. If `install_windows.sh` refuses because a renderer runs, ask Suhayb once: "Please close Sweet Home 3D (every window) so I can install the renderer. Done?" Options: **Done** / **Not now**.
- **Suhayb types nothing in this plan except his answers** (no plugin change: the plugin stays 0.4.0 and his installed file stays). Pages open from **Win+R** with the complete path; as alternatives give PowerShell `Start-Process "<path>"` and CMD `start "" "<path>"` (memory `windows-commands-for-suhayb`).
- **Verdicts** are coordinator steps (Task 14), never subagent work: AskUserQuestion, up to four per call, multiple choice, every question self-contained with its page's complete Windows path and anchor, every verdict with whole frames beside its crops (memory `verdict-pages-need-whole-frames`). A free-text answer that is a question or a finding gets an answer, then the same verdict is asked again; never record an option he did not pick.
- **Commits:** one concern each, requirement IDs in the message, ending with the committing model's Co-Authored-By line (opus: `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`; a sonnet or haiku subagent names its own model). A non-obvious choice gets a `docs/decisions.md` row (date, decision, why, alternatives) in the commit that makes it.
- **Stops** go to Suhayb as one multiple-choice question after all independent work is done (memory `keep-working-while-away`): Task 11 Step 4 (only if SunFlow fails twice), Task 14, Task 17 Step 2.
- **The kill date:** the council's first kill criterion reads on this plan: more than 3 of the 44 eye rules failing **by 11 Dec 2026**. Task 14 must close by then; if the run slips, the coordinator says so to Suhayb on the day it becomes likely, with the remaining steps.

## Global Constraints

- **No look change** (spec §3 non-goals): no renderer change except `--dark-glow`, no exporter change (`plugin/src/main/java/sh3dgpu/exporter`), no change to `docs/look-rules.md`, no new eye rule, no new case beyond rent-A9's re-registration. A fail goes to the backlog for P2-9, never fixed here.
- Renderer **0.8.1** (`render-core/sunroom_render/__init__.py` `__version__` and `render-core/pyproject.toml` `version`; `test_protocol` checks they agree). Protocol v1 unchanged (no message, field or note text changes). Plugin stays **0.4.0**, `GpuPhotoController.MIN_RENDERER` stays **"0.8.0"**. The gate's preflight requires renderer **≥ 0.8.1** (`gate_check.MIN_RENDERER`), because step 4 renders `--dark-glow`.
- New tunable `lamps.glowEmission` **1** in `config/tunables.json` (numbers only; `$EXPORTCONFIG`). Every other tunable and every bar keeps its value; bars are read from `config/thresholds.json` and `checks` of `config/tunables.json`, never typed into code.
- The new committed config files are JSON read only by the gate tools, not packed into the plugin: `config/gate-accepted.json`, `config/gate-criteria.json`, `config/gate-flakes.json`.
- Python tools: standard library, NumPy and Pillow only; WSL Python is `render-core/.venv/bin/python`. Windows paths are converted with `compare.wsl_path` / `compare.windows_path` (import `compare`, as `look_pages.py:60` does), never re-copied a ninth time.
- **Nothing written into `%LOCALAPPDATA%\Sunroom\jobs`** (spec anti-goal): `win_e2e.py --jobs <GATE>\jobs`; the Windows tests keep to `sunroom.jobs`. Suhayb's home file is only ever copied (`freeze_home.py` opens it read-only and checks its hash before and after the copy). `PLAN7_RUN` and `PLAN7_CALIB` are read only.
- Pages and the gate page open offline: no `http:` or `https:` URL in any written HTML; links between the gate folder and the run folders are relative (`../<RUN>/look/...`).
- Requirement IDs in test names and commits: BL-005 (gate), AC-24-1 (the gate stands in for UC-24's CI), BL-006, BL-007, BL-010, BL-089 with TH-55 and TH-56, BL-096, AC-41-1 and AC-41-2 (look pages), UC-31 (comparison). Python tests `test_<ID>_<sentence>`, Java `<ID>_...` with `@Tag("<ID>")`.
- Never edit `vendor/`. Suhayb's homes, renders and run folders stay out of git.

## Review Focus

1. **A step that fails half-way and a `--from` resume** (the GPU job crashed in step 4 after compare.py made its run folder): the resumed gate starts the failed step afresh (a new run folder), the page links only the folders of the last attempt, and earlier steps' outputs are reused from `gate.json`, not re-run → Task 3 (`test_BL_005_a_resume_from_a_failed_step_reuses_the_earlier_outputs_and_reruns_that_step`).
2. **A mark on the ledger whose figure moved toward its bar, or past its bar into a pass:** toward the bar stays **accepted**, a pass is **pass** (never "accepted"), and only a move away from the bar beyond the tolerance is **fail** → Task 1 (`test_BL_005_a_ledger_mark_that_moved_toward_its_bar_stays_accepted_and_one_that_passes_is_pass`).
3. **A case missing from the previous run, or rent-A9 left out of it because its home changed:** its noise and night white point marks show "new case" (no previous figure), not fail, and its home's old images never appear in the GPU before column → Task 3 (the previous-run folder) and Task 2 (the page's previous-figure column).
4. **The installed renderer older than 0.8.1, or two `Sunroom-*.sh3p` files in the plugins folder:** preflight stops with one line naming the problem and the fix, before any 3-hour step → Task 3.
5. **A verdict answered "Can't tell" or with free text**, then the gate page rebuilt with `--only page`: the rule shows **verdict** (not pass) until a Pass or Fail is recorded, and the kill count counts only Fails → Task 2 (`test_BL_005_cant_tell_stays_a_verdict_and_only_fails_count_toward_the_kill_criterion`).

## Choices the spec left to the builder (§10), made here

| Choice | Made | Why |
| --- | --- | --- |
| Module split | `gate_check.py` (steps, subprocesses, `gate.json`, resume, flakes, preflight), `gate_page.py` (pure roll-up and writers), `freeze_home.py` (rent-A9's copy and registration) | The roll-up is tested on fixtures without a subprocess; each file has one job |
| Step ids | `preflight`, `build`, `windows-tests`, `packages`, `renders`, `calibration-packages`, `calibration-renders`, `marks`, `checks`, `look-pages`, `page` (spec §6.1 rows 0–10, in that order) | `--from` and `--only` take these |
| Which gate folder `--from` / `--only` use | The newest `gate-*` folder holding a `gate.json`, or `--gate FOLDER` | A resume never starts a new folder by accident |
| Windows tests | One `windows_test.sh --select CLASS` per class (`AlignmentWinTest`, `SunShadowWinTest`, `GpuPhotoWinTest`); after each, `plugin/build/test-results/windowsTest/` copied to `GATE\windows\<CLASS>\` | `windows_test.sh` empties its results folder each run; one class per criterion row |
| The ledger's rule | A mark is **accepted** while its distance outside its bar is at most the accepted figure's distance plus its kind's tolerance; inside the bar it is **pass**; not on the ledger, or farther, **fail** | Plan 5's rule ("toward the bar, or past it by no more than the mark's own move", `docs/phase2-log.md:3097-3099`) |
| Ledger entries | 23: the 13 of 25 Nov (`cw1:example7-dusk` and `cw1:example7-low-sun` at their 27 Nov figures 0.562 and 0.364), the other 7 of 27 Nov, and 3 of 30 Nov (`skyBehindGlow:example7-pendant-day` darkerShare 0.2514, `tm5:example7-low-sun` 1.9318, `tm5:example7-pendant-day` 129.87). Not on it: BL-094's four (`tm5:example7-dof`, `cw1:example7-panorama`, `whiteWall:example7-panorama`, `cw1:example7-pendant-day`) | Spec §6.4 |
| Tolerances per mark kind | `tm5` 0.07 (one code step, log :3101); `b` 0.005 (33.7→33.5 and 71.3→70.8 %, :3099); `cw1` 0.01 (`tiny-flat-35m2` 0.70→0.71, :3100); **calls** with no rerun evidence: `whiteWall` 1.0 code, `wallB` 0.25 b*, `ex1` 0.05 stop, `skyBehindGlow` 0.01 (share) | Spec §6.4: a value without evidence is listed as a call (on the gate page and in `decisions.md`) |
| BL-089's switch | `render --dark-glow`: tunable `lamps.glowEmission` 0 for that process (as `--no-glow` sets `lamps.glow` 0, `__main__.py:71-72`); `materials.camera_glow_props` multiplies `emission.gain` by it. Planning, stop-glass, `STOP_GLASS_ID`, `GLOW_GROUP`, `skymark2` and the bulbs are unchanged | Gain, not colour: LuxCore normalises a power-given emission by its colour, so a black colour could divide by zero; the gain multiplies after |
| Which cases get the dark-glow render | Lamp cases whose package has `environment.sun.enabled` true (`example7-lamps-day`, `example7-pendant-day`), into `<case>\gpu-darkglow\` | TH-55 and TH-56 need a sky behind the glass; night cases have none |
| TH-55 and TH-56 against which render | Both against `gpu-darkglow` when present; otherwise `gpu-noglow`, with `"baseline": "glow-off"` in the figures and a note | Only the glow differs, so a hue change at the shade's edge is no longer counted (BL-089) |
| Wrapping crop | A box with `x0 < 0` wraps: columns `x0 … -1` come from the image's right edge, then `0 … x1` | The seam crop shows both edges side by side (BL-096) |
| Crop-less rules | `look_crops.json` gains `wholeFrames` (`[{"rule", "cases", "look"}]`: the cases whose whole frames show what the rule judges, and one line on where to look) and `notInPack` (`[{"rule", "passed", "why"}]`, `passed` "2026-11-23") | Spec §6.6; the page tests then require every EYE rule in crops, `wholeFrames` or `notInPack` |
| The ceiling light A/B (AC-19-1) | A fourth entry `ceiling` in `look_crops.json`'s `verdicts`, with four whole-frame crops (`modern-flat`, `modern-flat-ceiling-off`, `modern-flat-night`, `modern-flat-night-ceiling-off`), shown on `7-lenses.html` (its title becomes "Verdicts: lenses, the pendant, the ceiling light") | Reuses the verdict page; spec §6.6 |
| "Golden image review" criteria | `config/gate-criteria.json` maps AC-12-3, AC-13-1, AC-13-3, AC-14-1, AC-15-2, AC-17-1 to the eye rules whose text judges each AC's *Then* (`docs/requirements/requirements.md`); a criterion with no rule gets a whole-frame question (`question` field) | Spec §6.6 |
| No SunFlow reference (spec §6.5 item 5) | `ComparisonWinTest` property `sunroom.compare.noSunflow=ID[,ID]` exports the case without a SunFlow render (case.json `sunflowNote`); `gate_check.py --no-sunflow ID` passes it; `compare.py` renders such a case and leaves its matched EV and patch ratios null with the note `no reference`; `look_pages` shows "not available: no SunFlow reference" | The gate goes on without the column; the missing reference is listed on the page, not counted as a fail |
| rent-A9's role (spec §6.5 item 4) | Read by `freeze_home.py role` from the package that Task 11's reference run exports, so just after the references, not before | The camera, time and ceiling setting are read the way the cases use them, without a second Java reader; if the time is no longer night the references are still the right ones (they render the home as it is), and the change is logged |
| Previous figures on the marks table | Step `marks` also runs `compare.py --summary <previous run folder>` (no `--previous`) into `GATE\summary-previous.json` | Read only, seconds; gives each mark's figure in the previous run |

---

### Task 1: The accepted-marks ledger and each mark's status (spec §6.4)

**Model:** sonnet; opus reviewer (the ledger's rule is what hides or shows a fail).

**Files:**
- Create: `config/gate-accepted.json`, `plugin/tools/gate_page.py` (this task: the ledger part only), `plugin/tools/test_gate_page.py`
- Modify: `docs/decisions.md` (one row: the ledger, its rule, the tolerances and which are calls)

**Interfaces:**
- Produces, in `gate_page.py`:
  - `LEDGER = Path(__file__).resolve().parents[2] / "config" / "gate-accepted.json"`
  - `load_ledger(path: Path = LEDGER) -> dict` — `{"tolerances": {kind: {"value": float, "absolute": bool, "source": str, "call": bool}}, "accepted": [{"mark": str, "field": str | None, "figure": float, "bar": ..., "date": "YYYY-MM-DD", "source": str}]}`; raises `ValueError` naming the entry when a mark's kind has no tolerance or an entry lacks a key.
  - `distance_outside(value: float, bar, absolute: bool = False) -> float` — 0 inside the bar; else how far outside, for the bar forms of `compare._mark` (number = at most, `[lo, hi]`, `{"min"}`/`{"max"}`); `absolute` compares `abs(value)`.
  - `mark_status(name: str, check: dict, ledger: dict) -> dict` — `check` is one `checks[name]` of `compare.py --summary` (`{"value", "bar", "pass"}`; a dict value is read at the ledger entry's `field`). Returns `{"status": "pass" | "fail" | "accepted" | "n/a", "accepted": {"date", "figure", "tolerance", "source"} | None, "figure": float | dict | None}`. `pass` True → `pass`; `pass` None → `n/a`; `pass` False → `accepted` when on the ledger and `distance_outside(figure) <= distance_outside(accepted figure) + tolerance`, else `fail`. The kind is `name.split(":")[0]`.

- [ ] **Step 1: Write `config/gate-accepted.json`** with the 23 entries and 7 tolerances of the Choices table; each `source` names the `docs/phase2-log.md` section (25 Nov: "Plan 4, For Suhayb's judgement" :2946–2952; 27 Nov: "Plan 6, For Suhayb's judgement" :3749–3756; 30 Nov: "Plan 7, Verdicts (Task 14, 30 Nov)" :4084–4086); `figure` and `bar` copied from the log's tables (:3113–3125, :3602–3622, :4084–4086); `skyBehindGlow` with `"field": "darkerShare"`; `ex1` with `"absolute": true`; each tolerance's `call` true for `whiteWall`, `wallB`, `ex1`, `skyBehindGlow`.

- [ ] **Step 2: Write the failing tests** in `test_gate_page.py`:
  - `test_BL_005_the_ledger_holds_the_23_accepted_marks_and_none_of_bl_094s` — `len(accepted) == 23`; none of the four BL-094 names in it; every kind has a tolerance; `load_ledger` raises on an entry whose kind has none (tmp file).
  - `test_BL_005_distance_outside_reads_every_bar_form` — `distance_outside(1.21, [2, 25]) == pytest.approx(0.79)`; `(0.3, 0.25) == approx(0.05)`; `(-9.6, {"min": -8}) == approx(1.6)`; `(-1.079, 0.75, absolute=True) == approx(0.329)`; inside → 0.
  - `test_BL_005_a_mark_inside_its_tolerance_is_accepted_and_beyond_it_fails` — `tm5:example7` value 1.15 (accepted 1.21, tol 0.07: distance 0.85 ≤ 0.79 + 0.07) → `accepted` with date `2026-11-25`; value 1.10 → `fail`.
  - `test_BL_005_a_ledger_mark_that_moved_toward_its_bar_stays_accepted_and_one_that_passes_is_pass` — `cw1:modern-flat` 1.20 (accepted 1.66) → `accepted`; `{"value": 0.2, "bar": 0.25, "pass": True}` → `pass`, `accepted` None.
  - `test_BL_005_a_failed_mark_not_on_the_ledger_fails` — `tm5:example7-dof` (BL-094) → `fail`; `pass` None → `n/a`.
  - `test_BL_089_the_sky_behind_glow_mark_is_read_at_its_field` — value `{"maskDifference": 0.01, "darkerShare": 0.2}`, bar dict → `accepted`; darkerShare 0.27 → `fail`.

- [ ] **Step 3: Run** `render-core/.venv/bin/pytest -q plugin/tools/test_gate_page.py` → FAIL (no module).
- [ ] **Step 4: Implement** the three functions and `load_ledger` in `gate_page.py`.
- [ ] **Step 5: Run** the file → PASS; then `$SUITE`.
- [ ] **Step 6: Commit** — `Gate: the accepted-marks ledger and each mark's status (BL-005)`.

### Task 2: The gate page, the questions and the fail list (spec §6.3, §6.6, §6.9)

**Model:** sonnet; opus reviewer.

**Files:**
- Create: `config/gate-criteria.json`
- Modify: `plugin/tools/gate_page.py`, `plugin/tools/test_gate_page.py`

**Interfaces:**
- Consumes: Task 1's `load_ledger`, `mark_status`; `look_pages.parse_rules(path)` for the EYE rules (the `### ID title` headings with `- **Check:**` containing `EYE`; 44 today).
- Produces, in `gate_page.py`:
  - `CRITERIA = <repo>/config/gate-criteria.json`: `{"criteria": [{"id": "AC-05-2", "how": str, "steps": ["windows-tests:AlignmentWinTest"], "rules": [], "question": str | null, "extra": bool}]}` — one row per §8 line (`2026-11-18-phase2-visual-quality-design.md:293-304`, each AC its own row) plus AC-04-1, AC-06-1, AC-07-1 (`checks:win_e2e`), TH-33 and TH-34 (`checks:m3-golden`, figures `load_s` and `second.firstFrame_s`); `steps` entries are `<step>` or `<step>:<part>` as `gate.json` records them (Task 3); `rules` the eye rules for the six "golden image review" ACs; `question` set for AC-16-2, AC-19-1 and any mapped AC with no rule; AC-24-1's row says the gate itself stands in (passes when every step ran).
  - `roll_up(gate: dict, summary: dict, previous_summary: dict | None, ledger: dict, criteria: dict, rules: list, look: dict, verdicts: dict) -> dict` — returns `{"criteria": [row], "marks": [row], "eye": [row], "counts": {status: n}, "eyeFails": int, "killCriterion": {"fails": int, "max": 3, "by": "2026-12-11", "over": bool}, "missingReferences": [str], "changed": [row] }`. A criterion row's status: `pass` when every named step part passed (or `flake`) and its rules and question passed; `fail` when any failed; `verdict` while a rule or question is unanswered. An eye row: `notInPack` (from `look["notInPack"]`, with its 23 Nov pass) or the verdict's `pass`/`fail` with his words, else `verdict` ("Can't tell" stays `verdict`). A mark row: `mark_status` plus the previous figure (`previous_summary["checks"][name]["value"]`, or "new case" when absent).
  - `questions(rollup: dict, look: dict, run_rel: str) -> list[dict]` — `{"id", "kind": "eye" | "criterion" | "mark", "text", "page": "<run_rel>/look/<page>.html#<anchor>", "options": [...]}`: one per eye row in `verdict`, one per criterion `question`, one per mark row `fail` (options `Accept` / `Fail for P2-9`). Eye options `Pass` / `Fail: say where` / `Can't tell`.
  - `write_gate(folder: Path, rollup: dict, run_rel: str) -> None` — writes `gate.html` (the verdict figure on top: rows by status, `eyeFails` against 3; then the Criteria, Marks and Eye rules tables, each row's evidence a relative link; then "changed since the previous gate run", empty for the dry run; the tolerance calls listed), `questions.json` and `fails.md` (each fail: kind, id, figure or his words, evidence path; a mark whose fix is a bar question marked `bar question`).
  - `verdicts.json` shape (written by the coordinator, Task 14): `{"<id>": {"answer": "pass" | "fail" | "cant-tell" | "accept" | "fail-p2-9", "words": str, "date": "YYYY-MM-DD"}}`.

- [ ] **Step 1: Write `config/gate-criteria.json`.** For the six "golden image review" ACs read each *Then* in `docs/requirements/requirements.md` and name the eye rules of `docs/look-rules.md` that judge it (e.g. AC-12-3 → CW5, CW6, per spec §6.6); a mapping is reviewed by the task's reviewer against both texts.
- [ ] **Step 2: Write the failing tests** (fixtures: a `gate` dict with every step `pass` except where a test says, a two-mark `summary`, a three-rule `rules` list):
  - `test_BL_005_every_section_8_criterion_has_one_row` — the criteria ids in `gate-criteria.json` ⊇ {AC-05-2, AC-05-1, AC-16-1, AC-16-2, AC-11-2, AC-11-3, AC-19-1, AC-12-1, AC-12-2, AC-13-2, AC-18-1, AC-12-3, AC-13-1, AC-13-3, AC-14-1, AC-15-2, AC-17-1, AC-15-1, AC-15-3, AC-20-1, AC-40-1, AC-40-2, AC-31-1, AC-31-2, AC-24-1, AC-04-1, AC-06-1, AC-07-1, TH-33, TH-34}; every `steps` entry names a step id of Task 3; every `rules` id is an EYE rule.
  - `test_BL_005_every_row_has_a_status` — every row of `roll_up` has a status in {pass, fail, accepted, verdict, flake, notInPack, n/a}.
  - `test_BL_005_cant_tell_stays_a_verdict_and_only_fails_count_toward_the_kill_criterion` — verdicts: R1 pass, R2 cant-tell, R3 fail → rows pass, verdict, fail; `eyeFails == 1`; four fails → `killCriterion.over` True.
  - `test_BL_005_a_criterion_fails_when_a_step_part_failed_and_is_a_flake_when_its_rerun_passed`.
  - `test_BL_005_a_mark_missing_from_the_previous_summary_shows_new_case`.
  - `test_AC_24_1_the_gate_page_opens_offline` — after `write_gate` into `tmp_path`, no `http:`/`https:` in `gate.html`, and every `href` is relative.
  - `test_BL_005_questions_are_one_per_unanswered_rule_criterion_and_failed_mark` — counts and options as in Interfaces; an answered rule is not asked again.
  - `test_BL_005_fails_md_lists_each_fail_with_its_evidence`.
- [ ] **Step 3: Run** → FAIL. **Step 4: Implement.** **Step 5: Run** → PASS; `$SUITE`.
- [ ] **Step 6: Commit** — `Gate: the roll-up, the gate page, the questions and fails.md (BL-005, AC-24-1)`.

### Task 3: The gate command (spec §6.1, §6.8)

**Model:** opus (the step order and the resume rule decide whether the gate repeats the dry run exactly).

**Files:**
- Create: `plugin/tools/gate_check.py`, `plugin/tools/test_gate_check.py`, `config/gate-flakes.json`
- Modify: `docs/decisions.md` (one row: the gate command, its steps and the flake rule)

**Interfaces:**
- Consumes: Task 2's `roll_up`, `questions`, `write_gate`; `compare.wsl_path`, `compare.windows_path`, `compare.powershell` for `%LOCALAPPDATA%` and `%APPDATA%` (compare.py:1278-1291; reuse, never copy).
- Produces, in `gate_check.py`:
  - `STEPS = ("preflight", "build", "windows-tests", "packages", "renders", "calibration-packages", "calibration-renders", "marks", "checks", "look-pages", "page")`; `MIN_RENDERER = "0.8.1"`; `PLUGIN_VERSION = "0.4.0"`; `DEFAULT_PREVIOUS = "20261129-231803"`.
  - `@dataclass Done: exit: int; stdout: str; seconds: float` and `Execute = Callable[[list[str], Path, int], Done]` (argv, log file, timeout s); the real one runs `subprocess` with stdout captured and stderr to the log.
  - `@dataclass Context: gate: Path (WSL); repo: Path; execute: Execute; previous: Path | None; no_sunflow: tuple[str, ...]; record: dict` (`record` is `gate.json`'s content).
  - `run_gate(ctx: Context, start: str | None = None, only: tuple[str, ...] = ()) -> int` — runs the steps in `STEPS` order from `start` (or the step after the last `pass`/`flake`/`fail-recorded` one), or only `only`; writes `gate.json` after every step; returns 0 when every step that ran ended `pass`, `flake` or `fail-recorded`, else 1.
  - `gate.json`: `{"run": name, "started": iso, "commit": sha, "previous": path, "steps": {id: {"status": "pass" | "fail" | "flake" | "fail-recorded" | "error", "parts": {part: {"exit", "seconds", "attempts": [exit, ...], "log", "status"}}, "outputs": {...}}}}`. `fail-recorded`: the tool ran and its JSON says something failed (a test failed, a check failed, marks failed) — the gate goes on and the page shows it; `error`: the tool did not produce its output (crash, timeout, no JSON) — the gate stops there.
  - Each step, as its Commands row does (exact argv in the code; Windows paths with `windows_path`):
    - `preflight`: the installed renderer's version from its hello (`cmd.exe /c call <renderer>\sunroom-render.cmd` with stdin `{"type":"bye"}`; first stdout line's `renderer`) ≥ `MIN_RENDERER`; exactly one `Sunroom-*.sh3p` in `%APPDATA%\eTeks\Sweet Home 3D\plugins\` and its `ApplicationPlugin.properties` `version` = `PLUGIN_VERSION`; every `required` home of `golden/scenes.json` present with its SHA-256; every `golden/local-scenes.json` entry's file present with its SHA-256 (rent-A9's frozen copy); `nvidia-smi.exe --query-gpu=name,driver_version,memory.total --format=csv,noheader`; `git rev-parse --short HEAD`; the previous run (`--previous`, else the newest earlier `gate-*` whose `renders` passed → its `outputs.run`, else `DEFAULT_PREVIOUS`) and `GATE/previous/`, a folder of symlinks to the previous run's case folders, leaving out each case whose `case.json` `homeSha256` differs from the case's current SHA-256 in `scenes.json`/`local-scenes.json` (logged by name). Any failure: `error` with one line naming it and its fix.
    - `build`: parts `gradle` (`./gradlew build`, `JAVA_HOME` as `$GRADLE`) and `pytest` (the `$SUITE` files **without** `-k`, with `--junitxml=<GATE>/pytest.xml`).
    - `windows-tests`: parts `AlignmentWinTest`, `SunShadowWinTest`, `GpuPhotoWinTest`, each `windows_test.sh --select CLASS --timeout 3600`, then `plugin/build/test-results/windowsTest/` copied to `GATE/windows/<CLASS>/`.
    - `packages`: `windows_test.sh --select ComparisonWinTest --timeout 3600` (plus `-Dsunroom.compare.noSunflow=<ids>` when `no_sunflow`); results copied to `GATE/windows/ComparisonWinTest/`.
    - `renders`: `compare.py` right after `packages` (nothing runs `windows_test.sh` between them); `outputs.run` = its stdout JSON's `runFolderWsl`.
    - `calibration-packages`, `calibration-renders`: the same with `-Dsunroom.calibration=true` and `compare.py --calibration`; `outputs.calibration`.
    - `marks`: `compare.py --summary <run> --previous <GATE/previous>` → `GATE/summary.json`, and `compare.py --summary <previous run>` → `GATE/summary-previous.json` (exit 1 with JSON is `fail-recorded`).
    - `checks`: parts `lens` (`"$R/python/python.exe" lens_check.py --device gpu`), `denoise` (`denoise_check.py --run <run>`), `m3-golden` (`m3_check.py --golden`), `win_e2e` (`win_e2e.py --jobs <GATE>\jobs`), each stdout JSON saved as `GATE/<part>.json`.
    - `look-pages`: `look_pages.py <run> --previous <GATE/previous> --previous-renderer <previous renderer, 0.8.0 for Plan 7's run> --also <calibration>`.
    - `page`: `gate_page.roll_up(...)` from the files above and `GATE/verdicts.json` (empty when absent), then `write_gate`.
  - Flakes, `config/gate-flakes.json`: `{"flakes": [{"step": "build", "part": "pytest", "test": "<name fragment>", "source": str}, {"step": "checks", "part": "win_e2e", "check": "frameGaps", "source": str}]}` — the three pytest names of `$FLAKY` (memory `sh3d-pytest-node-ids`, `docs/phase2-log.md:2421-2424`) and win_e2e's `frameGaps` (TH-04, log :4030). A part whose failures are all listed is rerun **once** (pytest: only those tests, `-k` on their names; a tool: the whole tool); a pass on the rerun is `flake` with both results; anything else is the failure.
  - CLI: `gate_check.py [--run NAME] [--from STEP] [--only STEP,...] [--previous RUN] [--gate FOLDER] [--no-sunflow ID,...]`. Without `--from`/`--only` a new folder `%LOCALAPPDATA%\Sunroom\compare\gate-[NAME-]<yyyyMMdd-HHmmss>\`; with them the newest `gate-*` holding a `gate.json`, or `--gate`. A resumed step starts afresh: its earlier outputs are replaced, never mixed.

- [ ] **Step 1: Write `config/gate-flakes.json`** (sources: the log lines and the memory named above).
- [ ] **Step 2: Write the failing tests** with a fake `Execute` that records argv and returns scripted `Done`s, and a tmp `GATE`:
  - `test_BL_005_the_steps_run_in_the_spec_order_and_renders_follow_their_windows_test` — the recorded argv sequence: `ComparisonWinTest` immediately before `compare.py` (no `--summary`), and the calibration pair likewise; nothing between.
  - `test_BL_005_a_resume_from_a_failed_step_reuses_the_earlier_outputs_and_reruns_that_step` — `renders` errors once; `run_gate(start=None)` again runs from `renders`, with `packages` not re-run and `outputs.run` the new folder.
  - `test_BL_005_only_page_rebuilds_the_page_without_running_a_tool`.
  - `test_BL_005_a_summary_that_exits_1_with_json_is_recorded_and_the_gate_goes_on` and `..._a_tool_with_no_json_stops_the_gate`.
  - `test_BL_005_a_listed_flake_is_rerun_once_and_shows_as_flake` (pytest part failing only `the_sphere_is_not_seen` → rerun `-k the_sphere_is_not_seen` → pass → `flake`, attempts `[1, 0]`); `..._an_unlisted_failure_is_not_rerun`; `..._a_flake_failing_twice_is_a_failure`.
  - `test_BL_005_preflight_refuses_an_old_renderer_and_two_plugin_files` (fakes: hello `0.8.0`; two `.sh3p` in a tmp plugins folder) — `error`, the line names the fix.
  - `test_BL_006_the_previous_run_folder_leaves_out_a_case_whose_home_changed` — tmp previous run with `rent-A9/case.json` `homeSha256` "aa…" and the current entry "bb…" → `GATE/previous/` has every other case as a symlink and no `rent-A9`.
  - `test_BL_005_win_e2e_writes_to_the_gate_folder` — its argv holds `--jobs` with the gate's `jobs` path, never the default.
  - `test_BL_006_no_sunflow_is_passed_to_comparison_win_test`.
- [ ] **Step 3: Run** `render-core/.venv/bin/pytest -q plugin/tools/test_gate_check.py` → FAIL. **Step 4: Implement.** **Step 5: Run** → PASS; `$SUITE`.
- [ ] **Step 6: Commit** — `Gate: gate_check.py runs the gate in one command, resumable, flakes rerun once (BL-005, AC-24-1)`.

### Task 4: rent-A9 at its current version (BL-006, spec §6.5)

**Model:** sonnet.

**Files:**
- Create: `plugin/tools/freeze_home.py`, `plugin/tools/test_freeze_home.py`
- Modify: `plugin/src/windowsTest/java/sh3dgpu/compare/ComparisonWinTest.java:271-275` (the hash message) and its reference step (the `sunroom.compare.noSunflow` property); `plugin/src/windowsTest/java/sh3dgpu/compare/ComparisonCases.java` if the property is read there

**Interfaces:**
- Produces:
  - `freeze_home.py freeze SOURCE --id ID [--local golden/local-scenes.json]` — copies SOURCE to `%LOCALAPPDATA%\Sunroom\compare\homes\<ID>-<yyyyMMdd>.sh3d` (refuses to overwrite a different file of that name), checks SOURCE's SHA-256 before and after the copy and the copy's against it, and rewrites the entry of `ID` in the local file: `file` (the copy's absolute Windows path, as the entry holds today), `sha256`, `bytes`; other keys and entries unchanged. Prints one JSON line `{"id", "file", "sha256", "bytes", "was": {"sha256", "bytes"}}`.
  - `freeze_home.py role PACKAGE --id ID [--local ...]` — reads a `.sh3d_render.json` (the case's exported package) and writes the entry's `role`: a one-line text naming the lens, the horizontal field of view in degrees, `day` or `night` (`environment.sun.enabled`), the sun's elevation when on, and the ceiling-light setting; prints `{"id", "role", "was"}`; when `was` said night and the package is day, also `"changed": "night → day"`.
  - Functions: `freeze(source: Path, home_id: str, homes: Path, local: Path, today: date) -> dict`; `role_text(package: dict) -> str`; `set_role(local: Path, home_id: str, role: str) -> dict`.
  - Java: when the file's hash differs, the assertion message is `"<id>: <file> has changed: the case names sha256 <expected>, the file has <actual>. Freeze the current file and register it: render-core/.venv/bin/python plugin/tools/freeze_home.py freeze \"<file>\" --id <id>; then render its references alone: plugin/tools/windows_test.sh --select ComparisonWinTest --timeout 14400 -Dsunroom.compare.cases=<id>"`. `sunroom.compare.noSunflow` (comma ids): such a case skips the SunFlow render and writes `"sunflowNote": "no SunFlow reference (sunroom.compare.noSunflow)"` into `case.json`; YafaRay and the export as before.
- [ ] **Step 1: Failing tests** (tmp dirs, a small byte file as the home, a tmp local-scenes with two entries):
  - `test_BL_006_freeze_copies_the_home_and_registers_its_new_hash` — the copy's bytes equal the source's; the entry's `sha256`/`bytes`/`file` updated; the other entry and the `role` key untouched; `was` holds the old values.
  - `test_BL_006_freeze_never_writes_the_source` — the source's mtime and hash unchanged; a source that changes during the copy (patched `shutil.copyfile` appending a byte to it) → error, no registration.
  - `test_BL_006_freeze_refuses_to_overwrite_a_different_frozen_copy`.
  - `test_BL_006_role_reads_lens_fov_day_and_ceiling_from_the_package` — a fixture package dict (lens `pinhole`, `yfov`/`aspect` giving 63°, sun off, ceiling on) → `"Default lens, 63° wide, night, ceiling light on"`; a day package with sun at 30° → contains `day, sun 30°`; `changed` when night → day.
- [ ] **Step 2: Run** `render-core/.venv/bin/pytest -q plugin/tools/test_freeze_home.py` → FAIL. **Step 3: Implement** `freeze_home.py`. **Step 4: Run** → PASS.
- [ ] **Step 5: Java.** The message and the property; `$GRADLE` (the windowsTest sources compile in `build`).
- [ ] **Step 6: Commit** — `rent-A9: freeze_home.py, a hash failure that says what to do, a case without SunFlow (BL-006)`.

### Task 5: A case without a SunFlow reference is still rendered and judged (spec §6.5 item 5)

**Model:** sonnet.

**Files:**
- Modify: `plugin/tools/compare.py` (`compare_case` :239-244 returns early today; the summary's case filter :1005-1006), `plugin/tools/look_pages.py` (the case search :531-532, `_Case.unavailable` :376-384), `plugin/tools/test_compare.py`, `plugin/tools/test_look_pages.py`

**Interfaces:**
- `compare_case`: when `case.json` has `sunflowNote` (or `sunflow.png` is missing), the GPU render runs as usual (with its glow-off and dark-glow renders); `matchedEV` and `patchRatios` are `None`; notes gain `no reference: <sunflowNote or "no sunflow.png">`; `case_failed` is false for such a case (it fails only when its GPU render failed). `report.json` gains `"missingReferences": [case ids]`.
- `look_summary`: a case folder with `gpu/final.npz` counts whether or not `sunflow.png` exists; `meanDisplayLuminance[case]` `sunflow` and `ratio` null; every mark computed from the GPU image alone stays.
- `look_pages`: a case folder needs only `gpu/final.npz`; the SunFlow column of such a case shows `not available: no SunFlow reference`.
- [ ] **Step 1: Failing tests:** `test_BL_006_a_case_with_no_sunflow_reference_is_rendered_and_not_failed` (`fake_renderer`, a case folder without `sunflow.png` and `case.json` `sunflowNote`: render called, `matchedEV` None, the note, exit 0); `test_BL_006_the_summary_keeps_a_case_with_no_sunflow_reference` (`write_case` without sunflow: its `tm5`/`cw1` marks present, `meanDisplayLuminance[case]["ratio"]` None); `test_AC_41_2_a_case_with_no_sunflow_reference_shows_that_in_its_column` (look pages fixture with `sunflow.png` removed for `c2`: no skip, the column text).
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** **Step 4: Run** → PASS; `$SUITE` (the existing "missing SunFlow → note, exit 1" test changes meaning: update it to the new rule, saying so in the commit).
- [ ] **Step 5: Commit** — `Compare: a case without a SunFlow reference is rendered and judged (BL-006, UC-31)`.

### Task 6: Renderer 0.8.1 — `render --dark-glow` (BL-089, first half)

**Model:** opus (LuxCore's emission rules; the fallback decision).

**Files:**
- Modify: `render-core/sunroom_render/__main__.py:62-72`, `render-core/sunroom_render/materials.py:238-259` (`camera_glow_props`) and its callers in `scene_loader.py` (`_add_lamps` :356, the bulbs :365-376), `config/tunables.json` (`lamps.glowEmission` 1), `render-core/sunroom_render/__init__.py`, `render-core/pyproject.toml` (0.8.1), `render-core/tests/test_lamp_glow.py`, `render-core/tests/test_engine.py`, `docs/decisions.md`

**Interfaces:**
- `camera_glow_props(name, colour, power_W, efficacy, both_sides, emission_scale: float = 1.0)` — `emission.gain` = `[GLOW_MAP_GAIN * emission_scale] * 3`; everything else unchanged. `_add_lamps` and the bulbs pass `tunables["lamps"]["glowEmission"]`.
- `render --dark-glow` (help: "renders the lamps' glass and bulbs as with the glow, the glow's emission at 0, for this run only (BL-089)"): sets `lamps.glowEmission` 0 for this process as `--no-glow` sets `lamps.glow` (the scene cache does not key on tunables, so it stays one process). `--dark-glow` with `--no-glow` is an argparse error.
- [ ] **Step 1: Failing tests:**
  - `test_BL_089_dark_glow_changes_only_the_glow_gain` (`test_lamp_glow.py`, with a `with_dark_glow()` beside `with_glow`): the properties of `lamp_package(tmp_path, "glass")` (day, sky picture: give the fixture `sun=True` and a `sky_texture`) under `GLOW_ON` and dark glow are equal except each glowing material's `.emission.gain` = `[0.0, 0.0, 0.0]`; `STOP_GLASS_ID` objects, `GLOW_GROUP` ids and `skymark2` present in both.
  - `test_BL_089_dark_glow_renders_no_emission_and_keeps_the_sky_layers` (`test_engine.py`, `run_cli(path, "--measure", "--dark-glow")` on the same day package): `measure.npz` `emission` is 0 over the glass's pixels where the glow-on render's is above 0; `final.npz` has `sky_mask`; the run ends `done`.
  - `test_BL_089_dark_glow_and_no_glow_together_are_refused`.
  - `test_protocol`'s version check passes at 0.8.1.
- [ ] **Step 2: Run** the three → FAIL. **Step 3: Implement**; version 0.8.1; `$EXPORTCONFIG`.
- [ ] **Step 4: Run** → PASS; `$SUITE`.
- [ ] **Step 5: The fallback (spec §6.7).** If LuxCore refuses a zero gain (an error, a dropped light group, or `emission` above 0 at the glass), stop and report: the coordinator then takes the spec's fallback (TH-56 becomes the mean difference against `gpu-noglow`; Task 7's Interfaces edited and committed `Plan 8: Task 7 takes the mean-difference bar (BL-089 fallback)` before Task 7 is dispatched).
- [ ] **Step 6: Commit** — `Renderer 0.8.1: render --dark-glow draws the lamps with their glow at 0 (BL-089, TH-56)`, with a `decisions.md` row (gain not colour, why).

### Task 7: TH-55 and TH-56 measured against the dark-glow render (BL-089, second half)

**Model:** sonnet.

**Files:**
- Modify: `plugin/tools/compare.py` (`renderer_command` :729-735, `render_on_windows` :1305, `compare_case`'s glow-off call :297-311, `sky_behind_glow` :866-898 and its mark :1219-1244), `plugin/tools/test_compare.py`

**Interfaces:**
- `DARK_GLOW = "gpu-darkglow"`. `renderer_command(renderer, scene, preset, glow: str = "on")` with `glow` in `"on"`, `"off"` (`--no-glow`), `"dark"` (`--dark-glow`); `render_on_windows(..., glow: str = "on")` and the `fake_renderer` helper follow (the boolean callers updated).
- `renders_dark_glow(case_id: str, package: dict) -> bool` — `case_id in LAMP_CASES` and `package["environment"]["sun"]["enabled"]`. `compare_case` renders it after the glow-off render; `report["darkGlow"] = {"render_s"}` and notes prefixed `dark glow: `; a failed dark-glow render fails the case as a failed glow-off render does.
- `sky_behind_glow(gpu, baseline, tunables)` unchanged in its arithmetic; the mark reads `baseline = run/case/DARK_GLOW` when its `final.npz` exists, else `run/case/NO_GLOW` with a note `<case>: skyBehindGlow measured against the glow-off render (no dark-glow render)`; the figures gain `"baseline": "dark-glow" | "glow-off"`.
- [ ] **Step 1: Failing tests** (reuse `glow_render`, `glow_pair`, `fake_renderer`): `test_BL_089_a_day_lamp_case_is_rendered_a_third_time_with_the_glow_dark` (the calls: on, off, dark for a day lamp case; on, off for a night lamp case); `test_BL_089_TH_55_TH_56_read_the_dark_glow_render_when_there_is_one` (a pair where `gpu-noglow` differs in hue at the rim and `gpu-darkglow` equals the sky: darkerShare 0 and `baseline` "dark-glow"); `test_BL_089_without_a_dark_glow_render_the_mark_says_which_baseline_it_used`.
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** **Step 4: Run** → PASS; `$SUITE`.
- [ ] **Step 5: Commit** — `Compare: TH-55 and TH-56 against a render with the glow dark (BL-089, TH-55, TH-56)`.

### Task 8: The look pages judge every rule (spec §6.6, §6.7: BL-007, BL-096 code)

**Model:** sonnet.

**Files:**
- Modify: `plugin/tools/look_pages.py` (`crop` :136-139, `build_pages` :499-612, the rule pages :545-556, `_plan_7_page` :470-488), `plugin/tools/test_look_pages.py`

**Interfaces:**
- `crop(rgb8, box, scale=CROP_SCALE)`: `x0 < 0` wraps (Choices table); the box-inside test (`test_AC_41_2_every_crop_box_lies_inside_its_case_image`) accepts `-W < x0 < 0` for `example7-panorama` only.
- `look_crops.json` keys read: `wholeFrames` and `notInPack` (shapes in the Choices table). On a rule page, a rule with no crop shows, for each case of its `wholeFrames` entry, a whole-frame row (scale 1; columns new, before, SunFlow, YafaRay) under a line "Whole frames: <look>", anchored `#<RULE>`; a `notInPack` rule shows "Not in the pack: <why>. Passed on 23 Nov 2026; not asked." `no crop yet` is written only for a rule in none of the three.
- `7-lenses.html`'s title "Verdicts: lenses, the pendant, the ceiling light"; a verdict's crops keep their order.
- [ ] **Step 1: Failing tests:** `test_BL_096_a_crop_box_left_of_zero_wraps_round_the_panorama` (an 8 × 16 image with distinct columns; box `[-4, 0, 4, 8]` gives columns 12–15 then 0–3); `test_AC_41_2_a_rule_with_no_crop_shows_its_whole_frames` (RULEBOOK fixture's MT8 in `wholeFrames` with case `c1`: its block holds whole-frame figures, no "no crop yet"); `test_AC_41_2_a_rule_not_in_the_pack_says_so_with_its_23_nov_pass`; `test_AC_41_2_every_eye_rule_is_shown_or_marked_not_in_the_pack` (on the real `docs/look-rules.md` and `look_crops.json`: every EYE id is in a crop's `rules`, a `wholeFrames` entry or `notInPack`; xfail-free only after Task 9, so mark it `@pytest.mark.xfail(strict=True, reason="Task 9 fills the lists")` here and Task 9 removes the mark).
- [ ] **Step 2: Run** → FAIL (the xfail one xfails). **Step 3: Implement.** **Step 4: Run** → PASS; `$SUITE`.
- [ ] **Step 5: Commit** — `Look pages: wrapping crops, whole frames for crop-less rules, not-in-the-pack rules (BL-007, BL-096, AC-41-2)`.

### Task 9: The crops and the whole-frame lists, chosen on real frames (BL-007, BL-096, spec §6.6)

**Model:** sonnet, with the frames in front of it; the reviewer opens the same frames.

**Files:**
- Modify: `plugin/tools/look_crops.json`, `plugin/tools/test_look_pages.py` (remove Task 8's xfail mark)

**What it decides, on `PLAN7_RUN`'s images** (`<case>/gpu/final.png`, `sunflow.png`; whole frames 1024 × 768, the panorama 1024 × 512):
- **BL-007:** crops `e7-ex4` (`example7`, rule EX4, the window to the far wall across the whole width) and `mf-ex4` (`modern-flat`, the same), each `scale` 1 when it spans the width.
- **BL-096:** `p7-pano-horizon`'s box moved to a stretch where a window frame or a door crosses row 256; a new `p7-pano-seam` (`[-160, 196, 160, 316]` or where the seam crosses something with an edge), `verdict` "panorama".
- **`wholeFrames`** for CW3, TM1, MT2, MT4, MT8, MT11, LT2, LT3, LT4, LT5, IQ4, IQ5, IQ6, IQ7, IQ8: per rule the cases whose frames show what its text in `docs/look-rules.md` judges (e.g. a mirror for MT8, a lamp of known Kelvin for CW3, the sun patch for LT2) and a `look` line saying where; at most four cases per rule.
- **`notInPack`**: each of those rules that no case of the 18 shows, with `why`.
- **`ceiling`** verdict (`verdicts` gains `{"id": "ceiling", "title": "The ceiling light (AC-19-1)", "see": ..., "notSee": ...}`) and its four whole-frame crops.
- [ ] **Step 1:** Look at the frames; write the entries. Every crop's box checked on the whole frame it cuts (the reviewer reopens it).
- [ ] **Step 2: Run** `render-core/.venv/bin/pytest -q plugin/tools/test_look_pages.py` → PASS, the xfail removed. Never run `look_pages.py` on `PLAN7_RUN` itself (it writes `look\` into its run; `PLAN7_RUN` is read only); the pages are built on the dry run in Task 12 and checked in Task 13.
- [ ] **Step 3: Commit** — `Look crops: EX4, the panorama's horizon and seam, whole frames for every crop-less rule, the ceiling A/B (BL-007, BL-096, AC-19-1, AC-41-2)`.

### Task 10: CLAUDE.md's gate row (spec §8)

**Model:** haiku.

**Files:** Modify: `CLAUDE.md` (Commands: a **Gate check** row after "Compare"; the "Compare" row: rent-A9 frozen in `compare\homes\`, `freeze_home.py`, `sunroom.compare.noSunflow`, the `gpu-darkglow` render and TH-55/TH-56's baseline; "Render a scene (CLI)": `--dark-glow`; "Install renderer on Windows": renderer **0.8.1**, what it adds, plugin 0.4.0 still needs 0.8.0)

- [ ] **Step 1:** The Gate check row: the command line of Task 3's CLI, the steps in order, the gate folder and what it holds (`gate.json`, `gate.html`, `questions.json`, `verdicts.json`, `fails.md`, `summary*.json`, `windows\`, the tools' JSON), the ledger, criteria and flakes files, the resume rule, `--only page` after the verdicts, about how long each step takes (filled from Task 12's `gate.json` in Task 15), the Win+R path of `gate.html`.
- [ ] **Step 2: Commit** — `CLAUDE.md: the gate check, renderer 0.8.1, rent-A9 frozen (BL-005, BL-006, BL-089)`.

### Task 11: Freeze rent-A9 and render its references (Windows, overnight; BL-006)

**Model:** haiku for the runs; the coordinator for Step 4.

- [ ] **Step 1: Freeze.** The source is the `file` of `golden/local-scenes.json`'s `rent-A9` entry (today the OneDrive path; do not print it into any committed file). Run `render-core/.venv/bin/python plugin/tools/freeze_home.py freeze "<OneDrive path>" --id rent-A9 > <scratch>/freeze.json`: exit 0; the new hash and bytes (the 1 Dec file: 261,019,355 bytes).
- [ ] **Step 2: References alone.** `plugin/tools/windows_test.sh --select ComparisonWinTest --timeout 14400 -Dsunroom.compare.cases=rent-A9 > <scratch>/rent-a9-refs.log 2>&1`: exit 0, `%LOCALAPPDATA%\Sunroom\compare\sunflow\` and `...\yafaray\` gain `rent-A9-<new 12-hex>-...` files (a YafaRay failure is a `yafarayNote`, not a stop).
- [ ] **Step 3: Role.** `render-core/.venv/bin/python plugin/tools/freeze_home.py role plugin/build/windows-out/compare/rent-A9/<name>.sh3d_render.json --id rent-A9 > <scratch>/role.json`; a `changed` field goes into Task 15's log.
- [ ] **Step 4: If SunFlow did not finish** (exit 124/137, or no SunFlow file): run Step 2 once more; still not: ask Suhayb "rent-A9's SunFlow reference did not finish in two 4-hour runs. Go on without its SunFlow column (spec §6.5: YafaRay and your eye judge it; listed on the gate page, not a fail)?" Options: **Go on without it** / **Try once more overnight**. Going on: Task 12 passes `--no-sunflow rent-A9`.
- [ ] **Step 5: Report** in `<scratch>/task11.md`: hashes, bytes, durations, role, the reference files. Nothing in git changes (`local-scenes.json` is git-ignored).

### Task 12: Install renderer 0.8.1 and run the dry run (Windows)

**Model:** haiku; the coordinator restarts on an `error`.

- [ ] **Step 1: Install.** `render-core/tools/install_windows.sh > <scratch>/install.log 2>&1`: exit 0, the hello says 0.8.1 (a refusal: the coordinator asks Suhayb to close SH3D).
- [ ] **Step 2: Run.** `render-core/.venv/bin/python plugin/tools/gate_check.py --run dryrun [--no-sunflow rent-A9] > <scratch>/gate.log 2>&1` (in the background; hours). Exit 0, or 1 with every step `pass`, `flake` or `fail-recorded`. An `error`: read its log line, fix the cause if it is the environment (a closed SH3D, a full disk), else report; resume with `gate_check.py --from <step>`. A cause in the gate's own code: a fix commit with its failing test first, then resume.
- [ ] **Step 3: Report** in `<scratch>/task12.md`: `GATE`, `RUN`, `CALIB_RUN` (Windows and WSL paths); each step's status, seconds and attempts; flakes; the `failed` marks; `skyBehindGlow` with its baseline; the criteria rows that are not `pass`; `missingReferences`. Nothing in git changes.

### Task 13: Check every crop and frame shows what its rule asks

**Model:** sonnet; the coordinator reads its report.

- [ ] **Step 1:** Open `RUN\look\` pages 1–7 and every crop of `look_crops.json` on `RUN`'s images: each crop and whole-frame list shows what its rule's text judges (memory `verdict-pages-need-whole-frames`); the EX4, seam and horizon crops on the new images. A crop that does not: move its box or change the case list, commit (`Adjust crops for the gate's verdicts (AC-41-2)`), then `gate_check.py --only look-pages,page`.
- [ ] **Step 2:** `gate.html` opened (Win+R path ready); `questions.json` read: count per kind (expected: 44 eye minus `notInPack`, 2 criteria questions plus any unmapped, one per failed mark not on the ledger). Report the counts and any rule whose crop was moved.

### Task 14: The verdict round (coordinator)

**Model:** the coordinator asks; a sonnet subagent rebuilds the page between rounds.

- [ ] **Step 1: Viewing conditions:** "Before you judge: Windows Night light off, HDR off, the monitor in sRGB mode, the pages in Edge or Chrome. Ready?" Options: **Ready** / **Can't turn HDR off** / **Can't find an sRGB mode** / **Something else**.
- [ ] **Step 2: Eye rules**, page by page (1-colour … 6-quality, then 7-lenses), four per AskUserQuestion, from `questions.json`: each question names the rule and its one-line text, what to look at (the crops' titles or the whole frames' `look` line), one line each on pass and fail from `docs/look-rules.md`, and the complete Windows path with the rule's anchor (`C:\Users\Suhayb\AppData\Local\Sunroom\compare\<RUN>\look\<page>.html#<RULE>`). Options: **Pass** / **Fail: say where** / **Can't tell**. "Can't tell": a better crop or frame (Task 13's rule), `--only look-pages,page`, asked once more.
- [ ] **Step 3: Criteria by eye:** AC-16-2 ("Open `\\wsl.localhost\Arch\home\suhayb\repos\sh3d\.claude\worktrees\phase2-plan8-gate-dry-run\docs\tools\panorama.html` (Win+R), **Open…** the saved panorama `GATE\windows\GpuPhotoWinTest\...\example7-panorama.jpg` (the path from Task 12's report); the seam and horizon crops are on `…\look\7-lenses.html#panorama`. Pass: the tags found, the horizon level, no seam behind the camera"), AC-19-1 ("`…\look\7-lenses.html#ceiling`: Modern Flat with and without the ceiling light, day and night. Pass: the ceiling light adds even light from above as SunFlow's does, no visible sphere, nothing else changes"), and any unmapped criterion's question.
- [ ] **Step 4: Closing questions:** each failed mark not on the ledger (the four BL-094 marks among them): "<mark> is <figure> against its bar <bar> (<what it measures>). The frame: <path>. Accept it, or a fail for P2-9?" Options: **Accept** / **Fail for P2-9** / **It is a bar question (P2-9 decides the bar)**.
- [ ] **Step 5:** Each answer into `GATE\verdicts.json` as it comes (Task 2's shape, today's date; free-text words verbatim); a free-text question or finding gets an answer and the verdict is asked again. Then `gate_check.py --only page`: no row in `verdict`. Accepted marks are added to `config/gate-accepted.json` (today, `source` "docs/phase2-log.md, Plan 8, Verdicts", the tolerance of their kind) and committed — `Gate ledger: the marks Suhayb accepted on <date> (BL-005)`; `--only page` again.
- [ ] **Success:** every row has a final status; `fails.md` lists the fails; the kill count is read out to Suhayb with the 11 Dec date.

### Task 15: Records (spec §8, §6.7 BL-010)

**Model:** sonnet. Writing only; every figure from Tasks 11–14's files.

**Files:**
- `docs/requirements/review.md`: a new §14 "From Phase 2 Plan 8 (<date>)": the TH-56 row rewritten (the dark-glow baseline, or the fallback's mean difference, with the dry run's figure); and a section **To copy into the workbook** (BL-010): every proposed row of §§7–14 still Proposed, grouped as the workbook's sheets, in the workbook's column order (Use Cases `| UC ID | Phase | Persona | Title | User story | Trigger | Main flow | Priority | Status | AC count | Notes |`; Acceptance Criteria `| AC ID | UC ID | Use case | Given | When | Then | Threshold ID | Threshold | Verification | Evidence | Gate | Status | Notes |`; Thresholds `| ID | Parameter | Value | Unit | Basis | Source | Status | Notes |`), each with its current value and the dry run's figure behind it. The workbook is not touched.
- `docs/phase2-log.md` "Plan 8": the run (folders, renderer, plugin, commit), each step's figures and seconds, rent-A9 (hashes, role, references or their absence), the gate page's counts, the verdict table with his answers, the fail list, the kill-criterion count.
- `docs/decisions.md`: the verdict round's row; the tolerance calls if Suhayb changed one.
- `CLAUDE.md`: the Gate check row's step durations from `gate.json`.
- `docs/scene-contract.md` §8: TH-56's measure (dark-glow baseline).
- [ ] **Step 1: Write the records.** `$SUITE`, `$PAGES`.
- [ ] **Step 2: Commit** in two commits: review.md (`Requirements: TH-56 rewritten, the rows to copy into the workbook (BL-010, BL-089, TH-56)`); the log, decisions, CLAUDE.md and the contract (`Records: Plan 8, the gate dry run (BL-005, BL-006)`).

### Task 16: Final checks and the whole-branch review

**Model:** haiku for Step 1; opus for Step 2.

- [ ] **Step 1:** `$SUITE` (count against the baseline plus this plan's new tests); the three flaky tests alone once (`-k "sky_layer_marks or sky_colour_image_matches_the_rendered_sky or the_sphere_is_not_seen"`); `$GRADLE`; `$PAGES`; `gate_check.py --gate <GATE> --only page` (exit 0, the page unchanged but for its date).
- [ ] **Step 2: Whole-branch review** by a fresh opus subagent (superpowers:requesting-code-review) on `git diff main...phase2-plan8-gate-dry-run` against spec §3 (the anti-goals above all: a hidden fail, a dry run that differs from the gate, anything in `jobs\`), §5, §6, §7, the Global Constraints and the Review Focus. Each finding fixed in its own commit with its test, or recorded.

### Task 17: The checkpoint, the merge question, the merge (Workflow rule 3)

**Model:** the coordinator; a sonnet subagent edits the pages (Steps 1 and 4).

- [ ] **Step 1: Checkpoint** on the branch (`write_page_data`, then `$PAGES` until `pages: ok`): in `docs/roadmap.html` P2-8 moves from Phase 2's `plans` into `done` (`started` the day Task 1 began, `merged` today, `origin` `roadmap plan`, `commit` `git rev-parse --short HEAD`); **P2-9 becomes `next`**; target weeks re-estimated (rule 4); a change-log line with the kill-criterion count. In `docs/backlog.html`: BL-005, BL-006, BL-007, BL-010, BL-089, BL-096 `done` with slot P2-8 (BL-010 done when the copy section is written; the workbook itself is Suhayb's); **each line of `fails.md` becomes a new item, priority P2, slot P2-9, status `planned`**, its note naming the gate page row, and `bar question` items say so; open P1s of Phase 2 slotted into P2-9; BL-094 closed or slotted by his closing answers. Commit — `Roadmap checkpoint: P2-8 Gate dry run moves to Done as a roadmap plan; next P2-9 the fix plan`.
- [ ] **Step 2: The merge question** (AskUserQuestion): "Plan 8 is done: <counts of the gate page; eye fails N of 44 against the kill criterion's 3; the fails that go to P2-9>. Merge `phase2-plan8-gate-dry-run` into main?" Options: **Merge now** / **Not yet** (say what). If the kill criterion is over (more than 3 eye fails), add the line: "The council's first kill criterion is met: the budget's verdict is invalidated and the fix work is sized from the fail list; P2-9 may not fit one plan — that is your call at the gate's budget."
- [ ] **Step 3: Merge** (on his OK), in the main checkout: `git merge --no-ff phase2-plan8-gate-dry-run` with a message saying what moved, the fail count, that P2-9 is next, and that P2-8 was a **roadmap plan**. Reinstall the renderer from main (`render-core/tools/install_windows.sh`). The plugin did not change: nothing for Suhayb to install.
- [ ] **Step 4: After the merge**, one records commit on main: `Roadmap: P2-8 merged as <hash>`; `$PAGES`.
- [ ] **Step 5: Teardown** as "Before you start" says.
