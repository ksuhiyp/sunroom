# Phase 2 Plan 9, part 3: the settings review (BL-135) and the wall cap (BL-130): Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Status:** written 6 Dec 2026 from the approved design; **approved by Suhayb 6 Dec 2026** (with the second views added at his request, spec §5.3). Execution: subagent-driven,
own branch `phase2-plan9-settings-review` in a worktree (memory: plan execution preference, worktree setup: symlink the
4 ignored dirs and `golden/local-scenes.json`, own `render-core/.venv`), merged into main only on his OK. P2-9 is not
done after this part: no roadmap checkpoint at its end (CLAUDE.md Workflow), only the records task.

**Goal:** every renderer setting has a group and a source in one ledger; every setting fitted to a few scenes is rendered
at its default on the pack and on homes it was not fitted on, and kept only by rule A; then BL-130's wall cap and one
recalibration, giving the base the rest of P2-9 starts from.

**Architecture:** Code constants move into `config/tunables.json` (renderer 0.8.2, renders exactly as 0.8.1).
`config/settings-ledger.json` holds one record per setting, checked by a stdlib-only `plugin/tools/settings_ledger.py`
in the Gradle `check` and the pytest suite. The renderer CLI gains `--tunables FILE` and `--seed N` (tools only);
`compare.py` passes them through and records them in the run folder, so its marks are computed with the run's own
settings. `plugin/tools/settings_review.py` runs the baseline and one comparison run per fitted family, judges each by
marks and ΔE2000, writes a blind pair bank for `verdict_page.py` (a new `settings` mode), applies the verdicts, and runs
the cap-only and interaction runs. The wall cap is `materials.albedoCap` (shipped off at 1.0 in 0.8.2, on at 0.85 in
0.9.0).

**Tech Stack:** Python 3.13 (`render-core/.venv`: numpy, Pillow, pyluxcore, `sunroom_render`), stdlib-only Python for
the ledger check (repo `.venv`), Java 11 windowsTest (JUnit 5) for the review homes, plain JS (`node --test`) for the
page's third answer.

