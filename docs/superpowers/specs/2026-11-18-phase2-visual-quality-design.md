# Phase 2 design: visual quality, and no waiting for the same home twice

Status: **approved by Suhayb on 19 Nov 2026** (drafted 18–19 Nov). Reviewed once by a builder check; its two open questions
were answered by Suhayb (section 2, items 5 and 6). Builds on the Phase 1 design
(`docs/superpowers/specs/2026-11-16-phase1-first-gpu-image-design.md`), the Phase 1 gate (`docs/phase1-gate.md` §3, §5),
the Plan 3 backlog (`docs/superpowers/plans/2026-11-17-phase1-plan3-backlog.md`), `docs/scene-contract.md` (v0.1),
`docs/requirements/requirements.md` and `review.md`. Phase 1 passed its gate on 18 Nov 2026 and is merged into `main`.

## 1. Intent

Suhayb wants **GPU Photo to be what he reaches for instead of SunFlow on his own homes**. Phase 1 proved the path: a
real home renders on his RTX 3070 Ti from inside SH3D, framed right, with every object in place. Phase 2 makes the
result good enough to switch:

1. **Right brightness on the first render.** Today one automatic linear exposure is applied to the whole image:
   Modern Flat comes out dim and grainy, and Tiny Flat's window clips to flat yellow.
2. **Every light he placed renders.** Lamps whose shapes glow (light-source shapes, G10) and the ceiling-light option
   (T3) render as matte today: Modern Flat's recessed spots are dark. Lamps keep real-bulb strength (section 2, item
   5): at night they light the room; by day they glow but the sun dominates, as in a real room.
3. **Clean at Standard.** No white speckles (fireflies) and no fine grid pattern.
4. **The camera he set.** His own home (`rent-A9`) uses a 120° fisheye, which Phase 1 renders as a pinhole: it looked
   stretched. Fisheye, the 360° panorama and depth of field render as SH3D defines them; the 1 px vertical offset goes.
5. **No waiting for the same home twice.** Rendering the same, unchanged home twice loads it twice, about a minute
   each time on his PC. That is the wait he feels most.

What does *not* decide the switch: matching SunFlow pixel for pixel (the look is physically based, decided 5 Nov),
speed of the render itself (already about 13× SunFlow), or fine material detail (glass tint and thickness, the exact
shininess-to-roughness curve).

**Success = the Phase 2 gate** (section 8): Suhayb's side-by-side look review with SunFlow on five homes (the four
golden homes and his own `rent-A9`) plus night versions of Example7 and Modern Flat, the Phase 2 criteria of
section 8, and the load times of section 6.1.

## 2. Decided with Suhayb (18 Nov 2026)

1. **What matters**, in order: brightness, all lights, clean, the camera he set; plus loading, which he raised himself:
   “Loading the scene takes time every time I reopen the GPU photo for the same scene.” Between two renders he
   usually changes **nothing**: the same home rendered twice loads for about a minute each time.
2. **Scope** (section 3), including what moves to Phase 3. Accepted as proposed (“Yes”).
3. **Approach A** (section 4): biggest wait first, three plans in a row.
4. **Technical calls accepted with approach A:** the brighter/darker control works on the finished image without
   re-rendering; fisheye = a 360° render reshaped into SH3D's fisheye (LuxCore 2.10.1 has no fisheye camera: its scene
   parser rejects `scene.camera.type = fisheye`, checked 18 Nov); 360° panorama = LuxCore's `environment` camera;
   depth of field = LuxCore's thin lens; fireflies = LuxCore's radiance clamp, the grid pattern investigated first.
5. **Lamps keep real-bulb strength** (19 Nov, from the builder check): a lamp at 50 % stays a 60 W bulb (`K_POINT` =
   240 W, contract §8), and the sun and sky stay physical at gain 1. By day lamps glow but hardly light a sunlit
   room, unlike SunFlow; that difference is accepted. Calibration checks SunFlow's *ratios* between light types and
   colours, and does not fit lamp strength to SunFlow's balance with daylight.
