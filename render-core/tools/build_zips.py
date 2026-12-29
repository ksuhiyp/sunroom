# SPDX-License-Identifier: Apache-2.0
# Copyright (C) 2026 Suhayb.
"""Builds the renderer zips and their manifest (UC-23, BL-033; design §5.1). Standard library only.

    render-core/.venv/bin/python render-core/tools/build_zips.py [--platform windows|linux|all] [--dev] [--out DIR]

Run in WSL; needs git and uv on PATH. Each platform is staged from a pinned, hash-checked Python (downloads are
cached in ~/.cache/sunroom-render) and the hashed wheels of requirements.lock. DIR (default
render-core/dist/<version>/) is replaced only after every asked zip is made; the manifest's path is printed on
stdout, progress on stderr. --dev builds from uncommitted changes (the commit then ends "+dirty"). The same
commit gives the same bytes, with the same zlib and uv."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import platform as host
import re
import shutil
import stat
import struct
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.parse
import urllib.request
import zipfile
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path


class BuildError(Exception):
    """A reason not to build; the message is for the person running the build."""


@dataclass(frozen=True)
class ZipFacts:
    size: int
    sha256: str
    unpacked_size: int
    files: int
    longest_entry: str


ZIP_EPOCH = 315532800  # 1980-01-01 00:00:00 UTC, the zip format's first date
MAX_ENTRY_CHARS = 187  # 260 - 1 - len("C:\\Users\\") - 40 (a user name) - len("\\AppData\\Local\\Sunroom\\")
# The installer unpacks into renderer.new first: it adds 4 characters, inside the 63-character margin measured in P3-4.
DEFLATE_LEVEL = 9
TOP_FOLDER = "renderer/"  # every entry sits under it
# What goes into a zip, or decides what does: the build refuses uncommitted changes here.
WATCHED = (
    "render-core/sunroom_render",
    "config/thresholds.json",
    "config/tunables.json",
    "render-core/requirements.txt",
    "render-core/requirements.lock",
    "render-core/pyproject.toml",
    "render-core/tools/build_zips.py",
    "render-core/LICENSE",
    "render-core/notices",
    "render-core/tools/notices.py",
)


@dataclass(frozen=True)
class Pinned:
    url: str
    sha256: str
    version: str


# python.org's embeddable Python (the one install_windows.sh took) and python-build-standalone release 20261021.
PYTHONS = {
    "windows-x64": Pinned(
        "https://www.python.org/ftp/python/3.13.17/python-3.13.17-embed-amd64.zip",
        "9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38", "3.13.17"),
    "linux-x86_64": Pinned(
        "https://github.com/astral-sh/python-build-standalone/releases/download/20261021/"
        "cpython-3.13.17%2B20261021-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz",
        "f829adc9d888e76c8801b4799ed444188d35239fcae3a9808a99ec5cb0d8d92c", "3.13.17"),
}
# The oldest NVIDIA driver (P3-4 spike S7). Not verified: no older driver can be tried here.
MIN_DRIVER = {
    "windows": "570.65",
    "linux": "570.26",
    "verified": False,
    "sources": [
        "CUDA 12.8 release notes, Toolkit Driver Version: CUDA 12.8 GA, Linux >=570.26, Windows >=570.65",
        "NVIDIA CCCL ptx_isa.h: PTX ISA 8.7 is available from CUDA 12.8, driver r570 "
        "(pyluxcore 2.10.1 pins NVRTC 12.8.93)",
        "OptiX 7.1.0 (ABI 36, LuxCore wheels-v2.10.1 deps/optix-7.1.0): requires R450 or newer, below the CUDA floor",
    ],
}
GLIBC = "2.28"  # pyluxcore's manylinux_2_28 wheel

CACHE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "sunroom-render"
WINDOWS_LAUNCHER = b'@"%~dp0python\\python.exe" -X utf8 -m sunroom_render %*\r\n'
LINUX_LAUNCHER = b'#!/bin/sh\nexec "$(dirname "$0")/python/bin/python3" -I -X utf8 -m sunroom_render "$@"\n'
UV_PLATFORMS = {"windows-x64": "x86_64-pc-windows-msvc", "linux-x86_64": "x86_64-unknown-linux-gnu"}


def _raise(error: OSError) -> None:
    raise error


def _entries(stage: Path) -> list[tuple[str, Path]]:
    """(entry name, file) of everything under stage, sorted by name; BuildError for what may not be zipped."""
    entries = []
    for folder, folders, files in os.walk(stage, onerror=_raise):
        for name in folders + files:
            path = Path(folder, name)
            entry = path.relative_to(stage).as_posix()
            mode = path.lstat().st_mode
            if stat.S_ISLNK(mode):
                raise BuildError(f"symbolic link in the stage: {entry}")
            if name == "__pycache__":
                raise BuildError(f"__pycache__ in the stage: {entry}")
            if stat.S_ISDIR(mode):
                continue
            if not stat.S_ISREG(mode):
                raise BuildError(f"not a regular file: {entry}")
            if not entry.startswith(TOP_FOLDER):
                raise BuildError(f"entry outside {TOP_FOLDER}: {entry}")
            if len(entry) > MAX_ENTRY_CHARS:
                raise BuildError(f"entry too long for Windows ({len(entry)} > {MAX_ENTRY_CHARS} characters): {entry}")
            entries.append((entry, path))
    return sorted(entries)


def write_zip(stage: Path, out: Path, *, source_date: int, executables: frozenset[str]) -> ZipFacts:
    """Zips the files under stage into out. Nothing of the files but their names and bytes goes in: the date is
    source_date, and the mode is 0755 for the entries in executables, else 0644."""
    entries = _entries(stage)  # every refusal comes before out is touched
    date_time = time.gmtime(max(source_date, ZIP_EPOCH))[:6]
    unpacked = 0
    with zipfile.ZipFile(out, "w") as archive:
        for entry, path in entries:
            info = zipfile.ZipInfo(entry, date_time)
            info.create_system = 3  # Unix, on every build host, so external_attr is read as a mode
            info.external_attr = (stat.S_IFREG | (0o755 if entry in executables else 0o644)) << 16
            data = path.read_bytes()
            unpacked += len(data)
            archive.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=DEFLATE_LEVEL)
    with open(out, "rb") as written:
        digest = hashlib.file_digest(written, "sha256").hexdigest()
    return ZipFacts(size=out.stat().st_size, sha256=digest, unpacked_size=unpacked, files=len(entries),
                    longest_entry=max((entry for entry, _ in entries), key=len, default=""))


def manifest(renderer: str, luxcore: str, commit: str, min_driver: dict, zips: list[dict]) -> dict:
    """The design's §5.1 manifest; the zips in the order given, their keys in the design's order."""
    shaped = []
    for one in zips:
        keys = ["platform", "file", "size", "sha256", "unpackedSize", "files", "python"]
        if one["platform"].startswith("linux"):
            keys.append("glibc")
        keys.append("executables")
        shaped.append({key: one[key] for key in keys})
    return {"manifest": 1, "renderer": renderer, "luxcore": luxcore, "commit": commit, "minDriver": min_driver,
            "zips": shaped}


def _git(repo: Path, *args: str) -> str:
    try:
        done = subprocess.run(["git", "-C", str(repo), "-c", "core.quotePath=false", *args], capture_output=True,
                              encoding="utf-8", errors="replace")
    except OSError as error:
        raise BuildError(f"git did not run: {error}") from error
    if done.returncode != 0:
        raise BuildError(f"git {args[0]} failed in {repo}: {done.stderr.strip()}")
    return done.stdout


def source_date(repo: Path) -> int:
    """The last commit's time, which dates every zip entry."""
    return int(_git(repo, "log", "-1", "--format=%ct"))


