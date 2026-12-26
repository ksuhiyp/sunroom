# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Builds the renderer zips and their manifest (UC-23, BL-033; design §5.1). Standard library only.

This file holds the deterministic zip writer, the manifest, and the build's refusals: a dirty checkout and
mismatched versions. The same stage and source date give the same bytes (with the same zlib)."""
from __future__ import annotations

import hashlib
import os
import re
import stat
import subprocess
import time
import zipfile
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
)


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
