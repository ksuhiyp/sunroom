# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""One render job: package -> LuxCore session on a CUDA GPU or the CPU -> preview frames -> final PNG and EXR; and
`retone`, which tones a finished job's image again without rendering.

`RenderJob.run()` blocks, and its thread is the only one that talks to LuxCore; `stop()` and `set_exposure()` may be
called from any other thread. `stop()` only sets an event that the job checks while it loads the scene (after the
package is parsed, between textures, between primitives), before it creates the session, before it starts it, and in
the render loop. Events go to `emit` as dicts shaped as protocol v1 (design section 6.3); `run()` returns the last one,
`done` or `error`, instead of emitting it.

The scene: a job reads its package, fingerprints the scene (scene_cache), and takes the scene the SceneCache kept from
an earlier job when the fingerprint matches, applying only its camera (status `reusing`); otherwise it empties the
cache, builds the scene (status `loading`) and keeps it. The cache is the protocol server's, used by one job at a time,
so it has no lock. A job that fails or is stopped after its scene is built leaves the scene in the cache; one that
fails or is stopped while building it leaves the cache empty.

Image pipelines: LuxCore only makes linear images; the renderer tones them itself, in one function for every preview,
final.png and every re-tone (tone.display: automatic exposure, filmic curve, sRGB; docs/scene-contract.md section 13),
so previews and the final image look the same. PREVIEW (pipeline 0) is TONEMAP_LINEAR at scale 1, an identity: the
film's linear radiance, read for each preview. LINEAR (pipeline 1, only when denoising) is guided OIDN alone; it runs
once, after the halt, when final.exr is saved from it (the denoised scene-referred HDR image, ruling R15), and
final.npz and final.png take that same output. PREVIEW is pipeline 0 because LuxCore's adaptive sampler runs pipeline
0 every few dozen samples while rendering: with OIDN in it each run stalled the render loop for 1.5 to 7 s at 1024 x
768 (measured, GPU and CPU). A stopped render is not denoised (ruling R17): final.exr and final.npz are the raw film,
final.png the raw film toned as the previews are. LuxCore's float buffers are bottom-up, so rows are flipped before
anything is toned or saved.

Every job writes final.npz (linear_image.LinearImage): the pixels of final.exr, top row first, with the package's
tonemap. Without denoising they are the film's RGB output; with it, the LINEAR pipeline's output that final.exr was
saved from, read back without running OIDN again. final.png is final.npz through tone.display, byte for byte. A job
stopped before it rendered writes zeros (and a black final.png, toned the same way).

