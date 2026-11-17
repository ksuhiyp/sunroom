# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""One render job: package -> LuxCore session on a CUDA GPU or the CPU -> preview frames -> final PNG and EXR.

`RenderJob.run()` blocks, and its thread is the only one that talks to LuxCore; `stop()` may be called from any
other thread and only sets an event that the job checks before it creates the session, before it starts it, and in
the render loop. Events go to `emit` as dicts shaped as protocol v1 (design section 6.3); `run()` returns the last
one, `done` or `error`, instead of emitting it.

Image pipelines: PREVIEW (auto exposure, gamma) for preview.png; FINAL (guided OIDN, auto exposure, gamma) for
final.png; LINEAR (guided OIDN only) for final.exr, the denoised scene-referred HDR image (ruling R15). The two
OIDN pipelines exist only when denoising and run only after the halt, one OIDN run each. PREVIEW is pipeline 0
because LuxCore's adaptive sampler runs pipeline 0 every few dozen samples while rendering: with OIDN in it each run
stalled the render loop for 1.5 to 7 s at 1024 x 768 (measured, GPU and CPU). A stopped render is not denoised
(ruling R17): final.png comes from PREVIEW and final.exr is the raw film. LuxCore's float buffers are bottom-up, so
rows are flipped before a PNG is written.

Halts: the sample halt is LuxCore's (batch.haltspp); the time halt is the engine's, counted from the moment Start()
returns (ruling R-T7d). LuxCore's batch.halttime counts from the start of Start(), which on a cold GPU kernel cache
compiles for about 2 minutes: a first Draft render (30 s) ended with 0 samples and a black image.
"""
import os
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import TextIO

import numpy as np
import pyluxcore
from PIL import Image

from sunroom_render import devices
from sunroom_render.config import Config
from sunroom_render.contract import BAD_SCENE, ContractError, load_package
from sunroom_render.devices import Probe
from sunroom_render.scene_loader import build_scene

DEVICES = ("auto", "gpu", "cpu")
PREVIEW, FINAL, LINEAR = 0, 1, 2  # image pipeline indices (module docstring: why the preview is 0)
STOPPED_NOTE = "stopped: not denoised"  # ruling R17
_GAMMA = 2.2  # the PNGs are gamma encoded for display (imagePipeline.output "sRGB")
_POLL_S = 0.1  # render loop period: the halts are checked only when polled, and stop() is noticed within it
_VRAM_SAMPLE_S = 0.5


@dataclass
class RenderRequest:
    package: Path  # the SH3D_render JSON; its folder is the job folder, where every output goes
    device: str | None = None  # one of DEVICES; None: the JSON's quality.device (ruling R19)
    preset: str | None = None  # a tunables preset; overrides the JSON's halts and path depth
    denoise: bool | None = None  # None: the JSON's quality.denoise (ruling R19)


class JobError(Exception):
    """Ends a job with a protocol `error`; `code` is the protocol error code."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def error_code(error: BaseException, default: str) -> str:
    """`out-of-memory` for an error that says so (CUDA says "out of memory" and CUDA_ERROR_OUT_OF_MEMORY), else
    `default`."""
    return "out-of-memory" if isinstance(error, MemoryError) or _says_out_of_memory(str(error)) else default


def _says_out_of_memory(text: str) -> bool:
    return "out of memory" in text.lower().replace("_", " ")


@dataclass(frozen=True)
class _Halts:
    samples: int | None  # samples per pixel (LuxCore's halt)
    time_s: float | None  # seconds of rendering after Start() returned (the engine's halt, R-T7d)
    depth: int  # maximum path depth


class _Lux:
    """The LuxCore objects of a job. `close()` stops the session and drops them, session first, which frees their
    memory, VRAM included. Nothing else may keep a reference: a stored GetStats() or GetFilm() result keeps the
    session alive."""

    def __init__(self):
        self.scene = self.config = self.session = None

    def close(self) -> None:
        try:
            if self.session is not None and self.session.IsStarted():
                self.session.Stop()
        finally:
            self.session = None
            self.config = None
            self.scene = None


