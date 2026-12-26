# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Where LuxCore's kernel cache goes (sunroom_render.kernel_cache, P3-4 §5.4). Windows is played on Linux with
`platform="win32"`, a dict as the environment and folders whose names have spaces and non-ASCII letters."""
import ast
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import fixturegen
import sunroom_render
from sunroom_render import kernel_cache
from sunroom_render.config import load_config
from sunroom_render.devices import probe
from sunroom_render.engine import RenderJob, RenderRequest
from sunroom_render.kernel_cache import KernelCache

PACKAGE = Path(sunroom_render.__file__).parent


def windows_env(local):
    return {"LOCALAPPDATA": str(local), "TEMP": "T", "TMP": "T"}


def assert_not_placed(env, before, cache, reason):
    assert env == before and not cache.placed and cache.folder == "T" and reason in cache.note


def test_AC_04_3_windows_points_tmp_and_temp_at_the_sunroom_cache(tmp_path):
    local = tmp_path / "Local é Ω"
    env = windows_env(local)
    cache = kernel_cache.place(env, platform="win32")
    want = local / "Sunroom" / "cache" / "luxcore"
    assert env["TMP"] == env["TEMP"] == cache.folder == str(want) and cache.placed and cache.note is None
    assert want.is_dir() and not (want / ".sunroom-write-test").exists()


def test_the_override_variable_wins(tmp_path):
    want = tmp_path / "cold é Ω" / "cache"
    env = {**windows_env(tmp_path / "Local"), kernel_cache.ENV: str(want)}
    cache = kernel_cache.place(env, platform="win32")
    assert env["TMP"] == env["TEMP"] == cache.folder == str(want) and cache.placed
    assert want.is_dir() and not (tmp_path / "Local").exists()


def test_without_localappdata_nothing_changes(tmp_path):
    env = {"TEMP": "T", "TMP": "T"}
    before = dict(env)
    cache = kernel_cache.place(env, platform="win32")
    assert_not_placed(env, before, cache, "LOCALAPPDATA")


def test_a_folder_that_cannot_be_made_is_not_used(tmp_path):
    local = tmp_path / "a file, é"
    local.write_text("not a folder", encoding="utf-8")
    env = windows_env(local)
    before = dict(env)
    cache = kernel_cache.place(env, platform="win32")
    assert_not_placed(env, before, cache, str(local))


@pytest.mark.skipif(os.geteuid() == 0, reason="root writes into a read-only folder")
def test_an_unwritable_cache_folder_is_not_used(tmp_path):
    folder = tmp_path / "read only Ω"
    folder.mkdir()
    env = {**windows_env(tmp_path), kernel_cache.ENV: str(folder)}
    before = dict(env)
    folder.chmod(0o500)
    try:
        cache = kernel_cache.place(env, platform="win32")
    finally:
        folder.chmod(0o700)
    assert_not_placed(env, before, cache, "Permission")


def test_linux_leaves_the_environment_alone(tmp_path):
    home = tmp_path / "home é"
    env = {"HOME": str(home), "TEMP": "T", kernel_cache.ENV: str(tmp_path / "ignored")}
    before = dict(env)
    cache = kernel_cache.place(env, platform="linux")
    assert env == before and cache == KernelCache(str(home / ".config"), False, None)
    assert not (tmp_path / "ignored").exists()


def test_current_before_place_changes_nothing_and_after_it_is_places_result(tmp_path, monkeypatch):
    monkeypatch.setattr(kernel_cache, "_placed", None)
    monkeypatch.setattr(sys, "platform", "win32")
    env = windows_env(tmp_path / "Local")
    monkeypatch.setattr(os, "environ", env)
    before = dict(env)
    cache = kernel_cache.current()
    assert env == before and not cache.placed and not (tmp_path / "Local").exists()
    assert cache.folder == str(tmp_path / "Local" / "Sunroom" / "cache" / "luxcore")
    placed = kernel_cache.place(env, platform="win32")
    assert kernel_cache.current() == placed


def test_fingerprint_is_not_placed():
    assert not kernel_cache.wanted(["fingerprint", "x.json"])
    assert kernel_cache.wanted([]) and kernel_cache.wanted(["render", "x.json"]) and kernel_cache.wanted(["prewarm"])


def test_kernel_cache_imports_no_pyluxcore():
    code = "import sys, sunroom_render.kernel_cache; assert 'pyluxcore' not in sys.modules"
    subprocess.run([sys.executable, "-c", code], check=True)


def module_level(body):
    """The statements that run on import: those of `body`, and of its `if`, `try` and `with` blocks."""
    for statement in body:
        yield statement
        if not isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            for block in ("body", "orelse", "finalbody", "handlers"):
                yield from module_level(getattr(statement, block, []))


def imports(statement):
    """The modules `statement` and the blocks in it import, `sunroom_render.` prefixed for its own."""
    found = set()
    for node in module_level([statement]):
        if isinstance(node, ast.Import):
            found |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            base = ".".join(part for part in ("sunroom_render" if node.level else "", node.module) if part)
            found |= {base} | {f"{base}.{alias.name}" for alias in node.names}
    return found


def pyluxcore_loading_modules():
    """`pyluxcore` and every sunroom_render module that loads it when imported, directly or through another."""
    sources = {f"sunroom_render.{path.stem}": path.read_text(encoding="utf-8")
               for path in PACKAGE.glob("*.py") if path.stem not in ("__init__", "__main__")}
    loading = {"pyluxcore"} | {name for name, source in sources.items() if "import pyluxcore" in source}
    while True:
        more = {name for name, source in sources.items() if name not in loading
                and any(imports(statement) & loading for statement in ast.parse(source).body)}
        if not more:
            return loading
        loading |= more


def test_main_places_the_cache_before_any_pyluxcore_import():
    loading = pyluxcore_loading_modules()
    assert {"sunroom_render.engine", "sunroom_render.protocol"} <= loading  # protocol only through others' imports too
    body = ast.parse((PACKAGE / "__main__.py").read_text(encoding="utf-8")).body
    places = [index for index, statement in enumerate(body)
              if not isinstance(statement, (ast.FunctionDef, ast.ClassDef))
              and any(isinstance(node, ast.Attribute) and ast.unparse(node) == "kernel_cache.place"
                      for node in ast.walk(statement))]
    loads = [index for index, statement in enumerate(body) if imports(statement) & loading]
    assert places and loads and places[0] < loads[0]


def test_startup_line_names_the_folder_and_why_not():
    assert kernel_cache.startup_line(KernelCache("C:/c", True, None), "0.14.0") == "sunroom_render 0.14.0: kernel cache C:/c"
    line = kernel_cache.startup_line(KernelCache("C:/t", False, "no LOCALAPPDATA"), "0.14.0")
    assert line.endswith("; not placed: no LOCALAPPDATA")


def test_the_renderer_says_its_cache_on_stderr_at_start(tmp_path):
    env = {**os.environ, "HOME": str(tmp_path)}
    run = subprocess.run([sys.executable, "-m", "sunroom_render"], input='{"type": "bye"}\n', capture_output=True,
                         encoding="utf-8", env=env, timeout=60, check=True)
    line = f"sunroom_render {sunroom_render.__version__}: kernel cache {tmp_path / '.config'}"
    assert line in run.stderr.splitlines()
    assert "kernel cache" not in run.stdout


def test_renderer_log_names_the_kernel_cache(tmp_path):
    path = fixturegen.make_package(tmp_path / "job")
    events = []
    result = RenderJob(RenderRequest(path, device="cpu"), events.append, load_config(), probe()).run()
    assert result["type"] == "done", result
    log = (path.parent / "renderer.log").read_text(encoding="utf-8")
    assert f"kernel cache: {kernel_cache.current().folder}" in log
