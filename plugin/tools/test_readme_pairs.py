# SPDX-License-Identifier: GPL-2.0-or-later
"""readme_pairs.py: the README's side-by-side images and times table, from a small fake comparison run."""
import hashlib
import json
import shutil
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

import compare
import readme_pairs

W, H, GAP = 96, 54, 8
CASES = ("readme-georgia-day", "readme-georgia-night")


def write_run(folder: Path, preset="high") -> Path:
    reports = {}
    for case_id in CASES:
        case = folder / case_id
        case.mkdir(parents=True)
        Image.new("RGB", (W, H), (200, 100, 50)).save(case / "yafaray.png")
        Image.new("RGB", (W, H), (255, 255, 255)).save(case / "gpu-auto.png")
        (case / "case.json").write_text(json.dumps({"id": case_id, "export_s": 2.0}), encoding="utf-8")
        (case / "yafaray.json").write_text(json.dumps(
            {"seconds": 100.0, "quality": "HIGH", "samplesPerPixel": 8, "threads": 16}), encoding="utf-8")
        reports[case_id] = {"samples": 512, "times": {"load_s": 1.0, "render_s": 6.0, "denoise_s": 0.5},
                            "deviceName": "NVIDIA GeForce RTX 3070 Ti", "wall_s": 8.0}
    reports["example7"] = {}  # not a README case
    (folder / "report.json").write_text(json.dumps({"preset": preset, "cases": reports}), encoding="utf-8")
    return folder


def run_tool(tmp_path, *more):
    return readme_pairs.main([str(tmp_path / "run"), "--out", str(tmp_path / "out"), *more])


def pixels(path):
    return np.asarray(Image.open(path).convert("RGB")).astype(int)


