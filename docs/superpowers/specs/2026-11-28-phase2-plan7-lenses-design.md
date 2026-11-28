# Phase 2 Plan 7 (P2-7): lenses, and the sky behind glowing glass — design

Status: **approved by Suhayb on 28 Nov 2026** (builder check done and folded in, §11; no independent review).
The roadmap's next plan in Phase 2's budget (lenses → gate dry run → one fix plan → the gate; `docs/roadmap.html`, P2-7), a
**roadmap plan**. Binding where this document is silent: the Phase 2 design (`2026-11-18-phase2-visual-quality-design.md`,
§6.6 for the lenses), the Plan 6 design (`2026-11-26-phase2-plan6-lamps-lit-design.md`, stop-glass), `docs/scene-contract.md`,
`docs/look-rules.md`, `CLAUDE.md` (Workflow).

Evidence read or made for this design:
- `docs/audit/2026-11-28-luxcore-lens-tools.md` (new): LuxCore 2.10.1's cameras, the environment camera's mapping, depth of
  field against SunFlow's thin lens, untried tools, and why the painted sky is lost behind stop-glass, with the fix options.
  Probes in `docs/audit/lenses/`.
- `docs/phase2-log.md`, "Plan 6", the decision "Behind glowing glass the windows' painted sky is not painted" (the kitchen
  pendant view, its numbers and its frame `%LOCALAPPDATA%\Sunroom\compare\20261127-041543\plan6-frames\sky-behind-glass.png`).
- `docs/phase2-log.md` line 247: `rent-A9`'s camera is a 120° **Default** lens, not a fisheye (found 19 Nov).
- The backlog items of P2-7: BL-001, BL-002, BL-003, BL-004, BL-008, BL-009; and BL-081, BL-084 (Phase 3).

## 1. Intent

Two jobs, in this order.

1. **The P1: the sky behind glowing glass (BL-001).** Since renderer 0.7.0 a lamp's glowing glass (stop-glass, Plan 6) in
   front of a window by day or in twilight shows a flat, pale patch where 0.6.0 showed the window's painted sky through the
   glass. Example7's kitchen pendant against the garden door reads (169, 197, 252), brighter than the sky beside it, where
   the same shade with the glow off reads (116, 153, 188), tinted teal (Plan 6 log). This broke something that worked, so
   it goes first and must not cost Plan 6's glow at full planned brightness.
2. **SH3D's lenses that LuxCore has as they are.** SH3D's Create photo offers four lenses: **Default** (`PINHOLE`),
   **Depth of field** (`NORMAL`), **Fisheye** and **Spherical**. GPU Photo renders all four as Default today (the exporter
   already writes the lens, the image shape and the depth-of-field values; the renderer ignores them). Suhayb uses the
   Default lens almost always ("I am going to depend on the normal lens 99 % of the time"; he confirmed on 28 Nov that he
   meant Default) and wants the others "since they are available in SunFlow ... if they are easy". Depth of field is LuxCore's
   `perspective` camera with a lens, and Spherical is LuxCore's `environment` camera: both render as they are. Fisheye is
   not built: LuxCore has no fisheye camera, and Suhayb prefers LuxCore's cameras as they are to a LuxCore camera reshaped
   into an SH3D lens (§2).

**Success:**
- Behind a glowing lamp's glass in front of a window, the painted sky shows through the glass with the glass's hue and the
  glow on top: on the kitchen pendant view, the shade reads at least as bright as its glow-off render, pixel by pixel within
  noise, and its sky coverage matches the glow-off render's (§6.1, §7); Suhayb's eye passes it.
- A home whose camera has the Depth of field lens renders with SH3D's thin lens (focus 2.5 m, lens radius 1 cm), judged
  beside SunFlow's (AC-16-1).
- A home whose camera has the Spherical lens renders a 2:1, 360° × 180° image with a level horizon, and the saved file opens
  as a 360° panorama (AC-16-2, AC-05-1).
- Nothing Suhayb passed before fails: the automatic marks of `compare.py --summary --previous` against Plan 6's run pass, and
  the look pages show no change on the cases without a lamp before a window.

## 2. Decided with Suhayb (28 Nov 2026)

1. **P2-7 stays one plan with the P1 inside** (28 Nov, the roadmap look; `docs/roadmap.html` change log).
2. **The lenses are for SunFlow parity, not daily use:** "I am going to depend on the normal lens 99 % of the time but since
   they are available in SunFlow I thought about including it if they are easy".
