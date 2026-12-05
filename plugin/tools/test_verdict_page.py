# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The eye-verdict page writer (AC-41-2; Phase 2 Plan 9 spec §4.2): one whole picture at a time, boxed questions, plain
words, answers kept in the browser. The run is test_look_pages' fixture (two cases, c2 without YafaRay) with a 64 x 32
panorama added for the wrapped box."""
import copy
import hashlib
import html
import json
import re
import shutil
import subprocess
from pathlib import Path
from urllib.parse import unquote

import numpy as np
import pytest
from PIL import Image

import compare
import eye_questions
import look_pages
import subject_check
import verdict_page
from sunroom_render import colorimetry
from sunroom_render.linear_image import LinearImage
from test_look_pages import TUNABLES, fixture_run, previous_run

SEEN = "2026-12-05"  # a looked-at box: the subject check leaves it alone
CROPS = {"crops": [{"id": "e1", "case": "c1", "box": [2, 2, 30, 20], "title": "t", "rules": ["CW7"], "teach": [
    {"rule": "CW7", "column": "new", "verdict": "pass", "caption": "a pass"},
    {"rule": "CW7", "column": "sunflow", "verdict": "fail", "caption": "a fail"}]}]}
RULEBOOK = "\n".join(f"### {rule} Title of {rule}\n- **You should see:** a.\n- **You should not see:** b.\n- **Why:** c.\n"
                     "- **Owner:** M\n- **Check:** EYE\n- **Source:** [S]" for rule in ("CW5", "CW7", "MT3", "MT8"))


def box(label, rect, subject="wall"):
    return {"label": label, "box": rect, "subject": subject, "seen": SEEN}


def make_bank():
    """Three pictures: c1 (looks, which with the glow-off key, pair against SunFlow), c2 (looks with a beside box and an
    example pair), pano (a 64 x 32 panorama, its box wrapped round the left edge)."""
    return {
        "run": "run",
        "subjectCheck": {"shareMin": 0.5, "whiteAlbedoMin": 0.6, "whiteChromaMax": 0.1, "sunPatchFactor": 4.0},
        "notEye": [],
        "pictures": [
            {"id": "c1", "case": "c1", "title": "Case one by day", "questions": [
                {"id": "c1-wall", "kind": "looks", "text": "The wall in box A: does it look right?",
                 "boxes": [box("A", [2, 2, 30, 20])], "rules": ["CW7"]},
                {"id": "c1-sun", "kind": "which", "text": "What colour is the patch in box A?",
                 "boxes": [box("A", [10, 10, 40, 30], "floor")], "rules": ["CW5"], "choices": ["white", "warm", "cool"],
                 "expected": "warm", "columns": ["noglow", "unbalanced"]},
                {"id": "c1-pair", "kind": "pair", "text": "Which looks more like a real room?", "against": "sunflow",
                 "boxes": [box("A", [0, 0, 20, 16]), box("B", [30, 20, 60, 40])], "rules": ["MT3"]}]},
            {"id": "c2", "case": "c2", "title": "Case two", "questions": [
                {"id": "c2-floor", "kind": "looks", "text": "The floor in box A: does it look right?",
                 "boxes": [box("A", [10, 10, 40, 30], "floor")], "rules": ["CW7"],
                 "example": {"crop": "e1", "rule": "CW7"},
                 "beside": {"case": "c1", "title": "The same room by day", "boxes": [box("B", [4, 4, 24, 24])]}},
                {"id": "c2-before", "kind": "pair", "text": "Which is the better floor?", "against": "before",
                 "boxes": [box("A", [10, 10, 40, 30], "floor")], "rules": ["MT8"]}]},
            {"id": "pano", "case": "pano", "title": "The panorama", "questions": [
                {"id": "pano-seam", "kind": "looks", "text": "The seam in box A: does it look right?",
                 "boxes": [box("A", [-10, 4, 20, 20])], "rules": ["MT8"]}]}]}


def make_run(tmp_path, name="run"):
    run = fixture_run(tmp_path / "base")
    if name != "run":
        shutil.move(str(run), str(tmp_path / name))
        run = tmp_path / name
    pano = run / "pano"
    (pano / "gpu").mkdir(parents=True)
    rng = np.random.default_rng(9)
    light = np.float32([1.0, 0.8, 0.6]) * 40
    radiance = (light * (0.2 + 0.6 * rng.random((32, 64, 3)))).astype(np.float32)
    LinearImage(radiance, None, None, "auto", white_point=(light / (colorimetry.REC709_Y @ light)).astype(np.float32),
                metered_luminance=7.0).save(pano / "gpu" / "final.npz")
    Image.fromarray(rng.integers(0, 255, (32, 64, 3), dtype=np.uint8)).save(pano / "sunflow.png")
    return run


def build(tmp_path, bank=None, run=None, previous=None, seed=1205, **extra):
    run = run or make_run(tmp_path)
    out = run / "look"
    result = verdict_page.build_verdict_page(run, bank or make_bank(), TUNABLES, out, previous=previous, crops=CROPS,
                                             seed=seed, windows=lambda path: "C:\\Users\\Suhayb\\AppData\\Local\\Sunroom\\" + "\\".join(path.parts[-3:]),
                                             **extra)
    return run, out, result


def page_data(out):
    text = (out / "verdicts.html").read_text(encoding="utf-8")
    block = re.search(r'<script type="application/json" id="verdict-data">(.*?)</script>', text, re.S)
    assert block and "<" not in block.group(1)  # every < written as \u003c
    return json.loads(block.group(1))


def visible_text(out):
    text = (out / "verdicts.html").read_text(encoding="utf-8")
    text = re.sub(r"<script.*?</script>|<style.*?</style>", " ", text, flags=re.S)
    return html.unescape(re.sub(r"<[^>]+>", " ", text))


def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from strings(item)


def questions(data):
    return {q["id"]: q for picture in data["pictures"] for q in picture["questions"]}


def test_AC_41_2_the_page_embeds_every_question_and_no_rule_id(tmp_path):
    _, out, result = build(tmp_path)
    data = page_data(out)
    bank = make_bank()
    ids = [q["id"] for picture in bank["pictures"] for q in picture["questions"]]
    assert list(questions(data)) == ids
    assert [picture["id"] for picture in data["pictures"]] == ["c1", "c2", "pano"]
    assert data["run"] == "run" and data["build"] == result["build"]
    text = visible_text(out)
    assert "Ready" in text and "Save answers" in text
    for night in ("Night light", "HDR", "sRGB", "100"):
        assert night in text
    banned = re.compile(r"\b[A-Z]{2}\d+\b")
    assert not banned.findall(text) and eye_questions._banned_in(text) == []
    for words in strings(data):  # the strings the view script writes into the page
        assert not banned.findall(words) and eye_questions._banned_in(words) == [], words
    # a which question carries its choices, the others none; the page never holds an answer or a rule
    assert questions(data)["c1-sun"]["choices"] == ["white", "warm", "cool"]
    assert "choices" not in questions(data)["c1-wall"] and "choices" not in questions(data)["c1-pair"]
    flat = json.dumps(data)
    for hidden in ('"expected"', '"rules"', '"seen"', '"gpu"', "CW7"):
        assert hidden not in flat, hidden


def test_AC_41_2_every_picture_has_its_columns_or_says_why(tmp_path):
    run, out, result = build(tmp_path)
    for column in ("new", "sunflow", "yafaray"):
        assert (out / "img" / f"v-c1-{column}.png").is_file()
    assert (out / "img" / "v-c2-new.png").is_file() and (out / "img" / "v-c2-sunflow.png").is_file()
    assert not (out / "img" / "v-c2-yafaray.png").exists()
    reason = "UnsatisfiedLinkError: no yafarayjni in java.library.path"
    assert {"picture": "c2", "column": "yafaray", "reason": reason} in result["unavailable"]
    assert {"picture": "c1", "column": "noglow", "reason": "no glow-off render of this case"} in result["unavailable"]
    assert {"picture": "c1", "column": "before", "reason": "no previous run was given"} in result["unavailable"]
    frames = {picture["id"]: picture["frames"] for picture in page_data(out)["pictures"]}
    assert frames["c2"]["yafaray"] == {"label": "YafaRay", "na": reason}  # no src: the page shows the reason
    assert frames["c1"]["yafaray"] == {"label": "YafaRay", "src": "img/v-c1-yafaray.png"}
    assert frames["c1"]["noglow"]["na"] == "no glow-off render of this case" and "src" not in frames["c1"]["noglow"]
    assert frames["c1"]["new"]["label"] == look_pages.LABELS["new"]
    assert frames["c1"]["unbalanced"]["src"] == "img/v-c1-unbalanced.png"  # a question lists it
    assert "unbalanced" not in frames["c2"] and "noglow" not in frames["c2"]
    sizes = {picture["id"]: (picture["width"], picture["height"]) for picture in page_data(out)["pictures"]}
    assert sizes == {"c1": (64, 48), "c2": (64, 48), "pano": (64, 32)}
    assert Image.open(out / "img" / "v-c1-new.png").size == (64, 48)  # whole frames at 1x
    # a previous run gives GPU before to the case it holds, named by its date
    _, out2, result2 = build(tmp_path / "again", previous=previous_run(tmp_path / "again")[0])
    before = {p["id"]: p["frames"] for p in page_data(out2)["pictures"]}
    assert before["c1"]["before"]["src"] == "img/v-c1-before.png" and "25 Nov" in before["c1"]["before"]["label"]
    assert {"picture": "c2", "column": "before", "reason": "new case"} in result2["unavailable"]


def test_AC_41_2_box_crops_are_written_at_four_times(tmp_path):
    run, out, result = build(tmp_path)
    for name, rect in (("c1-wall-A", (2, 2, 30, 20)), ("c1-sun-A", (10, 10, 40, 30)), ("c1-pair-B", (30, 20, 60, 40))):
        size = Image.open(out / "boxes" / f"{name}.png").size
        assert size == (4 * (rect[2] - rect[0]), 4 * (rect[3] - rect[1]))
    new = look_pages.new_image(LinearImage.load(run / "c1" / "gpu" / "final.npz"), TUNABLES)
    np.testing.assert_array_equal(np.asarray(Image.open(out / "boxes" / "c1-wall-A.png")),
                                  look_pages.crop(new, (2, 2, 30, 20), 4))
    assert result["boxes"] == str(out / "boxes")
    # a beside box is cropped from the beside case's image, under the name the subject check lists
    assert subject_check.check_bank(make_bank(), run) == {"failed": [], "toLook": []}
    beside = np.asarray(Image.open(out / "boxes" / "c2-floor-beside-B.png"))
    np.testing.assert_array_equal(beside, look_pages.crop(new, (4, 4, 24, 24), 4))
    data = questions(page_data(out))
    assert data["c2-floor"]["beside"]["boxes"] == [{"label": "B", "rects": [[4, 4, 24, 24]],
                                                    "zoom": "boxes/c2-floor-beside-B.png"}]
    assert data["c1-wall"]["boxes"] == [{"label": "A", "rects": [[2, 2, 30, 20]], "zoom": "boxes/c1-wall-A.png"}]


def test_AC_41_2_a_wrapped_box_is_cropped_across_the_edge(tmp_path):
    run, out, _ = build(tmp_path)
    pano = look_pages.new_image(LinearImage.load(run / "pano" / "gpu" / "final.npz"), TUNABLES)
    expected = look_pages.crop(pano, (-10, 4, 20, 20), 4)
    written = np.asarray(Image.open(out / "boxes" / "pano-seam-A.png"))
    assert written.shape == (4 * 16, 4 * 30, 3)  # ten columns from the right edge, twenty from the left
    np.testing.assert_array_equal(written, expected)
    np.testing.assert_array_equal(written[:, :40], np.repeat(np.repeat(pano[4:20, -10:], 4, 0), 4, 1))
    seam = questions(page_data(out))["pano-seam"]["boxes"][0]
    assert seam["rects"] == [[54, 4, 64, 20], [0, 4, 20, 20]] and seam["zoom"] == "boxes/pano-seam-A.png"
    # a box that does not fit its image is named, not clipped
    bank = make_bank()
    bank["pictures"][2]["questions"][0]["boxes"][0]["box"] = [-10, 4, 20, 40]
    with pytest.raises(ValueError, match="pano-seam.*A"):
        build(tmp_path / "bad", bank=bank)


def test_AC_41_2_the_blind_file_holds_no_answer_or_rule(tmp_path):
    run, out, _ = build(tmp_path)
    raw = (out / "verdicts-blind.json").read_text(encoding="utf-8")
    blind = json.loads(raw)
    assert blind["run"] == "run"
    bank = make_bank()
    ids = [q["id"] for picture in bank["pictures"] for q in picture["questions"]]
    asked = [q["id"] for picture in blind["pictures"] for q in picture["questions"]]
    assert asked == ids
    assert [picture["title"] for picture in blind["pictures"]] == ["Case one by day", "Case two", "The panorama"]

    def keys(value):
        if isinstance(value, dict):
            for name, item in value.items():
                yield name
                yield from keys(item)
        elif isinstance(value, list):
            for item in value:
                yield from keys(item)

    assert not {"expected", "rules", "seen", "gpu", "against", "key"} & set(keys(blind))
    assert not re.findall(r"\b[A-Z]{2}\d+\b", raw) and eye_questions._banned_in(raw) == []
    assert '"warm"' in raw and "Which looks more like a real room?" in raw  # a choice and a text are there
    first = blind["pictures"][0]
    assert first["frames"]["new"] == "img/v-c1-new.png" and "yafaray" in first["frames"]
    wall = first["questions"][0]
    assert wall == {"id": "c1-wall", "kind": "looks", "text": "The wall in box A: does it look right?",
                    "boxes": ["A"], "crops": {"A": "boxes/c1-wall-A.png"}}
    pair = first["questions"][2]
    assert sorted(pair["images"]["A"]) == ["left", "right"] and "sunflow" not in json.dumps(pair)  # neutral names
    for picture in blind["pictures"]:  # every path it gives exists
        for path in [*picture["frames"].values(), *(p for q in picture["questions"] for p in q["crops"].values()),
                     *(p for q in picture["questions"] for side in q.get("images", {}).values() for p in side.values())]:
            assert (out / path).is_file(), path
    assert "yafaray" not in blind["pictures"][1]["frames"]  # a missing column is left out, not given as a path
    assert blind["pictures"][1]["questions"][0]["beside"]["title"] == "The same room by day"


def key_of(out):
    return json.loads((out / "verdicts-key.json").read_text(encoding="utf-8"))


def test_AC_41_2_pair_sides_are_seeded_and_recorded(tmp_path):
    run, out, result = build(tmp_path, seed=7)
    key = key_of(out)
    assert result["key"] == str(out / "verdicts-key.json")
    assert set(key) == {"c1-pair", "c2-before"}  # the pair questions, and only them
    assert all(entry["gpu"] in ("left", "right") and set(entry) == {"gpu"} for entry in key.values())
    _, out2, _ = build(tmp_path / "same", seed=7)
    assert (out2 / "verdicts-key.json").read_bytes() == (out / "verdicts-key.json").read_bytes()
    keys = [key_of(build(tmp_path / f"s{seed}", seed=seed)[1]) for seed in range(6)]
    assert len({json.dumps(each, sort_keys=True) for each in keys}) > 1  # the sides do change with the seed
    assert all({entry["gpu"] for entry in each.values()} == {"left", "right"} for each in keys)  # two pairs: one each way
    # the left image is the GPU's crop when the key says so, and SunFlow's otherwise
    gpu = look_pages.new_image(LinearImage.load(run / "c1" / "gpu" / "final.npz"), TUNABLES)
    flow = np.asarray(Image.open(run / "c1" / "sunflow.png").convert("RGB"))
    left = np.asarray(Image.open(out / "img" / "pair-c1-pair-A-left.png"))
    right = np.asarray(Image.open(out / "img" / "pair-c1-pair-A-right.png"))
    mine, theirs = (left, right) if key["c1-pair"]["gpu"] == "left" else (right, left)
    np.testing.assert_array_equal(mine, look_pages.crop(gpu, (0, 0, 20, 16), 2))
    np.testing.assert_array_equal(theirs, look_pages.crop(flow, (0, 0, 20, 16), 2))
    shown = questions(page_data(out))["c1-pair"]["pair"]["boxes"]
    assert [entry["label"] for entry in shown] == ["A", "B"]
    assert shown[0] == {"label": "A", "left": "img/pair-c1-pair-A-left.png", "right": "img/pair-c1-pair-A-right.png"}


def test_AC_41_2_a_pair_whose_other_image_is_missing_says_why(tmp_path):
    _, out, result = build(tmp_path)  # c2-before: no previous run, so GPU before does not exist
    pair = questions(page_data(out))["c2-before"]["pair"]
    assert pair == {"na": "no previous run was given"}
    assert not list((out / "img").glob("pair-c2-before-*"))
    assert {"picture": "c2", "column": "before", "reason": "no previous run was given"} in result["unavailable"]
    bank = make_bank()  # c1 has a previous image, c2 is a new case
    bank["pictures"][0]["questions"][2]["against"] = "before"
    run, out2, _ = build(tmp_path / "with", bank=bank, previous=previous_run(tmp_path / "with")[0])
    assert questions(page_data(out2))["c2-before"]["pair"] == {"na": "new case"}
    before = look_pages.new_image(LinearImage.load(run.parent.parent / "20261125-024031" / "c1" / "gpu" / "final.npz"),
                                  TUNABLES)
    sides = {side: np.asarray(Image.open(out2 / "img" / f"pair-c1-pair-A-{side}.png")) for side in ("left", "right")}
    gpu_side = key_of(out2)["c1-pair"]["gpu"]
    other = sides["right" if gpu_side == "left" else "left"]
    np.testing.assert_array_equal(other, look_pages.crop(before, (0, 0, 20, 16), 2))


def test_AC_41_2_the_example_pair_is_two_teach_images_at_twice(tmp_path):
    run, out, _ = build(tmp_path)
    example = questions(page_data(out))["c2-floor"]["example"]
    assert example == {"good": {"label": "looks right", "src": "img/example-c2-floor-good.png"},
                       "bad": {"label": "looks wrong", "src": "img/example-c2-floor-bad.png"}}
    good = look_pages.new_image(LinearImage.load(run / "c1" / "gpu" / "final.npz"), TUNABLES)
    bad = np.asarray(Image.open(run / "c1" / "sunflow.png").convert("RGB"))
    np.testing.assert_array_equal(np.asarray(Image.open(out / "img" / "example-c2-floor-good.png")),
                                  look_pages.crop(good, (2, 2, 30, 20), 2))
    np.testing.assert_array_equal(np.asarray(Image.open(out / "img" / "example-c2-floor-bad.png")),
                                  look_pages.crop(bad, (2, 2, 30, 20), 2))
    assert "example" not in questions(page_data(out))["c1-wall"]


def test_AC_41_2_the_page_works_from_a_folder_with_spaces_and_non_ascii(tmp_path):
    run = make_run(tmp_path, "run Ω 1")
    bank = make_bank()
    bank["run"] = "run Ω 1"
    _, out, result = build(tmp_path, bank=bank, run=run)
    text = (out / "verdicts.html").read_text(encoding="utf-8")
    links = re.findall(r'(?:src|href)="([^"]*)"', text)
    data = page_data(out)
    links += [value for value in strings(data) if re.match(r"(img|boxes)/", value)]
    assert len(links) > 10
    for link in links:
        assert not re.match(r"([a-z]+:|/|[A-Za-z]:\\|\\\\)", link), link  # relative only, no server, no internet
        assert (out / unquote(link)).is_file(), link
    assert data["run"] == "run Ω 1" and "run Ω 1" in text
    assert data["downloads"] == "C:\\Users\\Suhayb\\Downloads"  # the Windows user whose folder holds the page
    assert verdict_page.downloads_folder("D:\\elsewhere\\verdicts.html") == "%USERPROFILE%\\Downloads"
    assert result["page"].endswith("verdicts.html") and result["page"].startswith("C:\\")


def test_AC_41_2_the_script_is_inline_and_the_build_id_is_the_banks(tmp_path):
    bank_file = tmp_path / "bank.json"
    bank_file.write_text(json.dumps(make_bank()), encoding="utf-8")
    run, out, result = build(tmp_path, bank_file=bank_file)
    assert result["build"] == hashlib.sha256(bank_file.read_bytes() + b"run").hexdigest()[:12]
    assert page_data(out)["build"] == result["build"]
    text = (out / "verdicts.html").read_text(encoding="utf-8")
    script = Path(verdict_page.__file__).with_name("verdict_page.js").read_text(encoding="utf-8")
    assert script in text  # inlined verbatim
    assert "<script src" not in text and "<link" not in text and not re.search(r'(?:src|href)="(?:https?:|//)', text)
    # without the file the bank's own JSON is hashed: the same bank and run give the same id, another bank another
    first = build(tmp_path / "x1")[2]["build"]
    assert re.fullmatch(r"[0-9a-f]{12}", first) and first == build(tmp_path / "x2")[2]["build"]
    changed = make_bank()
    changed["pictures"][0]["questions"][0]["text"] = "The wall in box A: is it right?"
    assert build(tmp_path / "x3", bank=changed)[2]["build"] != first
    renamed = make_run(tmp_path / "x4", "run Ω 1")  # another run folder, the same bank
    assert build(tmp_path / "x4", run=renamed)[2]["build"] != first


def test_AC_41_2_the_page_scripts_are_valid_javascript(tmp_path):
    node = shutil.which("node") or next(iter(sorted(Path.home().glob(".nvm/versions/node/*/bin/node"))[::-1]), None)
    if node is None:
        pytest.skip("node is not installed")
    _, out, _ = build(tmp_path)
    text = (out / "verdicts.html").read_text(encoding="utf-8")
    scripts = [body for kind, body in re.findall(r'<script( type="application/json"[^>]*)?>(.*?)</script>', text, re.S)
               if not kind]
    assert len(scripts) == 2  # the state, then the view that drives it
    for number, body in enumerate(scripts):
        path = tmp_path / f"script{number}.js"
        path.write_text(body, encoding="utf-8")
        done = subprocess.run([node, "--check", str(path)], capture_output=True, text=True)
        assert done.returncode == 0, done.stderr
    # the download's name is ASCII whatever the run folder is called (Review Focus 5)
    named = subprocess.run([node, "-e", "require('vm').runInThisContext(require('fs').readFileSync(process.argv[1], "
                           "'utf8')); console.log(VerdictState.fileName(process.argv[2]))", str(tmp_path / "script0.js"),
                           "run Ω 1"], capture_output=True, text=True, encoding="utf-8")
    assert named.stdout.strip() == "answers-run___1.json", named.stderr


def checked_bank(tmp_path, bank, monkeypatch):
    """A bank file `main` will accept: the fixture rulebook and criteria stand in for the repo's."""
    monkeypatch.setattr(eye_questions, "read_rules", lambda: look_pages.parse_rules(RULEBOOK))
    monkeypatch.setattr(eye_questions, "read_criteria", lambda: {"criteria": []})
    monkeypatch.setattr(eye_questions, "read_crops", lambda: CROPS)
    monkeypatch.setattr(compare, "windows_path", lambda path: "C:\\Sunroom\\" + path.name)
    path = tmp_path / "bank.json"
    path.write_text(json.dumps(bank), encoding="utf-8")
    return path


