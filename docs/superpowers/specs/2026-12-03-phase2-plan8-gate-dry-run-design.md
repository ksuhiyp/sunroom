# Phase 2 Plan 8 (P2-8): the gate dry run — design

Status: **approved by Suhayb on 3 Dec 2026** (builder check done and folded in, §11; no independent review). The implementation plan is not written yet (his instruction, 3 Dec). The roadmap's next plan in Phase 2's budget (lenses → gate
dry run → one fix plan → the gate; `docs/roadmap.html`, P2-8), a **roadmap plan**. Binding where this document is silent:
the Phase 2 design (`2026-11-18-phase2-visual-quality-design.md`, §8 the gate's criteria), `docs/look-rules.md`,
`CLAUDE.md` (Workflow, The gate), the roadmap and backlog design (`2026-11-27-roadmap-backlog-design.md`).

Evidence read for this design: the roadmap's P2-8 entry and its items BL-005, BL-006, BL-007, BL-010, BL-089, BL-096
(`docs/backlog.html`); `docs/phase2-log.md`, "Plan 6" (The marks) and "Plan 7" (Verdicts, For Suhayb's judgement);
`plugin/tools/look_crops.json`; `golden/local-scenes.json`; the AC ids in `plugin/src`, `render-core/tests` and the tools.

## 1. Intent

Phase 2's gate is Suhayb's go/no-go on the look and on the §8 criteria. The budget gives exactly one fix plan (P2-9) before
it, for the dry run's fails and only those. So this plan's job is **the list of fails**, judged exactly as the gate will
judge, so that P2-9 fixes a known list and the gate holds no surprise.

Built as **one gate command** (Suhayb's pick, 3 Dec, option 1): `plugin/tools/gate_check.py` runs every step of the gate in
order and writes one gate page. The dry run is its first run; after P2-9 the gate is the same command again, so Suhayb
judges a like-for-like pack and sees what changed since the dry run. It stands in for UC-24's CI (AC-24-1), as §8 says.

The council's first kill criterion on the roadmap reads on this plan: **more than 3 of the 44 eye rules failing by 11 Dec**
invalidates the budget's verdict and the fix work is sized from the fail list instead
(`2026-11-27-roadmap-backlog-design-review.md`, roadmap change log). The gate page counts that figure.

## 2. Decided with Suhayb (3 Dec 2026)

| Topic | Decision |
| --- | --- |
| rent-A9 (BL-006) | The gate judges **the current file**, not the 23 Nov version: register its new hash, render new SunFlow and YafaRay references (machine time, overnight) |
| How the dry run is built | Option 1: one gate command the gate reruns, writing one gate page (option 2, the tools run by hand from a list, and option 3, reusing Plan 7's run of 29 Nov, rejected: §4) |
| The 16 eye rules with no crop (CW3, TM1, EX4, MT2, MT4, MT8, MT11, LT2 to LT5, IQ4 to IQ8; passed 23 Nov, never re-asked) | Asked on **whole frames** of the pack's cases, crops only where cheap (EX4, BL-007); a rule no case shows is marked **not in the pack** and carries its 23 Nov pass (builder check, §11) |

## 3. Goals, non-goals, anti-goals

**Goals**
1. `gate_check.py` runs the whole gate from a clean start in one command (resumable by step), on the installed renderer
   0.8.0 and plugin 0.4.0, and ends with one gate page and one `gate.json`.
2. Every criterion of Phase 2 design §8, every eye rule of `docs/look-rules.md` and the load times TH-33 and TH-34 have one
   row on the gate page: **pass**, **fail**, **accepted** (a known fail Suhayb accepted, with the date) or **verdict**
   (his eye decides), with the evidence linked.
3. One verdict round: the 44 EYE rules, one question per rule, each over the cases its crops use, with whole frames beside
   the crops (memory: crops alone get "Can't tell" on white-balance rules).
4. rent-A9 registered at its current version from a frozen copy, with SunFlow and YafaRay references (BL-006).
5. The look pages judge every rule: EX4 gets a crop (BL-007), the panorama's horizon crop shows a frame or door at the
   horizon (BL-096).
6. TH-56 measures what it means (BL-089), so `skyBehindGlow:example7-pendant-day` is no longer a known false fail.
7. The proposed rows Suhayb copies into the workbook listed in one place, ready to copy (BL-010; the workbook is his file).
8. The fail list goes into the backlog, slotted P2-9, at the plan's checkpoint.

**Non-goals**
- Fixing a fail. A fail found here goes to the backlog for P2-9; this plan changes no renderer look and no exporter
  output. The exceptions are the measuring and page tools (`compare.py`, `look_pages.py`, `look_crops.json`, the new
  `gate_check.py`) and BL-089's measurement.
- New eye rules, a new case beyond rent-A9's re-registration, or a change to `docs/look-rules.md`.
- A GPU CI server (UC-24 stays Proposed).
- Writing the workbook.

**Anti-goals** (a failure even if it runs)
- A gate page that hides a fail: a failed mark shows as accepted only when it is on the accepted ledger (§6.4) and its
  figure has not moved beyond that ledger's tolerance.
- A dry run that differs from the gate: the gate must be the same command, same cases, same questions.
- A verdict round too big to answer in one sitting (one question per rule, never per rule × case).
- Anything written into Suhayb's `%LOCALAPPDATA%\Sunroom\jobs`, or his home file touched.

## 4. Approaches considered

1. **One gate command the gate reruns (picked).** A day more than option 2; the gate repeats it exactly, and the page
   shows the change since the dry run.
2. **The existing tools run by hand from a list in the plan.** Cheaper now; the gate redoes it from the log and a step can
   be missed or done differently.
3. **Reuse Plan 7's run (29 Nov), render only rent-A9 new.** Fastest; does not judge as the gate will, and mixes Plan 7's
   27 failed marks, partly accepted, with new verdicts.

## 5. Constraints

- Machine: Suhayb's Windows PC (RTX 3070 Ti) through WSL; Windows tests through `plugin/tools/windows_test.sh`; one GPU
  job at a time.
- SunFlow references are cached in `%LOCALAPPDATA%\Sunroom\compare\sunflow\` and `...\yafaray\`; only rent-A9's are new.
  A SunFlow reference can take an hour or run out of the test JVM's heap after other exports: render it alone first
  (`-Dsunroom.compare.cases=rent-A9`).
- rent-A9 lives in OneDrive and keeps changing (24 Nov, again 1 Dec: 261,019,355 bytes, was 316,344,901). It is never
  modified, only copied.
- Thresholds come from `config/thresholds.json` and the `checks` of `config/tunables.json`; no bar in code.
- Verdicts are asked as multiple choice; whole frames beside crops.
- The plan runs in its own worktree branch; merge only on Suhayb's OK.

## 6. Design

### 6.1 The gate command

`render-core/.venv/bin/python plugin/tools/gate_check.py [--run NAME] [--from STEP] [--only STEP,...] [--previous RUN]`

Writes its own folder `%LOCALAPPDATA%\Sunroom\compare\gate-<yyyyMMdd-HHmmss>\` (or `gate-NAME-...`), never `jobs\`,
holding `gate.json`, the page and the logs. The tools keep their own folders (`compare.py` makes its time-stamped run
folder and has no output option; `look_pages` writes into that run's `look\`); `gate.json` records each step's exit code,
duration and output folders, so `--from` resumes after a failed or stopped step. The gate reads each tool's JSON, never
only its exit code (`compare.py --summary` exits 1 whenever any mark fails, accepted ones included).

`windows_test.sh` empties `plugin/build/windows-out` on every run and `compare.py` reads its packages from there, so the
order is fixed: each `compare.py` render step comes right after the Windows test that wrote its packages, and nothing
else runs `windows_test.sh` in between.

| # | Step | Tool (existing unless marked) | Gives |
| --- | --- | --- | --- |
| 0 | Preflight | new | installed renderer version (≥ 0.8.0), plugin in the plugins folder (0.4.0), golden hashes, rent-A9's frozen copy and hash, GPU and driver line, the git commit, the previous run (below) |
| 1 | Build and unit suites | `./gradlew build`, `pytest` (Commands table) | the export-level parts of AC-11-2, AC-11-3, AC-12-2, AC-13-x, AC-14-1, AC-15-2, AC-15-3, AC-17-1, AC-18-1; AC-31-1; AC-16-1's blur (TH-57) |
| 2 | Windows tests | `windows_test.sh` with `AlignmentWinTest`, `SunShadowWinTest`, `GpuPhotoWinTest` | AC-05-2, AC-15-1, AC-12-1, AC-05-1, AC-31-2 |
| 3 | Comparison packages | `ComparisonWinTest` (all 18 cases; references cached) | packages, `case.json` |
| 4 | Renders | `compare.py` (all cases) | the comparison run folder, images, `report.json` |
| 5 | Calibration packages | `ComparisonWinTest -Dsunroom.calibration=true` | the calibration homes |
| 6 | Calibration renders | `compare.py --calibration` | the calibration run, the ratio table (AC-11-2, AC-11-3, AC-19-1's light, TH-50) |
| 7 | Marks | `compare.py --summary RUN --previous PREV` | `failed` marks, noise and drift against the previous run |
| 8 | Lens, denoise, loading | `lens_check.py --device gpu`, `denoise_check.py --run RUN`, `m3_check.py --golden`, `win_e2e.py --jobs <gate folder>` | AC-16-2, AC-05-1 (TH-25), AC-20-1 (TH-13c), AC-40-1, AC-40-2 (TH-33, TH-34), AC-04-1, AC-06-1, AC-07-1 |
| 9 | Look pages | `look_pages.py RUN --previous PREV --also CALIB_RUN` | pages 1 to 7, `look-rules.html`, the whole-frame questions (§6.6) |
| 10 | Gate page | new | `gate.html`, `gate.json`, `fails.md` |

**The previous run.** `--previous` defaults to the last gate run, else Plan 7's run `20261129-231803`. A case whose home
changed between the two runs (rent-A9 now) must not be compared with its old home: preflight builds a folder of symlinks
to the previous run's case folders with that case left out (as Plan 7 did), so `noise:`, `nightW:` and `againstPrevious`
treat it as a new case. Each step calls the tool as its Commands row does; `gate_check.py` adds no measuring of its own
except the gate page's roll-up.

### 6.2 The pack

All 18 comparison cases (`ComparisonCases.all()`): they include the gate's five homes and the two night versions
(milestone) plus the cases the lamp, sky and lens rules need. rent-A9 is the current file, frozen (§6.5).

### 6.3 The gate page

`gate.html` in the run folder, offline, opened with Win+R. Top: the verdict figure (rows by status; the eye-rule fail
count against the kill criterion's 3). Then three tables:

1. **Criteria** (§8 of the Phase 2 design, plus AC-04-1, AC-06-1, AC-07-1, TH-33, TH-34): id, how shown, figure, bar,
   status, evidence link.
2. **Marks** (`failed` of step 5): mark, figure, bar, status (fail, or accepted with its date from the ledger), and the
   figure in the previous run.
3. **Eye rules** (the 44): rule, cases, page link, status (verdict until answered, then pass or fail with his words).

Below them, the comparison with the previous gate run (none for the dry run): which rows changed status.

### 6.4 Accepted marks ledger

`config/gate-accepted.json` (committed): each failed mark Suhayb accepted, with the date, his answer's source (phase2-log
section), the figure accepted and a tolerance. The ledger starts with the marks accepted on 25 Nov, 27 Nov and 30 Nov
(`docs/phase2-log.md`, Plans 5, 6, 7). A mark is **accepted** on the page while its figure stays within the tolerance of
the accepted figure, **fail** otherwise or when not on the ledger. Tolerance: the moves Plan 5 read as noise, per mark
kind (the builder takes the values from the phase log; a value with no evidence is listed as a call). Marks listed but
never answered (Plan 7's four lens-case marks, BL-094) are **not** on the ledger: they show as fails and are asked in
the verdict round's closing questions (§6.6).

### 6.5 rent-A9 (BL-006)

1. Copy the current OneDrive file to `%LOCALAPPDATA%\Sunroom\compare\homes\rent-A9-<yyyyMMdd>.sh3d` (frozen; the copy is
   what the cases read), and point `golden/local-scenes.json` (git-ignored) at it with its new SHA-256 and size.
2. Render its SunFlow and YafaRay references alone (`-Dsunroom.compare.cases=rent-A9`, a long `--timeout`), unattended.
3. Its marks start with no previous figure on the ledger; its eye verdicts carry the weight.
4. Before the references, the frozen home's camera (lens, field of view), time and ceiling setting are read and written
   into `local-scenes.json`'s `role`. If the time is no longer night, rent-A9 simply counts as a day case in the night
   marks (the tools decide by the package's sun); the change is reported in the log.
5. If SunFlow cannot finish rent-A9 within one run of 4 hours (`--timeout 14400`), the gate goes on without its SunFlow
   column: the case shows YafaRay and the eye, its SunFlow-matched figures (matched EV, patch ratios) are marked
   "no reference", and the missing reference is listed on the gate page, not counted as a fail. The 11 Dec date matters
   more than that column.

`ComparisonWinTest`'s hash failure message names the file, both hashes and these steps (today it only fails). The old
23 Nov references stay in the cache under their old key and are not deleted by this plan.

### 6.6 The verdict round

One question per EYE rule (44), grouped on pages 1 to 7 as today, each showing the rule's crops across its cases with the
whole frames. **The 16 rules with no crop** (§2) are asked on whole frames: for each, the builder lists the cases whose
frames show what the rule judges (mirrors for MT8, contact shadows for LT4, and so on) and the page shows those frames, GPU
beside SunFlow and YafaRay; a rule no case shows is marked **not in the pack** on the gate page with its 23 Nov pass and is
not asked. Answers: **Pass**, **Fail: say where**, **Can't tell** (a "Can't tell" gets a better crop and is asked again,
once). A free-text note on a Fail is read and answered before the round closes.

**The §8 criteria judged by eye** get their own questions in the same round (no row stays "verdict" without one):
- **AC-16-2** (the panorama in a 360° viewer): the saved panorama opened in `docs/tools/panorama.html`, as on 30 Nov; the
  BL-096 crops are the page's evidence beside it.
- **AC-19-1** (the ceiling light, A/B): `modern-flat` against `modern-flat-ceiling-off` (and the night pair), whole frames.
- **AC-12-3, AC-13-1, AC-13-3, AC-14-1, AC-15-2, AC-17-1** ("golden image review" in §8): each is mapped to the eye rules
  that judge it (the builder writes the map on the gate page, e.g. AC-13-x to MT rules, AC-12-3 to CW5 and CW6); the
  criterion passes when its rules pass, so no extra question unless a criterion has no rule, which is then asked on whole
  frames.

Closing questions: each failed mark not on the ledger (accept, or a fail for P2-9). Answers go to `verdicts.json` in the
gate folder and roll into the gate page.

### 6.7 The backlog items

- **BL-007:** an EX4 crop in `look_crops.json` on `example7` by day (window to the far wall, whole width) and on
  `modern-flat`; EX4's page row loses "no crop yet".
- **BL-096:** `p7-pano-horizon` moved to a stretch of the panorama with a window frame or a door crossing the horizon,
  and a second crop at the seam (both edges side by side).
- **BL-089:** TH-56 compares the glow-on render with a glow-off render drawn with the **same glass** (stop-glass with its
  emission at 0), so only the glow differs. Implemented as a tools-only renderer switch alongside `--no-glow` (no protocol
  change, renderer 0.8.1). If the switch cannot keep stop-glass with no emission, the bar becomes the mean difference
  instead of a share; the builder reports which. Either way the proposed TH-56 row in `review.md` §13 is rewritten.
- **BL-010:** `docs/requirements/review.md` gets a section **To copy into the workbook**: each proposed row (UC, AC, TH)
  in the workbook's column order, current value, and the run figure behind it. Suhayb copies; after he regenerates
  `requirements.md` and `config/thresholds.json`, the gate reads the workbook's values.
- **BL-005:** this plan.

### 6.8 Flakes

A step or test known to be flaky (the render tests named in the phase log; `win_e2e.py`'s TH-04 frame gap, recorded as a
flake on 30 Nov) is rerun **once** when it fails. A pass on the rerun shows as **flake** on the gate page with both results;
a second fail is a fail. The known flakes are listed in `config/gate-flakes.json` (committed, with the source of each), so
the gate and the dry run treat them alike; nothing is deselected.

### 6.9 After the round

`fails.md` in the run folder lists each fail (eye rule, criterion or mark) with its evidence. At the checkpoint each
becomes a backlog item, P2, slotted P2-9 (rule 3 of the Workflow); a fail that is really a bar question (BL-094 kind) is
marked so P2-9 can settle it by a bar decision instead of a render change.

## 7. Testing and criteria

- `gate_check.py` has WSL unit tests (`plugin/tools/test_gate_check.py`): step order and resume, the ledger logic
  (accepted within tolerance, fail outside, fail when absent), the roll-up from fixture outputs of each tool, the page
  writing offline (no external URL), the kill-criterion count.
- `look_pages` tests cover the new crops; `compare.py` tests cover the BL-089 measure.
- The dry run itself is the end-to-end test: every step ends with exit 0 or a recorded fail, and every row of the gate
  page has a status.

## 8. Records

`docs/phase2-log.md` "Plan 8" (the run, the figures, the verdicts, the fail list); `docs/decisions.md` (the gate command,
the ledger, TH-56's measure); CLAUDE.md Commands: a **Gate check** row, and the rent-A9 change; roadmap and backlog at the
checkpoint (P2-8 done, the fails slotted P2-9, BL-005/006/007/010/089/096 done).

## 9. Calls made in this design (for Suhayb to check)

1. All 18 comparison cases are the pack, not only the seven of the milestone (the lamp, sky and lens rules need the rest).
2. rent-A9 is judged from a frozen copy in `compare\homes\`, not the OneDrive file.
3. An accepted ledger (§6.4) keeps the 25 to 30 Nov acceptances; a mark whose figure moves past its tolerance fails again.
4. Plan 7's four unanswered lens-case marks are asked, not assumed accepted.
5. BL-089 is solved by measuring against the same glass with the glow off; the mean-difference bar is the fallback.
6. One question per eye rule, not per rule and case.
7. The previous run of the dry run is Plan 7's `20261129-231803`, without rent-A9 (its home changed).
8. If SunFlow cannot finish rent-A9 in 4 hours, the gate goes on without its SunFlow column (§6.5).
9. A known flaky step is rerun once and shown as a flake when the rerun passes (§6.8).
10. The §8 criteria judged by eye: AC-16-2 and AC-19-1 asked as their own questions, the "golden image review" criteria
    mapped to the eye rules that judge them (§6.6).

## 10. Left to the builder

The tolerance values per mark kind (from the phase log); the exact EX4 and panorama crop boxes (checked with whole
frames); the page's layout; how `gate_check.py` calls each tool (subprocess, as the Commands rows); whether the switch for
BL-089 fits `engine.py` as a variant of `lamps.glow`.

## 11. Builder check

Done 3 Dec 2026 by a fresh subagent; every item taken:

| Item | How taken |
| --- | --- |
| 16 of the 44 eye rules have no crop | Suhayb: whole frames (§2, §6.6) |
| §8 criteria judged by eye had no question | Claude's call: AC-16-2 and AC-19-1 asked; the rest mapped to eye rules (§6.6) |
| Flake policy | Claude's call: rerun once, shown as flake (§6.8) |
| rent-A9 changed or without SunFlow reference | Claude's call: role re-read; go on without SunFlow after 4 h (§6.5) |
| `windows_test.sh` empties `windows-out`; calibration needs its own `ComparisonWinTest` run; `CalibrationScenesWinTest` renders nothing; `m3_check.py --golden` also empties it | Fixed: step order (§6.1) |
| `look_pages` needs `--also` the calibration run | Fixed: step 9 |
| `win_e2e.py` defaults to the real jobs folder | Fixed: `--jobs <gate folder>` |
| Kill criterion's consequence misquoted | Fixed (§1) |
| The tools make their own folders; `--summary` exits 1 on accepted marks | Fixed: `gate.json` records the folders, reads JSON (§6.1) |
| Plan 7's run holds rent-A9's old home | Fixed: a symlink folder without it (§6.1) |

Status: **approved by Suhayb on 3 Dec 2026**.
