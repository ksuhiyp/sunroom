# SPDX-License-Identifier: GPL-2.0-or-later
"""Milestone M3: the GPU photo criteria timed on Windows (AC-04-1, AC-04-3, AC-06-1, AC-07-1, AC-09-1, AC-09-2,
AC-09-3; P3-3: BL-025, BL-027, BL-028).
Milestone M5 with --golden: the golden homes rendered through GPU Photo twice, for the Phase 1 gate and the speed bars
of Phase 2 (AC-40-1, AC-40-2, AC-22-2).

    .venv/bin/python plugin/tools/m3_check.py [--cold | --golden | --driver-fail]

1. The out-of-memory package (AC-09-2): ``render-core/tools/make_vram_hog.py`` writes it into
   ``%LOCALAPPDATA%\\Sunroom\\jobs\\ac-09-2\\`` when that holds no package (built in ``ac-09-2.new``, then renamed).
   The folder has no ``.sunroom-job`` marker, so GPU Photo's pruning never touches it.
2. The five Windows test classes, one ``windows_test.sh --select`` run each, slow tests included, in SH3D's own
   Java against the installed renderer: ``RendererClientWinTest``, ``GpuPhotoWinTest``, ``OutOfMemoryWinTest``
   (``-Dsunroom.vramHog=<the package's folder>``), ``StopLargeWinTest`` (stops at large sizes and during loading,
   ``finishing``; about 12 minutes) and ``TooLargeWinTest`` (``too-large`` and, in both windows, a size that cannot
   fit). Each test writes its measurements to ``sunroom.out/m3/*.json`` or ``sunroom.out/p3-3/*.json``; they are
   kept, with the JUnit XML and ``console.log``, in ``plugin/build/m3/<class>/``, because the next run replaces
   ``plugin/build/windows-out``.
3. ``--cold`` (AC-04-3, ruling R-T7c): a true first run, M1's method. The fixture room
   (render-core/tests/fixturegen.py, 1024 x 768) is written into ``...\\jobs\\m3-cold\\`` and rendered twice with the
   CLI renderer, timed from its output, both renders with ``SUNROOM_KERNEL_CACHE``, ``OPTIX_CACHE_PATH``,
   ``CUDA_CACHE_PATH`` and ``TEMP``/``TMP`` pointing at new empty folders ``m3-cold\\cache-<time>\\luxcore é Ω``,
   ``optix``, ``cuda``, ``temp`` (passed through ``WSLENV``): a cold render (``preparing-gpu`` while LuxCore, OptiX
   and CUDA compile, about 2 minutes that cannot be interrupted, then the first frame) and a warm one on the now
   filled folders, which are deleted afterwards. LuxCore's cache (``luxcorerender.org``) must be under the
   ``SUNROOM_KERNEL_CACHE`` folder and none under ``TEMP``. The user's own caches are never touched:
   ``%LOCALAPPDATA%\\Sunroom\\cache\\luxcore`` and ``%TEMP%\\luxcorerender.org`` are listed before and after
   (paths, sizes, modification times), and a change is a failure. Refused while a renderer runs from the install.
4. ``--golden`` (M5, the gate pack; AC-40-1, AC-40-2) runs ``GoldenRenderWinTest`` instead of steps 1 to 3: every
   ``required`` home of ``golden/scenes.json`` read with SH3D's ``HomeFileRecorder`` and rendered through GPU Photo's
   controller with the real renderer client at 1024 x 768, Standard, and then rendered a second time with nothing
   changed. The report has, per home, the export, load, start, first-frame, render, denoise and total times, the
   samples, the VRAM peak and the renderer's notes of the first render, and a ``second`` object for the second one
   (status phases, ``sceneReused``, load, start, first-frame and total times). It re-checks each render (``done`` on
   the GPU, not stopped, samples taken, the size GPU Photo asked for, not black, the home unchanged, ``final.png``
   kept) and adds a problem when a home's first ``load_s`` exceeds ``checks.sceneLoadMax_s``, when its second render
   did not reuse the kept scene (first status ``reusing``, ``sceneReused`` true), or when the second render's first
   preview, counted from the Render click, took more than ``checks.reRenderFirstPreviewMax_s``. The images and
   ``renderer.log`` files of the first renders are kept in ``plugin/build/m3/GoldenRenderWinTest/gate/<id>/``.
   A home of which either render shrank a texture (``texturesReduced`` not null) is a problem: the golden homes fit
   the GPU whole (AC-22-2).
5. ``--driver-fail`` (BL-027) runs ``OutOfMemoryWinTest`` alone, with the renderer's memory check switched off
   (``-Dsunroom.vramCheckOff=true``): the hog must end ``out-of-memory`` with ``memory`` ``gpu`` and the next render
   done. It needs the NVIDIA driver setting "Prefer No Sysmem Fallback" for the renderer's ``python.exe``.

Prints one JSON report on stdout (progress on stderr): warm hello, the dialog's device line, first frame, largest
gap between frames, stop to finished, VRAM after hello / peak / after stop (``nvidia-smi.exe``), crash detection, the
stop at the largest size that fits and the bar it is held to (``stopping`` within [TH-05] up to
``checks.stopTh05MaxPixels`` pixels, within the client's halt deadline above it), the
out-of-memory outcome (``out-of-memory``, ``crashed`` or ``fitted``, the renderer's textures shrunk to fit; an
``out-of-core`` render no longer passes, AC-09-2) and its messages, and with ``--cold`` the cold and warm times; ``problems`` lists
every check that failed. Thresholds come from ``config/thresholds.json``, the VRAM pass bar and the size line of the
stop from ``checks`` in ``config/tunables.json`` (ruling R5). Exit 0 when every test passed and every check holds; 1 otherwise.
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
WINDOWS_P33_OUT = PLUGIN / "build" / "windows-out" / "p3-3"  # StopLargeWinTest's and TooLargeWinTest's measurements
TEST_RESULTS = PLUGIN / "build" / "test-results" / "windowsTest"
KEPT = PLUGIN / "build" / "m3"
RENDER_CORE = REPO / "render-core"
RENDER_CORE_PYTHON = RENDER_CORE / ".venv" / "bin" / "python"
MAKE_HOG = RENDER_CORE / "tools" / "make_vram_hog.py"
GRADLE_JDK = Path.home() / ".local" / "opt" / "jdk-21.0.13+9"  # Gradle's JDK (CLAUDE.md, Commands)
HOG_FOLDER = "ac-09-2"
HOG_FILES = ("scene.glb", "scene.sh3d_render.json")
HOG_PROPERTY = "sunroom.vramHog"
CHECK_OFF_PROPERTY = "sunroom.vramCheckOff"
CLASSES = ("RendererClientWinTest", "GpuPhotoWinTest", "OutOfMemoryWinTest", "StopLargeWinTest", "TooLargeWinTest")
OOM_METRICS = "AC-09-2-out-of-memory"
FITS_METRICS = "P33-AC-07-1-stop-fits"  # StopLargeWinTest's stop at the largest size that fits
GOLDEN_CLASS = "GoldenRenderWinTest"
GOLDEN_METRICS = "M5-golden-"  # GoldenRenderWinTest's measurements: sunroom.out/m3/M5-golden-<id>.json
GATE_OUT = PLUGIN / "build" / "windows-out" / "gate"  # its final.png and renderer.log, per home
SCENES = REPO / "golden" / "scenes.json"
GOLDEN_FIELDS = ("camera", "lens", "image", "outcome", "read_s", "export_s", "load_s", "start_s", "sceneReused",
                 "firstSample_s", "firstFrame_s", "render_s", "denoise_s", "total_s", "frames", "largestFrameGap_s",
                 "samples", "target", "device", "vramPeakMB", "notes", "brightest", "meanLuma", "speckles", "grain",
                 "texturesReduced", "second")
THRESHOLD_IDS = ("TH-02", "TH-03", "TH-04", "TH-05", "TH-06", "TH-24")
OUT_OF_MEMORY_OUTCOMES = ("out-of-memory", "crashed", "fitted")  # AC-09-2 passes
COLD_JOB = "m3-cold"
COLD_SCENE = "room.sh3d_render.json"
USER_CACHE = "luxcorerender.org"  # LuxCore's kernel caches (cuda_kernel_cache, ocl_kernel_cache) in its cache folder
SUNROOM_CACHE = "\\Sunroom\\cache\\luxcore"  # the renderer's kernel cache under %LOCALAPPDATA% (renderer 0.14.0)
# The renderer's caches for --cold, by environment variable: LuxCore's (a non-ASCII folder), OptiX's, the CUDA driver's,
# and TEMP, where LuxCore kept its cache before 0.14.0 and must now keep none
CACHE_VARIABLES = {"SUNROOM_KERNEL_CACHE": "luxcore é Ω", "OPTIX_CACHE_PATH": "optix", "CUDA_CACHE_PATH": "cuda",
                   "TEMP": "temp", "TMP": "temp"}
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
    for folder, into in ((WINDOWS_OUT, kept), (WINDOWS_P33_OUT, kept / "p3-3")):
        if not folder.is_dir():
            continue
        into.mkdir(exist_ok=True)
        for path in sorted(folder.iterdir()):
            if path.is_file():
                shutil.copy2(path, into / path.name)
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
    """Every file under `folder`: relative path -> [size, modification time in ns]; None when there is no folder."""
    if not folder.is_dir():
        return None
    return {str(path.relative_to(folder)): [path.stat().st_size, path.stat().st_mtime_ns]
            for path in sorted(folder.rglob("*")) if path.is_file()}


def kill_windows_processes(marker):
    """Kills, with their children, the Windows processes whose command line holds `marker` (a job's JSON path)."""
    pids = powershell("Get-CimInstance Win32_Process | Where-Object { $_.ProcessId -ne $PID -and $_.CommandLine -and "
                      "$_.CommandLine.Contains('%s') } | ForEach-Object { $_.ProcessId }" % marker.replace("'", "''")).split()
    for pid in pids:
        subprocess.run(["taskkill.exe", "/T", "/F", "/PID", pid], capture_output=True, cwd="/mnt/c")


def brightest(png):
    """The largest channel value (0 to 255) of a PNG; Pillow comes from render-core's venv."""
    run = subprocess.run([str(RENDER_CORE_PYTHON), "-c", "import sys; from PIL import Image; "
                          "print(max(high for _, high in Image.open(sys.argv[1]).convert('RGB').getextrema()))",
                          str(png)], capture_output=True, check=True, text=True, stdin=subprocess.DEVNULL)
    return int(run.stdout)


def timed_render(renderer, scene_json, limit_s, keep, variables):
    """Renders with the CLI renderer, timing each event from the start; the event times and the last event.
    `variables` (name -> Windows value) are set for the renderer through WSLENV. The job's renderer.log (LuxCore's
    log) and final.png are copied to `keep` + ``-renderer.log`` and ``-final.png``: the next render in the folder
    replaces them. ``finalPngMax`` is final.png's brightest channel value, 0 for a black image (ruling R-T7d)."""
    job = wsl_path(scene_json).parent
    (job / "final.png").unlink(missing_ok=True)  # an earlier render's image must not pass for this one's
    env = dict(os.environ)
    env.update(variables)
    env["WSLENV"] = ":".join(list(variables) + ([env["WSLENV"]] if env.get("WSLENV") else []))
    started = time.monotonic()
    process = subprocess.Popen(["cmd.exe", "/c", "call", renderer, "render", scene_json, "--preset", "draft"],
                               cwd="/mnt/c", env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE)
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
    kept = {}
    for name in ("renderer.log", "final.png"):
        if (job / name).is_file():
            kept[name] = keep.with_name(keep.name + "-" + name)
            kept[name].parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(job / name, kept[name])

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
        result["finalPngMax"] = brightest(kept["final.png"]) if "final.png" in kept else None
    else:
        result.update({"last": last, "stderr": stderr[-2000:]})
    return result


def cold_check(local, renderer, jobs, th03_s, problems):
    """AC-04-3: a cold and a warm render with empty caches of their own (ruling R-T7c); the user's caches are left
    alone, and checked to be."""
    report = {}
    running = renderers_running(local)
    if running:
        problems.append("--cold: a renderer runs from the install (process %s): not run" % ", ".join(running))
        return report
    user_caches = {windows_path(cache): cache for cache in (
        wsl_path(local + SUNROOM_CACHE), wsl_path(powershell("[Console]::Out.Write($env:TEMP)")) / USER_CACHE)}
    before = {name: listing(cache) for name, cache in user_caches.items()}
    report["userCachesBefore"] = before

    folder = jobs / COLD_JOB
    shutil.rmtree(folder, ignore_errors=True)  # m3_check's own folder: the fixture and an earlier run's caches
    make = subprocess.run([str(RENDER_CORE_PYTHON), "-c", "import sys; from pathlib import Path; "
                           "sys.path.insert(0, sys.argv[1]); import fixturegen; "
                           "fixturegen.make_package(Path(sys.argv[2]), width=1024, height=768)",
                           str(RENDER_CORE / "tests"), str(folder)], capture_output=True, text=True,
                          stdin=subprocess.DEVNULL)
    if make.returncode != 0:
        problems.append("--cold: the fixture package could not be written: " + make.stderr.strip()[-500:])
        return report
    scene_json = windows_path(folder / COLD_SCENE)
    caches = folder / ("cache-%d" % time.time())
    variables = {}
    for name, sub in CACHE_VARIABLES.items():
        (caches / sub).mkdir(parents=True, exist_ok=True)
        variables[name] = windows_path(caches / sub)
    report["variables"] = variables

    try:
        log("--cold: cold render with empty caches (compiles the GPU kernels, about 2 minutes)")
        report["coldRender"] = timed_render(renderer, scene_json, th03_s + RENDER_SLACK_S, KEPT / "cold" / "cold",
                                            variables)
        report["filesInTheEmptyCaches"] = {sub: len(listing(caches / sub) or {})
                                           for sub in sorted(set(CACHE_VARIABLES.values()))}
        for key, variable in (("luxcoreCacheInTheKernelCache", "SUNROOM_KERNEL_CACHE"),
                              ("luxcoreCacheInTheEmptyTemp", "TEMP")):
            found = listing(caches / CACHE_VARIABLES[variable] / USER_CACHE)
            report[key] = None if found is None else sorted(found)
        log("--cold: warm render on the same caches")
        report["warmRender"] = timed_render(renderer, scene_json, RENDER_SLACK_S, KEPT / "cold" / "warm", variables)
    except Exception as error:  # the folders go whatever happened; the failure is reported
        problems.append("--cold: %s: %s" % (type(error).__name__, error))
    finally:
        for _ in range(3):  # a process that has just ended may hold a cache file for a moment
            shutil.rmtree(caches, ignore_errors=True)
            if not caches.exists():
                break
            time.sleep(1)
        report["cachesDeleted"] = not caches.exists()
    after = {name: listing(cache) for name, cache in user_caches.items()}
    report["userCacheUnchanged"] = after == before
    if not report["cachesDeleted"]:
        problems.append("--cold: could not delete %s" % windows_path(caches))
    for name in user_caches:
        if after[name] != before[name]:
            problems.append("--cold: the user's cache %s changed: before %s, after %s" % (name, before[name], after[name]))
    if "luxcoreCacheInTheKernelCache" in report and not report["luxcoreCacheInTheKernelCache"]:
        problems.append("--cold: LuxCore wrote no cache under the empty SUNROOM_KERNEL_CACHE folder: "
                        "the renderer did not use it")
    if report.get("luxcoreCacheInTheEmptyTemp") is not None:
        problems.append("--cold: LuxCore wrote a cache under the empty TEMP, not only under SUNROOM_KERNEL_CACHE")

    if "coldRender" in report and "warmRender" in report:
        report["summary"] = cold_verdict(report["coldRender"], report["warmRender"], th03_s, problems)
        report["summary"].update({"userCacheUnchanged": report["userCacheUnchanged"],
                                  "cachesDeleted": report["cachesDeleted"]})
    return report


def cold_verdict(cold, warm, th03_s, problems):
    """AC-04-3 from the two timed renders: the cold one sends preparing-gpu and its first frame within TH-03 after it,
    the warm one reuses the caches (no preparing-gpu); both end done on the GPU with samples and a final.png that is
    not black (ruling R-T7d: the time halt no longer ends the cold render during the compile). Returns the summary."""
    for name, render in (("cold", cold), ("warm", warm)):
        if render["status"] != "done" or render.get("device") != "gpu":
            problems.append("--cold: the %s render ended with %s on %s" % (name, render["status"], render.get("device")))
        elif not render.get("samples") or not render.get("finalPngMax"):
            problems.append("--cold: the %s render took %s samples, final.png's brightest value %s"
                            % (name, render.get("samples"), render.get("finalPngMax")))
    if "preparing-gpu" not in cold["phases"]:
        problems.append("--cold: the cold render sent no preparing-gpu (phases %s)" % cold["phases"])
    elif cold.get("firstFrame_at_s") is None:
        problems.append("--cold: the cold render sent preparing-gpu but never a frame: it ended %s with %s samples "
                        "after %s s of rendering (phases %s)" % (cold["status"], cold.get("samples"),
                                                                 (cold.get("times") or {}).get("render_s"),
                                                                 cold["phases"]))
    elif cold["preparingGpuToFirstFrame_s"] > th03_s:
        problems.append("--cold: preparing-gpu to the first frame %s s, TH-03 is %s s"
                        % (cold["preparingGpuToFirstFrame_s"], th03_s))
    if "preparing-gpu" in warm["phases"]:
        problems.append("--cold: the warm render compiled the kernels again: the cache was not reused")
    return {"coldPreparingGpu": "preparing-gpu" in cold["phases"],
            "coldPreparingGpu_at_s": cold.get("preparingGpu_at_s"),
            "coldPreparingGpuToFirstFrame_s": cold.get("preparingGpuToFirstFrame_s"),
            "coldRenderToFirstFrame_s": cold.get("firstFrame_at_s"), "coldSamples": cold.get("samples"),
            "coldFinalPngMax": cold.get("finalPngMax"), "warmPreparingGpu": "preparing-gpu" in warm["phases"],
            "warmRenderToFirstFrame_s": warm.get("firstFrame_at_s"), "warmSamples": warm.get("samples"),
            "warmFinalPngMax": warm.get("finalPngMax"), "TH-03_s": th03_s}


# ---- 4. the golden homes through GPU Photo (M5) ----

def golden_speed(scene, measured, checks, problems):
    """AC-40-1 and AC-40-2 for one home, from its measurements: the first load within checks.sceneLoadMax_s and a
    scene built, not reused; the second render reusing the kept scene (first status ``reusing``, ``sceneReused``), done
    on the GPU, not stopped, with samples, the size asked for and not black, and its first preview, counted from the
    Render click, within checks.reRenderFirstPreviewMax_s."""
    load_max, preview_max = checks["sceneLoadMax_s"], checks["reRenderFirstPreviewMax_s"]
    load = measured.get("load_s")
    if load is None or not load <= load_max:
        problems.append("golden %s: the first load took %s s, the bar is %s s (checks.sceneLoadMax_s)"
                        % (scene, load, load_max))
    if measured.get("sceneReused") is not False:
        problems.append("golden %s: the first render says sceneReused %s, it builds the scene"
                        % (scene, measured.get("sceneReused")))
    second = measured.get("second")
    if not second:
        problems.append("golden %s: no second render (the first ended %s)" % (scene, measured.get("outcome")))
        return
    if "error" in second:  # the second click failed: GoldenRenderWinTest recorded why and rethrew it
        problems.append("golden %s: the second render failed: %s" % (scene, second["error"]))
        return
    phases = second.get("phases") or []
    if not phases or phases[0] != "reusing" or second.get("sceneReused") is not True:
        problems.append("golden %s: the second render did not reuse the scene (phases %s, sceneReused %s): "
                        "compare the two job packages with the renderer's fingerprint command"
                        % (scene, phases, second.get("sceneReused")))
    if second.get("outcome") != "DONE" or second.get("device") != "gpu" or second.get("stopped") is not False:
        problems.append("golden %s: the second render ended %s on %s (stopped %s)"
                        % (scene, second.get("outcome"), second.get("device"), second.get("stopped")))
    if not second.get("samples"):
        problems.append("golden %s: the second render took no samples" % scene)
    if second.get("image") != measured.get("expectedImage"):
        problems.append("golden %s: the second render's image is %s, GPU Photo asked for %s"
                        % (scene, second.get("image"), measured.get("expectedImage")))
    if not second.get("brightest"):
        problems.append("golden %s: the second render's image is black" % scene)
    preview = second.get("firstFrame_s")
    if preview is None or not preview <= preview_max:
        problems.append("golden %s: Render to the second render's first preview took %s s, the bar is %s s "
                        "(checks.reRenderFirstPreviewMax_s)" % (scene, preview, preview_max))


def golden_textures(scene, measured, problems):
    """AC-22-2: a golden home fits the GPU whole, so neither render may shrink a texture."""
    renders = [("first", measured)]
    if measured.get("second") and "error" not in measured["second"]:
        renders.append(("second", measured["second"]))
    for which, render in renders:
        if "texturesReduced" not in render:
            problems.append("golden %s: no texturesReduced measurement of the %s render (AC-22-2)" % (scene, which))
        elif render["texturesReduced"] is not None:
            problems.append("golden %s: the %s render shrank textures, texturesReduced %s: it fits whole (AC-22-2)"
                            % (scene, which, render["texturesReduced"]))


def golden_check(checks, problems):
    """M5: GoldenRenderWinTest on every required golden home, each render re-checked, its files kept. Returns the
    golden report, the class's run and its measurements."""
    required = [scene["id"] for scene in read_json(SCENES)["scenes"] if scene.get("required")]
    run, metrics = run_class(GOLDEN_CLASS, {})
    gate = KEPT / GOLDEN_CLASS / "gate"
    if GATE_OUT.is_dir():
        shutil.copytree(GATE_OUT, gate)
    if run["exitCode"] != 0:
        problems.append("%s failed (exit code %d): %s" % (GOLDEN_CLASS, run["exitCode"], run["summary"] or "no summary"))
    renders = {}
    for scene in required:
        measured = metrics.get(GOLDEN_METRICS + scene)
        if measured is None:
            problems.append("golden %s: no measurements (%s%s.json)" % (scene, GOLDEN_METRICS, scene))
            continue
        image = gate / scene / "final.png"
        renders[scene] = {key: measured.get(key) for key in GOLDEN_FIELDS}
        renders[scene]["finalPng"] = os.path.relpath(image, REPO) if image.is_file() else None
        if measured.get("outcome") != "DONE" or measured.get("device") != "gpu" or measured.get("stopped") is not False:
            problems.append("golden %s: ended %s on %s (stopped %s)" % (scene, measured.get("outcome"),
                                                                       measured.get("device"), measured.get("stopped")))
        if not measured.get("samples"):
            problems.append("golden %s: no samples" % scene)
        if measured.get("image") != measured.get("expectedImage"):
            problems.append("golden %s: the image is %s, GPU Photo asked for %s" % (scene, measured.get("image"),
                                                                                  measured.get("expectedImage")))
        if not measured.get("brightest"):
            problems.append("golden %s: the image is black" % scene)
        if measured.get("homeModifiedBefore") != measured.get("homeModifiedAfter"):
            problems.append("golden %s: rendering changed the home's modified state" % scene)
        if not image.is_file():
            problems.append("golden %s: no final.png in %s" % (scene, os.path.relpath(image.parent, REPO)))
        golden_speed(scene, measured, checks, problems)
        golden_textures(scene, measured, problems)
    return {"scenes": required, "gate": os.path.relpath(gate, REPO), "renders": renders}, run, metrics


# ---- the report ----

def measurement(metrics, test, key, problems):
    """metrics[test][key]; None and a problem when the test did not record it."""
    if test not in metrics or key not in metrics[test]:
        problems.append("no measurement %s in %s.json" % (key, test))
        return None
    return metrics[test][key]


def summarise(metrics, thresholds, checks, problems):
    """The headline measurements, each checked against its bar; a missing measurement is a problem too."""
    def value(test, key):
        return measurement(metrics, test, key, problems)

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
        "outOfMemoryOutcome": value(OOM_METRICS, "outOfMemoryOutcome"),
        "outOfMemoryJobEnd": value(OOM_METRICS, "outcome"),
        "outOfMemoryTextureNeedMB": value(OOM_METRICS, "textureNeedMB"),
        "outOfMemoryDeviceVramMB": value(OOM_METRICS, "deviceVramMB"),
        "outOfMemoryRendererMessage": value(OOM_METRICS, "rendererMessage"),
        "outOfMemoryControllerMessage": value(OOM_METRICS, "controllerMessage"),
        "outOfMemoryNextRender": value(OOM_METRICS, "nextRender"),
        "outOfMemoryTexturesReduced": value(OOM_METRICS, "texturesReducedCount"),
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
    # AC-09-2: a clear out-of-memory message, a detected renderer exit, or a render with textures shrunk to fit
    if s["outOfMemoryOutcome"] is not None and s["outOfMemoryOutcome"] not in OUT_OF_MEMORY_OUTCOMES:
        problems.append("AC-09-2: the out-of-memory package ended with %s (%s), not one of %s"
                        % (s["outOfMemoryOutcome"], s["outOfMemoryJobEnd"], ", ".join(OUT_OF_MEMORY_OUTCOMES)))
    if s["outOfMemoryOutcome"] == "fitted" and not (s["outOfMemoryTexturesReduced"] or 0) > 0:
        problems.append("AC-09-2: a fitted render needs shrunk textures, texturesReduced.count is %s"
                        % s["outOfMemoryTexturesReduced"])
    next_render_done(s["outOfMemoryNextRender"], problems)
    fits_stop(metrics, thresholds, checks, s, problems)
    return s


def fits_stop(metrics, thresholds, checks, s, problems):
    """AC-07-1 at the largest size that fits, read by size (Suhayb, 25 Dec 2026, docs/decisions.md): ``stopping``
    within TH-05 up to ``checks.stopTh05MaxPixels``; above it within the client's halt deadline, as StopLargeWinTest
    recorded it (``stoppingBar_s``). At any size the job is never killed and ends stopped."""
    size = measurement(metrics, FITS_METRICS, "size", problems)
    stop = measurement(metrics, FITS_METRICS, "stop", problems)
    if size is None or stop is None:
        return
    width, height = (int(n) for n in size.split("x"))
    if width * height <= checks["stopTh05MaxPixels"]:
        bar, limit = "TH-05", thresholds["TH-05"]
    else:
        bar, limit = "halt deadline", measurement(metrics, FITS_METRICS, "stoppingBar_s", problems)
    measured = stop.get("stop_to_stopping_s")
    s.update(fitsSize=size, fitsStopToStopping_s=measured, fitsStoppingBar=bar, fitsStoppingBar_s=limit)
    if stop.get("outcome") != "DONE (stopped)" or stop.get("sameRendererProcess") is not True:
        problems.append("AC-07-1: the stop at %s was killed or did not end stopped: %s, same renderer %s"
                        % (size, stop.get("outcome"), stop.get("sameRendererProcess")))
    if measured is None:
        problems.append("AC-07-1: the stop at %s got no stopping" % size)
    elif limit is not None and not measured <= limit:
        problems.append("AC-07-1: stop to stopping at %s was %s s, the bar (%s) is %s s" % (size, measured, bar, limit))


def next_render_done(outcome, problems):
    if outcome is not None and not str(outcome).startswith("DONE"):
        problems.append("AC-09-2: the next render ended with %s" % outcome)


def summarise_driver_fail(metrics, problems):
    """BL-027, the run with the memory check off: the GPU's out-of-memory reaches the dialog, and the next render
    works."""
    s = {key: measurement(metrics, OOM_METRICS, key, problems)
         for key in ("outOfMemoryOutcome", "memory", "vramCheckOff", "rendererMessage", "nextRender")}
    if s["vramCheckOff"] is not None and s["vramCheckOff"] is not True:
        problems.append("BL-027: the test ran with vramCheckOff %s: the renderer's check was on" % s["vramCheckOff"])
    if s["outOfMemoryOutcome"] is not None and s["outOfMemoryOutcome"] != "out-of-memory":
        problems.append("BL-027: with the check off the job ended %s, not out-of-memory (is Prefer No Sysmem Fallback "
                        "set for the renderer's python.exe?)" % s["outOfMemoryOutcome"])
    elif s["memory"] is not None and s["memory"] != "gpu":
        problems.append("BL-027: the out-of-memory was memory: %s, not gpu (%s)" % (s["memory"], s["rendererMessage"]))
    next_render_done(s["nextRender"], problems)
    return s


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--cold", action="store_true",
                        help="also time a cold and a warm render with empty caches of their own (AC-04-3)")
    choice.add_argument("--golden", action="store_true",
                        help="instead of the M3 classes, render the required golden homes through GPU Photo, "
                             "each one twice (M5; first load and reused second render checked, AC-40-1, AC-40-2)")
    choice.add_argument("--driver-fail", action="store_true",
                        help="only OutOfMemoryWinTest, with the renderer's memory check off (BL-027; needs the driver "
                             "setting Prefer No Sysmem Fallback)")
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

    if args.golden:
        report["golden"], report["classes"][GOLDEN_CLASS], report["tests"] = golden_check(checks, problems)
        report["ok"] = not problems
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report["ok"] else 1

    report["hog"] = hog_package(jobs, problems)
    metrics = {}
    for name in ("OutOfMemoryWinTest",) if args.driver_fail else CLASSES:
        properties = {HOG_PROPERTY: report["hog"]["folder"]} if name == "OutOfMemoryWinTest" else {}
        if args.driver_fail:
            properties[CHECK_OFF_PROPERTY] = "true"
        run, found = run_class(name, properties)
        report["classes"][name] = run
        metrics.update(found)
        if run["exitCode"] != 0:
            problems.append("%s failed (exit code %d): %s" % (name, run["exitCode"], run["summary"] or "no summary"))
    report["measurements"] = (summarise_driver_fail(metrics, problems) if args.driver_fail
                              else summarise(metrics, thresholds, checks, problems))
    report["tests"] = metrics

    if args.cold:
        report["cold"] = cold_check(local, renderer, jobs, threshold_seconds(configured["TH-03"]), problems)

    report["ok"] = not problems
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
