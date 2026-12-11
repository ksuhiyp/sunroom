# Phase 2, Plan 9: the window view and the sky's light (design)

Date: 12 Dec 2026. Status: draft for Suhayb's approval. Group of P2-9 Gate fixes (roadmap plan), after the bounced-light
group (merged `33196e5`, renderer 0.10.3). Items: BL-104 (CW2), BL-140 (CW6, LT3), BL-141 (EX2), BL-113 (MT7), BL-165
(the sky's light against the sun's; the likely cause of IQ6, BL-115). The small items (LT1, IQ4, IQ8, BL-095) come after
this group and are not in it.

## 1. Intent

Suhayb's remaining day-light fails share one root: **the sky picture is both the room's light and the window's view.**

- As light, SH3D's sky picture (an `infinite` light at `sky.textureGain` × k(e) × t(e), `scene_loader._add_sky_texture`)
  dims with the sun's height but never changes colour, so a low sun's room is lit by the same bluish picture as noon's
  (CW2), and the shade is lit by the same light as the sunlit floor (CW6, LT3). It lights almost evenly from every
  direction, with no bright circumsolar region and no darker zenith, which reads soft and even.
- As view, the picture is painted into the window pixels after the render (`tone.py`, the sky take-out): the rendered
  pixel there is weighted to about 0, and with it the glass's reflection (MT7), and the painted picture, shown raw with no
  exposure or curve, meets the toned 3D garden at a hard line (EX2, Example7).

Suhayb picked approach A (12 Dec 2026): **LuxCore's physical sky (`sun` + `sky2`) lights every day home; the picture stays
only as the view in the windows.** He gave the window fails and the light fails equal weight.

Why now: these are gate fails, and P2-9 is the budget's one fix plan before the gate.

**What success looks like:** on the gate's re-ask, CW2, CW6/LT3, EX2 and MT7 pass by Suhayb's eye, and BL-165 has a
sourced answer (the sky's light against the sun's, checked against measured clear-sky daylight). IQ6 may or may not move
(see §2): it is re-asked, not promised.

## 2. Facts that shape it (measured or read, 12 Dec 2026)

- **Which homes use the picture by day** (run `compare\20261209-180957-ground-tiles`): texture: every Example7 case,
  `tiny-flat-35m2`, `bedroom`, `modern-office`, `factory-house-view2` (and their night variants); physical (`sky2`):
  `modern-flat`, `modern-flat-ceiling-off`, `rent-A9`, `alps-hotel`, `factory-house`. So step 2 touches 2 of the 4
  homes Suhayb judges most (Example7, Tiny Flat) and none of the physical ones; steps 3 and 4 touch the window pixels of
  every day home, physical ones included (rent-A9's flat white windows are EX2's second half).
- **Modern Flat is already lit by `sky2`, and Suhayb read it "soft and even, as on an overcast day" (9 Dec).** So the
  switch alone may not fix IQ6. Step 1 (§5.1) checks `sky2` itself against measured daylight before anything is built on
  it; if `sky2` is right, the overcast reading has another cause and stays open (reported, not tuned).
- **SH3D itself** lights with the picture only for the observer camera; the aerial view uses SunFlow's `sunsky`
  (`vendor/.../PhotoRenderer.java:218`, `:268`). So lighting with the physical sky is SH3D's own behaviour in one of its
  two modes. SunFlow parity is not a goal (CLAUDE.md, Look).
- The sky layers (`sky_layers.read_sky_layers`) need only the sky marker, EMISSION and the picture's bytes (`SkyView`):
  they do not depend on which environment light is behind the marker. S (the sky's radiance in a pixel) is EMISSION
  there, which `sky2` fills as the picture did.
- **rent-A9 is a physical-sky home:** nothing is painted in its windows; the sky and the street seen through them are
  toned with the room's exposure and come out flat white (EX2's second half).
