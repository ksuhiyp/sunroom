# Phase 1 · Plan 2: the exporter (SH3D home → scene package) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The Sunroom plugin turns the open home into a scene-contract package (`scene.glb` + `scene.sh3d_render.json`) that passes the glTF validator and the schema, holds the geometry rules, and renders with the Plan 1 renderer; **Tools → Export Render Scene…** writes one.

**Architecture:** Package `sh3dgpu.exporter` (the only package touching Java 3D, CLAUDE.md rule 3). On the Swing thread `HomeSnapshot` clones the home; off it, `SceneExporter` builds SH3D's photo scene graph item by item (`PhotoObjectFactory`), walks it (`SceneGraphWalker`, `GeometryExtractor`), maps materials, camera, sun and point lights, and streams a `.glb` (`GlbWriter`) plus the JSON (`RenderJsonWriter`). Pure logic is unit-tested in WSL with Gradle; anything that builds a Java 3D node is tested by JUnit running inside SH3D's own Java on Windows (`windowsTest`), because Java 3D refuses headless mode (Phase 0; re-checked 17 Nov: `new BranchGroup()` → `HeadlessException`, while `Transform3D`, vecmath and SH3D model classes load fine).

**Tech Stack:** Java 8 bytecode (JDK 11 toolchain, `--release 8`), Gradle 9.9.1 on Temurin 21, JUnit 5.14.4 + `junit-platform-console-standalone` 1.14.4, Jackson (tests only); SH3D 7.6.1 runtime `C:\Program Files\Sweet Home 3D\runtime\bin\javaw.exe` (Zulu 11.0.18); Khronos `gltf-validator` 2.0.0-dev.3.10 (npm, project-local) on Node 24 (user-local nvm); `.venv` Python with `jsonschema`.

**Spec:** `docs/superpowers/specs/2026-11-16-phase1-first-gpu-image-design.md` (§3 goal 1, §6.1 Exporter, §7 M2, §8). Also `docs/scene-contract.md` (the binding format), `schema/sh3d_render.schema.json`, `docs/audit/sunflow-tuning.md` (rules G1–G20 with verified `vendor/` lines), `docs/decisions.md` P-001 (class list), carries in `docs/superpowers/plans/2026-11-17-phase1-plan1-backlog.md`.

Plan 3 (GPU Photo dialog and renderer client) consumes `SceneExporter` from Task 7.

**Status:** approved by Suhayb on 17 Nov 2026, including the rulings below and the project-local `npm ci` of `gltf-validator`. Execution: subagent-driven, on its own branch in a worktree; merge only with Suhayb's OK.

## Global Constraints

- Bytecode `--release 8`; no runtime dependencies in the `.sh3p` (P-001): JSON and GLB writers are hand-written.
- `javax.media.j3d` / `javax.vecmath` / `com.eteks.sweethome3d.j3d` imports only in `sh3dgpu.exporter` (CLAUDE.md rule 3). Never edit `vendor/`.
- File header `// SPDX-License-Identifier: GPL-2.0-or-later`. Every copied SH3D method cites its source as `vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/<path>:<lines>` (GPL attribution). Search `vendor/` with `grep -a` (ISO-8859-1).
- Thresholds (`TH-11`, `TH-12`, `TH-14`, `TH-25`) come only from `config/thresholds.json`; tuning values (`lightUnits.*`, `roughnessFloor`, `presets.*`) only from `config/tunables.json`; both packed into the `.sh3p` at build time. Values copied from SH3D's own source (ground 1E7 cm lowered 0.1 cm, default source radius 3.25 cm, focus 250 cm / lens radius 1 cm, turbidity 6, 63° default FOV) are named constants carrying their `vendor/` citation. Tests read expected config values from the same JSON files, never literals.
- Model objects are read on the Swing event thread only (`HomeSnapshot`); building and walking Java 3D nodes and writing files happen off it (CLAUDE.md rule 4).
- Contract frame C: metres, Z-up: `X = x/100, Y = −z/100, Z = y/100` from Java 3D (cm, Y-up). Node 0 is the root `SH3D_world` with rotation exactly `[-0.70710678, 0, 0, 0.70710678]`; node 1 the camera; node 2 the ground (`extras.sh3d.id = "sh3d:ground"`). All vertex data, lights and the camera under the root are in C; colours are linear: `lin(c) = c ≤ 0.04045 ? c/12.92 : ((c+0.055)/1.055)^2.4`.
- glTF: `TRIANGLES` only; indices `UNSIGNED_INT`; `POSITION`, `NORMAL`, `TEXCOORD_0` as `FLOAT`; every `POSITION` accessor has exact `min`/`max`; normals unit length; images embedded as PNG or JPEG with `mimeType`; `extensionsUsed` = exactly the extensions present; `extensionsRequired` absent; validator errors ≤ `TH-14` (0).
- Windows tests run in SH3D's own runtime with its launcher's options: `-Xmx2048m` (`install/windows/installerLaunch4j-x64.xml:53`), `-Djava.library.path=<install>\lib\java3d-1.6`, `-Djogamp.gluegen.UseTempJarCache=false`, `-Djava.locale.providers=COMPAT,SPI`; never `-Djava.awt.headless=true`. WSL unit tests run with `java.awt.headless=true`, so an accidental Java 3D node fails loudly.
- Tests that prove a criterion carry `@Tag("AC-xx-n")` and the AC id in the method name. Commits are small and name their AC/G ids.

