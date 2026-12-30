# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Suhayb.
"""The gate command (BL-005, AC-24-1; Phase 2 Plan 8, spec 2026-12-03 §6.1, §6.8): the steps in order, gate.json,
the resume rule, the flakes rerun once, the preflight's refusals and the previous run's folder, all with a fake
`Execute` that records each argv and answers as the tool would."""
import json
import os
import zipfile

import pytest
from pathlib import Path

import eye_questions
import gate_check
from gate_check import Done

HELLO = {"type": "hello", "protocol": 1, "renderer": "0.15.1", "luxcore": "2.10.1", "devices": [], "notes": []}


class Fake:
    """An Execute: records (argv, log, timeout); `answers` maps a key (see `key`) to a list of Done or callables
    taking argv, used in turn (the last one repeats)."""

    def __init__(self, ctx_holder, **answers):
        self.calls, self.answers, self.ctx_holder = [], answers, ctx_holder

    def __call__(self, argv, log, timeout, stdin=None):
        self.calls.append(argv)
        key = gate_check_key(argv)
        answers = self.answers.get(key)
        if answers is None:
            return default_answer(key, argv, self.ctx_holder["ctx"])
        answer = answers.pop(0) if len(answers) > 1 else answers[0]
        return answer(argv) if callable(answer) else answer


def gate_check_key(argv):
    """Which tool an argv runs, from its program and script names (never from a folder in a path)."""
    names = [str(a).replace("\\", "/").rsplit("/", 1)[-1] for a in argv]
    text = " ".join(names)
    if "pytest" in names:
        return "pytest"
    if names[0] == "node":
        return "node"
    for name in ("sunroom-render.cmd", "nvidia-smi", "rev-parse", "gradlew", "lens_check", "denoise_check",
                 "m3_check", "win_e2e", "look_pages", "verdict_page"):
        if name in text:
            return name.replace("-", "_").replace(".", "_")
    if "windows_test.sh" in text:
        select = argv[argv.index("--select") + 1]
        return select + ("_calibration" if "-Dsunroom.calibration=true" in argv else "")
    if "compare.py" in text:
        if "--summary" in argv:
            return "summary"
        return "calibration_renders" if "--calibration" in argv else "renders"
    raise AssertionError(f"unexpected argv {argv}")


def default_answer(key, argv, ctx):
    if key == "sunroom_render_cmd":
        return Done(0, json.dumps(HELLO) + "\n" + json.dumps({"type": "bye"}) + "\n", 1.0)
    if key == "nvidia_smi":
        return Done(0, "NVIDIA GeForce RTX 3070 Ti, 621.01, 8192 MiB\n", 0.1)
    if key == "rev_parse":
        return Done(0, "abc1234\n", 0.1)
    if key == "renders":
        run = ctx.local / "Sunroom" / "compare" / f"run-{len(ctx_calls(ctx)) - 1}"
        run.mkdir(parents=True, exist_ok=True)
        return Done(0, json.dumps({"runFolder": "C:\\run", "runFolderWsl": str(run), "cases": {}}), 5.0)
    if key == "calibration_renders":
        run = ctx.local / "Sunroom" / "compare" / "calib-run"
        run.mkdir(parents=True, exist_ok=True)
        return Done(0, json.dumps({"runFolderWsl": str(run), "cases": {}, "calibration": {"missed": []}}), 5.0)
    if key == "summary":
        return Done(0, json.dumps({"checks": {}, "failed": []}), 1.0)
    if key in ("lens_check", "denoise_check", "m3_check", "win_e2e"):
        return Done(0, json.dumps({"ok": True, "checks": {}}), 1.0)
    if key == "pytest":
        junit(argv, [])
    if key == "verdict_page":  # the page it writes, in the run folder it was given
        page = Path(argv[2]) / "look" / "verdicts.html"
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text("<html></html>", encoding="utf-8")
    return Done(0, "", 1.0)


def ctx_calls(ctx):
    return ctx.execute.calls


def junit(argv, failures):
    """Writes the JUnit XML pytest would write for `--junitxml=PATH`, with `failures` failing."""
    path = next(a.split("=", 1)[1] for a in argv if str(a).startswith("--junitxml="))
    cases = "".join(f'<testcase classname="tests.test_x" name="{name}"><failure message="x"/></testcase>'
                    for name in failures) + '<testcase classname="tests.test_x" name="test_ok"/>'
    with open(path, "w", encoding="utf-8") as file:
        file.write(f'<?xml version="1.0"?><testsuites><testsuite name="pytest">{cases}</testsuite></testsuites>')


def pytest_failing(*names):
    def answer(argv):
        junit(argv, list(names))
        return Done(1 if names else 0, "", 1.0)
    return answer


@pytest.fixture(autouse=True)
def no_bank_and_a_fake_node(tmp_path, monkeypatch):
    """The gate runs the same whether or not the repo already holds `eye_questions.json`, and on a machine without
    node: a test that wants the bank or node's absence says so."""
    monkeypatch.setattr(eye_questions, "BANK", tmp_path / "no-bank" / "eye_questions.json")
    monkeypatch.setattr(gate_check, "find_node", lambda: "node")


def make_plugin(plugins, name="Sunroom-0.9.1.sh3p", version="0.9.1"):
    plugins.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(plugins / name, "w") as sh3p:
        sh3p.writestr("ApplicationPlugin.properties", f"id=Sunroom\nversion={version}\n")


