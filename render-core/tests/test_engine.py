# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Render jobs: devices, frames, stop, final images, the CLI. CPU renders of tiny fixtures; one GPU test."""
import errno
import hashlib
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np
import pyluxcore
import pytest
from PIL import Image, ImageFile

import fixturegen
from sunroom_render import contract, devices, driver_record, engine, materials, sky_colour, sky_layers, tone, vram_check
from sunroom_render.__main__ import main
from sunroom_render.config import Config, load_config, merge_overrides
from sunroom_render.devices import DeviceInfo, Probe
from sunroom_render.engine import RenderJob, RenderRequest, _Halts, error_code, out_of_memory_kind
from sunroom_render.glb import split_chunks
from sunroom_render.lenses import FISHEYE_NOTE, camera_fov_deg, screen_window
from sunroom_render.linear_image import LinearImage
from sunroom_render.materials import STOP_GLASS_ID, UNLIT_ID
from sunroom_render.scene_cache import SceneCache
from sunroom_render import scene_loader
from sunroom_render.scene_loader import SKY_MARKER_GROUP, LoadStopped
from sunroom_render.sky_colour import sky_colour_image
from sunroom_render.vram_check import NOTHING_SHRUNK

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import clean_check  # noqa: E402  (gridPeak and speckles, as tools/clean_check.py measures them)

CONFIG = load_config()
TUNABLES = CONFIG.tunables
TH04 = CONFIG.thresholds["TH-04"]["value"]  # preview refresh interval, s
TH05 = CONFIG.thresholds["TH-05"]["value"]  # stop latency, s
FRAME_SLACK_S = 0.5  # test slack on TH-04 (brief)
STOP_AFTER_S = 2.0  # stop() this far into a long render (brief)
LONG_RENDER = {"haltSamples": None, "haltTime_s": 3600}  # never reached: the tests stop these renders (R3)
VRAM_RELEASE_SLACK_MB = 100  # Ruling R5: after a job, VRAM is back within 100 MB of idle
NO_GPU = Probe(luxcore=pyluxcore.Version(), devices=[], optix=False, notes=[])
DONE_KEYS = {"type", "images", "stopped", "device", "deviceName", "samples", "times", "vramPeakMB", "notes",
             "sceneReused", "exposure", "texturesReduced"}  # P3-3 adds the last
TIMES_KEYS = {"load_s", "start_s", "firstSample_s", "render_s", "denoise_s"}
EXPOSURE_KEYS = {"tonemap", "auto_EV", "exposure_EV", "whitePoint", "meter"}  # Plan 3 adds the last two
FRAME_KEYS = {"type", "image", "seq", "samples", "target", "progress", "elapsed_s", "exposure_EV"}

# What pyluxcore.GetOpenCLDeviceList() returns on the Windows PC (Task 1): the GPU three times, a useless CPU device
WINDOWS_DEVICE_LIST = [
    ("NVIDIA GeForce RTX 3070 Ti", "OPENCL_GPU", 48, 1, 8589410304, 2147352576),
    ("NVIDIA GeForce RTX 3070 Ti", "OPENCL_GPU", 48, 1, 8589410304, 2147352576),
    ("Microsoft Basic Render Driver", "OPENCL_CPU", 1, 4, 4294967296, 1073741824),
    ("NVIDIA GeForce RTX 3070 Ti", "CUDA_GPU", 48, 1, 8589410304, 18446744073709551615),
]


@pytest.fixture(scope="session")
def probe():
    return devices.probe()


def package(folder, quality=None, **fixture):
    """The fixture package in `folder`; `quality` replaces fields of the JSON's quality block (ruling R3)."""
    path = fixturegen.make_package(folder, **fixture)
    if quality:
        render = json.loads(path.read_text(encoding="utf-8"))
        render["quality"].update(quality)
        path.write_text(json.dumps(render), encoding="utf-8")
    return path


def replace_glb(path, glb):
    """Swaps the `.glb` of the package whose JSON is at `path` for `glb` and updates the JSON's hash to match, so
    whatever is wrong is in the `.glb`'s content (R8)."""
    render = json.loads(path.read_text(encoding="utf-8"))
    (path.parent / render["gltf"]["uri"]).write_bytes(glb)
    render["gltf"]["sha256"] = hashlib.sha256(glb).hexdigest()
    path.write_text(json.dumps(render), encoding="utf-8")


def textured_package(folder, textures):
    """The fixture package with its textured floor and `textures` glTF textures in all (copies of the floor's)."""
    path = package(folder, texture=b"png")
    document, binary = split_chunks((folder / "room.glb").read_bytes())
    document["textures"] = document["textures"] * textures
    replace_glb(path, fixturegen.pack_glb(document, binary))
    return path


def edited_package(folder, **sections):
    """The fixture package in `folder` with fields of top-level sections of its JSON replaced: `camera={"lens": ...}`
    sets the camera's lens and leaves its other fields, and so on. The result must still satisfy the schema, or the
    job ends in `bad-scene`."""
    path = fixturegen.make_package(folder)
    render = json.loads(path.read_text(encoding="utf-8"))
    for section, fields in sections.items():
        render[section].update(fields)
    path.write_text(json.dumps(render), encoding="utf-8")
    return path


class Events:
    """The `emit` callback: keeps every event with its arrival time."""

    def __init__(self):
        self.timed = []

    def __call__(self, event):
        self.timed.append((time.monotonic(), event))

    def of(self, kind):
        return [event for _, event in self.timed if event["type"] == kind]

    def phases(self):
        return [event["phase"] for event in self.of("status")]


def render(json_path, probe, stop_after_s=None, cache=None, **request):
    """Run one job; with `stop_after_s`, stop() is called from another thread. `cache` is the SceneCache the job
    shares with others (None: its own). Returns (result, events, stop time)."""
    events = Events()
    job = RenderJob(RenderRequest(json_path, **request), events, CONFIG, probe, cache)
    stopped_at = []
    if stop_after_s is not None:
        def stop():
            stopped_at.append(time.monotonic())
            job.stop()
        threading.Timer(stop_after_s, stop).start()
    result = job.run()
    return result, events, (stopped_at[0] if stopped_at else None)


def pixels(path):
    with Image.open(path) as image:
        return np.asarray(image.convert("RGB"), dtype=np.float64) / 255


def png_rgb(path):
    """The PNG's 8-bit RGB values, top row first."""
    with Image.open(path) as image:
        return np.asarray(image.convert("RGB"))


def assert_png_is_the_toned_npz(done, folder):
    """final.png is final.npz through tone.display with the exposure `done.exposure` names, byte for byte, and
    `done.exposure` says how it was toned: the npz's tonemap and the automatic EV display used."""
    assert set(done["exposure"]) == EXPOSURE_KEYS
    image = LinearImage.load(folder / "final.npz")
    rgb, auto = tone.display(image, done["exposure"]["exposure_EV"], TUNABLES)
    assert np.array_equal(png_rgb(folder / "final.png"), rgb)
    assert done["exposure"]["tonemap"] == image.tonemap
    assert done["exposure"]["auto_EV"] == auto


def test_render_produces_final_image(tmp_path, probe):
    done, events, _ = render(package(tmp_path / "job"), probe, device="cpu")
    assert done["type"] == "done", done
    assert set(done) == DONE_KEYS
    assert set(done["times"]) == TIMES_KEYS
    assert set(done["exposure"]) == EXPOSURE_KEYS
    assert done["times"]["start_s"] >= 0
    assert done["sceneReused"] is False
    assert done["stopped"] is False
    assert done["device"] == "cpu"
    assert done["samples"] >= 1
    with Image.open(done["images"]["png"]) as image:
        assert image.size == (fixturegen.WIDTH, fixturegen.HEIGHT)
    assert os.path.isfile(done["images"]["exr"])
    assert events.phases() == ["loading", "rendering", "finishing"]
    assert len(events.of("frame")) >= 1
    assert (tmp_path / "job" / "renderer.log").stat().st_size > 0  # LuxCore's log goes here, not to stdout


def test_final_image_is_upright(tmp_path, probe):
    """LuxCore's float buffers are bottom-up. Through the window the sky is above the red-brown ground in the linear
    image, and final.png is that image toned, row for row. The colours are checked before toning: how bright the
    sunlit ground looks (near white, at some exposures) is the tone's business, not the orientation's."""
    done, _, _ = render(package(tmp_path / "job"), probe, device="cpu", denoise=False)
    assert_png_is_the_toned_npz(done, tmp_path / "job")
    image = LinearImage.load(tmp_path / "job" / "final.npz").radiance
    centre = fixturegen.WIDTH // 2
    sky, ground = image[20, centre], image[30, centre]  # rows inside the window opening, above and below the horizon
    red_over_blue = 1.5
    assert ground[0] > red_over_blue * ground[2], ground
    assert sky[0] < red_over_blue * sky[2], sky


def test_frames_arrive_within_th04(tmp_path, probe):
    frames_wanted = 5
    done, events, _ = render(package(tmp_path / "job", LONG_RENDER), probe, stop_after_s=frames_wanted * TH04,
                             device="cpu", denoise=False)
    assert done["type"] == "done", done
    arrivals = [at for at, event in events.timed if event["type"] == "frame"]
    frames = events.of("frame")
    assert len(frames) >= frames_wanted - 1
    assert max(np.diff(arrivals)) <= TH04 + FRAME_SLACK_S
    assert [frame["seq"] for frame in frames] == list(range(1, len(frames) + 1))
    for frame in frames:
        assert set(frame) == FRAME_KEYS
        assert frame["image"] == str(tmp_path / "job" / "preview.png")
        assert frame["samples"] >= 1
        assert frame["target"] == 0  # no sample halt
        assert 0 <= frame["progress"] <= 100


def log_lines(folder):
    return (folder / "renderer.log").read_text(encoding="utf-8").splitlines()


def test_stop_within_th05(tmp_path, probe):
    """Ruling R17: a stopped render is not denoised (final.exr and final.npz the raw film, final.png the raw film toned
    as the previews are)."""
    done, _, stopped_at = render(package(tmp_path / "job", LONG_RENDER), probe, stop_after_s=STOP_AFTER_S, device="cpu")
    assert time.monotonic() - stopped_at <= TH05
    assert done["type"] == "done", done
    assert done["stopped"] is True
    assert "stopped: not denoised" in done["notes"]
    assert (tmp_path / "job" / "preview.png").is_file()
    assert os.path.isfile(done["images"]["png"]) and os.path.isfile(done["images"]["exr"])
    assert not any("Applying single OIDN" in line for line in log_lines(tmp_path / "job"))
    if done["samples"] > 0:  # a stop before the first sample is a valid outcome, and writes zeros
        assert LinearImage.load(tmp_path / "job" / "final.npz").radiance.any()  # the raw film, as final.exr


def assert_zero_linear_image(folder):
    """A job that did not render leaves a final.npz of the image's shape with no light in it."""
    image = LinearImage.load(folder / "final.npz")
    assert image.radiance.shape == (fixturegen.HEIGHT, fixturegen.WIDTH, 3)
    assert image.radiance.dtype == np.float32
    assert not image.radiance.any()
    assert image.unlit_mask is None and image.unlit_colour is None


def assert_stopped_before_rendering(done, folder, started):
    """Ruling R16: no RenderSession was created (so no kernel compilation either), `done` came within TH-05, and
    its images exist: black, as nothing was rendered."""
    assert time.monotonic() - started <= TH05
    assert done["type"] == "done", done
    assert done["stopped"] is True
    assert done["samples"] == 0
    assert done["times"]["start_s"] == 0.0  # protocol section 3.4: 0.0 when the session was not started
    assert done["times"]["firstSample_s"] is None  # ruling R18
    assert "stopped: not denoised" in done["notes"]
    assert pixels(done["images"]["png"]).max() == 0
    assert pixels(done["images"]["png"]).shape == (fixturegen.HEIGHT, fixturegen.WIDTH, 3)
    assert os.path.isfile(done["images"]["exr"])
    assert_zero_linear_image(folder)
    assert_png_is_the_toned_npz(done, folder)
    assert not any("Allocating intersection device" in line for line in log_lines(folder))


def test_stop_before_run(tmp_path, probe):
    """Task 6 can race a stop right after a render message: the job must not start a session at all."""
    job = RenderJob(RenderRequest(package(tmp_path / "job"), device="cpu"), Events(), CONFIG, probe)
    job.stop()
    started = time.monotonic()
    assert_stopped_before_rendering(job.run(), tmp_path / "job", started)


@pytest.mark.parametrize("other_home_kept", [False, True], ids=["empty-cache", "another-home-kept"])
def test_stop_during_loading(tmp_path, probe, other_home_kept):
    """AC-07-1: a stop that arrives while the scene is built is seen between primitives and ends the job `done`
    (stopped). The partly built scene is dropped, and so is the home kept before: nothing is kept, and the next job of
    the package loads again."""
    cache, events, jobs = SceneCache(), Events(), []
    if other_home_kept:
        run_cpu(package(tmp_path / "other", sun=False), probe, cache)
        assert cache.fingerprint is not None

    def emit(event):  # stop() arrives while the job is loading: right after its `loading` status
        events(event)
        if event.get("phase") == "loading":
            jobs[0].stop()

    jobs.append(RenderJob(RenderRequest(package(tmp_path / "job"), device="cpu"), emit, CONFIG, probe, cache))
    started = time.monotonic()
    done = jobs[0].run()
    assert events.phases() == ["loading"]
    assert_stopped_before_rendering(done, tmp_path / "job", started)
    assert done["sceneReused"] is False
    assert cache.fingerprint is None
    again, later = run_cpu(package(tmp_path / "again"), probe, cache)
    assert again["stopped"] is False and later[0] == "loading"


STOP_AT_TEXTURE = 2  # the texture check that stops the job (of TEXTURES)
TEXTURES = 3


def test_a_stop_between_textures_ends_loading(tmp_path, probe, monkeypatch):
    """AC-07-1: a stop that comes while the textures are written is seen before the next texture: the job ends `done`
    (stopped) before rendering, no later texture is written, and nothing is kept (the other home was dropped when
    loading began)."""
    cache, jobs, checks = SceneCache(), [], []
    run_cpu(package(tmp_path / "other", sun=False), probe, cache)
    real = engine.build_scene

    def build_scene(pkg, work, config, should_stop, light_groups=False, sky_light="picture",
                    texture_plan=NOTHING_SHRUNK):
        def stop_at_a_texture():
            checks.append(None)
            if len(checks) == STOP_AT_TEXTURE:
                jobs[0].stop()
            return should_stop()

        return real(pkg, work, config, should_stop=stop_at_a_texture, texture_plan=texture_plan)

    monkeypatch.setattr(engine, "build_scene", build_scene)
    events = Events()
    path = textured_package(tmp_path / "job", TEXTURES)
    jobs.append(RenderJob(RenderRequest(path, device="cpu"), events, CONFIG, probe, cache))
    started = time.monotonic()
    done = jobs[0].run()
    assert events.phases() == ["loading"]
    assert_stopped_before_rendering(done, tmp_path / "job", started)
    assert len(checks) == STOP_AT_TEXTURE
    assert [file.name for file in (tmp_path / "job" / "lux").iterdir()] == ["texture_0.png"]
    assert cache.fingerprint is None


@pytest.mark.parametrize("step", ["plan_lamps", "plan_glows"])
def test_AC_07_1_a_stop_during_lamp_planning_ends_loading(tmp_path, probe, monkeypatch, step):
    """AC-07-1, TH-05: a stop that comes while a home's lamps are planned is seen at once, as the textures' is: the job
    ends `done` (stopped) before rendering, nothing glowing was written (the glow map is written after the planning), and
    nothing is kept. Planning cannot be interrupted, so the stop is seen when the step that was running returns."""
    cache, jobs = SceneCache(), []
    run_cpu(package(tmp_path / "other", sun=False), probe, cache)
    real = getattr(scene_loader.lamps, step)

    def stop_then_plan(*args, **kwargs):
        jobs[0].stop()
        return real(*args, **kwargs)

    monkeypatch.setattr(scene_loader.lamps, step, stop_then_plan)
    events = Events()
    path = package(tmp_path / "job", sun=False, lamp_body="glass")
    jobs.append(RenderJob(RenderRequest(path, device="cpu"), events, CONFIG, probe, cache))
    started = time.monotonic()
    done = jobs[0].run()
    assert events.phases() == ["loading"]
    assert_stopped_before_rendering(done, tmp_path / "job", started)
    assert cache.fingerprint is None
    assert not (tmp_path / "job" / "lux" / scene_loader.GLOW_MAP_FILE).exists()


def test_a_stop_while_the_package_is_parsed_ends_before_building(tmp_path, probe, monkeypatch):
    """AC-07-1: a stop that comes during `parse_package` (which cannot be interrupted) is seen as soon as it returns:
    `done` (stopped), nothing built, nothing kept."""
    cache, jobs = SceneCache(), []
    run_cpu(package(tmp_path / "other", sun=False), probe, cache)
    builds = watch_build_scene(monkeypatch)
    real = engine.parse_package

    def parse_then_stop(raw):
        jobs[0].stop()
        return real(raw)

    monkeypatch.setattr(engine, "parse_package", parse_then_stop)
    events = Events()
    jobs.append(RenderJob(RenderRequest(package(tmp_path / "job"), device="cpu"), events, CONFIG, probe, cache))
    started = time.monotonic()
    done = jobs[0].run()
    assert events.phases() == ["loading"]
    assert_stopped_before_rendering(done, tmp_path / "job", started)
    assert builds == []
    assert cache.fingerprint is None


def test_AC_12_3_a_stop_while_the_sky_view_is_worked_out_ends_before_rendering(tmp_path, probe, monkeypatch):
    """T3 M2: the sky picture along the camera rays (sky_view, about 3 s at 4096 x 3072) is worked out before the last
    stop check, so a stop that comes meanwhile ends the job before any session is created: `done` (stopped), black
    images; it was seen only once Start() had run."""
    jobs = []
    real = engine.sky_view

    def view_then_stop(picture, render, tunables):
        jobs[0].stop()
        return real(picture, render, tunables)

    monkeypatch.setattr(engine, "sky_view", view_then_stop)
    folder = tmp_path / "job"
    jobs.append(RenderJob(RenderRequest(package(folder, glass=False, sky_texture=sky_picture()), device="cpu"), Events(),
                          CONFIG, probe))
    started = time.monotonic()
    done = jobs[0].run()
    assert_stopped_before_rendering(done, folder, started)


def test_png_and_exr_are_denoised_after_the_halt(tmp_path, probe):
    """Ruling R15: final.exr (linear, no tonemapping) comes from guided OIDN, run once after the halt, and final.png is
    toned from the same denoised pixels (final.npz). LuxCore's adaptive sampler runs image pipeline 0 every few dozen
    samples while rendering; OIDN there would run each time and stall the render loop for seconds at full size
    (measured: 1.5 to 7 s at 1024 x 768)."""
    many_samples = {"haltSamples": 512, "haltTime_s": None}  # well past the adaptive sampler's warm-up
    done, _, _ = render(package(tmp_path / "job", many_samples), probe, device="cpu")
    assert done["type"] == "done", done
    lines = log_lines(tmp_path / "job")
    oidn = [index for index, line in enumerate(lines) if "Applying single OIDN" in line]
    exr = next(index for index, line in enumerate(lines) if "Outputting film:" in line and "final.exr" in line)
    assert len(oidn) == 1  # for final.exr, whose pixels final.npz and final.png take; none while rendering
    assert oidn[0] < exr
    assert all("IntelOIDNPlugin" in line for line in lines[oidn[0]:exr])  # the EXR is the OIDN run's output
    assert_png_is_the_toned_npz(done, tmp_path / "job")


def film_rgb_of_the_halted_session(monkeypatch):
    """Records the film's RGB output (bottom row first, as LuxCore has it) when the job writes its final images, the
    session halted but alive: what final.exr holds when the job does not denoise. Returns the list it appends to."""
    recorded = []
    write_final = RenderJob._write_final

    def spy(self, film, *args, **kwargs):
        rgb = np.empty((film.GetHeight(), film.GetWidth(), 3), dtype=np.float32)
        film.GetOutputFloat(pyluxcore.FilmOutputType.RGB, rgb)
        recorded.append(rgb)
        return write_final(self, film, *args, **kwargs)

    monkeypatch.setattr(RenderJob, "_write_final", spy)
    return recorded


def test_final_npz_holds_the_exr_pixels(tmp_path, probe, monkeypatch):
    """UC-31: final.npz is the linear image of final.exr, top row first, saved with the package's tonemap. Without
    denoising final.exr is the film's RGB output (LuxCore's rows run bottom-up). A job stopped before it rendered
    writes zeros."""
    recorded = film_rgb_of_the_halted_session(monkeypatch)
    path = edited_package(tmp_path / "job", imagePipeline={"tonemap": "filmic"})
    done, _, _ = render(path, probe, device="cpu", denoise=False)
    assert done["type"] == "done", done
    assert set(done["images"]) == {"png", "exr"}  # the protocol names no npz: it sits in the job folder
    image = LinearImage.load(tmp_path / "job" / "final.npz")
    assert image.radiance.shape == (fixturegen.HEIGHT, fixturegen.WIDTH, 3)
    assert image.radiance.dtype == np.float32
    assert image.radiance.any()
    assert np.array_equal(image.radiance, recorded[0][::-1])
    assert image.tonemap == "filmic"
    assert image.unlit_mask is None and image.unlit_colour is None  # no unlit materials yet (Task 9)
    assert not [entry for entry in (tmp_path / "job").iterdir() if entry.name.endswith(".tmp")]
    # `done` always names images that exist, and a job stopped before it rendered leaves zeros of the same shape
    job = RenderJob(RenderRequest(package(tmp_path / "stopped"), device="cpu"), Events(), CONFIG, probe)
    job.stop()
    assert job.run()["type"] == "done"
    assert_zero_linear_image(tmp_path / "stopped")
    assert LinearImage.load(tmp_path / "stopped" / "final.npz").tonemap == "auto"  # the package's, from its JSON


def test_final_npz_is_denoised_when_the_exr_is(tmp_path, probe, monkeypatch):
    """UC-31: with denoising final.npz holds the guided OIDN output that final.exr holds, not the raw film, and takes
    no OIDN run of its own (one in all, for final.exr, whose pixels final.npz and final.png take)."""
    recorded = film_rgb_of_the_halted_session(monkeypatch)
    done, _, _ = render(package(tmp_path / "job", {"haltSamples": 64, "haltTime_s": None}), probe, device="cpu",
                        denoise=True)
    assert done["type"] == "done", done
    radiance = LinearImage.load(tmp_path / "job" / "final.npz").radiance
    assert radiance.shape == (fixturegen.HEIGHT, fixturegen.WIDTH, 3)
    assert np.isfinite(radiance).all() and radiance.any()
    assert not np.array_equal(radiance, recorded[0][::-1])  # the denoiser changed the pixels
    assert np.allclose(radiance.mean(), recorded[0].mean(), rtol=0.2)  # and kept the light: the same image, cleaned
    assert oidn_runs(tmp_path / "job") == 1


@pytest.mark.parametrize("pipeline, denoise", [
    ({"tonemap": "auto", "exposure_EV": 0}, True),
    ({"tonemap": "auto", "exposure_EV": -0.7}, False),
    ({"tonemap": "filmic", "exposure_EV": 1.5}, False),
    ({"tonemap": "linear", "exposure_EV": 0.5}, True),
])
def test_final_png_is_the_toned_final_npz(tmp_path, probe, pipeline, denoise):
    """AC-31-1: final.png is final.npz toned by tone.display with the package's tonemap and exposure, byte for byte,
    denoised or not, so that a re-tone at the same exposure gives the same image; `done.exposure` says how it was
    toned."""
    done, _, _ = render(edited_package(tmp_path / "job", imagePipeline=pipeline), probe, device="cpu", denoise=denoise)
    assert done["type"] == "done", done
    assert done["exposure"]["exposure_EV"] == pipeline["exposure_EV"]
    assert done["exposure"]["tonemap"] == pipeline["tonemap"]
    if pipeline["tonemap"] != "auto":
        assert done["exposure"]["auto_EV"] == 0.0
    assert_png_is_the_toned_npz(done, tmp_path / "job")


def panel_pixels(mask, margin=2):
    """The fixture's unlit panel is a rectangle facing the camera: its pixels that are at least `margin` pixels inside it,
    as a pair of slices (rows, columns)."""
    rows, columns = np.nonzero(mask >= 0.999)
    assert rows.size > 100, "the panel is not in the image"
    return slice(rows.min() + margin, rows.max() + 1 - margin), slice(columns.min() + margin, columns.max() + 1 - margin)


def panel_colour_8_bit():
    return np.rint(tone.srgb_encode(np.array(fixturegen.PANEL_COLOUR, dtype=np.float32)) * 255)


@pytest.mark.parametrize("denoise", [False, True])
def test_AC_15_3_final_npz_carries_the_unlit_layers_and_retone_keeps_them(tmp_path, probe, denoise):
    """T11: with unlit materials in the scene, final.npz holds their coverage and their colour next to the radiance
    (top row first, the colour of the surface, not what it adds to the film), and final.png and every re-tone, at any
    exposure, show the panel as its own colour. A scene without unlit materials writes neither layer."""
    folder = tmp_path / "jöb Ω 1"
    done, _, _ = render(package(folder, unlit_panel=True), probe, device="cpu", denoise=denoise)
    assert done["type"] == "done", done
    image = LinearImage.load(folder / "final.npz")
    assert image.unlit_mask.shape == (fixturegen.HEIGHT, fixturegen.WIDTH)
    assert image.unlit_colour.shape == (fixturegen.HEIGHT, fixturegen.WIDTH, 3)
    assert image.unlit_mask.dtype == image.unlit_colour.dtype == np.float32
    assert 0 <= image.unlit_mask.min() and image.unlit_mask.max() <= 1 + 1e-6
    panel = panel_pixels(image.unlit_mask)
    assert image.unlit_mask[panel] == pytest.approx(1.0, abs=1e-6)
    assert np.abs(image.unlit_colour[panel] - np.array(fixturegen.PANEL_COLOUR)).max() <= 0.01  # exactly its colour
    assert np.isfinite(image.unlit_colour).all()
    assert_png_is_the_toned_npz(done, folder)
    assert np.abs(png_rgb(folder / "final.png")[panel].astype(float) - panel_colour_8_bit()).max() <= 2
    assert not list(folder.glob("unlit-*"))  # the outputs LuxCore was told of are never written
    before = png_rgb(folder / "final.png")
    for exposure in (-1.0, 1.0):
        assert engine.retone(folder, exposure, CONFIG)["image"] == str(folder / "final.png")
        after = png_rgb(folder / "final.png")
        assert np.array_equal(after, tone.display(LinearImage.load(folder / "final.npz"), exposure, TUNABLES)[0])
        assert np.abs(after[panel].astype(float) - panel_colour_8_bit()).max() <= 2  # the exposure does not move it
        assert not np.array_equal(after, before)  # and the rest of the image follows it
    plain, _, _ = render(package(tmp_path / "plain"), probe, device="cpu", denoise=denoise)
    assert plain["type"] == "done", plain
    without = LinearImage.load(tmp_path / "plain" / "final.npz")
    assert without.unlit_mask is None and without.unlit_colour is None


def test_AC_15_3_previews_show_unlit_colour_too(tmp_path, probe):
    """The previews and the final image look the same: each preview is toned by the same function with the unlit layers
    read from the film, so the panel is its own colour in them too. The job is stopped, and its raw film's final.npz
    carries the layers as well."""
    folder = tmp_path / "job"
    events, jobs = Events(), []

    def emit(event):
        events(event)
        if event["type"] == "frame" and event["seq"] == 2:
            jobs[0].stop()

    jobs.append(RenderJob(RenderRequest(package(folder, LONG_RENDER, unlit_panel=True), device="cpu"), emit, CONFIG, probe))
    done = jobs[0].run()
    assert done["type"] == "done" and done["stopped"], done
    panel = panel_pixels(LinearImage.load(folder / "final.npz").unlit_mask)
    assert len(events.of("frame")) >= 2
    assert np.abs(png_rgb(folder / "preview.png")[panel].astype(float) - panel_colour_8_bit()).max() <= 2
    assert np.abs(png_rgb(folder / "final.png")[panel].astype(float) - panel_colour_8_bit()).max() <= 2


def test_a_reused_scene_still_writes_the_unlit_layers(tmp_path, probe):
    """The kept scene carries its stats: a job that reuses it knows it has unlit materials, as the one that built it did
    (the film outputs are declared from them, per job)."""
    cache = SceneCache()
    first, _, _ = render(package(tmp_path / "first", unlit_panel=True), probe, device="cpu", cache=cache)
    second, _, _ = render(package(tmp_path / "second", unlit_panel=True), probe, device="cpu", cache=cache)
    assert first["sceneReused"] is False and second["sceneReused"] is True, (first, second)
    for folder in ("first", "second"):
        image = LinearImage.load(tmp_path / folder / "final.npz")
        assert image.unlit_mask is not None and image.unlit_mask.max() == pytest.approx(1.0, abs=1e-6), folder
        panel = panel_pixels(image.unlit_mask)
        assert np.abs(png_rgb(tmp_path / folder / "final.png")[panel].astype(float) - panel_colour_8_bit()).max() <= 2


def test_unlit_layers_in_the_npz_keep_the_retone_within_th35(tmp_path):
    """AC-31-2: the two extra layers make final.npz 4 bytes x 4 channels per pixel larger; a re-tone at 1024 x 768 still
    takes at most TH-35 (`checks.retoneMax_s`)."""
    folder = tmp_path / "job"
    write_npz(folder, *RETONE_SIZE)
    image = LinearImage.load(folder / "final.npz")
    mask = np.zeros(RETONE_SIZE, dtype=np.float32)
    mask[200:500, 300:700] = 1.0
    colour = np.zeros((*RETONE_SIZE, 3), dtype=np.float32)
    colour[200:500, 300:700] = fixturegen.PANEL_COLOUR
    LinearImage(image.radiance, mask, colour, "auto").save(folder / "final.npz")
    started = time.monotonic()
    toned = engine.retone(folder, 1.0, CONFIG)
    elapsed = time.monotonic() - started
    assert toned["image"] is not None, toned
    assert elapsed <= TUNABLES["checks"]["retoneMax_s"], elapsed


# The sky at its own colour (AC-12-3): a day job with a sky picture carries the sky layers in final.npz and its previews.
SKY_BLUE, SKY_GROUND = (90, 140, 220), (70, 100, 70)  # the test picture's halves, 8-bit sRGB
WINDOW_SKY = (slice(18, 21), slice(20, 45))  # the fixture's open window (rows 16.5 to 24, columns 17 to 47) 3 px in


