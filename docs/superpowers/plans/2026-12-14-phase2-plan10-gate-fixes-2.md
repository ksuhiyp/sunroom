# P2-10 Gate fixes 2 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fix the Phase 2 gate's concrete faults of 14 Dec (black table top, missing leg shadows, Tiny Flat's green
cast and mirror, the frame edge's sheen, TH-50's measurement), each from a named cause, and re-ask Suhayb on the
affected pictures, so the gate can be judged again.

**Architecture:** Diagnosis tasks (no product change, reports with evidence) come first; the fix task's brief is
written by the controller from those reports, inside the spec's stop rule. Then the comparison pack is re-rendered,
the marks re-measured and tied to causes, one small verdict page is asked, and the records close P2-10.

**Tech Stack:** Java 11 plugin (exporter), Python renderer `render-core/sunroom_render` (pyluxcore 2.10.1, PATHOCL on
the RTX 3070 Ti), the comparison and eye-verdict tools in `plugin/tools/`.

**Spec:** `docs/superpowers/specs/2026-12-14-phase2-plan10-gate-fixes-2-design.md`

## Global Constraints

- Fix only the spec's in-scope faults: CW7 (Modern Flat's table top matt black), IQ6 (Modern Flat's chair legs cast no
  shadows), CW1's Tiny Flat half and MT8 (Tiny Flat greenish; green tint in its mirror), MT1 (rent-A9's black frame
  edge no sheen), TH-50 (BL-190, BL-186), the marks (BL-191, BL-183). Out of scope: CW1 at low sun, CW5, CW6, LT3,
  MT4, AC-12-3.
- No fix before a named cause with evidence. Every value cited; no scene-fitted tunings; a fix is checked on more than
  the failing home.
- Stop rule: a diagnosis that finds a large cause (a sky model, a contract change, the light calibration) stops and
  goes to Suhayb before any fix.
- Never edit `vendor/` or the requirements xlsx. Ask before installing system packages or anything needing admin
  rights. No secrets.