@pytest.fixture
def setup(tmp_path):
    repo = tmp_path / "repo"
    (repo / "golden" / "scenes").mkdir(parents=True)
    (repo / "golden" / "scenes" / "home.sh3d").write_bytes(b"a home")
    import hashlib
    digest = hashlib.sha256(b"a home").hexdigest()
    (repo / "golden" / "scenes.json").write_text(json.dumps({"scenes": [
        {"id": "home", "file": "home.sh3d", "sha256": digest, "required": True}]}), encoding="utf-8")
    (repo / "golden" / "local-scenes.json").write_text(json.dumps({"scenes": []}), encoding="utf-8")
    local, appdata = tmp_path / "local", tmp_path / "appdata"
    make_plugin(appdata / "eTeks" / "Sweet Home 3D" / "plugins")
    previous = local / "Sunroom" / "compare" / "20261129-231803"
    for case in ("home", "home-night"):
        (previous / case / "gpu").mkdir(parents=True)
        (previous / case / "gpu" / "final.npz").write_bytes(b"npz")
        (previous / case / "case.json").write_text(json.dumps({"id": case, "homeSha256": digest}), encoding="utf-8")
    gate = local / "Sunroom" / "compare" / "gate-test-20261204-010203"
    gate.mkdir(parents=True)
    holder = {}

    def make(**answers):
        fake = Fake(holder, **answers)
        ctx = gate_check.Context(gate=gate, repo=repo, execute=fake, previous=previous, no_sunflow=(), record={},
                                 local=local, appdata=appdata, to_windows=lambda p: "C:\\win\\" + p.name)
        holder["ctx"] = ctx
        return ctx
    return make


def keys(ctx):
    return [gate_check_key(argv) for argv in ctx.execute.calls]


def test_BL_005_the_steps_run_in_the_spec_order_and_renders_follow_their_windows_test(setup):
    ctx = setup()
    assert gate_check.run_gate(ctx) == 0
    order = keys(ctx)
    assert order.index("gradlew") < order.index("pytest") < order.index("AlignmentWinTest")
    assert order[order.index("ComparisonWinTest") + 1] == "renders"
    assert order[order.index("ComparisonWinTest_calibration") + 1] == "calibration_renders"
    assert order.index("renders") < order.index("ComparisonWinTest_calibration")
    assert order.index("calibration_renders") < order.index("summary") < order.index("lens_check")
    assert order[-1] == "look_pages"
    record = json.loads((ctx.gate / "gate.json").read_text(encoding="utf-8"))
    assert list(record["steps"]) == list(gate_check.STEPS)
    assert all(step["status"] == "pass" for step in record["steps"].values())
    assert record["commit"] == "abc1234"
    assert record["steps"]["renders"]["outputs"]["run"].endswith("run-" + str(order.index("renders")))
    assert (ctx.gate / "gate.html").is_file()
    assert gate_check.STEPS == ("preflight", "build", "windows-tests", "packages", "renders", "calibration-packages",
                                "calibration-renders", "marks", "checks", "look-pages", "page")


def test_BL_005_a_resume_from_a_failed_step_reuses_the_earlier_outputs_and_reruns_that_step(setup):
    ctx = setup(renders=[Done(3, "Traceback: the GPU job crashed", 2.0)])
    assert gate_check.run_gate(ctx) == 1
    record = json.loads((ctx.gate / "gate.json").read_text(encoding="utf-8"))
    assert record["steps"]["renders"]["status"] == "error"
    assert "calibration-packages" not in record["steps"]
    first_calls = len(ctx.execute.calls)

    resumed = setup()
    resumed.record = gate_check.load_record(ctx.gate)
    assert gate_check.run_gate(resumed) == 0
    order = keys(resumed)
    assert order[0] == "renders"  # packages is not run again
    assert "ComparisonWinTest" not in order and "gradlew" not in order
    record = json.loads((ctx.gate / "gate.json").read_text(encoding="utf-8"))
    assert record["steps"]["packages"]["status"] == "pass"
    assert record["steps"]["renders"]["status"] == "pass"
    assert record["steps"]["renders"]["parts"]["compare"]["attempts"] == [0]
    assert record["steps"]["renders"]["outputs"]["run"].endswith("run-0")
    assert first_calls > 0


def test_BL_005_only_page_rebuilds_the_page_without_running_a_tool(setup):
    ctx = setup()
    gate_check.run_gate(ctx)
    (ctx.gate / "gate.html").unlink()
    again = setup()
    again.record = gate_check.load_record(ctx.gate)
    assert gate_check.run_gate(again, only=("page",)) == 0
    assert again.execute.calls == []
    assert (ctx.gate / "gate.html").is_file()


def test_BL_005_a_summary_that_exits_1_with_json_is_recorded_and_the_gate_goes_on(setup):
    failed = Done(1, json.dumps({"checks": {"tm5:x": {"value": 1, "bar": [2, 25], "pass": False}},
                                 "failed": ["tm5:x"]}), 1.0)
    ctx = setup(summary=[failed])
    assert gate_check.run_gate(ctx) == 0
    record = gate_check.load_record(ctx.gate)
    assert record["steps"]["marks"]["status"] == "fail-recorded"
    assert "look_pages" in keys(ctx)
    assert json.loads((ctx.gate / "summary.json").read_text(encoding="utf-8"))["failed"] == ["tm5:x"]


def test_BL_005_a_tool_with_no_json_stops_the_gate(setup):
    ctx = setup(lens_check=[Done(1, "", 1.0)])
    assert gate_check.run_gate(ctx) == 1
    record = gate_check.load_record(ctx.gate)
    assert record["steps"]["checks"]["status"] == "error"
    assert "look_pages" not in keys(ctx)


