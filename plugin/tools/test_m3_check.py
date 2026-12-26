# SPDX-License-Identifier: GPL-2.0-or-later
"""The verdicts of tools/m3_check.py on recorded measurements (P3-3 Task 13: AC-09-2, AC-22-2); no GPU, no Windows."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import m3_check  # noqa: E402

THRESHOLDS = {"TH-02": 3, "TH-04": 1, "TH-05": 2, "TH-06": 2}
CHECKS = {"vramReturnAfter_s": 3, "vramReturnToleranceMB": 100, "sceneLoadMax_s": 10,
          "reRenderFirstPreviewMax_s": 10, "stopTh05MaxPixels": 12582912}
OOM = "AC-09-2-out-of-memory"
FITS = "P33-AC-07-1-stop-fits"


def fits(size="5760x4320", stopping=2.6, bar=12.0, outcome="DONE (stopped)", same=True):
    """StopLargeWinTest's measurements of the stop at the largest size that fits."""
    return {"size": size, "stoppingBar_s": bar,
            "stop": {"stop_to_stopping_s": stopping, "outcome": outcome, "sameRendererProcess": same}}


def metrics(**oom):
    """Passing measurements of every M3 class; `oom` replaces keys of the out-of-memory test's."""
    hog = {"outOfMemoryOutcome": "fitted", "outcome": "DONE", "textureNeedMB": 9216, "deviceVramMB": 8191,
           "rendererMessage": None, "controllerMessage": "Some textures were shrunk", "nextRender": "DONE (gpu)",
           "texturesReducedCount": 40, "memory": None, "vramCheckOff": False}
    hog.update(oom)
    return {"AC-04-1-hello": {"warmHello_s": 1.0}, "AC-04-1-device-line": {"deviceLine_s": 1.0},
            "AC-06-1-frames": {"firstFrame_s": 3.0, "largestFrameGap_s": 0.9},
            "AC-07-1-stop": {"stopToFinished_s": 0.5, "vramAfterHelloMB": 1000, "vramPeakMB": 3000,
                             "vramAfterStopMB": 1010},
            "AC-09-1-crash": {"crashDetection_s": 0.2}, "AC-09-1-controller": {"crashShown_s": 0.3}, OOM: hog,
            FITS: fits()}


def summarise(measured):
    problems = []
    summary = m3_check.summarise(measured, THRESHOLDS, CHECKS, problems)
    return summary, problems


def test_AC_09_2_a_fitted_render_passes():
    summary, problems = summarise(metrics())
    assert problems == []
    assert summary["outOfMemoryOutcome"] == "fitted"


@pytest.mark.parametrize("outcome", ["out-of-memory", "crashed"])
def test_AC_09_2_a_clear_message_or_a_detected_exit_still_passes(outcome):
    assert summarise(metrics(outOfMemoryOutcome=outcome, texturesReducedCount=None))[1] == []


def test_AC_09_2_out_of_core_no_longer_passes():
    _, problems = summarise(metrics(outOfMemoryOutcome="out-of-core", texturesReducedCount=None))
    assert len(problems) == 1 and "out-of-core" in problems[0]


def test_AC_09_2_fitted_needs_shrunk_textures():
    _, problems = summarise(metrics(texturesReducedCount=0))
    assert len(problems) == 1 and "shrunk" in problems[0]


def fits_stop(**change):
    measured = metrics()
    measured[FITS] = fits(**change)
    return summarise(measured)


def test_AC_07_1_above_the_size_line_the_fits_stop_is_held_to_the_halt_deadline():
    summary, problems = fits_stop(size="5760x4320", stopping=2.6, bar=12.0)
    assert problems == []
    assert (summary["fitsSize"], summary["fitsStopToStopping_s"]) == ("5760x4320", 2.6)
    assert (summary["fitsStoppingBar"], summary["fitsStoppingBar_s"]) == ("halt deadline", 12.0)


def test_AC_07_1_above_the_size_line_a_stop_past_the_halt_deadline_fails():
    _, problems = fits_stop(stopping=12.5, bar=12.0)
    assert len(problems) == 1 and "halt deadline" in problems[0], problems


@pytest.mark.parametrize("size", ["4096x3072", "3840x2160"])
def test_AC_07_1_up_to_the_size_line_the_fits_stop_is_held_to_TH_05(size):
    summary, problems = fits_stop(size=size, stopping=2.6, bar=2)
    assert len(problems) == 1 and "TH-05" in problems[0], problems
    assert (summary["fitsStoppingBar"], summary["fitsStoppingBar_s"]) == ("TH-05", 2)
    assert fits_stop(size=size, stopping=1.0, bar=2)[1] == []


def test_AC_07_1_one_pixel_row_above_the_size_line_is_not_held_to_TH_05():
    assert fits_stop(size="4096x3073", stopping=2.6, bar=8.0)[1] == []


