# SH3D GPU Render — project guide for Claude Code

GPU photo rendering for Sweet Home 3D (SH3D), shipped as an SH3D **plugin** (no fork),
with a separate **renderer** process (Python + LuxCore, `render-core/`) that later doubles as a **cloud render worker**.
Owner: Suhayb. Build mode: AI-first — Claude writes specs, scope and code; Suhayb
reviews PRs, judges image quality, and owns money/launch decisions.

Full R&D: `docs/rnd.md` (exported from the R&D doc). Read it before architectural work.

## Decisions (do not revisit without asking)

| Topic | Decision |
| --- | --- |
| GPU target | NVIDIA only, Windows + Linux |
| Engine | LuxCoreRender 2.10.x (Apache-2.0), CUDA + OptiX; Cycles is the fallback only |
| Denoiser | Intel Open Image Denoise 2.x |
| Scope | Stills only (no video) |
| Look | Physically based; images may differ from SunFlow |
| Integration | Plugin (`.sh3p`) + separate renderer process (Python, decided 16 Nov) over stdin/stdout |
| Scene contract | glTF 2.0 (+ KHR_texture_transform, KHR_materials_transmission/ior/volume/emissive_strength/unlit, KHR_lights_punctual) + JSON extension `SH3D_render`; spec in `docs/scene-contract.md` |
| Distribution path | Personal POC first; then one-click cloud render service |
| Cloud stack | NestJS/TypeScript API, S3, SQS or BullMQ, spot NVIDIA L4 workers |

## Repository layout (monorepo for the POC)

```
CLAUDE.md
docs/                rnd.md, decisions.md, audit/, scene-contract.md, protocol-v1.md (renderer protocol, as built), requirements/
schema/              sh3d_render.schema.json (JSON Schema for the extension)
golden/              golden scenes (.sh3d) + reference renders
plugin/              Java 11 SH3D plugin (Gradle) -> build/libs/*.sh3p   [GPL-compatible]
render-core/         Python renderer / cloud worker (pyluxcore, OIDN)  [licence TBD]
render-api/          NestJS cloud API (later)
infra/               Terraform/CDK (later)
vendor/              upstream SH3D 7.6.1 source — READ ONLY, git-ignored
```

## SH3D versions

- **Reference source:** 7.6.1 (`SweetHome3D-7.6.1-src.zip`, SourceForge
  `SweetHome3D-source/SweetHome3D-7.6.1-src`). Use it to read and cite code.
- **Runtime target:** the version Suhayb runs. Compile the plugin against that install's
  `SweetHome3D.jar` (compile-only) and test there; log any difference from the source in
  `docs/decisions.md`.
- **Plugin version gate:** `applicationMinimumVersion` is compared with
  `Home.CURRENT_VERSION` (7400 in 7.6.1), so declare `7.4`, never `7.6`, or the plugin
  is silently ignored.

## Requirements

- Master: `docs/requirements/SH3D-GPU-Render-Requirements.xlsx` (Suhayb edits it; never
  edit it yourself). Read view: `docs/requirements/requirements.md`, regenerated with
  `.venv/bin/python docs/requirements/xlsx_to_md.py` (setup: Commands table).
- IDs: `UC-xx` use cases, `AC-xx-n` acceptance criteria, `TH-xx` thresholds, `G#`/`T#`
  render rules. Reference them in commit messages, test names and PR descriptions.
- Every test that proves a criterion is named or tagged with its AC ID.
- A threshold value lives only in the Thresholds sheet; code and tests read it from a
  config generated from that sheet, never as a magic number.
- Suggest requirement changes in `docs/requirements/review.md`.

## Hard rules

1. **Never edit `vendor/`.** It is the upstream reference. Cite it as `vendor/...:LINE`.
2. **Export from SH3D's Java 3D scene graph** (built by `Object3DFactory` /
   `Object3DBranchFactory`), never by re-deriving geometry from the raw `Home` model.
   That graph carries SH3D's geometry fixes; only the SunFlow light/material mapping
   in `PhotoRenderer` is engine-specific and gets replaced.
