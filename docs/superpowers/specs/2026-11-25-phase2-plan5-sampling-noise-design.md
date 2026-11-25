# Phase 2 Plan 5: the denoiser stops putting noise back, and three lamp-loading fixes (short design)

Date: 25 Nov 2026. Status: **approved by Suhayb on 25 Nov 2026.** Size: a small plan (one renderer setting, three robustness
fixes, one comparison run with verdicts). Requirements: UC-20, AC-20-1, IQ1–IQ3 of `docs/look-rules.md`, AC-11-4 (the
lamp items), TH-05 (Stop), TH-13/TH-52 where marks are read. Evidence folder (Windows, not in git):
`%LOCALAPPDATA%\Sunroom\compare\plan5-trial-20261125-212843\` (`results.md`, `results.json`, `scripts\`, `crops\`, and
`notes\`: the LuxCore research `luxcore-research.md` and the dot diagnosis of run `20261125-024031`).

## 1. Intent and why

Suhayb sees **white dots when he zooms on sofas, walls and window frames** (his words, 25 Nov). That is what “fixed”
means: at full size, no white dots on those surfaces. IQ2 (bright dots) passed in Plan 4 only as “no more than 0.4.0”;
IQ3 (denoiser blotches, smeared fabrics) failed on 23 Nov and was not judged again.

What the brainstorm found (25 Nov):

1. **Where the dots come from** (diagnosis of run `20261125-024031`, no rendering). On walls, at night and in Modern
   Flat by day, the dots are single-pixel fireflies in the raw *indirect diffuse* light (Example7 at night: 1,187 of the
   wall box's 1,201 dots). The denoiser cuts each about tenfold but leaves it more than 16 codes above its neighbours.
2. **Why the denoiser leaves them** (LuxCore source, then checked here). LuxCore 2.10.1's `INTEL_OIDN` image-pipeline
   plugin has `sharpness`, **default 0.1**, which blends 10 % of the raw, un-denoised pixel back into the output
   (`out = denoised + sharpness × (raw − denoised)`; added in LuxCore commit 9fa0e136, 2020). Checked on one film in WSL:
   the shipped output is OIDN's plus 0.1 × the raw difference, fit 0.1000. So every firefly returns at a tenth of its
   strength. BlendLuxCore sets it to 0.
3. **The GPU trial** (renderer 0.5.0, run through its own Python with patched settings; Standard; Example7 and Modern
   Flat, day and night; seeds 11 and 12; 26 renders, 10.6 min of GPU). Dots > 16 codes, mean of the two seeds:

   | Case | Whole frame today → `sharpness` 0 | Walls (light flat albedo) | Sofa box |
   | --- | --- | --- | --- |
   | `example7` | 13,248 → 9,919 | 1,584 → 1 | 697 → 610 |
   | `example7-night` | 15,808 → 4,516 | 6,102 → 20 | 466 → 128 |
   | `modern-flat` | 28,458 → 6,680 | 13,891 → 7 | 3,364 → 1,706 |
   | `modern-flat-night` | 17,010 → 9,134 | 2,168 → 3 | 6,503 → 5,380 |

   - The 8 × reference renders (seed 21, `sharpness` 0) count 4,670 (`example7-night`) and 7,244 (`modern-flat`): what
     remains with `sharpness` 0 is at the reference's level. It is real detail that the dot rule also counts (thin bright
     edges, folds, weave): 55–67 % of those dots sit on the same pixel at both seeds, against a 2–4 % base rate. The
     window-frame dots (62 %) are this kind.
   - The one real noise left is **shine speckle on dark leather at night**: of the 178 no-spike dots on Example7's night
     sofa, 160 carry an `INDIRECT_GLOSSY` spike and 1 % repeat across seeds.
   - **Fabric detail improves:** on textured sofa patches the correlation with the reference rises from 0.78 / 0.82
     (today) to 0.97 / 0.95 (`example7-night` / `modern-flat`); the high-pass amplitude is 0.92–0.97 of the reference's
     (today 1.15–1.19: noise, not detail).
   - **Unchanged:** blotchiness in smooth areas (within ±0.07 codes of today's against the reference), the light (mean
     luminance within 0.25 %), render time.
   - **Early adaptive sampling** (noise map from 8 spp on a gamma-2.2 pipeline) runs, but adds nothing over
     `sharpness` 0 alone on dots, detail or blotchiness.

## 2. Goals

1. The denoised image no longer blends the raw film back in: `sharpness` 0, as a value in `config/tunables.json`.
2. Three robustness fixes from Plan 4's final review (`docs/superpowers/plans/2026-11-22-phase2-plan3-backlog.md`,
   “From Plan 4”):
   - **Stop during lamp planning.** `_add_lamps` (`render-core/sunroom_render/scene_loader.py:261`) asks `should_stop()`
     between `plan_lamps`, `plan_glows` and each glow it defines, and raises `LoadStopped`, as the rest of the load does
     per texture and per primitive.
   - **A lamp-planning error costs the glow, not the render.** If `plan_lamps` or `plan_glows` raises (anything but
     `LoadStopped`), the scene is built without the glow, as `lamps.glow` 0 builds it, and a note says so.
   - **A mesh glows as a bulb only when it is bulb-sized** (`lamps.py:298, 316`, `_bulb_glows`). A mesh a bulb-kind
     source sits on becomes its bulb only when its bounding radius is at most a configured multiple of the light's
     `radius_m`; otherwise the source gets the sphere bulb the code already draws for a source on a mesh that does not
     glow. The multiple is a new `lamps.*` tunable.
3. One comparison run on renderer 0.6.0 and Suhayb's verdicts at full size, against Plan 4's run as GPU before.

## 3. Non-goals

- The blotches (IQ3) beyond judging them again. If IQ3 still fails, it goes back to the backlog with the next tools
  named in the research (PhotonGI's indirect cache, which needs the CPU helper threads GPU jobs turn off; a firefly
  pre-filter before OIDN, such as BCD's spike filter or LuxCore's `firefly.sigma`, which is newer than 2.10.1).
- More samples, a noise-based halt, early adaptive sampling, preset changes: the trial shows they buy nothing for the dots.
- A dot filter before or after the denoiser: it would now mostly hit real edges and weave.
- The clamps (`render.radianceClamp`, `render.radianceClampNight`). Loosening the night clamp to give small bulbs back
  their brightness becomes a backlog trial (§7).
- The glow's brightness, lamp coverage, the `cw1` mark, lenses, the Phase 2 gate; any change to the plugin (0.3.0), the
  protocol (v1) or the exporter.

## 4. Anti-goals (a failure even if the dots go)

- Real bright points lose their punch: bare bulbs, lamp glows and glints (EX5, TM3, MT10, MT5) must look as they do in
  0.5.0.
- Fabric, wood and texture detail turns waxy or smeared (IQ3, MT9, MT11).
- The light changes: each case's mean luminance stays within 1 % of Plan 4's run, and the accepted misses do not move
  past their accepted values by more than noise.
- Renders get slower, or a Stop takes longer than TH-05.

## 5. Approaches

| Approach | What it trades | Taken? |
| --- | --- | --- |
| **`sharpness` 0** (the OIDN plugin stops blending the raw film back) | Free in time; the trial shows no detail loss and no change in light; the risk is real bright points, checked in §6 | **Yes** (Suhayb, 25 Nov, “go ahead”) |
| More samples, or a noise-based halt | Costs render time; the dots left after `sharpness` 0 are in the 8 × reference too, so time buys nothing against them | No |
| A firefly filter before or after the denoiser | A code change; would now mostly remove real edges and weave; the leftover night-leather shine is small | No (backlog) |
| Lower clamps | Costs light (the night clamp already cuts small bulbs to 6–9 %) | No |
| Early adaptive sampling | Ran in the trial; no gain over `sharpness` 0 | No |

## 6. Decided

- **The setting:** `render.denoiseSharpness` = **0.0** in `config/tunables.json` (a tunable, not a threshold: it is a
  renderer setting, as the clamps are), set as `film.imagepipelines.<LINEAR>.0.sharpness` in `engine._settings` when the
  job denoises. Previews (not denoised) and stopped jobs (raw film, R17) are unchanged.
- **Renderer 0.6.0** (my call: the final image changes); the plugin stays 0.3.0 and `MIN_RENDERER` stays “0.3.0”.
- **Verification round:**
  - The usual checks on Windows (`win_e2e.py`, `m3_check.py`, `m3_check.py --golden`): times, Stop and VRAM as before.
  - The comparison: Plan 4's 14 cases (SunFlow and YafaRay references cached) and the calibration run, `compare.py
    --summary RUN --previous 20261125-024031`, the look pages with `--previous 20261125-024031` (GPU before = 0.5.0).
  - A measured guard for the anti-goals: per case, the mean luminance against Plan 4's run, and in the lamp cases and
    the calibration lamp homes the brightness of the bulb and glow pixels against their 0.5.0 values.
  - The dot count the brainstorm used (a pixel more than 16 codes above its 5 × 5 median), whole frame and on light
    flat-albedo surfaces, reported per case by `compare.py --summary` **without a mark**; a bar is proposed in
    `docs/requirements/review.md` §7 for Suhayb to take into the workbook or not.
- **Verdicts at full size**, each against GPU before: IQ1, IQ2, IQ3, MT9, MT11, MT5, and TM3, EX5 and MT10 for the
  bright points. Asked as in Plan 4 (rule ID, what to look at, pass and fail in one line each, the page's full Windows
  path).
- **Execution:** subagent-driven, on a worktree branch `phase2-plan5-sampling-noise`, merged into `main` only on
  Suhayb's OK.
- **Records:** a `docs/decisions.md` row (the setting, why, the alternatives); `docs/scene-contract.md` §9 (denoising)
  and §13 (“Night grain”); the renderer rows of `CLAUDE.md`; a “Plan 5” section in `docs/phase2-log.md`; the backlog
  items marked done or added (§7). The LuxCore research goes into git as
  `docs/audit/2026-11-25-luxcore-noise-tools.md`, with a status line saying which claims come from source and which from
  search snippets.

## 7. Left to the builder

- The value of the bulb-size multiple: measured on the golden packages so that every mesh that glows as a bulb in
  Plan 4 still does (MT10 passed on them), with margin; recorded in `docs/decisions.md`.
- The wording of the lamp-planning note, and which exceptions it catches beyond `LoadStopped`.
- The tests (WSL, CPU): the setting reaches the OIDN pipeline (for example, two pipelines on one film, as the
  brainstorm's check did); a firefly on a fixture survives at 0.1 and not at 0; a Stop raised at each lamp-planning
  step; a planning error that leaves a scene without glow and a note; an oversized sits-on mesh that gets a sphere bulb.
- Backlog items to add: the night-leather shine speckle (`INDIRECT_GLOSSY`); a trial of a looser night clamp now that
  the denoiser no longer puts fireflies back; IQ3's next tools if it fails again; the LuxCore release that carries
  `firefly.sigma`.
