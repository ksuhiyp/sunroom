# Requirements review (Phase 0)

Read from `requirements.md` (generated from the workbook) on 16 Nov 2026, after verifying the
audits against `vendor/` and drafting `docs/scene-contract.md`. **Suggestions only**: the `.xlsx`
is Suhayb's; nothing here changes it. IDs in brackets are proposals.

## 1. Criteria that cannot be tested as written

| AC | Problem | Suggested fix |
| --- | --- | --- |
| AC-01-1 | Rescoped by Suhayb on 16 Nov 2026: the full matrix (4 homes × 3 engines × 3 sizes) was projected at 10–12 h, and only Example7 at 1024 px feeds a decision (AC-21-2, TH-08). Ran: Example7 at 1024 px with all three engines, plus all four homes at 360 px (10 renders). The 2018 site figures are not a substitute: different CPU (~5× slower) and an OBJ-plus-scripted-lights scene | “Example7 at 1024 px with SunFlow level 3, level 4 and YafaRay on the target machine; other golden scenes at 360 px” |
| AC-02-1 | Phase 0 has no exporter yet (that is Phase 1), so “the example home exported to the scene contract” cannot exist at the P0 gate | P0: export the example home with SH3D's built-in OBJ export, add lights by script, render with `pyluxcore`. Keep this AC's contract wording for a P1 re-run |
| AC-02-1, AC-09-2 | TH-24 (8 GB minimum VRAM) is attached, but the Then clause has no VRAM limit to compare against | AC-02-1: “VRAM used ≤ TH-24” or drop the threshold. AC-09-2: “a scene needing more than the GPU's VRAM” (TH-24 is not what triggers it) |
| AC-02-2 | “the two images agree visually”: no pass/fail rule | “SSIM ≥ [TH-13b] at equal samples and seed”, or name it a Golden image review |
| AC-05-1 | “exactly the requested width × height” contradicts the fisheye and spherical rules in the same sentence | “width as requested; height as requested for pinhole and normal, = width for fisheye, = width / 2 for spherical (G13, TH-25)” |
| AC-05-2, AC-15-1 | “align within 2 px” on a Golden image review needs a measurement method | Pinhole lens only; compare edge maps of the GPU image and SH3D's off-screen 3D view at 1024 px; 95th-percentile edge distance ≤ TH-09. Make it an Automated test. As built (Phase 2 Plan 2, `AlignmentWinTest`): AC-15-1 scores only the checker pattern's edges (the 3D view's edge pixels with no colour around them: the floor is the only grey area there); every edge is logged, not asserted, because the “strongest 5 % of edges” rule depends on the scene's content (the checker's edges and their reflections push the wall and box edges out: p95 6 to 7 px from those, 1.4 px on the pattern) |
| AC-06-1 | The first preview cannot arrive while kernels compile or the scene loads | “after the first preview frame, refreshes at least every TH-04” |
| AC-07-1 | “GPU memory is released” conflicts with keeping the scene resident between renders (R&D, Integration) | “frame buffers released; sidecar VRAM returns to its idle baseline within TH-05”, or say the sidecar exits |
| AC-10-2 | “units are metres, Z-up” clashes with glTF's mandatory Y-up (scene contract flag 1). G1 is not visible in the output as written | “SH3D_render values and data under `SH3D_world` are metres, Z-up”; G1: “a flat wall exports the unsubdivided triangle count” |
| AC-11-1 | Image similarity on noisy path-traced renders is fragile; a light that is off should not reach the renderer at all | Make it an exporter unit test: “no light entry and no emissive material for that light” (G10, T1). Keep the image check as a golden review |
| AC-12-1 | Measuring shadow direction in an image needs a defined scene | Test scene: one vertical pole on flat ground, top camera; measure the shadow line angle. Add an export-level check of `sun.direction` against the compass azimuth |
| AC-12-2 | TH-11 is labelled radians, but the code compares **sin(elevation)** with −0.075 (APR:282–283, PR:525) | Reword TH-11 (see section 2); the test itself is fine |
| AC-15-2 | “matte ones show none” (no highlights): a physically based matte surface still reflects a little at grazing angles | “matte ones show no distinct specular highlight” |
| AC-15-3 | “unaffected by scene lights” does not say whether unlit surfaces may light others | Add “and do not illuminate other surfaces” (scene contract §5) |
| AC-16-1 | Lens radius 1 has no unit; “unless overridden” has no mechanism named | “focus 250 cm and lens radius 1 cm (PhotoRenderer.properties), unless overridden by system property”; automate it on the export |
| AC-19-1 | Hidden levels are not mentioned; SH3D also requires the level to be visible (PR:307–308) | “each room with a visible ceiling **on a visible level**” |
| AC-20-1 | A 4× sample reference is still noisy, so SSIM 0.98 measures reference noise as much as denoiser quality | Reference = converged render (≥ 16× samples, or ≥ 4096 spp); threshold [TH-13c] set from Phase 2 data |
| AC-24-1 | No GPU CI runner exists in the POC; OptiX is not bit-deterministic, so fixed SSIM on noisy images flakes | Note dependency on a GPU runner; compare denoised renders at fixed seed and samples; threshold [TH-13a] |
| AC-26-1 | Two criteria in one (acceptance time and resumable upload) | Split into AC-26-1 (accepted within TH-15) and [AC-26-3] (upload resumes) |
| AC-26-2 | L4 in the cloud vs RTX locally: different GPUs give different noise | Same as AC-24-1: denoised, fixed seed, own threshold |
| AC-27-1 | Waiting 24 h to test link lifetime is impractical | “the link's expiry is set to TH-19”, checked on the presigned URL |
| AC-28-2 | TH-20 is a derived cost, not a pass/fail threshold; the AC is about storing the formula | Remove the threshold link; test “stored cost = GPU s × TH-21 / 3600” |

## 2. Thresholds I think are wrong

| TH | Now | Problem | Suggestion |
| --- | --- | --- | --- |
| TH-11 | −0.075 rad | It is a sine, not an angle (APR:282–283); the angle is −0.07507 rad | Parameter “sin(sun elevation) below which the sun is off”, value −0.075, unit none. Same behaviour |
| TH-13 | 0.98 SSIM for four different checks | One number for light-off (AC-11-1), denoise (AC-20-1), regression (AC-24-1) and local vs cloud (AC-26-2). 0.98 is tight for path-traced noise across GPUs | Split into [TH-13a] regression, [TH-13b] same-engine GPU/CPU, [TH-13c] denoise; set values from Phase 2 renders (start at 0.95) |
| TH-08 | 120 s placeholder | Phase 0 measured SunFlow level 4 at 248.1 s and the GPU at 18–25 s for Example7, 1024 px (`docs/phase0-results.md`) | **25 s**, status Measured; keeps TH-07 (10×) satisfied |
| TH-16 | 120 s cold-start overhead | A scale-to-zero spot GPU must boot (~1 min) and pull a multi-GB CUDA image (minutes) before rendering | Measure in P4; expect 3–5 min cold, or keep one warm worker during business hours (conflicts with TH-26) |
| TH-24 | 8 GB, “pending your GPU model” | GPU is now known: RTX 3070 Ti, 8 GB, driver 621.01. Value stands; meaning varies per AC (min supported vs. used) | Mark Verified; fix the AC wording in section 1 |
| TH-25 | source PhotoPanel:829–836 | Exact lines are 829–835 | Update source |
| TH-20 | “Agreed”, derived from TH-29 | TH-29 is a placeholder, so TH-20 cannot be agreed yet. Also shows as 0.0153866666666667 in the AC table but 0.0154 in Thresholds | Status Proposed until TH-29 is measured. The AC sheet's Threshold column is a text formula (`INDEX(…)&" "&INDEX(…)`), so Excel writes the full float; wrap the value in `TEXT(…,"0.####")` |

## 3. Render Rules sheet: updates from the verified audit

`docs/audit/sunflow-tuning.md` has the details. Rows to update in the workbook:

| Rule | Where (7.6.1) now | Should be | Also |
| --- | --- | --- | --- |
| G6 | APR:456–505, PR:891 | APR:456–505, PR:891–895 | “within one geometry array, exact match” |
| G7 | APR:336–342, 389–394 | APR:336–342, 389–394, 439–444 | Non-indexed path was missing |
| G8 | PR:1228–1250 | same | “drops **all** normals / UVs of the geometry” |
| G12 | PR:525 | PR:525; APR:278–285 | “sin(elevation) > −0.075” |
| G13 | PR:582–598; PhotoPanel:829–836 | PR:582–598, 605–609, 626–627; PRP:47, 50, 62–63; PhotoPanel:829–835 | Tested by AC-05-1, AC-16-1 **and** AC-16-2 |
| T2 | tested by AC-11-2 | tested by AC-11-3 | AC-11-2 tests G10 (which shapes emit), not power |
| T4 | tested by AC-12-1 | AC-12-1 + golden review | AC-12-1 tests direction, not sun power |
| T6 | tested by AC-21-2 | golden review | AC-21-2 is a speed test |
| T7 | PR:440–442 | PR:440–442; PRP:39, 59 | Diffuse depth is a property |
| T9 | “Glass shader” | “untextured transparent → glass” | Textured transparency is T10 |

Proposed new rules (no AC needs rewriting, only the Tested by column):

| Rule | Name | Where | Tested by |
| --- | --- | --- | --- |
| [G14] | Generated UVs + texture transform | PR:792–796, 897–909; APR:291–296, 353–366 | AC-15-1 |
| [G15] | Only viewable items; skip lights on hidden levels | PR:227, 364–367 | AC-18-1 |
| [G16] | Point and mesh emission are exclusive per light | PR:365 | AC-11-2 |
| [G17] | Light positions follow model deformations | PR:368–430 | AC-11-3 |
| [G18] | Snapshot = clone with empty selection | PhotoPanel:797–800 | AC-05-3 |
| [G19] | Light-source location normalisation | PR:1446–1448 | AC-11-3 |
| [G20] | Camera pose and horizontal FOV (63° when 0) | PR:600–627; HomeComponent3D:1192–1196 | AC-05-2 |
| [T13] | Caustics photons | PR:445–452; PRP:42, 60 | — (Drop) |

## 4. Missing use cases

| Proposed | Phase | Priority | Use case | Why |
| --- | --- | --- | --- | --- |
| [UC-31] | P2 | Must | **Adjust exposure** after or during a render (brighter / darker, auto by default) | The R&D's top risk is “physically based looks different”; interiors lit by lamps come out dark without exposure control. Scene contract `imagePipeline` |
| [UC-32] | P1 | Should | **Diagnostic bundle**: one click saves logs, GPU info, versions and the exported scene for a bug report | AI-first debugging needs reproducible inputs; also needed for AC-09 failures |
| [UC-33] | P1 | Should | **Remember settings** (size, preset, lens overrides, output folder) per home or per user | Stock photo dialog does this via `HomeEnvironment` photo fields; users expect it |
| [UC-34] | P1 | Should | **Unsupported platform**: on macOS or a non-NVIDIA PC the plugin loads, explains why GPU rendering is off, and (from P4) offers cloud | SH3D runs on macOS; the `.sh3p` will be installed there. AC-04-2 covers the message but not the platform |
| [UC-35] | P3 | Must | **Licence notices**: plugin and installer show GPL, Apache-2.0 (LuxCore, OIDN) and NVIDIA notices | Required once anything is distributed (R&D, Licensing) |
| [UC-36] | P3 | Should | **Uninstall** plugin and sidecar cleanly, including kernel cache | UC-23 covers install and update only |
| [UC-37] | P1 | Should | **Two windows / two homes**: a second render while one runs is queued or refused clearly | SH3D opens several homes in one JVM; one GPU, one sidecar |
| [UC-38] | P2 | Could | **Stored points of view**: render several saved cameras in one batch | Common SH3D workflow; cheap once single renders work |
| [UC-39] | P2 | Could | **HDR output** (EXR) alongside PNG/JPEG | Lets users grade exposure themselves; cheap from LuxCore |

## 5. Workbook and process notes

- **Tunables.** Calibration constants (`K_POINT`, `K_CEILING`, efficacy, roughness floor) and
  preset sample counts are not thresholds but must not be magic numbers either. Suggest a
  Tunables sheet that feeds the same generated config as Thresholds (scene contract flag 5).
- **Golden scenes for UC-01.** AC-01-1 names “3 of Suhayb's homes”; they are not in `golden/`
  yet. The R&D's reference scene (SweetHome3DExample7) is **not** in the source: the source has
  9 other example homes as `Home.xml` files (`io/resources/examples/`, packed by the `examples`
  Ant target). Example7 must be downloaded from sweethome3d.com; say which one is “the example
  home” in AC-01-1, AC-02-1 and AC-21-2.
- **UC-01 harness.** Rendering SunFlow and YafaRay at fixed levels can be scripted against the
  built `SweetHome3D.jar` (`AbstractPhotoRenderer.createInstance` is public, APR:81), so
  AC-01-1 can be an automated benchmark rather than manual clicks. YafaRay needs a level too:
  AC-01-1 names levels only for SunFlow.
- **Phase tags.** AC-11-2 and AC-11-3 are P2 while UC-11 is P1; fine if intended (P1 = point
  lights only), worth a note in UC-11.

## 6. From Phase 1 Plan 3 (17 Nov 2026)

Found while building and measuring GPU Photo (`docs/phase1-log.md` M3–M5, `docs/phase1-gate.md`). Suggestions only.

| Item | Problem | Suggested fix |
| --- | --- | --- |
| AC-07-1 pass bar (ruling R5) | `review.md` §1 words AC-07-1 as “VRAM returns to its idle baseline”, but no threshold says how close or when. The bar in use, one VRAM reading taken 3 s after Stop that must be within 100 MB of the reading taken after the renderer's `hello` (whole GPU, `nvidia-smi`), lives in the `checks` block of `config/tunables.json` (ruling R-T7a), outside the workbook. Measured: 0 MB difference in every M1 and M3 run | Add two rows to the Thresholds sheet, e.g. [TH-31] “VRAM back within this of the post-hello reading after Stop”, 100 MB, and [TH-32] “read this long after Stop”, 3 s, both Measured; reword AC-07-1 to “… and the GPU's memory in use returns within [TH-31] of its idle reading [TH-32] after Stop”. Then the generator carries them and `checks` goes |
| AC-09-2 out-of-core pass | The Then clause allows “a clear out-of-memory message **or** an out-of-core render”, but does not say what makes an out-of-core render a pass, and TH-24 (8 GB) is not what triggers it (§1). On Suhayb's PC the NVIDIA driver's system-memory fallback renders a 9 GB texture scene out of core on the 8 GB card, so the message path is never seen there (ruling R-T7b). The out-of-core render is costly: free host memory fell to 15 MB, with about 30 s of heavy paging | “Given a scene whose textures need more memory than the GPU has, when it is rendered, then either a clear out-of-memory message is shown, or the render completes (out of core); in both cases SH3D keeps running, the home is unchanged and the next render works.” Attach no threshold, or a host-memory one for AC-22-1. Say in UC-09 that the outcome depends on the driver's “CUDA – Sysmem Fallback Policy” |

## 7. From the Phase 2 design (18 Nov 2026)

From `docs/superpowers/specs/2026-11-18-phase2-visual-quality-design.md` (§6.1, §6.2, §8). Suggestions only. Until the
workbook carries the thresholds, their bars live in the `checks` block of `config/tunables.json`, as R-T7a did for
AC-07-1.

| Proposed | Phase | What | Why |
| --- | --- | --- | --- |
| [UC-40] Render the same home again without waiting | P2, Must | “As a designer, I want a second render of an unchanged home to start without loading it again, so that I can try sizes and qualities quickly.” Trigger: Render on a home rendered before in the same SH3D session | Suhayb, 18 Nov: the same home rendered twice loads for about a minute each time. Measured: 47.8 s of Alps Hotel's 58.8 s is loading; on Windows LuxCore reads the renderer's PLY files about 28× slower than on Linux |
| [AC-40-1] | P2 | Given the largest golden home (Alps Hotel) on the reference PC, when it is rendered the first time in a session, then the scene loads within [TH-33] | First load is the wait every new home pays |
| [AC-40-2] | P2 | Given a home rendered before in the session and not changed since (camera, size and quality may differ), when it is rendered, then nothing is loaded again and the first preview shows within [TH-34] of Render | The wait Suhayb raised |
| [TH-33] | P2 | Scene load, Alps Hotel, reference PC: **10 s** (Proposed; 47.8 s in Phase 1) | Claude proposal, to confirm after Plan 1's measurement |
| [TH-34] | P2 | Render to first preview for an unchanged home: **10 s** (Proposed; about 5–7 s expected: export, GPU upload, first pass) | Claude proposal |
| UC-31 (from §4) | P2, Must | Adjust exposure: automatic by default, a brighter/darker control | Now in the Phase 2 scope |
| [AC-31-1] | P2 | Given a finished render, when nothing is adjusted, then the exposure is automatic, bright windows are not clipped to flat colour, and a lamp-lit night render stays darker than a day render but readable (golden image review). **As built** (Phase 2 Plan 2; `docs/scene-contract.md` §13 has the formula and how each figure is measured, `plugin/tools/compare.py --summary` computes them): on the comparison cases at 1024 × 768 Standard, (a) the day homes' GPU mean display luminance over SunFlow's has a median within 0.9–1.1; (b) each night render's mean display luminance is 35–70 % of its day render's; (c) the pixels with a channel at 255 inside a home's window boxes are at most 1 % of the image; then Suhayb's golden image review. Measured 20 Nov 2026: (a) 0.916, (b) 42.8 % (Example7) and 50.7 % (Modern Flat), (c) Example7 0 %, Tiny Flat **1.026 %** (missed: its sky through the window at the physical sky gain; accepted for Suhayb's review). Measured 21 Nov 2026 (Phase 2 look fixes, nine cases, `docs/scene-contract.md` §13): Task 6's final run (`20261121-021058`, tone 0.1275 / 0.818 / 196.151) (a) 1.085, (b) 35.9 %, 69.9 % and 35.1 % (the new ceiling-off pair), (c) 0 % and 0 %; after the fix wave (`20261121-043024`, tone 0.1275 / 0.82 / 208.13, derived again because the clean panes pushed (a) to 1.109 and Example7's pair to 34.8 %) **(a) 1.099, (b) 35.15 %, 69.91 %, 35.29 %, (c) 0 % and 0 %**: met, on a knife edge (0.1 points of margin); after its second round (`20261121-122319`, R22 and the day clamp 90000, the same tone values) **(a) 1.096, (b) 35.20 %, 69.89 %, 35.27 %, (c) 0 % and 0 %** | Phase 1: Tiny Flat's window clipped to flat yellow, Modern Flat dim; Suhayb, 19 Nov: night still looks like night |
| [AC-31-2] | P2 | Given a finished render, when the brightness control moves, then the image is re-toned without re-rendering within [TH-35], and Save writes the image as shown. **As built** (Phase 2 Plan 2): GPU Photo's Brightness row, −3 to +3 EV in thirds of a stop and **Auto** (0), an offset on the automatic exposure; moved during a render, the running job's next previews and its final image take it; kept per home for the SH3D session, never in the home. Measured on Windows (`GpuPhotoWinTest`, Example7 at 1024 × 768): `tone` → `toned` 0.146 to 0.192 s, the new image shown 0.188 to 0.240 s after the move, no new job | The control must be cheap to try |
| [TH-35] | P2 | Re-tone at 1024 × 768: **2 s** (Proposed; measured 0.15 to 0.19 s on the RTX 3070 Ti PC, about 0.75 s in WSL on a loaded CPU) | Claude proposal |
| [AC-20-2] (design §6.5) | P2 | Given a golden home, by day or at night, rendered on the GPU at Standard, 1024 × 768, when the render completes, then its image has at most [TH-36] isolated bright pixels (speckles: a pixel more than 96 of 255 above the brightest of its 8 neighbours; `ImageMetrics.isolatedBrightPixels`, logged as `speckles` by `m3_check.py --golden` and `clean_check.py`) and no grid pattern (`gridPeak` at most `checks.gridPeakMax`, 0.0074) | Design goal 3, “clean at Standard”; Suhayb saw white speckles on `rent-A9` (19 Nov). The 96 is the metric's definition: two adjacent fireflies, and most of the faint grain (32 to 64 levels above its neighbours), are not counted, so the bar is necessary, not sufficient, and the golden image review stays |
| [TH-36] | P2 | Speckles in a 1024 × 768 image: **at most 5** (Proposed; scale by pixel count for other sizes). Measured 20 Nov 2026, Standard, RTX 3070 Ti: the four golden homes by day through GPU Photo 0 each (`m3_check.py --golden`); Modern Flat and Example7 by day with the firefly clamp 0 (three renders each), without it 10.3 and 2.7; the final comparison run (`%LOCALAPPDATA%\Sunroom\compare\20261120-154127`): the five day cases 0, the night cases 635 (`example7-night`), 237 (`modern-flat-night`) and 195 (`rent-A9`, whose own time is 23:00): real white dots on walls and ceilings, the day clamp (`render.radianceClamp` 24158.1, in LuxCore's radiance units) sitting far above a night scene's fireflies (luminance 5 to 41 there). With the night clamp of the final fix wave (`render.radianceClampNight` 1600 for a package without sun; `...\compare\20261120-165039`): the day cases 0, **the night cases 385, 0 and 0**, so `example7-night` still misses the bar. `gridPeak` at most 0.0029 in every case. Measured 21 Nov 2026 (look fixes, day clamp 80000 since Task 6): Task 6's final run (`20261121-021058`) day 0, 5 (Modern Flat), 4 (with the ceiling light off), 0, 0, night 191 (`example7-night`), 0, 0, 0; golden through GPU Photo 0, 5, 1, 0; the fix wave's final run (`20261121-043024`) day 0, 5, 5, 0, 0, night 190, 0, 0, 0; `gridPeak` at 80000 on the fix wave's day packages 0.00012 to 0.00171; its second round (`20261121-122319`, day clamp 90000) day 0, 5, 6, 0, 0, night 196, 0, 0, 0, `gridPeak` at 90000 at most 0.00172 | Claude proposal from the first measurements (design §6.5) |
| [TH-13c] (from §2) | P2 | AC-20-1's similarity bar for the denoised High render against a reference at 4× its samples: **0.94** (Proposed; the value measured against an independent reference, rounded down to 0.01; a proposal until the workbook carries it). Measured on 20 Nov 2026 with `render-core/tools/denoise_check.py` on Suhayb's PC (RTX 3070 Ti, renderer 0.2.0, OptiX), Example7's comparison package at 1024 × 768: SSIM (luma, the `bench/lux/compare.py` formula) of High denoised against a reference rendered at another LuxCore seed **0.9436 to 0.9456** (five runs, seeds 1, 7 and 12345), without denoising 0.519 to 0.525 (`done.times.denoise_s` 0.0). Against a reference at the CLI's own seed it is 0.965 to 0.966, flattered: every CLI render has the same noise, so High's samples are the reference's first ones. Two 4× references at different seeds agree at only 0.972, so §1's converged reference (≥ 16× samples) would measure the denoiser rather than the reference's noise. The runs, the method and their folders: `docs/phase2-log.md`, Plan 2 (AC-20-1) | §1, AC-20-1 |
| [AC-20-3] (look fixes, 21 Nov 2026) | P2 | Given the night golden homes (`example7-night`, `modern-flat-night`, `modern-flat-night-ceiling-off`, `rent-A9`) and the day homes rendered at Standard, 1024 × 768, when the renders complete, then the largest night grain (`clean_check.grain`: the share of flat-area pixels that are bright dots; definition and limit in `docs/decisions.md`, 21 Nov) is at most [TH-37] times the largest day grain (`compare.py --summary`, `nightGrainOverDay`; the bar is `checks.nightGrainOverDayMax`) | Suhayb's Plan 2 verdict on `modern-flat-night` (“I still see white dots”), which `speckles` (a 96-level step) cannot see |
| [TH-37] | P2 | Night grain over day grain: **at most 1.0** (Proposed). Measured at Standard on the Windows GPU: Plan 2's final packages 1.52 (`example7-night` 2.81e-3, `modern-flat-night` 2.72e-3, the day maximum 1.85e-3); with night renders at 2.0 times the samples (`render.nightSampleFactor`) 1.05; the final run `20261121-021058` (look fixes) **1.0085**: night maximum `modern-flat-night-ceiling-off` 2.197e-3, `example7-night` 1.877e-3, `modern-flat-night` 2.96e-5, `rent-A9` 0; day maximum `modern-flat-ceiling-off` 2.179e-3. Missed by under 1 %, inside the figure's run-to-run spread of 5 to 10 %, at the factor's cap of 2.0 (night renders take 1.6 to 1.95 times as long). The day grain rose with the day clamp (80000), so the figure fell from 1.67 without the nights getting cleaner. After the fix wave (`20261121-043024`): **1.087** (`modern-flat-night-ceiling-off` 2.284e-3 over the day maximum 2.102e-3; the fixes do not touch the nights' grain, so this is the figure's spread, 5 to 13 % between runs); after its second round (`20261121-122319`): **1.119** (2.318e-3 over 2.072e-3) | Claude proposal; the value of the bar is the design's (§6.1: night no grainier than day) |
| [AC-20-4] (look fixes, 21 Nov 2026) | P2 | Given a day golden home rendered at Standard on the GPU, when the firefly clamp is applied, then it takes at most [TH-38] of the home's light, measured against an unclamped render of the same package (`clean_check.py` `lightLoss`: 1 − mean luma clamped / unclamped of `final.npz`, the pixels where the camera sees the sky picture left out) | Design §6.2: clean images must not cost daylight. Plan 2's step 6 found the clamp 24158.1 removing 13.7 % of Example7's light |
| [TH-38] | P2 | Light the day clamp may take: **at most 2 %** (Proposed; `checks.dayClampLightLossMax` 0.02). Measured 21 Nov 2026, Standard, RTX 3070 Ti: clamp 24158.1 (Plan 2) takes 18.40 % of Example7's, 17.64 % of Alps Hotel's, 4.47 % of Tiny Flat's, 2.19 % and 2.07 % of Modern Flat's (ceiling off, on); clamp **80000** (`render.radianceClamp` from Task 6 to the fix wave's first round; 90000 since its second) takes 1.87 %, 1.06 %, 0.26 %, 0.16 % and 0.23 %. The price: isolated bright pixels return by day (Modern Flat 5, ceiling off 4 in the final run; [TH-36] proposes at most 5). **After the fix wave** (shiny pieces keep their colour, R21, and Example7's room holds 4 % more light): 80000 takes **2.22 % and 2.13 %** of Example7's light (two runs), over the bar; Modern Flat 0.24 %, ceiling off 0.22 %, Tiny Flat 0.68 %, Alps Hotel 1.06 %; 90000 would take 1.94 % and 100000 1.69 % of Example7's. **Second round** (R22; Suhayb's rule: 80000 if every day case is within 2 %, else 90000): 80000 took 2.15 % of Example7's, so `render.radianceClamp` is **90000**: Example7 1.90 % and 1.91 % (two runs), the other four at most 0.70 % (`clean-r2dayclamp-20261121-121003`, `clean-r2clamp90k-20261121-121547`); met | Claude proposal; the light limit wins over the dots (design §6.2) |
| [AC-12-4] (look fixes fix wave, 21 Nov 2026) | P2 | Given a day golden home with a sky picture seen through window glass, rendered at Standard, 1024 × 768, when the render completes, then the sky in the panes shows without grain: its pane noise (`clean_check.pane_noise`: the mean difference of a pixel's luma from the mean of its 8 neighbours, over the pixels whose 5 × 5 neighbourhood lies wholly at `final.npz`'s `sky_mask` ≥ 0.5; `paneNoise` in `clean_check.py`'s JSON and `compare.py --summary`) is at most [TH-39] | The final review's C1: every pane of every day sky-picture render was speckled (the composite put the glass's undenoised reflection back), and no bar saw it (`grain` drops tiles that are not flat, `speckles` needs 96 levels) |
| [TH-39] | P2 | Pane noise: **at most 1.0 level** (Proposed; `checks.paneNoiseMax` 1.0). Measured 21 Nov 2026, Standard, RTX 3070 Ti, over the fix wave's sky mask: Example7 **0.19** and Tiny Flat **0.07** in the fix wave's final runs (`20261121-043024`, and `20261121-122319` after its second round), 13.6 and 7.0 before it (`20261121-021058`), Plan 2 0.27 and 0.10 (`20261120-165039`, its sky blown to white), SunFlow 0.42 and 0.18; the test fixture's pane of glass passing 0.6, 0.17 (4.3 before) | Claude proposal: about five times today's figures and SunFlow's, a seventh of the defect's |
