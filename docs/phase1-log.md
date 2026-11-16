# Phase 1 log

Running notes for Phase 1 (design: `docs/superpowers/specs/2026-11-16-phase1-first-gpu-image-design.md`).
One section per milestone.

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
