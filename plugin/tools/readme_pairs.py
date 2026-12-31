# SPDX-License-Identifier: GPL-2.0-or-later
"""The README's YafaRay and Sunroom images side by side, watermarked, and their times, from a compare.py run folder.

    render-core/.venv/bin/python plugin/tools/readme_pairs.py RUN --out DIR [--keep DIR] [--cpu NAME] [--jpeg-quality N]

Takes every `readme-*` case of `RUN/report.json`, in its order. Writes per case `DIR/<id>.jpg` (YafaRay left, Sunroom
right, each with its renderer, quality, samples per pixel, device and time), then `DIR/sheet.jpg` (a contact sheet) and
`DIR/times.json`. YafaRay's time is its `seconds` (scene build, render, PNG write); Sunroom's is `export_s + wall_s`.
YafaRay at HIGH goes with the run's preset `high`, and at LOW with `draft`.
`--keep DIR` also copies both original images byte for byte. A case with something missing, or whose images cannot be
copied or saved, is named on stderr and left out, and its files of an earlier run are deleted; exit 1 then.
"""
import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from compare import local_path

GAP, GAP_COLOUR = 8, "#111111"  # the gap at 540 rows high; it grows with the image (gap_for)
STRIP_ALPHA = round(0.55 * 255)
CAPTION_COLOUR = "#222222"
QUALITIES = {"HIGH": "best quality", "LOW": "low quality"}
PRESETS = {"HIGH": "high", "LOW": "draft"}  # the Sunroom preset each YafaRay quality is put beside


class Missing(Exception):
    """What a case lacks."""


def gap_for(height: int) -> int:
    """The dark gap between the halves: `GAP` at 540 rows or fewer, growing with the image, so a Full HD pair shown
    at a page's width keeps a visible gap."""
    return max(GAP, round(GAP * height / 540))


def format_time(seconds: float) -> str:
    if round(seconds, 1) < 60:
        return f"{seconds:.1f} s"
    whole = round(seconds)
    if whole < 3600:
        return f"{whole // 60} min {whole % 60} s"
    minutes = round(seconds / 60)
    return f"{minutes // 60} h {minutes % 60:02d} min"


def yafaray_lines(facts: dict, cpu: str) -> tuple[str, str]:
    # 0 is SH3D's low-quality setting: no anti-aliasing
    samples = f"{facts['samplesPerPixel']} samples/px" if facts["samplesPerPixel"] else "anti-aliasing off"
    return (f"YafaRay · {QUALITIES[facts['quality']]}",
            f"{samples} · {cpu}, {facts['threads']} threads · {format_time(facts['seconds'])}")


def sunroom_lines(sunroom: dict) -> tuple[str, str]:
    device = sunroom["deviceName"].removeprefix("NVIDIA ").removeprefix("GeForce ")
    return (f"Sunroom · {sunroom['preset'].capitalize()}",
            f"{sunroom['samples']} samples/px · {device} · {format_time(sunroom['total_s'])}")


def watermark(image: Image.Image, lines: tuple[str, str]) -> Image.Image:
    """`image` with a see-through black strip along its bottom holding the two lines. Text too long for the image is
    cut at its edge, never drawn on the other half."""
    width, height = image.size
    sizes = (max(10, round(0.036 * height)), max(9, round(0.03 * height)))
    fonts = [ImageFont.load_default(size=size) for size in sizes]
    heights = [sum(font.getmetrics()) for font in fonts]
    padding = round(0.4 * sizes[0])
    top = height - (sum(heights) + 3 * padding)
    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    draw.rectangle((0, top, width - 1, height - 1), fill=(0, 0, 0, STRIP_ALPHA))
    y = top + padding
    for line, font, line_height in zip(lines, fonts, heights):
        draw.text((round(0.0125 * width), y), line, font=font, fill=(255, 255, 255, 255))
        y += line_height + padding
    return Image.alpha_composite(image.convert("RGBA"), overlay).convert("RGB")


def _read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise Missing(f"{path.name} ({type(error).__name__})") from None


def _fields(source: dict, names: tuple, where: str) -> dict:
    absent = [name for name in names if (source or {}).get(name) is None]
    if absent:
        raise Missing(f"{where} {', '.join(absent)}")
    return {name: source[name] for name in names}


def case_record(run: Path, case_id: str, report: dict, preset: str | None) -> dict:
    """The case's object of times.json; Missing when a fact is not there (a failed GPU render has no `wall_s`)."""
    if not preset:
        raise Missing("report.json preset")
    folder = run / case_id
    yafaray = _fields(_read_json(folder / "yafaray.json"), ("seconds", "quality", "samplesPerPixel", "threads"),
                      "yafaray.json")
    if yafaray["quality"] not in QUALITIES:
        raise Missing(f"yafaray.json quality HIGH or LOW (it is {yafaray['quality']!r})")
    if preset != PRESETS[yafaray["quality"]]:
        raise Missing(f"yafaray.json quality {yafaray['quality']} beside preset {PRESETS[yafaray['quality']]} "
                      f"(report.json preset is {preset!r})")
    export_s = _fields(_read_json(folder / "case.json"), ("export_s",), "case.json")["export_s"]
    found = _fields(report, ("samples", "wall_s", "deviceName", "times"), "report.json")
    times = _fields(found["times"], ("render_s", "load_s", "denoise_s"), "report.json times")
    total_s = round(export_s + found["wall_s"], 3)
    home, _, light = case_id.removeprefix("readme-").rpartition("-")
    return {"id": case_id, "home": home, "light": light, "yafaray": yafaray,
            "sunroom": {"preset": preset, "samples": found["samples"], "export_s": export_s, "wall_s": found["wall_s"],
                        "total_s": total_s, **times, "deviceName": found["deviceName"]},
            "speedup": round(yafaray["seconds"] / total_s, 2)}


