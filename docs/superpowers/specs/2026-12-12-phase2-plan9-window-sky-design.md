# Phase 2, Plan 9: the window view and the sky's light (design)

Date: 12 Dec 2026. Status: **revised after the council review of 12 Dec**, for Suhayb's approval. This is the P2-9 Gate
fixes group (roadmap plan) that follows the bounced-light group (merged `33196e5`, renderer 0.10.3).
- **Items:** BL-141 (EX2), BL-113 (MT7), BL-140 (CW6, LT3) and BL-165 (the sky's light against the sun's; the likely
  cause of IQ6, BL-115).
- **Moved out:** BL-104 (CW2), to the white-balance rule (§2).
- **After this group:** the small items (LT1, IQ4, IQ8, BL-095), which are not in it.

The first draft (commit `4f9312a`) used one switch, sky2 lighting every day home, to fix all five fails. The council
(Feynman, Socrates, Ada; verdict "revise before planning", 3 of 3) showed that the switch cannot change what the draft
said it would (§2). This revision therefore:
- splits the windows from the light;
- puts a measurement in front of the light change;
- fixes the window details the council found.

Suhayb decided (12 Dec): **the measurement blocks the sky switch.**

## 1. Intent

The sky picture is both the room's light and the window's view, and the fails split along that line.

