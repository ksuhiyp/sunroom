# Phase 2 · Plan 2: Look Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A GPU photo of Suhayb's homes comes out at the right brightness the first time (window highlights kept, night still night), a brighter/darker control re-tones the image without rendering again, every light he placed renders (light-source shapes and the ceiling-light option), the image is clean at Standard, unlit materials and the sky texture render as SH3D defines them, and every look change can be judged side by side with SunFlow.

**Architecture:** SunFlow references are rendered by script in SH3D's own `javaw.exe` and cached outside git; a WSL tool renders the same packages on the GPU and writes one side-by-side folder per run. The renderer stops tone-mapping inside LuxCore: it saves the linear image of every job (`final.npz`) and tones previews, the final image and later re-tones with one NumPy function (automatic exposure with partial adaptation, then a filmic curve, then sRGB). Protocol v1 grows additively: a `tone` message and its `toned` answer, `frame.exposure_EV`, `done.exposure`. The exporter writes `lights.mesh[]` (light-source shapes), `lights.area[]` (the ceiling light) and the sky texture; the renderer turns them into LuxCore emitters and an `infinite` light; unlit materials become faint emitters whose colour is put back after toning. GPU Photo gets a Brightness row and a Ceiling lights checkbox, and refuses a renderer older than 0.2.0 with “update the renderer”.

**Tech Stack:** Python 3.13 + pyluxcore 2.10.1 + NumPy + Pillow (`render-core/.venv` in WSL, the installed renderer on Windows), pytest; Java 8 bytecode (JDK 11 toolchain), Gradle 9, JUnit 5; SH3D 7.6.1's `javaw.exe` and its SunFlow `PhotoRenderer` for Windows tests and references.

**Spec:** `docs/superpowers/specs/2026-11-18-phase2-visual-quality-design.md` (§1 items 1–3, §2 items 4–6, §3 goals 3–6 and 8, §6.2–6.5, §7 Plan 2, §8, §9 calls 4–6, 8, 9). Binding: `docs/protocol-v1.md`, `docs/scene-contract.md` (§5, §7, §8 with its calibration plan). Proposed criteria: `docs/requirements/review.md` §7 (UC-31, [AC-31-1], [AC-31-2], [TH-35], [TH-13c]). Carries: `docs/superpowers/plans/2026-11-19-phase2-plan1-backlog.md`.

**Status:** approved by Suhayb on 19 Nov 2026, including the rulings below. Execution: subagent-driven, on branch `phase2-plan2-look` in a worktree; merge into `main` only with Suhayb's OK. Before Task 1, record Plan 1's checklist go and the `rent-A9` numbers in `docs/phase2-log.md` if Suhayb has given them (they were still blank when this plan was approved).

## Measured while planning (19 Nov 2026, WSL, CPU, throwaway scripts, nothing in the repo)

- **Tone cost in NumPy** (luminance, log-average, filmic curve, sRGB, 8-bit): **0.035 s** at 1024 × 768, 0.19 s at 2048 × 1536, 0.69 s at 4096 × 3072. `np.save` / `np.load` of the linear image: 0.006 / 0.004 s at 1024 × 768.
- **pyluxcore and Pillow cannot read an EXR** (no reader in either API), so a re-tone cannot start from `final.exr`.
- **Mesh-light watts match sphere-light watts:** a one-sided emitting square of area A_REF with `emission.power` 60 W and `emission.efficency` 13.3 lights the floor 2 m below **3.98×** as much as a 60 W `sphere` light (4.0 is the expected ratio of a Lambertian emitter to an isotropic one of equal flux).
- **LuxCore applies a material's `emission.power` per mesh:** the same square cut into two meshes, each with the full power, doubled the light (**2.00×**); each with power × its share of the area gave **1.00×**.
- **Unlit:** LuxCore 2.10.1's `visibility.indirect.*.enable = false` did **not** stop a matte panel from lighting the floor next to it (25.02 vs 25.01 with the flags, 22.97 for a black panel). A black matte panel with `emission` = its colour at `emission.gain` 1e-4 lit the floor exactly as a black panel did (22.972 vs 22.971), and LuxCore's `EMISSION` output divided by the gain returned the colour exactly (0.899, 0.300, 0.100 for 0.9, 0.3, 0.1) under a `MATERIAL_ID_MASK` of coverage 1.0. Emission is one-sided: seen from the back the panel is black.
- **An environment light cannot be shown without lighting:** the same three flags on a `constantinfinite` light left the floor's light unchanged (0.800 with and without), so a sky texture LuxCore shows also lights the room.
- **SunFlow, read from the source** (`vendor/.../j3d/PhotoRenderer.java`, the SunFlow jar disassembled): material and light colours go in **raw**, not linearised (only PNG textures are), so SunFlow's hues and its mesh-vs-point balance differ from the contract's linear colours by design (16 Nov decision); the image is a hard clip and the sRGB curve, with no exposure. The sky texture (observer camera only, PR:218, 268) is background only: it does not light the scene; daylight indoors comes from an invisible sun sphere and an ambient-occlusion fill (PR:548–571). Its image is shifted **right** by `xOffset × width` with wrap-around (PR:280–283); the mirrored half is not wrapped (a black strip when `xOffset > 0`). Mapping, in frame C: −X is the image's horizontal centre, −Y is a quarter of the width, +Y three quarters, +Z the top row. At night SunFlow still shows the sky texture. A renderer object must not be reused across images (`init()` runs once). Unlit (`constant`) shows the raw colour through the sRGB curve, so it looks lighter than SH3D's own colour.

## Global Constraints

- pyluxcore **2.10.1** exactly; no new runtime dependency in `render-core` or the `.sh3p` (NumPy and Pillow are there already); plugin bytecode `--release 8`; `j3d` only in `sh3dgpu.exporter`.
- Protocol stays **v1**, additive only: client message `tone {job, exposure_EV}`; renderer message `toned {job, image, exposure_EV, message}`; `frame.exposure_EV`; `done.exposure {tonemap, auto_EV, exposure_EV}`. A well-formed `tone` gets a `toned` (or, for the running job, no answer), never an `error`; only a malformed one gets `bad-message` (R7). The client matches a `toned` to its request by `job`.
- Versions: `render-core` **0.2.0** (`pyproject.toml` and `sunroom_render/__init__.py`, equal, `test_protocol.py` checks); plugin **0.2.0** (`plugin/build.gradle.kts`), so the file becomes `Sunroom-0.2.0.sh3p`. The plugin needs renderer **0.2.0** or later.
- Bars only from config: thresholds from `config/thresholds.json`; the proposed [TH-35] (re-tone at 1024 × 768) goes into `checks` of `config/tunables.json` as `"retoneMax_s": 2`. `tunables.json` holds **numbers only** (the Gradle `flatten` step refuses anything else).
- Lamps keep real-bulb strength: `lightUnits.kPoint_W` stays 240; the sun and sky stay at gain 1; no light is scaled to match SunFlow's brightness (design §2 item 5, anti-goal). Absolute brightness is the tone step's job.
- A lamp-lit night render stays darker than the same home by day (design §2 item 6).
- AC-07-1 holds after every job; TH-04 keeps holding at 1024 × 768 Standard (the tone runs on every preview).
- Never change the open home: the ceiling checkbox, the brightness and the night variants work on the snapshot clone or on GPU Photo's own state. SH3D's getter is spelled `HomeEnvironment.getCeillingLightColor()` (vendor `HomeEnvironment.java:337`).
- Non-ASCII job and output folders keep working (`jöb Ω 1`, `Maison d'été`).
- Tests that prove a criterion are tagged and named with its id (AC-11-2, AC-11-3, AC-12-1, AC-12-3, AC-15-1, AC-15-3, AC-19-1, AC-20-1, and the proposed AC-31-1, AC-31-2); commits name the ids. UI text in `package.properties` as ASCII with `\uXXXX` escapes and no single quotes.
- No renders, golden homes or Suhayb's home in git. Comparison output goes under `%LOCALAPPDATA%\Sunroom\compare\`, never into `%LOCALAPPDATA%\Sunroom\jobs\`; Windows tests keep to `sunroom.jobs`.

