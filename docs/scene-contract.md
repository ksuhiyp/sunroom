# Scene contract v0.1 (draft)

Status: **draft for review**, Phase 0 step 3, 16 Nov 2026. The renderer side is built (Phase 1 Plan 1,
`render-core/`; it renders emissive materials as matte, Phase 1 design §6.2; unlit ones as their own colour since Phase 2
Plan 2, §5). The exporter side is built
too (Phase 1 Plan 2, package `sh3dgpu.exporter`, 17 Nov 2026): the four required golden homes export, pass the glTF
validator and the schema, and render on the GPU (M2, `docs/phase1-log.md`). What the exporter writes of this contract
(Phase 1, with Phase 2 Plan 2's mesh lights, sky texture and brightness, 20 Nov 2026, and the look fixes' ceiling
spheres, plugin and renderer 0.3.0): §12.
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

**The renderer never changes the package.** It may draw a package's textures smaller than they are (Phase 3 Plan 3,
AC-22-1; design `docs/superpowers/specs/2026-12-23-phase3-plan3-crash-vram-design.md` §5.4): when a GPU job would not fit
in the GPU memory free at the time, it halves the texture that takes the most memory (ties by glTF texture index), again
and again until the job fits, never below `memory.textureFloorPx` (512 px, SH3D's own preferred imported-texture size)
on the longer side, and never the sky picture (§7). Only its own copy under the job folder's `lux/` is halved (area
average, lossless PNG); the `.glb` and its hash are untouched, `renderer.log` names each halved texture, and
`done.texturesReduced` says how many (`docs/protocol-v1.md` §3.4). A home whose textures fit, at a size that fits, is
drawn exactly as before: no texture shrunk, every texture the package's bytes (AC-22-2). A CPU job never shrinks a
texture. When the job does not fit even with every texture at its floor, it is refused before anything is loaded
(`too-large`, `docs/protocol-v1.md` §4).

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
| `KHR_materials_emissive_strength` | Allowed, **not emitted** | A light-source shape (G10) carries core `emissiveFactor` only (colour / max(1, largest channel), visual only, §12); light **power** is in `SH3D_render.lights.mesh`, which is what the renderer reads |
| `KHR_materials_unlit` | Unlit materials (T11) | Added 16 Nov 2026. Renderer shows the base colour flat and never lets it light other surfaces |
| `KHR_materials_specular` | Lit or textured materials with Java 3D shininess `s > 1` and a specular colour that is not black (T8) | Added 20 Nov 2026 (look fixes; Suhayb). Only `specularColorFactor` = the Java 3D `Material`'s specular colour, **linearised like every colour of this contract**; `specularFactor` stays at its default 1. Never on a mirror, glass or unlit material. Renderer 0.3.0 draws SunFlow's `uber` layer from it (§5) |
| `KHR_lights_punctual` (`point`) | Furniture light sources (T1) | `intensity` in candela = `power_W` × η / 4π; radius in `SH3D_render` |
| `KHR_texture_transform` | Allowed, **not emitted in v1** | v1 bakes texture transforms into `TEXCOORD_0`, as PR does (APR:353–366). See flags |
| Node and material `extras.sh3d` | SH3D id and material kind, for tests and debugging; a glass material's `windowGlass: true` (the glass of a door or window, §5) is **read for rendering** | `SH3D_render.objects` is the authoritative id map. `windowGlass` added 12 Dec 2026 (plugin 0.4.2, Plan 9 decision D1); `plugin/tools/validate_package.py` checks it, since the schema has no glTF material part |

`extensionsUsed` lists exactly the KHR extensions present; `extensionsRequired` stays empty,
because every extension above degrades gracefully in a viewer that lacks it (glass shows opaque, a shiny sofa matte).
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
| G3 | Node `sh3d:ground`: square of side 1E5 m centred on the origin, top face at Z = −0.001 m; `extras.sh3d.type = "ground"`. The package keeps −0.001 m, and so does the renderer's drawing of it; what the renderer (0.10.3) changes is the mesh: at load it cuts every primitive of the ground node into tiles along a grid of lines, so that no ground triangle near the scene has an edge longer than `geometry.groundTile_m` (32 m: cells of 16 m over the scene's box and one cell beyond it, then rings that double out to the 1E5 m edge). The top, the outline, the material, the UVs and the normals are the package's, the cuts are the same lines for every ground primitive and meet without a crack (no T-junction), and `groundTile_m` 0 draws the ground as exported. A scene box so big that the grid over it would pass 16,384 cells (`ground_tiles.MAX_NEAR_CELLS`, 2 km at the 16 m cell) gets cells doubled until it fits, and the job's notes say so. Why: on the GPU a ray at the floor can hit a 1E5 m triangle 1 mm under it (float32: a hit's error is about (the operand's size: the edge plus the ray's length, or the distance from the origin) × 2⁻²³, which is 1E5 × 2⁻²³ ≈ 12 mm for that triangle, 6 mm being its half-size, 5E4 m) and the floor's albedo and bounced light came out wrong. The bound for 1 % of the gap is an operand of 0.01 × 0.001 m × 2²³ = 84 m, and the near-field maximum edge, the 22.6 m diagonal of the 16 m cell, is 3.7 times under it; the 1 % is a margin, not the failure point, which needs about 1 mm, about 8 km of operand. The failure was seen on a single-quad ground (the test room); SH3D's own exports are a frame plus an inner ±50 m piece with holes under the rooms, so on the 30 real homes the tiling changes nothing measurable: it guards the contract's ground as specified. `geometry.groundGap_m` (0.001) stays as a fallback that moves the ground's top to −`groundGap_m` (a ground already lower is drawn as it is); renderer 0.10.2 set it to 0.03 m, which let sunlight through a seam under one home's floor (`docs/decisions.md`, 9 Dec 2026) | AC-10-2 |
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
| Textured | `baseColorTexture`; if `t > 0` (not wall/room/ground) or the image has alpha: `alphaMode BLEND`, `baseColorFactor.a = 1 − t`; `roughness = r(s)` and the specular layer as the lit row, from the Material's shininess and specular colour (PR:1316–1322) | T10, T8 | AC-13-3 |
| Untextured, `t > 0`, not wall/room/ground | Glass: `baseColor = t + (1 − t)·lin(d)` (SunFlow's tint, PR:1360–1363), `transmission 1`, `ior` per T9, `roughness 0` | T9 | AC-13-1 |
| Lighting enabled | `baseColor = lin(d)`, `metallic 0`, `roughness = r(s)`; with `s > 1` and a specular colour that is not black also `KHR_materials_specular` with `specularColorFactor = lin(specular colour)` | T8 | AC-15-2, T8 |
| Lighting disabled, or no `Material` | `baseColor = lin(colour)` (black when there is no colour, PR:1392–1401), `KHR_materials_unlit`, `extras.sh3d.kind = "unlit"` | T11 | AC-15-3 |

Window flag (EX2, plugin 0.4.2, Plan 9 decision D1, 12 Dec 2026). The glass of a door or window (a `HomeDoorOrWindow`;
the snapshot flattens furniture groups, so a window inside a group counts) gets `extras.sh3d.windowGlass: true` beside
`kind = "glass"`. The flag is set per node, on the piece's own copy of the glass material, so a glass table or vase with
the same glass values keeps the unflagged material and a different material index; only a glass material is ever
flagged (the frame of a window, its mirror or an unlit shape is not). It is additive: an older renderer ignores it and
draws the glass as before. An open doorway has no glass and so nothing flagged. The renderer reads it to give window
glass its own material id and the view through it its own exposure.

Roughness mapping (T8; SunFlow's, since the look fixes, 20 Nov 2026, plugin 0.3.0): SunFlow's glossiness
`g = 10^(−ln s / ln 5)` (PR:1326, 1378), the Phong exponent `n = 1 / g`, the Beckmann width `α = √(2 / (n + 2))` and
`roughnessFactor = √α`, clamped to `[roughnessFloor, 1]` (`config/tunables.json`: 0.05 until renderer 0.8.2 and plugin 0.4.0, **0** since
renderer 0.9.0 and plugin 0.4.1, BL-135: the settings review rendered the pack with the floor at 0 and no case showed a
difference, `docs/decisions.md`, 7 Dec 2026); matte (`s ≤ 1`) → 1. The
renderer squares the factor, so LuxCore's `glossy2` roughness is `α`. `s` = 2, 16, 64, 128 give 0.808, 0.437, 0.268,
0.2096; SH3D's “shiny” 0.25 (`s` = 32) 0.343. This replaces Phase 2 Plan 2's proposal `r(s) = clamp(1 − ln(s) / ln(128),
0.05, 1)` (`s` = 32 → 0.29, `s` = 128 → the floor), which had no SunFlow basis and no specular colour. The function takes
the shininess only: a shiny material whose specular colour is black gets the roughness above but no layer (below).

Specular layer (T8, `KHR_materials_specular`, decided with Suhayb on 20 Nov 2026). For an observer camera at best quality,
the way every SunFlow reference is made and SH3D's own best photos of observer views come out (PR:676–684, 218), SunFlow
draws a material with `s > 1` with its **`uber`** shader (PR:1316–1336 textured, 1369–1387 lit): the diffuse colour (or
texture) plus a glossy layer of colour `√(Ks) / 2` per channel (PR:1323–1325, 1375–1377), `Ks` being the Java 3D
`Material`'s specular colour (the model's MTL `Ks`; Java 3D's default white when the MTL gives none; `(s', s', s')` for a
piece with its own shininess `s'`, HPF3D:993) — a mirror reflection of strength `s / 512` (`shiny_diffuse`) is only the
top camera's and the lower qualities' shortcut, and GPU Photo has one mapping for every camera. The exporter writes the
specular colour as `extensions.KHR_materials_specular.specularColorFactor` for a lit or textured material with `s > 1`
and a specular colour that is not black; never for a mirror, glass or an unlit material. A material with `s > 1` and a
black specular colour has no extension and so no specular layer: the renderer keeps Plan 2's dielectric `ks` 0.04 for it
(a faint glint, the physically based look; SunFlow shows none) and it takes the roughness above like any `s > 1` (at
`s` = 64, `α` 0.020 under Plan 2's formula, 0.072 now). A material with `s ≤ 1` is matte as before. The colour is
**linearised like every colour of this contract** (§3).
The renderer (0.3.0): `glossy2`, `ks = √(specularColorFactor) / 2` per channel on that linear value (not on SunFlow's raw
`Ks`), roughness `roughnessFactor²`, and `kd` the base colour (or texture) × g, g = 1 ÷ (1 − `ks`) per channel (ruling
R21, the look fixes' fix wave), then × one factor s = min(1, 1 ÷ max over the channels of g × the base's brightest
value) for all three channels (ruling R22, the fix wave's second round), so no channel passes 1 and the hue the coat
leaves is the base colour's exactly: LuxCore 2.10.1's `glossy2` dims its diffuse base by 1 − Schlick(`ks`), about
1 − `ks` off the highlight, where SunFlow's `uber` adds its glossy layer over an unchanged diffuse. Without the
compensation a default white-`Ks` piece (`ks` 0.5) showed about half its colour off the highlight (final review I3: a red
panel at 0.54 of its matte red under a side lamp; pink-grey under a white sky); with it a shiny panel off the highlight
is 1.01 to 1.04 of its matte colour, the coat's own faint sheen included (`test_scene_loader.py`, within 5 %). For a
light colour under a white coat (a channel of 0.5 and above) s is below 1: the material keeps its hue and is dimmer than
its matte self off the highlight (beige (0.8, 0.7, 0.55): `kd` (1, 0.875, 0.6875), 0.66 of its matte brightness, its hue
within 0.003 of matte's, measured). R21 had capped each channel at 1 on its own (`glossy2` does so too), which changed
the hue of every such colour: beige became a neutral grey, light wood (0.7, 0.45, 0.25) hue (1, 0.9, 0.52) against
(1, 0.64, 0.36), a gold (1.0, 0.729, 0) `kd` (1, 1, 0) (re-review N1: 27 untextured materials in the four golden homes'
final packages). For a texture the base's brightest value is its brightest texel per channel (Pillow's extrema of the
8-bit values, decoded with the imagemap's gamma 2.2, taken where the scene loader decodes the image anyway: 0.007 to
0.032 s per golden home) times the colour factor, and the same g × s scales every texel (a `scale` texture), so each
texel keeps its hue (a two-colour light texture: within 0.008); an image Pillow cannot read counts as white at its
brightest. Without the extension,
`ks` is the dielectric 0.04 below roughness 1, else `matte`, Plan 2's renderer mapping, `kd` as given. The reason for the
square root and the half on the linear value: our diffuse colour is linear too, so the specular-to-diffuse ratio stays
nearer SunFlow's (for a grey `Ks` and a grey diffuse of 0.5 as SH3D stores them, `ks / kd` is 0.71 in SunFlow, 1.08 here,
1.65 with the raw `Ks` over the linear diffuse). That ratio compares layers that add up, as SunFlow's do and ours do again
with the compensation (for a light colour, s dims the base a little); before it, our diffuse was halved under a white `Ks` and the ratio about twice
1.08 (final review I3). With the compensation per channel a tinted specular colour no longer tints the surface off the
highlight (a red specular colour (1, 0.05, 0.05) on a grey panel: its red 0.64 of its green before, about 1 now); the
highlight's red is 4.1 times its green.

Other viewers: `KHR_materials_specular`'s `specularColorFactor` scales the dielectric F0 (0.04 at IOR 1.5) of glTF's
metallic-roughness model, so a viewer that implements it shows these materials with an ordinary dielectric glint (white
`Ks`: F0 × 1) of their roughness, not SunFlow's `uber` layer; only this renderer reads it as the layer's colour. A viewer
without it ignores the extension (§2).

**The albedo cap** (BL-130, BL-135; renderer 0.9.0, `materials.albedoCap` 0.85 in `config/tunables.json`, Suhayb, 7 Dec
2026). SH3D's white (1, 1, 1) reflects all its light, where white interior paint reflects 0.8 to 0.9 (its light
reflectance value, LRV: BS 8493:2008+A1:2010 defines it and gives no value for white; the range is a trade guide's, and
the value 0.85, its middle, the design's judgement, `config/settings-ledger.json`). The renderer scales an **opaque**
material's base colour by min(1, cap ÷ m), m the brightest channel of the base colour (of a texture, the brightest
texel per channel, read as the coat's compensation reads it, times the colour factor): a colour above the cap comes
down with its hue kept (cream (1, 1, 0.855) becomes (0.85, 0.85, 0.727); a cap on each channel would turn it grey), a
darker colour is untouched, and a texture takes the factor through its `scale` texture. It is worked out before the
coat's compensation above, so a wall with a strong coat (`ks` of about 0.15 or more), whose base the compensation
already scales down, is not darkened by it. **Not capped:** glass (drawn as `archglass` or `glass`), a mirror, and an
unlit material (a textured one too: the module draws it with no specular layer). The lamp planner reads a lamp's
reflector colour through the same function (`materials.capped_base_colour`), so the planning rays see the walls the
render has. A cap of 1 or more is off (the colours as SH3D gives them, renderer 0.8.1). The cap is the renderer's: the
package holds SH3D's own colours, and `roughnessFloor` 0, the one value of this part that is also the exporter's, is in
the plugin's export config. It changes no light unit (§8): `kPoint_W` is a real bulb's strength, and `kCeilingFactor`
is a ratio of two lights that meet the same capped walls: the calibration run `20261207-143044` on renderer 0.9.0 gave
ceiling over point 0.6560 on the floor and 0.6563 on the wall, against 0.6561 on 4 Dec (`20261204-195102`), within
0.03 % of the 1 % bar, so no constant moved.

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
  Since renderer 0.12.0 the same copy is made for a `doubleSided` primitive of a **coated** material (a LuxCore `glossy2`:
  a specular colour or a dielectric coat), because LuxCore's `glossy2` also coats the front face only: from behind it is
  the diffuse base alone, black for a base of 0, as a shiny black frame's inner face was (MT1). A double-sided coated
  material is so coated on both faces, as glTF 2.0's `doubleSided` says (and G6: the exporter marks it when it removed a
  reversed duplicate). Not copied: a matte or mirror material, which LuxCore shades alike on both faces; glass, whose two
  sides are the faces of one body; an emitter; and a coated material that is alpha-blended (transparency), where the copy
  would apply the alpha twice (0.447 for 0.659 at alpha 0.5): its back face keeps no coat.
- **Film.** When the scene has an unlit material, the job adds two film outputs: BY_MATERIAL_ID for id 4242 (the radiance
  carried by paths whose first hit is an unlit material: colour × 1e-4 × the coverage of the pixel) and MATERIAL_ID_MASK
  (that coverage, 0 to 1). EMISSION would also hold every light the camera sees directly, so at the edge of an unlit
  surface with sky behind it the colour came out 10^5 times too large; BY_MATERIAL_ID does not.
- **Image.** `final.npz` then carries `unlit_mask` (the coverage m) and `unlit_colour` (BY_MATERIAL_ID ÷ (1e-4 × m): the
  surface's own colour), next to the radiance. Section 13: after toning, a pixel they cover is
  (1 − m) × toned + m × sRGB(clip(colour, 0, 1)), at every exposure, in previews, `final.png` and re-tones alike, and
  the automatic exposure leaves the pixels with m ≥ 0.5 out. Where 0 < m < 1 the film's radiance is already (1 − m) ×
  the background, so the background is toned as radiance ÷ (1 − m) before the blend (the plan's formula without that
  division weighted the background twice: an m = 0.5 edge came out 8 to 10 levels too dark). The unlit colour is
  SH3D's own colour exactly, put through the sRGB curve once; SunFlow puts the raw colour through its own curve, so the
  two differ a little.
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

| Lens | glTF | `SH3D_render.camera` | Image | Drawn by the renderer (0.8.0) | Tested by |
| --- | --- | --- | --- | --- | --- |
| Pinhole (SH3D's Default) | perspective | `lens: "pinhole"` | requested width × height | LuxCore `perspective`, no lens | AC-05-1, AC-05-2 |
| Normal (SH3D's Depth of field) | perspective | `lens: "normal"`, `dof { focusDistance_m: 2.5, lensRadius_m: 0.01 }` unless overridden | requested | LuxCore `perspective` with `lensradius` and `focaldistance`: a thin lens | AC-16-1 |
| Fisheye | perspective (approximate preview) | `lens: "fisheye"` | width × width | **not rendered: the Default lens at the square image, with the note `fisheye lens rendered as pinhole`, until BL-084** | AC-05-1 |
| Spherical | perspective (approximate preview) | `lens: "spherical"`: 360° × 180° equirectangular, horizon level | width × width/2 | LuxCore `environment` at 360° | AC-05-1, AC-16-2 |

**The lenses as built** (renderer 0.8.0; Phase 2 Plan 7: AC-16-1, AC-16-2, AC-05-1, BL-003, BL-004; `lenses.py`,
`scene_loader.apply_camera`; `docs/decisions.md`, 29 Nov 2026). `lenses.camera_props` is the one place that turns the
package's camera into LuxCore's camera properties; the loader, the sky code and the engine all ask `lenses` which lens is
drawn (`rendered_lens`), none of them the contract's name for it.

- **Pinhole.** LuxCore's `perspective` camera: `fieldofview` on the image's longer side (the contract's field of view is
  horizontal, so a portrait image gets its vertical one), `screenwindow` moved down by one pixel (LuxCore 2.10.1 draws its
  image one row below the pinhole projection, R-T8b: the 1 px fix), `lensradius` 0.
- **Normal (SH3D's Depth of field).** The same camera, **the 1 px fix kept**, plus `lensradius` = `camera.dof.lensRadius_m`,
  `focaldistance` = `camera.dof.focusDistance_m` (SunFlow's own quantities: the exporter's 0.01 m and 2.5 m unless
  overridden), `autofocus.enable` false and no bokeh setting (a round aperture). A lens radius of 0 (the schema allows it)
  is the pinhole: no focus distance is read and nothing divides by it. A planar edge at distance d blurs by a disc of
  radius r |d − f| / (f d) radians (r / f at infinity). Measured on the GPU and the CPU alike (spike section 4,
  `docs/audit/lenses/gpu-spike/report.md`; lens radius 0.1 and 0.01 m, focus 1 and 2.5 m, edges at 0.5 m and 5 m): the
  fitted blur is within 0.15 px of the prediction wherever it is at least 2 px, an edge at the focus fits the pinhole's own
  1.2 px (the 1 px box filter's width, which every pinhole edge fits as), and the camera parsed again without `lensradius`
  is sharp again. [TH-57] `checks.dofBlurErrorMax_px` (0.5 px) bounds the fit's error, the pinhole's width taken in
  quadrature (`test_AC_16_1_TH_57_a_planar_edge_blurs_by_the_thin_lens_and_the_focal_plane_stays_sharp`: a 0.1 m lens
  focused at 2 m, edges at 1 m, 2 m and 3 m fit 5.45, 1.20 and 2.00 px against 5.50, 1.20 and 2.16 predicted). **On the GPU, in
  a home** (29 Nov, `example7-dof`, the dining area from (1.5, −6.1, 1.45) m tilted 23° down, 2.04 % of its pixels nearer than 1 m and 22.2 % beyond 5 m,
  Standard, 1024 × 768; Suhayb passed it on 30 Nov: the table's middle distance sharp, the sofa, the far wall and the window frames blurred): the grain
  0.0, the pane noise 0.222 against `example7`'s 0.194, and the window's sky mask edge 5.8 partial pixels wide per transition against 4.0, the wider rim
  the blur gives, with no halo and no wrong coverage in the 4× crops (§7).
- **Spherical.** LuxCore's `environment` camera: `type` `environment`, `environment.degrees` 360, `lookat` from the
  position and forward (the pitch is already 0, above), `up`; **no field of view, no screen window and no lens key**. The
  image is width × width/2 (TH-25). For column c of W and row r of H (the top row 0) the ray is lon = 360° · ((c + 0.5)/W −
  0.5), lat = 90° − 180° · (r + 0.5)/H: the centre column looks forward, x grows to the right, as SunFlow's spherical lens
  does; `sky_colour.camera_rays` computes it. **The GPU is pixel-exact** (spike D5; a sphere round the camera, black below
  its equator and white above, with a red patch dead ahead and a green one 90° to the right; 1024 × 512 and 64 × 32 at 32
  samples): the horizon lies on the middle row, 256.0 (255.98 to 256.02 across the columns) and 16.0, and the patches'
  centres at columns 511.99 and 767.98 (expected 512 and 768). **The CPU's horizon is one row lower**, 257.0 and 17.0 (its
  rays are one row too high, audit `docs/audit/2026-11-28-luxcore-lens-tools.md` section 2): 0.35° at 1024 × 512. That
  offset is accepted and recorded, not corrected: the GPU is the product, the CPU the fallback, and the WSL tests (CPU)
  measure 2 px inside a colour block or take the row. `lens_check.HORIZON_ROW_OFFSET` `{"gpu": 0, "cpu": 1}` names it
  (top-first rows); the horizon passes within `checks.horizonErrorMax_rows` (0.1 row), AC-16-2's GPU verdict.
- **Fisheye: not rendered, the Default lens until BL-084.** A Fisheye camera renders as the Default lens at the square
  width × width image (TH-25), with the dialog's line and the note `fisheye lens rendered as pinhole` (protocol v1 §3.4;
  until 0.8.0 every lens but the Default had a note). LuxCore 2.10.1 has no fisheye camera (its scene parser rejects
  `scene.camera.type = fisheye`, checked 18 Nov), and LuxCore's own cameras as they are come to GPU Photo with BL-084. The
  model to build then is SunFlow's, **measured on 18 Nov 2026** (its `FisheyeLens`, disassembled from
  `vendor/.../lib/sunflow-0.07.3i.jar`; Phase 2 design §6.6), which corrects this section's earlier assumption of an
  equidistant projection: a square image holding a 180° circle, **orthographic**: with x, y in −1…1 across the image and
  r² = x² + y², the ray is (x, y, −√(1 − x² − y²)) (r = sin θ), black outside the circle, and **the camera's field of view
  is ignored** (a 120° camera gives the same 180° circle in SH3D's own photo).
- **A kept scene takes each job's lens whole.** `apply_camera` runs on every job, kept scene or not, and sets every key
  the job's lens can set: `lensradius` 0 for every perspective lens but a Depth of field one with a lens, and LuxCore
  builds the camera anew from each `Parse`'s properties, so after Spherical → Default → Depth of field → Default none of
  an earlier job's lens radius or projection is left (the scene cache's fingerprint ignores the camera;
  `test_AC_16_1_AC_16_2_a_lens_change_on_a_kept_scene_leaves_nothing_behind`).
- **The blur at infinity and the rims.** A thin lens blurs the sky and the sun as well, by r / f radians:
  `lenses.blur_at_infinity_px` turns that into whole pixels, rounded up, over `lenses.pixel_angle_rad` (the horizontal
  field of view over the width): 4 px at SH3D's own values (0.01 m focused at 2.5 m) at 1024 px across 63°, and 0 for
  every other lens and for a lens radius of 0. The sky layers' rim settings grow by it (§7). It bounds only the blur of
  what lies beyond the focus: an edge well in front of the focus has a wider rim than it says (unmeasured).
- **The checks.** `render-core/tools/lens_check.py [--device cpu|gpu] [--width W]` (Windows: the installed renderer's
  Python, `--device gpu`) renders the sphere scene above through `apply_camera` and prints one JSON line, exit 1 when a
  check fails: `shape` (the film is exactly W × W/2), `horizon` (above) and `skyColour` (§7, `checks.skyColourErrorMax`
  0.05). **On the GPU (29 Nov 2026, the installed renderer 0.8.0 on the RTX 3070 Ti, `--device gpu --width 1024`, exit 0):** the image
  1024 × 512, the horizon on row **256.0** (expected 256.0, within `checks.horizonErrorMax_rows`), the sky colour error **0.00009**
  (bar 0.05). The same run's `example7-panorama` (the observer's camera as a panorama, 1024 × 512, Standard) rendered on the GPU
  (PATHOCL on CUDA), and Suhayb passed it in the offline viewer (30 Nov: level horizon, no visible seam, windows painted).

## 7. Environment

| Field | Meaning | Source | Tested by |
| --- | --- | --- | --- |
| `compass` | Latitude, longitude, north direction (deg), time zone, local date-time | `Compass`, `Camera.getTime()` | AC-12-1 |
| `sun.direction` | Unit vector from scene to sun, in C: J3D `getSunDirection` (APR:278–285, copied) → (d₀, −d₂, d₁) | G12 | AC-12-1 |
| `sun.enabled` | `sin(elevation) > TH-11` | G12 | AC-12-2 |
| `sun.azimuth_deg` | SH3D `Compass.getSunAzimuth(time)` in degrees: clockwise from true north, before `northDirection` is applied. Informational; the renderer uses `sun.direction` (decided 17 Nov 2026, R12) | G12 | AC-12-1 |
| `sun.tint` | `lin(lightColor) / lin(0xD0)` per channel (1 at SH3D's default 0xD0D0D0) | T4 | AC-12-1 |
| `sun.turbidity` | `sky.sunTurbidity` of `config/tunables.json`: **2.8** since plugin 0.4.3, the cited clear sky's, Preetham's T that LuxCore's `sun` and `sky2` take (source: Bird and Riordan's SPCTRAL2, SERI/TR-215-2436, 1984, doi:10.2172/5986936, evaluated for the CIBSE clear sky, Linke turbidity 3.5, Ångström β 0.083, 2 cm of water, which as T is 2.8 by Preetham, Shirley and Smits, SIGGRAPH 99, appendix A.1; range 2.8 to 3.5, `render-core/tools/daylight_source.json`; `docs/decisions.md` 12 Dec 2026, BL-165). It was SunFlow's 6 (PR:531) until plugin 0.4.2: an aerosol optical depth of 0.51 at 500 nm, a turbid sky, which the source does not support as a clear one. The schema allows 1 to 20 | T5 | AC-17-1 |
| `sky.mode` | `"texture"` for observer camera with a sky texture, by day and at night (PR:218, 268); else `"physical"` by day, `"none"` at night | G11, T5 | AC-12-2, AC-12-3, AC-17-1 |
| `sky.texture` | `image`: glTF image index of the built equirectangular map (PNG, used by no texture); `xOffset`: SH3D's X offset, already applied to the map (for traceability); `mirroredBelowHorizon`: true; `gain`: `sky.textureGain` of `config/tunables.json` | G11 | AC-12-3 |
| `ground` | Ground node index, `lin(groundColor)` or textured, top at −0.001 m | G3 | AC-10-2 |
| `homeLightColor` | `lin(lightColor) / lin(0xD0)`: already folded into every light's colour; kept for traceability | T1–T4 | AC-11-3 |

Sun and sky use the engine's physical model (LuxCore `sun` + `sky2`) at gain 1 above the horizon (renderer 0.7.0 gives `sky2` t(e) below it, and the sky picture k(e) × t(e), §7 “The sky by the sun's elevation”); SunFlow's sphere
sun and its powers 10/40 (T4) and ambient occlusion (T6) are dropped. Exposure is handled by
`imagePipeline` (auto exposure by default, §13), not by scaling lights.

**Sky texture (G11, as built 20 Nov 2026).** The exporter (`SkyTexture`) builds the map as SH3D's photo renderer does
(PR:276–285): as wide as the sky image and twice as high; the top half is the sky shifted **right** by
`xOffset × width`, drawn at `W·xOffset` and `W·(xOffset − 1)` so it wraps around; the bottom half is the top half's
vertical mirror (SunFlow mirrors the unwrapped image, which leaves a black strip when `xOffset > 0`; the contract
mirrors the wrapped one). The renderer writes the image to `lux/sky.png` and adds a LuxCore `infinite` light `skytex`:
`gamma` 2.2, `gain` = `(g, g, g)` with g = `sky.texture.gain` × k(e) × t(e) when `sun.enabled` (renderer 0.7.0: the sky by
the sun's elevation, next paragraph; renderers before it used `sky.texture.gain` alone), and g = `sky.texture.gain` ×
`sky.textureNightFactor` (`config/tunables.json`) when it is not (dim but visible at night: SunFlow shows the texture at
night too); no `sky2`, the `sun` kept when `sun.enabled`. Its `transformation` is `diag(1, −1, 1, 1)`, a mirror of Y: LuxCore reads its
frame's direction d at u = atan2(d.y, d.x)/2π, v = acos(d.z)/π (measured); SunFlow's `ibl` (PR:294–295) shows, in C,
the image's horizontal centre along −X, a quarter of its width along −Y, three quarters along +Y and its top row
towards +Z; the mirror maps the one onto the other. `sky.textureGain` is 24281 and `sky.textureNightFactor` 0.0001
(Phase 2 Plan 2, Task 11, 20 Nov 2026). The gain was measured on 20 Nov 2026: a white floor under the open sky, sun
off, CPU, gets the same luminance from golden Tiny Flat's sky map at that gain as from `sky2` at sun elevation 45°
(floor Y 7757.2 from `sky2`, 0.31947 from the map at gain 1). It stays there (the physical gain is kept,
`docs/decisions.md`, 20 Nov 2026): SunFlow's sky texture is a background that lights nothing, while this one lights
the room, so matching its visible brightness to SunFlow's would scale a light to SunFlow's brightness, which the
design's anti-goal forbids (the sun and sky stay at gain 1 above the horizon; since 0.7.0 they follow the sun's elevation below it). The plan's check "the sky seen through the windows within
0.7–1.4 times SunFlow's display luminance there" is recorded, not enforced: measured as §13 says, it is 2.89
(Example7) and 3.54 (Tiny Flat). Lowering the gain would meet it for Example7 only (1.36 at 900; Tiny Flat stays about
3 times SunFlow's at any gain from 800 to 24281, its room being lit by that sky so that the automatic exposure gives
back what a lower gain takes), and it cut the rooms' daylight 27 times at 900 and turned Tiny Flat's room yellow-green
(mean blue over green 0.67 to 0.23). The night factor follows its own rule at this gain: Example7 at night shows its
sky (display luminance 0.17 in a sky area of its windows, 0.01 with no sky) darker than the lamp-lit walls (0.56 times
them) and adding 0.15 % to the room's mean linear luminance (rule: under 5 %; with the night clamp of §13, 0.69 times
the walls and +2.1 %, against a no-sky night rendered with it too); 0.00005 also passes (0.27 times the walls), 0.0002
puts the sky above the walls (1.08 times; +3.0 %), and the first value, 0.001, added 27 % and showed the sky 2.4–2.9
times as bright as the walls. Until renderer 0.6.0 the step at TH-11 was therefore a factor 10000 on the sky's light (the sky
picture at its full gain just above it): Example7 with its sun at −0.070 rad (on, below the horizon, so lighting nothing
itself) and at −0.080 rad (off) measured a room mean linear luminance 303 times as high just above the threshold and an
image 2.03 times as bright on screen (mean display luminance 0.263 and 0.130); the 0.01 rad between the two is about 3.5
minutes of camera time at Example7's place and date, and the step itself is instantaneous at the threshold. Since 0.7.0
the sky just above TH-11 is already at its twilight level (next paragraph), so the step on the sky's light is about 20
(0.001974 against 0.0001). An image the renderer cannot decode is a note (`sky texture unreadable`), and the physical sky
is rendered by day instead.

**The sky by the sun's elevation (AC-12-3, TH-11; Phase 2 Plan 6, renderer 0.7.0; `sky_factors.py`, `scene_loader._add_sky`
and `_add_sky_texture`).** Before 0.7.0 the sky picture lit the room alike at every sun height by day (its gain was
constant) and `sky2` stayed at its sunset level below the horizon, so a lamp-lit dusk was under a sunset sky until TH-11
switched the sun off. Now by day the sky's light follows the sun's elevation e.

