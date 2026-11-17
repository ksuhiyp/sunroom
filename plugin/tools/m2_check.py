# SPDX-License-Identifier: GPL-2.0-or-later
"""Milestone M2: export, validate and render the required golden homes (AC-10-1, AC-10-2, AC-11-1).

    .venv/bin/python plugin/tools/m2_check.py [--no-export]

1. Export: ``windows_test.sh --select SceneExporterWinTest`` first, for Review Focus 1: its home "Maison d'été"
   is exported into a folder ``jöb Ω 1``, copied to ``plugin/build/test-packages/jöb Ω 1/``. Then
   ``windows_test.sh --select GoldenExportWinTest`` runs in SH3D's own Java on Windows (``-Xmx2048m``, Review
   Focus 4). Each scene that ``golden/scenes.json`` marks ``required`` is read, exported at 1024 x 768, preset
   ``draft``, and checked against the geometry rules (AC-10-1, AC-10-2). The packages land in
   ``plugin/build/windows-out/golden/<id>/`` with ``export-metrics.json`` (export time, heap peak, triangles,
   point lights). The golden run replaces ``plugin/build/windows-out``, not ``build/test-packages``, hence the order.
   ``--no-export`` skips this step and uses the packages already there.
2. Validate: ``validate_package.py`` on the packages: glTF validator errors at most TH-14
   (``config/thresholds.json``), the schema, the hash (AC-10-1).
3. Render: one at a time, each golden package is copied to ``%LOCALAPPDATA%\\Sunroom\\jobs\\m2-<id>\\`` and the
   Review Focus 1 package to ``...\\jobs\\m2-jöb Ω 1\\``, and rendered there by the installed Windows renderer
   (``sunroom-render.cmd render <json> --preset draft``, CLAUDE.md "Render a scene"); ``final.png`` and
   ``renderer.log`` are copied back next to the package.

Prints one JSON report on stdout (progress goes to stderr; ``reviewFocus1`` holds the non-ASCII package). Exit 0
when every required scene and the Review Focus 1 package exported, validated and rendered to ``done``; 1 otherwise.
Needs the golden scenes (``python3 golden/fetch.py``), the validator
(``npm ci --prefix plugin/tools/gltf-validator``) and the renderer installed on Windows
(``render-core/tools/install_windows.sh``).
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
PLUGIN = TOOLS.parent
REPO = PLUGIN.parent
SCENE_LIST = REPO / "golden" / "scenes.json"
THRESHOLDS = REPO / "config" / "thresholds.json"
GOLDEN_OUT = PLUGIN / "build" / "windows-out" / "golden"
WINDOWS_TEST = TOOLS / "windows_test.sh"
VALIDATE = TOOLS / "validate_package.py"
TEST_CLASS = "GoldenExportWinTest"
# Review Focus 1: the package SceneExporterWinTest exports into a non-ASCII folder, rendered in a non-ASCII job
# folder. Not win_e2e.py's "jöb Ω 1", which that tool clears on every run.
NON_ASCII_CLASS = "SceneExporterWinTest"
NON_ASCII_PACKAGE = PLUGIN / "build" / "test-packages" / "jöb Ω 1"
NON_ASCII_JOB = "m2-jöb Ω 1"
GRADLE_JDK = Path.home() / ".local" / "opt" / "jdk-21.0.13+9"  # Gradle's JDK (CLAUDE.md, Commands)
ERROR_LIMIT_ID = "TH-14"  # glTF validator errors allowed
PRESET = "draft"
PACKAGE_FILES = ("scene.glb", "scene.sh3d_render.json")
METRICS = "export-metrics.json"
COPIED_BACK = ("final.png", "renderer.log")
# The tool's own limits, far above what a run takes: the exports take minutes, a draft render well under one.
EXPORT_TIMEOUT_S = 1800
RENDER_TIMEOUT_S = 900


def log(message):
    print("m2_check: " + message, file=sys.stderr, flush=True)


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


def required_scenes():
    with SCENE_LIST.open(encoding="utf-8") as f:
        return [scene for scene in json.load(f)["scenes"] if scene.get("required")]


def allowed_validator_errors():
    with THRESHOLDS.open(encoding="utf-8") as f:
        return json.load(f)["thresholds"][ERROR_LIMIT_ID]["value"]


# ---- 1. export ----

def export(test_class):
    """Runs one windowsTest class on Windows; returns its exit code and the runner's summary line."""
    env = dict(os.environ)
    env.setdefault("JAVA_HOME", str(GRADLE_JDK))
    log("exporting in SH3D's Java (%s)" % test_class)
    run = subprocess.run([str(WINDOWS_TEST), "--select", test_class, "--timeout", str(EXPORT_TIMEOUT_S)],
                         env=env, stdout=subprocess.PIPE, text=True, stdin=subprocess.DEVNULL)
    return {"exitCode": run.returncode, "summary": run.stdout.strip()}


