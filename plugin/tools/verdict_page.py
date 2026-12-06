# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The eye-verdict page (AC-41-2; Phase 2 Plan 9 spec §4.2): `<run>/look/verdicts.html`, one whole picture of the run at a
time with its questions in plain words, built from the question bank (`eye_questions.json`) and the run's images. It opens
offline from a Windows path in Edge or Chrome: relative links only, the page's state (`verdict_page.js`) and its view
script inline, every answer kept in the browser's localStorage and downloaded as `answers-<run>.json` (**Save answers**).

Written into `out` (`<run>/look/`):

- `verdicts.html`, with its data in `<script type="application/json" id="verdict-data">` (every `<` as `\\u003c`). The
  data holds what the page shows and nothing that decides an answer: no rule, no expected answer, no `seen`, no pair key;
  each question has a `sig` (`question_sig`) that keeps an answer from carrying over to a question that changed;
- `img/v-<picture>-<column>.png`: the picture's whole frames at 1x, GPU new, SunFlow, YafaRay, GPU before and the extra
  `columns` its questions list; a `beside` case's frames are `img/v-<case>-<column>.png`. A column the case lacks has no
  file: the page shows "not available: <reason>" in its place (`unavailable` in the result lists them);
- `img/pair-<question>-<label>-left.png` and `-right.png` (2x), with `-left-zoom.png` and `-right-zoom.png` (4x): a blind
  pair's two crops of a box, GPU new and the column the question is `against`, the GPU on the side `verdicts-key.json`
  says. A pair is blind: while its question is active the page shows only these, not the frame, its boxes, a caption, a
  swap key or a `beside`, and the page data holds no box crop of a pair question; `img/example-<question>-good.png` and
  `-bad.png`: a question's example pair, the pass and fail of its `example` crop's teach images (2x);
- `boxes/<question>-<label>.png`: each box's crop of GPU new at 4x (the zoom a click opens), `boxes/<question>-beside-
  <label>.png` for a `beside` box (the names `subject_check.check_bank` lists in `toLook`; also written for a pair's
  LOOKED boxes, for Claude's look, and never shown; a pair's MEASURED box needs no look and gets none). A box with x0 < 0 wraps round a panorama's edges as `look_pages.crop` does
  (BL-096): the page draws it as two rectangles and its zoom is the wrapped crop;
- `verdicts-key.json`: `{question id: {"gpu": "left" | "right"}}` for each pair question, one bit of SHA-256 of
  "<seed>:<question id>": what `eye_questions` reads to judge a pair answer;
- `verdicts-blind.json`: the blind AI pass's input (Task 9): per picture its title and, per question, its id, kind, text,
  box labels and `choices` (a `which` question's); an ordinary question also lists its picture's whole frames (`frames`,
  keyed `frame-1`, `frame-2`, ... in the page's order, never by column) and its box crops (`crops`), a pair question
  only `images` (left, right and their zooms), so the pair's input names neither a column nor a crop. Never an expected
  answer, a rule, `seen`, the pair key, a `sig` or a verdict.

A bank with `"mode": "settings"` (BL-135: `settings_review.py pairs`' today-or-default pairs, Phase 2 Plan 9 part 3) makes
a page of the same kind with these differences. Each picture is one blind pair of whole frames: both sides are copies of
the case folder's `gpu/final.png` (today's) and `default/final.png`, as rendered and never re-toned, at 1x with no zoom
copy; there is no whole-frame strip, swap button, box crop or `final.npz` read (the presence check is `final.png`'s), and
no subject check. The page data carries `pairSame: true`, which makes the page offer "They look the same" beside Left and
Right. A question's id and a picture's id in the page are opaque (`settings_page_id`: 12 hex digits of SHA-256 of
`<seed>:page:<id>`, `pair-<n>` for a picture), so the page names no family or case, and `verdicts-key.json` maps them:
`{page id: {"gpu": side, "question": the bank's id}}` (the GPU side is today's).

The `build` id is the first 12 hex digits of SHA-256 of the bank's file bytes (`bank_file`; without it the bank's JSON) plus
the run folder's name, so an answers file says which bank and run it answers. Usage:
`verdict_page.py RUN [--bank PATH] [--previous PREV [--previous-renderer V]] [--crops PATH] [--seed N]`; exit 1 when the bank
is invalid, a case is missing or the subject check fails a box; the boxes only Claude can check (`toLook`) are warnings."""
import argparse
import hashlib
import html
import json
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import quote

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compare  # noqa: E402
import eye_questions  # noqa: E402
import look_pages  # noqa: E402
import subject_check  # noqa: E402

STATE_SCRIPT = Path(__file__).with_name("verdict_page.js")
BASE_COLUMNS = ("new", "sunflow", "yafaray", "before")  # every picture's swap keys; a question may list more
NAMES = {"new": "GPU new", "sunflow": "SunFlow", "yafaray": "YafaRay", "before": "GPU before", "noglow": "Glow off",
         "unbalanced": "Light's own colour", "today": "GPU today", "other": "Other look"}  # buttons and captions alike
KEYS = {"new": "G", "sunflow": "S", "yafaray": "Y", "before": "B", "noglow": "O", "unbalanced": "D", "today": "T",
        "other": "C"}
BOX_SCALE, PAIR_SCALE, EXAMPLE_SCALE = 4, 2, 2
DEFAULT_SEED = 1205
EXAMPLE_LABELS = {"pass": ("good", "looks right"), "fail": ("bad", "looks wrong")}


def build_id(source: bytes, run_name: str) -> str:
    return hashlib.sha256(source + run_name.encode("utf-8")).hexdigest()[:12]


def pair_key(bank: dict, seed: int) -> dict:
    """{question id: {"gpu": side}} for each pair question: one bit of SHA-256 of "<seed>:<question id>", so a question's
    side depends on the seed and its own id only, never on the other questions (adding one moves no other pair)."""
    ids = [q["id"] for picture in bank["pictures"] for q in picture["questions"] if q["kind"] == "pair"]
    return {question: {"gpu": ("left", "right")[hashlib.sha256(f"{seed}:{question}".encode("utf-8")).digest()[0] & 1]}
            for question in ids}


def settings_page_id(seed: int, question_id: str) -> str:
    """The id a settings page gives a question: 12 hex digits of SHA-256 of "<seed>:page:<question id>". The bank's own id
    names the setting and the home (`<family>--<case>`), which the page must not say; the same bank and seed give the same
    id (a rebuild keeps his answers), another seed another one (the sides moved, so an old answer must not carry over)."""
    return hashlib.sha256(f"{seed}:page:{question_id}".encode("utf-8")).hexdigest()[:12]


def question_sig(question: dict) -> str:
    """The first 12 hex digits of SHA-256 over what `question` asks: its text, kind, boxes (label, rectangle and subject),
    a `beside` picture's case and boxes, `choices`, `against` and `columns` as the bank gives them. Never the expected
    answer, the rules or the day a box was seen: the page data holds nothing that decides an answer, and a changed
    `expected` does not change what the question asks. The page keeps an answer with its question's sig and drops it
    when a rebuild's sig differs, so an answer never carries over to a question that was reworded or whose box moved."""
    def boxes(listed):
        return [{"label": entry["label"], "box": entry["box"], "subject": entry["subject"]} for entry in listed]

    asked = {"text": question["text"], "kind": question["kind"], "boxes": boxes(question["boxes"]),
             "choices": question.get("choices"), "against": question.get("against"),
             "columns": question.get("columns")}
    if "beside" in question:
        asked["beside"] = {"case": question["beside"]["case"], "boxes": boxes(question["beside"]["boxes"])}
    canonical = json.dumps(asked, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:12]


