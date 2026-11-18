# Phase 2 · Plan 1: Speed and framing Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Any home loads in seconds instead of a minute, and rendering an unchanged home again does not load it at all; the GPU image lands on the camera's pinhole projection (the 1 px offset is gone); GPU Photo says what it is doing and which lens it cannot render yet.

**Architecture:** The renderer reads a package's bytes once, fingerprints the scene (everything but the camera, image, quality and pipeline), and hands meshes to LuxCore in memory (`Scene.DefineMesh`) instead of through PLY files. The protocol server keeps the last built `pyluxcore.Scene` in a `SceneCache` across jobs; a job whose fingerprint matches re-applies only the camera (with a one-row screen-window correction) and renders. Protocol v1 grows additively: status phase `reusing`, `done.sceneReused`, `done.times.start_s`. The plugin shows the new phase, reads the new fields, and shows a lens line. Windows tests time the first load and the second render of the golden homes.

**Tech Stack:** Python 3.13 + pyluxcore 2.10.1 (`render-core/.venv` in WSL, the installed renderer on Windows), pytest; Java 8 bytecode (JDK 11 toolchain), Gradle 9, JUnit 5; SH3D 7.6.1's `javaw.exe` for Windows tests; `nvidia-smi.exe`.

**Spec:** `docs/superpowers/specs/2026-11-18-phase2-visual-quality-design.md` (§2, §3 goals 1, 2, 9; §6.1 loading; §6.6 the offset; §7 Plan 1; §8 [AC-40-1], [AC-40-2], AC-05-2; §9 calls 1–3, 6, 7, 11). Binding: `docs/protocol-v1.md`, `docs/scene-contract.md`. Proposed criteria and bars: `docs/requirements/review.md` §7. Carries: `docs/superpowers/plans/2026-11-17-phase1-plan3-backlog.md`.

**Status:** approved by Suhayb on 19 Nov 2026, including the rulings below. Execution: subagent-driven, on branch `phase2-plan1-speed` in a worktree; merge into `main` only with Suhayb's OK.

## Measured while planning (19 Nov 2026, throwaway scripts, nothing in the repo)

- **Load route** (Windows, installed renderer, Alps Hotel package `jobs\m2-alps-hotel`: 8,570 primitives, 1.83 M triangles): LuxCore `Parse` of the PLY files **45.0 s**; the same primitives through `Scene.DefineMesh` **2.98 s** (2.22 s of it converting arrays to lists of tuples); a whole build through `DefineMesh` (package, textures, meshes, materials, lights) **5.15 s**. pyluxcore 2.10.1 refuses NumPy arrays: `RuntimeError: Wrong data type for the list of vertices of method Scene.DefineMesh(): ndarray`.
- **A kept scene holds no VRAM** (same package, RTX 3070 Ti): 2300 MB after the probe, 3517 MB while rendering, **2289 MB** with the session deleted and the `Scene` kept, 2289 MB after dropping it. A camera change on the kept scene (`Scene.Parse` of `scene.camera.lookat.*`) takes ~0 s; the second session's `Start()` → first sample took 2.63 s (4.81 s for the first).
- **The offset is one row** (WSL, CPU, `render_rgb` of `test_scene_loader.py`, 256 × 192, 64 spp): a horizontal wall edge at +0.25 and +0.5 of the vertical half-extent lands **+1.000 and +0.969 px** below the pinhole projection; a vertical edge at +0.25 and +0.5 of the horizontal half-extent lands −0.015 and 0.000 px from it. Windows measured 1.0–1.3 px (R-T8b), so the cause is LuxCore's camera/film mapping, not the GPU.

## Global Constraints

