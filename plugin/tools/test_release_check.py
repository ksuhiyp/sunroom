# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Suhayb.
"""release_check.py (P3-6, design sections 5.6 and 5.7): each check with a pass and a fail case.

Every name, address and forbidden string here is invented. Paths and addresses are put together at run time, so that
this file holds nothing its own scan would find."""
import gzip
import hashlib
import io
import json
import os
import subprocess
import zipfile
from pathlib import Path

import pytest

import release_check as rc

NAME = "Quillon"  # an invented user name
OTHER = "Bramble"  # an invented name on the tests' allow list
WORK_DOMAIN = "corp-nowhere" + ".test"  # an invented forbidden domain
WORK_ADDRESS = "q.nobody" + "@" + WORK_DOMAIN
ALLOW = {"gitleaks": [], "names": [{"name": OTHER, "reason": "invented test name"}], "emails": [],
         "email_paths": [{"path": "LICENSES/", "reason": "upstream licence texts"}]}
TERMS = "Terms for Something\n\n- first\n- second\n"


@pytest.fixture(autouse=True)
def plain_git(monkeypatch):
    """No hooks, signing or identity of the machine's own in the temporary repositories."""
    for key, value in {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
                       "GIT_AUTHOR_NAME": "t", "GIT_COMMITTER_NAME": "t",
                       "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_EMAIL": "t@example.invalid"}.items():
        monkeypatch.setenv(key, value)


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, text=True).stdout.strip()


def commit(root: Path, files: dict[str, str | bytes | None], message: str = "c") -> str:
    """Writes (or with None deletes) files and commits them; the commit's hash."""
    if not (root / ".git").exists():
        root.mkdir(parents=True, exist_ok=True)
        git(root, "init", "-q", "-b", "main")
    for name, data in files.items():
        path = root / name
        if data is None:
            path.unlink()
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data.encode() if isinstance(data, str) else data)
    git(root, "add", "-A")
    git(root, "commit", "-q", "--allow-empty", "-m", message)
    return git(root, "rev-parse", "HEAD")


def forbidden_file(tmp_path: Path) -> Path:
    path = tmp_path / "forbidden.txt"
    path.write_text(f"{WORK_ADDRESS}\n{WORK_DOMAIN}\n")
    return path


def make_zip(path: Path, members: dict[str, str | bytes]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in members.items():  # a fixed date: the same members give the same bytes
            archive.writestr(zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0)), data)
    return path


# --- personal paths ----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("text", [
    rf"C:\Users\{NAME}",
    rf"C:\\Users\\{NAME}",
    f"C:/Users/{NAME}",
    f"/mnt/c/Users/{NAME.lower()}",
    f"/home/{NAME.lower()}/x",
    f"/home/{NAME.upper()}/x",
    rf"\\wsl.localhost\Distroid\home\{NAME.lower()}",
    rf"\\\\wsl.localhost\\Distroid\\home\\{NAME.lower()}\\repos",
    rf"\\wsl$\Distroid\home\{NAME.lower()}",
    f"~/.claude/projects/-home-{NAME.lower()}-repos-x/memory",
    rf'"log": "a\n/home/{NAME.lower()}/x"',
    rf'"log": "a\nC:\\Users\\{NAME}"',
])
def test_every_spelling_of_a_personal_path_is_found(tmp_path, text):
    commit(tmp_path / "r", {"doc.md": f"first\nsee {text} here\n"})
    findings = rc.check_personal_paths(rc.Repo(tmp_path / "r"), ALLOW)
    assert len(findings) == 1 and findings[0].startswith("doc.md:2: "), findings


def test_an_allowed_name_and_the_placeholders_pass(tmp_path):
    lines = [rf"C:\Users\{OTHER}", f"/home/{OTHER}/x", r"C:\Users\<user>", "/home/<owner>/x", r"C:\Users\...",
             r"\\wsl.localhost\<distro>\home\<name>", r"%USERPROFILE%\Downloads", "~/.local", r"C:\Users\%USERNAME%",
             "/home/$USER/x", "tmp/home/thing"]
    commit(tmp_path / "r", {"doc.md": "\n".join(lines)})
    assert rc.check_personal_paths(rc.Repo(tmp_path / "r"), ALLOW) == []


