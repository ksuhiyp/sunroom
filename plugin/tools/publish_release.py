#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Suhayb.
"""Publishes a release's files on GitHub (P3-6, design section 5.1 steps 8 to 10). Standard library only; needs `gh`,
signed in, and what release_check.py needs.

    render-core/.venv/bin/python plugin/tools/publish_release.py publish --tag v0.9.0 --assets DIR \\
        --notes docs/release/v0.9.0.md [--dry-run]
    render-core/.venv/bin/python plugin/tools/publish_release.py final --tag v0.9.0
    render-core/.venv/bin/python plugin/tools/publish_release.py supersede --tag v0.9.0 --by v0.9.1

`publish` refuses notes whose bytes differ from the tag's, runs release_check.py, makes the pre-release (or uses the one there), uploads DIR's .sh3p, renderer zips,
manifest and a SHA256SUMS, then downloads each file from its public address, without signing in, and compares. A
published name never gets other bytes: every file the release holds already is compared before anything is uploaded,
one that differs ends the run, one that is the same is skipped, and nothing is ever overwritten. A second run is
therefore safe. `final` drops the pre-release mark; `supersede` points an old release's notes to a newer one.

Exit 0: done; 1: refused or failed; 2: a tool, a file or a folder is missing. release_check's own 1 and 2 are passed
on."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shlex
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path

REPOSITORY = "ksuhiyp/sunroom"
DOWNLOADS = f"https://github.com/{REPOSITORY}/releases/download"
PAGES = f"https://github.com/{REPOSITORY}/releases/tag"
RELEASE_CHECK = Path(__file__).with_name("release_check.py")
ASSET_PATTERNS = ("*.sh3p", "sunroom-renderer-*.zip", "sunroom-renderer-*-manifest.json")
SUMS = "SHA256SUMS"
_TAG = re.compile(r"v(\d+\.\d+\.\d+)")

Runner = Callable[[list[str]], subprocess.CompletedProcess]


class Refused(Exception):
    """The run ends here, with this exit code."""

    def __init__(self, message: str, code: int = 1):
        super().__init__(message)
        self.code = code


def run_gh(args: list[str]) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(args, capture_output=True, text=True, encoding="utf-8")
    except OSError as error:
        raise Refused(f"gh cannot be run: {error}", 2) from error


def run_release_check(assets: Path, tag: str) -> int:
    """release_check.py's exit code; its report goes to stdout."""
    sys.stdout.flush()
    return subprocess.run(release_check_command(assets, tag)).returncode


def release_check_command(assets: Path, tag: str) -> list[str]:
    return [sys.executable, str(RELEASE_CHECK), "--assets", str(assets), "--tag", tag]


class GitHub:
    """The `gh release` calls, all through one runner."""

    def __init__(self, runner: Runner):
        self.runner = runner

    def command(self, verb: str, tag: str, *args: str) -> list[str]:
        files = args[:1] if verb == "upload" else ()  # upload's file goes right after the tag
        return ["gh", "release", verb, tag, *files, "--repo", REPOSITORY, *args[len(files):]]

    def call(self, verb: str, tag: str, *args: str) -> str:
        done = self.runner(self.command(verb, tag, *args))
        if done.returncode:
            raise Refused(f"gh release {verb} {tag} failed: {done.stderr.strip()}")
        return done.stdout

    def view(self, tag: str, fields: str) -> dict | None:
        """The release, or None when there is none. Any other failure ends the run."""
        done = self.runner(self.command("view", tag, "--json", fields))
        if done.returncode:
            if "release not found" in done.stderr:
                return None
            raise Refused(f"gh release view {tag} failed: {done.stderr.strip()}")
        return json.loads(done.stdout)


def digest(path: Path) -> tuple[int, str]:
    with path.open("rb") as file:
        return path.stat().st_size, hashlib.file_digest(file, "sha256").hexdigest()


def asset_files(folder: Path) -> list[Path]:
    """The files to publish. Anything else in the folder ends the run: it is not clear that it may be published."""
    if not folder.is_dir():
        raise Refused(f"no such assets folder: {folder}", 2)
    files = []
    for path in sorted(folder.iterdir()):
        if path.name == SUMS and path.is_file():
            continue  # written anew from the files
        if not path.is_file() or not any(path.match(pattern) for pattern in ASSET_PATTERNS):
            raise Refused(f"{path.name} in {folder} is not a release file")
        files.append(path)
    if not files:
        raise Refused(f"no release file in {folder}")
    return files