3. **LuxCore's cameras as they are, in the backlog:** "adding them as is would be better than rebranding them to SH3D
   available cameras. Let's consider adding all available LuxCore cameras to the plugin in the backlog." Added as **BL-084**
   (Phase 3, P3, M): GPU Photo offers `perspective`, `orthographic`, `environment` and `stereo` as LuxCore has them.
4. **Fisheye dropped from P2-7** (his pick of "Drop the fisheye", over keeping a reshaped fisheye or doing BL-001 only): a
   home set to Fisheye keeps the dialog's "not rendered yet" line and renders as Default at the square size; LuxCore's own
   180° panorama comes with BL-084. BL-002 is dropped with that reason. The Phase 2 design's §6.6 fisheye (SunFlow's
   orthographic 180° circle from a reshaped render) is not built; its model is kept in the contract for BL-084.

## 3. Goals, non-goals, anti-goals

**Goals**
1. BL-001: the painted sky behind stop-glass, with the glow kept (§6.1).
2. BL-004: the Depth of field lens (§6.2).
3. BL-003: the Spherical lens, with the panorama tags in the saved file (§6.3).
4. BL-008: the sky colour and the sky layers for the environment camera; any other camera the sky code does not know gets no
   sky layers (§6.3).
5. BL-009: the dialog's line and the renderer's note stay only for the Fisheye lens (§6.5).
6. Comparison cases for the three looks, and the records (§6.6, §8).

**Non-goals**
- The fisheye (dropped, §2 item 4), LuxCore's own cameras in GPU Photo (BL-084), a lens picker or a focus control in GPU
  Photo (BL-081). The lens and its values still come only from the home's camera, which SH3D's Create photo sets.
