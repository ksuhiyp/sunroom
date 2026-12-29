# SPDX-License-Identifier: Apache-2.0
# Copyright (C) 2026 Suhayb.
"""tools/build_zips.py (UC-23, BL-033): the renderer zips are deterministic, their manifest has the design's shape
(§5.1), and a dirty checkout or mismatched versions refuse the build. Small stages and temporary git repositories."""
import hashlib
import json
import os
import random
import struct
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
    "render-core/LICENSE", "render-core/notices", "render-core/tools/notices.py",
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
        "render-core/tools/build_zips.py": b"a\n", "README": b"a\n", "render-core/LICENSE": b"a\n",
        "render-core/notices/catalogue.json": b"{}\n", "render-core/tools/notices.py": b"a\n",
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

    # git ignores a pathspec that matches nothing, so a root without the watched paths would read as clean
    for dev in (False, True):
        with pytest.raises(build_zips.BuildError, match="render-core/sunroom_render"):
            build_zips.commit_of(repo / "render-core", WATCHED, dev=dev)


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


def files_of(root: Path) -> set:
    return {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_symlink() or not p.is_dir()}


def pinned(data: bytes) -> "build_zips.Pinned":
    return build_zips.Pinned("https://example.invalid/a/py%2B1.zip", hashlib.sha256(data).hexdigest(), "3.13.17")


def downloader(data: bytes, calls: list):
    def download(url: str, to: Path) -> None:
        calls.append(url)
        to.write_bytes(data)
    return download


def test_fetch_uses_a_good_cached_file_without_downloading(tmp_path):
    (tmp_path / "py+1.zip").write_bytes(b"good")
    calls = []
    assert build_zips.fetch(pinned(b"good"), tmp_path, downloader(b"other", calls)) == tmp_path / "py+1.zip"
    assert calls == []


def test_fetch_replaces_a_corrupt_cached_file(tmp_path):
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "py+1.zip").write_bytes(b"corrupt")
    calls = []
    got = build_zips.fetch(pinned(b"good"), cache, downloader(b"good", calls))
    assert got.read_bytes() == b"good" and len(calls) == 1
    assert files_of(cache) == {"py+1.zip"}


def test_fetch_refuses_a_download_that_does_not_match(tmp_path):
    cache = tmp_path / "new" / "cache"
    want = pinned(b"good")
    with pytest.raises(build_zips.BuildError) as raised:
        build_zips.fetch(want, cache, downloader(b"bad", []))
    for part in (want.url, want.sha256, hashlib.sha256(b"bad").hexdigest()):
        assert part in str(raised.value)
    assert files_of(cache) == set()


def test_the_pins_are_the_plans():
    windows, linux = build_zips.PYTHONS["windows-x64"], build_zips.PYTHONS["linux-x86_64"]
    assert windows.url == "https://www.python.org/ftp/python/3.13.17/python-3.13.17-embed-amd64.zip"
    assert windows.sha256 == "9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38"
    assert linux.url == ("https://github.com/astral-sh/python-build-standalone/releases/download/20261021/"
                         "cpython-3.13.17%2B20261021-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz")
    assert linux.sha256 == "f829adc9d888e76c8801b4799ed444188d35239fcae3a9808a99ec5cb0d8d92c"
    assert windows.version == linux.version == "3.13.17"
    assert (build_zips.GLIBC, build_zips.MIN_DRIVER["windows"], build_zips.MIN_DRIVER["linux"],
            build_zips.MIN_DRIVER["verified"]) == ("2.28", "570.65", "570.26", False)


SITE = "lib/python3.13/site-packages"
LEFT_OUT = [
    "lib/python3.13/__pycache__/os.pyc", f"{SITE}/numpy/__pycache__/a.pyc",
    f"{SITE}/pyluxcoretest/scene.py", f"{SITE}/bin/f2py", f"{SITE}/Scripts/f2py.exe",
    "lib/python3.13/test/t.py", "lib/python3.13/idlelib/i.py", "lib/python3.13/tkinter/__init__.py",
    "lib/python3.13/turtledemo/t.py", "lib/python3.13/ensurepip/e.py",
    "lib/python3.13/lib-dynload/_tkinter.cpython-313-x86_64-linux-gnu.so",
    "lib/libtcl9.0.so", "lib/libtcl9tk9.0.so", "lib/libtk9.0.so", "lib/tcl9/9.0/a.tm", "lib/tcl9.0/init.tcl",
    "lib/tk9.0/tk.tcl", "lib/itcl4.3.8/itcl.so", "lib/thread3.0.6/thread.so",
]
KEPT = [
    "bin/python3.13", "lib/libpython3.13.so.1.0", "lib/python3.13/os.py", "lib/python3.13/threading.py",
    "lib/python3.13/dbm/__init__.py", f"{SITE}/numpy/__init__.py", f"{SITE}/nvidia/cuda_nvrtc/bin/x.so",
]


