# P2-9 small items (LT1, IQ4, IQ8, TH-50) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Check P2-9's last four items again on renderer 0.11.2, fix only what still fails, and close P2-9 at its checkpoint.

**Architecture:** Docs and tools only until a fail is confirmed: the LT1 rule gains the real sun's numbers, one verdict page (the existing `verdict_page.py` with a three-question bank) asks Suhayb again, and the bare lamp's ceiling ratio is measured over seeds with `compare.py --calibration`. A confirmed fail gets a task written after the answers.

**Tech Stack:** Python tools in `plugin/tools` and `render-core/.venv`; the installed Windows renderer 0.11.2.

**Spec:** `docs/superpowers/specs/2026-12-13-phase2-plan9-small-items-design.md`

## Global Constraints

- Never edit `vendor/`; never edit the requirements xlsx; merge only on Suhayb's OK.
- Runs go under `%LOCALAPPDATA%\Sunroom\compare\`, never `jobs\`; slim each run (glb, exr, preview, lux copies); check `df -h /mnt/c` first.
- Verdict pages: picture first, whole frames, plain words, never a rule id; `eye_questions.py` validates any bank.
- No new tunable from one verdict; every value cited (`config/settings-ledger.json`, `settings_ledger.py` silent).
- Today's comparison run is `%LOCALAPPDATA%\Sunroom\compare\20261213-114808-turbidity-ref` (renderer 0.11.2, plugin 0.4.3); its calibration packages are in `turbidity-export-20261213-013003\calib\`.
- TH-50's bar is `checks.lampLightChangeMax` (0.05) in `config/tunables.json`; never a magic number.
- Commit messages end with a blank line and `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. A bank holding only three questions: `verdict_page.py` and `eye_questions.py check` must accept it (no "every EYE rule served" requirement firing) — Task 2 runs both on it.
2. The page names no rule id and shows whole frames — Task 2 greps the page for `LT1`, `IQ4`, `IQ8`.
3. A seed run that ends without `calibration.json` (a failed render) must not be silently left out of the mean — Task 3 reports per-seed rows and the count.
4. The LT1 sentence's numbers follow from the cited diameter (9.3 mm per metre ≈ tan(0.53°) × 1000 mm) — Task 1 states the arithmetic.
5. The bank change to `dof-contact` keeps the main bank valid for the gate (`eye_questions.py check` on the main bank, exit 0) — Task 1.

---

### Task 1: LT1's rule gets the real sun's numbers; the bank's question follows

**Files:**
- Modify: `docs/look-rules.md` (LT1 section, about line 399; the changes list at the end)
- Modify: `plugin/tools/eye_questions.json` (`dof-contact` text)

