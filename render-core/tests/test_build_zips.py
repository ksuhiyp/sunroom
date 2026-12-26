# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""tools/build_zips.py (UC-23, BL-033): the renderer zips are deterministic, their manifest has the design's shape
(§5.1), and a dirty checkout or mismatched versions refuse the build. Small stages and temporary git repositories."""
import hashlib
import os
import random
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import build_zips  # noqa: E402

WATCHED = [
    "render-core/sunroom_render", "config/thresholds.json", "config/tunables.json", "render-core/requirements.txt",
    "render-core/requirements.lock", "render-core/pyproject.toml", "render-core/tools/build_zips.py",
]


def make_stage(root: Path, files: dict) -> Path:
    for name, data in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return root


def write(stage: Path, out: Path, source_date: int = 1766700000):
    return build_zips.write_zip(stage, out, source_date=source_date, executables=frozenset())


def test_UC_23_the_zip_is_byte_identical_sorted_dated_and_moded(tmp_path):
    stage = make_stage(tmp_path / "s", {"renderer/b.txt": b"b", "renderer/a/x.py": b"x",
                                        "renderer/sunroom-render": b"#!/bin/sh\n"})
    exe = frozenset({"renderer/sunroom-render"})
    one = build_zips.write_zip(stage, tmp_path / "1.zip", source_date=1766700000, executables=exe)
    os.utime(stage / "renderer" / "b.txt", (0, 0))
    two = build_zips.write_zip(stage, tmp_path / "2.zip", source_date=1766700000, executables=exe)
    assert one.sha256 == two.sha256 == hashlib.sha256((tmp_path / "1.zip").read_bytes()).hexdigest()
    infos = zipfile.ZipFile(tmp_path / "1.zip").infolist()
    assert [i.filename for i in infos] == ["renderer/a/x.py", "renderer/b.txt", "renderer/sunroom-render"]
    assert all(i.date_time == time.gmtime(1766700000)[:6] and i.extra == b"" and i.create_system == 3 for i in infos)
    assert [i.external_attr >> 16 for i in infos] == [0o100644, 0o100644, 0o100755]
    assert (one.files, one.unpacked_size, one.size) == (3, 12, (tmp_path / "1.zip").stat().st_size)


def test_UC_23_a_large_file_is_identical_and_has_no_extra_field(tmp_path):
    data = random.Random(1).randbytes(4 * 1024 * 1024) + bytes(4 * 1024 * 1024)
    stage = make_stage(tmp_path / "s", {"renderer/big.bin": data})
    one = write(stage, tmp_path / "1.zip")
    os.chmod(stage / "renderer" / "big.bin", 0o600)
    two = write(stage, tmp_path / "2.zip")
    assert one.sha256 == two.sha256
    with zipfile.ZipFile(tmp_path / "1.zip") as z:
        (info,) = z.infolist()
        assert (info.extra, info.flag_bits, info.compress_type) == (b"", 0, zipfile.ZIP_DEFLATED)
        assert z.read(info) == data


def test_a_date_before_1980_is_clamped(tmp_path):
    stage = make_stage(tmp_path / "s", {"renderer/a": b"a"})
    write(stage, tmp_path / "1.zip", source_date=0)
    assert zipfile.ZipFile(tmp_path / "1.zip").infolist()[0].date_time == (1980, 1, 1, 0, 0, 0)


@pytest.mark.parametrize("kind", ["file link", "folder link", "pycache"])
def test_a_symlink_or_pycache_in_the_stage_is_refused(tmp_path, kind):
    stage = make_stage(tmp_path / "s", {"renderer/d/a": b"a"})
    if kind == "file link":
        (stage / "renderer" / "link").symlink_to("d/a")
    elif kind == "folder link":
        (stage / "renderer" / "link").symlink_to("d")
    else:
        make_stage(stage, {"renderer/__pycache__/a.pyc": b"c"})
    with pytest.raises(build_zips.BuildError, match="__pycache__" if kind == "pycache" else "renderer/link"):
        write(stage, tmp_path / "1.zip")
    assert not (tmp_path / "1.zip").exists()


def test_an_entry_outside_renderer_is_refused(tmp_path):
    stage = make_stage(tmp_path / "s", {"renderer/a": b"a", "other/b": b"b"})
    with pytest.raises(build_zips.BuildError, match="other/b"):
        write(stage, tmp_path / "1.zip")


def test_an_entry_too_long_for_windows_is_refused(tmp_path):
    fits = "renderer/" + "a" * (187 - len("renderer/"))
    assert len(fits) == build_zips.MAX_ENTRY_CHARS == 187
    stage = make_stage(tmp_path / "s", {fits: b"a", "renderer/b": b"b"})
    assert write(stage, tmp_path / "1.zip").longest_entry == fits
    make_stage(stage, {fits + "a": b"a"})
    with pytest.raises(build_zips.BuildError, match=fits + "a"):
        write(stage, tmp_path / "2.zip")


def test_UC_23_the_manifest_has_the_designs_shape():
    driver = {"windows": "570.65", "linux": "570.26", "verified": False, "sources": ["CUDA 12.8", "OptiX"]}
    linux = {"platform": "linux-x86_64", "file": "l.zip", "size": 2, "sha256": "bb", "unpackedSize": 3, "files": 4,
             "python": "3.13.9", "glibc": "2.28", "executables": ["renderer/sunroom-render"]}
    windows = {"platform": "windows-x64", "file": "w.zip", "size": 1, "sha256": "aa", "unpackedSize": 2, "files": 3,
               "python": "3.13.17", "executables": []}
    made = build_zips.manifest("0.14.0", "2.10.1", "c" * 40, driver, [linux, windows])
    assert made == {"manifest": 1, "renderer": "0.14.0", "luxcore": "2.10.1", "commit": "c" * 40,
                    "minDriver": driver, "zips": [linux, windows]}
    assert list(made) == ["manifest", "renderer", "luxcore", "commit", "minDriver", "zips"]
    assert list(made["zips"][1]) == ["platform", "file", "size", "sha256", "unpackedSize", "files", "python",
                                     "executables"]
    assert list(made["zips"][0]) == ["platform", "file", "size", "sha256", "unpackedSize", "files", "python",
                                     "glibc", "executables"]


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null",
                           *args], check=True, capture_output=True, text=True).stdout.strip()


def test_UC_23_a_dirty_checkout_is_refused_unless_dev(tmp_path):
    repo = make_stage(tmp_path / "repo", {
        "render-core/sunroom_render/__init__.py": b"a\n", "config/thresholds.json": b"{}\n",
        "config/tunables.json": b"{}\n", "render-core/requirements.txt": b"a\n",
        "render-core/requirements.lock": b"a\n", "render-core/pyproject.toml": b"a\n",
        "render-core/tools/build_zips.py": b"a\n", "README": b"a\n",
    })
    git(repo, "init", "-q")
    git(repo, "config", "user.name", "Test")
    git(repo, "config", "user.email", "test@example.invalid")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "one")
    head = git(repo, "rev-parse", "HEAD")
    assert len(head) == 40
    assert build_zips.commit_of(repo, WATCHED, dev=False) == head
    assert build_zips.commit_of(repo, WATCHED, dev=True) == head
    assert build_zips.source_date(repo) == int(git(repo, "log", "-1", "--format=%ct"))

    (repo / "README").write_bytes(b"changed\n")
    (repo / "notes.txt").write_bytes(b"new\n")
    assert build_zips.commit_of(repo, WATCHED, dev=False) == head, "outside the watched paths"
    assert build_zips.commit_of(repo, WATCHED, dev=True) == head

    (repo / "config" / "tunables.json").write_bytes(b"[]\n")
    with pytest.raises(build_zips.BuildError, match="config/tunables.json"):
        build_zips.commit_of(repo, WATCHED, dev=False)
    assert build_zips.commit_of(repo, WATCHED, dev=True) == head + "+dirty"

    git(repo, "checkout", "-q", "--", "config/tunables.json")
    make_stage(repo, {"render-core/sunroom_render/new/extra.py": b"x\n"})
    with pytest.raises(build_zips.BuildError, match="render-core/sunroom_render/new/extra.py"):
        build_zips.commit_of(repo, WATCHED, dev=False)


def test_the_watched_paths_are_the_designs():
    assert list(build_zips.WATCHED) == WATCHED


def test_UC_23_versions_must_agree(tmp_path):
    core = make_stage(tmp_path / "core", {
        "sunroom_render/__init__.py": b'__version__ = "0.14.0"  # reported in hello\n',
        "pyproject.toml": b'[build-system]\nrequires = ["setuptools>=77"]\n\n[project]\nname = "x"\n'
                          b'version = "0.14.0"\ndependencies = ["a==1"]\n',
    })
    assert build_zips.check_versions(core) == "0.14.0"
    (core / "pyproject.toml").write_bytes(b'[project]\nversion = "0.13.0"\n')
    with pytest.raises(build_zips.BuildError, match=r"0\.14\.0.*0\.13\.0"):
        build_zips.check_versions(core)
    (core / "pyproject.toml").write_bytes(b'[project]\nname = "x"\n[tool.other]\nversion = "0.14.0"\n')
    with pytest.raises(build_zips.BuildError, match="pyproject.toml"):
        build_zips.check_versions(core)