class _VramPeak:
    """Peak VRAM in use (whole GPU, MiB) while a GPU job runs, from nvidia-smi on a sampling thread."""

    def __init__(self):
        self.peak: int | None = None
        self._done = threading.Event()
        threading.Thread(target=self._sample, name="vram-peak", daemon=True).start()

    def _sample(self) -> None:
        while True:
            self._add(devices.vram_used_mb())
            if self._done.wait(_VRAM_SAMPLE_S):
                return

    def _add(self, used: int | None) -> None:
        if used is not None:
            self.peak = used if self.peak is None else max(self.peak, used)

    def stop(self) -> None:
        self._done.set()

    def finish(self) -> int | None:
        """Stops sampling after one last sample, taken while the session still holds its memory (a short job can
        end between two samples)."""
        self.stop()
        self._add(devices.vram_used_mb())
        return self.peak


class RenderJob:
    def __init__(self, req: RenderRequest, emit: Callable[[dict], None], config: Config, probe: Probe):
        self.req = req
        self._emit = emit
        self._config = config
        self._probe = probe
        self._stop = threading.Event()
        self._out_of_memory: str | None = None  # a LuxCore log line reporting it; set on LuxCore's threads
        self._started = time.monotonic()

    def stop(self) -> None:
        """Thread-safe. Seen before the scene is built, before the session is created, before it is started and
        within _POLL_S while rendering; a stop that comes first (even before run()) ends the job with black images
        and no session. After run() returned it does nothing. A GPU kernel compilation already under way inside
        Start() (cold kernel cache, first run) cannot be interrupted."""
        self._stop.set()

    def run(self) -> dict:
        """Blocks until the job ends; returns its `done` or `error` dict. Never raises for a failed job."""
        self._started = time.monotonic()
        try:
            return self._run()
        except JobError as error:
            return _error(error.code, error.message)
        except Exception as error:
            return _error(error_code(error, "internal"), f"{type(error).__name__}: {error}")

    def _run(self) -> dict:
        self._status("loading")
        devices.init_luxcore()
        if self.req.device is not None and self.req.device not in DEVICES:
            raise JobError("bad-message", f"device {self.req.device!r} is not one of {', '.join(DEVICES)}")
        if self.req.preset is not None and self.req.preset not in self._config.tunables["presets"]:
            raise JobError("bad-message", f"unknown preset {self.req.preset!r}")
        notes: list[str] = []

        json_path = Path(self.req.package).absolute()
        folder = json_path.parent
        try:
            pkg = load_package(json_path)
        except ContractError as error:
            raise JobError(error.code, error.message) from error
        notes += _phase1_limits(pkg.render)
        quality = pkg.render["quality"]
        halts = self._halts(quality)
        # The JSON's device and denoise are the defaults; the request overrides them when it says something (R19)
        denoise = quality["denoise"] if self.req.denoise is None else self.req.denoise
        gpu = self._gpu(self.req.device or quality["device"], notes)
        width, height = pkg.render["image"]["width"], pkg.render["image"]["height"]

        with open(folder / "renderer.log", "w", encoding="utf-8", buffering=1) as log, \
                devices.log_sink(partial(self._log, log)):
            lux = _Lux()
            vram = vram_peak = first_sample_s = None
            samples, render_s, denoise_s = 0, 0.0, 0.0
            try:
                if not self._stop.is_set():
                    try:
                        lux.scene, stats = build_scene(pkg, folder, self._config)
                    except Exception as error:  # anything the package makes LuxCore or the builder reject (Task 4)
                        # An OSError here is the disk (full, a file locked by antivirus), not the package. Running
                        # out of memory is told apart first, whatever the exception class
                        default = "internal" if isinstance(error, OSError) else BAD_SCENE
                        raise JobError(error_code(error, default), f"{type(error).__name__}: {error}") from error
                    pkg = None  # the geometry now lives in LuxCore
                    notes = stats.notes + notes
                load_s = time.monotonic() - self._started
                preparing = False  # kernels to compile: `rendering` then waits for the first finished pass
                if not self._stop.is_set():
                    settings = self._settings(folder, width, height, halts, gpu, denoise)
                    lux.config = pyluxcore.RenderConfig(settings, lux.scene)
                    if gpu:
                        preparing = not lux.config.HasCachedKernels()
                        if preparing:
                            self._status("preparing-gpu")
                        vram = _VramPeak()
                    lux.session = pyluxcore.RenderSession(lux.config)
                # Last check before Start(), which on a cold kernel cache compiles for minutes and cannot be stopped
                stopped = self._stop.is_set()
                if stopped:
                    png, exr = _write_blank(folder, width, height)
                else:
                    began = time.monotonic()
                    lux.session.Start()
                    rendering_since = time.monotonic()  # the time halt's and `progress`'s clock (R-T7d)
                    if not preparing:
                        self._status("rendering")
                    first_sample_s, stopped = self._render(lux.session, halts, preparing, folder / "preview.png",
                                                           began, rendering_since)
                    samples = _poll(lux.session)[0]
                    render_s = time.monotonic() - began
                    lux.session.Stop()
                    png, exr, denoise_s = self._write_final(lux.session, folder, samples, stopped, denoise, notes)
                if stopped:
                    notes.append(STOPPED_NOTE)
                vram_peak = vram.finish() if vram else None
            finally:
                if vram:
                    vram.stop()
                lux.close()

        return {
            "type": "done",
            "images": {"png": str(png), "exr": str(exr)},
            "stopped": stopped,
            "device": "gpu" if gpu else "cpu",
            "deviceName": gpu[1] if gpu else devices.cpu_name(),
            "samples": samples,
            "times": {"load_s": _round(load_s), "firstSample_s": _round(first_sample_s), "render_s": _round(render_s),
                      "denoise_s": _round(denoise_s)},
            "vramPeakMB": vram_peak,
            "notes": notes,
        }

    def _gpu(self, choice: str, notes: list[str]) -> tuple[str, str] | None:
        """(`opencl.devices.select`, GPU name) for a GPU job, None for a CPU job; `choice` is one of DEVICES."""
        if choice == "cpu":
            return None
        has_cuda = any(device.type == devices.CUDA_GPU for device in self._probe.devices)
        selection = devices.cuda_selection(pyluxcore.GetOpenCLDeviceList()) if has_cuda else None
        if selection is not None:
            return selection
        if choice == "gpu":
            raise JobError("no-device", "no CUDA GPU found")
        notes.append("no CUDA GPU found: rendered on the CPU")
        return None

    def _halts(self, quality: dict) -> _Halts:
        source = quality if self.req.preset is None else self._config.tunables["presets"][self.req.preset]
        return _Halts(source["haltSamples"], source["haltTime_s"], source["maxPathDepth"])

    def _settings(self, folder: Path, width: int, height: int, halts: _Halts, gpu: tuple[str, str] | None,
                  denoise: bool) -> pyluxcore.Properties:
        # Output file names are never written by LuxCore (no film.Save()): the engine writes final.* itself.
        values = {
            "renderengine.type": "PATHOCL" if gpu else "PATHCPU",
            "sampler.type": "SOBOL",
            "path.pathdepth.total": halts.depth,
            "path.pathdepth.diffuse": halts.depth,
            "path.pathdepth.glossy": halts.depth,
            "path.pathdepth.specular": halts.depth,
            "film.width": width,
            "film.height": height,
            "film.outputs.0.type": "RGB_IMAGEPIPELINE",
            "film.outputs.0.index": FINAL,
            "film.outputs.0.filename": str(folder / "final.png"),
            "film.outputs.1.type": "RGB",
            "film.outputs.1.filename": str(folder / "final.exr"),
        }
        if halts.samples is not None:
            values["batch.haltspp"] = halts.samples
        # No batch.halttime: the time halt is the engine's (_render), see the module docstring (R-T7d)
        if denoise:
            # OIDN uses albedo and normal guides only when the film has these channels; without them it smears
            # textures (Phase 0)
            values |= {"film.outputs.2.type": "ALBEDO", "film.outputs.2.filename": str(folder / "albedo.exr"),
                       "film.outputs.3.type": "AVG_SHADING_NORMAL", "film.outputs.3.filename": str(folder / "normal.exr")}
        display = ["TONEMAP_AUTOLINEAR", "GAMMA_CORRECTION"]
        oidn = ["INTEL_OIDN"] if denoise else []
        pipelines = {PREVIEW: display, FINAL: oidn + display} | ({LINEAR: oidn} if oidn else {})
        for index, steps in pipelines.items():
            for step, kind in enumerate(steps):
                values[f"film.imagepipelines.{index}.{step}.type"] = kind
                if kind == "GAMMA_CORRECTION":
                    values[f"film.imagepipelines.{index}.{step}.value"] = _GAMMA
        if gpu:
            values |= {"opencl.cpu.use": False, "opencl.gpu.use": True, "opencl.devices.select": gpu[0],
                       "opencl.native.threads.count": 0}  # GPU only: no CPU helper threads
            if self._probe.optix:  # in WSL LuxCore has no OptiX, and accelerator OPTIX then fails: AUTO stays
                values |= {"context.cuda.optix.enable": True, "accelerator.type": "OPTIX"}
        else:
            values["film.opencl.enable"] = False  # a CPU job leaves the GPU alone (LuxCore runs pipelines on it)
        settings = pyluxcore.Properties()
        for name, value in values.items():
            settings.Set(pyluxcore.Property(name, value))
        return settings

    def _render(self, session, halts: _Halts, preparing: bool, preview: Path, began: float,
                rendering_since: float) -> tuple[float | None, bool]:
        """Polls until a halt or stop(), writing and announcing a preview at least every TH-04 once samples exist;
        after `preparing-gpu`, the first finished pass sends `rendering`. Returns (seconds from start to the first
        sample, or None; whether stop() ended it). `began` is when Start() was called; `rendering_since` when it
        returned, from which the time halt and `progress` count (R-T7d). The sample halt is LuxCore's.

        A frame is due early enough that the poll cycle it waits for and its own poll and PNG write (each up to a
        few tenths of a second at full size: UpdateStats() sometimes runs LuxCore's noise estimation) still end
        within TH-04 of the previous frame."""
        th04 = self._config.thresholds["TH-04"]["value"]
        first_sample_s = None
        announced = None  # when the last frame was announced
        slowest = 0.0  # longest poll so far
        cost = 0.0  # longest time from the start of a poll to a frame's announcement, so far
        seq = 0
        while not self._stop.wait(_POLL_S):
            polled = time.monotonic()
            samples, done = _poll(session)
            slowest = max(slowest, time.monotonic() - polled)
            rendered_s = polled - rendering_since
            if self._out_of_memory:
                raise JobError("out-of-memory", self._out_of_memory)
            if samples > 0:
                if first_sample_s is None:
                    first_sample_s = polled - began
                    if preparing:
                        self._status("rendering")
                if (announced is None or polled >= announced + th04 - _POLL_S - slowest - cost) and \
                        _write_png(session.GetFilm(), PREVIEW, preview):
                    seq += 1
                    self._emit({"type": "frame", "image": str(preview), "seq": seq, "samples": samples,
                                "target": halts.samples or 0, "progress": _progress(samples, rendered_s, halts),
                                "elapsed_s": self._elapsed()})
                    announced = time.monotonic()
                    cost = max(cost, announced - polled)
            if done or (halts.time_s is not None and rendered_s >= halts.time_s):
                return first_sample_s, False
        return first_sample_s, True

    def _write_final(self, session, folder: Path, samples: int, stopped: bool, denoise: bool, notes: list[str]):
        """final.png and final.exr from the halted session: from FINAL and LINEAR when denoising, else from PREVIEW
        and the raw film. Returns their paths and the seconds spent on the denoised outputs (two OIDN runs)."""
        png, exr = folder / "final.png", folder / "final.exr"
        film = session.GetFilm()
        radiance = np.empty((film.GetHeight(), film.GetWidth(), 3), dtype=np.float32)
        film.GetOutputFloat(pyluxcore.FilmOutputType.RGB, radiance)
        lit = bool(np.any(radiance > 0))
        if samples > 0 and not lit:
            notes.append("the scene has no light source: the image is black")
        # OIDN invents faint speckles on a black film, which auto exposure turns white: a film without light skips it
        denoise = denoise and lit and not stopped
        began = time.monotonic()
        if not _write_png(film, FINAL if denoise else PREVIEW, png):
            raise JobError("internal", f"{png} is locked by another program")
        if denoise:
            linear = pyluxcore.Properties()
            linear.Set(pyluxcore.Property("index", LINEAR))
            film.SaveOutput(str(exr), pyluxcore.FilmOutputType.RGB_IMAGEPIPELINE, linear)
        else:
            film.SaveOutput(str(exr), pyluxcore.FilmOutputType.RGB, pyluxcore.Properties())
        denoise_s = time.monotonic() - began if denoise else 0.0
        return png, exr, denoise_s

    def _log(self, file: TextIO, message: str) -> None:
        """Log sink of the job, called on LuxCore's threads: renderer.log, and out-of-memory reports."""
        file.write(message if message.endswith("\n") else message + "\n")
        if _says_out_of_memory(message):
            self._out_of_memory = message.strip()

    def _status(self, phase: str) -> None:
        self._emit({"type": "status", "phase": phase, "elapsed_s": self._elapsed()})

    def _elapsed(self) -> float:
        return _round(time.monotonic() - self._started)


