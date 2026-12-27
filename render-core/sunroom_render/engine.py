# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""One render job: package -> LuxCore session on a CUDA GPU or the CPU -> preview frames -> final PNG and EXR; and
`retone`, which tones a finished job's image again without rendering.

`RenderJob.run()` blocks, and its thread is the only one that talks to LuxCore; `stop()` and `set_exposure()` may be
called from any other thread. `stop()` only sets an event that the job checks while it loads the scene (after the
package is parsed, between textures, between primitives), before it creates the session, before it starts it, and in
the render loop. Events go to `emit` as dicts shaped as protocol v1 (design section 6.3); `run()` returns the last one,
`done` or `error`, instead of emitting it.

Stop and finish (P3-3, AC-07-1, BL-028; design 2026-12-23 section 5.6). A stop that ends rendering: the job keeps the
render loop's last sample count (no poll before the halt: ruling R34, a poll takes up to 0.72 s at 27 MP), halts the
session (Stop()), sends `stopping`, copies the outputs its stopped images are made from (FilmCopy)
and saves final.exr, closes the session, which gives the GPU's memory back, and only then writes final.npz and final.png
from the copy (D3's order B, docs/phase3-log.md: Stop() alone keeps about 285 MiB until the session is closed, so the
copy comes first). A job that reaches its halt sends `finishing`, then denoises and writes from the live film as before; a
stop from then on changes nothing (the job ends `done`, not stopped). Previews are made on a worker thread (ruling R10;
D4: a preview's tone, sky layers, meter and PNG write each take from 2 to 10 s at 4096 x 3072 and more): the render loop
copies the outputs a preview reads (FilmCopy; it checks for a stop between two reads), hands the copy over and, while
the worker makes the preview, only waits for a stop: it does not poll LuxCore until the worker is done (ruling R38:
pyluxcore holds the GIL through a poll and a film read, and a poll, UpdateStats, merges the film, so polls every _POLL_S held the
worker up, by 0.18 s a preview at 1024 x 768, which put the frames over TH-04, and by 128 of a first preview's 147 s at
23.5 MP; it is the poll pattern of renderer 0.12.0, whose previews were made in the loop). So a stop is seen within
_POLL_S plus at most the LuxCore call in progress: one output read (0.6 s measured at 33.9 MP, D4) or one poll
(UpdateStats: 0.59 to 0.72 s at 27 to 34 MP, D4; 0.77 to 1.09 s at 23.5 to 24.9 MP, R38); while that call runs,
pyluxcore holding the GIL, not even the protocol's reader can take the stop, and as Python hands the GIL between threads
the reader can miss the gap before the next call too (two of three stops at 24.9 MP after the fix were taken after the
read that followed the poll, R38). The halts are seen at the first poll after a preview: the loop let the preview in
flight finish before `finishing` anyway, and `finishing` now comes at most one wait (_POLL_S) and one poll after that
preview ends. The worker checks for a stop or the end of rendering between its steps and abandons its preview then;
preview.png is replaced, and the frame sent, only for a complete preview, under a lock the loop takes when rendering
ends, so no frame follows `stopping` or `finishing`. At a halt the loop starts no new preview once a frame has gone out, so `finishing` follows the halt at once,
and lets the preview in flight finish first (a stop meanwhile abandons it), so the frames still end before `finishing`.
The worker never touches LuxCore: only the job's thread reads the session and the film. A copy is let go as soon as its
image's readers have read it (FilmCopy.release), so it is not held through the meter, the tone and the PNG; a preview the
host has no memory for is dropped, not the job, and the next is tried TH-04 later.

Where the time goes (R38): renderer.log gets a `stop:` line for a stop that ends rendering (when the renderer took the
stop, what the render loop was doing then and since when, how long Stop() took and when `stopping` went out, then the
stopped write's steps), a `halt:` line for a job that reached its halt (Stop()'s time), a `preview N:` line for the first
frame and for every frame that came more than TH-04 after the one before it (the poll, the copy, the worker's steps), and
a `previews:` line when rendering ends (the frames' gaps, the time to make one, the polls). Times are the job's, from
run(), in seconds; a support file shows a slow stop or slow frames with them.

The scene: a job reads its package, fingerprints the scene (scene_cache) and checks it against the GPU's memory
(P3-3, `_fit`: below), then takes the scene the SceneCache kept from an earlier job when the fingerprint and the
texture plan match, applying only its camera (status `reusing`); otherwise it empties the cache, builds the scene with
the plan (status `loading`) and keeps it. The cache is the protocol server's, used by one job at a time, so it has no
lock. A job that fails or is stopped after its scene is built leaves the scene in the cache; one that fails or is
stopped while building it leaves the cache empty.

The memory check (P3-3, AC-09-2, AC-22-1; design 2026-12-23 section 5.4): every job's package is scanned
(vram_check.scan_package: its outputs, triangles and texture headers, nothing decoded). A GPU job is then checked
against the memory nvidia-smi says is free now (vram_check.check): it gets a texture plan (the textures halved in the
renderer's own copy under `lux/`, NOTHING_SHRUNK when they fit whole) or, when it cannot fit with every texture at its
floor, ends with `error` `too-large` and its figures before any status, so nothing is built and the kept scene stays.
A CPU job is never checked: nothing shrunk, never refused. The first status (`loading` or `reusing`) carries
`stopWithin_s`, how long a stop asked before rendering may have to wait (vram_check.stop_within_s, ruling R21), and
`done.texturesReduced` says what the plan shrank. renderer.log gets the check's figures and, after rendering, the
predicted against the measured memory.
Three test switches, read from the environment (docs/protocol-v1.md section 9): NO_VRAM_CHECK_ENV, VRAM_IN_USE_ENV and
DRIVER_TOO_OLD_ENV (a GPU job fails just before Start() as on a driver too old: `driver-too-old`, BL-232).

Image pipelines: LuxCore only makes linear images; the renderer tones them itself, in one function for every preview,
final.png and every re-tone (tone.display: automatic exposure, filmic curve, sRGB; docs/scene-contract.md section 13),
so previews and the final image look the same. PREVIEW (pipeline 0) is TONEMAP_LINEAR at scale 1, an identity: the
film's linear radiance, read for each preview. LINEAR (pipeline 1, only when denoising) is guided OIDN alone; it runs
once, after the halt, when final.exr is saved from it (the denoised scene-referred HDR image, ruling R15), and
final.npz and final.png take that same output (a Spherical job's, a wrapped one: below). PREVIEW is pipeline 0 because
LuxCore's adaptive sampler runs pipeline 0 every few dozen samples while rendering: with OIDN in it each run stalled the
render loop for 1.5 to 7 s at 1024 x 768 (measured, GPU and CPU). A stopped render is not denoised (ruling R17):
final.exr and final.npz are the raw film, final.png the raw film toned as the previews are. LuxCore's float buffers are
bottom-up, so rows are flipped before anything is toned or saved.

A Spherical job's final image is denoised with its left and right edges wrapped (AC-16-2): LuxCore's pipeline cannot, and
treats the edges as an image's, which leaves them 3.8 times as far apart as neighbouring columns (the spike, 1024 x 512).
`wrapped_denoise` adds the film's edges on both sides of a padded film (`Film.AddFilm`, `render.panoramaDenoisePad_px`
columns each), runs the LINEAR pipeline on it and crops it back: final.npz and final.png hold that. final.exr stays
LuxCore's own, unwrapped, denoise (`UpdateOutputFloat` refuses RGB_IMAGEPIPELINE, so the EXR cannot hold the crop), saved
first; so for a panorama final.npz is not the pixels of final.exr.

Every job writes final.npz (linear_image.LinearImage): the pixels of final.exr, top row first, with the package's
tonemap, except for a denoised Spherical job (above), whose final.npz is the wrapped denoise and final.exr LuxCore's own.
Without denoising they are the film's RGB output; with it, the LINEAR pipeline's output that final.exr was saved from,
read back without running OIDN again (a Spherical job's, wrapped, instead). final.png is final.npz through tone.display,
byte for byte. A job stopped before it rendered writes zeros (and a black final.png, toned the same way).

Exposure: a job starts from its package's imagePipeline.exposure_EV, unless set_exposure() came first; set_exposure()
(the protocol's `tone` for the running job) changes it for the next preview and for the final image. Each `frame` says
which exposure its preview has, and `done.exposure` which one final.png has: a value set after final.png was toned is
not in it, and the client re-tones. `retone` tones a finished job's final.npz again into its final.png, without
LuxCore, for any job folder.

The sky by day (AC-12-3): a job whose scene draws the sky picture by day (SceneStats.sky_picture) reads four sky layers
for every preview and the final image (sky_layers.read_sky_layers): the sky's coverage of each pixel, the picture's own
colour along each pixel's ray (sky_view, computed once per job: the camera is fixed) with the glass's hue, the sky's
share of the radiance and the glass's transmission, which tone.display puts back as it puts back the unlit materials.
The room's light is not touched. Below the horizon (Plan 6) every one of those images (the ones with sky layers) also carries
the picture's twilight factor, `sky_paint_factor` = t(e) of the package's sun direction (sky_factors.paint_factor; 1 above the
horizon): tone.display dims the painted sky by it, and final.npz records it for `retone`. A scene that also has a lamp's
glowing glass (SceneStats.sky_behind_glass, BL-001) reads three more outputs (sky_layers.behind_glass_film_outputs): the sky
is painted behind that glass as behind a window's, and every image carries the glow, `sky_glow`, which tone.display adds
back on top; final.npz records it for `retone`. When denoising, the denoised and the raw radiance less the glow are what the
sky's radiance is rebased on (rebase_on_denoised).
Every image with sky layers also carries the glass's reflection R, `sky_reflection` (Plan 9, MT7): the raw film less the
sky's radiance where the sky covers the pixel fully (sky_layers.sky_reflection, before the rebase; smoothed by
sky_layers.smooth_reflection, the image guiding it), which tone.display adds
back over the painted sky; final.npz records it for `retone`.
The sky is painted along the job's own lens (sky_colour.camera_rays; BL-008, AC-16-1, AC-16-2): a Spherical job's rays are the
environment camera's, and a thin lens (Depth of field) widens the rim settings by its blur at infinity (SkyView.rim_px: the
sun's margin, the settle reach and the rebase's radius). A job whose lens the sky code does not map
(sky_colour.MAPPED_LENSES) gets no sky view, no sky outputs and `SKY_LENS_NOTE`: its windows show the rendered sky.

Halts: the sample halt is LuxCore's (batch.haltspp); the time halt is the engine's, counted from the moment Start()
returns (ruling R-T7d). LuxCore's batch.halttime counts from the start of Start(), which on a cold GPU kernel cache
compiles for about 2 minutes: a first Draft render (30 s) ended with 0 samples and a black image. A package with the
sun off takes `render.nightSampleFactor` times the preset's samples and time (night_halts; 1 is off).
"""
import errno
import json
import math
import os
import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path
from typing import NamedTuple, TextIO

import numpy as np
import pyluxcore
from PIL import Image, PngImagePlugin

from sunroom_render import (devices, driver_record, kernel_cache, lenses, mirror_view, sky_colour, sky_factors, tone,
                            vram_check, white_point)
from sunroom_render.config import Config
from sunroom_render.contract import BAD_SCENE, ContractError, RawPackage, parse_package, read_package
from sunroom_render.devices import Probe
from sunroom_render.linear_image import LinearImage
from sunroom_render.materials import GLASS_IDS, UNLIT_GAIN, UNLIT_ID, WINDOW_GLASS_ID
from sunroom_render.scene_cache import SceneCache, scene_fingerprint
from sunroom_render.scene_loader import (GLOW_GROUP, LIGHT_GROUPS, SKY_MARKER2_GROUP, SKY_MARKER_GROUP, LoadStopped,
                                         SceneStats, apply_camera, build_scene)
from sunroom_render.sky_layers import (SkyLayers, SkyView, behind_glass_film_outputs, read_sky_layers, rebase_on_denoised,
                                      sky_film_outputs, sky_reflection, sky_view, smooth_reflection)
from sunroom_render.vram_check import NOTHING_SHRUNK, MemoryModel, PackageScan, TexturePlan

DEVICES = ("auto", "gpu", "cpu")
WHITE_POINT_NOTE = "white balance off: nothing in view to measure the light on"  # once, in `done.notes`
# a day scene with a sky picture whose lens the sky code does not map (sky_colour.MAPPED_LENSES; BL-008): once, in `done.notes`
SKY_LENS_NOTE = "sky: the {lens} lens has no sky layers; the windows show the rendered sky"
PREVIEW, LINEAR = 0, 1  # image pipeline indices (module docstring: why the preview is 0); LINEAR only when denoising
STOPPED_NOTE = "stopped: not denoised"  # ruling R17
# a Spherical job whose wrapped denoise failed keeps LuxCore's own denoised image (AC-16-2): once, in `done.notes`
PANORAMA_WRAP_NOTE = "panorama edges not wrapped: {reason}"
_WRAP_REASON_CHARS = 120  # the exception's type and message in PANORAMA_WRAP_NOTE, cut to this
_WRAP_SESSION_TIMEOUT_S = 5.0  # the stub session's one sample takes milliseconds: a few seconds is a failure
_POLL_S = 0.1  # render loop period: the halts are checked only when polled, and stop() is noticed within it
_VRAM_SAMPLE_S = 0.5
# Test switches (docs/protocol-v1.md section 9), read from the environment by every GPU job; no user sets them.
NO_VRAM_CHECK_ENV = "SUNROOM_TEST_NO_VRAM_CHECK"  # "1": the check refuses nothing and plans nothing (BL-027's test)
VRAM_IN_USE_ENV = "SUNROOM_TEST_VRAM_IN_USE_MB"  # whole MiB added to the in-use reading, taken from the free one
DRIVER_TOO_OLD_ENV = "SUNROOM_TEST_DRIVER_TOO_OLD"  # "1": a GPU job's start and `prewarm` fail as on an old driver


@dataclass
class RenderRequest:
    package: Path  # the SH3D_render JSON; its folder is the job folder, where every output goes
    device: str | None = None  # one of DEVICES; None: the JSON's quality.device (ruling R19)
    preset: str | None = None  # a tunables preset; overrides the JSON's halts and path depth
    denoise: bool | None = None  # None: the JSON's quality.denoise (ruling R19)
    measure: bool = False  # also write measure.npz, the raw light layers, beside final.npz (tools only; CLI --measure)
    seed: int | None = None  # LuxCore's renderengine.seed, 0 <= seed < 2**32; None: LuxCore's own (tools only; CLI --seed)
    # the lights of each kind in a light group of their own, and the film's RADIANCE_GROUP output of each in measure.npz as
    # `group_<kind>` (tools only; CLI --light-groups, which needs --measure; BL-115). The scene cache does not key on it: the
    # CLI builds one scene in one process
    light_groups: bool = False
    # what lights a day home whose sky is a picture: "picture" (the contract's) or "physical", LuxCore's sun and sky2 behind
    # the picture's marker (`scene_loader.SKY_LIGHTS`; tools only; CLI --sky-light, BL-165). The scene cache does not key on
    # it either: the CLI builds one scene in one process
    sky_light: str = "picture"


class JobError(Exception):
    """Ends a job with a protocol `error`; `code` is the protocol error code, `fields` the error's extra fields (those
    of `too-large` and `out-of-memory`, protocol section 3.5)."""

    def __init__(self, code: str, message: str, fields: dict | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.fields = dict(fields or {})


# What says in a message that the GPU ran out of memory, never a bare "out of memory": a file path can hold that. The
# CUDA and OpenCL error names, as LuxCore 2.10.1 puts them in its exceptions and log lines (BL-051; out_of_memory_kind)
GPU_OUT_OF_MEMORY = (re.compile("CUDA_ERROR_OUT_OF_MEMORY"), re.compile("CL_MEM_OBJECT_ALLOCATION_FAILURE"),
                     re.compile("CL_OUT_OF_RESOURCES"))
HOST_OUT_OF_MEMORY = ("std::bad_alloc", "OPTIX_ERROR_HOST_OUT_OF_MEMORY")  # the same for the host's, in a message


def out_of_memory_kind(error: BaseException) -> str | None:
    """Whose memory ran out, as `error.memory` says it (protocol section 4): "host", "gpu", or None for an error that
    is not about memory.

    "host": a `MemoryError`, an `OSError` with `ENOMEM`, or a message holding C++'s `std::bad_alloc` or
    `OPTIX_ERROR_HOST_OUT_OF_MEMORY` (an `OptixResult` of the OptiX SDK; OptiX names it at run time, it is not among the
    names `strings` finds in LuxCore). "gpu": a message
    matching GPU_OUT_OF_MEMORY:
    - `CUDA_ERROR_OUT_OF_MEMORY`: not in LuxCore's binary; the driver names it (`cuGetErrorName`) inside LuxCore's
      "CUDA driver API error <name> (code: ...)";
    - `CL_MEM_OBJECT_ALLOCATION_FAILURE`, `CL_OUT_OF_RESOURCES`: in LuxCore's table of OpenCL error names, found by
      `strings` on the installed `pyluxcore.pyd` (and on the Linux `pyluxcore*.so`).
    `strings` found no out-of-GPU-memory sentence of LuxCore's own in either. Left out on purpose: "Out of memory"
    beside "CUDA NVRTC error" (the kernel compiler, which runs on the host, and a bare wording), and "buffer is too big
    for ... device", a warning after which LuxCore goes on."""
    if isinstance(error, MemoryError) or (isinstance(error, OSError) and error.errno == errno.ENOMEM):
        return "host"
    return _memory_named_in(str(error))


def _memory_named_in(text: str) -> str | None:
    """out_of_memory_kind of a message alone: an exception's, or a LuxCore log line."""
    if any(pattern.search(text) for pattern in GPU_OUT_OF_MEMORY):
        return "gpu"
    return "host" if any(name in text for name in HOST_OUT_OF_MEMORY) else None


# the error code of a driver older than the kernels need, and the CUDA and OptiX names that say so (BL-232)
DRIVER_TOO_OLD = "driver-too-old"
DRIVER_TOO_OLD_ERRORS = ("CUDA_ERROR_UNSUPPORTED_PTX_VERSION", "OPTIX_ERROR_UNSUPPORTED_ABI_VERSION")


def driver_too_old(error: BaseException) -> bool:
    """Whether the exception's text says the NVIDIA driver is too old for this renderer (protocol section 4)."""
    return any(name in str(error) for name in DRIVER_TOO_OLD_ERRORS)


def fail_if_driver_test() -> None:
    """DRIVER_TOO_OLD_ENV (a test switch, protocol section 9): raises what an old driver makes LuxCore raise."""
    if os.environ.get(DRIVER_TOO_OLD_ENV) == "1":
        raise RuntimeError(f"{DRIVER_TOO_OLD_ENV}: {DRIVER_TOO_OLD_ERRORS[0]}")


def error_code(error: BaseException, default: str) -> str:
    """`driver-too-old` for an old driver (driver_too_old), `out-of-memory` for an error that is about memory
    (out_of_memory_kind), else `default`."""
    if driver_too_old(error):
        return DRIVER_TOO_OLD
    return "out-of-memory" if out_of_memory_kind(error) else default


def _memory_fields(error: BaseException) -> dict:
    """The fields an `out-of-memory` error adds (`memory`); none for any other error."""
    kind = out_of_memory_kind(error)
    return {"memory": kind} if kind else {}


def _job_error(error: BaseException, default: str, message: str) -> JobError:
    """The JobError of a caught exception: `default`'s code, or `out-of-memory` with whose memory it was."""
    return JobError(error_code(error, default), message, _memory_fields(error))


@dataclass(frozen=True)
class _Fit:
    """What the memory check made of a job (RenderJob._fit)."""
    plan: TexturePlan  # the textures halved in the renderer's copy; NOTHING_SHRUNK for a CPU job and with the check off
    scan: PackageScan
    stop_within_s: float  # the first status's `stopWithin_s`
    checked: bool = False  # a GPU job the check ran on, so renderer.log gets the predicted against the measured memory
    predicted_mb: float | None = None  # the model's prediction for the plan; None with the check off
    in_use_mb: int | None = None  # nvidia-smi's in-use reading at the check, the test switch left out; None: no answer


@dataclass(frozen=True)
class _Halts:
    samples: int | None  # samples per pixel (LuxCore's halt)
    time_s: float | None  # seconds of rendering after Start() returned (the engine's halt, R-T7d)
    depth: int  # maximum path depth


class _Made(NamedTuple):
    """How a preview began (R38's `preview N:` line): when the poll that asked for it began and how long it took, the
    film copy's time and how many outputs it read."""
    polled: float
    poll_s: float
    copy_s: float
    outputs: int


_BETWEEN_CALLS = "the render loop's own steps"  # R38: what the loop does between LuxCore calls, for the `stop:` line


def _previews_line(frames: list[tuple[float | None, float]], polls: list) -> str:
    """renderer.log's `previews:` line when rendering ends (R38). `frames` holds each frame's gap after the one before
    (None for the first) and its making time from the poll that asked for it; `polls` the count, total and longest
    seconds of the polls. The line: the frames, the gaps' range and the frame the largest came after, the making times'
    range, and the polls' count, mean and longest."""
    count, total, longest = polls
    polled = f"{count} polls, {total / count:.3f} s on average, longest {longest:.3f} s" if count else "no polls"
    if not frames:
        return f"previews: none; {polled}"
    made = [cost for _, cost in frames]
    making = f"made in {made[0]:.3f} s" if len(made) == 1 else f"made in {min(made):.3f} to {max(made):.3f} s"
    gaps = [(gap, seq) for seq, (gap, _) in enumerate(frames, start=1) if gap is not None]
    if not gaps:
        return f"previews: 1 frame, {making}; {polled}"
    largest, at = max(gaps)
    return (f"previews: {len(frames)} frames, gaps {min(gaps)[0]:.3f} to {largest:.3f} s (largest after frame "
            f"{at - 1}), {making}; {polled}")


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
    """Peak VRAM in use (whole GPU, MiB) while a GPU job runs, from nvidia-smi on a sampling thread. Only that thread
    waits on nvidia-smi: `stop()` asks for its last sample without waiting for it, and `finish()` waits for that sample
    only while nvidia-smi answers (ruling R24), so a nvidia-smi that does not answer never holds up `stopping`,
    `finishing` or `done`."""

    def __init__(self, answering: bool = True):
        """`answering`: nvidia-smi answered the job's reading before this one (the memory check's)."""
        self.peak: int | None = None
        self._answered = answering  # the latest finished reading had an answer; before the first, the check's did
        self._last = threading.Event()  # the last sample is asked for
        self._ended = threading.Event()  # the sampler took it and ended
        threading.Thread(target=self._sample, name="vram-peak", daemon=True).start()

    def _sample(self) -> None:
        try:
            while True:
                self._add(devices.vram_used_mb())
                if self._last.is_set():  # asked for before or during this reading: it was the last
                    return
                self._last.wait(_VRAM_SAMPLE_S)  # cut short when the last sample is asked for
        finally:
            self._ended.set()

    def _add(self, used: int | None) -> None:
        self._answered = used is not None
        if used is not None:
            self.peak = used if self.peak is None else max(self.peak, used)

    def stop(self) -> None:
        """Asks for the last sample, taken now, while the session still holds its memory (a short job can end between
        two samples): the reading in progress, or one more. Does not wait for it."""
        self._last.set()

    def finish(self) -> int | None:
        """The peak, the last sample included (stop() asks for it; finish() does when stop() did not). Waits for that
        sample only while nvidia-smi answers, and then for one nvidia-smi call at most, which its own timeout bounds
        (`client.nvidiaSmiTimeout_s`, should nvidia-smi stop answering at that very call); not at all when the latest
        reading went unanswered (no nvidia-smi, or a hung one: the peak so far, perhaps None)."""
        self.stop()
        if self._answered:
            self._ended.wait()
        return self.peak


class _Read(NamedTuple):
    """One film output a FilmCopy holds, read as the readers read it: its type, its index (a RADIANCE_GROUP's group id,
    the PREVIEW pipeline's for RGB_IMAGEPIPELINE, else 0), its channels (3, or 1 for a (height, width) image) and whether
    it is a UINT image (GetOutputUInt)."""
    kind: object
    index: int = 0
    channels: int = 3
    uint: bool = False


class FilmCopy:
    """Copies of a film's outputs, read while its session runs or is halted, so that the images can be made from them
    elsewhere or later: a preview on the preview worker, which never touches LuxCore (ruling R10), and a stopped job's
    images after its session is closed and its GPU memory given back (D3's order B). Answers GetWidth(), GetHeight(),
    GetOutputFloat(kind, array, index=0, execute=True) and GetOutputUInt(kind, array, index=0) as a pyluxcore.Film does,
    bottom row first as LuxCore has them, for the outputs it holds, so read_light_layers, read_unlit_layers and
    read_sky_layers take it unchanged; an output it does not hold raises KeyError (RenderJob._film_reads lists what each
    copy holds). `execute` is accepted and ignored: each output was read as the readers read it. release() lets go of the
    outputs once the readers have them (each reader copies what it reads), so the copy does not stay in memory beside the
    readers' arrays and the tone's: at 33.9 MP a preview's copy is up to about 4.9 GB (13 outputs)."""

    def __init__(self, width: int, height: int, outputs: dict[tuple, np.ndarray]):
        self._width, self._height, self._outputs = width, height, outputs
        self._released = False

    @classmethod
    def of(cls, film, reads: list[_Read], should_stop: Callable[[], bool] | None = None) -> "FilmCopy | None":
        """The copy of `film`'s outputs `reads`, each read once. `should_stop` is asked before each read: None (no
        copy) when it answers True, so a stop is never kept waiting for more than one read."""
        width, height = film.GetWidth(), film.GetHeight()
        outputs: dict[tuple, np.ndarray] = {}
        for read in reads:
            if should_stop is not None and should_stop():
                return None
            shape = (height, width) + ((read.channels,) if read.channels > 1 else ())
            array = np.empty(shape, dtype=np.uint32 if read.uint else np.float32)
            if read.uint:
                film.GetOutputUInt(read.kind, array, read.index)
            else:
                film.GetOutputFloat(read.kind, array, read.index)
            outputs[(read.kind, read.index)] = array
        return cls(width, height, outputs)

    def GetWidth(self) -> int:  # noqa: N802 (pyluxcore.Film's names)
        return self._width

    def GetHeight(self) -> int:  # noqa: N802
        return self._height

    def GetOutputFloat(self, kind, array: np.ndarray, index: int = 0, execute: bool = True) -> None:  # noqa: N802
        array[...] = self._output(kind, index)

    def GetOutputUInt(self, kind, array: np.ndarray, index: int = 0) -> None:  # noqa: N802
        array[...] = self._output(kind, index)

    @property
    def nbytes(self) -> int:
        """The bytes of the outputs it holds: 0 once released."""
        return sum(output.nbytes for output in self._outputs.values())

    def release(self) -> None:
        """Lets go of every output; a read after it raises KeyError. Twice is harmless."""
        self._outputs, self._released = {}, True

    def _output(self, kind, index: int) -> np.ndarray:
        try:
            return self._outputs[(kind, index)]
        except KeyError:
            if self._released:
                raise KeyError(f"the film copy was released: {kind} output {index} is gone") from None
            raise KeyError(f"the film copy has no {kind} output {index}") from None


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
        self._out_of_memory: tuple[str, str] | None = None  # (a LuxCore log line reporting it, whose memory); LuxCore threads
        self._started = time.monotonic()
        self._exposure_lock = threading.Lock()
        self._exposure_ev: float | None = None  # None until the package is read or set_exposure() is called
        self._lens = lenses.PINHOLE  # the lens the job draws (lenses.rendered_lens), once the package is read
        self._unlit = False  # the scene has unlit materials: previews and the final image carry their layers
        self._daylight = False  # the scene's sun is on (SceneStats.sun): the meter counts the sky's bounce (AC-31-5)
        self._sky_picture: bytes | None = None  # the scene draws this sky picture by day: the images carry the sky layers
        self._sky: SkyView | None = None  # the picture along the job's camera rays, once rendering starts
        # the scene has a lamp's glowing glass before the sky picture (SceneStats.sky_behind_glass): the film reads the
        # stop-glass outputs and the images carry the glow (BL-001)
        self._sky_behind_glass = False
        # the scene draws glass (SceneStats.glass): the film reads the glass layer, which the white point leaves out (BL-157)
        self._glass = False
        # the scene draws a door's or window's glass (SceneStats.window_glass): the images carry the window layer, read
        # from the glass layer's own output (no output of its own; Plan 9 spec section 3.2)
        self._window_glass = False
        # the scene draws a mirror (SceneStats.mirror), and the window glass seen in it by day (mirror_view.window_layer, a
        # (height, width) 0/1 layer, MT8): the window layer of every image adds it. None: no such pass ran
        self._mirror = False
        self._mirror_window: np.ndarray | None = None
        # t(e) of the package's sun, once the sky view is made (None: no sky layers): every image with sky layers, the
        # previews and the final one, carries it, so the windows do not jump when the final image arrives (AC-12-3, Plan 6)
        self._sky_paint_factor: float | None = None
        # The preview worker (ruling R10, _render): one preview at a time. The lock is held while preview.png is replaced
        # and its frame sent, and while the loop marks rendering over, so no frame follows `stopping` or `finishing`.
        # The worker writes the frame count, the last frame's time and the costliest frame's time; the loop reads them
        # only while no worker runs.
        self._preview_lock = threading.Lock()
        self._rendering_over = threading.Event()
        self._preview_thread: threading.Thread | None = None
        self._preview_error: Exception | None = None  # the worker's, raised by the render loop
        self._seq = 0  # frames sent
        self._announced: float | None = None  # when the last frame was sent
        self._cost = 0.0  # longest time from the start of a poll to its frame, so far
        # previews dropped for want of host memory (_drop_preview), and the earliest time the next may start
        self._dropped = 0
        self._retry_at = -math.inf
        # Where the job's time goes (R38; module docstring): what the render loop is doing and since when (the `stop:`
        # line says what a stop waited for), when stop() came and what the loop was doing then, the polls (count, total
        # and longest seconds), and each frame's gap after the one before it (None for the first) and its making time,
        # from the poll that asked for it. The worker appends the frames; the loop reads them once rendering is over.
        self._doing: tuple[str, float] = ("loading", self._started)
        self._stop_seen: tuple[float, str, float] | None = None
        self._polls = [0, 0.0, 0.0]
        self._frames: list[tuple[float | None, float]] = []
        self._driver_to_record: str | None = None  # a GPU job's driver, recorded once its first sample is in (BL-234)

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
        """Thread-safe. Seen after the package is fingerprinted, after it is checked, after it is parsed, between
        textures and between primitives while the scene is built, before the session is created, before it is started
        and within _POLL_S while rendering (plus the LuxCore call in progress: one output read when the loop is copying a
        preview's, or one poll; a preview's tone and PNG write run on the preview worker, which abandons the preview, and
        the loop does not poll meanwhile); a stop that comes first (even before run())
        ends the job with black images and no session. A stop that ends rendering sends `stopping`; one that comes once
        the job has reached its halt (`finishing`) changes nothing. After run() returned it does nothing. Not
        interruptible, so a stop is seen only when they end: reading and hashing the package, scanning it for the memory
        check, `parse_package`, LuxCore's Parse of the scene, Start() (warm: 0.6 to 2.4 s measured on the golden homes;
        a cold GPU kernel cache compiles for minutes) and denoising. Nor can it be taken while a LuxCore call runs:
        pyluxcore holds the GIL through a poll, a film read and most of Start(), so the caller's thread runs this only once
        it ends, or after the next one (R38). The first call
        notes when it came and what the render loop was doing, for renderer.log's `stop:` line."""
        if self._stop_seen is None:
            doing, since = self._doing
            self._stop_seen = (time.monotonic(), doing, since)
        self._stop.set()

    def run(self) -> dict:
        """Blocks until the job ends; returns its `done` or `error` dict. Never raises for a failed job."""
        self._started = time.monotonic()
        self._doing = ("loading", self._started)
        try:
            return self._run()
        except JobError as error:
            return self._failed(error.code, error.message, error.fields)
        except Exception as error:
            return self._failed(error_code(error, "internal"), f"{type(error).__name__}: {error}",
                                _memory_fields(error))

    def _failed(self, code: str, message: str, fields: dict) -> dict:
        """The job's `error` dict; `driver-too-old` also says which driver the probe saw, or None."""
        if code == DRIVER_TOO_OLD:
            fields = {**fields, "driver": self._probe.driver}
        return _error(code, message, **fields)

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
        self._lens = lenses.rendered_lens(render["camera"])
        notes += lenses.lens_notes(render)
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
            if self._config.overrides:  # `render --tunables`: a log that says which settings were not the file's (BL-135)
                self._log(log, "tunables overrides: " + json.dumps(self._config.overrides, sort_keys=True))
            self._log(log, f"kernel cache: {kernel_cache.current().folder}")  # for a support file (P3-4 §5.4)
            if self.req.seed is not None:
                self._log(log, f"seed: {self.req.seed}")
            if self.req.light_groups:
                self._log(log, "light groups: on")
            if self.req.sky_light != "picture":
                self._log(log, f"sky light: {self.req.sky_light}")
            lux = _Lux()
            vram = vram_peak = first_sample_s = fit = stats = reduced = None
            samples, start_s, render_s, denoise_s = 0, 0.0, 0.0, 0.0
            reused = started = False
            try:
                if not self._stop.is_set():
                    fingerprint = self._fingerprint(raw)
                    if not self._stop.is_set():  # a stop while the package was read and fingerprinted changes nothing
                        fit = self._fit(raw, json_path, gpu, denoise, width, height, log)  # may end it: too-large
                        stats, reused = self._load_scene(raw, lux, fingerprint, fit.plan, fit.stop_within_s)
                if stats is not None:  # None: a stop ended the job before the build or during it
                    reduced = fit.plan.reduced(fit.scan)
                    notes = list(stats.notes) + notes
                    self._unlit = stats.unlit  # of the scene, kept scene or not: it is what the film outputs follow
                    self._daylight = stats.sun
                    self._sky_picture = stats.sky_picture
                    self._sky_behind_glass = stats.sky_behind_glass  # as `unlit`: what the film outputs follow
                    self._glass = stats.glass  # as `unlit`
                    self._window_glass = stats.window_glass  # as `unlit`
                    self._mirror = stats.mirror  # as `unlit`
                    lens = self._lens
                    if self._sky_picture is not None and lens not in sky_colour.MAPPED_LENSES:
                        # the sky code cannot work out this lens's rays: no sky view, no sky outputs (BL-008)
                        self._sky_picture, self._sky_behind_glass = None, False
                        notes.append(SKY_LENS_NOTE.format(lens=lens))
                    for line in stats.log_notes:  # notes the dialog does not show (renderer 0.11.1)
                        self._log(log, f"note: {line}")
                    self._log(log, f"lamps: {stats.lamp_covers} glowing covers, {stats.lamp_bulbs} bulbs, "
                                   f"{stats.point_lights} sphere lights")  # AC-11-4: what the lamps came to
                raw = None  # its bytes are not needed any more: the geometry lives in LuxCore
                load_s = time.monotonic() - self._started
                preparing = False  # kernels to compile: `rendering` then waits for the first finished pass
                if self._sky_picture is not None and not self._stop.is_set():
                    # Once per job, for every preview and the final image (0.2 s at 1024 x 768, about 3 s at 4096 x 3072):
                    # before the session and the last stop check, so a stop meanwhile ends the job unrendered (T3 M2)
                    self._sky = sky_view(self._sky_picture, render, self._config.tunables)
                    self._sky_paint_factor = sky_factors.paint_factor(
                        sky_factors.sun_elevation_deg(render["environment"]["sun"]), self._config.tunables)
                if (tonemap == "auto" and self._daylight and self._window_glass and self._mirror
                        and not self._stop.is_set()):
                    self._mirror_window = self._mirror_view(lux, width, height, halts.depth, folder, log)
                if not self._stop.is_set():
                    settings = self._settings(folder, width, height, halts, gpu, denoise, self._unlit, sun,
                                              self._sky_picture is not None, self._sky_behind_glass, glass=self._glass)
                    lux.config = pyluxcore.RenderConfig(settings, lux.scene)
                    if gpu:
                        # after a driver update LuxCore's cache is there but NVIDIA's are empty (BL-234)
                        preparing = (not lux.config.HasCachedKernels()
                                     or driver_record.stale(driver_record.path(), self._probe.driver))
                        if preparing:
                            self._status("preparing-gpu")
                        vram = _VramPeak(answering=fit.in_use_mb is not None)  # the check's reading answered (R24)
                    lux.session = pyluxcore.RenderSession(lux.config)
                # Last check before Start(), which on a cold kernel cache compiles for minutes and cannot be stopped
                stopped = self._stop.is_set()
                if stopped:
                    png, exr, exposure = self._write_blank(folder, width, height, tonemap)
                else:
                    began = time.monotonic()
                    self._doing = ("Start()", began)
                    if gpu:
                        fail_if_driver_test()
                        self._driver_to_record = self._probe.driver
                    lux.session.Start()
                    started = True
                    rendering_since = time.monotonic()  # the time halt's and `progress`'s clock (R-T7d)
                    self._doing = (_BETWEEN_CALLS, rendering_since)
                    start_s = rendering_since - began
                    if not preparing:
                        self._status("rendering")
                    first_sample_s, stopped, samples = self._render(lux.session, halts, preparing,
                                                                    folder / "preview.png", tonemap, began,
                                                                    rendering_since, log)
                    if vram:
                        vram.stop()  # its last sample now, while the session holds its memory; not waited for (R24)
                    if not stopped:
                        self._status("finishing")  # BL-028: a stop from now on changes nothing
                        samples = _poll(lux.session)[0]
                    # a stopped job keeps the loop's last count and halts at once: a poll (UpdateStats) took 0.59 to
                    # 0.72 s at 27 to 34 MP (D4's stop -> Stop() marks), which `stopping` no longer waits for (ruling
                    # R34); a poll after Stop() would give the last poll's count too (checked on LuxCore's CPU engine)
                    render_s = time.monotonic() - began
                    seen = time.monotonic()
                    self._doing = ("Stop()", seen)
                    lux.session.Stop()
                    halted = time.monotonic()
                    if stopped:
                        self._status("stopping")  # AC-07-1: the session has halted
                        self._timing(log, partial(self._stop_line, seen, halted, time.monotonic()))
                        # D3's order B: Stop() alone keeps about 285 MiB of GPU memory until the session is closed, so
                        # the outputs are copied and final.exr saved first, then the session is closed, then the copy
                        # is written (the layers, the tone, final.npz and final.png: the slow part)
                        copying = time.monotonic()
                        film = self._copy_film(lux.session, folder, tonemap)
                        copied = time.monotonic()
                        lux.close()
                        closed = time.monotonic()
                        png, exr, denoise_s, exposure = self._write_final(film, folder, samples, True, denoise, notes,
                                                                          tonemap)
                        wrote = time.monotonic()
                        self._timing(log, lambda: f"stop: copy and final.exr {copied - copying:.3f} s, session "
                                                  f"closed {closed - copied:.3f} s, images {wrote - closed:.3f} s")
                    else:
                        self._timing(log, lambda: f"halt: seen at {self._at(seen)} s; Stop() {halted - seen:.3f} s")
                        png, exr, denoise_s, exposure = self._write_final(lux.session.GetFilm(), folder, samples, False,
                                                                          denoise, notes, tonemap)
                if stopped:
                    notes.append(STOPPED_NOTE)
                vram_peak = vram.finish() if vram else None
            finally:
                if vram:
                    vram.stop()
                    if started and fit is not None and fit.checked:  # every GPU job that rendered (design 5.2)
                        self._log(log, _vram_measured(fit, vram.peak))
                try:
                    lux.close()
                finally:  # a close that raises still waits for the preview worker
                    self._end_preview(log)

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
            "texturesReduced": reduced,
        }

    def _fingerprint(self, raw: RawPackage) -> str:
        """The scene's fingerprint (scene_cache.scene_fingerprint)."""
        try:
            return scene_fingerprint(raw)
        except Exception as error:
            # R8, as for parse_package: the hash matched, so whatever breaks on the `.glb` is damage in the package;
            # running out of memory on a huge one is told apart
            raise _job_error(error, BAD_SCENE, f"{raw.render['gltf']['uri']} cannot be read: "
                                              f"{type(error).__name__}: {error}") from error

    def _fit(self, raw: RawPackage, json_path: Path, gpu: tuple[str, str] | None, denoise: bool, width: int,
             height: int, log: TextIO) -> _Fit:
        """The package's scan, and for a GPU job its check against the GPU's memory (`_check_memory`), which may end the
        job with `too-large`; then `stopWithin_s` of the package's MiB (its JSON and `.glb`), the image's megapixels and
        the texture bytes the job parses: as planned for a GPU job, whole for a CPU job (ruling R21). Runs before any
        status, so a refused job has built and dropped nothing."""
        tunables = self._config.tunables
        model = MemoryModel.of(tunables)
        try:
            scan = vram_check.scan_package(raw, denoise, model.texture_bytes_per_texel)
        except Exception as error:  # R8, as for the fingerprint: a `.glb` whose hash matched but cannot be read
            raise _job_error(error, BAD_SCENE, f"{raw.render['gltf']['uri']} cannot be read: "
                                              f"{type(error).__name__}: {error}") from error
        fit = self._check_memory(model, scan, width, height, log) if gpu else _Fit(NOTHING_SHRUNK, scan, 0.0)
        texture_bytes = sum(texture.bytes_at(fit.plan.halved(texture.index)) for texture in scan.textures)
        package_mb = (json_path.stat().st_size + len(raw.glb)) / vram_check.MIB
        stop_within = vram_check.stop_within_s(tunables, package_mb, width, height, texture_bytes + scan.sky_bytes)
        return replace(fit, stop_within_s=stop_within)

    def _check_memory(self, model: MemoryModel, scan: PackageScan, width: int, height: int, log: TextIO) -> _Fit:
        """A GPU job against the GPU's memory free now (vram_check.check: the GPU's total from the probe, nvidia-smi's
        in-use and free readings, the renderer's own share). Logs the figures; raises JobError `too-large` with them
        when the job cannot fit with every texture at its floor, else returns its plan (`stop_within_s` 0: `_fit` sets
        it). `SUNROOM_TEST_VRAM_IN_USE_MB` adds to the in-use reading (to the assumed one when nvidia-smi says nothing)
        and takes from the free one; `SUNROOM_TEST_NO_VRAM_CHECK=1` logs the figures, plans nothing, refuses nothing."""
        total = next(device.vram_mb for device in self._probe.devices if device.type == devices.CUDA_GPU)
        in_use, free = devices.vram_used_free_mb()  # one nvidia-smi call: a hung one costs one timeout (protocol 6)
        used, extra = in_use, _test_in_use_mb()
        if extra:
            used = (min(model.assumed_in_use_mb, total) if used is None else used) + extra  # check()'s own fallback
            free = None if free is None else max(0, free - extra)
        check = vram_check.check(model, scan, width, height, total, used, self._probe.vram_own_mb, free)
        figures = (f"vram: need {_mb(check.need_mb)} MB ({_mb(check.predicted_mb)} MB predicted + reserve), "
                   f"free {_mb(check.free_mb)} MB, others {_mb(check.others_mb)} MB")
        if os.environ.get(NO_VRAM_CHECK_ENV) == "1":
            self._log(log, f"{figures}; check off ({NO_VRAM_CHECK_ENV}=1): nothing shrunk, nothing refused")
            return _Fit(NOTHING_SHRUNK, scan, 0.0, checked=True, in_use_mb=in_use)
        if check.refused:
            fits = None if check.fits is None else {"width": check.fits[0], "height": check.fits[1]}
            room = "no image size would fit" if fits is None else f"{fits['width']} x {fits['height']} would fit"
            self._log(log, f"{figures}, too large: {room}")
            need_mb, free_mb, others_mb = _mb(check.need_mb), _mb(check.free_mb), _mb(check.others_mb)
            raise JobError("too-large", f"the job needs {need_mb} MB of GPU memory and {free_mb} MB is free "
                                        f"({others_mb} MB in use by other programs): {room}",
                           {"needMB": need_mb, "freeMB": free_mb, "othersMB": others_mb, "fits": fits,
                            "part": "home" if fits is None else "image"})
        self._log(log, f"{figures}, {len(check.plan.halvings)} of {len(scan.textures)} textures shrunk")
        return _Fit(check.plan, scan, 0.0, checked=True, predicted_mb=check.predicted_mb, in_use_mb=in_use)

    def _load_scene(self, raw: RawPackage, lux: _Lux, fingerprint: str, plan: TexturePlan,
                    stop_within_s: float) -> tuple[SceneStats | None, bool]:
        """Puts the job's scene in `lux.scene`. Returns (its stats, whether the kept scene was reused); the stats are
        None when a stop ended the job before the build began or during it.

        When the kept scene has the job's fingerprint and an equal texture plan it serves, shown from this package's
        camera (status `reusing`). Otherwise the cache is emptied first, so the old home is gone before the new one is
        built and host memory never holds two (status `loading`); the new scene is built with `plan` and kept once it is
        built, so a stop or a failure while parsing or building leaves the cache empty (a stop that comes during
        LuxCore's Parse, which cannot be interrupted, keeps the complete scene). A stop that came while the package was
        read, fingerprinted and checked leaves the cache as it is and sends no status. The status carries
        `stopWithin_s`."""
        if self._stop.is_set():
            return None, False
        kept = self._cache.get(fingerprint, plan)
        if kept is not None:
            lux.scene, stats = kept
            try:
                apply_camera(lux.scene, raw.render)
            except Exception as error:  # what LuxCore rejects in the package's camera, as when the scene is built
                raise _job_error(error, BAD_SCENE, f"{type(error).__name__}: {error}") from error
            self._status("reusing", stopWithin_s=_round(stop_within_s))
            return stats, True
        self._cache.clear()
        self._status("loading", stopWithin_s=_round(stop_within_s))
        try:
            pkg = parse_package(raw)
            if self._stop.is_set():  # parse_package cannot be interrupted: a stop that came meanwhile is seen here
                raise LoadStopped
            lux.scene, stats = build_scene(pkg, raw.folder, self._config, should_stop=self._stop.is_set,
                                           light_groups=self.req.light_groups, sky_light=self.req.sky_light,
                                           texture_plan=plan)
        except LoadStopped:
            return None, False
        except ContractError as error:
            raise JobError(error.code, error.message) from error
        except Exception as error:  # anything the package makes LuxCore or the builder reject
            # An OSError here is the disk (full, a file locked by antivirus), not the package. Running out of memory
            # is told apart first, whatever the exception class
            default = "internal" if isinstance(error, OSError) else BAD_SCENE
            raise _job_error(error, default, f"{type(error).__name__}: {error}") from error
        self._cache.keep(fingerprint, plan, lux.scene, stats)
        return stats, False

    def _mirror_view(self, lux: _Lux, width: int, height: int, depth: int, folder: Path, log: TextIO
                     ) -> np.ndarray | None:
        """The window glass the camera sees in a mirror (mirror_view.window_layer, MT8), before the job's session: its
        previews and its final image take it; stop() ends the pass within mirror_view._POLL_S, with no layer. A pass
        that fails costs the layer, not the job (renderer.log says why); a scene the pass could not put back ends the
        job, and the cache is emptied so no later job reuses it. renderer.log gets one `mirror view:` line with the
        pass's seconds."""
        began = time.monotonic()
        try:
            layer = mirror_view.window_layer(lux.scene, width, height, depth, folder, should_stop=self._stop.is_set)
        except mirror_view.RestoreError:
            self._cache.clear()
            raise
        except Exception as error:
            self._log(log, f"mirror view: failed, the mirrors are toned as the room: {type(error).__name__}: {error}")
            return None
        if layer is None:  # stop() came while the pass ran: the job stops as it does today
            self._log(log, f"mirror view: stopped, {time.monotonic() - began:.2f} s")
            return None
        self._log(log, f"mirror view: {int(layer.sum())} pixels of window glass in mirrors, "
                       f"{time.monotonic() - began:.2f} s")
        return layer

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
                  denoise: bool, unlit: bool, sun: bool, sky: bool = False,
                  behind_glass: bool = False, *, glass: bool = False) -> pyluxcore.Properties:
        """The job's LuxCore settings; `sun` is the package's `environment.sun.enabled` (the firefly clamp's
        choice, radiance_clamp); `sky` that the scene draws its sky picture by day (the sky layers' outputs);
        `behind_glass` that it also has a lamp's glowing glass (SceneStats.sky_behind_glass: the stop-glass outputs);
        `glass` that it draws glass (SceneStats.glass: the glass layer's output)."""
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
            # setup for both (`render.sobolBucketSize`)
            "sampler.sobol.bucketsize": int(self._config.tunables["render"]["sobolBucketSize"]),
            "path.pathdepth.total": halts.depth,
            "path.pathdepth.diffuse": halts.depth,
            "path.pathdepth.glossy": halts.depth,
            "path.pathdepth.specular": halts.depth,
            "film.width": width,
            "film.height": height,
            **film_outputs(folder, denoise, unlit, sky, behind_glass, glass=glass, light_groups=self.req.light_groups),
        }
        if self.req.seed is not None:  # tools only (`render --seed`): the settings review's repeated renders; the job's otherwise
            values["renderengine.seed"] = self.req.seed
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
        # Linear images only: the renderer tones them (tone.display). PREVIEW is an identity, LINEAR guided OIDN alone
        values |= {f"film.imagepipelines.{PREVIEW}.0.type": "TONEMAP_LINEAR",
                   f"film.imagepipelines.{PREVIEW}.0.scale": 1.0}
        if denoise:
            values[f"film.imagepipelines.{LINEAR}.0.type"] = "INTEL_OIDN"
            # LuxCore's OIDN step adds `sharpness` (default 0.1) x (raw pixel - denoised pixel) back, so every firefly
            # returned at a tenth of its strength (Plan 5 trial, fitted 0.1000); render.denoiseSharpness sets it, 0: none
            values[f"film.imagepipelines.{LINEAR}.0.sharpness"] = float(
                self._config.tunables["render"]["denoiseSharpness"])
        if gpu:
            values |= gpu_values(gpu[0], self._probe.optix)
        else:
            values["film.opencl.enable"] = False  # a CPU job leaves the GPU alone (LuxCore runs pipelines on it)
        settings = pyluxcore.Properties()
        for name, value in values.items():
            settings.Set(pyluxcore.Property(name, value))
        return settings

    def _render(self, session, halts: _Halts, preparing: bool, preview: Path, tonemap: str, began: float,
                rendering_since: float, log: TextIO) -> tuple[float | None, bool, int]:
        """Polls until a halt or stop(), starting a preview at least every TH-04 once samples exist; after
        `preparing-gpu`, the first finished pass sends `rendering`. Returns (seconds from start to the first sample, or
        None; whether stop() ended it; the samples per pixel of the last poll, 0 before the first). `began` is when
        Start() was called; `rendering_since` when it returned, from which the time halt and `progress` count (R-T7d).
        The sample halt is LuxCore's.

        A preview is made in two parts (ruling R10): here the loop copies the outputs it reads (_start_preview; a stop
        seen between two reads drops it), and the preview worker tones and writes it and sends its frame (_write_preview)
        while the loop only waits for a stop, with no poll until the worker is done (ruling R38: pyluxcore holds the GIL
        through a poll, which held the worker up; module docstring), so a stop is seen within _POLL_S plus the LuxCore
        call in progress (one output read or one poll), or after the next call too as Python hands the GIL on, whatever
        the preview costs; a halt is seen at the first poll after the preview in flight. One
        preview at a time: the next starts once the last is done, early enough that the poll cycle it waits for, its own
        poll, the copy and the worker's tone and PNG write still end within TH-04 of the previous frame when they can
        (each takes a few tenths of a second at 1024 x 768: UpdateStats() sometimes runs LuxCore's noise estimation; at
        4096 x 3072 a preview takes about 11 s, D4, and the frames then come as fast as they are made). At a halt no new
        preview starts once a frame has gone out (BL-028: `finishing` then follows the halt at once), and the preview in
        flight is finished first (a stop meanwhile abandons it), so every frame comes before `finishing`; a job that has
        sent no frame yet makes one at the halt. Once rendering ends, by a halt, a stop or an error, previews are over:
        one still in flight is abandoned and sends no frame. A preview the host has no memory for is dropped, not the job
        (_drop_preview), and the next is tried TH-04 later; any other error on the worker ends the job, as one here does."""
        th04 = self._config.thresholds["TH-04"]["value"]
        first_sample_s = None
        samples = 0
        slowest = 0.0  # longest poll so far
        try:
            while True:
                self._doing = ("the wait while a preview is made" if self._previewing() else "the wait between polls",
                               time.monotonic())
                if self._stop.wait(_POLL_S):
                    break
                self._raise_preview_error()
                if self._out_of_memory:  # LuxCore's report, through the log sink: it needs no poll
                    line, memory = self._out_of_memory
                    raise JobError("out-of-memory", line, {"memory": memory})
                if self._previewing():
                    continue  # R38: no poll while the worker makes a preview (module docstring)
                polled = time.monotonic()
                self._doing = ("a LuxCore poll", polled)
                samples, done = _poll(session)
                ended = time.monotonic()
                self._doing = (_BETWEEN_CALLS, ended)
                poll_s = ended - polled
                self._polls = [self._polls[0] + 1, self._polls[1] + poll_s, max(self._polls[2], poll_s)]
                slowest = max(slowest, poll_s)
                rendered_s = polled - rendering_since
                halted = done or (halts.time_s is not None and rendered_s >= halts.time_s)
                if self._out_of_memory:
                    line, memory = self._out_of_memory
                    raise JobError("out-of-memory", line, {"memory": memory})
                if samples > 0:
                    if first_sample_s is None:
                        first_sample_s = polled - began
                        if preparing:
                            self._status("rendering")
                        self._record_driver(log)
                    # the worker writes _seq, _announced, _cost and _retry_at: read only once it is not running
                    if (not self._previewing() and not (halted and self._seq > 0) and polled >= self._retry_at
                            and (self._announced is None
                                 or polled >= self._announced + th04 - _POLL_S - slowest - self._cost)):
                        self._start_preview(session, tonemap, preview, polled,
                                            {"samples": samples, "target": halts.samples or 0,
                                             "progress": _progress(samples, rendered_s, halts)}, log, poll_s)
                if halted:
                    while self._previewing() and not self._stop.is_set():  # the frames end before `finishing`
                        self._preview_thread.join(_POLL_S)
                    self._raise_preview_error()
                    return first_sample_s, False, samples
            return first_sample_s, True, samples
        finally:
            with self._preview_lock:  # a frame being sent goes out first, and none after this
                self._rendering_over.set()
                frames = list(self._frames)
            self._timing(log, partial(_previews_line, frames, list(self._polls)))

    def _record_driver(self, log: TextIO) -> None:
        """Best effort: a record that cannot be written is logged and the job goes on."""
        if self._driver_to_record is None:
            return
        try:
            driver_record.write(driver_record.path(), self._driver_to_record)
        except OSError as error:
            self._log(log, f"driver record not written: {type(error).__name__}: {error}")

    def _start_preview(self, session, tonemap: str, path: Path, polled: float, frame: dict, log: TextIO,
                       poll_s: float = 0.0) -> None:
        """Copies the outputs a preview reads (a FilmCopy of _film_reads, on the job's thread: the worker never touches
        LuxCore) and hands the copy to a new preview worker (_preview). A stop seen between two reads drops the preview,
        as does a copy the host has no memory for (_drop_preview). `polled` is when the poll that asked for it began and
        `poll_s` how long it took; `frame` is the frame's samples, target and progress."""
        reads = self._film_reads(False, tonemap)
        read = [0]

        def before_read() -> bool:  # FilmCopy.of asks before each read
            read[0] += 1
            self._doing = (f"a film read ({read[0]} of {len(reads)})", time.monotonic())
            return self._stop.is_set()

        copying = time.monotonic()
        self._doing = ("GetFilm()", copying)
        try:
            film = FilmCopy.of(session.GetFilm(), reads, should_stop=before_read)
        except MemoryError as error:
            self._drop_preview(log, error)
            return
        finally:
            self._doing = (_BETWEEN_CALLS, time.monotonic())
        if film is None:
            return
        made = _Made(polled, poll_s, time.monotonic() - copying, len(reads))
        self._preview_thread = threading.Thread(target=self._preview,
                                                args=(film, tonemap, path, polled, frame, log, made),
                                                name="preview", daemon=True)
        self._preview_thread.start()

    def _preview(self, film: FilmCopy, tonemap: str, path: Path, polled: float, frame: dict, log: TextIO,
                 made: "_Made | None" = None) -> None:
        """The preview worker: one preview from `film` (_write_preview), announced as a `frame` with the samples, target
        and progress the loop polled (`frame`). A preview the host has no memory for is dropped (_drop_preview); any
        other error is kept for the render loop, which raises it, or, once rendering has ended, for _end_preview, which
        logs it. The copy is let go when the worker ends, whatever the preview came to. The first frame, and a frame
        more than TH-04 after the one before it, get a `preview N:` line in renderer.log: `made` (the poll and the copy)
        and the worker's steps (R38)."""
        steps: list[tuple[str, float]] = [("worker", time.monotonic())]

        def announce(exposure_ev: float) -> None:  # under the preview lock, once preview.png is replaced
            self._seq += 1
            self._emit({"type": "frame", "image": str(path), "seq": self._seq, **frame, "elapsed_s": self._elapsed(),
                        "exposure_EV": exposure_ev})
            previous, self._announced = self._announced, time.monotonic()
            self._cost = max(self._cost, self._announced - polled)
            gap = None if previous is None else self._announced - previous
            self._frames.append((gap, self._announced - polled))
            if made is not None and (gap is None or gap > self._config.thresholds["TH-04"]["value"]):
                self._timing(log, partial(self._preview_line, made, list(steps), gap))

        try:
            self._write_preview(film, tonemap, path, announce, steps)
        except MemoryError as error:
            self._drop_preview(log, error)
        except Exception as error:
            self._preview_error = error
        finally:
            film.release()

    def _drop_preview(self, log: TextIO, error: MemoryError) -> None:
        """A preview the host had no memory for, in the copy or on the worker, is dropped and the job renders on: the next
        preview, or the final image, may still fit (the copy and the arrays of the failed one are let go). The next is
        tried TH-04 later, not at the next poll. The first drop is logged at once, the count of them when the job ends
        (_end_preview). Written straight to renderer.log, past _log's out-of-memory detector, which is for LuxCore's
        reports and would end the job `out-of-memory`."""
        self._dropped += 1
        self._retry_at = time.monotonic() + self._config.thresholds["TH-04"]["value"]
        if self._dropped == 1:
            log.write(f"preview dropped: the host had no memory for it ({type(error).__name__}: {error}); "
                      "the job renders on\n")

    def _previewing(self) -> bool:
        return self._preview_thread is not None and self._preview_thread.is_alive()

    def _previews_over(self) -> bool:
        """A stop came or rendering ended: a preview in flight is abandoned."""
        return self._stop.is_set() or self._rendering_over.is_set()

    def _raise_preview_error(self) -> None:
        error, self._preview_error = self._preview_error, None
        if error is not None:
            raise error

    def _end_preview(self, log: TextIO) -> None:
        """Waits for the preview worker, which a stop or the end of rendering has told to abandon its preview at its next
        step, so no preview work outlives the job: at most the one step in progress (D4: up to 10 s at 20.7 MP). Then
        logs what the render loop did not raise: an error the worker met once rendering had ended, and how many previews
        were dropped for want of memory when more than the first (whose own line is in the log already)."""
        if self._preview_thread is not None:
            self._preview_thread.join()
        error, self._preview_error = self._preview_error, None
        if error is not None:  # straight to the log, as _drop_preview's line: the job's outcome is settled
            log.write(f"preview failed after rendering ended: {type(error).__name__}: {error}\n")
        if self._dropped > 1:
            log.write(f"previews dropped for want of host memory: {self._dropped}\n")

    def _write_preview(self, film: FilmCopy, tonemap: str, path: Path,
                       announce: Callable[[float], None], steps: list | None = None) -> float | None:
        """preview.png from `film`, a copy of the PREVIEW pipeline's linear pixels and the layers a preview reads
        (_film_reads), toned with the job's exposure as it is now; on the preview worker. The copy is released after the
        sky layers, its last read. Between its steps (the light layers, the unlit layers, the sky layers, the reflection,
        the meter, the tone, the PNG) it checks whether a stop came or rendering ended (_previews_over) and then returns
        None: the preview is abandoned, and preview.png keeps the last complete one. preview.png is written to a temporary
        file and moved over the old one (as _save_png), and `announce(exposure)` sends the frame, both under the preview
        lock and only while previews are not over, so no frame follows `stopping` or `finishing`. Returns that exposure;
        None when abandoned, or when a reader holds preview.png open (the frame is skipped). Each step appends its name
        and the time it ended to `steps`, when given (R38: the `preview N:` line)."""
        over = self._previews_over
        steps = [] if steps is None else steps

        def step(name: str) -> None:
            steps.append((name, time.monotonic()))

        radiance = np.empty((film.GetHeight(), film.GetWidth(), 3), dtype=np.float32)
        film.GetOutputFloat(pyluxcore.FilmOutputType.RGB_IMAGEPIPELINE, radiance, PREVIEW)
        exposure_ev = self._exposure()
        light = (read_light_layers(film, glass=self._glass, window=self._window_glass, mirror=self._mirror_window)
                 if tonemap == "auto" else None)
        step("light")
        if over():
            return None
        mask, colour = read_unlit_layers(film) if self._unlit else (None, None)
        step("unlit")
        if over():
            return None
        sky = self._sky_layers(film, light)
        step("sky")
        film.release()  # the last read: the readers have what they need, so the copy goes before the meter and the tone
        if over():
            return None
        reflection = _reflection(sky, radiance[::-1], radiance[::-1])
        step("reflection")
        if over():
            return None
        image = self._metered(LinearImage(radiance[::-1], mask, colour, tonemap, **_sky_fields(sky),
                                          sky_paint_factor=self._sky_paint_factor,
                                          window_mask=window_mask_of(light, self._daylight),
                                          sky_reflection=reflection), light)
        step("meter")
        if over():
            return None
        rgb, _ = tone.display(image, exposure_ev, self._config.tunables)
        step("tone")
        if over():
            return None
        temporary = _png_temporary(rgb, path)
        step("png")
        with self._preview_lock:
            if over():
                temporary.unlink(missing_ok=True)
                return None
            if not _replace(temporary, path):
                return None
            announce(exposure_ev)
        return exposure_ev

    def _film_reads(self, final: bool, tonemap: str) -> list[_Read]:
        """The film outputs a preview (`final` False: _write_preview) or a stopped job's images (`final` True:
        _write_final) are made from, each as read_light_layers, read_unlit_layers and read_sky_layers read it: what the
        FilmCopy they are made from holds. The raw RGB for a final image, the PREVIEW pipeline for a preview; the light
        layers when the image is metered (tonemap `auto`; a final image also for measure.npz), with the glass layer's
        MATERIAL_ID for a scene with glass and, for a final image, the light groups (`render --light-groups`); EMISSION
        also for the sky layers; the unlit pair; the sky marker and, behind a lamp's glowing glass, the second marker, the
        stop-glass mask, the glow and the raw RGB. A test renders every kind of scene stopped, so a reader that reads
        more fails it (test_a_stopped_job_copies_every_output_its_images_read)."""
        kinds = pyluxcore.FilmOutputType
        reads = [_Read(kinds.RGB) if final else _Read(kinds.RGB_IMAGEPIPELINE, PREVIEW)]
        light = tonemap == "auto" or (final and self.req.measure)
        if light or self._sky is not None:
            reads.append(_Read(kinds.EMISSION))
        if light:
            reads += [_Read(kinds.DIRECT_DIFFUSE), _Read(kinds.ALBEDO), _Read(kinds.INDIRECT_DIFFUSE)]
            if self._glass:
                reads.append(_Read(kinds.MATERIAL_ID, channels=1, uint=True))
            if final and self.req.light_groups:
                reads += [_Read(kinds.RADIANCE_GROUP, group) for group in LIGHT_GROUPS.values()]
        if self._unlit:
            reads += [_Read(kinds.MATERIAL_ID_MASK, channels=1), _Read(kinds.BY_MATERIAL_ID)]
        if self._sky is not None:
            reads.append(_Read(kinds.RADIANCE_GROUP, SKY_MARKER_GROUP))
            if self._sky_behind_glass:
                reads += [_Read(kinds.RADIANCE_GROUP, SKY_MARKER2_GROUP), _Read(kinds.OBJECT_ID_MASK, channels=1),
                          _Read(kinds.RADIANCE_GROUP, GLOW_GROUP)]
                if not final:
                    reads.append(_Read(kinds.RGB))
        return reads

    def _copy_film(self, session, folder: Path, tonemap: str) -> FilmCopy:
        """D3's order B for a stopped job, while its halted session still holds the film: the copy of the outputs its
        images are made from (_film_reads) and final.exr, the raw film, saved from the film itself (a copy cannot be
        saved as an EXR); _write_final then writes final.npz and final.png from the copy once the session is closed."""
        film = session.GetFilm()
        copy = FilmCopy.of(film, self._film_reads(True, tonemap))
        film.SaveOutput(str(folder / "final.exr"), pyluxcore.FilmOutputType.RGB, pyluxcore.Properties())
        return copy

    def _sky_layers(self, film, light: "LightLayers | None") -> SkyLayers | None:
        """The film's sky layers (read_sky_layers), or None for a job without a sky picture by day."""
        if self._sky is None:
            return None
        return read_sky_layers(film, self._sky, self._config.tunables, None if light is None else light.emission,
                               behind_glass=self._sky_behind_glass)

    def _metered(self, image: LinearImage, light: "LightLayers | None") -> LinearImage:
        """`image` with the white point and the incident reading of its raw light layers (white_point.meter; `light`
        is read_light_layers', None for a job whose tonemap is not `auto`). By day, when the scene's sun is on, the
        sky's bounce counts toward W (AC-31-5): the meter gets INDIRECT_DIFFUSE and the day flag, the scene's, so a
        kept scene is metered as it was the first time. At night W is the direct-light one."""
        if light is None:
            return image
        metering = white_point.meter(light.direct, light.albedo, light.emission, image.radiance, image.sky_mask,
                                     image.unlit_mask, self._config.tunables, indirect=light.indirect,
                                     daylight=self._daylight, glass_mask=light.glass)
        image.white_point, image.metered_luminance = metering.white, metering.luminance
        return image

    def _write_final(self, film, folder: Path, samples: int, stopped: bool, denoise: bool, notes: list[str],
                     tonemap: str) -> tuple[Path, Path, float, dict]:
        """final.exr, final.npz and final.png from `film`: the halted session's film for a job that reached its halt, or
        for a `stopped` job the FilmCopy its closed session left (_copy_film, which saved its final.exr). When denoising,
        final.exr is the LINEAR pipeline's output (one guided OIDN run), which final.npz reads back from the film; else
        both are the raw film. A denoised Spherical job's final.npz is the wrapped denoise instead (wrapped_denoise, a
        second OIDN run on the padded film; AC-16-2): final.exr is still LuxCore's own, and when the wrap fails final.npz
        is too, with a note (PANORAMA_WRAP_NOTE) and the job done. final.png is final.npz toned (_write_toned). Returns
        the PNG's and the EXR's paths, the seconds spent writing the three when OIDN ran (else 0.0), and
        `done.exposure`."""
        exr = folder / "final.exr"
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
            if self._lens == lenses.SPHERICAL:  # after the EXR: a wrapped image cannot be put into it
                tunables = self._config.tunables["render"]
                try:
                    wrapped = wrapped_denoise(film, int(tunables["panoramaDenoisePad_px"]),
                                              float(tunables["denoiseSharpness"]))
                except Exception as error:  # out of memory, the stub session failing: LuxCore's own denoise is in hand
                    reason = " ".join(f"{type(error).__name__}: {error}".split())[:_WRAP_REASON_CHARS]
                    notes.append(PANORAMA_WRAP_NOTE.format(reason=reason))
                else:
                    radiance = np.ascontiguousarray(wrapped[::-1])
        elif not stopped:  # a stopped job's final.exr was saved with its copy, before its session was closed
            film.SaveOutput(str(exr), pyluxcore.FilmOutputType.RGB, pyluxcore.Properties())
        # raw: never denoised
        light = (read_light_layers(film, glass=self._glass, groups=self.req.light_groups, window=self._window_glass,
                                   mirror=self._mirror_window)
                 if tonemap == "auto" or self.req.measure else None)
        if self.req.measure:
            _save_measure(folder / "measure.npz", light)
        if tonemap != "auto":
            light = None  # read for measure.npz only: a job that is not `auto` has no white balance and no meter
        mask, colour = read_unlit_layers(film) if self._unlit else (None, None)
        sky = self._sky_layers(film, light)
        if isinstance(film, FilmCopy):  # a stopped job's: its last read, so the copy goes before the meter and the tone
            film.release()
        reflection = _reflection(sky, radiance[::-1] if raw is None else raw, radiance[::-1])  # before the rebase
        if raw is not None:
            denoised = radiance[::-1]
            if sky.glow is not None:  # the glow is put back over the painted sky: the rebase is of the rest (BL-001)
                denoised, raw = denoised - sky.glow, raw - sky.glow
            rebase_radius = int(self._config.tunables["skyLayers"]["rebaseRadius_px"])
            rebase_on_denoised(sky.mask, sky.radiance, denoised, raw, rebase_radius + self._sky.rim_px)
        image = self._metered(LinearImage(np.ascontiguousarray(radiance[::-1]), mask, colour, tonemap, **_sky_fields(sky),
                                          sky_paint_factor=self._sky_paint_factor,
                                          window_mask=window_mask_of(light, self._daylight),
                                          sky_reflection=reflection), light)
        if light is not None and image.white_point is None and lit:  # a film without light has its own note
            notes.append(WHITE_POINT_NOTE)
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
        info = {}
        rgb, auto_ev = tone.display(image, exposure_ev, self._config.tunables, info=info)
        image.tone_record = tone.record(image, auto_ev, exposure_ev, self._config.tunables,
                                        view_factor=info["viewFactor"])
        image.save(folder / "final.npz")
        png = folder / "final.png"
        if not _save_png(rgb, png):
            raise JobError("internal", f"{png} is locked by another program")
        return png, {"tonemap": image.tonemap, "auto_EV": auto_ev, "exposure_EV": exposure_ev,
                     "whitePoint": image.tone_record["whitePoint"], "meter": image.tone_record["meter"]}

    def _at(self, monotonic: float) -> str:
        """A time of renderer.log's timing lines (R38): seconds since run() began, to the millisecond."""
        return f"{monotonic - self._started:.3f}"

    def _stop_line(self, seen: float, halted: float, stopping: float) -> str:
        """renderer.log's `stop:` line (R38): when stop() came and what the render loop was doing then, since when (a
        LuxCore call that had begun is what the stop waited for), Stop()'s time, from `seen` (the loop's end) to
        `halted`, and when `stopping` went out."""
        asked, doing, since = self._stop_seen or (seen, "?", seen)
        return (f"stop: seen at {self._at(asked)} s, during {doing} begun at {self._at(since)} s; Stop() "
                f"{halted - seen:.3f} s; stopping sent at {self._at(stopping)} s, {stopping - asked:.3f} s after the "
                f"stop was seen")

    def _preview_line(self, made: "_Made", steps: list[tuple[str, float]], gap: float | None) -> str:
        """renderer.log's `preview N:` line (R38), on the worker as frame N goes out: the poll that asked for it and how
        long it took, the copy, the making time from that poll to the frame with the worker's steps, when the frame went
        out and its gap after the one before."""
        worked = ", ".join(f"{name} {end - began:.3f}" for (name, end), (_, began) in zip(steps[1:], steps))
        after = "" if gap is None else f", {gap:.3f} s after frame {self._seq - 1}"
        return (f"preview {self._seq}: poll at {self._at(made.polled)} s ({made.poll_s:.3f} s), copy {made.copy_s:.3f} s "
                f"({made.outputs} outputs), made in {self._announced - made.polled:.3f} s ({worked}), sent at "
                f"{self._at(self._announced)} s{after}")

    @staticmethod
    def _timing(log: TextIO, line: Callable[[], str]) -> None:
        """Writes one of R38's timing lines (`stop:`, `halt:`, `preview N:`, `previews:`) straight to renderer.log, past
        _log's out-of-memory detector (they are the renderer's own lines, never LuxCore's reports), made and written
        under a guard: a line that cannot be made or written is left out, so a timing line never ends a job."""
        try:
            log.write(line() + "\n")
        except Exception:  # noqa: BLE001 (a log line is never worth a job)
            pass

    def _log(self, file: TextIO, message: str) -> None:
        """Log sink of the job, called on LuxCore's threads: renderer.log, and out-of-memory reports."""
        file.write(message if message.endswith("\n") else message + "\n")
        memory = _memory_named_in(message)
        if memory:
            self._out_of_memory = message.strip(), memory

    def _status(self, phase: str, **fields) -> None:
        self._emit({"type": "status", "phase": phase, "elapsed_s": self._elapsed(), **fields})

    def _elapsed(self) -> float:
        return _round(time.monotonic() - self._started)