def test_UC_23_the_leave_out_list_is_removed(tmp_path):
    record = f"{SITE}/numpy-2.5.5.dist-info/RECORD"
    python = make_stage(tmp_path / "python", {name: b"x" for name in LEFT_OUT + KEPT})
    make_stage(python, {record: b"numpy/__init__.py,sha256=a,1\nbin/f2py,sha256=b,2\n"
                                b"../../Scripts/f2py.exe,sha256=c,3\n"})
    removed = build_zips.leave_out(python, python / SITE, "linux-x86_64")
    assert files_of(python) == set(KEPT) | {record}
    assert f"{SITE}/pyluxcoretest" in removed and "lib/python3.13/test" in removed and "lib/tcl9.0" in removed
    # the launchers' RECORD lines hold a hash of the build PC's interpreter path, so they go with the files
    assert (python / record).read_bytes() == b"numpy/__init__.py,sha256=a,1\n../../Scripts/f2py.exe,sha256=c,3\n"


def test_the_linux_zip_leaves_out_dbm(tmp_path):
    """Berkeley DB (Sleepycat) and gdbm (GPL) are linked into these modules, and the renderer imports neither
    (ruling R-t6a)."""
    dynload = "lib/python3.13/lib-dynload"
    modules = [f"{dynload}/_dbm.cpython-313-x86_64-linux-gnu.so", f"{dynload}/_gdbm.cpython-313-x86_64-linux-gnu.so"]
    linux = make_stage(tmp_path / "linux", {name: b"x" for name in modules + [f"{dynload}/_other.so"]})
    assert build_zips.leave_out(linux, linux / SITE, "linux-x86_64") == modules
    assert files_of(linux) == {f"{dynload}/_other.so"}
    embedded = {"_dbm.pyd", "Lib/dbm/__init__.py", *modules}
    windows = make_stage(tmp_path / "windows", {name: b"x" for name in embedded})
    assert build_zips.leave_out(windows, windows / "Lib" / "site-packages", "windows-x64") == []
    assert files_of(windows) == embedded


def test_pyluxcoretest_is_kept_out_only_when_nothing_imports_it(tmp_path):
    python = make_stage(tmp_path / "python", {
        "Lib/site-packages/pyluxcore/a.py": b"import pyluxcoretest\n",
        "Lib/site-packages/pyluxcoretest/scene.py": b"x",
    })
    before = files_of(python)
    with pytest.raises(build_zips.BuildError, match="pyluxcore/a.py"):
        build_zips.leave_out(python, python / "Lib" / "site-packages", "windows-x64")
    assert files_of(python) == before


def elf_needing(name: str) -> bytes:
    """A little-endian ELF64 with just a dynamic section (one DT_NEEDED) and its string table."""
    strings = b"\0" + name.encode() + b"\0"
    dynamic = struct.pack("<qQqQ", 1, 1, 0, 0)
    header = bytearray(64)
    header[:6] = b"\x7fELF\x02\x01"
    struct.pack_into("<Q", header, 0x28, 64 + len(strings) + len(dynamic))
    struct.pack_into("<HH", header, 0x3A, 64, 2)
    dynamic_section = struct.pack("<IIQQQQIIQQ", 0, 6, 0, 0, 64 + len(strings), len(dynamic), 1, 0, 8, 16)
    string_section = struct.pack("<IIQQQQIIQQ", 0, 3, 0, 0, 64, len(strings), 0, 0, 1, 0)
    # section 0 is the dynamic section here; its sh_link names section 1, the strings
    return bytes(header) + strings + dynamic + dynamic_section + string_section


