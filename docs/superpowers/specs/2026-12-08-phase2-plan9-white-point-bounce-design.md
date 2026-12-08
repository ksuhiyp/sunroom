# Phase 2 Plan 9: the white point by day follows the bounced light, and ignores what is seen through glass (BL-157, BL-158)

Short design. Status: approved by Suhayb, 8 Dec 2026 (draft 2, after a council review: Feynman, Socrates, Ada; verdict “revise then
build”, 2.625 of 3.5). Diagnosis: `docs/phase2-log.md`, “the off-locus white points diagnosed”, and
`docs/decisions.md`, 8 Dec 2026. Serves CW1 (BL-103: the pendant walls by day read cream; Tiny Flat reads green) and
BL-132 (the white point ignores a bounce that is nearly all the light).

## Why

The white point W decides what reads white. Today it is measured on the direct light (W_d: DIRECT_DIFFUSE ÷ ALBEDO over
the visible surfaces), and by day the sky's bounce may move it only toward cooler, keeping W_d's tint, by at most
Δuv 0.010 (the 24 Nov rule). Two faults make W wrong in rooms lit mostly by bounced light:

1. **Through glass (BL-157), a measurement fault.** Behind window glass LuxCore's ALBEDO blends the outdoor surface with
   the room reflected in the glass, so DIRECT ÷ ALBEDO keeps the grass's green (Duv +0.02 to +0.05). The pendant view's
   door glass carries 22 % of W_d's weight; leaving the door out moves W_d from Duv +0.0099 to +0.0057.
2. **The wrong light (BL-158), a policy question.** On the pendant view's walls direct light is 0.1 % of the light, and
   what direct there is comes mostly from the lamps' own SH3D colours. The room is lit by a near-neutral bounce, so the
   walls come out warm and faintly pink. Weighting pixels by their direct share does not help (simulated on the 30
   review cases): with the glass left out almost nothing in that view is lit directly.

## Decided (Suhayb, 8 Dec 2026)