def test_only_tracked_files_at_head_are_read_for_paths(tmp_path):
    root = tmp_path / "r"
    commit(root, {"old.md": f"/home/{NAME}/x\n"})
    commit(root, {"old.md": None, "new.md": "fine\n"})
    (root / "untracked.md").write_text(f"/home/{NAME}/x\n")
    assert rc.check_personal_paths(rc.Repo(root), ALLOW) == []


# --- emails ------------------------------------------------------------------------------------------------------

def test_an_email_outside_the_allow_list_fails(tmp_path):
    stray = "someone" + "@" + "elsewhere.test"
    allowed = ["ksuhiyp", "suhaybapps"]
    text = "".join(f"{one}{'@'}gmail.com\n" for one in allowed)
    text += f"a{'@'}example.com b{'@'}example.invalid c{'@'}mail.example.invalid noreply{'@'}anthropic.com\n"
    commit(tmp_path / "r", {"ok.md": text})
    assert rc.check_emails(rc.Repo(tmp_path / "r"), ALLOW) == []
    commit(tmp_path / "r", {"bad.md": f"write to {stray}.\n"})
    assert rc.check_emails(rc.Repo(tmp_path / "r"), ALLOW) == [f"bad.md:1: {stray}"]
    extra = dict(ALLOW, emails=[{"email": stray, "reason": "invented"}])
    assert rc.check_emails(rc.Repo(tmp_path / "r"), extra) == []


def test_an_email_in_an_upstream_licence_text_passes(tmp_path):
    address = "author" + "@" + "upstream.test"
    commit(tmp_path / "r", {"LICENSES/X.txt": f"(c) {address}\n"})
    assert rc.check_emails(rc.Repo(tmp_path / "r"), ALLOW) == []
    commit(tmp_path / "r", {"docs/X.txt": f"(c) {address}\n"})
    assert rc.check_emails(rc.Repo(tmp_path / "r"), ALLOW) == [f"docs/X.txt:1: {address}"]


# --- the forbidden strings ---------------------------------------------------------------------------------------

def test_the_forbidden_string_in_a_commit_header_a_file_or_an_old_blob_fails(tmp_path, monkeypatch):
    forbidden = rc.load_forbidden(forbidden_file(tmp_path))

    commit(tmp_path / "clean", {"a.txt": "fine\n"})
    assert rc.check_forbidden_history(rc.Repo(tmp_path / "clean"), forbidden) == []

    commit(tmp_path / "file", {"a.txt": f"mail {WORK_ADDRESS.upper()}\n"})
    findings = rc.check_forbidden_history(rc.Repo(tmp_path / "file"), forbidden)
    assert any("a.txt" in one for one in findings), findings

    old = tmp_path / "old"
    commit(old, {"a.txt": f"host {WORK_DOMAIN}\n"})
    blob = git(old, "rev-parse", "HEAD:a.txt")
    commit(old, {"a.txt": None, "b.txt": "fine\n"})
    findings = rc.check_forbidden_history(rc.Repo(old), forbidden)
    assert any(blob in one for one in findings), findings

    monkeypatch.setenv("GIT_AUTHOR_EMAIL", WORK_ADDRESS)
    head = commit(tmp_path / "header", {"a.txt": "fine\n"})
    findings = rc.check_forbidden_history(rc.Repo(tmp_path / "header"), forbidden)
    assert any(head in one for one in findings), findings
    for one in findings:
        assert WORK_DOMAIN not in one.lower()


