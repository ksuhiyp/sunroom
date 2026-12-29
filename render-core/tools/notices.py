# SPDX-License-Identifier: Apache-2.0
# Copyright (C) 2026 Suhayb.
"""The renderer zips' THIRD-PARTY-NOTICES.txt (UC-23, BL-237; design P3-6 section 5.3). Standard library only.

    render-core/.venv/bin/python render-core/tools/notices.py RENDERER windows-x64|linux-x86_64 [--catalogue FILE]

render(renderer, platform, catalogue) builds the notices of the tree under `renderer` (the folder that holds
python/) from what the tree holds and from render-core/notices/catalogue.json: Python, every wheel in site-packages
(its METADATA's licence and its licence files, read in place), every native library bundled in the wheels (matched to
the catalogue's `native` rows), the libraries compiled into pyluxcore (the `linked` rows, which leave no file to find)
the written source offer for pyluxcore's GPL and LGPL parts, and NVRTC with the Terms for NVRTC last.
A library no row matches, a wheel with no licence file, a catalogue text whose SHA-256 differs and a licence file the
catalogue names but the tree lacks fail with build_zips.BuildError, which names
them all at once. Sorted plain text, LF, UTF-8, nothing of the build machine in it: the same tree gives the same bytes.
The command line prints the notices to stdout (Task 10's check runs render on unpacked zips)."""
from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import re
import sys
import textwrap
from pathlib import Path

from build_zips import BuildError

CATALOGUE = Path(__file__).resolve().parents[1] / "notices" / "catalogue.json"
PLATFORMS = ("windows-x64", "linux-x86_64")
WIDTH = 118
RULE = "=" * WIDTH
# the -<hash> auditwheel (8 hex digits) and delvewheel (32) put before .so / .dll
_WHEEL_HASH = re.compile(r"-[0-9a-f]{8}(?=\.so(\.|$))|-[0-9a-f]{32}(?=\.dll$)")
_EXTENSION = re.compile(r"\.pyd$|\.cpython-\d+[^/]*\.so$|\.abi3\.so$")
_LICENCE_NAME = re.compile(r"^(licen[cs]e|copying|notice|authors|copyright)", re.IGNORECASE)


def site_packages(renderer: Path, platform: str) -> Path:
    if platform not in PLATFORMS:
        raise BuildError(f"unknown platform {platform!r}; one of {', '.join(PLATFORMS)}")
    if platform.startswith("windows"):
        return renderer / "python" / "Lib" / "site-packages"
    found = sorted((renderer / "python" / "lib").glob("python3.*/site-packages"))
    if len(found) != 1:
        raise BuildError(f"not one python3.*/site-packages under {renderer / 'python' / 'lib'}")
    return found[0]


def _relative(path: Path, renderer: Path) -> str:
    return path.relative_to(renderer).as_posix()


def _is_native(path: Path) -> bool:
    name = path.name
    if _EXTENSION.search(name):
        return False  # a package's own Python extension
    if re.search(r"\.(dll|exe)$", name, re.IGNORECASE) or re.search(r"\.so(\.|$)", name):
        return True
    if "." in name:
        return False
    with open(path, "rb") as file:
        return file.read(4) == b"\x7fELF"  # a program with no suffix, like oidnDenoise


def native_libraries(renderer: Path, platform: str) -> list[str]:
    """The .dll and .so* files inside site-packages that are not a package's own Python extension (*.pyd,
    *.cpython-313*.so), and the programs beside them (.exe, an ELF file with no suffix); paths relative to renderer,
    sorted."""
    site = site_packages(renderer, platform)
    return sorted(_relative(path, renderer) for path in site.rglob("*") if path.is_file() and _is_native(path))


def unhashed(name: str) -> str:
    """A bundled library's file name without the -<hash> auditwheel or delvewheel adds."""
    return _WHEEL_HASH.sub("", name)


def _headers(metadata: str) -> dict[str, list[str]]:
    headers: dict[str, list[str]] = {}
    key = None
    for line in metadata.split("\n\n", 1)[0].splitlines():
        if line[:1] in (" ", "\t") and key:
            headers[key][-1] += "\n" + line.strip()
            continue
        key, _, value = line.partition(":")
        headers.setdefault(key.strip(), []).append(value.strip())
    return headers


