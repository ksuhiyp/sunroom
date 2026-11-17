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