## Review Focus

1. **The slider is dragged quickly, during a render and after it:** the previews follow without piling up messages, and after the drag the image matches the slider's last value (Task 4 test).
2. **The slider moves while the job finishes:** the final image is toned with an older value; the dialog notices and re-tones, so the image always matches the slider (Task 4 test).
3. **A re-tone of a job whose folder is gone** (pruned by keep-5, or deleted): the dialog says the image can no longer be adjusted and keeps showing it; nothing crashes, Save… still works (Tasks 3 and 4 tests).
4. **A lamp whose light-source shapes are several primitives, one of them fully transparent:** the lamp's whole power is spread by area, the transparent part lights the room but is not seen by the camera (Tasks 6 and 7 tests).
5. **An L-shaped room and a room whose outline crosses itself, with the ceiling light on:** the emitting area equals the room's floor area and the light is not doubled where the outline crosses (Task 8 tests).

## Rulings in this plan (Suhayb: check while reading)

- **Toning moves out of LuxCore into NumPy**, for previews, the final image and re-tones alike (one function, so previews and the final image look the same; 0.035 s at 1024 × 768). LuxCore keeps one identity pipeline for previews and one OIDN pipeline for the denoised linear image, so a job runs OIDN once instead of twice (about 1 s less at 1024 × 768).
- **The linear image is saved as `final.npz`** next to `final.exr` (same pixels; plus the unlit layers, Task 9), because nothing in the renderer can read an EXR back. A re-tone names the job folder and reads that file, so it works for any finished job of the session, in any dialog, even after the renderer restarted.
- **Automatic exposure:** scale `k = key / (L̄^a · L_ref^(1−a))`, where `L̄` is the log-average luminance of the image (unlit pixels left out), `a` the adaptation (1 = a night render as bright as day, 0 = one fixed exposure for all). Then the ACES filmic fit per channel (Narkowicz 2015), then sRGB encoding. `tone.key`, `tone.adaptation`, `tone.referenceLuminance`, `tone.luminanceFloor` in `tunables.json`; first values from Task 2's baseline, final ones from Task 11's calibration, which Suhayb judges.
- **`imagePipeline.tonemap`:** `"auto"` = automatic exposure + `exposure_EV` as an offset + filmic curve (the default); `"filmic"` = exposure `exposure_EV` + filmic curve; `"linear"` = exposure `exposure_EV`, clipped, no curve (for comparisons). The package JSON carries the brightness offset GPU Photo starts the job with.
- **Brightness control:** −3 to +3 EV in thirds of a stop, a value label (`+0.7 EV`), and **Auto** (back to 0). Kept per home for the SH3D session, never stored in the home.
- **Too-old renderer:** a hello with `renderer` older than 0.2.0 makes GPU Photo say “update the renderer” and keeps Render disabled (a 0.1.0 renderer would draw light-source shapes as matte and ignore the brightness).
- **Mesh lights** (G10, T2): a light-source shape of a lamp with power > 0 is an emitter (PR:776); one `lights.mesh[]` entry per (lamp node, glTF material), `power_W = K_POINT · P² · area / A_REF`; the renderer gives each primitive its share of the entry's power by area (LuxCore applies power per mesh). A fully transparent light-source shape is now an emitter the camera does not see (PR:1222), no longer skipped.
- **Ceiling light** (T3): one `lights.area[]` entry per closed outline of the room's area (a self-crossing outline gives several), power split by area, 0.01 m below the ceiling height computed as PR:313–345, facing down, one-sided, invisible to the camera. GPU Photo's **Ceiling lights** checkbox starts from the home's setting and changes only the export.
- **Unlit** (T11): a black matte surface that emits its colour at gain 1e-4 (so it lights nothing), with one shared material id; after toning, its pixels are replaced by its colour, `sRGB(EMISSION / 1e-4)`, weighted by the material-id coverage. Double-sided unlit primitives get a reversed copy so both faces show their colour. It shows SH3D's own colour exactly, a little darker than SunFlow's (raw colour through the sRGB curve).
- **Sky texture** (G11): by day it is the environment light (it lights the room through the windows, AC-12-3) at `sky.textureGain`; **at night it stays visible but dim**, at `sky.textureGain × sky.textureNightFactor` (first value 0.001), because LuxCore cannot show it without its light and a daytime photo lighting the room would make night look like day. The mirrored half wraps like the top half (no black strip, unlike SunFlow).
- **Calibration runs after the sky texture** (Task 11), so the tone values are set on the finished look. Ratios are compared after taking out the colour difference SunFlow has by design (raw colours, contract §8 linear ones): the expected GPU ratio is SunFlow's × `lin(c)/c` of the colours involved. A light ratio more than 10 % off corrects the constant that owns it (`aRef_m2` for mesh vs point, `kCeilingFactor` for ceiling vs point); `kPoint_W` never changes. Hue is checked against the contract's linear colour, with SunFlow's listed beside it.
- **Glass tint and volume calibration is not in this plan** (design §9 call 9 allowed it to slip): Phase 3.

---

### Task 1: SunFlow references and comparison packages, by script

**Files:**
- Create: `plugin/src/windowsTest/java/sh3dgpu/compare/ComparisonCases.java`, `plugin/src/windowsTest/java/sh3dgpu/compare/SunflowReference.java`, `plugin/src/windowsTest/java/sh3dgpu/compare/ComparisonWinTest.java`
- Modify: `.gitignore` (`golden/local-scenes.json`), `golden/README.md` (the local list), `plugin/tools/windows_test.sh` (pass `sunroom.compare`, default `%LOCALAPPDATA%\Sunroom\compare`)
- Test: `ComparisonWinTest` (tag `slow`)

