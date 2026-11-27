> **Frozen 27 Nov 2026.** Open items moved to `docs/backlog.html` (each item's `source` names the file and section it was first found in); this file is history and is not edited.

# Phase 2 Plan 1 (speed and framing): deferred items and carries

Extracted from the execution ledger when Plan 1's tasks finished (branch `phase2-plan1-speed`), so findings that were
deliberately deferred survive the scratch workspace. The plan is `2026-11-19-phase2-plan1-speed-framing.md`;
measurements and Suhayb's checklist are in `docs/phase2-log.md`; rulings are in `docs/decisions.md` (19 Nov row); the
protocol is `docs/protocol-v1.md`. File and line references are as of each task's review. The Phase 1 backlog
(`2026-11-17-phase1-plan3-backlog.md`) stays the place for what Phase 1 left; its items that Plan 1 resolved are marked
there, and the ones still open are listed at the end of this file.

## First: the Windows tests deleted Suhayb's GPU Photo job folders (resolved)

Found on 19 Nov 2026, during Task 6. Running the Windows dialog tests (`windowsTest`) wrote marked job folders
(`home-*`, `.sunroom-job`) into the real `%LOCALAPPDATA%\Sunroom\jobs`; GPU Photo's keep-5 prune (`client.keepJobs`)
then deleted Suhayb's own GPU Photo job folders of 18 Nov: `AlpsHotel-…`, `Modern_Flat-…`, `Modern_Office-…` and
`rent-A9-20261118-200444`. Only render outputs were lost, never homes. It was the known Phase 1 item “the home-close
test writes a job folder into the user's real `%LOCALAPPDATA%\Sunroom\jobs`” (Plan 3 backlog, Task 6), then with a cost.
The finding stays recorded in `docs/phase2-log.md` as what happened on 19 Nov.

- **Resolved 19 Nov 2026 (final fix wave A1–A3, `2b2c03d`):** GPU Photo… takes its jobs folder from the system property
  `sunroom.jobs` when it is set (`SunroomFolders.jobsRoot(environment, userHome, property)`, unit-tested in
  `SunroomFoldersTest`; unset leaves `<Sunroom>/jobs`); `plugin/tools/windows_test.sh` sets it to
  `sunroom.out/plugin-jobs` and refuses it as a `-D` argument; the home-close test, the only test that goes through
  GPU Photo… itself, asserts that its job folder lies under `sunroom.jobs` and that the user's jobs folder gained no
  folder of its unsaved home. The other Windows tests already used folders of their own. The re-run after the fix wave
  listed `%LOCALAPPDATA%\Sunroom\jobs` before and after: the same 12 entries, nothing added or deleted
  (`docs/phase2-log.md`, “Re-run after the final fix wave”).

## The branch's final fix wave (resolved)

The reviewers' findings that the controller routed to one fix wave after Task 7, and the whole-branch review's, with
the controller's rulings (the brief is in the SDD workspace, `fix-wave-brief.md`). All **Resolved 19 Nov 2026**; tests
named are in `render-core/tests` unless they are Java.

- A1–A3 (test-only jobs root): above.
- B1 (review Important 1b): a stop is now also seen right after `parse_package` and before each texture
  (`scene_loader._write_textures` raises `LoadStopped`), `a852173`. Tests: `test_should_stop_is_checked_before_each_texture`,
  `test_a_stop_between_textures_ends_loading`, `test_a_stop_while_the_package_is_parsed_ends_before_building`.
- ~~Task 4 (renderer): a stop that arrives during LuxCore's `Parse` keeps the complete scene, while
  `docs/protocol-v1.md` §6 and §7.1 say a scene being built is dropped: either align the docs or check the stop flag
  before `cache.keep`, with a test.~~ **Resolved (D2):** the docs now say it: the scene is complete and valid, so it is
  kept and saves the next load (`docs/protocol-v1.md` §6, §7.1).
- ~~Task 4: `apply_camera` failing on a cache hit ends `internal`, while on a miss it ends `bad-scene`.~~ **Resolved
  (B2, `a852173`):** the hit path maps through `error_code(error, BAD_SCENE)`;
  `test_a_camera_failure_on_the_kept_scene_maps_as_on_a_build`.
- ~~Task 4: a `MemoryError` while fingerprinting a huge `.glb` ends `bad-scene`, not `out-of-memory`.~~ **Resolved
  (B3, review Minor 2, `a852173`):** the fingerprint step maps through `error_code(error, BAD_SCENE)`;
  `test_a_memory_error_while_fingerprinting_is_out_of_memory`.
- ~~Task 4: the kept `SceneStats.notes` is a mutable list shared by every job that reuses the scene.~~ **Resolved (B4,
  `a852173`):** `SceneStats` is frozen and `notes` a tuple; the engine copies it (`list(stats.notes) + notes`);
  `test_scene_stats_cannot_be_changed`.
- B5 (review Minor 1, R8): `glb._primitive` raises `GlbError` when NORMAL or TEXCOORD_0 has another count than
  POSITION, or an index points past the last vertex; LuxCore rendered such arrays without complaint before (`done`, on
  the CPU). `a852173`; `test_glb.py::test_rejects_arrays_that_disagree`,
  `test_contract.py::test_arrays_that_disagree_with_a_matching_hash_are_bad_scene`,
  `test_engine.py::test_arrays_that_disagree_with_a_matching_hash_end_bad_scene` (`fixturegen.damage_floor`).
- B6 (Task 7 #11): the lens line names the NORMAL lens as SH3D's own photo dialog does, “Depth of field”
  (`GPU_PHOTO.lensName.NORMAL`, vendor `swing/package.properties:2026`), `a852173`; `GpuPhotoDialogWinTest` expects it
  and checks it fits (`lensNotYetFits()`).
- ~~Task 4: no test that a build failure leaves a shared cache empty.~~ **Resolved (C1, `8fe5f84`):**
  `test_a_failed_build_leaves_the_shared_cache_empty`.
- ~~Task 4: `start_s == 0.0` for a job stopped before it rendered is documented (§6) and untested.~~ **Resolved (C2,
  `8fe5f84`):** `assert_stopped_before_rendering` asserts it.
- ~~Task 5 (plugin): a leftover `System.out.println` in the new `GpuPhotoDialogWinTest` test.~~ **Resolved (C3,
  `8fe5f84`).**
- ~~Task 5: `ViewState.java:73`, the `progress()` javadoc, lacks “using the loaded home”.~~ **Resolved (D3).**
- ~~Task 6 (Windows tests): a failing second click in `GoldenRenderWinTest` loses the first render's metrics and gate
  image.~~ **Resolved (C4, `8fe5f84`):** the metrics and gate files are written after the first render and rewritten
  with `second` after the second; a failed second click is recorded as `second: {"error": …}` and rethrown, and
  `m3_check.py --golden` reports it as such.
- ~~Task 6: `RendererClientWinTest.java:323`, `next.phases().get(0)` without asserting the list is not empty.~~
  **Resolved (C5, `8fe5f84`).**
- Docs (D1–D9): the stop-latency claims corrected with measured figures (`docs/decisions.md`, `docs/phase2-log.md`, the
  design's goal 10, `docs/protocol-v1.md` §6, the Phase 1 Plan 3 backlog); protocol §6, §7.1 and §8.5 (kept scene
  after a stop during `Parse`; fingerprint vs parse failures; missing `sceneReused` / `start_s` tolerated); Suhayb's
  checklist corrected (button **Do not save**, where the m:ss shows, the 10 s bar, the slow-preview case, the Stop pass
  bar, “let it finish”, step 10's check is the reload, step 11 on Example7); CLAUDE.md names `sunroom.jobs`.

## Added by the final fix wave

- Task 6 (C6, dropped from the fix wave): about 18 metric keys are written twice in `GoldenRenderWinTest`, for the
  first render and in `secondRender()`: one shared map (test-only tidying).
- Interleave `parse_glb` and `DefineMesh` per primitive: the parse becomes stoppable between primitives and the peak
  memory drops (today the whole `.glb` is parsed into arrays before the first mesh goes to LuxCore).
- Phase 3: a client-visible “starting” phase around `RenderSession.Start()`, or a longer grace than TH-05 there, so a
  Stop during a warm `Start()` (0.64 to 2.42 s on the golden homes) does not end in the kill.
- `memoryview` slices in `glb.split_chunks` (and its callers): a miss holds about 3× the `.glb` in memory (about 1.5 GB
  for `rent-A9`).
- ~~Plan 2: version bump of the renderer and the plugin, with the “update the renderer” message (design §5).~~
  **Resolved 20 Nov 2026 (Phase 2 Plan 2):** the renderer is 0.2.0 (`5b1f662`; `test_protocol.py` checks
  `pyproject.toml`, `__init__.py` and `hello` agree), the plugin 0.2.0, so the file is `Sunroom-0.2.0.sh3p` (`5fde5ad`);
  GPU Photo refuses a renderer older than 0.2.0 with “This renderer is version {0}; GPU Photo needs 0.2.0 or later.
  Update the renderer, then restart Sweet Home 3D.” and keeps Render off (`RendererVersion`, `GpuPhotoController`;
  Windows test `GpuPhotoWinTest.aRenderer010IsRefused`).
- Re-run Phase 1's analytic GPU sub-pixel alignment check once on Windows (design §6.6 expects < 0.3 px); Plan 1
  measured whole pixels on Windows and sub-pixels only on the CPU in WSL.
- ~~A guard test that every key of the render JSON that `build_scene` reads is covered by the scene fingerprint, before
  Plan 2 adds mesh and area lights.~~ **Resolved 20 Nov 2026 (Phase 2 Plan 2, `b23ff32`):**
  `test_scene_cache.py::test_every_render_key_build_scene_reads_is_fingerprinted` records every key path `build_scene`
  reads (top level exactly `environment` and `lights`, plus `camera` and `image`, which a kept scene re-applies) and
  checks that changing each one changes the fingerprint's `render` part; it covers `lights.mesh`, `lights.area` (Task 8)
  and `environment.sky.texture` (Task 10).
- Found while fixing (B3's first test name): a LuxCore log line is scanned for “out of memory” with `_` read as a
  space, and LuxCore logs the job's paths (`[SDL] Film output definition: RGB [<job>/final.exr]`), so a job folder
  whose name holds “out of memory” or `out_of_memory` (a home called so) ends `error out-of-memory` on a good render.
  Match LuxCore's own out-of-memory messages only, or strip paths before matching.
- Found while fixing: `contract.parse_package` turns every exception into `bad-scene`, a `MemoryError` included, so
  running out of host memory while parsing a huge `.glb` is reported as a damaged scene (B3 fixed this for the
  fingerprint step only).

## From the fix wave's re-review (19 Nov 2026)

- The warm `Start()` range is quoted as “0.64 to 2.42 s” (Task 6's runs) in `docs/phase2-log.md`, `docs/protocol-v1.md`
  §6, the spec's goal 10 and the backlogs; the re-run after the fix wave measured 0.631–2.471 s (Alps Hotel 2.471 s).
  The conclusion (Alps Hotel's warm `Start()` can exceed TH-05) is unchanged; say “about 0.6–2.5 s” next time these
  docs are touched.
- `docs/phase2-log.md` says the Windows stop test's Stop lands “while the meshes are added”; with the post-parse check
  (fix wave B1) a Stop 200 ms after `loading` most likely lands inside `parse_package` and is caught after it. The same
  holds for `test_engine.py::test_stop_during_loading`'s docstring and `RendererClientWinTest.java:256`'s javadoc. The
  between-primitives path is covered by the `scene_loader` unit tests only.
- `GpuPhotoDialogWinTest`'s A3 check reads the user's real jobs folder (read-only) and could fail spuriously if Suhayb
  renders an unsaved home while `windowsTest` runs.
- `SunroomFolders.jobsRoot(…, property)` does not catch `InvalidPathException` for a bad hand-set `-Dsunroom.jobs`
  (`RendererCommand.locate` does).

## Deferred minor findings (per task)

- Task 1: `read_package` parses the JSON, `fingerprint_parts` parses the glTF, and on a miss `parse_package` parses it
  again: two `json.loads` per miss, accepted because the interfaces are fixed by the plan.
- Task 1: `read_package` holds the whole `.glb` in memory (the old code streamed the hash): one extra copy of the file,
  up to 489 MB for `rent-A9`, until `parse_package` finishes (`raw` is dropped right after loading).
- Task 1: test gaps in `test_scene_cache.py`: a change of `rootNode`, an edit of `objects` and `source` that must not
  count, and a camera node with extra keys (the exporter writes a leaf, so nothing is lost today).
- Task 1: `test_contract.py` has a stale docstring, “then `read_glb` fails”.
- Task 1: `test_engine.py::test_time_halt_counts_rendering_time_after_start_returns[0.0]` failed once under load: the
  known R-T7d timing test (Plan 3 backlog, Task 7), it needs a quiet machine.
- Task 2: `test_primitives_without_normals_or_uvs_build` covers fewer cases than its name says (add the floor with its
  normals set to `None`, and the ceiling).
- Task 2: `_rows` converts through `list(map(tuple, arr.tolist()))`; `list(zip(*arr.T.tolist()))` uses about 30 % less
  transient memory.
- Task 2: the “45 s / 3 s” figures in `scene_loader.py:5` and in a test docstring have no source pointer: point them to
  `docs/phase2-log.md`, “Measured while planning”.
- Task 3: `camera_fov_deg` and `_screen_window` both apply the longer-side rule: cross-reference them.
- Task 3: an optional case for `frac` −0.25; the docstring “window moves down, image moves up” should say it once, and
  drop the date; no test with a tiny image.
- Task 4: `renderer.log` is now created for a damaged `.glb` (the log opens after `read_package`), which
  `docs/protocol-v1.md` §7 does not say clearly.
- ~~Task 4: `start_s == 0.0` for a job stopped before it rendered is documented (§6) and untested.~~ Resolved (C2).
- Task 4: the folder-deletion test (`test_a_kept_scene_does_not_need_the_first_jobs_folder`) asserts only that a maximum
  is above 0.
- Task 4: the CLI `fingerprint` error line lacks the job's “<uri> cannot be read” prefix, and the damaged-`.glb` path of
  the CLI is untested.
- ~~Task 4: a `MemoryError` while fingerprinting a huge `.glb` ends `bad-scene`, not `out-of-memory`.~~ Resolved (B3).
  Watch: `engine.py` grew from 451 to 499 lines in Plan 1 and to 509 in the fix wave; the reuse logic is one method
  (`_load_scene`).
- Task 4: a kept scene shared between a CPU job and a GPU job is not tested (the fingerprint does not include the
  device; Task 6's GPU runs rendered each home twice on the GPU only).
- Task 5: the Windows lens test builds `lenses[]` and `names[]` as parallel arrays.
- Task 5: `GpuPhotoDialog.java` is now 779 lines (744 at Plan 3's Task 6): watch.
- Task 5: the lens line follows the current camera, not the running job's, as `lensSize` does.
- Task 5: the Windows lens test triggers the dialog's `windowActivated` listeners directly (AWT swallows a second
  activation of the active window), so SH3D's camera dialog closing is not exercised by it; Suhayb's checklist step 5 does.
- Task 5: the lens row is reserved, so the dialog is one label row (about 20 px) taller for a Default lens, with a blank
  gap under the size row; Suhayb judges it in the checklist (step 5: acceptable, or collapse).
- Task 6: `GoldenRenderWinTest.java:195` has an `assertNotNull(second)` that cannot fail.
- Task 6: `m3_check.py`'s `summarise()` does not report `AC-07-1-stop-loading` (the old kill test was not reported
  either).
- Task 6 / the ruling on the kill path: the Windows `destroyForcibly` path is no longer driven by any Windows test
  (`AC_07_1_aStopDuringLoadingKillsTheRendererAfterTH05` was replaced); the kill rule for the cold compile and for
  denoising is covered only by `RendererClientTest`'s scripted `ignore-stop` renderer and Phase 1's run of R-F5. A
  Windows test that makes the renderer ignore a stop (a test-only hook in the renderer, or a stop during a forced cold
  compile with empty caches, as `m3_check.py --cold` does) would close it.

## Phase 1 carries still open after Plan 1

From `2026-11-17-phase1-plan3-backlog.md`, which keeps the full text and the per-task minor findings of Plan 3.

- Phase 3 (AC-22-1, UC-22): an out-of-core render holds about 2.5 × the texture size in host memory; every
  `m3_check.py` run (without `--golden`) renders the AC-09-2 package again.
- AC-09-2's out-of-memory message path is proven only in WSL against the scripted renderer (R-T7b); a run with “CUDA –
  Sysmem Fallback Policy” on “Prefer No Sysmem Fallback” would exercise it on Windows.
- Watch: the TH-04 margin. The M3 run of 19 Nov had a largest gap of 0.78 s against 1 s (Phase 1: 0.77 to 0.88 s).
  Plan 2 (20 Nov, toning in NumPy on every preview): `m3_check.py` 0.741 s; with ceiling lights, mesh lights, the sky
  texture or an unlit panel 0.74 to 0.84 s; the golden homes through GPU Photo 0.59 to 0.83 s (`docs/phase2-log.md`,
  Plan 2).
- Plan 2 (look): ~~the grid pattern~~ and fireflies on small dim renders; ~~the speckles of Modern Flat at Standard~~.
  **By day resolved 20 Nov 2026 (Phase 2 Plan 2, `5a82667`):** the grid was LuxCore's Sobol buckets of 16 pixels on the
  GPU (`sampler.sobol.bucketsize` 1 now), the fireflies are clamped (`render.radianceClamp` 24158.1); Modern Flat's
  isolated speckles at Standard 10.3 → 0, every day render 0. **At night resolved in part (the final fix wave,
  `c5a1268`):** a package without sun takes `render.radianceClampNight` 1600; the night comparison renders went from
  635 / 237 / 195 speckles to 385 / 0 / 0 (`example7-night`, `modern-flat-night`, `rent-A9`), so `example7-night` keeps
  hundreds and `rent-A9`'s brightest areas are dimmer (`docs/phase2-log.md`, Plan 2; Plan 2's backlog).
- Not automated: a stop during the cold kernel compile on the real renderer, and (since Plan 1) no Windows test drives
  the client's kill path at all (above).
- Phase 3: a `denoising` status so the dialog can show “Finishing…” and disable Stop (a Stop during OIDN is not seen and
  kills a nearly finished image); previews decoded subsampled and the final image cached scaled to fit (heap use at 8k,
  the event-thread rescale; R-T4a to revisit); locating a renderer installed while SH3D runs (R-F4).
- For Suhayb's workbook: the AC-07-1 VRAM bar and the AC-09-2 wording (`docs/requirements/review.md` §6), and the
  proposals [UC-40], [AC-40-1], [AC-40-2], [TH-33] and [TH-34] (§7), which the tests read from `checks` in
  `config/tunables.json` until the workbook carries them.
- Not covered by automation (Suhayb's hands-on, `docs/phase1-gate.md` §4): “keep 3D view proportions” with a 3D view
  on screen, Export Render Scene…'s disabled state and failure dialog, Save… through the file chooser and onto a file
  another program holds open.
- Plan 3 (lenses): the lens line in the dialog is removed when the Fisheye, Spherical and Depth of field lenses render.

**Resolved by Plan 1** (marked in the Phase 1 backlog with how): the one-pixel offset (R-T8b), `render_s` and
`firstSample_s` including the cold compile (`times.start_s`), making scene loading stoppable, and the lens line in the
dialog.
