> **Frozen 27 Nov 2026.** Open items moved to `docs/backlog.html` (each item's `source` names the file and section it was first found in); this file is history and is not edited.

# Phase 2 Plan 2 (look): deferred items and carries

Extracted from the execution ledger when Plan 2's tasks finished (branch `phase2-plan2-look`, 20 Nov 2026), so findings
that were deliberately deferred survive the scratch workspace. The plan is `2026-11-19-phase2-plan2-look.md`;
measurements, the rulings made while executing and Suhayb's checklist are in `docs/phase2-log.md` (Plan 2); the
decisions are in `docs/decisions.md` (20 Nov row). File and line references are as of each task's review. Plan 1's
backlog (`2026-11-19-phase2-plan1-backlog.md`) stays the place for what Plan 1 left; the items Plan 2 resolved are marked
there. “Tn” is the plan's task the finding came from.

## Next: look fixes before Plan 3 (Suhayb's checklist, 20 Nov 2026)

Chosen by Suhayb from his checklist (`docs/phase2-log.md`, “Suhayb's checklist (Plan 2): results”); a short plan of its
own comes before Plan 3. **All five are done on branch `phase2-look-fixes` (21 Nov 2026), awaiting Suhayb's verdicts:**
what was built, the numbers and the rulings are in `docs/phase2-log.md`, “Look fixes”; what that work leaves open is in
`2026-11-20-phase2-look-fixes-backlog.md`.

- ~~**Night grain.**~~ **Done** (grain measure, night at 2 × samples; missed by under 1 % on one case, for his verdict). `modern-flat-night` (and `example7-night`'s walls) show a fine grain below the speckle metric's 96
  step; the metric's 0 is not “clean”. First a measure that counts what the eye sees, then more samples or a stronger
  clean-up at night. The night clamp stays 1600.
- ~~**The day clamp, chosen again.**~~ **Done** (80000 by a 2 % light limit). On today's packages the configured 24158.1 removes 13.7 % of Example7's light (floor
  −19 %, wall −27 %), because the sky texture's physical light reaches it; choose it again with the sky texture, mesh
  and ceiling lights in the packages.
- ~~**The sky seen through windows at its own colour.**~~ **Done** (camera-only marker light; about half SunFlow's brightness through glass, for his verdict). Seen directly it is 2.9–3.5 × SunFlow's and blows out to white and
  yellow (Tiny Flat); draw the sky texture's own colour there (as unlit materials are drawn), its light in the room
  staying physical (R29).
- ~~**A smaller ceiling light.**~~ **Done** (SunFlow's sphere per room, `lights.ceiling`). The whole-ceiling light fills shadows in, and the on/off pair looks the same on screen;
  make it a smaller source per room, recalibrated against SunFlow (contract §8).
- ~~**Shininess to roughness.**~~ **Done** (`KHR_materials_specular`, SunFlow's roughness). Sofas and a mattress render matte where SunFlow shows them shiny; recalibrate the mapping
  against SunFlow on shiny furniture.

Also resolved by that work: the grain count beside `speckles` (“For a later plan”, last item), the visible sky at about 3 ×
SunFlow's, the ceiling light's shape and its by-day invisibility (judged at night now), and the night ceiling-off
comparison case (`modern-flat-night-ceiling-off`). Left as they were: lamps by day, SunFlow's night shadows, the dusk
jump, `rent-A9`'s first load, the night preview's exposure drift and the 4096 × 3072 Stop.

Noted, not chosen: lamps hardly show by day at real-bulb strength (design §2 item 5); SunFlow's night shadows are harder
because it renders nights without bounced light; the dusk jump and `rent-A9`'s 15 s first load are acceptable for now.

## Gate items measured at the end (Task 13)

The task reviews left these to the final runs; the results are in `docs/phase2-log.md` (Plan 2, “The final runs”):
TH-04 and AC-07-1 with the Phase 2 features on (ceiling lights, an unlit panel, mesh lights and the sky texture), the
GPU's energy of a mesh light and of a ceiling light against the CPU's, a sky-texture job in a non-ASCII folder, and
the speckles of each golden home (the proposed bar is in `docs/requirements/review.md` §7). Anything they found still
open is listed under “From the final runs” below.

## From the final runs (Task 13)

- **Night speckles (a gate item that failed its proposed bar; fixed in part by the final fix wave, R36).** With the day
  clamp alone (`render.radianceClamp` 24158.1, far above a night's fireflies) the night comparison renders kept
  hundreds of isolated bright pixels: `example7-night` 635, `modern-flat-night` 237, `rent-A9` 195 (Phase 1 baseline
  602, 333, 471; every day render 0). A package without sun now takes `render.radianceClampNight` 1600: 385 / 0 / 0 in
  the final run `20261120-165039`. No value met the clamp rule on all three night homes, because the brightest 1 % of
  `example7-night` and `rent-A9` (lamps seen directly) loses more than 10 % of its linear light at every clamp that
  removes speckles (−60 % and −52 % at 1600; on screen `rent-A9`'s brightest areas 174 → 146 of 255). Open: the
  ~385 dots left on `example7-night` (0 takes a clamp near 212, at −73 % of its brightest 1 %; 636.5 leaves 180), and
  a highlight measure that sees what the screen shows (the linear brightest 1 % counts lamps far above white). Suhayb
  decides whether 1600 stays (judgement item 1).
- **Stop → `done` at 4096 × 3072: 5.42 s against TH-05 2 s** (the final fix wave, measured once on the Windows GPU,
  Example7 at 4096 × 3072 over the protocol). Previews at that size take 3.2–3.4 s each and a stop is seen only between
  them; a stopped job then writes `final.exr`, `final.npz` and `final.png` at 12.6 megapixels before `done`. At
  1024 × 768 the stop takes 0.35–0.68 s. Not fixed: seeing the stop during a preview write, and writing a stopped job's
  images after `done` (or smaller), are the likely routes; GPU Photo's large sizes are what a user stops.
- **The automatic exposure drifts across a night render's previews** (the final fix wave, `example7-night` at
  1024 × 768 Standard): `auto_EV` −1.20 at the first preview (12 samples), −1.96 at the last (60), −2.39 for the final
  image (74, denoised), so the image darkens by 0.43 EV when the render ends and the first previews are 1.2 EV too
  bright. Noise lowers L̄; the denoised image has none. No bar covers it; toning the previews with an L̄ that ignores
  the noise (for example the luminance floor raised for previews, or L̄ from a blurred copy) would shrink the jump.
- Everything else measured passed: TH-04 and AC-07-1 with ceiling lights, mesh lights, the sky texture and an unlit
  panel (largest gaps 0.74–0.84 s, VRAM delta 0 MB, the unlit colour exact under OptiX); the GPU's mesh-light and
  ceiling-light energy equal the CPU's within 0.5 %; a sky-texture job in `jöb Ω sky` rendered without a note.
- `rent-A9` without its ceiling lights: 35 % less light but only 7 % darker on screen (the automatic exposure), and
  more visible speckles (319 against 195); with adaptation 0.85 the box changes where the light falls more than how
  bright the image is.

## For a later plan (design calls, not defects)

- **The visible sky is about 3 × SunFlow's** (2.89 Example7, 3.54 Tiny Flat), because the sky texture lights the room
  at its physical gain (ruling R29) while SunFlow's only shows. Decoupling the sky the camera sees from the sky that
  lights (a camera-only sky at a lower gain) is a design call (T11 report, concern 1).
- **Tiny Flat's window clips at Auto**: 1.026 % of the image flat 255 against the 1 % rule (R31); tone values alone
  cannot meet it at the physical sky gain. The Brightness control pulls it back.
- **The dusk step**: at the TH-11 sun threshold the sky texture's light steps by `1 / sky.textureNightFactor` (10000):
  Example7's room is 303 × brighter just above the threshold and the image 2.03 × brighter on screen (T10 carry,
  T11). The rule is unchanged; a ramp over a few degrees of sun elevation would smooth it.
- **The ceiling light's shape**: T3's soft light over the whole ceiling against SunFlow's 20 cm sphere. With
  `kCeilingFactor` 0.0281 (R30) the floor is +19 % and the wall −16 % off SunFlow's ratio, and the √area floor rows
  −36 % / −20 % (equal flux within 0.6 %); no constant fixes ratios between room sizes (T11).
- **By day the ceiling light hardly shows**: Modern Flat with and without it differs by 3.6 % in L̄ and 0.5 % on screen
  (the automatic exposure takes it back), where SunFlow's differ 3.7 × (T11; contract §8).
- **For Plan 3's gate pack: a night ceiling-off comparison case** (`modern-flat-night-ceiling-off`, one SunFlow
  reference, about an hour). The day A/B pair of AC-19-1 (`modern-flat` and `modern-flat-ceiling-off`, ruling R11)
  barely differs on the GPU (0.1809 against 0.1819 mean display luminance), so in hindsight it shows little of the
  ceiling light; at night, where the lamps and the ceiling light are the only light, the pair would show what the box
  changes (as `rent-A9` without its ceiling lights did: light −35 %, pools round the lamps, darker corners).
- **rent-A9's first load is about 15 s** ([TH-33] 10 s, met on the golden homes): Plan 1's checklist, read from the
  logs; Plan 2 did not change loading.
- **Calibration by day**: the calibration homes are night scenes (SunFlow's day GI is ambient occlusion), so the light
  units were not checked by day (T11).
- **Large light-source shapes get large watts** (SunFlow parity: the catalog's Outdoor light, 0.33 m², is 398 W at
  P 0.5); the calibration confirmed `A_REF` (mesh vs point +2.7 to +6.5 %), so this is how SunFlow lights them too (T6).
- **Sloped ceilings** use one height per room, as SunFlow (PR:309–345): under a sloping wall part of the flat light can
  sit above the real ceiling (T8).
- **A room round a hole**: the ceiling light's outline is cut through the hole by vertical lines, at most 64 cuts per
  room; past that the holes left are lit over (T8). SH3D's own hole bridging (Object3DBranch:451–551) would avoid it.
- **[TH-13c] from a converged reference**: the proposal 0.94 comes from a 4 × reference at another seed, itself noisy
  (two seeds agree at 0.972); `review.md` §1 suggests a ≥ 16 × reference (T12, R33).
- **A renderer seed option**: the CLI has none, so `denoise_check.py` sets `renderengine.seed` through the renderer's
  own Python (T12).
- **A grain count** beside `speckles`: most of the faint ceiling grain Suhayb sees is 32 to 64 levels above its
  neighbours, below the metric's 96, so `speckles` says little about it; for example pixels more than 32 above the
  median of their neighbours (Modern Flat: 4023 unclamped, 3600 at the 100 × clamp, 1063 at 30 ×) (T5).

## Comparison tool and SunFlow references (T1, T2, T11)

- T1: a cache hit does not compare the cached `.json`'s time and ceiling with the case's, so a changed `NIGHT_HOUR`
  would reuse stale references.
- T1: `ComparisonCases.imageShape`'s Fisheye and Spherical branches are untested.
- T1: the cache test's `assumeTrue` can skip silently on an unfiltered run.
- T1: `SunflowReference`'s fallback guard can never fire (the brief asked for it).
- T1: the temporary-file-and-move is duplicated; `contains` ≈ `find`; `Glb.readJsonChunk`'s error branches are untested
  and a huge `jsonLength` would run out of memory.
- T2: the denoised `final.npz` is not compared with `final.exr` (no EXR reader).
- T2: `powershell`, `wsl_path` and `windows_path` are copied across `m2_check.py`, `m3_check.py`, `compare.py`,
  `win_e2e.py`, `clean_check.py` and `denoise_check.py`.
- T2: `compare.py` has no render time limit; a malformed `done` raises `KeyError`; a NaN `matchedEV` passes the exit
  check; a re-import nit.
- T2 re-review: the “renderer too old” hint fires for any missing `final.npz`; the `samples == 0` branch of
  `test_stop_within_th05` checks nothing (it could call `assert_zero_linear_image`).
- T11: `LOOK_BOXES` and the Rec. 709 weights are not pinned by tests; `--summary` is silent on missing cases, on a
  missing no-sky folder and on a SunFlow image of another size; `measure_case_safely` misses `BadZipFile` and
  `EOFError`; the render loop's exit code ignores measurement notes (`--from` does not); the provenance folder of the
  0.001 night-factor figure, the §7 floor figures, the 27 × and the blue-green figure are not in contract §13; the dusk
  room-mean definition; the tone grid search is not scripted; `ComparisonWinTest`'s A/B pair does not pin the ceiling
  setting explicitly; `CalibrationScenes.project` is a third copy of the pinhole maths; the clipping rule's wording
  (pixel against patch).

## Tone and re-tone (T3, T4)

- T3: `retone` validates after its `try`; a weak `RenderSession` monkeypatch in a test. (~~The full renderer suite on a
  quiet machine before the merge~~: done in Task 13, 434 passed at load 3 to 10; the known
  `test_time_halt_counts_rendering_time_after_start_returns` flake, R-T7d, still fails under heavy load.)
- T3: `np.nan_to_num` after scaling turns a finite radiance that overflows to infinity black.
- T3: `test_bye_waits_for_the_retone_in_progress_up_to_th05[retone-ends]` has a 0.3 s timing window, which a loaded
  machine can miss.
- T3: the process-level `bye` test cannot assert that the `os._exit` path was taken (a fast machine passes without it);
  `exit_now` waits on the stream lock if the client stops reading (the client's kill rule covers it).
- T3: a `tone` for a folder followed by a `render` into that same folder could have the worker write `final.png` while
  the job starts (clients use a new folder per job; GPU Photo does).
- T4: `retriedEv` is set to the newer slider value (one attempt instead of two); the failure message stays after the
  slider moves back to the shown value; `FakeRenderer` swallows `InterruptedException`; the “no answer” English literal
  is unreachable.
- T4: `imagePipeline.exposure_EV` is written `0.0`, not `0` (schema and renderer accept both).
- T4: the rare Windows race (the controller reads `final.png` while the next re-tone replaces it) is retried once
  silently since `ee41574`; a second collision shows the message.

## Clean images (T5)

- ~~The 96 step is not pinned~~: **fixed in the final fix wave** (`ImageMetricsTest` and `test_clean_check.py`: 96 → 0,
  97 → 1, a white border pixel → 0).
- ~~`clean_check.py`'s `measure()` can crash the run~~: **fixed in the final fix wave**: a render with no flat mid-grey
  region (a dark night) gets `gridPeak` null and a note (or give `--region`), and any measuring failure is a note in its
  JSON line (`measureNotes`), not a crash.
- `clean_check.py`'s default package name `gpu` collides for the comparison run layout (`<case>\gpu\`).
- A 126-character Javadoc line in `GoldenRenderWinTest` (line 66); duplicate luma tables.
- The CPU's speed with buckets of 1 is unmeasured (the GPU's is unchanged).
- R28: the CPU grid test (`test_UC_20_a_dim_draft_render_has_no_grid[cpu]`) cannot fail without the fix (the CPU never
  had the grid); the deterministic guard is `test_UC_20_every_sobol_bucket_is_one_pixel`, and the GPU variant catches
  a regression with high probability.

## Mesh lights (T6, T7)

- T6: the home's light colour is not tested end to end in the Windows tests; the “only the listed materials” oracle
  uses the walker's own flag; a material shared by two lamps is untested; transparent and visible emitters sharing a
  material merge with `visibleToCamera` true (contrived: a mirror-named emitter or one with no Material); the commit
  names AC-11-2/3 while the tests also cover AC-11-1 and AC-10-1; the `+Infinity` area path.
- T7: no test with a `BLEND` alpha-0 transparent emitter material (the review measured 1.000001 on the CPU); the
  fingerprint guard's recording sees `[]` and `.get` only (not `in`, `items`, iteration): its docstrings say so since
  the final fix wave (not extended); duplicate (node, material) entries overwrite silently (unreachable from the
  exporter); `AREA_LIGHT` spacing nit; the `MESH_LIGHT` fixture's `area_m2` 0.04 against a 16 m² emitter; the efficacy
  spelling comment (`efficency` is LuxCore's).
- T7: the renderer shares an entry's watts by the geometry's area, not by `area_m2` (equal for every exported package;
  Task 6 checked 26 golden entries).
- T7: a black entry is skipped silently, as a black point light is; an emitter whose material is also unlit is an
  emitter.

## Ceiling light (T8)

- The schema example's area polygon was wound the wrong way: **fixed in Task 13** (now counter-clockwise seen from
  below, the emitting side, as the schema says; validated).
- PhotoPanel:449 writes 0xD0D0D0 on every tick of SH3D's own box, even over a non-zero colour; ours keeps the home's
  non-zero colour (invisible while the box starts from the home).
- Contract §8 line length (one long line in the ceiling-light renderer note).
- Night Modern Flat showed white speckles on walls and ceiling with the ceiling light off as well as on (Standard, CLI,
  GPU) at Task 8, before the tone values were final: see the speckles of the final runs in the log.

## Unlit (T9)

- `float32` overflow if radiance ÷ (1 − m) exceeds 1.2e19 (unreachable; the clamp keeps radiance far below).
- The automatic exposure still reads the (1 − m)-weighted radiance at edges with 0 < m < 0.5.
- Contract §5's Limits bullet is silent on `BLEND` (transparent) unlit surfaces, which were not tested.
- No guard on the preview cost of the composite (+24 ms for an 18 % panel, +130 ms for a whole unlit frame, measured).
- The reversed copy's offset (`REVERSED_COPY_OFFSET_M`, 1e-4 m) is a constant in `scene_loader.py`, not a tunable: a
  geometric tie-break, not a look value.

## Sky texture (T10)

- No automated test of a sky file under a non-ASCII folder (Task 13 rendered one by hand on Windows: the log).
- The stale `scene_loader.py` docstring “Textures are the only files written”: **fixed in Task 13**.
- An unreadable sky image fails the export (as SH3D's photo does) while the renderer falls back to the physical sky
  with a note: different by design.
- A side effect inside an `and` (style).

## Criterion scenes (T12)

- AC-15-1 is one-directional: no floor on the number of scored pixels, the reverse p95 (GPU edges to 3D-view edges) is
  not asserted, and a shift by one whole checker square would not be seen. Its 3D-view mask relies on the floor being
  the only grey area of that view.
- `SunShadowWinTest`: `Shadow.find` throws before `shadow-gpu.png` is written, so a failure leaves no image.
- `denoise_check.py`: a non-dict JSON line, no read timeout, `FileNotFoundError` paths, masking in an `except`, an
  “R3” docstring id that collides with other rulings, a default `--run` folder written in; about 239 MB per run.

## Plan text superseded by rulings (the plan file is left as approved)

- Line 79 (T1 Step 1) asserts every reference is 1024 × 768: each lens's own image shape instead (R2).
- Line 82 (T1 Step 4) expects 3–5 min per SunFlow reference: measured 139 s (Alps Hotel) to 66.6 min (Modern Flat at
  night, 3993.8 s); the full run takes `--timeout 3600` only once every reference is cached (R7, R10).
- Line 75 (T1) and T11: comparison packages now carry the clone's ceiling setting (they were exported with the option
  off until Task 11).
- Line 121 (T3) runs a re-tone on the main thread: re-tones run on one worker thread, and `bye` waits at most TH-05
  for one in progress (R19).
- Line 142 (T4) sets `GPU_PHOTO.retoneFailed` = “The finished image can no longer be adjusted: {0}”: now “The
  brightness could not be applied: {0}”, the renderer's reason in `{0}`, plus `GPU_PHOTO.retoneRendererStopped` (R24);
  Review Focus 3's wording (line 43) follows the renderer's reason.
- Line 144 (T4): the slider is enabled when a job runs or the shown image can be re-toned, not for a preview left by a
  crash, an error or a stop timeout (R23).
- Line 160 (T5) defines a speckle against the median of its neighbours: against the brightest (R25).
- Lines 165–167 (T5): the grid fix is `sampler.sobol.bucketsize` 1, not in Step 1's list (R27); the clamp follows the
  rule (R26).
- Lines 232 and 250 (T9, T10): “× 3” is LuxCore's three-component gain, not a factor 3 (R4).
- Line 233 (T9): the unlit colour is `BY_MATERIAL_ID ÷ (UNLIT_GAIN × coverage)`, not `EMISSION ÷ UNLIT_GAIN` (R20), and
  the composite un-weights the background first (R21).
- Lines 58 and 245 (rulings, T10): `sky.textureNightFactor`'s first value 0.001 became 0.0001 by its own rule at the
  physical gain (R29).
- Line 265 (T11): the calibration room is grey `0x1F1F1F`, not white, and “the first catalogue light” is the first of
  the catalog's own file order (reasons in contract §8).
- Line 270 (T11): the visible-sky check (0.7–1.4 × SunFlow) is recorded, not enforced (R29); rule (c) is missed by
  Tiny Flat and accepted for Suhayb's review (R31).
- T12 Step 1: AC-15-1 scores the checker pattern's edges (R32). Step 3: the proposed [TH-13c] comes from a reference
  at another seed, 0.94, not the shared-seed 0.96 (R33).

## Stale doc spots the reviews named

Fixed in Task 13: contract §2 listed `KHR_materials_emissive_strength` as emitted (now “allowed, not emitted”);
`docs/decisions.md`'s Phase 1 row said fully transparent light-source shapes are skipped (now marked superseded); the
ruling labels R12, R19, R21, R29 and R30 of this plan in `docs/scene-contract.md` and `docs/protocol-v1.md` (this
plan's R19 collided with Phase 1's R19 in the same file) now state the rule; `review.md`'s [TH-13c] row is shortened
to the proposal and its method (the numbers are in the log), and §1's AC-15-1 method line says it scores the pattern;
the `scene_loader.py` docstring; the schema example's winding.

Left as they are (code comments and test docstrings; this task changed no code but one docstring): the labels of this
plan's rulings in `render-core/sunroom_render/tone.py` (R21), `scene_loader.py` line 341 (R4), ~~`protocol.py` line 25
(R19, the re-tone worker, in the same docstring as Phase 1's R19 at lines 8 and 289: a real collision)~~ (the final
fix wave states the rule there now), `render-core/tests/test_tone.py` (R21), `test_scene_loader.py` (R4, R21),
`test_protocol.py` (R19, the re-tone tests), `plugin/src/main/java/sh3dgpu/ui/GpuPhotoController.java` and
`GpuPhotoControllerTest.java` (R23), `ComparisonWinTest.java` (R1, R6), `AlignmentWinTest.java` (R32),
`render-core/tools/denoise_check.py` (“R3”): replace each by the rule it stands for when the file is next touched.
(`engine.py`'s and `test_engine.py`'s R19, and `MaterialMapper.java`'s R4, are Phase 1's, in `docs/decisions.md`.)
Plan 1's backlog lists its own stale spots (the warm `Start()` range, the Windows stop test's docstrings).

## Carries still open from Plan 1 and Phase 1

`2026-11-19-phase2-plan1-backlog.md` keeps them; Plan 2 resolved the version bump with “update the renderer”, the
fingerprint guard, and the grid pattern and the fireflies by day (at night in part). Still open there: interleaving
`parse_glb` and `DefineMesh`, a “starting” phase around a warm `Start()`, `memoryview` slices in `glb.split_chunks`,
the sub-pixel alignment check on Windows, the out-of-memory match on job paths, `parse_package`'s `MemoryError`, the
Windows kill path driven by no test, the TH-04 margin to watch (Plan 2's figures are in the log), and the Phase 1
carries (out-of-core host memory, the out-of-memory message path on Windows, the `denoising` status, subsampled
previews, a renderer installed while SH3D runs, the workbook proposals).
