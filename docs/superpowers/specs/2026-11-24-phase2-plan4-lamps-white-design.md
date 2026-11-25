# Phase 2 Plan 4: lamps that glow, white walls in bounced light — design

Status: **approved by Suhayb on 24 Nov 2026** (builder check done and folded in, §11; no independent review).
The next plan after Plan 3 (`docs/superpowers/specs/2026-11-22-phase2-plan3-eye-look-design.md`, merged 23 Nov). It
is the "material and lamp translation" plan of Plan 3's decision D3, cut down by Suhayb to what he saw fail (§2). The
lenses and the Phase 2 gate come after it, in their own plan. Binding where this document is silent: the Phase 2 design
(`2026-11-18-phase2-visual-quality-design.md`), the Plan 3 design, `docs/scene-contract.md`, `docs/look-rules.md`,
`CLAUDE.md`.

Evidence read for this design:
- `docs/superpowers/plans/2026-11-22-phase2-plan3-backlog.md`: the verdicts of 23 Nov, the CW1 fail and its measurements,
  the lamp finding, the forward notes.
- `docs/phase2-log.md`, "Plan 3": the verdict round and the fix round (Task 18), where CW1's cause was measured.
- `docs/audit/2026-11-24-lamp-recon.md` (new): what surrounds each lamp's light in the golden homes, with its scripts.
- `vendor/.../j3d/PhotoRenderer.java` (PR): SunFlow's lamps are invisible sphere lights (PR:1533-1539) or, for lamps with
  light-source material names, emitting shapes that are drawn (PR:1216-1223).
- The crops Suhayb looked at on 24 Nov: `%LOCALAPPDATA%\Sunroom\compare\lamps-question\example7-night-lamps.png`.

## 1. Intent

Phase 2's aim is that Suhayb reaches for GPU Photo instead of SunFlow on his own homes. Plan 3 made the eye the look
reference and judged 44 rules by eye: 41 passed. What he saw fail, or noted:

1. **Lamps don't look on.** Each SH3D light source is an invisible light: it lights the room, but nothing in the image
   glows. A wall light over Example7's fireplace is a dark silhouette at night. ("lamp is not lit in GPU renders".)
2. **White walls look bluish at the low sun and at dusk** (CW1, tone part). Example7's walls get almost no direct light
   then (0 % at low sun and dusk, 37 % by day); they are lit by skylight bounced round the room at 8,100–9,900 K, while the
   white point W is measured from direct light only (4,600–6,800 K), on purpose (Plan 3 §5.2: a coloured room's bounce
   must not tint the image).
3. Fireflies (IQ2) and denoiser blotches (IQ3): not in this plan (§3).

This plan makes a lamp that is on look on, and makes white walls lit by bounced light look white, without letting a
coloured room tint the picture.

**Success:** Suhayb's eye verdicts pass MT10 (lamps) and CW1 on pages with cameras aimed at lamps and on the day, low-sun
and dusk cases, no rule he passed on 23 Nov fails, and the automatic checks of §8 pass.

## 2. Decided with Suhayb (23–24 Nov 2026)

1. **Order** (23 Nov): this plan before the lenses plan.
2. **Scope: "What I saw"** (24 Nov): lamps that look on, and the bluish walls. Everything he passed on 23 Nov stays as it
   is. The rest of D3's translation list (lamp power formula, roughness, shine, metals, kinds of glass, sky turbidity, the
   unread sun values) and IQ2/IQ3 stay in the backlog, not done here.
3. **"Lit" means the lamp itself glows** (24 Nov, shown SunFlow and GPU crops side by side): the bulb, or the glass around
   it, glows where it can be seen, as a real lamp does. Not SunFlow's look, where the lamp is not drawn and the wall next
   to it burns out to white.
4. **Grey lamps keep the colour the author picked** (24 Nov): SH3D's "White light source" (`#BBBBBB`) stays white light;
   coloured lamps keep their colour. No Kelvin field, no warm default, no dialog setting.
