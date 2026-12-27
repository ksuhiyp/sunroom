# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The `prewarm` command (P3-4 §5.5, AC-04-3, BL-033): fills LuxCore's GPU kernel cache once, after an install, so that
the first Render does not compile for minutes (ruling R16b). `run` says what it does as JSON objects: `prewarm` with
phase `checking` or `compiling`, then `prewarmed`, or `error` with code `prewarm-failed`, or `driver-too-old` (with
`driver`) for an NVIDIA driver too old for the kernels (BL-232). It is a command-line command,
not a protocol message (docs/protocol-v1.md §1).

LuxCore fills the cache itself (`pyluxcore.KernelCacheFill`, spike S3: docs/phase3-log.md, P3-4); it cannot be
interrupted. Whether the cache is there is `RenderConfig.HasCachedKernels()`, which looks for the entry LuxCore writes
once a start has succeeded, so a fill that was ended is not taken as warm (spike S4)."""
import re
import tempfile
import time
from collections.abc import Callable
from functools import partial
from pathlib import Path

import pyluxcore

from sunroom_render import devices, kernel_cache
from sunroom_render.config import load_config
from sunroom_render.devices import Probe
from sunroom_render.engine import (DRIVER_TOO_OLD, RenderJob, RenderRequest, driver_too_old, fail_if_driver_test,
                                   gpu_values)

PREWARM_FAILED = "prewarm-failed"
_PRESET = "draft"  # the cached kernels serve every preset, denoise on or off (docs/phase1-log.md, M1)
_STEP = re.compile(r"Step: (\d+)/(\d+)")  # KernelCacheFill's log line, the step 0-based


def run(emit: Callable[[dict], None], *, probe: Callable[[], Probe] = devices.probe,
        has_cached: Callable[[], bool] | None = None,
        fill: Callable[[Callable[[int, int], None]], None] | None = None,
        clock: Callable[[], float] = time.monotonic) -> int:
    """Checks the kernel cache and fills it when the GPU's kernels are not in it. Returns the exit code, 0 or 1; never
    raises for a failed pre-warm. `has_cached`, `fill` and `probe` are LuxCore's unless given."""
    found = None
    try:
        emit({"type": "prewarm", "phase": "checking"})
        began = clock()
        found = probe()
        if not found.devices:
            emit({"type": "prewarmed", "gpu": False, "notes": found.notes})
            return 0
        fail_if_driver_test()
        has_cached = has_cached or partial(_has_cached, found)
        cold = not has_cached()
        if cold:
            emit({"type": "prewarm", "phase": "compiling"})
            (fill or _fill)(lambda step, count: emit({"type": "prewarm", "phase": "compiling", "step": step,
                                                      "count": count}))
            if not has_cached():
                raise RuntimeError("the kernels are still not cached after the fill")
        emit({"type": "prewarmed", "gpu": True, "cold": cold, "seconds": round(clock() - began, 1),
              "device": found.devices[0].name, "luxcore": found.luxcore, "kernelCache": kernel_cache.current().folder})
        return 0
    except Exception as error:
        line = {"type": "error", "code": PREWARM_FAILED, "message": f"{type(error).__name__}: {error}"}
        if driver_too_old(error):
            line |= {"code": DRIVER_TOO_OLD, "driver": found.devices[0].driver if found and found.devices else None}
        emit(line)
        return 1


def _selection() -> str:
    """`opencl.devices.select` as a job computes it: it is part of what LuxCore's cache entry is named after."""
    devices.init_luxcore()
    selection = devices.cuda_selection(pyluxcore.GetOpenCLDeviceList())
    if selection is None:
        raise RuntimeError("no CUDA GPU found")
    return selection[0]


def _has_cached(found: Probe) -> bool:
    """`HasCachedKernels()` for a one-triangle scene with the settings of a GPU job at Draft."""
    select = _selection()
    scene = pyluxcore.Scene()
    scene.DefineMesh("t", [(0, 0, 0), (1, 0, 0), (0, 1, 0)], [(0, 1, 2)], None, None, None, None)
    values = pyluxcore.Properties()
    for name, value in {"scene.camera.type": "perspective", "scene.camera.lookat.orig": [0.0, -2.0, 0.0],
                        "scene.camera.lookat.target": [0.0, 0.0, 0.0], "scene.materials.m.type": "matte",
                        "scene.objects.o.shape": "t", "scene.objects.o.material": "m"}.items():
        values.Set(pyluxcore.Property(name, value))
    scene.Parse(values)
    # The job writes nothing: LuxCore never saves a film, so the folder only completes the film outputs' names
    job = RenderJob(RenderRequest(Path("prewarm"), preset=_PRESET), lambda event: None, load_config(), found)
    settings = job._settings(Path(tempfile.gettempdir()), 8, 8, job._halts({}), (select, found.devices[0].name),
                             denoise=True, unlit=False, sun=True)
    return pyluxcore.RenderConfig(settings, scene).HasCachedKernels()


def _fill(on_step: Callable[[int, int], None]) -> None:
    """LuxCore's own cache filler for the path tracer on the job's GPU."""
    values = gpu_values(_selection(), optix=False)
    props = pyluxcore.Properties()
    props.Set(pyluxcore.Property("kernelcachefill.renderengine.types", values["renderengine.type"]))
    for name in ("opencl.devices.select", "opencl.cpu.use", "opencl.gpu.use"):
        props.Set(pyluxcore.Property(name, values[name]))

    def sink(line: str) -> None:
        match = _STEP.search(line)
        # one step alone says nothing: with PATHOCL only, that is all LuxCore logs (ruling R15)
        if match and int(match[2]) > 1:
            on_step(int(match[1]) + 1, int(match[2]))

    with devices.log_sink(sink):
        pyluxcore.KernelCacheFill(props)
