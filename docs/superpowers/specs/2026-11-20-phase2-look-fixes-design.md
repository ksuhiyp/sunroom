# Phase 2 look fixes: design

Status: **approved by Suhayb on 20 Nov 2026** (builder check done, its questions answered in §9). Comes after Phase 2 Plan 2 (look) and before Plan 3 (camera and gate). It
builds on the Phase 2 design (`docs/superpowers/specs/2026-11-18-phase2-visual-quality-design.md`, binding where this
document is silent), Plan 2 as built (`docs/phase2-log.md`, “Plan 2: look”), Suhayb's Plan 2 checklist results (same
file, “Suhayb's checklist (Plan 2): results”) and the Plan 2 backlog (`docs/superpowers/plans/2026-11-19-phase2-plan2-backlog.md`,
“Next: look fixes before Plan 3”).

## 1. Intent

Suhayb judged Plan 2 side by side with SunFlow on 20 Nov and gave it a go, but named five things that still stop him
reaching for GPU Photo instead of SunFlow. This work fixes those five, and only those, before Plan 3:

1. **Night grain.** Night renders show a fine grain of white dots on walls and ceilings (`modern-flat-night` was his
   no-go; Claude also sees it on `example7-night`'s walls, which he passed). Plan 2's speckle count said 0 because it
   only counts isolated pixels more than 96 levels above all neighbours; the grain is fainter.
2. **The day clamp darkens daylight.** Re-rendered on today's packages, the configured day firefly clamp (24158.1)
   removes 13.7 % of Example7's light (floor −19 %, wall −27 %). The clamp was chosen in Task 5, before the sky texture
   (gain 24281) lit rooms; the sky's light now reaches it.
3. **The sky through windows has the wrong colour.** Seen directly, the sky is 2.9–3.5 × as bright as SunFlow's and
   blows out to white and yellow (Tiny Flat), where SunFlow shows the sky picture's blue and green. Its light in the
   room stays physical (Plan 2 ruling R29); only how it looks where the camera sees it changes.
4. **No shadows from the ceiling light.** Plan 2's ceiling light covers each room's whole ceiling, fills shadows in,
   and the on/off pair looks the same on screen. He chose a smaller source per room, like SunFlow's.
5. **Glossy furniture looks matte.** Sofas and a mattress SunFlow shows shiny render matte.

**Success:** a new side-by-side run on the same eight cases (and the calibration ceiling rows) in which Suhayb judges
the five items fixed, plus the automated bars of §8. He reviews by eye; Claude prepares pages with crops.

## 2. Decided with Suhayb (20 Nov 2026)

- The five items above, and this order of business: fix them before Plan 3.
- **Night clamp stays 1600** (`render.radianceClampNight`); the grain is fixed another way.
- **Night renders may take longer:** if the free fixes do not clear the grain, up to **twice** the render time at
  Standard when the sun is off is acceptable.
- **Sky:** draw the sky seen directly at the sky picture's own colour, as unlit materials are drawn; its light in the
  room stays physical.
- **Ceiling light:** a smaller source per room, so shadows come back, recalibrated against SunFlow.
- **Shininess:** recalibrate so shiny furniture looks shiny, against SunFlow.
- **The day clamp:** choose it again on today's packages.
- Accepted as they are (not in this work): the dusk jump, `rent-A9`'s 15 s first load, lamps hardly showing by day
  (design §2 item 5), SunFlow's harder night shadows from rendering nights without bounced light (the physically
  based look stays, `CLAUDE.md` Decisions).
- Approaches (§5) approved in the chat.

## 3. Goals, non-goals, anti-goals

**Goals**

1. A grain measure that counts what the eye sees in flat areas, and night renders whose grain on that measure is down
   to the level of day renders of the same homes (bar in §8).