- **The view (EX2, MT7):** the picture is painted into the window pixels after the render (`tone.py`, the sky take-out).
  - The rendered pixel there is weighted to about 0, and the glass's reflection goes with it (MT7).
  - The painted picture is shown raw, and meets the toned 3D garden at a hard line (EX2, Example7).
  - In a physical-sky home (rent-A9), the view through the windows is toned at the room's exposure and comes out flat
    white (EX2's second half).
  - None of this depends on which light is behind the sky marker, so these fixes are plannable now (part W).
- **The light (CW6/LT3, BL-165):**
  - The shade against the sunlit patch reads wrong (CW6, LT3).
  - The day light reads "soft and even, as on an overcast day" (IQ6), even on Modern Flat, which is already lit by sky2.
  - What drives the shade-to-sun-patch colour is not known yet. It could be:
    - the sky's colour and direction, which the picture lacks and sky2 has;
    - the sun's colour and strength, set by turbidity, which today is SunFlow's leftover 6;
    - neither, if the subject is bounce-dominated (§2).
  - Part L measures first, and builds the switch only if the measurement shows it is the lever.

**What success looks like:**
- On the gate's re-ask, EX2 and MT7 pass by Suhayb's eye.
- CW6/LT3 either pass after the change the measurement points to, or come back to him with figures that show what moves
  them and what does not.
- BL-165 has a sourced answer: sky2 and the sun, colour as well as brightness, against cited clear-sky daylight.
- IQ6 is re-asked, not promised.

## 2. Facts that shape it (measured or read, 12 Dec 2026)

- **The picture's brightness already matches sky2.**
  - The picture light is `texture.gain` (`sky.textureGain`, fitted so Tiny Flat's picture matches sky2 at 45°)
    × k(e) × t(e).
  - k(e) (`sky.elevationFactors`) is sky2's own luminance by sun elevation, at turbidity 6.
  - So switching to sky2 changes the sky light's **colour and direction**, not the sun-to-sky balance. The first draft's
    claim that it would fix the balance was wrong.
- **Turbidity 6 has no source.** It is SunFlow's constant (`vendor/.../PhotoRenderer.java:531`), copied into the
  exporter "until the golden review" (`plugin/.../exporter/SunSky.java:40`) and written into every package. It sets the
  sun's colour and strength, and sky2's. It is the one sun-to-sky lever the project has. Keeping it, like changing it,
  needs a citation.
- **CW2 is the white balance's, not the light's.**
  - By day the white point is W_t and the degree D is 0.85 (`tone.whiteBalanceDegree`), so about 85 % of a global
    colour shift is removed. A low sun that is warmer or cooler overall keeps only about 15 % of the shift.
  - CW2 (low sun reads cooler than noon) is about that rule, and goes to the white-balance rule's backlog item.
  - CW6 is a relative difference (shade against sun patch) inside one frame, which the white balance does not cancel. It
    stays here.
- **CW6's subject is weak.** It is a beige tile in a shade lit mostly by bounce, so it may not respond to any change of
  the sky's or the sun's light. The measurement (§4.1) is built so that "nothing moves it" is a result, not a failure.
- **The homes that use the picture by day** (run `compare\20261209-180957-ground-tiles`):
  - texture: every Example7 case, `tiny-flat-35m2`, `bedroom`, `modern-office`, `factory-house-view2`;
  - physical (sky2): `modern-flat`, `modern-flat-ceiling-off`, `rent-A9`, `alps-hotel`, `factory-house`.
- **Modern Flat is already lit by sky2**, and Suhayb still read it as overcast (9 Dec). So sky2 alone may not fix IQ6.
- **The sky layers** (`sky_layers.read_sky_layers`) need only the sky marker, EMISSION and the picture's bytes. A switch
  that keeps the marker changes the light and leaves the view as it is.
  - Re-exporting a home as `sky.mode` physical is not equivalent: it drops the marker, so light and view would change
    together. Part L's switch keeps the marker.
- **Physical homes have no sky marker today** (`_add_sky` adds it only beside the picture). Their view pixels are found
  by the window mask (§3.2).
- **The glass mask covers all glass, and is per material.** Since 0.10.0, `MATERIAL_ID` 4244 marks every material drawn
  as glass (`materials.drawn_as_glass`): windows, glass tables, shower screens, vases, lamp glass. glTF materials are
  shared between objects. So it is not a window mask, and a flag on a shared material would leak to other objects.
- **The clip mark `c` is a weak proxy for a flat-white window.** It counts exactly 255, and PBR Neutral puts peaks of 2,
  4 and 8 × white at codes 253.1, 254.6 and 254.1. A flat-white view passes it.
- **SH3D itself** lights with the picture only for the observer camera; the aerial view uses SunFlow's `sunsky`
  (`vendor/.../PhotoRenderer.java:218`, `:268`). SunFlow parity is not a goal (CLAUDE.md, Look).
- **The eye-fail kill criterion** (more than 3 fails by 12 Dec) has been over since 6 Dec. Suhayb chose to carry on with
  P2-9. The gate page records it.

## 3. Part W: the windows (EX2, MT7). Plannable now.

### 3.1 The glass's reflection over the view (MT7)

Today a pixel the sky covers fully gets s × D, and loses radiance − S. At a window pixel, that lost part is what the
glass reflects (LuxCore's `archglass` reflection).

**Keep the reflection.** At sky pixels:

    R = max(radiance − S − (1 − s) × background, 0)

R is white-balanced and exposed with the room's exposure (`scale`), and added after the window pixel is toned (painted
sky, or the view exposure of §3.2), in display-linear light, clipped at 1, the way the glow G is (`tone.py`, BL-001):

    c = 255 · srgb(min(1, lin(c / 255) + lin(curve(scale · M · R))))

- Denoised finals: R comes from the denoised radiance less S, rebased as today (`rebase_on_denoised`).
- Previews and re-tones use the same function.
- `final.npz` keeps what a re-tone needs (a `sky_reflection` layer, or enough to recompute it). An older `final.npz`
  without it re-tones as before.

How R is split from S where the glass also tints S is the builder's to measure, on two scenes: the pendant case
(`p7-door-shine`), and a day fixture with a bright object in front of a window.

MT7's night half (BL-113: the glass at night) is not in this group. The day bar has no sourced figure in codes: the
reflection's share of the window pixels is reported before and after, and the eye judges it.

### 3.2 The window view's own exposure (EX2)

D5 (22 Nov): the daytime view through a window is a separately exposed backdrop, visible at its own colours, brighter
than the room, with no glow, halo or seam.

**The window mask (new; exporter, contract, renderer).**
- The exporter marks the glass of SH3D's doors and windows (`HomeDoorOrWindow` pieces) **per node**: their glass gets a
  second glTF material instance, a copy of the glass material flagged as window glass in the `SH3D_render` extension. A
  glass material shared with a table or a vase is never flagged.
- Schema, contract §5 and the validator are updated.
- The renderer gives the flagged materials their own material id beside 4244, read from the same `MATERIAL_ID` output.
- Only those pixels get the view exposure. A glass table, a shower screen, a vase or lamp glass keeps the room's
  exposure, so there is no local tone mapping in the room.
- The change is additive. An older package has no flag and gets no view exposure. The plugin becomes 0.4.2;
  `MIN_RENDERER` stays "0.8.0", since an older renderer ignores the flag.
- Open doorways with no glass are not in the mask: their outdoors keeps the room's exposure. This is a known gap,
  reported with figures and added to the backlog.

**The view exposure, as a display target.**
- The view's meter is the log-average luminance of the mask's pixels, with painted-sky pixels left out. So the 3D
  outdoors drives it, and in a physical home sky2 does too.
- The view is toned so that this reading lands **N_d stops above the room's grey-card display value** on screen.
- It is never exposed brighter than the room's own exposure would expose it. So the view stays brighter than the room
  (D5) without being blown out.
- N_d is a display offset, not an exposure cut. It needs a cited source from photographic or architectural-photography
  practice: how much brighter a window view is shown than the interior. The source goes in the ledger before N_d ships.
- Pixels the window covers in part blend the two exposures by the mask's coverage, so the frames get no halo.

**The painted sky D** keeps today's rule (shown as it is), unless the step's measurement shows that the horizon line
comes from the mismatch between D and the view's exposure. Then D is dimmed in linear light toward the view's exposure.
If the line is in the picture itself (a hard horizon in SH3D's map), the builder reports it and softens nothing by hand.

For physical homes (rent-A9) this is the whole EX2 fix: nothing is painted, and sky2 and the street seen through the
window glass are toned with the view exposure.

**Measured before and after** on Example7 (`e7-seam`), rent-A9 (`a9-windows`) and one off-pack home. Because `c` is a
weak proxy, the step also reports two figures:
- the share of view pixels at code 250 or above in every channel;
- the view's local contrast (the standard deviation of luma over the mask).

Both are reported, not marked, since neither has a sourced bar. The eye judges EX2.

### 3.3 Part W's release

Renderer **0.11.0**, plugin **0.4.2**. `MIN_RENDERER` stays "0.8.0"; the gate's preflight minimum becomes 0.11.0 and its
plugin check 0.4.2.

## 4. Part L: the light (CW6/LT3, BL-165). Measure, then decide.

### 4.1 Step L1: the daylight check and the two-arm measurement (tools only, no product code). Due 15 Dec 2026.

**The daylight check (BL-165).** A tool (`render-core/tools/daylight_check.py`) renders an open horizontal white matte
patch (no walls; the ground far below, or none) under `sun` + `sky2`.
- **Elevations:** those of the golden day cases, read from their packages (Example7, low sun 15°, dusk 4°, Modern Flat,
  Tiny Flat, rent-A9, the review homes), plus 10°, 30°, 45° and 60°.
- **Turbidities:**
  - the package's own (6);
  - the value of the cited source's clear sky, or its stated range.
- **Per elevation and turbidity, it reports:**
  - E_dir (the sun only, horizontal), E_diff (the sky only) and E_diff / E_glob;
  - the **chromaticity** (CIE xy and CCT) of the direct light, the diffuse light and the global light;
  - the same figures from the source;
  - beside them, the sky picture's current E_diff (k(e) × gain) and its chromaticity.

**Source:** a published, cited clear-sky model or measurement series of diffuse and direct horizontal illuminance by
solar elevation, with the chromaticity of daylight by elevation (for example CIE 110-1994 / ISO 15469 with their cited
fits, the CIE daylight locus, or a measured series). The builder picks it, cites it in the tool and in
`docs/decisions.md`, and records its turbidity or Linke equivalent. The band of agreement is the source's own stated
spread (±25 % on E_diff / E_glob if it gives none, and Δuv 0.005 on chromaticity), written before the run.

**Turbidity is reported, never selected.**
- The sweep only shows how much each figure depends on turbidity. No value is picked from it.
- If the source supports 6, 6 is kept with that citation.
- If the source does not support 6, the cited value is what the second arm below uses, and the finding goes to Suhayb.

**The two-arm measurement (CW6).** On `example7-low-sun` (and `example7` as the noon check), Standard, four seeds:
- **Baseline:** today's renderer and package.
- **Arm T:** today's picture light, with the package's sun turbidity set to the cited value (a tools-only edit of a
  copied package; the picture light's k(e) stays, so only the sun changes).
- **Arm S:** sky2 behind the sky marker in place of the picture light, at turbidity 6 (a tools-only scene override; the
  marker and the view are kept, so only the light changes).
- **The figure:** the masked chroma difference between the shade and the sun patch. The boxes are CW6's own,
  subject-checked, and the window and glass pixels are masked out. The figure is ΔE00 against the baseline, less the
  seed noise (the seed runs' own spread).
- Each arm also reports the room's light-group shares (`plugin/tools/light_groups.py`: sun, sky, the room's bounce on the
  shade box), so a bounce-dominated shade shows as such.
- The same is reported for Modern Flat (sky2 already; turbidity arm only) as the IQ6 case.

### 4.2 The decision (Suhayb's rule: the measurement blocks the switch)

The visibility floor is ΔE00 3, the settings review's, after the seed noise is subtracted.

| What the arms show | What happens |
| --- | --- |
| Arm S moves CW6's figure by the floor or more | Step L2 (the switch) is planned and built. If arm T moves it too, the cited turbidity goes into the exporter as well, in the same part |
| Arm S does not reach the floor, arm T does | The switch is dropped. The cited turbidity goes into the exporter (step L2′) |
| Neither reaches the floor | Nothing is built. The figures go to Suhayb with the light shares: the shade is lit by bounce, and CW6/LT3 go back to him as a question about the subject, not the light |
| sky2 misses the source's band (daylight check) | Stop. The figures go to Suhayb. What to do about LuxCore's own sky is his choice, not a tuning |

This is the council's kill criterion, read on 16 Dec 2026 at the latest. Either way the daylight check answers BL-165,
logged in `docs/phase2-log.md`.

### 4.3 Step L2: the switch (only if §4.2 says so)

- In `scene_loader._add_sky`, by day a `texture` home gets `sun` + `sky2` exactly as a `physical` home does (sky2's gain
  t(e) below the horizon).
- The picture is still decoded and returned as `SceneStats.sky_picture` for the sky layers. The sky marker and the
  behind-glass marker are unchanged, so the view stays as part W leaves it.
- The picture's `infinite` light is added only at night (gain `sky.textureGain` × `sky.textureNightFactor`, as today).
- A picture that cannot be decoded: by day the physical sky is rendered and the windows show it, with the note as today.
  At night there is no sky, as today.
- `sky.elevationFactors` and `sky.elevationFactorsTurbidity` lose their reader. They are removed from
  `config/tunables.json`, the ledger, `SKY_TURBIDITY_NOTE` and their tests (`MOVED_CONSTANTS` if listed), together with
  the load-time check in `_add_sky`. `twilight_factor`'s check stays.
- `sky.textureGain` stays. The exporter writes it as `texture.gain`; its ledger record says "read by the renderer for the
  night light only".
- Renderer **0.12.0** (part W being 0.11.0). `MIN_RENDERER` stays "0.8.0"; the preflight minimum becomes 0.12.0.

**Step L2′ (the cited turbidity):** `SunSky.TURBIDITY` takes the source's value, with the citation in its comment and in
`docs/decisions.md`. The exporter's constant moves into `config/tunables.json` with a ledger record (group 1,
translation, with its source). Plugin version bump; the renderer is unchanged.

## 5. Checks, records and asking

**Night and calibration stay as they are, checked on the scene, not on pixels.**
- For every night package and every calibration package, the generated LuxCore scene and config properties are dumped
  before and after the change and compared for equality.
- Pixels are not compared, because LuxCore's multithreaded film varies a pixel now and then (BL-169).
- A difference fails the step.

**`tone.referenceLuminance`** is measured again by Plan 3's method on the new day images after each part. It is **kept at
124.09** unless the day homes' exposure moves by more than 0.1 EV. If it does, the figures go to Suhayb, since changing it
shifts every night image too (the precedent of 9 Dec, `docs/decisions.md`). `config/settings-ledger.json` is updated, and
`checkSettingsLedger` passes.

**A full comparison run after each part:** `compare.py --summary --previous <the run before it>`, with the changed marks
shown with figures.

**Suhayb is asked twice,** with blind today-or-new pairs (`plugin/tools/wb_pairs.py`) on whole frames and plain
picture-first questions:
1. **After part W:** EX2 (the window view) and MT7 (the door glass). Homes: Example7, rent-A9, an off-pack home.
2. **After part L's change, if one is built:** CW6/LT3 (the shade against the sun patch) and the day light's feel (IQ6).
   Homes: Example7 low sun, Tiny Flat, an off-pack home.

The gate's eye rules are re-asked at the gate, not here.

**Records:**
- `docs/scene-contract.md`: §5 (the window flag), §7 (what `texture` means by day, if L2 is built) and §13 (the
  reflection and the view exposure).
- `docs/decisions.md`: the split, the daylight source, the turbidity, and each new constant with its source.
- `docs/phase2-log.md`: "Plan 9: window and sky".
- CLAUDE.md: the renderer and plugin versions, the gate's minimums, the new tool's row.
- The backlog:
  - BL-141, BL-113, BL-140 and BL-165 updated;
  - BL-104 (CW2) moved to the white-balance rule;
  - open doorways, MT7's night half, and other findings as new items.

There is no plan checkpoint: P2-9 is not done until its small items are.

## 6. Goals, non-goals, anti-goals

**Goals:**
- EX2 and MT7 fixed in the tone stage, with a per-node window mask (part W).
- BL-165 answered with a cited source, colour included.
- CW6/LT3 decided by measurement, with the light change built only if the measurement shows it is the lever (part L).

**Non-goals:**
- CW2 (moved to the white-balance rule).
- MT7 at night.
- The tone curve, the white point method, the meter.
- Metals and shine (Phase 3).
- LT1, IQ4, IQ8 and BL-095.

**Anti-goals:**
- Choosing turbidity, N_d or any factor by sweeping it against one verdict or one scene. Every value comes from a cited
  source (BL-135).
- Local tone mapping inside the room. The view exposure applies only to the window mask's pixels (D5); the room keeps
  D2's one exposure.
- Any change to a night or calibration scene (checked on its LuxCore properties, §5).
- Building the sky switch without the measurement's go (Suhayb, 12 Dec).

## 7. Approaches considered

- **A. sky2 lights the room; the picture is only the view (picked 12 Dec).** It is kept as step L2, built only if the
  measurement shows it moves CW6. It has standalone merit (room light no longer depends on each home's JPEG; a constant
  fitted to one home leaves the day path; Ada's minority report). That merit alone does not justify it under Suhayb's
  rule.
- **B. Keep the picture as the light, with a colour and brightness table by sun height measured from sky2.** Rejected: it
  keeps the even, direction-less light and adds fitted tables instead of removing them.
- **C. Run the BL-165 check alone, then decide.** Folded in as step L1, with colour and the two arms added.

## 8. Calls made by Claude (for Suhayb to check)

1. Part W goes first in the plan, after step L1's tools-only run. L1 takes a day of renders and decides part L by 15–16
   Dec; part W does not wait for it.
2. The window flag is per node, with a second material instance; open doorways stay at the room's exposure (§3.2).
3. The view exposure is a display target N_d stops above the room's grey card, never brighter than the room's own
   exposure, with N_d cited (§3.2).
4. The glass's reflection takes the room's exposure and is added last (§3.1).
5. `tone.referenceLuminance` stays 124.09 unless the day exposure moves by more than 0.1 EV (§5).
6. The chromaticity band is Δuv 0.005 when the source gives no spread; the illuminance band is ±25 % (§4.1).
7. Part L's release is 0.12.0, separate from part W's 0.11.0, so each half can be judged and reverted alone.

## 9. Left to the builder

- The daylight source (cited, §4.1).
- The tools' layout.
- How arm S overrides the picture light in a tools-only run.
- How R is separated where glass tints S (§3.1).
- The view meter's exact form, within §3.2's limits.
- The file layout of new `final.npz` layers.
- The order of commits inside each step.
