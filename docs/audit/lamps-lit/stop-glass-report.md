# Plan 6 design spike: stop-glass (26 Nov 2026)

Throwaway spike. Nothing in the repo changed and nothing was committed. The installed renderer 0.6.0 (same sources as the
repo) was patched at runtime by a worker in the installed Windows Python (clean_check.py's technique), on the Windows GPU,
under `flock .../scratchpad/gpu.lock`, with each package's own halts (Standard, 1024 x 768; night x2 samples) and `--measure`.

- Run folder: `/mnt/c/Users/Suhayb/AppData/Local/Sunroom/compare/plan6-stopglass-20261126-173947` (Windows: `C:\Users\Suhayb\AppData\Local\Sunroom\compare\plan6-stopglass-20261126-173947`), 5.8 GB (4 copies of
  Example7's .glb plus about 90 renders): delete it when done.
- Scripts (scratchpad only): `/tmp/claude-1000/-home-suhayb-repos-sh3d/c4c6a455-d906-4299-a38e-9542d0570294/scratchpad/spike/worker.py` (the patch), `driver.py`, `measure.py`, `tables.py`, `seeds.py`.
  Per case: `<case>/glows.json` (each glow's kt, IOR, area, shadow factor), `<case>/<variant>/{final.png,final.npz,measure.npz,done.json,setting.json}`;
  all numbers in `/mnt/c/Users/Suhayb/AppData/Local/Sunroom/compare/plan6-stopglass-20261126-173947/measures.json`.

## Verdict

**Stop-glass works and meets every bar on single-glass lamps and bulbs.** Every camera ray stops at the glass. The glow shows at
its planned radiance on every sample: **0.993-1.005 of plan** on every lamp, with the clamp or without it, against 0.22-0.25 today.
That is **3.9-4.0x today** on single glass, and 11-13x today on bulbs, where the night clamp held them at 7-9 % of plan. The raw
glow's pixel-to-pixel speckle drops from CV 0.08-0.45 to 0.00-0.05 (on the hanging light from 1.3-1.8 to 0.1-0.2),
and the clamp no longer drags it. The inside stays visible
through the glass. The room's light stays at the glow-off level: Example7 and the close-ups are within **+-0.8 %** of V0, against
a noise floor of +-0.6 %. Every [TH-50] patch is within +-5 %. The one patch at the edge, `calib-lamp-bare`'s ceiling, is
already there today: V2 1.051 against V1 1.067 over 5 seeds. Render time does not change.

What it costs, and what it looks like:
1. **Risk (a) is real: a glow behind another glowing glass disappears.** Example7's hanging light has a glass bulb inside its
   glowing shade. Through the shade the bulb glass's glow is hidden, so the lamp gains only 2.8-3.1x (not 4x). By day the bulb
   reads as a *dark* spot inside the lit shade (e7-day lamp 3 crop). V2b brings it back (5.5-5.8x) but leaks light into the
   room: +1.0-3.4 % at night, +4 % on `calib-lamp-shade`, and it grows with the glow's brightness. **V2i** turns on specular
   visibility only for the inner glows (the smaller glass of a source that has two). It also brings the bulb back (4.0-5.35x)
   and leaks less: +0.3-1.4 % (the worst is the hanging close-up, 1.014). That is within the bar, but it is not zero.
2. **By day the glass loses its reflections.** Glass with IOR 1 has no Fresnel reflection, so `kr` cannot bring it back. Raising
   the IOR would bend the view through single-surface shells. What the glow adds over V0 by day is therefore 2.9-3.3x today's,
   not 4x: the archglass reflection it replaces was about 5-11 % of what the glass showed
   without a glow, a large share of a faint glow. The uplight reads as milky,
   evenly lit glass instead of a glassy reflection (e7-day lamp 2 crop). That reads more like "lit", but it is no longer clear glass.
3. **At full planned brightness, Example7's hanging shade is still faint by day.** Its plan is only 45.8 (luminance), because
   the shade spreads its share of the watts over 0.165 m2. Stop-glass removes the quarter, but this lamp needs a brighter plan
   or a tone decision to read as lit by day. The right-wall uplight (plan 539) does read as lit.
4. Seen from the side away from the light, glass now glows too (both sides), as an opaque glow shell would. Example: the inside
   of the hanging shade seen through its open bottom glows, where V1 showed it grey.

## What was patched (worker.py)

V2 replaces `scene_loader.camera_glow_props` and `scene_loader.bulb_props`. A spy on `scene_loader.material_props` reads
each glow's own `kt`. Every glow in these cases was archglass, IOR 1.55.

- Glow glass `g<prim>`: `type` = `glass`; `kt` = today's kt (the base colour, e.g. 0.8231 grey, the hanging shade
  (0.5517, 0.6416, 0.6992), its bulb glass 0.6831); `kr` = (0, 0, 0); `interiorior` = 1.0; `exteriorior` = 1.0
  (1.0 worked, so 1.0001 was not needed); `transparency.shadow` = kt x f. Everything from `camera_glow_props` is kept
  unchanged: `emission`, `emission.power`, `emission.efficency`, `emission.normalizebycolor` false, `emission.mapfile`
  (white map), `emission.gain` 4 pi, `visibility.indirect.{diffuse,glossy,specular}.enable` false and
  `emission.directlightsampling.type` DISABLED.
- **f, from `ArchGlassMaterial_EvalSpecularTransmission`.** On a shadow ray archglass passes, on average, kt when the ray
  arrives on the shading normal's side (entering, `ce` = 0). From the other side it passes (1 - (1 + (1 - ce)^2) ce) kt,
  where ce is the exiting Fresnel term: 0.911 kt at normal incidence for IOR 1.55. f is that factor, weighted by the solid
  angle each glow triangle subtends at its source, for a shadow ray from the room towards the source. Almost all lamp glass
  faces away from its light, so f = 1.000 for every Example7 glow except g3972 and g4016 (0.9865; not in view) and for
  `calib-lamp-glass` g33 (0.9948).
- Bulbs `b<k>`: `type` `glass`, `kt` 1, `kr` 0, `interiorior` 1, `exteriorior` 1, `transparency.shadow` (1, 1, 1),
  plus `camera_glow_props`.
- V2b: V2 plus `visibility.indirect.specular.enable` true on every glow and bulb. V2i (the second variant tried): V2 plus the
  same flag only on the smaller glow of a source that has two (g3959, g3964, g3969: the hanging lights' bulb glass; g3948,
  g3981, g4007 and calib g30: the uplights' small glass).
- References: V0 `lamps.glow` 0; V1 today; **VP-nc** = Plan 4's planned-radiance reference (every glow and bulb drawn
  matte black, `kd` 0, with the same glow, clamp off); V2-nc = V2 with the clamp off; V0-s2 / V2-s2 = sampler seed 2
  (`renderengine.seed`), plus seeds 3 to 5 of V0, V1 and V2 for `calib-lamp-bare` and `calib-lamp-glass`.

**Kernel facts (pyluxcore 2.10.1 strings) behind the results.**
- On the GPU, a *bounced* eye ray that is not on a nearly-specular path and meets a shadow-transparent surface does not
  sample its BSDF. It goes straight on with weight `transparency.shadow` and keeps the previous vertex's event and pdf
  (`AdvancePaths`: `!firstPathVertex && !IsBlack(shadowTransparency) && !isNearlyS`). So bounced rays see stop-glass as kt,
  and the glow stays hidden from them even in V2b, because their last event stays DIFFUSE or GLOSSY.
- V2b and V2i leak only through paths whose last real event was specular. Archglass elsewhere, such as windows and
  non-glowing lamp glass, stops 25 % of bounced rays and scatters them as SPECULAR; mirrors do the same. The calib homes
  confirm it: no leak in `calib-lamp-bare` (glossy2 only), +3-4 % in `calib-lamp-shade` (one archglass part).
- Sphere lights are not intersectable (`Light_IsEnvOrIntersectable` false), so the lamp's own light can never be counted twice.

## Risks (a) to (c)

- **(a) Nested glows hidden.** Confirmed, with the figures in the verdict and the crops `e7-day/crops/lamp3-*`,
  `e7-night/crops/lamp3-*` and `hanging/crops/lamp1-*`. At night the shade clips to white, which hides it. By day the
  bulb shows dark. V2b and V2i fix it at a light leak.
  **Mirrors** (none are in these views; this follows from the flags): in V2, as today, a mirror shows the lamp without its glow,
  the glass as clear kt. In V2b a mirror, and the reflection in any archglass, shows the glow. That is the same path that leaks
  light. In V2i a mirror shows only the inner glows.
- **(b) Sky or mesh light seen through lamp glass counted twice.** A partial double count exists in the kernel: the eye-path
  continuation never sets `throughShadowTransparency`, so a sky hit after a continuation keeps its MIS weight, while the
  shadow ray through the glass had MIS off. It is not measurable. Example7 by day: V2/V0 0.9999 for the whole frame and
  1.000-1.001 near each lamp, with the noise floor at 1.001-1.004.
- **(c) Path depth.** Each crossing is now a vertex for bounced rays (depth +1; RR at weight kt). Nothing measurable: the room is
  unchanged next to lamps with two glass layers (the hanging light), and render times match V1 within 3 %.
  `calib-lamp-glass-opaque` is the exception: 18.3 s against 16.5 s, from a single render.

## Images (final tone)

In each strip the columns run left to right in the order V0, V1, V2, V2b, then V2i where it was rendered (Example7 cases,
the close-ups, `calib-lamp-glass-opaque`).
- Lamp crops: `/mnt/c/Users/Suhayb/AppData/Local/Sunroom/compare/plan6-stopglass-20261126-173947/<case>/crops/lamp<N>-own-tone-1x.png` (each render's own final.png), `...-own-tone-2x.png` (2x
  zoom), and `...-V1-tone-2x.png` (every column re-toned with V1's white point, meter and EV). Lamp numbers in e7-night
  and e7-day: 1 = the small wall lamp g3934 (left), 2 = the right-wall uplight g3954, 3 = the hanging light g3956+g3959.
- Whole frames: `/mnt/c/Users/Suhayb/AppData/Local/Sunroom/compare/plan6-stopglass-20261126-173947/<case>/frames-own-tone-half.png` (half size); full size `/mnt/c/Users/Suhayb/AppData/Local/Sunroom/compare/plan6-stopglass-20261126-173947/<case>/<variant>/final.png`.
- Most telling: `e7-day/crops/lamp2-own-tone-2x.png` (the uplight by day: reflective glass becomes evenly lit milky glass),
  `e7-day/crops/lamp3-own-tone-2x.png` (the hanging light by day: the dark bulb in V2, brought back in V2b and V2i) and
  `hanging/crops/lamp1-own-tone-1x.png` (close-up: the even glow, and the inside of the shade glowing).

Cases: `e7-day` and `e7-night` (`example7-lamps-day/-night` of `20261126-005636`, the package camera); `hanging` and
`uplight` (Plan 4's close-up views, `plan4-glow2-20261124-160734/views`, night); and `calib-lamp-glass`,
`calib-lamp-glass-opaque`, `calib-lamp-bare` (candle, seen-directly bulbs) and `calib-lamp-shade` (open shade, bulb) from
`20261126-004750-calibration`, at night with their [TH-50] patches.

## Tables

### Glow (per lamp in view)

EMISSION = the raw film's first-hit emission over the lamp's glow pixels (mean); added = final.npz radiance minus V0's over the same pixels (what the eye gets on top of the glass as it is without a glow); planned = Plan 4's reference (VP-nc: every glow drawn matte black, no clamp), median over the core pixels; CV = pixel-to-pixel coefficient of variation of the raw EMISSION over the core (the speckle before the denoiser).

| Case | Lamp (glows) | Glow px | EMISSION V1 | EMISSION V2 | V2/V1 EMISSION | V2/V1 added | V2b/V1 added | V2i/V1 added | Planned | V1/planned | V2/planned | V2 no clamp/planned | CV V1 | CV V2 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| calib-lamp-glass | 1 (g33) | 57 | 116.1 | 460.5 | 3.97 | 3.94 | 6.45 |  | 462.7 | 0.245 | 1.005 | 1.002 | 0.638 | 0.634 |
| calib-lamp-glass-opaque | 1 (g30, g31) | 740 | 132.0 | 516.2 | 3.91 | 3.93 | 5.57 | 3.97 | 721.0 | 0.249 | 1.000 | 1.000 | 0.078 | 0.001 |
| calib-lamp-bare | 1 (b0, b1, b2) | 139 | 377.0 | 4843.3 | 12.85 | 13.05 | 16.77 |  | 7719.7 | 0.070 | 0.993 | 1.000 | 0.116 | 0.048 |
| calib-lamp-shade | 1 (b0) | 834 | 430.7 | 4943.9 | 11.48 | 11.53 | 20.93 |  | 5487.3 | 0.085 | 0.998 | 1.000 | 0.085 | 0.000 |
| hanging | 1 (g3956, g3959) | 14473 | 12.5 | 38.2 | 3.06 | 3.06 | 5.78 | 5.35 | 45.8 | 0.225 | 1.000 | 1.000 | 1.839 | 0.206 |
| uplight | 1 (g3954) | 7789 | 127.0 | 503.9 | 3.97 | 3.95 | 3.97 | 3.95 | 539.1 | 0.249 | 1.000 | 1.000 | 0.109 | 0.005 |
| e7-night | 1 (g3934) | 566 | 79.6 | 318.1 | 4.00 | 4.00 | 4.22 | 4.00 | 411.3 | 0.248 | 1.000 | 1.000 | 0.112 | 0.017 |
| e7-night | 2 (g3954) | 1014 | 110.5 | 438.4 | 3.97 | 3.96 | 5.19 | 3.97 | 539.1 | 0.249 | 1.000 | 1.000 | 0.126 | 0.042 |
| e7-night | 3 (g3956, g3959) | 684 | 12.9 | 36.0 | 2.79 | 2.80 | 5.48 | 4.96 | 45.8 | 0.249 | 1.000 | 1.000 | 1.304 | 0.098 |
| e7-day | 1 (g3934) | 556 | 80.5 | 323.7 | 4.02 | 2.87 | 3.06 | 2.88 | 411.3 | 0.232 | 1.000 | 1.000 | 0.454 | 0.009 |
| e7-day | 2 (g3954) | 995 | 111.0 | 446.9 | 4.03 | 3.27 | 4.35 | 3.28 | 539.1 | 0.232 | 1.000 | 1.000 | 0.444 | 0.010 |
| e7-day | 3 (g3956, g3959) | 683 | 12.9 | 36.0 | 2.80 | 1.92 | 4.50 | 4.03 | 45.8 | 0.232 | 1.000 | 1.000 | 1.410 | 0.102 |

### Room light against V0 (glow off)

Mean luminance of final.npz (denoised, linear) over everything but the glow pixels, the sky and a box round each lamp body; `near` = a box of about 12 lamp radii round each lamp, the lamp body left out. V0-s2 and V2-s2 are second renders with another sampler seed: V0-s2/V0 is the noise floor.

| Case | Region | V1/V0 | V2/V0 | V2b/V0 | V2i/V0 | V0-s2/V0 (noise) | V2-s2/V0 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| calib-lamp-glass | whole frame | 1.0055 | 1.0031 | 1.0103 |  | 1.0041 | 1.0025 |
| calib-lamp-glass | near lamp 1 | 0.9576 | 0.9576 | 1.0063 |  | 1.0408 | 0.9934 |
| calib-lamp-glass | [TH-50] patch floor | 1.0053 | 1.0193 | 1.0163 |  | 1.0126 | 1.0177 |
| calib-lamp-glass | [TH-50] patch wall | 0.9958 | 1.0005 | 1.0175 |  | 0.9902 | 0.9752 |
| calib-lamp-glass-opaque | whole frame | 1.0030 | 1.0043 | 1.0163 | 1.0034 | 1.0063 | 1.0051 |
| calib-lamp-glass-opaque | near lamp 1 | 1.0003 | 1.0071 | 1.0151 | 1.0068 | 1.0083 | 1.0065 |
| calib-lamp-glass-opaque | [TH-50] patch ceiling | 1.0054 | 1.0111 | 1.0082 | 1.0127 | 1.0010 | 1.0058 |
| calib-lamp-glass-opaque | [TH-50] patch wall | 1.0193 | 0.9958 | 1.0003 | 0.9909 | 0.9698 | 0.9748 |
| calib-lamp-bare | whole frame | 1.0137 | 1.0205 | 1.0198 |  | 1.0009 | 1.0289 |
| calib-lamp-bare | near lamp 1 | 0.9939 | 0.9956 | 0.9950 |  | 0.9902 | 0.9854 |
| calib-lamp-bare | [TH-50] patch ceiling | 1.0003 | 1.0781 | 1.0959 |  | 0.9896 | 1.0575 |
| calib-lamp-bare | [TH-50] patch wall | 0.9986 | 0.9990 | 0.9989 |  | 1.0074 | 1.0053 |
| calib-lamp-shade | whole frame | 1.0053 | 1.0048 | 1.0406 |  | 1.0009 | 1.0046 |
| calib-lamp-shade | near lamp 1 | 1.0052 | 1.0047 | 1.0096 |  | 1.0016 | 1.0049 |
| calib-lamp-shade | [TH-50] patch ceiling | 1.0045 | 1.0005 | 1.0313 |  | 1.0061 | 1.0007 |
| calib-lamp-shade | [TH-50] patch wall | 0.9997 | 1.0004 | 1.0003 |  | 1.0001 | 1.0000 |
| hanging | whole frame | 1.0033 | 1.0033 | 1.0215 | 1.0141 | 1.0010 | 1.0004 |
| hanging | near lamp 1 | 1.0033 | 1.0033 | 1.0215 | 1.0141 | 1.0010 | 1.0004 |
| uplight | whole frame | 1.0006 | 1.0031 | 1.0208 | 1.0049 | 1.0002 | 1.0035 |
| uplight | near lamp 1 | 1.0014 | 1.0032 | 1.0204 | 1.0050 | 1.0007 | 1.0031 |
| e7-night | whole frame | 0.9985 | 1.0036 | 1.0261 | 1.0077 | 0.9985 | 1.0058 |
| e7-night | near lamp 1 | 0.9995 | 1.0073 | 1.0344 | 1.0069 | 0.9937 | 1.0049 |
| e7-night | near lamp 2 | 0.9972 | 1.0048 | 1.0204 | 1.0063 | 1.0016 | 1.0057 |
| e7-night | near lamp 3 | 0.9969 | 0.9972 | 1.0183 | 1.0078 | 1.0008 | 0.9942 |
| e7-day | whole frame | 0.9999 | 0.9999 | 0.9998 | 0.9998 | 1.0014 | 1.0011 |
| e7-day | near lamp 1 | 1.0003 | 1.0005 | 1.0011 | 1.0001 | 1.0023 | 1.0004 |
| e7-day | near lamp 2 | 0.9994 | 1.0000 | 1.0004 | 0.9985 | 1.0044 | 1.0023 |
| e7-day | near lamp 3 | 1.0011 | 1.0008 | 1.0005 | 0.9990 | 0.9976 | 0.9969 |

### Noise (final.png, whole frame) and time

| Case | speckles V1 / V2 / V2b | grain V1 / V2 / V2b | render s V0 / V1 / V2 / V2b | samples V1 / V2 |
| --- | --- | --- | --- | --- |
| calib-lamp-glass | 0 / 0 / 0 | 0.00000 / 0.00000 / 0.00000 | 15.2 / 14.8 / 14.9 / 14.5 | 133 / 131 |
| calib-lamp-glass-opaque | 0 / 0 / 0 | 0.00000 / 0.00000 / 0.00000 | 16.1 / 16.5 / 18.3 / 18.0 | 129 / 137 |
| calib-lamp-bare | 0 / 0 / 0 | 0.00000 / 0.00000 / 0.00000 | 13.7 / 13.7 / 13.3 / 13.1 | 133 / 130 |
| calib-lamp-shade | 0 / 0 / 0 | 0.00000 / 0.00000 / 0.00000 | 13.4 / 14.6 / 14.8 / 15.0 | 130 / 131 |
| hanging | 0 / 0 / 0 | 0.00000 / 0.00000 / 0.00000 | 21.5 / 22.6 / 22.3 / 22.4 | 139 / 136 |
| uplight | 0 / 0 / 0 | 0.00000 / 0.00000 / 0.00000 | 21.4 / 21.0 / 21.0 / 21.1 | 129 / 128 |
| e7-night | 0 / 0 / 0 | 0.00000 / 0.00000 / 0.00000 | 21.5 / 20.8 / 21.1 / 20.7 | 128 / 130 |
| e7-day | 0 / 0 / 0 | 0.00000 / 0.00000 / 0.00000 | 12.1 / 11.7 / 11.9 / 11.4 | 66 / 65 |

V2i was rendered for `calib-lamp-glass-opaque`, the close-ups and Example7 only (the other homes have no nested glows); blank
cells were not rendered. `calib-lamp-glass`'s glow is 57 pixels, all edge, so its CV means nothing. The `near lamp` rows of
`calib-lamp-glass` (0.958 for V1 and V2) are noise: its second seed reads 1.041 for V0.

### [TH-50] patches over several seeds (each V/V0 paired with V0 of the same seed)

| Home | Patch | V1/V0 per seed (default, 3, 4, 5) | mean (sd) | V2/V0 per seed (default, 2, 3, 4, 5) | mean (sd) |
| --- | --- | --- | --- | --- | --- |
| calib-lamp-bare | ceiling | 1.000, 1.012, 1.120, 1.138 | 1.067 (0.071) | 1.078, 1.069, 1.015, 1.034, 1.061 | 1.051 (0.026) |
| calib-lamp-bare | wall | 0.999 x 4 | 0.999 | 0.999, 0.998, 1.000, 0.999, 0.998 | 0.999 (0.001) |
| calib-lamp-glass | floor | 1.005, 1.005, 1.007, 1.010 | 1.007 (0.002) | 1.019, 1.005, 1.006, 1.006, 1.014 | 1.010 (0.006) |
| calib-lamp-glass | wall | 0.996, 1.002, 1.014, 1.003 | 1.004 (0.008) | 1.001, 0.985, 0.967, 1.011, 0.973 | 0.987 (0.018) |

The candle's ceiling patch is dominated by fireflies (clamp off: V1 0.957, V2 1.028). Over the whole ceiling (rows 0-130)
it reads V1 1.009 and V2 1.004 with the clamp off, and V1 1.014 and V2 1.017-1.031 with it on. Stop-glass adds nothing
there that today's bulb does not.
