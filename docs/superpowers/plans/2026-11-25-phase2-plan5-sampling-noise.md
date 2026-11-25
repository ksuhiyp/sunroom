# Phase 2 · Plan 5: The Denoiser Stops Putting Noise Back, and Three Lamp-Loading Fixes — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Status:** written 25 Nov 2026 from the approved design; **plan approved by Suhayb on 25 Nov 2026** ("approved, commit it and start plan 5 in new session"). Execution method already chosen (Suhayb's standing preference): **subagent-driven development, on its own worktree branch `phase2-plan5-sampling-noise`, merged into `main` only after Suhayb's explicit OK.** A fresh session runs it: everything it needs is here or in the files named.

**Goal:** No white dots at full size on walls, sofas and window frames: LuxCore's OIDN step stops blending 10 % of the raw film back into the denoised image. Lamp loading also honours Stop, survives a planning error, and glows a mesh as a bulb only when it is bulb-sized.

**Architecture:**
- **The setting:** `render.denoiseSharpness` 0.0 in `config/tunables.json`, set by `engine._settings` on the OIDN pipeline.
- **Lamp loading:** `scene_loader._add_lamps` asks Stop between its steps, and catches a planning error by building the scene without the glow. `lamps._plan_source` keeps a sits-on mesh as the bulb only within `lamps.bulbMeshRadiusFactor` × the light's `radius_m`.
- **Tools:** `compare.py --summary` reports the dots (no mark) and, with `--previous`, the light and the emitters against the previous run.
- **Versions:** renderer 0.6.0; the plugin (0.3.0), protocol v1 and exporter do not change.

