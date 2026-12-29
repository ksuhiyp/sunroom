# SPDX-License-Identifier: Apache-2.0
# Copyright (C) 2026 Suhayb.
"""Protocol v1 over stdin/stdout (AC-04-1, AC-07-1, AC-09-1): the renderer is spawned as `python -m sunroom_render`
and talked to line by line. Every read has a timeout, so a hang fails the test instead of blocking the suite."""
import io
import json
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
import tomllib
from pathlib import Path

import numpy as np
import pyluxcore
import pytest
from PIL import Image

import fixturegen
import sunroom_render
from sunroom_render import devices, engine, protocol, tone, vram_check
from sunroom_render.config import load_config
from sunroom_render.devices import DeviceInfo, Probe
from sunroom_render.linear_image import LinearImage

CONFIG = load_config()
RENDERER_VERSION = "0.15.1"  # 0.15.1: the licence and notices in the zips, no code change (P3-6); 0.15.0: the `driver-too-old` error (BL-232); 0.14.0: on Windows LuxCore's kernel cache is under %LOCALAPPDATA%\\Sunroom\\cache (BL-033); 0.13.0: Plan P3-3: the VRAM check and `too-large`, `stopping` and `finishing`, `error.memory` (BL-051); 0.12.0: a double-sided coated material is coated on both faces, the reversed copy (MT1, P2-10 Task 6b); 0.11.2: tone.referenceLuminance 163.38, re-measured on the 2.8 sky (Suhayb, 13 Dec 2026); 0.11.1: the sky turbidity note for the cited sun is in renderer.log, not in done.notes (BL-165); 0.11.0: the window view's own exposure and the glass's reflection over the painted sky, window glass id 4245 (EX2, MT7); 0.10.4: render --sky-light physical, tools only (BL-165); 0.10.3: the ground tiled at load, kept 1 mm under the floor (geometry.groundTile_m, BL-115); 0.10.2: the ground drawn geometry.groundGap_m under the floor, 3 cm (BL-115); 0.10.1: render --light-groups, tools only (BL-115); 0.10.0: by day W follows the total light, glass left out (BL-157, BL-158); 0.9.0: the settings review's defaults and the wall cap (BL-135, BL-130); 0.8.2: render --tunables and --seed, tools only; 0.8.1: render --dark-glow (BL-089); 0.8.0: Plan 7's lenses
TH02 = CONFIG.thresholds["TH-02"]["value"]  # hello time limit, s
TH05 = CONFIG.thresholds["TH-05"]["value"]  # stop latency, s
READ_TIMEOUT_S = 60  # test slack: longest wait for any one line (the longest quiet period is a CPU render's start)
EXIT_TIMEOUT_S = 2  # `bye` -> exit code 0 within this (brief)
EXIT_SLACK_S = 1.0  # test slack on TH-05 for a stopped job's `done` plus the process exit
SHORT_RENDER = {"haltSamples": None, "haltTime_s": 3}  # a render that outlasts the second `render` message (R3)
LONG_RENDER = {"haltSamples": None, "haltTime_s": 3600}  # never reached: the tests stop these renders (R3)
PROJECT = Path(__file__).resolve().parents[1] / "pyproject.toml"
HELLO_KEYS = {"type", "protocol", "renderer", "luxcore", "devices", "optix", "notes"}
DEVICE_KEYS = {"name", "type", "vramMB", "driver"}
ENDS = ("done", "error")


class Renderer:
    """A renderer process. A thread reads its stdout into a queue; `send` writes one message line."""

    def __init__(self, stderr_path: Path, env: dict | None = None):
        self.started = time.monotonic()
        self._stderr = open(stderr_path, "wb")
        self.process = subprocess.Popen([sys.executable, "-m", "sunroom_render"], stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, stderr=self._stderr, env={**os.environ, **(env or {})})
        self.lines: queue.Queue = queue.Queue()
        self.last_at = self.started  # when the last message returned by `next` arrived
        self.stderr_path = stderr_path
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        for raw in self.process.stdout:
            self.lines.put((time.monotonic(), raw))
        self.lines.put((time.monotonic(), None))  # end of stdout

    def next(self, timeout: float = READ_TIMEOUT_S) -> dict:
        """The next message. Every stdout line must be one JSON object that ends in a newline and has a `type`."""
        try:
            at, raw = self.lines.get(timeout=timeout)
        except queue.Empty:
            pytest.fail(f"no line within {timeout} s; stderr:\n{self._stderr_text()}")
        assert raw is not None, f"stdout closed; stderr:\n{self._stderr_text()}"
        assert raw.endswith(b"\n"), raw
        message = json.loads(raw.decode("utf-8"))
        assert isinstance(message, dict) and "type" in message, message
        self.last_at = at
        return message

    def until(self, *kinds: str, timeout: float = READ_TIMEOUT_S) -> list[dict]:
        """Every message up to and including the first of one of `kinds`."""
        seen = []
        while True:
            seen.append(self.next(timeout))
            if seen[-1]["type"] in kinds:
                return seen

    def send(self, message: dict) -> None:
        self.send_raw(json.dumps(message, ensure_ascii=False))

    def send_raw(self, text: str) -> None:
        self.process.stdin.write((text + "\n").encode("utf-8"))
        self.process.stdin.flush()

    def exit_code(self, timeout: float) -> int:
        try:
            return self.process.wait(timeout)
        except subprocess.TimeoutExpired:
            pytest.fail(f"still running {timeout} s after the last message; stderr:\n{self._stderr_text()}")

    def _stderr_text(self) -> str:
        self._stderr.flush()
        return self.stderr_path.read_text(encoding="utf-8", errors="replace")

    def close(self) -> None:
        if self.process.poll() is None:
            self.process.kill()
        self.process.wait()
        self.process.stdin.close()
        self.process.stdout.close()
        self._stderr.close()


