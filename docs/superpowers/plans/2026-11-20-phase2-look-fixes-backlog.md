> **Frozen 27 Nov 2026.** Open items moved to `docs/backlog.html` (each item's `source` names the file and section it was first found in); this file is history and is not edited.

# Phase 2 look fixes: what this work leaves open

Extracted from the execution ledger when the look fixes finished (branch `phase2-look-fixes`, 21 Nov 2026), so findings
that were deliberately deferred survive the scratch workspace. The plan is `2026-11-20-phase2-look-fixes.md`; what was
built, the numbers, the rulings (R1–R21) and Suhayb's checklist are in `docs/phase2-log.md` (“Look fixes”); the
decisions are in `docs/decisions.md` (the 21 Nov rows). “Tn” is the plan's task the finding came from, “Mn” the
numbered minor finding of that task's review. Plan 2's backlog (`2026-11-19-phase2-plan2-backlog.md`) keeps what Plan 2
left; its five look-fix items are marked done there. File and line references are as of each task's review. The fix
wave after the whole-branch review (21 Nov, “Fix wave after the final review” in the log) fixed the grainy panes (C1),
the window sky's brightness (R20), the shiny pieces' lost colour (R21) and the review's “fix before merge” minors; they
are gone from this file, and what the fix wave found is added.

## For Plan 3 (Suhayb, 21 Nov 2026)

Suhayb gave his checklist verdicts on 21 Nov (`docs/phase2-log.md`, “Suhayb's checklist (look fixes): results (21
Nov 2026)”; `docs/decisions.md`, the 21 Nov row on the checklist) and chose “Fold into Plan 3” for what the diagnosis
found (`docs/audit/2026-11-21-look-diagnosis.md`, which holds the measurements, the options and the evidence folder
`diag-20261121-142733`). All of it predates `phase2-look-fixes`, which he gave a go to merge. Plan 3 decides each item below,
physical or SunFlow-like, with A/B renders of every golden home (his words for the colours: “Decide on A/B renders”).
The efforts are the diagnosis's own estimates. Nothing here is built; `CLAUDE.md`'s hard rules are not touched until
Plan 3 decides.

**Outcome (Plan 3, 23 Nov 2026).** Plan 3 (`docs/superpowers/specs/2026-11-22-phase2-plan3-eye-look-design.md`, built on
`phase2-plan3-eye-look`; `docs/phase2-log.md`, “Plan 3”) changed what the look is judged against: the eye, by the rules
of `docs/look-rules.md`, with SunFlow and YafaRay for comparison only (decision D1, `docs/decisions.md`, 22 Nov). So the
“physical or SunFlow-like” question below is answered by that, and each item is marked **decided in Plan 3**, **moved to
the next plan** (the material and lamp translation) or **dropped**. The A/B pages of 22 Nov are the source of the picks;
`docs/decisions.md` (22 Nov) records each.

- **Decided in Plan 3: linear stays** (Suhayb, 22 Nov: “Linear (page 1 wins)”, asked again after page 5 chose a raw-colour column; `CLAUDE.md` hard rule 5 and the 16 Nov decision stand, and raw colours would make mid-grey paint reflect about 50 % instead of about 22 %). **A/B decision: raw or linear SH3D colours** (diagnosis option 1B). Source: the glass-fronted cabinet in Modern Flat,
  “gpu looks dimmed”, and his “dimmer than sunflow. grey colors are now brownish”; the cause is the exporter
  linearising SH3D colours (decision of 16 Nov, `docs/decisions.md`, “Linearise SH3D colours”, which left an “A/B switch
  decided at golden review”) while SunFlow uses them raw (`PR:1370`): the cabinet's base is 2.66 × darker, and the
  “Black Dining table” is black for the same reason. **If raw is chosen, it changes `CLAUDE.md` hard rule 5 (“SH3D
  colours are linearised”) and the 16 Nov decision**, and re-derives the tone values (`key`, `adaptation`,
  `referenceLuminance`, contract §13 rules a–c), the day clamp (chosen by light loss), the grain bars and the light
  calibration (the grey `0x1F1F1F` calibration walls go from 0.014 to 0.12); the shiny-colour compensation (R21, R22)
  scales down more often for light colours. Effort: 1 to 1.5 days with tests, plus half a day to re-run the comparison
  and the calibration. A middle transfer (1C, linear^0.6) is arbitrary: it matches neither SunFlow nor physics.
