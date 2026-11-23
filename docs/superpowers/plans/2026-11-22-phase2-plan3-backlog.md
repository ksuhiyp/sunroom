# Phase 2 Plan 3 backlog

Items Plan 3 found or left for later plans, each with its rule ID and crop. Verdicts of 23 Nov 2026 on the run
`C:\Users\Suhayb\AppData\Local\Sunroom\compare\20261123-005036` (`verdicts.json` there; the rulebook is
`docs/look-rules.md`). Of the 44 EYE rules 41 passed; the three fails are CW1's tone part, IQ2 and IQ3. No MATERIAL or
SCENE rule failed; the crops of the fails are named below. After them come the non-goals of the design (§3), the
forward notes and the smaller items Plan 3 left (Task 19, `docs/phase2-log.md`, “Plan 3”).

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

## Verdict fails (MATERIAL, SAMPLING, SCENE)

- **IQ2 Fireflies (SAMPLING): Fail.** Isolated bright dots, seen most on the glossy and black dining tables (Modern
  Flat's "Black Dining table", Example7's table), in the night images and in fabrics. Crops: `look\img\mf-table-new-a.png`,
  `look\img\e7n-full-new-a.png`, `look\img\e7-sofa-new-a.png`.
- **IQ3 Denoiser blotches and smeared detail (SAMPLING): Fail.** Seen most in the night images and in fabrics and
  textures (waxy or smeared). Same crops.

## Findings

- **Lamps are not drawn lit (MT10 lamp translation, MATERIAL; reported with CW4).** Suhayb: "lamp is not lit in GPU
  renders". The exporter turns each SH3D light source into an invisible point light (`lights.point`, no
  `visibleToCamera`): it lights the room, but the bulb and the shade are never drawn glowing, where SunFlow shows its
  sources lit. CW4's TONE part passed; MT10 was answered Pass. Crops: `look\img\e7n-full-new-a.png` against
  `look\img\e7n-full-sunflow-a.png`.

## Non-goals of the design (§3), each for a later plan

Written down in `docs/superpowers/specs/2026-11-22-phase2-plan3-eye-look-design.md` §3 and not done in Plan 3.

- **The material and lamp translation** (decision D3: judged by the rules in Plan 3, fixed in the next plan; the order of that
  plan and the lenses plan is decided after Plan 3):
  - lamp colour temperature: no Kelvin field exists, so each lamp exports as white RGB or its package colour (CW3, CW4 and MT10
    were answered pass, but Example7's night W is warm because its lamps export warm package colours, and the lamps are not drawn
    lit: finding above);
  - the lamp power formula (SunFlow's) and the roughness formula (SunFlow's);
  - the shine shader (SunFlow's `uber`-like; MT3 to MT6 passed);
  - metals (only mirrors exist) and transparency classes (all thin clear glass: the grainy veil of furniture glass of the
    look-fixes backlog, 1D);
  - sky turbidity 6 (SunFlow's value) and the exported but unread `sun.gain`, `sun.tint` and `sky.groundAlbedo`.
- **Lenses** (fisheye, panorama, depth of field) **and the Phase 2 gate**: a later plan. The sky colour assumes a pinhole camera
  (look-fixes backlog, M9), so a lens plan needs a guard first.
- **Local tone mapping or an HDR look** (decision D2: Suhayb chose a good photograph's one global exposure and curve).
- **A user white-balance control in GPU Photo, and any UI change in the dialog.** `tone.whiteBalanceDegree` is a tunable only.
- **Sampling and noise work** (the IQ rules other than banding): judged and recorded only; IQ2 and IQ3 above start it.

## Forward notes

- **CAM16's degree of adaptation D** (spec §5.2). Once lamps are warm, one global `tone.whiteBalanceDegree` (0.85) will not fit
  night scenes (CW4): CAM16 gives D from the adapting luminance, about 0.84 at 10 cd/m² and 0.89 at 40 cd/m², so a dim night
  would keep more of its warmth than a bright day. Revisit with the lamp colour temperature work.
- **Where W comes from** (CW1 above): whether it may include bounced light on near-neutral surfaces, with a coloured-room guard,
  and the `cw1` check redefined from W's own chroma. The grey-card preference of spec §5.2 (a built-in grey card from the
  near-neutral-albedo pixels) was not built; the fix round did not need it (it did not help CW1 either, R 1.1 to 1.15).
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
  the toe is not on the fix round's list (spec §8) and would need Suhayb if it is ever judged a fault.
- **Night grain under Neutral** is 1.92 times the day's (AgX 0.715): Neutral's contrast pushes more night dots over the grain
  threshold. It belongs with IQ2 and IQ3 (Phase 3's presets or the sampling plan).
- **Band (b)** keeps two accepted misses (Example7 at night 33.7 %, Modern Flat at night 71.3 %). No `adaptation` meets all three
  pairs: moving the band, or the pair's definition (the ceiling light makes a night image about twice as bright, the band's
  whole width), needs Suhayb.
- **The `cw1` mark fails on six day cases** because its assumption (neutral surfaces under the one light W measures) fails in
  mixed light and with slightly tinted albedos; until it is redefined, read it with the CW1 eye verdict.
- **YafaRay is one data point with SunFlow, not two** (it shares SunFlow's sun model and has no indirect light); the rulebook says
  so.
- **Flaky tests** (`render-core/tests/test_scene_loader.py`, not made by Plan 3): the GPU variant of the sky-layer marks test
  (wall marker 0.00056 against 0; failed 1 run in 6 on this branch, 1 in 8 on `main`), the sky-colour image test and the
  sphere-not-seen test (once each in a full run, passing 4 of 4 alone). The completion runs deselect the first; measured bars or
  more samples, as the fix wave did for two others.