- Since renderer 0.10.0 a job whose scene has glass reads LuxCore's `MATERIAL_ID` and flags the glass pixels (material id
  4244, closed with a 3 × 3 maximum; `whitePoint.maskGlass`). That id marks **every** material drawn as glass
  (`materials.drawn_as_glass`: glass tables, shower screens, vases, lamp glass as well as windows), so it is not a window
  mask (§5.4 adds one).
- Physical homes have no sky marker today (`_add_sky` adds it only beside the picture).
- The night light's gain is the package's `texture.gain`, which the exporter writes from `sky.textureGain`; the renderer
  does not read `sky.textureGain` itself. `_add_sky` also evaluates `sky_factors.elevation_factor` as a load-time check.

## 3. Goals, non-goals, anti-goals

**Goals**
1. BL-165: a sourced check of `sky2` + `sun` against measured clear-sky daylight at the golden cases' sun elevations.
2. Day homes with a sky picture are lit by `sun` + `sky2` (with t(e) below the horizon, as physical homes already are);
   the picture is the window's view only.
3. The glass's reflection shows over the painted view (MT7).
4. The view through a window is readable and meets the painted sky without a hard line (EX2), for picture and physical
   homes both (D5 of 22 Nov: the daytime window view is a separately exposed backdrop, visible at its own colours,
   brighter than the room, no glow, halo or seam).

**Non-goals**
- Night: a picture home at night keeps today's faint picture light (`sky.textureNightFactor`); night images unchanged.
- The exporter and the contract's package format: unchanged (`sky.mode` "texture" keeps its fields; only what the
  renderer does with it by day changes, documented in `docs/scene-contract.md` §7). Protocol unchanged.
- The tone curve, the white point method, the meter: unchanged. Metals and shine (Phase 3).
- LT1, IQ4, IQ8, BL-095 (the next P2-9 items).

**Anti-goals** (would make it a failure even if it works)
- Tuning `sky2`, the sun or any new factor to SunFlow or to one verdict on one scene (BL-135's rule: no new tunable from
  one verdict on one scene; every value needs a source in `config/settings-ledger.json`).
- Local tone mapping inside the room. The window-view exposure (§5.4) applies only to pixels seen through window glass or
  open sky, by D5; the room keeps D2's one exposure.
- Any change to a night or calibration image (byte for byte where no daylight sky is involved). This is why
  `tone.referenceLuminance` is not re-measured by default (§5.5).

## 4. Approaches considered

- **A. `sky2` lights, the picture is only the view (picked).** Brightness against the sun and colour by sun height come
  from the model (Hosek-Wilkie, fitted to measured skies); `sky.elevationFactors` and the day use of `sky.textureGain`
  go away. Cost: a home's chosen picture no longer tints its light; every picture home's day image changes, so the
  accepted marks and `tone.referenceLuminance` are measured again.
- **B. Keep the picture as the light, give it a colour and brightness table by sun height measured from `sky2`.** Smaller,
  but keeps the even, direction-less light and adds fitted tables instead of removing them.
- **C. Run the BL-165 check alone, decide after.** Cheap, but A starts with that check anyway.

## 5. The design

### 5.1 Step 1: the daylight check (BL-165; a tool, no product code). Gate for the rest.

A tool (`render-core/tools/daylight_check.py`) renders an open horizontal white matte patch (no walls, the ground far
below or none) under `sun` + `sky2` at the sun elevations of the golden day cases (read from their packages: Example7,
low sun 15°, dusk 4°, Modern Flat, Tiny Flat, rent-A9, the review homes) and at 10°, 30°, 45°, 60°, turbidity as the
exporter writes it. It reports, per elevation: E_dir (sun only, horizontal), E_diff (sky only), E_diff / E_glob, and the
same from a published clear-sky source, and the sky picture's current E_diff (k(e) × gain) beside them.

**Source:** a published, cited clear-sky model or measurement series of diffuse and direct horizontal illuminance (or
irradiance) by solar elevation (for example the CIE clear-sky illuminance formulas, CIE 110-1994 / ISO 15469 with their
cited fits, or a measured series); the builder picks one, cites it in the tool and in `docs/decisions.md`, and records the
figures' turbidity or Linke equivalent. The band of agreement is the source's own stated spread (or, if it gives none,
±25 % on E_diff / E_glob), written before the run.

