# Phase 1 Plan 2 (exporter): deferred items and carries

Extracted from the execution ledger when Plan 2 finished (branch phase1-exporter), so findings that
were deliberately deferred survive the scratch workspace. Rulings and implementation choices are in
`docs/decisions.md` (Plan 2 sections); measurements in `docs/phase1-log.md` (M2); the format in
`docs/scene-contract.md`. Only items still open are listed; carries that a later task closed are left out.

## Carries to later plans

- Carry to Plan 3: the GPU Photo dialog needs a cancel hook and progress from `SceneExporter`.
- Carry to Plan 3: one `ExportConfig` path — `LightUnits` loads its own static copy (plan-mandated signatures); a load failure surfaces as `ExceptionInInitializerError` then `NoClassDefFoundError`. Pass one config in.
- Carry to Plan 3: `source.homeVersion` is `Home.CURRENT_VERSION` inlined at compile time (7400 everywhere); read it at run time (`Home.class.getField(...)`) when the code is next touched.
- Carry to Plan 3 (Export Render Scene… UX): no progress feedback and repeated clicks queue exports, each holding a clone; failures before the export thread (snapshot, chooser, options) get no dialog; `mkdirs` of the exports root runs on the EDT (the chooser needs the folder to preselect it; still true after the Step 4 fix); a failed export leaves the empty `<home>-<ts>` folder the action created.
- Carry to Phase 2 / renderer: fields the Phase 1 renderer ignores — material `doubleSided`, the glTF `KHR_lights_punctual` lights (it reads `lights.point[]`), `sky.groundAlbedo`, `sun.tint`/`gain`, JPEG alpha on a BLEND material; the renderer takes luminous efficacy from its own tunables copy, not the JSON's `lights.calibration`.
- Carry to Phase 2: draft renders show fireflies (Modern Flat) and a clipped sunlit window (Tiny flat) — exposure and firefly clamping.
- Carry to Phase 3 (UC-22): `.glb` keeps vertices left unreferenced by G6 (~83 bytes per triangle); LuxCore load time 52 s on Alps Hotel.
- Note: `thresholds.json` labels TH-11 "elevation, rad" while it is applied to sin(elevation) (already in `docs/requirements/review.md`).
- Note for Suhayb's Step 4: `docs/phase1-log.md` M2 hands-on checklist (install the `.sh3p`, Tools → Export Render Scene… on his own home with the 3D view open, watch the heap, re-export (a new folder each time since the Step 4 fix), cancel the chooser once, a home with textured furniture, render with the CLI, look at the four golden images).

## Final-review triage (what goes where)

- Final review (whole branch): no deferred item must be fixed before merge. Task 7 Minor 1 (homeVersion) → Plan 3 carry above; Task 7 Minor 3 (failed export deletes an old package) is resolved by the Step 4 fix (17 Nov: every export gets its own new folder, so the action never exports into an existing package; only the empty-folder leftover stays in the Plan 3 carry); Task 8 Minor 2 (`m2_check.py` robustness) stays deferred (dev tool, fails non-zero); Task 4 Minor 7 (short `PR:`/`APR:` method citations, abbreviations defined with the full path in each class comment) accepted as is.
- Set aside by the final reviewer (ruling R17 in the ledger): CULL_NONE shapes on mirrored models keep SH3D parity (winding not reversed while normals are); temp `sunroom-glb-*.bin` or a partial `scene.glb` can be left if SH3D quits mid-export (daemon thread) — rare.

## Deferred minor findings (per task)

