# Phase 2 · Look Fixes Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The five things Suhayb named at Plan 2's checklist stop him switching from SunFlow no more: night grain gone, a day clamp that keeps daylight, the sky through windows at its own colour, a ceiling light that casts shadows, and shiny furniture that looks shiny; each judged side by side with SunFlow.

**Architecture:** A grain measure joins the speckle metric (Java `ImageMetrics` and NumPy `clean_check.py`, one definition). The renderer samples lights with LuxCore's direct-light cache and, only if needed, renders more samples when the sun is off. A film layer marks where the camera sees the sky picture and the tone step paints the picture's own colour there, as it does for unlit materials. The exporter writes SunFlow's ceiling sphere (`lights.ceiling[]`) and each lit material's specular colour (`KHR_materials_specular`); the renderer makes them a LuxCore `sphere` light and a `glossy2` with SunFlow's `uber` strength. Contract change: plugin and renderer 0.3.0, GPU Photo refuses an older renderer.

**Tech Stack:** Python 3.13 + pyluxcore 2.10.1 + NumPy + Pillow (`render-core`), pytest; Java 8 bytecode (JDK 11 toolchain), Gradle 9, JUnit 5; SH3D 7.6.1's `javaw.exe` and SunFlow for Windows tests and references.

**Spec:** `docs/superpowers/specs/2026-11-20-phase2-look-fixes-design.md` (approved 20 Nov 2026; §9 records Suhayb's `KHR_materials_specular` decision and Claude's calls). Binding where it is silent: the Phase 2 design, `docs/protocol-v1.md`, `docs/scene-contract.md`, Plan 2 as built (`docs/phase2-log.md`).

**Status:** approved by Suhayb on 20 Nov 2026. Execution: subagent-driven, on branch `phase2-look-fixes` in a worktree (set up as the memory `sh3d-worktree-setup` says); merge into `main` only with Suhayb's OK.

## Global Constraints

- pyluxcore **2.10.1** exactly; no new runtime dependency in `render-core` or the `.sh3p`; plugin bytecode `--release 8`; `j3d` only in `sh3dgpu.exporter`.
- Protocol stays **v1**, additive only.
- Versions: `render-core` **0.3.0** and plugin **0.3.0**; `GpuPhotoController.MIN_RENDERER = "0.3.0"`, so a 0.2.0 renderer gets “update the renderer”.
- Contract: `KHR_materials_specular` joins the glTF extension list (Suhayb, 20 Nov); `lights.ceiling[]` joins `SH3D_render`; a 0.3.0 renderer still reads Plan 2 packages (`lights.area` polygons, no specular).
- Bars from `config/thresholds.json`; proposed bars in `checks` of `config/tunables.json`; `tunables.json` holds **numbers only**.
- No light is scaled to match SunFlow's brightness; the sun's and the sky's light stay physical (gain 1, `sky.textureGain` 24281). Calibration matches SunFlow's *ratios* (contract §8). `lightUnits.kPoint_W` stays 240.
- `render.radianceClampNight` stays **1600**. Night renders take at most **2 ×** Plan 2's time at the same preset.
- TH-04 (preview gaps ≤ 1 s at 1024 × 768 Standard), TH-05 (Stop ≤ 2 s at 1024 × 768), AC-07-1 (VRAM back after every job) and the re-tone bar (`checks.retoneMax_s` 2) keep holding.
- A night render stays darker than the same home by day: Plan 2's bands bind, (a) day median 0.9–1.1 of SunFlow, (b) night 35–70 % of day.
- Never change the open home; no renders, golden homes or Suhayb's home in git; comparison output under `%LOCALAPPDATA%\Sunroom\compare\`, never `jobs\`; Windows tests keep to `sunroom.jobs`; non-ASCII folders keep working.
- Tests that prove a criterion are named or tagged with its id (UC-20, AC-12-3, AC-19-1, AC-31-1, T8, AC-10-1); commits name the ids; `package.properties` ASCII.
- SunFlow facts to copy, with citations: ceiling light PR:313–356 (sphere radius 20 cm, centre `room.getXCenter()/getYCenter()`, 25 cm under the ceiling height, radiance √area / 3); shiny materials PR:676–684, 1316–1336, 1369–1387 (`uber` for observer views at best quality: specular colour √Ks / 2, glossiness 10^(−ln s / ln 5)).