def test_BL_005_a_listed_flake_is_rerun_once_and_shows_as_flake(setup):
    ctx = setup(pytest=[pytest_failing("test_the_sphere_is_not_seen[gpu]"), pytest_failing()])
    assert gate_check.run_gate(ctx, only=("build",)) == 0
    pytest_calls = [argv for argv in ctx.execute.calls if gate_check_key(argv) == "pytest"]
    assert len(pytest_calls) == 2
    assert "-k" in pytest_calls[1] and "the_sphere_is_not_seen" in pytest_calls[1][pytest_calls[1].index("-k") + 1]
    assert "-k" not in pytest_calls[0]
    part = gate_check.load_record(ctx.gate)["steps"]["build"]["parts"]["pytest"]
    assert part["status"] == "flake" and part["attempts"] == [1, 0]
    assert gate_check.load_record(ctx.gate)["steps"]["build"]["status"] == "flake"


def test_BL_005_an_unlisted_failure_is_not_rerun(setup):
    ctx = setup(pytest=[pytest_failing("test_the_sphere_is_not_seen", "test_something_broke")])
    gate_check.run_gate(ctx, only=("build",))
    assert keys(ctx).count("pytest") == 1
    part = gate_check.load_record(ctx.gate)["steps"]["build"]["parts"]["pytest"]
    assert part["status"] == "fail-recorded" and part["attempts"] == [1]
    assert part["failed"] == ["tests.test_x::test_the_sphere_is_not_seen", "tests.test_x::test_something_broke"]


def test_BL_005_a_flake_failing_twice_is_a_failure(setup):
    ctx = setup(pytest=[pytest_failing("test_the_sphere_is_not_seen")])
    gate_check.run_gate(ctx, only=("build",))
    part = gate_check.load_record(ctx.gate)["steps"]["build"]["parts"]["pytest"]
    assert part["status"] == "fail-recorded" and part["attempts"] == [1, 1]


def test_BL_005_a_win_e2e_frame_gap_is_a_listed_flake(setup):
    gap = Done(1, json.dumps({"ok": False, "checks": {"frameGaps": False, "hello": True}}), 1.0)
    fine = Done(0, json.dumps({"ok": True, "checks": {"frameGaps": True, "hello": True}}), 1.0)
    ctx = setup(win_e2e=[gap, fine])
    assert gate_check.run_gate(ctx, only=("checks",)) == 0
    part = gate_check.load_record(ctx.gate)["steps"]["checks"]["parts"]["win_e2e"]
    assert part["status"] == "flake" and part["attempts"] == [1, 0]
    other = setup(win_e2e=[Done(1, json.dumps({"ok": False, "checks": {"stopLatency": False}}), 1.0)])
    gate_check.run_gate(other, only=("checks",))
    assert keys(other).count("win_e2e") == 1
    assert gate_check.load_record(other.gate)["steps"]["checks"]["parts"]["win_e2e"]["status"] == "fail-recorded"


def test_BL_005_preflight_refuses_an_old_renderer_and_two_plugin_files(setup):
    old = dict(HELLO, renderer="0.8.0")
    ctx = setup(sunroom_render_cmd=[Done(0, json.dumps(old) + "\n", 1.0)])
    assert gate_check.run_gate(ctx) == 1
    step = gate_check.load_record(ctx.gate)["steps"]["preflight"]
    assert step["status"] == "error"
    assert "0.8.0" in step["error"] and "install_windows.sh" in step["error"]
    assert keys(ctx).count("gradlew") == 0


def test_BL_135_preflight_refuses_a_renderer_older_than_the_accepted_figures(setup):
    """The gate judges renderer 0.15.1 (P3-6, 29 Dec 2026): 0.9.0 is refused (numerically, not as a string:
    "0.15.1" < "0.9.0" as text), and so are 0.10.4 and 0.11.2."""
    old = dict(HELLO, renderer="0.9.0")
    ctx = setup(sunroom_render_cmd=[Done(0, json.dumps(old) + "\n", 1.0)])
    assert gate_check.run_gate(ctx) == 1
    step = gate_check.load_record(ctx.gate)["steps"]["preflight"]
    assert step["status"] == "error" and "0.9.0" in step["error"] and "0.15.1" in step["error"]

    newer_but_old = setup(sunroom_render_cmd=[Done(0, json.dumps(dict(HELLO, renderer="0.10.4")) + "\n", 1.0)])
    assert gate_check.run_gate(newer_but_old) == 1
    step = gate_check.load_record(newer_but_old.gate)["steps"]["preflight"]
    assert step["status"] == "error" and "0.10.4" in step["error"] and "0.15.1" in step["error"]

    last = setup(sunroom_render_cmd=[Done(0, json.dumps(dict(HELLO, renderer="0.11.2")) + "\n", 1.0)])
    assert gate_check.run_gate(last) == 1
    step = gate_check.load_record(last.gate)["steps"]["preflight"]
    assert step["status"] == "error" and "0.11.2" in step["error"] and "0.15.1" in step["error"]

    twice = setup()
    make_plugin(twice.appdata / "eTeks" / "Sweet Home 3D" / "plugins", "Sunroom-0.3.0.sh3p", "0.3.0")
    assert gate_check.run_gate(twice) == 1
    error = gate_check.load_record(twice.gate)["steps"]["preflight"]["error"]
    assert "Sunroom-0.3.0.sh3p" in error and "Sunroom-0.9.1.sh3p" in error and "remove" in error.lower()