@pytest.fixture
def start(tmp_path):
    """`start(env=None)`: a renderer process whose hello has not been read; killed at the end of the test."""
    renderers = []

    def make(env=None) -> Renderer:
        renderers.append(Renderer(tmp_path / f"stderr-{len(renderers)}.log", env))
        return renderers[-1]

    yield make
    for renderer in renderers:
        renderer.close()


@pytest.fixture
def renderer(start):
    """A renderer that has said hello."""
    process = start()
    assert process.next()["type"] == "hello"
    return process


def package(folder, quality=None, **fixture):
    """The fixture package in `folder`; `quality` replaces fields of the JSON's quality block (ruling R3)."""
    path = fixturegen.make_package(folder, **fixture)
    if quality:
        render = json.loads(path.read_text(encoding="utf-8"))
        render["quality"].update(quality)
        path.write_text(json.dumps(render), encoding="utf-8")
    return path


def render_message(path: Path, **fields) -> dict:
    """The `render` message for the package at `path`: its job folder and JSON file name."""
    return {"type": "render", "job": str(path.parent), "scene": path.name, "device": "cpu", **fields}


def test_hello_first_within_th02(start):
    """AC-04-1: the device line the dialog shows comes from `hello`, sent first, soon after the process starts."""
    process = start()
    hello = process.next()
    assert process.last_at - process.started <= TH02
    assert set(hello) == HELLO_KEYS
    assert hello["type"] == "hello" and hello["protocol"] == 1
    assert hello["luxcore"] == pyluxcore.Version()
    assert hello["renderer"] == RENDERER_VERSION == sunroom_render.__version__
    assert hello["renderer"] == tomllib.loads(PROJECT.read_text(encoding="utf-8"))["project"]["version"]
    assert isinstance(hello["optix"], bool)
    assert isinstance(hello["notes"], list)
    assert hello["devices"] or hello["notes"]  # without a CUDA GPU, a note says why renders use the CPU
    for device in hello["devices"]:
        assert set(device) == DEVICE_KEYS
        assert device["type"] == "CUDA_GPU" and device["vramMB"] > 0


def test_render_then_done(tmp_path, renderer):
    """AC-04-1, AC-09-1: `render` -> `status` (loading), at least one `frame`, then `done`."""
    folder = tmp_path / "job"
    renderer.send(render_message(package(folder)))
    messages = renderer.until(*ENDS)
    assert (messages[0]["type"], messages[0]["phase"]) == ("status", "loading")
    assert any(message["type"] == "frame" for message in messages)
    done = messages[-1]
    assert done["type"] == "done", done
    assert done["stopped"] is False and done["device"] == "cpu" and done["samples"] >= 1
    assert done["images"] == {"png": str(folder / "final.png"), "exr": str(folder / "final.exr")}
    assert (folder / "final.png").is_file() and (folder / "final.exr").is_file()


def test_stdout_carries_only_protocol_lines(tmp_path, start):
    """Native code that prints (OIDN does, when OIDN_VERBOSE asks it to) must not reach stdout: `next` fails on any
    line that is not a JSON object, and denoising is on, so OIDN ran."""
    process = start({"OIDN_VERBOSE": "1"})
    assert process.next()["type"] == "hello"
    process.send(render_message(package(tmp_path / "job")))
    done = process.until(*ENDS)[-1]
    assert done["type"] == "done", done
    assert done["times"]["denoise_s"] > 0
    process.send({"type": "bye"})
    assert process.exit_code(EXIT_TIMEOUT_S) == 0


def test_job_folder_with_spaces_and_unicode(tmp_path, start):
    """Review focus 1: the job folder arrives as UTF-8 on stdin whatever the process's locale encoding is (on Windows
    it is a legacy code page), and its paths leave as JSON."""
    process = start({"PYTHONIOENCODING": "cp1252"})
    assert process.next()["type"] == "hello"
    folder = tmp_path / "jöb Ω 1"
    process.send(render_message(package(folder)))
    messages = process.until(*ENDS)
    done = messages[-1]
    assert done["type"] == "done", done
    assert done["images"]["png"] == str(folder / "final.png")
    assert (folder / "final.png").is_file() and (folder / "renderer.log").is_file()
    assert [m["image"] for m in messages if m["type"] == "frame"][0] == str(folder / "preview.png")


def test_render_without_device_and_denoise_follows_the_json(tmp_path, renderer):
    """R19: the JSON's quality.device and quality.denoise are the defaults; `device` and `denoise` in the message
    override them only when present."""
    from_json = {"device": "cpu", "denoise": False}
    path = package(tmp_path / "a", from_json)
    renderer.send({"type": "render", "job": str(path.parent), "scene": path.name})
    done = renderer.until(*ENDS)[-1]
    assert done["type"] == "done", done
    assert done["device"] == "cpu" and done["times"]["denoise_s"] == 0
    assert not any("CUDA" in note for note in done["notes"])  # `auto` without a GPU would say so
    path = package(tmp_path / "b", from_json)
    renderer.send({"type": "render", "job": str(path.parent), "scene": path.name, "denoise": True})
    done = renderer.until(*ENDS)[-1]
    assert done["type"] == "done", done
    assert done["times"]["denoise_s"] > 0


