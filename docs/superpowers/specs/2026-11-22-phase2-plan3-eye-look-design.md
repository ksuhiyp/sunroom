# Phase 2 Plan 3: the eye as the look reference — design

Status: **approved by Suhayb on 22 Nov 2026** (builder check done, §11; independent design review
`2026-11-22-phase2-plan3-eye-look-design-review.md` folded in, §12). Replaces the look half of “Plan 3”
as the look-fixes backlog framed it (`docs/superpowers/plans/2026-11-20-phase2-look-fixes-backlog.md`, “For Plan 3”).
Lenses and the Phase 2 gate, the other half of the old Plan 3, move to a later plan (§4). Binding where this document is
silent: the Phase 2 design (`docs/superpowers/specs/2026-11-18-phase2-visual-quality-design.md`), the look-fixes design
(`docs/superpowers/specs/2026-11-20-phase2-look-fixes-design.md`), `docs/scene-contract.md`, `CLAUDE.md`.

Evidence read for this design (keep them; the plan cites them):
- `docs/audit/2026-11-22-industry-look-rules.md` — 46 industry rules for judging a render by eye, with sources, an
  AgX recipe, a PBR Neutral formula and a tone mapper comparison (web research, 22 Nov). Seed of the rulebook (§5.1).
- `docs/audit/2026-11-22-tone-current-state.md` — survey of today's tone, exposure, light groups, comparison tooling
  and YafaRay with `path:line` citations (main @ `01d21b9`).
