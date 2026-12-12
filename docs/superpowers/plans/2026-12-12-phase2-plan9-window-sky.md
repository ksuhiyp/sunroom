# Window view and sky light: measure the light first (BL-165, CW6/LT3), then fix the windows (EX2, MT7) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Answer BL-165 with a cited clear-sky source and measure what drives CW6/LT3 (step L1, tools only, due 15 Dec 2026). Then fix the window view in the tone stage: the glass's reflection over the view (MT7) and the view's own exposure through a per-node window mask (EX2) (part W, renderer 0.11.0, plugin 0.4.2). The sky switch (L2) or the cited turbidity (L2′) is built only if L1's measurement says so.

**Architecture:** L1 adds three tools. `render-core/tools/daylight_check.py` renders an open white patch under `sun` and `sky2` on the WSL CPU, as `sky_by_elevation.py` does, and compares it with a cited source. A tools-only `render --sky-light physical` (renderer 0.10.4) puts `sky2` behind the sky marker. `plugin/tools/sky_arms.py` renders the baseline, arm T and arm S with light groups and reports CW6's figure. Part W has three pieces:
- **The window flag:** the exporter flags the glass of `HomeDoorOrWindow` pieces on a second glTF material instance (`extras.sh3d.windowGlass`). The renderer gives those materials `WINDOW_GLASS_ID` 4245, read from the `MATERIAL_ID` output the glass layer already uses.
- **Two new layers:** `final.npz` gains `window_mask` and `sky_reflection`.
- **`tone.display`:** gives the mask's pixels their own exposure and adds the reflection last.

**Tech Stack:** Python 3.13, numpy, pyluxcore 2.10.x (PATHCPU in WSL, PATHOCL on the Windows GPU), pytest; Java 11 (`--release 8`), Gradle, JUnit 5 (`windowsTest` for Java 3D); the comparison, light-group and verdict-page tools of `plugin/tools/`.

**Spec:** `docs/superpowers/specs/2026-12-12-phase2-plan9-window-sky-design.md` (approved 12 Dec 2026, `0b4bf12`).

## Global Constraints

- **The measurement blocks the sky switch (Suhayb, 12 Dec).** Tasks 15 and 16 run only on the outcome of Task 5. Task 5's decision is read on 16 Dec 2026 at the latest.
- **Versions:**
  - L1: renderer 0.10.4, tools only. The images of a render without `--sky-light` are unchanged.
  - Part W: renderer **0.11.0** and plugin **0.4.2**. `GpuPhotoController.MIN_RENDERER` stays “0.8.0”. `gate_check.MIN_RENDERER` becomes “0.11.0” and `gate_check.PLUGIN_VERSION` “0.4.2”.
  - L2: renderer **0.12.0**, with the preflight minimum “0.12.0”. L2′: a plugin bump, the renderer unchanged.
  - `__init__.py` `__version__` and `pyproject.toml` `version` are kept equal.
