# Phase 2 look fixes: what this work leaves open

Extracted from the execution ledger when the look fixes finished (branch `phase2-look-fixes`, 21 Nov 2026), so findings
that were deliberately deferred survive the scratch workspace. The plan is `2026-11-20-phase2-look-fixes.md`; what was
built, the numbers, the rulings (R1–R19) and Suhayb's checklist are in `docs/phase2-log.md` (“Look fixes”); the
decisions are in `docs/decisions.md` (the 21 Nov rows). “Tn” is the plan's task the finding came from, “Mn” the
numbered minor finding of that task's review. Plan 2's backlog (`2026-11-19-phase2-plan2-backlog.md`) keeps what Plan 2
left; its five look-fix items are marked done there. File and line references are as of each task's review.

## Waiting for Suhayb's verdicts (the checklist's questions)

- **Night grain at the cap.** `nightGrainOverDay` 1.0085 against the bar 1.0 in the final run `20261121-021058`, at
  `render.nightSampleFactor` 2.0 (the cap of design §2): the largest night grain is the new case
  `modern-flat-night-ceiling-off` (2.197e-3 against the day maximum 2.179e-3), `example7-night` is at 1.877e-3 and keeps
  191 speckles. The figure moves 5 to 10 % between runs. Night renders take 1.6 to 1.95 times as long (18.9 to 20.9 s in the final run against Plan 2's 9.9 to 13.2 s; 1.85 to
  1.95 times in Task 2's clean-check runs against 64 samples). More would
  need a longer render or a clean-up pass (design §6.1 forbids a despeckle pass). Source: T2 (R14), T6 (R17).
- **The window sky is about half SunFlow's brightness.** The marker carries the glass's transmission (about 0.6 here),
  so the sky through real glass shows the picture's hue at 0.495 × SunFlow's brightness (Tiny Flat) and 0.864 ×
  (Example7), where Plan 2's was 3.5 × and 2.9 ×. Making it as bright as SunFlow's is local to `tone.py`'s sky
  composite. Source: T6 (R18), spec §6.3.
- **The night band is on a knife edge.** Rule (b) holds at 69.9 % (Modern Flat) and 35.1 % (the ceiling-off pair): the
  ceiling light makes the night image about 2.0 × as bright, the band's whole width, so any change to packages or
  renderer pushes one end out. The band or the pair's definition may need his ruling. Source: T6 (R19).
- **Modern Flat by day shows 4 to 5 isolated bright pixels** at the day clamp 80000 (5 in the final run, the proposed
  bar [TH-36] is 5; Plan 2's clamp gave 0 at the price of 18 % of Example7's light), and its day grain is above Plan 2's
  clamp's on four of the five homes. Source: T6 (R19), spec §6.2 (light wins).
- **Catalogue models without specular data look shinier.** Pieces whose MTL has neither `Ks` nor `Ns` keep Java 3D's
  white specular and shininess 64, so they get `ks` 0.5 at roughness 0.268 where Plan 2 had `ks` 0.04, as SunFlow draws
  them; a material with a black specular colour and s > 1 keeps a faint dielectric glint that SunFlow does not show
  (R16). Source: T5.

## Found by the final pages (T7), not yet in a ledger

- **The glass panes are grainy in the final image.** The sky seen through windows is now composed from the raw remainder
  behind the glass, and where the sky mask is about 0.6 (real glass) the pane shows pixel noise: the luma's deviation
  from its 3 × 3 neighbours is 18.5 levels on Example7's pane (200, 30) to (300, 110) and 8.2 on Tiny Flat's (10, 8) to
  (70, 60), against 0.3 and 0.2 in Plan 2 and 0.3 in SunFlow. T3's tests used glass that passes about 1; the real
  windows pass 0.6. Likely routes: take the pane's background from the denoised image (as `rebase_on_denoised` does at
  rims) or settle the remainder inside windows as the mask is. Seen on the pages `2-sky.html` crops.
- **The ceiling-light shadows are not distinct in the crops.** On `modern-flat-night`, SunFlow's floor shows clear shadows
  under the chairs and the table; ours shows a darker floor there (the sphere casts shadows in the unit tests: 0.9 % of
  the open value under a slab, a 6 px penumbra). The light's strength sets how much bounced light fills them in;
  Suhayb's eye at page 3 decides. The ceiling-off night image also carries white dots (grain 2.2e-3).
- **Tiny Flat's window is yellow below the sky.** The lit ground outside is not sky (the mask ends above it) and tones
  to yellow at the automatic exposure, as in Plan 2; Suhayb's earlier note about odd colours through that window is
  half answered (the sky is blue-grey now).

