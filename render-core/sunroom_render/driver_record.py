# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The NVIDIA driver version LuxCore's GPU kernels were last started with (P3-5 §5.7, AC-04-3, BL-234), in
`driver.json`. A driver update empties NVIDIA's own caches while LuxCore still says its kernels are cached, so the first
render takes about two minutes: a record that names another driver, or none, tells a job to say `preparing-gpu` and
`prewarm` to run LuxCore's fill. The file is in the folder SUNROOM_KERNEL_CACHE names, else `<Sunroom>/cache/`, with
Sunroom's folder as the plugin's SunroomFolders.root has it."""
import json
import os
import sys
import tempfile
from collections.abc import Mapping
from pathlib import Path

from sunroom_render import kernel_cache


def path(environ: Mapping[str, str] = os.environ, platform: str = sys.platform) -> Path:
    """Where the record belongs; makes nothing."""
    if environ.get(kernel_cache.ENV):
        return Path(environ[kernel_cache.ENV]) / "driver.json"
    if platform == "win32" and environ.get("LOCALAPPDATA"):
        data = Path(environ["LOCALAPPDATA"])
    elif environ.get("XDG_DATA_HOME"):
        data = Path(environ["XDG_DATA_HOME"])
    else:
        data = Path(environ.get("HOME") or Path.home()) / ".local" / "share"
    return data / "Sunroom" / "cache" / "driver.json"


def read(path: Path) -> str | None:
    """The recorded driver version; None when there is no record or it cannot be read."""
    try:
        driver = json.loads(path.read_text(encoding="utf-8"))["driver"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return driver if isinstance(driver, str) else None


def write(path: Path, driver: str) -> None:
    """Replaces the record in one step, making its folder. Raises OSError."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(prefix="driver-", suffix=".tmp", dir=path.parent)
    try:
        with open(handle, "w", encoding="utf-8") as file:
            json.dump({"driver": driver}, file)
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)  # still there only when it did not become the record


def stale(path: Path, driver: str | None) -> bool:
    """True when the record is missing, unreadable or names another driver. An unknown `driver` (None) is never
    compared."""
    return driver is not None and read(path) != driver
