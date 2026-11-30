# Phase 2 · Plan 7 (P2-7): Lenses, and the Sky Behind Glowing Glass — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Status: approved by Suhayb on 29 Nov 2026** (execution: subagent-driven, on its own worktree branch, merged only on his OK). Written 29 Nov 2026 from the approved design (28 Nov 2026, commit `5be8b91`). Every file, function, test, test helper, config key, Java name and run folder it names was checked against `main` at `5be8b91` on 29 Nov 2026, or is created by the task that names it in its **Files**. The WSL suite on `main` that day: 1031 passed, 4 deselected (`$FLAKY`), 301 s. Execution method already chosen (Suhayb's standing preference): **subagent-driven development, on its own worktree branch `phase2-plan7-lenses`, merged into `main` only after Suhayb's explicit OK.** A fresh session runs it: everything it needs is here or in the files named. P2-7 is a **roadmap plan** (the first of Phase 2's budget: lenses → gate dry run → one fix plan → the gate).

**Goal:** Behind a lamp's glowing glass in front of a window the painted sky shows again, with the glass's hue and the glow on top (BL-001, the P1); and SH3D's Depth of field and Spherical lenses render as LuxCore's own `perspective` (thin lens) and `environment` cameras, the panorama saved with its 360° tags (AC-16-1, AC-16-2, AC-05-1).

**Architecture:**
- **Sky behind glowing glass:** when a day scene draws its sky picture and has stop-glass, the loader adds a second camera-only marker (`skymark2`, light group 2, seen only past a specular event), a shared object id on every object drawn with a stop-glass material (`STOP_GLASS_ID` 4243, read by OBJECT_ID_MASK: spike D3) and a light group for every glow (`GLOW_GROUP` 3). The job reads three more film outputs; `sky_layers` turns them into the stop-glass share's coverage, tint, sky radiance and glow, merged into the sky layers every measure already reads; `tone.display` paints the sky there as through a window and adds the glow back on top. `final.npz` gains an optional `sky_glow`.
- **Lenses:** a new module `lenses.py` maps `camera.lens` to LuxCore's camera properties (`apply_camera`), the pixel angle and the blur at infinity; `sky_colour.camera_rays` gains the environment camera's mapping; the sky layers' rim settings grow by the blur; a panorama's final image is denoised with its edges wrapped (`Film.AddFilm` into a padded stand-alone film). Fisheye keeps rendering as Default.
- **Plugin:** the dialog's "not rendered yet" line for Fisheye only, plugin 0.4.0 needing renderer 0.8.0, and **Save…** writing the GPano XMP into a Spherical render's PNG and JPEG; an offline viewer page in the repo.
- **Tools:** three comparison cases (`example7-pendant-day`, `example7-dof`, `example7-panorama`), a `skyBehindGlow:<case>` mark in `compare.py`, a Plan 7 verdict page in `look_pages.py`, and `render-core/tools/lens_check.py` for the GPU-exact checks.
- **Versions:** renderer 0.8.0, plugin 0.4.0, `MIN_RENDERER` "0.8.0"; protocol v1 changes one note's text; the exporter and the schema do not change.

**Tech Stack:** Python 3.13, pyluxcore 2.10.1, NumPy and Pillow, pytest (`render-core`, `plugin/tools`), Python standard library `unittest` (`docs/tools`); Java 11 toolchain, `--release 8`, JUnit 5 (`plugin/src/test`, `plugin/src/windowsTest`); one self-contained HTML page with inline WebGL. Windows runs through `plugin/tools/windows_test.sh`, `plugin/tools/compare.py` and the installed renderer, as `CLAUDE.md`'s Commands table says.

**Spec:** `docs/superpowers/specs/2026-11-28-phase2-plan7-lenses-design.md` (approved 28 Nov 2026, commit `5be8b91`). Binding: its §1 success, §3 goals, non-goals and anti-goals, §5 constraints, §6 design, §7 criteria, §8 records. Evidence: `docs/audit/2026-11-28-luxcore-lens-tools.md` and `docs/audit/lenses/` (`stopglass_probe.py`, `environment-camera/`). Binding where the spec is silent: `CLAUDE.md` (hard rules, requirement IDs, Commands, **Workflow**), `docs/scene-contract.md` §6–§8 and §13, `docs/look-rules.md`, the Plan 6 design and plan (`2026-11-26-phase2-plan6-lamps-lit*.md`) for stop-glass and for how runs and verdicts are done.

## Before you start (coordinator, once)

**Worktree** (memory `sh3d-worktree-setup`). Check that the main checkout still has `vendor/`, `.venv/`, `golden/scenes/`, `golden/local-scenes.json` and `plugin/tools/gltf-validator/node_modules/` (`ls -d` each), then:

```bash
cd /home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu
W=.claude/worktrees/phase2-plan7-lenses
git worktree add -b phase2-plan7-lenses $W main
ln -s /home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu/vendor $W/vendor
ln -s /home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu/.venv $W/.venv
ln -s /home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu/golden/scenes $W/golden/scenes
ln -s /home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu/golden/local-scenes.json $W/golden/local-scenes.json
ln -s /home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu/plugin/tools/gltf-validator/node_modules $W/plugin/tools/gltf-validator/node_modules
cd $W
uv venv --python 3.13 render-core/.venv && uv pip install --python render-core/.venv/bin/python -e 'render-core[test]'
FLAKY='not (sky_layer_marks and gpu) and not sky_colour_image_matches_the_rendered_sky and not the_sphere_is_not_seen'
render-core/.venv/bin/pytest -q render-core/tests plugin/tools/test_compare.py plugin/tools/test_look_pages.py plugin/tools/test_lamp_views.py -k "$FLAKY" > <scratch>/baseline.txt 2>&1; tail -3 <scratch>/baseline.txt   # 1031 passed
```

Then EnterWorktree by path. Never symlink `render-core/.venv` (main's is an editable install of main's code).