def _licence_of(headers: dict[str, list[str]]) -> str:
    if headers.get("License-Expression"):
        return headers["License-Expression"][0]
    stated = (headers.get("License") or [""])[0].splitlines()
    if stated and stated[0] and len(stated[0]) <= 100:
        return stated[0]
    classified = [value.split("::")[-1].strip() for value in headers.get("Classifier", [])
                  if value.startswith("License ::")]
    return " AND ".join(classified) if classified else "not stated in its METADATA"


def wheels(renderer: Path, platform: str) -> tuple[list[dict], list[str]]:
    """Each distribution in site-packages: name, version, licence and licence files (relative to renderer); and the
    problems (a wheel with no licence file)."""
    site = site_packages(renderer, platform)
    found, problems = [], []
    for info in sorted(site.glob("*.dist-info")):
        try:
            headers = _headers((info / "METADATA").read_text(encoding="utf-8"))
        except OSError as error:
            raise BuildError(f"no METADATA in {_relative(info, renderer)}: {error}") from error
        name, version = (headers.get("Name") or ["?"])[0], (headers.get("Version") or ["?"])[0]
        files = {path for path in (info / "licenses").rglob("*") if path.is_file()}
        files |= {path for path in info.iterdir() if path.is_file() and _LICENCE_NAME.match(path.name)}
        for named in headers.get("License-File", []):
            files |= {path for path in (info / named, info / "licenses" / named) if path.is_file()}
        if not files:
            problems.append(f"a wheel with no licence file: {name} {version} ({_relative(info, renderer)})")
        found.append({"name": name, "version": version, "licence": _licence_of(headers),
                      "files": sorted(_relative(path, renderer) for path in files)})
    found.sort(key=lambda wheel: (re.sub(r"[-_.]+", "-", wheel["name"]).lower(), wheel["version"]))
    return found, problems


def catalogue_texts(catalogue: dict) -> list[dict]:
    """Every {text, sha256, source} the catalogue names, in its order (a text named twice comes once)."""
    rows = catalogue["renderer"]["parts"] + catalogue["python"] + catalogue["native"] + catalogue["linked"]
    seen, out = set(), []
    for row in rows:
        for entry in ([row] if "text" in row else []) + row.get("extraTexts", []):
            if entry["text"] not in seen:
                seen.add(entry["text"])
                out.append(entry)
    return out


class _Texts:
    """The catalogue's texts, read and hash-checked once; each printed once, in its section, at first use."""

    def __init__(self, folder: Path, catalogue: dict, problems: list[str]):
        self.data: dict[str, str] = {}
        for entry in catalogue_texts(catalogue):
            path = folder / "texts" / entry["text"]
            try:
                raw = path.read_bytes()
            except OSError:
                problems.append(f"a catalogue text is missing: texts/{entry['text']}")
                continue
            if hashlib.sha256(raw).hexdigest() != entry["sha256"]:
                problems.append(f"a catalogue text's SHA-256 differs from the catalogue's: texts/{entry['text']}")
                continue
            self.data[entry["text"]] = raw.decode("utf-8")
        self.printed: set[str] = set()

    def names(self, row: dict) -> list[str]:
        return ([row["text"]] if "text" in row else []) + [extra["text"] for extra in row.get("extraTexts", [])]

    def block(self, names: list[str]) -> list[str]:
        out = []
        for name in names:
            if name in self.printed or name not in self.data:
                continue
            self.printed.add(name)
            out += ["", f"----- {name} -----", "", self.data[name].rstrip("\n")]
        return out


def _wrapped(text: str) -> list[str]:
    """One field of an entry, wrapped at the rule's width; a URL or path is never broken."""
    return textwrap.wrap(text, WIDTH, initial_indent="  ", subsequent_indent="    ", break_long_words=False,
                         break_on_hyphens=False)


