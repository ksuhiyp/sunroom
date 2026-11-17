# Phase 1 · Plan 3: GPU Photo dialog and renderer client (M3, M4, M5) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** In SH3D, **Tools → GPU Photo…** renders the current view of the open home on the GPU in one click — export, live preview, progress, Stop, Save, CPU fallback, SH3D's own photo as a fallback — and no renderer failure can hurt SH3D or the home; then the Phase 1 gate pack.

**Architecture:** Three plugin packages on top of Plan 2's `exporter`: `sidecar` (protocol v1 client: one renderer process per SH3D session, started as `python.exe -X utf8 -m sunroom_render`, job folders), `ui` (a Swing-free `GpuPhotoController` that drives a `GpuPhotoView`, plus the thin `GpuPhotoDialog`), `plugin` (actions). The controller snapshots on the event thread, exports on a worker, renders through the client and marshals every renderer event back to the event thread. Logic is tested in WSL against a scripted fake renderer; timed criteria run in SH3D's `javaw.exe` on Windows against the installed renderer.

**Tech Stack:** Java 8 bytecode (JDK 11 toolchain), Gradle 9.9.1, JUnit 5.14.4, Swing; the installed Windows renderer (Python 3.13, pyluxcore 2.10.1); `nvidia-smi.exe`; Python 3.13 (`render-core/.venv`) for the renderer change and the out-of-memory scene generator.