- **e** is the elevation of `environment.sun.direction`, degrees(asin(z / |d|)) (`sky_factors.sun_elevation_deg`), never
  `elevation_deg`: the direction is what LuxCore's sun and `sky2` are given and what the exporter compares with TH-11
  (`SunSky.java:65`). **The sun flag, not e, decides day or night:** a package with `sun.enabled` false keeps the night
  rules above (`sky.textureNightFactor`, no `sky2`, no factor below) whatever its direction; one that is on at −4.2° gets
  k(0) × t(−4.2°).
- **k(e)**, `sky.elevationFactors` in `config/tunables.json`: the luminance of a white matte plane under LuxCore's `sky2`
  alone at sun elevation e, over the same at 45° (which `sky.textureGain` was measured at, so k(45°) = 1); rows from 0° to
  90°, chosen so that linear interpolation is within 1 % of a measurement at every midpoint (at most 0.5 % past the first
  interval, below). Above 45° the sky is brighter than at 45° (LuxCore's own curve, 1.08 at the zenith). `sky2` is flat
  below the horizon, so k is k(0) at and below 0°, and the top row above 90°. It is measured at turbidity
  `sky.elevationFactorsTurbidity` (6, SunFlow's, the constant the exporter wrote until plugin 0.4.2; since 0.4.3 the exporter
  writes `sky.sunTurbidity`, 2.8).
- **t(e)**, `sky.twilightFactors`: from 0° down to −6°, the illuminance of the Sun and sky together on a horizontal surface in
  a clear sky, by the Sun's geometric altitude, over its value at 0° (the U.S. Naval Observatory's, Janiczek and DeYoung,
  *Computer programs for sun and moon illuminance*, USNO Circular 171, 1987, DTIC ADA182110: its Appendix B formula, which
  fits Jones and Condit's 1948 and Brown's 1952 measurements, run without the program's refraction step because SH3D's
  elevation, LuxCore's sun and `sky2` are all geometric; source, coefficients and the rows' derivation in
  `docs/audit/lamps-lit/twilight-source.json`, fetched 27 Nov 2026). Interpolated log-linearly between rows; 1 at and above
  0° (so the fade starts where the sky stands at sunset); below the lowest row (−6°, the sun still on) held at that row,
  never raised. At TH-11's elevation (asin(−0.075) = −4.301°) t is 0.02363.
- **Both tables** are objects of numbers keyed by the elevation in degrees written as a decimal string (`"-2"`, `"0.5"`:
  `config/tunables.json` holds no arrays); a key that is not a number is refused with the key in the message
  (`sky_factors.factor_table`), and the loader reads both tables by day, so a broken one fails at load.
- **The sky picture by day:** gain = `sky.texture.gain` × k(max(e, 0)) × t(e) (t is 1 at and above 0°). The sky marker
  `skymark` is unchanged: it measures coverage, not brightness.
- **`sky2` by day:** the model itself above the horizon, unchanged; below it LuxCore's `gain` property, the one every light
  has (`scene.lights.sky.gain`), is set to (t(e), t(e), t(e)), and only there. A floor lit by `sky2` alone at −2° renders at
  0.2234 of the same scene at gain 1, where t(−2°) is 0.2234 (6 runs, within 0.07 %). It also fades the physical sky that a
  picture the renderer cannot read falls back to. At night there is no `sky2`.
- **Another turbidity.** The tables are for one turbidity. A day package with a sky picture whose `sun.turbidity` is not
  `sky.elevationFactorsTurbidity` gets the note `sky: the elevation factors are for turbidity 6; the package's is <T>`; the
  factors still apply. A physical sky has no k to be wrong and gets no note. Since plugin 0.4.3 every day package with a sky
  picture has `<T>` 2.8 (`sky.sunTurbidity`), and means it: the picture's own light does not depend on the turbidity (its gain
  is `sky.textureGain` × k(e) × t(e), calibrated against `sky2` at turbidity 6), so there only the sun's light, LuxCore's `sun`
  at turbidity 2.8, changes; a physical sky's `sun` and `sky2` both take 2.8. Since renderer 0.11.1 (Suhayb, 13 Dec 2026) that
  note is not in `done.notes` for a package whose turbidity is `sky.sunTurbidity` (the renderer reads it from its own
  `tunables.json`, compared with `math.isclose`), so GPU Photo's dialog does not show it for every home; the renderer writes it
  to `renderer.log` as `note: sky: the elevation factors are for turbidity 6; the package's is 2.8`. A day sky-picture package
  at any other turbidity that is not the factors' still gets the note in `done.notes`. No image changes.
- **The step at TH-11** is much smaller than before: just above it the picture's gain is `sky.texture.gain` × k(0) ×
  t(−4.301°) (0.08355 × 0.02363 = 0.001974), just below it × `sky.textureNightFactor` (0.0001). The step on the image of a
  home with a sky picture is measured by Plan 6's comparison run, not here.
- **The tool** `render-core/tools/sky_by_elevation.py` measures k: per row, a white matte plane under `sky2` alone (turbidity
  and elevation as given, no sun light, PATHCPU, 512 samples), Y the Rec. 709 luminance of the film's mean; `--check` also
  renders each midpoint between two rows and exits 1 when the straight line misses the measurement by more than 1 %.
  **One interval is exempt:** the first, from the horizon to a row at or below `HORIZON_CUSP_DEG` (0.25°). LuxCore's sky has
  a cusp there: Y is 0.0835 of the 45° sky at 0° and below, 0.0952 at 0.001°, 0.1000 at 0.01° and 0.0963 at 0.2°, so no
  straight line from the row at 0° is within 1 % (8.7 % at 0.05°, the midpoint of 0° to 0.1°), and a row near enough to 0°
  to be within 1 % would make the table a step. A sun between 0° and 0.1° therefore gets a picture sky up to 8.7 % darker
  than `sky2`'s own (ruled 27 Nov 2026); the miss is printed in the tool's output and left out of its exit code.

**The sky at its own colour (AC-12-3, design §6.3; Phase 2 look fixes Task 3, renderer as built 20 Nov 2026).** By day
(`sun.enabled`) with a sky picture (`sky.mode` `"texture"`), the sky the camera sees through an open window or through
architectural glass is drawn at the picture's own colour, as unlit materials are drawn (§5); the sky's light in the room
is unchanged (`sky.textureGain` stays physical, R29; by the sun's elevation since 0.7.0, above), and at night the dim sky
above stays as it is (design §3). Homes with the physical sky are not touched.

- **The mark.** Beside `skytex` the renderer adds `skymark`, a LuxCore `constantinfinite` light of radiance 1e-4 in light
  group 1 (every other light stays in group 0, but the second marker and the glows of a scene with glowing stop-glass, below),
  `importance` 0 (direct-light sampling never picks it) and
  `visibility.indirect.diffuse/glossy/specular.enable` false (bounced paths do not see it): only camera rays see it,
  directly or through `archglass`, which LuxCore passes a camera ray through at random (three times in four, weighted by
  4/3). The film's `RADIANCE_GROUP` output for group 1, over 1e-4, is then per pixel and channel the share of camera
  paths that reach the environment that way, times the glass's transmission. Measured (Task 3, CPU and CUDA; open
  window / archglass / wall / mirror): **1.000 / 1.000 / 0 / 0**; a pane of colour (0.5, 0.8, 0.5) gives
  0.500 / 0.800 / 0.500; the sky in a mirror is not marked and keeps the physical render (Review focus 1). Refracting
  `glass` (`KHR_materials_volume`, not written by the exporter, §2) and the sun's disc are not marked either. Tried and
  dropped: `ALPHA` (0.750 through archglass), the sky picture's own light group (it carries the sky's light on walls:
  0.39–0.65 of a wall's radiance), object and material id masks (they count hits only; an id on the glass gives its
  reflected share, 0.250), `EMISSION` over the picture (lamps and the sun seen directly count too), the marker
  pickable by direct-light sampling (it lit a wall to 0.71) or seen by bounced paths (wall 0.80, mirror 0.90). The
  marker adds at most 1e-4 to a pixel; a floor's radiance with and without it is the same within 1 % (test; a wall's
  mean within 0.04 %).
