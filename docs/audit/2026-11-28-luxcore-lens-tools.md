# LuxCore 2.10.1 for lenses, and the sky behind glowing glass (research, 28 Nov 2026)

Research for the P2-7 Lenses design (`docs/superpowers/specs/2026-11-28-phase2-plan7-lenses-design.md`). Two read-only
investigations, done on 28 Nov: what LuxCore offers for SH3D's lenses, and why the painted sky is lost behind a lamp's
glowing glass (BL-001). Tags: **[EXP]** a CPU experiment with the installed pyluxcore 2.10.1 (`render-core/.venv`),
**[SRC]** read in LuxCore's source at tag `wheels-v2.10.1` or in the OpenCL kernel text inside the `.so`, **[.so]** a
name counted with `grep -a -c` in `pyluxcore.cpython-313-x86_64-linux-gnu.so`, **[INF]** inferred, not measured. Nothing was
run on the GPU. The LuxCore wiki answered 403 and was not used.

Probes kept with this note: `docs/audit/lenses/stopglass_probe.py` (the BL-001 probe: stop-glass with kt 0.6 before open
sky, a mirror and a floor, 60 × 30, 256 spp; `python stopglass_probe.py WORKDIR`) and `docs/audit/lenses/environment-camera/`
(the camera experiments, `lib.py` and `exp*.py`).

## 1. Camera types

LuxCore 2.10.1 parses four camera types: `perspective`, `orthographic`, `environment`, `stereo` [EXP: each parsed on
28 Nov]. `fisheye` is rejected ("Unknown camera type: fisheye") [EXP]. `stereo.type` takes `perspective` (the default),
`environment_180` and `environment_360` [EXP]; eye distance 0.0626 by default. LuxCore 2.11.0 to 2.11.2 (6 Sep 2026) and the
development branch have the same four types; no release note mentions a fisheye [SRC]. `environment.degrees` arrived in 2.5.

| Property | .so count | Notes |
| --- | --- | --- |
| `scene.camera.type` | 2 | |
| `scene.camera.environment.degrees` | 2 | horizontal span, default 360, clamped 0..360 [SRC] |
| `scene.camera.screenwindow` | 1 | ignored by the environment camera [SRC, EXP] |
| `scene.camera.fieldofview` | 1 | |
| `scene.camera.lensradius`, `scene.camera.focaldistance`, `scene.camera.autofocus.enable` | 1 each | read only for non-environment types [SRC] |
| `scene.camera.bokeh.blades`, `.power`, `.distribution.type`, `.distribution.image`, `.scale.x`, `.scale.y` | 1 each | |
| `scene.camera.cliphither`, `clipyon`, `clippingplane.enable/.center/.normal` | 1 each | |
| `scene.camera.stereo.type`, `eyesdistance`, `lensdistance` | 1 each | |
| `scene.camera.shutteropen`, `shutterclose`, `scene.camera.motion.` | 1 each | |
| `film.filter.type` | 2 | `film.filter.width` is stored split in the `.so`; it works |
| `film.subregion` | 0 (stored split) | works [EXP] |
| `path.hybridbackforward.enable` | 1 | not used by the renderer |

## 2. The environment camera (SH3D's Spherical lens)

- **Basis** [EXP, 0.01°]: camera x = forward × up (right), y = the look-at-corrected up (a pitched camera's pole is its own
  up), z = forward. SH3D forces the spherical lens's pitch to 0 (PR:605-609), so its up is the world's vertical.
- **Pixel to direction** [EXP on the CPU, 0.01°], column c from the left, row r from the top, film W × H, pixel centres:
  `lon = degrees·((c + 0.5)/W − 0.5)`, `lat = 90° − 180°·(r + 0.5)/H`,
  `dir = (cos lat · sin lon, sin lat, cos lat · cos lon)` in (right, up, forward). The centre column looks forward; at 360°
  the seam is straight behind the camera. SunFlow's `SphericalLens` has the same orientation (centre forward, x to the
  right) [SRC, SunFlow public source], so a 2:1 environment render at 360° is SH3D's spherical image with no reshaping.
