# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Suhayb.
"""Phase 2's gate in one command (BL-005, AC-24-1; Phase 2 Plan 8, spec 2026-12-03 §6.1, §6.8).

    render-core/.venv/bin/python plugin/tools/gate_check.py [--run NAME] [--from STEP] [--only STEP,...]
        [--previous RUN] [--gate FOLDER] [--no-sunflow ID,...]

Runs the gate's steps in order, each an existing tool called as its Commands row in CLAUDE.md does: preflight, build,
windows-tests, packages, renders, calibration-packages, calibration-renders, marks, checks, look-pages, page. Writes
its own folder ``%LOCALAPPDATA%\\Sunroom\\compare\\gate-[NAME-]<yyyyMMdd-HHmmss>\\`` (never ``jobs\\``): ``gate.json``
(each step's status, parts, exits, seconds, attempts, logs and output folders, written after every step), ``logs\\``,
``windows\\<CLASS>\\`` (each Windows test's JUnit results), the tools' JSON (``summary.json``,
``summary-previous.json``, ``lens.json``, ``denoise.json``, ``m3-golden.json``, ``win_e2e.json``), ``previous\\`` (the
previous run's case folders as symlinks, without a case whose home changed), ``jobs\\`` (win_e2e's job), then
``rollup.json``, ``gate.html``, ``questions.json`` and ``fails.md`` (``gate_page.py``), reading ``verdicts.json`` when
there is one.

A step's status: ``pass``; ``flake`` (a known flake of ``config/gate-flakes.json`` failed and passed on its one rerun);
``fail-recorded`` (the tool ran and its output says something failed: the gate goes on and the page shows it);
``error`` (the tool gave no output: a crash, a timeout, no JSON; the gate stops there). Without ``--from`` or ``--only``
a new gate folder is made; with them the newest ``gate-*`` folder holding a ``gate.json`` (or ``--gate``) is resumed:
``--from STEP`` (or, with neither, the first step not done) reruns that step afresh and every step after it, reusing the
outputs of the steps before it; ``--only page`` rebuilds the page after the verdicts. Exit 0 when every step that ran
ended pass, flake or fail-recorded, else 1.

The eye-verdict page (Plan 9): ``look-pages`` also runs ``verdict_page.py`` (part ``verdict_page``, writing
``look/verdicts.html``) once ``eye_questions.json`` exists, and ``page`` then asks the eye rules in one question that
points at it; ``build`` also runs ``node --test plugin/tools/test_verdict_page_js.mjs`` (part ``node``).
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

import gate_page

REPO = Path(__file__).resolve().parents[2]
STEPS = gate_page.GATE_STEPS
MIN_RENDERER = "0.15.1"  # 0.15.1 the renderer the plugin pins and installs (P3-6, ruling R-t13a, 29 Dec 2026): GPU Photo 0.9.0 refuses an older one of its own folder; 0.15.0 the pinned one before it (P3-5, 27 Dec 2026); 0.13.0 stopping, finishing, too-large and the texture plan (P3-3, 24 Dec 2026); 0.12.0 a double-sided coated material is coated on both faces (MT1, P2-10 Task 6b, 14 Dec 2026); 0.11.2 the reference luminance re-measured on the cited sun turbidity 2.8 (13 Dec 2026); the window view's exposure and the glass's reflection (EX2, MT7, Plan 9, 12 Dec 2026); 0.10.0 the white point by day (BL-158), 0.9.0 the settings review's (BL-135)
PLUGIN_VERSION = "0.9.1"  # 0.9.1 ready to announce: Open in viewer, the LuxCoreRender credit (P3-7, 30 Dec 2026); 0.9.0 the public release: where to send the support file, plain words (P3-6, BL-205); 0.8.0 GPU Photo installs its own renderer (P3-5, 27 Dec 2026); 0.7.0 crash, VRAM and SH3D's own memory: images held at display size, Save… from final.png (P3-3, 24 Dec 2026); 0.6.0 GPU photos at points of view (P3-2, 22 Dec 2026); 0.5.0 GPU Photo's dialog: Custom minutes, proportions, date and time, Support file… (P3-1, 22 Dec 2026); 0.4.3 the sun's turbidity is the cited clear sky's, sky.sunTurbidity (BL-165); 0.4.2 flagged window glass (EX2)
DEFAULT_PREVIOUS = "20261129-231803"  # Plan 7's comparison run (renderer 0.8.0, 18 cases; spec §9 item 7)
DEFAULT_PREVIOUS_RENDERER = "0.8.0"
FLAKES = REPO / "config" / "gate-flakes.json"
JDK = Path.home() / ".local" / "opt" / "jdk-21.0.13+9"  # Gradle runs on Temurin 21 (CLAUDE.md, Build and test plugin)
PYTEST_FILES = ("render-core/tests", "plugin/tools/test_compare.py", "plugin/tools/test_readme_pairs.py",
                "plugin/tools/test_look_pages.py",
                "plugin/tools/test_lamp_views.py", "plugin/tools/test_gate_page.py", "plugin/tools/test_gate_check.py",
                "plugin/tools/test_freeze_home.py", "plugin/tools/test_eye_questions.py",
                "plugin/tools/test_subject_check.py", "plugin/tools/test_verdict_page.py",
                "plugin/tools/test_settings_ledger.py", "plugin/tools/test_delta_e.py",
                "plugin/tools/test_settings_review.py", "plugin/tools/test_hue_sweep.py",
                "plugin/tools/test_wb_pairs.py", "plugin/tools/test_light_groups_report.py",
                "plugin/tools/test_sky_arms.py", "plugin/tools/test_validate_package.py",
                "plugin/tools/test_window_figures.py", "plugin/tools/test_m3_check.py",
                "plugin/tools/test_release_check.py", "plugin/tools/test_licences.py",
                "plugin/tools/test_publish_release.py")
NODE_TEST = "plugin/tools/test_verdict_page_js.mjs"  # the verdict page's answer state (`node --test`)
WINDOWS_CLASSES = ("AlignmentWinTest", "SunShadowWinTest", "GpuPhotoWinTest")
CHECK_PARTS = ("lens", "denoise", "m3-golden", "win_e2e")
DONE = ("pass", "flake", "fail-recorded")
HOUR = 3600


@dataclass
class Done:
    exit: int
    stdout: str
    seconds: float


Execute = Callable[..., Done]  # (argv, log, timeout_s, stdin=None) -> Done


class StepError(Exception):
    """A step that could not end: its one-line message names the problem and the fix."""


@dataclass
class Context:
    gate: Path
    repo: Path
    execute: Execute
    previous: Path | None
    no_sunflow: tuple = ()
    record: dict = field(default_factory=dict)
    local: Path | None = None  # %LOCALAPPDATA% as a WSL path
    appdata: Path | None = None  # %APPDATA% as a WSL path
    to_windows: Callable[[Path], str] | None = None

    @property
    def python(self) -> Path:
        return self.repo / "render-core" / ".venv" / "bin" / "python"


def real_execute(argv, log: Path, timeout: int, stdin: str | None = None) -> Done:
    """Runs `argv` with its stdout captured and stderr appended to `log` (the stdout follows it there)."""
    log.parent.mkdir(parents=True, exist_ok=True)
    start = time.monotonic()
    cwd = "/mnt/c" if str(argv[0]).lower().endswith(".exe") else REPO  # a Windows program from a Windows folder
    with open(log, "ab") as err:
        err.write(f"$ {' '.join(map(str, argv))}\n".encode("utf-8"))
        err.flush()
        try:
            run = subprocess.run([str(a) for a in argv], input=None if stdin is None else stdin.encode("utf-8"),
                                 stdout=subprocess.PIPE, stderr=err, timeout=timeout, cwd=cwd,
                                 stdin=subprocess.DEVNULL if stdin is None else None)
            code, out = run.returncode, run.stdout.decode("utf-8", errors="replace")
        except subprocess.TimeoutExpired as expired:
            code, out = 124, (expired.stdout or b"").decode("utf-8", errors="replace")
        err.write(out.encode("utf-8"))
    return Done(code, out, round(time.monotonic() - start, 1))


# ---- gate.json ----

def load_record(gate: Path) -> dict:
    return json.loads((Path(gate) / "gate.json").read_text(encoding="utf-8"))


def save_record(ctx: Context) -> None:
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=ctx.gate, delete=False, suffix=".tmp") as file:
        file.write(json.dumps(ctx.record, indent=2, ensure_ascii=False) + "\n")
    os.replace(file.name, ctx.gate / "gate.json")


def newest_gate(compare_root: Path) -> Path | None:
    """The newest `gate-*` folder of `compare_root` that holds a gate.json (by its time stamp), or None."""
    gates = [p for p in Path(compare_root).glob("gate-*") if (p / "gate.json").is_file()
             and re.search(r"\d{8}-\d{6}$", p.name)]
    return max(gates, key=lambda p: p.name[-15:]) if gates else None


def parse_json(stdout: str):
    """A tool's JSON on stdout: the whole of it, or from the first line that starts an object; None without one."""
    try:
        return json.loads(stdout)
    except ValueError:
        pass
    lines = stdout.splitlines()
    for index, line in enumerate(lines):
        if line.startswith("{"):
            try:
                return json.loads("\n".join(lines[index:]))
            except ValueError:
                continue
    return None


