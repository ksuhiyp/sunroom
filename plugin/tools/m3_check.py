# SPDX-License-Identifier: GPL-2.0-or-later
"""Milestone M3: the GPU photo criteria timed on Windows (AC-04-1, AC-04-3, AC-06-1, AC-07-1, AC-09-1, AC-09-2).

    .venv/bin/python plugin/tools/m3_check.py [--cold]

1. The out-of-memory package (AC-09-2): ``render-core/tools/make_vram_hog.py`` writes it into
   ``%LOCALAPPDATA%\\Sunroom\\jobs\\ac-09-2\\`` when that holds no package (built in ``ac-09-2.new``, then renamed).
   The folder has no ``.sunroom-job`` marker, so GPU Photo's pruning never touches it.
2. The three Windows test classes, one ``windows_test.sh --select`` run each, slow tests included, in SH3D's own
   Java against the installed renderer: ``RendererClientWinTest``, ``GpuPhotoWinTest`` and ``OutOfMemoryWinTest``
   (``-Dsunroom.vramHog=<the package's folder>``). Each test writes its measurements to ``sunroom.out/m3/*.json``;
   they are kept, with the JUnit XML and ``console.log``, in ``plugin/build/m3/<class>/``, because the next run
   replaces ``plugin/build/windows-out``.
3. ``--cold`` (AC-04-3): LuxCore's GPU kernel cache ``%TEMP%\\luxcorerender.org\\cuda_kernel_cache`` is renamed
   aside, then the fixture room (render-core/tests/fixturegen.py, 1024 x 768, in ``...\\jobs\\m3-cold\\``) is
   rendered twice with the CLI renderer, timed from its output: a cold render (``preparing-gpu`` while the kernels
   compile, about 2 minutes that cannot be interrupted, then the first frame) and a warm one. In a ``finally`` the
   cache the cold render wrote is deleted and the original put back; the report lists its files before and after.
   Refused while a renderer runs from the install (it could be using the cache).

Prints one JSON report on stdout (progress on stderr): warm hello, the dialog's device line, first frame, largest
gap between frames, stop to finished, VRAM after hello / peak / after stop (``nvidia-smi.exe``), crash detection, the
out-of-memory outcome and message, and with ``--cold`` the cold and warm times; ``problems`` lists every check that
failed. Thresholds come from ``config/thresholds.json``, the VRAM pass bar from ``checks`` in
``config/tunables.json`` (ruling R5). Exit 0 when every test passed and every check holds; 1 otherwise.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
PLUGIN = TOOLS.parent
REPO = PLUGIN.parent
THRESHOLDS = REPO / "config" / "thresholds.json"
TUNABLES = REPO / "config" / "tunables.json"
WINDOWS_TEST = TOOLS / "windows_test.sh"
WINDOWS_OUT = PLUGIN / "build" / "windows-out" / "m3"
TEST_RESULTS = PLUGIN / "build" / "test-results" / "windowsTest"
KEPT = PLUGIN / "build" / "m3"
RENDER_CORE = REPO / "render-core"
RENDER_CORE_PYTHON = RENDER_CORE / ".venv" / "bin" / "python"
MAKE_HOG = RENDER_CORE / "tools" / "make_vram_hog.py"
GRADLE_JDK = Path.home() / ".local" / "opt" / "jdk-21.0.13+9"  # Gradle's JDK (CLAUDE.md, Commands)
HOG_FOLDER = "ac-09-2"
HOG_FILES = ("scene.glb", "scene.sh3d_render.json")
HOG_PROPERTY = "sunroom.vramHog"
CLASSES = ("RendererClientWinTest", "GpuPhotoWinTest", "OutOfMemoryWinTest")
THRESHOLD_IDS = ("TH-02", "TH-03", "TH-04", "TH-05", "TH-06", "TH-24")
COLD_JOB = "m3-cold"
COLD_SCENE = "room.sh3d_render.json"
CACHE = ("luxcorerender.org", "cuda_kernel_cache")
CLASS_TIMEOUT_S = 1800  # the tool's own limit on one class's run; the longest takes a few minutes
RENDER_SLACK_S = 300  # on top of TH-03 for the cold render, and the limit of the warm one


def log(message):
    print("m3_check: " + message, file=sys.stderr, flush=True)


def powershell(command):
    """Output of a PowerShell command as UTF-8 text (cmd.exe would answer in the OEM code page)."""
    run = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
         "[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false; " + command],
        capture_output=True, check=True, stdin=subprocess.DEVNULL, cwd="/mnt/c")
    return run.stdout.decode("utf-8").strip("\r\n")


def wsl_path(windows_path):
    return Path(subprocess.run(["wslpath", "-u", windows_path], capture_output=True, check=True, text=True).stdout.strip())


def windows_path(path):
    return subprocess.run(["wslpath", "-w", str(path)], capture_output=True, check=True, text=True).stdout.strip()


def read_json(path):
    with Path(path).open(encoding="utf-8") as f:
        return json.load(f)


def threshold_seconds(threshold):
    """A threshold's value in seconds (TH-03 is in minutes)."""
    return threshold["value"] * {"s": 1, "min": 60}[threshold["unit"]]