- **Dropped: replaced by white balance from the scene's own light** (decision D4; Suhayb's page-2 pick was “half-neutral”; no hand-tuned sun tint was built, and the white balance, with D = 0.85, neutralises most of LuxCore's warm turbidity-6 sun by day). **A neutral sun that keeps its brightness** (2A). Source: the colour cast by day. LuxCore's sun at turbidity 6 is far
  warmer than SunFlow's, which SH3D whitens with a square root: Example7's white walls are r/g 1.296 against SunFlow's
  1.034, and a white sun reproduces SunFlow's walls and bricks within 1 to 3 %. The fix is the sun's per-channel `gain`
  (the inverse of its own colour at the package's elevation and turbidity, normalised to keep its luminance) in
  `scene_loader._add_sky`. Luminance is kept, so L̄, the tone values, the day clamp and the sky gain stay as calibrated.
  Choose full or partial neutrality (a square root, as SunFlow, leaves half the cast); sunsets lose some warmth. Effort:
  0.5 to 1 day with tests.
- **Decided in Plan 3: built as PBR Neutral** (AgX was planned, a hue-keeping curve like the one asked for; Suhayb's curve round of 23 Nov picked Neutral 5, AgX 0, can't tell 2; the can't-tell pairs were Tiny Flat's bed and its ground; CW8, TM3, TM4 and EX2 passed by eye). **A hue-keeping tone curve** (2D). Source: “pale bricks” and “brownish greys”: the per-channel filmic curve compresses
  the red channel first, so red-brown bricks go pale yellow (Example7's bricks 236, 207, 152 shipped against SunFlow's
  147, 110, 78) and dark browns gain saturation (the night sofa 0.59 to 0.76). **This is also Tiny Flat's yellow ground
  outside the window, which he chose to leave for now** (final review m3; the design's fallback B). The curve runs on
  luminance (or the largest channel) with the colour ratios kept, `tone.filmic` / `display` only, so `final.npz` stays
  and re-tone works for old jobs. Effort: 0.5 to 1 day, plus half a day to re-derive `tone.key` and
  `referenceLuminance`; the clamps' `Nx` units are multiples of `referenceLuminance`, so re-measure them; changes every
  shipped image's look.
- **Decided in Plan 3: today's shine stays** (D3; rule MT3, reflection rising at grazing angles, is physical); judged as MATERIAL rules, MT3 to MT6 passed on 23 Nov, so nothing is carried to the translation plan unless he raises a piece again. **The gloss at grazing angles** (3A), and his “too shiny somewhere”. Source: LuxCore's `glossy2` Fresnel makes the
  specular layer rise with the angle (a shininess-0.25 floor reflects 0.11 head-on and 0.31 at 80°), where SunFlow's
  `uber` layer is flat (0.25); a camera at eye height sees floors at 60 to 80°. He named no piece; the candidates, in the
  diagnosis's order: Rent-A9's marble floor and white walls, Tiny Flat's light-wood bed base and dressing table, Modern Flat's
  window frames, Example7's brass insert (mostly the tone curve, 2D). The crops are `3-*.png` in the evidence folder;
  the A/B shows the candidates again and asks which. Options: weaken the grazing rise for the SunFlow-mapped layer
  (`materials.py`, rooms perhaps their own rougher lobe) or, with 1B, take √ of SunFlow's raw `Ks` (3B). Effort: 0.5 day
  plus a look check (3B 0.25 day).
- **Decided in Plan 3: the eye is the reference** (D1); each item above was judged by the rulebook, not by closeness to SunFlow. **The per-item choice, physical or SunFlow-like, with A/B renders of every golden home.** Source: his question
  whether the exporter, or the “exactly like SunFlow” decision, limited LuxCore. The exporter caps nothing; the
  differences are target choices. LuxCore's warm physical sun and its colour bleeding (the grass bounce into Tiny Flat,
  warm bounce light at night: 2E, physically right) are more physical than SunFlow's whitened sun and white ambient
  light; our own choices (the linear colours, the tone curve, the firefly clamps, and the ceiling light, shine formulas
  and brightness bands tied to SunFlow) narrow LuxCore towards SunFlow's look or away from it. Plan 3 takes them one at
  a time and puts physical and SunFlow-like side by side with SunFlow's picture. The diagnosis proved each cause alone
  (experiments `mf-raw26`, `e7-sunwhite`, `tf-greyground`, `e7n-raw-directonly`); no combined render was made, so it
  does not yet say whether a neutral sun plus a hue-keeping curve satisfy him without raw colours. Effort: not
  estimated in the diagnosis (its experiments each rendered in about 20 s on the GPU); the A/B pages come before the
  items above are built.
- **Smaller, from the diagnosis, not chosen** (Plan 3: the glass veil is **moved to the translation plan** as a MATERIAL item, not judged on its own; the night cast's bounce share is **dropped**, being physical, and LT5 colour bleeding passed): the grey grainy veil of furniture glass (1D: thin `archglass` reflects
  the room noisily; 0.5 to 1 day, low priority, touches the AC-12-3 code paths); the night cast's bounce share
  (SunFlow has no indirect light at night, ours does; removing it is not an option for a physically based renderer, it only proved the attribution).

## For Phase 3 presets

- **Night grain.** Suhayb accepted it on 21 Nov (“Accept now; grain to Phase 3”). No phase plans grain work; Phase 3's
  presets is the natural home. Measure `example7-night` (the worst night image: grain 1.866e-3 and 196 isolated bright
  pixels in the fix wave's final run, `nightGrainOverDay` 1.119 against the bar 1.0, at the cap of 2.0 × the night
  samples) at the **High** preset first; what the preset costs in time decides whether High is the answer or a clean-up
  pass (design §6.1 rules out a despeckle that removes real glints, so that needs a new decision). Source: T2 (R14), T6
  (R17), the checklist's item 1. **Plan 3 (23 Nov 2026):** under PBR Neutral `nightGrainOverDay` reads **1.92** (0.715 under
  AgX; `example7-night` 3.7e-3), over the 1.0 bar; Suhayb passed IQ1 by eye with the figure shown, and judged fireflies (IQ2)
  and denoiser blotches (IQ3) as fails, seen on the glossy black tables, in the night images and in fabrics
  (`2026-11-22-phase2-plan3-backlog.md`). Still Phase 3's presets, or the next sampling plan.

