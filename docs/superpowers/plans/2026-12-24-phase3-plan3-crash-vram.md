# P3-3 Crash, VRAM and large homes Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every way a GPU job can outgrow the GPU or SH3D's memory, or a Stop can be slow, ends in a plain sentence
with SH3D up and the home unchanged: sizes that cannot fit refused as they are typed, oversized textures shrunk by the
renderer, jobs that cannot fit now refused before loading, Stop at 4096 × 3072 acted on within TH-05.

**Architecture:** The renderer (0.13.0) gains a pure module `vram_check.py`: a memory model fitted by a GPU spike, a
pre-scan of the package, a texture plan (halve the biggest first, floor 512 px) and the largest size that fits. The
engine checks each GPU job after the fingerprint and before its first status, refuses with `error too-large`, writes
planned textures halved, keys the kept scene on the plan, says `stopping` and `finishing`, and tells GPU from host out
of memory. The plugin (0.7.0) checks the size in both windows from hello's GPU memory and the packed tunables
(`ui/VramFit`), gives the client a stop deadline per status, shows the new sentences, holds images at display size and
saves from `final.png`.

**Tech Stack:** Python 3.13, pyluxcore 2.10, numpy, Pillow (renderer, pytest); Java 8 bytecode (`--release 8`, JDK 11
toolchain, Gradle on Temurin 21), Swing, SH3D 7.6.1 API, JUnit 5 (WSL `test`, Windows `windowsTest`).

**Spec:** `docs/superpowers/specs/2026-12-23-phase3-plan3-crash-vram-design.md` (approved 24 Dec 2026, commits
`df31c90` and `fa840ad`); parent `docs/superpowers/specs/2026-12-17-phase3-ship-locally-design.md` (§3 goal 3, R4).
Backlog BL-024, BL-025, BL-027, BL-028, BL-029, BL-030, BL-051. Criteria AC-07-1, AC-09-1, AC-09-2, AC-22-1; proposed
AC-09-3, AC-22-2 (`docs/requirements/review.md`). Thresholds TH-05 (2 s), TH-06 (2 s), TH-24 (8 GB).

**Status:** written 24 Dec 2026 from the approved design; approved by Suhayb on 24 Dec 2026 ("Start the plan");
executing. Execution: subagent-driven, on
branch `p3-3-crash-vram` in its own worktree; merge only on Suhayb's OK. **Task 1 is a stop point** (its criterion
below): no later task starts until its figures pass or Suhayb rules. **Rulings at the stop point (Suhayb, 24 Dec
2026):** the spike's fit over-asked by 565 to 665 MiB on every job at the card's own task count, all of it the reserve
share for cards that run twice the tasks (+464 MiB); he kept the margin (`reserveMB` 128, `reserveShare` 0.06). The
start-stop deadline lacked texture memory (LuxCore parses about 3.5 s per GiB of textures at once); he chose that the
renderer announces it: the first status carries `stopWithin_s` (Tasks 3, 5, 8, 9 below carry it).

## Global Constraints

- Branch `p3-3-crash-vram` in its own worktree (memory: sh3d worktree setup: symlink the 4 ignored dirs, own
  `render-core/.venv`, unlink before remove); merge only on Suhayb's OK.
- Never edit `vendor/`; cite it as `vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/...:LINE` (`grep -a`).
- SH3D model objects of the open home are read on the event thread only; heavy work off it. Java 8 API, no new
  library in the plugin; the renderer uses what it has (Pillow, numpy, pyluxcore).
- New Java files start with `// SPDX-License-Identifier: GPL-2.0-or-later` and `// Copyright (C) 2026 Suhayb. Part of
  Sunroom, a GPU photo renderer for Sweet Home 3D.`; new Python files with the header of the existing
  `render-core/sunroom_render/*.py`.
- Every sentence a user sees comes from `plugin/src/main/resources/sh3dgpu/plugin/package.properties`: ASCII with
  `\uXXXX` escapes, MessageFormat patterns with no single quotes, figures passed as text, each reader's keys in its
  `LABEL_KEYS` (checked both ways by `PackagePropertiesTest`). Plain, short words. Sizes in GB with one decimal
  (MiB / 1024, `Locale.ROOT`); every "MB" in code, logs and protocol is MiB, as `nvidia-smi` and `hello` report it.
- Thresholds only from `config/thresholds.json`; every new figure is a tunable in `config/tunables.json` with a record
  in `config/settings-ledger.json` whose source is the spike (`docs/audit/p3-3-vram-model.json`) or SH3D's own value;
  no scene-fitted value.
- **The home and the images:** a home whose textures fit, at a size that fits, renders exactly as before (no texture
  shrunk, the same LuxCore scene). The package on disk is never changed: the renderer shrinks only its own copy in
  `lux/`.
- No change to a user's drivers or system settings (CLAUDE.md rule 7): "Prefer No Sysmem Fallback" is Suhayb's
  checklist step on his own PC for BL-027's run only.
- Tests never write to the user's Sunroom folder, jobs or settings (`sunroom.out`, `sunroom.jobs`,
  `sunroom.settings`, `tmp_path`). One GPU job at a time on the machine; check `nvidia-smi` for other GPU users first
  (Suhayb games: if a game holds the GPU, or he asks to pause, stop at once).
- Versions: renderer **0.13.0** (Task 7), `GpuPhotoController.MIN_RENDERER` **"0.13.0"** (Task 9), plugin **0.7.0**
  and the gate check's preflight minimums 0.13.0 / 0.7.0 (Task 12).
- Fixed values: `memory.textureFloorPx` 512 (SH3D's `IMAGE_PREFERRED_MAX_SIZE`,
  `swing/ImportedTextureWizardStepsPanel.java:97`); GPU memory back within `checks.vramReturnAfter_s` (3 s) of
  `stopping`, to within `checks.vramReturnToleranceMB` (100); the client's stop deadlines times
  `client.slowPcMargin` 4; the spike's stop criterion: a grid job under-predicted, or over-predicted by more than
  max(512 MB, 10 % of its need) (tripped by the reserve share alone on 24 Dec 2026; Suhayb kept the margin).
- Commands:
  - renderer tests: `render-core/.venv/bin/pytest -q -p no:cacheprovider render-core/tests plugin/tools`
    (one file: add its path; one test: `-k NAME`, never `--deselect` from the repo root);
  - plugin unit tests: `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew test --tests 'CLASS'`;
  - full plugin build: `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew build`;
  - Windows tests: `plugin/tools/windows_test.sh --select CLASS [--timeout S] [-Dname=value]`;
  - installed renderer's Python: `A=$(cmd.exe /c 'echo %LOCALAPPDATA%' 2>/dev/null); R="$(wslpath -u
    "${A%$'\r'}")/Sunroom/renderer"`, then `"$R/python/python.exe" "$(wslpath -w SCRIPT)" ...`.
- Commit messages name the AC or BL ids they serve and end with
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. **`nvidia-smi` missing or not answering** (a driver install without it on PATH, a hung driver). Expected: the
   check uses `memory.assumedInUseMB`, the job still renders or is refused with figures, nothing waits past
   `devices._NVIDIA_SMI_TIMEOUT_S`. Pinned by Task 3's `test_free_memory_without_nvidia_smi_uses_the_assumed_figure`
   and Task 5's `test_a_gpu_job_without_nvidia_smi_is_checked_on_the_assumed_figure`.
2. **Textures of every kind a home can hold** (grey, grey with alpha, RGBA, 16-bit PNG, CMYK JPEG, an image whose
   header cannot be read). Expected: the pre-scan counts each at its stored size or more, an unreadable one is left
   out as the build leaves it out, and a shrunk one is still readable at the right size and mode. Pinned by Task 3's
   `test_the_prescan_counts_each_image_mode` and Task 4's `test_AC_22_1_each_image_mode_shrinks_readably`.