Exposure: a job starts from its package's imagePipeline.exposure_EV, unless set_exposure() came first; set_exposure()
(the protocol's `tone` for the running job) changes it for the next preview and for the final image. Each `frame` says
which exposure its preview has, and `done.exposure` which one final.png has: a value set after final.png was toned is
not in it, and the client re-tones. `retone` tones a finished job's final.npz again into its final.png, without
LuxCore, for any job folder.

The sky by day (AC-12-3): a job whose scene draws the sky picture by day (SceneStats.sky_picture) reads three sky layers
for every preview and the final image (read_sky_layers): the sky marker's coverage, the picture's own colour along each
pixel's ray (sky_view, computed once per job: the camera is fixed) and the sky's share of the radiance, which tone.display
puts back as it puts back the unlit materials. The room's light is not touched.

Halts: the sample halt is LuxCore's (batch.haltspp); the time halt is the engine's, counted from the moment Start()
returns (ruling R-T7d). LuxCore's batch.halttime counts from the start of Start(), which on a cold GPU kernel cache
compiles for about 2 minutes: a first Draft render (30 s) ended with 0 samples and a black image. A package with the
sun off takes `render.nightSampleFactor` times the preset's samples and time (night_halts; 1 is off).
"""
import functools
import io
import math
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

from sunroom_render import devices, tone
from sunroom_render.config import Config
from sunroom_render.contract import BAD_SCENE, ContractError, RawPackage, parse_package, read_package
from sunroom_render.devices import Probe
from sunroom_render.linear_image import LinearImage
from sunroom_render.materials import UNLIT_GAIN, UNLIT_ID
from sunroom_render.scene_cache import SceneCache, scene_fingerprint
from sunroom_render.scene_loader import (SKY_MARKER_GROUP, SKY_MARKER_RADIANCE, LoadStopped, SceneStats, apply_camera,
                                         build_scene)
from sunroom_render.sky_colour import camera_rays, picture_along

DEVICES = ("auto", "gpu", "cpu")
PREVIEW, LINEAR = 0, 1  # image pipeline indices (module docstring: why the preview is 0); LINEAR only when denoising
STOPPED_NOTE = "stopped: not denoised"  # ruling R17
_POLL_S = 0.1  # render loop period: the halts are checked only when polled, and stop() is noticed within it
_VRAM_SAMPLE_S = 0.5
# The sun's disc is not sky (design section 6.3): LuxCore 2.10.1's `sun` at relsize 1 has the angular radius asin(sun
# radius / mean distance) = asin(695500 / 149600000) (its source's two constants, in km); the pixel filter spreads the disc
# by up to SUN_MARGIN_PX pixels (test_AC_12_3_the_sun_seen_directly_is_not_sky measures it)
SUN_HALF_ANGLE_DEG = math.degrees(math.asin(695500 / 149600000))
SUN_MARGIN_PX = 2
_TINT_EPSILON = 1e-3  # a glass whose channels pass within this of each other is clear: the picture's colour as it is
SETTLE_RADIUS_PX = 7  # the sky's coverage inside a window is averaged over a 15 x 15 box (_settled)
SETTLE_FLOOR = 0.05  # a mark below this is no sky: a wall, a frame, the pixel filter's tail beside them
SETTLE_NEAR = 0.9  # near a window's edge, a mark this close to the window's mean is taken as the window's
REBASE_RADIUS_PX = 3  # a rim pixel of a denoised image takes its background from the pixels beside it within this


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
    memory, VRAM included (the scene is dropped too, but the SceneCache may keep it: a scene holds no VRAM). Nothing
    else may keep a reference: a stored GetStats() or GetFilm() result keeps the session alive."""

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
    def __init__(self, req: RenderRequest, emit: Callable[[dict], None], config: Config, probe: Probe,
                 cache: SceneCache | None = None):
        """`cache` is shared with the jobs before and after this one; None gives the job one of its own (the CLI)."""
        self.req = req
        self._emit = emit
        self._config = config
        self._probe = probe
        self._cache = SceneCache() if cache is None else cache
        self._stop = threading.Event()
        self._out_of_memory: str | None = None  # a LuxCore log line reporting it; set on LuxCore's threads
        self._started = time.monotonic()
        self._exposure_lock = threading.Lock()
        self._exposure_ev: float | None = None  # None until the package is read or set_exposure() is called
        self._unlit = False  # the scene has unlit materials: previews and the final image carry their layers
        self._sky_picture: bytes | None = None  # the scene draws this sky picture by day: the images carry the sky layers
        self._sky: SkyView | None = None  # the picture along the job's camera rays, once rendering starts

    def set_exposure(self, exposure_ev: float) -> None:
        """Thread-safe. The next preview and the final image are toned with `exposure_ev`: the brightness offset on
        the automatic exposure for tonemap `auto`, the whole exposure for `filmic` and `linear`. A value set before
        the job has read its package is newer than the package's imagePipeline.exposure_EV and is kept. Once
        final.png is toned it changes nothing (`done.exposure` says which value final.png has)."""
        with self._exposure_lock:
            self._exposure_ev = float(exposure_ev)

    def _exposure(self) -> float:
        with self._exposure_lock:
            return self._exposure_ev

    def stop(self) -> None:
        """Thread-safe. Seen after the package is fingerprinted, after it is parsed, between textures and between
        primitives while the scene is built, before the session is created, before it is started and within _POLL_S
        while rendering; a stop that comes first (even before run()) ends the job with black images and no session.
        After run() returned it does nothing. Not interruptible, so a stop is seen only when they end: reading and
        hashing the package, `parse_package`, LuxCore's Parse of the scene, Start() (warm: 0.6 to 2.4 s measured on the
        golden homes; a cold GPU kernel cache compiles for minutes) and denoising."""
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
        devices.init_luxcore()
        if self.req.device is not None and self.req.device not in DEVICES:
            raise JobError("bad-message", f"device {self.req.device!r} is not one of {', '.join(DEVICES)}")
        if self.req.preset is not None and self.req.preset not in self._config.tunables["presets"]:
            raise JobError("bad-message", f"unknown preset {self.req.preset!r}")
        notes: list[str] = []

        json_path = Path(self.req.package).absolute()
        folder = json_path.parent
        try:
            raw = read_package(json_path)
        except ContractError as error:
            raise JobError(error.code, error.message) from error
        render = raw.render
        notes += _phase1_limits(render)
        quality = render["quality"]
        sun = render["environment"]["sun"]["enabled"]  # which firefly clamp (radiance_clamp) and halts (night_halts)
        halts = night_halts(self._halts(quality), self._config.tunables, sun)
        # The JSON's device and denoise are the defaults; the request overrides them when it says something (R19)
        denoise = quality["denoise"] if self.req.denoise is None else self.req.denoise
        gpu = self._gpu(self.req.device or quality["device"], notes)
        width, height = render["image"]["width"], render["image"]["height"]
        tonemap = render["imagePipeline"]["tonemap"]
        with self._exposure_lock:
            if self._exposure_ev is None:  # a set_exposure() that came first is newer than the package
                self._exposure_ev = float(render["imagePipeline"]["exposure_EV"])

        with open(folder / "renderer.log", "w", encoding="utf-8", buffering=1) as log, \
                devices.log_sink(partial(self._log, log)):
            lux = _Lux()
            vram = vram_peak = first_sample_s = None
            samples, start_s, render_s, denoise_s = 0, 0.0, 0.0, 0.0
            reused = False
            try:
                if not self._stop.is_set():
                    stats, reused = self._load_scene(raw, lux)
                    if stats is not None:  # None: a stop ended the build
                        notes = list(stats.notes) + notes
                        self._unlit = stats.unlit  # of the scene, kept scene or not: it is what the film outputs follow
                        self._sky_picture = stats.sky_picture
                raw = None  # its bytes are not needed any more: the geometry lives in LuxCore
                load_s = time.monotonic() - self._started
                preparing = False  # kernels to compile: `rendering` then waits for the first finished pass
                if not self._stop.is_set():
                    settings = self._settings(folder, width, height, halts, gpu, denoise, self._unlit, sun,
                                              self._sky_picture is not None)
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
                    png, exr, exposure = self._write_blank(folder, width, height, tonemap)
                else:
                    if self._sky_picture is not None:  # once per job, for every preview and the final image
                        self._sky = sky_view(self._sky_picture, render)
                    began = time.monotonic()
                    lux.session.Start()
                    rendering_since = time.monotonic()  # the time halt's and `progress`'s clock (R-T7d)
                    start_s = rendering_since - began
                    if not preparing:
                        self._status("rendering")
                    first_sample_s, stopped = self._render(lux.session, halts, preparing, folder / "preview.png",
                                                           tonemap, began, rendering_since)
                    samples = _poll(lux.session)[0]
                    render_s = time.monotonic() - began
                    lux.session.Stop()
                    png, exr, denoise_s, exposure = self._write_final(lux.session, folder, samples, stopped, denoise,
                                                                      notes, tonemap)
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
            "times": {"load_s": _round(load_s), "start_s": _round(start_s), "firstSample_s": _round(first_sample_s),
                      "render_s": _round(render_s), "denoise_s": _round(denoise_s)},
            "vramPeakMB": vram_peak,
            "notes": notes,
            "sceneReused": reused,
            "exposure": exposure,
        }

    def _load_scene(self, raw: RawPackage, lux: _Lux) -> tuple[SceneStats | None, bool]:
        """Puts the job's scene in `lux.scene`. Returns (its stats, whether the kept scene was reused); the stats are
        None when a stop ended the job before the build began or during it.

        On a fingerprint match the kept scene serves, shown from this package's camera (status `reusing`). Otherwise
        the cache is emptied first, so the old home is gone before the new one is built and host memory never holds two
        (status `loading`); the new scene is kept once it is built, so a stop or a failure while parsing or building
        leaves the cache empty (a stop that comes during LuxCore's Parse, which cannot be interrupted, keeps the
        complete scene). A stop that came while the package was read and fingerprinted leaves the cache as it is and
        sends no status."""
        try:
            fingerprint = scene_fingerprint(raw)
        except Exception as error:
            # R8, as for parse_package: the hash matched, so whatever breaks on the `.glb` is damage in the package;
            # running out of memory on a huge one is told apart
            raise JobError(error_code(error, BAD_SCENE), f"{raw.render['gltf']['uri']} cannot be read: "
                                                         f"{type(error).__name__}: {error}") from error
        if self._stop.is_set():
            return None, False
        kept = self._cache.get(fingerprint)
        if kept is not None:
            lux.scene, stats = kept
            try:
                apply_camera(lux.scene, raw.render)
            except Exception as error:  # what LuxCore rejects in the package's camera, as when the scene is built
                raise JobError(error_code(error, BAD_SCENE), f"{type(error).__name__}: {error}") from error
            self._status("reusing")
            return stats, True
        self._cache.clear()
        self._status("loading")
        try:
            pkg = parse_package(raw)
            if self._stop.is_set():  # parse_package cannot be interrupted: a stop that came meanwhile is seen here
                raise LoadStopped
            lux.scene, stats = build_scene(pkg, raw.folder, self._config, should_stop=self._stop.is_set)
        except LoadStopped:
            return None, False
        except ContractError as error:
            raise JobError(error.code, error.message) from error
        except Exception as error:  # anything the package makes LuxCore or the builder reject
            # An OSError here is the disk (full, a file locked by antivirus), not the package. Running out of memory
            # is told apart first, whatever the exception class
            default = "internal" if isinstance(error, OSError) else BAD_SCENE
            raise JobError(error_code(error, default), f"{type(error).__name__}: {error}") from error
        self._cache.keep(fingerprint, lux.scene, stats)
        return stats, False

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
                  denoise: bool, unlit: bool, sun: bool, sky: bool = False) -> pyluxcore.Properties:
        """The job's LuxCore settings; `sun` is the package's `environment.sun.enabled` (the firefly clamp's
        choice, radiance_clamp); `sky` that the scene draws its sky picture by day (the sky layers' outputs)."""
        # Output file names are never written by LuxCore (no film.Save()): the engine writes final.* itself.
        values = {
            "renderengine.type": "PATHOCL" if gpu else "PATHCPU",
            "sampler.type": "SOBOL",
            # One pixel per Sobol bucket, not LuxCore's 16 (the grid pattern, Plan 2 Task 5). A bucket is a 4 x 4
            # Morton block that a task walks one pixel per sample; the GPU runs 262144 tasks, about 55 per bucket at
            # 320 x 240, all in step, so a halt part way through a round left the buckets' last pixels with tens of
            # samples fewer or none: per pixel (SAMPLECOUNT) 0 to 65 at a mean of 49, a 4 x 4 lattice OIDN turned into
            # a grid (gridPeak 0.0101 to 0.24 in 13 of 34 Draft renders of the night fixture on the Windows GPU). With
            # one pixel per bucket: 39 to 46 at a mean of 42, gridPeak 0.0026, at the same speed (Example7 at
            # Standard: 6.3 and 6.4 samples per second). The CPU, one bucket per thread, never showed it; one sampler
            # setup for both
            "sampler.sobol.bucketsize": 1,
            "path.pathdepth.total": halts.depth,
            "path.pathdepth.diffuse": halts.depth,
            "path.pathdepth.glossy": halts.depth,
            "path.pathdepth.specular": halts.depth,
            "film.width": width,
            "film.height": height,
            "film.outputs.0.type": "RGB_IMAGEPIPELINE",
            "film.outputs.0.index": PREVIEW,
            "film.outputs.0.filename": str(folder / "preview.png"),
            "film.outputs.1.type": "RGB",
            "film.outputs.1.filename": str(folder / "final.exr"),
        }
        clamp = radiance_clamp(self._config.tunables, sun)
        if clamp > 0:  # fireflies (UC-20): LuxCore's variance clamp; 0 is off
            values["path.clamping.variance.maxvalue"] = clamp
        # No `lightstrategy.*`: LuxCore's default, LOG_POWER. DLS_CACHE (the direct-light sampling cache) was tried for
        # the night grain and dropped: in 2.10.1 it builds without bound at its defaults (a 22-triangle room: 111 s and
        # 21.7 GB; a real home: over 9.7 GB in 38 s on the GPU) and, bounded, delays the scene start by 4 to 66 s and
        # worsens the grain (docs/scene-contract.md section 13, "Night grain"); night_halts adds samples instead
        if halts.samples is not None:
            values["batch.haltspp"] = halts.samples
        # No batch.halttime: the time halt is the engine's (_render), see the module docstring (R-T7d)
        if denoise:
            # OIDN uses albedo and normal guides only when the film has these channels; without them it smears
            # textures (Phase 0)
            values |= {"film.outputs.2.type": "ALBEDO", "film.outputs.2.filename": str(folder / "albedo.exr"),
                       "film.outputs.3.type": "AVG_SHADING_NORMAL", "film.outputs.3.filename": str(folder / "normal.exr")}
        if unlit:  # the unlit layers (read_unlit_layers), numbered after outputs 0 and 1 and, when denoising, 2 and 3
            values |= unlit_film_outputs(4 if denoise else 2, folder)
        if sky:  # the sky layers (read_sky_layers), after those
            values |= sky_film_outputs(2 + 2 * denoise + 2 * unlit, folder)
        # Linear images only: the renderer tones them (tone.display). PREVIEW is an identity, LINEAR guided OIDN alone
        values |= {f"film.imagepipelines.{PREVIEW}.0.type": "TONEMAP_LINEAR",
                   f"film.imagepipelines.{PREVIEW}.0.scale": 1.0}
        if denoise:
            values[f"film.imagepipelines.{LINEAR}.0.type"] = "INTEL_OIDN"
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

    def _render(self, session, halts: _Halts, preparing: bool, preview: Path, tonemap: str, began: float,
                rendering_since: float) -> tuple[float | None, bool]:
        """Polls until a halt or stop(), writing and announcing a preview at least every TH-04 once samples exist;
        after `preparing-gpu`, the first finished pass sends `rendering`. Returns (seconds from start to the first
        sample, or None; whether stop() ended it). `began` is when Start() was called; `rendering_since` when it
        returned, from which the time halt and `progress` count (R-T7d). The sample halt is LuxCore's.

        A frame is due early enough that the poll cycle it waits for and its own poll, tone and PNG write (each up to
        a few tenths of a second at full size: UpdateStats() sometimes runs LuxCore's noise estimation) still end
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
                if announced is None or polled >= announced + th04 - _POLL_S - slowest - cost:
                    exposure_ev = self._write_preview(session.GetFilm(), tonemap, preview)
                    if exposure_ev is not None:
                        seq += 1
                        self._emit({"type": "frame", "image": str(preview), "seq": seq, "samples": samples,
                                    "target": halts.samples or 0, "progress": _progress(samples, rendered_s, halts),
                                    "elapsed_s": self._elapsed(), "exposure_EV": exposure_ev})
                        announced = time.monotonic()
                        cost = max(cost, announced - polled)
            if done or (halts.time_s is not None and rendered_s >= halts.time_s):
                return first_sample_s, False
        return first_sample_s, True

    def _write_preview(self, film, tonemap: str, path: Path) -> float | None:
        """preview.png: the PREVIEW pipeline's linear pixels toned with the job's exposure as it is now (see _save_png).
        Returns that exposure, or None when a reader holds preview.png open (the frame is skipped)."""
        radiance = np.empty((film.GetHeight(), film.GetWidth(), 3), dtype=np.float32)
        film.GetOutputFloat(pyluxcore.FilmOutputType.RGB_IMAGEPIPELINE, radiance, PREVIEW)
        exposure_ev = self._exposure()
        mask, colour = read_unlit_layers(film) if self._unlit else (None, None)
        sky = read_sky_layers(film, self._sky) if self._sky is not None else (None, None, None)
        rgb, _ = tone.display(LinearImage(radiance[::-1], mask, colour, tonemap, *sky), exposure_ev,
                              self._config.tunables)
        return exposure_ev if _save_png(rgb, path) else None

    def _write_final(self, session, folder: Path, samples: int, stopped: bool, denoise: bool, notes: list[str],
                     tonemap: str) -> tuple[Path, Path, float, dict]:
        """final.exr, final.npz and final.png from the halted session. When denoising, final.exr is the LINEAR
        pipeline's output (one guided OIDN run), which final.npz reads back from the film; else both are the raw film.
        final.png is final.npz toned (_write_toned). Returns the PNG's and the EXR's paths, the seconds spent writing
        the three when OIDN ran (else 0.0), and `done.exposure`."""
        exr = folder / "final.exr"
        film = session.GetFilm()
        radiance = np.empty((film.GetHeight(), film.GetWidth(), 3), dtype=np.float32)
        film.GetOutputFloat(pyluxcore.FilmOutputType.RGB, radiance)
        lit = bool(np.any(radiance > 0))
        if samples > 0 and not lit:
            notes.append("the scene has no light source: the image is black")
        # OIDN invents faint speckles on a black film, which the automatic exposure turns white: a film without light
        # skips it
        denoise = denoise and lit and not stopped
        began = time.monotonic()
        raw = None
        if denoise:
            if self._sky is not None:
                raw = radiance[::-1].copy()  # the raw film, for rebase_on_denoised
            linear = pyluxcore.Properties()
            linear.Set(pyluxcore.Property("index", LINEAR))
            film.SaveOutput(str(exr), pyluxcore.FilmOutputType.RGB_IMAGEPIPELINE, linear)
            # SaveOutput ran the pipeline and left its result in the film: read it without running OIDN again
            film.GetOutputFloat(pyluxcore.FilmOutputType.RGB_IMAGEPIPELINE, radiance, LINEAR, False)
        else:
            film.SaveOutput(str(exr), pyluxcore.FilmOutputType.RGB, pyluxcore.Properties())
        mask, colour = read_unlit_layers(film) if self._unlit else (None, None)
        sky = read_sky_layers(film, self._sky) if self._sky is not None else (None, None, None)
        if raw is not None:
            rebase_on_denoised(sky[0], sky[2], radiance[::-1], raw)
        image = LinearImage(np.ascontiguousarray(radiance[::-1]), mask, colour, tonemap, *sky)
        png, exposure = self._write_toned(image, folder)
        denoise_s = time.monotonic() - began if denoise else 0.0
        return png, exr, denoise_s, exposure

    def _write_blank(self, folder: Path, width: int, height: int, tonemap: str) -> tuple[Path, Path, dict]:
        """Black final.exr, a zero final.npz and the black final.png it tones to, for a job stopped before it
        rendered, so `done` always names existing images. The EXR comes from a stand-alone film: no session, no GPU.
        Returns the PNG's and the EXR's paths and `done.exposure`."""
        exr = folder / "final.exr"
        settings = pyluxcore.Properties()
        for name, value in {"film.width": width, "film.height": height, "film.opencl.enable": False,
                            "film.outputs.0.type": "RGB", "film.outputs.0.filename": str(exr)}.items():
            settings.Set(pyluxcore.Property(name, value))
        pyluxcore.Film(settings, True, False).SaveOutput(str(exr), pyluxcore.FilmOutputType.RGB,
                                                         pyluxcore.Properties())
        png, exposure = self._write_toned(
            LinearImage(np.zeros((height, width, 3), dtype=np.float32), None, None, tonemap), folder)
        return png, exr, exposure

    def _write_toned(self, image: LinearImage, folder: Path) -> tuple[Path, dict]:
        """final.npz from `image`, then final.png: `image` toned with the job's exposure as it is now. Returns the PNG's
        path and `done.exposure`, how final.png was toned. The npz comes first, so a re-tone can still mend a
        final.png that was held open."""
        exposure_ev = self._exposure()
        rgb, auto_ev = tone.display(image, exposure_ev, self._config.tunables)
        image.save(folder / "final.npz")
        png = folder / "final.png"
        if not _save_png(rgb, png):
            raise JobError("internal", f"{png} is locked by another program")
        return png, {"tonemap": image.tonemap, "auto_EV": auto_ev, "exposure_EV": exposure_ev}

    def _log(self, file: TextIO, message: str) -> None:
        """Log sink of the job, called on LuxCore's threads: renderer.log, and out-of-memory reports."""
        file.write(message if message.endswith("\n") else message + "\n")
        if _says_out_of_memory(message):
            self._out_of_memory = message.strip()

    def _status(self, phase: str) -> None:
        self._emit({"type": "status", "phase": phase, "elapsed_s": self._elapsed()})

    def _elapsed(self) -> float:
        return _round(time.monotonic() - self._started)


