# P2-10 Gate fixes 2 (short design)

Date: 14 Dec 2026. Roadmap plan P2-10, the Phase 2 gate's one fix plan after Suhayb's no-go of 14 Dec
(`docs/phase2-log.md`, "The Phase 2 gate (14 Dec 2026)"; `docs/decisions.md` 14 Dec).

## Intent

Fix the gate's **concrete** faults so that Phase 2 can pass on a second look (Suhayb, 14 Dec: "concrete faults
fixed"). The long-running colour and metal fails are not fixed here: they are written down as known, with their own
Phase 3 items, for Suhayb to accept at the gate.

## In scope (each: diagnose, then fix, then re-ask)

| Fault (gate words) | Rule | Items |
| --- | --- | --- |
| Modern Flat's table top renders matt black | CW7 (and MT1's old half) | BL-108 |
| Modern Flat's chair legs cast no shadows | IQ6 | BL-115 |
| Tiny Flat greenish overall; faint green tint in its mirror | CW1 (Tiny Flat half), MT8 | BL-189, BL-103 (part) |
| rent-A9's black frame edge shows no sheen | MT1 | BL-108 |
| The bare lamp's ceiling ratio cannot be measured on one render (±10 %) | TH-50 | BL-190, BL-186 |
| The 16 marks outside their bars | marks | BL-191, BL-183 |

## Out of scope (accepted-as-known at the gate, Phase 3 items)

CW1 at low sun (the shaded wall reads cream), CW5 (the low sun's paving much more orange), CW6 and LT3 (sky-lit floor
not bluer: LuxCore's `sky2` misses the cited clear sky on all 39 rows, a sky-model change), MT4 (no metals in the
renderer or a metal flag in SH3D; sized L on 6 Dec, when Suhayb said to accept it as a fail). AC-12-3 fails with them.
The 5 remaining eye fails exceed the kill criterion's 3: accepting them is Suhayb's call at the gate.

## Approach (Suhayb chose "diagnose first, then fix")

1. **Diagnose** each fault: name its cause with evidence (the exported material or geometry, the LuxCore scene
   properties, the light groups, a render with one thing changed). No fix before a named cause.
2. **Fix** the cause with a test; every value cited (no scene-fitted tunings; test on more than one home).
3. **Stop rule:** a diagnosis that finds a large cause (a sky model, a contract change, the light calibration) stops
   and goes to Suhayb before any fix; it does not grow the plan.
4. **TH-50:** first find why one render scatters ±10 % (a dim patch, rare paths through the bulb, LuxCore's default
   seed), then make the calibration check read a figure whose noise is well under the 5 % bar (more samples, a
   brighter patch or several seeds, whichever the diagnosis supports); then judge the light. The void 13 Dec ledger
   entry is removed or replaced on that evidence.
5. **Marks:** re-measured after the fixes (`compare.py --summary`); each mark still outside its bar is tied to its eye
   fail or cause, so Suhayb accepts or rejects it at the gate with a reason, not one by one blind.
6. **Re-ask:** one small question page (the `"subset": true` bank) on the affected pictures only, after the fixes.
7. **Records** and P2-10's checkpoint; the gate is run again.

Considered and rejected: fixing by symptom (scene-fitted, likely to break other homes); diagnosing everything before
any fix (an extra round with Suhayb for mostly small faults).

## Left to the builder

The order of the diagnoses (independent ones in parallel off the GPU, GPU work one job at a time); which homes the
fixes are tested on beyond the failing one; the question wording (plain, picture first, no rule ids).
