# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Suhayb.
"""publish_release.py with a fake `gh` and a local server: no test runs `gh` or reaches GitHub (P3-6, Review
Focus 5)."""
from __future__ import annotations

import hashlib
import http.server
import json
import subprocess
import threading
from pathlib import Path

import pytest

import publish_release

TAG = "v0.9.0"
FILES = {
    "Sunroom-0.9.0.sh3p": b"plugin" * 100,
    "sunroom-renderer-0.15.1-linux-x86_64.zip": b"linux" * 500,
    "sunroom-renderer-0.15.1-windows-x64.zip": b"windows" * 500,
    "sunroom-renderer-0.15.1-manifest.json": b'{"renderer": "0.15.1"}',
}
NOTES = "# Sunroom 0.9.0\n\nThe notes.\n"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class FakeGh:
    """The `gh release` calls the tool makes, over releases held in memory."""

    def __init__(self, digests: bool = True):
        self.releases: dict[str, dict] = {}
        self.calls: list[list[str]] = []
        self.digests = digests

    def release(self, tag: str, **assets: bytes) -> dict:
        return self.releases.setdefault(tag, {"assets": dict(assets), "body": "", "prerelease": True,
                                              "draft": False, "title": ""})

    def writes(self) -> list[list[str]]:
        return [call for call in self.calls if call[2] not in ("view", "download")]

    def uploaded(self) -> list[str]:
        return [Path(call[4]).name for call in self.calls if call[2] == "upload"]

    def __call__(self, args: list[str]) -> subprocess.CompletedProcess:
        self.calls.append(list(args))
        assert args[:2] == ["gh", "release"] and "--clobber" not in args
        assert args[args.index("--repo") + 1] == "ksuhiyp/sunroom"
        verb, tag = args[2], args[3]
        value = lambda name: args[args.index(name) + 1]  # noqa: E731
        done = lambda code=0, out="", err="": subprocess.CompletedProcess(args, code, out, err)  # noqa: E731
        if verb == "create":
            release = self.release(tag)
            release["body"] = Path(value("--notes-file")).read_text(encoding="utf-8")
            release["title"] = value("--title")
            return done()
        if tag not in self.releases:
            return done(1, err="release not found\n")
        release = self.releases[tag]
        if verb == "view":
            assets = [{"name": name, "size": len(data), **({"digest": f"sha256:{sha(data)}"} if self.digests else {})}
                      for name, data in release["assets"].items()]
            return done(out=json.dumps({"assets": assets, "body": release["body"], "isDraft": release["draft"]}))
        if verb == "upload":
            path = Path(args[4])
            assert path.name not in release["assets"], "gh refuses a name that is there already"
            release["assets"][path.name] = path.read_bytes()
            return done()
        if verb == "download":
            name = value("--pattern")
            (Path(value("--dir")) / name).write_bytes(release["assets"][name])
            return done()
        if verb == "edit":
            if "--notes-file" in args:
                release["body"] = Path(value("--notes-file")).read_text(encoding="utf-8")
            if "--prerelease=false" in args:
                release["prerelease"] = False
            return done()
        raise AssertionError(args)


@pytest.fixture(autouse=True)
def no_real_program(monkeypatch):
    """Whatever a test forgets to fake fails here, never at the real `gh`. git runs: the notes are compared with the
    tag's in a temporary repository."""
    real = subprocess.run

    def refuse(command, *args, **kwargs):
        if command[0] == "git":
            return real(command, *args, **kwargs)
        raise AssertionError(f"a real program was run: {command}")
    monkeypatch.setattr(publish_release.subprocess, "run", refuse)


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    assets = tmp_path / "assets"
    assets.mkdir()
    for name, data in FILES.items():
        (assets / name).write_bytes(data)
    (tmp_path / "notes.md").write_text(NOTES, encoding="utf-8")
    for args in (("init", "-q"), ("add", "notes.md"),
                 ("-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false",
                  "commit", "-q", "-m", "c"), ("-c", "tag.gpgsign=false", "tag", TAG)):
        subprocess.run(["git", "-C", str(tmp_path), *args], check=True)
    return assets


