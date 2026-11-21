# Diagnosis: cabinet, colour cast, "too shiny" (21 Nov 2026)

21 Nov 2026. A read-only diagnosis of three look issues Suhayb raised in the look-fixes checklist (the glass cabinet, the colour cast, "too shiny"); diagnosis only, no code, config, home or job changed. Written for Plan 3 (`docs/superpowers/plans/2026-11-20-phase2-look-fixes-backlog.md`, "For Plan 3").
Evidence folder (Windows, about 2.1 GB, temporary): `C:\Users\Suhayb\AppData\Local\Sunroom\compare\diag-20261121-142733`.

Diagnosis only: no code, config, home or job changed. Branch `phase2-look-fixes` at 2a6385b. Evidence run
`compare\20261121-122319` ("now"), Plan 2 run `compare\20261120-165039`.

**Diag folder:** `C:\Users\Suhayb\AppData\Local\Sunroom\compare\diag-20261121-142733\`
(`%LOCALAPPDATA%\Sunroom\compare\diag-20261121-142733\`). It holds the pictures to look at (`1-*.png`, `2-*.png`,
`3-*.png`), one folder per experiment (a modified copy of a comparison package with its GPU render and `gpu-fixed.png`),
and `scripts\` (every script and measurement below, re-runnable). About 2.1 GB, mostly package copies: delete it when done.

## Summary

| Issue | Root cause | Proven? | Predates this branch? | Recommended |
| --- | --- | --- | --- | --- |
| 1. Modern Flat's glass cabinet near black | The cabinet's own colour: MTL `Base` Kd 0.446 / 0.397 / 0.346 is linearised by the exporter to 0.168 / 0.131 / 0.098, while SunFlow uses the raw value as the albedo (2.66 × ours). Not the glass, not LuxCore, not light failing to reach the inside | Yes: that one colour raw makes the body match SunFlow (120, 121, 117 vs SunFlow 121, 115, 107) | Yes (contract rule since 16 Nov, `docs/decisions.md:39`) | Decide the colour-space question (option 1B, the "A/B switch" the 16 Nov decision deferred to the golden review) |
| 2. Warmer / paler / greenish than SunFlow | Four separate causes, each measured: (a) by day, LuxCore's sun colour (turbidity 6) is far warmer than SunFlow's, which SH3D whitens with a square root; (b) Tiny Flat's green is sunlit grass ground bounced in through the window (SunFlow's daytime GI is white ambient occlusion: no colour bleeding); (c) at night, lamp colours are linearised (SunFlow uses them raw) and our bounce light bleeds warm colours (SunFlow has no GI at night); (d) the shipped image's tone (auto exposure + per-channel filmic) turns red-brown bricks pale yellow and dark browns more saturated | Yes for (a) to (c) by GPU experiments that reproduce SunFlow's wall chromaticity to 1 to 3 %; (d) by measurement | Yes (Plan 2's auto images show the same) | 2A (neutral sun) + 2D (hue-keeping tone curve); then 1B decides the rest |
| 3. "Too shiny somewhere" | Not found in a like-for-like exposure: wherever SunFlow is readable, its highlights are as strong or stronger (bed, sofas, lamp, brass). Best candidates: floors and walls with a specular layer seen at grazing angles (Rent-A9 marble floor and walls, Tiny Flat's light-wood bed base and dressing table), because LuxCore's `glossy2` reflection rises with the angle (Fresnel) and SunFlow's `uber` layer doesn't; and Example7's brass insert, which looks glowing in the shipped image | Mechanism measured (reflectance by angle); which piece Suhayb meant: not proven | The specular layers are this branch's (Task 5); the Fresnel rise was there before too (Plan 2's 0.04 layer) | Ask Suhayb which crop (`3-*.png`) shows it; then option 3A or 3B |

## How I measured

- **Which surface is which pixel:** an `OBJECT_ID` render of each package on the CPU (LuxCore 2.10.1, 1 sample,
  `scripts\idrender.py`; each primitive's object id set to its index), so each pixel maps to a glTF primitive, node and
  material. All colour figures are per material, over pixels whose eight neighbours have the same material (no edges),
  leaving out pixels clipped in SunFlow (≥ 250) or in ours, and the sky.
- **Like-for-like exposure:** our `final.npz` linear image × 2^EV, EV matched to SunFlow's mean as `compare.py`'s
  `matched_ev` does, then a plain clip + sRGB (that is `gpu-fixed.png`: no filmic curve, the same tone as SunFlow's
  clip + sRGB). Chromaticity is r/g and b/g of the mean **linear** colour (SunFlow decoded from sRGB).
- **Experiments:** modified copies of the comparison packages (`scripts\modpkg.py`: a material's colour raw, all colours
  raw, a glass removed, the ground grey), rendered one at a time on the installed Windows renderer (RTX 3070 Ti,
  Standard, about 20 s each); two variants patch the installed renderer in memory for one run only
  (`sungain.py`: the LuxCore sun's per-channel gain; `luxprops.py`: extra LuxCore properties, as `clean_check.py
  --sampler` does). Nothing installed was changed.
- **SunFlow's own code:** `PhotoRenderer.java` (PR) and the bytecode of `lib/sunflow-0.07.3i.jar` (`javap`), and
  SunFlow's sun colour computed by its own `SunSkyLight` (`scripts\sun.jsh`).

## Issue 1: Modern Flat's glass-fronted tall cabinet

### What it is

The cabinet is part of one catalogue piece, `Modern kitchen set` (`pieceOfFurniture-7d5ca09e…`, model
`13/modern-kitchen-set-3/modern-kitchen-set-3.obj`, node 40). In the cabinet box (x 628–688, y 245–470) the camera sees:

| Primitives | glTF material | What | As exported | LuxCore (materials.py) |
| --- | --- | --- | --- | --- |
| 404, 402, 407, 409 (8 700 px) | 26 (MTL `Base`) | body, shelves | baseColor (0.168, 0.131, 0.098) linear, roughness 1, no specular | `matte`, kd as given |
| 403 (2 830 px) | 23 (MTL `Glass`, Tr 0.5) | the glass front | baseColor (1, 1, 1), transmission 1, IOR 1.5, no volume | `archglass`, kt (1, 1, 1) |
| 1018–1037 | 160–164 | glasses, jars, jug | various | various |

The MTL (`Kitchen-set-30.mtl` in the home) has `newmtl Base / Kd 0.4464 0.3974 0.3462`; the home sets only its
shininess (0). No texture is lost: `Base` has no `map_Kd`.

### Root cause (proven)

SH3D hands SunFlow the diffuse colour with a `null` colour space (`PR:1370`, `this.sunflow.parameter("diffuse", null,
diffuseColor)`). In SunFlow 0.07.3i, `SunflowAPI.parameter(String, String, float...)` calls
`ColorFactory.createColor(colorspace, data)`, and for `null` that returns `new Color(r, g, b)` **without** `toLinear()`
(only `"sRGB nonlinear"` linearises; bytecode of `org.sunflow.image.ColorFactory.createColor`, offsets 45–65 vs 66–94).
SunFlow's output is then gamma-encoded (`toNonLinear()`, PR:1500/1507). So SunFlow renders the SH3D colour value
itself as the albedo: 0.446 for this body. Our exporter linearises every contract colour (CLAUDE.md hard rule 5,
`AxisConvention.lin`, `plugin/src/main/java/sh3dgpu/exporter/AxisConvention.java:48`), giving 0.168: 2.66 × darker
in red, 3.5 × in blue. A closed box lit only by what bounces in through its front darkens further with a darker
albedo, so the inside goes near black.

Measured at the matched exposure (sRGB 0–255, mean of the region):

| | body (direct view) | door region (through the glass) |
| --- | --- | --- |
| SunFlow | 121, 115, 107 | 103, 100, 96 |
| ours (run 20261121-122319) | 75, 73, 66 | 65, 66, 65 |
| **`mf-raw26`: only material 26 raw (0.446, 0.397, 0.346)** | **120, 121, 117** | 85, 86, 84 |
| `mf-noglass23`: glass front removed | 74, 71, 64 | 53, 52, 48 |
| `mf-rawcolours`: every untextured colour and light colour raw | 116, 117, 113 | 84, 84, 82 |

Picture: `diag-20261121-142733\1-cabinet-sunflow_orig_raw26_noglass_rawcolours.png` (SunFlow | ours | material 26
raw | no glass | all colours raw) and `1-modern-flat-full_sunflow-fixed-rawcolours.png`.

- The glass is **not** the cause: without it the shelves are sharp but just as dark (74 vs 75). Light does reach the
  inside: LuxCore's `archglass` passes shadow rays, and the no-glass render is no brighter inside.
- The glass adds a grey, grainy veil over the inside (the door region is 65 with the glass, 53 without: it is the
  glass's reflection of the bright room, noisy at Standard), which makes the inside look murkier than SunFlow's clear
  glass. Secondary; not what makes it dark.
- **Not "our modifications to LuxCore":** the renderer uses stock LuxCore 2.10.1 materials (`matte`, `archglass`),
  Plan 2 shows the same, and one colour value restores the look.
- Same cause, same home: the **"Black Dining table"** (material 32, Kd raw 0.133 → 0.016 linear, roughness 1, matte)
  is black in ours and grey in SunFlow (`3-modern-flat-table_plan2-now-sunflow.png`; grey again in `mf-rawcolours`).
  It looks like a black mirror, but it is matte.

### Predates this branch

Yes. `docs/decisions.md:39` (16 Nov): "Linearise SH3D colours (sRGB → linear) before export … picked mid-grey reflects
21.6 % like real paint, not SunFlow's 50.2 % … Alternatives: Raw values like SunFlow; **A/B switch decided at golden
review**." This is that A/B question arriving.

### Options

| | What changes, where | Effort | Risks / effect on calibrated values and bars |
| --- | --- | --- | --- |
| 1A | Keep linear colours (physically based: the colour picked is the colour seen under white light at a normal exposure). Explain to Suhayb that SunFlow lightens every SH3D colour | 0 | The cabinet, the dining table and every mid-dark untextured piece stay much darker than in SunFlow and SH3D's 3D view; Suhayb will keep seeing it |
| **1B (recommended to decide now)** | An A/B colour mode "SH3D colours as SunFlow uses them": material diffuse colours (and light colours, see 2C) written raw. Cleanest in the renderer: one switch that re-encodes `baseColorFactor` (untextured only) and the light colours from the contract's linear values, so packages stay as they are; or in the exporter (`MaterialMapper`, `LightUnits`), a contract change | 1 to 1.5 days with tests; plus a re-run of the comparison and calibration (half a day) | Brighter, less saturated homes: L̄ rises, so `tone.referenceLuminance` / `adaptation` must be re-derived (contract §13 rules a–c); the day clamp (chosen by light loss) and the grain bars re-checked; the calibration rooms' grey 0x1F1F1F walls become 0.12 instead of 0.014, changing the bounce share in the point / mesh / ceiling ratios (towards SunFlow's, which used 0.12 too); the shiny compensation (R21/R22) hits its scale-down more often for light colours. Not "physically based" in the strict sense (a mid-grey reflects 50 %); textures stay linearised in both (SunFlow linearises 8-bit textures too, see issue 2) |
| 1C | A middle transfer (e.g. linear^0.6, between raw and linear) | 0.5 day + same re-runs | Arbitrary; neither matches SunFlow nor physics |
| 1D (independent, small) | The glass veil: furniture glass (thin, `archglass`) reflects the room noisily. Could get the sky-layer treatment or more samples | 0.5 to 1 day | Changes AC-12-3 code paths; low priority |

## Issue 2: colour cast (warmer, paler, greenish, "grey becomes brownish")

### Measured shift (matched exposure, linear chromaticity of plain white walls, SH3D colour (1, 1, 1))

| Case | SunFlow r/g, b/g | ours r/g, b/g | Reading |
| --- | --- | --- | --- |
| example7 (day, sky picture) | 1.034, 0.901 | **1.296, 0.758** | warm (+25 % red, −16 % blue) |
| example7-night | 1.050, 0.857 | **1.269, 0.622** | warm, more so (−27 % blue) |
| tiny-flat-35m2 (day, sky picture, grass ground) | 1.002, 0.925 | **0.821, 0.689** | green (both red and blue −18 to −25 %) |
| modern-flat (day, physical sky, sun 15°) | 1.003, 0.984 | 0.926, 1.015 | slightly cool (low orange sun + blue sky2 mix) |
| modern-flat-night | 1.014, 0.971 | 1.117, 0.893 | warm |

Materials (`scripts\permat.json` has every material of five cases): Example7's bricks (material 41, textured) SunFlow
1.878 / 0.488, ours 2.449 / 0.379; the sofa (material 161, untextured, Kd raw 0.212 / 0.169 / 0.126) SunFlow
1.260 / 0.696, ours 1.434 / 0.755, at 0.30 of SunFlow's luminance; Tiny Flat's light bed (material 40) SunFlow 0.995 /
0.917, ours 0.756 / 0.754 (mint).

**The cast is there at night too**, so it is not only the daylight's colour.

### Causes, each tested

**(a) By day: the LuxCore sun's colour (proven, Example7).** LuxCore 2.10.1's `sun` at turbidity 6 on a white matte
plane (`scripts\luxsun.py`): r/g, b/g = 1.860, 0.386 at 15.5° (Modern Flat), 1.500, 0.571 at 26.2° (Alps Hotel), **1.335,
0.702 at 42.9° (Example7)**, 1.298, 0.738 at 51.5° (Tiny Flat). SunFlow's sun is a sphere light of radiance
`homeLightColor × 40 × √(sunColor)` (PR:546–558); SunFlow's own `SunSkyLight` gives sunColor r/g, b/g 1.526, 0.400 at
15.5°, 1.050, 1.020 at 42.9°, 0.970, 1.130 at 51.5° (`scripts\sun.jsh`), and the square root halves that again: 1.025,
1.010 at 42.9°. So SunFlow's sun is near white wherever it is above about 30°; ours is a warm 4500 K-ish sun (it is
"white-balanced" for D65, a camera's daylight setting would make it neutral).
Experiment `e7-sunwhite` (the sun's gain set to (0.749, 1, 1.424), green-normalised, nothing else changed):

| Example7, matched exposure | walls r/g, b/g | bricks r/g, b/g | floor texture | sofa |
| --- | --- | --- | --- | --- |
| SunFlow | 1.034, 0.901 | 1.878, 0.488 | 1.296, 0.636 | 1.260, 0.696 |
| ours | 1.296, 0.758 | 2.449, 0.379 | 1.583, 0.544 | 1.434, 0.755 |
| **sun made white** | **1.026, 0.931** | **1.884, 0.487** | 1.234, 0.688 | 1.180, 0.858 |
| sun at √ of its colour (`e7-sunsqrt`) | 1.151, 0.836 | 2.141, 0.429 | 1.402, 0.600 | 1.298, 0.802 |

The whole daytime cast of Example7 is the sun's colour. Picture: `2-example7-day_sunflow-fixed-sunwhite-auto.png`,
`2-example7-bricks-sofa_sunflow-fixed-sunwhite-auto.png`.

**(b) Tiny Flat's green: the grass ground bouncing in (proven).** The ground is textured grass (linear mean 0.078,
0.135, 0.011), lit by the sun at 51°, seen through the window by the room. Experiment `tf-greyground` (the ground's
texture replaced by grey 0.18): walls 0.821 / 0.689 → **0.966 / 0.836** (SunFlow 1.002 / 0.925), the white bed
0.808 / 0.812 → 0.949 / 0.969 (SunFlow 1.017 / 0.975), the light bed 0.756 / 0.754 → 0.885 / 0.887. Raw colours change
nothing there (`tf-rawcolours`: the room is textured). The rest is the sun and the sky picture's blue light. SunFlow
shows none of it because SH3D's SunFlow setup for an observer camera at "default" GI (both qualities,
`PhotoRenderer.properties`) uses **ambient occlusion** as daytime GI: `gi.engine ambocc`, bright colour (1, 1, 1)
(PR:560–569), i.e. a white ambient light, no colour bleeding; and its sky picture light has `samples 0` (PR:297), so the
picture lights nothing directly. Picture: `2-tiny-flat_sunflow-fixed-greyground-auto.png`.

**(c) Night: linearised lamp colours plus our bounce light (proven, Example7-night).** SunFlow's lamp radiance is
`power × lightColor × homeLightColor` with the bytes raw (PR:1425–1428); Example7's lamps are raw (0.637, 0.567, 0.417),
which we export linear as (0.365, 0.278, 0.146): r/g 1.31 instead of 1.12, b/g 0.53 instead of 0.74. And SunFlow sets a
GI engine only inside the daytime block (PR:524–570; "path" only when `globalIllumination=path`, not the default), so
its night renders have **no indirect light**; ours path-traces every bounce off warm wood and textiles.

| Example7-night, matched exposure | walls r/g, b/g | sofa | armchair | brick |
| --- | --- | --- | --- | --- |
| SunFlow | 1.050, 0.857 | 1.282, 0.657 | 1.336, 0.589 | 2.013, 0.397 |
| ours | 1.269, 0.622 | 1.629, 0.485 | 1.743, 0.383 | 2.465, 0.288 |
| colours raw (`e7n-rawcolours`) | 1.154, 0.735 | 1.485, 0.547 | 1.373, 0.561 | 2.178, 0.359 |
| direct light only (`e7n-directonly`, `path.pathdepth.diffuse=1`) | 1.137, 0.757 | 1.322, 0.717 | 1.714, 0.406 | 2.141, 0.366 |
| **both** (`e7n-raw-directonly`) | **1.040, 0.871** | **1.280, 0.677** | **1.318, 0.613** | 1.918, 0.432 |

About half the night cast is the colour space, half the bounce light; together they reproduce SunFlow. Picture:
`2-example7-night_sunflow-fixed-raw-rawdirect.png`. (Removing bounce light is not an option for a physically based
renderer; it only proves the attribution.)

**(d) Untextured colours darker and more saturated (the colour-space question of issue 1).** Linearising raises a
colour's channel ratios: the sofa's raw r/b 1.69 becomes 2.55. That is "grey colours are now brownish" for dark
grey-browns (sofa saturation 0.28 in SunFlow, 0.41 ours at the same exposure), and "dimmer" for every mid-dark colour
(sofa 0.30 of SunFlow's luminance, cabinet 0.38, dining table 0.04).

**(e) The shipped image's tone (measured).** `gpu-auto.png` (shipped: automatic exposure + Narkowicz's ACES fit per
channel, sRGB) vs `gpu-fixed.png`:

| Example7, sRGB 0–255 | SunFlow | ours, matched EV | ours, shipped (auto) | Plan 2 (auto) |
| --- | --- | --- | --- | --- |
| bricks | 147, 110, 78 (sat 0.47) | 186, 126, 79 (0.57) | **236, 207, 152 (0.36)** | 225, 190, 132 (0.41) |
| white wall | 157, 155, 147 | 140, 124, 108 | 206, 193, 176 | 182, 169, 155 |
| sofa | 58, 51, 42 (0.28) | 31, 24, 18 (0.41) | 50, 36, 26 (0.48) | 40, 28, 20 (0.50) |
| Example7-night sofa | 41, 35, 27 (0.35) | 31, 23, 13 (0.59) | 14, 8, 3 (**0.76**) | 13, 7, 3 (0.76) |

The "pale yellow bricks" exist only in the shipped image: the automatic exposure puts Example7 well above SunFlow's
brightness (walls 206 vs 157), and the curve, applied per channel without Narkowicz's own 0.6 input scale, starts its
shoulder low (x 0.5 → 0.62, x 1 → 0.80): the red channel is compressed first, so orange-red goes to yellow and loses
saturation. Its toe (no linear segment: slope 0.21 at 0, convex below about 0.1) does the opposite to dark colours: it
saturates them (the night sofa 0.59 → 0.76). Tiny Flat's beds are mint in both the fixed and the shipped image (cause b).

### Ruled out

- **Texture colour space:** decoded once in both. SunFlow's textured shaders, `uber` and `ibl` all call
  `TextureCache.getTexture(name, false)` and its JPG/PNG readers apply `RGBSpace.rgbToLinear` when not linear
  (bytecode of `TexturedDiffuseShader`, `UberShader`, `ImageBasedLight`, `JPGBitmapReader`); ours is LuxCore's
  `imagemap` with gamma 2.2 (`materials.py:46`, `scene_loader.py:359`). The 2.2 power vs the sRGB curve only darkens the
  darkest texels a little.
- **Task 5's specular layer:** the shift is the same in Plan 2 (table above), and the sofa's shift is explained by (a),
  (d) and (e).
- **White balance:** neither renderer has one; SunFlow's √(sun colour) acts as one for the sun only.

### Options

| | What changes, where | Effort | Risks / effect on calibrated values and bars |
| --- | --- | --- | --- |
| **2A (recommended)** | A neutral sun: the LuxCore sun's per-channel `gain` = the inverse of its own colour at the package's elevation and turbidity, normalised to keep its luminance (Y), set in `scene_loader._add_sky`; the colour from a small table measured once with LuxCore (as `scripts\luxsun.py` does) or computed by one tiny render at load. A variant: only partly neutral (e.g. √, as SunFlow; measured above, it leaves half the cast) | 0.5 to 1 day with tests | The sky (`sky2` or picture) stays blue, sunsets lose some warmth (choose full or partial); luminance kept, so L̄, the tone values, the day clamp and the sky gain stay as calibrated; check the night/day rules once. Physically, this is the camera's daylight white balance, not a light scaled to SunFlow |
| 2B | A white balance in the tone step (`tone.display`): per-channel gains from the sun's colour by day (and from the lamps' mean colour at night, as a camera's tungsten setting does) | 0.5 to 1 day | Also cools lamp-lit corners by day and every bounce; re-tones of old jobs change; the night variant would hide the warmth of lamps people chose on purpose |
| 2C | Raw light colours (and material colours): option 1B. Takes half the night cast and most of the "brownish greys" | see 1B | see 1B |
| **2D (recommended)** | A hue-keeping tone curve: the filmic curve on luminance (or on the largest channel) with the RGB ratios kept, a small desaturation only where a channel would clip; and/or Narkowicz's 0.6 input scale. `tone.filmic`/`display` only (`final.npz` unchanged, re-tone works for old jobs) | 0.5 to 1 day + re-deriving `tone.key` / `referenceLuminance` by contract §13's rules (half a day) | Changes every shipped image's look; the tone rules (a)–(c) and the clamps' `Nx` units (multiples of `referenceLuminance`) must be re-measured; bright saturated colours need a gamut rule |
| 2E | Tiny Flat's grass bounce: physically right; leave it (2A takes the sun's part), or give the ground a lower-saturation albedo for GI only | 0 / 1 day | Altering the ground's bounce departs from "physically based" |

## Issue 3: "too shiny somewhere"

### Search

For every material covering 800+ pixels in seven cases I compared the highlight spread at the matched exposure: the
99th percentile over the median of its luminance, and the share of its light in its brightest 5 % of pixels, ours vs
SunFlow (`scripts\shine-scan.txt`), then looked at Plan 2 | now | SunFlow crops of the top candidates. Wherever
SunFlow's image is readable (not clipped), its highlights are as strong or stronger than ours: Tiny Flat's mattress,
Example7's sofas and brass, Modern Flat's floor-lamp metal all shine more in SunFlow. Large parts of Modern Flat and
Rent-A9 are clipped white in SunFlow, so there the comparison cannot be made.

### Mechanism that can make ours shinier

LuxCore's `glossy2` uses Schlick's Fresnel on `ks`: its reflection grows towards grazing angles. Measured on the CPU, a
`glossy2` plane with `kd` 0 under a white environment (`scripts\fresnel.py`, reflected fraction):

| ks, α | at 1° | 45° | 70° | 80° | SunFlow `uber` (constant) |
| --- | --- | --- | --- | --- | --- |
| 0.113, 0.118 (SH3D "shiny" 0.25: Ks raw 0.25 → linear 0.0509) | 0.111 | 0.113 | 0.192 | **0.310** | √0.25 / 2 = 0.25 |
| 0.231, 0.072 (Ks linear 0.214, raw 0.5: Tiny Flat's light wood and bed covers) | 0.229 | 0.231 | 0.312 | **0.452** | √0.5 / 2 = 0.354 |
| 0.5, 0.072 (white Ks, s 64) | 0.496 | 0.495 | 0.542 | 0.629 | 0.5 |
| 0.04, 0.072 (no extension: Plan 2's dielectric) | 0.040 | 0.043 | 0.149 | **0.327** | none (SunFlow draws no layer) |

SunFlow's `UberShader` calls no Fresnel or power function (bytecode: only `sqrt`, `sin`, `cos`, texture and colour
calls), so its layer is the same at every angle. A camera at eye height sees floors at 60–80°, so a floor with a layer
reflects more in ours there even though it reflects less head-on (we take √ of the **linear** Ks, SunFlow of the raw).

### Candidates (crops in the diag folder, each Plan 2 | now | SunFlow)

| # | Surface | SH3D / exported | LuxCore (materials.py) | What the crops show |
| --- | --- | --- | --- | --- |
| 1 | **Rent-A9 marble floor** (material 4, room floor, textured) and its **white walls** (material 3) | SH3D shininess 0.25 → s 32, Ks (0.25, 0.25, 0.25) raw → `specularColorFactor` 0.0509, roughnessFactor 0.343 | `glossy2`, ks 0.113, α 0.118, kd texture × 1/(1 − 0.113) | Soft window reflections across the floor; the walls carry a sheen. SunFlow clipped white there: not comparable. `3-rent-A9-floor_plan2-now-sunflow.png` |
| 2 | **Tiny Flat's light-wood furniture** (material 9, textured: the bed base and headboard shelves, the dressing table; the bed covers 37 and 40 have the same layer) | roughnessFactor 0.268 (s 64), Ks linear 0.214 | `glossy2`, ks 0.231, α 0.072 | Sheen on the wood's top faces seen at a grazing angle; the floor (material 3) is matte. SunFlow's mattress is far shinier than ours. `3-tiny-flat-floor-bed_plan2-now-sunflow.png` |
| 3 | Modern Flat white window frames and wall uplights (material 10) | white, Ks linear 0.0732, roughnessFactor 0.275 | `glossy2`, ks 0.135, α 0.076 | Highest highlight spread of the scan (p99/median 9.7); SunFlow clipped. `3-modern-flat-left-lamp-frames_plan2-now-sunflow.png` |
| 4 | Example7 brass fireplace insert (material 42) | colour (0.658, 0.503, 0.047) linear, Ks 1.0, roughnessFactor 0.21 | `glossy2`, ks 0.5, α 0.044, kd scaled to (1, 0.764, 0.071) (R21/R22) | Glowing pale lemon in the shipped image, olive brass in SunFlow; at the matched exposure ours is as saturated as SunFlow's, so mostly the tone (2D). `3-example7-brass_plan2-now-sunflow.png` |
| — | Not shine: Modern Flat's "Black Dining table" (material 32) | Kd raw 0.133, matte | `matte`, kd 0.016 | Looks like black glass; it is matte and dark (issue 1's cause). `3-modern-flat-table_plan2-now-sunflow.png` |
| — | Not shinier than SunFlow: Example7 table, sofa; Modern Flat floor lamp (material 151, ks 0.5) | | | `3-example7-table-floor_…`, `3-example7-sofa_…`, `3-modern-flat-left-lamp-frames_…` |

Not proven: which piece Suhayb meant. Candidates 1–3 are surfaces whose specular layer is new in this branch (Task 5; Rent-A9's floor and walls take the home's shininess 0.25);
under Plan 2 they had the 0.04 dielectric layer, which also rises to about 0.33 at 80°.

### Options

| | What changes, where | Effort | Risks |
| --- | --- | --- | --- |
| 3A | Weaken the grazing rise for the SunFlow-mapped layer: e.g. scale `ks` down by the Fresnel gain expected at the surface's typical angle, or use a rougher lobe for rooms and walls (floors and walls are where the camera looks at grazing angles). `materials.py` (+ the item kind in `extras` if rooms are to differ) | 0.5 day + a look check | A heuristic; head-on highlights get weaker still than SunFlow's |
| 3B | Take √ of SunFlow's raw Ks (`ks` = √(srgb(Ks)) / 2): head-on as SunFlow (stronger), grazing stronger too. Fits option 1B | 0.25 day | More shine overall, the opposite of the complaint unless it was about head-on weakness |
| 3C | Nothing until Suhayb names the piece (one crop from the list above is enough) | 0 | — |

Recommended: 3C first (ask with the crops), then 3A if he points at a floor, a wall or a large flat top.

## Files

- Pictures (Windows paths, all in `C:\Users\Suhayb\AppData\Local\Sunroom\compare\diag-20261121-142733\`):
  `1-cabinet-sunflow_orig_raw26_noglass_rawcolours.png`, `1-modern-flat-full_sunflow-fixed-rawcolours.png`,
  `2-example7-day_sunflow-fixed-sunwhite-auto.png`, `2-example7-bricks-sofa_sunflow-fixed-sunwhite-auto.png`,
  `2-example7-night_sunflow-fixed-raw-rawdirect.png`, `2-tiny-flat_sunflow-fixed-greyground-auto.png`,
  `3-rent-A9-floor_plan2-now-sunflow.png`, `3-tiny-flat-floor-bed_plan2-now-sunflow.png`,
  `3-modern-flat-left-lamp-frames_plan2-now-sunflow.png`, `3-modern-flat-table_plan2-now-sunflow.png`,
  `3-example7-brass_plan2-now-sunflow.png`, `3-example7-table-floor_plan2-now-sunflow.png`,
  `3-example7-sofa_plan2-now-sunflow.png`.
- Experiment folders (package copy + GPU render + `gpu-fixed.png`): `mf-raw26`, `mf-noglass23`, `mf-rawcolours`,
  `e7-rawcolours`, `e7-sunwhite`, `e7-sunsqrt`, `e7n-rawcolours`, `e7n-directonly`, `e7n-raw-directonly`,
  `tf-rawcolours`, `tf-greyground`.
- Scripts and numbers: `scripts\` (`idrender.py`, `modpkg.py`, `diagmeasure.py`, `permat.py`, `luxsun.py`,
  `fresnel.py`, `sun.jsh`; `diag-*.json`, `permat.json`, `shine-scan.txt`); `sungain.py` and `luxprops.py` beside them.

## What I could not prove

- Which surface Suhayb finds too shiny (issue 3): mechanism and candidates only.
- Whether a neutral sun (2A) plus a hue-keeping curve (2D) satisfies Suhayb without raw colours (1B): the experiments
  isolate each cause; no combined render was made.
- The exact share of the glass veil in the cabinet's murkiness after 1B (door region 85 vs SunFlow's 103 with the body
  raw): partly the glass's noisy reflection, partly the inside's remaining bounce difference.
