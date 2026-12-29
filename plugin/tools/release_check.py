#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Suhayb.
"""What must pass before the repository is made public and before the release's assets are published (P3-6, design
sections 5.6 and 5.7). Standard library only; needs git, uvx (REUSE) and gitleaks (fetched on first use).

    render-core/.venv/bin/python plugin/tools/release_check.py [--forbidden FILE] [--assets DIR] [--tag TAG]

Prints one JSON object, {"checks": {name: {"pass": bool, "findings": [...]}}}. Exit 0: every check passed; 1: a check
failed; 2: a tool, the forbidden file or a folder asked for is missing, and nothing was judged.

The repository checks: `secrets` (gitleaks over the history and over the tracked files at HEAD), `personal_paths` and
`emails` (the tracked files at HEAD), `forbidden_history` (every object any ref reaches), `reuse`, `links` and
`nvrtc_terms`. With --assets DIR (the files to be published): `forbidden_assets`, `notices` and `assets_match_pin`,
and with --tag TAG also `tag`. What is allowed, each with its reason, is in release-allow.json beside this file. The
forbidden strings (one per line) come from a file outside the repository and are never printed."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.parse
import urllib.request
import zipfile
import zlib
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "render-core" / "tools"))
import build_zips  # noqa: E402
import notices  # noqa: E402

ALLOW_FILE = Path(__file__).with_name("release-allow.json")
FORBIDDEN_FILE = Path("~/.config/sunroom-release/forbidden.txt")
GITLEAKS_VERSION = "8.30.1"
# of gitleaks_8.30.1_linux_x64.tar.gz, from the release's gitleaks_8.30.1_checksums.txt
GITLEAKS_SHA256 = "551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb"
REUSE = "reuse==6.3.0"

# A user's folder in any spelling: \, \\ or / as the separator, Windows, WSL, Linux, the \\wsl share and the folder
# name Claude Code makes of a project's path. The last group is the user name.
_PERSONAL = re.compile(
    rb"(?i)(?:"
    rb"(?:(?:(?<![a-z])|(?<=\\[ntr]))[a-z]:[\\/]+|/mnt/[a-z]/)users[\\/]+"
    rb"|wsl(?:\.localhost|\$)[\\/]+[^\\/\s\"'`]+[\\/]+home[\\/]+"
    rb"|(?:(?<![\w.$}-])|(?<=\\[ntr]))/home/"
    rb"|(?<![\w])-home-(?=[^-\\/\s\"'`]+-)"
    rb")([^\\/\s\"'`,;:()\[\]|*=&?#^+-][^\\/\s\"'`,;:()\[\]|*=&?#^+]*)")
_PLACEHOLDER_START = ("<", "%", "$", "{", "~", "\u2026")
_EMAIL = re.compile(rb"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
ALLOWED_EMAILS = ("ksuhiyp@gmail.com", "suhaybapps@gmail.com", "noreply@anthropic.com")
ALLOWED_DOMAINS = ("example.com", "example.invalid")
_ZIP_NAMES = (".zip", ".sh3p", ".sh3d", ".jar", ".whl", ".npz", ".xlsx", ".docx")
MAX_DEPTH = 5  # archives inside archives
MAX_INFLATED = 1 << 30  # bytes unpacked from one file or object; the largest renderer zip holds 560 MB
_FENCE = re.compile(r"^(```|~~~)[^\n]*\n(.*?)^\1[ \t]*$", re.MULTILINE | re.DOTALL)
_LINK = re.compile(r"\]\(\s*<?([^)\s>]+)|^\s{0,3}\[[^\]]+\]:\s+<?([^\s>]+)|(?:href|src)=\"([^\"]+)\"", re.MULTILINE)
_COMMIT = re.compile(r"[0-9a-f]{40}")
_PLUGIN_NAME = re.compile(r"Sunroom-\d+\.\d+\.\d+\.sh3p")
RELEASES = "https://github.com/ksuhiyp/sunroom/releases"


class ToolMissing(Exception):
    """A check cannot be made at all (exit 2): a missing tool, file or folder."""


class Repo:
    def __init__(self, root: Path):
        self.root = Path(root)

    def run(self, *args: str, stdin: bytes | None = None) -> subprocess.CompletedProcess:
        try:  # replace refs would show other objects than the ones a push sends
            return subprocess.run(["git", "-C", str(self.root), *args], capture_output=True, input=stdin,
                                  env=dict(os.environ, GIT_NO_REPLACE_OBJECTS="1"))
        except OSError as error:
            raise ToolMissing(f"git cannot be run: {error}") from error

    def git(self, *args: str, stdin: bytes | None = None) -> bytes:
        done = self.run(*args, stdin=stdin)
        if done.returncode:
            raise ToolMissing(f"git {args[0]} failed: {done.stderr.decode(errors='replace').strip()}")
        return done.stdout

    def objects(self, ids: list[str]):
        """(id, type, bytes) of each object, in one cat-file run."""
        out = io.BytesIO(self.git("cat-file", "--batch", stdin="".join(f"{one}\n" for one in ids).encode()))
        for one in ids:
            header = out.readline().split()
            if len(header) != 3:
                raise ToolMissing(f"git cat-file has no object {one}")
            yield one, header[1].decode(), out.read(int(header[2]))
            out.read(1)

    def tracked(self, revision: str = "HEAD") -> dict[str, bytes]:
        """path -> content of every file of a revision (a symlink: its target). Never the worktree."""
        entries = []
        for entry in self.git("ls-tree", "-r", "-z", "--full-tree", revision).split(b"\0"):
            if not entry:
                continue
            facts, path = entry.split(b"\t", 1)
            _, kind, one = facts.decode().split()
            if kind == "blob":
                entries.append((path.decode("utf-8", "surrogateescape"), one))
        contents = self.objects([one for _, one in entries])
        return {path: data for (path, _), (_, _, data) in zip(entries, contents)}


def load_forbidden(path: Path) -> list[str]:
    try:
        lines = Path(path).expanduser().read_text(encoding="utf-8").splitlines()
    except OSError as error:
        raise ToolMissing(f"the forbidden file cannot be read: {path} ({error.strerror})") from error
    strings = [line.strip() for line in lines if line.strip()]
    if not strings:
        raise ToolMissing(f"the forbidden file is empty: {path}")
    # "@domain" also stands for the domain in a URL or a host name
    return strings + [one[1:] for one in strings if one.startswith("@") and len(one) > 1]


def load_allow(path: Path) -> dict:
    keys = {"gitleaks": "fingerprint", "names": "name", "emails": "email", "email_paths": "path"}
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        for section, key in keys.items():
            for row in data[section]:
                if not row[key].strip() or not row["reason"].strip():
                    raise ToolMissing(f"{path}: every entry of {section} needs a {key} and a reason")
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        raise ToolMissing(f"the allow file cannot be read: {path} ({error!r})") from error
    return data


def redact(text: str, forbidden: list[str]) -> str:
    for one in sorted(forbidden, key=len, reverse=True):
        text = re.sub(re.escape(one), "<forbidden>", text, flags=re.IGNORECASE)
    return text


def _needles(forbidden: list[str]) -> list[bytes]:
    return [one.encode(encoding).lower() for one in forbidden for encoding in ("utf-8", "utf-16-le")]


def _holds(data: bytes, needles: list[bytes]) -> bool:
    data = data.lower()
    return any(needle in data for needle in needles)


def _lines(data: bytes, pattern: re.Pattern):
    """(line number, match) for every match in a file's bytes."""
    for number, line in enumerate(data.split(b"\n"), 1):
        for match in pattern.finditer(line):
            yield number, match