def test_preflight_needs_renderer_0_15_1_and_plugin_0_9_1(setup):
    """P3-7: the gate judges plugin 0.9.1 and the renderer it installs, 0.15.1 at least (ruling R-t13a); renderer
    0.15.0 and plugins 0.8.0 and 0.9.0 are refused, 0.15.1 and 0.9.1 pass."""
    assert gate_check.MIN_RENDERER == "0.15.1" and gate_check.PLUGIN_VERSION == "0.9.1"
    previous = setup(sunroom_render_cmd=[Done(0, json.dumps(dict(HELLO, renderer="0.15.0")) + "\n", 1.0)])
    assert gate_check.run_gate(previous, only=("preflight",)) == 1
    error = gate_check.load_record(previous.gate)["steps"]["preflight"]["error"]
    assert "0.15.0" in error and "0.15.1" in error

    old_plugin = setup()
    plugins = old_plugin.appdata / "eTeks" / "Sweet Home 3D" / "plugins"
    (plugins / "Sunroom-0.9.1.sh3p").unlink()
    for version in ("0.8.0", "0.9.0"):
        make_plugin(plugins, f"Sunroom-{version}.sh3p", version)
        assert gate_check.run_gate(old_plugin, only=("preflight",)) == 1
        error = gate_check.load_record(old_plugin.gate)["steps"]["preflight"]["error"]
        assert f"plugin {version}" in error and "Sunroom-0.9.1.sh3p" in error
        (plugins / f"Sunroom-{version}.sh3p").unlink()   # the fixture's folders are shared by its contexts

    make_plugin(plugins)
    current = setup(sunroom_render_cmd=[Done(0, json.dumps(dict(HELLO, renderer="0.15.1")) + "\n", 1.0)])
    assert gate_check.run_gate(current, only=("preflight",)) == 0
    assert gate_check.load_record(current.gate)["steps"]["preflight"]["status"] == "pass"


def test_BL_005_preflight_refuses_a_golden_home_whose_hash_differs(setup):
    ctx = setup()
    (ctx.repo / "golden" / "scenes" / "home.sh3d").write_bytes(b"another home")
    assert gate_check.run_gate(ctx) == 1
    error = gate_check.load_record(ctx.gate)["steps"]["preflight"]["error"]
    assert "home" in error and "fetch.py" in error


def test_BL_006_the_previous_run_folder_leaves_out_a_case_whose_home_changed(setup):
    ctx = setup()
    (ctx.previous / "rent-A9" / "gpu").mkdir(parents=True)
    (ctx.previous / "rent-A9" / "gpu" / "final.npz").write_bytes(b"npz")
    (ctx.previous / "rent-A9" / "case.json").write_text(json.dumps({"id": "rent-A9", "homeSha256": "a" * 64}),
                                                        encoding="utf-8")
    local = ctx.repo / "golden" / "local-scenes.json"
    frozen = ctx.repo / "frozen.sh3d"
    frozen.write_bytes(b"rent A9 now")
    import hashlib
    local.write_text(json.dumps({"scenes": [{"id": "rent-A9", "file": str(frozen), "required": True,
                                             "sha256": hashlib.sha256(b"rent A9 now").hexdigest()}]}),
                     encoding="utf-8")
    assert gate_check.run_gate(ctx, only=("preflight",)) == 0
    folder = ctx.gate / "previous"
    assert sorted(p.name for p in folder.iterdir()) == ["home", "home-night"]
    assert all(p.is_symlink() and p.resolve() == (ctx.previous / p.name).resolve() for p in folder.iterdir())
    record = gate_check.load_record(ctx.gate)
    assert record["previous"] == str(ctx.previous)
    assert record["steps"]["preflight"]["outputs"]["leftOut"] == ["rent-A9"]
    assert record["previousRenderer"] == "0.8.0"


def test_BL_005_win_e2e_writes_to_the_gate_folder(setup):
    ctx = setup()
    gate_check.run_gate(ctx, only=("checks",))
    argv = next(argv for argv in ctx.execute.calls if gate_check_key(argv) == "win_e2e")
    assert argv[argv.index("--jobs") + 1] == "C:\\win\\jobs"
    assert (ctx.gate / "jobs").is_dir()
    assert json.loads((ctx.gate / "win_e2e.json").read_text(encoding="utf-8"))["ok"] is True


def test_BL_006_no_sunflow_is_passed_to_comparison_win_test(setup):
    ctx = setup()
    ctx.no_sunflow = ("rent-A9",)
    gate_check.run_gate(ctx, only=("packages",))
    argv = ctx.execute.calls[0]
    assert "-Dsunroom.compare.noSunflow=rent-A9" in argv
    plain = setup()
    gate_check.run_gate(plain, only=("packages",))
    assert not any("noSunflow" in str(a) for a in plain.execute.calls[0])


def test_BL_005_the_newest_gate_folder_with_a_gate_json_is_resumed(tmp_path):
    compare = tmp_path / "compare"
    for name, record in (("gate-dryrun-20261204-010203", True), ("gate-20261205-010203", True),
                         ("gate-20261206-010203", False), ("20261207-010203", True)):
        (compare / name).mkdir(parents=True)
        if record:
            (compare / name / "gate.json").write_text("{}", encoding="utf-8")
    assert gate_check.newest_gate(compare).name == "gate-20261205-010203"


