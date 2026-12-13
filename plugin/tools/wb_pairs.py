# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Blind today-or-new pairs of the white point (Phase 2 Plan 9, BL-158; plan 2026-12-08 Task 8).

    wb_pairs.py build --today RUN --new RUN --cases A,B,... --out FOLDER [--seed N] [--text QUESTION]
    wb_pairs.py answers FILE --out FOLDER

`build` copies each case's `gpu/final.png` of the two comparison runs into FOLDER (the new run's as `<case>/gpu/`, today's
as `<case>/default/`), writes a settings-mode bank (`eye_questions.validate_settings_bank`: one blind pair per case, the
whole frame, no rule and no side named) as `FOLDER/bank.json` and builds the page with `verdict_page.py`:
`FOLDER/look/verdicts.html`, the key (which side is the new render) in `FOLDER/look/verdicts-key.json`. The page
downloads `answers-<FOLDER name>.json`. `answers` reads that file through the key into `FOLDER/picks.json`, one pick per
case: `new`, `today`, `same` or `none` (can't see, not sure). `--text` is the question the page asks (default `TEXT`):
it says what to look at, never which side is which."""
import argparse
import json
import shutil
import sys
from pathlib import Path

from PIL import Image

import compare
import eye_questions

TITLE = "Two versions of one room"  # neither the setting nor the renderer is named
TEXT = "Which picture looks more natural?"
PICKS = "picks.json"


class PairsError(Exception):
    pass


def build(today: Path, new: Path, cases: list[str], out: Path, seed: int | None = None, text: str = TEXT) -> Path:
    """Writes the pairs and the page into `out` (module docstring), asking `text`; returns the bank's path. PairsError,
    with nothing written, when `out` exists, a case is missing from a run or the bank does not validate."""
    today, new, out = Path(today), Path(new), Path(out)
    if out.exists():
        raise PairsError(f"{out} exists: choose another folder")
    sources = {}
    for case in cases:
        pair = (new / case / "gpu" / "final.png", today / case / "gpu" / "final.png")
        missing = [str(path) for path in pair if not path.is_file()]
        if missing:
            raise PairsError(f"{case}: no render {', '.join(missing)}")
        sources[case] = pair
    pictures = []
    for index, case in enumerate(cases, 1):
        with Image.open(sources[case][0]) as image:
            width, height = image.size
        pictures.append({"id": f"pair-{index:02d}", "case": case, "title": TITLE, "questions": [
            {"id": case, "kind": "pair", "against": eye_questions.SETTINGS_AGAINST, "text": text,
             "boxes": [{"label": "A", "box": [0, 0, width, height], "subject": eye_questions.FRAME}]}]})
    bank = {"run": out.name, "mode": eye_questions.SETTINGS_MODE, "pictures": pictures}
    try:
        eye_questions.validate_settings_bank(bank)
    except ValueError as error:
        raise PairsError(f"the bank does not validate:\n{error}") from error
    try:
        for case, (new_png, today_png) in sources.items():
            for name, source in (("gpu", new_png), (eye_questions.SETTINGS_AGAINST, today_png)):
                target = out / case / name / "final.png"
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)
        (out / "bank.json").write_text(json.dumps(bank, indent=2) + "\n", encoding="utf-8")
    except OSError as error:
        shutil.rmtree(out, ignore_errors=True)
        raise PairsError(f"{out}: {error}; the folder was taken away again") from error
    import verdict_page  # here: its imports (numpy, the look pages) are the page's alone
    argv = [str(out), "--bank", str(out / "bank.json")] + ([] if seed is None else ["--seed", str(seed)])
    if verdict_page.main(argv) != 0:
        raise PairsError(f"verdict_page.py could not build {out / 'look' / 'verdicts.html'}")
    return out / "bank.json"


def _pick(choice: str, new_side: str) -> str:
    if choice in eye_questions.PAIR_SIDES:
        return "new" if choice == new_side else "today"
    if choice == "same":
        return "same"
    if choice in (eye_questions.CANT_SEE, eye_questions.NOT_SURE):
        return "none"
    raise PairsError(f"the answer {choice!r} is none a pair offers")


def answers(answers_file: Path, out: Path) -> dict[str, str]:
    """The picks of the downloaded answers, {case: new | today | same | none}, also written to `out/picks.json`. A page
    id the key does not know is a PairsError: nothing is guessed."""
    out = Path(out)
    try:
        data = eye_questions.read_answers(answers_file, out.name)
        key = json.loads((out / "look" / "verdicts-key.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise PairsError(str(error)) from error
    picks = {}
    for page_id, answer in data["answers"].items():
        entry = key.get(page_id)
        if not isinstance(entry, dict) or entry.get("gpu") not in eye_questions.PAIR_SIDES:
            raise PairsError(f"{page_id}: not a pair of {out.name}'s key")
        picks[entry["question"]] = _pick(answer["choice"], entry["gpu"])
    (out / PICKS).write_text(json.dumps(picks, indent=2) + "\n", encoding="utf-8")
    return picks


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    made = commands.add_parser("build")
    made.add_argument("--today", required=True)
    made.add_argument("--new", required=True)
    made.add_argument("--cases", required=True)
    made.add_argument("--out", required=True)
    made.add_argument("--seed", type=int)
    made.add_argument("--text", default=TEXT)
    read = commands.add_parser("answers")
    read.add_argument("file")
    read.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "build":
            bank = build(compare.local_path(args.today), compare.local_path(args.new), args.cases.split(","),
                         compare.local_path(args.out), args.seed, args.text)
            print(json.dumps({"bank": str(bank), "page": compare.windows_path(bank.parent / "look" / "verdicts.html")}))
        else:
            print(json.dumps(answers(compare.local_path(args.file), compare.local_path(args.out))))
    except PairsError as error:
        print(f"wb_pairs: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