def radiance_clamp(tunables: dict, sun: bool) -> float:
    """The firefly clamp (UC-20, design section 6.5) for a package whose sun is on (`sun`, its
    `environment.sun.enabled`) or off: LuxCore's `path.clamping.variance.maxvalue`, in its radiance units; 0 is off.
    It limits each sample's radiance, not a light. Both values are in `render` of config/tunables.json, each chosen
    with tools/clean_check.py by one rule (the largest value that leaves at most a tenth of the unclamped speckles
    while the brightest 1 % loses under 10 % of its mean): `radianceClamp` on the golden day renders (Plan 2 Task 5),
    `radianceClampNight` on the golden night renders (Plan 2's final fix wave; no value met the rule on all three
    night homes, so it is the one meeting it on the most with the fewest speckles: docs/phase2-log.md). A day clamp
    sits at sun and sky radiance, hundreds of times above a lamp-lit night's fireflies (luminance 5 to 41 in the night
    renders), which the night's automatic exposure then brightens; the sun flag tells the two light scales apart, so
    a lamp-lit day scene (sun on) keeps the day clamp."""
    render = tunables["render"]
    return float(render["radianceClamp"] if sun else render["radianceClampNight"])


def night_halts(halts: _Halts, tunables: dict, sun: bool) -> _Halts:
    """The halts of a job whose package has the sun on (`sun`, its `environment.sun.enabled`) or off (UC-20, design
    section 6.1): with the sun on, the preset's own; with it off (a night, lamps only), the samples and the time are
    `render.nightSampleFactor` times the preset's, a factor from 1 (off) to 2 (the most the design allows: a night render
    may take twice the time). A lamp-lit wall's fine white dots are noise from lamps that reach each point by chance
    paths; more samples per pixel average them out, and a day scene, lit by the sun and the sky, has none of them. The
    samples become a whole number; a halt that is not set stays unset; the depth is the preset's."""
    factor = float(tunables["render"]["nightSampleFactor"])
    if not 1 <= factor <= 2:
        raise ValueError(f"render.nightSampleFactor is {factor}: it is from 1 (off) to 2 (config/tunables.json)")
    if sun or factor == 1:
        return halts
    return _Halts(samples=None if halts.samples is None else round(halts.samples * factor),
                  time_s=None if halts.time_s is None else halts.time_s * factor, depth=halts.depth)


