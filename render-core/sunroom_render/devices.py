# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""LuxCore start-up, its log, and what the renderer can render on: CUDA GPUs, OptiX, the driver, VRAM in use and free.

LuxCore's log goes through `luxcore_log` to whatever sink is set with `log_sink` (a job's renderer.log, the probe's
line list) and is dropped otherwise: stdout is reserved for protocol lines. Only CUDA devices are used for GPU
rendering: on Windows LuxCore lists the same NVIDIA GPU twice more as OPENCL_GPU (Task 1), and those entries are
not separate GPUs.
"""
import contextlib
import os
import platform
import shutil
import subprocess
import sys
import threading
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

import pyluxcore

from sunroom_render.config import load_config

CUDA_GPU = "CUDA_GPU"
_MIB = 1 << 20
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # Windows: no console window flashing up per query

_init_lock = threading.Lock()
_initialised = False
_log_lock = threading.Lock()
_log_sink: Callable[[str], None] | None = None


@dataclass(frozen=True)
class DeviceInfo:
    name: str
    type: str  # LuxCore's device type, CUDA_GPU for every device listed by `probe`
    vram_mb: int
    driver: str | None  # NVIDIA driver version from nvidia-smi, None if it cannot be asked


@dataclass(frozen=True)
class Probe:
    luxcore: str
    devices: list[DeviceInfo]  # the CUDA GPUs; empty means renders use the CPU
    optix: bool  # LuxCore logged "Optix support:" without "not available" when it opened the first CUDA GPU
    notes: list[str]
    # the renderer's own GPU memory between jobs, MiB (P3-3 spike D6): in use once LuxCore is up (at `hello`) less in
    # use before it started, never below 0; 0 when nvidia-smi cannot give both readings. The check's "other programs"
    # leave it out (vram_check.check's `own_mb`); 0 on the reference card
    vram_own_mb: int = 0

    @property
    def driver(self) -> str | None:
        """The NVIDIA driver version; None without a CUDA GPU or when nvidia-smi could not be asked."""
        return self.devices[0].driver if self.devices else None


def luxcore_log(message: str, _lock: threading.Lock = _log_lock) -> None:
    """LuxCore's log handler. A named module-level function: an inline lambda crashes pyluxcore at exit. It never
    raises into LuxCore: a sink that fails loses the line, and at interpreter exit, when LuxCore may still log, this
    module's globals can already be gone (hence the lock bound as a default)."""
    try:
        with _lock:
            if _log_sink is not None:
                _log_sink(message)
    except Exception:
        pass


@contextlib.contextmanager
def log_sink(sink: Callable[[str], None]) -> Iterator[None]:
    """Send LuxCore's log lines (called on LuxCore's threads) to `sink` inside the block; sinks nest."""
    global _log_sink
    with _log_lock:
        previous, _log_sink = _log_sink, sink
    try:
        yield
    finally:
        with _log_lock:
            _log_sink = previous


def init_luxcore() -> None:
    """`pyluxcore.Init` once per process, with `luxcore_log` as the log handler."""
    global _initialised
    with _init_lock:
        if _initialised:
            return
        # OIDN prints its device banner to the process's stdout (fd 1) unless told not to: stdout is the protocol.
        os.environ.setdefault("OIDN_VERBOSE", "0")
        pyluxcore.Init(luxcore_log)
        _initialised = True


def cuda_selection(listed: list[tuple]) -> tuple[str, str] | None:
    """`opencl.devices.select` using only the first CUDA_GPU of `pyluxcore.GetOpenCLDeviceList()`, and its name;
    None without a CUDA GPU. Every other entry, OpenCL duplicates of the same GPU and CPUs included, gets "0"."""
    first = next((index for index, device in enumerate(listed) if device[1] == CUDA_GPU), None)
    if first is None:
        return None
    return "".join("1" if index == first else "0" for index in range(len(listed))), listed[first][0]