def test_BL_006_a_real_previous_run_has_no_case_json_and_its_cases_are_linked_by_their_images(setup):
    """A comparison run holds no case.json (compare.py copies every package file but it), only <case>/gpu/final.npz
    and report.json: the cases are linked by their images; a hash in report.json is checked; with no hash recorded, a
    case of the local homes file (its content changes as Suhayb works) is left out, a golden case (pinned by
    scenes.json's SHA-256) is linked. Found by the Plan 8 dry run: its previous folder was empty."""
    ctx = setup()
    import hashlib
    import shutil
    shutil.rmtree(ctx.previous)
    for case in ("home", "home-night", "rent-A9", "hashed", "hashed-changed"):
        (ctx.previous / case / "gpu").mkdir(parents=True)
        (ctx.previous / case / "gpu" / "final.npz").write_bytes(b"npz")
    (ctx.previous / "look").mkdir()  # the look pages: not a case
    digest = hashlib.sha256(b"a home").hexdigest()
    (ctx.previous / "report.json").write_text(json.dumps({"cases": {
        "home": {"notes": []}, "hashed": {"homeSha256": digest}, "hashed-changed": {"homeSha256": "b" * 64}}}),
        encoding="utf-8")
    frozen = ctx.repo / "frozen.sh3d"
    frozen.write_bytes(b"rent A9 now")
    (ctx.repo / "golden" / "local-scenes.json").write_text(json.dumps({"scenes": [
        {"id": "rent-A9", "file": str(frozen), "required": True,
         "sha256": hashlib.sha256(b"rent A9 now").hexdigest()}]}), encoding="utf-8")
    assert gate_check.run_gate(ctx, only=("preflight",)) == 0
    folder = ctx.gate / "previous"
    assert sorted(p.name for p in folder.iterdir()) == ["hashed", "home", "home-night"]
    left = gate_check.load_record(ctx.gate)["steps"]["preflight"]["outputs"]["leftOut"]
    assert left == ["hashed-changed", "rent-A9"]


# ---- Plan 8 final review fixes ----

def calibration_answer(**calibration):
    def answer(argv):
        return Done(0, json.dumps({"runFolderWsl": str(CALIB_RUN[0]), "cases": {},
                                   "calibration": {"missed": [], **calibration}}), 5.0)
    return answer


CALIB_RUN = [None]


def test_TH_50_a_calibration_miss_is_recorded_whatever_compare_exits(setup):
    """compare.py --calibration exits 0 when a ratio or a lamp patch misses its bar: the step reads its JSON (spec
    §6.1), so a miss is fail-recorded in its own part (final review C1)."""
    ctx = setup()
    CALIB_RUN[0] = ctx.local / "calib"
    CALIB_RUN[0].mkdir()
    ctx.execute.answers["calibration_renders"] = [calibration_answer(lampMissed=["calib-lamp-bare ceiling: +6.6 %"])]
    assert gate_check.run_gate(ctx) == 0
    step = gate_check.load_record(ctx.gate)["steps"]["calibration-renders"]
    assert step["status"] == "fail-recorded"
    assert step["parts"]["lamp"]["status"] == "fail-recorded"
    assert step["parts"]["lamp"]["missed"] == ["calib-lamp-bare ceiling: +6.6 %"]
    assert step["parts"]["ratios"]["status"] == "pass"
    ctx = setup()
    ctx.execute.answers["calibration_renders"] = [calibration_answer(missed=["ceiling sphere a/b wall: 1.3"])]
    gate_check.run_gate(ctx, only=("calibration-renders",))
    step = gate_check.load_record(ctx.gate)["steps"]["calibration-renders"]
    assert step["parts"]["ratios"]["status"] == "fail-recorded"
    assert step["parts"]["lamp"]["status"] == "pass"


def lamp_calibration(ratio):
    """A calibration run folder whose `calibration.json` holds the bare lamp's ceiling row at `ratio`, as compare.py
    --calibration writes it, and the answer of its JSON naming the miss."""
    CALIB_RUN[0].mkdir(exist_ok=True)
    row = {"home": "calib-lamp-bare", "patch": "ceiling", "on": ratio * 0.032, "off": 0.032, "ratio": ratio,
           "within": abs(ratio - 1) <= 0.05, "leftOut": ""}
    (CALIB_RUN[0] / "calibration.json").write_text(json.dumps({"rows": [], "lampRows": [row]}), encoding="utf-8")
    return calibration_answer(lampMissed=[f"calib-lamp-bare ceiling: {(ratio - 1) * 100:+.1f} %"])


def test_TH_50_the_page_judges_the_lamp_miss_by_its_calibration_json_against_the_ledger(setup):
    """The step records the tool's own result (fail-recorded); the roll-up reads the run's `calibration.json` rows and
    judges each against the ledger, which has no lamp entry since BL-190 (P2-10: the 13 Dec acceptance of 1.0692 was of
    a denoised patch mean and is void): 1.0692 fails as 1.12 does."""
    for ratio in (1.0692, 1.12):
        ctx = setup()
        CALIB_RUN[0] = ctx.local / "calib"
        ctx.execute.answers["calibration_renders"] = [lamp_calibration(ratio)]
        assert gate_check.run_gate(ctx) == 0
        record = gate_check.load_record(ctx.gate)
        assert record["steps"]["calibration-renders"]["parts"]["lamp"]["status"] == "fail-recorded"
        rollup = json.loads((ctx.gate / "rollup.json").read_text(encoding="utf-8"))
        assert next(row for row in rollup["criteria"] if row["id"] == "TH-50")["status"] == "fail"
        mark = next(row for row in rollup["marks"] if row["id"] == "lamp:calib-lamp-bare:ceiling")
        assert mark["status"] == "fail" and mark["figure"] == ratio
        assert mark["evidence"] == os.path.relpath(CALIB_RUN[0] / "calibration.json", ctx.gate).replace(os.sep, "/")
        assert "lamp:calib-lamp-bare:ceiling" in (ctx.gate / "fails.md").read_text(encoding="utf-8")