def unlit_film_outputs(first: int, folder: Path) -> dict[str, object]:
    """LuxCore film outputs `film.outputs.<first>` and `<first + 1>` for the unlit materials (T11): BY_MATERIAL_ID, the
    radiance of the paths whose first hit is a material with id UNLIT_ID, and MATERIAL_ID_MASK, how much of each pixel
    such a hit covers; `read_unlit_layers` reads them. `first` must be above the numbers of the outputs the job already
    has. Neither is ever written (the engine saves its own images), but LuxCore wants a file name in a format it can
    write: `.exr`.

    BY_MATERIAL_ID, not EMISSION. EMISSION is the radiance of every light the camera sees directly (sky, sun, lamps),
    so a pixel the unlit surface covers in part, with sky behind it, held 10^5 times its colour (measured, CPU and GPU).
    BY_MATERIAL_ID holds only what the unlit material's own paths carry: colour x UNLIT_GAIN x coverage, exactly (measured
    on the CPU, within 1.6 % at a few edge pixels, and on the GPU, exactly)."""
    return {
        f"film.outputs.{first}.type": "BY_MATERIAL_ID",
        f"film.outputs.{first}.id": UNLIT_ID,
        f"film.outputs.{first}.filename": str(Path(folder) / "unlit-colour.exr"),
        f"film.outputs.{first + 1}.type": "MATERIAL_ID_MASK",
        f"film.outputs.{first + 1}.id": UNLIT_ID,
        f"film.outputs.{first + 1}.filename": str(Path(folder) / "unlit-mask.exr"),
    }


