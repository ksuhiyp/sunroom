> **Frozen 27 Nov 2026.** Open items moved to `docs/backlog.html` (each item's `source` names the file and section it was first found in); this file is history and is not edited.

# Phase 2 Plan 3 backlog

Items Plan 3 found or left for later plans, each with its rule ID and crop. Verdicts of 23 Nov 2026 on the run
`C:\Users\Suhayb\AppData\Local\Sunroom\compare\20261123-005036` (`verdicts.json` there; the rulebook is
`docs/look-rules.md`). Of the 44 EYE rules 41 passed; the three fails are CW1's tone part, IQ2 and IQ3. No MATERIAL or
SCENE rule failed; the crops of the fails are named below. After them come the non-goals of the design (§3), the
forward notes and the smaller items Plan 3 left (Task 19, `docs/phase2-log.md`, “Plan 3”).

**Plan 6 update (27 Nov 2026, `docs/phase2-log.md`, “Plan 6”).** Plan 6 took the lamps that read as unlit (Plan 5's two findings) and the sky that
did not dim with the sun: renderer 0.7.0 draws a lamp's glass as stop-glass, so every glow shows at its planned brightness (0.993 to 1.013 of
plan on the GPU; 0.6.0 0.22 to 0.25), lets a glow seen through another glowing glass show, and dims a sky picture with the
sun's elevation and through twilight to TH-11 (`sky.elevationFactors`, `sky.twilightFactors`), and LuxCore's own `sky2` only below the
horizon (above it `sky2` is unchanged). It closed “A frosted glow, and a glow at full
planned brightness” (the frosted composite is not built, by Suhayb's choice of 26 Nov) and “Volume glass glows about four times brighter than
archglass”, and overtook the bulb part of the looser night clamp's trial; each is marked *Done in Plan 6* below. Plan 6's verdicts (run
`20261127-041543`, against Plan 5's run): MT10, TM3, EX5 (on `example7-twilight`, `example7-dusk` and the night cases), LT6, CW1, CW4, EX1, EX2,
IQ1, IQ2, CW2, CW5, CW6 and TM6 pass; EX4 was not asked. He accepted the one stop (the night cases' room light 1.1 % over Plan 5's). The new
items are at the end under “From Plan 6”. Open besides those: the other items below (lamp coverage, `cw1`, the night-leather speckle, the
looser night clamp's room-light trial), the lenses and the Phase 2 gate.

**Plan 5 update (26 Nov 2026, `docs/phase2-log.md`, “Plan 5”).** Plan 5 took the sampling noise: renderer 0.6.0 sets OIDN's
`sharpness` to 0 (`render.denoiseSharpness`), so the denoised image no longer blends the raw film back. It closed “Reduce bright
dots” and “Night grain under Neutral”, the three robustness items of Plan 4's final review (a Stop during lamp planning, a lamp
planning error, a mesh a source sits on glowing whole), and the IQ2 and IQ3 fails of “Verdict fails”; each is marked *Done in
Plan 5* below. Plan 5's verdicts (run `20261126-005636`, against Plan 4's run): IQ1, IQ2, IQ3, MT5, MT9, MT10, MT11, TM3 and EX5
pass. While answering EX5 and MT10 Suhayb found that Example7's lamps read as unlit or too dim by day and at dusk (the same in
0.5.0 and 0.6.0); both are folded into “A frosted glow, and a glow at full planned brightness”. The new items are at the end under
“From Plan 5”. Open besides those: the other items below (the glow, lamp coverage, `cw1`), the lenses and the Phase 2 gate.

**Plan 4 update (25 Nov 2026, `docs/phase2-log.md`, “Plan 4”).** Plan 4 took two of these: the lamp finding (MT10) and CW1's
tone part. Each is marked below as *Done in Plan 4* with what is left, and the new items are at the end under “From Plan 4”.
Plan 4's verdicts (run `20261125-024031`): CW1, CW2, CW4, CW5, CW6, EX3, EX5, TM3, MT10, MT6, MT7, LT1 and LT6 pass; IQ2
passes as “same or fewer”. All 13 marks that failed in the final summary (`cw1` seven times included) are accepted by him.
IQ3, the material and lamp translation's other items, lenses and the Phase 2 gate stay open.

## TONE fail moved here with Suhayb's OK (spec §8 item 2)

- **CW1 One white balance for the whole frame (TONE part): Fail, moved to the backlog (Suhayb, 23 Nov 2026, the fix
  round's question).** Example7's white walls look bluish with the low sun and at dusk (and a little by day). Measured
  (run 20261123-005036, the wall box x 380-560, y 10-150): the walls get almost no direct light (0 % at low sun and dusk,
  37 % by day) and are lit by skylight bounced round the room, 8,100-9,900 K, while the white point W is measured from
  direct light only (4,600-6,800 K), as spec §5.2 chose so that a coloured room's bounce cannot tint the image. The fix
  round's allowed changes did not help (weight exponent 0-1, grey-card preference: walls b* -4 to -21). Measuring W
  from the total light on near-neutral surfaces (bounces included) moved the walls to b* -4 (low sun), -7 (dusk), -5
  (day) from -10, -13, -7, but reverses that design rule; Suhayb chose the backlog. For the plan that adds lamp colour
  temperature: decide whether W may include bounced light on neutral surfaces, with a coloured-room guard. Crops:
  `look\img\ls-wall-new-a.png`, `look\img\dk-wall-new-a.png`, `look\img\ls-full-new-a.png`, `look\img\dk-full-new-a.png`.
  The automatic `cw1` check fails on six day cases for a related reason: it assumes neutral surfaces under the one light
  W measures (mixed light and slightly tinted albedos break it); redefine it from W's own chroma with the same plan.
  **Done in Plan 4 (25 Nov): CW1 passes by eye.** By day W now also counts the sky's bounced light on near-neutral surfaces,
  only toward a higher colour temperature and at most Δuv 0.010 from the direct light's (the cap Suhayb kept on 24 Nov), never
  at night; Example7's wall box b* is −4.50 by day, −3.05 at the low sun and −6.57 at dusk (23 Nov: −7.12, −9.99, −12.95, the −7,
  −10 and −13 above; TH-51 at least −8). What is left: the automatic `cw1` mark, below.

## Verdict fails (MATERIAL, SAMPLING, SCENE)

- **IQ2 Fireflies (SAMPLING): Fail.** Isolated bright dots, seen most on the glossy and black dining tables (Modern
  Flat's "Black Dining table", Example7's table), in the night images and in fabrics. Crops: `look\img\mf-table-new-a.png`,
  `look\img\e7n-full-new-a.png`, `look\img\e7-sofa-new-a.png`.
  **Plan 4 (25 Nov): judged again, “Same or fewer” than 0.4.0 (first “More”).** The dots are 0.4.0's, not new; the item
  stays open as “Reduce bright dots” under “From Plan 4”.
  **Done in Plan 5 (26 Nov): IQ2 passes** against Plan 4's run (renderer 0.6.0; see “Reduce bright dots”).
- **IQ3 Denoiser blotches and smeared detail (SAMPLING): Fail.** Seen most in the night images and in fabrics and
  textures (waxy or smeared). Same crops.
  **Done in Plan 5 (26 Nov): IQ3 passes** against Plan 4's run (renderer 0.6.0: the denoiser no longer blends the raw film back,
  and the trial's correlation of textured sofa patches with the 8 × reference rose from 0.78 and 0.82 to 0.97 and 0.95), so it
  needs none of the next tools of the research (PhotonGI's indirect cache, a firefly pre-filter before the denoiser).

## Findings

- **Lamps are not drawn lit (MT10 lamp translation, MATERIAL; reported with CW4).** Suhayb: "lamp is not lit in GPU
  renders". The exporter turns each SH3D light source into an invisible point light (`lights.point`, no
  `visibleToCamera`): it lights the room, but the bulb and the shade are never drawn glowing, where SunFlow shows its
  sources lit. CW4's TONE part passed; MT10 was answered Pass. Crops: `look\img\e7n-full-new-a.png` against
  `look\img\e7n-full-sunflow-a.png`.
  **Done in Plan 4 (25 Nov): the lamps that are on glow** (renderer 0.5.0; MT10, TM3, EX5 pass by eye): the lamp's own glass
  glows, or a small bulb where the light is seen directly, for the camera only, with the room lit as before (TH-50). What is
  left is under “From Plan 4”.

## Non-goals of the design (§3), each for a later plan

Written down in `docs/superpowers/specs/2026-11-22-phase2-plan3-eye-look-design.md` §3 and not done in Plan 3.

- **The material and lamp translation** (decision D3: judged by the rules in Plan 3, fixed in the next plan; the order of that
  plan and the lenses plan is decided after Plan 3):
  - lamp colour temperature: no Kelvin field exists, so each lamp exports as white RGB or its package colour (CW3, CW4 and MT10
    were answered pass, but Example7's night W is warm because its lamps export warm package colours, and the lamps are not drawn
    lit: finding above; **the lamps are drawn lit since Plan 4**, a grey lamp keeps the colour its author picked and Suhayb
    chose no Kelvin field and no warm default, so only the formulas below stay open);
  - the lamp power formula (SunFlow's) and the roughness formula (SunFlow's);
  - the shine shader (SunFlow's `uber`-like; MT3 to MT6 passed);
  - metals (only mirrors exist) and transparency classes (all thin clear glass: the grainy veil of furniture glass of the
    look-fixes backlog, 1D);
  - sky turbidity 6 (SunFlow's value) and the exported but unread `sun.gain`, `sun.tint` and `sky.groundAlbedo`.
- **Lenses** (fisheye, panorama, depth of field) **and the Phase 2 gate**: a later plan. The sky colour assumes a pinhole camera
  (look-fixes backlog, M9), so a lens plan needs a guard first.
- **Local tone mapping or an HDR look** (decision D2: Suhayb chose a good photograph's one global exposure and curve).
- **A user white-balance control in GPU Photo, and any UI change in the dialog.** `tone.whiteBalanceDegree` is a tunable only.
- **Sampling and noise work** (the IQ rules other than banding): judged and recorded only; IQ2 and IQ3 above start it. **Done in Plan 5 (26 Nov):** IQ1, IQ2 and IQ3 pass at renderer 0.6.0.

## Forward notes

- **CAM16's degree of adaptation D** (spec §5.2). Once lamps are warm, one global `tone.whiteBalanceDegree` (0.85) will not fit
  night scenes (CW4): CAM16 gives D from the adapting luminance, about 0.84 at 10 cd/m² and 0.89 at 40 cd/m², so a dim night
  would keep more of its warmth than a bright day. Revisit with the lamp colour temperature work.
- **Where W comes from** (CW1 above): whether it may include bounced light on near-neutral surfaces, with a coloured-room guard,
  and the `cw1` check redefined from W's own chroma. The grey-card preference of spec §5.2 (a built-in grey card from the
  near-neutral-albedo pixels) was not built; the fix round did not need it (it did not help CW1 either, R 1.1 to 1.15).
  **Done in Plan 4 (25 Nov)**: W may include the sky's bounce on near-neutral surfaces, with the guards above; the `cw1`
  redefinition is partly done (it is read on the pixels W is measured on) and still fails, see the `cw1` item below.
- **Warm lamps correct the spec.** Spec §5.2 said that at night with white lamps the white balance changes nothing and CW1, CW3
  and CW4 would be recorded as fails for that reason. Example7's lamps export warm package colours (for example 0.57, 0.36,
  0.10), so its night white point is warm (1.18, 0.98, 0.65; 4,815 K) and is balanced part way; the white-lamp homes (Modern
  Flat, `rent-A9`) measure near neutral. The lamp plan should start from the package colours, not from “white”.
- **Per-preview W is not smoothed** (a Plan 3 choice): each preview measures its own white point and the last preview agrees
  with the final within Δuv 0.00006 on the fixture. A noisy early preview may flicker in colour; smoothing would need a rule
  that keeps the last preview equal to the final.

## Smaller items Plan 3 left

- **TM5 under PBR Neutral.** Neutral's toe crushes the darkest 1 % of Example7 (1.3) and of Example7 at night (0.9) under the
  suggested floor of 2; the eye verdict TM5 passed (deep blacks with detail), so the miss stays as an accepted reason. Lifting
  the toe is not on the fix round's list (spec §8) and would need Suhayb if it is ever judged a fault. **Plan 4 (25 Nov):
  kept accepted:** `example7` 1.21, `example7-night` 0.93 and the new `example7-lamps-night` 1.35 (the same with the glow off).
- **Night grain under Neutral** is 1.92 times the day's (AgX 0.715): Neutral's contrast pushes more night dots over the grain
  threshold. It belongs with IQ2 and IQ3 (Phase 3's presets or the sampling plan).
  **Done in Plan 5 (26 Nov): grain is 0 on every case of Plan 5's run, night and day** (renderer 0.6.0; Plan 4's run had up to
  3.1e-3 over its 11 non-lamp cases, `modern-flat-night-ceiling-off`, and up to 6.96e-3 on its lamp cases,
  `alps-hotel-lamps-night`), so `nightGrainOverDay` is null for want of a day grain to divide by (its bar
  `checks.nightGrainOverDayMax` 1.0 marks nothing failed).
- **Band (b)** keeps two accepted misses (Example7 at night 33.7 %, Modern Flat at night 71.3 %). No `adaptation` meets all three
  pairs: moving the band, or the pair's definition (the ceiling light makes a night image about twice as bright, the band's
  whole width), needs Suhayb. **Plan 4 (25 Nov): kept accepted** at 33.5 % and 70.8 %.
- **The `cw1` mark fails on six day cases** because its assumption (neutral surfaces under the one light W measures) fails in
  mixed light and with slightly tinted albedos; until it is redefined, read it with the CW1 eye verdict. **Plan 4 (25 Nov):
  it fails on 7 of the 8 day cases** (0.252 to 2.60, bar 0.25) although CW1 passes by eye; Suhayb accepted the seven marks;
  see “From Plan 4”.
- **YafaRay is one data point with SunFlow, not two** (it shares SunFlow's sun model and has no indirect light); the rulebook says
  so.
- **Flaky tests** (`render-core/tests/test_scene_loader.py`, not made by Plan 3): the GPU variant of the sky-layer marks test
  (wall marker 0.00056 against 0; failed 1 run in 6 on this branch, 1 in 8 on `main`), the sky-colour image test and the
  sphere-not-seen test (once each in a full run, passing 4 of 4 alone). The completion runs deselect the first; measured bars or
  more samples, as the fix wave did for two others.

## From Plan 4 (25 Nov 2026)

Items Plan 4 found or left, each from `docs/phase2-log.md`, “Plan 4” (run `20261125-024031`; the images are not in git).

- **Reduce bright dots (IQ2, SAMPLING).** The dots Suhayb sees are 0.4.0's, and 0.5.0 shows no more (he passed IQ2 as “same or
  fewer” after first answering “more”). A dot is a pixel more than 16 codes above the luma median of its 5 × 5 neighbourhood.
  Modern Flat by day: the same dots pixel for pixel (the high-pass correlation 0.997; 95 % on the same pixel; 28,355 against
  28,670 in the frame), only W moved their colour from bluish-white to yellowish (6,158 to 6,748 K). Example7 at night: the
  glow changes the path sampling (correlation 0.33 at one seed), but over 7 seeds glow on against off is −0.6 % in the whole
  frame and +0.5 % on the sofa with overlapping ranges (15,690 against 15,785 dots). They survive the denoiser in both
  versions. Evidence: `%LOCALAPPDATA%\Sunroom\compare\plan4-iq2-20261125-171557\`. Three ways, each outside Plan 4 and needing
  Suhayb's OK, a new task, a clean_check round (about 30 to 60 min of GPU) and new IQ1, IQ2 and EX5 verdicts:
  - **Lower the clamps** (`render.radianceClampNight` 1,600, `render.radianceClamp` 90,000). Costs light: the day clamp's bar
    is `checks.dayClampLightLossMax` 2 %, and the night clamp already takes the candle's and the open shade's bulbs down to
    6 to 9 % of their planned radiance.
  - **Raise the presets' samples.** Final render time grows about in proportion.
  - **Add a post-denoise dot filter.** A code change; real bright points such as bare bulbs (EX5, TM3) are at risk.

  **Done in Plan 5 (26 Nov), by none of the three:** the dots had a cause none of them touches. LuxCore 2.10.1's `INTEL_OIDN` step
  blends `sharpness` (default 0.1) of the raw, un-denoised film back into its output, so each firefly came back at a tenth of its
  strength; renderer 0.6.0 sets it to 0 (`render.denoiseSharpness`; previews and stopped jobs are as before). In the run
  `20261126-005636` the dots on light flat surfaces fell 99.0 to 100 % on 13 of the 14 cases (Example7 2,164 to 3, Modern Flat
  13,701 to 11; `alps-hotel` 113 to 100, `tiny-flat-35m2` 11,997 to 109), the whole frame at 16 codes fell on every case
  (−1.5 % to −94.3 %), the mean luminance stayed within 0.9982 to 1.0014 of Plan 4's, the emitter pixels within 0.9971 to 1.0044,
  and IQ1, IQ2, IQ3, MT5, MT9, MT11, TM3, EX5 and MT10 pass. What is left is thin edges, folds and weave (the 8 × reference has as
  many) and the night-leather shine speckle under “From Plan 5”. The proposed bar [TH-53] (at most 100) is Suhayb's to take or
  not.
- **Bulbs hidden above Alps Hotel's shades.** Alps Hotel's lamp case shows no glowing pixel: its three pendants' bulbs sit above
  the shades' rims, where the camera cannot see them, so that case judges only the opaque-shade pass and nothing shows its glow.
  A view or a lamp where the bulb is seen is needed.
  **Plan 6 (27 Nov):** still no glow in view in `alps-hotel-lamps-night` (its 59 glowing units: 16 hidden, 43 out of frame), and Tiny Flat's
  three bulb meshes are behind the case's camera and, in a view aimed at them, inside an opaque fixture, so **no opaque bulb mesh is seen on
  the GPU** (see “From Plan 6”, the night clamp's cap).
- **A frosted glow, and a glow at full planned brightness.** The glow is clear glass emitting for the camera only (keep-archglow),
  at about a quarter of its planned radiance (0.25 to 0.26), faint by day, speckled before the denoiser. LuxCore 2.10.1 has no
  surface the camera sees while bounced rays pass through, so a frosted look or the full brightness needs the glow composited
  from a separate camera pass.
  **Done in Plan 6 (27 Nov): the full brightness, by another way; the frosted composite is not built.** Glowing glass is stop-glass (glass at
  IOR 1 that every camera ray stops at, picking up the glow and going on through, and that passes a shadow ray as `archglass` did), so the camera-only emission shows on every sample: every outer
  glow and bulb in view reads 0.993 to 1.013 of its plan ([TH-54], proposed 0.95 to 1.05), the room's light within [TH-50] (the night cases
  +1.1 % over Plan 5's, which Suhayb accepted), and a glow seen through another glowing glass of its lamp is let through (inner glows). By
  day the glass reads as evenly lit, milky glass without reflections; Suhayb judged that “lit” (26 Nov: “ok” to the spike's crops, no second
  camera pass) and passed MT10 on `example7-lamps-day` and `example7-lamps-night` and EX5 on `example7-twilight` on 27 Nov. Both findings
  below are answered: the glow is at plan, and the dusk wall's light by source is measured (the lamps give 0.178 of it at `example7-dusk`, 0.769 at
  `example7-twilight`, Plan 5 0.056). What stays open is in “From Plan 6”: glowing glass without its reflections, and the night clamp's cap on glows planned above its
  reach.
  - **Plan 5's verdict round (26 Nov): two findings of Suhayb's, both this item's, the same in 0.5.0 and 0.6.0.** *Example7 by day*
    (MT10): the hanging light (inside glass) and the right wall uplight (glass plus opaque) read as unlit or too dim, in the new
    image and in the before one (“not lit or too dim in today and before”): the glow at about a quarter of its planned brightness,
    faint by day. *Example7 at dusk* (EX5): the lamp-lit right wall and doorway do not read as lamp-lit (“lamps are not lit in
    Example7 at dusk: the lamp-lit right wall and doorway GPU renders”); the dusk frames of 0.6.0 and 0.5.0 match (mean light 1.0008
    of Plan 4's), and the likely causes, not examined further, are the bright dusk sky through the windows, the automatic
    exposure and the glow at a quarter of its planned brightness. He chose “Backlog it” and “Add to that backlog item” and passed
    both rules when asked again (EX5 on the night cases, MT10 as “did Plan 5 change any lamp against Plan 4”). The cases to judge a fix on are `example7-lamps-day` and `example7-dusk`.
  - **Volume glass glows about four times brighter than archglass** (`render-core/sunroom_render/materials.py`,
    `camera_glow_props` :235; final review, Minor 6). Glass with `KHR_materials_volume` is drawn as `glass`, which stops every
    camera ray, so its glow shows at 100 %; archglass shows 25 to 75 %. Settle it with the frosted or full-brightness glow.
    **Done in Plan 6 (27 Nov):** every glow is now at plan, volume glass included (stop-glass with a black `transparency.shadow`, as it blocked
    a shadow ray before). None of the 237 glowing covers in the homes of Plan 5's runs is volume glass, so that case rests on a test.
- **Lamp coverage for inside-glass and bare lamps.** The design asked for at least two lamps of each class that glows between the
  comparison cases; with `modern-flat-lamps-night` left out, inside-glass lamps have one judgeable lamp and bare lamps none in a
  case (only `calib-lamp-bare` shows one). The case is out of `ComparisonCases.all()` since the final review (25 Nov); its view
  `MODERN_FLAT_LAMPS` stays, so any of the three ways puts it back with one line in `all()` and its name in
  `ComparisonCasesWinTest`'s `LAMP_CASES` (`compare.py`'s `LAMP_CASES` still names it). Three ways:
  - **A SunFlow reference for that case.** SunFlow was stopped three times by its time caps (7,200 s, 10,800 s and 36,000 s),
    each time on its last 64 × 64 tile; a run of up to 24 h may still not finish, and no other Windows run could go meanwhile.
  - **A GPU-only path**: a change to the Windows test lets this case skip SunFlow (YafaRay still tries), so its page shows GPU
    before and GPU new. About an hour of work and renders, plus a review.
  - **Another view or home** for the two classes.
- **`cw1` redefined while the cap stays.** The mark fails on 7 of 8 day cases (0.252 to 2.60; bar 0.25, which is (1 − D) +
  `checks.neutralChromaSlack` 0.10) although CW1 passes by eye, and Suhayb accepted the seven marks on 25 Nov (“Accept the 7
  misses”), so this is a measure to fix, not a look fault. Causes, measured by changing one rule at a time: the 0.010 cap
  explains Alps Hotel only (1.46 shipped, 0.12 with the cap lifted); W keeping W_d's Duv explains dusk and low sun (0.40 against
  0.15 and 0.30 against 0.11 with W = W_t); two regions are nearly neutral before balance (Modern Flat and its ceiling-off pair,
  C*ab 1.5 and 1.8, under which the ratio swings); Tiny Flat's W_t region is under 1 % of its image (W = W_d) and
  `example7-lamps-day` is 0.002 over the bar. The mark needs a definition
  that holds with the cap and the Duv rule; lifting the cap is the other way and would move Alps Hotel's white wall to 240.0.
  **Plan 6 (27 Nov):** the sky now dims with the sun, and `cw1` moved on two cases it already failed: `example7-dusk` 0.398 to 0.562 and
  `example7-low-sun` 0.294 to 0.364 (CW1 passes by eye on both; the cause was not examined, `example7-twilight` is new at 0.513). The other
  eleven of Plan 5's thirteen failed marks are as in Plan 5, within the moves Plan 5 read as noise.
- **The `cw1` diagnosis script is not in git.** The table of the log (W changed one rule at a time: cap lifted, W = W_t) came from
  a script that was never committed; put one under `plugin/tools` if the redefinition is taken up.
- **A GPU repeat render for [TH-50]'s noise.** The GPU's glow-on over glow-off ratios (0.998 to 1.023) are probably render noise,
  but no glow-off repeat render was made on the GPU to measure it (on the CPU, glow-off renders of one fixture at different seeds
  differed by up to 2.4 % at 1,024 samples).
  **Partly done in Plan 6 (27 Nov):** `calib-lamp-bare`'s ceiling patch was rendered at five seeds, glow on and off, on the GPU (renderer 0.7.0,
  128 samples, the night clamp): glow on over off 1.0535, 1.0550, 1.0297, 1.0402 and 1.0624, mean 1.0482, sd 0.0130 (the wall patch 0.9989,
  sd 0.0008), so that patch's single-render noise is about ±0.013; the other seven patches were rendered once.
- **A Stop during a load waits through the lamp planning** (`render-core/sunroom_render/scene_loader.py:261-326`,
  `_add_lamps`; final review, Minor 2). It never asks `should_stop()`: planning plus the glows take up to about 0.9 s of CPU on
  Example7 and Alps Hotel, more on a home with many large lamps, while TH-05 is 2 s and the rest of the load checks Stop per
  texture and per primitive. Check between `plan_lamps`, `plan_glows` and the glow loop, raising `LoadStopped`.
  **Done in Plan 5 (26 Nov):** `_add_lamps` asks `should_stop()` before and after `plan_lamps`, after `plan_glows`, before each glow
  and before each sphere bulb, raising `LoadStopped` (AC-07-1, TH-05; the tests raise a Stop at each planning step).
- **A lamp edge case can cost the whole render** (`render-core/sunroom_render/scene_loader.py:261-326`, `_add_lamps`; final review,
  recommendation). `plan_lamps` and `plan_glows` are new geometry code on every protocol render, and the tests cover the known odd
  bodies only. If either raises, add a note and build the scene without the glow (as `lamps.glow` 0 does).
  **Done in Plan 5 (26 Nov):** an error in either call (anything but `LoadStopped`, which still stops the load) is caught, a note
  says “lamps: planning failed (…); the lamps are drawn without their glow”, and the scene is built with the `lamps.glow` 0
  properties (AC-11-4).
- **A mesh a source sits on glows whole, with no size check** (`render-core/sunroom_render/lamps.py:298, 316`, `_bulb_glows`
  :624-644; final review, Minor 3). A primitive with one triangle within `lamps.sitsOnMax_m` of a bulb-kind source becomes its
  bulb and glows on all its triangles; in a lamp whose bulb and shade share one material (one glTF primitive) the whole shade would
  glow for the camera, against §2 item 5 (opaque shades stay opaque). The golden homes do not show it (MT10 passed); users' homes may.
  Use the mesh as the bulb only when it is bulb-sized (for example its bounding radius at most a few times `radius_m`), else the
  sphere bulb.
  **Done in Plan 5 (26 Nov):** a mesh a source sits on is its bulb only when its bounding radius is at most
  `lamps.bulbMeshRadiusFactor` (3.5) times the light's `radius_m`, else the sphere bulb is drawn (AC-11-4). The largest ratio on
  the golden and calibration homes is 2.331 (Alps Hotel), so the 37 bulb meshes there are unchanged; 3.5 is 1.5 times that, so a
  source sitting on one of the Alps lamps' other parts at 2.37 or 3.02 times `radius_m` (none does today) would still glow whole.
- **`_FADE = 2` is a guard parameter typed in code** (`render-core/sunroom_render/white_point.py:32`; final review, Minor 4). Spec §5.9
  counts the guard's parameters among the fix round's tunables, and values live in config. Make it a `tone.*` leaf, or record in
  `docs/decisions.md` that it is a fixed shape constant.
- **No red-room guard test** (`render-core/tests/test_white_point.py:239-260`; final review, Minor 5). Spec §3's anti-goal names
  green, red and wood rooms; the tests cover green, magenta, wood and blue. A red bounce lowers CCT(W_t), so the rule rejects it by
  construction; one parametrised case (red walls under the sun, shares 0.3 and 0.6) would pin it.

## From Plan 5 (26 Nov 2026)

Items Plan 5 found or left, each from `docs/phase2-log.md`, “Plan 5” (run `20261126-005636`; the images are not in git). The
research and the scripts behind them are in `docs/audit/2026-11-25-luxcore-noise-tools.md` and `docs/audit/luxcore-noise-tools/`.
IQ3 passed, so it has no item here; Suhayb's two findings on the lamps are under “A frosted glow, and a glow at full planned
brightness” above.

- **The night-leather shine speckle (IQ2, SAMPLING).** The trial's classification of the dots (`results.md`, “Shine classification
  of the dots”; design §1) found shine speckle on dark leather at night in the render with `sharpness` 0.1 (renderer 0.5.0's, its
  table A): Example7's night sofa had 466 dots, 178 of them with no diffuse spike, and 160 of those carried an `INDIRECT_GLOSSY`
  spike on dark albedo, of which 1 % repeated at the same pixel in the other seed (the mark of noise, not structure). With
  `sharpness` 0 (table B, the mean of two seeds) the sofa has 128 dots, 20 with no diffuse spike and none with a shine spike; over
  the whole frame 880 of the 3,810 dots with no diffuse spike carry one (4,516 dots in all). Whether any speckle remains on the
  night sofa at 0.6.0 was not measured (Plan 5's run counts dots without classifying them), and Suhayb passed IQ2, so this is a
  watch item, small next to what Plan 5 removed. Ways, each needing a
  trial and new IQ1, IQ2 and EX5 verdicts: LuxCore's `firefly.sigma` when a release carries it (next item), BCD's spike filter
  before the denoiser (`filterspikes`, research §2.5, §2.6 and §4.1; +223 MB of VRAM, and it may blur fabric), or a dot filter
  (a code change that would now mostly hit real edges and weave).
- **A trial of a looser `render.radianceClampNight`, now that the denoiser no longer puts fireflies back.** The night clamp (1,600)
  takes the candle's and the open shade's small bulbs down to 6 to 9 % of their planned radiance (Plan 4); it is the night firefly
  guard, and the 0.1 blend that put each firefly back is gone (design §3). A trial, not a change: render the night cases at higher night clamps
  (`clean_check.py --clamp`, about 30 to 60 min of GPU), read dots, speckles and TH-52 (`compare.py --summary --previous`) and the
  light, then ask Suhayb for EX5, TM3, MT10, IQ1 and IQ2. Those bulbs could show at more of their planned radiance.
  **Plan 6 (27 Nov): the bulb part is overtaken; the room-light part stays.** Glass and sphere bulbs are stop-glass now, so the clamp no longer
  drags them on and off: the candle's bulbs read 0.993 to 1.002 of plan (the open shade's bulb 1.013) with the night clamp on. What is left of the bulb
  part is any glow planned above the clamp's reach, whatever its drawing (“From Plan 6”). The room-light part (what a looser clamp would do to the room's
  light and the dots) was not touched.
- **The LuxCore release that carries `firefly.sigma`.** LuxCore's `master` gained it on 9 Oct 2026 (PR #731: a 5 × 5 median and MAD
  outlier scaling on `INTEL_OIDN`, before the denoiser, off by default). The research found it in neither the installed 2.10.1 nor
  the 2.11.0 to 2.11.2 tags (the latest it saw), and BlendLuxCore's master already exposes it, so the next release should carry it
  (`docs/audit/2026-11-25-luxcore-noise-tools.md` §1 item 7 and §2.5). When one does: check its release notes and
  `grep -a -c firefly` on the wheel's `pyluxcore` binary, move the renderer's LuxCore pin (`render-core/requirements-windows.txt`)
  in a trial, and try it on the shine speckle above. A new pin is a new renderer version and a full check run.
- **`compare.py` records the renderer version in `report.json`, so `look_pages.py` needs no `--previous-renderer`.** No run folder
  holds the renderer's version (it is only in the protocol's `hello`), so the GPU before column's caption is given it by hand
  (`--previous-renderer 0.5.0`) and names only the date without it (UC-41; the caption fix of 26 Nov).

## From Plan 6 (27 Nov 2026)

Items Plan 6 found or left, each from `docs/phase2-log.md`, “Plan 6” (run `20261127-041543`; the images are not in git). The design and its
evidence are in `docs/superpowers/specs/2026-11-26-phase2-plan6-lamps-lit-design.md` and `docs/audit/lamps-lit/`. All fourteen verdicts passed,
so no verdict fail is listed here.

- **Glowing glass loses its reflections** (spec §12; `render-core/sunroom_render/materials.py`, `stop_glass_props`). Stop-glass is glass at IOR 1
  with `kr` 0: it bends nothing and has no Fresnel reflection, so a glowing lamp's glass shows no reflection of the room (a mirror-test cover
  reads 0.748 of the old glow-off render at the Draft preset's path depth (8), 0.810 at Standard's (12) and 0.831 at 24: part of the loss is the two
  specular vertices each stop-glass crossing spends, not the reflection, and what is seen through glowing glass at Draft gets two bounces fewer),
  and by day it reads as evenly lit, milky glass. A lamp whose glass is meant to sparkle (cut glass,
  a chandelier) may read wrong; the lamp cases show only Example7's, Alps Hotel's and the calibration lamps, and Suhayb passed MT10 on them.
  Ways back, none tried: a reflecting stop-glass (a `kr` above 0) or the second camera pass.
- **The night clamp caps any glow planned above its reach** (`render.radianceClampNight` 1,600). The variance clamp caps any emitter pixel at about
  clamp × (1 + ln n) (9,363 at 128 samples), whatever the drawing, so a glow planned above it shows below its plan: stop-glass reads at plan only
  when planned under the reach (a sphere stop-glass bulb planned at 359k read 0.024 of plan on a WSL fixture, 1.0195 with the clamp off, Task 2).
  Planned above the reach in the lamp cases: Example7's b0 (23,619) and b13 (65,608), two of Alps Hotel's (12,518 and 18,393), all not seen.
  The case **no GPU view measures is an opaque bulb mesh**, the one drawing that could not be moved to stop-glass (Task 2's ruling: black
  stop-glass would block rays a MASK or BLEND mesh passes; it keeps its own material): Tiny Flat's are behind the case camera and inside an
  opaque fixture in a view aimed at them, so [TH-54] has no GPU reading for one. A view or home that shows a glow above the reach comes first,
  then the clamp (this item and the looser clamp's trial share the knob).
- **The step at TH-11 stays** (recorded, TH-11 not moved). The room is within 0.912 and the window within 1.128 of each other across TH-11
  (above over below, −4.2° on, −4.4° off, each toned as shipped), inside the design's 2 ×; the sky's own light steps 22 ×, the automatic exposure
  absorbs 0.59 EV of it. Moving TH-11 or another night level is a requirement change of Suhayb's (spec §6.5); not asked.
- **The twilight curve is at the geometric elevation, not the USNO program's refraction step** (ledger ruling, Task 4): t(−2°) 0.2234 against
  0.1717 (the geometric curve 30 % brighter). It is a table in `config/tunables.json` (`sky.twilightFactors`); the program's curve would be a
  config edit, a re-run of the twilight and dusk cases and new verdicts on the rules their crops carry.
- **`sky2` has a cusp at the horizon** (0.0835 of its 45° level at 0°, 0.1000 at 0.01°): the table's first interval, 0° to 0.1°, is a ramp
  exempt from the 1 % midpoint check, so a sun there gets a sky 8.7 % (midpoint) to about 15 % (near 0.01°) below `sky2`'s own, for seconds of
  real time. A row at 0.001° would break the continuity bar.
- **EX4 has no crop** (`plugin/tools/look_crops.json`; its page says “no crop yet”), so it was not asked in Plan 6; a day-lighting crop on
  `example7` (`e7-full` or `ls-full`) would let a later round judge it.
- **Look-page text that no longer matches the product** (`plugin/tools/look_crops.json`): `e7-window-frame` is titled “the window frame and the wall
  beside it” but shows a sky pane and a mullion (the pane-noise box, as Plan 5's verdicts used it). `docs/look-rules.md`'s MT10 was brought up to
  date in Plan 6, and its teaching caption (line 389, “stays clear”) in the final review's fix wave.
- **The Plan 6 reviews' minors** the final review's fix wave did not take are listed in the log's “Minors the reviews parked”: a few untested branches
  (the `shadow_factor` fallback for cancelling corner normals, `sky_by_elevation.py`'s exit-code logic), the inner-glow share floor's flip
  distance, and a hard-coded Windows Python path in `docs/audit/lamps-lit/plan6-seeds/driver.py`.
- **Behind glowing glass the windows' painted sky, unlit materials and another lamp's glow are not shown as through clear glass** (renderer 0.7.0, found
  by the final review of Plan 6, I1; `docs/scene-contract.md` §8 “Behind glowing glass”; `docs/phase2-log.md`, “Plan 6”, “For Suhayb's
  judgement”). A camera ray that has crossed stop-glass is a bounced ray, so the sky marker behind the glass (invisible to bounced rays) is not seen,
  `sky_mask` is 0 there and the tone step paints no picture; the sky's radiance behind the glass is in the indirect-specular film, not `EMISSION`, so
  it is not taken out either, and the pixel shows the raw film sky, a pale near-white patch, where 0.6.0's archglass glow (the camera ray passed it on
  about three samples in four) showed the painted picture. It shows on faint glowing glass hung in front of a window by day (Example7's hanging shade,
  planned 45.8) and in twilight; bright glass clips to white anyway. An unlit material behind glowing glass loses its `MATERIAL_ID_MASK` (the first
  hit), and the glow of another lamp seen through it is hidden (the inner rule is per lamp). Two ways to fix it, neither tried: (1) a second marker that
  is visible after a specular event, in its own light group, with the sky's radiance behind stop-glass taken out of `INDIRECT_SPECULAR`; or (2) make
  `skymark` visible to indirect specular, then handle mirror and archglass reflections (the sky seen in a mirror is deliberately not marked today, contract §7). Once a fix exists, the
  review's CPU probe (a day fixture with a sky picture, the open window and the `"glass"` lamp moved in front of it, rendered glow on and off) becomes
  its WSL regression test. Not fixed in Plan 6: Suhayb chose to merge and backlog it (27 Nov 2026); the verdict round had no crop with a lamp
  against a window, so he had not seen it. A real GPU view (Example7's kitchen pendant against the garden door by day, glow on | glow off) is
  in `20261127-041543\plan6-frames\sky-behind-glass.png`: the shade over the painted sky reads a pale-blue patch (luma 195, the sky beside it 174, clear
  tinted glass 147).