def downloads_folder(page: str) -> str:
    """Where the browser saves the answers, as the page says it: the Downloads folder of the Windows user whose profile
    holds `page`, else (a `\\\\wsl.localhost` page names no user) "your Downloads folder (%USERPROFILE%\\Downloads)"."""
    profile = re.match(r"^([A-Za-z]:\\Users\\[^\\]+)\\", page)
    return profile.group(1) + "\\Downloads" if profile else "your Downloads folder (%USERPROFILE%\\Downloads)"


def _rects(box, size: tuple[int, int], where: str) -> list[list[int]]:
    """The rectangles of `box` in image pixels, two when it wraps round a panorama's edges (x0 < 0: the right edge's
    columns, then the left's); ValueError when it does not fit the image (it is not clipped)."""
    width, height = size
    x0, y0, x1, y1 = (int(value) for value in box)
    if not (-width <= x0 < x1 <= width and 0 <= y0 < y1 <= height and (x0 >= 0 or x1 > 0)):
        raise ValueError(f"{where}: box {list(box)} does not fit the {width} x {height} image")
    return [[width + x0, y0, width, y1], [0, y0, x1, y1]] if x0 < 0 else [[x0, y0, x1, y1]]


class _Builder:
    """Writes the images and builds the page data picture by picture; only one picture's cases are in memory."""

    def __init__(self, run: Path, out: Path, tunables: dict, previous: Path | None, caption: str | None, crops,
                 key: dict, notes: dict, ids: dict[str, str] | None = None):
        self.run, self.out, self.tunables, self.previous, self.caption = run, out, tunables, previous, caption
        self.crops, self.key, self.notes = crops, key, notes
        self.ids = ids or {}  # a settings page: question id -> the page's opaque id
        self.cases: dict[str, look_pages._Case] = {}
        self.written: dict[str, str] = {}
        self.fresh: set[str] = set()  # the names this build has written
        self.unavailable: list[dict] = []
        (out / "img").mkdir(parents=True, exist_ok=True)
        (out / "boxes").mkdir(parents=True, exist_ok=True)

    def case(self, case_id: str) -> look_pages._Case:
        if case_id not in self.cases:
            self.cases[case_id] = look_pages._Case(self.run, case_id, self.tunables, self.notes, self.previous,
                                                   self.caption)
        return self.cases[case_id]

    def image(self, rgb8: np.ndarray, name: str, owner: str) -> str:
        """Writes `rgb8` as `out/name` (once: a case's frame shared by a picture and a `beside` is the same file);
        ValueError when the name is already another case's."""
        if self.written.setdefault(name, owner) != owner:
            raise ValueError(f"{name} would hold the pictures of two cases ({self.written[name]} and {owner})")
        if name not in self.fresh:
            Image.fromarray(np.ascontiguousarray(rgb8)).save(self.out / name)
            self.fresh.add(name)
        return name

    def missing(self, picture_id: str, column: str, reason: str) -> dict:
        note = {"picture": picture_id, "column": column, "reason": reason}
        if note not in self.unavailable:
            self.unavailable.append(note)
        return {"na": reason}

    def caption_of(self, case: look_pages._Case, column: str) -> str:
        """The caption over `column`'s frame: its name as the swap button says it, GPU before also with its date (the
        previous run's, as its folder's name gives it) or, for a case the previous run lacks, "lamps not glowing"."""
        if column == "before" and case.before is not None:
            return f"{NAMES[column]} · " + ("lamps not glowing" if case.before_note == look_pages.BEFORE_NO_GLOW
                                            else look_pages.previous_label(self.previous))
        return NAMES[column]

    def frames(self, owner: str, case: look_pages._Case, columns: list[str], picture_id: str) -> dict:
        """The whole frames of `case` at 1x as the page needs them: its size and, per column, its caption and file or the
        reason it has none."""
        height, width = case.column("new", "auto").shape[:2]
        frames = {}
        for column in columns:
            reason = case.unavailable(column)
            if reason:
                frames[column] = {"label": self.caption_of(case, column), **self.missing(picture_id, column, reason)}
            else:
                frames[column] = {"label": self.caption_of(case, column), "src": self.image(
                    case.column(column, "auto"), f"img/v-{owner}-{column}.png", case.id)}
        return {"width": width, "height": height, "frames": frames}

    def boxes(self, case: look_pages._Case, question: str, boxes: list[dict], stem: str, where: str,
              shown_by_page: bool = True) -> list[dict]:
        """Each box's rectangles and 4x crop of GPU new. A box that does not fit its image raises ValueError. A pair's
        boxes (`shown_by_page` False) are never shown, so only a LOOKED one gets its crop (the file Claude looks at, named
        as `subject_check` lists it); a MEASURED one needs no look and gets none."""
        new = case.column("new", "auto")
        size = (new.shape[1], new.shape[0])
        shown = []
        for entry in boxes:
            rects = _rects(entry["box"], size, f"{where}/{question}: box {entry['label']}")
            if not shown_by_page and entry["subject"] in subject_check.MEASURED:
                continue
            name = self.image(look_pages.crop(new, entry["box"], BOX_SCALE),
                              f"boxes/{question}-{stem}{entry['label']}.png", case.id)
            shown.append({"label": entry["label"], "rects": rects, "zoom": name})
        return shown

    def pair(self, case: look_pages._Case, question: dict, picture_id: str) -> dict:
        """A blind pair's crops of each box: GPU new and the `against` column, the GPU on the key's side. Per box the
        picture shown (2x) and its zoom (4x) for each side, under names that say a side and nothing else."""
        against = question["against"]  # `sunflow` or `before`: a column of `case`
        reason = case.unavailable(against)
        if reason:
            return self.missing(picture_id, against, reason)
        new, other = case.column("new", "auto"), case.column(against, "auto")
        if new.shape != other.shape:
            return self.missing(picture_id, against, f"the {NAMES[against]} image is another size")
        gpu_left = self.key[question["id"]]["gpu"] == "left"
        shown = []
        for entry in question["boxes"]:
            sides = {}
            for side, source in zip(("left", "right"), (new, other) if gpu_left else (other, new)):
                stem = f"img/pair-{question['id']}-{entry['label']}-{side}"
                sides[side] = self.image(look_pages.crop(source, entry["box"], PAIR_SCALE), f"{stem}.png", case.id)
                sides[f"{side}Zoom"] = self.image(look_pages.crop(source, entry["box"], BOX_SCALE), f"{stem}-zoom.png",
                                                  case.id)
            shown.append({"label": entry["label"], **sides})
        return {"boxes": shown}

    def example(self, question: dict) -> dict:
        """The question's example pair: the first pass and the first fail teach lesson of its `example` crop and rule."""
        ask = question["example"]
        entry = next((crop for crop in (self.crops or {}).get("crops", []) if crop["id"] == ask["crop"]), None)
        if entry is None:
            raise ValueError(f"{question['id']}: example crop {ask['crop']!r} is not in the look crops")
        case, shown = self.case(entry["case"]), {}
        for verdict, (name, label) in EXAMPLE_LABELS.items():
            lesson = next((item for item in entry.get("teach", []) if item["rule"] == ask["rule"]
                           and item["verdict"] == verdict), None)
            if lesson is None:
                raise ValueError(f"{question['id']}: example crop {ask['crop']!r} teaches no {verdict} for {ask['rule']}")
            reason = case.unavailable(lesson["column"])
            shown[name] = {"label": label, **(self.missing(question["id"], lesson["column"], reason) if reason else {
                "src": self.image(look_pages.crop(case.column(lesson["column"], "auto"), entry["box"], EXAMPLE_SCALE),
                                  f"img/example-{question['id']}-{name}.png", case.id)})}
        return shown

    def question(self, picture: dict, question: dict) -> dict:
        case = self.case(picture["case"])
        shown = {"id": question["id"], "kind": question["kind"], "text": question["text"], "sig": question_sig(question)}
        if question["kind"] == "which":
            shown["choices"] = list(question["choices"])
        boxes = self.boxes(case, question["id"], question["boxes"], "", picture["id"], question["kind"] != "pair")
        if question["kind"] != "pair":  # a pair's boxes are drawn nowhere: their GPU crop would give its side away
            shown["boxes"] = boxes
        extra = [column for column in question.get("columns", []) if column not in BASE_COLUMNS]
        if extra:
            shown["columns"] = extra
        if question["kind"] == "pair":
            shown["pair"] = self.pair(case, question, picture["id"])
        if "example" in question:
            shown["example"] = self.example(question)
        if "beside" in question:
            if question["kind"] == "pair":
                raise ValueError(f"{question['id']}: a pair question cannot have a beside picture (it is judged blind)")
            beside = question["beside"]
            other = self.case(beside["case"])
            frames = self.frames(beside["case"], other, [*BASE_COLUMNS, *extra], f"{picture['id']} (beside {other.id})")
            shown["beside"] = {"title": beside["title"], **frames, "boxes": self.boxes(
                other, question["id"], beside["boxes"], "beside-", picture["id"])}
        return shown

    def settings_picture(self, picture: dict, number: int) -> dict:
        """A settings picture (module docstring): its one pair question's two renders copied byte for byte into `img/`,
        under names of the page's opaque ids (`build_verdict_page` has checked that both exist). ValueError when the two differ in
        size: a blind pair needs one."""
        folder = self.run / picture["case"]
        sources = {"gpu": folder / "gpu" / "final.png", "default": folder / "default" / "final.png"}
        with Image.open(sources["gpu"]) as today, Image.open(sources["default"]) as default:
            if today.size != default.size:
                raise ValueError(f"{folder.name}: the two renders differ in size ({today.size[0]} x {today.size[1]} and "
                                 f"{default.size[0]} x {default.size[1]}): a blind pair needs one size")
        asked = []
        for question in picture["questions"]:
            page_id = self.ids[question["id"]]
            gpu_left = self.key[question["id"]]["gpu"] == "left"
            shown = []
            for entry in question["boxes"]:
                files = {}
                for side, source in zip(("left", "right"), (sources["gpu"], sources["default"]) if gpu_left
                                        else (sources["default"], sources["gpu"])):
                    name = f"img/pair-{page_id}-{entry['label']}-{side}.png"
                    shutil.copyfile(source, self.out / name)
                    files[side] = files[f"{side}Zoom"] = name
                shown.append({"label": entry["label"], **files})
            asked.append({"id": page_id, "kind": "pair", "text": question["text"], "sig": question_sig(question),
                          "pair": {"boxes": shown}})
        return {"id": f"pair-{number}", "title": picture["title"], "questions": asked}

    def picture(self, picture: dict) -> dict:
        self.cases = {}  # the previous picture's images are not needed any more
        extras = [column for question in picture["questions"] for column in question.get("columns", [])
                  if column not in BASE_COLUMNS]
        columns = [*BASE_COLUMNS, *dict.fromkeys(extras)]
        frames = self.frames(picture["id"], self.case(picture["case"]), columns, picture["id"])
        return {"id": picture["id"], "title": picture["title"], **frames,
                "questions": [self.question(picture, question) for question in picture["questions"]]}


