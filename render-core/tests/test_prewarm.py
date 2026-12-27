# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The `prewarm` command (sunroom_render.prewarm, P3-4 §5.5, AC-04-3, BL-033)."""
import json
import os
import subprocess
import sys

import pyluxcore
import pytest

from sunroom_render import devices, driver_record, kernel_cache, prewarm
from sunroom_render.devices import DeviceInfo, Probe


def no_gpu_probe(notes=()):
    return Probe("2.10.1", [], False, list(notes))


def gpu_probe(name):
    return Probe("2.10.1", [DeviceInfo(name, devices.CUDA_GPU, 8192, None)], True, [])


def driver_probe():
    return Probe("2.10.1", [DeviceInfo("RTX", devices.CUDA_GPU, 8192, "560.94")], True, [])


def never(*args):
    raise AssertionError("not to be called")


def test_without_a_gpu_it_says_so_and_exits_0():
    lines = []
    assert prewarm.run(lines.append, probe=lambda: no_gpu_probe(notes=["no CUDA device"])) == 0
    assert lines == [{"type": "prewarm", "phase": "checking"},
                     {"type": "prewarmed", "gpu": False, "notes": ["no CUDA device"]}]


def test_cached_kernels_mean_warm_and_nothing_compiled():
    lines = []
    code = prewarm.run(lines.append, probe=lambda: gpu_probe("RTX"), has_cached=lambda: True, fill=never,
                       clock=iter([10.0, 10.44]).__next__)
    assert code == 0
    assert lines == [{"type": "prewarm", "phase": "checking"},
                     {"type": "prewarmed", "gpu": True, "cold": False, "seconds": 0.4, "device": "RTX",
                      "luxcore": "2.10.1", "kernelCache": kernel_cache.current().folder, "forced": False}]


def test_AC_04_3_a_cold_cache_compiles_and_reports_cold_with_its_time():
    lines, steps = [], iter([False, True])
    code = prewarm.run(lines.append, probe=lambda: gpu_probe("RTX"), has_cached=lambda: next(steps),
                       fill=lambda on_step: (on_step(1, 2), on_step(2, 2)), clock=iter([10.0, 128.2]).__next__)
    assert code == 0
    assert [(l["type"], l.get("phase"), l.get("step")) for l in lines] == [
        ("prewarm", "checking", None), ("prewarm", "compiling", None),
        ("prewarm", "compiling", 1), ("prewarm", "compiling", 2), ("prewarmed", None, None)]
    assert [l.get("count") for l in lines] == [None, None, 2, 2, None]
    assert lines[-1]["cold"] is True and lines[-1]["seconds"] == 118.2 and lines[-1]["device"] == "RTX"


def test_a_fill_that_raises_is_prewarm_failed_and_exits_1():
    lines = []

    def fill(on_step):
        raise RuntimeError("CUDA_ERROR_NO_DEVICE")

    assert prewarm.run(lines.append, probe=lambda: gpu_probe("RTX"), has_cached=lambda: False, fill=fill) == 1
    assert lines[-1] == {"type": "error", "code": "prewarm-failed",
                         "message": "RuntimeError: CUDA_ERROR_NO_DEVICE"}


def test_AC_04_3_a_missing_record_forces_the_fill_even_when_cached():
    lines, filled = [], []
    assert prewarm.run(lines.append, probe=driver_probe, has_cached=lambda: True, fill=filled.append) == 0
    assert len(filled) == 1
    assert [l.get("phase") for l in lines] == ["checking", "compiling", None]
    assert lines[-1]["forced"] is True and lines[-1]["cold"] is False
    assert driver_record.read(driver_record.path()) == "560.94"


def test_a_matching_record_skips_the_fill():
    driver_record.write(driver_record.path(), "560.94")
    lines = []
    assert prewarm.run(lines.append, probe=driver_probe, has_cached=lambda: True, fill=never) == 0
    assert lines[-1]["forced"] is False and lines[-1]["cold"] is False


def test_a_cold_fill_is_not_forced_and_writes_the_record():
    lines, cached = [], iter([False, True])
    assert prewarm.run(lines.append, probe=driver_probe, has_cached=lambda: next(cached), fill=lambda step: None) == 0
    assert lines[-1]["cold"] is True and lines[-1]["forced"] is False
    assert driver_record.read(driver_record.path()) == "560.94"


def test_the_record_is_written_only_after_the_fill():
    def fill(on_step):
        assert not driver_record.path().exists()
        raise RuntimeError("CUDA_ERROR_NO_DEVICE")

    assert prewarm.run([].append, probe=driver_probe, has_cached=lambda: True, fill=fill) == 1
    assert not driver_record.path().exists()