- Task 1: `WindowsRunnerTest` counts Shape3D nodes, which may pass on empty shapes — assert `numGeometries() > 0`.
- Task 1: the integrationTest block re-derives the thresholds path though a `thresholdsJson` val exists.
- Task 1: `windows_test.sh --select` simple-name lookup also matches main classes; its regex admits a backslash.
- Task 2: no test of delete-on-failure of a partly written target, nor of the `copied != binLength` guard.
- Task 2: `JsonWriter` writes lone surrogates raw (they become `?` through a UTF-8 writer).
- Task 2: `AxisConvention.toContract` yields `-0.0` for z == 0 (valid JSON; may affect string comparisons).
- Task 2: `GlbWriterTest` NPE / odd path when `sunroom.*` properties are absent outside Gradle; `addPointLight` with `"type": null`; duplicated catch blocks in the `GlbWriter` constructor.
- Task 3: the back-face flip test name implies an order it cannot prove; no combined rotation × non-uniform scale × mirror closed-mesh property test; private `isFinite` duplicates `Double.isFinite`; the `Triangle` hash is recomputed per call; the dedupe index precondition is undocumented.
- Task 4: `GeometryExtractor` class comment says "in SH3D's order" though guards run before G7/G6; comment on non-OBJECT_LINEAR generation is inexact; a test comment on unreferenced zero normals holds only for the per-corner path; G10 counters untested; Review Focus 2 end-to-end tests use axis-aligned normals only (a 45° wedge would discriminate); per-vertex `double[3]` allocation in `toContract`; duplicated winding helper in two tests.
- Task 5: `TextureEmbedder` decodes before trying the original-bytes path; full PNG decode just to scan alpha; latent NPE on a null `ColorModel` in `copyToBufferedImage`; the IOR `toString`/`parse` digit hack is untested and redundant; one-sided transparency clamp (NaN passes); the G4 kind list is duplicated in `MaterialMapper` and `MaterialInput`; untested corners (lighting off + t > 0 + Material; textured + no Material + t > 0).
- Task 6: `localDateTime` can be an hour off in a DST spring-forward gap (format `cameraTime` in UTC); the AC-18-1 WSL test checks the fake's level elevation, the real level path is untested on Windows; straight-up pitch untested; the spherical `{1025, 512}` test literal depends on TH-25; malformed `<code>` javadoc copied from vendor; duplicated test helpers; ground albedo tagged AC-12-1 while contract §7 lists AC-10-2; WSL RED was compile-only.
- Task 7: `doubleSided` (R4), texture-cache reuse and `G8.texturesNotEmbedded` not exercised end to end; `ground.textured` (= a ground texture is set) can disagree with the `.glb` (embed failure, background image); items with no geometry are listed with `nodes: []` (recorded in decisions.md, untested); duplicated `map`/`list` and EDT-snapshot test helpers; `windows_test.sh` never removes stale test packages; `PackageCheck` is one-directional (an orphan `extras.sh3d` node passes).
- Task 8: `m2_check.py` — a validator crash gives a traceback instead of the report, it passes with zero scenes under `--no-export`, the render kill matches any process whose command line holds the JSON path and swallows `taskkill` failures, the renderer's exit code is unchecked on `done`; the kill path with a non-ASCII marker (`m2-jöb Ω 1`) is unexercised; `GoldenExportWinTest` rethrows the cause as `Exception` (an `Error` becomes `ClassCastException`); `MappedGlb` repeats `Glb` header parsing without chunk-type checks; no assertion that item nodes carry no translation/matrix/scale; `glbMB` is MiB labelled MB; `windows_test.sh` reports any exit 137 as a timeout and the 137 path is not exercised end to end; the heap peak counts uncollected garbage (no stable lower bound).
- Task 9 (Step 4 folder fix): `createExportFolder` uses `Files.createDirectory`, so a chosen parent that does not exist (e.g. a typed folder name, if the Windows chooser ever returns one) gives an error dialog instead of being created — add `Files.createDirectories(parent)` first; the suffix loop has no upper bound; `SceneExporter.export` itself still replaces a package and deletes its files on failure when a caller passes an existing folder (only the menu action is safe); decisions.md's "Implementation choices (Tasks 3–8)" heading now also holds the Task 9 row, which quotes a phrase found nowhere else; the chooser title wording is clumsy; the phase1-log Step 4 checklist heading does not say items 1–5 were done on 17 Nov; `aHomeNeverSavedIsCalledHome` also tests the `-2` suffix, and a missing parent is untested.
- Task 8: commit hygiene — 039e514 mixes the timeout and the Gradle hints with no AC/G id; 296ead3 bundles R14 and R15; 2dc3e08's subject names G11 though the change is contract §7 ground albedo.
- Docs: the contract §5 glass row ("Untextured, t > 0") has no pointer to the §12 note on SH3D-textured shapes whose texture cannot be shown.

## Parked

- Parked — CLAUDE.md "Export golden scenes (M2)" row does not describe the Review Focus 1 export and render that `m2_check.py` now runs (`SceneExporterWinTest`, `build/test-packages/jöb Ω 1/`, job folder `m2-jöb Ω 1`); the command in the row still works. Found by the last scoped re-review, after the single final fix wave; a one-line edit for the next change to CLAUDE.md.
- Expected noise: the `JoglPipeline` "illegal reflective access" warning in the Windows `console.log` comes from SH3D's runtime.