def test_AC_41_2_an_invalid_bank_or_a_failed_subject_exits_1(tmp_path, monkeypatch, capsys):
    run = make_run(tmp_path)
    bank = make_bank()
    bank["pictures"][0]["questions"][0]["boxes"] = [{"label": "A", "box": [2, 2, 30, 20], "subject": "window-view",
                                                     "seen": None}]  # c1 has no sky
    package = {"environment": {"sun": {"enabled": True}}}
    for case in ("c1", "c2"):
        (run / case / "gpu" / f"{case}.sh3d_render.json").write_text(json.dumps(package), encoding="utf-8")
    path = checked_bank(tmp_path, bank, monkeypatch)
    assert verdict_page.main([str(run), "--bank", str(path), "--seed", "3"]) == 1
    seen = capsys.readouterr()
    assert "c1-wall" in seen.err + seen.out and "window-view" in seen.err + seen.out
    assert not (run / "look" / "verdicts.html").exists()
    # a bank that breaks the format never gets to the check
    broken = make_bank()
    broken["pictures"][0]["questions"][0]["text"] = "Is the Fresnel shine right?"
    path = checked_bank(tmp_path, broken, monkeypatch)
    assert verdict_page.main([str(run), "--bank", str(path)]) == 1
    assert "Fresnel" in capsys.readouterr().err
    # a case the run lacks
    lacking = make_bank()
    lacking["pictures"][1]["case"] = "nowhere"
    path = checked_bank(tmp_path, lacking, monkeypatch)
    assert verdict_page.main([str(run), "--bank", str(path)]) == 1
    assert "nowhere" in capsys.readouterr().err