**By day the picture is balanced to the light that lights the room**: W = W_t, the white point of the total light
(direct + bounced) on the visible surfaces. This is adaptation (the eye adjusting to the room's light), not a
correction of the light: a green lawn bounce is balanced away by the degree D (`tone.whiteBalanceDegree` 0.85,
unchanged), not removed from the scene. Whether that bounce is right stays open (BL-132). The 24 Nov rule is withdrawn.
Night keeps W = W_d (the lamps keep their author's colour); it is a policy, not a law of the eye, chosen for the lamps.

**Order (Suhayb, 8 Dec, the council's middle course):** a short GPU spike for the glass mask first; the W = W_t change
built alongside it, on its own switch; W = W_t's blind pairs asked only on views with no glass in frame until the mask
works.

## Approaches considered

1. **W = W_t by day (chosen).** Replayed on the 0.9.0 base run with no glass mask: the pendant's W goes from Duv
   +0.0099 to +0.0018; the wall a* falls from +7.9 to +2.1; Tiny Flat's wall a* from −6.6 to −1.3; alps-hotel's white
   walls from b* −10.2 to −0.1; no wall overshoots to pink; sun patches do not turn orange (Example7 b* +0.3 to +0.8).
   Mostly it frees W's tint (Duv); W's colour temperature already followed W_t in 9 of 19 day cases. The change is
   wide: 10 of 19 day cases move more than Δuv 0.005, four by 0.011 to 0.013 (alps-hotel, bedroom-view2, low-sun,
   factory-house-view2).
2. Follow the bounce's warmth or coolness only, its tint kept within a band of the locus. Pendant partly fixed, Tiny
   Flat's green stays; needs a band with a source.
3. Keep the 24 Nov rule, fix only the glass (the council's minority view, until BL-132 is known). Pendant to about Duv
   +0.006 (still cream), Tiny Flat to +0.003 (still green). Still open as the fallback: see “What would stop it”.

## The design

### Step 1, the glass-mask spike (BL-157)

PATHOCL takes one MATERIAL_ID_MASK per film and the unlit layers hold it (`materials.py`, `UNLIT_ID` 4242; spike D3 in
`docs/audit/lenses/gpu-spike/report.md`: a second one at index 1 is refused on the GPU), which is why stop-glass is an
object id (`STOP_GLASS_ID` 4243, OBJECT_ID_MASK). A short GPU and CPU spike, in a scene with an unlit material, a window
and stop-glass, tries in order:

- (a) a second OBJECT_ID_MASK for a glass object id;
- (b) a plain MATERIAL_ID output (each pixel's first-hit material id), tested against the set of glass ids;
- (c) glass and stop-glass under one object id (changes how BL-001's stop-glass mark is read).

It also checks that the mask's “first hit” is the one ALBEDO blends at (ALBEDO follows specular bounces), on the
pendant's door. The first that reads on both devices is used. The spike's result goes into this design before step 2's
mask part is built. If none works, the mask waits (backlog) and step 2 ships on its own.

Every material the renderer draws as glass (`materials.drawn_as_glass`) gets the id. Mirrors are not glass; the spike
looks at one mirror pixel to see whether ALBEDO blends there too (a single path, so it should not).

### Step 2, the white point

- **W = W_t by day.** In `white_point.meter`, when `daylight` (the scene's sun is on) and the indirect light is read,
  W = W_t, `estimate_white` of direct + indirect over the light mask's lit pixels. W_t is computed on its own: today
  line 193 computes it only when W_d exists, so a view with no usable direct light gets no balance at all. W_d is the
  fallback when W_t is None; with neither, no balance (as today). `sky_bounce_white` goes, with
  `tone.skyBounceDuvMax`, `tone.skyBounceMoveMax` and `whitePoint.fade` (their ledger records marked dropped, source
  this design). `Metering.white_direct` stays for the tools. A switch (`whitePoint.dayFollowsTotal`, a bool in
  `config/tunables.json`, ledger group 2) keeps the old path for the comparison runs.
- **The glass mask, two switches.** `light_mask` takes the glass coverage as a trailing keyword, default None (the
  callers in `compare.py`, `look_pages.py` and `subject_check.py` and the old runs without the layer measure as
  before). A pixel whose glass coverage reaches `whitePoint.covered` (0.5) is left out of the white point
  (`whitePoint.maskGlass`) and, separately, of the meter (`tone.meterMasksGlass`). Both apply by day and by night.
  `measure.npz` gains the `glass` layer. The new id constant gets a `code:` ledger record.
- **Exposure.** If the meter's switch is on, `tone.referenceLuminance` (the median meter reading of the golden day
  homes) is measured again on the new meter, as on 7 Dec; if the median moves under 0.1 EV, it stays and the figure is
  recorded. If the spike fails or the re-measure is not done, the meter's switch stays off.

**Kept as they are:** D (0.85), PBR Neutral, the incident meter's method, the night path, lamps' colours, the sky
picture, every other tunable. `tone.neutralAlbedoRatioMax` (1e9, off since the settings review) is left as it is.

**Versions.** Renderer 0.10.0 (images change by day, and by night where glass is in view once the mask is on; no
protocol change, so `MIN_RENDERER` stays “0.8.0” and the plugin stays 0.4.1). The gate check needs 0.10.0;
`config/gate-accepted.json`'s figures were measured on 0.9.0, so marks that move go back to Suhayb.

**Records.** A `docs/decisions.md` row dated 8 Dec reversing the 24 Nov rule (and the same day's “stays until…” row),
with the reason. `docs/look-rules.md` CW1 and LT5, `docs/scene-contract.md` §5.5 and §13, and AC-31-5 in
`docs/requirements/review.md` updated to say what W follows.

## How it is checked

- **Unit tests:** by day W = W_t; at night W = W_d; W_t is computed with no usable direct light; W_t None falls back to
  W_d. The mask: junk values under a glass-covered pixel change nothing in W or the meter (a metamorphic test); every
  pixel masked gives no W and no reading; the switches off give today's numbers exactly.
- **An integration test on a real LuxCore scene** (the spike's scene: a window over a sunlit green ground, an unlit
  material, stop-glass): the mask reads 1 on the glass, 0 elsewhere, on the device the test can use; W_d no longer green.
- **The 24 Nov hue sweep again,** on W = W_t: 16 hues at bounce shares 2 to 90 % under a 4,600 K sun, white light and
  6,500 K, as on 24 Nov. If a saturated room moves W further than the eye could plausibly adapt (the blue room reached
  the 15,000 K clamp on 24 Nov), a bound is proposed to Suhayb with its source; none is invented here.
- **The comparison run** on the pack and the off-pack review homes (`compare.py`, `--summary` against the 0.9.0 base
  run `compare\20261207-155642-settings-base`), with the switches named in each run: per case W before and after, each
  case's EV change, the night marks (`nightW`, the night-over-day band) and every other mark. `cw1` is not counted as
  evidence: it measures W on the region W is now taken from. The three homes that kept `tone.skyBounceMoveMax` in the
  settings review (example7, modern-office, rent-A9) must keep passing the marks it was kept for.
- **Twilight:** W across the sun's switch-off elevation (TH-11) by day and at night on Example7 and alps-hotel's lamps
  (Δuv 0.015 at twilight against today's 0.010; 0.036 for alps-lamps), reported. A step is recorded for Phase 3's video
  (backlog), not fixed here.
- **Preview steadiness:** W at Draft against High on three cases (the bounced light is noisier than the direct).
- **Suhayb's eye, blind, today against new,** chosen by rule: the five cases that move most by Δuv, plus the pendant
  and Tiny Flat, plus two controls that should not move (a night case and a neutral day room), plus one strongly
  coloured room by day (the sweep's or an off-pack home's). Until the mask works, only views with no glass in frame.

## What would stop it

- Suhayb prefers today's picture on the pendant or on most of the largest movers: W = W_t is dropped, and approach 3
  (mask only, the 24 Nov rule kept) is the fallback.
- A strongly coloured room looks washed out under W = W_t and no bound with a source fixes it: the same fallback.
- BL-132 later shows the lawn's green bounce is a renderer fault: W = W_t stays (it is adaptation), but its day
  verdicts are re-asked after that fix.

## Non-goals

The lawn bounce's colour itself (BL-132); the sky picture's colour with a low sun (the window view and painted sky
group); BL-159's cool views beyond reporting them; any night policy change.

## Left to the builder

The ids' values and where they are set (beside `UNLIT_ID` and `STOP_GLASS_ID`); the spike's scene; whether `final.npz`
records the glass coverage (only if a re-tone or a tool needs it; a re-tone reads the stored W).