def gpu_values(select: str, optix: bool) -> dict[str, object]:
    """The settings that put a job on the GPU `select` names (`opencl.devices.select`); the pre-warm takes them from here
    too, so that it fills the cache entry a job looks for (prewarm)."""
    values: dict[str, object] = {"renderengine.type": "PATHOCL", "opencl.cpu.use": False, "opencl.gpu.use": True,
                                 "opencl.devices.select": select,
                                 "opencl.native.threads.count": 0}  # GPU only: no CPU helper threads
    if optix:  # in WSL LuxCore has no OptiX, and accelerator OPTIX then fails: AUTO stays
        values |= {"context.cuda.optix.enable": True, "accelerator.type": "OPTIX"}
    return values


def wrapped_denoise(film, pad: int, sharpness: float) -> np.ndarray:
    """`film`'s image denoised with its left and right edges wrapped: (height, width, 3) float32, top row first, the LINEAR
    pipeline's output (guided OIDN at `sharpness`) cropped back from a film `pad` columns wider on each side (AC-16-2).

    The padded film is the film of a one-sample PATHCPU session of a stub scene whose lights stand in every radiance group of
    `film` (`GetRadianceGroupCount()`): a stand-alone `pyluxcore.Film` has one group and its count is not a property (it kept
    one group of three in the spike), so only a session's film carries every group of the job's film for AddFilm to add
    exactly (spike D6, docs/audit/lenses/gpu-spike/report.md section 5). The film is
    Clear()ed, then filled by three AddFilm calls: `film`'s last `pad` columns on the left, all of it in the middle and its
    first `pad` columns on the right. The stub session is CPU whatever the job's device, and is stopped and dropped before
    this returns, also when it raises (a stub that takes over _WRAP_SESSION_TIMEOUT_S raises TimeoutError; the engine keeps
    LuxCore's own denoise then). `pad` is limited to the film's width; 0 adds no columns (the film only goes through the stub)."""
    width, height = film.GetWidth(), film.GetHeight()
    pad = max(0, min(pad, width))
    scene = pyluxcore.Scene()
    scene.DefineMesh("t", [(0, 0, 0), (1, 0, 0), (0, 1, 0)], [(0, 1, 2)], None, None, None, None)
    values: dict[str, object] = {
        "scene.materials.m.type": "matte", "scene.objects.o.shape": "t", "scene.objects.o.material": "m",
        "scene.camera.type": "environment"}
    for group in range(film.GetRadianceGroupCount()):  # black lights: only their groups matter
        values |= {f"scene.lights.g{group}.type": "constantinfinite", f"scene.lights.g{group}.color": [0.0, 0.0, 0.0],
                   f"scene.lights.g{group}.id": group}
    props = pyluxcore.Properties()
    for name, value in values.items():
        props.Set(pyluxcore.Property(name, value))
    scene.Parse(props)
    settings = pyluxcore.Properties()
    for name, value in {
            "renderengine.type": "PATHCPU", "sampler.type": "SOBOL", "batch.haltspp": 1, "film.opencl.enable": False,
            "film.width": width + 2 * pad, "film.height": height,
            "film.outputs.0.type": "RGB", "film.outputs.0.filename": "wrap-rgb.exr",
            "film.outputs.1.type": "ALBEDO", "film.outputs.1.filename": "wrap-albedo.exr",
            "film.outputs.2.type": "AVG_SHADING_NORMAL", "film.outputs.2.filename": "wrap-normal.exr",
            f"film.imagepipelines.{PREVIEW}.0.type": "TONEMAP_LINEAR", f"film.imagepipelines.{PREVIEW}.0.scale": 1.0,
            f"film.imagepipelines.{LINEAR}.0.type": "INTEL_OIDN", f"film.imagepipelines.{LINEAR}.0.sharpness": sharpness
    }.items():
        settings.Set(pyluxcore.Property(name, value))
    session = pyluxcore.RenderSession(pyluxcore.RenderConfig(settings, scene))
    try:
        session.Start()
        deadline = time.monotonic() + _WRAP_SESSION_TIMEOUT_S
        while True:
            if time.monotonic() > deadline:
                raise TimeoutError(f"the stub session did not finish one sample in {_WRAP_SESSION_TIMEOUT_S:g} s")
            if session.HasDone():
                break
            time.sleep(0.01)
            session.UpdateStats()
        session.Stop()
        padded = session.GetFilm()
        padded.Clear()
        if pad:
            padded.AddFilm(film, width - pad, 0, pad, height, 0, 0)
        padded.AddFilm(film, 0, 0, width, height, pad, 0)
        if pad:
            padded.AddFilm(film, 0, 0, pad, height, width + pad, 0)
        padded.ExecuteImagePipeline(LINEAR)
        image = np.empty((height, width + 2 * pad, 3), dtype=np.float32)
        padded.GetOutputFloat(pyluxcore.FilmOutputType.RGB_IMAGEPIPELINE, image, LINEAR, False)
        del padded  # a kept film would keep the session alive
    finally:
        if session.IsStarted():
            session.Stop()
    return np.ascontiguousarray(image[:, pad:pad + width][::-1])  # LuxCore's rows run bottom-up


