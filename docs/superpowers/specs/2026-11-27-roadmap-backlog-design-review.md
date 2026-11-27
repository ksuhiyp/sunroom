# Council review of the roadmap and backlog design (27 Nov 2026)

Suhayb asked a council (the Council of High Intelligence plugin, full mode) how it sees the first draft of
`2026-11-27-roadmap-backlog-design.md`. Panel: the systems triad — Donella Meadows (feedback loops; the 1.5× domain-weight
seat), Lao Tzu (what to remove), Aristotle (sorting failures into kinds); a separate opus Chairman wrote the verdict. Three
rounds: independent analysis, anonymized cross-examination (plus a counterfactual check, because more than 70 % agreed), final
positions. One provider (Anthropic). How the design took each point: its §6.

## Council Verdict

### Problem
Does the roadmap-and-backlog design cure the "tunnel"? Phase 2 planned three plans and ran seven, each growing from the last
one's findings; lenses and the gate never started. The design adds two pages, a checkpoint after every plan where Claude sets
priorities (only a P1 may jump the order), and CLAUDE.md rules.

### Acceptable Compromises
- Phase 2 may close with known look defects; they move to Phase 3's backlog.
- A plan count cannot tell a blocker from polish; the council accepts that rather than trust anyone's sorting.
- Lenses get a fixed slot even when a fresher finding looks more urgent.

### Kill Criteria
- If the gate dry run fails more than 3 of 44 eye-judged rules (23 Nov: 3) by 2026-12-11, the verdict is invalidated and we
  should size the fix work from the fail list.
- If a back-test by 2026-11-30 shows fewer than 3 of the 4 findings that started Plans 3–6 fail a Phase 2 §8 gate line, the
  verdict is invalidated and we should make Meadows's frozen gate list the main rule.
- If a plan beyond the cap starts before the gate runs, by 2026-12-18, the verdict is invalidated and we should give the plan
  order to Suhayb.

### Concrete Next Step
Revise the roadmap-backlog design to replace the P1 jump rule with a Phase 2 plan cap (lenses, a gate dry run, one plan for its
fails, then the gate whatever the state; leftovers to Phase 3; the size marked for Suhayb's choice) by 2026-11-28.

### Unresolved Questions
1. Were Plans 3–6 the right work? All three allowed the unlit lamps might have failed the gate anyway; no one has run it.
2. How far is the gate? On 23 Nov, 41 of 44 eye-judged rules passed (`docs/decisions.md`); nothing since.
3. Cap size: two plans or three, and is lenses inside it? *(Suhayb, 27 Nov: three — lenses, a gate dry run, one fix plan.)*
4. What follows a no-go at the gate? *(Suhayb: one plan for the gate's fails, then he judges again.)*
5. Will Suhayb let known look defects leave Phase 2? *(Suhayb: yes, they move to Phase 3's backlog.)*

### Recommended Next Steps
1. Ask Suhayb questions 3–5 as multiple choice.
2. Run Aristotle's back-test: each finding that started Plans 3–6 against the §8 gate criteria.
3. Keep rules 1–2 and the freeze of the old backlog files; delete the P1 clause (under a cap, a P1 only reorders work inside it).
4. Have each merge message say "roadmap plan" or "finding plan" (Aristotle, Round 2).

### Consensus & Agreement
The design fixes where items are kept, not how the next plan is chosen. Nothing was forgotten: the Plan 3 backlog's updates for
Plans 4, 5 and 6 each list lenses and the gate as open. The P1 clause is the tunnel's door: in Phase 2 the milestone is the
gate, so P1 and P2 cover the same items. What survived: a fixed Phase 2 plan budget ending in the gate, Claude still setting
priorities inside it, as Suhayb asked.

### Vote Tally
Weights: Meadows 1.5 (domain seat), Lao Tzu 1.0, Aristotle 1.0; total 3.5; threshold 2/3 × 3.5 = 2.333; all medium confidence
(× 0.75).
- By exact label: plan-budget-cap 1.5 (Lao Tzu, Aristotle); budget+frozen-list 1.125 (Meadows, 1.5× seat). Neither clears.
- By component: the plan budget cap as the binding rule 2.625 (all three), clears; a frozen gate list as the gate's content
  1.125 (Meadows), does not.
No dealbreakers.

### Key Insights by Member
- **Meadows**: Each fix makes the judging finer (fireflies, dots, lamps, sky), so findings keep coming. A brake was missing, not
  visibility; a budget brakes without anyone's judgment.
- **Lao Tzu**: The goals were written down three times and skipped three times; each next plan came from the last verdict round.
  Remove the P1 escape clause and extra upkeep.
- **Aristotle**: Memory and selection are different failures. Slotting a finding before lenses picks the next plan as surely as
  a P1 jump. Suhayb's eye sharpens too, so only a count closes a look review.

### Points of Disagreement
- Cap shape: Meadows, dry run then one fix plan, lenses in a fixed slot; Lao Tzu, lenses, dry run, one fix plan; Aristotle,
  lenses, at most two plans in all.
- Page weight: Lao Tzu wanted one page, no timeline, target weeks or change log; Meadows kept the change log as the drift
  sensor. Suhayb chose two pages.
- Owner-only promotion: proposed by all in Round 2; Lao Tzu and Aristotle dropped it (it reverses his ask; he found the lamps
  himself); Meadows: optional.

### Minority Report
Meadows (1.125): a budget alone gives the dry run no fixed finish line. If the gate's lines grow as the eye sharpens, the one
fix plan becomes a small tunnel; freeze the list, editable only by Suhayb. The others reply that a frozen list is still judged
by that sharpening eye.

### Epistemic Diversity Scorecard
- Perspective spread (1-5): 3. Distinct lenses, all systems-minded; no shipping or bias voice.
- Provider spread (1-5): 1. One provider throughout.
- Evidence mix: empirical (backlog and spec lines, the 41-of-44 count), mechanistic (P1 inflation, slot as jump), strategic,
  heuristic; nothing newly measured.
- Convergence risk: medium-high. The winner came from the counterfactual prompt, adopted within one round, though Lao Tzu's
  Round 1 ("set the next two plans now") already pointed there.