def test_absent_device_and_denoise_stay_absent_in_the_request():
    """R19: the protocol does not fill in defaults, so the engine can take them from the JSON."""
    message = {"type": "render", "job": str(Path.cwd()), "scene": "a.json"}
    absent = protocol._request(message, CONFIG)
    assert (absent.device, absent.denoise) == (None, None)
    given = protocol._request({**message, "device": "gpu", "denoise": False}, CONFIG)
    assert (given.device, given.denoise) == ("gpu", False)


def test_render_while_busy(tmp_path, renderer):
    """Review focus 4: a second `render` gets `error busy`, does nothing else, and the first job still ends in `done`."""
    first, second = tmp_path / "first", tmp_path / "second"
    renderer.send(render_message(package(first, SHORT_RENDER)))
    assert renderer.until("frame")[-1]["type"] == "frame"  # the first job is rendering
    renderer.send(render_message(package(second)))
    messages = renderer.until("error", "done")
    assert messages[-1]["type"] == "error" and messages[-1]["code"] == "busy", messages[-1]
    assert isinstance(messages[-1]["message"], str)
    done = renderer.until(*ENDS)[-1]
    assert done["type"] == "done", done
    assert done["stopped"] is False
    assert done["images"]["png"] == str(first / "final.png")
    assert not (second / "renderer.log").exists()  # the second job never started


def test_two_renders_of_one_package_share_the_scene(tmp_path, renderer):
    """AC-40-2: the process keeps the scene of the last job. The same package sent again from another job folder is
    not loaded again: its first `status` is `reusing`, its `done` says `sceneReused`."""
    first = package(tmp_path / "first")
    shutil.copytree(tmp_path / "first", tmp_path / "second")
    renderer.send(render_message(first))
    messages = renderer.until(*ENDS)
    assert (messages[0]["type"], messages[0]["phase"]) == ("status", "loading")
    assert messages[-1]["type"] == "done" and messages[-1]["sceneReused"] is False, messages[-1]
    renderer.send(render_message(tmp_path / "second" / first.name))
    messages = renderer.until(*ENDS)
    assert (messages[0]["type"], messages[0]["phase"]) == ("status", "reusing")
    assert messages[-1]["type"] == "done" and messages[-1]["sceneReused"] is True, messages[-1]
    assert messages[-1]["images"]["png"] == str(tmp_path / "second" / "final.png")


def test_next_render_right_after_done(tmp_path, renderer):
    """A render sent as soon as `done` arrives is not `busy`: the job is over when its `done` is written."""
    for name in ("a", "b", "c"):
        renderer.send(render_message(package(tmp_path / name)))
        done = renderer.until(*ENDS)[-1]
        assert done["type"] == "done", done


def test_stop_when_idle_is_ignored(renderer):
    """Review focus 4: `stop` with no job writes nothing; the message after it gets the next (and only) line."""
    renderer.send({"type": "stop"})
    renderer.send_raw("not json")
    reply = renderer.next()
    assert (reply["type"], reply["code"]) == ("error", "bad-message")


def test_garbage_line(tmp_path, renderer):
    """R7, review focus 4: an unparseable line gets `error bad-message`, and the loop goes on."""
    renderer.send_raw("not json")
    reply = renderer.next()
    assert (reply["type"], reply["code"]) == ("error", "bad-message")
    assert isinstance(reply["message"], str)
    renderer.send(render_message(package(tmp_path / "job")))
    assert renderer.until(*ENDS)[-1]["type"] == "done"


@pytest.mark.parametrize("line", [
    "[1, 2]", "3", '"render"', "{}", '{"type": 3}', '{"type": "nope"}', '{"type": "hello"}',
    '{"type": "render"}',  # no job, no scene
    '{"type": "render", "job": "/x", "scene": "a.json", "device": "tpu"}',
    '{"type": "render", "job": "/x", "scene": "a.json", "preset": "nonexistent"}',
    '{"type": "render", "job": "/x", "scene": "a.json", "denoise": "yes"}',
    '{"type": "render", "job": "/x", "scene": "a.json", "denoise": 1}',
    '{"type": "render", "job": "/x", "scene": 3}',
    '{"type": "render", "job": 3, "scene": "a.json"}',
    '{"type": "render", "job": "", "scene": "a.json"}',
    '{"type": "render", "job": "relative/folder", "scene": "a.json"}',  # R13: job folders are absolute (the renderer
    # opens nothing relative to its working directory)
    '{"type": "render", "job": "/x", "scene": ""}',
    '{"type": "tone", "exposure_EV": 0}',  # no job
    '{"type": "tone", "job": "", "exposure_EV": 0}',
    '{"type": "tone", "job": "relative/folder", "exposure_EV": 0}',  # absolute, as for `render` (R13)
    '{"type": "tone", "job": "/x"}',  # no exposure
    '{"type": "tone", "job": "/x", "exposure_EV": null}',
    '{"type": "tone", "job": "/x", "exposure_EV": "1"}',
    '{"type": "tone", "job": "/x", "exposure_EV": true}',
    '{"type": "tone", "job": "/x", "exposure_EV": NaN}',
    '{"type": "tone", "job": "/x", "exposure_EV": 20.5}',  # the schema's range for imagePipeline.exposure_EV
    '{"type": "tone", "job": "/x", "exposure_EV": -21}',
])
def test_malformed_messages_get_bad_message(tmp_path, renderer, line):
    """R7: missing or invalid fields and unknown types get `error bad-message`, no job starts, the loop goes on."""
    renderer.send_raw(line)
    reply = renderer.next()
    assert (reply["type"], reply["code"]) == ("error", "bad-message"), reply
    renderer.send(render_message(package(tmp_path / "job")))
    assert [m["type"] for m in renderer.until(*ENDS)][0] == "status"  # a later render still works, from its start


