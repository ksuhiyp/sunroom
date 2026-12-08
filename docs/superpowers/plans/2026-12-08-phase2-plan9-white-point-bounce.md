# The white point by day follows the bounced light, glass left out (BL-157, BL-158) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** By day the white point W is that of all the light on the visible surfaces (W_t), and pixels seen through glass are left out of the white point (and, if measured fit, of the meter), in renderer 0.10.0.

**Architecture:** A GPU spike picks how LuxCore marks glass (one MATERIAL_ID_MASK per film is taken by the unlit layers). `white_point.meter` gains the W_t-by-day path behind a switch and a glass coverage keyword with two switches (white point, meter); the engine reads the glass layer and writes it to `measure.npz`; the tools pass it on. Comparison runs on the Windows GPU, a synthetic hue sweep and blind pairs decide whether W_t stays.

**Tech Stack:** Python 3.13, numpy, pyluxcore 2.10.x (PATHOCL on the GPU, CPU in WSL), pytest; the plugin's Windows test tools and `plugin/tools/compare.py`.

**Spec:** `docs/superpowers/specs/2026-12-08-phase2-plan9-white-point-bounce-design.md` (approved 8 Dec 2026, `c51a022`). Diagnosis: `docs/phase2-log.md`, “Plan 9: the off-locus white points diagnosed (8 Dec 2026)”.

## Global Constraints