3. Plugin code may use SH3D's `plugin`, `model`, `tools`, `viewcontroller` packages
   freely; `j3d` usage is allowed for export but must be isolated in one package
   (`exporter`). `AbstractPhotoRenderer` helpers are package-private and unreachable
   from the plugin class loader: copy them (cite source lines) instead of calling them.
   The export must reproduce geometry rules G1–G13 from the R&D audit table.
4. Read SH3D model objects on the Swing event thread; do heavy export work off it.
5. Units in the contract: metres, Z-up, right-handed. SH3D is centimetres, Y-up (Java 3D).
   In the `.glb`, the Z-up data sits under one Y-up root node `SH3D_world`, because glTF
   requires Y-up (`docs/scene-contract.md` §3). SH3D colours are linearised (sRGB → linear).
6. Light power: SH3D power is unit-less. Convert in exactly one place
   (`exporter/LightUnits`), documented in `docs/scene-contract.md`.
7. Ask before installing system packages, drivers, CUDA, or anything needing admin rights.
8. Small commits, one concern each. Record every non-obvious choice in `docs/decisions.md`
   (date, decision, why, alternatives).
9. No secrets in the repo. Cloud credentials come from the environment only.

## Commands

Fill these in as each component is scaffolded; keep them working.

| Task | Command |
| --- | --- |
| JDK 11 + Ant (per shell) | `export JAVA_HOME=$HOME/.local/opt/jdk-11.0.33+10 PATH=$HOME/.local/opt/jdk-11.0.33+10/bin:$HOME/.local/opt/apache-ant-1.10.18/bin:$PATH` (Temurin 11.0.33+10 and Ant 1.10.18, unpacked user-local, no sudo; checksums verified 16 Nov 2026) |
| Build SH3D from vendor source | `rm -rf out/sh3d-build && cp -a vendor/SweetHome3D-7.6.1-src out/sh3d-build && cd out/sh3d-build && ant && ant build` → `install/SweetHome3D-7.6.1.jar` (runnable) and `build/SweetHome3D.jar` (classes, for compiling against 7.6.1). Builds a copy so `vendor/` stays untouched. About 80 s; no fixes needed. Expected warnings: javac “bootstrap class path not set in conjunction with -source 8” and Ant `includeantruntime` |
| Smoke-test the SH3D build | `jshell -q --class-path out/sh3d-build/build/SweetHome3D.jar <<< 'System.out.println(com.eteks.sweethome3d.model.Home.CURRENT_VERSION)'` → `7400` |
| Run SH3D for manual tests | SH3D runs on **Windows** (7.6.1, `C:\Program Files\Sweet Home 3D`). From WSL: `"/mnt/c/Program Files/Sweet Home 3D/SweetHome3D.exe" &`. The WSL source build above is for compiling and reading only |
| Python tools (once) | `uv venv .venv && uv pip install --python .venv/bin/python -r requirements-dev.txt` (openpyxl, jsonschema; project-local, no sudo) |
| Regenerate `requirements.md` | `.venv/bin/python docs/requirements/xlsx_to_md.py` |
| Validate an `SH3D_render` JSON | `.venv/bin/python -c 'import json,sys; from jsonschema import Draft202012Validator as V; V(json.load(open("schema/sh3d_render.schema.json"))).validate(json.load(open(sys.argv[1]))); print("valid")' schema/examples/example-home.sh3d_render.json` |
| Fetch golden scenes | `python3 golden/fetch.py` (4 required, ~55 MB, SHA-256 checked; `--all` adds 3 optional). Files land in git-ignored `golden/scenes/`; never commit them (see `golden/README.md`) |
| Regenerate `config/thresholds.json` | `.venv/bin/python docs/requirements/thresholds_to_json.py` (after every workbook edit; tests read thresholds only from this file) |
| Build and test plugin | `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew build` → `plugin/build/libs/Sunroom-<version>.sh3p`. Gradle runs on Temurin 21; JDK 11 toolchain, `--release 8`. `build` runs `integrationTest`, which loads the `.sh3p` with SH3D's real `PluginManager` (AC-03-1, AC-03-2), and `validateTestPackages` (the glTF validator and the schema on the test packages, AC-10-1), so it also needs the repo's `.venv` (Python tools row) and `npm ci --prefix plugin/tools/gltf-validator` once; a missing one fails with a one-line hint. Needs `~/.gradle/gradle.properties`: `org.gradle.java.installations.paths=<JDK 11>`, `sunroom.sh3dJar`, `sunroom.java3dDir` (falls back to `out/sh3d-build`) |
| Plugin unit tests | `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew test` (WSL, JUnit 5, `java.awt.headless=true` on purpose: any Java 3D node fails loudly, so those tests are `windowsTest`s). Part of `build`. Reports: `plugin/build/reports/tests/test/index.html`. The build packs `config/thresholds.json` and `config/tunables.json` into the plugin (`generateExportConfig` → `/sh3dgpu/exporter/config.properties`); `sh3dgpu.exporter.ExportConfig` reads them, and `ExportConfigTest` checks every value against the JSON |
| Plugin tests on Windows | `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew windowsTest`, or `plugin/tools/windows_test.sh [--select CLASS] [--include-slow] [--timeout SECONDS] [-Dname=value ...]` (compiles via Gradle first; `CLASS` is a simple or full name; tests tagged `slow` (rendering for more than a minute) run with `--select` or `--include-slow`, so `./gradlew windowsTest` leaves them out; `-Dname=value` (ASCII) is a system property for the test JVM, not one the script sets itself; after `--timeout`, default 1800 s, the script kills the run's own `javaw.exe` with `taskkill.exe /T /F` and exits 124, or 137 if the relay needed KILL). JUnit 5 `ConsoleLauncher` in SH3D's own `runtime\bin\javaw.exe` on the Windows desktop (never headless, SH3D's launcher options), classes staged copied into `%TEMP%\sunroom-wintest`; system properties `sunroom.golden` (staged copy of `golden/scenes` and `golden/scenes.json`), `sunroom.out` and `sunroom.jobs` (`sunroom.out/plugin-jobs`: GPU Photo…'s jobs folder when a test drives it through SH3D's plugin machinery, so the tests write their job folders under `sunroom.out` or the stage folder, never into the user's `%LOCALAPPDATA%\Sunroom\jobs`). Results: `plugin/build/test-results/windowsTest/` (JUnit XML, `console.log`), outputs in `plugin/build/windows-out/`; scene packages a test writes to `sunroom.out/packages/<name>/` are also copied to `plugin/build/test-packages/<name>/` for `validateTestPackages`; exit code is the launcher's (0 passed, 1 a test failed, 2 no test found). Not part of `build`. Sources: `plugin/src/windowsTest/java`. History: before the Phase 2 Plan 1 fix wave the home-close dialog test wrote marked job folders (`home-*`) into the real `%LOCALAPPDATA%\Sunroom\jobs`, and GPU Photo's keep-5 prune then deleted four of Suhayb's own job folders (19 Nov, `docs/phase2-log.md`); a new test that opens GPU Photo… must keep to `sunroom.jobs` too |
| Validate export packages (AC-10-1) | Once: `npm ci --prefix plugin/tools/gltf-validator` (Khronos `gltf-validator` 2.0.0-dev.3.10, project-local, lockfile committed, `node_modules/` git-ignored). Then `.venv/bin/python plugin/tools/validate_package.py DIR...`; a `DIR` holds one package (`<name>.sh3d_render.json` and the `.glb` it names). One JSON line per package: validator errors, warnings and infos (errors and warnings also counted per code), schema valid, `gltf.sha256` matches. Exit 1 if errors exceed TH-14, the schema fails or the hash differs. `node` comes from PATH, else the newest under `~/.nvm/versions/node/`. `node plugin/tools/gltf-validator/validate.mjs FILE.glb...` prints the raw validator report. `cd plugin && ./gradlew validateTestPackages` checks every folder in `plugin/build/test-packages/` (the unit tests write `triangle` and `json-only`; `windowsTest` copies its packages in); it runs after `test` and `windowsTest` and is part of `check`. After a change to the exporter: `./gradlew build windowsTest validateTestPackages` |
| Export golden scenes (M2) | `.venv/bin/python plugin/tools/m2_check.py [--no-export]` (needs the golden scenes, the validator and the Windows renderer installed): `windows_test.sh --select GoldenExportWinTest` exports every `required` scene of `golden/scenes.json` in SH3D's Java (`-Xmx2048m`) at 1024 × 768, preset `draft`, and checks the geometry rules (AC-10-1, AC-10-2); `validate_package.py` runs on the four packages; each is rendered on the GPU in `%LOCALAPPDATA%\Sunroom\jobs\m2-<id>\`, one at a time. Before the golden export it runs `SceneExporterWinTest`, whose home `Maison d'été` is exported into a folder `jöb Ω 1` (Review Focus 1: non-ASCII names); that package is validated (`plugin/build/test-packages/jöb Ω 1/`) and rendered in `%LOCALAPPDATA%\Sunroom\jobs\m2-jöb Ω 1\`. Packages, `export-metrics.json`, `final.png` and `renderer.log` in `plugin/build/windows-out/golden/<id>/`. One JSON report (export s, heap peak, triangles, point lights, validator errors and warnings by code, render s, renderer notes); exit 1 on any failure. `--no-export` re-validates and re-renders the packages already there. About 3 min; results of 17 Nov in `docs/phase1-log.md` (M2) |
| M3 check | `.venv/bin/python plugin/tools/m3_check.py [--cold]` (needs the renderer installed, the golden scenes and `render-core/.venv`): writes the AC-09-2 package with `render-core/tools/make_vram_hog.py` (the fixture room, its floor cut into 48 flat-colour 8192 × 8192 textures: 1.5 × TH-24 counted at 4 bytes per texel, 10 MB on disk) into `%LOCALAPPDATA%\Sunroom\jobs\ac-09-2\` if missing, then runs `RendererClientWinTest`, `GpuPhotoWinTest` and `OutOfMemoryWinTest` (`-Dsunroom.vramHog=...`), one `windows_test.sh --select` run each, and prints one JSON report: warm hello, the dialog's device line, first frame, largest frame gap, stop → finished, VRAM after hello / peak / 3 s after stop (`nvidia-smi`), crash detection, the out-of-memory outcome (`out-of-memory`, `crashed` or `out-of-core`: on Windows the driver's system-memory fallback renders the package out of core) and its messages. Each test writes its measurements to `sunroom.out/m3/*.json`; they are kept with the JUnit XML in `plugin/build/m3/<class>/`. Bars: `config/thresholds.json`, and the VRAM return bar in `checks` of `config/tunables.json` (ruling R-T7a). `--cold` (AC-04-3) also times a true first run, as M1 did: a cold and a warm CLI render of the fixture room (`...\jobs\m3-cold\`) with `TEMP`/`TMP`, `OPTIX_CACHE_PATH` and `CUDA_CACHE_PATH` pointing at new empty folders under `m3-cold\cache-<time>\` (through `WSLENV`; about 2 min of uninterruptible compile), then deletes those folders; both renders must end `done` on the GPU with samples and a `final.png` that is not black (their `renderer.log` and `final.png` kept in `plugin/build/m3/cold/`); the user's `%TEMP%\luxcorerender.org` is only listed, before and after, and a change fails the check (refused while a renderer runs). The hog makes the renderer hold about 22 GB of host memory for a minute: Windows pages hard meanwhile. Exit 1 on any failure. About 7 min. `--golden` runs the gate's golden renders instead (next row) |
| Golden renders through GPU Photo (M5) | `.venv/bin/python plugin/tools/m3_check.py --golden` (needs the renderer installed and the golden scenes; not combined with `--cold`): runs `GoldenRenderWinTest` (tagged `slow`), which reads every `required` home of `golden/scenes.json` with SH3D's `HomeFileRecorder` and renders it through `GpuPhotoController` with the real renderer client and exporter, as Tools → GPU Photo… does: its own camera, 1024 × 768, Standard, one renderer for all, and **renders each home twice**: the second Render comes when the first job ended, with nothing changed (AC-40-1, AC-40-2). One JSON report: per home the read, export, load, start, first-frame, render, denoise and total times of the first render, samples, VRAM peak, `sceneReused` and the renderer's notes, and a `second` object for the second render (status phases, `sceneReused`, export, load, start, first-frame and total times, samples), each render re-checked (`done` on the GPU, not stopped, samples, the size asked for, not black, the home unchanged). A problem is also reported when a first `load_s` exceeds `checks.sceneLoadMax_s` (10 s), when a second render did not reuse the kept scene (its first status must be `reusing`, `sceneReused` true; the message points at the renderer's `fingerprint` command, see “Render a scene (CLI)”), or when its Render → first preview exceeds `checks.reRenderFirstPreviewMax_s` (10 s). Metrics in `plugin/build/m3/GoldenRenderWinTest/`, each `final.png` and `renderer.log` (of the first render) in its `gate/<id>/`. Exit 1 on any failure. About 3 min; results of 17 Nov in `docs/phase1-log.md` (M5) and of 19 Nov in `docs/phase2-log.md` (Plan 1), the gate in `docs/phase1-gate.md` |
| Install plugin locally | From WSL: `A=$(cmd.exe /c 'echo %APPDATA%' 2>/dev/null); P="$(wslpath "${A%$'\r'}")/eTeks/Sweet Home 3D/plugins"; mkdir -p "$P" && cp plugin/build/libs/*.sh3p "$P"/`, then restart SH3D |
| Install renderer on Windows | From WSL: `render-core/tools/install_windows.sh [--luxcore VERSION] [--target DIR] [--no-prewarm]` → Python 3.13.17 embeddable (SHA-256 checked), the pins of `render-core/requirements-windows.txt`, the `sunroom_render` package with its config and `sunroom-render.cmd` (the plugin's renderer command) in `%LOCALAPPDATA%\Sunroom\renderer` (default; no admin rights, nothing system-wide); then one tiny GPU render compiles and caches LuxCore's GPU kernels (about 2 min the first time, TH-03). Built in `renderer.new` and swapped in after its smoke tests; refuses to run while a renderer runs from the folder; safe to re-run; prints the Windows path of `python.exe` |
| GPU Photo (use) | Install the plugin and the renderer (rows above), restart SH3D, open a home, **Tools → GPU Photo…**: the device line names the GPU, its memory, the driver and LuxCore (or why the CPU is used); pick the size and Draft, Standard or High, **Render** (export, live preview, progress, **Stop**), then **Save…** (PNG or JPEG); **Use SH3D photo…** opens SH3D's own photo. One renderer per SH3D session (`python.exe -X utf8 -m sunroom_render` from `%LOCALAPPDATA%\Sunroom\renderer`, or the folder or program in `-Dsunroom.renderer` / `SUNROOM_RENDERER`), started by the first dialog. The renderer keeps the last built scene in host memory: a second Render of an unchanged home (camera, size and quality may differ) says “Using the loaded home…” and previews within seconds; any other change says “Loading the scene…” again. A line under the size row names a camera lens GPU Photo does not render yet (it renders it as the Default lens). Jobs in `%LOCALAPPDATA%\Sunroom\jobs\<home>-<yyyyMMdd-HHmmss>\` (another folder with `-Dsunroom.jobs`, which the Windows tests set; marked `.sunroom-job`; the `client.keepJobs` newest kept, unmarked folders never touched; they are temporary, so **Save…** what you want to keep); the renderer's stderr and the client's notes in `%LOCALAPPDATA%\Sunroom\logs\renderer-stderr.log`. Suhayb's hands-on checks: `docs/phase1-gate.md` §4 (Phase 1) and the end of `docs/phase2-log.md` (Plan 1) |
| Check OptiX and the GPU | `A=$(cmd.exe /c 'echo %LOCALAPPDATA%' 2>/dev/null); R="$(wslpath -u "${A%$'\r'}")/Sunroom/renderer"` (the install folder, no reinstall), then `"$R/python/python.exe" "$(wslpath -w render-core/tools/optix_check.py)"` → one JSON line, `"optixRender": "ok"` expected. Pass scripts and files to Windows programs as Windows paths (`wslpath -w`): `/home/...` only resolves while the shell's current directory is inside WSL (from `/mnt/c` it fails as `C:\home\...`) |
| Render a scene (CLI) | Windows GPU: `cmd.exe /c call "%LOCALAPPDATA%\Sunroom\renderer\sunroom-render.cmd" render "$(wslpath -w <folder>/<name>.sh3d_render.json)" [--device auto\|gpu\|cpu] [--preset NAME] [--denoise\|--no-denoise]` (device and denoising default to the JSON's `quality`, R19); WSL: `render-core/.venv/bin/python -m sunroom_render render <json>`. Prints each event as one JSON line, ends with `done` (exit 0) or `error` (exit 1); `preview.png`, `final.png`, `final.exr` and `renderer.log` land in the JSON's folder (on Windows: a folder on a Windows drive, e.g. `%LOCALAPPDATA%\Sunroom\jobs\...`, not `\\wsl.localhost`). Without arguments the command serves protocol v1 on stdin/stdout, as the plugin starts it (`docs/protocol-v1.md`). `fingerprint <json>` (Windows: `cmd.exe /c call "%LOCALAPPDATA%\Sunroom\renderer\sunroom-render.cmd" fingerprint "$(wslpath -w <folder>/<name>.sh3d_render.json)"`; WSL: `render-core/.venv/bin/python -m sunroom_render fingerprint <json>`) prints one JSON line, `{"fingerprint": ..., "parts": {"gltf": ..., "bin": ..., "render": ...}}`, without a GPU or LuxCore: the renderer reuses its kept scene only for an equal fingerprint, so when a second render of an unchanged home reloads, run it on the two job packages and see which part differs. An unreadable package prints an `error` line (`bad-scene`) and exits 1 |
| Renderer tests | Once: `uv venv --python 3.13 render-core/.venv && uv pip install --python render-core/.venv/bin/python -e 'render-core[test]'` (`--python` matters: without it uv may pick another checkout's `.venv`). Then `render-core/.venv/bin/pytest -q render-core/tests` (WSL, CPU; the GPU test skips without a CUDA GPU) |
| Time the Windows renderer | After the install: `render-core/.venv/bin/python render-core/tools/win_e2e.py` → one JSON report (hello, first frame, frame gaps, stop latency, VRAM before / peak / 3 s after stop, against the `checks` block of `config/tunables.json`; job folder `jöb Ω 1`; no `\r` on stdout); exit 1 when a check fails (M1: AC-04-1, AC-06-1, AC-07-1) |

SH3D plugins folder: Windows `%APPDATA%\eTeks\Sweet Home 3D\plugins`,
Linux `~/.eteks/sweethome3d/plugins`.

## Acceptance checks

- Plugin: loads in SH3D 7.6.1 and the installed version, menu item visible, exports `.glb` + `.json` that pass
  `gltf-validator` and `schema/sh3d_render.schema.json`.
- Renderer: renders every scene in `golden/` without crashing; logs device, VRAM, time,
  samples. A crash or CUDA OOM must never take down SH3D.
- Quality: golden renders are reviewed by Suhayb side by side with SunFlow before any
  phase gate. Automated image-diff (SSIM) guards regressions once references exist.

## Phase plan

- **Phase 0 — Baseline:** audit `vendor/` (SunFlow tuning, extension points), build SH3D,
  draft the scene contract, benchmark SunFlow/YafaRay on the golden scenes, try
  `pyluxcore` (PyPI) on an exported scene to prove LuxCore on this GPU.
- **Phase 1 — First GPU image:** plugin export + renderer protocol (`docs/protocol-v1.md`) +
  meshes, UVs and textures, matte and glossy materials, architectural glass, mirrors, camera,
  point lights, sun and physical sky, guided OIDN denoising, progress, stop, CPU fallback
  (unlit and emissive render as matte). Daylight, glass, textures and OIDN moved in from
  Phase 2 on 16 Nov (`docs/decisions.md`; Phase 1 design §2 item 4, §3).
- **Phase 2 — Visual quality:** glass tint and volume calibration, mesh lights, ceiling light
  option, sky textures, depth of field / fisheye / spherical lenses, light calibration,
  firefly clamping, fixed-exposure image comparison, exposure control, golden-scene look review.
- **Phase 3 — Ship locally:** presets UI, crash/VRAM handling, installer for the renderer.
- **Phase 4 — Cloud MVP:** render-api + queue + spot GPU worker + "Render in cloud" action.

Gate between phases = Suhayb's go/no-go. Don't start the next phase's code without it.