def read_unlit_layers(film) -> tuple[np.ndarray, np.ndarray]:
    """The unlit layers of a film that has `unlit_film_outputs`: (mask, colour), float32, top row first. `mask`
    (height, width) is the share of each pixel the unlit materials cover, 0 to 1. `colour` (height, width, 3) is their
    own colour, the radiance they carry divided by UNLIT_GAIN and by the coverage (the film holds colour x gain x
    coverage), so an anti-aliased edge pixel keeps the surface's colour and the mask says how much of the pixel it is;
    it is 0 where the coverage is 0."""
    height, width = film.GetHeight(), film.GetWidth()
    mask = np.empty((height, width), dtype=np.float32)
    film.GetOutputFloat(pyluxcore.FilmOutputType.MATERIAL_ID_MASK, mask)
    carried = np.empty((height, width, 3), dtype=np.float32)
    film.GetOutputFloat(pyluxcore.FilmOutputType.BY_MATERIAL_ID, carried)
    mask, carried = mask[::-1], carried[::-1]  # LuxCore's rows run bottom-up
    colour = np.zeros(carried.shape, dtype=np.float32)
    covered = mask > 0
    if covered.any():  # a scene with unlit materials the camera does not see leaves both layers empty
        colour[covered] = carried[covered] / (UNLIT_GAIN * mask[covered][:, None])
    return np.ascontiguousarray(mask), colour


