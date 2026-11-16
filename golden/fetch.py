#!/usr/bin/env python3
"""Download the golden scenes listed in golden/scenes.json into golden/scenes/.

Usage:
    python3 golden/fetch.py          # required scenes only
    python3 golden/fetch.py --all    # also the optional ones

Standard library only. Each file is checked against its SHA-256 from the manifest;
a file that is already present with the right hash is skipped, and a mismatch fails
the run without keeping the bad download.
"""
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
MANIFEST = HERE / "scenes.json"
DEST = HERE / "scenes"
USER_AGENT = "sh3d-gpu-golden-fetch/1.0"


def sha256_of(path):
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fetch(scene):
    target = DEST / scene["file"]
    if target.exists() and sha256_of(target) == scene["sha256"]:
        print(f"ok    {scene['id']:<16} already present")
        return True
    partial = target.with_suffix(target.suffix + ".part")
    request = urllib.request.Request(scene["url"], headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=120) as response, partial.open("wb") as out:
        while chunk := response.read(1 << 20):
            out.write(chunk)
    actual = sha256_of(partial)
    if actual != scene["sha256"]:
        partial.unlink()
        print(f"FAIL  {scene['id']:<16} sha256 {actual} != manifest {scene['sha256']}")
        return False
    partial.replace(target)
    print(f"ok    {scene['id']:<16} downloaded {scene['bytes'] / 1e6:.1f} MB")
    return True


def main():
    include_optional = "--all" in sys.argv[1:]
    scenes = json.loads(MANIFEST.read_text(encoding="utf-8"))["scenes"]
    DEST.mkdir(exist_ok=True)
    wanted = [s for s in scenes if s["required"] or include_optional]
    results = [fetch(s) for s in wanted]
    if not all(results):
        sys.exit(1)


if __name__ == "__main__":
    main()