def test_a_record_that_cannot_be_written_does_not_fail_prewarm(monkeypatch, capsys):
    def write(path, driver):
        raise PermissionError("denied")

    monkeypatch.setattr(driver_record, "write", write)
    lines = []
    assert prewarm.run(lines.append, probe=driver_probe, has_cached=lambda: True, fill=lambda step: None) == 0
    assert lines[-1]["type"] == "prewarmed"
    assert "PermissionError: denied" in capsys.readouterr().err


def test_still_not_cached_after_the_fill_is_prewarm_failed():
    lines = []
    assert prewarm.run(lines.append, probe=lambda: gpu_probe("RTX"), has_cached=lambda: False,
                       fill=lambda on_step: None) == 1
    assert [l["type"] for l in lines] == ["prewarm", "prewarm", "error"]
    assert lines[-1]["code"] == "prewarm-failed" and "not cached" in lines[-1]["message"]


def test_prewarm_says_driver_too_old_not_prewarm_failed():
    lines = []

    def fill(on_step):
        raise RuntimeError("OPTIX_ERROR_UNSUPPORTED_ABI_VERSION")

    probe = Probe("2.10.1", [DeviceInfo("RTX", devices.CUDA_GPU, 8192, "560.94")], True, [])
    assert prewarm.run(lines.append, probe=lambda: probe, has_cached=lambda: False, fill=fill) == 1
    assert lines[-1] == {"type": "error", "code": "driver-too-old",
                         "message": "RuntimeError: OPTIX_ERROR_UNSUPPORTED_ABI_VERSION", "driver": "560.94"}


def test_the_driver_too_old_switch_fails_prewarm_even_with_cached_kernels(monkeypatch):
    monkeypatch.setenv("SUNROOM_TEST_DRIVER_TOO_OLD", "1")
    lines = []
    assert prewarm.run(lines.append, probe=lambda: gpu_probe("RTX"), has_cached=never, fill=never) == 1
    assert lines[-1]["code"] == "driver-too-old" and lines[-1]["driver"] is None


@pytest.mark.parametrize("logged, steps", [(["Step: 0/1"], []),
                                           (["Step: 0/3", "other", "[x] Step: 1/3", "Step: 2/3"],
                                            [(1, 3), (2, 3), (3, 3)])])
def test_the_fill_maps_luxcores_step_lines_and_takes_the_jobs_properties(monkeypatch, logged, steps):
    """Ruling R15: LuxCore's steps are 0-based, and one step alone says nothing. Ruling R16: the job's devices."""
    listed = [("CPU", "OPENCL_CPU"), ("RTX", devices.CUDA_GPU)]
    seen, got = {}, []

    def fill(props):
        seen.update({name: props.Get(name).GetString() for name in props.GetAllNames()})
        for line in logged:
            devices.luxcore_log(line)

    monkeypatch.setattr(pyluxcore, "GetOpenCLDeviceList", lambda: listed)
    monkeypatch.setattr(pyluxcore, "KernelCacheFill", fill)
    prewarm._fill(lambda step, count: got.append((step, count)))
    assert got == steps
    assert seen == {"kernelcachefill.renderengine.types": "PATHOCL", "opencl.devices.select": "01",
                    "opencl.cpu.use": "0", "opencl.gpu.use": "1"}


def command(env):
    run = subprocess.run([sys.executable, "-m", "sunroom_render", "prewarm"], capture_output=True, encoding="utf-8",
                         env=env, timeout=900, stdin=subprocess.DEVNULL)
    return run, [json.loads(line) for line in run.stdout.splitlines()]


def empty_caches(folder):
    """The environment with LuxCore's, CUDA's and OptiX's caches in `folder` (Linux: the first two follow HOME)."""
    return {**os.environ, "HOME": str(folder), "OPTIX_CACHE_PATH": str(folder / "optix"),
            "CUDA_CACHE_PATH": str(folder / "cuda")}


def test_the_command_prints_json_lines_only(tmp_path):
    run, lines = command({**empty_caches(tmp_path), "CUDA_VISIBLE_DEVICES": "-1"})  # no GPU: nothing compiled
    assert lines[0] == {"type": "prewarm", "phase": "checking"}
    assert lines[-1]["type"] in ("prewarmed", "error")
    assert run.returncode == (0 if lines[-1]["type"] == "prewarmed" else 1), run.stderr


@pytest.mark.gpu
def test_prewarm_on_the_gpu_ends_warm_when_run_twice(tmp_path):
    devices.init_luxcore()
    if devices.cuda_selection(pyluxcore.GetOpenCLDeviceList()) is None:
        pytest.skip("no CUDA GPU")
    for cold in (True, False):
        run, lines = command(empty_caches(tmp_path))
        assert run.returncode == 0, (lines, run.stderr)
        assert lines[-1]["type"] == "prewarmed" and lines[-1]["gpu"] is True and lines[-1]["cold"] is cold, lines
