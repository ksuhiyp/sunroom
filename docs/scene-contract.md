# Scene contract v0.1 (draft)

Status: **draft for review**, Phase 0 step 3, 16 Nov 2026. The renderer side is built (Phase 1 Plan 1,
`render-core/`; it renders emissive materials as matte, Phase 1 design §6.2; unlit ones as their own colour since Phase 2
Plan 2, §5). The exporter side is built
too (Phase 1 Plan 2, package `sh3dgpu.exporter`, 17 Nov 2026): the four required golden homes export, pass the glTF
validator and the schema, and render on the GPU (M2, `docs/phase1-log.md`). What Phase 1 writes of this contract,
and what it leaves for Phase 2: §12.
Source citations use the abbreviations of `docs/audit/sunflow-tuning.md` (PR, APR, YR, PRP,
HPF3D), all under `vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/`.

The contract is what the plugin's exporter writes and what the sidecar (and later the cloud
worker) reads. Plugin and renderer are built and tested against it independently.

## 1. Package

One export = two files with the same base name:

| File | Content | Validated by |
| --- | --- | --- |
| `<name>.glb` | glTF 2.0 binary: meshes, materials, textures, point lights, camera, ground, sky image | Khronos `gltf-validator`, at most TH-14 (0) errors (AC-10-1) |
| `<name>.sh3d_render.json` | The `SH3D_render` document: everything glTF cannot say (sun, sky, area and mesh light power, lens, quality, object ids) | `schema/sh3d_render.schema.json` (AC-10-1) |

The JSON names its `.glb` and that file's SHA-256, so a mismatched pair is rejected before
rendering. The JSON is the root of a job: the sidecar reads it first, then the `.glb`.
`schema/examples/example-home.sh3d_render.json` is an illustrative instance (camera and light
values computed with the formulas below; sun values made up). Validation command: CLAUDE.md.

## 2. glTF features used

| Feature | Use | Notes |
| --- | --- | --- |
| Core meshes, `TRIANGLES` only | All geometry | Indices `UNSIGNED_INT`; `POSITION`, `NORMAL` (optional, see G8), `TEXCOORD_0` (optional) |
| Core PBR metallic-roughness | All materials | Material colours written **linear**; textures sRGB (glTF rule) |
| Core cameras (`perspective`) | Pinhole and normal lens | Fisheye and spherical have no glTF form: node pose in glTF, lens in `SH3D_render.camera` |
| Core `doubleSided` | Shapes with `CULL_NONE`, and shapes where G6 removed opposite faces | |
| Core `alphaMode` `BLEND` / `MASK` | Textured transparency (T10) | Renderer treats alpha as cut-out opacity, not transmission |
| `KHR_materials_transmission` | Glass (T9) | `transmissionFactor = 1` |
| `KHR_materials_ior` | Glass IOR (T9) | MTL optical density if > 1, else TH-12 (1.55) |
| `KHR_materials_volume` | Glass on meshes the exporter proves closed | **Phase 2.** v1 writes thin-walled glass only |
| `KHR_materials_emissive_strength` | Light-source shapes (G10) | Visual only; light **power** is in `SH3D_render.lights.mesh` |
| `KHR_materials_unlit` | Unlit materials (T11) | Added 16 Nov 2026. Renderer shows the base colour flat and never lets it light other surfaces |
| `KHR_lights_punctual` (`point`) | Furniture light sources (T1) | `intensity` in candela = `power_W` × η / 4π; radius in `SH3D_render` |
| `KHR_texture_transform` | Allowed, **not emitted in v1** | v1 bakes texture transforms into `TEXCOORD_0`, as PR does (APR:353–366). See flags |
| Node and material `extras.sh3d` | SH3D id and material kind, for tests and debugging | `SH3D_render.objects` is the authoritative id map |

`extensionsUsed` lists exactly the KHR extensions present; `extensionsRequired` stays empty,
because every extension above degrades gracefully in a viewer that lacks it (glass shows opaque).
The sidecar must support all of them.

## 3. Units and axes

SH3D model values are centimetres on a 2D plan (x right, y down the screen) plus elevation.
Java 3D, which builds the scene graph we export, uses **J3D = (plan x, elevation, plan y)** in
centimetres, Y-up, right-handed (eye at PR:601).

The contract frame **C** is metres, **Z-up**, right-handed (CLAUDE.md rule 5):

```
X_C =  x_J3D / 100      (= plan x)
Y_C = -z_J3D / 100      (= -plan y)
Z_C =  y_J3D / 100      (= elevation)
```

This is a proper rotation (+90° about X) plus scale, so winding and normals keep their meaning.

glTF itself is Y-up. To satisfy both, every glTF scene has one root node named `SH3D_world`
whose rotation is `[-0.70710678, 0, 0, 0.70710678]` (x, y, z, w: −90° about X), which maps C
to glTF's Y-up. **All vertex data, lights and the camera under it are in C.** glTF viewers show
the scene upright; a Z-up renderer (LuxCore) drops the root rotation and reads C directly.
All `SH3D_render` positions and directions are in C. (Resulting glTF world = J3D / 100.)

