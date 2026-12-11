# Phase 2 Plan 9: bounced light, the missing contact shadows (BL-115), and the rest of the group (BL-130, BL-107, BL-131, BL-132)

Short design. Status: approved by Suhayb, 9 Dec 2026 (approach 1, “measure first”).
Model: `docs/superpowers/specs/2026-12-08-phase2-plan9-white-point-bounce-design.md`. Starts from renderer 0.10.0 as merged on
main (`24aa4c1`).

## Why

P2-9's bounced-light group was slotted on 6 Dec from the dry run's fails. Its likely common cause was BL-130 (walls that reflected
100 %): IQ6 (floating shadows), Tiny Flat's green tint and EX1 (day frames washed out). Since then the wall cap 0.85
(renderer 0.9.0) and W = W_t by day (renderer 0.10.0) have shipped. So the group was re-asked on 0.10.0's images before anything
was designed.

## The re-ask on 0.10.0 (9 Dec 2026)

Run `compare\20261209-012312-wp-total` (renderer 0.10.0, Standard, the 30 review packages). Page `look\verdicts.html`, built from a
subset bank `bounce-bank-20261209.json` in the run folder (the 7 Dec way: a scratch wrapper skips the bank's coverage rule; each
question's wording and boxes were still checked, and the subject check passed). Answers:
`%USERPROFILE%\Downloads\answers-20261209-012312-wp-total.json`, 10 of 11.

| Question | Answer | Expected |
| --- | --- | --- |
| Modern Flat, the chairs' shadows (`mf-legs`) | **no shadow at all** | dark right under each leg |
| Modern Flat, the plant pot's shadow (`mf-plant`) | not sure | dark right under it |
| Tiny Flat, the chair's shadows (`tf-chair`) | **faint: the chair seems to hover** | dark right under each leg |
| Example7 at night, under the table (`e7n-table`) | not sure | darker under the table |
| Modern Flat, how bright (`mf-bright`) | about right | about right |
| Tiny Flat, how bright (`tf-bright`) | about right | about right |
| Alps Hotel, how bright (`al-bright`) | about right | about right |
| Example7, how bright (`e7-bright`) | not answered | about right |
| Modern Flat, the white wall's light (`mf-shading`) | gentle shading | gentle shading |
| Tiny Flat, a tint over the picture (`tf-cast`) | **greenish** | natural |
| Tiny Flat, the wall up close (`tf-blotch`, Standard) | smooth | smooth |

So, item by item:

- **BL-107 (EX1)** passes on three day homes. It closes at this plan's checkpoint as fixed by the wall cap (BL-130). The full gate
  asks Example7's question again.
- **BL-131 (blotches at High)**: Tiny Flat (Suhayb's Small-flat) is smooth at Standard's 64 samples, half of High's. It closes after
  one High render of Tiny Flat on 0.10.0 is checked smooth too (step 4). It is not designed here.
- **BL-132** is half settled. Its fault (by day W ignored the bounce) was fixed by BL-158, so it is marked done. The picture still
  reads greenish: the green of the lawn bounce itself is a new item, BL-164 (below).
- **BL-130** is left with its three symptoms: EX1 now passes, the green goes to BL-164, and IQ6 is this design. BL-130 closes at
  the checkpoint.
- **BL-115 (IQ6)** is the fault this design is about.

## What was measured (IQ6, Modern Flat, the run's `measure.npz`)

- On the floor around the chairs the bounced light (`INDIRECT_DIFFUSE` ÷ `ALBEDO`) is about 50 times the direct light
  (median 83 against 1.8). On Tiny Flat it is about 180 times (85 against 0.46).
- The direct layer draws the chairs' shadows (from the ceiling lights), touching the legs, so the geometry does not float.
- The bounced layer shows no dip under the chairs, in the raw film and after the denoiser alike, so OIDN is not what removes them.
- SunFlow and YafaRay show dark shadows under the chairs because their rooms are lit mostly by the ceiling light (`lights.ceiling`)
  and their daylight is much weaker (their windows read dark). Their pictures are not evidence of the right answer.

Whether a room lit by a sun patch's bounce through a side window should show this little occlusion is not known. That is what
step 1 answers.

## Approaches considered

1. **Measure first (chosen, Suhayb, 9 Dec).** A test room with a known answer tells whether LuxCore's bounced light occludes as it
   should. Light groups on the real homes tell what lights the floor under the chairs. Then fix the fault if there is one, or ask
   Suhayb, blind, if there is none.
2. Change the light balance directly (floor and wall reflectance, path depth): every value would be fitted to these scenes with no
   source, against the rule of no scene-fitted tunings.
3. Add contact shadows with LuxCore's ambient occlusion layer multiplied into the image: shadows for certain, but a fake against the
   physically based look decision. Kept only as a last resort, and only with Suhayb's say.

## The design

### Step 1: the test room (is the bounce's occlusion right?)

A closed box room built in Python as a glTF package (a render-core test fixture: the question is LuxCore's light transport, not the
export), 4 × 4 × 2.6 m, with a table: a 1 × 1 m top, 0.75 m high, on four thin legs. Two lightings:

- (a) **Ceiling only:** the ceiling is a diffuse emitter, and the walls and floor are black. The floor's irradiance under the table
  against the open floor is analytic (the form factor of the ceiling's visible part, parallel rectangles less the table top's
  shadow).
- (b) **Bounce:** a small emitter is hidden from the floor (a cove light shining at the ceiling), and walls and ceiling have
  reflectance 0.85 (the wall cap). The floor is lit only by bounced light, as in Modern Flat. The expected ratio under the table
  comes from an independent estimate: a small numpy radiosity solve of the same box (patches, form factors by ray casting, no
  LuxCore).

Each lighting is rendered with the renderer's own engine settings (Standard and High, two seeds). The ratio under the table
against the open floor is compared with its expected value. The bar comes from the estimate's own error (its patch size, measured
by halving it) and from the renders' seed spread. No bar is invented.

### Step 2: light groups on the real homes (what lights the floor?)

LuxCore's radiance groups (`RADIANCE_GROUP` film outputs; a light's `id`, a mesh emitter's `emission.id`; names checked in the
installed `pyluxcore` library, 9 Dec) split each pixel's light by its source: sun, sky picture, lamps and ceiling lights,
glows. A tools-only `render --light-groups` writes them into `measure.npz` (the protocol never asks for them).
It runs on Modern Flat, Tiny Flat and Example7 at night, and on one off-pack home with furniture, by day (`bedroom` or
`modern-office`). Per case it reports each group's share of the floor's light around the furniture, and each group's dip under it.