- Behind glowing glass: unlit materials and other lamps' glows (§6.1 "Not fixed"; new backlog item BL-085).
- Mirrors: they keep the raw physical sky (the look fixes' Review Focus 1), unchanged.
- Bokeh shapes, autofocus, `film.subregion`, motion blur (`docs/audit/2026-11-28-luxcore-lens-tools.md` §4): SH3D uses none.
- New eye rules in `docs/look-rules.md`: the lens looks are this plan's checklist verdicts, so the gate dry run keeps its 44
  rules (the council's kill criterion counts them).

**Anti-goals**
- Losing any of Plan 6: the glow at its planned brightness, the twilight fade, the stop-glass's light through to the room
  ([TH-50], `checks.lampLightChangeMax`).
- Painted-sky speckles on walls or floors (option a of §4.2 made them in the probe: up to 0.082 of the marker on a floor).
- A lens label in the dialog that says a lens renders when the installed renderer cannot render it (§6.5).
- A panorama check that sends Suhayb's home to a website: the viewer check runs on his PC, offline.
- Thresholds or tunables typed into code or tests.

## 4. Approaches considered

### 4.1 The lenses

| | Approach | Trade-off | Outcome |
| --- | --- | --- | --- |
| A | **One environment camera for both wide lenses:** depth of field = LuxCore's thin lens on today's camera; Spherical = the 360° environment camera; Fisheye = the same camera at 180°, the job run as a half panorama and only the finished images reshaped into SunFlow's circle | One new camera path for two lenses; the fisheye's meter reads the half panorama; a fisheye costs about 2.5 × the pixels | Proposed by Claude; **taken without the fisheye** (§2 item 4) |
| B | Fisheye reshaped before toning: every layer the tone stage reads reshaped, the painted sky recomputed in the circle | The meter reads exactly the circle; about twice A's fisheye work and the riskiest part, for a lens rarely used | Dropped |
| C | Depth of field and Spherical only; the fisheye to the backlog | Saves little against A once the panorama exists | **Picked by Suhayb** in the form "drop the fisheye; LuxCore's own cameras later (BL-084)" |

What is built is A's depth of field and Spherical, which are LuxCore's `perspective` and `environment` cameras as they are.

### 4.2 The sky behind glowing glass (Claude's call, accepted without objection)

| | Option | Trade-off | Outcome |
| --- | --- | --- | --- |
| a | Turn on the sky marker's specular visibility | One property; paints mirrors (reverses a reviewed rule), marks the glass's reflections, leaks painted sky onto floors (probe max 0.082) | Dropped |
| b | **A second sky marker that only rays past a specular event see, read only where the camera's first hit is stop-glass** | Two or three more film outputs; nothing else changes (probe: mirror and floor readings discarded by the first-hit test) | **Chosen** |
| c | Back to see-through lamp glass | Fixes the sky, unlit materials and other glows; undoes Plan 6 (glow on a quarter of the samples) | Dropped |
| d | A second camera-only render pass for the layers | Fixes everything; two LuxCore sessions to keep in step, previews included | Dropped (cost) |

## 5. Constraints

- `pyluxcore` 2.10.1 (decided version); camera types `perspective`, `orthographic`, `environment`, `stereo`.
- The environment camera ignores `screenwindow`, `fieldofview`, `lensradius` and `focaldistance`; on the CPU it puts the
  image one row higher than on the GPU, which is pixel-exact (audit §2).
- Jobs run PATHOCL with no light tracing, so the environment camera's `GetPDF` bug at `degrees` < 360 does not apply.
- The kept scene (Plan 1) is reused across camera changes: `apply_camera` replaces the camera on a scene built before, so a
  lens change must leave no setting of the previous camera behind (a lens radius, a screen window).
- Protocol v1 changes stay additive. Plugin bytecode Java 8. Thresholds only from `config/thresholds.json`; tunables from
  `config/tunables.json`; new bars proposed in `docs/requirements/review.md`.
- Homes and their renders stay out of git.

## 6. Design

### 6.1 The sky behind glowing glass (BL-001)

**Today** (audit §5): `skymark` is a camera-only `constantinfinite` light in light group 1; a camera ray that crosses
stop-glass has made a specular-transmit bounce, so it no longer sees `skymark`; the sky's light behind the glass lands in
INDIRECT_SPECULAR_TRANSMIT, not EMISSION; `sky_mask` there is 0, the tone step paints nothing and the raw film shows: the glow
plus kt × the sky, a pale patch.

**Built:**
1. **A second marker,** `skymark2`, in its own light group (the loader's constant next to `SKY_MARKER_GROUP`), added only
   when the scene has `skymark` and at least one stop-glass: `constantinfinite`, the same tiny gain, `importance` 0,
   `visibility.indirect.specular.enable` true, diffuse and glossy false. Past stop-glass (and any archglass after it) a
   camera ray sees it; its film group reads, per pixel, the share of camera paths that reach the environment after a
   specular event, times the glasses' transmission.
2. **A shared material id on every stop-glass** (a constant next to the unlit materials' 4242) and a MATERIAL_ID_MASK output
   for it: the share of each pixel whose first hit is stop-glass. `skymark2`'s group is read **only** in that share; elsewhere
   (mirrors, glossy floors, the glass's reflections, walls) it is discarded, so nothing outside a lamp's glass changes.
3. **The sky's radiance behind the glass** is taken from INDIRECT_SPECULAR_TRANSMIT in the stop-glass share where the second
   mark is above its floor, **minus the glows seen through the glass**. EMISSION there is the glass's own glow; an inner glow
   (a bulb seen through its own shade, Plan 6) lands in INDIRECT_SPECULAR_TRANSMIT too (builder check: a CPU probe read
   IST 19.1, EMISSION 0 on such a glow) and must stay (anti-goal: nothing of Plan 6 lost; Example7's hanging lamps' bulbs
   read 0.91 to 0.92 of plan through their shades). So every glow material gets its own light group (`emission.id`; a probe
   isolated it in a RADIANCE_GROUP at 18.9 of 19.1), read as one more film output, and its share is left out of the sky's
   radiance; whatever the re-tone needs to repeat this is stored in `final.npz`.
4. **The composite,** in the stop-glass share: the painted sky as through a window (ruling R20: the glass gives the picture
   its hue, here the hue of the lamp's kt times the window's T, not a dimming; the twilight `sky_paint_factor` applies as for
   windows), **with the glow added on top**, so a glowing shade before a window is never darker than the same shade with the
   glow off, and its glow still shows over the sky. Outside the stop-glass share the composite is as in 0.7.0.
5. **The measures** that read the sky layers (`sky_mask`, the white point's light mask, `paneNoise`, `final.npz`'s layers)
   treat the stop-glass sky as sky, as they treat a window's.

**Not fixed** (new backlog item **BL-085**, Phase 3, P3): an unlit material or another lamp's glow seen through a lamp's
glowing glass (they need a second render pass, option d, or the inner-glow rule extended to other lamps, which leaks 1 to 4 %
room light). Mirrors keep the raw sky.

**The GPU first.** Every mechanism above, and the environment camera's mapping (§6.3), was measured on the CPU only or read
in the source. The plan's first task is a GPU spike on the RTX 3070 Ti (PATHOCL, the installed renderer's Python): the second
marker's group, the stop-glass id mask, INDIRECT_SPECULAR_TRANSMIT and the glow group as film outputs, and the environment
camera's row. If the second marker does not work on the GPU, the coverage comes from LuxCore's ALPHA (audit §5, option d1);
option a (the marker visible to every specular bounce, which paints mirrors) is never taken without Suhayb; if neither works,
the plan stops and asks. Spherical must render on the GPU (a CPU-only lens is not acceptable). If BL-001 is not fixed when
the lenses are done, the checkpoint says so and Suhayb decides at the merge question whether the lenses merge without it.

**Regression test:** the review's CPU probe (a stop-glass shade hung before an open window, `docs/audit/lenses/
stopglass_probe.py`) becomes a WSL test: today it reads `sky_mask` 0 behind the glass; after the fix, the coverage there
matches the same scene with a plain archglass shade, and a mirror and a floor read 0.

### 6.2 Depth of field (BL-004, AC-16-1)

- `apply_camera` builds the `perspective` camera as today (the field of view on the longer side, the 1 px shifted screen
  window) and, for `camera.lens` `"normal"`, sets `scene.camera.lensradius` to `camera.dof.lensRadius_m` and
  `scene.camera.focaldistance` to `camera.dof.focusDistance_m` (0.01 m and 2.5 m: the exporter writes SH3D's defaults,
  `PhotoRenderer.properties:47-63`, which it holds as constants in `CameraExporter`), autofocus off, no bokeh setting (a round aperture, as SunFlow's thin lens with no
  `lens.sides`). Every other lens sets the lens radius to 0 explicitly, so a kept scene loses a previous job's blur.
- LuxCore's lens radius and focus distance are SunFlow's quantities (audit §3); the 1 px fix still holds with a lens.
- SH3D's values blur an object 0.5 m away by about 15 px at 1024 px across 63°, one at 5 m by about 2 px and the sky and the
  sun by about 4 px (audit §3). The sky layers' rim settings that assume a 2 to 3 px rim (`SUN_MARGIN_PX`, the settle test's
  near box, `REBASE_RADIUS_PX`) grow by the lens's blur at infinity in pixels for this lens. If `example7-dof` still shows a
  halo or a wrong coverage at its window rims after that, it is reported and goes to the backlog; the plan does not rework the
  rim logic further.
- The preset's halts are unchanged; a depth-of-field image may show more grain in its blurred parts (reported, not barred).

### 6.3 Spherical (BL-003, BL-008, AC-16-2, AC-05-1)

- `apply_camera`, for `camera.lens` `"spherical"`: `scene.camera.type` `environment`, `scene.camera.environment.degrees` 360,
  `lookat.orig` the position, `lookat.target` position + forward (pitch already 0, PR:605-609), `up` the package's up (the
  world's vertical). The image is the exporter's width × width / 2 (TH-25, `CameraExporter.imageShape`). The orientation is
  SunFlow's spherical lens's: the centre column looks forward, x grows to the right (audit §2).
- **Sky colour and layers (BL-008):** `sky_colour.camera_rays` gets a lens branch with the environment camera's mapping
  (audit §2: `lon = 360°·((c + 0.5)/W − 0.5)`, `lat = 90° − 180°·(r + 0.5)/H`), pinned on the GPU by a render test like
  `test_AC_12_3_sky_colour_image_matches_the_rendered_sky`; the sun margin's pixel angle is 360°/W; the window boxes do not
  wrap across the seam behind the camera (a window cut by the seam is measured as two). A lens the sky code does not know
  gets no sky layers and a note, so it can never be painted with a pinhole's directions.
- **The CPU's one-row offset** (audit §2) is accepted and recorded in the contract (0.35° at 1024 × 512; the CPU is the
  fallback); the GPU is exact. WSL tests expect the CPU's row; a Windows test checks the GPU's.
- **Panorama tags:** **Save…** writes the GPano XMP that 360° viewers read (`ProjectionType` equirectangular,
  `UsePanoramaViewer` true, the full and cropped sizes equal to the image) into the JPEG (an APP1 segment) and the PNG (an
  `iTXt` chunk `XML:com.adobe.xmp`) of a Spherical render; other lenses get no tags.
- **The viewer check** runs on Suhayb's PC without uploading the image: a self-contained page in the repo that opens a saved
  file from his disk and shows it as a 360° panorama (offline, no server, no admin rights, Edge or Chrome by Win+R, as the
  roadmap pages open), plus an automatic test that the saved files carry the tags.
- Preview images are 2:1, like the final; the meter and the white point read the whole panorama.
- **The seam.** OIDN does not wrap: the final image is denoised with a few columns of the opposite side padded on each side,
  then cropped back, so the left and right edges meet. A seam still visible in the viewer fails the panorama verdict.

### 6.4 Fisheye (BL-002 dropped)

Unchanged in behaviour: a Fisheye camera renders as Default at the square image (TH-25), with the dialog's line and the
renderer's note `fisheye lens rendered as pinhole`. `docs/scene-contract.md` §6 is corrected: its "180° circular equidistant"
becomes SunFlow's model as measured on 18 Nov (orthographic: x, y in −1…1, ray (x, y, −√(1 − x² − y²)), black outside the
circle, field of view ignored; Phase 2 design §6.6), marked **not rendered: Default until BL-084**.

### 6.5 The plugin

- `PhotoSize.rendersAsDefault(lens)` is true for `FISHEYE` only, so the dialog's line ("The Fisheye lens is not rendered
  yet...") stays for Fisheye and goes for Depth of field and Spherical (BL-009).
- **The plugin needs renderer 0.8.0** (`GpuPhotoController.MIN_RENDERER` "0.8.0", plugin 0.4.0): an older renderer would draw
  Depth of field and Spherical as Default while the dialog no longer says so. With an older renderer GPU Photo shows its
  existing "Update the renderer, then restart Sweet Home 3D." and keeps Render off.
- `ImageSaver` writes the panorama tags (§6.3).
- Renderer 0.8.0: the version note in CLAUDE.md's rows says what changed (BL-001, the two lenses).

### 6.6 Comparison cases and evidence

Three new cases in `ComparisonCases`, each a variant of Example7 applied to the snapshot clone only, with SunFlow and YafaRay
references (a case YafaRay cannot render gets its `yafarayNote`):
- `example7-pendant-day`: the Plan 6 kitchen pendant view (camera at (6.0, −4.6, 1.75) m looking at (6.87, −2.08, 1.9) m,
  45°, Default lens), by day, a lamp case (rendered with and without the glow).
- `example7-dof`: the living-room observer camera with the Depth of field lens, or a view the builder picks with something
  nearer than 1 m and something beyond 5 m, so the blur shows.
- `example7-panorama`: the living-room observer camera with the Spherical lens, 1024 × 512.

`ComparisonCases`' views get a lens (its lamp views force `PINHOLE` today). In `compare.py` the pendant case joins the lamp
cases (its glow-off baseline and [TH-52] mark) and the day cases. The marks keyed to Example7's 1024 × 768 boxes
(`LOOK_BOXES`, `LOOK_IMAGE_SIZE`) do not apply to the two lens cases and are reported there as notes; "every mark passes"
(§1) means every case of Plan 6's run plus the pendant case. `compare.py` renders them with the others; the look pages get crops for the pendant against the door, a near and a far
object of the depth-of-field case, and the panorama's horizon and windows.

## 7. Testing and criteria

| Criterion | How it is shown |
| --- | --- |
| BL-001 | WSL: the probe test (§6.1). Windows/GPU: on `example7-pendant-day`, at the pixels where the shade differs between the glow-on and glow-off renders and the glow-off render has the painted sky behind it (3,694 of 7,431 in Plan 6's view), the glow-on `sky_mask` is within a bar of the glow-off one and `final.png` is not darker than glow-off beyond noise in any channel (bars proposed in `review.md` and kept in `checks` until the workbook has them); Suhayb's eye on the crop |
| Plan 6 kept | `compare.py --summary RUN --previous <Plan 6's run>`: every mark passes, [TH-50] on the calibration lamps, [TH-52] noise on the lamp cases |
| AC-16-1 | WSL: a package with lens `normal` blurs a planar edge by r·|d − f|/f within a bar and keeps an edge in the focal plane sharp; a lens change on a kept scene resets the blur. Suhayb: `example7-dof` beside SunFlow (in focus at 2.5 m, blur nearer and farther) |
| AC-16-2, AC-05-1 | WSL and Windows: a Spherical render is exactly width × width/2; a known scene's horizon lies on the middle row (GPU exact, CPU one row high); the saved PNG and JPEG carry the GPano tags. Suhayb: `example7-panorama` in the offline viewer (level horizon, no visible seam, windows painted) |
| BL-008 | The equirectangular sky-colour test on the GPU; a lens the sky code does not know gets no sky layers |
| BL-009 | `GpuPhotoWinTest`: the line shows for Fisheye only; the dialog refuses a renderer older than 0.8.0 |

Suhayb's checklist ends the plan, click by click, with the three verdicts (pendant, depth of field, panorama) and the
look pages against Plan 6's run.

## 8. Records

At the design's commit: `docs/roadmap.html` P2-7 (goal without the fisheye, items without BL-002, size M, target week kept),
`docs/backlog.html` (BL-002 dropped with the reason; BL-084 and BL-085 added; BL-001's note pointing here),
`docs/decisions.md` (28 Nov: the fisheye dropped, LuxCore's cameras as they are later), `docs/requirements/review.md`
(UC-16's fisheye moves to BL-084; AC-05-1's square shape still applies). In the plan: the contract §6 and §7, CLAUDE.md's
renderer and GPU Photo rows, `docs/protocol-v1.md` if a note or a field changes, `docs/phase2-log.md` "Plan 7", the plan's
checkpoint (Workflow rule 3).

## 9. Calls made in this design (for Suhayb to check)

1. **"The normal lens" is SH3D's Default lens** (confirmed by Suhayb on 28 Nov; SH3D's menu names the lenses Default, Depth of
   field, Fisheye, Spherical, and "Normal" is the code's name for Depth of field), so Depth of field and Spherical stay "if
   easy".
2. **BL-001 by a second sky marker read only on stop-glass** (§4.2 b), mirrors unchanged.
3. **The sky behind lamp glass takes the glass's hue, not a dimming, with the glow added on top** (R20, as through windows).
4. **Unlit materials and other lamps' glows behind glowing glass stay lost** (BL-085, P3).
5. **The environment camera's one-row CPU offset is accepted** (GPU exact).
6. **The panorama is checked in an offline page in the repo**, never on a website.
7. **Plugin 0.4.0 requires renderer 0.8.0**, so the dialog never claims a lens the renderer cannot draw.
8. **No new look rules**; the three lens and sky looks are checklist verdicts.
9. **Three new comparison cases** (§6.6), so the pendant view and both lenses stay in every later comparison run.

## 10. Left to the builder

Light-group and material-id numbers; the second marker's floor and how mixed edge pixels of a lamp's glass blend; the exact
composite arithmetic that adds the glow over the painted sky; the bars of §7 (proposed in `review.md`, kept in `checks`);
the depth-of-field view of `example7-dof`; the offline viewer page's code and where it lives; where the GPano writer sits;
test fixtures; dialog wording outside the existing line.

## 11. Builder check

A fresh reader planned from this document on 28 Nov (it read the code, and disassembled SunFlow's `SphericalLens` and
`ThinLens` from the vendor jar: both match audit §2 and §3). Its questions and how each was taken:

1. **Inner glows behind stop-glass would be painted over** (they land in INDIRECT_SPECULAR_TRANSMIT). Answered by the
   anti-goal: they stay; §6.1 step 3 now leaves the glows' own light group out of the sky's radiance.
2. **What if the GPU contradicts the CPU probes; may the lenses merge without BL-001; a panorama seam?** Claude's calls: a
   GPU spike first with the fallbacks of §6.1 "The GPU first"; the merge question is Suhayb's at the checkpoint; the seam is
   handled by a wrapped denoise and judged in the viewer (§6.3).
3. **Which automatic marks the new cases fall under.** Claude's call: §6.6 (the pendant case is a lamp and day case; the
   box-keyed marks do not apply to the lens cases; a lens field for the views).
4. **Depth-of-field rims wider than the sky layers assume.** Claude's call: the rim settings grow with the blur at infinity;
   what is left is reported and backlogged (§6.2).
5. **Call 1 (§9), "the normal lens" read as Default.** Suhayb's: Default (28 Nov), so the lenses stay secondary and a
   focus control stays in BL-081.

Minor, taken: the exporter holds SH3D's 250 cm and 1 cm as constants (§6.2 corrected); a second MATERIAL_ID_MASK output is
read at its own index (the unlit materials' is index 0); the GPU-exact checks run in a Windows test.