def tagged_notes(notes: Path, tag: str) -> str:
    """The notes' text, only when the tag holds these very bytes: the checks read what is committed, so an edit that
    is not would be published unscanned."""
    try:
        data = notes.read_bytes()
    except OSError as error:
        raise Refused(f"the notes cannot be read: {notes} ({error.strerror})", 2) from error
    path = notes.resolve()
    try:
        held = subprocess.run(["git", "-C", str(path.parent), "cat-file", "blob", f"refs/tags/{tag}:./{path.name}"],
                              capture_output=True)
    except OSError as error:
        raise Refused(f"git cannot be run: {error}", 2) from error
    if held.returncode:
        raise Refused(f"{notes} cannot be compared with the tag {tag}: "
                      f"{held.stderr.decode('utf-8', 'replace').strip()}")
    if held.stdout != data:
        raise Refused(f"{notes} differs from the one the tag {tag} holds: nothing was published. Publish the tagged "
                      f"notes (git show {tag}:<path>)")
    return data.decode("utf-8")


def checksum_table(digests: dict[str, tuple[int, str]]) -> str:
    rows = "".join(f"| `{name}` | `{sha}` |\n" for name, (_, sha) in sorted(digests.items()) if name != SUMS)
    return f"\n## Checksums\n\n| File | SHA-256 |\n| --- | --- |\n{rows}"


def release_digest(github: GitHub, tag: str, asset: dict) -> tuple[int, str]:
    """Size and SHA-256 of a file the release holds; fetched through gh when GitHub's list gives no hash."""
    listed = str(asset.get("digest") or "")
    if listed.startswith("sha256:"):
        return asset["size"], listed.removeprefix("sha256:")
    with tempfile.TemporaryDirectory() as temporary:
        github.call("download", tag, "--pattern", asset["name"], "--dir", temporary)
        return digest(Path(temporary) / asset["name"])


def missing_files(github: GitHub, tag: str, files: list[Path],
                  digests: dict[str, tuple[int, str]]) -> list[Path]:
    """The files the release does not hold yet. One it holds with other bytes ends the run."""
    release = github.view(tag, "assets,isDraft")
    if release is None:
        raise Refused(f"the release {tag} is gone")
    if release.get("isDraft"):
        raise Refused(f"the release {tag} is a draft, which nobody can download: publish or delete it first")
    held = {asset["name"]: asset for asset in release["assets"]}
    other = [path.name for path in files
             if path.name in held and release_digest(github, tag, held[path.name]) != digests[path.name]]
    if other:
        raise Refused(f"the release {tag} holds other bytes under {', '.join(other)}. A published name never gets "
                      "other bytes: a fix is a new version")
    return [path for path in files if path.name not in held]


def read_back(base: str, tag: str, digests: dict[str, tuple[int, str]]) -> list[str]:
    """Each file from its public address, with no token: what differs from the local file."""
    findings = []
    for name, expected in digests.items():
        url = f"{base}/{tag}/{urllib.parse.quote(name)}"
        sha, size = hashlib.sha256(), 0
        try:
            with urllib.request.urlopen(url, timeout=120) as answer:
                while block := answer.read(1 << 20):
                    sha.update(block)
                    size += len(block)
        except OSError as error:
            findings.append(f"{name}: {url} cannot be downloaded: {error}")
            continue
        if (size, sha.hexdigest()) != expected:
            findings.append(f"{name}: {url} gives {size} bytes, SHA-256 {sha.hexdigest()}; the local file has "
                            f"{expected[0]} bytes, {expected[1]}")
        else:
            print(f"read back: {name}, {size} bytes, {sha.hexdigest()}")
    return findings


