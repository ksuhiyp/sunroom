# Phase 2 · Plan 3: The Eye as the Look Reference — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Status:** design approved by Suhayb on 22 Nov 2026; **plan approved by Suhayb on 22 Nov 2026**. Execution method already chosen: **subagent-driven development, on its own worktree branch `phase2-plan3-eye-look`, merged into `main` only after Suhayb's explicit OK.** A fresh session runs it: everything it needs is here or in the files named.

**Goal:** The look is judged against the human eye through a written rulebook, and the tone stage becomes that of a good photograph: white balance from the scene's own lights, an incident (grey-card) exposure meter, and AgX. SunFlow and YafaRay are shown beside it for comparison only.

**Architecture:** LuxCore gets three film outputs that are always on: `ALBEDO`, `DIRECT_DIFFUSE` and `EMISSION`. `white_point.meter()` turns them into W, the colour of the direct light (per-pixel S/A, chromaticities averaged with a sub-linear weight), and into an incident meter reading. `tone.display()` then white-balances in CAT16 cone space and exposes with the unchanged partial-adaptation formula. It applies AgX, whose output is already display-encoded, puts the sky and unlit pictures back unadapted and dithers once to 8 bits. `final.npz` records W, the meter reading and the tone parameters, so a re-tone or the page tool can reproduce a job's look.

Tooling: `compare.py --summary` gets pass marks read from config. A YafaRay reference and two new cases join the comparison. `look_pages.py` builds the rule pages, a teaching page and an unlabelled AgX-vs-PBR-Neutral round, and `docs/look-rules.md` is the rulebook. The plugin's main code does not change. Renderer 0.4.0.

**Tech Stack:** Python 3.13, pyluxcore 2.10.1, NumPy and Pillow, tested with pytest (`render-core`, `plugin/tools`). Java 8 bytecode (JDK 11 toolchain), Gradle, JUnit 5 for the Windows comparison tests, which run in SH3D 7.6.1's `javaw.exe`. SunFlow and YafaRay as bundled with SH3D 7.6.1.

**Spec:** `docs/superpowers/specs/2026-11-22-phase2-plan3-eye-look-design.md`. Binding: §2 decisions, §5 design, §8 done condition, §11 builder check and §12 independent review. Evidence it cites:
- `docs/audit/2026-11-22-tone-current-state.md`: today's code with `path:line` citations. Read it before opening code.
- `docs/audit/2026-11-22-industry-look-rules.md`: the 46 rules, the AgX recipe, PBR Neutral and the tone mapper comparison.

Binding where the spec is silent: `CLAUDE.md` (hard rules, requirement IDs, Commands table), `docs/scene-contract.md` and `docs/protocol-v1.md`.

## Before you start (coordinator, once)

Set up the worktree (memory `sh3d-worktree-setup`):

```bash
cd /home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu
git worktree add -b phase2-plan3-eye-look .claude/worktrees/phase2-plan3-eye-look main
ln -s /home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu/vendor .claude/worktrees/phase2-plan3-eye-look/vendor
ln -s /home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu/.venv .claude/worktrees/phase2-plan3-eye-look/.venv
ln -s /home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu/golden/scenes .claude/worktrees/phase2-plan3-eye-look/golden/scenes
ln -s /home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu/plugin/tools/gltf-validator/node_modules .claude/worktrees/phase2-plan3-eye-look/plugin/tools/gltf-validator/node_modules
ln -s /home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu/golden/local-scenes.json .claude/worktrees/phase2-plan3-eye-look/golden/local-scenes.json
cd .claude/worktrees/phase2-plan3-eye-look
uv venv --python 3.13 render-core/.venv && uv pip install --python render-core/.venv/bin/python -e 'render-core[test]'
render-core/.venv/bin/pytest -q render-core/tests plugin/tools/test_compare.py   # all pass, the GPU test skipped
```

Then move into the worktree with EnterWorktree, by path.
- `golden/local-scenes.json` makes `rent-A9` a comparison case.
- Never symlink `render-core/.venv`: main's is an editable install of main's code.

**Teardown, after the merge only.** Remove the symlinks by their literal paths first:

```bash
rm /home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu/.claude/worktrees/phase2-plan3-eye-look/vendor
rm /home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu/.claude/worktrees/phase2-plan3-eye-look/.venv
rm /home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu/.claude/worktrees/phase2-plan3-eye-look/golden/scenes
rm /home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu/.claude/worktrees/phase2-plan3-eye-look/plugin/tools/gltf-validator/node_modules
rm /home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu/.claude/worktrees/phase2-plan3-eye-look/golden/local-scenes.json
cd /home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu
git worktree remove .claude/worktrees/phase2-plan3-eye-look
git branch -d phase2-plan3-eye-look
```

## How the coordinator runs this plan