def _notes(run: Path) -> dict:
    """Each case's notes of `report.json` (why YafaRay has no picture), as `look_pages.build_pages` reads them."""
    report = run / "report.json"
    cases = json.loads(report.read_text(encoding="utf-8")).get("cases", {}) if report.is_file() else {}
    return {case: entry.get("notes", []) for case, entry in cases.items()}


def _settings(bank: dict) -> bool:
    return bank.get("mode") == eye_questions.SETTINGS_MODE


def _missing_renders(run: Path, bank: dict) -> str | None:
    """What the bank's pictures need of `run` and it lacks, as one sentence (None when nothing): a settings pair's two
    `final.png` (`<case>/gpu/final.png` and `<case>/default/final.png`), an eye picture's `gpu/final.npz` per case."""
    if _settings(bank):
        lacking = [f"{picture['case']}/{folder}/final.png" for picture in bank["pictures"]
                   for folder in ("gpu", "default") if not (run / picture["case"] / folder / "final.png").is_file()]
        return f"no final.png in {run}: {', '.join(lacking)}" if lacking else None
    lacking = [case for case in _bank_cases(bank) if not (run / case / "gpu" / "final.npz").is_file()]
    return f"no gpu/final.npz in {run} for the cases {', '.join(lacking)}" if lacking else None