def composite(run: Path, record: dict, cpu: str) -> Image.Image:
    halves = []
    for name, lines in (("yafaray.png", yafaray_lines(record["yafaray"], cpu)),
                        ("gpu-auto.png", sunroom_lines(record["sunroom"]))):
        try:
            with Image.open(run / record["id"] / name) as image:
                halves.append((image.convert("RGB"), lines))
        except OSError as error:
            raise Missing(f"{name} ({type(error).__name__})") from None
    (left, _), (right, _) = halves
    if left.size != right.size:
        raise Missing(f"images of one size (yafaray.png {left.size}, gpu-auto.png {right.size})")
    width, height = left.size
    gap = gap_for(height)
    out = Image.new("RGB", (2 * width + gap, height), GAP_COLOUR)
    for x, (image, lines) in zip((0, width + gap), halves):
        out.paste(watermark(image, lines), (x, 0))
    return out


def kept_copies(case_id: str, keep: Path) -> list[tuple[Path, str]]:
    """Each copy `--keep` makes of the case, with the name of the image it is a copy of."""
    return [(keep / f"{case_id}-yafaray.png", "yafaray.png"), (keep / f"{case_id}-sunroom.png", "gpu-auto.png")]


def keep_originals(run: Path, case_id: str, keep: Path) -> None:
    keep.mkdir(parents=True, exist_ok=True)
    for copy, source in kept_copies(case_id, keep):
        original = run / case_id / source
        shutil.copyfile(original, copy)
        if hashlib.sha256(copy.read_bytes()).digest() != hashlib.sha256(original.read_bytes()).digest():
            raise Missing(f"an exact copy of {source} at {copy}")


def remove_stale(paths: list[Path]) -> None:
    """Deletes what an earlier run wrote, so that a reused folder never shows it as this run's."""
    for path in paths:
        try:
            path.unlink(missing_ok=True)
        except OSError as error:
            print(f"readme_pairs: cannot delete the stale {path} ({type(error).__name__})", file=sys.stderr)


def contact_sheet(composites: list[tuple[str, Image.Image]]) -> Image.Image:
    """Each composite at half size under a bar with its case id, top to bottom."""
    rows = []
    for case_id, image in composites:
        small = image.resize((image.width // 2, image.height // 2), Image.Resampling.LANCZOS)
        size = max(10, round(0.04 * small.height))
        font = ImageFont.load_default(size=size)
        padding = round(0.4 * size)
        bar = Image.new("RGB", (small.width, sum(font.getmetrics()) + 2 * padding), CAPTION_COLOUR)
        ImageDraw.Draw(bar).text((padding, padding), case_id, font=font, fill="white")
        rows += [bar, small]
    sheet = Image.new("RGB", (max(row.width for row in rows), sum(row.height for row in rows)), CAPTION_COLOUR)
    y = 0
    for row in rows:
        sheet.paste(row, (0, y))
        y += row.height
    return sheet


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("run", help="a compare.py run folder (WSL or Windows path)")
    parser.add_argument("--out", required=True, metavar="DIR", help="for <id>.jpg, sheet.jpg and times.json")
    parser.add_argument("--keep", metavar="DIR", help="also copy each case's two original images here, unchanged")
    parser.add_argument("--cpu", default="CPU", metavar="NAME", help="YafaRay's device in the watermark (default CPU)")
    parser.add_argument("--jpeg-quality", type=int, default=90, metavar="N", help="default 90")
    args = parser.parse_args(argv)
    run, out = local_path(args.run), local_path(args.out)
    keep = local_path(args.keep) if args.keep else None
    try:
        report = _read_json(run / "report.json")
    except Missing as error:
        print(f"readme_pairs: {run}: {error}", file=sys.stderr)
        return 1
    cases = {case_id: case for case_id, case in report.get("cases", {}).items() if case_id.startswith("readme-")}
    if not cases:
        print(f"readme_pairs: {run}: no readme- case in report.json", file=sys.stderr)
        return 1
    out.mkdir(parents=True, exist_ok=True)
    records, composites, failed = [], [], False
    for case_id, case in cases.items():
        try:
            record = case_record(run, case_id, case, report.get("preset"))
            image = composite(run, record, args.cpu)
            if keep is not None:
                keep_originals(run, case_id, keep)
            image.save(out / f"{case_id}.jpg", quality=args.jpeg_quality, optimize=True)
        except (Missing, OSError) as error:
            print(f"readme_pairs: {case_id}: {error}", file=sys.stderr)
            failed = True
            copies = [] if keep is None else [copy for copy, _ in kept_copies(case_id, keep)]
            remove_stale([out / f"{case_id}.jpg", *copies])
            continue
        records.append(record)
        composites.append((case_id, image))
        print(f"{case_id}: yafaray {format_time(record['yafaray']['seconds'])} · "
              f"sunroom {format_time(record['sunroom']['total_s'])} · {record['speedup']:.2f}x")
    if composites:
        contact_sheet(composites).save(out / "sheet.jpg", quality=args.jpeg_quality, optimize=True)
    else:
        remove_stale([out / "sheet.jpg"])
    (out / "times.json").write_text(json.dumps(records, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