# ---- 1. the out-of-memory package ----

def hog_package(jobs, problems):
    """The hog's folder (a Windows path), written if missing; what make_vram_hog.py reported, if it ran."""
    folder = jobs / HOG_FOLDER
    entry = {"folder": windows_path(folder)}
    if all((folder / name).is_file() for name in HOG_FILES):
        entry["generated"] = False
        return entry
    building = jobs / (HOG_FOLDER + ".new")
    shutil.rmtree(building, ignore_errors=True)
    log("writing the out-of-memory package into %s" % entry["folder"])
    run = subprocess.run([str(RENDER_CORE_PYTHON), str(MAKE_HOG), str(building)], capture_output=True, text=True,
                         stdin=subprocess.DEVNULL)
    if run.returncode != 0:
        problems.append("make_vram_hog.py failed (exit %d): %s" % (run.returncode, run.stderr.strip()[-500:]))
        return entry
    shutil.rmtree(folder, ignore_errors=True)
    building.rename(folder)
    entry["generated"] = True
    entry["generator"] = json.loads(run.stdout.strip().splitlines()[-1])
    del entry["generator"]["json"]  # the path it was built under, before the rename
    return entry


# ---- 2. the Windows tests ----

def run_class(name, properties):
    """Runs one windowsTest class; keeps its measurements and results; returns its exit code, summary, metrics."""
    env = dict(os.environ)
    env.setdefault("JAVA_HOME", str(GRADLE_JDK))
    log("running %s in SH3D's Java on Windows" % name)
    started = time.monotonic()
    run = subprocess.run([str(WINDOWS_TEST), "--select", name, "--timeout", str(CLASS_TIMEOUT_S)]
                         + ["-D%s=%s" % item for item in properties.items()],
                         env=env, stdout=subprocess.PIPE, text=True, stdin=subprocess.DEVNULL)
    kept = KEPT / name
    shutil.rmtree(kept, ignore_errors=True)
    kept.mkdir(parents=True)
    metrics = {}
    if WINDOWS_OUT.is_dir():
        for path in sorted(WINDOWS_OUT.iterdir()):
            if path.is_file():
                shutil.copy2(path, kept / path.name)
            if path.suffix == ".json":
                metrics[path.stem] = read_json(path)
    if TEST_RESULTS.is_dir():
        shutil.copytree(TEST_RESULTS, kept / "test-results")
    return {"exitCode": run.returncode, "summary": run.stdout.strip(), "run_s": round(time.monotonic() - started, 1),
            "kept": os.path.relpath(kept, REPO)}, metrics


# ---- 3. the cold kernel cache (AC-04-3) ----

def renderers_running(local):
    """Ids of the processes that run from the renderer install (Win32_Process.ExecutablePath)."""
    install = (local + "\\Sunroom\\renderer\\").replace("'", "''")
    return powershell("Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -and "
                      "$_.ExecutablePath.StartsWith('%s', [StringComparison]::OrdinalIgnoreCase) } | "
                      "ForEach-Object { $_.ProcessId }" % install).split()


def listing(folder):
    """Every file under `folder`: relative path -> size; None when the folder does not exist."""
    if not folder.is_dir():
        return None
    return {str(path.relative_to(folder)): path.stat().st_size for path in sorted(folder.rglob("*")) if path.is_file()}