- Runs only under `%LOCALAPPDATA%\Sunroom\compare\` (never `jobs\`); slim every run (glb, exr, preview, lux copies).
  C: has about 21 GB free.
- GPU jobs one at a time, and none while a game holds the GPU (check `nvidia-smi.exe`).
- Verdict pages: blind, whole frames, picture first, plain words, never a rule id.
- A renderer change bumps the renderer version (`render-core`), `gate_check` minimum and, when the plugin needs it,
  `GpuPhotoController.MIN_RENDERER`; an exporter change bumps the plugin version. Installing the plugin is Suhayb's
  step; the renderer is installed with `render-core/tools/install_windows.sh`.
- Commit messages end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

- A material fix changes every home that has the same SH3D material kind: the pack's other 17 cases must not move
  beyond their seed noise (Task 6 compares against the gate run `20261214-002956`).
- A night package and a sky-picture day package both still render (the fix must not assume the sun).
- A package exported by plugin 0.4.3 still renders on the new renderer (old packages keep working).
- The scene cache: a re-render of an unchanged home after the fix still reuses its scene (`fingerprint`).
- TH-50's new reading must not depend on LuxCore's default seed (the gate renders without `--seed`).

---

### Task 1: Packages for the diagnoses

**Files:** none committed.

- [ ] **Step 1:** Export `modern-flat`, `tiny-flat-35m2`, `rent-A9`, `example7` and the calibration homes:
  `plugin/tools/windows_test.sh --select ComparisonWinTest --timeout 3600 -Dsunroom.compare.cases=modern-flat,tiny-flat-35m2,rent-A9,example7`
  then `... -Dsunroom.calibration=true`. SunFlow and YafaRay references are cached.
- [ ] **Step 2:** Copy the case folders to `%LOCALAPPDATA%\Sunroom\compare\p10-packages-<yyyyMMdd>\` (`all\`, `calib\`);
  `windows_test.sh` empties `plugin/build/windows-out` on every run. Report the folder.

### Task 2: Diagnose the black table top and the frame edge (CW7, MT1)

**Files:** none committed; report as text.

- [ ] **Step 1:** In the Modern Flat package, find the dining table top's mesh (the image box of question `mf-colours`,
  `plugin/tools/eye_questions.json`), and read its glTF material, texture and SH3D source (colour, texture, shininess).
  Do the same for rent-A9's black frame (question `a9-frame-edge`).
- [ ] **Step 2:** Follow each material through `render-core/sunroom_render/materials.py` to its LuxCore material
  (`scene_props.py dump`), and through SunFlow's mapping in `vendor/.../PhotoRenderer.java` (cite lines; `grep -a`).
- [ ] **Step 3:** Name the cause: where the colour or gloss is lost (exporter, contract, renderer, or the home itself),
  with a one-change render proving it (GPU, Standard, `--seed 7`). Report: cause, evidence, the fix it implies, and
  whether it is large (stop rule).

### Task 3: Diagnose the missing chair-leg shadows (IQ6)

**Files:** none committed; report as text.

- [ ] **Step 1:** In Modern Flat (question `mf-legs`), find the chair legs' meshes: present in the glb, their geometry
  (thin, open, normals), and whether they reach the floor.
- [ ] **Step 2:** Measure the floor's light under a leg against the same floor with the chair removed
  (`plugin/tools/light_groups.py strip` and `report --without`, as in BL-115's earlier measurement on Tiny Flat); check
  shadow-ray settings and the clamp for those meshes.
- [ ] **Step 3:** Name the cause with a one-change render; report as in Task 2.

### Task 4: Diagnose Tiny Flat's green cast and green mirror (CW1 part, MT8)

**Files:** none committed; report as text.

- [ ] **Step 1:** With `--measure --light-groups` (Standard, seeds 1, 7), read the white point (`final.npz`
  `white_point`, Duv) and each light group's colour on the walls and in the mirror's box (questions `tf-cast`,
  `tf-mirror`).
- [ ] **Step 2:** Find which surface or light adds the green (the grass/ground bounce, a wall or floor albedo, the
  mirror's material colour, the glass), by one-change renders (a material set to grey, a light group alone).
- [ ] **Step 3:** Name the cause; check it against `docs/decisions.md` 7 Dec (`materials.albedoCap` 0.85) and BL-130's
  note; report as in Task 2.

### Task 5: Diagnose TH-50's scatter

**Files:** none committed; report as text.

- [ ] **Step 1:** In `calib-lamp-bare` (packages of Task 1), render glow on and off at Standard with 12 seeds
  (1 to 8 and 123456789, 2718281828, 3141592653, 4000000000) and without a seed; tabulate the ceiling ratio, the on and
  off patch values and their spread. Confirm or refute that no seed means one fixed seed (`renderer.log`
  `renderengine.seed`, LuxCore's default).
- [ ] **Step 2:** Find where the spread comes from: the ceiling patch's pixels (`patches.json`), rare paths (the
  share of the patch's value in its brightest 1 % of pixels), glow-on paths through the bulb.
- [ ] **Step 3:** Propose the measurement whose noise is under a fifth of the 5 % bar (sd ≤ 0.01) at the least cost
  (more samples for the lamp homes, a larger patch, the mean of N seeds), with its figures; then give the ceiling ratio
  measured that way, with its standard error.

### Task 6: Fixes (brief written by the controller from Tasks 2 to 5)

The controller writes this task's brief from the four reports, inside the spec: one commit per cause, each with its
own test, every value cited. A large cause stops and goes to Suhayb first (stop rule). The TH-50 part changes the
calibration check to the measurement Task 5 proposed, with a test, and removes or replaces the 13 Dec ledger entry
`lamp:calib-lamp-bare:ceiling` (and its `lamp` tolerance) on that evidence. Versions bumped per Global Constraints.

### Task 7: The pack again and the marks

**Files:** none committed but `config/gate-accepted.json` if Suhayb accepts marks later (Task 9 records).

- [ ] **Step 1:** Install the renderer if Task 6 changed it; Suhayb installs the plugin if it changed (give him the
  steps).
- [ ] **Step 2:** `ComparisonWinTest` for the full pack and `compare.py` (tag `p10`), then `compare.py --calibration`;
  `compare.py --summary RUN --previous <gate run 20261214-002956>`.
- [ ] **Step 3:** For every case, the share of pixels that moved beyond the seed noise against the gate run
  (`plugin/tools/delta_e.py` as the settings review measures it); any home the fix should not touch that moved is a
  finding for the controller.
- [ ] **Step 4:** A table of each mark outside its bar with its cause (an out-of-scope eye fail, a fixed cause, or
  unknown), for Suhayb's gate page. Slim the runs.

### Task 8: One small verdict page

**Files:**
- Create: `plugin/tools/eye_questions_p10.json` (`"subset": true`)

- [ ] **Step 1:** The bank: the pictures and questions of `mf-colours`, `mf-legs`, `tf-cast`, `tf-mirror`,
  `a9-frame-edge` from `plugin/tools/eye_questions.json`, unchanged (boxes re-checked against the new run).
- [ ] **Step 2:** `eye_questions.py check RUN --bank plugin/tools/eye_questions_p10.json` exits 0;
  `verdict_page.py RUN --bank plugin/tools/eye_questions_p10.json`; give Suhayb the Win+R path; commit the bank.

### Task 9: Records and P2-10's checkpoint

**Files:** `docs/phase2-log.md`, `docs/decisions.md`, `docs/backlog.html`, `docs/roadmap.html`, `CLAUDE.md` (changed
commands and versions only).

- [ ] **Step 1:** Log "## Plan 10: gate fixes 2" with each diagnosis, fix, the pack's movement, the marks table and
  Suhayb's answers; decisions rows for each fix and the TH-50 measurement.
- [ ] **Step 2:** Backlog: in-scope items done or reopened by Suhayb's answers; new Phase 3 items for the
  accepted-as-known fails (CW1 at low sun, CW5, CW6 and LT3's sky model, MT4's metals) if none exists yet; findings
  as new items. `python3 docs/tools/check_pages.py` → `pages: ok`.
- [ ] **Step 3:** P2-10's checkpoint (CLAUDE.md Workflow rule 3): P2-10 to `done` (origin "roadmap plan"); no plan
  next, the gate is next; change-log line; `pages: ok`. Commit.
