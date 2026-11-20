# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Protocol v1 (design section 6.3): one JSON object per line over stdin and stdout, UTF-8, `\\n`.

The renderer sends `hello` first, then answers the plugin's messages:

    render {job, scene, device?, preset?, denoise?}  -> status, frame..., then done or error (one job at a time)
                                                         device and denoise override the package JSON's
                                                         quality.device and quality.denoise only when present (R19)
    stop                                             -> the running job ends with `done` (stopped); idle: ignored
    tone {job, exposure_EV}                          -> the `job` of the running job's `render`: its next previews and
                                                         its final image take the exposure, nothing is sent; any other
                                                         folder: queued for the re-tone worker, which re-tones it from
                                                         its final.npz (engine.retone) and answers `toned`
    bye, or end of input                             -> stop a running job, let its `done` go out, exit 0

`job` is the job folder, an absolute path, and `scene` the JSON file name in it; the package path is their join, and
no path is ever opened relative to the working directory (ruling R13: the rule outlived the PLY mesh files that
needed it). An unparseable line or a malformed message gets `error bad-message` (ruling R7) and the loop goes on; a
`render` while a job runs gets `error busy` and the job continues. A well-formed `tone` is never an `error`: a folder
that cannot be re-toned gets `toned` with `image` null and a message. `toned.job` is the request's `job` as sent, so
the plugin matches the answer to its request by it.