def radiance_clamp(tunables: dict, sun: bool) -> float:
    """The firefly clamp (UC-20, design section 6.5) for a package whose sun is on (`sun`, its
    `environment.sun.enabled`) or off: LuxCore's `path.clamping.variance.maxvalue`, in its radiance units; 0 is off.
    It limits each sample's radiance, not a light. Both values are in `render` of config/tunables.json, chosen with
    tools/clean_check.py. `radianceClamp` (90000) on the five day packages of the look fixes' final run by the light it
    takes out, against an unclamped render, the sky seen directly left out: the smallest value of the ones tried
    (50000 to 100000 in steps of 10000) that removes at most `checks.dayClampLightLossMax`, 2 %, of every day case's
    light (look fixes design section 6.2: the light limit wins over the fireflies, so a few isolated bright pixels stay
    by day). 80000 met it until the shiny pieces kept their colour (rulings R21, R22), which lit Example7's room more:
    then it took 2.15 % of Example7's light, and 90000 takes 1.90 and 1.91 % (two runs) and at most 0.70 % of the
    other four's (docs/phase2-log.md, "Fix wave after the final review", round 2).
    `radianceClampNight` on the golden night renders by Plan 2's rule (the largest value that leaves
    at most a tenth of the unclamped speckles while the brightest 1 % loses under 10 % of its mean; no value met it on
    all three night homes, so it is the one meeting it on the most with the fewest speckles: docs/phase2-log.md). A
    day clamp sits at sun and sky radiance, hundreds of times above a lamp-lit night's fireflies (luminance 5 to 41 in
    the night renders), which the night's automatic exposure then brightens; the sun flag tells the two light scales
    apart, so a lamp-lit day scene (sun on) keeps the day clamp."""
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