def commit_of(repo: Path, watched: list[str], dev: bool) -> str:
    """HEAD's hash. Uncommitted or untracked files under watched refuse the build, or with dev add "+dirty"."""
    missing = [path for path in watched if not (repo / path).exists()]
    if missing:  # git ignores a pathspec that matches nothing, which would call a dirty tree clean
        raise BuildError(f"not in {repo}: {', '.join(missing)}")
    head = _git(repo, "rev-parse", "HEAD").strip()
    dirty = _git(repo, "status", "--porcelain", "--untracked-files=all", "--", *watched).rstrip("\n")
    if not dirty:
        return head
    if not dev:
        raise BuildError(f"uncommitted changes in what the zips are built from:\n{dirty}")
    return head + "+dirty"


def check_versions(render_core: Path) -> str:
    """The renderer's version, which the package and pyproject.toml must both state. Read as text, never imported."""
    init = (render_core / "sunroom_render" / "__init__.py").read_text(encoding="utf-8")
    project = (render_core / "pyproject.toml").read_text(encoding="utf-8")
    package = re.search(r'^__version__\s*=\s*"([^"]+)"', init, re.MULTILINE)
    # `version = "..."` of the [project] table only: no line starting another table in between.
    declared = re.search(r'^\[project\][ \t]*\n(?:(?!\[).*\n)*?version\s*=\s*"([^"]+)"', project, re.MULTILINE)
    if package is None:
        raise BuildError('no __version__ = "..." in sunroom_render/__init__.py')
    if declared is None:
        raise BuildError('no version = "..." in the [project] table of pyproject.toml')
    if package[1] != declared[1]:
        raise BuildError(f"versions differ: sunroom_render says {package[1]}, pyproject.toml says {declared[1]}")
    return package[1]