6. **Night still looks like night** (19 Nov): automatic exposure brightens a dark scene only partly, so a lamp-lit
   night render is darker than a day render but readable. Night versions of Example7 and Modern Flat join
   calibration and the gate, with SunFlow references made by script.

## 3. Goals, non-goals, anti-goals

**Goals**

1. **Fast loading** of any home, and **no reload** of an unchanged home between renders (section 6.1).
2. **Framing:** the 1 px vertical offset fixed (R-T8b), so AC-05-2 and AC-15-1 have margin.
3. **Exposure and tone:** a good automatic exposure that keeps window highlights, and a brighter/darker control in
   GPU Photo (section 6.2; UC-31 proposed in `review.md` §4).
4. **Lights:** mesh lights (G10, T2) and the ceiling-light option (T3) in the exporter and the renderer, their
   ratios to point lights and their colours checked against SunFlow per contract §8, at real-bulb strength (AC-11-2,
   AC-11-3, AC-19-1).
5. **Clean images:** fireflies clamped, the grid pattern found and removed.
6. **Unlit materials** (T11, AC-15-3) and the **sky texture** (G11, AC-12-3).
7. **Lenses:** Normal (depth of field), Fisheye, Spherical (AC-05-1, AC-16-1, AC-16-2).
8. **Judging:** a repeatable side-by-side with SunFlow at fixed exposure, SunFlow rendered by script; calibration
   scenes; the gate pack on five homes.
9. **Small carries:** `done.times` without the cold kernel compile; until Plan 3 lands, a line in the dialog when the
   lens is not Default (removed when lenses render).