def _entry(row: dict, texts: _Texts, where: str, *, head: str | None = None) -> list[str]:
    fields = [f"Project: {row['project']}"] if head else []
    fields += [f"Version: {row['version']}", f"Licence: {row['licence']}"]
    if row.get("copyright"):
        fields.append(row["copyright"])
    fields.append(f"Source: {row['url']}")
    if row.get("evidence"):
        fields.append(f"Evidence: {row['evidence']}")
    if row.get("note"):
        fields.append(f"Note: {row['note']}")
    if row.get("file"):
        fields.append(f"Licence text: {where}{row['file']} (in this zip)")
    fields += [f"Licence text: {name} (below, in this section or an earlier one)" for name in texts.names(row)]
    lines = [f"- {head or row['project']}"]
    for field in fields:
        lines += _wrapped(field)
    return lines


def _section(number: int, title: str) -> list[str]:
    return ["", RULE, f"{number}. {title}", RULE, ""]


def _sorted(rows: list[dict]) -> list[dict]:
    return sorted(rows, key=lambda row: (row["project"].casefold(), row["version"]))


def _source_offer(platform: str) -> list[str]:
    """The written offer of the source of pyluxcore's GPL and LGPL parts (Suhayb, 29 Dec 2026)."""
    linux = (" In this Linux zip it also contains GNU libiconv 1.17, linked statically, under the GNU Lesser General "
             "Public License version 2.1." if platform.startswith("linux") else "")
    paragraphs = [
        "The renderer's pyluxcore library (LuxCoreRender 2.10.1, as published on PyPI) contains code under the GNU "
        "General Public License version 2 or later: JBIG-KIT 1.6, through libtiff, and type definitions from Blender "
        f"4.2.3's headers.{linux} The licences' texts are in this file.",
        "For at least three years from the day this renderer version was published, anyone may ask for the complete "
        "corresponding source code of pyluxcore as built: LuxCoreRender at tag wheels-v2.10.1, and the libraries of "
        "LuxCoreDeps v1.0.0 with their build recipes. Write to suhaybapps@gmail.com and name the renderer version. The "
        "source is sent as a download link, at no charge."]
    out = ["", RULE, "Source code offer", RULE]
    for paragraph in paragraphs:
        out += [""] + textwrap.wrap(paragraph, WIDTH, break_long_words=False, break_on_hyphens=False)
    return out + ["", "The same sources are public at their upstream homes:",
                  "- https://github.com/LuxCoreRender/LuxCore/tree/wheels-v2.10.1",
                  "- https://github.com/LuxCoreRender/LuxCoreDeps/tree/v1.0.0",
                  "- each library's own release, named in its row above."]