def test_a_shallow_clone_cannot_pass_the_history_scan(tmp_path):
    commit(tmp_path / "r", {"a.txt": "1\n"})
    commit(tmp_path / "r", {"a.txt": "2\n"})
    subprocess.run(["git", "clone", "-q", "--depth", "1", (tmp_path / "r").as_uri(), str(tmp_path / "s")], check=True)
    assert rc.check_forbidden_history(rc.Repo(tmp_path / "s"), [WORK_DOMAIN])


def test_the_forbidden_string_inside_a_zip_or_sh3p_fails(tmp_path):
    forbidden = rc.load_forbidden(forbidden_file(tmp_path))
    assets = tmp_path / "assets"
    make_zip(assets / "a.zip", {"renderer/x.txt": "fine"})
    make_zip(assets / "b.sh3p", {"x.class": b"\0fine"})
    assert rc.check_forbidden_assets(assets, forbidden) == []

    make_zip(assets / "a.zip", {"renderer/x.txt": f"by {WORK_ADDRESS}"})
    make_zip(assets / "b.sh3p", {"x.class": b"\0" + WORK_DOMAIN.encode("utf-16-le")})
    inner = make_zip(tmp_path / "inner.jar", {"deep.txt": WORK_DOMAIN})
    make_zip(assets / "c.zip", {"lib/inner.jar": inner.read_bytes()})
    (assets / "SHA256SUMS").write_text(f"{WORK_DOMAIN}\n")
    findings = rc.check_forbidden_assets(assets, forbidden)
    for place in ("a.zip!renderer/x.txt", "b.sh3p!x.class", "c.zip!lib/inner.jar!deep.txt", "SHA256SUMS"):
        assert any(place in one for one in findings), (place, findings)
    assert not any(WORK_DOMAIN in one for one in findings)


def test_an_empty_assets_folder_does_not_pass(tmp_path):
    (tmp_path / "assets").mkdir()
    assert rc.check_forbidden_assets(tmp_path / "assets", [WORK_DOMAIN])


def committed_then_deleted(root: Path, name: str, data: bytes) -> str:
    commit(root, {name: data})
    blob = git(root, "rev-parse", f"HEAD:{name}")
    commit(root, {name: None, "other.txt": "fine\n"})
    return blob


def deflated(member: str, text: str) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(member, text * 20)
    assert text.encode() not in buffer.getvalue()
    return buffer.getvalue()


@pytest.mark.parametrize("name", ["book.xlsx", "renamed.bin"])
def test_the_forbidden_string_in_a_deleted_workbooks_deflated_member_is_found(tmp_path, name):
    blob = committed_then_deleted(tmp_path / "r", name, deflated("xl/workbook.xml", f"<p>{WORK_DOMAIN}</p>"))
    findings = rc.check_forbidden_history(rc.Repo(tmp_path / "r"), [WORK_DOMAIN])
    assert any(blob in one and "xl/workbook.xml" in one for one in findings), findings


def test_the_forbidden_string_in_a_gzip_blob_is_found(tmp_path):
    data = gzip.compress(f"log {WORK_DOMAIN}\n".encode() * 20)
    assert WORK_DOMAIN.encode() not in data
    blob = committed_then_deleted(tmp_path / "r", "run.log.gz", data)
    findings = rc.check_forbidden_history(rc.Repo(tmp_path / "r"), [WORK_DOMAIN])
    assert any(blob in one for one in findings), findings


def test_a_personal_path_or_email_inside_a_zip_member_is_found(tmp_path):
    stray = "someone" + "@" + "elsewhere.test"
    commit(tmp_path / "r", {"a.xlsx": deflated("xl/workbook.xml", f"/home/{NAME}/x {stray}\n")})
    paths = rc.check_personal_paths(rc.Repo(tmp_path / "r"), ALLOW)
    assert paths and paths[0].startswith("a.xlsx!xl/workbook.xml:1: "), paths
    emails = rc.check_emails(rc.Repo(tmp_path / "r"), ALLOW)
    assert emails and emails[0] == f"a.xlsx!xl/workbook.xml:1: {stray}", emails


