# Sweet Home 3D GPU Photo Rendering — R&D

Nov 5, 2026 · @Suhayb

## TL;DR

Ship an SH3D plugin with its own “GPU Photo” dialog that exports the scene and drives a GPU path tracer in a separate native process. No fork is needed; the real work is translating the home scene into the new engine.

- **Engine:** LuxCoreRender 2.10 for NVIDIA on Windows/Linux, as decided (Apache-2.0, CUDA + OptiX). Cycles is the fallback if AMD, Intel Arc or Apple GPUs are ever needed (CUDA, OptiX, HIP, oneAPI, Metal).
- **Quick win first:** add Intel Open Image Denoise (OIDN 2.x, GPU-capable) as a post-pass on the existing SunFlow/YafaRay output. Fewer samples plus denoising cuts render time without a new engine.
- **Integration:** a sidecar process, not in-process JNI. It isolates GPU driver crashes, avoids a JDK 22+ upgrade, and keeps the GPL/Apache licensing question clean.
- **Effort (my estimate):** 8–13 engineer-weeks to a shippable stills renderer; about 3–4 weeks to a first GPU image.
- **Decided:** NVIDIA on Windows/Linux, stills only, physically based look; personal POC first, then a one-click cloud render service if it works. Both ship as an SH3D plugin, so no fork is required.

## How Sweet Home 3D renders photos today

