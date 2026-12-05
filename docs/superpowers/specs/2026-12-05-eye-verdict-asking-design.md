# Asking for eye verdicts: picture first, plain words — design

Date: 5 Dec 2026. Status: proposed by Claude and accepted by Suhayb ("ok", 5 Dec) in conversation, written up here
for his approval.

## 1. Why

At each gate Suhayb judges the renders by eye against `docs/look-rules.md`. In the Plan 8 dry run (3–4 Dec) he was
asked 51 questions (44 eye rules, 4 marks, 3 criteria), each pointing at a rule page (`1-colour.html` … `7-lenses.html`)
with crops of up to 18 cases in four columns. His report (5 Dec):

- he felt lost in about 60 % of the questions and tended to answer them at random;
- some questions came with a point of view that lacked the objects the rule needs;
- the render pages are hard to navigate.

Consequence: the dry run's 13 eye-rule fails (CW1, CW2, CW7, TM6, EX1, MT1, MT3, MT4, MT5, MT6, MT7, LT2, IQ6), which
tripped the kill criterion and size P2-9 Gate fixes, are not reliable evidence, and neither are its 31 passes.

Root causes found in the current tools:

- **Rule first, not picture first.** A question is a rule ("TM2 Greys stay grey through the curve"); he must hold the
  rule in mind and hunt its crops across pages and columns.
- **No check that a crop shows its subject.** `plugin/tools/look_crops.json` places boxes by hand on fixed cameras;
  nothing verifies that a box for a lamp rule holds a lamp, a mirror rule a mirror. Only whole-frame rules got a
  fix (memory of 23 Nov; `wholeFrames`).
- **Answers do not separate "the render is wrong" from "I cannot see the thing".** "Can't tell" mixes both.

## 2. Goals, non-goals, anti-goals

Goals
- Every question names one thing he can see, marked on the picture, in plain words; he never needs a rule's id or
  its text to answer.
- A question is never asked about a picture that does not show its subject (checked by a tool before the page is
  built).
- One page, one picture at a time, keyboard navigation, answers given on the page.
- Answers map back to the 44 rules, so `gate_page.py`'s eye rows, the criteria map and the kill criterion keep working.
- Re-ask the dry run's verdicts with the new page before P2-9 is sized.

Non-goals
- No change to `docs/look-rules.md`'s rules, the renderer, the exporter or the marks.
- No change to the four viewing conditions (Night light, HDR, sRGB, browser at 100 %).

Anti-goals (a failure even if it works)
- More clicks or more pages than today for the same coverage.
- A question whose subject is not visible, or whose box is empty or ambiguous.
- Technical words in a question (Fresnel, albedo, key, roll-off, adaptation) without a picture that shows them.
- A verdict recorded from a guess: "I can't see that thing" and "Not sure" must be easy and never count as pass or fail.

## 3. Approaches considered

- **A. Picture first (chosen).** One whole render per screen with 3–5 plain questions about marked areas of it, in the
  photographer's order (overall, white balance, known colours, materials, light, quality). Rules sit behind the
  questions. Picked because it removes the hunting and the jargon at once, and the subject check fits naturally (a
  question belongs to a box on a picture).
- **B. Rule first, better pages.** Keep one question per rule, but rewrite each in plain words and show only the 2–3
  best crops. Cheaper, but he still switches pictures for every rule and judges crops out of context; it fixes the
  wording only.
- **C. Only blind A/B pairs.** Every question "left or right, which looks more like a real room?". Easy to answer, but
  a pair says which is better, not whether either passes, and a gate needs pass or fail. Kept as a question kind
  inside A (§4.4), not as the whole method.

## 4. Design

### 4.1 The question bank (data)