def render(renderer: Path, platform: str, catalogue: Path) -> bytes:
    """The notices file for the tree under renderer (the folder that holds python/). BuildError names, all at once,
    every native library no catalogue row matches, every wheel with no licence file, every catalogue text missing or
    with another SHA-256, and every licence file the catalogue names that the tree lacks."""
    renderer, folder = Path(renderer), Path(catalogue).parent
    data = json.loads(Path(catalogue).read_text(encoding="utf-8"))
    site = site_packages(renderer, platform)
    site_prefix = _relative(site, renderer) + "/"
    problems: list[str] = []
    texts = _Texts(folder, data, problems)

    def need(path: Path) -> None:
        if not path.is_file():
            problems.append(f"a licence file the catalogue names is not in the tree: {_relative(path, renderer)}")

    out = ["Sunroom renderer: licence and third-party notices", f"Platform: {platform}", "",
           "This file lists what the renderer's zip holds that others made, and the licence each is under. A licence",
           "text the zip already carries is named by its path from this folder; every other text follows the",
           "section that first names it."]

    # 1. the renderer
    own = data["renderer"]
    out += _section(1, "The renderer")
    out += ["The Sunroom renderer (the sunroom_render package and its launcher) is Copyright (C) 2026 Suhayb and is",
            f"licensed under {own['licence']}, the Apache License 2.0: its text is {own['file']} in this folder."]
    need(renderer / own["file"])
    if own["parts"]:
        out += ["", "It reproduces published work of others:", ""]
        names = []
        for row in _sorted(own["parts"]):
            out += _entry(row, texts, "")
            names += texts.names(row)
        out += texts.block(names)

    # 2. Python
    out += _section(2, "Python")
    names = []
    for row in [row for row in data["python"] if row["platform"] == platform]:
        out += _entry(row, texts, "")
        if row.get("file"):
            need(renderer / row["file"])
        names += texts.names(row)
    out += texts.block(names)

    # 3. the wheels
    found, wheel_problems = wheels(renderer, platform)
    problems += wheel_problems
    out += _section(3, f"Python packages (wheels) in {site_prefix.rstrip('/')}")
    out += ["Each package's licence, as its METADATA states it, and its licence files, which the zip carries.", ""]
    for wheel in found:
        out += [f"- {wheel['name']} {wheel['version']}", f"  Licence: {wheel['licence']}"]
        out += [f"  Licence file: {path}" for path in wheel["files"]] or ["  Licence file: none"]

    # 4. native libraries
    out += _section(4, "Native libraries bundled in the wheels")
    out += ["The .dll, .so and program files the wheels carry beside their own code.", ""]
    names = []
    for path in native_libraries(renderer, platform):
        name = unhashed(path.rsplit("/", 1)[1]).lower()
        rows = [row for row in data["native"] if fnmatch.fnmatchcase(name, row["pattern"].lower())]
        if not rows:
            problems.append(f"a native library no catalogue row matches: {path}")
            continue
        row = rows[0]
        out += _entry(row, texts, site_prefix, head=path)
        if row.get("file"):
            need(site / row["file"])
        names += texts.names(row)
    out += texts.block(names)

    # 5. libraries compiled into pyluxcore
    out += _section(5, "Libraries compiled into pyluxcore")
    out += textwrap.wrap(data["linkedSource"], WIDTH, break_long_words=False, break_on_hyphens=False) + [""]
    names = []
    for row in _sorted([row for row in data["linked"] if platform in row["platforms"]]):
        out += _entry(row, texts, "")
        names += texts.names(row)
    out += texts.block(names)
    out += _source_offer(platform)

    # 6. NVRTC, the terms last
    nvrtc = data["nvrtc"]
    out += _section(6, "NVIDIA CUDA runtime compiler (NVRTC)")
    nvrtc_wheel = [wheel for wheel in found if re.sub(r"[-_.]+", "-", wheel["name"]).lower() == "nvidia-cuda-nvrtc-cu12"]
    version = nvrtc_wheel[0]["version"] if nvrtc_wheel else None
    if version is None:
        problems.append("no nvidia-cuda-nvrtc-cu12 wheel in site-packages")
    need(site / nvrtc["licence"])
    terms = b""
    try:
        terms = (folder / nvrtc["terms"]).read_bytes()
    except OSError:
        problems.append(f"the Terms for NVRTC are missing: {nvrtc['terms']}")
    if terms and hashlib.sha256(terms).hexdigest() != nvrtc["termsSha256"]:
        problems.append(f"the Terms for NVRTC differ from the approved text (SHA-256 in the catalogue): "
                        f"{nvrtc['terms']}")
    out += [f"NVIDIA's CUDA runtime compiler (NVRTC) {version} (the wheel nvidia-cuda-nvrtc-cu12) is distributed here",
            "unmodified, under the NVIDIA CUDA Toolkit End User License Agreement, whose text is",
            f"{site_prefix}{nvrtc['licence']} in this zip.",
            "It is not under the Apache License 2.0. It is in this zip only for this renderer's use: LuxCore compiles",
            "its GPU kernels with it.", "", ""]
    if problems:
        raise BuildError("the notices are not complete:\n" + "\n".join(f"  {line}" for line in problems))
    return ("\n".join(out)).encode("utf-8") + terms


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Prints the third-party notices of an unpacked renderer.")
    parser.add_argument("renderer", type=Path, help="the folder that holds python/")
    parser.add_argument("platform", choices=PLATFORMS)
    parser.add_argument("--catalogue", type=Path, default=CATALOGUE)
    args = parser.parse_args(argv)
    try:
        sys.stdout.buffer.write(render(args.renderer, args.platform, args.catalogue))
    except BuildError as error:
        print(f"notices: error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
