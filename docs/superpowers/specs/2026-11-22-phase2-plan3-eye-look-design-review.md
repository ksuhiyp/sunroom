# Review: Phase 2 Plan 3, the eye as the look reference

Reviewed: `docs/superpowers/specs/2026-11-22-phase2-plan3-eye-look-design.md` (draft of 22 Nov 2026), read against
`render-core/sunroom_render/tone.py`, `engine.py`, `sky_layers.py`, `materials.py` and the evidence files
`docs/audit/2026-11-22-industry-look-rules.md` and `docs/audit/2026-11-22-tone-current-state.md`.
Review date: 22 Nov 2026. Role: senior graphics and rendering engineer.

## Verdict

The direction is right; the spec is not ready to approve as written. These parts are sound:

- making the eye the reference;
- measuring the lights rather than the surfaces;
- keeping the white point in `final.npz`, so re-tones cost nothing;
- dropping band (a), which leaves `adaptation` as the only free value.

But the white-point formula produces the colour shift the anti-goals of §3 forbid, and its planned test cannot catch it
(item 1). Three smaller gaps would make the comparison pages misleading (items 2–4).

## Must fix before approval

### 1. Surface colour biases the white point (§5.2, spec line 136)

`c = ΣS / ΣA` per channel is only right when every pixel that adds albedo also gets direct light in proportion. In a
real room most do not:

- shadowed walls, and the floor outside the sun patch;
- mirrors and glass, where LuxCore's ALBEDO (as I understand its default specular-albedo behaviour) takes the
  reflected surface's albedo while DIRECT_DIFFUSE is 0;
- possibly coated materials, if LuxCore counts their direct light as DIRECT_GLOSSY.

Each of these adds its colour to the denominator only.

**Example.** A white floor in a sun patch (albedo 0.8, 10 % of pixels) and a green wall in shade (albedo 0.1/0.5/0.1,
40 % of pixels). Then ΣA ∝ (0.12, 0.28, 0.12) and ΣS ∝ (0.08, 0.08, 0.08), so c ∝ (0.67, 0.29, 0.67). The white
point comes out strongly magenta and the whole image is pushed green. The green wall's albedo luminance is 0.39, so it
passes any sensible floor. The planned “closed green room” test (§5.6) passes this formula because every surface in it
is lit.

**Fix.**

- Compute `e = S/A` per pixel, keeping only pixels whose **lowest channel** of A is above the floor. A luminance floor
  lets a saturated red through, and its blue ratio is pure noise.
- Average with one weight per pixel: `c = Σ w·e / Σ w`, with `w = Y(A)` or 1. Shadowed and mirror pixels then add
  e = 0 in every channel, so they dim c without tinting it.
- Optionally, prefer pixels with near-neutral albedo when there are enough (a built-in grey card), falling back to all.
- Tests that would catch the bias: a sunlit white floor plus a shaded green wall under white light (W must stay
  neutral); and a two-light scene in which swapping the wall colours must not change W.

### 2. Subtract the sky radiance after white-balancing it too (§5.4, spec line 199)

The new order applies white balance before the sky take-out. `_take_out_the_sky`
(`render-core/sunroom_render/tone.py:163`) subtracts the RGB `sky_radiance` layer (the film's EMISSION,
`render-core/sunroom_render/sky_layers.py:95-104`). If the radiance is balanced (M·R) and the sky layer is not, the
remainder is M·R − S ≠ M·(R − S): the window-frame halo of rulings R20/R21 comes back as a coloured fringe.

§5.2's “not white-balanced: the sky picture” reads as “don't touch the sky layers”. Say instead: the colour adaptation
applies to `radiance` and `sky_radiance` (and anything else subtracted from the radiance), but not to `sky_colour` or
`unlit_colour`. Add a test: a partly covered window-frame pixel under a non-neutral W tones like the D = 0 result
apart from the adaptation of its background.

### 3. “GPU today” cannot come from the `filmic` tonemap as written (§4 spec line 99, §5.6 spec line 217)

The `filmic` path applies no auto exposure (`render-core/sunroom_render/tone.py:110-111`: scale = 2^exposure_EV
only). Today's auto exposure is about −10.7 EV for a day home (log2 0.1275 − log2 208), so a straight `filmic`
re-tone is a white frame. Once this plan lands, today's values (key 0.1275, adaptation 0.82, L_ref 208.13) are also
gone from `config/tunables.json`.

The page tool needs a frozen copy of today's tone block, and must compute today's auto EV on the unbalanced radiance
and pass it in as `exposure_EV`. Say so in §5.6.

While adding the white-point layer, also store the tone parameters (curve, key, adaptation, L_ref, D) and the
**measured, unadapted** W in `final.npz`. Then a re-tone, the page tool and any later curve change can each reproduce
the look a job was made with; today nothing records it (tone-current-state audit §3).

### 4. The AgX-vs-PBR Neutral round is not brightness-matched (§5.4 spec line 194, §5.7)

At key 0.18, mid-grey lands at about 127 under AgX and 105 under PBR Neutral (evidence file, TM7): Neutral is about
0.6 EV darker in the mid-tones. In an A/B the brighter image tends to win, so the pick would partly measure exposure,
not colour handling. For this round only, expose Neutral so that scene mid-grey lands on the same 8-bit value as
AgX, and show the two unlabelled, in random order. After the pick `key` stays 0.18, as the spec says.

## Design choices to reconsider

### 5. The exposure is an averaging meter, not the photographic mid-grey rule (§5.3)