@pytest.fixture
def public():
    """A local stand-in for the public download addresses, behind a redirect as GitHub's are."""
    served: dict[str, bytes] = {}
    headers: list[str] = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            headers.extend(self.headers.keys())
            prefix, _, name = self.path.rpartition("/")
            if name not in served:
                self.send_error(404)
                return
            if prefix != "/files":
                self.send_response(302)
                self.send_header("Location", f"/files/{name}")
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Length", str(len(served[name])))
            self.end_headers()
            self.wfile.write(served[name])

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    server.served, server.headers = served, headers
    server.base = f"http://127.0.0.1:{server.server_address[1]}/releases/download"
    yield server
    server.shutdown()
    server.server_close()


class Published:
    """The server answers with what the fake release holds."""

    def __init__(self, folder: Path, public, gh: FakeGh):
        self.folder, self.public, self.gh = folder, public, gh
        self.checked: list[tuple[Path, str]] = []
        self.check_exit = 0

    def check(self, assets: Path, tag: str) -> int:
        self.checked.append((assets, tag))
        return self.check_exit

    def fake(self, args):
        done = self.gh(args)
        if args[2] == "upload":
            self.public.served.update(self.gh.releases[args[3]]["assets"])
        return done

    def main(self, *args: str) -> int:
        return publish_release.main(list(args), runner=self.fake, release_check=self.check,
                                    download_base=self.public.base)

    def publish(self, *extra: str) -> int:
        return self.main("publish", "--tag", TAG, "--assets", str(self.folder), "--notes",
                         str(self.folder.parent / "notes.md"), *extra)


@pytest.fixture
def run(folder, public) -> Published:
    return Published(folder, public, FakeGh())


def sums() -> bytes:
    return "".join(f"{sha(FILES[name])}  {name}\n" for name in sorted(FILES)).encode()


def test_a_first_run_creates_a_pre_release_and_uploads_every_file(run):
    assert run.publish() == 0
    assert run.checked == [(run.folder, TAG)]
    create = next(call for call in run.gh.calls if call[2] == "create")
    assert "--prerelease" in create and "--verify-tag" in create
    assert run.gh.releases[TAG]["title"] == "Sunroom 0.9.0"
    assert run.gh.releases[TAG]["assets"] == {**FILES, "SHA256SUMS": sums()}
    assert run.gh.uploaded()[-1] == "SHA256SUMS"
    assert "Authorization" not in run.public.headers


@pytest.mark.parametrize("digests", [True, False])
def test_an_existing_asset_with_other_bytes_is_refused(run, capsys, digests):
    run.gh.digests = digests
    name = "sunroom-renderer-0.15.1-windows-x64.zip"  # sorts after files that are not there yet
    run.gh.release(TAG)["assets"][name] = FILES[name][:-1] + b"X"  # the same size
    assert run.publish() == 1
    assert run.gh.writes() == []  # nothing before it was uploaded either
    assert name in capsys.readouterr().err


@pytest.mark.parametrize("digests", [True, False])
def test_a_second_run_with_the_same_files_uploads_nothing(run, digests):
    run.gh.digests = digests
    assert run.publish() == 0
    run.gh.calls.clear()
    assert run.publish() == 0
    assert run.gh.writes() == []


def test_a_run_after_a_partial_one_uploads_only_what_is_missing(run):
    run.gh.release(TAG)["assets"]["Sunroom-0.9.0.sh3p"] = FILES["Sunroom-0.9.0.sh3p"]
    run.public.served["Sunroom-0.9.0.sh3p"] = FILES["Sunroom-0.9.0.sh3p"]
    assert run.publish() == 0
    assert "Sunroom-0.9.0.sh3p" not in run.gh.uploaded() and len(run.gh.uploaded()) == len(FILES)


@pytest.mark.parametrize("code", [1, 2])
def test_publish_stops_when_release_check_fails(run, code):
    run.check_exit = code
    assert run.publish() == code
    assert run.gh.calls == []