def kill_windows_processes(marker):
    """Kills, with their children, the Windows processes whose command line holds `marker` (a job's JSON path)."""
    pids = powershell("Get-CimInstance Win32_Process | Where-Object { $_.ProcessId -ne $PID -and $_.CommandLine -and "
                      "$_.CommandLine.Contains('%s') } | ForEach-Object { $_.ProcessId }" % marker.replace("'", "''")).split()
    for pid in pids:
        subprocess.run(["taskkill.exe", "/T", "/F", "/PID", pid], capture_output=True, cwd="/mnt/c")


def timed_render(renderer, scene_json, limit_s, keep_log):
    """Renders with the CLI renderer, timing each event from the start; the event times and the last event. The job's
    renderer.log (LuxCore's log) is copied to `keep_log`: the next render in the folder replaces it."""
    started = time.monotonic()
    process = subprocess.Popen(["cmd.exe", "/c", "call", renderer, "render", scene_json, "--preset", "draft"],
                               cwd="/mnt/c", stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    events, errors = [], bytearray()

    def read_events():  # one JSON line per event; the CLI ends with done or error
        for raw in process.stdout:
            at = round(time.monotonic() - started, 2)
            try:
                events.append((at, json.loads(raw.decode("utf-8"))))
            except ValueError:
                events.append((at, {"type": "unparseable", "line": raw.decode("utf-8", "replace").strip()}))

    def read_errors():
        errors.extend(process.stderr.read())

    readers = [threading.Thread(target=read_events, daemon=True), threading.Thread(target=read_errors, daemon=True)]
    for reader in readers:
        reader.start()
    timed_out = False
    try:
        process.wait(timeout=limit_s)  # the cold compile prints nothing for minutes: the limit cannot wait for a line
    except subprocess.TimeoutExpired:
        timed_out = True
        kill_windows_processes(scene_json)  # ending the WSL relay alone would leave python.exe compiling
        process.kill()
        process.wait()
    for reader in readers:
        reader.join(10)
    stderr = errors.decode("utf-8", "replace").strip()
    log_file = wsl_path(scene_json).parent / "renderer.log"
    if log_file.is_file():
        keep_log.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(log_file, keep_log)

    def first(kind, phase=None):
        return next((at for at, event in events if event.get("type") == kind
                     and (phase is None or event.get("phase") == phase)), None)

    last = events[-1][1] if events else {}
    result = {"status": "timeout" if timed_out else last.get("type", "no output"),
              "total_s": round(time.monotonic() - started, 2), "exitCode": process.returncode,
              "phases": [event["phase"] for _, event in events if event.get("type") == "status"],
              "preparingGpu_at_s": first("status", "preparing-gpu"), "firstFrame_at_s": first("frame")}
    if result["preparingGpu_at_s"] is not None and result["firstFrame_at_s"] is not None:
        result["preparingGpuToFirstFrame_s"] = round(result["firstFrame_at_s"] - result["preparingGpu_at_s"], 2)
    if last.get("type") == "done":
        result.update({key: last.get(key) for key in ("device", "deviceName", "samples", "times", "notes")})
    else:
        result.update({"last": last, "stderr": stderr[-2000:]})
    return result


def cold_check(local, renderer, jobs, th03_s, problems):
    """AC-04-3: a cold and a warm render around a renamed kernel cache, which is always put back."""
    report = {}
    running = renderers_running(local)
    if running:
        problems.append("--cold: a renderer runs from the install (process %s): the kernel cache was left alone"
                        % ", ".join(running))
        return report
    temp = powershell("[Console]::Out.Write($env:TEMP)")
    cache = wsl_path(temp).joinpath(*CACHE)
    aside = cache.with_name(cache.name + ".m3-aside-%d" % time.time())
    before = listing(cache)
    report.update({"cache": windows_path(cache), "before": before})
    if before is None:
        problems.append("--cold: no kernel cache at %s" % report["cache"])
        return report

    folder = jobs / COLD_JOB
    shutil.rmtree(folder, ignore_errors=True)
    make = subprocess.run([str(RENDER_CORE_PYTHON), "-c", "import sys; from pathlib import Path; "
                           "sys.path.insert(0, sys.argv[1]); import fixturegen; "
                           "fixturegen.make_package(Path(sys.argv[2]), width=1024, height=768)",
                           str(RENDER_CORE / "tests"), str(folder)], capture_output=True, text=True,
                          stdin=subprocess.DEVNULL)
    if make.returncode != 0:
        problems.append("--cold: the fixture package could not be written: " + make.stderr.strip()[-500:])
        return report
    scene_json = windows_path(folder / COLD_SCENE)

    log("--cold: moving the kernel cache aside to %s" % aside.name)
    cache.rename(aside)
    try:
        log("--cold: cold render (compiles the GPU kernels, about 2 minutes)")
        report["coldRender"] = timed_render(renderer, scene_json, th03_s + RENDER_SLACK_S,
                                            KEPT / "cold" / "cold-renderer.log")
        log("--cold: warm render")
        report["warmRender"] = timed_render(renderer, scene_json, RENDER_SLACK_S, KEPT / "cold" / "warm-renderer.log")
        report["cacheWrittenByTheColdRender"] = listing(cache)
    except Exception as error:  # the cache goes back whatever happened; the failure is reported
        problems.append("--cold: %s: %s" % (type(error).__name__, error))
    finally:
        try:
            if cache.exists():
                shutil.rmtree(cache)
            aside.rename(cache)
        except OSError as error:
            report["restoreError"] = "%s: %s" % (type(error).__name__, error)
        report["after"] = listing(cache)
        report["asideLeft"] = listing(aside)
    report["restored"] = report["after"] == before and report["asideLeft"] is None
    if not report["restored"]:
        problems.append("--cold: the kernel cache was NOT restored: before %s, after %s, aside %s (%s)" % (
            before, report["after"], report["asideLeft"], report.get("restoreError")))

    if "coldRender" not in report or "warmRender" not in report:
        return report
    cold, warm = report["coldRender"], report["warmRender"]
    for name, render in (("cold", cold), ("warm", warm)):
        if render["status"] != "done" or render.get("device") != "gpu":
            problems.append("--cold: the %s render ended with %s on %s" % (name, render["status"], render.get("device")))
    if "preparing-gpu" not in cold["phases"]:
        problems.append("--cold: the cold render sent no preparing-gpu (phases %s)" % cold["phases"])
    elif cold.get("preparingGpuToFirstFrame_s") is None or cold["preparingGpuToFirstFrame_s"] > th03_s:
        problems.append("--cold: preparing-gpu to the first frame %s s, TH-03 is %s s"
                        % (cold.get("preparingGpuToFirstFrame_s"), th03_s))
    if "preparing-gpu" in warm["phases"]:
        problems.append("--cold: the warm render compiled the kernels again: the cache was not reused")
    report["summary"] = {"coldPreparingGpuToFirstFrame_s": cold.get("preparingGpuToFirstFrame_s"),
                         "coldRenderToFirstFrame_s": cold.get("firstFrame_at_s"),
                         "warmPreparingGpu": "preparing-gpu" in warm["phases"],
                         "warmRenderToFirstFrame_s": warm.get("firstFrame_at_s"), "TH-03_s": th03_s,
                         "cacheRestored": report["restored"]}
    return report


# ---- the report ----

def summarise(metrics, thresholds, checks, problems):
    """The headline measurements, each checked against its bar; a missing measurement is a problem too."""
    def value(test, key):
        if test not in metrics or key not in metrics[test]:
            problems.append("no measurement %s in %s.json" % (key, test))
            return None
        return metrics[test][key]

    def at_most(name, measured, limit):
        if measured is not None and not measured <= limit:
            problems.append("%s %s exceeds %s" % (name, measured, limit))

    s = {
        "warmHello_s": value("AC-04-1-hello", "warmHello_s"),
        "dialogDeviceLine_s": value("AC-04-1-device-line", "deviceLine_s"),
        "firstFrame_s": value("AC-06-1-frames", "firstFrame_s"),
        "largestFrameGap_s": value("AC-06-1-frames", "largestFrameGap_s"),
        "stopToFinished_s": value("AC-07-1-stop", "stopToFinished_s"),
        "vramAfterHelloMB": value("AC-07-1-stop", "vramAfterHelloMB"),
        "vramPeakMB": value("AC-07-1-stop", "vramPeakMB"),
        "vramAfterStopMB": value("AC-07-1-stop", "vramAfterStopMB"),
        "crashDetection_s": value("AC-09-1-crash", "crashDetection_s"),
        "crashShownInDialog_s": value("AC-09-1-controller", "crashShown_s"),
        "outOfMemoryOutcome": value("AC-09-2-out-of-memory", "outcome"),
        "outOfMemoryCode": value("AC-09-2-out-of-memory", "errorCode"),
        "outOfMemoryRendererMessage": value("AC-09-2-out-of-memory", "rendererMessage"),
        "outOfMemoryControllerMessage": value("AC-09-2-out-of-memory", "controllerMessage"),
        "outOfMemoryNextRender": value("AC-09-2-out-of-memory", "nextRender"),
    }
    at_most("warm hello (s)", s["warmHello_s"], thresholds["TH-02"])
    at_most("dialog device line (s)", s["dialogDeviceLine_s"], thresholds["TH-02"])
    at_most("largest frame gap (s)", s["largestFrameGap_s"], thresholds["TH-04"])
    at_most("stop to finished (s)", s["stopToFinished_s"], thresholds["TH-05"])
    at_most("crash detection (s)", s["crashDetection_s"], thresholds["TH-06"])
    at_most("crash shown in the dialog (s)", s["crashShownInDialog_s"], thresholds["TH-06"])
    if s["vramAfterHelloMB"] is not None and s["vramAfterStopMB"] is not None:
        s["vramReturnDeltaMB"] = s["vramAfterStopMB"] - s["vramAfterHelloMB"]
        at_most("VRAM %s s after stop vs after hello (MB, absolute)" % checks["vramReturnAfter_s"],
                abs(s["vramReturnDeltaMB"]), checks["vramReturnToleranceMB"])
    oom_ok = (s["outOfMemoryOutcome"] == "ERROR" and s["outOfMemoryCode"] == "out-of-memory"
              or s["outOfMemoryOutcome"] == "CRASHED")
    if s["outOfMemoryOutcome"] is not None and not oom_ok:
        problems.append("AC-09-2: the out-of-memory package ended with %s, not error out-of-memory or a renderer "
                        "exit" % s["outOfMemoryOutcome"])
    if s["outOfMemoryNextRender"] is not None and not str(s["outOfMemoryNextRender"]).startswith("DONE"):
        problems.append("AC-09-2: the next render ended with %s" % s["outOfMemoryNextRender"])
    return s


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--cold", action="store_true",
                        help="also time a cold and a warm render around a renamed kernel cache (AC-04-3)")
    args = parser.parse_args(argv)

    configured = read_json(THRESHOLDS)["thresholds"]
    thresholds = {key: configured[key]["value"] for key in THRESHOLD_IDS}
    checks = read_json(TUNABLES)["checks"]
    problems = []
    report = {"ok": False, "thresholds": thresholds, "checks": checks, "classes": {}, "problems": problems}

    local = powershell("[Console]::Out.Write($env:LOCALAPPDATA)")
    renderer = local + "\\Sunroom\\renderer\\sunroom-render.cmd"
    jobs = wsl_path(local + "\\Sunroom\\jobs")
    if not wsl_path(renderer).is_file():
        problems.append("no renderer at %s: run render-core/tools/install_windows.sh" % renderer)
    jobs.mkdir(parents=True, exist_ok=True)

    report["hog"] = hog_package(jobs, problems)
    metrics = {}
    for name in CLASSES:
        properties = {HOG_PROPERTY: report["hog"]["folder"]} if name == "OutOfMemoryWinTest" else {}
        run, found = run_class(name, properties)
        report["classes"][name] = run
        metrics.update(found)
        if run["exitCode"] != 0:
            problems.append("%s failed (exit code %d): %s" % (name, run["exitCode"], run["summary"] or "no summary"))
    report["measurements"] = summarise(metrics, thresholds, checks, problems)
    report["tests"] = metrics

    if args.cold:
        report["cold"] = cold_check(local, renderer, jobs, threshold_seconds(configured["TH-03"]), problems)

    report["ok"] = not problems
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
