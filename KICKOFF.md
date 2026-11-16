Paste everything below the line into Claude Code as your first message.

---

Read CLAUDE.md, docs/rnd.md, docs/decisions.md, docs/audit/*.md and
docs/requirements/requirements.md before doing anything. We are in Phase 0.
The planning chat already drafted both audits from the 7.6.1 source; your job is
to verify and finish Phase 0, not to redo the research.

Do these in order. Commit after each step with the AC or UC IDs it serves in the
message, and stop at the end for my review.

1. **Verify the audits against `vendor/`.** For every row in
   `docs/audit/sunflow-tuning.md` (G1–G13, T1–T12, D1) and every bullet in
   `docs/audit/extension-points.md`, open the cited `file:line` in `vendor/` and confirm
   it. Fix wrong line numbers in place, and add a "Verified" column (Yes / Corrected /
   Wrong). List anything the audit missed. Do not change decisions; flag them.

2. **Build SH3D from source.** Build `vendor/SweetHome3D-7.6.1-src` with its Ant
   script on JDK 11. Record exact commands, and any fixes, in CLAUDE.md's Commands
   table. Never edit vendor files; if the build needs changes, tell me.

3. **Draft the scene contract.** Write `docs/scene-contract.md` and
   `schema/sh3d_render.schema.json`: glTF features and KHR extensions used, the
   `SH3D_render` fields (sun, sky, ground, area lights, lens and DOF, quality preset,
   SH3D object ids), units and axes, how each G rule shows up in the export, and the
   light-power conversion with its calibration plan (T1, T2, T3). Cite AC IDs that test
   each part.

4. **Requirements gaps.** Read the workbook view (`requirements.md`). Write
   `docs/requirements/review.md` listing: criteria that cannot be tested as written,
   thresholds you think are wrong, and missing use cases. Do not edit the .xlsx; I own it.

5. **Propose, don't build, the plugin skeleton.** In `docs/decisions.md`, propose the
   Gradle layout for `plugin/` (Java 11 target, compile-only dependency on the
   `SweetHome3D.jar` from my install), the action name and menu, the `exporter` class
   list mapped to G rules, and `ApplicationPlugin.properties` with
   `applicationMinimumVersion=7.4`. Wait for my OK.

Rules: never edit `vendor/`; ask before installing anything system-wide; small
commits; findings go in docs. End with a short summary and open questions.