# ---- 2. validate ----

def validate(folders):
    """validate_package.py's report per package folder (by folder name)."""
    if not folders:
        return {}
    log("validating %d packages" % len(folders))
    run = subprocess.run([sys.executable, str(VALIDATE)] + [str(f) for f in folders],
                         capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL)
    reports = {}
    for line in run.stdout.splitlines():
        report = json.loads(line)
        reports[Path(report["package"]).name] = report
    if run.returncode not in (0, 1) or len(reports) != len(folders):
        raise RuntimeError("validate_package.py exited %d: %s" % (run.returncode, run.stderr.strip()))
    return reports


# ---- 3. render ----

def kill_windows_processes(marker):
    """Kills, with their children, the Windows processes whose command line holds ``marker`` (a job's JSON path)."""
    # $PID: the query's own PowerShell, whose command line holds the marker too.
    pids = powershell("Get-CimInstance Win32_Process | Where-Object { $_.ProcessId -ne $PID -and $_.CommandLine -and "
                      "$_.CommandLine.Contains('%s') } | ForEach-Object { $_.ProcessId }" % marker.replace("'", "''")).split()
    for pid in pids:
        subprocess.run(["taskkill.exe", "/T", "/F", "/PID", pid], capture_output=True, cwd="/mnt/c")