def test_BL_005_from_or_only_renders_rebuilds_its_packages_first(setup):
    """windows_test.sh's compare folder holds whatever the last ComparisonWinTest wrote (the calibration homes after a
    full run), so a render step is never rerun without its packages (final review I1)."""
    ctx = setup()
    gate_check.run_gate(ctx)
    again = setup()
    again.record = gate_check.load_record(ctx.gate)
    gate_check.run_gate(again, "renders")
    assert keys(again)[:2] == ["ComparisonWinTest", "renders"]
    again = setup()
    again.record = gate_check.load_record(ctx.gate)
    gate_check.run_gate(again, only=("calibration-renders",))
    assert keys(again) == ["ComparisonWinTest_calibration", "calibration_renders"]


def test_BL_005_only_a_step_drops_the_records_of_the_steps_that_read_it(setup):
    """--only renders leaves marks, checks and look pages made from the old run: their records are dropped, so the page
    shows them not run instead of the old run's figures (final review I2)."""
    ctx = setup()
    gate_check.run_gate(ctx)
    again = setup()
    again.record = gate_check.load_record(ctx.gate)
    gate_check.run_gate(again, only=("renders",))
    steps = gate_check.load_record(ctx.gate)["steps"]
    for step in ("marks", "checks", "look-pages"):
        assert step not in steps
    for step in ("build", "windows-tests", "calibration-packages", "calibration-renders"):
        assert steps[step]["status"] == "pass"


def test_BL_006_preflight_records_each_home_hash_and_a_later_gate_reads_them_for_a_previous_run_without_any(setup):
    """The dry run's comparison run predates report.json's homeSha256: the gate whose renders made it holds the homes'
    hashes, so rent-A9 is compared when its home is the same (final review I5)."""
    import hashlib
    import shutil
    ctx = setup()
    frozen = ctx.repo / "frozen.sh3d"
    frozen.write_bytes(b"rent A9 now")
    digest = hashlib.sha256(b"rent A9 now").hexdigest()
    (ctx.repo / "golden" / "local-scenes.json").write_text(json.dumps({"scenes": [
        {"id": "rent-A9", "file": str(frozen), "required": True, "sha256": digest}]}), encoding="utf-8")
    shutil.rmtree(ctx.previous)
    for case in ("home", "rent-A9"):
        (ctx.previous / case / "gpu").mkdir(parents=True)
        (ctx.previous / case / "gpu" / "final.npz").write_bytes(b"npz")
    earlier = ctx.gate.parent / "gate-dryrun-20261203-153937"
    earlier.mkdir()
    (earlier / "gate.json").write_text(json.dumps({"homes": {"rent-A9": digest}, "steps": {"renders": {
        "status": "pass", "outputs": {"run": str(ctx.previous)}}}}), encoding="utf-8")
    assert gate_check.run_gate(ctx, only=("preflight",)) == 0
    record = gate_check.load_record(ctx.gate)
    assert record["homes"]["rent-A9"] == digest and record["homes"]["home"] == hashlib.sha256(b"a home").hexdigest()
    assert sorted(p.name for p in (ctx.gate / "previous").iterdir()) == ["home", "rent-A9"]
    (earlier / "gate.json").write_text(json.dumps({"homes": {"rent-A9": "c" * 64}, "steps": {"renders": {
        "status": "pass", "outputs": {"run": str(ctx.previous)}}}}), encoding="utf-8")
    gate_check.run_gate(ctx, only=("preflight",))
    assert gate_check.load_record(ctx.gate)["steps"]["preflight"]["outputs"]["leftOut"] == ["rent-A9"]


def test_BL_005_the_page_step_checks_the_run_holds_every_case_of_the_pack(setup):
    """A case ComparisonWinTest did not export has no marks and no crops: the page counts it missing (final review
    C2)."""
    ctx = setup()
    gate_check.run_gate(ctx)
    run = Path(gate_check.load_record(ctx.gate)["steps"]["renders"]["outputs"]["run"])
    pack = json.loads(gate_check.gate_page.CRITERIA.read_text(encoding="utf-8"))["pack"]
    (run / "report.json").write_text(json.dumps({"cases": {case: {} for case in pack if case != "rent-A9"}}),
                                     encoding="utf-8")
    again = setup()
    again.record = gate_check.load_record(ctx.gate)
    gate_check.run_gate(again, only=("page",))
    row = next(r for r in json.loads((ctx.gate / "rollup.json").read_text(encoding="utf-8"))["criteria"]
               if r["id"] == "pack")
    assert row["status"] == "fail" and row["missing"] == ["rent-A9"]


# ---- Plan 9 Task 6: the eye-verdict page in the gate ----

def serving_every_eye_rule() -> dict:
    """The smallest bank the page reads: one question serving every EYE rule of the rulebook and every criterion with a
    question."""
    ids = [rule.id for rule in eye_questions.read_rules() if rule.eye]
    ids += [row["id"] for row in eye_questions.read_criteria()["criteria"] if row.get("question")]
    return {"pictures": [{"id": "p", "questions": [{"id": "q1", "rules": ids}]}], "notEye": []}