def _walk(place: str, data: bytes, problems: list[str], left: list[int] | None = None, depth: int = 0):
    """(place, bytes) of a file and of everything packed in it: zip members, zip comments and gzip streams, nested
    ones too, known by their first bytes or their name. What cannot be unpacked in full goes into problems: a check
    never passes on what it could not read."""
    yield place, data
    packed = data.startswith(b"\x1f\x8b")
    if not (packed or data.startswith(b"PK\x03\x04") or place.lower().endswith(_ZIP_NAMES)):
        return
    if depth >= MAX_DEPTH:
        problems.append(f"not unpacked, more than {MAX_DEPTH} archives deep: {place}")
        return
    left = [MAX_INFLATED] if left is None else left

    def inflate(stream, name: str) -> bytes | None:
        content = stream.read(left[0] + 1)
        if len(content) > left[0]:
            problems.append(f"not unpacked, more than {MAX_INFLATED} bytes unpacked: {name}")
            left[0] = 0
            return None
        left[0] -= len(content)
        return content

    try:
        if packed:
            content = inflate(gzip.GzipFile(fileobj=io.BytesIO(data)), place)
            if content is not None:
                yield from _walk(f"{place}!gzip", content, problems, left, depth + 1)
            return
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if archive.comment:
                yield f"{place} (zip comment)", archive.comment
            for member in archive.infolist():
                name = f"{place}!{member.filename}"
                with archive.open(member) as stream:
                    content = inflate(stream, name)
                if content is None:
                    return
                yield from _walk(name, content, problems, left, depth + 1)
    except (zipfile.BadZipFile, zlib.error, OSError, EOFError, RuntimeError, NotImplementedError) as error:
        problems.append(f"not unpacked ({type(error).__name__}): {place}")