@pytest.mark.parametrize("limit, value", [("MAX_INFLATED", 100), ("MAX_DEPTH", 0)])
def test_what_is_too_big_or_deep_to_unpack_fails_the_check(tmp_path, monkeypatch, limit, value):
    commit(tmp_path / "r", {"a.zip": deflated("x", "harmless text "), "b.gz": gzip.compress(b"0" * 1000)})
    monkeypatch.setattr(rc, limit, value)
    repo = rc.Repo(tmp_path / "r")
    for findings in (rc.check_forbidden_history(repo, [WORK_DOMAIN]), rc.check_personal_paths(repo, ALLOW),
                     rc.check_emails(repo, ALLOW)):
        assert any("not unpacked" in one and "a.zip" in one for one in findings), findings


def test_a_broken_archive_fails_the_check(tmp_path):
    commit(tmp_path / "r", {"a.zip": b"PK\x03\x04 cut short", "b.gz": b"\x1f\x8b cut"})
    findings = rc.check_forbidden_history(rc.Repo(tmp_path / "r"), [WORK_DOMAIN])
    assert len(findings) == 2 and all("not unpacked" in one for one in findings), findings


def test_an_at_domain_entry_also_finds_the_bare_domain(tmp_path):
    path = tmp_path / "forbidden.txt"
    path.write_text(f"{WORK_ADDRESS}\n@{WORK_DOMAIN}\n")
    commit(tmp_path / "r", {"a.md": f"https://x.{WORK_DOMAIN}/\n"})
    findings = rc.check_forbidden_history(rc.Repo(tmp_path / "r"), rc.load_forbidden(path))
    assert findings and not any(WORK_DOMAIN in one for one in findings), findings


# --- reuse -------------------------------------------------------------------------------------------------------

def reuse_answers(monkeypatch, code: int, stdout: str):
    monkeypatch.setattr(rc.shutil, "which", lambda name: name)
    monkeypatch.setattr(rc.subprocess, "run",
                        lambda args, **kwargs: subprocess.CompletedProcess(args, code, stdout, "why"))


def test_reuse_is_judged_by_its_json_report(tmp_path, monkeypatch):
    reuse_answers(monkeypatch, 0, json.dumps({"summary": {"compliant": True}, "non_compliant": {}}))
    assert rc.run_reuse(tmp_path) == []
    report = {"summary": {"compliant": False}, "non_compliant": {"missing_licensing_info": ["a.py"]}}
    reuse_answers(monkeypatch, 1, json.dumps(report))
    assert rc.run_reuse(tmp_path) == ["missing_licensing_info: a.py"]
    for code, stdout in ((1, ""), (0, ""), (1, "Traceback (most recent call last):"), (1, "{}"),
                         (1, json.dumps({"summary": {"compliant": True}}))):
        reuse_answers(monkeypatch, code, stdout)
        with pytest.raises(rc.ToolMissing):
            rc.run_reuse(tmp_path)


# --- secrets -----------------------------------------------------------------------------------------------------

def fake_gitleaks(**reports):
    seen = {}

    def run(mode: str, target: Path) -> list[dict]:
        seen[mode] = sorted(p.relative_to(target).as_posix() for p in target.rglob("*") if p.is_file()
                            and ".git" not in p.parts)
        return reports.get(mode, [])

    run.seen = seen
    return run