## Waiting for Suhayb's verdicts (the checklist's questions)

Suhayb gave his verdicts on these on 21 Nov: see “For Plan 3” and “For Phase 3 presets” above and the log's results;
the entries below keep the figures and sources.

- **Night grain at the cap.** `nightGrainOverDay` 1.119 against the bar 1.0 in the fix wave's final run
  `20261121-122319` (1.087 in its first round, 1.0085 in Task 6's `20261121-021058`), at `render.nightSampleFactor` 2.0
  (the cap of design §2): the largest night grain is `modern-flat-night-ceiling-off` (2.318e-3 against the day maximum
  2.072e-3), `example7-night` is at 1.866e-3 and keeps 196 speckles. The figure moves 5 to 13 % between runs, and its
  day reference rose with the day clamp (90000 now; against Task 2's day level it would be about 1.26; final review m2).
  Night renders take 1.66 to 1.96 times as long as Plan 2's (19.4 to 22.9 s in the final run against 9.9 to 13.2 s;
  1.85 to 1.95 times in Task 2's clean-check runs against 64 samples; re-review N5). More would
  need a longer render or a clean-up pass (design §6.1 forbids a despeckle pass). Source: T2 (R14), T6 (R17).
- **The sky through glass: hue only (shipped) or physical.** Since the fix wave the sky through glass shows the picture's
  colour with the glass's hue only, undimmed (R20): 1.29 × (Tiny Flat) and 1.23 × (Example7) SunFlow's brightness in the
  sky boxes. The physical variant, dimmed by the glass (about 60 %), is `tone.GLASS_DIMS_THE_SKY`, one line; page 2 shows
  both. Source: final review I1, R20.
- **The night band is on a knife edge.** Rule (b) held at 69.9 % (Modern Flat) and 35.1 % (the ceiling-off pair); the
  fix wave's brighter panes pushed Example7's pair out (34.8 %) and (a) over 1.1 (1.109), and the tone values were
  derived again (the log's fix-wave section). The ceiling light makes the night image about 2.0 × as bright, the band's
  whole width, so any change to packages or renderer pushes one end out. The band or the pair's definition may need his
  ruling. Source: T6 (R19), final review I2. **Plan 3 (23 Nov 2026): his ruling came:** band (a) is removed, band (b) stays
  35–70 % and two misses are accepted (Example7 at night 33.7 %, Modern Flat at night 71.3 %; no `adaptation` meets it for
  all three pairs under either curve); the bands are `checks` in config (`docs/decisions.md`, 22 and 23 Nov).
- **Modern Flat by day shows 4 to 6 isolated bright pixels** at the day clamps 80000 and 90000 (5 and 6 in the final
  run, the proposed bar [TH-36] is 5; Plan 2's clamp gave 0 at the price of 18 % of Example7's light), and its day grain is above Plan 2's
  clamp's on four of the five homes. Source: T6 (R19), spec §6.2 (light wins).
- **The day clamp is 90000 since the fix wave's second round**: with the shiny pieces keeping their colour (R21, R22)
  80000 took 2.1 to 2.2 % of Example7's light, over `checks.dayClampLightLossMax`; by Suhayb's rule 90000 (1.90 and
  1.91 %, the others at most 0.70 %). Example7 has 0.1 point of margin; a later change that adds light to its room may
  push it over again. Source: the fix wave.
- **Catalogue models without specular data look shinier, and since the fix wave keep their colour.** Pieces whose MTL has
  neither `Ks` nor `Ns` keep Java 3D's white specular and shininess 64, so they get `ks` 0.5 at roughness 0.268 where
  Plan 2 had `ks` 0.04, as SunFlow draws them; their base is now `kd` ÷ (1 − `ks`), capped at 1 (R21), so they look more
  saturated than in the first pages; a light colour under a white coat (0.5 and above) is capped. A material with a
  black specular colour and s > 1 keeps a faint dielectric glint that SunFlow does not show (R16). Source: T5, final
  review I3.

## Found by the final pages (T7) and the fix wave

- **The ceiling-light shadows are not distinct in the crops.** On `modern-flat-night`, SunFlow's floor shows clear shadows
  under the chairs and the table; ours shows a darker floor there (the sphere casts shadows in the unit tests: 0.9 % of
  the open value under a slab, a 6 px penumbra). The light's strength sets how much bounced light fills them in;
  Suhayb's eye at page 3 decides. The ceiling-off night image also carries white dots.
- **Tiny Flat's window is yellow below the sky.** The lit ground outside is not sky (the mask ends above it) and tones
  to yellow at the automatic exposure, as in Plan 2; the design's fallback B (a hue-keeping tone curve) would change it
  and every image's look; page 2 asks Suhayb whether he wants it (final review m3).
- **The 4096 × 3072 cost of the sky layers.** Example7 at 4096 × 3072: previews every 4.0–4.2 s (Plan 2 3.2–3.4 s; TH-04
  is set at 1024 × 768), Stop 5.83 s (Plan 2 5.42 s; TH-05 2 s), VRAM peak 4131 MB and back to idle after the stop
  (final review m4; `stop4k-20261121-041917`). Plan 2's backlog already holds the large-image Stop.
- **Bars under about 1 px vanish through glass.** A bar so thin that no pixel of it drops below the unmarked floor (0.05,
  or a quarter of the glass's transmission) leaves no edge pixel, so the pixels on it take full coverage and show the
  sky: the bar is not drawn (the sky composite paints over it). Source: fix-wave re-review N2 (not fixed, by ruling).
- **Bars between small panes take a patchy background.** A rim pixel of a pane under 9 px takes the mean of the denoised
  sky-free pixels within 3 px, or, with none (a bar's pixels all carry the pixel filter's faint share of the sky), the
  local mean of the raw remainder over the bar: in the fixture's 2 px bars at 128 × 96 that mean changes from one stretch
  of the bar to the next (luma 21 to 65 along one bar). The real homes' windows have large panes.
- **More flaky tests seen in the fix wave's runs, not made by it.** `test_AC_19_1_the_sphere_is_not_seen` (a sky pixel
  more than 2 % off, 2 of 8 runs alone; 2 of 10 on the code before the fix wave, `f287e7b`) and
  `test_a_ceiling_sphere_that_asks_to_be_seen_is_not_and_says_so` (the same check, once in five full-file runs) (T4);
  `test_AC_12_3_window_frames_blend_without_a_halo` (a rim pixel up to 3.06 levels off its 3-level bar, 4 of 12 runs on
  `f287e7b`'s code) and `test_AC_12_3_sky_colour_image_matches_the_rendered_sky` (once, T3 M8) (T3). Measured bars or
  more samples, as the fix wave did for two others (m5).

## Renderer: the sky colour (T3)

- **M9: the sky colour assumes a pinhole camera.** `sky_colour.camera_rays` maps pixels to directions for the Default
  lens only; Plan 3's fisheye and spherical lenses need a guard (no sky layers, or their own ray mapping) before they
  are rendered.
- **Glazed rims stay a little noisy.** Inside a pane the coverage is 1 since the fix wave, but the 1 to 2 px rim at a
  glass edge keeps the mark's noise in its part coverage; windows of different glass within 7 px are averaged together
  (T3 M5).
- **M11, M12: rim edge cases.** A rim pixel that also has unlit coverage gets a background that is too bright (57
  against 47); the sun's disc counts as sky-free in rim averaging.
- **M3: the sun margin uses `hfov / width`**; the centre pixel's angle is `2·tan(hfov/2)/width`, about 1.2 px off at 120°.
- **M13: the denoised rebase costs 0.14 s at 1024 × 768, about 3 s and 0.9 GB at 4096 × 3072**, and is not in the
  contract. `read_sky_layers`' ternary is still duplicated in `_write_preview` and `_write_final` (T3 M7; the helpers
  moved to `sky_layers.py` in the fix wave).
- **M6: constants.** `SETTLE_RADIUS_PX`, `SETTLE_FLOOR`, `SETTLE_EDGE`, `SETTLE_NEAR`, `SETTLE_NOISE`, `REBASE_RADIUS_PX`
  and `SUN_MARGIN_PX` are code constants in `sky_layers.py` (as `UNLIT_GAIN` was).
- **M4, M8: tests.** The reused-scene test does not vary the camera; the camera-model render test flaked once (more
  samples and a 5 % bar since, cause unknown; once more in the fix wave's runs).
- **Glass that passes under 5 %** (the mark under `SETTLE_FLOOR` 0.05) is not marked at all: such a pane shows the
  physical render, not the picture. No home here has it.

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
  reference's halts again; the DLS history is repeated in the engine comment and the guard test's docstring (point both at §13); a bad
  `nightSampleFactor` surfaces as an internal error on the first job.
- **T6 M1: `light_loss` NaN becomes a bare `NaN` in the JSON line** (should be `null` plus a `measureNotes` entry); the
  NaN, infinity and everything-excluded branches are untested. **M3:** `clean_check.main`'s pairing (a per-package
  reset, a per-spec key) is untested, and a failed unclamped render silently leaves out every `lightLoss`. **M4:** `test_compare.py:365` and `:369` assert weakly. **M5:** the `@AfterEach` Javadoc of `ComparisonWinTest`
  over-claims (the cache clear fixes SH3D's model and texture caches, not SunFlow's own heap use). **M6:** two
  over-long lines in `scene-contract.md`.

## Ceiling light and materials (T4, T5)

- **T4 M4, M5: nits.** The soft-shadow test has 1 px margins (`test_scene_loader.py:1105–1106`, a 6 px penumbra against
  a 3 px sharp one); an `assert 2 + 0`; `SceneExporter.java:69` is 162 columns; some new behaviour tests carry no AC id;
  `ExportConfig.load()` runs twice.
- **The calibration is night only.** `kCeilingFactor` 0.04101 is SunFlow's flux, within 0.3 % on both patches; by day
  the sun and sky outweigh the light and the pair looks alike on the GPU (judged at night). Source: T4.
- **T5 M1:** `highlight_pixels(luminance, panel)` ignores `panel` (docstring wrong). **M2:** a `GlbWriterTest` name overpromises
  and `java.util.Arrays` is qualified despite the import. **M5:** `test_scene_loader.py` is about 1780 lines and
  `MaterialInput` has three constructors.
- **T5, R9, R21: the specular-to-diffuse ratio.** R9's `ks` is √(linearised colour) / 2, nearer SunFlow's
  specular-to-diffuse ratio than its raw `Ks` variant (1.08 against 0.71 for a grey Ks of 0.5 over a diffuse 0.5; the raw
  variant 1.65); with R21's compensation the layers add up again as SunFlow's do, up to `kd`'s cap of 1.

## Where to look for a later plan

- `compare.py` no longer has the Geometry and Equal-flux columns (T6 dropped them with the polygon-light model); Plan 2's
  calibration run folders still show them.
- One comparison run takes about 2.1 GB; the folders this work kept (ten before the fix wave, 11.7 GB, and the fix
  wave's, listed in its log section) are cited in contract §13 and the log; delete the others once judged (T7 M6).
- `ComparisonWinTest` needs SH3D's model and texture caches cleared after each case to fit nine cases in the 2 GB heap;
  a tenth case or a bigger home may need `-Xmx` raised in the launcher options again (T6). **Plan 3:** the test JVM runs
  with `-Xmx6144m` (for YafaRay) and rendered all eleven cases in one run.
- A git worktree needs the git-ignored `golden/local-scenes.json` linked in, or `rent-A9` is silently not a case (T6;
  `CLAUDE.md`, Compare row).
