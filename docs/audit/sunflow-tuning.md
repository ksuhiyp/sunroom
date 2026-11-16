# Audit: SunFlow-specific tuning

> Draft written in the claude.ai planning chat from `SweetHome3D-7.6.1-src.zip` on 5 Nov 2026.
> **Verified against `vendor/SweetHome3D-7.6.1-src` on 16 Nov 2026** (Phase 0, step 1): every
> `file:line` below was opened and checked. Wrong or incomplete references were fixed in place;
> the **Verified** column says which. Details are in [Verification notes](#verification-notes).
>
> Abbreviations (all under `vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/`):
> PR = `j3d/PhotoRenderer.java`, APR = `j3d/AbstractPhotoRenderer.java`,
> YR = `j3d/YafarayRenderer.java`, PRP = `j3d/PhotoRenderer.properties`,
> HPF3D = `j3d/HomePieceOfFurniture3D.java`.
>
> Tip: these sources are ISO-8859-1. Search them with `grep -a`, or files such as APR are
> silently skipped as binary.

Yes, and the 7.6.1 source confirms where: about 13 export-time geometry rules are engine-neutral and must be copied into our exporter, while the light, sun, GI and material formulas are SunFlow-specific and get replaced. One correction to the first pass: the photo path does modify layer 1 (ground, ceilings, subdivision), so “inherit as-is” means re-implementing those rules, not just reading the 3D view's graph.

| # | Rule | Where | What SH3D does | GPU path | Verified |
| --- | --- | --- | --- | --- | --- |
| G1 | No subdivision under lights | PR:221–223, 265 | Sets `subpartSizeUnderLight` to 0 while exporting walls and rooms | **Keep** | Yes |
| G2 | Photo object factory | APR:534–549 | Aerial camera: rooms built without ceilings; dimension lines skipped; drawing mode off | **Keep** | Yes |
| G3 | Ground | PR:258–264 | 1E7 cm square ground lowered 0.1 cm so floors never sit coplanar with it | **Keep** (scale to metres) | Yes |
| G4 | Walls and rooms opaque | PR:252, 264 | `ignoreTransparency` forced for walls, rooms and ground | **Keep** | Yes |
| G5 | Skip hidden shapes | PR:754–758 | Drops invisible shapes and fully transparent ones unless they are light sources | **Keep** | Yes |
| G6 | De-duplicate triangles | APR:456–505, PR:891–895 | Removes repeated and opposite-facing triangles **within one geometry array** (exact float match) | **Keep**, then mark thin parts two-sided in the material | Corrected |
| G7 | Winding and normals | APR:336–342, 389–394, 439–444 | Reverses winding for `CULL_FRONT`; honours back-face normal flip | **Keep** | Corrected |
| G8 | Data guards | PR:1228–1250 | Drops **all** of a geometry's normals if any is NaN, and all its UVs if any exceeds 1E9 | **Keep** as exporter validation | Corrected |
| G9 | Mirrors | PR:797–800; ModelManager:139 | Shapes named `sweethome3d_window_mirror…` become mirrors | **Keep** → mirror material | Yes |
| G10 | Light-source shapes | PR:740–752 | Materials listed in `lightSourceMaterialNames` become mesh lights | **Keep** → emissive mesh | Yes |
| G11 | Sky texture | PR:267–299 | Virtual visit with a sky texture: image mirrored below the horizon into a 2×-tall light map | **Keep idea**, use an equirectangular environment light | Yes |
| G12 | Night threshold | PR:525; APR:278–285 | Sun only when **sin(elevation)** > −0.075, i.e. elevation above −0.0751 rad (about −4.3°) | **Keep** | Corrected |
| G13 | Lens and image shape | PR:582–598, 605–609, 626–627; PRP:47, 50, 62–63; PhotoPanel:829–835 | Normal = thin lens (focus 250 cm, radius 1); fisheye = square; spherical = width/2 high, pitch 0 | **Keep** semantics | Corrected |
| T1 | Point lights | PR:1420–1444 | Radiance = 5·P²/r² × colour × home light colour; r = diameter × width / 2, else 3.25 cm | **Replace** with calibrated watts | Yes |
| T2 | Mesh lights | PR:788–790 vs YR:1353 | 32·P² in SunFlow, 10·P² in YafaRay: hand-tuned per engine | **Replace** | Yes |
| T3 | Ceiling light option | PR:302–356 | One sphere light per room, r 20 cm, 25 cm under the ceiling, power √area / 3 | **Replace** with a soft area light per room | Yes |
| T4 | Sun | PR:548–558 vs YR:636 | Sphere r 10,000 at 1E6 distance; power 10 aerial / 40 virtual visit (YafaRay 20 / 40) | **Replace** with sun + sky model | Yes |
| T5 | Sky | PR:268, 526–535 | Sun-sky (turbidity 6) for aerial views or when no sky texture | **Replace** with LuxCore `sky2` | Yes |
| T6 | Global illumination | PR:560–578 | Virtual visit by day: ambient occlusion, 1 sample, dark tone from the sun colour / 200; optional “path” at 64 samples | **Replace** with full path tracing | Yes |
| T7 | Ray depths | PR:440–442; PRP:39, 59 | Diffuse 1 bounce (property `diffusedBounces`), reflection 4, refraction 16 | **Replace** with engine path depth | Corrected |
| T8 | Shininess | PR:677–688, 1316–1335, 1371–1386 | Shininess > 1 → `shiny_diffuse` (shininess / 512), or `uber` with glossiness 10^(−ln s / ln 5) in high quality virtual visit only | **Replace** with a roughness mapping | Yes |
| T9 | Glass | PR:1343–1368 | Transparent **untextured** material → glass; IOR from MTL optical density, 1.55 when missing or ≤ 1 | **Replace** with transmission; keep 1.55 default | Corrected |
| T10 | Texture opacity | PR:1291–1310 | Transparency baked into a temporary PNG's alpha | **Replace** with material opacity | Yes |
| T11 | Unlit materials | PR:1388–1400 | Lighting disabled → `constant` shader | **Replace** with emission or unlit flag | Yes |
| T12 | Sampling | `PhotoRenderer.properties`; PR:455–456, 635–642 | AA 0/0 + box (level 3) vs 1/2 + Blackman-Harris (level 4); 64 px spiral buckets | **Drop**; use samples or halt time | Yes |
| D1 | 2D lines | PR:1196–1203 | Line geometry rendered as 0.15-wide hair | **Drop** for v1 | Yes |

**Verified** means: **Yes** = the cited lines show the described behaviour (extra references
are in the notes). **Corrected** = the draft's lines missed code the rule depends on, or its
description was misleading; both were fixed in place (bold marks changed wording).
**Wrong** = the claim is not in the source. No row was Wrong. Tally: 19 Yes, 7 Corrected.

## Verification notes

Facts found while checking each row. They do not change any rule or decision; they sharpen
what the exporter must reproduce.

- **G1** `init()` mutates the rendered home's environment and restores it at PR:265. SH3D
  renders a clone (PhotoPanel:798), so must we.
- **G2** The stock photo flow passes a `null` factory (SwingViewFactory:326 → PhotoPanel:156),
  so `PhotoRenderer` falls back to `PhotoObject3DFactory` (PR:196–199). That class is
  package-private, but everything it uses is public: `Object3DBranchFactory` (public class,
  Object3DBranchFactory:37) and `Room3D(Room, Home, boolean ignoreCeilingPart, boolean waitForLoading)`
  (Room3D:74). The exporter subclasses `Object3DBranchFactory` the same way.
- **G3** `Ground3D` is public (Ground3D:71, 89). Square from (−5E6, −5E6), side 1E7 cm, translated
  −0.1 cm on Java 3D Y.
- **G4** Also applied to items re-exported in `render(…, updatedItems, …)` (PR:505).
- **G5** “Fully transparent” means transparency exactly 1 (PR:738–739). The code comment says
  “without a texture”, but the texture is not checked. Visibility also carries 3D-view rules set
  in HPF3D: `sweethome3d_light…` marker shapes are hidden unless their light is selected
  (HPF3D:1045–1054), and materials with an alpha-0 colour or hidden edge colour are hidden
  (HPF3D:1063–1075). The photo path clears the selection on its clone (PhotoPanel:799–800), so
  marker shapes never render; our snapshot must do the same.
- **G6** De-duplication is per geometry array (a new set per geometry, PR:893–895) and uses exact
  float equality. `Triangle.equals` matches the identical triangle and the three rotations of the
  reversed triangle (APR:490–501), but **not** rotations with the same winding. Coplanar opposite
  faces from different shapes (wall sides, floor on ground) are not removed.
- **G7** The non-indexed path reverses winding too (APR:439–444); the draft cited only the indexed
  path. Triangle strips alternate vertex order (PR:1064–1070, 1158–1164).
- **G8** The guard drops the whole array, not single values: one NaN removes all normals of that
  geometry (the engine then computes geometric normals); one UV above 1E9 removes all its UVs.
- **G9** The mirror test runs before texture and transparency handling, so a textured or
  transparent mirror shape is still a mirror; mirror tint = diffuse colour (PR:1271–1278).
- **G10** Shapes are matched on `Appearance.getName()`. Emission only when the light's power
  is > 0 (PR:776); at power 0 the shape exports as an ordinary material. A fully transparent
  light-source shape becomes an **invisible** mesh light (PR:1222).
- **G11** Used only with the observer camera **and** a sky texture (PR:218, 268). The texture's
  X offset rotates the map (PR:281–285); IBL centre (−1, 0, 0), up (0, 1, 0) (PR:294–295).
- **G12** `sunDirection[1]` is sin(elevation) (APR:282–283), so the cut-off elevation is
  asin(−0.075) = −0.07507 rad. Same number to three digits, but the threshold is a sine, not an
  angle (flagged for TH-11 in `docs/requirements/review.md`).
- **G13** Focus distance and radius are properties (PRP:47, 50, 62–63), overridable by
  `-Dcom.eteks.sweethome3d.j3d.PhotoRenderer.<quality>Quality.normalLens.*` (APR:172–186).
  Spherical forces pitch 0 at PR:605–609, not in the draft's range. SunFlow `fov` is the
  **horizontal** angle from `Camera.getFieldOfView()` and the aspect is width/height (PR:626–627).
- **T1** Colour channels are 0–255 integers on both factors, so the full scale is
  5·P²/r² × 255 × 255. Point sources are exported only when power > 0, the light has **no**
  light-source material names, and its level is viewable and visible (PR:364–367).
- **T2** SunFlow mesh-light radiance = 32·P² × diffuse (0–1) × home light colour (0–255).
- **T3** Only when `ceilingLightColor > 0`, the room's ceiling is visible and its level is
  visible (PR:303–308). Height comes from the nearest wall on the top level (PR:318–345). Colour
  scaled by ceiling colour / 0xD0 × home light colour / 255 (PR:348–351). `room.getArea()` is in
  cm², so power = √(cm²) / 3.
- **T4** Radiance = home light colour (0–255) × power × √sunColor (PR:550–553).
- **T5** Sun-sky light samples: 12 for aerial, 0 for virtual visit (PR:532), so in a virtual
  visit without a sky texture the sky is background only, not a sampled light.
- **T7** Diffuse depth is read from `diffusedBounces` (PRP:39, 59 = 1 for both levels);
  reflection and refraction are hard-coded.
- **T8** Silk (`uber`) only with the observer camera at HIGH quality (PR:680), overridable by
  the `shininessShader` property. Shininess here is Java 3D's 1–128 scale: SH3D's 0–1 user value
  × 128 (HPF3D:994), OBJ `Ns` clamped to 1–128 (OBJLoader:1708). Specular = √specular / 2.
- **T9 / T10 split** A transparent **textured** material never becomes glass: it goes through
  T10 (alpha). Only untextured transparent materials become glass (PR:1279 vs 1338–1368). Glass
  colour and absorption come from diffuse × transparency (PR:1359–1367).
- **T11** Shapes with no `Material` use `ColoringAttributes` colour as a constant shader, black
  if none (PR:1392–1401).
- **T12** “Level 3/4” are photo-dialog slider positions; quality = slider − 1
  (PhotoSizeAndQualityPanel:229, 277), so level 3 = `Quality.LOW`, level 4 = `Quality.HIGH`
  (PhotoPanel:820–825).

## Missed by the draft

Behaviour in the photo path that no row covers. Candidates for new rules; numbering is left to
Suhayb (proposed IDs in brackets).

| Proposed | What SH3D does | Where | Why it matters |
| --- | --- | --- | --- |
| [G14] | Generated UVs: shapes with `TexCoordGeneration` (OBJECT_LINEAR) get UVs from planes S/T, then the texture transform is applied | PR:792–796, 897–909; APR:291–296, 353–366 | Walls, rooms and ground textures. Without it AC-15-1 fails |
| [G15] | Only viewable items are exported, and lights on hidden levels are skipped | PR:227, 366–367; ceiling lights PR:308 | Underpins AC-18-1, which today cites no rule |
| [G16] | A light with light-source material names exports **no** point sources: point and mesh emission are exclusive | PR:365 | Prevents double-counting light (UC-11) |
| [G17] | Light-source positions follow deformable model transformations | PR:368–430 | Adjustable lamps place their light in the wrong spot otherwise |
| [G18] | Snapshot = clone of the home with empty selection | PhotoPanel:797–800 | Hides light marker shapes (see G5); isolates the render from edits (AC-05-3) |
| [G19] | Light-source location normalisation (x − 0.5, z − 0.5, 0.5 − y) in model space | PR:1446–1448 | Needed to place point lights |
| [G20] | Camera: eye = (x, z, y), target from yaw/pitch, special matrix when looking straight up or down | PR:600–627 | AC-05-2 alignment; FOV axis conversion (horizontal → glTF `yfov`) |
| [T13] | Caustics photons (`causticsPhotons`, 0 by default) | PR:445–452; PRP:42, 60 | **Drop**: path tracing handles caustics |
| — | Window-pane shapes (`sweethome3d_window_pane…`) keep their default material when a piece is recoloured | HPF3D:778–799 | Inherited from the graph; listed so golden scenes cover it |
| — | Helpers to copy, all package-private: `getSunDirection` (APR:278–285), `generateTextureCoordinates` (APR:291–296), `exportVertex/Normal/TextureCoordinates` (APR:323–366), `exportIndexedTriangle/exportTriangle` (APR:382–454), `Triangle` (APR:459–505) | APR | Copy list for the `exporter` package |

## Flags on decisions (not changed)

- **Plugin class loader.** The decision log says plugins get a separate `URLClassLoader`
  (true, PluginManager:155) but its **parent is SH3D's loader**, so the plugin can load and
  subclass any public `j3d` class. Only package-private members are out of reach. The decision
  stands; the reason is narrower than stated.
- **G6 + coplanar faces.** Because de-duplication is per geometry, “keep G6 then mark thin
  parts two-sided” will not remove coplanar faces from different shapes. Path tracing is less
  tolerant of these than SunFlow's single diffuse bounce. Worth a Phase 2 golden scene.
- **Light power calibration.** T1, T2 and T4 multiply two 0–255 colour terms; any watts
  conversion must start from that scale or it will be off by about 255×.

Evidence that layer 2 is hand-tuned: the forum thread shows light power scaled differently per light type (point vs triangle-mesh lights) and colour channels masked to fix a transparency-bit bug. The 2018 benchmark also had to hand-tune light power for every engine ([SH3D blog](https://www.sweethome3d.com/blog/photo-rendering-engines-performance-test/)).

The precedent to plan for is YafaRay: after it became SH3D's second engine, fixes kept landing, such as shadow lines on flat surfaces (plug-in 1.4.4, March 2021, [forum](https://www.sweethome3d.com/support/forum/viewthread_thread,9678_offset,0)) and texture transparency (SH3D 7.5) ([changelog](https://src.opensuse.org/java-packages/SweetHome3D/compare/711852bc96b4b0dcb390bda49dd9ac3c007091a5a43c10465c9ceea81c87afc7...fe788d2323a9bba8d42706008643d8aaebba764c42edbdba8aa74a51d0ed21c9)). Expect the same class of issues: coplanar faces (room floors on the ground, wall sides), glass with zero thickness, and opacity treated as alpha instead of transmission. The golden-scene suite in Phase 2 is the guard.