@pytest.fixture
def bank(tmp_path, monkeypatch):
    """A bank file the gate finds, whose `load_bank` answers with `serving_every_eye_rule` (the real validation is
    `test_eye_questions.py`'s)."""
    path = tmp_path / "bank" / "eye_questions.json"
    path.parent.mkdir()
    path.write_text(json.dumps(serving_every_eye_rule()), encoding="utf-8")
    monkeypatch.setattr(eye_questions, "BANK", path)
    monkeypatch.setattr(eye_questions, "load_bank", lambda given=path, **_: json.loads(Path(given).read_text("utf-8")))
    return path


def test_AC_24_1_look_pages_step_builds_the_verdict_page(setup, bank):
    ctx = setup()
    assert gate_check.run_gate(ctx) == 0
    order = keys(ctx)
    assert order.index("look_pages") + 1 == order.index("verdict_page") == len(order) - 1
    argv = [str(a) for a in ctx.execute.calls[order.index("verdict_page")]]
    run = gate_check.load_record(ctx.gate)["steps"]["renders"]["outputs"]["run"]
    assert argv[0].endswith("render-core/.venv/bin/python") and argv[1].endswith("plugin/tools/verdict_page.py")
    assert argv[2:] == [run, "--previous", str(ctx.gate / "previous"), "--previous-renderer", "0.8.0"]
    step = gate_check.load_record(ctx.gate)["steps"]["look-pages"]
    assert list(step["parts"]) == ["look_pages", "verdict_page"]
    assert step["parts"]["verdict_page"]["status"] == "pass" and step["status"] == "pass"
    assert step["outputs"]["verdicts"] == str(Path(run) / "look" / "verdicts.html")
    questions = json.loads((ctx.gate / "questions.json").read_text(encoding="utf-8"))
    assert [q["id"] for q in questions if q["kind"] in ("eye", "criterion")] == ["eye-round"]
    assert questions[0]["page"].endswith("/look/verdicts.html")
    assert gate_check.load_record(ctx.gate)["steps"]["page"]["outputs"]["eyeBank"] == "used"


def test_AC_24_1_without_a_bank_the_verdict_page_is_skipped_with_a_note_and_the_questions_are_as_before(setup):
    ctx = setup()
    assert gate_check.run_gate(ctx) == 0
    assert "verdict_page" not in keys(ctx)
    step = gate_check.load_record(ctx.gate)["steps"]["look-pages"]
    part = step["parts"]["verdict_page"]
    assert part["status"] == "pass" and part["skipped"] is True
    assert "eye_questions.json" in part["note"] and "not" in part["note"]
    assert step["status"] == "pass"
    questions = json.loads((ctx.gate / "questions.json").read_text(encoding="utf-8"))
    assert "eye-round" not in [q["id"] for q in questions]
    assert gate_check.load_record(ctx.gate)["steps"]["page"]["outputs"]["eyeBank"] == "missing"
    # the note reaches the steps table
    rows = json.loads((ctx.gate / "rollup.json").read_text(encoding="utf-8"))["steps"]
    row = next(r for r in rows if r["step"] == "look-pages" and r["part"] == "verdict_page")
    assert "not" in row["note"]
    assert "eye_questions.json" in (ctx.gate / "gate.html").read_text(encoding="utf-8")
    assert "verdict_page" not in (ctx.gate / "fails.md").read_text(encoding="utf-8")


def test_AC_24_1_a_failed_verdict_page_is_recorded_and_the_gate_goes_on_but_a_crash_stops_it(setup, bank):
    ctx = setup(verdict_page=[Done(1, "", 1.0)])
    assert gate_check.run_gate(ctx) == 0  # an invalid bank or a failed subject box: exit 1
    record = gate_check.load_record(ctx.gate)
    assert record["steps"]["look-pages"]["parts"]["verdict_page"]["status"] == "fail-recorded"
    assert record["steps"]["look-pages"]["status"] == "fail-recorded"
    assert record["steps"]["page"]["status"] == "pass"
    crashed = setup(verdict_page=[Done(3, "Traceback", 1.0)])
    assert gate_check.run_gate(crashed) == 1
    assert gate_check.load_record(crashed.gate)["steps"]["look-pages"]["status"] == "error"
    assert "page" not in gate_check.load_record(crashed.gate)["steps"]


def test_AC_24_1_an_invalid_bank_does_not_stop_the_page(setup, bank, monkeypatch):
    def invalid(*args, **kwargs):
        raise ValueError("p/q1: wording holds 'albedo'\nrule MT3 is neither asked nor in notEye")
    monkeypatch.setattr(eye_questions, "load_bank", invalid)
    ctx = setup()
    assert gate_check.run_gate(ctx) == 0
    page = gate_check.load_record(ctx.gate)["steps"]["page"]
    assert page["status"] == "pass" and page["outputs"]["eyeBank"].startswith("invalid: p/q1")
    assert (ctx.gate / "gate.html").is_file()
    assert "eye-round" not in (ctx.gate / "questions.json").read_text(encoding="utf-8")


def test_AC_24_1_only_page_reads_the_bank_too(setup, bank):
    ctx = setup()
    gate_check.run_gate(ctx)
    again = setup()
    again.record = gate_check.load_record(ctx.gate)
    assert gate_check.run_gate(again, only=("page",)) == 0
    assert again.execute.calls == []
    assert "eye-round" in (ctx.gate / "questions.json").read_text(encoding="utf-8")