**Commands used below**
- `$SUITE` (pytest's rootdir is `render-core/`: flaky tests are left out with `-k`, never `--deselect`; memory `sh3d-pytest-node-ids`): `render-core/.venv/bin/pytest -q render-core/tests plugin/tools/test_compare.py plugin/tools/test_look_pages.py plugin/tools/test_lamp_views.py -k "$FLAKY"`.
- `$EXPORTCONFIG` (after any edit of `config/tunables.json`): `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew test --tests '*ExportConfigTest*'`.
- `$GRADLE`: `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew build` (unit, integration and package tests; BUILD SUCCESSFUL).
- `$PAGES`: `python3 docs/tools/check_pages.py` (→ `pages: ok`) and `python3 -m unittest discover -s docs/tools -p 'test_*.py'`.
- `$R`: the Windows renderer folder, `A=$(cmd.exe /c 'echo %LOCALAPPDATA%' 2>/dev/null); R="$(wslpath -u "${A%$'\r'}")/Sunroom/renderer"`; its Python `"$R/python/python.exe"`, scripts passed as `"$(wslpath -w <script>)"`.

**Paths**
- `<scratch>`: the coordinator's session scratchpad; reports and long outputs go there.
- `PREV`, Plan 6's comparison run (renderer 0.7.0, 15 cases): `C:\Users\Suhayb\AppData\Local\Sunroom\compare\20261127-041543`, WSL `/mnt/c/Users/Suhayb/AppData/Local/Sunroom/compare/20261127-041543`. `PREV_CALIB`: `...\compare\20261127-035856-calibration`. Read only.
- `PENDANT`: `PREV\plan6-sky-behind-glass\` (`gpu\` glow on and `gpu-noglow\`, each `scene.sh3d_render.json`, `scene.glb`, `final.npz`, `final.png`, `measure.npz`): the kitchen pendant view of the Plan 6 log. `BEFORE_FRAME`: `PREV\plan6-frames\sky-behind-glass.png`. Read only.
- `SPIKE` (Task 1), `RUN` and `CALIB_RUN` (Task 12): this plan's run folders under `%LOCALAPPDATA%\Sunroom\compare\`.

**Records at the start** (Workflow, item status): on the branch, with `write_page_data` (`docs/tools/check_pages.py`), BL-001, BL-003, BL-004, BL-008 and BL-009 go from `planned` to `in plan`; `$PAGES`; commit — `Backlog: P2-7's items are in plan`.

**Teardown, after the merge only (Task 17):** `rm` the five symlinks by their literal absolute paths (never through a variable), then `git worktree remove .claude/worktrees/phase2-plan7-lenses`, then `git branch -d phase2-plan7-lenses`.

## How the coordinator runs this plan

- **Dispatch:** each task to a fresh subagent with the task's text, the Global Constraints, the Review Focus and the Choices table; then a fresh reviewer (a cheaper model may review, except for opus tasks). Use the model on the task's **Model:** line, the cheapest that keeps accuracy (memory `coordinator-context-and-model-economy`). Every subagent reports in a file of at most 40 lines in `<scratch>` and returns its path. Keep yourself and every subagent under about 70 % of context: hand work over as files, send long output to files, read tails.
- **Order:** 1, then 2 → 3 (BL-001 first: the P1), then 4 → 5 → 6 → 7 (all edit `engine.py` or `sky_layers.py`), then 8 → 9 (plugin) → 10 → 11 (tools), then 12 → 13 → 14 → 15 → 16 → 17. Tasks 3, 4, 6 and 11 edit `config/tunables.json`; most tasks append to `docs/decisions.md`.
- **Spike decisions:** Task 1 ends with decisions D1–D7. When one takes a fallback, the coordinator edits the affected task's **Interfaces** in this file and commits it (`Plan 7: Task <n> takes <fallback> (spike D<k>)`) before dispatching that task.
- **Windows is one job at a time** (SH3D's `javaw.exe` or the GPU): Task 1's GPU runs, Task 10 Step 5, Task 12, any re-render. If `install_windows.sh` refuses because a renderer runs, ask Suhayb one question: "Please close Sweet Home 3D (every window) so I can install the renderer. Done?" Options: **Done** / **Not now**.
- **Suhayb types nothing in this plan except his answers and the plugin install** (Task 14 Step 2: his step, memory `windows-commands-for-suhayb`), given in CMD and in PowerShell. Pages open from **Win+R** with the complete path; as alternatives give PowerShell `Start-Process "<path>"` and CMD `start "" "<path>"`. Every clickable check is automated (memory `checklists-automate-and-ask`).
- **Verdicts** are coordinator steps (Task 14), never subagent work: AskUserQuestion, up to four per call, multiple choice. Each question stands on its own: what is judged and why, what to look at, one line each on pass and fail, the page's complete Windows path with its anchor, and what to compare it with. Every verdict has a whole frame beside its crops (memory `verdict-pages-need-whole-frames`). A free-text answer that is a question or a finding gets an answer (compare the GPU before column if he suspects a regression), then the same verdict is asked again; never record an option he did not pick.
- **Commits:** one concern each, requirement IDs in the message, ending with the committing model's Co-Authored-By line (opus: `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`; a sonnet or haiku subagent names its own model). A non-obvious choice gets a `docs/decisions.md` row (date, decision, why, alternatives) in the commit that makes it.
- **Stops** go to the coordinator, who brings each to Suhayb as one multiple-choice question after all independent work is done (memory `keep-working-while-away`): Task 1 Step 8 (D1, D2, D5, D6, D7), Task 13 Steps 1–4, Task 14 Steps 4–5, Task 17 Step 2.

## Global Constraints

- Renderer **0.8.0** (`render-core/sunroom_render/__init__.py` `__version__` and `render-core/pyproject.toml` `version`; `test_protocol` checks they agree). Plugin **0.4.0** (`plugin/build.gradle.kts` `version`, so `Sunroom-0.4.0.sh3p`); `GpuPhotoController.MIN_RENDERER` **"0.8.0"** (spec §6.5: an older renderer would draw Depth of field and Spherical as Default while the dialog no longer says so).
- Protocol v1 stays additive: no message or field changes; one note's text changes (`fisheye lens rendered as pinhole`, spec §6.4). The exporter (`plugin/src/main/java/sh3dgpu/exporter`) and `schema/` are not touched: the exporter already writes the lens, the image shape and `camera.dof`.
- LuxCore 2.10.1 (`pyluxcore`), Python 3.13, no new dependency (renderer, plugin or page). Plugin bytecode Java 8.
- New values in `config/tunables.json` only, read through `CONFIG.tunables`, never typed into code or tests (spec §3 anti-goal): `checks.skyBehindGlowMaskMax` **0.05** ([TH-55]), `checks.skyBehindGlowDarkerCodes` **3** and `checks.skyBehindGlowDarkerShareMax` **0.01** ([TH-56]), `checks.dofBlurErrorMax_px` **0.5** ([TH-57]), `render.panoramaDenoisePad_px` (spike D6). The three bars are proposed in `docs/requirements/review.md` (Task 15) and stay in `checks` until the workbook carries them. Every other tunable keeps its value. A test may keep a sampling-noise tolerance of its own, as the existing tests do; every bar of spec §7 is read from `checks`. `config/tunables.json` holds only numbers in nested objects (`generateExportConfig` refuses anything else; `ExportConfigTest` checks every leaf).
- Unchanged (spec §3 anti-goals): a scene with no stop-glass, or with no sky picture by day, builds exactly as 0.7.0's (no `skymark2`, no `STOP_GLASS_ID`, no `emission.id`, the same film outputs); the Default lens renders exactly as 0.7.0's; mirrors keep the raw physical sky; Plan 6's glow at plan, its twilight fade and the stop-glass's light to the room ([TH-50], `checks.lampLightChangeMax`); a 0.7.0 `final.npz` re-tones byte for byte as before. Fisheye renders as Default at the square image (TH-25) with its dialog line and note.
- Spherical renders on the GPU (spec §6.1: a CPU-only lens is not acceptable). The CPU's one-row offset of the environment camera is accepted and recorded (spec §6.3).
- Requirement IDs in test names and commits: BL-001 (with AC-11-4, AC-12-3), AC-16-1, AC-16-2, AC-05-1, BL-008, BL-009, TH-55, TH-56, TH-57, UC-41 (tools and cases). Python tests `test_<ID>_...`, Java `<ID>_...` with `@Tag("<ID>")`.
- Never edit `vendor/` (search it with `grep -a`, memory `sh3d-sources-need-grep-a`). `PREV`, `PREV_CALIB`, `PENDANT` and `SPIKE` are read only. Suhayb's homes and every render stay out of git.

## Review Focus

1. **A kept scene reused across a lens change** (Spherical → Default → Depth of field → Default, the cache's fingerprint ignores the camera): each job renders as a fresh build of its own lens would, with no lens radius, environment projection or sky layers of the previous job left behind → Task 4 (camera), Task 5 (sky layers).
2. **The sun straight behind a panorama's camera**, on the seam: its disc is left out of the sky at both image edges, with the margin at 360°/W per pixel → Task 5.
3. **An unlit material and glowing glass before a window in one view:** the unlit MATERIAL_ID_MASK and the stop-glass OBJECT_ID_MASK (spike D3: PATHOCL takes one mask of each kind) are read as their own outputs, so the unlit layers never take the lamp's share and the sky never takes the panel's → Task 3.
4. **A Depth of field camera whose `dof.lensRadius_m` is 0** (the schema allows it): it renders as the pinhole, its rim settings do not grow, nothing divides by zero → Task 4.
5. **Save… of a panorama after Brightness moved, or after the home's lens was changed in SH3D:** the tags follow the image's own job, not the home's current lens → Task 9.

## Choices the spec left to the builder (§10), made here

| Choice | Made | Why |
| --- | --- | --- |
| Numbers | `skymark2` in light group `SKY_MARKER2_GROUP` 2; every glow's `emission.id` `GLOW_GROUP` 3; `materials.STOP_GLASS_ID` 4243 as an **object** id (`scene.objects.<name>.id`, spike D3) | Next to group 1 and id 4242; the CPU probe used them |
| What the second marker reads | `skymark2` is also seen by camera rays that never bounced (CPU probe re-run 29 Nov: open sky m2 = 1, m1 = 1), so the stop-glass part is max(m2 − m1, 0), read only where the stop-glass mask is above 0 | The spec's "past stop-glass a camera ray sees it" holds, but so does every direct sky pixel |
| The second marker's floor | `sky_layers.SETTLE_FLOOR` (0.05), as for windows | The probe's floor leak (max 0.082) is outside the stop-glass share and is discarded anyway |
| Mixed edge pixels | The window mark and the stop-glass mark are settled apart (`coverage_and_transmission` on each); the coverages add, clipped to 1, the tint is their coverage-weighted mean | A lamp's kt × T and the window's T would be averaged together in one 15 × 15 box |
| The sky's radiance behind glass | S = max(RGB − G, 0) where the stop-glass coverage is above 0, G the glow group (spike D4: IST − (G − E) was 1.19 of the glow-off EMISSION, outside 10 %; spec §6.1 step 3) | G holds the glass's own glow and the inner glows; what is left is the light from behind the glass; only part-covered rim pixels differ from the IST route |
| The composite | G is taken out of the radiance where the stop-glass coverage is above 0 and added back after the sky is painted, toned by the same curve and added in display-linear light, clipped at 1: c = 255 · srgb(min(1, lin(c / 255) + lin(curve(scale · M · G)))), M the white balance | Never darker than the painted sky alone (spec §6.1 step 4), the glow still shows, and at G = 0 the pixel is 0.7.0's |
| §7's bars | [TH-55] `checks.skyBehindGlowMaskMax` 0.05 (mean \|sky_mask on − off\|); [TH-56] at most `checks.skyBehindGlowDarkerShareMax` 0.01 of the pixels darker than glow-off by more than `checks.skyBehindGlowDarkerCodes` 3 codes in any channel; [TH-57] `checks.dofBlurErrorMax_px` 0.5 | At s = 1 the painted sky is noise-free, so 3 codes covers the dither and the denoised rims; the CPU audit's worst DoF error was 0.3 px |
| "Where the shade differs" | Pixels where the two renders' `measure.npz` EMISSION luminance differs by more than half the larger (`compare.GLOW_DIFFERS` 0.5), whatever the fix does | Independent of the layers being checked |
| `example7-dof`'s view | The Example7 observer camera with the Depth of field lens, if `docs/audit/lenses/dof_view.py` finds at least 1 % of its pixels nearer than 1 m and 10 % beyond 5 m; else a living-room view it finds | Spec §6.6 |
| Case order | After `alps-hotel-lamps-night`: `example7-pendant-day`, `example7-dof`, `example7-panorama` | The lamp cases stay together; the old cases keep their order and cache names |
| "The pendant case joins the day cases" | A day case by its sun (every per-case day mark), not added to `compare.DAY_CASES` (the grain's day list behind `nightGrainOverDay`), as `example7-lamps-day` is not | Keeps the night-over-day grain mark Plan 6's |
| The viewer page | `docs/tools/panorama.html`: self-contained, a file input, inline WebGL (drag to look, wheel to zoom), shows the GPano tags it finds in the file | Opens like the roadmap pages, offline (spec §6.3) |
| The GPano writer | `ImageSaver`: JPEG APP1 (`http://ns.adobe.com/xap/1.0/` + NUL) right after the JFIF APP0; PNG `iTXt` `XML:com.adobe.xmp`, uncompressed | What 360° viewers read |
| The wrapped denoise | The padded (W + 2p) × H film is the film of a one-sample PATHCPU session of a stub scene with a light in each of the job's radiance groups, `Clear()`ed, then filled by three `Film.AddFilm(film, srcX, srcY, w, h, dstX, dstY)` calls, the LINEAR pipeline run on it, cropped; p = 16 (spike D6, Suhayb 29 Nov: a stand-alone `pyluxcore.Film` keeps only 1 of 3 groups, `film.radiancegorup.count` being a stats name) | LuxCore's OIDN runs inside the film's pipeline, which cannot wrap; the stub film carries every group exactly; seam ratio 0.60 at p 16 on the GPU against OIDN's own 3.80 |
| Lens code | `render-core/sunroom_render/lenses.py` (names, the rendered lens, camera properties, pixel angle, blur at infinity, notes) | The loader, the sky code and the engine all ask which lens is drawn |
| The note | `fisheye lens rendered as pinhole`, for Fisheye only (spec §6.4 text; `docs/protocol-v1.md` updated) | The "(Phase 1)" suffix is stale |
| Dialog wording | The existing line, unchanged, shown for Fisheye only; `lensName.NORMAL` and `.SPHERICAL` leave `package.properties` | BL-009 |

---

### Task 1: The GPU spike (spec §6.1 "The GPU first", §6.3)

**Model:** sonnet for the script and the runs, an opus reviewer; Step 8's decisions are the coordinator's, by the rules given there.

**Files:**
- Create: `docs/audit/lenses/gpu-spike/spike.py` (subcommands `probe`, `pendant`, `environment`, `dof`, `denoise`, `cost`; options `--device gpu|cpu`, `--out FOLDER`; each writes `<out>/<sub>.json` and its arrays as `<sub>.npz`), `docs/audit/lenses/gpu-spike/report.md` (at most 120 lines: per item the GPU and CPU figures and the decision)
- Modify: `docs/decisions.md` (one row: D1–D7)

**Interfaces:**
- Consumes: the installed renderer (main's 0.7.0) and its Python, used as a library: `sunroom_render.scene_loader.build_scene`, with `materials.stop_glass_props`, `materials.camera_glow_props` and `scene_loader._add_sky_texture` wrapped by the script (monkeypatched, never edited) to add `.id` 4243, `.emission.id` 3 and `skymark2`; `PENDANT`.
- Produces: `SPIKE` (`%LOCALAPPDATA%\Sunroom\compare\plan7-spike-<yyyyMMdd-HHmmss>\`), the report, and **D1–D7**, which Tasks 2–6 name.

GPU runs: `"$R/python/python.exe" "$(wslpath -w docs/audit/lenses/gpu-spike/spike.py)" <sub> --device gpu --out "<SPIKE>"`, PATHOCL with the engine's GPU settings (`devices.cuda_selection`, OptiX as `RenderJob._settings` sets it, Sobol, bucket size 1). CPU figures: the same with `render-core/.venv/bin/python` and `--device cpu --out <scratch>/spike-cpu`.

- [ ] **Step 1: `probe`.** `stopglass_probe.py`'s scene (stop-glass kt 0.6 before open sky, a mirror, a floor) plus a glowing stop-glass band with a glass bulb inside it before the sky (camera-only glows; the bulb with specular visibility, as `_add_lamps` draws an inner glow) and an unlit panel (id 4242). `skymark2`: `constantinfinite`, colour 1e-4, group 2, `importance` 0, specular visibility only. Outputs: RGB, EMISSION, INDIRECT_SPECULAR_TRANSMIT, ALPHA, RADIANCE_GROUP 1, 2 and 3, MATERIAL_ID_MASK 4242 then 4243 (and a second render with 4243 alone). Per region (stop-glass, band, bulb seen through the band, open sky, mirror, floor, panel): m1, m2, m2 − m1, each mask at index 0 and 1, IST, G, E, ALPHA. Expected (CPU, 29 Nov): stop-glass m1 0, m2 0.6; open sky m1 = m2 = 1; mirror m2 0.9 and stop-glass mask 0; floor m2 0.020 (max 0.082) and mask 0; the band's G equals its E; the bulb's G − E is its light in IST.
- [ ] **Step 2: `pendant`.** `PENDANT\gpu\scene.sh3d_render.json` built with the wrappers, 1024 × 768 at Standard's halts. Its pixel set: where `PENDANT\gpu\final.png` and `PENDANT\gpu-noglow\final.png` differ and the glow-off `sky_mask` is at least 0.5 (Plan 6 counted 3,694 of 7,431; print this count). There: the median of (m2 − m1) over the glow-off render's mark (`sky_mask` × `sky_transmission`); the share with stop-glass mask ≥ 0.5; G over E on the shade's own glow; IST − (G − E) over the glow-off `measure.npz` EMISSION; VRAM peak and render s against `PENDANT\gpu\renderer.log`.
- [ ] **Step 3: `environment`.** A sphere of radius 50 m round the camera, black below its equator, white above, lit by a white `constantinfinite`; environment camera at 360°, forward +Y, up +Z; 1024 × 512 and 64 × 32. Per column the sub-pixel row (top row 0, pixel centres at r + 0.5) where the image crosses half its white; the median. A red patch straight ahead and a green one 90° to the right show the centre column forward and x to the right. Every output `engine.film_outputs` makes with all flags on is finite and filled; INTEL_OIDN runs. Expected (audit §2, spec §5): the GPU's row 256.0 at 1024 × 512, the CPU's 255.0 (one row high).
- [ ] **Step 4: `dof`.** Audit `environment-camera/exp5.py`'s planar edges on the GPU: lens radius 0.01 and 0.1 m, focus 1 and 2.5 m, edges at 0.5 m, at f and at 5 m: the blur radius in px against r·|d − f|/f (CPU: 5.5, 2.1, 2.8 against 5.4, 1.8, 2.7); an edge in the focal plane as sharp as the pinhole's; the camera parsed again without a lens radius on the same scene: the edge sharp again.
- [ ] **Step 5: `denoise`.** An environment render of a noisy lamp-lit room, 1024 × 512, 16 samples, with two light groups: (a) the LINEAR pipeline (INTEL_OIDN, sharpness `render.denoiseSharpness`) on the session's film; (b) the wrap: a stand-alone `pyluxcore.Film((W + 2p) × H)` with `film.radiancegorup.count` (LuxCore's own spelling, present in the binary) set to the session film's `GetRadianceGroupCount()`, outputs RGB, ALBEDO and AVG_SHADING_NORMAL, the same LINEAR pipeline, `film.opencl.enable` false, filled by `AddFilm(film, W − p, 0, p, H, 0, 0)`, `AddFilm(film, 0, 0, W, H, p, 0)` and `AddFilm(film, 0, 0, p, H, W + p, 0)`, then `ExecuteImagePipeline(LINEAR)` and `GetOutputFloat(RGB_IMAGEPIPELINE, …, LINEAR)` cropped back; p in 16, 32, 64. First: the padded film's RGB equals the session's in the centre columns (every light group carried). The seam ratio: mean |column 0 − column W − 1| over the mean |column c − column c + 1| of the interior (luminance), for (a) and each p. Then whether `final.exr` can hold the crop: a W × H stand-alone film given the crop by `UpdateOutputFloat(RGB_IMAGEPIPELINE, crop, LINEAR)`, then `SaveOutput`, then `GetOutputFloat(…, LINEAR, False)`: still the crop, or not.
- [ ] **Step 6: `cost`.** The pendant scene at 4096 × 3072 and 1024 × 768, 8 samples, GPU: VRAM peak with and without groups 2 and 3 and their outputs.
- [ ] **Step 7: Write** `report.md` (figures, GPU and CPU) and commit the folder with the decisions row — `GPU spike for P2-7: the second sky marker, the stop-glass mask, the glow group and the environment camera on PATHOCL (BL-001, AC-16-1, AC-16-2)`.
- [ ] **Step 8: Decide** (coordinator):
  - **D1 coverage behind glass.** The GPU pendant median (m2 − m1) / glow-off mark within 0.9–1.1, and mirror and floor at stop-glass mask 0: Tasks 2–3 as written. Else, if q × (1 − ALPHA) is within 0.9–1.1 of the glow-off coverage: amend Task 3 (coverage from ALPHA; the tint from IST over the picture's own radiance along the ray). Else **stop**: "Stop BL-001 here and do the lenses (BL-001 stays open, P1)" / "Try the marker seen by every specular bounce (paints mirrors, reverses the look fixes' mirror rule)" / "Stop the plan". Option a (spec §4.2) is never taken without him.
  - **D2 glow group.** G = E within 2 % on the band's own glow, and the bulb's G − E within 5 % of its IST share: as written. Else **stop**: "Accept: an inner glow behind glowing glass before a window is painted over (BL-085 grows)" / "Stop BL-001 here" / "Stop the plan".
  - **D3 masks.** The stop-glass mask reads at index 1 after the unlit one and at index 0 alone, on the GPU: as written. Else amend Tasks 2–3 to object ids (`scene.objects.<name>.id`, OBJECT_ID_MASK).
  - **D4 IST.** Filled on PATHOCL and IST − (G − E) within 10 % of the glow-off EMISSION: S as in the Choices table. Else S = max(RGB − G, 0) where the stop-glass coverage is above 0 (only part-covered rim pixels differ); recorded.
  - **D5 environment camera.** Renders on PATHOCL, every output finite, OIDN runs: Tasks 4–6. The measured rows set `lens_check.HORIZON_ROW_OFFSET` (expected `{"gpu": 0, "cpu": -1}`; measured `{"gpu": 0, "cpu": 1}`, the brief had the sign wrong) and the contract's figure. A GPU row that is not a whole row from H/2: **stop**: "Record it and go on" / "Drop Spherical from P2-7 (BL-003 back to the backlog)". PATHOCL refuses the camera or an output is not finite: **stop**: "Drop Spherical from P2-7 (BL-003 back to the backlog)" / "Stop the plan".
  - **D6 wrap.** Every group carried and the smallest p with a seam ratio at most 1.0: `render.panoramaDenoisePad_px` = p (Task 6); `final.exr` by `UpdateOutputFloat` if it keeps the crop, else `final.exr` stays LuxCore's own (unwrapped) denoise while `final.npz` and `final.png`, what is shown and saved, are wrapped (recorded in the contract). No p reaches 1.0, or `AddFilm` drops a group: **stop**: "Accept OIDN's own seam and judge it in the panorama verdict" / "Leave panoramas undenoised" / "Stop and rethink".
  - **D7 cost.** Report the VRAM the two groups add. An out-of-memory at 4096 × 3072 on the RTX 3070 Ti: **stop**: "Add the groups only up to a size (backlog the rest)" / "Accept it" / "Stop and rethink".

**Taken 29 Nov (spike `720ce77`, `docs/audit/lenses/gpu-spike/report.md`):** D1 as written; D2 as written; D3 object ids (Tasks 2–3 amended); D4 S = max(RGB − G, 0) (Choices table and Task 3 amended); D5 Tasks 4–6, `HORIZON_ROW_OFFSET` `{"gpu": 0, "cpu": 1}` (Task 4 amended); D6 Suhayb chose the stub-scene wrap (29 Nov): the padded film from a one-sample stub session carrying every group, p 16, `final.exr` stays LuxCore's own (unwrapped) denoise while `final.npz` and `final.png` are wrapped (Choices table and Task 6 amended); D7 +46 MiB at 1024 × 768, +720 MiB at 4096 × 3072, no out-of-memory.

### Task 2: BL-001 in the loader — the second marker, the stop-glass id, the glow group

**Model:** sonnet.

**Files:**
- Modify: `render-core/sunroom_render/materials.py` (`STOP_GLASS_ID` beside `UNLIT_ID`), `render-core/sunroom_render/scene_loader.py` (constants, `_Lamps`, `_add_lamps`, new `_add_sky_behind_glass`, `build_scene`, `SceneStats`), `render-core/tests/fixturegen.py` (`make_package(lamp_at=...)`), `docs/decisions.md`
- Test: `render-core/tests/test_lamp_glow.py`, `render-core/tests/test_fixturegen.py`

**Interfaces:**
- Consumes: D1, D3.
- Produces: `materials.STOP_GLASS_ID = 4243`; `scene_loader.SKY_MARKER2_LIGHT = "skymark2"`, `SKY_MARKER2_GROUP = 2`, `GLOW_GROUP = 3`.
- Produces: `_Lamps` gains `stop_glass: tuple[str, ...]` (materials drawn as stop-glass: cover glass, glass bulb meshes, sphere bulbs `b<k>`) and `glows: tuple[str, ...]` (every glowing material, opaque bulb meshes included); `_add_sky_behind_glass(props, stop_glass, glows) -> None` sets `skymark2` as `skymark` is set (`SKY_MARKER_RADIANCE`, `importance` 0) but in `SKY_MARKER2_GROUP` with `visibility.indirect.specular.enable` true (diffuse and glossy false), `scene.objects.<name>.id` `STOP_GLASS_ID` on every object whose material is a stop-glass (spike D3: an object id, since PATHOCL takes only one MATERIAL_ID_MASK and the unlit one has it) and `.emission.id` `GLOW_GROUP` on each glow material. `build_scene` calls it only when `sky_picture` is not None and `stop_glass` is not empty. `SceneStats.sky_behind_glass: bool = False` (last field), True then.
- Produces: `fixturegen.make_package(..., lamp_at: tuple[float, float, float] | None = None)`: the light, its sources and its body moved by `lamp_at − LAMP`; None leaves the package as today.

- [ ] **Step 1: Write the failing tests.**
  - `test_fixturegen.py`: `test_BL_001_lamp_at_moves_the_light_and_its_body_together` — `lights.point[0].position` and every vertex of the body move by the same offset; `lamp_at=None` writes the same bytes as today.
  - `test_lamp_glow.py` gains two helpers: `day_lamp_package(tmp_path, body, **options)` = `make_package(..., sun=True, sky_texture=<a test map>, glass=False, lamp_body=body, lamp_at=(2.0, 1.0, 1.2), camera=None)` loaded (`lamp_package` forces `sun=False`): from the default `CAMERA` the globe is seen against the open window, below where `mirror=True` puts the mirror; the fixture of every BL-001 test below; and `ids_of(pkg, work, config) -> dict[str, str]`, the `.id` (materials, objects and lights) and `.emission.id` properties of the built scene, which `properties()` leaves out.
  - `test_BL_001_a_glowing_lamp_before_a_sky_picture_by_day_gets_the_second_marker` — `day_lamp_package(tmp_path, "glass")`: `properties(...)` hold `skymark2` with `type` `constantinfinite`, `color` `[SKY_MARKER_RADIANCE] * 3`, `importance` 0.0, the diffuse and glossy flags False and specular True; `ids_of(...)` gives `skymark2`'s `id` 2, the object drawn with the globe's `g<p>` object `id` 4243, and `g<p>`'s `emission.id` 3; `stats.sky_behind_glass` True. With `"bare"`: `b0`'s object has `id` 4243 and its material `emission.id` 3; with `"sits-on"` (opaque bulb mesh): `emission.id` 3 and its object not 4243.
  - `test_BL_001_without_a_sky_picture_by_day_or_without_stop_glass_the_scene_is_0_7_0s` — over the same lamp at night, by day under a physical sky, a sky picture by day with no lamp, and `with_glow(0)`: `properties(...)` and `ids_of(...)` equal those built with `scene_loader._add_sky_behind_glass` monkeypatched to do nothing, and `sky_behind_glass` is False.
  - `test_BL_001_the_second_marker_reads_the_sky_past_glowing_glass_only` — a CPU render of the first fixture with `mirror=True` (64 samples, raw outputs as `render_layers` reads them, plus RADIANCE_GROUP 2 and OBJECT_ID_MASK 4243): where the stop-glass mask is 1 and the `with_glow(0)` build's mark is at least 0.5, m2 − m1 is within 10 % of that mark; on open sky m2 − m1 is under `SETTLE_FLOOR`; on the mirror and the floor the stop-glass mask is 0.
- [ ] **Step 2: Run them; expect FAIL.** `render-core/.venv/bin/pytest -q render-core/tests/test_lamp_glow.py render-core/tests/test_fixturegen.py -k "BL_001"`
- [ ] **Step 3: Implement.** Docstrings of `_add_lamps`, `_add_sky_behind_glass` and `stop_glass_props` say what is added and when.
- [ ] **Step 4: Run the tests and `$SUITE`; expect PASS.** Every Plan 6 glow test passes unchanged (they are night packages: nothing is added).
- [ ] **Step 5: Record** a `docs/decisions.md` row (the numbers, when the marker is added, the cost of two light groups: D7's figures). Commit — `A second sky marker, the stop-glass id and the glow group, added only by day with a sky picture and glowing glass (BL-001, AC-12-3)`.

### Task 3: BL-001 in the layers and the composite

**Model:** opus. Layers, tone and the denoise rebase must agree; a wrong composite misleads the pendant verdict.

**Files:**
- Modify: `render-core/sunroom_render/sky_layers.py` (`behind_glass_film_outputs`, `stop_glass_mark`, `SkyLayers`, `read_sky_layers`), `render-core/sunroom_render/engine.py` (`film_outputs`, the two `LinearImage` builds, the rebase, the job's flag), `render-core/sunroom_render/linear_image.py` (`sky_glow`), `render-core/sunroom_render/tone.py` (`display`, module docstring), `config/tunables.json` (`checks.skyBehindGlowMaskMax` 0.05), `docs/decisions.md`
- Test: `render-core/tests/test_sky_layers.py`, `test_scene_loader.py`, `test_tone.py`, `test_linear_image.py`, `test_engine.py`, `test_white_point.py`; the two tests that unpack `read_sky_layers` into `LinearImage` by position (`render_with_sky_layers` in `test_scene_loader.py`, and `test_engine.py` near :846) pass `*layers[:4], sky_glow=layers.glow`

**Interfaces:**
- Consumes: Task 2's constants and `SceneStats.sky_behind_glass`; D1–D4.
- Produces: `sky_layers.behind_glass_film_outputs(first: int, folder: Path) -> dict[str, object]`: outputs `first` to `first + 2`: RADIANCE_GROUP `SKY_MARKER2_GROUP`, OBJECT_ID_MASK `STOP_GLASS_ID`, RADIANCE_GROUP `GLOW_GROUP` (spike D3, D4: no INDIRECT_SPECULAR_TRANSMIT, which also segfaults PATHCPU with the clamp on). `engine.film_outputs(folder, denoise, unlit, sky, behind_glass=False)` numbers them right after the sky's.
- Produces: `sky_layers.stop_glass_mark(seen: np.ndarray, seen2: np.ndarray, share: np.ndarray) -> np.ndarray`: (h, w, 3), max(seen2 − seen, 0) where `share` > 0, else 0.
- Produces: `sky_layers.SkyLayers(NamedTuple)`: `mask`, `colour`, `radiance`, `transmission`, `glow` (the last (h, w, 3) G where the stop-glass coverage is above 0, zeros elsewhere, or None without the behind-glass outputs). `read_sky_layers(film, view, emission=None, behind_glass=False) -> SkyLayers`: the stop-glass mask read as OBJECT_ID_MASK index 0 (D3; the unlit MATERIAL_ID_MASK is a separate kind); the window mark and the stop-glass mark settled apart and merged (Choices table); S as the Choices table says. Callers pass the five by name.
- Produces: `LinearImage.sky_glow: np.ndarray | None = None` (after `sky_paint_factor`), an optional entry of `final.npz` (None and absent in every file before 0.8.0). `tone.display`: where `sky_glow` is not None, G is white-balanced with the radiance, taken out of it before the sky's take-out, and added back after `_put_back_sky` by the Choices table's formula; `tone.record` is unchanged.
- Produces: the engine reads `stats.sky_behind_glass` as it reads `stats.unlit`, passes `sky_glow=` to both `LinearImage` builds, and passes the denoised and raw radiance minus G to `rebase_on_denoised`.

- [ ] **Step 1: Write the failing tests.**
  - `test_sky_layers.py`: `test_BL_001_the_stop_glass_mark_is_the_second_mark_past_the_first_in_the_share` — synthetic: open sky (1, 1, share 0) → 0; behind glass (0, 0.6, 1) → 0.6; mirror (0, 0.9, 0) → 0; floor (0, 0.08, 0) → 0; half glass, half open sky (0.5, 0.8, 0.5) → 0.3.
  - `test_BL_001_a_window_and_the_lamp_glass_before_it_are_settled_apart` — synthetic marks: a window of T 0.8 with a lamp disc of kt 0.6 before it (stop-glass mark 0.48): coverage 1 inside both, transmission 0.8 on the window and 0.48 on the disc; the window's pixels next to the disc keep 0.8 (no 15 × 15 average of the two).
  - `test_BL_001_the_behind_glass_outputs_follow_the_skys_and_are_numbered_once` — `engine.film_outputs` with every flag: numbers 0 … n − 1 once each, the three kinds and ids in order after the sky's; with `behind_glass=False`, exactly 0.7.0's outputs.
  - `test_scene_loader.py`: `test_BL_001_AC_12_3_the_sky_behind_glowing_glass_is_painted_as_behind_plain_glass` — Task 2's fixture (open window), CPU: over the globe's pixels where the `with_glow(0)` build's `sky_mask` is at least 0.5, the mean |`sky_mask` − the glow-off one| is at most `checks.skyBehindGlowMaskMax`; with `_add_sky_behind_glass` monkeypatched to do nothing it is above 0.9 (0.7.0's loss, shown); with window glass (`glass=True`, `glass_colour` (0.8, 0.9, 1.0)) and `lamp_glass_colour` (0.9, 0.8, 0.7), the tint of the painted sky there (`sky_colour` against the picture's own, in linear light) is kt × T = (0.72, 0.72, 0.70) over its largest channel, within 0.02 per channel; the mirror's and the floor's `sky_mask` are 0, as in the glow-off build.
  - `test_BL_001_an_unlit_panel_and_a_glowing_lamp_before_a_window_keep_their_own_masks` (Review Focus 3) — the same fixture with `unlit_panel=True`: `unlit_mask` is the panel's alone (equal to the build without the lamp within 0.01), `sky_mask` is 0 on the panel and above 0.5 on the globe.
  - `test_BL_001_an_inner_glow_behind_glowing_glass_before_a_window_is_kept` — `"bulb-in-band"` before the window by day: the mean toned luminance of the box where the bulb shows through the band, minus that of a band box beside it, is at least 0.9 × the same difference with `_add_sky_behind_glass` off.
  - `test_tone.py`: `test_BL_001_the_glow_is_added_over_the_painted_sky_and_never_darkens_it` — a synthetic image with sky layers and `sky_glow`: at coverage 1, every channel's code is at least the painted sky's alone (`sky_glow` zero) and above it where G > 0; at coverage 0.5 the background is toned from the radiance without G; where `sky_glow` is 0 everywhere the bytes equal those with `sky_glow` None; with `sky_paint_factor` 0.25 the painted sky behind the glass is dimmed in linear light as a window's is (spec §6.1 step 4).
  - `test_BL_001_a_0_7_0_final_npz_retones_as_before` — a `final.npz` written without `sky_glow` loads it as None, and `engine.retone` on its folder writes the `final.png` it wrote before this task; every existing composite test (`composite_expected`) passes unchanged.
  - `test_white_point.py`: `test_BL_001_the_measures_read_the_sky_behind_glowing_glass_as_sky` (spec §6.1 step 5) — on Task 2's fixture's layers, `white_point.light_mask` leaves the globe's sky pixels out and `tone.left_out` holds them, as for a window's.
  - `test_linear_image.py`: `test_BL_001_sky_glow_round_trips_and_an_older_file_has_none` — saved with a glow layer, loads it equal; saved with None, the archive has no `sky_glow` entry and loads None.
  - `test_engine.py`: `test_BL_001_a_job_with_a_lamp_before_a_window_records_the_glow_and_a_retone_reproduces_it` — Task 2's fixture as a tiny CPU job: `final.npz`'s `sky_glow` is above 0 on the globe; with `tone.display` wrapped (monkeypatch), every preview and the final image carry it; `engine.retone` at the job's exposure reproduces `final.png` byte for byte, as `test_AC_31_2_a_retone_at_the_same_exposure_reproduces_final_png` asserts.
- [ ] **Step 2: Run them; expect FAIL.** `render-core/.venv/bin/pytest -q render-core/tests -k "BL_001"`
- [ ] **Step 3: Implement**; add the check; update the docstrings of `sky_layers` (module), `read_sky_layers`, `linear_image` (module: the 0.8.0 entry), `tone` (module: the glow over the painted sky) and `engine.film_outputs`.
- [ ] **Step 4: Run the tests, `$SUITE` and `$EXPORTCONFIG`; expect PASS.** Every existing sky-layer, mirror (`test_AC_12_3_a_mirror_shows_the_physical_sky`) and Plan 6 glow test passes unchanged.
- [ ] **Step 5: Record** a `docs/decisions.md` row (the Choices table's mark, merge, S and composite rows). Commit — `Behind glowing glass the windows' painted sky shows with the glass's hue and the glow on top; final.npz keeps the glow for re-tones (BL-001, AC-11-4, AC-12-3, TH-55)`.

### Task 4: The lenses — LuxCore's perspective thin lens and environment camera

**Model:** sonnet.

**Files:**
- Create: `render-core/sunroom_render/lenses.py`, `render-core/tests/test_lenses.py`, `render-core/tools/lens_check.py`
- Modify: `render-core/sunroom_render/scene_loader.py` (`apply_camera` uses `lenses.camera_props`), `render-core/sunroom_render/engine.py` (`_phase1_limits` replaced by `lenses.lens_notes`), `render-core/tests/fixturegen.py` (`make_package(lens=..., lens_radius_m=..., focus_distance_m=...)`), `config/tunables.json` (`checks.dofBlurErrorMax_px` 0.5), `docs/decisions.md`
- Test: `render-core/tests/test_lenses.py`, `test_scene_loader.py`, `test_engine.py` (the lens note tests at :1525 and :1622)

**Interfaces:**
- Consumes: D5 (the rows).
- Produces in `lenses.py`: `PINHOLE, NORMAL, FISHEYE, SPHERICAL` = `"pinhole"`, `"normal"`, `"fisheye"`, `"spherical"` (the contract's names); `FISHEYE_NOTE = "fisheye lens rendered as pinhole"`; `rendered_lens(camera: dict) -> str` (Fisheye → pinhole, the others as they are); `camera_props(camera: dict, image: dict) -> dict[str, object]` (pinhole and Fisheye: today's perspective properties, `lensradius` 0.0; normal: the same plus `lensradius` = `dof.lensRadius_m`, `focaldistance` = `dof.focusDistance_m`, `autofocus.enable` False, no bokeh key; spherical: `type` `environment`, `environment.degrees` 360.0, `lookat.orig`, `lookat.target` = position + forward, `up`, and no field of view, screen window or lens key); `pixel_angle_rad(camera: dict, image: dict) -> float` (radians(hfov) / width; 2π / width for spherical); `blur_at_infinity_px(camera: dict, image: dict) -> int` (ceil(lensRadius_m / focusDistance_m / pixel angle) for normal, 0 otherwise and at lens radius 0); `lens_notes(render: dict) -> list[str]` (`[FISHEYE_NOTE]` for Fisheye, else empty).
- Produces: `fixturegen.make_package(..., lens="pinhole", lens_radius_m=0.01, focus_distance_m=2.5)`: `camera.lens`, and `camera.dof` for `"normal"` only (the schema's rule).
- Produces: `render-core/tools/lens_check.py [--device cpu|gpu] [--width W]` (WSL with `render-core/.venv`; Windows with `$R`'s Python, importing the installed `sunroom_render`): one JSON line `{"device", "renderer", "checks": {"shape": …, "horizon": {"row", "expected", "pass"}}}`, exit 1 on a failed check; `horizon_row(device: str, width: int) -> float` (Task 1 Step 3's scene through `scene_loader.apply_camera`); `expected_row(device: str, width: int) -> float` = width / 4 + `HORIZON_ROW_OFFSET[device]` (D5: `{"gpu": 0, "cpu": 1}`, top-first rows; the CPU's horizon is one row lower, its rays one row too high, as audit §2 says). Task 5 adds `skyColour`.

- [ ] **Step 1: Write the failing tests.**
  - `test_lenses.py`: `test_AC_16_1_the_normal_lens_is_the_perspective_camera_with_the_packages_thin_lens` — the five keys above, the field of view and screen window equal to the pinhole's.
  - `test_AC_16_1_every_other_lens_sets_the_lens_radius_to_0` — pinhole and Fisheye: `lensradius` 0.0, otherwise equal.
  - `test_AC_16_2_the_spherical_lens_is_lux_cores_environment_camera_at_360_degrees` — the keys above, none of `fieldofview`, `screenwindow`, `lensradius`, `focaldistance`.
  - `test_AC_05_1_the_fisheye_renders_as_the_default_lens_with_its_note` — `rendered_lens` pinhole, `camera_props` equal to the pinhole's, `lens_notes` `[FISHEYE_NOTE]`; normal, spherical and pinhole note nothing.
  - `test_AC_16_1_the_blur_at_infinity_is_the_lens_radius_over_the_focus_in_pixels` — r 0.01, f 2.5, 63° at 1024 px → 4; pinhole and spherical 0; r 0 → 0 with no warning (`np.errstate(all="raise")`), and its `camera_props` has `lensradius` 0.0 (Review Focus 4).
  - `test_AC_16_2_the_horizon_lies_where_lens_check_expects_on_the_cpu` — `lens_check.horizon_row("cpu", 64)` equals `expected_row("cpu", 64)` within 0.1.
  - `test_scene_loader.py`: `test_AC_16_1_TH_57_a_planar_edge_blurs_by_the_thin_lens_and_the_focal_plane_stays_sharp` — CPU edge profiles (audit `exp5.py`'s method) through `apply_camera` with lens radius 0.1 m and focus 2 m: edges at 1 m and 3 m blur by r·|d − f|/f in px within `checks.dofBlurErrorMax_px`; an edge at f within that of the pinhole's own width.
  - `test_AC_16_1_AC_16_2_a_lens_change_on_a_kept_scene_leaves_nothing_behind` (Review Focus 1) — one built scene, `apply_camera` in turn with normal, pinhole, spherical, pinhole: the second and fourth edge profiles equal a fresh pinhole build's within `checks.dofBlurErrorMax_px`, and the spherical film is the environment camera's (the horizon row of `lens_check`'s scene).
  - `test_engine.py`: `test_lens_other_than_pinhole_is_noted` becomes `test_AC_05_1_only_the_fisheye_is_noted` (Fisheye → `[FISHEYE_NOTE]`; normal and spherical → `[]`); `test_the_phase_1_notes_together` expects `FISHEYE_NOTE`; `test_AC_16_2_a_spherical_job_writes_exactly_its_packages_size` — a 64 × 32 spherical package renders `done` with a 64 × 32 `final.png` and `preview.png` and no note.
- [ ] **Step 2: Run them; expect FAIL.** `render-core/.venv/bin/pytest -q render-core/tests/test_lenses.py render-core/tests/test_scene_loader.py render-core/tests/test_engine.py -k "AC_16 or AC_05_1 or phase_1_notes"`
- [ ] **Step 3: Implement**; `apply_camera`'s docstring says a kept scene takes each job's lens whole.
- [ ] **Step 4: Run the tests, `$SUITE` and `$EXPORTCONFIG`; expect PASS** (`test_framing_follows_the_horizontal_fov`, `test_edges_land_on_the_pinhole_projection` and `test_apply_camera_moves_the_view` unchanged).
- [ ] **Step 5: Record** a `docs/decisions.md` row (LuxCore's cameras as they are; the lens radius set on every job; the note's text). Commit — `Depth of field and Spherical render as LuxCore's thin-lens perspective and environment cameras; Fisheye stays Default (AC-16-1, AC-16-2, AC-05-1, TH-57)`.

### Task 5: The sky for the lenses (BL-008) and the blurred rims

**Model:** sonnet.

**Files:**
- Modify: `render-core/sunroom_render/sky_colour.py` (`camera_rays`' lens branch, `MAPPED_LENSES`, module docstring), `render-core/sunroom_render/sky_layers.py` (`sky_view`, `SkyView.rim_px`, `coverage_and_transmission`, `rebase_on_denoised`), `render-core/sunroom_render/engine.py` (the sky guard and note, the rebase radius), `render-core/tools/lens_check.py` (`skyColour`), `docs/decisions.md`
- Test: `render-core/tests/test_sky_colour.py`, `test_sky_layers.py`, `test_scene_loader.py`, `test_engine.py`, `test_lenses.py`

**Interfaces:**
- Consumes: `lenses.rendered_lens`, `pixel_angle_rad`, `blur_at_infinity_px` (Task 4); `SkyLayers` (Task 3).
- Produces: `sky_colour.MAPPED_LENSES = ("pinhole", "normal", "spherical")`; `camera_rays(camera, width, height)` (signature unchanged) maps spherical as audit §2 does (lon = 360°·((c + 0.5)/W − 0.5), lat = 90° − 180°·(r + 0.5)/H, dir = cos lat sin lon · right + sin lat · up + cos lat cos lon · forward, right = forward × up, up made square), the GPU's rows (D5); a lens not in `MAPPED_LENSES` raises `ValueError` naming it.
- Produces: `SkyView.rim_px: int` (`lenses.blur_at_infinity_px`); `sky_view` uses `lenses.pixel_angle_rad` for the sun margin and grows it by `rim_px`; `coverage_and_transmission(seen, rim_px=0)` (the settled pixels need no unmarked pixel within 4 + `rim_px`); `rebase_on_denoised(mask, sky_radiance, denoised, raw, radius=REBASE_RADIUS_PX)`, the engine passing `REBASE_RADIUS_PX + view.rim_px`. At `rim_px` 0 everything is as today.
- Produces: `engine.SKY_LENS_NOTE = "sky: the {lens} lens has no sky layers; the windows show the rendered sky"`: a day scene with a sky picture whose rendered lens is not in `MAPPED_LENSES` gets no sky view, no sky outputs and this note.
- Produces: `lens_check` gains `sky_colour_error(device: str, width: int) -> float` (the picture through the environment camera against `sky_colour_image`, as `test_AC_12_3_sky_colour_image_matches_the_rendered_sky` measures it) and the check `skyColour` (at most that test's 0.05 of full scale).

- [ ] **Step 1: Write the failing tests.**
  - `test_sky_colour.py`: `test_BL_008_the_environment_cameras_rays_follow_its_mapping` — 64 × 32, a turned forward: the centre column's middle rows look forward; column 0 and column 63 point at lon ±(180° − 2.8125°); row 0 is 2.8125° from up; the rays are unit and agree with the formula within 1e-9. `test_BL_008_a_lens_the_sky_code_does_not_map_raises` — `"orthographic"` raises `ValueError` whose text names it.
  - `test_scene_loader.py`: `test_BL_008_AC_12_3_the_equirect_sky_colour_matches_the_rendered_sky` — parametrized 64 × 32 and 48 × 48 (a square spherical package maps both axes), CPU, as the pinhole test: the four colours in view, `|rendered − expected^2.2|` at most 0.05 inside the blocks.
  - `test_sky_layers.py`: `test_BL_008_a_window_cut_by_the_panorama_seam_is_measured_as_two` — synthetic marks: a pane of T 0.6 at columns 0–5 and one of T 0.9 at the last six columns: each keeps its own transmission. `test_BL_008_the_sun_behind_a_panoramas_camera_is_left_out_at_both_edges` (Review Focus 2) — `sky_view` of a spherical package whose sun is straight behind the camera: `beside_sun` is 0 at the sun's pixels in column 0 and column W − 1, and its angular margin is the sun's radius plus `SUN_MARGIN_PX` × 360°/W. `test_AC_16_1_the_rim_settings_grow_by_the_blur_at_infinity` — a normal-lens package with `blur_at_infinity_px` 3: `rim_px` 3, the sun margin `SUN_MARGIN_PX` + 3 pixels, the settle reach 7; a pinhole package's layers are byte-equal to today's.
  - `test_scene_loader.py`: `test_AC_16_1_a_blurred_window_keeps_full_coverage_inside_and_paints_no_wall` — `window_wall_package` with lens normal and a lens radius giving 3 px at infinity, CPU: `sky_mask` is 1 at every pixel more than `rim_px` + 2 inside the window's projected edge and 0 at every pixel more than `rim_px` + 2 outside it.
  - `test_engine.py`: `test_BL_008_a_lens_the_sky_code_does_not_know_gets_no_sky_layers_and_a_note` — `sky_colour.MAPPED_LENSES` monkeypatched without `"spherical"`, a spherical sky-picture job: `final.npz` has no sky layers, `notes` holds `SKY_LENS_NOTE` with `spherical`. `test_AC_16_2_a_spherical_job_on_a_kept_scene_reuses_it_and_paints_its_sky` (Review Focus 1) — a pinhole job, then the same package as spherical (64 × 32) on the same cache: the second's `sceneReused` is true, its `sky_colour` equals `sky_colour_image` for the environment camera, then a pinhole job again equals the first's `final.npz` sky layers.
  - `test_lenses.py`: `test_BL_008_lens_check_passes_on_the_cpu` — `lens_check.main(["--device", "cpu", "--width", "64"])` returns 0 and its JSON marks every check passed.
- [ ] **Step 2: Run them; expect FAIL.** `render-core/.venv/bin/pytest -q render-core/tests -k "BL_008 or rim_settings or blurred_window or spherical_job_on_a_kept"`
- [ ] **Step 3: Implement**; update `sky_colour`'s module docstring (the camera is the job's lens) and `sky_view`'s.
- [ ] **Step 4: Run the tests and `$SUITE`; expect PASS.** The pinhole sky tests pass unchanged.
- [ ] **Step 5: Record** a `docs/decisions.md` row (the mapping, the GPU's rows, the rim growth). Commit — `The sky picture is painted through the environment camera and a blurred lens; an unknown lens gets no sky layers (BL-008, AC-12-3, AC-16-1, AC-16-2)`.

### Task 6: A panorama's denoise wraps round its seam

**Model:** sonnet.

**Files:**
- Modify: `render-core/sunroom_render/engine.py` (`wrapped_denoise`, `_write_final`), `config/tunables.json` (`render.panoramaDenoisePad_px` = D6's p), `docs/decisions.md`
- Test: `render-core/tests/test_engine.py`

**Interfaces:**
- Consumes: D6; `lenses.rendered_lens` (Task 4).
- Produces: `engine.wrapped_denoise(film, pad: int, sharpness: float) -> np.ndarray`: (H, W, 3) float32, top row first: D6's padded film (a one-sample PATHCPU session of a stub scene with a light in each of the session film's radiance groups, `GetRadianceGroupCount()`; outputs RGB, ALBEDO, AVG_SHADING_NORMAL; `Clear()`), three `AddFilm` calls, the LINEAR pipeline, cropped; the spike's `cmd_denoise` (b') in `docs/audit/lenses/gpu-spike/spike.py` is the working recipe. `_write_final`, for a denoised job whose rendered lens is spherical, takes its radiance from it (`render.panoramaDenoisePad_px`), and writes `final.exr` as LuxCore's own unwrapped denoise (D6: `UpdateOutputFloat` refuses RGB_IMAGEPIPELINE), recorded in the contract by Task 7; every other job as today.

- [ ] **Step 1: Write the failing tests** in `test_engine.py`:
  - `test_AC_16_2_a_denoised_panorama_has_no_seam` — a 128 × 64 spherical package, a denoised CPU job: the seam ratio (Task 1's definition) of `final.npz` is below that of the same job with the pad monkeypatched to 0, and at most the 95th percentile of the interior's column-to-column differences.
  - `test_AC_16_2_only_a_panoramas_final_image_is_wrapped` — with `wrapped_denoise` monkeypatched to raise, pinhole and normal denoised jobs end `done`, and a spherical job with `--no-denoise` too.
  - `test_AC_16_2_final_png_of_a_panorama_is_its_final_npz_toned` — `final.png` equals `tone.display(LinearImage.load(final.npz))` byte for byte; `final.exr` exists.
- [ ] **Step 2: Run them; expect FAIL.** `render-core/.venv/bin/pytest -q render-core/tests/test_engine.py -k "panorama"`
- [ ] **Step 3: Implement**; the engine's module docstring (Image pipelines) names the panorama's wrap.
- [ ] **Step 4: Run the tests, `$SUITE` and `$EXPORTCONFIG`; expect PASS.**
- [ ] **Step 5: Record** a `docs/decisions.md` row (D6: the pad, the EXR route, the seam ratios). Commit — `A panorama is denoised with its edges wrapped, so its left and right edges meet (AC-16-2)`.

### Task 7: Renderer 0.8.0, the contract and the protocol as built

**Model:** sonnet.

**Files:**
- Modify: `render-core/sunroom_render/__init__.py`, `render-core/pyproject.toml` (0.7.0 → 0.8.0)
- Modify: `docs/scene-contract.md`: §6 (the lens table as built: Normal = LuxCore's perspective with `lensradius` and `focaldistance`, the 1 px fix kept; Spherical = `environment` at 360°, pitch 0, the GPU exact, the CPU's offset (D5's figure; 0.35° at 1024 × 512), no screen window; Fisheye: SunFlow's model as measured on 18 Nov (orthographic: x, y in −1…1, ray (x, y, −√(1 − x² − y²)), black outside the circle, field of view ignored; Phase 2 design §6.6), **not rendered: Default until BL-084**; the blur at infinity and the rims), §7 (the sky through the environment camera and a thin lens; an unknown lens has no sky layers and `SKY_LENS_NOTE`; the sky behind glowing glass), §8 ("Behind glowing glass": the sky picture is painted since 0.8.0; unlit materials and other lamps' glows still are not, BL-085), §13 (`final.npz`'s optional `sky_glow`; the glow over the painted sky; a panorama's wrapped denoise and `final.exr`, D6)
- Modify: `docs/protocol-v1.md` (the note `fisheye lens rendered as pinhole`, Fisheye only, since 0.8.0; the old text named)

- [ ] **Step 1: Bump** both version strings. Run `$SUITE` (`test_protocol` checks they agree); expect PASS.
- [ ] **Step 2: Write** the contract and protocol sections as built (Tasks 2–6), with config names and the spike's figures, no comparison-run figures yet.
- [ ] **Step 3: Commit** — `Renderer 0.8.0: the contract's lenses, sky behind glowing glass and panorama denoise as built (BL-001, AC-16-1, AC-16-2, BL-008)`.

### Task 8: The plugin — the lens line for Fisheye only, plugin 0.4.0, renderer 0.8.0 (BL-009)

**Model:** sonnet.

**Files:**
- Modify: `plugin/src/main/java/sh3dgpu/ui/PhotoSize.java` (`rendersAsDefault`), `GpuPhotoDialog.java` (the `Key.LENS_NAMES` comment, the class Javadoc's lens line), `GpuPhotoController.java` (`MIN_RENDERER` "0.8.0" and its Javadoc), `plugin/src/main/resources/sh3dgpu/plugin/package.properties` (drop `GPU_PHOTO.lensName.NORMAL` and `.SPHERICAL`), `plugin/build.gradle.kts` (`version = "0.4.0"`)
- Test: `plugin/src/test/java/sh3dgpu/ui/PhotoSizeTest.java`, `GpuPhotoControllerTest.java`; `plugin/src/windowsTest/java/sh3dgpu/ui/GpuPhotoDialogWinTest.java`, `GpuPhotoWinTest.java` (run in Task 12, after the 0.8.0 install)

**Interfaces:**
- Produces: `PhotoSize.rendersAsDefault(Camera.Lens)` true for `FISHEYE` only; `GpuPhotoController.MIN_RENDERER = "0.8.0"`; `Key.LENS_NAMES` holds Fisheye only (it is built from `rendersAsDefault`).

- [ ] **Step 1: Write the failing tests.**
  - `PhotoSizeTest`: `everyLensButThePinholeIsRenderedWithTheDefaultLens` becomes `BL_009_onlyTheFisheyeIsRenderedWithTheDefaultLens` (false for PINHOLE, NORMAL, SPHERICAL; true for FISHEYE).
  - `GpuPhotoControllerTest`: `aRendererOlderThan030SaysUpdateAndDisablesRender` becomes `BL_009_aRendererOlderThan080SaysUpdateAndDisablesRender` (`MIN_RENDERER` "0.8.0"; a hello of 0.7.0: `format("GPU_PHOTO.rendererTooOld", "0.7.0", "0.8.0")`, Render off, nothing exported); `aRenderer030IsAccepted` becomes `BL_009_aRenderer080IsAccepted`; the class's `hello()` helper and its other hellos (lines 147, 158, 1298) report "0.8.0"; the plugin-version arguments stay as they are.
  - `GpuPhotoDialogWinTest`: `theLensLineNamesALensThatIsNotRenderedYetAndIsBlankForPinhole` becomes `BL_009_theLensLineNamesTheFisheyeOnly` — the line is `" "` for PINHOLE, NORMAL and SPHERICAL; Fisheye's is the `lensNotYet` text with "Fisheye", not cut off.
  - `GpuPhotoWinTest`: `BL_009_aRenderer070IsRefused` — as `aRenderer010IsRefused`, with a scripted hello of 0.7.0.
- [ ] **Step 2: Run** `$GRADLE`; expect the unit tests to FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `$GRADLE`; expect BUILD SUCCESSFUL and `plugin/build/libs/Sunroom-0.4.0.sh3p` (the integration test loads it, its label keys all present).
- [ ] **Step 5: Commit** — `GPU Photo 0.4.0 needs renderer 0.8.0 and names only the Fisheye as not rendered yet (BL-009, UC-16)`.

### Task 9: The panorama's file — the GPano tags and the offline viewer (AC-16-2, AC-05-1)

**Model:** sonnet.

**Files:**
- Modify: `plugin/src/main/java/sh3dgpu/ui/ImageSaver.java`, `GpuPhotoController.java` (the job's lens, `imageIsPanorama`), `GpuPhotoDialog.java` (`saveTo`)
- Create: `plugin/src/testSupport/java/sh3dgpu/PanoramaTags.java`, `docs/tools/panorama.html`, `docs/tools/test_panorama_page.py`
- Test: `plugin/src/test/java/sh3dgpu/ui/ImageSaverTest.java`, `GpuPhotoControllerTest.java`; `plugin/src/windowsTest/java/sh3dgpu/ui/GpuPhotoWinTest.java` (run in Task 12)

**Interfaces:**
- Produces: `ImageSaver.save(BufferedImage image, Path target, ExportConfig config, boolean panorama)` (the three-argument form calls it with false); `ImageSaver.gpanoXmp(int width, int height) -> String`: one `x:xmpmeta` packet whose `rdf:Description` carries `GPano:ProjectionType="equirectangular"`, `GPano:UsePanoramaViewer="True"`, `GPano:FullPanoWidthPixels`, `GPano:FullPanoHeightPixels`, `GPano:CroppedAreaImageWidthPixels`, `GPano:CroppedAreaImageHeightPixels` (the image's own width and height), `GPano:CroppedAreaLeftPixels="0"`, `GPano:CroppedAreaTopPixels="0"`. JPEG: an APP1 segment `http://ns.adobe.com/xap/1.0/` + NUL + the packet right after the JFIF APP0; PNG: an uncompressed `iTXt` chunk, keyword `XML:com.adobe.xmp`.
- Produces: `GpuPhotoController.imageIsPanorama() -> boolean`: true when the image shown came from a job whose snapshot's camera lens was SPHERICAL (kept with the job at Render), through its re-tones; false with no image. `GpuPhotoDialog.saveTo` passes it.
- Produces: `PanoramaTags.xmp(Path file) -> String` (test support): the XMP packet of a PNG's `iTXt` `XML:com.adobe.xmp` or a JPEG's XMP APP1, or null.
- Produces: `docs/tools/panorama.html`: one file, no network, no external script, style or font; **Open…** (a file input) shows the chosen JPEG or PNG as a 360° panorama (inline WebGL, equirectangular sphere, drag to look, wheel to zoom) and a line naming the file and its GPano tags (`ProjectionType`, the sizes) or "no panorama tags".

- [ ] **Step 1: Write the failing tests.**
  - `ImageSaverTest`: `AC_16_2_aPanoramaPngCarriesTheGPanoXmpInAnITXtChunk` — `PanoramaTags.xmp` equals `gpanoXmp(w, h)`; ImageIO reads the file at full size with the same pixels. `AC_16_2_aPanoramaJpegCarriesTheGPanoXmpInAnApp1Segment` — the segment follows SOI and APP0; the packet equals `gpanoXmp`; it decodes at full size, baseline, at `client.jpegQuality` (the existing JPEG checks pass on it). `AC_16_2_anImageThatIsNotAPanoramaGetsNoTags` — the three-argument save and `panorama` false: `xmp` is null for `.png`, `.jpg` and `.JPEG`. `AC_16_2_theGPanoPacketNamesTheImagesOwnSize` — `gpanoXmp(1024, 512)` parses as XML and holds the eight properties with 1024, 512, 1024, 512, 0, 0.
  - `GpuPhotoControllerTest`: `AC_16_2_theImageIsAPanoramaWhenItsJobsLensIsSpherical` (Review Focus 5) — a scripted SPHERICAL job: true after its frames and final image; still true after the home's lens is set to PINHOLE and after a re-tone (`setExposure` on the finished job); false for a PINHOLE job and with no image.
  - `docs/tools/test_panorama_page.py` (stdlib `unittest`): `test_AC_16_2_the_viewer_page_is_offline` — no `http:`, `https:` or `//` in any `src` or `href`, no `<script src`, no `<link`, no `fetch(`, `XMLHttpRequest` or `import`; `test_AC_16_2_the_viewer_opens_a_local_file_and_reads_its_gpano_tags` — an `<input type="file"` and the string `GPano:ProjectionType`; `test_AC_16_2_the_viewer_script_parses` — `node --check` on the inline script (skipped without `node`).
  - `GpuPhotoWinTest`: `AC_05_1_AC_16_2_aSphericalRenderIs2To1AndItsSavedFilesCarryThePanoramaTags` (tagged `slow`) — Example7 (`WinTestKit.readGolden`) with its camera's lens set to SPHERICAL, rendered at 1024 wide, Standard: the image is `PhotoSize.rendered(SPHERICAL, 1024, 768, CONFIG)`, 1024 × 512; `imageIsPanorama()`; saved through `ImageSaver.save(…, true)` as `sunroom.out/panorama/example7-panorama.png` and `.jpg`, each with `PanoramaTags.xmp` equal to `gpanoXmp(1024, 512)`; metrics written as the class does.
- [ ] **Step 2: Run** `$GRADLE` and `python3 -m unittest discover -s docs/tools -p 'test_panorama*.py'`; expect FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `$GRADLE` and `$PAGES`; expect PASS. (The page's look is Suhayb's, in Task 14.)
- [ ] **Step 5: Commit** twice — `Save… writes the GPano tags into a Spherical render's PNG and JPEG (AC-16-2, AC-05-1)` and `An offline 360-degree viewer page that shows a saved panorama and its tags (AC-16-2)`.

### Task 10: The three comparison cases (UC-41)

**Model:** sonnet.

**Files:**
- Create: `docs/audit/lenses/dof_view.py` (`PACKAGE [--view X_CM,Y_CM,Z_CM,YAW,PITCH,FOV]...`, the six numbers as `plugin/tools/lamp_views.py --view` takes them: a CPU render at 128 × 96, 4 samples, LuxCore's DEPTH output; per view the shares of pixels nearer than 1 m and beyond 5 m)
- Modify: `plugin/src/windowsTest/java/sh3dgpu/compare/ComparisonCases.java`, `ComparisonCasesWinTest.java`, `ComparisonWinTest.java`

**Interfaces:**
- Produces: `ComparisonCases.View` gains `lens()` (`Camera.Lens`; the six-argument constructor is PINHOLE, a seven-argument one takes the lens); `forward()` uses pitch 0 for SPHERICAL (the exporter's PR:605-609); `digest()` unchanged for PINHOLE (every cached reference keeps its name) and with the lens's name in the hashed text otherwise; `Case.applyTo` sets `observer.setLens(view.lens())` in place of PINHOLE.
- Produces: `EXAMPLE7_PENDANT = new View(600, 460, 175, -2.8091664f, -0.0562058f, 0.7853982f)` (the `PENDANT` package's `camera.sh3d`: (6.0, −4.6, 1.75) m looking at (6.87, −2.08, 1.9) m, 45°); `EXAMPLE7_DOF` (Step 1's view, NORMAL); `EXAMPLE7_PANORAMA = new View(86.18587, 631.01831, 164.0, 47.876831f, 0f, 1.0995574f, Camera.Lens.SPHERICAL)` (Example7's observer camera, pitch 0). `all()` appends, after `alps-hotel-lamps-night`: `example7-pendant-day` (DAY, home ceiling, `EXAMPLE7_PENDANT`), `example7-dof` (DAY, `EXAMPLE7_DOF`), `example7-panorama` (DAY, `EXAMPLE7_PANORAMA`): eighteen cases with `rent-A9`.

- [ ] **Step 1: Pick the depth-of-field view.** `render-core/.venv/bin/python docs/audit/lenses/dof_view.py /mnt/c/.../20261127-041543/example7/gpu/<name>.sh3d_render.json --view 86.18587,631.01831,164.0,47.876831,0.19943953,1.0995574`. At least 1 % nearer than 1 m and 10 % beyond 5 m: that view with NORMAL. Else try living-room views (a pitch down towards a near table, the window wall behind) until one does; put the figures in the report.
- [ ] **Step 2: Write the failing Windows tests** in `ComparisonCasesWinTest`:
  - `UC_41_BL_001_thePendantCaseIsTheKitchenPendantViewByDay` — a DAY variant of Example7's own file and hash, the home's ceiling setting, view `EXAMPLE7_PENDANT` with PINHOLE; its reference name ends `-day-home-v<digest>`.
  - `UC_41_AC_16_1_AC_16_2_theLensCasesComeLastWithTheirLenses` — `example7-dof` (NORMAL) and `example7-panorama` (SPHERICAL, pitch 0 in `forward()`) are the last two; every pinhole view's digest equals the six-argument one's; a lens changes the digest.
  - `UC_41_theLampCasesComeAfterTwilightWithTheirViews`: after `example7-twilight` come the four lamp cases (`example7-pendant-day` with them) and then the two lens cases, nothing else.
  - `ComparisonWinTest`: the exported package's `camera.lens` is the view's lens name, `camera.dof` present for NORMAL only, `image` 1024 × 512 for SPHERICAL (`ComparisonCases.imageShape`), and `assertExportedCameraIsTheView` holds with the view's `forward()`.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `plugin/tools/windows_test.sh --select ComparisonCasesWinTest > <scratch>/cases-wintest.log 2>&1` (Windows, no renders): exit 0. Then `$GRADLE`: BUILD SUCCESSFUL.
- [ ] **Step 5: Commit** — `Three comparison cases: the kitchen pendant by day, Example7 with the Depth of field lens and as a panorama (UC-41, BL-001, AC-16-1, AC-16-2)`.

### Task 11: The tools — the sky-behind-glow mark, the lens cases' notes, the Plan 7 page (UC-41, AC-41-2)

**Model:** sonnet.

**Files:**
- Modify: `plugin/tools/compare.py` (`LAMP_CASES`, `LENS_CASES`, `GLOW_DIFFERS`, `sky_behind_glow`, the marks, the notes, the module docstring), `plugin/tools/look_pages.py` (`7-lenses.html`), `plugin/tools/look_crops.json` (crops and a `verdicts` block), `config/tunables.json` (`checks.skyBehindGlowDarkerCodes` 3, `checks.skyBehindGlowDarkerShareMax` 0.01)
- Test: `plugin/tools/test_compare.py`, `plugin/tools/test_look_pages.py`

**Interfaces:**
- Produces: `compare.LAMP_CASES` gains `"example7-pendant-day"` (rendered again with `--no-glow`, its `noise:<case>` against its own glow-off render); `compare.LENS_CASES = ("example7-dof", "example7-panorama")`: each gets the note `"<case>: a lens case: the box marks (window, sky, wall, wallBox) do not apply"`; every other mark applies.
- Produces: `compare.sky_behind_glow(gpu: Path, noglow: Path, tunables: dict) -> dict | None`: over the pixels where the two `measure.npz` EMISSION luminances differ by more than `GLOW_DIFFERS` (0.5) of the larger (`of`), those whose glow-off `sky_mask` is at least 0.5 (`pixels`): `maskDifference` (mean |sky_mask on − off|), `darkerShare` (the share darker in `_toned` glow-on than glow-off by more than `checks.skyBehindGlowDarkerCodes` in any channel); None when either render lacks sky layers or `measure.npz`. `look_summary` adds `skyBehindGlow` per lamp case and the marks `skyBehindGlow:<case>` ([TH-55] `maskDifference` at most `checks.skyBehindGlowMaskMax`; [TH-56] `darkerShare` at most `checks.skyBehindGlowDarkerShareMax`; one mark, failing when either fails).
- Produces: `look_crops.json`'s `verdicts`: `[{"id": "pendant" | "dof" | "panorama", "title", "see", "notSee"}]`; a crop may carry `"verdict": <id>` (its `rules` may be empty). Crops: `p7-pendant` (the shade against the garden door; box from `PENDANT`'s pixel set plus 20 px), `p7-pendant-full`, `p7-dof-near`, `p7-dof-far`, `p7-dof-full`, `p7-pano-horizon`, `p7-pano-windows`, `p7-pano-full` (whole frames at scale 1; the lens cases' boxes provisional until Task 14 Step 1). `look_pages.build_pages` writes `7-lenses.html` ("Plan 7: the sky behind glowing glass and the lenses"): per verdict its text and its crops, columns GPU new, GPU before, GPU glow off (pendant only), SunFlow, YafaRay; `index.html` links it.

- [ ] **Step 1: Write the failing tests.**
  - `test_compare.py`: `test_BL_001_the_pendant_case_is_a_lamp_case_rendered_without_its_glow_too` — `renders_without_glow("example7-pendant-day")`. `test_BL_001_TH_55_TH_56_sky_behind_glow_marks_a_shade_whose_sky_is_lost` — synthetic runs: glow-off `sky_mask` 1 and glow-on 0 on a shade before the sky → the mark fails on `maskDifference`; equal masks with glow-on 10 codes darker on 5 % of the pixels → fails on `darkerShare`; equal masks, glow-on brighter → passes; `pixels` and `of` counted; no `measure.npz` → None and no mark. `test_UC_41_the_lens_cases_get_a_note_instead_of_the_box_marks` — a 1024 × 512 `example7-panorama` and a `example7-dof` in a synthetic run: the note for each, no `window`, `sky`, `wall` or `wallBox` figure for them, their `tm5` marks present.
  - `test_look_pages.py`: `test_AC_41_2_the_plan_7_page_shows_each_verdict_with_a_whole_frame` — `7-lenses.html` has sections `pendant`, `dof` and `panorama`, each with a crop at scale 1 of the whole frame; the pendant's rows hold a GPU glow off column; the index links the page. `test_AC_41_2_every_plan_7_crop_names_a_verdict_and_a_case` — the eight crops, each `verdict` one of the three ids.
- [ ] **Step 2: Run them; expect FAIL**, implement, run `$SUITE` and `$EXPORTCONFIG`; expect PASS (the existing crop and page tests too).
- [ ] **Step 3: Commit** — `compare.py marks the sky behind glowing glass and notes the lens cases; the Plan 7 verdict page (UC-41, AC-41-2, BL-001, TH-55, TH-56)`.

### Task 12: Install the branch renderer and run everything (Windows)

**Model:** haiku. Mechanical runs and collected numbers; Task 13 reads them.

- [ ] **Step 1: Install and check.** `render-core/tools/install_windows.sh > <scratch>/install.log 2>&1` (a refusal: the coordinator asks Suhayb to close SH3D). `render-core/.venv/bin/python render-core/tools/win_e2e.py > <scratch>/e2e.json`: exit 0, `hello` says 0.8.0.
- [ ] **Step 2: GPU-exact lens checks.** `"$R/python/python.exe" "$(wslpath -w render-core/tools/lens_check.py)" --device gpu --width 1024 > <scratch>/lens-check.json`: exit 0 (shape 2:1, the horizon on the middle row exactly, the sky colour) (AC-16-2, BL-008).
- [ ] **Step 3: The plugin on Windows.** `plugin/tools/windows_test.sh --select GpuPhotoDialogWinTest` and `--select GpuPhotoWinTest` (`--select` runs its `slow` tests too): exit 0 each (BL-009, AC-05-1, AC-16-2). `.venv/bin/python plugin/tools/m3_check.py > <scratch>/m3.json` and `--golden > <scratch>/m3-golden.json`: exit 0 each.
- [ ] **Step 4: Calibration.** `plugin/tools/windows_test.sh --select ComparisonWinTest --timeout 3600 -Dsunroom.calibration=true` (references cached), then `render-core/.venv/bin/python plugin/tools/compare.py --calibration > <scratch>/calib.json`. Note the run folder: `CALIB_RUN`.
- [ ] **Step 5: Comparison.**
  - The three new cases' SunFlow and YafaRay references, one case per run: `plugin/tools/windows_test.sh --select ComparisonWinTest --timeout 7200 -Dsunroom.compare.cases=example7-pendant-day`, then `example7-dof`, then `example7-panorama` (SunFlow 2 to 60 min each; a timeout: run that case alone again with `--timeout 14400`; a case YafaRay cannot render keeps its `yafarayNote`). Then `plugin/tools/windows_test.sh --select ComparisonWinTest --timeout 3600` (all cached). Its exit 1 for `rent-A9`'s home hash is known (Plan 5's log); any other failure is reported.
  - Give `rent-A9` its 23 Nov package, as Plans 4 to 6 did (`docs/decisions.md`, "Plan 4 keeps comparing `rent-A9` as it was on 23 Nov").
  - `render-core/.venv/bin/python plugin/tools/compare.py > <scratch>/compare.json`: exit 0, 18 cases, each lamp case with `gpu-noglow\`. Note the run folder: `RUN`.
- [ ] **Step 6: Summary, pages and the saved panorama.** `compare.py --summary RUN --previous PREV > RUN\summary-first.json` (exit 1 allowed); `look_pages.py RUN --previous PREV --previous-renderer 0.7.0 --also CALIB_RUN`: exit 0. Copy Step 3's `plugin/build/windows-out/panorama/example7-panorama.png` and `.jpg` into `RUN\plan7-saved\` (Task 14 opens them in the viewer).
- [ ] **Step 7: Report** in `<scratch>/task12.md`: the folders (Windows and WSL paths); per case `againstPrevious` (`meanLuminance`, `emitters`, `room`), render s, VRAM and notes; the `failed` list; `skyBehindGlow`; the noise marks; the calibration lamp rows; the lens check; the m3 figures; the Windows tests' exits. Nothing in git changes.

### Task 13: Read the GPU results against the bars

**Model:** sonnet. Fixed bars; every miss is a stop for the coordinator, not a judgement.

**Files:**
- Modify: `docs/phase2-log.md` (a new "Plan 7" section: the spike in brief with `SPIKE`, then these figures)

- [ ] **Step 1: BL-001.** `skyBehindGlow:example7-pendant-day` passes ([TH-55], [TH-56]); its `pixels` and `of` beside Plan 6's 3,694 of 7,431; `example7-lamps-day`'s mark too. A miss: **stop** with the case's crops: "Accept this miss" / "Judge it in the pendant verdict" / "Fix round".
- [ ] **Step 2: Plan 6 kept.** Every `noise:<case>` passes ([TH-52]); every lamp row of `CALIB_RUN\calibration.json` within `checks.lampLightChangeMax` ([TH-50]; a patch outside: Plan 6 Task 11 Step 2's 5-seed rule). `failed` against Plan 6's 20 accepted marks (`PREV\summary-first.json`): no new failure on a case of Plan 6's run; the pendant case's marks pass, except one that also fails, accepted, on `example7-lamps-day` (listed for Suhayb); the lens cases' failing marks listed (not stops). Any other new failure: **stop** with its figure: "Accept" / "Fix round" / "Move to the backlog".
- [ ] **Step 3: No change elsewhere.** `againstPrevious.meanLuminance` and `room` within 0.99–1.01 on every case of Plan 6's run whose view has no glowing glass before the sky picture (Plans 5 and 6's light rule); a case outside: **stop** with its whole frame against `PREV`'s.
- [ ] **Step 4: The lenses.** The lens check and the Windows tests passed (Task 12 Steps 2–3); `example7-dof`'s `paneNoise` and its window rims (a crop at 4×) against `example7`'s: a halo or a wrong coverage at the rims is reported and goes to the backlog (spec §6.2), no fix; grain in its blurred parts reported, not barred. `example7-panorama`: 1024 × 512, its seam ratio (Task 1's definition) on `final.npz`. A lens case that did not render on the GPU: **stop**.
- [ ] **Step 5: Costs.** Render s against `PREV` per case (no bar), the VRAM peaks against Plan 6's (the m3 and golden figures; TH-04; `load_s` within `checks.sceneLoadMax_s`).
- [ ] **Step 6: Write** the figures into the log's "Plan 7" section. Run `$SUITE`. Commit — `Read Plan 7's runs: the sky behind the kitchen pendant, Plan 6 kept, the lens cases (BL-001, AC-16-1, AC-16-2, TH-55, TH-56)`.

### Task 14: Suhayb's checklist and the verdicts (coordinator)

**Model:** the coordinator asks; a sonnet subagent checks the crops and rebuilds the pages (Step 1); opus for a fix round.

- [ ] **Step 1: Check the crops** on `RUN`'s images: `p7-pendant` holds the whole shade against the door; `p7-dof-near` an object nearer than 1 m and `p7-dof-far` one beyond 5 m; `p7-pano-horizon` the horizon across the seam's side and `p7-pano-windows` a window with painted sky. A crop that does not: move its box, rebuild (`look_pages.py RUN --previous PREV --previous-renderer 0.7.0 --also CALIB_RUN`), commit — `Adjust crops for Plan 7's verdicts (AC-41-2)`.
- [ ] **Step 2: The plugin install (Suhayb's step).** One message, click by click, on Windows:
  1. **Close Sweet Home 3D completely** (File → Exit, every window); Task Manager (**Ctrl+Shift+Esc**) → **Details**, sort by **Name**: no `SweetHome3D.exe` left (else select it → **End task**). No-go: still listed after End task (stop; tell Claude).
  2. **Install the plugin 0.4.0 and delete 0.3.0.** CMD:
     ```
     del "%APPDATA%\eTeks\Sweet Home 3D\plugins\Sunroom-0.3.0.sh3p"
     copy /Y "\\wsl.localhost\Arch\home\suhayb\repos\sh3d\sh3d-gpu-starter\sh3d-gpu\.claude\worktrees\phase2-plan7-lenses\plugin\build\libs\Sunroom-0.4.0.sh3p" "%APPDATA%\eTeks\Sweet Home 3D\plugins\"
     dir "%APPDATA%\eTeks\Sweet Home 3D\plugins"
     ```
     PowerShell:
     ```
     Remove-Item -ErrorAction SilentlyContinue "$env:APPDATA\eTeks\Sweet Home 3D\plugins\Sunroom-0.3.0.sh3p"
     Copy-Item -Force "\\wsl.localhost\Arch\home\suhayb\repos\sh3d\sh3d-gpu-starter\sh3d-gpu\.claude\worktrees\phase2-plan7-lenses\plugin\build\libs\Sunroom-0.4.0.sh3p" "$env:APPDATA\eTeks\Sweet Home 3D\plugins\"
     Get-ChildItem "$env:APPDATA\eTeks\Sweet Home 3D\plugins"
     ```
     Pass: the listing shows `Sunroom-0.4.0.sh3p` (give its size from `ls -l`) and no other `Sunroom-*.sh3p`.
  3. **Start Sweet Home 3D**, open any home, **Tools → GPU Photo…**. Pass: the device line names the GPU and **Render** is ready. No-go: "This renderer is version …; GPU Photo needs 0.8.0 or later" (tell Claude), or no menu item (back to 1).
  Then ask: "Is GPU Photo 0.4.0 installed and open with Render ready?" Options: **Yes** / **It says to update the renderer** / **No GPU Photo in the Tools menu** / **Something else**.
- [ ] **Step 3: Ask the viewing conditions:** "Before you judge: Windows Night light off, HDR off, the monitor in sRGB mode, the pages in Edge or Chrome. Ready?" Options: **Ready** / **Can't turn HDR off** / **Can't find an sRGB mode** / **Something else**.
- [ ] **Step 4: Ask the four verdicts** in one call; record each (verdict, page, note) in `RUN\verdicts.json`. Options for each: **Pass** / **Fail** / **Can't tell**.
  1. **Pendant (BL-001).** "The kitchen pendant hangs against the garden door by day. Open `C:\Users\Suhayb\AppData\Local\Sunroom\compare\<RUN>\look\7-lenses.html#pendant` (Win+R); Plan 6's broken look is `C:\Users\Suhayb\AppData\Local\Sunroom\compare\20261127-041543\plan6-frames\sky-behind-glass.png`. Pass: through the teal shade you see the garden and sky behind it, tinted by the glass, with the glow on top, no darker than in the GPU glow off column. Fail: a flat pale patch, the sky missing, a dark halo round the shade, or the glow gone."
  2. **Depth of field (AC-16-1).** "`…\look\7-lenses.html#dof`, beside SunFlow. Pass: in focus at about 2.5 m, nearer and farther things blurred about as SunFlow blurs them, windows clean at their edges. Fail: no blur, blur in the wrong places, or a halo at the window rims. More grain in the blurred parts is noted, not a fail."
  3. **Panorama (AC-16-2, AC-05-1).** "Open `\\wsl.localhost\Arch\home\suhayb\repos\sh3d\sh3d-gpu-starter\sh3d-gpu\.claude\worktrees\phase2-plan7-lenses\docs\tools\panorama.html` (Win+R), **Open…**, and choose `C:\Users\Suhayb\AppData\Local\Sunroom\compare\<RUN>\plan7-saved\example7-panorama.jpg` (paste the folder into the file box), then the `.png`. Pass: the page says it found the panorama tags; dragging round, the horizon is level, no seam shows behind the camera, the windows show the painted sky. Fail: no tags, a tilted or wavy horizon, a visible seam, or grey windows."
  4. **No change elsewhere (spec §1).** "`…\look\index.html`: on every page, compare GPU new with GPU before (Plan 6, renderer 0.7.0) on the cases without a lamp before a window. Pass: they look the same. Fail: any of them changed."
  "Can't tell": add a better crop or whole frame, rebuild, ask once more.
- [ ] **Step 5: Act on fails.**
  - **Depth of field, a halo at the window rims only:** a backlog item (spec §6.2); no fix round.
  - **Pendant fail:** **stop**: "Fix round" / "Merge the lenses without BL-001 (BL-001 stays open, P1, into P2-8)" / "Accept".
  - **Any other fail:** **stop**: "Accept" / "Fix round" / "Move to the backlog". One fix round at most (opus): it may change only the composite arithmetic, the rim growth, `render.panoramaDenoisePad_px` and the crops. Each fix: a failing test where one applies, the change, `$SUITE`, the affected cases re-rendered (`compare.py --cases ...`), the summary and pages, a commit `Fix round: <what> (<IDs>)`; then re-ask only the failed verdicts, once each. Still failing: "Move <verdict> to the backlog?" Options: **Yes** / **No, let's discuss**.
- [ ] **Success:** the pendant, depth of field, panorama and no-change verdicts pass (or Suhayb accepts what fails).

### Task 15: Records (spec §8, Workflow rule 5)

**Model:** sonnet. Writing only; every figure comes from Tasks 1–14's files.

**Files:**
- `docs/requirements/review.md`: a new §13 "From Phase 2 Plan 7 (29 Nov 2026)" in §10's format: [TH-55], [TH-56], [TH-57] proposed with the runs' figures (check that the ids are still free in `requirements.md`; else the next free ones, renamed everywhere); [AC-16-1], [AC-16-2] and [AC-05-1] as built with the verdicts; [AC-11-4] and [AC-12-3] notes (the sky behind glowing glass).
- `docs/phase2-log.md` "Plan 7": the verdict table and his answers, rulings made during execution, "For Suhayb's judgement" (the CPU's row offset, the EXR route if D6 took (ii), the DoF grain, the lens cases' marks).
- `docs/decisions.md`: one row for the verdict round.
- `CLAUDE.md`: "Build and test plugin" (`Sunroom-0.4.0.sh3p`); "Install plugin locally" (the 0.4.0 file; the `rm` of older files); "Install renderer on Windows" (renderer **0.8.0** and what it adds; plugin 0.4.0 needs it: `MIN_RENDERER` "0.8.0"; 0.7.0 as the previous version); "GPU Photo (use)" (Default, Depth of field and Spherical render; Fisheye renders as Default with the line; Spherical saves with its 360° tags; the viewer page and its Win+R path; the sky behind glowing glass); "Render a scene (CLI)" (`final.npz`'s `sky_glow`; the note `fisheye lens rendered as pinhole`); "Compare" (eighteen cases; `skyBehindGlow:<case>`; the lens cases' note; `7-lenses.html`; `--previous-renderer 0.7.0`); a row for `render-core/tools/lens_check.py`.
- `docs/scene-contract.md`: the runs' figures where §6–§8 and §13 cite them.
- `docs/backlog.html` (with `write_page_data`): new items from Tasks 13–14 (priority, size, slot: open with no slot unless the Workflow puts them in a budget plan), each item's note naming this plan; BL-001's note updated with what was built.
- `docs/look-rules.md`: unchanged (spec §3: no new eye rules).

- [ ] **Step 1: Write the records** above. Run `$SUITE` and `$PAGES`.
- [ ] **Step 2: Commit** in three commits: review.md, the log and decisions; `CLAUDE.md` and the contract; the backlog. Each cites BL-001, AC-16-1, AC-16-2, BL-008, BL-009 and TH-55 to TH-57 as they apply.

### Task 16: Final checks and the whole-branch review

**Model:** haiku for Steps 1–2 (runs); opus for Step 3.

- [ ] **Step 1: Suites.** `$SUITE`; the three flaky tests alone once (`-k "sky_layer_marks or sky_colour_image_matches_the_rendered_sky or the_sphere_is_not_seen"`; compare with main over about 10 runs before calling a regression); `$GRADLE`; `$PAGES`.
- [ ] **Step 2: Windows checks**, exit 0 each: `install_windows.sh` with the final tunables; `win_e2e.py`; `lens_check.py --device gpu`; `m3_check.py`; `m3_check.py --golden`; `windows_test.sh --select GpuPhotoWinTest` and `--select GpuPhotoDialogWinTest`; `compare.py --summary RUN --previous PREV` (`failed` empty, or each failure recorded as accepted by Suhayb).
- [ ] **Step 3: Whole-branch review** by a fresh opus subagent (superpowers:requesting-code-review) on `git diff main...phase2-plan7-lenses` against spec §3, §5, §6 and §7, the Global Constraints and the Review Focus. Fix each finding in its own commit with its test, or record it.

### Task 17: The checkpoint, the merge question, the merge (Workflow rule 3)

**Model:** the coordinator; a sonnet subagent edits the pages (Steps 1 and 4).

- [ ] **Step 1: Checkpoint** on the branch (`write_page_data`, then `$PAGES` until `pages: ok`): in `docs/roadmap.html` P2-7 moves from Phase 2's `plans` into `done` (`started` the day Task 1 began, `merged` today, `origin` `roadmap plan`, `commit` the branch's last commit before this one, `git rev-parse --short HEAD`); P2-8 becomes `next`; target weeks re-estimated from the pace (Workflow rule 4); a change-log line. In `docs/backlog.html` the plan's finished items `done` with slot P2-7: BL-003, BL-004, BL-008, BL-009, and BL-001 if its verdict passed; every open P1 of Phase 2 (BL-001 among them if its verdict failed) is slotted into P2-8 (an open P1 goes into the next budget plan); any unfinished item moved, reopened or dropped with its reason. Commit — `Roadmap checkpoint: P2-7 Lenses moves to Done as a roadmap plan; next P2-8 Gate dry run`.
- [ ] **Step 2: The merge question** (AskUserQuestion): "Plan 7 is done: <the four verdicts; `skyBehindGlow` and the failed marks; what moved at the checkpoint>. Merge `phase2-plan7-lenses` into main?" Options: **Merge now** / **Not yet** (say what). If BL-001 is not fixed, add **Merge the lenses without BL-001** (spec §6.1): the coordinator reverts Tasks 2–3's commits on the branch, runs `$SUITE`, re-runs the affected cases and redoes Step 1 with BL-001 open.
- [ ] **Step 3: Merge** (on his OK), in the main checkout: `git merge --no-ff phase2-plan7-lenses` with a message saying in a few lines what moved, why, that P2-8 Gate dry run is next, and that P2-7 was a **roadmap plan**. Reinstall the renderer from main (`render-core/tools/install_windows.sh`; ask Suhayb to close SH3D if it refuses). Tell Suhayb his next SH3D start uses renderer 0.8.0 with the plugin 0.4.0 he installed; if anything under `plugin/` changed after Task 14 Step 2, run `$GRADLE` on main and give him Task 14 Step 2's two commands again with main's `plugin\build\libs\Sunroom-0.4.0.sh3p`.
- [ ] **Step 4: After the merge**, one records commit on main: `Roadmap: P2-7 merged as <hash>` (`done[].commit` the merge commit, `merged` corrected if the day differs); `$PAGES`.
- [ ] **Step 5: Teardown** as "Before you start" says.
