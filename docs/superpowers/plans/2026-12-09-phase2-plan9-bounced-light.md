# Bounced light: measure the missing contact shadows (BL-115), close the group (BL-130, BL-107, BL-131, BL-132) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Find out whether LuxCore's bounced light leaves out contact shadows it should draw. A test room with a known answer checks the renderer, and light groups on the real homes show what lights their floors. Then fix the fault, or ask Suhayb blind. Close the rest of the bounced-light group.

**Architecture:** A test room is built as a contract package from Python (`render-core/tools/bounce_room.py`, reusing `tests/fixturegen.py`'s glTF writer). It is rendered by the renderer's CLI and compared with an analytic form factor (ceiling-lit) and with an independent numpy path tracer of the same boxes (bounce-lit, `render-core/tools/bounce_estimate.py`). A tools-only `render --light-groups` (renderer 0.10.1) writes each light kind's radiance into `measure.npz`. `plugin/tools/light_groups.py` renders the real homes with it and reports each group's share and its dip under the furniture.

**Tech Stack:** Python 3.13, numpy, pyluxcore 2.10.x (PATHOCL on the Windows GPU, CPU in WSL), pytest; `plugin/tools/compare.py`'s CLI runner and the verdict page tools.

**Spec:** `docs/superpowers/specs/2026-12-09-phase2-plan9-bounced-light-design.md` (approved 9 Dec 2026, `bae6c48`). The re-ask's bank and answers are in the run folder `%LOCALAPPDATA%\Sunroom\compare\20261209-012312-wp-total\` (`bounce-bank-20261209.json`, `look\`) and in `%USERPROFILE%\Downloads\answers-20261209-012312-wp-total.json`.

## Global Constraints

- Renderer 0.10.1, tools only (`__init__.py` `__version__` and `pyproject.toml` `version` kept equal). No protocol change, and the images of a render without `--light-groups` are unchanged: `GpuPhotoController.MIN_RENDERER` stays “0.8.0”, the plugin stays 0.4.1, `gate_check.MIN_RENDERER` stays “0.10.0”.
- No tunable is changed in this plan. No new value is fitted on a scene (memory rule). A fix that changes the look (step 3 of the spec) comes back to Suhayb as its own task, with a source.
- Every new module-level number of `render-core/sunroom_render` gets a `code:` record in `config/settings-ledger.json` (`python3 plugin/tools/settings_ledger.py` silent).
- LuxCore light groups 0 to 3 are taken (0 the room, `SKY_MARKER_GROUP` 1, `SKY_MARKER2_GROUP` 2, `GLOW_GROUP` 3; `scene_loader.py`). `--light-groups` uses 4 sun, 5 sky (the physical `sky2` or the sky picture's `infinite`), 6 lamps (point lights and mesh lights), 7 ceiling lights; the glows stay 3. Eight groups in all (LuxCore's `FILM_MAX_RADIANCE_GROUP_COUNT` is 8 in 2.10: Task 3 confirms it on the CPU and Task 4 on the GPU).
- Runs go under `%LOCALAPPDATA%\Sunroom\compare\`, never `jobs\`. Run nothing else on the machine during a GPU run. Slim the runs afterwards (glb, exr, preview, lux copies).
- Every verdict is Suhayb's, blind and picture first, multiple choice, never naming a rule id (memory). Claude's own look at a crop is recorded as `seen`.
- Commits small, one concern each, ending with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Branch `plan9-bounced-light`, worktree `.claude/worktrees/plan9-bounced-light`. Its four ignored folders and `golden/local-scenes.json` are already symlinked. It needs its own `render-core/.venv` (CLAUDE.md, Renderer tests; never symlinked).

**Plan decision (differs from the spec's wording, same intent):** the spec calls the bounce estimate “a small numpy radiosity solve (patches, form factors by ray casting)”. Every surface of the test room is an axis-aligned rectangle, so a numpy Monte Carlo path tracer is simpler and has no patch-size error. Its error is its own standard error, which is reported. Like the radiosity solve, it shares no code with LuxCore. Its reflectances are read from what `materials.material_props` gives LuxCore (the 0.85 cap applied), so only the light transport is independent.

## Review Focus

1. **Light groups with the sky layers and the glows in one day scene** (sky picture, glowing lamp glass, window glass). The job must render with all eight groups, and the sky layers and `sky_glow` must stay exactly as without `--light-groups`. Test in Task 3 (CPU); GPU in Task 4's runs.
2. **A package with no light of a kind** (no ceiling lights; a night with the sun off). That group's array is written as zeros, and the report must not divide by zero. Test in Task 3 and Task 4.
3. **`--light-groups` together with `--no-glow`, `--dark-glow`, `--tunables` and `--seed`:** each still works, and the groups still sum to the total. Test in Task 3.
4. **A probe box in the test room that sees the table top or the wall instead of the floor:** the ratio would be meaningless. Checked on the render's albedo layer (the floor's known albedo on at least 95 % of the probe's pixels). Test in Task 1.
5. **The estimator's path depth against LuxCore's `path.pathdepth.diffuse`:** at depth 1 the estimator must give the direct light alone (equal to the analytic form factor in lighting (a)), so the depth caps mean the same thing. Test in Task 2.

---

### Task 1: The test room package

**Files:**
- Create: `render-core/tools/bounce_room.py`
- Test: `render-core/tests/test_bounce_room.py`

**Interfaces:**
- Produces: `@dataclass(frozen=True) class Room` (all lengths in metres, contract frame: Z up, floor at z 0): `size=(4.0, 4.0, 2.6)`, `top=((1.5, 1.5), (2.5, 2.5), 0.75)` (the table top: x0 y0, x1 y1, height; 3 cm thick, no legs), `cove=((0.2, 0.1), (3.8, 0.3), 2.3)` (the emitting strip, facing +Z, along the south wall), `ledge=((0.0, 0.0), (4.0, 0.4), 2.25, 2.28)` (a box under the strip that hides it from the floor), `reflectance=0.85`, `under=(2.0, 2.0)` and `open=(3.2, 2.0)` (probe centres on the floor), `probe=0.1` (probe square side). `make_room(folder: Path, lighting: str, room: Room = Room(), width=320, height=240) -> Path` writes `<folder>/<lighting>.sh3d_render.json` and its `.glb` and returns the JSON's path; `lighting` is `"ceiling"` (the whole ceiling one mesh light facing down; walls, floor and table black (base colour 0), so only direct light reaches the floor) or `"bounce"` (the cove strip a mesh light facing up, the ledge, and every surface at `reflectance`). Sun off, sky none, no point light. The camera at (0.6, 2.0, 0.35) looks along +X, pitched down so that both probes are seen under the table top. `probe_boxes(package: Path) -> dict[str, tuple[int, int, int, int]]` gives each probe square's pixel box (x0, y0, x1, y1) by projecting its corners through the package camera (the pinhole of `scene_loader.apply_camera`: position, look rotation, horizontal field of view).

- [ ] **Step 1: Write the failing tests** in `test_bounce_room.py`:
  - `test_room_package_is_valid`: for each lighting, the JSON validates against `schema/sh3d_render.schema.json`, and `contract.parse_package` reads it with one mesh light and no point light.
  - `test_probe_boxes_lie_in_the_image_and_apart`: both boxes inside 320 × 240, each at least 4 × 4 px, not overlapping.
  - `test_probes_see_the_floor` (CPU render, `--preset draft --measure --no-denoise`, `render-core/.venv`): at least 95 % of each probe box's pixels have `measure.npz` `albedo` equal to the floor's linear albedo within 0.01 (bounce: 0.85; ceiling: the floor is black, so the test uses a ceiling variant with a 0.5 floor, `make_room(..., floor_albedo=0.5)`).
- [ ] **Step 2: Run them:** `render-core/.venv/bin/pytest -q -p no:cacheprovider render-core/tests/test_bounce_room.py`. Expected: FAIL (no module).
- [ ] **Step 3: Implement `bounce_room.py`** (`sys.path` holds `render-core/tests` as `make_vram_hog.py` does; `fixturegen._Gltf` writes the glTF; `fixturegen._render_json`'s shape for the JSON, `lights.mesh` entries per the schema, `visibleToCamera` false). Add the keyword `floor_albedo: float | None = None` (None: the lighting's own).
- [ ] **Step 4: Run them.** Expected: PASS.
- [ ] **Step 5: Commit** (“Bounce test room: a contract package with a table and probes (BL-115)”).

---

### Task 2: The independent estimate

**Files:**
- Create: `render-core/tools/bounce_estimate.py`
- Test: `render-core/tests/test_bounce_estimate.py`

**Interfaces:**
- Consumes: `bounce_room.Room`.
- Produces: `analytic_ceiling_ratio(room: Room) -> float`: the probes' irradiance from a uniform Lambertian ceiling, under over open (the point-to-parallel-rectangle form factor, summed over the four rectangles a point splits the ceiling into. Under the table, the table top's central projection onto the ceiling plane, clipped to the ceiling, is subtracted; averaged over the probe square on a 5 × 5 grid). `estimate(room: Room, lighting: str, *, depth: int | None, paths: int, seed: int) -> dict`: a numpy path tracer of the room's boxes (axis-aligned slab intersection; cosine-weighted bounces; the emitter of radiance 1; next-event estimation to the emitter rectangle with a shadow test) returning `{"under": E, "open": E, "ratio": E_u / E_o, "ratioSE": its standard error from 16 batches, "paths": paths, "depth": depth}`. `depth` counts diffuse vertices as LuxCore's `path.pathdepth.diffuse` does: depth 1 is direct light only; None is no cap (Russian roulette after depth 8, survival = reflectance).

- [ ] **Step 1: Write the failing tests:**
  - `test_analytic_open_ceiling_matches_the_closed_form`: with no table top, a point at the centre of a 4 × 4 ceiling 2.6 m up has form factor F = (2/π)·[a/√(1+a²)·atan(b/√(1+a²)) + b/√(1+b²)·atan(a/√(1+b²))] summed over the four quarter rectangles (a = b = 2/2.6). `analytic_ceiling_ratio` with the top removed gives 1.0 at the two probes' F ratio computed this way.
  - `test_depth_one_is_the_analytic_direct_light`: `estimate(room, "ceiling", depth=1, paths=200_000, seed=1)["ratio"]` is within 3 × `ratioSE` of `analytic_ceiling_ratio(room)`.
  - `test_estimate_is_seed_stable`: two seeds differ by under 3 × the combined SE.
  - `test_bounce_without_table_is_even`: a room with the top removed gives a ratio of 1 within 3 × SE in lighting `"bounce"`.
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement `bounce_estimate.py`** (vectorised over paths; float64; no LuxCore import).
- [ ] **Step 4: Run them.** Expected: PASS, in under 60 s in total.
- [ ] **Step 5: Commit** (“Bounce test room: the analytic and path-traced estimates (BL-115)”).

---

### Task 3: `render --light-groups` (renderer 0.10.1)

**Files:**
- Modify: `render-core/sunroom_render/__main__.py` (the flag), `engine.py` (`RenderRequest.light_groups: bool = False`; the film outputs; `LightLayers` gains `groups: dict[str, np.ndarray] | None = None`; `_save_measure` writes `group_<name>`), `scene_loader.py` (`build_scene(..., light_groups: bool = False)`; constants `SUN_GROUP = 4`, `SKY_GROUP = 5`, `LAMP_GROUP = 6`, `CEILING_GROUP = 7`, and `LIGHT_GROUPS = {"room": 0, "glow": GLOW_GROUP, "sun": SUN_GROUP, "sky": SKY_GROUP, "lamps": LAMP_GROUP, "ceiling": CEILING_GROUP}`), `__init__.py` and `pyproject.toml` (0.10.1), `config/settings-ledger.json` (four `code:` records, group 1 translation, source this plan), `docs/protocol-v1.md` untouched.
- Test: `render-core/tests/test_light_groups.py`

**Interfaces:**
- Produces: with `--light-groups` (requires `--measure`; without it the CLI exits 2 naming it), `measure.npz` holds `group_room`, `group_glow`, `group_sun`, `group_sky`, `group_lamps`, `group_ceiling`, each (height, width, 3) float32 radiance (LuxCore's `RADIANCE_GROUP` output of that id), zeros for a kind the scene lacks. The lights' `id` is set on `scene.lights.sun`, `sky2` or the sky picture's light, `p<i>`, `c<i>`, and the `emission.id` on the mesh lights' materials `e<n>_<i>`. Without the flag nothing changes: the same properties, outputs and files as 0.10.0. The sky markers keep 1 and 2. `renderer.log` records `light groups: on`.

- [ ] **Step 1: Write the failing tests** (CPU, `fixturegen.make_package`, Draft):
  - `test_light_groups_sum_to_the_raw_film`: a day package with a point light and the sun: per pixel, Σ groups equals the film's raw RGB (unclamped, not denoised: `--no-denoise --tunables {"render.radianceClamp": 0}`) within 1e-3 relative on the mean, and `group_sun` > 0 where the sun reaches.
  - `test_a_missing_kind_is_zeros`: a night package (sun off, no ceiling light): `group_sun`, `group_sky` and `group_ceiling` all zero, present.
  - `test_without_the_flag_nothing_changes`: the scene properties of `build_scene(..., light_groups=False)` equal 0.10.0's (no `.id` added beyond the markers and glows), and `measure.npz` has no `group_*` key.
  - `test_light_groups_keep_the_sky_layers`: a day package with a sky picture, a glowing lamp glass and window glass (`make_package(sky_texture=..., lamp_body="glass")`), same seed with and without the flag: `final.npz`'s `sky_mask`, `sky_glow` and `radiance` equal (the groups change no sampling: equal within 1e-6, else the test names the difference).
  - `test_light_groups_with_the_tool_flags`: `--no-glow`, `--dark-glow`, `--tunables` and `--seed` each with `--light-groups`: exit 0 and the groups sum as above.
  - `test_light_groups_need_measure`: `render --light-groups` without `--measure` exits 2.
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement.** The outputs come from a helper `light_group_film_outputs(first: int, folder: Path) -> dict[str, object]` beside `glass_film_outputs`, read by `read_light_layers(film, glass, groups=True)` by type and id, never by output number.
- [ ] **Step 4: Run them, then the whole suite:** `render-core/.venv/bin/pytest -q -p no:cacheprovider render-core/tests plugin/tools`. Expected: all pass but the known flakes (CLAUDE.md, Renderer tests), and `python3 plugin/tools/settings_ledger.py` silent.
- [ ] **Step 5: Commit** (“Renderer 0.10.1: render --light-groups, each light kind's radiance in measure.npz (BL-115)”).

---

### Task 4: The test room against its estimate

**Files:**
- Modify: `render-core/tools/bounce_room.py` (a `run` command and `compare_ratios`)
- Test: `render-core/tests/test_bounce_room.py`

**Interfaces:**
- Consumes: Tasks 1 to 3.
- Produces: `python render-core/tools/bounce_room.py run --out FOLDER [--device gpu|cpu] [--seeds 4]` renders both lightings × presets `standard`, `high` × seeds 1..4 × clamp (the shipped `render.radianceClamp`, and 0 through `--tunables`) with `--measure --no-denoise` (the GPU through the installed renderer's `sunroom-render.cmd`, as `compare.renderer_command` builds it; the CPU through `render-core/.venv`). It writes `FOLDER/report.json`: for each lighting, preset and clamp, the probes' ratio per seed (lighting ceiling: `direct ÷ albedo`; bounce: `(direct + indirect) ÷ albedo`), their mean and SD, the estimate (`analytic_ceiling_ratio`; `estimate` at the preset's `maxPathDepth` and at None, 2,000,000 paths), and `verdict`: `agree` when |mean − estimate| ≤ 2 × √(SD²/n + SE²), else `differs` with the gap in units of that bar. `compare_ratios(renders: list[float], expected: float, expected_se: float) -> dict` makes the verdict.

- [ ] **Step 1: Write the failing test** `test_compare_ratios`: `compare_ratios([0.70, 0.72, 0.71, 0.69], 0.705, 0.004)` is `agree`; with `expected` 0.80 it is `differs` with a gap above 2.
- [ ] **Step 2: Run it.** Expected: FAIL. **Step 3: Implement.** **Step 4: Run it.** Expected: PASS.
- [ ] **Step 5: Install renderer 0.10.1 on Windows** (`render-core/tools/install_windows.sh`; it refuses while a renderer runs) and check `hello` says 0.10.1.
- [ ] **Step 6: Run it** on the GPU into `%LOCALAPPDATA%\Sunroom\compare\bounce-room-<yyyyMMdd-HHmmss>\`, then `--device cpu` into `...-cpu\`. Expected: `report.json` with 32 rows per device. If the ceiling lighting's verdict is `differs`, the method is wrong (spec, “What would stop it”): stop and report to the coordinator, who takes it to Suhayb.
- [ ] **Step 7: Commit** the tool change, and the report's figures as a section “Plan 9: bounced light, the test room” in `docs/phase2-log.md`, with the verdict per lighting, preset and clamp.

---

### Task 4a: The ground below the floor (renderer 0.10.2)

Added 9 Dec 2026 by Suhayb's ruling (“yes”, fix 1) after Task 4. On the GPU, the bounce room's ratio is about 9 % low. The cause is the ground plane of contract G3 (a 1E5 m square whose top is 1 mm under the floor, `docs/scene-contract.md` §G3): the GPU's `ALBEDO` over the floor probes reads 0.4716 ± 0.0265 for a floor of 0.5. With the ground 1 m down, the GPU agrees with the estimate (`docs/phase2-log.md`, “Plan 9: bounced light, the test room”). The renderer lowers the ground at load, by a gap measured here. The exporter and the contract's package stay as they are (no plugin change).

**Files:**
- Modify: `render-core/sunroom_render/scene_loader.py` (the ground node, found by `extras.sh3d.type == "ground"`, is moved down at load so that its top is at −`geometry.groundGap_m`), `config/tunables.json` (new key `geometry.groundGap_m`), `config/settings-ledger.json` (its record: group 1, a translation fix; the source is this task's sweep), `render-core/sunroom_render/__init__.py` and `render-core/pyproject.toml` (0.10.2), `render-core/tests/test_protocol.py` (the version), `docs/scene-contract.md` §G3 (one sentence: the renderer draws the ground's top at −`geometry.groundGap_m`, and why), `docs/phase2-log.md`, `docs/decisions.md` (a row dated the day of the sweep).
- Test: `render-core/tests/test_ground_gap.py`

**Interfaces:**
- Consumes: `bounce_room.py run --ground-gap` (Task 4, fix round 1); `fixturegen.GROUND_TOP_M`.
- Produces: `geometry.groundGap_m` in `config/tunables.json`; `build_scene` draws the ground node's vertices shifted by `GROUND_TOP_M_IN_PACKAGE − (−groundGap_m)` along Z of contract frame C, so the top is at −`groundGap_m` and nothing else moves. A package whose ground top is already at or below −`groundGap_m`, or one with no ground node, is drawn as it is.

- [ ] **Step 1: The sweep (GPU, the installed 0.10.1).** `bounce_room.py run --device gpu --presets standard --seeds 4 --ground-gap G` for G in 0.001, 0.003, 0.01, 0.03, 0.1 (m), each into its own `compare\bounce-room-gap-<G>-<time>\`, with the estimates file of Task 4's run. Record the bounce verdict and gap, the ceiling verdict, and the SD of `ALBEDO` over each probe box, per G. Check the GPU is idle before each run.
- [ ] **Step 2: Choose the gap.** The onset is the smallest G from which every larger swept G also gives the bounce `agree` and probe-albedo SD under 0.001. `groundGap_m` is the next swept value above the onset (one step of margin). Also record the float32 bound for comparison: the ground's half-size (5E4 m) × 2⁻²³ ≈ 6 mm, the precision of a vertex coordinate of that size. If no swept G agrees, stop and report: the coordinator takes it back to Suhayb.
- [ ] **Step 3: Write the failing tests** (`test_ground_gap.py`): `test_the_ground_top_is_at_the_gap` (a `fixturegen.make_package` room: after `build_scene`, the ground object's highest vertex Z is −`groundGap_m` within 1e-6, read from the LuxCore scene's mesh, and the floor's unchanged); `test_a_ground_already_lower_stays` (a package whose ground top is at −1 m is not moved); `test_a_package_with_no_ground_renders` (a package without the ground node: no error, no note); `test_the_room_renders_as_before_above_the_floor` (every non-ground vertex is unchanged).
- [ ] **Step 4: Run them.** Expected: FAIL. **Step 5: Implement** (in `scene_loader`, where the ground primitive's positions are handed to LuxCore; no other geometry touched). **Step 6: Run them, then the full suite** (`render-core/tests plugin/tools`, known flakes as in Task 3) and `python3 plugin/tools/settings_ledger.py` silent.
- [ ] **Step 7: Install 0.10.2** (`render-core/tools/install_windows.sh`), then `bounce_room.py run --device gpu` with the default package (ground at −0.001 in the package: the renderer moves it) into `compare\bounce-room-0102-<time>\`. Expected: bounce `agree` on all four rows, ceiling `agree`.
- [ ] **Step 8: The real homes.** A comparison run on the 30 review packages (`compare.py --cases-root %LOCALAPPDATA%\Sunroom\compare\settings-20261206-211743\packages --tag ground-gap`), then `compare.py --summary RUN --previous` the 0.10.0 run `compare\20261209-012312-wp-total`. Record in the log, per case, W's Δuv and the EV change against the previous run, and every mark that flips. Accept nothing: marks that move go to Suhayb in Task 6. Slim the run.
- [ ] **Step 9: Commit** the code and tests (“Renderer 0.10.2: the ground drawn `groundGap_m` under the floor (BL-115)”), then the log, decisions and contract (“Records: the ground gap”).

---

### Task 5: Light groups on the real homes

**Files:**
- Create: `plugin/tools/light_groups.py`, `plugin/tools/contact_boxes.json`
- Test: `plugin/tools/test_light_groups_report.py` (added to `gate_check.PYTEST_FILES`; not `test_light_groups.py`, which Task 3 uses in `render-core/tests`: two test modules of one name clash in one pytest run)

**Interfaces:**
- Consumes: Task 3's `measure.npz` keys.
- Produces: `contact_boxes.json`: for each case, `{"under": [x0, y0, x1, y1], "open": [...], "seen": "YYYY-MM-DD"}`, floor pixels under the furniture and open floor nearby, chosen by Claude looking at the 0.10.0 frame (`modern-flat`: under the left front chair's seat; `tiny-flat-35m2`: under the chair; `example7-night`: under the dining table; one off-pack day home with furniture on the floor, `bedroom` or `modern-office`, whichever shows it). `light_groups.py render --cases-root DIR --cases A,B --out FOLDER [--preset standard]` renders each case's package with `--measure --light-groups` through the installed renderer (one at a time). `light_groups.py report FOLDER --boxes contact_boxes.json` prints one JSON object: per case and group, `shareOpen` (the group's share of the total light ÷ albedo on the open box), `shareUnder`, and `dip` (under ÷ open of that group's irradiance), plus the total's `dip`. `report(groups: dict[str, np.ndarray], albedo: np.ndarray, boxes: dict) -> dict` does the arithmetic; a group that is zero in both boxes gets `dip` null.

- [ ] **Step 1: Write the failing tests** with synthetic arrays: a group twice as bright on open as under gives `dip` 0.5; shares sum to 1; an all-zero group gives null and no warning.
- [ ] **Step 2: Run them.** Expected: FAIL. **Step 3: Implement.** **Step 4: Run them.** Expected: PASS.
- [ ] **Step 5: Choose the boxes:** look at each case's `final.png` crop in `compare\20261209-012312-wp-total` and record `seen` as the day of the look.
- [ ] **Step 6: Run** `render` on the four cases from `compare\settings-20261206-211743\packages` into `compare\light-groups-<yyyyMMdd-HHmmss>\`, then `report`. Expected: one JSON object; every case `done` on the GPU.
- [ ] **Step 7: Commit** the tool and boxes, and the report's figures under the Task 4 log section (“Light groups”).

---

### Task 5a: The contact shadow measured with and without the furniture

Added 9 Dec 2026 after Task 5's review: a dip read between two image-space boxes carries the floor's own gradient (±15 to 25 %), so Task 5's totals are not a measurement; its compact-source dips (0.09 to 0.27) stand.

**Files:**
- Modify: `plugin/tools/light_groups.py` (a `strip` command), `plugin/tools/contact_boxes.json`, `plugin/tools/test_light_groups_report.py`, `docs/phase2-log.md`, `docs/decisions.md`

**Interfaces:**
- `light_groups.py strip PACKAGE --node NAME[,NAME...] --out DIR` writes a copy of the package without those glb nodes (their meshes no longer drawn), with `gltf.sha256` updated; nothing else changes. `contact_boxes.json` gains per case `"strip": [node names]` (the piece over the under box) and `"seen"`.
- `report` gains `--without FOLDER`: per case and group, `shade` = (light ÷ albedo with the piece) ÷ (without), over the under box's pixels, mean over seeds with SE across seeds; plus the old two-box dip as before.

- [ ] **Step 1: Review fixes of Task 5:** the log and decisions wording (only the compact-source dips are measured; the totals are not; the boxes were moved after a first report, both the under and open boxes of modern-office; the floors are brown wood, not grey); example7-night re-boxed at the table's shadow centre; an albedo-ratio guard (refuse boxes whose mean albedo differs by more than 25 %); the pooling test with a non-grey channel; an exact SE case; a clear error for a `measure.npz` without `indirect`; the SE's note under fireflies.
- [ ] **Step 2: Tests first** for `strip` (the node is gone, the rest byte-equal in geometry, the hash right) and for `shade` (synthetic arrays: half the light with the piece gives 0.5; SE across seeds).
- [ ] **Step 3: Render** with and without the piece, the same camera, 4 seeds each (`--seed 1,7,11,17`), Standard, `--measure --light-groups --no-denoise`, on modern-flat (the left front chair), tiny-flat-35m2 (the chair), modern-office (the right-hand desk) and example7-night (the dining table; High if Standard's SE across seeds is above 0.1), into `compare\contact-<yyyyMMdd-HHmmss>\`. Keep `measure.npz` and one `final.png` per arm; slim the rest.
- [ ] **Step 4: Report** `shade` per case and group (sun, sky, lamps, ceiling, total; direct and indirect totals) in the log under Task 5's section, with no verdict.
- [ ] **Step 5: Commit** the tool and boxes, then the records.

---

### Task 6: Decide, and ask Suhayb

**Files:**
- Modify: `docs/phase2-log.md`, `docs/decisions.md`
- Create (in the run folder, not in git): a subset bank and its verdict page, built as the 9 Dec re-ask was (scratch wrapper: wording and boxes checked, subject check run).

- [ ] **Step 1: The branch of spec step 3.** If Task 4's bounce verdict is `differs` on the GPU or the CPU (beyond its bar, either clamp), it is a renderer fault. Write the finding (which preset, clamp and depth agree, which do not) in the log and stop: the coordinator writes the fix task with Suhayb, adds it here as Task 6a, and Task 6's Step 2 runs after it. If `agree`, go on.
- [ ] **Step 2: The blind question.** A page of `pair` questions, GPU against SunFlow, sides hidden (`"against": "sunflow"`, as `mf-floor-pair`): “Which picture's light looks more like a real sunny day in this room?” on `modern-flat` and `tiny-flat-35m2` (whole frame); “Which picture's floor under the chairs looks more natural?” on the Task 5 boxes; one `which` on the GPU frame alone: “The room's light overall looks… (soft and even, as on an overcast day / bright from the windows with soft shadows / too even: nothing seems to touch the floor / not sure)”. Suhayb opens it with Win+R; the answers come from `%USERPROFILE%\Downloads`.
- [ ] **Step 3: Record the outcome** in a `docs/decisions.md` row dated the day of his answers. If he prefers SunFlow's light or answers “too even”, the light groups name the light that evens the room, and a change with a source is proposed to him as its own task (none is set here). Otherwise IQ6 goes to the gate as a known fail, the reason “physically right, the eye disagrees”, with Task 4's verdict as evidence.
- [ ] **Step 4: Commit** the log and the decisions row.

---

### Task 7: BL-131's High check and BL-164's diagnosis

**Files:**
- Modify: `docs/phase2-log.md`

- [ ] **Step 1: BL-131.** Render `tiny-flat-35m2` at `--preset high --measure` on the GPU into `compare\bl131-<time>\`. Record `grain` (`clean_check.grain` on the toned `final.npz`) against the Standard run's and Claude's look at the wall box `[180, 0, 265, 230]` and the fridge and table. Smooth: BL-131 closes. Blotchy: it stays open for Phase 3 with the figure.
- [ ] **Step 2: BL-164.** Render the 8 Dec Tiny Flat variants (`compare\diag-wp-20261208-184932\`: as exported, ground grey) with `--measure --light-groups --seed 7`. Record, on the back wall box of the 8 Dec diagnosis, each group's share and its Duv (`colorimetry`'s CCT and Duv of the group ÷ albedo). This shows how much of the wall's green comes through the sun's light (the sunlit lawn's bounce) and how much through the sky's. That is the evidence BL-164's own design starts from. No fix here.
- [ ] **Step 3: Commit** the log section.

---

### Task 8: Records

**Files:**
- Modify: `docs/backlog.html` (with `write_page_data`, CLAUDE.md Workflow), `docs/phase2-log.md`, `CLAUDE.md` (the renderer's row: 0.10.1, tools only, `--light-groups`; the CLI row's flag; the tools `bounce_room.py`, `light_groups.py`), `render-core/tests/test_config.py` only if a constant moved (none should).

- [ ] **Step 1: The backlog.** BL-132 `done` (its fault fixed by BL-158; the green moves to BL-164). BL-164 new: “Tiny Flat reads greenish on 0.10.0: the lawn bounce's colour”, kind bug, area tone, phase 2, P2, size M, open, source the 9 Dec re-ask, note with Task 7's figures. BL-107 and BL-130: their notes name the re-ask, status stays `in plan` until P2-9's checkpoint marks them done. BL-131 per Task 7. BL-115 per Task 6. Any finding goes in as a new item, never into another plan.
- [ ] **Step 2: Check:** `python3 docs/tools/check_pages.py` → `pages: ok`; `python3 plugin/tools/settings_ledger.py` silent; `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew build` passes; the renderer suite as in Task 3.
- [ ] **Step 3: Commit** (“Records: the bounced-light group (BL-115, BL-130, BL-107, BL-131, BL-132, BL-164)”). Merge into main only on Suhayb's OK.
