# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""tools/scene_props.py (Plan 9, spec §5): the dump of a package's LuxCore scene and render-config properties is
stable, holds no absolute path, and `diff` fails on a difference that no `--allow` names."""
import json
import re
import sys
from pathlib import Path

import pytest

import pyluxcore

import fixturegen
from sunroom_render import materials
from sunroom_render.config import load_config
from sunroom_render.devices import Probe
from sunroom_render.engine import RenderJob, RenderRequest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import scene_props  # noqa: E402


NO_GPU = Probe(luxcore=pyluxcore.Version(), devices=[], optix=False, notes=[])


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


# fixture options and the count of film outputs the job has: the variants are not one job (a sky picture, a lamp's glow
# before it, an unlit panel each add outputs), so the test below does not hold the same keys five times
JOB_VARIANTS = {
    "day": ({}, 8),
    "night-glass": ({"sun": False, "lamp_body": "glass"}, 8),
    "day-sky-picture": ({"sky_texture": fixturegen._png()}, 9),
    "day-sky-picture-lamp-glass": ({"sky_texture": fixturegen._png(), "lamp_body": "glass"}, 12),
    "unlit-panel": ({"unlit_panel": True}, 10),
}


@pytest.mark.parametrize("variant", JOB_VARIANTS)
def test_dump_config_is_what_a_real_job_hands_luxcore(variant, tmp_path, monkeypatch):
    """The dump's config keys are the ones `RenderJob.run()` gives `pyluxcore.RenderConfig` for the same package, draft,
    CPU: the dump derives `_settings`' arguments by hand, and this ties that derivation to the engine's (a new argument
    of `_settings`, or another way `_run` works out one, changes the job's properties and so fails here). No key is
    allowed to differ: nothing in the config is job-specific (no seed, no GPU; the folder is normalised away)."""
    fixture, outputs = JOB_VARIANTS[variant]
    path = fixturegen.make_package(tmp_path / "package", **fixture)
    handed = []
    real = pyluxcore.RenderConfig

    def spy(settings, scene):
        handed.append(scene_props._strings(settings))
        return real(settings, scene)

    monkeypatch.setattr(pyluxcore, "RenderConfig", spy)
    job = RenderJob(RenderRequest(path, device="cpu", preset="draft"), lambda event: None, load_config(), NO_GPU)
    result = job.run()
    assert result["type"] == "done", result
    assert len(handed) == 1
    in_job = {key: scene_props._portable(value, path.parent) for key, value in sorted(handed[0].items())}
    in_dump = {key: value for key, value in scene_props.dump(path, "draft").items() if not key.startswith("scene.")}
    assert in_dump == in_job
    assert sum(key.startswith("film.outputs.") and key.endswith(".type") for key in in_dump) == outputs


def test_diff_fails_when_an_explicit_id_becomes_auto(tmp_path, capsys):
    """A material that loses the id the loader set reads `"4244"` to `"<auto>"`: a difference, until it is allowed."""
    key = "scene.materials.m3.id"
    old = write_dump(tmp_path / "old.json", {key: str(materials.GLASS_ID)})
    new = write_dump(tmp_path / "new.json", {key: scene_props.AUTO})
    assert scene_props.main(["diff", str(old), str(new)]) == 1
    out = capsys.readouterr().out
    assert '"4244"' in out and '"<auto>"' in out
    assert scene_props.main(["diff", str(old), str(new), "--allow", r"scene\.materials\.m3\.id"]) == 0


def test_two_builds_that_differ_at_a_key_that_is_not_an_id_fail():
    """Only an `id` may vary from build to build; anything else makes the dump untrustworthy, so it raises."""
    first = {"scene.materials.m0.id": "11", "scene.materials.m0.kd": "0.5 0.5 0.5"}
    again = {"scene.materials.m0.id": "99", "scene.materials.m0.kd": "0.6 0.6 0.6"}
    with pytest.raises(ValueError, match=r"scene\.materials\.m0\.kd"):
        scene_props._without_auto_ids(first, again)
    with pytest.raises(ValueError, match="different properties"):
        scene_props._without_auto_ids(first, {"scene.materials.m0.id": "11"})
    assert scene_props._without_auto_ids(first, {**first, "scene.materials.m0.id": "99"}) == {
        "scene.materials.m0.id": scene_props.AUTO, "scene.materials.m0.kd": "0.5 0.5 0.5"}