def test_missing_scene_is_a_bad_scene_error_and_the_loop_goes_on(tmp_path, renderer):
    """A job that fails ends with `error` instead of `done`, and the renderer is idle again."""
    renderer.send({"type": "render", "job": str(tmp_path / "nowhere"), "scene": "room.sh3d_render.json",
                   "device": "cpu"})
    messages = renderer.until(*ENDS)
    assert messages[-1]["type"] == "error" and messages[-1]["code"] == "bad-scene", messages
    renderer.send(render_message(package(tmp_path / "job")))
    assert renderer.until(*ENDS)[-1]["type"] == "done"


TONE_EV = 1.5  # the brightness offset the tone tests ask for


def png_rgb(path):
    with Image.open(path) as image:
        return np.asarray(image.convert("RGB"))


def toned_npz(folder, exposure_ev):
    """The job's final.npz toned at `exposure_ev`: what its final.png holds after a re-tone."""
    return tone.display(LinearImage.load(folder / "final.npz"), exposure_ev, CONFIG.tunables)[0]


def test_tone_for_the_running_job_changes_its_frames_and_sends_no_toned(tmp_path, renderer):
    """AC-31-2: `tone` naming the running job's folder sets the exposure of its next previews and of its final image,
    and nothing answers it: the frames say which exposure they have."""
    path = package(tmp_path / "long", LONG_RENDER)
    renderer.send(render_message(path))
    before = renderer.until("frame")
    renderer.send({"type": "tone", "job": str(path.parent), "exposure_EV": TONE_EV})
    after = renderer.until("frame") + renderer.until("frame")
    renderer.send({"type": "stop"})
    after += renderer.until(*ENDS)
    assert [m["exposure_EV"] for m in before if m["type"] == "frame"] == [0]
    exposures = [m["exposure_EV"] for m in after if m["type"] == "frame"]
    assert exposures[-1] == TONE_EV and exposures == sorted(exposures), exposures  # a frame on its way may have 0
    assert "toned" not in [m["type"] for m in before + after]
    done = after[-1]
    assert done["type"] == "done" and done["exposure"]["exposure_EV"] == TONE_EV, done


def test_tone_for_a_finished_job_answers_toned_with_the_image(tmp_path, renderer):
    """AC-31-2: `tone` naming a finished job's folder is answered with `toned`: final.png re-toned from final.npz,
    without rendering. It works while another job runs too, and leaves that job's exposure alone. Job folders may hold
    any character."""
    folder = tmp_path / "jöb Ω 1"
    renderer.send(render_message(package(folder)))
    assert renderer.until(*ENDS)[-1]["type"] == "done"
    renderer.send({"type": "tone", "job": str(folder), "exposure_EV": TONE_EV})
    assert renderer.next() == {"type": "toned", "job": str(folder), "image": str(folder / "final.png"),
                               "exposure_EV": TONE_EV, "message": None}
    assert np.array_equal(png_rgb(folder / "final.png"), toned_npz(folder, TONE_EV))
    renderer.send(render_message(package(tmp_path / "running", LONG_RENDER)))
    messages = renderer.until("frame")
    renderer.send({"type": "tone", "job": str(folder), "exposure_EV": -TONE_EV})
    messages += renderer.until("toned")
    toned = messages[-1]
    assert (toned["job"], toned["image"], toned["exposure_EV"]) == (str(folder), str(folder / "final.png"), -TONE_EV)
    assert np.array_equal(png_rgb(folder / "final.png"), toned_npz(folder, -TONE_EV))
    messages += renderer.until("frame")
    renderer.send({"type": "stop"})
    messages += renderer.until(*ENDS)
    assert messages[-1]["type"] == "done" and messages[-1]["exposure"]["exposure_EV"] == 0, messages[-1]
    assert {m["exposure_EV"] for m in messages if m["type"] == "frame"} == {0}


def test_tone_for_a_folder_without_a_job_answers_toned_without_an_image(tmp_path, renderer):
    """Review focus 3: a well-formed `tone` is never an `error`. A folder that is gone (pruned by keep-5) gets `toned`
    with `image` null and a message naming the folder."""
    folder = tmp_path / "pruned"
    renderer.send({"type": "tone", "job": str(folder), "exposure_EV": 0})
    toned = renderer.next()
    assert (toned["type"], toned["job"], toned["image"], toned["exposure_EV"]) == ("toned", str(folder), None, 0)
    assert str(folder) in toned["message"]