def test_AC_41_2_main_writes_the_page_and_lists_the_boxes_to_look_at(tmp_path, monkeypatch, capsys):
    run = make_run(tmp_path)
    bank = make_bank()
    bank["pictures"][0]["questions"][0]["boxes"][0]["seen"] = None  # never looked at: a warning, not a failure
    bank["run"] = "20261203-160240"  # another run's bank: a warning too
    path = checked_bank(tmp_path, bank, monkeypatch)
    crops = tmp_path / "crops.json"
    crops.write_text(json.dumps(CROPS), encoding="utf-8")
    previous = previous_run(tmp_path / "prev")[0]
    code = verdict_page.main([str(run), "--bank", str(path), "--previous", str(previous), "--previous-renderer", "0.7.0",
                              "--crops", str(crops), "--seed", "5"])
    seen = capsys.readouterr()
    assert code == 0, seen.err
    report = json.loads(seen.out)
    assert report["page"] == "C:\\Sunroom\\verdicts.html" and len(report["build"]) == 12
    assert "boxes/c1-wall-A.png" in seen.err and "look at" in seen.err.lower()
    assert "written for run 20261203-160240, this is run" in seen.err
    assert (run / "look" / "verdicts.html").is_file() and (run / "look" / "verdicts-blind.json").is_file()
    label = next(p for p in page_data(run / "look")["pictures"] if p["id"] == "c1")["frames"]["before"]["label"]
    assert "0.7.0" in label