def sky_film_outputs(first: int, folder: Path) -> dict[str, object]:
    """LuxCore film outputs `film.outputs.<first>` and `<first + 1>` for the sky by day (AC-12-3): RADIANCE_GROUP for the
    sky marker's group (scene_loader.SKY_MARKER_GROUP), the marker's radiance x the share of each pixel's camera paths
    that reach the environment directly or through architectural glass (x the glass's transmission), and EMISSION, the
    radiance of the lights the camera sees there, the sky's share of the pixel; `read_sky_layers` reads them. `first` must
    be above the numbers of the outputs the job already has. Neither is ever written (the engine saves its own images),
    but LuxCore wants a file name in a format it can write: `.exr`."""
    return {
        f"film.outputs.{first}.type": "RADIANCE_GROUP",
        f"film.outputs.{first}.id": SKY_MARKER_GROUP,
        f"film.outputs.{first}.filename": str(Path(folder) / "sky-mark.exr"),
        f"film.outputs.{first + 1}.type": "EMISSION",
        f"film.outputs.{first + 1}.filename": str(Path(folder) / "sky-emission.exr"),
    }


@dataclass(frozen=True)
class SkyView:
    """The sky picture as a job's camera sees it, worked out once per job (the camera is fixed) and used for every preview
    and the final image."""
    colour: np.ndarray  # (height, width, 3) float32, top row first: the picture's sRGB colour along each pixel's ray
    beside_sun: np.ndarray  # (height, width) float32: 0 where the ray meets the sun's disc (it is not sky), else 1


def sky_view(picture: bytes, render: dict) -> SkyView:
    """The SkyView of the sky picture `picture` (encoded image bytes, SceneStats.sky_picture) for the package's camera and
    image size (sky_colour). By day, the pixels whose ray passes within the sun's angular radius plus SUN_MARGIN_PX pixels
    of `environment.sun.direction` are the sun's, not the sky's."""
    with Image.open(io.BytesIO(picture)) as image:
        pixels = np.asarray(image.convert("RGB"))
    camera, size = render["camera"], render["image"]
    rays = camera_rays(camera, size["width"], size["height"])
    beside_sun = np.ones(rays.shape[:2], dtype=np.float32)
    sun = render["environment"]["sun"]
    if sun["enabled"]:
        towards = np.asarray(sun["direction"], dtype=np.float64)
        pixel = math.radians(camera["horizontalFov_deg"]) / size["width"]  # a pixel's angle at the centre, the largest
        limit = math.cos(math.radians(SUN_HALF_ANGLE_DEG) + SUN_MARGIN_PX * pixel)
        beside_sun[rays @ (towards / np.linalg.norm(towards)) >= limit] = 0
    return SkyView(picture_along(pixels, rays), beside_sun)


