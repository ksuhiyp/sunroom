# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Protocol v1 (design section 6.3): one JSON object per line over stdin and stdout, UTF-8, `\\n`.

The renderer sends `hello` first, then answers the plugin's messages:

    render {job, scene, device?, preset?, denoise?}  -> status, frame..., then done or error (one job at a time)
                                                         device and denoise override the package JSON's
                                                         quality.device and quality.denoise only when present (R19)
    stop                                             -> the running job ends with `done` (stopped); idle: ignored
    tone {job, exposure_EV}                          -> the `job` of the running job's `render`: its next previews and
                                                         its final image take the exposure, nothing is sent; any other
                                                         folder: re-toned from its final.npz (engine.retone), `toned`
    bye, or end of input                             -> stop a running job, let its `done` go out, exit 0

`job` is the job folder, an absolute path, and `scene` the JSON file name in it; the package path is their join, and
no path is ever opened relative to the working directory (ruling R13: the rule outlived the PLY mesh files that
needed it). An unparseable line or a malformed message gets `error bad-message` (ruling R7) and the loop goes on; a
`render` while a job runs gets `error busy` and the job continues. A well-formed `tone` is never an `error`: a folder
that cannot be re-toned gets `toned` with `image` null and a message. `toned.job` is the request's `job` as sent, so
the plugin matches the answer to its request by it.

A `tone` is for the running job when its `job` is the path the job's `render` named (compared as paths, so another
spelling of the same folder matches); the job's outputs may then lie in a subfolder, if `render`'s `scene` had one. A
re-tone runs on the main thread, while a job may render on its worker thread: it only reads final.npz and writes
final.png of another folder. At 1024 x 768 it takes about 0.75 s in all (measured in WSL under load: about 0.1 s of
toning, the rest mostly the PNG write), and other messages, `stop` included, wait for it.

The server keeps the last scene a job built (one `scene_cache.SceneCache` for the whole session) and hands it to every
job, so a package whose scene is unchanged is not loaded again. Jobs run one at a time, each on its own worker thread
but only after the previous one has written its result, so the cache needs no lock of its own.

The main thread only reads stdin, so `stop` works while a job renders on its worker thread. Every stdout write goes
through one lock and is flushed per line. A job is over, for `render`, when its `done` or `error` is written: the
worker clears the job and writes the result under one lock, so a `render` sent on receipt of `done` is never `busy`.
A result that cannot be written as JSON is replaced by `error internal`, so a job always ends with a message.
"""
import json
import threading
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
    """The protocol stream. One lock for every writer (main thread, worker thread, the job's `emit`), one flush per
    line. `send` raises OSError when the stream is broken."""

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


def hello(probe: Probe) -> dict:
    return {"type": "hello", "protocol": PROTOCOL, "renderer": __version__, "luxcore": probe.luxcore,
            "devices": [{"name": device.name, "type": device.type, "vramMB": device.vram_mb, "driver": device.driver}
                        for device in probe.devices],
            "optix": probe.optix, "notes": probe.notes}


def serve(stdin: TextIO, stdout: TextIO) -> int:
    """Runs the protocol until `bye` or the end of `stdin`; returns the process exit code: 0 for those, 1 when the
    start-up probe failed or a pipe broke (the plugin is gone). `stdout` must be a stream that only protocol lines
    are written to (`__main__.protocol_stdout`); `stdin` must decode UTF-8."""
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
        return 0
    except OSError:
        return 1
    finally:
        server.finish()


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

    def finish(self) -> None:
        """Stops a running job and waits for it, so its `done` is written. It ends within TH-05 of the stop, except
        for a first-run GPU kernel compilation inside Start(), which cannot be interrupted."""
        with self._state:
            job, worker = self._job, self._worker
        if job is not None:
            job.stop()
        if worker is not None:
            worker.join()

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
        Any other folder is re-toned here, and `toned` is sent. A job that has just ended but has not sent its `done`
        yet still counts as running: its final.png keeps the exposure it had, which `done.exposure` says."""
        with self._state:
            if self._job is not None and self._job_folder == Path(job):
                self._job.set_exposure(exposure_ev)
                return
        # Outside the lock, so that a running job's `done` is not held up; only this thread starts jobs
        self._out.send(retone(Path(job), exposure_ev, self._config) | {"job": job})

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


def _text(message: dict, name: str) -> str:
    value = message.get(name)
    if not isinstance(value, str) or not value:
        raise _BadMessage(f"{message['type']}: {name} must be a non-empty string")
    return value
