# Phase 2 Plan 6: lamps that read as lit — design

Status: **approved by Suhayb on 26 Nov 2026** (builder check done and folded in, §11; no independent review).
The plan after Plan 5 (`2026-11-25-phase2-plan5-sampling-noise-design.md`, merged 26 Nov, renderer 0.6.0). Suhayb chose it on
26 Nov over material translation, the lenses with the Phase 2 gate, and the small items. Binding where this document is silent:
the Phase 2 design (`2026-11-18-phase2-visual-quality-design.md`), the Plan 3 and Plan 4 designs, `docs/scene-contract.md`,
`docs/look-rules.md`, `CLAUDE.md`.

Evidence read or made for this design:
- The backlog item "A frosted glow, and a glow at full planned brightness" and its Plan 5 findings
  (`docs/superpowers/plans/2026-11-22-phase2-plan3-backlog.md`, "From Plan 4"); `docs/phase2-log.md`, "Plan 4" (the glow spikes,
  lines 2477-2543) and "Plan 5" (the verdicts, the two findings).
- `docs/audit/2026-11-26-luxcore-lamp-tools.md` (new): what LuxCore 2.10.1 offers for this, checked in the installed binary.
- `docs/audit/lamps-lit/stop-glass-report.md` (new): the glass spike (run `plan6-stopglass-20261126-173947`, not in git).
- `docs/audit/lamps-lit/dusk-groups-report.md` (new): the dusk wall's light by source (run `plan6-dusk-groups-20261126-173417`).
- `docs/audit/lamps-lit/sky-by-elevation/sky2_elev.py` (new): LuxCore's sky brightness against the sun's elevation.

## 1. Intent

Phase 2's aim is that Suhayb reaches for GPU Photo instead of SunFlow on his own homes. He has said twice that lamps do not
look on: in Plan 3 ("lamp is not lit in GPU renders") and in Plan 5's verdicts (26 Nov):

1. **MT10, Example7 by day:** "hanging light (inside glass) and ... right wall uplight (glass plus opaque) are not lit or too
   dim in today and before".
2. **EX5, Example7 at dusk:** "lamps are not lit in Example7 at dusk: the lamp-lit right wall and doorway" (crop
   `dk-lampwall`, `plugin/tools/look_crops.json`).

Measured on 26 Nov (§2), these are two different faults. The first is the glow: since Plan 4 each glow shows at about a
quarter of its planned brightness. The second is the sky: Example7 uses a sky picture, and the renderer keeps the picture at
the brightness of a 45° sun at every sun height down to TH-11, so at dusk the sky gives 94 % of the wall's light and the
lamps 6 %.

This plan makes every glow show at its planned brightness, and makes a sky picture (and LuxCore's physical sky below the
horizon) dim as the sun goes down, so that around sunset and after it the lamps take over as they do in a real room.

**Success:** Suhayb's eye verdicts pass MT10 on `example7-lamps-day` and `example7-lamps-night`, and EX5 (a lamp-lit dusk) on
the new `example7-twilight` (§6.8); on `example7-dusk`, where the sun is still 3.9° up, the lamps' pools show while the room
stays mostly daylit, as a real room does just before sunset (the proposal Suhayb accepted, §3 item 4); no rule he passed
before fails; the automatic checks of §8 pass. If he still finds `example7-dusk` "not lit", that is recorded as a new backlog
item naming approach B (§9.3); the plan does not loop back to the sky design (builder check Q4).

## 2. What was measured (26 Nov 2026)

**2.1 Why a quarter.** The lamp's glass is `archglass`, a pass-through material: per ray LuxCore picks transmit or reflect with
`threshold = clamp(trans / (refl + trans), 0.25, 0.75)`, and a ray that passes through never hits the glass, so the camera-only
emission is added on about 25 % of samples. Measured: 0.22-0.25 of plan, flickering per sample (the raw glow's pixel spread,
CV, 0.08-0.45), and at night the variance clamp drags those on/off pixels down: bulbs show at 7-9 % of plan.