5. **Bulb plus glowing glass** (24 Nov; option 2 of three, §6.1): a small white-hot bulb where the light can be seen
   directly; the lamp's own glass around a light turns frosted and glows. Opaque shades stay opaque (lit inside, dark
   outside); no translucent shades.

6. **Only the sky's bounced light counts in the white balance** (24 Nov, after the builder check, §11 Q1): bounced light
   may move W only toward the sky's colour (cooler). Warm bounce (a wood floor) and green or magenta bounce (a coloured
   room) are not counted, so wood rooms and night images keep the look he passed on 23 Nov. The alternative, counting warm
   bounce too (walls over wood whiter, night rooms with wood a little cooler), was not chosen.

**Shown to Suhayb on 24 Nov with no objection, confirmed by approving this design:** the CW1 fix measures W on
near-neutral surfaces under the total light (direct plus bounced), within item 6's rule, and the automatic `cw1` check is
redefined with it (§5.5, §5.6).

## 3. Goals, non-goals, anti-goals

**Goals**

1. **A lamp that is on shows its light** ([AC-11-4], proposed): where the lamp's own glass surrounds the light, that glass
   glows evenly in the lamp's colour (frosted: the inside is not seen sharply); where the light can be seen with no glass
   in the way (candles, looking up into an open shade), a small bulb glows, fitted inside the lamp's body. Day and night
   alike, as real lamps do.
2. **The room is lit as before:** what the lamps send into the room changes by no more than [TH-50] (proposed: ±5 % of
   today's irradiance on the patches of a calibration home per lamp class, §5.8). "Today" is the same renderer with the
   glow switched off (§5.8), not a second install.
3. **White walls in bounced light look white** ([AC-31-5], proposed): Example7's wall box (x 380–560, y 10–150 of the
   comparison camera) at low sun, dusk and day reaches b* ≥ [TH-51] (proposed −8; today −10, −13, −7).