def _bank_cases(bank: dict) -> list[str]:
    return list(dict.fromkeys(case for picture in bank["pictures"] for case in [picture["case"], *(
        question["beside"]["case"] for question in picture["questions"] if "beside" in question)]))


URL_FIELDS = ("src", "zoom", "left", "right", "leftZoom", "rightZoom")  # the data fields that hold an image path


def _urls(value):
    """`value` with each image path (the `URL_FIELDS`) percent-encoded for a `src` (spaces, non-ASCII)."""
    if isinstance(value, dict):
        return {name: quote(item) if name in URL_FIELDS and isinstance(item, str) else _urls(item)
                for name, item in value.items()}
    return [_urls(item) for item in value] if isinstance(value, list) else value


def _blind(data: dict) -> dict:
    """The blind pass's input, made from the page data: it holds no answer, rule, `seen` or key to leave out. Each
    question carries everything it may be answered from: an ordinary one its picture's whole frames (`frame-1`, `frame-2`,
    ... in the page's order, a missing column left out) and its box crops, a pair only its images, named by their side,
    so nothing the question lists can be matched with a pair's side."""
    def paths(frame):  # numbered, never named by column: a column name would let a pair's crops be matched to a frame
        return {f"frame-{number}": found["src"] for number, found in enumerate(
            (found for found in frame["frames"].values() if "src" in found), 1)}

    def crops(boxes):
        return {box["label"]: box["zoom"] for box in boxes}

    pictures = []
    for picture in data["pictures"]:
        asked = []
        for question in picture["questions"]:
            entry = {"id": question["id"], "kind": question["kind"], "text": question["text"]}
            if question["kind"] == "pair":
                pair = question["pair"].get("boxes", [])
                entry["boxes"] = [box["label"] for box in pair]
                entry["images"] = {box["label"]: {name: box[name] for name in ("left", "right", "leftZoom", "rightZoom")}
                                   for box in pair}
            else:
                entry["boxes"] = [box["label"] for box in question["boxes"]]
                entry["frames"], entry["crops"] = paths(picture), crops(question["boxes"])
            if "choices" in question:
                entry["choices"] = question["choices"]
            if "beside" in question:  # (never on a pair: `_Builder.question` refuses one)
                beside = question["beside"]
                entry["beside"] = {"title": beside["title"], "frames": paths(beside),
                                   "boxes": [box["label"] for box in beside["boxes"]], "crops": crops(beside["boxes"])}
            asked.append(entry)
        pictures.append({"id": picture["id"], "title": picture["title"], "questions": asked})
    return {"run": data["run"], "build": data["build"], "pictures": pictures}


def build_verdict_page(run: Path, bank: dict, tunables: dict, out: Path, *, previous: Path | None = None,
                       previous_renderer: str | None = None, crops: dict | None = None, seed: int = DEFAULT_SEED,
                       windows=None, bank_file: Path | None = None) -> dict:
    """The verdict page of run folder `run` for `bank` (validated by `eye_questions.load_bank`), written into `out` (the
    module docstring lists the files). `previous` is GPU before's run folder (named by its date and `previous_renderer`,
    as `look_pages` names it), `crops` the look crops an `example` names (default `look_crops.json`), `seed` the pair
    sides', `windows` the folder-to-Windows-path function (default `compare.windows_path`) and `bank_file` the bank's file,
    whose bytes make the build id. Returns {"page": the Windows path of verdicts.html, "key": the path of
    verdicts-key.json, "boxes": the box crops' folder, "build": the build id, "unavailable": [{"picture", "column",
    "reason"}] for each picture's column with no image}. ValueError for a case the run lacks or a box outside its image."""
    run, out = Path(run), Path(out)
    windows = windows or compare.windows_path
    settings = _settings(bank)
    missing = _missing_renders(run, bank)
    if missing:
        raise ValueError(missing)
    if crops is None and any("example" in q for p in bank["pictures"] for q in p["questions"]):
        crops = look_pages.load_crops(eye_questions.CROPS)
    previous = None if previous is None else Path(previous)
    caption = None if previous is None else look_pages.previous_label(previous, previous_renderer)  # never shown
    source = (Path(bank_file).read_bytes() if bank_file is not None
              else json.dumps(bank, sort_keys=True, ensure_ascii=False).encode("utf-8"))
    build = build_id(source, run.name)
    key = pair_key(bank, seed)
    ids = {question: settings_page_id(seed, question) for question in key} if settings else {}
    if len(set(ids.values())) != len(ids):
        raise ValueError("two questions of the bank would have one page id: change the seed")
    builder = _Builder(run, out, tunables, previous, caption, crops, key, _notes(run), ids)
    page = out / "verdicts.html"
    shown = windows(page)
    if settings:
        data = {"run": run.name, "build": build, "downloads": downloads_folder(shown), "buttons": {}, "pairSame": True,
                "pictures": [builder.settings_picture(picture, number)
                             for number, picture in enumerate(bank["pictures"], 1)]}
        key = {ids[question]: {**entry, "question": question} for question, entry in key.items()}
    else:
        data = {"run": run.name, "build": build, "downloads": downloads_folder(shown),
                "buttons": {column: {"key": KEYS[column], "button": text} for column, text in NAMES.items()},
                "pictures": [builder.picture(picture) for picture in bank["pictures"]]}
    key_path = out / "verdicts-key.json"
    key_path.write_text(json.dumps(key, indent=1), encoding="utf-8")
    (out / "verdicts-blind.json").write_text(json.dumps(_blind(data), indent=1, ensure_ascii=False), encoding="utf-8")
    state = STATE_SCRIPT.read_text(encoding="utf-8")
    for script in (state, VIEW):
        if "</" in script or "<!--" in script:
            raise ValueError("an inline script holds '</' or '<!--': it would end its <script> early")
    values = {"TITLE": f"{'Picture pairs' if settings else 'Eye check'}: {run.name}", "PATH": shown,
              "CSS": CSS + (SETTINGS_CSS if settings else ""), "STATE": state, "VIEW": VIEW,
              "BODYCLASS": ' class="settings"' if settings else "", "INTRO": SETTINGS_INTRO if settings else INTRO,
              "DATA": json.dumps(_urls(data), ensure_ascii=False).replace("<", "\\u003c")}
    escaped = {name: html.escape(text) if name in ("TITLE", "PATH") else text for name, text in values.items()}
    page.write_text(re.sub(r"@@(\w+)@@", lambda found: escaped[found.group(1)], PAGE), encoding="utf-8")
    return {"page": shown, "key": str(key_path), "boxes": str(out / "boxes"), "build": build,
            "unavailable": builder.unavailable}


