# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The driver record (sunroom_render.driver_record, P3-5 §5.7, AC-04-3, BL-234)."""
import json
from pathlib import Path

import pytest

from sunroom_render import driver_record


@pytest.mark.parametrize("environ, platform, folder", [
    ({"SUNROOM_KERNEL_CACHE": "/k", "LOCALAPPDATA": "/l", "HOME": "/h"}, "win32", "/k"),
    ({"SUNROOM_KERNEL_CACHE": "/k", "XDG_DATA_HOME": "/x", "HOME": "/h"}, "linux", "/k"),
    ({"LOCALAPPDATA": "/l", "XDG_DATA_HOME": "/x", "HOME": "/h"}, "win32", "/l/Sunroom/cache"),
    ({"SUNROOM_KERNEL_CACHE": "", "LOCALAPPDATA": "/l", "XDG_DATA_HOME": "/x", "HOME": "/h"}, "linux",
     "/x/Sunroom/cache"),
    ({"XDG_DATA_HOME": "", "HOME": "/h"}, "linux", "/h/.local/share/Sunroom/cache"),
])
def test_the_record_is_in_sunrooms_cache_folder(environ, platform, folder):
    assert driver_record.path(environ, platform) == Path(folder) / "driver.json"


def test_a_write_makes_the_folder_and_reads_back_leaving_one_file(tmp_path):
    record = tmp_path / "a" / "b" / "driver.json"
    driver_record.write(record, "560.94")
    driver_record.write(record, "570.65")
    assert driver_record.read(record) == "570.65"
    assert json.loads(record.read_text(encoding="utf-8")) == {"driver": "570.65"}
    assert [file.name for file in record.parent.iterdir()] == ["driver.json"]


def test_stale_when_missing_or_another_driver(tmp_path):
    record = tmp_path / "driver.json"
    assert driver_record.read(record) is None
    assert driver_record.stale(record, "560.94")
    driver_record.write(record, "560.94")
    assert not driver_record.stale(record, "560.94")
    assert driver_record.stale(record, "570.65")


@pytest.mark.parametrize("content", [b"not json", b"\xff\xfe", b'["560.94"]', b'{"driver": 560}', b"{}"])
def test_an_unreadable_record_is_stale(tmp_path, content):
    record = tmp_path / "driver.json"
    record.write_bytes(content)
    assert driver_record.read(record) is None and driver_record.stale(record, "560.94")


def test_an_unknown_driver_is_never_compared(tmp_path):
    record = tmp_path / "driver.json"
    assert not driver_record.stale(record, None)
    driver_record.write(record, "560.94")
    assert not driver_record.stale(record, None)