def test_symlinks_become_copies_or_go(tmp_path):
    root = make_stage(tmp_path / "s", {
        "renderer/python/bin/python3.13": elf_needing("libx.so.1"),
        "renderer/python/lib/libx.so.1.2": b"library",
        "renderer/python/share/a": b"a",
    })
    python = root / "renderer" / "python"
    (python / "bin" / "python3").symlink_to("python3.13")
    (python / "bin" / "python").symlink_to("python3")
    (python / "lib" / "libx.so.1").symlink_to("libx.so.1.2")
    (python / "lib" / "libx.so").symlink_to("libx.so.1")
    (python / "share" / "b").symlink_to("a")
    (python / "share" / "gone").symlink_to("nothing")
    done = build_zips.replace_symlinks(root)
    assert not any(p.is_symlink() for p in root.rglob("*"))
    assert (python / "bin" / "python3").read_bytes() == elf_needing("libx.so.1")
    assert (python / "lib" / "libx.so.1").read_bytes() == b"library"
    assert not (python / "bin" / "python").exists() and not (python / "lib" / "libx.so").exists()
    assert not (python / "share" / "b").exists() and len(done) == 6


def test_a_needed_link_that_leaves_the_stage_is_refused(tmp_path):
    root = make_stage(tmp_path / "s", {"renderer/python/bin/keep": b"k"})
    (tmp_path / "outside").write_bytes(b"o")
    (root / "renderer" / "python" / "bin" / "python3").symlink_to(tmp_path / "outside")
    with pytest.raises(build_zips.BuildError, match="python3"):
        build_zips.replace_symlinks(root)


def test_UC_23_every_installed_package_is_in_the_lock(tmp_path):
    lock = tmp_path / "lock"
    lock.write_text("# c\njsonschema-specifications==2025.9.1 \\\n    --hash=sha256:00\n"
                    "nvidia-cuda-nvrtc-cu12==12.8.93 ; sys_platform != 'darwin' \\\n    --hash=sha256:00\n")
    site = make_stage(tmp_path / "site", {
        "jsonschema_specifications-2025.9.1.dist-info/METADATA":
            b"Metadata-Version: 2.1\nName: jsonschema_specifications\nVersion: 2025.9.1\n\nName: body\n",
        "n.dist-info/METADATA": b"Name: NVIDIA.cuda_nvrtc-cu12\nVersion: 12.8.93\n",
    })
    assert build_zips.installed_dists(site) == {"jsonschema-specifications": "2025.9.1",
                                                "nvidia-cuda-nvrtc-cu12": "12.8.93"}
    build_zips.check_locked(site, lock)
    make_stage(site, {"pip-26.2.2.dist-info/METADATA": b"Name: pip\nVersion: 26.2.2\n"})
    with pytest.raises(build_zips.BuildError, match="pip 26.2.2"):
        build_zips.check_locked(site, lock)
    make_stage(site, {"pip-26.2.2.dist-info/METADATA": b"Name: jsonschema\nVersion: 1\n"})
    lock.write_text(lock.read_text() + "jsonschema==4.26.0\n")
    with pytest.raises(build_zips.BuildError, match=r"jsonschema 1 .*4\.26\.0"):
        build_zips.check_locked(site, lock)


def test_the_launchers_are_exact():
    assert build_zips.WINDOWS_LAUNCHER == b'@"%~dp0python\\python.exe" -X utf8 -m sunroom_render %*\r\n'
    assert build_zips.LINUX_LAUNCHER == (b'#!/bin/sh\n'
                                         b'exec "$(dirname "$0")/python/bin/python3" -I -X utf8 -m sunroom_render "$@"\n')


def test_build_info_has_no_time_and_sorted_keys(tmp_path):
    lock = tmp_path / "lock"
    lock.write_bytes(b"pyluxcore==2.10.1\n")
    args = dict(renderer="0.14.0", platform="windows-x64", commit="c" * 40, source_date=1766700000,
                luxcore="2.10.1", python="3.13.17", lock=lock, uv="uv 1")
    data = build_zips.build_info(**args)
    info = json.loads(data)
    assert list(info) == ["commit", "lockSha256", "luxcore", "platform", "python", "renderer", "sourceDate",
                          "tools"]
    assert list(info["tools"]) == ["buildPython", "uv", "zlib"]
    assert info["sourceDate"] == 1766700000 and info["lockSha256"] == hashlib.sha256(lock.read_bytes()).hexdigest()
    assert data.endswith(b"}\n") and b'\n  "commit"' in data
    time.sleep(0.01)
    assert build_zips.build_info(**args) == data


def test_an_out_folder_with_other_files_is_not_replaced(tmp_path):
    out = make_stage(tmp_path / "out", {"notes.txt": b"mine"})
    with pytest.raises(build_zips.BuildError, match="notes.txt"):
        build_zips.check_replaceable(out)
    build_zips.check_replaceable(tmp_path / "absent")
    build_zips.check_replaceable(make_stage(tmp_path / "old", {"sunroom-renderer-1-manifest.json": b"{}"}))