- `docs/audit/2026-11-21-look-diagnosis.md` — causes of the colour cast, pale bricks, brownish greys, shine.
- The A/B pages `%LOCALAPPDATA%\Sunroom\compare\plan3-ab-20261121-215941\` (not in git; its scripts `b_pages.py`,
  `b_tone.py`, `run_ab.py` are the nearest page builder that exists).

## 1. Intent

On 22 Nov, judging the Plan 3 A/B pages, Suhayb said: *“I don't think we are implementing this the right way if we keep
sunflow as a reference.”* Then: *“the reference is human eye. sunflow and yafaray for comparison. use state of the art
rendering judgment rules in the industry and educate me on it to judge. i.e you should see x, you should not see y. the
color of x object must look x. the brightness of x should affect color etc.”*

The project decided on 5 Nov for a physically based look and rejected “matching SunFlow's look”
(`docs/decisions.md:62`; `CLAUDE.md:18`). In practice every gate since was a side-by-side with SunFlow, verdicts were
worded against it (“dimmer than SunFlow”, “SunFlow's shine”), and the tone values were fitted to SunFlow's displayed
brightness (contract §13 rule (a)). SunFlow became the target by default, which is why the look went from Plan 2 to the
look fixes to a diagnosis to an A/B without converging.

This plan changes **what the look is judged against** and **the tone stage that most decides it**:

1. **A rulebook** (`docs/look-rules.md`) of industry rules for judging renders by eye, each written as *you should
   see / you should not see / why*, with numbers where they exist. It teaches Suhayb to judge and becomes the standing
   reference for every later look gate. SunFlow and YafaRay appear on every comparison page as **comparison only**: a
   difference from them is never a fault by itself.
2. **A new tone stage** shaped like a good photograph: white balance taken from the light in the scene, exposure by a
   photographic mid-grey rule, and the AgX curve in place of today's per-channel filmic curve.
3. **Rule-based comparison pages and checks**: pages grouped by rule (GPU new | GPU today | SunFlow | YafaRay), automatic
   checks for every rule a script can measure, and Suhayb's verdicts asked per rule (pass / fail), not “which is closer
   to SunFlow”.

**Success:** every rule the tone stage owns passes on the eleven comparison cases (the nine of today plus two added in §5.6) (automatic checks plus Suhayb's eye),
and every other rule has been judged once and recorded with a crop as input to the next plan. §8 has the exact
done condition.

## 2. Decided with Suhayb (22 Nov 2026)

| # | Question | His answer |
|---|----------|-----------|
| D1 | What is the look reference? | The human eye, judged by industry rules he is taught; SunFlow and YafaRay for comparison only |
| D2 | Eye-like (local adaptation, HDR look) or like a good photograph (one global exposure and curve)? | **A, like a good photograph** |
| D3 | Plan 3's reach: tone stage and rulebook only, or also the SunFlow-shaped material and lamp translation? | **1, tone stage and rulebook only**; the translation is judged by the rules here and fixed in the next plan |
| D4 | Where white balance takes its white point from | **1, from the scene's own lights** (not by time of day, not camera-style auto from surfaces), adapting only part way as the eye does |
| D5 | Daytime window views: near-white like a pure photograph (rule EX2), or visible? (builder check) | **Keep the view visible**: the sky/garden picture at its own colours, as today (AC-12-3, his 20 Nov choice); EX2 is rewritten to architectural practice; no sky work in this plan |
| D6 | Auto exposure: average how bright the surfaces look (today), or measure the light falling in the room? (design review item 5) | **Measure the light** (an incident meter, like a hand-held meter or a grey card): white walls read white, dark wood reads dark; the same principle as D4 |

His Plan 3 A/B picks of 22 Nov (pages 1–5, all made against SunFlow), and what this design does with them:

| Item | His pick | Here |
|------|----------|------|
| Colours (page 1, and the conflict with page 5) | Linear; asked again after page 5 chose a raw-colour column: **“Linear (page 1 wins)”** | Kept. `CLAUDE.md` hard rule 5 and the 16 Nov decision stand; also right physically (raw colours make mid-grey paint reflect ~50 % instead of ~22 %) |
| Sun colour (page 2) | Half-neutral | Superseded: no hand-tuned sun tint (option 2A dropped). White balance from the scene's light (D4) replaces it |
| Tone curve (page 3) | Hue-keeping, luminance form | Superseded by AgX, which has the same intent (bright colours fade toward white without changing hue) and is an industry standard |
| Shine (page 4) | No clear winner; follow-up “mixed by piece”, then the reference objection above | Today's shine stays (rule MT3: reflection rises at grazing angles is physical). Shine is a MATERIAL rule: judged here, changed in the next plan if it fails |
| Combined (page 5) | Neutral sun + luminance curve, raw colours | Overridden by his explicit colours answer above |

## 3. Goals, non-goals, anti-goals

**Goals**
- G1. `docs/look-rules.md`: the rulebook, plain language, every rule with owner and check (§5.1); and a teaching page
  of crops from the golden homes showing each EYE rule passing and failing.
- G2. White balance from the scene's light with partial adaptation (§5.2).
- G3. Exposure re-derived without SunFlow: an incident meter (D6), mid-grey key; night darker than day; windows not clipped flat (§5.3).
- G4. AgX replaces the filmic curve as the product curve; one encode to display; dithered 8-bit output (§5.4).
- G5. A YafaRay column next to SunFlow on the comparison pages (§5.5).
- G6. Rule-based pages, automatic checks with pass marks, and one verdict round asked per rule (§5.6, §5.7).
- G7. Docs say the new reference: `CLAUDE.md`, decisions, requirements review, phase 2 log (§7).

**Non-goals** (each is written down for a later plan, not done here)
- The material and lamp translation: lamp colour temperature (no Kelvin field exists; lamps export as white RGB),
  lamp power formula (SunFlow's), roughness formula (SunFlow's), shine shader (SunFlow's `uber`-like), metals (only
  mirrors), transparency classes (all thin clear glass), sky turbidity 6 (SunFlow's value), the exported but unread
  `sun.gain` / `sun.tint` / `sky.groundAlbedo`. Judged by the rules in this plan; fixed in the **next plan**.
- Lenses (fisheye, panorama, depth of field) and the Phase 2 gate: a later plan. Order of that plan and the
  translation plan is decided after this one.
- Local tone mapping / HDR look (D2). A user white-balance control in GPU Photo. Any UI change in the dialog.
- Sampling and noise work (IQ rules other than banding): judged and recorded only.

**Anti-goals** (failure even if it technically works)
- Any value tuned so the GPU image looks more like SunFlow or YafaRay. The old band (a) dies with this plan.
- A white balance that reads surface colours (a red sofa or green walls must not tint the image).
- A curve that shifts hues (bricks going yellow, blue going purple) or tints greys.
- An open-ended look loop: one verdict round, at most one fix round (§8).

## 4. Constraints

- Renderer contract: the package schema stays as it is (`imagePipeline.tonemap` enum `auto|linear|filmic`, plugin
  writes `auto`), so **no plugin change** for the tone work. `auto` now means white balance + auto exposure + AgX.
  `filmic` and `linear` stay for tools and tests (the “GPU today” column re-tones with `filmic`).
- Every `config/tunables.json` leaf must be a number (`plugin/build.gradle.kts:70-79`, `ExportConfigTest`).
- Re-tone stays within TH-35 (2 s; measured 0.15–0.19 s) and keeps working on older `final.npz` files.
- Preview cost bar: extra per-preview work within TH-04/4 (`test_engine.py:783`).
- Windows side: SH3D is single-instance; the comparison test runs SunFlow (and now YafaRay) inside the test JVM.
- Coordinator economy (Suhayb, 21 Nov): narrow subagent scopes, cheapest model that keeps accuracy, work handed over
  as files.

## 5. The design

### 5.1 The rulebook (`docs/look-rules.md`) and the teaching page

- Seed: the 46 rules of `docs/audit/2026-11-22-industry-look-rules.md`, grouped A Colour and white balance (CW1–CW8),
  B Tone mapping (TM1–TM7), C Exposure (EX1–EX5), D Materials (MT1–MT11), E Light (LT1–LT7), F Image quality
  (IQ1–IQ8). Keep the IDs.
- Each rule, in Suhayb's terms: **You should see**, **You should not see**, **Why** (one or two lines), **Numbers**
  where they exist (albedo, Kelvin, codes), **Owner** (TONE, MATERIAL, SAMPLING, SCENE), **Check** (AUTO with the
  check's name, or EYE), **Source**. Plain language first; numbers second. Rules the research marked “(unverified)”
  or “(suggested)” say so.
- Adapt the seed to this project where it does not fit (the builder's call, each change noted in the file). One is
  decided (D5): **EX2 is rewritten to architectural practice** — the view through a daytime window is a separately
  exposed backdrop, visible at its own colours, brighter than the room, with no glow or halo around the frames and no
  seam (AC-12-3); a pure photograph would blow it out to near-white, and the rule says so as background.
- A short opening section, “How to judge a render”, ordered as a photographer would look: overall exposure, white
  balance, colour of known objects, highlights and windows, shadows and contact, materials, noise. It starts with the
  **viewing conditions** every verdict needs: Windows Night light off, HDR off, the monitor in its sRGB mode, pages
  opened in a colour-managed browser (Edge or Chrome).
- **Teaching page** (`look-rules.html` in the run folder, built by the page tool): for each EYE rule, one or two crops
  from the golden homes showing a pass and, where one exists, a fail (e.g. TM4 fail: today's filmic turning
  Example7's bricks yellow; MT1 fail: SunFlow's pale mid-greys from raw colours). Crops are labelled with the rule ID.

### 5.2 White balance from the scene's light (D4)

Principle: the image is balanced to **the colour of the light the scene's sources send straight to the visible
surfaces** (sun, sky, sky picture light, lamps), weighted by how much of it reaches them, then adapted only part way.
Light that has bounced off other surfaces is left out, because each bounce adds that surface's colour (a green room's
bounced light is green; balancing to it would push the image magenta, the anti-goal of §3).

- Measure (Claude's call after the builder check, §11 Q1, corrected by the design review, §12 items 1 and 6), from
  LuxCore's `DIRECT_DIFFUSE` film output `S` and its `ALBEDO` output `A`:
  - **Per pixel**, `e = S / A` per channel: the colour of the direct light landing there (dividing by albedo removes the
    surface's colour; direct light has hit no other surface). Keep only pixels that are not sky-seen (coverage < 0.5),
    not unlit (< 0.5), not lamp faces (`EMISSION` > 0), and whose albedo's **lowest channel** is above a floor (a
    luminance floor would let a saturated red through, whose blue ratio is noise).
  - **Average chromaticities, not sums:** `c = Σ w · e/Y(e) / Σ w` over pixels with `Y(e)` above a small floor, with a
    weight that grows slower than the light, `w = Y(A) · √Y(e)` (the builder may pick another sub-linear weight and
    says why). A shaded pixel then contributes nothing rather than tinting the result (summing `S` and `A` separately
    puts its colour in the denominator only: a sunlit white floor beside a shaded green wall would push the image
    green), and a sunlit patch or garden counts more than a shaded wall but cannot decide the white point alone.
  - Optional: prefer near-neutral-albedo pixels (a built-in grey card) when there are enough, else all.
  - `W = c / Y(c)` (luminance 1, so white balance does not move exposure). The page tool reports `W`, its colour
    temperature, and how much `W` moves between the cases' framings (its sensitivity).
  - `ALBEDO` exists today only when denoising and `DIRECT_DIFFUSE` not at all: enable both always. **Known break
    point:** the film-output indices of the unlit and sky layers are computed from the denoise and unlit flags
    (`engine.py:420`); adding outputs shifts them.
  - Glass: `DIRECT_DIFFUSE` sees the sun through a window only for `archglass`; a pane exported with
    `KHR_materials_volume` becomes `glass` (`materials.py:82`) and its sunlight a caustic outside the measurement. The
    first task checks the golden homes' windows are `archglass` and states the assumption.
- Outdoor surfaces seen through windows count like any other (the eye adapts to what it sees, a bright window
  included); by day they are lit by the same sun and sky as the room, so they pull the white point toward daylight,
  not toward a surface colour. Claude's call; the per-case figures show it.
- **First task of the plan: verify** that `DIRECT_DIFFUSE` and `ALBEDO` are produced by the GPU engine (PATHOCL) in
  previews and the final, and cost little (TH-04/4 bar). Fallback if not: light groups (daylight 0, sky marker stays
  1, lamps 2), each group's share of the room's light from its `RADIANCE_GROUP` sum, times each group's source colour
  (lamps: the power-weighted mean of their package colours; daylight: LuxCore's sun and sky on a white patch, as the
  diagnosis measured it). D4 was explained to Suhayb in those terms; both measure the lights, never the surfaces.
- No light groups are added unless the fallback is needed.
- Adapt: von Kries in CAT16 cone space (matrix in the evidence file, CW2; the chain is Rec.709 → XYZ → CAT16 cone
  space → per-cone gains → back; `W` = D65 or D = 0 must leave pixels unchanged to float precision), degree of adaptation `D` from a tunable
  `tone.whiteBalanceDegree`, default **0.85** (the eye's figure for rooms, 0.75–0.9 per CAM16; CW2). D = 0 turns white
  balance off. Applied to linear radiance before exposure.
- Previews compute it from each preview's film; the final from the final film (the raw film outputs, never denoised, so
  previews and final agree). `final.npz` gains the **measured, unadapted** `W` and the tone parameters the job was
  toned with (curve, key, adaptation, L_ref, D, the metered L̄) as new optional entries, so a re-tone, the page tool
  and any later curve change can reproduce a job's look (today nothing records it). A re-tone uses the stored `W`
  with the installed `D`; an older npz without `W` is toned with D = 0.
- What it will and will not do: by day it neutralises most of LuxCore's warm sun at turbidity 6 (diagnosis: white
  plane r/g 1.335 at 42.9°) and keeps ~15 % of the warmth. At night with today's white lamps it changes nothing:
  **warm lamps need lamp colour temperature, a MATERIAL item for the next plan** (CW1, CW3, CW4 will be recorded as
  fails or pending for that reason).
- What is adapted: `radiance` **and** `sky_radiance` (and anything else subtracted from the radiance), so the sky
  take-out stays `M·(R − S)`; adapting only the radiance would bring back the window-frame halo of rulings R20/R21 as
  a coloured fringe. Not adapted: `sky_colour` (the sky picture drawn through windows) and `unlit_colour` (both are
  pictures put back in display space, as today). Test: a partly covered window-frame pixel under a non-neutral `W`
  tones like the D = 0 result apart from the adaptation of its background.
- Forward note for the next plan: once lamps are warm, one global `D` will not fit night scenes (CW4); CAM16 gives `D`
  from the adapting luminance (about 0.84 at 10 cd/m², 0.89 at 40 cd/m²), so a dim night would keep more warmth.

### 5.3 Exposure without SunFlow

Keep the formula `auto_ev = log2(key) − a·log2(L̄) − (1−a)·log2(L_ref)` (it already gives “night darker than day but
readable”, AC-31-1). Change what `L̄` measures (D6) and how the values are chosen:

- **Incident metering (D6):** `L̄` is the log-average of the **light falling on the surfaces**, `Y(radiance) / Y(albedo)`
  per pixel, over the white point's pixel mask (§5.2: not sky-seen, not unlit, not lamp faces, albedo above the
  floor), on the white-balanced radiance. Today's `L̄` averages what the surfaces reflect, so at `a` = 0.82 a white
  room and a dark wooden room came out almost equally bright, breaking MT1 and CW7 and blaming MATERIAL for a TONE
  fault. Now an 18 % card under the room's light reads mid-grey, white walls read white and dark wood reads dark.
  A case whose mask is empty falls back to today's reflected `L̄` and says so.
- `key` = **0.18**, the photographic middle grey; AgX is built around 0.18 (code 127).
- `L_ref` = median incident `L̄` of the four day homes (the method as today, on the new measure; a property of our
  renders, not of SunFlow).
- `adaptation` re-derived on the grid, as before, until the remaining bands hold:
  - (b) each night case's mean display luminance is 35–70 % of its day twin's (Suhayb, 19 Nov: “night still looks like
    night”) — kept;
  - (c) at most 1 % of pixels with any channel at 255 inside the window boxes — kept;
  - (a) GPU over SunFlow 0.9–1.1 — **removed**.
- New per-case figures, TONE-owned: EX1, the incident `L̄` after exposure against 0.18; and the display value of a
  neutral high-albedo wall where the case has one (white paint should read light grey-white, about 215–240, TM6). No
  bars until measured once; the builder proposes them.
- The bands move from docs into config as numbers (`checks.nightOverDayMin` 0.35, `checks.nightOverDayMax` 0.70,
  `checks.windowClipMax` 0.01) and `compare.py --summary` prints pass marks against them.
- If no `adaptation` satisfies (b) and (c) under AgX with key 0.18, the builder stops and reports with the figures;
  do not move `key` to rescue a band without Suhayb.

### 5.4 AgX, one encode, dither

- AgX as the product curve, implemented in numpy in `tone.py` from the original analytic recipe (inset matrix, log2
  over −12.47393…+4.026069, the 6th-order sigmoid fit, outset; evidence file “Tone mapper comparison”), clipped to
  [0, 1] after the outset (saturated inputs leave the range). Its output is already display-encoded, about γ 2.2
  rather than the piecewise sRGB curve: do not sRGB-encode it again (TM7; the TM7 test states the γ 2.2).
- **Claude's call:** the analytic AgX, not Blender 4.x's LUT-based AgX through PyOpenColorIO. Reason: no new
  dependency in the Windows bundle, and the target is the rules, not pixel parity with Blender. The builder checks the
  recipe against the evidence file's anchors (18 % grey → 127; the orange sweep of CW8) and records how far it is
  from Blender's curve if Blender is available, informationally.
- Khronos PBR Neutral implemented next to it as a tone function for the pages only (not in the schema). AgX mutes
  mid-tone colours slightly (CW7); PBR Neutral keeps base colours but blows bright windows within ~3 stops. The pages
  show both on the colour rules (CW7, CW8, TM3, EX2) and Suhayb picks once, **before** the rule verdicts (§5.7).
  AgX ships unless Neutral is picked. `key` stays 0.18 under either (the mid-grey rule is on scene-linear values);
  a switch to Neutral re-derives `adaptation` and changes the curve-anchor tests (TM5, TM7), and it is not the fix
  round of §8.
- Quantise once to 8 bits with a **deterministic** dither (triangular ±1 code, or a fixed blue-noise tile, seeded by
  pixel position) so smooth gradients do not band (IQ7) and outputs stay byte-reproducible for tests. The dither raises
  the noise floor of `paneNoise` (estimate: Example7 0.19 → 0.3–0.4, bar 1.0, TH-39), `grain` and `gridPeak`: measure
  them before and after the dither and re-baseline.
- `final.png` is written with an sRGB chunk (`_save_png`, `engine.py:692`, writes none today), so wide-gamut panels
  do not oversaturate it in viewers that do not manage colour.
- Order of `display()`: white balance → exposure scale → sky take-out and background un-weighting (as today) → AgX →
  sky and unlit put-back in display space (as today) → dither and quantise.

### 5.5 YafaRay as a comparison column

- Generalise `SunflowReference` to a reference renderer taking the engine (SunFlow `PhotoRenderer`, YafaRay
  `YafarayRenderer`, both bundled with SH3D 7.6.1); detect a silent fallback by class name as
  `bench/BenchRender.java:57-60` does.
- Cache under `<compare>\yafaray\` with the same naming as SunFlow's references, so today's SunFlow cache stays valid.
- `windows_test.sh`: add `lib\yafaray` to `java.library.path` and raise `-Xmx` enough for YafaRay (bench used 8 g;
  1.6 GB peak at 1024 px). Quality HIGH, the case's own image shape (not the bench's square).
- A case YafaRay cannot render (Alps Hotel's top camera and rent-A9 were never tried) shows “not available” on the
  pages with the reason; it never fails the run.
- YafaRay shares SunFlow's sun model (`homeLightColor × √sunColour`, turbidity 6) and renders direct light plus ambient
  occlusion without indirect light: when SunFlow and YafaRay agree on light colour, that is one data point, not two.
  The rulebook's “comparison only” text says so.

### 5.6 Pages and automatic checks

- Bring the page builder into the repo (`plugin/tools/look_pages.py`, starting from the A/B folder's `b_pages.py`):
  pages grouped by rule section, each EYE rule with its crops across the cases where it applies; columns **GPU new
  (AgX + white balance) | GPU today (filmic, re-toned from the same `final.npz`) | SunFlow | YafaRay**, plus a PBR
  Neutral column on the colour rules; the auto/fixed toggle, full-size click and Win+R paths as in the A/B pages;
  every page opens offline. Plus the teaching page (§5.1) and an index.
- Re-toned columns come from the same render (no re-render): one render per case, several tone functions.
- **“GPU today” needs a frozen copy of today's tone block** (key 0.1275, adaptation 0.82, L_ref 208.13, reflected
  `L̄`), kept in the page tool: the `filmic` tonemap applies no auto exposure (`tone.py:110-111`), so the tool
  computes today's auto EV on the unbalanced radiance and passes it in as `exposure_EV`; otherwise the column is a
  white frame (today's auto EV is about −10.7 for a day home), and after this plan those values are gone from
  `config/tunables.json`.
- Rules that white balance would hide are also shown at D = 0 with the measured `W` and its colour temperature: CW5
  (sun colour versus elevation) and LuxCore's warm turbidity-6 sun must be judged before they are neutralised.
- **Two new comparison cases**, built like the night and ceiling variants (clones of a golden home, `ComparisonCases`):
  a **low-sun day** at about 15° elevation (LuxCore's sun is r/g 1.86 there, look diagnosis) and **dusk with the lamps
  on**. They test white balance where it is riskiest: cancelling golden-hour warmth, and mixed light (the case D4 was
  chosen for). The builder picks the home (Example7 is the cheapest SunFlow reference) and the times. Eleven cases in
  all; the bands and medians keep their own case lists.
- Automatic checks, each named in the rulebook:
  - In `test_tone.py` (synthetic, unit tests): TM2 greys stay grey (≤ 2 codes); TM4/CW8 hue drift of R, G, B, C, M, Y
    and an orange over −3…+5 stops, hue measured in Oklab or CIELAB LCh (not HSV) and only while chroma is above a
    floor (the correct fade to white is not drift); measure the analytic AgX on pure R, G, B first, then fix the limit
    (expect more drift there than Blender's AgX, which adds primary rotation and hue restoration); TM6/TM5 curve
    anchors; TM7 single encode (18 % grey → 127, γ 2.2); IQ7 dither present and deterministic; CW7 a synthetic
    ColorChecker through `display()` (no home contains one; reported, no pass mark under AgX); CAT16 identity at D65
    or D = 0; white balance neutralises a known illuminant to within the expected `D` remainder and ignores coloured
    surfaces: a closed green room, a warm wood floor, **a sunlit white floor beside a shaded green wall**, and **a
    two-light scene in which swapping the wall colours leaves `W` unchanged**, all under white light, keep `W`
    neutral; the sky take-out test of §5.2.
  - In `compare.py --summary` (per case, with pass marks): EX1 incident `L̄` vs 0.18 and the white-wall value (§5.3),
    bands (b) and (c), TM5 first percentile in 2–25, TM6 flat-white fraction outside the lamp, sun-patch and window
    masks (lamp faces: `EMISSION` > 0; sun patches: `DIRECT_DIFFUSE` above a multiple of its median; windows: the sky
    mask), CW1 a neutral-albedo daylit region's chroma against a bar derived from (1 − D) × the source's chroma (at
    D = 0.85 a daylit neutral keeps 15 % of the light's tint by design), the white point, its colour temperature and
    its sensitivity. CW7's colour-chart check is reported
    without a pass mark under AgX (AgX desaturates by design; the eye verdict decides).
  - Thresholds marked “(suggested)” in the evidence file get proposed TH numbers (TH-40 onward) after a first
    measurement, as Plan 2 did.

### 5.7 The verdict round

- First, a short round of its own: **AgX or PBR Neutral** as the product curve, on the colour-rule pages. For this
  round only, Neutral is exposed so that scene mid-grey lands on the same 8-bit value as AgX (it maps 0.18 to about
  105 against AgX's 127, about 0.6 EV darker, and the brighter image tends to win an A/B), and the two are shown
  **unlabelled, in random order per crop**, named after the pick. `key` stays 0.18 afterwards. If Neutral,
  `adaptation` is re-derived and the pages rebuilt before the next step.
- Then one round on the shipped curve: for each EYE rule, a multiple-choice question (**Pass / Fail / Can't tell**,
  free text for notes), self-contained, with the page's full Win+R path, up to four per call
  (Suhayb's standing preference). A “Can't tell” gets a better crop and is asked once more in the same round; still
  “Can't tell” is recorded as such and does not block §8.
- MATERIAL, SAMPLING and SCENE rules are asked the same way; their fails are recorded with the crop and the rule ID
  in the backlog for the next plans, not fixed here.
- A free-text answer that asks a question or reports a new finding is answered, then the verdict is asked again; it is
  never recorded as an option not picked.

## 6. Approaches considered

- **Reference.** SunFlow as target (today, rejected by D1 and by the 5 Nov decision); a converged LuxCore render as
  the reference (only judges noise, not whether light and materials are right); **rules by eye with SunFlow and YafaRay
  as comparison (chosen, D1)**.
- **Tone target.** **Like a good photograph: one global exposure and curve, plus white balance (chosen, D2)**; like
  the eye with local adaptation (both window view and room readable; new work and easily looks fake).
- **Scope.** **Tone stage and rulebook only (chosen, D3)**: smallest, one change at a time keeps every bad result
  traceable, and materials cannot be judged fairly while the curve still shifts colours; tone plus physical
  translation (about twice the work, two changes at once, and SH3D has no lamp units or metal flag).
- **White point.** **From the scene's light, partial adaptation (chosen, D4)**; by time of day (simple, wrong in mixed
  light: lamps go orange on a dim afternoon); camera-style auto from the image (judges surfaces, so green walls push
  the image magenta — dropped).
- **Curve.** **AgX (chosen)**: longest highlight roll-off, no hue skews, path to white; PBR Neutral kept as a page
  column for the colour question; ACES 2.0 (not clearly better for a still, more desaturating); today's per-channel
  filmic (hue skews; kept as the “today” column only).
- **Exposure meter.** **Incident, the light falling on the surfaces (chosen, D6)**; reflected, what the surfaces send
  back (today's: every room lands at a similar brightness, so dark rooms are lifted toward grey and white rooms pulled
  down, against MT1 and CW7).

## 7. Documents and requirements to change

- `CLAUDE.md`: Decisions row “Look” adds “reference: the eye, judged by `docs/look-rules.md`; SunFlow and YafaRay for
  comparison only”; Acceptance line “reviewed side by side with SunFlow” becomes “judged against
  `docs/look-rules.md`, with SunFlow and YafaRay shown for comparison”; Commands rows for the comparison (YafaRay,
  rule pages) and the tone values.
- `docs/decisions.md`: 22 Nov rows for D1–D6, AgX, the white-point measurement call, the removal of band (a) (it
  supersedes `docs/decisions.md:14`'s “bands (a) and (b) still bind” for (a)), and Suhayb's A/B picks with what became
  of each (§2).
- `docs/requirements/review.md`: UC-31 / AC-31-1 updated (band (a) removed; bands in config; key 0.18); new **UC-41
  “Judge the look by rules”** (UC-40 is taken) with ACs for the rulebook, the rule pages with SunFlow and YafaRay columns, and the
  automatic checks; new ACs under UC-31 for white balance (AC-31-3) and the curve (AC-31-4); TH-40 onward for the new
  bars. The builder takes the next free IDs if these are taken by then.
- `docs/scene-contract.md` §13: the tone values' new derivation; the incident meter; the white point and tone parameters in `final.npz`; the new film outputs (`DIRECT_DIFFUSE`, `ALBEDO` always). `ComparisonCases`: the two new variants (§5.6).
- `docs/protocol-v1.md`: the re-tone note on older jobs (they are re-toned with AgX and, lacking a white point,
  D = 0); `done` gains the white point (additive).
- `docs/phase2-log.md`: the A/B verdicts of 22 Nov and the reference change.
- The look-fixes backlog's “For Plan 3”: each item marked decided here, moved to the translation plan, or dropped.
- Renderer version 0.4.0 (output changes); the plugin's `MIN_RENDERER` stays unless the builder finds a reason.

## 8. Done condition

Plan 3 is done when all of these hold:
1. Every TONE-owned AUTO check passes on all eleven comparison cases (or has a recorded, accepted reason).
2. Suhayb has given a verdict on every EYE rule in one round; every TONE-owned EYE rule passes, after at most **one**
   fix round. Anything still failing after that goes to the backlog with his OK, not into a second loop.
3. Every MATERIAL, SAMPLING and SCENE rule has a recorded verdict with its crop, as the input of the next plan.
4. The documents of §7 are updated, and the full test suite passes.

Rules with two owners (CW1, CW4, CW7, MT7): a fail is recorded with the part that fails. A fail caused by the other
owner's part (e.g. CW1/CW4 at night, because lamps export as white) goes to that owner's plan and does not block
1–2; a fail of the tone part is a TONE fail.

The one fix round may change: `tone.whiteBalanceDegree`, `adaptation`, the albedo floor and measurement details, the
curve's implementation, and add **one** bounded grade (a single saturation/contrast “look” tunable, as Blender's AgX
looks do) if CW7 fails for muted colours. Moving `key`, or anything outside the tone stage, needs Suhayb.

## 9. Risks

- Re-deriving `adaptation` may not satisfy bands (b) and (c) together under AgX (Plan 2's margins were a knife edge,
  0.1 point). §5.3 says what happens then. The incident meter changes `L̄` for every case, so the old margins say
  nothing about the new ones.
- The incident meter divides by albedo: dark or glossy surfaces near the floor, mirrors and glass make it noisy; it
  uses the white point's mask (§5.2), and a case with an empty mask falls back to the reflected `L̄` (§5.3).
- AgX's slight desaturation may read as “muted” (CW7); the PBR Neutral column answers it once.
- `DIRECT_DIFFUSE` may be missing or costly on the GPU engine; the first task checks it and §5.2 names the fallback.
- The albedo output can be unreliable on glass, mirrors and very dark surfaces; the albedo floor and the masks cover
  it; the white-balance unit tests pin the green-room and wood-floor cases.
- Test churn: `test_curves_at_known_points` (filmic anchors), `test_a_plan2_npz_still_retones` (pinned digests),
  `test_scene_loader.composite_expected` (filmic in the sky oracle), `test_final_png_is_the_toned_final_npz`. Each
  changes deliberately and says why; the “older files still re-tone” guarantee stays.
- YafaRay inside the test JVM is untried (memory, natives); §5.5 keeps it from failing a run.

## 10. Left to the builder

Task split and order; exact file names of new tools; the albedo floor; whether the per-preview white point is smoothed
between previews; the hue-drift number; the crop list per rule (start from the A/B pages' crops); the YafaRay `-Xmx`;
how the auto/fixed toggle labels the new columns; proposed TH values after the first measurement.

## 11. Builder check (22 Nov 2026)

A fresh reviewer read the draft as the engineer who would plan it and asked four questions.

1. **What light should the white point represent?** The draft divided all radiance by albedo, which keeps the colour of
   earlier bounces (a green room would push the image magenta). Answered by Claude (a measurement detail within D4):
   direct light only, `DIRECT_DIFFUSE ÷ ALBEDO`; outdoor surfaces through windows included; light groups as the
   fallback (§5.2). Closed-room unit tests added (§5.6).
2. **When is AgX or PBR Neutral chosen, and does a switch use up the fix round?** Claude's call: its own short round
   before the rule verdicts; `key` stays 0.18; a switch is not the fix round (§5.4, §5.7).
3. **If EX2 fails, can the sky drawing change in this plan?** Suhayb's question, answered 22 Nov: **keep the view
   visible** (D5); EX2 rewritten to architectural practice (§5.1); no sky work here.
4. **What may the fix round change; how do two-owner rules and “Can't tell” count?** Claude's call (§8, §5.7).

## 12. Independent design review (22 Nov 2026)

`docs/superpowers/specs/2026-11-22-phase2-plan3-eye-look-design-review.md` (a separate session, as a senior graphics
engineer) found the direction right and asked for four fixes, three reconsiderations and a tightening list.
How each was taken:

| Item | Finding | Taken |
|------|---------|-------|
| 1 | `ΣS/ΣA` lets shaded surfaces tint the white point (sunlit white floor + shaded green wall → image pushed green); the closed-room test cannot catch it | Fixed: per-pixel `e = S/A`, lowest-channel albedo floor, chromaticity average (§5.2); the review's two tests added (§5.6) |
| 2 | Sky take-out must subtract a white-balanced `sky_radiance` or the frame halo returns as a fringe | Fixed (§5.2), with its test |
| 3 | “GPU today” cannot come from `filmic` as is (no auto exposure; today's values leave the config); nothing records a job's tone | Fixed: frozen tone block in the page tool; `W` and tone parameters in `final.npz` (§5.2, §5.6) |
| 4 | AgX vs Neutral round not brightness-matched | Fixed: matched mid-grey, unlabelled, random order (§5.7) |
| 5 | Exposure is an averaging meter, not the mid-grey rule | **Asked Suhayb: “Measure the light”** (D6, §5.3) |
| 6 | Weighting by light amount lets a sun patch pick the white point | Claude's call: sub-linear weight on chromaticities, sensitivity reported (§5.2) |
| 7 | No case tests white balance's risky situations; white balance hides sun-colour faults | Claude's call: low-sun day and dusk-with-lamps cases; CW5 shown at D = 0 (§5.6) |
| 8 | Viewing conditions; untagged PNG | Taken: rulebook's viewing conditions (§5.1); sRGB chunk (§5.4) |
| Tightening | Hue in Oklab/LCh with a chroma floor; CAT16 chain and identity test; CW1 bar from (1 − D); triangular or blue-noise dither and re-baselined noise figures; AgX clip and γ 2.2; synthetic ColorChecker; TM6 masks; glass assumption; film-output indices; YafaRay as one data point with SunFlow; CAM16 `D` for the next plan | All taken (§5.2–§5.6) |