## Renderer: the sky colour (T3)

- **M9: the sky colour assumes a pinhole camera.** `sky_colour.camera_rays` maps pixels to directions for the Default
  lens only; Plan 3's fisheye and spherical lenses need a guard (no sky layers, or their own ray mapping) before they
  are rendered.
- **M5, M16: glazed rims and thin bars stay noisy.** A 1 to 2 px rim inside glass edges keeps noise (p99 13 levels
  against a 1024-sample reference), windows under 9 px and bars under 3 px show raw grain, and windows of different glass
  within 7 px are averaged; no mullion in the fixture. Suhayb's eye at the checklist decides whether it matters.
- **M10: one non-finite denoised pixel spreads.** `rebase_on_denoised`'s `_box_sum` carries a NaN or infinity to every
  rim pixel within its box (a white ring); a one-line mask. Worth fixing first.
- **M11, M12, M14: rim edge cases.** A rim pixel that also has unlit coverage gets a background that is too bright (57
  against 47); the sun's disc counts as sky-free in rim averaging; pixels with 0 < s < 0.05 take the 7 × 7 mean (slight
  softening beside windows).
- **M1: NaN in the sky mask.** `tone.py:142`'s `np.fmin` turns a NaN mask into full coverage when an unlit layer exists.
- **M2: `sky_view` runs after the last stop check.** 0.2 s at 1024 × 768, about 3 s and 1 GB at 4096 × 3072; move it
  above `stopped = …` (it also adds to the 4096 × 3072 Stop of Plan 2's backlog).
- **M3: the sun margin uses `hfov / width`**; the centre pixel's angle is `2·tan(hfov/2)/width`, about 1.2 px off at 120°.
- **M13: the denoised rebase costs 0.14 s at 1024 × 768, about 3 s and 0.9 GB at 4096 × 3072**, and is not in the
  contract.
- **M7: `engine.py` is 872 lines**; the sky helpers (`SkyView`, `_settled`, `_spread`, `_box_sum`, `_through_glass`,
  `rebase_on_denoised`) fit a `sky_layers.py`, and `read_sky_layers`' ternary is duplicated in `_write_preview` and
  `_write_final`.
- **M6, M15: constants and a docstring.** `SETTLE_RADIUS_PX`, `SETTLE_FLOOR`, `SETTLE_NEAR` and `SUN_MARGIN_PX` are code
  constants (as `UNLIT_GAIN` was), and `rebase_on_denoised`'s docstring says “up to 36 levels” where the contract and
  test say otherwise.
- **M4, M8: tests.** The reused-scene test does not vary the camera; the camera-model render test flaked once (more
  samples and a 5 % bar since, cause unknown).
- **T6 M7: glass with transmission under 0.5 would keep its sky pixels in L̄ and in `light_loss`** (both leave out
  `sky_mask` ≥ 0.5); none of the golden homes has such glass; not in the contract.

## Renderer and tools: night, clamp and grain (T1, T2, T6)

- **GPU day renders carry 4 to 9 × SunFlow's standard grain** (Task 1's first measure; Suhayb passed them). The new
  `grain` shows it too on Modern Flat by day (1.9e-3 to 2.2e-3 dots per flat pixel, SunFlow 0). Only a later look at
  samples or the sampler would change it.
- **LuxCore's light-sampling cache revisited with a later LuxCore.** `DLS_CACHE` is unusable in pyluxcore 2.10.1 (host
  memory 14 to 22 GB at its defaults, 4 to 66 s at scene start when bounded, no better grain); R13 dropped it. Worth
  one measurement when LuxCore is upgraded. Source: T2.
- **The night time margin is 1.95 ×** (`modern-flat-night`: 24.9 s against 12.7 s at 64 samples; LuxCore overshoots a
  sample halt by up to a pass and fixed costs are not doubled), against the design's 2 ×. A slower machine state could
  cross it; the bar is guidance, not a threshold. Source: T2.
- **The grain figure is non-monotone** at the extreme: a tile with two or more white-on-grey dots stops being flat and
  drops out, so the figure can fall as a tile gets worse (`docs/decisions.md`). A flatness test that does not depend on
  the dots it measures (8 × 8 blocks had a smaller margin, 1.09 against 1.47) would remove it. Source: T1 review.
- **T1 minors.** `measure()` rounds `grain` to 6 decimals (two significant digits at 4e-5); `_night_cases` tests
  `enabled is False` (stricter than falsy); a `dotty` helper is duplicated in two Python tests; no test sits exactly on
  the flatness limit.