def test_a_gitleaks_finding_not_in_the_allow_file_fails(tmp_path):
    root = tmp_path / "r"
    commit(root, {"a/key.txt": "x\n"})
    (root / "untracked.txt").write_text("x\n")
    leak = {"Fingerprint": "abc:a/key.txt:generic-api-key:1", "RuleID": "generic-api-key", "File": "a/key.txt",
            "StartLine": 1, "Commit": "abc", "Secret": "hunter2hunter2", "Match": "key=hunter2hunter2"}
    clean = fake_gitleaks()
    assert rc.check_secrets(rc.Repo(root), ALLOW, clean) == []
    assert clean.seen["dir"] == ["a/key.txt"]  # the tracked files only
    for mode in ("git", "dir"):
        findings = rc.check_secrets(rc.Repo(root), ALLOW, fake_gitleaks(**{mode: [leak]}))
        assert len(findings) == 1 and leak["Fingerprint"] in findings[0]
        assert "hunter2" not in findings[0]
    allowed = dict(ALLOW, gitleaks=[{"fingerprint": leak["Fingerprint"], "reason": "a false positive"}])
    assert rc.check_secrets(rc.Repo(root), allowed, fake_gitleaks(git=[leak])) == []


def test_ensure_gitleaks_refuses_another_hash(tmp_path):
    def download(url: str) -> bytes:
        assert rc.GITLEAKS_VERSION in url
        return b"not the pinned tarball"

    with pytest.raises(rc.ToolMissing):
        rc.ensure_gitleaks(tmp_path, download=download)
    assert not list(tmp_path.rglob("gitleaks"))


def test_ensure_gitleaks_unpacks_the_pinned_tarball(tmp_path, monkeypatch):
    import tarfile
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        member = tarfile.TarInfo("gitleaks")
        member.size = 2
        archive.addfile(member, io.BytesIO(b"#!"))
    monkeypatch.setattr(rc, "GITLEAKS_SHA256", hashlib.sha256(buffer.getvalue()).hexdigest())
    path = rc.ensure_gitleaks(tmp_path, download=lambda url: buffer.getvalue())
    assert path == tmp_path / f"gitleaks-{rc.GITLEAKS_VERSION}" / "gitleaks" and os.access(path, os.X_OK)
    assert rc.ensure_gitleaks(tmp_path, download=lambda url: pytest.fail("downloaded again")) == path


# --- links and the NVRTC terms -----------------------------------------------------------------------------------

def test_a_broken_relative_link_in_the_readme_or_guide_fails(tmp_path):
    root = tmp_path / "r"
    good = ("[g](docs/user-guide.md#install) [d](docs/) [w](https://example.com/a) [a](#here)\n"
            "```\n[not a link](nowhere)\n```\n")
    commit(root, {"README.md": good, "docs/user-guide.md": "[up](../README.md)\n"})
    assert rc.check_links(rc.Repo(root)) == []
    commit(root, {"README.md": good + "[x](docs/gone.md)\n", "docs/user-guide.md": "[y](README.md#a)\n"})
    (root / "docs/gone.md").write_text("untracked\n")
    assert rc.check_links(rc.Repo(root)) == ["README.md: docs/gone.md", "docs/user-guide.md: README.md#a"]


def test_the_readme_carries_the_nvrtc_terms_verbatim(tmp_path):
    root = tmp_path / "r"
    commit(root, {"render-core/notices/nvrtc-terms.txt": TERMS, "README.md": f"# t\n\n```\n{TERMS}```\n"})
    assert rc.check_nvrtc_terms(rc.Repo(root)) == []
    for readme in (f"# t\n\n```\n{TERMS.replace('first', 'First')}```\n", f"# t\n\n{TERMS}"):
        commit(root, {"README.md": readme})
        assert rc.check_nvrtc_terms(rc.Repo(root))


# --- the assets --------------------------------------------------------------------------------------------------

