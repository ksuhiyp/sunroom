# Phase 2 Plan 3 backlog

Items Plan 3 found or left for later plans, each with its rule ID and crop. Verdicts of 23 Nov 2026 on the run
`C:\Users\Suhayb\AppData\Local\Sunroom\compare\20261123-005036` (`verdicts.json` there; the rulebook is
`docs/look-rules.md`). Task 19 adds the spec's non-goals and the forward notes.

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
