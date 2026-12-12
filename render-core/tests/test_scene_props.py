# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""tools/scene_props.py (Plan 9, spec §5): the dump of a package's LuxCore scene and render-config properties is
stable, holds no absolute path, and `diff` fails on a difference that no `--allow` names."""
import json
import re
import sys
from pathlib import Path

import pytest

import fixturegen
from sunroom_render import materials

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import scene_props  # noqa: E402


@pytest.fixture
def package(tmp_path) -> Path:
    return fixturegen.make_package(tmp_path / "package")


def test_dump_is_stable(package):
    """Two dumps of one package are equal: nothing in it comes from the clock, a temporary folder or the run."""
    assert scene_props.dump(package) == scene_props.dump(package)


def test_dump_has_the_scene_and_the_config(package):
    """The scene's own properties and the job's config keys, by LuxCore's property names, each value a string or a list."""
    props = scene_props.dump(package)
    assert any(key.startswith("scene.materials.") for key in props)
    assert any(key.startswith("scene.objects.") for key in props)
    assert props["film.width"] == str(fixturegen.WIDTH)
    assert props["renderengine.type"] == "PATHCPU"
    assert props["film.outputs.1.type"] == "RGB"
    assert all(isinstance(value, (str, list)) for value in props.values())
    assert list(props) == sorted(props)


def test_dump_keeps_the_ids_the_renderer_sets_and_leaves_out_luxcores(package):
    """A material's or object's `id` that LuxCore chose (it differs from scene to scene) is `<auto>`; the glass's own,
    which the loader sets, stays."""
    props = scene_props.dump(package)
    ids = {key: value for key, value in props.items() if re.fullmatch(r"scene\.(materials|objects)\.[^.]+\.id", key)}
    assert scene_props.AUTO in ids.values()
    assert str(materials.GLASS_ID) in ids.values()
    assert all(value in (scene_props.AUTO, str(materials.GLASS_ID)) for value in ids.values()), ids


def test_dump_follows_the_preset(package):
    assert scene_props.dump(package, "draft")["batch.haltspp"] != scene_props.dump(package, "high")["batch.haltspp"]


def test_dump_has_no_absolute_paths(tmp_path):
    """The work folder's textures and the film outputs are `<work>/<name>`, whatever folder the dump was made in."""
    textured = fixturegen.make_package(tmp_path / "textured", texture=b"png")
    dumps = []
    for name in ("one", "two"):
        work = tmp_path / name / "work"
        props = scene_props.dump(textured, work=work)
        for key, value in props.items():
            for text in value if isinstance(value, list) else [value]:
                assert str(work) not in text and str(tmp_path) not in text, (key, text)
                assert not re.match(r"^(/|[A-Za-z]:[\\/])", text), (key, text)
        dumps.append(props)
    assert dumps[0]["film.outputs.1.filename"] == "<work>/final.exr"
    files = [value for key, value in dumps[0].items() if key.startswith("scene.textures.") and key.endswith(".file")]
    assert files and all(re.fullmatch(r"<work>/[^/]+\.png", file) for file in files)  # a texture's file is kept by name
    assert dumps[0] == dumps[1]  # two work folders, one dump


def test_dump_leaves_the_package_folder_as_it_was(package):
    """No `work`: the scene is built in a temporary folder, so the package's own folder is never written to."""
    before = sorted(p.name for p in package.parent.iterdir())
    scene_props.dump(package)
    assert sorted(p.name for p in package.parent.iterdir()) == before


def write_dump(path: Path, props: dict, package: str = "room") -> Path:
    path.write_text(json.dumps({package: props}), encoding="utf-8")
    return path


def test_diff_allows_only_what_is_named(tmp_path, capsys):
    a = write_dump(tmp_path / "a.json", {"scene.materials.m3.id": "7", "film.width": "128"})
    b = write_dump(tmp_path / "b.json", {"scene.materials.m3.id": "8", "film.width": "128"})
    assert scene_props.main(["diff", str(a), str(b)]) == 1
    out = capsys.readouterr().out
    assert "scene.materials.m3.id" in out and "7" in out and "8" in out
    assert scene_props.main(["diff", str(a), str(b), "--allow", r"scene\.materials\.m3\.id"]) == 0
    # the regex must match the whole key, not a part of it
    assert scene_props.main(["diff", str(a), str(b), "--allow", r"scene\.materials"]) == 1
    # a difference that the regex does not name still fails
    c = write_dump(tmp_path / "c.json", {"scene.materials.m3.id": "8", "film.width": "256"})
    assert scene_props.main(["diff", str(a), str(c), "--allow", r"scene\.materials\.m3\.id"]) == 1


def test_diff_reports_keys_on_one_side_only(tmp_path, capsys):
    a = write_dump(tmp_path / "a.json", {"film.width": "128", "old.key": "1"})
    b = write_dump(tmp_path / "b.json", {"film.width": "128", "new.key": ["1", "2"]})
    assert scene_props.main(["diff", str(a), str(b)]) == 1
    out = capsys.readouterr().out
    assert "old.key" in out and "new.key" in out
    assert scene_props.main(["diff", str(a), str(b), "--allow", r"(old|new)\.key"]) == 0


def test_diff_of_packages_that_differ_fails(tmp_path):
    a = write_dump(tmp_path / "a.json", {"film.width": "128"}, package="one")
    b = write_dump(tmp_path / "b.json", {"film.width": "128"}, package="two")
    assert scene_props.main(["diff", str(a), str(b), "--allow", ".*"]) == 1


def test_dump_then_diff_of_one_package_exits_0(package, tmp_path, capsys):
    """The command line end to end: two dumps of one package, then their diff."""
    for name in ("a.json", "b.json"):
        assert scene_props.main(["dump", "--out", str(tmp_path / name), str(package)]) == 0
    written = json.loads((tmp_path / "a.json").read_text(encoding="utf-8"))
    assert list(written) == [str(package)] and "renderengine.type" in written[str(package)]
    assert scene_props.main(["diff", str(tmp_path / "a.json"), str(tmp_path / "b.json")]) == 0
    assert capsys.readouterr().out.strip() == "0 differ, 0 not allowed"


def test_dump_diff_catches_a_real_change(package, tmp_path, capsys):
    """A preset changes the halts: the diff names `batch.haltspp` and fails until it is allowed."""
    for name, preset in (("a.json", "draft"), ("b.json", "high")):
        assert scene_props.main(["dump", "--out", str(tmp_path / name), "--preset", preset, str(package)]) == 0
    assert scene_props.main(["diff", str(tmp_path / "a.json"), str(tmp_path / "b.json")]) == 1
    assert "batch.haltspp" in capsys.readouterr().out
    assert scene_props.main(["diff", str(tmp_path / "a.json"), str(tmp_path / "b.json"), "--allow", r"batch\.haltspp",
                             "--allow", r"path\.pathdepth\..*"]) == 0


@pytest.mark.parametrize("path, name", [("/tmp/job/work/lux/texture_0.png", "texture_0.png"),
                                        ("C:\\Users\\a b\\work\\lux\\texture_0.png", "texture_0.png"),
                                        ("D:/jobs/x/final.exr", "final.exr")])
def test_portable_paths_are_by_file_name(path, name):
    """POSIX and Windows absolute paths alike: a dump made on Windows compares with one made in WSL."""
    assert scene_props._portable(path) == f"<work>/{name}"
    assert scene_props._portable([path, "0.5"]) == [f"<work>/{name}", "0.5"]