def _phase1_limits(render: dict) -> list[str]:
    """Notes for what the package asks and Phase 1 does not do: a lens other than pinhole (the camera is always a
    pinhole, with no depth of field), mesh and area lights (only point lights are built), and image pipeline settings
    (the pipelines are fixed: auto exposure and gamma)."""
    notes = []
    lens = render["camera"]["lens"]
    if lens != "pinhole":
        notes.append(f"{lens} lens rendered as pinhole (Phase 1)")
    if render["lights"]["mesh"] or render["lights"]["area"]:
        notes.append("mesh and area lights are not rendered in Phase 1")
    pipeline = render["imagePipeline"]
    if pipeline["tonemap"] != "auto" or pipeline["exposure_EV"] != 0:
        notes.append("image pipeline settings are not applied in Phase 1")
    return notes


def _poll(session) -> tuple[int, bool]:
    """(samples per pixel, halted by LuxCore). LuxCore evaluates its halt, the sample halt, here, in UpdateStats()."""
    session.UpdateStats()
    return session.GetStats().Get("stats.renderengine.pass").GetInt(), session.HasDone()


def _write_png(film, index: int, path: Path) -> bool:
    """Image pipeline `index` as an 8-bit PNG at `path` (see _save_png)."""
    pixels = np.empty((film.GetHeight(), film.GetWidth(), 3), dtype=np.float32)
    film.GetOutputFloat(pyluxcore.FilmOutputType.RGB_IMAGEPIPELINE, pixels, index)
    return _save_png((np.clip(pixels[::-1], 0, 1) * 255 + 0.5).astype(np.uint8), path)


