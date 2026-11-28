# Import GLB furniture — design

Date: 28 Nov 2026. Status: **backlogged** as **BL-086** (Phase 3, P3, size M: about one plan) on Suhayb's word of 29 Nov
(“add the plan to backlog so we can work on it later”); builder check done (§11). Confirm the design with him when the
work is picked up, then write its plan. Frosted glass for all models is **BL-087** (§3 item 4). It is not in Phase 2's budget (lenses → gate dry run → one fix plan →
the gate) and starts only when Phase 3's design and budget include it, unless Suhayb moves it.

## 1. Intent

Suhayb wants to furnish his Sweet Home 3D (SH3D) homes with models from sites that offer **GLB** files (glTF 2.0
binary), then photograph them with Sunroom's GPU renderer. His first example is IKEA's product model of the RÖDALM frame
(§2.4). SH3D 7.6.1 cannot read GLB; today the only route is converting by hand in Blender or with a community script, then
zipping the OBJ, its MTL and textures and importing that.

The feature: **Furniture → Import GLB furniture…** picks a `.glb`, converts it to OBJ + MTL + textures in a ZIP, and
opens SH3D's own Import furniture wizard on that ZIP, so the rest (name, size, rotation, category, add to the catalog) is
SH3D's usual flow.

```
Furniture ▸ Import GLB furniture…
  ┌ Open ─────────────────────────────┐
  │ RÖDALM frame - oak effect (00566395).glb │  (*.glb)
  └───────────────────────────────────┘
        ↓  "Converting RÖDALM frame…" (a second or two; Cancel)
  SH3D's Import furniture wizard, model step, with the converted frame shown
        ↓  the usual steps: rotation, name and size, icon → Finish
```

## 2. What was found (28 Nov 2026)

### 2.1 SH3D cannot read glTF, and a plugin cannot add a loader

- The loaders are fixed: OBJ, DAE, 3DS and LWS (`vendor/.../j3d/ModelManager.java:922-925`); the import chooser accepts
  `.obj .lws .3ds .dae .zip .kmz` (`vendor/.../swing/FileContentManager.java:473-474`).
- SH3D's loader hook, the system property `com.eteks.sweethome3d.j3d.additionalLoaderClasses`, is read once in the
  singleton's constructor (`ModelManager.java:237-249`) and loads classes through SH3D's own class loader
  (`ModelManager.java:258`), which cannot see plugin classes. Not usable from a plugin without reflection hacks.
- An upstream patch was considered and dropped (§9.1).

### 2.2 Which SH3D format carries the most material data

| Format | Material data SH3D reads | Not read |
|---|---|---|
| OBJ + MTL (`j3d/OBJLoader.java:1669-1790`) | `Kd` `Ka` colours, `Ks` `Ns` gloss (Ns clamped to [1, 128], :1706-1708), `d` transparency, `illum` (0 turns lighting off, :1748-1758), **`Ni` index of refraction**, one colour texture `map_Kd` | `Ke`, bump, specular, opacity maps |
| DAE (`j3d/DAELoader.java:770-810`) | colours with alpha, gloss, transparency, one colour texture, emission colour, double-sided only under three vendor `extra` profiles | index of refraction, all maps but colour |
| 3DS (`j3d/Max3DSLoader.java:1100-1124`) | colours, gloss, transparency, two-sided, one texture | the rest (65,535 vertices per mesh) |
| LWS | Sun's old LightWave loader, basic colours | — |

Sunroom's exporter reads only colour, gloss, transparency, the texture, and OBJ's `Ni`
(`plugin/.../exporter/MaterialInput.java:116-148`), which becomes the glass's IOR (`MaterialMapper.java:182-193`).
DAE's emission is never read. **OBJ + MTL is the target.** Other facts the design relies on:

- Shape names come from OBJ group names; names starting `sweethome3d_` are special (window panes, mirrors, lights,
  `ModelManager.java:131-143`).