def _sky_fields(sky: SkyLayers | None) -> dict[str, np.ndarray | None]:
    """LinearImage's sky layers, by name, of `sky` (read_sky_layers'; None: none)."""
    if sky is None:
        return {}
    return {"sky_mask": sky.mask, "sky_colour": sky.colour, "sky_radiance": sky.radiance,
            "sky_transmission": sky.transmission, "sky_glow": sky.glow}


def _reflection(sky: SkyLayers | None, raw: np.ndarray, image: np.ndarray) -> np.ndarray | None:
    """LinearImage's `sky_reflection` (sky_layers.sky_reflection, averaged by sky_layers.smooth_reflection; None without sky
    layers) of the raw film `raw` (top row first, never denoised: a preview's or a final's RGB) and `sky`'s S as
    read_sky_layers read it, before any rebase; `image` (the image's radiance, denoised when the final is), over the
    painted sky (`sky.colour`), guides the smoothing. Where
    a lamp's glowing glass is before the sky the radiance is RGB - G, as the rebase's is (BL-001): S there is that already,
    so R is 0 there."""
    if sky is None:
        return None
    return smooth_reflection(sky_reflection(sky.mask, sky.radiance, raw if sky.glow is None else raw - sky.glow, None),
                             sky.mask, image, sky.colour)