A new file, `plugin/tools/eye_questions.json` (checked in), replaces the role of `look_crops.json`'s `crops`,
`verdicts` and `wholeFrames` for the verdict round (the teaching crops may stay where they are). Per **picture**
(a comparison case's whole frame, 1024 × 768, or 1024 × 512 for the panorama):

- `case`, a plain title ("Example7 by day, sun at 15°"), the order it is shown in;
- 3–5 **questions**, each: an id, the plain text ("The white wall in box A: does it look white?"), its **boxes**
  (one or more labelled areas A, B, C… in image pixels), the **subject kind** each box must show (§4.3), the
  **rules** it serves (one or more of the 44 ids), the **answer set** (§4.4), and an optional good/bad example pair
  (crops from the teaching page `look-rules.html`).

Coverage rule: every one of the 44 eye rules is served by at least one question whose picture shows its subject,
plus whole-frame questions for the whole-frame rules (CW1, CW2, CW4, CW7, EX1, EX5, TM1, TM5), or is listed in
`notEye` (below). The tool reports any rule that is neither and refuses to build.

**Rules hard to ask in one picture** (Suhayb, 5 Dec): try a blind pair or a "does this look natural?" question
first; when even that does not work, the rule goes in the bank's `notEye` list with a one-line reason, shows on the
gate page as "not judged by eye", and Suhayb agrees to each such rule at the gate review. Candidates named so far:
MT2, LT6, MT3, TM4, EX3. A `notEye` rule counts neither as pass nor as fail in the kill criterion.

**Questions on two pictures** (Claude's call): a question may span two pictures shown side by side (day against low
sun or dusk for CW2 and CW5, sharp against soft shadows for LT1, ceiling light on against off for AC-19-1). The swap
keys also offer the case's GPU at D = 0 (CW5) and its glow-off render (MT10) where the rule needs them.

**The criterion questions** (Claude's call): AC-16-2, AC-19-1 and AC-17-1 and the Plan 7 lens verdicts become pictures
in the bank like the rules, keyed by their criterion id in `verdicts.json`; the panorama question links to
`docs/tools/panorama.html` with the saved file. **The mark questions** (accept a mark outside its bar, `accept` /
`bar-question` answers) are about numbers, not pictures: they stay as today's multiple-choice questions in chat.

**The pictures** (Claude's call): the re-ask uses the frames the run already holds (the 18 cases of the gate's
`pack`); no new camera, case or render for the re-ask, so he judges the images the gate measured. A rule whose subject
no existing frame shows goes in `notEye` with the reason "not in the pack" and a backlog item for a camera.

Size target: about 12 pictures, about 45 questions for a full round (today 51 questions of rule-hunting).

### 4.2 The page

`look_pages.py` (or a new `verdict_page.py` next to it, the builder's call) writes `RUN\look\verdicts.html`, offline,
from `eye_questions.json` and the run's images:

```
┌───────────────────────────────┬────────────────────────────┐
│ ● ● ● ◉ ○ ○ ○ ○ ○ ○ ○ ○  4/12 │ Example7, sun 15°          │
│    [whole render, 1×]         │                            │
│        ┌──┐                   │ A. The white wall (boxed): │
│        │A │  boxes drawn      │  ○ Looks white             │
│        └──┘  on the image     │  ○ Tinted — which way? ___ │
│                               │  ○ I can't see that thing  │
│   click a box → 4× zoom       │  ○ Not sure                │
│   S: SunFlow  Y: YafaRay      │ B. Overall: like a photo?  │
│   B: GPU before               │  ○ Yes  ○ Off, where? ___  │
└───────────────────────────────┴────────────────────────────┘
```

- The GPU new image is the default; keys or buttons swap it in place with SunFlow, YafaRay and GPU before (same
  frame, same position, so a swap is a blink comparison), with the column's name always shown.
- The boxes of the current question are highlighted; the others are faint.
- ← / → move between pictures; the top strip shows which are answered; an unanswered question is marked.
- The viewing conditions are a first screen with a "Ready" button, as today's question was.
- Every answer is kept in the page's `localStorage` as he goes; **Save answers** downloads `answers-<run>.json`
  (question ids, choices, his words, the date). Claude reads it from his Downloads folder; nothing else is typed in chat.

### 4.3 The subject check

Each box declares what it must show: a kind from a short fixed list (`wall-white`, `wall`, `floor`, `sun-patch`,
`window-view`, `glass`, `mirror`, `metal`, `wood`, `fabric`, `sheer-curtain`, `lamp-lit`, `lamp-unlit`, `shade`,
`plant`, `shadow-contact`, `ceiling-join`, …; the builder fixes the list). Before the page is built a check measures
each box on the case's own render and fails with the box and the kind when the subject is not there.

How it measures is the builder's call, with these constraints: it reads what the run already holds or can cheaply
produce (the package's glTF materials and lights, `lamp_views.py`'s lamp visibility, the `measure.npz` layers,
`sky_mask`, or an object-id layer the renderer writes with `--measure`); it needs a minimum share of the box (e.g.
half) to be the subject; a kind that cannot be measured is checked by Claude looking at the box once and recording
that it did, never silently passed. When no existing camera shows a rule's subject, a camera is added to a case
(as `lamp_views.py` did for the lamp cases), which then needs its SunFlow and YafaRay references.

### 4.4 Answers

Each question carries its expected answer, authored by Claude with the rule (e.g. "warm" is right for a lamp-lit wall
at night, "white" for a daylit white wall); the page never shows it.

Answer sets, each with **"I can't see that thing"** and **"Not sure"**:

- **Looks right / Looks off** (with a free-text "how" on Off) — the default;
- **Which way** questions for colour ("white / warm / cool / green / pink");
- **Blind pair** ("which looks more like a real room, left or right?", GPU against SunFlow or GPU before, the side
  chosen at random and recorded) — for judgements that are hard on their own, such as contrast and roll-off. A pair
  on its own is evidence, shown on the gate page; it decides a rule only for a rule served by pairs alone, where
  picking the other image counts as Off for that rule (Claude's call).

### 4.5 From answers to rule verdicts

A small function turns the answers into `verdicts.json` in today's format (`{rule: {answer, words, date}}`), so
`gate_page.py` reads it unchanged:

- a rule **fails** when any of its questions is answered Off (the words name the picture and box; Claude's call:
  one clear miss anywhere is a miss, as a photographer would see it);
- it **passes** when all its questions are answered right;
- it stays **verdict** (asked again) when any of its questions is "I can't see that thing" or "Not sure"; "I can't
  see that thing" also flags the box as a page bug to fix before the re-ask.

Free-text words that are a finding or a question get an answer from Claude, then the question is asked again
(existing practice).

### 4.6 Re-asking the dry run

With the new page, the dry run's run (`20261203-160240`) is asked again in full (not only the 13 fails, since the
passes are no more reliable). The new verdicts replace the dry run's in the gate folder's `verdicts.json`, the old one
kept as `verdicts-20261203.json`; the fail list, the kill-criterion count and P2-9's items are updated from it.

**The kill criterion** (Suhayb, 5 Dec): it counts the re-asked verdicts, not the dry run's 13, and its date moves from
11 Dec 2026 to one week after the new page is ready, so the page is not rushed. The roadmap's change log records the
move. The roadmap and backlog edits follow CLAUDE.md's Workflow: done in the records task, the merge on Suhayb's OK.

## 5. Where it goes in the roadmap

A change to how the gate is asked, found during P2-8: under CLAUDE.md's Workflow it is a backlog item. Claude's
proposal, which Suhayb accepted on 5 Dec, is to make it the **first task of P2-9 Gate fixes**, before P2-9's fixes are
sized, because P2-9's fail list depends on it. It adds no plan to Phase 2's budget.

## 6. Left to the builder

The file and function names, whether the page is a new tool or part of `look_pages.py`, the subject kinds' final
list and how each is measured (within §4.3), the pictures chosen and the questions' wording (each question reviewed by
Claude against its picture before the page is shown), the answer file's exact schema, and the tests (named by AC-41-x
where they prove a criterion).
