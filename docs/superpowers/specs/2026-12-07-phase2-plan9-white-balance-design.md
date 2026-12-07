# Phase 2 Plan 9, white balance: a daylight setting, blended toward the lamps as daylight fades

Date: 7 Dec 2026. Status: **withdrawn the same day, never built** (Suhayb, 7 Dec 2026; see "Outcome" at the end). Kept
as the record of the choices made and why they were dropped. Plan: P2-9 Gate fixes (a roadmap plan), the white balance group
(BL-103, BL-104, BL-109's colour, BL-132; BL-140 moves out, §8). Follows P2-9 part 3, the settings review (renderer
0.9.0, merged `1cf99aa`).

## 1. Why

The gate's dry run, re-asked on the eye verdict page on 6 Dec (`compare\gate-dryrun-20261203-153937\fails.md`),
fails these white-balance questions:

- **CW1:** Example7 at a low sun, the white wall out of the sun reads "clearly warm or cream"; Example7's pendant by day,
  the white walls read "clearly warm or cream"; Tiny Flat by day has a greenish tint over the whole picture.
- **CW2:** Example7 at a low sun looks "cooler, bluer" than at midday; expected a little warmer.
- **MT3 (its colour, BL-109):** the sun's bright patch on rent-A9's marble reads pale orange; expected white or very
  faintly warm.
- **CW6 and LT3 (BL-140):** the floor in shade is the same colour as the sunlit floor, only darker; expected a little
  bluer.

The white point today (`render-core/sunroom_render/white_point.py`; D4 of 22 Nov, the sky-bounce rule of 24 Nov) is
measured from the room: W_d from the direct light over albedo, then by day moved toward the sky bounce's colour (cooler
only, on W_d's Duv, at most Δuv 0.010). That rule was added because on 23 Nov the walls lit by bounced skylight read
bluish; with it, the sun's patches read orange. One white balance per picture cannot make both the sun patches and the
skylit walls white while the two lights differ in colour, so a choice had to be made.

**Suhayb's choices (7 Dec 2026, this design's conversation):**

1. **By day the sun's light reads white** (option A): the photograph is balanced like a camera on its daylight setting.
   Sun patches read white or very faintly warm; walls lit only by bounced skylight read faintly cool; warm lamps stay
   warm by day; a low sun is warmer than midday.
2. **As daylight fades, the balance blends toward the lamps' light** (option B): by twilight a lamp-lit room is balanced
   much as at night. Rejected: keeping the daylight setting until the sun is off (blue-hour rooms, amber lamps; his 23 Nov
   verdict failed bluish walls at dusk).
3. **The blend follows the measured share of daylight in the room** (approach 1, §4).

Unchanged and not to be reopened here: D1 (the eye is the reference), D2 (one global exposure and curve), one white
balance per picture, `tone.whiteBalanceDegree` 0.85 (CW2), PBR Neutral, the incident meter, lamps keep their author's
colour (24 Nov), night as today (W = W_d).

## 2. Goals, non-goals, anti-goals