def read_sky_layers(film, view: SkyView) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The sky layers of a film that has `sky_film_outputs`: (mask, colour, radiance), float32, top row first.

    `mask` (height, width) is how much of each pixel the sky covers, 0 to 1: the marker's light group over its radiance,
    its largest channel (the glass's clearest), averaged inside windows (_settled) and 0 at the sun. `colour` (height,
    width, 3) is the picture's colour from `view`, through the glass's tint where the sky is seen through tinted glass
    (_through_glass). `radiance` (height, width, 3) is the film's EMISSION where the mask is above 0 and 0 elsewhere: the
    radiance the sky puts in the pixel, sample for sample the part of the raw film's radiance it accounts for (lamps the
    camera sees are in EMISSION too, and are left out with the mask)."""
    height, width = film.GetHeight(), film.GetWidth()
    marked = np.empty((height, width, 3), dtype=np.float32)
    film.GetOutputFloat(pyluxcore.FilmOutputType.RADIANCE_GROUP, marked, SKY_MARKER_GROUP)
    emitted = np.empty((height, width, 3), dtype=np.float32)
    film.GetOutputFloat(pyluxcore.FilmOutputType.EMISSION, emitted)
    seen = marked[::-1] / np.float32(SKY_MARKER_RADIANCE)  # LuxCore's rows run bottom-up
    mask = _settled(seen.max(axis=2)) * view.beside_sun
    sky = mask > 0
    radiance = np.zeros((height, width, 3), dtype=np.float32)
    radiance[sky] = emitted[::-1][sky]
    return np.ascontiguousarray(mask, dtype=np.float32), _through_glass(view.colour, seen, sky), radiance


def _settled(seen: np.ndarray) -> np.ndarray:
    """The sky's coverage, 0 to 1, from the mark `seen` (its largest channel, not clipped), with the noise of glass
    taken out inside windows.

    LuxCore passes a camera ray through architectural glass at random (three times in four, weighted by 4/3), so the mark
    through glass is noisy: a standard deviation of 2 to 6 % at 64 to 512 samples and about 26 % at 16, from pixel to
    pixel (Task 3), which the sky's colour would take as speckle over a denoised image. A pixel is unmarked below
    SETTLE_FLOOR (a wall, a frame; the pixel filter's faint tails beside them); a window's settled pixels are the marked
    ones with no unmarked pixel within 4 pixels (the filter spreads an edge over two or three, and leaves 1 % of it on the
    third: a window's mean taken there came out 1 % low at its corners). A marked pixel with no unmarked one within 2
    pixels, or whose mark is at least SETTLE_NEAR times the mean round it, takes that mean: the mean of the mark over the
    settled pixels in the (2 SETTLE_RADIUS_PX + 1)^2 box round it. The slope of an edge and a bar
    across a window keep their own coverage; the open sky, 1 all round, stays 1. Measured on Task 3's window wall: inside
    the glazed window the colour stays within 2 to 3 levels of the picture's at 16, 64 and 256 samples (unsettled: up to
    21 levels at 64); against a 1024-sample render the window's mean error falls from 3.1 to 1.0 levels at 64 samples, its
    anti-aliased rim keeping some noise (99th percentile 13 levels, with a bright sky reflected in the glass); an open
    window's coverage moves by at most 0.1, at pixels 90 % covered or more. Windows of different glass within the box's
    reach are averaged together. Only the rectangle round the marked pixels is worked on (a window is a small part of
    most images)."""
    settled = np.clip(seen, 0, 1).astype(np.float32)
    marked = seen >= SETTLE_FLOOR
    if not marked.any():
        return settled
    rows, columns = np.flatnonzero(marked.any(axis=1)), np.flatnonzero(marked.any(axis=0))
    margin = 4  # unmarked pixels round the rectangle, where the image has them, for the distance tests
    part = (slice(max(rows[0] - margin, 0), rows[-1] + margin + 1),
            slice(max(columns[0] - margin, 0), columns[-1] + margin + 1))
    seen, marked = seen[part], marked[part]
    near = [(~marked).astype(np.float32)]  # near[k]: an unmarked pixel within k pixels
    for _ in range(4):
        near.append(_spread(near[-1], np.maximum))
    weight = (near[4] == 0).astype(np.float64)
    count = _box_sum(weight, SETTLE_RADIUS_PX)
    mean = _box_sum(seen * weight, SETTLE_RADIUS_PX) / np.maximum(count, 1)
    take = marked & (count > 0) & ((near[2] == 0) | (seen >= SETTLE_NEAR * mean))
    settled[part][take] = np.clip(mean[take], 0, 1)
    return settled


def _spread(values: np.ndarray, pick) -> np.ndarray:
    """`pick` (np.maximum, say) of the 3 x 3 pixels round each pixel; the image's edge pixels stand for the ones beyond
    it."""
    height, width = values.shape
    padded = np.pad(values, 1, mode="edge")
    return functools.reduce(pick, [padded[row:row + height, column:column + width]
                                   for row in range(3) for column in range(3)])


def _box_sum(values: np.ndarray, radius: int) -> np.ndarray:
    """The sum of `values` (float64) over the (2 radius + 1)^2 box round each pixel, cut at the image's edges (a
    summed-area table: the cost does not grow with the box)."""
    table = np.pad(np.cumsum(np.cumsum(values, axis=0), axis=1), ((1, 0), (1, 0)))
    height, width = values.shape
    rows, columns = np.arange(height), np.arange(width)
    top, bottom = np.clip(rows - radius, 0, height), np.clip(rows + radius + 1, 0, height)
    left, right = np.clip(columns - radius, 0, width), np.clip(columns + radius + 1, 0, width)
    return (table[np.ix_(bottom, right)] - table[np.ix_(top, right)] - table[np.ix_(bottom, left)]
            + table[np.ix_(top, left)])


def _through_glass(colour: np.ndarray, seen: np.ndarray, sky: np.ndarray) -> np.ndarray:
    """`colour` (sRGB) with the glass's tint at the `sky` pixels seen through tinted glass: per channel, the mark over its
    largest channel, the glass's transmission next to its clearest channel, applied in linear light. Open windows and
    clear glass (the channels within _TINT_EPSILON) keep the picture's colour as it is; then `colour` itself is returned,
    shared by the job's images (nothing changes it)."""
    marks = seen[sky]
    tint = np.clip(marks / np.maximum(marks.max(axis=1, keepdims=True), np.float32(1e-30)), 0, 1)
    tinted = tint.min(axis=1) < 1 - _TINT_EPSILON
    if not tinted.any():
        return colour
    rows, columns = np.nonzero(sky)
    rows, columns = rows[tinted], columns[tinted]
    result = colour.copy()
    result[rows, columns] = tone.srgb_encode(tint[tinted] * tone.srgb_decode(colour[rows, columns]))
    return result


