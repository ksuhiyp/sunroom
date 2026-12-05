# Phase 2 Plan 9, part 1: the eye verdict page — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Status:** written 5 Dec 2026 from the approved design; approved by Suhayb on 5 Dec 2026 ("yes"); executing. Execution:
subagent-driven, own branch `phase2-plan9-eye-verdicts` in a worktree (memory: plan execution preference, worktree setup),
merge into main only on his OK.

**Goal:** Suhayb judges the renders by eye on one page, one whole picture at a time, answering plain questions about boxed
areas; his answers become the per-rule `verdicts.json` the gate page already reads; the dry run is then asked again.

**Architecture:** A checked-in question bank (`plugin/tools/eye_questions.json`) names pictures (comparison cases), boxes,
subjects, rules and answer kinds. `eye_questions.py` validates it (schema, rule coverage, plain words), checks every box's
subject on the run's own layers (`subject_check.py`), and turns an answers file into `verdicts.json`. `verdict_page.py`
writes `RUN\look\verdicts.html` (offline; images re-toned from `final.npz` with `look_pages`' own column functions) whose
small JavaScript state module (`verdict_page.js`) keeps answers in `localStorage` and downloads them. `gate_page.py`
learns a `notEye` status and reads the kill criterion from config; `gate_check.py` builds the page in its `look-pages` step.

**Tech Stack:** Python 3.13 (`render-core/.venv`: numpy, Pillow, `sunroom_render`), plain HTML/CSS/JS (no libraries,
offline), `node --test` for the JS module (node already used by `plugin/tools/gltf-validator`), pytest.

**Spec:** `docs/superpowers/specs/2026-12-05-eye-verdict-asking-design.md` (approved 5 Dec 2026, commit `56e9dd4`).

## Global Constraints

- Every page opens offline from `\\wsl.localhost\...` or `%LOCALAPPDATA%\Sunroom\compare\...` in Edge or Chrome: relative links only, no server, no internet.
- No change to `docs/look-rules.md`, the renderer, the exporter, the schema, a protocol message or the marks (spec §2 non-goals).
- The four viewing conditions (Night light off, HDR off, sRGB mode, browser at 100 %) are the page's first screen, with a "Ready" button.
- A question's text never contains a rule id (`[A-Z]{2}\d+`) or the words Fresnel, albedo, key, roll-off, adaptation, luminance, white point, tone curve (spec §2 anti-goals).
- "I can't see that thing" and "Not sure" are offered on every question and never count as pass or fail (spec §4.4).
- GPU images are shown at their automatic exposure only, as GPU Photo shows them (`look_pages.column_image`); no matched-exposure toggle (Claude's call: the matched view was comparison only and doubles the images).
- `verdicts.json` keeps today's shape `{id: {"answer", "words", "date"}}`; new answers are `pass`, `fail`, `cant-tell`, `not-eye`; mark entries (`accept`, `fail`, `bar-question`) are never touched by the import.
- Tests that prove a criterion are named with its id (`test_AC_41_2_...`, `test_AC_24_1_...`); run the WSL suite from the repo root with `-k`, not `--deselect` (memory: pytest node ids).
- Never write into `%LOCALAPPDATA%\Sunroom\jobs`; the re-ask touches only the dry run's run folder `compare\20261203-160240\look\` and gate folder `compare\gate-dryrun-20261203-153937\`.

## Review Focus

1. **The page reloaded or rebuilt mid-round** — answers already given survive a reload; after a rebuild, answers to questions that still exist (same id) are kept and answers to removed ids are dropped with a count shown. Test in Task 4.
2. **A column a case lacks** (no SunFlow, no YafaRay, no GPU before, no glow-off) — its swap key shows "not available: <reason>" in place of the picture, never a blank or the previous picture. Test in Task 5.
3. **The panorama (1024 × 512) and a box with x0 < 0** — the box is drawn in two parts at both edges and its zoom is the wrapped crop (`look_pages.crop`). Test in Task 5.
4. **An answers file from another run or an older build** — the import refuses a file whose `run` differs, lists answers whose question id is not in the bank and ignores them, and never changes a mark's entry. Test in Task 3.
5. **A run folder with spaces or non-ASCII in its path** — the page works by relative links and the download's file name is ASCII (`answers-<run folder name, non-ASCII replaced by _>.json`). Test in Task 5.

---

## File structure

| File | Responsibility |
| --- | --- |
| `plugin/tools/eye_questions.py` (create) | Load and validate the bank; coverage against `docs/look-rules.md` and `config/gate-criteria.json`; plain-words check; answers → verdicts; CLI `check` and `import` |
| `plugin/tools/subject_check.py` (create) | Subject kinds; measure a box's subject share on a case's layers; list the boxes that need Claude's look |
| `plugin/tools/eye_questions.json` (create) | The bank: pictures, questions, boxes, subjects, rules, expected answers, `notEye`, `subjectCheck` values |
| `plugin/tools/verdict_page.py` (create) | Write `look/verdicts.html`, its images, `look/verdicts-key.json` (pair sides) and `look/boxes/` (box crops for Claude's look) |
| `plugin/tools/verdict_page.js` (create) | The page's state: answers, navigation, localStorage, rebuild merge, download payload; inlined into the page |
| `plugin/tools/test_eye_questions.py`, `test_subject_check.py`, `test_verdict_page.py` (create) | pytest |
| `plugin/tools/test_verdict_page_js.mjs` (create) | `node --test` for `verdict_page.js` |
| `plugin/tools/gate_page.py` (modify) | `notEye` status; kill criterion from `config/gate-criteria.json`; one eye question pointing at `verdicts.html` |
| `plugin/tools/gate_check.py` (modify) | `look-pages` step also runs `verdict_page.py`; `PYTEST_FILES` gains the new test files; `build` step runs the node test |
| `config/gate-criteria.json` (modify) | `kill: {"max": 3, "by": <date>}` |

---

### Task 1: The bank's format and its validation

**Files:**
- Create: `plugin/tools/eye_questions.py`, `plugin/tools/test_eye_questions.py`

**Interfaces:**
- Produces:
  - `load_bank(path: Path) -> dict` — reads JSON, then `validate_bank`; returns the dict.
  - `validate_bank(bank: dict, rules: list[look_pages.Rule], criteria: dict) -> None` — raises `ValueError` listing every problem (one line each, naming the picture and question id).
  - `ANSWER_KINDS = ("looks", "which", "pair")`, `PLAIN_BANNED = ("fresnel", "albedo", "key", "roll-off", "adaptation", "luminance", "white point", "tone curve")`.
  - `served(bank: dict) -> dict[str, list[str]]` — rule or criterion id → question ids serving it.
  - `REPO`, `BANK = Path(__file__).with_name("eye_questions.json")`.

Bank shape (spec §4.1; Claude's names):

```json
{"run": "20261203-160240",
 "subjectCheck": {"shareMin": 0.5, "whiteAlbedoMin": 0.6, "whiteChromaMax": 0.1, "sunPatchFactor": 4.0},
 "notEye": [{"rule": "MT2", "why": "…", "agreed": null}],
 "pictures": [{"id": "e7-day", "case": "example7", "title": "Example7 by day",
   "questions": [{"id": "e7-day-wall", "kind": "looks", "text": "The white wall in box A: does it look white?",
     "boxes": [{"label": "A", "box": [x0, y0, x1, y1], "subject": "wall-white", "seen": null}],
     "rules": ["CW1"],
     "choices": ["white", "warm", "cool", "green", "pink"], "expected": "white",
     "against": "sunflow",
     "beside": {"case": "example7-low-sun", "title": "…", "boxes": [ … ]},
     "columns": ["unbalanced"],
     "example": {"crop": "e7-bricks", "rule": "TM4"}}]}]}
```

`choices`/`expected` only on `which`; `against` (`sunflow` or `before`) only on `pair`; `beside`, `columns` (extra swap
columns from `look_pages.COLUMNS` or `noglow`), `example` (a `look_crops.json` crop whose `teach` holds a pass and a fail for
that rule) optional. `seen` is null or `"YYYY-MM-DD"` (Claude looked at the box crop, Task 2).

- [ ] **Step 1: Write the failing tests** in `test_eye_questions.py` with a small in-file bank and `look_pages.parse_rules` on a fixture rulebook of four EYE rules (reuse `test_look_pages.RULEBOOK`'s style):
  - `test_AC_41_2_a_valid_bank_loads` — no error; `served(bank)["CW7"] == ["p1-wall"]`.
  - `test_AC_41_2_a_rule_neither_asked_nor_not_eye_is_named` — remove the only question of `MT3` → `ValueError` whose message contains `MT3`.
  - `test_AC_41_2_a_not_eye_rule_needs_no_question` — `MT3` in `notEye` with no question → valid.
  - `test_AC_41_2_a_criterion_with_a_question_must_be_served` — criteria fixture with `{"id": "AC-19-1", "question": "…"}` and no question serving it → error naming `AC-19-1`.
  - `test_AC_41_2_question_text_has_no_rule_id_or_banned_word` — text `"CW1: the wall"` and text `"Is the Fresnel shine right?"` each → error naming the question id and the word.
  - `test_AC_41_2_kind_fields_are_checked` — `which` without `expected`, `expected` not in `choices`, `pair` without `against`, `looks` with `choices`, duplicate question id, box outside 1024 × 768 (x1 > 1024 or y1 > 768, a panorama case's height 512 read from its `final.npz` only in Task 5, so here only the 1024 × 768 bound with x0 ≥ −1024) → one error line each.
  - `test_AC_41_2_subject_must_be_a_known_kind` — subject `"unicorn"` → error (kinds from `subject_check.KINDS`, Task 2; until then import the tuple from a stub in `subject_check.py` holding the list in Task 2's Interfaces).
- [ ] **Step 2: Run** `render-core/.venv/bin/pytest -q plugin/tools/test_eye_questions.py` — Expected: FAIL (module missing).
- [ ] **Step 3: Implement** `load_bank`, `validate_bank`, `served` in `eye_questions.py` (and `subject_check.py` with only `KINDS`, Task 2's list). Coverage: every rule with `"EYE" in rule.check` is in `served` or `notEye`; every criterion with a non-null `question` in `served`. Plain words: case-insensitive whole-word match for single words, substring for the two-word ones.
- [ ] **Step 4: Run** the same command — Expected: PASS.
- [ ] **Step 5: Commit** `git commit -m "Eye verdicts: the question bank's format and validation (AC-41-2)"`.

### Task 2: The subject check

**Files:**
- Modify: `plugin/tools/subject_check.py`
- Create: `plugin/tools/test_subject_check.py`

**Interfaces:**
- Consumes: the bank (Task 1); a case folder `<run>/<case>/gpu/` with `final.npz` (`LinearImage`: `radiance`, `sky_mask`) and `measure.npz` (`direct`, `albedo`, `emission`).
- Produces:
  - `MEASURED = ("window-view", "lamp-lit", "wall-white", "sun-patch")`; `LOOKED = ("wall", "floor", "glass", "mirror", "metal", "wood", "fabric", "sheer-curtain", "lamp-unlit", "shade", "plant", "brick", "shadow-contact", "ceiling-join", "dark-corner", "whole-frame")`; `KINDS = MEASURED + LOOKED`.
  - `subject_share(kind: str, layers: Layers, box: list[int], values: dict) -> float` — the share of the box's pixels that show `kind` (MEASURED only; `ValueError` for a LOOKED kind).
  - `@dataclass Layers: radiance, sky_mask | None, direct, albedo, emission`; `load_layers(case_folder: Path) -> Layers` (`case_folder` is `<run>/<case>`).
  - `check_bank(bank: dict, run: Path) -> dict` — `{"failed": [{"question", "label", "subject", "share"}], "toLook": [{"question", "label", "subject", "crop"}]}`; `toLook` lists every LOOKED box whose `seen` is null (`crop` is the path Task 5 writes, `look/boxes/<question>-<label>.png`).

Measures (per pixel, inside the box; `Y` = Rec. 709 luminance; `values` is the bank's `subjectCheck`):
- `window-view`: `sky_mask ≥ 0.5` (0 when the case has no sky layer).
- `lamp-lit`: `Y(emission) > 0` and (`sky_mask` absent or `< 0.5`).
- `wall-white`: `Y(albedo) ≥ whiteAlbedoMin` and `max(albedo) − min(albedo) ≤ whiteChromaMax`, sky pixels left out.
- `sun-patch`: `Y(direct) ≥ sunPatchFactor × median(Y(direct))` over the frame's non-sky pixels.
- `whole-frame` is a LOOKED kind whose box must be the whole image; it never enters `toLook` (no crop to look at).
A box fails when its share < `shareMin` (0.5). A box with `x0 < 0` (panorama) measures the wrapped columns, as `look_pages.crop` does.

- [ ] **Step 1: Write the failing tests** with synthetic layers (64 × 48):
  - `test_AC_41_2_window_view_share_is_the_sky_masks` — sky_mask 1 in the left half; box over the left half → 1.0; box straddling → 0.5 ± 0.01; no sky layer → 0.0.
  - `test_AC_41_2_lamp_lit_leaves_the_sky_out` — emission > 0 everywhere, sky in the left half; box over the left half → 0.0.
  - `test_AC_41_2_white_wall_needs_light_and_neutral_albedo` — albedo (0.8, 0.8, 0.8) → 1.0; (0.8, 0.6, 0.6) → 0.0; (0.4, 0.4, 0.4) → 0.0.
  - `test_AC_41_2_sun_patch_is_well_above_the_frames_median_direct` — direct 1 everywhere, 10 in one quarter; box on that quarter → 1.0, elsewhere → 0.0.
  - `test_AC_41_2_a_wrapped_box_measures_both_edges` — sky in the 8 leftmost and 8 rightmost columns; box `[-8, 0, 8, 48]` → 1.0.
  - `test_AC_41_2_check_bank_reports_failures_and_boxes_to_look_at` — fixture run with one case; a `window-view` box on no sky → in `failed` with its share; a `mirror` box with `seen` null → in `toLook`; the same with `seen: "2026-12-06"` → not listed; `whole-frame` never in `toLook`.
- [ ] **Step 2: Run** `render-core/.venv/bin/pytest -q plugin/tools/test_subject_check.py` — Expected: FAIL.
- [ ] **Step 3: Implement** the Interfaces above in `subject_check.py`.
- [ ] **Step 4: Run** — Expected: PASS; also rerun `test_eye_questions.py` — PASS.
- [ ] **Step 5: Commit** `git commit -m "Eye verdicts: the subject check, measured kinds and boxes to look at (AC-41-2)"`.

### Task 3: Answers to verdicts, and the import

**Files:**
- Modify: `plugin/tools/eye_questions.py`, `plugin/tools/test_eye_questions.py`

**Interfaces:**
- Consumes: the bank (Task 1); the pair key `look/verdicts-key.json` `{question_id: {"gpu": "left"|"right"}}` (written by Task 5).
- Produces:
  - Answers file (written by the page, Task 4): `{"run": "<run folder name>", "build": "<build id>", "answers": {question_id: {"choice": str, "words": str, "at": "<ISO time>"}}}`. Choices: `looks` → `right`, `off`, `cant-see`, `not-sure`; `which` → one of `choices`, `cant-see`, `not-sure`; `pair` → `left`, `right`, `cant-see`, `not-sure`.
  - `outcome(question: dict, answer: dict | None, key: dict) -> str` — `ok`, `off`, `cant-see`, `unsure` or `open` (no answer).
  - `to_verdicts(bank: dict, answers: dict, key: dict, today: str) -> dict` — `{id: {"answer", "words", "date"}}` for every rule and criterion id the bank serves or lists in `notEye`.
  - `import_answers(answers_path: Path, gate: Path, bank: dict, key: dict, today: str) -> dict` — merges into `<gate>/verdicts.json`, returns `{"written": n, "unknown": [ids], "cantSee": [question ids]}`.
  - `agreement(bank: dict, ai: dict, human: dict, key: dict) -> dict` — the blind AI pass against Suhayb (Task 9): `{"bySubject": {subject: {"agree": n, "of": n}}, "byKind": {kind: {"agree": n, "of": n}}, "aiNotSure": [ids], "disagree": [{"question", "ai", "human"}]}`; two answers agree when their `outcome` is equal; a question either left `cant-see`/`not-sure`/open is counted in neither `agree` nor `of` (the AI's in `aiNotSure`); a question's subject is its first box's.
  - CLI: `eye_questions.py check RUN [--bank PATH]` (validate + subject check; prints JSON; exit 1 on any error, `failed` box or `toLook` box) and `eye_questions.py import ANSWERS --gate GATE --run RUN [--bank PATH]` (exit 1 on a run mismatch) and `eye_questions.py agree AI_ANSWERS HUMAN_ANSWERS --run RUN [--bank PATH]` (prints `agreement` as JSON).

Rules (spec §4.5, with the Claude's calls of the spec):
- A rule's deciding questions are its non-pair questions; only if it has none, its pair questions.
- `fail` when any deciding question is `off`; words: `"<picture title>, <question text>: <his words or 'said X, expected Y' for which, 'picked SunFlow' for a pair>"`, joined by ` | `.
- else `cant-tell` when any deciding question is `cant-see`, `unsure` or `open`; words list them the same way.
- else `pass`, words empty.
- A `notEye` rule → `{"answer": "not-eye", "words": "<why>", "agreed": <date or null>}`.
- Pair outcome: `ok` when the picked side is the GPU's in the key, `off` otherwise.
- Import: refuse (exit 1, nothing written) when `answers["run"] != RUN`'s folder name; ignore answers whose id is not in the bank (listed in `unknown`); before the first write of a day, copy an existing `verdicts.json` to `verdicts-<date of its newest entry, yyyymmdd>.json` if no such file exists; replace only the ids `to_verdicts` returns (mark entries stay).

- [ ] **Step 1: Write the failing tests**:
  - `test_AC_41_2_any_off_fails_the_rule_and_says_where` — two questions on CW1, one `off` with words "bluish" → `fail`, words contain the picture title and "bluish".
  - `test_AC_41_2_cant_see_or_not_sure_keeps_the_rule_open` — one `right`, one `cant-see` → `cant-tell`; all `right` → `pass`; one unanswered → `cant-tell`.
  - `test_AC_41_2_which_compares_with_the_expected_answer` — expected `white`, choice `cool` → `fail`, words contain "said cool, expected white".
  - `test_AC_41_2_a_pair_decides_only_a_rule_served_by_pairs_alone` — rule with a looks `right` and a pair picking SunFlow → `pass`; rule with only that pair → `fail`; key `{"gpu": "left"}` and choice `left` → `pass`.
  - `test_AC_41_2_a_not_eye_rule_is_recorded_as_such` — `{"answer": "not-eye", "words": why, "agreed": null}`.
  - `test_AC_24_1_import_refuses_another_runs_answers` — run mismatch → exit 1, `verdicts.json` unchanged.
  - `test_AC_24_1_import_keeps_marks_and_backs_up_once` — existing `verdicts.json` with a mark `{"answer": "accept"}` and `CW1` fail dated 2026-12-03 → after import the mark is unchanged, `CW1` replaced, `verdicts-20261203.json` holds the old file; a second import the same day does not rewrite the backup.
  - `test_AC_41_2_agreement_counts_by_subject_and_kind` — three questions (lamp-lit looks, wall-white which, a pair): AI and human equal on two, AI `not-sure` on the third → `bySubject["lamp-lit"] == {"agree": 1, "of": 1}`, the third in `aiNotSure` and in no `of`; a differing answer → in `disagree`.
  - `test_AC_24_1_import_lists_unknown_question_ids` — an answer id not in the bank → in `unknown`, nothing else changes.
- [ ] **Step 2: Run** `render-core/.venv/bin/pytest -q plugin/tools/test_eye_questions.py` — Expected: the new tests FAIL.
- [ ] **Step 3: Implement** `outcome`, `to_verdicts`, `import_answers` and the CLI (`argparse` subcommands; paths accept WSL or Windows form via `compare.wsl_path` when they contain `:`).
- [ ] **Step 4: Run** — Expected: PASS.
- [ ] **Step 5: Commit** `git commit -m "Eye verdicts: answers to rule verdicts, the import into verdicts.json (AC-41-2, AC-24-1)"`.

### Task 4: The page's state module (JavaScript)

**Files:**
- Create: `plugin/tools/verdict_page.js`, `plugin/tools/test_verdict_page_js.mjs`

**Interfaces:**
- Produces (one global `VerdictState`, no modules, so it can be inlined; node loads it with `vm.runInNewContext`):
  - `VerdictState.create(data, storage)` → `state`; `data` is the page's embedded JSON `{"run", "build", "pictures": [{"id", "questions": [{"id", "kind", "choices"}]}]}`, `storage` an object with `getItem`/`setItem` (window.localStorage in the page).
  - `state.answer(questionId, choice, words)`; `state.answers()` → `{id: {"choice", "words", "at"}}`.
  - `state.picture()` → index; `state.next()`, `state.prev()` (clamped); `state.go(index)`.
  - `state.done(pictureIndex)` → true when every question of that picture has a choice.
  - `state.payload()` → the answers file of Task 3 (`run`, `build`, `answers`).
  - `state.dropped` → number of stored answers whose id is no longer in `data` (Review Focus 1).
  - `VerdictState.fileName(run)` → `"answers-" + run with every char outside [A-Za-z0-9._-] replaced by "_" + ".json"`.
- Storage key: `"sunroom-verdicts:" + run` (not the build: a rebuild keeps answers whose id still exists).

- [ ] **Step 1: Write the failing tests** (`node:test`, `node:assert`, an in-memory storage):
  - `answers survive a reload` — answer, create a new state on the same storage → same `answers()`.
  - `a rebuild keeps known ids and drops removed ones` — store answers for `q1`, `q9`; new data without `q9` → `answers()` has `q1` only, `dropped === 1`.
  - `navigation clamps` — `prev()` at 0 stays 0; `next()` at the last stays last.
  - `done needs every question` — two questions, one answered → false; both → true.
  - `payload has run, build and answers`.
  - `file name is ASCII` — `fileName("gate Ω 1") === "answers-gate___1.json"`.
- [ ] **Step 2: Run** `node --test plugin/tools/test_verdict_page_js.mjs` — Expected: FAIL.
- [ ] **Step 3: Implement** `verdict_page.js`.
- [ ] **Step 4: Run** — Expected: PASS (6 tests).
- [ ] **Step 5: Commit** `git commit -m "Eye verdicts: the page's answer state, kept across reloads (AC-41-2)"`.

### Task 5: The page writer

**Files:**
- Create: `plugin/tools/verdict_page.py`, `plugin/tools/test_verdict_page.py`

**Interfaces:**
- Consumes: `eye_questions.load_bank`, `subject_check.check_bank` (Tasks 1–2); `look_pages._Case`, `look_pages.crop`, `look_pages.load_crops`, `look_pages.previous_label`, `look_pages.LABELS`, `compare.windows_path`; `verdict_page.js` (Task 4).
- Produces:
  - `build_verdict_page(run: Path, bank: dict, tunables: dict, out: Path, *, previous: Path | None = None, previous_renderer: str | None = None, crops: dict | None = None, seed: int = 1205, windows=None) -> dict` → `{"page": <Windows path of verdicts.html>, "key": <path of verdicts-key.json>, "boxes": <folder>, "build": <build id>, "unavailable": [{"picture", "column", "reason"}]}`.
  - Writes into `out` (`<run>/look/`): `verdicts.html`; `img/v-<picture>-<column>.png` (whole frames, 1×) for `new`, `sunflow`, `yafaray`, `before` and each question's extra `columns`, and the same for each `beside` case; `boxes/<question>-<label>.png` (each box's crop at 4×, `look_pages.crop(..., scale=4)`, from `new`); `verdicts-key.json` (each pair question's GPU side, from `random.Random(seed)`).
  - `main(argv=None) -> int`: `verdict_page.py RUN [--bank PATH] [--previous PREV [--previous-renderer V]] [--crops PATH] [--seed N]`; exit 1 when the bank is invalid or the subject check has a `failed` box (prints them); `toLook` boxes are printed as warnings and do not fail the build (Claude looks at them in Task 7).
  - Also writes `look/verdicts-blind.json` for the blind AI pass (Task 9): per picture its case title and the paths of its whole frames and box crops, per question only `id`, `kind`, `text`, box labels and `choices` — never `expected`, `rules`, `seen`, the pair key or any verdict.
  - `build` id: the first 12 hex digits of SHA-256 of the bank's file bytes plus the run folder name.

The page (spec §4.2 sketch): first screen the four viewing conditions and "Ready"; then one picture per screen — top strip of
dots (answered ●, current ◉, open ○) with "n of N"; left the whole frame with the current question's boxes highlighted and the
others faint (SVG overlay in image pixels, so it scales with the image); click a box → overlay with its 4× crop; keys
`S` SunFlow, `Y` YafaRay, `B` GPU before, `G` back to GPU new, `O` glow off / `D` light's own colour when the question lists
them; the shown column's name always in a caption over the image; a column the case lacks shows "not available: <reason>"
(from `_Case.unavailable`) in place of the picture; right the questions, each with its answer buttons (looks: "Looks right",
"Looks off — how?" opening a text field, "I can't see that thing", "Not sure"; which: its choices plus the last two; pair:
the two images side by side labelled Left and Right, GPU on the key's side, plus the last two), an optional good/bad example
pair (the `example` crop's two teach images at 2×, labelled "looks right" / "looks wrong"), and `beside` shown under the main
picture when its question is active; `←`/`→` move between pictures; a **Save answers** button (and at the last picture a
summary "N answered, M open") downloads `state.payload()` as `VerdictState.fileName(run)`; a line under the button gives the
Windows Downloads path and says to tell Claude when saved. The embedded data is a `<script type="application/json"
id="verdict-data">` block with every `<` written as `<`.

- [ ] **Step 1: Write the failing tests** with `test_look_pages.fixture_run` (two cases, c2 without YafaRay) and a two-picture bank (one `looks`, one `which`, one `pair` against `sunflow`, one box with `x0 < 0` on a 64 × 32 "panorama" case added to the fixture):
  - `test_AC_41_2_the_page_embeds_every_question_and_no_rule_id` — parse the `verdict-data` block: every bank question id present; the page's visible text (HTML stripped) matches no `[A-Z]{2}\d+`.
  - `test_AC_41_2_every_picture_has_its_columns_or_says_why` — `img/v-c1-new.png`, `v-c1-sunflow.png`, `v-c1-yafaray.png` exist; for c2 no YafaRay file and `unavailable` holds `{"picture": …, "column": "yafaray", "reason": "UnsatisfiedLinkError…"}` and the page data carries that reason (Review Focus 2).
  - `test_AC_41_2_box_crops_are_written_at_four_times` — `boxes/<q>-A.png` size is 4 × the box.
  - `test_AC_41_2_a_wrapped_box_is_cropped_across_the_edge` — the panorama box's crop equals `look_pages.crop(new, box, 4)` (Review Focus 3); the page data gives that box as two rectangles.
  - `test_AC_41_2_the_blind_file_holds_no_answer_or_rule` — `verdicts-blind.json` has every question id and no key `expected`, `rules`, `seen` or `gpu`, and no rule id in its text.
  - `test_AC_41_2_pair_sides_are_seeded_and_recorded` — same seed → same key file; the key names `left` or `right` for each pair question.
  - `test_AC_41_2_the_page_works_from_a_folder_with_spaces_and_non_ascii` — run folder `run Ω 1`: every `src`/`href` in the page is relative and resolves to an existing file (Review Focus 5).
  - `test_AC_41_2_an_invalid_bank_or_a_failed_subject_exits_1` — `main` on a bank with a `window-view` box on c1 (no sky) → 1, the box printed.
- [ ] **Step 2: Run** `render-core/.venv/bin/pytest -q plugin/tools/test_verdict_page.py` — Expected: FAIL.
- [ ] **Step 3: Implement** `verdict_page.py` (page CSS and markup in module constants, as `look_pages` does; inline `verdict_page.js` and a small view script that drives `VerdictState`).
- [ ] **Step 4: Run** — Expected: PASS; then `render-core/.venv/bin/pytest -q plugin/tools/test_look_pages.py` — PASS (unchanged).
- [ ] **Step 5: Commit** `git commit -m "Eye verdicts: verdicts.html, one picture at a time with boxed questions (AC-41-2)"`.

### Task 6: The gate page and the gate command

**Files:**
- Modify: `plugin/tools/gate_page.py`, `plugin/tools/test_gate_page.py`, `plugin/tools/gate_check.py`, `plugin/tools/test_gate_check.py`, `config/gate-criteria.json`

**Interfaces:**
- Consumes: `eye_questions.load_bank`, `eye_questions.served` (Task 1); `verdict_page.main` (Task 5).
- Produces:
  - `gate_page._eye_rows`: an answer `not-eye` → status `notEye`, words its reason; `ORDER` gains `"notEye"` after `"n/a"`; `_criterion_rows` maps a rule's `notEye` to `pass` when its verdict's `agreed` is a date, else to `verdict`; `cant-tell` stays `verdict` (as "Can't tell" does today).
  - Kill criterion: `roll_up` reads `criteria.get("kill", KILL)`; `config/gate-criteria.json` gains `"kill": {"max": 3, "by": "2026-12-11"}` (the date is moved in Task 8, when the page is ready).
  - `gate_page.questions(rollup, look, run_rel, bank=None)`: when `bank` is given, eye rows and criterion questions whose id the bank serves give **one** question `{"id": "eye-round", "kind": "eye", "text": "Answer the open questions on verdicts.html (<n> rules and criteria open)", "page": f"{run_rel}/look/verdicts.html", "options": []}`; marks as today.
  - `gate_check.step_look_pages`: after `look_pages`, runs `verdict_page.py RUN --previous <gate>/previous` as part `verdict_page` (same `judge_exit`); `step_page` passes the bank to `questions`. `PYTEST_FILES` gains `plugin/tools/test_eye_questions.py`, `test_subject_check.py`, `test_verdict_page.py`; the `build` step gains part `node` running `node --test plugin/tools/test_verdict_page_js.mjs` (node found as `validate_package.py` finds it).
- [ ] **Step 1: Write the failing tests**:
  - `test_AC_24_1_a_not_eye_rule_counts_neither_pass_nor_fail` (`test_gate_page.py`) — verdicts `{"MT2": {"answer": "not-eye", "words": "w", "agreed": null}}` → eye row status `notEye`; `killCriterion.fails` excludes it; a criterion with rule MT2 → `verdict`; with `agreed: "2026-12-12"` → `pass`.
  - `test_AC_24_1_the_kill_criterion_comes_from_the_criteria_file` — criteria with `kill: {"max": 5, "by": "2026-12-20"}` → `killCriterion` `max` 5, `by` "2026-12-20".
  - `test_AC_24_1_eye_questions_become_one_pointer_to_the_verdict_page` — with a bank serving CW1 and AC-19-1, both open → one `eye-round` question naming `verdicts.html` and "2 rules and criteria open"; marks unchanged.
  - `test_AC_24_1_look_pages_step_builds_the_verdict_page` (`test_gate_check.py`, the file's existing fake-runner style) — the step's argv list contains `verdict_page.py`, and its part `verdict_page` is recorded.
- [ ] **Step 2: Run** `render-core/.venv/bin/pytest -q plugin/tools/test_gate_page.py plugin/tools/test_gate_check.py` — Expected: the new tests FAIL.
- [ ] **Step 3: Implement** the Interfaces above.
- [ ] **Step 4: Run** the same — Expected: PASS (old tests unchanged).
- [ ] **Step 5: Commit** `git commit -m "Gate: notEye rows, the kill criterion from config, the verdict page in look-pages (AC-24-1)"`.

### Task 7: Write the bank for the gate's pack, and check it

Done by the coordinator (Claude, who looks at images), not a subagent; a fresh reviewer checks the wording after.

**Files:**
- Create: `plugin/tools/eye_questions.json`
- Modify: `plugin/tools/test_eye_questions.py`

**Interfaces:**
- Consumes: the dry run's run `%LOCALAPPDATA%\Sunroom\compare\20261203-160240\` (18 cases), its `look\` whole frames, `look_crops.json` (crops and teach entries for `example`), `docs/look-rules.md` (each EYE rule's "You should see" / "You should not see"), `config/gate-criteria.json` (criteria with a question: AC-16-2, AC-19-1, AC-17-1).
- Produces: the bank, passing `eye_questions.py check`.

Content rules (spec §4.1–§4.4, §4.6 and Suhayb's 5 Dec answers):
- About 12 pictures, about 45 questions; photographer's order within a picture (overall, white balance, known colours, materials, light, quality).
- Only the 18 frames of the run; no new camera or render. A rule whose subject no frame shows → `notEye` with `"why": "not in the pack: <what is missing>"` and a backlog item (Task 8).
- MT2, LT6, MT3, TM4, EX3: try a blind pair or "does this look natural?" first; only when neither works, `notEye` with the reason, `agreed: null`.
- Whole-frame rules (CW1, CW2, CW4, CW7, EX1, EX5, TM1, TM5) get a `whole-frame` box question.
- Two-picture comparisons (CW2, CW5: day against low sun or dusk; LT1: sharp against soft shadows; AC-19-1: ceiling light on against off) use `beside`; CW5 adds `columns: ["unbalanced"]`, MT10 `columns: ["noglow"]`.
- Every `which` question has its `expected`; every pair its `against`.
- Text in plain words (Global Constraints); one thing per question, named and boxed.

- [ ] **Step 1: Write the failing test** `test_AC_41_2_the_shipped_bank_covers_the_rulebook` — `load_bank(BANK)` with the real `docs/look-rules.md` and `config/gate-criteria.json` → no error; pictures 10–14; questions 35–55 (the spec's "about 12 / about 45").
- [ ] **Step 2: Run** it — Expected: FAIL (no bank).
- [ ] **Step 3: Write the bank.** Look at each whole frame (`Read` the PNGs written by `verdict_page.py`, or `look\img\`), place boxes in image pixels, then run `render-core/.venv/bin/python plugin/tools/eye_questions.py check "$RUN"` (`RUN` the WSL path of the run). Fix every `failed` box. Build the page (`verdict_page.py "$RUN" --previous "<gate-dryrun>\previous"`), `Read` every `look/boxes/*.png` in `toLook`, and set its `seen` to today only when the crop shows the subject; move or drop the box otherwise.
- [ ] **Step 4: Run** the test and `eye_questions.py check "$RUN"` — Expected: PASS; check exits 0 with empty `failed` and `toLook`.
- [ ] **Step 5: Wording review.** Dispatch a fresh reviewer (Sonnet) with the bank and `docs/look-rules.md` only: for each question, "can a person who has never read the rulebook answer it by looking at the boxed area? does the expected answer follow from the rule?". Fix what it finds; rerun Step 4.
- [ ] **Step 6: Commit** `git commit -m "Eye verdicts: the question bank for the gate's 18 cases (AC-41-2)"`.

### Task 8: Records

**Files:**
- Modify: `CLAUDE.md` (Commands table), `docs/backlog.html`, `docs/roadmap.html`, `config/gate-criteria.json`, `docs/phase2-log.md`

- [ ] **Step 1: CLAUDE.md** — a Commands row **Eye verdicts (AC-41-2)**: `verdict_page.py RUN [--previous PREV]` writes `RUN\look\verdicts.html` (Win+R path form), `eye_questions.py check RUN`, `eye_questions.py import ANSWERS --gate GATE --run RUN` (the file from `%USERPROFILE%\Downloads`); `gate_check.py`'s `look-pages` step builds the page; the Gate check row's "questions.json" sentence notes the one `eye-round` question.
- [ ] **Step 2: Backlog and roadmap** with `write_page_data` (CLAUDE.md Workflow): a new item "Eye verdicts asked picture first" (P2, size M, phase 2, slot P2-9, status `in plan`, note naming the spec); one item per `notEye` "not in the pack" rule (P2, S, open, "a camera that shows <subject>"); a roadmap change-log line: the kill criterion counts the re-asked verdicts and its date moves from 11 Dec 2026 to <today + 7 days> (Suhayb, 5 Dec; spec §4.6). Set `config/gate-criteria.json` `kill.by` to that date. `python3 docs/tools/check_pages.py` → `pages: ok`.
- [ ] **Step 3: phase2-log** — a section "Plan 9, part 1: the eye verdict page" (what was built, the bank's counts, the `notEye` rules with reasons, the subject check's figures).
- [ ] **Step 4: Full suite** — `render-core/.venv/bin/pytest -q render-core/tests plugin/tools/test_compare.py plugin/tools/test_look_pages.py plugin/tools/test_lamp_views.py plugin/tools/test_eye_questions.py plugin/tools/test_subject_check.py plugin/tools/test_verdict_page.py plugin/tools/test_gate_page.py plugin/tools/test_gate_check.py` and `node --test plugin/tools/test_verdict_page_js.mjs` — Expected: all pass (known flaky render tests: memory pytest node ids).
- [ ] **Step 5: Commit** `git commit -m "Records: the eye verdict page, its backlog item and the kill criterion's new date"`; `graphify update .`.

### Task 9: Ask the dry run again (Suhayb's time)

- [ ] **Step 1:** Build the page on the dry run: `render-core/.venv/bin/python plugin/tools/verdict_page.py "<WSL path of compare\20261203-160240>" --previous "<WSL path of compare\gate-dryrun-20261203-153937\previous>"` — Expected: exit 0, the Windows path of `verdicts.html` printed.
- [ ] **Step 1b: The blind AI pass** (before Suhayb sees the page). Dispatch a fresh subagent (the most capable model) with only `look/verdicts-blind.json` and the images it names: it `Read`s each whole frame, each box crop and, for a pair, both sides, and answers every question with the page's choices, using "Not sure" whenever it cannot tell from the picture; it returns the answers as text in the answers-file shape (`run`, `build`, `answers`). It is told nothing of the rules, expected answers, the dry run's verdicts or this plan. The coordinator writes the returned JSON to `<run>/look/answers-ai.json` (memory: subagents return reports as text) and does not show it to Suhayb before he has answered.
- [ ] **Step 2:** Tell Suhayb, in one message: the Win+R path of `verdicts.html`; that the first screen is the viewing conditions; Save answers at the end, then say "saved". Ask nothing else in chat.
- [ ] **Step 3:** Import: `eye_questions.py import "<WSL Downloads>/answers-20261203-160240.json" --gate "<WSL gate-dryrun>" --run "<WSL run>"` — Expected: exit 0; `unknown` empty. Answer any free-text words that are a finding or a question (memory: checklists), then re-ask those questions on the page.
- [ ] **Step 3b: Agreement.** `eye_questions.py agree "<run>/look/answers-ai.json" "<Downloads>/answers-20261203-160240.json" --run "<run>"` — Expected: exit 0, the table by subject and by kind. Record it in `docs/phase2-log.md`.
- [ ] **Step 4:** Any `cant-see` → fix the box (Task 7 Step 3), rebuild, ask only those again.
- [ ] **Step 5:** Rebuild the gate page: `render-core/.venv/bin/python plugin/tools/gate_check.py --gate "<gate-dryrun>" --only page` — Expected: exit 0; `rollup.json` `killCriterion` with the new fails.
- [ ] **Step 6:** Bring Suhayb the result: the new fail list against the dry run's 13 (which changed, which held), the `notEye` rules to agree (AskUserQuestion, up to 4 per call, each self-contained), and the kill criterion's count, and the agreement table with a proposal: subjects and kinds where the AI agreed on at least 90 % of at least 5 questions are answered by the AI at the real gate with Suhayb spot-checking 1 in 4 of them, the rest stay his, and every AI "Not sure" goes to him (a proposal for him to accept or change; the go/no-go and the gate's verdicts stay his under CLAUDE.md's Acceptance checks unless he decides otherwise). Record his agreements (`agreed` dates in the bank), the new fails as P2-9 items in the backlog (CLAUDE.md Workflow), and the round in `docs/phase2-log.md`; commit.