def test_tone_names_the_running_job_by_the_job_of_its_render(tmp_path, renderer):
    """A `tone` is for the running job when its `job` is the one the job's `render` named, also when `render`'s
    `scene` lies in a subfolder (the outputs then go there): the frames take the exposure and no `toned` comes."""
    job = tmp_path / "job"
    path = package(job / "sub", LONG_RENDER)
    renderer.send({"type": "render", "job": str(job), "scene": f"sub/{path.name}", "device": "cpu"})
    messages = renderer.until("frame")
    renderer.send({"type": "tone", "job": str(job), "exposure_EV": TONE_EV})
    messages += renderer.until("frame") + renderer.until("frame")
    renderer.send({"type": "stop"})
    messages += renderer.until(*ENDS)
    assert "toned" not in [m["type"] for m in messages]
    assert [m for m in messages if m["type"] == "frame"][-1]["exposure_EV"] == TONE_EV
    assert messages[-1]["type"] == "done" and messages[-1]["exposure"]["exposure_EV"] == TONE_EV, messages[-1]
    assert messages[-1]["images"]["png"] == str(job / "sub" / "final.png")


RETONE_SIZE = (768, 1024)  # height, width: a re-tone at the size of TH-35 (1024 x 768)


def smooth_npz(folder, size=RETONE_SIZE):
    """A final.npz in `folder` of a smooth gradient (as a render is, for the PNG encoder), `size` = (height, width)."""
    folder.mkdir(parents=True, exist_ok=True)
    rows, columns = np.mgrid[0:size[0], 0:size[1]].astype(np.float32)
    radiance = np.repeat(((rows + columns) / sum(size))[..., None], 3, axis=2)
    LinearImage(np.ascontiguousarray(radiance), None, None, "auto").save(folder / "final.npz")


def test_a_stop_right_after_a_retone_ends_the_running_job_within_th05(tmp_path, renderer):
    """AC-07-1, ruling R19: a re-tone runs on the re-tone worker, not on the thread that reads `stop`. A `tone` for a
    finished job's folder (a 1024 x 768 image) followed at once by `stop` ends the running job with `done` within
    TH-05 of the stop, however long the re-tone takes; its `toned` comes too, before or after the `done`."""
    finished = tmp_path / "finished"
    smooth_npz(finished)
    renderer.send(render_message(package(tmp_path / "long", LONG_RENDER)))
    assert renderer.until("frame")[-1]["type"] == "frame"
    renderer.send({"type": "tone", "job": str(finished), "exposure_EV": TONE_EV})
    stopped_at = time.monotonic()
    renderer.send({"type": "stop"})
    messages = renderer.until(*ENDS)
    done_after_s = renderer.last_at - stopped_at
    if "toned" not in [m["type"] for m in messages]:
        messages += renderer.until("toned")
    assert done_after_s <= TH05, done_after_s
    done = next(m for m in messages if m["type"] in ENDS)
    assert done["type"] == "done" and done["stopped"] is True, done
    toned = [m for m in messages if m["type"] == "toned"]
    assert len(toned) == 1 and toned[0]["image"] == str(finished / "final.png"), toned


LARGE_RETONE_SIZE = (3072, 4096)  # height, width: noise this large re-tones for several seconds, well past TH-05
RETONE_UNDER_WAY_S = 0.3  # `bye` this long after the `tone`: the re-tone is then in progress


@pytest.mark.parametrize("how", ["bye", "eof", "bye-while-rendering"])
def test_bye_during_a_long_retone_exits_zero_within_th05(tmp_path, renderer, how):
    """AC-07-1 (review, fix round 3): `bye` or the end of input while a re-tone is in progress that outlasts TH-05 (a
    large image) ends the process with exit code 0 within TH-05 plus slack, after a running job's `done`. Before the
    fix, Python's shutdown tore the re-tone's daemon thread down inside NumPy or Pillow and the process died with
    SIGSEGV (exit -11). Every line that came out is whole."""
    folder = tmp_path / "large"
    folder.mkdir()
    radiance = np.random.default_rng(31).random((*LARGE_RETONE_SIZE, 3), dtype=np.float32)  # the PNG encoder's worst
    LinearImage(radiance, None, None, "auto").save(folder / "final.npz")
    del radiance
    if how == "bye-while-rendering":
        renderer.send(render_message(package(tmp_path / "long", LONG_RENDER)))
        assert renderer.until("frame")[-1]["type"] == "frame"
    renderer.send({"type": "tone", "job": str(folder), "exposure_EV": 0})
    time.sleep(RETONE_UNDER_WAY_S)
    asked_at = time.monotonic()
    if how == "eof":
        renderer.process.stdin.close()
    else:
        renderer.send({"type": "bye"})
    assert renderer.exit_code(TH05 + EXIT_SLACK_S) == 0
    assert time.monotonic() - asked_at <= TH05 + EXIT_SLACK_S
    after = []
    while (line := renderer.lines.get(timeout=1)[1]) is not None:  # what came out before the exit, every line whole
        assert line.endswith(b"\n"), line
        message = json.loads(line)
        after.append(message["type"] if message["type"] != "status" else f"status {message['phase']}")
    assert set(after) <= {"frame", "status stopping", "toned", "done"}, after  # P3-3: the stopped job's `stopping`
    if how == "bye-while-rendering":
        assert "done" in after, after  # the job's `done` went out before the exit