CSS = """
:root{--bg:#262626;--fg:#e8e8e8;--muted:#a8a8a8;--line:#444;--accent:#ffd24a;--ok:#7bd88f;--warn:#ff7a7a}
*{box-sizing:border-box}[hidden]{display:none!important}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.45 Segoe UI,system-ui,sans-serif}
header{background:#1c1c1c;border-bottom:1px solid var(--line);padding:10px 16px}h1{font-size:19px;margin:0 0 4px}
.path{font-family:Consolas,monospace;font-size:13px;color:var(--muted);margin:2px 0}.warn{color:var(--warn);margin:4px 0}
.muted{color:var(--muted)}button{font:inherit;background:#3a3a3a;color:var(--fg);border:1px solid #666;border-radius:4px;
padding:6px 12px;cursor:pointer}button:hover{border-color:var(--accent)}button.on{background:var(--accent);color:#111;border-color:var(--accent)}
kbd{font:600 12px Consolas,monospace;border:1px solid #888;border-radius:3px;padding:0 4px;margin-right:4px}
main,#conditions{padding:12px 16px 40px}#conditions{max-width:640px}#conditions li{margin:6px 0}
.top{display:flex;gap:12px;align-items:center;flex-wrap:wrap}#strip{display:flex;gap:2px;flex-wrap:wrap}
.dot{border:0;background:none;padding:2px 4px;font-size:20px;color:var(--accent)}
.cols{display:flex;gap:24px;align-items:flex-start;flex-wrap:wrap;margin-top:10px}.left{flex:1 1 640px;min-width:0}
.right{flex:0 1 430px;min-width:300px}h2{font-size:18px;margin:4px 0 8px}h3{font-size:15px;margin:14px 0 6px;color:var(--accent)}
.view{position:relative;display:inline-block;max-width:100%;line-height:0;margin:0 0 8px}
.view img{display:block;max-width:100%;height:auto}.overlay{position:absolute;left:0;top:0;width:100%;height:100%}
.box{fill:transparent;pointer-events:all;cursor:zoom-in}.box.on{stroke:var(--accent);stroke-width:3;fill:rgba(255,210,74,.08)}
.box.off{stroke:rgba(255,255,255,.3);stroke-width:1.5}.tag{fill:var(--accent);font-weight:700;pointer-events:none;
paint-order:stroke;stroke:#000;stroke-width:3px}.cap{position:absolute;left:0;top:0;background:rgba(0,0,0,.72);color:#fff;
font:600 13px/1.4 Segoe UI,sans-serif;padding:3px 8px;pointer-events:none;max-width:100%}
.view .na{position:absolute;left:0;top:0;right:0;bottom:0;display:none;align-items:center;justify-content:center;
text-align:center;background:#1c1c1c;border:1px dashed #777;color:var(--muted);padding:16px;font:14px/1.4 Segoe UI,sans-serif;
pointer-events:none}.swaps{display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin:0 0 8px}
.q{border:1px solid var(--line);border-left:4px solid #888;border-radius:4px;padding:8px 10px;margin:0 0 10px}
.q.open{border-left-color:var(--warn)}.q.done{border-left-color:var(--ok)}.q.cur{background:#303030;outline:1px solid var(--accent)}
.qtext{margin:0 0 8px;font-weight:600}.answers{display:flex;flex-wrap:wrap;gap:6px}
.how{width:100%;margin-top:8px;font:inherit;padding:5px 8px;background:#1c1c1c;color:var(--fg);border:1px solid #666;border-radius:4px}
.pairrow,.examples{display:flex;gap:8px;margin:0 0 8px}.pairrow figure,.examples figure{margin:0;flex:1 1 0;min-width:0}
.pairrow,.examples{flex-wrap:wrap}.compare h3{margin:0 0 6px}.pairrow figure img,.examples img{display:block;max-width:100%;
height:auto;cursor:zoom-in;image-rendering:pixelated}figcaption{font-size:13px;color:var(--muted);padding:2px 0}
.miss{border:1px dashed #777;color:var(--muted);padding:12px;font-size:13px;margin:0 0 8px}
#zoom{position:fixed;left:0;top:0;right:0;bottom:0;background:rgba(0,0,0,.9);z-index:20;display:flex;flex-direction:column;
align-items:center;justify-content:center;cursor:zoom-out;padding:12px}
#zoom img{max-width:96vw;max-height:88vh;image-rendering:pixelated}
"""