- **Sources:** no value is chosen by sweeping it against one verdict or one scene (spec §6, BL-135). Turbidity, N_d and the daylight band each come from a cited source, recorded in `docs/decisions.md`, and in `config/settings-ledger.json` before they ship. Without a citable source, stop and ask Suhayb.
- **The ledger:** every new tunable and every new module-level number of `render-core/sunroom_render` gets a record in `config/settings-ledger.json`. `python3 plugin/tools/settings_ledger.py` must stay silent.
- **No local tone mapping in the room.** The view exposure touches only the window mask's pixels (D5); the room keeps one exposure (D2). Open doorways stay at the room's exposure: a known gap, which goes to the backlog.
- **Night and calibration scenes:** they must not change. This is checked on the LuxCore scene and config properties (Task 7), not on pixels (BL-169).
- **`tone.referenceLuminance`** stays 124.09 unless the day homes' exposure moves by more than 0.1 EV. If it does, the figures go to Suhayb.
- **GPU runs:**
  - Runs go under `%LOCALAPPDATA%\Sunroom\compare\`, never `jobs\`.
  - Run nothing else on the machine during a GPU run.
  - Slim each run afterwards (glb, exr, preview, lux copies). A 30-case run is about 8.6 GB, and C: filled on 7 Dec.
- **Verdicts are Suhayb's:** blind, on whole frames, picture first, multiple choice, never naming a rule id. Claude's own look at a crop is recorded as `seen`.
- **Commits and branch:**
  - Commits are small, one concern each, ending with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
  - Branch `plan9-window-sky`, worktree `.claude/worktrees/plan9-window-sky`. Symlink its four ignored folders and `golden/local-scenes.json`. Give it its own `render-core/.venv` (never symlinked).
  - Merge only on Suhayb's OK.

**Plan decisions** (the spec leaves them to the builder; same intent):
- **D1. The window flag's form.** The spec says the flag goes “in the `SH3D_render` extension”. Materials live in the `.glb`, and their kind is already `extras.sh3d.kind` (contract §2). So the flag is `extras.sh3d.windowGlass: true` on a glass material. The JSON schema has no glTF material part, so the check is made in `validate_package.py` (Task 6), and contract §2 and §5 say that this extra is read for rendering.
- **D2. How arm S overrides the light.** It is a tools-only renderer flag, `render --sky-light physical` (renderer 0.10.4), as `--dark-glow` and `--light-groups` were before it. With the flag, by day, `_add_sky_texture` adds the marker but not the picture's light, and `_add_sky` adds `sky2` as for a `physical` home. This is exactly what L2 would make the default.
- **D3. CW6's figure.**
  - Each box's mean linear colour is read from `final.png` (what the eye sees), with the glass and sky pixels left out.
  - The shade's colour relative to the sun patch is r = shade ÷ sun per channel, rescaled to luminance 0.18; its Lab is `colorimetry.lab_from_rgb(r)`.
  - An arm's figure is `delta_e2000(Lab_arm, Lab_baseline)`, each Lab being the mean of the four seeds' r. From it, subtract the seed noise: the mean pairwise ΔE00 of the baseline's four seeds.
  - A pure brightness change between shade and patch cancels out; a colour change does not.
- **D4. Where the CW6 boxes are.** The bank's own CW6 boxes are on `example7-dof` (`dof-shade`), and they are used there. On `example7-low-sun`, `example7` and `modern-flat` the boxes are placed by a fixed rule on the baseline's first seed (Task 4). A box then passes `subject_check` (`sun-patch`), and Claude looks at its crop (`seen`).
- **D5. The scene check.** Both dumps are made from the same new packages: one with main's renderer and one with the branch's. The only difference allowed in part W is the `.id` of the window-glass materials, 4244 → 4245, which only labels a film output. A re-exported package renumbers materials, so the exporter's half is checked by its own tests (Task 6), not by the dump.
- **D6. The window coverage.** `MATERIAL_ID` is one id per pixel, and the film has no free `MATERIAL_ID_MASK` (the unlit layers hold it). So the coverage w is taken from the binary layer in two steps:
  - first closed with a 3 × 3 maximum, as the glass layer is (`engine.close_glass_layer`), so that preview holes are filled;
  - then averaged with a 3 × 3 box, so that the edge ramps over one pixel.

## Review Focus

1. **Grain back in the panes.** R comes from the denoised radiance at pixels the sky covers fully. There the denoiser leaves the glass's random pass-through as it is (the look fixes' C1: 18.5 levels on Example7's pane). Expected: on the comparison run, the `paneNoise` mark of `compare.py --summary` stays within `checks.paneNoiseMax`, as it is today. If it does not, stop and report. Test in Task 9 (CPU fixture: the pane's grain with R at most the grain without R plus 1 level); the GPU check is in Task 13.
2. **A glass material shared by a window and a table or a vase, or a window inside a furniture group.** Only the window's primitives get the flag, and only on their own copy of the material. A window nested in a `HomeFurnitureGroup` is still flagged. Test in Task 6 (`windowsTest`).
3. **Every reader of `GLASS_ID` also counts `WINDOW_GLASS_ID`.** A scene whose only glass is window glass still has `SceneStats.glass` true, and the white point still leaves that glass out. Test in Task 8.
4. **Old files and empty views:**
   - A `final.npz` without `window_mask` or `sky_reflection` (0.10.x and before) re-tones byte for byte as before.
   - A window whose every pixel is painted sky has no view pixel to meter. It gets no view exposure and no NaN.
   - Test in Task 10.
5. **A dim view, or a preview at few samples:**
   - The view is never exposed brighter than the room: the factor f is at most 1. A dusk or overcast view darker than the room keeps the room's exposure.
   - A preview at 4 samples, whose window mask has holes, is closed before it is used: no blotches in the pane.
   - Test in Task 10.

---

## Step L1: the daylight check and the two-arm measurement (tools only; due 15 Dec 2026)

### Task 1: The cited daylight source

**Files:**
- Create: `render-core/tools/daylight_source.json`
- Modify: `docs/decisions.md` (a row dated the day it is written: the source, its turbidity or Linke equivalent, the band)
- Test: `render-core/tests/test_daylight_check.py`

**Interfaces:**
- Produces: `daylight_source.json` = `{"citation": str, "url": str | null, "turbidity": {"value": float | null, "range": [lo, hi] | null, "linke": float | null, "note": str}, "band": {"diffuseShareRel": float, "duv": float, "source": str}, "rows": [{"elevation": deg, "diffuseShare": E_diff/E_glob, "direct": {"x", "y"}, "diffuse": {"x", "y"}, "global": {"x", "y"}}]}`. A row may give a chromaticity as null when the source has none for it; `band.source` says whether the band is the source's own spread or the defaults.

- [ ] **Step 1: Find the source.** It must be a published clear-sky model or measured series of diffuse and direct horizontal illuminance by solar elevation, with the chromaticity of daylight by elevation. Candidates are CIE 110-1994 / ISO 15469 with their cited fits, the CIE daylight locus with a measured CCT-by-elevation series, or a measured series. If no single source covers both illuminance and colour, two cited sources are allowed, each named for what it gives. Write its rows at 4°, 10°, 15°, 30°, 45° and 60°, and at the golden day cases' elevations where it tabulates them. Write the band **before any render**: the source's own stated spread, else ±25 % on E_diff/E_glob and Δuv 0.005 (spec §4.1). If nothing citable gives the chromaticity by elevation, stop and ask Suhayb.
- [ ] **Step 2: Write the failing test** `test_daylight_source_is_complete`:
  - every key above is present;
  - the elevations increase;
  - each `diffuseShare` is in (0, 1);
  - each x and y given is in (0.2, 0.5);
  - `band.diffuseShareRel` > 0 and `band.duv` > 0;
  - `citation` is not empty.
- [ ] **Step 3: Run it:** `render-core/.venv/bin/pytest -q -p no:cacheprovider render-core/tests/test_daylight_check.py`. Expected: FAIL (no file).
- [ ] **Step 4: Write the file and the decisions row.** Run the test again. Expected: PASS.
- [ ] **Step 5: Commit** (“BL-165: the cited clear-sky daylight source and its band, written before the check”).

### Task 2: `daylight_check.py`

**Files:**
- Create: `render-core/tools/daylight_check.py`
- Test: `render-core/tests/test_daylight_check.py`

**Interfaces:**
- Consumes: `daylight_source.json` (Task 1); `sunroom_render.colorimetry` (`cct_duv`; xy from its `_xyz`, made public as `xyz` if the tool needs it); `sky_factors.sun_elevation_deg`, `sky_factors.elevation_factor`; `contract.parse_package` for the packages.
- Produces:
  - `irradiance(light: str, elevation: float, turbidity: float, *, picture: bytes | None = None, gain: float = 1.0, samples: int, seed: int) -> np.ndarray` returns the horizontal irradiance's linear RGB, π × the mean film radiance of a horizontal kd-1 matte patch seen from above with nothing else in the scene. `light` is one of:
    - `"sun"`: LuxCore `sun` alone;
    - `"sky2"`: `sky2` alone;
    - `"picture"`: the `infinite` light of `picture` at `gain`, with `scene_loader.SKY_TEXTURE_TRANSFORMATION` and `SKY_TEXTURE_GAMMA`.
  - It uses PATHCPU at path depth 2, as `sky_by_elevation.py` does.
  - `row(elevation, turbidity, source_row, ...) -> dict` returns `{"elevation", "turbidity", "Edir", "Ediff", "diffuseShare", "direct": {"x","y","cct","duv"}, "diffuse": {...}, "global": {...}, "source": source_row, "agree": {"diffuseShare": bool, "direct": bool, "diffuse": bool, "global": bool}}`. Here E is the Rec. 709 luminance of the irradiance, and `agree` uses the band: |share/source − 1| ≤ `diffuseShareRel`, and Δuv to the source's xy ≤ `duv`. A null in the source gives null.
- CLI: `daylight_check.py --packages DIR [--turbidities 6,T] [--extra 10,30,45,60] [--samples 512] [--seed 1] --out FILE`. `DIR` is a comparison run's case root. It reads every day package's elevation, its `sun.turbidity` and, for a `texture` home, its picture and `texture.gain` × k(e), which gives the picture row per home. It writes one JSON report: the rows by elevation × turbidity, the picture rows, and `bandMisses` (the rows whose `agree` has a false). The exit code is 0 even with misses: a miss is a finding, not an error.

- [ ] **Step 1: Write the failing tests** (CPU, `--samples 64`):
  - `test_sun_irradiance_follows_the_sine_of_elevation`: the ratio of the 30° and 60° sun irradiances is sin 30°/sin 60° within 2 %.
  - `test_patch_is_lit_by_nothing_else`: with `light="sky2"` at −5° (below the horizon, `sky2` gain 0 through `twilight_factor`), the irradiance is 0.
  - `test_band_verdicts`: `row` with a source row whose share is 1.3 × the measured one and `diffuseShareRel` 0.25 gives `agree.diffuseShare` false; at 1.2 × it gives true.
  - `test_picture_row_uses_gain_and_factor`: a uniform grey 64 × 32 picture at gain g gives an irradiance proportional to g within 2 %.
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement** (no import from `sunroom_render.engine`; one scene per render, parsed from properties).
- [ ] **Step 4: Run them.** Expected: PASS in under 90 s.
- [ ] **Step 5: Run the check** on `%LOCALAPPDATA%\Sunroom\compare\20261209-180957-ground-tiles` and on the review homes' case root (`settings-20261206-211743\packages`): turbidities 6 and the source's value (or both ends of its range), extras 10, 30, 45 and 60. Write the report to `%LOCALAPPDATA%\Sunroom\compare\daylight-<yyyyMMdd-HHmmss>\report.json`.
- [ ] **Step 6: Record** in `docs/phase2-log.md`, under “Plan 9: window and sky”, a section “The daylight check (BL-165)”:
  - the table (elevation × turbidity: share, CCTs, Δuv to the source, agree);
  - the picture rows per home;
  - the answer to BL-165: does sky2 with the sun agree with the source, in colour and in brightness, and is turbidity 6 supported?
  - If sky2 misses the band, write “STOP: the figures go to Suhayb” (spec §4.2, last row).
- [ ] **Step 7: Commit** the tool, its tests and the log section (“BL-165: daylight_check.py, sun and sky2 against the cited clear sky, colour included”).

### Task 3: `render --sky-light physical` (renderer 0.10.4, tools only)

**Files:**
- Modify:
  - `render-core/sunroom_render/__main__.py` (the flag `--sky-light {picture,physical}`, default `picture`);
  - `engine.py` (`RenderRequest.sky_light: str = "picture"`, passed to `build_scene`);
  - `scene_loader.py` (`build_scene(..., sky_light: str = "picture")`, passed into `_add_sky` and `_add_sky_texture`);
  - `__init__.py` and `pyproject.toml` (0.10.4).
- Test: `render-core/tests/test_sky_light.py`

**Interfaces:**
- Produces:
  - With `sky_light="physical"`, by day, a `texture` home gets `sun` + `sky2` exactly as a `physical` home does: `sky2` takes `twilight_factor` gain below the horizon, and no `SKY_TURBIDITY_NOTE`. The sky marker is still added, and `SceneStats.sky_picture` is still the picture's bytes. The picture's `infinite` light is left out by day and kept at night, with its night gain.
  - `renderer.log` records `sky light: physical`.
  - The protocol cannot ask for it. The scene cache is not keyed on it: a CLI render builds one scene in one process.

- [ ] **Step 1: Write the failing tests** (CPU, `fixturegen.make_package` with a sky picture, Draft):
  - `test_physical_sky_light_keeps_the_marker_and_the_view`: the day scene's properties hold `scene.lights.sky.type` `sky2`, `skymark`, and no `skytex`. `SceneStats.sky_picture` equals the picture's bytes, and `final.npz` has `sky_mask` and `sky_colour`.
  - `test_physical_sky_light_at_night_is_today`: a night package's scene properties with the flag equal those without it.
  - `test_default_is_unchanged`: without the flag, the day scene's properties equal those of `build_scene(...)` as called before this task (`skytex` present, no `sky2`).
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run them, then the whole suite:** `render-core/.venv/bin/pytest -q -p no:cacheprovider render-core/tests plugin/tools`. Expected: all pass but the known flakes (CLAUDE.md, Renderer tests), and `python3 plugin/tools/settings_ledger.py` is silent.
- [ ] **Step 5: Commit** (“Renderer 0.10.4: render --sky-light physical, sky2 behind the sky marker, tools only (BL-165, arm S)”).

### Task 4: `sky_arms.py`: the arms and CW6's figure

**Files:**
- Create: `plugin/tools/sky_arms.py`, `plugin/tools/cw6_boxes.json`
- Modify: `plugin/tools/light_groups.py` (`render_command` and `render_case` gain `extra: Sequence[str] = ()`, appended to the command)
- Test: `plugin/tools/test_sky_arms.py` (added to `gate_check.PYTEST_FILES`)

**Interfaces:**
- Consumes:
  - `light_groups.render_case(..., extra=...)`;
  - `light_groups.report(groups, albedo, boxes)`, with the shade box as `under` and the sun box as `open`; its same-material check guards the pair;
  - `colorimetry.lab_from_rgb`, `colorimetry.delta_e2000`;
  - `subject_check` for `sun-patch`.
- Produces:
  - `arm_package(source: Path, out: Path, arm: str, turbidity: float | None) -> Path` copies a case's package. For `"T"` it sets `environment.sun.turbidity` in the copy's JSON to `turbidity`. `"S"` and `"base"` are copied as they are.
  - `ARM_FLAGS = {"base": [], "T": [], "S": ["--sky-light", "physical"]}`.
  - `place_boxes(measure: Path, final_png: Path, size: int = 48) -> dict` places two square boxes of `size` px, on pixels where `measure.npz` `glass` is 0 and `final.npz` `sky_mask` is 0 (or absent):
    - `sun`: where `group_sun` ÷ the sum of groups is ≥ 0.5 on every pixel;
    - `shade`: where that share is ≤ 0.05, on the same albedo (the mean `albedo` within 0.02 per channel of the sun box's), nearest to the sun box.
    - It returns `{"shade": [x0,y0,x1,y1], "sun": [...]}`, or raises ValueError naming what is missing.
  - `relative_colour(png: Path, boxes: dict, mask: np.ndarray) -> np.ndarray` is D3's r, rescaled to Y 0.18.
  - `figure(base: list[np.ndarray], arm: list[np.ndarray]) -> dict` returns `{"dE": float, "noise": float, "net": max(dE − noise, 0), "visible": net ≥ 3.0}`. The floor is `FLOOR_DE00 = 3.0`, the settings review's threshold (`delta_e.visible_share`'s default), defined once in `sky_arms.py` with that source.
  - CLI:
    - `sky_arms.py run --cases-root DIR --cases ID,... --out FOLDER --turbidity T [--seeds 1,7,11,17] [--preset standard]` renders each case × arm × seed with `--measure --light-groups --seed N` (+ the arm's flags) into `FOLDER/<case>/<arm>/seed-<N>/`. `modern-flat` gets base and T only (it is `sky2` already).
    - `sky_arms.py report FOLDER --boxes plugin/tools/cw6_boxes.json` writes `FOLDER/report.json`. Per case and arm it holds `figure`, the light-group shares on each box (`light_groups.report`'s `shareUnder`/`shareOpen` by group), and `bounceShareShade` (`INDIRECT_DIFFUSE` ÷ (`DIRECT_DIFFUSE` + `INDIRECT_DIFFUSE`) over the shade box, from `measure.npz`). It also holds `decision`, Task 5's table read mechanically: `"L2"`, `"L2+T"`, `"L2prime"`, `"none"`, or `"stop"` when Task 2's report has band misses for `sky2` (pass `--daylight REPORT`).
  - `cw6_boxes.json` = `{"<case>": {"shade": box, "sun": box, "placedBy": "rule"|"bank", "seen": date|null}}`. `example7-dof` takes the bank's `dof-shade` boxes (A shade, B sun).

- [ ] **Step 1: Write the failing tests:**
  - `test_arm_T_changes_only_the_turbidity`: the copy's JSON differs from the source's only at `environment.sun.turbidity`, and the `.glb` is byte-equal.
  - `test_relative_colour_cancels_brightness`: a synthetic PNG whose shade box is the sun box × 0.3 gives r with xy equal to the sun's own ratio of 1 (grey), so the figure against a ×0.5 shade is `dE` < 0.1.
  - `test_relative_colour_sees_a_hue_shift`: shade = sun × (0.3, 0.3, 0.36) against shade = sun × 0.3 gives `dE` > 3.
  - `test_figure_subtracts_the_seed_noise`: base seeds with pairwise ΔE00 of 1.0 and an arm at ΔE00 3.5 give `net` 2.5 and `visible` false.
  - `test_place_boxes_needs_both_light_kinds`: a `measure.npz` with no sun group raises ValueError naming `sun`.
  - `test_decision_table`: each row of spec §4.2 mapped from the figures (S ≥ floor → `L2`; S and T ≥ floor → `L2+T`; only T → `L2prime`; neither → `none`; band misses → `stop`, whatever the arms say).
- [ ] **Step 2: Run them:** `render-core/.venv/bin/pytest -q -p no:cacheprovider plugin/tools/test_sky_arms.py`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run them.** Expected: PASS. Run `plugin/tools/test_light_groups_report.py` too. Expected: PASS (the `extra` default changes nothing).
- [ ] **Step 5: Commit** (“sky_arms.py: the baseline, turbidity and sky2 arms with CW6's relative colour and the light shares (CW6, BL-165)”).

### Task 5: Run L1 and read the decision

- [ ] **Step 1: Install renderer 0.10.4** on Windows (`render-core/tools/install_windows.sh`; it refuses while a renderer runs). Check that `hello` says 0.10.4.
- [ ] **Step 2: Render** the arms with `sky_arms.py run`:
  - on `example7-dof`, `example7-low-sun`, `example7` and `modern-flat` from the ground-tiles run's case root;
  - `--turbidity` set to the source's value (Task 1; if the source supports 6, arm T is skipped and the report says so);
  - into `%LOCALAPPDATA%\Sunroom\compare\sky-arms-<yyyyMMdd-HHmmss>\`.
  Expected: 4 seeds × (3 arms × 3 cases + 2 arms × modern-flat) = 44 renders, all `done` on the GPU.
- [ ] **Step 3: Place the boxes.** Run `place_boxes` on each rule-placed case's base seed 1. Write `cw6_boxes.json`. Run `eye_questions.py`'s subject check for `sun-patch` on each sun box. Look at every crop and record `seen`. If a case gets no valid pair, drop it from the figure with the reason in the report; `example7-dof`'s bank boxes stay.
- [ ] **Step 4: Report:** `sky_arms.py report FOLDER --boxes plugin/tools/cw6_boxes.json --daylight <Task 2 report>`. Slim the folder.
- [ ] **Step 5: Record** in `docs/phase2-log.md` (“Plan 9: window and sky”, “The two arms (CW6)”):
  - the figures per case and arm (dE, noise, net, visible);
  - the light shares on the shade box, and whether the shade is bounce-dominated;
  - Modern Flat's figures, as the IQ6 case;
  - the decision.
  Also record in `docs/decisions.md`: the turbidity's verdict (kept with its citation, or the cited value proposed).
- [ ] **Step 6: Commit** the boxes file and the records (“CW6, BL-165: the two-arm measurement and its decision”).
- [ ] **Step 7: Take the decision to Suhayb** (by 16 Dec 2026). Give the table, the figures, and the tasks the decision opens (Task 15, Task 16, both, or neither), as one multiple-choice question: “Go with the measured outcome / Hold part L / Other”. Part W goes on meanwhile; it does not wait for the answer.

---

## Part W: the windows (EX2, MT7); renderer 0.11.0, plugin 0.4.2

### Task 6: The exporter flags window glass per node (plugin 0.4.2)

**Files:**
- Modify:
  - `plugin/src/main/java/sh3dgpu/exporter/MaterialMapper.java`: `public static void markWindowGlass(Map<String, Object> material)` puts `windowGlass: true` into `extras.sh3d` of a material whose `extras.sh3d.kind` is `"glass"`, and does nothing for any other kind.
  - `SceneExporter.java`: `mesh(..., boolean windowGlass)` → `primitive(..., boolean windowGlass)`, which calls `markWindowGlass` before `glb.addMaterial`. Its value is `piece instanceof HomeDoorOrWindow` for the piece whose node is walked, groups flattened. `GlbWriter`'s map-equality dedupe then keeps the flagged copy apart.
  - `plugin/build.gradle.kts` (0.4.2).
  - `plugin/tools/validate_package.py`: a material with `extras.sh3d.windowGlass` must have `kind` `"glass"`, else the package fails, with a `windowGlass` count per package in the JSON line.
  - `docs/scene-contract.md` §2 (the `extras.sh3d` row: `windowGlass` is read for rendering) and §5 (the window flag, per node, additive; an older renderer ignores it).
- Test:
  - `plugin/src/test/java/sh3dgpu/exporter/MaterialMapperTest.java` (`markWindowGlass`);
  - `plugin/src/windowsTest/java/sh3dgpu/exporter/SceneExporterWinTest.java`;
  - `plugin/tools/test_validate_package.py` (create if missing; else add to the existing test of `validate_package.py`).

**Interfaces:**
- Produces: in the `.glb`, the glass of a door or window is a material with `extras.sh3d = {kind: "glass", windowGlass: true}`. The same glass on any other piece keeps `{kind: "glass"}`.

- [ ] **Step 1: Write the failing tests:**
  - `markWindowGlassFlagsGlassOnly`: a glass map gains the flag; a lit, unlit or mirror map is unchanged.
  - `windowsTest` `windowGlassIsFlaggedPerNode`: a home built in code holds a window, a glass table with the same `Material` values, and a window inside a `HomeFurnitureGroup`. After export, the two windows' glass primitives use materials with the flag; the table's uses one without it; the indices differ; and the two materials are equal apart from the flag.
  - `test_window_flag_on_a_non_glass_material_fails`.
- [ ] **Step 2: Run them:** `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew test`, `plugin/tools/windows_test.sh --select SceneExporterWinTest`, `.venv/bin/python -m pytest -q plugin/tools/test_validate_package.py`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run them, then the build:** `./gradlew build windowsTest validateTestPackages`. Expected: PASS, and `Sunroom-0.4.2.sh3p`.
- [ ] **Step 5: Commit** (“Plugin 0.4.2: the glass of doors and windows is flagged per node, extras.sh3d.windowGlass (EX2)”).

### Task 7: `scene_props.py`: the night and calibration check

**Files:**
- Create: `render-core/tools/scene_props.py`
- Modify (only if needed): `render-core/sunroom_render/engine.py`. If `Job._settings` cannot be called without a session, extract its body into a module function `render_settings(...)` with the same output and keep `_settings` calling it. This is a refactor: no property changes.
- Test: `render-core/tests/test_scene_props.py`

**Interfaces:**
- Produces:
  - `dump(package: Path, preset: str = "standard") -> dict[str, object]` returns the LuxCore scene properties (`build_scene(...)[0].ToProperties()`) and the job's config properties for the package (as the engine builds them for that preset, `device` cpu, a fixed folder), keyed by property name. Every absolute path is replaced by `<work>/<name>`.
  - CLI:
    - `scene_props.py dump --out FILE PACKAGE...` writes `{package: props}`.
    - `scene_props.py diff A B [--allow KEY_REGEX ...]` prints each differing key with both values, and exits 1 when a difference matches no `--allow`.
  - The old dump is made with main's checkout and venv (`/home/suhayb/repos/sh3d/render-core/.venv/bin/python <worktree>/render-core/tools/scene_props.py ...`). The tool imports `sunroom_render` from whichever venv runs it.

- [ ] **Step 1: Write the failing tests:**
  - `test_dump_is_stable`: two dumps of one fixture package are equal.
  - `test_dump_has_no_absolute_paths`: no value holds the work folder's path.
  - `test_diff_allows_only_what_is_named`: two dicts that differ at `scene.materials.m3.id` exit 0 with `--allow 'scene\.materials\.m3\.id'` and 1 without it.
- [ ] **Step 2: Run them.** Expected: FAIL. **Step 3: Implement.** **Step 4: Run them.** Expected: PASS.
- [ ] **Step 5: Commit** (“scene_props.py: dump and diff a package's LuxCore scene and config properties (spec §5)”).

### Task 8: The window id and the window layer in the renderer

**Files:**
- Modify:
  - `render-core/sunroom_render/materials.py`: `WINDOW_GLASS_ID = 4245` with a ledger `code:` record. `material_props` gives a material drawn as glass with `extras.sh3d.windowGlass` that id, and every other drawn glass `GLASS_ID`.
  - `scene_loader.py`: the glass materials are those of either id; `SceneStats.window_glass: bool = False` (a drawn primitive has window glass).
  - `engine.py`:
    - `read_light_layers` builds the glass layer from `ids ∈ {GLASS_ID, WINDOW_GLASS_ID}`;
    - `LightLayers.window: np.ndarray | None` is `window_coverage(ids == WINDOW_GLASS_ID)` when the scene has window glass;
    - new `window_coverage(layer) -> np.ndarray`: `close_glass_layer`, then a 3 × 3 box mean, float32 (D6);
    - the preview and final images carry it.
  - `linear_image.py`: `window_mask` (height, width) float32, optional, after `sky_glow` in the dataclass and in `_LAYERS`.
  - Grep `render-core/sunroom_render` and `plugin/tools` for `GLASS_ID` and `glass-id`: every other reader of the id counts both ids.
- Test: `render-core/tests/test_window_layer.py`

**Interfaces:**
- Produces: `LinearImage.window_mask` (None for a scene without window glass, and in every older file); `engine.window_coverage`; `materials.WINDOW_GLASS_ID`.

- [ ] **Step 1: Write the failing tests** (CPU, fixture packages; `fixturegen.make_package` gains `window_glass: bool = False`, which flags the fixture's window material):
  - `test_window_glass_gets_its_own_id`: `material_props` of a flagged glass gives 4245, and unflagged gives 4244.
  - `test_only_window_glass_scene_still_has_glass`: a fixture whose only glass is flagged has `SceneStats.glass` and `window_glass` true. In the white point's glass layer, its pane pixels are 1.
  - `test_window_mask_covers_the_pane_only`: on a day render, `final.npz` `window_mask` is ≥ 0.99 inside the pane's box, shrunk by 2 px, and 0 at 3 px or more outside it.
  - `test_window_coverage_fills_preview_holes`: a binary pane with 15 % of its pixels missing at random gives coverage ≥ 0.99 inside, shrunk by 2 px.
  - `test_unflagged_package_has_no_window_mask`: the old fixture's `final.npz` has no `window_mask`.
- [ ] **Step 2: Run them.** Expected: FAIL. **Step 3: Implement.** **Step 4: Run them, then the whole suite.** Expected: PASS but the known flakes; the ledger is silent.
- [ ] **Step 5: Commit** (“Renderer: window glass gets material id 4245 and final.npz a window_mask layer (EX2)”).

### Task 9: The glass's reflection over the view (MT7)

**Files:**
- Modify:
  - `render-core/sunroom_render/sky_layers.py`: `rebase_on_denoised` returns the background it used, (height, width, 3) float64, 0 where the sky is not. Its callers that ignore it are unchanged.
  - New `sky_reflection(mask: np.ndarray, emission: np.ndarray, radiance: np.ndarray, background: np.ndarray | None) -> np.ndarray`. It returns R = max(radiance − emission − background, 0) where mask > 0, with `background` None meaning (preview, undenoised) R = max(radiance − emission, 0) at mask == 1 and 0 at 0 < mask < 1, whose background already holds it. Elsewhere R is 0; the result is float32.
  - `engine.py`: the final takes `emission` (EMISSION at the sky's pixels, before the rebase) and the rebase's background. The glow's pixels use radiance − G, as the rebase does. The preview passes None. The result is `LinearImage.sky_reflection`.
  - `linear_image.py`: `sky_reflection` (height, width, 3) float32, optional, after `window_mask`.
  - `tone.py`: R is white-balanced with M and exposed with the room's `scale`. It is added with `_add_the_glow`'s formula after the window pixel is toned (after the painted sky, the glow and the view exposure). Only the pixels where R > 0 are touched.
- Test: `render-core/tests/test_sky_reflection.py`

**Interfaces:**
- Consumes: `LinearImage.window_mask` (Task 8) only for the order of steps (the reflection is added last).
- Produces: `sky_layers.sky_reflection`, `LinearImage.sky_reflection`.

- [ ] **Step 1: Write the failing tests:**
  - `test_reflection_formula`: synthetic arrays, with mask 1 / 0.5 / 0, radiance, emission and background given, return the spec's R exactly. A negative remainder gives 0.
  - `test_preview_partial_pixels_keep_it_in_the_background`: with `background` None, R is 0 where 0 < mask < 1.
  - `test_no_reflection_tones_byte_for_byte`: an image with `sky_reflection` None, and one with it all 0, tone equal to today's `display` (pinned against `final.png` of a fixture rendered before this task, kept under `render-core/tests/data/`).
  - `test_bright_object_reflects_in_the_pane` (CPU fixture, day, sky picture, window glass, an emissive panel facing the window from inside): R's mean luminance in the panel's reflection box is above 10 × its mean in a pane box with nothing in front, and the toned pane is brighter there than in today's image.
  - `test_reflection_adds_no_pane_grain` (Review Focus 1; same fixture, High, denoised): the pane box's `clean_check.pane_noise` with R is at most that without R + 1.0 level.
- [ ] **Step 2: Run them.** Expected: FAIL. **Step 3: Implement.** **Step 4: Run them, then the whole suite.** Expected: PASS but the known flakes.
- [ ] **Step 5: Measure the split where glass tints S** (spec §3.1). On the CPU fixture, render a variant with a tinted glass (`kt` (0.7, 0.85, 0.8)). Report the mean of R in the empty-pane box (expected about 0: the tint did not leak into R) and in the panel box. On the GPU (installed after Task 13's bump; or with the renderer's Python as `lens_check.py` is run), report the same for `example7-pendant-day`'s `p7-door-shine` box. Write the figures in `docs/phase2-log.md` (“Plan 9: window and sky”, “The reflection”). If R in the empty pane is above 5 % of S there, stop and report: the tint leaks.
- [ ] **Step 6: Commit** (“Renderer: the glass's reflection is kept over the painted sky, sky_reflection in final.npz (MT7)”).

### Task 10: The window view's own exposure (EX2)

**Files:**
- Modify:
  - `config/tunables.json`: `tone.windowViewStops` (N_d).
  - `config/settings-ledger.json`: its record, group 2 (photo stage), with its source.
  - `render-core/tests/test_config.py` if needed.
  - `render-core/sunroom_render/tone.py`: `view_factor(...)` and its step in `display`; `record` gains `viewFactor`.
  - `docs/decisions.md`: N_d and its source.
- Test: `render-core/tests/test_view_exposure.py`

**Interfaces:**
- Consumes: `LinearImage.window_mask` (Task 8), `sky_reflection` (Task 9).
- Produces: `tone.view_factor(scaled: np.ndarray, window: np.ndarray, sky_coverage: np.ndarray | None, scale: float, room_average: float, tunables: dict) -> float`. Here f = min(1, 2^N_d × room_average ÷ L_v), and L_v = `log_average_luminance(scaled / scale, tunables, exclude=...)` over the pixels with w ≥ 0.5 and s < 0.5. The excluded pixels are those with w < 0.5 or s ≥ 0.5. With no such pixel, or a non-finite L_v, f = 1. `room_average` is the L̄ that `exposure_for` was given (the incident reading, or the reflected one). In `display`, after the sky take-out and the un-weighting and before the curve, `scaled *= (1 − w + w·f)[..., None]`. The painted sky (D) and the reflection (added last, at `scale`) are not touched. `record()["viewFactor"]` is f, or None without a mask.

- [ ] **Step 1: Find N_d's source.** It must be a citable photographic or architectural-photography source for how much brighter a window view is shown than the interior: a book or article with page or URL, giving stops or a ratio. Write it into `docs/decisions.md` and the ledger. If none can be cited, stop and ask Suhayb (multiple choice: a value he names, or hold EX2). Do not pick a value by looking at renders.
- [ ] **Step 2: Write the failing tests:**
  - `test_view_lands_N_d_above_the_room`: synthetic image with a room at L̄ 100 and a view at 10 000, N_d from the tunables: the view's exposed log-average = 2^N_d × scale × 100 within 1e-4 relative.
  - `test_view_is_never_brighter_than_the_room_exposure` (Review Focus 5): a view at 10 gives f = 1.
  - `test_room_pixels_keep_one_exposure`: every pixel with w = 0 is byte-equal to today's toning.
  - `test_all_painted_window_has_no_view_exposure` (Review Focus 4): w = 1 and s = 1 everywhere in the window give f = 1, no NaN, and an image byte-equal to today's.
  - `test_old_npz_retones_byte_for_byte` (Review Focus 4): a `final.npz` written by 0.10.3 (kept under `render-core/tests/data/`) re-tones to its own `final.png`.
  - `test_partial_window_pixels_blend`: at w = 0.5 the factor is (1 + f)/2.
  - `test_reflection_keeps_the_room_exposure`: R adds the same codes with and without the view exposure.
- [ ] **Step 3: Run them.** Expected: FAIL. **Step 4: Implement.** **Step 5: Run them, then the whole suite and the ledger check.** Expected: PASS but the known flakes; the ledger is silent.
- [ ] **Step 6: Commit** (“Renderer: the window view gets its own exposure, N_d stops above the room's grey card, never brighter than the room (EX2)”).

### Task 11: The horizon line in Example7's window

**Files:**
- Modify (only on the measurement's outcome): `render-core/sunroom_render/tone.py` (`_sky_colour`: D dimmed to srgb(f × lin(D)), f the view factor, after the paint factor).
- Test: `render-core/tests/test_view_exposure.py`

- [ ] **Step 1: Measure** on `example7` (CPU Draft, or the GPU once installed). In `e7-seam`'s box [190, 170, 345, 240], take each column's mean luma over the 3 rows just above the line where `sky_mask` falls below 0.5, and over the 3 just below it. Measure the same step in the sky picture itself along the same rays (`sky_colour` in the rows above, against the picture's colour 3 rows lower: SH3D's map past its horizon row). Report both steps, with and without the view exposure.
- [ ] **Step 2: Decide by the spec's rule:**
  - If the picture's own step accounts for the render's step within 3 codes, the line is in the picture. Report it in the log; nothing is softened.
  - Otherwise, write `test_painted_sky_follows_the_view_exposure` (D at w = 1 becomes srgb(f × lin(D)); at f = 1 it is unchanged, byte for byte). Then implement, run the test and the suite, and commit (“Renderer: the painted sky dims with the view exposure (EX2, the horizon line)”).
- [ ] **Step 3: Record** the figures and the decision in `docs/phase2-log.md`.

### Task 12: `window_figures.py`: EX2 and MT7 in figures

**Files:**
- Create: `plugin/tools/window_figures.py`
- Test: `plugin/tools/test_window_figures.py` (added to `gate_check.PYTEST_FILES`)

**Interfaces:**
- Produces: `figures(final_png: Path, npz: Path, mask: np.ndarray) -> dict`, which returns:
  - `viewPixels`;
  - `share250`: the share of the mask's pixels (w ≥ 0.5) at code 250 or above in every channel;
  - `contrast`: the standard deviation of the luma of `final.png` over the mask;
  - `reflectionShare`: Σ Y(R) ÷ Σ Y(radiance) over the mask; 0 without `sky_reflection`.
- CLI: `window_figures.py --new RUN --old RUN --cases ID,...` writes one JSON object per case, `{"new": figures, "old": figures}`. Both runs are measured over the **new** run's `window_mask`, since an old run has none. A case without a mask is listed with a note.

- [ ] **Step 1: Write the failing tests:** a flat-white synthetic view gives `share250` 1 and `contrast` 0; a checkerboard view gives `share250` 0 and `contrast` > 50; an npz without `sky_reflection` gives `reflectionShare` 0; a case with no mask gets the note.
- [ ] **Step 2: Run them.** Expected: FAIL. **Step 3: Implement.** **Step 4: Run them.** Expected: PASS.
- [ ] **Step 5: Commit** (“window_figures.py: the view's clipped share and contrast, the reflection's share (EX2, MT7)”).

### Task 13: Release part W (renderer 0.11.0) and measure it

**Files:**
- Modify:
  - `render-core/sunroom_render/__init__.py` and `pyproject.toml` (0.11.0);
  - `plugin/tools/gate_check.py` (`MIN_RENDERER` “0.11.0”, `PLUGIN_VERSION` “0.4.2”, and their tests);
  - `docs/scene-contract.md` §13 (the reflection, the view exposure, `window_mask`, `sky_reflection`, `viewFactor`);
  - `docs/protocol-v1.md` only if `done.exposure` gains `viewFactor` (it does not need to: the tone record has it).

- [ ] **Step 1: Bump and test:** the versions, `gate_check` and its tests. `render-core/.venv/bin/pytest -q -p no:cacheprovider render-core/tests plugin/tools` and `cd plugin && ./gradlew build`. Expected: PASS but the known flakes.
- [ ] **Step 2: Install** renderer 0.11.0 on Windows (`hello` says 0.11.0). Install plugin 0.4.2 is Suhayb's step: give him the CMD and PowerShell lines of the CLAUDE.md row, with `Sunroom-0.4.2.sh3p`. The comparison run below does not need it.
- [ ] **Step 3: Re-export the packages with 0.4.2:** `plugin/tools/windows_test.sh --select ComparisonWinTest --timeout 3600` (all 18 cases, SunFlow and YafaRay cached), then the calibration packages (`-Dsunroom.calibration=true`) and the review homes (`-Dsunroom.compare.review=true`).
- [ ] **Step 4: The scene check (spec §5, D5).**
  - Dump the night packages (`example7-night`, `modern-flat-night`, `modern-flat-night-ceiling-off`, `example7-lamps-night`, `alps-hotel-lamps-night`, and rent-A9 when its frozen copy is a night) and every calibration package. Make one dump with main's venv and one with the branch's (`scene_props.py dump`).
  - Then run `scene_props.py diff OLD NEW --allow 'scene\.materials\.[^.]+\.id'`, and check that every allowed difference is 4244 → 4245 on a material whose glTF material has `windowGlass`.
  - Expected: exit 0. Any other difference fails the task: stop and report.
- [ ] **Step 5: The comparison run:** `compare.py --tag window-view`, then `compare.py --summary RUN --previous %LOCALAPPDATA%\Sunroom\compare\20261209-180957-ground-tiles`. Expected:
  - every case is compared;
  - `paneNoise` stays within its bar on each case where it passed before (Review Focus 1);
  - the changed marks are listed with figures in the log.
  If a mark that passed now fails, stop and report.
- [ ] **Step 6: The figures:** `window_figures.py --new RUN --old <ground-tiles run> --cases example7,example7-pendant-day,rent-A9,<off-pack>`. `<off-pack>` is the review home, by day, with the most window-mask pixels in the new run. Also report Task 9's reflection figures on `p7-door-shine`.
- [ ] **Step 7: The reference luminance:** the median of `metered_luminance` over the run's golden day cases' `final.npz`, against 124.09. Part W changes no light, so expect 124.09 within 0.1 EV. If not, stop: the figures go to Suhayb.
- [ ] **Step 8: Records:**
  - `docs/phase2-log.md`, “Plan 9: window and sky”, part W: the run folders, the marks, the figures, the scene check, the reference.
  - `docs/decisions.md`: the split, the window flag (D1), the coverage (D6), N_d with its source, the reflection's order.
  - CLAUDE.md:
    - the renderer is 0.11.0 and the plugin 0.4.2 (the install row's file name);
    - the gate's minimums;
    - a row “Window and sky tools (Plan 9)” for `daylight_check.py`, `sky_arms.py`, `scene_props.py`, `window_figures.py` and `render --sky-light`.
  - `docs/backlog.html` (with `write_page_data`; `python3 docs/tools/check_pages.py` → `pages: ok`):
    - BL-141 and BL-113 updated (MT7's night half stays open);
    - BL-140 and BL-165 with L1's answer;
    - BL-104 moved to the white-balance rule;
    - new items: open doorways at the room's exposure (with figures), and any other finding.
  - `docs/roadmap.html` change-log line.
  Slim the run.
- [ ] **Step 9: Commit** (“Renderer 0.11.0: the window view's exposure and the glass's reflection; the gate needs 0.11.0 and plugin 0.4.2 (EX2, MT7)”) and the records commit.

### Task 14: Ask Suhayb: the window view and the door glass

**Files:**
- Modify: `plugin/tools/wb_pairs.py` (`build(..., text: str = TEXT)` and `--text`; the default unchanged)
- Test: `plugin/tools/test_wb_pairs.py`

- [ ] **Step 1: Write the failing test** `test_build_takes_a_question_text`: the bank's question text is the one given, and it is `TEXT` without `--text`. Run it (FAIL), implement, run it (PASS), and commit (“wb_pairs.py: --text, the question asked”).
- [ ] **Step 2: Build two blind pages** (whole frames, today = the ground-tiles run, new = Task 13's run), into `%LOCALAPPDATA%\Sunroom\compare\window-pairs-<date>-view\` and `...-glass\`:
  - **view:** cases `example7`, `rent-A9`, `<off-pack>`, with `--text "Which picture shows the view through the windows more naturally?"`;
  - **glass:** case `example7-pendant-day`, with `--text "Which picture shows the glass of the garden door more naturally?"`.
- [ ] **Step 3: Ask him.** Give him the Win+R paths of both `look\verdicts.html`; the answers download to `%USERPROFILE%\Downloads`. When he says they are done, run `wb_pairs.py answers` into each folder's `picks.json`, and record the picks in `docs/phase2-log.md` and on BL-141 and BL-113. A `today` pick on a case is a finding for the backlog, not a re-tune.

---

## Conditional: part L's change (only on Task 5's decision and Suhayb's go)

Do Task 15 when the decision is `L2` or `L2+T`, Task 16 when it is `L2prime` or `L2+T`, and Task 17 after either. With `none` or `stop`, none of them runs. The records then say so: the figures went to Suhayb, and CW6/LT3 return to him as a question about the subject (`none`) or about LuxCore's sky (`stop`).

### Task 15: Step L2, the sky switch (renderer 0.12.0)

**Files:**
- Modify:
  - `render-core/sunroom_render/scene_loader.py`: by day, `_add_sky` behaves as `sky_light="physical"` for every `texture` home. Keep the flag for the old behaviour as `--sky-light picture`, tools only, for comparisons; or remove it with Suhayb's OK.
  - `_add_sky_texture`: the `infinite` light at night only. An undecodable picture still gives the physical sky by day, with today's note.
  - Remove `sky.elevationFactors` and `sky.elevationFactorsTurbidity`: from `config/tunables.json` and their ledger records, with `SKY_TURBIDITY_NOTE`, the load-time `elevation_factor` check (keep the `twilight_factor` check), `sky_factors.elevation_factor` and `sky_factor` if they have no other reader, their tests, and `MOVED_CONSTANTS` if listed.
  - `sky.textureGain`'s ledger record: “read by the renderer for the night light only”.
  - `__init__.py` and `pyproject.toml` (0.12.0); `gate_check.MIN_RENDERER` “0.12.0”.
  - `docs/scene-contract.md` §7 (what `texture` means by day).
- Test: `render-core/tests/test_sky_light.py`

- [ ] **Step 1: Write the failing tests:**
  - `test_texture_home_is_lit_by_sky2_by_day`: no `skytex` by day, `sky2` present, marker present, `sky_picture` set.
  - `test_undecodable_picture_by_day_renders_the_physical_sky_with_the_note`.
  - `test_texture_home_at_night_is_unchanged`: the night properties are equal to 0.11.0's.
  - `test_elevation_factors_are_gone`: no key `sky.elevationFactors*` in the tunables, and the ledger check is silent.
- [ ] **Step 2: Run them** (FAIL). **Step 3: Implement.** **Step 4: Run them, then the whole suite, `./gradlew build` and the ledger.** Expected: PASS but the known flakes.
- [ ] **Step 5: Commit** (“Renderer 0.12.0: by day sky2 lights every home; the sky picture is the view (BL-165, CW6)”).

### Task 16: Step L2′, the cited turbidity (plugin bump)

**Files:**
- Modify:
  - `plugin/src/main/java/sh3dgpu/exporter/SunSky.java`: `TURBIDITY` is read from `ExportConfig`, with the citation in its comment.
  - `config/tunables.json`: `sky.sunTurbidity`, the source's value. Its ledger record is group 1 (translation), with the source.
  - `plugin/build.gradle.kts`: 0.4.3, or 0.4.2 if part W has not been released yet.
  - `ExportConfigTest`.
  - `docs/decisions.md`.
  - `docs/scene-contract.md` §7.
- Test: `plugin/src/test/java/sh3dgpu/exporter/SunSkyTest.java` (create if missing)

- [ ] **Step 1: Write the failing test** `turbidityComesFromTheConfig`: the exported `environment.sun.turbidity` equals `sky.sunTurbidity` of `config/tunables.json`. Run it (FAIL).
- [ ] **Step 2: Implement**, then run `./gradlew build windowsTest validateTestPackages`. Expected: PASS.
- [ ] **Step 3: Commit** (“Plugin: the sun's turbidity is the cited clear sky's, sky.sunTurbidity (BL-165)”).

### Task 17: Measure and ask part L

- [ ] **Step 1: Install** the new renderer and/or re-export the packages (Task 13 Steps 2–3).
- [ ] **Step 2: The scene check.** The night and calibration dumps against Task 13's must show **no** difference (`scene_props.py diff` with no `--allow`). For L2′ alone, the night packages' sun is off, so their turbidity has no effect; any difference still fails.
- [ ] **Step 3: The comparison run:** `--summary --previous <Task 13's run>`, with the marks listed. The reference luminance is checked as in Task 13 Step 7. If the day exposure moves by more than 0.1 EV, the figures go to Suhayb and 124.09 is kept until he decides.
- [ ] **Step 4: Ask Suhayb** with `wb_pairs.py build --text` on whole frames:
  - cases `example7-low-sun`, `tiny-flat-35m2`, and an off-pack home, by day;
  - one page asking “Which picture shows the shade beside the sunlit floor more naturally?”;
  - one page asking “Which picture's daylight looks more like a real day?” (IQ6).
  Record his picks.
- [ ] **Step 5: Records:** `docs/phase2-log.md` (part L), `docs/decisions.md`, CLAUDE.md (versions and the gate's minimum), and the backlog (BL-140, BL-165) with `check_pages.py` → `pages: ok`. Commit.

P2-9 has no plan checkpoint here: it is not done until its small items (LT1, IQ4, IQ8, BL-095) are (spec §5).