10. **Stop while the scene loads** ends the job cleanly, the renderer and its kept home staying (moved from the
    non-goals into Plan 1 on 19 Nov, in Plan 1's rulings). Reason: once meshes go to LuxCore one primitive at a time from
    Python (section 6.1), checking for a stop between primitives costs one line; without it a Stop during loading would
    still kill the renderer, and the kill now also loses the kept home that the loading design depends on. As built
    (corrected after Plan 1's final review, `docs/protocol-v1.md` §6): the stop is seen between primitives, after the
    package is parsed and between textures. Not interruptible: reading and hashing the package, parsing it (about 1 s
    for Alps Hotel's 170 MB package in WSL; larger homes longer), LuxCore's own `Parse` and a warm `Start()` (0.64 to
    2.42 s on the golden homes), besides the cold kernel compile and denoising. A Stop in those windows on a large home
    can still end in the client's TH-05 kill, which drops the kept home; the next Render starts a new renderer.

**Non-goals (Phase 3 or later)**

- A `denoising` status (“Finishing…”). (Stop while the scene loads was a non-goal here; it moved into Plan 1, goal 10.)
- Previews decoded subsampled (heap use at 8k); the event-thread rescale of the final image.
- Locating a renderer installed while SH3D runs (R-F4).
- AC-09-2's out-of-memory path on Windows (“Prefer No Sysmem Fallback”); out-of-core host memory (AC-22-1).
- AC-24-1 automatic regression in CI: no GPU build server exists. A local script on the Windows PC stands in.
- Skipping the export of an unchanged home (2–4 s; would need change tracking in SH3D).
- Keeping more than one home loaded; partial updates when one piece moves (the `EDIT` idea of the R&D).
- AC-21-x presets and speed (Phase 3), installer and version checks (UC-23), cloud (Phase 4). Never: video.
- **Could slip to Phase 3:** glass tint and volume calibration (`KHR_materials_volume`).

**Anti-goals** (failure even if it “works”)

- Anything that can freeze or crash SH3D, or change the open home (Phase 1's rule; applies to the new controls).
- A look change nobody can see side by side: every look change is shown against SunFlow and the previous render.
- Previews slower than TH-04: the TH-04 margin is already thin (0.77–0.88 s against 1 s at 1024 × 768 Standard).
- A kept home that holds GPU memory after Stop or after the render: AC-07-1 must still pass.
- Faking light power to match SunFlow's brightness: lamps stay at real-bulb strength (section 2, item 5);
  calibration keeps SunFlow's *ratios* (contract §8); exposure handles absolute brightness.
- A night render brightened until it looks like day (section 2, item 6).
- A fix that needs admin rights or a Windows setting (an antivirus exclusion, a driver option).
- Threshold or tuning values typed into code or tests.
- Suhayb's home, or renders of it or of the gallery homes, in git.

## 4. Approaches considered (how Phase 2 is built)

| | Approach | Trade-off | Outcome |
| --- | --- | --- | --- |
| A | **Biggest wait first, three plans in a row:** speed and framing; then look (comparison tool first, then exposure, fireflies, lights, unlit, sky); then camera and gate | The loading fix reaches Suhayb's SH3D after Plan 1; the 1 px fix lands before the texture-alignment check needs it; look work starts a few days later | **Picked by Suhayb** |
| B | Comparison tool first, then everything else measured against it, speed last | Most rigorous look work from day one; the minute-long load per render stays longest | Dropped |
| C | One plan for everything | One install at the very end, no early relief, one very large review | Dropped (Phase 1 showed that separate plans keep reviews manageable) |

## 5. Constraints

- SH3D 7.6.1 on Windows with its Java 11.0.18; plugin bytecode Java 8; Java 3D only in `exporter`.
- Renderer: Python 3.13 + `pyluxcore` **2.10.1** (decided version). Its `Scene.DefineMesh` takes Python lists of tuples
  (pybind11, checked 18 Nov), not arrays. Moving to 2.11.x needs Suhayb's OK (decisions: LuxCore 2.10.x).
- LuxCore 2.10.1 camera types: `perspective`, `orthographic`, `stereo`, `environment` (no `fisheye`).
- LuxCore's image pipeline has auto-linear, linear, Reinhard and camera-response tone maps, but no filmic curve.
- GPU: RTX 3070 Ti, 8 GB, driver 621.01. No admin rights on the PC.
- Protocol v1 (`docs/protocol-v1.md`) is in use by the installed plugin and renderer; changes are additive, and a
  Phase 2 plugin talking to a Phase 1 renderer must say “update the renderer”, not fail obscurely.
- Thresholds only from `config/thresholds.json` (generated from Suhayb's workbook); tunables from
  `config/tunables.json`. New thresholds are proposed in `review.md`; until the workbook has them, their bars live in
  the `checks` block of `tunables.json`, as R-T7a did for AC-07-1.
- Gallery homes and Suhayb's home stay out of git (`golden/README.md`); so do their renders.

## 6. Design

### 6.1 Loading (Plan 1)

**Where the time goes today** (measured 17–18 Nov):

| | Alps Hotel (8,570 primitives, 1.83 M triangles, 46 textures) | `rent-A9` (7,595 primitives, `.glb` 489 MB) |
| --- | --- | --- |
| Load on Windows (`done.times.load_s`, M5) | 47.8 s | about a minute (Suhayb) |
| of which LuxCore reading the PLY files (`renderer.log` timestamps) | about 39 s (4.5 s → 44.0 s, a steady 2 s per 400–550 shapes) | about 50 s (2395 s → 2445 s) |
| Same Alps package loaded in WSL (pyluxcore 2.10.1, Linux) | 3.6 s in all: package 1.33 s, textures 0.05 s, PLY writing 0.78 s, `Parse` 1.42 s | — |

The renderer writes one binary PLY file per glTF primitive and LuxCore reads each back inside `Scene.Parse`. On
Windows that read is about 28× slower than on Linux. Two candidate causes: LuxCore's PLY reader on the Windows C
runtime (many small reads), or real-time antivirus scanning each newly written file. The GPU part after loading is
about 2–3 s.

**Design.**

1. **Measure first, on Suhayb's PC** (Plan 1's first task), with the Alps Hotel package and the `rent-A9` job's
   package: per-file versus per-byte cost, and the candidate hand-offs: (a) meshes passed in memory through
   `DefineMesh`, (b) primitives merged per material into a few hundred PLY files, (c) any other route the measurement
   suggests. Pick the fastest that keeps every rule of the Phase 1 loader (UVs as `s t`, non-ASCII job folders,
   R13's working-directory rule if files remain).
2. **Keep the last loaded home.** The renderer already lives for the whole SH3D session (one process, Phase 1). After a
   job it keeps the built LuxCore scene **in host memory** with a fingerprint of everything that built it, and frees
   every GPU resource (session, film, device buffers) as today. A new `render` whose package has the same fingerprint
   skips loading: only the camera, image size, quality and image pipeline are applied to the kept scene.
   - **Fingerprint:** computed by the renderer from the package, covering geometry, materials, textures, lights,
     environment and ground, and nothing of the camera, image, quality or image pipeline. The `.glb` contains the
     camera node, so `gltf.sha256` alone cannot serve.
   - **One home kept.** Replaced by the next home's scene; dropped on `bye`, on a crash, and when a job fails while
     loading. Two homes rendered in turn reload each time (fast path).
   - **The export still runs on every Render** (2–4 s on the golden homes); two exports of an unchanged home must give
     the same fingerprint (a test; fix the exporter's ordering if not).
   - **The dialog says what happened:** no “Loading the scene…” when nothing loads; `done.times` reports `load_s` and
     whether the scene was reused.
3. **Targets** (proposed in `review.md` as [UC-40] and two thresholds; section 8):
   - first load of Alps Hotel on Suhayb's PC **≤ 10 s** (47.8 s today);
   - a second Render of an unchanged home, camera, size or quality possibly changed: **no load**, first preview
     **≤ 10 s** after Render (export, GPU upload and first pass; about 5–7 s expected on the golden homes).

   Both bars are measured on the golden homes (automated). `rent-A9` (`.glb` 489 MB, export time not yet recorded)
   gets the same “no load” behaviour and its times are measured and reported in Plan 1's first task and at the end of
   each plan, by hand, since it stays off git. A faster exporter is not in scope; if Plan 1's measurement shows that
   `rent-A9`'s export, not the load, is now the longer wait, Claude brings it back to Suhayb before planning further.

### 6.2 Exposure and tone (Plan 2)

- **Automatic exposure** chooses the exposure from the image's own brightness and a **highlight-preserving tone
  curve** keeps bright windows from clipping to flat colour. It adapts only partly to how much light the scene has
  (section 2, item 6): a lamp-lit night render comes out darker than a day render but readable. The statistic and the
  amount of adaptation are the builder's, calibrated on the five homes by day and the two night versions against
  SunFlow, and judged by Suhayb. `imagePipeline.tonemap` already allows `"auto"`, `"linear"` and `"filmic"`;
  the new curve becomes the default behind `"auto"`, `"linear"` is the fixed-exposure mode for comparisons.
- **Previews and the final image look the same**: the same exposure and curve on both. TH-04 must keep holding at
  1024 × 768 Standard; measure the curve's cost per preview before choosing where it runs (LuxCore's pipeline on the
  GPU, for example as a camera-response curve, or NumPy on the linear film).
- **Brighter/darker control** in GPU Photo: an offset from the automatic exposure in EV steps, with a reset to Auto.
  It changes the previews while the render runs and re-tones the finished image **without rendering again**, within
  [TH-35] (proposed 2 s at 1024 × 768) from the renderer's linear `final.exr`. Save… writes the image as shown. The
  offset is sent with the next render of that home in the SH3D session; it is not stored in the home.
- **Protocol:** an additive message to re-tone a job's image (and its answer). Names, fields and how the plugin learns
  that the renderer supports it are the builder's; a Phase 1 renderer must produce “update the renderer”.

```
┌ GPU Photo — Sunroom ─────────────────────────────────────────────────┐
│ Device: NVIDIA GeForce RTX 3070 Ti · 8 GB · driver 621.01 · OptiX     │
│ Size: [1024] × [ 768] px  ☑ keep 3D view proportions                  │
│ Quality: ( ) Draft  (•) Standard  ( ) High    ☑ Ceiling lights         │
│ ┌──────────────────────────────────────────────────────────────────┐ │
│ │                          preview image                            │ │
│ └──────────────────────────────────────────────────────────────────┘ │
│ Brightness: Darker ──────●────── Brighter   +0.7 EV   [Auto]           │
│ ███████████░░░░░░░░  47 %   0:12 elapsed   30/64 samples              │
│ [Render]  [Stop]  [Save…]                  [Use SH3D photo…]  [Close] │
└────────────────────────────────────────────────────────────────────────┘
```

### 6.3 Comparison with SunFlow and calibration (Plan 2, first)

- **SunFlow references by script:** SH3D's own `PhotoRenderer` (SunFlow), created in SH3D's `javaw.exe` on Windows
  through `AbstractPhotoRenderer.createInstance` (public, APR:81), at the home's stored camera and lens, 1024 × 768,
  best quality, the home's own date, time and ceiling-light setting. Night versions (Example7, Modern Flat) set a
  night time on the loaded copy's camera, never in the file. 3–5 min each; cached on disk outside git, keyed by the
  home's hash and the settings.
- **Side-by-side output** per home: SunFlow, GPU at fixed exposure matched to SunFlow, GPU at automatic exposure, plus
  patch luminance ratios (SunFlow's 8-bit converted with `lin()`), in one folder Suhayb can open; format is the
  builder's.
- **Calibration** as contract §8 plans it: scenes `calib-point`, `calib-mesh`, `calib-ceiling`, `calib-mixed` (built
  by a Windows test from SH3D's default catalogue, kept as files outside git or regenerated), rendered by both
  engines at fixed exposure; check that the GPU reproduces SunFlow's ratios (P² law, mesh vs point, ceiling vs point,
  hue), which tests `A_REF` and the `K_CEILING` / `K_POINT` ratio. `K_POINT` stays 240 W (section 2, item 5) and is
  not fitted; contract §8's step 4 changes accordingly. Record the table in the contract and any corrected constant in
  `tunables.json`. Suhayb signs off the images.

### 6.4 Lights, unlit, sky (Plan 2)

- **Mesh lights (G10, T2):** the exporter writes light-source shapes as emissive materials and fills `lights.mesh[]`
  (`power_W` per contract §8 through `LightUnits`, colour, area, `visibleToCamera`); the renderer gives them LuxCore
  emission with the lamp's power spread over the lamp's own emitting area (one emitting object per lamp, not per
  shared material). G16 holds: such lamps get no point lights (already true).
- **Ceiling light (T3, AC-19-1):** the exporter fills `lights.area[]` with one polygon per room with a visible ceiling
  on a visible level, 0.01 m below the ceiling, facing down (contract §8); the renderer makes each an emitting,
  one-sided shape invisible to the camera. GPU Photo shows a **Ceiling lights** checkbox that starts from the home's
  setting (`HomeEnvironment` ceiling light colour > 0, as SH3D's photo panel reads it, PhotoPanel:440) and applies to
  GPU renders only; it never changes the home.
- **Unlit (T11, AC-15-3):** shows its colour unchanged by lights and does not light other surfaces. The method is the
  builder's (for example emission hidden from indirect rays); it must hold under the automatic exposure too.
- **Sky texture (G11, AC-12-3):** the exporter builds the equirectangular map (the sky image mirrored below the
  horizon, as PR:267–299) into `sky.texture` with SH3D's X offset; the renderer uses it as an environment light with
  the sun kept as a `sun` light; no seam at the horizon; gain calibrated against SunFlow.

### 6.5 Clean images (Plan 2)

- **Fireflies:** LuxCore's radiance clamp (`path.clamping.variance.maxvalue`), value in `tunables.json`, chosen from
  the golden renders so speckles go without visibly darkening glossy highlights.
- **Grid pattern:** reproduce first (Phase 1's 320 × 240 night test room at Draft), find the cause (sampler pattern at
  low sample counts, the denoiser on a dark film, or something else), then fix. An automated count of isolated bright
  pixels is logged on every golden render as evidence; its bar is proposed after the first measurements.

### 6.6 Framing and lenses (Plan 1 for the offset, Plan 3 for lenses)

- **1 px offset (R-T8b):** the GPU image sits 1.0–1.3 px lower than the pinhole projection. First check from the
  backlog: render a 1 px horizontal line at a known height straight ahead and see which row LuxCore puts it in; then
  correct the camera or film mapping. Expected: AC-05-2's p95 well under TH-09 (2 px), the vertical offset under
  0.3 px.
- **Normal lens (AC-16-1):** `perspective` with `lensradius` and `focaldistance` from `camera.dof` (0.01 m, 2.5 m
  unless overridden; already exported, `AC_16_1_…` test).
- **Spherical (AC-16-2, AC-05-1):** LuxCore `environment` camera, 2:1, pitch 0 (exported), level horizon; the saved file
  carries the panorama metadata viewers look for, so it opens as a 360° panorama.
- **Fisheye (AC-05-1):** SH3D's fisheye is SunFlow's `FisheyeLens` (`vendor/.../lib/sunflow-0.07.3i.jar`, disassembled
  18 Nov): a square image holding a 180° circle, **orthographic** (with x, y in −1…1 across the image and r² = x² + y²,
  the ray is (x, y, −√(1 − r²)), so r = sin θ), black outside the circle, and the camera's field of view is ignored:
  Suhayb's 120° camera gives the same 180° circle in SH3D's own photo. GPU Photo reproduces exactly that, which
  corrects contract §6's equidistant assumption (update the contract). It renders through LuxCore's `environment`
  camera (cropped to the front hemisphere if the builder can) and reshapes the result; orthographic sampling needs
  about W/2 pixels per radian at the centre, so the 360° render costs roughly 2.5–5× the pixels of a pinhole render
  of the same size. Previews are reshaped the same way. The render resolution and the reshaping filter are the
  builder's; the centre must not look visibly softer than a pinhole render of the same size. A side-by-side with a
  SunFlow fisheye render of the same home is the check.

### 6.7 Golden homes for the gate

The four golden homes (`golden/scenes.json`) and Suhayb's `rent-A9`, listed in a git-ignored local file next to
`scenes.json` (path and SHA-256; never committed). `rent-A9` is the real loading case (7,595 primitives) and the
fisheye case. All five are saved at a daytime hour (the golden homes' `Home.xml`; `rent-A9`'s time is not yet known),
so Example7 and Modern Flat are also rendered at night (section 6.3), seven comparisons in all.

## 7. Order of work

Each plan runs on its own branch in a worktree, subagent-driven, and merges into `main` only on Suhayb's OK (as in
Phase 1). Each ends with a short hands-on checklist for Suhayb, spelled out click by click.

| Plan | Contents | Proves |
| --- | --- | --- |
| 1 Speed and framing | Load measurement on Suhayb's PC → fast mesh hand-off, a Stop ending loading cleanly → kept scene with fingerprint, dialog wording, `done.times` → export determinism → 1 px fix → `done.times` without the cold compile → lens-not-Default line in the dialog | [AC-40-1], [AC-40-2], AC-05-2 with margin, AC-07-1 still passing with a kept scene, and for a Stop during loading |
| 2 Look | Comparison tool and SunFlow references → exposure and tone, brightness control, re-tone message → fireflies and the grid pattern → mesh lights, ceiling light and calibration → unlit → sky texture → AC-15-1 checker floor, AC-12-1 shadow scene, AC-20-1 denoise check; glass calibration only if time allows | AC-11-2, AC-11-3, AC-12-1, AC-12-3, AC-15-1, AC-15-3, AC-19-1, AC-20-1, [AC-31-x] |
| 3 Camera and gate | Normal lens, spherical, fisheye (model confirmed against SunFlow) → gate pack on the five homes, Suhayb's checklist | AC-05-1, AC-16-1, AC-16-2, Phase 2 gate |

## 8. Phase 2 criteria and testing

| Criterion | How it is shown |
| --- | --- |
| AC-05-2 (margin) | `AlignmentWinTest` after the offset fix |
| AC-05-1, AC-16-1, AC-16-2 | Windows tests on rendered images (size, shape, horizon row of a known scene); the panorama opened in a 360° viewer by Suhayb |
| AC-11-2, AC-11-3, AC-19-1 | Exporter tests (exist for AC-11-2/3 at export level) + calibration scenes rendered by both engines, ratio table; A/B images for the ceiling light |
| AC-12-1 | Exporter tests (exist) + a pole-on-ground scene from the top camera, shadow angle within TH-10 |
| AC-12-2, AC-13-2, AC-18-1 | Exporter tests (exist); unchanged in Phase 2 |
| AC-12-3, AC-13-1, AC-13-3, AC-14-1, AC-15-2, AC-17-1 | Golden image review in the side-by-side (export-level tests exist) |
| AC-15-1 | Checker-textured floor, edge alignment against SH3D's 3D view as AC-05-2 (TH-09) |
| AC-15-3 | Material test scene: an unlit patch keeps its colour under different lights and lights nothing |
| AC-20-1 | Benchmark: denoised High against a converged reference; the similarity bar [TH-13c] is proposed from Phase 2 data (`review.md` §1); denoising can be turned off through the protocol and the CLI |
| [AC-40-1], [AC-40-2] (loading) | Windows timed tests and `m3_check.py --golden`-style runs: first load, second render of an unchanged home |
| [AC-31-x] (exposure) | WSL controller tests and a Windows timed test of the re-tone |
| AC-24-1 | Not in Phase 2 (no GPU build server); the side-by-side script, run by hand, stands in |

Proposals for Suhayb's workbook, added to `review.md` §7 with this design: [UC-40] fast re-render (AC-40-1 first load ≤
[TH-33] 10 s for Alps Hotel; AC-40-2 no load for an unchanged home, first preview ≤ [TH-34] 10 s); UC-31 exposure
with [AC-31-1] (automatic by default) and [AC-31-2] (re-tone within [TH-35] 2 s, no re-render); [TH-13c] for AC-20-1.

Tests keep Phase 1's layout: WSL `pytest` and Gradle `test`, Windows tests through `windows_test.sh`, timed checks
against the installed renderer, each tagged with its AC id. Look judgements are Suhayb's, with the side-by-side folders
as evidence.

## 9. Calls made in this design (for Suhayb to check)

1. **The renderer decides reuse** with its own fingerprint; one home kept in host memory, never in GPU memory.
2. **Camera, size, quality and brightness changes reuse the kept home; anything else reloads** (the ceiling-light
   checkbox, lamps, time of day, furniture): rare in Suhayb's use, and fast once loading is fixed.
3. **The export runs on every Render** (2–4 s).
4. **Brightness:** an EV offset from automatic exposure, live during the render and on the finished image, kept for
   the next render of the same home in the session, not saved in the home.
5. **Ceiling lights:** a GPU Photo checkbox that starts from the home's setting and never changes the home.
6. **New bars** go to `review.md`; until the workbook carries them, tests read them from `checks` in `tunables.json`.
7. **Until Plan 3**, GPU Photo says when the lens is not Default and renders as a pinhole.
8. **AC-20-1's “can be turned off”** is met by the protocol and the CLI; the dialog gets no denoise control.
9. **Glass tint and volume** calibration is the last, optional item of Plan 2; otherwise Phase 3.
10. **`rent-A9` and every render of it stay off git**; the local list of extra golden homes is git-ignored.
11. **The load bars are measured on the golden homes**; `rent-A9` gets the same behaviour and its times are reported
    by hand. A faster exporter is out of scope unless Plan 1 shows its export is now the longer wait; then Claude asks.
12. **Fisheye follows SunFlow exactly** (orthographic 180° circle, field of view ignored), as SH3D's own photo does,
    rather than honouring the camera's 120°.

## 10. Left to the builder

The mesh hand-off chosen from the measurement; the fingerprint's exact inputs and hash; the auto-exposure statistic
and the tone curve's shape (calibrated, judged by Suhayb); where the curve runs; the clamp value; the grid pattern's
cause and fix; the fisheye render size and filter; how calibration scenes are built and stored; the comparison
folder's layout; protocol message names and fields; dialog wording and layout details; test fixtures.