def _version(text: str) -> tuple:
    return tuple(int(n) for n in re.findall(r"\d+", text)[:3])


def _flakes() -> list[dict]:
    return json.loads(FLAKES.read_text(encoding="utf-8"))["flakes"]


def _rel(ctx: Context, path: Path) -> str:
    return os.path.relpath(path, ctx.gate)


def _combine(statuses) -> str:
    statuses = list(statuses)
    for status in ("error", "fail-recorded", "flake"):
        if status in statuses:
            return status
    return "pass"


# ---- parts ----

def _exit_status(done: Done, recorded=(1,)) -> str:
    return "pass" if done.exit == 0 else "fail-recorded" if done.exit in recorded else "error"


def run_part(ctx: Context, entry: dict, part: str, argv: list, timeout: int, judge: Callable,
             rerun: Callable | None = None, stdin: str | None = None):
    """Runs one part of a step: `judge(done)` gives (status, payload, notes); a `fail-recorded` whose `rerun(payload)`
    gives an argv (every failure a listed flake) runs once more: a pass then is `flake`. Records the part in `entry`
    and returns the payload of its last attempt; an `error` raises StepError."""
    step = entry["id"]
    log = ctx.gate / "logs" / f"{step}-{part}.log"
    done = ctx.execute(argv, log, timeout, stdin=stdin)
    status, payload, notes = judge(done)
    record = {"exit": done.exit, "seconds": done.seconds, "attempts": [done.exit], "log": _rel(ctx, log),
              "status": status, **notes}
    again = rerun(payload, notes) if rerun and status == "fail-recorded" else None
    if again:
        second = ctx.execute(again, log, timeout, stdin=stdin)
        status2, payload2, notes2 = judge(second)
        record["attempts"].append(second.exit)
        record["seconds"] = round(record["seconds"] + second.seconds, 1)
        record["rerun"] = {"argv": [str(a) for a in again], **notes2}
        if status2 == "pass":
            record["status"], payload = "flake", payload2
        elif status2 == "error":
            record["status"] = "error"
    entry["parts"][part] = record
    if record["status"] == "error":
        raise StepError(notes.get("error") or f"{step}:{part} exited {done.exit} without its output: see "
                                               f"{record['log']}")
    return payload