Colours (decided 16 Nov 2026): SH3D integer colours (0xRRGGBB) and Java 3D float colours are
treated as **sRGB-encoded** and converted with the sRGB EOTF, `lin(c)`, before export, the same
rule glTF applies to texture images. A wall picked as #808080 reflects 21.6 % (real grey paint
is about 20 %); SunFlow used the raw value, 50.2 % (PR:1343, 1426). Renders will look darker and
richer than SunFlow, which makes exposure control ([UC-31] in the requirements review)
important.

## 4. Geometry rules in the export

How each audit rule shows up in the files. The exporter walks the Java 3D graph built by its
own copy of `PhotoObject3DFactory` (CLAUDE.md rule 2).

| Rule | In the export | Tested by |
| --- | --- | --- |
| G1 | Walls and rooms built with `subpartSizeUnderLight = 0` on the snapshot clone; no subdivision triangles | AC-10-2 |
| G2 | Aerial (top) camera: rooms built with `ignoreCeilingPart = true`; no dimension-line nodes; drawing mode off | AC-17-1 |
| G3 | Node `sh3d:ground`: square of side 1E5 m centred on the origin, top face at Z = −0.001 m; `extras.sh3d.type = "ground"` | AC-10-2 |
| G4 | Wall, room and ground materials are always `OPAQUE`, never transmissive, whatever SH3D transparency says | AC-13-2 |
| G5 | Shapes with `RenderingAttributes.visible = false` are not written; shapes with transparency exactly 1 are not written unless they are light sources | AC-10-2 |
| G6 | Within each Java 3D geometry array, identical and reversed triangles are written once, compared in the written metres (two corners one float apart in centimetres can be one float in metres); the material gets `doubleSided = true` when a reversed duplicate was removed | AC-10-2 |
| G7 | `CULL_FRONT` geometry has its winding reversed (indexed and non-indexed paths); normals negated when `backFaceNormalFlip` | AC-10-2 |
| G8 | A primitive whose normals contain NaN is written **without** `NORMAL`; one whose UVs exceed 1E9 is written without `TEXCOORD_0` and untextured. Both logged in `exportReport`. The exporter also drops zero-length and infinite normals and NaN or infinite UVs (a glTF accessor cannot hold them) | AC-10-1, AC-10-2 |
| G9 | Shapes named `sweethome3d_window_mirror…` get a mirror material: `metallic 1`, `roughness 0`, base colour = diffuse tint; `extras.sh3d.kind = "mirror"` | AC-14-1 |
| G10 | Light-source shapes of a light with power > 0 get an emissive material and a `lights.mesh[]` entry; transparent ones are emitters with `visibleToCamera: false`; at power 0 they export as ordinary materials | AC-11-2 |
| G11 | Observer camera + sky texture: `sky.mode = "texture"`, by day and at night; the `.glb` holds an equirectangular PNG built as PR:276–285 (sky in the top half shifted right by X offset × width with wrap-around, the top half's vertical mirror below), referenced by `sky.texture.image` | AC-12-3 |
| G12 | `sun.enabled = sin(elevation) > TH-11`; at night no sun and no physical sky | AC-12-2 |
| G13 | `camera.lens`; image is width × width for fisheye, width × width/2 for spherical (TH-25); spherical forces pitch 0; normal lens writes `dof` with focus 2.5 m and lens radius 0.01 m (PRP values ÷ 100) | AC-05-1, AC-16-1, AC-16-2 |
| G14 *(proposed)* | UVs generated from `TexCoordGeneration` planes and texture transforms baked into `TEXCOORD_0` | AC-15-1 |
| G15 *(proposed)* | Only viewable items exported; lights on hidden levels skipped | AC-18-1 |
| G16 *(proposed)* | A light with light-source material names gets no point lights | AC-11-2 |
| G17 *(proposed)* | Point-light positions follow deformable model transformations (PR:368–430) | AC-11-3 (golden) |
| G18 *(proposed)* | Export runs on a clone of the home with an empty selection | AC-05-3 |
| G19 *(proposed)* | Light-source position = model transform × (x − 0.5, z − 0.5, 0.5 − y) (PR:1446–1448) | AC-11-3 (golden) |
| G20 *(proposed)* | Camera pose and field of view per §6 | AC-05-2 |

## 5. Materials

The material model follows the OpenPBR vocabulary, written as glTF metallic-roughness. Each row
replaces a SunFlow tuning rule. `s` = Java 3D shininess (1–128; SH3D's 0–1 value × 128,
HPF3D:994), `t` = Java 3D transparency (0–1), `d` = diffuse colour.

| SH3D case (checked in this order) | glTF material | Replaces | Tested by |
| --- | --- | --- | --- |
| Mirror shape (G9) | `baseColor = lin(d)`, `metallic 1`, `roughness 0` | — | AC-14-1 |
| Textured | `baseColorTexture`; if `t > 0` (not wall/room/ground) or the image has alpha: `alphaMode BLEND`, `baseColorFactor.a = 1 − t` | T10 | AC-13-3 |
| Untextured, `t > 0`, not wall/room/ground | Glass: `baseColor = t + (1 − t)·lin(d)` (SunFlow's tint, PR:1360–1363), `transmission 1`, `ior` per T9, `roughness 0` | T9 | AC-13-1 |
| Lighting enabled | `baseColor = lin(d)`, `metallic 0`, `roughness = r(s)` | T8 | AC-15-2 |
| Lighting disabled, or no `Material` | `baseColor = lin(colour)` (black when there is no colour, PR:1392–1401), `KHR_materials_unlit`, `extras.sh3d.kind = "unlit"` | T11 | AC-15-3 |

Roughness mapping (T8, proposal): `r(s) = clamp(1 − ln(s) / ln(128), 0.05, 1)`. Matte (s ≤ 1)
→ 1; SH3D “shiny” 0.25 (s = 32) → 0.29; s = 128 → 0.05. It is monotonic, reaches near-mirror at
SH3D's maximum, and has one tunable floor. SunFlow's own mappings (shininess / 512 reflection,
or glossiness 10^(−ln s / ln 5)) are engine-specific and dropped. Calibrated in Phase 2 against
a material test scene.

Renderer requirement for unlit: the surface shows its colour unchanged by lights and does not
light other surfaces (AC-15-3). As built (Phase 2 Plan 2, renderer 0.2.0), because LuxCore 2.10.1 cannot hide a
surface's light from other surfaces (`visibility.indirect.*.enable = false` did not stop a matte panel from lighting
the floor beside it):

- **Material.** An unlit material (`KHR_materials_unlit`, and no texture: a textured material stays textured, the table's
  order) is a LuxCore `matte` with `kd` 0 whose `emission` is its colour at `emission.gain` 1e-4 per channel
  (`materials.UNLIT_GAIN`), and material `id` 4242 (`materials.UNLIT_ID`), the same for every unlit material. At that gain
  it lights the floor beside it as a black panel does (22.972 against 22.971, measured; AC-15-3's second test holds the
  floor within 1 %).
- **Both faces.** LuxCore emits from the front of a surface only. A primitive whose material says `doubleSided` gets a
  reversed copy (winding and normals reversed, same material), 0.1 mm behind its face along the reversed normal: two
  coplanar faces tie, and the same one wins every pixel. The copy is not counted in the scene's triangles.
- **Film.** When the scene has an unlit material, the job adds two film outputs: BY_MATERIAL_ID for id 4242 (the radiance
  carried by paths whose first hit is an unlit material: colour × 1e-4 × the coverage of the pixel) and MATERIAL_ID_MASK
  (that coverage, 0 to 1). EMISSION would also hold every light the camera sees directly, so at the edge of an unlit
  surface with sky behind it the colour came out 10^5 times too large; BY_MATERIAL_ID does not.
- **Image.** `final.npz` then carries `unlit_mask` (the coverage m) and `unlit_colour` (BY_MATERIAL_ID ÷ (1e-4 × m): the
  surface's own colour), next to the radiance. Section 13: after toning, a pixel they cover is
  (1 − m) × toned + m × sRGB(clip(colour, 0, 1)), at every exposure, in previews, `final.png` and re-tones alike, and
  the automatic exposure leaves the pixels with m ≥ 0.5 out. Where 0 < m < 1 the film's radiance is already (1 − m) ×
  the background, so the background is toned as radiance ÷ (1 − m) (R21: weighted twice, an m = 0.5 edge came out 8 to
  10 levels too dark). The unlit colour is SH3D's own colour exactly, put through the sRGB curve once; SunFlow puts the
  raw colour through its own curve, so the two differ a little.
- **Limits.** Only a first hit carries the unlit layers, so an unlit surface seen through glass or in a mirror shows
  black (its own faint light is all that reaches the camera), and a single-sided unlit primitive is black from behind
  (the exporter marks thin parts `doubleSided`, which get the reversed copy).

Renderer requirement for thin glass (Phase 0 finding): glass written without
`KHR_materials_volume` is thin-walled and must let **shadow rays through** (LuxCore `archglass`).
Refracting window panes block direct sunlight, so sun patches only arrive as caustics: missing at
64 spp and speckled at 1024 spp in the Example7 test.

## 6. Camera

From SH3D `Camera` (x, y, z in cm, yaw, pitch, fieldOfView in rad, lens), copied from PR:582–627:

```
position_C = (x/100, -y/100, z/100)              z = eye elevation
pitch      = 0 if lens == SPHERICAL else pitch    (PR:605-609)
forward_C  = (-sin(yaw)·cos(pitch), -cos(yaw)·cos(pitch), -sin(pitch))
right_C    = (-cos(yaw), sin(yaw), 0)             (also valid straight up/down; replaces PR:619-624)
up_C       = right_C × forward_C
hfov       = fieldOfView, or 63° when it is 0    (HomeComponent3D:1192-1196)
yfov       = 2·atan(tan(hfov/2) · height/width)   (glTF wants vertical FOV; SH3D's is horizontal)
```

The glTF camera node has rotation columns (right, up, −forward); `perspective.aspectRatio =
width/height`, `znear = 0.01`, no `zfar`. `SH3D_render.camera` repeats pose, `horizontalFov_deg`
and the raw SH3D values so a test can recompute them (AC-05-2).

| Lens | glTF | `SH3D_render.camera` | Image | Tested by |
| --- | --- | --- | --- | --- |
| Pinhole | perspective | `lens: "pinhole"` | requested width × height | AC-05-1, AC-05-2 |
| Normal | perspective | `lens: "normal"`, `dof { focusDistance_m: 2.5, lensRadius_m: 0.01 }` unless overridden | requested | AC-16-1 |
| Fisheye | perspective (approximate preview) | `lens: "fisheye"`: 180° circular equidistant | width × width | AC-05-1 |
| Spherical | perspective (approximate preview) | `lens: "spherical"`: 360° × 180° equirectangular, horizon level | width × width/2 | AC-05-1, AC-16-2 |

The fisheye projection model (equidistant, 180°) is assumed from SunFlow's lens names and must
be confirmed against SunFlow output in Phase 2.

## 7. Environment

| Field | Meaning | Source | Tested by |
| --- | --- | --- | --- |
| `compass` | Latitude, longitude, north direction (deg), time zone, local date-time | `Compass`, `Camera.getTime()` | AC-12-1 |
| `sun.direction` | Unit vector from scene to sun, in C: J3D `getSunDirection` (APR:278–285, copied) → (d₀, −d₂, d₁) | G12 | AC-12-1 |
| `sun.enabled` | `sin(elevation) > TH-11` | G12 | AC-12-2 |
| `sun.azimuth_deg` | SH3D `Compass.getSunAzimuth(time)` in degrees: clockwise from true north, before `northDirection` is applied. Informational; the renderer uses `sun.direction` (decided 17 Nov 2026, R12) | G12 | AC-12-1 |
| `sun.tint` | `lin(lightColor) / lin(0xD0)` per channel (1 at SH3D's default 0xD0D0D0) | T4 | AC-12-1 |
| `sun.turbidity` | 6 (SunFlow's value, PR:531) until golden review | T5 | AC-17-1 |
| `sky.mode` | `"texture"` for observer camera with a sky texture, by day and at night (PR:218, 268); else `"physical"` by day, `"none"` at night | G11, T5 | AC-12-2, AC-12-3, AC-17-1 |
| `sky.texture` | `image`: glTF image index of the built equirectangular map (PNG, used by no texture); `xOffset`: SH3D's X offset, already applied to the map (for traceability); `mirroredBelowHorizon`: true; `gain`: `sky.textureGain` of `config/tunables.json` | G11 | AC-12-3 |
| `ground` | Ground node index, `lin(groundColor)` or textured, top at −0.001 m | G3 | AC-10-2 |
| `homeLightColor` | `lin(lightColor) / lin(0xD0)`: already folded into every light's colour; kept for traceability | T1–T4 | AC-11-3 |

Sun and sky use the engine's physical model (LuxCore `sun` + `sky2`) at gain 1; SunFlow's sphere
sun and its powers 10/40 (T4) and ambient occlusion (T6) are dropped. Exposure is handled by
`imagePipeline` (auto exposure by default, §13), not by scaling lights.

**Sky texture (G11, as built 20 Nov 2026).** The exporter (`SkyTexture`) builds the map as SH3D's photo renderer does
(PR:276–285): as wide as the sky image and twice as high; the top half is the sky shifted **right** by
`xOffset × width`, drawn at `W·xOffset` and `W·(xOffset − 1)` so it wraps around; the bottom half is the top half's
vertical mirror (SunFlow mirrors the unwrapped image, which leaves a black strip when `xOffset > 0`; the contract
mirrors the wrapped one). The renderer writes the image to `lux/sky.png` and adds a LuxCore `infinite` light
`skytex`: `gamma` 2.2, `gain` = `(g, g, g)` with g = `sky.texture.gain` when `sun.enabled`, and
g × `sky.textureNightFactor` (`config/tunables.json`) when it is not (dim but visible at night: SunFlow shows the
texture at night too); no `sky2`, the `sun` kept when `sun.enabled`. Its `transformation` is `diag(1, −1, 1, 1)`, a
mirror of Y: LuxCore reads its frame's direction d at u = atan2(d.y, d.x)/2π, v = acos(d.z)/π (measured); SunFlow's
`ibl` (PR:294–295) shows, in C, the image's horizontal centre along −X, a quarter of its width along −Y, three
quarters along +Y and its top row towards +Z; the mirror maps the one onto the other. `sky.textureGain`
(24281) was measured on 20 Nov 2026: a white floor under the open sky, sun off, CPU, gets the same luminance from
golden Tiny Flat's sky map at that gain as from `sky2` at sun elevation 45° (floor Y 7757.2 from `sky2`, 0.31947 from
the map at gain 1). An image the renderer cannot decode is a note (`sky texture unreadable`), and the physical sky is
rendered by day instead.

## 8. Lights and power conversion (T1, T2, T3)

SH3D light power `P` is unit-less, 0–1 (UI 0–100 %, default 0.5, HomeLight:89). All conversion
happens in **one** class, `exporter/LightUnits` (CLAUDE.md rule 6). The unit is **watts of an
equivalent incandescent bulb**, with a fixed luminous efficacy η = 13.3 lm/W (60 W ↔ 798 lm):
the renderer derives lumens and candela from it, never the other way round.

### Derivation from SunFlow

v1 keeps SunFlow's *relative* brightness between light types and powers (users tuned their
homes against it) and replaces its absolute scale with one calibrated constant. Using PR's
formulas with c = colour byte (0–255), h = home light colour byte, d = diffuse (0–1):

| Type | SunFlow (PR) | Emitted power (SunFlow units) | Contract |
| --- | --- | --- | --- |
| Point source (T1) | sphere r, L = 5P²/r² · c · h (PR:1423–1428) | 4π²r²·L = **20π²·P²·c·h**: radius cancels | `power_W = K_POINT · P²` per source |
| Mesh light (T2) | one-sided triangle mesh, L = 32P²·d·h (PR:788–790) | π·L·A = 32π·P²·d·h·A | `power_W = K_POINT · P² · A / A_REF`, A = emitting area |
| Ceiling light (T3) | sphere r 20 cm, L = (√area/3)·(cc/0xD0)·(h/255) (PR:347–353) | 4π²·400·L | `power_W = K_CEILING · √(area_m²)` per room |

`A_REF = 20π·255/32 cm² = 0.05007 m²` makes a white mesh light of that area equal one white
point source of the same P, exactly as in SunFlow. `K_CEILING = 0.04101 · K_POINT` W per metre
of √area (same ratio as SunFlow at default colours). Each point source of a multi-source lamp
gets the full power, as in SunFlow (PR:1410–1413).

Colour (linear, per channel, 1 = white under default light colour):

```
point:   colour = lin(sourceColor) · lin(homeLightColor) / lin(0xD0)
mesh:    colour = lin(d)           · lin(homeLightColor) / lin(0xD0)
ceiling: colour = lin(ceilingLightColor)/lin(0xD0) · lin(homeLightColor)/lin(0xD0)
```

Proposed constants (initial guesses, set by calibration; see flags on where they live):

| Constant | Value | Why |
| --- | --- | --- |
| `K_POINT` | 240 W | SH3D default P = 0.5 → 60 W, a familiar bulb |
| `A_REF` | 0.05007 m² | Derived from PR, not tuned |
| `K_CEILING` | 9.84 W/m (= 0.04101 · K_POINT) | 9 m² → 30 W, 16 m² → 39 W, 36 m² → 59 W |
| η | 13.3 lm/W | Incandescent-equivalent watts |

What gets written:

- **Point sources** → glTF `KHR_lights_punctual` point light on its own node (with
  m = max channel of colour: `color = colour / m`, `intensity` in cd = `power_W · η · m / 4π`)
  **and** `lights.point[]` with `power_W`, colour,
  `radius_m` (diameter × width / 2, else 0.0325 m; PR:1440–1444) for soft shadows. Skipped when
  P = 0, the level is hidden, or the light has light-source material names (G15, G16).
  *Renderer note (LuxCore, `render-core`):* the renderer reads `lights.point[]`, not the glTF light,
  and gives LuxCore a `sphere` light of radius `radius_m` with `normalizebycolor = false`, `color` =
  the `color` of the entry as given (linear, not divided by its maximum channel) and `power` =
  `power_W`. LuxCore's default `normalizebycolor = true` would divide the colour by its luminance
  and brighten tinted lamps (measured 1.7× for (1, 0.5, 0.25)); with `false` the light's
  radiance is power × colour per channel, as SunFlow's L ∝ c · h. The glTF line above stays as it
  is: glTF's colour and intensity semantics (unit colour, candela) are separate from this.
- **Mesh lights** → emissive material in glTF (visual) and `lights.mesh[]` with `power_W`,
  colour, area and `visibleToCamera`.
  *Renderer note (LuxCore, `render-core`):* the renderer reads `lights.mesh[]`, not `emissiveFactor`. The primitives
  with an entry's `node` and `material` each get their own LuxCore material: the glTF material mapped as in §5, plus
  `emission` = the entry's `color`, `emission.power` = `power_W` × the primitive's area / the area of all the entry's
  primitives, `emission.efficency` = η and `normalizebycolor` false (LuxCore spreads `emission.power` over the one mesh
  an object is, so a lamp of several primitives must be split by area). `visibleToCamera` false makes the objects
  `camerainvisible`: lit and lighting as ever, seen by no camera ray. LuxCore emits from the front face of a
  triangle only, which is how the area is counted (one-sided, as SunFlow's), so a light-source material that is
  `doubleSided` emits from its front face alone: no reversed copy is made for emitters (that is for unlit panels), and
  its watts are not doubled. The two emit equal flux, but a square of area `A_REF` facing down puts its watts into the
  half space below and a point light spreads them over a sphere, so right below at 2 m the floor gets 4.0 times the
  light (planning measurement; 3.97 on the CPU, `test_scene_loader.py`'s AC-11-3 test). An entry that matches no
  primitive, or whose colour is black, adds no light (the first with a note).
- **Ceiling light option** → no geometry in glTF. `lights.area[]` gets one polygon per room with
  a visible ceiling on a visible level: the room outline 0.01 m below the ceiling height
  (computed as PR:313–345), facing down, one-sided, invisible to camera. A soft area light, not
  SunFlow's 20 cm sphere (T3). The outline is the area the room's points enclose (`new Area(room shape)`, as
  `Room.getArea()` and the 3D view take it): each closed outline of it is one entry, so a self-crossing room gives one
  per region and a region its outline goes round twice is lit once; an outline round a hole is cut through the hole
  until no piece has one (a polygon holds no hole). The room's `K_CEILING · √area` is shared among its entries by area.
  *Renderer note (LuxCore, `render-core`):* each entry is a mesh of its own, its polygon ear-clipped in its plane
  (`polygons.py`, NumPy) and turned to face `normal`, with a black material emitting `power_W` in `color` as a mesh
  light's does (efficacy η, `normalizebycolor` false). Invisible to the camera, it is also fully transparent
  (`transparency` 0, object `camerainvisible`): no ray stops at it, so the ceiling 1 cm behind is seen and lit, lamps
  under it still light the ceiling, and the light comes back off the ceiling into the room. (A light that stopped rays
  left the ceiling black and the floor 5 % darker; the transparent one lights the floor as an opaque one does, to
  0.02 %, PATHCPU.) LuxCore emits from the front face only, which is `oneSided`; an entry with `oneSided` false is
  rendered one-sided with a note, one of no area adds a note, a black one is skipped.

### Calibration plan (Phase 2)

1. **Scenes** in `golden/`: `calib-point` (closed 4 × 4 × 2.5 m white room, one single-source
   lamp; P ∈ {0.25, 0.5, 1}; source colours white, red, warm), `calib-mesh` (same room, catalog
   lamp with light-source shapes), `calib-ceiling` (ceiling light on; rooms of 9, 16, 36 m²),
   `calib-mixed` (one point lamp and one mesh lamp at equal P).
2. **Render** each with SunFlow level 4 and the GPU path, same camera and size, GPU at fixed
   exposure (no auto exposure) for the duration of calibration.
3. **Measure** mean linear luminance of fixed patches (floor under the lamp, far wall) in both,
   SunFlow's 8-bit output converted with `lin()`.
4. **Check ratios, then fit scale.** GPU must reproduce SunFlow's ratios: P² law (P = 1 vs 0.5 →
   4×), mesh vs point, ceiling vs point, and hue per colour. Only then fit `K_POINT` so a
   default lamp reads as a plausible 60 W bulb under auto exposure. `A_REF` is checked, not fitted;
   a 2× miss means SunFlow's mesh lights are two-sided.
5. **Record** a calibration table (P, colour, SunFlow patch, GPU patch, ratio error) in this file
   and the constants in config; Suhayb signs off on the images.

Pass criteria: AC-11-1 (power 0 or off = no contribution), AC-11-3 (ordering and hue follow the
table), AC-19-1 (ceiling light on/off).

## 9. Quality presets

`quality.preset` maps to fixed engine stops (AC-21-1). The values live in `config/tunables.json`
(`presets`); this table mirrors them. They are placeholders until the Phase 0 benchmark (TH-08)
sets them:

| Preset | Halt samples / pixel | Halt time cap | Max path depth | Denoise |
| --- | --- | --- | --- | --- |
| `draft` | 16 | 30 s | 8 | on |
| `standard` | 64 | 120 s | 12 | on |
| `high` | 128 | 600 s | 16 | on (AC-20-1) |
| `custom` | as given | as given | as given | as given |

Rendering stops at whichever halt comes first. `quality.device` is `auto` (GPU, then CPU
fallback), `gpu` or `cpu`. The renderer uses `quality.device` and `quality.denoise` unless the render
request overrides them (`docs/protocol-v1.md`).

Renderer requirement (Phase 0 finding, `docs/phase0-results.md`): when `denoise` is on, the
renderer must give OIDN **albedo and normal** guide passes; colour-only denoising smears
textures. Phase 0 measured 64 spp + guided OIDN at 18.3 s for Example7 at 1024 px on an
RTX 3070 Ti, 13.5× SunFlow level 4 on the same PC.

## 10. Object ids

Every exported SH3D item gets an entry in `objects[]`: SH3D id (`HomeObject.getId()`,
HomeObject:171), type (`wall`, `room`, `furniture`, `light`, `ground`), level id, name, and the
glTF node indices it produced. The same id is in each node's `extras.sh3d.id`. Ids let a later
`EDIT` message replace one item without re-sending the scene, and let tests find nodes by SH3D
object (AC-10-2, AC-18-1).

## 11. Flags

Decided with Suhayb on 16 Nov 2026 (also in `docs/decisions.md`):

1. **Axes:** data in Z-up metres under one Y-up root node `SH3D_world` (§3).
2. **Unlit:** `KHR_materials_unlit` added to the extension list (§2, §5).
3. **Colour space:** SH3D colours are linearised (§3).
4. **Mesh-light power** scales with emitter area, as in SunFlow (§8); revisit after the
   Phase 2 calibration.

Still open, minor:

5. **`KHR_texture_transform`** stays allowed but is not emitted in v1 (transforms are baked
   into UVs like PR does). Matters only if textures are later shared between shapes.
6. **Calibration constants** (`K_POINT`, `K_CEILING`, η, roughness floor, preset values) are
   tunables, not thresholds. A Tunables sheet in the workbook would keep them out of code
   (see `docs/requirements/review.md`); your workbook, your call.

## 12. Phase 1 exporter: what it writes

The Phase 1 exporter (`sh3dgpu.exporter`, 17 Nov 2026) writes this contract with these limits and choices, from the
plan's rulings and the decisions of `docs/decisions.md` (section “Phase 1 Plan 2”):

- **Package:** `scene.glb` + `scene.sh3d_render.json` in a folder named after the home (§1's `<name>` is `scene`).
  Export Render Scene… defaults to `%LOCALAPPDATA%\Sunroom\exports\<home>-<yyyyMMdd-HHmmss>\`
  (`~/.local/share/Sunroom/exports` outside Windows).
- **Lights:** point sources, mesh lights and ceiling lights (§8). `lights.area` holds the ceiling lights (T3, Phase 2
  Plan 2) when the export asks for them (`ExportOptions.ceilingLights`: GPU Photo's **Ceiling lights** box, which starts
  from the home's ceiling light colour > 0 as SH3D's photo panel reads it, PhotoPanel:440; Export Render Scene… takes
  the home's setting), else it is empty. The colour is the home's ceiling light colour, or SH3D's default 0xD0D0D0 when
  the home's is 0 and the box is on (what SH3D's own box writes, PhotoPanel:449), passed to `CeilingLights`: no home is
  written, the snapshot's clone included. Rooms are the home's (PR:305), the ceiling height is copied from PR:309–345.
  A light with light-source material names gets no point light (`G16.lightsWithoutPointSources`). When its power is
  above 0, its light-source shapes (G10, `G10.lightSourceShapes`) are mesh lights (Phase 2 Plan 2): each keeps the
  material of its §5 case with `emissiveFactor` = colour / max(1, largest channel) added (visual only), and
  `lights.mesh[]` has one entry per (glTF node of the light's mesh, glTF material), the pair the renderer matches
  primitives by: `area_m2` = the sum of those primitives' triangle areas in C, `power_W` = `K_POINT · P² · area_m2 / A_REF` (the
  light's power spread over its primitives by area), colour = lin(the Material's diffuse colour, else the
  ColoringAttributes colour, else black; PR:778–787) · `homeLightColor`, and `visibleToCamera` false when every one of
  them is fully transparent: those are emitters now, no longer skipped (`G10.invisibleEmitters`; SunFlow's
  `invisible_triangle_mesh_light`, PR:1222). A material whose triangles have no area gets no entry
  (`G10.emittersWithoutArea`). At power 0 the shapes export as ordinary materials and a fully transparent one is
  skipped (`G5.transparentShapes`). Power above 1 is capped, once per light, for point sources and mesh lights alike
  (`T1.clampedPowers`). A source without a diameter gets SH3D's 3.25 cm default radius, silently, as PR:1440–1444
  does; one whose diameter × width gives a radius that is not a positive finite number (a diameter of 0) gets the same
  default and is counted (`T1.defaultedRadii`). Hidden pieces inside a visible group give neither geometry nor light
  (R13).
- **Sky:** `sky.mode` is `texture` for the observer camera of a home with a sky texture, by day and at night (G11,
  Phase 2 Plan 2: the map is one more image of the `.glb`, §7), else `physical` by day and `none` at night;
  `sky.groundAlbedo` only with the physical sky. A sky image Java cannot read fails the export, as it fails SH3D's
  photo (PR:272–274).
- **Items:** 3D labels and polylines are skipped (`D1.skippedItems`), line geometry too (`D1.lineGeometries`).
  An item with no geometry (all its shapes hidden, e.g. on a level above the selected one) is still listed in
  `objects[]`, with `nodes: []`.
- **Materials:** walls, rooms and the ground stay `OPAQUE` even with an alpha texture (R10); a transparent,
  untextured shape with no `Material` is unlit (R11). A shape SH3D draws textured whose image the export cannot
  show (its UVs dropped by G8, or a texture that did not embed) is written untextured but never as glass: it keeps
  its lit or unlit colour and, when transparent (not wall, room or ground), `alphaMode BLEND` with
  `baseColorFactor.a = 1 − t`, the opacity of the textured row (T10). `TEXCOORD_0` is written only for a textured
  material.
- **Textures:** the original PNG or JPEG bytes when the texture's file holds them, else the decoded image as PNG
  (Java 3D has rescaled a non-power-of-two image by then); one glTF image per Java 3D texture; a texture has alpha
  only if some pixel's alpha is below 255.
- **Report:** `exportReport` always holds the counters of G5–G8 (0 when a rule removed nothing), plus any other
  rule's counters that are not zero.

## 13. Image pipeline

`imagePipeline` says how the renderer turns its linear image into the 8-bit sRGB image people see (UC-31; Phase 2
Plan 2, renderer 0.2.0). LuxCore only renders linear images (with guided OIDN when denoising); the renderer tones
them itself, in one NumPy function (`render-core/sunroom_render/tone.py`, `display`), for every preview, `final.png`
and every re-tone, so the previews and the final image look the same. Each job saves its linear image as `final.npz`
next to `final.exr` (the same pixels), so a finished job can be toned again without rendering
(`docs/protocol-v1.md` §5.4).

| `tonemap` | Scale before the curve | Curve | Use |
| --- | --- | --- | --- |
| `auto` (default) | 2^(auto_EV + `exposure_EV`) | filmic | everything; `exposure_EV` is the brightness offset on the automatic exposure (0 = automatic) |
| `filmic` | 2^`exposure_EV` | filmic | a fixed exposure with the same curve |
| `linear` | 2^`exposure_EV` | clip to [0, 1] | comparisons (no curve) |

Then every mode applies the sRGB encoding (IEC 61966-2-1) per channel, × 255, rounded. `output` is always `"sRGB"`.

- **Automatic exposure** (`auto`): auto_EV = log2 k, with

  k = key / (L̄^a · L_ref^(1 − a)),  L̄ = exp(mean(log(max(Y, luminanceFloor))))

  where Y is the Rec. 709 luminance (0.2126 R + 0.7152 G + 0.0722 B) of each linear pixel, the mean is taken over
  the image's pixels except the unlit materials' (those they cover by half or more; their own colour is put back after
  toning, section 5),
  `a` is the adaptation and L_ref the reference luminance. With `a` = 1 every image is brought to the key, so a night
  render would look as bright as a day one; with `a` = 0 every image gets one fixed exposure, key / L_ref. Between
  them, an image 100 times darker than another gets 100^a times the exposure (a = 0.8: about 5.3 EV more for 6.6 EV
  less light), so a lamp-lit night stays darker than the day but readable (AC-31-1). L_ref is the L̄ of a typical day
  home. An image with nothing to measure gets L̄ = L_ref.
- **Filmic curve:** Narkowicz's fit of the ACES curve (2015), per channel,
  f(x) = clip(x (2.51 x + 0.03) / (x (2.43 x + 0.59) + 0.14), 0, 1), with negative values taken as 0. It rolls bright
  values off instead of clipping them: the 8-bit value reaches 255 only at x ≈ 6.4 after exposure (about 35 times a
  key of 0.18), so a sunlit window keeps its gradations instead of a flat 255 (AC-31-1; the clip of `linear` reaches
  255 at x = 1).
- **Where the values live:** `key`, `adaptation`, `referenceLuminance` and `luminanceFloor` are `tone` in
  `config/tunables.json` and nowhere else. `referenceLuminance` is the median L̄ (`tone.log_average_luminance`, in
  LuxCore's radiance units) of the four golden day homes in the Phase 1 baseline of 20 Nov 2026
  (`plugin/tools/compare.py`, run folder `%LOCALAPPDATA%\Sunroom\compare\20261120-021630`): Example7 385.076, Modern
  Flat 29.512, Tiny Flat 98.085, Alps Hotel 5445.613, median 241.581. Phase 2 Plan 2's calibration (Task 11) sets
  the final values. The
  package carries `tonemap` and the `exposure_EV` the job starts with (−20 to 20, the schema's range; GPU Photo's
  brightness from Phase 2 Plan 2 Task 4); the protocol's `tone` message changes the exposure of a running or finished
  job. The re-tone bar is TH-35 (proposed: 2 s at 1024 × 768), `checks.retoneMax_s`.
