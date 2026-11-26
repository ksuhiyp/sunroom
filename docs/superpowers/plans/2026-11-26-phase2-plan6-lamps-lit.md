# Phase 2 · Plan 6: Lamps That Read as Lit — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Plan approved by Suhayb on 27 Nov 2026** (design approved 26 Nov 2026).

**Status:** written 26 Nov 2026 from the approved design; every file, function, test helper, config key, Java name and run folder it names checked against `main` at `e3e6398` on 27 Nov 2026. Execution method already chosen (Suhayb's standing preference): **subagent-driven development, on its own worktree branch `phase2-plan6-lamps-lit`, merged into `main` only after Suhayb's explicit OK.** A fresh session runs it: everything it needs is here or in the files named.

**Goal:** Every lamp glow shows at its planned brightness on every sample (stop-glass), and a sky picture (and LuxCore's physical sky below the horizon) dims with the sun, so that around sunset the lamps take over the room.

**Architecture:**
- **Glow:** `scene_loader._add_lamps` draws every glowing glass primitive, sphere bulb and bulb mesh as LuxCore `glass` at IOR 1 with `kr` 0 (`materials.stop_glass_props`), which stops every camera ray, plus `transparency.shadow` equal to what archglass passed on a shadow ray (`lamps` computes f per glow), plus today's `camera_glow_props`. Inner glows (`Glow.inner`) are seen after a specular bounce.
- **Sky:** a new module `sky_factors.py` reads two tables in `config/tunables.json`: k(e) (LuxCore's `sky2` by elevation, measured by `render-core/tools/sky_by_elevation.py`) and t(e) (a cited twilight curve). `_add_sky_texture` multiplies the picture's gain by k·t; `_add_sky` multiplies `sky2`'s gain by t below the horizon. The tone step dims the painted sky by t below the horizon, from `final.npz`'s `sky_paint_factor`.
- **Tools:** `ComparisonCases` gains `example7-twilight` (sun at −2°); `compare.py` measures its wall box and the room's light against the previous run; `look_crops.json` gains its crops.
- **Versions:** renderer 0.7.0; the plugin (0.3.0), `MIN_RENDERER` ("0.3.0"), protocol v1 and the exporter do not change.

**Tech Stack:** Python 3.13, pyluxcore 2.10.1, NumPy and Pillow, pytest (`render-core`, `plugin/tools`); Java 11 test code in `plugin/src/windowsTest` (JUnit 5). The Windows runs go through `plugin/tools/windows_test.sh`, `plugin/tools/compare.py` and the installed renderer, as `CLAUDE.md`'s Commands table says.

**Spec:** `docs/superpowers/specs/2026-11-26-phase2-plan6-lamps-lit-design.md` (approved 26 Nov 2026, commit `e3e6398`). Binding: its §4 goals and anti-goals, §5 constraints, §6 design, §8 done condition. Evidence: `docs/audit/2026-11-26-luxcore-lamp-tools.md` and `docs/audit/lamps-lit/` (the stop-glass spike's report and scripts, the dusk light-group report and worker, `sky-by-elevation/sky2_elev.py`). Binding where the spec is silent: `CLAUDE.md` (hard rules, requirement IDs, Commands), `docs/scene-contract.md` §7, §8, §13, `docs/look-rules.md`, and the Plan 4 and Plan 5 plans for how runs and verdicts are done.

## Before you start (coordinator, once)

**Worktree** (memory `sh3d-worktree-setup`). Check that the main checkout still has `vendor/`, `.venv/`, `golden/scenes/`, `golden/local-scenes.json` and `plugin/tools/gltf-validator/node_modules/` (`ls -d` each), then:

```bash
cd /home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu
W=.claude/worktrees/phase2-plan6-lamps-lit
git worktree add -b phase2-plan6-lamps-lit $W main
ln -s /home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu/vendor $W/vendor
ln -s /home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu/.venv $W/.venv
ln -s /home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu/golden/scenes $W/golden/scenes
ln -s /home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu/golden/local-scenes.json $W/golden/local-scenes.json
ln -s /home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu/plugin/tools/gltf-validator/node_modules $W/plugin/tools/gltf-validator/node_modules
cd $W
uv venv --python 3.13 render-core/.venv && uv pip install --python render-core/.venv/bin/python -e 'render-core[test]'
FLAKY='not (sky_layer_marks and gpu) and not sky_colour_image_matches_the_rendered_sky and not the_sphere_is_not_seen'
render-core/.venv/bin/pytest -q render-core/tests plugin/tools/test_compare.py plugin/tools/test_look_pages.py plugin/tools/test_lamp_views.py -k "$FLAKY" > <scratch>/baseline.txt 2>&1; tail -3 <scratch>/baseline.txt   # all pass
```

Then EnterWorktree by path. Never symlink `render-core/.venv` (main's is an editable install of main's code).

**`$SUITE`** (pytest's rootdir is `render-core/`, so flaky tests are left out with `-k`, never `--deselect`; memory `sh3d-pytest-node-ids`):

```bash
render-core/.venv/bin/pytest -q render-core/tests plugin/tools/test_compare.py plugin/tools/test_look_pages.py plugin/tools/test_lamp_views.py -k "$FLAKY"
```

**`$EXPORTCONFIG`** (after any edit of `config/tunables.json`; the plugin packs every tunable): `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew test --tests '*ExportConfigTest*'`.

**Paths**
- `<scratch>`: the coordinator's session scratchpad; reports and long outputs go there.
- `PREV`, Plan 5's comparison run (renderer 0.6.0, 14 cases): `C:\Users\Suhayb\AppData\Local\Sunroom\compare\20261126-005636`, WSL `/mnt/c/Users/Suhayb/AppData/Local/Sunroom/compare/20261126-005636`. Read only.
- `PREV_CALIB`, Plan 5's calibration run: `...\compare\20261126-004750-calibration`. Read only.
- `SPIKE`: `...\compare\plan6-stopglass-20261126-173947` (`measures.json`, per-case `glows.json`); `GROUPS`: `...\compare\plan6-dusk-groups-20261126-173417`. Read only.
- `RUN`, `CALIB_RUN`: this plan's comparison and calibration runs (Task 9).

**Teardown, after the merge only:** `rm` the five symlinks by their literal absolute paths (never through a variable), then `git worktree remove .claude/worktrees/phase2-plan6-lamps-lit`, then `git branch -d phase2-plan6-lamps-lit`.

## How the coordinator runs this plan

- **Dispatch:** each task to a fresh subagent with the task's text, the Global Constraints, the Review Focus and the Choices table; then a fresh reviewer (it may run on a cheaper model, except for opus tasks). Use the model on the task's **Model:** line, the cheapest that keeps accuracy. Every subagent reports in a file of at most 40 lines in `<scratch>` and returns its path. Keep yourself and every subagent under about 70 % of context: hand work over as files, send long output to files, read tails.
- **Order:** 1 → 2 → 3 (all edit `lamps.py`, `scene_loader._add_lamps` and `test_lamp_glow.py`), then 4 → 5 → 6 → 7 → 8, one at a time (1, 4 and 10 edit `config/tunables.json`; 1 to 6 and 10 append to `docs/decisions.md`). Then 9 → 10 → 11 → 12 → 13 → 14.
- **Windows is one job at a time** (SH3D's `javaw.exe` or the GPU): Task 8 Step 5, Tasks 9 and 10, the renders of Task 11 and any fix round. If `install_windows.sh` refuses because a renderer runs, ask Suhayb one question: "Please close Sweet Home 3D (every window) so I can install the renderer. Done?" Options: **Done** / **Not now**.
- **Suhayb types nothing in this plan except his answers.** There is no hands-on checklist: the plugin does not change and nothing is installed on his side. Pages open from **Win+R** with the complete path; as alternatives give PowerShell `Start-Process "C:\…\look\index.html"` and CMD `start "" "C:\…\look\index.html"`.
- **Verdicts** are coordinator steps (Task 12), never subagent work, asked with AskUserQuestion, up to four per call, as multiple choice. Each question stands on its own: the rule ID and title, what to look at, one line each on pass and fail, the page's complete Windows path with its anchor, and "compare with the GPU before column". Whole-frame rules (CW1, CW2, CW4, CW5, CW6, EX1, EX3, EX5, MT10) need whole frames beside their crops on the page. A free-text answer that is a question or a finding gets an answer (compare the GPU before column if he suspects a regression), then the same verdict is asked again; never record an option he did not pick.
- **Commits:** one concern each, requirement IDs in the message, ending with the committing model's Co-Authored-By line (opus: `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`; a sonnet or haiku subagent names its own model). A non-obvious choice gets a `docs/decisions.md` row (date, decision, why, alternatives) in the commit that makes it.
- **Stops** go to the coordinator, who brings each to Suhayb as one multiple-choice question, after all independent work is done (memory `keep-working-while-away`): Task 2 Step 1, Task 3 Step 6, Task 4 Step 1, Task 10 Step 3, Task 11 Steps 1–7, Task 12 Step 4.

## Global Constraints

- Renderer **0.7.0** (`render-core/sunroom_render/__init__.py` `__version__` and `render-core/pyproject.toml` `version`). The plugin stays 0.3.0; `MIN_RENDERER` stays "0.3.0"; protocol v1, the exporter, the schema and `plugin/src/main` are not touched. `plugin/src/windowsTest` (test code) gains the twilight case.
- LuxCore 2.10.1 (`pyluxcore`), Python 3.13, no new dependency.
- New values in `config/tunables.json` only, read through `CONFIG.tunables`, never typed into code or tests: `checks.glowPlannedMin` **0.95** and `checks.glowPlannedMax` **1.05** ([TH-54], proposed in `docs/requirements/review.md` §10 until the workbook carries it); `sky.elevationFactors`, `sky.elevationFactorsTurbidity` (6) and `sky.twilightFactors` (Task 4); `render.nightBelowSkyFactor` only if Task 10 needs it. Every other tunable keeps its value.
- `config/tunables.json` holds only numbers in nested objects (the plugin's `generateExportConfig` refuses anything else, and `ExportConfigTest` checks every leaf). A table is an object keyed by the elevation in degrees written as a decimal string (`"-2"`, `"0.5"`, `"45"`), never an array.
- Unchanged: a lamp that is off, glass that does not glow, a `--no-glow` (`lamps.glow` 0) build, the sky marker, a night package's sky (`sky.textureNightFactor`, no `sky2`), the sky picture's colours, the meter and white point's light mask, the sun light. A 0.6.0 `final.npz` re-tones exactly as before.
- Anti-goal bars (spec §4), read in Task 11: [TH-54] on every glow measured; [TH-50] on every calibration patch (±5 %, `checks.lampLightChangeMax`; the 5-seed rule of spec §4 goal 2); no case's `noise:<case>` mark failing against `PREV` ([TH-52]: `checks.noiseIncreaseMax` plus the allowances); the room's light against `PREV` explained by k·t; previews within TH-04.
- Requirement IDs in test names and commits: AC-11-4, TH-50, TH-54 (the glow); AC-12-3, TH-11 (the sky); UC-41 (tools and cases); UC-20, TH-52 (noise); TH-04 (previews).
- Never edit `vendor/` (search it with `grep -a`, memory `sh3d-sources-need-grep-a`). `PREV`, `PREV_CALIB`, `SPIKE` and `GROUPS` are read only. Suhayb's home and its renders never go in git.

## Review Focus

1. **The sun flag, not the elevation, decides day or night:** a package with `sun.enabled` false keeps the night sky (`textureNightFactor`, no `sky2`, no twilight factor) whatever its direction; one with `enabled` true at −4.2° gets k(0)·t(−4.2°) → Task 5.
2. **An elevation outside a table's rows** (above the top row, or below the lowest twilight row while the sun is still on) is held at the end row and never raises; a table key that is not a number names itself in the error → Task 4.
3. **A glowing glass with no vertex normals, or with zero-area triangles:** f comes from the winding, is 1 when nothing subtends a solid angle, and never divides by zero → Task 1.
4. **An unreadable sky picture by day below the horizon** falls back to the physical sky, which then fades by t(e) too → Task 5.
5. **Previews below the horizon** paint the sky with the same factor as the final image, so the windows do not jump when the final arrives or Brightness moves → Task 6.

## Choices the spec left to the builder (§10), made here

| Choice | Made | Why |
| --- | --- | --- |
| f | Computed per glow in planning: `ArchGlassMaterial_EvalSpecularTransmission`'s factor per glowing triangle, weighted by the solid angle it subtends at the cover's power-weighted source position (`Cover.centre`) | A constant 1 would let an inside-out lamp pass 1/0.911 of today's light (the fixtures test inside-out glass); the spike's formula is known |
| Inner-glow rule | Per source, the glows its planning rays leave through; when there are two or more, every one but the largest by glowing area is inner | The camera sees the hanging light's bulb along lines that never pass its source, so "a source ray crosses A then B" cannot find it; the rule reproduces the spike's V2i set, and a wrong "inner" costs only a leak that [TH-50] bounds (Task 3 checks both) |
| Bulb meshes | Stop-glass with what they pass today: glass, `kt` and `kt` (f 1: the source sits on the glass, so f has no side to weigh); opaque, `kt` and `transparency.shadow` black (a black emitter that blocks as before) | Spec §6.2's second option; it removes the night clamp's drag on the mesh's own lit surface; confirmed on the sits-on fixture (Task 2) and Tiny Flat (Task 11) |
| Sun elevation | `degrees(asin(direction.z / |direction|))` of `environment.sun.direction`, not `elevation_deg` | The direction is what LuxCore's sun and `sky2` use, and what the exporter compares with TH-11 (`SunSky.java:65`: `sin(elevation) > TH-11`); `test_scene_loader.sky_package` writes no `elevation_deg` |
| k(e) rows | 0° to 90°, rows chosen by the tool's midpoint check (linear interpolation within 1 % of a measurement); below 0° k is k(0) | Spec §6.5; LuxCore's `sky2` is flat below the horizon (0.0835 to 0.0824) |
| Turbidity | One table, at 6 | The exporter writes the constant `SunSky.TURBIDITY` = 6 (`plugin/src/main/java/sh3dgpu/exporter/SunSky.java:40`); a package at another value gets spec §6.5's note (Task 5) |
| Twilight source | USNO Circular 171 (Janiczek and DeYoung, 1987), fetched; another measured, cited curve only if it cannot be fetched | Spec §6.5 names it; Task 4 stops if no source is fetched |
| `sky2`'s gain | `scene.lights.sky.gain`, set only below the horizon | Spec §6.5: unchanged above it; Task 5 checks the name in the binary and proves it on a render |
| Painted sky | A factor, `final.npz`'s optional `sky_paint_factor` (t(e) below 0°, 1 above), echoed in the tone record as `skyPaintFactor` and applied in `tone._sky_colour` | A file without it (0.6.0) loads None and tones as before; the sky layers keep their meaning |
| Clamp in twilight | Task 10: day clamp against night clamp on `example7-twilight` and `example7-dusk` by [TH-52]'s rule; a `render.nightBelowSkyFactor` only if the day clamp breaks it | Spec §6.7 |
| Step at TH-11 | Measured on copies of the twilight package with the sun at −4.2° (on) and −4.4° (off), not new Java cases | The package's sun block is all that changes |
| Twilight crops | `tw-lampwall` (the `dk-lampwall` box) and `tw-full` (whole frame); `dk-full` gains EX5 | EX5 is judged on the whole frame (memory `verdict-pages-need-whole-frames`) |
| Light against `PREV` | `compare.against_previous` gains `room`: the ratio over pixels where neither run's `measure.npz` emission is above 0 | The glows (4 × brighter) and the sky seen directly would hide the room's light in `meanLuminance` |
| TH-54 measure | A kept audit script (`docs/audit/lamps-lit/glow_at_plan.py`, from the spike's `measure.py` and `analyse_glows.py`): per lamp, the mean `EMISSION` luminance over its glow's core (the mask eroded 2 px) over its outer glow's planned luminance | Spec §8 asks the figures, not a product tool |
| Contract section | The sky picture's gain is documented in contract **§7** (Environment); the spec says §6 | §6 is the camera |

---

### Task 1: Glowing glass is stop-glass; f; the [TH-54] bars

**Model:** sonnet. Well-specified properties, a known formula, tests that render.

**Files:**
- Modify: `render-core/sunroom_render/materials.py` (add `stop_glass_props`), `render-core/sunroom_render/lamps.py` (`Glow`, `_cover_glows`; add `archglass_shadow_transmission`, `shadow_factor`, `planned_radiance`), `render-core/sunroom_render/scene_loader.py` (`_add_lamps` and its docstring)
- Modify: `config/tunables.json` (`checks`: `"glowPlannedMin": 0.95`, `"glowPlannedMax": 1.05`), `docs/decisions.md` (one row)
- Modify: `render-core/tests/fixturegen.py` (gains `turned`, moved unchanged from `test_lamp_glow.py:129`, which then imports it, so `test_lamps.py` can use it too)
- Test: `render-core/tests/test_lamp_glow.py`, `render-core/tests/test_lamps.py`, `render-core/tests/test_materials.py`

**Interfaces:**
- Produces: `materials.stop_glass_props(name: str, kt: Sequence[float], shadow: Sequence[float]) -> dict[str, object]`: `type` `glass`, `kt`, `kr` [0, 0, 0], `interiorior` 1.0, `exteriorior` 1.0, `transparency.shadow` = `shadow` (always set; black blocks).
- Produces: `lamps.archglass_shadow_transmission(ior: float, cos_theta: float) -> float`: 1 when `cos_theta` > 0 (the ray arrives on the shading normal's side), else 1 − (1 + (1 − c_e)²) c_e with c_e the dielectric Fresnel term at `ior` for −`cos_theta` (the spike's `arch_trans_factor`).
- Produces: `lamps.shadow_factor(tris: np.ndarray, normals: np.ndarray | None, source: np.ndarray, ior: float) -> float`: tris (T, 3, 3), per-corner normals (T, 3, 3) or None (then the winding's); per triangle cos θ between its shading normal and (centroid − source)/|…|, weight = area × |cos of the geometric normal| / distance²; the weighted mean; 1.0 when the weights sum to 0.
- Produces: `Glow.shadow_factor: float` (default 1.0; in `__eq__`), set by `_cover_glows` from the glass's `KHR_materials_ior` (`materials.DEFAULT_IOR` when absent) at `cover.centre`.
- Produces: `lamps.planned_radiance(colour: Sequence[float], power_W: float, area_m2: float, efficacy: float) -> np.ndarray` = colour × power_W × efficacy / (π × area_m2) (a sphere bulb: area 4π r²).
- Consumes: `lamps.plan_glows`, `materials.material_props`, `materials.drawn_as_glass`.

- [ ] **Step 1: Write the failing tests.**
  - `test_materials.py`: `test_AC_11_4_stop_glass_is_glass_at_ior_1_that_reflects_nothing` — the five keys above, `shadow` passed through.
  - `test_lamps.py`: `test_AC_11_4_archglass_passes_all_from_the_front_and_0_911_from_the_back`: `archglass_shadow_transmission(1.55, 0.5) == 1.0`; `archglass_shadow_transmission(1.55, -1.0) == pytest.approx(1 - (1 + (1 - r) ** 2) * r, abs=1e-6)` with `r = (0.55 / 2.55) ** 2` (0.9112).
  - `test_lamps.py`: `test_AC_11_4_f_weighs_the_glass_by_the_solid_angle_it_shows_its_source` on the `"glass"` globe: as made `glow.shadow_factor == pytest.approx(1.0)`; inside out (`turned(pkg, globe, 1)`, normals flipped too) `≈ 0.9112` within 0.005; every 40th triangle turned (`turned(pkg, globe, 40)`: winding only, the vertex normals kept, so the shading normal is unchanged) equal to the as-made value within 0.005.
  - `test_lamps.py`: `test_AC_11_4_f_uses_the_winding_without_normals_and_is_1_with_no_solid_angle` (Review Focus 3): `shadow_factor` of the globe's triangles with `normals=None` equals the as-made value within 0.005; of three zero-area triangles is exactly 1.0, with no warning (`np.errstate(all="raise")`).
  - `test_lamp_glow.py`: rewrite `test_AC_11_4_a_lamp_inside_glass_glows_for_the_camera_and_keeps_its_sphere_light`: the `GLASS_KEYS` line becomes the glow's `type` `glass`, `kt` [0.9, 0.8, 0.7], `kr` [0, 0, 0], both IORs 1.0, `transparency.shadow` == kt × `glow.shadow_factor`; the emission asserts stay.
  - `test_lamp_glow.py`: `test_AC_11_4_glowing_volume_glass_is_stop_glass_that_still_blocks_shadow_rays`: the `"glass"` package with `KHR_materials_volume` added to the lamp glass's material (`pkg.gltf.json["materials"]`); its glow's `transparency.shadow` is [0, 0, 0] and its `kt` the base colour.
  - `test_lamp_glow.py`: `test_AC_11_4_TH_54_glowing_glass_shows_its_planned_radiance_with_the_night_clamp`, over `"glass"` and `"glass-opaque"` at `GLOW_CAMERA`: the mean `EMISSION` luminance over a box wholly inside the glow (the existing `[22:26, 30:34]` for the globe; the implementer picks the band's from the `EMISSION` image) over `luminance(lamps.planned_radiance(glow.colour, glow.power_W, glow_area, efficacy))` lies in `[checks.glowPlannedMin, checks.glowPlannedMax]`; the night clamp stays on (fixtures are night packages).
  - `test_AC_11_4_a_lamp_at_0_w_or_black_glows_nothing` gains: the properties equal the `GLOW_OFF` build's (anti-goal: an off lamp's glass drawn as today).
- [ ] **Step 2: Run them; expect FAIL.** `render-core/.venv/bin/pytest -q render-core/tests/test_materials.py render-core/tests/test_lamps.py render-core/tests/test_lamp_glow.py -k "stop_glass or archglass_passes or f_weighs or f_uses or inside_glass_glows or volume_glass or TH_54 or 0_w_or_black"`
- [ ] **Step 3: Implement.**
  - The functions above; `_cover_glows` sets `shadow_factor` on each cover glow.
  - `_add_lamps`: a cover glow whose material is drawn as glass gets `stop_glass_props(name, kt, shadow)` in place of `material_props`' glass keys: `kt` = the material's `kt`; `shadow` = kt × `glow.shadow_factor` for `archglass`, [0, 0, 0] for `glass` (volume). Bulb-mesh glows stay as today until Task 2. Then `camera_glow_props` unchanged.
  - Add the two `checks`. Update `_add_lamps`' and `camera_glow_props`' docstrings (the glass now stops the camera on every sample; the side matters only for f).
- [ ] **Step 4: Run the tests, `$SUITE` and `$EXPORTCONFIG`; expect PASS.** Every existing glow test must still pass unchanged in its assertions about the room, in particular `test_AC_11_4_TH_50_each_lamp_lights_the_room_as_with_the_glow_off` (every body, as made, inside out and mixed: goal 2 at `checks.lampLightChangeFixtureMax`), `..._a_glow_moves_neither_the_white_point_nor_the_exposure`, `..._a_mirror_shows_a_glowing_lamp_as_with_the_glow_off` and `..._glow_off_builds_the_scene_of_renderer_0_4_0`. If one fails, report it; do not loosen it.
- [ ] **Step 5: Count** the glowing covers whose glass is `glass` (volume) in every package of `PREV` (`<case>/gpu/*.sh3d_render.json`) and `PREV_CALIB`'s lamp homes, with `plan_lamps` and `plan_glows`; put the count in the report and in the decisions row (spec §6.1).
- [ ] **Step 6: Record** a `docs/decisions.md` row: stop-glass for glowing glass, f computed per glow (Choices table), the volume-glass count. Alternatives: spec §9.1.
- [ ] **Step 7: Commit** — `Glowing lamp glass stops every camera ray and passes shadow rays as archglass did (stop-glass, f); TH-54 bars in checks (AC-11-4, TH-50, TH-54)`.

### Task 2: Bulbs — sphere bulbs and bulb meshes as stop-glass

**Model:** sonnet. Two small material changes, one measured choice.

**Files:**
- Modify: `render-core/sunroom_render/materials.py` (`bulb_props`; remove `BULB_IOR`), `render-core/sunroom_render/scene_loader.py` (`_add_lamps`, the bulb-mesh branch), `docs/decisions.md`
- Test: `render-core/tests/test_lamp_glow.py`

**Interfaces:**
- Consumes: `materials.stop_glass_props`, `lamps.planned_radiance` (Task 1).
- Produces: `bulb_props(name, colour, power_W, efficacy, both_sides)` (signature unchanged) = `stop_glass_props(name, [1, 1, 1], [1, 1, 1])` plus `camera_glow_props`. A bulb-mesh glow (`Glow.bulb`) is drawn with `stop_glass_props(name, kt, shadow)`: glass (`drawn_as_glass`), kt and shadow its `kt`; opaque, both [0, 0, 0]; plus `camera_glow_props`.

- [ ] **Step 1: Measure the two drawings of an opaque bulb mesh** on the `"sits-on"` fixture (WSL, CPU): (a) today's own material plus the glow, (b) black stop-glass plus the glow. For each: the mean `EMISSION` luminance over the ball's central pixels over its planned luminance (night clamp on), and `room_ratios` against the glow-off build. Pick (b) if it is within [TH-54] and within `lampLightChangeFixtureMax`; else (a) if (a) is; else **stop** with both figures. Put the figures in the report.
- [ ] **Step 2: Write the failing tests.**
  - Rewrite `test_AC_11_4_a_bulb_glows_inside_its_shade_and_never_touches_it`: the bulb's `type` `glass`, `kt` [1]*3, `kr` [0]*3, both IORs 1.0, `transparency.shadow` [1]*3; the rest stays.
  - `test_AC_11_4_an_opaque_bulb_mesh_is_a_black_emitter_that_still_blocks_its_light` (`"sits-on"`): the mesh's glow `kt` and `transparency.shadow` [0, 0, 0] (if Step 1 picked (b)); `room_ratios` within `CHANGE_MAX`.
  - `test_AC_11_4_a_glass_bulb_mesh_passes_what_it_passed`: `"sits-on"` with the ball's material swapped for the lamp glass (`lamp_glass_colour` (0.9, 0.8, 0.7)): `kt` and `transparency.shadow` both [0.9, 0.8, 0.7].
  - `test_AC_11_4_TH_54_bulbs_show_their_planned_radiance_with_the_night_clamp`, over `"bare"` (sphere bulb: area 4π r², r = `plan.bulb_radius_m`) and `"sits-on"` (the mesh's area): a camera the implementer places (constant `BULB_CAMERA`) so the bulb spans at least 8 px; the mean `EMISSION` luminance over its central 4 × 4 pixels over the planned luminance lies in `[glowPlannedMin, glowPlannedMax]`.
- [ ] **Step 3: Run them; expect FAIL.** `render-core/.venv/bin/pytest -q render-core/tests/test_lamp_glow.py -k "bulb"`
- [ ] **Step 4: Implement**; update both docstrings (`bulb_props` no longer passes rays three times in four).
- [ ] **Step 5: Run the tests and `$SUITE`; expect PASS** (the mirror test with `"bare"` and the TH-50 tests included).
- [ ] **Step 6: Record** a `docs/decisions.md` row: the bulb drawings, Step 1's figures, f 1 on glass bulb meshes. Alternatives: today's own material plus the glow.
- [ ] **Step 7: Commit** — `Bulbs stop every camera ray: sphere bulbs pass every other ray, bulb meshes pass what they passed (AC-11-4, TH-50, TH-54)`.

### Task 3: Inner glows

**Model:** sonnet. A planning rule with a fixture and a check against the spike's set.

**Files:**
- Modify: `render-core/tests/fixturegen.py` (`LAMP_BODIES` gains `"bulb-in-band"`), `render-core/sunroom_render/lamps.py` (`Glow.inner`, `_cover_glows`), `render-core/sunroom_render/scene_loader.py` (`_add_lamps`), `docs/decisions.md`
- Test: `render-core/tests/test_lamps.py`, `render-core/tests/test_lamp_glow.py`, `render-core/tests/test_fixturegen.py` (if it lists the bodies)

**Interfaces:**
- Produces: fixture body `"bulb-in-band"`: the glass side band of `"glass-opaque"` without its opaque cap (open at both ends) plus a glass icosphere of radius 0.03 m round `LAMP`. One source; its light leaves through the band (about 45 % of the rays) and the bulb's caps (the rest).
- Produces: `Glow.inner: bool` (default False; in `__eq__`). In `_cover_glows`, for each source the set of glow primitives its rays leave through; where a source has two or more, every one but the largest by glowing area is inner. Bulb-mesh glows are never inner.
- Produces: `_add_lamps` sets `scene.materials.g<p>.visibility.indirect.specular.enable` true on an inner glow (diffuse and glossy stay false).

- [ ] **Step 1: Write the failing tests.**
  - `test_lamps.py`: `test_AC_11_4_a_glass_bulb_inside_a_glowing_band_is_an_inner_glow`: both primitives glow; the bulb's `inner` is True, the band's False.
  - `test_lamps.py`: `test_AC_11_4_two_globes_with_a_source_each_have_no_inner_glow` (`"two-globes"`, `lamp_sources=2`) and `test_AC_11_4_double_glass_has_no_inner_glow` (its inner shell does not glow, as before).
  - `test_lamp_glow.py`: `test_AC_11_4_an_inner_glow_is_seen_through_its_outer_glass` (`"bulb-in-band"`): the props above; then a render from a camera that sees the bulb's top cap through the band (for example from (2.0, 2.5, 2.4) towards `LAMP` + (0, 0, 0.02)): the mean RGB luminance over a box where the cap shows through the band (check in the test that the band glows there in `EMISSION`) is at least 1.5 × the same with every glow's `inner` forced False (monkeypatch `scene_loader.lamps.plan_glows` to return `dataclasses.replace(g, inner=False)`).
  - `test_AC_11_4_TH_50_each_lamp_lights_the_room_as_with_the_glow_off` gains `"bulb-in-band"` among its bodies (the leak through the window's archglass stays within `CHANGE_MAX`).
- [ ] **Step 2: Run them; expect FAIL.** `render-core/.venv/bin/pytest -q render-core/tests/test_lamps.py render-core/tests/test_lamp_glow.py render-core/tests/test_fixturegen.py -k "inner or two_globes or double_glass or TH_50 or every_lamp_body"`
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the tests and `$SUITE`; expect PASS.**
- [ ] **Step 5: Check the rule against the spike.** Run `plan_lamps` and `plan_glows` on `PREV\example7-lamps-day\gpu\*.sh3d_render.json` and `PREV_CALIB\calib-lamp-glass-opaque\...`. The inner set must be the spike's V2i set (`docs/audit/lamps-lit/stop-glass-report.md`): g3959, g3964, g3969 (the hanging lights' bulb glass), g3948, g3981, g4007 (the uplights' small glass), and calib g30. Also list every inner glow of every other `PREV` package and `PREV_CALIB` lamp home.
- [ ] **Step 6: Stop** if the sets differ (a glow missing, or a glow the camera sees directly flagged), with the primitives, their lamps and areas. Suhayb chooses: "Keep this rule and judge it in the verdicts" / "Stop and rethink".
- [ ] **Step 7: Record** a `docs/decisions.md` row: the rule (Choices table), Step 5's sets. Alternatives: spec §9.2, and "a source ray crosses A then B". Commit twice — `Add a lamp fixture with a glass bulb inside a glowing band (AC-11-4)` and `A glow seen only through another glow of its lamp shows after a specular bounce (inner glows) (AC-11-4, TH-50)`.

### Task 4: The sky factor tables — k(e) measured, t(e) cited

**Model:** sonnet. A fetch with a citation, a measuring tool, a small module.

**Files:**
- Create: `render-core/tools/sky_by_elevation.py` (from `docs/audit/lamps-lit/sky-by-elevation/sky2_elev.py`), `render-core/sunroom_render/sky_factors.py`, `docs/audit/lamps-lit/twilight-source.json`, `render-core/tests/test_sky_factors.py`
- Modify: `config/tunables.json` (`sky`), `render-core/tests/fixturegen.py` (add `sun_at`), `docs/decisions.md`

**Interfaces:**
- Produces: `sky_by_elevation.py [--turbidity 6] [--rows SPEC] [--samples 512] [--check]`: per row, `sky2` alone (no sun) over a white matte plane, PATHCPU, Rec. 709 luminance over that at 45°; prints `{"turbidity": 6, "elevationFactors": {"0": ..., ..., "90": ...}, "check": [...]}`; `--check` also measures every midpoint between rows and exits 1 when linear interpolation misses it by more than 1 %.
- Produces in `sky_factors.py`:
  - `factor_table(block: dict) -> tuple[np.ndarray, np.ndarray]`: elevations (sorted, float) and values; `ValueError` naming the key when a key is not a number or a value is not above 0.
  - `sun_elevation_deg(sun: dict) -> float` (from `direction`, Choices table).
  - `elevation_factor(elevation_deg: float, tunables: dict) -> float`: k, linear in `sky.elevationFactors` at max(e, 0), held at the end rows.
  - `twilight_factor(elevation_deg: float, tunables: dict) -> float`: t, 1 at e ≥ 0, log-linear between rows of `sky.twilightFactors` below 0, held at the lowest row.
  - `sky_factor(elevation_deg: float, tunables: dict) -> float` = k(max(e, 0)) × t(e); `paint_factor(elevation_deg: float, tunables: dict) -> float` = t(e).
- Produces: `fixturegen.sun_at(render: dict, elevation_deg: float) -> dict`: sets `environment.sun` `direction` [0, −cos e, sin e], `elevation_deg` e, `enabled` sin e > TH-11 (from `load_config().thresholds`), and a physical sky's `sky.mode` "physical" or "none" as the exporter writes it (`SunSky.java:82`); returns `render`.
- Produces: `docs/audit/lamps-lit/twilight-source.json`: `{"source": <citation>, "url": ..., "fetched": "2026-11-..", "quantity": ..., "unit": "lux", "values": {"<elevation deg>": <illuminance>, ...}}`, the source's own numbers (from its table, or computed from its published coefficients, which the file then holds too).

- [ ] **Step 1: Fetch the twilight source.** USNO Circular 171 (Janiczek and DeYoung, 1987, *Computer programs for sun and moon illuminance*), or, if it cannot be fetched, another measured, cited curve of sky or global illuminance against solar elevation down to −6° at least. Write `twilight-source.json`. **Stop** if no source can be fetched: the coordinator asks Suhayb "No twilight curve could be fetched; use LuxCore's sunset level held flat below 0° until one is found, or name a source?" Options: **Hold flat for now** / **I'll name a source** / **Stop**.
- [ ] **Step 2: Measure k.** Run `render-core/.venv/bin/python render-core/tools/sky_by_elevation.py --check > <scratch>/k-table.json` (WSL CPU); exit 0. Its rows must reproduce the audit's figures (`docs/audit/2026-11-26-luxcore-lamp-tools.md`: 30° 0.860, 15° 0.605, 5° 0.318, 3.87° 0.271, 0.5° 0.103, 0° 0.0835) within 2 %. Report the measurement noise (two `--samples` settings or seeds).
- [ ] **Step 3: Write the tables** into `config/tunables.json`: `sky.elevationFactors` (the tool's rows), `sky.elevationFactorsTurbidity` 6, `sky.twilightFactors` = the source's value at e over its value at 0°, from 0° down to at least −6°, rounded to 4 significant digits ("0" is 1).
- [ ] **Step 4: Write the failing tests** in `test_sky_factors.py`:
  - `test_AC_12_3_k_is_1_at_45_degrees_and_matches_the_measured_sky` — k(45) == 1.0; k(42.85), k(15), k(3.87), k(0) within 2 % of the audit's 0.987, 0.605, 0.271, 0.0835; k(−3) == k(0).
  - `test_AC_12_3_the_twilight_table_is_the_cited_source_over_its_0_degree_value` — for every row of `sky.twilightFactors`, t(e) equals `values[e] / values["0"]` of `twilight-source.json` within 0.05 % (rounding).
  - `test_AC_12_3_t_is_1_at_and_above_0_and_log_linear_between_rows` — t(0) == t(10) == 1; at the midpoint of two rows t == sqrt(t1 × t2) within 1e-9.
  - `test_AC_12_3_the_sky_factor_is_continuous_from_TH_11_to_90_degrees` — e from asin(TH-11) in degrees to 90 in steps of 0.01°: |ln f(e + 0.01) − ln f(e)| < 0.02 throughout, and f just below 0 equals k(0) within 1e-6.
  - `test_AC_12_3_an_elevation_outside_the_rows_is_held_at_the_end_row` (Review Focus 2) — k(95) == k(90); t one degree below the lowest row == t at that row; no exception.
  - `test_AC_12_3_a_broken_factor_table_names_the_bad_key` — `factor_table({"0": 1, "x": 2})` raises `ValueError` whose text contains `"x"`; a value of 0 likewise.
  - `test_AC_12_3_the_suns_elevation_comes_from_its_direction` — `sun_elevation_deg({"direction": [0, -cos 30°, sin 30°]}) == approx(30)`; a non-unit direction gives the same; `elevation_deg` absent is fine.
- [ ] **Step 5: Run them; expect FAIL**, then implement `sky_factors.py` and `sun_at`; run again with `$SUITE` and `$EXPORTCONFIG`; expect PASS.
- [ ] **Step 6: Record** a `docs/decisions.md` row: the k rows and the tool's worst midpoint error, the twilight source (citation, URL, date, what quantity), t(−2°) and t at TH-11's elevation. Alternatives: spec §9.3 B.
- [ ] **Step 7: Commit** — `The sky's light by sun elevation: k(e) measured on LuxCore's sky, t(e) from a cited twilight curve (AC-12-3, TH-11)`.

### Task 5: The sky gains in the loader, for both sky kinds

**Model:** sonnet. Two gains, property and render tests.

**Files:**
- Modify: `render-core/sunroom_render/scene_loader.py` (`_add_sky`, `_add_sky_texture`, a note constant), `docs/decisions.md`
- Test: `render-core/tests/test_scene_loader.py`

**Interfaces:**
- Consumes: `sky_factors.sun_elevation_deg`, `sky_factor`, `twilight_factor`, called through the module (`sky_factors.<name>`) so tests can patch them; `fixturegen.sun_at` (Task 4).
- Produces: by day (`sun.enabled`) the picture's `gain` = `texture.gain` × `sky_factor(e)`; at night unchanged (`texture.gain` × `textureNightFactor`). By day `sky2` gets `scene.lights.sky.gain` = [t(e)] × 3 when e < 0, and no `gain` property otherwise. The sky marker is unchanged.
- Produces: `SKY_TURBIDITY_NOTE = "sky: the elevation factors are for turbidity {table:g}; the package's is {turbidity:g}"`, in `notes` when a day package's `sun.turbidity` differs from `sky.elevationFactorsTurbidity` (the factors still apply).

- [ ] **Step 1: Check the property name** in the binary: `grep -a -c` for the `sky2` light's gain parsing in `render-core/.venv/lib/python3.13/site-packages/pyluxcore/*.so` (as the audit did); report what was found.
- [ ] **Step 2: Write the failing tests.**
  - `test_AC_12_3_the_sky_picture_follows_the_physical_sky_by_elevation`, over e in 60, 42.85, 15, 3.87, 0.5, −2, −4.2: `sky_package` with the sun set by `sun_at`; the `infinite` light's gain == `SKY_GAIN * sky_factor(e)` (rel 1e-6).
  - `test_AC_12_3_the_physical_sky_is_unchanged_above_the_horizon_and_fades_below`: fixture `make_package(sun=True)` with `sun_at(10)`: no `scene.lights.sky.gain`; with `sun_at(-2)`: [t(−2)] × 3.
  - `test_AC_12_3_luxcore_dims_sky2_by_its_gain`: a white floor under `sky2` alone at −2° (no point light), rendered twice, the second build with `sky_factors.twilight_factor` monkeypatched to return 1.0: the first's mean luminance over the second's == t(−2) within 5 % (LuxCore honours the property, so the property tests are not vacuous).
  - `test_AC_12_3_the_sun_flag_decides_day_or_night` (Review Focus 1): `enabled` false with a direction at +10°: the picture's gain is `SKY_GAIN * NIGHT_FACTOR`, no `sky2`; `enabled` true at −4.2°: gain `SKY_GAIN * k(0) * t(-4.2)`.
  - `test_AC_12_3_an_unreadable_picture_below_the_horizon_falls_back_to_a_fading_physical_sky` (Review Focus 4): an unreadable picture at −2° by day: the note as today, and `sky2` with gain [t(−2)] × 3.
  - `test_AC_12_3_a_turbidity_other_than_the_tables_is_a_note`.
  - Update `test_the_sun_stays_with_a_sky_texture` (gain `SKY_GAIN * sky_factor(60)`: `SUN_DIRECTION` is 60° up) and `test_a_night_sky_texture_is_dim` (ratio `NIGHT_FACTOR / sky_factor(60)`).
- [ ] **Step 3: Run them; expect FAIL.** `render-core/.venv/bin/pytest -q render-core/tests/test_scene_loader.py -k "sky"`
- [ ] **Step 4: Implement.**
- [ ] **Step 5: Run the tests and `$SUITE`; expect PASS.** The sky-layer tests must pass unchanged (the marker is untouched).
- [ ] **Step 6: Record** a `docs/decisions.md` row: the elevation from the direction, `sky2`'s gain name and where it is set. Commit — `A sky picture dims as the physical sky does by sun elevation, and both fade through twilight (AC-12-3, TH-11)`.

### Task 6: The painted sky below the horizon, recorded for re-tones

**Model:** sonnet. One optional layer, one factor in the composite.

**Files:**
- Modify: `render-core/sunroom_render/linear_image.py`, `render-core/sunroom_render/tone.py` (`_sky_colour`, `record`), `render-core/sunroom_render/engine.py` (both places it builds a `LinearImage` with sky layers), `docs/decisions.md`
- Test: `render-core/tests/test_tone.py`, `render-core/tests/test_linear_image.py`, `render-core/tests/test_engine.py`

**Interfaces:**
- Consumes: `sky_factors.paint_factor`, `sun_elevation_deg`.
- Produces: `LinearImage.sky_paint_factor: float | None = None`, saved as an optional 0-d float64 entry `sky_paint_factor` (left out when None) and loaded back (None when absent: files before 0.7.0). `tone._sky_colour`, after its glass step, returns `srgb_encode(f * srgb_decode(colour))` for f = `sky_paint_factor` when it is not None and below 1, else the colour exactly as today. `tone.record` adds `"skyPaintFactor"` (the factor, or None).
- Produces: the engine sets `sky_paint_factor = paint_factor(sun_elevation_deg(sun), tunables)` on every `LinearImage` it builds with sky layers, previews and final alike.

- [ ] **Step 1: Write the failing tests.**
  - `test_tone.py`: `test_AC_12_3_the_painted_sky_is_dimmed_by_the_paint_factor_in_linear_light` — one image with sky layers toned at factor 1.0 and at 0.25: where the sky mask is 1, `srgb_decode(code / 255)` at 0.25 is 0.25 × that at 1.0 within one code; where it is 0 the codes are equal.
  - `test_linear_image.py`: `test_AC_12_3_the_paint_factor_round_trips_and_an_older_file_has_none` — saved with 0.5, loads 0.5; saved with None, the archive has no `sky_paint_factor` entry and loads None.
  - `test_tone.py`: `test_AC_12_3_a_0_6_0_final_npz_retones_as_before` — an image with sky layers and no factor tones byte for byte as the same image with the factor set to 1.0; `record` gives `skyPaintFactor` None. And `engine.retone` on a job folder holding that `final.npz` writes a `final.png` equal to `tone.display` of the same image with `sky_paint_factor` 1.0.
  - `test_engine.py`: `test_AC_12_3_a_job_below_the_horizon_paints_and_records_its_twilight_factor` — fixture `make_package(sky_texture=...)`, its JSON edited with `sun_at(-2)`: `final.npz`'s `sky_paint_factor` == t(−2) and the tone record's `skyPaintFactor` the same; with `sun_at(10)`: 1.0. With `tone.display` wrapped (monkeypatch) to record each image's `sky_paint_factor`, every image the job tones, previews and final, carries t(−2) (Review Focus 5). And Brightness after the job: `engine.retone` at the job's own exposure reproduces its `final.png`, asserted as `test_AC_31_2_a_retone_at_the_same_exposure_reproduces_final_png` does (Review Focus 5: the windows stay at t(−2)).
- [ ] **Step 2: Run them; expect FAIL.** `render-core/.venv/bin/pytest -q render-core/tests/test_tone.py render-core/tests/test_linear_image.py render-core/tests/test_engine.py -k "paint_factor or 0_6_0 or twilight_factor"`
- [ ] **Step 3: Implement**; update `linear_image.py`'s module docstring (the new optional entry) and `tone.record`'s.
- [ ] **Step 4: Run the tests and `$SUITE`; expect PASS.**
- [ ] **Step 5: Record** a `docs/decisions.md` row (the painted sky below 0°, the factor recorded; Choices table). Commit — `Below the horizon the windows' painted sky dims by the twilight factor, recorded in final.npz for re-tones (AC-12-3)`.

### Task 7: Renderer 0.7.0 and the contract

**Model:** sonnet. A version bump and the contract as built.

**Files:**
- Modify: `render-core/sunroom_render/__init__.py`, `render-core/pyproject.toml` (0.6.0 → 0.7.0)
- Modify: `docs/scene-contract.md`: §7 (the sky picture's gain: × k(e) by day, × t(e) below 0°, the elevation from `sun.direction`, the table's turbidity and its note; `sky2`'s gain below 0°; the painted sky below 0°), §8 (renderer notes: stop-glass for glowing glass with f, volume glass, sphere bulbs and bulb meshes, inner glows, the mirror note: a mirror shows a lamp's inner glows but not its outer ones), §13 (`final.npz`'s optional `sky_paint_factor` beside the 0.4.0 entries; the tone record's `skyPaintFactor`)

- [ ] **Step 1: Bump** both version strings. Run `$SUITE` (`test_protocol` checks the two agree); expect PASS.
- [ ] **Step 2: Write the contract** sections as built (Tasks 1–6), with the config names, no figures from runs yet.
- [ ] **Step 3: Commit** — `Renderer 0.7.0: the contract's lamp glow, sky by elevation and painted sky as built (AC-11-4, AC-12-3)`.

### Task 8: The twilight comparison case

**Model:** sonnet. Test code in Java and Python, crops; one Windows test run.

**Files:**
- Modify: `plugin/src/windowsTest/java/sh3dgpu/compare/ComparisonCases.java`, `ComparisonCasesWinTest.java`, `ComparisonWinTest.java` (the exported sun check)
- Modify: `plugin/tools/compare.py` (`LOOK_BOXES["wallBox"]`, `against_previous`, the module docstring), `plugin/tools/look_crops.json`
- Test: `plugin/tools/test_compare.py`, `plugin/tools/test_look_pages.py`

**Interfaces:**
- Java: `ComparisonCases.TWILIGHT = "twilight"`, `TWILIGHT_ELEVATION_DEG = -2`; `Case` accepts it (its message lists `twilight`); `applyTo` sets the camera's time by `timeForElevation(clone, TWILIGHT_ELEVATION_DEG)` as for dusk; `isNight()` stays false. `all()` adds `new Case(EXAMPLE7 + "-twilight", example7.homeFile(), example7.sha256(), TWILIGHT, Boolean.TRUE)` right after `example7-dusk`; the reference name ends `-twilight-on`.
- Python: `compare.LOOK_BOXES["wallBox"]` gains `"example7-twilight"` with the same box; `against_previous(gpu, previous_gpu)` gains `"room"`: the mean luminance ratio over the pixels where neither run's `measure.npz` emission is above 0 (None when either lacks `measure.npz`).
- Crops: `tw-lampwall` (`example7-twilight`, box [760, 100, 1020, 400], rules CW1, CW4, EX5, LT6, `curveRound` false, no teach); `tw-full` (whole frame, scale 1, rules CW1, CW2, CW4, CW5, CW6, EX5); `dk-full` gains EX5. The `source` text names the twilight crops.

- [ ] **Step 1: Write the failing Python tests.**
  - `test_compare.py`: `test_UC_41_the_twilight_case_is_measured_in_the_wall_box_after_dusk` — `compare.LOOK_BOXES["wallBox"]["example7-twilight"] == compare.LOOK_BOXES["wallBox"]["example7-dusk"]`.
  - `test_compare.py`: `test_UC_41_room_light_against_the_previous_run_leaves_emitters_out` — two synthetic runs whose emitter pixels differ 4 × and whose other pixels are equal: `room` == 1.0, `meanLuminance` above 1; a run without `measure.npz` gives `room` None.
  - `test_look_pages.py`: `test_AC_41_2_the_twilight_case_has_the_dusk_lampwall_box_and_a_whole_frame` — `tw-lampwall`'s box equals `dk-lampwall`'s; one whole frame of `example7-twilight` at scale 1 holding EX5; `dk-full` holds EX5.
- [ ] **Step 2: Run them; expect FAIL**, implement, run `$SUITE`; expect PASS (the existing crop tests too).
- [ ] **Step 3: Write the failing Windows tests** in `ComparisonCasesWinTest`:
  - `UC_41_theTwilightCaseSetsTheSunTo2DegreesBelowTheHorizonWithTheCeilingLightOn` — as the dusk test: elevation `TWILIGHT_ELEVATION_DEG` within `ELEVATION_TOLERANCE_DEG`, below 0, sin above TH-11 (the sun stays on), ceiling light `CEILING_LIGHT_ON`, the home file's SHA-256 unchanged.
  - `UC_41_lowSunAndDuskAreExample7VariantsAfterTheOthers` gains `example7-twilight` at `last + 1`, an Example7 variant with the sun up, its reference ending `-twilight-on`.
  - `UC_41_theLampCasesComeAfterDuskWithTheirViews` becomes `...AfterTwilight...`: the lamp cases, and nothing else, follow `example7-twilight`.
- [ ] **Step 4: Implement** the Java changes; in `ComparisonWinTest` the twilight package must export `sun.enabled` true and `elevation_deg` within `SUN_ELEVATION_TOLERANCE_DEG` of −2.
- [ ] **Step 5: Run** `plugin/tools/windows_test.sh --select ComparisonCasesWinTest > <scratch>/cases-wintest.log 2>&1` (Windows): exit 0. Then `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew build`: BUILD SUCCESSFUL.
- [ ] **Step 6: Commit twice** — `Add the twilight comparison case: Example7 with the sun 2 degrees below the horizon, the ceiling light on (UC-41, AC-12-3)` and `compare.py measures the twilight wall box and the room's light against the previous run; twilight crops (UC-41)`.

### Task 9: Install the branch renderer and run everything (Windows)

**Model:** haiku. Mechanical runs and collected numbers; Tasks 10 and 11 read them.

- [ ] **Step 1: Install and check.** `render-core/tools/install_windows.sh > <scratch>/install.log 2>&1` (a refusal: the coordinator asks Suhayb to close SH3D). `render-core/.venv/bin/python render-core/tools/win_e2e.py > <scratch>/e2e.json`: exit 0, `hello` says 0.7.0.
- [ ] **Step 2: Timing.** `.venv/bin/python plugin/tools/m3_check.py > <scratch>/m3.json`: exit 0 (the largest frame gap within TH-04). `.venv/bin/python plugin/tools/m3_check.py --golden > <scratch>/m3-golden.json`: exit 0, `load_s` within `checks.sceneLoadMax_s` on every home.
- [ ] **Step 3: Calibration.** `plugin/tools/windows_test.sh --select ComparisonWinTest --timeout 3600 -Dsunroom.calibration=true` (references cached), then `render-core/.venv/bin/python plugin/tools/compare.py --calibration > <scratch>/calib.json`. Note the run folder: `CALIB_RUN`.
- [ ] **Step 4: Comparison.**
  - `plugin/tools/windows_test.sh --select ComparisonWinTest --timeout 7200 -Dsunroom.compare.cases=example7-twilight` (its SunFlow and YafaRay references; SunFlow 2 to 60 min), then `plugin/tools/windows_test.sh --select ComparisonWinTest --timeout 3600` (all cached). Its exit 1 for `rent-A9`'s home hash is known (Plan 5's log); any other failure is reported.
  - Give `rent-A9` its 23 Nov package, as Plans 4 and 5 did (`docs/decisions.md`, row "Plan 4 keeps comparing `rent-A9` as it was on 23 Nov").
  - `render-core/.venv/bin/python plugin/tools/compare.py > <scratch>/compare.json`: exit 0, 15 cases, each lamp case with `gpu-noglow\`. Note the run folder: `RUN`.
- [ ] **Step 5: Extra renders for Task 11**, each with the installed renderer's CLI (`cmd.exe /c call "%LOCALAPPDATA%\Sunroom\renderer\sunroom-render.cmd" render "<json>" --measure [...]`), in folders under `RUN`:
  - `RUN\tiny-flat-35m2\gpu-noglow\`: Tiny Flat's package copied there, rendered with `--no-glow`.
  - `RUN\step\above\` and `RUN\step\below\`: copies of `example7-twilight`'s package with the sun block edited by `fixturegen.sun_at` (import it with `render-core/tests` on `sys.path`) to −4.2° (sun on) and −4.4° (sun off), the `.glb` copied beside each.
  - The light groups: `docs/audit/lamps-lit/dusk-groups/dusk_groups_worker.py` (usage in its docstring and `dusk-groups-report.md` §7) on `RUN\example7-dusk\gpu\` and `RUN\example7-twilight\gpu\` packages, into `RUN\groups\dusk\` and `RUN\groups\twilight\`. If the worker fails on 0.7.0's names, adapt a copy in `<scratch>` (not the audit file) and say so.
- [ ] **Step 6: Summary and pages.**
  - `compare.py --summary RUN --previous PREV > RUN\summary-first.json` (exit 1 allowed).
  - `look_pages.py RUN --previous PREV --previous-renderer 0.6.0 --also CALIB_RUN`: exit 0.
- [ ] **Step 7: Report** in `<scratch>/task9.md`: the folders (Windows and WSL paths); per case `againstPrevious` (`meanLuminance`, `emitters`, `room`), render s and notes; the `failed` list; the noise marks; the calibration lamp rows; the m3 figures; which extra renders ended `done`. Nothing in git changes.

### Task 10: The clamp in twilight (spec §6.7)

**Model:** sonnet. A measurement against a fixed rule, then a conditional, tested change.

**Files (only if Step 3 changes the clamp):**
- Modify: `config/tunables.json` (`render.nightBelowSkyFactor`), `render-core/sunroom_render/engine.py` (add `night_light`; use it for `radiance_clamp` and `night_halts`), `docs/decisions.md`
- Test: `render-core/tests/test_engine.py`

**Interfaces:**
- Produces (conditional): `engine.night_light(render: dict, tunables: dict) -> bool`: True when `environment.sun.enabled` is false, or when `render.nightBelowSkyFactor` is in the tunables and `sky_factors.sky_factor(sky_factors.sun_elevation_deg(sun), tunables)` is below it. The job's `sun` at `engine.py:230`, which feeds only `night_halts` and `_settings`' clamp (`radiance_clamp`), becomes `not night_light(render, tunables)`; the white point keeps reading the sun flag.

- [ ] **Step 1: Measure.** `render-core/.venv/bin/python render-core/tools/clean_check.py tw=RUN\example7-twilight\gpu\<json> dk=RUN\example7-dusk\gpu\<json> --clamp 0 90000 1600 --tag plan6-clamp > <scratch>/clamp.jsonl` (Windows GPU; absolute clamps: 0, the day clamp, the night clamp).
- [ ] **Step 2: Apply [TH-52]'s rule** to each case: the day clamp's `speckles` and `grain` against the night clamp's: at most (1 + `checks.noiseIncreaseMax`) × the night clamp's plus `checks.noiseSpeckleAllowance` / `noiseGrainAllowance`. Also report each clamp's `lightLoss` against `checks.dayClampLightLossMax`, and `noise:example7-dusk` from `summary-first.json` (dusk against `PREV`).
- [ ] **Step 3: Decide.**
  - Both pass: no change; a `docs/decisions.md` row with the figures (twilight keeps the day clamp and samples). No commit beyond the row: `Twilight keeps the day clamp: its fireflies are within TH-52 of the night clamp's (UC-20, TH-52)`.
  - Twilight fails and dusk passes: set `render.nightBelowSkyFactor` to the geometric mean of the two cases' `sky_factor` (rounded to 2 significant digits). **Stop** first if the night clamp's `lightLoss` on twilight exceeds `checks.dayClampLightLossMax`: Suhayb chooses "Use the night clamp anyway" / "Keep the day clamp and judge the noise in IQ1/IQ2" / "Stop and rethink".
  - Dusk fails: **stop** with the figures (a sun 3.9° up is daylight by the spec; the same three options).
- [ ] **Step 4 (only on a change): Write the failing tests** in `test_engine.py`:
  - `test_UC_20_night_light_below_the_night_factor` — `engine.night_light` on `fixturegen.sun_at` renders: True at an elevation whose `sky_factor` is below the tunable (sun still on), False at one above it, True with the sun off at +10°; with a tunables copy without the key, exactly `not sun.enabled`.
  - `test_UC_20_a_job_below_the_night_factor_takes_the_night_clamp_and_samples` — modelled on `test_UC_20_a_job_takes_the_clamp_its_package_sun_calls_for` (wrap `RenderJob._settings`, tiny CPU render): the package edited with `sun_at` below the factor renders with `radianceClampNight` and `haltSamples` × `nightSampleFactor`; above it, the day clamp and the preset's samples.
  - Run them (`-k night_factor`); expect FAIL. Implement. Run them with `$SUITE` and `$EXPORTCONFIG`; expect PASS.
- [ ] **Step 5 (only on a change): Re-run** Task 9 Steps 1 and 4 to 6 (install, `compare.py` on every case into a new `RUN`, the summary and pages), so one run holds every case. Commit — `In deep twilight the lamps are the main light: the night clamp and samples below render.nightBelowSkyFactor (UC-20, TH-52, AC-12-3)`.

### Task 11: Read the GPU results against the bars

**Model:** sonnet. Fixed bars; every miss is a stop for the coordinator, not a judgement.

**Files:**
- Create: `docs/audit/lamps-lit/glow_at_plan.py` (the [TH-54] measure, kept so the figures can be made again)
- Modify: `docs/phase2-log.md` (a new "Plan 6" section: the design's evidence in brief with its run folders, then these figures)

- [ ] **Step 1: [TH-54].** `glow_at_plan.py RUN [--also CALIB_RUN]` (from the spike's `measure.py` and `analyse_glows.py`): per lamp case and lamp home, per lamp (its glows grouped by the `objectId` of their sources), the glow mask (`EMISSION` of `gpu\measure.npz` minus that of `gpu-noglow\` above 5 % of the smallest planned luminance, the sky dilated 2 px left out), its core (eroded 2 px), and the core's mean `EMISSION` luminance over its outer glow's `lamps.planned_radiance`; marks against `checks.glowPlannedMin`/`Max`; also Tiny Flat's bulb meshes when in view (a note when none is). Every visible glow within the bar, or **stop** with the lamp, its ratio and a crop.
- [ ] **Step 2: [TH-50].** Every lamp row of `CALIB_RUN\calibration.json` within `checks.lampLightChangeMax`. A patch outside: render that home glow on and glow off at seeds 2, 3, 4, 5 (the spike's `driver.py`/`worker.py` technique run as variants V0 = `--no-glow` and V1 = no patch, which on 0.7.0 is the shipped glow; `seeds.py` for the means). It passes when its 5-seed mean is within the bar, or no further from 1 than 0.6.0's own 5-seed mean: the spike's V1 figures (`stop-glass-report.md`, "[TH-50] patches over several seeds"; `calib-lamp-bare` ceiling 1.067), or, for a patch not there, measured with main's renderer installed beside this one (`install_windows.sh --target <...\Sunroom\renderer-0.6.0>` from the main checkout). Otherwise **stop**: "Accept this miss" / "Judge it in the verdicts" / "Stop and rethink". Also each lamp case's and Tiny Flat's whole-frame `room` light glow on over glow off (from `gpu\` and `gpu-noglow\`) within `checks.lampLightChangeMax`, else **stop** likewise.
- [ ] **Step 3: Noise.** Every `noise:<case>` mark of the summary passes ([TH-52], against `PREV` and the lamp cases' own glow-off renders); the twilight case by Task 10's figures. A miss: **stop** with crops: "Accept this miss" / "Judge it in IQ1/IQ2" / "Stop and rethink".
- [ ] **Step 4: Light against `PREV`.** Per case its `room` ratio beside k·t of its elevation (`sky_factor`) and its sky kind (`environment.sky.mode`). Night cases and physical-sky homes above the horizon: within 0.99–1.01. A sky-picture case by day: between k·t and 1 (between 1 and k·t when k·t > 1). `example7-twilight` has no `PREV` render (a note). A case outside: **stop** with its whole frame against `PREV`'s. Report render times against `PREV` (no bar) and the m3 figures (TH-04; `load_s`).
- [ ] **Step 5: Lamp shares** (goal 6): on the plain wall (regions A, B, C and D of `dusk-groups-report.md` §2), the share of point lamps plus ceiling lights in `RUN\groups\twilight\` and `RUN\groups\dusk\` (the report's analysis, one-off). Twilight above 0.5 passes; dusk about 0.18 is reported. Twilight at or under 0.5: **stop**: "Try −3°" / "Try −4°" / "Keep −2° and judge EX5" (a new elevation: change `TWILIGHT_ELEVATION_DEG` and its test, then Task 9 Steps 4–6 for that case).
- [ ] **Step 6: The step at TH-11.** On `RUN\step\above` and `RUN\step\below` (each toned as shipped, its own automatic exposure): the mean display luminance of the room (the frame without the window box `LOOK_BOXES["window"]["example7"]`) and of the window box. Within 2 × either way: record. Beyond: **stop**: "Record it; TH-11 stays" / "Propose moving TH-11 in review.md" / "Another night level (backlog)".
- [ ] **Step 7: Marks.** `failed` of `summary-first.json` against Plan 5's 13 accepted marks (`docs/phase2-log.md`, Plan 5, "The marks"): a moved or new mark on a case whose sky changed (`example7`, `example7-low-sun`, `example7-dusk`, `example7-twilight`, and any other sky-picture day case) is listed for Suhayb with its figure; any other new failure is a **stop**.
- [ ] **Step 8: Write** the figures into the log's "Plan 6" section. Run `$SUITE`. Commit — `Read Plan 6's runs: glows at plan, the room's light, the sky's light by elevation, twilight lamp shares (AC-11-4, AC-12-3, TH-50, TH-54)`.

### Task 12: Pages and the verdict round (coordinator)

**Model:** the coordinator asks; a sonnet subagent checks the crops and builds the pages (Steps 1–2); opus for a fix round.

- [ ] **Step 1: Check the crops** on `RUN`'s images: each crop of the rules below shows what its rule asks (the twilight wall's lamp pools in `tw-lampwall`, the hanging light and the uplight in the lamp crops). A crop that does not: move its box, rebuild, and commit — `Adjust crops for Plan 6's verdicts (AC-41-2)`.
- [ ] **Step 2: Build the pages** (`look_pages.py RUN --previous PREV --previous-renderer 0.6.0 --also CALIB_RUN`) and list the questions in `RUN\verdicts.json` from `look_crops.json`: every rule a crop of `example7-lamps-day`, `example7-lamps-night`, the calib bulbs, `example7`, `example7-low-sun`, `example7-dusk` and `example7-twilight` carries, in this order, four per call:
  1. MT10, TM3, EX5, LT6 (the lamp cases, the dusk and twilight cases, the night cases)
  2. CW1, CW4, EX1, EX2 (low sun, dusk, twilight; EX1 and EX2 on `example7-low-sun`, whose sky light falls to 0.605)
  3. EX4, IQ1, IQ2, and any rule left of the changed-sky cases' crops (CW2, CW5, CW6, TM6)
- [ ] **Step 3: Ask.** First the viewing conditions: "Before you judge: Windows Night light off, HDR off, the monitor in sRGB mode, the pages in Edge or Chrome. Ready?" Options: **Ready** / **Can't turn HDR off** / **Can't find an sRGB mode** / **Something else**. Then each question: "<ID> <title>. Open `C:\Users\Suhayb\AppData\Local\Sunroom\compare\<RUN>\look\<page>.html#<ID>` (Win+R). Pass: <…>. Fail: <…>. Compare with the GPU before column. Your verdict?" Options: **Pass** / **Fail** / **Can't tell**. For MT10 name the hanging light and the right-wall uplight by day; for EX5 name the twilight case's lamp-lit right wall and doorway. "Can't tell": add a better crop or whole frame, rebuild, ask once more. Record each answer (rule, verdict, crop, note) in `RUN\verdicts.json`.
- [ ] **Step 4: Act on fails.**
  - **EX5 "not lit" on `example7-dusk` only:** a new backlog item naming approach B (spec §9.3); no fix round (spec §1).
  - **MT10 "too dim" on the hanging shade by day only:** a new backlog item (spec §4 non-goal: a brighter plan for glass that passes little); no fix round.
  - **Any other fail** (an anti-goal): **stop**; Suhayb chooses "Accept" / "Fix round" / "Move to the backlog". One fix round at most (opus): it may change only the inner-glow rule, the bulb-mesh drawing, `render.nightBelowSkyFactor` and the twilight case's elevation; a sky table only by a new measurement or another cited source with Suhayb's OK. Each fix: a failing test where one applies, the change, `$SUITE`, re-render the affected cases (Task 9 Step 4's `compare.py --cases`), the summary and pages, a commit `Fix round: <what> (<IDs>)`; then re-ask only the failed rules, once each. A rule still failing: "Move <ID> to the backlog?" Options: **Yes** / **No, let's discuss**.
- [ ] **Success:** MT10 passes on `example7-lamps-day` and `example7-lamps-night`, EX5 on `example7-twilight`, and no rule Suhayb passed before fails (or he accepts what fails).

### Task 13: Records (spec §7)

**Model:** sonnet. Writing only; every figure comes from Tasks 1–12's files.

**Files:**
- `docs/requirements/review.md`: a new §10 "From Phase 2 Plan 6 (26 Nov 2026)" in §9's format: [AC-11-4] amended ("a lamp that is on shows its light at its planned brightness", [TH-54]); [AC-12-3] amended ("a sky picture lights the scene as the physical sky at the sun's elevation would, and fades through twilight to TH-11"); [TH-54] proposed (0.95–1.05, `checks.glowPlannedMin`/`Max`) with Task 11's figures; the step at TH-11 if Suhayb was asked.
- `docs/phase2-log.md` "Plan 6": the verdict table and his answers, rulings made during execution, and "For Suhayb's judgement".
- `docs/decisions.md`: one row for the verdict round.
- `CLAUDE.md`: "Install renderer on Windows" (renderer **0.7.0** and what it adds: glows at plan, sky by elevation, the twilight factor; 0.6.0 as the previous version); "GPU Photo (use)" (the glow sentence: at its planned brightness, milky by day, no reflections on glowing glass; the sky dims as the sun goes down); "Render a scene (CLI)" (`final.npz`'s `sky_paint_factor`, the tone record's `skyPaintFactor`); "Compare" (fifteen cases with `example7-twilight` after `example7-dusk`; `againstPrevious.room`; `--previous-renderer 0.6.0`).
- `docs/superpowers/plans/2026-11-22-phase2-plan3-backlog.md`: a "Plan 6 update" paragraph at the top; mark done "A frosted glow, and a glow at full planned brightness" (the frosted composite not built, by Suhayb's choice) and "Volume glass glows about four times brighter than archglass" (every glow now at plan); mark the looser-night-clamp trial's bulb part overtaken (its room-light part stays); add the items Task 12 created, "glowing glass loses its reflections" (spec §12), and the step at TH-11 if recorded.
- `docs/look-rules.md`: MT10 and EX5 wording only if the verdict round needed it (a twilight interior under EX5).

- [ ] **Step 1: Write the records** listed above. Run `$SUITE`.
- [ ] **Step 2: Commit** in three commits: review.md and the log and decisions; `CLAUDE.md` and the backlog; look-rules if touched. Each cites AC-11-4, AC-12-3, TH-50 and TH-54 as they apply.

### Task 14: Final checks, whole-branch review, merge

**Model:** haiku for Steps 1–2 (runs); opus for Step 3 (the review); the coordinator for Step 4.

- [ ] **Step 1: Suites.** `$SUITE`; the three flaky tests alone once (`-k "sky_layer_marks or sky_colour_image_matches_the_rendered_sky or the_sphere_is_not_seen"`; compare with main over about 10 runs before calling a regression); `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew build`: BUILD SUCCESSFUL.
- [ ] **Step 2: Windows checks**, exit 0 each: `install_windows.sh` with the final tunables; `m3_check.py` (TH-04, AC-07-1); `m3_check.py --golden`; `windows_test.sh --select GpuPhotoWinTest` (a re-tone within `checks.retoneMax_s`); `win_e2e.py`; `compare.py --summary RUN --previous PREV` (`failed` empty, or each failure recorded as accepted by Suhayb).
- [ ] **Step 3: Whole-branch review** by a fresh opus subagent (superpowers:requesting-code-review) on `git diff main...phase2-plan6-lamps-lit` against spec §4, §5 and §8, the Global Constraints and the Review Focus. Fix each finding in its own commit with its test, or record it.
- [ ] **Step 4: Merge** (coordinator). Ask: "Plan 6 is done: <MT10 and EX5 verdicts; TH-54 and TH-50; the failed marks>. Merge `phase2-plan6-lamps-lit` into main?" Options: **Merge now** / **Not yet** (say what). On **Merge now**, in the main checkout: `git merge --no-ff phase2-plan6-lamps-lit`; reinstall the renderer from main (`render-core/tools/install_windows.sh`; ask Suhayb to close SH3D if it refuses); tell him nothing is to be installed on his side, the plugin is unchanged, and his next SH3D start uses renderer 0.7.0; then the teardown in "Before you start".