def render(job_name, package, renderer, jobs):
    """Renders one package in the job folder ``job_name`` on the Windows disk; returns what the renderer reported."""
    job = jobs / job_name
    if job.exists():
        shutil.rmtree(job)
    job.mkdir(parents=True)
    for name in PACKAGE_FILES:
        shutil.copyfile(package / name, job / name)
    scene_json = windows_path(job / PACKAGE_FILES[1])
    log("rendering %s in %s" % (package.name, windows_path(job)))
    start = time.monotonic()
    # `call` keeps cmd.exe from splitting a command path that holds an `&`; cwd /mnt/c, as cmd.exe cannot start in
    # a \\wsl.localhost folder.
    process = subprocess.Popen(["cmd.exe", "/c", "call", renderer, "render", scene_json, "--preset", PRESET],
                               cwd="/mnt/c", stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    timed_out = False
    try:
        out, err = process.communicate(timeout=RENDER_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        timed_out = True
        kill_windows_processes(scene_json)   # ending the WSL relay alone would leave python.exe rendering
        process.kill()
        out, err = process.communicate()
    seconds = time.monotonic() - start

    events = []
    for line in out.decode("utf-8", "replace").splitlines():
        try:
            events.append(json.loads(line))
        except ValueError:
            events.append({"type": "unparseable", "line": line})
    last = events[-1] if events else {}
    result = {"status": "timeout" if timed_out else last.get("type", "no output"), "render_s": round(seconds, 2),
              "exitCode": process.returncode, "job": windows_path(job)}
    if last.get("type") == "done":
        for key in ("device", "deviceName", "samples", "stopped", "times", "vramPeakMB", "notes"):
            result[key] = last.get(key)
    else:
        result["last"] = last
        result["stderr"] = err.decode("utf-8", "replace").strip()[-2000:]
    for name in COPIED_BACK:
        if (job / name).is_file():
            shutil.copyfile(job / name, package / name)
            result[name] = os.path.relpath(package / name, REPO)
    return result


# ---- the report ----

def check(name, entry, package, validation, renderer, jobs, job_name, allowed_errors, problems):
    """Adds a package's validation and render to ``entry``; what fails goes to ``problems`` under ``name``."""
    renamed = {"ok": "validationOk", "problems": "validationProblems"}
    for key in ("ok", "validatorErrors", "validatorWarnings", "validatorInfos", "validatorHints",
                "validatorErrorCodes", "validatorWarningCodes", "validatorNotes", "schemaValid", "hashOk",
                "problems"):
        entry[renamed.get(key, key)] = validation.get(key)
    if not validation["ok"] or (validation.get("validatorErrors") or 0) > allowed_errors:
        problems.append("%s: validation failed: %s" % (name, "; ".join(validation["problems"])))

    if wsl_path(renderer).is_file():
        entry["render"] = render(job_name, package, renderer, jobs)
        if entry["render"]["status"] != "done":
            problems.append("%s: the render ended with %s" % (name, entry["render"]["status"]))
        elif "final.png" not in entry["render"]:
            problems.append("%s: no final.png" % name)


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--no-export", action="store_true",
                        help="use the packages already in plugin/build/windows-out/golden/")
    args = parser.parse_args(argv)

    allowed_errors = allowed_validator_errors()
    scenes = required_scenes()
    problems = []
    report = {"ok": False, "thresholds": {ERROR_LIMIT_ID: allowed_errors}, "scenes": [], "problems": problems}

    non_ascii = {"package": os.path.relpath(NON_ASCII_PACKAGE, REPO)}
    report["reviewFocus1"] = non_ascii
    if not args.no_export:
        shutil.rmtree(NON_ASCII_PACKAGE, ignore_errors=True)   # never render a package an earlier run left
        non_ascii["export"] = export(NON_ASCII_CLASS)
        report["export"] = export(TEST_CLASS)
        for test_class, run in ((NON_ASCII_CLASS, non_ascii["export"]), (TEST_CLASS, report["export"])):
            if run["exitCode"] != 0:
                problems.append("%s failed (exit code %d): %s" % (test_class, run["exitCode"],
                                                                    run["summary"] or "no summary"))

    packages = [GOLDEN_OUT / scene["id"] for scene in scenes]
    exported = [p for p in packages + [NON_ASCII_PACKAGE] if all((p / name).is_file() for name in PACKAGE_FILES)]
    validations = validate(exported)

    local = powershell("[Console]::Out.Write($env:LOCALAPPDATA)")
    renderer = local + "\\Sunroom\\renderer\\sunroom-render.cmd"
    jobs = wsl_path(local + "\\Sunroom\\jobs")
    if not wsl_path(renderer).is_file():
        problems.append("no renderer at %s: run render-core/tools/install_windows.sh" % renderer)

    for scene, package in zip(scenes, packages):
        entry = {"id": scene["id"], "file": scene["file"]}
        report["scenes"].append(entry)
        if package not in exported:
            problems.append("%s: no package in %s" % (scene["id"], package))
            continue
        metrics_file = package / METRICS
        if metrics_file.is_file():
            metrics = json.loads(metrics_file.read_text(encoding="utf-8"))
            entry.update({k: v for k, v in metrics.items() if k not in ("id", "file")})
        else:
            problems.append("%s: no %s" % (scene["id"], METRICS))

        check(scene["id"], entry, package, validations[package.name], renderer, jobs, "m2-" + scene["id"],
              allowed_errors, problems)

    if NON_ASCII_PACKAGE in exported:
        check("Review Focus 1", non_ascii, NON_ASCII_PACKAGE, validations[NON_ASCII_PACKAGE.name], renderer, jobs,
              NON_ASCII_JOB, allowed_errors, problems)
    else:
        problems.append("Review Focus 1: no package in %s" % NON_ASCII_PACKAGE)

    report["ok"] = not problems
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