- Renderer version 0.10.0 (`render-core/sunroom_render/__init__.py` `__version__` and `render-core/pyproject.toml` `version`, kept equal; `test_protocol` checks). No protocol change: `GpuPhotoController.MIN_RENDERER` stays “0.8.0”, the plugin stays 0.4.1. `plugin/tools/gate_check.py` `MIN_RENDERER` becomes “0.10.0”.
- `tone.whiteBalanceDegree` stays 0.85; PBR Neutral, the incident meter's method, lamps' colours, the sky picture unchanged.
- At night (the scene's `environment.sun.enabled` false) W = W_d, as today; only the glass mask may change night images.
- No number in code: every new value is a key of `config/tunables.json` with a record in `config/settings-ledger.json` (`plugin/tools/settings_ledger.py` must pass), or a `code:` record for a module-level constant (the glass id).
- No new tunable fitted on one scene (memory rule; spec “none is invented here”): a bound on W is proposed to Suhayb with a source, never set in this plan.
- `whitePoint.covered` (0.5) is the glass coverage threshold, as for sky and unlit coverage.
- Tests that prove a criterion carry its id in their name: AC-31-5 (the white point by day), AC-13-1 (CW1).
- Never write in `%LOCALAPPDATA%\Sunroom\jobs\`; runs go under `%LOCALAPPDATA%\Sunroom\compare\`. Slim each comparison run after use (glb, exr, preview, lux copies; ~8.6 GB per 30-case run; C: had 33 GB free on 8 Dec).
- Run nothing else on the machine during a comparison run.
- Commits small, one concern each, ending with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Work on a worktree branch `phase2-plan9-white-point-bounce` (memory: symlink the four ignored dirs, own `render-core/.venv`).

**Plan decision (differs from the spec's wording, same intent):** the spec drops `sky_bounce_white` and its three tunables and also keeps a switch for “the old path”. The old path is the 24 Nov rule, and it is the spec's own fallback (“What would stop it”). So this plan keeps `sky_bounce_white`, `tone.skyBounceDuvMax`, `tone.skyBounceMoveMax` and `whitePoint.fade` behind `whitePoint.dayFollowsTotal` until Suhayb's verdict (Task 8), and Task 9 drops them only if W_t is kept.

## Review Focus

1. **A view with no usable direct light by day** (a room lit only by bounce): W must be W_t, never None (today's line-193 gate). Test in Task 2.
2. **A view that is mostly glass** (a glass wall, the camera at a window): every pixel masked must give W None and no reading, not a W from a handful of pixels decided by noise; with `tone.meterMinShare` 0 a few pixels still count, so W from fewer than 1 pixel is None. Test in Task 3.
3. **An old `measure.npz` without `glass`** (every run before 0.10.0): the tools must measure it exactly as before, so `--summary --previous` on an old run gives the old figures. Test in Task 5.
4. **A scene with unlit materials (a TV screen) and window glass together:** the job must render on the GPU and read both masks. Integration test in Task 4 (CPU in WSL), GPU in the spike (Task 1) and Task 7's runs.
5. **The switches off** (`dayFollowsTotal` false, `maskGlass` false, `meterMasksGlass` false): W and the reading equal renderer 0.9.0's exactly, so a control run reproduces the 0.9.0 base. Test in Tasks 2 and 3; control run in Task 7.

---

### Task 1: GPU spike: how LuxCore marks glass

**Files:**
- Create: `docs/audit/white-point/glass-spike/spike.py`, `docs/audit/white-point/glass-spike/report.md`

**Interfaces:**
- Produces: decision **D1** in `report.md`: the mechanism (a), (b) or (c) below, or “none”, with the film property names and the id value(s); **D2**: whether the mask's first hit matches where ALBEDO blends (on the pendant's door); **D3**: whether a mirror pixel's DIRECT/ALBEDO reads the light's colour (no blend). Tasks 4 to 9 read these.

- [ ] **Step 1: Write `spike.py`**, modelled on `docs/audit/lenses/gpu-spike/spike.py` (its scene building, device choice and film reading). One small scene in code: a room with a window (archglass, `materials.material_props` for a glass material), an outdoor ground plane with a saturated green matte (linear 0.078, 0.135, 0.011, Tiny Flat's grass mean), sun on, one unlit material (`UNLIT_ID` 4242, its two film outputs as `engine.unlit_film_outputs` makes them), one stop-glass object (`STOP_GLASS_ID` 4243) and one mirror. For each option it renders 16 samples at 256 × 192 on `--device gpu|cpu` and prints one JSON line: option, device, accepted (LuxCore did not refuse the film), the mask's mean over the glass's pixels and over the rest, and the stop-glass mask's the same.
  - (a) a second OBJECT_ID_MASK output with a new object id `GLASS_ID` 4244 on every glass object;
  - (b) one MATERIAL_ID output (each pixel's first-hit material id as a colour), glass ids compared per pixel;
  - (c) glass objects given `STOP_GLASS_ID`, read by the one existing OBJECT_ID_MASK.
- [ ] **Step 2: Run it on the GPU and the CPU** with the installed renderer's Python (`$R` as in CLAUDE.md “Check OptiX and the GPU”): `"$R/python/python.exe" "$(wslpath -w docs/audit/white-point/glass-spike/spike.py)" --device gpu`, then `--device cpu`. Expected: one JSON line per option and device.
- [ ] **Step 3: D2 and D3.** Render the pendant package (`%LOCALAPPDATA%\Sunroom\compare\settings-20261206-211743\packages\example7-pendant-day`, copied into `compare\glass-spike-<time>\`) with the chosen option added, read ALBEDO, DIRECT_DIFFUSE and the mask, and report the share of the 8 Dec green pixels (DIRECT/ALBEDO green chromaticity above 0.40, `phase2-log.md` 8 Dec) the mask covers at ≥ 0.5, and the mirror's DIRECT/ALBEDO Duv in the spike scene.
- [ ] **Step 4: Write `report.md`**: the JSON lines, D1 (the first option accepted and reading ≥ 0.95 on glass and ≤ 0.05 elsewhere on both devices; with (c), what changes for `sky_layers.stop_glass_mark`), D2, D3, and the run folder.
- [ ] **Step 5: Commit** `docs/audit/white-point/glass-spike/` (“Glass-mask spike: D1 to D3 (BL-157)”).

If D1 is “none”: Tasks 3 to 5 still land with the keyword unused (`glass_mask` None everywhere), BL-157 goes back to the backlog with the spike's figures, and Task 8 asks pairs on glass-free views only.

---

### Task 2: W = W_t by day, computed on its own

**Files:**
- Modify: `render-core/sunroom_render/white_point.py` (`meter`, module docstring), `config/tunables.json`, `config/settings-ledger.json`, `render-core/tests/test_config.py` if it lists `whitePoint` keys
- Test: `render-core/tests/test_white_point.py`

**Interfaces:**
- Produces: `config/tunables.json` `whitePoint.dayFollowsTotal` (bool, `true`); `meter`'s signature unchanged (`glass_mask` comes in Task 3).

- [ ] **Step 1: Write the failing tests** in `test_white_point.py`, on synthetic layers (the file's existing helpers for a lit room):
  - `test_AC_31_5_by_day_the_white_point_is_the_total_lights`: direct light of one colour on half the pixels, a bounce of another on all; `meter(..., indirect=I, daylight=True).white` equals `estimate_white(direct + indirect, albedo, mask, tunables)` within 1e-6.
  - `test_AC_31_5_a_view_lit_only_by_bounce_is_balanced`: direct all 0, indirect a near-neutral light; `.white` is not None and equals W_t.
  - `test_AC_31_5_at_night_the_white_point_is_the_direct_lights`: same layers, `daylight=False`: `.white` equals `estimate_white(direct, ...)`.
  - `test_AC_31_5_with_no_total_light_the_direct_white_is_kept`: indirect all NaN (so W_t None), direct lit: `.white` equals W_d.
  - `test_AC_31_5_the_switch_off_gives_the_24_Nov_rule`: `whitePoint.dayFollowsTotal` false: `.white` equals `sky_bounce_white(W_d, W_t, tunables)` exactly (today's numbers).
- [ ] **Step 2: Run** `render-core/.venv/bin/pytest -q -p no:cacheprovider render-core/tests/test_white_point.py -k AC_31_5` → the new tests FAIL (KeyError `dayFollowsTotal`, or W None for the bounce-only view).
- [ ] **Step 3: Implement** in `meter`: W_t computed whenever `daylight` and `indirect` is given (not gated on W_d); with the switch on W = W_t, else `sky_bounce_white(W_d, W_t)`; W_d when W_t is None; `Metering.white_direct` stays W_d. Add `"dayFollowsTotal": true` under `whitePoint` in `config/tunables.json`; ledger record: group 2, `source` the spec (“Suhayb, 8 Dec 2026: by day the picture is balanced to the light that lights the room”), `test` “none”. Update the module docstring (the by-day paragraph). Update the existing tests that pinned the 24 Nov rule as the default so they set the switch false.
- [ ] **Step 4: Run** the white point tests, then the whole suite `render-core/.venv/bin/pytest -q -p no:cacheprovider render-core/tests plugin/tools` and `python3 plugin/tools/settings_ledger.py` → PASS, silent.
- [ ] **Step 5: Commit** (“White point: by day W is the total light's, computed with no direct light too (BL-158, AC-31-5)”).

---

### Task 3: The glass coverage in the white point and the meter

**Files:**
- Modify: `render-core/sunroom_render/white_point.py` (`light_mask`, `total_light_region`, `meter`), `config/tunables.json`, `config/settings-ledger.json`
- Test: `render-core/tests/test_white_point.py`

**Interfaces:**
- Consumes: Task 2's `meter`.
- Produces: `light_mask(direct, albedo, emission, sky_mask, unlit_mask, tunables, *, glass_mask=None) -> np.ndarray`; `total_light_region(..., tunables, *, glass_mask=None)`; `meter(..., glass_mask=None)`. `glass_mask` is (height, width) float32, the glass's share of each pixel, top row first. Tunables: `whitePoint.maskGlass` (bool, `true`), `tone.meterMasksGlass` (bool, `false` until Task 7 decides).

- [ ] **Step 1: Write the failing tests:**
  - `test_AC_13_1_a_pixel_seen_through_glass_is_left_out`: glass coverage 0.6 over a block whose DIRECT/ALBEDO is green; with `maskGlass` true the W equals W of the layers with that block removed from the mask; with coverage 0.4 it counts.
  - `test_AC_13_1_junk_under_the_glass_changes_nothing` (metamorphic): fill the glass-covered block's direct, indirect, albedo and radiance with random values (seeded) twice; `meter` gives the same `white` and `luminance` both times, with `maskGlass` and `meterMasksGlass` true.
  - `test_AC_13_1_the_meter_switch_is_separate`: `maskGlass` true, `meterMasksGlass` false: `white` excludes the block, `luminance` equals the reading with no glass mask; and the reverse.
  - `test_AC_13_1_all_glass_gives_no_white_and_no_reading`: coverage 1 everywhere: `white` None, `luminance` None.
  - `test_AC_13_1_no_glass_layer_measures_as_before`: `glass_mask=None` with both switches true gives exactly the numbers of a call without the keyword.
- [ ] **Step 2: Run** `-k AC_13_1` → FAIL (unexpected keyword `glass_mask`).
- [ ] **Step 3: Implement:** `light_mask` drops pixels with `glass_mask >= whitePoint.covered` (a NaN coverage is left out, as for sky); `meter` builds two masks, the white point's (glass when `whitePoint.maskGlass`) and the meter's (glass when `tone.meterMasksGlass`), and `total_light_region` follows the white point's. Tunables and ledger records (group 2; source the spec; `meterMasksGlass` with `source` “off until the referenceLuminance re-measure, Task 7”).
- [ ] **Step 4: Run** the suite and `settings_ledger.py` → PASS.
- [ ] **Step 5: Commit** (“White point: pixels seen through glass left out, the meter on its own switch (BL-157, AC-13-1)”).

---

### Task 4: The renderer reads the glass layer (per D1)

Skip this task if D1 is “none”.

**Files:**
- Modify: `render-core/sunroom_render/materials.py` (the glass id constant, if D1 needs a new one), `render-core/sunroom_render/scene_loader.py` (set the id on every object whose material `drawn_as_glass`), `render-core/sunroom_render/engine.py` (`film_outputs`, `LightLayers`, `read_light_layers`, `_metered`, `_save_measure`), `render-core/sunroom_render/__init__.py`, `render-core/pyproject.toml`, `config/settings-ledger.json` (a `code:` record for the id), `render-core/sunroom_render/sky_layers.py` only if D1 is (c)
- Test: `render-core/tests/test_engine.py`, a new `render-core/tests/test_glass_mask.py`

**Interfaces:**
- Consumes: D1's property names; Task 3's `meter(..., glass_mask=...)`.
- Produces: `LightLayers.glass: np.ndarray | None = None` ((height, width) float32, top row first); `measure.npz` key `glass` when the job has it; `engine.glass_film_outputs(first: int, folder: Path) -> dict[str, object]`; renderer 0.10.0.

- [ ] **Step 1: Write the failing tests:**
  - `test_engine.py::test_AC_13_1_the_film_has_the_glass_output_when_the_scene_has_glass`: `film_outputs(..., glass=True)` holds D1's output type and id at a number after the others; `glass=False` does not.
  - `test_glass_mask.py::test_AC_13_1_the_glass_layer_reads_the_window` (CPU render in WSL, the spike's scene at 128 × 96, 8 samples, with a TV-like unlit material and stop-glass present): `read_light_layers(film).glass` mean ≥ 0.95 over the window's pixels and ≤ 0.05 elsewhere; the unlit layers still read (`read_unlit_layers`); W_d of the job is not green (Duv below +0.008, the sun's being about +0.001).
  - `test_engine.py::test_measure_npz_holds_glass_only_when_read`: `_save_measure` with `glass` None writes the four keys of 0.9.0; with a layer, five.
- [ ] **Step 2: Run** `render-core/.venv/bin/pytest -q -p no:cacheprovider render-core/tests/test_engine.py render-core/tests/test_glass_mask.py -k "glass or measure_npz"` → FAIL.
- [ ] **Step 3: Implement** per D1: the id on glass objects in `scene_loader` (and `SceneStats` gains whether the scene has glass, as `unlit` and `sky_behind_glass` do, so the film follows the scene, kept scene included); `film_outputs(..., glass: bool = False)` appends `glass_film_outputs`; `read_light_layers(film, glass: bool = False)` reads it (rows flipped like the others); `_metered` passes `light.glass`; `_save_measure` saves the non-None fields. Version 0.10.0 in both files.
- [ ] **Step 4: Run** the whole suite (known flakes: CLAUDE.md “Renderer tests”) → PASS.
- [ ] **Step 5: Commit** (“Renderer 0.10.0: the glass layer read and metered (BL-157)”).

---

### Task 5: The tools pass the glass layer on

**Files:**
- Modify: `plugin/tools/compare.py` (the `light_mask` call at ~1200, the `meter` call at ~1215, `total_light_region` users), `plugin/tools/look_pages.py:341`, `plugin/tools/subject_check.py`
- Test: `plugin/tools/test_compare.py`, `plugin/tools/test_subject_check.py`

**Interfaces:**
- Consumes: Task 3's keywords; Task 4's `measure.npz` key `glass`.

- [ ] **Step 1: Write the failing tests:**
  - `test_compare.py::test_AC_13_1_the_summary_reads_the_glass_layer`: a case whose `measure.npz` has `glass` covering a green block: the summary's measured W leaves the block out.
  - `test_compare.py::test_AC_13_1_an_old_measure_npz_is_measured_as_before`: the same case without `glass`: W equals the 0.9.0 computation (no keyword).
  - `test_subject_check.py::test_the_glass_layer_is_passed_on`: `subject_check`'s mask leaves a glass-covered pixel out when the layer is there.
- [ ] **Step 2: Run** `render-core/.venv/bin/pytest -q -p no:cacheprovider plugin/tools -k "glass"` → FAIL.
- [ ] **Step 3: Implement:** each caller reads `glass` from `measure.npz` when present (`None` otherwise) and passes `glass_mask=`.
- [ ] **Step 4: Run** `render-core/.venv/bin/pytest -q -p no:cacheprovider render-core/tests plugin/tools` → PASS.
- [ ] **Step 5: Commit** (“Tools: the summary, look pages and subject check read the glass layer (BL-157)”).

---

### Task 6: The hue sweep, on W = W_t

**Files:**
- Create: `plugin/tools/hue_sweep.py`, `plugin/tools/test_hue_sweep.py` (add to `gate_check.PYTEST_FILES`)

**Interfaces:**
- Consumes: `white_point.meter`, `colorimetry.delta_uv`, `colorimetry.white_at`.
- Produces: `sweep(tunables: dict) -> list[dict]` (one row per hue, share and light: `hue`, `share`, `light`, `duv_moved` = Δuv(W, the light), `cct`, `duv`) and a CLI printing it as JSON with `--tunables FILE` (dotted overrides, as `render --tunables`).

- [ ] **Step 1: Write the failing test** `test_AC_31_5_the_sweep_reproduces_the_24_Nov_cap`: with `dayFollowsTotal` false, a saturated blue at share 0.9 under the 4,600 K light moves W by at most `tone.skyBounceMoveMax` + 1e-6 (the 24 Nov result); and `test_the_sweep_covers_16_hues_5_shares_3_lights` (240 rows).
- [ ] **Step 2: Run** `render-core/.venv/bin/pytest -q -p no:cacheprovider plugin/tools/test_hue_sweep.py` → FAIL (no module).
- [ ] **Step 3: Implement** a synthetic sunlit room (64 × 64): near-neutral walls (albedo 0.8) lit by the light L (`white_at(4600, 0)`, D65 white, `white_at(6500, 0)`) as direct light; a bounce `share / (1 − share) · L ⊙ H` added as indirect, H the hue's linear reflectance; daylight true. The 16 hues of 24 Nov (blue, navy, pale blue, cyan, teal, mint, purple, green, sage, magenta, olive, yellow-green, pink, red, wood, yellow) as a module constant of sRGB paint colours, each line commented with its source (a paint chart or the Plan 4 sweep if found in `docs/phase2-log.md` around l. 2570). Shares 0.02, 0.1, 0.3, 0.6, 0.9.
- [ ] **Step 4: Run** the test → PASS; then `render-core/.venv/bin/python plugin/tools/hue_sweep.py > /tmp/claude-1000/sweep.json` and `--tunables` with `{"whitePoint.dayFollowsTotal": false}`; keep both outputs for Task 7's report.
- [ ] **Step 5: Commit** (“Hue sweep: W against 16 bounce colours, either rule (BL-158)”).

---

### Task 7: Runs on the Windows GPU, and the exposure re-measure

No code change unless a step fails. Every run on the installed renderer 0.10.0, packages from `%LOCALAPPDATA%\Sunroom\compare\settings-20261206-211743\packages\` (`--cases-root`), against the 0.9.0 base run `compare\20261207-155642-settings-base`.

- [ ] **Step 1: Install** `render-core/tools/install_windows.sh` → its smoke render passes; `hello` says 0.10.0.
- [ ] **Step 2: Control run**, the switches off: `compare.py --cases-root <packages> --tag wp-control --tunables <file: {"whitePoint.dayFollowsTotal": false, "whitePoint.maskGlass": false}>`, then `compare.py --summary <run> --previous <base>`. Expected: every case's W within 0.0005 Δuv of the base (seed noise) and every mark as in the base. If not, stop: the off path is not 0.9.0's.
- [ ] **Step 3: The new run**, defaults (W_t on, glass masked, meter unmasked): `--tag wp-total`, then `--summary --previous <base>`. Record per case: W before and after (CCT, Duv), Δuv, the EV change (`metered_luminance` ratio in stops), every mark that flips, the night marks (`nightW`, the night-over-day band) included. `cw1` is reported but not counted as evidence (it measures W on the region W is now taken from). The marks `tone.skyBounceMoveMax` was kept for in the settings review (example7, modern-office, rent-A9; ledger `evidence` `compare\20261206-235630-settings-sky-bounce`) must still pass; a flip there goes to Suhayb. Slim both runs.
- [ ] **Step 4: Exposure:** a run with `{"tone.meterMasksGlass": true}` (`--tag wp-meter`), read `report.json`'s `referenceLuminance.median` over `GOLDEN_DAY_CASES`. If it is within 0.1 EV of 124.09 (×/÷ 2^0.1), set `tone.meterMasksGlass` true and keep 124.09 (record the figure); else set it true and `tone.referenceLuminance` to the new median, with the ledger's source the run folder, as on 7 Dec. If Suhayb prefers, leave the switch false: ask him with both figures.
- [ ] **Step 5: Twilight and preview:** from the new run, W along example7 → example7-low-sun → example7-dusk → example7-twilight → example7-night, and alps-hotel by day against alps-hotel-lamps-night (Δuv between neighbours). Then `compare.py --cases example7,tiny-flat-35m2,example7-pendant-day --preset draft --tag wp-draft` and `--preset high --tag wp-high`: Δuv of W between the two per case.
- [ ] **Step 6: Write the results** into `docs/phase2-log.md` (a section “Plan 9: the white point by day follows the bounced light (BL-157, BL-158)”): the tables of steps 2 to 5 and Task 6's sweep (cases above Δuv 0.010 from their light named), run folders. Commit (“Records: the white point runs (BL-157, BL-158)”).

---

### Task 8: Blind pairs for Suhayb

**Files:**
- Create: `plugin/tools/wb_pairs.py` (and `test_wb_pairs.py`, added to `gate_check.PYTEST_FILES`); refactor the shared part of `settings_review.pairs` into a function both use if that is the smallest change.

**Interfaces:**
- Produces: `wb_pairs.py build --today RUN --new RUN --cases A,B,... --out FOLDER [--seed N]` (a verdict page of blind today-or-new pairs, `FOLDER/look/verdicts.html`, the key in `FOLDER/verdicts-key.json`, as `settings_review.py pairs` writes them) and `wb_pairs.py answers FILE --out FOLDER` (the picks, `today`, `new`, `same` or `none` per case, into `FOLDER/picks.json`).

- [ ] **Step 1: Write the failing test** `test_wb_pairs.py::test_the_pairs_are_blind_and_read_back`: two fake runs, three cases; the bank names no side; reading an answers file maps left/right back to today/new through the key.
- [ ] **Step 2: Run** → FAIL; **Step 3: implement**; **Step 4: run** → PASS; commit (“Blind today-or-new pairs for the white point (BL-158)”).
- [ ] **Step 5: Choose the cases by rule** from Task 7 step 3: the five largest Δuv movers, the pendant, Tiny Flat, two controls (example7-night and the day case with the smallest Δuv), and the sweep's most saturated hue's nearest real room (an off-pack home whose W moved most toward a saturated hue, else none). If D1 was “none”, only cases with no glass in frame. Build the page from the 0.9.0 base and the new run; give Suhayb the Win+R path and the question “Which picture looks more natural?”, with “same” and “not sure”.
- [ ] **Step 6: After his answers:** `wb_pairs.py answers`, then record the picks in `docs/phase2-log.md`.

---

### Task 9: Records, and the verdict applied

**Files:**
- Modify: `docs/decisions.md`, `docs/look-rules.md` (CW1, LT5), `docs/scene-contract.md` (§5.5, §13), `docs/requirements/review.md` (AC-31-5), `CLAUDE.md` (the renderer rows: 0.10.0 and what changed; the gate's needed version), `plugin/tools/gate_check.py` (`MIN_RENDERER` “0.10.0”), `docs/backlog.html`, `docs/roadmap.html`, and, by the verdict, `config/tunables.json` and `config/settings-ledger.json`

- [ ] **Step 1: The verdict, by the spec's rule.** W_t kept unless Suhayb prefers today's on the pendant or on most of the five largest movers, or a strongly coloured room reads washed out. Kept: drop `sky_bounce_white` and `tone.skyBounceDuvMax`, `tone.skyBounceMoveMax`, `whitePoint.fade` and `whitePoint.dayFollowsTotal` (ledger records removed or marked per `settings_ledger.py`'s rules, source this plan), and the tests that pinned the old rule. Not kept: `dayFollowsTotal` false, the glass mask stays, and the records say approach 3.
- [ ] **Step 2: A `docs/decisions.md` row dated the verdict's day:** the reversal of the 24 Nov rule (or not), superseding the 8 Dec “stays until…” row, with the runs and picks as evidence; the exposure decision of Task 7 step 4.
- [ ] **Step 3: Docs:** look-rules CW1 and LT5, contract §5.5 and §13, review.md AC-31-5, CLAUDE.md, gate_check `MIN_RENDERER` (and its test).
- [ ] **Step 4: Pages:** BL-157 and BL-158 done in P2-9 (or BL-157 back to open if D1 was “none”), BL-103 and BL-132 notes, new items for what the runs found (a twilight step for Phase 3's video, a bound on W if proposed); `python3 docs/tools/check_pages.py` → `pages: ok`.
- [ ] **Step 5: Run** the whole suite, `settings_ledger.py`, and `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew build` → PASS. Commit (“Records: the white point by day follows the bounced light (BL-157, BL-158)”).