### Step 3: decide by the result

- **The test room is wrong** (the bounce occludes less than its estimate, beyond the bar): it is a renderer fault, found and fixed
  in this plan (for example a material's visibility flags, a path-depth or clamp effect), and the comparison run is rendered again.
  The re-ask (`mf-legs`, `tf-chair`) is then asked again, blind, today against fixed.
- **The test room is right:** the renderer draws what a room lit by that light looks like. The light groups then say which light
  makes the room so even (most likely the sun patch's bounce). Suhayb is asked, picture first and blind, whether the light balance
  looks wrong (for example the daylight too strong against the lamps), and only a change with a source is made. Otherwise IQ6 goes
  to the gate as a known fail with its reason: physically right, the eye disagrees.

### Step 4: the closing checks

- One High render of Tiny Flat on 0.10.0. If its walls are smooth (by eye, from Claude's look at the crop, and `grain`), BL-131
  closes; if not, it stays open for Phase 3 with the figure.
- The records: BL-107, BL-130, BL-131 (if smooth) and BL-132 done at the checkpoint, each note naming the re-ask; BL-115 by the
  outcome of step 3.

### BL-164 (new): Tiny Flat's green bounce

The lawn's bounce is green, and W = W_t balances 85 % of it away (D 0.85). The picture still reads greenish on 0.10.0. The 8 Dec
diagnosis left one question open: why SunFlow's and YafaRay's bounce is less green (their back wall Duv +0.005 against ours
+0.0117). This plan does the diagnosis only, using step 2's light groups (how much of the wall's light comes through the ground's
bounce) and the 8 Dec grey-ground variant. The fix, if any, gets its own short design, because it touches the sky and ground model.

## Untried LuxCore tools, and their cost

| Tool | What it would do here | Cost | In this plan |
| --- | --- | --- | --- |
| Radiance groups (`RADIANCE_GROUP`) | split the light by source (step 2) | one film buffer per group, GPU memory; minutes per case | yes |
| Ambient occlusion output (`AO`) | measure occlusion directly; or fake contact shadows | cheap; as a fake it breaks the physical look | as a measure only, if step 2 needs it |
| Environment light visibility cache (`<light>.visibilitymapcache.*`) | samples the sky picture through windows better: less noise in window-lit rooms | a build at scene start; memory | no: noise, not shadows (BL-149's) |
| PhotonGI indirect cache (`path.photongi.indirect.*`) | faster bounced-light convergence | bias, build time, memory; a cache that does not follow the camera | no: noise (Phase 3) |
| Adaptive sampling (`film.noiseestimation.*`, `sampler.sobol.adaptive.strength`) | more samples where the image is noisy | a warm-up; changes the halts | no: noise (Phase 3) |
| Direct light sampling cache (`DLS_CACHE`) | | tried and dropped (engine.py: builds without bound) | no |

## How it is checked

- Unit tests: the radiosity estimate against its own analytic case (lighting (a)); `render --light-groups` writes groups that sum
  to the total within the film's rounding; a package with no group lights renders as before.
- The test room's figures and the light groups' shares go in `docs/phase2-log.md`. Each decision goes in `docs/decisions.md`.
- Every verdict is Suhayb's, blind and picture first, as multiple choice.

## What would stop it

- The test room cannot be made to agree with its own estimate on lighting (a) (the analytic case). Then the method is wrong, and
  IQ6 goes to the gate as a fail with the measurements so far.
- Step 3 finds no fault and Suhayb sees nothing wrong with the light balance. Then IQ6 is accepted as a known fail, its reason on
  the gate page. Approach 3 is not taken without his say.

## Non-goals

Noise in dark rooms (BL-149, Phase 3); the lawn bounce's fix (BL-164's own design); any change to the white point or the meter;
the window view and painted sky group (EX2, MT7); the four small items.

## Left to the builder

The test room's exact shape and emitters (within the above); the radiosity estimate's patch size; how `render --light-groups`
assigns groups (by light kind is enough); which off-pack home is used in step 2.