3. **Odd proportions and extreme sides** (10230 × 7670, 16384 × 16384, 16000 × 40, a Spherical 2:1). Expected: the
   named size keeps the proportions to a pixel, is never 0 wide or high, and itself fits. Pinned by the shared vectors
   of Task 3's `test_largest_fitting_vectors` and Task 11's `largestFittingMatchesTheRenderersVectors`.
4. **Stop at the instant a job reaches its halt** (the stop crosses `finishing` on the pipe). Expected: the job ends
   `done`, not stopped, with its denoised image; the client never kills it. Pinned by Task 6's
   `test_a_stop_after_finishing_is_ignored` and Task 9's `aStopThatCrossesFinishingIsNeverKilled`.
5. **GPU Photo closed during `finishing`, then opened again at once and Render pressed.** Expected: the closing does
   not wait; the new window says the renderer is busy until the old job's `done`, then renders; nothing is killed.
   Pinned by Task 10's `closingDuringFinishingDoesNotWaitAndTheNextRenderWaitsItsTurn`.

---

### Task 1: The VRAM and timing spike (stop point)

**Files:**
- Create: `render-core/tools/vram_spike.py`, `render-core/tests/test_vram_spike.py`,
  `docs/audit/p3-3-vram-model.json`
- Modify: `docs/phase3-log.md` (a section "P3-3: the VRAM spike", decisions D1 to D6)

**Interfaces:**
- Produces: the figures Tasks 2, 3, 5, 6 and 9 use, recorded as D1 to D6 in `docs/phase3-log.md` and in
  `docs/audit/p3-3-vram-model.json` (`{"grid": [...], "fit": {...}, "misses": [...], "timings": {...}}`):
  - D1 the model: `baseMB`, `filmBytesPerPixel` for each of `plain` (the six outputs every job reads and the PREVIEW
    pipeline), `denoise` (AVG_SHADING_NORMAL and the LINEAR pipeline), `unlit`, `sky`, `behindGlass`, `glass`;
    `bytesPerTriangle`; `buildTriangleFactor` (LuxCore's triangle count over the glTF's, the largest of the golden
    homes: reversed copies, ground tiles, glows, bulbs); `reserveMB`; `reserveShare`; `assumedInUseMB`.
  - D2 texture bytes per texel by Pillow mode (`L`, `LA`, `RGB`, `RGBA`, `I;16`, `CMYK` JPEG), checked against
    LuxCore's logged "ImageMaps buffer size".
  - D3 whether `RenderSession.Stop()` alone gives the GPU memory back (order A: write as today after `Stop()`, then
    close) or only closing the session does (order B: copy the film outputs, save `final.exr`, close, then write).
  - D4 each step of a preview write (each output read, the tone, the PNG), of the stopped write and of the finished
    write, at 4096 × 3072 and at the largest size the D1 model allows on the RTX 3070 Ti; and the time of `Stop()`.
  - D5 the uninterruptible stretches before rendering on Alps Hotel and the hog (`parse_package`, LuxCore's `Parse`,
    the sky view, the mirror view, a warm `Start()`), against package MB and megapixels: fits for
    `client.startStopBase_s`, `client.startStopPerMB_s`, `client.startStopPerMP_s`, `client.finishBase_s`,
    `client.finishPerMP_s` (before the margin of 4), and `client.startStopPerTextureGB_s` (LuxCore's `Parse` seconds
    per GiB of decoded textures, measured at four or more texture totals; added at the stop point, 24 Dec 2026).
  - D6 the renderer's own GPU memory between jobs (in use at hello minus in use before LuxCore started, and again
    after each job), for "other programs" (Task 5).

- [ ] **Step 1: Write the failing tests of the fit** (`render-core/tests/test_vram_spike.py`, pure, no LuxCore)

```python
def test_fit_recovers_known_figures():
    grid = synthetic_grid(base=900, film={"plain": 60, "denoise": 12, "glass": 4}, per_triangle=180, noise_mb=0)
    fit = vram_spike.fit(grid, total_mb=8192)
    assert fit["baseMB"] == pytest.approx(900, abs=1)
    assert fit["filmBytesPerPixel"]["plain"] == pytest.approx(60, rel=0.01)
    assert fit["bytesPerTriangle"] == pytest.approx(180, rel=0.01)

def test_the_reserve_makes_every_prediction_cover_its_measurement():
    fit = vram_spike.fit(synthetic_grid(noise_mb=150), total_mb=8192)
    assert all(row["predictedMB"] >= row["measuredMB"] for row in fit["rows"])
    assert fit["reserveMB"] % 64 == 0

def test_the_stop_criterion_names_each_miss():
    rows = [{"job": "a", "predictedMB": 1000, "measuredMB": 1100},    # under
            {"job": "b", "predictedMB": 9000, "measuredMB": 6000},    # over by more than max(512, 10 %)
            {"job": "c", "predictedMB": 1400, "measuredMB": 1000}]    # over by 400: within 512
    assert [m["job"] for m in vram_spike.misses(rows)] == ["a", "b"]
```

- [ ] **Step 2: Run them to see them fail**

Run: `render-core/.venv/bin/pytest -q -p no:cacheprovider render-core/tests/test_vram_spike.py`
Expected: FAIL, `ModuleNotFoundError: vram_spike` (the tools folder is put on `sys.path` as `test_bounce_room.py` does).

- [ ] **Step 3: Write `render-core/tools/vram_spike.py`**

Subcommands, each `--help`-documented:
- `measure --packages DIR... --out FOLDER [--sizes 1024x768,2048x1536,4096x3072,WxH] [--tasks auto,double]` runs in
  the installed renderer's Python on Windows, one GPU job at a time: for each package and each output set it builds
  the scene with `scene_loader.build_scene` (once per package), sets the film outputs with `engine.film_outputs` and
  the flags of that set, reads `devices.vram_used_mb()` just before `RenderSession` is created, renders 16 samples,
  samples the peak every 0.1 s, closes the session, waits for the memory to come back, and appends one row
  (`job`, `package`, `outputs`, `width`, `height`, `triangles` from LuxCore's log, `textureBytes`, `beforeMB`,
  `peakMB`, `measuredMB` = peak − before, LuxCore's logged buffer sizes, `idleMB`). `double` sets
  `opencl.task.count` to twice LuxCore's logged automatic count (verify the property name in the `.so` first:
  `strings` on `pyluxcore*.pyd | grep -i task.count`). Texture points come from `make_vram_hog.make_package` with
  4, 8 and 16 textures of 4096² and of each Pillow mode of D2. It also times D3 to D6 at the sizes named.
- `fit RUN --out FILE` (pure, WSL): least squares with non-negative terms per D1, `reserveShare` = (base at
  `double` − base at `auto`) / the reference GPU's total MiB rounded up to 0.01, `reserveMB` the smallest multiple of
  64 that leaves no row under-predicted, `misses(rows)` per the stop criterion; writes the JSON of the Interfaces
  block and prints the proposed `memory` block; exit 3 when `misses` is not empty.

- [ ] **Step 4: Run the fit tests**

Run: `render-core/.venv/bin/pytest -q -p no:cacheprovider render-core/tests/test_vram_spike.py`
Expected: PASS.

- [ ] **Step 5: Measure on the GPU**

