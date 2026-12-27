# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Where LuxCore keeps its GPU kernel cache (P3-4 §5.4, AC-04-3, BL-033).

On Windows LuxCore 2.10.1 puts `luxcorerender.org` under the process's TMP or TEMP, which a Temp clean-up empties, so
the next render compiles for minutes. `place()` points both, for this process, at `%LOCALAPPDATA%\\Sunroom\\cache\\luxcore`
(or `SUNROOM_KERNEL_CACHE`); it must run before pyluxcore is imported, so this module imports nothing that loads it.
On Linux LuxCore keeps `$HOME/.config/luxcorerender.org`, and nothing changes. An old `%TEMP%\\luxcorerender.org` is left
where it is."""
import os
import sys
from collections.abc import Mapping, MutableMapping
from dataclasses import dataclass
from pathlib import Path

ENV = "SUNROOM_KERNEL_CACHE"


@dataclass(frozen=True)
class KernelCache:
    folder: str  # the folder that holds LuxCore's `luxcorerender.org` cache folder for this process
    placed: bool  # True when place() set TMP and TEMP to `folder`
    note: str | None  # why it was not placed (Windows), else None


_placed: KernelCache | None = None  # the last place() result


def wanted(argv: list[str]) -> bool:
    """False only for the `fingerprint` command, which renders nothing."""
    return argv[:1] != ["fingerprint"]


def place(environ: MutableMapping[str, str] = os.environ, platform: str = sys.platform) -> KernelCache:
    """On Windows, makes the cache folder and sets TMP and TEMP to it. A folder that cannot be made or written leaves
    them as they were, with the reason in `note`: the render goes on with the cache in %TEMP%."""
    global _placed
    cache = _wanted_place(environ, platform)
    if platform == "win32" and cache.note is None:
        try:
            folder = Path(cache.folder)
            folder.mkdir(parents=True, exist_ok=True)
            probe = folder / ".sunroom-write-test"
            probe.write_bytes(b"")
            probe.unlink(missing_ok=True)  # another renderer starting now may have removed it
        except OSError as error:
            cache = KernelCache(environ.get("TEMP", ""), False, f"{type(error).__name__}: {error}")
        else:
            environ["TMP"] = environ["TEMP"] = cache.folder
            cache = KernelCache(cache.folder, True, None)
    _placed = cache
    return cache


def current() -> KernelCache:
    """The last place() result. Before any, where LuxCore will really put its cache: %TEMP% on Windows, `placed` false.
    Makes and sets nothing."""
    if _placed is not None:
        return _placed
    if sys.platform == "win32":
        return KernelCache(os.environ.get("TEMP", ""), False, "not placed: place() was not called")
    return _wanted_place(os.environ, sys.platform)


def startup_line(cache: KernelCache, version: str) -> str:
    """The line the renderer writes to its stderr (the plugin's renderer-stderr.log) at start."""
    line = f"sunroom_render {version}: kernel cache {cache.folder}"
    return line if cache.note is None else f"{line}; not placed: {cache.note}"


def _wanted_place(environ: Mapping[str, str], platform: str) -> KernelCache:
    """Where the cache belongs, `placed` still false; reads `environ` only."""
    if platform != "win32":
        return KernelCache(str(Path(environ.get("HOME", "")) / ".config"), False, None)
    if environ.get(ENV):
        return KernelCache(environ[ENV], False, None)
    if environ.get("LOCALAPPDATA"):
        return KernelCache(str(Path(environ["LOCALAPPDATA"]) / "Sunroom" / "cache" / "luxcore"), False, None)
    return KernelCache(environ.get("TEMP", ""), False, "no LOCALAPPDATA")