def judge_exit(done: Done):
    return _exit_status(done), None, ({} if done.exit in (0, 1) else {"error": f"exit {done.exit}"})


def judge_json(done: Done):
    data = parse_json(done.stdout)
    if data is None:
        return "error", None, {"error": f"exit {done.exit} and no JSON on stdout"}
    return _exit_status(done), data, {}


def _junit_failures(path: Path) -> list[str] | None:
    if not path.is_file():
        return None
    failed = []
    for case in ET.parse(path).iter("testcase"):
        if case.find("failure") is not None or case.find("error") is not None:
            failed.append(f"{case.get('classname')}::{case.get('name')}")
    return failed


# ---- the steps ----

def _to_wsl(text: str) -> Path:
    match = re.match(r"^([A-Za-z]):[\\/](.*)$", text)
    if match:
        return Path("/mnt") / match.group(1).lower() / match.group(2).replace("\\", "/")
    return Path(text)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as file:
        for block in iter(lambda: file.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _homes(ctx: Context) -> list[tuple[str, Path, str, str]]:
    """(id, file, declared sha256, the fix) of every required golden home and every local home."""
    golden = ctx.repo / "golden"
    homes = [(s["id"], golden / "scenes" / s["file"], s["sha256"], "run python3 golden/fetch.py")
             for s in json.loads((golden / "scenes.json").read_text(encoding="utf-8"))["scenes"] if s.get("required")]
    local = golden / "local-scenes.json"
    if local.is_file():
        homes += [(s["id"], _to_wsl(s["file"]), s["sha256"],
                   f"freeze the home and register it: plugin/tools/freeze_home.py freeze <file> --id {s['id']}")
                  for s in json.loads(local.read_text(encoding="utf-8"))["scenes"]]
    return homes


def _previous_renderer(ctx: Context) -> str | None:
    previous = Path(ctx.previous)
    for gate in previous.parent.glob("gate-*"):
        try:
            record = load_record(gate)
        except (OSError, ValueError):
            continue
        if record.get("steps", {}).get("renders", {}).get("outputs", {}).get("run") == str(previous):
            return record.get("renderer")
    return DEFAULT_PREVIOUS_RENDERER if previous.name == DEFAULT_PREVIOUS else None


def _previous_folder(ctx: Context, hashes: set) -> list[str]:
    """GATE/previous: a symlink to each case folder of the previous run (a folder holding gpu/final.npz; a comparison
    run's `gpu/` holds no case.json, since compare.py copies every package file but it there), leaving out a case whose
    home hash, from its case.json or its report.json entry (`homeSha256`, recorded since Plan 8), is no longer any
    home's; with no hash recorded, a case of the local homes file is left out (its content changes as Suhayb works on
    it), a golden case (pinned by scenes.json's SHA-256, which preflight checks) is linked. Returns the ids left out."""
    folder = ctx.gate / "previous"
    if folder.exists():
        for link in folder.iterdir():
            link.unlink()  # symlinks only: never into the previous run
        folder.rmdir()
    folder.mkdir()
    report = _read_json(Path(ctx.previous) / "report.json").get("cases", {})
    gate_homes = _previous_gate_homes(ctx)
    local_ids = {entry.get("id") for entry in _read_json(ctx.repo / "golden" / "local-scenes.json").get("scenes", [])}
    left_out = []
    for case in sorted(Path(ctx.previous).iterdir()):
        if not case.is_dir() or not (case / "gpu" / "final.npz").is_file():
            continue
        home = (_read_json(case / "case.json").get("homeSha256")
                or (report.get(case.name) or {}).get("homeSha256") or gate_homes.get(case.name))
        if (home is not None and home not in hashes) or (home is None and case.name in local_ids):
            left_out.append(case.name)
            continue
        (folder / case.name).symlink_to(case.resolve(), target_is_directory=True)
    return left_out


def _previous_gate_homes(ctx: Context) -> dict:
    """The home hashes preflight recorded in the gate whose renders made the previous run ({} when none did): a run
    made before report.json recorded `homeSha256` (the dry run's) is still checked home by home (final review I5)."""
    for gate in Path(ctx.previous).parent.glob("gate-*"):
        if gate == ctx.gate:
            continue
        record = _read_json(gate / "gate.json")
        if record.get("steps", {}).get("renders", {}).get("outputs", {}).get("run") == str(ctx.previous):
            return record.get("homes", {})
    return {}


def _read_json(path: Path) -> dict:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def step_preflight(ctx: Context, entry: dict) -> str:
    renderer = ctx.local / "Sunroom" / "renderer" / "sunroom-render.cmd"
    hello = run_part(ctx, entry, "renderer", ["cmd.exe", "/c", "call", ctx.to_windows(renderer)], 300, judge_hello,
                     stdin=json.dumps({"type": "bye"}) + "\n")
    version = hello.get("renderer", "")
    if not version or _version(version) < _version(MIN_RENDERER):
        raise StepError(f"the installed renderer is {version or 'unknown'}, the gate needs {MIN_RENDERER} or later "
                        "(step renders uses render --dark-glow): run render-core/tools/install_windows.sh "
                        "(close Sweet Home 3D first)")
    plugins = ctx.appdata / "eTeks" / "Sweet Home 3D" / "plugins"
    files = sorted(p.name for p in plugins.glob("Sunroom-*.sh3p"))
    if len(files) != 1:
        raise StepError(f"the plugins folder {plugins} holds {', '.join(files) or 'no Sunroom plugin'}: "
                        + (f"remove every file but Sunroom-{PLUGIN_VERSION}.sh3p" if files
                           else f"install Sunroom-{PLUGIN_VERSION}.sh3p")
                        + " with Sweet Home 3D closed (CLAUDE.md, Install plugin locally)")
    with zipfile.ZipFile(plugins / files[0]) as sh3p:
        properties = sh3p.read("ApplicationPlugin.properties").decode("iso-8859-1")
    plugin = (re.search(r"^version\s*=\s*(\S+)", properties, re.M) or [None, None])[1]
    if plugin != PLUGIN_VERSION:
        raise StepError(f"{files[0]} is plugin {plugin}, the gate judges {PLUGIN_VERSION}: install "
                        f"Sunroom-{PLUGIN_VERSION}.sh3p with Sweet Home 3D closed")
    hashes, homes = set(), {}
    for home_id, path, declared, fix in _homes(ctx):
        if not path.is_file() or _sha256(path) != declared:
            raise StepError(f"{home_id}: {path} is {'missing' if not path.is_file() else 'not the home its entry names'}"
                            f" (sha256 {declared}): {fix}")
        hashes.add(declared)
        homes[home_id] = declared
    gpu = run_part(ctx, entry, "gpu", ["nvidia-smi.exe", "--query-gpu=name,driver_version,memory.total",
                                       "--format=csv,noheader"], 60, judge_text)
    commit = run_part(ctx, entry, "commit", ["git", "-C", ctx.repo, "rev-parse", "--short", "HEAD"], 60, judge_text)
    if ctx.previous is None or not Path(ctx.previous).is_dir():
        raise StepError(f"the previous run {ctx.previous} is not a folder: give --previous RUN")
    left_out = _previous_folder(ctx, hashes)
    ctx.record.update(homes=homes, renderer=version, plugin=plugin, gpu=gpu, commit=commit, previous=str(ctx.previous),
                      previousRenderer=_previous_renderer(ctx))
    entry["outputs"] = {"renderer": version, "plugin": plugin, "gpu": gpu, "previous": str(ctx.previous),
                        "previousFolder": _rel(ctx, ctx.gate / "previous"), "leftOut": left_out}
    return _combine(p["status"] for p in entry["parts"].values())


def judge_hello(done: Done):
    for line in done.stdout.splitlines():
        try:
            message = json.loads(line)
        except ValueError:
            continue
        if isinstance(message, dict) and message.get("type") == "hello":
            return "pass", message, {}
    return "error", None, {"error": "the installed renderer did not say hello: run render-core/tools/"
                                    "install_windows.sh (close Sweet Home 3D first)"}


def judge_text(done: Done):
    if done.exit != 0:
        return "error", None, {"error": f"exit {done.exit}"}
    return "pass", done.stdout.strip(), {}


def find_node() -> str:
    """`node` as `validate_package.py` finds it (PATH, else the newest under ~/.nvm/versions/node/); a StepError naming
    the problem when there is none."""
    import validate_package
    try:
        return validate_package.find_node()
    except RuntimeError as error:
        raise StepError(f"{error} (the build step runs `node --test {NODE_TEST}`)") from error


def step_build(ctx: Context, entry: dict) -> str:
    node = find_node()  # before Gradle's long build
    run_part(ctx, entry, "gradle", ["env", f"JAVA_HOME={JDK}", ctx.repo / "plugin" / "gradlew", "-p",
                                    ctx.repo / "plugin", "build"], 2 * HOUR, judge_exit)
    junit, rerun_xml = ctx.gate / "pytest.xml", ctx.gate / "pytest-rerun.xml"
    base = [ctx.python, "-m", "pytest", "-q", *[ctx.repo / f for f in PYTEST_FILES]]
    listed = [f["test"] for f in _flakes() if f["step"] == "build" and f["part"] == "pytest"]

    xml_files = iter((junit, rerun_xml))  # the first run's JUnit XML, then the rerun's

    def judge(done: Done):
        xml = next(xml_files)
        failed = _junit_failures(xml)
        if failed is None:
            return "error", None, {"error": f"pytest exited {done.exit} without {xml.name}"}
        if done.exit == 0:
            return "pass", failed, {}
        if done.exit == 1:
            return "fail-recorded", failed, {"failed": failed}
        return "error", failed, {"error": f"pytest exited {done.exit}"}

    def rerun(failed, notes):
        """`-k` on the listed flakes when every failure is one of them; else no rerun."""
        matched = [next((f for f in listed if f in name), None) for name in failed]
        if not failed or None in matched:
            return None
        rerun_xml.unlink(missing_ok=True)
        return base + ["-k", " or ".join(dict.fromkeys(matched)), f"--junitxml={rerun_xml}"]

    junit.unlink(missing_ok=True)
    run_part(ctx, entry, "pytest", base + [f"--junitxml={junit}"], 2 * HOUR, judge, rerun=rerun)
    run_part(ctx, entry, "node", [node, "--test", ctx.repo / NODE_TEST], 600, judge_exit)
    return _combine(p["status"] for p in entry["parts"].values())


def _windows_test(ctx: Context, entry: dict, cls: str, part: str, properties=(), timeout=HOUR) -> None:
    argv = ["bash", ctx.repo / "plugin" / "tools" / "windows_test.sh", "--select", cls, "--timeout", str(timeout),
            *properties]
    try:
        run_part(ctx, entry, part, argv, timeout + 600, judge_windows)
    finally:
        results = ctx.repo / "plugin" / "build" / "test-results" / "windowsTest"
        if results.is_dir():
            target = ctx.gate / "windows" / part
            shutil.rmtree(target, ignore_errors=True)
            shutil.copytree(results, target)


def judge_windows(done: Done):
    """windows_test.sh: 0 passed, 1 a test failed (recorded); 2 no test found, 124 or 137 timed out: an error."""
    if done.exit in (0, 1):
        return _exit_status(done), None, {}
    return "error", None, {"error": f"windows_test.sh exited {done.exit} (2: no test found; 124, 137: timed out)"}


def step_windows_tests(ctx: Context, entry: dict) -> str:
    for cls in WINDOWS_CLASSES:
        _windows_test(ctx, entry, cls, cls)
    return _combine(p["status"] for p in entry["parts"].values())


def step_packages(ctx: Context, entry: dict) -> str:
    properties = [f"-Dsunroom.compare.noSunflow={','.join(ctx.no_sunflow)}"] if ctx.no_sunflow else []
    _windows_test(ctx, entry, "ComparisonWinTest", "ComparisonWinTest", properties)
    return _combine(p["status"] for p in entry["parts"].values())


def step_calibration_packages(ctx: Context, entry: dict) -> str:
    _windows_test(ctx, entry, "ComparisonWinTest", "ComparisonWinTest-calibration", ["-Dsunroom.calibration=true"])
    return _combine(p["status"] for p in entry["parts"].values())


def _compare(ctx: Context, entry: dict, extra=()) -> dict:
    data = run_part(ctx, entry, "compare", [ctx.python, ctx.repo / "plugin" / "tools" / "compare.py", *extra],
                    6 * HOUR, judge_json)
    if not data.get("runFolderWsl"):
        raise StepError("compare.py gave no runFolderWsl: see " + entry["parts"]["compare"]["log"])
    return data


def step_renders(ctx: Context, entry: dict) -> str:
    data = _compare(ctx, entry)
    entry["outputs"] = {"run": data["runFolderWsl"], "runWindows": data.get("runFolder"),
                        "missingReferences": data.get("missingReferences", [])}
    return _combine(p["status"] for p in entry["parts"].values())


def step_calibration_renders(ctx: Context, entry: dict) -> str:
    """compare.py --calibration exits 0 when a ratio or a lamp patch misses its bar (it fails only on a case it could
    not compare), so its JSON is read (spec §6.1): `ratios` holds the ratio table's misses, `lamp` TH-50's."""
    data = _compare(ctx, entry, ["--calibration"])
    calibration = data.get("calibration") or {}
    for part, key in (("ratios", "missed"), ("lamp", "lampMissed")):
        missed = list(calibration.get(key) or [])
        entry["parts"][part] = {"status": "fail-recorded" if missed else "pass", "missed": missed,
                                "log": entry["parts"]["compare"]["log"]}
    entry["outputs"] = {"calibration": data["runFolderWsl"], "calibrationWindows": data.get("runFolder")}
    return _combine(p["status"] for p in entry["parts"].values())


def _output(ctx: Context, step: str, key: str) -> str:
    value = ctx.record.get("steps", {}).get(step, {}).get("outputs", {}).get(key)
    if not value:
        raise StepError(f"no {key} from step {step}: run it first (gate_check.py --from {step})")
    return value


def _save_json(ctx: Context, name: str, data) -> None:
    (ctx.gate / name).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def step_marks(ctx: Context, entry: dict) -> str:
    run, compare = _output(ctx, "renders", "run"), ctx.repo / "plugin" / "tools" / "compare.py"
    summary = run_part(ctx, entry, "summary", [ctx.python, compare, "--summary", run, "--previous",
                                               ctx.gate / "previous"], HOUR, judge_json)
    _save_json(ctx, "summary.json", summary)
    previous = run_part(ctx, entry, "summary-previous", [ctx.python, compare, "--summary", ctx.record["previous"]],
                        HOUR, judge_json)
    _save_json(ctx, "summary-previous.json", previous)
    entry["outputs"] = {"summary": "summary.json", "summaryPrevious": "summary-previous.json",
                        "failed": summary.get("failed", [])}
    return _combine(p["status"] for p in entry["parts"].values())


def step_checks(ctx: Context, entry: dict) -> str:
    listed = [f["check"] for f in _flakes() if f["step"] == "checks" and f["part"] == "win_e2e"]
    jobs = ctx.gate / "jobs"
    jobs.mkdir(exist_ok=True)
    renderer_python = ctx.local / "Sunroom" / "renderer" / "python" / "python.exe"
    run = ctx.record.get("steps", {}).get("renders", {}).get("outputs", {}).get("run")

    def e2e_rerun(data, notes):
        failed = [name for name, ok in (data or {}).get("checks", {}).items() if ok is not True]
        return argv["win_e2e"] if failed and all(name in listed for name in failed) else None

    argv = {"lens": [renderer_python, ctx.to_windows(ctx.repo / "render-core" / "tools" / "lens_check.py"),
                     "--device", "gpu"],
            "denoise": [ctx.python, ctx.repo / "render-core" / "tools" / "denoise_check.py"]
            + (["--run", run] if run else []),
            "m3-golden": [ctx.python, ctx.repo / "plugin" / "tools" / "m3_check.py", "--golden"],
            "win_e2e": [ctx.python, ctx.repo / "render-core" / "tools" / "win_e2e.py", "--jobs", ctx.to_windows(jobs)]}
    for part in CHECK_PARTS:
        data = run_part(ctx, entry, part, argv[part], 3 * HOUR, judge_json,
                        rerun=e2e_rerun if part == "win_e2e" else None)
        _save_json(ctx, f"{part}.json", data)
    entry["outputs"] = {part: f"{part}.json" for part in CHECK_PARTS}
    return _combine(p["status"] for p in entry["parts"].values())


def _bank_path() -> Path:
    """The eye-verdict question bank's file (`eye_questions.BANK`), read when called so a test can point it elsewhere."""
    import eye_questions
    return eye_questions.BANK


def step_look_pages(ctx: Context, entry: dict) -> str:
    run = _output(ctx, "renders", "run")
    argv = [ctx.python, ctx.repo / "plugin" / "tools" / "look_pages.py", run, "--previous", ctx.gate / "previous"]
    if ctx.record.get("previousRenderer"):
        argv += ["--previous-renderer", ctx.record["previousRenderer"]]
    calibration = ctx.record.get("steps", {}).get("calibration-renders", {}).get("outputs", {}).get("calibration")
    if calibration:
        argv += ["--also", calibration]
    run_part(ctx, entry, "look_pages", argv, HOUR, judge_exit)
    entry["outputs"] = {"look": str(Path(run) / "look")}
    bank = _bank_path()
    if bank.is_file():
        page = [ctx.python, ctx.repo / "plugin" / "tools" / "verdict_page.py", run, "--previous", ctx.gate / "previous"]
        if ctx.record.get("previousRenderer"):
            page += ["--previous-renderer", ctx.record["previousRenderer"]]
        run_part(ctx, entry, "verdict_page", page, HOUR, judge_exit)  # exit 1: an invalid bank or a failed subject box
        entry["outputs"]["verdicts"] = str(Path(run) / "look" / "verdicts.html")
    else:
        entry["parts"]["verdict_page"] = {"status": "pass", "skipped": True,
                                          "note": f"skipped: {bank.name} does not exist, so no verdicts.html"}
    return _combine(p["status"] for p in entry["parts"].values())


def _read(path: Path, default=None):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else default


def _previous_rollup(ctx: Context) -> dict | None:
    """The roll-up of the gate run whose comparison run is this gate's previous run, for "changed"."""
    for gate in Path(ctx.gate).parent.glob("gate-*"):
        if gate == ctx.gate:
            continue
        record = _read(gate / "gate.json", {})
        if record.get("steps", {}).get("renders", {}).get("outputs", {}).get("run") == ctx.record.get("previous"):
            return _read(gate / "rollup.json")
    return None


def _eye_bank(ctx: Context, entry: dict) -> dict | None:
    """The question bank the page's questions are built from, or None (recorded in the step's outputs as `eyeBank`:
    `used`; `missing` while the bank is not written; `invalid: <first line>` when it fails its validation, which the
    look-pages step has recorded too; `no verdicts.html` when neither the page that step recorded nor
    `<run>/look/verdicts.html` exists (it failed, or the file is gone), so the eye-round never points at a page that does
    not exist). The page is still written, its eye questions asked
    one by one as before."""
    import eye_questions
    path = _bank_path()
    if not path.is_file():
        entry["outputs"]["eyeBank"] = "missing"
        return None
    try:
        bank = eye_questions.load_bank(path)
    except ValueError as error:
        entry["outputs"]["eyeBank"] = f"invalid: {str(error).splitlines()[0] if str(error) else 'no reason given'}"
        return None
    steps = ctx.record.get("steps", {})
    written = steps.get("look-pages", {}).get("outputs", {}).get("verdicts")
    run = steps.get("renders", {}).get("outputs", {}).get("run")
    in_run = bool(run) and (Path(run) / "look" / "verdicts.html").is_file()  # built by hand or by an older gate
    if not ((written and Path(written).is_file()) or in_run):
        entry["outputs"]["eyeBank"] = "no verdicts.html"
        return None
    entry["outputs"]["eyeBank"] = "used"
    return bank


def step_page(ctx: Context, entry: dict) -> str:
    import look_pages
    run = ctx.record.get("steps", {}).get("renders", {}).get("outputs", {}).get("run")
    tools = {f"checks:{part}": _read(ctx.gate / f"{part}.json") for part in CHECK_PARTS
             if (ctx.gate / f"{part}.json").is_file()}
    criteria = _read(gate_page.CRITERIA)
    rendered = set(_read(Path(run) / "report.json", {}).get("cases", {})) if run else set()
    tools["pack"] = {"missing": [case for case in criteria.get("pack", []) if case not in rendered]}
    calibration = ctx.record.get("steps", {}).get("calibration-renders", {}).get("outputs", {}).get("calibration")
    tools["lampRows"] = _read(Path(calibration) / "calibration.json", {}).get("lampRows", []) if calibration else []
    if calibration:  # a lamp mark's evidence, from the gate folder (gate_page.LAMP_EVIDENCE without it)
        tools["lampEvidence"] = os.path.relpath(Path(calibration) / "calibration.json", ctx.gate).replace(os.sep, "/")
    rollup = gate_page.roll_up(
        ctx.record, _read(ctx.gate / "summary.json", {"checks": {}, "failed": []}),
        _read(ctx.gate / "summary-previous.json"), gate_page.load_ledger(),
        criteria, look_pages.parse_rules((REPO / "docs" / "look-rules.md").read_text(encoding="utf-8")),
        _read(Path(look_pages.__file__).with_name("look_crops.json")), _read(ctx.gate / "verdicts.json", {}),
        tools, _previous_rollup(ctx))
    _save_json(ctx, "rollup.json", rollup)
    run_rel = os.path.relpath(run, ctx.gate).replace(os.sep, "/") if run else "."
    bank = _eye_bank(ctx, entry)
    gate_page.write_gate(ctx.gate, rollup, run_rel, ctx.record.get("run", ctx.gate.name), bank)
    entry["outputs"].update(page="gate.html", questions="questions.json", fails="fails.md", counts=rollup["counts"],
                            eyeFails=rollup["eyeFails"])
    return "pass"


STEP_FUNCTIONS = {"preflight": step_preflight, "build": step_build, "windows-tests": step_windows_tests,
                  "packages": step_packages, "renders": step_renders,
                  "calibration-packages": step_calibration_packages, "calibration-renders": step_calibration_renders,
                  "marks": step_marks, "checks": step_checks, "look-pages": step_look_pages, "page": step_page}


# A render step renders what its packages step left in windows_test.sh's compare folder, which the next
# ComparisonWinTest overwrites: it never runs without them (final review I1).
PACKAGES_OF = {"renders": "packages", "calibration-renders": "calibration-packages"}
# The steps that read a step's output (`--only S` drops their records, so the page never shows figures made from what
# S replaced; final review I2).
READERS = {"preflight": ("marks", "look-pages"), "packages": ("renders",), "renders": ("marks", "checks", "look-pages"),
           "calibration-packages": ("calibration-renders",), "calibration-renders": ("look-pages",)}


def _readers(steps) -> set:
    found, todo = set(), list(steps)
    while todo:
        for reader in READERS.get(todo.pop(), ()):
            if reader not in found:
                found.add(reader)
                todo.append(reader)
    return found


def run_gate(ctx: Context, start: str | None = None, only: tuple = ()) -> int:
    """Runs the steps in order from `start` (by default the first step not done), or only `only`; each step starts
    afresh (its earlier record replaced) and so does every step after `start`. Writes gate.json after every step."""
    record = ctx.record
    record.setdefault("run", ctx.gate.name)
    record.setdefault("started", datetime.now().isoformat(timespec="seconds"))
    record.setdefault("noSunflow", list(ctx.no_sunflow))
    steps = record.setdefault("steps", {})
    if only:
        only = set(only) | {PACKAGES_OF[step] for step in only if step in PACKAGES_OF}
        todo = [step for step in STEPS if step in only]
        for step in _readers(todo) - set(todo):
            steps.pop(step, None)
    else:
        # an explicit --from a render step rebuilds its packages; resuming a render step that stopped does not, since
        # nothing ran after its packages
        start = PACKAGES_OF.get(start, start) if start else next(
            (s for s in STEPS if steps.get(s, {}).get("status") not in DONE), None)
        if start is None:
            return 0
        todo = list(STEPS[STEPS.index(start):])
        for step in todo:
            steps.pop(step, None)
    for step in todo:
        steps.pop(step, None)
        entry = {"id": step, "status": "running", "parts": {}, "outputs": {}}
        steps[step] = entry
        # gate.json keeps STEPS order whatever order steps were run in
        record["steps"] = {s: steps[s] for s in STEPS if s in steps}
        steps = record["steps"]
        started = time.monotonic()
        try:
            entry["status"] = STEP_FUNCTIONS[step](ctx, entry)
        except StepError as error:
            entry["status"], entry["error"] = "error", str(error)
        entry["seconds"] = round(time.monotonic() - started, 1)
        save_record(ctx)
        print(json.dumps({"step": step, "status": entry["status"], "seconds": entry["seconds"],
                          **({"error": entry["error"]} if "error" in entry else {})}, ensure_ascii=False),
              flush=True)
        if entry["status"] == "error":
            return 1
    return 0


def main(argv=None) -> int:
    import compare
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--run", help="a name for the gate folder: gate-NAME-<time>")
    parser.add_argument("--from", dest="start", choices=STEPS, help="resume the newest gate folder from this step")
    parser.add_argument("--only", help="run only these steps (comma separated) in the newest gate folder")
    parser.add_argument("--previous", help="the previous comparison run (a name under compare\\ or a path)")
    parser.add_argument("--gate", help="the gate folder to resume (default: the newest gate-* holding a gate.json)")
    parser.add_argument("--no-sunflow", default="", help="cases exported without a SunFlow reference (comma ids)")
    args = parser.parse_args(argv)
    only = tuple(s.strip() for s in (args.only or "").split(",") if s.strip())
    unknown = [s for s in only if s not in STEPS]
    if unknown:
        parser.error(f"unknown step {', '.join(unknown)}; the steps are {', '.join(STEPS)}")
    local = compare.wsl_path(compare.powershell("[Console]::Out.Write($env:LOCALAPPDATA)"))
    appdata = compare.wsl_path(compare.powershell("[Console]::Out.Write($env:APPDATA)"))
    root = local / "Sunroom" / "compare"
    if args.start or only:
        gate = _to_wsl(args.gate) if args.gate else newest_gate(root)
        if gate is None or not (gate / "gate.json").is_file():
            parser.error(f"no gate folder with a gate.json to resume in {root}")
        record = load_record(gate)
    else:
        gate = root / ("gate-" + (f"{args.run}-" if args.run else "") + time.strftime("%Y%m%d-%H%M%S"))
        gate.mkdir(parents=True)
        record = {}
    if args.previous:
        previous = _to_wsl(args.previous) if ("\\" in args.previous or "/" in args.previous) else root / args.previous
    elif record.get("previous"):
        previous = Path(record["previous"])
    else:
        earlier = [g for g in root.glob("gate-*") if g != gate and (g / "gate.json").is_file()]
        runs = [(g.name[-15:], load_record(g)["steps"]["renders"]["outputs"]["run"]) for g in earlier
                if load_record(g).get("steps", {}).get("renders", {}).get("status") in ("pass", "flake",
                                                                                         "fail-recorded")]
        previous = Path(max(runs)[1]) if runs else root / DEFAULT_PREVIOUS
    no_sunflow = tuple(s for s in args.no_sunflow.split(",") if s) or tuple(record.get("noSunflow", ()))
    print(json.dumps({"gate": str(gate), "gateWindows": compare.windows_path(gate), "previous": str(previous)},
                     ensure_ascii=False), flush=True)
    ctx = Context(gate=gate, repo=REPO, execute=real_execute, previous=previous, no_sunflow=no_sunflow, record=record,
                  local=local, appdata=appdata, to_windows=compare.windows_path)
    return run_gate(ctx, args.start, only)


if __name__ == "__main__":
    sys.exit(main())
