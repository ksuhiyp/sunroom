# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Suhayb.
"""Licences by path (P3-6, design section 5.2): plugin/** is GPL-2.0-or-later, everything else Apache-2.0, checked with
REUSE (`REUSE.toml` and each file's SPDX header)."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
REUSE = "reuse==6.3.0"  # the one version used here and in the documented commands
# the placeholder header of before P3-6, written in two pieces so that this file does not match itself
OLD_HEADER = "Licence to be " + "chosen"


def _run(*command: str) -> subprocess.CompletedProcess:
    return subprocess.run(command, cwd=ROOT, capture_output=True, text=True)


def _reuse(*args: str) -> subprocess.CompletedProcess:
    if shutil.which("uvx") is None:
        pytest.skip("uvx is not on PATH: REUSE cannot be run")
    return _run("uvx", REUSE, *args)


def test_no_file_still_says_licence_to_be_chosen():
    # docs/superpowers holds the design records, which quote the old header as history
    found = _run("git", "grep", "-l", OLD_HEADER, "--", ".", ":!docs/superpowers")
    assert found.returncode == 1, found.stdout + found.stderr  # git grep: 0 found, 1 nothing, more is an error


def test_reuse_lint_passes():
    lint = _reuse("lint")
    assert lint.returncode == 0, lint.stdout + lint.stderr


def test_plugin_files_are_gpl_and_the_rest_apache():
    report = json.loads(_reuse("lint", "--json").stdout)
    licences = {entry["path"]: {e["value"] for e in entry["spdx_expressions"]} for entry in report["files"]}
    assert licences["plugin/tools/gate_check.py"] == {"GPL-2.0-or-later"}
    assert licences["render-core/sunroom_render/engine.py"] == {"Apache-2.0"}
    assert licences["docs/tools/check_pages.py"] == {"Apache-2.0"}