@pytest.mark.parametrize("change", [{"outcome": "STOP_TIMEOUT"}, {"same": False}])
def test_AC_07_1_a_killed_fits_job_fails_at_any_size(change):
    _, problems = fits_stop(**change)
    assert len(problems) == 1 and "killed" in problems[0], problems


def test_AC_07_1_a_fits_stop_with_no_stopping_fails():
    _, problems = fits_stop(stopping=None)
    assert len(problems) == 1 and "stopping" in problems[0], problems


def driver(**oom):
    hog = {"outOfMemoryOutcome": "out-of-memory", "outcome": "ERROR", "memory": "gpu", "vramCheckOff": True,
           "rendererMessage": "CUDA driver API error CUDA_ERROR_OUT_OF_MEMORY", "nextRender": "DONE (gpu)",
           "texturesReducedCount": None, "textureNeedMB": 9216, "deviceVramMB": 8191, "controllerMessage": "x"}
    hog.update(oom)
    problems = []
    m3_check.summarise_driver_fail({OOM: hog}, problems)
    return problems


def test_BL_027_a_gpu_out_of_memory_with_the_check_off_passes():
    assert driver() == []


@pytest.mark.parametrize("change, word", [
    ({"outOfMemoryOutcome": "out-of-core", "memory": None}, "out-of-core"),
    ({"memory": "host"}, "host"),
    ({"vramCheckOff": False}, "vramCheckOff"),
    ({"nextRender": "CRASHED"}, "next render"),
])
def test_BL_027_anything_else_fails_the_driver_run(change, word):
    problems = driver(**change)
    assert len(problems) == 1 and word in problems[0], problems


def test_BL_027_no_measurements_fail_the_driver_run():
    problems = []
    m3_check.summarise_driver_fail({}, problems)
    assert problems


def golden_metrics(reduced=None, second_reduced=None):
    measured = {"outcome": "DONE", "device": "gpu", "stopped": False, "samples": 64, "image": "1024x768",
                "expectedImage": "1024x768", "brightest": 255, "homeModifiedBefore": False,
                "homeModifiedAfter": False, "load_s": 1.0, "sceneReused": False, "texturesReduced": reduced}
    measured["second"] = {"phases": ["reusing"], "sceneReused": True, "outcome": "DONE", "device": "gpu",
                          "stopped": False, "samples": 64, "image": "1024x768", "brightest": 255,
                          "firstFrame_s": 2.0, "texturesReduced": second_reduced}
    return measured


def golden(tmp_path, monkeypatch, measured):
    """golden_check on one home with its class run replaced by the recorded measurements."""
    scenes = tmp_path / "scenes.json"
    scenes.write_text(json.dumps({"scenes": [{"id": "home", "required": True}]}))
    image = tmp_path / "windows" / "home" / "final.png"
    image.parent.mkdir(parents=True)
    image.write_bytes(b"png")
    monkeypatch.setattr(m3_check, "SCENES", scenes)
    monkeypatch.setattr(m3_check, "GATE_OUT", tmp_path / "windows")
    monkeypatch.setattr(m3_check, "KEPT", tmp_path / "kept")
    monkeypatch.setattr(m3_check, "REPO", tmp_path)
    monkeypatch.setattr(m3_check, "run_class",
                        lambda name, properties: ({"exitCode": 0, "summary": ""}, {"M5-golden-home": measured}))
    problems = []
    report = m3_check.golden_check(CHECKS, problems)[0]
    return report, problems


def test_AC_22_2_a_golden_home_with_nothing_shrunk_passes(tmp_path, monkeypatch):
    report, problems = golden(tmp_path, monkeypatch, golden_metrics())
    assert problems == []
    assert report["renders"]["home"]["texturesReduced"] is None


@pytest.mark.parametrize("measured", [golden_metrics(reduced={"count": 2}),
                                      golden_metrics(second_reduced={"count": 2})])
def test_AC_22_2_a_golden_home_with_shrunk_textures_fails(tmp_path, monkeypatch, measured):
    problems = golden(tmp_path, monkeypatch, measured)[1]
    assert len(problems) == 1 and "texturesReduced" in problems[0], problems


def test_AC_22_2_a_golden_home_without_the_measurement_fails(tmp_path, monkeypatch):
    measured = golden_metrics()
    del measured["texturesReduced"]
    problems = golden(tmp_path, monkeypatch, measured)[1]
    assert len(problems) == 1 and "texturesReduced" in problems[0], problems


def test_the_default_run_holds_the_large_and_too_large_classes():
    assert {"StopLargeWinTest", "TooLargeWinTest"} <= set(m3_check.CLASSES)


