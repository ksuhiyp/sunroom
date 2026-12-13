# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The eye-verdict question bank (AC-41-2; Phase 2 Plan 9 spec §4.1): the format of `eye_questions.json` and its
validation. The bank holds plain questions about pictures; each names the rules of `docs/look-rules.md` (or the criteria
of `config/gate-criteria.json`) its answer serves. Validation lists every problem, one line each, naming the picture and
question: a question's wording stays plain (no rule id, none of `PLAIN_BANNED`, spec §2 anti-goals), every EYE rule is
asked or declared `notEye`, every criterion with a question is asked, and each box lies inside its image.

The answers come back as a file the page downloads (`answers-<run>.json`: `{"run", "build", "answers": {question id:
{"choice", "words", "at"}}}`), and spec §4.5's small function turns them into `verdicts.json` in today's shape
(`{id: {"answer", "words", "date"}}`): `outcome` reads one answer, `to_verdicts` decides each rule or criterion,
`import_answers` merges the verdicts into the gate folder's file (marks are never touched), `agreement` compares the
blind AI pass with his answers. CLI: `check RUN`, `import ANSWERS --gate GATE --run RUN`, `agree AI HUMAN --run RUN`.

A bank with `"mode": "settings"` (BL-135, the settings review's today-or-default pairs, `settings_review.py pairs`) is
validated by `validate_settings_bank` instead: every question a blind `pair` against `default` over the whole frame
(one box of subject `frame`, which only this mode allows), no rule or criterion behind it, so none of the eye bank's
coverage rules applies; its answers are read by `settings_review.py answers`, not by `to_verdicts`.

A bank with `"subset": true` (P2-9's small items: a few questions copied from the main bank and asked again on a later
render) is validated like the eye bank in everything but coverage: it need not ask every EYE rule or serve every
criterion, so `check` and `verdict_page.py --bank` accept it; the main bank's coverage check is not weakened. Its answers
decide only the rules its questions serve (`to_verdicts`); the bank's `run` is the folder the page is built in."""
import argparse
import json
import os
import re
import sys
from datetime import date
from pathlib import Path

import compare
import look_pages
import subject_check

REPO = Path(__file__).resolve().parents[2]
BANK = Path(__file__).with_name("eye_questions.json")
RULEBOOK = REPO / "docs" / "look-rules.md"
CRITERIA = REPO / "config" / "gate-criteria.json"
CROPS = Path(__file__).with_name("look_crops.json")

ANSWER_KINDS = ("looks", "which", "pair")
PLAIN_BANNED = ("fresnel", "albedo", "key", "roll-off", "adaptation", "luminance", "white point", "tone curve")
RULE_ID = re.compile(r"\b[A-Z]{2}\d+\b")  # "CW1:" and "TM5" count, "SH3D" and "HDR10" do not
PAIR_AGAINST = ("sunflow", "before")
SETTINGS_MODE = "settings"  # a bank of today-or-default pairs (BL-135): see `validate_settings_bank`
SUBSET_KEY = "subset"  # `"subset": true`: a few of the main bank's questions asked again; see `validate_bank`
SETTINGS_AGAINST = "default"  # the column a settings pair puts against today's render
FRAME = "frame"  # the subject of a settings pair's one box: the whole picture
SUBJECT_CHECK_KEYS = ("shareMin", "whiteAlbedoMin", "whiteChromaMax", "sunPatchFactor")
WRAP_MIN = -compare.LOOK_IMAGE_SIZE[0]  # a panorama's box may wrap round its edge by up to one image width (BL-096)
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
# A question id or a box label: both become file names (look/boxes/<id>-<label>.png).
_NAME = re.compile(r"[A-Za-z0-9_-]+")


def read_rules() -> list[look_pages.Rule]:
    return look_pages.parse_rules(RULEBOOK.read_text(encoding="utf-8"))


def read_criteria() -> dict:
    return json.loads(CRITERIA.read_text(encoding="utf-8"))


def read_crops() -> dict:
    return json.loads(CROPS.read_text(encoding="utf-8"))


def load_bank(path: Path = BANK, *, rules: list[look_pages.Rule] | None = None, criteria: dict | None = None,
              crops: dict | None = None) -> dict:
    """The bank at `path`, validated against the rulebook, the criteria and the look crops (`rules`, `criteria` and
    `crops` stand in for the repo's own, for tests). Raises ValueError listing every problem."""
    bank = json.loads(Path(path).read_text(encoding="utf-8"))
    validate_bank(bank, read_rules() if rules is None else rules, read_criteria() if criteria is None else criteria,
                  crops=read_crops() if crops is None else crops)
    return bank


def served(bank: dict) -> dict[str, list[str]]:
    """Rule or criterion id -> the ids of the questions that serve it, in bank order (a malformed picture or question
    serves nothing: `validate_bank` reports it)."""
    result: dict[str, list[str]] = {}
    for picture in bank.get("pictures") or []:
        for question in (picture.get("questions") or []) if isinstance(picture, dict) else []:
            if isinstance(question, dict) and isinstance(question.get("rules"), list):
                for rule_id in question["rules"]:
                    if isinstance(rule_id, str):
                        result.setdefault(rule_id, []).append(question.get("id"))
    return result


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_text(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _banned_in(text: str) -> list[str]:
    """What a viewer's wording must not hold: rule ids as written, and the banned words as whole words in any case,
    with an optional plural s, however spaced or hyphenated ("roll off", "White-Point", "tone  curves")."""
    found = RULE_ID.findall(text)
    plain = re.sub(r"[\s\-]+", " ", text.lower())
    for word in PLAIN_BANNED:
        if re.search(rf"\b{re.escape(word.replace('-', ' '))}s?\b", plain):
            found.append(word)
    return found


def _check_wording(where: str, text, errors: list[str]) -> None:
    if isinstance(text, str):
        for word in _banned_in(text):
            errors.append(f"{where}: wording {text!r} holds {word!r}, which a viewer should not meet")


def _shown(value):
    """A label or id as an error line names it: quoted when it is not a plain name, so a stray newline stays in line."""
    return repr(value) if isinstance(value, str) and not _NAME.fullmatch(value) else value


def _check_boxes(where: str, boxes, errors: list[str], subjects=subject_check.KINDS) -> None:
    if not isinstance(boxes, list) or not boxes:
        errors.append(f"{where}: boxes must be a non-empty list")
        return
    width, height = compare.LOOK_IMAGE_SIZE
    labels = set()
    for index, entry in enumerate(boxes):
        name = f"{where}: box {_shown(entry.get('label', index)) if isinstance(entry, dict) else index}"
        if not isinstance(entry, dict):
            errors.append(f"{name} must be an object")
            continue
        label = entry.get("label")
        if not _is_text(label):
            errors.append(f"{name} has no label")
        elif not _NAME.fullmatch(label):
            errors.append(f"{name} has the label {label!r}: letters, digits, - and _ only (it becomes a file name)")
        elif label in labels:
            errors.append(f"{name} has a duplicate label (each box of a question needs its own)")
        else:
            labels.add(label)
        if entry.get("subject") not in subjects:
            errors.append(f"{name} has an unknown subject {entry.get('subject')!r}")
        if "throughGlass" in entry:
            if not isinstance(entry["throughGlass"], bool):
                errors.append(f"{name}: throughGlass must be true or false, not {entry['throughGlass']!r}")
            elif entry.get("subject") not in subject_check.GLASS_KINDS:
                errors.append(f"{name}: throughGlass is only for {', '.join(subject_check.GLASS_KINDS)}")
        seen = entry.get("seen")
        if seen is not None and not (isinstance(seen, str) and _DATE.fullmatch(seen) and _valid_date(seen)):
            errors.append(f"{name}: seen must be null or YYYY-MM-DD, not {seen!r}")
        rect = entry.get("box")
        if not (isinstance(rect, list) and len(rect) == 4 and all(_is_number(value) for value in rect)):
            errors.append(f"{name}: box must be four numbers [x0, y0, x1, y1], not {rect!r}")
            continue
        x0, y0, x1, y1 = rect
        if not (WRAP_MIN <= x0 < x1 <= width and 0 <= y0 < y1 <= height):
            errors.append(f"{name}: box {rect} is empty or outside the {width} x {height} image")


def _valid_date(text: str) -> bool:
    try:
        date.fromisoformat(text)
    except ValueError:
        return False
    return True


def _check_example(where: str, example, known_ids: set[str], crops: dict | None, errors: list[str]) -> None:
    crop_id = example.get("crop") if isinstance(example, dict) else None
    rule_id = example.get("rule") if isinstance(example, dict) else None
    if not (_is_text(crop_id) and isinstance(rule_id, str) and rule_id in known_ids):
        errors.append(f"{where}: example must be {{\"crop\": a crop id, \"rule\": a rule id}}, not {example!r}")
        return
    if crops is None:
        return
    crop = next((entry for entry in crops.get("crops", []) if entry.get("id") == example["crop"]), None)
    if crop is None:
        errors.append(f"{where}: example crop {example['crop']!r} is not in the look crops")
        return
    verdicts = {lesson.get("verdict") for lesson in crop.get("teach", []) if lesson.get("rule") == example["rule"]}
    if not {"pass", "fail"} <= verdicts:
        errors.append(f"{where}: example crop {example['crop']!r} teaches no pass and fail for {example['rule']}")


def _check_question(picture_id: str, question, known_ids: set[str], crops: dict | None, seen_ids: set,
                    errors: list[str]) -> None:
    if not isinstance(question, dict):
        errors.append(f"{picture_id}: a question must be an object")
        return
    question_id = question.get("id")
    where = f"{picture_id}/{_shown(question_id)}"
    if not _is_text(question_id):
        errors.append(f"{picture_id}: a question has no id")
    elif not _NAME.fullmatch(question_id):
        errors.append(f"{where}: id {question_id!r} has other characters than letters, digits, - and _ "
                      f"(it becomes a file name)")
    elif question_id in seen_ids:
        errors.append(f"{where}: duplicate question id")
    else:
        seen_ids.add(question_id)
    kind = question.get("kind")
    if kind not in ANSWER_KINDS:
        errors.append(f"{where}: kind must be one of {', '.join(ANSWER_KINDS)}, not {kind!r}")
    if not _is_text(question.get("text")):
        errors.append(f"{where}: text is empty")
    choices = question.get("choices")
    for text in [question.get("text"), *(choices if isinstance(choices, list) else [])]:
        _check_wording(where, text, errors)
    rules = question.get("rules")
    if not (isinstance(rules, list) and rules):
        errors.append(f"{where}: rules must name at least one rule or criterion")
    else:
        for rule_id in rules:
            if not isinstance(rule_id, str) or rule_id not in known_ids:
                errors.append(f"{where}: unknown rule or criterion {rule_id!r}")
    _check_boxes(where, question.get("boxes"), errors)
    expected = question.get("expected")
    if kind == "which":
        if not (isinstance(choices, list) and len(choices) >= 2 and all(_is_text(choice) for choice in choices)):
            errors.append(f"{where}: a 'which' question needs choices, at least two")
        elif "expected" not in question or expected not in choices:
            errors.append(f"{where}: a 'which' question needs an expected answer among its choices, not {expected!r}")
    else:
        for name in ("choices", "expected"):
            if name in question and kind in ANSWER_KINDS:
                errors.append(f"{where}: {name} belongs to 'which' questions only")
    if kind == "pair":
        if question.get("against") not in PAIR_AGAINST:
            errors.append(f"{where}: a 'pair' question needs against: {' or '.join(PAIR_AGAINST)}, not "
                          f"{question.get('against')!r}")
    elif "against" in question and kind in ANSWER_KINDS:
        errors.append(f"{where}: against belongs to 'pair' questions only")
    if "beside" in question:
        beside = question["beside"]
        if not (isinstance(beside, dict) and _is_text(beside.get("case")) and _is_text(beside.get("title"))):
            errors.append(f"{where}: beside needs a case and a title")
        else:
            _check_wording(f"{where}: beside title", beside["title"], errors)
            _check_boxes(f"{where}: beside", beside.get("boxes"), errors)
    if "columns" in question:
        columns = question["columns"]
        if not isinstance(columns, list):
            errors.append(f"{where}: columns must be a list")
        else:
            for column in columns:
                if not isinstance(column, str) or column not in look_pages.COLUMNS:
                    errors.append(f"{where}: unknown column {column!r}")
    if "example" in question:
        _check_example(where, question["example"], known_ids, crops, errors)


def _check_settings_question(picture_id: str, question, seen_ids: set, errors: list[str]) -> None:
    """One question of a settings bank: a blind pair against `default` over one `frame` box, nothing else."""
    if not isinstance(question, dict):
        errors.append(f"{picture_id}: a question must be an object")
        return
    question_id = question.get("id")
    where = f"{picture_id}/{_shown(question_id)}"
    if not _is_text(question_id):
        errors.append(f"{picture_id}: a question has no id")
    elif not _NAME.fullmatch(question_id):
        errors.append(f"{where}: id {question_id!r} has other characters than letters, digits, - and _ "
                      f"(it becomes a file name)")
    elif question_id in seen_ids:
        errors.append(f"{where}: duplicate question id")
    else:
        seen_ids.add(question_id)
    if question.get("kind") != "pair":
        errors.append(f"{where}: a settings question must be a 'pair', not {question.get('kind')!r}")
    if question.get("against") != SETTINGS_AGAINST:
        errors.append(f"{where}: a settings pair is against: {SETTINGS_AGAINST}, not {question.get('against')!r}")
    if not _is_text(question.get("text")):
        errors.append(f"{where}: text is empty")
    _check_wording(where, question.get("text"), errors)
    for name in ("rules", "choices", "expected", "beside", "columns", "example"):
        if name in question:
            errors.append(f"{where}: {name} does not belong to a settings pair (no rule stands behind it)")
    _check_boxes(where, question.get("boxes"), errors, (FRAME,))


def validate_settings_bank(bank: dict) -> None:
    """Raises ValueError listing every problem of a `"mode": "settings"` bank, one line each: it needs a `run`, pictures
    with a case, a plain title and questions, and each question is a `pair` against `default` with one box of subject
    `frame` inside the image, a plain text, an id of its own and nothing that serves a rule (`rules`, `choices`,
    `expected`, `beside`, `columns`, `example`). There is no `subjectCheck` and no rule or criterion coverage."""
    errors: list[str] = []
    if not _is_text(bank.get("run")):
        errors.append("bank: run is empty")
    pictures = bank.get("pictures")
    if not (isinstance(pictures, list) and pictures):
        errors.append("bank: pictures must be a non-empty list")
        pictures = []
    picture_ids, question_ids = set(), set()
    for picture in pictures:
        picture_id = picture.get("id") if isinstance(picture, dict) else None
        if not isinstance(picture, dict) or not _is_text(picture_id):
            errors.append("bank: a picture has no id")
            continue
        if picture_id in picture_ids:
            errors.append(f"{picture_id}: duplicate picture id")
        picture_ids.add(picture_id)
        for name in ("case", "title"):
            if not _is_text(picture.get(name)):
                errors.append(f"{picture_id}: {name} is empty")
        _check_wording(f"{picture_id}: title", picture.get("title"), errors)
        asked = picture.get("questions")
        if not (isinstance(asked, list) and asked):
            errors.append(f"{picture_id}: questions must be a non-empty list")
            continue
        for question in asked:
            _check_settings_question(picture_id, question, question_ids, errors)
    if errors:
        raise ValueError("\n".join(errors))


def validate_bank(bank: dict, rules: list[look_pages.Rule], criteria: dict, *, crops: dict | None = None) -> None:
    """Raises ValueError listing every problem of `bank`, one line each (`picture/question: ...`). `crops`, the look
    crops, when given, also checks each `example` against them. A bank with `"mode": "settings"` is validated by
    `validate_settings_bank` alone (no rule coverage, no subject check). A bank with `"subset": true` (a few questions
    asked again, e.g. P2-9's small items) is checked like any other bank in everything but coverage: its questions, boxes,
    wording and `notEye` entries must be right, but it need not ask every EYE rule or serve every criterion that has a
    question; `subset` must be `true` or left out."""
    if not isinstance(bank, dict):
        raise ValueError(f"bank: must be a JSON object, not {type(bank).__name__}")
    if bank.get("mode") == SETTINGS_MODE:
        return validate_settings_bank(bank)
    errors: list[str] = []
    rule_ids = {rule.id for rule in rules}
    asked_criteria = {}  # criterion id -> True when it has a question to ask
    for criterion in criteria.get("criteria", []):
        if isinstance(criterion, dict) and _is_text(criterion.get("id")):
            asked_criteria[criterion["id"]] = bool(criterion.get("question"))
        else:
            errors.append(f"criteria: a criterion has no id: {criterion!r}")
    known = rule_ids | set(asked_criteria)
    if not _is_text(bank.get("run")):
        errors.append("bank: run is empty")
    settings = bank.get("subjectCheck")
    if not isinstance(settings, dict) or not all(_is_number(settings.get(key)) for key in SUBJECT_CHECK_KEYS):
        errors.append(f"bank: subjectCheck needs numbers for {', '.join(SUBJECT_CHECK_KEYS)}")
    not_eye = bank.get("notEye")
    if not_eye is None:
        not_eye = []
    elif not isinstance(not_eye, list):
        errors.append("notEye: must be a list (or null)")
        not_eye = []
    not_eye_ids = set()
    for entry in not_eye:
        rule_id = entry.get("rule") if isinstance(entry, dict) else None
        if not isinstance(rule_id, str) or rule_id not in rule_ids:
            errors.append(f"notEye: {rule_id!r} is not a rule of the rulebook")
            continue
        not_eye_ids.add(rule_id)
        if not _is_text(entry.get("why")):
            errors.append(f"notEye: {rule_id} needs a reason (why)")
    pictures = bank.get("pictures")
    if not (isinstance(pictures, list) and pictures):
        errors.append("bank: pictures must be a non-empty list")
        pictures = []
    picture_ids, question_ids = set(), set()
    for picture in pictures:
        picture_id = picture.get("id") if isinstance(picture, dict) else None
        if not isinstance(picture, dict) or not _is_text(picture_id):
            errors.append("bank: a picture has no id")
            continue
        if picture_id in picture_ids:
            errors.append(f"{picture_id}: duplicate picture id")
        picture_ids.add(picture_id)
        for name in ("case", "title"):
            if not _is_text(picture.get(name)):
                errors.append(f"{picture_id}: {name} is empty")
        _check_wording(f"{picture_id}: title", picture.get("title"), errors)
        asked = picture.get("questions")
        if not (isinstance(asked, list) and asked):
            errors.append(f"{picture_id}: questions must be a non-empty list")
            continue
        for question in asked:
            _check_question(picture_id, question, known, crops, question_ids, errors)
    subset = bank.get(SUBSET_KEY)
    if SUBSET_KEY in bank and subset is not True:
        errors.append(f"bank: {SUBSET_KEY} must be true (or left out), not {subset!r}")
    if subset is not True:  # a subset bank asks a few questions again: the coverage of the whole bank is not its job
        asked_for = served(bank)
        for rule in rules:
            if rule.eye and rule.id not in asked_for and rule.id not in not_eye_ids:
                errors.append(f"rule {rule.id} ({rule.title}) is neither asked nor in notEye")
        for criterion_id, has_question in asked_criteria.items():
            if has_question and criterion_id not in asked_for:
                errors.append(f"criterion {criterion_id} has a question to ask but no question serves it")
    if errors:
        raise ValueError("\n".join(errors))


# --- answers to rule verdicts (spec §4.5) ---

CANT_SEE, NOT_SURE = "cant-see", "not-sure"
PAIR_SIDES = ("left", "right")
PAIR_LOSER = {"sunflow": "SunFlow", "before": "the earlier GPU render"}
UNDECIDED = ("cant-see", "unsure", "open")  # outcomes that decide nothing: a rule with one stays open
KEY_FILE = Path("look") / "verdicts-key.json"


def _questions(bank: dict) -> dict[str, tuple[dict, dict]]:
    """Question id -> (its picture, the question), in bank order."""
    return {question["id"]: (picture, question) for picture in bank.get("pictures") or []
            for question in picture.get("questions") or []}


def outcome(question: dict, answer: dict | None, key: dict) -> str:
    """`ok`, `off`, `cant-see`, `unsure` or `open` (no answer). What he said about not seeing or not being sure comes
    first; then `looks` is right or off, `which` is right when it is the expected choice and off for any other of its
    choices, and `pair` is right when the side he picked is the GPU's in `key` (`{question id: {"gpu": side}}`): a pair
    with no key entry is `unsure`, the GPU's side being unknown. A choice the question does not offer is `unsure`."""
    choice = (answer or {}).get("choice")
    if not choice:
        return "open"
    if choice == CANT_SEE:
        return "cant-see"
    if choice == NOT_SURE:
        return "unsure"
    kind = question["kind"]
    if kind == "looks":
        return {"right": "ok", "off": "off"}.get(choice, "unsure")
    if kind == "which":
        if choice == question.get("expected"):
            return "ok"
        return "off" if choice in (question.get("choices") or []) else "unsure"
    gpu = (key.get(question["id"]) or {}).get("gpu")
    if gpu not in PAIR_SIDES or choice not in PAIR_SIDES:
        return "unsure"
    return "ok" if choice == gpu else "off"


def _detail(question: dict, answer: dict | None, result: str, key: dict) -> str:
    """What a verdict's words say about one answer: his words, or what the choice meant."""
    choice = (answer or {}).get("choice")
    words = str((answer or {}).get("words") or "").strip()
    if result == "off":
        if question["kind"] == "which":
            text = f"said {choice}, expected {question['expected']}"
        elif question["kind"] == "pair":
            text = f"picked {PAIR_LOSER[question['against']]}"
        else:
            return words or "looks off"
    elif result == "cant-see":
        text = "can't see that thing"
    elif result == "unsure":
        gpu = (key.get(question["id"]) or {}).get("gpu")
        no_key = question["kind"] == "pair" and choice in PAIR_SIDES and gpu not in PAIR_SIDES
        text = "no pair key, so the sides are unknown" if no_key else "not sure"
    elif question["kind"] == "pair" and result == "ok":
        text = "picked the GPU render"
    else:
        text = "not answered"
    return f"{text}; {words}" if words else text


def to_verdicts(bank: dict, answers: dict, key: dict, today: str) -> dict:
    """`{id: {"answer", "words", "date"}}` for every rule and criterion id the bank serves, and a `not-eye` entry
    (`{"answer", "words": why, "agreed": date or null}`) for each `notEye` rule no question serves. `answers` is the
    answers file's own mapping, question id -> `{"choice", "words", "at"}`; a question with no answer is `open`.
    A rule's deciding questions are its non-pair questions, or, when it has none, its pair questions. It `fail`s when
    any is off, else is `cant-tell` when any is `cant-see`, `unsure` or `open`, else `pass`; words name each question
    that decided it (picture title, question text, what he said), joined by ` | `. A rule with deciding non-pair
    questions that is also served by pair questions adds, whatever its answer, one `evidence: <picture title>, <question
    text>: picked the GPU render` (or `picked SunFlow`, `picked the earlier GPU render`, `not sure`, ...) for each pair
    he answered (spec §4.4: the pair is evidence on the gate page and decides nothing there); an unanswered pair adds
    nothing."""
    index = _questions(bank)
    verdicts = {}
    for entry in bank.get("notEye") or []:
        verdicts[entry["rule"]] = {"answer": "not-eye", "words": entry["why"], "agreed": entry.get("agreed")}
    for rule_id, question_ids in served(bank).items():
        asked = [index[question_id] for question_id in question_ids if question_id in index]
        deciding = [(picture, question) for picture, question in asked if question["kind"] != "pair"] \
            or [(picture, question) for picture, question in asked if question["kind"] == "pair"]
        results = [(picture, question, outcome(question, answers.get(question["id"]), key))
                   for picture, question in deciding]
        evidence = [(picture, question, outcome(question, answers.get(question["id"]), key))
                    for picture, question in asked if question["kind"] == "pair" and (picture, question) not in deciding]

        def said(wanted) -> str:
            parts = [f"{picture['title']}, {question['text']}: "
                     f"{_detail(question, answers.get(question['id']), result, key)}"
                     for picture, question, result in results if result in wanted]
            parts += [f"evidence: {picture['title']}, {question['text']}: "
                      f"{_detail(question, answers.get(question['id']), result, key)}"
                      for picture, question, result in evidence if result != "open"]
            return " | ".join(parts)

        if any(result == "off" for _, _, result in results):
            verdicts[rule_id] = {"answer": "fail", "words": said(("off",)), "date": today}
        elif any(result in UNDECIDED for _, _, result in results):
            verdicts[rule_id] = {"answer": "cant-tell", "words": said(UNDECIDED), "date": today}
        else:
            verdicts[rule_id] = {"answer": "pass", "words": said(()), "date": today}
    return verdicts


# --- the import into verdicts.json ---

def read_answers(path: Path, run: str | None = None) -> dict:
    """The answers file, checked for its shape: `{"run": text, "answers": {question id: {"choice": text, "words": text
    (optional), ...}}}`. Raises ValueError (one line) when it is not one, naming the answers that are not, and, when
    `run` is given, when the file is for another run."""
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ValueError(f"answers file {path}: {error}") from error
    if not (isinstance(data, dict) and isinstance(data.get("run"), str) and isinstance(data.get("answers"), dict)):
        raise ValueError(f"answers file {path} is not {{\"run\": ..., \"answers\": {{question id: answer}}}}")
    bad = [question_id for question_id, given in data["answers"].items()
           if not (isinstance(given, dict) and isinstance(given.get("choice"), str)
                   and isinstance(given.get("words", ""), str))]
    if bad:
        raise ValueError(f"answers file {path}: the answers of {', '.join(bad)} need a text choice (and, if any, text "
                         f"words)")
    if run is not None and data["run"] != run:
        raise ValueError(f"answers file {path.name} is for run {data['run']}, not {run}")
    return data


def _entry_day(entry, fallback: str) -> str:
    stamp = entry.get("date") if isinstance(entry, dict) else None
    return stamp if isinstance(stamp, str) and _DATE.fullmatch(stamp) else fallback


def _back_up(path: Path, existing: dict, replaced: set[str], today: str) -> None:
    """Before the first write of a day, copies `verdicts.json` to `verdicts-<yyyymmdd>.json`, the day of the newest
    verdict about to be replaced (an undated one counts as the file's modified day), unless that file exists. Verdicts
    written today by an earlier import are not backed up again, and a mark written today does not hide older
    verdicts."""
    touched = [existing[key] for key in existing if key in replaced]
    if not touched:
        return
    modified = date.fromtimestamp(path.stat().st_mtime).isoformat()
    newest = max(_entry_day(entry, modified) for entry in touched)
    backup = path.with_name(f"verdicts-{newest.replace('-', '')}.json")
    if newest < today and not backup.exists():
        backup.write_bytes(path.read_bytes())


def import_answers(answers_path: Path, gate: Path, bank: dict, key: dict, today: str, *,
                   run: str | None = None) -> dict:
    """Merges the verdicts of an answers file into `<gate>/verdicts.json` (made when missing): only the ids
    `to_verdicts` returns are replaced, every other entry (the marks) stays as it is, and the file's first write of a
    day backs the old one up (`_back_up`). Answers for questions the bank does not hold are ignored. `run`, when given,
    must be the answers' own run, and the gate folder must exist, else ValueError and nothing is written. Returns
    `{"written": n, "unknown": [ids the bank does not hold], "cantSee": [ids of questions he could not see: a page bug
    to fix before the re-ask]}`. When the file leaves any of the bank's questions unanswered, one line on stderr says
    how many ("N of M questions unanswered; their rules become can't-tell"); the import still goes ahead."""
    data = read_answers(answers_path, run)
    if not Path(gate).is_dir():
        raise ValueError(f"gate folder {gate} does not exist")
    index = _questions(bank)
    known = {question_id: given for question_id, given in data["answers"].items() if question_id in index}
    unknown = [question_id for question_id in data["answers"] if question_id not in index]
    verdicts = to_verdicts(bank, known, key, today)
    cant_see = [question_id for question_id, (_, asked) in index.items()
                if outcome(asked, known.get(question_id), key) == "cant-see"]
    open_count = sum(outcome(asked, known.get(question_id), key) == "open" for question_id, (_, asked) in index.items())
    if open_count:  # still imported: a rule with an unanswered question is can't-tell, which he may not have meant
        print(f"eye_questions: {open_count} of {len(index)} questions unanswered; their rules become can't-tell",
              file=sys.stderr)
    path = Path(gate) / "verdicts.json"
    existing = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    if not isinstance(existing, dict):
        raise ValueError(f"{path} is not a JSON object")
    if existing:
        _back_up(path, existing, set(verdicts), today)
    temporary = path.with_name("verdicts.json.new")
    temporary.write_text(json.dumps({**existing, **verdicts}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(temporary, path)
    return {"written": len(verdicts), "unknown": unknown, "cantSee": cant_see}


# --- the blind AI pass against Suhayb ---

def agreement(bank: dict, ai: dict, human: dict, key: dict) -> dict:
    """How far the blind AI pass agrees with Suhayb. `ai` and `human` are answers mappings (question id -> answer).
    Two answers agree when their `outcome` is equal; a question either left `cant-see`, `unsure` or open is counted in
    neither `agree` nor `of` (the AI's `cant-see` and `unsure` are listed in `aiNotSure`). A question's subject is its
    first box's. `disagree` lists each counted question the two answered differently, with both outcomes."""
    by_subject: dict[str, dict] = {}
    by_kind: dict[str, dict] = {}
    ai_not_sure, disagree = [], []
    for question_id, (_, asked) in _questions(bank).items():
        theirs = outcome(asked, ai.get(question_id), key)
        his = outcome(asked, human.get(question_id), key)
        if theirs in ("cant-see", "unsure"):
            ai_not_sure.append(question_id)
        if theirs in UNDECIDED or his in UNDECIDED:
            continue
        agreed = theirs == his
        for tally, name in ((by_subject, asked["boxes"][0]["subject"]), (by_kind, asked["kind"])):
            counts = tally.setdefault(name, {"agree": 0, "of": 0})
            counts["of"] += 1
            counts["agree"] += agreed
        if not agreed:
            disagree.append({"question": question_id, "ai": theirs, "human": his})
    return {"bySubject": by_subject, "byKind": by_kind, "aiNotSure": ai_not_sure, "disagree": disagree}


# --- the command line ---

def _folder_of(text: str) -> Path:
    return compare.wsl_path(text) if ":" in text else Path(text)


def _read_key(run: Path) -> dict:
    """`<run>/look/verdicts-key.json`, or {} (with a note on stderr) when the page has not written one."""
    path = run / KEY_FILE
    if not path.is_file():
        print(f"eye_questions: no {KEY_FILE.as_posix()} in {run}: pair answers will count as not sure", file=sys.stderr)
        return {}
    try:
        key = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ValueError(f"{KEY_FILE.as_posix()} in {run}: {error}") from error
    if not (isinstance(key, dict) and all(isinstance(entry, dict) for entry in key.values())):
        raise ValueError(f"{KEY_FILE.as_posix()} in {run} is not {{question id: {{\"gpu\": \"left\" or \"right\"}}}}")
    return key


def _check(run: Path, bank_path: Path) -> int:
    report = {"errors": [], "failed": [], "toLook": []}
    if not run.is_dir():
        report["errors"].append(f"run folder {run} does not exist")
    else:
        try:
            bank = load_bank(bank_path)
        except ValueError as error:
            report["errors"] = str(error).splitlines()
        else:
            try:
                if bank.get("mode") != SETTINGS_MODE:  # a settings bank's boxes are whole frames: nothing to measure
                    report.update(subject_check.check_bank(bank, run))
            except FileNotFoundError as error:
                report["errors"].append(f"a case of the run has no layers to measure: {error.filename or error}")
            except ValueError as error:
                report["errors"].append(str(error))
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 1 if report["errors"] or report["failed"] or report["toLook"] else 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="validate the bank and check each box's subject on the run's renders")
    check.add_argument("run", help="the comparison run folder (WSL or Windows path)")
    importing = commands.add_parser("import", help="merge a downloaded answers file into the gate's verdicts.json")
    importing.add_argument("answers", help="answers-<run>.json (WSL or Windows path)")
    importing.add_argument("--gate", required=True, help="the gate folder (WSL or Windows path)")
    importing.add_argument("--run", required=True, help="the comparison run folder the answers must be for")
    agree = commands.add_parser("agree", help="how far the blind AI answers agree with his")
    agree.add_argument("ai", help="the AI's answers file")
    agree.add_argument("human", help="his answers file")
    agree.add_argument("--run", required=True, help="the comparison run folder (its pair key is read)")
    for command in (check, importing, agree):
        command.add_argument("--bank", default=str(BANK), help="the question bank (default: eye_questions.json)")
    args = parser.parse_args(argv)
    bank_path = _folder_of(args.bank)
    run = _folder_of(args.run)
    if args.command == "check":
        return _check(run, bank_path)
    try:
        bank = load_bank(bank_path)
        key = _read_key(run)
        if args.command == "import":
            result = import_answers(_folder_of(args.answers), _folder_of(args.gate), bank, key,
                                    date.today().isoformat(), run=run.name)
        else:
            result = agreement(bank, read_answers(_folder_of(args.ai), run.name)["answers"],
                               read_answers(_folder_of(args.human), run.name)["answers"], key)
    except ValueError as error:
        print(f"eye_questions: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