L̄ is a log-average of the light the surfaces reflect, so it cannot tell a white room from a dimly lit one. At
a = 0.82 the exposure cancels 82 % of the difference: a white room and a dark wooden room come out almost equally
bright. That breaks MT1 and CW7 (“the colour of x must look x”), and the rulebook would blame MATERIAL (the owner of
MT1) for what is a TONE fault.

- This plan turns ALBEDO on permanently, so metering the incoming light (an incident meter) is nearly free: take L̄
  over `Y(radiance) / Y(albedo)` on the white point's pixel mask.
- An 18 % card under the room's light then reads mid-grey, and white walls read white.
- Now is the cheapest moment to switch, because `adaptation` is re-derived anyway.
- At minimum, add a TONE-owned check that shows the failure: a neutral high-albedo wall's display value.
- As specified, EX1 mostly re-checks the formula: it maps L̄ to 0.18·(L̄/L_ref)^(1−a) by construction.

### 6. Weighting by light amount lets a sun patch pick the white point

Weighting by “how much of it reaches them” is linear in irradiance. A sunlit floor patch or garden is about 100× the
sky-lit room, so it dominates W, and W jumps when the camera frames a patch in or out. Exposure uses a log-average for
exactly this reason. Average the light's colour by area, or with weights that grow slower than the brightness, and
report W's sensitivity on the nine cases.

### 7. None of the nine cases tests white balance's risky situations

The spec rejects “white point by time of day” because it fails in mixed light at dusk (§6), and the main risk of
scene-light white balance is cancelling golden-hour warmth. Neither has a case. Night and ceiling variants are built
from clones of a golden home, so these two are cheap:

- a low-sun day at about 15° elevation (LuxCore's sun is r/g 1.86 there; look diagnosis);
- dusk with the lamps on.

White balance will also hide the sun-colour faults this round should record: CW5 (sun colour versus elevation) and
LuxCore's over-warm turbidity-6 sun are neutralised before anyone judges them. Show those rules' crops at D = 0, with
the measured W and its colour temperature.

### 8. Fix the viewing conditions for the eye verdicts

A white-balance verdict is only as good as the display. “How to judge a render” (§5.1) should require: Windows Night
light off, HDR off, the monitor in sRGB mode, pages in a colour-managed browser. Also tag `final.png` as sRGB:
`_save_png` (`render-core/sunroom_render/engine.py:692`) writes it without a colour chunk, and wide-gamut panels
oversaturate an untagged PNG in viewers that do not manage colour.

## Spec tightening

- **Hue-drift test (TM4, CW8).** Measure hue in Oklab or CIELAB LCh, not HSV. Stop measuring once chroma drops below a
  floor, or the correct fade to white counts as drift. Measure the analytic AgX on pure R, G and B before fixing the
  15–20° limit: expect it to drift more there than Blender's version, which added primary rotation and hue restoration
  on top of the original.
- **Colour adaptation (CAT16).** The evidence file's matrix maps XYZ to cone space, so the chain is Rec.709 → XYZ →
  CAT16 → per-cone gains → back. Add a test that W = D65, or D = 0, leaves pixels unchanged to float precision.
- **CW1 pass mark.** At D = 0.85 a daylit neutral surface keeps 15 % of the light's tint by design. Derive the bar
  from (1 − D) × the source's chroma, or CW1 fails every time.
- **Dither.** ±0.5 code rectangular stops banding but leaves noise that varies with the signal; triangular ±1 code, or
  a fixed blue-noise tile, is the standard choice and still deterministic. Either way it raises the pane-noise floor
  (estimate: Example7 from 0.19 to about 0.3–0.4, against the 1.0 bar of TH-39). Measure `paneNoise`, `grain` and
  `gridPeak` before the dither, or re-baseline them.
- **AgX output.** Clip to [0, 1] after the outset matrix; saturated inputs leave the range and the recipe does not say
  so. The output is about γ 2.2, not the piecewise sRGB curve: fine for an sRGB PNG, but TM7's test should say so.
- **Colour chart (CW7).** None of the nine homes contains one. Use a synthetic ColorChecker through `display()` in
  `test_tone.py`; it needs no render.
- **TM6 masks.** The lamp and sun-patch masks it names do not exist yet. Define them, e.g. EMISSION > 0 for lamp faces,
  DIRECT_DIFFUSE above a multiple of its median for sun patches.
- **Glass.** DIRECT_DIFFUSE sees the sun through a window only for `archglass`. A pane exported with
  `KHR_materials_volume` becomes `glass` (`render-core/sunroom_render/materials.py:82`), and its sunlight becomes a
  caustic outside the measurement. State the assumption and check that the golden homes' windows are archglass.
- **Film outputs.** Turning ALBEDO and DIRECT_DIFFUSE on always shifts the unlit and sky output numbers, which
  `engine.py` computes from the denoise and unlit flags. Name this as a known break point for the first task.
- **YafaRay.** It shares SunFlow's sun model (`homeLightColor × sqrt(sunColour)`, turbidity 6) and renders with direct
  lighting plus ambient occlusion, without indirect light. When SunFlow and YafaRay agree on light colour, that is one
  data point, not two. Put this in the rulebook's “comparison only” text.
- **Forward-looking (next plan, not this one).** One global D will not fit CW4 once warm lamps exist. CAM16 gives D
  from the adapting luminance (about 0.84 at 10 cd/m², 0.89 at 40 cd/m², F = 1), so a dim night would keep more warmth
  on its own.

## Proposed next step

Fold items 1–4 and the spec-tightening list into the design; record items 5–7 as open questions for Suhayb before
approval.