**Goals.**
- By day, W is a fixed daylight white `W_day`, the same for every home and every sun height (§5.1), so a midday sun
  patch reads white or very faintly warm and a low sun reads warmer than midday (CW1, CW2, CW5, MT3's colour).
- At any time W = blend(W_day, W_d) by the daylight share s of the light on the room's surfaces (§5.2, §5.3): s ≈ 1 at
  midday, s = 0 at night, in between at dusk and twilight, following the room's own lamps.
- Night images are unchanged, bit for bit in W (W = W_d exactly when the sun is off).
- Fewer fitted settings: the sky-bounce rule and its four settings leave the renderer and the ledger (§6).

**Non-goals.**
- CW6 and LT3 (shade not bluer than the sunlit floor). One global balance cannot change the colour of shade relative to
  the sun patch; that depends on the light itself. Example7's day light comes from its sky picture, not LuxCore's
  physical sky, so its fill is only as blue as the picture. BL-140 moves to P2-9's window view and painted sky group
  (§8).
- A green or other tinted bounce (BL-132, Tiny Flat). Option A does not balance a tinted bounce away. The 0.85 wall cap
  (renderer 0.9.0) already weakened Tiny Flat's green; the gate's re-ask judges what is left. Reopening it is Suhayb's
  call after that re-ask.
- A white-balance control in GPU Photo (BL-058), preview smoothing of W (BL-015), lamp colour temperature, the sun's
  own colour (turbidity 6, CW5, a MATERIAL item).

**Anti-goals (a failure even if it works).**
- A white point fitted to the pack's homes: `W_day` comes from LuxCore's own sun (§5.1), not from a verdict on a scene
  (the settings review's rule: no new tunable from one verdict on one scene).
- Any change to night renders.
- Lamps by day made neutral: a warm lamp must read warmer than the daylit walls at s ≈ 1.
- Dusk rooms with lamps turned blue-hour cool (option A of the second choice, rejected).

## 3. Approaches considered (the blend)

1. **The measured daylight share (chosen).** Put the sun and the sky in a light group of their own; the film's
   RADIANCE_GROUP outputs give, on the surfaces the meter reads, how much of the light is daylight. W blends by that share.
   One rule for every time of day; a lamp-heavy dusk room goes toward its lamps sooner, a room with no lamps stays on
   daylight. Costs one more film output (memory) and a small measurement.
2. **The sun's height.** Blend on the twilight curve the sky already fades by (`sky.twilightFactors`). Cheapest and
   deterministic, but blind to the room: a lamp-lit dusk room stays daylight-balanced (amber lamps, the rejected look), a
   room with no lamps is "balanced to lamps" it does not have.
3. **The direct-light layer split by colour.** No new outputs, but DIRECT_DIFFUSE does not say which source the light
   came from, so the split would be guessed from colour: a fitted rule of the kind the settings review removed.

Suhayb picked 1 (7 Dec).

## 4. How it works today (what changes)

- `scene_loader.py`: every room light (sun, sky texture `skytex`, physical sky, point and sphere lights, the ceiling
  spheres) is in light group 0; group 1 and 2 are the sky markers (camera-only, importance 0), group 3 the glows
  (`GLOW_GROUP`). `engine.py` reads RADIANCE_GROUP outputs for groups 1 to 3 (BL-001).
- `white_point.meter` returns W (W_d, moved by `sky_bounce_white` by day) and the incident reading; `engine.py:549`
  stores them on the image; `tone.display` adapts with `adaptation_matrix(W, D)` (CAT16); `tone_record` and
  `done.exposure.whitePoint` carry W; a re-tone reads the stored `white_point` of `final.npz`.

## 5. Design

### 5.1 The daylight white `W_day`

`W_day` is the chromaticity of LuxCore's own sun at the zenith (elevation 90°), at the turbidity the exporter always
writes (6, SunFlow's value), as light falling on a white diffuse plane: luminance 1, linear Rec. 709. It is a camera's
daylight setting: the noon sun's colour, fixed. It is measured once from LuxCore (a white plane under the sun alone, sky
off) by a script kept in the repo, and stored as the tunable `tone.daylightWhite` (three numbers) with that script and
its output as its source; group 2 in the ledger (photo stage), not group 4.

Why the zenith: a camera's daylight setting is the high sun's colour; any lower sun is then warmer than the setting,
which is CW2 and CW5's "a low sun is warmer". LuxCore's turbidity-6 sun is warm even when high (r/g 1.34 at 43°, about
4,500 K, CW5), so at Example7's 43° and rent-A9's 29° the sun patch keeps a faint warmth after the 85 % adaptation; that
is "white or very faintly warm". If the sun's colour is later made less warm (CW5, MATERIAL), `W_day` is measured again
from the same script.

**First task, a go/no-go (builder check, my call):** measure `W_day`, then re-tone the 0.9.0 base run's day cases
(`compare\20261207-155642-settings-base`, their `final.npz`) with W = `W_day` and read the sun patch's toned b* on
Example7 (43°) and rent-A9 (29°). If either is above +12 (the `sunPatch` bar, §7), stop and bring the figures to
Suhayb before building on: a different reference is his call, not the builder's.

If a package's `sun.turbidity` is not 6, the renderer uses the stored `W_day` and adds a note (`daylight white measured
at turbidity 6`); the exporter writes 6 today, so this is a guard.

### 5.2 The daylight share s

A new light group `DAYLIGHT_GROUP` (4) holds the sun, the sky texture light and the physical sky. Everything else that
lights the room stays in group 0. The film gains the RADIANCE_GROUP outputs for groups 0 and 4 (group 0's is new to the
job; read both the same way the BL-001 groups are read).

Over the pixels `light_mask` keeps (the meter's surfaces: not sky-seen, not unlit, not a lamp face, albedo above
`tone.albedoFloor`) and where both outputs are finite:

    s = Σ Y(R_4 / A) / Σ (Y(R_0 / A) + Y(R_4 / A))

with R_g the group's radiance and A the albedo: the light falling on the surfaces, the meter's own quantity, summed over
pixels so a bright sun patch counts by its light (that is the light the eye adapts to). Glints on glossy surfaces count
as they are: no clamp or percentile (my call; the sum is over many pixels, and a fitted clamp is what the settings review
removed). s is None when the sum is 0 or the mask is empty; then W = W_d.

The ceiling spheres (GPU Photo's "Ceiling lights", ticked by default in most homes) are lamps: group 0, counted in
s (my call). They light the room, so by option B the balance leans toward them as much as they light it; at midday the
sun's share keeps s near 1.

### 5.3 The white point

    if the package's sun is off (environment.sun.enabled false):  W = W_d        (night: exactly today's)
    else:  W = blend(W_day, W_d, s)

`blend` mixes linearly in CIE 1960 uv, s parts W_day and (1 − s) parts W_d, and returns the colour at that chromaticity
with luminance 1. W_d is estimate_white of DIRECT_DIFFUSE over `light_mask` as today. When W_d is None (nothing
measurable), W = W_day by day. The adaptation is unchanged: CAT16 toward W at D = 0.85. The meter reads with the final W
as today.

What this gives: at midday s is close to 1, so W ≈ W_day (lamps on by day keep their warmth, since they are not what W
follows); at night W = W_d; at dusk and twilight W slides toward W_d as the sky dims, faster in a room whose lamps give
much of its light. W_d at dusk holds some skylight as well as the lamps' light; that is the light in the room, and it is
weighted by (1 − s), which is small while the sky dominates.

### 5.4 What is removed

`sky_bounce_white`, `total_light_region`, `neutral_mask` and the W_t measurement; the tunables
`tone.skyBounceMoveMax`, `tone.skyBounceDuvMax`, `whitePoint.fade`, `tone.neutralAlbedoRatioMax` and their ledger
records; `measure.npz`'s `indirect` layer stays (tools use it), but no longer feeds W. Note for the record: the settings
review kept the sky-bounce family on 7 Dec by rule A (its marks flipped on two homes at its default). Those marks
(`cw1`, `wallB`) measured the rule this design replaces (§7), so their flips are not evidence against it.

### 5.5 Records and protocol

- `final.npz` gains `daylight_share` (0-d float, absent at night and when None); `tone_record` gains `daylightShare`
  and `whiteDaylight` (W_day as used). A re-tone keeps reading the stored `white_point`, so old jobs re-tone as they were
  made.
- `done.exposure` gains `daylightShare` (additive; `docs/protocol-v1.md`). No message changes, so the plugin stays 0.4.1
  and `MIN_RENDERER` stays "0.8.0".
- Renderer **0.10.0**: its images differ from 0.9.0's by day. The gate check needs 0.10.0 (preflight).
- Previews: s and W are measured on each preview, as W is today (no smoothing; BL-015 stays open).

## 6. Tunables and the ledger

Added: `tone.daylightWhite` (group 2, source: the measuring script and its output, LuxCore 2.10's sun, turbidity 6,
zenith), and `code:` records for `DAYLIGHT_GROUP` (group 5, an id). Removed: the four records of §5.4. `settings_ledger.py`
and `checkSettingsLedger` must pass; `render-core/tests/test_config.py` `MOVED_CONSTANTS` is edited if it lists a removed
key.

## 7. Checks (`compare.py --summary`)

The two white-balance marks measured the old rule's assumption and are redefined. The new bars are proposals for the
Thresholds sheet, written in `docs/requirements/review.md` (Suhayb edits the workbook); until he accepts them the marks
report figures against the proposed bars in `checks`.

- **`cw1` becomes `sunPatch`**, a mark only on day cases whose sun is at 25° or higher (today: example7, example7-dof,
  example7-lamps-day, example7-pendant-day, example7-panorama, rent-A9, tiny-flat, alps-hotel, modern-flat and the
  off-pack day homes, whichever qualify by their package's elevation); a figure only at a low sun, dusk and twilight,
  which CW2 wants warmer. On each such case, the near-neutral pixels (albedo highest over lowest channel at most
  1.1) where the sun group's direct light dominates. The summary measures it from `measure.npz`: add the daylight group's
  RADIANCE_GROUP to `measure.npz` if the builder needs it, or use DIRECT_DIFFUSE where Y(direct) is above half the 99th
  percentile, whichever is simpler and stated. Report their toned CIELAB a* and b*. Proposed pass: b* between 0 and +12,
  |a*| at most 5 (white or faintly warm, not orange). The near-neutral ratio 1.1 is `checks.sunPatchNeutralRatioMax`,
  not a code constant. A case with too few such pixels (under 0.1 % of the frame) reports `n/a` with a note, not a pass.
- **New mark `skyLit`** (the 23 Nov bluish-wall guard, generalised beyond Example7's sky picture to homes on LuxCore's
  physical sky): on every day case, the near-neutral pixels outside the sun patch (Y(direct) below a tenth of the 99th
  percentile), toned b* median at least −8 (`checks.skyLitBStarMin`, the same bar as `wallB`).
- **`wallB` keeps its box** (Example7's white wall, x 380–560, y 10–150, day, low sun, dusk; twilight reported) and its
  meaning changes to "faintly cool, not blue, not cream": proposed band −8 ≤ b* ≤ +6 (`checks.wallBoxBStarMax` new) by
  day and at a low sun; at dusk and twilight the blend applies and the band is the same. The builder reports the figures; if dusk misses, that goes to Suhayb, not
  into a new setting.
- **New figure, no mark:** `daylightShare` per case, so the blend can be read at a glance.

`checks.neutralChromaSlack` goes with the old `cw1` if nothing else reads it.

**Accepted marks (`config/gate-accepted.json`):** the `cw1:*` entries and the `cw1` tolerance kind are retired with
the mark (it no longer exists, so nothing is un-accepted); the two `wallB` entries stay until the comparison run (§9),
then Suhayb accepts or not at the new figures, as on 7 Dec. `gate_page.load` must still load the file.

**`tone.referenceLuminance`** is re-measured on 0.10.0 by its recorded method (the median incident reading of the golden
day homes, as on 7 Dec), because the meter reads radiance adapted to W, and W changes by day. The figure and the change
in day exposure are reported; the method is unchanged, so this is not a new fit.

## 8. Records outside the renderer

- `docs/look-rules.md`: CW1's "Why" and "Numbers" (daylight setting, the blend; the bounce rule and Δuv 0.010 removed;
  walls lit only by bounced skylight read faintly cool, which moves from "should not see" to "should see"; bluish walls
  remain a fail), CW2 (a low sun warmer than midday, by the fixed setting), LT5 (bleeding stays: no bounce is balanced),
  and a "Changes" line; dated 7 Dec 2026, Suhayb's choices.
- `docs/decisions.md`: one row for the three choices (§1) and one for `W_day`'s value and source.
- `docs/scene-contract.md`: the light groups list gains `DAYLIGHT_GROUP`.
- Backlog: BL-140 note "moved to the window view and painted sky group (this design §2)"; BL-132's note gets the
  outcome; BL-103, BL-104, BL-109 stay `in plan` until P2-9's checkpoint.

## 9. How it is proved

- **Unit tests** (`render-core/tests/test_white_point.py`, named with AC-31-5 or the BL ids): the night path returns W_d
  exactly; s = 1 gives W_day, s = 0 gives W_d, s = 0.5 lies halfway in uv; s None falls back as §5.3; the sun light,
  the sky texture and the physical sky land in group 4 and the point and ceiling lights in group 0
  (`test_scene_loader`); `W_day` loaded from tunables.
- **The measuring script** run once on the GPU and its output kept (§5.1).
- **A comparison run** of the pack (18 cases) and the off-pack review homes (`settings_review.py`'s packages: bedroom,
  factory-house, modern-office, day and night, two views), on renderer 0.10.0, `compare.py --summary` against 0.9.0's
  base run `20261207-155642-settings-base`: night cases' W identical; `sunPatch`, `wallB` and `daylightShare` reported.
- **Suhayb's eye, picture first** (the verdict page): the white-balance questions of the bank (CW1, CW2, MT3's colour,
  CW4 at night as a control) on the new run, before P2-9 goes back to the gate. The gate's own re-ask judges in the end.

## 10. Left to the builder

The measuring script's form; exactly how group 0's and group 4's outputs are read and summed (reuse the BL-001
reading); the `sunPatch` pixel selection, stated in the summary's docstring; test names; the order of tasks. Any choice
that would change what a picture looks like comes back to Suhayb.

## Outcome (7 Dec 2026): withdrawn after a re-ask on renderer 0.9.0

A council review (Feynman, Socrates, Meadows; quick mode) found the draft sound in shape but flawed in one place: the lamp
end of the blend was W_d, which by day holds the warm sun, so any lamp share would bring the orange back; it should be
the lamps' own light group (R_0 / A). It also asked that the `sunPatch` bar be tested on today's failing picture first.

That test changed the premise:

- **The orange sun patches do not show at 0.9.0.** The brightest sun-lit near-neutral pixels read b* about +2 on
  Example7 and −3 on rent-A9 (base run `compare\20261207-155642-settings-base`).
- **MT3's "pale orange" patch is not lit by the sun.** Its box (560–720, 500–640) has no direct light; it is the sunlit
  outdoors reflected in a cream marble (albedo 0.84, 0.78, 0.70), mid-bright pixels about b* +7.
- **Suhayb's 6 Dec verdicts were made on 0.8.x.** Re-asked on 0.9.0's images (seven questions, answers in
  `compare\20261207-155642-settings-base\look\answers-wb-reask-20261207.json`): the low-sun wall out of the sun now
  passes (W 6,757 K against 0.8.x's 7,454 K); the low sun still looks cooler than midday; the pendant walls by day still
  read cream; Tiny Flat still greenish; the shaded floor still the same colour as the sunlit one; the marble patch "not
  sure"; and the lamp-lit wall at night now reads white (it read creamy on 6 Dec) with its W unchanged (4,684 K against
  4,670 K).
- **This design would make the remaining fails worse.** A fixed daylight white warmer than the low-sun picture's 6,757 K
  turns that picture cooler (CW2's fail) and can turn the wall that just passed bluish; with no green correction Tiny
  Flat's green grows.

Decided (Suhayb, 7 Dec 2026): keep 0.9.0's white balance; drop this design. What still fails is handled as:

1. **The low sun cooler than midday and the shade not bluer (CW2, CW6, LT3)** are about the light, not the balance: the
   sky picture keeps its own colour whatever the sun's height (it dims, it never warms), so a low-sun room is lit mostly
   by a bluish picture. They join P2-9's window view and painted sky group (BL-104, BL-140).
2. **The pendant walls cream and Tiny Flat green (CW1, BL-103, BL-132):** both white points sit well off the Planckian
   locus (Duv +0.0099 and +0.0056). A diagnosis first (what light tints them: the sky picture's lower half seen through
   the door, a green bounce), and a design only if it finds a rule to change.
3. **The marble patch (MT3's colour, BL-109) and the night wall (BL-155)** go to the gate's re-ask.