- **A textured shape's colour is reset to white** (`ModelManager.java:1470-1483`: `MODULATE`, then the diffuse and
  ambient colours set to the default material's white, because OBJLoader sets no texture attributes); the exporter
  relies on it (`MaterialMapper.java:165-172`). So an MTL `Kd` never tints a texture: a glTF `baseColorFactor` on a
  textured material must be baked into the pixels (§6.3).
- **MTL colours are sRGB:** the exporter linearises `Kd` and `Ks` (`MaterialMapper.java:160, 184, 203`,
  `AxisConvention.lin`). glTF factors are linear, so the converter encodes them to sRGB.
- **The renderer's gloss layer is `sqrt(Ks) / 2`** per channel, of the linearised `Ks` (SunFlow's uber,
  `render-core/sunroom_render/materials.py:23-25, 53`).
- **Any untextured material with some transparency becomes the glass case** (`MaterialMapper.java:89-90`), clear and
  smooth (roughness 0), tinted by its colour.
- The exporter's gloss: Java 3D shininess `s` → roughness via SunFlow's glossiness (`MaterialMapper.java:126-134`).
  SH3D's clamp `s ≤ 128` means **no opaque material can come out smoother than roughness 0.2096**, and `s ≤ 1` is matte
  (roughness 1, :127-128), so roughness between 0.9036 and 1 comes out as 1. Glass is exempt: the glass case uses
  roughness 0 (`MaterialMapper.java:192`).
- Double-sided: OBJ has no flag, but the exporter already merges a triangle and its reversed duplicate into one
  double-sided face (rule G6, `exporter/TriangleDeduplicator.java`, `ExtractedPrimitive.java:64`).

### 2.3 The renderer's Python already has most of what is needed

- `render-core` runs Python 3.13 with Pillow 13.0.0 pinned (`render-core/pyproject.toml:12-17`). Pillow's WebP support
  is on: it decoded the sample's two WebP textures (1024 × 1024 RGB) and its JPEG (858 × 858).