SETTINGS_CSS = """
.settings .cols{display:block}.settings .left,.settings .right{flex:none;width:100%;min-width:0}
.settings .pairrow figure{flex:1 1 45%}.settings .pairrow img{image-rendering:auto}
"""

INTRO = """<p>One picture at a time: look at the boxed areas and answer each question. There are no wrong answers; if you
cannot see the thing asked about, say so.</p>"""
SETTINGS_INTRO = """<p>Two pictures at a time, side by side, of one room. Look at each as a whole and say which looks
more like a real room, or that they look the same. There are no wrong answers; if you cannot tell, say so. Click a
picture to see it larger.</p>"""

PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>@@TITLE@@</title><style>@@CSS@@</style></head>
<body@@BODYCLASS@@><header><h1>@@TITLE@@</h1><p class="path">@@PATH@@</p><p id="notice" class="warn" hidden></p></header>
<section id="conditions"><h2>Before you start</h2>
<p>Check these four things, so the pictures look on your screen as they are meant to.</p>
<ol><li><b>Night light is off.</b> In Windows: Settings, System, Display, Night light.</li>
<li><b>HDR is off.</b> In Windows: Settings, System, Display, HDR.</li>
<li><b>The monitor is in sRGB mode</b> (its own menu).</li>
<li><b>The browser is at 100 %.</b> Press Ctrl and 0 together.</li></ol>
@@INTRO@@<button id="ready" class="on" type="button">Ready</button></section>
<main id="round" hidden>
<div class="top"><div id="strip"></div><b id="count"></b><button id="save" type="button">Save answers</button></div>
<p id="savenote" class="muted"></p>
<div class="cols"><div class="left"><h2 id="title"></h2><div id="viewer"></div><div id="swaps" class="swaps"></div>
<div id="beside"></div></div>
<div class="right"><div id="questions"></div><p id="summary"></p>
<div class="swaps"><button id="prev" type="button">&larr; Previous picture</button>
<button id="next" type="button">Next picture &rarr;</button></div>
<p class="muted">The left and right arrows also move between pictures.</p></div></div></main>
<div id="zoom" hidden><div id="zoomcap" class="muted"></div><img id="zoomimg" alt=""></div>
<script type="application/json" id="verdict-data">@@DATA@@</script>
<script>@@STATE@@</script>
<script>@@VIEW@@</script>
</body></html>"""

VIEW = r"""(function () {
  "use strict";
  var data = JSON.parse(document.getElementById("verdict-data").textContent);
  var storage = null;
  try { storage = window.localStorage; } catch (error) { storage = null; }
  var state = VerdictState.create(data, storage);
  var BASE = ["new", "sunflow", "yafaray", "before"];
  var READY = "sunroom-ready:" + data.run;
  var ready = false;
  try { ready = window.sessionStorage.getItem(READY) === "1"; } catch (error) { ready = false; }
  var shown = "new", active = 0, current = -1, views = [], focusHow = false, zoomOpen = false;

  function $(id) { return document.getElementById(id); }
  function make(maker, tag, attrs, kids) {
    var node = maker(tag);
    Object.keys(attrs || {}).forEach(function (name) {
      if (name === "text") { node.textContent = attrs[name]; } else { node.setAttribute(name, attrs[name]); }
    });
    (kids || []).forEach(function (kid) { if (kid) { node.appendChild(kid); } });
    return node;
  }
  function el(tag, attrs, kids) { return make(function (t) { return document.createElement(t); }, tag, attrs, kids); }
  function svg(tag, attrs, kids) {
    return make(function (t) { return document.createElementNS("http://www.w3.org/2000/svg", t); }, tag, attrs, kids);
  }
  function clear(node) { while (node.firstChild) { node.removeChild(node.firstChild); } }
  function say(text) { return el("p", { "class": "muted", text: text }); }

  function firstOpen(pic, from) {
    var given = state.answers(), n = pic.questions.length;
    for (var step = 0; step < n; step += 1) {
      var i = (from + step) % n;
      if (!given[pic.questions[i].id]) { return i; }
    }
    return -1;
  }

  function zoom(src, caption) {
    $("zoomimg").setAttribute("src", src);
    $("zoomcap").textContent = caption;
    $("zoom").hidden = false;
    zoomOpen = true;
  }
  function unzoom() { $("zoom").hidden = true; zoomOpen = false; }

  function notice() {
    var lines = [];
    if (state.dropped) {
      lines.push(state.dropped + (state.dropped === 1 ? " earlier answer no longer matches a question and was dropped."
        : " earlier answers no longer match a question and were dropped."));
    }
    if (storage === null || state.saveFailed) {
      lines.push("Your answers are not being kept in this browser. Use Save answers often.");
    }
    $("notice").textContent = lines.join(" ");
    $("notice").hidden = lines.length === 0;
  }

  // One whole frame with its boxes drawn over it in image pixels (so they scale with the picture). Pressing a column's
  // letter shows that column in place; one the case lacks shows why in place of the picture, never a blank or the old one.
  function makeView(frame, boxes) {
    var img = el("img", { alt: "" }), cap = el("div", { "class": "cap" }), na = el("div", { "class": "na" });
    var overlay = svg("svg", { "class": "overlay", viewBox: "0 0 " + frame.width + " " + frame.height });
    var size = frame.width / 42;
    boxes.forEach(function (box) {
      box.rects.forEach(function (r, i) {
        var rect = svg("rect", { x: r[0], y: r[1], width: r[2] - r[0], height: r[3] - r[1],
          "class": "box " + (box.on ? "on" : "off") });
        rect.addEventListener("click", box.pick);
        overlay.appendChild(rect);
        if (box.on && i === 0) {
          overlay.appendChild(svg("text", { x: r[0] + size * 0.3, y: r[1] + size * 1.1, "font-size": size,
            "class": "tag", text: box.label }));
        }
      });
    });
    var view = { node: el("div", { "class": "view" }, [img, overlay, cap, na]) };
    view.show = function (column) {
      var found = frame.frames[column] || { label: column, na: "no such picture" };
      cap.textContent = found.label;
      if (found.src) {
        img.setAttribute("src", found.src);
        img.style.visibility = "visible";
        na.style.display = "none";
      } else {
        img.setAttribute("src", frame.frames["new"].src);
        img.style.visibility = "hidden";
        na.textContent = "not available: " + found.na;
        na.style.display = "flex";
      }
    };
    views.push(view);
    return view;
  }

  function boxList(q, qi) {
    return (q.boxes || []).map(function (box) {
      return { label: box.label, rects: box.rects, on: qi === active, pick: function () {
        if (qi !== active) { active = qi; render(); }
        zoom(box.zoom, "Box " + box.label + ", enlarged");
      } };
    });
  }

  function swaps(q) {
    var row = $("swaps");
    clear(row);
    if (q.kind === "pair") {
      if (!data.pairSame) { row.appendChild(say("The other renders are hidden while you judge a blind pair.")); }
      return;
    }
    BASE.concat(q.columns || []).forEach(function (column) {
      var info = data.buttons[column];
      var button = el("button", { type: "button", "class": column === shown ? "on" : "" },
        [el("kbd", { text: info.key }), document.createTextNode(info.button)]);
      button.addEventListener("click", function () { swap(column); });
      row.appendChild(button);
    });
    row.appendChild(say("Press the letter, or click the button."));
  }

  function swap(column) {
    var q = data.pictures[state.picture()].questions[active];
    if (q.kind === "pair" || (BASE.indexOf(column) < 0 && (q.columns || []).indexOf(column) < 0)) { return; }
    shown = column;
    views.forEach(function (view) { view.show(shown); });
    swaps(q);
  }

  function figure(src, label, big) {
    var img = el("img", { src: src, alt: label });
    img.addEventListener("click", function (event) { event.stopPropagation(); zoom(big || src, label); });
    return el("figure", {}, [img, el("figcaption", { text: label })]);
  }
  function miss(reason) { return el("div", { "class": "miss", text: "not available: " + reason }); }

  // A pair is judged blind: while its question is active the pictures below are all he sees (no frame, box, caption,
  // swap button or beside picture), each as large as the frame is and a click away from its own zoom.
  function compare(q) {
    if (!q.pair.boxes) { return miss(q.pair.na); }
    return el("div", { "class": "compare" }, q.pair.boxes.map(function (box) {
      return el("div", {}, [data.pairSame ? null : el("h3", { text: "Box " + box.label }), el("div", { "class": "pairrow" },
        [figure(box.left, "Left", box.leftZoom), figure(box.right, "Right", box.rightZoom)])]);
    }));
  }

  function offers(q) {
    var own = [];
    if (q.kind === "looks") {
      own = [["right", "Looks right"], ["off", "Looks off — how?"]];
    } else if (q.kind === "pair" && data.pairSame) {   // two whole renders of one room: no "that thing" to be unable to see
      return q.pair.boxes ? [["left", "Left"], ["right", "Right"], ["same", "They look the same"],
        ["not-sure", "Not sure"]] : [];
    } else if (q.kind === "pair") {
      own = q.pair.boxes ? [["left", "Left"], ["right", "Right"]] : [];
    } else {
      own = (q.choices || []).map(function (choice) { return [choice, choice.charAt(0).toUpperCase() + choice.slice(1)]; });
    }
    return own.concat([["cant-see", "I can't see that thing"], ["not-sure", "Not sure"]]);
  }

  function choose(pic, qi, value) {
    var q = pic.questions[qi], before = state.answers()[q.id];
    state.answer(q.id, value, value === "off" && before && before.choice === "off" ? before.words : "");
    active = qi;
    if (value !== "off") {
      var next = firstOpen(pic, qi + 1);
      if (next >= 0) { active = next; }
    }
    focusHow = value === "off";
    render();
  }

  function card(pic, q, qi) {
    var given = state.answers()[q.id];
    var node = el("div", { "class": "q" + (qi === active ? " cur" : "") + (given ? " done" : " open") });
    node.appendChild(el("p", { "class": "qtext", text: (qi + 1) + ". " + q.text }));
    if (q.pair) {
      node.appendChild(q.pair.boxes ? el("div", { "class": "miss",
        text: qi === active ? (data.pairSame ? "The two pictures are above." : "The two pictures are on the left.")
          : "Click to compare two pictures" }) : miss(q.pair.na));
    }
    if (q.example) {
      node.appendChild(el("div", { "class": "examples" }, ["good", "bad"].map(function (name) {
        var one = q.example[name];
        return one.src ? figure(one.src, one.label) : el("div", {}, [miss(one.na), el("figcaption", { text: one.label })]);
      })));
    }
    var row = el("div", { "class": "answers" });
    offers(q).forEach(function (offer) {
      var button = el("button", { type: "button", "class": given && given.choice === offer[0] ? "on" : "", text: offer[1] });
      button.addEventListener("click", function (event) {
        event.stopPropagation();
        // an ordinary question is answered by one click; a pair must show its two pictures first, so its first click opens it
        if (q.kind === "pair" && qi !== active) { active = qi; render(); } else { choose(pic, qi, offer[0]); }
      });
      row.appendChild(button);
    });
    node.appendChild(row);
    if (given && given.choice === "off" && q.kind === "looks") {
      var how = el("input", { type: "text", "class": "how", placeholder: "What looks off? A few words." });
      how.value = given.words;
      how.addEventListener("input", function () { state.answer(q.id, "off", how.value); chrome(); });
      node.appendChild(how);
    }
    node.addEventListener("click", function () { if (qi !== active) { active = qi; render(); } });
    return node;
  }

  function strip() {
    var row = $("strip");
    clear(row);
    data.pictures.forEach(function (pic, i) {
      var mark = i === state.picture() ? "◉" : (state.done(i) ? "●" : "○");
      var dot = el("button", { type: "button", "class": "dot", title: pic.title,
        "aria-label": "Picture " + (i + 1) + ": " + pic.title, text: mark });
      dot.addEventListener("click", function () { go(i); });
      row.appendChild(dot);
    });
    $("count").textContent = (state.picture() + 1) + " of " + data.pictures.length;
  }

  function summary() {
    var total = 0, answered = 0, given = state.answers();
    data.pictures.forEach(function (pic) {
      pic.questions.forEach(function (q) { total += 1; if (given[q.id]) { answered += 1; } });
    });
    $("summary").textContent = state.picture() === data.pictures.length - 1
      ? answered + " answered, " + (total - answered) + " open" : "";
  }

  function chrome() { notice(); strip(); summary(); }

  function render() {
    var index = state.picture(), pic = data.pictures[index];
    if (index !== current) {
      current = index;
      shown = "new";
      active = Math.max(0, firstOpen(pic, 0));
      window.scrollTo(0, 0);
    }
    var q = pic.questions[active];
    if (q.kind === "pair" || (BASE.indexOf(shown) < 0 && (q.columns || []).indexOf(shown) < 0)) { shown = "new"; }
    views = [];
    chrome();
    $("title").textContent = pic.title;
    var all = [];
    pic.questions.forEach(function (other, qi) { all = all.concat(boxList(other, qi)); });
    clear($("viewer"));
    $("viewer").appendChild(q.kind === "pair" ? compare(q) : makeView(pic, all).node);
    var beside = $("beside");
    clear(beside);
    if (q.beside && q.kind !== "pair") {
      var other = makeView(q.beside, q.beside.boxes.map(function (box) {
        return { label: box.label, rects: box.rects, on: true, pick: function () {
          zoom(box.zoom, "Box " + box.label + ", enlarged");
        } };
      }));
      beside.appendChild(el("h3", { text: q.beside.title }));
      beside.appendChild(other.node);
    }
    views.forEach(function (view) { view.show(shown); });
    swaps(q);
    var asked = $("questions");
    clear(asked);
    pic.questions.forEach(function (one, qi) { asked.appendChild(card(pic, one, qi)); });
    if (focusHow) {
      var how = document.querySelector(".q.cur .how");
      if (how) { how.focus(); }
      focusHow = false;
    }
  }

  function go(index) { state.go(index); render(); }

  $("save").addEventListener("click", function () {
    var blob = new Blob([JSON.stringify(state.payload(), null, 2)], { type: "application/json" });
    var link = el("a", { href: URL.createObjectURL(blob), download: VerdictState.fileName(data.run) });
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    setTimeout(function () { URL.revokeObjectURL(link.href); }, 1000);
  });
  $("savenote").textContent = "The file is saved in " + data.downloads + " as " + VerdictState.fileName(data.run) +
    ". When it is saved, tell Claude.";
  $("prev").addEventListener("click", function () { go(state.picture() - 1); });
  $("next").addEventListener("click", function () { go(state.picture() + 1); });
  $("zoom").addEventListener("click", unzoom);
  $("ready").addEventListener("click", function () {
    try { window.sessionStorage.setItem(READY, "1"); } catch (error) { /* he presses Ready again after a reload */ }
    start();
  });

  document.addEventListener("keydown", function (event) {
    var tag = event.target && event.target.tagName;
    if (event.ctrlKey || event.altKey || event.metaKey || tag === "INPUT" || tag === "TEXTAREA") { return; }
    if (event.key === "Escape") { unzoom(); return; }
    if (!ready || zoomOpen) { return; }
    if (event.key === "ArrowLeft") { go(state.picture() - 1); return; }
    if (event.key === "ArrowRight") { go(state.picture() + 1); return; }
    var letter = String(event.key).toUpperCase();
    Object.keys(data.buttons).forEach(function (column) {
      if (data.buttons[column].key === letter) { swap(column); }
    });
  });

  function start() {
    ready = true;
    $("conditions").hidden = true;
    $("round").hidden = false;
    render();
  }

  notice();
  if (ready) { start(); }
})();
"""


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("run", help="the comparison run folder (WSL or Windows path)")
    parser.add_argument("--bank", default=str(eye_questions.BANK), help="the question bank (default: eye_questions.json)")
    parser.add_argument("--previous", help="the run folder GPU before comes from (WSL or Windows path)")
    parser.add_argument("--previous-renderer", metavar="VERSION", help="the renderer that made the previous run, for "
                        "GPU before's caption (no run folder records it; left out when not given)")
    parser.add_argument("--crops", help="the look crops an example question names (default: look_crops.json)")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED, help="the blind pairs' sides")
    args = parser.parse_args(argv)
    run, bank_path = eye_questions._folder_of(args.run), eye_questions._folder_of(args.bank)
    previous = None if args.previous is None else eye_questions._folder_of(args.previous)
    if not run.is_dir():
        print(f"verdict_page: run folder {run} does not exist", file=sys.stderr)
        return 1
    crops = None if args.crops is None else look_pages.load_crops(eye_questions._folder_of(args.crops))
    try:
        bank = eye_questions.load_bank(bank_path, crops=crops)
    except ValueError as error:
        print(f"verdict_page: the bank {bank_path} is not valid:\n{error}", file=sys.stderr)
        return 1
    if bank["run"] != run.name:  # the answers file names the run folder, not the bank's run
        print(f"verdict_page: the bank was written for run {bank['run']}, this is {run.name}: the answers file will "
              f"carry the folder name {run.name}", file=sys.stderr)
    missing = _missing_renders(run, bank)
    if missing:
        print(f"verdict_page: {missing}", file=sys.stderr)
        return 1
    if _settings(bank):  # a whole frame's subject is the frame: there is nothing to measure or to look at
        check = {"failed": [], "toLook": []}
    else:
        try:
            check = subject_check.check_bank(bank, run)
        except (FileNotFoundError, ValueError) as error:
            print(f"verdict_page: the subject check could not read the run: {error}", file=sys.stderr)
            return 1
    for failed in check["failed"]:
        where = " (beside)" if failed["beside"] else ""
        print(f"verdict_page: box {failed['label']}{where} of {failed['question']} is not a {failed['subject']}: "
              f"{failed['share']:.0%} of it shows one{', ' + failed['reason'] if failed.get('reason') else ''}",
              file=sys.stderr)
    if check["failed"]:
        return 1
    tunables = json.loads(compare.TUNABLES.read_text(encoding="utf-8"))
    try:
        result = build_verdict_page(run, bank, tunables, run / "look", previous=previous,
                                    previous_renderer=args.previous_renderer, crops=crops, seed=args.seed,
                                    bank_file=bank_path)
    except ValueError as error:
        print(f"verdict_page: {error}", file=sys.stderr)
        return 1
    for entry in check["toLook"]:
        print(f"verdict_page: look at {run / entry['crop']} ({entry['question']}, {entry['subject']}) and record it "
              "as seen in the bank before the round", file=sys.stderr)
    print(json.dumps({**result, "toLook": check["toLook"]}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