Check `nvidia-smi` shows no other GPU user. Packages: the fixture room (`render-core/tests/fixturegen.py`), the four
required golden homes exported by `.venv/bin/python plugin/tools/m2_check.py` (`plugin/build/windows-out/golden/<id>/`),
a mirror home of the comparison cases (its mirror pass's peak recorded too), and the hog's smaller packages, copied
under `%LOCALAPPDATA%\Sunroom\compare\p3-3-spike-<time>\` (never `jobs\`). Then
`render-core/.venv/bin/python render-core/tools/vram_spike.py fit <run>/rows.json --out docs/audit/p3-3-vram-model.json`.
Expected: exit 0 and the D1 to D6 figures; the largest-size timings of D4 with `Stop()` under TH-05 − 0.2 s.

- [ ] **Step 6: The stop point**

When `fit` exits 3, when the mirror pass peaks above its main job, or when `Stop()` at the largest size takes more
than TH-05 − 0.2 s: stop, write the misses into `docs/phase3-log.md`, and bring them to Suhayb. No later task starts
until he rules. Otherwise record D1 to D6 and go on.

- [ ] **Step 7: Commit**

```bash
git add render-core/tools/vram_spike.py render-core/tests/test_vram_spike.py docs/audit/p3-3-vram-model.json docs/phase3-log.md
git commit -m "P3-3 Task 1: VRAM and timing spike, the memory model's fit (AC-09-2, AC-07-1, BL-024)"
```

### Task 2: The figures as tunables, with their sources

**Files:**
- Modify: `config/tunables.json`, `config/settings-ledger.json`, `docs/decisions.md`
- Test: `render-core/tests/test_config.py`, `plugin/src/test/java/sh3dgpu/exporter/ExportConfigTest.java` (unchanged: it
  checks every packed value against the JSON)

**Interfaces:**
- Consumes: D1, D5 of Task 1.
- Produces: `memory` = `{"baseMB", "filmBytesPerPixel": {"plain", "denoise", "unlit", "sky", "behindGlass", "glass"},
  "bytesPerTriangle", "buildTriangleFactor", "reserveMB", "reserveShare", "textureFloorPx": 512, "assumedInUseMB",
  "freeRoundMB": 256, "textureBytesPerTexel": {Pillow mode: bytes, D2's table}}` (`reserveMB` 128 and
  `reserveShare` 0.06 as fitted: Suhayb kept the margin, 24 Dec 2026); `client` gains `startStopBase_s`,
  `startStopPerMB_s`, `startStopPerMP_s`, `startStopPerTextureGB_s`, `finishBase_s`, `finishPerMP_s`, `slowPcMargin` 4. The plugin reads them as `config.tunable("memory.filmBytesPerPixel.plain")`.

- [ ] **Step 1: Write the failing test** `test_the_memory_block_holds_the_spikes_figures` in `test_config.py`: every
  key above present, numbers above 0 (`reserveShare` ≥ 0), `textureFloorPx == 512`, `slowPcMargin == 4`, and each
  figure equal to `docs/audit/p3-3-vram-model.json`'s `fit`.
- [ ] **Step 2: Run it:** `render-core/.venv/bin/pytest -q -p no:cacheprovider render-core/tests/test_config.py -k memory`
  → FAIL (`KeyError: 'memory'`).
- [ ] **Step 3: Add the figures**; one ledger record `memory` (group 5, source the spike file and D1 to D6;
  `textureFloorPx`'s source SH3D's `IMAGE_PREFERRED_MAX_SIZE`; `freeRoundMB` "plan stability, spec §5.5") and the
  `client` record's source extended (D5 and the margin of 4: "PCs slower than the reference"); two `docs/decisions.md`
  rows (the model and its fit; the deadlines and the margin).
- [ ] **Step 4: Verify:** the test above PASS; `python3 plugin/tools/settings_ledger.py` prints nothing; `cd plugin &&
  JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew test --tests 'ExportConfigTest' checkSettingsLedger` PASS.
- [ ] **Step 5: Commit** `config/ docs/decisions.md render-core/tests/test_config.py` — "P3-3 Task 2: the memory model
  and stop deadlines as tunables, with the spike as source (AC-09-2, AC-07-1)".

### Task 3: `vram_check`: the model, the pre-scan, the plan, the size that fits

**Files:**
- Create: `render-core/sunroom_render/vram_check.py`, `render-core/tests/test_vram_check.py`

**Interfaces:**
- Consumes: the `memory` block (Task 2); `contract.RawPackage`; `glb.split_chunks`.
- Produces (all pure, no LuxCore):
  - `OUTPUT_KINDS = ("plain", "denoise", "unlit", "sky", "behindGlass", "glass")`; `MIB = 1 << 20`.
  - `@dataclass(frozen=True) class MemoryModel` with `base_mb`, `film_bpp: dict[str, float]`,
    `bytes_per_triangle`, `build_triangle_factor`, `reserve_mb`, `reserve_share`, `texture_floor_px: int`,
    `assumed_in_use_mb: int`, `free_round_mb: int`, `texture_bytes_per_texel: dict[str, float]`; `MemoryModel.of(tunables: dict) -> MemoryModel`;
    `reserve(total_mb: float) -> float` = `reserve_mb + reserve_share * total_mb`.
  - `@dataclass(frozen=True) class TextureInfo(index: int, width: int, height: int, bytes_per_texel: float)` (from
    `memory.textureBytesPerTexel` by the image's Pillow mode; a mode not in the table counts 4) with `size_at(halvings: int) -> tuple[int, int]` (each side `max(1, side >> halvings)`)
    and `bytes_at(halvings: int) -> int`.
  - `@dataclass(frozen=True) class PackageScan(outputs: frozenset[str], triangles: int, textures: tuple[TextureInfo, ...],
    sky_bytes: int)`; `scan_package(raw: RawPackage, denoise: bool) -> PackageScan`.
  - `@dataclass(frozen=True) class TexturePlan(halvings: tuple[tuple[int, int], ...])` (texture index, times halved;
    sorted by index); `NOTHING_SHRUNK = TexturePlan(())`; `halved(index) -> int`;
    `reduced(scan) -> dict | None` = `{"count", "of", "largestFrom", "largestTo", "savedMB"}` (longer sides of the
    planned texture with the largest original longer side; `savedMB` rounded to an int), None for `NOTHING_SHRUNK`.
  - `texture_plan(textures, budget_bytes: float, floor_px: int) -> TexturePlan | None` (None: no fit with every
    texture at its floor).
  - `largest_fitting(width, height, fixed_mb, bytes_per_pixel, budget_mb) -> tuple[int, int] | None`.
  - `@dataclass(frozen=True) class Check(plan: TexturePlan | None, need_mb: float, predicted_mb: float, free_mb: float,
    others_mb: float, fits: tuple[int, int] | None)`; `refused` property = `plan is None`;
    `check(model, scan, width, height, total_mb, used_mb: int | None, own_mb: int, free_mb: int | None = None) ->
    Check` (`free_mb`: `nvidia-smi`'s `memory.free`, which leaves out the driver's reserved memory, ruling R9).
  - `stop_within_s(tunables: dict, package_mb: float, width: int, height: int, texture_bytes: float) -> float` =
    `client.startStopBase_s + startStopPerMB_s × package MB + startStopPerMP_s × megapixels +
    startStopPerTextureGB_s × texture GiB` (no margin: the client applies it).

- [ ] **Step 1: Write the failing tests** (synthetic model `M`: base 600, film plain 64, denoise 16, the other kinds
  8, 100 bytes a triangle, factor 1.5, reserve 256 + 0.05 of the total, floor 512, assumed in use 1500, round 256)

```python
@pytest.mark.parametrize("size, expected", [
    ((8192, 6144), (7280, 5460)), ((16384, 8192), (8912, 4456)), ((10230, 7670), (7280, 5458)),
    ((16384, 16384), (6304, 6304)), ((4096, 3072), (4096, 3072)), ((16000, 40), (16000, 40))])
def test_largest_fitting_vectors(size, expected):        # the same vectors as Task 11's Java test
    assert vram_check.largest_fitting(*size, fixed_mb=600, bytes_per_pixel=80, budget_mb=3635.2) == expected

def test_nothing_fits_when_the_fixed_part_fills_the_budget():
    assert vram_check.largest_fitting(1024, 768, fixed_mb=600, bytes_per_pixel=80, budget_mb=600) is None

def test_the_plan_halves_the_biggest_first():
    a, b, c = tex(0, 8192, 8192, 3), tex(1, 4096, 4096, 4), tex(2, 2048, 2048, 3)    # 192, 64 and 12 MiB
    assert vram_check.texture_plan((a, b, c), 100 * MIB, 512).halvings == ((0, 1), (1, 1))

def test_ties_go_by_index_and_the_floor_holds():
    two = (tex(0, 1024, 1024, 3), tex(1, 1024, 1024, 3))
    assert vram_check.texture_plan(two, 4 * MIB, 512).halvings == ((0, 1),)
    assert vram_check.texture_plan(two, 1 * MIB, 512) is None      # 512 px each is 1.5 MiB: below the floor no more

def test_a_plan_is_the_same_for_the_same_inputs(): ...            # two calls, equal plans and keys
def test_free_memory_is_nvidia_smis_free_when_given(): ...         # free_mb=3000 -> free 2816 whatever used says
def test_stop_within_adds_each_term(): ...                         # given figures: base + MB + MP + texture GiB terms
def test_free_memory_without_nvidia_smi_uses_the_assumed_figure():
    result = vram_check.check(M, scan_of(textures=()), 1024, 768, total_mb=8192, used_mb=None, own_mb=0)
    assert result.free_mb == (8192 - 1500) // 256 * 256
def test_AC_09_2_a_job_that_cannot_fit_is_refused_with_a_size_that_would():
    result = vram_check.check(M, scan_of(textures=()), 8192, 6144, total_mb=4096, used_mb=0, own_mb=0)
    assert result.refused and result.fits == (7280, 5460) and result.need_mb > result.free_mb
def test_the_prescan_counts_each_image_mode(): ...  # L 1x1, LA 2x1, RGB 3x1, RGBA 4x1, I;16 1x2, CMYK JPEG at D2's
def test_the_prescan_reads_every_output_a_job_can_read(): ...  # unlit, glass, window glass -> glass, day sky picture
                                                               # -> sky, + a lamp that is on -> behindGlass, denoise
def test_an_unreadable_texture_is_left_out(): ...
def test_the_sky_picture_is_never_in_the_plan_even_when_a_material_shares_its_image(): ...
```

- [ ] **Step 2: Run:** `render-core/.venv/bin/pytest -q -p no:cacheprovider render-core/tests/test_vram_check.py` → FAIL
  (no module).
- [ ] **Step 3: Implement `vram_check.py`.** `largest_fitting`: the size itself when it fits; else
  `s = sqrt((budget_mb - fixed_mb) * MIB / bytes_per_pixel / (width * height))`, `step = 8 if width >= 64 else 1`,
  `w = floor(width * s / step) * step`, then the first `w` (going down by `step`) whose `h = w * height // width` is at
  least 1 and fits; None when `budget_mb <= fixed_mb`. `fits` means `fixed_mb + bytes_per_pixel * w * h / MIB <=
  budget_mb`. `check`: `used = assumed_in_use_mb` when `used_mb` is None; `free = (free_mb if given, else total -
  used) // free_round_mb * free_round_mb`; `budget = free - reserve(total)`; textures get `budget - base - film - geometry - sky` (geometry =
  `triangles * build_triangle_factor * bytes_per_triangle`); `need_mb` = prediction (textures at the plan, or at
  their floor when refused) + reserve; `others = max(0, used - own_mb)`; `fits` = `largest_fitting` with textures at
  their floor, only when refused. The pre-scan reads the glTF JSON from `split_chunks(raw.glb)`, triangle counts from
  the index accessors' `count // 3` (or POSITION's for non-indexed), image headers by `Image.open` without `load()`,
  every texture index once (as `_write_textures` writes one file per index), and the sky picture's bytes apart;
  "a lamp that is on" is a `lights.point` entry that `scene_loader._add_point_lights` would count.
- [ ] **Step 4: Run** the file → PASS.
- [ ] **Step 5: Commit** — "P3-3 Task 3: vram_check, the model, pre-scan, texture plan and fitting size (AC-09-2,
  AC-09-3, AC-22-1)".

### Task 4: Shrinking a planned texture while the scene is built

**Files:**
- Modify: `render-core/sunroom_render/scene_loader.py` (`build_scene`, `_write_textures`)
- Test: `render-core/tests/test_scene_loader.py`

**Interfaces:**
- Consumes: `vram_check.TexturePlan`, `NOTHING_SHRUNK`.
- Produces: `build_scene(pkg, work, config, should_stop=..., light_groups=False, sky_light="picture",
  texture_plan: TexturePlan = NOTHING_SHRUNK)`; each shrink adds one `log_notes` line
  `texture {index} ({name}): {w}x{h} -> {w2}x{h2}, {saved:.1f} MB saved` (name: the glTF image's `name`, else
  `image {source}`).

- [ ] **Step 1: Write the failing tests:** `test_AC_22_2_an_unplanned_texture_is_written_byte_for_byte` (the file in
  `lux/` equals the glb's image bytes, with and without a plan naming another index);
  `test_AC_22_1_a_planned_texture_is_halved_and_logged` (2048² RGB halved twice → a 512² PNG, its `log_notes` line);
  `test_AC_22_1_each_image_mode_shrinks_readably` (L, LA, RGBA, I;16 PNG and a CMYK JPEG: halved once, Pillow reads
  the file at half size in the same mode); `test_the_texel_peak_is_measured_on_the_full_image` (a 1-texel bright dot
  that halving averages away still sets the peak).
- [ ] **Step 2: Run** `-k "planned or unplanned or texel_peak or image_mode"` on `test_scene_loader.py` → FAIL
  (`texture_plan` unexpected).
- [ ] **Step 3: Implement.** A planned texture is decoded, `Image.reduce(2 ** n)` (area average), saved as
  `texture_{index}.png` losslessly (16-bit kept, CMYK converted to RGB first); the peak comes from the full image as
  today; an unplanned one is written as today. The sky picture is never touched (`_add_sky_texture` unchanged).
- [ ] **Step 4: Run** `test_scene_loader.py` in full → PASS (the known flakes of CLAUDE.md's "Renderer tests" row
  aside: rerun one alone before chasing it).
- [ ] **Step 5: Commit** — "P3-3 Task 4: the renderer halves planned textures in its own copy, logged (AC-22-1,
  AC-22-2)".

### Task 5: The engine's check: `too-large`, the plan, the kept scene, the log

**Files:**
- Modify: `render-core/sunroom_render/engine.py`, `render-core/sunroom_render/scene_cache.py`,
  `render-core/sunroom_render/devices.py`, `docs/protocol-v1.md` (§3.4 `texturesReduced`, §4 `too-large`, §7.1,
  §9 test switches), `docs/scene-contract.md` (the renderer may shrink a package's textures in its own copy)
- Test: `render-core/tests/test_engine.py`, `render-core/tests/test_scene_cache.py`, `render-core/tests/test_protocol.py`

**Interfaces:**
- Consumes: `vram_check` (Task 3), `build_scene(..., texture_plan=)` (Task 4).
- Produces: `JobError(code, message, fields: dict | None = None)`; `_error(code, message, **fields)`;
  `SceneCache.get(fingerprint, plan) -> (scene, stats) | None` and `keep(fingerprint, plan, scene, stats)` (reuse only
  when both are equal); `Probe.vram_own_mb: int` (D6's figure, 0 when `nvidia-smi` cannot answer);
  `devices.vram_free_mb() -> int | None` (`nvidia-smi` `memory.free`); every job's first status (`loading` or
  `reusing`) carries `stopWithin_s` = `vram_check.stop_within_s` with the package's size, the image's megapixels and
  the texture bytes the job will parse (the plan's for a GPU job, whole for a CPU job), test
  `test_the_first_status_announces_how_long_a_stop_may_take`;
  `done.texturesReduced` (`TexturePlan.reduced`, None when nothing shrunk); `error` `too-large` with `needMB`,
  `freeMB`, `othersMB` (ints, rounded down), `fits` (`{"width", "height"}` or null), `part` (`"image"` or `"home"`);
  environment switches `SUNROOM_TEST_NO_VRAM_CHECK=1` (no refusal and no plan; renderer.log says so) and
  `SUNROOM_TEST_VRAM_IN_USE_MB=<int>` (added to the in-use reading); renderer.log lines
  `vram: need {need} MB ({predicted} MB predicted + reserve), free {free} MB, others {others} MB, {n} of {m} textures
  shrunk` and, after rendering, `vram: predicted {predicted} MB, measured {measured} MB above {before} MB in use`.

- [ ] **Step 1: Write the failing tests** (a probe listing one CUDA device of 4096 MiB; `devices.vram_used_mb`
  monkeypatched; the refusals end before any LuxCore render, so they run in WSL):
  `test_AC_09_2_too_large_comes_before_any_status_with_its_fields` (result `error too-large`, `part == "image"`,
  `fits` as `vram_check.check` names it, no `status` emitted, the kept scene of the job before still kept);
  `test_a_home_that_fits_at_no_size_is_part_home`; `test_a_gpu_job_without_nvidia_smi_is_checked_on_the_assumed_figure`;
  `test_the_in_use_switch_adds_to_the_reading` and `test_the_check_off_switch_renders_without_a_plan`;
  `test_AC_22_2_a_home_that_fits_reuses_the_kept_scene_and_reports_nothing_shrunk` (CPU, twice: `sceneReused` true,
  `texturesReduced` None); `test_a_changed_plan_loads_the_home_again` (scene cache: equal fingerprint, other plan →
  `get` None); `test_cpu_jobs_skip_the_check` (CPU job on a 1 MiB "GPU": renders); in `test_protocol.py`
  `test_too_large_fields_reach_the_pipe`.
- [ ] **Step 2: Run** them → FAIL.
- [ ] **Step 3: Implement.** In `RenderJob._run`, after `read_package` and the device choice: the fingerprint moves
  out of `_load_scene` (same `JobError` on failure), then for a GPU job `scan_package` and `check` with the probe's
  `vram_mb`, `devices.vram_used_mb()` (+ the switch), `devices.vram_free_mb()` (− the switch) and
  `probe.vram_own_mb`; a refusal raises
  `JobError("too-large", <English figures>, fields)` before any status; then `_load_scene(raw, lux, fingerprint,
  plan)`. `devices.probe()` records `vram_own_mb` as D6 says. `run()` passes `error.fields` into `_error`.
- [ ] **Step 4: Run** `test_engine.py test_scene_cache.py test_protocol.py` → PASS.
- [ ] **Step 5: Commit** — "P3-3 Task 5: GPU jobs checked before loading, too-large, the plan keys the kept scene
  (AC-09-2, AC-22-1, AC-22-2, AC-40-1)".

### Task 6: `stopping`, `finishing` and a preview that yields to Stop

**Files:**
- Modify: `render-core/sunroom_render/engine.py` (`_render`, `_write_preview`, `_run`'s end, `_write_final`; a
  `FilmCopy` only for D3's order B), `docs/protocol-v1.md` (§3.2's two statuses, §6)
- Test: `render-core/tests/test_engine.py`

**Interfaces:**
- Consumes: D3 and D4 of Task 1.
- Produces: `status` `stopping` (once, after `session.Stop()` when a stop ended rendering; then `done` stopped) and
  `finishing` (once, when rendering reached its halt, before denoising and the final writes); a stop after
  `finishing` changes nothing (`done.stopped` false). The preview write runs off the render loop on a worker thread
  (ruling R10: D4 found single steps of up to 10 s at 4096 × 3072), so the loop sees a stop within `_POLL_S`; a
  preview in flight at a stop is abandoned and `preview.png` not replaced. D3 found order B: `class FilmCopy` with `GetWidth()`,
  `GetHeight()`, `GetOutputFloat(kind, array, index=0, execute=True)` and `GetOutputUInt(kind, array, index=0)` over
  copies of the job's outputs, so `read_light_layers`, `read_unlit_layers` and `_sky_layers` take it unchanged.

- [ ] **Step 1: Write the failing tests** (CPU renders of the fixtures): `test_AC_07_1_stopping_follows_rendering_then_done`
  (statuses `loading, rendering, stopping`, then `done.stopped` true, `final.png` written);
  `test_no_stopping_for_a_stop_before_rendering`; `test_BL_028_finishing_comes_before_done_at_the_halt`;
  `test_a_stop_after_finishing_is_ignored` (stop called from the `finishing` emit: `done.stopped` false, denoised);
  `test_a_preview_is_abandoned_on_stop` (a stop set from a monkeypatched `read_light_layers`: `preview.png` keeps the
  previous frame's bytes, no `frame` for it); `test_AC_07_1_gpu_memory_is_given_back_before_the_stopped_write`
  (spy on `_Lux.close` and the PNG write: close comes first in order B; in order A, `Stop()` comes before `stopping`).
- [ ] **Step 2: Run** `-k "stopping or finishing or abandoned or given_back"` → FAIL.
- [ ] **Step 3: Implement.** `_write_preview` checks `self._stop` between its steps and returns None when set;
  `preview.png` is replaced only by a complete write (as `_save_png`'s temp-and-replace does). Each step D4 found over
  TH-05 − 2 × `_POLL_S` at the largest size is split or moved off the loop (record which in the commit). After a
  stop: `samples`, `session.Stop()`, `_status("stopping")`, then D3's order. After a halt: `_status("finishing")`,
  then the final writes as today. The predicted-against-measured line of Task 5 comes before `done`.
- [ ] **Step 4: Run** `test_engine.py` → PASS.
- [ ] **Step 5: Commit** — "P3-3 Task 6: stopping and finishing statuses, previews yield to Stop (AC-07-1, BL-024,
  BL-028)".

### Task 7: Out of memory, told apart (BL-051), and renderer 0.13.0

**Files:**
- Modify: `render-core/sunroom_render/engine.py` (`error_code`, `_says_out_of_memory`, `_log`, `run`),
  `render-core/sunroom_render/__init__.py`, `render-core/pyproject.toml` (0.13.0), `docs/protocol-v1.md` (§4, §8),
  `docs/decisions.md` (a row: what counts as out of memory)
- Test: `render-core/tests/test_engine.py`, `render-core/tests/test_protocol.py` (version)

**Interfaces:**
- Produces: `out_of_memory_kind(error: BaseException) -> str | None` (`"host"`: `MemoryError`, an `OSError` whose
  errno is `ENOMEM`, a message holding `std::bad_alloc`; `"gpu"`: a message matching `GPU_OUT_OF_MEMORY`, a tuple of
  compiled patterns: `CUDA_ERROR_OUT_OF_MEMORY`, `CL_MEM_OBJECT_ALLOCATION_FAILURE`, `CL_OUT_OF_RESOURCES`, and
  LuxCore's own wordings found by `strings` on the installed `pyluxcore*.pyd`, each named in the docstring);
  `error_code` keeps its signature and returns `out-of-memory` exactly when the kind is not None; every
  `out-of-memory` result carries `memory`.

- [ ] **Step 1: Write the failing tests:** parametrize `test_BL_051_out_of_memory_is_told_apart` over
  `MemoryError()` → host; `OSError(errno.ENOMEM, "Cannot allocate memory")` → host; the CUDA text of
  `test_out_of_memory_errors_get_their_own_code` → gpu; `RuntimeError("cannot open C:/out of memory/wall.png")` →
  None (code `bad-scene` from `_load_scene`); `OSError(28, "No space left on device")` → None (`internal`); a LuxCore
  log line `"... CUDA_ERROR_OUT_OF_MEMORY ..."` while rendering → `error out-of-memory` with `memory == "gpu"`;
  a log line holding a path with "out of memory" → the job renders on.
- [ ] **Step 2: Run** `-k "BL_051 or out_of_memory"` → FAIL.
- [ ] **Step 3: Implement**; bump to 0.13.0 (`test_protocol` checks both files agree).
- [ ] **Step 4: Run** the full renderer suite → PASS (known flakes aside).
- [ ] **Step 5: Commit** — "P3-3 Task 7: GPU and host out of memory told apart, renderer 0.13.0 (BL-051, AC-09-2)".

### Task 8: The plugin reads the new messages

**Files:**
- Modify: `plugin/src/main/java/sh3dgpu/sidecar/RendererMessages.java`
- Test: `plugin/src/test/java/sh3dgpu/sidecar/RendererMessagesTest.java`

**Interfaces:**
- Produces: `Status.STOPPING = "stopping"`, `Status.FINISHING = "finishing"`; `RendererError.TOO_LARGE = "too-large"`
  (in `KNOWN`; ends the job) with `Integer needMB()`, `freeMB()`, `othersMB()`, `int[] fits()` (null when none),
  `String part()`, and `String memory()` (`"gpu"` when an `out-of-memory` has no field, null for other codes);
  `Done.texturesReduced()` → `TexturesReduced` (`count()`, `of()`, `largestFrom()`, `largestTo()`, `savedMB()`) or null;
  `Status.stopWithinS()` (`Double`, null when absent), test `parsesStopWithin`.

- [ ] **Step 1: Write the failing tests** `parsesTooLargeWithItsFields`, `parsesTooLargeForTheHomeWithNoSize`,
  `outOfMemoryWithoutMemoryReadsAsGpu`, `parsesHostOutOfMemory`, `parsesTexturesReduced`, `aDoneWithoutTexturesReducedHasNull`,
  `stoppingAndFinishingAreKnownPhases`.
- [ ] **Step 2: Run** `./gradlew test --tests 'RendererMessagesTest'` → FAIL.
- [ ] **Step 3: Implement** with `Fields`' optional readers (add an optional int and an optional object reader if
  missing).
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** — "P3-3 Task 8: the plugin parses stopping, finishing, too-large, memory, texturesReduced".

### Task 9: A stop deadline per status in the client

**Files:**
- Modify: `plugin/src/main/java/sh3dgpu/sidecar/ClientTimings.java`, `RenderRequest.java`, `RendererClient.java`,
  `JobOutcome.java`, `Reason.java` (label key), `plugin/src/main/java/sh3dgpu/ui/JobRun.java` (sets the sizes),
  `GpuPhotoController.java` (`MIN_RENDERER = "0.13.0"`), `package.properties`, `docs/protocol-v1.md` (§6, §8)
- Test: `plugin/src/test/java/sh3dgpu/sidecar/RendererClientTest.java`, `ClientTimingsTest.java`, `FakeRenderer.java`

**Interfaces:**
- Consumes: Task 2's `client.*` keys; Task 8's phases.
- Produces: `ClientTimings.startStopMs(long packageBytes, long pixels)` = margin × (base + perMB × MB + perMP × MP),
  `finishMs(long pixels)` = margin × (base + perMP × MP), from `ClientTimings.from(config)`; `RenderRequest.withSize(long
  packageBytes, long pixels)` (a copy; `packageBytes()`, `pixels()`; not written on the line; JobRun fills them from
  the `ScenePackage`'s JSON and glb sizes and the package's image width × height); `JobOutcome.Kind.FINISH_TIMEOUT`
  (stop acted on, `stopping` came, no `done` within `finishMs`; the process killed) with `Reason`
  `noDoneAfterStopping`. The rule: a stop with no status yet gets `startStopMs`; after `loading` or `reusing`,
  margin × that status's `stopWithin_s` (`startStopMs` when it has none); a `loading` or `reusing` that comes after a
  stop moves the deadline to the later of the current one and its arrival + margin × `stopWithin_s` (test
  `aLoadingAnnouncementSetsTheStopDeadline`);
  after `preparing-gpu` or `rendering`, TH-05; a `stopping` that comes after a stop resets the deadline to
  `finishMs` from its arrival; `finishing` clears it (the job is never killed; only the process watch, TH-06,
  stays); `stop()` sends nothing once the job's last status is `finishing`.

- [ ] **Step 1: Write the failing tests**, with FakeRenderer scenarios `slow-load` (after `loading`, a stop is
  answered by a stopped `done` after `SLOW_MS`), `slow-stopping` (on stop: `stopping`, then `done` after `SLOW_MS`),
  `finishing` (frames, then `finishing`, `done` after `SLOW_MS`; stop ignored) and `too-large`, and test timings of a
  few hundred ms: `aStopWhileLoadingWaitsTheStartDeadline` (never killed inside it, `STOP_TIMEOUT` after it);
  `aStopWhileRenderingWaitsTH05ThenFinishDeadlineAfterStopping`; `noDoneAfterStoppingIsAFinishTimeout`;
  `finishingIsNeverKilled`; `aStopThatCrossesFinishingIsNeverKilled`; `stopSendsNothingDuringFinishing`;
  `deadlinesGrowWithPackageAndPixels` (`ClientTimingsTest`: exact ms from given figures); `tooLargeEndsTheJob`.
- [ ] **Step 2: Run** `./gradlew test --tests 'RendererClientTest' --tests 'ClientTimingsTest'` → FAIL.
- [ ] **Step 3: Implement** (the watchdog reads `job.stopDeadline`, now set from `job.lastPhase`; `readMessage`
  updates `lastPhase` and the deadline under `lock`).
- [ ] **Step 4: Run** the two classes, then `./gradlew test` → PASS.
- [ ] **Step 5: Commit** — "P3-3 Task 9: stop deadlines by status, finishing never killed, MIN_RENDERER 0.13.0
  (AC-07-1, BL-024, BL-025, BL-028)".

### Task 10: The windows' new lines: Finishing…, too large, out of memory, textures shrunk

**Files:**
- Modify: `plugin/src/main/java/sh3dgpu/ui/RenderTexts.java`, `GpuPhotoController.java`, `PointsOfViewController.java`,
  `JobRun.java`, `plugin/src/main/resources/sh3dgpu/plugin/package.properties`
- Test: `plugin/src/test/java/sh3dgpu/ui/GpuPhotoControllerTest.java`, `PointsOfViewControllerTest.java`,
  `JobRunTest.java`, `ScriptedRenderer.java`, `plugin/src/test/java/sh3dgpu/plugin/PackagePropertiesTest.java`

**Interfaces:**
- Consumes: Tasks 8 and 9.
- Produces keys (wording per spec §5.1 and §5.11, final wording recorded in `docs/decisions.md`):
  `GPU_PHOTO.finishing` "Finishing\u2026"; `GPU_PHOTO.tooLarge.image` "Not enough free GPU memory for this size: it
  needs about {0} GB and {1} GB is free (other programs are using {2} GB). Close programs that use the GPU, or try {3}
  \u00d7 {4} or smaller."; `GPU_PHOTO.tooLarge.home` "Not enough free GPU memory for this home, even with its textures
  shrunk: it needs about {0} GB and {1} GB is free (other programs are using {2} GB). Close programs that use the
  GPU."; `GPU_PHOTO.outOfMemory` "The GPU ran out of memory. Close programs that use the GPU, or try a smaller
  size."; `GPU_PHOTO.outOfMemoryHost` "This PC ran out of memory for this render. Close other programs, or try a
  smaller size."; `GPU_PHOTO.texturesReduced` "Some textures were shrunk to fit in GPU memory ({0} of {1}; the
  largest from {2} to {3} px)."; `GPU_PHOTO.finishTimeout` "The renderer did not finish in time, so it was closed. The
  next render starts it again."; `GPU_PHOTO.why.noDoneAfterStopping`; the batch window's `texturesReduced` summary
  line ("Textures were shrunk to fit in GPU memory in {0} of the views."). `RenderTexts.rendererError` builds the
  too-large and memory sentences from the fields; `RenderTexts.finishTimeout()`.

- [ ] **Step 1: Write the failing tests:** `finishingShowsFinishingAndTurnsStopOff`; `tooLargeShowsItsSentenceAndRenderComesBack`;
  `tooLargeForTheHomeNamesNoSize`; `gpuAndHostOutOfMemoryHaveTheirOwnSentences`; `texturesReducedIsOnTheDoneLine`;
  `aFinishTimeoutSaysDidNotFinish`; `closingDuringFinishingDoesNotWaitAndTheNextRenderWaitsItsTurn` (GPU Photo);
  `aTooLargeViewIsSkippedAndNamedWithWhy`, `stopDuringAViewsFinishingEndsTheBatchAtItsDoneUnsaved`,
  `texturesReducedInAnyViewGivesOneSummaryLine` (batch); `aStopRequestedDuringFinishingSendsNothing` (JobRun);
  `PackagePropertiesTest` passes with the new keys.
- [ ] **Step 2: Run** `./gradlew test --tests 'GpuPhotoControllerTest' --tests 'PointsOfViewControllerTest' --tests
  'JobRunTest' --tests 'PackagePropertiesTest'` → FAIL.
- [ ] **Step 3: Implement.** GPU Photo's status line shows "Finishing…" while the last phase is `finishing`, Stop off
  (`stopEnabled` also false then); the done message joins the textures line and the notes; FINISH_TIMEOUT ends as
  STOP_TIMEOUT does with its own text. The batch's Stop during a view's `finishing` sends nothing and ends the batch
  at that view's end, unsaved.
- [ ] **Step 4: Run** → PASS; then `./gradlew test`.
- [ ] **Step 5: Commit** — "P3-3 Task 10: Finishing…, too-large, GPU and host out of memory, textures-shrunk lines
  in both windows (AC-09-2, AC-22-1, BL-028, BL-051)".

### Task 11: Both windows refuse a size that cannot fit, as it is typed

**Files:**
- Create: `plugin/src/main/java/sh3dgpu/ui/VramFit.java`, `plugin/src/test/java/sh3dgpu/ui/VramFitTest.java`
- Modify: `PhotoSizeRow.java` (its line), `GpuPhotoController.java`, `GpuPhotoDialog.java`, `PointsOfViewController.java`,
  `PointsOfViewDialog.java`, `package.properties`
- Test: `PhotoSizeRowTest.java`, `GpuPhotoControllerTest.java`, `PointsOfViewControllerTest.java`

**Interfaces:**
- Consumes: Task 2's `memory.*` (packed `ExportConfig`), `Hello.devices().get(0).vramMB()`,
  `PhotoSize.rendered(lens, width, height, config)`.
- Produces: `final class VramFit` (Swing-free): `static VramFit of(ExportConfig config, int vramMB)`; `double
  needMB(int width, int height)` = `baseMB + (plain + denoise) × w × h / 2^20 + reserve`, reserve =
  `reserveMB + reserveShare × vramMB` (both windows always denoise: `DENOISE = true`); `boolean fits(int w, int h)` =
  `needMB <= vramMB`; `int[] largestFitting(int w, int h)`; `static int[] largestFitting(int width, int height, double
  fixedMB, double bytesPerPixel, double budgetMB)` (the algorithm of Task 3's `largest_fitting`, null when none).
  `GpuPhotoController.sizeProblem(int width, int height)` and `PointsOfViewController.sizeProblem(int width, int
  height, List<Camera> ticked)`: the line's text, or null (no hello yet, no CUDA GPU, or it fits); their `render`
  refuses while it is not null. `PhotoSizeRow.showProblem(String text)` (null hides it) and `problemLine()`, the
  label the dialog places under the row. Keys `GPU_PHOTO.sizeTooLarge` "Too large for this GPU: this size needs
  about {0} GB of GPU memory and the GPU has {1} GB. {2} \u00d7 {3} or smaller fits.", `GPU_PHOTO.sizeNoneFits`
  "Too large for this GPU: it needs about {0} GB of GPU memory and the GPU has {1} GB.", and the batch's
  `viewTooLarge` "{0}: too large for this GPU: ..." naming the first ticked view that does not fit.

- [ ] **Step 1: Write the failing tests:** `largestFittingMatchesTheRenderersVectors` (VramFitTest: Task 3's six
  vectors and the None case, exactly); `AC_09_3_aSizeTooLargeIsRefusedWithAFittingSize` (GpuPhotoControllerTest,
  4096 MiB hello, Default lens, 8192 × 6144 → the line with "4.8" and "4.0" GB and 7280 × 5460, `render` does
  nothing); `AC_09_3_theLensShapeIsChecked` (Spherical: the 2:1 size; Fisheye: the square);
  `noLineBeforeHelloOrOnTheCpu`; `AC_09_3_theBatchNamesTheFirstTickedViewThatDoesNotFit`;
  `showProblemShowsAndHidesTheLine` (PhotoSizeRowTest).
- [ ] **Step 2: Run** the four classes → FAIL.
- [ ] **Step 3: Implement**; the dialogs ask `sizeProblem` on each size change, tick change and state shown, show it
  with `showProblem`, and keep Render (Render…) off while it is not null.
- [ ] **Step 4: Run** → PASS; `./gradlew test`.
- [ ] **Step 5: Commit** — "P3-3 Task 11: sizes that cannot fit refused in both windows, naming one that fits
  (AC-09-3)".

### Task 12: SH3D's own memory (BL-029, BL-030), plugin 0.7.0

**Files:**
- Modify: `GpuPhotoController.java` (`render`: catch `OutOfMemoryError` around `HomeSnapshot.take`; `savedImage()`),
  `RenderTexts.java` (`exportFailed` gives the SH3D sentence for an `OutOfMemoryError`), `JobRun.java` (`read` at
  display size), `PreviewPanel.java` (keeps its scaled image), `ImageSaver.java` (`saveFile`), `ImageWriter.java` and
  the batch's writer, `GpuPhotoDialog.java` (Save… from the file), `plugin/src/main/java/sh3dgpu/plugin/GpuPhotoAction.java`
  (drops a closed dialog), the places the sweep finds, `package.properties`, `plugin/build.gradle.kts` (0.7.0),
  `plugin/tools/gate_check.py` (`MIN_RENDERER = "0.13.0"`, `PLUGIN_VERSION = "0.7.0"`)
- Test: `GpuPhotoControllerTest.java`, `JobRunTest.java`, `ImageSaverTest.java`, a new
  `plugin/src/test/java/sh3dgpu/ui/PreviewPanelTest.java`, `plugin/tools/test_gate_check.py`

**Interfaces:**
- Produces: `JobRun` takes a `Supplier<Dimension> displaySize` (the preview panel's size, read on the event thread
  and kept by the controller); `static BufferedImage read(Path png, Dimension display)` decodes with ImageIO's
  source subsampling, factor `max(1, min(srcW / dispW, srcH / dispH))` (integer division; full size when `display` is
  null or empty); `ImageSaver.saveFile(Path finalPng, Path target, ExportConfig config, boolean panorama)`: a `.png`
  target is the file's bytes copied (with one GPano iTXt chunk inserted after IHDR for a panorama), a `.jpg` decoded
  and encoded at `client.jpegQuality`, an `OutOfMemoryError` thrown as an `IOException` whose message is the key
  `GPU_PHOTO.saveOutOfMemory` ("Sweet Home 3D ran out of memory while saving this image as JPEG. Save it as PNG
  instead."); `ImageWriter.write(Path finalPng, Path target, boolean panorama)`; `GPU_PHOTO.sh3dOutOfMemory` "Sweet
  Home 3D ran out of memory while preparing this render. Your home is unchanged. Close other homes, or try a smaller
  size." (stack trace to `plugin.log`).

- [ ] **Step 1: Write the failing tests:** `BL_029_anOutOfMemoryFromTheSnapshotIsShownAndNeverEscapes` (a home
  stub whose copy throws `OutOfMemoryError`: the sentence shown, the home unchanged, no throw);
  `BL_029_anOutOfMemoryDuringExportGivesTheSh3dSentence`; `BL_030_previewsAreDecodedAtDisplaySize` (a 4000 × 3000 PNG
  for 800 × 600 → 800 × 600; for 1000 × 700 → 1000 × 750); `thePanelScalesOncePerSize` (PreviewPanelTest);
  `BL_030_aPngIsSavedByteForByte`; `aPanoramaPngGainsItsTagsAndKeepsItsPixels`; `aJpegIsEncodedFromTheFile`;
  `test_preflight_needs_renderer_0_13_0_and_plugin_0_7_0` (gate). Each place the sweep finds (`grep` for
  `HomeSnapshot.take`, `ImageIO`, `export(`, `ZipOutputStream`, `Files.copy` in `plugin/src/main`) gets the catch and,
  where a unit test can reach it, a test; the list goes in the commit message.
- [ ] **Step 2: Run** the classes and `render-core/.venv/bin/pytest -q -p no:cacheprovider plugin/tools/test_gate_check.py`
  → FAIL.
- [ ] **Step 3: Implement**; the version bumps; `GpuPhotoAction` clears its dialog on `windowClosed`.
- [ ] **Step 4: Run** → PASS; `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew build` → BUILD
  SUCCESSFUL, `plugin/build/libs/Sunroom-0.7.0.sh3p`.
- [ ] **Step 5: Commit** — "P3-3 Task 12: SH3D out of memory gives a sentence, images held at display size, Save…
  from final.png, plugin 0.7.0 (BL-029, BL-030)".

### Task 13: The Windows tests and the M3 check

**Files:**
- Create: `plugin/src/windowsTest/java/sh3dgpu/sidecar/StopLargeWinTest.java`,
  `plugin/src/windowsTest/java/sh3dgpu/ui/TooLargeWinTest.java`
- Modify: `plugin/src/windowsTest/java/sh3dgpu/sidecar/OutOfMemoryWinTest.java`,
  `plugin/src/windowsTest/java/sh3dgpu/ui/GoldenRenderWinTest.java` (records `texturesReduced`),
  `plugin/tools/m3_check.py`
- Test: `plugin/tools/test_m3_check.py` (new)

**Interfaces:**
- Consumes: everything above, through the real renderer (installed by Task 14 before these run).
- Produces: `StopLargeWinTest` (tagged `slow`): Example7 at 4096 × 3072 Standard, stop after the first frame:
  `stopping` within TH-05 of `stop`, no kill, `final.png` 4096 × 3072, VRAM back within 100 MB of its level before the
  job by 3 s after `stopping`, the next render reuses the home (AC-07-1); the same at the size from the `fits` of a
  `too-large` for 16384 × 12288; Alps Hotel stopped at 0.2, 1 and 3 s after its first status: never killed, the next
  render reuses (BL-025); Example7 at 4096 × 3072 Draft: `finishing` before `done`, no stop sent (BL-028). Metrics in
  `sunroom.out/p3-3/*.json`. `TooLargeWinTest`: GPU Photo's controller with `SUNROOM_TEST_VRAM_IN_USE_MB` (through
  `RendererCommand.withEnvironment`) set so Example7 at 4096 × 3072 cannot fit: the `tooLarge.image` sentence, SH3D
  up, Render back, the next render (switch off) `done`. `OutOfMemoryWinTest`: outcome `fitted` (done on the GPU, not
  stopped, `texturesReduced.count` > 0, shrink lines in `renderer.log`, the renderer's peak working set below the
  textures' full size); with `-Dsunroom.vramCheckOff=true` the renderer gets `SUNROOM_TEST_NO_VRAM_CHECK=1` and the
  job must end `out-of-memory` with `memory` gpu, the next render `done`, else fail with "the driver setting Prefer No
  Sysmem Fallback is not on for <python.exe>". `m3_check.py`: accepted outcomes `out-of-memory`, `crashed`, `fitted`
  (`out-of-core` no longer passes, AC-09-2's outcome); `--driver-fail` runs the check-off run alone; the default run
  adds `StopLargeWinTest` and `TooLargeWinTest`; `--golden` fails a golden home whose `texturesReduced` is not null
  (AC-22-2).

- [ ] **Step 1: Write the two new classes and the changes**; `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9
  ./gradlew compileWindowsTestJava` → BUILD SUCCESSFUL.
- [ ] **Step 2: Unit-check `m3_check.py`'s new verdicts** with its summarise function on recorded metrics (add
  `plugin/tools/test_m3_check.py` with `fitted` passing, `out-of-core` failing, a golden `texturesReduced` failing;
  run it with pytest) → PASS.
- [ ] **Step 3: Commit** — "P3-3 Task 13: Windows tests for large stops, too-large, the fitted hog, the driver-fail
  run (AC-07-1, AC-09-2, AC-22-2, BL-025, BL-027, BL-028)".

### Task 14: Run it all on Windows; the records

**Files:**
- Modify: `docs/phase3-log.md` (results, and "Suhayb's checklist (P3-3)"), `docs/decisions.md` (the AC-07-1 reading;
  the deadlines' figures), `docs/protocol-v1.md` (§9 machine facts), `CLAUDE.md` (rows: renderer 0.13.0 and its
  install, plugin 0.7.0 and the install command's file, GPU Photo's new lines, the M3 check's `fitted` and
  `--driver-fail`, the new Windows tests)

- [ ] **Step 1: Install and check:** `nvidia-smi` clear; `render-core/tools/install_windows.sh` → prints the
  `python.exe` path; `win_e2e.py` → exit 0.
- [ ] **Step 2: Run:** `plugin/tools/windows_test.sh --select StopLargeWinTest --timeout 3600`, then
  `--select TooLargeWinTest`, then `.venv/bin/python plugin/tools/m3_check.py` and `m3_check.py --golden` (each exit
  0; a failure goes back to its task). Copy the metrics kept into `docs/phase3-log.md`.
- [ ] **Step 3: Suhayb's checklist** in `docs/phase3-log.md`, click by click, PowerShell or CMD forms, verdicts as
  multiple choice: install the plugin (his step, the CLAUDE.md command with `Sunroom-0.7.0.sh3p`); set "Prefer No
  Sysmem Fallback" for the renderer's `python.exe` in NVIDIA Control Panel, run `m3_check.py --driver-fail`, then
  reset it; in GPU Photo type 16384 × 12288 and read the line; render 4096 × 3072, press Stop, Save… the stopped
  image; render the hog package with the CLI (it is a package, not a home, so GPU Photo cannot open it) and read
  `texturesReduced` in its `done` line and the shrink lines in its `renderer.log`.
- [ ] **Step 4:** `graphify update .`; `python3 docs/tools/check_pages.py` → `pages: ok`.
- [ ] **Step 5: Commit** — "P3-3 Task 14: Windows results, Suhayb's checklist, records".

### Task 15: Checkpoint (CLAUDE.md Workflow, before the merge question)

- [ ] **Step 1:** in `docs/roadmap.html` and `docs/backlog.html` through `write_page_data`: P3-3 into `done`
  (`started` 24 Dec 2026 or the day work began, `origin` "roadmap plan", `commit` the branch's last commit); P3-4
  Renderer zips becomes `next`; BL-024, BL-025, BL-027 (when his driver run passed), BL-028, BL-029, BL-030, BL-051
  `done` with slot P3-3; BL-026 stays open with the note of spec §7; findings in with priority, size and slot; target
  weeks re-estimated; a change-log line. `python3 docs/tools/check_pages.py` → `pages: ok`.
- [ ] **Step 2: Commit** — "Checkpoint: P3-3 done, P3-4 next; BL-024 BL-025 BL-027 BL-028 BL-029 BL-030 BL-051 done".
- [ ] **Step 3:** ask Suhayb whether to merge, with the merge message's lines (what moved, why, P3-4 next, "roadmap
  plan"); after his OK the records commit `Roadmap: P3-3 merged as <hash>`; push only on his OK.