def check_personal_paths(repo: Repo, allow: dict) -> list[str]:
    allowed = {row["name"].casefold() for row in allow["names"]}
    findings = []
    for path, content in repo.tracked().items():
        for place, data in _walk(path, content, findings):
            for number, match in _lines(place.encode("utf-8", "surrogateescape") + b"\n" + data, _PERSONAL):
                name = match.group(1).decode("utf-8", "replace").rstrip(".>}")
                if not name or name.startswith(_PLACEHOLDER_START) or name.casefold() in allowed:
                    continue
                findings.append(f"{place}:{number - 1}: {match.group(0).decode('utf-8', 'replace')}")
    return findings


def check_emails(repo: Repo, allow: dict) -> list[str]:
    allowed = {one.casefold() for one in ALLOWED_EMAILS} | {row["email"].casefold() for row in allow["emails"]}
    paths = [row["path"] for row in allow["email_paths"]]
    findings = []
    for path, content in repo.tracked().items():
        if any(path.startswith(one) if one.endswith("/") else path == one for one in paths):
            continue
        for place, data in _walk(path, content, findings):
            for number, match in _lines(data, _EMAIL):
                address = match.group(0).decode()
                domain = address.rsplit("@", 1)[1].casefold()
                if address.casefold() in allowed or any(domain == one or domain.endswith("." + one)
                                                        for one in ALLOWED_DOMAINS):
                    continue
                findings.append(f"{place}:{number}: {address}")
    return findings


def check_forbidden_history(repo: Repo, forbidden: list[str]) -> list[str]:
    """Every commit (headers and message), tag, tree (the file names) and blob that any ref reaches, and the names of
    the refs."""
    needles = _needles(forbidden)
    findings = []
    if repo.git("rev-parse", "--is-shallow-repository").strip() != b"false":
        findings.append("a shallow clone: the history is not all here, so it cannot be scanned")
    places: dict[str, str] = {}
    for line in repo.git("rev-list", "--objects", "--all").decode("utf-8", "replace").splitlines():
        one, _, path = line.partition(" ")
        places.setdefault(one, path)
    for one, kind, content in repo.objects(list(places)):
        where = f"{kind} {one} ({places[one]})" if places[one] else f"{kind} {one}"
        # the path is the walk's name, so that an archive is known by its ending too
        for place, data in _walk(places[one], content, findings):
            if _holds(data, needles) or _holds(place.encode("utf-8", "replace"), needles):
                findings.append(f"forbidden string in {where}{place[len(places[one]):]}")
    if _holds(repo.git("for-each-ref", "--format=%(refname)"), needles):
        findings.append("forbidden string in a ref's name")
    return findings