- pyluxcore **2.10.1** exactly; no new runtime dependency in `render-core` or the `.sh3p`; plugin bytecode `--release 8`; `j3d` only in `sh3dgpu.exporter`.
- Protocol stays **v1** (`protocol.PROTOCOL = 1`). Changes are additive only: status phase `"reusing"`, `done.sceneReused` (boolean), `done.times.start_s` (number). A Phase 1 plugin shows an unknown phase as “Rendering…” and ignores unknown fields; a Phase 1 renderer never sends them, so the plugin reads a missing `sceneReused` as false and a missing `start_s` as null.
- The kept scene lives in host memory only. AC-07-1 holds after every job, kept scene or not: VRAM read `checks.vramReturnAfter_s` (3 s) after the end is within `checks.vramReturnToleranceMB` (100 MB) of the post-`hello` reading. TH-04 keeps holding.
- Bars only from config: thresholds from `config/thresholds.json`; the proposed [TH-33] (first load, 10 s) and [TH-34] (Render → first preview of an unchanged home, 10 s) go into the `checks` block of `config/tunables.json` as `sceneLoadMax_s` and `reRenderFirstPreviewMax_s` until Suhayb's workbook carries them (as ruling R-T7a did).
- Never change the open home. Non-ASCII job folders keep working (`jöb Ω 1`, `Maison d'été`).
- Tests proving a criterion are tagged and named with its id (`AC-07-1`, `AC-05-2`, and the proposed `AC-40-1`, `AC-40-2`); commits name the ids. UI text in `package.properties` as ASCII with `\uXXXX` escapes. Headers as in the files touched.
- No renders, golden homes or Suhayb's home in git.

## Review Focus

1. **Two homes alternately, A then B then A:** each switch builds the scene again; the third render shows A, never B's kept scene (Task 4 test).
2. **The image shape changes between two renders of the kept scene** (landscape, then portrait, then square): the field of view and the one-row correction follow the new size (Task 4 test).
3. **A job fails after its scene was built** (out of memory while rendering), then the same home is rendered again: the next job ends `done`, from the kept scene, never a crash (Task 4 test).
4. **A different home while one is kept:** the old scene is dropped before the new one is built, so host memory never holds two homes (Task 4 test).
5. **Stop between the fingerprint and `Start()` on a reused scene:** `done` stopped within TH-05, and the kept scene still serves the next render (Task 4 test).

## Rulings in this plan (Suhayb: check while reading)

- **Meshes in memory:** `Scene.DefineMesh` with lists of tuples, one mesh per glTF primitive as now, no PLY files (3.0 s against 45 s). R13's working-directory switch goes with the PLY files; textures keep absolute paths, which LuxCore opens through OpenImageIO (non-ASCII safe, R13).
- **A Stop while the scene loads now ends the job cleanly.** This moves one item of the design's non-goals (§3, “Stop while the scene loads”) into Plan 1: with primitives added one at a time in Python, the check costs one line, and without it a Stop during loading would kill the renderer and lose the kept home. The job checks for a stop between primitives and before LuxCore's `Parse`; reading the package and `Parse` itself (textures) are not interruptible (about 1–1.5 s on the golden homes). The client's kill rule stays for the cold compile and denoising, proven by `RendererClientTest`'s scripted `ignore-stop` renderer and the Phase 1 Windows run (R-F5); the Windows kill-path test becomes a clean-stop test.
- **Fingerprint** (renderer-side, design §9 call 1): SHA-256 of three part digests. `gltf`: the glTF JSON with `cameras` removed and every node that has a `camera` replaced by `{}` (indices stay valid). `bin`: the BIN chunk. `render`: `{"environment", "lights", "rootNode"}` of the `SH3D_render` JSON. Canonical JSON is `json.dumps(x, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()`. Camera, image, quality, imagePipeline, objects, source and exportReport do not count.
- **Status order:** the first status comes after the package is read and fingerprinted: `loading` when the scene is built, `reusing` when the kept one serves. A job stopped or failing before that sends no status. A loading or stopped-while-loading job empties the cache; a job that fails while rendering keeps it.
- **`times.start_s`** = seconds inside `RenderSession.Start()` (a cold kernel compile included; 0.0 when not started). `firstSample_s` and `render_s` keep their Phase 1 meaning, so `render_s − start_s` is comparable across cold and warm runs (Phase 1 carry).
- **The 1 px fix** sets `scene.camera.screenwindow` on every job (it depends on the image size): LuxCore's default window for the shape, moved by one pixel along the vertical axis.
- **Lens line:** until Plan 3, the dialog shows a line when the camera's lens is not Default (`Camera.Lens.PINHOLE`).