def test_two_tones_for_one_folder_are_answered_in_order(tmp_path, renderer):
    """Ruling R19: re-tones run one at a time, in the order they came. Two `tone`s for one finished folder, back to
    back, get two `toned`s in that order, and final.png is the second one's image."""
    folder = tmp_path / "finished"
    smooth_npz(folder)
    renderer.send({"type": "tone", "job": str(folder), "exposure_EV": TONE_EV})
    renderer.send({"type": "tone", "job": str(folder), "exposure_EV": -TONE_EV})
    answers = [renderer.next(), renderer.next()]
    assert [(m["type"], m["exposure_EV"], m["image"]) for m in answers] == \
        [("toned", TONE_EV, str(folder / "final.png")), ("toned", -TONE_EV, str(folder / "final.png"))]
    assert np.array_equal(png_rgb(folder / "final.png"), toned_npz(folder, -TONE_EV))


def test_stop_while_rendering(tmp_path, renderer):
    """AC-07-1: `stop` during a render ends it with `done` (stopped) within TH-05; the process stays for the next job."""
    renderer.send(render_message(package(tmp_path / "long", LONG_RENDER)))
    assert renderer.until("frame")[-1]["type"] == "frame"
    stopped_at = time.monotonic()
    renderer.send({"type": "stop"})
    done = renderer.until(*ENDS)[-1]
    assert renderer.last_at - stopped_at <= TH05
    assert done["type"] == "done" and done["stopped"] is True, done
    renderer.send(render_message(package(tmp_path / "next")))
    assert renderer.until(*ENDS)[-1]["stopped"] is False


def test_bye_exits_zero(renderer):
    renderer.send({"type": "bye"})
    assert renderer.exit_code(EXIT_TIMEOUT_S) == 0
    assert renderer.lines.get(timeout=1)[1] is None  # nothing but the end of stdout


def test_end_of_input_exits_zero_like_bye(renderer):
    renderer.process.stdin.close()
    assert renderer.exit_code(EXIT_TIMEOUT_S) == 0


@pytest.mark.parametrize("how", ["bye", "eof"])
def test_bye_or_eof_while_rendering_stops_the_job_and_writes_its_done(tmp_path, renderer, how):
    """`bye` (or the plugin closing stdin) during a render: the job is stopped, its `done` is written, exit code 0."""
    renderer.send(render_message(package(tmp_path / "long", LONG_RENDER)))
    assert renderer.until("frame")[-1]["type"] == "frame"
    asked_at = time.monotonic()
    if how == "bye":
        renderer.send({"type": "bye"})
    else:
        renderer.process.stdin.close()
    done = renderer.until(*ENDS)[-1]
    assert done["type"] == "done" and done["stopped"] is True, done
    assert renderer.exit_code(TH05 + EXIT_SLACK_S) == 0
    assert time.monotonic() - asked_at <= TH05 + EXIT_SLACK_S


# In-process tests of the thread discipline, with a job that does no rendering: the races they pin are too narrow to hit
# reliably through a pipe.
WRITE_S = 0.3  # how long the fake stdout takes to write a `done`; also the fake job's run time and wind-down time


class FakeJob:
    """Stands in for RenderJob: runs for WRITE_S or until stopped; once stopped it takes WRITE_S to wind down."""

    def __init__(self, req, emit, config, probe, cache):
        self.stopped = threading.Event()

    def stop(self):
        self.stopped.set()

    def run(self):
        if self.stopped.wait(WRITE_S):
            time.sleep(WRITE_S)
        return {"type": "done", "stopped": self.stopped.is_set()}


class SlowOut:
    """The protocol stream's `send` and `error`, recording messages; a `done` takes WRITE_S to write."""

    def __init__(self):
        self.sent = []
        self.writing_done = threading.Event()

    def send(self, message):
        if message["type"] == "done":
            self.writing_done.set()
            time.sleep(WRITE_S)
        self.sent.append(message)

    def error(self, code, message):
        self.sent.append({"type": "error", "code": code, "message": message})


def test_render_while_the_done_is_being_written_is_not_busy(tmp_path, monkeypatch):
    """The job is over when its `done` is written, not a moment later: a `render` that arrives while the worker is
    still writing `done` waits for that write instead of getting `busy`."""
    monkeypatch.setattr(protocol, "RenderJob", FakeJob)
    out = SlowOut()
    server = protocol._Server(out, CONFIG, None)
    message = json.dumps({"type": "render", "job": str(tmp_path), "scene": "a.json"})
    server.handle(message)
    assert out.writing_done.wait(READ_TIMEOUT_S)
    server.handle(message)
    server.finish()
    assert [m["type"] for m in out.sent] == ["done", "done"], out.sent


def test_serve_returns_only_after_the_running_jobs_done_is_written(tmp_path, monkeypatch):
    """End of input behaves like `bye`: the job is stopped and `serve` waits for its `done`."""
    monkeypatch.setattr(protocol, "RenderJob", FakeJob)
    stdin = io.StringIO(json.dumps({"type": "render", "job": str(tmp_path), "scene": "a.json"}) + "\n")
    stdout = io.StringIO()
    assert protocol.serve(stdin, stdout) == 0
    sent = [json.loads(line) for line in stdout.getvalue().splitlines()]
    assert [m["type"] for m in sent] == ["hello", "done"]
    assert sent[-1]["stopped"] is True


class ResultJob:
    """Stands in for RenderJob: ends at once with the result its class attribute `result` holds."""

    result: dict = {}

    def __init__(self, req, emit, config, probe, cache):
        pass

    def stop(self):
        pass

    def run(self):
        return type(self).result


def circular_result() -> dict:
    result = {"type": "done"}
    result["self"] = result  # json.dumps raises ValueError
    return result


