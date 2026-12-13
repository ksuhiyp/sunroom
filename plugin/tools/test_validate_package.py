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


def test_window_glass_problems_reports_extras_that_are_not_objects_instead_of_raising():
    """A truthy `extras` or `extras.sh3d` that is not an object (a list, a string, a number) is a problem of its
    material, named, not an AttributeError; materials after it are still read."""
    materials = [{"extras": ["windowGlass"]}, {"extras": "sh3d"}, {"extras": {"sh3d": ["windowGlass"]}},
                 {"extras": {"sh3d": 7}}, ["not", "a", "material"], WINDOW_GLASS]
    count, problems = validate_package.window_glass_problems({"materials": materials})
    assert count == 1, "only the well-formed flag is counted"
    assert len(problems) == 5, problems
    assert "material 0" in problems[0] and "extras" in problems[0] and "list" in problems[0], problems[0]
    assert "material 1" in problems[1] and "str" in problems[1], problems[1]
    assert "material 2" in problems[2] and "extras.sh3d" in problems[2] and "list" in problems[2], problems[2]
    assert "material 3" in problems[3] and "extras.sh3d" in problems[3] and "int" in problems[3], problems[3]
    assert "material 4" in problems[4], problems[4]


def test_window_glass_problems_leaves_empty_and_absent_extras_alone():
    materials = [None, {}, {"extras": None}, {"extras": {}}, {"extras": {"sh3d": {}}}, {"extras": {"sh3d": None}},
                 {"extras": []}, {"extras": {"sh3d": []}}]
    assert validate_package.window_glass_problems({"materials": materials}) == (0, [])


def test_a_package_with_malformed_extras_fails_with_the_material_named(tmp_path, monkeypatch):
    result = check(tmp_path, monkeypatch, [GLASS, {"extras": ["windowGlass"]}])
    assert result["ok"] is False
    assert any("material 1" in p and "extras" in p for p in result["problems"]), result["problems"]
    assert not any("AttributeError" in p for p in result["problems"]), result["problems"]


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