def check_forbidden_assets(assets: Path, forbidden: list[str]) -> list[str]:
    needles, findings = _needles(forbidden), []
    files = sorted(path for path in Path(assets).rglob("*") if path.is_file())
    if not files:
        return [f"no asset in {assets}"]
    for path in files:
        for place, data in _walk(path.relative_to(assets).as_posix(), path.read_bytes(), findings):
            if _holds(data, needles) or _holds(place.encode("utf-8", "replace"), needles):
                findings.append(f"forbidden string in {place}")
    return findings


def ensure_gitleaks(base: Path | None = None, *, download: Callable[[str], bytes] | None = None) -> Path:
    """The pinned gitleaks, fetched into base/gitleaks-<version>/ (~/.local/opt) after a SHA-256 check."""
    folder = (base or Path.home() / ".local" / "opt") / f"gitleaks-{GITLEAKS_VERSION}"
    binary = folder / "gitleaks"
    if binary.is_file():
        return binary
    url = (f"https://github.com/gitleaks/gitleaks/releases/download/v{GITLEAKS_VERSION}/"
           f"gitleaks_{GITLEAKS_VERSION}_linux_x64.tar.gz")
    try:
        data = download(url) if download else urllib.request.urlopen(url, timeout=120).read()
    except OSError as error:
        raise ToolMissing(f"gitleaks cannot be downloaded from {url}: {error}") from error
    if hashlib.sha256(data).hexdigest() != GITLEAKS_SHA256:
        raise ToolMissing(f"the download of {url} does not have the pinned SHA-256")
    folder.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        program = archive.extractfile("gitleaks").read()
    part = folder / "gitleaks.part"
    part.write_bytes(program)
    part.chmod(0o755)
    part.replace(binary)
    return binary


def run_gitleaks(mode: str, target: Path) -> list[dict]:
    """gitleaks's JSON report of `git` (the history of the repository at target) or `dir` (the files under it)."""
    program = ensure_gitleaks()
    with tempfile.TemporaryDirectory() as temporary:
        report = Path(temporary) / "report.json"
        # run from inside target, on ".": the fingerprints then name paths relative to it
        done = subprocess.run([str(program), mode, ".", "--no-banner", "--exit-code", "0", "--redact",
                               "--report-format", "json", "--report-path", str(report)],
                              cwd=target, capture_output=True, text=True)
        if done.returncode or not report.is_file():
            raise ToolMissing(f"gitleaks {mode} failed with {done.returncode}: {done.stderr.strip()[-500:]}")
        return json.loads(report.read_text(encoding="utf-8") or "[]") or []


def check_secrets(repo: Repo, allow: dict, gitleaks: Callable[[str, Path], list[dict]]) -> list[str]:
    allowed = {row["fingerprint"] for row in allow["gitleaks"]}
    found = list(gitleaks("git", repo.root))
    with tempfile.TemporaryDirectory() as temporary:
        for path, data in repo.tracked().items():
            copy = Path(temporary) / path
            copy.parent.mkdir(parents=True, exist_ok=True)
            copy.write_bytes(data)
        found += gitleaks("dir", Path(temporary))
    # never the secret or the line that holds it: the fingerprint names file, rule, line and commit
    return sorted({f"{leak.get('RuleID')}: {leak.get('Fingerprint')}" for leak in found
                   if leak.get("Fingerprint") not in allowed})