- [ ] **Step 1:** Add to LT1's **Why:** one sentence: the sun's disc is about 0.53° across (its mean angular diameter, about 32 arcminutes; cite a solar reference such as NASA's Sun fact sheet, found and quoted), so a sun shadow's soft edge widens by about 9 mm per metre between object and shadow: a few millimetres under furniture, a few centimetres from a window frame metres away; at 1024 × 768 a furniture shadow therefore looks sharp all along. Adjust **You should see:** so it no longer asks for visible softening under furniture ("sun shadows crisp under furniture, softening visibly only over metres"). Add a line to the changes list (13 Dec 2026, P2-9, the numbers and why).
- [ ] **Step 2:** Change `dof-contact`'s text to a plain question that matches: "The shadows on the floor in box A: do they look like the shadows of furniture in a sunlit room?" (keep its box, rule list and subject).
- [ ] **Step 3:** Run `render-core/.venv/bin/python plugin/tools/eye_questions.py check '<today's run, Windows or WSL path>'` → exit 0 (`failed` and `toLook` empty), and `render-core/.venv/bin/pytest -q -p no:cacheprovider plugin/tools/test_eye_questions.py`.
- [ ] **Step 4:** Commit ("Look rules: LT1 gets the real sun's shadow softening (0.53°, about 9 mm per metre); dof-contact asks it plainly (BL-142)").

### Task 2: one verdict page with the three questions on 0.11.2

**Files:**
- Create: `plugin/tools/eye_questions_small.json` (a bank with the three pictures `dof`, `lamps-night`, `tiny-flat`, each holding only its question `dof-contact`, `l7n-join` or `tf-stripes`, copied from the main bank after Task 1; same top-level keys)

- [ ] **Step 1:** Build the bank and run `eye_questions.py check` on it with today's run (if `check` has no `--bank`, validate with the module's own validation function the way `verdict_page.py --bank` does, and say which). If a whole-bank rule (every EYE rule served) rejects a subset, add the narrowest option that lets a subset bank through (a test in `test_eye_questions.py` for it) rather than weakening the main bank's check.
- [ ] **Step 2:** `render-core/.venv/bin/python plugin/tools/verdict_page.py <today's run> --bank plugin/tools/eye_questions_small.json` into a copy of the run's look folder that does not overwrite the run's own `look\verdicts.html` (use a new folder `%LOCALAPPDATA%\Sunroom\compare\small-items-20261213\` holding the three case folders as symlinks or copies of `final.png`/`final.npz`/`measure.npz`/package, whichever `verdict_page.py` reads). Check: the page opens offline, shows each whole frame, names no `LT1`, `IQ4`, `IQ8` (grep), and the answers file name is reported.
- [ ] **Step 3:** Commit the bank (and any test). Report the page's Win+R path and the answers file name; the controller asks Suhayb.

### Task 3: the bare lamp's ceiling ratio, measured over seeds

**Files:** none in the product; results go in `docs/phase2-log.md` (Task 5).

- [ ] **Step 1:** `compare.py --calibration --cases-root <calib export> --cases calib-lamp-bare --seed N --tag th50-sN` for seeds 1 to 8 at the default preset (one at a time, nothing else running; the run renders glow on and off). If `--cases` does not apply to calibration runs, render the whole calibration set once per seed only if it is under 10 min a seed; else report and stop.
- [ ] **Step 2:** The same eight seeds with `--tunables` `{"lamps.bulbFraction": 0.5}` (the pre-0.9.0 value, ledger record of `lamps.bulbFraction`), tag `th50-bulb05-sN`: isolates the bulb sphere's size (BL-147).
- [ ] **Step 3:** From each run's `calibration.json` `lampRows`, the ceiling patch ratio of calib-lamp-bare: per-seed table, count, mean, sd, median, for both sets; a failed or missing run is listed, never dropped. Verdict against `checks.lampLightChangeMax`: within the bar (mean and median), or not, and the bulb sphere's share (difference of the two sets' means, with its standard error).
- [ ] **Step 4:** Slim the runs. Report the table. No commit (the log is Task 5's).

### Task 4: fixes for what still fails (written after Task 2's answers and Task 3's figures)

The controller writes this task's brief from the outcome, within the spec's §4: a small fix with its own test for a confirmed fail, or a backlog entry for anything larger. IQ4's blue wall goes to BL-103, not here. If the seed median passes TH-50 and the single-seed reading does not, the fix is the measurement: the calibration check reads the median of a stated seed count (gate step `calibration-renders`), with a test in `plugin/tools/test_compare.py` or `test_gate_check.py`. If nothing still fails, this task is skipped and the ledger says so.

### Task 5: records and P2-9's checkpoint

**Files:**
- Modify: `docs/phase2-log.md`, `docs/backlog.html`, `docs/roadmap.html`, `CLAUDE.md` (only if a command changed)

- [ ] **Step 1:** Log "### Small items (LT1, IQ4, IQ8, TH-50)" under "## Plan 9: window and sky": the page, Suhayb's answers, Task 3's table, Task 4's outcome.
- [ ] **Step 2:** Backlog: BL-142, BL-143, BL-144, BL-095 with the outcome (done or reopened per CLAUDE.md Workflow); BL-131 closes on Claude's look as its note says. `python3 docs/tools/check_pages.py` → `pages: ok`.
- [ ] **Step 3:** P2-9's checkpoint per CLAUDE.md Workflow rule 3: P2-9 moves from Phase 2's `plans` to `done` (`started` the day its work began, `merged` the merge day, `origin` `roadmap plan`, `commit` the branch's last commit before the checkpoint commit); no plan becomes `next` (P2-9 is the budget's last: the gate is next); its done items stay `done` with slot P2-9, unfinished ones reopen or move with a reason; target weeks re-estimated; a change-log line. `pages: ok`.
- [ ] **Step 4:** Commit ("Records: P2-9's small items and P2-9's checkpoint (the gate is next)").