- **The layers** (`sky_layers.read_sky_layers`, for every preview and the final image; as rebuilt by the look fixes'
  fix wave, final review C1 and ruling R20). The mark is the coverage times the glass's transmission T (SH3D's window
  glass, `t + (1 − t)·lin(d)` of §5, passes about 0.6), and through glass it is noisy from pixel to pixel (LuxCore's
  random pass-through: a standard deviation of 2–6 % at 64–512 samples for clear glass, about 26 % at 16, about 14 % at
  64 for glass passing 0.6, which the denoiser leaves as it is), so the two are split (`coverage_and_transmission`):
  - **T**, per channel: the window's mean mark over its settled pixels (marked at least 0.05, none below 0.05 within 4
    pixels) in the 15 × 15 box round a pixel; for a pane too small to hold one (under 9 px, between mullions), over its
    pixels with no pixel below 0.05, then none below half that first estimate, next to them. A marked pixel with
    neither in reach (a slit) keeps its own mark as its coverage and the mark's hue (the behaviour before the split).
  - **The coverage s**: the mark's largest channel over T's, clipped to [0, 1] (also at the faint marks the pixel
    filter leaves a pixel or two beside a window, whose share of the sky has to come out of them too). Through glass
    (the marks T is the mean of vary by more than 0.5 % of it; an open window's do not), a pixel with no edge pixel
    next to it (below 0.05, or below 0.25 T: a frame, a bar, a wall) or whose mark is at least 0.9 T is fully covered,
    s = 1: no noise is left inside a pane, whatever the glass passes. Edge pixels keep their part coverage, with the
    mark's noise (a rim a pixel or two wide). An open window's coverage is its mark, exactly. s is 0 within the sun's
    angular radius (0.2664°, LuxCore 2.10.1's `sun` at `relsize` 1) plus 2 pixels of `sun.direction` (the sun is not
    sky).
  - **The colour**: the picture's 8-bit value / 255 along each pixel's camera ray, bilinear between texel centres
    (`sky_colour.sky_colour_image`: the camera of §6 as the renderer gives it to LuxCore, the picture facing as `skytex`
    does, its columns wrapping and its rows held at the zenith), computed once per job; through tinted glass (channels
    passing more than 0.001 apart) **with the glass's hue only** (ruling R20): T normalised so that its clearest channel
    is 1, applied in linear light, undimmed. The transmission layer keeps T's clearest channel (1 for an open window) for
    the physical variant Suhayb was shown beside it, the colour dimmed by the glass, srgb(T × lin(D)): a one-line switch,
    `tone.GLASS_DIMS_THE_SKY` (§13).
  - **The sky's radiance**: the film's `EMISSION` (an output of every job since renderer 0.4.0, with `ALBEDO` and `DIRECT_DIFFUSE`, which the white point reads: §13; `sky_film_outputs` no longer adds it) where s > 0 (what the camera sees directly or through archglass), so
    that the radiance minus it is what the raw film holds besides the sky. For a denoised final image it is corrected so
    that the denoised radiance minus it is the background the composite puts back (`sky_layers.rebase_on_denoised`): a
    pixel the sky covers fully has none (through glass the raw remainder there is the glass's undenoised reflection of
    the room, which the composite had put back at weight 1 − 0.6 in every pane: final review C1); a pixel the sky covers
    in part takes the mean denoised radiance of the pixels within 3 pixels that the sky does not touch (the frame, wall
    or ground beside it; a non-finite one left out); one with none within reach (a bar between small panes) the mean of
    the raw remainder over the pixels within 3 pixels the sky covers by less than half, un-weighted. Without the
    correction the denoiser's moves across a window's edges left dark specks and halos in its rim (at 128 × 96, 64
    samples: up to 63–115 levels below and 16–24 above the pixels round them), and the raw remainder the raw film's
    grain (up to 89 levels at 64 × 48).
- **Below the horizon** (renderer 0.7.0, Plan 6; AC-12-3, `tone._sky_colour`, `engine.RenderJob._sky_paint_factor`): the
  picture the windows show is dimmed by t(e) of the sun's elevation (above), in linear light, srgb(t × lin(D)) where D is the
  layer's colour (after the glass variant's step): the windows darken through twilight toward how they look at night. Above
  the horizon, and in a file with no factor, the picture is shown as it is (k is not applied: the picture is the sky as its
  author picked it at any sun height). It is a factor and not a baked colour, so `sky_colour` keeps its meaning (the picture's
  own colour, undimmed). The engine gives every image it builds with sky layers the same factor, previews and the final image
  alike, so the windows do not jump when the final image arrives or Brightness moves, and `final.npz` records it (next
  bullet) so a re-tone gives the windows the job showed. It applies where the sky covers the pixel (a preview pays for the
  window, not the frame); a colour that is NaN or infinite stays black. A package with no sky picture, or at night, has no
  sky layers and nothing to dim.
- **`final.npz`** carries the four as `sky_mask` (height × width: the coverage), `sky_colour` and `sky_radiance` (height
  × width × 3) and `sky_transmission` (height × width: T's clearest channel where s > 0, else 0), float32, top row
  first, next to the radiance; a night job, a day job without a sky picture and a renderer 0.2.0 file have none, and a
  0.2.0 file re-tones byte for byte as before (Review focus 4) as far as the layers go; the re-tone uses the installed
  `tone.referenceLuminance`, so the reference change of renderer 0.11.2 (124.09 → 163.38) shifts an older file's re-tone
  by about 0.07 EV darker. Since renderer 0.7.0 a day job with a sky picture also
  records `sky_paint_factor` and, since 0.8.0, a job with glowing stop-glass before a window also `sky_glow` (§13). A file of
  the look fixes before the fix wave has the
  first three, its `sky_mask` being the mark (coverage × transmission), and re-tones as it did then. §13 says how they
  are toned. Since renderer 0.4.0 the file also records the white point, the meter's reading and how the job was toned
  (`white_point`, `metered_luminance`, `tone_record`: §13); a file without them re-tones as before, with no white balance.
- **As measured.** Task 3's window wall (`render-core/tests/test_scene_loader.py`, the `AC_12_3` tests): an open
  window shows the picture's colour within 2 levels at −1, 0 and +1 EV; through clear archglass every pixel is the
  composite's blend, (1 − s) × the toned background + s × the picture's colour, within 2 levels, and the picture's
  colour itself within 2 where s ≥ 0.99; at a window frame's edge a pixel is (1 − s) × the frame + s × the picture's
  colour within 3 levels, with no halo (Review focus 2), and on the denoised final image of the fixture a rim pixel lies
  between the pixels beside it and the picture's colour (`test_engine.py`, 0 levels outside, 3 allowed). The fix wave's
  fixture (`test_engine.py`, denoised, 64 samples, 128 × 96): through glass passing 0.6 (and a tinted (0.5, 0.8, 0.5)
  pane) the pane is fully covered, its transmission 0.60, and it shows the picture's colour with the glass's hue within
  2 levels at −1, 0 and +1 EV, its pane noise (§13) at most 1 level (measured 0.17; 4.3 before the split, the pane at
  62 % of the picture's levels); the physical variant shows srgb(T × lin(D)) within 2; panes of about 6 × 7 px between
  bars 2 px wide (a mullion grid) are fully covered inside and show the picture's colour within 2, their rims within 3
  of the bar beside them and the picture. The synthetic checks are in `test_sky_layers.py`. Cost at 1024 × 768 (CPU,
  WSL): the picture along the camera's rays 0.2 s once per job, before the session and the last stop check; each
  preview 0.04 s more (the fixture's window, 7 % of the image; TH-04: 1 s). The visible-sky figures above (2.89 and 3.54
  × SunFlow) are Plan 2's: §13 gives them as built.

**The sky through other lenses (renderer 0.8.0; Phase 2 Plan 7: BL-008, AC-12-3, AC-16-1, AC-16-2;
`sky_colour.camera_rays`, `sky_layers.sky_view`; `docs/decisions.md`, 29 Nov 2026).**

- **The picture along the job's own rays.** `sky_colour.camera_rays` gives each pixel's ray as LuxCore's camera for the
  job's rendered lens draws it: the pinhole's for Default, Depth of field (the thin lens's centre ray) and Fisheye (drawn as
  Default), the environment camera's for Spherical (§6: lon and lat as the GPU draws them; a CPU render differs from it by its
  one row and nothing is shifted to fit it). The picture's colour is looked up along the ray as before. Checked against
  LuxCore by `lens_check.sky_colour_error` (at most `checks.skyColourErrorMax`, 0.05 of full scale, the bar
  `test_AC_12_3_sky_colour_image_matches_the_rendered_sky` has had since Plan 3): the sky picture seen through the
  environment camera with no geometry, a 64 × 32 map of red, green, blue and grey, against `sky_colour_image` inside the
  colour blocks, 0.00009 on the CPU at 64 and at 1024 wide and **0.00009 on the GPU at 1024 wide (29 Nov, renderer 0.8.0)** (run after run; the largest error shared by a pixel's 3 × 3 neighbours, as
  `lens_check.shared_error` counts it: LuxCore's film now and then reads a single pixel at 1 + 1/32 of its colour, one sample too
  many, which a maximum over single pixels reports as 0.03125) and 0.0001 at 48 × 48. The whole sphere is in view, so the world's
  zenith and nadir are, where LuxCore blends the picture's top row with its bottom one: the pixels within half a texel and
  two pixels of either are left out.
- **A lens the sky code does not map has no sky layers.** A day job with a sky picture whose rendered lens is not in
  `sky_colour.MAPPED_LENSES` (pinhole, normal, spherical) gets no sky view, no sky outputs (and none of the behind-glass ones
  below) and one note, `engine.SKY_LENS_NOTE`: `sky: the <lens> lens has no sky layers; the windows show the rendered sky`
  (protocol v1 §3.4). The picture stays in the scene as the room's light; the windows show the sky as LuxCore renders it.
  No lens is unmapped today (the Fisheye is drawn as Default): the guard is for the next one, so that no lens is ever
  painted through the wrong rays.
- **A thin lens widens the rims.** `SkyView.rim_px` is the blur at infinity in pixels (§6, `lenses.blur_at_infinity_px`; 0 for
  every other lens). The sun's margin (`skyLayers.sunMargin_px`, 2, in the lens's pixel angle: the field of view over the width, 360°
  over it for the panorama) grows by it, the settle reach of `coverage_and_transmission` (`skyLayers.settleReach_px`) from 4 to 4 + `rim_px` pixels and
  the rebase's radius (`skyLayers.rebaseRadius_px`, 3) to 3 + `rim_px`, in both its callers, so a blurred window edge is still found
  and its rim takes the wall beside it, not 0. At `rim_px` 0 every value is 0.7.0's. Measured on the CPU (a window wall
  through a thin lens, 96 × 72, 128 samples; `test_AC_16_1_a_blurred_window_keeps_full_coverage_inside_and_paints_no_wall`):
  at 3 px of blur the pixels more than `rim_px` + 2 inside a window are fully covered and an open window's transmission is 1,
  with or without the growth; at 6 px the reach of 4 left the blurred edge in the mean and took the open window's
  transmission down to 0.94 inside it, 1.0 with the grown reach. On the GPU at 4 px of blur (`example7-dof`, 29 Nov) the sky mask's edges at the window are 5.8
  partial pixels wide per transition against 4.0 on `example7`'s, and a 4× crop of each shows no halo and no wrong coverage at the rims.
- **A panorama's seam and sun.** A Spherical image's first and last columns are one seam, but the marks are settled as an
  image's (the box sums and distances stop at the edges): a window the seam cuts is measured as two panes, each with its own
  transmission. The sun's disc is left out of the sky with its margin at both edges when the sun stands straight behind the
  camera, a pixel being 360°/W.

**The sky behind a lamp's glowing glass (renderer 0.8.0; Phase 2 Plan 7: BL-001, AC-12-3, AC-11-4;
`scene_loader._add_sky_behind_glass`, `sky_layers.behind_glass_film_outputs`, `stop_glass_mark`, `settle_marks`,
`read_sky_layers(behind_glass=)`; `docs/decisions.md`, 29 Nov 2026).** In 0.7.0 a camera ray that crossed stop-glass counted
as bounced, so the first marker was blind past it and the glass showed the raw film sky (§8). Now, by day with a sky picture
and a lamp's glowing glass, the sky is painted behind that glass as behind a window's, with the glass's hue, and the glow is
put back on top (§13).

- **What the loader adds**, only when the scene draws its sky picture by day and `_add_lamps` drew at least one stop-glass
  material (a cover's glass, a glass bulb mesh, a sphere bulb; `SceneStats.sky_behind_glass`). Every other scene (night, the
  physical sky, no lamp, `lamps.glow` 0, a lamp of an opaque bulb mesh alone) is built exactly as 0.7.0's: no `skymark2`,
  no id 4243, every `emission.id` 0, the same film outputs.
  - `skymark2`, the first marker's twin (`constantinfinite`, radiance 1e-4, `importance` 0) in light group
    `SKY_MARKER2_GROUP` 2, with `visibility.indirect.specular.enable` true and diffuse and glossy false: a camera ray sees it
    after a specular bounce (through stop-glass), no bounced light path does, so it lights nothing. It is also seen by
    every ray that never bounced, and by a mirror's reflection (0.900 in the spike's probe), which the stop-glass mask
    discards.
  - `materials.STOP_GLASS_ID` 4243 as the `id` of every object drawn with a stop-glass material, found by scanning the
    loader's own properties (no declaring step, `g<p>`, `b<k>`, `o<p>` or a mirrored copy, can miss one;
    `test_BL_001_every_object_drawn_as_stop_glass_has_the_id_and_no_other_does`). It is an **object** id, read by
    `OBJECT_ID_MASK`: PATHOCL takes only one `MATERIAL_ID_MASK` ("PathOCL supports only 1", raised at `Start()`) and the unlit
    materials' (4242, §5) has it (spike D3).
  - `GLOW_GROUP` 3 as the `emission.id` of every glowing material (the stop-glass's, and an opaque bulb mesh's glow, so
    that a glow seen through glass is taken out of the sky).
- **Three more film outputs**, numbered right after the sky's (`engine.film_outputs(..., behind_glass=)`): RADIANCE_GROUP 2
  (the second marker), OBJECT_ID_MASK 4243 (index 0: the stop-glass's share of each pixel) and RADIANCE_GROUP 3 (the glow
  G). **No `INDIRECT_SPECULAR_TRANSMIT`**: IST − (G − E) came out at 1.19 of the glow-off `EMISSION` (spike D4, bar 10 %),
  and PATHCPU segfaults at `Start()` with that output while the radiance clamp is on. `read_sky_layers` also reads the
  film's raw RGB.
- **The stop-glass mark** is max(m2 − m1, 0) where the OBJECT_ID_MASK is above 0 (`stop_glass_mark`; m1 and m2 the two
  markers over their radiance): open sky marks both alike, so its part is 0 (open sky 1.000 and 1.000, spike section 1), a
  mirror has no share (the mask is 0 there, as on the floor). Measured on the GPU (spike D1, Example7's kitchen pendant at
  Standard, 78 samples): the median of m2 − m1 over the glow-off mark, on the pixel's largest channel, is 1.0717 (bar
  0.9 to 1.1; the CPU's 1.0721), and 99 % of the pixels the glow-off mark covers have the stop-glass mask at least 0.5.