- **CPU and GPU differ by one row** [SRC]: the CPU code uses θ = π(H − filmY − 1)/H (rays one row too high, like the
  perspective camera's R-T8b offset; confirmed [EXP]); the GPU kernel uses θ = π(H − filmY)/H (pixel-exact). φ is the same.
  The screen window cannot correct it (ignored). Calibrate on the GPU.
- **Crop:** `degrees = 180` renders exactly the front hemisphere (lon ±90°, lat always ±90°, so a square film holds it)
  [EXP]. `film.subregion = x0,x1,y0,y1` (inclusive, y bottom-up) renders only a rectangle of a full-size film [EXP].
- **Film outputs** [EXP, PATHCPU]: RGB, RGB_IMAGEPIPELINE, ALBEDO, DIRECT_DIFFUSE, INDIRECT_DIFFUSE, EMISSION,
  AVG_SHADING_NORMAL and RADIANCE_GROUP are all finite and filled at 360° and 180°; INTEL_OIDN runs. Not run on PATHOCL.
- **Light tracing:** jobs run PATHOCL with no native threads, so no light tracing. If it were enabled, the environment
  camera's `GetPDF` ignores `degrees` [SRC, untested]: brightness 2× off at 180°.
- **Pixel filter** [EXP]: `film.filter.type = NONE` puts every sample at the pixel's lower-left corner (−0.5 px on both axes):
  avoid it. The default BLACKMANHARRIS (width 2.0) composes with the mapping.
- **Fisheye cost (for BL-084, not P2-7):** SunFlow's orthographic fisheye resampled from a 180° render needs M ≥ 1.57 N
  rows for an N × N fisheye at its centre, about 2.47 N² film pixels.

## 3. Depth of field (SH3D's Depth of field lens, `Camera.Lens.NORMAL`)

- **Defaults** [SRC]: `lensradius` 0 (off), `focaldistance` 10, autofocus off, `bokeh.blades` 0, `bokeh.power` 3,
  `bokeh.distribution.type` NONE (the parser overrides the constructor), `bokeh.scale` 1/1, `cliphither` 1e-3.
- **Same quantity as SunFlow's thin lens:** LuxCore's aperture is a uniform disc of radius `lensradius` in scene units
  (metres here), focused on a plane perpendicular to the view axis at `focaldistance` [SRC, EXP: blur radii on a planar edge
  5.5, 2.1, 2.8 px against 5.4, 1.8, 2.7 predicted by r·|d − f|/f; an off-axis edge in the focal plane stays sharp].
  SunFlow's `ThinLens` uses `lens.radius` as a concentric-disc radius and `focus.distance` as a plane; SH3D passes 1 and 250
  in centimetres (`PhotoRenderer.properties:47-63`), so 0.01 m and 2.5 m, and sets no `lens.sides` or `lens.rotation`. The
  ray origin sits on the near plane, which scales the radius by (f − 0.001)/f: negligible.
- **The 1 px fix (R-T8b) still holds with a lens** [EXP]: a horizontal edge at row 127.0 without the shifted window and at
  128.000 with it, for the pinhole and for r = 0.1 at f = 1, 2 and 3 (within 0.006 px).
- **How much blur SH3D's values give** [INF, from r·|1/d − 1/f|]: about 0.016 rad (≈ 15 px at 1024 px across 63°) for an
  object 0.5 m away, 0.002 rad (≈ 2 px) at 5 m, 0.004 rad (≈ 4 px) at infinity, so the sun's disc and the sky are blurred by
  about 4 px.

## 4. Untried tools (cost and risk)

| Tool | What it is | Cost / risk |
| --- | --- | --- |
| `film.subregion` | render only part of the film | free; buffers stay full size; GPU not tested |
| Bokeh (polygon, anamorphic, image) | aperture shape | free; set the distribution explicitly; polygons scaled by 0.707; SH3D uses none |
| Camera motion blur (`scene.camera.motion.N.*`) | needs 2+ keyframes | more noise; for video only; matrix convention risky |
| `clippingplane.*` | a cut plane, perspective only | not a lens tool |
| Stereo `environment_180/360` | two stacked views | doubles the pixels; no SH3D lens |
| VIGNETTING, COLOR_ABERRATION, BLOOM | lens-style image-pipeline plugins | not needed |
| Orthographic camera | parallel projection | not SunFlow's orthographic-map fisheye |

## 5. The sky behind glowing glass (BL-001)

**How the painted sky works today.** By day with a sky picture the loader adds `skymark` (`scene_loader.py:547-553`): a
`constantinfinite` light at 1e-4 in light group 1, `importance` 0, `visibility.indirect.diffuse/glossy/specular.enable`
false. Only a camera ray that has not bounced sees it; archglass and alpha cut-outs pass the ray on without counting a bounce,
so the sky behind a window still counts. RADIANCE_GROUP 1 over 1e-4 is coverage × the glass's transmission T
(`sky_layers.py:46-57, 100-117`), split by `coverage_and_transmission` (120-200); the sky's radiance S is EMISSION where the
coverage s is above 0 (110-112); the picture's colour is sampled along each pixel's ray (`sky_colour.py`). `tone.display`
(`tone.py:212-258`) takes S out, tones the rest, blends the unlit colour in, then the picture's colour D by s.
Unlit materials are layers found by material id (id 4242, kd 0, emission × 1e-4, `materials.py:98-102`; MATERIAL_ID_MASK and
BY_MATERIAL_ID record the camera ray's first hit, `engine.py:685-722`). Lamp glows are real emission made camera-only
(`materials.py:234-255`); inner glows get specular visibility back (`scene_loader.py:354-355`).

**Why stop-glass hides them** [SRC, kernel]. Stop-glass (`stop_glass_props`, `materials.py:258-272`) is LuxCore `glass` with
kt, kr black, both IORs 1 and `transparency.shadow`, no visibility flags. With kr black `GlassMaterial_Sample` always
transmits, as a real specular-transmit bounce: past it the camera ray is at depth 1 with a specular last bounce.
`CheckDirectHitVisibilityFlags` shows a light at depth 0, or after a bounce only when its flag for that bounce type is on;
the marker's specular flag is off, so it is skipped. The sky's light behind the glass lands in INDIRECT_SPECULAR_TRANSMIT,
not EMISSION (`SampleResult_AddEmission`), so the tone step does not take it out. MATERIAL_ID_MASK records the stop-glass as
the first hit, so an unlit surface behind it is lost too.

**The probe** (`stopglass_probe.py`, green channel, today's build):

| Surface | Sky marker | ALPHA | Where the sky light lands |
| --- | --- | --- | --- |
| Behind stop-glass | 0 | 0 | INDIRECT_SPECULAR_TRANSMIT 3817; EMISSION 0 |
| Open sky | 1 | 0 | EMISSION |
| Mirror | 0 | 1 | INDIRECT_SPECULAR_REFLECT |
| Floor | 0 | 1 | none |

Counts [.so]: `visibility.indirect.diffuse/glossy/specular.enable`, `transparency.shadow`, `interiorior`, `exteriorior`,
`INDIRECT_SPECULAR_TRANSMIT`, `.emission.id` 1 each; `constantinfinite`, `camerainvisible` 2 each; `RADIANCE_GROUP` 28,
`MATERIAL_ID_MASK` 4, `OBJECT_ID_MASK` 3, `ALPHA` 12, `isTransmittedPath` 4, `archglass` 20.

**Fix options.**

| | Option | Fixes | Changes elsewhere | Cost | Risk |
| --- | --- | --- | --- | --- | --- |
| a | Turn on `skymark`'s specular visibility | sky only (probe: 0.6 behind stop-glass = kt) | mirrors painted (0.9 = kr); window reflections in archglass marked; floors leak through paths off a mirror or stop-glass to the sky (mean 0.020, max 0.082, above SETTLE_FLOOR) | one property | painted-sky speckles on walls; reverses the mirror ruling (look fixes, Review Focus 1) |
| b | A second marker in light group 2, specular visibility only, read only where the camera's first hit is stop-glass (a shared stop-glass material id in MATERIAL_ID_MASK) | sky only (probe: 0.6 behind stop-glass; the mirror and floor readings are discarded by the id test) | none measured | two or three film outputs | low |
| c | Back to see-through lamp glass (archglass or `transparency`) | sky, unlit, glows | the glow on 25-75 % of samples | none | rejected by Plan 6 (its design §2.1, §9.1): glow at 0.22-0.25 of plan, flicker |
| d1 | LuxCore's ALPHA as the sky coverage | sky only (probe: 0 on open sky and behind stop-glass, 1 on mirror and floor) | the mirror rule kept; ALPHA carries no T | one film output | ALPHA reads 0.75 through archglass (why it was dropped); GPU not measured |
| d2 | Specular visibility on every glow, or the inner-glow rule extended to other lamps' glows | other lamps' glows behind glowing glass | +1-4 % room light (V2b; inner only +0.3-1.4 %); mirrors show the glows | none | bounded by the TH-50 check |
| d3 | A second, short camera-only pass for the layers | everything | two sessions in step, previews included | high | high |

Whichever sky option: S at a stop-glass pixel must come from INDIRECT_SPECULAR_TRANSMIT (EMISSION there is the glow); the mark
there is the lamp's kt × the window's T; where s = 1 the composite shows only D, so the glow over the sky must be added back
[INF]. Unlit materials behind glowing glass are fixed only by c or d3. The white point should barely move [INF].

**What a mirror shows today:** the raw physical sky, never painted (`sky_mask` 0; pinned by
`test_scene_loader.py::test_AC_12_3_a_mirror_shows_the_physical_sky`, line 1840).

**Tests that touch it:** `test_scene_loader.py` (:1164, :1664, :1774, :1802, :1815, :1840), `test_lamp_glow.py` (:327, :675,
:725, :769), `test_materials.py:72`, `test_sky_layers.py`, `test_engine.py:603-814` and `:2024`.

## 6. The sky colour for a non-pinhole camera (BL-008)

`camera_rays` (`sky_colour.py:23-33`) builds a pinhole ray per pixel centre, top row first (forward + across·right +
down·up, with tan(hfov/2) and the image's aspect). Its only product caller is `sky_view` (`sky_layers.py:75`, called once per
job from `engine.py:268`). The sun margin uses hfov/width as a pixel's angle (`sky_layers.py:80`). An equirectangular camera
needs a lens branch with the formula of §2, the sun margin's pixel angle 360°/W, the true vertical as up, and box sums that
do not wrap across the seam; the row offset must be pinned by a render test such as
`test_AC_12_3_sky_colour_image_matches_the_rendered_sky`.
