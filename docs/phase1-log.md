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