def film_outputs(folder: Path, denoise: bool, unlit: bool, sky: bool, behind_glass: bool = False, *,
                 glass: bool = False, light_groups: bool = False) -> dict[str, object]:
    """The job's LuxCore film outputs, the one place that numbers them, 0 to n - 1 in this order: RGB_IMAGEPIPELINE (the
    PREVIEW pipeline), RGB, ALBEDO, DIRECT_DIFFUSE, EMISSION and INDIRECT_DIFFUSE (always: the white point and the
    incident meter read them, read_light_layers; OIDN's albedo guide is the same ALBEDO), AVG_SHADING_NORMAL when
    denoising (OIDN's normal guide; without both guides it smears textures, Phase 0), the unlit pair
    (unlit_film_outputs), the sky's RADIANCE_GROUP (sky_layers.sky_film_outputs; it reads EMISSION too) and, with
    `behind_glass` (a scene whose SceneStats.sky_behind_glass is set, BL-001), the three stop-glass outputs right after the
    sky's (sky_layers.behind_glass_film_outputs: the second marker's RADIANCE_GROUP, the stop-glass OBJECT_ID_MASK, the
    glow's RADIANCE_GROUP; read_sky_layers reads RGB too). Without it the outputs are renderer 0.7.0's. With `glass` (a
    scene whose SceneStats.glass is set, BL-157) the glass layer's MATERIAL_ID comes next (glass_film_outputs); without
    it the outputs are renderer 0.9.0's. With `light_groups` (tools only, BL-115) the six light-group RADIANCE_GROUP outputs
    come last (light_group_film_outputs); without it the outputs are renderer 0.10.0's. LuxCore
    writes none of these files (the engine saves its own images), but each output needs a name in a format it could
    write."""
    folder = Path(folder)
    kinds = [("RGB_IMAGEPIPELINE", "preview.png"), ("RGB", "final.exr"), ("ALBEDO", "albedo.exr"),
             ("DIRECT_DIFFUSE", "direct-diffuse.exr"), ("EMISSION", "emission.exr"),
             ("INDIRECT_DIFFUSE", "indirect-diffuse.exr")]
    if denoise:
        kinds.append(("AVG_SHADING_NORMAL", "normal.exr"))
    values: dict[str, object] = {}
    for number, (kind, name) in enumerate(kinds):
        values |= {f"film.outputs.{number}.type": kind, f"film.outputs.{number}.filename": str(folder / name)}
    values["film.outputs.0.index"] = PREVIEW
    if unlit:
        values |= unlit_film_outputs(len(kinds), folder)
    if sky:
        values |= sky_film_outputs(len(kinds) + 2 * unlit, folder)
    if behind_glass:
        values |= behind_glass_film_outputs(len(kinds) + 2 * unlit + int(sky), folder)
    if glass:
        values |= glass_film_outputs(len(kinds) + 2 * unlit + int(sky) + 3 * int(behind_glass), folder)
    if light_groups:
        values |= light_group_film_outputs(len(kinds) + 2 * unlit + int(sky) + 3 * int(behind_glass) + int(glass), folder)
    return values