def test_AC_24_1_the_build_step_runs_the_new_python_tests_and_the_node_test(setup):
    for name in ("test_eye_questions.py", "test_subject_check.py", "test_verdict_page.py"):
        assert f"plugin/tools/{name}" in gate_check.PYTEST_FILES
    ctx = setup()
    assert gate_check.run_gate(ctx, only=("build",)) == 0
    order = keys(ctx)
    assert order == ["gradlew", "pytest", "node"]
    argv = [str(a) for a in ctx.execute.calls[2]]
    assert argv[:2] == ["node", "--test"] and argv[2].endswith("plugin/tools/test_verdict_page_js.mjs")
    assert list(gate_check.load_record(ctx.gate)["steps"]["build"]["parts"]) == ["gradle", "pytest", "node"]
    failing = setup(node=[Done(1, "not ok 1 - the answers survive a reload", 1.0)])
    assert gate_check.run_gate(failing, only=("build",)) == 0
    record = gate_check.load_record(failing.gate)["steps"]["build"]
    assert record["parts"]["node"]["status"] == "fail-recorded" and record["status"] == "fail-recorded"


def test_AC_24_1_node_is_found_the_way_validate_package_finds_it(setup, monkeypatch):
    import validate_package
    monkeypatch.undo()  # the autouse fakes: here the real lookup is the subject
    monkeypatch.setattr(validate_package, "find_node", lambda: "/opt/nvm/bin/node")
    assert gate_check.find_node() == "/opt/nvm/bin/node"
    monkeypatch.setattr(validate_package, "find_node",
                        lambda: (_ for _ in ()).throw(RuntimeError("node not found: put it on PATH")))
    ctx = setup()
    assert gate_check.run_gate(ctx, only=("build",)) == 1
    step = gate_check.load_record(ctx.gate)["steps"]["build"]
    assert step["status"] == "error" and "node not found" in step["error"]
    assert keys(ctx) == []  # checked before Gradle's long build


def test_AC_24_1_the_eye_round_points_only_at_a_page_that_exists(setup, bank):
    """The pointer names `verdicts.html`: when the look-pages step wrote none (it failed, or was skipped), the eye
    questions are asked one by one as before and the page records why."""
    def no_page(argv):
        return Done(1, "", 1.0)  # an invalid bank or a failed subject box: exit 1, no verdicts.html

    ctx = setup(verdict_page=[no_page])
    assert gate_check.run_gate(ctx) == 0
    run = Path(gate_check.load_record(ctx.gate)["steps"]["renders"]["outputs"]["run"])
    assert not (run / "look" / "verdicts.html").exists()
    assert gate_check.load_record(ctx.gate)["steps"]["page"]["outputs"]["eyeBank"] == "no verdicts.html"
    questions = json.loads((ctx.gate / "questions.json").read_text(encoding="utf-8"))
    assert "eye-round" not in [q["id"] for q in questions]
    assert any(q["kind"] == "eye" and q["id"] != "eye-round" for q in questions)  # the old, one-by-one questions
    # the page exists: the pointer comes back, with the same bank
    page = run / "look" / "verdicts.html"
    page.parent.mkdir(parents=True, exist_ok=True)
    page.write_text("<html></html>", encoding="utf-8")
    again = setup()
    again.record = gate_check.load_record(ctx.gate)
    assert gate_check.run_gate(again, only=("page",)) == 0
    assert gate_check.load_record(ctx.gate)["steps"]["page"]["outputs"]["eyeBank"] == "used"
    assert [q["id"] for q in json.loads((ctx.gate / "questions.json").read_text(encoding="utf-8"))
            if q["kind"] in ("eye", "criterion")] == ["eye-round"]
    # a look-pages record that names a page the disk lacks (the run folder was cleaned) is no page either
    page.unlink()
    gone = setup()
    gone.record = gate_check.load_record(ctx.gate)
    gate_check.run_gate(gone, only=("page",))
    assert gate_check.load_record(ctx.gate)["steps"]["page"]["outputs"]["eyeBank"] == "no verdicts.html"


def test_AC_24_1_a_page_in_the_run_folder_counts_though_the_record_names_none(setup, bank):
    """A gate record whose look-pages step has no `verdicts` output (the page was built by hand, or by an older gate)
    still points the eye-round at `<run>/look/verdicts.html` when that file exists."""
    ctx = setup()
    assert gate_check.run_gate(ctx) == 0
    record = gate_check.load_record(ctx.gate)
    run = Path(record["steps"]["renders"]["outputs"]["run"])
    del record["steps"]["look-pages"]["outputs"]["verdicts"]
    (run / "look").mkdir(parents=True, exist_ok=True)
    (run / "look" / "verdicts.html").write_text("<html></html>", encoding="utf-8")
    again = setup()
    again.record = record
    assert gate_check.run_gate(again, only=("page",)) == 0
    assert gate_check.load_record(ctx.gate)["steps"]["page"]["outputs"]["eyeBank"] == "used"
    assert [q["id"] for q in json.loads((ctx.gate / "questions.json").read_text(encoding="utf-8"))
            if q["kind"] in ("eye", "criterion")] == ["eye-round"]
    (run / "look" / "verdicts.html").unlink()  # neither the record nor the folder has one
    gone = setup()
    gone.record = record
    gate_check.run_gate(gone, only=("page",))
    assert gate_check.load_record(ctx.gate)["steps"]["page"]["outputs"]["eyeBank"] == "no verdicts.html"