- **The merge** (`settle_marks`): the window's mark and the stop-glass mark are settled apart, each by
  `coverage_and_transmission` with the job's `rim_px` (a lamp's kt × T and the window's T beside it are never averaged in
  one 15 × 15 box), and merged: the coverages add, clipped to 1, and the transmission is their coverage-weighted mean, per
  channel. **The sky's radiance** where the stop-glass covers the pixel (and the ray misses the sun) is S = max(RGB − G, 0),
  G the glow group's RADIANCE_GROUP and RGB the film's raw radiance: `EMISSION` there is the glass's own glow, and the sky
  past the glass is not in it. `sky_glow` is G there and 0 elsewhere. G also holds the glow of the inner lamps seen through
  the glass, which is why S is what is left. A pixel the glass covers in part (a rim over a wall, a frame, the lamp's metal)
  holds more than sky in RGB − G, so its S is rebased as a denoised final's is (`rebase_on_denoised`): the rest of the pixel
  is the sky-free pixels beside it within `skyLayers.rebaseRadius_px` + `rim_px`, not 0, **on previews and undenoised finals too**
  (`_rebase_rims_behind_glass`, at those pixels only: a window's layers stay as they were); for a denoised final the
  denoised and the raw radiance less G go to the rebase.
- **The tint behind a closed globe is kt² × T, not kt × T**: the camera ray crosses the globe's glass twice. With window
  glass (0.8, 0.9, 1.0) and lamp glass (0.9, 0.8, 0.7) the painted sky's tint over its largest channel is (1, 0.889, 0.756),
  kt² × T exactly (kt × T would give (1, 1, 0.972)); the raw mark m2 − m1 is kt² × T × 0.974.
- **Measured** (CPU, 64 samples, the day fixture of `test_scene_loader.py`): over the 40 pixels the stop-glass mask covers
  entirely (m2 − m1) / the glow-off build's mark is 1.075 (the bar 0.9 to 1.1; the spike's pendant 1.072), m1 there 0, and on
  564 open-sky pixels m2 − m1 is 0.0000 (under `skyLayers.settleFloor`); the mean |`sky_mask` on − off| over the globe's 77–78 pixels
  is 0.0000 ([TH-55] `checks.skyBehindGlowMaskMax`, 0.05; it is 1.0 with the loader's addition left out, which is 0.7.0).
- **Measured on the GPU** (comparison run `20261129-231803`, renderer 0.8.0, `example7-pendant-day`: Example7's kitchen pendant against the garden
  door by day, Standard, 1024 × 768; `compare.py --summary`, the mark `skyBehindGlow:example7-pendant-day`): over the **3,635** pixels (of 8,244 where the
  glow changes the emission) that have the painted sky behind them in the glow-off render (Plan 6's 0.7.0 render of the view: 3,632 of 8,260), the mean
  |`sky_mask` glow on − glow off| is **0.0268** ([TH-55] bar 0.05; 0.7.0's 0.960) and `darkerShare` **0.2514** ([TH-56] bar 0.01: the share darker in the toned
  glow-on image by more than 3 codes in any channel, R 25.1 %, G 17.3 %, B 3.1 %). The darker pixels are a **difference of hue**, not a lost sky: 636 of the
  914 are interior pixels, 622 of them in 11 rows at the shade's lower edge, where the glow-on glass paints a more tinted hue (median R/B 0.398 against
  0.629); 72.1 % of the pixels are at least as bright in all three channels. Suhayb passed the pendant verdict on 30 Nov, which accepts the [TH-56] miss; the
  bar is for review (backlog BL-089). The room's light with the glow on over off is 0.9990 on `example7-pendant-day` (bar 0.95 to 1.05, [TH-50]).
- **The baseline since Plan 8** (renderer 0.8.1, BL-089): [TH-55] and [TH-56] now compare the glow-on render with a render with the glow dark, not with the glow-off render. `render --dark-glow`
  (tools only, as `--no-glow` is) plans and draws the lamps as the glow-on render does (the same stop-glass, ids and second sky marker) and sets the glow's emission gain `lamps.glowEmission` to 0,
  so only the glow differs and the glow-off render's archglass hue (the 29 Nov miss above) is no longer counted. `compare.py` renders it into `<case>\gpu-darkglow\` for a day lamp case;
  `compare.py --summary` names the baseline in the mark (`baseline` “dark-glow”, or “glow-off” with a note when the render is missing). LuxCore 2.10.1 accepted the zero gain, so the fallback
  (a mean difference against the glow-off render) was not needed. Measured in the dry run (comparison run `20261203-160240`, renderer 0.8.1, `example7-pendant-day`): over **4,065** of 8,331 pixels
  `maskDifference` **0.0024** ([TH-55] bar 0.05) and `darkerShare` **0.00074** ([TH-56] bar 0.01; 3 pixels); `example7-lamps-day` has no such pixel (0 of 2,269).
- **Cost** (spike D7, GPU, the pendant at 8 spp, the whole GPU's peak, the two light groups and their outputs): +46 MiB at
  1024 × 768 (3,873 to 3,919 MiB), +720 MiB at 4096 × 3072 (5,537 to 6,257 of 8,192 MiB), no out-of-memory; the render took
  41 to 46 s without and 52 s with at 4096 × 3072.
- **Not changed:** a mirror keeps the raw physical sky; Plan 6's glow at plan, its twilight fade and the stop-glass's light
  to the room (TH-50, `checks.lampLightChangeMax`) are as they were.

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
| Ceiling light (T3) | sphere r 20 cm, L = (√area/3)·(cc/0xD0)·(h/255) (PR:347–353) | 4π²·400·L | `power_W = K_CEILING · √(area_m²)` per room, as the same 20 cm sphere |

`A_REF = 20π·255/32 cm² = 0.05007 m²` makes a white mesh light of that area equal one white
point source of the same P, exactly as in SunFlow. `K_CEILING = 0.04101 · K_POINT` W per metre
of √area gives the flux SunFlow's ceiling light emits (same ratio as SunFlow at default colours). Phase 2 Plan 2 set
`kCeilingFactor` to 0.0281 instead, because its soft light over the whole ceiling put more of the same flux on the floor
and walls than SunFlow's sphere (calibration result of Plan 2, below); the look fixes gave the ceiling light SunFlow's own
shape again (a 20 cm sphere, as the ceiling bullet below says), and the calibration of 20 Nov 2026 (look fixes, below)
puts `kCeilingFactor` back at 0.04101. Each point source of a multi-source lamp gets the full power, as in SunFlow
(PR:1410–1413).

Colour (linear, per channel, 1 = white under default light colour):

```
point:   colour = lin(sourceColor) · lin(homeLightColor) / lin(0xD0)
mesh:    colour = lin(d)           · lin(homeLightColor) / lin(0xD0)
ceiling: colour = lin(ceilingLightColor)/lin(0xD0) · lin(homeLightColor)/lin(0xD0)
```

Constants (`lightUnits` and `ceilingLight` in `config/tunables.json`; checked by the calibrations of 20 Nov 2026 below,
which set `kCeilingFactor`):

| Constant | Value | Why |
| --- | --- | --- |
| `K_POINT` | 240 W | SH3D default P = 0.5 → 60 W, a familiar bulb |
| `A_REF` | 0.05007 m² | Derived from PR, not tuned |
| `K_CEILING` | 9.8424 W/m (= 0.04101 · K_POINT, SunFlow's flux; 6.744 W/m = 0.0281 · K_POINT for Plan 2's polygon light) | 9 m² → 29.5 W, 16 m² → 39.4 W, 36 m² → 59.1 W; calibrated with the sphere (ceiling vs point within 0.3 % of SunFlow's ratio on floor and wall, below) |
| `ceilingLight.radius_m` | 0.20 m | SunFlow's sphere radius (PR:353) |
| `ceilingLight.belowCeiling_m` | 0.25 m | How far under the ceiling SunFlow puts the sphere (PR:352) |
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
  *Lamps that are on glow, for the camera only* (Plan 4, renderer 0.5.0; AC-11-4, TH-50; `lamps.py`,
  `scene_loader._add_lamps`, `materials.camera_glow_props`, `stop_glass_props` and `bulb_props`; Suhayb's pick of 24 Nov 2026,
  spec §12, “keep-archglow”; drawn as stop-glass since Plan 6, renderer 0.7.0, which also adds TH-54: below). Every entry
  stays the sphere light above, at its full `power_W`, so the room's light and shadows are renderer 0.4.0's (its reflections
  too, but for the glowing glass's own: the mirror bullet below). What is added lights nothing and only the camera sees it.
  - **The lamp plan** (`lamps.plan_lamps`; geometry only, no LuxCore; the package is never changed). For each entry with
    power above 0 and a colour that is not black, `lamps.rays` (200) directions, a Fibonacci sphere (the lamp recon's,
    `docs/audit/lamp-recon/`), are cast from the source against the primitives of the light's own `objects[].nodes` only,
    and the first hit says what surrounds the light: a miss, glass, or anything else. **Glass** is what the renderer draws
    as glass (§5): `KHR_materials_transmission` above 0, no readable base-colour texture, not a mirror. A primitive the
    source sits on (its nearest triangle closer than `lamps.sitsOnMax_m`, 5 mm: a bulb or a socket) is left out of the
    casting. The **kind**: rays that miss are at least `lamps.bareMissMin` (0.5; 0.80 before renderer 0.9.0) → a *bulb*; else glass first hits at
    least `lamps.coverGlassMin` (0.5; 0.20 before 0.9.0) → a *cover*; else a source with a body → a *bulb*; a source with no body (no object
    or no triangles) → *none*, the sphere light only, as before; a source at 0 W or black → nothing at all. A cover's
    glass is every primitive that at least `lamps.coverPrimitiveShareMin` (0, any ray; 0.01 before 0.9.0) of the rays hit first, and any glass the
    source sits on; a lamp object has one cover. At 0.9.0's defaults a lamp with under half of its rays through glass (the
    glass-and-opaque one, 0.45) is a bulb behind its shade, with no glowing cover: a known gap (BL-148). For the tools only, `lamps.detail_class` splits the kinds as the recon
    did: inside glass (glass first hits at least 0.50), glass plus opaque, bare, open shade or hood (misses at least
    0.10), nearly closed. The kinds per golden home are in `docs/phase2-log.md`, “Plan 4”.
  - **Glowing covers.** The glass keeps the package's winding, vertex normals and UVs (the share f of a shadow ray it lets
    through, stop-glass below, is worked out from them), and what a shadow ray passes is what the archglass it replaces
    passed, so the room is lit as before. The glass the light *leaves* through also glows (`lamps.plan_glows`): the same
    rays go on through the body; a ray that crosses only glass gives the primitive it leaves by the source's watts times what the glass passes (the product of
    its `kt`); a ray that meets an opaque part first bounces off it (`lamps.coverBounceRays`, 16 rays); a glass primitive
    that at least `coverPrimitiveShareMin` of the watts leave through glows on its exit triangles. A glow's watts and
    colour are the light that leaves through that primitive today (the source's `color` times that glass's
    transmission), shared by where the rays leave, not by area. Its triangles become mesh, object and material
    `g<primitive>`: the primitive's material drawn as stop-glass (below) plus emission (as a mesh light's: efficacy η,
    `normalizebycolor` false), and the rest of the primitive is drawn as before. The emission is **for the camera only**:
    hidden from every bounced ray (`visibility.indirect.diffuse`, `glossy` and `specular` `.enable` false, but for an inner
    glow, below) and never sampled as a light (`emission.directlightsampling.type` DISABLED), so it lights nothing and a
    mirror does not show it (the mirror bullet below). The lamp's inside (bulb, fitting) shows through the glowing glass:
    it is not frosted (LuxCore 2.10.1 has no surface the camera sees that bounced rays pass through; a frosted look would
    need the glow composited from a camera pass, a later plan). A mesh light's primitive that a glow would cover is left to the mesh light, with a note.
  - **Emission direction:** both sides. LuxCore takes a triangle light's side from the same shading normal as archglass's
    side, so a one-sided glow could face away only by turning the glass. The glow goes through a uniform white
    `emission.mapfile` (`GLOW_MAP_FILE`) at `emission.gain` 4π (`materials.GLOW_MAP_GAIN`): a mapped emitter skips the
    side test and spreads its watts over the whole sphere (measured 1/12.6 of the one-sided radiance without the gain).
  - **Stop-glass: how bright it shows, and what a shadow ray passes** (Plan 6, renderer 0.7.0; AC-11-4, TH-50, TH-54;
    `materials.stop_glass_props`, `lamps.shadow_factor`). LuxCore adds an emission only where a ray stops, and archglass
    stops a camera ray on its front side only, on a quarter of the samples at normal incidence, so the archglass glow of 0.5.0
    and 0.6.0 showed at about a quarter of its plan (measured 0.25 to 0.26), speckled before the denoiser, and the night
    clamp (below) then cut what it showed. A glowing cover's glass that §5 draws as glass is now **stop-glass**: LuxCore
    `glass` with `kt` the glass's colour (its base colour, as archglass's), `kr` black, `interiorior` and `exteriorior` 1.
    With no change of index it bends nothing and reflects nothing, and `glass` is not pass-through, so every camera ray stops
    at it, on either side, picks up the emission at its planned radiance and goes on through, `kt` per channel, as through clear
    glass. A ray that is neither the camera's nor a shadow ray meets it as clear glass of `kt`, and the glow is hidden from it.
    `transparency.shadow` = `kt` × **f**, which is what archglass passed of a shadow ray from the room toward the source
    (`ArchGlassMaterial_EvalSpecularTransmission`): 1 for a ray arriving on the side the shading normal faces, and from the
    other side 1 − (1 + (1 − c_e)²) c_e, c_e the exiting Fresnel term at the glass's index (`KHR_materials_ior`, 1.5 when
    absent; 0.911 at normal incidence for 1.55). **f** is worked out per glow in planning (`Glow.shadow_factor`): that
    share for each glowing triangle (its shading normal the sum of its corners' vertex normals, else its winding's), averaged
    weighted by the solid angle the triangle subtends at the cover's source centre (`Cover.centre`: the power-weighted
    position of its sources), area × |cosine of its winding's normal with the direction| / distance²; a triangle with no
    area, or whose centroid is the source, has no weight, and f is 1 when no triangle has any, so nothing is divided by zero.
    Almost all lamp glass faces away from its light, so f is mostly 1 (in the golden and calibration homes it is below 1 in
    three only: Example7 0.9865, Alps Hotel 0.9902, `calib-lamp-glass` 0.9948; every other cover 1.000); a glass wound inside
    out, or with no normals, gives f from its winding (0.911 for a globe wound inward). **Volume glass**
    (`KHR_materials_volume`, which §5 draws as `glass`, not pass-through) that glows is stop-glass too, with
    `transparency.shadow` black: it blocked a shadow ray before and still does. None of the 237 glowing covers in the homes of Plan 5's comparison and calibration runs is volume glass, so
    that case rests on a test. Lamps that are off and glass that does not glow are drawn as before.
  - **The bar, TH-54** (proposed in `docs/requirements/review.md` §10 until the workbook carries it): a glow shows its plan,
    the mean `EMISSION` luminance over the pixels wholly inside it over its planned radiance
    (`lamps.planned_radiance`: colour × watts × η / (π × area)) between `checks.glowPlannedMin` (0.95) and
    `checks.glowPlannedMax` (1.05), with the night clamp on (a bulb: its central 4 × 4 pixels; `test_lamp_glow.py`, the TH-54
    tests; the GPU lamp cases' figures are Plan 6's comparison run's).
  - **Bulbs.** A bulb-kind source: the mesh it sits on, glass or opaque, glows, all of it, with the source's watts
    (`lamps.sitsOnGlows` 1; no sphere is added) when it is bulb-sized, its bounding radius (half the diagonal of the
    box round its triangles) at most `lamps.bulbMeshRadiusFactor` × the light's `radius_m`; with `sitsOnGlows` 0, or
    for a larger mesh (a shade, a globe), it stays as drawn. **Since renderer 0.9.0 `sitsOnGlows` is 0** (1 before) and
    `bulbMeshRadiusFactor` 1e9 (3.5 before), so at the defaults a mesh a source sits on is drawn as it is and glows nothing, and the
    source's own bulb is the sphere below (BL-135). When none of the meshes the source sits on is the bulb, the
    sphere bulb has the radius `lamps.bulbMinRadius_m` (1.2 mm) only; when one is, no sphere is added, and a larger mesh
    the source also sits on stays as drawn. Without a mesh it sits on, the bulb is a sphere `b<k>` (k the index in
    `lights.point`) at the source, an icosphere of `lamps.bulbSubdivisions` (2: 320 triangles), of radius
    max(`bulbMinRadius_m`, min(`radius_m`, `lamps.bulbFraction` × d)), d the distance to the nearest triangle of the
    body: the fraction (0.5 before renderer 0.9.0) keeps it inside the body, the floor keeps it about a pixel at 1024 × 768
    from 2 m. Since 0.9.0 `bulbFraction` is 1e9, so the sphere takes the light's own `radius_m` (SH3D's, 3.25 cm) and can
    poke past a thin stick: a known gap (AC-11-4, BL-147). How each is drawn
    (Plan 6; `materials.bulb_props`, `scene_loader._add_lamps`), always with the camera-only emission at the source's full
    `power_W` and colour:
    - a **sphere bulb** is stop-glass passing everything: `kt` 1, `kr` black, both IORs 1, `transparency.shadow` 1. Every
      camera ray stops at it and shows the planned radiance (over 4π r², the sphere's area), and every other ray goes through it, so it
      neither blocks light nor shows black in a mirror; the archglass it replaces, at an interior IOR of 1.001 (`BULB_IOR`,
      gone), showed the bulb on a quarter of its samples;
    - a **glass bulb mesh** is stop-glass passing what it passed before: archglass with `kt` and `transparency.shadow` = `kt`
      (f is 1: the source sits on the glass, which has no side to weigh), volume glass with `kt` and `transparency.shadow`
      black;
    - an **opaque bulb mesh** keeps its own material plus the glow, as in 0.6.0: it already stops every camera ray and
      blocks its own sphere light, glow or not, and keeps blocking bounced and shadow rays (a black emitter instead gained
      nothing measurable and would block what a `MASK` or `BLEND` mesh passes today).

    It does not carry the source's light: the sphere light still does, so shadows do not sharpen.
  - **Inner glows** (Plan 6; AC-11-4, TH-50; `lamps._inner_glows`, `Glow.inner`). A camera ray that has crossed a glowing
    glass is a bounced ray, and a glow is hidden from bounced rays, so a glow the camera sees only through another glow of
    its lamp (a bulb inside a glowing shade) would show dark. Such a glow is **inner**: `visibility.indirect.specular.enable`
    true, so a camera ray that has passed the outer glass sees it (diffuse and glossy stay false, so no bounced path sees it).
    The rule works on the planning rays: for each source of a cover, the glows its rays leave through, a glow counting for a
    source only when that source alone sends it at least `lamps.coverPrimitiveShareMin` (0.01 before 0.9.0; 0 now) of the cover's watts (the share
    that makes a glass glow at all, so the few rays one globe of two sends through the other do not count); where a source has
    two or more, every one but the largest by glowing area (its exit triangles) is inner, and a glow that is inner for any
    source is inner. A bulb mesh is never inner. The rule finds the hanging light's bulb, which the camera sees along lines
    that never pass its source (a rule on "a source ray crosses A, then B" would not). A wrong "inner" costs only a leak that
    TH-50 bounds (+0.3 to 1.4 % of the room's light in the design spike, `docs/audit/lamps-lit/`; 1.0047 on the floor and
    0.9955 on the wall of the `bulb-in-band` fixture, bar 0.08).
  - **Mirrors and the glass's own reflection.** A mirror shows a lamp's inner glows (they are seen after a specular bounce)
    but not its outer ones (hidden from every bounced ray). Glowing glass also **loses its reflection**, to the camera and in
    a mirror: stop-glass reflects nothing (`kr` black, no change of index), where the archglass it replaces reflected a
    share of what faced it. That is accepted (spec §2.2); in the WSL fixtures a mirror shows the glowing globe at **0.748**
    of the brightness it has in the archglass glow-off build at the Draft preset's path depth (8), **0.810** at the Standard
    preset's (12) and 0.831 at 24 (measured on the stop-glass without its emission, in the mirror box of the fixture), and the
    bare stick's sphere bulb at 0.96 at depth 8. Not all of that is the lost reflection: each stop-glass crossing spends two
    specular path vertices that archglass's pass-through did not, so part of the 0.75 is path depth (the same cause as the
    bulb's 0.96), and what is seen *through* glowing glass at Draft gets two bounces fewer of indirect light. The mirror
    test compares a glowing lamp with the same build without its emission for that reason.
  - **Behind glowing glass: the sky picture is painted since 0.8.0; unlit materials and another lamp's glow are still not
    shown as through clear glass** (AC-12-3, AC-11-4; BL-001 is fixed, BL-085 is open). A camera ray that has crossed
    stop-glass counts as a bounced ray, the same fact that hides an outer glow from it. In 0.7.0 that left `sky_mask` 0
    behind the glass (the sky marker `skymark` is invisible to bounced rays, §7) and the pixel showed the **raw film sky**:
    the glow plus `kt` × the sky picture × `sky.texture.gain` × k(e), far above the room's white, a pale near-white patch
    where 0.6.0 had shown the painted picture. It was visible on faint glass (Example7's hanging shade, planned 45.8, by day)
    and in twilight; bright glass clipped to white either way. On the GPU (renderer 0.7.0 at Standard, Example7's kitchen
    pendant, planned 35, hung in front of the garden door by day) the pixels of the shade that have the painted sky behind
    them with the glow off read `sky_mask` 0.01 with the glow on against 0.96 off, and `final.png` (169, 197, 252) with it
    on against (116, 153, 188) off: a flat pale-blue patch brighter than the painted sky beside it (luma 195 against 174),
    where clear tinted glass reads darker than the sky (147). The review's CPU probe (a lamp at 0.05 W hung in front of an
    open window, a sky picture, by day; `docs/audit/lenses/stopglass_probe.py`) read `sky_mask` 0 behind the globe with the
    glow on and at least 0.5 with it off, and `final.png` about (206, 227, 254) against the painted picture's (90, 136, 209)
    (`docs/phase2-log.md`, “Plan 6”, “For Suhayb's judgement”). **Since 0.8.0** the sky behind the glass is read through a
    second marker and the stop-glass's own id (§7, "The sky behind a lamp's glowing glass"), painted with the glass's hue
    (kt² × T behind a closed globe) and the glow added on top (§13): the pixel is never darker than the painted sky alone,
    and the lamp's inner glows (group 3) are kept. [TH-55]: the mean |`sky_mask` on − off| over the globe's pixels is 0.0000 on the CPU fixture
    (`checks.skyBehindGlowMaskMax` 0.05), where 0.7.0's is 1.0, the sky lost, and 0.0268 on the GPU's kitchen pendant (29 Nov; 0.7.0's 0.960, §7). **What stays lost, BL-085** (Phase 3, P3, rare: a
    lamp's glass in front of an unlit surface or of another lamp): an **unlit material** behind the glass (the unlit layers
    read `MATERIAL_ID_MASK`, the first hit, and the first hit is the glass) and **the glow of another lamp** seen through it
    (the inner-glow rule above is per lamp; the glass's own lamp is kept). Fixing them needs a second camera-only pass for
    the layers (high cost) or the inner-glow rule extended to other lamps' glows (+1 to 4 % of the room's light in the
    design spike, bounded by TH-50). **Mirrors keep the raw physical sky**, as before.
  - **The night clamp caps a glow whatever its drawing.** The night clamp (`render.radianceClampNight`, §13) is LuxCore's
    variance clamp, which caps any emitter pixel at about `radianceClampNight` × (1 + ln n) at n samples, whether the emitter
    is stop-glass, archglass or an opaque mesh (at the clamp's 1600, the night clamp until renderer 0.9.0: 5,409 at 16 samples,
    8,480 at 64, measured on a black stop-glass mesh; the night clamp is now the day clamp, 90000, 56 times as high). A bulb or glow planned above that therefore shows below its plan on any drawing; the TH-54 tests set a
    fixture lamp's watts for a planned radiance under that reach, and the GPU lamp cases are measured in Plan 6's run.
  - **What stays a sphere light:** every source, at its full watts, whatever it became (cover, bulb or none). Nothing
    replaces a sphere light.
  - **`lamps.glow`** (`config/tunables.json`: 1 or 0, a number because the exporter's config test reads numbers): 0 plans
    and adds nothing, renderer 0.4.0's lamps. The CLI's `render --no-glow` (tools only; not on the protocol) sets it to 0
    for that run; the scene cache does not key on it, so that run is its own process. The baseline of the light check
    (`compare.py --calibration` and the lamp cases, `gpu-noglow\`) is this switch.
  - **Exposure and white balance:** a glow's pixels carry `EMISSION` above 0, so the light mask (§13) leaves them out: the
    glow's own pixels do not enter the meter or W. On the lamp cases the incident reading with the glow on over off is 0.9915
    to 1.0006 and W moves by Δuv 0.00002 at most (`docs/phase2-log.md`, “Plan 4”, the archglass glow of 0.5.0): the glow
    changes the path sampling, so that is probably render noise, not light the glow adds. The stop-glass glow's are Plan 6's.
  - **Checked** (TH-50, AC-11-4): the room's light with the glow on over the glow off, per patch of a lamp calibration home
    (below) within `checks.lampLightChangeMax` (0.05); on the WSL fixtures (`test_lamp_glow.py`, CPU, a small lamp body of
    each class in a closed box) within `checks.lampLightChangeFixtureMax` (0.08). Figures: `docs/phase2-log.md`, “Plan 4”.
- **Mesh lights** → emissive material in glTF (visual) and `lights.mesh[]` with `power_W`,
  colour, area and `visibleToCamera`.
  *Renderer note (LuxCore, `render-core`):* the renderer reads `lights.mesh[]`, not `emissiveFactor`. The primitives
  with an entry's `node` and `material` each get their own LuxCore material: the glTF material mapped as in §5, plus
  `emission` = the entry's `color`, `emission.power` = `power_W` × the primitive's area / the area of all the entry's
  primitives, `emission.efficency` = η and `normalizebycolor` false (LuxCore spreads `emission.power` over the one mesh
  an object is, so a lamp of several primitives must be split by area). `visibleToCamera` false makes the objects
  `camerainvisible`: lit and lighting as ever, seen by no camera ray. LuxCore emits from the front face of a
  triangle only, which is how the area is counted (one-sided, as SunFlow's), so a light-source material that is
  `doubleSided` emits from its front face alone: no reversed copy is made for emitters (that is for unlit and coated panels), and
  its watts are not doubled. The two emit equal flux, but a square of area `A_REF` facing down puts its watts into the
  half space below and a point light spreads them over a sphere, so right below at 2 m the floor gets 4.0 times the
  light (planning measurement; 3.97 on the CPU, `test_scene_loader.py`'s AC-11-3 test). An entry that matches no
  primitive, or whose colour is black, adds no light (the first with a note).
- **Ceiling light option** → no geometry in glTF. `lights.ceiling[]` gets one **sphere light** per room with a visible
  ceiling on a visible level, as SunFlow's (PR:313–356; renderer and exporter 0.3.0, Phase 2 look fixes): its centre is
  the room's centre in the plan (`room.getXCenter()`, `room.getYCenter()`, the middle of the bounds of the room's
  points: for an L-shaped room it can fall outside the floor, and the sphere goes there all the same), at the ceiling
  height computed there as PR:309–345 minus 0.25 m (`ceilingLight.belowCeiling_m`, PR:352), in frame C; its radius is
  `radius_m` = 0.20 m (`ceilingLight.radius_m`, PR:353); `power_W` is the room's `K_CEILING · √area`, area being the area
  the room's points enclose (`new Area(room shape)`, as `Room.getArea()` and the 3D view take it: a region the outline
  goes round twice counts once, a hole is out); `color` as above; `visibleToCamera` false. Each entry is `{kind:
  "ceilingLight", roomId, position, radius_m, power_W, color, visibleToCamera}`. One per room, whatever its outline.
  `lights.ceiling` is optional in the schema (a package of exporter 0.2.0 has none); `lights.area[]` stays in the schema
  and is written `[]`.
  *Renderer note (LuxCore, `render-core`):* each entry is a LuxCore `sphere` light, exactly as a point light is: its
  `position`, `radius` = `radius_m`, `color` as given (`normalizebycolor` false), `power` = `power_W` at efficacy η. It
  stays in LuxCore's default light group 0, like every light but the sky marker (§7); it is not geometry, so no camera
  ray ends at it and no ray stops at it (the ceiling above it is seen and lit as without a light, and the sphere lights
  that ceiling, as SunFlow's does), and its radius gives the soft shadow of a 20 cm source (`test_scene_loader.py`:
  an object under it shades the floor below, a penumbra 6 pixels wide where a 1 mm light has 3, and its watts give the
  floor right below it the irradiance of a point light of the same watts to 0.8 %). A black entry is skipped; an entry
  with `visibleToCamera` true (the exporter writes false) is rendered invisible too, with a note. A package
  of renderer 0.2.0 (`lights.area` polygons, no `lights.ceiling`) is still rendered as it was: each polygon is a mesh of
  its own, its polygon ear-clipped in its plane (`polygons.py`, NumPy) and turned to face `normal`, with a black material
  emitting `power_W` in `color` as a mesh light's does, fully transparent and `camerainvisible` when `visibleToCamera`
  is false, so that no ray stops at it (a light that stopped rays left the ceiling black and the floor 5 % darker, PATHCPU);
  an entry with `oneSided` false is rendered one-sided with a note, one of no area adds a note.

### Calibration plan (Phase 2)

1. **Scenes**, built in code (`CalibrationScenes`, a Windows test class; saved under
   `%LOCALAPPDATA%\Sunroom\compare\calib\`, never in git): `calib-point-<P>-<colour>` (closed 4 × 4 × 2.5 m room,
   one single-source lamp; P ∈ {0.25, 0.5, 1}; source colours white, red `0xFF0000`, warm `0xFFC080`),
   `calib-mesh-<P>` (same room, catalog lamp with light-source shapes), `calib-ceiling-<9|16|36>` (ceiling light on;
   rooms of 9, 16, 36 m²), `calib-mixed` (one point lamp and one mesh lamp at P 0.5). As built (20 Nov 2026): the
   point lamp is the catalog's "White light source" (`eTeks#lightSource`, the first light of the catalog's own list
   with one source and no light-source materials: a 10 cm source at 220 cm, no surfaces), the mesh lamp its "Outdoor
   light" (`SpaceMushrooms#uYwtvpcB9QyNjZnYsdCc`, its only light with light-source materials, scaled to half its
   402 cm and turned so its pole stands behind its lamp panel); in `calib-mixed` the point source has the mesh lamp's
   diffuse colour (`0xFFE0B8`), so both lights have the same colour factor. Every surface is the neutral grey
   `0x1F1F1F`, not white: a white room clips SunFlow's patches at the default power already, and SunFlow renders a
   night with direct light only (no `gi.engine` at night with an observer camera, PR:557–577), while the GPU adds every
   bounce; in the grey room the GPU's indirect light is 0.4–2.3 % of a patch's light (measured, depth 1 against
   depth 12, CPU), so both engines compare the same, direct, light. Night (23:00), observer camera at
   (50, 50, 170) cm looking at the far corner, its pitch centring the patches.
2. **Render** each with SunFlow (SH3D's photo panel at its best quality, `ComparisonWinTest
   -Dsunroom.calibration=true`) and the GPU path (`plugin/tools/compare.py --calibration`, preset Standard), same
   camera and size (1024 × 768). The GPU's numbers come from its linear image (`final.npz`), so no exposure enters.
3. **Measure** the mean linear luminance (Rec. 709) of fixed 24 × 24 px patches (floor under the lamp or at the room
   centre, far wall at 1.25 m; `patches.json` beside each package) in both, SunFlow's 8-bit output converted with
   `lin()`; a SunFlow patch with any channel at 250 or more is clipped and its rows are left out.
4. **Check ratios; `K_POINT` is not fitted.** GPU must reproduce SunFlow's ratios: P² law (P = 1 vs 0.5 →
   4×), mesh vs point, ceiling vs point, √area, and hue per colour. The expected GPU ratio is SunFlow's × `lin(c)/c`
   of the colours involved (luminance-weighted; c the point source's colour, the mesh light's diffuse, the ceiling
   light's colour / 0xD0), since SunFlow scales a light by c and the contract by `lin(c)`. A ratio more than 10 % off
   corrects only the constant that owns it (`A_REF` for mesh vs point, `kCeilingFactor` for ceiling vs point); a hue
   miss against the contract's linear colour is reported, not fixed. `K_POINT` stays 240 W: lamps keep real-bulb
   strength, and absolute brightness is the tone step's (§13). A 2× mesh miss would mean SunFlow's mesh lights are
   two-sided.
5. **Record** the calibration table in this file and the constants in config; Suhayb signs off on the images.

**Calibration result of Phase 2 Plan 2, with the polygon ceiling light (20 Nov 2026, renderer 0.2.0, RTX 3070 Ti; run folder
`%LOCALAPPDATA%\Sunroom\compare\20261120-130525-calibration`, its `calibration.md` holding all 89 rows).** Error =
GPU ÷ expected − 1. "Equal flux" is the ratio the two engines' light shapes give at equal flux, direct light only:
SunFlow's ceiling light is a 20 cm sphere 25 cm under the ceiling, the GPU's a Lambertian light over the whole
ceiling (T3), so per watt the GPU's lights the floor centre 1.77 times (16 m²) as much and the far wall 1.24 times;
point and mesh lights have the same shape in both engines.

| Check | Pair | Patch | SunFlow | Expected GPU | GPU | Error | Equal-flux expected | Equal-flux error |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| P² law, point white | P 1 / 0.5 | floor | 4.011 | 4.011 | 4.000 | −0.3 % | | |
| P² law, point white | P 1 / 0.5 | wall | 4.001 | 4.001 | 4.000 | −0.0 % | | |
| P² law, point white | P 0.5 / 0.25 | floor | 4.020 | 4.020 | 4.000 | −0.5 % | | |
| P² law, point white | P 0.5 / 0.25 | wall | 3.993 | 3.993 | 4.000 | +0.2 % | | |
| P² law, point red | P 1 / 0.5, 0.5 / 0.25 | floor, wall | 3.993–4.020 | as SunFlow | 4.000 | −0.5 to +0.2 % | | |
| P² law, point warm | P 1 / 0.5, 0.5 / 0.25 | floor, wall | 3.997–4.033 | as SunFlow | 4.000 | −0.8 to +0.1 % | | |
| P² law, mesh | P 1 / 0.5 | floor | clipped | | 4.021 | left out | | |
| P² law, mesh | P 1 / 0.5 | wall | 4.000 | 4.000 | 4.014 | +0.4 % | | |
| P² law, mesh | P 0.5 / 0.25 | floor | 3.989 | 3.989 | 3.995 | +0.2 % | | |
| P² law, mesh | P 0.5 / 0.25 | wall | 3.999 | 3.999 | 4.002 | +0.1 % | | |
| Red vs white | P 1, 0.5, 0.25 | floor, wall | 0.2126 | 0.2126 | 0.2106–0.2107 | −0.9 % | | |
| Warm vs white | P 1, 0.5, 0.25 | floor, wall | 0.7842–0.7879 | 0.6027–0.6056 | 0.6048–0.6049 | −0.1 to +0.3 % | | |
| Mesh vs point white | P 1 | floor | clipped | | 3.471 | left out | | |
| Mesh vs point white | P 1 | wall | 1.049 | 0.9176 | 0.9463 | +3.1 % | | |
| Mesh vs point white | P 0.5 | floor | 3.733 | 3.266 | 3.452 | +5.7 % | | |
| Mesh vs point white | P 0.5 | wall | 1.049 | 0.9177 | 0.9429 | +2.7 % | | |
| Mesh vs point white | P 0.25 | floor | 3.761 | 3.291 | 3.456 | +5.0 % | | |
| Mesh vs point white | P 0.25 | wall | 1.047 | 0.9162 | 0.9426 | +2.9 % | | |
| Mixed: mesh vs point | P 0.5 | floor under each | 2.248 | 2.248 | 2.395 | +6.5 % | | |
| Ceiling vs point white, `kCeilingFactor` 0.04101 | 16 m² / P 0.5 | floor | 0.6581 | 0.6581 | 1.143 | **+73.6 %** | 1.167 | −2.1 % |
| Ceiling vs point white, `kCeilingFactor` 0.04101 | 16 m² / P 0.5 | wall | 0.6567 | 0.6567 | 0.8048 | **+22.6 %** | 0.8112 | −0.8 % |
| Ceiling vs point white, `kCeilingFactor` 0.0281 | 16 m² / P 0.5 | floor | 0.6581 | 0.6581 | 0.7831 | **+19.0 %** | 1.167 | −32.9 % |
| Ceiling vs point white, `kCeilingFactor` 0.0281 | 16 m² / P 0.5 | wall | 0.6567 | 0.6567 | 0.5514 | **−16.0 %** | 0.8112 | −32.0 % |
| √area, ceiling | 36 / 16 m² | floor | 1.490 | 1.490 | 0.9572 | **−35.8 %** | 0.9542 | +0.3 % |
| √area, ceiling | 36 / 16 m² | wall | 0.7947 | 0.7947 | 0.8242 | +3.7 % | 0.8188 | +0.7 % |
| √area, ceiling | 16 / 9 m² | floor | 1.338 | 1.338 | 1.066 | **−20.3 %** | 1.073 | −0.6 % |
| √area, ceiling | 16 / 9 m² | wall | 0.9304 | 0.9304 | 0.9288 | −0.2 % | 0.9263 | +0.3 % |

Hue (GPU chroma of each patch against the contract's linear colour, every P, floor and wall; SunFlow's chroma is
its colour bytes'): white r/g, b/g 1 → 0.9976–0.9993 (−0.2 to −0.1 %); red g/r, b/r 0 → 0 and below 7 × 10⁻⁷; warm
`0xFFC080` r/g 1.897 → 1.891–1.892 (−0.3 %), b/g 0.4095 → 0.4099 (+0.1 %), SunFlow 1.328 and 0.667; mesh (diffuse
1.00, 0.88, 0.72) r/g 1.336 → 1.330–1.346 (−0.4 to +0.7 %), b/g 0.6373 → 0.6374–0.6430 (+0.0 to +0.9 %), SunFlow
1.136 and 0.818. No hue miss.

Outcome: the P² law, the colours and mesh vs point (`A_REF`) hold within 10 %; `K_POINT` and `A_REF` are unchanged.
With `kCeilingFactor` 0.04101 (SunFlow's flux) ceiling vs point missed SunFlow's ratio by +73.6 % (floor) and +22.6 %
(wall), while at equal flux it held within 2.1 %: the cause is the light's shape, T3's soft light over the whole
ceiling against SunFlow's 20 cm sphere, which per watt lights the floor centre 1.77 times and the far wall 1.24 times
as much. The renderer is not the cause: `calib-ceiling-16` on the Windows GPU and on the WSL CPU (CLI, preset
Standard) agree to 0.03 % (floor) and 0.43 % (wall), `calib-point-0.5-white` to 0.04 %, so the transparent ceiling
emitter's energy is the same on both. No single value brings both patches within 10 % (the floor asks for 0.58 times
the factor, the wall for 0.82 times); so `kCeilingFactor` is set to 0.0281 (0.685 times, about their geometric
mean), which minimises the larger ratio error (GPU ÷ expected, as a factor: 1.19 on the floor, 1 / 0.84 = 1.19
on the wall): re-rendered (run `...\compare\20261120-134540-calibration`), the
floor is +19.0 % and the wall −16.0 % off SunFlow's ratio, so the ceiling light now gives 0.685 times SunFlow's flux.
The floor's √area rows (−35.8 %, −20.3 %) are the shape alone (equal flux +0.3 %, −0.6 %) and no constant changes a
ratio between room sizes; they are unchanged by the new factor.

Day A/B pair (AC-19-1; final run `%LOCALAPPDATA%\Sunroom\compare\20261120-135605`, measured as §13 says): Modern Flat
by day with its ceiling light on and off gives a GPU mean display luminance of 0.1809 and 0.1819 (the automatic
exposure takes the difference back) and L̄ 30.103 and 29.067, so the ceiling light adds about 3.6 % to L̄ by day;
SunFlow gives 0.4958 and 0.1332 (3.7 times).

**Calibration result of the look fixes (20 Nov 2026, renderer 0.3.0, RTX 3070 Ti): the ceiling light as SunFlow's
sphere.** The sphere is SunFlow's shape (§8, ceiling bullet), so the floor/wall split of the polygon light is gone and one
factor fits both patches. The calibration homes' SunFlow references are Plan 2's (cached), the GPU packages are exported
again by the plugin 0.3.0 (`lights.ceiling`) and rendered at Standard: all 15 cases, 89 rows. At the first value, Plan 2's
0.0281, ceiling vs point (16 m² / P 0.5) was −31.7 % (floor) and −31.5 % (wall) off SunFlow's ratio (GPU 0.4496 against
0.6581 and 0.6567; run `%LOCALAPPDATA%\Sunroom\compare\20261120-233511-calibration`): the same error on both patches, so
a single factor of 1.4638 (floor) and 1.4607 (wall) corrects them, 0.04113 and 0.04104, which are SunFlow's flux, 0.04101,
within 0.3 %. `kCeilingFactor` is set to **0.04101**, the derived value, not fitted to the last digit; re-rendered (run
`...\compare\20261120-233946-calibration`, `calibration.md` with all 89 rows):

| Check | Pair | Patch | SunFlow | Expected GPU | GPU | Error (0.0281 → 0.04101) |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| Ceiling vs point white | 16 m² / P 0.5 | floor | 0.6581 | 0.6581 | 0.6561 | −31.7 % → **−0.3 %** |
| Ceiling vs point white | 16 m² / P 0.5 | wall | 0.6567 | 0.6567 | 0.6561 | −31.5 % → **−0.1 %** |
| √area, ceiling | 36 / 16 m² | floor | 1.490 | 1.490 | 1.492 | +0.1 % |
| √area, ceiling | 36 / 16 m² | wall | 0.7947 | 0.7947 | 0.7954 | +0.1 % |
| √area, ceiling | 16 / 9 m² | floor | 1.338 | 1.338 | 1.328 | −0.8 % |
| √area, ceiling | 16 / 9 m² | wall | 0.9304 | 0.9304 | 0.9298 | −0.1 % |

The √area rows, which no constant could move under Plan 2's polygon (−35.8 % and −20.3 % on the floor), now hold within
0.8 % (the 0.0281 run gave the same, they do not depend on the factor). Every other row is as in Plan 2 (P² law, colours,
mesh vs point: within 10 %; none missed; the two mesh rows at P 1 on the floor are left out, SunFlow's patch clipped).
With the same shape in both engines the light-shape factor is 1, so `plugin/tools/compare.py` no longer writes Plan 2's
*Geometry* and *Equal-flux* columns (look fixes Task 6; they integrated Plan 2's polygon light against SunFlow's sphere).

Pass criteria: AC-11-1 (power 0 or off = no contribution), AC-11-3 (ordering and hue follow the
table), AC-19-1 (ceiling light on/off).

**Lamp homes (Plan 4, AC-11-4, TH-50).** One calibration home per class of lamp that glows, in the same room and with
patches in the same way (`CalibrationScenes`, `-Dsunroom.calibration=true`): `calib-lamp-glass` (a lamp inside glass),
`calib-lamp-glass-opaque` (glass plus opaque), `calib-lamp-shade` (an open shade or hood) and `calib-lamp-bare` (a bare
bulb). Each has the far wall's patch and the one of the floor or the ceiling that its lamp lights directly (`"lamp": true`
in `patches.json`). They are the catalog's first lamp of the class where it has one (Wall uplight, Floor uplight); the
catalog has none inside glass and its only bare light is the Minimal floor lamp, so those two take Alps Hotel's own lamps
(a wall spotlight, the candlestick): the bare home's lamp is not a catalog lamp of SH3D 7.6.1. `compare.py --calibration`
renders each lamp home twice, with the glow and with `--no-glow`, and writes the ratio per patch against TH-50.

## 9. Quality presets

`quality.preset` maps to fixed engine stops (AC-21-1). The values live in `config/tunables.json`
(`presets`); this table mirrors them. The last two columns are measured: on 22 Dec 2026 on Suhayb's RTX 3070 Ti
(driver 621.47, renderer 0.12.0, plugin 0.4.3), Example7 through GPU Photo, the median of three first renders of a
session (Render to the dialog showing "Done": export, scene load, render and denoise), from
`docs/audit/p3-1-preset-timing.json` (`docs/phase3-log.md`, "P3-1: preset timing"):

| Preset | Halt samples / pixel | Halt time cap | Max path depth | Denoise | Render → image, 1024 × 768 | Render → image, 1024 × 1024 |
| --- | --- | --- | --- | --- | --- | --- |
| `draft` | 16 | 30 s | 8 | on | 16.3 s | 17.6 s |
| `standard` | 64 | 120 s | 12 | on | 20.9 s | 25.9 s |
| `high` | 128 | 600 s | 16 | on (AC-20-1) | 30.2 s | 37.4 s |
| `custom` (GPU Photo's Custom: no sample halt, the minutes × 60 s, High's depth) | the package's, × the night factor at night | the package's, × the night factor at night | the package's | as given | not timed | not timed |

Rendering stops at whichever halt comes first. A package whose sun is off takes `render.nightSampleFactor` times the
halt samples and the halt time, whatever its preset, `custom` included (§13, "Night grain"; 1 since renderer 0.9.0, 2.0 before); the path
depth stays the preset's. `quality.device` is `auto` (GPU, then CPU
fallback), `gpu` or `cpu`. The renderer uses `quality.device` and `quality.denoise` unless the render
request overrides them (`docs/protocol-v1.md`).

Renderer requirement (Phase 0 finding, `docs/phase0-results.md`): when `denoise` is on, the
renderer must give OIDN **albedo and normal** guide passes; colour-only denoising smears
textures. Phase 0 measured 64 spp + guided OIDN at 18.3 s for Example7 at 1024 px on an
RTX 3070 Ti, 13.5× SunFlow level 4 on the same PC.

A scene that is reused (the second Render of an unchanged home) skips the 6.4 s load: High takes 24.1 s at
1024 × 768 and 30.6 s at 1024 × 1024. High at 1024 × 1024 against SunFlow level 4 on the same PC (256.2 s): 6.8 ×,
under TH-07's 10 ×, and within TH-08's 120 s (AC-21-2, reported, not judged; `docs/phase3-log.md`).

Renderer requirement (Plan 5, UC-20, AC-20-1): the denoised image holds none of the raw film. LuxCore's `INTEL_OIDN` step
adds `sharpness` × (raw pixel − denoised pixel) back, 0.1 by default, which returned every firefly at a tenth of its
strength; the renderer sets `film.imagepipelines.1.0.sharpness` to `render.denoiseSharpness` of `config/tunables.json`
(**0.0**, renderer 0.6.0) on every denoising job. A job that does not denoise (`denoise` off) has no such step and no such
property; a stopped job's image never passes through the step (R17: it is the raw film), and a preview (pipeline 0) is never
denoised. A Spherical job's final image is denoised once more with its left and right edges wrapped (§13).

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

Decided later:

7. **Specular colour:** `KHR_materials_specular` added to the extension list (§2, §5), decided
   with Suhayb on 20 Nov 2026 (look fixes, T8); rejected: carrying the colour in `SH3D_render`
   (only our renderer would understand it).

## 12. The exporter: what it writes

The exporter (`sh3dgpu.exporter`; Phase 1, 17 Nov 2026, with Phase 2 Plan 2's additions of 20 Nov 2026 and the look
fixes' ceiling spheres, plugin 0.3.0) writes this contract with these limits and choices, from the plans' rulings and the decisions of `docs/decisions.md`
(the section “Phase 1 Plan 2” and the 20 Nov 2026 row):

- **Package:** `scene.glb` + `scene.sh3d_render.json` in a folder named after the home (§1's `<name>` is `scene`).
  Export Render Scene… defaults to `%LOCALAPPDATA%\Sunroom\exports\<home>-<yyyyMMdd-HHmmss>\`
  (`~/.local/share/Sunroom/exports` outside Windows).
- **Lights:** point sources, mesh lights and ceiling lights (§8). `lights.ceiling` holds the ceiling lights (T3; spheres
  since the look fixes, plugin 0.3.0; Phase 2 Plan 2's `lights.area` polygons are no longer written, the array stays and
  is `[]`) when the export asks for them (`ExportOptions.ceilingLights`: GPU Photo's **Ceiling lights** box, which starts
  from the home's ceiling light colour > 0 as SH3D's photo panel reads it, PhotoPanel:440; Export Render Scene… takes
  the home's setting), else it is empty. The colour is the home's ceiling light colour, or SH3D's default 0xD0D0D0 when
  the home's is 0 and the box is on (what SH3D's own box writes, PhotoPanel:449), passed to `CeilingLights`: no home is
  written, the snapshot's clone included. Rooms are the home's (PR:305), the ceiling height is copied from PR:309–345.
  Each entry: `kind` `"ceilingLight"`, the room's id, one sphere per room (§8: the room's centre, whatever its outline,
  25 cm under the ceiling height, radius 0.20 m, both from `config/tunables.json`); `visibleToCamera` false; `power_W`
  the room's `K_CEILING · √area`, the area being the one the room's points enclose (equal to `Room.getArea()` unless the
  outline goes round a region twice). A room whose points enclose no area gets no sphere.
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
  Phase 2 Plan 2: the map is one more image of the `.glb`, a PNG that no texture uses, §7; `sky.texture` names it with
  the home's X offset, already applied, `mirroredBelowHorizon` true and `gain` = `sky.textureGain`), else `physical`
  by day and `none` at night; `sky.groundAlbedo` only with the physical sky. A sky image Java cannot read fails the
  export, as it fails SH3D's photo (PR:272–274).
- **Image pipeline:** `tonemap` `"auto"`; `exposure_EV` is the brightness GPU Photo starts the job with (its
  Brightness row, −3 to +3 EV, Phase 2 Plan 2; 0 from Export Render Scene…), written as a number such as `0.0`;
  `output` `"sRGB"` (§13).
- **Items:** 3D labels and polylines are skipped (`D1.skippedItems`), line geometry too (`D1.lineGeometries`).
  An item with no geometry (all its shapes hidden, e.g. on a level above the selected one) is still listed in
  `objects[]`, with `nodes: []`.
- **Materials:** walls, rooms and the ground stay `OPAQUE` even with an alpha texture (R10); a transparent,
  untextured shape with no `Material` is unlit (R11). A shape SH3D draws textured whose image the export cannot
  show (its UVs dropped by G8, or a texture that did not embed) is written untextured but never as glass: it keeps
  its lit or unlit colour and, when transparent (not wall, room or ground), `alphaMode BLEND` with
  `baseColorFactor.a = 1 − t`, the opacity of the textured row (T10). `TEXCOORD_0` is written only for a textured
  material. A lit or textured material with Java 3D shininess above 1 and a specular colour that is not black (read
  where the shininess is read: `MaterialInput`) carries `KHR_materials_specular` (T8, §5), and every material with a
  shininess above 1 has SunFlow's roughness; without a `Ks` and an `Ns` in its MTL a model keeps Java 3D's defaults
  (specular white, shininess 64), which SunFlow draws as `uber` too.
- **Textures:** the original PNG or JPEG bytes when the texture's file holds them, else the decoded image as PNG
  (Java 3D has rescaled a non-power-of-two image by then); one glTF image per Java 3D texture; a texture has alpha
  only if some pixel's alpha is below 255.
- **Report:** `exportReport` always holds the counters of G5–G8 (0 when a rule removed nothing), plus any other
  rule's counters that are not zero.

## 13. Image pipeline

`imagePipeline` says how the renderer turns its linear image into the 8-bit sRGB image people see (UC-31; Phase 2
Plan 2, renderer 0.2.0). LuxCore only renders linear images (with guided OIDN when denoising); the renderer tones
them itself, in one NumPy function (`render-core/sunroom_render/tone.py`, `display`), for every preview, `final.png`
and every re-tone, so the previews and the final image look the same. Since renderer 0.4.0 (Phase 2 Plan 3, 23 Nov 2026) `auto` is the tone stage of a good photograph (design `docs/superpowers/specs/2026-11-22-phase2-plan3-eye-look-design.md` §5): white balance from the scene's own lights, an incident (grey-card) exposure meter, PBR Neutral and one dithered encode to 8 bits; `filmic` and `linear` stay for tools and tests (the schema's `tonemap` enum is unchanged and the plugin writes `auto`). Each job saves its linear image as `final.npz`
next to `final.exr` (the same pixels, a denoised panorama's excepted: below), so a finished job can be toned again without rendering
(`docs/protocol-v1.md` §5.4).

| `tonemap` | Scale before the curve | Curve | Use |
| --- | --- | --- | --- |
| `auto` (default) | white balance, then 2^(auto_EV + `exposure_EV`) | PBR Neutral (filmic before 0.4.0) | everything; `exposure_EV` is the brightness offset on the automatic exposure (0 = automatic) |
| `filmic` | 2^`exposure_EV` | filmic | a fixed exposure with the same curve |
| `linear` | 2^`exposure_EV` | clip to [0, 1] | comparisons (no curve) |

Then every mode applies the sRGB encoding (IEC 61966-2-1) per channel, × 255, and one deterministic dither before rounding to 8 bits (below). `output` is always `"sRGB"`. The PNGs carry an sRGB chunk (rendering intent 0).

- **White balance and the incident meter** (AC-31-3, AC-31-1; Plan 3, renderer 0.4.0; `white_point.py`, `colorimetry.py`,
  `tone.display`; `docs/decisions.md`, 22 Nov rows). Every job reads LuxCore's raw (never denoised) `ALBEDO` A,
  `DIRECT_DIFFUSE` S and `EMISSION` (film outputs of every job, numbered once by `engine.film_outputs`: reading them costs
  0.009–0.016 s per preview and 12–36 MB of VRAM, and the white point and meter 0.047 s per 1024 × 768 preview, inside
  TH-04/4; each preview reads its own film, the final the final's). The **light mask**
  keeps the pixels whose A and S are finite, whose sky and unlit coverage are below 0.5, that are no lamp face
  (`EMISSION` 0) and whose albedo's lowest channel is above `tone.albedoFloor` (0.05).
  - **W**, the white point, is the colour of the light the scene's sources send straight to the visible surfaces: per
    pixel e = S / A (the surface's colour divided out), and W the mean of the chromaticities e / Y(e) weighted by
    Y(A) × √Y(e) over the mask's pixels with Y(e) above `tone.directLightFloor` (0 since renderer 0.9.0, 0.001 before) × the 99th percentile of Y(e),
    scaled to luminance 1. Never Σ S / Σ A: a shaded wall's colour would enter the denominator only. W_d leaves bounced
    light out; by day W is the total light's instead (next item, renderer 0.10.0; 0.5.0 to 0.9.0 let only the sky's
    bounce move it). With fewer than `tone.meterMinShare` (1 % before renderer 0.9.0; 0 since, so any pixel in the mask counts) of the image in the mask there is no W
    and no reading: the image is toned unbalanced with the reflected meter and the note “white balance off: nothing in view
    to measure the light on” (once; not when the film has no light at all).
  - **By day W is the white point of the total light** (renderer 0.10.0, Plan 9, BL-158; AC-31-5; `white_point.meter`,
    `total_light_region`; `docs/decisions.md`, 9 Dec 2026). The W above is W_d, the direct light's. W_t is the same
    weighted mean over the **near-neutral** surfaces of the *total* light, t = (`DIRECT_DIFFUSE` + `INDIRECT_DIFFUSE`) / A:
    pixels of the light mask whose albedo has its highest channel at most `tone.neutralAlbedoRatioMax` (1.1 before
    renderer 0.9.0; 1e9 since, so every surface of the mask counts) times its lowest, with a finite `INDIRECT_DIFFUSE` and
    Y(t / A) above `tone.directLightFloor` × its 99th percentile. **By day W = W_t**, computed whether or not W_d exists,
    so a room lit only by bounce is balanced too; W = W_d only when W_t cannot be measured (no such pixel). It is
    adaptation, not a correction of the light: a coloured room's bounce moves W toward its colour and D = 0.85 balances
    part of it away, as the eye adapting to the room does. Renderers 0.5.0 to 0.9.0 moved W from W_d only toward a higher
    correlated colour temperature, keeping W_d's Duv, only while |Duv(W_t) − Duv(W_d)| was at most 0.005 (fading to none
    at 0.010) and at most Δuv 0.010 from W_d (`tone.skyBounceDuvMax`, `whitePoint.fade`, `tone.skyBounceMoveMax`, removed
    in 0.10.0 after Suhayb's blind picks of 9 Dec 2026: 5 of 9 pairs for W_t, 1 for the old rule). **Day only**: it runs
    when the scene's sun is on; with the sun off W = W_d exactly (the lamps keep their author's colour).
  - **Pixels seen through glass are left out** (renderer 0.10.0, BL-157; AC-13-1). A job whose scene has window glass, by day or by night, reads LuxCore's
    `MATERIAL_ID` output (UINT: the id of the material a pixel's hit found; not `MATERIAL_ID_MASK`, which PATHOCL takes
    once and the unlit layer holds) and flags the pixels whose id is the glass material id 4244 (`materials.GLASS_ID`, set
    on every material drawn as glass) as g = 1, 0 elsewhere, the flag closed with a 3 × 3 maximum (a pixel the few
    samples missed is filled from a glass neighbour, at the cost of a one-pixel rim round each pane), and `measure.npz` stores it as `glass` (height, width; absent when the scene has no
    window glass, and in every file before 0.10.0). With `whitePoint.maskGlass` 1 (on) a pixel with g ≥
    `whitePoint.covered` (0.5) leaves the light mask, so the garden or street behind a window does not decide W, by day
    or by night; the meter's mask leaves it out only with `tone.meterMasksGlass` 1 (0, off: `tone.referenceLuminance` was
    measured with those pixels in; with them out the golden day homes' median reading is 107.95, 0.20 EV lower, and
    Suhayb kept the switch off on 9 Dec 2026). A view that is all glass has no W (the meter still reads it while `tone.meterMasksGlass` is 0). A lamp's own glowing glass
    is not marked (its own stop-glass). At Draft's 16 samples the raw flag reads 0.83 to 0.89 on glass (0.58 at 4), so
    before the closing about a tenth of the glass pixels stayed in W (Draft and High's W differed by Δuv 0.0023 to 0.0054
    in the plan's runs, which predate the closing). Both masks, the unlit one and the
    glass one, are read in one job on the GPU. Measured (run `20261209-012312-wp-total`, `docs/phase2-log.md`, Plan 9):
    day cases move by up to Δuv 0.0125 against 0.9.0 (Alps Hotel 4,641 K → 5,524 K), night cases by at most 0.0014;
    Example7's wall box b* at dusk −10.66 → −6.61 ([TH-51] at least −8), at twilight −8.005.
    The meter is read with the
    final W, the previews measure W as the final does ([TH-48]: last preview against final, Δuv 0.003), and a glow's pixels
    (`EMISSION` above 0) are outside the mask, so the glow's own pixels do not enter W or the reading (the lamp cases' incident readings, glow on over off, are 0.9915 to
    1.0006, probably render noise; their W moves by Δuv 0.00002 at most). `INDIRECT_DIFFUSE` is a
    film output of every job (`engine.film_outputs`, read by type, never by output number). It is the diffuse light that
    reached a surface after at least one bounce, times its albedo; glossy and glass surfaces book their light elsewhere
    (`INDIRECT_GLOSSY`, `INDIRECT_SPECULAR`), so over a whole frame direct plus indirect is only 0.73 to 0.85 of RGB, and W_t
    is measured only on the near-neutral, mostly matte pixels. Measured (run `20261125-024031`, `docs/phase2-log.md`):
    Example7's wall box b* −4.50 by day, −3.05 at the low sun and −6.57 at dusk (23 Nov −7.12, −9.99, −12.95; [TH-51]
    at least −8); six of the eight day cases moved toward a higher CCT, four of them at the cap; every night case, Tiny Flat
    (near-neutral pixels 0.3 % of the image) and `example7-lamps-day` (W_t is W_d there, 4,673 K) kept W_d.
  - **Adaptation:** `display` adapts `radiance` and `sky_radiance` in CAT16 cone space (Rec. 709 → XYZ → cone space →
    per-cone gains → back) from W part way toward D65, Rec. 709's white, at degree D = `tone.whiteBalanceDegree` (0.85): the
    light W keeps (1 − D) of its tint (15 %). D = 0 or W = D65 leaves a pixel unchanged, and luminance 1 keeps the exposure. The matrix is applied with no clip, and the result clipped once after the sky take-out
    (below), so the take-out stays M(R − S). `sky_colour` and `unlit_colour` (pictures, in display space) are never
    adapted. A re-tone adapts with the stored W at the installed D; a file without W is toned with D = 0.
  - **The meter** reads the light falling on the surfaces: 0.18 (`GREY_CARD`) × exp(mean(log(max(Y(adapted radiance) /
    Y(A), `tone.luminanceFloor`)))) over the mask: in grey-card units, so an 18 % card under the scene's light reads that
    light and the exposure puts it on `tone.key`. `exposure_for` turns the reading into the exposure with the formula below.
    Without a reading (empty mask, files before 0.4.0) the reflected L̄ below is used.
  - **As measured** (run `20261123-005036`, eleven cases, Plan 3 values): the white point, its colour temperature and
    the grey card's value after exposure per case (0.18 is the key: the card lands on mid-grey).

    | Case | W | CCT | Card after exposure |
    | --- | --- | --- | --- |
    | `alps-hotel` | 1.377, 0.934, 0.546 | 4,113 K | 0.283 |
    | `example7` | 1.255, 0.957, 0.670 | 4,663 K | 0.199 |
    | `example7-low-sun` | 0.977, 1.007, 0.998 | 6,578 K | 0.161 |
    | `example7-dusk` | 0.966, 1.007, 1.035 | 6,789 K | 0.160 |
    | `example7-night` | 1.184, 0.980, 0.655 | 4,815 K | 0.052 |
    | `modern-flat` | 1.039, 0.993, 0.950 | 6,158 K | 0.118 |
    | `modern-flat-ceiling-off` | 1.182, 0.969, 0.770 | 5,113 K | 0.116 |
    | `modern-flat-night` | 1.008, 0.999, 0.986 | 6,414 K | 0.074 |
    | `modern-flat-night-ceiling-off` | 1.070, 0.993, 0.866 | 5,749 K | 0.054 |
    | `rent-A9` | 1.003, 1.000, 0.996 | 6,476 K | 0.084 |
    | `tiny-flat-35m2` | 0.991, 1.012, 0.903 | 6,141 K | 0.141 |

    The white-lamp nights are near neutral; Example7's lamps export warm package colours (for example 0.57, 0.36, 0.10),
    so its night W is warm and is balanced part way. W moves with the framing by Δuv 0.0002 (Alps Hotel) to 0.029
    (Modern Flat, ceiling off); the summary reports it.
  - **Assumption:** `DIRECT_DIFFUSE` sees the sun through a window only for LuxCore `archglass`; all 105 transmissive
    materials of the golden comparison packages are `archglass` and the exporter writes no `KHR_materials_volume`
    (`materials.py:82` would make that `glass`, whose sunlight is a caustic outside the measurement).
- **Automatic exposure** (`auto`; renderer 0.4.0 puts the incident reading above in L̄, and the reflected L̄ defined here is that of older files and the fallback): auto_EV = log2 k, with

  k = key / (L̄^a · L_ref^(1 − a)),  L̄ = exp(mean(log(max(Y, luminanceFloor))))

  where Y is the Rec. 709 luminance (0.2126 R + 0.7152 G + 0.0722 B) of each linear pixel, the mean is taken over
  the image's pixels except the unlit materials' (those they cover by half or more; their own colour is put back after
  toning, section 5) and, by day with a sky picture, the sky's (those it covers by half or more, §7; so the day L̄ and
  the reference luminance moved, and the tone values were derived again by the procedure below, Phase 2 look fixes
  Task 6),
  `a` is the adaptation and L_ref the reference luminance. With `a` = 1 every image is brought to the key, so a night
  render would look as bright as a day one; with `a` = 0 every image gets one fixed exposure, key / L_ref. Between
  them, an image 100 times darker than another gets 100^a times the exposure (a = 0.82: about 5.4 EV more for 6.6
  EV less light), so a lamp-lit night stays darker than the day but readable (AC-31-1). L_ref is the L̄ of a typical day
  home. An image with nothing to measure gets L̄ = L_ref.
- **The sky at its own colour** (AC-12-3, §7; `tone.display`): by day with a sky picture the image carries the sky's
  coverage s (1 inside a window, whatever the glass passes, since the look fixes' fix wave), the picture's colour D
  (sRGB, 0 to 1, through glass with the glass's hue only, undimmed: ruling R20), the radiance S the sky puts in the
  pixel and the glass's transmission T. After the unlit materials, as they are: where 0 < u + s < 1 (u the unlit coverage of the same pixel) the
  background is toned from (radiance − S) / (1 − u − s), the sky taken out first (it adds 10^4 and more, so left in it
  would tone a frame's edge pixels white: a halo); the pixel is then (1 − u − s) × the toned background + u × the unlit
  colour + s × D × 255. D goes in as it is, with no curve: the picture is an sRGB image already. Where u + s would pass 1
  the sky takes what the unlit surface leaves; a sky coverage that is NaN covers nothing. An image without the sky layers
  is toned exactly as renderer 0.2.0 toned it. `plugin/tools/compare.py`'s L̄ leaves out the same pixels as the
  automatic exposure (`tone.left_out`). **The physical variant**, shown to Suhayb beside the shipped one (page 2 of the
  fix wave's pages): D dimmed by the glass in linear light, srgb(T × lin(D)); `tone.GLASS_DIMS_THE_SKY = True` is the
  one line that ships it instead (an image without T is not dimmed). **Below the horizon** (renderer 0.7.0, §7) D is also
  dimmed by the image's `sky_paint_factor` f in linear light, srgb(f × lin(D)), after that variant's step, where the sky
  covers the pixel; with no factor, or f = 1, D is shown as it is.
- **The glow over the painted sky** (BL-001, AC-12-3, AC-11-4, [TH-55]; renderer 0.8.0; `tone.display`,
  `tone._add_the_glow`, `final.npz`'s `sky_glow`, §7 "The sky behind a lamp's glowing glass"). Behind a lamp's glowing glass
  the sky layers cover the glass's pixels with the picture's colour in the glass's hue, and the glow G is a layer of its own.
  G is white-balanced with the radiance (the same adaptation matrix), scaled by the exposure and **taken out of the exposed
  radiance at the pixels where G is above 0**, before the sky's take-out (so the background of a pixel the glass covers in
  part is toned without it); after the sky and the unlit pictures are put back it is **added back in display-linear light,
  toned by the same curve, clipped at 1**:

      c = 255 · srgb(min(1, lin(c / 255) + lin(curve(scale · M · G))))

  (M the white balance; without it, or for `filmic` and `linear`, M is 1 and the curve the image's own). So the glass is
  never darker than the painted sky alone, the glow still shows on it, and at G = 0 the pixel is 0.7.0's. Only the pixels
  where G is above 0 are touched, so an image whose G is 0 everywhere, or None, is toned byte for byte as before; a G that is
  NaN or infinite is no glow. On the GPU's `example7-pendant-day` (29 Nov) the toned glow-on shade is as bright as the glow-off one or brighter in 72.1 % of its
  pixels in all three channels, and its blue is brighter by a median 9 codes; §7 has the figures of the pixels that are darker.
- **The window view's own exposure** (EX2, decision D5 of 22 Nov 2026; renderer 0.11.0, Plan 9; `tone.view_factor`,
  `tone.display`, `engine.window_coverage`). By day the view through a window is exposed as a backdrop of its own, brighter
  than the room but never brighter than the room's exposure shows it. The glass of a door or window (the glTF material's
  `extras.sh3d.windowGlass`, §5) gets material id 4245 (`materials.WINDOW_GLASS_ID`; other glass keeps 4244, and every
  reader of the glass id counts both, `materials.GLASS_IDS`), so the `MATERIAL_ID` output the white point already reads
  also gives the window layer, with no film output of its own. Its coverage w is that layer closed by a true closing (a
  3 × 3 maximum, then a 3 × 3 minimum, so a preview's holes are filled and the pane does not grow) and then a 3 × 3 box
  mean (decision D6): 1 two pixels inside the pane, at most 3/9 on the frame's first pixel, 0 one pixel outside, so the
  view's exposure leaves no dark ring round the pane. In `display` for `auto`, after the sky take-out and the
  un-weighting and before the curve, the exposed radiance is multiplied by 1 − w + w f, with

      f = min(1, 2^N_d · L̄ / L_v)

  L̄ the room's meter reading the automatic exposure was given, L_v the log-average luminance of the view (the pixels with
  w ≥ 0.5 and a sky coverage below 0.5: the painted sky is not the view) and N_d `tone.windowViewStops` (1.25: the middle of
  the 1 to 1.5 stops a photographer of interiors gives the view, `config/settings-ledger.json` has the source). So a view
  brighter than the room's grey card by more than N_d stops lands N_d stops above it, a dimmer one is never brightened, and
  with no view pixel f = 1. The painted sky D seen through glass is dimmed with the view in linear light,
  srgb(f × lin(D)), after the paint factor, so it meets the view below it at one exposure (Plan 9 Task 11: on Example7 the
  line where they met was the view's exposure's). It is dimmed evenly wherever glass is in front of it and the sky covers
  at least half the pixel (`tone.EVEN_DIMMING_SKY_MIN` 0.5), whatever w is there (`tone.glass_in_front`: the sky covers the pixel and `sky_transmission` is below 1 − 10⁻³, or `sky_glow` is above
  0, or w is above 0; the same layers in a preview, a final and a re-tone): weighted by w, as Task 11 first did, the holes
  of the window layer and the sky seen through other glass (a lamp's) stayed bright, pane noise above its bar on three
  cases (Task 13's fix). On the pane's rim (the sky below half the pixel) it keeps Task 11's srgb((1 − w + w f) × lin(D)):
  dimmed by f there too, the frame's pixels beside the rim were left as isolated dots (19 on `bedroom-view2` at f 0.059;
  controller ruling of 12 Dec 2026). Painted sky with no glass in front (an open doorway) keeps the room's exposure, a known gap. A
  job whose sun is off records no window layer (`engine.window_mask_of`): the view's exposure is the daytime view's
  (D5), so a night image tones as before. The tone record gains `viewFactor` (f; null for an image
  without a window mask, or whose tonemap is not `auto`); `done.exposure` does not carry it. An image without
  `window_mask` (a scene with no window glass, every file of 0.10.x and before) is toned exactly as before.
- **The glass's reflection over the painted sky** (MT7; renderer 0.11.0, Plan 9; `sky_layers.sky_reflection`,
  `sky_layers.smooth_reflection`, `tone._add_the_reflection`). Where the camera sees the sky picture through glass, the
  painted sky (the bullet above it) would hide what the glass reflects of the room. The engine keeps it as R = max(raw film
  − S, 0) at the pixels the sky covers fully (s = 1), 0 elsewhere, both from the raw film (the denoised radiance less the
  raw S would be S's own noise, which reads as grain in every pane), smoothed by a guided filter (He, Sun and Tang 2010)
  over those pixels, within `sky_layers.REFLECTION_RADIUS_PX` 5 (11 × 11 pixels), its guide the image's luminance divided
  by the painted sky's (so the picture's own pattern is not stamped onto R), with eps = (`REFLECTION_EDGE_SHARE` 0.1 × the
  guide's median)²; both values were measured on the test fixture only (`docs/phase2-log.md`, Plan 9, "The reflection").
  `display` white-balances R with the radiance, exposes it with the room's scale (not the view's) and adds it **last**,
  after the painted sky and the glow, by the glow's formula with R for G. Only the pixels where R is above 0 are touched:
  an image without R tones byte for byte as before.
- **Filmic curve:** Narkowicz's fit of the ACES curve (2015), per channel,
  f(x) = clip(x (2.51 x + 0.03) / (x (2.43 x + 0.59) + 0.14), 0, 1), with negative values taken as 0. It rolls bright
  values off instead of clipping them: the 8-bit value reaches 255 only at x ≈ 6.4 after exposure (about 50 times
  `tone.key`, 0.1275), so a sunlit window keeps its gradations instead of a flat 255 (AC-31-1; the clip of `linear`
  reaches 255 at x = 1).
- **The product curve, the encode and the dither** (AC-31-4; Plan 3; `tone.py`). The order of `display` for `auto` is:
  white balance → exposure scale → the glow taken out (renderer 0.8.0) → sky take-out and background un-weighting → the
  window view's factor (0.11.0) → curve → unlit and sky pictures put back in display space → the glow added back (0.8.0) →
  the glass's reflection added (0.11.0) → dither and quantise. The curve is **PBR Neutral** (`tone.PRODUCT_CURVE`, Khronos' formula, a 4 %
  specular offset and a highlight compression, in float32 on the bright pixels only), then the sRGB encoding: 18 % grey
  reads 105 and +3 stops reads 248. Suhayb picked it over **AgX** on 23 Nov (7 pairs of crops, unlabelled, in random order,
  Neutral exposed to AgX's mid-grey: Neutral 5, AgX 0, can't tell 2). AgX stays in `tone.py` as the pages' comparison
  column (`curve="agx"`): the analytic recipe (inset matrix, log2 over −12.47393 to +4.026069, the 6th-order sigmoid,
  outset), whose output is already display-encoded (about γ 2.2) and is not encoded again; 18 % grey reads 127. The
  quantisation is **dithered once for every tonemap**: a fixed tile of triangular noise in (−1, +1) code, one value per
  pixel shared by its channels, tiled by position (byte-reproducible), scaled by 1 − the pictures' coverage (a pixel wholly a
  picture keeps its exact colour), none at exact black or clipped white (a pixel with every channel at or above 255 − 0.001
  codes is clipped white: float32 sRGB of 1.0 × 255 is 254.99998); `tone.DITHER` False gives plain rounding.
- **`final.npz` since 0.4.0** adds three optional entries: `white_point` (W, (3,) float32, luminance 1, unadapted),
  `metered_luminance` (the meter's reading, a 0-d float64) and `tone_record` (a JSON dict in a 0-d unicode array: the
  curve, `key`, `adaptation`, `referenceLuminance`, `whiteBalanceDegree`, `meteredLuminance`, `meter` “incident” or
  “reflected”, `whitePoint`, `autoEV` and `exposureEV` the job was toned with), so a re-tone, the look pages and a later
  curve change can reproduce a job's look. `done.exposure` carries `whitePoint` and `meter` (`docs/protocol-v1.md` §3.4). A
  renderer 0.4.0 run with `--measure` (tools only: `compare.py` passes it) also writes `measure.npz` beside it: the raw
  film's `direct`, `albedo` and `emission` and, since renderer 0.5.0, `indirect` (`INDIRECT_DIFFUSE`), (height, width, 3)
  float32, uncompressed, never on the protocol path: what a tool needs to measure W_d and W_t again; since renderer 0.10.0
  also `glass` (height, width, float32: 1 where the pixel shows glass, the `MATERIAL_ID` output equal to id 4244, closed with a 3 × 3 maximum; 0 elsewhere) when the scene has
  window glass. A tool reads a file without `glass` (every run before 0.10.0) exactly as before: no pixel is masked.
- **`final.npz` since 0.7.0** adds one optional entry beside those: `sky_paint_factor` (a 0-d float64), the factor the painted
  sky is dimmed by in linear light where the windows show it: t(e) below the horizon, 1 above it (§7). The engine writes it
  for every image with sky layers, so a day job with a sky picture has it; it is absent for a night job, a day job with no sky
  picture and every file of 0.6.0 and before, which load it as None and re-tone as before (the picture as it is). The tone
  record gains `skyPaintFactor` (the same number; null for an image without one). `LinearImage.load` reads the entry as
  None when absent, and the field is the dataclass's last, so a caller that passes the fields in order still works.
- **`final.npz` since 0.8.0** adds one optional entry beside those: `sky_glow` ((height, width, 3) float32, top row first), the
  glow G of a lamp's glowing glass (and of any glow seen through it) where the painted sky is seen behind it, 0 elsewhere (§7;
  the glow's composite is the bullet above). A day job with a sky picture whose scene has glowing stop-glass
  (`SceneStats.sky_behind_glass`) writes it, the previews carry it in memory, and it is absent for every other job and every
  file of 0.7.0 and before, which load it as None and re-tone byte for byte as before (digests taken with 0.7.0's code,
  `test_tone.py`) as far as the layers go (the re-tone uses the installed `tone.referenceLuminance`, so the reference
  change of renderer 0.11.2 shifts an older file's re-tone by about 0.07 EV darker); a re-tone (Brightness moved) shows the glow as the job did. `LinearImage.load` reads the entry as None when
  absent, and the field is the dataclass's last, after `sky_paint_factor`.
- **`final.npz` since 0.11.0** adds two optional entries beside those: `window_mask` ((height, width) float32, 0 to 1, the
  window coverage w of the bullet on the view's exposure; written by a job whose scene draws window glass, whose sun is on
  and whose tonemap is `auto`) and `sky_reflection` ((height, width, 3) float32, R of the bullet on the reflection; written by a job with sky
  layers). Both are absent in every other file, and in every file of 0.10.x and before, which load them as None and re-tone
  as before; a re-tone (Brightness moved) gives the view and the reflection as the job did. `LinearImage.load` reads them as
  None when absent, and they are the dataclass's last fields, after `sky_glow`.
- **A Spherical job's final image is denoised with its left and right edges wrapped** (AC-16-2; renderer 0.8.0; Plan 7
  Task 6, spec §6.3; `engine.wrapped_denoise`, `RenderJob._write_final`, `render.panoramaDenoisePad_px` 16 in
  `config/tunables.json`; spike D6, chosen by Suhayb on 29 Nov 2026). LuxCore's OIDN runs inside the film's pipeline, which
  treats the film's edges as an image's: a panorama's left and right edges, which meet on the sphere, come out 3.8 times as
  far apart as neighbouring columns (the seam ratio: the mean luminance |column 0 − column W − 1| over the mean |column c −
  column c + 1| of the interior; 1024 × 512, 16 samples, GPU 3.80, CPU 3.85), a visible seam in a 360° viewer.
  - **The recipe.** The padded (W + 2p) × H film is the film of a one-sample PATHCPU session of a stub scene (a one-triangle
    mesh, camera `environment`) with a black `constantinfinite` light in each of the job film's radiance groups
    (`GetRadianceGroupCount()`: 1 for an ordinary job, 4 with glowing glass before a window by day), so that it carries every
    group; it is `Clear()`ed and filled by three `Film.AddFilm` calls (the job film's last p columns to the left, all of it in
    the middle, its first p columns to the right), the LINEAR pipeline (guided OIDN at `render.denoiseSharpness`) runs on it
    once, and the crop back to W columns is the radiance. p is `render.panoramaDenoisePad_px` (16; a pad over the width is the
    width, 0 adds no columns). The stub session is CPU whatever the job's device, and is stopped and dropped before the
    function returns. A stand-alone `pyluxcore.Film` would keep one radiance group of three (`film.radiancegorup.count` is a
    statistics name, not a property): the session's film carries every group exactly (centre and both pads equal the job
    film's).
  - **When and what.** In `_write_final`, for a denoised job (lit, not stopped) whose rendered lens is Spherical; every other
    job as before. **`final.exr` stays LuxCore's own, unwrapped, denoise** (the LINEAR output, saved first:
    `Film.UpdateOutputFloat` refuses RGB_IMAGEPIPELINE, so nothing can put the crop into the EXR), and **`final.npz` and
    `final.png` are the wrapped one**: a denoised panorama has two OIDN runs (`done.times.denoise_s` counts both), and its
    `final.npz` is not the pixels of its `final.exr`. The sky layers' rebase takes the wrapped radiance.
  - **Fail-soft.** LuxCore's own denoised radiance is in hand before the wrap runs, so a wrap that fails (out of memory, the
    stub session raising, or not finishing its sample in 5 s) does not end the job: `final.npz` and `final.png` keep LuxCore's
    own denoise, the job ends `done` and one note says why (`engine.PANORAMA_WRAP_NOTE`, `panorama edges not wrapped: <the
    exception's type and message, cut to 120 characters>`; protocol v1 §3.4).
  - **Figures** (spike section 5, 1024 × 512, 16 samples, three radiance groups; wrap time is one OIDN run on 1056 to 1152
    columns): seam ratio at p 16 / 32 / 64: GPU 0.60 / 0.34 / 0.41 and CPU 0.90 / 0.58 / 0.44, against 3.80 and 3.85 for
    LuxCore's own; 0.84 / 0.86 / 0.97 s on the GPU (1.0 to 1.1 s on the CPU) for a wrap. p 16 was taken. **In the comparison run**
    (29 Nov, `example7-panorama`, 1024 × 512, Standard, the GPU): the seam ratio is **0.295** on `final.npz`'s linear radiance (0.279 on the toned 8-bit
    image: the seam's mean difference 6.2 against 21.1 for the interior's, whose 95th percentile is 62.8), the plan's bar at most 1.0; the pane noise
    1.075 (SunFlow's 0.934), reported and not barred. Suhayb passed the panorama on 30 Nov, in the viewer with the saved PNG and JPEG (both 1024 × 512 and
    tagged).
- **The comparison cases** (`ComparisonCases`): the cases of the look fixes plus, since Plan 3, **`example7-low-sun`** (a
  clone of Example7 at the time its sun first drops to 15° after noon on the camera's date: LuxCore's sun is r/g 1.86
  there) and **`example7-dusk`** (4°, with the ceiling light on: mixed light), eleven with `rent-A9`. They test the white
  balance where it is riskiest, cancelling golden-hour warmth and mixed light. Since Plan 4 three **lamp cases** follow, each
  a camera aimed at lamps (`lamp_views.py`): `example7-lamps-night`, `example7-lamps-day` and `alps-hotel-lamps-night`, so
  14 cases with `rent-A9`; Plan 6 added `example7-twilight` (15) and **Plan 7 three more, after `alps-hotel-lamps-night`: `example7-pendant-day`
  (Example7's kitchen from (6.0, −4.6, 1.75) m looking at (6.87, −2.08, 1.9) m, 45°, by day: a lamp case, also rendered with the glow off, and a day case by its
  sun though not in `compare.DAY_CASES`), `example7-dof` (the Depth of field lens, the dining area view of §6) and `example7-panorama` (the observer camera's
  position and yaw with the Spherical lens, pitch 0, 1024 × 512): eighteen cases with `rent-A9`** (`docs/decisions.md`, 29 Nov). A lens case has a note in
  place of the box figures (the window, sky, wall and wall boxes are Example7's 1024 × 768 pixels). `modern-flat-lamps-night` is left out of `ComparisonCases.all()` (only its view
  `MODERN_FLAT_LAMPS` stays defined): SunFlow was stopped three times by its time caps (7,200 s, 10,800 s and 36,000 s,
  24 to 25 Nov) without finishing its reference, each time on its last 64 × 64 tile (one core). Each case also has a
  YafaRay reference (`yafaray.png`, `case.json` `yafarayPng`; `yafarayNote` when it cannot render).
- **The look checks** (UC-41, AC-41-3; `compare.py --summary`, bars in `checks` of `config/tunables.json`): the bands
  (b) `nightOverDayMin`/`Max` 0.35/0.70 and (c) `windowClipMax` 0.01 (band (a) is removed: the summary prints the ratio to
  SunFlow for information only), `blackPercentileMin`/`Max` 2/25 (TM5), `flatWhiteMax` 0.001 (TM6), `dayCardStopsMax`
  0.75 (EX1), `whiteWallMin`/`Max` 180/225, `neutralChromaSlack` 0.10 with (1 − D) (CW1), `hueDriftMax_deg` 40 (a unit
  test), `whitePointPreviewFinalDeltaUvMax` 0.003 and `neutralWhiteDeltaUvMax` 0.005 (unit tests); `docs/decisions.md`
  (22 Nov, the look checks' conventions) says how each is measured, `docs/requirements/review.md` §8 proposes them as
  TH-40 to TH-49 with their measured values.
- **Where the values live:** `key`, `adaptation`, `referenceLuminance`, `luminanceFloor`, `whiteBalanceDegree`, `albedoFloor`, `directLightFloor` and `meterMinShare` are `tone` in
  `config/tunables.json` and nowhere else. **Plan 3 (23 Nov 2026): the incident meter, white balance and AgX.**
  L̄ is now the incident reading in grey-card units (`white_point.meter`: 0.18 × the log-average of Y(white-balanced
  radiance) / Y(albedo) over the light mask; the reflected L̄ of the white-balanced image only when nothing could be
  metered, and for files before 0.4.0), `key` **0.18** (photographic middle grey: AgX reads it at code 127, PBR Neutral, the product curve, at 105),
  `referenceLuminance` **159.71** (**124.09** since renderer 0.9.0: the same method re-measured on 7 Dec 2026 on the
  settings review's new base, the cap and the dropped defaults, in the run `...\compare\20261207-123746-settings-interaction`:
  Example7 213.646, Modern Flat 13.942, Tiny Flat 34.541, Alps Hotel 1858.829; **163.38** since renderer 0.11.2: the same
  method on the cited sun turbidity 2.8, 13 Dec 2026, run `...\compare\20261213-014232-turbidity`: Example7 290.607,
  Modern Flat 14.664, Tiny Flat 36.158, Alps Hotel 2176.166; `docs/decisions.md`), the median incident
  reading of the four golden day homes in the run
  `...\compare\20261123-005036` (Example7 276.421, Modern Flat 16.286, Tiny Flat 43.001, Alps Hotel 1877.810; none
  metered reflected), and `adaptation` **0.816** under PBR Neutral, the product curve since Suhayb's curve round
  (23 Nov 2026: PBR Neutral 5 pairs, AgX 0, can't tell 2; 0.763 was derived first under AgX). Band (a) is gone (spec §5.3); bands (b) 35–70 % and (c) ≤ 1 % are
  `checks.nightOverDayMin`/`Max` and `checks.windowClipMax`. Re-toning the run's `final.npz` offline for `adaptation`
  0 to 1 in steps of 0.001 found **no value meeting (b) for all three night pairs**, under either curve: under AgX
  Example7's night needs ≥ 0.767 and Modern Flat's ≤ 0.758 (best 0.763: 34.3 % and 70.7 %); under PBR Neutral ≥ 0.821
  and ≤ 0.808, and 0.816 has the largest smallest margin: Example7 at night **33.7 %**, Modern Flat at night
  **71.3 %**, with its ceiling light off **43.7 %**; (c) at most 0.12 %. Suhayb kept the band and accepted both misses
  each time (23 Nov 2026, `docs/decisions.md`). `key` cancels in these ratios, so it could not help. **Set again
  by the look fixes' fix wave (21 Nov 2026)**, after the sky
  composite kept the coverage apart from the glass's transmission (§7: clean, undimmed panes) and shiny pieces kept
  their colour (§5): `key` **0.1275** (unchanged), `adaptation` **0.82**, `referenceLuminance` **208.13**,
  `luminanceFloor` 0.0001. With Task 6's values the fixes' run (`...\compare\20261121-041404`) gave (a) **1.109** (Tiny
  Flat, the median, 1.085 → 1.109) and Example7's night pair **34.8 %**, both out. The same procedure (offline re-tones
  of that run's `final.npz`; L_ref the golden median L̄ with the sky left out: Example7 294.295, Modern Flat 38.282, Tiny
  Flat 121.964, Alps Hotel 5422.044, median 208.130): no point of a coarse grid (`key` 0.10–0.16 step 0.005,
  `adaptation` 0.78–0.92 step 0.005) meets every band; a fine grid (steps 0.0005 and 0.001) has two, `key` 0.1275 or
  0.127 with `adaptation` 0.82, margins 0.06 and 0.02 points. The final run with the renderer reinstalled at these
  values (`...\compare\20261121-043024`; the toned `final.npz` equals `final.png` pixel for pixel in all nine cases):
  (a) **1.099** (Example7 1.774, Modern Flat 0.410, Tiny Flat 1.099, Alps Hotel 0.631, Modern Flat with the ceiling light
  off 1.481; rent-A9 0.185, left out); (b) **35.15 %** (Example7), **69.91 %** (Modern Flat), **35.29 %** (the
  ceiling-off pair); (c) **0 %** and **0 %**; the visible-sky check **1.234** (Example7) and **1.292** (Tiny Flat); the
  night sky over the lamp-lit wall 0.616; the golden median L̄ 208.132; the pane noise (below) 0.19 and 0.07. (a) and
  (b) are on a knife edge again (0.1 points of margin in (a), 0.09 in (b)). **The second round** (R22, the day clamp
  90000; final run `...\compare\20261121-122319`, the same tone values, the toned `final.npz` again equal to
  `final.png` in all nine): (a) **1.096** (Example7 1.772, Modern Flat 0.410, Tiny Flat 1.096, Alps Hotel 0.631, Modern
  Flat with the ceiling light off 1.481), (b) **35.20 %, 69.89 %, 35.27 %**, (c) 0 % and 0 %, the visible-sky check
  1.235 and 1.292, the pane noise 0.19 and 0.07: in band, so the tone values stay; the golden median L̄ moved to 206.780
  (Example7 293.062, Modern Flat 38.274, Tiny Flat 120.498, Alps Hotel 5432.204), 0.65 % under `referenceLuminance`, an
  exposure difference of 0.002 EV. **Task 6's values (21 Nov 2026)**, set on the final
  packages (the sky at its own colour, §7; the ceiling light as SunFlow's sphere at `kCeilingFactor` 0.04101, §8; shiny
  materials' specular layer, §5; the day clamp 80000, next item): `key` 0.1275, `adaptation` 0.818,
  `referenceLuminance` 196.151, `luminanceFloor` 0.0001 (unchanged); Plan 2 had 0.105, 0.85 and 191.402.
  `referenceLuminance` is the median L̄ (`tone.log_average_luminance` over the pixels the automatic exposure keeps,
  the sky left out) of the four golden day homes rendered at the day clamp 80000: Example7 282.836, Modern Flat
  37.648, Tiny Flat 109.467, Alps Hotel 5420.312 (`clean_check.py`, `...\compare\clean-dayclamp80k-20261121-020250`;
  the final run `...\compare\20261121-021058` measured 282.842, 37.604, 109.459 and 5420.122: median 196.150).
  On the nine comparison cases, Task 6's final run, measured as the last item of this section says:
  (a) the day homes' GPU over SunFlow mean display luminance has median **1.085** (rule 0.9–1.1; Example7 1.726,
  Modern Flat 0.412, Tiny Flat 1.085, Alps Hotel 0.639, Modern Flat with the ceiling light off 1.488; rent-A9, a night
  image, 0.186, left out);
  (b) each night home's mean display luminance is **35.9 %** (Example7), **69.9 %** (Modern Flat) and **35.1 %**
  (Modern Flat with the ceiling light off, over its day with the ceiling light off) of its day render's (rule
  35–70 %);
  (c) the pixels with a channel at 255 inside the window boxes: **0 %** for Tiny Flat and for Example7 (Plan 2 missed
  with Tiny Flat's 1.026 %: its window now shows the sky picture's colour). The visible-sky check (recorded, not
  enforced): 0.495 (Tiny Flat) and 0.864 (Example7), against Plan 2's 3.54 and 2.89. Behind these windows' glass the
  sky mask was then the glass's mark, about 0.6 (0.60–0.65 in Tiny Flat's sky box, 0.59–0.79 in Example7's; the
  same on the WSL CPU as on the Windows GPU), not 1, so the picture's colour was blended in at that weight, over the
  glass's undenoised reflection: the dull, grainy panes the fix wave mended (§7).
  **(b) holds on a knife edge.** The third pair came with the look fixes (design §6.4): Modern Flat's night with its
  ceiling light is about 2.0 times as bright on screen as without it at every tone setting near the bands, and 70 / 35
  is 2.0, so the two nights can only sit at the band's two ends. The search re-toned each job's `final.npz` offline
  (`tone.display`), as Plan 2's did. On the packages rendered with Plan 2's day clamp (`...\compare\20261121-013738`,
  golden median L̄ 178.867) Plan 2's values give (a) 0.908 and (b) 42.5 %, **76.2 %** (the sphere at the full
  `kCeilingFactor`) and 40.2 %, and no `key` (0.08–0.15) and `adaptation` (0.70–0.95, down to steps of 0.0025 and
  0.001) meets (b) on all three pairs: the closest, 0.1275 and 0.814, misses by 0.1 points (35.0 % and 70.1 %). With
  the day images at the new day clamp, which keeps more daylight (golden median L̄ 196.151), one point of the fine grid
  (`key` in steps of 0.0025, `adaptation` in steps of 0.001) meets every band: 0.1275 and 0.818, set. Its margins are
  0.07 to 0.9 points in (b) and 0.015 in (a); renders of the same packages repeat to about 0.03 points (the search's
  day renders against the final run's), so the final run keeps them, but any change to the packages or the renderer
  will move (b) out at one end or the other; rounder values (`key` 0.125, `adaptation` 0.815 or 0.82) miss by 0.2
  points. Plan 2's values and how they were found (20 Nov 2026, with the sky gain kept physical (§7) and
  `kCeilingFactor` 0.0281 (§8)): `key` 0.105, `adaptation` 0.85, `referenceLuminance` 191.402; before them 0.18, 0.8
  and 241.581. Plan 2's `referenceLuminance` was the
  median L̄ (`tone.log_average_luminance`, in
  LuxCore's radiance units) of the four golden day homes rendered with the final lights and sky (`sky.textureGain`
  24281, `kCeilingFactor` 0.0281) by `plugin/tools/compare.py`, run `%LOCALAPPDATA%\Sunroom\compare\20261120-134921`:
  Example7 278.647, Modern Flat 30.121, Tiny Flat 104.156, Alps Hotel 4615.628 (the final run
  `...\compare\20261120-135605` measured 278.655, 30.103, 104.173 and 4615.628: median 191.414); the Phase 1
  baseline (`...\compare\20261120-021630`) gave 241.581.
  On the comparison cases of `ComparisonCases`, Plan 2's final run, measured as the last item of this section says:
  (a) the day homes' GPU over SunFlow mean display luminance has median 0.916 (rule 0.9–1.1; Example7 1.522, Modern
  Flat 0.365, Tiny Flat 0.916, Alps Hotel 0.488, Modern Flat with the ceiling light off 1.365; rent-A9, whose own
  camera time is 23:00, is a night image and left out: 0.194);
  (b) each night home's mean display luminance is 42.8 % (Example7) and 50.7 % (Modern Flat) of its day render's
  (rule 35–70 %; 41.2 % and 49.6 % with the night clamp of the final fix wave, run `20261120-165039`);
  (c) **missed**: the pixels with a channel at 255 inside the window boxes are 1.026 % of the image for Tiny Flat
  (rule: at most 1 %) and 0 % for Example7. They are Tiny Flat's sky through its window, about 1 % of the image and
  flat white at every setting that keeps (a) and (b) (1.024–1.033 %); the sky gain stays physical (§7), so (c) is the
  closest the tone values get without breaking (a) or (b). The plan's visible-sky check (the sky through the windows
  within 0.7–1.4 times SunFlow's display luminance there; recorded, not enforced, §7) gives 2.89 (Example7) and 3.54
  (Tiny Flat) with these values.
  Plan 2's search, re-toning each job's `final.npz` offline (`tone.display`) at the final lights and sky: `adaptation` 0.8
  now fails (b) (Example7's night at 28–35 % of its day: its sky at night is dimmer than before and Modern Flat's
  ceiling light weaker), 0.75 too (19–24 %), 0.95 breaks (b) the other way (76–81 %); at 0.825–0.9 `key`
  0.105–0.12 keeps (a) and (b) and (c) stays at 1.024–1.033 %. The literal minimum of (c), 1.0239 % at 0.825 and
  0.105, sits on the bounds of (a) (0.9025) and (b) (35.6 %); 0.85 and 0.105 gives up 0.002 points of (c) for margins
  ((a) 0.916, (b) 43 % and 51 %). The
  package carries `tonemap` and the `exposure_EV` the job starts with (−20 to 20, the schema's range; GPU Photo's
  brightness from Phase 2 Plan 2 Task 4); the protocol's `tone` message changes the exposure of a running or finished
  job. The re-tone bar is TH-35 (proposed: 2 s at 1024 × 768), `checks.retoneMax_s`.