def render_and_wait(server, tmp_path) -> None:
    server.handle(json.dumps({"type": "render", "job": str(tmp_path), "scene": "a.json"}))
    server.finish()  # waits for the worker


@pytest.mark.parametrize("result", [{"type": "done", "notes": {"a set is not JSON"}}, circular_result()],
                         ids=["set", "circular"])
def test_an_unsendable_result_becomes_error_internal_and_the_next_render_is_accepted(tmp_path, monkeypatch, result):
    """The worker's last duty is to send the job's result. If that raises anything but OSError (a result that is not
    JSON-able, say), the client still gets a message that ends the job, `error internal`, and the job slot is free: the
    next `render` is accepted instead of `busy`."""
    monkeypatch.setattr(protocol, "RenderJob", ResultJob)
    stream = io.StringIO()
    server = protocol._Server(protocol._Out(stream), CONFIG, None)
    ResultJob.result = result
    render_and_wait(server, tmp_path)
    ResultJob.result = {"type": "done", "stopped": False}
    render_and_wait(server, tmp_path)
    sent = [json.loads(line) for line in stream.getvalue().splitlines()]
    assert [m["type"] for m in sent] == ["error", "done"], sent  # no `busy`, nothing else
    assert sent[0]["code"] == "internal" and isinstance(sent[0]["message"], str)
    assert sent[1] == {"type": "done", "stopped": False}


def test_an_internal_error_that_cannot_be_sent_either_ends_the_worker_quietly(tmp_path, monkeypatch):
    """The plugin is gone (the pipe is broken) and the result is not JSON-able: the error cannot go out either. The
    worker ends without an uncaught exception, and the slot is free. Without the guard around the error message the
    worker thread would die with BrokenPipeError: pytest only warns about that, so the thread's exceptions are
    recorded here and must be none."""
    class BrokenPipe:
        def write(self, text):
            raise BrokenPipeError

        def flush(self):
            raise BrokenPipeError

    uncaught = []  # what threading would print as "Exception in thread render-job"
    monkeypatch.setattr(threading, "excepthook", uncaught.append)
    monkeypatch.setattr(protocol, "RenderJob", ResultJob)
    ResultJob.result = {"type": "done", "notes": {"a set is not JSON"}}
    server = protocol._Server(protocol._Out(BrokenPipe()), CONFIG, None)
    render_and_wait(server, tmp_path)
    assert [(args.exc_type, str(args.exc_value)) for args in uncaught] == []
    assert server._job is None


# The re-tone worker (ruling R19), in-process with a stand-in for engine.retone, so the tests do not depend on how
# long a real re-tone takes.
FINISH_SLACK_S = 0.5  # test slack on TH-05 for finish() with a re-tone that does not end


class TimedOut:
    """The protocol stream's `send` and `error`, recording (time, message); `wait_for` blocks until enough messages
    of one type have been sent."""

    def __init__(self):
        self.sent = []
        self._changed = threading.Condition()

    def send(self, message):
        with self._changed:
            self.sent.append((time.monotonic(), message))
            self._changed.notify_all()

    def error(self, code, message):
        self.send({"type": "error", "code": code, "message": message})

    def of(self, kind):
        return [(at, message) for at, message in self.sent if message["type"] == kind]

    def wait_for(self, kind, count=1):
        with self._changed:
            assert self._changed.wait_for(lambda: len(self.of(kind)) >= count, READ_TIMEOUT_S), self.sent
            return self.of(kind)


def tone_line(job, exposure_ev):
    return json.dumps({"type": "tone", "job": str(job), "exposure_EV": exposure_ev})


def answer(job, exposure_ev):
    """What a successful engine.retone returns."""
    return {"type": "toned", "job": str(job), "image": str(job / "final.png"), "exposure_EV": exposure_ev,
            "message": None}


def test_a_stop_is_not_held_behind_a_retone_that_outlasts_th05(tmp_path, monkeypatch):
    """AC-07-1, ruling R19: while a re-tone takes longer than TH-05 (a 4096 x 3072 image on a busy machine), the main
    thread goes on reading: a `stop` right behind the `tone` ends the running job within TH-05, and the `toned`
    follows when the re-tone ends."""
    release = threading.Event()

    def slow_retone(job, exposure_ev, config):
        release.wait(READ_TIMEOUT_S)  # until the test lets it end, well after TH-05
        return answer(job, exposure_ev)

    monkeypatch.setattr(protocol, "retone", slow_retone)
    monkeypatch.setattr(protocol, "RenderJob", FakeJob)
    out = TimedOut()
    server = protocol._Server(out, CONFIG, None)
    server.handle(json.dumps({"type": "render", "job": str(tmp_path / "running"), "scene": "a.json"}))
    server.handle(tone_line(tmp_path / "finished", 1))
    stopped_at = time.monotonic()
    server.handle(json.dumps({"type": "stop"}))
    [(done_at, done)] = out.wait_for("done")
    assert done["stopped"] is True and done_at - stopped_at <= TH05
    assert out.of("toned") == []  # the re-tone is still going
    release.set()
    [(toned_at, toned)] = out.wait_for("toned")
    assert toned == answer(tmp_path / "finished", 1.0) and toned_at > done_at
    server.finish()