def run_reuse(root: Path) -> list[str]:
    if shutil.which("uvx") is None:
        raise ToolMissing("uvx is not on PATH: REUSE cannot be run")
    done = subprocess.run(["uvx", REUSE, "lint", "--json"], cwd=root, capture_output=True, text=True)
    # exit 1 also means that uvx could not fetch REUSE or that REUSE crashed: only its report says what it found
    try:
        report = json.loads(done.stdout)
        compliant = report["summary"]["compliant"]
        if compliant is True and done.returncode == 0:
            return []
        if compliant is False:
            found = [f"{rule}: {one}" for rule, items in report["non_compliant"].items() for one in items]
            return found or ["reuse lint: not compliant"]
    except (ValueError, KeyError, TypeError, AttributeError):
        pass
    raise ToolMissing(f"reuse lint gave no usable report (exit {done.returncode}): {done.stderr.strip()[-500:]}")


def check_links(repo: Repo) -> list[str]:
    files = repo.tracked()
    folders = {path[:i] for path in files for i, char in enumerate(path) if char == "/"}
    findings = []
    for page in ("README.md", "docs/user-guide.md"):
        if page not in files:
            findings.append(f"{page} is not tracked")
            continue
        text = _FENCE.sub("", files[page].decode("utf-8"))
        for match in _LINK.finditer(text):
            link = next(group for group in match.groups() if group)
            if re.match(r"[A-Za-z][A-Za-z0-9+.-]*:|//|#", link):
                continue
            target = urllib.parse.unquote(link.split("#", 1)[0].split("?", 1)[0])
            target = posixpath.normpath(posixpath.join(posixpath.dirname(page), target))
            if target not in files and target not in folders:
                findings.append(f"{page}: {link}")
    return findings


def check_nvrtc_terms(repo: Repo) -> list[str]:
    files = repo.tracked()
    terms = files.get("render-core/notices/nvrtc-terms.txt")
    if not terms:
        return ["render-core/notices/nvrtc-terms.txt is not tracked"]
    readme = files.get("README.md", b"").decode("utf-8")
    if any(match.group(2).encode() == terms for match in _FENCE.finditer(readme)):
        return []
    return ["README.md has no fenced block that is render-core/notices/nvrtc-terms.txt, byte for byte"]


def _zips(assets: Path) -> list[Path]:
    return sorted(Path(assets).glob("sunroom-renderer-*.zip"))


def _unpack_for_notices(archive: zipfile.ZipFile, folder: Path) -> None:
    """What notices.render reads of a renderer zip (render-core/tests/test_notices.py does the same): the licences,
    every .dist-info and the files with no suffix in full, every other library as an empty file of its name."""
    for member in archive.infolist():
        name = member.filename
        if member.is_dir() or not name.startswith("renderer/") or ".." in name.split("/"):
            continue
        base = name.rsplit("/", 1)[1]
        if "/site-packages/" not in name:
            if base in ("LICENSE", "LICENSE.txt", "THIRD-PARTY-NOTICES.txt"):
                archive.extract(member, folder)
        elif ".dist-info/" in name or "." not in base:
            archive.extract(member, folder)
        elif re.search(r"\.(dll|exe)$", base, re.IGNORECASE) or re.search(r"\.so(\.|$)", base):
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).write_bytes(b"")


def check_notices(assets: Path, catalogue: Path) -> list[str]:
    findings = [] if _zips(assets) else [f"no renderer zip in {assets}"]
    for path in _zips(assets):
        platform = next((one for one in notices.PLATFORMS if path.stem.endswith(one)), None)
        if platform is None:
            findings.append(f"{path.name}: its name gives no platform")
            continue
        with tempfile.TemporaryDirectory() as temporary, zipfile.ZipFile(path) as archive:
            try:
                shipped = archive.read("renderer/THIRD-PARTY-NOTICES.txt")
            except KeyError:
                findings.append(f"{path.name}: no renderer/THIRD-PARTY-NOTICES.txt")
                continue
            _unpack_for_notices(archive, Path(temporary))
            try:
                made = notices.render(Path(temporary) / "renderer", platform, catalogue)
            except notices.BuildError as error:
                findings.append(f"{path.name}: {error}")
                continue
            if made != shipped:
                findings.append(f"{path.name}: its THIRD-PARTY-NOTICES.txt is not what the catalogue makes of it")
    return findings


