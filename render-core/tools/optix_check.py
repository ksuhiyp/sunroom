# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Milestone M0 check: does NVIDIA OptiX work with this LuxCore on this machine? (AC-04-1)

    python.exe render-core/tools/optix_check.py

Renders one triangle (64 x 64, 1 sample per pixel) on the GPU with the OptiX accelerator and prints
one JSON line:

    {"luxcore": ..., "devices": [...], "optixSupportLine": ..., "optixRender": "ok" | "failed", "error": ...}

`optixSupportLine` is LuxCore's own "Optix support: ..." log line (null if it never logged one);
`error` is null when the render completed. The exit code is 0 whenever the JSON line was printed:
"failed" is an answer, not a crash.
"""
import json
import time

FILM_SIZE = 64
HALT_TIMEOUT_S = 120      # wait for the one sample; the first run's kernel compile (~2 min) happens before, in RenderSession()

LOG_LINES = []


def log(message):         # named function: an inline lambda crashes pyluxcore at exit
    LOG_LINES.append(message)


def optix_support_line():
    for line in LOG_LINES:
        at = line.find("Optix support:")
        if at >= 0:
            return line[at:].strip()
    return None


def select_devices(devices):
    """One character per device. OptiX runs on CUDA devices only, so pick those (OpenCL GPUs if there are none)."""
    wanted = "CUDA_GPU" if any(d[1] == "CUDA_GPU" for d in devices) else "OPENCL_GPU"
    return "".join("1" if d[1] == wanted else "0" for d in devices)


def render_triangle(pyluxcore, devices):
    scene = pyluxcore.Scene()
    scene.DefineMesh("triangle", [(-1.0, 0.0, -1.0), (1.0, 0.0, -1.0), (0.0, 0.0, 1.0)], [(0, 1, 2)],
                     None, None, None, None)
    props = pyluxcore.Properties()
    for key, value in {
        "scene.camera.type": "perspective",
        "scene.camera.lookat.orig": [0.0, -5.0, 0.0],
        "scene.camera.lookat.target": [0.0, 0.0, 0.0],
        "scene.camera.up": [0.0, 0.0, 1.0],
        "scene.materials.grey.type": "matte",
        "scene.materials.grey.kd": [0.5, 0.5, 0.5],
        "scene.objects.triangle.shape": "triangle",
        "scene.objects.triangle.material": "grey",
        "scene.lights.lamp.type": "point",
        "scene.lights.lamp.position": [0.0, -3.0, 3.0],
    }.items():
        props.Set(pyluxcore.Property(key, value))
    scene.Parse(props)

    cfg = pyluxcore.Properties()
    for key, value in {
        "renderengine.type": "PATHOCL",
        "film.width": FILM_SIZE,
        "film.height": FILM_SIZE,
        "batch.haltspp": 1,
        "opencl.cpu.use": False,
        "opencl.gpu.use": True,
        "opencl.devices.select": select_devices(devices),
        "opencl.native.threads.count": 0,        # GPU only
        "context.cuda.optix.enable": True,
        "accelerator.type": "OPTIX",
    }.items():
        cfg.Set(pyluxcore.Property(key, value))

    session = pyluxcore.RenderSession(pyluxcore.RenderConfig(cfg, scene))
    session.Start()
    try:
        deadline = time.monotonic() + HALT_TIMEOUT_S
        while True:
            session.UpdateStats()          # the halt condition is evaluated here; HasDone() alone never turns true
            if session.HasDone():
                break
            if time.monotonic() > deadline:
                raise TimeoutError(f"no result after {HALT_TIMEOUT_S} s")
            time.sleep(0.1)
        if session.GetStats().Get("stats.renderengine.pass").GetInt() < 1:
            raise RuntimeError("the render finished without a sample")
    finally:
        session.Stop()


def main():
    result = {"luxcore": None, "devices": [], "optixSupportLine": None, "optixRender": "failed", "error": None}
    try:
        import pyluxcore
        pyluxcore.Init(log)
        result["luxcore"] = pyluxcore.Version()
        devices = pyluxcore.GetOpenCLDeviceList()
        result["devices"] = [f"{d[0]} ({d[1]})" for d in devices]
        render_triangle(pyluxcore, devices)
        result["optixRender"] = "ok"
    except Exception as exc:     # any failure is the answer, not a crash of the check
        result["error"] = f"{type(exc).__name__}: {exc}"
    result["optixSupportLine"] = optix_support_line()
    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