def test_a_retone_that_raises_is_answered_and_the_worker_goes_on(tmp_path, monkeypatch):
    """Ruling R19: should engine.retone raise after all, its `tone` still gets a `toned` (`image` null, the error on one
    line) and the worker takes the next re-tone."""
    calls = []

    def retone(job, exposure_ev, config):
        calls.append(exposure_ev)
        if len(calls) == 1:
            raise RuntimeError("the disk went away\nsecond line")
        return answer(job, exposure_ev)

    monkeypatch.setattr(protocol, "retone", retone)
    out = TimedOut()
    server = protocol._Server(out, CONFIG, None)
    server.handle(tone_line(tmp_path, 1))
    server.handle(tone_line(tmp_path, 2))
    (_, first), (_, second) = out.wait_for("toned", 2)
    assert (first["job"], first["image"], first["exposure_EV"]) == (str(tmp_path), None, 1.0)
    assert "RuntimeError: the disk went away second line" in first["message"] and "\n" not in first["message"]
    assert second == answer(tmp_path, 2.0)
    server.finish()


@pytest.mark.parametrize("ends", [True, False], ids=["retone-ends", "retone-hangs"])
def test_bye_waits_for_the_retone_in_progress_up_to_th05(tmp_path, monkeypatch, ends):
    """`bye` or the end of input (finish()) lets the re-tone in progress send its `toned`, waiting for it at most
    TH-05 (the worker is a daemon thread: it does not keep the process alive); a re-tone still queued is dropped."""
    release, started = threading.Event(), threading.Event()
    out = TimedOut()
    server = protocol._Server(out, CONFIG, None)

    def retone(job, exposure_ev, config):
        started.set()
        if ends:  # it ends once finish() has dropped the queued re-tone and queued the end marker, not on a timer
            deadline = time.monotonic() + READ_TIMEOUT_S
            while list(server._retones.queue) != [None] and time.monotonic() < deadline:
                release.wait(0.01)
        else:
            release.wait(READ_TIMEOUT_S)
        return answer(job, exposure_ev)

    monkeypatch.setattr(protocol, "retone", retone)
    server.handle(tone_line(tmp_path, 1))
    server.handle(tone_line(tmp_path, 2))  # queued behind the first
    assert started.wait(READ_TIMEOUT_S)
    began = time.monotonic()
    server.finish()
    took = time.monotonic() - began
    try:
        assert [message["exposure_EV"] for _, message in out.of("toned")] == ([1.0] if ends else [])
        assert took <= TH05 + FINISH_SLACK_S, took
    finally:
        release.set()


# P3-3 (24 Dec 2026, AC-09-2): a GPU job that cannot fit is refused with figures before anything is loaded.
TOO_LARGE_GPU = Probe(luxcore=pyluxcore.Version(), devices=[DeviceInfo("NVIDIA GeForce RTX 3070 Ti", "CUDA_GPU", 4096,
                                                                       "560.94")], optix=False, notes=[])
WINDOWS_DEVICE_LIST = [("NVIDIA GeForce RTX 3070 Ti", "OPENCL_GPU", 48, 1, 8589410304, 2147352576),
                       ("NVIDIA GeForce RTX 3070 Ti", "CUDA_GPU", 48, 1, 8589410304, 18446744073709551615)]


def test_too_large_fields_reach_the_pipe(tmp_path, monkeypatch):
    """The server writes a job's `too-large` as one line with every field (protocol section 4): ints for the figures,
    `fits` an object, `part` "image"; nothing before it, and the next `render` is accepted. The job is a GPU job on any
    machine: the probe lists one 4096 MiB CUDA GPU, LuxCore the Windows PC's devices, and nvidia-smi says 0 MiB in
    use."""
    monkeypatch.setattr(pyluxcore, "GetOpenCLDeviceList", lambda: WINDOWS_DEVICE_LIST)
    monkeypatch.setattr(devices, "vram_used_free_mb", lambda: (0, None))
    monkeypatch.delenv(engine.NO_VRAM_CHECK_ENV, raising=False)
    monkeypatch.delenv(engine.VRAM_IN_USE_ENV, raising=False)
    stream = io.StringIO()
    server = protocol._Server(protocol._Out(stream), CONFIG, TOO_LARGE_GPU)
    path = package(tmp_path / "job", width=8192, height=6144)
    for count in (1, 2):  # the second `render` is not `busy`: the refusal ended the job
        server.handle(json.dumps(render_message(path, device="gpu")))
        deadline = time.monotonic() + READ_TIMEOUT_S
        while len(stream.getvalue().splitlines()) < count and time.monotonic() < deadline:
            time.sleep(0.01)  # the job's own end, not finish()'s stop, which would end it `done` stopped
    server.finish()
    lines = stream.getvalue().splitlines()
    sent = [json.loads(line) for line in lines]
    assert [(m["type"], m.get("code")) for m in sent] == [("error", "too-large")] * 2, sent
    error = sent[0]
    assert set(error) == {"type", "code", "message", "needMB", "freeMB", "othersMB", "fits", "part"}
    assert all(type(error[key]) is int for key in ("needMB", "freeMB", "othersMB"))
    assert error["freeMB"] == 4096 and error["othersMB"] == 0 and error["needMB"] > 4096
    assert error["part"] == "image"
    assert set(error["fits"]) == {"width", "height"} and error["fits"]["width"] < 8192
    assert error["fits"]["width"] * 6144 // 8192 == error["fits"]["height"]
    assert isinstance(error["message"], str) and error["message"]
