# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Writes the plugin's renderer pin from a zip build's manifest (UC-23; P3-5 design §5.1). Standard library only.

    render-core/.venv/bin/python render-core/tools/pin_renderer.py --manifest FILE --release-tag TAG
        [--repo ksuhiyp/sunroom] [--out plugin/renderer-pin.json]

FILE is build_zips.py's manifest; TAG is the GitHub Release that holds its zips (v<plugin version>). Each zip's
figures are copied unchanged. The out file is not written when the manifest lacks a driver floor or a platform."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SYSTEMS = ("windows", "linux")
PLATFORMS = ("windows-x64", "linux-x86_64")
DEFAULT_REPO = "ksuhiyp/sunroom"
DEFAULT_OUT = Path(__file__).resolve().parents[2] / "plugin" / "renderer-pin.json"


def pin(manifest: dict, tag: str, repo: str) -> dict:
    """The pin of manifest's zips as released at tag of the GitHub repo; ValueError names what the manifest lacks."""
    floors = manifest.get("minDriver", {})
    zips = {one["platform"]: one for one in manifest.get("zips", [])}
    missing = [f"minDriver.{system}" for system in SYSTEMS if not floors.get(system)]
    missing += [f"the {platform} zip" for platform in PLATFORMS if platform not in zips]
    if missing:
        raise ValueError(f"the manifest lacks {', '.join(missing)}")
    releases = f"https://github.com/{repo}/releases"

    def entry(one: dict) -> dict:
        return {"file": one["file"], "url": f"{releases}/download/{tag}/{one['file']}", "size": one["size"],
                "sha256": one["sha256"], "unpackedSize": one["unpackedSize"], "files": one["files"],
                "executables": one["executables"]}

    return {"pin": 1, "renderer": manifest["renderer"], "minDriver": {system: floors[system] for system in SYSTEMS},
            "release": f"{releases}/tag/{tag}", "zips": {platform: entry(zips[platform]) for platform in PLATFORMS}}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Writes the plugin's renderer pin from a zip manifest.")
    parser.add_argument("--manifest", type=Path, required=True, help="build_zips.py's manifest")
    parser.add_argument("--release-tag", required=True, help="the release that holds the zips, e.g. v0.8.0")
    parser.add_argument("--repo", default=DEFAULT_REPO, help=f"the GitHub repository, default {DEFAULT_REPO}")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="default plugin/renderer-pin.json")
    args = parser.parse_args(argv)
    try:
        made = pin(json.loads(args.manifest.read_text(encoding="utf-8")), args.release_tag, args.repo)
    except (OSError, ValueError) as error:
        print(f"pin_renderer: {error}", file=sys.stderr)
        return 1
    args.out.write_text(json.dumps(made, indent=2) + "\n", encoding="utf-8")
    print(args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
