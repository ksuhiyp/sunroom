# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""tools/pin_renderer.py (UC-23; P3-5 design §5.1): the plugin's renderer pin takes each zip's figures from the build
manifest unchanged, adds the release's URLs, and refuses a manifest that lacks a driver floor or a platform."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import pin_renderer  # noqa: E402

FIGURES = ["file", "size", "sha256", "unpackedSize", "files", "executables"]


def made_manifest() -> dict:
    """The 0.14.0 manifest's shape, with made-up figures."""
    def one(platform, size, **more):
        return {"platform": platform, "file": f"sunroom-renderer-0.14.0-{platform}.zip", "size": size,
                "sha256": str(size % 10) * 64, "unpackedSize": size * 2, "files": size // 100, "python": "3.13.17",
                **more}
    return {"manifest": 1, "renderer": "0.14.0", "luxcore": "2.10.1", "commit": "0" * 40,
            "minDriver": {"windows": "570.65", "linux": "570.26", "verified": False, "sources": ["a note"]},
            "zips": [one("windows-x64", 1001, executables=[]),
                     one("linux-x86_64", 2002, glibc="2.28",
                         executables=["renderer/python/bin/python3", "renderer/sunroom-render"])]}


def test_UC_23_the_pin_copies_the_manifest_figures_and_builds_the_release_urls():
    manifest = made_manifest()
    pin = pin_renderer.pin(manifest, "v0.8.0", "ksuhiyp/sunroom")
    assert list(pin) == ["pin", "renderer", "minDriver", "release", "zips"]
    assert (pin["pin"], pin["renderer"]) == (1, "0.14.0")
    assert pin["minDriver"] == {"windows": "570.65", "linux": "570.26"}
    assert pin["release"] == "https://github.com/ksuhiyp/sunroom/releases/tag/v0.8.0"
    assert list(pin["zips"]) == ["windows-x64", "linux-x86_64"]
    for source in manifest["zips"]:
        one = pin["zips"][source["platform"]]
        assert list(one) == ["file", "url", "size", "sha256", "unpackedSize", "files", "executables"]
        assert {key: one[key] for key in FIGURES} == {key: source[key] for key in FIGURES}
        assert one["url"] == f"https://github.com/ksuhiyp/sunroom/releases/download/v0.8.0/{source['file']}"


@pytest.mark.parametrize("missing", ["minDriver.windows", "minDriver.linux", "windows-x64", "linux-x86_64"])
def test_UC_23_a_manifest_that_lacks_a_floor_or_a_platform_is_refused_by_name(missing):
    manifest = made_manifest()
    if missing.startswith("minDriver."):
        del manifest["minDriver"][missing.split(".")[1]]
    else:
        manifest["zips"] = [one for one in manifest["zips"] if one["platform"] != missing]
    with pytest.raises(ValueError, match=missing):
        pin_renderer.pin(manifest, "v0.8.0", "ksuhiyp/sunroom")


def test_UC_23_the_pin_file_is_written_in_order_with_a_final_newline(tmp_path):
    manifest, out = tmp_path / "manifest.json", tmp_path / "pin.json"
    manifest.write_text(json.dumps(made_manifest()))
    assert pin_renderer.main(["--manifest", str(manifest), "--release-tag", "v0.8.0", "--out", str(out)]) == 0
    text = out.read_text(encoding="utf-8")
    assert text.endswith("}\n")
    assert text == json.dumps(pin_renderer.pin(made_manifest(), "v0.8.0", "ksuhiyp/sunroom"), indent=2) + "\n"


def test_UC_23_a_refused_manifest_writes_no_pin(tmp_path, capsys):
    manifest, out = tmp_path / "manifest.json", tmp_path / "pin.json"
    manifest.write_text(json.dumps(made_manifest() | {"zips": []}))
    assert pin_renderer.main(["--manifest", str(manifest), "--release-tag", "v0.8.0", "--out", str(out)]) == 1
    assert not out.exists()
    assert "windows-x64" in capsys.readouterr().err
