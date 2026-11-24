# Phase 2 · Plan 4: Lamps That Glow, White Walls in Bounced Light — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Status:** written 24 Nov 2026 from the approved design; **plan approved by Suhayb on 24 Nov 2026** ("start plan 4"). Execution method already chosen (Suhayb's standing preference): **subagent-driven development, on its own worktree branch `phase2-plan4-lamps-white`, merged into `main` only after Suhayb's explicit OK.** A fresh session runs it: everything it needs is here or in the files named. When Suhayb approves, change this line to "plan approved by Suhayb on <date>" and commit it on `main` before the worktree is made.

**Goal:** A lamp that is on shows its light (its own glass glows frosted, or a small bulb glows where the light is seen directly), the room is lit as before, and white walls lit by bounced skylight look white, without letting a coloured room tint the picture.

**Architecture:**
- **Lamps (renderer only).** A new module `lamps.py` casts fixed rays from each `lights.point[]` source against its own lamp body and plans what it becomes: an invisible sphere light (no body), a glowing glass cover, or a visible bulb.
  - A cover's glass primitives become frosted emitters. Their emission is the watts and colour that pass that glass today. The source's sphere light goes.
  - A bulb is a small emitting icosphere inside the lamp body. It carries the source's full watts.
  - `lamps.glow` 0, or the CLI's `--no-glow`, renders lamps as renderer 0.4.0 did.
- **White point.** `white_point.meter` also measures W on near-neutral surfaces under the total light, `(DIRECT_DIFFUSE + INDIRECT_DIFFUSE) / ALBEDO`. It moves W from the direct-light W only toward a higher colour temperature, keeping W's distance from the Planckian locus. It does so only by day, when there is a sky to bounce.
- **Tools.** `compare.py` gains a glow-off render for the lamp cases and the lamp calibration homes, the TH-50 rows, a redefined `cw1`, the wall-box b* mark and noise marks against the 23 Nov run. Four lamp views join the comparison. The look pages get a "GPU before" column.
- **Versions.** Renderer 0.5.0. The plugin and protocol v1 do not change.

**Tech Stack:** Python 3.13, pyluxcore 2.10.1, NumPy and Pillow, tested with pytest (`render-core`, `plugin/tools`). Java 8 bytecode (JDK 11 toolchain), Gradle and JUnit 5 for the Windows comparison and calibration tests, run in SH3D 7.6.1's `javaw.exe`. SunFlow and YafaRay as bundled with SH3D 7.6.1.

**Spec:** `docs/superpowers/specs/2026-11-24-phase2-plan4-lamps-white-design.md` (approved by Suhayb 24 Nov 2026, commit 500631e). It is binding, in particular §2 decisions, §3 goals and anti-goals, §5 design, §8 done condition and §11 builder check.

Evidence it cites:
- `docs/audit/2026-11-24-lamp-recon.md` and its scripts `docs/audit/lamp-recon/recon.py` and `analyze.py`: the ray method, the classes, the counts per home.
- `docs/superpowers/plans/2026-11-22-phase2-plan3-backlog.md`: the CW1 fail and its measurements (wall box b* −7 day, −10 low sun, −13 dusk on run `20261123-005036`), the lamp finding, and the flaky tests.

Binding where the spec is silent: the Plan 3 plan and design (`docs/superpowers/plans/2026-11-22-phase2-plan3-eye-look.md`, `docs/superpowers/specs/2026-11-22-phase2-plan3-eye-look-design.md`), `CLAUDE.md` (hard rules, requirement IDs, the Commands table), `docs/scene-contract.md` (§8, §13) and `docs/look-rules.md`.

## Before you start (coordinator, once)

**Worktree** (memory `sh3d-worktree-setup`). On 24 Nov 2026 the main checkout has all five git-ignored resources the worktree needs: `vendor/`, `.venv/`, `golden/scenes/`, `golden/local-scenes.json` (makes `rent-A9` a comparison case) and `plugin/tools/gltf-validator/node_modules/`. Check that they still exist (`ls -d` each), then:

```bash
cd /home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu
git worktree add -b phase2-plan4-lamps-white .claude/worktrees/phase2-plan4-lamps-white main
ln -s /home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu/vendor .claude/worktrees/phase2-plan4-lamps-white/vendor
ln -s /home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu/.venv .claude/worktrees/phase2-plan4-lamps-white/.venv
ln -s /home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu/golden/scenes .claude/worktrees/phase2-plan4-lamps-white/golden/scenes
ln -s /home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu/golden/local-scenes.json .claude/worktrees/phase2-plan4-lamps-white/golden/local-scenes.json
ln -s /home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu/plugin/tools/gltf-validator/node_modules .claude/worktrees/phase2-plan4-lamps-white/plugin/tools/gltf-validator/node_modules
cd .claude/worktrees/phase2-plan4-lamps-white
uv venv --python 3.13 render-core/.venv && uv pip install --python render-core/.venv/bin/python -e 'render-core[test]'
FLAKY='not (sky_layer_marks and gpu) and not sky_colour_image_matches_the_rendered_sky and not the_sphere_is_not_seen'
render-core/.venv/bin/pytest -q render-core/tests plugin/tools/test_compare.py plugin/tools/test_look_pages.py -k "$FLAKY" > <scratch>/baseline.txt 2>&1; tail -3 <scratch>/baseline.txt   # all pass, the GPU test skipped or left out
```

Notes:
- Then move into the worktree with EnterWorktree, by path.
- Never symlink `render-core/.venv`: main's is an editable install of main's code.

**`$FLAKY`, the known flaky tests** (memory `sh3d-pytest-node-ids`), as set in the block above:
- Why `-k`: pytest's rootdir is `render-core/`, so `--deselect` with repo-root node IDs matches nothing.
- Every full run in this plan sets it; Task 20 runs these three tests alone once.

**`$SUITE`**, the full WSL suite. From Task 10 on it also includes `plugin/tools/test_lamp_views.py`:

```bash
render-core/.venv/bin/pytest -q render-core/tests plugin/tools/test_compare.py plugin/tools/test_look_pages.py -k "$FLAKY"
```

**Paths used below**
- `<scratch>`: the coordinator's session scratchpad.
- `PREV`, the 23 Nov comparison run (renderer 0.4.0, eleven cases, Standard, 1024 × 768): `C:\Users\Suhayb\AppData\Local\Sunroom\compare\20261123-005036`, in WSL `/mnt/c/Users/Suhayb/AppData/Local/Sunroom/compare/20261123-005036`. Its packages are `PREV/<id>/gpu/scene.sh3d_render.json` with `scene.glb`. Read only.
- The installed Windows renderer is **0.4.0 from main** until Task 14 installs the branch.

**Teardown, after the merge only.** Remove the symlinks by their literal paths first:

```bash
rm /home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu/.claude/worktrees/phase2-plan4-lamps-white/vendor
rm /home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu/.claude/worktrees/phase2-plan4-lamps-white/.venv
rm /home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu/.claude/worktrees/phase2-plan4-lamps-white/golden/scenes
rm /home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu/.claude/worktrees/phase2-plan4-lamps-white/golden/local-scenes.json
rm /home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu/.claude/worktrees/phase2-plan4-lamps-white/plugin/tools/gltf-validator/node_modules
cd /home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu
git worktree remove .claude/worktrees/phase2-plan4-lamps-white
git branch -d phase2-plan4-lamps-white
```

## How the coordinator runs this plan

**Dispatching tasks**
- Give each task to a fresh subagent with the task's text, the Global Constraints, the Review Focus and the "Choices made here" table. Then give the result to a fresh reviewer, which may run on a cheaper model than the task, except for opus tasks.
- Use the model on the task's **Model:** line. The owner's rule is the cheapest model that keeps accuracy. Opus is for look decisions and cross-cutting correctness only.
- Keep yourself and every subagent under about 70 % of context:
  - Hand work over as files: briefs, reports and review packages go in `<scratch>` or the run folder.
  - Send long command output to files and read only the tails.
  - A subagent reports in a file of at most 40 lines and returns its path.
