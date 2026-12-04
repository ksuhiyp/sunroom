# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""rent-A9 at its current version (BL-006; Phase 2 Plan 8, spec 2026-12-03 §6.5): a frozen copy of a local home,
registered in golden/local-scenes.json with its new hash, and its role read from the case's exported package."""
import hashlib
import json
import os
import shutil
from datetime import date

import pytest

import freeze_home

TODAY = date(2026, 12, 3)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def home(tmp_path):
    source = tmp_path / "onedrive" / "rent A9.sh3d"
    source.parent.mkdir()
    source.write_bytes(b"PK\x03\x04 a home " * 1000)
    local = tmp_path / "local-scenes.json"
    local.write_text(json.dumps({"description": "local homes", "scenes": [
        {"id": "rent-A9", "file": "C:\\Users\\x\\OneDrive\\rent A9.sh3d", "sha256": "a" * 64, "bytes": 316344901,
         "required": True, "role": "Suhayb's own home: night"},
        {"id": "other", "file": "C:\\other.sh3d", "sha256": "b" * 64, "bytes": 10, "required": False,
         "role": "another"}]}, indent=2), encoding="utf-8")
    return source, local, tmp_path / "homes"


def fake_windows(path):
    return "C:\\homes\\" + path.name


def test_BL_006_freeze_copies_the_home_and_registers_its_new_hash(home):
    source, local, homes = home
    result = freeze_home.freeze(source, "rent-A9", homes, local, TODAY, to_windows=fake_windows)
    copy = homes / "rent-A9-20261203.sh3d"
    assert copy.read_bytes() == source.read_bytes()
    entries = {e["id"]: e for e in json.loads(local.read_text(encoding="utf-8"))["scenes"]}
    assert entries["rent-A9"]["sha256"] == sha(source)
    assert entries["rent-A9"]["bytes"] == source.stat().st_size
    assert entries["rent-A9"]["file"] == "C:\\homes\\rent-A9-20261203.sh3d"
    assert entries["rent-A9"]["role"] == "Suhayb's own home: night"
    assert entries["rent-A9"]["required"] is True
    assert entries["other"] == {"id": "other", "file": "C:\\other.sh3d", "sha256": "b" * 64, "bytes": 10,
                                "required": False, "role": "another"}
    assert result == {"id": "rent-A9", "file": "C:\\homes\\rent-A9-20261203.sh3d", "sha256": sha(source),
                      "bytes": source.stat().st_size, "was": {"sha256": "a" * 64, "bytes": 316344901}}


def test_BL_006_freeze_never_writes_the_source(home, monkeypatch):
    source, local, homes = home
    before, mtime = sha(source), source.stat().st_mtime_ns
    freeze_home.freeze(source, "rent-A9", homes, local, TODAY, to_windows=fake_windows)
    assert sha(source) == before and source.stat().st_mtime_ns == mtime

    other = source.with_name("changing.sh3d")
    other.write_bytes(b"one version")
    registered = local.read_text(encoding="utf-8")
    real_copy = shutil.copyfile

    def copy_while_it_changes(src, dst, *args, **kwargs):
        result = real_copy(src, dst, *args, **kwargs)
        with open(src, "ab") as changed:  # OneDrive syncs a new version during the copy
            changed.write(b"!")
        return result

    monkeypatch.setattr(freeze_home.shutil, "copyfile", copy_while_it_changes)
    with pytest.raises(freeze_home.FreezeError, match="changed"):
        freeze_home.freeze(other, "rent-A9", homes / "second", local, TODAY, to_windows=fake_windows)
    assert local.read_text(encoding="utf-8") == registered
    assert not (homes / "second" / "rent-A9-20261203.sh3d").exists()


def test_BL_006_freeze_refuses_to_overwrite_a_different_frozen_copy(home):
    source, local, homes = home
    homes.mkdir()
    (homes / "rent-A9-20261203.sh3d").write_bytes(b"an older freeze of the same day")
    registered = local.read_text(encoding="utf-8")
    with pytest.raises(freeze_home.FreezeError, match="rent-A9-20261203.sh3d"):
        freeze_home.freeze(source, "rent-A9", homes, local, TODAY, to_windows=fake_windows)
    assert local.read_text(encoding="utf-8") == registered
    assert (homes / "rent-A9-20261203.sh3d").read_bytes() == b"an older freeze of the same day"
    shutil.copyfile(source, homes / "rent-A9-20261203.sh3d")  # the same file again: no refusal
    assert freeze_home.freeze(source, "rent-A9", homes, local, TODAY, to_windows=fake_windows)["sha256"] == sha(source)


def test_BL_006_freeze_refuses_an_id_that_is_not_registered(home):
    source, local, homes = home
    with pytest.raises(freeze_home.FreezeError, match="nope"):
        freeze_home.freeze(source, "nope", homes, local, TODAY, to_windows=fake_windows)


def package(lens="pinhole", fov=63.0, sun=False, elevation=-20.0, ceiling=True):
    return {"camera": {"kind": "observer", "lens": lens, "horizontalFov_deg": fov},
            "environment": {"sun": {"enabled": sun, "elevation_deg": elevation}},
            "lights": {"points": [], "ceiling": [{"kind": "ceilingLight"}] if ceiling else []}}


def test_BL_006_role_reads_lens_fov_day_and_ceiling_from_the_package(home, tmp_path):
    assert freeze_home.role_text(package()) == "Default lens, 63° wide, night, ceiling light on"
    day = freeze_home.role_text(package(lens="normal", fov=120.4, sun=True, elevation=30.2, ceiling=False))
    assert day == "Depth of field lens, 120° wide, day, sun 30°, ceiling light off"
    _, local, _ = home
    result = freeze_home.set_role(local, "rent-A9", day)
    assert result == {"id": "rent-A9", "role": day, "was": "Suhayb's own home: night", "changed": "night → day"}
    entries = {e["id"]: e for e in json.loads(local.read_text(encoding="utf-8"))["scenes"]}
    assert entries["rent-A9"]["role"] == day and entries["other"]["role"] == "another"
    assert "changed" not in freeze_home.set_role(local, "rent-A9", day)
    path = tmp_path / "rent-A9.sh3d_render.json"
    path.write_text(json.dumps(package()), encoding="utf-8")
    assert freeze_home.main(["role", str(path), "--id", "rent-A9", "--local", str(local)]) == 0


def test_BL_006_freeze_writes_through_a_symlinked_local_scenes_file(home):
    """A worktree's golden/local-scenes.json is a symlink to the main checkout's: the registration lands in the file
    it points at, and the link stays (final review I4)."""
    source, local, homes = home
    real = local.with_name("main-local-scenes.json")
    local.rename(real)
    local.symlink_to(real)
    freeze_home.freeze(source, "rent-A9", homes, local, TODAY, to_windows=fake_windows)
    assert local.is_symlink()
    entries = {e["id"]: e for e in json.loads(real.read_text(encoding="utf-8"))["scenes"]}
    assert entries["rent-A9"]["sha256"] == sha(source)