def glass_film_outputs(first: int, folder: Path) -> dict[str, object]:
    """LuxCore film output `film.outputs.<first>`, MATERIAL_ID: each pixel's id of its nearest hit over its samples, a
    UINT image, so a pixel reads `materials.GLASS_ID` (or `WINDOW_GLASS_ID`, a door's or window's glass) once one of its
    samples stopped on glass (read_light_layers reads it as the 0/1 glass layer, and the window layer from the same
    output; about 0.83 of the glass at 16 samples a pixel, 0.99 to 1 at 64, spike D1). `first` must be above the numbers
    of the outputs the job already has. Never written; LuxCore wants a file name in a format it could
    write an id image in, which is not HDR: `.png`."""
    return {f"film.outputs.{first}.type": "MATERIAL_ID", f"film.outputs.{first}.filename": str(Path(folder) / "glass-id.png")}


def light_group_film_outputs(first: int, folder: Path) -> dict[str, object]:
    """LuxCore film outputs `film.outputs.<first>` to `<first + 5>`, one RADIANCE_GROUP per kind of `LIGHT_GROUPS` in its order
    (room, glow, sun, sky, lamps, ceiling), each of the light group `LIGHT_GROUPS[kind]`: the radiance that kind's lights put
    on each pixel, seen directly or bounced (`render --light-groups`, BL-115; `read_light_layers(..., groups=True)` reads them
    by type and id). `first` must be above the numbers of the outputs the job already has. Never written; LuxCore wants a
    file name in a format it could write: `.exr`."""
    values: dict[str, object] = {}
    for number, (kind, group) in enumerate(LIGHT_GROUPS.items(), first):
        values |= {f"film.outputs.{number}.type": "RADIANCE_GROUP", f"film.outputs.{number}.id": group,
                   f"film.outputs.{number}.filename": str(Path(folder) / f"group-{kind}.exr")}
    return values


