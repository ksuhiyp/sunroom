# Decisions log

Newest first. One entry per non-obvious choice: date, decision, why, alternatives.
Entries up to 16 Nov 2026 were made in the claude.ai planning chat.

| Date | Decision | Why | Alternatives considered |
| --- | --- | --- | --- |
| 2026-11-19 | **Phase 2 Plan 1 checklist: go** (Suhayb, `docs/phase2-log.md`, “Suhayb's checklist: results”). Steps 4–5 and 8–11 pass: the lens line follows the camera (blank for Default, kept as built; the Fisheye line once the lens is Fisheye), the home is reused after Close and reopen and after a camera move, a lamp at 0 reloads, and a Stop while Example7 loads ends cleanly. `rent-A9`: a second render of the unchanged home reused the scene, first preview 7 s; its first load is about 15 s (from the logs; [TH-33] 10 s is met on the golden homes, Alps Hotel 4.75 s), export 2–3 s. Found on the way: `rent-A9`'s camera is the Default lens at 120°, not a fisheye, so the design's §1 item 4 / §6.7 premise was wrong and Plan 3's fisheye work does not change its image | His hands-on check is Plan 1's last criterion; the timings for `rent-A9` stay off git otherwise (design calls 10, 11). The first-load number is read from `renderer-stderr.log` and the job's `renderer.log` because his checklist renders were all reuses of a scene loaded at 21:50 | Re-run the first render with a fresh renderer for a stopwatch number (one more SH3D restart for him; the logs give the load to about a second) |
| 2026-11-19 | **Phase 2 Plan 1 (speed and framing), as built** (`docs/phase2-log.md`; the plan's rulings were approved by Suhayb the same day). Meshes go to LuxCore in memory through `Scene.DefineMesh` (lists of tuples, one mesh per glTF primitive); there are no PLY files, so R13's working-directory switch is gone and textures keep absolute paths. The renderer fingerprints the scene (SHA-256 of three digests: the glTF JSON without `cameras` and with camera nodes emptied, the BIN chunk, and `environment`, `lights` and `rootNode` of the `SH3D_render` JSON) and keeps the last built `Scene` in host memory only: one home, replaced by the next home's scene, dropped on `bye` and when a job fails while loading; an equal fingerprint re-applies only the camera, image, quality and pipeline. Protocol stays v1, additive: status `reusing`, `done.sceneReused`, `done.times.start_s` (seconds inside `Start()`; `render_s` and `firstSample_s` keep their meaning). **A Stop while the scene loads now ends the job `done` (stopped) and the renderer stays**: this moves the design's §3 non-goal “Stop while the scene loads” into Plan 1. The stop is seen between primitives, and (final fix wave) right after the package is parsed and between textures. **Not interruptible**: reading and hashing the package, `parse_package` (about 1 s for Alps Hotel's 170 MB package in WSL: 1.0 to 1.1 s in the whole-branch review, 0.78 to 0.94 s after the fix wave; larger homes longer), LuxCore's `Parse`, and a warm `RenderSession.Start()` (`start_s` 0.64 to 2.42 s in Task 6's runs, Alps Hotel 2.41 to 2.42 s), besides the cold kernel compile and denoising; a stop during LuxCore's `Parse` finds the scene complete and keeps it. So a Stop in those windows, on a large home, can still end in the client's TH-05 kill (“The renderer did not stop in time…”), which also drops the kept home. The client's kill rule is unchanged (a stop not answered within TH-05 kills the renderer). The Windows kill-path test `AC_07_1_aStopDuringLoadingKillsTheRendererAfterTH05` (R-F5, whose row keeps its text) was replaced by `AC_07_1_aStopDuringLoadingEndsTheJobStoppedWithinTH05`, so **the kill rule is now covered on Windows by no test**: only by the WSL scripted-renderer test `RendererClientTest` (`ignore-stop`) and the Phase 1 run of R-F5. The 1 px fix sets `scene.camera.screenwindow` on every job: LuxCore's default window for the image shape, moved one pixel along the vertical axis. GPU Photo shows “Using the loaded home…” for a reused scene and a line when the camera's lens is not Default; the row stays blank for the Default lens so the preview does not jump (Suhayb judges it in his checklist). The bars [TH-33] (first load) and [TH-34] (first preview of an unchanged home), 10 s each, live in `checks` of `config/tunables.json` (`sceneLoadMax_s`, `reRenderFirstPreviewMax_s`) until the workbook carries them. **Measured.** While planning (Alps Hotel, Windows): LuxCore's `Parse` of the PLY files 45.0 s, the same meshes through `DefineMesh` 2.98 s, a whole build 5.15 s; a kept `Scene` holds no VRAM (2289 MB with the session gone, 2300 MB after the probe); the offset is exactly one row (+1.000 and +0.969 px on the CPU). After the plan, on the four golden homes: first load 3.1 to 5.5 s (Alps Hotel 47.8 s before, 4.75 s now); every second render reused the scene, first preview 3.3 to 4.3 s; AC-05-2 p95 1.0 px (was 2.0), max 4.0 (was 5.83); AC-07-1 VRAM delta 0 MB with a scene kept; a Stop during loading ended `done` in 0.492 s on the same process | Loading was the longest wait (47.8 s for Alps Hotel, about a minute for `rent-A9`) and the same unchanged home loaded again on every Render; the measurement showed LuxCore's PLY reading was the cost, not the geometry work. With primitives added one at a time in Python a stop check costs one line, and without it every Stop during loading would kill the renderer and lose the kept home (now only one that lands in the uninterruptible windows can). The `.glb` contains the camera node, so `gltf.sha256` alone cannot be the key; host memory only, because AC-07-1 holds after every job | Merge primitives per material into a few hundred PLY files; an antivirus exclusion for the jobs folder (a Windows setting, an anti-goal of the design); keep the kill for a Stop during loading; `gltf.sha256` as the key; keep the scene in GPU memory, or keep more than one home |
| 2026-11-19 | **Phase 2 design approved** (Suhayb): `docs/superpowers/specs/2026-11-18-phase2-visual-quality-design.md`. Scope: fast loading and keeping an unchanged home loaded between renders, the 1 px offset, exposure and tone with a brighter/darker control, mesh and ceiling lights, fireflies and the grid pattern, unlit materials, the sky texture, the three lenses, a scripted side-by-side with SunFlow; gate on the four golden homes, his own home and two night versions. Stop while loading (moved into Plan 1 later that day, row above), the `denoising` status, subsampled previews, re-locating the renderer, the Windows out-of-memory path and CI regression move to Phase 3. Built as three plans in a row (speed and framing; look; camera and gate). Lamps keep real-bulb strength (`K_POINT` 240 W, not fitted to SunFlow's daylight balance); night renders stay darker than day but readable | Suhayb: GPU Photo should replace SunFlow on his own homes, and the same unchanged home loads for about a minute on every render (LuxCore reads the renderer's PLY files about 28x slower on Windows than on Linux). Lamp strength and the night look were his answers to the builder check | Comparison tool first, speed last (approach B); one plan (C); lamps fitted to SunFlow's balance with daylight; automatic exposure that makes night as bright as day |
| 2026-11-18 | **Phase 1 gate: go** (Suhayb). He did the checklist in `docs/phase1-gate.md` §4 on his PC, and all 12 steps pass. This completes the three hands-on criteria: AC-04-2 (screenshots), AC-05-3 (screen recording) and AC-08-1 (saved files). He judged the four golden homes side by side with SunFlow and found them fair first GPU images. Phase 2 may start. The branch `phase1-gpu-photo` merges into `main` only with his separate OK. The weak points (gate §3) and the carries (gate §5, Plan 3 backlog) stay open. Two things came up during the check. In step 2, objects in his own home looked stretched; the cause was the camera's fisheye lens, which Phase 1 renders as a pinhole. `done.notes` says so but the dialog does not, so a dialog warning went to the backlog. In step 9, the CPU screenshot first showed the no-renderer message, because SH3D runs as one process and keeps the variables of the window it started from; the step now says this | All 16 gate criteria pass: 13 by automated tests, the other three by his hands-on checks | No-go until the 1 px vertical offset (R-T8b) is fixed, which would give AC-05-2 a margin |
| 2026-11-17 | Phase 1 Plan 3 (GPU Photo and the renderer client): the plan's rulings, the controller's rulings (R-P1–R-P5, R-T2a–R-T8c, and R-F1–R-F5 after the final review) and the implementation choices of Tasks 2–9 are listed in the section “Phase 1 Plan 3: GPU Photo rulings and choices” below; R-T7d is the next row | One place for the client's and the dialog's choices, each with its reason and what it costs if wrong | One row each in this table (about 40 rows) |
| 2026-11-17 | R-T7d: the time halt counts rendering time from the moment `RenderSession.Start()` returns. The renderer enforces `haltTime_s` itself in its 0.1 s poll loop and no longer gives LuxCore `batch.halttime`; the sample halt stays LuxCore's (`batch.haltspp`); `frame.progress` uses the same clock. Stop, previews, denoising and the `done` fields are unchanged (`protocol-v1.md` §5.1, §6) | LuxCore's time halt counts from the start of `Start()`, which on a cold GPU compiles kernels for about 2 min (123 s measured, M3 `--cold`): a first-ever Draft (30 s) or Standard (120 s) render ended `done` with 0 samples and a black image | Pass `batch.halttime` only when the kernels are cached (two halt paths, and a cold run still needs the engine's halt); add the compile time to `batch.halttime` (unknown until `Start()` returns) |
| 2026-11-17 | Phase 1 Plan 2 (the exporter): the plan's rulings, the controller's rulings that change behaviour or the contract, and the implementation choices of Tasks 3–8 are listed in the section “Phase 1 Plan 2: exporter rulings and choices” below | One place for the exporter's choices, each with its reason and what it costs if wrong | One row each in this table (about 30 rows) |
| 2026-11-17 | R19: the package JSON's `quality.device` and `quality.denoise` are the renderer's defaults; a `render` message field (`device`, `denoise`) or a CLI option (`--device`, `--denoise` / `--no-denoise`) overrides them only when present | Contract §9 and the schema make both fields required, so the plugin writes them into the JSON; the first build ignored them (a JSON with `device: "cpu"` rendered on the GPU). The override keeps the CLI and tests able to force a device | Ignore the JSON's fields and always send them in `render`; the JSON wins over the message |
| 2026-11-17 | Quality presets changed from 64 / 256 / 1024 to **16 / 64 / 128 samples per pixel** (draft / standard / high); halt times and path depths unchanged. Values live in `config/tunables.json`; contract §9 mirrors them | Phase 0 measured guided OIDN: 64 spp + OIDN took 18.3 s for Example7 at 1024 px, against 188 s for 1024 spp. Guided denoising gives a usable image at far lower counts, so they drop to a quarter (draft, standard) and an eighth (high). Still placeholders until the Phase 2 look review | Keep 64 / 256 / 1024 (1024 spp took 188 s in Phase 0 and still showed caustic speckles); presets by time only |
| 2026-11-17 | Stop semantics (R16b, R17): the job checks `stop` before building the scene, before creating the LuxCore session, before starting it and every 0.1 s while rendering. LuxCore's first-run GPU kernel compile inside `Start()` (about 2 min, cold cache) cannot be interrupted, so the installer pre-warms the kernels, `preparing-gpu` is sent only when `HasCachedKernels()` is false, and the plugin's client kills and restarts the renderer when `done` does not arrive within TH-05 after `stop`. A stopped render is not denoised: `final.png` comes from the preview pipeline, `final.exr` is the raw film, `done.notes` has `stopped: not denoised` | AC-07-1 and TH-05 (2 s); the two OIDN runs alone take about 2 s at 1024 x 768, and the compile has no cancel call | Let a stop finish the denoising (breaks TH-05); a stop that waits out the compile; send `preparing-gpu` on every GPU job |
| 2026-11-17 | R7: error code `bad-message` is added to spec §6.3's list (`out-of-memory`, `no-device`, `bad-scene`, `busy`, `internal`). It answers an unparseable line, a non-object, an unknown `type` or a `render` with a missing or invalid field; it does not end a running job. `docs/protocol-v1.md` lists all six codes | A client's mistake must not look like a renderer bug (`internal`) or leave the client waiting for an answer that never comes. Additive: the plugin treats unknown codes generically | Reuse `internal`; ignore bad lines silently; exit on the first bad line |
| 2026-11-17 | R5: AC-07-1 is measured as follows. The VRAM baseline is the `nvidia-smi` reading taken after `hello` (renderer idle, CUDA context alive, whole GPU); the pass bar is a reading 3 s after `stop` within 100 MB of that baseline. The 3 s and 100 MB live in the `checks` block of `config/tunables.json` (`vramReturnAfter_s`, `vramReturnToleranceMB`), read by `win_e2e.py`, the Windows tests and `m3_check.py` (ruling R-T7a, Plan 3; first built as constants in `win_e2e.py`). The workbook has no row for them (`docs/requirements/review.md` §6) | `review.md` words the criterion as “returns to its idle level”; the CUDA context and other programs keep memory, so zero or a reading from before the renderer started cannot be the baseline. First measurement: 2622 MB idle, 3612 MB peak, 2622 MB after `stop` | Baseline before the renderer starts (the context would count as a leak); idle + 300 MB (the Task 7 brief's first wording, looser than needed) |
| 2026-11-16 | Phase 1 pass bar = the `review.md` wording wherever it rewords a criterion: AC-07-1 (after Stop the renderer's GPU memory returns to its idle level), AC-06-1 (timed from the first preview), AC-11-1 (an exporter test that an off light is not exported). Suhayb updates the workbook | Suhayb's answer of 16 Nov (Phase 1 design, section 2); the old wordings conflict with keeping the scene resident or cannot be measured | Keep the workbook wording; make the renderer exit after each render |
| 2026-11-16 | Daylight moves into Phase 1: sun and physical sky, architectural glass for thin glass, textures and guided OIDN denoising (CLAUDE.md phase plan put them in Phase 2) | Suhayb's answer of 16 Nov; all proven in Phase 0, and the first image should show a home lit by its lamps and by daylight through its windows | Phase 1 with lamps only and matte materials |
| 2026-11-16 | Claude also runs the Windows-side work from WSL: installs the renderer into `%LOCALAPPDATA%\Sunroom\` (no admin rights), runs SH3D's `javaw.exe` and the Windows renderer for automated tests. Suhayb does the hands-on checks inside SH3D and signs off the gate. Amends the 16 Nov row “Claude builds in WSL; Suhayb installs and tests on Windows” | Suhayb's answer of 16 Nov; GPU timings and OptiX can only be measured on the Windows PC, and WSL interop reaches it | Suhayb installs and tests by hand (the 16 Nov row) |
| 2026-11-16 | Renderer in Python: private Python 3.13 and LuxCore's official `pyluxcore` package, started by the plugin as a separate process over stdin/stdout. Windows runtime = Python 3.13.17 embeddable (SHA-256 checked) under `%LOCALAPPDATA%\Sunroom\renderer\` with the wheels of `render-core/requirements-windows.txt`. The “native sidecar” of 5 Nov is this program | Suhayb's pick (Phase 1 design, section 4): no compiler, quickest to a first image, the same program runs on Linux cloud workers, proven in Phase 0. Costs about 250 MB and 1–2 s start-up | C++ against `luxcore.dll` (LuxCore ships no SDK; needs Visual Studio Build Tools, admin, several GB; can replace this later); `luxcoreconsole.exe` (no live preview or stop) |
| 2026-11-16 | Contract axes: Z-up metre data under one Y-up root node `SH3D_world` in the `.glb` | Satisfies CLAUDE.md rule 5 and glTF's Y-up rule; viewers show the house upright, LuxCore drops the root | Plain Y-up `.glb` with Z-up only in `SH3D_render` (two frames to keep in sync) |
| 2026-11-16 | Add `KHR_materials_unlit` to the contract's extension list | Ratified standard for SH3D's “lighting off” materials (T11); no fake emission | Emissive fallback with an `extras` flag |
| 2026-11-16 | Linearise SH3D colours (sRGB → linear) before export | Same rule as texture images; picked mid-grey reflects 21.6 % like real paint, not SunFlow's 50.2 %; exposure control becomes important | Raw values like SunFlow; A/B switch decided at golden review |
| 2026-11-16 | Mesh-light power scales with emitting area (SunFlow parity, `A_REF` = 0.05007 m²); revisit after Phase 2 calibration | Keeps the brightness ratios users tuned in SunFlow | Fixed power per lamp |
| 2026-11-16 | P-001 approved: plugin named **Sunroom**, `GPU Photo…` in a **Tools** menu, licence **GPL v2 or later**; the renderer (`render-core`) gets its own licence, proprietary or Apache-2.0, chosen before it is first distributed | Suhayb's OK on the proposal below | See P-001 |
| 2026-11-16 | Claude builds in WSL; Suhayb installs and tests on Windows (SH3D 7.6.1 runs there) | Suhayb's answer; the plugin is platform-neutral Java, the renderer will need a Windows build (Phase 1) | Claude installs into the Windows plugins folder from WSL |
| 2026-11-16 | Plugin tests load the built `.sh3p` with SH3D's own `PluginManager`, on a classpath without the plugin's classes | Tests the real loader (version gate, required keys, class loading) instead of a copy of its rules | Unit tests on the properties file only |
| 2026-11-16 | Plugin bytecode targets **Java 8** (`--release 8`, `javaMinimumVersion=1.8`), compiled with the JDK 11 toolchain | Stock Linux SH3D bundles JRE 8u202 (build.xml:58, 1479–1482); a Java 11 plugin is skipped there. Suhayb's choice | Java 11 (as first briefed) |
| 2026-11-16 | Gradle 9 runs on user-local Temurin **21.0.13+9** (`~/.local/opt`, SHA-256 verified); compile and test use the JDK 11 toolchain | Gradle 9 needs Java 17+ to run. Suhayb approved the download | Gradle 8.14 on JDK 11 |
| 2026-11-16 | Golden scenes = SweetHome3DExample7 + Modern Flat, Tiny flat 35 m², Alps Hotel (3 optional extras), picked by measured content; `golden/scenes.json` + `fetch.py`; `.sh3d` files never committed | Gallery homes carry no licence (site: © Space Mushrooms, all rights reserved); SHA-256 keeps runs reproducible; stand in for Suhayb's own homes in AC-01-1 | Commit the files (licence, ~55 MB); Git LFS |
| 2026-11-16 | Python tools in a project-local `.venv` (uv), pinned in `requirements-dev.txt` | Arch's Python is externally managed (PEP 668); stays user-only, no sudo | `pip install --user --break-system-packages` |
| 2026-11-16 | Runtime target = installed SH3D **7.6.1** (Windows, `C:\Program Files\Sweet Home 3D`, bundled JRE 11.0.18): same version as the reference source, so no source/runtime differences to log | Read from the install's `SweetHome3D.jar`: `applicationVersion=7.6.1`, `Home.CURRENT_VERSION=7400` | — |
| 2026-11-16 | Build SH3D in a copy (`out/sh3d-build`, git-ignored), never inside `vendor/` | The default Ant target writes `build/` and `install/SweetHome3D-7.6.1.jar` into the source tree; a copy keeps `vendor/` byte-identical to upstream | Build in place (adds files under `vendor/`); Ant `-Dbasedir` (breaks relative `src` paths) |
| 2026-11-16 | JDK 11 (Temurin 11.0.33+10) and Ant 1.10.18 unpacked in `~/.local/opt`, SHA-256/512 verified | No sudo needed; Arch ships only a Java 27 runtime here; SH3D bundles Java 11 on Windows, so 11 is the runtime to match | `pacman -S jdk11-openjdk ant` (system-wide, needs sudo) |
| 2026-11-16 | Git root is `sh3d-gpu/` (branch `main`); SH3D source lives in git-ignored `vendor/SweetHome3D-7.6.1-src`; `.claude/settings.json` (Superpowers plugin) is force-added because the global gitignore excludes `.claude` | Matches CLAUDE.md layout and README setup; keeps 240 MB of upstream source out of history | Repo one level up tracking the source (first attempt, replaced with Suhayb's OK) |
| 2026-11-05 | Reference source is SH3D 7.6.1; build and test against the installed version | Newest source Suhayb supplied; 7.7 source not published | 7.5 source (older) |
| 2026-11-05 | Plugin declares `applicationMinimumVersion=7.4` | `PluginManager` compares against `Home.CURRENT_VERSION` = 7400 in 7.6.1; "7.6" is silently ignored | — |
| 2026-11-05 | v1 ships its own "GPU Photo" dialog instead of joining SH3D's renderer combo box | Renderers load via `Class.forName` from SH3D's class loader; plugins get a separate `URLClassLoader` | Installer that adds a JAR to SH3D's classpath and sets `rendererClassNames`; a fork |
| 2026-11-05 | Exporter copies `AbstractPhotoRenderer` helpers rather than calling them | Package-private, unreachable from the plugin class loader; GPL allows copying with attribution | Reflection (fragile) |
| 2026-11-05 | Exporter re-implements geometry rules G1–G13; SunFlow tuning T1–T12 is replaced | Audit of `PhotoRenderer` shows the photo path changes geometry, not only shading | Reading the 3D view's scene graph as-is (misses ground, ceilings, de-duplication) |
| 2026-11-05 | Ship as a plugin, not a fork | Plugin API reaches home, cameras and menus; no rebuild of SH3D needed | Fork SH3D |
| 2026-11-05 | Scene contract = glTF 2.0 + KHR extensions + `SH3D_render` JSON | Light, validated, toolable in Java and TypeScript; OpenPBR used as the material vocabulary | OpenUSD (heavy, no Java writer); direct LuxCore SDL |
| 2026-11-05 | Native sidecar process over stdin/stdout | Isolates GPU driver crashes and OOM; keeps JDK 11; clean GPL/Apache boundary; same binary becomes the cloud worker | In-process JNI; FFM (needs JDK 22+) |
| 2026-11-05 | LuxCoreRender 2.10.x (CUDA + OptiX) + OIDN 2.x | NVIDIA-only target; Apache-2.0; arch-viz focus | Cycles (fallback if other vendors needed), Mitsuba 3, OSPRay |
| 2026-11-05 | Scope: NVIDIA on Windows/Linux, stills only, physically based look; personal POC first, then cloud service | Suhayb's answers | Video; matching SunFlow's look |
| 2026-11-05 | GPL obligations: plugin GPL-compatible; cloud API and worker may stay closed | GPL follows distribution; SH3D is GPL v2-or-later, so GPLv3 + Apache-2.0 is possible | — (not legal advice) |

## Phase 1 Plan 3: GPU Photo rulings and choices (17 Nov 2026)

Plan: `docs/superpowers/plans/2026-11-17-phase1-plan3-gpu-photo.md`, approved by Suhayb on 17 Nov 2026 with its
rulings. R-P rulings were made by the controller before execution, R-T rulings while executing (R-T`<task><letter>`),
R-F rulings after the final whole-branch review; R-T7d is in the main table above. Measurements:
`docs/phase1-log.md` (M3–M5); the gate: `docs/phase1-gate.md`; what stays open:
`docs/superpowers/plans/2026-11-17-phase1-plan3-backlog.md`.

### The plan's rulings

| Decision | Why | Alternatives considered |
| --- | --- | --- |
| Process: the client starts `python\python.exe -X utf8 -m sunroom_render` from the renderer folder (protocol §8.3's second option: what `sunroom-render.cmd` runs). One process per SH3D session, shared by all homes, started by the first dialog, restarted on the next use after a crash; a JVM shutdown hook sends `bye` and kills the process after TH-05 | `Process.destroyForcibly()` then ends the renderer itself; Java 8 bytecode has no `Process.pid()` to kill a `cmd.exe` tree | Start `sunroom-render.cmd` and kill its process tree (needs the pid) |
| Kill rule: no `done` within TH-05 after `stop` → the process is killed and the job ends as stopped, last preview kept | LuxCore's cold kernel compile inside `Start()` cannot be interrupted (protocol §6) | Wait out the compile (about 2 min; breaks TH-05) |
| Dialog defaults: size = the home's stored photo size with “keep 3D view proportions” on; quality Draft; device `auto`, denoise on, halts from the preset; no device selector. Without a CUDA GPU the button reads **Render on CPU** and the device line names the cause. Asked while reviewing: no custom samples-per-pixel setting (Phase 3, UC-21); Draft, Standard and High only | Design §6.1 mock; AC-04-2 (GPU render disabled, SunFlow offered) | A device selector; a samples field |
| Stop while exporting: `SceneExporter` gets no cancel hook; Stop during the export cancels before `render` is sent. Closes Plan 2's carry | The largest golden home exports in 3.3 s or less (M2: Example7 3.24 s) | A cancel hook and progress in `SceneExporter` (Plan 2 carry) |
| Job folders: `<root>\jobs\<home>-<yyyyMMdd-HHmmss>\` with a marker `.sunroom-job`; after each job the `client.keepJobs` (5) newest marked folders are kept and older ones deleted; unmarked folders (`m2-*`, `ac-09-2`) are never touched. Save writes from the image in memory | Design §9 call 2; the marker keeps the prune away from folders the tools write; a pruned folder never breaks Save | — |
| AC-05-2 is measured on a test home of flat, distinctly coloured walls and boxes; golden homes are logged, not asserted | Textures and shadows make edges with no counterpart in SH3D's 3D view | Assert on a golden home (Example7 reads p95 48.4 px, from lighting and textures: M4) |
| AC-09-2 uses a generated package whose textures need more than TH-24 of VRAM. Its pass (an `out-of-memory` error with its message, or a detected renderer exit, then a working render) is superseded by R-T7b | Design §8: a generated scene with enough large textures to exceed 8 GB | — |
| AC-04-3 is opt-in (`m3_check.py --cold`). Its method (rename LuxCore's kernel cache in `%TEMP%`, time a cold and a warm render, put the cache back) is superseded by R-T7c | About 2 minutes of uninterruptible compile per run | — |
| Renderer: only the Plan 1 triage items the client depends on are fixed (Task 3: disk errors while building are `internal`, the result send is guarded, Phase 1 limits become notes); the rest stay in the Plan 1 backlog | Keeps Plan 3 on the client and the dialog; R-T7d was added when Task 7 found the time-halt bug | Clear the whole Plan 1 triage list |

### Controller rulings

| Decision | Why | Alternatives considered | Cost if wrong |
| --- | --- | --- | --- |
| R-P1: the scripted `FakeRenderer` implements all ten scenarios of the plan, and `RendererClientTest` exercises the three no other test needs (`no-gpu`, `out-of-memory`, `preparing-gpu`) | No scenario is dead test code | Leave unused scenarios untested | Three short tests |
| R-P2: `SceneExport` lives in `plugin/src/main/java/sh3dgpu/ui/` | The plan names the interface but not its file; `ui` is its only consumer | — | A file move |
| R-P3: one elapsed clock per job: `nanoTime` since `render()` was called (export included), refreshed on every renderer event and on each `tick()`; every m:ss shown (elapsed, “Exporting…”, “Loading…”, “Preparing GPU…”) uses it; the renderer's `elapsed_s` is not shown | The renderer's clock leaves out the export the user waited for | The renderer's `elapsed_s` | A label shows a few seconds more than the renderer's clock |
| R-P4: `JobFolders.prune` orders marked folders by the `.sunroom-job` marker's modification time (written at create), ties by folder name | Folder names start with different home names, so name order is not age order | Order by name | An older job survives a prune |
| R-P5: `GpuPhotoDialog` may accept a null `HomeController` only if the Windows test cannot build a real one. Not needed: `GpuPhotoDialogWinTest` builds SH3D's own, so the dialog requires one | Production always passes SH3D's | A null-tolerant dialog | One null check |
| R-T2a: a renderer line that fails to parse after `hello` is a protocol breach: written to the stderr log, the process killed, the job ended CRASHED; an unparseable first line makes the renderer unavailable | The renderer only writes valid lines, and ignoring a garbled `done` or `error` would leave the job open for ever | Skip the line | A render ends as “renderer stopped unexpectedly” on a line that could have been skipped |
| R-T2b: `RendererUnavailableException` is unchecked (with `reason()`). `render()` reserves the job slot at once (the busy check is atomic), then waits on the calling thread for a (re)started renderer's `hello` and throws, slot released, if none comes; callers call `render()` off the event thread. As built it waits `client.helloTimeout_s` + TH-06: the watchdog fails the hello at `helloTimeout_s` and kills the process before reporting | Keeps the plan's `throws RendererBusyException` and the four `JobOutcome` kinds | A checked exception | One extra catch in the controller |
| R-T2c: after `close()`, `hello()` and `render()` fail with `RendererUnavailableException` (“closed”); `close()` is only for SH3D's exit (the shutdown hook) and tests | `session()` never closes otherwise | — | None in production |
| R-T4a: after a stop (a stopped `done`, or STOP_TIMEOUT) the image stays the last decoded preview (none if none came), and Save is enabled when there is one; a stopped job's `final.png` is not loaded | The plan's kill rule (“last preview kept”) and AC-07-1 (“the last preview stays visible”); one rule for both stop outcomes | Load the stopped job's `final.png` | A saved stopped image lacks the last 0.4 s or so of samples |
| R-T4b: a home never saved is “Untitled” (`GPU_PHOTO.unsavedHome`) as the busy owner and `home` in its job folder's name | `HomeSnapshot.homeName()` is null then; `SunroomFolders.folderName` already used `home` | — | Wording |
| R-T4c: `GpuPhotoController.LABEL_KEYS` lists the `GPU_PHOTO.*` keys it reads | `PluginLoadingIT` checks they exist in the `.sh3p`'s `package.properties` | — | None |
| R-T6a: the dialog test also closes a running render, with the Close button and by closing the home through SH3D's `PluginManager`; the renderer must be idle within TH-05 + 1 s and a fresh dialog must render. The brief's close after `done` stays | Review Focus 1 is the check's purpose, and a close after `done` cannot fail | Only the brief's close after `done` | About 10 s more Windows test time |
| R-T7a: R5's pass bar goes into `config/tunables.json` as `checks` (`vramReturnToleranceMB` 100, `vramReturnAfter_s` 3); the Windows tests, `m3_check.py` and `win_e2e.py` read it | The anti-goal forbids values typed into tests, and the workbook has no threshold for it (Plan 1 backlog) | Constants in each tool (R5 as first built) | One block to move into the Thresholds sheet later (`review.md` §6) |
| R-T7b: AC-09-2 passes on any outcome the requirement allows: `error out-of-memory` with the memory message, CRASHED with the crash message, or `done` on the GPU (not stopped) for a package whose decoded texture size exceeds the VRAM `hello` reports (out-of-core). In every case SH3D's Java survives, the home is unchanged and the next Draft render ends `done`; the test and `m3_check.py` record which outcome occurred. Supersedes the plan's “error or exit” | requirements.md AC-09-2: “a clear out-of-memory message or an out-of-core render; SH3D never crashes” is the binding criterion (design §2 item 5). On this PC the NVIDIA driver's system-memory fallback renders the package out of core | Set NVIDIA's “CUDA – Sysmem Fallback Policy” to “Prefer No Sysmem Fallback” for the renderer's `python.exe` (users keep the default); a bigger package (host memory already fell to 15 MB free) | The error message path is never exercised against the real renderer on this PC (flagged in `docs/phase1-gate.md`) |
| R-T7c: `m3_check.py --cold` gives the cold and the warm render new empty `TEMP`/`TMP`, `OPTIX_CACHE_PATH` and `CUDA_CACHE_PATH` folders (under `jobs\m3-cold`, deleted afterwards) instead of renaming the user's cache; the user's `%TEMP%\luxcorerender.org` is only listed, before and after. Pass: the cold render sends `preparing-gpu`, and `preparing-gpu` → first frame ≤ TH-03; the warm render sends none. Supersedes the plan's rename | Renaming `cuda_kernel_cache` left LuxCore's `ocl_kernel_cache` `.ck` entry, so `HasCachedKernels()` stayed true and the run was not cold (no `preparing-gpu`, first frame 14.4 s). M1's empty folders gave a true 126.7 s first run, and the user's caches are never moved | Rename the whole `luxcorerender.org` folder | One more 2–3 min uninterruptible compile per `--cold` run |
| R-T8a: both edge maps are thinned by non-maximum suppression along the Sobel gradient (Canny's four directions) before the distance; the strongest-fraction selection stays. Supersedes the brief's raw-Sobel measure | The GPU image's antialiased edges are bands 3–4 px wide, so the raw measure read a true 3 px shift as 2 px and could pass a real AC-05-2 violation | A smaller edge fraction for the GPU image | A more complex helper; the test home's p95 rose from 0.0 to 2.0 px, at TH-09 |
| R-T8b: the GPU image's 1.0–1.3 px downward offset from the pinhole projection (SH3D's 3D view: within 0.15 px) is not fixed in Phase 1; it goes to the Phase 2 backlog | It is within TH-09; the cause is in the renderer or LuxCore's camera raster or film row convention, outside the plan's renderer scope | Fix the renderer now | A 1 px systematic offset ships in Phase 1 |
| R-T8c: AC-05-2 is recorded as passed at the limit (p95 2.0 px vs TH-09 2 px), with its cause known (R-T8b), and flagged to Suhayb as the first thing that could fail the gate | The criterion passes; the plan keeps renderer changes to what the client needs | Fix R-T8b before the gate | The check may flake if the offset grows; Suhayb may prefer the fix first |

### Final review rulings (17 Nov 2026)

The final whole-branch review (770d606..9c43105) found the branch ready to merge with fixes; these rulings bound the
fix wave that followed.

| Decision | Why | Alternatives considered | Cost if wrong |
| --- | --- | --- | --- |
| R-F1: the dialog's samples figure is `min(samples, target)/target` when the job has a sample halt (`target` > 0), else the count alone; the exact count stays in `done.samples` and the logs (protocol §8.5) | LuxCore works in batches, so a Draft job showed “122/16”; the figure now agrees with the progress bar, which stops at 100 %, and never reads above the target | The raw count (as built); the count alone once past the target | The label under-states LuxCore's batch overshoot |
| R-F2: the four M5 golden images and the dialog test's screenshot are copied to `%LOCALAPPDATA%\Sunroom\gate\phase1-m5\` on the Windows PC (`<id>.png`, `gpu-photo-dialog.png`), not committed; `docs/phase1-gate.md` points there | `golden/README.md`: renders of the gallery homes stay internal, and the repository may get a remote; `plugin/build` is replaced by the next run and goes with the worktree | Commit them; leave them in `plugin/build` | The images live outside git and are lost if Sunroom's app-data folder is cleared |
| R-F3: `GpuPhotoController` keeps its unread `ExportConfig` parameter | The plan's signature, documented in the class; likely needed for the presets of Phase 2 and 3 | Drop it | One unused parameter |
| R-F4: a renderer missing when GPU Photo first opens in an SH3D session stays missing until SH3D restarts (`RendererClient.session()` locates it once). `GPU_PHOTO.unavailable` says to restart Sweet Home 3D after installing the renderer; `GpuPhotoAction`'s javadoc and this file no longer say that reopening the dialog finds it; locating it again is in the Plan 3 backlog | The code as built and reviewed; installing the renderer is a separate step, normally done before SH3D starts | Locate the renderer again on each dialog opening or each start | Suhayb restarts SH3D after installing the renderer |
| R-F5: the final review's triage of the deferred findings is adopted: its fix-before-merge list is fixed in the fix wave, everything else is in the Plan 3 backlog. Its Important 2 (a Stop or Close while the scene loads, during the cold compile or during denoising always ends in the TH-05 kill, and no Windows test had driven the client's `destroyForcibly` path against the real renderer) is fixed with one Windows test, `RendererClientWinTest.AC_07_1_aStopDuringLoadingKillsTheRendererAfterTH05` (STOP_TIMEOUT within TH-05 + 0.5 s, the process gone, VRAM back within `checks` of the post-hello reading, the next render on a new process), and corrected gate wording (AC-07-1 row, step 8); making loading stoppable is in the backlog | The kill is the designed behaviour (plan ruling “Kill rule”); what was missing was its proof on the real renderer and wording that tells Suhayb what he will see | Make `scene_loader.build_scene` stoppable now (a renderer change late in the plan: reinstall and re-run M3) | A Stop or Close while the scene loads keeps ending with a kill, by design, now proven (2.1 s on the RTX 3070 Ti) and documented |

### Implementation choices (Tasks 2–9)

| Decision | Why | Alternatives considered |
| --- | --- | --- |
| Renderer client threads (Task 2): per process a watchdog, a reader and a writer (UTF-8, one flush per line); per client one “Sunroom renderer events” thread on which every callback runs in order (job listeners, busy listeners, `hello()` futures); one lock, never held during a callback, a process start, a wait or a kill | The watchdog and `close()` can end a job too, and one queue keeps `finished` after the last `frame`; a slow listener cannot stop stdout being drained | Callbacks on the reader thread (the plan's wording) |
| The process is started on the watchdog thread, so `hello()` never blocks (Task 2) | `GpuPhotoController.open()` calls `hello()` on the event thread | Start it on the caller's thread |
| `FakeRenderer` has 12 scenarios: the plan's ten plus `garbled-hello` and `garbled-line` for R-T2a; `crash-mid-render` and `out-of-memory` fail only a folder's first job, so “the next render works” uses the same command (Task 2) | Tests of recovery need a scenario that recovers | — |
| `RendererClient.session()` locates the renderer once, when GPU Photo first opens: a renderer installed while SH3D runs is found after SH3D restarts, and the not-installed message says so (Task 2; R-F4) | `RendererCommand` is fixed when the client is built, as the plan's constructor says | Locate again before each start |
| The controller's worker is one session-wide single-thread executor (“Sunroom GPU Photo worker”), never shut down; each dialog opening builds a new controller, which asks for the `hello` again, so a renderer that failed to start is started again (a renderer not installed when GPU Photo first opened stays missing until SH3D restarts, R-F4); every submission catches `RejectedExecutionException` (Tasks 4, 6) | Frames stay in order; a job that outlives its dialog still prunes; a refused task must not throw on the event thread | One worker per dialog, shut down on close (loses that job's prune) |
| `ViewState` has one message with an `error` flag; the controller's `ExportConfig` parameter is kept for the plan's signature and not read (Task 4) | The dialog has one message area, red for an error; the renderer applies the preset, the client owns the timings | Separate error and info messages |
| `ImageSaver` writes `.sunroom-save-<uuid>.tmp` with `CREATE_NEW` in the target's folder, then moves it over the target; `PhotoSize.hasProportions` guards `heightFor` (Task 5) | `Files.createTempFile` makes owner-only files on POSIX and the move keeps that; a hidden or detached 3D view has no area (SH3D then keeps the height) | `Files.createTempFile` |
| The dialog: the height is disabled while “keep 3D view proportions” applies, and with no usable 3D view the box is disabled and the height editable; neither the size nor the dialog's position is written to the home; Save… offers PNG and JPEG (no “All files”), adds the filter's extension unless one is typed, confirms a replace, saves on a daemon thread and shows a failure as a plain message; Escape closes, Enter renders (Task 6) | Design §3: the open home is not changed (SH3D's own dialog writes both); `PhotoSize` has no `widthFor` | SH3D's behaviour: type a height and derive the width |
| `integrationTest` runs with `java.awt.headless=true`; `GpuPhotoDialog.LABEL_KEYS` lists the dialog's 26 keys, and `PluginLoadingIT` checks that every key the controller, the dialog and the action read is in the `.sh3p` and that no `GPU_PHOTO.*` key is unread (Task 6) | Reading the dialog's keys initialises a `JDialog` subclass, and WSLg lacks `libXtst` | — |
| `WinTestKit` holds what the GPU Photo Windows tests share: config, homes, exports, renderer clients of the test's own, `tasklist`/`taskkill`/`nvidia-smi`, recorders of jobs and controller states, and the measurements each test writes for `m3_check.py` before it asserts (Task 7) | One copy of the wiring the tests share (the Task 7 review found copies) | Helpers in each test class |
| The AC-09-2 package (`make_vram_hog.py`): the fixture room, its floor cut into ceil(1.5 × TH-24 / (8192² × 4 B)) = 48 tiles, each with its own flat-colour 8192 × 8192 RGB PNG: 12 GiB counted at 4 bytes per texel, 9 GiB decoded, 10.4 MB on disk (Task 7) | A large VRAM need from tiny files; TH-24 read from config | — |
| `m3_check.py` runs each Windows class in its own `windows_test.sh --select` run, keeps each class's measurements, JUnit XML and `console.log` in `plugin/build/m3/<class>/` (the next run replaces `windows-out`), re-checks every bar itself from `config/thresholds.json` and `checks`, treats a missing measurement as a failure, and exits 1 on any failure; it writes the AC-09-2 package only when it is missing (Task 7) | The tests assert, but one JSON report with every number is the M3 evidence; a class that crashes before writing its measurements must not pass | — |
| `windows_test.sh` leaves out tests tagged `slow` unless `--select` or `--include-slow` is given, and passes ASCII `-Dname=value` to the test JVM (Task 7) | `./gradlew windowsTest` stays a few minutes; `m3_check.py` passes the AC-09-2 package's folder | — |
| The edge measure (Task 8): Sobel on Rec. 709 luma of the 8-bit values, in integers; an edge is a pixel at least as strong as the `ceil(fraction × N)`-th strongest (ties kept, zero gradient and the border never); exact Euclidean distance transform (Felzenszwalb–Huttenlocher); nearest-rank percentile | Exact and deterministic; equal steps tie exactly | — |
| The AC-05-2 test home's sun (Task 8): latitude 23.44° (the Tropic of Cancer), longitude 0, UTC, 12:00 on 21 June 2026: the sun stands about 89.6° high and shadows are about 2 cm long | The plan ruling: shadows make edges with no counterpart in the 3D view | — |
| `GoldenRenderWinTest` (Task 9) renders the four homes with one renderer client, as one SH3D session would, through `GpuPhotoController` at 1024 × 768 Standard; export, first frame and total are timed from the Render click, the rest are the renderer's `done.times`. `m3_check.py --golden` runs it instead of the M3 classes (it cannot be combined with `--cold`) | The gate is “the golden homes render from inside SH3D”; the user's wait starts at the click | One renderer per home; render through the bare client (skips the controller) |

## Phase 1 Plan 2: exporter rulings and choices (17 Nov 2026)

Plan: `docs/superpowers/plans/2026-11-17-phase1-plan2-exporter.md`, approved by Suhayb on 17 Nov 2026 with its
rulings. R-numbers are the controller's rulings made while executing it. Citations: `PR` = `j3d/PhotoRenderer.java`,
`APR` = `j3d/AbstractPhotoRenderer.java`, under `vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/`. Process-only
rulings (R1, R3, R5, R7–R9: accessor and signature shapes, class layout, test names, Step 4 left to Suhayb, how the
validator lockfile was made) are not repeated here.

### The plan's rulings

| Decision | Why | Alternatives considered |
| --- | --- | --- |
| Phase 1 scope inside the contract: `lights.mesh` and `lights.area` are written as empty arrays; light-source shapes (G10) export as ordinary materials (`G10.lightSourceShapes`), fully transparent ones are skipped (`G10.skippedInvisibleEmitters`); no sky-texture map (G11 is Phase 2), so `sky.mode` is `physical` by day and `none` at night; 3D labels and polylines are skipped (`D1.skippedItems`) | Phase 1 design §3/§6.1: the renderer draws point lights, sun and sky; the schema's object types have no slot for labels or polylines, which are rare in photos | Mesh and ceiling lights now (Phase 2 work in the renderer) |
| Normals are transformed by the inverse transpose and normalised; an array with any NaN or zero-length normal is dropped whole (G8, extended) | SH3D transforms normals like positions (APR:336–342), which bends them under non-uniform scale; glTF requires unit normals | Copy SH3D's transform and normalise after (wrong direction under non-uniform scale) |
| UVs: `v = 1 − t`, after G14 generation and the baked texture transform | Java 3D `t` runs up, glTF `v` runs down | `KHR_texture_transform` with a flip (contract §11 flag 5 keeps it unused) |
| Textures: the original file bytes are embedded when the texture's URL holds PNG or JPEG; otherwise the decoded image is encoded as PNG. A texture has alpha only if some pixel has alpha < 255. One glTF image per Java 3D `Texture` | No re-encoding, smaller `.glb`; an alpha channel that is fully opaque must not make a material blend | Always re-encode as PNG (bigger, slower); alpha from the image type |
| Package names `scene.glb` + `scene.sh3d_render.json`; the folder carries the home name. Export Render Scene… defaults to `%LOCALAPPDATA%\Sunroom\exports\<home>-<yyyyMMdd-HHmmss>\` | Fixed names keep the renderer and tests simple; the folder says which home | `<home>.glb` names (non-ASCII file names inside the package) |
| Tests that build Java 3D nodes run on Windows: a JUnit 5 console launcher started from WSL in SH3D's own `javaw.exe` with its launcher options (`windowsTest`) | Java 3D refuses headless mode (Phase 0; re-checked 17 Nov) | Xvfb in WSL; manual checks in SH3D |
| Validator: Khronos `gltf-validator` 2.0.0-dev.3.10 installed project-local with `npm ci` into `plugin/tools/gltf-validator/node_modules` (lockfile committed) | AC-10-1 needs it; Plan 1's unplanned `npm install` was refused, so the plan asked for approval | `npx` on every run (network each time) |

### Controller rulings that change behaviour or the contract

| Decision | Why | Alternatives considered | Cost if wrong |
| --- | --- | --- | --- |
| R2: the `.glb` has `scene: 0`, `scenes: [{nodes: [0]}]`; the first node added (`SH3D_world`) is the root; `asset = {version "2.0", generator "Sunroom"}` | The plan named no root API, and Task 7 needed one | An explicit `setRoot(index)` call on `GlbWriter`; the root passed to `write()` | A small `GlbWriter` API change |
| R4: `doubleSided` stays per primitive; the exporter sets it on a copy of the mapped material, so single- and double-sided variants stay apart in the material dedup | A thin part (G6 reversed copy removed, or `CULL_NONE`) must render from both sides without changing other users of the material | Pass the flag into `MaterialMapper` (changes its interface); make every material double-sided | Move one flag into `MaterialMapper` |
| R6: every text file the exporter and the tests write is UTF-8, never the platform default | The Windows JVM default is Cp1252; homes and folders have non-ASCII names (Review Focus 1) | The platform default (mangles non-ASCII names on Windows); `-Dfile.encoding=UTF-8` (SH3D's launcher does not set it, so the plugin cannot rely on it) | None |
| R10: wall, room and ground materials stay `OPAQUE` even when their texture has alpha | Contract §4 G4 says “always OPAQUE … whatever SH3D transparency says”; §5's textured row was ambiguous | Let a wall, floor or ground texture with alpha blend (§5's textured row) | One condition and one test in `MaterialMapper` |
| R11: a transparent, untextured shape with no `Material` maps to unlit, not glass | PR:1340 and PR:1392–1401 do so; the glass tint needs a diffuse colour that only a `Material` has | Glass with a made-up white tint | One branch |
| R12: `sun.azimuth_deg` = SH3D `Compass.getSunAzimuth(time)` in degrees, clockwise from true north, before `northDirection`; informational only (the renderer uses `sun.direction`). Contract §7 now defines it | The contract and schema left it undefined, and the example's 216.4 was made up | The azimuth after `northDirection` (relative to the plan's axes); a mathematical angle from east | One conversion and the contract line |
| R13: hidden pieces inside a visible furniture group are not exported: no geometry (SH3D hides it too, G5) and no point lights. SunFlow still lights a hidden grouped lamp (PR:229–235, 362–367: no visibility check); we treat that as an SH3D quirk | A hidden lamp lighting the photo surprises users | SunFlow parity: a hidden grouped lamp still lights the photo | If Suhayb wants parity: include invisible group lights in `HomeSnapshot`, one condition |

### Implementation choices (Tasks 3–8)

| Decision | Why | Alternatives considered |
| --- | --- | --- |
| Normals: the inverse transpose is computed as sign(det) · cofactor matrix; a singular 3×3 (determinant below 1e-12 of the product of its row lengths) falls back to SH3D's position-like transform (APR:343), then normalises (Task 3) | No division; the sign keeps mirrored (`modelMirrored`) normals outward; a singular matrix has no inverse | Invert with `Matrix3d.invert` (throws on singular) |
| G8 extended: infinite normals and NaN or infinite UVs are unusable too, and drop the whole array (Task 3) | A glTF `FLOAT` accessor cannot hold NaN or infinity; SH3D lets a NaN UV through (`Math.abs(NaN) > 1E9` is false) | Clamp or zero the bad values (invents data) |
| Extractor departures where SH3D would throw or give wrong data (Task 4): indexed fan arrays read as `IndexedGeometryStripArray` (PR:854 casts them to the wrong class); generated UVs of indexed arrays use the coordinate index (APR:410–414 reads the texture-coordinate index); a disabled or non-`OBJECT_LINEAR` `TexCoordGeneration` keeps the array's own UVs (PR leaves zeros); `USE_COORD_INDEX_ONLY` uses the coordinate indices for normals and UVs; a by-reference array that is not a float array fails with a clear message (PR:919–984 reads only floats); a null appearance and a shape name that is not a `String` are handled. A primitive without UVs is written untextured, not counted | Each is a case where SH3D's code fails or misreads Java 3D's own meaning | Copy SH3D's code exactly (fails on the same models) |
| Java 3D rescales a non-power-of-two texture image when it loads it, so a texture embedded from its decoded image (not its file bytes) has the rescaled size (Task 5) | That is the image Java 3D holds; the original bytes are used whenever the URL has them | Re-read the original file in every case (not always reachable) |
| Point lights (Task 6): `LightExporter` skips, in order, a light at power ≤ 0 (silently), a light on a hidden level (`G15.skippedLights`), a light with light-source material names (`G16.lightsWithoutPointSources`); a source whose model cannot be loaded is counted `G17.unplacedSources`; the copied `getDeformation` has a null guard | AC-11-1 (an off light contributes nothing) and SH3D's own order; a broken model must not stop the export | Fail the export on an unplaced source |
| Camera and compass (Task 6): a field of view ≥ π is rejected; latitude and longitude are clamped to the schema's range (a float π/2 is 90.0000043°) | A perspective camera cannot hold 180°; the schema would reject 90.0000043 | Clamp the field of view (hides a broken home) |
| Lights and report (Task 7): `LightExporter` caps power at 1 (`T1.clampedPowers`); a source without a diameter gets the 3.25 cm default silently, as PR:1440–1444 does, and a source whose diameter × width gives a radius that is not a positive finite number (a diameter of 0) gets the same default, counted `T1.defaultedRadii`; a texture that holds no image is counted `G8.texturesNotEmbedded` | The schema's `sh3dPower` is 0–1 and `radius_m` must be positive | Reject the light |
| Package details (Task 7): Export Render Scene… defaults to `~/.local/share/Sunroom/exports` outside Windows; `sky.groundAlbedo` is written only with the physical sky; `TEXCOORD_0` only on primitives whose material has a texture; an item with no geometry is listed in `objects[]` with `nodes: []` | No `%LOCALAPPDATA%` elsewhere; `sky2` is the ground albedo's only consumer, in Phase 2 (the Phase 1 renderer reads no `groundAlbedo`, backlog carry); unused UVs are dead bytes; `objects[]` stays the full id map (Alps Hotel: 322 items on levels above the selected one export no geometry, as in SH3D's 3D view) | Leave geometry-less items out of `objects[]` |
| R14: G6 compares triangles in metres, as the file holds them, still per Java 3D geometry array; not in Java 3D centimetres as PR:891–895 does (Task 8) | The golden homes' Porch light and Wall spotlight models hold face copies whose vertices differ in the sixth decimal: one float apart in centimetres, the same float in metres, so the file held reversed duplicates (found by `GoldenExportWinTest`; 8 triangles in Example7, 28 in Alps Hotel) | Keep SH3D's frame and let the check tolerate them (the file would break G6) |
| R15: the export report always holds the counters of G5–G8 (`invisibleShapes`, `transparentShapes`, `removedTriangles`, `doubleSidedPrimitives`, `reversedGeometries`, `droppedNormalArrays`, `droppedUvArrays`, `texturesNotEmbedded`), 0 when nothing was removed (Task 8) | AC-10-2 reads them as evidence that each rule ran; an absent counter cannot say “ran, found nothing” (Tiny flat had no G8 entry) | Counters only when non-zero (the Task 3–7 behaviour) |
| A shape SH3D draws textured whose image the export cannot show (UVs dropped by G8, or a texture that did not embed) is never glass: it keeps its lit or unlit colour and, when transparent (not wall, room or ground), blends with `baseColorFactor.a = 1 − t`; `MaterialInput.textured()` survives `withoutTexture()` to tell (final review) | SunFlow keeps such a shape textured with opacity (T10, PR:1279–1289) and makes glass only of shapes without a texture (T9, PR:1338–1368); a curtain or plant must not turn into a pane of glass because its UVs were bad | Fall through to glass (the Task 7 behaviour); document the difference in contract §12 only |
| `plugin/tools/windows_test.sh --timeout SECONDS` (default 1800): when the run overstays, `timeout --foreground -k 30` ends the WSL relay and the script kills the run's own `javaw.exe`, found by a `-Dsunroom.wintest.run=<id>` marker on its command line, with `taskkill.exe /T /F`; the launch reads stdin from `/dev/null` (Task 8, Task 1 carry) | `timeout` alone leaves `javaw.exe` running on Windows; the marker never touches SH3D or another `javaw.exe`. Plain `timeout` from a terminal moves the relay to a background process group, where a relay that touches the terminal stops until the limit (Task 8 review, shown with `cmd.exe`) | JUnit's `junit.jupiter.execution.timeout.default` (cannot end a hung JVM, a modal dialog or a JVM that failed to start) |
| 17 Nov 2026 (Task 9, Suhayb's Step 4 finding): Export Render Scene…'s folder chooser picks a **parent** folder (default `%LOCALAPPDATA%\Sunroom\exports`, created first if missing), and every export gets its own `<home>-<yyyyMMdd-HHmmss>` subfolder in it, created on the export thread with `Files.createDirectory`; a taken name (folder or file) gets `-2`, `-3`, … so an export never writes into or replaces an existing package. Supersedes the first build's “the chooser returns the export folder itself” | Step 4 found that a `JFileChooser` in `DIRECTORIES_ONLY` mode drops a suggested folder that does not exist yet and returns its current folder, so both exports went into `exports\` and the second replaced the first (plan ruling: one `<home>-<ts>` folder per export). Offering only an existing folder (the parent) cannot be dropped; one folder per export never overwrites; creating the folder with one `createDirectory` call makes the name check and the creation a single step, also for two exports queued in the same second | A `FILES_AND_DIRECTORIES` save-style dialog (a file name field for a folder, a different look from SH3D's other dialogs); detecting that the chooser returned the parent and appending the name (cannot tell a user who meant the parent from the bug); creating the suggested folder before opening the chooser and deleting it on cancel (writes to disk before the user agreed, and a crash leaves an empty folder) |

## Proposal P-001: plugin skeleton (approved 16 Nov 2026)

Status: **approved and scaffolded 16 Nov 2026** (`plugin/`, commit “Scaffold the Sunroom
plugin”). The skeleton has the plugin class, the `GPU Photo…` action (an “installed” message
for now), the properties and the integration tests. `Export Render Scene…` and the
`exporter` classes below are Phase 1 work.

### Java 8 on Linux (decided 16 Nov 2026: Java 8)

`build.xml` packs a **Java 8** runtime into the official Linux tarball (`javaHome_linux_x64 =
jre1.8.0_202`, build.xml:58, copied to `runtime/` at 1479–1482). Windows ships Zulu 11
(build.xml:52; your install has 11.0.18) and macOS Zulu 15 (build.xml:53–54). A plugin compiled for Java 11 with `javaMinimumVersion=11` is rejected on
stock Linux SH3D, with only a `System.err` line (PluginManager:188–193). Linux is a target
platform.

- **Recommended:** compile with `--release 8`, declare `javaMinimumVersion=1.8`. Costs: no `var`,
  no `java.net.http` (use `HttpURLConnection` in Phase 4). SH3D itself targets 1.8 (build.xml:44–49).
- **As briefed:** `--release 11`, `javaMinimumVersion=11`; Linux users must run SH3D on Java 11+.

Both options build with the JDK 11 toolchain. Unconfirmed on a real Linux install; worth one check.

### Gradle layout

```
plugin/
  settings.gradle.kts           rootProject.name = "sh3d-gpu-plugin"
  build.gradle.kts              see below
  gradle/wrapper/               wrapper pinned with distributionSha256Sum
  gradlew, gradlew.bat
  src/main/java/sh3dgpu/plugin/      Plugin + actions        (SH3D plugin, model, viewcontroller)
  src/main/java/sh3dgpu/ui/          GPU Photo dialog (Phase 1)
  src/main/java/sh3dgpu/sidecar/     process + protocol client (Phase 1)
  src/main/java/sh3dgpu/exporter/    the only package that imports javax.media.j3d / javax.vecmath
  src/main/resources/ApplicationPlugin.properties
  src/main/resources/sh3dgpu/plugin/package.properties   action labels (localisable)
  src/test/java/...                  JUnit 5, each test tagged with its AC id
  src/test/resources/                small .sh3d fixtures
```

`build.gradle.kts` (sketch):

```kotlin
plugins { java }

java { toolchain { languageVersion.set(JavaLanguageVersion.of(11)) } }
tasks.withType<JavaCompile>().configureEach { options.release.set(8) }   // Java 8 bytecode (decided 16 Nov)

// Machine-specific: set in ~/.gradle/gradle.properties or pass -P. Never committed.
val sh3dJar   = providers.gradleProperty("sh3dJar").get()     // .../lib/SweetHome3D.jar
val java3dDir = providers.gradleProperty("java3dDir").get()   // .../lib/java3d-1.6 (or lib/ in a source build)
val sh3d = files(sh3dJar) + fileTree(java3dDir) { include("j3dcore.jar", "j3dutils.jar", "vecmath.jar") }

dependencies {
    compileOnly(sh3d)                       // provided by SH3D at runtime, never packed
    testImplementation(sh3d)                // tests run against the same jars
    testImplementation(platform("org.junit:junit-bom:5.+"))   // exact version pinned at scaffold time
    testImplementation("org.junit.jupiter:junit-jupiter")
}

tasks.jar { archiveExtension.set("sh3p") }  // a .sh3p is a JAR; output build/libs/*.sh3p
tasks.test { useJUnitPlatform() }
```

- **Compile against:** this machine's install,
  `sh3dJar=/mnt/c/Program Files/Sweet Home 3D/lib/SweetHome3D.jar` and
  `java3dDir=/mnt/c/Program Files/Sweet Home 3D/lib/java3d-1.6` (both 7.6.1). CI or a clean clone can
  point at the source build instead (`out/sh3d-build/build/SweetHome3D.jar`, `out/sh3d-build/lib`).
- **No runtime dependencies** in the `.sh3p` for v1: the glTF/GLB and JSON writers are small and
  hand-written, which keeps the plugin small and free of class clashes with other plugins.
  Test-only: JUnit, a JSON Schema validator; `gltf-validator` runs from CI via `npx`.
- **Gradle runtime (decided):** Gradle 9 on Temurin 21 (`~/.local/opt/jdk-21.0.13+9`); the
  toolchain JDK 11 is found through `org.gradle.java.installations.paths` in
  `~/.gradle/gradle.properties` (machine-specific, not committed).
- **Thresholds in tests:** a small generator turns the workbook's Thresholds sheet into
  `config/thresholds.json`; tests read it, never literals (CLAUDE.md). Needs `openpyxl`, which is
  not installed here (`xlsx_to_md.py` needs it too).

### Action name and menu

| Action prefix | `NAME` | `MENU` | `TOOL_BAR` | Use case |
| --- | --- | --- | --- | --- |
| `GPU_PHOTO` | `GPU Photo…` | `Tools` | false | UC-03, UC-05 (AC-03-1) |
| `EXPORT_RENDER_SCENE` | `Export Render Scene…` | `Tools` | false | UC-10, [UC-32] diagnostics |

SH3D has no Tools menu by default (File, Edit, Furniture, Plan, 3D view, Help: HomePane:1334–1343),
so the first plugin asking for `Tools` creates it before Help, and later ones join it
(HomePane:1346–1379). Labels live in `package.properties` so they can be translated.
Alternative: put `GPU Photo…` in the **3D view** menu next to SH3D's own “Create photo…”
(needs AC-03-1 reworded).

### `ApplicationPlugin.properties`

All eight required keys (PluginManager:185–209), plus the optional `id`:

```properties
id=sunroom
name=Sunroom
class=sh3dgpu.plugin.GpuRenderPlugin
description=GPU photo rendering for Sweet Home 3D (NVIDIA, LuxCoreRender), run in a separate process.
version=0.1.0
license=GNU GPL v2 or later
provider=Suhayb
applicationMinimumVersion=7.4
javaMinimumVersion=1.8
```

Unit test `AC_03_2_PluginPropertiesTest` checks the eight keys and runs the version check
copied from PluginManager:239–257 against 7400.

### Name (proposed): **Sunroom**

A sunroom is the room in a house built to be full of light: short, home-and-light, and it reads
well as “Sunroom for Sweet Home 3D” (our own name, SH3D named only for compatibility, as the R&D
asks). No renderer or 3D plugin by that name turned up in a quick web search on 16 Nov 2026;
that is not a trademark search. Alternatives: *Lumenroom* (close to LumenRT and Lumion),
*Daylit*. The Java package stays `sh3dgpu.*` so a rename touches only properties and labels.
`provider` stays `Suhayb` unless you sell under a company name.

### Licence (proposed): plugin GPL v2+, renderer closed or Apache-2.0

You asked for a licence that is friendly to commercial redistribution. Not legal advice; a
lawyer should confirm before you sell.

- **The plugin must be GPL.** It runs inside SH3D's JVM, subclasses SH3D classes, and copies
  code from `PhotoRenderer` / `AbstractPhotoRenderer` (decided 5 Nov). SH3D is GPL v2 or later
  with **no plugin exception** (`LICENSE.TXT`:3–5, `COPYING.TXT` is the plain GPL). A
  permissive or closed licence for the `.sh3p` is not available.
- **GPL is commercial-friendly.** You may sell the plugin, bundle it, and anyone may
  redistribute it, for a fee or free. The duty: ship (or offer) its source under the same
  licence. Choose **“GPL v2 or later”**: identical to SH3D, and “or later” lets you move to
  GPL v3 if Apache-2.0 code ever goes in-process.
- **Keep the value outside the plugin.** The sidecar (`render-core`) is a separate program that
  receives a standard glTF scene over a pipe, so it can carry its own licence: **proprietary**
  (closed, paid, exclusive) or **Apache-2.0** (anyone may redistribute it commercially).
  LuxCore and OIDN are Apache-2.0 and allow both; ship their NOTICE files. The cloud service
  stays closed (R&D, Licensing). Model: free GPL plugin, paid renderer licence and/or paid
  cloud renders.
- **Only route to a closed plugin:** a written plugin exception from Space Mushrooms, plus
  re-writing the copied helpers from their documented behaviour. Not worth it for the POC.

### `exporter` classes mapped to rules

| Class | Does | Rules | Copied from |
| --- | --- | --- | --- |
| `HomeSnapshot` | On the EDT: clone the home, empty selection, set `subpartSizeUnderLight = 0` on the clone, list viewable items | G1, G15, G18 | PhotoPanel:797–800; PR:221–227 |
| `PhotoObjectFactory` | `Object3DBranchFactory` subclass: drawing mode off, no dimension lines, rooms without ceiling for the top camera | G2 | APR:534–549 |
| `GroundBuilder` | 1E7 cm `Ground3D`, lowered 0.1 cm | G3 | PR:258–264 |
| `SceneGraphWalker` | Walk Group / TransformGroup / Link / Shape3D with accumulated transforms; drop invisible and fully transparent shapes | G5 | PR:708–758 |
| `GeometryExtractor` | All `GeometryArray` kinds incl. strips and fans; winding for `CULL_FRONT`; normal flip; generated UVs and baked texture transform | G7, G14 | PR:840–1180; APR:291–296, 323–454 |
| `TriangleDeduplicator` | Identical and reversed triangles per geometry; reports `doubleSided` | G6 | APR:456–505 |
| `GeometryGuards` | NaN normals, UVs above 1E9 | G8 | PR:1228–1250 |
| `MaterialMapper` | Mirror, textured alpha, glass, glossy, unlit; walls/rooms/ground opaque; sRGB → linear | G4, G9, T8–T11 | PR:1265–1404 |
| `LightUnits` | **The one place** SH3D power becomes watts | T1, T2, T3 | PR:347–353, 788–790, 1420–1444 |
| `LightExporter` | Point sources (positions incl. deformations), mesh lights, ceiling area lights | G10, G16, G17, G19, T3 | PR:302–438, 740–790, 1410–1448 |
| `SunSky` | Sun direction, night threshold, sky mode, G11 equirectangular map | G11, G12, T4, T5 | APR:278–285; PR:267–299, 512–558 |
| `CameraExporter` | Pose, horizontal → vertical FOV (63° when 0), lens, DOF, image shape | G13, G20 | PR:582–627; PhotoPanel:829–835; HomeComponent3D:1192–1196 |
| `AxisConvention` | J3D cm Y-up → contract m Z-up; `SH3D_world` root rotation | contract §3 | — |
| `GlbWriter` | glTF 2.0 binary with the KHR extensions in the contract | contract §2 | — |
| `RenderJsonWriter` | `SH3D_render` JSON per `schema/sh3d_render.schema.json` | contract | — |
| `ExportReport` | Per-rule counters written to `exportReport` | AC-10-2 | — |
| `SceneExporter` | Entry point: `export(HomeSnapshot, ExportOptions) → ScenePackage`, off the EDT | all | — |

Each copied method carries a comment with its `vendor/...:LINE` source (GPL attribution).

Outside `exporter`: `plugin.GpuRenderPlugin` (`getActions()`), `plugin.GpuPhotoAction`,
`plugin.ExportSceneAction`; `ui` and `sidecar` packages hold only Phase 1 code.

**Decided 16 Nov:** Java 8, Gradle 9 on Temurin 21, name Sunroom, licence split, Tools menu,
scaffold approved.
