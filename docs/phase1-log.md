# Phase 1 log

Running notes for Phase 1 (design: `docs/superpowers/specs/2026-11-16-phase1-first-gpu-image-design.md`).
One section per milestone. The renderer's protocol as built, with what the plugin's client must respect, is in
`docs/protocol-v1.md`.

## M0: Windows renderer runtime and OptiX check

Date: 17 Nov 2026. Machine: Suhayb's Windows PC (Windows 10.0.26300, NVIDIA GeForce RTX 3070 Ti 8 GB,
driver 621.01, CUDA 13.5), driven from WSL2 through interop.

**Install** (`render-core/tools/install_windows.sh`, no admin rights): Python 3.13.17 embeddable
(`python-3.13.17-embed-amd64.zip`, SHA-256 checked) plus the pins of `render-core/requirements-windows.txt`
under `%LOCALAPPDATA%\Sunroom\renderer\python\`. A second copy with `--luxcore 2.11.2` went to
`%LOCALAPPDATA%\Sunroom\optix-2.11.2\` for the comparison (it can be deleted).

**Check** (`render-core/tools/optix_check.py`): one triangle, 64 x 64, 1 sample per pixel, PATHOCL on the
CUDA device with `context.cuda.optix.enable = true`, `accelerator.type = OPTIX`,
`opencl.native.threads.count = 0`. Results, run with each install's `python.exe`:

LuxCore 2.10.1:

```json
{"luxcore": "2.10.1", "devices": ["NVIDIA GeForce RTX 3070 Ti (OPENCL_GPU)", "NVIDIA GeForce RTX 3070 Ti (OPENCL_GPU)", "Microsoft Basic Render Driver (OPENCL_CPU)", "NVIDIA GeForce RTX 3070 Ti (CUDA_GPU)"], "optixSupportLine": "Optix support: available", "optixRender": "ok", "error": null}
```

LuxCore 2.11.2:

```json
{"luxcore": "2.11.2", "devices": ["NVIDIA GeForce RTX 3070 Ti (OPENCL_GPU)", "NVIDIA GeForce RTX 3070 Ti (OPENCL_GPU)", "Microsoft Basic Render Driver (OPENCL_CPU)", "NVIDIA GeForce RTX 3070 Ti (CUDA_GPU)"], "optixSupportLine": "Optix support: available", "optixRender": "ok", "error": null}
```

For contrast, the same script with the Phase 0 WSL install of 2.10.1 reports
`"optixSupportLine": "Optix support: not available"`, `"optixRender": "failed"`,
`"error": "RuntimeError: No Optix context in OptixKernel::OptixKernel()"`, so the check can tell the two apart.

**Decision: stay on 2.10.1.** OptiX works on native Windows with 2.10.1, so the checkpoint (2.10.1 failed,
2.11.2 ok) did not trigger and no pin changed. 2.11.2 gives no OptiX advantage here, and importing it prints
`Checking dynamic libs:` on stdout, which would break "stdout carries only protocol messages" unless the
renderer redirects it.

**Findings for later tasks**

- Windows lists four devices: two `OPENCL_GPU` entries for the same card (LuxCore logs two OpenCL platforms,
  NVIDIA CUDA and OpenCLOn12), the `OPENCL_CPU` Microsoft Basic Render Driver, and one `CUDA_GPU`. OptiX runs on the CUDA device only, so the
  check selects `CUDA_GPU` (`opencl.devices.select` = `0001`); the device selection in `devices.py` (Task 5)
  should do the same, and a device list that shows the card twice needs de-duplicating for AC-04-1.
- The first render after installing a LuxCore version compiles the GPU kernels: about 2 min (2.11.2: 2 min
  18 s; 2.10.1: about 2 min, inferred from a run that also waited 120 s). Later runs of the same check take
  about 1 s, and re-installing does not reset the cache. This is the AC-04-3 "Preparing GPU" case (TH-03).
- `RenderSession.HasDone()` only turns true after `UpdateStats()`; a loop that polls `HasDone()` alone
  never ends and renders until stopped (the first version of the check timed out for this reason).

## M1: the renderer on Windows (install, kernel pre-warm, GPU timings)

Date: 17 Nov 2026. Same PC as M0 (Windows 10.0.26300, RTX 3070 Ti 8 GB, driver 621.01), driven from WSL2.
Runtime: Python 3.13.17 embeddable, LuxCore (`pyluxcore`) **2.10.1**, renderer 0.1.0. **OptiX: on** (`hello.optix` =
true; LuxCore logs "Optix support: available"). In WSL, OptiX is off ("Optix support: not available").

**Install** (`render-core/tools/install_windows.sh`, no admin rights): now installs the renderer itself.
`%LOCALAPPDATA%\Sunroom\renderer\` holds `sunroom-render.cmd` (`@"%~dp0python\python.exe" -X utf8 -m sunroom_render %*`,
the plugin's command) and `python\`, with the `sunroom_render` package in `Lib\site-packages` (the embeddable
Python ignores `PYTHONPATH` and the working directory, so site-packages is the place) and `thresholds.json`,
`tunables.json` next to the schema in `sunroom_render\data\` (they win over the repo's `config/`, ruling R2).
Verified: run twice on the real target, 13.7 s and 13.6 s (wheels and the Python zip cached); the second run replaced
the first. The install is built in `renderer.new`, smoke-tested (imports from `site-packages` with a neutral working
directory; `sunroom-render.cmd` answers `hello` and exits 0 on `bye`) and only then swapped in. Also verified on a
scratch `%LOCALAPPDATA%` of `...\t7 R&D jöb Ω` (an `&`, a space and non-ASCII): install, re-install, a leftover
`renderer.old` cleaned by the next run, and a refusal with "a program is running from the install" (nothing changed)
while a renderer ran from the folder.

**Findings for the installer**

- `cmd.exe` cannot report `%LOCALAPPDATA%` as UTF-8 under WSL interop: `chcp 65001 & echo` still printed the OEM
  code page (`jöb` came out as `j\x94b`). PowerShell with `[Console]::OutputEncoding` set to UTF-8 is exact.
- Windows lets a folder be renamed while a program runs from it, but `rm -rf` of the old folder then deletes every
  file the program has not loaded yet. The installer therefore looks for processes whose image is under the
  install (`Win32_Process.ExecutablePath`) before it changes anything, and again before the swap.
- `cmd.exe /c "C:\a b & c\x.cmd"` splits at the `&` (cmd drops the outer quotes when the path has special
  characters); `cmd.exe /c call "C:\a b & c\x.cmd"` works. The tools use `call`.
- The `cmd.exe` that runs `sunroom-render.cmd` stays the parent of `python.exe` (not tested: killing only that
  `cmd.exe`). The renderer ends on `bye` or when its stdin closes; Plan 3's client should do that, or kill the
  process tree, rather than kill the `.cmd` process alone.

**GPU kernel pre-warm** (ruling R16b; `render-core/tools/prewarm_gpu.py`, run by the installer with the installed
runtime): renders the test fixture twice on the GPU (draft preset, denoise on). Cold means the engine sent
`preparing-gpu`, i.e. `RenderConfig.HasCachedKernels()` was false.

| Case | First render | Second render | Result |
| --- | --- | --- | --- |
| Real caches (kernels cached since M0), installer run 1 and 2 | 0.91 s, 0.83 s | 0.81 s, 0.78 s | `coldBefore` false, `warmAfter` true |
| Empty caches (`TEMP`, `OPTIX_CACHE_PATH`, `CUDA_CACHE_PATH` pointed at new folders, installed runtime) | **126.7 s** (`preparing-gpu`) | 0.87 s | `coldBefore` true, `warmAfter` true, within TH-03 (600 s) |

A cold first render of the same fixture through the engine took 127.7 s. LuxCore's cache is
`%TEMP%\luxcorerender.org\cuda_kernel_cache\LUXRAYS_2_10_1\` (5 PTX files, 6.2 MB); the empty-cache runs above also
emptied NVIDIA's OptiX and CUDA JIT caches, and the three were not separated. A Temp clean-up (Storage Sense) can
therefore make the next render cold again, which is what the `preparing-gpu` status (AC-04-3) is for. One pre-warm
covers the other variants: after the cold render, 7 more (draft again, standard, high without denoising, without
glass, textured floor, without sun, without any light) took 0.7-0.9 s each, wrote no new cache file and sent no
`preparing-gpu`, and `HasCachedKernels()` was true for all 30 combinations of 5 fixture variants x 3 presets x
denoise on/off. Untested: mesh lights, mirrors, rough glass,
non-pinhole lenses (Phase 2 materials).

**Timed checks** (`render-core/tools/win_e2e.py`, run from WSL against the installed renderer, warm, three runs,
all checks passed each time, exit code 0). It starts `sunroom-render.cmd` with piped stdin/stdout, sends protocol
v1 with Windows paths, and puts the job in `%LOCALAPPDATA%\Sunroom\jobs\jöb Ω 1` (1024 x 768, the fixture room):

| Measure | Run 1 | Run 2 | Run 3 | Limit |
| --- | --- | --- | --- | --- |
| `hello` after process start (AC-04-1) | 0.83 s | 0.78 s | 0.82 s | TH-02: 5 s |
| first preview after `render` (short / long job) | 2.31 / 2.27 s | 2.33 / 2.42 s | 2.18 / 2.37 s | none (first sample about 1.8-2.0 s) |
| largest gap between previews, long job (AC-06-1) | 0.76 s | 0.79 s | 0.77 s | TH-04: 1 s |
| previews in the 12 s of the long job | 18 | 17 | 18 | |
| `stop` to `done` (AC-07-1) | 0.41 s | 0.47 s | 0.44 s | TH-05: 2 s |
| VRAM idle after `hello` / peak / 3 s after `stop` | 2622 / 3612 / 2622 MB | same | same | back within 100 MB of idle (R5) |
| short job (16 spp requested, 18 taken): render + denoise, `render` to `done` | 2.3 + 2.1 s, 4.7 s | 2.3 + 2.0 s, 4.65 s | 2.2 + 2.1 s, 4.5 s | |

VRAM is the whole GPU's (`nvidia-smi.exe`); the 990 MB peak is the 1024 x 768 fixture on top of the 2622 MB other
programs and the renderer's CUDA context use. Also checked: the `render` message with `jöb Ω 1` (raw UTF-8 on
Windows stdin) reaches `done` on the GPU with both images on disk; none of the 26 raw stdout lines contains `\r`;
stdout holds only protocol lines; stderr stays empty; `bye` ends the process with code 0. Through the CLI
(`sunroom-render.cmd render <json>`, folder `cli jöb Ω 1`) a render reached `done` with `device` "gpu" in 1.7 s.
A fourth run after the final re-install passed too (hello 0.79 s, largest gap 0.80 s, stop 0.30 s, VRAM 2622 / 3612 / 2622 MB).

**Phase 1 findings so far (Tasks 4-6)**

- LuxCore 2.10.1 accepts `sphere` lights. `normalizebycolor` defaults to true; the renderer sets it false, so a light's
  radiance is colour x power per channel (R12; contract section 8 has the renderer note).
- Camera FOV: LuxCore applies `fieldofview` to the longer image side, not the shorter (R10); portrait images need
  `2 atan(tan(h/2) H/W)`.
- PLY: UVs must be named `s t` (`u v` are silently dropped); glTF `v` passes through unchanged, `t = v` (R11).
  LuxCore reads PLY files at `Scene.Parse`, and non-ASCII mesh paths fail on Windows ("Unable to read PLY mesh
  file"), so meshes are opened by a relative ASCII name with the working directory switched during `Parse` (R13).
- Image pipelines: 0 = preview (auto exposure, gamma; no OIDN, because LuxCore's adaptive sampler runs pipeline 0
  during rendering and OIDN there stalled the loop 1.5-7 s), 1 = final PNG (OIDN + tonemap + gamma), 2 = final EXR
  (OIDN only, linear) (R14, R15). The extra OIDN run for the EXR costs about 1.03-1.08 s on Windows at 1024 x 768
  (1.26-1.31 s in WSL). A stopped render is not denoised (R17).
- `RenderConfig.HasCachedKernels()` works in 2.10.1; `preparing-gpu` is sent only when the cache is cold (R16b).

## M2: the golden homes exported, validated and rendered

Date: 17 Nov 2026. Same PC as M0 and M1 (RTX 3070 Ti 8 GB, driver 621.01). Export in SH3D 7.6.1's own Java (Zulu
11.0.18, `-Xmx2048m`, SH3D's launcher options); renderer as installed in M1 (LuxCore 2.10.1, OptiX on).

**Command:** `.venv/bin/python plugin/tools/m2_check.py` (CLAUDE.md, “Export golden scenes (M2)”): exit 0 in 172 s
wall clock. It runs `GoldenExportWinTest` (8 tests, 0 failures: AC-10-1 and AC-10-2 for each of the four `required`
scenes of `golden/scenes.json`), `validate_package.py` on the four packages, then renders each one on the GPU with
`sunroom-render.cmd render … --preset draft` in `%LOCALAPPDATA%\Sunroom\jobs\m2-<id>\` (since the final review it
also exports and renders the Review Focus 1 package, below). Each export is read with
SH3D's `HomeFileRecorder`, snapshotted on the Swing event thread and exported off it at 1024 × 768, preset `draft`.

**Export** (heap peak: the sum of the heap pools' peaks while `SceneExporter.export` ran, an upper bound that counts
garbage not yet collected, so it moves with what the JVM held before; the table is the first M2 run. The three
final-review runs on the final code gave the same items, triangles, point lights, counters and `.glb` sizes, exports
of 1.6–3.1 s, and heap peaks of 499–1108 MB per scene: Example7 729, 637 and 499, Modern Flat 718, 783 and 870, Tiny
flat 931, 1024 and 810, Alps Hotel 1108, 980 and 831 MB):

| Scene | Items | Export | Heap peak | `.glb` | Triangles | Point lights | G5 invisible / transparent | G6 removed / double-sided | G7 reversed | G8 normals dropped |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `example7` | 405 | 3.24 s | 878 MB of 2048 | 172.1 MB | 2 040 306 | 26 | 425 / 2 | 21 709 / 58 | 97 | 1 |
| `modern-flat` | 184 | 3.22 s | 734 MB | 168.8 MB | 1 799 490 | 11 | 194 / 0 | 88 556 / 90 | 6 | 3 |
| `tiny-flat-35m2` | 115 | 2.22 s | 902 MB | 87.7 MB | 869 855 | 3 | 116 / 0 | 31 349 / 58 | 9 | 0 |
| `alps-hotel` | 1199 | 1.99 s | 981 MB | 162.6 MB | 1 831 963 | 64 | 2970 / 0 | 36 526 / 361 | 639 | 47 |

Reading each home took 0.5–1.9 s more. No UV array was dropped and every texture was embedded
(`G8.droppedUvArrays` and `G8.texturesNotEmbedded` 0 everywhere). Other counters: Modern Flat and Tiny flat have
14 and 15 light-source shapes (G10, exported as ordinary materials in Phase 1) and 11 and 15 lights without point
sources (G16); Tiny flat has one line geometry (`D1.lineGeometries`); Alps Hotel skips 15 3D labels or polylines
(`D1.skippedItems`) and 30 lights of hidden levels (G15).

**Review Focus 4** (the largest home under SH3D's 2 GB heap): a heap peak cannot tell streaming from one in-memory
buffer, so the streaming half rests on Task 2's check (20 meshes of a million vertices, 720 MB of binary data,
written with `-Xmx128m`; `GlbWriterTest.binaryDataReachesTheTempFileAsItIsAdded` keeps the data-on-disk part). M2
adds that every golden home, the largest package Example7 included (172 MB, 2.04 million triangles), exports in
3.3 s or less with no `OutOfMemoryError` at `-Xmx2048m`, the peak at most 1108 MB in every run recorded here. That
is a test JVM with SH3D's launcher options but without SH3D's UI or its 3D view, which hold models and textures of
their own; Suhayb's run by hand with the 3D view open follows (Step 4 results, below).

**Validation** (`gltf-validator` 2.0.0-dev.3.10, TH-14 = 0): 0 errors and **0 warnings** in every package, so there
are no warning codes to list; the infos are all `IMAGE_NPOT_DIMENSIONS` (29, 16, 33 and 21: textures embedded with
their original non-power-of-two sizes), 0 hints. The schema validates and `gltf.sha256` matches for all four.

**Render** (draft: 16 samples per pixel and denoising; times from `done`, VRAM for the whole GPU):

| Scene | Wall clock | Load | First sample | Render | Denoise | Samples | VRAM peak | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `example7` | 28.1 s | 20.5 s | 3.3 s | 3.9 s | 2.5 s | 17 | 3231 MB | none |
| `modern-flat` | 19.5 s | 10.8 s | 2.8 s | 4.4 s | 3.0 s | 25 | 3384 MB | none |
| `tiny-flat-35m2` | 16.1 s | 7.8 s | 2.4 s | 4.4 s | 2.5 s | 26 | 3090 MB | none |
| `alps-hotel` | 60.0 s | 52.3 s | 2.3 s | 4.2 s | 2.2 s | 35 | 3401 MB | none |

All four ended with `done` on the GPU. Loading dominates: LuxCore parses the scene shape by shape (Alps Hotel: 8570
primitives, 52 s), so Plan 3's progress should show `loading` clearly.

**Review Focus 1** (non-ASCII names; added to `m2_check.py` in the final review, three runs on the final code, exit
0 in 174, 166 and 166 s): before the golden export, `m2_check.py` runs
`windows_test.sh --select SceneExporterWinTest` (10 tests, 0 failures), whose two-room home named `Maison d'été` is
exported into a folder `jöb Ω 1`. The package,
`plugin/build/test-packages/jöb Ω 1/`, has 0 validator errors and 0 warnings, a valid schema and a matching hash. It
is copied to the job folder `%LOCALAPPDATA%\Sunroom\jobs\m2-jöb Ω 1\` (the `m2-` prefix keeps it apart from
`win_e2e.py`'s `jöb Ω 1`, which that tool clears) and rendered with
`sunroom-render.cmd render "%LOCALAPPDATA%\Sunroom\jobs\m2-jöb Ω 1\scene.sh3d_render.json" --preset draft`: `done`
on the GPU each time, 4.8–4.9 s wall clock (load 0.3 s, render 2.0–2.2 s, denoise 1.3 s, 21–23 samples, no
notes); LuxCore wrote `final.exr` into the non-ASCII folder. `final.png` (800 × 600, copied next to the
package) shows the textured room `séjour` at noon from the virtual visitor's eye: the floor's test texture as
coloured tiles with a sharp sun patch in the foreground, white walls and ceiling, the lamp (a 30 × 30 × 150 cm box)
standing in the middle, and the window in the far wall, its pane bright with daylight.

**Images** (`plugin/build/windows-out/golden/<id>/final.png`, with `renderer.log`; also in
`%LOCALAPPDATA%\Sunroom\jobs\m2-<id>\` until the next run; the next Windows test run replaces
`plugin/build/windows-out/` and `plugin/build/test-results/windowsTest/`):

- `example7/final.png`: the living and dining room by day. Sunlight through the tall windows lays patches on the
  floor; the garden, pool, fence and a tree show through the glass; the glass coffee-table top is clear. Textures sit
  the right way up (the sailing-boat painting above the brick fireplace, cushion and rug patterns, the bottle label).
- `modern-flat/final.png`: the open-plan living room and kitchen. Wood-plank floor, white walls, dining table and
  chairs, a palm, wall clock, kitchen units at the back, sofa in front; daylight through the glazed doors on the left.
  The recessed ceiling spots are mesh lights, which Phase 1 renders as matte, so the room is lit by daylight and its
  point lights only.
- `tiny-flat-35m2/final.png`: the bedroom. Bed with teal blanket and striped cushions, a wooden headboard shelf with
  books, a dressing table whose three mirrors reflect the roses (G9), wood floor, a picture-frame arrangement. The
  sunlit grass outside the window is clipped to flat yellow (pixels 255, 255, ~100) because auto exposure is set for
  the dim room: an exposure matter for Phase 2, not an export fault (the ground texture is grass).
- `alps-hotel/final.png`: the chalet from the aerial camera. Log-textured walls, red shutters, the balcony with
  deck chairs, snowy firs and a snowman casting sun shadows, physical sky to the horizon. Ceilings are left out for
  the aerial camera (G2) and levels 2 and 3 are not shown, as in SH3D's 3D view with level 1 selected, so the
  first-floor rooms are seen from above.

Lamps: these are midday scenes, so lamp light is faint next to the sun. A diagnostic render of copies of the
Modern Flat and Example7 packages with sun and sky switched off in the JSON showed every visible lamp lit (wall
uplights washing the walls and ceiling, interior lights reflected in the windows). All draft images show bright
single-pixel speckles that OIDN leaves; firefly clamping is Phase 2.

**Found and fixed** (each through a failing Windows test first; `docs/decisions.md`, Plan 2 section):

- **G6 in metres.** `GoldenExportWinTest` found reversed duplicate triangles in the Porch light (Example7, Alps
  Hotel) and Wall spotlight (Alps Hotel). Their OBJ models hold face copies whose vertices differ in the sixth
  decimal: one float apart in Java 3D centimetres (so SH3D's exact-match rule keeps both) but the same float in
  metres. The exporter now de-duplicates the positions it writes (8 more triangles removed in Example7, 28 in Alps
  Hotel).
- **G5–G8 counters always present.** Tiny flat dropped no normals, so its report had no G8 entry; the report now
  carries every G5–G8 counter, 0 when the rule found nothing.

Other findings: the ground is several geometries (Ground3D splits it into an outer part and the area around the
home), so G3 is checked on the whole mesh: X and Y ±50 000 m, top at −0.001 m. Alps Hotel lists 322 items with
`nodes: []`: all but one on levels 2 and 3, which the home saves as not visible (level 1 is selected), so SH3D hides
their shapes (G5) and the 30 lights there are skipped (G15).

**Tooling:** `windows_test.sh --timeout SECONDS` (default 1800) now kills its own `javaw.exe` when a run overstays
(checked with 5 and 6 s limits, from a terminal and without one: `taskkill.exe` ended it, exit 124, no `javaw.exe`
left). It runs `timeout --foreground` with stdin from `/dev/null`, because plain `timeout` started from a terminal
puts the interop relay in a background process group, where a relay that touches the terminal stops until the limit
(shown with `cmd.exe` in review). `m2_check.py` kills a render that overstays its 900 s limit the same way (checked
with 5 s). `./gradlew build` names a missing `.venv` or validator `node_modules` in one line.

**Step 4 results** (Suhayb, by hand, 17 Nov 2026, in SH3D 7.6.1 on the same PC):

- The menu item **Tools → Export Render Scene…** appeared.
- He exported one of his own homes and Alps Hotel from inside SH3D with the 3D view open.
- Alps Hotel's export report was identical to the automated golden export in the table above: G5 `invisibleShapes`
  2970, `transparentShapes` 0; G6 `removedTriangles` 36526, `doubleSidedPrimitives` 361; G7 `reversedGeometries` 639;
  G8 `droppedNormalArrays` 47, `droppedUvArrays` 0, `texturesNotEmbedded` 0; D1 `skippedItems` 15; G15
  `skippedLights` 30. So exporting with a live 3D view gives the same result as the test runner.
- His own home's report: G5 4776 / 0; G6 892538 / 1823; G7 61; G8 2 / 0 / 0; D1 `lineGeometries` 14.
- The render ended `done`, and the image is acceptable for Phase 1.
- No memory problem, no error dialog, no freeze.
- **Found: one folder bug, fixed in the commit series “Give every export its own folder under the chosen one”.** Both
  exports wrote straight into `%LOCALAPPDATA%\Sunroom\exports\` (`scene.glb` and `scene.sh3d_render.json`), the
  second replacing the first; the plan ruling is one `<home>-<yyyyMMdd-HHmmss>` folder per export. Cause: the folder
  chooser (`DIRECTORIES_ONLY`) was given a suggested folder that did not exist yet, and on Windows it returns its
  current folder (`exports`) instead; the automated tests never went through the dialog. A throwaway probe (not kept)
  in SH3D's own Java with the Windows look and feel reproduced it (the old setup returned the parent after a click
  on the approve button) and showed that the new setup returns the preselected existing folder the same way. Now the
  chooser picks a **parent** folder (`exports` preselected), and the export thread creates `<home>-<yyyyMMdd-HHmmss>`
  inside it, with `-2`, `-3`, … when that name is taken, so no export writes into or replaces an earlier package
  (`ExportSceneActionTest`; `docs/decisions.md`, 17 Nov 2026).

**For Suhayb (Step 4, by hand):**

1. Build and install the plugin: `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew build`, then the
   “Install plugin locally” command of CLAUDE.md, and restart SH3D.
2. Open one of your own homes and run **Tools → Export Render Scene…**; the chooser opens at
   `%LOCALAPPDATA%\Sunroom\exports` (keep it or pick another parent folder), and the export creates its own
   `<home>-<yyyyMMdd-HHmmss>\` folder inside it. The result messages list both file paths.
3. Render the folder from a Windows command prompt:
   `"%LOCALAPPDATA%\Sunroom\renderer\sunroom-render.cmd" render "%LOCALAPPDATA%\Sunroom\exports\<folder>\scene.sh3d_render.json" --preset draft`
   or from PowerShell:
   `& "$env:LOCALAPPDATA\Sunroom\renderer\sunroom-render.cmd" render "$env:LOCALAPPDATA\Sunroom\exports\<folder>\scene.sh3d_render.json" --preset draft`
   (or the WSL form in CLAUDE.md, “Render a scene”); `final.png` lands next to the JSON.
4. Look at the four golden images above (`%LOCALAPPDATA%\Sunroom\jobs\m2-<id>\final.png`), side by side with
   SH3D's own photos if you like; re-run `m2_check.py` to make them again.
5. Export Example7 or Alps Hotel (`golden/scenes/`) from inside SH3D with its 3D view open, and watch the heap
   (Task Manager's `javaw.exe` memory, or a tool such as VisualVM): the first export that reads models and
   textures shared with a live 3D view. The M2 runs had no UI and no 3D view.
6. Re-export the same home: a re-export now creates a new folder (`<home>-<yyyyMMdd-HHmmss>`, with `-2`, `-3` if two
   fall in the same second); it no longer replaces the package. Cancel the folder chooser once (nothing should be
   written), and export a home with textured furniture.

## M3: plugin and renderer connected (GPU Photo's timed criteria)

Date: 17 Nov 2026. Same PC (RTX 3070 Ti 8 GB, driver 621.01). Renderer 0.1.0 with LuxCore 2.10.1 and OptiX,
reinstalled with `install_windows.sh --no-prewarm` after Task 3 and again after the R-T7d fix. Plan:
`docs/superpowers/plans/2026-11-17-phase1-plan3-gpu-photo.md`. Rulings in `docs/decisions.md` (Plan 3 section).

**Command:** `.venv/bin/python plugin/tools/m3_check.py [--cold]` (CLAUDE.md, “M3 check”). It runs
`RendererClientWinTest`, `GpuPhotoWinTest` and `OutOfMemoryWinTest` in SH3D's `javaw.exe`, one class per run, each
test writing its measurements before it asserts. Four runs on 17 Nov: run 1; a `--cold` run with the plan's
renamed-cache method; a `--cold` run after ruling R-T7c; and a `--cold` run after the R-T7d renderer fix (the final
code, exit 0). Timed tests use Example7 exported at 1024 × 768; the frame and stop
tests render Standard.

| Measure | Run 1 | `--cold`, renamed cache | `--cold`, R-T7c | `--cold`, R-T7d (final) | Bar |
| --- | --- | --- | --- | --- | --- |
| warm `hello` (AC-04-1) | 0.771 s | 0.760 s | 0.785 s | 0.775 s | TH-02 5 s |
| device line, renderer started by the open (AC-04-1) | 0.798 s | 0.749 s | 0.754 s | 0.760 s | TH-02 5 s |
| first frame after `render` (Example7 loads for about 17 s) | 20.68 s | 20.72 s | 19.07 s | 19.31 s | none |
| largest gap between frames, 9–11 frames (AC-06-1) | 0.773 s | 0.770 s | 0.862 s | 0.879 s | TH-04 1 s |
| `stop` → job finished (AC-07-1) | 0.484 s | 0.418 s | 0.517 s | 0.412 s | TH-05 2 s |
| VRAM after `hello` / peak / 3 s after `stop` (AC-07-1) | 1201 / 2459 / 1201 MB | 1037 / 2295 / 1037 | 1111 / 2369 / 1111 | 1056 / 2314 / 1056 | back within 100 MB (`checks`, R-T7a) |
| `taskkill /F` → job ended CRASHED (AC-09-1) | 0.190 s | 0.212 s | 0.194 s | 0.160 s | TH-06 2 s |
| … crash message shown by the controller (AC-09-1) | 0.190 s | 0.223 s | 0.194 s | 0.154 s | TH-06 2 s |
| client `close()` mid-render → process gone (Review Focus 5) | 0.462 s | 0.485 s | 0.459 s | 0.488 s | TH-05 + 1 s |
| controller `close()` mid-render → renderer idle (Review Focus 1) | 0.347 s | 0.363 s | 0.345 s | 0.390 s | TH-05 + 1 s |
| out-of-memory package (AC-09-2) | `done`, 68.8 s | `done`, 68.5 s | out-of-core, 67.7 s | out-of-core, 82.5 s | R-T7b |

Single-class `windows_test.sh --select` runs gave the same picture: hello 0.754 s, device line 0.804 s, largest gap
0.785 s, stop 0.383 s, crash 0.205 s (shown 0.179 s), VRAM 1200 / 2458 / 1200 MB. VRAM is the whole GPU's
(`nvidia-smi`). The final full run, `./gradlew build windowsTest` at `474ae90` after the final review's fix wave (slow
tests left out): 341 unit tests and 9 integration tests in WSL, 70 Windows tests, 0 failures, BUILD SUCCESSFUL in
7m 1s, and no `python.exe` left behind.

Also checked in every run:

- **AC-09-1:** after the kill, the home is not modified, Render is offered again, and the next render runs `done` on
  a new process (23.7–25.6 s for Example7).
- **Review Focus 2:** while Example7 renders, the second home's dialog says “Rendering SweetHome3DExample7…” with
  Render disabled; when Example7 ends, Render is offered.
- **Review Focus 4:** the home `Maison d'été` renders `done` in a job folder under `…\sunroom-wintest\m3 jöb Ω\jobs\`
  (5.2–6.1 s), and `done.images.png` is that folder's `final.png`: the path survives SH3D's Cp1252 Java.
