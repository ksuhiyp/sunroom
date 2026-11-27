# A roadmap and one backlog — design (short)

Status: **approved by Suhayb on 27 Nov 2026**, after the council review the same day
(`2026-11-27-roadmap-backlog-design-review.md`, §6 below) and Suhayb's three answers. Small change: no builder check.

## 1. Why

Suhayb (27 Nov 2026): the work has felt "tunnelled". Each plan's outcome decided the next one, the main goals and older
issues dropped out of the project's memory over time, and one issue could steer the project hard. The record agrees: Phase 2
was designed as three plans (speed and framing; the look; lenses and the gate: Phase 2 design, option A). It has run seven,
Plans 3 to 6 each started from the previous plan's findings, and lenses and the gate have not started.

What he wants: the work follows a roadmap; a missing feature or a fix found on the way goes into a backlog; the backlog is
checked after every plan, and Claude sets each item's priority and place in the roadmap.

The council found the record shows more than lost memory: the updates of Plans 4, 5 and 6 each listed lenses and the gate as
still open, and they were passed over anyway. So the roadmap needs a brake on *which plan comes next*, not only a better place
to keep items. That brake is the plan budget (§4).

## 2. Goals, non-goals, anti-goals

**Goals**
1. One roadmap, built from the project's goals, that decides the next plan.
2. A **plan budget per phase**: a fixed list of plans before the phase's gate, which findings cannot lengthen.
3. One backlog for every open item, wherever it was found.
4. A checkpoint after every plan that puts new items into the backlog and orders work inside the budget.
5. Both are easy for Suhayb to read in a browser and easy for Claude to keep up to date.