def check_assets_match_pin(assets: Path, pin: dict, tag: str | None = None) -> list[str]:
    """The folder against plugin/renderer-pin.json: every pinned zip there with its size and SHA-256, the manifest
    with the same figures, one Sunroom-<version>.sh3p, and nothing else (publish_release.py would upload it, or refuse
    it; a SHA256SUMS is written anew). With a tag, the pin's addresses are the tag's: the plugin downloads exactly
    what a zip's `url` says."""
    assets, findings = Path(assets), []
    manifest_name = f"sunroom-renderer-{pin['renderer']}-manifest.json"
    try:
        manifest = json.loads((assets / manifest_name).read_text(encoding="utf-8"))
        listed = {one["platform"]: one for one in manifest["zips"]}
        if manifest["renderer"] != pin["renderer"]:
            findings.append(f"{manifest_name}: renderer {manifest['renderer']}, the pin's is {pin['renderer']}")
    except (OSError, ValueError, KeyError) as error:
        findings.append(f"{manifest_name} cannot be read: {type(error).__name__}")
        listed = {}
    for platform, pinned in pin["zips"].items():
        path = assets / pinned["file"]
        if not path.is_file():
            findings.append(f"{platform}: {pinned['file']} is not in the assets")
            continue
        with path.open("rb") as file:
            actual = {"file": path.name, "size": path.stat().st_size,
                      "sha256": hashlib.file_digest(file, "sha256").hexdigest()}
        for key in ("file", "size", "sha256"):
            if actual[key] != pinned[key]:
                findings.append(f"{platform}: the file's {key} differs from the pin's")
            if listed.get(platform, {}).get(key) != pinned[key]:
                findings.append(f"{platform}: the manifest's {key} differs from the pin's")
    if tag:
        if pin.get("release") != f"{RELEASES}/tag/{tag}":
            findings.append(f"the pin's release is not {RELEASES}/tag/{tag}")
        for platform, pinned in pin["zips"].items():
            if pinned.get("url") != f"{RELEASES}/download/{tag}/{pinned['file']}":
                findings.append(f"{platform}: the pin's url is not {RELEASES}/download/{tag}/{pinned['file']}")
    known = {one["file"] for one in pin["zips"].values()} | {manifest_name, "SHA256SUMS"}
    plugins = []
    for path in sorted(assets.iterdir()):
        if path.is_file() and _PLUGIN_NAME.fullmatch(path.name):
            plugins.append(path.name)
        elif not (path.is_file() and path.name in known):
            findings.append(f"{path.name}: not a file of this release")
    if len(plugins) != 1:
        findings.append(f"{len(plugins)} Sunroom-<version>.sh3p files, not one: {', '.join(plugins) or 'none'}")
    return findings


def _sh3p_commit(path: Path) -> str:
    with zipfile.ZipFile(path) as archive:
        manifest = archive.read("META-INF/MANIFEST.MF").decode("utf-8")
    unfolded = re.sub(r"\r?\n ", "", manifest)  # a manifest wraps its lines at 72 bytes
    found = re.search(r"^Sunroom-Commit: *(\S*)", unfolded, re.MULTILINE)
    return found.group(1) if found else ""


