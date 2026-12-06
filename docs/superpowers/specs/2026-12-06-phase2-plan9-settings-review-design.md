# Phase 2 Plan 9 part 3: the settings review (BL-135), and the order of P2-9

Date: 6 Dec 2026. Status: draft for Suhayb's approval. Backlog: BL-135 (P2, slot P2-9), BL-130 (its wall cap and the
one recalibration, at the end). Roadmap: P2-9 Gate fixes, a roadmap plan, size L, target W51 (CLAUDE.md Workflow;
`docs/roadmap.html`). Part 1 was the eye verdict page (BL-136, merged `0948ca1`); part 2 sized the fixes with Suhayb
(`e08ef70`).

Amended 6 Dec 2026 (Suhayb, after approving `b42335e`): each off-pack home is also rendered from a second
camera chosen by a fixed rule (§5.3, "The second view"), because every check so far has looked through the same
cameras.

## 1. Intent

Suhayb, 5 Dec: LuxCore is meant to work with its own defaults; tunings landed from a couple of verdict answers on one
scene may drift the whole look. Phase 2's plans each fixed the last verdict's finding, and 10 of the gate's 18 cases are
Example7, so a setting fitted there may be wrong everywhere else. Before P2-9 fixes the white balance, the bounced light
and the window view, every renderer setting must show where its value came from, and a setting fitted to one scene stays
only when it helps on homes it was not fitted on. The later fixes then start from a base that is not itself a pile of
fits.

**Success:** a ledger in which every setting has a group and a source; every fitted setting either has earned its keep
by the rule in §4 or is back at LuxCore's default (or its plainest form); one recalibration on the new base (with
BL-130's wall cap); a comparison run of the whole pack and the off-pack homes on that base, which the white balance,
bounced light and window groups start from.

**Goals**
- G1. Every setting the renderer uses, in `config/tunables.json` or written in the code, is in one ledger with its group
  and its source.