def test_the_stage_writes_the_licence_and_the_notices(tmp_path, monkeypatch):
    """stage() puts renderer/LICENSE (render-core/LICENSE) and renderer/THIRD-PARTY-NOTICES.txt (notices.render of
    the finished tree) into the zip's folder. The download, uv and the package copy are stood in for."""
    archive = tmp_path / "embed.zip"
    with zipfile.ZipFile(archive, "w") as embedded:
        embedded.writestr("python313._pth", "python313.zip\r\n.\r\n")
        embedded.writestr("LICENSE.txt", "PSF\r\n")
    repo = make_stage(tmp_path / "repo", {
        "render-core/LICENSE": b"Apache License 2.0, the renderer's\n",
        "render-core/requirements.lock": b"pyluxcore==2.10.1\nnvidia-cuda-nvrtc-cu12==12.8.93\n",
        "render-core/notices/texts/tbb.txt": b"oneTBB licence\n",
        "render-core/notices/nvrtc-terms.txt": b"Terms for NVRTC\n",
    })
    catalogue = {
        "catalogue": 1, "renderer": {"licence": "Apache-2.0", "file": "LICENSE", "parts": []},
        "python": [{"platform": "windows-x64", "project": "Python", "version": "3.13.17", "licence": "PSF-2.0",
                    "url": "https://python.example.invalid", "file": "python/LICENSE.txt"}],
        "native": [{"pattern": "tbb12.dll", "project": "oneTBB", "version": "2021.12.0", "licence": "Apache-2.0",
                    "url": "https://tbb.example.invalid", "text": "tbb.txt", "source": "https://example.invalid",
                    "sha256": hashlib.sha256(b"oneTBB licence\n").hexdigest()}],
        "linkedSource": "the recipe", "linked": [],
        "nvrtc": {"licence": "nvidia_cuda_nvrtc_cu12-12.8.93.dist-info/License.txt", "terms": "nvrtc-terms.txt",
                  "termsSha256": hashlib.sha256(b"Terms for NVRTC\n").hexdigest()},
    }
    (repo / "render-core" / "notices" / "catalogue.json").write_text(json.dumps(catalogue), encoding="utf-8")

    def run(command):
        if command[:2] == ["uv", "--version"]:
            return "uv 0.0.0\n"
        site = Path(command[command.index("--target") + 1])
        make_stage(site, {
            "pyluxcore-2.10.1.dist-info/METADATA": b"Name: pyluxcore\nVersion: 2.10.1\n",
            "pyluxcore-2.10.1.dist-info/licenses/COPYING.txt": b"apache\n",
            "pyluxcore.libs/tbb12-7068ce00f0c1630d4624a94b3ebf9508.dll": b"MZ",
            "nvidia_cuda_nvrtc_cu12-12.8.93.dist-info/METADATA": b"Name: nvidia-cuda-nvrtc-cu12\nVersion: 12.8.93\n",
            "nvidia_cuda_nvrtc_cu12-12.8.93.dist-info/License.txt": b"EULA\n",
        })
        return ""

    monkeypatch.setattr(build_zips, "fetch", lambda pinned, cache, download: archive)
    monkeypatch.setattr(build_zips, "_run", run)
    monkeypatch.setattr(build_zips, "_copy_package", lambda repo, site: make_stage(site, {
        "sunroom_render/__init__.py": b'__version__ = "0.15.1"\n'}))
    monkeypatch.setattr(build_zips, "check_versions", lambda core: "0.15.1")
    root, _ = build_zips.stage("windows-x64", tmp_path / "work", repo, "c" * 40, 1766700000)
    renderer = root / "renderer"
    assert (renderer / "LICENSE").read_bytes() == b"Apache License 2.0, the renderer's\n"
    text = (renderer / "THIRD-PARTY-NOTICES.txt").read_bytes()
    assert b"pyluxcore 2.10.1" in text and b"pyluxcore.libs/tbb12-7068ce00f0c1630d4624a94b3ebf9508.dll" in text
    assert text.endswith(b"Terms for NVRTC\n")
    entries = [entry for entry, _ in build_zips._entries(root)]
    assert "renderer/LICENSE" in entries and "renderer/THIRD-PARTY-NOTICES.txt" in entries