**Non-goals**
- An external tracker (Jira and the like): this personal project stays out of work tools.
- Changing the requirements workbook: it stays Suhayb's, for requirements only; backlog items point at its IDs.
- Changing how a plan itself runs (design, plan, subagent execution, verdicts, merge on his OK).
- Sorting look findings into "blocks the gate" or not: under the budget there is no need (§6, the council's main point).

**Anti-goals** (failure even if it works)
- A plan the budget does not list starting before the phase's gate.
- The roadmap re-ordered by the last plan's findings outside the rules below.
- Two sources of truth: the old backlog files still edited, or items living only in a log or in Claude's memory.
- A page that needs a server, the internet or a build step to open.

## 3. Approaches

| | Approach | Trade-off |
| --- | --- | --- |
| A | Two Markdown files in the repo | One source of truth for every session and agent; plain to read in an editor, not in a browser |
| B | New sheets in the requirements workbook | Familiar for Suhayb; but the workbook is his and Claude never writes to it, which clashes with "Claude sets the priority" |
| C | A, plus a generated roadmap page | A timeline at a glance; one more thing to keep current |

**Suhayb's pick:** two files in the repo, as HTML that is easy to read and manage for both Claude and him.

How the next plan is chosen (the council's review): a priority class that lets a finding jump ahead ("P1 blocks the current
milestone", the first draft), a frozen gate list that only Suhayb edits, or a **fixed plan budget per phase**. The jump rule is
the tunnel's own door (in Phase 2 the milestone is a look review, so almost any look finding can be argued to block it); a
frozen list still needs someone's ever-finer eye to judge it. **Chosen: the plan budget** (council, all three members; Suhayb's
answers below).

## 4. The design

**Files.** `docs/roadmap.html` and `docs/backlog.html`, each one self-contained page: no internet, no libraries, no build
step. Suhayb opens them with Win+R, e.g. `\\wsl.localhost\Arch\home\suhayb\repos\sh3d\sh3d-gpu-starter\sh3d-gpu\docs\roadmap.html`.

**Data inside the page (Claude's call).** Each page keeps its content as one JSON block near the top of the file
(`<script type="application/json" id="data">`), one item per line so git diffs stay readable; a small inline script draws it.
Claude edits only that block; Suhayb sees tables, filters and a timeline. A browser without scripts still shows the raw
block, so nothing is hidden.

**The plan budget (Suhayb's answers, 27 Nov 2026).**
- Phase 2 has three plans left, then its gate: **(1) lenses** (fisheye, panorama, depth of field); **(2) a gate dry run**
  (the gate pack on the five homes, judged as the gate will be, giving the list of fails); **(3) one fix plan** for the dry
  run's fails. Then **the gate**: Suhayb's side-by-side look review with SunFlow on the five homes (Phase 2 design §8).
- At the gate, what is still open **moves to Phase 3's backlog** with its priority; the gate is judged as things stand.
- On a **no-go**: one plan for exactly the gate's fails, then he judges again.
- Only Suhayb changes a budget. Every later phase gets its own budget when its design is approved.

**Backlog item:** `id` (BL-001…), `title`, `kind` (feature, bug, debt, tool, records), `area` (look, noise, lamps, speed,
camera, …), `phase`, `priority`, `size`, `status` (open, planned, in plan, done, dropped), `slot` (the budget plan that takes
it, or none), `reqs` (UC/AC/TH IDs), `source` (where and when it was found), `note` (one or two sentences and a pointer to the
evidence).
- **Priority** orders work, it never adds a plan: **P1** breaks something that worked (a regression): it goes into the next plan
  of the budget; **P2** serves this phase's goal or gate: it goes into a budget plan if one has room, else the next phase;
  **P3** later or nice to have.
- **Size:** S fits inside a plan with other items; M is about one plan; L is more than one plan (it gets its own roadmap entry
  in a later phase).
- The page: a table with filters (status, priority, phase, kind, area), sorting and search; done and dropped items hidden by
  default.

**Roadmap:** phases, each with its milestone (Phase 2: the gate; Phase 3: ship locally; Phase 4: cloud MVP) and its plan budget
in order: `id`, `title`, the one-line goal, the backlog items it takes, `size`, `target week`, `status`. A "Done" part lists
every past plan with its dates, its merge commit and whether it was a **roadmap plan** or a **finding plan** (Phase 2 Plans 3 to
6 were finding plans). A short change log records each checkpoint's moves and why. The page: a week-by-week timeline and the
ordered list.

**First content.** The backlog gathers the open items of the seven per-plan backlog files
(`docs/superpowers/plans/*-backlog.md`), merged where they repeat, plus the follow-ups the plan reviews left worth doing. Those
seven files get one line at the top pointing to `backlog.html` and are not edited again. The roadmap is built from
`docs/rnd.md`, CLAUDE.md's phase plan, the Phase 2 design and the workbook's use cases by phase. Claude makes the first
priorities, sizes and target weeks and shows them to Suhayb with the first roadmap. The first roadmap also notes, for each
finding that started Plans 3 to 6, whether it would have failed a gate criterion of Phase 2 design §8 (the council's
back-test): a record of how the tunnel happened, not a rule.

**The rules** (a new "Workflow" section in CLAUDE.md, so every session follows them):
1. The roadmap decides the next plan: the first plan not done in the current phase's budget.
2. Anything found during a plan (a finding, a review's follow-up, a verdict moved out, an idea) goes into the backlog, never
   straight into the next plan, and never adds a plan to the budget.
3. **Checkpoint after every plan**, before the merge question: Claude gives each new item its priority, size and slot, and
   orders the items inside the budget's remaining plans. Claude updates both pages, writes the change log line, and the merge
   message says in a few lines what moved, why, which plan is next, and that the plan just done was a roadmap plan or a
   finding plan. Suhayb can override any of it; only he changes a budget.
4. Target weeks are re-estimated at each checkpoint from the actual pace; they are targets, not promises.
5. Every plan's records task updates both pages (its items done, new items in), so no item lives only in a log.

## 5. Left to the builder

The pages' look and script; ID numbering of the migrated items; the first priorities, sizes and target weeks (shown to
Suhayb); the exact wording of the CLAUDE.md section.

## 6. Council review (27 Nov 2026)

Suhayb had the first draft reviewed by a council (Meadows, Lao Tzu, Aristotle; verdict in
`2026-11-27-roadmap-backlog-design-review.md`). How each point was taken:

1. **The tunnel is a selection fault, not lost memory** (all three; the backlog's Plan 4-6 updates list lenses and the gate as
   open): taken; §1 and the plan budget.
2. **The P1 jump rule reopens the tunnel** (in Phase 2 P1 and P2 cover the same items): removed; priorities now order work
   inside the budget and never add a plan (§4).
3. **A fixed plan budget, Claude still ordering inside it** (the council's consensus, 2.625 against a 2.333 bar): taken, with
   Suhayb's answers: lenses, a gate dry run, one fix plan, then the gate; leftovers move to Phase 3; a no-go gets one plan for
   its fails.
4. **"Roadmap plan" or "finding plan" in each merge message** (Aristotle): taken, as the drift sensor (rule 3 and the Done list).
5. **Back-test Plans 3-6's findings against the gate criteria** (recommended): taken as a record in the first roadmap.
6. **`kind` mixed type and area** (Aristotle): split into `kind` and `area`.
7. **One page instead of two, no timeline or change log** (Lao Tzu): not taken; Suhayb chose two pages; the change log stays
   short.
8. **A frozen gate list only Suhayb edits** (Meadows, minority): not taken as a rule; the dry run judges against the gate as
   Phase 2 design §8 defines it, and Suhayb can change the gate's content.
9. **Owner-only promotion** (proposed in round 2, then dropped by the council because it reverses Suhayb's ask): not taken;
   Claude orders inside the budget, Suhayb overrides.