def probe() -> Probe:
    """The devices, OptiX and the driver, and the renderer's own share of the GPU's memory (`Probe.vram_own_mb`): the
    memory in use is read before LuxCore starts, with the driver in one nvidia-smi call, and again at the end unless
    that first call got no answer (a hung nvidia-smi then costs one timeout, not two; the share is 0)."""
    before = nvidia_smi("driver_version", "memory.used")  # before LuxCore and CUDA start (spike D6)
    init_luxcore()
    listed = pyluxcore.GetOpenCLDeviceList()
    driver, used_before = _fields(before, 2)
    # entries are (name, type, compute units, native float vector width, max memory in bytes, max block size)
    gpus = [DeviceInfo(device[0], device[1], int(device[4]) // _MIB, driver) for device in listed if device[1] == CUDA_GPU]
    notes = []
    optix = False
    selection = cuda_selection(listed)
    if selection is None:
        others = sorted({device[0] for device in listed if device[1].endswith("_GPU")})
        notes.append("no CUDA GPU found" + (f" (OpenCL only: {', '.join(others)})" if others else "") +
                     ": renders use the CPU")
    else:
        try:
            optix = _optix_supported(selection[0])
        except Exception as error:  # the device line must still appear; OptiX just stays off
            notes.append(f"OptiX check failed: {type(error).__name__}: {error}")
    used_after = None if before is None else vram_used_mb()
    return Probe(pyluxcore.Version(), gpus, optix, notes, own_share(_whole(used_before), used_after))


def own_share(before_mb: int | None, after_mb: int | None) -> int:
    """The renderer's own GPU memory (spike D6): `after_mb` (in use once LuxCore is up) less `before_mb` (in use before
    it started), never below 0; 0 when either reading is missing."""
    return 0 if before_mb is None or after_mb is None else max(0, after_mb - before_mb)


def _optix_supported(select: str) -> bool:
    """LuxCore reports OptiX only when it opens a CUDA device, i.e. when a GPU session is created. Creating one
    (without starting it: no kernel compilation) and dropping it takes a fraction of a second."""
    lines: list[str] = []
    scene = pyluxcore.Scene()
    camera = pyluxcore.Properties()
    camera.Set(pyluxcore.Property("scene.camera.type", "perspective"))
    scene.Parse(camera)
    settings = pyluxcore.Properties()
    for name, value in {"renderengine.type": "PATHOCL", "opencl.cpu.use": False, "opencl.gpu.use": True,
                        "opencl.devices.select": select, "opencl.native.threads.count": 0,
                        "film.width": 8, "film.height": 8}.items():
        settings.Set(pyluxcore.Property(name, value))
    with log_sink(lines.append):
        config = pyluxcore.RenderConfig(settings, scene)
        session = pyluxcore.RenderSession(config)
        del session, config, scene
    support = [line[line.index("Optix support:"):] for line in lines if "Optix support:" in line]
    return bool(support) and "not available" not in support[0]


def nvidia_smi(*fields: str) -> list[str] | None:
    """One line per GPU of `nvidia-smi --query-gpu=<fields>` (csv, no header, no units); None if it cannot run or does
    not answer within `client.nvidiaSmiTimeout_s` of config/tunables.json (a hung driver query must not hang the
    renderer; the plugin's client adds the same figure to its stop deadline before a job's first status, which the
    memory check's call comes before: ruling R35). WSL has `nvidia-smi`, Windows `nvidia-smi.exe` on PATH."""
    exe = shutil.which("nvidia-smi")
    if exe is None:
        return None
    timeout_s = load_config().tunables["client"]["nvidiaSmiTimeout_s"]  # read per call: a process start costs more
    try:
        run = subprocess.run([exe, f"--query-gpu={','.join(fields)}", "--format=csv,noheader,nounits"],
                             stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout_s,
                             creationflags=_NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return None
    lines = [line.strip() for line in run.stdout.splitlines() if line.strip()]
    return lines if run.returncode == 0 and lines else None


def vram_used_mb() -> int | None:
    """VRAM in use on the first GPU, whole GPU (every process), in MiB; None if nvidia-smi cannot tell."""
    return _whole(_first(nvidia_smi("memory.used")))


def vram_used_free_mb() -> tuple[int | None, int | None]:
    """VRAM in use (whole GPU, every process) and free on the first GPU, in MiB, from one nvidia-smi call, so a hung
    nvidia-smi costs the memory check one timeout. Free is `memory.free`: the total less the memory in use and the
    driver's reserved memory, which `memory.used` leaves out (about 180 MiB on the reference card; ruling R9). None for
    each that nvidia-smi cannot tell, both when it cannot answer."""
    used, free = _fields(nvidia_smi("memory.used", "memory.free"), 2)
    return _whole(used), _whole(free)


def cpu_name() -> str:
    try:
        if sys.platform == "win32":
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
                return str(winreg.QueryValueEx(key, "ProcessorNameString")[0]).strip()
        for line in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or "CPU"


def _first(lines: list[str] | None) -> str | None:
    return lines[0] if lines else None


def _fields(lines: list[str] | None, count: int) -> list[str | None]:
    """The `count` comma-separated fields of the first GPU's line of a several-field query; None for each when there is
    no such line or it has another number of fields."""
    fields = [field.strip() for field in _first(lines).split(",")] if lines else []
    return fields if len(fields) == count else [None] * count


def _whole(text: str | None) -> int | None:
    try:
        return int(text)
    except (TypeError, ValueError):
        return None