2. A day clamp that removes at most about 2 % of a day image's light while still removing fireflies.
3. The sky seen directly, by day, at the sky picture's own colour; the room's light unchanged.
4. A ceiling light per room that casts shadows, at SunFlow's place and size, its strength recalibrated (contract §8).
5. Shiny materials with a sharp, SunFlow-like reflection over their colour.
6. One side-by-side run at the end and a short click-by-click checklist for Suhayb.

**Non-goals**

- Plan 3's lenses and gate; glass tint and volume; the large-image Stop (5.4 s at 4096 × 3072, Plan 2 backlog); the
  night preview's exposure drift (backlog); faster first load; lamps by day; the dusk jump.
- Copying SunFlow's lack of bounced light at night.
- Drawing the sky at its own colour **at night**: night keeps Plan 2's dim sky (design §2 item 6, “night still looks
  like night”); SunFlow shows its night sky bright, which is not copied (Claude's call, open to Suhayb's review).

**Anti-goals** (failure even if it works)

- Scaling any light to match SunFlow's brightness (design §2 item 5, R29): the sky's and the sun's light stay physical;
  the ceiling light's strength is calibrated on SunFlow's *ratios* (contract §8), as before.
- A night render that looks like day.
- Breaking TH-04 (preview gaps ≤ 1 s at 1024 × 768 Standard), TH-05 (Stop ≤ 2 s at normal sizes), AC-07-1 (VRAM back
  after every job) or the re-tone bar (2 s).
- Changing the open home; renders, homes or Suhayb's home in git; numbers typed into code instead of config.

## 4. Constraints