def test_the_read_back_compares_size_and_hash(run, capsys):
    assert run.publish() == 0
    for name, served in (("Sunroom-0.9.0.sh3p", FILES["Sunroom-0.9.0.sh3p"][:-1]),
                         ("sunroom-renderer-0.15.1-manifest.json", b'{"renderer": "0.15.X"}'),
                         ("SHA256SUMS", None)):
        capsys.readouterr()
        good = run.public.served.pop(name)
        if served is not None:
            run.public.served[name] = served
        assert run.publish() == 1, name
        assert name in capsys.readouterr().err
        run.public.served[name] = good
    assert run.publish() == 0


def test_the_notes_gain_the_checksum_table(run):
    assert run.publish() == 0
    body = run.gh.releases[TAG]["body"]
    assert body.startswith(NOTES)
    for name, data in FILES.items():
        assert f"| `{name}` | `{sha(data)}` |" in body
    assert (run.folder.parent / "notes.md").read_text(encoding="utf-8") == NOTES
    assert sorted(path.name for path in run.folder.iterdir()) == sorted(FILES)


def test_notes_that_differ_from_the_tags_are_refused(run, capsys):
    notes = run.folder.parent / "notes.md"
    notes.write_text(NOTES + "an edit nobody committed\n", encoding="utf-8")
    assert run.publish() == 1
    assert run.gh.calls == [] and run.checked == []
    error = capsys.readouterr().err
    assert "notes.md" in error and TAG in error
    notes.write_text(NOTES, encoding="utf-8")
    assert run.publish() == 0


def test_notes_the_tag_does_not_hold_are_refused(run, capsys):
    other = run.folder.parent / "other.md"
    other.write_text(NOTES, encoding="utf-8")
    assert run.main("publish", "--tag", TAG, "--assets", str(run.folder), "--notes", str(other)) == 1
    assert run.gh.calls == []
    assert "other.md" in capsys.readouterr().err


def test_a_dry_run_prints_the_commands_and_runs_none(run, capsys):
    assert run.publish("--dry-run") == 0
    out = capsys.readouterr().out
    assert run.gh.calls == [] and run.checked == []
    assert "release_check.py" in out and "gh release create v0.9.0" in out and "--clobber" not in out
    for name in [*FILES, "SHA256SUMS"]:
        assert any(line.startswith("gh release upload") and name in line for line in out.splitlines()), name


@pytest.mark.parametrize("stray", ["notes-to-self.txt", "folder/"])
def test_a_file_that_is_no_asset_is_refused(run, stray):
    if stray.endswith("/"):
        (run.folder / stray).mkdir()
    else:
        (run.folder / stray).write_text("x")
    assert run.publish() == 1
    assert run.gh.calls == [] and run.checked == []


def test_a_release_that_cannot_be_read_is_not_taken_for_a_missing_one(run):
    calls = []

    def broken(args):
        calls.append(args)
        return subprocess.CompletedProcess(args, 1, "", "HTTP 401: Bad credentials\n")

    run.fake = broken
    assert run.publish() == 1
    assert [call[2] for call in calls] == ["view"]


def test_a_draft_release_is_refused(run):
    run.gh.release(TAG)["draft"] = True
    assert run.publish() == 1
    assert run.gh.writes() == []


def test_final_drops_the_pre_release_mark(run):
    run.gh.release(TAG)
    assert run.main("final", "--tag", TAG) == 0
    assert run.gh.calls == [["gh", "release", "edit", TAG, "--repo", "ksuhiyp/sunroom", "--prerelease=false"]]
    assert run.gh.releases[TAG]["prerelease"] is False


def test_supersede_adds_one_line_to_the_old_notes(run):
    run.gh.release(TAG)["body"] = NOTES
    assert run.main("supersede", "--tag", TAG, "--by", "v0.9.1") == 0
    body = run.gh.releases[TAG]["body"]
    assert body.startswith(NOTES)
    added = body[len(NOTES):].strip().splitlines()
    assert len(added) == 1 and "https://github.com/ksuhiyp/sunroom/releases/tag/v0.9.1" in added[0]
    run.gh.calls.clear()
    assert run.main("supersede", "--tag", TAG, "--by", "v0.9.1") == 0
    assert run.gh.writes() == [] and run.gh.releases[TAG]["body"] == body