- G2. Every fitted setting is rendered at its default, one at a time, on the pack and on homes outside the pack.
- G3. A fitted setting is kept only by the rule of §4 (Suhayb's choice A, 6 Dec).
- G4. BL-130's cap on opaque base colours, then one recalibration of the values built on the old walls.
- G5. The rule "no new setting from one verdict on one scene" is written down (decisions.md, the ledger's own check).

**Non-goals**
- Fixing the white balance, bounced light, window or small-item fails (P2-9's later parts; §8). The review may change
  how they look; it does not aim at them.
- Metals and shine (moved to Phase 3 on 6 Dec: BL-105, BL-110, BL-146).
- Thresholds and `checks.*` bars (`config/thresholds.json`, the `checks` block): they are measuring sticks, not render
  settings. They are listed in the ledger as group 5 for completeness and not rendered off.
- Plugin-only settings (`client.*`), and `alignment.*` (a test tolerance).

**Anti-goals** (a failure even if it technically works)
- Re-fitting: choosing a new value because it looks better on Example7. A value that changes in this plan gets a source
  (physics, photography, LuxCore's default, or measured on the whole pack and the off-pack homes), never "looked better
  on one case".
- Asking Suhayb to judge pairs that look the same, or naming rule ids or settings in his questions (spec
  `2026-12-05-eye-verdict-asking-design.md`: picture first, plain words, blind pairs).
- Removing a feature a requirement asks for (a lamp that is on glows, AC-11-4; the window shows the sky picture,
  AC-12-3) because its numbers were fitted: the feature stays, its numbers are what is reviewed (§3).

## 2. Constraints

- Renderer changes are tools-only where possible (no protocol change; plugin 0.4.0 and `MIN_RENDERER` "0.8.0" stay).
  A default that changes in `config/tunables.json` ships as renderer 0.9.0 at the end (and plugin 0.4.1 if an
  export-side value changes, §5.4).
- Some settings act in the **export**, packed into the plugin by `generateExportConfig`: `lightUnits.*`,
  `ceilingLight.*`, `sky.textureGain` (`ExportConfig`). Everything else is read by the renderer from
  `sunroom_render/data/tunables.json` (installed) or `config/tunables.json` (repo) via `config.load_config`.
- The pack is `config/gate-criteria.json` `pack` (18 cases). Off-pack homes available now: the optional golden homes
  `bedroom`, `factory-house`, `modern-office` (`golden/fetch.py --all`, never compared yet) and Suhayb's
  `Small-flat-35mq` (his 4 Dec job; diagnosis folder `compare\diag-smallflat-20261204\`). They need no SunFlow
  reference for this review (`-Dsunroom.compare.noSunflow=ID`, BL-006): the comparison is today's render against the
  setting at its default.
- GPU: one RTX 3070 Ti; a pack run at Standard is about 10.5 min (`renders` step, 3 Dec). Overnight runs are fine
  (memory: keep working while away).
- CLAUDE.md hard rules 6 and 8: light power converts in one place; every non-obvious choice goes in
  `docs/decisions.md`.

## 3. The ledger

A new file `config/settings-ledger.json`, one record per setting:

```
{"key": "roughnessFloor", "where": "tunables" | "code:<module>.<NAME>", "side": "render" | "export",
 "group": 1-5, "value": 0.05, "default": <LuxCore's default or the plainest form>, "defaultSource": "...",
 "source": "<doc § or decision row, date>", "fittedOn": ["example7", ...] | null,
 "test": "off-run" | "none", "verdict": null | "kept" | "dropped" | "kept-feature", "evidence": "<run folder>"}
```

Groups (BL-135's four, plus one):
1. **Translation** LuxCore cannot decide: SH3D's unit-less light power, its colours and shininess into LuxCore's
   materials, the ceiling light's shape. Source: SH3D's own code (`vendor/...:LINE`) or a SunFlow calibration.
2. **Photo stage** from photography practice: the tone curve, the meter, the white balance. Source: a standard or a
   textbook (ISO 2720 meter, CIECAM02 degree of adaptation, PBR Neutral).
3. **Noise against time**: presets, the clamps, OIDN's sharpness, the night sample factor, the Sobol bucket. Source: a
   measured trade-off on the whole pack.
4. **Fitted** from verdicts or measurements on specific scenes. These are rendered off (§5).
5. **Not a render setting**: `checks.*`, `client.*`, `alignment.*`. Listed, not tested.

Settings written in the code move into `config/tunables.json` first, under a new block per module, so every render
setting lives in one file. The candidates found on 6 Dec (the plan's first task lists them all, by reading every
module of `render-core/sunroom_render/`):
- `engine.py`: `sampler.sobol.bucketsize` 1, the four equal `path.pathdepth.*`, no `lightstrategy` (LuxCore default:
  recorded, nothing to move).
- `materials.py`: `DIELECTRIC_F0`, `ks = sqrt(factor) / 2` for `KHR_materials_specular`, `archglass` vs `glass`
  (a mapping rule, group 1, recorded with its source; not a number to move).
- `sky_layers.py`: `SETTLE_*`, `REBASE_RADIUS_PX`, `SUN_MARGIN_PX` (the painted sky's detection thresholds).
- `white_point.py`: `_COVERED`, `_TOP_PERCENTILE`, `_FADE`.
- `scene_loader.py`: `SKY_TEXTURE_GAMMA` (sRGB, group 1, a standard), `REVERSED_COPY_OFFSET_M`.
- `lamps.py`: `INSIDE_GLASS_MIN`, `OPEN_SHADE_MISS_MIN`.
Pure numerics (ray epsilons, search tolerances, the CCT method's constants, file-format magic numbers, the dither seed)
are listed as group 5 with the reason and not moved.

**A first sort** (to be checked against each setting's own source in the plan's first task; a setting whose source the
docs do not give is group 4 until shown otherwise):
- Group 1: `lightUnits.*`, `ceilingLight.*`, the material mapping, `SKY_TEXTURE_GAMMA`, `sky.textureNightFactor`.
- Group 2: `tone.key`, `tone.adaptation`, `tone.whiteBalanceDegree`, `tone.luminanceFloor`; `tone.referenceLuminance`
  (measured on the golden day homes: re-measured in §6).
- Group 3: `presets.*`, `render.radianceClamp` (chosen by light loss on the pack), `render.denoiseSharpness`,
  `sampler.sobol.bucketsize`, `render.panoramaDenoisePad_px`.
- Group 4 (fitted, rendered off): `roughnessFloor`, `sky.textureGain`, `render.radianceClampNight`,
  `render.nightSampleFactor`, `tone.skyBounceDuvMax`, `tone.skyBounceMoveMax`, `tone.albedoFloor`,
  `tone.directLightFloor`, `tone.meterMinShare`, `tone.neutralAlbedoRatioMax`, `lamps.bulbMeshRadiusFactor`,
  `lamps.sitsOnGlows`, `lamps.bulbFraction`, `lamps.bareMissMin`, `lamps.coverGlassMin`, the `SETTLE_*` family,
  `sky.elevationFactors` / `sky.twilightFactors` (sourced, LuxCore's sky model and USNO: expected to move to group 1 on
  their sources).

**Feature or number.** A group-4 setting that switches a feature a requirement asks for (the lamp glow, `lamps.glow`;
the painted sky) is not turned off; the feature is `kept-feature`. Its fitted numbers are each set to their plainest
form (e.g. `bulbMeshRadiusFactor` large enough that every mesh a light sits on glows, or `sitsOnGlows` 0) and tested
like any other.

**What "default" means** for each group-4 setting is written in the ledger with its source, in this order: LuxCore
2.10's own default (names checked in the `.so`, memory: research LuxCore capabilities); else the setting's absence
(the code path off: `roughnessFloor` 0, `render.radianceClampNight` = the day clamp, `render.nightSampleFactor` 1,
the sky bounce's pull off); else the value from a source outside the pack. Where none exists, the ledger says so and
the setting is tested at the plainest value the builder can justify, recorded as the builder's call.

## 4. The rule a fitted setting must pass (Suhayb's choice A, 6 Dec)

A group-4 setting **goes back to its default** unless, with it at its default, **at least two homes** show a defect,
and at least one of those homes is **not one it was fitted on** (`fittedOn`).

**A home is a home file, not a case.** Example7 and its nine variants (night, dusk, low sun, twilight, lamps, pendant,
lenses) are one home; so are Modern Flat's four and Alps Hotel's two. `fittedOn` lists home ids. A setting whose records
do not say which scenes it was fitted on is taken as fitted on every pack home (the strict reading, so the rule cannot
be passed by default): it can only be kept by a defect on an off-pack home plus one more home.

A defect is either:
- a **mark** of `compare.py --summary` that passes today and fails at the default (the marks are the gate's, `checks`
  of `config/tunables.json`), on that home; or
- Suhayb's **blind pick**: on a pair (today, default) of the same home, shown side by side with sides hidden, he picks
  today's as the one that looks right. The pair has a third answer, "They look the same" (the generated bank needs it;
  `verdict_page.py` gains it for this bank only). A pick for the default, or "the same", is no defect: the rule keeps
  a fitted setting only on evidence.

He is asked only where the pair differs visibly (on the off-pack homes most marks have no box, `wallB`, window clip and
night-over-day being pack-only, so his picks carry most of the evidence there; §7): at least 1 % of the frame's pixels differ by more than ΔE2000 3 in the
toned 8-bit images (my call: ΔE00 above about 2.3 is a just-noticeable difference; 3 and 1 % leave out dither and
denoiser jitter; the plan's first off-run measures two seeds of the same setting to confirm that the threshold sits
above seed noise, and raises it if not). A pair below the threshold counts as "no defect" without asking.

A setting that fails the rule but whose default makes a **mark fail on two homes** is not dropped silently: the ledger
records the conflict, and the setting goes to Suhayb as one plain question (keep or drop, with the two pairs shown).

**The interaction run.** After the one-at-a-time runs and the wall cap (§6), one run with every dropped setting at its
default together, compared with a **cap-only run** (today's settings plus the cap; one extra run, about 15 min), so the
cap's own effect is not mistaken for an interaction. If it shows a defect (by the same rule) that no single run showed, the settings that interact are found by halving the
set, and the result goes to Suhayb before any is restored.

## 5. How it is built (approach 1, Suhayb's choice, 6 Dec)

### 5.1 Overrides without a new install
- **Renderer flag `--tunables FILE`** (tools only, like `--dark-glow`): a JSON of dotted keys and values merged over the
  loaded tunables for this process. It is part of the scene cache fingerprint (`scene_cache.py`) when the CLI serves
  one; the protocol cannot ask for it. Renderer 0.8.2 (tools only, no protocol change). The code constants moved into
  `config/tunables.json` (§3) ship in 0.8.2 at their current values, so 0.8.2 renders exactly as 0.8.1 (a test renders
  one package with both and compares `final.npz`); the gate's preflight (0.8.1 or later) is unchanged.
- **Export-side settings** (`lightUnits.*`, `ceilingLight.*`, `sky.textureGain`) cannot be overridden in the renderer:
  the review tool writes a copy of the package with the value applied. `sky.textureGain` is the package's
  `environment.sky.texture.gain`; a `lightUnits` factor scales each light's power in the copy (the conversion is
  linear, `docs/scene-contract.md`); `ceilingLight.*` needs a re-export, so it is reviewed only by its source (group 1),
  not off-run (builder may re-export if a source is missing).
- `compare.py` gains `--tunables FILE` and `--tag WORD` passed through to every render, so its run folders, reports and
  marks work unchanged (`compare\<time>-<tag>\`).

### 5.2 The review tool
`plugin/tools/settings_review.py`:
- `ledger` — validates `config/settings-ledger.json` against `config/tunables.json` and the code (every tunables key
  and every listed code constant has exactly one record; every group-4 record has `default`, `defaultSource`,
  `fittedOn`; every record has a `source`). Run by `check` in Gradle and by the pytest suite: a new tunable without a
  ledger record fails the build (this is G5's enforcement).
- `run [--keys K,...]` — the baseline run (today's values) once, then one `compare.py --tunables` run per group-4 key
  (or per key family, §3), over the pack plus the off-pack homes, at Standard, with `--measure`. Resumable: a key whose
  run folder is complete is skipped. Writes `compare\settings-<time>\` with a `review.json`.
- `judge` — per key: the marks that flip (`--summary` of the key's run against the baseline's), ΔE00 per home, the
  homes above the visible threshold, and the rule's outcome where it is already decided by marks.
- `pairs` — writes a generated question bank (the format of `plugin/tools/eye_questions.json`, kind `pair`, plain
  question "Which picture looks more like a real room?", whole frames, sides by the existing SHA-256 bit) for every
  (key, home) pair above the threshold, and builds `verdicts.html` from it with `verdict_page.py --bank`. Suhayb's
  answers come back through the existing download and `eye_questions.py import`-style merge, into `review.json`.
- `apply` — writes the verdicts into the ledger and the dropped settings' defaults into `config/tunables.json`, then
  starts the interaction run.

### 5.3 The off-pack homes
`bedroom`, `factory-house`, `modern-office` are fetched with `golden/fetch.py --all` and become comparison cases with
`-Dsunroom.compare.noSunflow`. `Small-flat-35mq` goes into the git-ignored `golden/local-scenes.json` as a frozen copy
(`freeze_home.py freeze`, as rent-A9). Each off-pack home renders with its own camera, by day and by night where it has
lamps (the night variant as the pack's `-night` cases build theirs), so the night settings meet homes they were not
fitted on. None of them joins the gate's pack: they are review homes (`config/gate-criteria.json` unchanged).

**The second view** (Suhayb, 6 Dec). Every case so far is seen through the same camera, so a setting can be fitted to
a view as much as to a home. Each off-pack home is therefore also rendered, by day and by night, from a second camera
set by a rule fixed before anything is rendered, never picked by looking at images: in the largest room (by floor
area, at least 4 m², on the stored camera's level) other than the one the stored camera stands in, facing the room's
side with the most window width (the longest side when it has no window), from 85 % of the room's depth away from
that side, at eye height 160 cm, level, with the stored camera's field of view. The pack's cameras do not change: the
gate compares each case with its previous run, the accepted figures and the crop boxes are measured on those frames,
and the SunFlow references are cached per case. A second view is the same home for rule A (a home is a home file), so
it adds evidence on that home, never a new home.

### 5.4 Shipping the result
The new defaults ship as renderer 0.9.0 (`MIN_RENDERER` stays "0.8.0" unless the protocol changes; it does not). If
an export-side value changed (only through §6's recalibration), plugin 0.4.1. CLAUDE.md's rows for the renderer, GPU
Photo and the tools are updated in the same plan.

## 6. BL-130 and the one recalibration (end of the review)

- **The wall cap.** `materials.py` passes `baseColorFactor` to `kd` uncapped, so SH3D's white (1, 1, 1) loses no light
  per bounce. Proposed: an opaque material's `kd` is scaled by `min(1, cap / max(channels))`, so a colour brighter than
  the cap is scaled down **keeping its hue** (a clamp per channel would turn cream (1, 1, 0.855) grey), darker colours
  are untouched, and a texture's map gets the same factor through a LuxCore `scale` texture. `materials.albedoCap` in
  `config/tunables.json`, group 1, source: the light reflectance value of white interior paint, 0.8 to 0.9; value
  **0.85** (the middle; my call, the builder records the reference). Glass, mirrors and unlit materials are untouched.
- **What moves with it**, checked once on the new base after the cap:
  - `lightUnits.kPoint_W` **stays 240 W**: it is a real bulb's strength (contract §8, "a familiar bulb"; Plan 3 kept
    it), not a fit to SunFlow, so a darker wall makes the room darker, as a real room would, and the automatic
    exposure answers it. BL-130's note that the light units were calibrated with 100 % walls holds only for
    `kCeilingFactor`.
  - `lightUnits.kCeilingFactor` is a **ratio** (ceiling light against a point light of the same P, matched to SunFlow
    within 0.3 % on floor and wall, contract §8). Both lights meet the same capped walls, so the ratio should hold:
    `compare.py --calibration` re-checks it, and it is re-fitted only if the ratio moves by more than 1 %. SunFlow's
    side is not rebuilt with capped colours.
  - `tone.referenceLuminance` (the median incident reading of the golden day homes) is measured again on the pack's
    day homes only. The off-pack homes stay out of it, so they stay unfitted for later reviews.
  The `grain`, L̄ and `whiteWall` bars are re-read, not re-fitted: a bar that a home now misses goes to the ledger of
  accepted marks (`config/gate-accepted.json`) only on Suhayb's word.
- **Order:** the cap goes in after the one-at-a-time runs and before the interaction run, so the interaction run is
  also the first run on the new base and the base the later groups start from.

## 7. Where Suhayb comes in

- Approving this design and its plan.
- One round of blind pairs on the verdict page, only pairs above the visible threshold. On the off-pack homes his
  picks are the main evidence: no measured boxes are added for them (Suhayb, 6 Dec, choice A over adding a wall and a
  window box per home). Worst case about 15 setting families × 4 homes, by day and night, 60 to 90 pairs; most tone
  thresholds are expected below the threshold. Pairs are ordered biggest difference first, at most 40 an evening. The second views do not
  add pairs: one pair is asked per setting, home and time of day, from whichever view differs most.
- Keep-or-drop questions for settings in conflict (§4), one plain question each.
- The wall-cap value if he wants other than 0.85.
- The ledger's verdicts are shown to him before the defaults change in `config/tunables.json`.

## 8. The order of P2-9 after the review

Detailed after the review's results, because the review may move them (each gets its own short design then):
1. **White balance** (BL-103, BL-104, BL-140, BL-109's patch colour; BL-132 reopening the 24 Nov day rule is
   Suhayb's call there).
2. **Bounced light** (BL-130's remainder: IQ6, Tiny Flat's green, EX1; the cap itself is in §6).
3. **Window view and the painted sky** (BL-141, BL-113).
4. **The small items** (BL-142 LT1, BL-143 IQ4, BL-144 IQ8, BL-095 TH-50).
Then P2-9's checkpoint and the gate.

## 9. Approaches considered

1. **One setting off at a time, then one interaction run (chosen, Suhayb 6 Dec).** Each fitted setting judged on its
   own effect; reuses `compare.py`, its marks and the verdict page; about 15 runs × about 15 min with the off-pack homes,
   about 4 h of GPU, overnight.
2. **All off at once, then add back.** Fewer renders, but several defects appear together and cannot be put down to
   one setting, and Suhayb would judge frames in which everything changed.
3. **The full gate once per setting** (`gate_check.py` on a branch). About 38 min a setting, most of it in steps that do
   not change between settings (build, Windows tests, calibration).

How a setting earns its keep: **A, source first, eye only where visible (chosen, Suhayb 6 Dec)**; B, his eye on every
setting (about 30 pairs, robust, costs his time); C, marks only (cheap, but some marks were set on the same scenes).

## 10. Left to the builder

- The exact family grouping of the group-4 keys for the runs (keys that only act together share one run).
- Which LuxCore defaults apply, checked against LuxCore 2.10's sources or the `.so`.
- The ΔE00 implementation (colour-science is not a dependency; a numpy CIEDE2000 with its published test pairs).
- How the generated pair bank feeds `verdict_page.py` (a `--bank` already exists).
- Test names carry BL-135 and, where a criterion applies, its AC id (AC-41-2 for the pairs, AC-24-1 for the gate).

## 11. Calls made in this design (for Suhayb to check)

- Thresholds and `checks.*` are out of the review (group 5).
- A feature a requirement asks for stays; only its numbers are reviewed.
- The visible threshold: 1 % of pixels above ΔE00 3, confirmed against seed noise.
- The wall cap scales by the brightest channel (keeps hue), value 0.85, textures included.
- `ceilingLight.*` reviewed by source only (a re-export per value is costly).
- Off-pack homes are review homes, not gate cases, and stay out of `referenceLuminance`.
- Each off-pack home also gets a second camera, set by a fixed rule (amended 6 Dec); the pack's cameras stay.
- A home is a home file; a setting with no recorded fit is taken as fitted on every pack home.
- Pairs get a third answer, "They look the same", which counts as no defect.
- A cap-only run is the interaction run's baseline.
- `kPoint_W` stays 240 W; `kCeilingFactor` is re-checked as a ratio, re-fitted only if it moves by more than 1 %.
- The code constants move into `config/tunables.json` in renderer 0.8.2 at their current values.
