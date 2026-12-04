# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""A local comparison home frozen at its current version (BL-006; Phase 2 Plan 8, spec 2026-12-03 §6.5).

    render-core/.venv/bin/python plugin/tools/freeze_home.py freeze SOURCE --id ID [--local golden/local-scenes.json]
    render-core/.venv/bin/python plugin/tools/freeze_home.py role PACKAGE --id ID [--local golden/local-scenes.json]

``freeze`` copies SOURCE (a home Suhayb keeps working on, such as rent-A9 in OneDrive; a Windows or WSL path) to
``%LOCALAPPDATA%\\Sunroom\\compare\\homes\\<ID>-<yyyyMMdd>.sh3d``, checks the source's SHA-256 before and after the
copy and the copy's against it, and points ID's entry of the (git-ignored) local scenes file at the copy: ``file`` (its
Windows path), ``sha256``, ``bytes``; nothing else changes. The source is only ever read. It refuses to overwrite a
different file of the copy's name. ``role`` writes the entry's ``role`` from the case's exported package (lens, field
of view, day or night, the sun's elevation, the ceiling light). Each prints one JSON line.
"""
import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
LOCAL = REPO / "golden" / "local-scenes.json"
LENSES = {"pinhole": "Default lens", "normal": "Depth of field lens", "fisheye": "Fisheye lens",
          "spherical": "Spherical lens"}  # SH3D's Camera.Lens names, as its Create photo panel shows them


class FreezeError(Exception):
    pass


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as file:
        for block in iter(lambda: file.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _read(local: Path) -> dict:
    return json.loads(Path(local).read_text(encoding="utf-8"))


def _entry(data: dict, home_id: str) -> dict:
    entry = next((e for e in data.get("scenes", []) if e.get("id") == home_id), None)
    if entry is None:
        raise FreezeError(f"{home_id} is not an entry of the local scenes file")
    return entry


def _write(local: Path, data: dict) -> None:
    """Writes the local scenes file whole or not at all, through a symlink (a worktree's file is a link to the main
    checkout's: replacing the link would register the home in the worktree alone; final review I4)."""
    local = Path(local).resolve()
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=local.parent, delete=False, suffix=".tmp") as file:
        file.write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    os.replace(file.name, local)


def freeze(source: Path, home_id: str, homes: Path, local: Path, today: date, to_windows=None) -> dict:
    """Copies `source` to `homes/<id>-<yyyyMMdd>.sh3d` and registers the copy in `local`; returns {id, file, sha256,
    bytes, was: {sha256, bytes}}. `to_windows` turns the copy's path into the Windows path the entry holds
    (`compare.windows_path` by default)."""
    if to_windows is None:
        import compare
        to_windows = compare.windows_path
    data = _read(local)
    entry = _entry(data, home_id)
    source = Path(source)
    before = sha256(source)
    copy = Path(homes) / f"{home_id}-{today.strftime('%Y%m%d')}.sh3d"
    if copy.exists():
        if sha256(copy) != before:
            raise FreezeError(f"{copy} exists and is a different file: move it away or freeze another day")
    else:
        copy.parent.mkdir(parents=True, exist_ok=True)
        partial = copy.with_name(copy.name + ".partial")
        shutil.copyfile(source, partial)
        after, copied = sha256(source), sha256(partial)
        if after != before or copied != before:
            partial.unlink()
            raise FreezeError(f"{source} changed during the copy (sha256 {before} before, {after} after, the copy "
                              f"{copied}): wait until it is synced and saved, then freeze again")
        os.replace(partial, copy)
    was = {"sha256": entry.get("sha256"), "bytes": entry.get("bytes")}
    entry.update(file=to_windows(copy), sha256=before, bytes=copy.stat().st_size)
    _write(local, data)
    return {"id": home_id, "file": entry["file"], "sha256": before, "bytes": entry["bytes"], "was": was}


def role_text(package: dict) -> str:
    """One line naming the case's lens, its horizontal field of view, day or night (the package's sun), the sun's
    elevation by day and the ceiling light (a ceiling sphere light, or an old package's area ceiling light)."""
    camera, sun = package["camera"], package["environment"]["sun"]
    lights = package.get("lights", {})
    parts = [LENSES.get(camera["lens"], camera["lens"] + " lens"), f"{round(camera['horizontalFov_deg'])}° wide"]
    parts += [f"day, sun {round(sun['elevation_deg'])}°"] if sun["enabled"] else ["night"]
    parts.append("ceiling light " + ("on" if lights.get("ceiling") or lights.get("area") else "off"))
    return ", ".join(parts)


def _is_night(role: str) -> bool:
    return "night" in role.lower() and "day," not in role.lower()


def set_role(local: Path, home_id: str, role: str) -> dict:
    """Writes `role` into the entry; {id, role, was}, with "changed": "night → day" (or back) when that flipped."""
    data = _read(local)
    entry = _entry(data, home_id)
    was = entry.get("role")
    entry["role"] = role
    _write(local, data)
    result = {"id": home_id, "role": role, "was": was}
    if was is not None and _is_night(was) != _is_night(role):
        result["changed"] = "night → day" if _is_night(was) else "day → night"
    return result


def _local_path(text: str) -> Path:
    if len(text) > 1 and text[1] == ":" or text.startswith("\\\\"):
        import compare
        return compare.wsl_path(text)
    return Path(text)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("command", choices=("freeze", "role"))
    parser.add_argument("path", help="freeze: the home to copy; role: the case's .sh3d_render.json")
    parser.add_argument("--id", required=True, dest="home_id")
    parser.add_argument("--local", type=Path, default=LOCAL)
    args = parser.parse_args(argv)
    try:
        if args.command == "freeze":
            import compare
            homes = compare.wsl_path(compare.powershell("[Console]::Out.Write($env:LOCALAPPDATA)")) / "Sunroom" \
                / "compare" / "homes"
            result = freeze(_local_path(args.path), args.home_id, homes, args.local, date.today())
        else:
            package = json.loads(_local_path(args.path).read_text(encoding="utf-8"))
            result = set_role(args.local, args.home_id, role_text(package))
    except (FreezeError, OSError) as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False))
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