def publish(args, github: GitHub, release_check: Callable[[Path, str], int], download_base: str) -> None:
    title = f"Sunroom {_TAG.fullmatch(args.tag)[1]}"
    if args.dry_run:  # runs nothing, so it does not ask git either
        try:
            notes = args.notes.read_text(encoding="utf-8")
        except OSError as error:
            raise Refused(f"the notes cannot be read: {args.notes} ({error.strerror})", 2) from error
    else:
        notes = tagged_notes(args.notes, args.tag)
    files = asset_files(args.assets)

    if not args.dry_run:
        code = release_check(args.assets, args.tag)
        if code:
            raise Refused("release_check.py failed: nothing was published", code)

    with tempfile.TemporaryDirectory() as temporary:
        digests = {path.name: digest(path) for path in files}
        sums = Path(temporary) / SUMS
        sums.write_bytes("".join(f"{sha}  {name}\n" for name, (_, sha) in sorted(digests.items())).encode())
        files.append(sums)
        digests[SUMS] = digest(sums)
        full_notes = Path(temporary) / "notes.md"
        full_notes.write_text(notes.rstrip("\n") + "\n" + checksum_table(digests), encoding="utf-8")
        create = ("--prerelease", "--verify-tag", "--title", title, "--notes-file", str(full_notes))

        if args.dry_run:
            print("# dry run: nothing below is run")
            print(f"# a run refuses {args.notes} unless the tag {args.tag} holds the same bytes")
            print(shlex.join(release_check_command(args.assets, args.tag)))
            print(shlex.join(github.command("view", args.tag, "--json", "assets,isDraft")))
            print("# only if there is no release yet:")
            print(shlex.join(github.command("create", args.tag, *create)))
            print("# each only if the release does not hold the file; one it holds with other bytes ends the run:")
            for path in files:
                print(shlex.join(github.command("upload", args.tag, str(path))))
            print("# then each of these, downloaded without signing in and compared:")
            for name in digests:
                print(f"{download_base}/{args.tag}/{urllib.parse.quote(name)}")
            print(f"# {full_notes.name} (temporary) and {SUMS} hold:")
            print(full_notes.read_text(encoding="utf-8"))
            return

        if github.view(args.tag, "assets,isDraft") is None:
            github.call("create", args.tag, *create)
            print(f"created the pre-release {args.tag}")
        # every file is compared before the first upload, so a refused run leaves the release as it was
        wanted = missing_files(github, args.tag, files, digests)
        for path in files:
            if path not in wanted:
                print(f"there already, the same: {path.name}")
        for path in wanted:
            if path in missing_files(github, args.tag, files, digests):  # listed again before each upload
                github.call("upload", args.tag, str(path))
                print(f"uploaded: {path.name}")

    findings = read_back(download_base, args.tag, digests)
    if findings:
        raise Refused("the published files differ:\n  " + "\n  ".join(findings))
    print(f"published: {PAGES}/{args.tag}")


def supersede(args, github: GitHub) -> None:
    release = github.view(args.tag, "body")
    if release is None:
        raise Refused(f"there is no release {args.tag}")
    line = f"Superseded by [Sunroom {_TAG.fullmatch(args.by)[1]}]({PAGES}/{args.by}): use that version instead."
    body = release["body"]
    if line in body.splitlines():
        print(f"{args.tag}'s notes name {args.by} already")
        return
    with tempfile.TemporaryDirectory() as temporary:
        notes = Path(temporary) / "notes.md"
        notes.write_text(f"{body.rstrip()}\n\n{line}\n" if body.strip() else f"{line}\n", encoding="utf-8")
        github.call("edit", args.tag, "--notes-file", str(notes))
    print(f"{args.tag}'s notes now name {args.by}")


def main(argv: list[str] | None = None, *, runner: Runner = run_gh,
         release_check: Callable[[Path, str], int] = run_release_check, download_base: str = DOWNLOADS) -> int:
    def tag(value: str) -> str:
        if not _TAG.fullmatch(value):
            raise argparse.ArgumentTypeError(f"not a release tag like v0.9.0: {value}")
        return value

    parser = argparse.ArgumentParser(description="Publishes a release's files on GitHub.")
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("publish", help="check, create the pre-release, upload, download back")
    one.add_argument("--tag", required=True, type=tag)
    one.add_argument("--assets", required=True, type=Path, help="the folder of the files to publish")
    one.add_argument("--notes", required=True, type=Path, help="the release notes; read, never changed")
    one.add_argument("--dry-run", action="store_true", help="print the commands and run none")
    one = commands.add_parser("final", help="drop the pre-release mark")
    one.add_argument("--tag", required=True, type=tag)
    one = commands.add_parser("supersede", help="add to an old release's notes that a newer one replaces it")
    one.add_argument("--tag", required=True, type=tag, help="the old release")
    one.add_argument("--by", required=True, type=tag, help="the newer release")
    args = parser.parse_args(argv)

    github = GitHub(runner)
    try:
        if args.command == "publish":
            publish(args, github, release_check, download_base)
        elif args.command == "final":
            github.call("edit", args.tag, "--prerelease=false")
            print(f"{args.tag} is no longer a pre-release")
        else:
            supersede(args, github)
    except Refused as error:
        print(f"publish_release: error: {error}", file=sys.stderr)
        return error.code
    return 0


if __name__ == "__main__":
    sys.exit(main())