**Interfaces:**
- Produces: `ComparisonCases.Case(String id, Path homeFile, String sha256, String variant /* "day" | "night" */, Boolean ceilingLights /* null: the home's own */)`; `ComparisonCases.all(Path goldenDir) -> List<Case>`: the `required` entries of `golden/scenes.json`, then every entry of the git-ignored `golden/local-scenes.json` (same entry shape, `file` an absolute Windows path), then `example7-night`, `modern-flat-night` and `modern-flat-ceiling-off` (the A/B pair of AC-19-1).
- Produces: `SunflowReference.render(Home clone, int width, int height, Path png) -> void`: a new renderer per image (SunFlow's `init()` runs once and keeps day settings), `AbstractPhotoRenderer.createInstance("com.eteks.sweethome3d.j3d.PhotoRenderer", clone, null, Quality.HIGH)`, `render(image, clone.getCamera(), null)`, `dispose()` in `finally`, PNG written through a temporary file (as `bench/BenchRender.java` does); throws when SH3D fell back to another renderer class.
- Produces: the image shape SH3D's photo panel uses for the lens (PhotoPanel:829–835): 1024 × 768, Fisheye 1024 × 1024, Spherical 1024 × 512, for both engines. Until Plan 3 a Fisheye or Spherical case compares a SunFlow lens image with a GPU pinhole one: its brightness is judged, not its framing.
- Produces: per case, under `<sunroom.compare>/sunflow/`: `<id>-<sha12>-<w>x<h>-<variant>-<ceiling>.png` and a `.json` beside it (home, sha256, camera, lens, time, ceiling, seconds); skipped when both exist (the cache). Under `sunroom.out/compare/<id>/`: the GPU package (`WinTestKit.export` of the same clone, preset `standard`, `imagePipeline.tonemap` `"auto"`).
- Night: on the clone's camera (`clone.getCamera()`, the one passed to `render`), 23:00 in the compass time zone on the home's own date, set as SH3D stores times (wall-clock fields in a UTC calendar, `Camera.convertTimeToTimeZone`, Camera:291–303); the case fails unless `Compass.getSunElevation(...)` is below −0.075 rad and the exported `sun.enabled` is false.
- Ceiling: the clone's `HomeEnvironment.setCeillingLightColor(on ? 0xD0D0D0 : 0)` (PhotoPanel:449), on the clone only.

- [ ] **Step 1:** Write `ComparisonWinTest.everyCaseHasASunflowReferenceAndAGpuPackage` (`@ParameterizedTest` over `ComparisonCases.all`, `@Tag("slow")`): reads the home (`HomeFileRecorder`, SHA-256 checked against the case), takes the snapshot clone on the EDT, applies the variant and the ceiling setting to the clone, renders the reference if not cached, exports the package; asserts the PNG is 1024 × 768 and not black, the package passes `PackageCheck`, the night variant exports `sun.enabled` false, and the home file's bytes are unchanged afterwards. Also `aSecondRunUsesTheCache`: running one case twice takes under 10 s the second time and leaves the PNG's modification time alone.
- [ ] **Step 2:** `plugin/tools/windows_test.sh --select ComparisonWinTest` → fails (classes missing).
- [ ] **Step 3:** Implement as the Interfaces say; `golden/README.md` gets a short “Local homes” section (the file's shape, never committed).
- [ ] **Step 4:** Run it → passes; record each reference's seconds for the log (expected 3–5 min each, eight cases).
- [ ] **Step 5:** Commit: `Render SunFlow references and comparison packages by script (UC-31, AC-11-3)`.

### Task 2: The linear image file and the side-by-side tool

**Files:**
- Modify: `render-core/sunroom_render/engine.py` (write `final.npz`; `_write_blank` writes a zero one)
- Create: `render-core/sunroom_render/linear_image.py`, `plugin/tools/compare.py`
- Test: `render-core/tests/test_linear_image.py`, `render-core/tests/test_engine.py`, `plugin/tools/test_compare.py` (run with `render-core/.venv/bin/pytest`)

**Interfaces:**
- Produces: `linear_image.LinearImage(radiance: np.ndarray /* (H, W, 3) float32, top row first */, unlit_mask: np.ndarray | None /* (H, W) */, unlit_colour: np.ndarray | None /* (H, W, 3) */, tonemap: str)`, `save(path: Path) -> None` (`np.savez`, uncompressed, through a temporary file and `os.replace`), `LinearImage.load(path: Path) -> LinearImage`.
- Produces: every job writes `<job>/final.npz` from the same pixels as `final.exr` (denoised when `final.exr` is); a stopped-before-rendering job writes zeros.
- Produces: `python plugin/tools/compare.py [--cases ID,...] [--preset standard]` (run with `render-core/.venv/bin/python`): reads `sunroom.out/compare/*/` packages (from `plugin/build/windows-out/compare/`), copies each to `%LOCALAPPDATA%\Sunroom\compare\<yyyyMMdd-HHmmss>\<id>\gpu\`, renders it with the installed renderer's CLI (one at a time), and writes per case `sunflow.png`, `gpu-fixed.png`, `gpu-auto.png` (the renderer's `final.png`) and in the run folder `index.html` (the three images side by side per case, with the numbers) and `report.json`.
- Produces: `compare.matched_ev(gpu_radiance, sunflow_rgb8) -> float`: log2 of mean `lin(SunFlow)` luminance over mean GPU luminance, over pixels where SunFlow is below 250 in every channel; `gpu-fixed.png` = sRGB of `clip(2^ev · radiance)`. `compare.patch_ratios(gpu_radiance, ev, sunflow_rgb8, grid=(4, 3)) -> list[list[float]]`: per cell, GPU luminance × 2^ev over SunFlow's linear luminance. Luminance = Rec. 709; `lin()` = the sRGB decode.
- Produces: `report.json` per case: `matchedEV`, `patchRatios`, `logAverageLuminance` (of the GPU radiance), `render_s`, `notes`.

- [ ] **Step 1: Write the failing tests:** `test_linear_image.py`: save then load round-trips every field bit for bit; `None` layers stay `None`; a reader never sees a half-written file (`save` over an existing file replaces it in one step). `test_engine.py::test_final_npz_holds_the_exr_pixels`: a CPU job's `final.npz` radiance has the image's shape and, without denoising, equals the film's `RGB` output flipped to top-first; a job stopped before rendering writes zeros of that shape. `test_compare.py`: `matched_ev` of a GPU image that is SunFlow's linear image × 4 is −2.0 ± 0.01; clipped SunFlow pixels are left out; `patch_ratios` of identical images are all 1.0.
- [ ] **Step 2:** `render-core/.venv/bin/pytest -q render-core/tests plugin/tools/test_compare.py` → the new tests fail.
- [ ] **Step 3:** Implement as the Interfaces say.
- [ ] **Step 4:** Run the tests → pass. Install the branch's renderer on Windows (`render-core/tools/install_windows.sh`), run `plugin/tools/windows_test.sh --select ComparisonWinTest`, then `render-core/.venv/bin/python plugin/tools/compare.py` → a run folder with eight cases. This is the **Phase 1 look baseline**: keep its path and each case's `logAverageLuminance` for Task 3 and the log.
- [ ] **Step 5:** Commit: `Save the linear image and compare GPU renders with SunFlow side by side (UC-31)`.

### Task 3: Exposure and tone in the renderer, and the re-tone message

**Files:**
- Create: `render-core/sunroom_render/tone.py`
- Modify: `render-core/sunroom_render/engine.py` (pipelines: `PREVIEW` = `TONEMAP_LINEAR` scale 1, `LINEAR` = `INTEL_OIDN` when denoising, no `FINAL`; previews and `final.png` through `tone.display`; `_phase1_limits` stops noting the image pipeline), `render-core/sunroom_render/protocol.py`, `render-core/sunroom_render/__init__.py` and `render-core/pyproject.toml` (0.2.0), `config/tunables.json` (`tone`, `checks.retoneMax_s`), `docs/protocol-v1.md` (§2, §3.3, §3.4, new §3.6 `toned`, new §5.4 `tone`, §7), `docs/scene-contract.md` (new §13 Image pipeline)
- Test: `render-core/tests/test_tone.py`, `render-core/tests/test_engine.py`, `render-core/tests/test_protocol.py`

**Interfaces:**
- Consumes: `LinearImage` (Task 2).
- Produces: `tone.auto_ev(radiance: np.ndarray, tunables: dict, exclude: np.ndarray | None = None) -> float` = log2 of `k` (ruling above); `L̄` = exp(mean(log(max(Y, tone.luminanceFloor)))) over pixels where `exclude` is below 0.5.
- Produces: `tone.display(image: LinearImage, exposure_ev: float, tunables: dict) -> tuple[np.ndarray, float]`: (8-bit sRGB, top row first; the automatic EV used, 0.0 unless `tonemap == "auto"`). Scale = 2^(auto_ev + exposure_ev) for `auto`, 2^exposure_ev otherwise; curve = `filmic` for `auto` and `filmic`, clip for `linear`; then `srgb_encode`, ×255, rounded. Task 9 adds the unlit composite here.
- Produces: `tone.filmic(x)` = `clip((x(2.51x + 0.03)) / (x(2.43x + 0.59) + 0.14), 0, 1)`; `tone.srgb_encode(x)` (the IEC 61966-2-1 curve).
- Produces: `config/tunables.json`: `"tone": {"key": 0.18, "adaptation": 0.8, "referenceLuminance": <median of the four golden day homes' logAverageLuminance from Task 2's baseline>, "luminanceFloor": 0.0001}`; `checks.retoneMax_s` 2.
- Produces: `RenderJob.set_exposure(exposure_ev: float) -> None` (thread-safe; the next preview and the final image use it). A job starts from the JSON's `imagePipeline.exposure_EV`.
- Produces: `frame.exposure_EV` (the value that preview used); `done.exposure = {"tonemap": str, "auto_EV": float, "exposure_EV": float}` (of `final.png`).
- Produces: `engine.retone(job: Path, exposure_ev: float, config: Config) -> dict`: loads `<job>/final.npz`, writes `<job>/final.png` (through `_save_png`), returns `{"type": "toned", "job": str, "image": str, "exposure_EV": float, "message": None}`; a missing or unreadable `final.npz`, or a `final.png` held open, gives `"image": None` and a one-line `message`. Never raises.
- Produces: protocol `tone {job, exposure_EV}`: `job` absolute, `exposure_EV` a number in −20…20 (else `bad-message`). When `job` is the running job's folder: `set_exposure`, no answer. Otherwise `retone` on the main thread and send its `toned`.

- [ ] **Step 1: Write the failing tests:** `test_tone.py`: `AC_31_1_highlights_are_not_clipped_flat`: a luminance ramp from 0.1× to 30× the key after exposure maps to strictly increasing 8-bit values with none at 255; `AC_31_1_night_is_darker_but_adapts_partly`: for uniform images of luminance L and L/100, with `adaptation` 0.8 the night `auto_ev` is `log2(100^0.8)` ± 0.01 above the day one; `exposure_ev` +1 doubles the scale before the curve (`display` with `tonemap` `linear` and a mid-grey image: 8-bit values match `srgb_encode(2·x)`); unlit-excluded pixels do not move `auto_ev`; `display` returns `auto_EV` 0.0 for `linear` and `filmic`. `test_engine.py`: `test_final_png_is_the_toned_final_npz`: `final.png` equals `tone.display(LinearImage.load(final.npz), done.exposure.exposure_EV)` byte for byte; `test_previews_and_frames_carry_the_exposure`: every frame has `exposure_EV` equal to the JSON's value, and after `set_exposure(1.0)` later frames carry 1.0 and `done.exposure.exposure_EV` is 1.0; `test_one_oidn_run_per_job` (denoising on: the film has two image pipelines, not three); `test_retone_rewrites_final_png_without_rendering` (no `RenderSession` created: monkeypatch `pyluxcore.RenderSession` to raise) and `test_retone_of_a_missing_folder_says_so` (`image` None, message names the folder). `test_protocol.py`: `tone` for the running job changes the next frames' `exposure_EV` and sends no `toned`; `tone` for a finished job's folder answers `toned` with the image; `tone` with a relative `job` or a non-number gets `bad-message`; hello's `renderer` is 0.2.0 and equals `pyproject.toml`'s version.
- [ ] **Step 2:** `render-core/.venv/bin/pytest -q render-core/tests` → the new tests fail.
- [ ] **Step 3:** Implement as the Interfaces say; module docstrings of `engine.py` and `protocol.py` updated (pipelines, toning, `tone`).
- [ ] **Step 4:** `render-core/.venv/bin/pytest -q render-core/tests` → all pass (TH-04 frame-gap tests included).
- [ ] **Step 5:** Update `docs/protocol-v1.md` (the messages above, with one example line each) and add contract §13 (the three tonemap modes, the formula, where the values live).
- [ ] **Step 6:** Commit: `Tone previews and final images in one place, and re-tone a finished job (AC-31-1, AC-31-2)`.

### Task 4: Brightness in GPU Photo, and “update the renderer”

**Files:**
- Modify: `plugin/src/main/java/sh3dgpu/sidecar/RendererMessages.java`, `Renderer.java`, `RenderHandle.java`, `RendererClient.java`; `plugin/src/main/java/sh3dgpu/exporter/ExportOptions.java` (`exposureEv`), `RenderJsonWriter.java` (`imagePipeline.exposure_EV` from the options), every `ExportOptions` construction site; `plugin/src/main/java/sh3dgpu/ui/GpuPhotoController.java`, `GpuPhotoDialog.java`, `ViewState.java`; `plugin/src/main/resources/sh3dgpu/plugin/package.properties`; `plugin/build.gradle.kts` (version 0.2.0)
- Create: `plugin/src/main/java/sh3dgpu/ui/ExposureMemory.java`, `plugin/src/main/java/sh3dgpu/sidecar/RendererVersion.java`
- Test: `RendererMessagesTest`, `RendererClientTest` (+ `FakeRenderer` scenario `tone`), `GpuPhotoControllerTest` (+ `ScriptedRenderer`), `RenderJsonWriterTest`, `RendererVersionTest`; Windows: `GpuPhotoWinTest`

**Interfaces:**
- Consumes: protocol `tone` / `toned`, `frame.exposure_EV`, `done.exposure` (Task 3).
- Produces: `RendererMessages.Toned(Path job, Path image /* null */, double exposureEv, String message /* null */)`; `Frame.exposureEv()` and `Done.exposureEv()` as `Double`, null when absent.
- Produces: `RenderHandle.tone(double exposureEv) -> void` (the running job; fire and forget); `Renderer.tone(Path job, double exposureEv) -> CompletableFuture<Toned>` (a finished job; completed by the next `toned` whose `job` equals it, so two dialogs can re-tone at once; a `toned` nobody waits for is logged and dropped; the future fails when the renderer exits). `ScriptedRenderer` and `WinTestKit.SpyRenderer` implement both.
- Produces: `RendererVersion.atLeast(String have, String need) -> boolean` (dotted numbers; an unparsable `have` is older). `GpuPhotoController.MIN_RENDERER = "0.2.0"`; an older hello sets `unavailable` to key `GPU_PHOTO.rendererTooOld` = `This renderer is version {0}; GPU Photo needs {1} or later. Update the renderer, then restart Sweet Home 3D.`
- Produces: `GpuPhotoController.setExposure(double ev) -> void` (clamped to −3…3, rounded to thirds): while a job runs, `handle.tone(ev)`; after a finished job, `renderer.tone(jobFolder, ev)` with **at most one re-tone outstanding**: a newer value waits and goes when the answer arrives (Review Focus 1); a `toned` image replaces the shown image; a `toned` without image sets the message key `GPU_PHOTO.retoneFailed` = `The finished image can no longer be adjusted: {0}` and keeps the image. On `done`, a `done.exposureEv` that differs from the controller's value starts a re-tone (Review Focus 2). The controller keeps the finished job's folder for this.
- Produces: `ExposureMemory.get(Home) -> double` / `put(Home, double)`: a weak-keyed session map; the controller reads it on open and writes it on every change; `ExportOptions.exposureEv` carries it into the next job's JSON.
- Produces: dialog row “Brightness:” under the preview: `JSlider brightness` (−9…9, value = EV × 3), `JLabel brightnessValue` (`{0} EV`, signed, one decimal), `JButton autoButton` (`Auto`, sets 0); keys `GPU_PHOTO.brightnessLabel` = `Brightness:`, `GPU_PHOTO.brightnessValue` = `{0} EV`, `GPU_PHOTO.auto` = `Auto`; enabled when an image is shown or a job runs. `ViewState` gains `double exposureEv` and `boolean exposureEnabled`.

- [ ] **Step 1: Write the failing tests:** `RendererVersionTest` (`0.2.0` ≥ `0.2.0`, `0.10.0` > `0.9.1`, `0.1.0` < `0.2.0`, `x` older); `RendererMessagesTest` (`toned` with and without image; frame and done with and without the new fields); `RendererClientTest.toneOfAFinishedJobCompletesWithToned` and `toneOfTheRunningJobIsSentWithoutWaiting` (`FakeRenderer` scenario `tone`); `GpuPhotoControllerTest`: `AC_31_2_movingTheSliderDuringARenderTonesTheRunningJob`, `AC_31_2_movingTheSliderAfterwardsRetonesTheFinishedImage` (the shown image becomes the `toned` PNG; Save writes that image), `aQuickDragSendsOneRetoneAtATimeAndEndsOnTheLastValue` (five values while one answer is pending → two `tone` calls, the second with the fifth value), `aSliderMovedAsTheJobFinishesIsAppliedToTheFinalImage`, `aRetoneOfAGoneFolderKeepsTheImageAndSaysSo`, `aRendererOlderThan020SaysUpdateAndDisablesRender`, `theBrightnessIsKeptForTheNextRenderOfTheSameHomeInTheSession` (`ExportOptions.exposureEv` of the next job; another `Home` starts at 0); `RenderJsonWriterTest`: `imagePipeline` is `{"tonemap":"auto","exposure_EV":<options>,"output":"sRGB"}`. Update the key-list tests' expectations by adding the keys to `Key`.
- [ ] **Step 2:** `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew test` → the new tests fail.
- [ ] **Step 3:** Implement as the Interfaces say; version 0.2.0 in `build.gradle.kts`.
- [ ] **Step 4:** Add `GpuPhotoWinTest.AC_31_2_aRetoneAt1024x768EndsWithinTH35` (real client, installed renderer, Example7 at 1024 × 768 Draft, then `setExposure(1.0)`: `toned` with an image within `checks.retoneMax_s`; the PNG differs from `final.png` before; metrics file `AC-31-2-retone`) and `aRenderer010IsRefused` (the scripted hello).
- [ ] **Step 5:** Install the branch's renderer; `./gradlew build` and `plugin/tools/windows_test.sh --select GpuPhotoWinTest` → pass. Commit: `Brighten or darken the GPU photo without rendering again; refuse a renderer older than 0.2.0 (AC-31-2)`.

### Task 5: Clean images: fireflies, the grid pattern, a speckle count

**Files:**
- Modify: `render-core/sunroom_render/engine.py` (`path.clamping.variance.maxvalue` from `render.radianceClamp`; the grid fix), `config/tunables.json` (`"render": {"radianceClamp": <chosen>}`, `checks.gridPeakMax`), `plugin/src/windowsTest/java/sh3dgpu/ui/GoldenRenderWinTest.java` (log `speckles` per home)
- Create: `plugin/src/testSupport/java/sh3dgpu/ImageMetrics.java`, `render-core/tools/clean_check.py`
- Test: `render-core/tests/test_engine.py`, `plugin/src/test/java/sh3dgpu/ImageMetricsTest.java`

**Interfaces:**
- Produces: `ImageMetrics.isolatedBrightPixels(BufferedImage image) -> int`: pixels whose Rec. 709 luma exceeds the median of their 3 × 3 neighbours by more than 96 of 255 (the 96 is the metric's definition, kept in its Javadoc, not a threshold). `GoldenRenderWinTest` logs it as `speckles` for each first render; no bar yet (design §6.5: proposed after the first measurements).
- Produces: `render-core/tools/clean_check.py PACKAGE... [--clamp V ...] [--sampler ...]`: renders each package with each setting on the Windows renderer and prints one JSON line per render: `speckles` (the same metric, in NumPy), `gridPeak` (the largest non-DC peak of the 2-D FFT of the luma of a flat region, relative to the mean), mean luminance of the brightest 1 % (to see clamping darken highlights).
- Produces: `render.radianceClamp` > 0 sets `path.clamping.variance.maxvalue`; 0 leaves clamping off.

- [ ] **Step 1: Reproduce the grid pattern.** `fixturegen.make_package(sun=False, width=320, height=240)` at Draft with denoising, on the Windows GPU (and on the WSL CPU): record `gridPeak` and save the PNGs. Then one change at a time, recording `gridPeak` and `speckles`: `sampler.type` `RANDOM` instead of `SOBOL`; denoising off; OIDN with `prefilter.enable` true; 64 samples. The cause is the change that removes the peak. If none does, stop and report the numbers to the controller (it brings them to Suhayb).
- [ ] **Step 2:** Write the failing tests: `ImageMetricsTest` (a grey image with three white single pixels → 3; a white 2 × 2 block → 0); `test_engine.py::test_clamp_comes_from_the_tunables` (the session's properties hold `path.clamping.variance.maxvalue` = the tunable; 0 leaves it unset); `test_engine.py::test_a_dim_draft_render_has_no_grid` (the fixture at night, 320 × 240, Draft on the CPU: `gridPeak` at most `checks.gridPeakMax`, set to twice the value the fix reached in Step 1, the measurement cited in the docstring).
- [ ] **Step 3:** Implement the metric, the clamp and the grid fix.
- [ ] **Step 4: Choose the clamp** with `clean_check.py` on the Modern Flat and Example7 packages of Task 1 at Standard, clamp values 0 (off), then 1000, 300, 100, 30 and 10 × `tone.referenceLuminance`: the largest value whose `speckles` is at most a tenth of the unclamped count, provided the brightest 1 % loses less than 10 % of its mean. Put it in `render.radianceClamp` (an absolute number); the table goes in the log.
- [ ] **Step 5:** `render-core/.venv/bin/pytest -q render-core/tests` and `./gradlew test` → pass. Commit: `Clamp fireflies, remove the grid pattern and count speckles (UC-20)`.

### Task 6: Mesh lights in the exporter (G10, T2)

**Files:**
- Modify: `plugin/src/main/java/sh3dgpu/exporter/ExtractedPrimitive.java` (`lightSource`), `SceneGraphWalker.java` (no skip of transparent emitters; the flag), `SceneExporter.java` (names passed only for a lamp with power > 0; collect entries in `primitive()`), `MaterialMapper.java` (`emissiveFactor`), `LightUnits.java`, `RenderJsonWriter.java` (`lights.mesh`)
- Create: `plugin/src/main/java/sh3dgpu/exporter/MeshLight.java`
- Test: `LightUnitsTest`, `MaterialMapperTest`, `RenderJsonWriterTest`; Windows: `SceneGraphWalkerWinTest` (the flag and the transparent emitter), `SceneExporterWinTest`

**Interfaces:**
- Produces: `ExtractedPrimitive.lightSource() -> boolean` (new last constructor argument; the old constructor delegates with false).
- Produces: `LightUnits.meshPower_W(float power, double area_m2) -> double` = `K_POINT · P² · area / A_REF`; `LightUnits.meshColor(float[] diffuseLinear, int homeLightColor) -> float[]` = `diffuse · homeLightColor(home)` per channel (contract §8).
- Produces: `MeshLight(String objectId, int node, int material, double area_m2, double power_W, float[] color, boolean visibleToCamera, double sh3dPower)`; one per (lamp node, glTF material) pair of light-source primitives; `area_m2` = the sum of their triangle areas in C; `visibleToCamera` false when the shape's transparency is 1. Power above 1 is capped as for points (`T1.clampedPowers` counted once per lamp).
- Produces: a light-source primitive's material carries `emissiveFactor` = `color / max(1, max channel)` (visual only; the renderer reads `lights.mesh`); `G10.lightSourceShapes` keeps counting; `G10.skippedInvisibleEmitters` goes (replaced by `G10.invisibleEmitters`).
- Produces: `RenderJsonWriter.write(...)` takes `List<MeshLight>` after the points; the JSON's `lights.mesh` entries per the schema (`objectId, node, material, area_m2, power_W, color, visibleToCamera, sh3dPower`).

- [ ] **Step 1: Write the failing tests:** `LightUnitsTest.AC_11_3_meshPowerIsKPointPSquaredTimesAreaOverARef` (P 0.5, A = A_REF → 60 W; 2·A_REF → 120 W); `AC_11_3_meshColourIsDiffuseTimesHomeLightColour`; `MaterialMapperTest.AC_11_2_aLightSourceMaterialIsEmissive`; `RenderJsonWriterTest.AC_10_1_meshLightsAreWrittenPerTheSchema` (replace the Phase 1 “no mesh lights” assertion); Windows `SceneExporterWinTest`: `AC_11_2_onlyTheListedLightSourceMaterialsEmit` (the catalogue lamp of `ModelLightTransformsWinTest.catalogLamp` with light-source material names: entries only for those materials, the lamp's total area equals the sum of the listed shapes' areas, no point light), `AC_11_1_aLampAtPowerZeroHasNoMeshLight`, and Review Focus 4 `aTransparentLightSourceShapeIsAnInvisibleEmitter` (a model with two light-source shapes, one at transparency 1: two entries, one with `visibleToCamera` false; total `power_W` = `meshPower_W(P, total area)`).
- [ ] **Step 2:** `./gradlew test` → the WSL tests fail; the Windows ones fail once `windowsTest` runs.
- [ ] **Step 3:** Implement as the Interfaces say; contract §12's lights bullet updated.
- [ ] **Step 4:** `./gradlew build windowsTest validateTestPackages` → passes (the schema already allows `lights.mesh`).
- [ ] **Step 5:** Commit: `Export light-source shapes as mesh lights (AC-11-2, AC-11-3, G10, T2)`.

### Task 7: Mesh lights in the renderer

**Files:**
- Modify: `render-core/sunroom_render/scene_loader.py` (`_add_mesh_lights`), `render-core/sunroom_render/materials.py` (emissive no longer forces matte; `emission_props`), `render-core/sunroom_render/engine.py` (`_phase1_limits` drops the mesh note)
- Test: `render-core/tests/test_scene_loader.py`, `render-core/tests/test_materials.py`, `render-core/tests/test_scene_cache.py`

**Interfaces:**
- Consumes: `lights.mesh[]` (Task 6), `Primitive.node`, `Primitive.material`.
- Produces: for each entry, the primitives with that `node` and `material` each get their own material `e<entry>_<primitive>`: the entry's glTF material mapped as usual, plus `emission` = `color`, `emission.power` = `power_W × primitive area / entry area`, `emission.efficency` = `lightUnits.luminousEfficacy_lm_per_W`, `emission.normalizebycolor` false; `scene.objects.o<i>.camerainvisible` true when `visibleToCamera` is false. An entry that matches no primitive gets a note `mesh light <objectId> has no geometry`.
- Produces: `SceneStats.mesh_lights: int`.

- [ ] **Step 1: Write the failing tests:** `test_scene_loader.py`: `AC_11_3_a_mesh_light_and_a_point_light_of_equal_watts_give_equal_flux` (a square emitter of area A_REF facing down at 2 m over a floor and, separately, a sphere light of the same `power_W` at its centre: floor irradiance right below in the ratio 4.0 ± 0.2, the planning measurement); `a_lamp_split_into_two_primitives_emits_the_same_as_one` (ratio 1.00 ± 0.03); `an_invisible_emitter_lights_the_floor_but_is_not_seen` (camera looking at it: its pixels are background; floor lit as with the visible one); `test_materials.py`: an emissive glTF material with roughness 0.3 maps to `glossy2` now. `test_scene_cache.py::test_every_render_key_build_scene_reads_is_fingerprinted`: wrap `render` in a dict subclass that records the top-level keys and the `lights` / `environment` sub-keys `build_scene` reads; each is inside the fingerprint's `render` part (Plan 1 backlog guard).
- [ ] **Step 2:** `render-core/.venv/bin/pytest -q render-core/tests` → the new tests fail.
- [ ] **Step 3:** Implement as the Interfaces say.
- [ ] **Step 4:** All pass. Commit: `Render mesh lights at the lamp's watts, spread by area (AC-11-2, AC-11-3)`.

### Task 8: The ceiling light (T3): exporter, renderer and checkbox

**Files:**
- Create: `plugin/src/main/java/sh3dgpu/exporter/CeilingLights.java`, `render-core/sunroom_render/polygons.py`
- Modify: `LightUnits.java` (`ceilingPower_W`, `ceilingColor`), `ExportOptions.java` (`ceilingLights`), `SceneExporter.java`, `RenderJsonWriter.java` (`lights.area`), every `ExportOptions` construction site; `GpuPhotoController.java` (`render(int, int, String, boolean ceilingLights)`), `GpuPhotoDialog.java` (`ceilingLightsBox` on the Quality row), `package.properties`; `render-core/sunroom_render/scene_loader.py` (`_add_area_lights`), `engine.py` (`_phase1_limits` drops the area note)
- Test: `CeilingLightsTest` (WSL, plain `Room` and `Level` objects), `LightUnitsTest`, `RenderJsonWriterTest`, `GpuPhotoControllerTest`; `render-core/tests/test_polygons.py`, `test_scene_loader.py`; Windows: `SceneExporterWinTest`, `GpuPhotoDialogWinTest`

**Interfaces:**
- Produces: `LightUnits.ceilingPower_W(double area_m2) -> double` = `K_CEILING · √area`; `LightUnits.ceilingColor(int ceilingLightColor, int homeLightColor) -> float[]` (contract §8).
- Produces: `CeilingLights.areaLights(Home home, List<Room> rooms) -> List<AreaLight>`; `AreaLight(String roomId, double[][] polygon, double power_W, float[] color)`: none when `getCeillingLightColor()` is 0; per room with `isCeilingVisible()` on a null or viewable-and-visible level: the ceiling height as PR:313–345 (copied with its line citation), each closed sub-path of `new Area(room shape)` as one polygon at that height − 1 cm, in C (`AxisConvention.toContract`), ordered counter-clockwise seen from below, power split by the sub-paths' areas. JSON: `kind "ceilingLight"`, `normal [0, 0, -1]`, `oneSided true`, `visibleToCamera false`.
- Produces: `ExportOptions.ceilingLights` (boolean); the exporter writes `lights.area` only when it is true. The dialog's `ceilingLightsBox` (key `GPU_PHOTO.ceilingLights` = `Ceiling lights`) starts from `getCeillingLightColor() > 0` (as PhotoPanel:440 reads it) and is passed to `render`; the home is never changed. A change of the box reloads the scene (it changes `lights`, design §9 call 2).
- Produces: `polygons.triangulate(points: np.ndarray /* (N, 3), planar */) -> np.ndarray /* (M, 3) indices */` (ear clipping in the polygon's plane; a concave outline works); `polygons.area(points) -> float`. The renderer defines one mesh per entry, emission as Task 7 (`power_W`, colour, efficacy, `normalizebycolor` false), facing `normal`, `camerainvisible` true.

- [ ] **Step 1: Write the failing tests:** `LightUnitsTest.AC_19_1_ceilingPowerIsKCeilingTimesRootArea` (9, 16, 36 m² → 3, 4, 6 × `kCeilingFactor · kPoint_W`, from the config: 29.5, 39.4, 59.1 W today); `CeilingLightsTest`: `AC_19_1_eachRoomWithAVisibleCeilingGetsOneLight`, `noLightWhenTheHomeCeilingColourIsZero`, `aRoomOnAHiddenLevelOrWithoutCeilingGetsNone`, `theLightSits1cmUnderTheCeilingOfItsLevel`, Review Focus 5 `anLShapedRoomGivesOnePolygonOfItsArea` and `aSelfCrossingOutlineGivesSeveralPolygonsWhosePowersAddUp`; `RenderJsonWriterTest.AC_10_1_areaLightsAreWrittenPerTheSchema`; `GpuPhotoControllerTest`: `AC_19_1_theCeilingBoxGoesIntoTheExportAndNeverIntoTheHome`. `test_polygons.py`: an L shape and a U shape triangulate to their area exactly; triangles all face the given normal. `test_scene_loader.py`: `AC_19_1_a_ceiling_light_lights_the_floor_and_is_not_seen` (camera looking up at it sees the ceiling, not the light; floor lit); `AC_19_1_power_follows_root_area` (rooms of 9 and 36 m²: floor irradiance at the centre in the ratio the √area law and the distance give, ± 5 %).
- [ ] **Step 2:** Run both suites → the new tests fail.
- [ ] **Step 3:** Implement as the Interfaces say.
- [ ] **Step 4:** Windows: `SceneExporterWinTest.AC_19_1_modernFlatExportsOneCeilingLightPerRoomWithACeiling` (golden Modern Flat, ceiling on: one entry per qualifying room, ids match its rooms; with the box off: none) and `GpuPhotoDialogWinTest.theCeilingBoxStartsFromTheHome`. `./gradlew build windowsTest validateTestPackages` and `pytest` → pass.
- [ ] **Step 5:** Commit: `Render the ceiling-light option as one soft light per room, with a GPU Photo checkbox (AC-19-1, T3)`.

### Task 9: Unlit materials (T11)

**Files:**
- Modify: `render-core/sunroom_render/materials.py` (unlit), `scene_loader.py` (reversed copy for double-sided unlit primitives), `engine.py` (film outputs `EMISSION` and `MATERIAL_ID_MASK` when the scene has unlit materials; `LinearImage.unlit_*` filled), `tone.py` (composite), `docs/scene-contract.md` §5 (renderer note as built)
- Test: `render-core/tests/test_materials.py`, `test_scene_loader.py`, `test_tone.py`, `test_engine.py`

**Interfaces:**
- Produces: `materials.UNLIT_ID = 4242`, `materials.UNLIT_GAIN = 1e-4`; an unlit material = `matte`, `kd` 0, `emission` = its colour, `emission.gain` = `UNLIT_GAIN` × 3, `id` = `UNLIT_ID`. `SceneStats.unlit: bool`.
- Produces: `LinearImage.unlit_mask` = the `MATERIAL_ID_MASK` output (id `UNLIT_ID`), `unlit_colour` = `EMISSION / UNLIT_GAIN` (top row first); `tone.display` returns `(1 − m) · toned + m · srgb_encode(clip(colour, 0, 1))`, and `auto_ev` leaves pixels with `m ≥ 0.5` out. Re-tones (Task 3) composite the same way.

- [ ] **Step 1: Write the failing tests:** `test_materials.py::AC_15_3_unlit_is_a_faint_emitter_with_the_shared_id`; `test_scene_loader.py`: `AC_15_3_unlit_shows_its_colour_whatever_the_light` (a panel of colour (0.9, 0.3, 0.1) in front of the camera, under a 30 W and a 240 W lamp and with the sun: after `tone.display` at offsets −1, 0, +1 EV its pixels are `srgb_encode(colour)` × 255 ± 2 in all cases); `AC_15_3_unlit_lights_nothing` (the floor next to the panel equals the floor next to a black panel within 1 %, the planning measurement); `a_double_sided_unlit_panel_shows_its_colour_from_behind`. `test_engine.py::test_final_npz_carries_the_unlit_layers_and_retone_keeps_them`.
- [ ] **Step 2:** `render-core/.venv/bin/pytest -q render-core/tests` → the new tests fail.
- [ ] **Step 3:** Implement as the Interfaces say; contract §5's renderer note says how unlit is built.
- [ ] **Step 4:** `render-core/.venv/bin/pytest -q render-core/tests` → all pass.
- [ ] **Step 5:** Commit: `Render unlit materials as their own colour, lighting nothing (AC-15-3, T11)`.

### Task 10: The sky texture (G11)

**Files:**
- Create: `plugin/src/main/java/sh3dgpu/exporter/SkyTexture.java`
- Modify: `SunSky.java` / `SunSkyInfo.java` (texture mode), `SceneExporter.java` (embed the built image), `RenderJsonWriter.java` (`sky.texture`), `config/tunables.json` (`"sky": {"textureGain": <measured>, "textureNightFactor": 0.001}`); `render-core/sunroom_render/scene_loader.py` (`_add_sky`: `infinite` light from the image plus the `sun`), `docs/scene-contract.md` §7
- Test: `SkyTextureTest`, `SunSkyTest`, `RenderJsonWriterTest`; `render-core/tests/test_scene_loader.py`; Windows: `SceneExporterWinTest`

**Interfaces:**
- Produces: `SkyTexture.equirect(BufferedImage sky, float xOffset) -> BufferedImage`: twice the sky image's height; the top half is the sky shifted **right** by `xOffset × width` with wrap-around (drawn at `W·xOffset` and `W·(xOffset − 1)`, PR:280–283, cited); the bottom half is the top half's vertical mirror, wrapped the same way (ruling: no black strip). `sky.mode` = `"texture"` for the observer camera with a sky texture, day or night (PR:218, 268), else as today. JSON `sky.texture = {image, xOffset, mirroredBelowHorizon: true, gain: sky.textureGain}`; the image embedded as PNG.
- Produces: renderer: `scene.lights.skytex.type` `infinite`, `file` the written image, `gamma` 2.2, `gain` = `sky.texture.gain` × 3 by day and × `sky.textureNightFactor` when `sun.enabled` is false (ruling), `transformation` such that, in frame C, −X sees the image's horizontal centre, −Y a quarter of its width, +Y three quarters, +Z its top row (SunFlow's mapping, PR:294–295 and `ImageBasedLight`); the `sun` light kept when `sun.enabled`, no `sky2`.
- Produces: `sky.textureGain`, measured in Step 4: the gain at which a white floor under the open sky gets the same light from the texture (golden Tiny Flat's sky image) as from `sky2` at sun elevation 45° (sun off in both, fixture-style CPU render). Task 11 may adjust it.

- [ ] **Step 1: Write the failing tests:** `SkyTextureTest`: an 8 × 4 image with one red column at x = 2 and `xOffset` 0.25 gives an 8 × 8 image whose red column is at x = 4 in the top half and in the bottom half, the bottom half the mirror of the top; with `xOffset` 0.75 the red column wraps to x = 0 in both halves and no column is black; `SunSkyTest`: observer camera + sky texture → mode `texture` by day and at night; top camera → `physical`. `test_scene_loader.py`: `AC_12_3_the_sky_image_faces_where_sunflow_puts_it` (an equirect red at its horizontal centre and green at a quarter of its width, on the horizon: a camera looking along −X sees red, along −Y green, along +X neither; the transformation the one that passes); `AC_12_3_no_seam_at_the_horizon` (a camera looking at the horizon: the rows just above and below differ by less than the rows ±10 px apart); `the_sun_stays_with_a_sky_texture`; `a_night_sky_texture_is_dim` (sun off: the floor gets `textureNightFactor` × the daytime light, ± 5 %).
- [ ] **Step 2:** Run both suites → fail. **Step 3:** Implement.
- [ ] **Step 4:** Measure `sky.textureGain` as the Interfaces say and put it in the tunables. Windows: `SceneExporterWinTest.AC_12_3_tinyFlatExportsItsSkyTexture` (golden Tiny Flat: mode `texture`, the image's size is 2 × the sky texture's height); all suites pass.
- [ ] **Step 5:** Commit: `Use the home's sky texture as the environment, the sun kept (AC-12-3, G11)`.

### Task 11: Calibration: lights against SunFlow, then the tone values

**Files:**
- Create: `plugin/src/windowsTest/java/sh3dgpu/compare/CalibrationScenes.java`
- Modify: `ComparisonCases.java` (calibration cases), `plugin/tools/compare.py` (`--calibration`: patches and the ratio table), `config/tunables.json` (`tone.*`; `lightUnits.aRef_m2` / `kCeilingFactor` only per the ruling), `docs/scene-contract.md` §8 (the table, the step-4 change: `K_POINT` is not fitted)

**Interfaces:**
- Produces: `CalibrationScenes.build() -> List<CalibrationCase>`, homes built in code from SH3D's `DefaultFurnitureCatalog` (as `ModelLightTransformsWinTest.catalogLamp`), saved under `<sunroom.compare>/calib/` (outside git): `calib-point-<P>-<colour>` (closed 4 × 4 × 2.5 m white room, the first catalogue light with one source and no light-source materials, P ∈ {0.25, 0.5, 1}, source colour white, red `0xFF0000`, warm `0xFFC080`), `calib-mesh-<P>` (the first catalogue light with light-source materials), `calib-ceiling-<9|16|36>` (no lamp, ceiling light on), `calib-mixed` (one of each at P 0.5); night, observer camera at (50, 50, 170) cm looking at the far corner; patches `floor` (under the lamp, or the room centre) and `wall` (far wall at 1.25 m), 24 × 24 px around their projections, written as `patches.json` beside each package.
- Produces: `compare.py --calibration`: per case the patch luminances of SunFlow (`lin()` of the 8-bit; a patch with any channel at 250 or more is clipped and left out, said in the table) and of the GPU (linear, `final.npz`), and the table rows of contract §8 step 5: P² law (P 1 vs 0.5 and 0.5 vs 0.25), mesh vs point, ceiling vs point and √area across 9/16/36 m², hue (r/g, b/g of the patches) per colour. Each row: SunFlow's ratio, the expected GPU ratio (SunFlow's × `lin(c)/c` of the colours involved: the light-source material's diffuse for a mesh lamp, the source colour for a point lamp, ruling), the GPU's, and the error. Hue rows compare the GPU's chroma with the contract's linear colour and list SunFlow's beside it.

- [ ] **Step 1:** Implement the scenes and `--calibration`; run `windows_test.sh --select ComparisonWinTest -Dsunroom.calibration=true` and `compare.py --calibration` with the branch's renderer installed.
- [ ] **Step 2: Lights.** Every ratio within 10 % of its expected value: done. A miss above 10 %: correct only the constant that owns it (ruling), re-run, and record before and after; a hue miss against the contract's colour is reported to the controller. `K_POINT` stays 240.
- [ ] **Step 3: Tone and sky.** With the eight comparison cases of Task 1 (`compare.py`, auto images): choose `tone.key`, `tone.adaptation` and `tone.referenceLuminance` so that (a) for the day cases the median ratio of GPU-auto to SunFlow mean display luminance is 0.9–1.1, (b) each night case's mean display luminance is 35–70 % of its home's day value, and (c) no window region of Tiny Flat or Example7 is a flat 255 in any channel over more than 1 % of the image. Then `sky.textureGain` (Tiny Flat and Example7 by day: the sky seen through the windows within 0.7–1.4 × SunFlow's display luminance there) and `sky.textureNightFactor` (Example7 at night: the sky visible but darker than the lamp-lit walls, and adding under 5 % to the room's mean). Record the values tried and the outcome.
- [ ] **Step 4:** `pytest` and `./gradlew test` still pass (the tone tests read the tunables). Write the table into contract §8 and the tone values into §13.
- [ ] **Step 5:** Commit: `Calibrate the lights against SunFlow and set the tone values (AC-11-3, AC-19-1, AC-31-1)`.

### Task 12: Criterion scenes: checker floor, sun shadow, denoising

**Files:**
- Modify: `plugin/src/windowsTest/java/sh3dgpu/ui/AlignmentWinTest.java`
- Create: `plugin/src/windowsTest/java/sh3dgpu/ui/SunShadowWinTest.java`, `render-core/tools/denoise_check.py`, `docs/requirements/review.md` §7 row for [TH-13c] (the measured value)
- Test: those

**Interfaces:**
- Consumes: `EdgeAlignment` (testSupport), `WinTestKit.export` / `render`.

- [ ] **Step 1:** `AlignmentWinTest.AC_15_1_aCheckerFloorAlignsWithThe3DView`: a room whose floor has a black-and-white checker `HomeTexture` (a PNG written in code; width 50 cm, angle 30°, x offset 0.3, y offset 0.1), observer camera as `testHome()`; p95 edge distance against SH3D's 3D view ≤ TH-09 (log p50/p95/p99/max).
- [ ] **Step 2:** `SunShadowWinTest.AC_12_1_theShadowPointsAwayFromTheSunWithinTH10`: ground only plus a 10 × 10 × 200 cm box at the origin; compass latitude 31.95, longitude 35.93, north 30°, a date and a time with the sun 30–50° high; top camera straight down (pitch π/2) above the box; render; find the shadow (ground pixels darker than half the ground's median) and fit its direction from the box's projected base (principal axis of the shadow pixels); compare with the horizontal direction of −`sun.direction` from the exported JSON; difference ≤ TH-10. Log both angles.
- [ ] **Step 3:** `denoise_check.py` (Windows renderer, Example7's comparison package): High denoised; High without denoising (`--no-denoise`, `done.times.denoise_s` 0 proves it can be turned off); a reference at 4 × High's samples, denoised. Print SSIM (luma, the `bench/lux/compare.py` formula) of each against the reference. Write the measured denoised SSIM and a proposed [TH-13c] (the measured value rounded down to 0.01) into `review.md` §7 (AC-20-1).
- [ ] **Step 4:** Run `windows_test.sh --select AlignmentWinTest`, `--select SunShadowWinTest` and `denoise_check.py` → pass, numbers recorded. Commit: `Prove the checker floor, the sun shadow and denoising (AC-15-1, AC-12-1, AC-20-1)`.

### Task 13: Golden runs, log, Suhayb's checklist, docs

**Files:**
- Modify: `docs/phase2-log.md` (Plan 2 section), `docs/decisions.md` (one row: the rulings and what was measured), `CLAUDE.md` (Commands: `ComparisonWinTest`, `compare.py`, `clean_check.py`, `denoise_check.py`, the plugin file `Sunroom-0.2.0.sh3p`, GPU Photo's Brightness and Ceiling lights), `docs/scene-contract.md` §12 (what the exporter writes now), `docs/requirements/review.md` §7 (AC-31 wording as built), `docs/superpowers/plans/2026-11-19-phase2-plan1-backlog.md` (mark resolved: version bump and “update the renderer”, the fingerprint guard)
- Create: `docs/superpowers/plans/2026-11-19-phase2-plan2-backlog.md`

- [ ] **Step 1:** With the branch's renderer installed: `./gradlew build windowsTest validateTestPackages`; `.venv/bin/python plugin/tools/m3_check.py` (TH-04's largest gap with toning, AC-07-1); `.venv/bin/python plugin/tools/m3_check.py --golden` (AC-40-1/2 still met, `speckles` per home); `windows_test.sh --select ComparisonWinTest` and `compare.py` → the final side-by-side folder of the eight cases. All exit 0; record the numbers.
- [ ] **Step 2:** `docs/phase2-log.md`, Plan 2 section: the planning measurements above, the Phase 1 baseline and final comparison folders (paths, not images), the grid cause and fix, the clamp table, the calibration table, the tone values, the re-tone time, TH-04's largest gap, AC-15-1/AC-12-1/AC-20-1 numbers, `speckles` before and after; a proposed bar for `speckles` in `review.md` §7 (design §6.5).
- [ ] **Step 3:** Suhayb's checklist at the end of the log, click by click, in CMD and PowerShell forms: close SH3D; **delete `Sunroom-0.1.0.sh3p`** from `%APPDATA%\eTeks\Sweet Home 3D\plugins` and copy `Sunroom-0.2.0.sh3p` in (two versions would both load); open the final comparison folder's `index.html` and judge each of the eight cases (pass: the GPU image at automatic exposure is a fair match in brightness; windows keep detail; night is darker than day but readable; no speckles or grid; Modern Flat with and without ceiling lights differ only by the rooms' soft light; no-go: any case he would not switch to); `rent-A9` in GPU Photo at Standard: Brightness to +1 EV and back while it renders (the preview follows), and after it ends (the image changes within about 2 s, no render); **Auto** returns to 0; Save… writes what is shown; close and reopen the dialog: the brightness is kept; tick **Ceiling lights** off and on and Render (the rooms lose and regain their soft light; a reload is expected); an old-renderer check is not his (automated). Go / no-go with his notes.
- [ ] **Step 4:** The backlog file lists what the tasks deferred and the carries still open.
- [ ] **Step 5:** Commit: `Log Plan 2's measurements and Suhayb's checklist (AC-31-1, AC-31-2, AC-11-3, AC-19-1, AC-12-3, AC-15-3)`.