def test_composites_keep_the_pixels_and_darken_the_strip(tmp_path, capsys):
    write_run(tmp_path / "run")
    assert run_tool(tmp_path, "--keep", str(tmp_path / "keep")) == 0
    image = pixels(tmp_path / "out" / f"{CASES[0]}.jpg")
    assert image.shape == (H, 2 * W + GAP, 3)
    assert np.abs(image[5, W // 2] - (200, 100, 50)).max() <= 12
    assert np.abs(image[5, W + GAP + W // 2] - 255).max() <= 12
    assert np.abs(image[5, W + GAP // 2] - 0x11).max() <= 12
    # the white half's bottom-right corner, clear of the short test text's left edge: 45 % of white
    assert np.abs(image[H - 1, 2 * W + GAP - 1] - round(255 * 0.45)).max() <= 40
    assert image[H - 1, 2 * W + GAP - 1].max() < 200
    for case_id in CASES:
        for name, source in (("yafaray", "yafaray.png"), ("sunroom", "gpu-auto.png")):
            digest = [hashlib.sha256(path.read_bytes()).hexdigest() for path in
                      (tmp_path / "keep" / f"{case_id}-{name}.png", tmp_path / "run" / case_id / source)]
            assert digest[0] == digest[1]
    sheet = Image.open(tmp_path / "out" / "sheet.jpg")
    assert sheet.width == (2 * W + GAP) // 2 and sheet.height > 2 * (H // 2)
    assert capsys.readouterr().out.splitlines() == [
        f"{case_id}: yafaray 1 min 40 s · sunroom 10.0 s · 10.00x" for case_id in CASES]


def test_each_half_carries_its_own_renderers_watermark(tmp_path, monkeypatch):
    write_run(tmp_path / "run")
    drawn = []

    def spy(image, lines):
        drawn.append((image.getpixel((0, 0)), lines[0]))
        return Image.new("RGB", image.size, (255, 0, 0) if lines[0].startswith("YafaRay") else (0, 255, 0))

    monkeypatch.setattr(readme_pairs, "watermark", spy)
    assert run_tool(tmp_path) == 0
    assert drawn == [((200, 100, 50), "YafaRay · best quality"), ((255, 255, 255), "Sunroom · High")] * len(CASES)
    image = pixels(tmp_path / "out" / f"{CASES[0]}.jpg")
    assert np.abs(image[H // 2, W // 2] - (255, 0, 0)).max() <= 12
    assert np.abs(image[H // 2, W + GAP + W // 2] - (0, 255, 0)).max() <= 12


def test_times_json_has_the_totals_and_speedup(tmp_path):
    write_run(tmp_path / "run")
    assert run_tool(tmp_path) == 0
    day, night = json.loads((tmp_path / "out" / "times.json").read_text(encoding="utf-8"))
    assert day == {"id": CASES[0], "home": "georgia", "light": "day",
                   "yafaray": {"seconds": 100.0, "quality": "HIGH", "samplesPerPixel": 8, "threads": 16},
                   "sunroom": {"preset": "high", "samples": 512, "export_s": 2.0, "wall_s": 8.0, "total_s": 10.0,
                               "render_s": 6.0, "load_s": 1.0, "denoise_s": 0.5,
                               "deviceName": "NVIDIA GeForce RTX 3070 Ti"},
                   "speedup": 10.0}
    assert night["light"] == "night" and night["id"] == CASES[1]


def test_captions():
    facts = {"seconds": 14.23, "quality": "LOW", "samplesPerPixel": 0, "threads": 16}
    sunroom = {"preset": "draft", "samples": 64, "total_s": 192.4, "deviceName": "NVIDIA GeForce RTX 3070 Ti"}
    assert readme_pairs.yafaray_lines(facts, "i7") == (
        "YafaRay · low quality", "anti-aliasing off · i7, 16 threads · 14.2 s")
    assert readme_pairs.sunroom_lines(sunroom) == ("Sunroom · Draft", "64 samples/px · RTX 3070 Ti · 3 min 12 s")



@pytest.mark.parametrize("height, gap", [(54, 8), (540, 8), (720, 11), (1080, 16)])
def test_the_gap_grows_with_the_image(height, gap):
    assert readme_pairs.gap_for(height) == gap

@pytest.mark.parametrize("seconds, text", [(14.23, "14.2 s"), (192.4, "3 min 12 s"), (3900, "1 h 05 min"),
                                           (59.97, "1 min 0 s")])
def test_format_time(seconds, text):
    assert readme_pairs.format_time(seconds) == text


@pytest.mark.parametrize("broken", ["yafaray.png", "yafaray.json", "wall_s", "size"])
def test_a_broken_case_is_named_and_the_other_is_written(tmp_path, capsys, broken):
    run = write_run(tmp_path / "run")
    if broken == "wall_s":
        report = json.loads((run / "report.json").read_text(encoding="utf-8"))
        report["cases"][CASES[0]]["wall_s"] = None
        (run / "report.json").write_text(json.dumps(report), encoding="utf-8")
    elif broken == "size":
        Image.new("RGB", (W, H + 2)).save(run / CASES[0] / "yafaray.png")
    else:
        (run / CASES[0] / broken).unlink()
    assert run_tool(tmp_path, "--keep", str(tmp_path / "keep")) == 1
    assert capsys.readouterr().err.startswith(f"readme_pairs: {CASES[0]}: ")
    assert not (tmp_path / "out" / f"{CASES[0]}.jpg").exists()
    assert not list((tmp_path / "keep").glob(f"{CASES[0]}*"))
    assert (tmp_path / "out" / f"{CASES[1]}.jpg").is_file()
    assert [case["id"] for case in json.loads((tmp_path / "out" / "times.json").read_text())] == [CASES[1]]


def test_a_failed_case_leaves_no_file_of_an_earlier_run(tmp_path):
    run = write_run(tmp_path / "run")
    keep = tmp_path / "keep"
    assert run_tool(tmp_path, "--keep", str(keep)) == 0
    (run / CASES[0] / "yafaray.png").unlink()
    assert run_tool(tmp_path, "--keep", str(keep)) == 1
    assert not (tmp_path / "out" / f"{CASES[0]}.jpg").exists()
    assert sorted(path.name for path in keep.iterdir()) == [f"{CASES[1]}-sunroom.png", f"{CASES[1]}-yafaray.png"]
    assert (tmp_path / "out" / f"{CASES[1]}.jpg").is_file()
    (run / CASES[1] / "yafaray.png").unlink()
    assert run_tool(tmp_path, "--keep", str(keep)) == 1
    assert not (tmp_path / "out" / "sheet.jpg").exists()


@pytest.mark.parametrize("step", ["copy", "save"])
def test_a_case_that_cannot_be_written_is_named_and_the_other_is_written(tmp_path, capsys, monkeypatch, step):
    write_run(tmp_path / "run")
    copy, save = shutil.copyfile, Image.Image.save

    def refuse(target):
        if Path(str(target)).name.startswith(CASES[0]):
            raise PermissionError("read-only")

    if step == "copy":
        monkeypatch.setattr(shutil, "copyfile", lambda source, target: refuse(target) or copy(source, target))
    else:
        monkeypatch.setattr(Image.Image, "save", lambda image, target, *a, **k: refuse(target) or
                            save(image, target, *a, **k))
    assert run_tool(tmp_path, "--keep", str(tmp_path / "keep")) == 1
    assert capsys.readouterr().err == f"readme_pairs: {CASES[0]}: read-only\n"
    assert not (tmp_path / "out" / f"{CASES[0]}.jpg").exists()
    assert not list((tmp_path / "keep").glob(f"{CASES[0]}*"))
    assert [case["id"] for case in json.loads((tmp_path / "out" / "times.json").read_text())] == [CASES[1]]


@pytest.mark.parametrize("quality, preset, paired", [("HIGH", "high", True), ("LOW", "draft", True),
                                                     ("HIGH", "draft", False), ("LOW", "high", False)])
def test_yafaray_quality_and_the_sunroom_preset_must_pair(tmp_path, capsys, quality, preset, paired):
    run = write_run(tmp_path / "run", preset=preset)
    for case_id in CASES:
        facts = json.loads((run / case_id / "yafaray.json").read_text(encoding="utf-8"))
        (run / case_id / "yafaray.json").write_text(json.dumps({**facts, "quality": quality}), encoding="utf-8")
    assert run_tool(tmp_path) == (0 if paired else 1)
    assert (tmp_path / "out" / f"{CASES[0]}.jpg").exists() == paired
    error = capsys.readouterr().err
    assert error == "" if paired else f"{CASES[0]}: yafaray.json quality {quality} beside preset" in error


def test_a_run_without_a_preset_fails_every_case(tmp_path, capsys):
    write_run(tmp_path / "run", preset=None)
    assert run_tool(tmp_path) == 1
    assert "report.json preset" in capsys.readouterr().err
    assert not list((tmp_path / "out").glob("*.jpg"))


def test_a_windows_path_is_converted(tmp_path, monkeypatch):
    write_run(tmp_path / "run")
    asked = []
    monkeypatch.setattr(compare, "wsl_path", lambda path: asked.append(path) or tmp_path / "run")
    assert readme_pairs.main(["C:\\runs\\one", "--out", str(tmp_path / "out")]) == 0
    assert asked == ["C:\\runs\\one"]