4. **Only the sky's bounce moves W** (§2 item 6): Plan 3's guard tests (`test_white_point.py`: the closed green room, the
   warm wood floor, the sunlit white floor beside a shaded green wall, swapped wall colours) still hold, and **new tests
   with bounced light** (those feed only direct light) hold too, each at Δuv 0.005 ([TH-49]'s value) from the stated W:
   a white ceiling in a green room and white walls over a large wood floor, under white light and under the sun, keep the
   direct-only W; white walls lit by skylight bounce move W toward the sky's colour; a night room of warm lamps over a
   wood floor keeps the direct-only W.
5. **The `cw1` check measures what CW1 says** (§5.6), so its marks can be read without the eye verdict beside them.
6. **Lamps can be judged:** comparison cases with cameras aimed at lamps (§5.7), and a verdict round on the rules this
   plan can move (§5.9).

**Non-goals** (each stays in the backlog or is dropped as noted)

- Translucent lampshades (option 3, §6.1); bloom, glare or a halo round bright lamps (Plan 3's D2: one global curve; MT10's
  "halo" is not built: the core clips to white through the curve).
- Lamp colour temperature, a Kelvin field, a warm default for grey lamps (§2 item 4); CAM16's degree of adaptation from the
  adapting luminance (Plan 3 backlog, forward note: it matters once lamps are warm, which they are not made here).
- The rest of the translation list (§2 item 2), the glass of anything that is not a lamp's own glass round its light.
- IQ2 fireflies, IQ3 denoiser blotches, night grain (AC-20-3): Phase 3's presets or a sampling plan.
- Lenses and the Phase 2 gate: the next plan.
- Lights with no lamp body (invisible "light source" pieces, 13 in the golden homes): they stay invisible, as the author
  placed them and as SunFlow and SH3D's 3D view show them.
- The ceiling-light option's spheres: invisible, as SunFlow's (unchanged). Lamps whose light-source material names already
  make their shapes glow (`lights.mesh[]`, Modern Flat 11, Tiny Flat 15): unchanged.
- Any exporter, plugin or dialog change (§4).

**Anti-goals** (failure even if it works)

- A lamp that is off (power 0), or on a hidden level, glowing.
- A glowing bulb poking through a lamp's glass or shade, or a glowing ball floating where an invisible light was placed.
- Faking: making the room brighter or darker because the lamp now glows (goal 2's bar), or fitting lamp power to SunFlow.
- A white balance pushed off by a green, red or wood-coloured room (goal 4).
- More fireflies than today: no case's `speckles` or `grain` above run `20261123-005036`'s by more than 10 %.
- Previews slower than TH-04; any change to the open home; threshold values typed into code; Suhayb's home or its renders
  in git.

## 4. Constraints

- **Renderer only.** Every input is already in exporter 0.3.0's packages: `lights.point[]` (`objectId`, `node`, `position`,
  `radius_m`, `power_W`, `color`), `objects[].nodes`, the glTF materials. So the plugin stays 0.3.0 and `MIN_RENDERER`
  "0.3.0"; the renderer becomes **0.5.0**; protocol v1 unchanged (additive notes at most). Packages already on disk render
  with glowing lamps; no reinstall of the plugin.
- LuxCore 2.10.1 (`pyluxcore`), Python 3.13; no new dependency unless the builder shows it is needed (then ask).
- Re-tone: a job of renderer 0.4.0 re-tones as it was toned (its `final.npz` records W and the tone); a 0.5.0 job records
  its new W the same way.
- Thresholds only from `config/thresholds.json`; until the workbook carries [TH-50], [TH-51], their bars live in `checks`
  of `config/tunables.json`; proposals go in `docs/requirements/review.md` (a §9 for Plan 4).
- Windows renderer install as today (`render-core/tools/install_windows.sh`); the comparison and the look pages as Plan 3
  built them.

## 5. The design

### 5.1 Which lamps glow, and where (renderer, per point light)

For each `lights.point[]` entry with power above 0, the renderer looks at the lamp body: the primitives of the light's own
`objects[].nodes`. Rays from the source centre against the lamp body only (the recon's method,
`docs/audit/lamp-recon/recon.py`) decide what surrounds the light:

- **Glass cover:** the lamp's own glass primitives (`KHR_materials_transmission`) that rays from the source hit first, on
  enough of the directions. In the golden homes: 23 sources inside glass, 28 with glass plus opaque (wall uplights).
  These primitives become the lamp's **glowing glass** (§5.2).
- **Seen directly:** a source with no glass cover but a body (candles, hoods, open shades, nearly closed shades: 40 in the
  golden homes) gets a **bulb** (§5.3): you see it when you look into the open side.
- **No body:** unchanged, an invisible sphere light.

A bulb or socket mesh the source sits on (within a few mm; Tiny Flat's pendant, Alps Hotel's "Lamp") is skipped when
deciding the class, as the recon did; what the builder does with that mesh (it stays as it is, or it is the glowing glass
if it is glass) is the builder's, with the anti-goals as the bar. A glass primitive belongs to one cover even if two
sources of the same lamp hit it.

### 5.2 Glowing glass

The cover's glass is drawn frosted and gives off the lamp's light, as SH3D's own light-source shapes do (contract §8,
mesh lights: emission split by area, `normalizebycolor` false, efficacy η). **The light leaves from what glows, and only
as much as gets out today:** the source's invisible sphere light is replaced by the cover's emission, which carries the
share of the source's `power_W` that passes the cover today, in today's colour (the point light's `color` times the
glass's transmission colour). Today the light passes `archglass` whose `kt` is the glass's base colour (0.55–1.0 for lamp
glass), sometimes through two surfaces, so a grey globe lets out roughly 30–55 % (builder check, §11 Q3): emitting the
full watts would brighten those rooms 1.8–3 times and break goal 2. The share is measured or computed by the builder
(from `kt` and the rays of §5.1, or by rendering the lamp with the glow off); goal 2's bar decides. A lamp with several
sources inside one cover sums their shares. If a cover with glass plus opaque parts (an uplight open at the top) still
fails goal 2, the builder may keep part of the light as the sphere light and give the cover the rest.

"Frosted" means the glass glows evenly and the lamp's inside is not seen sharply through it. The LuxCore material
(`roughglass`, `archglass` with emission, a `matte` diffuser with emission, or another) is the builder's, after a spike
on Example7's hanging light and an uplight: it must glow evenly, keep the lamp's colour at its edges and clip to white at
its brightest through PBR Neutral (TM3), and must not add fireflies (§3).

### 5.3 The bulb

A visible emitting sphere at the source, of radius `r_bulb = min(radius_m, f × d)`, `d` the distance to the nearest
triangle of the lamp body and `f` below 1 (the builder's, so the sphere never touches the body; Plan 4's tunables), with a
floor so a bulb is never smaller than about a pixel at 1024 × 768 from 2 m. It carries the source's full `power_W` and
replaces the sphere light: shadows of a lamp whose bulb is smaller than its `radius_m` get sharper (LT1, judged again in
§5.9). In the golden homes 3 of the 40 seen-directly sources would poke through at `radius_m`; Alps Hotel's 17 nearly
closed lamps all would.

### 5.4 Brightness of what glows

What glows is far brighter than the room: its core clips to white through PBR Neutral, its edges keep the lamp's colour
(MT10, TM3). No exposure change: the incident meter reads the light on surfaces and leaves emitting pixels out
(`white_point.light_mask` drops any pixel with `EMISSION` above 0), so the glow does not move the exposure or W.

### 5.5 White walls in bounced light (CW1)

Today W is measured from direct light only: per pixel `e = DIRECT_DIFFUSE / ALBEDO`, over `white_point.light_mask`,
weighted `w = Y(albedo) × √Y(e)` (`white_point.py:40-86`). The change: **W also counts bounced light measured on
near-neutral surfaces, but only as far as it moves W toward the sky's colour** (§2 item 6).

- **Direct W** (`W_d`): today's, unchanged.
- **Total-light W** (`W_t`): the same weighted mean over pixels whose albedo is near-neutral (`max / min` channel at most
  1.1, the ratio `compare.py` already uses for its white wall; a tunable) and bright enough (`albedoFloor`), of
  `t = (DIRECT_DIFFUSE + INDIRECT_DIFFUSE) / ALBEDO` (LuxCore's film outputs; the builder checks that `INDIRECT_DIFFUSE`
  exists in 2.10.1 and what it holds, else `RADIANCE` less its specular and emission parts). Too few such pixels
  (`meterMinShare`): W = `W_d`.
- **Only the sky's direction:** W moves from `W_d` toward `W_t` only along the way to a higher correlated colour
  temperature (cooler, the sky's side), and never further from the blackbody and daylight curves (its Duv) than `W_d`.
  A `W_t` that is warmer than `W_d` (wood bounce, warm lamps' bounce at night) or tinted off the curves (a green or magenta
  room) leaves W = `W_d`; a `W_t` that is both cooler and tinted counts only its cooler part. How exactly the cooler part is
  taken (CCT and Duv in CIE 1960 uv, or a projection onto the daylight locus) is the builder's; the bars decide: goal 3
  (Example7's walls), goal 4 (the guard tests, old and new), [TH-48] and [TH-49].
- The 23 Nov fix round's offline try of "total light on near-neutral surfaces" moved the walls to b* −4, −7, −5, but its
  method was not kept (no script, no definition), so the builder rebuilds it from this section. With the sky-only rule
  the walls may land a little short of those values: if goal 3's bar is not reached, the builder reports the numbers and
  asks Suhayb (as Plan 3's fix round did) rather than widening the rule.
- **Night:** the same code. With the sun off the only bounce is the lamps' (warm or neutral), so W stays `W_d` and night
  images do not change (CW3, CW4 and [TH-49] as on 23 Nov); a night room of white lamps whose bounce reads cooler than
  `W_d` by noise must not move W by more than [TH-49]'s Δuv (a test).
- The previews measure W as the final does; [TH-48] (last preview against final, Δuv 0.003) still holds.
- `measure.npz` (with `--measure`) also writes `INDIRECT_DIFFUSE`, so the tools can measure W again.

### 5.6 The `cw1` check

Today (`plugin/tools/compare.py:804-826`) it compares the chroma of the brightest-direct-lit near-neutral surfaces after
balance with their chroma unbalanced, bar (1 − D) + `neutralChromaSlack` = 0.25; it fails on six day cases because those
surfaces are not lit by the one light W measured (Alps Hotel 2.14, Modern Flat 1.73, the ceiling-off pair 5.17, Tiny Flat
0.73, dusk 0.85, low sun 0.97). Redefined: measured on **the same near-neutral pixels W is now measured on, under the total
light**, so its assumption holds; the ratio keeps its bar, and a case with a chroma below `CW1_CHROMA_MIN` stays null. The
summary also prints Example7's wall box b* for the day, low-sun and dusk cases against [TH-51].

### 5.7 Lamp cases for the comparison

The golden cameras show few lamps (the recon: the camera sees the light for 5 of 104 golden sources, some of the lamp body
for 19). New comparison cases, built in code like Plan 3's variants (a camera set on the snapshot clone only): **at least
three lamp views**, chosen so that between them they show, close enough to judge (the lamp at least 40 px tall at
1024 × 768), at least two lamps of each class that glows: inside glass, glass plus opaque, open shade or hood. Night for
all; one also by day (a lamp that is on glows by day). Candidates: Example7's dining room (hanging light, wall uplights),
Modern Flat's living room (uplights, desk lamp), Alps Hotel inside a room (pendants, shades). SunFlow and YafaRay
references as for every case.

### 5.8 Measuring goal 2

The existing calibration homes (`CalibrationScenes`, contract §8) hold only a "White light source" with no lamp body and a
lamp whose shapes already glow, neither of which this plan changes (builder check, §11 Q2). So:

- **New calibration homes, one per lamp class that changes** (inside glass, glass plus opaque, open shade or hood, and a
  bare candle), each a catalog lamp of SH3D 7.6.1 in the usual calibration room with its patches, built in code in
  `CalibrationScenes` (Java, `-Dsunroom.calibration=true`) like the others.
- **The baseline is the same renderer with the glow off:** a tunable (`lamps.glow`, default true) and, for the tools, a
  CLI flag that renders lamps as renderer 0.4.0 did (invisible sphere lights). `compare.py --calibration` renders each
  lamp home both ways and writes the ratio per patch against [TH-50].
- **In WSL** (`pytest`, CPU): fixtures of each class (a small lamp body of glass or opaque triangles in a closed box)
  check the same ratio at a coarser tolerance, so a regression shows without Windows.

### 5.9 The verdict round

As Plan 3's (`look_pages.py`, `verdicts.json`, multiple-choice questions, whole frames for the white-balance rules):
**MT10** and **CW1** on the new and the existing cases, and every rule this plan can move: CW2, CW4, CW5, CW6 (W changes
every day image), EX3, EX5, LT1 (sharper bulb shadows), LT6, TM3 (glow clips to white), MT6 and MT7 (lamp glass, lamps
reflected at night), IQ2 (no new fireflies). One fix round as Plan 3's (spec §8 there): its allowed changes are this plan's
tunables (classification thresholds, `f`, the frosted material's values, the guard's parameters).

## 6. Approaches considered

### 6.1 How lamps glow (Suhayb's pick: 2)

| | Approach | Trade-off |
| --- | --- | --- |
| 1 | A small bulb at each light only | Smallest, no guessing; a glass globe shows a dot behind clear glass, not a glowing globe |
| **2** | **Bulb where seen directly, the lamp's own glass round a light glows (frosted)** | Covers what the camera mostly sees (51 of 91 golden lamps with a body have glass round the light); opaque shades stay dark outside |
| 3 | 2 plus light-coloured opaque shades let light through | Has to tell fabric from metal by colour alone (no names): some white metal pendants would glow wrongly |
| — | SunFlow's way: nothing drawn, the wall burns out | Not what Suhayb means by lit (§2 item 3) |

### 6.2 Where the lamp is classified (Claude's call)

In the **renderer**: it has every input, packages on disk benefit, no plugin release. The alternative, the exporter
writing covers and bulbs into the package (as `lights.mesh[]` entries), would sit nearer SH3D's model but needs plugin
0.4.0, a reinstall and a contract change for little gain. The contract's renderer notes (§8) describe the rule.

### 6.3 CW1

| | Approach | Outcome |
| --- | --- | --- |
| **a** | **W counts bounced light on near-neutral surfaces, with a coloured-room guard** | Picked: the only change the fix round found that moved the walls (b* −4, −7, −5) |
| b | Prefer near-neutral pixels, direct light only (the grey-card preference) | Tried 23 Nov: walls b* −4 to −21, no help |
| c | Another weight exponent (0, 0.25, 1) | Tried 23 Nov: no help |
| d | A lower D, or D from CAM16 | Moves every image, not the cause; CAM16 D waits for warm lamps |
| e | Leave it | CW1 stays failed at the gate |

## 7. Documents and requirements to change

- `docs/scene-contract.md`: §8 renderer notes (glowing glass, bulbs, what stays a sphere light), §13 (W from total light
  on near-neutral surfaces, the guard), the `final.npz` / `measure.npz` entries if any change.
- `docs/look-rules.md`: CW1's "today" text and "What the tone stage does now"; **MT10 amended to match §2 item 5 and Plan
  3's D2** (builder check, §11 Q5): "You should see" keeps the glowing glass and the bulb core clipping to white;
  a shade glows only where it is translucent, and SH3D cannot tell a fabric or paper shade from a metal one, so an opaque
  shade stays dark outside and lit inside (not a fail); the "halo" goes (no bloom: one global curve, D2). The verdict
  question quotes the amended rule.
- `docs/decisions.md`: §2's decisions and the builder's calls; `docs/requirements/review.md` §9: [AC-11-4], [AC-31-5],
  [TH-50], [TH-51].
- `CLAUDE.md`: renderer 0.5.0, the comparison's new cases, the commands that change.
- `docs/phase2-log.md`: a "Plan 4" section; `docs/superpowers/plans/2026-11-22-phase2-plan3-backlog.md`: mark the lamp
  finding and CW1 done or moved.

## 8. Done condition

- WSL `pytest` (render-core, `test_compare.py`, `test_look_pages.py`), `./gradlew build windowsTest validateTestPackages`,
  `m3_check.py`, `m3_check.py --golden`, `win_e2e.py` pass as in Plan 3 (known flaky tests as recorded).
- Unit tests, tagged with their AC: each lamp class on fixtures (glass cover glows and emits the power; a bulb fits inside
  its shade; no body stays invisible; power 0 and hidden levels glow nothing); goal 2's bar on the calibration scenes; the
  guard tests and the wall test for W.
- A comparison run with the lamp cases; `compare.py --summary` passes or lists only accepted misses; look pages built.
- Suhayb's verdicts: MT10 and CW1 pass; no rule he passed on 23 Nov fails (after the one fix round).
- Suhayb's OK to merge (the branch runs in its own worktree, subagent-driven).

## 9. Risks

- **Emitting glass in LuxCore** may be noisy or not glow evenly; the spike in §5.2 comes first, before the classification
  is wired in.
- **Misclassification:** a lamp whose glass is a decorative part away from the light, or a cover hit on few directions.
  The thresholds are tunables; the lamp cases show the result.
- **More emitting triangles** (Alps Hotel has 64 sources) may slow light sampling or the previews (TH-04, measured by
  `m3_check.py`).
- **W moves every day image:** CW rules are re-judged (§5.9); the exposure (the incident meter uses W) may shift a little;
  band (b) and EX1 are re-measured.
- **The guard** may not reach both bars (§5.5): then Suhayb decides.

## 10. Left to the builder

The classification thresholds and the bulb-mesh skip distance (start from the recon's); `f` and the bulb's floor; the
frosted material and its values; how the share of light a cover lets out today is measured, and whether a
glass-plus-opaque cover keeps part of its light as a sphere (by goal 2's bar); how "the cooler part" of `W_t` is taken
(§5.5); the lamp calibration homes' lamps and patches; the lamp cases' cameras; test fixtures; note and log wording.

## 11. Builder check (24 Nov 2026)

A fresh reader, as the builder, asked five questions. How each was taken:

1. **What must the coloured-room guard reject?** Plan 3's guard tests feed direct light only, so any guard passes them,
   and warm wood bounce lies along the same warm-to-cool line as the sky's blue. **Suhayb's** (24 Nov): only the sky's
   bounce counts (§2 item 6); §5.5 says how, goal 4 lists the new tests with bounced light and their expected W.
2. **Where is goal 2 measured, against what?** The calibration homes hold no lamp class that changes. **Claude's call:**
   new lamp calibration homes and a glow-off switch for the baseline, plus WSL fixtures (§5.8).
3. **Full watts or what the glass lets through?** Full watts would brighten glass-covered lamps 1.8–3 times. **Claude's
   call, from goal 2:** the cover emits what passes the glass today (§5.2).
4. **Does the new W apply at night?** Answered by item 1: the same code, and with only the lamps' warm or neutral bounce W
   stays the direct-only one, so night images do not change (§5.5).
5. **MT10's text asks for glowing shades and a halo**, which §2 item 5 and D2 rule out. **Claude's call:** amend MT10 to
   match them before the verdict round (§7), so the rule judges what was chosen.

## 12. Changes after approval (Suhayb, 24 Nov 2026, during Plan 4)

Taken on the evidence of Task 1's glow spikes (runs `plan4-glow-20261124-122837` and `plan4-glow2-20261124-160734`) and
the high-resolution page `plan4-glow-hires-20261124-133209`. Where they differ, these replace §5.2 and §5.3. Item 1 was first "keep-glow" and became "keep-archglow" after Task 7.

1. **Glowing glass is for the camera only ("keep-archglow").** The source's invisible sphere light stays, at its full
   watts, so the room's light, shadows and reflections are exactly today's. The cover's glass is drawn as today (clear)
   and the glass the light leaves through also glows, for the camera only: its emission is hidden from every bounced
   ray, so it lights nothing and mirrors show the lamp as today. Its brightness and colour per glass primitive are the
   light that leaves through that primitive today (the source's `color` times that glass's transmission), shared by
   where the rays leave, not by area. The lamp's inside (bulb, fitting) shows through the glowing glass: it is not
   frosted. Why: every way of making the glass carry the light left the uplight's room 16–19 % darker and up to 4.6 ×
   grainier; and LuxCore 2.10.1 has no surface the camera sees that bounced rays pass through, so a frosted camera-only
   shell ("keep-glow", picked first) blocked bounced light (a glass-plus-shade test lamp lost 12 % under it) and showed
   black in mirrors (Task 7). A frosted look would need the glow composited from a separate camera pass (a later plan).
2. **Bulbs are for the camera only too.** Where the light is seen directly, a small bulb glows for the camera (the §5.3
   sphere, or the mesh the source sits on), and today's sphere light keeps lighting the room. Shadows do not sharpen
   (LT1 as today). Reason: the night firefly clamp (`render.radianceClampNight`) cuts a tiny bright bulb's light, leaving
   the room around it at 0.35–0.67 of today with many speckles (0.92–0.96 with the clamp off).
3. **The sky's bounce moves W at most Δuv 0.010** (`tone.skyBounceMoveMax`, Task 4): a blue room's bounce looks like sky
   light. Example7's walls keep [TH-51] (wall box b* −4.7 day, −2.6 low sun, −6.5 dusk); a blue room by day may still
   lose a little blue (0.010, over [TH-49]'s 0.005). Suhayb kept the cap.
