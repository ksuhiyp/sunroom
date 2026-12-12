# SPDX-License-Identifier: GPL-2.0-or-later
"""validate_package.py's window-glass check (EX2, Plan 9 decision D1): a material flagged
``extras.sh3d.windowGlass`` must be glass, and each package's line counts the flagged materials.

    render-core/.venv/bin/pytest -q -p no:cacheprovider plugin/tools/test_validate_package.py
"""
import hashlib
import json
import struct
import sys
from pathlib import Path

from jsonschema import Draft202012Validator

sys.path.insert(0, str(Path(__file__).resolve().parent))
import validate_package  # noqa: E402

GLASS = {"extras": {"sh3d": {"kind": "glass"}}}
WINDOW_GLASS = {"extras": {"sh3d": {"kind": "glass", "windowGlass": True}}}
LIT = {"pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1]}}


def glb_bytes(gltf):
    """A .glb of one JSON chunk (no BIN chunk), as the reader sees the exporter's."""
    chunk = json.dumps(gltf).encode("utf-8")
    chunk += b" " * (-len(chunk) % 4)
    body = struct.pack("<II", len(chunk), 0x4E4F534A) + chunk
    return struct.pack("<III", 0x46546C67, 2, 12 + len(body)) + body


def package(tmp_path, materials):
    """A package folder whose .glb holds ``materials``; its JSON names the .glb and its hash."""
    data = glb_bytes({"asset": {"version": "2.0"}, "materials": materials})
    (tmp_path / "scene.glb").write_bytes(data)
    document = {"gltf": {"uri": "scene.glb", "sha256": hashlib.sha256(data).hexdigest()}}
    (tmp_path / "scene.sh3d_render.json").write_text(json.dumps(document), encoding="utf-8")
    return tmp_path


def check(tmp_path, monkeypatch, materials):
    """check_package with the schema and the glTF validator stubbed to pass: only the material check judges."""
    clean = {"issues": {"numErrors": 0, "numWarnings": 0, "numInfos": 0, "numHints": 0, "messages": []}}
    monkeypatch.setattr(validate_package, "run_gltf_validator", lambda node, glb: clean)
    return validate_package.check_package(package(tmp_path, materials), "node", Draft202012Validator({}), 0)


def test_window_glass_problems_reads_the_flag_on_glass_only():
    count, problems = validate_package.window_glass_problems({"materials": [GLASS, WINDOW_GLASS, LIT]})
    assert (count, problems) == (1, [])
    assert validate_package.window_glass_problems({}) == (0, [])


def test_window_flag_on_a_non_glass_material_fails(tmp_path, monkeypatch):
    flagged_lit = {"extras": {"sh3d": {"kind": "mirror", "windowGlass": True}}}
    flagged_no_kind = {"extras": {"sh3d": {"windowGlass": True}}}
    result = check(tmp_path, monkeypatch, [GLASS, flagged_lit, flagged_no_kind])
    assert result["ok"] is False
    assert result["windowGlass"] == 2
    assert any("material 1" in p and "windowGlass" in p for p in result["problems"]), result["problems"]
    assert any("material 2" in p for p in result["problems"]), result["problems"]


def test_a_package_with_flagged_window_glass_passes_and_counts_it(tmp_path, monkeypatch):
    result = check(tmp_path, monkeypatch, [GLASS, WINDOW_GLASS, LIT, dict(WINDOW_GLASS)])
    assert result["problems"] == []
    assert result["ok"] is True
    assert result["windowGlass"] == 2