**Spec:** `docs/superpowers/specs/2026-11-16-phase1-first-gpu-image-design.md` (§1 gate, §6.1 dialog and sidecar client, §6.3, §7 M3–M5, §8, §9 calls 1–4). Binding: `docs/protocol-v1.md` (the renderer as built; §8 lists the client's obligations), `docs/scene-contract.md`. Criteria: `docs/requirements/requirements.md` with `docs/requirements/review.md` wording (spec §2 item 5). Carries: `docs/superpowers/plans/2026-11-17-phase1-plan1-backlog.md`, `…-plan2-backlog.md`.

**Status:** approved by Suhayb on 17 Nov 2026, including the rulings below. Execution: subagent-driven, on branch `phase1-gpu-photo` in a worktree; merge only with Suhayb's OK. Asked while reviewing: a custom samples-per-pixel setting stays out of Phase 1 (Phase 3, UC-21 presets); the dialog offers Draft, Standard and High only.

## Global Constraints

- Bytecode `--release 8`; no runtime dependencies in the `.sh3p`. `javax.media.j3d` / `javax.vecmath` / `com.eteks.sweethome3d.j3d` imports only in `sh3dgpu.exporter` (CLAUDE.md rule 3); `sidecar` imports no Swing.
- Anti-goals (spec §3): nothing may freeze or crash SH3D or change the open home. Model objects are read on the event thread only; export, process I/O, image decoding and file writes happen off it (rule 4). Every worker and reader thread catches `Throwable` and turns it into a dialog message.
- Protocol v1 exactly as `docs/protocol-v1.md`: stdin written as UTF-8, one message per line ending `\n`; stderr redirected to `<Sunroom>\logs\renderer-stderr.log` (append); notes and messages shown, never parsed; unknown `type`s and fields ignored; an unknown error `code` treated as `internal`; a job ends on `done`, or on an `error` other than `busy`/`bad-message` — and any `error` before the job's first `status` ends it (§2: `status loading` always comes first).
- Thresholds only from `config/thresholds.json`: TH-02 (hello on dialog open), TH-03, TH-04, TH-05 (stop, and the kill rule after `stop`/`bye`), TH-06, TH-09, TH-24, TH-25. Client tuning values only from `config/tunables.json` block `client` (`helloTimeout_s` 60, `keepJobs` 5, `jpegQuality` 0.92) and `alignment.edgeFraction` 0.05, packed by `generateExportConfig`. Tests read expected values from the JSON files.
- Paths: Sunroom root `%LOCALAPPDATA%\Sunroom` (`~/.local/share/Sunroom` elsewhere); jobs in `<root>\jobs\<home>-<yyyyMMdd-HHmmss>\` with a marker file `.sunroom-job`; renderer `<root>\renderer\python\python.exe -X utf8 -m sunroom_render`, overridden by system property `sunroom.renderer`, else environment variable `SUNROOM_RENDERER` (a renderer folder, or a program run as is).
- UI text in `sh3dgpu/plugin/package.properties`, ASCII with `\uXXXX` escapes (the ASCII test stays green). File header `// SPDX-License-Identifier: GPL-2.0-or-later`; `render-core/` files keep their own header.
- Windows tests run in SH3D's `javaw.exe` through `plugin/tools/windows_test.sh`, against the installed renderer, never headless; tests that render more than a minute carry `@Tag("slow")`. Tests that prove a criterion carry `@Tag("AC-xx-n")` and `AC_xx_n_` in the method name. Commits are small and name their AC ids.

## Review Focus

1. **Closing the dialog, or the home, while a render runs:** the job stops, no `python.exe` keeps the GPU busy, and the next dialog renders (Task 4 controller test, Task 7 Windows test).
2. **Two homes open:** while home A renders, home B's dialog shows "Rendering A…" with Render disabled, and enables it when A finishes (Task 4, Task 7).
3. **No usable renderer** — not installed, another protocol version, or no `hello` in time: a plain message, Render disabled, **Use SH3D photo…** offered, no stack trace (Task 2, Task 4).
4. **Non-ASCII names on Windows:** home `Maison d'été` renders in a job folder under a path with spaces; the renderer receives the path intact (Task 2 with the fake renderer, Task 7 on Windows).
5. **SH3D quits while rendering, also during the uninterruptible cold kernel compile:** `bye`, then the process is killed after TH-05; no `python.exe` is left (Task 2, Task 7).

## Rulings in this plan (Suhayb: check while reading)

- **Process:** the client starts `python\python.exe -X utf8 -m sunroom_render` from the renderer folder (protocol §8.3's second option, what `sunroom-render.cmd` runs), so `Process.destroyForcibly()` ends the renderer itself; Java 8 bytecode has no `Process.pid()` to kill a `cmd.exe` tree. One process per SH3D session, shared by all homes, started on the first dialog, restarted on the next use after a crash; a JVM shutdown hook sends `bye` and kills after TH-05.
- **Kill rule:** no `done` within TH-05 after `stop` (the cold compile cannot be interrupted) → the process is killed and the job ends as stopped, last preview kept.
- **Dialog defaults:** size = the home's stored photo size, "keep 3D view proportions" on; quality Draft (spec mock); `device` `auto`, `denoise` true, halts from the preset. No device selector in Phase 1. Without a CUDA GPU the button reads **Render on CPU** and the device line names the cause (AC-04-2: GPU render disabled, SunFlow offered).
- **Stop while exporting:** `SceneExporter` gets no cancel hook (the largest golden home exports in ≤ 3.2 s, M2); Stop during the export cancels before `render` is sent. Closes Plan 2's carry.
- **Job folders:** the 5 newest folders carrying `.sunroom-job` are kept, older ones deleted after each job (spec §9 call 2); unmarked folders (`m2-*`, `ac-09-2`) are never touched. Save writes from the image in memory, so a pruned folder never breaks Save.
- **AC-05-2** (review.md method) is measured on a test home of flat, distinctly coloured walls and boxes (textures and shadows make edges with no counterpart); golden homes are logged for information. **AC-09-2** uses a generated package whose textures need more than TH-24 of VRAM; the pass is `error out-of-memory` with its message shown, or a detected renderer exit, and the next render working. **AC-04-3** is opt-in (`m3_check.py --cold`): it renames LuxCore's kernel cache in `%TEMP%`, times a cold and a warm render, then puts the original cache back.
- **Renderer:** only the Plan 1 triage items the client depends on are fixed here (Task 3); the rest stay in the Plan 1 backlog.

---

### Task 1: Protocol messages and JSON reader

**Files:**
- Create: `plugin/src/main/java/sh3dgpu/sidecar/JsonReader.java`, `RendererMessages.java`, `RenderRequest.java`; tests `JsonReaderTest`, `RendererMessagesTest`, `RenderRequestTest` under `plugin/src/test/java/sh3dgpu/sidecar/`

**Interfaces:**
- Produces: `JsonReader.parse(String) → Object` (`LinkedHashMap`, `ArrayList`, `String`, `Long` for integers, `Double` otherwise, `Boolean`, `null`); malformed input → `IllegalArgumentException` naming the offset.
- Produces: `RendererMessages.parse(String line) → RendererMessages.Message`, one of the nested final classes `Hello(int protocol, String renderer, String luxcore, List<Device> devices, boolean optix, List<String> notes)` with `gpuAvailable()`, `Device(String name, int vramMB, String driver /*nullable*/)`, `Status(String phase, double elapsedS)`, `Frame(Path image, int seq, int samples, int target, int progress, double elapsedS)`, `Done(Path png, Path exr, boolean stopped, String device, String deviceName, int samples, Double firstSampleS, double loadS, double renderS, double denoiseS, Integer vramPeakMB, List<String> notes)`, `RendererError(String code /*normalised*/, String rawCode, String message)` with `endsJob()`, `Unknown(String type)`. Constants `STOP_LINE`, `BYE_LINE`.
- Produces: `RenderRequest(Path job, String scene, String preset, String device, Boolean denoise)` (last three nullable) with `String toLine()`; rejects a relative `job`, a `scene` containing `/` or `\`, a preset not in `ExportOptions.PRESETS`, a device not in `ExportOptions.DEVICES`.

- [ ] **Step 1:** Write the tests: the `hello` and `done` examples of `docs/protocol-v1.md` §3.1 and §3.4 parse field for field; `firstSample_s` null, `vramPeakMB` null, `driver` null and `target` 0 parse; an unknown `type` gives `Unknown`, unknown fields are ignored; `error` with code `gpu-on-fire` → code `internal`, `rawCode` kept, `endsJob()` true; `busy` and `bad-message` → `endsJob()` false; `"j\u00f6b \u03a9 1"` decodes to `jöb Ω 1`; a truncated line throws; `toLine()` is one line ending `\n`, omits null fields, writes `denoise` as a JSON boolean, survives a `jöb Ω 1` path round trip through `JsonReader`; the four invalid requests throw.
- [ ] **Step 2:** `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew test` → fails (classes missing). Implement (write lines with `sh3dgpu.exporter.JsonWriter`). Run → passes.
- [ ] **Step 3:** Commit: `Model renderer protocol v1 messages in the plugin (UC-04..UC-09)`.

### Task 2: Renderer client with the fake renderer

**Files:**
- Create: `sidecar/SunroomFolders.java`, `sidecar/RendererCommand.java`, `ClientTimings.java`, `RendererClient.java`, `Renderer.java` (interface), `JobListener.java`, `JobOutcome.java`, `RenderHandle.java`, `RendererUnavailableException.java`, `RendererBusyException.java`; test `plugin/src/test/java/sh3dgpu/sidecar/FakeRenderer.java`, `SunroomFoldersTest` (takes over `ExportSceneActionTest`'s cases), `RendererCommandTest`, `ClientTimingsTest`, `RendererClientTest`
- Modify: `plugin/ExportSceneAction.java` (uses `SunroomFolders`), `config/tunables.json` (`"client": {"helloTimeout_s": 60, "keepJobs": 5, "jpegQuality": 0.92}`)

**Interfaces:**
- Produces: `SunroomFolders.root/exportsRoot/jobsRoot/logsRoot/rendererRoot(Map<String,String> env, String userHome)`, `folderName(String home, LocalDateTime)`, `createUniqueFolder(Path parent, String home, LocalDateTime)` (moved from `ExportSceneAction`, behaviour unchanged).
- Produces: `RendererCommand.locate(Map<String,String> env, Properties props) → RendererCommand` (resolution per Global Constraints; a folder → `python\python.exe` or, for a venv, `bin/python`, plus `-X utf8 -m sunroom_render`; a file → `[file]`); `installed()`, `problem()` (names the path looked at), `argv()`, `environment()`, `withEnvironment(Map<String,String>)`, `static RendererCommand of(List<String> argv)`.
- Produces: `ClientTimings(long helloTimeoutMs, long stopGraceMs, long crashDetectMs)`, `ClientTimings.from(ExportConfig)` = (`client.helloTimeout_s`, TH-05, TH-06).
- Produces: `interface Renderer { CompletableFuture<Hello> hello(); RenderHandle render(RenderRequest, String owner, JobListener) throws RendererBusyException; String busyOwner(); void addBusyListener(Runnable); void removeBusyListener(Runnable); }`, implemented by `RendererClient(RendererCommand, ClientTimings, Path stderrLog)`; `static RendererClient session()` (shared, built from `locate(System.getenv(), System.getProperties())`, registers one shutdown hook calling `close()`); `void close()` (`bye`; killed if alive after TH-05; idempotent); `OptionalLong pid()` (reflection, empty on Java 8).
- Produces: `JobListener { void status(Status); void frame(Frame); void finished(JobOutcome); }` — called on the client's reader thread, `finished` exactly once; `JobOutcome` with `kind()` `DONE | ERROR | CRASHED | STOP_TIMEOUT`, `done()`, `error()`, `exitCode()`; `RenderHandle.stop()`.
- Behaviour: `hello()` starts the process when none runs and completes exceptionally with `RendererUnavailableException(String reason)` when not installed, the start fails, an `error` comes instead of `hello`, `protocol` ≠ 1, or no `hello` within `helloTimeoutMs`; the hello is reused while the process lives. Process exit or stdout EOF ends a running job with `CRASHED` at once; the next `hello()`/`render()` starts a new process. Writes go through one writer thread.
- `FakeRenderer` (`java -cp <test classpath> sh3dgpu.sidecar.FakeRenderer <scenario>`) speaks protocol v1 and writes small PNGs into the job folder; scenarios `normal`, `no-gpu`, `start-error`, `protocol-2`, `silent`, `crash-mid-render`, `ignore-stop`, `out-of-memory`, `bad-message`, `preparing-gpu`.

- [ ] **Step 1:** Write the tests: `RendererCommandTest` (property beats environment beats `LOCALAPPDATA`; folder and file forms; a missing folder → `installed()` false and `problem()` names it); `ClientTimingsTest` (values equal the JSON); `RendererClientTest` against `FakeRenderer`: `normal` gives `status`…`frame`…one `finished(DONE)` and a second `hello()` reuses the process (same `pid()`); `AC_09_1_aCrashEndsTheJobWithinTH06` (`crash-mid-render`: `CRASHED` within TH-06 of the fake's exit, then a new render on a new process succeeds); `AC_07_1_aStopThatIsNotHonouredKillsTheRendererAfterTH05` (`ignore-stop`: `STOP_TIMEOUT` within TH-05 + 0.5 s, process dead); `start-error`, `protocol-2`, `silent` (custom short `ClientTimings`) → `RendererUnavailableException` naming the cause; a second `render` while one runs → `RendererBusyException` naming the owner, busy listeners fire on start and end; `bad-message` before the first `status` → `finished(ERROR)`; a `jöb Ω 1` job folder comes back intact in `done.images` (Review Focus 4); `close()` while rendering ends the process within TH-05, and with `ignore-stop` kills it (Review Focus 5).
- [ ] **Step 2:** Run `./gradlew test` → fails. Implement. Run → passes (no leftover `java` processes after the suite).
- [ ] **Step 3:** Commit: `Add the renderer client: one process per session, stop and crash rules (AC-07-1, AC-09-1)`.

### Task 3: Renderer errors and notes the client relies on

**Files:**
- Modify: `render-core/sunroom_render/engine.py`, `protocol.py`, `docs/protocol-v1.md` (§3.4 notes, §4); tests `render-core/tests/test_engine.py`, `test_protocol.py`

**Interfaces:**
- Produces: an `OSError` that is not out-of-memory while the scene is built → `error internal` (disk full, locked file), not `bad-scene`; an exception other than `OSError` from sending a job's result → `error internal` is sent instead and the job slot is freed; `done.notes` gains `"<lens> lens rendered as pinhole (Phase 1)"` for lens `normal`, `fisheye` or `spherical`, `"mesh and area lights are not rendered in Phase 1"` when `lights.mesh` or `lights.area` is non-empty, and `"image pipeline settings are not applied in Phase 1"` when `tonemap` ≠ `auto` or `exposure_EV` ≠ 0.

- [ ] **Step 1:** Write the tests (a fixture whose lux folder cannot be written → `internal`; a result that cannot be serialised → `error internal`, next render accepted; one test per note, and no note for a pinhole, light-free-of-mesh, default-pipeline package). Run `render-core/.venv/bin/pytest -q render-core/tests` → the new tests fail.
- [ ] **Step 2:** Implement; update `docs/protocol-v1.md`. Run pytest → all pass. Reinstall with `render-core/tools/install_windows.sh --no-prewarm` (the kernel cache stays valid).
- [ ] **Step 3:** Commit: `Report disk errors as internal, guard result sending, note Phase 1 limits (protocol v1)`.

### Task 4: GPU Photo controller and job folders

**Files:**
- Create: `sidecar/JobFolders.java`, `ui/GpuPhotoView.java`, `ui/ViewState.java`, `ui/GpuPhotoController.java`; tests `JobFoldersTest`, `GpuPhotoControllerTest`
- Modify: `plugin/src/main/resources/sh3dgpu/plugin/package.properties` (`GPU_PHOTO.*` texts)

**Interfaces:**
- Consumes: Task 2 `Renderer`, `RenderRequest`, `SunroomFolders`; Plan 2 `HomeSnapshot.take`, `ExportOptions`, `SceneExporter.export`, `ScenePackage`.
- Produces: `JobFolders(Path jobsRoot, int keep)` with `Path create(String home, LocalDateTime)` (unique folder + `.sunroom-job`) and `void prune()` (never throws, skips unmarked and undeletable folders).
- Produces: `interface SceneExport { ScenePackage export(HomeSnapshot, ExportOptions, Path) throws IOException; }`; `GpuPhotoView { void show(ViewState); }`; `ViewState` (immutable): `deviceLine`, `gpu`, `renderLabel`, `statusLine`, `progress` (0–100, −1 indeterminate), `elapsed` (`m:ss`), `samples` (`30/64`, or `30` when the target is 0), `image`, `message`, `error`, `renderEnabled`, `stopEnabled`, `saveEnabled`, `busyElsewhere` (home name or null).
- Produces: `GpuPhotoController(Home home, String applicationVersion, String pluginVersion, Renderer renderer, SceneExport export, JobFolders jobs, Executor ui, Executor worker, LongSupplier nanoClock, ExportConfig config, ResourceBundle labels, GpuPhotoView view)`; event-thread methods `open()`, `render(int width, int height, String preset)`, `stop()`, `tick()` (called each second by the dialog: refreshes the elapsed time), `close()`, `BufferedImage image()`. `render` takes the snapshot on the calling thread; the job folder and export run on `worker`; renderer events are posted to `ui`; `frame` images are decoded off the event thread (the file is closed at once); after each job `jobs.prune()` runs on `worker`.

- [ ] **Step 1:** Write the tests with an in-memory scripted `Renderer` and a fake `SceneExport`: device line from `hello` (name, `vramMB/1024` GB rounded, driver, LuxCore, OptiX); `AC_04_2_noGpuOffersCpuAndNamesTheCause` (`Render on CPU`, the hello note shown); not installed → Render disabled, the reason shown; `AC_04_3_preparingGpuShowsElapsed` (`preparing-gpu`, clock +65 s, `tick()` → the `GPU_PHOTO.preparing` text with `1:05`); `loading` likewise; `AC_06_1_frameShowsProgressElapsedAndSamples` (`47`, `0:12`, `30/64`, image set); `AC_07_1_stopKeepsTheLastPreview` (and `STOP_TIMEOUT` the same); `AC_09_1_crashShowsAMessageAndLeavesTheHomeAlone` (`home.isModified()` unchanged, Render enabled again); `AC_09_2_outOfMemoryShowsAClearMessage`; `AC_05_3_theRenderUsesTheSnapshotTakenAtRender` (a wall moved after `render()` is not in the exported snapshot); Stop during the export sends no `render`; Review Focus 1 (`close()` mid-render calls `stop()`, removes listeners); Review Focus 2 (busy elsewhere → `busyElsewhere` = A, Render disabled; enabled after A ends). `JobFoldersTest`: 7 jobs → 5 newest kept, `m2-example7` untouched; `keepJobs` read from the JSON.
- [ ] **Step 2:** Run `./gradlew test` → fails. Implement. Run `./gradlew build` → passes (incl. the ASCII check of `package.properties`).
- [ ] **Step 3:** Commit: `Drive a GPU photo from snapshot to final image in a Swing-free controller (AC-04-2, AC-06-1, AC-07-1, AC-09-1)`.

### Task 5: Photo size and Save

**Files:**
- Create: `ui/PhotoSize.java`, `ui/ImageSaver.java`; tests `PhotoSizeTest`, `ImageSaverTest`

**Interfaces:**
- Produces: `PhotoSize.initial(HomeEnvironment env, Dimension view3D, boolean keep3DViewProportions) → int[2]` (stored photo width; height stored, or from the 3D view's proportions); `PhotoSize.heightFor(int width, Dimension view3D)`; `PhotoSize.rendered(Camera.Lens lens, int width, int height, ExportConfig) → int[2]` (delegates to `CameraExporter.imageShape`, shown next to the size fields).
- Produces: `ImageSaver.save(BufferedImage image, Path target, ExportConfig config) throws IOException`: `.png` → PNG, `.jpg`/`.jpeg` → baseline JPEG without alpha at `client.jpegQuality`, other extension → `IllegalArgumentException`; written to a temporary file in the same folder, then moved.

- [ ] **Step 1:** Write the tests: `AC_08_1_pngAndJpegKeepTheFullResolution` (a 1600 × 1200 ARGB image saved both ways reads back at 1600 × 1200 with `ImageIO`; the JPEG has no alpha; a mid-grey pixel stays within ±3); `AC_05_1_lensRulesApplyToTheRenderedSize` (fisheye 1024 × 768 → 1024 × 1024, spherical → 1024 × 512, from TH-25 in the JSON; pinhole unchanged); `heightFor(1024, 800 × 600)` = 768; `initial` from a `HomeEnvironment` with photo size 800 × 450.
- [ ] **Step 2:** Run → fail. Implement. Run → pass. Commit: `Size the photo like SH3D and save it as PNG or JPEG (AC-05-1, AC-08-1)`.

### Task 6: GPU Photo dialog and plugin wiring

**Files:**
- Create: `ui/GpuPhotoDialog.java`, `ui/PreviewPanel.java`; Windows test `plugin/src/windowsTest/java/sh3dgpu/ui/GpuPhotoDialogWinTest.java`
- Modify: `plugin/GpuPhotoAction.java`, `plugin/GpuRenderPlugin.java`, `plugin/ExportSceneAction.java`, `package.properties`, `plugin/src/integrationTest/java/sh3dgpu/plugin/PluginLoadingIT.java`

**Interfaces:**
- Consumes: Tasks 2, 4, 5.
- Produces: `GpuPhotoDialog(Window owner, Home home, HomeController homeController, ExportConfig config, ResourceBundle labels) implements GpuPhotoView` with `void attach(GpuPhotoController)` (the action builds the dialog, then the controller with the dialog as its view, then attaches it and calls `open()`), non-modal, title `GPU Photo — Sunroom`, layout of spec §6.1 (device line; width, height, "keep 3D view proportions"; Draft/Standard/High; preview scaled to fit; progress bar, elapsed, samples; Render, Stop, Save…, Use SH3D photo…, Close). Save… = file chooser with PNG and JPEG filters → `ImageSaver`; Use SH3D photo… = `getHomeController().createPhoto()`; a `javax.swing.Timer` calls `tick()` each second; closing the window calls `close()`.
- Produces: `GpuPhotoAction.execute()` opens this home's dialog, or brings it to the front (one per home), wired to `RendererClient.session()`, `SceneExporter::export`, `JobFolders(jobsRoot, keepJobs)`; `GpuRenderPlugin.destroy()` closes the home's dialog. `ExportSceneAction` (Plan 2 carry): disabled while its export runs; failures before the export thread go to the same failure dialog; the empty folder of a failed export is deleted.

- [ ] **Step 1:** Write `GpuPhotoDialogWinTest`: on a home built in the test (one room, walls, a lamp), after one warm-up `hello`, `AC_04_1_theDeviceLineAppearsWithinTH02` (from `setVisible(true)` to a non-empty device line naming the GPU); Render (button `doClick` on the event thread) at Draft 320 × 240 → done within 120 s, Save enabled, preview showing; save to `sunroom.out` through `ImageSaver` and read back 320 × 240; a PNG of the dialog itself written to `sunroom.out` (gate evidence); Close → no job running. Extend `PluginLoadingIT`: both actions under Tools, every `GPU_PHOTO.*` key the controller uses exists.
- [ ] **Step 2:** Run `plugin/tools/windows_test.sh --select GpuPhotoDialogWinTest` → fails. Implement. Run it and `./gradlew build windowsTest` → pass.
- [ ] **Step 3:** Commit in two parts: `Add the GPU Photo dialog (UC-04..UC-08, AC-04-1)` and `Disable Export Render Scene… while it runs; report every failure (UC-10)`.

### Task 7: Timed criteria on Windows and the M3 check

**Files:**
- Create: Windows tests `sidecar/RendererClientWinTest.java`, `ui/GpuPhotoWinTest.java`, `sidecar/OutOfMemoryWinTest.java`; `render-core/tools/make_vram_hog.py` (+ `render-core/tests/test_make_vram_hog.py`); `plugin/tools/m3_check.py`
- Modify: `plugin/tools/windows_test.sh` (excludes `slow` unless `--include-slow` or `--select`; `-D` pass-through), `CLAUDE.md` (rows "GPU Photo (use)", "M3 check")

**Interfaces:**
- Consumes: everything above; Plan 2 `GoldenExportWinTest` helpers for reading golden homes.
- Produces: `make_vram_hog.py OUT_DIR` → a valid contract package (`scene.glb` + JSON, schema-valid, hash ok) of one room whose distinct 8192 × 8192 textures need at least 1.5 × TH-24 GB of VRAM counted at 4 bytes per texel (count derived from TH-24 in `config/thresholds.json`), small on disk (flat-colour PNGs).
- Produces: `m3_check.py [--cold]` → generates the hog package into `%LOCALAPPDATA%\Sunroom\jobs\ac-09-2\` if missing, runs the three Windows test classes with `slow` included, and prints one JSON report: warm hello s, dialog device line s, first frame s, largest frame gap s, stop → finished s, VRAM after hello / peak / 3 s after stop (`nvidia-smi.exe`), crash detection s, out-of-memory outcome and message; with `--cold` (AC-04-3) also the cold and warm `preparing-gpu` → first frame times, restoring the original kernel cache in a `finally`. Exit 1 on any failure.

- [ ] **Step 1:** Write the tests, each on Example7 exported with `SceneExporter` at 1024 × 768 unless stated: `RendererClientWinTest` — `AC_04_1_helloWithinTH02Warm` (second start of the process; GPU name, VRAM, driver, LuxCore present); `AC_06_1_framesArriveWithinTH04AfterTheFirst` (`standard`; every gap ≤ TH-04; each frame has progress and elapsed); `AC_07_1_stopEndsTheJobWithinTH05AndVramReturns` (stop after the third frame; `finished` within TH-05; 3 s later `nvidia-smi.exe` memory.used within 100 MB of the reading after `hello`, R5); `AC_09_1_aKilledRendererIsReportedWithinTH06` (`taskkill /PID <pid()> /F` mid-render; `CRASHED` within TH-06; the next render succeeds); Review Focus 4 (home `Maison d'été`, job root with a space and `Ω`); Review Focus 5 (`close()` mid-render: process gone within TH-05 + 1 s, `tasklist` shows no such PID). `GpuPhotoWinTest` (controller + real client + real exporter): final image is the requested size, a fisheye camera gives a square (AC-05-1); a wall moved during the render is not in the image's package (AC-05-3); `home.isModified()` unchanged after a crash (AC-09-1); two controllers → busy elsewhere (Review Focus 2); `close()` mid-render leaves the renderer idle (Review Focus 1). `OutOfMemoryWinTest` (`slow`, `AC_09_2_…`): renders the hog package (system property `sunroom.vramHog`) → `ERROR` with code `out-of-memory` or `CRASHED`, the controller message names memory, then a Draft render of the small test home succeeds.
- [ ] **Step 2:** Run `.venv/bin/python plugin/tools/m3_check.py` → fails. Implement the tool, the generator and any fixes (fix through the failing test). Run → exit 0; run with `--cold` once and confirm the cache is restored (same file count and names).
- [ ] **Step 3:** Commit: `Prove the GPU photo criteria on Windows (M3: AC-04-1, AC-04-3, AC-06-1, AC-07-1, AC-09-1, AC-09-2)`.

### Task 8: Edge alignment of the GPU image with the 3D view (AC-05-2)

**Files:**
- Create: `plugin/src/testSupport/java/sh3dgpu/EdgeAlignment.java`, `plugin/src/test/java/sh3dgpu/EdgeAlignmentTest.java`, `plugin/src/windowsTest/java/sh3dgpu/ui/AlignmentWinTest.java`
- Modify: `config/tunables.json` (`"alignment": {"edgeFraction": 0.05}`)

**Interfaces:**
- Produces: `EdgeAlignment.edges(BufferedImage image, double fraction) → boolean[]` (Sobel magnitude on luminance; the strongest `fraction` of pixels); `EdgeAlignment.percentileDistance(boolean[] reference, boolean[] candidate, int width, int height, double percentile) → double` (exact Euclidean distance transform of `candidate`, Felzenszwalb–Huttenlocher; the percentile over `reference` pixels).

- [ ] **Step 1:** Write `EdgeAlignmentTest`: identical images → 0; a copy shifted 1 px → p95 ≤ 1.0; shifted 3 px → p95 ≥ 2.9. Write `AlignmentWinTest` (`AC_05_2_gpuEdgesLieWithinTH09OfThe3DView`): a test home with four walls and three boxes in distinct flat colours, observer camera with lens pinhole at a fixed pose, 12:00 on 21 Jun; reference = `new HomeComponent3D(home, preferences, false).getOffScreenImage(1024, 768)` (no shadow, as the 3D view); GPU image rendered through the client at `standard`; p95 distance from reference edges to GPU edges ≤ TH-09. The same measurement on Example7 is logged, not asserted. Both images and an overlay PNG (reference edges in red over the GPU image) go to `sunroom.out`.
- [ ] **Step 2:** Run → fail. Implement. Run → pass. If `getOffScreenImage` fails in SH3D's `javaw.exe`, stop and report it; no other capture method without a ruling.
- [ ] **Step 3:** Commit: `Measure GPU image alignment with SH3D's 3D view (AC-05-2)`.

### Task 9: Gate pack (M5) and docs

**Files:**
- Create: `plugin/src/windowsTest/java/sh3dgpu/ui/GoldenRenderWinTest.java` (`slow`), `docs/phase1-gate.md`
- Modify: `plugin/tools/m3_check.py` (`--golden`), `docs/phase1-log.md` (M3, M4, M5 sections), `docs/protocol-v1.md` (§8: where each obligation is met), `docs/decisions.md` (this plan's rulings and the execution's, dated), `CLAUDE.md` (rows; the parked "Export golden scenes (M2)" wording), both backlog files (carries closed with pointers)

**Interfaces:**
- Produces: `GoldenRenderWinTest`: each `required` golden home, read with `HomeFileRecorder`, rendered through `GpuPhotoController` with the real client at 1024 × 768 `standard`; records export s, load s, first frame s, render s, total s, VRAM peak, notes; copies `final.png` to `plugin/build/windows-out/gate/<id>/`.
- Produces: `docs/phase1-gate.md`: one row per gate criterion of spec §1 (AC-03-1/2, AC-04-1/2/3, AC-05-1/2/3, AC-06-1, AC-07-1, AC-08-1, AC-09-1/2, AC-10-1/2, AC-11-1) with status (passed automatically / for Suhayb), evidence (test, report, measured value vs threshold); then Suhayb's checklist: install the `.sh3p` (CMD `copy` command); GPU Photo… on his own home (device line, Render, Stop, Render again, Save PNG and JPEG and open them, AC-08-1); edit the home while rendering (AC-05-3, screen recording); AC-04-2 screenshots with SH3D started from a CMD where `set SUNROOM_RENDERER=C:\nowhere`, then `set CUDA_VISIBLE_DEVICES=-1`; two homes open; Use SH3D photo…; the golden images side by side with SunFlow; the gate go/no-go.

- [ ] **Step 1:** Write `GoldenRenderWinTest` and `--golden`. Run `.venv/bin/python plugin/tools/m3_check.py --golden` → 4 renders `done`. Look at each `final.png` (Read tool): fix anything wrong through a failing Windows test first.
- [ ] **Step 2:** Write the docs above. Run `./gradlew build windowsTest` → pass.
- [ ] **Step 3:** Commit: `Gate pack for Phase 1: golden renders from inside SH3D and the criteria checklist (M5)`.
- [ ] **Step 4 (Suhayb):** the checklist in `docs/phase1-gate.md`, then the Phase 1 go/no-go.
