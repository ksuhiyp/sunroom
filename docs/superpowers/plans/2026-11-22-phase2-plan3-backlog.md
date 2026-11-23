# Phase 2 Plan 3 backlog

Items Plan 3 found or left for later plans, each with its rule ID and crop. Verdicts of 23 Nov 2026 on the run
`C:\Users\Suhayb\AppData\Local\Sunroom\compare\20261123-005036` (`verdicts.json` there; the rulebook is
`docs/look-rules.md`). Task 19 adds the spec's non-goals and the forward notes.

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