**Spec:** `docs/superpowers/specs/2026-12-06-phase2-plan9-settings-review-design.md` (approved 6 Dec 2026, `b42335e`; amended the same day with each off-pack home's second view, §5.3).

## Global Constraints

- No protocol change; plugin 0.4.0 and `GpuPhotoController.MIN_RENDERER` "0.8.0" stay; the gate's `gate_check.MIN_RENDERER` "0.8.1" stays. Renderer 0.8.2 is tools-only and renders exactly as 0.8.1; the new defaults ship as renderer 0.9.0; plugin 0.4.1 only if an export-side value changes (only `lightUnits.kCeilingFactor` can, §6).
- Out of the review (group 5, listed, never rendered off): `checks.*`, `client.*`, `alignment.*`, `config/thresholds.json`.
- No re-fitting: a value that changes gets a source (physics, photography, LuxCore 2.10's default, or measured on the whole pack and the off-pack homes), never "looked better on one case" (spec §1 anti-goals).
- A feature a requirement asks for stays (`lamps.glow`, AC-11-4; the painted sky, AC-12-3): `kept-feature`; only its numbers are reviewed.
- Suhayb's picture questions: blind pairs, plain words, no rule id and no setting name, `eye_questions.PLAIN_BANNED` applies; the pair question is exactly "Which picture looks more like a real room?"; third answer "They look the same".
- The visible threshold: a pair is asked only when at least 1 % of the frame's pixels differ by more than ΔE2000 3 in the two `final.png` (raised only by Task 11's seed check).
- Rule A (spec §4): a fitted setting goes to its default unless, at its default, at least two **homes** (home files, identified by `case.json`'s `homeSha256`) show a defect and at least one of them is not in its `fittedOn`; `fittedOn` null means every pack home.
- The pack (`config/gate-criteria.json` `pack`, 18 cases) is unchanged; off-pack homes are review homes only and stay out of `tone.referenceLuminance`.
- Review runs write only under `%LOCALAPPDATA%\Sunroom\compare\settings-<yyyyMMdd-HHmmss>\` and `compare\<time>-<tag>\`; never `jobs\`.
- Test names carry BL-135 (`test_BL_135_...`), plus AC-41-2 for the pairs and AC-11-4 / AC-12-3 where a feature is kept; run pytest from the repo root, select with `-k` (memory: pytest node ids).
- Every non-obvious choice goes into `docs/decisions.md` (date, decision, why, alternatives); hard rule 6 (light power converts only in `LightUnits`) holds: the review scales package copies, never the exporter.

## Review Focus

1. **A mistyped override key** (`"lamps.bulbMeshRadiusFactr"`) must stop the run with the key named; silently rendering today's value would make the "default" run equal the baseline and drop the setting for no defect. Tests in Task 3 and Task 7.
2. **Tone-stage settings judged on re-toned images**: `compare.py --summary` and the pair page re-tone with the repo's tunables, which would undo a `tone.*` default. The summary merges the run's recorded override, and the pair sides are the renderers' own `final.png`. Tests in Task 4 and Task 9.
3. **A run cut short** (GPU crash, Windows asleep, a case that failed to render): a family whose run is incomplete or whose case failed is reported "incomplete" for that home and decided on nothing; resuming reruns only that family. Tests in Task 7 and Task 8.
4. **A home seen through several cases** (Example7's ten, a home's day and night case, Small-flat-35mq being the pack's `tiny-flat-35m2` file): defects count per home by `homeSha256`, never per case, so ten Example7 flips are one home. Test in Task 8.
5. **An export-side default** (`sky.textureGain`): the package copy changes only `environment.sky.texture.gain`, keeps the `.glb` and `case.json` byte-identical, and never writes into the source packages. Test in Task 7.

---

## File structure

| File | Responsibility |
| --- | --- |
| `config/tunables.json` (modify) | New blocks `materials`, `skyLayers`, `whitePoint`, `sceneLoader`, keys `render.sobolBucketSize`, `lamps.insideGlassMin`, `lamps.openShadeMissMin`, `materials.albedoCap` |
| `config/settings-ledger.json` (create) | One record per setting (spec §3 fields plus `family`, `scope`) |
| `plugin/tools/settings_ledger.py` (create) | Stdlib-only ledger check: coverage of tunables leaves and module-level numeric constants (AST), record fields |
| `render-core/sunroom_render/config.py` (modify) | `merge_overrides` |
| `render-core/sunroom_render/__main__.py`, `engine.py` (modify) | `render --tunables FILE --seed N` |
| `render-core/sunroom_render/materials.py` (modify) | The wall cap |
| `plugin/tools/compare.py` (modify) | `--tunables`, `--seed`, `--tag`, `--cases-root`; summary merges the run's override |
| `plugin/src/windowsTest/java/sh3dgpu/compare/ComparisonCases.java`, `ComparisonWinTest.java`, `ComparisonCasesWinTest.java` (modify), `ReviewView.java` (create) | Review homes and their second views |
| `plugin/tools/delta_e.py` (create) | CIEDE2000 and the visible share |
| `plugin/tools/settings_review.py` (create) | `init`, `run`, `judge`, `pairs`, `answers`, `apply` |
| `plugin/tools/eye_questions.py`, `verdict_page.py`, `verdict_page.js` (modify) | Bank `mode: "settings"`, answer `same` |
| `plugin/tools/test_settings_ledger.py`, `test_settings_review.py`, `test_delta_e.py` (create); `test_compare.py`, `test_verdict_page.py`, `test_verdict_page_js.mjs`, `render-core/tests/test_config.py`, `test_materials.py`, `test_engine.py` (modify) | Tests |
| `plugin/build.gradle.kts`, `plugin/tools/gate_check.py` (modify) | `checkSettingsLedger` in `check`; new test files in `PYTEST_FILES` |

---

### Task 1: Code constants into `config/tunables.json` (no change in any image)

**Files:**
- Modify: `config/tunables.json`; `render-core/sunroom_render/{engine,materials,sky_layers,white_point,scene_loader,lamps}.py`
- Test: `render-core/tests/test_config.py`, plus the existing module tests

**Interfaces:**
- Produces (Task 2 records them; later tasks override them): `materials.dielectricF0` 0.04, `materials.specularExponent` 0.5, `materials.specularDivisor` 2.0; `skyLayers.settleRadius_px` 7, `.settleFloor` 0.05, `.settleEdge` 0.25, `.settleNear` 0.9, `.settleNoise` 0.005, `.rebaseRadius_px` 3, `.sunMargin_px` 2; `whitePoint.covered` 0.5, `.topPercentile` 99, `.fade` 2; `sceneLoader.reversedCopyOffset_m` 1e-4; `lamps.insideGlassMin` 0.50, `lamps.openShadeMissMin` 0.10; `render.sobolBucketSize` 1.

- [ ] **Step 1:** Read every module of `render-core/sunroom_render/` and list each module-level number and each literal written into a LuxCore property (`engine.py`'s `sampler.sobol.bucketsize`, the `path.pathdepth.*` from the preset). Confirm the list above; a setting found beyond it is added to it, a standard (`SRGB_GAMMA`, `SKY_TEXTURE_GAMMA`: IEC 61966-2-1, glTF) or pure numeric (epsilons, search tolerances, Krystek constants, glb magic, dither seed, ids, notes) stays in code and is a group 1 or 5 record in Task 2.
- [ ] **Step 2: Failing test** `test_BL_135_moved_constants_are_tunables` in `test_config.py`: `load_config().tunables` has every key of Interfaces with the value listed, and the old names (`white_point._FADE`, `sky_layers.SETTLE_FLOOR`, `materials.DIELECTRIC_F0`, ...) no longer exist (`hasattr` False). Run `render-core/.venv/bin/pytest -q render-core/tests -k BL_135`: FAIL.
- [ ] **Step 3:** Add the keys; each module reads them from the `tunables` dict its function already receives; where a function receives none, add a `tunables: dict` parameter and pass it from the caller (the engine holds `config.tunables`). No value changes.
- [ ] **Step 4:** `render-core/.venv/bin/pytest -q render-core/tests plugin/tools/test_compare.py plugin/tools/test_look_pages.py plugin/tools/test_lamp_views.py`: all pass, the same count as on main plus the new test.
- [ ] **Step 5: Commit** `Renderer: code constants into tunables.json at their values (BL-135)`.

### Task 2: The settings ledger and its check

**Files:**
- Create: `config/settings-ledger.json`, `plugin/tools/settings_ledger.py`, `plugin/tools/test_settings_ledger.py`
- Modify: `plugin/build.gradle.kts` (task `checkSettingsLedger`, `tasks.check` depends on it), `plugin/tools/gate_check.py` (`PYTEST_FILES` += `test_settings_ledger.py`, `test_settings_review.py`, `test_delta_e.py`), `docs/decisions.md`

**Interfaces:**
- Produces:
  - Record (spec §3): `key`, `where` (`"tunables"` or `"code:sunroom_render.<module>.<NAME>"`), `side` (`render`|`export`), `group` 1–5, `value`, `default`, `defaultSource`, `source`, `fittedOn` (list of home ids from `golden/scenes.json` / `golden/local-scenes.json`, or null), `test` (`off-run`|`none`), `verdict` (null|`kept`|`dropped`|`kept-feature`), `evidence`; group-4 records also `family` (string) and `scope` (`all`|`day`|`night`).
  - `settings_ledger.load(path) -> list[dict]`; `settings_ledger.problems(ledger: list[dict], tunables: dict, package_dir: Path) -> list[str]` (empty when valid); CLI `python plugin/tools/settings_ledger.py [--ledger F] [--tunables F]`, exit 1 printing one problem per line.
  - A record's `key` covers every tunables leaf equal to it or under it as a dotted prefix (`checks` covers all of `checks.*`; `sky.elevationFactors` covers its table).

- [ ] **Step 1: Failing tests** in `test_settings_ledger.py`: `test_BL_135_every_tunable_leaf_has_one_record` (a tunables dict with a leaf no record covers → a problem naming it; a leaf two records cover → a problem); `test_BL_135_every_module_number_has_a_record` (a temporary package dir with `X = 3` and `_Y = -1e-4` at module level and no record → two problems; strings, `None`, names inside functions ignored); `test_BL_135_code_record_must_exist` (a `code:` record whose name is gone → a problem); `test_BL_135_group4_needs_default_source_fitted_family_scope`; `test_BL_135_every_record_has_a_source`; `test_BL_135_repo_ledger_is_valid` (the real files: `problems(...) == []`). Run `.venv/bin/python -m pytest -q plugin/tools/test_settings_ledger.py`: FAIL.
- [ ] **Step 2:** Implement `settings_ledger.py` with `json`, `ast`, `pathlib` only (module-level `Assign`/`AnnAssign` whose value is a number `Constant`, a `UnaryOp` on one, or a tuple of them).
- [ ] **Step 3: Write the ledger.** For each setting, its source from `docs/decisions.md`, `docs/scene-contract.md`, `docs/phase2-log.md` or `vendor/...:LINE`; a setting whose docs give no source is group 4 (spec §3). Start from the spec's first sort; `sky.elevationFactors`/`twilightFactors` go to group 1 on their sources (LuxCore's sky model, USNO Circular 171) if the docs confirm them. `fittedOn` lists the homes the decision row names; none named → null. `default` and `defaultSource` for every group-4 record by the spec's order (LuxCore 2.10's default, names checked in the installed `pyluxcore` `.so` with `strings | grep`; else the code path off; else a source outside the pack; else the builder's plainest value, `defaultSource` saying "builder's call"). Pinned by the spec: `roughnessFloor` 0; `render.radianceClampNight` = `render.radianceClamp` (90000); `render.nightSampleFactor` 1; sky bounce off (`tone.skyBounceMoveMax` 0, same family as `tone.skyBounceDuvMax` and `whitePoint.fade`); `lamps.bulbMeshRadiusFactor` large enough that every mesh a light sits on glows (1e9); `lamps.sitsOnGlows` 0. Families (one off-run each): `roughness-floor`; `sky-texture-gain` (export side); `night-clamp` (night); `night-samples` (night); `sky-bounce` (day); `albedo-floor`; `direct-light-floor` (with `whitePoint.topPercentile`); `meter-min-share`; `neutral-albedo-ratio`; `bulb-mesh-radius`; `sits-on-glows`; `bulb-fraction`; `lamp-classes` (`bareMissMin`, `coverGlassMin`, `insideGlassMin`, `openShadeMissMin`); `sky-settle` (the `skyLayers.settle*` keys). `lamps.glow` and the painted sky: `kept-feature`. `materials.albedoCap` is not added yet (Task 10).
- [ ] **Step 4:** Gradle `checkSettingsLedger` (Exec, the repo `.venv/bin/python`, the `require` hint as `validateTestPackages` has); `tasks.check { dependsOn(checkSettingsLedger) }`. Decisions row (G5): "No new setting from one verdict on one scene: every tunable has a ledger record with a source; a group-4 value must pass rule A (BL-135, 6 Dec 2026)".
- [ ] **Step 5:** `.venv/bin/python -m pytest -q plugin/tools/test_settings_ledger.py` passes; `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew checkSettingsLedger` passes; adding a dummy key to a scratch copy of tunables makes the CLI exit 1 naming it.
- [ ] **Step 6: Commit** `Settings ledger: every setting with its group and source, checked in the build (BL-135)`.

### Task 3: Renderer `--tunables FILE` and `--seed N` (0.8.2)

**Files:**
- Modify: `render-core/sunroom_render/config.py`, `__main__.py`, `engine.py`, `__init__.py`, `render-core/pyproject.toml`
- Test: `render-core/tests/test_config.py`, `test_engine.py`, `test_protocol.py` (`RENDERER_VERSION = "0.8.2"`)

**Interfaces:**
- Produces:
  - `config.merge_overrides(tunables: dict, overrides: dict[str, object]) -> dict` — a new dict; each dotted key must name an existing key, its value the same type (int and float interchangeable; a dict replaces a dict); else `ValueError` naming the key. `{}` returns an equal dict.
  - CLI: `render JSON ... [--tunables FILE] [--seed N]`; `--tunables` reads a JSON object of dotted keys; a bad file or key → argparse error, exit 2, the key named. `--seed` (0 ≤ N < 2³²) sets LuxCore `renderengine.seed` on the job (`RenderRequest.seed: int | None = None`, applied where `RenderJob._settings` builds the render config; denoise_check.py's `work` shows the property). Both apply to this process only; the protocol cannot ask for them, and `render` builds one job per process, so `scene_cache` is untouched (recorded in decisions.md: the spec's fingerprint clause is moot for a one-job process).
  - `renderer.log` records the overrides and seed when given.

- [ ] **Step 1: Failing tests:** `test_BL_135_merge_overrides_sets_nested_key`, `test_BL_135_merge_overrides_rejects_unknown_key` (`"lamps.bulbMeshRadiusFactr"` → ValueError mentioning it), `test_BL_135_merge_overrides_rejects_type_change` (a number for `presets.draft`), `test_BL_135_merge_leaves_input_unchanged`; in `test_engine.py`, `test_BL_135_cli_bad_override_exits_2` (`main(["render", pkg, "--tunables", bad])` raises `SystemExit(2)`, stderr names the key) and `test_BL_135_seed_reaches_render_config` (the job's properties hold `renderengine.seed` = 7 with `--seed 7`, none without). Run with `-k BL_135`: FAIL.
- [ ] **Step 2:** Implement; bump `__version__` and `pyproject.toml` to 0.8.2, `RENDERER_VERSION` in `test_protocol.py`.
- [ ] **Step 3:** The full WSL suite (Task 1 Step 4's command) passes.
- [ ] **Step 4: Commit** `Renderer 0.8.2: render --tunables and --seed, tools only (BL-135)`.

### Task 4: `compare.py` runs with a run's own settings

**Files:**
- Modify: `plugin/tools/compare.py`; Test: `plugin/tools/test_compare.py`

**Interfaces:**
- Consumes: Task 3's CLI flags; `config.merge_overrides`.
- Produces: `compare.py [--cases-root DIR] [--tunables FILE] [--seed N] [--tag WORD] ...`: cases read from `DIR` (default `CASES`); every render (glow on, off, dark) gets `--tunables <Windows path of the run's copy>` and `--seed N`; the run folder is `compare\<time>-<tag>\` and holds `tunables-override.json` (the overrides, `{}` when none) and `seed.json` (`{"seed": N|null}`); `report.json` gains `tunablesOverride` and `seed`. `--summary RUN` merges `RUN/tunables-override.json` over the repo tunables before measuring and adds `"tunablesOverride"` to its JSON. `renderer_command(renderer, scene, preset, glow="on", tunables=None, seed=None) -> list[str]`.

- [ ] **Step 1: Failing tests:** `test_BL_135_renderer_command_passes_tunables_and_seed`; `test_BL_135_run_folder_records_override` (with a fake `render_on_windows`); `test_BL_135_summary_uses_run_override` (a run folder whose override sets `tone.key` 0.09: `look_summary` receives the merged tunables, asserted by monkeypatching `look_summary`); `test_BL_135_summary_without_override_unchanged`. Run `render-core/.venv/bin/pytest -q plugin/tools/test_compare.py -k BL_135`: FAIL.
- [ ] **Step 2:** Implement. **Step 3:** `test_compare.py` passes whole. **Step 4: Commit** `compare.py: --tunables, --seed, --tag, --cases-root; marks with the run's own settings (BL-135)`.

### Task 5: The review homes

**Files:**
- Create: `plugin/src/windowsTest/java/sh3dgpu/compare/ReviewView.java`
- Modify: `plugin/src/windowsTest/java/sh3dgpu/compare/ComparisonCases.java`, `ComparisonWinTest.java`, `ComparisonCasesWinTest.java`; `golden/README.md`; `docs/decisions.md` (the second-view rule, Suhayb 6 Dec)

**Interfaces:**
- Produces: `ComparisonCases.review(Path goldenDir) -> List<Case>`: `bedroom`, `factory-house`, `modern-office` (variant `DAY`, own camera) and each one's `-night` (`NIGHT`, ceiling `null`, as `example7-night`), then each one's `-view2` and `-view2-night` (the same variants, camera from `ReviewView`), then every `local-scenes.json` entry with `"review": true` the same way (four cases each);
- Produces: `ReviewView.camera(Home home) -> Camera` (new class beside `ComparisonCases`; model classes only, no Java 3D), the spec §5.3 rule, deterministic: rooms on the stored camera's level with floor area ≥ 4 m²; the largest that does not contain the stored camera's (x, y) (none: the stored camera's own room); its polygon side with the most window width (each `HomeDoorOrWindow` whose centre lies within half its depth + 20 cm of the side counts its width; tie or no window: the longest side, then the first in point order); from that side's midpoint, along the inward normal to the far boundary (distance L), the camera at 0.85 L, facing the side's midpoint, pitch 0, z = level elevation + 160 cm, field of view the stored camera's; if that point lies inside the footprint of a visible piece spanning 160 cm, it moves toward the side in 10 cm steps until clear. `case.json` gains `view: {"rule": "review-view2", "room", "x_cm", "y_cm", "z_cm", "yaw", "pitch", "fov"}`.
- Also: `all()` skips local entries with `"review": true`. `ComparisonWinTest` with `-Dsunroom.compare.review=true` exports `review()` only, with no SunFlow and no YafaRay render (`sunflowNote` and `yafarayNote` "review home: no reference (sunroom.compare.review)"; `compare.py` already renders a case with no reference).

- [ ] **Step 1: Failing tests** `test_BL_135_review_view_rule` in `ComparisonCasesWinTest`, on a hand-made `Home`: room A (0,0)–(400,300) holding the stored camera at (200,150), room B (400,0)–(1000,500), a window 120 cm wide, 20 cm deep, centred at (700,500) → camera at x 700, y 75, z 160, looking toward +y in plan, pitch 0; a wardrobe (0.6 × 2 m footprint, 200 cm tall) over (700,75) → y moves to the first clear 10 cm step toward the window; no window → the longest side; one room only → the camera's own room. `test_BL_135_review_cases`: `review()` ids are exactly `bedroom, bedroom-night, factory-house, factory-house-night, modern-office, modern-office-night, bedroom-view2, bedroom-view2-night, factory-house-view2, factory-house-view2-night, modern-office-view2, modern-office-view2-night` (plus review local entries), each with its `golden/scenes.json` SHA-256; none is in `all()`; `all()` is unchanged (18 ids with `rent-A9`). Run `plugin/tools/windows_test.sh --select ComparisonCasesWinTest`: FAIL.
- [ ] **Step 2:** Implement; the review flag's branch in `ComparisonWinTest` asserts the two notes in `case.json`.
- [ ] **Step 3: Small-flat-35mq.** Its 4 Dec job's home name matches the pack's `tiny-flat-35m2` (`Small-flat-35mq.sh3d`, SHA-256 `248f2453…`). Ask Suhayb for the path of the home he rendered (batched with the next question to him if he is away); hash it. Equal → it is the pack home (spec §4: a home is a home file), not added; record in decisions.md that the review has three off-pack homes. Different → `freeze_home.py freeze SOURCE --id small-flat-35mq`, then add `"review": true` to its entry.
- [ ] **Step 4:** `python3 golden/fetch.py --all` (files checked); `windows_test.sh --select ComparisonCasesWinTest` passes; `windows_test.sh --select ComparisonWinTest -Dsunroom.compare.review=true` writes twelve case folders with packages (inspect one `-view2` `case.json`: its `view` block). Claude looks once at each `-view2` frame after the first baseline render and records in decisions.md what it shows; a view is never moved for how it looks, only if the camera is outside the home (then the rule has a bug: fix the rule, not the view).
- [ ] **Step 5: Commit** `Comparison: review homes outside the pack, no references (BL-135)`.

### Task 6: ΔE2000 and the visible share

**Files:**
- Create: `plugin/tools/delta_e.py`, `plugin/tools/test_delta_e.py`

**Interfaces:**
- Consumes: `sunroom_render.colorimetry.lab_from_rgb` (linear Rec. 709 → CIELAB D65), `compare.lin`.
- Produces: `ciede2000(lab1: np.ndarray, lab2: np.ndarray) -> np.ndarray` (shape `(...,)`, kL = kC = kH = 1); `visible_share(png_a: Path, png_b: Path, threshold: float = 3.0) -> float` (share of pixels with ΔE00 > threshold; `ValueError` when sizes differ).

- [ ] **Step 1: Failing tests:** `test_BL_135_ciede2000_sharma_pairs` with Sharma, Wu & Dalal (2005) Table 1 pairs, to 4 decimals: (50, 2.6772, −79.7751) vs (50, 0, −82.7485) → 2.0425; (50, 3.1571, −77.2803) vs (50, 0, −82.7485) → 2.8615; (50, 0, 0) vs (50, −1, 2) → 2.3669; (50, 2.5, 0) vs (73, 25, −18) → 27.1492; (60.2574, −34.0099, 36.2677) vs (60.4626, −34.1751, 39.4387) → 1.2644 (add the other 29 pairs of the table if the paper is at hand); `test_BL_135_ciede2000_symmetric_and_zero`; `test_BL_135_visible_share` (two 10 × 10 PNGs differing in 3 pixels by a large colour step → 0.03; identical → 0; different sizes → ValueError). Run `render-core/.venv/bin/pytest -q plugin/tools/test_delta_e.py`: FAIL.
- [ ] **Step 2:** Implement with numpy only. **Step 3:** passes. **Step 4: Commit** `delta_e: CIEDE2000 and the visible share of two renders (BL-135)`.

### Task 7: `settings_review.py init` and `run`

**Files:**
- Create: `plugin/tools/settings_review.py`, `plugin/tools/test_settings_review.py`

**Interfaces:**
- Consumes: `settings_ledger.load`; `compare.py` CLI (Task 4); `compare.wsl_path`, `windows_path`.
- Produces:
  - Review folder `F` = `compare\settings-<time>\`: `packages\<case>\` (copied case folders), `overrides\<family>.json`, `packages-<family>\` (export-side families only), `review.json`.
  - `init [--folder F] SOURCE` — copies every `SOURCE/<case>/` (package, `.glb`, `case.json`) into `F/packages/`; creates `F` when absent; prints `F`. Run once for the pack's export and once for the review export.
  - `run --folder F [--families A,B] [--extra NAME=FILE]` — the baseline (no override), `seed` (baseline with `--seed 7`), then each group-4 family of the ledger (its records' `default`s as one override file), and each `--extra` (a named override file); each as `compare.py --cases-root <packages> --cases <scope's cases> --tunables <file> --tag settings-<name>` then `compare.py --summary RUN [--previous <baseline RUN>]` into `F/runs/<name>.summary.json`. A family's scope picks cases by the package's `environment.sun.enabled` (`night`: off, `day`: on). Export-side family `sky-texture-gain`: `package_copy(src: Path, dst: Path, gain: float) -> None` writes `packages-<family>/` with only `environment.sky.texture.gain` changed (cases without a sky texture are left out of its scope).
  - `review.json`: `{"runs": {name: {"run": <wsl path>, "status": "complete"|"incomplete", "failedCases": [...], "override": {...}, "cases": [...]}}, ...}`; a run is `complete` only when `compare.py` printed its JSON and every case of its scope has `gpu/final.png`. Resuming skips complete runs and reruns the rest.
  - Before a family runs, every override key is checked with `config.merge_overrides` against the repo tunables (Review Focus 1); an override equal to today's value is an error ("default equals today: nothing to test"); an empty override file is allowed only for an `--extra` run (Task 14's base run).

- [ ] **Step 1: Failing tests** (a fake `compare` runner records argv and writes fake run folders): `test_BL_135_run_order_baseline_seed_families`; `test_BL_135_night_family_renders_night_cases_only`; `test_BL_135_resume_skips_complete_reruns_incomplete` (a run with a missing `final.png` reruns); `test_BL_135_bad_override_key_stops_before_render`; `test_BL_135_default_equal_to_today_is_an_error`; `test_BL_135_package_copy_changes_only_gain` (JSON differs only at that key; `.glb` and `case.json` byte-identical; source untouched). Run `render-core/.venv/bin/pytest -q plugin/tools/test_settings_review.py`: FAIL.
- [ ] **Step 2:** Implement. **Step 3:** passes. **Step 4: Commit** `settings_review: the baseline and one run per fitted family (BL-135)`.

### Task 8: `judge` and `apply` (rule A)

**Files:**
- Modify: `plugin/tools/settings_review.py`, `plugin/tools/test_settings_review.py`

**Interfaces:**
- Consumes: Task 7's `review.json` and summaries; `delta_e.visible_share`; `golden/scenes.json`, `golden/local-scenes.json` (home id by SHA-256).
- Produces:
  - `home_of(case_json: dict, homes: dict[str, str]) -> str` (by `homeSha256`).
  - `mark_defects(baseline: dict, other: dict) -> dict[str, list[str]]` — per case, the marks that pass in the baseline's `checks` and fail in the other's; plus every failing comparative mark (`noise:`, `nightW:`), which only the `--previous` summary has. A mark missing on either side is not a defect.
  - `decide(record: dict, homes: dict[str, dict], pack_homes: set[str]) -> str` — `homes[h] = {"marks": [...], "pick": "today"|"default"|"same"|"none"|None, "incomplete": bool}`; returns `kept` (≥ 2 defect homes, one ∉ `fittedOn`, null meaning `pack_homes`), `conflict` (not kept, ≥ 2 homes with mark defects), `incomplete` (not kept and a home is incomplete), `needs-picks` (not decided and a non-fitted home has a (day or night) group with a visible case and no pick; a home's views share their group's pick), else `dropped`. A defect home: a mark defect or pick `today`.
  - `judge --folder F [--baseline NAME]` — writes `review.json` `judged[family]`: per case `share` (Task 11's threshold), marks, home; the outcome. `--baseline cap-only` judges the interaction run against the cap-only run, first writing `F/runs/interaction.vs-cap-only.summary.json` with `compare.py --summary <interaction RUN> --previous <cap-only RUN>`, so its comparative marks are against the cap-only run.
  - `apply --folder F` — writes each family's verdict and `evidence` (its run folder) into the ledger (`conflict` only once `review.json` `decisions[family]` holds Suhayb's keep or drop); writes `F/overrides/cap-only.json` (`{"materials.albedoCap": 0.85}`) and `F/overrides/interaction.json` (every dropped default plus the cap). `apply --folder F --write-tunables` writes the same values into `config/tunables.json` and the ledger's `value`s.

- [ ] **Step 1: Failing tests:** `test_BL_135_mark_flip_pass_to_fail_only` (fail→fail is no defect); `test_BL_135_comparative_noise_mark_counts`; `test_BL_135_ten_example7_cases_are_one_home`; `test_BL_135_kept_needs_two_homes_one_unfitted`; `test_BL_135_null_fitted_means_every_pack_home` (two pack homes with defects → not kept; one pack + one off-pack → kept); `test_BL_135_pick_same_or_default_is_no_defect`; `test_BL_135_conflict_when_only_fitted_homes_fail_marks`; `test_BL_135_incomplete_home_decides_nothing`; `test_BL_135_apply_writes_interaction_overrides`; `test_BL_135_kept_feature_never_dropped` (`lamps.glow`, AC-11-4). FAIL first.
- [ ] **Step 2:** Implement. **Step 3:** passes. **Step 4: Commit** `settings_review: judge by rule A, apply the verdicts (BL-135)`.

### Task 9: The blind pairs (`pairs`, `answers`, the page's `settings` mode)

**Files:**
- Modify: `plugin/tools/settings_review.py`, `eye_questions.py`, `verdict_page.py`, `verdict_page.js`; tests `test_settings_review.py`, `test_eye_questions.py`, `test_verdict_page.py`, `test_verdict_page_js.mjs`

**Interfaces:**
- Consumes: Task 8's `judged`; `verdict_page.build_verdict_page`, `pair_key`; `eye_questions.read_answers`.
- Produces:
  - `pairs --folder F [--round N] [--max 40]` — one pair per `needs-picks` (family, home, day or night) group of non-fitted homes, from its case with the largest share (so a home's second view adds no pairs; its pick counts for the group) plus, for each `conflict`, the largest-share case of each conflicting home, sorted by share, biggest first, `--max` a round. Writes `F/pairs-<N>/<family>--<case>/gpu/final.png` (today's) and `.../default/final.png` (copies), the bank `F/pairs-<N>/bank.json` (`"mode": "settings"`, `"run": "pairs-<N>"`, one picture per pair, title "Two versions of one room", one question, id `<family>--<case>`, kind `pair`, `against: "default"`, text "Which picture looks more like a real room?", one box `[0, 0, W, H]` with subject `frame`), then `verdict_page.py F/pairs-<N> --bank bank.json`.
  - Bank `mode: "settings"` in `eye_questions.validate_bank`: no rule or criterion coverage, no `subjectCheck`, every question a `pair` with `against: "default"` and no `rules`, subject `frame` allowed only here; the eye bank's validation is unchanged. `subject_check` is skipped for it.
  - `verdict_page.py` in that mode: both sides are the case folder's `gpu/final.png` and `default/final.png` as rendered (never re-toned: Review Focus 2), whole frame at 1×, no zoom, no frame strip; the page data carries `pairSame: true`; the `gpu/final.npz` presence check reads `final.png` instead.
  - `verdict_page.js`: when `pairSame`, a pair also offers `same`, labelled "They look the same".
  - `answers --folder F --round N FILE` — reads the downloaded answers (`eye_questions.read_answers(FILE, "pairs-<N>")`) and `pairs-<N>/look/verdicts-key.json`; a side equal to the key's `gpu` → `today`, the other → `default`, `same` → `same`, `cant-see`/`not-sure` → `none`; written into `review.json` `picks[family][case]`; then `judge` again.

- [ ] **Step 1: Failing tests:** `test_AC_41_2_settings_bank_validates_without_rule_coverage`; `test_AC_41_2_eye_bank_still_needs_coverage`; `test_AC_41_2_settings_pair_sides_are_rendered_pngs` (a `default/final.png` of a distinct colour appears on the side the key says, and `final.npz` is never read: none exists in the fixture); `test_AC_41_2_pair_text_is_plain` (no `PLAIN_BANNED` word, no setting key in the page data); node: `pair offers same when pairSame`, `same refused without pairSame`; `test_BL_135_pairs_order_and_max`; `test_BL_135_second_view_adds_no_pair` (`bedroom` and `bedroom-view2` both visible for one family → one pair, from the larger share; its pick decides both); `test_BL_135_answers_map_sides_to_today_default_same`. FAIL first.
- [ ] **Step 2:** Implement. **Step 3:** `render-core/.venv/bin/pytest -q plugin/tools/test_settings_review.py plugin/tools/test_eye_questions.py plugin/tools/test_verdict_page.py` and `node --test plugin/tools/test_verdict_page_js.mjs` pass. **Step 4: Commit** `Settings pairs: blind today-or-default pairs with a "look the same" answer (BL-135, AC-41-2)`.

### Task 10: The wall cap (`materials.albedoCap`, off in 0.8.2)

**Files:**
- Modify: `render-core/sunroom_render/materials.py`, `config/tunables.json` (`materials.albedoCap` 1.0), `config/settings-ledger.json` (group 1, value 1.0 until Task 13, `source` "light reflectance value of white interior paint, 0.8–0.9" with the reference the builder finds, BL-130); Test: `render-core/tests/test_materials.py`

**Interfaces:**
- Produces: in `material_props`, for an opaque material (not glass, mirror or unlit), factor `f = min(1, cap / m)`: `m` = max channel of the base colour, or for a textured one max channel of `texel_peak(image) × baseColorFactor`; the colour is multiplied by `f` (hue kept), a texture through the existing `_scale` texture; applied before the coat compensation (`_under_the_coat`). Cap 1.0 changes nothing.

- [ ] **Step 1: Failing tests:** `test_BL_135_cap_scales_white_and_keeps_cream_hue` (cap 0.85: white → 0.85 each; cream (1, 1, 0.855) → (0.85, 0.85, 0.72675)); `test_BL_135_cap_leaves_dark_colours`; `test_BL_135_cap_scales_textures_by_peak` (a texture with peak 1 and white factor gets a `scale` texture of 0.85); `test_BL_135_cap_leaves_glass_mirror_unlit`; `test_BL_135_cap_one_is_identity` (props equal to today's for the fixture materials). FAIL first.
- [ ] **Step 2:** Implement. **Step 3:** the full WSL suite and `settings_ledger.py` pass. **Step 4: Commit** `Materials: the opaque albedo cap, off until the review applies it (BL-130, BL-135)`.

### Task 11: Install 0.8.2 and run the review (GPU, overnight)

No new code. Fix anything that breaks in the task that owns it, with a test.

- [ ] **Step 1:** Before installing: render `%LOCALAPPDATA%\Sunroom\jobs\m2-example7\` copied into `compare\settings-equal\081\` with the installed 0.8.1 (CLI, Standard). Install: `render-core/tools/install_windows.sh`; render the same package into `compare\settings-equal\082\` with 0.8.2. `final.npz` arrays equal (report the largest difference; anything above 0 is investigated before going on). Also render it with `--tunables` `{"materials.albedoCap": 1.0}`: equal again.
- [ ] **Step 2:** `windows_test.sh --select ComparisonWinTest --timeout 3600` (pack, references cached), `settings_review.py init plugin/build/windows-out/compare`; then `windows_test.sh --select ComparisonWinTest -Dsunroom.compare.review=true`, `settings_review.py init --folder F plugin/build/windows-out/compare`.
- [ ] **Step 3:** `settings_review.py run --folder F` (memory: keep working while away; about 15 runs, 5.5 to 6.5 h with the second views). Then the seed check: per case, `visible_share(baseline, seed)` at ΔE00 3. If any case reaches 1 %, raise the ΔE threshold by 1 until every case is below 0.5 % (half the bar) and record the value in decisions.md and `review.json` `threshold`; else record 3 as confirmed.
- [ ] **Step 4:** `settings_review.py judge --folder F`; rerun incomplete families; `settings_review.py pairs --folder F --round 1`. Write a short results note in `docs/phase2-log.md` (families, outcomes so far, pairs to ask).

### Task 12: Suhayb's round (his time)

- [ ] **Step 1:** Ask him to open `%LOCALAPPDATA%\Sunroom\compare\settings-<time>\pairs-1\look\verdicts.html` with Win+R (viewing conditions as before), at most 40 pairs an evening; he saves the answers file. Then `settings_review.py answers --folder F --round 1 "<Downloads>\answers-pairs-1.json"`; further rounds if pairs remain.
- [ ] **Step 2:** Each `conflict`: one multiple-choice question (keep or go back to the plain value), with the two pairs' page and a one-line plain description; his answer into `review.json` `decisions`.
- [ ] **Step 3:** `judge`, then show him the ledger's verdicts (one table: family, outcome, evidence in plain words) before any default changes (spec §7); the wall cap value 0.85 is asked in the same message.

### Task 13: Apply, the cap-only run and the interaction run

- [ ] **Step 1:** `settings_review.py apply --folder F` (ledger verdicts; the two override files with his cap value).
- [ ] **Step 2:** `settings_review.py run --folder F --extra cap-only=F/overrides/cap-only.json --extra interaction=F/overrides/interaction.json`; `settings_review.py judge --folder F --baseline cap-only`.
- [ ] **Step 3:** If the interaction run shows a defect no single run showed (rule A against cap-only), halve the dropped set (`--extra half-a=...`, `half-b=...`) until the interacting settings are found; report to Suhayb before any is restored. Else `apply --folder F --write-tunables` (dropped defaults and `materials.albedoCap` into `config/tunables.json`; ledger values and verdicts), the WSL suite and `settings_ledger.py` pass. Commit `Settings review: dropped settings back to their defaults, the wall cap on (BL-135, BL-130)`.

### Task 14: The recalibration and renderer 0.9.0

**Files:** `config/tunables.json`, ledger, `render-core/sunroom_render/__init__.py`, `pyproject.toml`, `test_protocol.py`; plugin `build.gradle.kts` `version` only if Step 2 re-fits.

- [ ] **Step 1:** Bump to 0.9.0 (`RENDERER_VERSION`), install.
- [ ] **Step 2:** `windows_test.sh --select ComparisonWinTest -Dsunroom.calibration=true`, `compare.py --calibration`: the ceiling-against-point ratio of `calibration.json` (contract §8) against its 6 Dec value; more than 1 % off → `kCeilingFactor` scaled by the ratio's change (decisions row; plugin 0.4.1, `Sunroom-0.4.1.sh3p`, Suhayb installs it); else unchanged. `lightUnits.kPoint_W` stays 240 W.
- [ ] **Step 3:** `tone.referenceLuminance` re-measured as Plan 3 measured it (decisions.md, Plan 3), on the pack's day homes only (their own-camera day cases with the sun up), from a run on the new base; the off-pack homes are left out. New value into tunables and the ledger.
- [ ] **Step 4:** The base run: `settings_review.py run --folder F --extra base=F/overrides/base.json` (`{}`) on the installed 0.9.0, and `compare.py --summary` with `--previous` the baseline. Marks that now miss their bar are listed for Suhayb; none goes into `config/gate-accepted.json` without his word.
- [ ] **Step 5: Commit** `Renderer 0.9.0: the reviewed defaults, the wall cap, referenceLuminance re-measured (BL-135, BL-130)`.

### Task 15: Records

- [ ] **Step 1:** `docs/decisions.md`: the ledger rule (G5, if not already), each dropped and kept setting with its evidence, the threshold, the cap value and source, the recalibration figures, the Small-flat outcome, the fingerprint note. `docs/scene-contract.md`: the albedo cap (§ on materials) and any light-unit change. `docs/phase2-log.md`: runs, folders, outcomes, his answers.
- [ ] **Step 2:** CLAUDE.md rows: "Install renderer" (0.8.2, 0.9.0), "Render a scene (CLI)" (`--tunables`, `--seed`), "Compare" (`--tunables`, `--seed`, `--tag`, `--cases-root`, `-Dsunroom.compare.review`), a new row "Settings review" (`settings_ledger.py`, `settings_review.py` subcommands, the folder), "Build and test plugin" (`checkSettingsLedger`), "Renderer tests" (the new test files), and the plugin version if 0.4.1.
- [ ] **Step 3:** Pages, with `write_page_data` (CLAUDE.md Workflow): BL-135 and BL-130's cap part noted done by this part (status stays `in plan` until P2-9's checkpoint), new findings as backlog items with priority, size, slot; a change-log line. `python3 docs/tools/check_pages.py` → `pages: ok`.
- [ ] **Step 4:** `graphify update .`; full WSL suite, `./gradlew build`; commit `Records: P2-9 part 3, the settings review (BL-135, BL-130)`; then the merge question to Suhayb (a "roadmap plan" part of P2-9; no checkpoint).
