# Audit: SunFlow-specific tuning

> Draft written in the claude.ai planning chat from `SweetHome3D-7.6.1-src.zip` on 5 Nov 2026.
> Phase 0 task: re-verify every `file:line` against `vendor/` and correct anything that moved.
> Abbreviations: PR = `j3d/PhotoRenderer.java`, APR = `j3d/AbstractPhotoRenderer.java`, YR = `j3d/YafarayRenderer.java`.

Yes, and the 7.6.1 source confirms where: about 13 export-time geometry rules are engine-neutral and must be copied into our exporter, while the light, sun, GI and material formulas are SunFlow-specific and get replaced. One correction to the first pass: the photo path does modify layer 1 (ground, ceilings, subdivision), so “inherit as-is” means re-implementing those rules, not just reading the 3D view's graph.

Verified in `SweetHome3D-7.6.1-src` (PR = `j3d/PhotoRenderer.java`, APR = `j3d/AbstractPhotoRenderer.java`, YR = `j3d/YafarayRenderer.java`):

| # | Rule | Where | What SH3D does | GPU path |
| --- | --- | --- | --- | --- |
| G1 | No subdivision under lights | PR:221–223, 265 | Sets `subpartSizeUnderLight` to 0 while exporting walls and rooms | **Keep** |
| G2 | Photo object factory | APR:534–549 | Aerial camera: rooms built without ceilings; dimension lines skipped; drawing mode off | **Keep** |
| G3 | Ground | PR:258–264 | 1E7 cm square ground lowered 0.1 cm so floors never sit coplanar with it | **Keep** (scale to metres) |
| G4 | Walls and rooms opaque | PR:252, 264 | `ignoreTransparency` forced for walls, rooms and ground | **Keep** |
| G5 | Skip hidden shapes | PR:754–758 | Drops invisible shapes and fully transparent ones unless they are light sources | **Keep** |
| G6 | De-duplicate triangles | APR:456–505, PR:891 | Removes repeated and opposite-facing triangles | **Keep**, then mark thin parts two-sided in the material |
| G7 | Winding and normals | APR:336–342, 389–394 | Reverses winding for `CULL_FRONT`; honours back-face normal flip | **Keep** |
| G8 | Data guards | PR:1228–1250 | Drops normals containing NaN and UVs above 1E9 | **Keep** as exporter validation |
| G9 | Mirrors | PR:797–800; ModelManager:139 | Shapes named `sweethome3d_window_mirror…` become mirrors | **Keep** → mirror material |
| G10 | Light-source shapes | PR:740–752 | Materials listed in `lightSourceMaterialNames` become mesh lights | **Keep** → emissive mesh |
| G11 | Sky texture | PR:267–299 | Virtual visit with a sky texture: image mirrored below the horizon into a 2×-tall light map | **Keep idea**, use an equirectangular environment light |
| G12 | Night threshold | PR:525 | Sun only when its elevation is above −0.075 rad (about −4.3°) | **Keep** |
| G13 | Lens and image shape | PR:582–598; PhotoPanel:829–836 | Normal = thin lens (focus 250 cm, radius 1); fisheye = square; spherical = width/2 high, pitch 0 | **Keep** semantics |
| T1 | Point lights | PR:1420–1444 | Radiance = 5·P²/r² × colour × home light colour; r = diameter × width / 2, else 3.25 cm | **Replace** with calibrated watts |
| T2 | Mesh lights | PR:788–790 vs YR:1353 | 32·P² in SunFlow, 10·P² in YafaRay: hand-tuned per engine | **Replace** |
| T3 | Ceiling light option | PR:302–356 | One sphere light per room, r 20 cm, 25 cm under the ceiling, power √area / 3 | **Replace** with a soft area light per room |
| T4 | Sun | PR:548–558 vs YR:636 | Sphere r 10,000 at 1E6 distance; power 10 aerial / 40 virtual visit (YafaRay 20 / 40) | **Replace** with sun + sky model |
| T5 | Sky | PR:268, 526–535 | Sun-sky (turbidity 6) for aerial views or when no sky texture | **Replace** with LuxCore `sky2` |
| T6 | Global illumination | PR:560–578 | Virtual visit by day: ambient occlusion, 1 sample, dark tone from the sun colour / 200; optional “path” at 64 samples | **Replace** with full path tracing |
| T7 | Ray depths | PR:440–442 | Diffuse 1 bounce, reflection 4, refraction 16 | **Replace** with engine path depth |
| T8 | Shininess | PR:677–688, 1316–1335, 1371–1386 | Shininess > 1 → `shiny_diffuse` (shininess / 512), or `uber` with glossiness 10^(−ln s / ln 5) in high quality virtual visit only | **Replace** with a roughness mapping |
| T9 | Glass | PR:1343–1368 | Transparent material → glass; IOR from MTL optical density, 1.55 when missing or ≤ 1 | **Replace** with transmission; keep 1.55 default |
| T10 | Texture opacity | PR:1291–1310 | Transparency baked into a temporary PNG's alpha | **Replace** with material opacity |
| T11 | Unlit materials | PR:1388–1400 | Lighting disabled → `constant` shader | **Replace** with emission or unlit flag |
| T12 | Sampling | `PhotoRenderer.properties`; PR:455–456, 635–642 | AA 0/0 + box (level 3) vs 1/2 + Blackman-Harris (level 4); 64 px spiral buckets | **Drop**; use samples or halt time |
| D1 | 2D lines | PR:1196–1203 | Line geometry rendered as 0.15-wide hair | **Drop** for v1 |

Evidence that layer 2 is hand-tuned: the forum thread shows light power scaled differently per light type (point vs triangle-mesh lights) and colour channels masked to fix a transparency-bit bug. The 2018 benchmark also had to hand-tune light power for every engine ([SH3D blog](https://www.sweethome3d.com/blog/photo-rendering-engines-performance-test/)).

The precedent to plan for is YafaRay: after it became SH3D's second engine, fixes kept landing, such as shadow lines on flat surfaces (plug-in 1.4.4, March 2021, [forum](https://www.sweethome3d.com/support/forum/viewthread_thread,9678_offset,0)) and texture transparency (SH3D 7.5) ([changelog](https://src.opensuse.org/java-packages/SweetHome3D/compare/711852bc96b4b0dcb390bda49dd9ac3c007091a5a43c10465c9ceea81c87afc7...fe788d2323a9bba8d42706008643d8aaebba764c42edbdba8aa74a51d0ed21c9)). Expect the same class of issues: coplanar faces (room floors on the ground, wall sides), glass with zero thickness, and opacity treated as alpha instead of transmission. The golden-scene suite in Phase 2 is the guard.