class LightLayers(NamedTuple):
    """The raw light layers of a film, each (height, width, 3) float32, top row first (read_light_layers); `glass`
    (height, width) float32, 1 where the pixel is seen through glass and 0 elsewhere, or None for a film without the
    glass layer; `window` (height, width) float32, the window coverage (window_coverage) of a door's or window's glass, or
    None for a film read without it (a scene without window glass); `groups` (a film with light_group_film_outputs) the
    radiance of each kind of light, by the names of `LIGHT_GROUPS`, or None."""
    direct: np.ndarray
    albedo: np.ndarray
    emission: np.ndarray
    indirect: np.ndarray
    glass: np.ndarray | None = None
    groups: dict[str, np.ndarray] | None = None
    window: np.ndarray | None = None  # last, so callers that pass the fields in order keep working


def read_light_layers(film, glass: bool = False, groups: bool = False, window: bool = False,
                      mirror: np.ndarray | None = None) -> LightLayers:
    """The raw light layers of a film that has film_outputs, read by type (never by output number: the number of
    INDIRECT_DIFFUSE follows the job's flags). DIRECT_DIFFUSE is the light that reached each pixel's surface straight
    from a source, times the surface's colour; ALBEDO that colour; EMISSION the radiance of the lights the camera sees
    (lamp faces, the sky); INDIRECT_DIFFUSE the light that reached it after at least one bounce, times the surface's
    colour (the sky's bounce, by day, in a room: AC-31-5). With `glass` (a film with glass_film_outputs) also the glass
    layer, MATERIAL_ID in materials.GLASS_IDS (GLASS_ID or WINDOW_GLASS_ID) as 0 or 1 (BL-157), closed (close_glass_layer);
    with `window` too (a scene with a door's or window's glass, Plan 9 spec section 3.2) the window layer, MATERIAL_ID ==
    WINDOW_GLASS_ID through window_coverage (the same reading of the same output: no output of its own), with `mirror`
    (mirror_view.window_layer's, the window glass seen in mirrors, MT8) added to it before the coverage. With `groups`
    (a film with light_group_film_outputs) also each kind of light's radiance, the RADIANCE_GROUP of its id in
    `LIGHT_GROUPS` (zeros for a kind the scene has no light of: LuxCore answers an id no light has with a zero image),
    (height, width, 3) float32, top row first."""
    height, width = film.GetHeight(), film.GetWidth()
    layers = []
    for kind in (pyluxcore.FilmOutputType.DIRECT_DIFFUSE, pyluxcore.FilmOutputType.ALBEDO,
                 pyluxcore.FilmOutputType.EMISSION, pyluxcore.FilmOutputType.INDIRECT_DIFFUSE):
        layer = np.empty((height, width, 3), dtype=np.float32)
        film.GetOutputFloat(kind, layer)
        layers.append(np.ascontiguousarray(layer[::-1]))  # LuxCore's rows run bottom-up
    closed = windows = None
    if glass:
        ids = np.empty((height, width), dtype=np.uint32)
        film.GetOutputUInt(pyluxcore.FilmOutputType.MATERIAL_ID, ids)
        ids = ids[::-1]
        closed = close_glass_layer(np.isin(ids, tuple(GLASS_IDS)).astype(np.float32))
        if window:
            seen = (ids == WINDOW_GLASS_ID).astype(np.float32)
            windows = window_coverage(seen if mirror is None else np.maximum(seen, mirror))
    kinds = {kind: _read_group(film, group) for kind, group in LIGHT_GROUPS.items()} if groups else None
    return LightLayers(*layers, glass=closed, groups=kinds, window=windows)