- **Parallel work:** Tasks 3, 6 and 12 need no Windows and no earlier task, so dispatch them beside Task 1.
- **Windows is one job at a time.** Never run two tasks that use Windows (SH3D's `javaw.exe` or the GPU) at once: Tasks 1, 2, 10, 11, 14 and 20, and the re-renders of Tasks 15 and 18.

**Order:**
- Lamps: 1 and 6 before 7; 8 after 5 and 7.
- White point: 1 → 2 → 4 → 5; 3 before 4.
- Tools: 9 after 5 and 8; 10 after 6; 11 after 10; 13 after 9 and 10.
- Runs and verdicts: 14 after 7–11; then 15 → 16 (after 12 and 13) → 17 → 18 (if needed) → 19 → 20.

**Windows**
- Renders and comparisons run from WSL through `plugin/tools/windows_test.sh`, `plugin/tools/compare.py` and the installed renderer, as the Commands table says.
- `render-core/tools/install_windows.sh` refuses to run while a renderer runs from its folder, and GPU Photo keeps one open per SH3D session. If it refuses, ask Suhayb one question: "Please close Sweet Home 3D (every window) so I can install the renderer. Done?" Options: **Done** / **Not now**.
- Suhayb types nothing in this plan except his verdicts. Pages open from **Win+R** with the complete path. As alternatives, give PowerShell `Start-Process "C:\…\look\index.html"` and CMD `start "" "C:\…\look\index.html"`.
- The plugin does not change, so there is no plugin install.

**Verdicts**
- Verdicts are coordinator steps (Tasks 17–18), never subagent work. Ask them with AskUserQuestion, up to 4 per call. Each question stands on its own: the rule ID, what to look at, one line each on what pass and fail look like, and the page's complete Windows path, e.g. `C:\Users\Suhayb\AppData\Local\Sunroom\compare\20261126-101500\look\1-colour.html#CW1`.
- White-balance and whole-frame rules (CW1, CW2, CW4, CW5, CW6, EX3, EX5) need whole-frame views on their page, not crops alone.
- If a free-text answer is a question or a finding, answer it (comparing the "GPU before" column if he suspects a regression), then ask the same verdict again. Never record an option he did not pick.

**Commits:**
- One concern per commit, with the requirement IDs in the message.
- End each message with the Co-Authored-By line of the model that made the commit. For opus: `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. A sonnet or haiku subagent names its own model.
- Record each non-obvious choice as a row in `docs/decisions.md` (date, decision, why, alternatives), in the commit that makes it.

**Stops** go to the coordinator, who brings each to Suhayb as one multiple-choice question:
- Task 1 Step 6: no frosted material meets the criteria.
- Task 2 Step 5: `INDIRECT_DIFFUSE` is unusable on the GPU and the fallback fails too.
- Task 4 Step 6: the offline replay misses [TH-51] on a case with the sky-only rule.
- Task 15 Steps 2–3: a lamp class misses [TH-50] after the allowed adjustment, or the walls miss [TH-51].
- Any wish to change a §2 decision, `tone.key`, `tone.adaptation` or `tone.whiteBalanceDegree`.

## Global Constraints

**Scope and versions**
- **Renderer only.** Every input comes from exporter 0.3.0's packages: `lights.point[]` (`objectId`, `node`, `position`, `radius_m`, `power_W`, `color`), `objects[].nodes` and the glTF materials. No exporter, plugin main code, dialog or schema change.
- Test code under `plugin/src/windowsTest` may change. Never edit `vendor/`; it is ISO-8859-1, so search it with `grep -a`.
- Renderer **0.5.0** in `render-core/pyproject.toml`, `sunroom_render/__init__.py` and `test_protocol.RENDERER_VERSION`. The plugin stays 0.3.0 and `MIN_RENDERER` stays `"0.3.0"`.
- Protocol v1 is unchanged (additive notes at most).
- pyluxcore **2.10.1**, Python 3.13. No new dependency; ask Suhayb first if one seems needed.

**Config**
- `config/tunables.json`: every leaf is a number (`ExportConfigTest` fails otherwise). So `lamps.glow` is **1** (on) or **0** (renderer 0.4.0's lamps), not true/false.
- After each change, run `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew test --tests '*ExportConfigTest*'` and expect BUILD SUCCESSFUL.
- New leaves (start values; the task named may change a value only by measurement, with a decisions row):

  | Leaf | Start | Set by | What |
  | --- | --- | --- | --- |
  | `lamps.glow` | 1 | — | 0 renders lamps as 0.4.0 |
  | `lamps.rays` | 200 | — | Fibonacci directions per source (the recon's) |
  | `lamps.bareMissMin` | 0.80 | — | miss share at or above which a body is no cover (bare: bulb) |
  | `lamps.coverGlassMin` | 0.20 | — | glass first-hit share at or above which the source is covered |
  | `lamps.coverPrimitiveShareMin` | 0.01 | — | a glass primitive joins the cover when at least this share of rays hits it first |
  | `lamps.sitsOnMax_m` | 0.005 | — | a primitive this close to the source is the bulb or socket it sits on (the recon's 5 mm) |
  | `lamps.sitsOnGlows` | 1 | — | an opaque mesh the source sits on emits as its bulb (0: it stays as drawn and a sphere bulb is used) |
  | `lamps.bulbFraction` | 0.5 | Task 7 | f in r = min(radius_m, f × d) |
  | `lamps.bulbMinRadius_m` | 0.0012 | — | a pixel across at 2 m (63° over 1024 px: 2.4 mm a pixel) |
  | `lamps.bulbSubdivisions` | 2 | — | icosphere: 320 triangles |
  | `lamps.keepSphereBelowGlass` | 0 | Task 7 (Task 1's value), Task 15 | a cover source whose glass share is below this keeps its sphere light (§5.2's option); 0 = never |
  | `lamps.cover…` | Task 1 | Task 1 | the frosted material's values (Task 1 names them) |
  | `tone.neutralAlbedoRatioMax` | 1.1 | — | near-neutral albedo: highest over lowest channel at most this (compare.py's white-wall ratio) |
  | `checks.lampLightChangeMax` | 0.05 | — | [TH-50]: \|glow-on / glow-off − 1\| per calibration patch |
  | `checks.lampLightChangeFixtureMax` | measured | Task 7 | the same on the WSL fixtures (coarser; part of [TH-50]) |
  | `checks.wallBoxBStarMin` | −8 | — | [TH-51]: Example7's wall box b* at least this |
  | `checks.noiseIncreaseMax` | 0.10 | — | the anti-goal: grain and speckles at most 10 % above the 23 Nov run or the glow-off render |

**Thresholds**
- Bars come only from `config/thresholds.json` or `checks` in `config/tunables.json`, never typed into code or tests.
- The guard tests use `checks.neutralWhiteDeltaUvMax` (0.005, [TH-49]'s value). The preview-against-final bar is `checks.whitePointPreviewFinalDeltaUvMax` (0.003, [TH-48]).
- Measure definitions are named constants in the tool that measures, as compare.py's region constants are. Examples: the wall box, the 40 px lamp height of §5.7, the dim-patch share.

**The look**
- Spec §2 is binding:
  - Grey lamps keep the colour the author picked (no Kelvin, no warm default).
  - A bulb where the light is seen directly, the lamp's own glass glowing frosted; opaque shades stay opaque.
  - Only the sky's bounced light moves W, and only toward a higher colour temperature.
- No bloom or halo. No exposure change because something glows: emitting pixels stay out of the meter.
- No lamp power fitted to SunFlow. Light that left a lamp's glass today leaves the glowing glass, as much as gets out today.

**Anti-goals** (spec §3) are each pinned by a test or a mark:
- glowing at 0 W or on a hidden level;
- a bulb poking through glass or a shade;
- a glowing ball where an invisible light was placed;
- the room brighter or darker ([TH-50]);
- W pushed by a green, red or wood room;
- more grain or speckles than run `20261123-005036` by more than 10 %;
- previews slower than TH-04.

**Old files**
- A `final.npz` of renderer 0.4.0 re-tones exactly as it was toned (its stored W is used).
- A `measure.npz` without `indirect` gives tools the direct-light W, with a note.

**Performance**
- The extra work per 1024 × 768 preview stays within TH-04/4, and m3_check's largest frame gap within TH-04.
- A re-tone stays within TH-35 (`checks.retoneMax_s`).
- Scene load (lamp planning included) stays within `checks.sceneLoadMax_s` on the golden homes.

**Files on disk**
- Comparison output goes under `%LOCALAPPDATA%\Sunroom\compare\`, never `jobs\`.
- No renders, golden homes, or Suhayb's home (`rent-A9`) or its renders in git.
- `rent-A9`'s lamp survey numbers (its classes and counts) stay out of git, as the recon kept them. Its comparison figures (W, marks) may be logged, as Plan 3 did.

**Requirement IDs**
- Test names carry the IDs:
  - AC-11-4: lamps that are on glow.
  - AC-31-5: white walls in bounced light.
  - TH-50 and TH-51 where a test checks their bar.
  - UC-41 with AC-41-2 and AC-41-3: pages and checks.
  - UC-20: noise.
  - AC-31-1, AC-31-2 and AC-31-3, where Plan 3's behaviour is re-pinned.
- These IDs, and TH-52 (proposed for `checks.noiseIncreaseMax`), were free on 24 Nov 2026. If the workbook takes them first, use the next free ones.

**Process:** one verdict round, then at most one fix round, limited to this plan's tunables (spec §5.9).

## Review Focus

These conditions are implied by the spec but no step tests them as the spec words them. Each now has a test in the task that owns the code.

1. **A glowing lamp seen in a mirror or on a glossy surface.**
   - Why it matters: the meter leaves out emitting pixels, not their reflections.
   - Expected: the incident reading changes by no more than the room's light does, and W does not move.
   - Test: Task 7 `test_AC_11_4_glowing_glass_seen_in_a_mirror_moves_neither_the_meter_nor_w`. Bars: `checks.lampLightChangeFixtureMax` for the reading, `checks.neutralWhiteDeltaUvMax` for W.
2. **Odd lamp bodies.** A `lights.point[]` entry whose `objectId` has no object, an object with no triangles, a 0 W or black source, or a decorative glass bead in a shade hit by a few rays.
   - Expected: no exception; the first three stay as today (invisible light, or nothing at 0 W or black), and the bead does not glow.
   - Tests: Task 6 `test_AC_11_4_odd_sources_are_planned_as_today_without_an_error` and `test_AC_11_4_a_glass_part_hit_by_few_rays_is_not_in_the_cover`.
3. **Old files and old tool inputs.**
   - Expected: a 0.4.0 `final.npz` re-tones byte for byte, and a `measure.npz` without `indirect` gives tools the direct-light W with a note.
   - Tests: Task 5 `test_AC_31_2_a_0_4_0_job_retones_as_it_was_toned` and Task 9 `test_AC_31_5_a_measure_npz_without_indirect_gives_the_direct_white_and_a_note`.
4. **A huge lamp body or many sources** (Tiny Flat's pendant has 33,740 triangles; Alps Hotel has 64 sources).
   - Expected: planning lamps does not stretch the scene load.
   - Test: Task 6 `test_AC_11_4_planning_a_large_lamp_takes_a_small_share_of_the_load_bar`, at most `checks.sceneLoadMax_s` / 10 for a 40,000-triangle body with 3 sources.
5. **Coloured glass or a coloured lamp inside glass** (SH3D lets a user pick a red light).
   - Expected: the glow and the room's light keep today's colour, the source colour times the glass's transmission per channel.
   - Test: Task 7 `test_AC_11_4_a_red_glass_globe_glows_red_and_lights_the_room_as_before`.

## Choices the spec left to the builder (§10), made here

| Choice | Decision |
| --- | --- |
| Classification thresholds | The recon's, as the `lamps.*` start values above. Kinds: miss ≥ `bareMissMin` → **bulb**; else glass ≥ `coverGlassMin` → **cover**; else body → **bulb**; no body → **none** (invisible sphere, unchanged) |
| Finer classes for reporting | `lamps.detail_class`, for tools only: inside glass (cover, glass ≥ 0.50), glass plus opaque (cover, glass < 0.50), bare (miss ≥ `bareMissMin`), open shade or hood (bulb, miss ≥ 0.10), nearly closed (bulb, miss < 0.10). Constants in `lamps.py`, the recon's boundaries |
| Bulb-mesh skip distance | `lamps.sitsOnMax_m` 0.005. Such a primitive is skipped for the shares. If it is glass, it joins the cover. If it is opaque and `sitsOnGlows` is 1, it is the bulb: it emits the source's watts and no sphere bulb is added |
| f and the floor | `bulbFraction` 0.5, `bulbMinRadius_m` 0.0012; d is measured without the sits-on primitives; Task 7 may lower f by measurement |
| The bulb's mesh | an icosphere of `bulbSubdivisions` 2, facing out, `matte` kd 0 plus emission, visible to the camera |
| The share a cover lets out | Per ray, the product per channel of `kt` (the glass's base colour) over the glass surfaces it crosses in the lamp body. An opaque hit gives 0; a miss counts in `miss`. The cover emits power Σ `power_W` with colour Σ(`power_W` · `color` ⊙ (passed + miss)) / Σ `power_W`, split over its primitives by area. Goal 2's bar decides (Tasks 7, 15) |
| Glass plus opaque keeps a sphere? | Decided by `lamps.keepSphereBelowGlass` from Task 1's uplight measurement, checked again by [TH-50] in Task 15. A kept sphere keeps its full watts; its cover then absorbs (no transmission) and emits only `passed` |
| The frosted material and its values | Task 1's spike |
| Emission direction | LuxCore emits from front faces only. Cover triangles are wound to face away from the power-weighted source position; a sits-on bulb mesh faces away from its own bounding-box centre. Cover primitives go to LuxCore without vertex normals (flat), so a flipped winding cannot fight a smooth normal |
| "The cooler part" of W_t | In CIE 1960 uv on Krystek's Planckian locus: W = the point at CCT max(CCT(W_d), CCT(W_t)) with W_d's Duv, luminance 1. A warmer or tinted W_t moves nothing beyond its CCT, and W's Duv is W_d's |
| Night | W_t is used only when the scene's sun is on (`SceneStats.sun`): at night there is no sky light to bounce, so W = W_d exactly. A blue room under white lamps at night cannot cool W, and spec §5.5's night outcome holds by construction |
| The lamp homes' lamps and patches | Task 11, from a probe of the catalog's lights. The default catalog has no candle, so the bare home uses Alps Hotel's candle, copied from `AlpsHotel.sh3d` |
| The lamp cases' cameras | Task 10, with `plugin/tools/lamp_views.py` |
| Test fixtures | `fixturegen.make_package(lamp_body=…)` bodies (Task 6), a mirror quad (Task 7) |
| "GPU before" on the pages | the 23 Nov run's `final.npz`, re-toned as 0.4.0 toned it. For a new lamp case, its glow-off render. The 0.3.0 "GPU today" column stays on the teaching page only |

---

### Task 1: Spike — glowing frosted glass on the GPU

**Model:** opus. The material choice is a look decision, made on crops and on numbers.

**Files** (one-off, not committed): `C:\Users\Suhayb\AppData\Local\Sunroom\compare\plan4-glow-<yyyyMMdd-HHmmss>\` holding:
- `glow_spike.py`;
- `report.json`;
- `summary.md` (at most 15 lines);
- crops `<view>-<variant>.png` at 4×.

**Interfaces:**
- Produces `report.json`. Task 7 implements its `chosen` entry exactly. Its keys:
  - `chosen`: {`type`; `props` (the LuxCore material properties other than emission, as formulas of the glass's base colour `c` and the `lamps.cover…` leaves); `tunables` ({leaf: value}); `flat`: bool; `orientation`};
  - `keepSphereBelowGlass`: a number;
  - `variants`: the measures per view and variant;
  - `surfaces`: the median and largest number of glass surfaces a ray crosses, for each lamp.

- [ ] **Step 1: Packages and views.**
  - Copy `PREV\example7-night\gpu\scene.sh3d_render.json` and `scene.glb` into the folder.
  - Find the two lamps with rays from each source against its own body. Copy `fib_sphere` and `tri_hits` from `docs/audit/lamp-recon/recon.py`; that file runs on import.
    - **Hanging light:** glass first-hit share ≥ 0.9 (the recon: 0.97).
    - **Wall uplight:** glass 0.4–0.6 and opaque ≈ 0.4.
  - Make three views by editing only the JSON's `camera.position`, `forward` and `up`. The hash covers the `.glb` only.
    - about 1.5 m from the hanging light;
    - about 1.5 m from the uplight;
    - the package's own camera.
- [ ] **Step 2: The worker**, run under the installed renderer's `python.exe` the way `plan3-film-20261122-225147\film_check.py` runs.
  - Wrap `engine.parse_package` (the name the engine calls) to flip in place the glass triangles of the two lamps that face their source, and drop their vertex normals.
  - Wrap `scene_loader._add_point_lights` to drop those lamps' sources.
  - Wrap `scene_loader._add_mesh_lights` to return emitters for their glass primitives, each with the variant's material plus `materials.emission_props`:
    - colour = `color` ⊙ (passed + miss), passed computed per ray as in the Choices table (rays continue past each glass hit until they leave the body);
    - power = Σ `power_W` of the lamp's sources, split by area.
  - Render `RenderRequest(measure=True)`, Standard, 1024 × 768, GPU.
  - Variants:
    - `off`: as 0.4.0;
    - `archglass`: archglass plus emission, not frosted, for reference;
    - `roughglass`: `kt` = c, `kr` 1, roughness 0.1 and 0.3;
    - `translucent`: `mattetranslucent`, `kr` = `kt` = 0.5 c;
    - `matte`: `kd` = c;
    - for the uplight also `matte-sphere`: its sphere light kept at full watts, the glass `matte` kd 0 (absorbing), emitting `color` ⊙ passed only.
- [ ] **Step 3: Measure each view and variant** into `report.json`. The glowing pixels are those with EMISSION > 0 inside the lamp's projected box.
  - `evenness`: the coefficient of variation of Y(radiance) over the glowing pixels.
  - `edgeColour`: Δuv between the mean of the dimmest quarter of the glowing pixels (lin of `final.png`) and `color` ⊙ passed.
  - `coreClip`: the share of glowing pixels at 255 in every channel.
  - `roomLight`: mean Y(radiance) over the non-glowing pixels, divided by `off`'s.
  - `speckles` and `grain` of `final.png` (`render-core/tools/clean_check.py`'s functions), divided by `off`'s.
  - `render_s` and samples.
  - A 4× crop of each glowing lamp.
- [ ] **Step 4: Glass surfaces and faces.** Report:
  - the median and largest number of glass surfaces a ray crosses;
  - the share of glass triangles that faced the source before flipping;
  - whether a double shell loses its inner shell's light with an absorbing or translucent material (`roomLight`).
- [ ] **Step 5: Choose.** A frosted candidate (not `archglass`) qualifies when:
  - it is more even than `archglass` and shows no sharp inside detail in its crop;
  - its dimmest quarter keeps the lamp's colour (Δuv ≤ 0.005);
  - its core clips (`coreClip` > 0);
  - `roomLight` is within 0.95–1.05;
  - speckles and grain are at most 1.10 × `off`.

  Take the qualifying candidate with the lowest `evenness`. Name its values as `lamps.cover…` leaves.

  Set `keepSphereBelowGlass`:
  - **0** if the uplight's sphere-removed variant meets `roomLight` 0.95–1.05;
  - else **0.5** if `matte-sphere` does;
  - else report both figures.
- [ ] **Step 6: Decision point.**
  - **(a)** A candidate qualifies: write `chosen`, `summary.md`, and the text of a decisions row for Task 19. Go on.
  - **(b)** None qualifies: **stop**. The coordinator asks Suhayb, showing the crops' folder path:
    - "Take the best candidate (<name>, <its misses>) and judge it in the verdict round"
    - "Use bulbs for glass lamps too (approach 1 of spec §6.1)"
    - "Stop and rethink"

  Nothing in git changes, so there is no commit.

### Task 2: Spike — `INDIRECT_DIFFUSE` on the GPU, and the Example7 light layers

**Model:** sonnet. A scripted measurement as Plan 3's Task 1, with a fixed decision rule.

**Files:**
- Modify: `render-core/tests/test_light_layers.py`.
- One-off, not committed: `C:\Users\Suhayb\AppData\Local\Sunroom\compare\plan4-film-<yyyyMMdd-HHmmss>\` with `film_check.py`, `<case>\layers.npz` and `report.json`.

**Interfaces:**
- Produces `<case>\layers.npz` for `example7`, `example7-low-sun`, `example7-dusk`, `example7-night` and `modern-flat`. Each holds `direct`, `indirect`, `albedo` and `emission` ((H, W, 3) float32, top row first, raw film), with the job's `final.npz` beside it. Task 4 replays W on them.

- [ ] **Step 1: Write the pin test** `test_AC_31_5_indirect_diffuse_is_the_bounced_diffuse_light` on the CPU.
  - Setup: extend the module's `_render` to also read `INDIRECT_DIFFUSE`, then render `fixturegen.make_package(folder, sun=False, glass=False)`. Every fixture material is matte (roughness 1).
  - Assertions:
    - INDIRECT is finite and ≥ 0 everywhere.
    - On the pixels whose albedo's lowest channel is above 0.05 and whose EMISSION is 0, mean Y(DIRECT + INDIRECT) is within 5 % of mean Y(RGB). A matte room has no glossy or specular part.
    - Mean Y(INDIRECT) > 0.
- [ ] **Step 2: Run it.** `render-core/.venv/bin/pytest -q render-core/tests/test_light_layers.py`. It should pass, because it pins LuxCore and no product code. A fail means §5.5's measure does not hold even on the CPU: stop and report.
- [ ] **Step 3: GPU check** on the installed 0.4.0 renderer, as `plan3-film-20261122-225147\film_check.py` does.
  - Wrap `RenderJob._settings` to add `INDIRECT_DIFFUSE` at the next free output number.
  - Wrap `_write_preview` and `_write_final` to read it and to time the read.
  - Run the five cases above from `PREV\<id>\gpu\`, Standard. Save each case's `layers.npz` from the final film.
  - Report:
    - whether it reads without a LuxCore error in every preview and the final;
    - its finite share;
    - the median extra seconds per preview, against TH-04/4 from `config/thresholds.json`;
    - inside Example7's wall box (x 380–560, y 10–150), the share of Y(INDIRECT) / Y(DIRECT + INDIRECT) per case. The backlog says direct is 0 % at low sun and dusk and 37 % by day.
- [ ] **Step 4: If it is missing or all zero on the GPU,** try the fallback:
  - indirect = RGB − DIRECT_DIFFUSE − DIRECT_GLOSSY − INDIRECT_GLOSSY − INDIRECT_SPECULAR − EMISSION, clipped at 0;
  - the same checks on it.
- [ ] **Step 5: Decision point.**
  - **(a)** `INDIRECT_DIFFUSE` is read in previews and the final within TH-04/4: go on.
  - **(b)** Only the fallback works: go on with it. The coordinator amends Task 5 (which outputs, and the subtraction) and commits the plan change before Task 5.
  - **(c)** Neither works: **stop**. The coordinator asks Suhayb:
    - "Leave CW1 in the backlog and do the lamps only"
    - "Stop and rethink"
- [ ] **Step 6: Commit** the pin test with the message `Pin LuxCore's indirect-diffuse output: with direct diffuse it is a matte room's light (AC-31-5)`.

### Task 3: Colour maths — the Planckian locus, CCT and Duv

**Model:** sonnet. Published formulas, pinned by reference values.

**Files:** Modify `render-core/sunroom_render/colorimetry.py` and `render-core/tests/test_colorimetry.py`.

**Interfaces:**
- Produces `CCT_RANGE_K = (1000.0, 15000.0)`, the range of Krystek's fit.
- Produces `planck_uv(cct_K: float | np.ndarray) -> np.ndarray`: CIE 1960 (u, v), Krystek (1985):

  ```
  u(T) = (0.860117757 + 1.54118254e-4·T + 1.28641212e-7·T²) / (1 + 8.42420235e-4·T + 7.08145163e-7·T²)
  v(T) = (0.317398726 + 4.22806245e-5·T + 4.20481691e-8·T²) / (1 − 2.89741816e-5·T + 1.61456053e-7·T²)
  ```

- Produces `cct_duv(rgb_linear: np.ndarray) -> tuple[float, float]`:
  - CCT is the locus point nearest in uv, searched in mireds (golden section to 1e-3 mired), clamped to `CCT_RANGE_K`.
  - Duv is the signed distance: positive above the locus (greenish).
- Produces `white_at(cct_K: float, duv: float) -> np.ndarray`: linear Rec. 709 with Y = 1. It is the uv point `planck_uv(T)` + Duv × the unit normal at T, through xy and XYZ.

- [ ] **Step 1: Write the failing tests.**
  - `test_AC_31_5_planck_uv_matches_illuminant_a`: `planck_uv(2856)` = (0.2560, 0.3495) within 2e-4.
  - `test_AC_31_5_cct_duv_of_d65`: `cct_duv(ones)` = (6504 ± 15 K, +0.0032 ± 0.0003).
  - `test_AC_31_5_a_white_on_the_locus_has_duv_0`: `cct_duv(white_at(3000, 0))` = (3000 ± 2 K, 0 ± 1e-5).
  - `test_AC_31_5_white_at_round_trips_through_cct_duv`: for (2700, 0.002), (6500, −0.003) and (10000, 0), CCT within 0.1 % and Duv within 1e-5. Y(`white_at`) = 1 within 1e-6.
  - `test_AC_31_5_a_white_bluer_than_the_range_is_clamped_and_finite`: an rgb of (0.6, 0.8, 1.6) gives CCT 15000 and a finite Duv.
- [ ] **Step 2: Run and see them fail.** `render-core/.venv/bin/pytest -q render-core/tests/test_colorimetry.py -k AC_31_5`
- [ ] **Step 3: Implement** the three functions.
- [ ] **Step 4: Run again.** The same command passes.
- [ ] **Step 5: Commit** with the message `Add the Planckian locus, CCT and Duv to the colour maths (AC-31-5)`.

### Task 4: The white point counts the sky's bounce

**Model:** opus. The guard decides whether a coloured room tints the picture, and Plan 3's design review found a real bug in this estimator.

**Files:**
- Modify: `render-core/sunroom_render/white_point.py`, `render-core/tests/test_white_point.py`, `config/tunables.json` (`tone.neutralAlbedoRatioMax` 1.1) and `docs/decisions.md` (one row).
- One-off, not committed: `w_replay.py` and `replay.json` in Task 2's folder.

**Interfaces:**
- Consumes: `colorimetry.cct_duv` and `white_at` (Task 3); Task 2's `layers.npz`.
- Produces `neutral_mask(albedo: np.ndarray, mask: np.ndarray, tunables: dict) -> np.ndarray`: `mask` and albedo max/min ≤ `tone.neutralAlbedoRatioMax`.
- Produces `sky_bounce_white(white_direct: np.ndarray | None, white_total: np.ndarray | None) -> np.ndarray | None`:
  - W_d when either is None, or when CCT(W_t) ≤ CCT(W_d);
  - else `white_at(CCT(W_t), Duv(W_d))`.
- `Metering` gains `white_direct: np.ndarray | None = None`: W_d, for tools.
- `meter(direct, albedo, emission, radiance, sky_mask, unlit_mask, tunables, *, indirect=None, daylight=False) -> Metering`:
  - W_d is `estimate_white(direct, albedo, mask, …)`, as today.
  - When `daylight` and `indirect` is given: W_t is `estimate_white(direct + indirect, albedo, neutral_mask(albedo, mask, …), …)`, and W = `sky_bounce_white(W_d, W_t)`. Otherwise W = W_d.
  - A non-finite indirect pixel is left out.
  - The reading is metered with the final W, as today.
- Produces `total_light_region(direct, indirect, albedo, emission, sky_mask, unlit_mask, tunables) -> np.ndarray`: the pixels W_t is measured on (masked, neutral, lit above `tone.directLightFloor` × the 99th percentile of Y(t)). Task 9's `cw1` uses it.

- [ ] **Step 1: Write the failing tests.** Synthetic 64 × 64 arrays, as Plan 3's.
  - Plan 3's tests stay unchanged and must still pass: the closed green room, the wood floor, the sunlit floor beside a shaded green wall, the swapped walls.
  - Each new test asserts Δuv(W, the stated W) ≤ `checks.neutralWhiteDeltaUvMax`, unless it says "exactly". The sun is `white_at(4600, 0.003)`; the sky is `white_at(9000, 0.003)`.

  | Test | Inputs | Expected W |
  | --- | --- | --- |
  | `test_AC_31_5_a_white_ceiling_in_a_green_room_keeps_the_direct_white_under_white_light` | daylight; white direct on all pixels; green walls bounce green onto a white ceiling (`indirect` = A × (0.1, 0.5, 0.1) × k) | W_d (neutral) |
  | `test_AC_31_5_a_white_ceiling_in_a_green_room_keeps_the_direct_white_under_the_sun` | the same under the sun | W_d |
  | `test_AC_31_5_white_walls_over_a_large_wood_floor_keep_the_direct_white` | white light and the sun; a wood floor (0.4, 0.25, 0.12) bounces warm onto white walls | W_d |
  | `test_AC_31_5_white_walls_lit_by_skylight_bounce_move_w_toward_the_sky` | the sun lights 10 % of the pixels (a floor patch); white walls get only sky bounce | CCT(W) = CCT(W_t) ± 1 %, at least 500 K above CCT(W_d); Duv(W) = Duv(W_d) within 1e-4 |
  | `test_AC_31_5_a_night_room_of_warm_lamps_over_wood_keeps_the_direct_white` | `daylight` False; warm direct, wood bounce | W_d exactly |
  | `test_AC_31_5_a_night_room_whose_bounce_reads_cooler_keeps_the_direct_white` | `daylight` False; white lamps; indirect slightly blue | W_d exactly |
  | `test_AC_31_5_a_cooler_but_magenta_bounce_counts_only_its_cooler_part` | W_t cooler with Duv −0.01 | Duv(W) = Duv(W_d) |
  | `test_AC_31_5_a_warmer_bounce_by_day_leaves_w_alone` | — | W_d exactly |
  | `test_AC_31_5_too_few_neutral_pixels_leave_the_direct_white` | the neutral mask under `tone.meterMinShare` | W_d exactly |
  | `test_AC_31_5_a_non_finite_indirect_pixel_is_left_out` | NaN or inf at 10 % | W equals the result without those pixels |
  | `test_AC_31_5_the_meter_reads_with_the_final_white` | — | reading = GREY_CARD × logavg(Y(adapt(radiance, W, D)) / Y(A)), with W the moved one; `white_direct` = W_d |

- [ ] **Step 2: Run and see them fail.** `render-core/.venv/bin/pytest -q render-core/tests/test_white_point.py`
- [ ] **Step 3: Implement** the changes, and add the decisions row: the cooler-part rule, day only, and `neutralAlbedoRatioMax`.
- [ ] **Step 4: Run again.** The same command and the ExportConfigTest pass.
- [ ] **Step 5: Offline replay** (`w_replay.py`, WSL, `render-core/.venv`), on each case of Task 2.
  - Compute W_d and W with `meter(…, indirect=…, daylight=sun)`.
  - Sanity check: W_d is within Δuv 1e-4 of the W stored in that job's `final.npz`.
  - Re-tone `final.npz` with `replace(image, white_point=W, metered_luminance=reading)` through `tone.display`.
  - Measure **the wall box b\***: CIELAB b* of the mean of `compare.lin(rgb8)` over x 380–560, y 10–150, via `colorimetry.lab_from_rgb`. Do it with W_d (expect about −7, −10 and −13 for day, low sun and dusk, ±1.5) and with W.
  - Also report:
    - W's CCT and Δuv from W_d per case;
    - that `example7-night`'s W equals W_d exactly;
    - Modern Flat's CCT move.
  - Write `replay.json`.
- [ ] **Step 6: Decision point.**
  - **(a)** b* ≥ `checks.wallBoxBStarMin` (−8) on day, low sun and dusk: go on.
  - **(b)** Any case misses: **stop**. Spec §5.5 says to ask, not to widen the rule. The coordinator asks Suhayb, giving the three b* values:
    - "Accept these values; TH-51 becomes the lowest of them"
    - "Keep W as on 23 Nov; CW1 stays in the backlog (lamps only)"
    - "Stop and rethink"
- [ ] **Step 7: Commit** with the message `Let the white point count the sky's bounced light on near-neutral surfaces, toward the sky only (AC-31-5)`.

### Task 5: The engine — the indirect layer, the day flag, `measure.npz`

**Model:** sonnet. Wiring to fixed interfaces.

**Files:**
- Modify: `render-core/sunroom_render/engine.py`.
- Tests: `test_engine.py`, `test_sky_layers.py` if a numbering assertion moves.

**Interfaces:**
- Consumes: `white_point.meter(…, indirect=, daylight=)` (Task 4). If Task 2 took the fallback, the plan's amendment applies here.
- Produces `class LightLayers(NamedTuple)`: `direct`, `albedo`, `emission`, `indirect` ((H, W, 3) float32, top row first).
- Produces `read_light_layers(film) -> LightLayers`.
- `film_outputs` always numbers `INDIRECT_DIFFUSE` right after `EMISSION`.
- `_metered(image, light, daylight)` passes `indirect=light.indirect, daylight=daylight`.
  - `daylight` is the job's `SceneStats.sun`, so it is kept with a reused scene.
  - Previews and the final both do this.
- `measure.npz` also holds `indirect`.

- [ ] **Step 1: Write the failing tests.**
  - `test_AC_31_5_film_outputs_always_number_indirect_diffuse`: Plan 3's numbering test, extended: INDIRECT_DIFFUSE in all 8 flag combinations, numbers 0 to n−1 without gaps.
  - `test_AC_31_5_the_meter_gets_the_indirect_layer_and_the_day_flag`: monkeypatch `white_point.meter` to capture its arguments. A CPU day fixture passes `daylight` True and an (H, W, 3) `indirect`; a night fixture passes False.
  - `test_AC_31_5_a_night_job_measures_the_direct_white_point`: the night fixture's W in `final.npz` equals `estimate_white` over its `measure.npz` direct layer, exactly.
  - `test_AC_31_5_measure_npz_holds_the_indirect_layer`.
  - `test_AC_31_2_a_0_4_0_job_retones_as_it_was_toned` (Review Focus 3): a 0.4.0-style `final.npz` (W stored, `tone_record` present, no indirect anywhere), re-toned at its exposure, gives `final.png` byte for byte.
  - These must keep passing:
    - `test_AC_31_3_the_last_preview_and_the_final_agree_on_the_white_point` (day fixture, so W now uses the bounce; bar [TH-48]);
    - `test_AC_31_3_white_balance_and_the_meter_cost_a_1024_x_768_preview_little`, with the INDIRECT read and the total-light estimate inside the timed part, within TH-04/4.
- [ ] **Step 2: Run and see them fail.** `render-core/.venv/bin/pytest -q render-core/tests/test_engine.py -k "AC_31_5 or AC_31_2 or preview"`
- [ ] **Step 3: Implement** the changes.
- [ ] **Step 4: Run** `$SUITE` and the ExportConfigTest; both pass.
- [ ] **Step 5: Commit** with the message `Read the indirect-diffuse layer on every job and meter the white point with the sky's bounce by day (AC-31-5)`.

### Task 6: Planning the lamps — `lamps.py`

**Model:** sonnet. Geometry from the recon's method, with the rules fixed in the Choices table.

**Files:**
- Create: `render-core/sunroom_render/lamps.py`, `render-core/tests/test_lamps.py`.
- Modify: `render-core/tests/fixturegen.py`, `config/tunables.json` (the `lamps` block, with `keepSphereBelowGlass` 0; Task 7 adds Task 1's `cover…` leaves and sets `keepSphereBelowGlass`).

**Interfaces:**
- Produces `NONE, COVER, BULB = "none", "cover", "bulb"`.
- Produces `@dataclass(frozen=True) class SourcePlan` with these fields:

  | Field | Type | What |
  | --- | --- | --- |
  | `index` | int | into `lights.point` |
  | `kind` | str | |
  | `off` | bool | 0 W or black: nothing at all, as today |
  | `miss`, `glass`, `opaque` | float | first-hit shares, sits-on primitives skipped |
  | `passed` | tuple[float, float, float] | per channel, mean over all rays of the product of `kt` for glass-first rays (0 otherwise) |
  | `cover` | tuple[int, ...] | primitive indices |
  | `sits_on` | tuple[int, ...] | |
  | `bulb_mesh` | tuple[int, ...] | the opaque sits-on primitives that emit, when `sitsOnGlows` |
  | `bulb_radius_m` | float \| None | for a bulb without `bulb_mesh` |
  | `keeps_sphere` | bool | |
  | `nearest_m` | float \| None | d |

- Produces `@dataclass(frozen=True) class Cover`:
  - `object_id: str`, `primitives: tuple[int, ...]`, `sources: tuple[int, ...]`;
  - `power_W: float`: Σ of its sources;
  - `colour: tuple[float, float, float]`: Σ(`power_W` · `color` ⊙ (passed + (0 if keeps_sphere else miss))) / `power_W`;
  - `absorbs: bool`: true when its sources keep their spheres;
  - `centre: tuple[float, float, float]`: the power-weighted source position.
- Produces `plan_lamps(pkg: Package, tunables: dict) -> tuple[list[SourcePlan], list[Cover]]`. One cover per lamp object; a glass primitive belongs to one cover.
- Produces `detail_class(plan: SourcePlan) -> str` (tools only; the Choices table's five names and "none").
- Produces `fib_sphere(n: int) -> np.ndarray`: the recon's.
- `fixturegen.make_package(…, lamp_body=None, lamp_glass_colour=(1, 1, 1), lamp_power_W=None, lamp_sources=1)` with `LAMP_BODIES`:
  - `glass`: a closed glass icosphere, r 0.08 m, round `LAMP`;
  - `double-glass`: two concentric shells, r 0.07 and 0.08;
  - `glass-opaque`: a glass side band plus an opaque bottom cap, open at the top;
  - `shade`: an opaque cylinder, r 0.12, open at the bottom, closed at the top;
  - `bare`: an opaque 2 × 2 × 15 cm stick whose top is 1.5 cm under the source;
  - `sits-on`: an opaque sphere, r 0.024, whose surface passes through the source.

  The lamp object's `nodes` become `["lamp", "lampbody"]`. `lamp_sources` 2 puts two sources 2 cm apart inside the same body.

- [ ] **Step 1: Write the failing tests** (no rendering).
  - `test_AC_11_4_each_fixture_body_gets_its_kind`, parametrised:
    - glass → cover, glass ≥ 0.95;
    - glass-opaque → cover, glass 0.3–0.7, miss > 0.1;
    - shade → bulb, miss 0.3–0.7;
    - bare → bulb, miss ≥ 0.8;
    - no body → none.
  - `test_AC_11_4_what_passes_a_glass_shell_is_its_transmission`: kt (0.9, 0.8, 0.7) gives passed ≈ kt within 0.02 for `glass`, and kt² for `double-glass`.
  - `test_AC_11_4_rays_that_hit_an_opaque_part_first_pass_nothing`.
  - `test_AC_11_4_a_bulb_fits_inside_its_body`:
    - for shade and bare, r = max(`bulbMinRadius_m`, min(`radius_m`, f × d));
    - r < d whenever f × d ≥ the floor;
    - r ≤ `radius_m`.
  - `test_AC_11_4_a_source_sitting_on_a_mesh_skips_it_for_the_class_and_makes_it_the_bulb`: `sits-on` gives `sits_on` = `bulb_mesh` = that primitive. With `sitsOnGlows` 0, `bulb_mesh` is empty and the radius ignores it.
  - `test_AC_11_4_two_sources_in_one_lamp_share_one_cover_and_sum_their_watts`.
  - `test_AC_11_4_a_glass_part_hit_by_few_rays_is_not_in_the_cover` (Review Focus 2): a 1 cm glass bead in the shade body.
  - `test_AC_11_4_odd_sources_are_planned_as_today_without_an_error` (Review Focus 2): each of these gives none, or `off`, with no exception:
    - an `objectId` with no object;
    - an object without triangles;
    - 0 W;
    - a black colour.
  - `test_AC_11_4_the_plan_is_the_same_every_time`.
  - `test_AC_11_4_planning_a_large_lamp_takes_a_small_share_of_the_load_bar` (Review Focus 4): a 40,000-triangle body with 3 sources, best of 3, at most `checks.sceneLoadMax_s` / 10.
- [ ] **Step 2: Run and see them fail.** `render-core/.venv/bin/pytest -q render-core/tests/test_lamps.py`
- [ ] **Step 3: Implement.** Vectorise the ray–triangle test as `recon.tri_hits`. Pre-filter by the body's bounding box. Rays continue past glass hits (offset 1e-6 m) until they leave the body or hit something opaque.
- [ ] **Step 4: Run again.** The same command, `$SUITE` and the ExportConfigTest pass. The fixture's default package is unchanged, so old tests keep passing.
- [ ] **Step 5: Golden check** (WSL, read only).
  - Run `plan_lamps` on `PREV\<id>\gpu\scene.sh3d_render.json` for `example7`, `modern-flat`, `tiny-flat-35m2` and `alps-hotel`.
  - Expected kind counts (from the recon table):

    | Home | Cover | Bulb | None |
    | --- | --- | --- | --- |
    | Example7 | 17 | 6 | 3 |
    | Modern Flat | 6 | 1 | 4 |
    | Tiny Flat | 0 | 3 (sits-on) | 0 |
    | Alps Hotel | 28 | 30 | 6 |
    | Total | 51 | 40 | 13 |

  - Report each difference with its shares, and the seconds per home.
  - `rent-A9` may be run, but its numbers go to `<scratch>` only.
- [ ] **Step 6: Commit** with the message `Plan each lamp from its own body: glowing glass cover, bulb, or invisible light (AC-11-4)`.

### Task 7: The scene — glowing covers, bulbs, the glow switch

**Model:** opus. Light power, emission direction and goal 2 must all be right together, and every lamp in every home passes through here.

**Files:**
- Modify: `render-core/sunroom_render/scene_loader.py`, `render-core/sunroom_render/materials.py`, `render-core/tests/fixturegen.py` (a `mirror=True` quad facing the lamp and the camera), and `config/tunables.json` (Task 1's `lamps.cover…` leaves, `lamps.keepSphereBelowGlass` and `checks.lampLightChangeFixtureMax`).
- Create: `render-core/tests/test_lamp_glow.py`.

**Interfaces:**
- Consumes: `lamps.plan_lamps` (Task 6) and Task 1's `report.json["chosen"]`.
- Produces `materials.cover_props(name: str, mat: dict, colour: list[float], power_W: float, efficacy: float, tunables: dict, absorbs: bool) -> dict`:
  - Task 1's material from the glass's base colour, plus `emission_props`.
  - `absorbs` gives no transmission (kt 0, or `matte` kd 0).
- Produces `scene_loader._add_lamps(scene, props, pkg, tunables) -> tuple[dict[int, str], list[dict], int, int]`, returning:
  - the cover emitters for `_add_geometry` (primitive → material `g<cover>_<primitive>`, power split by area);
  - the `lights.point[]` entries that stay sphere lights;
  - the number of covers;
  - the number of bulbs.
  - Bulbs are meshes `b<k>` with material `bm<k>` (`matte` kd 0 plus emission, the source's `color` and full `power_W`). A sits-on bulb mesh gets an emitter material like a cover's, without transmission.
  - `lamps.glow` 0 returns ({}, every entry, 0, 0).
- `build_scene` calls it before `_add_geometry`. It merges its emitters with the mesh lights'; a primitive in both is left to the mesh light, with a note. `_add_point_lights` gets the kept entries only.
- `SceneStats` gains `lamp_covers: int = 0` and `lamp_bulbs: int = 0`.

- [ ] **Step 1: Measure the fixture tolerance first.**
  - Render the `glass` fixture glow-off twice with different seeds: PATHCPU, 64 × 48, `SAMPLES` as `test_scene_loader.render_rgb`.
  - Set `checks.lampLightChangeFixtureMax` to max(0.05, 3 × the larger relative patch difference), rounded up to 0.01.
  - If that exceeds 0.15, raise the samples instead.
- [ ] **Step 2: Write the failing tests.** Patches are the floor under the lamp and the far wall. Reuse `render_rgb` from `test_scene_loader.py`.
  - `test_AC_11_4_a_lamp_inside_glass_glows_and_its_sphere_light_is_gone`:
    - no `scene.lights.p*` for it;
    - the cover materials' emission colour = `color` ⊙ (passed + miss) and power = `power_W`;
    - the camera sees EMISSION > 0 on the globe.
  - `test_AC_11_4_cover_triangles_face_away_from_the_source`.
  - `test_AC_11_4_a_bulb_glows_inside_its_shade_and_never_touches_it`:
    - every vertex of `b<k>` lies within r of the source, and r < d;
    - a camera looking up into the shade sees EMISSION > 0 at the source's pixel.
  - `test_AC_11_4_a_light_without_a_body_stays_an_invisible_sphere`: the default fixture's props are unchanged.
  - `test_AC_11_4_a_lamp_at_0_w_or_black_glows_nothing`: a night render has EMISSION 0 everywhere.
  - `test_AC_11_4_a_lamp_body_without_its_light_entry_does_not_glow`: an exporter-skipped light (a hidden level, or P = 0) is drawn as plain geometry.
  - `test_AC_11_4_glow_off_builds_the_lights_of_renderer_0_4_0`: with `lamps.glow` 0, the `scene.lights.*` and glass material props equal those of a build of the same package with every source planned none.
  - `test_AC_11_4_TH_50_each_lamp_lights_the_room_as_with_the_glow_off`, parametrised glass, glass-opaque, shade, bare: each patch's Y, glow-on over glow-off, within 1 ± `checks.lampLightChangeFixtureMax`.
  - `test_AC_11_4_two_sources_in_one_glass_globe_light_the_room_as_the_two_did`: the same bar.
  - `test_AC_11_4_a_source_sitting_on_its_bulb_mesh_makes_that_mesh_glow`.
  - `test_AC_11_4_glowing_glass_seen_in_a_mirror_moves_neither_the_meter_nor_w` (Review Focus 1).
  - `test_AC_11_4_a_red_glass_globe_glows_red_and_lights_the_room_as_before` (Review Focus 5): kt (0.9, 0.2, 0.1). The emission colour ∝ kt per channel. The wall patch's colour, glow-on against glow-off, is within Δuv `checks.neutralWhiteDeltaUvMax`.
  - `test_scene_counts_know_the_covers_and_bulbs`.
- [ ] **Step 3: Run and see them fail.** `render-core/.venv/bin/pytest -q render-core/tests/test_lamp_glow.py`
- [ ] **Step 4: Implement** the changes.
  - If the shade or bare fixture misses the bar because the bulb sits too close to the body, lower `lamps.bulbFraction` (to 0.3 at least). Record the value and the reason in a decisions row.
- [ ] **Step 5: Run** `$SUITE` and the ExportConfigTest; both pass.
- [ ] **Step 6: Commit** with the message `Make lamps that are on glow: frosted glowing glass where glass surrounds the light, a small bulb where it is seen directly (AC-11-4, TH-50)`.

### Task 8: The CLI's `--no-glow`, renderer 0.5.0, the log line

**Model:** haiku. Mechanical, with the tests given.

**Files:** Modify `render-core/sunroom_render/__main__.py`, `engine.py` (one log line), `__init__.py`, `render-core/pyproject.toml` and `render-core/tests/test_protocol.py` (`RENDERER_VERSION = "0.5.0"`).

**Interfaces:**
- `render JSON … [--no-glow]` runs the job with a `Config` whose `lamps.glow` is 0 (`dataclasses.replace`). The protocol path has no such option.
- `renderer.log` gains one line after the scene loads: `lamps: <covers> glowing covers, <bulbs> bulbs, <spheres> sphere lights`.
- **Why the version moves here:** Task 14 installs the branch renderer on Windows. It must say 0.5.0 in `hello` and in its logs from the first install.

- [ ] **Step 1: Write the failing tests.**
  - `test_AC_11_4_no_glow_renders_lamps_as_0_4_0_did`: the CLI on the `glass` fixture. With `--no-glow` and `--measure`, EMISSION is 0 and the log line says 0 covers; without the flag, 1 cover.
  - `test_protocol`'s version test with 0.5.0.
- [ ] **Step 2: Run** `render-core/.venv/bin/pytest -q render-core/tests/test_engine.py render-core/tests/test_protocol.py -k "no_glow or version"` and see them fail.
- [ ] **Step 3: Implement** the changes.
- [ ] **Step 4: Run** `$SUITE`; it passes.
- [ ] **Step 5: Commit twice.**
  - `Render lamps without the glow on request, for the tools' baseline (AC-11-4)`
  - `Renderer 0.5.0: glowing lamps, the sky's bounce in the white point (AC-11-4, AC-31-5)`

### Task 9: The look summary — `cw1` redefined, the wall box, glow-off renders, noise marks

**Model:** sonnet.

**Files:** Modify `plugin/tools/compare.py`, `plugin/tools/test_compare.py` and `config/tunables.json` (`checks.lampLightChangeMax` 0.05, `checks.wallBoxBStarMin` −8, `checks.noiseIncreaseMax` 0.10).

**Interfaces:**
- Consumes:
  - `white_point.total_light_region`, `meter(…, indirect=, daylight=)` and `Metering.white_direct` (Task 4);
  - `measure.npz` `indirect` (Task 5);
  - `--no-glow` (Task 8);
  - the lamp case ids (Task 10, fixed here).
- Produces:
  - `LAMP_CASES = ("example7-lamps-night", "example7-lamps-day", "modern-flat-lamps-night", "alps-hotel-lamps-night")`;
  - `LAMP_HOME_PREFIX = "calib-lamp-"`;
  - `NO_GLOW = "gpu-noglow"`.
- `renderer_command(renderer, scene, preset, glow=True)` adds `--no-glow` when `glow` is false. `render_on_windows(…, glow=True)`.
- `main`: a case in `LAMP_CASES`, or whose id starts with `LAMP_HOME_PREFIX`, is rendered a second time with `glow=False` into `<run>/<id>/gpu-noglow/`.
- `_measure_layers(folder)` returns `(direct, albedo, emission, indirect | None)`.
- **`cw1`**: on day cases, the region is `white_point.total_light_region(…)` (the pixels W is measured on). The value is C*ab of the mean display colour there at the shipped D, over the same at D = 0. The bar is unchanged ((1 − D) + `neutralChromaSlack`); null below `CW1_CHROMA_MIN`. Without `indirect`, the region is direct-only and a note says so.
- **The wall box:** `LOOK_BOXES["wallBox"]` = x 380–560, y 10–150 for `example7`, `example7-low-sun` and `example7-dusk`. `wall_box_b_star(rgb8, boxes) -> float` is Task 4's definition. Mark `wallB:<case>` at ≥ `checks.wallBoxBStarMin`, the bar written `[min, math.inf]`.
- **`--previous RUN`** with `--summary`:
  - per case present in both runs: `noise:<case>`, grain and speckles (`clean_check.grain`, `clean_check.speckles`) of the toned image, each over the previous run's (re-toned the same way). Passes when both ≤ 1 + `checks.noiseIncreaseMax`.
  - per night case in both: `nightW:<case>`, Δuv(W, the previous W) ≤ `checks.neutralWhiteDeltaUvMax`.
  - per lamp case: `noise:<case>` against its own `gpu-noglow` render instead.
- `nightGrainOverDay` keeps its case set: `LAMP_CASES` are left out of it.
- **Lamp calibration rows:** `lamp_rows(measured_on: dict, measured_off: dict) -> list[dict]`, per lamp home and patch:
  - {`home`, `patch`, `on`, `off`, `ratio`, `within`, `leftOut`};
  - `within`: |ratio − 1| ≤ `checks.lampLightChangeMax`;
  - left out with a note when the glow-off Y is below `LAMP_PATCH_MIN_SHARE` = 0.05 of the home's brightest glow-off patch.
  - They go into `calibration.json` and `calibration.md` beside the SunFlow rows. `calibration_rows` skips the lamp homes. `--calibration --from RUN` measures them too.

- [ ] **Step 1: Write the failing tests.** Synthetic run folders and Plan 3's `write_case`, extended with `indirect`.
  - `test_UC_41_the_renderer_is_asked_for_no_glow_only_when_told`
  - `test_AC_11_4_lamp_cases_and_lamp_homes_are_rendered_a_second_time_without_the_glow`: a fake `render` records the calls.
  - `test_AC_11_4_TH_50_lamp_rows_compare_glow_on_with_glow_off_per_patch`: 1.03 passes, 1.08 fails, a dim patch is left out with a note.
  - `test_AC_31_5_cw1_is_measured_on_the_pixels_w_is_measured_on`: a room whose neutral walls are lit only by bounce gets a value, not null. At W from total light it passes the bar.
  - `test_AC_31_5_TH_51_the_wall_box_b_star_is_marked`
  - `test_AC_31_5_a_measure_npz_without_indirect_gives_the_direct_white_and_a_note` (Review Focus 3)
  - `test_UC_20_noise_marks_compare_with_the_previous_run_or_the_glow_off_render`
  - `test_AC_31_5_night_white_points_are_marked_against_the_previous_run`
  - `test_UC_20_lamp_cases_stay_out_of_the_night_over_day_grain_figure`
- [ ] **Step 2: Run and see them fail.** `render-core/.venv/bin/pytest -q plugin/tools/test_compare.py`
- [ ] **Step 3: Implement** the changes.
- [ ] **Step 4: Run again.** The same command and the ExportConfigTest pass.
- [ ] **Step 5: Check on real data.** Run `render-core/.venv/bin/python plugin/tools/compare.py --summary <PREV, Windows path> > <scratch>/prev-summary.json`.
  - Expected: `wallB` for example7, example7-low-sun and example7-dusk reproduces −7, −10 and −13, each ±1. These are the backlog's figures, under the direct W, since `PREV` has no `indirect`.
  - If it does not, find the measure that does (the backlog and `docs/phase2-log.md`, "Plan 3") before going on.
- [ ] **Step 6: Commit** with the message `Measure CW1 where the white point is measured, mark the white wall's b*, render lamps glow-off for comparison (AC-31-5, AC-41-3, AC-11-4, UC-20)`.

### Task 10: Lamp views — `lamp_views.py` and four lamp cases

**Model:** sonnet. The cameras are chosen by measurement, then checked by looking at draft renders.

**Files:**
- Create: `plugin/tools/lamp_views.py`, `plugin/tools/test_lamp_views.py`.
- Modify: `plugin/src/windowsTest/java/sh3dgpu/compare/ComparisonCases.java`, `ComparisonCasesWinTest.java` and `ComparisonWinTest.java`.

**Interfaces:**
- Produces `sh3d_view_to_camera(x_cm, y_cm, z_cm, yaw, pitch, fov) -> dict`:
  - `position` (x/100, −y/100, z/100);
  - `forward` (−sin yaw · cos pitch, −cos yaw · cos pitch, −sin pitch);
  - `up` (0, 0, 1) orthogonalised;
  - `horizontalFov_deg`.
  - The fixture's `camera.sh3d` block maps to its `position` and `forward`. Check also against the four `PREV` golden packages' `camera.sh3d` blocks; stop if they disagree.
- Produces `lamp_report(package: Path, camera: dict | None, tunables: dict) -> list[dict]`. Per lamp object with a source:
  - `objectId`, `name`, `detail` (`lamps.detail_class` of its first source), `kinds`;
  - `heightPx`: the projected height of its body's bounding box at the package's image size;
  - `inView`;
  - `visible`: the share of 24 area-sampled points on its body with no other object's opaque triangle in the way (as `recon.lamp_body_visibility`).
- Produces `coverage(reports: list[list[dict]]) -> dict`: per detail class, the lamps with `heightPx` ≥ `LAMP_MIN_PX` (40, spec §5.7) and `visible` ≥ `LAMP_VISIBLE_MIN` (0.5).
- CLI: `render-core/.venv/bin/python plugin/tools/lamp_views.py PACKAGE [--view X_CM,Y_CM,Z_CM,YAW,PITCH,FOV]…` prints JSON.
- Java: `ComparisonCases.View(double xCm, double yCm, double zCm, float yaw, float pitch, float fieldOfView)`, and a `Case` constructor that takes a `View`.
  - `applyTo` sets the clone's observer camera to the view and makes it the home's camera (`clone.setCamera(clone.getObserverCamera())`). The open home and its file are never touched.
  - The four cases come after `example7-dusk`, in this order:

    | Case | Home | Variant |
    | --- | --- | --- |
    | `example7-lamps-night` | Example7 | NIGHT |
    | `example7-lamps-day` | Example7, same view | DAY |
    | `modern-flat-lamps-night` | Modern Flat | NIGHT |
    | `alps-hotel-lamps-night` | Alps Hotel, inside a room | NIGHT |

  - That makes fifteen cases with `rent-A9`.
  - `referenceName` stays unique by id.
  - `ComparisonWinTest` asserts each lamp case's exported `camera.position` within 1 mm and `forward` within 0.1° of the view's.

- [ ] **Step 1: Write the failing Python tests.**
  - `test_UC_41_the_view_conversion_matches_the_fixture`
  - `test_UC_41_height_in_pixels_of_a_known_box`
  - `test_UC_41_a_lamp_behind_a_wall_is_not_visible`
  - `test_UC_41_coverage_counts_lamps_per_class_across_views`
- [ ] **Step 2: Run** `render-core/.venv/bin/pytest -q plugin/tools/test_lamp_views.py` and see them fail. Implement. Run again; they pass. From here on, `$SUITE` includes this file.
- [ ] **Step 3: Choose the views.**
  - On `PREV\example7\gpu`, `PREV\modern-flat\gpu` and `PREV\alps-hotel\gpu`, try candidate views with `lamp_views.py --view …`.
  - Start from the lamp positions in `lights.point[]`: Example7's dining room (hanging light, wall uplights), Modern Flat's living room (uplights, desk lamp), Alps Hotel inside a room (pendants, shades).
  - The three night views together must give `coverage` at least 2 lamps each for inside glass, glass plus opaque, and open shade or hood.
  - Check each chosen view by eye on a draft render. Copy the package, edit its JSON camera, then run `cmd.exe /c call "%LOCALAPPDATA%\Sunroom\renderer\sunroom-render.cmd" render "<json>" --preset draft` (0.4.0; framing only) and look at `final.png`.
  - If coverage needs another home or a fourth view, report to the coordinator, who amends `LAMP_CASES` in Task 9 and this task.
- [ ] **Step 4: Write the failing Windows tests** in `ComparisonCasesWinTest`:
  - `UC_41_theLampCasesComeAfterDuskWithTheirViews`;
  - `UC_41_aLampCaseSetsTheObserverCameraOnTheCloneOnly`.
  - Run `plugin/tools/windows_test.sh --select ComparisonCasesWinTest` and see them fail.
- [ ] **Step 5: Implement** the Java changes. The same run exits 0. `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew build` gives BUILD SUCCESSFUL.
- [ ] **Step 6: Commit twice.**
  - `Add a tool that reports which lamps a camera shows, and how large (UC-41, AC-11-4)`
  - `Add four comparison cases aimed at lamps: Example7 by night and day, Modern Flat, Alps Hotel (UC-41, AC-11-4)`

  Each commit records the views and their coverage in its message body.

### Task 11: The lamp calibration homes

**Model:** sonnet.

**Files:** Modify `plugin/src/windowsTest/java/sh3dgpu/compare/CalibrationScenes.java`, `CalibrationScenesWinTest.java`, `ComparisonCases.java` (`calibration` passes the golden dir) and `ComparisonWinTest.java` (`assertCalibrationLights` for lamp homes).

**Interfaces:**
- Produces four homes in the usual calibration room (grey `SURFACE`, night, the visitor at (50, 50, 170) cm):

  | Home | Class |
  | --- | --- |
  | `calib-lamp-glass` | inside glass |
  | `calib-lamp-glass-opaque` | glass plus opaque |
  | `calib-lamp-shade` | open shade or hood |
  | `calib-lamp-bare` | bare |

  - Each holds one lamp at the room's centre, at its default elevation.
  - `build(Path goldenDir)` replaces `build()`. `RECIPE_VERSION` does not change, so the existing homes and their SunFlow cache keys stay valid.
  - Patches: two the lamp lights directly in both renders, from the floor under it, the ceiling above it and the far wall at 1.25 m. Their `lights()` entries have `kind` `"lamp"`, `catalogId` (or `"alps-hotel:<objectId>"`) and `class`.
- `assertCalibrationLights`: a lamp home's package has one `lights.point[]` per source of its lamp, `power_W` = kPoint · P², colour lin(source colour), and the lamp's object carries triangles.

- [ ] **Step 1: Probe the catalog.**
  - Add `CalibrationScenesWinTest.AC_11_4_exportsEachCatalogLightForClassification`. It exports one package per light of the default catalog that has a model with triangles (ids from `DefaultFurnitureCatalog.properties`; `grep -a`), each alone in the calibration room, into `sunroom.out/lamp-probe/<n>/`.
  - Run `plugin/tools/windows_test.sh --select CalibrationScenesWinTest`, then `lamp_views.py` on each package.
  - Pick, per class, the first catalog light whose sources all plan to it.
  - The catalog has no candle. For `calib-lamp-bare`, use Alps Hotel's candle: the first `lights.point[]` source of `PREV\alps-hotel\gpu` whose detail class is bare, found in `AlpsHotel.sh3d` by its object id and copied into the room.
  - Record the class of every probed light in the task report.
- [ ] **Step 2: Write the failing Windows test** `AC_11_4_theLampHomesHoldOneLampOfEachClassWithLitPatches`. It covers the ids, the lamps, the patches projecting inside the image, and the home file written only when its recipe changes. Run it and see it fail.
- [ ] **Step 3: Implement** the changes. `windows_test.sh --select CalibrationScenesWinTest` exits 0, and `./gradlew build` gives BUILD SUCCESSFUL.
- [ ] **Step 4: Commit** with the message `Add calibration homes with one lamp of each glowing class, for the glow-on/glow-off light check (AC-11-4, TH-50)`.

### Task 12: The rulebook — MT10 and CW1

**Model:** opus. The rulebook teaches Suhayb to judge, and the words are judgement.

It can run at any time before Task 16.

**Files:** Modify `docs/look-rules.md`.

- [ ] **Step 1: Amend MT10** as spec §7 and §11 Q5 say, keeping its format:
  - **You should see:** the lamp's own glass glows evenly in the lamp's colour and its brightest part clips to white; where the light is seen with no glass in the way (a candle, an open shade from below), a small bulb glows.
  - A shade glows only where it is translucent. SH3D cannot tell a fabric or paper shade from a metal one, so an opaque shade stays dark outside and lit inside: not a fail.
  - No halo: one global curve (Plan 3's D2).
  - **You should not see:** a lamp that is on drawn dark, a glowing ball where no lamp is, a bulb poking through glass or a shade, the room brighter or darker than with the glow off.
- [ ] **Step 2: Update CW1's "today" text** and **"What the tone stage does now"**:
  - it now says PBR Neutral, not AgX (stale since 23 Nov);
  - W counts the sky's bounced light on near-neutral surfaces, toward the sky's colour only, by day;
  - lamps keep the colour their author picked.
- [ ] **Step 3: Check the count.** `render-core/.venv/bin/python -c "import sys; sys.path.insert(0, 'plugin/tools'); import look_pages; print(len(look_pages.parse_rules(open('docs/look-rules.md', encoding='utf-8').read())))"` prints `46`.
- [ ] **Step 4: Commit** with the message `Amend MT10 to what lamps can show, and CW1 to the white point with the sky's bounce (AC-11-4, AC-31-5, UC-41)`.

### Task 13: The pages — the "GPU before" column and the lamp cases' frames

**Model:** sonnet.

**Files:** Modify `plugin/tools/look_pages.py`, `plugin/tools/test_look_pages.py` and `plugin/tools/look_crops.json`.

**Interfaces:**
- Consumes: `compare.NO_GLOW` and `compare.LAMP_CASES` (Task 9).
- `build_pages(…, previous: Path | None = None)` and CLI `--previous RUN`.
- Column `before` ("GPU before"):
  - `new_image` of `<previous>/<case>/gpu/final.npz` (its stored W: exactly 23 Nov's look), captioned "23 Nov (renderer 0.4.0)";
  - for a case not in `previous`: `<run>/<case>/gpu-noglow/final.npz`, captioned "lamps not glowing";
  - else "not available: new case".
- Rule pages show **GPU new | GPU before | SunFlow | YafaRay**, plus the other curve on CW7, CW8, TM3 and EX2, and D = 0 on CW5. The 0.3.0 `today` column is kept for the teaching page only.
- `look_crops.json` gains a whole-frame crop (box 0, 0, 1024, 768, scale 1) for each of the four lamp cases, with rules MT10, CW1, CW2, CW4, EX5, TM3, LT1, MT7 and IQ2 (the day one: MT10, CW1, CW6, EX3, TM3). Detail crops come in Task 16.

- [ ] **Step 1: Write the failing tests.**
  - `test_AC_41_2_before_is_the_previous_runs_image_as_it_was_toned`
  - `test_AC_41_2_before_of_a_new_lamp_case_is_its_glow_off_render`
  - Change `test_AC_41_2_columns_are_new_today_sunflow_yafaray_with_neutral_on_colour_rules` on purpose: "GPU before" replaces "GPU today" on rule pages, with a comment saying why.
  - The teaching test still finds the `today` TM4 crop.
- [ ] **Step 2: Run** `render-core/.venv/bin/pytest -q plugin/tools/test_look_pages.py` and see them fail. Implement. Run again; they pass, and `test_AC_41_2_every_crop_box_lies_inside_its_case_image` passes on the new crops.
- [ ] **Step 3: Commit** with the message `Show the image of 23 Nov, or the lamps not glowing, beside the new one on the rule pages (AC-41-2)`.

### Task 14: Install the branch renderer and run everything

**Model:** haiku. Mechanical runs and collected numbers; Task 15 interprets them.

- [ ] **Step 1: Install and check.**
  - Run `render-core/tools/install_windows.sh > <scratch>/install.log 2>&1`. On a refusal, the coordinator asks Suhayb to close SH3D.
  - Run `render-core/.venv/bin/python render-core/tools/win_e2e.py > <scratch>/e2e.json`. Expected: exit 0, and `hello` says renderer 0.5.0.
- [ ] **Step 2: Timing.**
  - `.venv/bin/python plugin/tools/m3_check.py > <scratch>/m3.json`: exit 0; the largest frame gap ≤ TH-04; VRAM returns (AC-07-1).
  - `.venv/bin/python plugin/tools/m3_check.py --golden > <scratch>/m3-golden.json`: exit 0; `load_s` ≤ `checks.sceneLoadMax_s` on every home; record speckles and grain.
- [ ] **Step 3: Calibration.**
  - Run `plugin/tools/windows_test.sh --select ComparisonWinTest --timeout 3600 -Dsunroom.calibration=true` (SunFlow references for the four lamp homes).
  - Then `render-core/.venv/bin/python plugin/tools/compare.py --calibration > <scratch>/calib.json` (all homes; the lamp homes twice).
  - Keep the run folder's `calibration.md`.
- [ ] **Step 4: Comparison.**
  - Run `plugin/tools/windows_test.sh --select ComparisonWinTest --timeout 7200` in the background. It renders the four lamp cases' SunFlow and YafaRay references; the others are cached. If SunFlow runs out of heap, render the missing one alone with `-Dsunroom.compare.cases=ID`.
  - Then `render-core/.venv/bin/python plugin/tools/compare.py > <scratch>/compare.json`. Expected: exit 0, and a run folder with fifteen cases, each lamp case also holding `gpu-noglow\`.
- [ ] **Step 5: First summary.** `compare.py --summary <run> --previous <PREV> > <run>\summary-first.json`. Exit 1 is allowed here. Also run `lamp_views.py` on the four lamp cases' exported packages and keep the coverage.
- [ ] **Step 6: Report** as a file:
  - the run folders' Windows and WSL paths;
  - per case: W, its CCT, Δuv from 23 Nov, the meter, render seconds and notes;
  - the `failed` list;
  - the TH-50 rows;
  - the wall-box b*;
  - the noise marks;
  - the m3 figures;
  - the lamp coverage.

  Nothing in git changes, so there is no commit.

### Task 15: Read the results — goals 2 to 4, noise, the bars

**Model:** opus. These figures decide whether the lamps light the room as before and whether the walls read white.

**Files:** Modify `config/tunables.json` (only as below), `docs/decisions.md` and `docs/phase2-log.md` (the figures, under a new "Plan 4" section).

- [ ] **Step 1: Goal 2 ([TH-50]).** Read the lamp rows. A class that misses `checks.lampLightChangeMax`:
  - glass plus opaque: set `lamps.keepSphereBelowGlass` as Task 1's uplight figures say;
  - inside glass, shade or bare: check whether the share computation (passed, miss) or the bulb's f explains it, and fix it in its task's code with a test.

  Re-render only the lamp homes with `compare.py --calibration --cases calib-lamp-…`. At most two tries. Then **stop**: the coordinator asks Suhayb, giving the class, its patches and its ratio:
  - "Accept this miss"
  - "Keep that class's lamps as today (no glow) for now"
  - "Stop and rethink"
- [ ] **Step 2: Goal 3 ([TH-51]).** If `wallB` misses on day, low sun or dusk, **stop**: the coordinator asks Task 4 Step 6's question with the real figures.
- [ ] **Step 3: Goal 4 and the night.**
  - Every `nightW` passes (night W unchanged since 23 Nov).
  - Each day case's W move is reported: CCT before and after.
  - EX1, the white wall, band (b) and TM5 still pass, or are listed as before (the W move shifts the meter a little, spec §9).
- [ ] **Step 4: Noise.** Every `noise` mark passes. A miss is a firefly regression against an anti-goal. Report it with crops of the case, then **stop**: the coordinator asks Suhayb:
  - "Accept this miss"
  - "Judge it in the verdict round (IQ2) and fix it in the fix round if it fails"
  - "Stop and rethink"
- [ ] **Step 5: Bars.**
  - Propose TH-50 and TH-51 with the measured figures. Check `checks.lampLightChangeFixtureMax` against the CPU figures, and change it only with a stated reason.
  - Write the "Plan 4" log section's figures: lamp kinds per home (golden only), the TH-50 table, W per case, the wall b*, noise and m3.
- [ ] **Step 6: Final summary.**
  - Run `compare.py --summary <run> --previous <PREV>`. `failed` should be empty, or each failure listed with its reason. Plan 3's two band-(b) misses and two TM5 misses were accepted by Suhayb and stay accepted if unchanged.
  - Run `$SUITE` and the ExportConfigTest.
  - Commit with the message `Read Plan 4's comparison: the lamps light the room as before, the walls in bounced light (AC-11-4, AC-31-5, TH-50, TH-51)`.

### Task 16: Crops and pages

**Model:** sonnet for Steps 1–2 (picking crops means looking at the images).

- [ ] **Step 1: Add detail crops** to `look_crops.json`, by looking at each lamp case's `gpu-auto.png` and its glow-off `final.png`.
  - At least two glowing lamps of each class.
  - A bulb in an open shade.
  - A lamp reflected at night (MT7).
  - A bulb shadow (LT1).
  - The glowing core clipping (TM3).
  - Example7's wall box at day, low sun and dusk (CW1).
  - Teach crops for MT10:
    - a pass from `example7-lamps-night`'s new column;
    - a fail from its `before` column ("lamp is on, drawn dark").
  - Check each crop shows what its rule asks.
  - Commit with the message `Add crops of the lamp cases and the bounce-lit walls (AC-41-2)`.
- [ ] **Step 2: Build the pages.** Run `render-core/.venv/bin/python plugin/tools/look_pages.py <run> --previous <PREV>`.
  - Every rule of Task 17 has its crops on its page, plus whole frames where the rule judges the whole frame (CW1, CW2, CW4, CW5, CW6, EX3, EX5).
  - Every page opens offline.

### Task 17: The verdict round

**Model:** the coordinator asks. A haiku subagent may write the question list.

- [ ] **Step 1: Viewing conditions.** Ask: "Before you judge: Windows Night light off, HDR off, the monitor in sRGB mode, the pages in Edge or Chrome. Ready?" Options: **Ready** / **Can't turn HDR off** / **Can't find an sRGB mode** / **Something else**.
- [ ] **Step 2: List the questions** in `<run>\verdicts.json`, in this order, four per call. For each: its page and anchor, and one line each on pass and fail from the rulebook.
  1. CW1, CW2, CW4, CW5
  2. CW6, EX3, EX5, TM3
  3. MT10, MT6, MT7, LT1
  4. LT6, IQ2
- [ ] **Step 3: Ask.** Each question reads: "<ID> <title>. Open `C:\Users\Suhayb\AppData\Local\Sunroom\compare\<run>\look\<page>.html#<ID>` (Win+R). Pass: <…>. Fail: <…>. Compare with the GPU before column. Your verdict?" Options: **Pass** / **Fail** / **Can't tell**, with free text for notes.
  - **IQ2** failed on 23 Nov, so its question is different: "Compared with GPU before, are there more bright dots?" Options: **Same or fewer** / **More** / **Can't tell**.
  - **"Can't tell":** add a better crop or a whole frame, rebuild, and ask once more in this round.
  - **A question or a finding in free text:** answer it, then re-ask.
- [ ] **Step 4: Record** each verdict in `verdicts.json`: rule, owner, verdict, crop path, note.
  - Success: MT10 and CW1 pass, IQ2 is "Same or fewer", and no other rule fails.
  - Otherwise go to Task 18 for a fail this plan's tunables can reach. A fail outside them goes to a new backlog entry with Suhayb's OK (Task 19).

### Task 18: The fix round (at most one, only if a rule failed)

**Model:** opus.

It may change only this plan's tunables:
- `lamps.*` (the classification thresholds, f, the floor, `sitsOnGlows`, `keepSphereBelowGlass`, the frosted material's values);
- `tone.neutralAlbedoRatioMax`;
- the details of the cooler-part rule in `white_point.sky_bounce_white` (spec §5.9).

Anything else needs Suhayb first; the coordinator asks him.

- [ ] **Step 1: Write a failing test** that pins the fix, where one applies. Run it and see it fail.
- [ ] **Step 2: Implement the fix.**
  - A W change re-tones from the run's layers. Re-run `compare.py --summary` after re-rendering the affected cases (`--cases`).
  - A lamp change re-renders the affected cases and lamp homes.
- [ ] **Step 3: Check.**
  - Run `$SUITE`, `compare.py --summary <run> --previous <PREV>` and `look_pages.py <run> --previous <PREV>`.
  - Commit with the message `Fix round: <what changed> (AC-11-4 / AC-31-5)`.
- [ ] **Step 4: Re-ask** (coordinator) only the failed rules, once each. A rule still failing gets one more question: "Move <ID> to the backlog?" Options: **Yes** / **No, let's discuss**. Record the answer.

### Task 19: Documents (spec §7)

**Model:** sonnet. Edits to a fixed list, with the figures taken from Tasks 1, 2, 4, 6, 14, 15 and 17.

**Files:**
- `CLAUDE.md`
- `docs/scene-contract.md` (§8, §13, and the `measure.npz` entry)
- `docs/decisions.md`
- `docs/requirements/review.md` (a new §9)
- `docs/phase2-log.md` ("Plan 4")
- `docs/superpowers/plans/2026-11-22-phase2-plan3-backlog.md`

- [ ] **Step 1: `docs/scene-contract.md`.**
  - §8, renderer notes:
    - the lamp plan (kinds, rays, thresholds);
    - glowing covers (material, the share they let out, emission direction);
    - bulbs (radius, mesh);
    - what stays a sphere light;
    - `lamps.glow` and `--no-glow`.
  - §13: W from the total light on near-neutral surfaces, toward a higher CCT only, by day.
  - The `measure.npz` entry gains `indirect`.
- [ ] **Step 2: `docs/decisions.md`.** Rows for:
  - §2's six decisions;
  - Task 1's material;
  - the share computation;
  - `keepSphereBelowGlass`;
  - sits-on bulbs;
  - f and its floor;
  - the cooler-part rule and its day-only gate;
  - `lamps.glow` as a number;
  - the bare home's candle from Alps Hotel;
  - the "GPU before" column;
  - the version bump in Task 8.
- [ ] **Step 3: `docs/requirements/review.md` §9 "From Phase 2 Plan 4".** In Plan 3's §8 format: [AC-11-4], [AC-31-5], then each bar with its measured figures:
  - [TH-50] (±5 %, `checks.lampLightChangeMax`; the WSL fixtures at `checks.lampLightChangeFixtureMax`);
  - [TH-51] (b* ≥ −8, `checks.wallBoxBStarMin`);
  - [TH-52] (noise at most 10 % above the previous run, `checks.noiseIncreaseMax`).
- [ ] **Step 4: `CLAUDE.md`** Commands table:
  - renderer **0.5.0** with what it adds (Install renderer, Render a scene: `--no-glow`, `measure.npz` `indirect`);
  - Compare: fifteen cases, the lamp cases, `gpu-noglow`, `--previous`, the lamp rows of `--calibration`, `lamp_views.py`, `look_pages.py --previous`;
  - the test command with `test_lamp_views.py`;
  - the GPU Photo row: lamps glow.
- [ ] **Step 5: `docs/phase2-log.md` "Plan 4":** the spikes, the replay, the runs, the verdict table, the fix round, rulings made during execution, and "For Suhayb's judgement". No `rent-A9` lamp counts.
- [ ] **Step 6: The Plan 3 backlog:** mark the lamp finding and CW1 done, or moved with Suhayb's answers. Add any new backlog items.
- [ ] **Step 7: Commit** one commit per group of documents, each citing AC-11-4, AC-31-5, TH-50 and TH-51 as they apply.

### Task 20: Final checks, whole-branch review, merge

**Model:** haiku for Steps 1–3 (runs); opus for Step 4 (the review).

- [ ] **Step 1: Test suites.**
  - `$SUITE`: all pass. Then run the three `$FLAKY` tests alone once (`-k "sky_layer_marks or sky_colour_image_matches_the_rendered_sky or the_sphere_is_not_seen"`) and record the result.
  - `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew build windowsTest validateTestPackages`: BUILD SUCCESSFUL.
- [ ] **Step 2: Windows checks.** Exit 0 on each:
  - `render-core/tools/install_windows.sh` with the final tunables;
  - `m3_check.py` (TH-04, AC-07-1);
  - `m3_check.py --golden` (AC-40-1, AC-40-2, `load_s`, speckles, grain);
  - `windows_test.sh --select GpuPhotoWinTest` (an AC-31-2 re-tone within `checks.retoneMax_s`);
  - `win_e2e.py`;
  - `m2_check.py --no-export` (the renderer's notes on the golden packages).
- [ ] **Step 3: Final summary.** `compare.py --summary <final run> --previous <PREV>`: `failed` empty, or each failure recorded as accepted by Suhayb.
- [ ] **Step 4: Whole-branch review** by a fresh opus subagent. It reads `git diff main...phase2-plan4-lamps-white` against:
  - spec §3 (goals and every anti-goal), §5 and §8;
  - the Global Constraints;
  - the Review Focus.

  Fix each finding in its own commit, or record it.
- [ ] **Step 5: Merge** (coordinator). Ask: "Plan 4 is done: <one-line state: MT10 and CW1 verdicts, failed marks>. Merge `phase2-plan4-lamps-white` into main?" Options: **Merge now** / **Not yet** (say what).
  - On **Merge now**, in the main checkout: `git merge --no-ff phase2-plan4-lamps-white`.
  - Reinstall the renderer from main with `render-core/tools/install_windows.sh` (ask Suhayb to close SH3D if it refuses).
  - Tell Suhayb: nothing to install on his side, the plugin is unchanged, and the next SH3D start uses renderer 0.5.0.
  - Then do the teardown in "Before you start".

---

## Amendments during execution (coordinator, 24 Nov 2026)

Binding on every later task; the reasons are in spec §12 and `docs/decisions.md`.
- **Lamps (Suhayb's picks, spec §12 items 1–2):** every `lights.point[]` sphere light stays as 0.4.0 renders it. Covers and
  bulbs glow for the camera only and light nothing: Task 7 implements `keep-archglow` (Suhayb's final pick; the glass
  drawn as today, the exit glass emitting for the camera only, shared by where rays leave, as in run
  `plan4-glow2-20261124-160734`), and a camera-only bulb that bounced rays pass through, with the sphere light kept. `lamps.keepSphereBelowGlass` loses its role. [TH-50] is still measured.
- **White point (Suhayb kept it):** `tone.skyBounceMoveMax` 0.010 caps W's move (Task 4).
- **Pre-flight rulings F1–F29** amend Tasks 1–20 as the findings table records (F1: the Duv band `tone.skyBounceDuvMax`;
  F5: `edgeColour` on `final.npz` radiance; F6: noise marks additive, no division; F7: after any change in Tasks 15/18,
  ExportConfigTest, reinstall, re-render the affected cases; F24 replaced: a mesh a bulb source sits on is its bulb).