Both high-quality engines run on the CPU only. The reference source is 7.6.1, distributed under the GPL ([site footer](https://www.sweethome3d.com/blog/photo-rendering-engines-performance-test/)).

| Piece | What it is | Relevance to the fork |
| --- | --- | --- |
| [`AbstractPhotoRenderer`](https://www.sweethome3d.com/javadoc/com/eteks/sweethome3d/j3d/AbstractPhotoRenderer.html) | Abstract base. `createInstance(rendererClassName, home, object3dFactory, quality)` loads a renderer by class name and falls back to `PhotoRenderer`; `getAvailableRenderers()` lists them | The extension point. New class needs a `(Home, Object3DFactory, Quality)` constructor |
| Abstract methods | `render(BufferedImage, Camera, List<Selectable> updatedItems, ImageObserver)`, `stop()`, `dispose()`, `getName()`; overridable `isAvailable()` | `isAvailable()` = GPU/driver probe; `updatedItems` = incremental scene edits for video frames |
| [`PhotoRenderer`](https://www.sweethome3d.com/javadoc/com/eteks/sweethome3d/j3d/package-summary.html) | SunFlow, pure Java ray tracer, SH3D-patched fork (MIT) | Reference for scene traversal, light export and shader mapping |
| [`YafarayRenderer`](https://www.sweethome3d.com/javadoc/com/eteks/sweethome3d/j3d/YafarayRenderer.html) | YafaRay via JNI, built in since 7.0 | Proof that a native engine already ships inside SH3D; template for native packaging |
| Rendering parameters | Read from `PhotoRenderer.properties` / `YafarayRenderer.properties`, overridable with `-Dcom.eteks.sweethome3d.j3d.<Renderer>.<param>` ([forum](https://www.sweethome3d.com/support/forum/printpost_post,55096)) | Same mechanism for GPU settings (device, samples, halt time) |
| Runtime | Installers bundle Azul OpenJDK 11.0.18 (Win64) and 15.0.10 (macOS); Java 3D 1.6.2 with JOGL ([changelog](https://www.softpedia.com/progChangelog/Sweet-Home-3D-Changelog-86138.html)) | Java's FFM API needs JDK 22+, so in-process bindings mean a runtime upgrade; JNI or a sidecar do not |

The lower quality levels in the photo dialog already rasterize on the GPU through Java 3D/OpenGL; only the top levels use the ray tracers. The author of the Photo-video rendering plug-in has confirmed the SunFlow and YafaRay engines cannot render on the GPU ([forum](https://www.sweethome3d.com/support/forum/printpost_post,48946)), and the plug-in ecosystem has no GPU path today.

## Baseline: the 2018 engine benchmark

&#91;embedded content: Sweet Home 3D blog, Photo rendering engines performance test (Aug 2018) · 1024×1024 runs\]

The only published head-to-head on SH3D's own scene shows SunFlow at 2,333 s for one 1024×1024 image ([SH3D blog](https://www.sweethome3d.com/blog/photo-rendering-engines-performance-test/)). The two engines that touched the GPU were 7–34× faster.

- YafaRay's time grew linearly at about 30 s per megapixel plus \~306 s fixed overhead, most of it intermediate file I/O. An in-memory hand-off is the main lever there.
- Cycles and LuxRender ran CPU-only in that test: OpenCL failed on every engine with the 1 GB GTX 750, and Cycles needed 512 samples per pixel to look clean.
- So these numbers say nothing about modern CUDA/OptiX/HIP. Phase 0 re-runs this scene on current hardware before any engine is locked in.

## GPU engine candidates

Two engines are realistic: LuxCoreRender for an NVIDIA-first build, Cycles for every GPU vendor including Apple. The rest are either single-vendor, research-grade, or CPU-only.

| Engine (latest) | License | GPU backends | GPU on macOS | Embedding API | Verdict |
| --- | --- | --- | --- | --- | --- |
| [LuxCoreRender](https://github.com/LuxCoreRender/LuxCore) 2.10.1 | Apache-2.0 | CUDA + OptiX on NVIDIA; OpenCL elsewhere ([CG Channel](https://www.cgchannel.com/2025/05/luxcorerender-2-10-and-blendluxcore-2-10-have-been-released/)) | No (no Metal backend) | C++ API, Python wheels on PyPI, text scene/config files | **Primary if NVIDIA-first.** Arch-viz focus, out-of-core CUDA for big scenes; project restarted in 2025 after 3 years without a stable release |
| [Cycles](https://projects.blender.org/DSpinellis/cycles) (Blender 4.x line) | Apache-2.0 | CUDA, OptiX, HIP, oneAPI, Metal | Yes | C++ API recommended; standalone app is "not ready for production" ([Blender docs](https://developer.blender.org/docs/features/cycles/standalone/)); no prebuilt binaries | **Primary if cross-vendor.** Broadest hardware, largest community; heaviest build (Blender library set) |
| [Mitsuba 3](https://github.com/mitsuba-renderer/mitsuba3) 3.9.x | BSD-3 | CUDA + OptiX only | No | Python-first, XML scenes, JIT (Dr.Jit) | Skip. Research/differentiable focus, NVIDIA-only GPU |
| [OSPRay](https://github.com/RenderKit/OSPRay) 3.x | Apache-2.0 | SYCL GPU in beta; officially Intel Arc / Data Center GPUs | No | C API | Skip for GPU. Fastest in 2018 but CPU-bound then, and GPU path is Intel-only |
| YafaRay (in SH3D 7.x) | LGPL | None | n/a | Already wired via JNI | Keep as the CPU fallback |
| [Open Image Denoise](https://www.cgchannel.com/2023/07/intel-releases-open-image-denoise-2/) 2.x | Apache-2.0 | CUDA, HIP, SYCL; Metal since 2.2 ([SUSE changelog](https://packagehub.suse.com/packages/OpenImageDenoise/2_3_3-bp160_1_2/)) | Yes | C API | **Use everywhere.** Denoiser, not a renderer: lets any engine stop at far fewer samples |

NVIDIA's OptiX and Intel's Embree are ray-intersection kernels, not full renderers; writing your own path tracer on them (or on Vulkan ray tracing) is a multi-quarter project and is not recommended for a fork.

## Integration architecture

Run the GPU engine as a native sidecar process that SH3D talks to over a binary pipe. It is the only option that survives a GPU driver crash and keeps the bundled JDK 11.

&#91;embedded content: proposed architecture · 2 processes, 6 components\]

The JVM side stays pure Java; everything GPU-specific lives in one C++ executable built per OS.

| Option | How | Gains | Costs |
| --- | --- | --- | --- |
| **C. Sidecar process (recommended)** | Spawn `sh3d-gpu-render`; length-prefixed binary messages on stdin/stdout, frames via shared memory | Crash and OOM isolation; engines swappable; works on JDK 11; testable standalone; clean license boundary | Process start + scene transfer per new scene; keep it alive across video frames |
| A. In-process JNI | C++ shim + JNI, as `YafarayRenderer` does | Lowest latency; pattern already in SH3D | A CUDA fault takes down SH3D and unsaved work; per-OS ABI builds; combined-work licensing |
| B. In-process FFM (Panama) | `jextract` bindings to a C shim ([JEP 454](https://openjdk.org/jeps/454)) | No hand-written JNI glue | Needs JDK 22+ instead of the bundled 11/15; Java 3D + JOGL on a new JDK untested; same crash risk |
| D. Export + shell out | Write OBJ/glTF, run `blender -b` or `luxcoreconsole` | Fastest throwaway prototype | Blender is a huge dependency; lights are not in OBJ (the 2018 test re-added 32 lights by script) |

Proposed protocol messages: `HELLO` (devices, VRAM, engine versions) · `SCENE_BEGIN` · `TEXTURE` (bytes + id) · `MATERIAL` · `MESH` (float32 positions/normals/UVs, int32 indices, material id) · `LIGHT` · `CAMERA` · `RENDER` (size, halt time or samples, denoise on/off) · `EDIT` (for `updatedItems` in video) · `FRAME` (sample count, progress, shared-memory offset) · `STOP` · `BYE`.

## Scene translation

Most of the engineering time goes here, and lights and materials are where visual parity is won or lost. `PhotoRenderer`'s export code is the reference for every row below.

| SH3D concept | Where it comes from | LuxCore target | Cycles target | Watch out for |
| --- | --- | --- | --- | --- |
| Geometry | Java 3D `Shape3D` triangles for walls, rooms, ground and furniture models (OBJ/DAE/3DS via `ModelManager`) | Triangle meshes, one per material; instances for repeated furniture | `Mesh` + `Object`; instancing | Units cm vs m; Java 3D is Y-up, both engines are Z-up |
| Materials | `OBJMaterial`: diffuse colour/texture, shininess, transparency; SunFlow maps these to diffuse, glass, mirror, phong, uber, silk | `matte`, `glossy2`, `glass`/`roughglass`, `mirror`, `metal2` | Principled BSDF: roughness from shininess, transmission from transparency | Texture scale and angle from SH3D become UV transforms; keep a lookup table, test glass and mirrors first |
| Furniture lights | Light source points (position, colour, diameter, power) and, since 7.0, shapes named by `lightSourceMaterialName` | Sphere/point lights; emission on the mesh for shape lights | Point light with radius; emission shader on mesh | Power is unit-less in SH3D; the 2018 test had to hand-tune light power per engine. Calibrate once against SunFlow |
| Sun and sky | Compass + date/time; sun position algorithm in `AbstractPhotoRenderer` | `sun` + `sky2` | Sky texture + sun light | Ceiling light and “no ceiling” handling differ between aerial and virtual-visit views |
| Ground and sky textures | Home environment settings | Ground mesh; environment map light | Ground mesh; world environment texture | HDR vs LDR sky images change exposure |
| Camera | `Camera`: position, yaw, pitch, field of view, lens type, focus distance / lens radius | Perspective with depth of field; environment camera for spherical | Perspective with DOF; panoramic equirectangular | Match field-of-view axis (horizontal vs vertical) |
| Progress and stop | `ImageObserver` updates, `stop()` | Session stats + film output, `Stop()` | Session progress + output driver, cancel | Push a frame every \~0.5–1 s, not per sample |
| Video frames | `render(..., updatedItems, ...)` | Scene edit between frames | Scene update between frames | Keep the GPU scene resident; only re-send moved items |

Proposed acceptance test: render SH3D's reference example home and 4 small scenes (glass, mirror, textured floor, 30+ lights) with SunFlow and the GPU path at equal resolution, then compare side by side.

## Licensing

The fork must stay GPL, and linking Apache-2.0 engines into it in-process works only if SH3D's code may be used under GPLv3. Check that before choosing in-process bindings. For personal use none of this blocks you; it matters only if the fork is ever distributed. This is a technical reading, not legal advice.

- **SH3D is GPL.** The javadoc footer links GPL v2. Confirmed in 7.6.1: LICENSE.TXT and the source headers say “version 2 … or (at your option) any later version”, so GPLv3 is available and Apache-2.0 code can be combined with it.
- **Apache-2.0 vs GPL.** The FSF treats Apache-2.0 as compatible with GPLv3 but not with GPLv2-only. LuxCore, Cycles, OSPRay and OIDN are all Apache-2.0.
- **Sidecar helps.** A separate executable talking over a pipe is normally treated as a separate program, so the sidecar can carry Apache-2.0 and the fork stays GPL either way.
- **No closed-source fork.** Any distributed build of the fork must ship its source under the GPL. A paid or proprietary product would need the renderer to be fully separate and the fork itself still open.
- **NVIDIA components.** CUDA runtime compiler and OptiX redistribution follow NVIDIA's own terms; confirm what the installer may bundle versus what the user's driver supplies.
- **Name.** “Sweet Home 3D” is the project's name; a public fork should ship under its own name.

## Phased plan

Plan on 8–13 engineer-weeks for one person fluent in Java and C++ on the LuxCore path, stills only. These are my estimates, not measured.

&#91;embedded content: my estimate · 4 phases, 4 gates, one engineer\]

The first GPU image of the example home lands about 3–4 weeks in, at the Phase 1 gate. Phase 0 tasks:

- [ ] Build SH3D 7.6.1 from source with JDK 11
- [ ] Script the reference scene (SweetHome3DExample7) at 360, 720 and 1024 px for SunFlow and YafaRay
- [ ] Add an OIDN post-pass behind a system property and measure time at equal visual quality
- [ ] Render the same exported scene in LuxCore and Cycles on your target GPUs; pick the engine at the gate

## Risks

The biggest risk is not speed but look: a physically based engine will light rooms differently from SunFlow, and users may read “different” as “worse”.

| Risk | Impact | Mitigation |
| --- | --- | --- |
| Look differs from SunFlow (light power, glossiness, ambient occlusion) | High | Calibration table per material/light type; A/B suite at each gate; keep SunFlow and YafaRay selectable |
| No GPU on macOS with LuxCore (no Metal backend) | High if Mac users matter | Pick Cycles, or accept CPU rendering on Mac |
| VRAM limits on big homes with many textures | Medium | Texture downscale policy; LuxCore out-of-core CUDA; Cycles host-memory fallback; report VRAM in `HELLO` |
| Driver and backend variance; OpenCL failed on every engine in 2018 | Medium | Prefer CUDA/OptiX/HIP/Metal over OpenCL; `isAvailable()` probe; automatic CPU fallback |
| First-run kernel compile delay (LuxCore compiles CUDA kernels at runtime) | Low–medium | Cache compiled kernels; show a “preparing GPU” status in the dialog |
| Engine project health (LuxCore stalled for 3 years before 2.10) | Medium | Adapter interface keeps the engine swappable; pin versions |
| Installer size grows with engine, CUDA compiler and denoiser weights | Low–medium | Measure in Phase 0; ship the GPU pack as an optional download |
| Upstream SH3D changes collide with the fork | Low | Keep changes in new classes; patch only the renderer list and photo dialog |

## Open questions

Decided on 5 Nov 2026: NVIDIA on Windows/Linux, personal use, stills only, physically based look. That fixes the engine as LuxCoreRender and drops video work. SH3D code is read from the 7.6.1 source; the plugin is built and tested against the installed version. Still open:

- [ ] **Hardware on hand:** which NVIDIA GPU(s) and VRAM will Phase 0 benchmark on? (RTX cards get OptiX hardware ray tracing)
- [ ] **Runtime:** is moving the bundled JDK from 11 to 22+ (e.g. 25 LTS) acceptable? Only matters if you prefer in-process FFM over the sidecar
- [ ] **Typical scene size:** how many rooms and textured models in your usual homes? Sets the VRAM budget

## Does SH3D tune its scenes for SunFlow?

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

## Standard scene formats

There is no single protocol that every renderer speaks, but three open standards cover the pieces: OpenUSD for the scene, OpenPBR/MaterialX for materials, glTF 2.0 as the light-weight carrier. Recommendation: define our own scene contract as glTF 2.0 plus a small JSON extension, shaped so it can be emitted as USD later.

| Standard | Covers | Lights | Engine support | Fit for us |
| --- | --- | --- | --- | --- |
| **OpenUSD** (`UsdGeom`, `UsdLux`, `UsdShade`) | Full scene: meshes, instancing, cameras, units (`metersPerUnit`, `upAxis`) | Sphere, rect, disk, distant, dome (HDRI) | Cycles ships a Hydra render delegate ([repo README](https://projects.blender.org/DSpinellis/cycles)); no official LuxCore delegate | The industry answer, but heavy C++/Python library and no Java writer; Cycles' delegate had material gaps (UsdPreviewSurface roughness/IOR, opacity vs transmission) in community reports ([Blender devtalk](https://devtalk.blender.org/t/cycles-hydra-render-delegate-and-usd-feedback/24075?page=2)) |
| **OpenPBR Surface 1.0** (MaterialX) | One physically based material model; supersedes Autodesk Standard Surface and Adobe Standard Material ([CG Channel](https://www.cgchannel.com/2024/06/aswf-adobe-autodesk-launch-openpbr)) | n/a | Reference implementation in MaterialX; adoption growing | **Use as our material vocabulary** (base colour, roughness, metalness, transmission, IOR, emission) even if we don't ship MaterialX files |
| **glTF 2.0** + ratified KHR extensions ([registry](https://wallabyway.github.io/Khronos-glTF-repo-GHPages-test/extensions/README.html)) | Meshes, PBR materials, textures, cameras; `KHR_texture_transform`, `KHR_materials_transmission` / `ior` / `volume` / `specular` / `emissive_strength` | `KHR_lights_punctual`: point, spot, directional only; area lights = emissive meshes | Blender imports it natively (→ Cycles); LuxCore via a converter we write | **Carrier for v1.** Tooling in Java (writer) and Node/TS (`gltf-transform` validation on the API side) |

What glTF does not carry, our JSON extension (`SH3D_render`) adds: sun from compass + date/time, sky and ground settings, area lights with SH3D's power converted to watts, camera lens type and depth of field, quality preset, and SH3D object ids for later edits. Units are metres, Z-up after conversion from SH3D's centimetres, Y-up.

## SH3D extension points: plugin first, fork optional

A cloud render button and even a local GPU renderer can ship as a plugin, with no fork. A fork is only needed to put the GPU engine inside SH3D's built-in photo dialog.

| Hook | What it gives | Use it for |
| --- | --- | --- |
| Plugin API: subclass `Plugin`, return `PluginAction[]` from `getActions()` ([plug-in guide](https://www.sweethome3d.com/?p=4964)) | Menu items and toolbar buttons; `getHome()` for walls, rooms, furniture, cameras; `getUndoableEditSupport()` | “Render in cloud” menu item, own render dialog, job status |
| Packaging: a `.sh3p` JAR with `ApplicationPlugin.properties` (`name`, `class`, `version`, `applicationMinimumVersion`, `javaMinimumVersion`) | Installed by double-click or dropped in the user's plugins folder; loaded at launch | Distribution without touching the user's SH3D install |
| Renderer subclasses inside a plugin | The Photo-video rendering plug-in already ships its own `AdvancedYafarayRenderer` / `AdvancedAbstractPhotoRenderer` classes ([forum](https://www.sweethome3d.com/support/forum/printpost_post,55856)) | Proof a plugin can carry an `AbstractPhotoRenderer` subclass and the Java 3D export code |
| `.sh3d` file | A ZIP holding `Home.xml` (DTD-defined, since 5.3) plus model and texture entries ([5.3 notes](https://sweethome3d.com/blog/2016/11/18/sweet_home_3d_5_3.html)) | Upload the raw project as an archive for re-export or support |
| Fork | Needed only to change the photo panel UI itself; its renderer list can be extended without a fork (see below) | Later, if the GPU engine should replace SunFlow in the stock UI |

Constraints to respect: the guide supports only the `plugin`, `model`, `tools` and `viewcontroller` packages as stable; the scene export needs `j3d` classes too, so pin the plugin to tested SH3D versions with `applicationMinimumVersion`. Model objects are not thread-safe: read the home on the Swing event thread, then export off it.

Scene export runs on the user's machine for v1. Building geometry from `Home.xml` on the server would mean running SH3D's Java 3D code headless there, which is unproven; keep it as a later option once raw `.sh3d` uploads are archived.

**Verified in the 7.6.1 source:**

- **Renderer list is a system property.** The photo dialog's renderer combo box reads `com.eteks.sweethome3d.j3d.rendererClassNames` (default: SunFlow, YafaRay) (APR:103–114). The choice is saved per camera and in preferences (`PhotoController.java`:156–160, 217–225).
- **But a plugin cannot fill it.** Renderer classes are loaded with `Class.forName` from SH3D's own class loader (APR:85), while each plugin gets its own `URLClassLoader` (`PluginManager.java`:155). Two no-fork routes remain: the plugin opens its own “GPU photo” dialog (recommended for v1), or an installer puts the renderer JAR on SH3D's classpath and sets the property in the launcher options.
- **Version gotcha.** `applicationMinimumVersion` is compared with `Home.CURRENT_VERSION`, which is 7400 in 7.6.1 (`Home.java`:49; `PluginManager.java`:239–257). A plugin declaring “7.6” is silently ignored on 7.6.1; declare “7.4”.
- **Helpers are package-private.** `AbstractPhotoRenderer`'s export helpers (vertex, normal and UV export, triangle de-duplication, sun direction) are not reachable from another class loader, so the exporter copies them; the plugin's GPL-compatible license allows that.
- **Plugin API surface:** `getHome()`, `getHomeController()`, `getUserPreferences()`, `getPluginClassLoader()`, `getUndoableEditSupport()` (`Plugin.java`:94–246).
- **Threading pattern to copy:** the photo dialog renders a clone of the home on a single-thread executor (`PhotoPanel.java`:803–811).
- **Quality levels:** values 2 and 3 use the ray tracer with the LOW and HIGH profiles; 0 and 1 use the Java 3D off-screen view (`PhotoPanel.java`:819–824, 851–859).

## Cloud render service

The sidecar from the local POC becomes the cloud worker unchanged, so local and cloud renders come from one engine path. A plugin exports the scene, a NestJS API queues it, and a spot NVIDIA L4 renders it.

&#91;embedded content: proposed cloud architecture · 6 components\]

The control plane (API, queue, storage) is a standard TypeScript backend; only the worker image carries CUDA and the engine.

**GPU cost per render.** An AWS g6.xlarge (1× NVIDIA L4, 22 GiB, 4 vCPU) lists at $0.8048/h on demand and about $0.46/h spot in us-east-1 ([Holori](https://calculator.holori.com/aws/ec2/g6.xlarge/us-east-1)). Render times below are assumptions until Phase 0 measures them.

| Assumed GPU time per image | On demand ($0.8048/h) | Spot ($0.4616/h) | Images per $10, spot |
| --- | --- | --- | --- |
| 60 s | $0.0134 | $0.0077 | \~1,300 |
| 120 s | $0.0268 | $0.0154 | \~650 |
| 300 s | $0.0671 | $0.0385 | \~260 |

Add worker boot and scene load (scale-to-zero costs a cold start per burst), storage and egress. Spot capacity can be reclaimed mid-render, so jobs must be retryable.

**Licensing for a SaaS.** GPL obligations follow distribution. The server and worker run only on your machines, so they can stay closed source; the plugin is distributed and runs inside SH3D, so publish it under a GPL-compatible license. LuxCore (Apache-2.0) is fine on the server. Use your own product name and describe SH3D only as compatibility. Not legal advice.

## Running it AI-first

Claude can write the specs, scope the milestones and implement all four components; you keep the decisions only a person can make: visual quality, money and launch. The scene contract is written first, because it lets plugin and worker be built and tested independently.

| Component | Language / license | Claude owns | You own |
| --- | --- | --- | --- |
| `sh3d-render-plugin` | Java 11, `.sh3p`, GPL-compatible | Scene export from the Java 3D graph, menu action, upload, status UI | Testing inside your SH3D install |
| `render-core` (sidecar / worker) | C++ + LuxCore, Apache-2.0 deps | Protocol, glTF + `SH3D_render` loader, LuxCore adapter, OIDN, golden-scene renderer | A/B verdict on golden images |
| `render-api` | TypeScript / NestJS, closed | Jobs, presigned URLs, queue, auth, credits | Pricing and product rules |
| `infra` | Terraform or CDK | VPC, S3, queue, spot GPU autoscaling, budget alarms | AWS account, budget limits |

The loop per milestone: a spec section in this doc → a task list → pull requests through Claude Code → CI builds, runs unit tests and renders the golden scenes on a GPU runner with an image-difference threshold → you review the diff images and merge. Each repo carries a `CLAUDE.md` with the contract, build commands and acceptance checks so every session starts from the same ground truth.

What I need from you to start implementation:

- [ ] Connect GitHub to Claude so repos can be created and pushed (it is not linked yet)
- [x] Done: SH3D 7.6.1 source supplied and audited on 5 Nov 2026
- [ ] Your NVIDIA GPU model and VRAM, for the Phase 0 baseline
- [ ] An AWS account (or preferred cloud) with a budget alarm, when the cloud MVP starts

## Sources

- [Photo rendering engines performance test](https://www.sweethome3d.com/blog/photo-rendering-engines-performance-test/) — SH3D blog, Aug 2018
- [AbstractPhotoRenderer javadoc](https://www.sweethome3d.com/javadoc/com/eteks/sweethome3d/j3d/AbstractPhotoRenderer.html) and [YafarayRenderer javadoc](https://www.sweethome3d.com/javadoc/com/eteks/sweethome3d/j3d/YafarayRenderer.html) — SH3D 7.5 API
- [Renderer parameters via system properties](https://www.sweethome3d.com/support/forum/printpost_post,55096) — SH3D forum, 2022
- [No GPU rendering in SunFlow or YafaRay](https://www.sweethome3d.com/support/forum/printpost_post,48946) — SH3D forum
- [Sweet Home 3D changelog](https://www.softpedia.com/progChangelog/Sweet-Home-3D-Changelog-86138.html) — bundled JDK, Java 3D, JOGL versions
- [LuxCoreRender 2.10 release](https://www.cgchannel.com/2025/05/luxcorerender-2-10-and-blendluxcore-2-10-have-been-released/) — CG Channel, May 2025; [LuxCore repository](https://github.com/LuxCoreRender/LuxCore)
- [Cycles standalone](https://developer.blender.org/docs/features/cycles/standalone/) — Blender developer docs
- [Mitsuba 3 repository](https://github.com/mitsuba-renderer/mitsuba3)
- [OSPRay repository](https://github.com/RenderKit/OSPRay)
- [Open Image Denoise 2](https://www.cgchannel.com/2023/07/intel-releases-open-image-denoise-2/) — CG Channel, Jul 2023; [OIDN 2.2 changelog](https://packagehub.suse.com/packages/OpenImageDenoise/2_3_3-bp160_1_2/)
- [JEP 454: Foreign Function & Memory API](https://openjdk.org/jeps/454) — final in JDK 22

* [Plug-in developer's guide](https://www.sweethome3d.com/?p=4964) — SH3D
* [Sweet Home 3D 5.3 notes](https://sweethome3d.com/blog/2016/11/18/sweet_home_3d_5_3.html) — `Home.xml` in `.sh3d` files
* [Is SunFlow limited in Sweet Home 3D?](https://www.sweethome3d.com/support/forum/printthread_thread,8444_printall,yes) — SH3D forum, 2018
* [YafaRay rendering plug-in thread](https://www.sweethome3d.com/support/forum/viewthread_thread,9678_offset,0) and [Photo-video rendering plug-in post](https://www.sweethome3d.com/support/forum/printpost_post,55856) — SH3D forum
* [Cycles Hydra render delegate feedback](https://devtalk.blender.org/t/cycles-hydra-render-delegate-and-usd-feedback/24075?page=2) — Blender devtalk
* [OpenPBR launch](https://www.cgchannel.com/2024/06/aswf-adobe-autodesk-launch-openpbr) — CG Channel, Jun 2024
* [glTF extension registry](https://wallabyway.github.io/Khronos-glTF-repo-GHPages-test/extensions/README.html) — Khronos (mirror)
* [AWS g6.xlarge pricing](https://calculator.holori.com/aws/ec2/g6.xlarge/us-east-1) — Holori, us-east-1

- `SweetHome3D-7.6.1-src.zip` — Sweet Home 3D source supplied by Suhayb on 5 Nov 2026; all `file:line` references above