def _write_blank(folder: Path, width: int, height: int) -> tuple[Path, Path]:
    """Black final.png and final.exr for a job stopped before it rendered, so `done` always names existing images.
    The EXR comes from a stand-alone film: no session, no GPU."""
    png, exr = folder / "final.png", folder / "final.exr"
    if not _save_png(np.zeros((height, width, 3), dtype=np.uint8), png):
        raise JobError("internal", f"{png} is locked by another program")
    settings = pyluxcore.Properties()
    for name, value in {"film.width": width, "film.height": height, "film.opencl.enable": False,
                        "film.outputs.0.type": "RGB", "film.outputs.0.filename": str(exr)}.items():
        settings.Set(pyluxcore.Property(name, value))
    pyluxcore.Film(settings, True, False).SaveOutput(str(exr), pyluxcore.FilmOutputType.RGB, pyluxcore.Properties())
    return png, exr


def _save_png(rgb: np.ndarray, path: Path) -> bool:
    """`rgb` (8-bit, top row first) as a PNG at `path`, written to a temporary file and moved over `path` in one
    step, so a reader never sees half an image. False when a reader holds `path` open (Windows refuses the move)."""
    temporary = path.with_name(path.name + ".tmp")
    Image.fromarray(rgb).save(temporary, format="PNG")
    try:
        os.replace(temporary, path)
    except PermissionError:
        temporary.unlink(missing_ok=True)
        return False
    return True


def _progress(samples: int, rendered_s: float, halts: _Halts) -> int:
    """Percent of the way to the halt that comes first; `rendered_s` counts from the end of Start(), as the time halt
    does (R-T7d)."""
    parts = [samples / halts.samples if halts.samples else 0.0, rendered_s / halts.time_s if halts.time_s else 0.0]
    return min(100, int(100 * max(parts)))


def _round(seconds: float | None) -> float | None:
    return None if seconds is None else round(seconds, 3)


def _error(code: str, message: str) -> dict:
    return {"type": "error", "code": code, "message": message}