**Tech Stack:** Python 3.13, pyluxcore 2.10.1, NumPy and Pillow, pytest (`render-core`, `plugin/tools`). The Windows comparison runs through `plugin/tools/windows_test.sh` (SH3D 7.6.1's `javaw.exe`) and the installed renderer, as `CLAUDE.md`'s Commands table says.

**Spec:** `docs/superpowers/specs/2026-11-25-phase2-plan5-sampling-noise-design.md` (approved by Suhayb 25 Nov 2026, commit 9060fad). It is binding, in particular §2 goals, §4 anti-goals and §6 decisions. Its evidence is in `%LOCALAPPDATA%\Sunroom\compare\plan5-trial-20261125-212843\` (WSL `/mnt/c/Users/Suhayb/AppData/Local/Sunroom/compare/plan5-trial-20261125-212843/`): `results.md`, `scripts\`, `crops\`, `notes\luxcore-research.md`, `notes\diagnosis-*`. Binding where the spec is silent: `CLAUDE.md` (hard rules, requirement IDs, Commands), `docs/scene-contract.md` §8, §9, §13, `docs/look-rules.md`, and Plan 4's plan (`docs/superpowers/plans/2026-11-24-phase2-plan4-lamps-white.md`) for how runs and verdicts are done.

## Before you start (coordinator, once)

**Worktree** (memory `sh3d-worktree-setup`). Check that the main checkout still has `vendor/`, `.venv/`, `golden/scenes/`, `golden/local-scenes.json` and `plugin/tools/gltf-validator/node_modules/` (`ls -d` each), then:

```bash
cd /home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu
W=.claude/worktrees/phase2-plan5-sampling-noise
git worktree add -b phase2-plan5-sampling-noise $W main
ln -s /home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu/vendor $W/vendor
ln -s /home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu/.venv $W/.venv
ln -s /home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu/golden/scenes $W/golden/scenes
ln -s /home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu/golden/local-scenes.json $W/golden/local-scenes.json
ln -s /home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu/plugin/tools/gltf-validator/node_modules $W/plugin/tools/gltf-validator/node_modules
cd $W
uv venv --python 3.13 render-core/.venv && uv pip install --python render-core/.venv/bin/python -e 'render-core[test]'
FLAKY='not (sky_layer_marks and gpu) and not sky_colour_image_matches_the_rendered_sky and not the_sphere_is_not_seen'
render-core/.venv/bin/pytest -q render-core/tests plugin/tools/test_compare.py plugin/tools/test_look_pages.py plugin/tools/test_lamp_views.py -k "$FLAKY" > <scratch>/baseline.txt 2>&1; tail -3 <scratch>/baseline.txt   # all pass
```

Then EnterWorktree by path. Never symlink `render-core/.venv` (main's is an editable install of main's code).

**`$SUITE`** (pytest's rootdir is `render-core/`, so the flaky tests are left out with `-k`, never `--deselect`):

```bash
render-core/.venv/bin/pytest -q render-core/tests plugin/tools/test_compare.py plugin/tools/test_look_pages.py plugin/tools/test_lamp_views.py -k "$FLAKY"
```

**Paths**
- `<scratch>`: the coordinator's session scratchpad; reports and long outputs go there.
- `PREV`, Plan 4's comparison run (renderer 0.5.0, 14 cases): `C:\Users\Suhayb\AppData\Local\Sunroom\compare\20261125-024031`, WSL `/mnt/c/Users/Suhayb/AppData/Local/Sunroom/compare/20261125-024031`. Read only.
- `PREV_CALIB`, Plan 4's calibration run: `...\compare\20261125-023213-calibration`. Read only.
- `TRIAL`: the brainstorm's trial folder above. Read only.

**Teardown, after the merge only:** `rm` the five symlinks by their literal absolute paths (never through a variable), then `git worktree remove .claude/worktrees/phase2-plan5-sampling-noise`, then `git branch -d phase2-plan5-sampling-noise`.

## How the coordinator runs this plan

- **Dispatch:** each task to a fresh subagent with the task's text, the Global Constraints and the Review Focus; then a fresh reviewer. Use the model on the task's **Model:** line (the cheapest that keeps accuracy). Every subagent reports in a file of at most 40 lines in `<scratch>` and returns its path. Keep yourself and every subagent under about 70 % of context.
- **Order:** Tasks 1 → 2 → 3 → 4, one at a time (1 and 3 both edit `config/tunables.json` and `docs/decisions.md`). Then 5 → 6 → 7 → 8 → 9.
- **Windows is one job at a time** (Task 5, and any re-render in Task 7). If `install_windows.sh` refuses because a renderer runs, ask Suhayb one question: "Please close Sweet Home 3D (every window) so I can install the renderer. Done?" Options: **Done** / **Not now**.
- **Verdicts** are coordinator steps (Task 7), never subagent work, asked as Plan 4 asked them (its "How the coordinator runs this plan" → Verdicts).
- **Commits:** one concern each, requirement IDs in the message, ending with the committing model's Co-Authored-By line (opus: `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`). A non-obvious choice gets a `docs/decisions.md` row (date, decision, why, alternatives) in the commit that makes it.
- **Stops** go to the coordinator, who brings each to Suhayb as one multiple-choice question: Task 3 Step 1, Task 6 Steps 1–3, Task 7 Step 3.

## Global Constraints

- Renderer **0.6.0** (`render-core/sunroom_render/__init__.py` `__version__` and `render-core/pyproject.toml` `version`). The plugin stays 0.3.0; `MIN_RENDERER` stays "0.3.0"; protocol v1, the exporter and `plugin/src/main` are not touched.
- New tunables, in `config/tunables.json` only: `render.denoiseSharpness` = **0.0**; `lamps.bulbMeshRadiusFactor` = the value Task 3 measures. Code and tests read them from config (`CONFIG.tunables`), never as literals. Every other tunable keeps its value (the clamps, `nightSampleFactor`, the presets, every `lamps.*` and `tone.*`).
- Previews (pipeline 0, not denoised) and stopped jobs (the raw film, ruling R17) must look exactly as in 0.5.0.
- Anti-goal bars (spec §4), checked in Task 6: each case's mean linear luminance within **0.99–1.01** of `PREV`'s; the emitter pixels' mean at least **0.90** of `PREV`'s; no new entry in `failed` beyond the 13 marks Suhayb accepted on 25 Nov; every `noise:<case>` mark passes; `load_s` at most `checks.sceneLoadMax_s` and Stop within TH-05.
- Requirement IDs in test names and commits: UC-20, AC-20-1 (the denoiser), AC-11-4 (lamps), AC-07-1 / TH-05 (Stop), UC-41 (tools).
- Never edit `vendor/`. The trial folder and `PREV` folders are read only.

## Review Focus

1. **A job that does not denoise** (`denoise` off, or a stopped job) gets no `sharpness` property and renders exactly as before → Task 1's settings test.
2. **The CPU fallback** must get the same setting as the GPU → Task 1's settings test runs both.
3. **A light whose `radius_m` is 0** (or tiny): no mesh qualifies as its bulb, the floor sphere is drawn, nothing raises → Task 3.
4. **A source sitting on a bulb-sized mesh and a shade-sized mesh at once:** only the bulb-sized one glows; the shade stays as drawn → Task 3.
5. **A `LoadStopped` raised from inside planning** must stop the load, not be swallowed by the planning-error guard as a "planning failed" note → Task 2.

---

### Task 1: The denoiser blends none of the raw film back; renderer 0.6.0

**Model:** sonnet. One setting with tests that prove LuxCore honours it.

**Files:**
- Modify: `config/tunables.json` (`"render"`: add `"denoiseSharpness": 0.0`)
- Modify: `render-core/sunroom_render/engine.py` (`RenderJob._settings`, the `if denoise:` block near line 417)
- Modify: `render-core/sunroom_render/__init__.py`, `render-core/pyproject.toml` (0.5.0 → 0.6.0)
- Modify: `docs/decisions.md` (one row), `docs/scene-contract.md` §9 (the "Renderer requirement" paragraph on denoising) and §13 ("Night grain": one sentence that the grain figures before Plan 5 include the raw blend)
- Test: `render-core/tests/test_engine.py`

**Interfaces:**
- Produces: the LuxCore property `film.imagepipelines.1.0.sharpness` = `tunables["render"]["denoiseSharpness"]` on every denoising job; renderer version "0.6.0" in `hello`.

- [ ] **Step 1: Write the failing settings test** in `test_engine.py`, using the existing helper `luxcore_settings`:

```python
def test_UC_20_the_oidn_step_takes_the_configured_sharpness():
    """LuxCore's INTEL_OIDN blends `sharpness` x (raw - denoised) back; the renderer sets it from config (0: none)."""
    assert CONFIG.tunables["render"]["denoiseSharpness"] == 0.0
    for gpu in (True, False):
        assert luxcore_settings(gpu=gpu, denoise=True).Get("film.imagepipelines.1.0.sharpness").GetFloat() == 0.0
        other = {**CONFIG.tunables, "render": {**CONFIG.tunables["render"], "denoiseSharpness": 0.1}}
        assert luxcore_settings(gpu=gpu, denoise=True, tunables=other).Get(
            "film.imagepipelines.1.0.sharpness").GetFloat() == pytest.approx(0.1)
        assert not any(name.endswith(".sharpness")
                       for name in luxcore_settings(gpu=gpu, denoise=False).GetAllNames("film.imagepipelines."))
```

- [ ] **Step 2: Write the failing effect test.** `test_UC_20_AC_20_1_the_denoised_image_holds_none_of_the_raw_film(tmp_path)`:
  - Scene: `build_scene(load_package(fixturegen.make_package(tmp_path / "pkg", sun=False)), tmp_path / "work", CONFIG)`.
  - Settings: `luxcore_settings(gpu=False, denoise=True)` plus pipeline 2 = `INTEL_OIDN` with `sharpness` 0.0 and pipeline 3 = `TONEMAP_LINEAR` scale 1.0 (the raw film), and three `RGB_IMAGEPIPELINE` film outputs for indices 1, 2, 3 under output numbers the job does not use. Override `batch.haltspp` to 16.
  - Render with `pyluxcore.RenderSession` to the halt; read the three buffers with `GetOutputFloat`.
  - Assert: `abs(p1 - p2).max() <= 1e-5 * p3.max()` (the job's pipeline equals pure OIDN), and `abs(p3 - p2).mean() > 0` (the raw film differs, so the test can fail).
  - Run the same with `tunables` whose `denoiseSharpness` is 0.1 and assert `p1 ≈ p2 + 0.1 * (p3 - p2)` within `1e-4 * p3.max()`: LuxCore honours the property, so the 0.0 case is not vacuous. (The brainstorm's check, `TRIAL\notes\diagnosis-scripts\sharpness_check.py`, did this and fitted 0.1000.)

- [ ] **Step 3: Run both; expect FAIL** (no `sharpness` property; the 0.0 case's `p1` differs from `p2`).
  Run: `render-core/.venv/bin/pytest -q render-core/tests/test_engine.py -k "sharpness or holds_none_of_the_raw_film"`

- [ ] **Step 4: Implement.** In `_settings`, inside `if denoise:`, set `film.imagepipelines.{LINEAR}.0.sharpness` to `float(self._config.tunables["render"]["denoiseSharpness"])`. Add the key to `config/tunables.json`. Bump both version strings to 0.6.0.

- [ ] **Step 5: Run the tests and the suite.** The two tests pass; `$SUITE` passes (`test_protocol` checks the two version strings agree). Then `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew test --tests '*ExportConfigTest*'` passes (the build packs the new key).

- [ ] **Step 6: Record.**
  - `docs/decisions.md` row (25 Nov): `render.denoiseSharpness` 0. Why: LuxCore's default 0.1 adds 10 % of the raw pixel back, so each firefly returns at a tenth of its strength; the trial's dot counts and detail figures (spec §1 item 3). Alternatives: more samples, a noise halt, a dot filter, lower clamps (spec §5).
  - `docs/scene-contract.md` §9 and §13 as listed above.

- [ ] **Step 7: Commit** — `The denoiser blends none of the raw film back: render.denoiseSharpness 0, renderer 0.6.0 (UC-20, AC-20-1)`.

### Task 2: Stop and errors during lamp planning

**Model:** sonnet. Control flow round two existing calls.

**Files:**
- Modify: `render-core/sunroom_render/scene_loader.py` (`build_scene`, `_add_lamps`)
- Test: `render-core/tests/test_engine.py` (Stop), `render-core/tests/test_lamp_glow.py` (planning error)

**Interfaces:**
- Consumes: `lamps.plan_lamps(pkg, tunables) -> (list[SourcePlan], list[Cover])`, `lamps.plan_glows(pkg, plans, covers, tunables) -> list[Glow]`, `LoadStopped`.
- Produces: `_add_lamps(scene, props, pkg, lux, texture_files, texture_peaks, tunables, mesh_lights, notes, should_stop: Callable[[], bool]) -> _Lamps`; the module constant `LAMP_PLANNING_FAILED = "lamps: planning failed ({error}); the lamps are drawn without their glow"`.

- [ ] **Step 1: Write the failing Stop test** in `test_engine.py`, parametrised over `"plan_lamps"` and `"plan_glows"`: `test_AC_07_1_a_stop_during_lamp_planning_ends_loading(tmp_path, probe, monkeypatch, step)`.
  - Follow `test_a_stop_between_textures_ends_loading`: wrap the named function on `scene_loader.lamps` so it calls `jobs[0].stop()` and then the real function.
  - The package has a lamp: `fixturegen.make_package(..., lamp_body="glass")`.
  - Assert: `events.phases() == ["loading"]`; `assert_stopped_before_rendering(done, ...)`; `cache.fingerprint is None`; and `scene_loader.GLOW_MAP_FILE` is not in the job's `lux/` folder (the stop is seen before anything glowing is written).

- [ ] **Step 2: Write the failing guard tests** in `test_lamp_glow.py`, using its helpers `lamp_package`, `properties`, `GLOW_OFF`, `GLOW_ON`:
  - `test_AC_11_4_a_lamp_planning_error_builds_the_glow_off_scene_and_says_so(tmp_path, monkeypatch, step)`, parametrised over `"plan_lamps"` and `"plan_glows"`. The named function raises `RuntimeError("boom")`. Assert the properties equal the `GLOW_OFF` build's; `(stats.lamp_covers, stats.lamp_bulbs) == (0, 0)`; and `LAMP_PLANNING_FAILED.format(error="RuntimeError: boom")` is in `stats.notes`.
  - `test_AC_11_4_a_stop_inside_lamp_planning_is_not_a_planning_error(tmp_path, monkeypatch)`. `plan_lamps` raises `LoadStopped`; `build_scene` raises `LoadStopped` (Review Focus 5).

- [ ] **Step 3: Run them; expect FAIL.** `render-core/.venv/bin/pytest -q render-core/tests/test_engine.py render-core/tests/test_lamp_glow.py -k "lamp_planning"`

- [ ] **Step 4: Implement.**
  - `build_scene` passes its `should_stop` to `_add_lamps`.
  - `_add_lamps` asks `should_stop()` before `plan_lamps`, after it, after `plan_glows`, and before each glow and each sphere bulb it defines. On yes it raises `LoadStopped`.
  - Only the two planning calls sit in the `try`. `except LoadStopped: raise` comes first. Then `except Exception as error`: append the note with `error=f"{type(error).__name__}: {error}"` and return `_Lamps(0, 0, {})`, before the glow map file is written.
  - Update `_add_lamps`' docstring.

- [ ] **Step 5: Run the tests and `$SUITE`; expect PASS.**

- [ ] **Step 6: Commit** — `Lamp planning asks Stop between its steps, and a planning error costs the glow, not the render (AC-07-1, TH-05, AC-11-4)`.

### Task 3: A mesh glows as a bulb only when it is bulb-sized

**Model:** sonnet. Measure first, then a small rule.

**Files:**
- Create: `docs/audit/plan5/bulb_mesh_sizes.py` (the measurement, kept so the figures can be made again)
- Modify: `render-core/sunroom_render/lamps.py` (`_plan_source`; add `_bounding_radius`)
- Modify: `config/tunables.json` (`"lamps"`: add `"bulbMeshRadiusFactor"`), `docs/decisions.md` (one row)
- Test: `render-core/tests/test_lamps.py`, `render-core/tests/test_lamp_glow.py`

**Interfaces:**
- Produces: `_bounding_radius(tris: np.ndarray) -> float`. It is half the diagonal of the axis-aligned bounding box of triangles `(T, 3, 3)`, in metres (world space, as `_Body.tris` holds them).
- Produces: `SourcePlan.bulb_mesh` holds only the sits-on primitives whose `_bounding_radius` is at most `lamps.bulbMeshRadiusFactor × light["radius_m"]`.

- [ ] **Step 1: Measure.**
  - `bulb_mesh_sizes.py` runs `lamps.plan_lamps` with today's tunables on every package of `PREV` (`<case>/gpu/scene.sh3d_render.json`) and of `PREV_CALIB`'s lamp homes.
  - It prints, for every source with a non-empty `bulb_mesh`, each bulb-mesh primitive's `_bounding_radius / radius_m`. For contrast, it prints the same ratio for the lamp bodies' primitives that are not bulb meshes.
  - **Pick** `bulbMeshRadiusFactor` = the larger of 2.0 and 1.5 × the largest bulb-mesh ratio, rounded up to a multiple of 0.5.
  - **Stop** if the largest bulb-mesh ratio exceeds 3.0. In that case a golden home already glows a shade-sized mesh as its bulb, and the check would change a look Suhayb passed (MT10). The coordinator asks Suhayb, naming the home, the lamp and its ratio, with a crop from `PREV`:
    - "Apply the check anyway"
    - "Keep that lamp glowing as today (raise the factor)"
    - "Stop and rethink"

- [ ] **Step 2: Write the failing tests** in `test_lamps.py`, with its helpers `load`, `plan`, `lamp_primitives`, `add_body_primitive`, `sphere`, `SETTINGS`, `tunables_with` on the `"sits-on"` fixture (ball radius 0.024 m, `radius_m` `fixturegen.LAMP_RADIUS_M` 0.0325):
  - `test_AC_11_4_a_shade_sized_mesh_the_source_sits_on_stays_as_drawn_and_gets_the_floor_sphere`. Start from a fixture body with no mesh within `lamps.sitsOnMax_m` of the source (check that `plan` gives `p.sits_on == ()`; `"bare"` is the likely one). Add a sphere of radius `(SETTINGS["bulbMeshRadiusFactor"] + 1) * LAMP_RADIUS_M` whose surface passes through the source. Assert `p.sits_on == (big,)`, `p.bulb_mesh == ()`, `p.bulb_radius_m == SETTINGS["bulbMinRadius_m"]`.
  - `test_AC_11_4_of_two_meshes_a_source_sits_on_only_the_bulb_sized_one_glows`: on the `"sits-on"` fixture, keep the ball and add the big sphere. Assert `p.bulb_mesh == (ball,)` (Review Focus 4).
  - `test_AC_11_4_a_light_of_radius_0_glows_no_mesh_and_draws_the_floor_sphere`: set `radius_m` 0 on the light. Assert `p.bulb_mesh == ()`, `p.bulb_radius_m == SETTINGS["bulbMinRadius_m"]`, and no exception (Review Focus 3).
  - In `test_lamp_glow.py`, `test_AC_11_4_a_shade_sized_mesh_a_source_sits_on_does_not_glow`: `glows_of(pkg)` has no glow on the big primitive.
  - The existing sits-on tests stay as they are and must still pass (0.024 ≤ factor × 0.0325).

- [ ] **Step 3: Run them; expect FAIL.** `render-core/.venv/bin/pytest -q render-core/tests/test_lamps.py render-core/tests/test_lamp_glow.py -k "sits_on or shade_sized or radius_0 or bulb_sized"`

- [ ] **Step 4: Implement.**
  - In `_plan_source`, `bulb_mesh` becomes the sits-on primitives that pass the size check (each primitive's triangles are `body.tris[body.owner == k]`), still only for kind `BULB` with `lamps.sitsOnGlows` on.
  - The existing branch `if sits_on_meshes: radius = bulbMinRadius_m` then covers the filtered-out case unchanged.
  - Add the tunable.

- [ ] **Step 5: Run the tests and `$SUITE`; expect PASS.** Re-run `bulb_mesh_sizes.py` and check that every source that had a bulb mesh in Step 1 still has the same one.

- [ ] **Step 6: Record** a `docs/decisions.md` row: the factor, the measured largest ratio and the contrast ratios, the rule from Step 1. Alternatives: comparing with the lamp body's size; glowing only the mesh's triangles near the source.

- [ ] **Step 7: Commit** — `A mesh a source sits on glows as its bulb only when it is bulb-sized (lamps.bulbMeshRadiusFactor) (AC-11-4)`.

### Task 4: The summary reports the dots and the light against the previous run; full-size noise crops

**Model:** sonnet. Two pixel definitions pinned below, two summary keys, crop entries.

**Files:**
- Modify: `render-core/tools/clean_check.py`, `plugin/tools/compare.py` (the summary, near the `grain` lines ~896, and the `--previous` code ~1053), `plugin/tools/look_crops.json`, `docs/requirements/review.md` §7
- Test: `render-core/tests/test_clean_check.py`, `plugin/tools/test_compare.py`, `plugin/tools/test_look_pages.py` (only if an existing test counts crops)

**Interfaces:**
- Produces: `clean_check.dot_mask(rgb8, step: int) -> np.ndarray` (bool, H×W). A pixel is a dot when the Rec. 709 luma of its codes (`clean_check.luma`) minus the median of its 5×5 neighbourhood (reflect padding, centre included) is greater than `step`. These are the brainstorm's dots, `TRIAL\notes\diagnosis-scripts\dotlib.py`.
- Produces: `clean_check.light_flat_mask(albedo) -> np.ndarray` (bool). Let `a` be the Rec. 709 luma of the linear albedo and `w` its 5×5 windows (reflect padding). The mask is `a > 0.5` and `w.max − w.min < max(0.1 × w.mean, 0.02)`.
- Produces in the summary: `dots[case] = {"frame16": int, "frame32": int, "lightFlat16": int | None}` (None without `measure.npz`). With `--previous`, also `againstPrevious[case] = {"meanLuminance": float, "emitters": float | None}`:
  - `meanLuminance` is the mean Rec. 709 luma of `final.npz`'s radiance over the previous run's.
  - `emitters` is the same ratio over the pixels where this run's `measure.npz` emission luma is above 0. It is None when there are no such pixels or no `measure.npz`.
  - **Neither key is a mark:** they are never in `failed`.

- [ ] **Step 1: Write the failing tests.**
  - `test_UC_41_a_dot_is_a_pixel_more_than_step_codes_above_its_5x5_median`: a grey 9×9 image with one pixel +17 and one +16. The `dot_mask(..., 16)` marks only the first.
  - `test_UC_41_light_flat_albedo_is_bright_and_even`: a white even patch passes; a white patch with a 0.1 step inside does not; a dark even patch does not.
  - In `test_compare.py`, following the existing summary tests' fixtures:
    - `dots` is present per case, with `lightFlat16` None when `measure.npz` is missing.
    - With `--previous`, `againstPrevious` gives 1.0 for identical runs and 1.02 for a run whose radiance is scaled by 1.02.
    - Neither key adds to `failed`.

- [ ] **Step 2: Run; expect FAIL.** Then implement in `clean_check.py` (NumPy only, `sliding_window_view`) and `compare.py`, and update the module docstring's list of figures.

- [ ] **Step 3: Add crops** to `look_crops.json`, each with rules `["IQ1", "IQ2", "IQ3"]` and a scale of 3 (as `test_AC_41_2_a_crop_may_set_its_own_scale` allows), boxes in 1024 × 768:
  - `e7n-wall-dots`: `example7-night`, [380, 10, 560, 150].
  - `e7-window-frame`: `example7`, [100, 0, 260, 120].
  - `mf-wall-dots`: `modern-flat`, a white wall about 160 × 120 px with no plant or picture. Choose it by looking at `PREV\modern-flat\gpu-auto.png`.
  - `mf-sofa-weave`: `modern-flat`, about 200 × 118 px of the foreground sofa's weave inside [0, 650, 760, 768].
  - Add `"IQ3"` to the existing `e7n-sofa` and `e7-sofa`.
  - `test_AC_41_2_every_crop_box_lies_inside_its_case_image` and the rulebook test must pass.

- [ ] **Step 4: Propose a bar** in `review.md` §7: dots on light flat-albedo surfaces (`dots[case].lightFlat16`) at most **100** per 1024 × 768 image at Standard. The evidence is the trial (with `sharpness` 0: 1, 20, 7 and 3; before: 1,584 to 13,891). It is marked "proposed, for Suhayb to take into the workbook or not". Task 6 adds the run's figures.

- [ ] **Step 5: Run `$SUITE`; expect PASS.** Commit — `compare.py reports the dots on flat white surfaces and the light against the previous run; full-size noise crops (UC-41, UC-20)`.

### Task 5: Install the branch renderer and run everything (Windows)

**Model:** haiku. Mechanical runs; Task 6 reads them.

- [ ] **Step 1: Install and check.**
  - `render-core/tools/install_windows.sh > <scratch>/install.log 2>&1` (a refusal: the coordinator asks Suhayb to close SH3D).
  - `render-core/.venv/bin/python render-core/tools/win_e2e.py > <scratch>/e2e.json`: exit 0, `hello` says 0.6.0.
- [ ] **Step 2: Timing and Stop.**
  - `.venv/bin/python plugin/tools/m3_check.py > <scratch>/m3.json`: exit 0.
  - `.venv/bin/python plugin/tools/m3_check.py --golden > <scratch>/m3-golden.json`: exit 0, `load_s` ≤ 10 s on every home. Record speckles and grain against Plan 4's (`docs/phase2-log.md`, Plan 4: 0, 9, 1, 0 and 2.3e-5, 2.0e-3, 1.2e-4, 0).
- [ ] **Step 3: Calibration.** `plugin/tools/windows_test.sh --select ComparisonWinTest --timeout 3600 -Dsunroom.calibration=true` (references cached), then `render-core/.venv/bin/python plugin/tools/compare.py --calibration > <scratch>/calib.json`. Note the run folder (`CALIB_RUN`).
- [ ] **Step 4: Comparison.**
  - `plugin/tools/windows_test.sh --select ComparisonWinTest --timeout 3600` (every reference cached).
  - Give `rent-A9` its 23 Nov package, as Plan 4 did (`docs/decisions.md`, row "Plan 4 keeps comparing `rent-A9` as it was on 23 Nov").
  - Then `render-core/.venv/bin/python plugin/tools/compare.py > <scratch>/compare.json`: exit 0, 14 cases, each lamp case with `gpu-noglow\`. Note the run folder (`RUN`).
- [ ] **Step 5: Summary and pages.**
  - `compare.py --summary RUN --previous PREV > RUN\summary-first.json` (exit 1 allowed).
  - `compare.py --summary PREV > <scratch>/prev-summary.json`, for PREV's `dots`.
  - `look_pages.py RUN --previous PREV --also CALIB_RUN`: exit 0.
- [ ] **Step 6: Report** in `<scratch>/task5.md`:
  - the folders (Windows and WSL paths)
  - per case: `dots` (new and PREV), `againstPrevious`, render s, notes
  - the `failed` list
  - the noise marks
  - the m3 figures
  - the calibration lamp rows

  Nothing in git changes.

### Task 6: Read the results against the anti-goals

**Model:** sonnet. Fixed bars; every miss is a stop, not a judgement.

**Files:** Modify `docs/phase2-log.md` (a new "Plan 5" section: the trial in brief with its folder, then these figures), `docs/requirements/review.md` §7 (the run's figures under the proposed bar).

- [ ] **Step 1: Light.** Every case's `againstPrevious.meanLuminance` lies in 0.99–1.01. **Stop** otherwise, with the case, its ratio and its whole frame against `PREV`'s.
- [ ] **Step 2: Bright points.** Every `emitters` ratio is at least 0.90, in the lamp cases and the calibration lamp homes (for those, measure `CALIB_RUN` against `PREV_CALIB` with the same definition). **Stop** otherwise, with crops of the bulbs and glows. Suhayb then chooses:
  - "Judge it in the verdicts (TM3, EX5, MT10)"
  - "Use a small sharpness instead (fix round)"
  - "Stop and rethink"
- [ ] **Step 3: Marks.**
  - `failed` holds only the 13 accepted marks of 25 Nov (`docs/phase2-log.md`, Plan 4, "For Suhayb's judgement"), each within noise of its accepted value.
  - Every `noise:<case>` mark passes.
  - The m3 figures pass their bars.
  - **Stop** on anything else.
- [ ] **Step 4: Dots.**
  - Tabulate `dots` per case, new against `PREV`.
  - The light-flat dots should fall as in the trial. A case that does not fall is reported with a crop; this is not a stop, the verdicts judge it.
- [ ] **Step 5: Write** the figures into the log's "Plan 5" section and review.md §7. Run `$SUITE`. Commit — `Read Plan 5's comparison: the dots, the light and the bright points against Plan 4 (UC-20, AC-20-1, UC-41)`.

### Task 7: Verdicts (coordinator)

- [ ] **Step 1: Ask** IQ2, IQ1, IQ3, MT9, MT11, MT5, TM3, EX5 and MT10, up to four per call. Each question carries:
  - the rule ID and what to look at (for IQ2: "zoom on the walls, the sofas and the window frames")
  - one line each on pass and fail
  - the page's complete Windows path (`RUN\look\6-quality.html#IQ2` and the like)
  - "compare with the GPU before column"

  Options: **Pass** / **Fail** / **Can't tell**. A free-text answer that is a question or a finding gets an answer, and then the same verdict is asked again (memory `verdict-pages-need-whole-frames`).
- [ ] **Step 2: Record** the answers in `RUN\verdicts.json`, as Plan 4 did.
- [ ] **Step 3: Act on fails.**
  - **IQ3 fails:** the blotches go back to the backlog with the research's next tools (spec §3). No fix round.
  - **Any other rule fails** (an anti-goal): **stop**. Suhayb chooses:
    - "Accept"
    - "Try a small sharpness (0.03) and judge again"
    - "Keep 0.1 (back out the change)"

    Only `render.denoiseSharpness` may change. Allow one fix round: re-render with Task 5's commands, then re-ask only the failed rules.

### Task 8: Records

**Model:** sonnet. Writing only; every figure comes from Tasks 3–7's files.

**Files:**
- Modify: `docs/phase2-log.md`. Complete "Plan 5": verdicts and his answers, a "For Suhayb's judgement" list.
- Modify: `docs/decisions.md`. One row for the verdict round.
- Modify: `CLAUDE.md`. The rows "Install renderer on Windows", "GPU Photo (use)" and "Render a scene (CLI)" say renderer **0.6.0**, and that the denoised image no longer blends the raw film back.
- Modify: `docs/superpowers/plans/2026-11-22-phase2-plan3-backlog.md`.
  - A "Plan 5 update" paragraph at the top.
  - Mark done: "Reduce bright dots", the three robustness items, and "Night grain under Neutral" if the figures show it.
  - Add:
    - the night-leather shine speckle (`INDIRECT_GLOSSY`, the trial's 160 of 178)
    - a trial of a looser `render.radianceClampNight` now that the denoiser no longer puts fireflies back
    - IQ3's next tools, if it failed
    - the LuxCore release that carries `firefly.sigma`
- Create: `docs/audit/2026-11-25-luxcore-noise-tools.md`. It is `TRIAL\notes\luxcore-research.md`, with a first-line status note: written by a research agent on 25 Nov 2026; source-code and binary-checked claims are marked [SRC]/[BIN], forum claims come from search snippets.
- Create: `docs/audit/luxcore-noise-tools/`, holding the trial's scripts (`TRIAL\scripts\*`) and the diagnosis scripts (`TRIAL\notes\diagnosis-scripts\*.py`, including `sharpness_check.py`).

- [ ] **Step 1: Write the records** listed above.
- [ ] **Step 2: Commit** in three commits: the log and decisions; `CLAUDE.md` and the backlog; the audit files.

### Task 9: Final checks and the hand-off (coordinator)

- [ ] **Step 1: Run the checks.**
  - `$SUITE`.
  - The three flaky tests alone once (`-k` on their names).
  - `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew test`.
  - Every check passes.
- [ ] **Step 2: Whole-branch review** by a fresh opus reviewer (superpowers:requesting-code-review) on `git diff main...HEAD`. Fix what it finds, each fix a commit with its test.
- [ ] **Step 3: Ask Suhayb** to merge: **Merge locally** / **Not yet**. Merge only on his OK, then tear down the worktree as above.