def _progress(message: str) -> None:
    print(f"build_zips: {message}", file=sys.stderr, flush=True)


def _sha256(path: Path) -> str:
    with open(path, "rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def _download(url: str, to: Path) -> None:
    try:
        with urllib.request.urlopen(url, timeout=60) as response, open(to, "wb") as file:
            shutil.copyfileobj(response, file)
    except OSError as error:
        raise BuildError(f"download failed: {url}: {error}") from error


def fetch(pinned: Pinned, cache: Path, download: Callable[[str, Path], None]) -> Path:
    """The pinned file in cache, downloaded when it is absent or its SHA-256 is wrong."""
    path = cache / urllib.parse.unquote(pinned.url.rsplit("/", 1)[1])
    if path.is_file() and _sha256(path) == pinned.sha256:
        return path
    cache.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    try:
        _progress(f"downloading {pinned.url}")
        download(pinned.url, part)
        got = _sha256(part)
        if got != pinned.sha256:
            raise BuildError(f"SHA-256 mismatch for {pinned.url}: expected {pinned.sha256}, got {got}")
        part.replace(path)
    finally:
        part.unlink(missing_ok=True)
    return path


def _remove(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    else:
        path.unlink()


def _strip_records(site: Path) -> None:
    """Drops the RECORD lines of the removed launchers: each holds a hash of a script that names the build PC's
    interpreter, so the zips of two checkouts would differ."""
    for record in site.glob("*.dist-info/RECORD"):
        lines = record.read_bytes().splitlines(keepends=True)
        kept = [line for line in lines
                if not next(csv.reader([line.decode("utf-8")]), [""])[0].startswith(("bin/", "Scripts/"))]
        if len(kept) != len(lines):
            record.write_bytes(b"".join(kept))


def leave_out(python_root: Path, site: Path, platform: str) -> list[str]:
    """Removes what the renderer never uses (design §5.1); the removed paths, relative to python_root."""
    for module in sorted((site / "pyluxcore").rglob("*.py")):
        if b"pyluxcoretest" in module.read_bytes():
            raise BuildError("pyluxcoretest cannot be left out: it is named in "
                             f"{module.relative_to(site).as_posix()}")
    doomed = list(python_root.rglob("__pycache__"))  # bytecode caches: they differ from build to build
    doomed.append(site / "pyluxcoretest")  # LuxCore's own test scenes, shipped inside the pyluxcore wheel
    doomed += [site / "bin", site / "Scripts"]  # console-script launchers uv writes; the renderer runs none
    if platform.startswith("linux"):
        library = python_root / "lib" / "python3.13"
        doomed.append(library / "test")  # the standard library's own tests
        doomed.append(library / "idlelib")  # the IDLE editor
        doomed.append(library / "tkinter")  # the Tk GUI binding; the renderer has no window
        doomed.append(library / "turtledemo")  # turtle graphics demos, which need Tk
        doomed.append(library / "ensurepip")  # installs pip; nothing is installed into a renderer
        doomed += library.glob("lib-dynload/_tkinter*.so")  # tkinter's extension module
        # Berkeley DB (Sleepycat) and gdbm (GPL) are linked into these; the renderer imports neither dbm nor shelve
        doomed += [*library.glob("lib-dynload/_dbm*.so"), *library.glob("lib-dynload/_gdbm*.so")]
        for pattern in ("libtcl*", "libtk*",  # Tcl and Tk, only for tkinter
                        "tcl*/", "tk*/",  # their script folders
                        "itcl*/", "thread*/"):  # the Tcl packages the archive puts beside them
            doomed += (python_root / "lib").glob(pattern)
    removed = []
    for path in sorted(set(doomed)):
        if path.exists() or path.is_symlink():
            _remove(path)
            removed.append(path.relative_to(python_root).as_posix())
    _strip_records(site)
    return removed


def _needed(path: Path) -> set[str]:
    """The DT_NEEDED names of a little-endian ELF64 file; empty for any other file."""
    with open(path, "rb") as file:
        header = file.read(64)
        if len(header) < 64 or header[:6] != b"\x7fELF\x02\x01":
            return set()
        (table,), (size, count) = struct.unpack_from("<Q", header, 0x28), struct.unpack_from("<HH", header, 0x3A)

        def read(offset: int, length: int) -> bytes:
            file.seek(offset)
            return file.read(length)

        sections = [struct.unpack("<IIQQQQIIQQ", read(table + i * size, 64)) for i in range(count)]
        names = set()
        for section in sections:
            if section[1] != 6:  # SHT_DYNAMIC
                continue
            strings = read(sections[section[6]][4], sections[section[6]][5])
            for tag, value in struct.iter_unpack("<qQ", read(section[4], section[5])):
                if tag == 0:  # DT_NULL
                    break
                if tag == 1:  # DT_NEEDED
                    names.add(strings[value:strings.index(b"\0", value)].decode())
        return names


def replace_symlinks(root: Path) -> list[str]:
    """Removes every symbolic link under root. bin/python3, and a link whose name an ELF file asks for, become
    copies of their targets. Returns what was done with each."""
    links, needed = [], set()
    for folder, folders, files in os.walk(root, onerror=_raise):
        for name in folders + files:
            path = Path(folder, name)
            if path.is_symlink():
                links.append(path)
            elif path.is_file():
                needed |= _needed(path)
    copies, done = [], []
    for link in sorted(links):
        entry = link.relative_to(root).as_posix()
        if entry.endswith("/bin/python3") or link.name in needed:
            target = link.resolve()
            if not target.is_file() or not target.is_relative_to(root.resolve()):
                raise BuildError(f"cannot copy the target of {entry}: {os.readlink(link)}")
            copies.append((link, target))
            done.append(f"{entry}: copy of {target.name}")
        else:
            done.append(f"{entry}: dropped")
    for link in links:  # only now: one link may resolve through another
        link.unlink()
    for link, target in copies:
        shutil.copy2(target, link)
    return done


def _normalised(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()  # PEP 503


def installed_dists(site: Path) -> dict[str, str]:
    """{name: version} of the distributions in site, from their METADATA."""
    found = {}
    for info in sorted(site.glob("*.dist-info")):
        try:
            headers = (info / "METADATA").read_text(encoding="utf-8").split("\n\n", 1)[0]
        except OSError as error:
            raise BuildError(f"no METADATA in {info.name}: {error}") from error
        name = re.search(r"^Name:\s*(\S+)", headers, re.MULTILINE)
        version = re.search(r"^Version:\s*(\S+)", headers, re.MULTILINE)
        if name is None or version is None:
            raise BuildError(f"no Name or Version in {info.name}/METADATA")
        if _normalised(name[1]) in found:
            raise BuildError(f"two installations of {name[1]} in {site}")
        found[_normalised(name[1])] = version[1]
    return found


def _locked(lock: Path) -> dict[str, str]:
    lines = re.findall(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([^\s;\\]+)", lock.read_text(encoding="utf-8"), re.MULTILINE)
    return {_normalised(name): version for name, version in lines}


def check_locked(site: Path, lock: Path) -> None:
    locked = _locked(lock)
    wrong = [f"{name} {version} (the lock has {locked.get(name, 'no such package')})"
             for name, version in installed_dists(site).items() if locked.get(name) != version]
    if wrong:
        raise BuildError(f"installed but not as {lock.name} says: {', '.join(wrong)}")


def build_info(*, renderer: str, platform: str, commit: str, source_date: int, luxcore: str, python: str,
               lock: Path, uv: str) -> bytes:
    """renderer/build-info.json: what made the zip. No build time, so that a rebuild gives the same bytes."""
    info = {"renderer": renderer, "platform": platform, "commit": commit, "sourceDate": source_date,
            "luxcore": luxcore, "python": python, "lockSha256": _sha256(lock),
            "tools": {"uv": uv, "buildPython": host.python_version(), "zlib": zlib.ZLIB_RUNTIME_VERSION}}
    return (json.dumps(info, indent=2, sort_keys=True) + "\n").encode()


def _run(command: list[str]) -> str:
    """stdout of command; its stderr goes to ours."""
    try:
        return subprocess.run(command, check=True, stdout=subprocess.PIPE, encoding="utf-8").stdout
    except (OSError, subprocess.CalledProcessError) as error:
        raise BuildError(f"{command[0]} failed: {error}") from error


def _copy_package(repo: Path, site: Path) -> None:
    """The files git tracks under sunroom_render, and the config next to the schema in data/ (ruling R2)."""
    source = "render-core/sunroom_render/"
    tracked = [name for name in _git(repo, "ls-files", "-z", "--", source).split("\0") if name]
    if not tracked:
        raise BuildError(f"git tracks no file under {source}")
    for name in tracked:
        to = site / "sunroom_render" / name.removeprefix(source)
        to.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(repo / name, to)
    data = site / "sunroom_render" / "data"
    data.mkdir(parents=True, exist_ok=True)
    for name in ("thresholds.json", "tunables.json"):
        shutil.copyfile(repo / "config" / name, data / name)


def stage(platform: str, work: Path, repo: Path, commit: str, date: int) -> tuple[Path, frozenset[str]]:
    """Builds renderer/ for platform under work; the folder to zip, and the entries that must be executable."""
    pinned = PYTHONS[platform]
    archive = fetch(pinned, CACHE, _download)
    root = work / platform
    renderer = root / "renderer"
    python = renderer / "python"
    renderer.mkdir(parents=True)
    windows = platform.startswith("windows")
    _progress(f"{platform}: unpacking {archive.name}")
    if windows:
        with zipfile.ZipFile(archive) as embedded:
            embedded.extractall(python)
        # python313._pth switches off `site` and the working directory: site-packages must be listed in it.
        pth = python / "python313._pth"
        text = pth.read_bytes()
        if text and not text.endswith(b"\n"):
            text += b"\r\n"
        pth.write_bytes(text + b"Lib\\site-packages\r\nimport site\r\n")
        site = python / "Lib" / "site-packages"
        launcher, executables = renderer / "sunroom-render.cmd", frozenset()
        launcher.write_bytes(WINDOWS_LAUNCHER)
    else:
        with tarfile.open(archive) as unpacked:
            unpacked.extractall(renderer, filter="data")  # the archive's one top folder is python/
        site = python / "lib" / "python3.13" / "site-packages"
        # The archive brings pip, which is not in the lock: site-packages holds the lock's packages only.
        for path in site.iterdir():
            if path.name != "README.txt":
                _remove(path)
        for path in python.glob("bin/pip*"):
            path.unlink()
        launcher = renderer / "sunroom-render"
        launcher.write_bytes(LINUX_LAUNCHER)
        executables = frozenset({"renderer/python/bin/python3", "renderer/sunroom-render"})
    launcher.chmod(0o755)
    site.mkdir(parents=True, exist_ok=True)
    lock = repo / "render-core" / "requirements.lock"
    _progress(f"{platform}: installing the wheels of {lock.name}")
    _run(["uv", "pip", "install", "--quiet", "--python-platform", UV_PLATFORMS[platform], "--python-version", "3.13",
          "--target", str(site), "--require-hashes", "--only-binary", ":all:", "--link-mode", "copy",
          "-r", str(lock)])
    (site / ".lock").unlink(missing_ok=True)  # uv's own lock file, not part of any wheel
    _copy_package(repo, site)
    (renderer / "build-info.json").write_bytes(build_info(
        renderer=check_versions(repo / "render-core"), platform=platform, commit=commit, source_date=date,
        luxcore=_locked(lock)["pyluxcore"], python=pinned.version, lock=lock, uv=_run(["uv", "--version"]).strip()))
    _progress(f"{platform}: left out {len(leave_out(python, site, platform))} files and folders")
    done = replace_symlinks(root)
    if done:
        copies = [line for line in done if not line.endswith(": dropped")]
        _progress(f"{platform}: {len(done)} symbolic links, {len(done) - len(copies)} dropped; {copies}")
    check_locked(site, lock)
    write_licence_and_notices(renderer, platform, repo)
    return root, executables


def write_licence_and_notices(renderer: Path, platform: str, repo: Path) -> None:
    """renderer/LICENSE (render-core/LICENSE, Apache-2.0) and renderer/THIRD-PARTY-NOTICES.txt, made from the finished
    tree and render-core/notices/catalogue.json (design P3-6 section 5.3); a library or wheel the notices cannot cover
    fails the build."""
    import notices  # here, not at the top: notices imports this module for BuildError

    shutil.copyfile(repo / "render-core" / "LICENSE", renderer / "LICENSE")
    (renderer / "THIRD-PARTY-NOTICES.txt").write_bytes(
        notices.render(renderer, platform, repo / "render-core" / "notices" / "catalogue.json"))
    _progress(f"{platform}: wrote LICENSE and THIRD-PARTY-NOTICES.txt")


def check_replaceable(out: Path) -> None:
    """A wrong --out must not cost anyone files: only an empty folder or an earlier build is replaced."""
    if not out.exists():
        return
    if not out.is_dir():
        raise BuildError(f"{out} is not a folder")
    others = sorted(path.name for path in out.iterdir() if not path.name.startswith("sunroom-renderer-"))
    if others:
        raise BuildError(f"{out} holds other files ({', '.join(others[:3])}); it is not replaced")


def build(repo: Path, platforms: list[str], out: Path, dev: bool) -> Path:
    """Builds the zips and the manifest into out, replacing it at the end; the manifest's path."""
    check_replaceable(out)
    commit = commit_of(repo, list(WATCHED), dev)
    date = source_date(repo)
    renderer = check_versions(repo / "render-core")
    luxcore = _locked(repo / "render-core" / "requirements.lock")["pyluxcore"]
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".build-", dir=out.parent) as temporary:
        made = Path(temporary) / "out"
        made.mkdir()
        zips = []
        for platform in platforms:
            root, executables = stage(platform, Path(temporary), repo, commit, date)
            name = f"sunroom-renderer-{renderer}-{platform}.zip"
            _progress(f"{platform}: writing {name}")
            facts = write_zip(root, made / name, source_date=date, executables=executables)
            _progress(f"{platform}: {facts.files} files, {facts.unpacked_size} bytes unpacked, {facts.size} zipped; "
                      f"longest entry ({len(facts.longest_entry)} characters): {facts.longest_entry}")
            zips.append({"platform": platform, "file": name, "size": facts.size, "sha256": facts.sha256,
                         "unpackedSize": facts.unpacked_size, "files": facts.files,
                         "python": PYTHONS[platform].version, "glibc": GLIBC, "executables": sorted(executables)})
        manifest_name = f"sunroom-renderer-{renderer}-manifest.json"
        (made / manifest_name).write_text(
            json.dumps(manifest(renderer, luxcore, commit, MIN_DRIVER, zips), indent=2) + "\n",
            encoding="utf-8", newline="\n")
        check_replaceable(out)
        if out.exists():
            out.rename(Path(temporary) / "old")
        made.rename(out)
    return out / manifest_name


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Builds the renderer zips and their manifest.")
    parser.add_argument("--platform", choices=("windows", "linux", "all"), default="all")
    parser.add_argument("--dev", action="store_true", help="build from uncommitted changes")
    parser.add_argument("--out", type=Path, help="default render-core/dist/<version>/")
    args = parser.parse_args(argv)
    platforms = [name for name in PYTHONS if args.platform == "all" or name.startswith(args.platform + "-")]
    try:
        repo = Path(_git(Path(__file__).resolve().parent, "rev-parse", "--show-toplevel").rstrip("\n"))
        out = args.out or repo / "render-core" / "dist" / check_versions(repo / "render-core")
        print(build(repo, platforms, out.resolve(), args.dev))
    except BuildError as error:
        print(f"build_zips: error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.modules.setdefault("build_zips", sys.modules[__name__])  # so notices raises this module's BuildError
    sys.exit(main())