**Decision rule:** if `sky2` is inside the band at every elevation above 10°, and at the pack's own elevations from 0° to
10° (dusk 4°) wherever the source covers them, step 2 goes ahead with `sky2` as it is. Below 0° (twilight) the source
need not apply: t(e), the USNO curve already in use for physical homes, stays. If any covered elevation misses, **stop and
bring the figures to Suhayb**: the choice of what to do about LuxCore's own sky is his, not a tuning.
Either way the result answers BL-165 and is logged in `docs/phase2-log.md`.

The tool also runs `plugin/tools/light_groups.py` on Modern Flat and one picture home (Standard, the seeds of 9 Dec) to
report the sun's and the sky's share of the floor's light under `sky2`, so the overcast question has numbers after step 2.

### 5.2 Step 2: the physical sky lights the picture homes by day

In `scene_loader._add_sky`: by day a `texture` home gets `sun` + `sky2` exactly as a `physical` home does (`sky2`'s gain
t(e) below the horizon), and the picture is still decoded and returned as `SceneStats.sky_picture` for the sky layers;
the picture's `infinite` light is added only at night (gain `sky.textureGain` × `sky.textureNightFactor`, as today). The
sky marker and the behind-glass marker are unchanged. A picture that cannot be decoded: by day the physical sky is
rendered and the windows show it (note as today); at night no sky (as today).

`sky.elevationFactors` and `sky.elevationFactorsTurbidity` no longer have a reader (the load-time check in `_add_sky`
goes with them; `twilight_factor`'s check stays): removed from `config/tunables.json`, the ledger, `SKY_TURBIDITY_NOTE`
and their tests (`MOVED_CONSTANTS` if listed). `sky.textureGain` stays: the exporter writes it as the package's
`texture.gain` for day and night packages alike; its ledger record says "read by the renderer for the night light only". The paint factor t(e) (`sky_paint_factor`) for the painted view below the horizon is
unchanged.

The scene cache's fingerprint already keys on the package; a renderer version change rebuilds. Renderer **0.11.0**;
`MIN_RENDERER` stays "0.8.0" (no protocol change); the gate's preflight minimum becomes 0.11.0.

### 5.3 Step 3: the glass's reflection over the view (MT7)

Today a pixel the sky covers fully gets s × D and loses radiance − S, which at a window pixel is what the glass reflects
(LuxCore's `archglass` reflection) plus nothing else. Keep it: R = max(radiance − S − (1 − s) × background, 0) at sky
pixels, white-balanced and exposed with the radiance and added back after the sky is painted, in display-linear light,
clipped at 1, the way the glow G is (`tone.py`, BL-001):

    c = 255 · srgb(min(1, lin(c / 255) + lin(curve(scale · M · R))))

R is room light, so it takes the **room's** exposure (`scale`), and is added on top of the window pixel after that pixel
is toned (painted sky, or the view exposure of §5.4): step 4 tones the view, step 3 adds R last. Denoised finals: R comes from the denoised radiance less S rebased as today (`rebase_on_denoised`). Previews and re-tones
use the same function. `final.npz` keeps whatever a re-tone needs (a `sky_reflection` layer, or enough to recompute it);
an older `final.npz` without it re-tones as before. How R is split from S where the glass also tints S is the builder's to
measure on the pendant case (`p7-door-shine`) and a night-free fixture with a bright object in front of a window.

### 5.4 Step 4: the window view's own exposure (EX2)

D5: the daytime view through a window is a separately exposed backdrop.

**The window mask (new).** The exporter marks the glass of SH3D's doors and windows (`HomeDoorOrWindow` pieces) as window
glass in the `SH3D_render` extension (a material flag; schema, contract §5 and the validator updated), and the renderer
gives those materials their own material id beside 4244, read from the same `MATERIAL_ID` output. Only those pixels get
the view exposure; a glass table, a shower screen, a vase or lamp glass keeps the room's exposure (no local tone mapping
in the room). This is a contract change, additive: an older package has no flag and gets no view exposure; the plugin
becomes 0.4.2 and `MIN_RENDERER` stays "0.8.0" (an older renderer ignores the flag). Open doorways with no glass are not
in the mask: their outdoors keeps the room's exposure (known gap, reported with figures, to the backlog).

**The view exposure.** The window-mask pixels are toned with their own exposure from their own meter (the log-average
luminance of those pixels, painted sky pixels left out, so the 3D outdoors and, in a physical home, `sky2` drive it).
It may expose the view **down** from the room's exposure by at most N stops (the scale is max(view meter's scale, room
scale × 2^−N)), never up: the view stays brighter than the room (D5) but is no longer blown out. N needs a cited source
in photographic or architectural-photography practice (the dynamic range shown between an interior and its window view)
recorded in the ledger before it ships. Pixels the window covers in part blend the two exposures by the mask's coverage,
so no halo at frames. The painted sky D keeps today's rule (shown as it is) unless the step's measurement shows the
horizon line comes from the mismatch between D and the view's exposure. The painted picture D is then dimmed in linear light toward the view's
exposure only if the step's own measurement shows the line at the horizon comes from their exposure mismatch; if the
line is in the picture itself (a hard horizon in SH3D's map), the builder reports it and softens nothing by hand.

For physical homes (rent-A9) this is the whole EX2 fix: nothing is painted; `sky2` and the street seen through the
window glass are toned with the view exposure.

The view exposure's constants (the cap, the meter's floor) each need a source in the ledger (photographic practice: a
window view exposed within N stops of the room, the N cited) before they ship. Measured before and after on Example7
(`e7-seam`) and rent-A9 (`a9-windows`), and on one off-pack home.