- `render-core/sunroom_render/glb.py` already reads GLB containers (written for Sunroom's own exports).
- **DracoPy 2.2.0** (Apache-2.0, a wrapper around Google's Draco decoder) has `cp313` wheels for `win_amd64` and
  `manylinux x86_64` on PyPI (checked 28 Nov). Decoding the sample with it is **not yet tried**: it needs the install.
- The plugin starts the renderer as the venv's `python -X utf8 -m sunroom_render` (`plugin/.../sidecar/RendererCommand.java:30`,
  located by `RendererCommand.locate`, :50).

### 2.4 The sample: IKEA RÖDALM frame, oak effect (00566395)

- 111 KB, generator `glTF-Transform v4.1.0`, IKEA metadata in `extras` ("Copyright Inter IKEA Systems B.V. 2023").
- `extensionsRequired: ["EXT_texture_webp", "KHR_draco_mesh_compression"]`: without both decoders the file cannot be read.
  IKEA's other models are likely made the same way.
- One node, one mesh, two primitives, 1,337 triangles; 0.318 × 0.032 × 0.418 m, lying face up (thin along Y).
- Material 0, the oak frame: WebP base-colour texture, plus one WebP texture holding occlusion, roughness and metalness.
- Material 1, the pane: `BLEND`, base colour 0.68 grey at alpha 0.1, roughness 0.0098, metallic 0, a JPEG normal map, no
  base-colour texture.

## 3. Decided with Suhayb (28 Nov 2026)

1. **A converter, not native GLB in SH3D** ("Converter is our solution"), after reading how SH3D's maintainer handles
   outside patches (§9.1).
2. **Decoding lives in Python alongside the renderer** (his pick "1" of two, §9.3).
3. From his sample: **Draco geometry and WebP textures are must-haves**, not refusals.
4. **Translucent materials keep the exporter's rule** (his pick, of three, after the builder check): an untextured
   translucent material renders as clear, smooth glass tinted by its colour, exactly as SH3D's own catalog models do, so
   a frosted shade or tinted plastic from a GLB comes out clear. Frosted glass for all models is a separate backlog item
   for the look work, not part of this feature. The other two options were: the converter steering non-glass materials
   out of the glass case with a one-texel texture (a heuristic that can misjudge real glass), or rough glass in the
   exporter now (changes existing homes' look).

Claude's call, explained to him on 28 Nov and not objected to: the target is OBJ + MTL + textures in a ZIP (§2.2).

## 4. Goals, non-goals, anti-goals

**Goals**

1. A `.glb` from a typical product site (IKEA's Draco + WebP files first; plain uncompressed GLBs such as Sketchfab's
   downloads too) imports in a few clicks, ending in SH3D's own wizard.
2. True size: the wizard shows the model's real size in centimetres.
3. Materials keep what SH3D can hold: colour and colour texture, transparency, cut-outs, gloss, double-sided faces, and
   glass that renders as glass in GPU Photo (with the file's IOR when it states one).
4. A saved home holds only OBJ, so it opens in any SH3D without the plugin.
5. A file that cannot be converted is refused with a message naming the reason in plain words.

**Non-goals (first version)**

- Normal, occlusion, emission and metal/roughness maps as maps (they are averaged or dropped, §6.3).
- Animation, skins, morph targets (the rest pose is used), and the file's cameras and lights.
- Splitting a multi-object GLB into several pieces of furniture: it imports as one piece.
- `.gltf` with side files, `.usdz`, `.vrm`; KTX2/Basis textures; meshopt compression (refused, §6.4).
- Choosing the orientation: the wizard's rotation step does that (the sample lies face up).
- An upstream patch to SH3D.

**Anti-goals** (failure even if it works)

- A home that does not open, or shows a missing model, in SH3D without Sunroom.
- SH3D freezing while a file converts (conversion runs off the event thread, CLAUDE.md hard rule 4).
- Any change to how existing homes export or render.
- A dialog on every import listing what was approximated: IKEA files would always trigger it.

## 5. Constraints

- CLAUDE.md hard rules: `vendor/` is read-only; Java 3D stays in the `exporter` package (the import side needs none: it
  calls `FurnitureController.importFurniture(String modelName)`, `vendor/.../viewcontroller/FurnitureController.java:1191`,
  reached through `Plugin.getHomeController()` and `HomeController.getFurnitureController()`, `HomeController.java:417`);
  SH3D objects read on the event thread; every non-obvious choice in `docs/decisions.md`.
- **No runtime dependencies in the `.sh3p`** (`docs/decisions.md:324`): kept, because all decoding is in Python.
- The renderer's pins are one set for Windows and WSL (`requirements-windows.txt` = `pyproject.toml`): `DracoPy==2.2.0` goes
  into both, recorded in `docs/decisions.md`.
- Import needs the renderer installed, as GPU Photo does. Without it, the action says so and how to set it up.
- `render-core` will later be the cloud worker: the converter is a separate module and command, not a message of the
  render protocol (`docs/protocol-v1.md` is unchanged).
- **IKEA's files are copyrighted: never commit them.** Tests build their own GLBs (DracoPy encodes, Pillow writes WebP);
  the IKEA file is used only in the manual check on Suhayb's machine.
- Requirements: Claude does not edit the requirements workbook; new IDs are proposed in `docs/requirements/review.md` (§7).

## 6. The design

### 6.1 Plugin side (Java)

- A new `PluginAction`, **Import GLB furniture…**, in SH3D's Furniture menu (next to Import furniture…), enabled whenever
  a home is open.
- It shows a file chooser filtered to `*.glb` that remembers the last folder.
- Off the event thread, it runs the venv's python as `RendererCommand` does, with module `sunroom_render.glb_import`:
  `python -X utf8 -m sunroom_render.glb_import <file.glb> <output folder>`. A small modal progress dialog with Cancel shows
  while it runs; Cancel kills the process.
- The output folder is a new one per import under Sunroom's local data folder, next to `exports`:
  `%LOCALAPPDATA%\Sunroom\imports\<glb name>-<yyyyMMdd-HHmmss>\` (the same pattern as exports, `docs/decisions.md:223`).
  It is not deleted after import (see §10 and §12).
- The converter prints one JSON line on stdout (§6.5). On `ok`, the action calls `importFurniture(<zip path>)` on the event
  thread and SH3D's wizard takes over. On an error, a message dialog shows the converter's `message`, and the full report
  goes to the renderer's log.

### 6.2 Converter: reading the GLB (Python, `sunroom_render/glb_import.py`)

- **Container and accessors:** GLB header and chunks (reuse or extend `glb.py`); every component type, normalized
  integers, `byteStride`, sparse accessors.
- **Extensions:** convert only when every entry of `extensionsRequired` is supported: `KHR_draco_mesh_compression`
  (DracoPy, attributes matched by the extension's attribute ids), `EXT_texture_webp` (Pillow), `KHR_mesh_quantization`
  (dequantize), `KHR_texture_transform` (baked into UVs). Optional extensions that are not supported are ignored and
  reported, except those §6.3 maps.
- **Scene:** the file's `scene` (else scene 0). Walk the nodes, compose each node's TRS or matrix, bake it into positions;
  normals by the inverse transpose; a negative determinant reverses the winding. A mesh used by several nodes is written
  once per use. Skins and morph targets: the mesh as authored (rest pose). Cameras and lights are skipped.
- **Primitives:** triangles, strips and fans become triangles; points and lines are skipped and reported. Missing normals
  are computed flat, as the glTF spec says.
- **UVs:** `TEXCOORD_n` named by the base-colour texture (usually 0); `v' = 1 − v` (glTF's origin is top-left).
- **Units and axes:** metres × 100 → centimetres. glTF and SH3D models are both Y-up: no axis change.

### 6.3 Converter: materials (glTF → MTL)

| glTF | MTL | Notes |
|---|---|---|
| `baseColorFactor.rgb`, untextured | `Kd` = sRGB(factor × (1 − m)) | Every MTL colour is written sRGB-encoded (§2.2) |
| `baseColorTexture` | `map_Kd` (with `Kd 1 1 1`) | PNG and JPEG copied as they are when nothing below changes their pixels; otherwise, and for WebP, re-encoded: JPEG (quality 95) without alpha, PNG with alpha |
| `baseColorFactor` ≠ white on a textured material, or metallic `m` > 0 | baked into the texture's pixels | Each texel × factor × (1 − m), in linear light; one written file per (image, factor, m). SH3D cannot tint a texture (§2.2) |
| `alphaMode OPAQUE` | `d 1` | Texture alpha removed (written RGB): glTF ignores it in OPAQUE mode, SH3D would not |
| `alphaMode MASK` | `d 1`, texture alpha kept | Alpha thresholded to 0 or 255 at `alphaCutoff` (default 0.5): SH3D has no cutoff |
| `alphaMode BLEND` | `d` = base alpha, texture alpha kept | |
| `KHR_materials_transmission` | `d` = min(alpha, 1 − transmission) | |
| any `d` below 0.1 | `d 0.1` | A floor: at `d 0` SH3D draws the shape fully transparent (invisible in its 3D view, the wizard's preview and the icon). 0.1 is IKEA's own pane value |
| `KHR_materials_ior` | `Ni` | Only when the file states an IOR; else the exporter's default glass IOR (TH-12) applies |
| roughness `r` (factor × mean of the texture's G channel) | `Ns` = clamp(5^(log10(2/r⁴ − 2)), 1, 128), `illum 2` | The exact inverse of the exporter's mapping (§2.2): `r` from 0.2096 to 0.9036, and 1, survive the round trip; smoother clamps to 0.2096, rougher becomes matte |
| metallic `m` (factor × mean of the B channel) | `Ks` = sRGB(min(1, (2 · F0)²)), F0 = mix(0.04, base, m) per channel | `base` is the linear base colour: the factor, times the texture's mean colour when textured. `(2 · F0)²` inverts the renderer's `sqrt(Ks) / 2`, so its gloss layer comes out at F0 (0.04 for a plain dielectric). A metal's colour moves into its gloss, capped at 0.5 by that layer: an approximation, since SH3D has no metal model |
| `KHR_materials_unlit` | `illum 0` | Lighting off in SH3D; the exporter's unlit case |
| `doubleSided: true` | each triangle written twice, the second reversed with negated normals | SH3D shows both sides; the exporter's G6 merges them back |
| normal, occlusion, emissive maps; `emissiveFactor`; `COLOR_0`; other `KHR_materials_*` | — | Dropped and reported. A GLB's glow does not light the room: lights stay SH3D's own |

Sample, as converted: the frame becomes `Kd 1 1 1` and `map_Kd` (JPEG from the WebP; its pixels are baked only if the
mean metalness is above 0), with `Ns`/`Ks` from the means of its roughness and metalness texture. The pane becomes
`Kd 0.84 0.84 0.84` (sRGB of its linear 0.68), `d 0.1`, no `Ni` (the file states none), `Ns 128` (its roughness 0.0098
clamps), `Ks` from F0 0.04. In GPU Photo that is the exporter's glass case (no texture, transparent) at TH-12's IOR; its
normal map is dropped.

**Names:** material and group names come from the glTF names, made ASCII-safe and unique. A name that would start with
`sweethome3d_` gets a `glb_` prefix, so a file cannot pose as a window pane or mirror. Files inside the ZIP use ASCII
names (`model.obj`, `model.mtl`, `textures/t0.jpg`, …). The ZIP itself is named after the GLB, so the wizard's default
name reads `RÖDALM frame - oak effect (00566395)`.

### 6.4 Refusals (plain-words messages)

| Case | Message, in substance |
|---|---|
| Not a GLB, or a broken one | "This file is not a GLB model, or it is damaged." |
| A required extension not supported (KTX2/Basis, meshopt, AVIF, …) | "This model uses KTX2 textures, which Sunroom can't read yet." (the feature named) |
| No triangles in the default scene | "This file contains no surfaces to import." |
| Renderer not installed | "Import GLB furniture needs the Sunroom renderer, the same one GPU Photo uses." plus the setup pointer |
| The installed renderer predates the converter (python reports no module `sunroom_render.glb_import`) | "Your Sunroom renderer is too old for GLB import: update it." |
| The converter crashed | "The conversion failed." plus the log's path |

### 6.5 The converter's report (one JSON line on stdout; exit 0 on ok, 1 on error)

```json
{"ok": true, "zip": "C:\\...\\RÖDALM frame - oak effect (00566395).zip",
 "triangles": 1337, "materials": 2, "sizeCm": [31.8, 3.2, 41.8],
 "dropped": ["normal map (material SimplygonCastMaterial)", "occlusion map (material SimplygonCastMaterial_8)"]}
{"ok": false, "error": "unsupported-extension", "message": "This model uses KTX2 textures, which Sunroom can't read yet."}
```

`error` codes: `not-glb`, `unsupported-extension`, `empty`, `internal`.

### 6.6 Checks

- **render-core pytest**, with GLBs built in the tests: plain triangles; strips and fans; a Draco-compressed mesh; WebP
  with and without alpha; OPAQUE, MASK and BLEND; transmission + IOR; double-sided; node hierarchies with scale, rotation
  and a mirror; quantized attributes; a texture transform; each refusal. Assertions read the written OBJ/MTL back (vertex
  counts, the `v' = 1 − v` flip, cm sizes, every MTL value of §6.3, the reversed duplicates).
- **Round trip:** a script in `render-core/tools/` runs the converter on the synthetic test GLBs and writes their
  OBJ/MTL/texture output as small fixtures under `plugin/src/test/resources/glb-import/` (committed; synthetic, so no
  licence issue; rerun when the converter changes, and a pytest fails if they are stale). A plugin `windowsTest` (Java 3D
  nodes run only there, CLAUDE.md Commands) loads them through SH3D's own `OBJLoader` and runs the exporter's
  `MaterialInput`/`MaterialMapper`. It checks a stated roughness between 0.21 and 0.90 comes back within 0.01, a linear
  colour comes back within 0.005 after the sRGB round trip, the specular layer comes out at F0, a tinted texture's pixels
  carry the tint, and the pane comes out as the glass case. The Windows renderer does not need DracoPy for this test.
- **Plugin unit tests:** the command line, the report parsing, the error dialogs' text.
- **Manual check on Windows** (Suhayb's verdict, a page with whole frames, not crops): the IKEA frame imported,
  hung on a wall in a golden scene, plus the two other IKEA files Suhayb downloaded (a cot: plain GLB with PNG textures
  and a textured BLEND material; a sofa-bed: Draco + WebP). (a) SH3D's 3D view, (b) GPU Photo, (c) the home saved, then
  opened in SH3D with the plugin removed. Questions, multiple choice: the oak reads as oak; the pane reads as glass; the size matches IKEA's
  30 × 40 cm frame; the home opens and shows the frame without the plugin.

## 7. Documents and requirements to change

- `docs/requirements/review.md`: propose **UC-43 "Import a GLB model as furniture"** with AC-43-1 (a Draco + WebP GLB
  imports and ends in SH3D's wizard), AC-43-2 (size in cm equals the GLB's bounds × 100), AC-43-3 (a BLEND untextured
  pane renders as glass in GPU Photo), AC-43-4 (double-sided faces show from both sides), AC-43-5 (a saved home opens
  without the plugin and shows the model), AC-43-6 (an unsupported required extension is refused, naming it). Suhayb
  adds them to the workbook; tests carry these IDs.
- `docs/decisions.md`: DracoPy as a renderer dependency; OBJ as the target; the §6.3 mappings (WebP → JPEG/PNG, the
  roughness inverse, metal into `Ks`); the imports folder; refusals.
- A new `docs/glb-import.md`: what is mapped, approximated, dropped and refused (the user's reference, the source of
  §6.3 and §6.4 once built).
- `docs/backlog.html`: done 29 Nov: BL-086 (this feature; `reqs` gains UC-43 once proposed) and BL-087 (frosted
  glass for all models, look work). The roadmap is unchanged: Phase 3's design decides whether BL-086 becomes one of its plans.

## 8. Done condition

All pytest and plugin tests pass, both green on WSL and Windows. The IKEA sample converts on Windows and the four
manual-check questions are answered "yes" by Suhayb. The documents of §7 are updated.

## 9. Approaches considered

### 9.1 Native GLB in SH3D, a converter, or converting by hand (Suhayb's pick: the converter)

1. **A patch to SH3D** adding a glTF loader. SH3D is developed alone by Emmanuel Puybaret on SourceForge (SVN; no pull
   requests). Patches go to a feature-request ticket; he keeps "the right to integrate your patches or not", asks
   contributors to give up their copyright, and says "breaking existing API is not an option". He wants broad testing,
   and he often points contributors to plug-ins. A GLB in a home would also need his JavaScript port (Sweet Home 3D
   online) to read it. The wait is out of our hands, and homes would need a newer SH3D. Dropped.
2. **A plugin converter** (chosen): works on the 7.6 Suhayb runs now, and homes stay plain OBJ.
3. **By hand** (Blender or the community GLB-to-OBJ script, then zip): no code, but manual each time and the scale is a
   guess.

### 9.2 Target format (Claude's call: OBJ + MTL)

OBJ is the only format whose material data SH3D and the exporter fully use, including the IOR (§2.2). DAE adds only
emission (unread by the exporter) and needs vendor `extra` profiles for double-sided. 3DS and LWS hold less.

### 9.3 Where decoding lives (Suhayb's pick: Python alongside the renderer)

1. **Python in `render-core`** (chosen): Pillow (already pinned) reads WebP; DracoPy wraps Google's own decoder; a GLB
   reader exists; the `.sh3p` stays dependency-free. Cost: import needs the renderer installed.
2. **Java in the plugin:** works without the renderer, but needs a WebP reader (TwelveMonkeys or jwebp) and a Draco
   decoder. The one Java lead, Openize.Drako, could not be confirmed to handle glTF's Draco. It also breaks the
   no-dependency decision.
3. **Blender or glTF-Transform called from the plugin:** too heavy to ship and start for each import. Dropped.

## 10. Left to the builder

- Whether `glb.py` is extended or the converter has its own reader (keep the render path's behaviour identical).
- Whether SH3D copies the model into the home or its temporary files at import, or keeps reading our ZIP until the
  home is saved. Read `ImportedFurnitureWizardController` and `HomeFurnitureGroup`/`Content` handling and record the
  answer. If it keeps reading the ZIP, the imports folder must stay until the home is saved (then a clean-up becomes a
  backlog item).
- How the plugin sets its action's menu to SH3D's Furniture menu (the `MENU` property, as GPU Photo uses Tools).
- The exact wording of the messages, within §6.4's substance.
- Large models: whether to warn above a triangle count (none in the first version unless the builder finds SH3D
  struggles, §12).

## 11. Builder check (28 Nov 2026)

A fresh reader planned from the draft; each item, checked in the code, and how it was taken:

1. **`Kd` does not tint a texture** (the draft said it did): SH3D resets a textured shape's colour to white. Taken:
   factor and metal darkening are baked into the pixels (§2.2, §6.3). Claude's call: it is what glTF's colour means, and
   product sites rarely set a factor, so most textures keep their original bytes.
2. **sRGB or linear in the MTL:** the draft did not say. Taken: sRGB-encoded, since the exporter linearises; `Ks`
   inverts the renderer's `sqrt(Ks) / 2` so the gloss layer lands at glTF's F0 (Claude's call; §6.3).
3. **`d` reaching 0** makes a shape invisible in SH3D. Taken: a floor of 0.1 (Claude's call). **Every untextured
   translucent material becoming clear glass** went to Suhayb: he kept the exporter's rule (§3 item 4).
4. **How the round-trip test gets its OBJ:** Java 3D runs only in `windowsTest`s. Taken: committed synthetic fixtures
   written by the converter, read by a `windowsTest` (Claude's call; §6.6).
5. **The roughness round trip** only holds from 0.2096 to 0.9036 (and 1). Corrected in §2.2, §6.3 and §6.6.
6. **BL-084 is taken.** The item takes the next free id when written.
7. **An old renderer** without the converter would read as a crash. Taken: its own message (§6.4); which renderer
   version ships the converter is the plan's call.

Confirmed by the reader: the cited lines in `ModelManager`, `FileContentManager`, `RendererCommand` and `pyproject.toml`;
the `Ns` inverse; DracoPy 2.2.0's `cp313` wheels and its `get_attribute_by_unique_id`, which matches the sample's
attribute ids directly.

## 12. Risks

- **DracoPy on the sample is untried.** The plan's first task installs it and decodes the RÖDALM file; if attribute ids
  cannot be matched, map by attribute type.
- **SH3D may keep reading the ZIP until the home is saved** (§10). Deleting the imports folder early would break
  furniture.
- **Gloss is approximate.** Metal and roughness maps become one value per material, and opaque surfaces cannot be
  smoother than roughness 0.21 through SH3D. Lacquer or polished metal can look duller than on the source site.
- **Heavy models:** scanned or high-poly GLBs (a million triangles or more) may make SH3D's 3D view slow; the report
  states the triangle count.
- **Licences:** a site's models keep that site's terms (IKEA's carry "Copyright Inter IKEA Systems B.V."). The converter
  does not change them; such files are never committed, and anything that later redistributes models (the cloud service)
  must check them.