def release(tmp_path: Path, sh3p_commit: str, zip_commit: str) -> tuple[Path, dict]:
    """A release folder (two zips, the manifest, the .sh3p) and the pin that goes with it."""
    assets = tmp_path / "assets"
    zips, pinned = [], {}
    for platform in ("windows-x64", "linux-x86_64"):
        path = make_zip(assets / f"sunroom-renderer-9.9.9-{platform}.zip",
                        {"renderer/build-info.json": json.dumps({"commit": zip_commit}),
                         "renderer/THIRD-PARTY-NOTICES.txt": "notices\n"})
        facts = {"file": path.name, "size": path.stat().st_size,
                 "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
        zips.append(dict(facts, platform=platform))
        pinned[platform] = facts
    (assets / "sunroom-renderer-9.9.9-manifest.json").write_text(json.dumps({"renderer": "9.9.9", "zips": zips}))
    make_zip(assets / "Sunroom-9.9.9.sh3p",
             {"META-INF/MANIFEST.MF": f"Manifest-Version: 1.0\r\nSunroom-Commit: {sh3p_commit[:20]}\r\n "
                                      f"{sh3p_commit[20:]}\r\n\r\n"})
    return assets, {"renderer": "9.9.9", "zips": pinned}


def test_an_asset_whose_size_or_hash_differs_from_the_pin_fails(tmp_path):
    assets, pin = release(tmp_path, "0" * 40, "0" * 40)
    assert rc.check_assets_match_pin(assets, pin) == []
    for key, value in (("size", 1), ("sha256", "0" * 64)):
        other = json.loads(json.dumps(pin))
        other["zips"]["windows-x64"][key] = value
        findings = rc.check_assets_match_pin(assets, other)
        assert any("windows-x64" in one and key in one for one in findings), findings
    manifest = assets / "sunroom-renderer-9.9.9-manifest.json"
    good = manifest.read_text()
    manifest.write_text(good.replace('"size": ', '"size": 1'))
    assert rc.check_assets_match_pin(assets, pin)
    manifest.write_text(good)
    make_zip(assets / "stray.zip", {"a": "b"})
    assert any("stray.zip" in one for one in rc.check_assets_match_pin(assets, pin))
    (assets / "stray.zip").unlink()
    (assets / "sunroom-renderer-9.9.9-linux-x86_64.zip").unlink()
    assert rc.check_assets_match_pin(assets, pin)


def tagged_urls(pin: dict, tag: str) -> dict:
    """The pin with the addresses pin_renderer.py writes for `tag`."""
    base = "https://github.com/ksuhiyp/sunroom/releases"
    pin = json.loads(json.dumps(pin))
    pin["release"] = f"{base}/tag/{tag}"
    for one in pin["zips"].values():
        one["url"] = f"{base}/download/{tag}/{one['file']}"
    return pin


@pytest.mark.parametrize("platform", ["windows-x64", "linux-x86_64"])
def test_a_zip_url_that_is_not_the_tags_address_fails(tmp_path, platform):
    assets, pin = release(tmp_path, "0" * 40, "0" * 40)
    good = tagged_urls(pin, "v9.9.9")
    assert rc.check_assets_match_pin(assets, good, "v9.9.9") == []
    good["zips"][platform]["url"] = good["zips"][platform]["url"].replace("v9.9.9", "v9.9.8")
    findings = rc.check_assets_match_pin(assets, good, "v9.9.9")
    assert len(findings) == 1 and platform in findings[0] and "url" in findings[0], findings


def test_a_pin_release_page_that_is_not_the_tags_fails(tmp_path):
    assets, pin = release(tmp_path, "0" * 40, "0" * 40)
    bad = tagged_urls(pin, "v9.9.9")
    bad["release"] = bad["release"].replace("v9.9.9", "v9.9.8")
    findings = rc.check_assets_match_pin(assets, bad, "v9.9.9")
    assert len(findings) == 1 and "release" in findings[0], findings


@pytest.mark.parametrize("stray", ["sunroom-renderer-9.9.8-manifest.json", "sunroom-renderer-9.9.9.txt",
                                   "notes-to-self.txt", "Sunroom-9.9.8.sh3p", "folder/"])
def test_a_file_that_is_not_one_of_the_releases_fails(tmp_path, stray):
    assets, pin = release(tmp_path, "0" * 40, "0" * 40)
    if stray.endswith("/"):
        (assets / stray).mkdir()
    else:
        (assets / stray).write_text("x")
    findings = rc.check_assets_match_pin(assets, pin)
    assert any(stray.rstrip("/") in one for one in findings), findings


def test_a_release_folder_without_its_sh3p_fails(tmp_path):
    assets, pin = release(tmp_path, "0" * 40, "0" * 40)
    (assets / "Sunroom-9.9.9.sh3p").unlink()
    assert any(".sh3p" in one for one in rc.check_assets_match_pin(assets, pin))


def test_the_tag_check(tmp_path):
    root = tmp_path / "r"
    zipped = commit(root, {"render-core/sunroom_render/a.py": "1\n", "plugin/a.java": "1\n"})
    built = commit(root, {"plugin/a.java": "2\n"})
    tagged = commit(root, {}, "merge")  # the same tree as `built`
    git(root, "tag", "-a", "v9.9.9", "-m", "v", tagged)
    repo = rc.Repo(root)

    def findings(sh3p: str, zips: str, tag: str = "v9.9.9") -> list[str]:
        assets, _ = release(tmp_path, sh3p, zips)
        return rc.check_tag(repo, assets, tag)

    assert findings(built, zipped) == []
    assert findings(built, zipped, "v0.0.0")  # no such tag
    for wrong in (zipped, f"{built}-dirty", "unknown", "f" * 40):  # another tree, dirty, unknown, not here
        assert findings(wrong, zipped), wrong
    for wrong in (f"{zipped}+dirty", "unknown", "f" * 40):
        assert findings(built, wrong), wrong
    git(root, "checkout", "-q", "-b", "side", zipped)
    aside = commit(root, {}, "aside")  # the same watched files, but not an ancestor of the tag
    assert findings(built, aside)
    git(root, "checkout", "-q", "main")
    later = commit(root, {"render-core/sunroom_render/a.py": "2\n"})
    git(root, "tag", "v9.9.10", later)
    found = findings(later, zipped, "v9.9.10")  # a watched file changed after the zips
    assert len(found) == 2 and all("zip" in one for one in found), found


def test_each_zips_notices_are_what_render_makes_of_it(tmp_path, monkeypatch):
    assets, _ = release(tmp_path, "0" * 40, "0" * 40)
    calls = []

    def render(renderer, platform, catalogue):
        calls.append(platform)
        assert (renderer / "THIRD-PARTY-NOTICES.txt").is_file()
        return b"notices\n"

    monkeypatch.setattr(rc.notices, "render", render)
    assert rc.check_notices(assets, tmp_path / "catalogue.json") == []
    assert sorted(calls) == ["linux-x86_64", "windows-x64"]
    monkeypatch.setattr(rc.notices, "render", lambda *a: b"other\n")
    assert len(rc.check_notices(assets, tmp_path / "catalogue.json")) == 2

    def refuse(*args):
        raise rc.notices.BuildError("a wheel with no licence file: x")

    monkeypatch.setattr(rc.notices, "render", refuse)
    assert "no licence file" in rc.check_notices(assets, tmp_path / "catalogue.json")[0]
    empty = tmp_path / "empty"
    empty.mkdir()
    assert rc.check_notices(empty, tmp_path / "catalogue.json")


# --- the command line --------------------------------------------------------------------------------------------

def run_main(tmp_path: Path, capsys, root: Path, *argv: str) -> tuple[int, dict | None, str]:
    allow = tmp_path / "allow.json"
    allow.write_text(json.dumps(ALLOW))
    code = rc.main(list(argv), repo=root, allow_file=allow, gitleaks=fake_gitleaks(), reuse=lambda root: [])
    out, err = capsys.readouterr()
    return code, json.loads(out) if out else None, out + err


def good_repo(tmp_path: Path) -> Path:
    root = tmp_path / "r"
    commit(root, {"README.md": f"```\n{TERMS}```\n", "docs/user-guide.md": "x\n",
                  "render-core/notices/nvrtc-terms.txt": TERMS})
    return root


REPO_CHECKS = ["secrets", "personal_paths", "emails", "forbidden_history", "reuse", "links", "nvrtc_terms"]


def test_the_repo_checks_exit_0_or_1(tmp_path, capsys):
    root = good_repo(tmp_path)
    forbidden = str(forbidden_file(tmp_path))
    code, report, _ = run_main(tmp_path, capsys, root, "--forbidden", forbidden)
    assert code == 0 and sorted(report["checks"]) == sorted(REPO_CHECKS)
    assert all(one == {"pass": True, "findings": []} for one in report["checks"].values())
    commit(root, {"bad.md": f"{WORK_ADDRESS} /home/{NAME}/x\n"})
    code, report, printed = run_main(tmp_path, capsys, root, "--forbidden", forbidden)
    assert code == 1
    assert [name for name, one in report["checks"].items() if not one["pass"]] == [
        "personal_paths", "emails", "forbidden_history"]
    assert WORK_DOMAIN not in printed and "q.nobody" not in printed


def test_a_missing_forbidden_file_exits_2(tmp_path, capsys):
    missing = tmp_path / "nowhere.txt"
    code, report, printed = run_main(tmp_path, capsys, good_repo(tmp_path), "--forbidden", str(missing))
    assert code == 2 and report is None and str(missing) in printed
    missing.write_text("\n  \n")
    assert run_main(tmp_path, capsys, tmp_path / "r", "--forbidden", str(missing))[0] == 2


def test_a_missing_tool_exits_2(tmp_path, capsys):
    allow = tmp_path / "allow.json"
    allow.write_text(json.dumps(ALLOW))

    def missing(root):
        raise rc.ToolMissing("uvx is not on PATH")

    code = rc.main(["--forbidden", str(forbidden_file(tmp_path))], repo=good_repo(tmp_path), allow_file=allow,
                   gitleaks=fake_gitleaks(), reuse=missing)
    assert code == 2 and "uvx" in capsys.readouterr().err


def test_an_allow_entry_needs_a_reason(tmp_path):
    allow = tmp_path / "allow.json"
    allow.write_text(json.dumps(dict(ALLOW, names=[{"name": "x", "reason": " "}])))
    with pytest.raises(rc.ToolMissing):
        rc.load_allow(allow)


def test_the_asset_checks_run_with_assets_and_tag(tmp_path, capsys, monkeypatch):
    root = good_repo(tmp_path)
    zipped = git(root, "rev-parse", "HEAD")
    assets, pin = release(tmp_path, zipped, zipped)
    head = commit(root, {"plugin/renderer-pin.json": json.dumps(tagged_urls(pin, "v9.9.9"))})
    assets, _ = release(tmp_path, head, zipped)
    git(root, "tag", "v9.9.9")
    monkeypatch.setattr(rc.notices, "render", lambda *a: b"notices\n")
    forbidden = str(forbidden_file(tmp_path))
    args = ("--forbidden", forbidden, "--assets", str(assets))
    _, report, _ = run_main(tmp_path, capsys, root, *args)
    assert sorted(report["checks"]) == sorted(REPO_CHECKS + ["forbidden_assets", "notices", "assets_match_pin"])
    _, report, _ = run_main(tmp_path, capsys, root, *args, "--tag", "v9.9.9")
    assert report["checks"]["tag"] == {"pass": True, "findings": []}
    assert not [one for one in report["checks"]["assets_match_pin"]["findings"] if "url" in one or "release" in one]
    git(root, "tag", "v9.9.8")
    _, report, _ = run_main(tmp_path, capsys, root, *args, "--tag", "v9.9.8")
    assert any("url" in one for one in report["checks"]["assets_match_pin"]["findings"])
    assert run_main(tmp_path, capsys, root, "--forbidden", forbidden, "--tag", "v9.9.9")[0] == 2
    assert run_main(tmp_path, capsys, root, "--forbidden", forbidden, "--assets", str(tmp_path / "no"))[0] == 2