- As Plan 2: pyluxcore 2.10.1 exactly; no new runtime dependency; plugin bytecode Java 8 (`--release 8`); `j3d` only in
  `exporter`; protocol v1, additive only; bars from `config/thresholds.json` or, for proposed ones, the `checks` block of
  `config/tunables.json` (numbers only); comparison output under `%LOCALAPPDATA%\Sunroom\compare\`.
- The scene contract (`docs/scene-contract.md`) and its glTF extension list are a recorded decision (`CLAUDE.md`
  Decisions): a change to what the exporter writes is a contract change, recorded in the contract and `docs/decisions.md`.
- If the plugin and the renderer must change together, both versions go up (0.3.0) and GPU Photo refuses an older
  renderer with “update the renderer”, as Plan 2 did for 0.2.0.
- Facts from SH3D 7.6.1's SunFlow renderer (`vendor/.../j3d/PhotoRenderer.java`):
  - Ceiling light (PR:313–356): per room with a visible ceiling on a visible level, a sphere light of **radius 20 cm**,
    centred at the room's `getXCenter()`, `getYCenter()` and **25 cm below** the ceiling height computed there, with
    radiance `√area / 3` times the ceiling colour over 0xD0 and the home light colour. One per room, whatever the
    room's outline.
  - Shiny materials (PR:1316–1336, 1369–1387): for a material with shininess s > 1, SunFlow uses its **`uber`** shader
    whenever the camera is the observer and the quality is best (`silk`, PR:676–684: `!useSunskyLight && quality ==
    HIGH`, `useSunskyLight` = not an observer camera, PR:218). That is how every SunFlow reference is made
    (`SunflowReference`, `Quality.HIGH`) and how SH3D's own best photos of observer views come out: the diffuse colour
    (or texture) plus a glossy specular layer whose colour is **√(material specular colour) / 2** per channel and whose
    glossiness is **10^(−ln s / ln 5)**. Only the top camera or lower qualities use `shiny_diffuse` (a mirror reflection
    of strength s / 512). The material's specular colour (Java 3D `Material`, from the model's MTL `Ks` or SH3D's
    defaults) is not in the package today: the exporter writes only a roughness from s.
- Plan 2's numbers to keep: night clamp 1600; tone key 0.105, adaptation 0.85, reference luminance 191.402; sky texture
  gain 24281, night factor 0.0001; (a) day median 0.916, (b) night 41.2 % / 49.6 % of day.

## 5. Approaches (approved in the chat, 20 Nov)

| Item | Picked | Dropped, and why |
| --- | --- | --- |
| Night grain | A grain measure first; then LuxCore's direct-light sampling cache (no extra render time, helps scenes with many lamps: Example7 has 26); only if grain remains, extra samples when the sun is off, up to 2 × the time | A lower night clamp (dims `rent-A9`'s highlights further, already −52 %); another denoiser (none besides OIDN in LuxCore 2.10.1) |
| Day clamp | Chosen again on today's day packages, with a new limit: at most about 2 % of the light removed | No day clamp (fireflies return) |
| Sky colour | The renderer marks the pixels where the camera sees the sky (open or through glass) and they take the sky picture's own colour, blended by coverage, as unlit materials are; **fallback** if LuxCore cannot give that mark: a tone curve that keeps hue in highlights. A short experiment decides | Dimming the sky's light (cuts daylight 27 ×, tried in Plan 2); leaving it |
| Ceiling light | SunFlow's rule exactly (20 cm sphere, 25 cm under the ceiling, room centre), strength recalibrated | A small downward disc (lights the ceiling differently from SunFlow, harder to compare); a shrunk area light |
| Shininess | A glossy specular layer over the base colour, as SunFlow's `uber` shader for observer views at best quality: its colour from the material's specular colour (√Ks / 2), its glossiness from shininess (10^(−ln s / ln 5)); checked on Example7's sofas and Tiny Flat's mattress. (Approved in the chat as “a clear reflective coat … shininess / 512”; corrected after the builder check found SunFlow uses `uber`, not `shiny_diffuse`, for these views) | Only lowering roughness (no specular colour, still matte) |

## 6. Design

### 6.1 Night grain

- **Measure first.** A grain measure for flat areas (walls, ceilings) that counts what the eye sees: Plan 2's speckle
  metric (isolated pixels > 96 levels above their brightest neighbour) stays for fireflies; the new one measures fine
  noise, for example the high-frequency energy of luma in flat regions relative to their mean, or a low-threshold
  speckle count. It must rank `modern-flat-night` and `example7-night` as grainy today and the day cases as clean,
  matching Suhayb's verdicts. Java and NumPy share one definition, as `ImageMetrics` and `clean_check.py` do.
- **Free fix:** set LuxCore's light strategy to its direct-light sampling cache (`lightstrategy.type` `DLS_CACHE`, or
  whatever LuxCore 2.10.1 offers for many lights) and measure grain and time, day and night.
- **Paid fix, only if needed:** when the sun is off, more samples, at most 2 × the preset's time. The halts live in the
  preset table of `config/tunables.json`.
- **If the bar is still not met** after both: stop and report the numbers to Suhayb (Claude's call). No despeckle pass
  on the image: it removes real glints (Plan 2's final review).
- **The measure serves his eye:** it must call `modern-flat-night` grainy (his no-go) and the day cases clean. Where it
  disagrees with his verdict (for example `rent-A9`, which he passed and which has no day version), his eye wins and
  the disagreement is recorded (Claude's call).
- TH-04 and TH-05 keep holding; previews still appear within 1 s.

### 6.2 Day clamp

- Chosen again with `clean_check.py` on today's day packages (the final run's `example7`, `modern-flat`,
  `modern-flat-ceiling-off`, `tiny-flat-35m2`, `alps-hotel`; after §6.3–6.5 land, so the packages are the final ones):
  the clamp that removes fireflies (Plan 2's speckle metric and the new grain measure) while the mean linear light of
  every day case drops by at most **2 %** against an unclamped render (proposed bar, `checks` in `tunables.json`). The
  mean leaves out the pixels where the camera sees the sky directly (the sky mask of §6.3, or, with the fallback, the
  window boxes of `compare.py`'s `LOOK_BOXES`): those pixels show the sky picture's colour, not the clamped light
  (Claude's call).
- If no value meets both, the light limit wins: clean images must not cost daylight.

### 6.3 Sky at its own colour

- **Experiment first** (one task, results recorded): can LuxCore 2.10.1 give a per-pixel coverage of camera paths that
  reach the environment light directly, also through architectural glass (and through clear glass, whose path
  refracts)? Candidates: the `ALPHA` output, a light group for the sky (`RADIANCE_GROUP`), an object id for glass.
- **Main way, if it can:** like the unlit composite (Task 9): the film writes that coverage and the sky's own colour
  (the sky picture's sRGB value along each pixel's direction, sampled from the equirectangular map the exporter already
  embeds); after toning, sky pixels are replaced by that colour, blended by coverage over the un-weighted background.
  Through glass, the glass's transmission tint applies. Automatic exposure leaves sky pixels out, as it does unlit ones.
  The linear image (`final.npz`) carries the two layers so re-tones composite the same way.
- **Fallback, if it cannot:** a tone curve that compresses highlights by luminance and keeps the hue (instead of the
  per-channel ACES fit that washes them to white and yellow), the day images' (a)/(b)/(c) values kept within Plan 2's
  bands.
- **By day only** (non-goals): at night the sky keeps Plan 2's dim look.
- **Only homes with a sky picture** (sky mode `texture`). Homes with the physical sky (no sky texture, or the top
  camera: Modern Flat, Alps Hotel) keep their physical sky as it is; if the fallback tone curve is chosen, it applies to
  every image and (a)/(b)/(c) are checked again (Claude's call).
- **What counts as sky:** camera paths that reach the environment directly or through glass; not the sky seen in
  mirrors, and not the sun (Claude's call).
- **Tone values:** sky pixels leave the automatic exposure, so the day L̄ and the reference luminance move. The tone
  values (`tone.key`, `tone.adaptation`, `tone.referenceLuminance`) are derived again by Plan 2's procedure
  (`compare.py --summary`), and Plan 2's bands still bind: (a) day median 0.9–1.1, (b) night 35–70 % of day
  (Claude's call).

### 6.4 Ceiling light as SunFlow's sphere

- The exporter writes one ceiling light per room with a visible ceiling on a visible level, as SunFlow's rule (§4):
  a sphere of radius 0.20 m at the room centre, 0.25 m below the ceiling height computed as PR:313–345 (Plan 2 already
  copies that height code into `CeilingLights`), colour as today, power `K_CEILING · √area` with the area of the room as
  Plan 2 computes it (one light per room, whatever its outline).
- It casts shadows, lights the ceiling above it as SunFlow's does, and is seen by the camera only if SunFlow's is (it is
  not: SunFlow's sphere has no representation; keep it invisible to the camera).
- How it goes into the package (point light with a radius, or a changed `lights.area` entry) is the builder's; the
  contract and schema are updated, additively where possible.
- `kCeilingFactor` is recalibrated on the calibration ceiling cases (Plan 2 Task 11's scenes) against SunFlow's
  ceiling-vs-point ratios, floor and wall within 10 % (the floor/wall split that made R30 a compromise should go away
  with the same light shape). GPU Photo's Ceiling lights box and its rule (never changes the home) stay.
- **Where it is judged:** by day the physical sun and sky outweigh a ceiling light of about 20 W, and the automatic
  exposure evens the rest out, so the day pair may still look alike; that is the physical look and stays. The on/off
  difference and the shadows are judged at **night**: a new comparison case `modern-flat-night-ceiling-off` (one new
  SunFlow reference, about an hour on his PC) beside `modern-flat-night`, and `rent-A9` (night, ceiling on). Item 4
  passes on the night pair and the shadows (Claude's call; the case list grows from eight to nine).

### 6.5 Shininess as SunFlow's `uber` layer

- For a lit material with SH3D shininess s > 1: the base colour (or texture) as today, plus a glossy specular layer as
  SunFlow's `uber` for observer views at best quality (§4): colour √(specular colour) / 2 per channel, glossiness
  10^(−ln s / ln 5), mapped to a LuxCore material (for example `glossy2` or `glossycoating` with that specular colour
  and a roughness matching the glossiness).
- **One mapping for every camera** (Claude's call): GPU Photo has no quality switch, and the top camera's
  `shiny_diffuse` in SunFlow is a speed shortcut (“too much white spots with the sun sky”, PR:678).
- **The material's specular colour must reach the renderer**: how is the question for Suhayb (§9).
- Checked side by side with SunFlow on Example7's sofas and Tiny Flat's mattress (crops), plus a unit render: a shiny
  panel's highlight takes the specular colour and narrows as s grows, as the formula says.

## 7. Order of work

1. Grain measure; light-sampling cache; extra night samples only if needed.
2. Sky experiment; then the sky composite (or the fallback).
3. Ceiling sphere (exporter, renderer, calibration).
4. Shininess coat (contract as decided, exporter and/or renderer, calibration on crops).
5. Day clamp chosen again on the final packages.
6. Final side-by-side run of the eight cases plus the calibration ceiling rows; pages with crops for each item; the
   checklist; `m3_check` (TH-04, AC-07-1); the log, decisions and contract.

## 8. Bars and tests

| What | How shown |
| --- | --- |
| Night grain | The new measure on `example7-night`, `modern-flat-night`, `rent-A9`: at most the largest value of the five day cases (proposed bar in `checks`), and Suhayb's eye |
| Day clamp | Mean linear light of each day case within 2 % of unclamped; fireflies (Plan 2 metric) 0; grain measure not worse than today |
| Sky colour | A unit render: an equirect with known colours seen through an open window and through glass shows those colours (± 2 levels) after toning at −1, 0, +1 EV; the room's floor lit as before (± 1 %); Tiny Flat's window no longer white/yellow (Suhayb) |
| Ceiling light | Exporter tests (one sphere per qualifying room, place, radius, power from config, never in the home); calibration ceiling-vs-point within 10 % floor and wall; a shadow test (an object under the sphere casts a shadow on the floor); Suhayb's on/off pair |
| Shininess | A unit render (the highlight takes the specular colour, narrows as s grows); crops vs SunFlow (Suhayb) |
| Speed and safety | TH-04, TH-05 at 1024 × 768, AC-07-1, re-tone ≤ 2 s, all as Plan 2; night renders at most 2 × Plan 2's time |

## 9. Decided after the builder check

- **The material's specular colour travels as `KHR_materials_specular`** (its `specularColorFactor`), added to the
  contract's glTF extension list (Suhayb, 20 Nov 2026). This changes a recorded decision: `CLAUDE.md`'s Decisions table
  (“Scene contract”), contract §2 and `docs/decisions.md` get the change. Rejected: carrying it in our own
  `SH3D_render` JSON (only our renderer would understand it).
- **Calls Claude made** (Suhayb checks them while reading): the shininess target is SunFlow's `uber`, one mapping for
  every camera (§6.5); if the grain bar is not met after the cache and 2 × samples, stop and report, no despeckle; his
  eye wins over the grain measure (§6.1); the day clamp's 2 % leaves sky pixels out (§6.2); the sky composite only for
  homes with a sky picture, by day, direct or through glass, not mirrors or the sun; tone values derived again with
  Plan 2's bands binding (§6.3); the ceiling light judged on a new night pair, `modern-flat-night-ceiling-off`, one new
  SunFlow reference of about an hour (§6.4); the night sky not drawn at its own colour (§3).

## 10. Left to the builder

The grain measure's exact definition; LuxCore's light-strategy settings; the extra-sample rule at night (within 2 ×);
the sky experiment and the composite's details; how the sphere goes into the package; the coat's exact LuxCore
material and Fresnel; the crops and pages for Suhayb; test fixtures; version numbers if the contract changes.