- **AC-05-1 and AC-05-3** run in the same class (M4, below).

**AC-07-1, the kill path (final fix wave, ruling R-F5).** A Stop while the scene loads is not seen by the renderer
(protocol §6), so the client kills it at TH-05.
`RendererClientWinTest.AC_07_1_aStopDuringLoadingKillsTheRendererAfterTH05` renders Example7 (1024 × 768, Standard)
and sends Stop 1 s after `status loading`. Two runs (`--select RendererClientWinTest`, then the final full run): the
job ended STOP_TIMEOUT after 2.109 s and 2.007 s (limit TH-05 + 0.5 s), the killed process was gone (`tasklist`),
VRAM 3 s after the stop was 21 MB below and equal to the reading after `hello` (1882 → 1861, 1884 → 1884 MB; bar
100 MB), and the next Draft render ended `done` on a new process after 25.7 s and 23.5 s.

**AC-09-2, out of memory (ruling R-T7b).** The package (`render-core/tools/make_vram_hog.py`, in
`%LOCALAPPDATA%\Sunroom\jobs\ac-09-2\`) is the fixture room with its floor cut into 48 tiles, each with its own
flat-colour 8192 × 8192 PNG: 12 288 MB counted at 4 bytes per texel (1.5 × TH-24), 9216 MB decoded, 10.4 MB on disk.
The GPU has 8191 MB. On this PC it never runs out of memory: the NVIDIA driver's system-memory fallback lets LuxCore
allocate the 9 GB texture buffer on the 8 GB card (its log: “ImageMaps buffer size: 9440256Kbytes”, no error), and
the render ends `done` on the GPU after 68–83 s with a VRAM peak of 7768–7827 MB. SH3D's Java and the renderer
survive, the home is unchanged, and the next Draft render of a small room ends `done` (5.9–7.3 s). The plan's pass
(an out-of-memory error or a renderer exit) failed in the first two runs; R-T7b accepts the out-of-core render the
requirement allows. The cost, from a CLI trial of the same package: the renderer's working set reached 22.6 GB and
its commit 82 GB, free host memory fell from 18 GB to 15 MB, the page file grew from 12.66 to 14.88 GB, and Windows
paged hard for about 30 s (recovered 3 s after the render). Previews came up to 2.45 s apart while it paged.

**AC-04-3, the first run (rulings R-T7c and R-T7d).**

- The plan's method renamed `cuda_kernel_cache` aside. That run was not cold: LuxCore's 0-byte
  `ocl_kernel_cache\LUXCORE_2_10_1\<hash>.ck` entry stayed, `HasCachedKernels()` stayed true, no `preparing-gpu` was
  sent and the PTX files were rebuilt in about 11 s (cold first frame 14.39 s, warm 3.19 s). The user's cache was
  restored identical (7 files).
- R-T7c gives the renderer new empty `TEMP`/`TMP`, `OPTIX_CACHE_PATH` and `CUDA_CACHE_PATH` folders instead, as M1
  did. That run was truly cold and found a renderer bug: LuxCore's time halt counted the 123 s kernel compile inside
  `Start()`, so the first-ever Draft render ended `done` with 0 samples and a black image after “Preparing GPU…
  2:03”. Standard (120 s) would have done the same.
- R-T7d fixed it: the renderer enforces the time halt itself, from the end of `Start()` (`docs/protocol-v1.md`
  §5.1, §6). The final run: `preparing-gpu` at 0.85 s, compile 124.4 s, `preparing-gpu` → first frame **126.89 s**
  (TH-03 600 s), 16 samples, a non-black `final.png` (the fixture room with its window), 130.1 s in all. The warm
  render on the same caches sent no `preparing-gpu` and showed its first frame after 1.77 s (17 samples). The empty
  caches received 6 files under `temp`, 1 under `optix`, 6 under `cuda`; the user's `%TEMP%\luxcorerender.org` was
  unchanged (9 files, sizes and times) and the empty folders were deleted.

## M4: the dialog complete

Date: 17 Nov 2026, same PC and renderer.

**The dialog** (`GpuPhotoDialogWinTest`, the real `GpuPhotoDialog` on a home built in the test, with SH3D's
`HomeController`): it follows the mock of design §6.1 row for row, plus a status line and a message area. Measured
over four runs:

- the device line appears 0.015–0.032 s after the dialog opens, with a renderer already running (TH-02 5 s);
- Draft 320 × 240, click to “Done”: 1.54–3.13 s; Save writes PNG and JPEG, both read back at 320 × 240;
- Close while a Standard render runs: renderer idle after 0.34–0.36 s; closing the home instead (SH3D's
  `PluginManager` calls the plugin's `destroy()`): 0.33–0.36 s; the next dialog then renders Draft in 1.42–1.45 s
  (TH-05 + 1 s);
- Tools → GPU Photo… a second time brings the same dialog to the front.

The test's own 320 × 240 render (a small room at night, one lamp) shows a fine grid pattern and fireflies, and the
samples read above the target (“122/16 samples”): Phase 2 look work and an open display rule (ruled after the final
review, R-F1: the figure stops at the target, `16/16`).

**AC-05-1** (`PhotoSizeTest` in WSL; `GpuPhotoWinTest` on Windows): Example7 requested at 1024 × 768 renders
1024 × 768; with its lens set to fisheye, 1024 × 1024 (TH-25 1:1), in all four M3 runs.

**AC-05-2** (`AlignmentWinTest`, ruling R-T8a; passed at the limit, R-T8c). The test home: four 250 cm walls around a
400 × 500 cm floor, each wall its own flat colour, three flat-coloured boxes, no ceiling; a pinhole observer camera
at (200, 470, 170) cm with a 63° field of view; the sun at noon on 21 June at latitude 23.44° (almost overhead:
shadows about 2 cm long). The reference is SH3D's own off-screen 3D view (`HomeComponent3D.getOffScreenImage`,
1024 × 768, 0.26 s); the GPU image is a Standard render of the same home. Edges are the strongest 5 %
(`alignment.edgeFraction`) of the Sobel gradient, thinned along the gradient; the measure is the 95th percentile of
the distance from each 3D-view edge pixel to the nearest GPU edge pixel.

| Home | p50 | p90 | p95 | p99 | max | 3D-view edge pixels | GPU edge pixels |
| --- | --- | --- | --- | --- | --- | --- | --- |
| test home (asserted, TH-09 2 px) | 1.0 | 2.0 | **2.0** | 2.0 | 5.83 | 11 375 | 14 309 |
| Example7 (logged) | 1.0 | 25.0 | 48.4 | 87.3 | 206.5 | 22 538 | 20 629 |

Before thinning the test home read p95 0.0, but that measure under-read a true 3 px shift as 2 px (the GPU's
antialiased edges are bands 3–4 px wide), so it could pass a real misalignment. Example7's large figure comes from
3D-view edges with no GPU counterpart (dark furniture on dark, low-contrast white walls), not from framing: the
window frames, fireplace, plates and table coincide.

The 2.0 is a real offset (ruling R-T8b, Phase 2). Measured against the analytic pinhole projection of the test's
camera (sub-pixel crossing of each straight edge, means in px, positive is down or right), repeated to 0.01 px on a
second render:

| Edge | SH3D 3D view | GPU image |
| --- | --- | --- |
| far wall top (row ~62) | +0.005 | +1.335 |
| red box top front (row ~510) | +0.005 | +1.27 |
| teal box top front (row ~600) | +0.02 | +1.03 |
| red box bottom (row ~740) | −0.13 | +0.93 |
| far wall bottom (row ~515) | −0.13 | +0.79 |
| far wall left corner (column) | −0.15 | +0.11 |
| far wall right corner (column) | +0.12 | −0.15 |

The GPU image sits about 1.0–1.3 px low and is right horizontally. The shift does not depend on depth (not the
camera height) and is not half a pixel (not a pixel-centre convention); the renderer's PNG flip has no off-by-one.
The likely cause is LuxCore's camera raster mapping or its film's row order. Moving the GPU image up 1 px reads
p95 1.0; another 0.5 px of offset would fail the gate.

**AC-05-3** (`GpuPhotoWinTest`): Render on Example7, and in the same event-thread task, before the worker exports,
a wall moves 10 m. The job's package has the wall where it was (15.43–15.68 m, inside its old 15.295–15.815 m), and
the event thread answered within 0.002–0.003 s throughout the render. The screen recording is Suhayb's
(`docs/phase1-gate.md`).

**AC-08-1** (`ImageSaverTest` in WSL): a 1600 × 1200 image saved as PNG and as baseline JPEG (quality
`client.jpegQuality` 0.92) reads back at 1600 × 1200; written to a temporary file and moved, so a failed save leaves
nothing. Opening the files in a viewer is Suhayb's.

**AC-04-2** (`GpuPhotoControllerTest` in WSL): no CUDA GPU → **Render on CPU**, the device line names the cause, and
the message offers Use SH3D photo…; no renderer → Render disabled with the reason. Checked against the installed
renderer: with `CUDA_VISIBLE_DEVICES=-1` its `hello` lists no device and the note “no CUDA GPU found (OpenCL only:
NVIDIA GeForce RTX 3070 Ti): renders use the CPU”. The screenshots are Suhayb's.

## M5: the gate pack

Date: 17 Nov 2026, same PC and renderer. The gate document with the criteria table and Suhayb's checklist is
`docs/phase1-gate.md`.

**Command:** `.venv/bin/python plugin/tools/m3_check.py --golden` (CLAUDE.md, “Golden renders through GPU Photo
(M5)”): exit 0. `GoldenRenderWinTest`, 4 tests, 0 failures, 158 s. Each `required` home of `golden/scenes.json` is
read with SH3D's `HomeFileRecorder` and rendered through `GpuPhotoController` with the real renderer client and the
real exporter, as Tools → GPU Photo… renders it: the home's own camera, 1024 × 768, Standard (64 samples per
pixel), device `auto`, denoising on, one renderer process for the four. Export, first frame and total count from the
Render click; load, first sample, render and denoise are the renderer's `done.times`; VRAM is the whole GPU's.

| Home | Camera | Read | Export | Load | First sample | First frame | Render | Denoise | Total | Frames | Samples | VRAM peak | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `example7` | observer | 1.1 s | 3.6 s | 19.5 s | 3.2 s | 26.8 s | 10.5 s | 2.1 s | 36.1 s | 10 | 65 | 3041 MB | none |
| `modern-flat` | observer | 0.9 s | 3.5 s | 11.9 s | 2.7 s | 18.5 s | 10.7 s | 2.1 s | 28.7 s | 11 | 67 | 3073 MB | none |
| `tiny-flat-35m2` | observer | 0.5 s | 2.3 s | 7.6 s | 2.3 s | 12.7 s | 10.5 s | 2.1 s | 23.0 s | 11 | 64 | 2960 MB | none |
| `alps-hotel` | top | 2.0 s | 2.2 s | 47.8 s | 2.7 s | 53.1 s | 6.3 s | 2.2 s | 58.8 s | 5 | 69 | 3052 MB | none |

Each job ended `done` on the GPU, not stopped; each image is 1024 × 768 (the size GPU Photo asked for: every camera
is a pinhole), not black, and the home stayed unmodified. The largest gap between previews was 0.770–0.790 s. The
images (`plugin/build/m3/GoldenRenderWinTest/gate/<id>/final.png`, with `renderer.log`) show the same views as M2's
Draft renders, at 64 instead of 16 samples per pixel:

- `example7`: the living and dining room by day, the garden, pool and trees through the tall windows, the
  glass-topped coffee table, the brick fireplace with the sailing-boat painting, the dining table set with plates.
- `modern-flat`: the open-plan living room towards the kitchen, wood floor, oval table and grey chairs, a palm, the
  wall clock, the glazed doors on the left. Dim, with white speckles on the walls and ceiling (fireflies); the
  recessed ceiling spots are mesh lights, rendered as matte in Phase 1.
- `tiny-flat-35m2`: the bedroom, teal blanket and striped cushions, the headboard shelf with books, the dressing
  table's mirrors reflecting the roses; the window clipped to flat yellow, as in M2 (exposure, Phase 2).
- `alps-hotel`: the chalet from the aerial camera, log walls, red shutters, the balcony with deck chairs, the
  first-floor rooms seen from above, snowy firs, a snowman with its sun shadow, the physical sky.

Loading still dominates the larger homes (Alps Hotel: 47.8 s of 58.8 s), as in M2; the dialog shows “Loading the
scene… m:ss” meanwhile.

**Gate:** Suhayb gave his go on 18 Nov 2026 after his checklist (`docs/phase1-gate.md` §4; `docs/decisions.md`).