## Review Focus

1. **A home with a sky picture seen through a window and in a mirror:** the window shows the picture's colour; the mirror shows the physical reflection, not the composite (Task 3 test).
2. **Window frames and mullions over the sky:** partly covered pixels blend by coverage over the true background, no white halo (Task 3 test, as Plan 2's unlit edge test).
3. **An L-shaped room:** SunFlow's centre (`getXCenter/getYCenter`) can fall outside the floor; the sphere goes where SunFlow puts it, at that room's ceiling height minus 25 cm (Task 4 test pins it).
4. **A Plan 2 job re-toned after the upgrade** (`final.npz` without sky layers) and **a Plan 2 package rendered by 0.3.0** (`lights.area` polygons, no specular): both work as before (Tasks 3, 4, 5 tests).
5. **A lit material whose specular colour is black, or shininess ≤ 1:** no specular layer, it stays as Plan 2 renders it (Task 5 test).

---

### Task 1: The grain measure

**Files:**
- Modify: `plugin/src/testSupport/java/sh3dgpu/ImageMetrics.java`, `render-core/tools/clean_check.py`, `plugin/tools/compare.py` (`look_summary` reports grain per case), `config/tunables.json` (`checks.nightGrainOverDayMax`)
- Test: `plugin/src/test/java/sh3dgpu/ImageMetricsTest.java`, `render-core/tools/test_clean_check.py` (or where the speckle tests live), `plugin/tools/test_compare.py`

**Interfaces:**
- Produces: `ImageMetrics.grain(BufferedImage image) -> double` and `clean_check.grain(rgb8: np.ndarray) -> float`, one definition: Rec. 709 luma (0–255); 16 × 16 tiles; a tile is **flat** when the standard deviation of its 4 × 4-box-averaged luma is below 2 levels; per flat tile, the standard deviation of (luma − its 3 × 3 box mean); `grain` = the 90th percentile of that over flat tiles, in levels (0 when no tile is flat). The constants are the measure's definition (Javadoc/docstring), not bars.
- Produces: `compare.look_summary(...)["grain"] = {case: float}` and a `nightGrainOverDay` figure: max over night cases of grain / max over day cases of grain.
- Produces: `checks.nightGrainOverDayMax` = 1.0.

- [ ] **Step 1: Write the failing tests** (both languages, same cases): `UC_20_grainOfAFlatGreyIsZero`; `UC_20_grainOfGaussianNoiseFollowsSigma` (grey 128 + seeded Gaussian σ = 4 → grain within 3.0–4.5); `UC_20_edgesAreNotGrain` (a black/white checker of 32 px squares → 0: no tile is flat); `UC_20_javaAndNumpyAgree` (a deterministic image built the same way in both languages, grey 128 with a 1-px ±4-level checker: both tests assert the same pinned value, computed once and written into both tests). `test_compare.py`: `look_summary` on synthetic run folders reports `grain` per case and `nightGrainOverDay`.
- [ ] **Step 2:** Run them → fail.
- [ ] **Step 3:** Implement as the Interfaces say.
- [ ] **Step 4: Check the measure against Suhayb's eye** (no product change): run `grain` on the final run's `gpu-auto.png` of all eight cases (`C:\Users\Suhayb\AppData\Local\Sunroom\compare\20261120-165039`, read only). Expected: `modern-flat-night` above every day case (his no-go), day cases low. If it disagrees, adjust the tile rule (not the cases) and say so; record the eight values for the log.
- [ ] **Step 5:** `pytest`, `./gradlew test` pass. Commit: `Measure fine grain in flat areas (UC-20)`.

### Task 2: Night grain: light-sampling cache, then night samples

**Files:**
- Modify: `render-core/sunroom_render/engine.py` (`_settings`: light strategy; night halts), `config/tunables.json` (`render.nightSampleFactor`), `docs/scene-contract.md` §13 (as built)
- Test: `render-core/tests/test_engine.py`

**Interfaces:**
- Consumes: `clean_check.grain` (Task 1); `engine.radiance_clamp(tunables, sun)` (Plan 2).
- Produces: `_settings` writes `lightstrategy.type` = `"DLS_CACHE"` (code constant with its reason; its numeric parameters, if any are set, from `render.dlsCache.*` in tunables). `engine.night_halts(halts: _Halts, tunables: dict, sun: bool) -> _Halts`: sun on → unchanged; sun off → samples and time × `render.nightSampleFactor` (1 ≤ factor ≤ 2; 1 = off).

- [ ] **Step 1: Write the failing tests:** `test_UC_20_lights_are_sampled_through_the_cache` (the session's properties hold `lightstrategy.type` `DLS_CACHE`, day and night); `test_UC_20_night_halts_scale_only_without_sun` (factor 2: sun off doubles `batch.haltspp` and the time halt, sun on unchanged; factor 1: unchanged); `test_UC_20_each_job_takes_the_halts_its_package_asks_for` (two jobs on one renderer, sun on then sun off: each job's `batch.haltspp` follows its own package's sun flag).
- [ ] **Step 2:** Run → fail. **Step 3:** Implement.
- [ ] **Step 4: Measure** (Windows, branch renderer installed with `render-core/tools/install_windows.sh`): with `clean_check.py` (it copies packages; output `compare\clean-<ts>\`) on the final run's packages of `example7-night`, `modern-flat-night`, `rent-A9` and the five day cases, at Standard: grain, speckles, render time, before (Plan 2 settings) and after the cache. Then, only if a night case's grain is above `nightGrainOverDayMax` × the largest day grain: factor 1.5, then 2.0. Set `render.nightSampleFactor` to the smallest value that meets the bar (1 if the cache alone does). If 2.0 does not meet it: keep 2.0, stop and report the table (spec §6.1: Suhayb decides; no despeckle). Record the table for the log.
- [ ] **Step 5:** `render-core/.venv/bin/python plugin/tools/m3_check.py` on the reinstalled renderer: TH-04 largest gap ≤ 1 s, AC-07-1 delta within `checks`, stop ≤ TH-05. `pytest` passes. Commit: `Sample lights through LuxCore's cache and add night samples only as needed (UC-20)`.

### Task 3: The sky seen through windows at its own colour

**Files:**
- Create: `render-core/sunroom_render/sky_colour.py`
- Modify: `render-core/sunroom_render/engine.py` (film layer, read it, fill `LinearImage`), `render-core/sunroom_render/linear_image.py` (`sky_mask`, `sky_colour`), `render-core/sunroom_render/tone.py` (composite; `auto_ev` exclusion), `docs/scene-contract.md` §7 and §13
- Test: `render-core/tests/test_sky_colour.py`, `test_tone.py`, `test_engine.py`, `test_scene_loader.py`, `test_linear_image.py`

**Interfaces:**
- Consumes: the sky picture the renderer writes (`lux/sky.<ext>`) and its transformation `diag(1, −1, 1)` (Plan 2 Task 10); `engine.unlit_film_outputs` / `read_unlit_layers` as the pattern; `tone._unweight_background`, `_put_back_unlit`.
- **Step 1 is an experiment that picks the way.** Main way (A): a LuxCore 2.10.1 film output gives, per pixel, the coverage of camera paths that reach the environment directly or through architectural glass, and 0 for walls and for mirrors. Fallback (B): no such output.
- Produces (A): `LinearImage.sky_mask: np.ndarray | None` (H, W), `sky_colour: np.ndarray | None` (H, W, 3, sRGB 0–1), saved and loaded like the unlit layers (old `final.npz` files load with `None`). `sky_colour.sky_colour_image(equirect: np.ndarray, camera: dict, width: int, height: int) -> np.ndarray`: the picture's sRGB colour along each pixel's camera ray, with the same mapping as the `infinite` light (`diag(1, −1, 1)`; −X = the picture's centre, +Z its top row). Layers are written only when `sky.mode` is `texture` **and** `sun.enabled` is true (by day). `tone.display` composites the sky after the unlit layer, by coverage over the un-weighted background, through the glass tint where the path went through glass (if the output carries it; else untinted, say so); `auto_ev` leaves out pixels with `sky_mask ≥ 0.5` as it does unlit ones.
- Produces (B): `tone.filmic_preserving_hue(x: np.ndarray) -> np.ndarray`: the filmic curve on luminance, the RGB scaled by the ratio, the result clipped per channel with the hue kept; `display` uses it for `auto` and `filmic`. Applies to every image.

- [ ] **Step 1: Experiment (record the result in the commit message and the report).** With small CPU scenes from `fixturegen` (a room with an open window, a window of architectural glass, a mirror, a wall, under a test equirect): try `ALPHA`, a light group for the infinite light (`RADIANCE_GROUP`), and object/material id masks; pick the one whose value is ≈1 for the open window, ≥ 0.9 through architectural glass, 0 on the wall and 0 in the mirror. Commit a test that pins the chosen output's behaviour (`test_AC_12_3_the_sky_layer_marks_open_and_glazed_sky_only`). None works → way (B); say why.
- [ ] **Step 2: Write the failing tests (A):** `test_sky_colour.py`: an equirect with red at its centre, green at a quarter, blue in its top row: a camera along −X gets red, along −Y green, up blue (± 2 levels); `test_scene_loader.py`: `AC_12_3_the_window_shows_the_pictures_colour` (open and glazed windows show the picture's colour ± 2 levels after toning at −1, 0, +1 EV); `AC_12_3_the_rooms_light_is_unchanged` (floor patch within 1 % of Plan 2's render); `AC_12_3_window_frames_blend_without_a_halo` (Review Focus 2); `AC_12_3_a_mirror_shows_the_physical_sky` (Review Focus 1); `AC_12_3_no_sky_layer_at_night_or_without_a_picture`; `test_engine.py`: `test_final_npz_carries_the_sky_layers_and_retone_keeps_them`, `test_a_plan2_npz_still_retones` (Review Focus 4). **(B) instead:** `AC_12_3_a_bright_blue_keeps_its_hue` (a blue at 30 × the key: b/g ratio within 5 % of the input's after toning, max channel < 255), `AC_31_1_highlights_are_not_clipped_flat` still passes.
- [ ] **Step 3:** Run → fail. **Step 4:** Implement (A) or (B) as the Interfaces say.
- [ ] **Step 5:** `pytest` passes; the TH-04 frame-gap tests too (measure the extra cost per 1024 × 768 preview and put it in the report). Commit: `Show the sky through windows at its own colour (AC-12-3)` (or `Keep the hue of bright highlights (AC-12-3, AC-31-1)` for B).

### Task 4: The ceiling light as SunFlow's sphere

**Files:**
- Modify: `plugin/src/main/java/sh3dgpu/exporter/CeilingLights.java` (spheres instead of polygons; `LightUnits.ceilingPower_W` used unchanged), `RenderJsonWriter.java` (`lights.ceiling`, `lights.area` written empty), `schema/sh3d_render.schema.json` (`lights.ceiling`, optional), `schema/examples/example-home.sh3d_render.json`, `config/tunables.json` (`ceilingLight.radius_m` 0.20, `ceilingLight.belowCeiling_m` 0.25, `lightUnits.kCeilingFactor` recalibrated); `render-core/sunroom_render/scene_loader.py` (`_add_ceiling_lights`; `_add_area_lights` kept for Plan 2 packages); versions: `plugin/build.gradle.kts` 0.3.0, `render-core/pyproject.toml` and `sunroom_render/__init__.py` 0.3.0, `GpuPhotoController.MIN_RENDERER` "0.3.0"; `docs/scene-contract.md` §8 and §12, `docs/protocol-v1.md` (hello version note)
- Test: `CeilingLightsTest`, `RenderJsonWriterTest`, `RendererVersionTest`/`GpuPhotoControllerTest` (0.2.0 refused), `render-core/tests/test_scene_loader.py`, `test_protocol.py` (version); Windows `SceneExporterWinTest`

**Interfaces:**
- Produces: `CeilingLights.spheres(Home home, List<Room> rooms, int ceilingLightColor) -> List<CeilingSphere>`; `CeilingSphere(String roomId, double[] position /* frame C, metres */, double radius_m, double power_W, float[] color)`: one per room with a visible ceiling on a visible level (as Plan 2); position = (`room.getXCenter()`, `room.getYCenter()`) at the ceiling height of Plan 2's PR:313–345 copy minus `ceilingLight.belowCeiling_m`, through `AxisConvention.toContract`; radius `ceilingLight.radius_m`; power `LightUnits.ceilingPower_W(area)` with the room's area as Plan 2 computes it; colour as Plan 2. `colorWithTheOptionOn` and “never writes the home” unchanged.
- Produces: JSON `lights.ceiling[]` items `{kind: "ceilingLight", roomId, position, radius_m, power_W, color, visibleToCamera: false}`; schema adds the array (optional; `additionalProperties` false); `lights.area` stays in the schema, written `[]`.
- Produces: renderer `_add_ceiling_lights(scene, render, tunables)`: one LuxCore `sphere` light per entry (position, radius, power and efficacy as the point lights do, colour), seen by no camera ray.

- [ ] **Step 1: Write the failing tests:** `CeilingLightsTest`: `AC_19_1_oneSpherePerRoomWithAVisibleCeiling`, `AC_19_1_theSphereSitsAtSunflowsPlace` (a 4 × 4 m room: centre, height − 0.25 m, radius 0.20 from config), `AC_19_1_anLShapedRoomTakesSunflowsCentre` (Review Focus 3: the bounding centre of `getXCenter/getYCenter`, even outside the floor), `AC_19_1_powerIsKCeilingTimesRootArea` (from config), `noLightWhenTheBoxIsOff`, `theHomeIsNeverWritten`; `RenderJsonWriterTest.AC_10_1_ceilingSpheresAreWrittenPerTheSchema`; `GpuPhotoControllerTest.aRendererOlderThan030SaysUpdate`; `test_scene_loader.py`: `AC_19_1_a_ceiling_sphere_casts_a_shadow` (a box under the sphere: floor under the box darker than beside it by at least half), `AC_19_1_the_sphere_is_not_seen`, `AC_19_1_a_plan2_package_still_renders_its_area_lights` (Review Focus 4), `test_protocol.py` hello 0.3.0.
- [ ] **Step 2:** Run both suites → fail. **Step 3:** Implement; contract §8 and §12 as built; versions.
- [ ] **Step 4: Recalibrate `lightUnits.kCeilingFactor`** (Windows, branch renderer installed): `windows_test.sh --select ComparisonWinTest -Dsunroom.calibration=true` (the calibration homes' SunFlow references are cached) and `compare.py --calibration`: set the factor so ceiling-vs-point is within 10 % of the expected ratio on **floor and wall**; record before/after and the √area rows. If no value fits both within 10 %, take the one with the smaller larger ratio error and report it.
- [ ] **Step 5:** `./gradlew build windowsTest validateTestPackages` and `pytest` pass. Commit: `Render the ceiling light as SunFlow's sphere, recalibrated (AC-19-1)`.

### Task 5: Shiny materials as SunFlow's `uber`

**Files:**
- Modify: `plugin/src/main/java/sh3dgpu/exporter/MaterialMapper.java` (`KHR_materials_specular`; roughness from SunFlow's glossiness), `MaterialInput` (the Java 3D `Material`'s specular colour, read where shininess is read), `GlbWriter` (extensionsUsed), `render-core/sunroom_render/materials.py` (specular layer), `docs/scene-contract.md` §2 and §5, `CLAUDE.md` (Decisions: the extension list), `docs/decisions.md` (one row)
- Test: `MaterialMapperTest`, `render-core/tests/test_materials.py`, `test_scene_loader.py`; Windows `SceneExporterWinTest`; `validateTestPackages`

**Interfaces:**
- Produces: for a lit or textured material with Java 3D shininess s > 1 and a specular colour not black (not mirror, not glass, not unlit): `extensions.KHR_materials_specular = {specularColorFactor: <the Java 3D specular colour, linearised as every contract colour>}`; `MaterialMapper.roughness(float s, double floor)` becomes SunFlow's: glossiness `g = 10^(−ln s / ln 5)`, Phong exponent `n = 1 / g`, Beckmann `α = √(2 / (n + 2))`, glTF `roughnessFactor = √α` (the renderer squares it), clamped to `[roughnessFloor, 1]`; s ≤ 1 → 1 (matte), as today.
- Produces: renderer: a material with `KHR_materials_specular` → `glossy2` with `kd` as today and `ks` = √(specularColorFactor) / 2 per channel (SunFlow's `uber` specular, PR:1320–1322), roughness as the package says; without it → Plan 2's mapping (`ks` 0.04).

- [ ] **Step 1: Write the failing tests:** `MaterialMapperTest`: `T8_aShinyMaterialCarriesItsSpecularColour` (s 64, specular (0.5, 0.5, 0.5) → the extension with the linearised colour), `T8_roughnessFollowsSunflowsGlossiness` (s 2, 16, 128 → the formula's values), `T8_noSpecularForBlackSpecularOrLowShininess` (Review Focus 5); `test_materials.py`: `test_T8_specular_colour_sets_glossy2_ks` (√/2 per channel), `test_T8_without_the_extension_plan2_mapping_stays`; `test_scene_loader.py`: `T8_the_highlight_takes_the_specular_colour` (a red specular on a grey panel under a small light: the highlight's r/g above the panel's), `T8_the_highlight_narrows_as_shininess_grows` (s 8 vs s 64: highlight area smaller at 64).
- [ ] **Step 2:** Run → fail. **Step 3:** Implement; `CLAUDE.md` Decisions row “Scene contract” gains `KHR_materials_specular`; contract §2, §5; decisions row.
- [ ] **Step 4:** `./gradlew build windowsTest validateTestPackages` (the Khronos validator must accept the extension: 0 errors) and `pytest` pass. Commit: `Give shiny materials SunFlow's specular layer through KHR_materials_specular (T8)`.

### Task 6: Final values: tone, day clamp, night case

**Files:**
- Modify: `plugin/src/windowsTest/java/sh3dgpu/compare/ComparisonCases.java` (`modern-flat-night-ceiling-off`), `render-core/tools/clean_check.py` (light loss against an unclamped render, sky pixels left out), `plugin/tools/compare.py` (`DAY_CASES`/`NIGHT_PAIRS` with the new case), `config/tunables.json` (`tone.*`, `render.radianceClamp`, `checks.dayClampLightLossMax` 0.02), `docs/scene-contract.md` §13
- Test: `plugin/tools/test_compare.py`, `test_clean_check.py`, `ComparisonCasesTest` if it exists

**Interfaces:**
- Consumes: everything above; `compare.py --summary`; `clean_check.py`.
- Produces: `clean_check.light_loss(clamped: LinearImage, unclamped: LinearImage, exclude: np.ndarray | None) -> float` = 1 − mean(clamped Y) / mean(unclamped Y) over pixels not excluded; `exclude` = `sky_mask ≥ 0.5` (Task 3 A) or the window boxes of `compare.LOOK_BOXES` (B).

- [ ] **Step 1: Write the failing tests:** `light_loss` of identical images is 0; of an image whose non-sky half is 2 % darker is 0.02; excluded pixels do not count; the new case is in `ComparisonCases.all` (night, ceiling off) and in `compare.NIGHT_PAIRS` beside `modern-flat-night`.
- [ ] **Step 2:** Run → fail. **Step 3:** Implement.
- [ ] **Step 4: Run** (Windows, branch renderer installed): `windows_test.sh --select ComparisonWinTest --timeout 7200` (renders the one new SunFlow reference, about an hour, in the background), then `compare.py` → a run folder. Then: (i) **tone** — derive `tone.key`, `tone.adaptation`, `tone.referenceLuminance` again by Plan 2's procedure (`compare.py --summary`, re-toning `final.npz` offline) so (a) day median 0.9–1.1 and (b) each night case 35–70 % of its day; (ii) **day clamp** — with `clean_check.py` on the five day packages, unclamped and at candidate clamps from 24158.1 upwards: the smallest clamp whose `light_loss` is ≤ `checks.dayClampLightLossMax` on every day case, its speckles (Plan 2 metric) 0 and grain not above today's; if fireflies return at every clamp that keeps the light, the light limit wins (spec §6.2) — report; (iii) **night grain** — `nightGrainOverDay` ≤ `checks.nightGrainOverDayMax`. Write the values; re-run `compare.py` so the final folder reflects them.
- [ ] **Step 5:** `pytest`, `./gradlew test` pass. Commit: `Set the tone, day clamp and night values on the final packages (UC-20, AC-31-1)`.

### Task 7: Final runs, pages for Suhayb, log and docs

**Files:**
- Modify: `docs/phase2-log.md` (new section “Look fixes”), `docs/decisions.md` (one row), `CLAUDE.md` (Commands: grain, `nightSampleFactor`, `lights.ceiling`, plugin `Sunroom-0.3.0.sh3p`), `docs/scene-contract.md`, `docs/requirements/review.md` §7 (grain bar proposal), `docs/superpowers/plans/2026-11-19-phase2-plan2-backlog.md` (mark the five items)
- Create: `docs/superpowers/plans/2026-11-20-phase2-look-fixes-backlog.md`

- [ ] **Step 1:** Branch renderer installed; `./gradlew build windowsTest validateTestPackages`; `.venv/bin/python plugin/tools/m3_check.py` (TH-04, AC-07-1, stop); `.venv/bin/python plugin/tools/m3_check.py --golden` (AC-40-1/2 still met, speckles and grain per home); `windows_test.sh --select Plan2ChecklistWinTest` (step 5 of Plan 2 still passes on `rent-A9` with 0.3.0); all exit 0; numbers recorded.
- [ ] **Step 2:** One page per item for Suhayb under `%LOCALAPPDATA%\Sunroom\compare\look-fixes-<ts>\` (a one-off script, not committed): Plan 2's final image | this run's | SunFlow, with 2 × crops: night walls (grain), Tiny Flat's and Example7's windows (sky), `modern-flat-night` vs `modern-flat-night-ceiling-off` and `rent-A9` (ceiling shadows), Example7's sofas and Tiny Flat's mattress (shininess), Example7 by day (day clamp).
- [ ] **Step 3:** Log section (every number of Tasks 1–6, the pages, the rulings), decisions row, docs, the backlog file; a short click-by-click checklist for Suhayb (CMD and PowerShell): delete `Sunroom-0.2.0.sh3p`, install `Sunroom-0.3.0.sh3p` from the worktree's build, open each page and give a verdict per item, then go / no-go.
- [ ] **Step 4:** Commit: `Log the look fixes and Suhayb's checklist (UC-20, AC-12-3, AC-19-1, T8, AC-31-1)`.