- **T2 minors.** The two-jobs test never reuses a scene (the sun flip changes the fingerprint) and its `<=` frame-target
  assertion can pass vacuously; no test pins factor 2.0; `denoise_check.py --case` on a night package would double the
  reference's halts again; contract §9's preset table says “custom | as given” where it means “× factor at night”; the
  DLS history is repeated in the engine comment and the guard test's docstring (point both at §13); a bad
  `nightSampleFactor` surfaces as an internal error on the first job.
- **T6 M1: `light_loss` NaN becomes a bare `NaN` in the JSON line** (should be `null` plus a `measureNotes` entry); the
  NaN, infinity and everything-excluded branches are untested. **M3:** `clean_check.main`'s pairing (a per-package
  reset, a per-spec key) is untested, and a failed unclamped render silently leaves out every `lightLoss`. **M2:**
  `engine.py:579–585`'s `radiance_clamp` docstring still says Plan 2's rule (the day clamp is chosen by light loss now).
  **M4:** `test_compare.py:365` and `:369` assert weakly. **M5:** the `@AfterEach` Javadoc of `ComparisonWinTest`
  over-claims (the cache clear fixes SH3D's model and texture caches, not SunFlow's own heap use). **M6:** two
  over-long lines in `scene-contract.md`.
- **Flaky tests.** `test_a_night_sky_texture_is_dim` (1.7 % over 60 runs, a Monte Carlo ratio) and
  `test_AC_12_3_the_sky_layer_marks_open_and_glazed_sky_only` (`[cpu]` once in T4, `[gpu]` once in T6): green alone,
  failed once each in a full run under load. Source: T2, T3, T4, T6 (M8).

## Ceiling light and materials (T4, T5)

- **T4 M2: the vendor citations are off by two.** The 25 cm distance is PR:352 and the radius 20f is PR:353,
  `getXCenter` PR:309: `CeilingLights.java:25, 32, 96`, `CeilingLightsTest.java:240, 246, 247` and
  `scene-contract.md:340, 341, 376, 377` carry the wrong numbers.
- **T4 M3: `docs/protocol-v1.md`'s notes list lacks** “ceiling light <roomId> is visible to the camera: rendered
  invisible” (`scene_loader.py:410`).
- **T4 M4, M5: nits.** The soft-shadow test has 1 px margins (`test_scene_loader.py:1105–1106`, a 6 px penumbra against
  a 3 px sharp one); an `assert 2 + 0`; `SceneExporter.java:69` is 162 columns; some new behaviour tests carry no AC id;
  `ExportConfig.load()` runs twice.
- **The calibration is night only.** `kCeilingFactor` 0.04101 is SunFlow's flux, within 0.3 % on both patches; by day
  the sun and sky outweigh the light and the pair looks alike on the GPU (judged at night). Source: T4.
- **T5 M3: a negative MTL specular channel** becomes a negative `specularColorFactor` (glTF's minimum is 0); clamp it in
  `MaterialMapper`. **M4:** `KHR_materials_specular` scales F0 in other viewers; one line in contract §5. **M1:**
  `highlight_pixels(luminance, panel)` ignores `panel` (docstring wrong). **M2:** a `GlbWriterTest` name overpromises
  and `java.util.Arrays` is qualified despite the import. **M5:** `test_scene_loader.py` is about 1780 lines and
  `MaterialInput` has three constructors.
- **T5: glossy2 tints the base colour a little by channel for a tinted specular** (documented in §5); R9's `ks` is
  √(linearised colour) / 2, nearer SunFlow's specular-to-diffuse ratio than its raw `Ks` variant (1.08 against 0.71 for
  a grey Ks of 0.5 over a diffuse 0.5; the raw variant 1.65).

## Where to look for a later plan

- `compare.py` no longer has the Geometry and Equal-flux columns (T6 dropped them with the polygon-light model); Plan 2's
  calibration run folders still show them.
- One comparison run takes about 2.1 GB; the five run folders this work kept (7.8 GB) are listed in contract §13 and
  the log; delete the others once judged.
- `ComparisonWinTest` needs SH3D's model and texture caches cleared after each case to fit nine cases in the 2 GB heap;
  a tenth case or a bigger home may need `-Xmx` raised in the launcher options again (T6).
- A git worktree needs the git-ignored `golden/local-scenes.json` linked in, or `rent-A9` is silently not a case (T6;
  `CLAUDE.md`, Compare row).