A `tone` is for the running job when its `job` is the path the job's `render` named (compared as paths, so another
spelling of the same folder matches); the job's outputs may then lie in a subfolder, if `render`'s `scene` had one.
Any other `tone` is a re-tone, which runs on the re-tone worker, never on the thread that reads `stop`: one thread,
started by the first re-tone, that takes the re-tones one at a time in the order they came, so two `tone`s for one
folder never write its final.png at once and the last one wins. The main thread only queues it and reads on, so a
`stop` is never held behind a re-tone (at 1024 x 768 a re-tone takes about 0.75 s in all, measured in WSL under load:
about 0.1 s of toning, the rest mostly the PNG write; 4096 x 3072 toning alone takes 0.7 s). Its `toned` goes out
through the same stream lock as everything else, so it can come between, or after, a running job's messages. Should
engine.retone raise after all, the worker answers `toned` with `image` null and the error, and goes on. On `bye` or
the end of input, re-tones still queued are dropped (no `toned`) and the one in progress gets until TH-05 after the
stop to finish; the worker is a daemon thread, so it never keeps the process alive. If it is still running then, the
renderer ends with os._exit and exit code 0 (serve's `exit_process`), because Python's shutdown would tear the thread
down inside NumPy or Pillow (SIGSEGV).

The server keeps the last scene a job built (one `scene_cache.SceneCache` for the whole session) and hands it to every
job, so a package whose scene is unchanged is not loaded again. Jobs run one at a time, each on its own worker thread
but only after the previous one has written its result, so the cache needs no lock of its own.

The main thread only reads stdin, so `stop` works while a job renders on its worker thread. Every stdout write goes
through one lock and is flushed per line. A job is over, for `render`, when its `done` or `error` is written: the
worker clears the job and writes the result under one lock, so a `render` sent on receipt of `done` is never `busy`.
A result that cannot be written as JSON is replaced by `error internal`, so a job always ends with a message.
"""
import json
import os
import queue
import sys
import threading
import time
from pathlib import Path
from typing import TextIO

from sunroom_render import __version__, devices
from sunroom_render.config import Config, load_config
from sunroom_render.contract import exposure_range
from sunroom_render.devices import Probe
from sunroom_render.engine import DEVICES, RenderJob, RenderRequest, retone
from sunroom_render.scene_cache import SceneCache

PROTOCOL = 1


class _BadMessage(Exception):
    """A line that is not a valid message; the text goes to the plugin as the `error` message."""


class _Out:
    """The protocol stream. One lock for every writer (main thread, job worker, the job's `emit`, re-tone worker), one
    flush per line. `send` raises OSError when the stream is broken."""

    def __init__(self, stream: TextIO):
        self._stream = stream
        self._lock = threading.Lock()

    def send(self, message: dict) -> None:
        line = json.dumps(message) + "\n"
        with self._lock:
            self._stream.write(line)
            self._stream.flush()

    def error(self, code: str, message: str) -> None:
        self.send({"type": "error", "code": code, "message": message})

    def exit_now(self, code: int) -> None:
        """Ends the process at once with `code` (os._exit), after flushing this stream, sys.stdout and sys.stderr. It
        holds the stream lock, so the last line out is whole and no thread writes after it."""
        with self._lock:
            for stream in (self._stream, sys.stdout, sys.stderr):
                try:
                    stream.flush()
                except Exception:  # a broken pipe, a closed stream: nothing more can be done for it
                    pass
            os._exit(code)


def hello(probe: Probe) -> dict:
    return {"type": "hello", "protocol": PROTOCOL, "renderer": __version__, "luxcore": probe.luxcore,
            "devices": [{"name": device.name, "type": device.type, "vramMB": device.vram_mb, "driver": device.driver}
                        for device in probe.devices],
            "optix": probe.optix, "notes": probe.notes}


def serve(stdin: TextIO, stdout: TextIO, exit_process: bool = False) -> int:
    """Runs the protocol until `bye` or the end of `stdin`; returns the process exit code: 0 for those, 1 when the
    start-up probe failed or a pipe broke (the plugin is gone). `stdout` must be a stream that only protocol lines
    are written to (`__main__.protocol_stdout`); `stdin` must decode UTF-8.

    `exit_process` is for the renderer's own entry point: when a re-tone is still in progress after the bounded wait
    of `_Server.finish` (an image that takes longer than TH-05), the process ends there with os._exit and the exit
    code, after the running job's `done` and the flushes, instead of returning. Python's shutdown would tear the
    re-tone's daemon thread down inside NumPy or Pillow, and the process died with SIGSEGV (review of Task 3, fix round
    3); the unfinished re-tone leaves at most a `final.png.tmp` beside an intact final.png. In-process callers (tests)
    leave it False."""
    out = _Out(stdout)
    try:
        config, probe = load_config(), devices.probe()  # slow-ish: LuxCore and CUDA start here, before `hello`
    except Exception as error:
        try:
            out.error("internal", f"start-up failed: {type(error).__name__}: {error}")
        except OSError:
            pass
        return 1
    server = _Server(out, config, probe)
    try:
        out.send(hello(probe))
        while line := stdin.readline():  # "" is the end of input
            if not server.handle(line):
                break
        code = 0
    except OSError:
        code = 1
    finally:
        settled = server.finish()
    if exit_process and not settled:
        out.exit_now(code)
    return code


class _Server:
    def __init__(self, out: _Out, config: Config, probe: Probe):
        self._out = out
        self._config = config
        self._probe = probe
        self._cache = SceneCache()  # the scene of the last job; only the running job touches it
        self._state = threading.Lock()  # guards _job; the worker holds it while it clears _job and writes the result
        self._job: RenderJob | None = None  # the running job; None when idle
        self._job_folder: Path | None = None  # the `job` of the running job's `render` (what `tone` names it by)
        self._worker: threading.Thread | None = None
        self._retones: queue.Queue = queue.Queue()  # (job, exposure_EV) for the re-tone worker; None ends it
        self._retoner: threading.Thread | None = None  # the re-tone worker, started by the first re-tone

    def handle(self, line: str) -> bool:
        """Acts on one input line; False after `bye`."""
        try:
            message = _parse(line)
            kind = message.get("type")
            if kind == "bye":
                return False
            if kind == "stop":
                self._stop()
            elif kind == "render":
                self._render(_request(message, self._config), Path(message["job"]))
            elif kind == "tone":
                self._tone(*_tone_request(message))
            else:
                raise _BadMessage(f"unknown message type {kind!r}" if isinstance(kind, str)
                                  else "the message has no string `type`")
        except _BadMessage as error:
            self._out.error("bad-message", str(error))
        return True

    def finish(self) -> bool:
        """Stops a running job and waits for it, so its `done` is written. It ends within TH-05 of the stop, except
        for a first-run GPU kernel compilation inside Start(), which cannot be interrupted. Re-tones still queued are
        dropped; the one in progress gets until TH-05 after the stop to send its `toned`. Returns False when that
        re-tone is still running (see serve's `exit_process`), True when every thread but the caller's is done."""
        stopped_at = time.monotonic()
        with self._state:
            job, worker = self._job, self._worker
        if job is not None:
            job.stop()
        retoner, self._retoner = self._retoner, None  # a later re-tone (tests only) starts a new worker
        if retoner is not None:
            while True:
                try:
                    self._retones.get_nowait()
                except queue.Empty:
                    break
            self._retones.put(None)
        if worker is not None:
            worker.join()
        if retoner is None:
            return True
        retoner.join(max(0.0, stopped_at + self._config.thresholds["TH-05"]["value"] - time.monotonic()))
        return not retoner.is_alive()

    def _stop(self) -> None:
        with self._state:
            if self._job is not None:
                self._job.stop()

    def _render(self, req: RenderRequest, folder: Path) -> None:
        """Starts the job `req` unless one is running; `folder` is the message's `job`, which a `tone` names it by."""
        with self._state:
            if self._job is not None:
                self._out.error("busy", "a render is already running")
                return
            self._job, self._job_folder = RenderJob(req, self._out.send, self._config, self._probe, self._cache), folder
            self._worker = threading.Thread(target=self._work, args=(self._job,), name="render-job")
            self._worker.start()

    def _tone(self, job: str, exposure_ev: float) -> None:
        """`job` naming the running job (the `job` of its `render`, compared as paths): its next previews and its final
        image take the exposure, and nothing is sent (the frames and `done.exposure` say which exposure they have).
        Any other folder goes to the re-tone worker, which answers `toned`. A job that has just ended but has not sent
        its `done` yet still counts as running: its final.png keeps the exposure it had, which `done.exposure` says."""
        with self._state:
            if self._job is not None and self._job_folder == Path(job):
                self._job.set_exposure(exposure_ev)
                return
        if self._retoner is None:  # only this thread starts it
            self._retoner = threading.Thread(target=self._retone_all, name="retone", daemon=True)
            self._retoner.start()
        self._retones.put((job, exposure_ev))

    def _retone_all(self) -> None:
        """The re-tone worker: re-tones one at a time, in the order they were queued, until None. It never dies of an
        error: a re-tone that raises (engine.retone should not) is answered with `image` null and the error."""
        while (request := self._retones.get()) is not None:
            job, exposure_ev = request
            try:
                result = retone(Path(job), exposure_ev, self._config) | {"job": job}
            except Exception as error:
                result = {"type": "toned", "job": job, "image": None, "exposure_EV": exposure_ev,
                          "message": _one_line(f"{job} could not be re-toned: {type(error).__name__}: {error}")}
            try:
                self._out.send(result)
            except OSError:  # the plugin is gone; the main thread sees it as the end of input
                pass
            except Exception as error:  # an answer that is not JSON-able: nothing was written
                try:
                    self._out.send({"type": "toned", "job": job, "image": None, "exposure_EV": exposure_ev,
                                    "message": _one_line(f"the re-tone's answer could not be sent: {error}")})
                except Exception:
                    pass

    def _work(self, job: RenderJob) -> None:
        try:
            result = job.run()
        except Exception as error:  # run() reports a failed job as a result; this is the last resort
            result = {"type": "error", "code": "internal", "message": f"{type(error).__name__}: {error}"}
        with self._state:
            self._job, self._job_folder = None, None  # first, so that nothing below can leave the slot taken
            try:
                self._out.send(result)
            except OSError:  # the plugin is gone; the main thread sees it as the end of input
                pass
            except Exception as error:  # a result that is not JSON-able: json.dumps failed, nothing was written
                try:
                    self._out.error("internal", f"the job's result could not be sent: {type(error).__name__}: {error}")
                except OSError:
                    pass


def _parse(line: str) -> dict:
    try:
        message = json.loads(line)
    except (ValueError, RecursionError) as error:
        raise _BadMessage(f"not a JSON line: {error}") from error
    if not isinstance(message, dict):
        raise _BadMessage("a message is a JSON object")
    return message


def _request(message: dict, config: Config) -> RenderRequest:
    """The job a `render` message asks for; _BadMessage for a missing or invalid field."""
    job, scene = _job(message), _text(message, "scene")
    device = message.get("device")
    if device is not None and device not in DEVICES:
        raise _BadMessage(f"render: device must be one of {', '.join(DEVICES)}, not {device!r}")
    preset = message.get("preset")
    if preset is not None and (not isinstance(preset, str) or preset not in config.tunables["presets"]):
        raise _BadMessage(f"render: preset must be one of {', '.join(sorted(config.tunables['presets']))}, "
                          f"not {preset!r}")
    denoise = message.get("denoise")
    if denoise is not None and not isinstance(denoise, bool):
        raise _BadMessage(f"render: denoise must be true or false, not {denoise!r}")
    return RenderRequest(Path(job) / scene, device, preset, denoise)  # absent device, denoise: the JSON's (R19)


def _tone_request(message: dict) -> tuple[str, float]:
    """(job folder, exposure) of a `tone` message; _BadMessage for a missing or invalid field. The exposure is a JSON
    number in the range the schema allows for imagePipeline.exposure_EV."""
    job = _job(message)
    exposure = message.get("exposure_EV")
    low, high = exposure_range()
    if isinstance(exposure, bool) or not isinstance(exposure, (int, float)) or not low <= exposure <= high:
        raise _BadMessage(f"tone: exposure_EV must be a number from {low} to {high}, not {exposure!r}")
    return job, float(exposure)


def _job(message: dict) -> str:
    """The message's `job`: an absolute path (ruling R13)."""
    job = _text(message, "job")
    if not Path(job).is_absolute():
        raise _BadMessage(f"{message['type']}: job must be an absolute path, not {job!r}")
    return job


def _one_line(text: str) -> str:
    return " ".join(text.splitlines())


def _text(message: dict, name: str) -> str:
    value = message.get(name)
    if not isinstance(value, str) or not value:
        raise _BadMessage(f"{message['type']}: {name} must be a non-empty string")
    return value