---

### Task 1: Read a package once and fingerprint its scene

**Files:**
- Modify: `render-core/sunroom_render/glb.py` (rename `_split_chunks` → `split_chunks`; add `parse_glb`), `render-core/sunroom_render/contract.py`
- Create: `render-core/sunroom_render/scene_cache.py` (fingerprint functions; Task 4 adds the cache)
- Test: `render-core/tests/test_scene_cache.py`; `render-core/tests/test_contract.py` (import `split_chunks`)

**Interfaces:**
- Produces: `glb.split_chunks(data: bytes) -> tuple[dict, bytes]`; `glb.parse_glb(data: bytes, root_node: int) -> Gltf`; `read_glb(path, root_node)` = `parse_glb(Path(path).read_bytes(), root_node)`.
- Produces: `contract.RawPackage(render: dict, glb: bytes, folder: Path)` (dataclass); `contract.read_package(json_path: Path) -> RawPackage` (schema, then SHA-256 of the bytes it read; the same `ContractError` texts as today); `contract.parse_package(raw: RawPackage) -> Package` (R8 wrapping as today); `load_package(json_path)` = `parse_package(read_package(json_path))`.
- Produces: `scene_cache.fingerprint_parts(raw: RawPackage) -> dict[str, str]` (keys `"gltf"`, `"bin"`, `"render"`, SHA-256 hex each, ruling above); `scene_cache.scene_fingerprint(raw: RawPackage) -> str` = SHA-256 hex of `"gltf:<h>\nbin:<h>\nrender:<h>"`.

