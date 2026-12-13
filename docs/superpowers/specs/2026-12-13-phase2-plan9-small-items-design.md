# P2-9's small items: LT1, IQ4, IQ8, TH-50 (short design)

Approved by Suhayb on 13 Dec 2026 ("yes" to the short design). The last part of P2-9 before its checkpoint.

## Intent

Four gate items slotted in P2-9: three eye fails Suhayb gave on 6 Dec on renderer 0.8.x (LT1 BL-142, IQ4 BL-143,
IQ8 BL-144) and the bare lamp's ceiling ratio (TH-50, BL-095). The renderer has changed a lot since (0.9.0 to
0.11.2), so each is checked again on today's renderer first, and only what still fails gets a fix.

## What Claude saw on 0.11.2 (run 20261213-114808-turbidity-ref)

- **LT1 (dof-contact):** the box's shadows are the sun's, drawn at its real size (LuxCore `sun`, relsize 1). The
  sun's disc is about 0.53° across, so a shadow's soft edge grows by about 9.3 mm per metre between object and
  floor: about 4 mm under a 45 cm chair, under one pixel here. A sun shadow sharp all along is what a real photo
  shows at this scale; the rule's "softer further away" shows only over metres.
- **IQ4 (l7n-join):** the crease is a small dark dip (no bright line); the far wall below it is bluish overall
  (about B − R 34 codes), a white-balance matter (BL-103), not a leak.
- **IQ8 (tf-stripes):** mostly clean at 1024 × 768; not settled by eye.
- **TH-50 (calib-lamp-bare):** one render, one seed; a firefly-dominated patch; the bulb sphere's size since 0.9.0
  (BL-147) is a possible cause.

## Approaches

- **A (picked): check again, then fix what still fails.** One whole-frame page asks the three questions on 0.11.2;
  TH-50 is measured over seeds; only a confirmed fail gets a small fix.
- B: fix on hypotheses now (texture filtering for the stripes, a bulb-radius bound). Rejected: it could fit the
  renderer to a verdict given on an older renderer.
- C: accept all four at the gate unchecked. Rejected: two may already pass, and TH-50's reading is noise-bound.

## Design

1. **LT1 rule numbers.** `docs/look-rules.md` LT1 gains one sentence: the sun's disc is about 0.53° across (its
   mean angular diameter, about 32 arcminutes, from a cited solar reference), so a sun shadow's soft edge widens by
   about 9 mm per metre of gap: a few millimetres under furniture, a few centimetres from a window frame several
   metres away. The changes list at the end of the file records it.
2. **One verdict page**, picture first, plain words, whole frames, never a rule id (`verdict_page.py` or the
   `wb_pairs.py`-style page as fits a "looks" question): the three boxes on today's comparison run. The shadow's
   question asks whether the shadow looks like the shadow of furniture in a sunlit room; the join's and the
   stripes' questions are the bank's (`l7n-join`, `tf-stripes`). The bank's own `dof-contact` question text is
   updated to match the rule, through `eye_questions.py` validation.
3. **TH-50 measured** on the installed renderer: calib-lamp-bare glow on and off at several seeds and more samples
   (or the median of seeds), with the bulb at today's size; the result says whether the ratio is within 5 % and,
   if not, how much is the bulb sphere (BL-147) against noise. A measurement change to the calibration check (a
   median or more samples) is in scope if the patch's noise alone decides it.
4. **Fixes:** only for what Suhayb's answers or the measurement still fail, each small; anything bigger goes to the
   backlog. IQ4's blue wall is BL-103's, not IQ4's.
5. **Records:** BL-142, BL-143, BL-144, BL-095 with the answers and figures; the log; then P2-9's checkpoint.

## Non-goals

No new tunable from one verdict. No change to how the sun is drawn.

## Left to the builder

Which page tool fits; the seed count and samples for TH-50 (enough that the spread is well under the 5 % bar);
the solar-diameter source.
