# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The eye-verdict question bank (AC-41-2; Phase 2 Plan 9 spec §4.1): the format of `eye_questions.json` and its
validation. The bank holds plain questions about pictures; each names the rules of `docs/look-rules.md` (or the criteria
of `config/gate-criteria.json`) its answer serves. Validation lists every problem, one line each, naming the picture and
question: a question's wording stays plain (no rule id, none of `PLAIN_BANNED`, spec §2 anti-goals), every EYE rule is
asked or declared `notEye`, every criterion with a question is asked, and each box lies inside its image."""
import json
import re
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
SUBJECT_CHECK_KEYS = ("shareMin", "whiteAlbedoMin", "whiteChromaMax", "sunPatchFactor")
WRAP_MIN = -compare.LOOK_IMAGE_SIZE[0]  # a panorama's box may wrap round its edge by up to one image width (BL-096)
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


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


def _check_boxes(where: str, boxes, errors: list[str]) -> None:
    if not isinstance(boxes, list) or not boxes:
        errors.append(f"{where}: boxes must be a non-empty list")
        return
    width, height = compare.LOOK_IMAGE_SIZE
    for index, entry in enumerate(boxes):
        name = f"{where}: box {entry.get('label', index) if isinstance(entry, dict) else index}"
        if not isinstance(entry, dict):
            errors.append(f"{name} must be an object")
            continue
        if not _is_text(entry.get("label")):
            errors.append(f"{name} has no label")
        if entry.get("subject") not in subject_check.KINDS:
            errors.append(f"{name} has an unknown subject {entry.get('subject')!r}")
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
    where = f"{picture_id}/{question_id}"
    if not _is_text(question_id):
        errors.append(f"{picture_id}: a question has no id")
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


def validate_bank(bank: dict, rules: list[look_pages.Rule], criteria: dict, *, crops: dict | None = None) -> None:
    """Raises ValueError listing every problem of `bank`, one line each (`picture/question: ...`). `crops`, the look
    crops, when given, also checks each `example` against them."""
    if not isinstance(bank, dict):
        raise ValueError(f"bank: must be a JSON object, not {type(bank).__name__}")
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
    asked_for = served(bank)
    for rule in rules:
        if rule.eye and rule.id not in asked_for and rule.id not in not_eye_ids:
            errors.append(f"rule {rule.id} ({rule.title}) is neither asked nor in notEye")
    for criterion_id, has_question in asked_criteria.items():
        if has_question and criterion_id not in asked_for:
            errors.append(f"criterion {criterion_id} has a question to ask but no question serves it")
    if errors:
        raise ValueError("\n".join(errors))