- [ ] **Step 1: Write the failing tests** in `test_scene_cache.py`, on `fixturegen.make_package` packages edited through `split_chunks` / `fixturegen.pack_glb` (the JSON's `gltf.sha256` updated after each `.glb` edit):
  - `test_fingerprint_ignores_camera_image_quality_and_pipeline`: one copy with the camera node's `translation` and `cameras[0].perspective.yfov` changed in the `.glb`, and `camera.position`, `image.width`/`height`, `quality.haltSamples`, `imagePipeline.exposure_EV` changed in the JSON → `scene_fingerprint` equal to the original's.
  - `test_fingerprint_changes_with_the_scene` (parametrised): one float of the positions accessor in BIN → part `bin` differs; `materials[0].pbrMetallicRoughness.baseColorFactor` → `gltf`; `lights.point[0].power_W` → `render`; `environment.sun.direction` → `render`. Each: `scene_fingerprint` differs and exactly the named part of `fingerprint_parts` differs.
  - `test_load_package_is_read_then_parsed`: `parse_package(read_package(p))` has the same primitive count, materials and render dict as `load_package(p)`; a wrong `sha256` raises `ContractError` from `read_package` with code `bad-scene`.
- [ ] **Step 2:** `render-core/.venv/bin/pytest -q render-core/tests/test_scene_cache.py` → fails (module missing).
- [ ] **Step 3:** Implement as the Interfaces say.
- [ ] **Step 4:** `render-core/.venv/bin/pytest -q render-core/tests` → all pass (contract, glb and fixturegen tests unchanged apart from the import).
- [ ] **Step 5:** Commit: `Read a package once and fingerprint its scene (AC-40-2)`.

### Task 2: Meshes in memory, and a stop between primitives

**Files:**
- Modify: `render-core/sunroom_render/scene_loader.py` (drop `write_ply`, `_PLY_FACE` and `_parse_in`'s working-directory switch; add `apply_camera`, `LoadStopped`, the stop hook)
- Test: `render-core/tests/test_scene_loader.py` (remove `test_write_ply_full`, `test_write_ply_without_normals_and_uvs`, `test_luxcore_reads_the_ply_uvs`, `test_luxcore_gets_ascii_mesh_paths`, `read_ply`, `quad`; add the tests below)

**Interfaces:**
- Consumes: `Package` (Task 1, unchanged shape).
- Produces: `scene_loader.build_scene(pkg: Package, work: Path, config: Config, should_stop: Callable[[], bool] = lambda: False) -> tuple[pyluxcore.Scene, SceneStats]`: textures still written to `<work>/lux/` (absolute paths); each non-empty primitive `i` becomes `scene.DefineMesh(f"s{i}", points, triangles, normals | None, uvs | None, None, None)` from `ndarray.tolist()` rows as tuples, plus object `o{i}` with its material, as today; `should_stop()` checked before each primitive and before `scene.Parse(props)`; when true it raises `scene_loader.LoadStopped` (an `Exception` subclass). No `.ply` file is written.
- Produces: `scene_loader.apply_camera(scene: pyluxcore.Scene, render: dict) -> None`: parses `scene.camera.*` (type, lookat, up, `fieldofview` via `camera_fov_deg`) for `render["camera"]` and `render["image"]` onto an existing scene; `build_scene` uses it too. Task 3 adds the screen window here.

- [ ] **Step 1: Write the failing tests:**
  - `test_no_ply_files_are_written(tmp_path)`: after `build`, `list((tmp_path / "work").rglob("*.ply")) == []` and `scene.GetObjectCount() == len(package.gltf.primitives)`.
  - `test_primitives_without_normals_or_uvs_build(tmp_path)`: set `normals = None` on one primitive and `uvs = None` on another of the fixture package → builds, `stats.triangles == fixturegen.TRIANGLES`.
  - `test_should_stop_between_primitives_raises(tmp_path)`: a `should_stop` that returns True on its third call → `pytest.raises(LoadStopped)`; the call counter is 3.
  - `test_apply_camera_moves_the_view(tmp_path)`: `render_rgb` of `wall_package(...)` whose wall covers the left half only, then `apply_camera` with the camera moved 0.5 m along +x on the same scene → the wall's covered fraction of the middle row drops (rendered with the helper on the kept scene; extend `render_rgb` to accept a ready scene).
  - Kept, must still pass: `test_texture_is_upright` (UV orientation through `DefineMesh`; if it fails, flip `v` to match it), `test_paths_with_spaces_and_non_ascii`, `test_framing_follows_the_horizontal_fov`, `test_camera`, the light and sky tests.
- [ ] **Step 2:** `render-core/.venv/bin/pytest -q render-core/tests/test_scene_loader.py` → the new tests fail.
- [ ] **Step 3:** Implement as the Interfaces say; update the module docstring (no PLY, no R13 directory switch, textures absolute).
- [ ] **Step 4:** `render-core/.venv/bin/pytest -q render-core/tests` → all pass.
- [ ] **Step 5:** Commit: `Hand meshes to LuxCore in memory and let a stop end loading (AC-40-1, AC-07-1)`.

### Task 3: Put the image on the pinhole projection (the 1 px offset)

**Files:**
- Modify: `render-core/sunroom_render/scene_loader.py` (`apply_camera`)
- Test: `render-core/tests/test_scene_loader.py`

**Interfaces:**
- Consumes: `apply_camera` (Task 2), `render_rgb` and `wall_package` (test helpers).
- Produces: `apply_camera` also sets `scene.camera.screenwindow` = `[x0, x1, y0 + d, y1 + d]`, where `[x0, x1, y0, y1]` is LuxCore's default window for the image (LuxCore 2.10.1 puts `fieldofview` on the longer side: `[-1, 1, -h/w, h/w]` when `w ≥ h`, else `[-w/h, w/h, -1, 1]`), and `d = ±(y1 − y0) / h`, one pixel, its sign the one that makes the test pass.

- [ ] **Step 1: Write the failing test** `test_edges_land_on_the_pinhole_projection(tmp_path, width, height, frac)` (tag in the docstring: AC-05-2, R-T8b), parametrised over `(256, 192)`, `(192, 256)`, `(192, 192)` and `frac` in `(0.25, 0.5)`, `SAMPLES` 64 for this test: a wall at 2 m whose top edge is at `frac` × the vertical half-extent; the edge row = `height − Σ(1 − green)` down the middle column; expected `height/2 − frac·height/2`. Same for a vertical edge at `frac` × the horizontal half-extent along the middle row, expected `width/2 + frac·width/2`. Assert both within **0.1 px**.
- [ ] **Step 2:** Run it → the horizontal-edge cases fail by about +1.0 px (the measurement above); the vertical ones pass.
- [ ] **Step 3:** Implement the screen window in `apply_camera`.
- [ ] **Step 4:** `render-core/.venv/bin/pytest -q render-core/tests` → all pass (`test_framing_follows_the_horizontal_fov` included).
- [ ] **Step 5:** Commit: `Move the image up one row onto the pinhole projection (AC-05-2, R-T8b)`.

### Task 4: Keep the scene between jobs

**Files:**
- Modify: `render-core/sunroom_render/scene_cache.py` (add `SceneCache`), `render-core/sunroom_render/engine.py`, `render-core/sunroom_render/protocol.py`, `render-core/sunroom_render/__main__.py`, `docs/protocol-v1.md` (§2, §3.2, §3.4, §5.1, §6)
- Test: `render-core/tests/test_scene_cache.py`, `render-core/tests/test_engine.py` (`DONE_KEYS` gains `sceneReused`; times keys gain `start_s`), `render-core/tests/test_protocol.py`

**Interfaces:**
- Consumes: `read_package`, `parse_package`, `scene_fingerprint`, `fingerprint_parts` (Task 1); `build_scene`, `apply_camera`, `LoadStopped` (Tasks 2–3).
- Produces: `scene_cache.SceneCache` with `get(fingerprint: str) -> tuple[pyluxcore.Scene, SceneStats] | None`, `keep(fingerprint: str, scene: pyluxcore.Scene, stats: SceneStats) -> None` (replaces what it held), `clear() -> None`, and `fingerprint: str | None` (property). One job at a time uses it (the server's rule), so it has no lock.
- Produces: `RenderJob(req, emit, config, probe, cache: SceneCache | None = None)`; `None` gives the job a private cache (the CLI's one-job runs). `_Server` creates one `SceneCache` and passes it to every job.
- Produces: job order: `init_luxcore` → `read_package` → stop check → fingerprint → on a hit: `apply_camera(kept scene, render)`, status `reusing`; on a miss: `cache.clear()` **before** building, status `loading`, `parse_package`, `build_scene(..., should_stop=self._stop.is_set)`, `cache.keep(...)` after success. `LoadStopped` → black images and `done` stopped (as a stop before rendering today), cache empty. A build failure → error as today, cache empty. `_Lux.close()` drops its own references only.
- Produces: `done["sceneReused"]` (bool); `done["times"]["start_s"]` (seconds inside `Start()`, 0.0 when not started).
- Produces: CLI `python -m sunroom_render fingerprint JSON` → prints `{"fingerprint": ..., "parts": {...}}` (for checking that two exports of one home match, Task 6).

- [ ] **Step 1: Write the failing tests** (CPU, shared `SceneCache` passed to `RenderJob`; packages in separate job folders):
  - `test_scene_cache.py`: `get` of an unknown fingerprint is None; `keep` then `get` returns the same objects; a second `keep` replaces the first; `clear` empties it.
  - `test_engine.py::test_the_same_package_twice_reuses_the_scene`: job 1 phases start `["loading", ...]`, `sceneReused` False; job 2 (a copy of the package in another folder) phases start `["reusing", ...]`, `sceneReused` True, `final.png` exists, `times.start_s >= 0`; a spy wrapped around `engine.build_scene` (monkeypatch) was called once for the two jobs.
  - `test_a_moved_camera_reuses_the_scene_and_moves_the_view`: job 2 with `edited_package(camera={"position": [...], ...})` → `reusing`, and its `final.png` differs from job 1's (mean absolute difference above a small bound).
  - `test_a_changed_light_builds_again`: job 2 with `lights.point[0].power_W` doubled → first phase `loading`, `sceneReused` False.
  - Review Focus 1, `test_homes_in_turn_never_reuse_the_other_home`: packages A, B (different `make_package` options), A → phases[0] of each: `loading`, `loading`, `loading`; the mean absolute difference between job 3's and job 1's `final.png` is smaller than between job 3's and job 2's.
  - Review Focus 2, `test_a_new_image_shape_reframes_the_kept_scene`: jobs at 96 × 64, then 64 × 96, then 64 × 64 of the same scene → jobs 2 and 3 reuse; after each, `kept_scene.ToProperties()` has `scene.camera.fieldofview` = `camera_fov_deg(...)` of that size and a `scene.camera.screenwindow` for that size.
  - Review Focus 3, `test_a_failure_while_rendering_keeps_the_scene_for_the_next_job`: wrap the session as `test_time_halt_counts_rendering_time_after_start_returns` does so that its first `Start()` raises `RuntimeError("CUDA error: out of memory")` → job 1 `error` `out-of-memory`; job 2 of the same package → `reusing`, `done`.
  - Review Focus 4, `test_the_old_scene_is_dropped_before_a_new_one_is_built`: monkeypatch `engine.build_scene` with a wrapper that records `cache.fingerprint` when it is called → for package B after A, the recorded value is None.
  - Review Focus 5, `test_a_stop_while_reusing_keeps_the_scene`: job 2 stopped from `emit` when status `reusing` arrives → `done` stopped, `samples` 0, within TH-05; job 3 → `reusing`, `done` not stopped.
  - Update `test_stop_during_loading`: stop on the `loading` status → `done` stopped, phases `["loading"]`, and the next job of that package starts with `loading` (nothing kept).
  - `test_protocol.py::test_two_renders_of_one_package_share_the_scene`: through the real process, `render` twice (second copy in another folder) → the second job's first `status` is `reusing` and its `done.sceneReused` is true.
- [ ] **Step 2:** `render-core/.venv/bin/pytest -q render-core/tests` → the new tests fail.
- [ ] **Step 3:** Implement as the Interfaces say; `_phase1_limits` and its notes stay unchanged.
- [ ] **Step 4:** Update `docs/protocol-v1.md`: §2 and §3.2 (first status `loading` or `reusing`, after the package is read; `reusing` = the kept scene serves, camera re-applied; no status for a job stopped or failing before), §3.4 (`sceneReused`; `times.start_s`; `load_s` covers reading and, on a miss, building), §5.1 (`job` stays absolute; drop the PLY working-directory reason, keep the rule), §6 (a stop during loading is seen between primitives and ends `done` stopped; reading the package and LuxCore's `Parse` are not interruptible; the kill rule unchanged), and a new short §7.1 “The kept scene” (one scene, host memory only, what clears it).
- [ ] **Step 5:** `render-core/.venv/bin/pytest -q render-core/tests` → all pass.
- [ ] **Step 6:** Commit: `Keep the last scene between jobs and reuse it for an unchanged home (AC-40-2)`.

### Task 5: GPU Photo shows the reused scene and the lens it cannot render

**Files:**
- Modify: `plugin/src/main/java/sh3dgpu/sidecar/RendererMessages.java`, `plugin/src/main/java/sh3dgpu/ui/GpuPhotoController.java`, `plugin/src/main/java/sh3dgpu/ui/GpuPhotoDialog.java`, `plugin/src/main/java/sh3dgpu/ui/PhotoSize.java`, `plugin/src/main/resources/sh3dgpu/plugin/package.properties`
- Test: `plugin/src/test/java/sh3dgpu/sidecar/RendererMessagesTest.java`, `plugin/src/test/java/sh3dgpu/ui/GpuPhotoControllerTest.java`, `plugin/src/test/java/sh3dgpu/ui/PhotoSizeTest.java`; Windows: `plugin/src/windowsTest/java/sh3dgpu/ui/GpuPhotoDialogWinTest.java`

**Interfaces:**
- Produces: `RendererMessages.Status.REUSING = "reusing"`. `Done` gains `boolean sceneReused()` (false when absent) and `Double startS()` (null when absent): a new constructor with both appended; the existing constructor delegates with `false, null`.
- Produces: controller status text for `reusing`: key `GPU_PHOTO.reusing` = `Using the loaded home\u2026 {0}` (elapsed `m:ss`, as `loading`).
- Produces: `PhotoSize.rendersAsDefault(Camera.Lens lens) -> boolean` (true for NORMAL, FISHEYE, SPHERICAL). The dialog shows, under the size row, key `GPU_PHOTO.lensNotYet` = `The {0} lens is not rendered yet: GPU Photo renders this view with the Default lens.` with `{0}` from `GPU_PHOTO.lensName.NORMAL` (`Normal`), `.FISHEYE` (`Fisheye`), `.SPHERICAL` (`Spherical`); blank for PINHOLE; refreshed where `updateLensSize()` runs.

- [ ] **Step 1: Write the failing tests:** `RendererMessagesTest`: a `done` with `"sceneReused": true` and `"times": {..., "start_s": 1.5}` parses to `sceneReused()` true and `startS()` 1.5; the protocol §3.4 example without them parses to false and null; `status` `reusing` keeps its phase. `GpuPhotoControllerTest.AC_40_2_aReusedSceneShowsUsingTheLoadedHome`: the scripted renderer sends `status reusing` → the status line reads `Using the loaded home… 0:0x`. `PhotoSizeTest`: `rendersAsDefault` false for PINHOLE, true for the other three.
- [ ] **Step 2:** `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew test` → they fail.
- [ ] **Step 3:** Implement; add the keys to the dialog's and controller's key lists (the key-list and ASCII tests stay green).
- [ ] **Step 4:** Add to `GpuPhotoDialogWinTest`: with the home's camera lens set to FISHEYE (on the event thread, on a copy as the test's other homes), the lens line reads `The Fisheye lens is not rendered yet: …`; with PINHOLE it is blank.
- [ ] **Step 5:** `./gradlew build` → passes. Commit: `Show a reused scene and the lens GPU Photo cannot render yet (AC-40-2)`.

### Task 6: Windows timings, the clean stop during loading, and the golden homes twice

**Files:**
- Modify: `config/tunables.json` (`checks`: `"sceneLoadMax_s": 10`, `"reRenderFirstPreviewMax_s": 10`), `plugin/src/windowsTest/java/sh3dgpu/sidecar/RendererClientWinTest.java`, `plugin/src/windowsTest/java/sh3dgpu/ui/GoldenRenderWinTest.java`, `plugin/tools/m3_check.py`
- Test: those Windows tests; `ExportConfigTest` covers the new tunables

**Interfaces:**
- Consumes: `Done.sceneReused()`, `Done.startS()`, `Status.REUSING` (Task 5); `CONFIG.tunable("checks.sceneLoadMax_s")`, `CONFIG.tunable("checks.reRenderFirstPreviewMax_s")`.

- [ ] **Step 1:** Replace `AC_07_1_aStopDuringLoadingKillsTheRendererAfterTH05` with `AC_07_1_aStopDuringLoadingEndsTheJobStoppedWithinTH05`: new client, `hello`, Example7 at Standard; stop 200 ms after the first status, which must be `loading`; assert `DONE` and `stopped`, stop → finished ≤ TH-05, the same PID still alive, VRAM `checks.vramReturnAfter_s` after the stop within `checks.vramReturnToleranceMB` of the post-`hello` reading, then a Draft render of Example7 on the same PID ends `done` and starts with `loading`. Metrics file `AC-07-1-stop-loading`.
- [ ] **Step 2:** `GoldenRenderWinTest`: after the first render of each home, click Render again with nothing changed. Tag the class's test `AC-40-1` and `AC-40-2`. Assert: first render `done.loadS() ≤ checks.sceneLoadMax_s` and `sceneReused()` false; second render: first status `reusing`, `sceneReused()` true, Render → first preview ≤ `checks.reRenderFirstPreviewMax_s`, `done`, not stopped, the requested size, not black, the home unchanged. Metrics: the existing fields for the first render plus `start_s`, and a `second` object (`phases`, `sceneReused`, `load_s`, `start_s`, `firstFrame_s`, `total_s`).
- [ ] **Step 3:** `m3_check.py --golden`: report `second` per home, and add a problem when the second render did not reuse or a bar is exceeded; `--golden` docstring and help updated.
- [ ] **Step 4:** Install the branch's renderer on Windows: `render-core/tools/install_windows.sh` → its smoke tests pass.
- [ ] **Step 5:** Run and record (Task 7 logs them):
  - `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew build windowsTest validateTestPackages` → passes.
  - `.venv/bin/python plugin/tools/m3_check.py` → exit 0 (M3 bars, the new stop test).
  - `.venv/bin/python plugin/tools/m3_check.py --golden` → exit 0; every home's first `load_s` ≤ 10 s, every second render reused.
  - `plugin/tools/windows_test.sh --select AlignmentWinTest` → AC-05-2's p95 below 2 px, expected about 1 px (record p95, p99, max).
  - If a second render does not reuse: `cmd.exe /c call "%LOCALAPPDATA%\Sunroom\renderer\sunroom-render.cmd" fingerprint "<json>"` on both job packages names the part that differs; stop and report it to the controller (an exporter ordering fix is a new task, design §6.1).
- [ ] **Step 6:** Commit: `Time the first load and the second render of the golden homes (AC-40-1, AC-40-2, AC-07-1)`.

### Task 7: Log, Suhayb's checklist, and docs

**Files:**
- Create: `docs/phase2-log.md` (Plan 1 section), `docs/superpowers/plans/2026-11-19-phase2-plan1-backlog.md`
- Modify: `CLAUDE.md` (Commands: `m3_check.py --golden` renders each home twice; the `fingerprint` CLI in the “Render a scene (CLI)” row), `docs/superpowers/specs/2026-11-18-phase2-visual-quality-design.md` (§3: the stop-during-loading item moved into Plan 1, with the reason), `docs/decisions.md` (one row: the plan's rulings and what was measured), `docs/superpowers/plans/2026-11-17-phase1-plan3-backlog.md` (mark the 1 px offset, `render_s` including the compile, stoppable loading and the lens line **Resolved** with how)

- [ ] **Step 1:** `docs/phase2-log.md`: the planning measurements above, then Task 6's results per home (first `load_s`, Render → first preview, second render's `load_s`, `start_s`, Render → first preview, VRAM after), AC-07-1's stop-during-loading numbers, AC-05-2's p95/p99/max before (2.0/2.0/5.83) and after, and `rent-A9`'s first load from its existing job package: `cmd.exe /c call "%LOCALAPPDATA%\Sunroom\renderer\sunroom-render.cmd" render "C:\Users\Suhayb\AppData\Local\Sunroom\jobs\rent-A9-20261118-200444\scene.sh3d_render.json" --preset draft` (its `done.times.load_s`; the job folder is Suhayb's and stays out of git).
- [ ] **Step 2:** Suhayb's checklist at the end of the log, click by click (CMD and PowerShell forms; SH3D closed first; plugin from the worktree's `plugin/build/libs/Sunroom-<version>.sh3p`): install the plugin; open `rent-A9`, **Tools → GPU Photo…**, see the lens line for its Fisheye camera; Standard, **Render**: note the time shown at “Exporting the home… m:ss” and when the preview appears; when done, **Render** again without changing anything: “Using the loaded home…” instead of “Loading the scene…”, the preview within about 10 s; close the dialog, reopen it, **Render**: reused again; move the camera in the 3D view, **Render**: reused; switch a lamp off, **Render**: “Loading the scene…”, a few seconds. Pass: the second render starts previewing within about 10 s; no-go: a reload with nothing changed, or a wrong image.
- [ ] **Step 3:** The backlog file lists what the tasks deferred (reviewers' minor findings), and the Phase 1 carries still open.
- [ ] **Step 4:** Commit: `Log Plan 1's measurements and Suhayb's checklist (AC-40-1, AC-40-2, AC-05-2)`.