def rebase_on_denoised(mask: np.ndarray, sky_radiance: np.ndarray, denoised: np.ndarray, raw: np.ndarray) -> None:
    """For a denoised final image: changes `sky_radiance` (in place, by a correction added where the sky covers the
    pixel) so that the denoised radiance minus it is the background tone.display puts back, denoised too. `denoised` and
    `raw` are top row first.

    The film's EMISSION is the sky's share of the raw film, sample for sample; the denoiser moves light across the edges
    of a window (and smooths the random pass-through of glass), so the denoised radiance minus that share left, in the
    rim pixels the sky covers in part, bright halos and black specks (where it falls below 0); the raw remainder (raw -
    EMISSION) left the raw film's grain there instead (Task 3, fix round 1: up to 89 levels below the pixels round it at 64
    samples, a halo of up to 36 levels without the correction). So a pixel the sky covers in part takes as its
    background the mean of the denoised radiance of the pixels the sky does not touch (s = 0) within REBASE_RADIUS_PX:
    the frame, the wall or the ground beside it, as the denoiser left them; the pixel is then toned as (1 - s) x that +
    s x the picture's colour. In part: s at most SETTLE_NEAR times the largest s within REBASE_RADIUS_PX, so that a pixel
    wholly behind a pane that passes less than all the light (s 0.92, say) keeps the glass's reflection as its
    background. A pixel with no pixel at s = 0 near (inside a bar under REBASE_RADIUS_PX wide), and any other pixel the
    sky covers, take the raw remainder (the radiance minus it is raw - EMISSION)."""
    sky = mask > 0
    if not sky.any():
        return
    weight = (mask == 0).astype(np.float64)
    count = _box_sum(weight, REBASE_RADIUS_PX)
    beside = np.stack([_box_sum(denoised[..., channel] * weight, REBASE_RADIUS_PX) for channel in range(3)], axis=2)
    beside /= np.maximum(count, 1)[..., None]
    largest = mask
    for _ in range(REBASE_RADIUS_PX):
        largest = _spread(largest, np.maximum)
    partly = (mask <= SETTLE_NEAR * largest) & (count > 0)
    # The background in the radiance: (1 - s) x the pixels beside, or the raw remainder; the correction to the sky's share
    # makes `denoised - sky_radiance` that
    background = np.where(partly[..., None], (1 - mask)[..., None] * beside, raw - sky_radiance).astype(np.float32)
    correction = denoised - background - sky_radiance
    sky_radiance[sky] += correction[sky]


def retone(job: Path, exposure_ev: float, config: Config) -> dict:
    """Tones a finished job's image again, without rendering: `<job>/final.npz` through tone.display with
    `exposure_ev`, written over `<job>/final.png` (see _save_png). Any job folder will do, from this process or an
    earlier one; nothing here touches LuxCore. Returns the protocol's `toned`: `image` is final.png's path, or None
    with a one-line `message` when the folder is gone, final.npz is missing or unreadable, or a reader holds final.png
    open. Never raises."""
    job = Path(job)
    exposure_ev = float(exposure_ev)
    toned = {"type": "toned", "job": str(job), "image": None, "exposure_EV": exposure_ev, "message": None}
    npz, png = job / "final.npz", job / "final.png"
    try:
        if not job.is_dir():
            message = f"the job folder {job} is gone: its image can no longer be adjusted"
        elif not npz.is_file():
            message = f"{job} holds no final.npz: there is no finished job there to adjust"
        else:
            try:
                image = LinearImage.load(npz)
            except Exception as error:
                message = f"{npz} cannot be read: {type(error).__name__}: {error}"
            else:
                rgb, _ = tone.display(image, exposure_ev, config.tunables)
                if _save_png(rgb, png):
                    return toned | {"image": str(png)}
                message = f"{png} is locked by another program"
    except Exception as error:  # a disk error, a final.npz whose layers do not fit together, ...
        message = f"{job} could not be re-toned: {type(error).__name__}: {error}"
    return toned | {"message": " ".join(message.splitlines())}


def _phase1_limits(render: dict) -> list[str]:
    """Notes for what the package asks and Phase 1 does not do: a lens other than pinhole (the camera is always a
    pinhole, with no depth of field). Point, mesh and ceiling lights are all built; the scene loader notes a mesh light
    with no geometry and a ceiling light with no area."""
    notes = []
    lens = render["camera"]["lens"]
    if lens != "pinhole":
        notes.append(f"{lens} lens rendered as pinhole (Phase 1)")
    return notes


def _poll(session) -> tuple[int, bool]:
    """(samples per pixel, halted by LuxCore). LuxCore evaluates its halt, the sample halt, here, in UpdateStats()."""
    session.UpdateStats()
    return session.GetStats().Get("stats.renderengine.pass").GetInt(), session.HasDone()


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