## Review Focus

1. **Non-ASCII names:** a home called `Maison d'été` exported into a folder `jöb Ω 1`: files written, JSON UTF-8, `gltf.uri` = `scene.glb`, the renderer reads it (Task 7 Windows test, Task 8 render).
2. **Resized and mirrored furniture** (non-uniform scale, `modelMirrored`): normals stay unit length and face outwards; winding stays outward (Task 3 unit test, Task 4 Windows test).
3. **A hidden level** holding walls, a sofa and a lit lamp: nothing from it is exported, including its point lights (G15; Task 7 Windows test).
4. **The largest golden home under SH3D's 2 GB heap:** binary data streams to a temp file, never one in-memory buffer (Task 2 design, Task 8 run with `-Xmx2048m`).
5. **An empty home at night with the aerial camera** (no walls, no lights): a valid package with ground only, sun off, `sky.mode = "none"` (Task 7 Windows test).

## Rulings in this plan (Suhayb: check while reading)

- **Phase 1 scope inside the contract** (design §3/§6.1): `lights.mesh` and `lights.area` are written as empty arrays; light-source shapes (G10) export as ordinary materials, fully transparent ones are skipped; both counted. No sky-texture map (G11 is Phase 2): `sky.mode` is `physical` by day, `none` at night. 3D labels and polylines are skipped and counted under `D1` (the schema's object types have no slot for them; rare in photos).
- **Normals** are transformed with the inverse transpose and normalised (SH3D transforms them like positions, APR:336–342, which bends them under non-uniform scale; glTF requires unit normals). An array with any NaN or zero-length normal is dropped whole (G8, extended).
- **UVs:** Java 3D `t` runs up, glTF `v` runs down: `v = 1 − t`, after G14 generation and the baked texture transform.
- **Textures:** the original file bytes are embedded when the texture's user data is a URL to PNG or JPEG bytes (no re-encoding, smaller `.glb`); otherwise the decoded image is encoded as PNG. A texture counts as having alpha only if some pixel has alpha < 255. One glTF image per Java 3D `Texture` object.
- **Package names:** `scene.glb` + `scene.sh3d_render.json`; the folder carries the home name. Export Render Scene… defaults to `%LOCALAPPDATA%\Sunroom\exports\<home>-<yyyyMMdd-HHmmss>\`.
- **Tests on Windows** use a JUnit console launcher run by SH3D's `javaw.exe` from WSL (as Phase 0 ran SH3D code there). **Validator:** `gltf-validator` 2.0.0-dev.3.10 installed with `npm ci` into `plugin/tools/gltf-validator/node_modules` (project-local, lockfile committed); approving this plan approves that install (the classifier refused an unplanned `npm install` during Plan 1).

---

### Task 1: Build plumbing: packed config, WSL unit tests, Windows test runner

**Files:**
- Modify: `plugin/build.gradle.kts`, `.gitignore`, `CLAUDE.md` (Commands rows “Plugin unit tests”, “Plugin tests on Windows”)
- Create: `plugin/src/main/java/sh3dgpu/exporter/ExportConfig.java`, `plugin/src/test/java/sh3dgpu/exporter/ExportConfigTest.java`, `plugin/src/windowsTest/java/sh3dgpu/exporter/WindowsRunnerTest.java`, `plugin/tools/windows_test.sh`

**Interfaces:**
- Produces: `ExportConfig.load()` reads resource `/sh3dgpu/exporter/config.properties`; `double threshold(String id)`, `String thresholdText(String id)`, `double tunable(String key)` with dotted keys (`lightUnits.kPoint_W`, `roughnessFloor`, `presets.draft.haltSamples`, …); unknown key → `IllegalStateException` naming it.
- Produces: Gradle `test` (WSL, JUnit 5, headless, `testImplementation(sh3d)`, system property `sunroom.configDir` = `../config`); source set `windowsTest` (main output + sh3d + JUnit + Jackson); task `windowsTest` → `plugin/tools/windows_test.sh`; `build` runs `test` and `integrationTest`, not `windowsTest`.
- Produces: `windows_test.sh [--select CLASS]`: stages the windowsTest runtime classpath, the plugin classes and the console launcher into `%TEMP%\sunroom-wintest\` (ASCII path, copied, not UNC), runs `runtime\bin\javaw.exe` with the Global Constraints options, classpath `<install>\lib\*;<install>\lib\java3d-1.6\*;<staged>`, `ConsoleLauncher execute --scan-classpath --reports-dir`, and system properties `sunroom.golden` (staged copy of `golden/scenes/`) and `sunroom.out` (staged output folder); copies reports to `plugin/build/test-results/windowsTest/` and outputs to `plugin/build/windows-out/`; exits with the launcher's code and prints the test summary from the XML.

- [ ] **Step 1:** Write `ExportConfigTest`: every `TH-xx` in `config/thresholds.json` and every leaf of `config/tunables.json` (read with Jackson from `sunroom.configDir`) equals `ExportConfig.load()`'s value; an unknown key throws. Run `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew test` → fails (class missing).
- [ ] **Step 2:** In `processResources`, generate `sh3dgpu/exporter/config.properties` from both JSON files with `groovy.json.JsonSlurper` (thresholds as `TH-xx=<value>`, tunables flattened with dots); declare both files as task inputs. Implement `ExportConfig`. Run `./gradlew test` → passes.
- [ ] **Step 3:** Write `WindowsRunnerTest`: builds `new Object3DBranchFactory().createObject3D(home, wall, true)` for one 500 × 10 × 250 cm wall and asserts it has at least one `Shape3D` child; asserts `GraphicsEnvironment.isHeadless()` is false. Write `windows_test.sh` and the `windowsTest` source set and task. Run `./gradlew windowsTest` → 1 test passed, XML in `build/test-results/windowsTest/`.
- [ ] **Step 4:** Add the two CLAUDE.md rows and `.gitignore` lines (`plugin/tools/gltf-validator/node_modules/`). Commit: `Pack thresholds and tunables into the plugin; add WSL and Windows test runners`.

### Task 2: Contract frame, JSON writer, streaming GLB writer, validator tool

**Files:**
- Create: `exporter/AxisConvention.java`, `exporter/JsonWriter.java`, `exporter/GlbWriter.java`; tests `AxisConventionTest`, `JsonWriterTest`, `GlbWriterTest` (all under `plugin/src/{main,test}/java/sh3dgpu/`)
- Create: `plugin/tools/gltf-validator/package.json`, `package-lock.json`, `validate.mjs`; `plugin/tools/validate_package.py`
- Modify: `plugin/build.gradle.kts` (task `validateTestPackages`, part of `check`), `CLAUDE.md` (validator setup row)

**Interfaces:**
- Produces: `AxisConvention.toContract(double x, double y, double z) → double[3]` (J3D cm → C m), `directionToContract(...)` (no scale), `ROOT_ROTATION`, `lin(float)`, `lin(int rgb) → float[3]`.
- Produces: `JsonWriter.write(Object tree, Writer out)` for `Map` (insertion order), `List`, `String`, `Number`, `Boolean`, `null`; NaN or infinite numbers throw `IllegalArgumentException`; `float` values written via `Float.toString` semantics (shortest form that reads back to the same float).
- Produces: `GlbWriter(Path tempDir)`: `int positions(float[] xyz)` (accessor with exact `min`/`max`), `int normals(float[])`, `int uvs(float[])`, `int indices(int[])`, `int addImage(byte[] encoded, String mimeType)`, `int addTexture(int image)`, `int addMaterial(Map<String,Object>)` (identical maps share one index), `int addMesh(List<Map<String,Object>> primitives)`, `int addNode(Map<String,Object>)`, `int addCamera(Map<String,Object>)`, `int addPointLight(Map<String,Object>)`, `String write(Path glbFile)` → lowercase hex SHA-256 of the written file. `extensionsUsed` is built from the `extensions` keys of the materials and nodes given (`KHR_lights_punctual` when a light was added). Binary data goes to a temp file as it is added, each bufferView 4-byte aligned; `write` streams header, JSON chunk (space-padded) and BIN chunk (zero-padded) through a `DigestOutputStream`.
- Produces: `validate_package.py DIR...` → per package: validator error/warning counts, schema valid, `gltf.sha256` matches; one JSON report line per package; exit 1 if any package has errors > `TH-14` (read from `config/thresholds.json`), a schema error or a hash mismatch. `validate.mjs FILE...` prints the validator's JSON report per file.

- [ ] **Step 1:** Write `AxisConventionTest`: J3D (100, 250, −300) cm → C (1, 3, 2.5); a right-handed basis stays right-handed; `lin(0x80/255f)` = 0.2158605 (±1e-6); `lin(0xFFFFFF)` = (1, 1, 1); `ROOT_ROTATION` applied to C's +Z gives glTF +Y. Write `JsonWriterTest`: escaping of `"`, `\`, control characters and `é Ω`; NaN throws; `0.1f` writes `0.1`.
- [ ] **Step 2:** Write `GlbWriterTest`: one textured triangle with a material and a camera written to `build/test-packages/triangle/scene.glb` (with a hand-built `scene.sh3d_render.json` copied from `schema/examples/` and its `gltf` block filled in); asserts magic, version 2, total length, both chunk lengths multiples of 4, JSON padding 0x20, BIN padding 0x00, `POSITION` min/max equal the input, identical materials deduplicated, returned hash = SHA-256 of the file bytes.
- [ ] **Step 3:** Run `./gradlew test` → the three test classes fail. Implement the three classes. Run → pass.
- [ ] **Step 4:** Write the validator package (`"gltf-validator": "2.0.0-dev.3.10"`), run `npm ci --prefix plugin/tools/gltf-validator`, write `validate.mjs` and `validate_package.py` (finds `node` on `PATH`, else the newest `~/.nvm/versions/node/*/bin/node`; schema check with `jsonschema`'s Draft 2020-12 validator, as the CLAUDE.md command). Add Gradle `validateTestPackages` (runs `../.venv/bin/python tools/validate_package.py build/test-packages/*`). Run `./gradlew check` → `triangle` reports 0 errors, schema valid, hash ok.
- [ ] **Step 5:** Commit: `Add contract frame, JSON and streaming GLB writers, and package validator (AC-10-1)`.

### Task 3: Pure geometry rules: de-duplication, guards, normals, winding, UVs

**Files:**
- Create: `exporter/TriangleDeduplicator.java`, `exporter/GeometryGuards.java`, `exporter/MeshMath.java`, `exporter/ExportReport.java`; tests `TriangleDeduplicatorTest`, `GeometryGuardsTest`, `MeshMathTest`, `ExportReportTest`

**Interfaces:**
- Produces: `TriangleDeduplicator.dedupe(float[] positions, int[] indices) → Result` with `int[] indices()`, `int removedIdentical()`, `int removedReversed()`, `boolean doubleSided()` (= `removedReversed() > 0`). Equality copies `Triangle` (APR:459–505): exact float match of the identical triangle or any of the three rotations of the reversed one; same-winding rotations are **not** duplicates. Scope: one call per Java 3D geometry array (PR:891–895).
- Produces: `GeometryGuards.normalsUsable(float[])` (false if any component is NaN or any vector has zero length), `GeometryGuards.uvsUsable(float[])` (false if any value exceeds 1E9, as PR:1228–1250).
- Produces: `ExportReport.add(String rule, String counter, long n)`, `long get(String rule, String counter)`, `toMap()`; a rule key not matching `^[GTD][0-9]+$` throws (schema `exportReport`).
- Produces: `MeshMath.transformNormals(Transform3D, float[] normals, boolean backFaceNormalFlip)` (negate if flip, inverse transpose of the 3×3 part, normalise, in place), `MeshMath.reverseWinding(int[])` (G7, APR:336–342, 389–394, 439–444), `MeshMath.generatedUv(float x, float y, float z, Vector4f s, Vector4f t)` (APR:291–296), `MeshMath.textureTransform(Transform3D, float[] uvs)` (APR:353–366), `MeshMath.toGltfV(float[] uvs)` (`v = 1 − t`).

- [ ] **Step 1:** Write tests (tag `AC-10-2`): identical triangle removed; reversed triangle in each of 3 rotations removed and `doubleSided` true; same-winding rotation kept; a duplicate across two calls kept (per-array scope); one NaN normal → `normalsUsable` false, zero vector → false; UV 1.0000001E9 → `uvsUsable` false, 1E9 → true; a scale (2, 1, 0.5) transform turns normal (1, 1, 1)/√3 into the unit vector ∝ (0.5, 1, 2) (Review Focus 2); back-face flip negates first; `reverseWinding` of (0,1,2, 3,4,5) reverses each triangle (some rotation of (0,2,1) and of (3,5,4)); `toGltfV` maps t 0.25 → 0.75; `ExportReport` rejects key `X1` and sums repeated adds.
- [ ] **Step 2:** Run `./gradlew test` → fail. Implement, copying the APR/PR methods with their citations. Run → pass.
- [ ] **Step 3:** Commit: `Copy triangle de-duplication and geometry guards; normals by inverse transpose (G6, G7, G8, G14)`.

### Task 4: Scene graph walk and geometry extraction (Windows)

**Files:**
- Create: `exporter/PhotoObjectFactory.java`, `exporter/GroundBuilder.java`, `exporter/SceneGraphWalker.java`, `exporter/GeometryExtractor.java`, `exporter/ShapeState.java`, `exporter/ExtractedPrimitive.java`, `exporter/MaterialInput.java` (data only here; mapped in Task 5)
- Test: `plugin/src/windowsTest/java/sh3dgpu/exporter/SceneGraphWalkerWinTest.java`; resources `plugin/src/windowsTest/resources/models/box.obj`, `box.mtl`, `mirror.obj`, `hidden.obj` (+ `.mtl`)

**Interfaces:**
- Consumes: Task 3 `MeshMath`, `GeometryGuards`, `TriangleDeduplicator`, `ExportReport`; Task 2 `AxisConvention`.
- Produces: `new PhotoObjectFactory(boolean aerial)`: an `Object3DBranchFactory` with drawing mode off, rooms as `new Room3D(room, home, aerial, true)`, dimension lines → `null` (G2, APR:534–549). `GroundBuilder.build(Home) → Node`: `Ground3D(home, −5E6, −5E6, 1E7, 1E7, true)` under a −0.1 cm Y translation (G3, PR:258–264).
- Produces: `SceneGraphWalker.walk(Node, boolean ignoreTransparency, String[] lightSourceMaterialNames, Consumer<ExtractedPrimitive>, ExportReport)`: PR:708–800 with accumulated `Transform3D`s, `Link` → shared group; skips invisible shapes (`G5.invisibleShapes`) and transparency exactly 1 (`G5.transparentShapes`, or `G10.skippedInvisibleEmitters` for light-source shapes); light-source shapes otherwise ordinary (`G10.lightSourceShapes`); line geometry skipped (`D1.lineGeometries`).
- Produces: `ShapeState(int cullFace, boolean backFaceNormalFlip, TexCoordGeneration texCoordGeneration, Transform3D textureTransform, MaterialInput material)`, read from the shape's `Appearance` as PR:760–800 does.
- Produces: `GeometryExtractor.extract(GeometryArray, Transform3D, ShapeState) → ExtractedPrimitive` or `null` for lines: every array class of PR:840–1180 (indexed and plain triangles, quads, strips, fans), positions in C, `CULL_FRONT` → reversed winding (`G7.reversedGeometries`), normals per Task 3 or dropped (`G8.droppedNormalArrays`), UVs generated/transformed/flipped or dropped with the texture (`G8.droppedUvArrays`), de-duplicated (`G6.removedTriangles`, `G6.doubleSidedPrimitives`). `doubleSided` = `CULL_NONE` or a reversed duplicate removed.
- Produces: `ExtractedPrimitive(float[] positions, float[] normals|null, float[] uvs|null, int[] indices, boolean doubleSided, MaterialInput material)`; `MaterialInput` holds: item kind (`wall`, `room`, `ground`, `furniture`), mirror flag (shape name starts with `ModelManager.MIRROR_SHAPE_PREFIX`), has `Material`, lighting enabled, diffuse colour (0–1), shininess (1–128), transparency (0–1, 0 when `ignoreTransparency`), `ColoringAttributes` colour or null, optical density or null (`OBJMaterial`), `Texture` or null.

- [ ] **Step 1:** Write `SceneGraphWalkerWinTest` (tag `AC-10-2`), each on a home built in the test: a 500 × 10 × 250 cm wall → all positions within X 0..5, Z 0..2.5 (metres, Z-up); a 4 × 4 m room → a floor at Z = 0 and a ceiling for the observer camera, no ceiling with `aerial = true` (G2); the ground → bounds ±50 000 m, top Z = −0.001 (G3); a box piece and the same box with `setModelMirrored(true)` and width/depth/height 200/50/100 → every triangle's winding normal and every vertex normal points away from the box centre, normals unit length (G7, Review Focus 2); a piece whose material has `d 0` → no primitive and `G5.transparentShapes` = 1; a mirror shape → `MaterialInput.mirror` true; a geometry with a NaN normal (built in the test) → normals null and the counter set (G8).
- [ ] **Step 2:** Run `./gradlew windowsTest` → fails. Implement the six classes (copied code cited). Run → passes.
- [ ] **Step 3:** Commit: `Walk SH3D's photo scene graph into contract-frame primitives (G1–G3, G5–G8, AC-10-2)`.

### Task 5: Materials and textures

**Files:**
- Create: `exporter/MaterialMapper.java`, `exporter/TextureRef.java`, `exporter/TextureEmbedder.java`; tests `MaterialMapperTest` (WSL), `TextureEmbedderWinTest` (Windows)

**Interfaces:**
- Produces: `MaterialMapper.map(MaterialInput, TextureRef|null, int textureIndex, ExportConfig) → Map<String,Object>` (a glTF material), cases in contract §5 order: mirror (`metallic 1`, `roughness 0`, `baseColor = lin(d)`, `extras.sh3d.kind = "mirror"`) → textured (`baseColorTexture`; `alphaMode BLEND` and `baseColorFactor.a = 1 − t` if `t > 0` and not wall/room/ground, or the texture has alpha) → glass for untextured `t > 0` not wall/room/ground (`baseColor = t + (1 − t)·lin(d)`, `KHR_materials_transmission` 1, `KHR_materials_ior` = optical density if > 1 else `TH-12`, `roughness 0`, `kind = "glass"`) → lit (`baseColor = lin(d)`, `metallic 0`, `roughness = clamp(1 − ln(s)/ln(128), roughnessFloor, 1)`) → unlit (`lin(colour)` or black, `KHR_materials_unlit`, `kind = "unlit"`). Wall, room and ground are never transmissive or blended (G4).
- Produces: `TextureRef(byte[] bytes, String mimeType, boolean hasAlpha)`; `TextureEmbedder.embed(Texture) → TextureRef|null` (URL user data with PNG/JPEG magic → original bytes; else `ImageComponent2D.getRenderedImage()` as PNG; null if neither yields an image; `hasAlpha` = some pixel alpha < 255).

- [ ] **Step 1:** Write `MaterialMapperTest`: `roughness` for s = 1, 32, 128 equals the formula with `roughnessFloor` read from `config/tunables.json` (s = 128 gives the floor) (`AC-15-2`); a wall with t = 0.5 is `OPAQUE` and has no transmission (`AC-13-2`); glass with t = 0.6, d = (0.2, 0.4, 0.6) has base colour `0.6 + 0.4·lin(d)` per channel and IOR `TH-12` when density is null or 1.0, 1.7 when 1.7 (`AC-13-1`); a textured furniture material with t = 0.25 is `BLEND` with factor alpha 0.75 (`AC-13-3`); lighting disabled → unlit with `KHR_materials_unlit`; no `Material` and no colour → black unlit (`AC-15-3`); mirror wins over texture and transparency (`AC-14-1`).
- [ ] **Step 2:** Write `TextureEmbedderWinTest`: a JPEG-textured box keeps its JPEG bytes; an image built in memory with one pixel alpha 128 → PNG with `hasAlpha` true; an opaque ARGB image → `hasAlpha` false.
- [ ] **Step 3:** Run both suites → fail. Implement. Run → pass. Commit: `Map SH3D appearances to contract materials and embed textures (G4, G9, T8–T11)`.

### Task 6: Camera, sun and sky, point lights

**Files:**
- Create: `exporter/CameraExporter.java`, `exporter/SunSky.java`, `exporter/LightUnits.java`, `exporter/LightExporter.java`, `exporter/LightTransformSource.java`, `exporter/ModelLightTransforms.java`; tests `CameraExporterTest`, `SunSkyTest`, `LightUnitsTest`, `LightExporterTest` (WSL), `ModelLightTransformsWinTest` (Windows)

**Interfaces:**
- Produces: `CameraExporter.imageShape(Camera.Lens, int width, int height, ExportConfig) → int[2]` (fisheye and spherical from the ratios parsed out of `TH-25` text `"1:1 / 2:1"`, in that order); `CameraExporter.compute(Camera, int width, int height) → CameraPose` with `position`, `forward`, `right`, `up` (C, per contract §6), `horizontalFovRad` (63° when 0, HomeComponent3D:1192–1196), `yfovRad` (`2·atan(tan(h/2)·height/width)`), `rotation` (unit quaternion of columns right, up, −forward), `lens`, `kind` (`observer` / `top`), `dof` (normal lens: focus 2.5 m, radius 0.01 m from PRP:47, 50, 62–63 ÷ 100), raw SH3D values; spherical forces pitch 0.
- Produces: `SunSky.compute(Compass, long cameraTime, int lightColor, int groundColor, ExportConfig) → SunSkyInfo` with `compass` fields, sun `direction` (APR:278–285 copied, J3D → (d₀, −d₂, d₁)), `enabled = sin(elevation) > TH-11`, `elevation_deg`, `azimuth_deg`, `turbidity` 6 (PR:531), `gain` 1, `tint = lin(lightColor)/lin(0xD0)`, `sky.mode` `physical` / `none`, `groundAlbedo = lin(groundColor)`.
- Produces: `LightUnits` (the one conversion place, CLAUDE.md rule 6): `pointPower_W(float P) = kPoint_W·P²`, `pointColor(int sourceColor, int homeLightColor) → float[3]` = `lin(source)·lin(home)/lin(0xD0)`, `pointIntensity_cd(double power_W, double maxChannel) = power_W·η·maxChannel/(4π)`, `calibration() → Map` (`model "sunflow-parity-v1"`, `kPoint_W`, `aRef_m2`, `kCeiling_W_per_m = kCeilingFactor·kPoint_W`, `luminousEfficacy_lm_per_W`).
- Produces: `LightTransformSource.sourceTransform(HomeLight, LightSource) → Transform3D` (normalised model space → J3D world); `ModelLightTransforms` implements it by copying PR:362–438 (`ModelManager`, deformation helpers) and PR:1440–1448.
- Produces: `LightExporter.export(List<HomeLight>, int homeLightColor, LightTransformSource, ExportReport) → List<PointSource>` with `objectId`, `sourceIndex`, `position` (C), `radius_m` (diameter × width / 2, else 3.25 cm, ÷ 100), `power_W`, `color`, `sh3dPower`. Skips power 0, lights on non-viewable/invisible levels (`G15.skippedLights`) and lights with light-source material names (`G16.lightsWithoutPointSources`).

- [ ] **Step 1:** Write tests. `CameraExporterTest` (`AC-05-2`): the camera of `schema/examples/example-home.sh3d_render.json` (x 500, y 1500, z 170 cm, yaw 0.523599, pitch 0.174533, FOV 1.099557) gives that file's `position`, `forward`, `up` (±1e-5); `rotation` maps −Z to `forward`; FOV 0 → 63°; (`AC-05-1`) fisheye 1024 × 768 → 1024 × 1024, spherical → 1024 × 512 with pitch 0, pinhole unchanged. `SunSkyTest` (`AC-12-2`): a compass at the example's latitude at 00:00 local on 21 Dec → `enabled` false and mode `none`; 12:00 on 21 Jun → enabled, direction unit length with Z > 0. `LightUnitsTest`: P 0.5 → `kPoint_W`·0.25 (from tunables), white source under 0xD0D0D0 → colour (1, 1, 1). `LightExporterTest` (fake `LightTransformSource` = identity plus the light's translation): `AC_11_1_offLightIsNotExported` (power 0 → no entry); a lamp on a hidden level → none and `G15.skippedLights` 1; a lamp with light-source material names → none and `G16` 1; default radius 0.0325 m; source (0.5, 0.5, 0.5) of a 40 cm light sits at the light's centre (G19).
- [ ] **Step 2:** Write `ModelLightTransformsWinTest` (G17): a catalog light pitched 90° places each source inside the rotated light's bounds (`getPoints()` and its elevation range); an unrotated light matches the fake source used in WSL.
- [ ] **Step 3:** Run both suites → fail. Implement. Run → pass. Commit: `Export camera, sun and sky, and point lights in watts (G12, G13, G15–G17, G19, G20, AC-11-1)`.

### Task 7: Snapshot, scene exporter, JSON, export report, Export Render Scene…

**Files:**
- Create: `exporter/HomeSnapshot.java`, `exporter/ExportOptions.java`, `exporter/ObjectEntry.java`, `exporter/RenderJsonWriter.java`, `exporter/SceneExporter.java`, `exporter/ScenePackage.java`, `plugin/ExportSceneAction.java`; tests `HomeSnapshotTest`, `RenderJsonWriterTest` (WSL), `SceneExporterWinTest` (Windows)
- Modify: `plugin/GpuRenderPlugin.java` (second action), `sh3dgpu/plugin/package.properties` (`EXPORT_RENDER_SCENE.NAME=Export Render Scene\u2026`, `MENU=Tools`), `PluginLoadingIT.java` (both actions under Tools)

**Interfaces:**
- Produces: `HomeSnapshot.take(Home)` (event thread only; asserts it): `home.clone()`, empty selection, `subpartSizeUnderLight = 0` on the clone (G1, G18; PhotoPanel:797–800), items = `getSelectableViewableItems()` with groups flattened (PR:227–252), labels and polylines counted under `D1.skippedItems`, plus home name.
- Produces: `ExportOptions(int width, int height, String preset, String device, boolean denoise, String applicationVersion, String pluginVersion, Instant exportedAt, String homeName)`; `ObjectEntry(String id, String type, String levelId, String name, int[] nodes)` with type `wall`, `room`, `light` (a `HomeLight`), `furniture` or `ground`, level id and name null when absent.
- Produces: `SceneExporter.export(HomeSnapshot, ExportOptions, Path folder) → ScenePackage(Path glb, Path json, String sha256, Map<String,Object> report)`, off the event thread: node 0 root, 1 camera, 2 ground, then one mesh node per item (`extras.sh3d` = `{id, type}`) and one node per point source (`KHR_lights_punctual` point, `color = colour/max`, intensity per `LightUnits`); walls and rooms walked with `ignoreTransparency`; `objects[]` lists every item with its node indices; writes `scene.glb`, then `scene.sh3d_render.json` with the hash.
- Produces: `RenderJsonWriter.write(ExportOptions, CameraPose, SunSkyInfo, List<PointSource>, List<ObjectEntry>, int groundNode, boolean groundTextured, int groundColor, String glbSha256, ExportReport, ExportConfig, Path jsonFile)` (`PointSource` gains `node`, set by the exporter) → the `SH3D_render` document: `contractVersion "0.1.0"`, `units`, `gltf {uri "scene.glb", sha256, rootNode 0}`, `source` (plugin name `Sunroom`), `image` (Task 6 shape), `camera` (node 1), `environment` (`ground {node, color lin(groundColor), textured, topElevation_m −0.001}`, `homeLightColor`), `lights {calibration, point, mesh [], area []}`, `objects`, `quality` (preset values from tunables, `device`, `denoise`), `imagePipeline {tonemap "auto", exposure_EV 0, output "sRGB"}`, `exportReport`.
- Produces: `ExportSceneAction`: snapshot on the event thread, folder chooser defaulting per the rulings, export on a single-thread executor, then a message with the two file paths and the report; failures shown in a dialog; size = the home's stored photo size, preset `standard`, device `auto`, denoise on; `applicationVersion` from `getHomeController().getVersion()`.

- [ ] **Step 1:** Write WSL tests: `HomeSnapshotTest` (`AC-05-3`, exporter half): after `take`, moving a wall in the original leaves the snapshot's wall unchanged; the snapshot's selection is empty and its subpart size 0 while the original keeps its value; a group of 3 pieces gives 3 items. `RenderJsonWriterTest` (`AC-10-1`): a writer fed fixed inputs produces JSON that `validate_package.py` accepts (written to `build/test-packages/json-only/` with a matching tiny `.glb`). 
- [ ] **Step 2:** Write `SceneExporterWinTest` (tags `AC-10-1`, `AC-10-2`, `AC-11-1`), each exporting into `sunroom.out`: a two-room home with walls, a textured floor, a glass window, a box and a lit lamp → files exist, the hash matches, every `objects[].nodes` index exists and carries the same `extras.sh3d.id`, lights in `lights.point` = sources of the lamp; the same home with the lamp at power 0 → `lights.point` empty and no `KHR_lights_punctual` node; Review Focus 1 (home `Maison d'été`, folder `jöb Ω 1`); Review Focus 3 (hidden level: no objects, no point lights from it); Review Focus 5 (empty home, aerial camera, 00:00 in December: ground only, sun off, sky `none`). Copy the packages to `build/test-packages/` and run `./gradlew validateTestPackages` → 0 validator errors, schema valid.
- [ ] **Step 3:** Run → fail. Implement the classes and the action. Run `./gradlew build windowsTest validateTestPackages` → all pass, including `PluginLoadingIT`.
- [ ] **Step 4:** Commit in two parts: `Export a home snapshot to a scene package (AC-10-1, AC-10-2, AC-05-3)` and `Add Tools > Export Render Scene… (UC-10)`.

### Task 8: Golden exports, validation, render smoke test (M2)

**Files:**
- Create: `plugin/src/windowsTest/java/sh3dgpu/exporter/GoldenExportWinTest.java`, `plugin/tools/m2_check.py`
- Modify: `docs/phase1-log.md` (M2 section), `docs/scene-contract.md` (status: exporter built; Phase 1 scope notes from the rulings), `docs/decisions.md` (the plan's rulings, dated 17 Nov), `CLAUDE.md` (Commands row “Export golden scenes (M2)”), `docs/superpowers/plans/2026-11-17-phase1-plan1-backlog.md` (gltf-validator carry closed)

**Interfaces:**
- Consumes: `SceneExporter` (Task 7), `validate_package.py` (Task 2), the Windows renderer CLI (CLAUDE.md “Render a scene”).
- Produces: `GoldenExportWinTest` (tags `AC-10-1`, `AC-10-2`): for each `required` scene in `golden/scenes.json`, reads it with `HomeFileRecorder`, takes the snapshot on the event thread, exports at 1024 × 768 preset `draft`, and asserts on the written files: non-ground positions within ±1000 m and Z extent < 100 m (metres); ground per G3; no `NORMAL` holds NaN or a non-unit vector, no UV > 1E9 (G8); no primitive holds a duplicate or reversed-duplicate triangle (G6); no material from a wall, room or ground is transmissive (G4); report counters present for G5–G8. Logs export time and heap peak per scene.
- Produces: `m2_check.py` → runs `windows_test.sh --select GoldenExportWinTest` (`-Xmx2048m`), `validate_package.py` on the four packages, then renders each with the Windows renderer at `--preset draft` in `%LOCALAPPDATA%\Sunroom\jobs\m2-<id>\`, copies `final.png` and `renderer.log` to `plugin/build/windows-out/golden/<id>/`, and prints one JSON report (export s, triangles, point lights, validator errors/warnings, render s, renderer notes); exit 1 on any failure.

- [ ] **Step 1:** Write `GoldenExportWinTest` and `m2_check.py`. Run `python3 golden/fetch.py` (if needed) then `.venv/bin/python plugin/tools/m2_check.py`. Expected: 4 exports, 0 validator errors, schemas valid, 4 renders `done`.
- [ ] **Step 2:** Look at each `final.png` (the Read tool shows images): textures the right way up, walls, floors and furniture present, daylight through windows, lamps lit. Fix what is wrong through a failing Windows test first.
- [ ] **Step 3:** Write the M2 section of `docs/phase1-log.md` (table per scene, validator warnings by code, the images' paths) and the doc updates listed above. Commit: `Export and render the golden homes (M2: AC-10-1, AC-10-2, AC-11-1)`.
- [ ] **Step 4 (Suhayb):** install the `.sh3p` (CLAUDE.md), run **Tools → Export Render Scene…** on one of your own homes, render the folder with the CLI command, and look at the four golden images.