**2.2 The glass spike ("stop-glass", `stop-glass-report.md`).** Glowing glass drawn as LuxCore `glass` with interior and
exterior IOR 1 and `kr` 0, so it bends nothing and reflects nothing but stops every camera ray (a real, specular hit), plus
`transparency.shadow` so shadow rays to the lamp's sphere light pass as they pass archglass today, plus today's camera-only
emission unchanged. Results on Example7 by day and at night, Plan 4's two close-ups (the hanging light, the uplight) and the
four lamp calibration homes, on the Windows GPU, Standard, 1024 × 768:
- every glow at **0.993-1.005 of plan** with or without the clamp (today 0.22-0.25): 3.9-4.0 × today on single glass, 11-13 ×
  on bulbs; the raw glow's CV 0.00-0.05;
- the room's light within **±0.8 %** of glow-off (a second seed's noise ±0.6 %); every [TH-50] patch within ±5 %
  (`calib-lamp-bare`'s ceiling patch 1.051 over 5 seeds, today 1.067); render time unchanged;
- **a glow behind another glowing glass is hidden** (the camera ray has bounced once and the glow is hidden from bounced
  rays): Example7's hanging light has a glass bulb inside its glowing shade, which then shows as a dark spot. Letting the
  inner glows only be seen after a specular bounce (`visibility.indirect.specular.enable` true on them, "V2i") brings it back
  at +0.3-1.4 % room light; on every glow ("V2b") +1.0-4 %;
- glowing glass loses its reflections (no Fresnel term at IOR 1): by day the uplight reads as evenly lit milky glass, not
  glassy; it glows on both sides;
- the hanging shade stays faint by day even at full plan: its glass passes little and its share is spread over 0.165 m²
  (planned luminance 45.8 against the uplight's 539).

**2.3 The dusk wall by source (`dusk-groups-report.md`).** `example7-dusk` (sun 3.87° above the horizon, ceiling lights on)
rendered with each light family in its own light group (the groups sum to the film's RGB to 1.7e-7). On the plain right wall
the sky picture gives 94.4 %, the ceiling lights 4.4 %, the point lamps 1.2 %, the sun 0.004 %: the lamps sit 4.1 EV below the
sky and lift the wall by 4 display codes. The sky picture is byte-identical to the day's, at the same gain 24281. The incident
meter reads 276.7 by day, 85.2 at dusk and 0.188 at night.

**2.4 The sky by elevation (`sky2_elev.py`).** A white plane under `sky2` alone (turbidity 6), luminance relative to 45°: 30°
0.860, 15° 0.605, 5° 0.318, 3.87° 0.271, 2° 0.179, 0.5° 0.103, 0° 0.0835, and below the horizon flat: −2° 0.0831, −6° 0.0824.
The sky picture's gain was calibrated against `sky2` at 45° (contract §6, `sky.textureGain`) and is applied unchanged at every
elevation while `sun.enabled` (sin e > TH-11, e above about −4.3°), then times `sky.textureNightFactor` (1e-4). So a picture
home has a day-bright sky until 4.3° below the horizon and then a cliff; a physical-sky home follows `sky2` above the
horizon, then stays at its sunset level down to the same cliff.

## 3. Decided with Suhayb (26 Nov 2026)

1. **This plan is "lamps that read as lit"**, from the backlog item, judged on `example7-lamps-day` and `example7-dusk`.
2. **Scope "B"**: the glow, plus a measurement of the dusk wall's light by source, then the dusk fix chosen with the numbers
   (§2.3).
3. **The new glass reads as lit; no second render pass.** Shown the spike's crops (glow off, today, stop-glass, V2b, V2i), he
   answered "ok" to "does the new glass read as lit to you, or do you still want a true frosted look (the inside hidden), which
   needs the second render pass?". So the glow is stop-glass with the inner glows let through (V2i); the true frosted
   composite is not built.
4. **The sky dims with the sun (the dusk proposal, no correction):** the sky picture follows the physical sky's brightness as
   the sun gets lower; below the horizon both fade on a twilight curve to the night level at TH-11 instead of the cliff; an
   Example7 case about 2° below the horizon is added to judge a lamp-lit dusk.
5. **How the sky dims: "A"**, follow LuxCore's own physical sky (a table measured by a tool script), so picture homes and
   physical-sky homes dim the same way; renderer-only. The alternative, a published daylight formula, was not chosen.

## 4. Goals, non-goals, anti-goals

**Goals**

1. **Every glow at its planned brightness** ([AC-11-4] amended, §7): every glowing glass primitive and every bulb the camera
   sees shows its planned radiance on every sample: the mean over its pixels within [TH-54] (proposed 0.95-1.05) of plan on the
   lamp cases and the lamp calibration homes, with the clamp on (today 0.22-0.25; spike 0.993-1.005).
2. **The room is lit as before:** glow on against glow off within [TH-50] (±5 % per calibration patch;
   `checks.lampLightChangeFixtureMax` 0.08 on the WSL fixtures), as Plan 4 measures it. A patch outside the bar on one render
   is measured again as the mean of 5 seeds, glow on and glow off; it passes when that mean is within the bar, or when it is
   no further from 1 than renderer 0.6.0's own 5-seed mean (a miss that predates this plan, recorded). `calib-lamp-bare`'s
   ceiling patch is such a case: single renders 1.000-1.138 today, 5-seed means 1.067 today and 1.051 with stop-glass
   (Claude's call, builder check Q3).
3. **A glow behind another glowing glass shows** (the hanging light's bulb glass through its shade), within goal 2's bar.
4. **A sky picture's light follows the physical sky by sun elevation** ([AC-12-3] amended): its gain is `sky.textureGain` ×
   k(e), k(e) = Y_sky2(e) / Y_sky2(45°), from a table in config (§6.5). Continuous over every elevation above TH-11.
5. **Twilight:** below the horizon the sky picture's light and LuxCore's physical sky both fade by t(e), a published twilight
   illuminance curve taken relative to its 0° value, down to TH-11, where the night rules take over as today. The picture
   painted in the windows below the horizon fades by the same t(e) (§6.6).
6. **Dusk reads lamp-lit where the lamps are the main light:** on `example7-twilight` the lamps give most of the light on the
   `dk-lampwall` crop's plain wall (expected above half; measured with light groups and reported, §8). On `example7-dusk` the
   lamps' share rises from 6 % to about 18 % (expected; reported, not a bar).
7. **Judgeable:** the twilight case, its crops, and a verdict round on the rules this plan moves (§6.9).

**Non-goals** (each stays in the backlog or is dropped as noted)

- A true frosted glow (the inside hidden), a second camera-only pass (§3 item 3); bloom, glare or a halo (Plan 3's D2).
- A brighter plan for glass that passes little light (the hanging teal shade by day, §2.2): it is shown as its physics gives
  it; if Suhayb still finds it dim, a new backlog item.
- The lamp power formula, warm defaults for grey lamps (Plan 4 §2 item 4), any lamp-brightness control; light groups as a
  product feature.
- The sky picture's colour at twilight (it keeps the picture's colours, only dimmed); moving TH-11 (a requirement change);
  the sun light itself (LuxCore's sun below the horizon already gives nothing).
- The other backlog items: lamp coverage (Alps Hotel's hidden bulbs, `modern-flat-lamps-night`), `cw1`'s redefinition, the
  night-leather speckle, the looser night clamp trial (its bulb part is overtaken by goal 1; its room-light part stays),
  `firefly.sigma`, `compare.py` recording the renderer version, TH-53.
- Any exporter, plugin or dialog change (§5).

**Anti-goals** (failure even if it works)

- A lamp that is off, or on a hidden level, glowing; an off lamp's glass drawn differently from today.
- The room brighter or darker because the glow changed (beyond goal 2's bar); lamps made brighter to make dusk read lit;
  lamp power fitted to SunFlow.
- More fireflies than Plan 5's run (`20261126-005636`): no case's speckles or grain above it by more than
  `checks.noiseIncreaseMax` plus the allowances ([TH-52]'s rule), the twilight case judged against its own day clamp or night
  clamp choice (§6.7).
- A step in the sky's light as the sun moves above TH-11; a day image at a high sun changing visibly (Example7 by day: k 0.987).
- Previews slower than TH-04; threshold values typed into code; Suhayb's home or its renders in git.

## 5. Constraints

- **Renderer only:** every input is already in exporter 0.3.0's packages (`lights.point[]`, the glTF materials,
  `environment.sun.elevation_deg`, `enabled`, `turbidity`, `environment.sky`). The plugin stays 0.3.0 and `MIN_RENDERER`
  "0.3.0"; the renderer becomes **0.7.0**; protocol v1 unchanged (additive notes at most). Packages on disk benefit.
  `ComparisonCases` (Windows test code) gains one case; that is test code, not a plugin release.
- LuxCore 2.10.1 (`pyluxcore`), Python 3.13; no new dependency.
- Re-tone: a 0.6.0 job re-tones as it was toned (its `final.npz`); a 0.7.0 job records what it needs the same way (the
  twilight factor of §6.6 if the painted sky depends on it).
- Values in `config/tunables.json`; bars in `checks` until the workbook carries [TH-54]; proposals in
  `docs/requirements/review.md`, a new §10 for Plan 6.
- Windows renderer install as today; the comparison, `compare.py` and the look pages as Plans 3-5 built them.

## 6. The design

### 6.1 Glowing glass: stop-glass

Every primitive `_add_lamps` makes glow (`lamps.plan_glows`, today `material_props` + `camera_glow_props`) is drawn as:
`type` `glass`; `kt` the colour archglass uses today (the glass's base colour); `kr` black; `interiorior` 1 and `exteriorior`
1; `transparency.shadow` = kt × f; plus `camera_glow_props` unchanged (emission, the white both-sides map at `GLOW_MAP_GAIN`,
hidden from bounced rays and direct-light sampling). f is what archglass passes on a shadow ray from the room toward the
source, as a share of kt (`ArchGlassMaterial_EvalSpecularTransmission`: 1 for a ray arriving on the shading normal's side;
(1 − (1 + (1 − c_e)²) c_e) from the other, c_e the exiting Fresnel term, 0.911 at normal incidence for IOR 1.55), weighted by
the solid angle each glow triangle subtends at its source. In the spike f was 1.000 on every glow but three (0.9865, 0.9948),
because lamp glass mostly faces away from its light; the builder computes it in planning or shows that a constant meets goal
2's bar. Glass drawn as `glass` today (with `KHR_materials_volume`) that glows gets the same treatment; its
`transparency.shadow` is what it passes on a shadow ray today (nothing: `glass` is not pass-through), so its room light is
unchanged; the count of such covers in the golden and calibration homes is reported (the backlog's "four times brighter" item
is settled: every glow now shows at plan). Lamps that are off and glass that does not glow are unchanged.

### 6.2 Bulbs

A **sphere bulb** (Plan 4's §5.3 sphere, `bulb_props` today) is `glass` with `kt` 1, `kr` black, both IORs 1,
`transparency.shadow` (1, 1, 1), plus `camera_glow_props`, in place of archglass at `BULB_IOR`. The sphere light keeps lighting
the room.

A **bulb mesh** (the bulb-sized mesh a source sits on, `Glow.bulb`) is drawn today with its own material plus the glow, so an
opaque one (Alps Hotel's 17, Tiny Flat's 3; none in the calibration homes) already stops every camera ray and blocks its own
sphere light with the glow on or off. **It keeps what it lets through today (Claude's call, builder check Q1):** an opaque mesh
still blocks bounced and shadow rays, a glass one passes what it passes today. The builder chooses how it is drawn by goals 1
and 2 on Plan 4's sits-on fixture and on Tiny Flat: its own material plus the glow as today, or stop-glass with `kt` and
`transparency.shadow` set to what it passes today (black for an opaque mesh: a black emitter, with no lit surface of its own
for the night clamp to cut). Plan 4 measured an opaque bulb mesh at 3,734 of its 15,987 under the night clamp; goal 1's
[TH-54] applies to bulb meshes too.

### 6.3 Inner glows

A glow is **inner** when the camera would see it only through another glowing glass of the same lamp: the spike's rule was
"the smaller glass of a source that has two", the builder may use the planning rays instead (a ray from the source that
leaves through glow A and then crosses glow B makes A inner). Inner glows get `visibility.indirect.specular.enable` true, so
a camera ray that has passed the outer glass sees them; the rest stay hidden from every bounced ray. Cost measured +0.3-1.4 %
room light (goal 2's bar); a mirror then shows a lamp's inner glows but not its outer ones (accepted, noted in the contract).

### 6.4 What changes in the image

Glowing glass shows its plan on every sample, so it is about 4 × brighter than in 0.6.0, steadier before the denoiser, and no
longer dragged by the night clamp; by day it reads as evenly lit, milky glass without reflections; bulbs 11-13 × brighter.
Cores clip to white through PBR Neutral, edges keep the lamp's colour (TM3, MT10). The meter and the white point leave
emitting pixels out as today (`white_point.light_mask`), so the glow moves neither.

### 6.5 The sky by elevation

- **k(e), above TH-11:** a table of Y_sky2(e) / Y_sky2(45°) in `config/tunables.json` (`sky.elevationFactors`, e in degrees,
  from −90 to 90 or the useful part, fine enough that linear interpolation is within 1 % of a direct measurement), made by a
  tool script (`render-core/tools/sky_by_elevation.py`, from `sky2_elev.py`) with `sky2` at the turbidity the exporter writes
  (6.0 in every package seen; if it varies, a table per turbidity or a note). Above the horizon k is LuxCore's own curve,
  including k > 1 above 45°.
- **t(e), the twilight factor, 0 down to TH-11:** the ratio of a published sky (or global) illuminance at solar elevation e to
  its value at 0°, for example the U.S. Naval Observatory's (Janiczek and DeYoung, 1987, *Computer programs for sun and moon
  illuminance*, USNO Circular 171) or another measured, cited curve; stored as a table (`sky.twilightFactors`), interpolated
  log-linearly. t(0) = 1, so the fade starts where the sky stands at sunset.
- **The sky picture** (`_add_sky_texture`, by day): gain = the package's `sky.texture.gain` × k(max(e, 0)) × (t(e) when e < 0).
  At night (sun disabled) as today, gain × `sky.textureNightFactor`.
- **The physical sky** (`sky2`, by day): unchanged above the horizon (it is the model); below it, its `gain` (the builder
  checks the property name in the binary) × t(e).
- **At TH-11** the night rules take over as today. The step that remains there is measured **on the image (Claude's call,
  builder check Q2)**: `example7-twilight`'s home rendered just above and just below TH-11 (for example −4.2° and −4.4°),
  each toned as shipped (its own automatic exposure), comparing the room's mean display luminance and the windows'. On the
  sky's light alone the step is certain to stay large (a physical-sky home has no sky at night; a picture home falls from
  k(0)·t(−4.3°), a few times 1e-3, to 1e-4), but by then the lamps carry the room and the meter absorbs most of it. If the
  room or the windows change by more than one stop (2 ×), Suhayb decides (moving TH-11, or another night level, is a
  requirement change); otherwise the figures are recorded.
- The `sky` marker (`SKY_MARKER_LIGHT`) is unchanged: it measures coverage, not brightness.

### 6.6 The sky seen in the windows

By day the tone step paints the sky picture where the camera sees it, at the picture's own brightness whatever the exposure
(AC-12-3, ruling R20, `tone.py`, `sky_colour.py`). Above the horizon this stays as it is (the picture as the author picked
it). **Below the horizon (Claude's call):** the painted picture is dimmed by t(e) in linear light, so the windows darken
through twilight toward how they look at night; the job records t(e) (or the painted factor) in `final.npz`'s tone record so
a re-tone reproduces it.

### 6.7 Clamp and samples in twilight

The job picks the day clamp (`render.radianceClamp`) and day samples while `sun.enabled`, the night ones otherwise
(`engine.radiance_clamp`, `night_halts`). In twilight the lamps become the main light under the day clamp. The builder
measures speckles and grain on `example7-twilight` (and `example7-dusk`) with the day clamp; if they break the anti-goal's
bar, the job takes the night clamp and samples when k·t falls below a tunable (`render.nightBelowSkyFactor`), chosen and
shown in the run. Either outcome is recorded in `docs/decisions.md`.

### 6.8 The twilight comparison case

`ComparisonCases` gains `example7-twilight`: Example7's comparison camera on its own date when the sun first drops to −2°
(after sunset, `TWILIGHT_ELEVATION_DEG`), the ceiling light on as for `example7-dusk`, SunFlow and YafaRay references as for
every case; `ComparisonCasesWinTest` and `compare.py`'s lists name it after `example7-dusk`. `look_crops.json` gains its crops:
the same `dk-lampwall` box and a whole frame (verdict pages need whole frames: crops alone get "can't tell" on white-balance
rules). If 2° below the horizon does not put the lamps above half of that wall's light (goal 6), the builder reports it and
Suhayb picks the elevation.

### 6.9 The verdict round

A comparison run on every case against Plan 5's run (`--previous 20261126-005636`), look pages with whole frames beside the
crops, and Suhayb's verdicts on: MT10 and TM3 (lamp cases, the hanging light and the uplight by day and at night), EX5
(`example7-dusk`, `example7-twilight`, the night cases), LT6, CW1 and CW4 on the low-sun, dusk and twilight cases (the sky's
share changes), the exposure rules on `example7-low-sun` (its sky light falls to 0.605), IQ1 and IQ2 (noise). The builder
lists the exact rules from `look_crops.json` and any case whose sky changes.

## 7. Documents and requirements to change

- `docs/scene-contract.md`: §8 renderer notes (stop-glass, inner glows, the mirror note), §6 the sky picture's gain by
  elevation and twilight, the painted sky below the horizon.
- `docs/requirements/review.md` §10: [AC-11-4] amended ("shows its light at its planned brightness", [TH-54]); [AC-12-3]
  amended ("lights the scene as the physical sky at the sun's elevation would; fades through twilight to TH-11"); [TH-54]
  proposed; the step at TH-11 if Suhayb is asked.
- `docs/look-rules.md`: MT10 and EX5 wording only if the verdict round needs it (a twilight interior under EX5).
- `CLAUDE.md` (renderer 0.7.0 rows: GPU Photo's glow sentence, the compare case list), `docs/decisions.md`,
  `docs/phase2-log.md` "Plan 6", the backlog (the glow item done, "four times brighter" done, the night clamp trial's bulb part
  overtaken).

## 8. Done condition

- WSL tests (named with their IDs): stop-glass and bulb properties; f; the inner-glow rule on the Plan 4 fixtures (a bulb inside
  a shade); goal 2 on the fixtures at `checks.lampLightChangeFixtureMax`; k(e) and t(e) read from config, continuous above
  TH-11, t(0) = 1, log-linear between rows; the sky picture's and `sky2`'s gain at a few elevations; the painted sky factor below
  0°; a 0.6.0 `final.npz` re-tones as before.
- GPU: [TH-54] on the lamp cases and calibration homes; [TH-50] on the calibration homes (`compare.py --calibration`); the
  anti-goal's noise bar against Plan 5's run; each case's mean light against Plan 5's, reported with the sky factor k·t of its
  elevation (only cases with a sky picture at low sun, or below the horizon, should move); the twilight and dusk lamp shares by
  light group (the audit worker `docs/audit/lamps-lit/dusk-groups/dusk_groups_worker.py` reused, a one-off, no new tool); the
  step at TH-11; preview time (TH-04).
- Suhayb's verdicts (§6.9) pass, or he accepts what fails.
- Documents (§7) updated; renderer 0.7.0 installed on Windows.

## 9. Approaches considered

### 9.1 How the glow reaches full brightness (one sensible way: stop-glass)

| | Approach | Trade-off |
| --- | --- | --- |
| **1** | **Stop-glass** (glass at IOR 1 + `transparency.shadow`), inner glows let through | Plan on every sample, no flicker, no clamp drag, room light within ±0.8 %, one pass; glowing glass loses its reflections, inner glows leak +0.3-1.4 % |
| 2 | Today's archglass glow × 4 | Keeps the flicker and the night clamp's drag; archglass stops 25-75 % by glass, so some glass would be up to 3 × too bright |
| 3 | A second, camera-only render composited (the true frosted look) | Exact room light and frosted look; a second render per job, compositing, re-tone storage, previews; not needed once 1 reads as lit (§3 item 3) |
| 4 | A physically frosted shell (translucent glass carrying the light), light tracing for the noise | Plan 4 measured translucent shells at 0.55-1.75 × the room's light and up to 4.6 × the grain |

### 9.2 Inner glows (Claude's call: V2i)

Inner glows only (+0.3-1.4 %), every glow after a specular bounce (+1-4 %, grows with the glow's brightness, and every mirror
and glass would carry glow light), or none (the hanging light's bulb shows dark by day).

### 9.3 How the sky dims (Suhayb's pick: A)

| | Approach | Trade-off |
| --- | --- | --- |
| **A** | **Follow LuxCore's `sky2` by elevation; a published twilight curve below the horizon for both sky kinds** | Picture and physical-sky homes dim alike, consistent with the picture's 45° calibration; LuxCore's curve may dim less than real skies at a very low sun (not checked) |
| B | A published daylight formula for the picture | May follow real skies more closely; picture and physical-sky homes would dim differently |
| — | Leave the sky; brighten lamps or expose dusk lower | Exposure scales sky and lamps alike, so the wall's balance would not move; brighter lamps is faking (anti-goal) |

### 9.4 Where (Claude's call: the renderer)

As Plan 4 §6.2: the renderer has every input, packages on disk benefit, no plugin release.

## 10. Left to the builder

f (computed or a constant, by goal 2's bar); the inner-glow rule; the k(e) table's rows and tool; the twilight source and its
table; the property for `sky2`'s gain; whether the painted sky's factor is recorded as t(e) or as a factor; the clamp choice
in twilight (§6.7); the twilight case's elevation if −2° misses goal 6 (with Suhayb); crops; test fixtures; note, log and
contract wording.

## 11. Builder check (26 Nov 2026)

A fresh reader, as the builder, asked four questions. How each was taken:

1. **Opaque bulb meshes under §6.2?** As first written, §6.2 made every bulb mesh pass every ray, which would stop Alps
   Hotel's and Tiny Flat's opaque bulb meshes blocking their own light and change those rooms (no calibration home would catch
   it). **Claude's call:** a bulb mesh keeps what it lets through today; the builder picks its drawing by goals 1 and 2 (§6.2).
2. **What is the step at TH-11 measured on?** On the sky's light alone it is sure to exceed 10 ×. **Claude's call:** on the
   image, as shipped, room and windows, with one stop as the point where Suhayb decides (§6.5).
3. **How is [TH-50] judged on `calib-lamp-bare`'s noisy ceiling patch?** **Claude's call:** 5-seed means for any patch a
   single render puts outside the bar, passing when within it or no worse than 0.6.0's own (goal 2).
4. **What if EX5 still fails on `example7-dusk`?** **Answered by the conversation:** the proposal Suhayb accepted said the
   room at a 3.9° sun stays mostly daylit and the twilight case carries the lamp-lit dusk; success and the fail path are
   stated in §1.

## 12. Risks

- **Glass that loses its reflections** may read wrong on a lamp whose glass is meant to sparkle (cut glass, a chandelier);
  the lamp cases show only Example7's, Alps Hotel's and the calibration lamps.
- **Faint glass stays faint by day** (the hanging shade, §2.2): the verdict may still say "too dim"; that is a plan or tone
  question for the backlog, not this plan's.
- **The twilight curve** is outside LuxCore's model; its source and its join at 0° decide how fast dusk falls. The step at
  TH-11 may stay large (§6.5).
- **Every sky-picture home at a low sun changes** (Example7's low sun: its sky light × 0.605), so its CW and exposure rules are
  judged again.
- **Twilight under the day clamp** may add fireflies (§6.7).
- **The inner-glow leak** grows with the glow's brightness; goal 2's bar holds it.