**Dispatching tasks**
- Give each task to a fresh subagent with the task's text, the Global Constraints and the Review Focus. Then give it to a fresh reviewer.
- Use the model named on the task's **Model:** line. The owner's rule is the cheapest model that keeps accuracy.
- Keep yourself and every subagent under about 70 % of context:
  - Hand work over as files (briefs and reports in the session's scratchpad or the run folder).
  - Send long command output to files and read only the tails.
- Task 15 (the rulebook) has no code dependency. Dispatch it alongside Task 2.

**Windows**
- Renders and comparisons run from WSL through `plugin/tools/windows_test.sh`, `plugin/tools/compare.py` and the installed renderer (`render-core/tools/install_windows.sh`), as the Commands table says.
- Anything Suhayb types is Windows PowerShell or CMD, and the step says which, never WSL syntax.
- Every check a script can make is scripted. Suhayb gives only judgements by eye.

**Verdicts**
- Verdicts are coordinator steps (Tasks 16–18), never subagent work. Ask them with AskUserQuestion, up to 4 questions per call.
- Each question stands on its own: the rule ID, what to look at, and one line each on what pass and fail look like.
- Each question carries the page's complete Windows path for Win+R, e.g. `C:\Users\Suhayb\AppData\Local\Sunroom\compare\20261123-101500\look\1-colour.html`. Never a partial name.
- If a free-text answer asks a question or reports a finding, answer it, then ask the same verdict again. Never record it as an option he did not pick.

**Commits:**
- One concern per commit, with the requirement IDs in the message.
- End each message with the Co-Authored-By line of the model that made the commit. For opus that is `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`; a sonnet or haiku subagent names its own model.
- Record each non-obvious choice as a row in `docs/decisions.md`, in the commit that makes it.

**Stops** go to the coordinator, who brings them to Suhayb as a multiple-choice question:
- Task 1 Step 5: `DIRECT_DIFFUSE` is unavailable or too costly.
- Task 14 Step 3: no `adaptation` meets the bands.
- Any wish to move `tone.key`.

## Global Constraints

**Dependencies and versions**
- pyluxcore **2.10.1** exactly. No new runtime dependency in `render-core` (no PyOpenColorIO, no colour-science). Tools use only what `render-core/.venv` has.
- Renderer **0.4.0** (`render-core/pyproject.toml`, `sunroom_render/__init__.py`, `test_protocol.RENDERER_VERSION`). The plugin stays 0.3.0 and `GpuPhotoController.MIN_RENDERER` stays `"0.3.0"`.
- The plugin's main code and its tone path do not change. The schema's `imagePipeline.tonemap` enum stays `auto|linear|filmic` and the plugin keeps writing `auto`. `auto` now means white balance + incident auto exposure + AgX. `filmic` and `linear` stay for tools and tests.
- Test code under `plugin/src/windowsTest` may change. Never edit `vendor/`; it is ISO-8859-1, so search it with `grep -a`.
- Protocol v1, additive only: `done.exposure` gains `whitePoint` and `meter`. `RendererMessages` ignores unknown fields (`RendererMessages.java:34`).

**Config**
- `config/tunables.json`: every leaf is a number. After each change, run `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew test --tests '*ExportConfigTest*'` and expect BUILD SUCCESSFUL.
- New tone leaves:

  | Leaf | Value |
  | --- | --- |
  | `tone.key` | **0.18** |
  | `tone.whiteBalanceDegree` | **0.85** |
  | `tone.albedoFloor` | 0.05 |
  | `tone.directLightFloor` | 0.001 |
  | `tone.meterMinShare` | 0.01 |

  `tone.adaptation` and `tone.referenceLuminance` are re-derived in Task 14.
- Bars come from `config/thresholds.json` or from `checks` in `config/tunables.json`, never written into code or tests. New `checks` keep the spec's values: `nightOverDayMin` **0.35**, `nightOverDayMax` **0.70**, `windowClipMax` **0.01**.

**Requirement IDs**
- Test names carry the IDs: AC-31-1 (exposure, bands), AC-31-2 (re-tone), AC-31-3 (white balance), AC-31-4 (curve, encode, dither), AC-12-3 (sky), UC-41 with AC-41-1/2/3 (rulebook, pages, automatic checks), UC-20 and TH-39 (noise).
- AC-31-3, AC-31-4, UC-41 and TH-40 onward are new (spec §7). Use the next free IDs if these are taken by Task 19.

**Look rules**
- No value is tuned to make the image look more like SunFlow or YafaRay. Band (a) is gone, and `key` moves only with Suhayb.
- `display()` order for `auto`, as spec §5.4 gives it: white balance → exposure scale → sky take-out and background un-weighting → AgX → sky and unlit put-back in display space → dither and quantise.
- White balance adapts `radiance` and `sky_radiance`. It never adapts `sky_colour` or `unlit_colour`.
- One verdict round, then at most one fix round, limited to what spec §8 allows.

**Performance and old files**
- A re-tone stays within TH-35 (`checks.retoneMax_s`, 2 s).
- `final.npz` files from 0.2.0 and 0.3.0 still re-tone, at D = 0 with the reflected meter.
- The extra work per 1024 × 768 preview stays within TH-04/4.

**Files on disk**
- Comparison output goes under `%LOCALAPPDATA%\Sunroom\compare\`, never `jobs\`.
- No renders, golden homes or Suhayb's homes in git.
- Non-ASCII job folders keep working.

## Review Focus

These conditions are implied by the spec but no task tests them as written. Each now has a test in the task that owns the code.

1. **Nothing in view to meter**: the camera sees only sky, glass or surfaces below the albedo floor.
   - Expected: no tint, the reflected meter instead, and a note in `done.notes`. The image is never black or NaN.
   - Tests: Task 4 `..._nothing_to_measure_...` and Task 6 `..._nothing_to_meter_says_so_...`.
2. **A job stopped before it rendered, or a film with NaN or infinite values** in S or A.
   - Expected: no exception, W left out, a finite image.
   - Tests: Task 4 `..._non_finite_layers_are_left_out` and Task 6 `..._stopped_before_it_rendered_...`.
3. **The only light is a saturated coloured lamp.** SH3D lets a user pick a red light.
   - Expected: the room stays visibly that colour (D = 0.85 keeps 15 % of the tint in cone space), every value is finite and none is negative.
   - Test: Task 4 `..._red_lamp_stays_red_and_finite`.
4. **A re-tone at the same exposure.**
   - Expected: it gives `final.png` back byte for byte, both for a 0.4.0 job and for a 0.3.0 job with sky layers and no W.
   - Test: Task 7.
5. **The last preview turning a different colour at the end.**
   - Expected: the last preview and `final.png` agree on W, since both use the raw outputs.
   - Test: Task 6.

## Choices the spec left to the builder (§10), made here

| Choice | Decision |
| --- | --- |
| Albedo floor | 0.05, on the lowest channel |
| Direct-light floor | 0.001 × the 99th percentile of Y(e) |
| Minimum mask | 1 % of the image |
| Per-preview W | not smoothed |
| Weight | Y(A)·√Y(e), as the spec gives it |
| Grey-card preference | not built; the fix round may add it |
| Hue-drift limit | measured in Task 3 |
| Crops | Tasks 11 and 16, starting from the A/B spots |
| YafaRay `-Xmx` | Task 9 |
| Toggle labels | Task 12 |
| TH values | Task 14 |

---

### Task 1: Check the film outputs on the GPU, the windows' glass, the index shift

**Model:** sonnet. It is a scripted measurement adapted from `denoise_check.py`'s worker, and the decision rule is fixed below.

**Files:**
- Create: `render-core/tests/test_light_layers.py`
- One-off, not committed: `%LOCALAPPDATA%\Sunroom\compare\plan3-film-<yyyyMMdd-HHmmss>\film_check.py` and its `report.json`

**Interfaces:**
- Produces `report.json`, holding the Step 3 and Step 4 figures, for the coordinator and Task 6.

- [ ] **Step 1: Write the pin test** `test_AC_31_3_direct_diffuse_over_albedo_is_the_lamps_colour` on the CPU.
  - Setup: `fixturegen.make_package(folder, sun=False)` with the point lamp's `color` set to `[1.0, 0.5, 0.25]` in the JSON, built with `engine.build_scene`. Render PATHCPU at 64 spp, 128 × 96, with film outputs RGB, ALBEDO, DIRECT_DIFFUSE and EMISSION.
  - Pixels used: those whose albedo's lowest channel is above 0.05 and whose Y(S) is above 1 % of its 99th percentile.
  - Assert the per-channel median of (S/A)/Y(S/A) is within 3 % of (1, 0.5, 0.25)/Y.
  - Assert mean Y(S) ≤ mean Y(RGB).
  - Assert EMISSION is 0 on those pixels.
- [ ] **Step 2: Run it.** `render-core/.venv/bin/pytest -q render-core/tests/test_light_layers.py`. Expected: PASS, since it pins LuxCore and needs no product code. A FAIL means §5.2's measurement does not hold even on the CPU: stop and report.
- [ ] **Step 3: GPU check** on the Windows renderer installed from main (0.3.0).
  - Copy the packages `example7`, `example7-night` and `tiny-flat-35m2` from `%LOCALAPPDATA%\Sunroom\compare\20261121-215525\<id>\gpu\` into the check folder.
  - `film_check.py` runs under the installed renderer's `python.exe` the way `denoise_check.py --worker` does. It wraps `RenderJob._settings` to add ALBEDO (if absent), DIRECT_DIFFUSE and EMISSION at the next free output numbers. It wraps `_write_preview` and `_write_final` to read them with `film.GetOutputFloat` and to time the reads plus S/A. Standard preset, the packages' 1024 × 768.
  - Report:
    - whether every output is read without a LuxCore error in every preview and the final;
    - the finite and non-zero shares;
    - the median extra seconds per preview, against TH-04/4 from `config/thresholds.json`;
    - `vramPeakMB` with and without the outputs;
    - mean Y(S) ≤ mean Y(RGB) on the final;
    - the median S/A chromaticity on Example7's sunlit floor and inside `compare.LOOK_BOXES["window"]["example7"]`.
- [ ] **Step 4: Glass.** For every package in that run folder, list the materials that have `KHR_materials_transmission` and no base-colour texture.
  - Each is LuxCore `glass` if it has `KHR_materials_volume` (`materials.py:82`), else `archglass`.
  - Expected: all `archglass`.
  - List any `glass` pane. Its sunlight is a caustic outside the white point; that is §5.2's stated assumption, and Task 19 records it.
- [ ] **Step 5: Decision point.** Write `report.json` and a summary of at most 10 lines.
  - The summary names the index shift Task 6 removes: `engine.py:416-420` computes the unlit and sky output numbers from the denoise and unlit flags, and those numbers move once the three outputs are always on.
  - **(a)** All three outputs are read in the previews and the final on PATHOCL and the extra time is within TH-04/4: go on.
  - **(b)** DIRECT_DIFFUSE or ALBEDO is missing, all zero, or over the bar: **stop**. The coordinator asks Suhayb one question with two options:
    - take the §5.2 light-group fallback (daylight group 0, sky marker 1, lamps 2; each group's share of the room's light times its source colour);
    - stop and rethink.

    On the fallback, the coordinator amends Tasks 4 and 6 and commits the plan change before Task 2.
- [ ] **Step 6: Commit** the test with the message `Pin LuxCore's direct-diffuse and albedo outputs: their ratio is the light's colour (AC-31-3)`.

### Task 2: Colour maths: CAT16 adaptation, CIELAB, Oklab, CIEDE2000, colour temperature

**Model:** sonnet. These are standard published formulas, pinned by reference values.

**Files:** Create `render-core/sunroom_render/colorimetry.py` and `render-core/tests/test_colorimetry.py`.

**Interfaces:**
- Produces matrices and constants:
  - `REC709_TO_XYZ` and `XYZ_TO_REC709`: 3 × 3, D65, IEC 61966-2-1.
  - `CAT16`: the rows of evidence CW2, `[[0.401288, 0.650173, -0.051461], [-0.250268, 1.204414, 0.045854], [-0.002079, 0.048952, 0.953127]]`.
  - Rec. 709 (1, 1, 1) is D65.
- Produces `adaptation_matrix(white: np.ndarray, degree: float) -> np.ndarray`:
  - 3 × 3 on linear Rec. 709 column vectors.
  - The chain is Rec. 709 → XYZ → CAT16 cone space, then gains g = degree · cone(D65)/cone(white) + (1 − degree), then back.
  - `white` must have Y = 1; assert it.
- Produces `adapt(rgb: np.ndarray, white: np.ndarray | None, degree: float) -> np.ndarray`:
  - `rgb @ M.T` with negatives set to 0.
  - Returns `rgb` itself when `white` is None or `degree` is 0.
- Produces metrics:
  - `oklab(rgb_linear)`.
  - `xyz_to_lab(xyz)` with a D65 reference white, and `lab_from_rgb(rgb_linear)`.
  - `chroma_hue(lab) -> tuple[C, h_deg]`.
  - `delta_e2000(lab1, lab2)`.
  - `cct(rgb_linear) -> float`: McCamy, from xy.
  - `delta_uv(rgb_a, rgb_b) -> float`: CIE 1960 uv distance.
  - `COLORCHECKER_SRGB8`: 24 × 3 uint8, the X-Rite ColorChecker Classic sRGB values, with the source named in the docstring.

- [ ] **Step 1: Write the failing tests.**
  - `test_AC_31_3_cat16_is_the_identity_at_d65_or_degree_0`: `adaptation_matrix(ones, 0.85)` and `adaptation_matrix(w, 0.0)` for w = (1.3, 1, 0.6)/Y both equal `eye(3)` within 1e-6.
  - `test_AC_31_3_full_adaptation_maps_the_illuminant_to_white`: for w = (1, 0.48, 0.15)/Y (3000 K, evidence CW3), M @ w = (1, 1, 1) within 1e-5 at degree 1.
  - `test_AC_31_3_partial_adaptation_keeps_one_minus_d_of_the_tint`: at 0.85, M @ w = 0.85·(1, 1, 1) + 0.15·w within 1e-5.
  - `test_AC_31_3_adapt_returns_the_input_when_off_and_clips_negatives`.
  - `test_delta_e2000_matches_sharma_wu_dalal`, all within 1e-4 (check against the paper's Table 1):

    | Lab 1 | Lab 2 | ΔE00 |
    | --- | --- | --- |
    | (50, 2.6772, −79.7751) | (50, 0, −82.7485) | 2.0425 |
    | (50, 0, 0) | (50, −1, 2) | 2.3669 |
    | (50, 2.5, 0) | (73, 25, −18) | 27.1492 |

  - `test_oklab_of_white_and_cct_of_d65_and_3000_k`: oklab(1, 1, 1) = (1, 0, 0) within 1e-4. cct(ones) = 6504 ± 10 K. cct of (1, 0.48, 0.15) = 3000 ± 150 K.
- [ ] **Step 2: Run them and see them fail.** `render-core/.venv/bin/pytest -q render-core/tests/test_colorimetry.py` fails because the module is missing.
- [ ] **Step 3: Implement `colorimetry.py`** as the Interfaces say.
- [ ] **Step 4: Run them again.** Same command; all pass.
- [ ] **Step 5: Commit** with the message `Add the colour maths for white balance and the look checks: CAT16, CIELAB, Oklab, CIEDE2000, CCT (AC-31-3, AC-41-3)`.

### Task 3: Curves: AgX, PBR Neutral, the dither

**Model:** sonnet. The constants and anchors are given. The hue-drift limit is measured, not chosen.

**Files:** Modify `render-core/sunroom_render/tone.py` (new functions only; `display` waits for Task 5) and `config/tunables.json` (`checks.hueDriftMax_deg`). Test: `render-core/tests/test_tone.py`.

**Interfaces:**
- Produces the AgX constants:
  - `AGX_INSET = [[0.842479062253094, 0.0784336, 0.0792237451477643], [0.0423282422610123, 0.878468636469772, 0.0791661274605434], [0.0423756549057051, 0.0784336, 0.879142973793104]]`
  - `AGX_OUTSET = np.linalg.inv(AGX_INSET)`
  - `AGX_LOG2_RANGE = (-12.47393, 4.026069)`
- Produces `agx(x: np.ndarray) -> np.ndarray`:
  - Input: (…, 3) linear Rec. 709. Output: display-encoded [0, 1], about γ 2.2. Never sRGB-encode the result again (TM7).
  - Steps: v = INSET·x; v = clip(log2(max(v, 1e-10)), lo, hi); v = (v − lo)/16.5; v = 15.5v⁶ − 40.14v⁵ + 31.96v⁴ − 6.868v³ + 0.4298v² + 0.1191v − 0.00232; out = clip(OUTSET·v, 0, 1).
- Produces `pbr_neutral(x: np.ndarray) -> np.ndarray`:
  - The Khronos formula from the evidence file's "Khronos PBR Neutral": start 0.76, desaturation 0.15.
  - Linear in, linear [0, 1] out. The caller sRGB-encodes it.
- Produces `neutral_matching_ev() -> float`:
  - The EV that puts scene 0.18 grey under PBR Neutral + sRGB on AgX's code for 0.18.
  - Bisection over [−2, 2]. Expect about +0.6 (spec §5.7).
- Produces `DITHER = True`:
  - A module switch, like `GLASS_DIMS_THE_SKY`.
  - Tools may turn it off to measure. The product never does.
- Produces `dither_quantise(codes: np.ndarray, pictures: np.ndarray | None = None) -> np.ndarray`:
  - Input: (H, W, 3) float codes 0–255. Output: uint8.
  - Adds a fixed 64 × 64 tile of triangular noise in (−1, +1) code (`u1 + u2 − 1` from `np.random.default_rng(2026)`), tiled by pixel position.
  - Uses **one value per pixel, shared by its three channels**, so greys stay grey.
  - Scales the noise by `1 − pictures`, the unlit plus sky coverage, so a pixel that is wholly a picture keeps its exact colour (AC-15-3).
  - Then rounds and clips. With `DITHER` False it is today's `(codes + 0.5).astype(uint8)`.

- [ ] **Step 1: Measure the hue drift before writing the limit.**
  - Colours: R, G, B, C, M, Y and orange (1.0, 0.35, 0.05), each scaled to Y = 0.18·2^s, with s from −3 to +5 in half stops, through `agx`.
  - Measure: the Oklab hue of `srgb_decode(agx(x))`, relative to its hue at s = −3. Use only the steps whose Oklab chroma is at least 0.02; the correct fade to white is not drift. Put that floor in the test as a named constant that defines the measure.
  - Set `checks.hueDriftMax_deg` to the largest drift, rounded up to the next 5°. Write the seven figures in the report for Task 19's decisions row.
  - If C, M, Y or orange drifts more than 20° (the evidence suggests 15–20°), tell the coordinator: it is a CW8/TM4 risk for the verdict round. Pin the measured limit anyway.
  - If Blender 4.x is on the PC, note how far the TM5 ramp's codes are from Blender's AgX, for information only. Otherwise skip it.
- [ ] **Step 2: Write the failing tests.**
  - `test_AC_31_4_agx_outset_matches_the_evidence`: OUTSET within 1e-9 of the evidence's matrix.
  - `test_AC_31_4_tm7_mid_grey_reads_127_once_encoded`: `agx(0.18 grey)·255` = 127 ± 1, and `srgb_encode` of that is at least 180, which makes a double encode detectable. The docstring says the output is about γ 2.2, not the piecewise sRGB curve.
  - `test_AC_31_4_tm5_tm6_grey_ramp_follows_the_agx_anchors`, each ± 2 codes:

    | Stops from 0.18 | −8 | −6 | −4 | −2 | 0 | +2 | +4 | +6 |
    | --- | --- | --- | --- | --- | --- | --- | --- | --- |
    | Code | 3 | 9 | 27 | 68 | 127 | 188 | 232 | 251 |

    Also 16.3 must reach at least 254.5. These are evidence TM5's anchors. A miss of more than 2 codes means the recipe is wrong: stop and report.
  - `test_AC_31_4_tm2_greys_stay_grey`: 256 greys from 1e-4 to 100 through `agx` and `dither_quantise` give max(|R−G|, |G−B|) ≤ 2 codes.
  - `test_AC_31_4_tm4_cw8_hue_drift_stays_within_the_limit`: the Step 1 measure ≤ `checks.hueDriftMax_deg`.
  - `test_AC_31_4_cw8_orange_goes_pale_not_yellow`: across the sweep each channel never falls and R ≥ G ≥ B at every step. Plain clipping gives (255, 255, 106) at +4.
  - `test_AC_31_4_pbr_neutral_anchors`:
    - 0.18 grey → 105 ± 1 after sRGB.
    - A colour with every channel in 0.08–0.76 comes out as itself − 0.04.
    - 1.44 grey → 248 ± 1.
  - `test_AC_31_4_neutral_matching_ev_matches_agx_mid_grey`: the EV is within 0.4–0.8 and the two codes agree within 0.5.
  - `test_AC_31_4_iq7_the_dither_is_present_unbiased_and_deterministic`:
    - A flat field at 100.3 averages 100.3 ± 0.05 and uses only 99, 100 and 101.
    - Two calls give the same bytes.
    - `pictures` = 1 gives exactly `round(codes)`.
    - `DITHER` False gives plain rounding.
- [ ] **Step 3: Run them and see them fail.** `render-core/.venv/bin/pytest -q render-core/tests/test_tone.py -k AC_31_4` fails because the names are undefined.
- [ ] **Step 4: Implement** the functions in `tone.py`.
- [ ] **Step 5: Run again.** The same command passes. Then run the ExportConfigTest of the Global Constraints.
- [ ] **Step 6: Commit** with the message `Add AgX, PBR Neutral and a deterministic dither to the tone step (AC-31-4)`.

### Task 4: The white point and the incident meter

**Model:** opus. The design review found a real bug in this estimator. Masks, weights and floors all have to be right together.

**Files:** Create `render-core/sunroom_render/white_point.py` and `render-core/tests/test_white_point.py`. Modify `config/tunables.json` (`tone.whiteBalanceDegree` 0.85, `tone.albedoFloor` 0.05, `tone.directLightFloor` 0.001, `tone.meterMinShare` 0.01). Add one row to `docs/decisions.md`.

**Interfaces:**
- Consumes: `colorimetry.adapt` (Task 2), `tone.luminance`, and `tone.luminanceFloor` from the tunables.
- Produces `GREY_CARD = 0.18`: the reflectance the meter is calibrated to.
- Produces `@dataclass(frozen=True) class Metering`:
  - `white: np.ndarray | None`: shape (3,), linear Rec. 709, Y = 1, unadapted.
  - `luminance: float | None`: the meter reading in grey-card units.
  - `pixels: int`.
- Produces `light_mask(direct, albedo, emission, sky_mask, unlit_mask, tunables) -> np.ndarray`: (H, W) booleans. A pixel is kept when:
  - S and A are finite;
  - its sky coverage is below 0.5 and its unlit coverage is below 0.5, for whichever masks are given;
  - every EMISSION channel is exactly 0 (no lamp face);
  - its albedo's lowest channel is above `tone.albedoFloor`.
- Produces `estimate_white(direct, albedo, mask, tunables) -> np.ndarray | None`:
  - Returns None when the mask holds less than `tone.meterMinShare` of the image's pixels, or when the weights sum to 0.
  - The algorithm:

    ```python
    s, a = direct[mask], albedo[mask]
    e = s / a                                # the direct light's colour at each pixel: the surface's colour divided out
    ye = e @ REC709
    finite = np.isfinite(ye)
    lit = finite & (ye > tunables["tone"]["directLightFloor"] * np.percentile(ye[finite], 99))
    w = (a[lit] @ REC709) * np.sqrt(ye[lit])  # sub-linear in the light: a sun patch counts more but cannot decide alone
    c = (w[:, None] * e[lit] / ye[lit, None]).sum(axis=0) / w.sum()   # mean chromaticity, never ΣS / ΣA
    return (c / (c @ REC709)).astype(np.float32)
    ```

- Produces `meter(direct, albedo, emission, radiance, sky_mask, unlit_mask, tunables) -> Metering`:
  - Takes `mask = light_mask(...)` and `white = estimate_white(...)`.
  - When the mask holds at least `tone.meterMinShare` of the image, `luminance` = GREY_CARD × exp(mean(log(max(Y(adapt(radiance, white, D))/Y(albedo), luminanceFloor)))) over the mask, where D = `tone.whiteBalanceDegree`. Otherwise it is None.
- **Decision** (the decisions row): the meter reads in grey-card units.
  - Read literally, §5.3 (L̄ = log-average of Y(radiance)/Y(albedo), key 0.18) puts an albedo-1 surface at mid-grey and an 18 % card 2.5 stops under it. §5.3 itself says the card reads mid-grey.
  - The factor GREY_CARD restores that. L_ref uses the same units (Task 14).
  - §5.2's optional grey-card pixel preference is not built; the fix round may add it.

- [ ] **Step 1: Write the failing tests.** All use synthetic 64 × 64 arrays.
  - `test_AC_31_3_a_closed_green_room_under_white_light_keeps_w_neutral`: A = (0.1, 0.5, 0.1) everywhere and S = A × 3 × a shading ramp from 0.05 to 1. W is (1, 1, 1) within 1e-3.
  - `test_AC_31_3_a_warm_wood_floor_under_white_light_keeps_w_neutral`: A = (0.4, 0.25, 0.12). W is neutral within 1e-3.
  - `test_AC_31_3_a_sunlit_white_floor_beside_a_shaded_green_wall_keeps_w_neutral`:
    - 10 % of pixels have A = 0.8 grey and S = A × 1000; 90 % have A = (0.1, 0.5, 0.1) and S = A × 5.
    - W is neutral within 1e-3.
    - ΣS/ΣA normalised to Y = 1 is off by more than 0.05 in some channel. That shows the test tells the review's bug apart.
  - `test_AC_31_3_swapping_wall_colours_under_two_lights_leaves_w_unchanged`:
    - Region 1 is lit by (1, 0.6, 0.3), region 2 by (0.8, 0.9, 1.0).
    - The walls are red and blue with equal Y(A). Swapping them leaves W the same within 1e-6.
    - With both lights white, W is neutral.
  - `test_AC_31_3_a_known_illuminant_is_measured_and_adapts_to_the_d_remainder`:
    - Everything is lit by (1, 0.48, 0.15). W equals that over Y within 1e-4.
    - `adapt(white surface, W, 0.85)` = Y·(0.85·(1, 1, 1) + 0.15·W) within 1e-4.
  - `test_AC_31_3_sky_unlit_lamp_faces_and_dark_albedos_do_not_count`: a magenta S at pixels with sky_mask 1, unlit_mask 1, EMISSION > 0, or an albedo minimum of 0.01 leaves W unchanged.
  - `test_AC_31_3_non_finite_layers_are_left_out` (Review Focus 2): NaN or inf in S or A at 10 % of the pixels gives a finite W, equal to the result without those pixels.
  - `test_AC_31_3_nothing_to_measure_gives_no_white_point_and_no_reading` (Review Focus 1):
    - Inputs: all pixels sky-seen, or all albedos below the floor, or all zeros (a blank job).
    - Expected: `white` and `luminance` both None, and no numpy warning (`np.errstate`).
  - `test_AC_31_3_a_room_lit_only_by_a_red_lamp_stays_red_and_finite` (Review Focus 3):
    - The light is (1, 0.05, 0.02). W matches it.
    - After `adapt` at 0.85, a white wall has R/G ≥ 1.5, and every value is finite and ≥ 0.
  - `test_AC_31_1_the_meter_reads_the_light_not_the_surfaces`:
    - The same light E on a white room (A = 0.8) and on a dark wood room (A = (0.25, 0.15, 0.08)), with radiance = A·E.
    - The two readings are equal within 1e-5 relative, and both equal GREY_CARD·Y(E).
    - `tone.log_average_luminance` of the two differs by more than 3×.
  - `test_AC_31_1_the_meter_reads_the_white_balanced_light`: under (1, 0.48, 0.15)·E, the reading = GREY_CARD · logavg(Y(adapt(radiance, W, D))/Y(A)).
- [ ] **Step 2: Run them and see them fail.** `render-core/.venv/bin/pytest -q render-core/tests/test_white_point.py` fails because the module is missing.
- [ ] **Step 3: Implement** the module, and add the decisions row.
- [ ] **Step 4: Run again.** The same command passes. Then run the ExportConfigTest.
- [ ] **Step 5: Commit** with the message `Measure the white point from direct light over albedo and meter the incident light in grey-card units (AC-31-3, AC-31-1)`.

### Task 5: `display()`: white balance, incident exposure, AgX, put-back, dither; `final.npz` records

**Model:** opus. Every image passes through here. The sky take-out under white balance, the old-file guarantee and the deliberate test churn all need cross-cutting care.

**Files:**
- Modify: `render-core/sunroom_render/tone.py`, `render-core/sunroom_render/linear_image.py`, `config/tunables.json` (`tone.key` 0.18).
- Tests: `test_tone.py`, `test_linear_image.py`, `test_engine.py` (`test_a_plan2_npz_still_retones`), `test_scene_loader.py` (`composite_expected`).

**Interfaces:**
- Consumes: `colorimetry.adapt` (Task 2); `agx`, `pbr_neutral` and `dither_quantise` (Task 3); the meter's units (Task 4).
- Produces `LinearImage` fields, all defaulting to None:
  - `white_point: np.ndarray | None`: (3,), unadapted, Y = 1.
  - `metered_luminance: float | None`.
  - `tone_record: dict | None`.

  In `final.npz` these are `white_point` (3,) float32, `metered_luminance` as 0-d float64, and `tone_record` as a 0-d unicode array holding JSON (no pickle). Each is left out when None and loads as None. Files from 0.2.0 and 0.3.0 load unchanged.
- Produces `PRODUCT_CURVE = "agx"` and `CURVES = ("agx", "neutral")`.
- Produces `exposure_for(average: float, tunables: dict) -> float`: today's formula with the average given; a NaN average counts as L_ref. `auto_ev(radiance, tunables, exclude)` stays, as `exposure_for` of the reflected log-average: older files and the frozen "GPU today" block use it.
- Produces `display(image, exposure_ev, tunables, *, curve: str | None = None) -> tuple[np.ndarray, float]`.

  For `auto`, the order of the Global Constraints:
  - D = `tone.whiteBalanceDegree` when `image.white_point` is set, else 0.
  - The average is `image.metered_luminance` when set, else the reflected log-average of the adapted radiance over `left_out(image)`.
  - The curve is `agx` (no sRGB encode) or `neutral` (`srgb_encode(pbr_neutral(·))`), defaulting to `PRODUCT_CURVE`.
  - The dither is `dither_quantise(codes, pictures=unlit + sky coverage)`.

  `filmic` and `linear` tone as today, with no white balance and no meter, then the same dither. An unknown `curve` raises ValueError.
- Produces `record(image, auto_ev, exposure_ev, tunables, curve=None) -> dict` with the keys `curve`, `key`, `adaptation`, `referenceLuminance`, `whiteBalanceDegree`, `meteredLuminance`, `meter` ("incident" or "reflected"), `whitePoint` (list or None), `autoEV` and `exposureEV`.

- [ ] **Step 1: Write the failing tests.**
  - `test_AC_31_4_auto_is_white_balance_exposure_agx_then_dither`: a 16 × 16 image with W = (1.2, 1.0, 0.7)/Y and a meter value set. `display` equals `dither_quantise(agx(adapt(radiance, W, D)·2^(exposure_for(m) + ev))·255, None)` byte for byte.
  - `test_AC_31_3_without_a_white_point_auto_tones_unbalanced`: W None tones the same as W = (1, 1, 1).
  - `test_AC_12_3_a_partly_covered_frame_pixel_tones_like_its_balanced_background` (§5.2's test):
    - Sky coverage 0.4, radiance = 0.6·b + S, and W not neutral.
    - The code equals 0.6·AgX-code(adapt(b)) + 0.4·sky_colour·255 within 1 code.
    - Taking the unadapted S out would miss by at least 3 codes; assert that the chosen values make this true.
  - `test_AC_31_3_sky_and_unlit_pictures_are_not_white_balanced`: at coverage 1 and under a non-neutral W, the codes are exactly `round(sRGB(colour)·255)`.
  - `test_AC_31_1_an_18_percent_card_at_the_reference_light_reads_mid_grey`:
    - A card of albedo 0.18 under light E, with the meter set to GREY_CARD·Y(E) and `referenceLuminance` set to the same value.
    - The card reads 127 ± 1 at adaptations 0, 0.5 and 1.
  - `test_AC_31_1_white_paint_reads_lighter_than_dark_wood_under_the_same_light`: Task 4's two rooms, metered by `white_point.meter`. The white room's mean display luminance is at least 2× the wood room's.
  - `test_AC_31_4_the_curve_keyword_tones_auto_with_pbr_neutral`.
  - `test_AC_31_4_cw7_colour_chart_is_reported` (spec §5.6): the 24 `COLORCHECKER_SRGB8` patches, linearised, through `display` at scale 1 (meter and `referenceLuminance` both equal to `key`), once with AgX and once with Neutral. Every ΔE2000 is finite and Neutral's mean is below AgX's, since AgX desaturates by design. Both are printed; there is no pass mark.
  - `test_filmic_and_linear_ignore_the_white_point_and_the_meter`.
  - In `test_linear_image.py`: `test_AC_31_3_white_point_metered_luminance_and_tone_record_round_trip` and `test_files_of_0_2_0_and_0_3_0_load_without_them`.
- [ ] **Step 2: Change these tests on purpose**, each with a comment that says why:
  - `test_display_returns_the_auto_ev_only_for_auto`: `auto` is now the AgX path.
  - `test_AC_31_1_highlights_are_not_clipped_flat`: a grey ramp from 0.1 to 30 × key must rise strictly in patch means and stay below 255.
  - `test_AC_31_1_night_is_darker_but_adapts_partly`: now goes through `exposure_for`.
  - `test_a_plan2_npz_still_retones`: new digests. Since 0.4.0, `auto` is AgX and a file without W is toned at D = 0 with the reflected meter. The test still proves that an older file re-tones, reproducibly.
  - `test_scene_loader.composite_expected`: the oracle uses `tone.agx` with no second encode, then `dither_quantise` with the window's coverage.

  The AC-15-3 and AC-12-3 tests pass unchanged. Where the dither reaches a partly covered pixel, a tolerance of 1 code is allowed; the commit says which tests got it.
- [ ] **Step 3: Run them and see them fail.** `render-core/.venv/bin/pytest -q render-core/tests/test_tone.py render-core/tests/test_linear_image.py` fails.
- [ ] **Step 4: Implement** the changes. Then run `render-core/.venv/bin/pytest -q render-core/tests` and the ExportConfigTest; both must pass.
  - If a noise test (`paneNoiseMax`, `gridPeakMax`) fails because of the dither, measure it with `tone.DITHER` off and on, report the figures, and leave the dither on. Task 14 re-baselines.
- [ ] **Step 5: Commit** with the message `Tone auto images with white balance, the incident meter and AgX, dithered once to 8 bits (AC-31-3, AC-31-4, AC-31-1, AC-12-3)`.

### Task 6: The engine: three film outputs always, the meter per preview and final, the record

**Model:** sonnet. This is wiring to fixed interfaces, and one numbering helper removes the index shift.

**Files:**
- Modify: `render-core/sunroom_render/engine.py`, `render-core/sunroom_render/sky_layers.py` (`sky_film_outputs` no longer adds EMISSION; `read_sky_layers(film, view, emission=None)`), and `config/tunables.json` (`checks.whitePointPreviewFinalDeltaUvMax` 0.003, `checks.neutralWhiteDeltaUvMax` 0.005).
- Tests: `test_engine.py`, `test_sky_layers.py`, `test_scene_loader.py`.

**Interfaces:**
- Consumes: `white_point.meter`, the new `LinearImage` fields and `tone.record` (Tasks 4–5).
- Produces `film_outputs(folder: Path, denoise: bool, unlit: bool, sky: bool) -> dict[str, object]`:
  - The one place that numbers film outputs, 0 to n−1, in this order: RGB_IMAGEPIPELINE (PREVIEW), RGB, ALBEDO, DIRECT_DIFFUSE, EMISSION, then AVG_SHADING_NORMAL (when denoising), the unlit pair (`unlit_film_outputs`), and the sky's RADIANCE_GROUP (`sky_film_outputs`).
  - `_settings` uses it.
- Produces `read_light_layers(film) -> tuple[np.ndarray, np.ndarray, np.ndarray]`: direct, albedo and emission as float32, top row first.
- Every preview and the final of an `auto` job call `white_point.meter(...)`:
  - The light layers are the raw outputs, never denoised; the final's radiance is the one being toned.
  - The meter's result goes into `LinearImage.white_point` and `metered_luminance`.
  - `_write_toned` sets `tone_record` before it saves `final.npz`.
  - A job whose tonemap is not `auto` skips the reads and the meter.
- Produces `done.exposure` with two more fields: `whitePoint` ([r, g, b] or null) and `meter` ("incident" or "reflected").
- An `auto` job whose meter finds nothing adds this note once: `white balance off: nothing in view to measure the light on`.

- [ ] **Step 1: Write the failing tests.**
  - `test_AC_31_3_film_outputs_are_numbered_once_each_whatever_the_flags`: for all 8 combinations of the flags, the numbers run 0 to n−1 without gaps, each output type appears once, and ALBEDO, DIRECT_DIFFUSE and EMISSION are always there.
  - `test_AC_31_3_a_day_job_records_a_warm_measured_white_point`, on the CPU fixture by day:
    - W in `final.npz` has Y = 1 and r/g > 1. LuxCore's turbidity-6 sun is warm (diagnosis: r/g 1.335 at 42.9°).
    - `tone_record.meter` is "incident".
    - `done.exposure.whitePoint` equals the npz's W.
  - `test_AC_31_3_a_night_job_under_a_white_lamp_measures_white`: Δuv(W, D65) ≤ `checks.neutralWhiteDeltaUvMax`.
  - `test_AC_31_3_the_last_preview_and_the_final_agree_on_the_white_point` (Review Focus 5): monkeypatch `tone.display` to capture each image's W. The last preview's W and the final's are within `checks.whitePointPreviewFinalDeltaUvMax` Δuv.
  - `test_AC_31_3_a_job_stopped_before_it_rendered_tones_black_without_a_white_point` (Review Focus 2): on the `_write_blank` path, W in the npz is None, `meter` is "reflected", `final.png` is black and nothing raises.
  - `test_AC_31_3_nothing_to_meter_says_so_and_tones_unbalanced` (Review Focus 1): with `white_point.meter` monkeypatched to find nothing, the note appears, W is None and the image is not black.
  - `test_AC_31_3_white_balance_and_the_meter_cost_a_1024_x_768_preview_little`, built like `test_AC_12_3_the_sky_layers_cost_a_1024_x_768_preview_little`:
    - Film: a real 1024 × 768 CPU film with `film_outputs(...)`.
    - The extra time is the best of 3 of (`read_light_layers` + `meter` + `display` auto) minus `display` filmic on the same radiance.
    - Assert the extra time ≤ TH-04/4.
- [ ] **Step 2: Make the existing tests fit.**
  - `test_final_png_is_the_toned_final_npz` must still pass for all three tonemaps.
  - `composite_expected` adapts the background with the npz's `white_point`.
  - The sky and unlit engine tests must pass.
- [ ] **Step 3: Run them and see them fail.** `render-core/.venv/bin/pytest -q render-core/tests/test_engine.py -k AC_31_3` fails.
- [ ] **Step 4: Implement** the changes. Then run `render-core/.venv/bin/pytest -q render-core/tests` and the ExportConfigTest; both must pass.
- [ ] **Step 5: Commit** with the message `Read albedo, direct diffuse and emission on every job and meter each preview and the final (AC-31-3, AC-31-1)`.

### Task 7: Re-tone, `--measure`, sRGB-tagged PNGs, renderer 0.4.0

**Model:** sonnet.

**Files:**
- Modify: `render-core/sunroom_render/engine.py` (`RenderRequest.measure`, `measure.npz`, `_save_png`), `render-core/sunroom_render/__main__.py` (`--measure`), `render-core/sunroom_render/__init__.py` and `render-core/pyproject.toml` (0.4.0).
- Tests: `test_engine.py`, `test_protocol.py` (`RENDERER_VERSION = "0.4.0"`).

**Interfaces:**
- Produces `RenderRequest(package, device=None, preset=None, denoise=None, measure=False)`:
  - With `measure`, the job also writes `measure.npz` beside `final.npz`.
  - It holds `direct`, `albedo` and `emission`: (H, W, 3) float32, top row first, the raw film's. It is uncompressed, with no pickle.
  - CLI: `render JSON ... [--measure]`. The protocol path never writes it. Only tools use it (Task 8).
- `_save_png` writes an sRGB chunk with rendering intent 0 in both `final.png` and `preview.png`.
- `retone`'s code does not change: `display` reads the stored W with the installed `tone.whiteBalanceDegree`, and the stored `metered_luminance` with the installed key, adaptation and L_ref.
- **Why the version moves here, not at the end:** Tasks 13–16 install the branch renderer on Windows. It must say 0.4.0 in `hello` and in its logs from the first install, so no run folder holds a renderer that calls itself 0.3.0 but behaves as 0.4.0.

- [ ] **Step 1: Write the tests.**
  - `test_AC_31_2_a_retone_at_the_same_exposure_reproduces_final_png` (Review Focus 4):
    - A CPU day job, then `engine.retone(folder, its exposure)`: the `final.png` pixels are identical.
    - A 0.3.0-style npz with sky layers and no W, re-toned twice: identical both times, toned at D = 0 with the reflected meter.
  - `test_AC_31_3_a_retone_uses_the_stored_white_point_with_the_installed_degree`: a Config with `whiteBalanceDegree` 0 gives the npz toned unbalanced; with 0.85 it gives `final.png`.
  - `test_UC_41_measure_writes_the_three_layers_only_when_asked`: run the CLI with and without `--measure`.
  - `test_AC_31_4_pngs_carry_the_srgb_chunk`: `Image.open(final.png).info["srgb"] == 0`, and the same for `preview.png`.
  - `test_retone_at_1024_x_768_within_th35` keeps passing.
- [ ] **Step 2: Run them.** `render-core/.venv/bin/pytest -q render-core/tests/test_engine.py -k "retone or measure or srgb"` fails until `--measure` and the chunk exist. The two re-tone pins may already pass after Tasks 5–6; if they fail, fix the code, not the test.
- [ ] **Step 3: Implement** the changes and bump the version.
- [ ] **Step 4: Run** `render-core/.venv/bin/pytest -q render-core/tests`; all pass.
- [ ] **Step 5: Commit twice.**
  - `Write the measure layers on request and tag PNGs as sRGB (UC-41, AC-31-4)`
  - `Renderer 0.4.0: white balance, incident exposure, AgX (AC-31-3, AC-31-4)`

### Task 8: The look summary: pass marks from config and the new checks

**Model:** sonnet.

**Files:** Modify `plugin/tools/compare.py`, `plugin/tools/test_compare.py` and `config/tunables.json`.

New `checks` in `config/tunables.json`:

| Check | Value |
| --- | --- |
| `nightOverDayMin` | 0.35 |
| `nightOverDayMax` | 0.70 |
| `windowClipMax` | 0.01 |
| `blackPercentileMin` | 2 |
| `blackPercentileMax` | 25 |
| `flatWhiteMax` | 0.001 |
| `neutralChromaSlack` | 0.10 |

The EX1 and white-wall bars come in Task 14.

**Interfaces:**
- Consumes: the `final.npz` fields and `tone_record` (Task 5), `measure.npz` (Task 7), `white_point.light_mask` and `estimate_white` (Task 4), and `colorimetry` (Task 2).
- Produces `renderer_command(renderer: str, scene: str, preset: str) -> list[str]`, which includes `--measure`. `render_on_windows` uses it.
- `look_summary(run, tunables, no_sky=None) -> dict` drops `a`: band (a) is removed by spec §5.3. Both engines' `meanDisplayLuminance` stays as a comparison figure.
- New figures per case:

  | Key | What it is | Bar |
  | --- | --- | --- |
  | `whitePoint` | {`rgb`, `cct_K`, `sensitivity`: {`maxDeltaUv`, `cctRange_K`}}; the sensitivity re-estimates W from `measure.npz` on the left, right, top and bottom half frames | none |
  | `ex1` | {`cardAfterExposure`: meteredLuminance × 2^autoEV, `stops`: log2 of that over 0.18} | Task 14 |
  | `whiteWall` | mean display code of the pixels whose albedo's lowest channel is ≥ 0.6 and max/min ≤ 1.1, outside the TM6 masks; null under 500 pixels | Task 14 |
  | `tm5` | 1st percentile of the display luma | `blackPercentileMin` to `blackPercentileMax` |
  | `tm6` | share of pixels with every channel ≥ 254 outside three masks: lamp faces (EMISSION > 0), sun patches (Y(direct) > 8 × its median over the light mask) and windows (`sky_mask` > 0) | ≤ `flatWhiteMax` |
  | `cw1` | day cases only: CIELAB C*ab of the mean display colour of daylit (Y(direct) ≥ median), neutral-albedo (as for `whiteWall`, Y(A) ≥ 0.3) pixels at the shipped D, over the same at D = 0 | ≤ (1 − D) + `neutralChromaSlack` |

  The region constants (0.6, 1.1, 500, 8, 0.3) define the measures. They are named constants in `compare.py`, as the grain measure's are.
- New figures once per run:
  - `colourChart`: {`agx`, `neutral`}: {`meanDeltaE`, `maxDeltaE`}, the 24 ColorChecker patches through `display` at scale 1. Reported with no pass mark.
  - `referenceLuminance.median`: the median `meteredLuminance` of `GOLDEN_DAY_CASES`. A case metered "reflected" is named in `notes` and left out.
- `checks` holds {name: {`value`, `bar`, `pass`}} for:
  - `b:<night>`: within `nightOverDayMin` to `nightOverDayMax`;
  - `c:<case>`: ≤ `windowClipMax`;
  - `tm5:<case>`, `tm6:<case>` and `cw1:<case>`: as in the table;
  - `ex1:<day case>`: |stops| ≤ `checks.dayCardStopsMax`;
  - `whiteWall:<case>`: within `checks.whiteWallMin` to `checks.whiteWallMax`.

  These last two have a null bar while their keys are missing from config; Task 14 adds the keys.
- Produces `white_point_sensitivity(direct, albedo, mask, tunables) -> dict`, giving {`maxDeltaUv`, `cctRange_K`} over the four half frames. Task 12 uses it too.
- `failed` lists the names whose `pass` is false. `--summary` exits 1 when `failed` is not empty.

- [ ] **Step 1: Write the failing tests.** They use synthetic run folders. Add a helper `write_case(run, id, radiance, white_point, metered, auto_ev, sun, layers)`.
  - `test_AC_31_1_band_b_is_marked_against_config`: a night/day ratio of 0.30 fails and 0.50 passes; the bars equal `checks.nightOverDay*`.
  - `test_AC_31_1_band_c_is_marked_against_config`.
  - `test_AC_31_1_band_a_is_gone`: no `a` key, and no check compares GPU with SunFlow.
  - `test_AC_41_3_ex1_is_the_grey_card_reading_after_exposure`: meter 50 and autoEV −8 give a card value of 50·2⁻⁸, and stops = log2(that/0.18).
  - `test_AC_41_3_tm5_is_the_first_percentile_of_display_luma`.
  - `test_AC_41_3_tm6_counts_flat_white_outside_lamps_sun_patches_and_windows`.
  - `test_AC_41_3_cw1_bar_is_one_minus_d_plus_the_slack`.
  - `test_AC_41_3_the_white_point_its_temperature_and_its_sensitivity`: two halves under different light colours give `maxDeltaUv` > 0.01; uniform light gives < 1e-6.
  - `test_AC_41_3_the_white_wall_value_is_the_mean_code_of_neutral_bright_albedo`.
  - `test_AC_41_3_the_colour_chart_is_reported_without_a_pass_mark`.
  - `test_AC_41_3_ex1_and_white_wall_get_bars_once_config_has_them`.
  - `test_AC_41_3_a_failed_mark_makes_summary_exit_1`.
  - `test_UC_41_the_renderer_is_asked_for_the_measure_layers`.
  - Update `test_AC_31_1_AC_12_3_the_look_summary_computes_the_tone_sky_and_night_figures`: no `a`, and L_ref is the median of the metered luminances.
- [ ] **Step 2: Run them and see them fail.** `render-core/.venv/bin/pytest -q plugin/tools/test_compare.py` fails.
- [ ] **Step 3: Implement** the changes.
- [ ] **Step 4: Run again.** The same command passes. Then run the ExportConfigTest.
- [ ] **Step 5: Commit** with the message `Mark the look summary's checks against config and add EX1, TM5, TM6, CW1 and the white point (AC-41-3, AC-31-1)`.

### Task 9: YafaRay as a comparison column

**Model:** sonnet.

**Files:**
- Create: `plugin/src/windowsTest/java/sh3dgpu/compare/ReferenceRenderer.java`, replacing `SunflowReference.java`, and `ReferenceRendererWinTest.java`.
- Modify: `ComparisonWinTest.java`, `plugin/tools/windows_test.sh`, `plugin/tools/compare.py`, `plugin/tools/test_compare.py`.

**Interfaces:**
- Produces `enum ReferenceRenderer.Engine`:
  - `SUNFLOW("com.eteks.sweethome3d.j3d.PhotoRenderer", "sunflow")`
  - `YAFARAY("com.eteks.sweethome3d.j3d.YafarayRenderer", "yafaray")`
- Produces `static void render(Engine engine, Home clone, int width, int height, Path png) throws IOException`:
  - Quality HIGH, a new renderer for each image, the PNG written through a temporary file.
  - A silent fallback is detected by class name, as `bench/BenchRender.java:57-60` does, and throws `IllegalStateException("<engine> is unavailable: SH3D fell back to <class>")`.
- Cache: `<sunroom.compare>\<engine folder>\<referenceName>.png` and `.json`. SunFlow's names do not change, so its cache stays valid.
- `case.json` gains `yafarayPng` (a Windows path or null) and `yafarayNote` (null, or the exception's class and message). A YafaRay failure never fails the case.
- `windows_test.sh`:
  - `-Djava.library.path=<SH3D>\lib\java3d-1.6;<SH3D>\lib\yafaray`.
  - Raise `-Xmx` from 2048m. Start at 6144m (bench ran 8 g; peak 1.6 GB at 1024 px), keep the smallest value that renders every case, and record it.
- `compare.py`:
  - `Case` reads `yafarayPng`. It is optional: in an old `case.json` it counts as null.
  - `compare_case` copies the image to `<run>\<id>\yafaray.png`, or adds the note `YafaRay: not available (<yafarayNote>)`.

- [ ] **Step 1: Write the failing tests.**
  - The Windows test `UC_41_yafarayRendersAComparisonHomeOrSaysWhyNot`: Example7 at its 1024 × 768 shape gives either a non-black PNG under `yafaray\` or a note that names the reason. The class-name check is exercised.
  - `test_UC_41_compare_case_copies_the_yafaray_reference_or_notes_why_not`: both branches.
- [ ] **Step 2: Run `render-core/.venv/bin/pytest -q plugin/tools/test_compare.py -k yafaray` and see it fail.**
- [ ] **Step 3: Implement** the changes. `ComparisonWinTest` renders both references.
- [ ] **Step 4: Check.**
  - `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew build`: BUILD SUCCESSFUL.
  - `plugin/tools/windows_test.sh --select ReferenceRendererWinTest --timeout 1800`: exit 0.
  - The pytest command of Step 2 passes.
- [ ] **Step 5: Commit** with the message `Render a YafaRay reference beside SunFlow's for comparison, never failing a case (UC-41, AC-41-2)`.

### Task 10: Two new comparison cases: low sun and dusk with the lamps on

**Model:** sonnet.

**Files:** Modify `plugin/src/windowsTest/java/sh3dgpu/compare/ComparisonCases.java`, `ComparisonWinTest.java` and `ComparisonCasesWinTest.java`.

**Interfaces:**
- Produces two new variants, both clones of Example7 (the cheapest SunFlow reference):

  | Variant | Case | Sun | Lights |
  | --- | --- | --- | --- |
  | `LOW_SUN = "lowsun"` | `example7-low-sun` | `LOW_SUN_ELEVATION_DEG` = 15 | as saved |
  | `DUSK = "dusk"` | `example7-dusk` | `DUSK_ELEVATION_DEG` = 4 | ceiling light on, and the home's lamps (SH3D lamps always shine) |

  The cases come after `modern-flat-night-ceiling-off`, which makes eleven cases with rent-A9. The `Case` constructor accepts the four variant words. `referenceName` uses the variant word.
- Produces `static long timeForElevation(Home clone, double elevationDeg)`:
  - Returns the camera time, as SH3D stores it, on the camera's own date, after solar noon, at which the sun first drops to `elevationDeg`.
  - It steps one minute at a time with `Compass.getSunElevation`, after the same time-zone conversion as `SunSky` (`Camera.convertTimeToTimeZone`, PR:523).
  - `Case.applyTo` sets this time.
- `ComparisonWinTest` asserts that the low-sun and dusk packages export `environment.sun.enabled` true, with `elevation_deg` within 1° of the target.
- The lists in `compare.py` do not change: the bands and the L_ref median keep their own case lists (spec §5.6).

- [ ] **Step 1: Write the failing tests** in `ComparisonCasesWinTest`:
  - `UC_41_lowSunAndDuskAreExample7VariantsAfterTheOthers`;
  - `UC_41_theLowSunCaseSetsTheSunTo15Degrees`: within ±1°, with the home file untouched;
  - `UC_41_theDuskCaseSetsTheSunTo4DegreesWithTheCeilingLightOn`: within ±1°, sin(elevation) > TH-11, ceiling 0xD0D0D0.
- [ ] **Step 2: Run `plugin/tools/windows_test.sh --select ComparisonCasesWinTest` and see it fail.**
- [ ] **Step 3: Implement** the changes.
- [ ] **Step 4: Run it again.** Exit 0. Then run `./gradlew build`: BUILD SUCCESSFUL.
- [ ] **Step 5: Commit** with the message `Add Example7 at a 15° sun and at dusk with the lamps on as comparison cases (UC-41, AC-31-3)`.

### Task 11: The page tool, part 1: tone columns, crops, the curve round's pairs

**Model:** sonnet.

**Files:** Create `plugin/tools/look_pages.py`, `plugin/tools/test_look_pages.py` and `plugin/tools/look_crops.json`.

**Interfaces:**
- Consumes: `tone.display`, `tone.auto_ev`, `tone.left_out`, `tone.neutral_matching_ev`, `LinearImage` and `compare.matched_ev`. Also a compare run folder: `<run>\<id>\gpu\final.npz`, `sunflow.png` and `yafaray.png`.
- Start from the nearest builder that exists: `%LOCALAPPDATA%\Sunroom\compare\plan3-ab-20261121-215941\scripts\b_pages.py` and `b_common.py`, read only. Reuse their toggle, full-size click and Win+R layout.
- Produces `TODAY_TONE = {"key": 0.1275, "adaptation": 0.82, "referenceLuminance": 208.13, "luminanceFloor": 0.0001}`: today's tone block, frozen here because it leaves `config/tunables.json`.
- Produces the tone columns:
  - `today_image(image, tunables) -> np.ndarray`: `tone.display(replace(image, tonemap="filmic"), tone.auto_ev(image.radiance, {"tone": TODAY_TONE}, tone.left_out(image)), tunables)[0]`. Unbalanced and reflected, as GPU Photo 0.3.0 made it, but dithered.
  - `new_image(image, tunables)`: `auto` as shipped.
  - `neutral_image(image, tunables, matched: bool)`: curve `neutral`, plus `neutral_matching_ev()` when matched.
  - `unbalanced_image(image, tunables)`: `auto` at `whiteBalanceDegree` 0, for CW5 and LuxCore's sun colour.
  - `matched_image(image, tunables, column: str, ev: float)`: the column with its automatic EV replaced by `ev`. For the toggle, `ev` is `compare.matched_ev` against SunFlow's mean, for comparison only.
- Produces `crop(rgb8, box, scale=2) -> np.ndarray`: nearest-neighbour.
- Produces `curve_pairs(crop_ids: list[str], seed: int) -> tuple[list[tuple[str, str, str]], dict]`: for each crop, (id, left, right) with AgX and Neutral in a seeded random order. The key says, per crop, which side is AgX.
- Produces `look_crops.json` with the shape `{"crops": [{"id", "case", "box": [x0, y0, x1, y1], "rules": [...], "curveRound": bool, "teach": [{"rule", "column", "verdict", "caption"}]}]}`:
  - Seed it from `%LOCALAPPDATA%\Sunroom\compare\plan3-ab-20261121-215941\b-work\spots.json` (read only), tagging each crop with the rules it shows.
  - Teaching crops include TM4 fail (today's column, Example7's bricks) and MT1 fail (SunFlow's pale greys).
  - At most 8 crops have `curveRound` true, chosen from the colour rules CW7, CW8, TM3 and EX2.
  - The two new cases get their crops in Task 16.

- [ ] **Step 1: Write the failing tests.**
  - `test_AC_41_2_today_is_filmic_at_todays_reflected_exposure`: byte-equal to the formula. A day-like image (radiance about 200) has a mean code within 40–220, not the white frame of an unexposed filmic.
  - `test_AC_41_2_the_matched_neutral_puts_mid_grey_on_agxs_code`: a 0.18-after-exposure grey reads the same code ±1 in `new_image` and in matched `neutral_image`; unmatched Neutral reads about 105.
  - `test_AC_41_2_unbalanced_is_auto_at_degree_0`.
  - `test_AC_41_2_matched_columns_take_the_given_exposure`.
  - `test_AC_41_2_curve_pairs_are_seeded_and_the_key_names_agx`: the same seed gives the same pairs, both orders occur over 8 crops, and the key is consistent.
  - `test_AC_41_2_every_crop_box_lies_inside_its_case_image`: on `look_crops.json`, 1024 × 768.
- [ ] **Step 2: Run `render-core/.venv/bin/pytest -q plugin/tools/test_look_pages.py` and see it fail.**
- [ ] **Step 3: Implement** the module and the crop file.
- [ ] **Step 4: Run again.** All pass.
- [ ] **Step 5: Commit** with the message `Add the look page tool's tone columns, crops and the curve round's pairs (AC-41-2)`.

### Task 12: The page tool, part 2: rule pages, teaching page, curve round page

**Model:** sonnet.

**Files:** Modify `plugin/tools/look_pages.py` and `plugin/tools/test_look_pages.py`.

**Interfaces:**
- Consumes Task 11's functions, and the rulebook format fixed here (Task 15 writes the rulebook in it):

  ```markdown
  ## A. Colour and white balance
  ### CW1 One white balance for the whole frame; lamps stay warm
  - **You should see:** …
  - **You should not see:** …
  - **Why:** …
  - **Numbers:** …            (optional)
  - **Owner:** TONE+MATERIAL
  - **Check:** AUTO `cw1` / EYE
  - **Source:** …
  ```

- Produces `@dataclass Rule(id, title, section, see, not_see, why, numbers, owner, check)` and `parse_rules(markdown: str) -> list[Rule]`. A missing required line raises ValueError that names the rule.
- Produces `build_pages(run: Path, rules: list[Rule], crops: dict, tunables: dict, out: Path, seed: int) -> dict`. It writes into `out` (`<run>\look\`):
  - `index.html`: the pages, and per case W (from `final.npz`), its colour temperature (`colorimetry.cct`) and its sensitivity (`compare.white_point_sensitivity`).
  - One page per section, `1-colour.html` to `6-quality.html`. Each rule shows its text, then its crops across the cases where it applies, in these columns:
    - **GPU new | GPU today | SunFlow | YafaRay**;
    - plus **PBR Neutral** on CW7, CW8, TM3 and EX2;
    - plus **GPU new at D = 0** on CW5, with W and its colour temperature.

    Each page has the toggle labelled "automatic (as GPU Photo shows it)" / "matched to SunFlow's brightness (comparison only)", click-to-enlarge, and "not available: <reason>" for a missing YafaRay image.
  - `look-rules.html`, the teaching page: each EYE rule with its `teach` crops, labelled with the rule ID and pass or fail.
  - `curve-round.html`: the `curveRound` crops as pairs labelled only "Left" and "Right", in `curve_pairs` order, numbered 1 to n.
  - `curve-round-key.json`, written to `<run>\`, outside `look\`.
  - Images copied under `out\img\`, so every page opens offline.

  Every page shows its own complete Windows path. The function returns {`pages`: [Windows paths], `key`: path}.
- CLI: `render-core/.venv/bin/python plugin/tools/look_pages.py RUN [--rules docs/look-rules.md] [--crops plugin/tools/look_crops.json] [--seed N]` prints that JSON.

- [ ] **Step 1: Write the failing tests** on a fixture run folder with two tiny cases and a fixture rulebook in the format above.
  - `test_AC_41_2_parse_rules_reads_every_field_and_names_a_broken_rule`
  - `test_AC_41_2_pages_open_offline`: every `src` and `href` resolves inside `out`.
  - `test_AC_41_2_columns_are_new_today_sunflow_yafaray_with_neutral_on_colour_rules`
  - `test_AC_41_2_a_missing_yafaray_image_says_not_available_with_the_reason`
  - `test_AC_41_1_the_teaching_page_shows_every_eye_rule_with_a_labelled_crop`: a rule without a crop is listed as "no crop yet".
  - `test_AC_41_2_the_curve_round_page_names_no_curve_and_the_key_sits_outside_look`
  - `test_AC_41_2_every_page_carries_its_full_windows_path`
- [ ] **Step 2: Run `render-core/.venv/bin/pytest -q plugin/tools/test_look_pages.py` and see it fail.**
- [ ] **Step 3: Implement** the pages.
- [ ] **Step 4: Run again.** All pass.
- [ ] **Step 5: Commit** with the message `Build the rule pages, the teaching page and the curve round page (AC-41-1, AC-41-2)`.

### Task 13: Install the branch renderer and run the eleven cases

**Model:** haiku. These are mechanical runs and collected numbers; Task 14 interprets them.

- [ ] **Step 1: Install and check the renderer.**
  - Run `render-core/tools/install_windows.sh`. It ends by printing the Windows path of `python.exe`.
  - Run `render-core/.venv/bin/python render-core/tools/win_e2e.py > <scratch>/e2e.json`. Expected: exit 0, and `hello` says renderer 0.4.0.
- [ ] **Step 2: Check the preview timing.** Run `.venv/bin/python plugin/tools/m3_check.py > <scratch>/m3.json`. Expected: exit 0, with the largest frame gap ≤ TH-04 under the new per-preview work and the VRAM return of AC-07-1.
- [ ] **Step 3: Make the references and packages.**
  - Run `plugin/tools/windows_test.sh --select ComparisonWinTest --timeout 7200` in the background. It renders the two new SunFlow references (about 6 min each) and YafaRay for every case. Expected: exit 0.
  - If SunFlow runs out of heap, render the missing reference alone with `-Dsunroom.compare.cases=ID`.
  - List the cases whose `case.json` has a `yafarayNote`.
- [ ] **Step 4: Render the cases.** Run `render-core/.venv/bin/python plugin/tools/compare.py > <scratch>/compare.json`. Expected: exit 0, and a run folder `%LOCALAPPDATA%\Sunroom\compare\<ts>\` with eleven case folders, each holding `gpu\measure.npz`.
- [ ] **Step 5: Keep the first summary.** Run `render-core/.venv/bin/python plugin/tools/compare.py --summary <run> > <run>/summary-first.json`. Exit 1 is expected, since L_ref and adaptation are not derived yet. Keep the file.
- [ ] **Step 6: Report** as a file:
  - the run folder's Windows and WSL paths;
  - per case: W, its CCT, the meter reading and kind, the render seconds and the notes;
  - the m3 figures and the YafaRay notes.

  Nothing in git changes, so there is no commit.

### Task 14: Derive L_ref and adaptation; re-baseline the noise figures; propose the bars

**Model:** opus. The exposure re-derivation, its stop rule and the bar proposals decide the look.

**Files:** Modify `config/tunables.json` (`tone.referenceLuminance`, `tone.adaptation`, and the new `checks` bars), `docs/scene-contract.md` §13 (the derivation as built) and `docs/decisions.md` (one row).

- [ ] **Step 1: L_ref.** It is the median of `tone_record.meteredLuminance` over `compare.GOLDEN_DAY_CASES` in Task 13's run. Leave out and name any case metered "reflected". `key` stays 0.18.
- [ ] **Step 2: Grid.**
  - Try `adaptation` from 0.000 to 1.000 in steps of 0.001, re-toning each case's `final.npz` offline (`tone.display` with a copy of the tunables; nothing renders).
  - Required: band (b), every `NIGHT_PAIRS` ratio within `nightOverDayMin` to `nightOverDayMax`; band (c), the window clip ≤ `windowClipMax`.
  - Take the value whose smallest margin to any band edge is largest. Report it with its margins.
- [ ] **Step 3: Stop rule.** If no adaptation meets (b) and (c) together, **stop**. Write a table with every 0.05 step: each pair's ratio and the clip. Report it to the coordinator. Do not move `key`; the coordinator asks Suhayb.
- [ ] **Step 4: Dither re-baseline.** At the chosen values, with `tone.DITHER` off and on, measure per case:
  - `paneNoise`, against TH-39 (`checks.paneNoiseMax`);
  - `grain` and `nightGrainOverDay`, against `checks.nightGrainOverDayMax`;
  - `gridPeak` (`clean_check.grid_peak` on `flattest_region`), against `checks.gridPeakMax`.

  If the dither crosses a bar, report the figures; do not turn the dither off.
- [ ] **Step 5: Propose bars** from the measured figures.
  - EX1 for the day cases: `checks.dayCardStopsMax`, the largest |stops| rounded up to 0.25. Night cases are darker by design and get no EX1 bar.
  - The white wall: `checks.whiteWallMin` and `checks.whiteWallMax`, in codes, from the day cases. Evidence TM6 says 215–240.
  - Check `neutralChromaSlack` and `flatWhiteMax` against the measured spread, and change them only with a stated reason.
  - Task 19 gives each bar a TH ID.
- [ ] **Step 6: Final summary.** Run `compare.py --summary <run>`. `failed` should be empty. Otherwise list each failure with its reason for the coordinator; spec §8 item 1 needs an accepted reason or the fix round.
- [ ] **Step 7: Test and commit.** Run `render-core/.venv/bin/pytest -q render-core/tests plugin/tools/test_compare.py` and the ExportConfigTest; both must pass. Commit with the message `Derive the reference light and the adaptation for the incident meter and AgX (AC-31-1)`.

### Task 15: The rulebook `docs/look-rules.md`

**Model:** opus. The rulebook teaches Suhayb to judge, and its wording and adaptations are judgement.

It can run in parallel with Tasks 2–14. Commit it before Task 16.

**Files:** Create `docs/look-rules.md`.

**Content:**
- **"How to judge a render"** comes first:
  - The viewing conditions every verdict needs: Windows Night light off, HDR off, the monitor in its sRGB mode, pages in Edge or Chrome.
  - Then the order a photographer looks in: overall exposure, white balance, colour of known objects, highlights and windows, shadows and contact, materials, noise.
- **"Comparison only"**:
  - SunFlow and YafaRay are shown for comparison; a difference from them is never a fault by itself.
  - YafaRay shares SunFlow's sun model (`homeLightColor × √sunColour`, turbidity 6) and renders direct light plus ambient occlusion with no indirect light. When the two agree on a light colour, that is one data point, not two.
- **All 46 rules**, IDs kept: CW1–CW8, TM1–TM7, EX1–EX5, MT1–MT11, LT1–LT7, IQ1–IQ8.
  - Each rule follows Task 12's format, plain language first and numbers second.
  - Keep the evidence's "(unverified)" and "(suggested)" marks.
  - **Check** names the summary check (`ex1`, `tm5`, `tm6`, `cw1`, `b`, `c`, `whiteWall`, `paneNoise`, `grain`), the unit test (TM2, TM4, TM7, IQ7, the CW7 chart), or EYE.
- **EX2** is rewritten to architectural practice (D5). The daytime view is a separately exposed backdrop at its own colours, brighter than the room, with no glow or halo round the frames and no seam (AC-12-3). Say as background that a pure photograph would blow it out to near-white.
- **Two-owner rules** (CW1, CW4, CW7, MT7) say which part is TONE's. CW1, CW3 and CW4 say that lamps export as white today; lamp colour temperature belongs to the next plan.
- End with a "Changes from the research" list naming every adaptation of the seed.

- [ ] **Step 1: Write the file.**
- [ ] **Step 2: Check the count.** Once Task 12 is in, run `render-core/.venv/bin/python -c "import sys; sys.path.insert(0, 'plugin/tools'); import look_pages; print(len(look_pages.parse_rules(open('docs/look-rules.md', encoding='utf-8').read())))"`. Expected: `46`. If Task 12 is not in yet, check the format by hand against Task 12's block.
- [ ] **Step 3: Commit** with the message `Add the look rulebook: 46 rules to judge a render by eye (UC-41, AC-41-1)`.

### Task 16: Pages and the curve round

**Model:** sonnet for Steps 1–2; picking the new crops means looking at the images. Steps 3–5 are the coordinator's.

- [ ] **Step 1: Add crops for `example7-low-sun` and `example7-dusk`** to `look_crops.json`: the sun patch, a white wall, a lamp-lit wall at dusk and the window, picked by looking at their `gpu-auto.png`. Commit with the message `Add crops of the low-sun and dusk cases (AC-41-2)`.
- [ ] **Step 2: Build the pages.** Run `render-core/.venv/bin/python plugin/tools/look_pages.py <run>`. Expected: the JSON with the page paths and the key's path. Every page opens offline.
- [ ] **Step 3: Viewing conditions** (coordinator). Ask one question: "Before you judge: Windows Night light off, HDR off, the monitor in sRGB mode, the pages in Edge or Chrome. Ready?" Options: **Ready** / **Can't turn HDR off** / **Can't find an sRGB mode** / **Something else** (free text). Record the answer with the verdicts.
- [ ] **Step 4: Curve round** (coordinator).
  - One question per numbered pair on `curve-round.html`: "Pair N (<case>, <what the crop shows>, rule <ID>): which side looks more like the real room to your eye? Page: `C:\Users\Suhayb\AppData\Local\Sunroom\compare\<run>\look\curve-round.html`". Options: **Left** / **Right** / **Can't tell**. Up to 4 per call.
  - Tally the answers against `curve-round-key.json`. Neutral ships only if it wins more pairs than AgX; a tie, or a majority of "Can't tell", ships AgX.
  - Tell Suhayb which side was which, then record the pairs, his answers and the result.
- [ ] **Step 5: Switch to Neutral, only if it won.** **Model: opus.**
  - Set `tone.PRODUCT_CURVE = "neutral"` and repeat Task 14 Steps 1–6. `key` stays 0.18.
  - Change the curve-anchor tests to Neutral's: TM7 0.18 → 105 ± 1, the TM5/TM6 anchors from its formula, and 1.44 → 248.
  - Rebuild the pages.
  - Commit with the message `Ship PBR Neutral as the product curve, Suhayb's pick (AC-31-4)`.

  This switch is not the fix round (spec §5.4).

### Task 17: The verdict round

**Model:** the coordinator asks; a haiku subagent may write the question list from the rulebook.

- [ ] **Step 1: List the questions in `<run>\verdicts.json`.**
  - Include every EYE rule, and every MATERIAL, SAMPLING or SCENE rule that no script in this plan checks. TONE rules come first.
  - For each rule: its page and anchor, plus one line each on what pass and fail look like, taken from the rulebook.
- [ ] **Step 2: Ask the questions**, up to 4 per call: "<ID> <title>. Open `C:\Users\Suhayb\AppData\Local\Sunroom\compare\<run>\look\<page>.html#<ID>`. Pass: <…>. Fail: <…>. Your verdict?" Options: **Pass** / **Fail** / **Can't tell**, with free text for notes.
  - For "Can't tell", add a better crop to `look_crops.json`, rebuild the page and ask once more in this round.
  - If the answer is still "Can't tell", record it. It does not block spec §8.
- [ ] **Step 3: Record the verdicts** in `verdicts.json`: rule, owner, verdict, crop path, note. Task 19 writes the table into the log.
  - MATERIAL, SAMPLING and SCENE fails go to `docs/superpowers/plans/2026-11-22-phase2-plan3-backlog.md`, each with its crop and rule ID.
  - For a two-owner rule, record the part that fails. If the other owner's part causes it (for example CW1 or CW4 at night, because the lamps are white), it goes to that owner's plan.
- [ ] **Step 4: Skip the fix round** if every TONE EYE rule passes; go to Task 19.

### Task 18: The fix round (at most one, only if a TONE rule failed)

**Model:** opus.

It may change only these:
- `tone.whiteBalanceDegree`;
- `tone.adaptation`, re-derived with Task 14's grid;
- `tone.albedoFloor` and the measurement details in `white_point`, such as the grey-card preference;
- the curve's implementation;
- one bounded grade, `tone.lookSaturation` (a single number; 1 means off), and only if CW7 fails for muted colours.

Moving `key`, or changing anything outside the tone stage, needs Suhayb first; the coordinator asks him.

- [ ] **Step 1: Write a failing test** that pins the fix, where one applies. Run it and see it fail.
- [ ] **Step 2: Implement** the fix.
  - A change to D, adaptation or the curve re-tones from the run's `final.npz`.
  - A change to the measurement needs a new W: repeat Task 13 Steps 1, 4 and 5.
- [ ] **Step 3: Check.** Run `render-core/.venv/bin/pytest -q render-core/tests plugin/tools/test_compare.py plugin/tools/test_look_pages.py`, `look_pages.py <run>` and `compare.py --summary <run>`. Commit with the message `Fix round: <what changed> (AC-31-x)`.
- [ ] **Step 4: Re-ask** (coordinator) only the TONE rules that failed, once each. A rule still failing gets one more question: "Move <ID> to the backlog?" Options: **Yes** / **No, let's discuss**. Record the answer.

### Task 19: Documents (spec §7)

**Model:** sonnet. These are edits to a fixed list, with the figures taken from the task reports.

**Files:**
- `CLAUDE.md`
- `docs/decisions.md`
- `docs/requirements/review.md`
- `docs/scene-contract.md` (§7, §13)
- `docs/protocol-v1.md`
- `docs/phase2-log.md`
- `docs/superpowers/plans/2026-11-20-phase2-look-fixes-backlog.md`
- `docs/superpowers/plans/2026-11-22-phase2-plan3-backlog.md` (create)

Spec §7 lists what each document gains. Do all of it, plus these additions from this plan:

- [ ] **Step 1: `CLAUDE.md`.** Make §7's two wording changes. In the Commands table:
  - the comparison row becomes "Compare (UC-31, UC-41)": YafaRay, the eleven cases, `--measure`, the `--summary` pass marks and exit code, `look_pages.py`;
  - "Render a scene (CLI)": `--measure`, `measure.npz`, the new `final.npz` entries;
  - "Clean check": `Nx` is now in incident units;
  - the renderer is 0.4.0;
  - the test command includes `plugin/tools/test_look_pages.py`.
- [ ] **Step 2: `docs/decisions.md`.** Add rows for everything §7 names, and also:
  - the meter's grey-card units;
  - the white-point details (floors, no preview smoothing, grey-card preference not built);
  - the dither (shared per pixel, none on pictures, re-baselined figures);
  - `measure.npz` behind a CLI flag;
  - the version bump in Task 7;
  - the glass assumption from Task 1;
  - the curve round's result.
- [ ] **Step 3: `docs/requirements/review.md`.** Make §7's rows AC-31-3, AC-31-4 and UC-41, with AC-41-1 (rulebook and teaching page), AC-41-2 (rule pages with SunFlow and YafaRay) and AC-41-3 (automatic checks). Number the bars from TH-40, in this order, each with its measured value:
  1. night/day band;
  2. window clip;
  3. TM5;
  4. TM6;
  5. CW1 slack;
  6. hue drift;
  7. EX1;
  8. white wall;
  9. preview–final Δuv;
  10. neutral-white Δuv.
- [ ] **Step 4: `docs/scene-contract.md` and `docs/protocol-v1.md`**, as §7 says. `final.npz` gains `white_point`, `metered_luminance` and `tone_record`, and `done.exposure` gains `meter`.
- [ ] **Step 5: `docs/phase2-log.md`.** Beside §7's item, add the figures from Tasks 1, 3, 13 and 14, the curve round, the verdict table and the fix round.
- [ ] **Step 6: The backlogs.**
  - Look-fixes backlog: per §7.
  - New Plan 3 backlog: the MATERIAL, SAMPLING and SCENE fails with their crops, the non-goals of spec §3, and the forward note on CAM16 D from §5.2.
- [ ] **Step 7: Commit** one commit per group of documents, each citing UC-31, AC-31-1/3/4 and UC-41 as they apply.

### Task 20: Final checks, whole-branch review, merge

**Model:** haiku for Steps 1–3 (runs); opus for Step 4 (the review).

- [ ] **Step 1: Test suites.**
  - `render-core/.venv/bin/pytest -q render-core/tests plugin/tools/test_compare.py plugin/tools/test_look_pages.py`: all pass, the GPU test skipped.
  - `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew build windowsTest validateTestPackages`: BUILD SUCCESSFUL.
- [ ] **Step 2: Windows checks.**
  - `render-core/tools/install_windows.sh` installs the final tunables.
  - `.venv/bin/python plugin/tools/m3_check.py`: exit 0 (TH-04, AC-07-1, stop).
  - `.venv/bin/python plugin/tools/m3_check.py --golden`: exit 0 (AC-40-1 and AC-40-2, speckles, grain).
  - `plugin/tools/windows_test.sh --select GpuPhotoWinTest`: exit 0 (an AC-31-2 re-tone within `checks.retoneMax_s`).
  - `render-core/.venv/bin/python render-core/tools/win_e2e.py`: exit 0.
- [ ] **Step 3: Final summary.** Run `compare.py --summary <final run>`. `failed` must be empty, or each failure must be recorded as accepted by Suhayb.
- [ ] **Step 4: Whole-branch review** by a fresh opus subagent. It reads `git diff main...phase2-plan3-eye-look` against spec §8 items 1–4, spec §5 and the Global Constraints. Fix each finding in its own commit, or record it.
- [ ] **Step 5: Merge** (coordinator). Ask: "Plan 3 is done: <one-line state>. Merge `phase2-plan3-eye-look` into main?" Options: **Merge now** / **Not yet** (say what).
  - On **Merge now**, in the main checkout: `git merge --no-ff phase2-plan3-eye-look`.
  - Reinstall the renderer from main with `render-core/tools/install_windows.sh`.
  - Then do the teardown in "Before you start".