- **Fireflies** (UC-20, design §6.5; LuxCore's side, before any toning): the renderer sets LuxCore's variance clamp,
  `path.clamping.variance.maxvalue`, in LuxCore's radiance units, from `render` in `config/tunables.json`:
  `radianceClamp` (**90000** since the fix wave's second round; 80000 from look fixes Task 6; 24158.1 in Plan 2) when
  the package's `environment.sun.enabled` is
  true, `radianceClampNight` (**90000** since renderer 0.9.0, the day clamp: 1600 before, BL-135) when it is false; 0 is off (`engine.radiance_clamp`). It limits each sample, not a light: lamps keep their power. A clamp
  chosen on day scenes sits at sun and sky radiance, hundreds of times above a lamp-lit night's fireflies (luminance 5
  to 41 in the night renders), which the night's automatic exposure then brightens; the sun flag tells the two light
  scales apart, so a lamp-lit scene with the sun on keeps the day clamp.
  **The day value is chosen by the light it takes** (look fixes Task 6, design §6.2): the smallest clamp that takes at
  most `checks.dayClampLightLossMax` (0.02) of the light out of every day case (`example7`, `modern-flat`,
  `modern-flat-ceiling-off`, `tiny-flat-35m2`, `alps-hotel`, the final packages) against an unclamped render:
  `clean_check.py`'s `lightLoss`, 1 − mean Y / mean Y unclamped of `final.npz`, the pixels where the camera sees the
  sky picture (`sky_mask` ≥ 0.5) left out (leaving out all sky-touched pixels, or the window boxes instead, moves
  Example7's figure by 0.04 points). Plan 2's 24158.1, chosen before the sky picture lit rooms (its gain 24281 puts
  the sky's light at that level), took **18.4 %** of Example7's light and **17.6 %** of Alps Hotel's (Tiny Flat 4.5 %,
  Modern Flat 2.1 % and 2.2 %). Light taken (Standard, Windows GPU, one render each; speckles, Plan 2's metric, in
  brackets; unclamped: Example7 17, Modern Flat 22, Modern Flat ceiling off 25, Tiny Flat 9, Alps Hotel 0):

  | Clamp | Example7 | Modern Flat | MF ceiling off | Tiny Flat | Alps Hotel |
  | ---: | ---: | ---: | ---: | ---: | ---: |
  | 24158.1 | 18.40 % (0) | 2.07 % (0) | 2.19 % (0) | 4.47 % (0) | 17.64 % (0) |
  | 50000 | 4.16 % (0) | 0.67 % (1) | 0.71 % (1) | 0.96 % (0) | 3.47 % (0) |
  | 60000 | 2.81 % (0) | | | | 2.34 % (0) |
  | 70000 | 2.23 % (0) | | | | 1.59 % (0) |
  | **80000** | **1.87 %** (0) | **0.23 %** (4) | **0.16 %** (4) | **0.26 %** (0) | **1.06 %** (0) |
  | 90000 | 1.70 % (0) | | | | 0.69 % (0) |
  | 100000 | 1.58 % (0) | 0.11 % (5) | 0.08 % (5) | 0.20 % (1) | 0.43 % (0) |
  | 200000 | 1.11 % (0) | −0.02 % (15) | −0.06 % (19) | −0.02 % (3) | 0.02 % (0) |
  | 400000 | 0.71 % (3) | −0.05 % (20) | −0.05 % (26) | −0.01 % (8) | 0.02 % (0) |
  | 800000 | 0.50 % (5) | −0.01 % (21) | −0.02 % (25) | −0.04 % (11) | 0.01 % (0) |

  (Folders `...\compare\clean-dayclamp-20261121-014823`, `clean-dayclamp2-20261121-015914` (60000–100000) and
  `clean-dayclamp80k-20261121-020250` (80000 again, with its own unclamped render); 80000 and 100000 repeat to 0.01
  points.) **No clamp keeps the light and every firefly:** at 50000 and above, where the light stays, speckles come back
  on Modern Flat, and the grain (next item) is above Plan 2's clamp's on four of the five homes (at 80000: Modern Flat
  1.96e-3 against 6.72e-4, with the ceiling light off 2.07e-3 against 1.62e-3, Tiny Flat 2.9e-4 against 6.3e-5,
  Example7 1.9e-5 against 1.2e-5; Alps Hotel 0). By design §6.2 the light limit wins: **80000**, the smallest
  candidate that keeps every day case within 2 % (70000 takes 2.23 % of Example7's). Speckles at 80000: 4 on both
  Modern Flat cases, 0 on the other three, as rendered with Plan 2's tone values; 5, 4 and 1 (Tiny Flat) when the same
  renders are toned with the values set; in the final run 5 (Modern Flat), 4 (with the ceiling light off) and 0 on the
  other three (TH-36's proposed bar is 5). **After the fix wave** (its final packages; `clean_check.py`,
  `...\compare\clean-fwdayclamp-20261121-043430` and `clean-fwe7clamp-20261121-043819`) 80000 takes **2.22 % and 2.13
  %** of Example7's light (two runs), over `checks.dayClampLightLossMax`: its shiny pieces now keep their colour (§5,
  R21) and the room holds 4.1 % more light unclamped (mean 944.6 → 983.3 over the same pixels), so the clamp takes more
  (the sky left out the old way, mark ≥ 0.5, gives 2.20 %: not the cause). Modern Flat 0.24 %, with the ceiling light
  off 0.22 %, Tiny Flat 0.68 %, Alps Hotel 1.06 %. 90000 takes 1.94 % of Example7's and 100000 1.69 %. Speckles at
  80000 in those runs: 0, 5, 5, 0, 0; `gridPeak` 0.00012 to 0.00171 (`checks.gridPeakMax` 0.0074). **The fix wave's
  second round** (R22: shiny pieces keep their hue, a light one dimmer) and Suhayb's rule for it (80000 if every day case
  is within 2 %, else 90000): 80000 took **2.15 %** of Example7's light (`...\compare\clean-r2dayclamp-20261121-121003`),
  so `radianceClamp` is **90000**: Example7 **1.90 % and 1.91 %** (two runs, the second
  `clean-r2clamp90k-20261121-121547`), Modern Flat 0.23 % and 0.34 %, with the ceiling light off 0.22 % and 0.04 %,
  Tiny Flat 0.39 % and 0.34 %, Alps Hotel 0.70 % and 0.68 %; speckles at 90000 0, 5, 6, 0, 0; `gridPeak` at most
  0.00172.
  **The night value** comes from `render-core/tools/clean_check.py` and Plan 2's rule (the largest value that leaves at
  most a tenth of the unclamped speckles while the brightest 1 % of the linear image loses under 10 % of its mean; the
  day value of Plan 2 Task 5, 24158.1, came from the same rule on Modern Flat and Example7 by day), on the golden night
  renders, `example7-night`,
  `modern-flat-night` and `rent-A9` (Plan 2's final fix wave). No night value met the rule on all three: on
  `example7-night` and `rent-A9` the brightest 1 % (lamps seen directly) loses more than 10 % at every value that
  takes speckles away, so the night value is the one that meets it on the most homes (`modern-flat-night`, from about
  1400 to 3000) with the fewest speckles (`docs/phase2-log.md`, Plan 2, “Clean images”).
- **Night grain** (UC-20, design §6.1; Phase 2 look fixes Task 2, as built): a lamp-lit wall shows fine white dots that
  the day homes do not. They are counted by `grain` (`render-core/tools/clean_check.py`, `ImageMetrics.grain` in the
  plugin: the share of the pixels in flat 16 × 16 tiles that are at least 32 levels above their 3 × 3 box mean); the
  bar is `checks.nightGrainOverDayMax` (1.0): the largest grain of the night homes (those whose package has the sun
  off: `example7-night`, `modern-flat-night`, `modern-flat-night-ceiling-off` since Task 6, `rent-A9`) at most 1.0
  times the largest of the day homes (the five day cases), in one run with one set of renderer settings. What the renderer does: a package whose `environment.sun.enabled` is false takes
  `render.nightSampleFactor` times the preset's samples and time halt (`engine.night_halts`; 1 is off, 2 the most the
  design allows; **1** since renderer 0.9.0 (BL-135: Suhayb dropped it, 7 Dec 2026), so a night render takes the preset's own halts; it was **2.0**, so
  Standard's 64 samples and 120 s were 128 samples and 240 s at night; the sun on: the preset's own). **LuxCore's light strategy stays its default, `LOG_POWER`**: `render.dlsCache.*` and any
  `lightstrategy.*` setting do not exist. Its direct-light sampling cache (`lightstrategy.type` `DLS_CACHE`) was tried
  first and dropped: at its defaults it builds without bound (the fixture room on the CPU: 111 s and 21.7 GB; a bounded
  `lightstrategy.maxsamplescount` 100 builds in 1 s there; on the Windows GPU a package passed 9.7 GB in 38 s and was
  killed), and with `maxsamplescount` 500 or 5000 it delays the scene start by 4 or 10 s (`example7-night`) and 29 or
  66 s (`modern-flat-night`) and makes the grain worse (`example7-night` 2.81e-3 to 3.47e-3 and 3.91e-3,
  `modern-flat-night` 2.49e-3 to 4.03e-3 and 4.38e-3). `POWER` (grain 2.75e-3 and 1.59e-3 on the two) and `UNIFORM`
  (2.90e-3 and 4.44e-3) did not meet the bar either.
  Measured at Standard on the final Plan 2 run's packages (`...\compare\20261120-165039`), Windows GPU, one run each
  with `clean_check.py` (the folders kept: `...\compare\clean-baseline64-20261120-213122`, the Plan 2 settings, 64
  samples at night too, and `...\compare\clean-nightx2final-20261120-212213`, the renderer's own settings as built).
  Grain, night over day: Plan 2's settings **1.52** (`example7-night` 2.810e-3, `modern-flat-night` 2.714e-3,
  `rent-A9` 2.8e-5, over the day maximum 1.846e-3, Modern Flat); 1.5 times the samples 1.51 and 2.0 times 1.14 in an
  earlier sweep (batch.haltspp 96 and 128 by `--sampler`, 2.048e-3 at 2.0); as built, 2.0 times by `night_halts`
  **1.05**: `example7-night` 1.936e-3, `modern-flat-night` 2.67e-4 (his no-go; now far under Modern Flat's 1.841e-3),
  `rent-A9` 3e-6, over the day maximum 1.841e-3. **Missed:** `example7-night` stays above the bar at the largest
  factor the design allows; its grain figure moves 5 to 10 % between runs (1.14 and 1.05 are the same setting), so the
  miss is about that size. Its speckles fall from 386 to 252, the other two night homes have none. Per design §6.1 the
  work stops there: no other grain fix and no despeckle pass on the image (it removes real glints); the figure goes to
  Suhayb with the checklist. The day homes' grain and time are unchanged (Modern Flat 1.846e-3 and 1.841e-3 across the
  two runs). Render time at 2.0: 18.8 s, 24.9 s and 23.8 s (`example7-night`, `modern-flat-night`, `rent-A9`) against
  9.8 s, 12.7 s and 12.9 s with 64 samples in the same session (1.85 to 1.95 times: inside the design's 2 times, with
  little room) and 9.9 s, 13.1 s and 13.2 s in Plan 2's run.
  **On the final packages** (look fixes Task 6, final run `...\compare\20261121-021058`: the day clamp 80000 and the
  tone values above; grain is measured on the image as shown, so both move it): night over day **1.0085, missed by
  under 1 %**: `modern-flat-night-ceiling-off` 2.197e-3, `example7-night` 1.877e-3, `modern-flat-night` 3.0e-5 (its
  ceiling light lights the walls), `rent-A9` 0, over the day maximum 2.179e-3 (Modern Flat with the ceiling light
  off; Modern Flat 1.858e-3, Tiny Flat 2.30e-4, Example7 3.2e-5, Alps Hotel 0). The same packages with Plan 2's day
  clamp and tone values (`...\compare\20261121-013738`) gave 1.67 (night maximum 2.151e-3, the same night; day
  maximum 1.285e-3): the figure came down because the day clamp 80000 leaves more grain in the day images, not because
  the nights got cleaner; renders of other copies of the same packages gave 0.997. The new pair's night, lamps only, is
  the grainiest. `render.nightSampleFactor` was at the design's 2.0 cap (ruling R17): recorded for Suhayb, nothing
  changed (it ships at 1 since renderer 0.9.0). Render time at Standard in that run: by day 5.7 s (Alps Hotel) to 10.7 s; at night 18.9 s
  (`example7-night`), 20.4 s (`modern-flat-night`), 20.3 s (`modern-flat-night-ceiling-off`) and 20.9 s (`rent-A9`).
  **After the fix wave's second round** (final run `...\compare\20261121-122319`, day clamp 90000): night over day
  **1.119**, `modern-flat-night-ceiling-off` 2.318e-3 over the day maximum 2.072e-3 (`example7-night` 1.866e-3,
  196 speckles; `modern-flat-night` 2.9e-5, `rent-A9` 0); night render time 19.4, 21.7, 21.7 and 22.9 s (1.66 to 1.96
  times Plan 2's). **After its first round** (final run `...\compare\20261121-043024`): night over day **1.087**,
  `modern-flat-night-ceiling-off` 2.284e-3, `example7-night` 2.045e-3, `modern-flat-night` 3.5e-5, `rent-A9` 0, over
  the day maximum 2.102e-3 (Modern Flat with the ceiling light off): the run-to-run spread (5 to 13 %); nothing in the
  fixes touches the nights' grain. Speckles: `example7-night` 190, the other nights 0. Render time: by day 5.8 to 12.1 s,
  at night 19.0, 20.4, 20.5 and 20.9 s.
  **The grain and speckle figures of this bullet, and of the runs before Plan 5, include the raw blend:** until renderer
  0.6.0 the denoised image held 10 % of the raw film (§9, `render.denoiseSharpness`), so each firefly came back at a tenth
  of its strength; they are not comparable with figures from 0.6.0 on.
- **How the tone, sky and night figures are measured** (Task 11; `plugin/tools/compare.py --summary RUN [--no-sky
  FOLDER]` recomputes them, reading only; the regions are `LOOK_BOXES` in `compare.py`, the case lists `DAY_CASES`,
  `GOLDEN_DAY_CASES`, `NIGHT_PAIRS` and `NIGHT_SKY_CASE` beside it):
  - Images: 1024 × 768, the pinhole image of every comparison case; a box is (x0, y0, x1, y1) in pixels from the
    image's top left corner, x1 and y1 left out, chosen by looking at both engines' images.
  - The GPU image is the job's `final.npz` toned with `config/tunables.json` (`tone.display`, exposure offset 0): the
    renderer's own `final.png` when it runs with those values (identical, pixel for pixel, in all eight cases of Plan
    2's final run and all nine of the look fixes' final run). SunFlow's is its PNG.
  - Mean display luminance: the mean over the pixels (all, or a box's) of 0.2126 lin(R) + 0.7152 lin(G) +
    0.0722 lin(B), lin the IEC 61966-2-1 decode of the 8-bit value / 255; the same for both engines.
  - (a): GPU over SunFlow mean display luminance of the day cases example7, modern-flat, tiny-flat-35m2, alps-hotel
    and modern-flat-ceiling-off (rent-A9 is a night image: its own camera time is 23:00), and their median. **Since Plan 3
    it is no bar**: the summary prints the ratio for information (0.71 to 2.47 on the day cases at the Plan 3 values).
  - (b): the GPU mean display luminance of example7-night over example7's, of modern-flat-night over modern-flat's
    and, since the look fixes, of modern-flat-night-ceiling-off over modern-flat-ceiling-off's.
  - (c): window boxes, round all of a home's windows as the camera sees them: Tiny Flat (0, 0, 152, 224), Example7
    (0, 0, 352, 336). The pixels inside them with any channel at 255 (flat 255), as a fraction of the whole image
    (786432 pixels).
  - Visible-sky check (§7, recorded, not enforced): sky boxes, inside the sky seen through the windows in both
    engines: Tiny Flat (4, 4, 76, 70), Example7 (200, 8, 310, 100); GPU over SunFlow mean display luminance there.
  - Pane noise (AC-12-3, the look fixes' fix wave; `clean_check.pane_noise`): per case with a sky layer, the mean
    |luma − the mean of its 8 neighbours'| of the 8-bit image over the pixels whose 5 × 5 neighbourhood lies wholly at
    the GPU job's `sky_mask` ≥ 0.5, for the GPU's image and SunFlow's alike (the same pixels); the proposed bar
    `checks.paneNoiseMax` 1.0 is for the GPU's.
  - Night sky (`sky.textureNightFactor`'s rule, §7), on example7-night: its sky's display luminance in Example7's sky
    box (200, 8, 310, 100); the lamp-lit wall's in the wall box (560, 30, 700, 110), the wall above the picture; the
    sky over the wall. The room mean is the mean Rec. 709 luminance of the linear radiance (`final.npz`) over the
    pixels outside Example7's window box; what the sky adds is that mean over the same night's rendered with the sky
    texture's gain at 0 (its package edited), minus 1.
  - Run folder of Plan 3 (under `%LOCALAPPDATA%\Sunroom\compare\`): `20261123-005036`, eleven cases, each with `gpu\measure.npz`
    and a YafaRay image, at the Plan 3 values; `summary-first.json` (before the values were set), `summary-task14.json` (AgX,
    `adaptation` 0.763), `summary-neutral.json` (Neutral, 0.816), `curve-round-key.json`, `curve-round-answers.json`,
    `verdicts.json` and the pages in `look\`; the film-output check `plan3-film-20261122-225147`.
  - Run folders of the look fixes' fix wave (under `%LOCALAPPDATA%\Sunroom\compare\`): the final run, every figure
    above at the values set, `20261121-122319` (second round); the first round's, `20261121-043024`; the day clamp of
    the second round, `clean-r2dayclamp-20261121-121003` and `clean-r2clamp90k-20261121-121547`; the fixes at Task 6's tone values, where the tone search began,
    `20261121-041404`; the day clamp's light loss, `clean-fwdayclamp-20261121-043430` and
    `clean-fwe7clamp-20261121-043819`; Example7 at 4096 × 3072, `stop4k-20261121-041917`.
  - Run folders of the look fixes (Task 6, under `%LOCALAPPDATA%\Sunroom\compare\`): Task 6's final run, every figure
    at its values, `20261121-021058`; the same packages at Plan 2's day clamp and tone values, where the tone
    search began, `20261121-013738`; the day clamp's renders, `clean-dayclamp-20261121-014823`,
    `clean-dayclamp2-20261121-015914` and `clean-dayclamp80k-20261121-020250` (the last also the day images of the
    tone search at 80000).
  - Run folders of Plan 2 (under `%LOCALAPPDATA%\Sunroom\compare\`): (a), (b), (c), the visible-sky check, the night sky and
    wall and the room mean come from the final run `20261120-135605`; the no-sky night (0.01, and the room mean the
    +0.15 % is against) is `20261120-134732-r29night\example7-night-f0`; the night-factor trials are that run (its
    f = 0.0001 render is pixel for pixel the final run's example7-night); `referenceLuminance` and the tone search
    (offline re-tone) come from `20261120-134921`; the dusk step from `20261120-135926-r29dusk`; the sky-gain trials
    of §7 (gain 800 to 1800, measured at that time's tone values 0.133, 0.8, 85.085) from `20261120-131732-skygain1`
    and `20261120-132408-skygain2`, and gain 24281 at those values from `20261120-131042`.