def check_tag(repo: Repo, assets: Path, tag: str) -> list[str]:
    """Design section 5.1 step 6: the .sh3p's commit is an ancestor of the tag with the same tree; each zip's commit is
    an ancestor with no change to build_zips.WATCHED between them."""
    if repo.run("rev-parse", "--verify", "--quiet", f"{tag}^{{commit}}").returncode:
        return [f"there is no tag {tag}"]

    def judge(name: str, commit: str, paths: tuple[str, ...]) -> list[str]:
        if not _COMMIT.fullmatch(commit):  # "unknown", "...-dirty", "...+dirty" or nothing
            return [f"{name}: built from {commit or 'an unrecorded commit'}, not from a clean commit"]
        if repo.run("merge-base", "--is-ancestor", commit, f"{tag}^{{commit}}").returncode:
            return [f"{name}: its commit {commit} is not an ancestor of {tag}"]
        if repo.run("diff", "--quiet", commit, f"{tag}^{{commit}}", "--", *paths).returncode:
            what = "the tree" if not paths else "a file the zips are built from"
            return [f"{name}: {what} differs between its commit {commit} and {tag}"]
        return []

    findings = []
    plugins = sorted(Path(assets).glob("*.sh3p"))
    if len(plugins) != 1:
        findings.append(f"{len(plugins)} .sh3p files in {assets}, not one")
    for path in plugins:
        try:
            findings += judge(path.name, _sh3p_commit(path), ())
        except (KeyError, zipfile.BadZipFile) as error:
            findings.append(f"{path.name}: no manifest can be read ({type(error).__name__})")
    if not _zips(assets):
        findings.append(f"no renderer zip in {assets}")
    for path in _zips(assets):
        try:
            with zipfile.ZipFile(path) as archive:
                commit = json.loads(archive.read("renderer/build-info.json"))["commit"]
        except (KeyError, ValueError, zipfile.BadZipFile) as error:
            findings.append(f"{path.name} (zip): no build-info.json commit ({type(error).__name__})")
            continue
        findings += judge(f"{path.name} (zip)", str(commit), build_zips.WATCHED)
    return findings


def main(argv: list[str] | None = None, *, repo: Path = ROOT, allow_file: Path = ALLOW_FILE,
         gitleaks: Callable[[str, Path], list[dict]] = run_gitleaks,
         reuse: Callable[[Path], list[str]] = run_reuse) -> int:
    parser = argparse.ArgumentParser(description="The scans before the repository and its release become public.")
    parser.add_argument("--forbidden", type=Path, default=FORBIDDEN_FILE, help="strings that must appear nowhere")
    parser.add_argument("--assets", type=Path, help="the folder of the files to be published")
    parser.add_argument("--tag", help="the release's tag (needs --assets)")
    args = parser.parse_args(argv)
    repository = Repo(repo)
    forbidden: list[str] = []
    try:
        forbidden = load_forbidden(args.forbidden)
        allow = load_allow(allow_file)
        if args.tag and not args.assets:
            raise ToolMissing("--tag needs --assets")
        if args.assets and not args.assets.is_dir():
            raise ToolMissing(f"no such assets folder: {args.assets}")
        checks = {
            "secrets": lambda: check_secrets(repository, allow, gitleaks),
            "personal_paths": lambda: check_personal_paths(repository, allow),
            "emails": lambda: check_emails(repository, allow),
            "forbidden_history": lambda: check_forbidden_history(repository, forbidden),
            "reuse": lambda: reuse(repository.root),
            "links": lambda: check_links(repository),
            "nvrtc_terms": lambda: check_nvrtc_terms(repository),
        }
        if args.assets:
            def pin() -> dict:  # the tag's own pin when a tag is checked
                revision = args.tag if args.tag and not repository.run(
                    "rev-parse", "--verify", "--quiet", f"{args.tag}^{{commit}}").returncode else "HEAD"
                return json.loads(repository.git("show", f"{revision}:plugin/renderer-pin.json"))

            checks["forbidden_assets"] = lambda: check_forbidden_assets(args.assets, forbidden)
            checks["notices"] = lambda: check_notices(
                args.assets, repository.root / "render-core" / "notices" / "catalogue.json")
            checks["assets_match_pin"] = lambda: check_assets_match_pin(args.assets, pin(), args.tag)
        if args.tag:
            checks["tag"] = lambda: check_tag(repository, args.assets, args.tag)
        report = {}
        for name, check in checks.items():
            findings = [redact(one, forbidden) for one in check()]
            report[name] = {"pass": not findings, "findings": findings}
    except ToolMissing as error:
        print(f"release_check: error: {redact(str(error), forbidden)}", file=sys.stderr)
        return 2
    print(json.dumps({"checks": report}, indent=2))
    return 0 if all(one["pass"] for one in report.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