def test_driver_fail_runs_the_out_of_memory_class_alone_with_the_check_off(monkeypatch, capsys, tmp_path):
    ran = []

    def run_class(name, properties):
        ran.append((name, properties))
        return {"exitCode": 0, "summary": ""}, {OOM: {
            "outOfMemoryOutcome": "out-of-memory", "outcome": "ERROR", "memory": "gpu", "vramCheckOff": True,
            "rendererMessage": "CUDA_ERROR_OUT_OF_MEMORY", "nextRender": "DONE (gpu)"}}

    renderer = tmp_path / "sunroom-render.cmd"
    renderer.write_text("")
    monkeypatch.setattr(m3_check, "run_class", run_class)
    monkeypatch.setattr(m3_check, "powershell", lambda command: "C:\\local")
    monkeypatch.setattr(m3_check, "wsl_path",
                        lambda path: renderer if path.endswith(".cmd") else tmp_path / "jobs")
    monkeypatch.setattr(m3_check, "hog_package", lambda jobs, problems: {"folder": "C:\\hog"})
    assert m3_check.main(["--driver-fail"]) == 0
    assert ran == [("OutOfMemoryWinTest", {"sunroom.vramHog": "C:\\hog", "sunroom.vramCheckOff": "true"})]
    assert json.loads(capsys.readouterr().out)["ok"] is True


# ---- --cold: the Sunroom kernel cache (AC-04-3), on recorded folder listings ----

FILLED = {"cuda_kernel_cache/a.bin": [6_000_000, 1]}


def cold(tmp_path, monkeypatch, *, under_kernel_cache=FILLED, under_temp=None, sunroom_after=None):
    """cold_check with recorded listings: what LuxCore left under the empty kernel-cache and TEMP folders, and the
    user's Sunroom kernel cache before and after. Returns the report, the problems and each render's variables."""
    user_temp, sunroom_cache = tmp_path / "usertemp", tmp_path / "sunroom-cache"
    sunroom_listings = [FILLED, FILLED if sunroom_after is None else sunroom_after]
    passed = []

    def listing(folder):
        if folder == sunroom_cache:
            return sunroom_listings.pop(0)
        if folder.name != "luxcorerender.org":
            return {}
        if folder.parent == user_temp:
            return FILLED
        return under_temp if folder.parent.name == "temp" else under_kernel_cache

    def timed_render(renderer, scene_json, limit_s, keep, variables):
        assert Path(variables["SUNROOM_KERNEL_CACHE"]).is_dir()
        passed.append(dict(variables))
        phases = ["preparing-gpu"] if len(passed) == 1 else []
        return {"status": "done", "device": "gpu", "samples": 64, "finalPngMax": 255, "phases": phases,
                "firstFrame_at_s": 130.0, "preparingGpuToFirstFrame_s": 120.0}

    monkeypatch.setattr(m3_check, "renderers_running", lambda local: [])
    monkeypatch.setattr(m3_check, "powershell", lambda command: "U:\\usertemp")
    monkeypatch.setattr(m3_check, "wsl_path",
                        lambda path: user_temp if path == "U:\\usertemp" else sunroom_cache
                        if path == "C:\\local\\Sunroom\\cache\\luxcore" else Path(path))
    monkeypatch.setattr(m3_check, "windows_path", str)
    monkeypatch.setattr(m3_check.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=0, stderr=""))
    monkeypatch.setattr(m3_check, "listing", listing)
    monkeypatch.setattr(m3_check, "timed_render", timed_render)
    problems = []
    report = m3_check.cold_check("C:\\local", "renderer.cmd", tmp_path / "jobs", 600, problems)
    return report, problems, passed


def test_AC_04_3_cold_points_the_kernel_cache_variable_at_a_non_ascii_folder(tmp_path, monkeypatch):
    report, problems, passed = cold(tmp_path, monkeypatch)
    assert problems == []
    assert len(passed) == 2 and passed[0] == passed[1]
    assert {"SUNROOM_KERNEL_CACHE", "OPTIX_CACHE_PATH", "CUDA_CACHE_PATH", "TEMP", "TMP"} == set(passed[0])
    assert not Path(passed[0]["SUNROOM_KERNEL_CACHE"]).name.isascii()
    assert report["userCacheUnchanged"] is True and report["cachesDeleted"] is True


def test_AC_04_3_a_cache_under_temp_is_a_problem(tmp_path, monkeypatch):
    problems = cold(tmp_path, monkeypatch, under_temp=FILLED)[1]
    assert len(problems) == 1 and "under the empty TEMP" in problems[0], problems


def test_AC_04_3_no_cache_under_the_kernel_cache_folder_is_a_problem(tmp_path, monkeypatch):
    problems = cold(tmp_path, monkeypatch, under_kernel_cache=None)[1]
    assert len(problems) == 1 and "no cache under the empty SUNROOM_KERNEL_CACHE" in problems[0], problems


def test_AC_04_3_a_changed_sunroom_cache_is_a_problem(tmp_path, monkeypatch):
    changed = {"cuda_kernel_cache/a.bin": [6_000_000, 2]}
    report, problems, _ = cold(tmp_path, monkeypatch, sunroom_after=changed)
    assert len(problems) == 1 and "sunroom-cache" in problems[0], problems
    assert report["userCacheUnchanged"] is False