### 5.5 Step 5: measure, then ask

- `tone.referenceLuminance` is measured again by Plan 3's method on the new day images and **kept at 124.09** unless the
  new value moves the day homes' exposure by more than 0.1 EV; then the figures go to Suhayb, since changing it shifts
  every night image too (the precedent of 9 Dec, `docs/decisions.md`). `config/settings-ledger.json` updated;
  `checkSettingsLedger` passes.
- The light calibration homes have no sky: unchanged (checked, byte for byte).
- Full comparison run, `compare.py --summary --previous <0.10.3's run>`; changed marks shown with figures.
- Blind today-or-new pairs (`plugin/tools/wb_pairs.py`) on whole frames of the day picture homes, at least two homes not
  Example7 (Tiny Flat and an off-pack home), with plain picture-first questions for CW2 (low sun vs noon), CW6 (the shade
  against the sun patch), EX2 (the window view), MT7 (the door glass); Suhayb answers once at the end.
- The gate's eye rules are re-asked at the gate, not here.

## 6. Records

`docs/scene-contract.md` §7 (what `texture` means by day) and §13 (the reflection and the view exposure),
`docs/decisions.md` (approach A, the daylight source, each new constant), `docs/phase2-log.md` ("Plan 9: window and sky"),
CLAUDE.md (renderer 0.11.0, the gate's minimum, the new tool's row), the backlog (BL-104, BL-140, BL-141, BL-113, BL-165;
findings as new items). No plan checkpoint: P2-9 is not done until its small items are.

## 7. Calls made by Claude (for Suhayb to check)

1. The window mask comes from the exporter (door and window pieces' glass), not from all glass: a plugin and contract
   change, additive; open doorways stay at the room's exposure (§5.4).
2. The view exposure only goes down from the room's, by at most N stops, N from a cited source (§5.4).
3. The glass's reflection takes the room's exposure and is added last (§5.3).
4. `tone.referenceLuminance` stays 124.09 unless the day exposure moves by more than 0.1 EV (§5.5).
5. Step 1's stop rule covers every elevation the source covers down to 0°; twilight keeps the USNO curve (§5.1).

## 8. Left to the builder

The daylight source (cited, §5.1), the tool's layout, how R is separated where glass tints S (§5.3), the view meter's
exact form within §5.4's limits, the file layout of new `final.npz` layers, the order of commits inside each step.
