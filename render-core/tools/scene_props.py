# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Test utility, not product code: dump a package's LuxCore scene properties and render-config properties, and diff two
dumps (Plan 9, spec §5). A change to the renderer that must leave night and calibration scenes as they are proves it with
one dump made by main's renderer code and one made by the branch's, on the same packages: only the keys the change is
allowed to touch may differ.

    python render-core/tools/scene_props.py dump --out FILE [--preset standard] PACKAGE.sh3d_render.json...
    python render-core/tools/scene_props.py diff A B [--allow KEY_REGEX]...

`dump` writes `{package: {property name: value}}`, the package as it was named on the command line. A package's properties
are `build_scene(...)[0].ToProperties()` (`scene.*`) and the LuxCore config the engine builds for the job at that preset
(`RenderJob._settings`: `renderengine.*`, `film.*`, `path.*`, ...), on the CPU, each value its string, or the list of its
strings when it has several. Every absolute path (the work folder's textures, the film outputs' file names) is written as
`<work>/<name>`, so two dumps made in two folders, or on two machines, compare equal. LuxCore gives each material and object
that has no `id` of its own one from a generator that runs on through the process (`scene.materials.m0.id` is 3364224 in a
fresh process and 706207 in the next scene it builds), so the scene is built twice and an `id` that differs between the two
builds is written `<auto>`; the ids the renderer sets itself (the glass's, the unlit materials', the light groups') stay, and
a change to one of them shows. Any other property that differs between the two builds fails the dump.

`diff` prints each key whose values differ, or that one dump has and the other has not, with both values, and exits 1 when
one of them matches no `--allow` (`re.fullmatch` on the key); 0 otherwise. A package in one dump only always fails.

The tool imports `sunroom_render` from whichever Python runs it, so the two dumps are made by two venvs:

    /path/to/main/render-core/.venv/bin/python render-core/tools/scene_props.py dump --out old.json PACKAGE...
    render-core/.venv/bin/python render-core/tools/scene_props.py dump --out new.json PACKAGE...
    render-core/.venv/bin/python render-core/tools/scene_props.py diff old.json new.json --allow 'scene\\.lights\\.sky.*'

It calls only what the renderer has had since 0.10.0 (`build_scene` with its defaults, `RenderJob._settings`), so it runs
under main's code as under the branch's.
"""
import argparse
import contextlib
import json
import re
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path

import pyluxcore

from sunroom_render import devices, lenses, sky_colour
from sunroom_render.config import load_config
from sunroom_render.contract import ContractError, parse_package, read_package
from sunroom_render.engine import RenderJob, RenderRequest, night_halts
from sunroom_render.scene_loader import build_scene

WORK = "<work>"  # what the work folder and the job folder are called in a dump
AUTO = "<auto>"  # the value of an `id` that LuxCore assigned itself
PRESET = "standard"
_ABSOLUTE = re.compile(r"^(?:/|[A-Za-z]:[\\/])")  # a POSIX path or a Windows drive path
_SEPARATORS = re.compile(r"[\\/]")
_NO_GPU = devices.Probe(luxcore=pyluxcore.Version(), devices=[], optix=False, notes=[])  # the job's probe: the CPU


def dump(package: Path, preset: str = PRESET, *, work: Path | None = None) -> dict[str, object]:
    """The LuxCore scene properties and the render-config properties of `package` (a `.sh3d_render.json`), by property
    name in sorted order. The scene is built in `work` (its textures go under `work/lux/`; None: a temporary folder that
    is removed after), the config for the CPU at `preset` with the film outputs in the same folder, as `RenderJob._run`
    builds them. Every absolute path in a value is `<work>/<name>`."""
    devices.init_luxcore()
    config = load_config()
    raw = read_package(Path(package))
    render = raw.render
    package_ = parse_package(raw)
    with _folder(work) as folder:
        scene, stats = build_scene(package_, folder, config)
        first = _strings(scene.ToProperties())
        del scene
        again, _ = build_scene(package_, folder, config)  # LuxCore's own ids differ between two builds, the loader's do not
        scene_props = _without_auto_ids(first, _strings(again.ToProperties()))
        del again
        job = RenderJob(RenderRequest(Path(package), device="cpu", preset=preset), lambda event: None, config, _NO_GPU)
        # The arguments `RenderJob._run` gives `_settings`: the JSON's own quality and size, the scene's stats
        quality = render["quality"]
        sun = render["environment"]["sun"]["enabled"]
        halts = night_halts(job._halts(quality), config.tunables, sun)
        sky = stats.sky_picture is not None
        behind_glass = stats.sky_behind_glass
        if sky and lenses.rendered_lens(render["camera"]) not in sky_colour.MAPPED_LENSES:
            sky = behind_glass = False  # the lens has no sky layers (the engine's note SKY_LENS_NOTE)
        settings = job._settings(folder, render["image"]["width"], render["image"]["height"], halts, None,
                                 quality["denoise"], stats.unlit, sun, sky, behind_glass, glass=stats.glass)
        config_props = _strings(settings)
        shared = scene_props.keys() & config_props.keys()
        if shared:
            raise ValueError(f"{package}: a scene property and a config property are both named {sorted(shared)[0]}")
        merged = {**scene_props, **config_props}
        return {key: _portable(merged[key], folder, Path(package).parent) for key in sorted(merged)}


@contextlib.contextmanager
def _folder(work: Path | None) -> Iterator[Path]:
    if work is not None:
        Path(work).mkdir(parents=True, exist_ok=True)
        yield Path(work).absolute()
        return
    with tempfile.TemporaryDirectory(prefix="scene-props-") as temporary:
        yield Path(temporary).absolute()


def _strings(props: pyluxcore.Properties) -> dict[str, object]:
    """Each property by name, its value a string, or the list of them for a vector (`GetString()` is the first only)."""
    found: dict[str, object] = {}
    for name in props.GetAllNames():
        values = [str(value) for value in props.Get(name).GetStrings()]
        found[name] = values[0] if len(values) == 1 else values
    return found


def _without_auto_ids(first: dict[str, object], second: dict[str, object]) -> dict[str, object]:
    """`first`, with `AUTO` for each `id` whose value differs in `second`, the same scene built a second time in this
    process (LuxCore's own ids run on, the loader's are the same). ValueError for any other difference between them: a
    property that varies from build to build cannot be compared between dumps."""
    if first.keys() != second.keys():
        raise ValueError(f"two builds of one scene have different properties: {sorted(first.keys() ^ second.keys())[:3]}")
    found = dict(first)
    for key, value in first.items():
        if value != second[key]:
            if not key.endswith(".id"):
                raise ValueError(f"{key} differs between two builds of one scene: {value!r}, {second[key]!r}")
            found[key] = AUTO
    return found


def _portable(value: object, *folders: Path) -> object:
    """`value` with an absolute path as `<work>/<name>`, and any other mention of `folders` as `<work>`."""
    if isinstance(value, list):
        return [_portable(item, *folders) for item in value]
    text = str(value)
    if _ABSOLUTE.match(text):
        return f"{WORK}/{_SEPARATORS.split(text.rstrip("/\\"))[-1]}"
    for folder in folders:
        text = text.replace(str(folder), WORK)
    return text


MISSING = object()  # a key that one dump does not have


def differences(old: dict, new: dict) -> list[tuple[str, str, object, object]]:
    """(package, key, old value, new value) for every key whose values differ, MISSING where a dump has no such key; a
    package that only one dump has is one row with an empty key."""
    rows: list[tuple[str, str, object, object]] = []
    for package in sorted(old.keys() | new.keys()):
        if package not in old or package not in new:
            rows.append((package, "", old.get(package, MISSING), new.get(package, MISSING)))
            continue
        for key in sorted(old[package].keys() | new[package].keys()):
            before, after = old[package].get(key, MISSING), new[package].get(key, MISSING)
            if before != after:
                rows.append((package, key, before, after))
    return rows


def _shown(value: object) -> str:
    return "(none)" if value is MISSING else json.dumps(value, ensure_ascii=False)


def report(old: dict, new: dict, allow: list[str]) -> tuple[list[str], int]:
    """The lines to print, and how many differences no `allow` regex names (a package in one dump only is never named)."""
    lines, refused = [], 0
    for package, key, before, after in differences(old, new):
        named = key != "" and any(re.fullmatch(pattern, key) for pattern in allow)
        refused += not named
        where = f"{package}: {key}" if key else f"{package}: package in one dump only"
        lines.append(f"{'allowed  ' if named else 'DIFFERENT'} {where}  old {_shown(before)}  new {_shown(after)}")
    lines.append(f"{len(lines)} differ, {refused} not allowed")
    return lines, refused


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    dumper = commands.add_parser("dump", help="write the properties of each package to FILE")
    dumper.add_argument("--out", required=True, type=Path)
    dumper.add_argument("--preset", default=PRESET, help="a tunables preset: its halts and path depth go in the config")
    dumper.add_argument("packages", nargs="+", type=Path, metavar="PACKAGE")
    differ = commands.add_parser("diff", help="print what differs between two dumps; exit 1 unless every key is allowed")
    differ.add_argument("old", type=Path, metavar="A")
    differ.add_argument("new", type=Path, metavar="B")
    differ.add_argument("--allow", action="append", default=[], metavar="KEY_REGEX",
                        help="a difference at a key that this matches in full is allowed (repeatable)")
    args = parser.parse_args(argv)
    if args.command == "dump":
        dumps = {}
        for package in args.packages:
            try:
                dumps[str(package)] = dump(package, args.preset)
            except (ContractError, OSError, ValueError) as error:
                print(f"scene_props: {package}: {error}", file=sys.stderr)
                return 2
        args.out.write_text(json.dumps(dumps, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        return 0
    for pattern in args.allow:
        try:
            re.compile(pattern)
        except re.error as error:
            parser.error(f"--allow {pattern!r}: {error}")
    lines, refused = report(json.loads(args.old.read_text(encoding="utf-8")),
                            json.loads(args.new.read_text(encoding="utf-8")), args.allow)
    print("\n".join(lines))
    return 1 if refused else 0


if __name__ == "__main__":
    sys.exit(main())