def _read_group(film, group: int) -> np.ndarray:
    """The RADIANCE_GROUP output of light group `group`, (height, width, 3) float32, top row first."""
    layer = np.empty((film.GetHeight(), film.GetWidth(), 3), dtype=np.float32)
    film.GetOutputFloat(pyluxcore.FilmOutputType.RADIANCE_GROUP, layer, group)
    return np.ascontiguousarray(layer[::-1])  # LuxCore's rows run bottom-up


def window_mask_of(light: "LightLayers | None", daylight: bool) -> np.ndarray | None:
    """LinearImage's `window_mask` of a job: the window layer of `light` (read_light_layers' `window`) when the scene's
    sun is on (`daylight`, SceneStats.sun: the package's `environment.sun.enabled`), else None. The window view's own
    exposure is the daytime view's (spec D5 and section 3.2): a night job records no window layer, so its previews, its
    final.png and any re-tone of its final.npz tone as an image without window glass, byte for byte (`viewFactor` None).
    Measured on renderer 0.11.0's first run, the night jobs had f below 1 (bedroom-view2-night 0.051, factory-house-night
    0.513) because the tone stage never asked whether the sun was on (Task 13's fix)."""
    if light is None or not daylight:
        return None
    return light.window


def close_glass_layer(layer: np.ndarray) -> np.ndarray:
    """The glass layer (height, width, 0 or 1) closed with a 3 x 3 maximum. MATERIAL_ID holds one hit's id per pixel,
    and at a few samples it misses part of the glass (spike D1: 0.58 of the glass at 4 samples, 0.83 to 0.89 at 16,
    readings, not a documented rule); a missed pixel would stay in the white point at full weight, so in a view that is
    mostly glass the leaks would decide W. Closed, a glass pixel is missed only when it and its 8 neighbours all are
    (about 1e-8 at 0.85), at the cost of a one-pixel rim round each pane (its frame). float32, contiguous."""
    padded = np.pad(layer, 1)
    height, width = layer.shape
    closed = np.max([padded[dy:dy + height, dx:dx + width] for dy in range(3) for dx in range(3)], axis=0)
    return np.ascontiguousarray(closed, dtype=np.float32)


def window_coverage(layer: np.ndarray) -> np.ndarray:
    """The window coverage of a window layer (height, width, 0 or 1: MATERIAL_ID == materials.WINDOW_GLASS_ID): the layer
    closed by a true closing (a 3 x 3 maximum, which fills the pixels a few samples missed, as a preview's are, then a 3 x 3
    minimum, so the pane does not grow) and then a 3 x 3 box mean, so the coverage runs from 1 two pixels inside the pane
    to 0 one pixel outside it instead of stepping at the frame (Plan 9 decision D6); the frame's first pixel gets at most
    3/9, so the view's exposure leaves no dark ring on the room round the pane (D5: no halo or seam). close_glass_layer
    alone (the white point's mask) grows the pane by a pixel on purpose; this does not. The minimum and the mean pad the
    image's edge with its own values, so a pane that runs off the frame stays covered to the edge. (height, width) float32,
    0 to 1, contiguous."""
    height, width = layer.shape
    dilated = np.pad(close_glass_layer(layer), 1, mode="edge")
    closed = np.min([dilated[dy:dy + height, dx:dx + width] for dy in range(3) for dx in range(3)], axis=0)
    padded = np.pad(closed, 1, mode="edge")
    total = np.sum([padded[dy:dy + height, dx:dx + width] for dy in range(3) for dx in range(3)], axis=0)
    return np.ascontiguousarray(np.clip(total / 9, 0, 1), dtype=np.float32)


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


def _poll(session) -> tuple[int, bool]:
    """(samples per pixel, halted by LuxCore). LuxCore evaluates its halt, the sample halt, here, in UpdateStats()."""
    session.UpdateStats()
    return session.GetStats().Get("stats.renderengine.pass").GetInt(), session.HasDone()


def _save_measure(path: Path, light: LightLayers) -> None:
    """measure.npz: the raw film's light layers `direct`, `albedo`, `emission` and `indirect` (INDIRECT_DIFFUSE, since
    renderer 0.5.0; (height, width, 3) float32, top row first) and, for a job whose scene draws glass, `glass` (since
    renderer 0.10.0; (height, width) float32, 1 seen through glass) and, for a job with `light_groups`, `group_<kind>` of every
    kind of `LIGHT_GROUPS` (since renderer 0.10.1; (height, width, 3) float32, top row first: that kind's radiance),
    uncompressed and without pickle, written to a temporary file and moved over `path` in one step; for tools that
    re-estimate the white point (plugin/tools/compare.py), never on the protocol path."""
    temporary = path.with_name(path.name + ".tmp")
    try:
        with open(temporary, "wb") as file:  # a file object: np.savez would append ".npz" to a name
            layers = {name: layer for name, layer in light._asdict().items()
                      if layer is not None and name not in ("groups", "window")}  # the window layer is final.npz's
            layers |= {f"group_{kind}": layer for kind, layer in (light.groups or {}).items()}
            np.savez(file, **layers)
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


_SRGB_CHUNK = PngImagePlugin.PngInfo()
_SRGB_CHUNK.add(b"sRGB", bytes([0]))  # rendering intent 0 (perceptual): the pixels are sRGB (spec §5.4)


def _save_png(rgb: np.ndarray, path: Path) -> bool:
    """`rgb` (8-bit, top row first) as a PNG at `path`, tagged sRGB (so a viewer that does not manage colour does not
    stretch it over a wide-gamut panel), written to a temporary file and moved over `path` in one step, so a reader
    never sees half an image. False when a reader holds `path` open (Windows refuses the move)."""
    return _replace(_png_temporary(rgb, path), path)


def _png_temporary(rgb: np.ndarray, path: Path) -> Path:
    """`rgb` written as _save_png writes it, to the temporary file beside `path` that _replace moves over it; returns
    that file."""
    temporary = path.with_name(path.name + ".tmp")
    Image.fromarray(rgb).save(temporary, format="PNG", pnginfo=_SRGB_CHUNK)
    return temporary


def _replace(temporary: Path, path: Path) -> bool:
    """Moves `temporary` over `path` in one step. False, `temporary` deleted, when a reader holds `path` open (Windows
    refuses the move)."""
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


def _error(code: str, message: str, **fields) -> dict:
    return {"type": "error", "code": code, "message": message, **fields}


def _mb(value: float) -> int:
    """MiB as the protocol and renderer.log give them: a whole number, rounded down."""
    return math.floor(value)


def _test_in_use_mb() -> int:
    """VRAM_IN_USE_ENV's MiB (a test switch, protocol section 9); 0 when it is not set."""
    value = os.environ.get(VRAM_IN_USE_ENV, "").strip()
    if not value:
        return 0
    try:
        return int(value)
    except ValueError:
        raise JobError("internal", f"{VRAM_IN_USE_ENV} must be a whole number of MB, not {value!r}") from None


def _vram_measured(fit: _Fit, peak: int | None) -> str:
    """renderer.log's line after a GPU job's started session: the model's prediction against nvidia-smi's peak above
    the memory in use at the check, never below 0, so a support file shows how the model does on that card (design
    section 5.2)."""
    predicted = "not predicted (check off)" if fit.predicted_mb is None else f"predicted {_mb(fit.predicted_mb)} MB"
    if peak is None or fit.in_use_mb is None:
        return f"vram: {predicted}, not measured (nvidia-smi did not answer)"
    return f"vram: {predicted}, measured {max(0, peak - fit.in_use_mb)} MB above {fit.in_use_mb} MB in use"