def sky_picture(width=64, height=32):
    """An equirectangular map, blue above the horizon and green below, as PNG bytes."""
    pixels = np.empty((height, width, 3), dtype=np.uint8)
    pixels[:height // 2], pixels[height // 2:] = SKY_BLUE, SKY_GROUND
    out = io.BytesIO()
    Image.fromarray(pixels).save(out, format="PNG")
    return out.getvalue()


def assert_window_shows_the_sky(path):
    shown = png_rgb(path)[WINDOW_SKY].astype(float)
    assert np.abs(shown - np.array(SKY_BLUE)).max() <= 2, path


@pytest.mark.parametrize("denoise", [False, True])
def test_AC_12_3_final_npz_carries_the_sky_layers_and_retone_keeps_them(tmp_path, probe, denoise):
    """By day with a sky picture final.npz holds the sky's coverage, the picture's own colour and the sky's share of the
    radiance next to the radiance (top row first), and final.png, the last preview and every re-tone, at any exposure,
    show the sky through the open window as the picture's colour. The outputs LuxCore was told of are never written; a
    job with the physical sky writes no sky layer."""
    folder = tmp_path / "jöb Ω 1"
    done, _, _ = render(package(folder, glass=False, sky_texture=sky_picture()), probe, device="cpu", denoise=denoise)
    assert done["type"] == "done", done
    image = LinearImage.load(folder / "final.npz")
    shape = (fixturegen.HEIGHT, fixturegen.WIDTH)
    assert image.sky_mask.shape == shape and image.sky_colour.shape == image.sky_radiance.shape == (*shape, 3)
    assert image.sky_mask.dtype == image.sky_colour.dtype == image.sky_radiance.dtype == np.float32
    assert image.sky_mask[WINDOW_SKY] == pytest.approx(1.0, abs=1e-3)
    assert image.sky_mask[:5].max() == 0 and image.sky_mask[-5:].max() == 0  # the wall above, the floor below
    assert np.abs(image.sky_colour[WINDOW_SKY] - np.array(SKY_BLUE) / 255).max() <= 1e-3
    assert image.sky_radiance[WINDOW_SKY].min() > 1000  # the sky's light, linear
    assert image.unlit_mask is None
    assert_png_is_the_toned_npz(done, folder)
    assert_window_shows_the_sky(folder / "final.png")
    assert_window_shows_the_sky(folder / "preview.png")
    assert not list(folder.glob("sky-*"))
    before = png_rgb(folder / "final.png")
    for exposure in (-1.0, 1.0):
        assert engine.retone(folder, exposure, CONFIG)["image"] == str(folder / "final.png")
        assert np.array_equal(png_rgb(folder / "final.png"),
                              tone.display(LinearImage.load(folder / "final.npz"), exposure, TUNABLES)[0])
        assert_window_shows_the_sky(folder / "final.png")
        assert not np.array_equal(png_rgb(folder / "final.png"), before)  # the room follows the exposure
    plain, _, _ = render(package(tmp_path / "plain", glass=False), probe, device="cpu", denoise=denoise)
    assert plain["type"] == "done", plain
    without = LinearImage.load(tmp_path / "plain" / "final.npz")
    assert without.sky_mask is None and without.sky_colour is None and without.sky_radiance is None


def rim_excess(image, exposure_ev, radius=3):
    """For each pixel the sky covers in part (0.2 < s < 0.8) with a pixel at s = 0 within `radius`: how many levels the
    toned image puts it outside the range of those pixels' toned colours and the picture's colour there (0 inside it).
    Such a pixel is a blend of the frame, wall or ground beside it and the sky: above that range is a halo, below it a
    dark speck."""
    rgb = tone.display(image, exposure_ev, TUNABLES)[0].astype(float)
    mask, picture = image.sky_mask, image.sky_colour * 255
    excess = []
    for row, column in zip(*np.nonzero((mask > 0.2) & (mask < 0.8))):
        around = (slice(max(row - radius, 0), row + radius + 1), slice(max(column - radius, 0), column + radius + 1))
        beside = rgb[around][mask[around] == 0]
        if len(beside):
            low = np.minimum(beside.min(axis=0), picture[row, column])
            high = np.maximum(beside.max(axis=0), picture[row, column])
            excess.append(max((rgb[row, column] - high).max(), (low - rgb[row, column]).max(), 0))
    return np.array(excess)


@pytest.mark.parametrize("glass", [False, True], ids=["open window", "archglass"])
def test_AC_12_3_window_rims_blend_without_a_halo_on_the_denoised_image(tmp_path, probe, glass):
    """Review focus 2 on the default path, final.png denoised: a rim pixel of the window (the sky covering it in part)
    lies between the pixels beside it and the picture's colour, within 3 levels, at -1, 0 and +1 EV (measured: 0). The
    denoiser moves light across the window's edges (and smooths the glass's random pass-through), so the denoised
    radiance minus the raw film's sky share leaves dark specks and halos there: with sky_layers.rebase_on_denoised's call
    removed, up to 63 to 115 levels below and 16 to 24 above; with its correction subtracted, up to 99 to 105 below and
    21 to 40 above (Task 3 fix round 1); the raw remainder as background left the raw film's grain (up to 89 levels at
    64 x 48). At 128 x 96, 64 samples, the fixture's window seen from the room."""
    folder = tmp_path / "job"
    path = package(folder, {"haltSamples": 64, "haltTime_s": None}, glass=glass, sky_texture=sky_picture(), width=128,
                   height=96)
    done, _, _ = render(path, probe, device="cpu", denoise=True)
    assert done["type"] == "done" and oidn_runs(folder) == 1, done
    image = LinearImage.load(folder / "final.npz")
    for exposure in (-1.0, 0.0, 1.0):
        excess = rim_excess(image, exposure)
        assert len(excess) > 40, exposure  # the window's four edges are there to be checked
        assert excess.max() <= 3, (exposure, excess.max(), int((excess > 3).sum()))


def through_glass(glass, colour, dimmed=False):
    """The colour (8-bit levels) the composite shows for the picture's `colour` (8-bit levels, (..., 3)) seen through
    glass passing `glass` per channel (ruling R20): the glass's hue only, its transmission normalised so that its
    clearest channel is 1, applied in linear light; `dimmed` gives the physical variant, the whole transmission applied:
    srgb(T x lin(D))."""
    transmission = np.asarray(glass, dtype=np.float64)
    if not dimmed:
        transmission = transmission / transmission.max(axis=-1, keepdims=True)
    return tone.srgb_encode(transmission * tone.srgb_decode(np.asarray(colour) / 255)) * 255


def picture_seen(path):
    """The sky picture's colour along each pixel's ray of the package at `path` (8-bit levels, (height, width, 3)),
    worked out here apart from the engine's sky view: blue above the horizon, green below, blended near it."""
    render = json.loads(path.read_text(encoding="utf-8"))
    with Image.open(io.BytesIO(sky_picture())) as picture:
        pixels = np.asarray(picture.convert("RGB"))
    return sky_colour_image(pixels, render["camera"], render["image"]["width"], render["image"]["height"]) * 255


@pytest.mark.parametrize("glass", [(0.6, 0.6, 0.6), (0.5, 0.8, 0.5)], ids=["real glass", "tinted glass"])
def test_AC_12_3_a_pane_of_real_glass_shows_the_pictures_hue_without_grain(tmp_path, probe, glass, monkeypatch):
    """Final review C1 and ruling R20 on the default path (denoised, 64 samples, 128 x 96): through glass that passes 0.6,
    as SH3D's window glass does, the pane shows the picture's colour with the glass's hue only, undimmed, within 2 levels
    (design section 8: "through glass shows those colours"), at -1, 0 and +1 EV, and without grain: its pane-noise figure
    (clean_check.pane_noise, the mean difference of a pixel's luma from its 8 neighbours', inside the pane) at most 1
    level (`checks.paneNoiseMax`; measured 0.17). Before the fix the coverage was the glass's 0.6, and the composite put
    the glass's undenoised reflection back at weight 0.4: 4.3 levels of grain, the pane at 62 % of the picture's levels.
    The coverage inside the pane is 1 and the transmission layer holds the glass's; the physical variant
    (tone.GLASS_DIMS_THE_SKY) shows srgb(T x lin(D)). Since Plan 9 (MT7) the glass's reflection R is added over the painted
    sky: the colour is checked on the image without it, the grain on the image with it (measured over eight seeds for each
    glass: at most 0.25, 0.29 and 0.42 at -1, 0 and +1 EV)."""
    folder = tmp_path / "job"
    path = package(folder, {"haltSamples": 64, "haltTime_s": None}, sky_texture=sky_picture(), width=128, height=96,
                   glass_colour=glass)
    done, _, _ = render(path, probe, device="cpu", denoise=True)
    assert done["type"] == "done" and oidn_runs(folder) == 1, done
    assert_png_is_the_toned_npz(done, folder)
    image = LinearImage.load(folder / "final.npz")
    pane = clean_check.pane_region(image.sky_mask)
    assert pane.sum() >= 300
    assert image.sky_mask[pane].min() == 1.0  # the coverage, not the glass's transmission
    assert image.sky_transmission[pane] == pytest.approx(max(glass), abs=0.05)
    picture = picture_seen(path)[pane]
    reflection = image.sky_reflection
    assert reflection is not None
    for exposure in (-1.0, 0.0, 1.0):
        rgb = tone.display(image, exposure, TUNABLES)[0]
        assert clean_check.pane_noise(rgb, image.sky_mask) <= TUNABLES["checks"]["paneNoiseMax"], exposure
        image.sky_reflection = None
        rgb = tone.display(image, exposure, TUNABLES)[0]
        image.sky_reflection = reflection
        assert np.abs(rgb[pane] - through_glass(glass, picture)).max() <= 2, exposure
    image.sky_reflection = None
    monkeypatch.setattr(tone, "GLASS_DIMS_THE_SKY", True)
    rgb = tone.display(image, 0.0, TUNABLES)[0]
    passes = image.sky_transmission[pane][:, None] * np.asarray(glass) / max(glass)
    assert np.abs(rgb[pane] - through_glass(passes, picture, dimmed=True)).max() <= 2
    assert np.abs(rgb[pane] - through_glass(glass, picture, dimmed=True)).max() <= 4  # the glass passes what it is told to


def test_AC_12_3_small_panes_between_mullions_show_the_picture_without_grain(tmp_path, probe):
    """Panes under 9 px (Task 3 M5, M16): the fixture's window cut by a grid of dark bars 2 px wide into panes about 6 x 7
    px of glass that passes 0.6, denoised, 64 samples. No pixel there is 4 px from a bar, so before the fix none settled
    and every pane pixel kept the raw, noisy mark as its coverage (0.4 to 0.7 for a coverage of 1). Now the pixels with
    no bar beside them are fully covered and show the picture's colour within 2 levels at -1, 0 and +1 EV; the rim
    pixels the sky covers in part lie between the bar beside them and the picture's colour (no halo, no dark speck),
    within 3 levels. Since Plan 9 (MT7) the glass's reflection is added over the painted sky; these are checked without it
    (test_sky_reflection checks it)."""
    folder = tmp_path / "job"
    path = package(folder, {"haltSamples": 64, "haltTime_s": None}, sky_texture=sky_picture(), width=128, height=96,
                   glass_colour=(0.6, 0.6, 0.6), mullions=(8, 4))
    done, _, _ = render(path, probe, device="cpu", denoise=True)
    assert done["type"] == "done", done
    image = LinearImage.load(folder / "final.npz")
    assert image.sky_reflection is not None
    image.sky_reflection = None
    full = image.sky_mask == 1
    assert full.sum() >= 100, int(full.sum())
    picture = picture_seen(path)[full]
    for exposure in (-1.0, 0.0, 1.0):
        rgb = tone.display(image, exposure, TUNABLES)[0]
        assert np.abs(rgb[full] - picture).max() <= 2, exposure
        excess = rim_excess(image, exposure)
        assert len(excess) > 40 and excess.max() <= 3, (exposure, excess.max())


def test_AC_12_3_no_sky_layers_at_night(tmp_path, probe):
    """At night the sky picture is dim (Plan 2) and not drawn at its own colour: no sky layer."""
    done, _, _ = render(package(tmp_path / "job", glass=False, sun=False, sky_texture=sky_picture()), probe,
                        device="cpu")
    assert done["type"] == "done", done
    assert LinearImage.load(tmp_path / "job" / "final.npz").sky_mask is None


def test_AC_12_3_a_reused_scene_still_writes_the_sky_layers(tmp_path, probe):
    """The kept scene carries the sky picture in its stats: a job that reuses it paints the sky as the one that built it
    did, though the first job's folder (where the picture was written for LuxCore) is gone."""
    cache = SceneCache()
    first, _, _ = render(package(tmp_path / "first", glass=False, sky_texture=sky_picture()), probe, device="cpu",
                         cache=cache)
    shutil.rmtree(tmp_path / "first")
    second, _, _ = render(package(tmp_path / "second", glass=False, sky_texture=sky_picture()), probe, device="cpu",
                          cache=cache)
    assert first["sceneReused"] is False and second["sceneReused"] is True, (first, second)
    assert LinearImage.load(tmp_path / "second" / "final.npz").sky_mask[WINDOW_SKY] == pytest.approx(1.0, abs=1e-3)
    assert_window_shows_the_sky(tmp_path / "second" / "final.png")


# What renderer 0.2.0's tone.display made of `plan2_npz_layers()` (computed with it before Task 3 changed tone.py), with
# the tone values it ran with, Phase 2 Plan 2's: the test is of the code, so it keeps them when config/tunables.json
# moves on (the look fixes' Task 6 set 0.1275, 0.818 and 196.151, their fix wave 0.1275, 0.82 and 208.13;
# docs/scene-contract.md section 13)
PLAN2_TONE = {"key": 0.105, "adaptation": 0.85, "referenceLuminance": 191.402}
# Changed on purpose in Plan 3 (renderer 0.4.0): `auto` is PBR Neutral (Suhayb's pick of 23 Nov), dithered, and a
# file without a white point is toned at D = 0 by the reflected meter, so these are the 0.4.0 images of the 0.2.0 file,
# not the ones 0.2.0 made
PLAN2_TONED = {0.7: "e2b16d97e10d1e376358a613f5d2c30f923078b1893313d02dca5a0e1be4aebe",
               -1.3: "9ed79c3e1a745e24bf73da6b319461c32a7681ab16310ceb799c15cb27e80dbe"}


def plan2_npz_layers():
    """The layers of a renderer 0.2.0 final.npz with an unlit panel, partly covered edges included."""
    rng = np.random.default_rng(2002)
    height, width = 48, 64
    radiance = (rng.random((height, width, 3)) * 300).astype(np.float32)
    mask = np.zeros((height, width), dtype=np.float32)
    mask[10:30, 20:40], mask[9, 20:40], mask[30, 20:40] = 1.0, 0.5, 0.25
    colour = np.zeros((height, width, 3), dtype=np.float32)
    colour[9:31, 20:40] = (0.9, 0.3, 0.1)
    return {"radiance": radiance, "tonemap": np.array("auto"), "unlit_mask": mask, "unlit_colour": colour}


def test_a_plan2_npz_still_retones(tmp_path):
    """Review focus 4: a finished job of renderer 0.2.0 (final.npz without sky layers) still re-tones after the
    upgrade, reproducibly, byte for byte, at any exposure, at the tone values 0.2.0 ran with. Since 0.4.0 `auto` is
    PBR Neutral and a file without a white point is toned at D = 0 by the reflected meter, so the image is 0.4.0's, not
    0.2.0's."""
    folder = tmp_path / "plan 2 jöb"
    folder.mkdir()
    with open(folder / "final.npz", "wb") as file:
        np.savez(file, **plan2_npz_layers())
    plan2 = Config(CONFIG.thresholds, {**TUNABLES, "tone": {**TUNABLES["tone"], **PLAN2_TONE}})
    for exposure, digest in PLAN2_TONED.items():
        toned = engine.retone(folder, exposure, plan2)
        assert toned["image"] == str(folder / "final.png"), toned
        assert hashlib.sha256(png_rgb(folder / "final.png").tobytes()).hexdigest() == digest, exposure


def test_AC_12_3_the_sky_layers_cost_a_1024_x_768_preview_little(tmp_path, probe):
    """TH-04 (preview gaps at most 1 s at 1024 x 768): the sky layers add to each preview the reading of two film
    outputs, the coverage, the tint and the composite in tone.display; measured on a real 1024 x 768 CPU film of the
    fixture with its window open, that is under a quarter of TH-04. The view of the picture is computed once per job and
    is timed apart."""
    path = package(tmp_path / "job", glass=False, sky_texture=sky_picture(), width=1024, height=768)
    pkg = engine.parse_package(engine.read_package(path))
    scene, stats = engine.build_scene(pkg, path.parent, CONFIG)
    values = {"renderengine.type": "PATHCPU", "sampler.type": "SOBOL", "batch.haltspp": 2, "film.width": 1024,
              "film.height": 768, **engine.film_outputs(tmp_path, False, False, True)}  # EMISSION: since Plan 3
    settings = pyluxcore.Properties()
    for name, value in values.items():
        settings.Set(pyluxcore.Property(name, value))
    session = pyluxcore.RenderSession(pyluxcore.RenderConfig(settings, scene))
    session.Start()
    while not session.HasDone():
        time.sleep(0.05)
        session.UpdateStats()
    session.Stop()
    film = session.GetFilm()
    started = time.perf_counter()
    view = sky_layers.sky_view(stats.sky_picture, pkg.render, TUNABLES)
    per_job = time.perf_counter() - started
    radiance = np.empty((768, 1024, 3), dtype=np.float32)
    film.GetOutputFloat(pyluxcore.FilmOutputType.RGB, radiance)
    plain = LinearImage(radiance[::-1], None, None, "auto")
    best_extra = math.inf
    for _ in range(3):
        started = time.perf_counter()
        tone.display(plain, 0.0, TUNABLES)
        without = time.perf_counter() - started
        started = time.perf_counter()
        layers = sky_layers.read_sky_layers(film, view, TUNABLES)
        tone.display(LinearImage(radiance[::-1], None, None, "auto", *layers[:4], sky_glow=layers.glow), 0.0, TUNABLES)
        best_extra = min(best_extra, time.perf_counter() - started - without)
    assert layers[0].max() == pytest.approx(1.0)  # the window's sky is there
    print(f"sky view once per job {per_job:.3f} s; extra per 1024 x 768 preview {best_extra:.3f} s")
    assert best_extra <= TH04 / 4


SET_EXPOSURE_AT = 2  # set_exposure() is called when this frame arrives
FRAMES_AFTER = 2  # frames with the new exposure before the job is stopped


def test_previews_and_frames_carry_the_exposure(tmp_path, probe):
    """AC-31-2: a frame carries the exposure its preview was toned with: the JSON's imagePipeline.exposure_EV, then,
    from the next preview on, the value set_exposure() gave while the job ran (the preview gets brighter); the final
    image takes it too."""
    json_ev, new_ev = -0.5, 1.0
    events, jobs, brightness = Events(), [], {}

    def emit(event):
        events(event)
        if event["type"] == "frame":
            brightness[event["seq"]] = pixels(event["image"]).mean()
            if event["seq"] == SET_EXPOSURE_AT:
                jobs[0].set_exposure(new_ev)
            elif event["seq"] == SET_EXPOSURE_AT + FRAMES_AFTER:
                jobs[0].stop()

    path = edited_package(tmp_path / "job", quality=LONG_RENDER, imagePipeline={"exposure_EV": json_ev})
    jobs.append(RenderJob(RenderRequest(path, device="cpu"), emit, CONFIG, probe))
    done = jobs[0].run()
    assert done["type"] == "done", done
    frames = events.of("frame")
    assert len(frames) >= SET_EXPOSURE_AT + FRAMES_AFTER
    assert [frame["exposure_EV"] for frame in frames] == \
        [json_ev] * SET_EXPOSURE_AT + [new_ev] * (len(frames) - SET_EXPOSURE_AT)
    assert brightness[SET_EXPOSURE_AT + 1] > brightness[SET_EXPOSURE_AT]
    assert done["exposure"]["exposure_EV"] == new_ev
    assert_png_is_the_toned_npz(done, tmp_path / "job")


def test_an_exposure_set_before_the_package_is_read_wins_over_the_json(tmp_path, probe):
    """A `tone` can reach the job before it has read its package: the newer value is kept, not the JSON's."""
    events = Events()
    path = edited_package(tmp_path / "job", imagePipeline={"exposure_EV": -0.5})
    job = RenderJob(RenderRequest(path, device="cpu", denoise=False), events, CONFIG, probe)
    job.set_exposure(0.75)
    done = job.run()
    assert done["type"] == "done", done
    assert {frame["exposure_EV"] for frame in events.of("frame")} == {0.75}
    assert done["exposure"]["exposure_EV"] == 0.75
    assert_png_is_the_toned_npz(done, tmp_path / "job")


def test_one_oidn_run_per_job(tmp_path, probe):
    """Plan ruling: LuxCore keeps an identity pipeline for the previews (0) and, when denoising, one OIDN pipeline for
    the linear image (1), and no third: a job runs OIDN once. The toning is the renderer's own (tone.display)."""
    for gpu in (True, False):
        denoising = luxcore_settings(gpu=gpu, denoise=True)
        assert pipelines(denoising) == {0: ["TONEMAP_LINEAR"], 1: ["INTEL_OIDN"]}
        assert denoising.Get("film.imagepipelines.0.0.scale").GetFloat() == 1.0
        assert pipelines(luxcore_settings(gpu=gpu, denoise=False)) == {0: ["TONEMAP_LINEAR"]}
    done, _, _ = render(package(tmp_path / "job"), probe, device="cpu", denoise=True)
    assert done["type"] == "done", done
    assert oidn_runs(tmp_path / "job") == 1


def test_UC_20_the_oidn_step_takes_the_configured_sharpness():
    """LuxCore's INTEL_OIDN blends `sharpness` x (raw - denoised) back; the renderer sets it from config (0: none)."""
    assert CONFIG.tunables["render"]["denoiseSharpness"] == 0.0
    for gpu in (True, False):
        assert luxcore_settings(gpu=gpu, denoise=True).Get("film.imagepipelines.1.0.sharpness").GetFloat() == 0.0
        other = {**CONFIG.tunables, "render": {**CONFIG.tunables["render"], "denoiseSharpness": 0.1}}
        assert luxcore_settings(gpu=gpu, denoise=True, tunables=other).Get(
            "film.imagepipelines.1.0.sharpness").GetFloat() == pytest.approx(0.1)
        assert not any(name.endswith(".sharpness")
                       for name in luxcore_settings(gpu=gpu, denoise=False).GetAllNames("film.imagepipelines."))


def denoised_and_raw_pipelines(tmp_path, tunables):
    """Renders the fixture room (no sun) on the CPU to 16 samples per pixel with the job's own denoising settings plus
    two extra pipelines on the same film, pure OIDN (sharpness 0.0, index 2) and the raw film (index 3), each read
    through a film output of its own; returns the job's linear pipeline (1) and those two, as float64 arrays."""
    pkg = engine.parse_package(engine.read_package(fixturegen.make_package(tmp_path / "pkg", sun=False)))
    scene, _ = engine.build_scene(pkg, tmp_path / "work", CONFIG)
    settings = luxcore_settings(gpu=False, denoise=True, tunables=tunables)
    extra = {"batch.haltspp": 16,
             "film.imagepipelines.2.0.type": "INTEL_OIDN", "film.imagepipelines.2.0.sharpness": 0.0,
             "film.imagepipelines.3.0.type": "TONEMAP_LINEAR", "film.imagepipelines.3.0.scale": 1.0}
    for number, index in ((20, 1), (21, 2), (22, 3)):  # output numbers the job (film_outputs) does not use
        extra |= {f"film.outputs.{number}.type": "RGB_IMAGEPIPELINE", f"film.outputs.{number}.index": index,
                  f"film.outputs.{number}.filename": str(tmp_path / f"pipeline-{index}.exr")}
    for name, value in extra.items():
        settings.Set(pyluxcore.Property(name, value))
    session = pyluxcore.RenderSession(pyluxcore.RenderConfig(settings, scene))
    session.Start()
    while not session.HasDone():
        time.sleep(0.05)
        session.UpdateStats()
    session.Stop()
    film = session.GetFilm()
    images = []
    for index in (1, 2, 3):
        image = np.empty((film.GetHeight(), film.GetWidth(), 3), dtype=np.float32)
        film.GetOutputFloat(pyluxcore.FilmOutputType.RGB_IMAGEPIPELINE, image, index)
        images.append(image.astype(np.float64))
    return images


def test_UC_20_AC_20_1_the_denoised_image_holds_none_of_the_raw_film(tmp_path, probe):
    """LuxCore's default sharpness 0.1 put a tenth of the raw pixel back (each firefly at a tenth of its strength). With
    the configured 0 the job's denoised image (pipeline 1) is pure OIDN (an extra pipeline at sharpness 0, on the same
    film); with sharpness 0.1 it is that plus 0.1 x (raw - denoised), so LuxCore honours the property and the 0 case is
    not vacuous (the Plan 5 trial's sharpness_check fitted 0.1000)."""
    job, pure, raw = denoised_and_raw_pipelines(tmp_path / "zero", CONFIG.tunables)
    assert np.abs(job - pure).max() <= 1e-5 * raw.max()
    assert np.abs(raw - pure).mean() > 0  # the raw film differs from the denoised one, so the check can fail
    tenth = {**CONFIG.tunables, "render": {**CONFIG.tunables["render"], "denoiseSharpness": 0.1}}
    job, pure, raw = denoised_and_raw_pipelines(tmp_path / "tenth", tenth)
    assert np.abs(raw - pure).mean() > 0
    assert np.abs(job - (pure + 0.1 * (raw - pure))).max() <= 1e-4 * raw.max()


def no_rendering(*args, **kwargs):
    raise AssertionError("a re-tone must not render")


def test_retone_rewrites_final_png_without_rendering(tmp_path, probe, monkeypatch):
    """AC-31-2: a re-tone of a finished job reads its final.npz and writes final.png toned with the new exposure,
    without LuxCore (no session is created), in a folder with spaces and non-ASCII characters. Re-toned at the job's
    own exposure, final.png is the job's image again."""
    folder = tmp_path / "jöb Ω 1"
    done, _, _ = render(package(folder), probe, device="cpu")
    assert done["type"] == "done", done
    before = png_rgb(folder / "final.png")
    monkeypatch.setattr(pyluxcore, "RenderSession", no_rendering)
    toned = engine.retone(folder, 1.0, CONFIG)
    assert toned == {"type": "toned", "job": str(folder), "image": str(folder / "final.png"), "exposure_EV": 1.0,
                     "message": None}
    after = png_rgb(folder / "final.png")
    assert np.array_equal(after, tone.display(LinearImage.load(folder / "final.npz"), 1.0, TUNABLES)[0])
    assert after.mean() > before.mean()  # one stop brighter than the job's 0 EV
    assert not [entry for entry in folder.iterdir() if entry.name.endswith(".tmp")]
    assert engine.retone(folder, done["exposure"]["exposure_EV"], CONFIG)["image"] == str(folder / "final.png")
    assert np.array_equal(png_rgb(folder / "final.png"), before)


def test_retone_of_a_missing_folder_says_so(tmp_path):
    """Review focus 3: a job folder that is gone (pruned by keep-5, or deleted) gives `toned` without an image and a
    one-line message that names the folder; nothing raises, nothing is created."""
    folder = tmp_path / "pruned jöb"
    toned = engine.retone(folder, 0.5, CONFIG)
    assert (toned["type"], toned["job"], toned["image"], toned["exposure_EV"]) == ("toned", str(folder), None, 0.5)
    assert str(folder) in toned["message"] and "\n" not in toned["message"]
    assert not folder.exists()


def write_npz(folder, height=fixturegen.HEIGHT, width=fixturegen.WIDTH):
    """A final.npz of random light in `folder`, as a finished job leaves it."""
    folder.mkdir(parents=True, exist_ok=True)
    radiance = (np.random.default_rng(31).random((height, width, 3)) * 2).astype(np.float32)
    LinearImage(radiance, None, None, "auto").save(folder / "final.npz")


@pytest.mark.parametrize("trouble, named", [("no npz", "final.npz"), ("damaged npz", "final.npz"),
                                            ("png held open", "final.png")])
def test_retone_says_why_it_cannot(tmp_path, monkeypatch, trouble, named):
    """A folder without final.npz, a final.npz that cannot be read, or a final.png that another program holds open
    (Windows then refuses to replace it) give `toned` without an image and a one-line message naming the file;
    nothing raises and no temporary file is left."""
    folder = tmp_path / "job"
    folder.mkdir()
    if trouble == "damaged npz":
        (folder / "final.npz").write_bytes(b"not an archive")
    elif trouble == "png held open":
        write_npz(folder)

        def refuse(source, target):
            raise PermissionError(13, "The process cannot access the file because it is being used by another process")

        monkeypatch.setattr(os, "replace", refuse)
    toned = engine.retone(folder, -1.0, CONFIG)
    assert (toned["type"], toned["image"], toned["exposure_EV"]) == ("toned", None, -1.0), toned
    assert named in toned["message"] and "\n" not in toned["message"]
    assert not [entry for entry in folder.iterdir() if entry.name.endswith(".tmp")]


RETONE_SIZE = (768, 1024)  # height, width: TH-35 is a re-tone at 1024 x 768


def test_retone_at_1024_x_768_within_th35(tmp_path):
    """AC-31-2: a re-tone at 1024 x 768 takes at most TH-35 (`checks.retoneMax_s`, proposed); noise is the PNG
    encoder's worst case."""
    write_npz(tmp_path / "job", *RETONE_SIZE)
    started = time.monotonic()
    toned = engine.retone(tmp_path / "job", 1.0, CONFIG)
    elapsed = time.monotonic() - started
    assert toned["image"] is not None, toned
    assert elapsed <= TUNABLES["checks"]["retoneMax_s"], elapsed


def test_night_without_lights_is_black_not_error(tmp_path, probe):
    """Review focus 2. Denoising stays on: OIDN invents a few speckles on a black film and auto exposure would
    blow them up to white, so the image must be truly black."""
    done, _, _ = render(package(tmp_path / "job", point_light=False, sun=False), probe, device="cpu")
    assert done["type"] == "done", done
    image = pixels(done["images"]["png"])
    assert image.mean() < 0.01
    assert image.max() == 0


def test_portrait_dimensions(tmp_path, probe):
    done, _, _ = render(package(tmp_path / "job", width=48, height=64), probe, device="cpu")
    with Image.open(done["images"]["png"]) as image:
        assert image.size == (48, 64)


def test_job_folder_with_spaces_and_unicode(tmp_path, probe):
    """Review focus 1."""
    folder = tmp_path / "jöb Ω 1"
    done, events, _ = render(package(folder), probe, device="cpu")
    assert done["type"] == "done", done
    assert done["images"]["png"] == str(folder / "final.png")
    assert (folder / "final.png").is_file() and (folder / "final.exr").is_file()
    assert events.of("frame")[0]["image"] == str(folder / "preview.png")
    assert (folder / "renderer.log").is_file()


def test_preset_overrides_the_json_halts(tmp_path, probe):
    json_halts = {"haltSamples": 3, "haltTime_s": 60}
    preset = CONFIG.tunables["presets"]["draft"]
    from_json, events, _ = render(package(tmp_path / "a", json_halts), probe, device="cpu", denoise=False)
    assert {frame["target"] for frame in events.of("frame")} == {json_halts["haltSamples"]}
    from_preset, events, _ = render(package(tmp_path / "b", json_halts), probe, device="cpu", denoise=False,
                                    preset="draft")
    assert {frame["target"] for frame in events.of("frame")} == {preset["haltSamples"]}


TIME_HALT_S = 3  # the job's only halt in the slow Start() test
SLOW_START_S = 3.0  # a Start() this slow stands for a cold GPU's kernel compile (123 s on the Windows PC, R-T7d)
# Test slack. Alone, a frame arrived up to 0.3 s after the poll that computed its progress, and the job ended 0.3 to
# 0.7 s after its halt. A busy CPU slows the polls: with four of these tests at once on 18 cores, up to 1.1 s and 3 s
# (like the TH-04 and TH-05 tests, this one wants a quiet machine)
FRAME_COST_S = 1.0  # from the poll that computes a frame's progress to the frame's arrival


@pytest.mark.parametrize("start_delay_s", [0.0, SLOW_START_S])
def test_time_halt_counts_rendering_time_after_start_returns(tmp_path, probe, monkeypatch, start_delay_s):
    """Ruling R-T7d (AC-04-3): on a cold GPU, Start() compiles the kernels for about 2 minutes and cannot be
    interrupted; LuxCore's own time halt counted that compile, so a first Draft render (30 s) ended `done` with 0
    samples and a black image. The time halt counts rendering time from the moment Start() returns, and `progress`
    uses the same clock. Here Start() returns `start_delay_s` late (LuxCore's clock already running, as during a
    compile); the job still renders TIME_HALT_S after that, then ends as a halted job: not stopped, frames all along."""
    returned = []

    class SlowStart(pyluxcore.RenderSession):
        def Start(self):
            super().Start()
            time.sleep(start_delay_s)
            returned.append(time.monotonic())

    monkeypatch.setattr(pyluxcore, "RenderSession", SlowStart)
    halts = {"haltSamples": None, "haltTime_s": TIME_HALT_S}
    done, events, _ = render(package(tmp_path / "job", halts), probe, device="cpu", denoise=False)
    ended = time.monotonic()
    assert done["type"] == "done", done
    assert done["stopped"] is False
    assert "stopped: not denoised" not in done["notes"]
    assert TIME_HALT_S <= ended - returned[0] <= TIME_HALT_S + TH05  # the halt is seen as soon as a stop would be
    frames = [(at - returned[0], event) for at, event in events.timed if event["type"] == "frame"]
    assert frames[-1][0] >= TIME_HALT_S - TH04 - FRAME_SLACK_S  # previews all the way to the halt
    assert done["samples"] > frames[0][1]["samples"]  # still sampling after the first frame
    for since_start, frame in frames:  # percent of TIME_HALT_S since Start() returned, taken by the frame's poll
        assert 100 * (since_start - FRAME_COST_S) / TIME_HALT_S - 1 <= frame["progress"], (since_start, frame)
        assert frame["progress"] <= min(100, 100 * since_start / TIME_HALT_S), (since_start, frame)


def oidn_runs(folder):
    return sum("Applying single OIDN" in line for line in log_lines(folder))


def test_json_device_is_used_without_an_override(tmp_path, probe):
    """Ruling R19: the package JSON's quality.device is the default. With `auto` and a GPU the job would run on the
    GPU, and with `auto` and no GPU it would carry a note: neither happens for `cpu`."""
    done, _, _ = render(package(tmp_path / "job", {"device": "cpu"}), probe, denoise=False)
    assert done["type"] == "done", done
    assert done["device"] == "cpu"
    assert not any("CUDA" in note for note in done["notes"])


def test_json_device_gpu_without_a_cuda_gpu_is_no_device(tmp_path):
    """R19, on any machine: the JSON's `gpu` is honoured when the request says nothing (`auto` would render on the
    CPU with a note)."""
    result, _, _ = render(package(tmp_path / "job", {"device": "gpu"}), NO_GPU)
    assert (result["type"], result["code"]) == ("error", "no-device"), result


def test_request_device_beats_the_json(tmp_path):
    """R19: a request's device overrides the JSON's."""
    done, _, _ = render(package(tmp_path / "job", {"device": "gpu"}), NO_GPU, device="cpu", denoise=False)
    assert done["type"] == "done", done
    assert done["device"] == "cpu"


def test_json_denoise_false_runs_no_oidn(tmp_path, probe):
    """R19: the package JSON's quality.denoise is the default; the request says nothing."""
    done, _, _ = render(package(tmp_path / "job", {"denoise": False}), probe, device="cpu")
    assert done["type"] == "done", done
    assert done["times"]["denoise_s"] == 0
    assert oidn_runs(tmp_path / "job") == 0


@pytest.mark.parametrize("json_denoise, override, runs", [(False, True, 1), (True, False, 0)])
def test_request_denoise_beats_the_json(tmp_path, probe, json_denoise, override, runs):
    """R19: a request's denoise overrides the JSON's, either way (one OIDN run, for final.exr, final.npz and
    final.png)."""
    done, _, _ = render(package(tmp_path / "job", {"denoise": json_denoise}), probe, device="cpu", denoise=override)
    assert done["type"] == "done", done
    assert oidn_runs(tmp_path / "job") == runs
    assert (done["times"]["denoise_s"] > 0) is override


def test_auto_without_cuda_gpu_renders_on_cpu_with_a_note(tmp_path):
    done, _, _ = render(package(tmp_path / "job"), NO_GPU, device="auto")
    assert done["type"] == "done", done
    assert done["device"] == "cpu"
    assert any("CPU" in note for note in done["notes"])


def test_gpu_without_cuda_gpu_is_no_device(tmp_path):
    result, _, _ = render(package(tmp_path / "job"), NO_GPU, device="gpu")
    assert result["type"] == "error"
    assert result["code"] == "no-device"


def test_unreadable_package_is_bad_scene(tmp_path, probe):
    result, _, _ = render(tmp_path / "missing.sh3d_render.json", probe, device="cpu")
    assert result["type"] == "error"
    assert result["code"] == "bad-scene"


def test_out_of_memory_errors_get_their_own_code():
    cuda = RuntimeError("CUDA driver API error CUDA_ERROR_OUT_OF_MEMORY (code: 2, file:x.cpp, line: 1): out of memory")
    assert error_code(cuda, "internal") == "out-of-memory"
    assert error_code(MemoryError(), "internal") == "out-of-memory"
    assert error_code(RuntimeError("No Optix context"), "internal") == "internal"


def test_unwritable_lux_folder_is_internal_not_bad_scene(tmp_path, probe):
    """A disk problem while the scene is built (here: a regular file where the `lux/` folder must go, which fails for
    root too, unlike a read-only folder) is the renderer's, not the package's: `internal`, not `bad-scene`."""
    path = package(tmp_path / "job")
    (tmp_path / "job" / "lux").write_text("not a folder", encoding="utf-8")
    result, _, _ = render(path, probe, device="cpu")
    assert (result["type"], result["code"]) == ("error", "internal"), result
    assert "lux" in result["message"]


@pytest.mark.parametrize("failure, code", [
    (OSError(28, "No space left on device"), "internal"),  # disk full
    (PermissionError(13, "Permission denied"), "internal"),  # a file locked by antivirus
    (OSError("CUDA_ERROR_OUT_OF_MEMORY: out of memory"), "out-of-memory"),  # out-of-memory detection still wins
    (MemoryError(), "out-of-memory"),
    (RuntimeError("Wrong triangle count"), "bad-scene"),  # what LuxCore or the builder rejects stays a bad scene
    (ValueError("negative dimensions"), "bad-scene"),
])
def test_build_scene_failures_map_to_their_error_code(tmp_path, probe, monkeypatch, failure, code):
    def build_scene(pkg, work, config, should_stop, light_groups=False, sky_light="picture",
                    texture_plan=NOTHING_SHRUNK):
        raise failure

    monkeypatch.setattr(engine, "build_scene", build_scene)
    result, _, _ = render(package(tmp_path / "job"), probe, device="cpu")
    assert (result["type"], result["code"]) == ("error", code), result


# The kept scene (AC-40-2): the jobs of a test share one SceneCache, as the protocol server's jobs share its own.
FLOAT32_TOLERANCE = 1e-4  # LuxCore keeps the camera's field of view and screen window as float32
MOVED_VIEW_MIN = 0.05  # mean absolute difference (fraction of full scale) a moved camera must make: the view of this
# test measured 0.21, two renders of one view differ by up to 0.01 (noise at 16 samples)


def run_cpu(path, probe, cache):
    """One quick CPU job of the package at `path` through `cache`; it must end `done`. Returns (done, its phases)."""
    done, events, _ = render(path, probe, cache=cache, device="cpu", denoise=False)
    assert done["type"] == "done", done
    return done, events.phases()


def mean_difference(first, second):
    """Mean absolute difference of the two jobs' final.png (the same size), as a fraction of full scale."""
    return float(np.abs(pixels(first["images"]["png"]) - pixels(second["images"]["png"])).mean())


def watch_build_scene(monkeypatch, note=lambda: None):
    """Wraps engine.build_scene; the list this returns gets `note()` at each call, taken before the build starts."""
    calls, real = [], engine.build_scene

    def build_scene(*args, **kwargs):
        calls.append(note())
        return real(*args, **kwargs)

    monkeypatch.setattr(engine, "build_scene", build_scene)
    return calls


def test_the_same_package_twice_reuses_the_scene(tmp_path, probe, monkeypatch):
    """AC-40-2: an unchanged home (here a copy in another job folder) is not built again."""
    builds = watch_build_scene(monkeypatch)
    first_json = package(tmp_path / "first")
    shutil.copytree(tmp_path / "first", tmp_path / "second")
    cache = SceneCache()
    first, first_phases = run_cpu(first_json, probe, cache)
    second, second_phases = run_cpu(tmp_path / "second" / first_json.name, probe, cache)
    assert first_phases[0] == "loading" and first["sceneReused"] is False
    assert second_phases == ["reusing", "rendering", "finishing"] and second["sceneReused"] is True
    assert second["images"]["png"] == str(tmp_path / "second" / "final.png")
    assert (tmp_path / "second" / "final.png").is_file() and second["times"]["start_s"] >= 0
    assert second["samples"] >= 1 and second["stopped"] is False
    assert len(builds) == 1  # one build for the two jobs


def test_a_moved_camera_reuses_the_scene_and_moves_the_view(tmp_path, probe):
    """AC-40-2: the camera is not part of the scene, so a new view of the same home is not built again, and the new
    camera is the one rendered (the image is not the first one's)."""
    cache = SceneCache()
    first, _ = run_cpu(package(tmp_path / "first"), probe, cache)
    nearer = edited_package(tmp_path / "second", camera={"position": [1.2, 1.5, 1.4]})  # still looks south
    second, phases = run_cpu(nearer, probe, cache)
    assert phases[0] == "reusing" and second["sceneReused"] is True
    assert mean_difference(first, second) > MOVED_VIEW_MIN


def test_a_changed_light_builds_again(tmp_path, probe):
    """AC-40-2: the lights are part of the scene: a lamp of twice the power is a new scene."""
    cache = SceneCache()
    first_json = package(tmp_path / "first")
    run_cpu(first_json, probe, cache)
    lamps = json.loads(first_json.read_text(encoding="utf-8"))["lights"]["point"]
    stronger = edited_package(tmp_path / "second", lights={"point": [{**lamp, "power_W": 2 * lamp["power_W"]}
                                                                     for lamp in lamps]})
    second, phases = run_cpu(stronger, probe, cache)
    assert phases[0] == "loading" and second["sceneReused"] is False


def test_homes_in_turn_never_reuse_the_other_home(tmp_path, probe):
    """Review focus 1: home A, then B, then A again: every switch builds the scene, and the third image is A's, not
    the one B's kept scene would give."""
    cache = SceneCache()
    day, night = package(tmp_path / "a1"), package(tmp_path / "b", sun=False)
    results = [run_cpu(path, probe, cache) for path in (day, night, package(tmp_path / "a2"))]
    assert [phases[0] for _, phases in results] == ["loading", "loading", "loading"]
    assert [done["sceneReused"] for done, _ in results] == [False, False, False]
    (first, _), (other, _), (third, _) = results
    assert mean_difference(third, first) < mean_difference(third, other)


def truncate(glb):
    return glb[:len(glb) // 2]


def lone_surrogate_in_a_name(glb):
    """A node name that is not valid text: `json.loads` reads it, the fingerprint's canonical JSON cannot encode it."""
    document, binary = split_chunks(glb)
    document["nodes"][1]["name"] = "\ud800"
    return fixturegen.pack_glb(document, binary)


@pytest.mark.parametrize("damage", [truncate, lone_surrogate_in_a_name])
def test_a_damaged_glb_with_a_matching_hash_is_bad_scene_not_internal(tmp_path, probe, damage):
    """R8 for the fingerprint step: the scene's fingerprint is taken before it is parsed, and a `.glb` whose hash
    matches but whose content is damaged breaks it, not the renderer. No status goes out, and the scene kept for
    another home stays."""
    cache = SceneCache()
    run_cpu(package(tmp_path / "good"), probe, cache)
    kept = cache.fingerprint
    path = package(tmp_path / "bad")
    replace_glb(path, damage((tmp_path / "bad" / "room.glb").read_bytes()))
    result, events, _ = render(path, probe, cache=cache, device="cpu")
    assert (result["type"], result["code"]) == ("error", "bad-scene"), result
    assert "room.glb" in result["message"]
    assert events.phases() == []
    assert cache.fingerprint == kept


@pytest.mark.parametrize("damage", fixturegen.FLOOR_DAMAGES)
def test_arrays_that_disagree_with_a_matching_hash_end_bad_scene(tmp_path, probe, damage):
    """R8 (review Minor 1): such a `.glb` fingerprints, then fails to parse: `error` `bad-scene` after the `loading`
    status, before LuxCore is handed arrays it would read past."""
    path = package(tmp_path / "job")
    replace_glb(path, fixturegen.damage_floor((tmp_path / "job" / "room.glb").read_bytes(), damage))
    result, events, _ = render(path, probe, device="cpu")
    assert (result["type"], result["code"]) == ("error", "bad-scene"), result
    assert "room.glb cannot be read: GlbError" in result["message"]
    assert events.phases() == ["loading"]


def test_a_memory_error_while_fingerprinting_is_out_of_memory(tmp_path, probe, monkeypatch):
    """A `MemoryError` while a huge `.glb` is fingerprinted is the host's memory, not damage: `out-of-memory`, as the
    build step reports it (error_code). No status goes out, and the scene kept for another home stays."""
    cache = SceneCache()
    run_cpu(package(tmp_path / "good"), probe, cache)
    kept = cache.fingerprint

    def fingerprint(raw):
        raise MemoryError()

    monkeypatch.setattr(engine, "scene_fingerprint", fingerprint)
    result, events, _ = render(package(tmp_path / "big"), probe, cache=cache, device="cpu")
    assert (result["type"], result["code"]) == ("error", "out-of-memory"), result
    assert "room.glb" in result["message"]
    assert events.phases() == []
    assert cache.fingerprint == kept


@pytest.mark.parametrize("failure, code", [
    (RuntimeError("camera rejected"), "bad-scene"),  # what LuxCore rejects in the package's camera
    (MemoryError(), "out-of-memory"),  # out-of-memory detection still wins
])
def test_a_camera_failure_on_the_kept_scene_maps_as_on_a_build(tmp_path, probe, monkeypatch, failure, code):
    """On a fingerprint match only the camera is applied: when that fails, the job ends as a failure while building
    does (`bad-scene`, out of memory told apart), not `internal`. No status goes out."""
    cache = SceneCache()
    run_cpu(package(tmp_path / "first"), probe, cache)

    def apply_camera(scene, render_json):
        raise failure

    monkeypatch.setattr(engine, "apply_camera", apply_camera)  # the hit path's; build_scene calls its own
    result, events, _ = render(package(tmp_path / "second"), probe, cache=cache, device="cpu")
    assert (result["type"], result["code"]) == ("error", code), result
    assert events.phases() == []


def test_a_new_image_shape_reframes_the_kept_scene(tmp_path, probe):
    """Review focus 2 (AC-05-2): landscape, then portrait, then square, of one scene. Jobs 2 and 3 reuse it, and after
    each the kept scene's camera has the field of view and screen window of that job's image size."""
    cache = SceneCache()
    for index, (width, height) in enumerate([(96, 64), (64, 96), (64, 64)]):
        done, phases = run_cpu(package(tmp_path / str(index), width=width, height=height), probe, cache)
        assert phases[0] == ("reusing" if index else "loading")
        with Image.open(done["images"]["png"]) as image:
            assert image.size == (width, height)
        camera = cache.get(cache.fingerprint, NOTHING_SHRUNK)[0].ToProperties()
        assert camera.Get("scene.camera.fieldofview").GetFloat() == pytest.approx(
            camera_fov_deg(fixturegen.HORIZONTAL_FOV_DEG, width, height), abs=FLOAT32_TOLERANCE)
        assert camera.Get("scene.camera.screenwindow").GetFloats() == pytest.approx(
            screen_window(width, height), abs=FLOAT32_TOLERANCE)


def test_a_failure_while_rendering_keeps_the_scene_for_the_next_job(tmp_path, probe, monkeypatch):
    """Review focus 3: a job that runs out of memory in Start() (the scene was built before) ends `error`
    `out-of-memory`; the next job of the home takes the kept scene and ends `done`."""
    starts = []

    class FailingFirstStart(pyluxcore.RenderSession):
        def Start(self):
            starts.append(1)
            if len(starts) == 1:
                raise RuntimeError("CUDA driver API error CUDA_ERROR_OUT_OF_MEMORY (code: 2): out of memory")
            super().Start()

    monkeypatch.setattr(pyluxcore, "RenderSession", FailingFirstStart)
    cache = SceneCache()
    failed, events, _ = render(package(tmp_path / "first"), probe, cache=cache, device="cpu", denoise=False)
    assert (failed["type"], failed["code"]) == ("error", "out-of-memory"), failed
    assert events.phases() == ["loading"]
    done, phases = run_cpu(package(tmp_path / "second"), probe, cache)
    assert phases[0] == "reusing" and done["sceneReused"] is True and done["stopped"] is False


def test_the_old_scene_is_dropped_before_a_new_one_is_built(tmp_path, probe, monkeypatch):
    """Review focus 4: when another home is built, the kept one is already gone, so host memory never holds two."""
    cache = SceneCache()
    held = watch_build_scene(monkeypatch, lambda: cache.fingerprint)
    run_cpu(package(tmp_path / "a"), probe, cache)
    day = cache.fingerprint
    assert day is not None
    run_cpu(package(tmp_path / "b", sun=False), probe, cache)
    assert held == [None, None]  # nothing was kept when either build began
    assert cache.fingerprint not in (None, day)  # and the second home is kept now


def test_a_failed_build_leaves_the_shared_cache_empty(tmp_path, probe, monkeypatch):
    """Task 4: a home is kept; another home's build then fails. The kept home was dropped when that build began and
    nothing new is kept: the shared cache is empty, and the next job of either home loads again."""
    cache = SceneCache()
    run_cpu(package(tmp_path / "kept"), probe, cache)
    assert cache.fingerprint is not None

    def build_scene(pkg, work, config, should_stop, light_groups=False, sky_light="picture",
                    texture_plan=NOTHING_SHRUNK):
        raise RuntimeError("Wrong triangle count")

    monkeypatch.setattr(engine, "build_scene", build_scene)
    result, events, _ = render(package(tmp_path / "other", sun=False), probe, cache=cache, device="cpu")
    assert (result["type"], result["code"]) == ("error", "bad-scene"), result
    assert events.phases() == ["loading"]
    assert cache.fingerprint is None


def test_a_stop_while_reusing_keeps_the_scene(tmp_path, probe):
    """Review focus 5 (AC-07-1): a stop that arrives with the `reusing` status ends the job `done` (stopped) within
    TH-05, with no session; the scene is still kept and serves the next job."""
    cache = SceneCache()
    run_cpu(package(tmp_path / "a"), probe, cache)
    events, jobs = Events(), []

    def emit(event):
        events(event)
        if event.get("phase") == "reusing":
            jobs[0].stop()

    path = package(tmp_path / "b")
    jobs.append(RenderJob(RenderRequest(path, device="cpu", denoise=False), emit, CONFIG, probe, cache))
    started = time.monotonic()
    done = jobs[0].run()
    assert events.phases() == ["reusing"]
    assert_stopped_before_rendering(done, tmp_path / "b", started)
    assert done["sceneReused"] is True
    after, phases = run_cpu(package(tmp_path / "c"), probe, cache)
    assert phases[0] == "reusing" and after["stopped"] is False


def test_a_stop_while_the_package_is_fingerprinted_changes_nothing(tmp_path, probe, monkeypatch):
    """AC-07-1: a stop that comes while the package is read and fingerprinted (neither can be interrupted) is seen as
    soon as that is over, before anything is built or dropped: no status, `done` stopped, and the scene kept for the
    other home stays."""
    cache, jobs = SceneCache(), []
    run_cpu(package(tmp_path / "other", sun=False), probe, cache)
    kept = cache.fingerprint
    real = engine.scene_fingerprint

    def fingerprint_then_stop(raw):
        jobs[0].stop()
        return real(raw)

    monkeypatch.setattr(engine, "scene_fingerprint", fingerprint_then_stop)
    events = Events()
    jobs.append(RenderJob(RenderRequest(package(tmp_path / "job"), device="cpu"), events, CONFIG, probe, cache))
    started = time.monotonic()
    done = jobs[0].run()
    assert events.phases() == []
    assert_stopped_before_rendering(done, tmp_path / "job", started)
    assert done["sceneReused"] is False
    assert cache.fingerprint == kept


def test_a_kept_scene_does_not_need_the_first_jobs_folder(tmp_path, probe):
    """The client deletes old job folders (`client.keepJobs`): once parsed, a scene keeps its textures in memory, so a
    reused scene renders with the folder it was built in gone."""
    cache = SceneCache()
    run_cpu(package(tmp_path / "first", texture=b"png"), probe, cache)
    shutil.rmtree(tmp_path / "first")
    done, phases = run_cpu(package(tmp_path / "second", texture=b"png"), probe, cache)
    assert phases[0] == "reusing"
    assert pixels(done["images"]["png"]).max() > 0


MESH_LIGHT = {"objectId": "pieceOfFurniture-lamp-1", "node": 1, "material": 0, "area_m2": 0.04, "power_W": 3.0,
              "color": [1, 1, 1], "visibleToCamera": True, "sh3dPower": 0.5}  # the fixture's floor: node 1, material 0
AREA_LIGHT = {"kind": "ceilingLight", "roomId": "room-1", "polygon": [[0, 0, 2.49], [0, 4, 2.49], [4, 4, 2.49]],
              "normal": [0, 0, -1], "power_W": 10.0, "color": [1, 1, 1], "oneSided": True, "visibleToCamera": False}
CEILING_SPHERE = {"kind": "ceilingLight", "roomId": "room-1", "position": [2, 2, 2.25], "radius_m": 0.2, "power_W": 27.0,
                  "color": [1, 1, 1], "visibleToCamera": False}


def render_notes(path, probe):
    """`done.notes` of a quick CPU render of the package at `path`."""
    done, _, _ = render(path, probe, device="cpu", denoise=False)
    assert done["type"] == "done", done
    return done["notes"]


def camera_with(lens):
    """The camera fields that set `lens`; the schema asks for a `dof` with the normal lens only."""
    dof = {"dof": {"focusDistance_m": 2.5, "lensRadius_m": 0.01}} if lens == "normal" else {}
    return {"lens": lens, **dof}


@pytest.mark.parametrize("lens, notes", [("normal", []), ("fisheye", [FISHEYE_NOTE]), ("spherical", [])])
def test_AC_05_1_only_the_fisheye_is_noted(tmp_path, probe, lens, notes):
    """Depth of field and Spherical are rendered as themselves (LuxCore's thin lens and environment cameras); the Fisheye is
    rendered as the Default lens, and says so."""
    path = edited_package(tmp_path / "job", camera=camera_with(lens))
    assert render_notes(path, probe) == notes


@pytest.mark.parametrize("lights, notes", [
    ({"mesh": [MESH_LIGHT]}, []),
    ({"area": [AREA_LIGHT]}, []),
    ({"ceiling": [CEILING_SPHERE]}, []),
    ({"mesh": [MESH_LIGHT], "area": [AREA_LIGHT]}, []),
    ({"mesh": [MESH_LIGHT], "ceiling": [CEILING_SPHERE]}, []),
    ({"mesh": [{**MESH_LIGHT, "node": 99}]}, ["mesh light pieceOfFurniture-lamp-1 has no geometry"]),
], ids=["mesh", "area", "ceiling", "mesh-and-area", "mesh-and-ceiling", "mesh-without-geometry"])
def test_mesh_and_area_lights_are_rendered_without_a_note(tmp_path, probe, lights, notes):
    """Mesh lights and ceiling lights (the polygons of 0.2.0, the spheres of 0.3.0) are rendered: no note, unless a mesh
    light matches no geometry."""
    assert render_notes(edited_package(tmp_path / "job", lights=lights), probe) == notes


def test_AC_19_1_a_ceiling_light_alone_lights_a_night_room(tmp_path, probe):
    """A night room with no point light and no sun is black; the same room with its ceiling light is not, and turning
    the light on is a change of the scene (the kept scene is not reused: GPU Photo's box reloads, design section 9)."""
    def night(folder, ceiling_light):
        path = fixturegen.make_package(folder, sun=False, point_light=False)
        if ceiling_light:  # the fixture room's outline, 4 x 4 m, 1 cm under its 2.5 m ceiling
            data = json.loads(path.read_text(encoding="utf-8"))
            polygon = [[0, 0, 2.49], [0, 4, 2.49], [4, 4, 2.49], [4, 0, 2.49]]
            data["lights"]["area"] = [{**AREA_LIGHT, "polygon": polygon, "power_W": 39.4}]
            path.write_text(json.dumps(data), encoding="utf-8")
        return path

    cache = SceneCache()
    dark, _, _ = render(night(tmp_path / "dark", False), probe, cache=cache, device="cpu", denoise=False)
    assert dark["notes"] == ["the scene has no light source: the image is black"]
    lit, events, _ = render(night(tmp_path / "lit", True), probe, cache=cache, device="cpu", denoise=False)
    assert lit["notes"] == [] and lit["sceneReused"] is False and "reusing" not in events.phases()
    assert pixels(lit["images"]["png"]).max() > 0.1


def test_AC_19_1_a_ceiling_sphere_alone_lights_a_night_room(tmp_path, probe):
    """A night room with no point light and no sun is black; the same room with SunFlow's ceiling sphere (`lights.ceiling`,
    renderer 0.3.0) is not, and turning the light on is a change of the scene: the kept scene is not reused."""
    def night(folder, ceiling_light):
        path = fixturegen.make_package(folder, sun=False, point_light=False)
        if ceiling_light:  # the fixture room's centre, 25 cm under its 2.5 m ceiling
            data = json.loads(path.read_text(encoding="utf-8"))
            data["lights"]["ceiling"] = [CEILING_SPHERE]
            path.write_text(json.dumps(data), encoding="utf-8")
        return path

    cache = SceneCache()
    dark, _, _ = render(night(tmp_path / "dark", False), probe, cache=cache, device="cpu", denoise=False)
    assert dark["notes"] == ["the scene has no light source: the image is black"]
    lit, events, _ = render(night(tmp_path / "lit", True), probe, cache=cache, device="cpu", denoise=False)
    assert lit["notes"] == [] and lit["sceneReused"] is False and "reusing" not in events.phases()
    assert pixels(lit["images"]["png"]).max() > 0.1


def test_AC_11_2_a_mesh_light_alone_lights_a_night_room(tmp_path, probe):
    """A night room with no point light and no sun is black; the same room with its ceiling as a mesh light is not, and
    a change of the lamp's power is a change of the scene (the kept scene is not reused)."""
    def night(folder, power_W=None):
        path = fixturegen.make_package(folder, sun=False, point_light=False)
        if power_W is not None:  # node 2, material 1: the ceiling, which faces down into the room
            data = json.loads(path.read_text(encoding="utf-8"))
            data["lights"]["mesh"] = [{**MESH_LIGHT, "node": 2, "material": 1, "area_m2": 16.0, "power_W": power_W}]
            path.write_text(json.dumps(data), encoding="utf-8")
        return path

    cache = SceneCache()
    dark, _, _ = render(night(tmp_path / "dark"), probe, cache=cache, device="cpu", denoise=False)
    assert dark["notes"] == ["the scene has no light source: the image is black"]
    lit, _, _ = render(night(tmp_path / "lit", 100.0), probe, cache=cache, device="cpu", denoise=False)
    assert lit["notes"] == [] and lit["sceneReused"] is False
    assert pixels(lit["images"]["png"]).max() > 0.1
    brighter, events, _ = render(night(tmp_path / "brighter", 400.0), probe, cache=cache, device="cpu", denoise=False)
    assert brighter["sceneReused"] is False and "reusing" not in events.phases()


@pytest.mark.parametrize("pipeline", [{"tonemap": "linear"}, {"tonemap": "filmic"}, {"exposure_EV": 1.5},
                                      {"exposure_EV": -0.5, "tonemap": "linear"}])
def test_image_pipeline_settings_are_applied_without_a_note(tmp_path, probe, pipeline):
    """The renderer tones the image itself now (tone.display): every tonemap and exposure is applied, so there is
    nothing to note."""
    assert render_notes(edited_package(tmp_path / "job", imagePipeline=pipeline), probe) == []


def test_pinhole_point_lights_and_default_pipeline_have_no_phase_1_note(tmp_path, probe):
    """The fixture is a pinhole camera with a point light only, `auto` tonemap and 0 EV: nothing to say, whether the
    package says so with explicit values (as the exporter writes them) or not."""
    assert render_notes(edited_package(tmp_path / "job", imagePipeline={"tonemap": "auto", "exposure_EV": 0}),
                        probe) == []
    assert render_notes(edited_package(tmp_path / "again", camera={"lens": "pinhole"}, lights={"mesh": [], "area": []}),
                        probe) == []


def test_the_phase_1_notes_together(tmp_path, probe):
    """The Fisheye's lens note is the only Phase 1 note left: ceiling lights are rendered (Phase 2 Plan 2)."""
    path = edited_package(tmp_path / "job", camera=camera_with("fisheye"),
                          lights={"area": [AREA_LIGHT]}, imagePipeline={"tonemap": "filmic"})
    assert render_notes(path, probe) == [FISHEYE_NOTE]


def test_AC_16_2_a_spherical_job_writes_exactly_its_packages_size(tmp_path, probe):
    """A Spherical package's image is its width x width / 2 (TH-25): the job's films, previews and final image are that
    size, whatever the environment camera draws, and it needs no note."""
    path = fixturegen.make_package(tmp_path / "job", lens="spherical", width=64, height=32)
    done, events, _ = render(path, probe, device="cpu", denoise=False)
    assert done["type"] == "done", done
    assert done["notes"] == []
    for image in (done["images"]["png"], tmp_path / "job" / "preview.png"):
        with Image.open(image) as picture:
            assert picture.size == (64, 32)
    assert len(events.of("frame")) >= 1


def sky_layer_fields(image):
    """LinearImage's sky layers, by name (None: absent)."""
    return {name: getattr(image, name) for name in ("sky_mask", "sky_colour", "sky_radiance", "sky_transmission", "sky_glow")}


def picture_package_at_turbidity(folder, turbidity):
    """A day package with a sky picture whose sun's turbidity is `turbidity` (fixturegen writes 6)."""
    path = package(folder, glass=False, sky_texture=sky_picture())
    render = json.loads(path.read_text(encoding="utf-8"))
    render["environment"]["sun"]["turbidity"] = turbidity
    path.write_text(json.dumps(render), encoding="utf-8")
    return path


def test_BL_165_the_cited_suns_turbidity_note_is_in_renderer_log_not_in_done_notes(tmp_path, probe):
    """Renderer 0.11.1 (Suhayb, 13 Dec 2026): a day job with a sky picture whose sun's turbidity is `sky.sunTurbidity`, the
    cited value plugin 0.4.3 exports, says nothing in `done.notes` (GPU Photo shows them) and puts the elevation factors'
    turbidity note in renderer.log; a turbidity that is neither the cited value nor the factors' (6) still gets the note in
    `done.notes`; the factors' own turbidity gets none. A second job of the kept scene logs the note again (its log is its
    own)."""
    cited = TUNABLES["sky"]["sunTurbidity"]
    table = TUNABLES["sky"]["elevationFactorsTurbidity"]
    other = 4.3
    assert other not in (cited, table)
    note = scene_loader.SKY_TURBIDITY_NOTE

    def logged(folder, text):
        return any(text in line for line in log_lines(folder))

    cache = SceneCache()
    folder = tmp_path / "cited"
    done, _, _ = render(picture_package_at_turbidity(folder, cited), probe, cache=cache, device="cpu", denoise=False)
    assert done["type"] == "done", done
    assert done["notes"] == []
    assert done["sceneReused"] is False
    assert logged(folder, note.format(table=table, turbidity=cited))
    again, _, _ = render(folder / "room.sh3d_render.json", probe, cache=cache, device="cpu", denoise=False)
    assert again["type"] == "done" and again["notes"] == [], again
    assert again["sceneReused"] is True, "the second job is of the kept scene, not a rebuilt one"
    assert logged(folder, note.format(table=table, turbidity=cited))  # the kept scene's job, its log written anew

    folder = tmp_path / "other"
    done, _, _ = render(picture_package_at_turbidity(folder, other), probe, device="cpu", denoise=False)
    assert done["type"] == "done", done
    assert done["notes"] == [note.format(table=table, turbidity=other)]
    assert not logged(folder, note.format(table=table, turbidity=other))

    folder = tmp_path / "table"
    done, _, _ = render(picture_package_at_turbidity(folder, table), probe, device="cpu", denoise=False)
    assert done["type"] == "done", done
    assert done["notes"] == []
    assert not logged(folder, "sky: the elevation factors")


def test_BL_008_a_lens_the_sky_code_does_not_know_gets_no_sky_layers_and_a_note(tmp_path, probe, monkeypatch):
    """A day job with a sky picture whose rendered lens is not one the sky code maps (sky_colour.MAPPED_LENSES; here the
    Spherical lens taken out of it) gets no sky view, no sky outputs, no sky layers in final.npz and previews, and one note
    that names the lens: its windows show the rendered sky (the picture is in the scene as the sun's light, the layers only
    paint it). A job of a lens it maps has its layers and no note."""
    asked = []
    real = engine.film_outputs
    folder = tmp_path / "job"
    with monkeypatch.context() as patch:
        patch.setattr(sky_colour, "MAPPED_LENSES", ("pinhole", "normal"))
        patch.setattr(engine, "film_outputs", lambda *args, **kwargs: asked.append((args, kwargs)) or real(*args, **kwargs))
        patch.setattr(engine, "sky_view", lambda *args: pytest.fail("the sky view is worked out for an unmapped lens"))
        done, events, _ = render(package(folder, glass=False, sky_texture=sky_picture(), lens="spherical", width=64,
                                         height=32), probe, device="cpu", denoise=False)
    assert done["type"] == "done", done
    assert done["notes"] == [engine.SKY_LENS_NOTE.format(lens="spherical")]
    assert "spherical" in done["notes"][0] and done["notes"][0].startswith("sky: ")
    assert asked and all(call[0][3] is False for call in asked), asked  # film_outputs(folder, denoise, unlit, sky, ...)
    assert set(sky_layer_fields(LinearImage.load(folder / "final.npz")).values()) == {None}
    assert len(events.of("frame")) >= 1
    mapped, _, _ = render(package(tmp_path / "mapped", glass=False, sky_texture=sky_picture(), lens="spherical", width=64,
                                  height=32), probe, device="cpu", denoise=False)
    assert mapped["notes"] == []
    assert LinearImage.load(tmp_path / "mapped" / "final.npz").sky_mask is not None


def test_AC_16_1_a_denoised_final_rebases_its_sky_over_the_lens_blur(tmp_path, probe, monkeypatch):
    """The rebase of a denoised final looks for the wall beside a rim as far as the job's rim is wide:
    `skyLayers.rebaseRadius_px` plus the blur of the thin lens at infinity (a 5 cm lens radius focused at 1 m, 63 degrees
    across 64 px: 3 px), and plain `skyLayers.rebaseRadius_px` for a pinhole."""
    radii = []
    real = engine.rebase_on_denoised
    monkeypatch.setattr(engine, "rebase_on_denoised", lambda *args: radii.append(args[4]) or real(*args))
    for name, extra, rim in (("pinhole", {}, 0), ("thin", {"lens": "normal", "lens_radius_m": 0.05, "focus_distance_m": 1.0}, 3)):
        done, _, _ = render(package(tmp_path / name, glass=False, sky_texture=sky_picture(), **extra), probe, device="cpu",
                            denoise=True)
        assert done["type"] == "done", done
        assert radii.pop() == TUNABLES["skyLayers"]["rebaseRadius_px"] + rim, name
    assert radii == []


def test_AC_16_2_a_spherical_job_on_a_kept_scene_reuses_it_and_paints_its_sky(tmp_path, probe):
    """Review focus 1. A pinhole job, then the same package as a Spherical one (64 x 32) on the same cache, then a pinhole job
    again: the second reuses the kept scene (the fingerprint ignores the camera) and paints its sky along the environment
    camera's rays, its sky_colour the picture as sky_colour_image gives it for that camera; the third has the first's sky
    layers again, nothing of the panorama's directions left behind."""
    cache = SceneCache()
    look = {"position": (2.0, 2.0, 1.5), "forward": (0.0, -1.0, 0.0)}  # nearer the window than the fixture's own camera

    def job(name, lens):
        return package(tmp_path / name, glass=False, sky_texture=sky_picture(), lens=lens, width=64, height=32, camera=look)

    layers = {}
    for name, lens in (("first", "pinhole"), ("panorama", "spherical"), ("last", "pinhole")):
        done, _, _ = render(job(name, lens), probe, device="cpu", denoise=False, cache=cache)
        assert done["type"] == "done" and done["notes"] == [], (name, done)
        assert done["sceneReused"] is (name != "first"), name
        layers[name] = LinearImage.load(tmp_path / name / "final.npz")
    data = json.loads((tmp_path / "panorama" / "room.sh3d_render.json").read_text(encoding="utf-8"))
    assert data["camera"]["lens"] == "spherical"
    with Image.open(io.BytesIO(sky_picture())) as picture:
        pixels = np.asarray(picture.convert("RGB"))
    expected = sky_colour_image(pixels, data["camera"], 64, 32)
    assert np.array_equal(layers["panorama"].sky_colour, expected)
    assert layers["panorama"].sky_mask.max() > 0.5  # the open window is in the panorama (a few pixels wide)
    first, last = layers["first"], layers["last"]
    assert np.array_equal(last.sky_colour, first.sky_colour)  # the picture along the pinhole's rays: exact
    assert np.abs(last.sky_mask - first.sky_mask).max() <= 0.2  # the film's samples differ from job to job
    window = (first.sky_mask >= 0.99) & (last.sky_mask >= 0.99)
    assert window.any() and np.allclose(last.sky_radiance[window], first.sky_radiance[window], rtol=0.3)
    assert last.sky_transmission[window] == pytest.approx(1.0, abs=1e-4) and first.sky_transmission[window] == pytest.approx(1.0, abs=1e-4)
    assert not np.array_equal(layers["panorama"].sky_colour, layers["first"].sky_colour)


def seam_ratio(radiance):
    """How much a panorama's seam shows (Plan 7 Task 1, on luminance): the mean |column 0 - column W - 1| over the mean
    |column c - column c + 1| of the interior (its first and last 8 columns left out)."""
    y = tone.luminance(radiance)
    return float(np.abs(y[:, 0] - y[:, -1]).mean() / np.abs(np.diff(y[:, 8:-8], axis=1)).mean())


def panorama_finals(tmp_path, probe, monkeypatch, device, width, height):
    """final.npz's radiance of a denoised Spherical job, once with the configured pad (`render.panoramaDenoisePad_px`) and
    once with the pad at 0: the same wrapped recipe with no columns added (the stub film and OIDN, nothing wrapped)."""
    pad = TUNABLES["render"]["panoramaDenoisePad_px"]
    assert pad > 0
    finals = {}
    for name, columns in (("padded", pad), ("unpadded", 0)):
        with monkeypatch.context() as patch:
            patch.setitem(TUNABLES["render"], "panoramaDenoisePad_px", columns)
            done, _, _ = render(package(tmp_path / name, lens="spherical", width=width, height=height), probe,
                                device=device, denoise=True)
        assert done["type"] == "done" and done["device"] == device, done
        finals[name] = LinearImage.load(tmp_path / name / "final.npz").radiance
    return finals


def test_AC_16_2_a_denoised_panorama_has_no_seam(tmp_path, probe, monkeypatch):
    """A 128 x 64 Spherical job on the CPU, denoised: its first and last columns are one column apart round the back, so
    final.npz must not show a seam there. LuxCore's own denoise treats the two edges as the edges of an image and leaves
    them 3.8 times as far apart as neighbouring columns (the spike's figure); the wrapped denoise (the film's edges
    added to a padded film, `render.panoramaDenoisePad_px` columns each side) brings that below the pad-0 run's, and
    to within what the interior's own neighbouring columns differ by (their 95th percentile)."""
    finals = panorama_finals(tmp_path, probe, monkeypatch, "cpu", 128, 64)
    assert seam_ratio(finals["padded"]) < seam_ratio(finals["unpadded"])
    y = tone.luminance(finals["padded"])
    seam = np.abs(y[:, 0] - y[:, -1]).mean()
    assert seam <= np.percentile(np.abs(np.diff(y[:, 8:-8], axis=1)).mean(axis=0), 95)


@pytest.mark.gpu
def test_AC_16_2_a_denoised_panorama_has_no_seam_on_the_gpu(tmp_path, probe, monkeypatch):
    """The same on a CUDA film (PATHOCL), 256 x 128: the stub session is a CPU one whatever the job's device, and AddFilm
    takes the GPU film's pixels as well."""
    if devices.cuda_selection(pyluxcore.GetOpenCLDeviceList()) is None:
        pytest.skip("no CUDA GPU")
    finals = panorama_finals(tmp_path, probe, monkeypatch, "gpu", 256, 128)
    assert seam_ratio(finals["padded"]) < seam_ratio(finals["unpadded"])


@pytest.mark.parametrize("lens, denoise, stop_after_s", [("pinhole", True, None), ("normal", True, None),
                                                          ("fisheye", True, None), ("spherical", False, None),
                                                          ("spherical", True, STOP_AFTER_S)])
def test_AC_16_2_only_a_panoramas_final_image_is_wrapped(tmp_path, probe, monkeypatch, lens, denoise, stop_after_s):
    """The wrap is for a denoised Spherical job's finished image alone: a pinhole, a Depth of field and a Fisheye job (drawn
    as the Default lens) that are denoised, a Spherical one that is not, and a denoised Spherical one that was stopped
    (ruling R17: not denoised at all) never ask for it."""
    def refuse(*args, **kwargs):
        raise AssertionError("wrapped_denoise was called")

    monkeypatch.setattr(engine, "wrapped_denoise", refuse)
    extra = {"lens_radius_m": 0.05, "focus_distance_m": 1.0} if lens == "normal" else {}
    shape = {"width": 64, "height": 32} if lens == "spherical" else {}
    quality = LONG_RENDER if stop_after_s else None  # a render only stop() ends
    done, _, _ = render(package(tmp_path / "job", quality, lens=lens, **shape, **extra), probe, device="cpu",
                        denoise=denoise, stop_after_s=stop_after_s)
    assert done["type"] == "done", done
    assert done["stopped"] is (stop_after_s is not None)
    if stop_after_s:
        assert "stopped: not denoised" in done["notes"]


def test_AC_16_2_final_png_of_a_panorama_is_its_final_npz_toned(tmp_path, probe):
    """A denoised panorama's final.npz holds the wrapped denoise, final.png is that toned (byte for byte, as every job's),
    and final.exr is LuxCore's own unwrapped denoise, saved before the wrapped one ran: UpdateOutputFloat refuses
    RGB_IMAGEPIPELINE, so the EXR cannot hold the crop (spike D6)."""
    folder = tmp_path / "job"
    done, _, _ = render(package(folder, lens="spherical", width=64, height=32), probe, device="cpu", denoise=True)
    assert done["type"] == "done", done
    assert_png_is_the_toned_npz(done, folder)
    assert (folder / "final.exr").is_file() and done["images"]["exr"] == str(folder / "final.exr")
    lines = log_lines(folder)
    runs = [index for index, line in enumerate(lines) if "Applying single OIDN" in line]
    exr = next(index for index, line in enumerate(lines) if "Outputting film:" in line and "final.exr" in line)
    assert len(runs) == 2 and runs[0] < exr < runs[1]  # LuxCore's own run saves the EXR; the padded film's follows


def test_AC_16_2_a_panorama_whose_wrap_fails_keeps_lux_cores_own_denoise(tmp_path, probe, monkeypatch):
    """The wrap runs after LuxCore's own denoise has the whole image: when it fails (out of memory, the stub session not
    finishing) the job still ends `done`, final.npz holds LuxCore's own denoised radiance (the pixels final.exr was
    saved from), final.png is that toned, and one note says why the edges are not wrapped."""
    own = []
    write_final = RenderJob._write_final

    def spy(self, film, *args, **kwargs):
        image = np.empty((film.GetHeight(), film.GetWidth(), 3), dtype=np.float32)
        film.GetOutputFloat(pyluxcore.FilmOutputType.RGB_IMAGEPIPELINE, image, engine.LINEAR)
        own.append(image[::-1].copy())
        return write_final(self, film, *args, **kwargs)

    def fail(*args, **kwargs):
        raise MemoryError("the padded film")

    monkeypatch.setattr(RenderJob, "_write_final", spy)
    monkeypatch.setattr(engine, "wrapped_denoise", fail)
    folder = tmp_path / "job"
    done, _, _ = render(package(folder, lens="spherical", width=64, height=32), probe, device="cpu", denoise=True)
    assert done["type"] == "done", done
    assert done["notes"] == [engine.PANORAMA_WRAP_NOTE.format(reason="MemoryError: the padded film")]
    assert np.array_equal(LinearImage.load(folder / "final.npz").radiance, own[0])
    assert_png_is_the_toned_npz(done, folder)
    assert (folder / "final.exr").is_file()


def test_AC_16_2_a_stub_session_that_does_not_finish_raises(monkeypatch):
    """The stub session's one sample takes milliseconds: a session still running after _WRAP_SESSION_TIMEOUT_S ends in a
    TimeoutError (the engine then keeps LuxCore's own denoise)."""
    monkeypatch.setattr(engine, "_WRAP_SESSION_TIMEOUT_S", -1.0)  # already over at the first look
    properties = pyluxcore.Properties()
    for name, value in {"film.width": 8, "film.height": 6, "film.opencl.enable": False,
                        "film.outputs.0.type": "RGB", "film.outputs.0.filename": "rgb.exr"}.items():
        properties.Set(pyluxcore.Property(name, value))
    devices.init_luxcore()
    with pytest.raises(TimeoutError, match="did not finish one sample"):
        engine.wrapped_denoise(pyluxcore.Film(properties, True, False), 3, 0.0)


def test_AC_16_2_the_padded_film_carries_every_radiance_group_of_the_job(tmp_path, probe, monkeypatch):
    """The stub session's lights stand in each radiance group of the job's film, so AddFilm adds every group exactly: a
    Spherical day job with a glowing globe before a window has four (the scene, two sky markers and the glow), and with no
    pad the wrapped denoise of its film is LuxCore's own LINEAR output of that film, the same OIDN run on the same pixels
    (a padded film that kept one group of three was off by up to 45 in the spike). Recorded while the job writes its final
    images, the session halted but alive."""
    import test_lamp_glow

    seen = []
    write_final = RenderJob._write_final

    def spy(self, film, *args, **kwargs):
        own = np.empty((film.GetHeight(), film.GetWidth(), 3), dtype=np.float32)
        film.GetOutputFloat(pyluxcore.FilmOutputType.RGB_IMAGEPIPELINE, own, engine.LINEAR)
        seen.append((film.GetRadianceGroupCount(), own[::-1], engine.wrapped_denoise(film, 0, 0.0)))
        return write_final(self, film, *args, **kwargs)

    monkeypatch.setattr(RenderJob, "_write_final", spy)
    path = fixturegen.make_package(tmp_path / "job", sun=True, sky_texture=test_lamp_glow.SKY_MAP, glass=False,
                                   lamp_at=test_lamp_glow.DAY_LAMP_AT, lamp_body="glass", lens="spherical", width=64,
                                   height=32, camera={"position": (2.0, 1.5, 1.2), "forward": (0.0, -1.0, 0.0)})
    done, _, _ = render(path, probe, device="cpu", denoise=True)
    assert done["type"] == "done", done
    groups, own, unpadded = seen[0]
    assert groups == 4
    assert np.allclose(unpadded, own, rtol=1e-4, atol=1e-6), np.abs(unpadded - own).max()


@pytest.mark.parametrize("pad", [0, 3, 100])
def test_AC_16_2_wrapped_denoise_gives_the_films_own_shape_whatever_the_pad(pad):
    """(height, width, 3) float32, top row first, for no pad, a pad and a pad wider than the film (limited to its width)."""
    properties = pyluxcore.Properties()
    for name, value in {"film.width": 8, "film.height": 6, "film.opencl.enable": False,
                        "film.outputs.0.type": "RGB", "film.outputs.0.filename": "rgb.exr",
                        "film.outputs.1.type": "ALBEDO", "film.outputs.1.filename": "albedo.exr",
                        "film.outputs.2.type": "AVG_SHADING_NORMAL", "film.outputs.2.filename": "normal.exr"}.items():
        properties.Set(pyluxcore.Property(name, value))
    devices.init_luxcore()
    image = engine.wrapped_denoise(pyluxcore.Film(properties, True, False), pad, 0.0)
    assert image.shape == (6, 8, 3) and image.dtype == np.float32 and image.flags["C_CONTIGUOUS"]


def test_cuda_selection_uses_the_first_cuda_entry_only():
    """Task 1: on Windows the GPU is listed twice as OPENCL_GPU and once as CUDA_GPU; only the CUDA entry is used."""
    assert devices.cuda_selection(WINDOWS_DEVICE_LIST) == ("0001", "NVIDIA GeForce RTX 3070 Ti")
    assert devices.cuda_selection(WINDOWS_DEVICE_LIST[:3]) is None
    assert devices.cuda_selection([]) is None


def luxcore_settings(*, gpu: bool, denoise: bool = True, optix: bool = False, unlit: bool = False,
                     halts: _Halts = _Halts(samples=16, time_s=None, depth=8),
                     tunables: dict | None = None, sun: bool = True, sky: bool = False,
                     seed: int | None = None) -> pyluxcore.Properties:
    """The LuxCore settings of a job, with no render: a probe with (or without) an OptiX-capable CUDA GPU. `tunables`
    replaces config/tunables.json; `sun` is the package's environment.sun.enabled; `seed` the request's."""
    cuda = [DeviceInfo("NVIDIA GeForce RTX 3070 Ti", "CUDA_GPU", 8191, "560.94")]
    probe = Probe(luxcore=pyluxcore.Version(), devices=cuda, optix=optix, notes=[])
    config = CONFIG if tunables is None else type(CONFIG)(CONFIG.thresholds, tunables)
    job = RenderJob(RenderRequest(Path("job") / "room.sh3d_render.json", seed=seed), Events(), config, probe)
    selection = devices.cuda_selection(WINDOWS_DEVICE_LIST) if gpu else None
    return job._settings(Path("job"), 64, 48, halts, selection, denoise, unlit, sun, sky)


@pytest.mark.parametrize("gpu", [True, False])
def test_luxcore_gets_the_sample_halt_but_not_the_time_halt(gpu):
    """Ruling R-T7d (AC-04-3): LuxCore's time halt (batch.halttime) counts from the start of Start(), the GPU kernel
    compile included, so the engine keeps the time halt itself; the sample halt stays LuxCore's."""
    settings = luxcore_settings(gpu=gpu, halts=_Halts(samples=16, time_s=30, depth=8))
    assert not settings.IsDefined("batch.halttime")
    assert settings.IsDefined("batch.haltspp") and settings.Get("batch.haltspp").GetInt() == 16
    time_only = luxcore_settings(gpu=gpu, halts=_Halts(samples=None, time_s=30, depth=8))
    assert not time_only.IsDefined("batch.halttime") and not time_only.IsDefined("batch.haltspp")


@pytest.mark.parametrize("gpu", [True, False])
def test_UC_20_clamp_comes_from_the_tunables(gpu):
    """UC-20, design section 6.5: fireflies are clamped by LuxCore's variance clamp, path.clamping.variance.maxvalue,
    at render.radianceClamp of config/tunables.json (chosen with tools/clean_check.py, Plan 2 Task 5); 0 leaves it
    unset, which is no clamping."""
    clamp = TUNABLES["render"]["radianceClamp"]
    assert clamp > 0
    settings = luxcore_settings(gpu=gpu)
    assert settings.IsDefined("path.clamping.variance.maxvalue")
    assert settings.Get("path.clamping.variance.maxvalue").GetFloat() == pytest.approx(clamp)
    off = luxcore_settings(gpu=gpu, tunables=TUNABLES | {"render": TUNABLES["render"] | {"radianceClamp": 0}})
    assert not off.IsDefined("path.clamping.variance.maxvalue")


@pytest.mark.parametrize("gpu", [True, False])
def test_UC_20_a_package_without_sun_takes_the_night_clamp(gpu):
    """UC-20, the night twin of the test above: a package whose environment.sun.enabled is false (a night, lamps only)
    is clamped at render.radianceClampNight, chosen with tools/clean_check.py on the golden night renders; the day
    clamp sits at sun and sky radiance, far above a lamp-lit night's fireflies. 0 leaves the clamp unset, and the night
    value never reaches a package with the sun on. The shipped night clamp is the day clamp (BL-135: the 1600 was
    fitted to the golden night homes), so the night path is tested with the old 1600 passed in."""
    day = TUNABLES["render"]["radianceClamp"]
    assert TUNABLES["render"]["radianceClampNight"] == day  # the reviewed default: no separate night clamp
    night = 1600
    fitted = TUNABLES | {"render": TUNABLES["render"] | {"radianceClampNight": night}}
    assert 0 < night < day
    settings = luxcore_settings(gpu=gpu, sun=False, tunables=fitted)
    assert settings.IsDefined("path.clamping.variance.maxvalue")
    assert settings.Get("path.clamping.variance.maxvalue").GetFloat() == pytest.approx(night)
    assert luxcore_settings(gpu=gpu, sun=False).Get(
        "path.clamping.variance.maxvalue").GetFloat() == pytest.approx(day)
    off = luxcore_settings(gpu=gpu, sun=False,
                           tunables=TUNABLES | {"render": TUNABLES["render"] | {"radianceClampNight": 0}})
    assert not off.IsDefined("path.clamping.variance.maxvalue")
    day_only_off = fitted | {"render": fitted["render"] | {"radianceClamp": 0}}
    assert luxcore_settings(gpu=gpu, sun=False, tunables=day_only_off).Get(
        "path.clamping.variance.maxvalue").GetFloat() == pytest.approx(night)
    assert luxcore_settings(gpu=gpu, sun=True, tunables=fitted).Get(
        "path.clamping.variance.maxvalue").GetFloat() == pytest.approx(day)


@pytest.mark.parametrize("sun", [True, False])
def test_UC_20_a_job_takes_the_clamp_its_package_sun_calls_for(tmp_path, probe, monkeypatch, sun):
    """UC-20: the job reads environment.sun.enabled from its package and hands it to the settings, so the fixture at
    night (sun off) renders with the night clamp and by day with the day clamp (a tiny CPU render)."""
    seen = []
    own_settings = RenderJob._settings

    def settings(self, *args, **kwargs):
        properties = own_settings(self, *args, **kwargs)
        seen.append(properties.Get("path.clamping.variance.maxvalue").GetFloat())
        return properties

    monkeypatch.setattr(RenderJob, "_settings", settings)
    path = package(tmp_path, quality={"haltSamples": 1}, sun=sun, width=32, height=24)
    # the shipped night clamp is the day clamp (BL-135), so a night clamp of its own is passed in to tell the two apart
    fitted = type(CONFIG)(CONFIG.thresholds, TUNABLES | {"render": TUNABLES["render"] | {"radianceClampNight": 1600}})
    result = RenderJob(RenderRequest(path, device="cpu"), Events(), fitted, probe).run()
    assert result["type"] == "done", result
    assert seen == [pytest.approx(TUNABLES["render"]["radianceClamp"] if sun else 1600)]


@pytest.mark.parametrize("gpu", [True, False])
def test_UC_20_every_sobol_bucket_is_one_pixel(gpu):
    """UC-20, the grid pattern (Plan 2 Task 5, Step 1): LuxCore's Sobol sampler hands out pixels in buckets of 16 (a
    4 x 4 Morton block), and each of the GPU's 262144 tasks walks its bucket one pixel per sample. At 320 x 240 that
    is about 55 tasks per bucket, all in step, so a halt that comes part way through a bucket leaves its last pixels
    with tens of samples fewer, or none: a 4 x 4 lattice that OIDN turns into a grid (measured per pixel with the
    SAMPLECOUNT output: 0 to 65 samples where the mean was 49). With one pixel per bucket every pixel gets its share
    (39 to 46, mean 42) and the grid is gone, at the same speed (Example7 at Standard: 6.3 and 6.4 samples per
    second). The CPU sets it too: one sampler setup for both devices."""
    assert luxcore_settings(gpu=gpu).Get("sampler.sobol.bucketsize").GetInt() == 1


@pytest.mark.parametrize("gpu", [True, False])
@pytest.mark.parametrize("sun", [True, False])
def test_UC_20_the_light_strategy_stays_luxcores_default(gpu, sun):
    """UC-20, controller ruling R13: no `lightstrategy.*` setting, so LuxCore's own LOG_POWER. Its direct-light sampling
    cache (DLS_CACHE) was tried for the night grain and dropped: unbounded memory at its defaults and, bounded, a scene
    start 4 to 66 s later with more grain (docs/scene-contract.md section 13, "Night grain")."""
    settings = luxcore_settings(gpu=gpu, sun=sun)
    assert settings.GetAllNames("lightstrategy.") == []


def with_night_factor(factor: float) -> dict:
    return TUNABLES | {"render": TUNABLES["render"] | {"nightSampleFactor": factor}}


def test_UC_20_night_halts_scale_only_without_sun():
    """UC-20, design section 6.1: with the sun off (a night, lamps only) the samples and the time are
    `render.nightSampleFactor` times the preset's, at most twice (the design's bound on night render time); with the sun
    on, or with the factor at 1, they are the preset's own. The depth never changes; a halt that is not set stays so."""
    halts = _Halts(samples=64, time_s=120, depth=12)
    twice, once, middle = with_night_factor(2), with_night_factor(1), with_night_factor(1.5)
    night = engine.night_halts(halts, twice, sun=False)
    assert night == _Halts(samples=128, time_s=240, depth=12)
    assert luxcore_settings(gpu=False, halts=night).Get("batch.haltspp").GetInt() == 128  # what LuxCore is told
    assert engine.night_halts(halts, twice, sun=True) == halts
    assert engine.night_halts(halts, once, sun=False) == halts
    assert engine.night_halts(halts, middle, sun=False) == _Halts(samples=96, time_s=180, depth=12)
    odd = engine.night_halts(_Halts(samples=33, time_s=None, depth=8), middle, sun=False)
    assert odd == _Halts(samples=50, time_s=None, depth=8)  # a whole number of samples, rounded
    assert engine.night_halts(_Halts(samples=None, time_s=30, depth=8), twice, sun=False) == _Halts(None, 60, 8)
    assert 1 <= TUNABLES["render"]["nightSampleFactor"] <= 2  # the shipped value


@pytest.mark.parametrize("factor", [0.5, 0.99, 2.01, 3])
def test_UC_20_a_night_factor_outside_one_to_two_is_refused(factor):
    """UC-20: 1 is off and 2 is the most the design allows; a value outside is a mistake in the tunables, not a render
    setting to carry out."""
    with pytest.raises(ValueError, match="nightSampleFactor"):
        engine.night_halts(_Halts(samples=64, time_s=120, depth=12), with_night_factor(factor), sun=False)


def test_UC_20_each_job_takes_the_halts_its_package_asks_for(tmp_path, probe, monkeypatch):
    """UC-20: two jobs on one renderer (one scene cache), the sun on, then off, then on again: each job's
    `batch.haltspp` follows its own package's sun flag (the night's samples never leak into the day job after it, nor
    the day's into the night job), and the frames' target says the same."""
    seen = []
    own_settings = RenderJob._settings

    def settings(self, *args, **kwargs):
        properties = own_settings(self, *args, **kwargs)
        seen.append(properties.Get("batch.haltspp").GetInt())
        return properties

    monkeypatch.setattr(RenderJob, "_settings", settings)
    config = type(CONFIG)(CONFIG.thresholds, with_night_factor(2))
    cache = SceneCache()
    for index, sun in enumerate([True, False, True]):
        path = package(tmp_path / f"job{index}", quality={"haltSamples": 3}, sun=sun, width=32, height=24)
        events = Events()
        done = RenderJob(RenderRequest(path, device="cpu"), events, config, probe, cache).run()
        assert done["type"] == "done", done
        assert {event["target"] for event in events.of("frame")} <= {6 if not sun else 3}
    assert seen == [3, 6, 3]


def pipelines(settings: pyluxcore.Properties) -> dict[int, list[str]]:
    """{index: [step types, in order]} of the job's LuxCore image pipelines."""
    steps: dict[int, dict[int, str]] = {}
    for name in settings.GetAllNames("film.imagepipelines."):
        if name.endswith(".type"):
            _, _, index, step, _ = name.split(".")
            steps.setdefault(int(index), {})[int(step)] = settings.Get(name).GetString()
    return {index: [kinds[step] for step in sorted(kinds)] for index, kinds in steps.items()}


def film_output_types(settings: pyluxcore.Properties) -> list[str]:
    return [settings.Get(name).GetString() for name in settings.GetAllNames("film.outputs.") if name.endswith(".type")]


def test_gpu_job_uses_no_cpu_helper_threads():
    """Global constraint: GPU renders set opencl.native.threads.count = 0 (and only GPU renders do)."""
    gpu = luxcore_settings(gpu=True)
    assert gpu.Get("opencl.gpu.use").GetBool() and not gpu.Get("opencl.cpu.use").GetBool()
    assert gpu.IsDefined("opencl.native.threads.count") and gpu.Get("opencl.native.threads.count").GetInt() == 0
    assert not luxcore_settings(gpu=False).IsDefined("opencl.native.threads.count")


def test_optix_is_enabled_only_when_the_probe_found_it():
    """Global constraint, task 1: in WSL LuxCore has no OptiX and `accelerator.type = OPTIX` then fails the job."""
    optix = luxcore_settings(gpu=True, optix=True)
    assert optix.IsDefined("context.cuda.optix.enable") and optix.Get("context.cuda.optix.enable").GetBool()
    assert optix.IsDefined("accelerator.type") and optix.Get("accelerator.type").GetString() == "OPTIX"
    without = luxcore_settings(gpu=True, optix=False)
    assert not without.IsDefined("context.cuda.optix.enable")
    assert not without.IsDefined("accelerator.type")


def test_a_cpu_job_never_asks_for_optix():
    cpu = luxcore_settings(gpu=False, optix=True)
    assert not cpu.IsDefined("context.cuda.optix.enable")
    assert not cpu.IsDefined("accelerator.type")


@pytest.mark.parametrize("gpu", [True, False])
def test_denoising_jobs_have_albedo_and_normal_film_outputs(gpu):
    """Global constraint: OIDN always gets ALBEDO and AVG_SHADING_NORMAL film outputs (guides; without them it smears
    textures), on the GPU and on the CPU. Changed on purpose in Plan 3: every job has ALBEDO (and DIRECT_DIFFUSE and
    EMISSION), which the white point and the meter read; a job that does not denoise has no AVG_SHADING_NORMAL."""
    outputs = film_output_types(luxcore_settings(gpu=gpu, denoise=True))
    assert "ALBEDO" in outputs and "AVG_SHADING_NORMAL" in outputs
    outputs = film_output_types(luxcore_settings(gpu=gpu, denoise=False))
    assert "ALBEDO" in outputs and "AVG_SHADING_NORMAL" not in outputs


@pytest.mark.parametrize("denoise", [True, False])
@pytest.mark.parametrize("gpu", [True, False])
def test_unlit_layers_are_film_outputs_only_for_a_scene_with_unlit_materials(gpu, denoise):
    """T11: a scene with unlit materials adds the radiance their first hits carry (BY_MATERIAL_ID) and their coverage
    (MATERIAL_ID_MASK), both for UNLIT_ID, under output numbers the pipeline, the albedo and the normal outputs of OIDN
    do not use; a scene without them has neither (they cost film memory and a splat per sample). The outputs are never
    written by LuxCore, but it wants a file name in a format it can write. (EMISSION, once checked absent here too, is on
    every job's film since Plan 3.)"""
    plain = luxcore_settings(gpu=gpu, denoise=denoise)
    assert not {"BY_MATERIAL_ID", "MATERIAL_ID_MASK"} & set(film_output_types(plain))
    settings = luxcore_settings(gpu=gpu, denoise=denoise, unlit=True)
    names = [name for name in settings.GetAllNames("film.outputs.") if name.endswith(".type")]
    by_type = {settings.Get(name).GetString(): name.removesuffix(".type") for name in names}
    assert len(names) == len(by_type) == len(film_output_types(plain)) + 2  # no existing output was overwritten
    for output in ("BY_MATERIAL_ID", "MATERIAL_ID_MASK"):
        prefix = by_type[output]
        assert settings.Get(f"{prefix}.id").GetInt() == UNLIT_ID == 4242
        assert settings.Get(f"{prefix}.filename").GetString().endswith(".exr")
    assert sorted(film_output_types(settings)) == sorted(film_output_types(plain) + ["BY_MATERIAL_ID", "MATERIAL_ID_MASK"])
    assert pipelines(settings) == pipelines(plain)  # the unlit layers add no image pipeline


@pytest.mark.parametrize("unlit", [False, True])
@pytest.mark.parametrize("denoise", [True, False])
@pytest.mark.parametrize("gpu", [True, False])
def test_AC_12_3_sky_layers_are_film_outputs_only_for_a_day_sky_picture(gpu, denoise, unlit):
    """A job whose scene draws the sky picture by day adds the sky marker's light group (RADIANCE_GROUP for
    SKY_MARKER_GROUP: the coverage) under an output number no other output uses; a job without it has none. It is never
    written, but LuxCore wants a file name in a format it can write. Changed on purpose in Plan 3: EMISSION (the radiance
    of what the camera sees directly: the sky's share) is on every job's film now (engine.film_outputs), so the sky adds
    one output, not two."""
    plain = luxcore_settings(gpu=gpu, denoise=denoise, unlit=unlit)
    assert "RADIANCE_GROUP" not in film_output_types(plain) and "EMISSION" in film_output_types(plain)
    settings = luxcore_settings(gpu=gpu, denoise=denoise, unlit=unlit, sky=True)
    names = [name for name in settings.GetAllNames("film.outputs.") if name.endswith(".type")]
    by_type = {settings.Get(name).GetString(): name.removesuffix(".type") for name in names}
    assert len(names) == len(by_type) == len(film_output_types(plain)) + 1  # no existing output was overwritten
    assert settings.Get(f"{by_type['RADIANCE_GROUP']}.id").GetInt() == SKY_MARKER_GROUP == 1
    for output in ("RADIANCE_GROUP", "EMISSION"):
        assert settings.Get(f"{by_type[output]}.filename").GetString().endswith(".exr")
    assert sorted(film_output_types(settings)) == sorted(film_output_types(plain) + ["RADIANCE_GROUP"])
    assert pipelines(settings) == pipelines(plain)  # the sky layers add no image pipeline


def test_probe(probe):
    assert probe.luxcore == pyluxcore.Version()
    assert all(device.type == "CUDA_GPU" and device.vram_mb > 0 for device in probe.devices)
    assert isinstance(probe.optix, bool)
    assert probe.devices or probe.notes  # without a CUDA GPU, a note says why the CPU is used


def test_cli_prints_only_json_lines(tmp_path):
    """stdout is the protocol channel: LuxCore logs go to renderer.log, and native code that prints (OIDN does, when
    OIDN_VERBOSE asks it to) must not reach stdout."""
    json_path = package(tmp_path / "job")
    env = {**os.environ, "OIDN_VERBOSE": "1"}
    run = subprocess.run([sys.executable, "-m", "sunroom_render", "render", str(json_path), "--device", "cpu"],
                         capture_output=True, text=True, encoding="utf-8", env=env, timeout=120)
    assert run.returncode == 0, run.stderr
    events = [json.loads(line) for line in run.stdout.splitlines()]
    assert (events[0]["type"], events[0]["phase"]) == ("status", "loading")
    assert events[-1]["type"] == "done"
    assert events[-1]["times"]["denoise_s"] > 0  # OIDN ran, so it had the chance to print


@pytest.mark.parametrize("flags, denoised", [([], False), (["--denoise"], True), (["--no-denoise"], False)])
def test_cli_denoise_flags_override_the_json_only_when_given(tmp_path, flags, denoised):
    """R19: without a flag the JSON's quality.denoise (false here) decides; --denoise and --no-denoise override it. No
    --device: the JSON's `cpu` decides."""
    json_path = package(tmp_path / "job", {"device": "cpu", "denoise": False})
    run = subprocess.run([sys.executable, "-m", "sunroom_render", "render", str(json_path), *flags],
                         capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert run.returncode == 0, run.stderr
    done = json.loads(run.stdout.splitlines()[-1])
    assert done["type"] == "done" and done["device"] == "cpu", done
    assert (done["times"]["denoise_s"] > 0) is denoised


def grid_peaks(path, probe, device, renders):
    """gridPeak (tools/clean_check.py) of final.png after each of `renders` renders of the package at `path`, the
    scene kept between them."""
    cache, peaks = SceneCache(), []
    for _ in range(renders):
        done, _, _ = render(path, probe, cache=cache, device=device)
        assert done["type"] == "done" and done["device"] == device, done
        rgb = png_rgb(path.parent / "final.png")
        peaks.append(clean_check.grid_peak(rgb, clean_check.flattest_region(rgb)))
    return peaks


@pytest.mark.parametrize("device", ["cpu", pytest.param("gpu", marks=pytest.mark.gpu)])
def test_UC_20_a_dim_draft_render_has_no_grid(tmp_path, probe, device):
    """UC-20, design section 6.5: the fixture room at night (one lamp), 320 x 240, Draft with denoising, shows no grid
    pattern: gridPeak, the largest peak of the FFT of the luma of a flat stretch of wall other than its mean and its
    shading, relative to the mean, stays at most checks.gridPeakMax.

    The cause (Task 5, Step 1): LuxCore's Sobol sampler hands each GPU task a bucket of 16 pixels (a 4 x 4 Morton
    block) to walk one pixel per sample, and its 262144 tasks, about 55 per bucket here, move in step; a halt part way
    through a round left the buckets' last pixels with tens of samples fewer, or none. Per pixel (LuxCore's
    SAMPLECOUNT output) 0 to 65 samples at a mean of 49, 0 to 61 at a mean of 37 with 14065 pixels unsampled; OIDN
    turns that lattice into the grid. Neither RANDOM, denoising off, OIDN's prefilter nor 64 samples removed it. With
    one pixel per bucket (the fix, engine._settings): 39 to 46 at a mean of 42.

    gridPeak before the fix: 13 of 34 renders on the Windows GPU had a grid, 0.0101 to 0.24 (the WSL GPU up to 0.70),
    the others at most 0.0031, where the halt happened to leave every pixel its share. After: at most 0.0026 on the
    Windows GPU, 0.0037 on the WSL GPU (its peak there is shading, 3 cycles across the region, not a lattice) and
    0.0022 on the CPU; checks.gridPeakMax is twice 0.0037. The CPU never showed the pattern (each of its threads holds
    one bucket at a time); the GPU renders three times, as a halt can leave every pixel its share by chance."""
    if device == "gpu" and devices.cuda_selection(pyluxcore.GetOpenCLDeviceList()) is None:
        pytest.skip("no CUDA GPU")
    path = package(tmp_path / "job", sun=False, width=320, height=240)
    peaks = grid_peaks(path, probe, device, renders=3 if device == "gpu" else 1)
    assert max(peaks) <= TUNABLES["checks"]["gridPeakMax"], peaks


@pytest.mark.gpu
def test_gpu_render(tmp_path, probe):
    if devices.cuda_selection(pyluxcore.GetOpenCLDeviceList()) is None:
        pytest.skip("no CUDA GPU")
    before = devices.vram_used_mb()
    done, events, _ = render(package(tmp_path / "job"), probe, device="gpu")  # the first run may compile kernels
    after = devices.vram_used_mb()
    assert done["type"] == "done", done
    assert done["device"] == "gpu"
    assert events.phases() in (["loading", "rendering", "finishing"],
                               ["loading", "preparing-gpu", "rendering", "finishing"])  # warm / cold
    if shutil.which("nvidia-smi"):
        assert done["vramPeakMB"] > before
        assert after <= before + VRAM_RELEASE_SLACK_MB  # session, config and scene released


@pytest.mark.gpu
def test_AC_15_3_gpu_render_shows_the_unlit_panel_in_its_colour(tmp_path, probe):
    """The unlit layers come out of a CUDA film too (PATHOCL, guided OIDN): where the panel's coverage is 1 its colour
    is the package's, in final.npz, in final.png and in a re-tone. The image is 256 x 192 at 64 samples: a small film
    at a few samples leaves pixels the GPU has not sampled yet (all layers 0 there, panel or not: the grid pattern of
    plan 2 task 5), and those are left out of the check."""
    if devices.cuda_selection(pyluxcore.GetOpenCLDeviceList()) is None:
        pytest.skip("no CUDA GPU")
    folder = tmp_path / "job"
    path = package(folder, {"haltSamples": 64, "haltTime_s": None}, unlit_panel=True, width=256, height=192)
    done, _, _ = render(path, probe, device="gpu", denoise=True)  # a first run may compile kernels
    assert done["type"] == "done" and done["device"] == "gpu", done
    image = LinearImage.load(folder / "final.npz")
    rows, columns = np.nonzero(image.unlit_mask >= 0.999)
    panel = (slice(rows.min() + 2, rows.max() - 1), slice(columns.min() + 2, columns.max() - 1))
    solid = image.unlit_mask[panel] >= 0.999
    assert solid.mean() > 0.9 and solid.sum() > 1000
    assert np.abs(image.unlit_colour[panel][solid] - np.array(fixturegen.PANEL_COLOUR)).max() <= 0.01
    for exposure in (None, 1.0):
        if exposure is not None:
            assert engine.retone(folder, exposure, CONFIG)["image"] is not None
        shown = png_rgb(folder / "final.png")[panel][solid].astype(float)
        assert np.abs(shown - panel_colour_8_bit()).max() <= 2


@pytest.mark.gpu
@pytest.mark.parametrize("cached, phases", [(True, ["loading", "rendering", "finishing"]),
                                            (False, ["loading", "preparing-gpu", "rendering", "finishing"])])
def test_preparing_gpu_only_while_kernels_compile(tmp_path, probe, monkeypatch, cached, phases):
    """Ruling R16b: `preparing-gpu` (the dialog's "Preparing GPU... m:ss") only when LuxCore has no cached kernels
    for the job; then `rendering` comes with the first finished pass."""
    if devices.cuda_selection(pyluxcore.GetOpenCLDeviceList()) is None:
        pytest.skip("no CUDA GPU")

    class Config(pyluxcore.RenderConfig):
        def HasCachedKernels(self):
            return cached

    monkeypatch.setattr(pyluxcore, "RenderConfig", Config)
    if probe.driver:
        driver_record.write(driver_record.path(), probe.driver)  # the driver is as recorded (BL-234)
    done, events, _ = render(package(tmp_path / "job"), probe, device="gpu")
    assert done["type"] == "done", done
    assert events.phases() == phases


# ---- Plan 3 Task 6: ALBEDO, DIRECT_DIFFUSE and EMISSION on every job; the meter per preview and final ----

from itertools import product  # noqa: E402

from sunroom_render import colorimetry, white_point  # noqa: E402

WHITE_POINT_NOTE = "white balance off: nothing in view to measure the light on"
PREVIEWS_BEFORE_STOP = 3  # frames of a long CPU render before the white-point agreement test stops it


@pytest.mark.parametrize("denoise, unlit, sky", list(product([False, True], repeat=3)))
def test_AC_31_3_film_outputs_are_numbered_once_each_whatever_the_flags(tmp_path, denoise, unlit, sky):
    outputs = engine.film_outputs(tmp_path, denoise, unlit, sky)
    numbers = sorted({int(name.split(".")[2]) for name in outputs})
    assert numbers == list(range(len(numbers)))
    types = [outputs[f"film.outputs.{n}.type"] for n in numbers]
    assert len(types) == len(set(types)), types
    assert {"RGB_IMAGEPIPELINE", "RGB", "ALBEDO", "DIRECT_DIFFUSE", "EMISSION"} <= set(types)
    assert ("AVG_SHADING_NORMAL" in types) == denoise
    assert ("MATERIAL_ID_MASK" in types) == unlit and ("BY_MATERIAL_ID" in types) == unlit
    assert ("RADIANCE_GROUP" in types) == sky
    assert all(f"film.outputs.{n}.filename" in outputs for n in numbers)


@pytest.mark.parametrize("denoise, unlit, sky", list(product([False, True], repeat=3)))
def test_AC_31_5_film_outputs_always_number_indirect_diffuse(tmp_path, denoise, unlit, sky):
    """INDIRECT_DIFFUSE is on every job's film (the sky's bounce moves the white point by day), right after EMISSION,
    and the numbers still run 0 to n - 1 without a gap in all eight flag combinations."""
    outputs = engine.film_outputs(tmp_path, denoise, unlit, sky)
    numbers = sorted({int(name.split(".")[2]) for name in outputs})
    assert numbers == list(range(len(numbers)))
    types = [outputs[f"film.outputs.{n}.type"] for n in numbers]
    assert types.count("INDIRECT_DIFFUSE") == 1, types
    assert types.index("INDIRECT_DIFFUSE") == types.index("EMISSION") + 1, types
    assert all(f"film.outputs.{n}.filename" in outputs for n in numbers)


@pytest.mark.parametrize("denoise", [False, True])
def test_BL_001_the_behind_glass_outputs_follow_the_skys_and_are_numbered_once(tmp_path, denoise):
    """With every flag the numbers run 0 to n - 1 once each and the three stop-glass outputs come right after the sky's
    RADIANCE_GROUP, in order: the second marker's group, the stop-glass object id mask, the glow's group. Without
    `behind_glass` the outputs are exactly 0.7.0's (the same properties as a call without it)."""
    outputs = engine.film_outputs(tmp_path, denoise, True, True, behind_glass=True)
    numbers = sorted({int(name.split(".")[2]) for name in outputs})
    assert numbers == list(range(len(numbers)))
    kinds = [(outputs[f"film.outputs.{n}.type"], outputs.get(f"film.outputs.{n}.id")) for n in numbers]
    sky = kinds.index(("RADIANCE_GROUP", scene_loader.SKY_MARKER_GROUP))
    assert kinds[sky + 1:] == [("RADIANCE_GROUP", scene_loader.SKY_MARKER2_GROUP), ("OBJECT_ID_MASK", STOP_GLASS_ID),
                               ("RADIANCE_GROUP", scene_loader.GLOW_GROUP)]
    assert ("MATERIAL_ID_MASK", UNLIT_ID) in kinds  # the unlit mask, a kind of its own, at its own index
    assert "INDIRECT_SPECULAR_TRANSMIT" not in [kind for kind, _ in kinds]
    assert all(f"film.outputs.{n}.filename" in outputs for n in numbers)
    for unlit, sky in product([False, True], repeat=2):  # 0.7.0's: 6 always, the normal, the unlit pair, the sky's group
        plain = engine.film_outputs(tmp_path, denoise, unlit, sky, behind_glass=False)
        assert plain == engine.film_outputs(tmp_path, denoise, unlit, sky)
        types = [plain[f"film.outputs.{n}.type"] for n in range(6 + denoise + 2 * unlit + sky)]
        assert len(plain) == 2 * len(types) + 1 + 2 * unlit + sky  # each a type and a file, the preview's index, the ids
        assert "OBJECT_ID_MASK" not in types and types.count("RADIANCE_GROUP") == sky
    assert len(engine.film_outputs(tmp_path, denoise, False, True, True)) == \
        len(engine.film_outputs(tmp_path, denoise, False, True)) + 9


def metered_calls(folder, probe, monkeypatch, **fixture):
    """Runs a CPU job of the fixture package and returns the (args, kwargs) of every white_point.meter call (the
    previews' and the final image's), each with the real meter's answer."""
    calls, own_meter = [], white_point.meter

    def meter(*args, **kwargs):
        calls.append((args, kwargs))
        return own_meter(*args, **kwargs)

    monkeypatch.setattr(white_point, "meter", meter)
    done, _, _ = render(package(folder, **fixture), probe, device="cpu")
    assert done["type"] == "done", done
    assert calls
    return calls


@pytest.mark.parametrize("sun", [True, False], ids=["day", "night"])
def test_AC_31_5_the_meter_gets_the_indirect_layer_and_the_day_flag(tmp_path, probe, monkeypatch, sun):
    """The engine hands the meter the INDIRECT_DIFFUSE layer ((height, width, 3), every job) and whether the scene's
    sun is on (SceneStats.sun), for previews and the final image alike."""
    for args, kwargs in metered_calls(tmp_path / "job", probe, monkeypatch, sun=sun):
        assert kwargs["daylight"] is sun
        indirect = kwargs["indirect"]
        assert indirect.shape == (fixturegen.HEIGHT, fixturegen.WIDTH, 3) and indirect.dtype == np.float32
        assert np.isfinite(indirect).all() and indirect.max() > 0


def test_AC_31_5_a_scene_reused_from_the_cache_is_metered_by_its_own_day_flag(tmp_path, probe, monkeypatch):
    """The day flag is the scene's, kept with it: the second job of a cached scene is metered as the first was."""
    cache = SceneCache()
    for name in ("first", "second"):
        calls = []
        own_meter = white_point.meter

        def meter(*args, calls=calls, own_meter=own_meter, **kwargs):
            calls.append(kwargs["daylight"])
            return own_meter(*args, **kwargs)

        monkeypatch.setattr(white_point, "meter", meter)
        done, _, _ = render(package(tmp_path / name), probe, cache=cache, device="cpu")
        assert done["type"] == "done" and done["sceneReused"] is (name == "second"), done
        assert calls and all(calls)


def test_AC_31_5_a_night_job_measures_the_direct_white_point(tmp_path):
    """No sky, no bounce to count: a night job's W is the estimate over its direct layer, exactly (the measure.npz
    layers are the ones the meter read)."""
    path = package(tmp_path / "job", sun=False)
    run = run_cli(path, "--measure")
    assert run.returncode == 0, run.stdout[-500:]
    with np.load(tmp_path / "job" / "measure.npz", allow_pickle=False) as layers:
        direct, albedo, emission, glass = layers["direct"], layers["albedo"], layers["emission"], layers["glass"]
    w = LinearImage.load(tmp_path / "job" / "final.npz").white_point
    assert w is not None
    # the fixture's window is glass: the white point leaves what is seen through it out, by night too (BL-157)
    mask = white_point.light_mask(direct, albedo, emission, None, None, TUNABLES, glass_mask=glass)
    assert np.array_equal(white_point.estimate_white(direct, albedo, mask, TUNABLES), w)


def test_AC_11_4_no_glow_renders_lamps_as_0_4_0_did(tmp_path):
    """`--no-glow` runs the job with `lamps.glow` 0 (renderer 0.4.0's lamps, the tools' baseline): no glow reaches the
    camera, so EMISSION is 0, and renderer.log says 0 covers. Without the flag the lamp's glass glows: one cover."""
    def lamp_job(name, *extra):
        path = package(tmp_path / name, sun=False, lamp_body="glass", camera=fixturegen.LAMP_CAMERA)
        run = run_cli(path, "--measure", *extra)
        assert run.returncode == 0, run.stdout[-500:]
        log = (tmp_path / name / "renderer.log").read_text(encoding="utf-8").splitlines()
        with np.load(tmp_path / name / "measure.npz", allow_pickle=False) as layers:
            emission = layers["emission"]
        return emission, [line for line in log if line.startswith("lamps:")]

    glowing, glowing_log = lamp_job("glow")
    plain, plain_log = lamp_job("no-glow", "--no-glow")
    assert glowing_log == ["lamps: 1 glowing covers, 0 bulbs, 1 sphere lights"]
    assert plain_log == ["lamps: 0 glowing covers, 0 bulbs, 1 sphere lights"]
    assert glowing.max() > 0  # the fixture's camera sees the glow, so the zero below is the switch's doing
    assert plain.max() == 0


def test_AC_31_3_a_day_job_records_a_warm_measured_white_point(tmp_path, probe):
    """LuxCore's turbidity-6 sun is warm (look diagnosis: a white plane r/g 1.335 at 42.9 degrees): by day the measured
    W has luminance 1 and more red than green, and `done` carries it as final.npz records it."""
    done, _, _ = render(package(tmp_path / "job"), probe, device="cpu")
    assert done["type"] == "done", done
    image = LinearImage.load(tmp_path / "job" / "final.npz")
    w = image.white_point
    assert w is not None and colorimetry.REC709_Y @ w == pytest.approx(1, abs=1e-5)
    assert w[0] / w[1] > 1, w
    assert image.tone_record["meter"] == "incident"
    assert image.metered_luminance is not None
    assert done["exposure"]["whitePoint"] == pytest.approx(w.tolist())
    assert done["exposure"]["meter"] == "incident"
    assert_png_is_the_toned_npz(done, tmp_path / "job")


def test_AC_31_3_a_night_job_under_a_white_lamp_measures_white(tmp_path, probe):
    done, _, _ = render(package(tmp_path / "job", sun=False), probe, device="cpu")
    assert done["type"] == "done", done
    w = LinearImage.load(tmp_path / "job" / "final.npz").white_point
    assert colorimetry.delta_uv(w, np.ones(3)) <= TUNABLES["checks"]["neutralWhiteDeltaUvMax"], w


def test_AC_31_3_the_last_preview_and_the_final_agree_on_the_white_point(tmp_path, probe, monkeypatch):
    """Review Focus 5: previews and the final read the raw (never denoised) outputs, so the last preview does not
    turn a different colour at the end."""
    seen, own_display = [], tone.display

    def display(image, *args, **kwargs):
        seen.append(image.white_point)
        return own_display(image, *args, **kwargs)

    monkeypatch.setattr(tone, "display", display)
    jobs = []

    def emit(event):
        if event["type"] == "frame" and event["seq"] == PREVIEWS_BEFORE_STOP:
            jobs[0].stop()

    jobs.append(RenderJob(RenderRequest(edited_package(tmp_path / "job", quality=LONG_RENDER), device="cpu"), emit,
                          CONFIG, probe))
    done = jobs[0].run()
    assert done["type"] == "done", done
    assert len(seen) >= 2 and all(w is not None for w in seen)
    assert colorimetry.delta_uv(seen[-2], seen[-1]) <= TUNABLES["checks"]["whitePointPreviewFinalDeltaUvMax"]


def test_AC_31_3_a_job_stopped_before_it_rendered_tones_black_without_a_white_point(tmp_path, probe):
    """Review Focus 2: the blank path writes no white point, says the meter was the reflected one, and stays black."""
    job = RenderJob(RenderRequest(package(tmp_path / "stopped"), device="cpu"), Events(), CONFIG, probe)
    job.stop()
    done = job.run()
    assert done["type"] == "done", done
    image = LinearImage.load(tmp_path / "stopped" / "final.npz")
    assert image.white_point is None and image.tone_record["meter"] == "reflected"
    assert done["exposure"]["whitePoint"] is None and done["exposure"]["meter"] == "reflected"
    assert png_rgb(tmp_path / "stopped" / "final.png").max() == 0


def test_AC_31_3_nothing_to_meter_says_so_and_tones_unbalanced(tmp_path, probe, monkeypatch):
    """Review Focus 1: when nothing in view can be measured the job says so once, records no white point and tones by
    the reflected meter; the image is not black."""
    monkeypatch.setattr(white_point, "meter", lambda *args, **kwargs: white_point.Metering(None, None, 0))
    done, _, _ = render(package(tmp_path / "job"), probe, device="cpu")
    assert done["type"] == "done", done
    assert done["notes"].count(WHITE_POINT_NOTE) == 1, done["notes"]
    image = LinearImage.load(tmp_path / "job" / "final.npz")
    assert image.white_point is None and image.tone_record["meter"] == "reflected"
    assert png_rgb(tmp_path / "job" / "final.png").mean() > 10


def test_AC_31_3_white_balance_and_the_meter_cost_a_1024_x_768_preview_little(tmp_path, probe):
    """TH-04 (preview gaps at most 1 s at 1024 x 768): reading the four light layers (INDIRECT_DIFFUSE too), metering
    by day (W_d and the total-light W_t) and toning `auto` costs at most a quarter of TH-04 more than toning `filmic`
    on the same radiance, on a real 1024 x 768 CPU film."""
    path = package(tmp_path / "job", width=1024, height=768)
    pkg = engine.parse_package(engine.read_package(path))
    scene, _ = engine.build_scene(pkg, path.parent, CONFIG)
    values = {"renderengine.type": "PATHCPU", "sampler.type": "SOBOL", "batch.haltspp": 2, "film.width": 1024,
              "film.height": 768, **engine.film_outputs(tmp_path, False, False, False)}
    settings = pyluxcore.Properties()
    for name, value in values.items():
        settings.Set(pyluxcore.Property(name, value))
    session = pyluxcore.RenderSession(pyluxcore.RenderConfig(settings, scene))
    session.Start()
    while not session.HasDone():
        time.sleep(0.05)
        session.UpdateStats()
    session.Stop()
    film = session.GetFilm()
    radiance = np.empty((768, 1024, 3), dtype=np.float32)
    film.GetOutputFloat(pyluxcore.FilmOutputType.RGB, radiance)
    radiance = np.ascontiguousarray(radiance[::-1])
    best_extra = math.inf
    for _ in range(3):
        started = time.perf_counter()
        tone.display(LinearImage(radiance, None, None, "filmic"), 0.0, TUNABLES)
        without = time.perf_counter() - started
        started = time.perf_counter()
        light = engine.read_light_layers(film)
        metering = white_point.meter(light.direct, light.albedo, light.emission, radiance, None, None, TUNABLES,
                                     indirect=light.indirect, daylight=True)
        tone.display(LinearImage(radiance, None, None, "auto", white_point=metering.white,
                                 metered_luminance=metering.luminance), 0.0, TUNABLES)
        best_extra = min(best_extra, time.perf_counter() - started - without)
    assert metering.white is not None
    print(f"white balance and meter, extra per 1024 x 768 preview {best_extra:.3f} s")
    assert best_extra <= TH04 / 4


# ---- Plan 3 Task 7: re-tone, --measure, sRGB-tagged PNGs ----

import zipfile  # noqa: E402

MEASURE_LAYERS = ("direct", "albedo", "emission", "indirect")


def plan3_v030_npz(folder):
    """A renderer 0.3.0 final.npz: sky layers, no white point, no reading, no record."""
    rng = np.random.default_rng(303)
    height, width = 24, 32
    sky = np.zeros((height, width), dtype=np.float32)
    sky[4:12, 6:20], sky[3, 6:20] = 1.0, 0.4
    layers = {"radiance": (rng.random((height, width, 3)) * 300).astype(np.float32), "tonemap": np.array("auto"),
              "sky_mask": sky, "sky_colour": np.broadcast_to(np.float32([0.4, 0.6, 0.9]), (height, width, 3)).copy(),
              "sky_radiance": (sky[..., None] * np.float32([9000, 12000, 16000])).astype(np.float32),
              "sky_transmission": (sky > 0).astype(np.float32)}
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / "final.npz", "wb") as file:
        np.savez(file, **layers)


def plan4_v040_job(folder):
    """A renderer 0.4.0 job: final.npz with the white point it measured (warm, luminance 1), the meter's reading and the
    tone record, and the final.png 0.4.0 toned from them at 0.5 EV. No indirect layer anywhere (0.4.0 had none; since
    0.5.0 it is only in measure.npz, which a re-tone never reads)."""
    rng = np.random.default_rng(404)
    radiance = (rng.random((24, 32, 3)) * np.float32([300, 250, 180])).astype(np.float32)
    w = np.float32([1.2, 1.0, 0.7])
    w /= colorimetry.REC709_Y @ w
    image = LinearImage(radiance, None, None, "auto", white_point=w, metered_luminance=140.0)
    rgb, auto_ev = tone.display(image, 0.5, TUNABLES)
    image.tone_record = tone.record(image, auto_ev, 0.5, TUNABLES)
    folder.mkdir(parents=True, exist_ok=True)
    image.save(folder / "final.npz")
    assert engine._save_png(rgb, folder / "final.png")
    with np.load(folder / "final.npz", allow_pickle=False) as archive:
        assert not any("indirect" in name for name in archive.files), archive.files
    return rgb


def test_AC_31_2_a_retone_at_the_same_exposure_reproduces_final_png(tmp_path, probe):
    """Review Focus 3 and 4: a re-tone at the job's own exposure gives final.png back byte for byte, for a job of this
    renderer, for a 0.4.0 file (W stored, tone record present, no indirect layer: its stored W is used, nothing is
    measured again) and for a 0.3.0 file with sky layers and no white point (toned at D = 0 by the reflected meter, the
    same both times)."""
    folder = tmp_path / "job"
    done, _, _ = render(package(folder), probe, device="cpu")
    assert done["type"] == "done", done
    before = png_rgb(folder / "final.png")
    assert engine.retone(folder, done["exposure"]["exposure_EV"], CONFIG)["image"] == str(folder / "final.png")
    assert np.array_equal(png_rgb(folder / "final.png"), before)

    old = tmp_path / "v030"
    plan3_v030_npz(old)
    image = LinearImage.load(old / "final.npz")
    assert image.white_point is None and image.metered_luminance is None
    record = tone.record(image, 0.0, 0.5, TUNABLES)
    assert record["meter"] == "reflected" and record["whiteBalanceDegree"] == 0.0
    toned = []
    for _ in range(2):
        assert engine.retone(old, 0.5, CONFIG)["image"] == str(old / "final.png")
        toned.append(png_rgb(old / "final.png"))
    assert np.array_equal(toned[0], toned[1])
    assert np.array_equal(toned[0], tone.display(image, 0.5, TUNABLES)[0])

    v040 = tmp_path / "v040"
    toned_by_040 = plan4_v040_job(v040)
    stored = LinearImage.load(v040 / "final.npz")
    assert stored.white_point is not None and stored.tone_record["meter"] == "incident"
    assert engine.retone(v040, 0.5, CONFIG)["image"] == str(v040 / "final.png")
    assert np.array_equal(png_rgb(v040 / "final.png"), toned_by_040)
    unbalanced = tone.display(LinearImage(stored.radiance, None, None, "auto", metered_luminance=140.0), 0.5, TUNABLES)[0]
    assert not np.array_equal(toned_by_040, unbalanced)  # the stored W is what balanced it


def test_AC_31_3_a_retone_uses_the_stored_white_point_with_the_installed_degree(tmp_path, probe):
    folder = tmp_path / "job"
    done, _, _ = render(package(folder), probe, device="cpu")
    assert done["type"] == "done", done
    final, ev = png_rgb(folder / "final.png"), done["exposure"]["exposure_EV"]
    image = LinearImage.load(folder / "final.npz")
    assert image.white_point is not None
    off = Config(CONFIG.thresholds, {**TUNABLES, "tone": {**TUNABLES["tone"], "whiteBalanceDegree": 0.0}})
    engine.retone(folder, ev, off)
    unbalanced = png_rgb(folder / "final.png")
    assert np.array_equal(unbalanced, tone.display(image, ev, off.tunables)[0])
    assert not np.array_equal(unbalanced, final)
    engine.retone(folder, ev, CONFIG)
    assert np.array_equal(png_rgb(folder / "final.png"), final)


def run_cli(json_path, *extra):
    return subprocess.run([sys.executable, "-m", "sunroom_render", "render", str(json_path), "--device", "cpu", *extra],
                          capture_output=True, text=True, timeout=600)


def test_UC_41_and_AC_31_5_measure_writes_the_four_light_layers_only_when_asked(tmp_path):
    """Tools (compare.py --summary) re-estimate the white point from the raw light layers: `render ... --measure` writes
    measure.npz beside final.npz, uncompressed and without pickle, with `indirect` (INDIRECT_DIFFUSE, AC-31-5) beside
    `direct`, `albedo` and `emission`, and `glass` (the fixture has a window: renderer 0.10.0, BL-157); without the flag
    there is none."""
    plain = package(tmp_path / "plain")
    assert run_cli(plain).returncode == 0
    assert not (tmp_path / "plain" / "measure.npz").exists()
    measured = package(tmp_path / "measured")
    run = run_cli(measured, "--measure")
    assert run.returncode == 0, run.stdout[-500:]
    file = tmp_path / "measured" / "measure.npz"
    with zipfile.ZipFile(file) as archive:
        assert all(entry.compress_type == zipfile.ZIP_STORED for entry in archive.infolist())
    with np.load(file, allow_pickle=False) as layers:
        assert set(layers.files) == set(MEASURE_LAYERS) | {"glass"}
        for name in MEASURE_LAYERS:
            assert layers[name].shape == (fixturegen.HEIGHT, fixturegen.WIDTH, 3)
            assert layers[name].dtype == np.float32
        direct, albedo, emission, indirect = (layers[name] for name in MEASURE_LAYERS)
        glass = layers["glass"]
    assert glass.shape == (fixturegen.HEIGHT, fixturegen.WIDTH) and glass.dtype == np.float32 and glass.max() == 1
    assert direct.max() > 0 and 0 < albedo.max() <= 1.0001
    assert np.isfinite(indirect).all() and indirect.max() > 0  # the room's bounce: the fixture's floor lights its walls
    final = LinearImage.load(tmp_path / "measured" / "final.npz")  # a day job: the white point counts the sky's bounce
    metering = white_point.meter(direct, albedo, emission, final.radiance, None, None, TUNABLES, indirect=indirect,
                                 daylight=True, glass_mask=glass)
    assert np.array_equal(metering.white, final.white_point)


def test_AC_31_4_pngs_carry_the_srgb_chunk(tmp_path, probe):
    """final.png and preview.png say they are sRGB (rendering intent 0, perceptual), so a viewer that does not manage
    colour on a wide-gamut panel does not oversaturate them (spec §5.4)."""
    done, _, _ = render(package(tmp_path / "job"), probe, device="cpu")
    assert done["type"] == "done", done
    for name in ("final.png", "preview.png"):
        with Image.open(tmp_path / "job" / name) as png:
            assert png.info.get("srgb") == 0, name


# ---- Plan 6 Task 6: the painted sky below the horizon, recorded for re-tones (AC-12-3, TH-11) ----
from dataclasses import replace  # noqa: E402

from sunroom_render import sky_factors  # noqa: E402


def sun_package(folder, elevation, quality=None, **fixture):
    """The fixture package with a sky picture (a day one: the window open), its sun put at `elevation` degrees
    (`fixturegen.sun_at`, in the JSON on disk)."""
    path = package(folder, quality, **{"glass": False, "sky_texture": sky_picture(), **fixture})
    document = json.loads(path.read_text(encoding="utf-8"))
    fixturegen.sun_at(document, elevation)
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def painted(colour, factor):
    """What the window shows of a picture colour (8-bit sRGB) dimmed by `factor` in linear light."""
    return tone.srgb_encode(factor * tone.srgb_decode(np.array(colour) / 255)) * 255


def test_AC_12_3_a_job_below_the_horizon_paints_and_records_its_twilight_factor(tmp_path, probe, monkeypatch):
    """Review Focus 5: a day job with the sun at -2 degrees dims the sky picture its windows show by t(-2), in final.npz
    (`sky_paint_factor`) and the tone record (`skyPaintFactor`); every image the job tones, previews and the final one,
    carries that factor (the windows do not jump when the final image arrives); and a re-tone at the job's own exposure
    gives final.png back, the windows still at t(-2) (Brightness moved after the job). Above the horizon the factor is
    1.0 and the window shows the picture; with the sun off or no sky picture there is none."""
    t = TUNABLES["sky"]["twilightFactors"]["-2"]
    seen, own_display = [], tone.display

    def display(image, *args, **kwargs):
        seen.append(image.sky_paint_factor)
        return own_display(image, *args, **kwargs)

    monkeypatch.setattr(tone, "display", display)
    jobs, folder = [], tmp_path / "below"

    def emit(event):
        if event["type"] == "frame" and event["seq"] == PREVIEWS_BEFORE_STOP:
            jobs[0].stop()

    jobs.append(RenderJob(RenderRequest(sun_package(folder, -2, LONG_RENDER), device="cpu"), emit, CONFIG, probe))
    done = jobs[0].run()
    assert done["type"] == "done", done
    assert len(seen) >= 2 and seen == [pytest.approx(t, rel=1e-9)] * len(seen), seen  # previews and the final image
    monkeypatch.undo()
    stored = LinearImage.load(folder / "final.npz")
    assert stored.sky_paint_factor == pytest.approx(t, rel=1e-9)
    assert stored.sky_paint_factor == pytest.approx(sky_factors.paint_factor(-2, TUNABLES), rel=1e-9)
    assert stored.tone_record["skyPaintFactor"] == stored.sky_paint_factor
    assert stored.sky_mask[WINDOW_SKY] == pytest.approx(1.0, abs=1e-3)
    for name in ("final.png", "preview.png"):
        shown = png_rgb(folder / name)[WINDOW_SKY].astype(float)
        assert np.abs(shown - painted(SKY_BLUE, t)).max() <= 2, name  # dimmed, as the preview was
    assert_png_is_the_toned_npz(done, folder)
    before = png_rgb(folder / "final.png")
    assert engine.retone(folder, done["exposure"]["exposure_EV"], CONFIG)["image"] == str(folder / "final.png")
    assert np.array_equal(png_rgb(folder / "final.png"), before)
    assert engine.retone(folder, 1.0, CONFIG)["image"] == str(folder / "final.png")
    assert np.abs(png_rgb(folder / "final.png")[WINDOW_SKY].astype(float) - painted(SKY_BLUE, t)).max() <= 2

    day, _, _ = render(sun_package(tmp_path / "above", 10), probe, device="cpu")
    assert day["type"] == "done", day
    above = LinearImage.load(tmp_path / "above" / "final.npz")
    assert above.sky_paint_factor == 1.0 and above.tone_record["skyPaintFactor"] == 1.0
    assert_window_shows_the_sky(tmp_path / "above" / "final.png")

    night, _, _ = render(sun_package(tmp_path / "off", -10), probe, device="cpu")  # below TH-11: the sun is off
    assert night["type"] == "done", night
    dark = LinearImage.load(tmp_path / "off" / "final.npz")
    assert dark.sky_mask is None and dark.sky_paint_factor is None and dark.tone_record["skyPaintFactor"] is None
    plain, _, _ = render(package(tmp_path / "plain", glass=False), probe, device="cpu")
    assert plain["type"] == "done", plain
    without = LinearImage.load(tmp_path / "plain" / "final.npz")
    assert without.sky_mask is None and without.sky_paint_factor is None
    assert without.tone_record["skyPaintFactor"] is None


def v060_job(folder):
    """A renderer 0.6.0 job: sky layers, the white point and the meter's reading, and a tone record without
    `skyPaintFactor`; the file has no `sky_paint_factor` entry."""
    plan3_v030_npz(folder)
    image = LinearImage.load(folder / "final.npz")
    w = np.float32([1.2, 1.0, 0.7])
    image.white_point, image.metered_luminance = w / (colorimetry.REC709_Y @ w), 140.0
    record = tone.record(image, 0.0, 0.0, TUNABLES)
    del record["skyPaintFactor"]
    image.tone_record = record
    image.save(folder / "final.npz")


def test_AC_12_3_a_0_6_0_final_npz_retones_as_before_through_the_engine(tmp_path):
    """A final.npz of renderer 0.6.0 (sky layers, no paint factor) loads with the factor None, and `engine.retone`
    writes the final.png that `tone.display` makes of the same image with the factor 1.0, the sky at the picture's own
    colour, at any exposure."""
    folder = tmp_path / "v060"
    v060_job(folder)
    with np.load(folder / "final.npz", allow_pickle=False) as archive:
        assert "sky_paint_factor" not in archive.files
    stored = LinearImage.load(folder / "final.npz")
    assert stored.sky_paint_factor is None and stored.sky_mask is not None and "skyPaintFactor" not in stored.tone_record
    for exposure in (0.5, -1.0):
        assert engine.retone(folder, exposure, CONFIG)["image"] == str(folder / "final.png")
        rgb = png_rgb(folder / "final.png")
        assert np.array_equal(rgb, tone.display(replace(stored, sky_paint_factor=1.0), exposure, TUNABLES)[0])
        assert np.abs(rgb[5:11, 8:18].astype(float) - np.array([0.4, 0.6, 0.9]) * 255).max() <= 1  # undimmed


# ---- Plan 7 Task 3: the sky behind a lamp's glowing glass before a window (BL-001) ----

@pytest.mark.parametrize("denoise", [False, True])
def test_BL_001_a_job_with_a_lamp_before_a_window_records_the_glow_and_a_retone_reproduces_it(tmp_path, probe, monkeypatch,
                                                                                             denoise):
    """Task 2's day fixture (the glowing globe 1 m before the open window, from SKY_VIEW, where it is seen against the sky)
    as a tiny CPU job: final.npz's `sky_glow` is above 0 on the globe's painted sky and 0 where no sky is behind the glass;
    every preview and the final image tone.display sees carry it; a re-tone at the job's exposure reproduces final.png
    byte for byte (as test_AC_31_2_a_retone_at_the_same_exposure_reproduces_final_png asserts for every job)."""
    import test_lamp_glow

    toned = []
    display = tone.display

    def watched(image, *args, **kwargs):
        toned.append(image.sky_glow is not None and image.sky_glow.max() > 0)
        return display(image, *args, **kwargs)

    monkeypatch.setattr(tone, "display", watched)
    folder = tmp_path / "job"
    width, height = 96, 72
    path = fixturegen.make_package(folder, sun=True, sky_texture=test_lamp_glow.SKY_MAP, glass=False,
                                   lamp_at=test_lamp_glow.DAY_LAMP_AT, lamp_body="glass", camera=test_lamp_glow.SKY_VIEW,
                                   width=width, height=height)
    done, events, _ = render(path, probe, device="cpu", denoise=denoise)
    assert done["type"] == "done", done
    image = LinearImage.load(folder / "final.npz")
    assert image.sky_glow is not None and image.sky_glow.shape == (height, width, 3) and image.sky_glow.dtype == np.float32
    glowing = image.sky_glow.max(axis=-1) > 0
    assert glowing.sum() >= 10, glowing.sum()
    assert (image.sky_mask[glowing] > 0).all() and image.sky_mask[glowing].max() == pytest.approx(1.0)
    assert events.of("frame") and len(toned) >= len(events.of("frame")) + 1 and all(toned), toned  # previews, the final
    assert_png_is_the_toned_npz(done, folder)
    monkeypatch.setattr(tone, "display", display)
    before = png_rgb(folder / "final.png")
    assert engine.retone(folder, done["exposure"]["exposure_EV"], CONFIG)["image"] == str(folder / "final.png")
    assert np.array_equal(png_rgb(folder / "final.png"), before)


def test_BL_008_BL_001_a_panorama_with_glowing_glass_before_a_window_paints_the_sky_behind_it(tmp_path, probe):
    """Plan 7 Task 5: a Spherical day job (64 x 32, CPU) with a sky picture and a lamp's glowing glass globe 0.5 m before the
    open window, seen against the sky: the scene carries the second marker, the stop-glass id and the glow group
    (SceneStats.sky_behind_glass), and the film's OBJECT_ID_MASK and second marker are read through the environment camera.
    The job ends done with no note, the sky layers and the glow are finite, final.npz's `sky_glow` is above 0 on the globe's
    pixels (the pixels whose ray is within 20 degrees of the globe, the globe, 0.5 m away, spanning about 16 degrees round its centre) with the sky covering them, and the picture's colour is
    the environment camera's (sky_colour_image) through the clear glass."""
    import test_lamp_glow
    from sunroom_render.sky_colour import camera_rays

    camera = {"position": (2.0, 1.5, 1.2), "forward": (0.0, -1.0, 0.0)}  # the globe straight ahead, 0.5 m away
    folder, cache = tmp_path / "job", SceneCache()
    path = fixturegen.make_package(folder, sun=True, sky_texture=test_lamp_glow.SKY_MAP, glass=False,
                                   lamp_at=test_lamp_glow.DAY_LAMP_AT, lamp_body="glass", lens="spherical", camera=camera,
                                   width=64, height=32)
    done, events, _ = render(path, probe, device="cpu", denoise=False, cache=cache)
    assert done["type"] == "done" and done["notes"] == [], done
    assert cache.get(cache.fingerprint, NOTHING_SHRUNK)[1].sky_behind_glass is True
    image = LinearImage.load(folder / "final.npz")
    layers = sky_layer_fields(image)
    assert all(layer is not None and np.isfinite(layer).all() for layer in layers.values()), [k for k, v in layers.items() if v is None]
    render_block = json.loads(path.read_text(encoding="utf-8"))
    rays = camera_rays(render_block["camera"], 64, 32)
    globe = np.asarray(test_lamp_glow.DAY_LAMP_AT) - np.asarray(camera["position"])
    angle = np.degrees(np.arccos(np.clip(rays @ (globe / np.linalg.norm(globe)), -1, 1)))
    glowing = image.sky_glow.max(axis=-1) > 0
    assert glowing.sum() >= 5, glowing.sum()
    assert (angle[glowing] < 20).all(), angle[glowing].max()  # the glow is on the globe, nowhere else
    assert (image.sky_mask[glowing] > 0).all() and image.sky_glow[glowing].min() > 0
    with Image.open(io.BytesIO(test_lamp_glow.SKY_MAP)) as picture:
        expected = sky_colour_image(np.asarray(picture.convert("RGB")), render_block["camera"], 64, 32)
    assert np.abs(image.sky_colour - expected).max() <= 0.02  # clear glass gives the picture's colour its hue only: none
    assert events.of("frame")


# ---- BL-089: `render --dark-glow` (renderer 0.8.1) ----

def day_lamp(folder):
    """A day fixture with a glass globe 1 m before the open window and a sky picture: from the default camera the
    globe is seen against the ground outside."""
    return package(folder, glass=False, sun=True, sky_texture=sky_picture(), lamp_body="glass", lamp_at=(2.0, 1.0, 1.2),
                   camera=None)


def test_BL_089_dark_glow_renders_no_emission_and_keeps_the_sky_layers(tmp_path):
    on = run_cli(day_lamp(tmp_path / "on"), "--measure")
    assert on.returncode == 0, on.stdout[-500:]
    dark = run_cli(day_lamp(tmp_path / "dark"), "--measure", "--dark-glow")
    assert dark.returncode == 0, dark.stdout[-500:]
    assert json.loads(dark.stdout.splitlines()[-1])["type"] == "done"
    with np.load(tmp_path / "on" / "measure.npz") as layers:
        emission_on = layers["emission"].sum(axis=-1)
    with np.load(tmp_path / "dark" / "measure.npz") as layers:
        emission_dark = layers["emission"].sum(axis=-1)
    image_on = LinearImage.load(tmp_path / "on" / "final.npz")
    image_dark = LinearImage.load(tmp_path / "dark" / "final.npz")
    glow = (emission_on > 0) & (image_on.sky_mask < 0.01)  # the globe's glow, against the ground (no sky there)
    assert glow.sum() > 20
    assert emission_dark[glow].max() == 0
    assert image_dark.sky_mask is not None


def test_BL_089_dark_glow_and_no_glow_together_are_refused(tmp_path):
    run = run_cli(day_lamp(tmp_path / "job"), "--dark-glow", "--no-glow")
    assert run.returncode == 2
    assert "not allowed with argument" in run.stderr


# ---- BL-135: `render --tunables FILE` and `--seed N` (renderer 0.8.2, tools only) ----

def test_BL_135_cli_bad_override_exits_2(tmp_path, capsys):
    pkg = package(tmp_path / "job")
    files = {"unknown key": '{"lamps.bulbMeshRadiusFactr": 0.5}', "type change": '{"presets.draft": 3}',
             "not json": "{", "not an object": "[1]"}
    for what, text in files.items():
        bad = tmp_path / "bad.json"
        bad.write_text(text, encoding="utf-8")
        with pytest.raises(SystemExit) as exit_:
            main(["render", str(pkg), "--tunables", str(bad)])
        assert exit_.value.code == 2, what
        error = capsys.readouterr().err
        assert {"unknown key": "lamps.bulbMeshRadiusFactr", "type change": "presets.draft", "not json": str(bad),
                "not an object": str(bad)}[what] in error, (what, error)
    with pytest.raises(SystemExit) as exit_:
        main(["render", str(pkg), "--tunables", str(tmp_path / "missing.json")])
    assert exit_.value.code == 2 and "missing.json" in capsys.readouterr().err
    assert not (tmp_path / "job" / "renderer.log").exists()  # refused before any job
    for seed in ("-1", str(2 ** 32), "seven"):
        with pytest.raises(SystemExit) as exit_:
            main(["render", str(pkg), "--seed", seed])
        assert exit_.value.code == 2 and "seed" in capsys.readouterr().err


@pytest.mark.parametrize("gpu", [True, False])
def test_BL_135_seed_reaches_render_config(gpu):
    assert luxcore_settings(gpu=gpu, seed=7).Get("renderengine.seed").GetInt() == 7
    assert luxcore_settings(gpu=gpu, seed=0).Get("renderengine.seed").GetInt() == 0
    top = luxcore_settings(gpu=gpu, seed=2 ** 32 - 1)
    assert top.Get("renderengine.seed").GetUnsignedLongLong() == 2 ** 32 - 1
    assert not luxcore_settings(gpu=gpu).IsDefined("renderengine.seed")  # no seed asked: LuxCore's own


def test_BL_135_override_reaches_the_render(tmp_path):
    """`render --tunables` changes what the render computes, not only the dict: `tone.albedoFloor` 0.95 (0.05 shipped)
    leaves no pixel of the fixture room light enough to read the white point on, so the job's
    `done.exposure.whitePoint` is null where the plain job's is measured; the job's own renderer.log records the
    override and the seed. (Until renderer 0.10.0 this test moved `tone.directLightFloor` under the 24 Nov rule; by day
    W = W_t barely moves with that floor.)"""
    def white_point_of(folder, *extra):
        run = run_cli(package(folder), *extra)
        assert run.returncode == 0, run.stderr[-500:] + run.stdout[-500:]
        return json.loads(run.stdout.splitlines()[-1])["exposure"]["whitePoint"]

    overrides = tmp_path / "overrides.json"
    overrides.write_text('{"tone.albedoFloor": 0.95}', encoding="utf-8")
    plain = white_point_of(tmp_path / "plain")
    changed = white_point_of(tmp_path / "changed", "--tunables", str(overrides), "--seed", "7")
    assert plain is not None and changed is None, (plain, changed)
    log = (tmp_path / "changed" / "renderer.log").read_text(encoding="utf-8")
    assert 'tunables overrides: {"tone.albedoFloor": 0.95}' in log
    assert "seed: 7" in log
    plain_log = (tmp_path / "plain" / "renderer.log").read_text(encoding="utf-8")
    assert "seed" not in plain_log


def test_BL_135_the_merged_tunables_are_the_jobs_tunables(probe):
    """What the CLI hands the engine is `Config.tunables` merged: a job built from it reads the override everywhere."""
    config = Config(CONFIG.thresholds, merge_overrides(TUNABLES, {"render.sobolBucketSize": 4}),
                    {"render.sobolBucketSize": 4})
    job = RenderJob(RenderRequest(Path("job") / "room.sh3d_render.json"), Events(), config, probe)
    settings = job._settings(Path("job"), 64, 48, _Halts(samples=16, time_s=None, depth=8), None, True, False, True)
    assert settings.Get("sampler.sobol.bucketsize").GetInt() == 4
    assert TUNABLES["render"]["sobolBucketSize"] == 1  # the loaded file is untouched


# ---- Plan 9 (8 Dec 2026, BL-157): the glass layer, a MATERIAL_ID output (glass-mask spike D1) ----

@pytest.mark.parametrize("denoise, unlit, sky, behind_glass", [(d, u, s, b) for d, u, s, b in
                                                                product([False, True], repeat=4) if s or not b])
def test_AC_13_1_the_film_has_the_glass_output_when_the_scene_has_glass(tmp_path, denoise, unlit, sky, behind_glass):
    """MATERIAL_ID (a UINT id image: its file name is a PNG, LuxCore refuses EXR for it) comes after every other output,
    the numbers still run 0 to n - 1; without `glass` the outputs are 0.9.0's exactly."""
    outputs = engine.film_outputs(tmp_path, denoise, unlit, sky, behind_glass, glass=True)
    numbers = sorted({int(name.split(".")[2]) for name in outputs})
    assert numbers == list(range(len(numbers)))
    last = numbers[-1]
    assert outputs[f"film.outputs.{last}.type"] == "MATERIAL_ID"
    assert outputs[f"film.outputs.{last}.filename"].endswith(".png")
    plain = engine.film_outputs(tmp_path, denoise, unlit, sky, behind_glass)
    assert plain == engine.film_outputs(tmp_path, denoise, unlit, sky, behind_glass, glass=False)
    assert "MATERIAL_ID" not in plain.values()
    assert {k: v for k, v in outputs.items() if not k.startswith(f"film.outputs.{last}.")} == plain


def test_AC_13_1_glass_materials_carry_the_glass_id():
    from sunroom_render import materials
    glass = {"extensions": {"KHR_materials_transmission": {"transmissionFactor": 1.0}}}
    assert materials.material_props("g", glass, {}, CONFIG.tunables)["scene.materials.g.id"] == materials.GLASS_ID
    volume = {"extensions": {"KHR_materials_transmission": {"transmissionFactor": 1.0}, "KHR_materials_volume": {}}}
    assert materials.material_props("v", volume, {}, CONFIG.tunables)["scene.materials.v.id"] == materials.GLASS_ID
    assert "scene.materials.m.id" not in materials.material_props("m", {}, {}, CONFIG.tunables)
    assert len({materials.GLASS_ID, materials.UNLIT_ID, materials.STOP_GLASS_ID}) == 3


def test_measure_npz_holds_glass_only_when_read(tmp_path):
    layers = [np.full((2, 3, 3), v, dtype=np.float32) for v in (1, 2, 3, 4)]
    engine._save_measure(tmp_path / "old.npz", engine.LightLayers(*layers))
    with np.load(tmp_path / "old.npz", allow_pickle=False) as old:
        assert sorted(old.files) == ["albedo", "direct", "emission", "indirect"]
    glass = np.array([[0, 1, 1], [0, 0, 1]], dtype=np.float32)
    engine._save_measure(tmp_path / "new.npz", engine.LightLayers(*layers, glass=glass))
    with np.load(tmp_path / "new.npz", allow_pickle=False) as new:
        assert sorted(new.files) == ["albedo", "direct", "emission", "glass", "indirect"]
        np.testing.assert_array_equal(new["glass"], glass)


# ---- P3-3 (24 Dec 2026): a GPU job is checked against the GPU's memory before loading (AC-09-2, AC-22-1, AC-22-2) ----
# A probe of one CUDA GPU of 4096 MiB, LuxCore listing the Windows PC's devices and nvidia-smi's readings monkeypatched,
# so these GPU jobs run on any machine: a refusal ends before any status, and a job that passes the check is stopped
# where its scene would be built (`run_to_the_build`), before any LuxCore session.

GPU_MB = 4096
GPU_4096 = Probe(luxcore=pyluxcore.Version(), devices=[DeviceInfo("NVIDIA GeForce RTX 3070 Ti", "CUDA_GPU", GPU_MB,
                                                                   "560.94")], optix=False, notes=[])
MODEL = vram_check.MemoryModel.of(TUNABLES)
TOO_LARGE_KEYS = {"type", "code", "message", "needMB", "freeMB", "othersMB", "fits", "part"}
HUGE = {"width": 8192, "height": 6144}  # 50 megapixels: no 4096 MiB GPU holds its film


@pytest.fixture
def fake_gpu(monkeypatch):
    """`fake_gpu(used, free)`: GPU_4096 is a GPU job's device, and nvidia-smi says `used` MiB are in use and `free` are
    free (None: it cannot answer), to the check and to the peak's sampling. The test switches are off unless the test
    sets them."""
    monkeypatch.setattr(pyluxcore, "GetOpenCLDeviceList", lambda: WINDOWS_DEVICE_LIST)
    monkeypatch.delenv(engine.NO_VRAM_CHECK_ENV, raising=False)
    monkeypatch.delenv(engine.VRAM_IN_USE_ENV, raising=False)

    def readings(used, free):
        monkeypatch.setattr(devices, "vram_used_free_mb", lambda: (used, free))
        monkeypatch.setattr(devices, "vram_used_mb", lambda: used)

    # its driver is the recorded one: a job prepares the GPU only for kernels that are not cached
    driver_record.write(driver_record.path(), GPU_4096.driver)
    return readings


def run_to_the_build(path, probe, monkeypatch, cache=None, **request):
    """One job of the package at `path`, stopped where build_scene would start, so a GPU job never reaches LuxCore.
    Returns (its result, its Events, the texture plans build_scene was given)."""
    jobs, plans = [], []

    def build_scene(pkg, work, config, should_stop, light_groups=False, sky_light="picture",
                    texture_plan=NOTHING_SHRUNK):
        plans.append(texture_plan)
        jobs[0].stop()
        raise LoadStopped

    monkeypatch.setattr(engine, "build_scene", build_scene)
    events = Events()
    jobs.append(RenderJob(RenderRequest(path, **request), events, CONFIG, probe, cache))
    return jobs[0].run(), events, plans


def expected_check(path, used, own, free, denoise=True):
    """What vram_check.check says of the package at `path` on GPU_4096."""
    raw = engine.read_package(path)
    scan = vram_check.scan_package(raw, denoise, MODEL.texture_bytes_per_texel)
    image = raw.render["image"]
    return vram_check.check(MODEL, scan, image["width"], image["height"], GPU_MB, used, own, free), scan


def assert_too_large(result, check, part):
    assert (result["type"], result["code"]) == ("error", "too-large"), result
    assert set(result) == TOO_LARGE_KEYS
    assert result["part"] == part
    assert result["needMB"] == math.floor(check.need_mb) and isinstance(result["needMB"], int)
    assert result["freeMB"] == math.floor(check.free_mb) and isinstance(result["freeMB"], int)
    assert result["othersMB"] == math.floor(check.others_mb) and isinstance(result["othersMB"], int)
    fits = None if check.fits is None else {"width": check.fits[0], "height": check.fits[1]}
    assert result["fits"] == fits
    assert result["needMB"] > result["freeMB"]


def test_AC_09_2_too_large_comes_before_any_status_with_its_fields(tmp_path, probe, monkeypatch, fake_gpu):
    """A GPU job that cannot fit at its size is refused before it sends any status or builds anything: `error`
    `too-large` with the need, the free memory, other programs' share and the size `vram_check.check` names; the scene
    kept from the job before stays kept."""
    cache = SceneCache()
    run_cpu(package(tmp_path / "before"), probe, cache)
    kept = cache.fingerprint
    fake_gpu(used=0, free=None)
    path = package(tmp_path / "job", **HUGE)
    result, events, plans = run_to_the_build(path, GPU_4096, monkeypatch, cache, device="gpu")
    check, _ = expected_check(path, used=0, own=0, free=None)
    assert check.refused and check.fits is not None  # the precondition: a smaller image would fit
    assert_too_large(result, check, "image")
    assert events.timed == [] and plans == []
    assert cache.fingerprint == kept and cache.get(kept, NOTHING_SHRUNK) is not None
    assert not (tmp_path / "job" / "lux").exists()
    assert any(line.startswith("vram: need ") for line in log_lines(tmp_path / "job"))


def test_a_home_that_fits_at_no_size_is_part_home(tmp_path, monkeypatch, fake_gpu):
    """When no image of the job's proportions would fit (here the free memory is below the model's base), `fits` is null
    and `part` is "home"."""
    fake_gpu(used=3500, free=512)
    path = package(tmp_path / "job")
    result, events, plans = run_to_the_build(path, GPU_4096, monkeypatch, device="gpu")
    check, _ = expected_check(path, used=3500, own=0, free=512)
    assert check.refused and check.fits is None
    assert_too_large(result, check, "home")
    assert events.timed == [] and plans == []


def test_a_gpu_job_without_nvidia_smi_is_checked_on_the_assumed_figure(tmp_path, monkeypatch, fake_gpu):
    """Review Focus 1: with nvidia-smi missing, the check takes `memory.assumedInUseMB` as the memory in use: a job
    that fits goes on to load, nothing shrunk, and one that does not is refused with figures; nothing waits for
    nvidia-smi."""
    monkeypatch.setattr(devices.shutil, "which", lambda name: None)  # no nvidia-smi on PATH; the real readings
    assert devices.vram_used_free_mb() == (None, None)
    started = time.monotonic()
    small, events, plans = run_to_the_build(package(tmp_path / "small"), GPU_4096, monkeypatch, device="gpu")
    assert small["type"] == "done" and small["stopped"] is True, small
    assert events.phases() == ["loading"] and plans == [NOTHING_SHRUNK]
    path = package(tmp_path / "huge", **HUGE)
    result, events, plans = run_to_the_build(path, GPU_4096, monkeypatch, device="gpu")
    check, _ = expected_check(path, used=None, own=0, free=None)
    assert_too_large(result, check, "image")
    assert result["freeMB"] == (GPU_MB - MODEL.assumed_in_use_mb) // MODEL.free_round_mb * MODEL.free_round_mb
    assert result["othersMB"] == MODEL.assumed_in_use_mb
    assert events.timed == [] and plans == []
    assert time.monotonic() - started < CONFIG.tunables["client"]["nvidiaSmiTimeout_s"]


def test_the_in_use_switch_adds_to_the_reading(tmp_path, monkeypatch, fake_gpu):
    """`SUNROOM_TEST_VRAM_IN_USE_MB` (protocol section 9, test only) is added to nvidia-smi's in-use reading and taken
    from its free reading: a job that fits on the real readings is refused with the switch's figures."""
    fake_gpu(used=500, free=3000)
    path = package(tmp_path / "job")
    assert not expected_check(path, used=500, own=0, free=3000)[0].refused
    monkeypatch.setenv(engine.VRAM_IN_USE_ENV, "2800")
    result, events, plans = run_to_the_build(path, GPU_4096, monkeypatch, device="gpu")
    check, _ = expected_check(path, used=3300, own=0, free=200)
    assert_too_large(result, check, "home")
    assert result["othersMB"] == 3300 and result["freeMB"] == 0
    assert events.timed == [] and plans == []


def test_the_check_off_switch_renders_without_a_plan(tmp_path, monkeypatch, fake_gpu):
    """Ruling R6: `SUNROOM_TEST_NO_VRAM_CHECK=1` (protocol section 9, test only; BL-027's test) lets a job the check
    would refuse go on to load, with no texture shrunk; renderer.log says the check is off."""
    fake_gpu(used=3500, free=512)
    path = package(tmp_path / "job", texture=big_texture())
    assert expected_check(path, used=3500, own=0, free=512)[0].refused
    monkeypatch.setenv(engine.NO_VRAM_CHECK_ENV, "1")
    result, events, plans = run_to_the_build(path, GPU_4096, monkeypatch, device="gpu")
    assert result["type"] == "done" and result["stopped"] is True, result
    assert events.phases() == ["loading"] and plans == [NOTHING_SHRUNK]
    assert result["texturesReduced"] is None
    assert any("check off" in line for line in log_lines(tmp_path / "job"))


def test_AC_22_2_a_home_that_fits_reuses_the_kept_scene_and_reports_nothing_shrunk(tmp_path, probe):
    """A home whose textures fit renders as before: the second job of it reuses the kept scene, and neither shrank a
    texture (`done.texturesReduced` null)."""
    cache = SceneCache()
    first, first_phases = run_cpu(package(tmp_path / "first", texture=b"png"), probe, cache)
    second, second_phases = run_cpu(package(tmp_path / "second", texture=b"png"), probe, cache)
    assert first_phases[0] == "loading" and second_phases[0] == "reusing"
    assert first["sceneReused"] is False and second["sceneReused"] is True
    assert first["texturesReduced"] is None and second["texturesReduced"] is None


def test_cpu_jobs_skip_the_check(tmp_path, monkeypatch):
    """A CPU job is never checked, shrinks nothing and is never refused, here on a probe whose only GPU has 1 MiB."""
    tiny = Probe(luxcore=pyluxcore.Version(), devices=[DeviceInfo("tiny", "CUDA_GPU", 1, None)], optix=False, notes=[])

    def no_reading():
        raise AssertionError("a CPU job asked nvidia-smi for the GPU's memory")

    monkeypatch.setattr(devices, "vram_used_free_mb", no_reading)
    monkeypatch.setattr(devices, "vram_used_mb", no_reading)
    done, events, _ = render(package(tmp_path / "job", texture=b"png"), tiny, device="cpu", denoise=False)
    assert done["type"] == "done" and done["device"] == "cpu", done
    assert done["texturesReduced"] is None
    assert events.phases()[0] == "loading"
    assert not any(line.startswith("vram:") for line in log_lines(tmp_path / "job"))


def big_texture(side=4096):
    """A flat RGB PNG of `side` x `side`: 48 MiB in GPU memory at 4096, under 60 kB on disk."""
    buffer = io.BytesIO()
    Image.new("RGB", (side, side), (200, 100, 50)).save(buffer, "PNG")
    return buffer.getvalue()


def stop_within(path, width, height, texture_bytes):
    package_mb = (path.stat().st_size + (path.parent / "room.glb").stat().st_size) / vram_check.MIB
    return round(vram_check.stop_within_s(TUNABLES, package_mb, width, height, texture_bytes), 3)


def test_the_first_status_announces_how_long_a_stop_may_take(tmp_path, probe, monkeypatch, fake_gpu):
    """Every job's first status, `loading` or `reusing`, carries `stopWithin_s`: vram_check.stop_within_s of the
    package's MiB, the image's megapixels and the texture bytes the job parses, whole for a CPU job (ruling R21) and as
    planned for a GPU job; no later status carries it. The GPU job's plan differs from the kept scene's (nothing
    shrunk; its image is larger, which leaves the fingerprint as it is), so it loads the home again."""
    cache, texture = SceneCache(), big_texture()
    path = package(tmp_path / "first", texture=texture)
    width, height = fixturegen.WIDTH, fixturegen.HEIGHT
    scan = vram_check.scan_package(engine.read_package(path), False, MODEL.texture_bytes_per_texel)
    whole = sum(texture.bytes_at(0) for texture in scan.textures) + scan.sky_bytes
    done, events, _ = render(path, probe, cache=cache, device="cpu", denoise=False)
    assert done["type"] == "done", done
    statuses = events.of("status")
    assert statuses[0]["phase"] == "loading" and statuses[0]["stopWithin_s"] == stop_within(path, width, height, whole)
    assert all("stopWithin_s" not in status for status in statuses[1:])
    shutil.copytree(tmp_path / "first", tmp_path / "second")
    again, events, _ = render(tmp_path / "second" / path.name, probe, cache=cache, device="cpu", denoise=False)
    assert events.of("status")[0]["phase"] == "reusing" and again["sceneReused"] is True, again
    assert events.of("status")[0]["stopWithin_s"] == stop_within(path, width, height, whole)

    fake_gpu(used=0, free=1536)
    path = package(tmp_path / "gpu", texture=texture, width=1600, height=1200)
    check, scan = expected_check(path, used=0, own=0, free=1536, denoise=False)
    assert not check.refused and check.plan != NOTHING_SHRUNK  # the precondition: the texture is halved
    planned = sum(texture.bytes_at(check.plan.halved(texture.index)) for texture in scan.textures) + scan.sky_bytes
    result, events, plans = run_to_the_build(path, GPU_4096, monkeypatch, cache, device="gpu", denoise=False)
    assert result["type"] == "done" and result["stopped"] is True, result
    assert plans == [check.plan]
    assert events.of("status")[0]["phase"] == "loading"
    assert events.of("status")[0]["stopWithin_s"] == stop_within(path, 1600, 1200, planned)
    assert planned < whole


def test_D6_the_probe_reads_the_memory_in_use_before_luxcore_starts_and_at_the_end(monkeypatch):
    """`Probe.vram_own_mb` (spike D6) is the memory in use at the end of the probe, once LuxCore is up, less the memory
    in use before it started, read with the driver in one nvidia-smi call before init_luxcore; never below 0, and 0 (the
    driver null) when nvidia-smi cannot answer, which it is then not asked again at the end."""
    calls, real_init = [], devices.init_luxcore
    answers = {("driver_version", "memory.used"): ["560.94, 2207"], ("memory.used",): ["2300"]}

    def nvidia_smi(*fields):
        calls.append(fields)
        return answers.get(fields)

    def init_luxcore():
        calls.append("init")
        real_init()

    monkeypatch.setattr(devices, "nvidia_smi", nvidia_smi)
    monkeypatch.setattr(devices, "init_luxcore", init_luxcore)
    probe = devices.probe()
    assert calls[:2] == [("driver_version", "memory.used"), "init"] and calls[-1] == ("memory.used",)
    assert probe.vram_own_mb == 93
    assert all(device.driver == "560.94" for device in probe.devices)
    answers[("memory.used",)] = ["2100"]  # less in use after: never below 0
    assert devices.probe().vram_own_mb == 0
    answers.clear()  # nvidia-smi does not answer
    calls.clear()
    silent = devices.probe()
    assert silent.vram_own_mb == 0 and all(device.driver is None for device in silent.devices)
    assert calls == [("driver_version", "memory.used"), "init"]  # no closing reading: one wait, not two


def test_the_check_reads_in_use_and_free_in_one_nvidia_smi_call(monkeypatch):
    """The check's two readings, `memory.used` and `memory.free`, come from one nvidia-smi call; both None when it
    cannot answer."""
    calls = []

    def nvidia_smi(*fields):
        calls.append(fields)
        return ["2207, 5800"]

    monkeypatch.setattr(devices, "nvidia_smi", nvidia_smi)
    assert devices.vram_used_free_mb() == (2207, 5800) and calls == [("memory.used", "memory.free")]
    monkeypatch.setattr(devices, "nvidia_smi", lambda *fields: None)
    assert devices.vram_used_free_mb() == (None, None)


def test_R35_nvidia_smi_waits_the_timeout_the_client_counts_on(monkeypatch):
    """Ruling R35: one nvidia-smi call waits `client.nvidiaSmiTimeout_s` of config/tunables.json, the figure the client
    adds to its stop deadline before a job's first status (the memory check's call comes before that status and cannot
    be interrupted), so the two sides read one figure."""
    asked = []

    def hung(command, **kwargs):
        asked.append(kwargs.get("timeout"))
        raise subprocess.TimeoutExpired(command, kwargs.get("timeout"))

    monkeypatch.setattr(devices.shutil, "which", lambda name: "nvidia-smi")
    monkeypatch.setattr(devices.subprocess, "run", hung)
    assert devices.vram_used_free_mb() == (None, None)
    assert asked == [load_config().tunables["client"]["nvidiaSmiTimeout_s"]]
    other = merge_overrides(load_config().tunables, {"client.nvidiaSmiTimeout_s": 3.5})
    monkeypatch.setattr(devices, "load_config", lambda: Config(thresholds={}, tunables=other))
    assert devices.vram_used_mb() is None
    assert asked[-1] == 3.5  # read from the configuration, not a constant of its own


def test_a_hung_nvidia_smi_costs_one_wait_per_check_and_per_probe(tmp_path, monkeypatch, fake_gpu):
    """Review Focus 1 with nvidia-smi on PATH and not answering (every call ends in its timeout, here at once): a GPU
    job's check asks it once and is checked on the assumed figure, and the probe asks it once, skipping the closing
    reading after no answer (its own share 0), so a hung nvidia-smi costs one timeout at each, not two."""
    calls = []

    def hung(command, **kwargs):
        calls.append(command)
        raise subprocess.TimeoutExpired(command, kwargs.get("timeout"))

    monkeypatch.setattr(devices.shutil, "which", lambda name: "nvidia-smi")
    monkeypatch.setattr(devices.subprocess, "run", hung)
    small, events, plans = run_to_the_build(package(tmp_path / "small"), GPU_4096, monkeypatch, device="gpu")
    assert small["type"] == "done" and small["stopped"] is True, small
    assert events.phases() == ["loading"] and plans == [NOTHING_SHRUNK]
    assert len(calls) == 1
    path = package(tmp_path / "huge", **HUGE)
    result, events, plans = run_to_the_build(path, GPU_4096, monkeypatch, device="gpu")
    assert_too_large(result, expected_check(path, used=None, own=0, free=None)[0], "image")
    assert result["othersMB"] == MODEL.assumed_in_use_mb and events.timed == [] and plans == []
    assert len(calls) == 2
    monkeypatch.setattr(devices, "_optix_supported", lambda select: False)  # LuxCore lists the Windows PC's devices
    calls.clear()
    probe = devices.probe()
    assert len(calls) == 1
    assert probe.vram_own_mb == 0 and all(device.driver is None for device in probe.devices)


def test_R23_a_reused_scene_reports_the_textures_its_plan_shrank(tmp_path, monkeypatch, fake_gpu):
    """Ruling R23: `done.texturesReduced` reaches `done` without a GPU render. A scene built on the CPU with the plan
    the GPU check gives (one texture halved twice) is kept under the package's fingerprint; the GPU job reuses it
    (stopped at `reusing`), builds nothing and reports `sceneReused` and its plan's `reduced`."""
    fake_gpu(used=0, free=1536)
    path = package(tmp_path / "job", texture=big_texture(), width=1600, height=1200)
    check, scan = expected_check(path, used=0, own=0, free=1536, denoise=False)
    assert not check.refused and check.plan != NOTHING_SHRUNK  # the precondition: the texture is halved
    raw, cache = engine.read_package(path), SceneCache()
    scene, stats = engine.build_scene(engine.parse_package(raw), raw.folder, CONFIG, texture_plan=check.plan)
    cache.keep(engine.scene_fingerprint(raw), check.plan, scene, stats)
    jobs, events = [], Events()

    def emit(event):
        events(event)
        if event.get("phase") == "reusing":
            jobs[0].stop()

    def no_build(*args, **kwargs):
        raise AssertionError("a reused scene was built again")

    monkeypatch.setattr(engine, "build_scene", no_build)
    jobs.append(RenderJob(RenderRequest(path, device="gpu", denoise=False), emit, CONFIG, GPU_4096, cache))
    result = jobs[0].run()
    assert result["type"] == "done" and result["stopped"] is True, result
    assert events.phases() == ["reusing"] and result["sceneReused"] is True
    assert result["texturesReduced"] is not None and result["texturesReduced"] == check.plan.reduced(scan)


def test_R23_the_measured_line_comes_only_after_start(tmp_path, monkeypatch, fake_gpu):
    """Ruling R23: renderer.log's `vram: predicted ..., measured ...` line follows a GPU job's session only when the
    session was started: a job stopped once its session was made, before Start(), writes the check's line alone.
    LuxCore's config and session are stand-ins, so this runs on any machine."""
    fake_gpu(used=500, free=3000)
    jobs = []

    class Config:
        def __init__(self, settings, scene):
            pass

        def HasCachedKernels(self):
            return True

    class Session:
        def __init__(self, config):
            jobs[0].stop()  # the stop comes once the session is made, before Start()

        def IsStarted(self):
            return False

        def Start(self):
            raise AssertionError("a stopped job's session was started")

    monkeypatch.setattr(pyluxcore, "RenderConfig", Config)
    monkeypatch.setattr(pyluxcore, "RenderSession", Session)
    jobs.append(RenderJob(RenderRequest(package(tmp_path / "job"), device="gpu"), Events(), CONFIG, GPU_4096, None))
    result = jobs[0].run()
    assert result["type"] == "done" and result["stopped"] is True, result
    lines = [line for line in log_lines(tmp_path / "job") if line.startswith("vram:")]
    assert len(lines) == 1 and lines[0].startswith("vram: need "), lines


# ---- P3-5 Task 2: `driver-too-old` (BL-232). LuxCore's config and session are stand-ins, so this runs anywhere. ----


def test_driver_too_old_is_matched_in_the_exception_text():
    assert engine.driver_too_old(RuntimeError("CUDA driver error CUDA_ERROR_UNSUPPORTED_PTX_VERSION (222)"))
    assert engine.driver_too_old(RuntimeError("OPTIX_ERROR_UNSUPPORTED_ABI_VERSION"))
    assert not engine.driver_too_old(RuntimeError("CUDA_ERROR_OUT_OF_MEMORY"))


@pytest.fixture
def gpu_job_with_stub_session(tmp_path, monkeypatch, fake_gpu):
    """A GPU job whose session's Start() raises `start_error`; None (the default) fails the test if Start() is
    reached."""
    fake_gpu(used=500, free=3000)
    monkeypatch.delenv(engine.DRIVER_TOO_OLD_ENV, raising=False)

    class Config:
        def __init__(self, settings, scene):
            pass

        def HasCachedKernels(self):
            return True

    class Session:
        def __init__(self, config):
            pass

        def IsStarted(self):
            return False

        def Start(self):
            raise job.start_error or AssertionError("the session was started")

    monkeypatch.setattr(pyluxcore, "RenderConfig", Config)
    monkeypatch.setattr(pyluxcore, "RenderSession", Session)
    job = RenderJob(RenderRequest(package(tmp_path / "job"), device="gpu"), Events(), CONFIG, GPU_4096, None)
    job.start_error = None
    return job


def test_a_gpu_job_whose_start_fails_that_way_ends_driver_too_old(gpu_job_with_stub_session):
    gpu_job_with_stub_session.start_error = RuntimeError("CUDA driver API error CUDA_ERROR_UNSUPPORTED_PTX_VERSION")
    result = gpu_job_with_stub_session.run()
    assert result["type"] == "error" and result["code"] == "driver-too-old", result
    assert result["driver"] == "560.94" and "UNSUPPORTED_PTX_VERSION" in result["message"]


def test_the_test_switch_makes_a_gpu_start_fail_that_way(monkeypatch, gpu_job_with_stub_session):
    monkeypatch.setenv("SUNROOM_TEST_DRIVER_TOO_OLD", "1")
    result = gpu_job_with_stub_session.run()
    assert result["code"] == "driver-too-old" and result["driver"] == "560.94", result
    assert "SUNROOM_TEST_DRIVER_TOO_OLD" in result["message"]


def test_the_driver_too_old_switch_leaves_a_cpu_job_alone(tmp_path, probe, monkeypatch):
    monkeypatch.setenv("SUNROOM_TEST_DRIVER_TOO_OLD", "1")
    done, _, _ = render(package(tmp_path / "job"), probe, device="cpu", denoise=False)
    assert done["type"] == "done", done


def test_R23_the_measured_figure_is_never_below_0():
    """The measured figure is the peak above the memory in use at the check, never below 0: a peak under that reading
    (another program let go of memory meanwhile) reads 0."""
    fit = engine._Fit(NOTHING_SHRUNK, None, 0.0, checked=True, predicted_mb=922.4, in_use_mb=2100)
    assert engine._vram_measured(fit, 2050) == "vram: predicted 922 MB, measured 0 MB above 2100 MB in use"
    assert engine._vram_measured(fit, 2737) == "vram: predicted 922 MB, measured 637 MB above 2100 MB in use"


# ---- P3-3 Task 6: `stopping`, `finishing`, and a preview that yields to Stop (AC-07-1, BL-024, BL-028) ----


def statuses_and_frames(events):
    """The job's statuses (by phase) and frames (as "frame"), in the order they came."""
    return [event["phase"] if event["type"] == "status" else "frame" for _, event in events.timed]


def test_AC_07_1_stopping_follows_rendering_then_done(tmp_path, probe):
    """AC-07-1: a stop while rendering halts the session, then `stopping` goes out once, after every frame and within
    TH-05 of the stop, then the stopped images are written (not denoised) and `done` says stopped."""
    events, jobs, stopped_at = Events(), [], []

    def emit(event):
        events(event)
        if event["type"] == "frame" and not stopped_at:
            stopped_at.append(time.monotonic())
            jobs[0].stop()

    folder = tmp_path / "job"
    jobs.append(RenderJob(RenderRequest(package(folder, LONG_RENDER), device="cpu"), emit, CONFIG, probe))
    done = jobs[0].run()
    assert done["type"] == "done" and done["stopped"] is True, done
    assert events.phases() == ["loading", "rendering", "stopping"]
    order = statuses_and_frames(events)
    assert order[-1] == "stopping" and "frame" in order  # no frame after `stopping`
    stopping_at = next(at for at, event in events.timed if event.get("phase") == "stopping")
    assert stopping_at - stopped_at[0] <= TH05
    assert engine.STOPPED_NOTE in done["notes"]
    assert (folder / "final.png").is_file() and (folder / "final.exr").is_file()
    assert_png_is_the_toned_npz(done, folder)


@pytest.mark.parametrize("when", ["before-run", "loading"])
def test_no_stopping_for_a_stop_before_rendering(tmp_path, probe, when):
    """A stop before rendering ends the job with black images and no `stopping` (nor `finishing`): no session was
    started, so there was nothing to halt."""
    events, jobs = Events(), []

    def emit(event):
        events(event)
        if event.get("phase") == "loading":
            jobs[0].stop()

    folder = tmp_path / "job"
    jobs.append(RenderJob(RenderRequest(package(folder), device="cpu"), emit, CONFIG, probe))
    if when == "before-run":
        jobs[0].stop()
    started = time.monotonic()
    done = jobs[0].run()
    assert events.phases() == ([] if when == "before-run" else ["loading"])
    assert_stopped_before_rendering(done, folder, started)


def test_BL_028_finishing_comes_before_done_at_the_halt(tmp_path, probe):
    """BL-028: a job that reaches its halt sends `finishing` once, after its last frame and before denoising and the
    final writes (final.png does not exist yet when it goes out), then ends `done`, not stopped, denoised."""
    events, written = Events(), []
    folder = tmp_path / "job"

    def emit(event):
        events(event)
        if event.get("phase") == "finishing":
            written.append((folder / "final.png").exists())

    done = RenderJob(RenderRequest(package(folder), device="cpu", denoise=True), emit, CONFIG, probe).run()
    assert done["type"] == "done" and done["stopped"] is False, done
    assert events.phases() == ["loading", "rendering", "finishing"]
    order = statuses_and_frames(events)
    assert order[-1] == "finishing" and "frame" in order  # every frame before `finishing`
    assert written == [False]
    assert done["times"]["denoise_s"] > 0


def test_a_stop_after_finishing_is_ignored(tmp_path, probe):
    """Review Focus 4: a stop that comes once `finishing` is out (here from its emit, as when the stop crosses it on the
    pipe) changes nothing: no `stopping`, and the job ends `done`, not stopped, with its denoised image."""
    events, jobs = Events(), []

    def emit(event):
        events(event)
        if event.get("phase") == "finishing":
            jobs[0].stop()

    folder = tmp_path / "job"
    jobs.append(RenderJob(RenderRequest(package(folder), device="cpu", denoise=True), emit, CONFIG, probe))
    done = jobs[0].run()
    assert done["type"] == "done" and done["stopped"] is False, done
    assert events.phases() == ["loading", "rendering", "finishing"]
    assert engine.STOPPED_NOTE not in done["notes"]
    assert done["times"]["denoise_s"] > 0
    assert sum("Applying single OIDN" in line for line in log_lines(folder)) == 1
    assert_png_is_the_toned_npz(done, folder)


def test_a_preview_is_abandoned_on_stop(tmp_path, probe, monkeypatch):
    """Ruling R10: a stop that comes while a preview is being made (here from read_light_layers, on the preview worker,
    during the second preview) abandons it: no frame for it, and preview.png keeps the first frame's bytes, as only a
    complete preview replaces it. The job then stops as any other."""
    jobs, shown, calls = [], [], []
    real = engine.read_light_layers
    folder = tmp_path / "job"

    def light_layers(film, *args, **kwargs):
        calls.append(None)
        if len(calls) == 2:  # the second preview's
            jobs[0].stop()
        return real(film, *args, **kwargs)

    events = Events()

    def emit(event):
        events(event)
        if event["type"] == "frame":
            shown.append((folder / "preview.png").read_bytes())

    monkeypatch.setattr(engine, "read_light_layers", light_layers)
    jobs.append(RenderJob(RenderRequest(package(folder, LONG_RENDER), device="cpu", denoise=False), emit, CONFIG, probe))
    done = jobs[0].run()
    assert done["type"] == "done" and done["stopped"] is True, done
    assert len(events.of("frame")) == 1 and len(shown) == 1
    assert (folder / "preview.png").read_bytes() == shown[0]
    assert not (folder / "preview.png.tmp").exists()
    assert events.phases() == ["loading", "rendering", "stopping"]


@pytest.mark.parametrize("stop", [True, False], ids=["stopped", "halted"])
def test_AC_07_1_gpu_memory_is_given_back_before_the_stopped_write(tmp_path, probe, monkeypatch, stop):
    """AC-07-1, D3's order B (docs/phase3-log.md: Stop() alone keeps about 285 MiB until the session is closed): after a
    stop the session is halted (Stop()), `stopping` goes out, and the session is closed, its memory given back, before
    final.npz and final.png are written from the copy of its outputs; final.exr is saved from the film itself (SaveOutput)
    before the close. A job that reached its halt sends `finishing`, then writes its final images from the live film and
    closes the session after them, as before."""
    order, jobs = [], []
    real_close, real_png, real_npz = engine._Lux.close, engine._save_png, LinearImage.save

    class Film:
        """The session's film, its SaveOutput calls recorded by file name."""

        def __init__(self, film):
            self._film = film

        def __getattr__(self, name):
            return getattr(self._film, name)

        def SaveOutput(self, path, *args):
            order.append(Path(path).name)
            return self._film.SaveOutput(path, *args)

    class Session(pyluxcore.RenderSession):
        def Stop(self):
            order.append("Stop")
            return super().Stop()

        def GetFilm(self):
            return Film(super().GetFilm())

    def close(lux):
        if lux.session is not None:
            order.append("close")
        real_close(lux)

    def save_png(rgb, path, *args, **kwargs):
        order.append(Path(path).name)
        return real_png(rgb, path, *args, **kwargs)

    def save_npz(image, path):
        order.append(Path(path).name)
        return real_npz(image, path)

    def emit(event):
        if event["type"] == "status":
            order.append(event["phase"])
        elif stop and "stop" not in order:  # the first frame
            order.append("stop")
            jobs[0].stop()

    for owner, name, value in ((pyluxcore, "RenderSession", Session), (engine._Lux, "close", close),
                               (engine, "_save_png", save_png), (LinearImage, "save", save_npz)):
        monkeypatch.setattr(owner, name, value)
    folder = tmp_path / "job"
    jobs.append(RenderJob(RenderRequest(package(folder, LONG_RENDER if stop else None), device="cpu"), emit, CONFIG,
                          probe))
    done = jobs[0].run()
    assert done["type"] == "done" and done["stopped"] is stop, done
    written = [step for step in order if step != "preview.png"]
    if stop:
        assert written[written.index("stop"):] == ["stop", "Stop", "stopping", "final.exr", "close", "final.npz",
                                                   "final.png"]
    else:
        assert written[written.index("finishing"):] == ["finishing", "Stop", "final.exr", "final.npz", "final.png",
                                                        "close"]


@pytest.mark.parametrize("fixture, request_fields", [
    ({}, {}),
    ({"unlit_panel": True}, {}),
    ({"glass": True, "window_glass": True}, {"measure": True, "light_groups": True}),
    ({"glass": False, "sky_texture": "picture"}, {}),
    ({"sun": True, "sky_texture": "lamp-map", "glass": False, "lamp_body": "glass", "lamp_at": "day"}, {}),
], ids=["plain", "unlit", "glass-measure-groups", "sky", "sky-behind-glowing-glass"])
@pytest.mark.parametrize("tonemap", ["auto", "filmic"])
def test_a_stopped_job_copies_every_output_its_images_read(tmp_path, probe, fixture, request_fields, tonemap):
    """The stopped write reads only the copy of the film (FilmCopy, the session closed): every output read_light_layers,
    read_unlit_layers and read_sky_layers ask for is in it, for every kind of scene, tonemap and request (an output left
    out would end the job with `error`). So are a preview's, made from a copy too."""
    import test_lamp_glow

    fields = dict(fixture)
    if fields.get("sky_texture") == "picture":
        fields["sky_texture"] = sky_picture()
    elif fields.get("sky_texture") == "lamp-map":
        fields |= {"sky_texture": test_lamp_glow.SKY_MAP, "lamp_at": test_lamp_glow.DAY_LAMP_AT,
                   "camera": test_lamp_glow.SKY_VIEW}
    jobs = []

    def emit(event):
        if event["type"] == "frame":
            jobs[0].stop()

    folder = tmp_path / "job"
    path = package(folder, LONG_RENDER, **fields)
    render_block = json.loads(path.read_text(encoding="utf-8"))
    render_block["imagePipeline"]["tonemap"] = tonemap
    path.write_text(json.dumps(render_block), encoding="utf-8")
    jobs.append(RenderJob(RenderRequest(path, device="cpu", **request_fields), emit, CONFIG, probe))
    done = jobs[0].run()
    assert done["type"] == "done" and done["stopped"] is True, done
    assert done["samples"] > 0
    if request_fields.get("measure"):
        assert (folder / "measure.npz").is_file()


HUNG_S = 5.0  # a nvidia-smi stand-in that hangs this long (client.nvidiaSmiTimeout_s is 10 s)
NO_WAIT_S = 1.0  # what "does not wait on it" means here: well under HUNG_S


def hung_nvidia_smi(monkeypatch, answers=()):
    """devices.vram_used_mb gives `answers` in turn, then hangs HUNG_S (or until the returned event is set) and gives
    None, as a nvidia-smi that stops answering does until its timeout."""
    release, queue = threading.Event(), list(answers)

    def reading():
        if queue:
            return queue.pop(0)
        release.wait(HUNG_S)
        return None

    monkeypatch.setattr(devices, "vram_used_mb", reading)
    return release


@pytest.mark.parametrize("answering, answers, before_stop_s", [
    (False, (), 0.2),  # the sampler's first reading hangs from the start, before stop()
    (True, (None,), 0.2),  # within the sampler's wait after its first reading: the one that hangs starts at stop()
    (True, (None,), engine._VRAM_SAMPLE_S + 0.2),  # past that wait: the one that hangs started before stop()
], ids=["check-unanswered", "last-unanswered-hangs-from-stop", "last-unanswered-hangs-before-stop"])
def test_R24_the_peak_never_waits_on_a_nvidia_smi_that_does_not_answer(monkeypatch, answering, answers, before_stop_s):
    """Ruling R24: the last VRAM sample is asked for without waiting (stop()), and finish() does not wait for it when the
    latest reading went unanswered: the memory check's (`answering` False), or the sampler's own, whether the reading
    that hangs began before stop() or at it. `done` then waits on no nvidia-smi call."""
    release = hung_nvidia_smi(monkeypatch, answers)
    try:
        peak = engine._VramPeak(answering=answering)
        time.sleep(before_stop_s)  # the sampler's readings so far: the unanswered one, perhaps the one that hangs
        began = time.monotonic()
        peak.stop()
        assert peak.finish() is None
        assert time.monotonic() - began < NO_WAIT_S
    finally:
        release.set()


def test_R24_the_last_sample_is_waited_for_while_nvidia_smi_answers(monkeypatch):
    """While nvidia-smi answers, finish() waits for the last sample, taken after it was asked for, so a short job's peak
    is not lost between two samples."""
    readings = iter(range(100, 10_000))
    monkeypatch.setattr(devices, "vram_used_mb", lambda: next(readings))
    peak = engine._VramPeak()
    time.sleep(0.1)  # the first reading, then the sampler waits _VRAM_SAMPLE_S
    asked = next(readings)  # the reading the last sample must exceed
    assert peak.finish() > asked


def test_R24_a_job_stopped_with_nvidia_smi_hung_ends_without_waiting_on_it(tmp_path, monkeypatch, fake_gpu):
    """Ruling R24, the stop before Start(): a GPU job whose memory check got no answer from nvidia-smi, stopped once its
    session was made, ends `done` (stopped) without waiting on the peak's nvidia-smi reading, which hangs; vramPeakMB is
    null. LuxCore's config and session are stand-ins, so this runs on any machine."""
    fake_gpu(used=None, free=None)
    release = hung_nvidia_smi(monkeypatch)
    jobs = []

    class Config:
        def __init__(self, settings, scene):
            pass

        def HasCachedKernels(self):
            return True

    class Session:
        def __init__(self, config):
            jobs[0].stop()  # the stop comes once the session is made, before Start()

        def IsStarted(self):
            return False

    monkeypatch.setattr(pyluxcore, "RenderConfig", Config)
    monkeypatch.setattr(pyluxcore, "RenderSession", Session)
    jobs.append(RenderJob(RenderRequest(package(tmp_path / "job"), device="gpu"), Events(), CONFIG, GPU_4096, None))
    try:
        began = time.monotonic()
        result = jobs[0].run()
        assert time.monotonic() - began < NO_WAIT_S
    finally:
        release.set()
    assert result["type"] == "done" and result["stopped"] is True, result
    assert result["vramPeakMB"] is None


# ---- P3-3 Task 6 fix round 1: the copy released after its reads, a preview's out of memory dropped, `finishing` prompt
# at the halt, the worker's late error logged and joined, R25 ----


def test_a_released_film_copy_holds_nothing_and_reads_nothing():
    """FilmCopy.release() lets go of every output (nbytes 0); a read after it is an error that says so; twice is
    harmless."""
    kind = pyluxcore.FilmOutputType.RGB
    copy = engine.FilmCopy(2, 1, {(kind, 0): np.ones((1, 2, 3), dtype=np.float32)})
    assert copy.nbytes == 24
    copy.release()
    assert copy.nbytes == 0
    with pytest.raises(KeyError, match="released"):
        copy.GetOutputFloat(kind, np.empty((1, 2, 3), dtype=np.float32))
    copy.release()


def test_the_film_copy_is_released_after_its_last_read(tmp_path, probe, monkeypatch):
    """Review IMPORTANT 1: a FilmCopy's outputs (about 4.9 GB for a preview at 33.9 MP with every layer) are let go once
    its image's readers have read them, before the meter, the tone and the PNG: when an image is toned (the preview on
    the worker, then the stopped image after the close) no copy made so far holds a byte."""
    copies, held_at_tone, jobs = [], [], []
    real_of, real_display = engine.FilmCopy.of, tone.display

    def of(film, reads, should_stop=None):
        copy = real_of(film, reads, should_stop)
        if copy is not None:
            copies.append((copy, copy.nbytes))
        return copy

    def display(*args, **kwargs):
        held_at_tone.append(sum(copy.nbytes for copy, _ in copies))
        return real_display(*args, **kwargs)

    def emit(event):
        if event["type"] == "frame":
            jobs[0].stop()

    monkeypatch.setattr(engine.FilmCopy, "of", of)
    monkeypatch.setattr(tone, "display", display)
    folder = tmp_path / "job"
    jobs.append(RenderJob(RenderRequest(package(folder, LONG_RENDER), device="cpu"), emit, CONFIG, probe))
    done = jobs[0].run()
    assert done["type"] == "done" and done["stopped"] is True, done
    assert len(copies) == 2 and all(made > 0 for _, made in copies)  # the preview's, then the stopped write's
    assert held_at_tone == [0, 0]


@pytest.mark.parametrize("where", ["copy", "worker"])
def test_a_preview_the_host_has_no_memory_for_is_dropped_and_the_job_goes_on(tmp_path, probe, monkeypatch, where):
    """Review IMPORTANT 1: a MemoryError while a preview is made, in the loop's copy of the film or on the preview worker
    (here in its tone), drops that preview, not the job, which rendered fine: one line in renderer.log, written past the
    log's out-of-memory detector (which is for LuxCore's reports: this message holds CUDA's code, and the job is not
    ended `out-of-memory`), and the next preview, tried TH-04 later, sends the first frame. The job renders on, here
    until a stop."""
    jobs, failed, frames = [], [], []
    message = "CUDA_ERROR_OUT_OF_MEMORY (stand-in)"
    if where == "copy":
        real_of = engine.FilmCopy.of

        def of(film, reads, should_stop=None):
            if not failed:  # the first preview's copy, on the render loop
                failed.append(time.monotonic())
                raise MemoryError(message)
            return real_of(film, reads, should_stop)

        monkeypatch.setattr(engine.FilmCopy, "of", of)
    else:
        real_display = tone.display

        def display(*args, **kwargs):
            if threading.current_thread().name == "preview" and not failed:
                failed.append(time.monotonic())
                raise MemoryError(message)
            return real_display(*args, **kwargs)

        monkeypatch.setattr(tone, "display", display)

    def emit(event):
        if event["type"] == "frame":
            frames.append(time.monotonic())
            jobs[0].stop()

    folder = tmp_path / "job"
    jobs.append(RenderJob(RenderRequest(package(folder, LONG_RENDER), device="cpu", denoise=False), emit, CONFIG,
                          probe))
    done = jobs[0].run()
    assert done["type"] == "done" and done["stopped"] is True, done
    assert len(failed) == 1 and len(frames) == 1
    assert frames[0] - failed[0] >= TH04
    dropped = [line for line in log_lines(folder) if line.startswith("preview dropped:")]
    assert len(dropped) == 1 and "MemoryError" in dropped[0] and message in dropped[0], dropped


def test_a_preview_error_after_rendering_ended_is_logged(tmp_path, probe, monkeypatch):
    """Review MINOR 1: a preview worker's error that comes once the render loop has ended (here with the stop: the loop,
    seeing the stop, never raises it) is written to renderer.log when the job joins the worker, not lost. The job ends
    as the stop ends it."""
    jobs, calls = [], []
    real = engine.read_light_layers

    def light_layers(film, *args, **kwargs):
        calls.append(None)
        if len(calls) == 1:  # the first preview's, on the worker
            jobs[0].stop()
            raise RuntimeError("stand-in preview failure")
        return real(film, *args, **kwargs)

    monkeypatch.setattr(engine, "read_light_layers", light_layers)
    folder = tmp_path / "job"
    jobs.append(RenderJob(RenderRequest(package(folder, LONG_RENDER), device="cpu", denoise=False), Events(), CONFIG,
                          probe))
    done = jobs[0].run()
    assert done["type"] == "done" and done["stopped"] is True, done
    lines = [line for line in log_lines(folder) if "stand-in preview failure" in line]
    assert lines == ["preview failed after rendering ended: RuntimeError: stand-in preview failure"], lines


def test_the_preview_worker_is_joined_when_closing_the_session_fails(tmp_path, probe, monkeypatch):
    """Review MINOR 2: the job waits for its preview worker even when closing the session raises, so no preview work
    outlives the job. Here the worker is held up for a second in its first preview, whose read sends the stop, and every
    close raises: the job ends `error`, with its worker ended."""
    jobs, calls = [], []
    real_layers, real_close = engine.read_light_layers, engine._Lux.close

    def light_layers(film, *args, **kwargs):
        calls.append(None)
        if len(calls) == 1:  # the first preview's, on the worker
            jobs[0].stop()
            time.sleep(1.0)
        return real_layers(film, *args, **kwargs)

    def close(lux):
        real_close(lux)
        raise RuntimeError("stand-in close failure")

    monkeypatch.setattr(engine, "read_light_layers", light_layers)
    monkeypatch.setattr(engine._Lux, "close", close)
    jobs.append(RenderJob(RenderRequest(package(tmp_path / "job", LONG_RENDER), device="cpu"), Events(), CONFIG, probe))
    result = jobs[0].run()
    assert result["type"] == "error" and "stand-in close failure" in result["message"], result
    assert not jobs[0]._preview_thread.is_alive()


class StandInFilm:
    """A film as pyluxcore.Film answers the job: every float output 0.5, every UINT output 0 (no glass material id);
    SaveOutput writes an empty file."""

    def __init__(self, width, height):
        self.width, self.height = width, height

    def GetWidth(self):
        return self.width

    def GetHeight(self):
        return self.height

    def GetOutputFloat(self, kind, array, index=0, execute=True):
        array[...] = 0.5

    def GetOutputUInt(self, kind, array, index=0):
        array[...] = 0

    def SaveOutput(self, path, kind, properties):
        Path(path).write_bytes(b"")


def stand_in_luxcore(monkeypatch, path, answer, start=lambda: None, cached=True):
    """LuxCore's config and session for the package at `path` are stand-ins, so the job runs on any machine: the
    session's n-th poll answers `answer(n)`, (samples, halted), Start() calls `start`, and its film is a StandInFilm of
    the package's size; the config says its GPU kernels are cached when `cached`."""
    image = json.loads(path.read_text(encoding="utf-8"))["image"]

    class Config:
        def __init__(self, settings, scene):
            pass

        def HasCachedKernels(self):
            return cached

    class Session:
        def __init__(self, config):
            self.started, self.polls, self.samples, self.done = False, 0, 0, False

        def Start(self):
            self.started = True
            start()

        def IsStarted(self):
            return self.started

        def Stop(self):
            pass

        def UpdateStats(self):
            self.polls += 1
            self.samples, self.done = answer(self.polls)

        def GetStats(self):
            stats = pyluxcore.Properties()
            stats.Set(pyluxcore.Property("stats.renderengine.pass", self.samples))
            return stats

        def HasDone(self):
            return self.done

        def GetFilm(self):
            return StandInFilm(image["width"], image["height"])

    monkeypatch.setattr(pyluxcore, "RenderConfig", Config)
    monkeypatch.setattr(pyluxcore, "RenderSession", Session)


def test_R25_a_stop_after_preparing_gpu_before_the_first_pass_sends_stopping(tmp_path, monkeypatch, fake_gpu):
    """Ruling R25: a GPU job that compiled its kernels (`preparing-gpu`; the stop comes during Start(), the compile) and
    is stopped before its first pass finished sends `stopping`, never `rendering`: its session had started, so it is
    halted and written as any stopped job. It ends `done`, stopped, with 0 samples and no first sample."""
    fake_gpu(used=500, free=3000)
    jobs, events = [], Events()
    path = package(tmp_path / "job")
    stand_in_luxcore(monkeypatch, path, lambda poll: (0, False), start=lambda: jobs[0].stop(), cached=False)
    jobs.append(RenderJob(RenderRequest(path, device="gpu"), events, CONFIG, GPU_4096, None))
    result = jobs[0].run()
    assert result["type"] == "done" and result["stopped"] is True, result
    assert events.phases()[-2:] == ["preparing-gpu", "stopping"] and "rendering" not in events.phases()
    assert result["samples"] == 0 and result["times"]["firstSample_s"] is None
    assert not events.of("frame")


@pytest.mark.parametrize("recorded", ["551.86", None])
def test_AC_04_3_a_job_says_preparing_gpu_when_the_driver_changed(tmp_path, monkeypatch, fake_gpu, recorded):
    """BL-234: LuxCore says the kernels are cached, but the record names another driver (or there is none), so NVIDIA's
    caches may be empty. The record then names this driver once the job's first sample is in, not before."""
    fake_gpu(used=500, free=3000)
    record = driver_record.path()
    record.unlink()
    if recorded:
        driver_record.write(record, recorded)
    path, events, seen = package(tmp_path / "job"), Events(), []

    def answer(poll):
        seen.append(driver_record.read(record))
        return (0, False) if poll == 1 else (poll, poll == 3)

    stand_in_luxcore(monkeypatch, path, answer)
    result = RenderJob(RenderRequest(path, device="gpu"), events, CONFIG, GPU_4096, None).run()
    assert result["type"] == "done", result
    assert events.phases()[:3] == ["loading", "preparing-gpu", "rendering"]
    assert seen[:3] == [recorded, recorded, GPU_4096.driver]  # polls: no sample, the first sample, the halt


def test_a_record_that_cannot_be_written_is_logged_and_the_job_goes_on(tmp_path, monkeypatch, fake_gpu):
    fake_gpu(used=500, free=3000)

    def write(path, driver):
        raise PermissionError("denied")

    monkeypatch.setattr(driver_record, "write", write)
    path = package(tmp_path / "job")
    stand_in_luxcore(monkeypatch, path, lambda poll: (poll, poll == 2))
    result = RenderJob(RenderRequest(path, device="gpu"), Events(), CONFIG, GPU_4096, None).run()
    assert result["type"] == "done", result
    assert "driver record not written: PermissionError: denied" in (path.parent / "renderer.log").read_text("utf-8")


def test_R34_a_stopped_job_halts_without_polling_first(tmp_path, probe, monkeypatch):
    """Ruling R34 (P3-3 final review): once the render loop has seen the stop, the job calls Stop() with no poll before
    it (a poll, UpdateStats, took 0.59 to 0.72 s at 27 to 34 MP: D4's stop -> Stop() marks), so `stopping` waits for
    the step in progress and Stop() only. Its `samples` are the loop's last poll's: LuxCore's stats after Stop() are
    those of the last poll too."""
    jobs, events, calls = [], Events(), []

    def answer(poll):
        calls.append("poll")
        if poll == 3:
            jobs[0].stop()
        return poll, False

    path = package(tmp_path / "job")
    stand_in_luxcore(monkeypatch, path, answer)
    session_class = pyluxcore.RenderSession

    def stop(self):
        calls.append("Stop")

    monkeypatch.setattr(session_class, "Stop", stop)
    jobs.append(RenderJob(RenderRequest(path, device="cpu", denoise=False), events, CONFIG, probe))
    done = jobs[0].run()
    assert done["type"] == "done" and done["stopped"] is True, done
    assert calls[:4] == ["poll", "poll", "poll", "Stop"], calls
    assert done["samples"] == 3
    assert events.phases()[-1] == "stopping"


def slow_previews(monkeypatch, seconds):
    """Every preview takes `seconds` more, before its own work, as a large image's do (D4: about 11 s at 12.6 MP)."""
    real = RenderJob._write_preview

    def write_preview(self, *args, **kwargs):
        time.sleep(seconds)
        return real(self, *args, **kwargs)

    monkeypatch.setattr(RenderJob, "_write_preview", write_preview)


def test_BL_028_no_new_preview_at_the_halt_once_a_frame_went_out(tmp_path, probe, monkeypatch):
    """Review MINOR 5, BL-028: at the halt a job that has sent a frame starts no new preview, so `finishing` follows the
    halt at once, not after a whole preview. Each preview here takes TH-04, so one is due at every poll once the first is
    out, and the session halts at the first poll after the first preview's worker ended."""
    jobs, events, halted_at = [], Events(), []

    def answer(poll):
        if events.of("frame") and not jobs[0]._previewing():
            halted_at.append(time.monotonic())
            return 1, True
        return 1, False

    path = package(tmp_path / "job")
    stand_in_luxcore(monkeypatch, path, answer)
    slow_previews(monkeypatch, TH04)
    jobs.append(RenderJob(RenderRequest(path, device="cpu", denoise=False), events, CONFIG, probe))
    done = jobs[0].run()
    assert done["type"] == "done" and done["stopped"] is False, done
    assert statuses_and_frames(events)[-3:] == ["rendering", "frame", "finishing"]
    assert len(events.of("frame")) == 1
    finishing_at = next(at for at, event in events.timed if event.get("phase") == "finishing")
    assert finishing_at - halted_at[0] < TH04  # no preview, which takes TH-04, between the halt and `finishing`


def test_BL_028_a_job_with_no_frame_yet_makes_one_at_the_halt(tmp_path, probe, monkeypatch):
    """Review MINOR 5, BL-028: a job whose first samples come with its halt (no frame sent yet) still makes its one
    preview and sends its frame before `finishing`, as before."""
    events = Events()
    path = package(tmp_path / "job")
    stand_in_luxcore(monkeypatch, path, lambda poll: (1, True))
    done = RenderJob(RenderRequest(path, device="cpu", denoise=False), events, CONFIG, probe).run()
    assert done["type"] == "done" and done["stopped"] is False, done
    assert statuses_and_frames(events)[-3:] == ["rendering", "frame", "finishing"]
    assert len(events.of("frame")) == 1



# ---- P3-3 Task 6 fix, ruling R38: the loop and the preview worker share the GIL ----


def test_R38_AC_06_1_the_loop_does_not_poll_while_a_preview_is_made(tmp_path, probe, monkeypatch):
    """R38: pyluxcore holds the GIL through every call, and a poll (UpdateStats, which merges the film) is one; polled
    every _POLL_S while the worker made a preview, it held the worker up (6 polls a preview at 1024 x 768, 0.18 s: the
    frames came 0.94 to 1.13 s apart, over TH-04; at 23.5 MP 149 polls of 0.7 to 1.0 s, 128 of a first preview's 147 s).
    So the loop does not poll while a preview is being made: every poll finds no preview worker running."""
    jobs, events, previewing = [], Events(), []

    def answer(poll):
        previewing.append(jobs[0]._previewing())
        return 1, len(events.of("frame")) >= 3

    path = package(tmp_path / "job")
    stand_in_luxcore(monkeypatch, path, answer)
    slow_previews(monkeypatch, 0.4)
    jobs.append(RenderJob(RenderRequest(path, device="cpu", denoise=False), events, CONFIG, probe))
    done = jobs[0].run()
    assert done["type"] == "done" and done["stopped"] is False, done
    assert len(events.of("frame")) == 3
    assert previewing and not any(previewing), previewing


def test_R38_a_stop_while_a_preview_is_made_is_seen_at_once(tmp_path, probe, monkeypatch):
    """R38: with no poll while a preview is made, the loop still waits on the stop itself, so a stop during a slow
    preview (here 3 s, as a large image's) sends `stopping` within _POLL_S and a little, not at the preview's end."""
    jobs, events, stopped_at = [], Events(), []
    real = engine.read_light_layers
    calls = []

    def light_layers(film, *args, **kwargs):  # on the worker, after the slow part of the second preview has begun
        calls.append(None)
        if len(calls) == 2:
            stopped_at.append(time.monotonic())
            jobs[0].stop()
        return real(film, *args, **kwargs)

    path = package(tmp_path / "job")
    stand_in_luxcore(monkeypatch, path, lambda poll: (1, False))
    monkeypatch.setattr(engine, "read_light_layers", light_layers)
    real_write = RenderJob._write_preview

    def write_preview(self, *args, **kwargs):
        exposure = real_write(self, *args, **kwargs)
        if len(calls) >= 2:
            time.sleep(3.0)  # the rest of the second preview: the loop must not wait for it
        return exposure

    monkeypatch.setattr(RenderJob, "_write_preview", write_preview)
    jobs.append(RenderJob(RenderRequest(path, device="cpu", denoise=False), events, CONFIG, probe))
    done = jobs[0].run()
    assert done["type"] == "done" and done["stopped"] is True, done
    stopping_at = next(at for at, event in events.timed if event.get("phase") == "stopping")
    assert stopping_at - stopped_at[0] < engine._POLL_S + 0.5


def test_R38_a_stop_logs_where_its_time_went(tmp_path, probe, monkeypatch):
    """R38: a stop that ends rendering writes one `stop:` line to renderer.log, in the job's clock: when the renderer saw
    the stop and what the loop was doing then (a poll here, which the stop waits for), how long Stop() took and when
    `stopping` went out; then a second line with the stopped write's steps. A user's support file shows a slow stop."""
    jobs = []

    def answer(poll):
        if poll == 3:
            jobs[0].stop()
        return 1, False

    path = package(tmp_path / "job")
    stand_in_luxcore(monkeypatch, path, answer)

    def stop(self):
        time.sleep(0.3)

    monkeypatch.setattr(pyluxcore.RenderSession, "Stop", stop)
    jobs.append(RenderJob(RenderRequest(path, device="cpu", denoise=False), Events(), CONFIG, probe))
    done = jobs[0].run()
    assert done["type"] == "done" and done["stopped"] is True, done
    lines = [line for line in log_lines(path.parent) if line.startswith("stop:")]
    assert len(lines) == 2, lines
    seen = re.fullmatch(r"stop: seen at (\d+\.\d{3}) s, during a LuxCore poll begun at (\d+\.\d{3}) s; Stop\(\) "
                        r"(\d+\.\d{3}) s; stopping sent at (\d+\.\d{3}) s, (\d+\.\d{3}) s after the stop was seen",
                        lines[0])
    assert seen, lines[0]
    at, begun, stop_s, stopping, after = map(float, seen.groups())
    assert begun <= at <= stopping and stop_s >= 0.3 and after >= stop_s
    assert re.fullmatch(r"stop: copy and final\.exr \d+\.\d{3} s, session closed \d+\.\d{3} s, images "
                        r"\d+\.\d{3} s", lines[1]), lines[1]


def test_R38_a_halt_logs_its_stop_time(tmp_path, probe, monkeypatch):
    """R38: a job that reaches its halt writes one `halt:` line to renderer.log, when the loop saw the halt and how long
    Stop() took, in the job's clock, and no `stop:` line."""
    path = package(tmp_path / "job")
    stand_in_luxcore(monkeypatch, path, lambda poll: (1, poll >= 2))
    done = RenderJob(RenderRequest(path, device="cpu", denoise=False), Events(), CONFIG, probe).run()
    assert done["type"] == "done" and done["stopped"] is False, done
    lines = [line for line in log_lines(path.parent) if line.startswith("halt:")]
    assert len(lines) == 1 and re.fullmatch(r"halt: seen at \d+\.\d{3} s; Stop\(\) \d+\.\d{3} s", lines[0]), lines
    assert not [line for line in log_lines(path.parent) if line.startswith("stop:")]


def test_R38_the_first_frame_a_late_frame_and_the_previews_are_logged(tmp_path, probe, monkeypatch):
    """R38: renderer.log gets a `preview` line for the first frame and for every frame that came more than TH-04 after
    the one before it (here every preview takes TH-04 more), with where its time went, and a `previews:` line when
    rendering ends: frames, gaps, the time to make one, and the polls. Frames within TH-04 get no line of their own, so a
    long render's log stays small."""
    events = Events()
    path = package(tmp_path / "job")
    stand_in_luxcore(monkeypatch, path, lambda poll: (1, len(events.of("frame")) >= 3))
    slow_previews(monkeypatch, TH04)
    done = RenderJob(RenderRequest(path, device="cpu", denoise=False), events, CONFIG, probe).run()
    assert done["type"] == "done" and done["stopped"] is False, done
    lines = log_lines(path.parent)
    frames = [line for line in lines if line.startswith("preview ")]
    assert [line.split(":")[0] for line in frames] == ["preview 1", "preview 2", "preview 3"], frames
    shape = (r"preview \d+: poll at \d+\.\d{3} s \(\d+\.\d{3} s\), copy \d+\.\d{3} s \(\d+ outputs\), made in "
             r"\d+\.\d{3} s \(([a-z]+ \d+\.\d{3}(, )?)+\), sent at \d+\.\d{3} s(, \d+\.\d{3} s after frame \d+)?")
    assert all(re.fullmatch(shape, line) for line in frames), frames
    assert "after frame" not in frames[0] and "after frame 1" in frames[1]
    summary = [line for line in lines if line.startswith("previews:")]
    assert len(summary) == 1 and re.fullmatch(
        r"previews: 3 frames, gaps \d+\.\d{3} to \d+\.\d{3} s \(largest after frame \d+\), made in \d+\.\d{3} to "
        r"\d+\.\d{3} s; \d+ polls, \d+\.\d{3} s on average, longest \d+\.\d{3} s", summary[0]), summary


def test_R38_frames_within_th04_get_no_line_of_their_own(tmp_path, probe, monkeypatch):
    """R38: only the first frame and a frame more than TH-04 after the one before it get a `preview N:` line. Judged
    against the job's own gaps, not a clock of the test's: the frames here come just under TH-04 apart, and one that comes
    later on a busy machine must have its line. So the lines are exactly frame 1's and the late frames', and when the
    `previews:` line's largest gap is within TH-04 there is no other."""
    events = Events()
    path = package(tmp_path / "job")
    stand_in_luxcore(monkeypatch, path, lambda poll: (1, len(events.of("frame")) >= 3))
    done = RenderJob(RenderRequest(path, device="cpu", denoise=False), events, CONFIG, probe).run()
    assert done["type"] == "done", done
    lines = log_lines(path.parent)
    frames = [line for line in lines if line.startswith("preview ")]
    summary = [line for line in lines if line.startswith("previews:")]
    gaps = re.fullmatch(r"previews: (\d+) frames, gaps \d+\.\d{3} to (\d+\.\d{3}) s \(largest after frame (\d+)\), .*",
                        summary[0] if len(summary) == 1 else "")
    assert gaps, summary
    count, largest, after = int(gaps[1]), float(gaps[2]), int(gaps[3])
    assert count >= 3 and frames and frames[0].startswith("preview 1:"), frames
    late = {int(line.split(":")[0].split()[1]): float(re.search(r", (\d+\.\d{3}) s after frame \d+$", line)[1])
            for line in frames[1:]}
    assert all(gap > TH04 for gap in late.values()), frames
    assert (after + 1 in late) == (largest > TH04), (largest, frames)


def test_R38_a_stop_between_luxcore_calls_is_not_put_on_the_last_call(tmp_path, probe, monkeypatch):
    """R38 (fix round 1, M5): once a LuxCore call has returned, the loop's step is its own again, so a stop taken after
    a poll, while the loop decides to start a preview, is logged as during the render loop's own steps, not during the
    poll that had ended."""
    jobs = []
    real = engine._progress

    def progress(*args):  # in the loop, after the poll, as a preview starts
        jobs[0].stop()
        return real(*args)

    path = package(tmp_path / "job")
    stand_in_luxcore(monkeypatch, path, lambda poll: (1, False))
    monkeypatch.setattr(engine, "_progress", progress)
    jobs.append(RenderJob(RenderRequest(path, device="cpu", denoise=False), Events(), CONFIG, probe))
    done = jobs[0].run()
    assert done["type"] == "done" and done["stopped"] is True, done
    lines = [line for line in log_lines(path.parent) if line.startswith("stop: seen")]
    assert len(lines) == 1 and "during the render loop's own steps begun at" in lines[0], lines


def test_R38_a_timing_line_that_cannot_be_made_never_ends_the_job(tmp_path, probe, monkeypatch):
    """R38 (fix round 1, M4): the timing lines are written under a guard, past the out-of-memory detector: a `preview`,
    `previews:` or `stop:` line that fails is left out, and the job still ends as it would have, here stopped, with its
    frames, `stopping` and images."""
    jobs, events = [], Events()

    def answer(poll):
        if len(events.of("frame")) >= 2:
            jobs[0].stop()
        return 1, False

    def broken(*args, **kwargs):
        raise OSError(errno.ENOSPC, "No space left on device")

    path = package(tmp_path / "job")
    stand_in_luxcore(monkeypatch, path, answer)
    monkeypatch.setattr(RenderJob, "_preview_line", broken)
    monkeypatch.setattr(RenderJob, "_stop_line", broken)
    monkeypatch.setattr(engine, "_previews_line", broken)
    jobs.append(RenderJob(RenderRequest(path, device="cpu", denoise=False), events, CONFIG, probe))
    done = jobs[0].run()
    assert done["type"] == "done" and done["stopped"] is True, done
    assert len(events.of("frame")) >= 2 and "stopping" in [event.get("phase") for event in events.of("status")]
    lines = log_lines(path.parent)
    assert not [line for line in lines if line.startswith(("preview", "stop: seen"))], lines
    assert [line for line in lines if line.startswith("stop: copy")], lines


# ---- P3-3 Task 7: GPU and host out of memory told apart (BL-051) ----

CUDA_OUT_OF_MEMORY = "CUDA driver API error CUDA_ERROR_OUT_OF_MEMORY (code: 2, file:x.cpp, line: 1): out of memory"


@pytest.mark.parametrize("failure, kind, default", [
    (MemoryError(), "host", "internal"),
    (OSError(errno.ENOMEM, "Cannot allocate memory"), "host", "internal"),
    (RuntimeError("std::bad_alloc"), "host", "internal"),
    (RuntimeError("Optix error (code: OPTIX_ERROR_HOST_OUT_OF_MEMORY)"), "host", "internal"),
    (RuntimeError(CUDA_OUT_OF_MEMORY), "gpu", "internal"),
    (RuntimeError("clEnqueueNDRangeKernel: CL_MEM_OBJECT_ALLOCATION_FAILURE"), "gpu", "internal"),
    (RuntimeError("clFinish: CL_OUT_OF_RESOURCES"), "gpu", "internal"),
    (RuntimeError("cannot open C:/out of memory/wall.png"), None, "bad-scene"),
    (RuntimeError("cannot open C:/out_of_memory/wall.png"), None, "bad-scene"),
    (OSError(28, "No space left on device"), None, "internal"),
])
def test_BL_051_out_of_memory_is_told_apart(failure, kind, default):
    assert out_of_memory_kind(failure) == kind
    assert error_code(failure, default) == ("out-of-memory" if kind else default)


@pytest.mark.parametrize("failure, code, memory", [
    (MemoryError(), "out-of-memory", "host"),
    (OSError(errno.ENOMEM, "Cannot allocate memory"), "out-of-memory", "host"),
    (RuntimeError(CUDA_OUT_OF_MEMORY), "out-of-memory", "gpu"),
    (RuntimeError("cannot open C:/out of memory/wall.png"), "bad-scene", None),
    (OSError(28, "No space left on device"), "internal", None),
])
def test_BL_051_an_out_of_memory_build_says_whose_memory(tmp_path, probe, monkeypatch, failure, code, memory):
    def build_scene(*args, **kwargs):
        raise failure

    monkeypatch.setattr(engine, "build_scene", build_scene)
    result, _, _ = render(package(tmp_path / "job"), probe, device="cpu")
    assert (result["type"], result["code"], result.get("memory")) == ("error", code, memory), result
    assert ("memory" in result) == (memory is not None)


@pytest.mark.parametrize("where", ["scene_fingerprint", "parse_glb", "read_package"])
def test_BL_051_a_memory_error_at_any_step_of_the_load_is_the_hosts(tmp_path, probe, monkeypatch, where):
    """While the package is read, fingerprinted or parsed: `out-of-memory` with `memory` "host", not `bad-scene`."""
    path = package(tmp_path / "job")

    def fail(*args, **kwargs):
        raise MemoryError()

    if where == "read_package":
        monkeypatch.setattr(Path, "read_bytes", fail)
    else:
        monkeypatch.setattr(engine if where == "scene_fingerprint" else contract, where, fail)
    result, _, _ = render(path, probe, device="cpu")
    assert (result["type"], result["code"], result.get("memory")) == ("error", "out-of-memory", "host"), result


@pytest.mark.parametrize("method", ["read_text", "read_bytes"])
def test_BL_051_enomem_while_the_package_is_read_is_the_hosts(tmp_path, probe, monkeypatch, method):
    """The JSON's read and the `.glb`'s: `ENOMEM` is the host's memory, not `bad-scene`."""
    path = package(tmp_path / "job")
    real = getattr(Path, method)

    def fail(self, *args, **kwargs):
        if self.suffix == (".json" if method == "read_text" else ".glb") and self.parent == path.parent:
            raise OSError(errno.ENOMEM, "Cannot allocate memory")
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Path, method, fail)
    result, _, _ = render(path, probe, device="cpu")
    assert (result["type"], result["code"], result.get("memory")) == ("error", "out-of-memory", "host"), result


@pytest.mark.parametrize("module, name, fixture", [
    (materials, "texel_peak", {"texture": b"png"}),  # inside decode_image: a texture's full decode
    (scene_loader.lamps, "plan_lamps", {}),  # lamp planning, which otherwise costs the lamps their glow with a note
    (vram_check, "texel_bytes", {"texture": b"png"}),  # the memory check's header read, which would mis-count
])
def test_BL_051_a_memory_error_inside_the_load_is_not_swallowed(tmp_path, probe, monkeypatch, module, name, fixture):
    def fail(*args, **kwargs):
        raise MemoryError()

    monkeypatch.setattr(module, name, fail)
    result, _, _ = render(package(tmp_path / "job", **fixture), probe, device="cpu", denoise=False)
    assert (result["type"], result.get("code"), result.get("memory")) == ("error", "out-of-memory", "host"), result


@pytest.mark.parametrize("decode", [
    lambda data, path: materials.decode_image(data),
    lambda data, path: scene_loader._image_suffix(data),  # the sky picture's
    lambda data, path: materials._peak_of_file(path),
], ids=["decode_image", "_image_suffix", "_peak_of_file"])
def test_BL_051_a_decoder_lets_a_memory_error_through(tmp_path, monkeypatch, decode):
    path = tmp_path / "picture.png"
    Image.new("RGB", (4, 4)).save(path)

    def load(self):
        raise MemoryError()

    monkeypatch.setattr(ImageFile.ImageFile, "load", load)
    with pytest.raises(MemoryError):
        decode(path.read_bytes(), path)


def log_while_rendering(monkeypatch, line):
    """LuxCore reports `line` as the render starts, as its render threads do."""
    class Logging(pyluxcore.RenderSession):
        def Start(self):
            super().Start()
            devices.luxcore_log(line)

    monkeypatch.setattr(pyluxcore, "RenderSession", Logging)


@pytest.mark.parametrize("line, memory", [
    ("[LuxRays][1.0] CUDA_ERROR_OUT_OF_MEMORY while rendering", "gpu"),
    ("[LuxRays][1.0] RenderThread error: std::bad_alloc", "host"),
])
def test_BL_051_a_log_line_ends_the_job_out_of_memory(tmp_path, probe, monkeypatch, line, memory):
    log_while_rendering(monkeypatch, line)
    result, _, _ = render(package(tmp_path / "job", LONG_RENDER), probe, stop_after_s=30, device="cpu",
                          denoise=False)
    assert (result["type"], result.get("code"), result.get("memory")) == ("error", "out-of-memory", memory), result
    assert result["message"] == line


def test_BL_051_a_log_line_with_a_path_that_says_out_of_memory_is_no_report(tmp_path, probe, monkeypatch):
    log_while_rendering(monkeypatch, "[SDL][1.0] Reading texture: C:/out of memory/wall.png")
    done, _, _ = render(package(tmp_path / "job"), probe, device="cpu", denoise=False)
    assert done["type"] == "done" and done["stopped"] is False, done
