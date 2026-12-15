# Phase 2 log

Running notes for Phase 2 (design: `docs/superpowers/specs/2026-11-18-phase2-visual-quality-design.md`). One section
per plan. The renderer's protocol as built is in `docs/protocol-v1.md`; Phase 1's log is `docs/phase1-log.md`.

## Plan 1: speed and framing

Dates: 19 Nov 2026. Plan: `docs/superpowers/plans/2026-11-19-phase2-plan1-speed-framing.md`. Code: branch
`phase2-plan1-speed` (a worktree; it merges into `main` only with Suhayb's OK). Machine: Suhayb's Windows PC (RTX 3070 Ti
8 GB), driven from WSL2 through interop; renderer 0.1.0 with LuxCore (`pyluxcore`) 2.10.1, installed in
`%LOCALAPPDATA%\Sunroom\renderer` from this branch. Deferred findings:
`docs/superpowers/plans/2026-11-19-phase2-plan1-backlog.md`.

**What the plan built**

| Commit | What |
| --- | --- |
| `8218847` | The renderer reads a package's bytes once and fingerprints the scene (everything but camera, image, quality and pipeline): `contract.read_package`, `scene_cache.scene_fingerprint` (AC-40-2) |
| `b18dcda` | Meshes go to LuxCore in memory (`Scene.DefineMesh`), no PLY files; a stop is checked between primitives, so a Stop while the scene loads ends the job `done` (stopped) (AC-40-1, AC-07-1) |
| `6f3a37e` | The image moves up one row onto the pinhole projection: `scene.camera.screenwindow`, set on every job (AC-05-2, R-T8b) |
| `ee4ac5a` | The renderer keeps the last built scene in host memory between jobs (`SceneCache`); an equal fingerprint re-applies only the camera. Protocol v1, additive: status `reusing`, `done.sceneReused`, `done.times.start_s`; CLI `fingerprint` (AC-40-2) |
| `2dd931b` | GPU Photo says “Using the loaded home…” for `reusing`, reads the two new `done` fields, and shows a line when the camera's lens is not Default (AC-40-2) |
| `ad3301e` | Windows timing tests: first load and second render of the golden homes, the clean stop during loading; bars `checks.sceneLoadMax_s` and `checks.reRenderFirstPreviewMax_s` (10 s each) in `config/tunables.json` (AC-40-1, AC-40-2, AC-07-1) |

### Measured while planning

Throwaway scripts, nothing in the repo.

- **Load route** (Windows, installed renderer, Alps Hotel package `jobs\m2-alps-hotel`: 8,570 primitives, 1.83 M
  triangles): LuxCore `Parse` of the PLY files **45.0 s**; the same primitives through `Scene.DefineMesh` **2.98 s**
  (2.22 s of it converting arrays to lists of tuples); a whole build through `DefineMesh` (package, textures, meshes,
  materials, lights) **5.15 s**. pyluxcore 2.10.1 refuses NumPy arrays: `RuntimeError: Wrong data type for the list of
  vertices of method Scene.DefineMesh(): ndarray`.
- **A kept scene holds no VRAM** (same package): 2300 MB after the probe, 3517 MB while rendering, **2289 MB** with the
  session deleted and the `Scene` kept, 2289 MB after dropping it. A camera change on the kept scene (`Scene.Parse` of
  `scene.camera.lookat.*`) takes about 0 s; the second session's `Start()` → first sample took 2.63 s (4.81 s for the
  first).
- **The offset is one row** (WSL, CPU, `render_rgb` of `test_scene_loader.py`, 256 × 192, 64 spp): a horizontal wall
  edge at +0.25 and +0.5 of the vertical half-extent lands **+1.000 and +0.969 px** below the pinhole projection; a
  vertical edge at +0.25 and +0.5 of the horizontal half-extent lands −0.015 and 0.000 px from it. Windows measured
  1.0–1.3 px (R-T8b), so the cause is LuxCore's camera and film mapping, not the GPU.

### The Windows runs (Task 6, 19 Nov)

All green on the first attempt. No renderer or SH3D process was running beforehand, and none was killed.

1. `render-core/tools/install_windows.sh`: exit 0. Smoke tests `Python 3.13.17 pyluxcore 2.10.1 sunroom_render 0.1.0`;
   hello over the plugin's own command; the pre-warm ran twice, 0.84 s and 0.74 s, kernels already cached
   (`coldBefore` false, within TH-03). The installed renderer has the `fingerprint` command and the two new bars.
2. `cd plugin && ./gradlew build windowsTest validateTestPackages`: exit 0, BUILD SUCCESSFUL in 4 m 37 s. Unit tests 346,
   `integrationTest` 9, `windowsTest` 71 tests (0 failures, 0 errors, 0 skipped), `validateTestPackages` ok on all 11
   packages. Renderer tests (WSL, `pytest`): 221 passed at Task 4, 187 before the plan.
3. `.venv/bin/python plugin/tools/m3_check.py`: exit 0, `problems: []` (M3 bars as in Phase 1).
   - Warm hello 0.773 s; device line in the dialog 0.763 s; first frame 8.837 s after `render` (Phase 1 M3: 19.07 to
     20.72 s); largest gap between frames 0.78 s (TH-04 1 s; Phase 1 0.77 to 0.88 s).
   - Stop while rendering: stop → finished 0.308 s; VRAM after `hello` 2761 MB, peak 4019 MB, 3 s after the stop
     2761 MB. That is **the VRAM with a scene kept**: the stopped job had built and kept it, and the reading returned to
     the idle level (delta 0 MB, bar 100 MB; AC-07-1).
   - Crash detected after 0.236 s, shown in the dialog after 0.182 s (TH-06 2 s). Out of memory: `out-of-core` as
     before (texture need 9216 MB, device 8191 MB), the next render `DONE`.
4. `.venv/bin/python plugin/tools/m3_check.py --golden`: exit 0, `problems: []`, `GoldenRenderWinTest` 4 tests, 0
   failures, 138.5 s. Each home is rendered through GPU Photo's controller twice, at 1024 × 768, Standard; between the
   two renders nothing changes. All times in seconds. “First preview” is Render click → first preview shown, so the
   second one includes the export. Every job ended `done` on the GPU, not stopped, with no notes, an image of
   1024 × 768 that is not black, the home unchanged; VRAM peak is the whole GPU's.
5. `plugin/tools/windows_test.sh --select AlignmentWinTest`: exit 0, 2 tests, 0 failures (AC-05-2, below).

**First render of each home** (Phase 1 in brackets, M5 of 17 Nov, same homes and settings):

| Home | Read | Export | Load (`load_s`) | Start (`start_s`) | First sample | First preview | Render | Denoise | Total | Frames | Samples | VRAM peak |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `example7` | 1.162 | 3.654 | **5.506** (19.5) | 1.488 | 1.702 | 11.207 (26.8) | 10.269 | 2.207 | 21.949 (36.1) | 11 | 65 | 3142 MB |
| `modern-flat` | 0.876 | 3.768 | **5.200** (11.9) | 1.012 | 2.782 | 12.156 (18.5) | 10.070 | 2.099 | 21.444 (28.7) | 10 | 64 | 3162 MB |
| `tiny-flat-35m2` | 0.572 | 2.260 | **3.104** (7.6) | 0.641 | 2.297 | 8.068 (12.7) | 10.283 | 2.037 | 18.004 (23.0) | 11 | 65 | 3032 MB |
| `alps-hotel` | 2.022 | 2.120 | **4.751** (47.8) | 2.411 | 2.514 | 9.749 (53.1) | 6.017 | 1.983 | 15.192 (58.8) | 5 | 69 | 3136 MB |

`sceneReused` was false for all four. The first load is 3.1 to 5.5 s on every home (bar 10 s, [TH-33]); Alps Hotel,
the bar's home, went from 47.8 s to 4.75 s.

**Second render, nothing changed** (the same four homes, same renderer process):

| Home | Phases | `sceneReused` | Load (`load_s`) | Start (`start_s`) | Export | First preview | Total | Samples |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `example7` | reusing, rendering | true | 0.347 | 1.426 | 0.968 | **3.313** | 14.889 | 73 |
| `modern-flat` | reusing, rendering | true | 0.270 | 0.968 | 0.821 | **4.116** | 13.490 | 64 |
| `tiny-flat-35m2` | reusing, rendering | true | 0.153 | 0.637 | 0.573 | **3.395** | 13.582 | 67 |
| `alps-hotel` | reusing, rendering | true | 0.425 | 2.424 | 1.001 | **4.332** | 9.618 | 65 |

Every second render reused the kept scene on the first try (the export is deterministic: no fingerprint diagnosis was
needed), and its first preview came 3.3 to 4.3 s after the click against the 10 s bar ([TH-34]; the design expected 5
to 7 s). The second render's `load_s` is only reading and fingerprinting the package (0.15 to 0.43 s). What is left on
the reuse path: the export (0.6 to 1.0 s with the JVM warm), that read, the GPU session's start (`start_s` 0.64 to
2.4 s) and the first samples. The golden test does not read VRAM after each render; the reading with a kept scene is
the AC-07-1 one in item 3.

`render_s` and `firstSample_s` keep their Phase 1 meaning (a cold kernel compile inside `Start()` is part of them);
`start_s` is the time inside `Start()`, so `render_s − start_s` compares a cold and a warm run. Only warm starts were
timed in this plan (the `--cold` run was not repeated).

### Re-run after the final fix wave (19 Nov)

The whole-branch review's fixes, with the controller's rulings (every item is marked Resolved in the Plan 1 backlog):

| Commit | What |
| --- | --- |
| `2b2c03d` | A test-only jobs root: GPU Photo… reads `-Dsunroom.jobs`, `windows_test.sh` sets it to `sunroom.out/plugin-jobs`, and the home-close test checks its job folder lies there (UC-04) |
| `a852173` | A stop is also seen after the package is parsed and between textures; a camera failure on a kept scene and a fingerprint failure map like a build failure (`bad-scene`, out of memory told apart); `SceneStats` frozen; the `.glb` reader refuses NORMAL or TEXCOORD_0 counts other than POSITION's and an index past the last vertex (R8); the lens line names the NORMAL lens “Depth of field”, as SH3D does (AC-07-1, AC-40-2) |
| `8fe5f84` | Test gaps: a failed build empties the shared cache, `start_s` 0.0 for a job stopped before rendering, the golden test keeps the first render's metrics when the second click fails (AC-07-1, AC-40-1, AC-40-2) |
| `55cf3d5` | Docs: where a stop is not seen in time (above, AC-07-1), the protocol's kept-scene rules, this checklist |

Runs in this order; before each Windows run no SH3D, Java or Python process was running, and none was killed.

1. WSL: `render-core/.venv/bin/pytest -q render-core/tests` 238 passed (221 before the wave);
   `cd plugin && ./gradlew build` BUILD SUCCESSFUL (unit tests 347, `integrationTest` 9, `validateTestPackages` ok).
2. `render-core/tools/install_windows.sh`: exit 0. Smoke tests `Python 3.13.17 pyluxcore 2.10.1 sunroom_render 0.1.0`;
   hello over the plugin's own command (RTX 3070 Ti, 8191 MB, driver 621.01, OptiX); pre-warm 0.83 s and 0.75 s,
   kernels already cached (`coldBefore` false, within TH-03). The installed package carries the fix wave.
3. `cd plugin && ./gradlew windowsTest validateTestPackages`: exit 0, BUILD SUCCESSFUL in 4 m 23 s; `windowsTest` 71
   tests, 0 failures, 0 errors, 0 skipped; `validateTestPackages` ok on all 11 packages. The home-close test's job
   folder was `%TEMP%\sunroom-wintest\out\plugin-jobs\home-20261119-033012` (back in WSL under
   `plugin/build/windows-out/plugin-jobs/`), and the user's jobs folder gained none. The lens test passed with “Depth of
   field” (the line fits the dialog). Stop during loading: stop → finished 0.482 s, phases `[loading]`, the same
   process, VRAM delta −1 MB, the next render `done` (`[loading, rendering]`, `load_s` 5.235).
   **`%LOCALAPPDATA%\Sunroom\jobs` before and after the run: the same 12 entries with the same times** (`ac-09-2`,
   `home-20261119-015607`, `-015641`, `-015719`, `-015750`, `-020756`, the five `m2-*`, `m3-cold`): nothing added,
   nothing deleted. Unchanged again after step 4.
4. `.venv/bin/python plugin/tools/m3_check.py --golden`: exit 0, `problems: []`, `GoldenRenderWinTest` 4 tests, 0
   failures, 141.4 s. Every job `done` on the GPU, not stopped, no notes, 1024 × 768, not black, the home unchanged.

**First render of each home, re-run** (Task 6's figures above stay as they were):

| Home | Read | Export | Load (`load_s`) | Start (`start_s`) | First sample | First preview | Render | Denoise | Total | Frames | Samples | VRAM peak |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `example7` | 1.101 | 3.666 | **5.284** | 1.443 | 3.098 | 12.477 | 11.500 | 2.241 | 23.035 | 11 | 76 | 3257 MB |
| `modern-flat` | 0.817 | 3.282 | **5.155** | 1.015 | 2.651 | 11.483 | 10.850 | 2.157 | 21.769 | 11 | 70 | 3277 MB |
| `tiny-flat-35m2` | 0.554 | 2.632 | **3.079** | 0.656 | 2.304 | 8.445 | 10.585 | 2.231 | 18.863 | 11 | 66 | 3147 MB |
| `alps-hotel` | 1.941 | 2.542 | **4.807** | 2.471 | 2.576 | 10.275 | 6.042 | 2.062 | 15.811 | 5 | 69 | 3251 MB |

**Second render, nothing changed, re-run:**

| Home | Phases | `sceneReused` | Load (`load_s`) | Start (`start_s`) | Export | First preview | Total | Samples |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `example7` | reusing, rendering | true | 0.341 | 1.498 | 0.880 | **4.777** | 14.891 | 72 |
| `modern-flat` | reusing, rendering | true | 0.270 | 0.978 | 0.734 | **4.032** | 13.686 | 65 |
| `tiny-flat-35m2` | reusing, rendering | true | 0.147 | 0.631 | 0.587 | **3.437** | 13.524 | 65 |
| `alps-hotel` | reusing, rendering | true | 0.434 | 2.432 | 1.111 | **4.435** | 10.005 | 69 |

First load 3.1 to 5.3 s (Task 6: 3.1 to 5.5 s; bar 10 s, [TH-33]); every second render reused the scene, first preview
3.4 to 4.8 s (Task 6: 3.3 to 4.3 s; bar 10 s, [TH-34]). The `.glb` reader's new checks (B5) did not slow the first
load. Warm `start_s` 0.63 to 2.47 s over the eight renders (Task 6: 0.64 to 2.42 s).

### AC-07-1: a Stop while the scene loads

`RendererClientWinTest.AC_07_1_aStopDuringLoadingEndsTheJobStoppedWithinTH05` (metrics `AC-07-1-stop-loading.json`):
new client, `hello`, Example7 at Standard; Stop is sent 200 ms after the first status (`loading`, which came 0.317 s
after the render was sent). Result:

- the job ended `done`, stopped; the phases at the stop and at the end are both `[loading]`, 0 frames;
- **stop → finished 0.492 s** (TH-05 2 s); in the earlier full `windowsTest` run 0.481 s;
- the same process (PID 21116) is alive after the stop, and the next render ran on it (no kill, no restart);
- VRAM after `hello` 2761 MB, 3 s after the stop 2761 MB, **delta 0 MB** (bar 100 MB);
- the next Draft render of Example7 ended `done`, phases `[loading, rendering]`, `load_s` 5.499, 11.608 s in all
  (earlier run: load 5.297, 12.61 s).

Phase 1's kill-path test of the same situation ended `STOP_TIMEOUT` after 2.0 to 2.1 s, with a new process after it.

**What this changes in the coverage of the kill rule.** The Windows test
`AC_07_1_aStopDuringLoadingKillsTheRendererAfterTH05` (ruling R-F5) was replaced by the one above, because a stop
during loading no longer needs the kill. The client's kill rule itself is unchanged (a stop not answered within TH-05
kills the renderer's process tree); it still applies to the stops the renderer cannot see in time: always the cold
kernel compile inside `Start()` and denoising, and on a large home possibly a stop in loading's uninterruptible
windows (next paragraph). **No Windows test drives it any more.** It is covered only by the WSL scripted-renderer
tests (`RendererClientTest`, the `ignore-stop` renderer: `AC_07_1_aStopThatIsNotHonouredKillsTheRendererAfterTH05` and
`closeKillsARendererThatIgnoresByeAfterTH05`) and by the Phase 1 Windows run of R-F5 (`docs/phase1-log.md`, M3). The
Phase 1 records (`phase1-gate.md`, `phase1-log.md`, the R-F5 row of `decisions.md`) keep their text and still name the
old test.

**Where a stop is not seen at once (corrected by the final fix wave, 19 Nov).** The test above sends its Stop while
the meshes are added, where the job checks between primitives. After the fix wave the job also checks right after the
package is parsed and before each texture. Not interruptible, so a stop there is seen only when they end: reading and
hashing the package (with the fingerprint, 0.15 to 0.43 s on the golden homes, the reused `load_s` above);
`parse_package`, which reads the `.glb`'s arrays (Alps Hotel's 170 MB package, 8,570 primitives: 1.0 to 1.1 s in the
whole-branch review, 0.78 to 0.94 s after the fix wave, both in WSL; larger homes longer); LuxCore's `Parse` of the
scene; and a warm `RenderSession.Start()` (`start_s` 0.64 to 2.42 s in the runs above, Alps Hotel 2.41 and 2.42 s);
besides the cold kernel compile and denoising. So a Stop in the first seconds of loading a large home, or just as
rendering starts, can still end in the client's TH-05 kill (“The renderer did not stop in time…”), which also drops
the kept home: the next Render starts a new renderer and loads the home again. A stop that comes during LuxCore's
`Parse` finds the scene complete and keeps it (`docs/protocol-v1.md` §6, §7.1).

### AC-05-2: the one-pixel offset

`AlignmentWinTest.AC_05_2_gpuEdgesLieWithinTH09OfThe3DView` (the Phase 1 test home of flat-coloured walls and boxes,
1024 × 768 Standard, edges thinned, the 95th percentile of the distance from each 3D-view edge pixel to the nearest
GPU edge pixel; TH-09 2 px):

| | p50 | p90 | p95 | p99 | max | 3D-view edge pixels | GPU edge pixels |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Phase 1 (17 Nov) | 1.0 | 2.0 | **2.0** | 2.0 | 5.83 | 11 375 | 14 309 |
| Plan 1 (19 Nov) | 0.0 | 1.0 | **1.0** | 1.0 | 4.0 | 11 375 | 14 202 |

75 samples. AC-05-2 now passes with a margin (p95 1.0 px against 2 px) where Phase 1 passed exactly at the limit. The
measure counts whole pixels, so the sub-pixel check against the analytic projection of Phase 1 (1.0 to 1.3 px low) was
not repeated on Windows; the same fix measured on the CPU in WSL puts horizontal and vertical edges within 0.045 px of
the pinhole projection in six cases, three image shapes at two positions
(`test_edges_land_on_the_pinhole_projection`, tolerance 0.1 px; before the fix about +1.0 px). Example7 (logged, not
asserted): p95 50.249, p99 101.828, max 208.435 px (Phase 1: 48.4, 87.3, 206.5); as in Phase 1 that comes from edges
with no counterpart in the other image (lighting and textures), not from framing.

### A finding: the Windows tests deleted Suhayb's GPU Photo job folders

After Task 6 ran the Windows dialog tests, `%LOCALAPPDATA%\Sunroom\jobs` held only test folders, and Suhayb's own
GPU Photo job folders of 18 Nov were gone: `AlpsHotel-…`, `Modern_Flat-…`, `Modern_Office-…` and
`rent-A9-20261118-200444`. The cause is a known Phase 1 backlog item (Plan 3 backlog, Task 6): the Windows dialog tests
write job folders (`home-*`, marked `.sunroom-job`) into the real `%LOCALAPPDATA%\Sunroom\jobs`, and GPU Photo keeps
only the `client.keepJobs` (5) newest marked folders, so the tests' folders pushed his out through the keep-5 prune.
**Only render outputs were lost, never homes** (a job folder holds the exported package and the images of one render).
It was the first item of the Plan 1 backlog. **Fixed in the final fix wave** (`2b2c03d`): GPU Photo… takes its jobs
folder from the system property `sunroom.jobs` when it is set, `plugin/tools/windows_test.sh` sets it to
`sunroom.out/plugin-jobs` (inside the test stage, copied back to `plugin/build/windows-out/plugin-jobs`), and the
home-close test (`GpuPhotoDialogWinTest.closingTheHomeWhileItRendersClosesItsDialogAndStopsTheJob`), the only test that
goes through GPU Photo… itself, checks that its job folder lies there and not in `%LOCALAPPDATA%\Sunroom\jobs`. The
other Windows tests already wrote to folders of their own. The test folders of 19 Nov (`home-*`, 01:56 to 02:07) stay
in his jobs folder; nothing deletes them but GPU Photo's own prune. The re-run after the fix wave left the folder
unchanged (“Re-run after the final fix wave”, step 3).

### rent-A9 (from Suhayb's check)

The `rent-A9` job package of 18 Nov no longer exists (the finding above), so there is no automated number for it. The
design asks for its times, by hand (§6.1, calls 10 and 11). Suhayb's checklist (steps 6 and 7) fills this row; before
Plan 1, `rent-A9` loaded for about a minute (Suhayb), 7,595 primitives, `.glb` 489 MB.

| Render | Export (“Exporting the home…”) | Render → first preview | Reused? |
| --- | --- | --- | --- |
| First (19 Nov 21:50:44, Standard 1920 × 1080; from the logs) | 2–3 s | not timed; the scene was loaded about 15.3 s after the render message and the render threads started 18.4 s after it (see below) | no (loaded: 148 textures read) |
| Second, nothing changed (19 Nov 22:04:19, Draft 1920 × 555; Suhayb's stopwatch) | 3 s | 7 s (done at about 10 s) | yes: “Using the loaded home…”, no texture read in `renderer.log` |

How the first row was read: by the time of the checklist the renderer had kept `rent-A9` since a render of 21:50, so
the checklist's step 6 render already reused it (all three checklist renders, 22:04:19, 22:04:34 and 22:05:00, read no
texture). The first load is the 21:50:44 job: client log `renderer-stderr.log` (render message 21:50:46.724) against
LuxCore's own clock in the job's `renderer.log`, whose zero is 21:50:28.2 (from the four reused jobs, whose first
LuxCore line comes right after their render message): `Preprocessing DataSet done` at 33.875 s, `Starting 1 OpenCL
render threads` at 36.906 s. So **`rent-A9`'s first load is about 15 s**, above the 10 s that the golden homes meet
([TH-33], Alps Hotel 4.75 s); it has 148 textures (Alps Hotel 46). The export (2–3 s) is not the longer wait, so the
design's §6.1 condition (a slow export comes back to Suhayb) is not met; the slow first load is reported to him with
Plan 2's checklist.

**`rent-A9`'s camera is not a fisheye.** Its saved observer camera (`Home.xml`) and every job of 19 Nov have the
**Default** lens (`PINHOLE`, `"lens": "pinhole"` in the package) with a 120° field of view (`fieldOfView` 2.0944).
The stretched look of 18 Nov is that wide pinhole, which SunFlow renders the same way; the design's premise “`rent-A9`
uses a 120° fisheye” (§1 item 4, §6.7) was wrong, and Plan 3's fisheye work does not change `rent-A9`'s image.

The dialog's blank lens row, for Default lenses (design call 7; Task 5 chose a reserved row so the preview does not jump
when the lens changes): kept as built. Suhayb's step 5 screenshot shows the blank row for the Default lens, and his
step 5 re-check shows the Fisheye line and `(lens: 1920 × 1920 px)` once the lens is Fisheye; he did not ask for the
row to collapse.

### Suhayb's checklist: results (19 Nov 2026)

**Go.** Steps 1–2: the installed `Sunroom-0.1.0.sh3p` is byte for byte `main`'s build after the Plan 1 merge. Step 4:
the device line names the RTX 3070 Ti, 8 GB, driver 621.01, LuxCore 2.10.1, OptiX; the lens row is blank, which is
right for `rent-A9`'s Default lens (above). Step 5: the blank row for Default, and the Fisheye line with the lens size
after **Create photo…** set the lens to Fisheye (his first try rendered before the switch reached the camera: the
packages of 22:04 and 22:05 are all `pinhole`). Steps 6–7: the `rent-A9` rows above. Step 8: pass (reused after the
dialog was closed and reopened). Step 9: pass (the camera moved between 21:52 and 22:04, and the render reused the
home). Step 10: pass (a lamp at 0 → “Loading the scene…”). Step 11: Example7 **stopped cleanly** (“Stopped after
m:ss”, no kill), and Render worked again. Step 12: go. Also seen: white speckles across his Standard render of
`rent-A9` (fireflies; Plan 2 Task 5).

### Where Plan 1 leaves the criteria

| Criterion | Status | Evidence | Measured vs bar |
| --- | --- | --- | --- |
| [AC-40-1] first load | **Met** on the golden homes | `GoldenRenderWinTest` (tag AC-40-1), `m3_check.py --golden` | Alps Hotel `load_s` 4.751 s (47.8 s in Phase 1), all four 3.1 to 5.5 s; bar [TH-33] 10 s |
| [AC-40-2] unchanged home | **Met** on the golden homes; `rent-A9` by Suhayb's hand | same test (tag AC-40-2); WSL: `test_engine.py` reuse tests, Review Focus 1 to 5 | all four reused, first preview 3.3 to 4.3 s; bar [TH-34] 10 s |
| AC-05-2 | **Passed with margin** | `AlignmentWinTest` | p95 1.0 px (was 2.0), TH-09 2 px |
| AC-07-1 | **Still passes**, now also for a Stop while loading | `RendererClientWinTest` (stop while rendering with a scene kept; stop during loading) | VRAM delta 0 MB (bar 100 MB); stop → finished 0.308 s and 0.492 s (TH-05 2 s) |

[AC-40-1], [AC-40-2], [TH-33] and [TH-34] are proposals in `docs/requirements/review.md` §7 until Suhayb's workbook carries
them; the tests read the bars from `checks` in `config/tunables.json`.

### Suhayb's checklist

Commands are for **Windows CMD** (Command Prompt) unless marked PowerShell; type them on Windows, not in WSL. The
renderer is installed and current: this branch's, reinstalled on 19 Nov 2026 after the final fix wave
(`render-core/tools/install_windows.sh`); only the plugin needs installing, the file `Sunroom-0.1.0.sh3p` (step 2).
Use a stopwatch (your phone) for steps 6 and 7, and write the numbers down: they go into the “rent-A9” row above.
Take a screenshot of the dialog in steps 4 and 5.

1. **Save any GPU Photo image you want to keep, before the checks.** GPU Photo's job folders are temporary: it keeps
   the five newest in `%LOCALAPPDATA%\Sunroom\jobs` and deletes older ones. On 19 Nov the Windows tests wrote into that
   folder and the prune deleted four of your folders (finding above); the fix wave stopped that (the tests now write
   their job folders under their own output folder), so from now on only your own GPU Photo renders count towards the
   five. In CMD:

   ```
   explorer "%LOCALAPPDATA%\Sunroom\jobs"
   ```

   Each `<home>-<yyyyMMdd-HHmmss>` folder has a `final.png`. As of 19 Nov the folder holds only test folders (`home-*`,
   the four of 18 Nov are gone), so there is probably nothing to copy; if one is yours, copy its `final.png` somewhere
   safe. Click **Save…** (PNG or JPEG) in the GPU Photo dialog on every image you want to keep: the checks below make
   new folders, and the keep-5 rule deletes the oldest.
2. **Install the plugin from `main`.** Close every SH3D window first, then open Task Manager (Ctrl+Shift+Esc),
   **Details**, and check that no `SweetHome3D.exe` is left: SH3D runs as one process, a new start hands over to a
   running one, and it holds the plugin file open. In **CMD**:

   ```
   copy /Y "\\wsl.localhost\Arch\home\suhayb\repos\sh3d\plugin\build\libs\Sunroom-0.1.0.sh3p" "%APPDATA%\eTeks\Sweet Home 3D\plugins\"
   ```

   or in **PowerShell**:

   ```
   Copy-Item -Force "\\wsl.localhost\Arch\home\suhayb\repos\sh3d\plugin\build\libs\Sunroom-0.1.0.sh3p" "$env:APPDATA\eTeks\Sweet Home 3D\plugins\"
   ```

   The file is the build of `main` after Plan 1 was merged (19 Nov, the final fix wave included; the name stays
   `Sunroom-0.1.0.sh3p`, so it replaces the Phase 1 one). Start SH3D: **Tools** shows **GPU Photo…** and **Export Render
   Scene…**.
3. **Open `rent-A9`.** **File → Open…**, pick your `rent-A9` home. Leave the 3D view alone. When you close the home at the
   end, answer **Do not save** to any question: the checks change it (a lamp, the lens) and none of that should reach
   your file.
4. **GPU Photo and the lens line.** **Tools → GPU Photo…**. Within a second or two the device line names the GPU
   (`NVIDIA GeForce RTX 3070 Ti · 8 GB · driver … · LuxCore 2.10.1 · OptiX`). `rent-A9`'s camera uses the Fisheye lens, so
   a line under the size row reads **The Fisheye lens is not rendered yet: GPU Photo renders this view with the Default
   lens.** (The size row also shows the lens size, as before.) Pass: the line is there (a long one is cut with “…”;
   hover it to read all). No-go: no line for a Fisheye camera. If the camera shows another lens, the line names that
   one; if it is the Default lens there is no line: set Fisheye in step 5 and look then.
5. **Judge the blank row (screenshot).** When the lens is Default, GPU Photo keeps the line's row but leaves it blank,
   so the preview does not jump when the lens changes. To see it, leave GPU Photo open and, in SH3D's own window, open
   **3D view → Create photo…** (SH3D's photo dialog). Drag **Quality** to **Best** (far right): the **Lens:** row
   appears. Set **Lens:** to **Default**, close that dialog with its window's close button (do not click **Create**: it
   starts a SunFlow render), and click the GPU Photo window (or **Tools → GPU Photo…**: it comes to the front, no
   second dialog opens). The row under **Size:** is now an empty gap of about one line before **Quality:**
   (screenshot). Then set **Lens:** back to **Fisheye** the same way (**Create photo…**, **Lens:**, close, GPU Photo to
   the front): the line returns and the preview and buttons stay where they were. Tell Claude: **acceptable**, or
   **collapse** (the row would be hidden for the Default lens, so the dialog grows by one line when the lens is not
   Default and the preview moves then).
6. **Render once, note the first render (AC-40-1).** In GPU Photo pick **Standard** and click **Render**, starting the
   stopwatch at the click. **Exporting the home…** and **Loading the scene…** show m:ss counted from the click;
   **Rendering…** shows none (the time since the click is beside the progress bar). Write down:
   - **Export:** the m:ss on **Exporting the home…** just before it is replaced by **Loading the scene…** (the export,
     plus the renderer reading the package);
   - **Loading:** the m:ss on **Loading the scene…** just before it is replaced by **Rendering…** (before this work:
     about a minute for the load alone);
   - **First preview:** the stopwatch when the first picture shows in the preview.

   Let it finish (**Done in m:ss**). This first render of `rent-A9` is not a go/no-go (there was no automated number for
   it; these are the figures for the log), but the bar for a first load is 10 s ([TH-33]; the golden homes load in 3 to
   6 s): if **Loading the scene…** lasts longer than 10 seconds, tell Claude the number.
7. **Render again, nothing changed (AC-40-2).** Do not touch the home, the 3D view or any setting. Click **Render**,
   stopwatch at the click. Pass:
   - the status line reads **Using the loaded home…** and never **Loading the scene…**;
   - the first picture shows within about 10 seconds of the click;
   - the image is the same view as the first one (same framing, furniture and colours).

   Write down the export m:ss and the stopwatch at the first picture again. Let it finish. No-go: **Loading the
   scene…** appears with nothing changed, or the image differs from the first one. If the line did read **Using the
   loaded home…** but the picture came after more than 10 seconds, that is not a no-go for reuse (the scene was
   reused; most likely **Exporting the home…** took most of the time), but report the number to Claude, with the
   export m:ss (the design, §6.1, brings a slow export back to you before more is planned).
8. **Close and reopen the dialog.** After the render ends, close GPU Photo with **Close**, then **Tools → GPU Photo…**
   and **Render**; let it finish (**Done in m:ss**). Pass: **Using the loaded home…** again (the renderer keeps the
   home while SH3D runs, not the dialog). No-go: **Loading the scene…**.
9. **Move the camera.** In the 3D view, drag with the mouse (or use the arrow keys) to turn or move the view a little.
   **Render**, and let it finish. Pass: **Using the loaded home…**, and the image shows the new view. No-go: a reload,
   or the old view.
10. **Change the home: a lamp off.** In the plan, double-click a lamp (a light: its dialog has **Light power (%)**),
    set **Light power (%)** to 0, **OK**. **Render**, and let it finish. Pass: **Loading the
    scene…** for a few seconds (the change is noticed and the home is read again). That reload is the check: a daytime
    render may not show the lamp's light at all, so whether the lamp looks off does not count. No-go: **Using the
    loaded home…** after the change (the image would be of the old home).
11. **Stop while it loads, on Example7.** Open Example7 from your golden copies: **File → Open…**,
    `%USERPROFILE%\Documents\Sunroom golden\SweetHome3DExample7.sh3d` (it opens in a window of its own; `rent-A9`
    stays open). In Example7's window, **Tools → GPU Photo…**, **Render**, and click **Stop** while the status line
    shows **Loading the scene…** (after **Exporting the home…**, for about 5 seconds). The status line shows
    **Stopping…** at once. Pass: **Stopped after m:ss** replaces **Stopping…** within 2 seconds of the click, and
    **Render** works again (click it and let it finish). No-go: **Render** does not work again. If instead the message
    “The renderer did not stop in time, so it was closed…” appears, that is not a no-go: it can happen, Example7
    included, when the Stop lands while the renderer reads the home's package or just as rendering starts, and the next
    **Render** starts a new renderer and loads the home again (by design). Tell Claude which of the two you saw, then
    click **Render** and check that it works. Close Example7 and answer **Do not save**.
12. **Go / no-go.** Close `rent-A9` and answer **Do not save**. Tell Claude “go” or “no-go”, with the numbers from steps
    6 and 7, the verdict of step 5 (acceptable or collapse) and what you found. Claude records them in the `rent-A9` row
    above and in `docs/decisions.md`. A go lets the branch be merged into `main` (with your OK) and Plan 2 (look) start.

## Plan 2: look

Dates: 19–20 Nov 2026. Plan: `docs/superpowers/plans/2026-11-19-phase2-plan2-look.md` (approved by Suhayb on 19 Nov with
its rulings). Code: branch `phase2-plan2-look` (a worktree; it merges into `main` only with Suhayb's OK). Machine:
Suhayb's Windows PC (RTX 3070 Ti 8 GB, driver 621.01), driven from WSL2 through interop; renderer **0.2.0** with
LuxCore (`pyluxcore`) 2.10.1 and OptiX, installed in `%LOCALAPPDATA%\Sunroom\renderer` from this branch; plugin
**0.2.0** (`Sunroom-0.2.0.sh3p`). Deferred findings: `docs/superpowers/plans/2026-11-19-phase2-plan2-backlog.md`. Every
comparison, clean-check and denoise folder named below lies under `%LOCALAPPDATA%\Sunroom\compare\` on that PC (never
in `jobs\`); the images are not in git, only their paths.

**What the plan built**

| Commit | What |
| --- | --- |
| `462f589` | SunFlow references and comparison packages by script: `ComparisonCases` (the golden homes, Suhayb's own homes from the git-ignored `golden/local-scenes.json`, two night variants, Modern Flat with the ceiling light off), `SunflowReference` (SH3D's own `PhotoRenderer`, cached), `ComparisonWinTest` (UC-31, AC-11-3) |
| `86ff002`, `f00ec38` | Each job saves its linear image as `final.npz`; `plugin/tools/compare.py` renders the packages on the Windows GPU and writes SunFlow, the GPU at a matched fixed exposure and the GPU at its own exposure side by side (`index.html`, `report.json`) (UC-31) |
| `5b1f662`, `55dd69c`, `631dc11`, `575d9cc` | Toning moves out of LuxCore into one NumPy function (`tone.py`) for previews, `final.png` and re-tones; automatic exposure with partial adaptation, filmic curve, sRGB; one OIDN run per job; protocol v1, additive: `tone` / `toned`, `frame.exposure_EV`, `done.exposure`; re-tones on one worker thread, so a `stop` is never held behind one; renderer 0.2.0 (AC-31-1, AC-31-2, AC-07-1) |
| `5bb44cf`, `fc27695` | Unlit materials show their own colour and light nothing: a faint emitter (gain 1e-4, material id 4242), two film layers, the colour put back after toning (AC-15-3, T11) |
| `d378b5b` | `tone.referenceLuminance` from the Phase 1 baseline (AC-31-1) |
| `5fde5ad`, `ee41574` | GPU Photo's **Brightness** row (−3 to +3 EV in thirds, **Auto**): re-tones a finished image without rendering, kept per home for the session; GPU Photo refuses a renderer older than 0.2.0 (“Update the renderer…”); plugin 0.2.0 (AC-31-2) |
| `5a82667` | The firefly clamp (`render.radianceClamp`), the grid pattern's fix (`sampler.sobol.bucketsize` 1), the `speckles` count (`ImageMetrics`, `clean_check.py`) (UC-20) |
| `7b33c1f`, `b23ff32` | Light-source shapes of a lamp at power > 0 are mesh lights: `lights.mesh[]` at `K_POINT · P² · area / A_REF`, spread over the primitives by area; a fully transparent one emits but is not seen (AC-11-2, AC-11-3, G10, T2) |
| `6b32d6b`, `7c8d182` | The ceiling-light option: one soft light per room with a visible ceiling (`lights.area[]`, `K_CEILING · √area`), a transparent emitter the camera does not see; GPU Photo's **Ceiling lights** box (AC-19-1, T3) |
| `c87e3de` | The home's sky texture is the environment light (an `infinite` light from SH3D's equirectangular map), the sun kept; dim at night (AC-12-3, G11) |
| `29433cd`, `06df70f`, `26d8430` | Calibration of the lights against SunFlow, the tone values and the sky gains (rulings R29, R30); contract §13's measuring procedure and `compare.py --summary` (AC-11-3, AC-19-1, AC-31-1, AC-12-3) |
| `037d56e`, `0beb936` | Criterion scenes: the checker floor (AC-15-1), the sun's shadow (AC-12-1), denoising and the proposed [TH-13c] (`denoise_check.py`, AC-20-1) |
| `990b9e6`, `3a08c2e` | Task 13: the commands, contract and protocol as built; this log and Suhayb's checklist |
| `c5a1268` | The final fix wave: the night clamp (`render.radianceClampNight` 1600 for a package without sun, R36), `clean_check.py` on dark renders, the speckle step pinned (UC-20); then the review's doc fixes |

### Measured while planning

Throwaway scripts on 19 Nov, nothing in the repo (WSL, CPU).

- **Tone in NumPy** (luminance, log-average, filmic curve, sRGB, 8-bit): 0.035 s at 1024 × 768, 0.19 s at 2048 × 1536,
  0.69 s at 4096 × 3072; `np.save` / `np.load` of the linear image 0.006 / 0.004 s at 1024 × 768.
- **pyluxcore and Pillow cannot read an EXR**, so a re-tone cannot start from `final.exr`: hence `final.npz`.
- **Mesh-light watts:** a one-sided emitting square of area `A_REF` at 60 W lit the floor 2 m below 3.98 × as much as a
  60 W `sphere` light (4.0 expected: Lambertian against isotropic at equal flux).
- **LuxCore applies `emission.power` per mesh:** the same square cut into two meshes at full power each doubled the
  light (2.00 ×); at power × area share, 1.00 ×.
- **Unlit:** `visibility.indirect.*.enable = false` did not stop a matte panel lighting the floor (25.02 against 25.01;
  22.97 for a black panel); a black panel emitting its colour at gain 1e-4 lit the floor as the black panel did
  (22.972 against 22.971), and `EMISSION` ÷ gain returned the colour under full coverage. Emission is one-sided.
- **An environment light cannot be shown without lighting:** the same flags on a `constantinfinite` light left the
  floor's light unchanged (0.800 both).
- **SunFlow, from the source:** material and light colours go in raw (only PNG textures are linearised); the image is a
  hard clip and the sRGB curve, no exposure; its sky texture is background only (observer camera only, PR:218, 268),
  shifted right with wrap-around, the mirrored half not wrapped (PR:280–283); daylight indoors is an invisible sun
  sphere plus an ambient-occlusion fill (PR:548–571); a renderer object is used for one image only.

### SunFlow references and the side by side (Tasks 1, 2)

`ComparisonWinTest` renders each case's SunFlow reference in SH3D's own `javaw.exe` (`PhotoRenderer`, best quality,
1024 × 768) and caches it in `%LOCALAPPDATA%\Sunroom\compare\sunflow\`, keyed by the home's SHA-256, size, variant and
ceiling setting; it exports the GPU package from the same snapshot clone. A reference took far longer than the plan's
3–5 minutes (with other load on the machine):

| Case | SunFlow s | Case | SunFlow s |
| --- | ---: | --- | ---: |
| `alps-hotel` | 139.4 | `modern-flat` | 3515.2 |
| `example7` | 350.0 | `modern-flat-ceiling-off` | 3797.2 |
| `example7-night` | 247.4 | `modern-flat-night` | 3993.8 |
| `rent-A9` | 272.2 | `tiny-flat-35m2` | 742.4 |

Once cached, the eight cases take about a minute (reading, export, checks). `rent-A9` (Suhayb's home,
`C:\Users\Suhayb\OneDrive\Home\rent-A9.sh3d`, read in place, never copied into the repo) ran SH3D's 2 GB heap out in the
test's package check (its `.glb` is 510 MB): the check now reads in 1 MB chunks (R13). The calibration homes' SunFlow
references (night, direct light only) took 1 to 27 s each.

**The Phase 1 baseline** (Task 2, before any look change: the pre-Task-3 renderer, LuxCore's own tone mapping, no clamp,
Sobol buckets of 16): `C:\Users\Suhayb\AppData\Local\Sunroom\compare\20261120-021630`. L̄ is
`tone.log_average_luminance` of the linear image (LuxCore's radiance units); speckles as `ImageMetrics` counts them
(below), on that run's `final.png`:

| Case | L̄ | Matched EV | Render s | Speckles |
| --- | ---: | ---: | ---: | ---: |
| `alps-hotel` | 5445.613 | −13.643 | 6.229 | 1 |
| `example7` | 385.076 | −12.854 | 11.647 | 10 |
| `example7-night` | 0.16957 | −2.143 | 10.271 | 602 |
| `modern-flat` | 29.512 | −7.878 | 10.079 | 55 |
| `modern-flat-ceiling-off` | 29.523 | −9.092 | 10.727 | 50 |
| `modern-flat-night` | 0.10449 | +1.088 | 12.220 | 333 |
| `rent-A9` | 4.1535 | −3.608 | 12.360 | 471 |
| `tiny-flat-35m2` | 98.085 | −9.984 | 10.699 | 13 |

The median L̄ of the four golden day homes, 241.581, was the first `tone.referenceLuminance`. (`modern-flat` and
`modern-flat-ceiling-off` were the same GPU package then: comparison packages carried no ceiling light until Task 11.)

### Tone and Brightness (Tasks 3, 4, 11)

The renderer tones every preview, `final.png` and every re-tone with `tone.display` (contract §13): auto_EV = log2 of
key / (L̄^a · L_ref^(1−a)), L̄ the log-average luminance without the unlit pixels, then the Narkowicz ACES fit, then
sRGB. LuxCore keeps an identity preview pipeline and one OIDN pipeline, so a job runs OIDN once (twice before).
`final.npz` holds the linear image (and the unlit layers); a `tone` message for a finished job folder re-tones it on the
re-tone worker and answers `toned`; for the running job it changes the exposure of the next previews and of the final
image. A `bye` waits at most TH-05 for a re-tone in progress, then exits 0 (a cut-off re-tone leaves `final.png` as it
was).

**Tone values** (`tone` and `sky` in `config/tunables.json`; `luminanceFloor` 0.0001 throughout):

| When | `key` | `adaptation` | `referenceLuminance` | `sky.textureGain` | `sky.textureNightFactor` | `kCeilingFactor` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Task 3 (provisional, R16) | 0.18 | 0.8 | 0.18 | | | 0.04101 |
| From the Phase 1 baseline (`d378b5b`) | 0.18 | 0.8 | 241.581 | | | 0.04101 |
| Task 10 (sky gain measured) | 0.18 | 0.8 | 241.581 | 24281 | 0.001 | 0.04101 |
| Task 11, first (`29433cd`) | 0.133 | 0.8 | 85.085 | 900 | 0.003 | 0.04101 |
| **Final** (`06df70f`, R29, R30) | **0.105** | **0.85** | **191.402** | **24281** | **0.0001** | **0.0281** |

The plan's rules, measured as contract §13 says (`compare.py --summary`), on the final values: (a) day homes' GPU over
SunFlow mean display luminance, median 0.9–1.1: **0.916** (Example7 1.522, Modern Flat 0.365, Tiny Flat 0.916, Alps
Hotel 0.488, Modern Flat with the ceiling light off 1.365); (b) night at 35–70 % of its day: **42.8 %** (Example7) and
**50.7 %** (Modern Flat); (c) flat 255 inside the window boxes at most 1 % of the image: Example7 **0 %**, Tiny Flat
**1.026 %, missed** (its sky through the window, flat white at every tone setting that keeps (a) and (b): R31). The
visible-sky check (sky boxes within 0.7–1.4 × SunFlow) is recorded, not enforced (R29): **2.89** (Example7) and **3.54**
(Tiny Flat). Night sky (Example7 at night): display luminance 0.174 in its sky box against 0.010 with no sky, 0.56 × the
lamp-lit wall, +0.15 % to the room's mean (rule: darker than the walls, under 5 %). At the first Task 11 values (sky
gain 900) (a) was 0.918, (b) 39.9 % and 49.7 %, (c) Tiny Flat 0.809 %, and Example7's sky 1.36 ×, but the rooms got 27
times less daylight and Tiny Flat turned yellow-green (blue over green 0.67 → 0.23): R29 put the physical gain back.
With the night clamp of the final fix wave (“Plan 2's final fix wave: the re-run” below): (b) 41.2 % and 49.6 %, night
sky 0.69 × the lamp-lit wall and +2.1 % to the room's mean; (a) and (c) unchanged. **Dusk** (Example7, sun at −0.070
rad, on, and −0.080 rad, off, around TH-11): room mean linear luminance ×303 and the image ×2.03 on screen (0.263
against 0.130); the step is the sky texture's night factor.

**Re-tone time** ([TH-35] proposed 2 s at 1024 × 768; `GpuPhotoWinTest.AC_31_2…`, Example7 1024 × 768 rendered at
Draft, then the slider to +1 EV):

| Run | `tone` → `toned` | Move → new image shown | `final.png` mean grey |
| --- | ---: | ---: | --- |
| Task 4 (`5fde5ad`) | 0.192 s | 0.240 s | 136.9 → 162.8 |
| Task 4 fix round (`ee41574`) | 0.186 s | 0.219 s | 136.9 → 162.8 |
| Task 13 (`m3_check.py`) | 0.146 s | 0.188 s | 114.3 → 142.2 |

In WSL on a loaded CPU a whole re-tone took about 0.75 s (toning about 0.06–0.16 s, the PNG write the rest). A renderer
0.1.0 is refused: “This renderer is version 0.1.0; GPU Photo needs 0.2.0 or later. Update the renderer, then restart
Sweet Home 3D.”, Render off, the device line still names the GPU (`aRenderer010IsRefused`).

### Clean images (Task 5)

**The grid pattern: cause and fix.** Reproduced on the fixture room at night, 320 × 240, Draft: a 4 × 4 lattice of dark
pixels (FFT peaks at period 4). LuxCore's Sobol sampler gives each GPU task a bucket of 16 pixels (a 4 × 4 Morton
block) and the task walks it one pixel per sample; PATHOCL runs 262144 tasks, so at 320 × 240 about 55 tasks share a
bucket in step and one round is about 55 samples per pixel. A halt part way through a round leaves the bucket's last
positions with tens of samples fewer, or none: per-pixel counts (LuxCore's `SAMPLECOUNT`) of 0 to 65 at a mean of 49,
14065 pixels with none at a mean of 37; OIDN turns that into the grid. The CPU never shows it (each thread holds one
bucket). None of the plan's candidates removed it (`RANDOM` sampler, OIDN prefilter, 64 samples, denoising off);
**`sampler.sobol.bucketsize` 1** does (R27): counts 39 to 46 at a mean of 42, every lattice position 41.92–41.96.
`gridPeak` (the largest non-DC FFT peak of a flat region's luma over its mean): 0.0101 to 0.24 in 13 of 34 Windows GPU
renders before, at most 0.0026 after (Windows GPU), 0.0022 (CPU), 0.0037 (WSL CUDA); `checks.gridPeakMax` = 0.0074.
Speed unchanged (Example7 Standard: 6.26 spp/s before, 6.40 after). The adaptive sampler working on the linear image
(Task 3's change) had no measurable effect on dark against bright regions (±1 spp, noise within 2 %).

**The speckle metric (R25):** a pixel whose Rec. 709 luma is more than 96 of 255 above the brightest of its 8
neighbours (`ImageMetrics.isolatedBrightPixels`, the same integer arithmetic in `clean_check.speckles`). Two adjacent
fireflies, and faint grain 32 to 64 levels above its neighbours, are not counted.

**The clamp** (`path.clamping.variance.maxvalue` = `render.radianceClamp`; N × = N × `tone.referenceLuminance` 241.581;
`clean_check.py`, Standard, three renders per value, folders `clean-20261120-035408`, `-093802`, `-094151`):

| Home | Clamp | Value | Speckles (mean of 3) | Brightest 1 % (linear) |
| --- | --- | ---: | ---: | ---: |
| Modern Flat | off | 0 | 10.3 | 1457 |
| Modern Flat | 1000 × | 241581 | 9.0 | −0.1 % |
| Modern Flat | 300 × | 72474.3 | 6.3 | −0.1 % |
| Modern Flat | **100 ×** | **24158.1** | **0** | **−0.5 %** |
| Modern Flat | 30 × | 7247.43 | 0 | −1.6 % |
| Modern Flat | 10 × | 2415.81 | 0 | −6.2 % |
| Example7 | off | 0 | 2.7 | 10528 |
| Example7 | 1000 × | 241581 | 0 | −0.9 % |
| Example7 | 300 × | 72474.3 | 0 | −1.0 % |
| Example7 | **100 ×** | **24158.1** | **0** | **−1.0 %** |
| Example7 | 30 × | 7247.43 | 0 | −3.3 % |
| Example7 | 10 × | 2415.81 | 0 | −45.2 % |

The plan's rule (the largest value with at most a tenth of the unclamped speckles and the brightest 1 % losing under
10 %) gives **100 × = 24158.1** (R26). By eye the faint ceiling grain on Modern Flat is still there at 100 ×, much less
at 30 ×, almost gone at 10 × (pixels more than 32 above the median of their neighbours: 4023 off, 3600 at 100 ×, 1063
at 30 ×, 780 at 10 ×): for Suhayb's judgement (below). The clamp costs no time.

**Speckles before and after** (the same metric): Modern Flat 10.3 → 0 and Example7 2.7 → 0 at Standard (the clamp, three
renders each); the four golden homes through GPU Photo 0 each (Task 13, below); the comparison cases from the Phase 1
baseline to the final run: day cases 1–55 → **0**, night cases 602 / 333 / 471 → 635 / 237 / 195 with the day clamp
alone (`20261120-154127`), and → **385 / 0 / 0** with the night clamp below (`20261120-165039`, the final run after the
fix wave) (`example7-night`, `modern-flat-night`, `rent-A9`). With the day clamp alone the night renders kept their
speckles: real white dots on walls and ceilings (luminance 5 to 41 in LuxCore's units, against a clamp of 24158), which
the night's automatic exposure brightens. The proposed bar ([AC-20-2], [TH-36]: at most 5 in a 1024 × 768 image,
`docs/requirements/review.md` §7) is now met by every day render and by `modern-flat-night` and `rent-A9` at night;
`example7-night` misses it (385).

**The night clamp** (ruling R36, the final fix wave, 20 Nov). A clamp chosen on day scenes sits at sun and sky
radiance; at night the fireflies are hundreds of times below it, and the night's automatic exposure brightens them. A
second value, `render.radianceClampNight`, is used for a package whose `environment.sun.enabled` is false
(`engine.radiance_clamp`); every package with the sun on keeps `render.radianceClamp`, a lamp-lit day scene included.
It was chosen by the same rule with `clean_check.py` at Standard, on copies of the three night packages of the final
comparison run (`20261120-154127`): candidates first as multiples of each image's own L̄ (`example7-night` 0.2122,
`modern-flat-night` 1.3336, `rent-A9` 6.2583), then larger ones where the highlights came back, then the candidates
near the one home that met the rule, three renders each (folders `compare\clean-night-20261120-162001` to
`clean-night-20261120-164653`, 69 renders; the brightest 1 % is the change of its mean from the mean of the unclamped
renders):

| Night home (L̄) | Clamp | × its L̄ | Renders | Speckles (mean) | Brightest 1 % | Rule |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| `example7-night` (0.2122) | off |  | 5 | 619.0 | 13.8 |  |
| `example7-night` (0.2122) | 2.122 | 10 | 1 | 0.0 | −94.3 % | misses: highlights |
| `example7-night` (0.2122) | 6.365 | 30 | 1 | 0.0 | −94.1 % | misses: highlights |
| `example7-night` (0.2122) | 21.22 | 100 | 1 | 0.0 | −90.4 % | misses: highlights |
| `example7-night` (0.2122) | 63.65 | 300 | 1 | 0.0 | −85.6 % | misses: highlights |
| `example7-night` (0.2122) | 212.2 | 1,000 | 1 | 0.0 | −72.5 % | misses: highlights |
| `example7-night` (0.2122) | 636.5 | 3,000 | 1 | 180.0 | −65.4 % | misses: speckles and highlights |
| `example7-night` (0.2122) | **1600** | 7,542 | 3 | 381.3 | −60.3 % | misses: speckles and highlights |
| `example7-night` (0.2122) | 2000 | 9,427 | 3 | 432.7 | −58.5 % | misses: speckles and highlights |
| `example7-night` (0.2122) | 2121.6 | 10,000 | 1 | 445.0 | −58.0 % | misses: speckles and highlights |
| `example7-night` (0.2122) | 2667.2 | 12,572 | 3 | 495.7 | −56.0 % | misses: speckles and highlights |
| `example7-night` (0.2122) | 6364.7 | 30,000 | 1 | 585.0 | −45.8 % | misses: speckles and highlights |
| `example7-night` (0.2122) | 21216 | 100,002 | 1 | 631.0 | −25.2 % | misses: speckles and highlights |
| `example7-night` (0.2122) | 63648 | 300,007 | 1 | 625.0 | −6.1 % | misses: speckles |
| `example7-night` (0.2122) | 212160 | 1,000,022 | 1 | 615.0 | −0.1 % | misses: speckles |
| `example7-night` (0.2122) | 636480 | 3,000,066 | 1 | 617.0 | −0.0 % | misses: speckles |
| `modern-flat-night` (1.334) | off |  | 4 | 223.0 | 159.2 |  |
| `modern-flat-night` (1.334) | 13.34 | 10 | 1 | 0.0 | −91.3 % | misses: highlights |
| `modern-flat-night` (1.334) | 40.01 | 30 | 1 | 0.0 | −76.3 % | misses: highlights |
| `modern-flat-night` (1.334) | 133.4 | 100 | 1 | 0.0 | −38.9 % | misses: highlights |
| `modern-flat-night` (1.334) | 400.1 | 300 | 1 | 0.0 | −28.6 % | misses: highlights |
| `modern-flat-night` (1.334) | 1333.6 | 1,000 | 1 | 0.0 | −10.0 % | **meets it** |
| `modern-flat-night` (1.334) | **1600** | 1,200 | 3 | 0.0 | −8.1 % | **meets it** |
| `modern-flat-night` (1.334) | 2000 | 1,500 | 3 | 1.0 | −5.9 % | **meets it** |
| `modern-flat-night` (1.334) | 2667.2 | 2,000 | 4 | 6.2 | −3.8 % | **meets it** |
| `modern-flat-night` (1.334) | 4000.8 | 3,000 | 1 | 37.0 | −1.6 % | misses: speckles |
| `modern-flat-night` (1.334) | 13336 | 10,000 | 1 | 219.0 | −0.5 % | misses: speckles |
| `rent-A9` (6.258) | off |  | 4 | 417.8 | 40.71 |  |
| `rent-A9` (6.258) | 62.58 | 10 | 1 | 0.0 | −82.5 % | misses: highlights |
| `rent-A9` (6.258) | 187.8 | 30 | 1 | 0.0 | −70.4 % | misses: highlights |
| `rent-A9` (6.258) | 625.8 | 100 | 1 | 0.0 | −57.9 % | misses: highlights |
| `rent-A9` (6.258) | **1600** | 256 | 3 | 0.0 | −51.7 % | misses: highlights |
| `rent-A9` (6.258) | 1877.5 | 300 | 1 | 0.0 | −50.8 % | misses: highlights |
| `rent-A9` (6.258) | 2000 | 320 | 3 | 0.0 | −50.4 % | misses: highlights |
| `rent-A9` (6.258) | 2667.2 | 426 | 3 | 0.0 | −48.4 % | misses: highlights |
| `rent-A9` (6.258) | 6258.3 | 1,000 | 1 | 0.0 | −40.8 % | misses: highlights |
| `rent-A9` (6.258) | 12517 | 2,000 | 1 | 73.0 | −32.7 % | misses: speckles and highlights |
| `rent-A9` (6.258) | 18775 | 3,000 | 1 | 143.0 | −28.1 % | misses: speckles and highlights |
| `rent-A9` (6.258) | 24158.1 | 3,860 | 1 | 197.0 | −25.6 % | misses: speckles and highlights |
| `rent-A9` (6.258) | 62583 | 10,000 | 1 | 344.0 | −19.2 % | misses: speckles and highlights |

**No value meets the rule on all three homes.** On `example7-night` and `rent-A9` the brightest 1 % loses more than
10 % at every clamp that takes speckles away, and the speckles are back to their unclamped count before it is within
10 %: `example7-night` −6.1 % at 63648 with 625 speckles, `rent-A9` still −19.2 % at 62583 with 344. Their brightest
pixels are largely lamps seen directly, whose linear radiance the clamp cuts: in `example7-night` the 90 pixels above
100 hold 43 % of the brightest 1 %'s sum. Only `modern-flat-night` meets the rule, from about 1330 (1333.6: −10.0 %,
on the line, one render) to about 3000 (4000.8: 37 speckles against a tenth of 223). The ruling's rule for this case
(the value that meets the rule on the most homes and gives the fewest speckles without breaking the highlight
condition there) gives **`render.radianceClampNight` = 1600** (1200 × `modern-flat-night`'s L̄), the smallest
candidate that meets it in all three of its renders with a margin: `modern-flat-night` 223 → **0** speckles, brightest
1 % −8.1 %; `rent-A9` 418 → **0**, −51.7 %; `example7-night` 619 → **381**, −60.3 %. The last two miss the highlight
condition, and `example7-night` the speckle condition too: reported, not loosened. On screen (Rec. 709 luma of
`final.png`'s 8-bit values over the unclamped render's brightest 1 %, the speckles' 3 × 3 neighbourhoods left out; one
render each): `example7-night` 229.1 → 225.7, `modern-flat-night` 202.3 → 194.0, **`rent-A9` 174.5 → 146.0** (its
brightest areas visibly dimmer: for Suhayb's eye, judgement item 1); the whole image's mean luma moves by 0.5 to 2.3
levels (the automatic exposure takes most of the lost light back: linear means −22 %, −6 % and −18 %). A value keeping
the brightest 1 % within 10 % on all three homes would have to be above 62583 (`rent-A9`), above the day clamp: it
would leave the night speckles at their unclamped counts, more than the day clamp left (`rent-A9` 197 at 24158.1). The
clamp costs no time (render s with and without it: `example7-night` 9.7–11.3, `modern-flat-night` 12.6–15.8, `rent-A9`
12.8–14.9).

### Lights (Tasks 6, 7, 8, 11)

**Mesh lights.** Modern Flat: 11 lamps → 11 entries, 14 light-source shapes, 55.1 W; Tiny Flat 35 m²: 15 lamps → 15
entries, 35.1 W; Example7 and Alps Hotel have none. Every entry's (node, material) matches the renderer's primitives
with equal area (26 golden entries checked). CPU measurements (Sobol, deterministic): mesh light of area `A_REF` against
a point light of equal watts, floor right below at 2 m, **3.971** (4.0 ± 0.2); a lamp split into 2 or 3 primitives
1.0000 / 1.0015 / 1.0011 of one piece; an invisible emitter lights the floor at 0.9999 of a visible one; a double-sided
emitter facing down 0.9999 of a single-sided one (front face only, no reversed copy).

**Ceiling light.** Modern Flat (ceiling light colour 0xD0D0D0): 6 rooms, 5 with a ceiling, 5 entries; each entry's
area equals `Room.getArea()`. At `kCeilingFactor` 0.04101 they were 40.07 m² 62.3 W, 4.15 m² 20.1 W, 16.45 m² 39.9 W,
8.34 m² 28.4 W, 14.32 m² 37.2 W (× 0.685 since R30). √area law, CPU: 9 against 36 m² rooms **1.0271** (view-factor
expectation 1.0265); absolute floor radiance under a 3 × 3 m light 2.1719 against 2.1736 computed. The emitter is fully
transparent and invisible to the camera: as an opaque emitter it left the ceiling black (0.0) and the floor 5 % darker;
transparent, the ceiling reads 0.73 and its bounce reaches the floor (+4.8 %), direct light equal within 0.02 %.
L-shaped room: one polygon of 27 m²; a bow tie: two triangles of 4 m², each lit once; a room round a hole: the ring
only (84 m² = `getArea()`).

**Calibration against SunFlow** (contract §8 has every row; run `20261120-130525-calibration`, ceiling rows at 0.0281
`20261120-134540-calibration`). Error = GPU ÷ expected − 1, expected = SunFlow's ratio × `lin(c)/c` of the colours:

| Check | Rows | Error | Within 10 % |
| --- | ---: | --- | --- |
| P² law, point white / red / warm | 12 | −0.8 to +0.2 % | all |
| P² law, mesh | 3 (+1 left out: SunFlow clipped) | +0.1 to +0.4 % | all |
| Red vs white, warm vs white | 12 | −0.9 to +0.3 % | all |
| Mesh vs point, white (`A_REF`) | 5 (+1 left out) | +2.7 to +5.7 % | all |
| Mixed room: mesh vs point | 1 | +6.5 % | yes |
| Ceiling vs point, `kCeilingFactor` 0.04101 | 2 | floor **+73.6 %**, wall **+22.6 %** (equal flux −2.1 %, −0.8 %) | no |
| Ceiling vs point, `kCeilingFactor` **0.0281** (R30) | 2 | floor **+19.0 %**, wall **−16.0 %** | no |
| √area (36/16, 16/9 m²) | 4 | floor **−35.8 %, −20.3 %** (equal flux +0.3 %, −0.6 %); wall +3.7 %, −0.2 % | floor no |
| Hue against the contract's linear colour | 44 | −0.4 to +0.9 % | all |

`K_POINT` (240 W) and `A_REF` stay. The ceiling misses are the light's shape (T3's soft light over the whole ceiling
against SunFlow's 20 cm sphere: per watt 1.77 × the floor centre, 1.24 × the far wall); no single factor brings floor
and wall within 10 % (they ask for 0.58 × and 0.82 ×), so R30 takes 0.0281 (about their geometric mean). The GPU's
ceiling-light energy equals the CPU's: `calib-ceiling-16` 0.03 % (floor) and 0.43 % (wall) apart,
`calib-point-0.5-white` 0.04 % (Task 11); the mesh light's within 0.5 % (Task 13, below). By day the ceiling light adds
3.6 % to Modern Flat's L̄ (30.107 against 29.028) and the automatic exposure takes it back (mean display luminance
0.1809 against 0.1819), where SunFlow's two images differ 3.7 ×.

### Unlit and the sky texture (Tasks 9, 10)

**Unlit.** An unlit material is a black `matte` emitting its colour at gain 1e-4 with material id 4242; the job adds
`BY_MATERIAL_ID` and `MATERIAL_ID_MASK` outputs for that id; the colour is `BY_MATERIAL_ID` ÷ (1e-4 × coverage) (R20)
and goes back over the toned image, the background at partly covered pixels un-weighted first (R21). It lights the
floor as a black panel does (1.0000, 1.0000, 1.0001 of it; a lit panel of the same colour 1.006–1.056). Edge pixels
under a white sky: within 0.65 levels of the expected blend (0.47 mean; the plan's formula 18.3 levels off). Preview cost
at 1024 × 768 with an 18 % panel: about +40 ms per preview on a quiet machine, +110 ms in a loaded GPU job, +145 ms
for a frame that is all unlit, and +13–16 ms per 0.1 s poll; on Windows the preview gaps stayed under TH-04 (Task 13,
below). Double-sided unlit primitives get a reversed copy 0.1 mm behind; an unlit surface seen through glass or in a
mirror shows black (contract §5).

**Sky texture.** The exporter builds SH3D's map (as wide as the sky image, twice as high, shifted right with
wrap-around, the bottom half the wrapped top's mirror) as one more image of the `.glb`; the renderer makes it an
`infinite` light, `gamma` 2.2, transformation `diag(1, −1, 1)` (the only one that faces as SunFlow's: identity fails the
test), the sun kept by day. `sky.textureGain` 24281 makes Tiny Flat's map light a white floor under the open sky as
`sky2` does at a 45° sun (floor Y 7757.2 against 0.31947 at gain 1; per channel the cloudy map is warmer). At night
the gain × 0.0001: visible, darker than the lamp-lit walls (above). An image the renderer cannot decode is a note and
the physical sky by day; one the exporter cannot read fails the export, as SH3D's photo does.

### Criterion scenes (Task 12)

**AC-15-1** (`AlignmentWinTest.AC_15_1_aCheckerFloorAlignsWithThe3DView`; the AC-05-2 room with a black-and-white checker
floor, 50 cm, 30°, offsets 0.3 and 0.1; TH-09 2 px):

| Scored edges | p50 | p95 | p99 | max |
| --- | ---: | ---: | ---: | ---: |
| The pattern's edges (5202 of the 3D view's 16499 edge pixels), asserted (R32) | 1.0 | **1.414** | 2.236 | 4.0 |
| Every edge, as AC-05-2 scores, logged | 1.0 | 6.083 | 27.313 | 174.385 |

The large all-edge distances are wall and box edges the 3D view keeps in its strongest 5 % and the GPU image does not
(the checker's edges and their reflections fill the GPU's 5 %); every checker line lies within 2 px. AC-05-2's own room
in the same runs: p95 1.0, max 2.236.

**AC-12-1** (`SunShadowWinTest.AC_12_1_theShadowPointsAwayFromTheSunWithinTH10`; a 10 × 10 × 200 cm box on the ground,
latitude 31.95, longitude 35.93, north 30°, 21 June 2026 13:30 UTC, top camera turned 4.4 rad): sun 37.885° high,
expected shadow −36.237° (from the exported `sun.direction`, and the same from the compass), measured **−36.233°**:
**0.005°** off (TH-10 2°); 3636 shadow pixels, elongation 19.2.

**AC-20-1** (`denoise_check.py`, Example7's comparison package, High, 1024 × 768, RTX 3070 Ti): SSIM (luma,
`bench/lux/compare.py`) of `final.png` against a reference at 4 × High's samples, denoised:

| Reference | Run folders (`compare\`) | High, denoised | High, `--no-denoise` | `denoise_s` High / without |
| --- | --- | ---: | ---: | --- |
| another seed (7, three runs; 1) | `denoise-20261120-150444`, `-150706`, `-151540`; `-150927` | **0.9436, 0.9449, 0.9449; 0.9454** | 0.525, 0.520, 0.524; 0.519 | 1.1–1.5 s / 0.0 |
| seeds 7 and 12345, one-off script | `denoise-seed-20261120-145101` | 0.9456 | | |
| the CLI's own seed (shares High's noise) | `denoise-20261120-144431`, `-144754`, `-145626`, `-151323` | 0.965, 0.966, 0.966, 0.965 | 0.548–0.560 | 1.1–1.4 s / 0.0 |

High delivers about 130 samples, the reference 4.0–4.1 × that. Two references at different seeds agree at only 0.972.
Proposed [TH-13c] **0.94** (R33; `review.md` §7).

### The final runs (Task 13, 20 Nov)

No SH3D, Java or renderer process was running before (checked with `tasklist`), and none was killed. In this order:

1. `render-core/tools/install_windows.sh`: exit 0. Hello over the plugin's command: renderer 0.2.0, LuxCore 2.10.1, RTX
   3070 Ti 8191 MB, driver 621.01, OptiX; pre-warm 0.89 s and 0.75 s, kernels already cached (within TH-03).
2. `cd plugin && ./gradlew build windowsTest validateTestPackages`: exit 0, BUILD SUCCESSFUL in 5 m 12 s. Unit tests 421
   (up to date from the last run on this tree), `integrationTest` 9, `windowsTest` **89 tests, 0 failures, 0 errors, 0
   skipped**, `validateTestPackages` ok on all 19 packages (0 validator errors, schema valid, hash ok). The plugin file:
   `plugin/build/libs/Sunroom-0.2.0.sh3p` (227,759 bytes).
3. `.venv/bin/python plugin/tools/m3_check.py`: exit 0, `problems: []`. Warm hello 0.77 s; device line 0.764 s; first
   frame 9.217 s; **largest frame gap 0.741 s** (TH-04 1 s; Plan 1 0.78 s, Phase 1 0.77–0.88 s), toning on every preview;
   stop → finished 0.436 s; VRAM after hello 1764 MB, peak 3032 MB, 3 s after the stop 1764 MB (**delta 0 MB**, bar
   100 MB); stop during loading 0.521 s, same process, delta 0 MB; crash detected 0.221 s, shown 0.299 s; out of memory
   `out-of-core` as before, the next render `DONE`; re-tone 0.146 s, shown 0.188 s; the 0.1.0 renderer refused.
4. `.venv/bin/python plugin/tools/m3_check.py --golden`: exit 0, `problems: []`, `GoldenRenderWinTest` 4 tests, 0
   failures, 139.7 s. Every home through GPU Photo's controller at 1024 × 768 Standard with its own ceiling setting
   (Modern Flat's is on), `done` on the GPU, not stopped, no notes, not black, the home unchanged.
5. `plugin/tools/windows_test.sh --select ComparisonWinTest --timeout 3600`: exit 0, 9 tests, 0 failures (every
   reference cached; 64 s).
6. `render-core/.venv/bin/python plugin/tools/compare.py`: exit 0, no notes. **Final side-by-side folder:
   `C:\Users\Suhayb\AppData\Local\Sunroom\compare\20261120-154127`** (`index.html`). `compare.py --summary` on it
   (with the no-sky night of `20261120-134732-r29night\example7-night-f0`): exit 0, the figures of “Tone and Brightness”
   above to the last digit (the GPU renders are deterministic: Task 11's final run `20261120-135605` gave the same).
7. WSL, after this task's doc edits (the schema example is an input of the unit tests): `cd plugin && ./gradlew test
   validateTestPackages` exit 0, 421 tests, 0 failures, 19 packages ok; `render-core/.venv/bin/pytest -q
   render-core/tests plugin/tools/test_compare.py` **434 passed** in 127 s on a quiet machine (load 3 to 10), the known
   time-halt flake absent: the full suite is green before the merge.

**First render of each golden home** (all times in seconds; Plan 1's re-run in brackets):

| Home | Ceiling lights | Read | Export | Load | Start | First preview | Render | Denoise | Total | Frames | Largest gap | Samples | VRAM peak | Speckles |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `example7` | off | 1.058 | 3.667 | **5.615** (5.284) | 1.487 | 13.065 | 10.141 | 1.163 | 20.956 | 10 | 0.815 | 66 | 2240 MB | **0** |
| `modern-flat` | **on** (5 rooms) | 0.818 | 3.260 | **5.408** (5.155) | 1.140 | 11.992 | 12.676 | 1.147 | 22.834 | 14 | 0.828 | 64 | 2254 MB | **0** |
| `tiny-flat-35m2` | off | 0.524 | 2.671 | **3.206** (3.079) | 0.662 | 8.836 | 12.018 | 1.085 | 19.320 | 13 | 0.826 | 74 | 2130 MB | **0** |
| `alps-hotel` | off | 1.934 | 2.280 | **4.771** (4.807) | 2.820 | 12.051 | 6.255 | 1.217 | 14.895 | 3 | 0.594 | 72 | 2224 MB | **0** |

**Second render, nothing changed:** every home `reusing, rendering`, `sceneReused` true; first preview from the click
5.139 (Example7), 4.294 (Modern Flat), 3.474 (Tiny Flat), 6.409 s (Alps Hotel) (bar 10 s, [TH-34]; Plan 1 3.4–4.8 s);
`load_s` 0.15–0.43 s; warm `start_s` 0.65–2.95 s. First load 3.2–5.6 s (bar 10 s, [TH-33]). AC-40-1 and AC-40-2 still
hold with the Phase 2 look on.

**The final comparison run** (`20261120-154127`, before the night clamp; the final fix wave's re-run, `20261120-165039`,
replaces it below; mean display luminance as contract §13; speckles by `ImageMetrics`'s metric on the GPU's
`final.png`, `gridPeak` at most 0.0029 in every case):

| Case | GPU mean display | SunFlow | GPU ÷ SunFlow | L̄ | Matched EV | Render s | Speckles |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `alps-hotel` | 0.3159 | 0.6479 | 0.488 | 4615.627 | −13.486 | 6.3 | 0 |
| `example7` | 0.3032 | 0.1992 | 1.522 | 278.643 | −12.331 | 10.0 | 0 |
| `example7-night` | 0.1299 | 0.1211 | 1.073 | 0.2122 | −2.239 | 9.9 | **635** |
| `modern-flat` | 0.1809 | 0.4958 | 0.365 | 30.107 | −7.876 | 12.6 | 0 |
| `modern-flat-ceiling-off` | 0.1819 | 0.1332 | 1.365 | 29.028 | −9.049 | 10.3 | 0 |
| `modern-flat-night` | 0.0917 | 0.4858 | 0.189 | 1.3336 | −2.366 | 12.6 | **237** |
| `rent-A9` (its own time, 23:00) | 0.1307 | 0.6744 | 0.194 | 6.2583 | −4.184 | 13.4 | **195** |
| `tiny-flat-35m2` | 0.1956 | 0.2135 | 0.916 | 104.166 | −10.027 | 10.7 | 0 |

**Gate items the task reviews left for these runs** (a scratch tool reusing `render-core/tools/win_e2e.py`'s renderer,
VRAM sampler and frame statistics, run from WSL against the installed renderer over the protocol, as the plugin
drives it; its folders under `compare\`: `gate-20261120-154423` (timing), `-154536` and `-154918` (energy), `-154641`
(non-ASCII sky folder), `-154659` (`rent-A9` without its ceiling lights)):

1. **TH-04 and AC-07-1 with the Phase 2 features on.** One renderer process per case: `hello`, the idle VRAM reading,
   a render at 1024 × 768 Standard with its halt lifted, stopped 12 s after its first preview, VRAM 3 s after the stop,
   `bye` (as `win_e2e.py` does with its plain fixture room; `win_e2e.py` itself cannot take another package):

   | Case | Phase 2 features | Frames | Largest gap | Stop → `done` | VRAM idle / peak / 3 s after the stop |
   | --- | --- | ---: | ---: | ---: | --- |
   | Modern Flat by day (its comparison package) | 5 ceiling lights, 11 mesh lights | 18 | **0.74 s** | 0.65 s | 965 / 2247 / 965 MB (delta 0) |
   | Tiny Flat by day | 15 mesh lights, the sky texture (`infinite` light) | 17 | **0.84 s** | 0.35 s | 965 / 2123 / 965 MB (delta 0) |
   | The fixture room with an unlit panel (18 % of the frame) | unlit layers read and composited on every preview | 18 | **0.84 s** | 0.55 s | 965 / 1977 / 965 MB (delta 0) |

   Every check passed (TH-04 1 s, TH-05 2 s, the VRAM bar 100 MB), the phases were `loading, rendering` (no
   `preparing-gpu`: emitters and the extra film outputs needed no new kernels), and each renderer exited 0 after `bye`.
   The unlit panel's pixels in the stopped job's `final.png` are (243, 149, 89), the sRGB of its colour exactly: the
   unlit layers work under CUDA and OptiX on Windows. Through GPU Photo's controller (step 4) Modern Flat with its
   ceiling lights on had a largest gap of 0.828 s and Tiny Flat 0.826 s; `m3_check.py`'s plain scene 0.741 s.
2. **The GPU's energy of emitters** (the calibration packages rendered by the CLI on the Windows GPU and in WSL on the
   CPU, the same settings; mean linear luminance of the 24 × 24 px patches of `patches.json`):

   | Package | Samples GPU / CPU | Floor, GPU ÷ CPU | Wall, GPU ÷ CPU |
   | --- | --- | ---: | ---: |
   | `calib-mesh-0.5` (the Outdoor light's lamp panel, 99.5 W), Standard | 81 / 64 | 1.011 | 0.987 |
   | `calib-mesh-0.5` at 256 samples per pixel (the noise of 64 taken out) | 257 / 256 | **1.005** | **0.998** |
   | `calib-ceiling-16` (26.98 W over 16 m²), Standard | 64 / 64 | **1.000** | **1.004** |

   The mesh light's energy on the GPU equals the CPU's within 0.5 % once the noise of 64 samples is out (the Standard
   pair, 1.1 % and 1.3 % apart, was noise: the GPU halted at 81 samples, the CPU at 64), as the ceiling light's does
   (Task 11: 0.03 % and 0.43 %; here 0.01 % and 0.4 %). Folders `gate-20261120-154536` (Standard) and
   `gate-20261120-154918` (256 samples).
3. **A sky-texture job in a non-ASCII folder.** Tiny Flat's package of the final run copied into
   `...\compare\gate-20261120-154641\jöb Ω sky\` and rendered over the protocol on the GPU, as the plugin sends it:
   `done`, 64 samples, no notes (no “sky texture unreadable”); the renderer wrote `lux\sky.png` in that folder and
   LuxCore read it; `final.png` (1024 × 768) differs from the final run's by 0.21 levels on average, the sky box 252.8 in
   both.
4. **Speckles per golden home.** 0 for each of the four (step 4) and for the five day comparison cases; the night cases
   635, 237 and 195 (the table above). The proposed bar, at most 5 in a 1024 × 768 image ([TH-36], `review.md` §7), is
   met by day and **missed at night**: reported, not loosened (“For Suhayb's judgement”, item 1). The final fix wave's
   night clamp took them to 385, 0 and 0 (“Plan 2's final fix wave: the re-run” below).

Also measured, for the checklist (step 5f): `rent-A9`'s comparison package rendered again with its 13 ceiling lights
taken out of the JSON (`gate-20261120-154659\rent-A9-ceiling-off`): the mean linear luminance falls by 35 % (9.73 to
6.35, L̄ 6.26 to 4.08), the mean display luminance only by 7 % (0.1307 to 0.1210), because the automatic exposure makes
up most of it; what changes is where the light falls (pools round the lamps, darker corners; 3.7 % of the pixels lose
more than half their light). Its speckles go from 195 to 319.

### Plan 2's final fix wave: the re-run (20 Nov)

The night clamp changed the renderer, so the comparison run was made again. No SH3D, Java or renderer process was
running (`tasklist`); none was killed. In this order (from WSL, the worktree's tree at `c5a1268`):

1. `render-core/tools/install_windows.sh`: exit 0; hello renderer 0.2.0, LuxCore 2.10.1, RTX 3070 Ti, driver 621.01,
   OptiX; pre-warm 0.84 s and 0.76 s (kernels cached); the installed `data/tunables.json` has `"radianceClampNight":
   1600`.
2. `plugin/tools/windows_test.sh --select ComparisonWinTest`: exit 0, 9 tests, 0 failures (references cached).
3. `render-core/.venv/bin/python plugin/tools/compare.py`: exit 0, no notes. **New final side-by-side folder:
   `C:\Users\Suhayb\AppData\Local\Sunroom\compare\20261120-165039`** (`index.html`); it replaces `20261120-154127`
   as the final run (that one stays the day-clamp-only reference until judged).
4. A no-sky night with the night clamp, for the night-sky rule: that run's `example7-night` package with the sky
   texture's gain 0, rendered by the CLI on the GPU at Standard into `...\compare\nosky-night-20261120-165335\
   example7-night-f0`: exit 0.
5. `compare.py --summary 20261120-165039 --no-sky ...\nosky-night-20261120-165335\example7-night-f0`: exit 0, no notes.
6. Speckles and `gridPeak` per case (`ImageMetrics`'s metric on each case's `gpu\final.png`, as Task 13 measured).
7. `.venv/bin/python plugin/tools/m3_check.py`: exit 0, `problems: []` (`RendererClientWinTest` 7, `GpuPhotoWinTest` 8,
   `OutOfMemoryWinTest` 1, no failures). Warm hello 0.88 s; first frame 8.933 s; **largest frame gap 0.766 s** at
   1024 × 768 Standard (TH-04 1 s; Task 13 0.741 s); stop → finished 0.676 s; VRAM after hello 1799 MB, peak 3067 MB,
   3 s after the stop 1799 MB (**AC-07-1: delta 0 MB**, bar 100 MB); stop during loading 0.632 s, delta −2 MB, the next
   render `DONE`; crash detected 0.226 s; out of memory `out-of-core`, the next render `DONE`; re-tone 0.187 s, shown
   0.231 s; the 0.1.0 renderer refused.
8. Two measurements the final review asked for, once each (a scratch tool, not committed, under
   `...\compare\drift-20261120-170033` and `...\compare\stop4k-20261120-170103`; below).
9. WSL: `render-core/.venv/bin/pytest -q render-core/tests plugin/tools/test_compare.py` **443 passed** in 227 s (under
   a load of 34 to 38 from other work; no time-halt flake); `cd plugin && ./gradlew build` BUILD SUCCESSFUL (unit tests
   424, `integrationTest` 9, `validateTestPackages` ok); `Sunroom-0.2.0.sh3p` 227,766 bytes.

| Case | GPU mean display | SunFlow | GPU ÷ SunFlow | L̄ | Matched EV | Render s | Speckles (before) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `alps-hotel` | 0.3159 | 0.6479 | 0.488 | 4618.942 | −13.486 | 7.6 | 0 (0) |
| `example7` | 0.3032 | 0.1992 | 1.522 | 278.771 | −12.332 | 10.0 | 0 (0) |
| `example7-night` | 0.1250 | 0.1211 | 1.032 | 0.1943 | −2.046 | 9.9 | **385** (635) |
| `modern-flat` | 0.1810 | 0.4958 | 0.365 | 30.106 | −7.875 | 12.3 | 0 (0) |
| `modern-flat-ceiling-off` | 0.1819 | 0.1332 | 1.365 | 29.063 | −9.050 | 10.9 | 0 (0) |
| `modern-flat-night` | 0.0897 | 0.4858 | 0.185 | 1.3008 | −2.310 | 13.1 | **0** (237) |
| `rent-A9` (its own time, 23:00) | 0.1230 | 0.6744 | 0.182 | 5.4852 | −3.959 | 13.2 | **0** (195) |
| `tiny-flat-35m2` | 0.1956 | 0.2135 | 0.916 | 104.167 | −10.026 | 10.6 | 0 (0) |

`gridPeak` at most 0.0029 in every case (0.00289, Modern Flat). The day cases are the same images as before within
noise (their L̄ within 0.12 %). The night images lose 8 % (`example7-night`), 2.5 % (`modern-flat-night`) and 12 %
(`rent-A9`) of their L̄; the automatic exposure takes most of it back (mean display luminance −3.8 %, −2.2 %, −5.9 %).

**The tone rules before and after** (contract §13, `compare.py --summary`):

| Rule | Before (`20261120-154127`) | After (`20261120-165039`) | Bar |
| --- | --- | --- | --- |
| (a) day GPU ÷ SunFlow, median | 0.916 | **0.916** | 0.9–1.1 |
| (b) night ÷ its day, mean display | 42.8 % (Example7), 50.7 % (Modern Flat) | **41.2 %, 49.6 %** | 35–70 % |
| (c) flat 255 in the window boxes | Tiny Flat 1.026 %, Example7 0 % | **1.026 %, 0 %** (missed, R31, as before) | ≤ 1 % |
| Visible sky ÷ SunFlow (recorded) | 2.89, 3.54 | 2.89, 3.54 | 0.7–1.4, not enforced |
| Night sky over the lamp-lit wall | 0.56 | **0.69** | below 1 |
| What the night sky adds to the room mean | +0.15 % | **+2.1 %** | under 5 % |
| `referenceLuminance` (median day L̄) | 191.404 | 191.469 | config 191.402 |

The night-sky figures now compare with a no-sky night rendered with the night clamp too (step 4): the clamp takes some
of the lamps' light (paths through shades and glass), not the dim sky's, so the sky's share rises; measured against the
old no-sky render (day clamp) the room mean would read −17.9 %, which mixes the two clamps. Every rule holds where it
held: (a) and (c) unchanged, (b) and the night sky within their bars.

**The automatic exposure across the previews of a night render** (`example7-night`, 1024 × 768 Standard, on the GPU:
one job in the installed renderer's own Python with `tone.display` wrapped to record each `auto_EV`; protocol
unchanged). The previews' automatic exposure falls as samples come in, and the final image is darker again:

| Preview | 1 | 2 | 3 | 5 | 6 | 8 | 10 | 12 (last) | Final (`done.exposure`) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Samples | 12 | 13 | 23 | 37 | 41 | 49 | 60 | 60 | 74, denoised |
| `auto_EV` | −1.200 | −1.267 | −1.627 | −1.794 | −1.828 | −1.875 | −1.921 | −1.963 | **−2.390** |

The first preview is **1.19 EV** brighter than the final image and the last one **0.43 EV** brighter, so at night the
image visibly darkens when the render ends. Noise lowers the log-average L̄ (dark and unsampled pixels count at the
luminance floor), and the denoised final image has none of it. No bar covers it; it is in Plan 2's backlog.

**Stop → `done` at 4096 × 3072 on the Windows GPU** (Example7's package of the run at 4096 × 3072, halt lifted, over
the protocol as the plugin drives it, stopped 12 s after the first preview): **5.42 s**, against TH-05 2 s
(`config/thresholds.json`): **missed**, reported, not fixed. `done` stopped, 9 samples, not denoised, exit 0 after
`bye`. Previews at that size come every 3.2–3.4 s (TH-04 is set at 1024 × 768), the first after 34.7 s (load 9.0 s,
first sample 22.2 s). A stop is seen only between previews, and a stopped job still writes `final.exr`, `final.npz`
and the toned `final.png` at 12.6 megapixels before `done` (toning alone about 0.7 s). At 1024 × 768 the stop takes
0.35–0.68 s.

### Rulings made during execution

The controller's rulings (R1–R36), one line each; the ledger with their reasons stayed in the scratch workspace, and the
ones that change behaviour or the contract are in `docs/decisions.md` (20 Nov row).

- R1: each comparison case folder gets a `case.json` naming its SunFlow reference, which `compare.py` reads.
- R2: references and packages take the image shape of the camera's lens (Fisheye 1024 × 1024, Spherical 1024 × 512),
  not 1024 × 768 for all.
- R3: `clean_check.py` and `denoise_check.py` render under `%LOCALAPPDATA%\Sunroom\compare\<tool>-<time>\`, never in
  `jobs\`.
- R4: “× 3” in the unlit and sky gains means LuxCore's three-component gain (g, g, g), not a factor 3.
- R5: if no single change removed the grid, park its fix and go on (not needed: R27).
- R6: the comparison cache test's 10 s bound is a named constant of the test, not a config threshold.
- R7: the full comparison run uses `--timeout 3600` (eight references take longer than the 1800 s default).
- R8: when Suhayb first replied “start” without Plan 1's checklist results, Task 1 started without them, to ask again
  at the merge; superseded the same evening, when he did the checklist (go, recorded in `d10b0be`).
- R9: `rent-A9` is `C:\Users\Suhayb\OneDrive\Home\rent-A9.sh3d`, entered in the git-ignored `golden/local-scenes.json`:
  the only `rent-A9` home found on the PC; not confirmed by Suhayb.
- R10: Task 1 committed while the Modern Flat references still rendered; the full cached run became Task 2's baseline.
- R11: `modern-flat-ceiling-off` is Modern Flat by day with the ceiling light off, the other half of AC-19-1's pair.
- R12: `rent-A9` keeps its own camera time (23:00, ceiling light on), so its case is a night image: out of the day
  median, no day pair.
- R13: the test-support package check reads large files in chunks (`rent-A9`'s 510 MB `.glb` ran the 2 GB heap out).
- R14: Task 2's Windows baseline waited for SH3D to be closed and for the Modern Flat references; Task 3 was to wait for
  it too, until R16 let it start before the baseline with a provisional `referenceLuminance`.
- R15: Task 2's three small review findings (a test that could not fail, a load-flaky check, an install hint) fixed in
  their own commit.
- R16: Task 3 ran with a provisional `tone.referenceLuminance` (0.18), set from the baseline afterwards (241.581).
- R17: Task 3's review findings 1–5 fixed together (a stop-after-re-tone test, non-finite pixels, matching the running
  job by its `job`, `compare.py`'s L̄ = the tone's).
- R18: Task 9 (unlit, Python only) ran before Task 4 while Windows was busy with the baseline.
- R19: re-tones run on one worker thread, in order, never on the thread that reads `stop`; `bye` waits at most TH-05
  for one in progress.
- R20: the unlit colour is `BY_MATERIAL_ID` ÷ (gain × coverage), not `EMISSION` ÷ gain (which fringes every unlit edge
  against a bright background).
- R21: the unlit composite un-weights the background at partly covered pixels before blending (the plan's formula
  weighted it twice).
- R22: setting the measured `referenceLuminance` needed no separate review (one number R16 defined).
- R23: the Brightness slider is off when the shown image cannot be re-toned (a crash, an error, a stop timeout), and on
  when `final.png` is unreadable but `final.npz` is there (one re-tone rebuilds the image).
- R24: `GPU_PHOTO.retoneFailed` reads “The brightness could not be applied: {0}” (the renderer's reason), plus
  `GPU_PHOTO.retoneRendererStopped`.
- R25: a speckle is a pixel more than 96 above the **brightest** of its 8 neighbours (the brief's median version
  counted every bright corner and line).
- R26: the firefly clamp is the plan's rule's value, 100 × `referenceLuminance` = 24158.1; the 30 × note goes to Suhayb.
- R27: the grid fix `sampler.sobol.bucketsize` 1 is accepted, though not in the plan's list of changes to try.
- R28: the CPU grid test stays as the plan wrote it (a smoke test: the CPU never had the grid); the bucket-size test is
  the deterministic guard.
- R29: `sky.textureGain` stays physical (24281); the visible-sky check is recorded, not enforced (matching SunFlow's
  background-only sky would scale a light to SunFlow); tone values re-tuned at that gain, night factor re-derived.
- R30: `kCeilingFactor` 0.0281, the value that minimises the larger of the floor and wall errors (+19 % / −16 %).
- R31: Tiny Flat's window at 1.026 % flat white (rule (c), 1 %) is accepted for Suhayb's review.
- R32: AC-15-1 scores the checker pattern's edges; every edge is logged.
- R33: the proposed [TH-13c] is 0.94, from a reference at another seed; the shared-seed 0.966 is recorded beside it.
- R34: the night speckles found by the final runs were not to be fixed in this plan, only reported (an absolute clamp
  set on day scenes was read as the design's choice); superseded by R36.
- R35: Task 13's review findings joined the final whole-branch review's findings in one final fix wave, not a separate
  Task 13 fix round.
- R36: a second clamp, `render.radianceClampNight`, chosen by Task 5's rule on the golden night renders and used when
  the package's `environment.sun.enabled` is false (design §6.5 says “chosen from the golden renders”, not day only);
  if no value meets the rule on all three night homes, the one that meets it on the most with the fewest speckles,
  without breaking the highlight condition, reported as a concern. Outcome: 1600 (“Clean images” above).

### Where Plan 2 leaves the criteria

| Criterion | Status | Evidence | Measured vs bar |
| --- | --- | --- | --- |
| [AC-31-1] automatic exposure | (a), (b), (c) **met** at the re-derived values; (a) and (b) on a knife edge (R19, I2) | `compare.py --summary`, contract §13 | (a) **1.096** (1.099) (0.9–1.1); (b) **35.20 %, 69.89 %, 35.27 %** (35.15, 69.91, 35.29) (35–70 %); (c) 0 % and 0 % (≤ 1 %) |
| [AC-31-2] brightness without rendering | **Still met** | `m3_check.py`, `Plan2ChecklistWinTest` | re-tone 0.168 s (second round), 0.177 s (first round) and 0.170 to 0.432 s (Task 7) ([TH-35] 2 s) |
| AC-11-2, AC-11-3 mesh lights | **Met** (energy and ratios); look by Suhayb | `SceneExporterWinTest`, `test_scene_loader.py`, calibration | mesh/point 3.971 (4.0 ± 0.2); mesh vs point +2.7 to +6.5 % of SunFlow; GPU = CPU (Task 13) |
| AC-19-1 ceiling light | **Met** as built (one soft light per room, the box); ratios to SunFlow off by the light's shape (R30) | `CeilingLightsTest`, `SceneExporterWinTest`, `GpuPhotoDialogWinTest`, `test_scene_loader.py` | √area 1.0271 (1.0265); floor +19 %, wall −16 % of SunFlow's ratio |
| AC-12-3 sky texture | **Met**; visible sky 2.9–3.5 × SunFlow's (R29) | `SkyTextureTest`, `SceneExporterWinTest`, `test_scene_loader.py` | facing and seam tests; non-ASCII folder on Windows (Task 13) |
| AC-15-3 unlit | **Met** | `test_scene_loader.py`, `test_tone.py`, `test_engine.py` (GPU, CPU), Windows run (Task 13) | colour within 2 levels at any exposure; lights nothing (1.0000) |
| UC-20 clean (proposed [AC-20-2]) | Day **met**; night met by `modern-flat-night` and `rent-A9`, **not met** by `example7-night` | `clean_check.py`, `GoldenRenderWinTest`, final run `20261120-165039` | day speckles 0; night 385 / 0 / 0 with the night clamp (635 / 237 / 195 before) ([TH-36] proposed 5); gridPeak ≤ 0.0029 (0.0074) |
| AC-15-1 | **Met** | `AlignmentWinTest` | p95 1.414 px (TH-09 2) |
| AC-12-1 | **Met** | `SunShadowWinTest` | 0.005° (TH-10 2°) |
| AC-20-1 | **Met** against the proposed [TH-13c] | `denoise_check.py` | 0.944–0.946 (0.94); without OIDN 0.52 |
| AC-40-1, AC-40-2 | **Still met** | `GoldenRenderWinTest` | first load 3.2–5.6 s; reuse, first preview 3.5–6.4 s (10 s each) |
| AC-07-1, TH-04 | **Still met** at 1024 × 768, with the Phase 2 features on; TH-05 **missed at 4096 × 3072** (5.42 s) | `m3_check.py`, golden, Task 13 gate runs, the final fix wave's re-run | largest gap 0.59–0.84 s (1 s); VRAM delta 0 MB; stop 0.35–0.68 s (2 s); 4096 × 3072: stop 5.42 s, previews every 3.2–3.4 s |

[AC-31-1], [AC-31-2], [AC-20-2], [TH-35], [TH-36] and [TH-13c] are proposals in `docs/requirements/review.md` §7 until
Suhayb's workbook carries them.

### For Suhayb's judgement

Things the rules could not settle; each needs his eye or his call. Tell Claude a verdict on each (the checklist's last
step).

1. **The night clamp (fixed in part by the final fix wave, R36).** With the day clamp alone every night render showed
   white dots on walls and ceilings: `example7-night` 635, `modern-flat-night` 237, `rent-A9` 195 isolated bright
   pixels. A package without sun now takes `render.radianceClampNight` = 1600 (“Clean images” above): the final run
   `20261120-165039` has **385, 0 and 0** (day renders 0). No value met the clamp rule on all three night homes: on
   `example7-night` and `rent-A9` the brightest 1 % loses more than 10 % of its linear light at every clamp that takes
   speckles away (−60 % and −52 % at 1600; mostly lamps seen directly), so 1600 is the value that meets the rule on the
   most homes (`modern-flat-night`, −8 %) with the fewest speckles. On screen: `example7-night` keeps 385 dots (635
   before); **`rent-A9`'s brightest areas are dimmer** (their mean luma 174 → 146 of 255 in the clean-check renders).
   Compare `rent-A9` and `example7-night` on the two side-by-side pages (step 4 opens the new one; the old one, day
   clamp only, is `...\compare\20261120-154127\index.html`). Verdict: keep 1600; or a higher night clamp (fewer
   highlights lost, more dots: at 6258 `rent-A9` has 0 dots and −41 %, at 12517 73 dots and −33 %); or no-go for the
   merge.
2. **The day clamp, 100 × or 30 × the `referenceLuminance` of Task 5 (241.581).** By the plan's rule 100 × (24158.1):
   highlights −0.5 % (Modern Flat) and −1.0 % (Example7). By eye 30 × (7247.4) removes much more of the faint ceiling
   grain on Modern Flat, at −1.6 % and −3.3 % on the highlights. The checklist's step 6 opens the renders
   (`compare\clean-20261120-035408\<home>\clamp-100x` and `clamp-30x`; `clamp-100x` is the configured 24158.1).
3. **Tiny Flat's window clips at Auto**: 1.026 % of the image flat white against the 1 % rule (R31), its sky through the
   window. The Brightness control darkens it.
4. **The sky seen through the windows is 2.9 × (Example7) and 3.5 × (Tiny Flat) as bright as SunFlow's**, because the sky
   gain stays physical (R29): our sky lights the room, SunFlow's is only a background. A lower gain cut the daylight 27
   times and turned Tiny Flat's room yellow-green.
5. **The ceiling light's residuals.** Against SunFlow's ratios the floor is +19 % and the wall −16 % (R30), and the
   √area rows −36 % and −20 % on the floor: our light covers the ceiling, SunFlow's is a 20 cm sphere. By day it hardly
   shows on screen (Modern Flat with and without: 0.1809 and 0.1819 mean display luminance), where SunFlow's differ
   3.7 ×.
6. **`rent-A9`'s own camera time is night** (23:00, R12), so its comparison case is a night image, and the GPU shows it
   at 0.18 × SunFlow's mean display luminance (0.19 before the night clamp) (SunFlow lights it with 13 ceiling spheres
   and no global illumination: very bright).
7. **`rent-A9`'s first load is about 15 s** (Plan 1's checklist, from the logs), above the 10 s [TH-33] that the golden
   homes meet (3.2–5.6 s); Plan 2 did not change loading.
8. **The dusk jump.** When the sun passes the TH-11 threshold the sky texture's light steps by 10000: Example7's image is
   2.03 × brighter just above it than just below (about 3.5 minutes of camera time apart). There are no images to open
   for it: judge it from these numbers.
9. **The proposed [TH-13c] 0.94** (R33): measured against a reference at another seed (0.944–0.946); against the CLI's
   own seed it reads 0.966, flattered. Your workbook, your call.
10. **Disk.** The comparison, clean-check, denoise and gate folders under `%LOCALAPPDATA%\Sunroom\compare\` take about 21 GB
    (each comparison run is about 1.8 GB: `rent-A9`'s 510 MB package and the others). Keep `sunflow\` (12 MB, the
    references: hours to render again), `calib\` (the calibration homes), `20261120-021630` (the Phase 1 baseline),
    `20261120-130525-calibration` (its `calibration.md` has all 89 rows contract §8 sums up), `20261120-135605`
    (`denoise_check.py`'s default source) and `20261120-165039` (the final run, 1.9 GB): together about 5.9 GB. The rest
    may be deleted once you have judged (the docs keep their numbers, the images go): the other `20261120-*` run folders
    (about 12 GB, `20261120-154127` among them, the day-clamp-only run judgement item 1 compares with), `clean-*`
    (2.3 GB), `clean-night-*` (the night clamp's 69 renders, 5.9 GB), `nosky-night-*` (0.2 GB), `denoise-*` (2.1 GB)
    and `gate-*` (1.1 GB): about 24 GB.

### Suhayb's checklist (Plan 2)

Type the commands on **Windows**, not in WSL. Each one is given for **CMD** (Command Prompt: Start → type `cmd` →
Enter) and for **PowerShell** (Start → type `powershell` → Enter); use either. The renderer is already installed and
current: Claude reinstalled this branch's renderer, 0.2.0, on 20 Nov 2026 after the final fix wave (the night clamp)
(`render-core/tools/install_windows.sh`), so only the plugin needs installing (step 3). Read “For Suhayb's judgement”
above first: the checklist asks for a verdict on each item there.

1. **Save any GPU Photo image you want to keep.** GPU Photo keeps only the five newest job folders in
   `%LOCALAPPDATA%\Sunroom\jobs` and deletes older ones; the renders below make new ones. Open the folder:

   CMD:

   ```
   explorer "%LOCALAPPDATA%\Sunroom\jobs"
   ```

   PowerShell:

   ```
   explorer "$env:LOCALAPPDATA\Sunroom\jobs"
   ```

   Each `<home>-<yyyyMMdd-HHmmss>` folder has a `final.png`; copy any you want somewhere safe. Pass: every image you
   want to keep is copied outside `jobs` (or there is none: if Explorer opens another folder, such as Documents,
   GPU Photo has no jobs folder yet and there is nothing to save). No-go: a copy fails (access denied, disk full): stop
   here and tell Claude, because the renders below may delete those folders.
2. **Close Sweet Home 3D completely.** Close every SH3D window (**File → Exit**, or each window's close button; answer
   for each open home as you wish). Then open Task Manager (**Ctrl+Shift+Esc**), click **Details**, and sort by
   **Name**: no `SweetHome3D.exe` may be left. If one is, select it and click **End task**. (SH3D runs as one process:
   a new start hands over to a running one, and the running one keeps the old plugin loaded and its file open.)
   Pass: the **Details** list has no `SweetHome3D.exe`. No-go: one is still listed a few seconds after **End task**
   (do not go on to step 3: the plugin file is held open; tell Claude).
3. **Install the plugin 0.2.0 and delete 0.1.0.** Two versions in the plugins folder would both load, so the old file
   must go first.

   CMD (three lines; the first may say “Could Not Find”: then the file is already gone):

   ```
   del "%APPDATA%\eTeks\Sweet Home 3D\plugins\Sunroom-0.1.0.sh3p"
   copy /Y "\\wsl.localhost\Arch\home\suhayb\repos\sh3d\plugin\build\libs\Sunroom-0.2.0.sh3p" "%APPDATA%\eTeks\Sweet Home 3D\plugins\"
   dir "%APPDATA%\eTeks\Sweet Home 3D\plugins"
   ```

   PowerShell:

   ```
   Remove-Item -ErrorAction SilentlyContinue "$env:APPDATA\eTeks\Sweet Home 3D\plugins\Sunroom-0.1.0.sh3p"
   Copy-Item -Force "\\wsl.localhost\Arch\home\suhayb\repos\sh3d\plugin\build\libs\Sunroom-0.2.0.sh3p" "$env:APPDATA\eTeks\Sweet Home 3D\plugins\"
   Get-ChildItem "$env:APPDATA\eTeks\Sweet Home 3D\plugins"
   ```

   Pass: the listing shows `Sunroom-0.2.0.sh3p` (227,766 bytes) and no other `Sunroom-*.sh3p`. No-go: the copy fails,
   or a second `Sunroom-*.sh3p` is still listed (delete it the same way and list again). The file is the build of
   `main` after Plan 2 was merged (20 Nov 2026, 17:38, the final fix wave included).
4. **Judge the eight comparison cases.** Open the final side-by-side page in your browser:

   CMD:

   ```
   start "" "%LOCALAPPDATA%\Sunroom\compare\20261120-165039\index.html"
   ```

   PowerShell:

   ```
   Start-Process "$env:LOCALAPPDATA\Sunroom\compare\20261120-165039\index.html"
   ```

   Each case shows three images in a row: **SunFlow** (SH3D's own photo, best quality), **GPU, fixed exposure** (the GPU
   image brightened or darkened to SunFlow's mean, to compare light and colour) and **GPU, automatic exposure** (what GPU
   Photo shows you: judge this one). To see an image at full size, right-click it → **Open image in new tab**. For each
   case write down **pass** or **no-go**, with a word on why. Pass: the GPU image at automatic exposure is a fair match
   in brightness, windows keep detail, night is darker than day but readable, no grid pattern, and no white dots
   (speckles) except on `example7-night`, which keeps 385 with the night clamp (judgement item 1: judge whether they are
   acceptable); no-go: a case you would not switch to GPU Photo for. What to look at in each (the numbers are in “Plan
   2's final fix wave: the re-run” above; items 1–6 of “For Suhayb's judgement” say why some differ):

   - **alps-hotel** (top view, day): GPU about half as bright as SunFlow on average (0.49): fair or too dark?
   - **example7** (day, sky texture): the room 1.5 × SunFlow's brightness; the sky through the windows much brighter
     than SunFlow's (judgement item 4); window frames and the view outside keep detail.
   - **example7-night**: darker than `example7` (41 % of it) but readable; the sky through the windows dim, darker than
     the lamp-lit walls. **Speckles**: zoom into the walls and the table: 385 remain (635 before the night clamp;
     judgement item 1).
   - **modern-flat** (day, ceiling light on): GPU 0.37 × SunFlow's brightness; SunFlow's ceiling light is very strong by
     day.
   - **modern-flat-ceiling-off** (the same view, ceiling light off): compare it with `modern-flat`. Pass: they differ
     only by the rooms' soft light from above. Expect very little difference on the GPU by day (the automatic exposure
     evens it out: 0.1809 and 0.1819 mean display luminance), where SunFlow's two differ 3.7 × (judgement item 5).
   - **modern-flat-night**: darker than `modern-flat` (50 % of it) but readable; no speckles left on the ceiling (237
     before the night clamp; item 1).
   - **rent-A9** (your home, at its own camera time 23:00, ceiling light on): a night image; SunFlow's is far brighter
     (GPU 0.18 ×, judgement item 6); no speckles left (195 before), but its brightest areas are dimmer with the night
     clamp (item 1: compare with the same case on the old page, `...\compare\20261120-154127\index.html`). Is it the
     night image you want?
   - **tiny-flat-35m2** (day, sky texture): the window on the left: its sky is flat white over about 1 % of the image
     (judgement item 3); the room 0.92 × SunFlow's brightness.

5. **`rent-A9` in GPU Photo: the Brightness row and the Ceiling lights box.** Start SH3D (Start menu → **Sweet Home 3D**).
   **File → Open…** → `C:\Users\Suhayb\OneDrive\Home\rent-A9.sh3d`. Leave the 3D view as it opens. Then **Tools → GPU
   Photo…**. Pass for opening: the device line names the GPU (`NVIDIA GeForce RTX 3070 Ti · 8 GB · driver 621.01 ·
   LuxCore 2.10.1 · OptiX`); under the preview a **Brightness:** row shows a slider in the middle, **0.0 EV** and an
   **Auto** button (greyed until there is an image); on the **Quality:** row, after High, **Ceiling lights** is ticked
   (`rent-A9` has its ceiling light on). No-go: “This renderer is version …; GPU Photo needs 0.2.0 or later” (the
   installed renderer is older than the plugin: tell Claude), or no Brightness row (the old plugin loaded: back to
   step 2).

   a. **While it renders.** Pick **Standard** and click **Render**. The first time this takes a while: “Exporting the
      home…”, then “Loading the scene…” (about 15 s for `rent-A9`), then “Rendering…” with previews. As soon as a
      preview shows, drag the Brightness slider to the right until the label reads **+1.0 EV** (three notches; or click
      the slider once and press the → key three times). Pass: within about a second the next preview is clearly
      brighter. Then drag it back to **0.0 EV** (or ← three times): the next preview is as dark as before. No-go: the
      previews do not change, or an error message appears.
   b. **After it ends.** Let the render finish (“Done in m:ss”), then move the slider to **+1.0 EV** again. Pass: within
      about 2 seconds the image gets brighter, and nothing renders: the status line still reads “Done in m:ss”, no
      “Rendering…”, no progress. No-go: a new render starts, or “The brightness could not be applied: …” appears (write
      down the text).
   c. **Auto.** Click **Auto**. Pass: the label reads **0.0 EV**, the slider is back in the middle and the image is as it
      was when the render finished. No-go: the label or the image stays at +1.0 EV, a new render starts, or “The
      brightness could not be applied: …” appears (write down the text).
   d. **Save writes what is shown.** Move the slider to **+1.0 EV**, wait for the brighter image, click **Save…**, and in
      the **File name** box type `C:\Users\Suhayb\rentA9-plus1.png`, then **Save**. Open the file:

      CMD:

      ```
      start "" "%USERPROFILE%\rentA9-plus1.png"
      ```

      PowerShell:

      ```
      Start-Process "$env:USERPROFILE\rentA9-plus1.png"
      ```

      Pass: the saved picture is the brighter one the dialog shows. No-go: it is the darker 0.0 EV image.
   e. **The brightness is kept.** Click **Close**, then **Tools → GPU Photo…** again. Pass: the Brightness label reads
      **+1.0 EV** (the slider greyed until there is an image: it applies to the next render). Click **Render**: “Using
      the loaded home…” (no reload), and the image comes out at +1.0 EV, brighter than step a's. When it is done, click
      **Auto** to go back to 0.0 EV. No-go: the label reads 0.0 EV after reopening.
   f. **Ceiling lights off and on.** Untick **Ceiling lights** and click **Render**. Pass: “Loading the scene…” appears
      (a reload is expected: the lights changed), and the finished image shows the rooms without their soft light from
      above: bright pools of light on the walls and floor around each lamp and darker corners, where with the box ticked
      the walls and floor were evenly lit. The image as a whole gets only a little darker (Claude measured `rent-A9`'s
      comparison view: the light in the rooms drops by about a third, the image's mean brightness by 7 %, because the
      automatic exposure makes up most of it), so look at where the light falls, not at the overall brightness. Then
      tick **Ceiling lights** again and **Render**: “Loading the scene…” again, and the soft, even light is back.
      No-go: “Using the loaded home…” after you changed the box (the change did not reach the renderer), or the two
      images look the same.
   g. Close GPU Photo, then close `rent-A9` (**File → Close**) and, if SH3D asks whether to save, answer **Do not
      save**: nothing in these steps should reach your file. Then look at the file in Explorer
      (`C:\Users\Suhayb\OneDrive\Home`, **Date modified** column). Pass: it does not show the minute you just closed
      the home (GPU Photo never writes the home; the Ceiling lights box changes only the export). No-go: it does: the
      home was written (tell Claude what you clicked).

   Not yours to check: a renderer older than 0.2.0 being refused is automated (`GpuPhotoWinTest.aRenderer010IsRefused`,
   passed on 20 Nov: “This renderer is version 0.1.0; GPU Photo needs 0.2.0 or later. Update the renderer, then restart
   Sweet Home 3D.”, Render off).
6. **The firefly clamp by day, 100 × or 30 × (judgement item 2).** Claude rendered Modern Flat and Example7 by day at
   Standard with several clamps (Task 5, 20 Nov). Open Modern Flat's two folders; each opens in its own Explorer
   window:

   CMD:

   ```
   explorer "%LOCALAPPDATA%\Sunroom\compare\clean-20261120-035408\modern-flat\clamp-100x"
   explorer "%LOCALAPPDATA%\Sunroom\compare\clean-20261120-035408\modern-flat\clamp-30x"
   ```

   PowerShell:

   ```
   explorer "$env:LOCALAPPDATA\Sunroom\compare\clean-20261120-035408\modern-flat\clamp-100x"
   explorer "$env:LOCALAPPDATA\Sunroom\compare\clean-20261120-035408\modern-flat\clamp-30x"
   ```

   In each window double-click `final.png` and zoom into the **ceiling** (Ctrl and the mouse wheel in Photos). Compare
   the faint white grain on Modern Flat's ceiling: Claude saw it still there at 100 × and much less at 30 ×. Then the
   same for Example7, where the price shows: its sunlit patches lose 1.0 % of their brightness at 100 × and 3.3 % at
   30 ×:

   CMD:

   ```
   explorer "%LOCALAPPDATA%\Sunroom\compare\clean-20261120-035408\example7\clamp-100x"
   explorer "%LOCALAPPDATA%\Sunroom\compare\clean-20261120-035408\example7\clamp-30x"
   ```

   PowerShell:

   ```
   explorer "$env:LOCALAPPDATA\Sunroom\compare\clean-20261120-035408\example7\clamp-100x"
   explorer "$env:LOCALAPPDATA\Sunroom\compare\clean-20261120-035408\example7\clamp-30x"
   ```

   How to read them: these renders predate the final tone values (they were toned with `key` 0.18, `adaptation` 0.8
   and `referenceLuminance` 241.581), so judge the grain and the highlights between the two folders, not their overall
   brightness against step 4's page. The folder names count in that old `referenceLuminance`: **`clamp-100x` is
   24158.1, exactly the day clamp configured now** (`render.radianceClamp`), so it shows what GPU Photo does today;
   `clamp-30x` is 7247.4. (With today's `referenceLuminance`, 191.402, “100 ×” would be 19140, which is not what is
   configured.) The night clamp (item 1) is separate and not on trial here. Pass: you can say which you prefer, 100 ×
   or 30 ×. No-go: a folder does not open or has no `final.png` (tell Claude). The dusk jump (item 8) has no images to
   open: judge it from the numbers given there.
7. **Go / no-go.** Tell Claude, in one message:
   - the eight verdicts of step 4 (pass or no-go, with your notes);
   - step 5: pass or no-go for a to g, with any message text you saw;
   - a verdict on each item of “For Suhayb's judgement”: (1) the night clamp: keep 1600, a higher one (fewer
     highlights lost, more dots), or no-go for the merge; (2) the day clamp: keep 100 × (24158.1), or 30 × (7247.4)
     (step 6); (3) Tiny Flat's window: acceptable or not; (4) the sky's brightness through the windows: acceptable or
     not; (5) the ceiling light's look; (6) `rent-A9`'s night image; (7) its 15 s first load: acceptable for now or
     not; (8) the dusk jump, from its numbers: acceptable or not; (9) [TH-13c] 0.94: put it in the workbook or not;
     (10) whether Claude may tell you which folders to delete (you delete them);
   - **go** or **no-go** for merging `phase2-plan2-look` into `main`.

   Claude records them here and in `docs/decisions.md`. A go lets the branch be merged (with your OK) and Plan 3
   (camera and gate) start.

### Suhayb's checklist (Plan 2): results (20 Nov 2026)

**Go, with look fixes next** (before Plan 3). Plan 2 had been merged into `main` (`b976c02`) at Suhayb's choice before
the checklist; the verdicts were collected in the chat, steps 5 and 6 run by Claude on his PC.

**Step 4, the eight cases** (page `compare\20261120-165039\index.html`):

| Case | Verdict | Suhayb's note | Cause (Claude) |
| --- | --- | --- | --- |
| alps-hotel | pass | the lamps inside the hotel rooms do not show by day | exported (64 point lights) at real-bulb strength; the automatic exposure follows the sunlit snow, so by day they hardly show (design §2 item 5) |
| example7 | pass | | |
| example7-night | pass | shadows missing; sofas matte, SunFlow's shiny | SunFlow renders nights with direct light only (no bounced light), so its shadows are hard and dark; ours computes bounced light. The shininess-to-roughness mapping makes glossy materials too rough |
| modern-flat | pass | shadows not there | the ceiling light covers each whole ceiling and fills shadows in; SunFlow's is a 20 cm sphere per room |
| modern-flat-ceiling-off | pass | differs on shadows | as above |
| modern-flat-night | **no-go** | “I still see white dots” | a fine grain below the speckle metric's 96 step (R25): the metric's 0 does not mean clean |
| rent-A9 | pass | | |
| tiny-flat-35m2 | note | the colours through the window are odd: white and yellow, SunFlow's blue and green; the mattress matte, SunFlow's shiny | the sky seen directly is 3.5 × SunFlow's and blows out to white/yellow through the tone curve (R29); shininess as above |

**Step 5, automated** (`Plan2ChecklistWinTest` on branch `phase2-plan2-checklist`, the real GPU Photo dialog and
renderer on `rent-A9`, 1920 × 1440, Standard; page `compare\checklist-20261120-184113\index.html`): every rule passes.
Opening: the device line, `0.0 EV`, Auto off, Ceiling lights ticked. (a) +1 EV reached a preview 0.73 s after the
move (luma 125.6 → 136.9 → 125.9 back at 0). (b) re-tone 0.429 s (bar 2 s), no new job. (c) Auto: identical to the
final image. (d) the saved PNG equals the shown image. (e) +1.0 EV kept on reopening; `reusing`, load 0.88 s. (f) both
box changes reload; area lights 0 and 13; the room's linear light −31 %, the image's mean −3 %. (g) the home file's
SHA-256, time and size unchanged, `isModified` false. Suhayb's look: **the ceiling on/off pair looks the same**.

**Step 6, the day clamp** (re-rendered on today's packages; page `compare\clamp-choice-20261120-184234\index.html`):
0 speckles in all four renders, brightest 1 % 1483.1 / 1447.2 (Modern Flat, 24158.1 / 7247.4) and 7609.4 / 7541.2
(Example7). **Finding:** against an unclamped render the configured day clamp 24158.1 removes 13.7 % of Example7's
light (floor −19 %, wall −27 %) and 7247.4 removes 39 %: the sky texture's physical light (gain 24281, Task 10) reaches
the clamp, which Task 5 chose before the sky texture existed. Verdict: keep 24158.1 for now and choose the day clamp
again on today's packages.

**For Suhayb's judgement**: (1) the night clamp: keep 1600, fix the fine grain next; (2) the day clamp: choose it again
(step 6); (3, 4) the sky through windows: draw the sky seen directly at its own colour, the room's light staying
physical; (5) the ceiling light: a smaller source per room so shadows come back, recalibrated against SunFlow;
(6) `rent-A9`'s night image: pass (step 4); (7) its 15 s first load: acceptable for now; (8) the dusk jump: acceptable,
judged on `compare\20261120-135926-r29dusk\index.html`; (9) [TH-13c] 0.94: Suhayb adds it to the workbook;
(10) Claude lists the folders he may delete (below). Also: recalibrate the shininess-to-roughness mapping (sofas,
mattress).

**Next: a short look-fixes plan before Plan 3**, with these items: the night grain (a metric that counts what the eye
sees, then more samples or a stronger clean-up), the sky seen through windows at its own colour, a smaller ceiling light,
the shininess mapping, and the day clamp chosen again. The shadow difference at night (SunFlow without bounced light) is
noted; the physically based look stays (`CLAUDE.md` Decisions).

**Folders Suhayb may delete** under `%LOCALAPPDATA%\Sunroom\compare\` (about 21 GB; the docs keep the numbers): every
`20261120-*` run folder except `20261120-021630` (Phase 1 baseline), `20261120-130525-calibration` (the 89 calibration
rows), `20261120-135605` (`denoise_check.py`'s default source) and `20261120-165039` (the final run); every `clean-*`,
`clean-night-*`, `clean-unclamped-*`, `denoise-*`, `denoise-seed-*`, `drift-*`, `gate-*`, `nosky-night-*` and
`stop4k-*`. Keep `sunflow\`, `calib\`, `checklist-20261120-184113` and `clamp-choice-20261120-184234`.

## Look fixes

Dates: 20–21 Nov 2026. Design: `docs/superpowers/specs/2026-11-20-phase2-look-fixes-design.md` (approved by Suhayb on
20 Nov); plan: `docs/superpowers/plans/2026-11-20-phase2-look-fixes.md`. Code: branch `phase2-look-fixes` (a worktree,
from `main` at `7a9b507`; it merges into `main` only with Suhayb's OK). Machine: Suhayb's Windows PC (RTX 3070 Ti 8 GB,
driver 621.01), driven from WSL2; renderer **0.3.0** with LuxCore 2.10.1 and OptiX, installed in
`%LOCALAPPDATA%\Sunroom\renderer` from this branch with the final values; plugin **0.3.0** (`Sunroom-0.3.0.sh3p`).
Deferred findings: `docs/superpowers/plans/2026-11-20-phase2-look-fixes-backlog.md`. Every folder named below lies under
`%LOCALAPPDATA%\Sunroom\compare\` (never in `jobs\`); the images are not in git, only their paths. The as-built text of
each piece is in `docs/scene-contract.md` (§7, §8, §9, §12, §13) and `docs/decisions.md` (the 20 and 21 Nov rows); this
section gives the numbers, the folders and the rulings, and points there for the rest.

Suhayb named five things in his Plan 2 checklist that stop him reaching for GPU Photo instead of SunFlow: night grain,
a day clamp that darkens daylight, the sky through windows, no shadows from the ceiling light, matte furniture. The
work fixes those five and only those; the physically based look stays (`CLAUDE.md` Decisions), and no light is scaled
to match SunFlow's brightness.

**What the work built** (22 commits on top of `7a9b507`, each with its AC id)

| Commits | What |
| --- | --- |
| `ae06129`, `5cc7e20`, `53bc1b9`, `70eeb35`, `ffdcdb5` | Task 1: the grain measure (`ImageMetrics.grain`, `clean_check.grain`, one definition in two languages), `compare.look_summary`'s `grain` and `nightGrainOverDay`, `checks.nightGrainOverDayMax` 1.0, `grain` in `GoldenRenderWinTest`'s report and in `clean_check`'s JSON; the first definition replaced by dots in flat areas (R10) (UC-20) |
| `fbfc928`, `4a31fae` | Task 2: `engine.night_halts` and `render.nightSampleFactor` 2.0; LuxCore's light-sampling cache dropped (R13, R14) (UC-20) |
| `44f26cf`, `e4cc014`, `1a1a6a8`, `00a08ae` | Task 3: the camera-only sky marker, the sky layers of `final.npz`, the composite in `tone.py`, `compare.py`'s L̄ without sky, the denoised-rim fix (R15) (AC-12-3) |
| `0ae6b0c`, `2297e0d`, `832575d`, `c524dbf` | Task 4: the ceiling light as SunFlow's sphere (`lights.ceiling`), plugin and renderer **0.3.0**, `kCeilingFactor` 0.04101 (AC-19-1, AC-10-1) |
| `571fdbd`, `139b65d`, `95f21b7`, `b1f345e` | Task 5: `KHR_materials_specular` and SunFlow's roughness (R9, R16) (T8) |
| `767defa`, `6dc4181`, `df1ff9c` | Task 6: `light_loss`, the ninth case, the cache clear in `ComparisonWinTest`, tone values and the day clamp (UC-20, AC-19-1, AC-31-1, UC-31) |
| `50cca15`, `4076d7d`, `431d5a9` | Task 7: the final runs, the pages, this log, the decisions and backlogs |
| `f287e7b` … (22 commits) | The fix wave after the final review: the sky's coverage apart from the glass's transmission, the hue through glass, the shiny base, the pane noise, the tone values again, the review's minors (“Fix wave after the final review”, below) |

**Diagnosis** (21 Nov, after Suhayb's verdicts; no code changed; report `docs/audit/2026-11-21-look-diagnosis.md`). Two
old issues he raised, the near-black glass-fronted cabinet in Modern Flat and a colour cast against SunFlow, and “too
shiny somewhere”, all predate this branch (Plan 2's images show them too). **The cabinet** is the linearised colours:
the exporter linearises SH3D's colours (decision of 16 Nov, `docs/decisions.md:39`) while SunFlow uses them raw
(`PR:1370`), so the cabinet's base is 2.66 × darker; with that one colour raw it matches SunFlow. **The colour cast** has
four causes: LuxCore's warm physical sun against SunFlow's whitened one (by day), the sunlit grass bounced into Tiny
Flat, linearised lamp colours plus our bounce light (at night), and the tone curve fading bright colours (the pale
bricks). **The gloss** is LuxCore's glossy Fresnel rising at grazing angles (a floor's 0.11 head-on becomes 0.31 at 80°,
SunFlow's layer is a flat 0.25); the piece he means was not identified. All three go to Plan 3 (results below; the
backlog's “For Plan 3”).

### Night grain (Tasks 1 and 2)

**The measure** (`docs/decisions.md`, 21 Nov, has the definition and its limit): grain is the share of the pixels in an
image's flat areas that are bright dots (at least 32 levels above their 3 × 3 box mean, counted in each flat 16 × 16
tile's 14 × 14 interior). The ruled first version, the 90th percentile of the luma residual's deviation over flat
tiles (R5), did not reproduce Suhayb's verdicts: on Plan 2's final images (`20261120-165039`) Modern Flat by day (7.03)
was as grainy as `modern-flat-night` (5.84), night over day 0.90, so the bar was vacuous (the day noise is dense, the
night dots sparse and bright, and a deviation averages them to one number). Task 1 compared two rounds of variants (flatness
limits 0.5 to 3.0, 2 × 2, 4 × 4 and 8 × 8 blocks, 8 to 32 px tiles, top-k tails, dot densities at 16 to 48 levels) and
R10 chose the dot density at 32, the best margin of the ruled set (both nights 1.47 times the largest day value). On
Plan 2's final images:

| Case | alps-hotel | example7 | modern-flat | modern-flat-ceiling-off | tiny-flat-35m2 | example7-night | modern-flat-night | rent-A9 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Grain (dots per 1000 flat pixels) | 0 | 0 | 1.849 | 1.506 | 0.044 | **2.810** | **2.715** | 0.042 |

`nightGrainOverDay` **1.52** (bar `checks.nightGrainOverDayMax` 1.0). `rent-A9` is as clean as the day homes by this
measure, which agrees with his pass. Java and NumPy give the same number to 12 decimals on all eight images. Limit: a
tile with two or more white-on-grey dots stops being flat and drops out, so the figure can fall as a tile gets worse
(Task 1's review); the night dots (+37 to +49 levels) stay counted, and extreme fireflies are `speckles`' job. Python
and Java tests pin one value (9 / 784) in both languages.

**The free fix did not exist** (Task 2, R13). LuxCore's `DLS_CACHE`, the direct-light sampling cache the design hoped
for, is unusable in pyluxcore 2.10.1: at its defaults the CPU run held 21.7 GB after 111 s on a 22-triangle room and a
second run under a 12 GB limit died with `std::bad_alloc`; `example7-night` on the CPU died at 14 GB, on the GPU it
passed 9.7 GB in 38 s and was killed; with a bounded `maxsamplescount` (500 or 5000) the build added 4 to 66 s at scene
start and the grain got worse (`example7-night` 2.81e-3 to 3.47e-3 and 3.91e-3, `modern-flat-night` 2.49e-3 to 4.03e-3
and 4.38e-3). `POWER` helped only `modern-flat-night`, `UNIFORM` was worse. **R13**: drop it; LuxCore's default
`LOG_POWER` stays, nothing is set. **R14**: `render.nightSampleFactor` = 2.0, because the sweep (Standard, 64 samples
base, same packages) gave night over day 1.61 at 1.0, 1.51 at 1.5 and 1.14 at 2.0, and the design allows up to twice
the time. With the real code path (`engine.night_halts`, run `clean-nightx2final-20261120-212213` against
`clean-baseline64-20261120-213122`):

| Case | Before: grain / speckles / samples / s | After (2.0 ×): grain / speckles / samples / s | Time ratio |
| --- | --- | --- | ---: |
| example7-night | 2.810e-3 / 386 / 64 / 9.8 | 1.936e-3 / 252 / 129 / 18.8 | 1.91 |
| modern-flat-night | 2.714e-3 / 0 / 64 / 12.7 | 2.67e-4 / 0 / 129 / 24.9 | 1.95 |
| rent-A9 | 2.8e-5 / 0 / 66 / 12.9 | 3e-6 / 0 / 134 / 23.8 | 1.85 |
| the five day cases | 0 to 1.846e-3 | unchanged (halts untouched by day) | 0.98 to 1.04 |

Night over day **1.522 → 1.052** (night 1.936e-3, day maximum 1.841e-3). Only `example7-night` misses: 26 lamps light
its walls and its dots fall slowly with samples (2.9e-3 at 64, 2.7e-3 at 96, 2.05e-3 at 128); the figure moves 5 to
10 % between runs of one package (1.14 in the sweep, 1.05 here for the same setting). Per design §6.1 (stop and
report, no despeckle) nothing else was done; **Suhayb decides** (“For Suhayb's judgement”, item 1). Night renders take
1.85 to 1.95 times as long in these runs (against 64 samples; `modern-flat-night` 24.9 s against 12.7 s, little margin;
1.6 to 1.9 times Plan 2's times in the final comparison run).
`m3_check` after the install: TH-04 gap 0.716 s, stop 0.518 s, VRAM delta 0 MB (its fixture is a day home, so it does
not exercise the doubled halts).

### The sky seen through windows (Task 3)

By day, with a sky picture, the renderer marks the pixels where the camera sees the sky and the tone step puts the
picture's own colour there; the room's light stays physical (R29 of Plan 2). The experiment (CPU and CUDA; a wall with
an open window, a window of architectural glass, a tilted mirror and plain wall) found one candidate that marks them:
`skymark`, a `constantinfinite` light of radiance 1e-4 in its own light group with importance 0 and bounced-path
visibility off, read as `RADIANCE_GROUP` 1 / 1e-4: open window 1.000, glass 1.0004 (tinted glass carries its tint:
0.500 / 0.800 / 0.500), wall 0.000, mirror 0.000. Rejected: `ALPHA` (glass 0.750, LuxCore passes camera rays through
archglass at random, three times in four), the sky picture's own light group (it marks walls 0.39–0.65 and mirrors 1.0),
object and material id masks (hits only), `EMISSION` alone (a visible bulb or the sun would count as sky). With the
marker a wall's mean radiance is within 0.04 % of the render without it. `final.npz` gains `sky_mask`, `sky_colour` and
`sky_radiance` (a renderer 0.2.0 file re-tones byte for byte as before, pinned by digests); `tone.display` puts the sky
back after the unlit materials over the background with the sky taken out (no halo); the automatic exposure leaves sky
pixels out, and so does `compare.py`'s L̄. Cost on the CPU at 1024 × 768: 0.20 s per job, 0.05–0.10 s per preview.
The picture's mapping (`sky_colour.py`) was checked against LuxCore renders (three mutations each fail the test).

The review found two things (R15 and a fix round, `00a08ae`): the glazed-window bar was 3 levels, not the plan's 2, so
R15 asserts each glazed pixel against the composite's own expectation (1 − s)·(toned background) + s·D within 2 levels
and the bare picture colour within 2 where s ≥ 0.99; and the denoised final image was wrong at window rims (grain 47–89
levels below the pixels around, or dark specks and 32-level halos), so `rebase_on_denoised` now takes a rim pixel's
background from the denoised pixels within 3 px that have no sky (tested at −1, 0, +1 EV, mutation-checked). Rims and
bars under 3 px keep some raw grain (backlog T3 M5, M16).

**On Windows with OptiX** (Task 6's runs): no `preparing-gpu` status in any of the 18 renders of two comparison runs;
all four kernel programs cached, the OptiX disk cache 1 hit and 0 misses. **The mask is about 0.6 inside real windows**,
not 1: Tiny Flat's sky box (4, 4, 76, 70) mean 0.618 (min 0.603), Example7's (200, 8, 310, 100) 0.616, and 0.0 on walls
(the CPU gives the same: Tiny Flat's box 0.619, so it is not an OptiX artefact). The cause is the glass's transmission, which the mask carries by definition (these windows
are archglass with base colours of 0.5–0.92 per channel). So the sky through them showed the picture's hue dimmed: the
visible-sky figure was **0.495** (Tiny Flat, about half SunFlow's brightness) and **0.864** (Example7) against Plan 2's
3.54 and 2.89. **R18**: keep it (spec §6.3: “through glass, the glass's transmission tint applies”) and ask Suhayb
directly (accept, or as bright as SunFlow's; a change is local to `tone.py`'s sky composite). The whole-branch review
found that the dimming came mostly from the composite taking the mark as the coverage, which also made every pane
grainy; **R20** superseded R18 in the fix wave (“Fix wave after the final review”, below).

### The ceiling light as SunFlow's sphere (Task 4)

One sphere per room with a visible ceiling, as SunFlow (PR:313–356): radius 20 cm, centred at `room.getXCenter()`,
`getYCenter()` (outside the floor in an L-shaped room, as SunFlow's), 25 cm below the ceiling height computed there,
power `K_CEILING · √area`, in the package as `lights.ceiling[]` (`lights.area` stays in the schema, written `[]`, and a
0.3.0 renderer still renders Plan 2's polygon packages). Plugin and renderer **0.3.0**; GPU Photo refuses a renderer
older than 0.3.0. Checks in LuxCore 2.10.1 (CPU, 128 samples): the floor under a 60 W sphere is within −0.8 % of the
analytic value; a 0.8 m slab casts a shadow (floor under it 0.9 % of the open value); the shadow edge's 10–90 %
penumbra is 6 px with the 20 cm radius against 3 px with a 1 mm light; every pixel above the horizon, the sphere's own
disc included, reads 1.00 ± 0.02 (not seen). **Calibration** (contract §8; SunFlow references cached, none rendered):

| Run | `kCeilingFactor` | Ceiling vs point, 16 m², P 0.5: floor | wall | Rows missed |
| --- | ---: | ---: | ---: | ---: |
| Plan 2, polygon light (`20261120-134540-calibration`) | 0.0281 | +19.0 % | −16.0 % | 2 |
| Sphere at the old factor (`20261120-233511-calibration`) | 0.0281 | −31.7 % | −31.5 % | 2 |
| **Sphere, final (`20261120-233946-calibration`)** | **0.04101** | **−0.3 %** | **−0.1 %** | **0** |

One factor fits both patches: the value needed is 0.04113 (floor) and 0.04104 (wall), and SunFlow's own flux is 0.04101
(derived, §8), so that is the value set, not a fitted last digit. The √area rows are within 0.8 % (36/16 m² floor +0.1 %,
wall +0.1 %; 16/9 m² −0.8 %, −0.1 %), where Plan 2's polygon light had −35.8 % and −20.3 % on the floor: the split that
made R30 a compromise is gone. The ceiling light is 46 % stronger than Plan 2's and a different shape, so Plan 2's tone
values were derived again (Task 6). `gradlew build windowsTest validateTestPackages` exit 0 then (unit tests 440,
`integrationTest` 9, `windowsTest` 89, 19 packages); pytest 520.

### Shiny materials (Task 5)

A lit or textured material with Java 3D shininess s > 1 and a specular colour that is not black gets
`extensions.KHR_materials_specular.specularColorFactor` (the colour, linearised like every contract colour), a recorded
change to the glTF extension list (Suhayb, 20 Nov; `CLAUDE.md` Decisions, contract §2, §5, §11 flag 7, §12). The
roughness is SunFlow's glossiness `g = 10^(−ln s / ln 5)`, `n = 1/g`, `α = √(2/(n+2))`, `roughnessFactor = √α`: 0.8079 at
s = 2, 0.4371 at 16, 0.2683 at 64, 0.2096 at 128 (Plan 2's formula gave 0.857, 0.429, 0.143, 0.05; the 0.05 floor now
needs s of about 7000). The renderer maps it to `glossy2` with `ks = √(specularColorFactor) / 2` per channel (SunFlow's
`uber`, observer views at best quality). **R9**: `ks` takes the linearised colour (SunFlow's raw `Ks` would give 1.65
where ours gives 1.08 and SunFlow 0.71 for a grey `Ks` of 0.5 over a diffuse 0.5). **R16**: a material with s > 1 and a
black specular colour has no extension, keeps Plan 2's renderer mapping (`ks` 0.04, a faint glint SunFlow does not show)
and takes the one new roughness (s 64: α 0.020 to 0.072); s ≤ 1 is matte as before. The Khronos validator knows the
extension: 0 errors, 0 warnings, 0 infos on the new `shiny-materials` package (a real Java 3D export of four boxes).
Unit renders: a red specular gives a red highlight (r/g 4.14 against the panel's 0.64), and the highlight narrows with s
(629 pixels at s 8, 48 at s 64). **A finding for Suhayb's eye:** a model whose MTL has neither `Ks` nor `Ns` keeps Java
3D's white specular and shininess 64, which SunFlow also draws with `uber`: many catalogue pieces now get `ks` 0.5 where
Plan 2 had 0.04 and look shinier (the pages' item 4). `gradlew build windowsTest validateTestPackages` exit 0 (unit tests
444, `windowsTest` 90); pytest 528.

### The day clamp, the tone values and the ninth case (Task 6)

`render.radianceClamp` 24158.1 → **80000**, chosen as the smallest value that takes at most `checks.dayClampLightLossMax`
(**0.02**, new) of every day case's linear light, measured against an unclamped render of the same package
(`clean_check.py` `lightLoss`, the pixels where the camera sees the sky picture, `sky_mask` ≥ 0.5, left out). Standard,
Windows GPU, share of the light the clamp takes (speckles by `ImageMetrics`' metric in the final images in brackets):

| Clamp | example7 | modern-flat | modern-flat-ceiling-off | tiny-flat-35m2 | alps-hotel |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 24158.1 (Plan 2) | **18.40 %** | 2.07 % | 2.19 % | 4.47 % | **17.64 %** |
| 50000 | 4.16 % | 0.67 % | 0.71 % | 0.96 % | 3.47 % |
| 70000 | 2.23 % | | | | 1.59 % |
| **80000** | **1.87 %** | **0.23 %** (5) | **0.16 %** (4) | **0.26 %** | **1.06 %** |
| 100000 | 1.58 % | 0.11 % | 0.08 % | 0.20 % | 0.43 % |
| 200000 | 1.11 % | −0.02 % | −0.06 % | −0.02 % | 0.02 % |

70000 leaves Example7 at 2.23 %, so 80000 is the smallest candidate within 2 % on every day case. **Fireflies return at
every clamp that keeps the light** (speckles on Modern Flat from 50000: 1; at 80000: 4 to 5; at 200000: 15 to 19), and
the grain is above the old clamp's on four of the five homes; per design §6.2 “if no value meets both, the light limit
wins” (**R19**, with the knife edge below). Sensitivity of Example7's 1.87 % to what is left out: any sky pixel 1.835 %,
the window boxes 1.91 %, nothing left out 1.455 %.

**The tone values** by Plan 2's procedure on the final packages (offline re-tones of each `final.npz`; the scratch script
reproduces Plan 2's recorded 0.916, 41.2 % and 49.6 % to the last digit): with Plan 2's values on the new packages
(`20261121-013738`), (a) was 0.908 but (b) failed on Modern Flat at **76.2 %** (the stronger ceiling light), and a search
at the new reference luminance found no point meeting (b) on all three night pairs (closest 36.3 / 70.1 / 35.0 %). The
day clamp moves the day light (Example7 −18 % at 24158.1), so the clamp was chosen first and the search repeated with the
day images rendered at 80000 and the nights from `20261121-013738`: median golden-day L̄ **196.151** (Example7 282.836,
Modern Flat 37.648, Tiny Flat 109.467, Alps 5420.312); on a grid of `key` step 0.0025 and `adaptation` step 0.001 **one
point meets every band: `key` 0.1275, `adaptation` 0.818** (neighbours miss by 0.02 to 0.2 points). `tone.key` 0.105 →
**0.1275**, `tone.adaptation` 0.85 → **0.818**, `tone.referenceLuminance` 191.402 → **196.151**.

**The ninth case, `modern-flat-night-ceiling-off`** (Modern Flat at 23:00 with the ceiling light off: the night pair that
shows what the ceiling light changes, which the day pair did not). Its SunFlow reference took 3772.2 s, rendered alone
and cached in `compare\sunflow\`; nine cases in one JVM ran SH3D's 2 GB heap out (model and texture caches fill with
every home, `rent-A9`'s 489 MB among them), so `ComparisonWinTest` clears `ModelManager` and `TextureManager` after each
case (`6dc4181`). `compare.py` lost its Geometry and Equal-flux columns (they modelled Plan 2's polygon light; contract
§8 says so), and `test_a_plan2_npz_still_retones` pins the tone values renderer 0.2.0 ran with.

### The final runs (Task 7, 21 Nov)

No SH3D, Java or renderer process was running before (checked with `tasklist`), and none was killed. The branch's
renderer 0.3.0 with the final values was already installed (its `data/tunables.json` equals `config/tunables.json`, its
code equals `render-core/sunroom_render/` at `df1ff9c`; checked by `diff`), so nothing was reinstalled. The worktree
carries an untracked git-ignored symlink `golden/local-scenes.json` to the main checkout's (`rent-A9` is a comparison
case only with it); it is not committed. One Windows test or GPU job at a time, in this order:

1. `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew build windowsTest validateTestPackages`: **exit 0**,
   BUILD SUCCESSFUL in 5 m 13 s. Unit tests **444**, `integrationTest` **9**, `windowsTest` **92** (0 failures, 0
   errors, 0 skipped in each), `validateTestPackages` ok on **all 20 packages** (0 validator errors, schema valid, hash
   ok; the new `shiny-materials` and the sphere-light `modern-flat-ceiling` among them). The plugin file:
   `plugin/build/libs/Sunroom-0.3.0.sh3p` (226,959 bytes).
2. `.venv/bin/python plugin/tools/m3_check.py`: **exit 0**, `problems: []` (`RendererClientWinTest` 7, `GpuPhotoWinTest`
   8, `OutOfMemoryWinTest` 1, no failures). Hello over the plugin's command: renderer 0.3.0, LuxCore 2.10.1, RTX 3070
   Ti 8191 MB, driver 621.01, OptiX; warm hello 0.815 s; device line 0.858 s; first frame **9.299 s** (load 5.367 s,
   first sample 3.147 s, 64 samples); **largest frame gap 0.687 s** at 1024 × 768 Standard (TH-04 1 s; Plan 2's final
   re-run 0.766 s), toning on every preview; stop → finished **0.527 s** (TH-05 2 s) and 0.527 s while loading, the next
   render `DONE` in the same process; VRAM after hello 2393 MB, peak 3685 MB, 3 s after the stop 2393 MB (**AC-07-1:
   delta 0 MB**, bar 100 MB); crash detected 0.218 s, shown in the dialog 0.214 s (TH-06 2 s); out of memory
   `out-of-core` as before on this PC (9216 MB of textures on 8191 MB, done on the GPU in 85.7 s, the next render
   `DONE`); re-tone 0.170 s, shown 0.202 s (bar 2 s); the 0.1.0 renderer refused (“GPU Photo needs 0.3.0 or later”,
   Render off); close while rendering 0.616 s. Its fixture is a day home, so it does not exercise the doubled night
   halts (the night path is Task 2's runs and the comparison run).
3. `.venv/bin/python plugin/tools/m3_check.py --golden`: **exit 0**, `problems: []`, `GoldenRenderWinTest` 4 tests, 0
   failures, 130.0 s. Every home through GPU Photo's controller at 1024 × 768 Standard with its own ceiling setting
   (Modern Flat's is on), `done` on the GPU, not stopped, no notes, not black, the home unchanged. Times in seconds
   (Plan 2's final re-run in `docs/phase2-log.md` above has the same columns):

   | Home | Ceiling lights | Read | Export | Load | Start | First preview | Render | Denoise | Total | Frames | Largest gap | Samples | VRAM peak | Speckles | Grain |
   | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
   | `example7` | off | 1.118 | 3.220 | **5.441** | 1.491 | 12.646 | 9.973 | 1.375 | 20.620 | 9 | 0.806 | 64 | 2743 MB | **0** | 2.5e-5 |
   | `modern-flat` | **on** | 0.795 | 2.958 | **5.180** | 0.945 | 9.818 | 10.176 | 1.065 | 19.716 | 13 | 0.728 | 65 | 2733 MB | **5** | 1.873e-3 |
   | `tiny-flat-35m2` | off | 0.440 | 2.124 | **3.242** | 0.696 | 8.639 | 10.705 | 1.374 | 17.981 | 13 | 0.671 | 65 | 2633 MB | **1** | 2.33e-4 |
   | `alps-hotel` | off | 1.743 | 1.755 | **4.683** | 2.298 | 9.338 | 5.667 | 1.180 | 13.616 | 5 | 0.693 | 68 | 2703 MB | **0** | 0 |

   **Second render, nothing changed:** every home `reusing, rendering`, `sceneReused` true; first preview from the
   click 5.379 (Example7), 4.027 (Modern Flat), 3.812 (Tiny Flat), 5.850 s (Alps Hotel) (bar 10 s, [TH-34]; Plan 2
   3.5–6.4 s); `load_s` 0.151–0.408 s; samples 66, 70, 64, 72. First load 3.2–5.4 s (bar 10 s, [TH-33]). AC-40-1 and
   AC-40-2 still hold. Speckles by day: Modern Flat **5** (the day clamp 80000 lets a few fireflies through; Plan 2: 0)
   and Tiny Flat 1, the bar proposed in [TH-36] being 5; grain: Modern Flat's 1.873e-3 is the dots on its ceiling that
   Suhayb passed by day in Plan 2.
4. `plugin/tools/windows_test.sh --select Plan2ChecklistWinTest` (the automated step 5 of Plan 2's checklist, `rent-A9`
   with the real GPU Photo dialog and renderer, now at 0.3.0 with the sphere ceiling light):
   **exit 0**, 1 test (the eight steps), 0 failures, 363 s, all steps pass, on `rent-A9` at 1920 × 1440 Standard
   through the real dialog and renderer (0.3.0, LuxCore 2.10.1): opening (device line
   `NVIDIA GeForce RTX 3070 Ti · 8 GB · driver 621.01 · LuxCore 2.10.1 · OptiX`, `0.0 EV`, Auto off, Ceiling lights
   ticked); (a) +1 EV reached a preview 0.727 s after the move (luma 129.9 → 137.7, and 131.3 back at 0; the frames'
   exposures 0.0, 1.0, 1.0, 0.0); (b) the re-tone 0.432 s (bar 2 s), shown 0.5 s, no new job; (c) Auto: the image equal to
   the final one, 0 differing pixels; (d) the saved PNG equals the shown image; (e) +1.0 EV kept on reopening, then
   `reusing` with load 0.78 s; (f) both box changes reload (loads of 15.2 s and 15.0 s), ceiling lights 0 and 13 (spheres
   now), the image's mean luma 84.8 without and 90.1 with them (off over on 0.942; Plan 2: −3 %), 0 speckles in both;
   (g) the home file's SHA-256, time and size unchanged and `isModified` false. The night renders ran 130 to 131
   samples (twice Standard's 64: the night factor through GPU Photo's own path), the job in 66.5 to 66.8 s. It kept to
   `sunroom.jobs` (the test's own `%TEMP%\sunroom-wintest\out\plugin-jobs`): the listing of the real
   `%LOCALAPPDATA%\Sunroom\jobs` (13 entries) is identical, names and times, before the first run and after the last
   (compared with `find -printf`), and `rent-A9.sh3d` (316,344,901 bytes, 19 Nov 21:35, SHA-256 `a902f1f8…c82c`) is
   identical by my own `stat` and `sha256sum` before and after. No SH3D, Java or renderer process was left running
   after each step (`tasklist`).

**The final comparison run** (nine cases, `ComparisonWinTest` all cached then `compare.py`, Task 6):
**`C:\Users\Suhayb\AppData\Local\Sunroom\compare\20261121-021058`** (`index.html`), GPU at Standard, 1024 × 768; mean
display luminance as contract §13; Plan 2's final run `20261120-165039` for comparison (speckles by `ImageMetrics`' metric on `gpu-auto.png`,
grain by `clean_check.grain`, both measured on the images the pages show):

| Case | GPU ÷ SunFlow, Plan 2 → now | Grain ×10⁻³, Plan 2 → now | Speckles, Plan 2 → now | Render s now |
| --- | ---: | ---: | ---: | ---: |
| `alps-hotel` | 0.488 → 0.639 | 0 → 0 | 0 → 0 | 5.7 |
| `example7` | 1.522 → 1.726 | 0 → 0.032 | 0 → 0 | 10.1 |
| `example7-night` | 1.032 → 1.020 | **2.810 → 1.877** | 385 → **191** | 18.9 |
| `modern-flat` | 0.365 → 0.412 | 1.849 → 1.858 | 0 → **5** | 10.1 |
| `modern-flat-ceiling-off` | 1.365 → 1.488 | 1.506 → 2.179 | 0 → **4** | 10.7 |
| `modern-flat-night` | 0.185 → 0.294 | **2.715 → 0.030** | 0 → 0 | 20.4 |
| `modern-flat-night-ceiling-off` (new) | — → 0.590 | — → **2.197** | — → 0 | 20.3 |
| `rent-A9` (23:00, ceiling on) | 0.182 → 0.186 | 0.042 → 0 | 0 → 0 | 20.9 |
| `tiny-flat-35m2` | 0.916 → 1.085 | 0.044 → 0.230 | 0 → 0 | 10.6 |

Night over day (`compare.py --summary`): 1.52 → **1.0085** (bar 1.0). The night renders take 1.6 to 1.9 times Plan 2's
9.9 / 13.1 / 13.2 s in these runs (`example7-night` 18.9 s, `modern-flat-night` 20.4 s, `rent-A9` 20.9 s) and 1.85 to
1.95 times in Task 2's clean-check runs against 64 samples at night (loading and the fixed costs are not doubled). The GPU's own
frames are the images the pages show (`gpu-auto.png`); the toned `final.npz` equals the renderer's `final.png` pixel for
pixel on all nine cases.

**The tone rules before and after** (contract §13, `compare.py --summary`):

| Rule | Plan 2's final run (`20261120-165039`) | Now (`20261121-021058`) | Bar |
| --- | --- | --- | --- |
| (a) day GPU ÷ SunFlow, median | 0.916 | **1.085** | 0.9–1.1 |
| (b) night ÷ its day, mean display | 41.2 % (Example7), 49.6 % (Modern Flat) | **35.9 %**, **69.9 %**, and the ceiling-off pair **35.1 %** | 35–70 % |
| (c) flat 255 in the window boxes | Tiny Flat 1.026 %, Example7 0 % | **0 %, 0 %** | ≤ 1 % |
| Visible sky ÷ SunFlow (recorded) | 2.89 (Example7), 3.54 (Tiny Flat) | **0.864**, **0.495** | 0.7–1.4, not enforced |
| Night sky over the lamp-lit wall | 0.69 | **0.630** (sky 0.170, wall 0.269) | below 1 |
| Median day L̄ (config `referenceLuminance`) | 191.469 (191.402) | 196.150 (196.151) | |
| Night grain over day grain | 1.52 | **1.0085** | 1.0 |

(a) is 8.5 % brighter than SunFlow's median now (Example7 1.73 ×, Modern Flat 0.41 ×); (b) holds on a knife edge
(R19): Modern Flat's night is about twice as bright on screen with its ceiling light as without, the band's whole
width (70 / 35), so any change to packages or renderer pushes one end out; renders repeat to 0.03 points.

**Pages for Suhayb** (a one-off script kept out of the repo, step 2):
`C:\Users\Suhayb\AppData\Local\Sunroom\compare\look-fixes-20261121-024141` with `index.html` and one self-contained page per item, `1-night-grain.html`, `2-sky.html`,
`3-ceiling-light.html`, `4-shininess.html`, `5-daylight.html` (28 MB: the images are copied in, `img\` and `crops\`, so
a double click or Win+R opens them). Each page: the question and open point at the top; the full images Plan 2 | now |
SunFlow (“—” for Plan 2 on the new case) with the crop rectangles drawn in yellow; the mean brightness, speckles and
grain of each image; then 2 × nearest-neighbour crops of 256 × 192 px in the same order, the rectangle stated. The
rectangles (x0, y0 of the 1024 × 768 image): night grain `example7-night` A (690, 30) wall, B (768, 0) ceiling corner;
`modern-flat-night` and `modern-flat-night-ceiling-off` A (768, 128) wall, B (256, 16) ceiling; `rent-A9` A (560, 50) wall,
B (520, 0) ceiling corner; sky Tiny Flat A (0, 0), Example7 A (96, 0); ceiling light `modern-flat-night` and its
ceiling-off case A (330, 420), `rent-A9` A (330, 340); shininess Example7 A (0, 336), B (0, 512), Tiny Flat A (320, 380),
B (640, 380); daylight Example7 A (200, 432), B (512, 224), Modern Flat C (0, 288) (where its five isolated bright pixels
are: (338, 251), (645, 284), (1, 332), (115, 359), (91, 384)).

**Three things Claude saw on the pages that no bar covers** (for Suhayb's eye, and in the backlog):

- **The panes are grainy.** The sky seen through glass is composed from the raw remainder behind the glass, and where the
  mask is about 0.6 (real windows) it shows pixel noise: the deviation of the luma from its 3 × 3 neighbours is 18.5
  levels on Example7's pane (200, 30) to (300, 110) and 8.2 on Tiny Flat's (10, 8) to (70, 60), against 0.3 and 0.2 in
  Plan 2 and 0.3 in SunFlow's. Task 3's tests used glass that passes about 1; these windows pass 0.6.
- **Tiny Flat's window is yellow below the sky**: the lit ground outside, not sky (the mask ends above it), tones to
  yellow as in Plan 2.
- **The floor shadows under the ceiling light are not distinct** on `modern-flat-night`'s chairs and table, where
  SunFlow's are; the ceiling-off crop carries white dots (grain 2.2e-3). The shininess change is modest on Example7's
  sofas and Tiny Flat's mattress (SunFlow's show a clear sheen).

### Fix wave after the final review (21 Nov)

The whole-branch review (`7a9b507..431d5a9`, verdict “with fixes”) found one critical defect, three important ones and
a list of minors; the controller ruled R20 and R21 (“Rulings made during execution”, below), and one fix wave fixed them all, measured again on Windows
and rebuilt the pages. The review's findings, the ledger and the wave's report are in the scratch workspace; what was
not fixed is in the backlog file.

**What was wrong and what changed**

- **C1, the panes were speckled.** The sky marker's mark is the coverage × the glass's transmission (about 0.6 behind
  SH3D's window glass); Task 3 took it as the coverage, so inside every pane the composite put the glass's undenoised
  reflection of the room back at weight 0.4, raw noise and all (the denoiser leaves the glass's random pass-through as
  it is: 8.3 % from pixel to pixel after it, 8.9 % before, measured in small panes). Now (`sky_layers.py`, the helpers
  moved out of `engine.py`) the transmission T is the window's mean mark per channel and the coverage the mark over T,
  1 inside glass; fully covered pixels take no background; rims take the denoised pixels beside them (a non-finite one
  left out); panes under 9 px between mullions are settled too, the bars between them taking the local mean of the raw
  remainder. `final.npz` gains `sky_transmission`. Fixture (denoised, 64 samples, 128 × 96, glass passing 0.6): pane
  noise 4.28 → **0.17** levels, the pane at the picture's colour (89, 138, 213 against 90, 140, 220 with the horizon
  blend) where it was at 62 %; a mullion grid of 6 × 7 px panes: every pixel with no bar beside it at coverage 1 and the
  picture's colour within 2 levels, the rims within 3 of the bar and the picture.
- **I1 and R20, the dull sky.** Through glass the composite now shows the picture's colour with the glass's hue only,
  undimmed; the physical variant (dimmed by the glass in linear light) is `tone.GLASS_DIMS_THE_SKY`, one line, shown
  on page 2 beside it.
- **I3 and R21, shiny pieces lost half their colour.** `glossy2` dims its base by about 1 − `ks`; a material with the
  specular layer now takes `kd` ÷ (1 − `ks`), capped at 1. A red panel off the highlight under a white `Ks`: 0.54 / 0.58
  of its matte colour before, **1.04** after; a green one under a tinted `Ks`: 0.76 / 0.92 / 0.54 before, 1.01 / 1.02 /
  1.04 after (within 5 %, the coat's own sheen included).
- **I2, the tone values moved.** In the run with the fixes at Task 6's values (`20261121-041404`), (a) was **1.109**
  (Tiny Flat, the median, 1.085 → 1.109: brighter panes) and Example7's night pair **34.8 %**, both out of their bands.
  By Task 6's procedure (offline re-tones of that run's `final.npz`; L_ref the golden median L̄ with the sky left out,
  208.130) a coarse grid (`key` 0.10–0.16 step 0.005, `adaptation` 0.78–0.92 step 0.005) found no point meeting every
  band and a fine one (`key` step 0.0005, `adaptation` step 0.001) two: `key` 0.1275 (unchanged), `adaptation` 0.818 →
  **0.82**, `referenceLuminance` 196.151 → **208.13**: (a) 1.099, (b) 35.1 / 69.9 / 35.3 %, a margin of 0.06 points
  (0.0007 in (a)). The renderer was reinstalled with them and the run repeated: the final run below.
- **Minors.** m1: a renderer 0.2.0 refuses every 0.3.0 package as `bad-scene` (its schema lets `lights` hold no
  `ceiling`), not “draws no ceiling light”: protocol, `GpuPhotoController`'s Javadoc and the test's messages say so.
  m5: the two flaky tests got measured bars (below). m6: protocol §5.4 says how an older job re-tones with newer tone
  values. T2 M4: contract §9's `custom` row. T3 M1: a NaN sky coverage covers nothing beside an unlit layer. T3 M2:
  `sky_view` before the last stop check (a test stops during it). T3 M10: the non-finite mask. T3 M15: the rebase's
  docstring rewritten. T4 M2: PR:352 and PR:353 (not 354, 355). T4 M3: the visible-sphere note in the protocol's list.
  T5 M3: a negative MTL specular channel is written as 0 (a Java test). T5 M4: other viewers in contract §5. T6 M2:
  `radiance_clamp`'s docstring. T7 M1–M9: the decisions row, the log's pointers and headline, crop C, the night-time
  range, the backlog's folder count, review.md's rows, gridPeak measured again, the Win+R string.

**Commits** (on top of `431d5a9`):

- `f287e7b` Write a negative specular channel as 0, glTF's minimum (T8, AC-10-1)
- `dd24608` Measure the grain inside the panes: clean_check's paneNoise (AC-12-3)
- `a970fb9` Let a NaN sky coverage cover nothing beside an unlit layer (AC-12-3)
- `5ed1bec` Keep the sky's coverage apart from the glass's transmission; through glass the picture's hue, undimmed (AC-12-3)
- `6c53827` Work out the sky view before the last stop check (AC-12-3)
- `618e063` Say how the day clamp is chosen now, by the light it takes out (UC-20)
- `f294b8c` Keep a shiny material's base colour under glossy2's coat (T8)
- `dd1c30a` Give the two flaky sky tests bars that hold, measured (AC-12-3)
- `0cd53bc` Say that a renderer 0.2.0 refuses a 0.3.0 package; list the visible-sphere note (AC-19-1)
- `c95c475` Cite the ceiling sphere's centre and radius at PR:352 and PR:353 (AC-19-1)
- `b63d4ea` Report the pane noise per case in the look summary, GPU and SunFlow (AC-12-3)
- `c3cc116` Say that a custom preset's halts are doubled at night too (UC-20)
- `b85a6a8` Propose a pane-noise bar, checks.paneNoiseMax 1.0 (AC-12-3)
- `6645161` Derive the tone values again after the fix wave: adaptation 0.82, reference 208.13 (AC-31-1)
- `05f1e14` Record the shiny base's compensation and the extension in other viewers in contract §5 (T8)
- `7f0fb7d` Say how an older job re-tones with a newer renderer's tone values (AC-31-2)
- `62d9621` Record the sky layers and tone values as rebuilt by the fix wave (AC-12-3, AC-31-1)
- `3c9f33c` Name the pane noise and the fix wave's values in CLAUDE.md's commands (AC-12-3)
- `05b47b0` Bring review.md's tone, speckle, grain and clamp rows up to 21 Nov (AC-31-1, UC-20)
- `7bdf2a2` Record R20, R21, the re-derived tone values and the as-built row's corrections in the decisions log (AC-12-3, T8, AC-31-1)
- `8b9ff7d` Keep in the backlog what the fix wave left or found; drop what it fixed (UC-20, AC-12-3, T8)
- this log section and the checklist (the last commit)

**Tests.** `render-core/.venv/bin/pytest -q render-core/tests`: **555 passed** in 142 s (551 after the first changes; Task 7
had 528 + the clean-check tests); `plugin/tools/test_compare.py` **32 passed**. New tests: `test_sky_layers.py` (7:
coverage apart from transmission, tint, open window exact, small panes, no mark, a non-finite denoised pixel, a fully
covered pixel), `test_engine.py` (a pane of real and of tinted glass, denoised: coverage 1, transmission 0.6, the
picture's hue within 2 levels at −1/0/+1 EV, pane noise ≤ `checks.paneNoiseMax`, the physical variant within 2; small
panes between mullions; a stop while the sky view is worked out), `test_tone.py` (a NaN sky coverage beside an unlit
layer; the hue-only default and the physical switch), `test_linear_image.py` (the transmission layer, a pre-fix-wave
file), `test_clean_check.py` (pane region and noise, `measure()`'s `paneNoise`), `test_compare.py` (the summary's
`paneNoise`), `test_materials.py` and `test_scene_loader.py` (R21: `kd` ÷ (1 − `ks`), textured scale, a shiny panel
within 5 % of matte), `MaterialMapperTest` (a negative specular channel). Each failed first on the code before it (the
report has the RED lines: e.g. the real-glass pane's coverage 0.586 instead of 1, the mullion grid's 0 fully covered
pixels, the shiny panel at 0.507 / 0.455 of matte, the stop test's `start_s` 0.003). The two flaky tests (final review
m5): `test_a_night_sky_texture_is_dim` now averages the whole floor at 64 samples (the 2 × 2 centre at 16 samples had a
standard deviation of 1 % and outliers to 6 % against its 5 % bar; now 0.3 % and 1.5 % over 60 runs);
`test_AC_12_3_the_sky_layer_marks_open_and_glazed_sky_only`'s flake was not its mean bars, as the review supposed (they
vary by 0.0014 on the CPU and 0.0002 on the GPU over 40 runs) but its exact per-pixel bar on the open window, where
LuxCore now and then puts one pixel at 1.006 to 1.035 (5 of 150 CPU runs): the median stays exact, 99 % of the pixels
too, all within 5 %. Each run alone 10 times: **10 of 10** passed, both; the marker test 100 times in one process on the
CPU, 0 failures. Four other tests flaked in full runs and did so before the wave too (backlog). Plugin: `cd plugin &&
JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew build`, exit 0: unit tests **445**, `integrationTest` 9, 0
failures; `Sunroom-0.3.0.sh3p` **226,977 bytes**. `windows_test.sh --select ComparisonWinTest` re-exported the nine
packages with the fixed exporter (10 tests, 0 failures, the SunFlow references cached).

**The panes** (`clean_check.pane_noise` over the final run's sky mask; levels; Task 7's own box measure in brackets,
the deviation inside Example7's (200, 30)–(300, 110) and Tiny Flat's (10, 8)–(70, 60)):

| Case | Before the fix (`20261121-021058`) | Now (`20261121-043024`) | Plan 2 (`20261120-165039`) | SunFlow |
| --- | ---: | ---: | ---: | ---: |
| `example7` | 13.65 (16.98) | **0.19** (0.19) | 0.27 (0.22) | 0.42 (0.23) |
| `tiny-flat-35m2` | 7.03 (4.68) | **0.07** (0.10) | 0.10 (0.12) | 0.18 (0.23) |

Task 7 reported 18.5 and 8.2 with its own formula; on the same images these two measures give the figures above. The
proposed bar is `checks.paneNoiseMax` **1.0** ([AC-12-4], [TH-39] in review.md §7). Inside the panes the sky mask is now
1.0 (it was about 0.6), the transmission layer 0.60.

**The final run** (nine cases, Standard, 1024 × 768, renderer reinstalled with the final values):
**`C:\Users\Suhayb\AppData\Local\Sunroom\compare\20261121-043024`** (`index.html`). The run with the fixes at Task 6's
tone values, where the tone search began, is `20261121-041404`. The toned `final.npz` equals the renderer's `final.png`
pixel for pixel in all nine.

| Case | GPU ÷ SunFlow, Plan 2 → Task 6 → now | Grain ×10⁻³, Task 6 → now | Speckles, Task 6 → now | Render s now |
| --- | ---: | ---: | ---: | ---: |
| `alps-hotel` | 0.488 → 0.639 → 0.631 | 0 → 0 | 0 → 0 | 5.8 |
| `example7` | 1.522 → 1.726 → 1.774 | 0.032 → 0.012 | 0 → 0 | 11.3 |
| `example7-night` | 1.032 → 1.020 → 1.025 | 1.877 → 2.045 | 191 → 190 | 19.0 |
| `modern-flat` | 0.365 → 0.412 → 0.410 | 1.858 → 1.907 | 5 → 5 | 10.8 |
| `modern-flat-ceiling-off` | 1.365 → 1.488 → 1.481 | 2.179 → 2.102 | 4 → 5 | 10.2 |
| `modern-flat-night` | 0.185 → 0.294 → 0.292 | 0.030 → 0.035 | 0 → 0 | 20.4 |
| `modern-flat-night-ceiling-off` | — → 0.590 → 0.590 | 2.197 → 2.284 | 0 → 0 | 20.5 |
| `rent-A9` (23:00, ceiling on) | 0.182 → 0.186 → 0.185 | 0 → 0 | 0 → 0 | 20.9 |
| `tiny-flat-35m2` | 0.916 → 1.085 → 1.099 | 0.230 → 0.115 | 0 → 0 | 12.1 |

| Rule | Task 6 (`20261121-021058`) | Fixes at Task 6's values (`20261121-041404`) | Now (`20261121-043024`) | Bar |
| --- | --- | --- | --- | --- |
| (a) day GPU ÷ SunFlow, median | 1.085 | **1.109** (out) | **1.099** | 0.9–1.1 |
| (b) night ÷ its day | 35.9 %, 69.9 %, 35.1 % | **34.8 %** (out), 69.6 %, 35.0 % | **35.15 %, 69.91 %, 35.29 %** | 35–70 % |
| (c) flat 255 in the window boxes | 0 %, 0 % | 0 %, 0 % | **0 %, 0 %** | ≤ 1 % |
| Visible sky ÷ SunFlow (recorded) | 0.864 (Example7), 0.495 (Tiny Flat) | 1.235, 1.292 | **1.234, 1.292** | 0.7–1.4, not enforced |
| Pane noise (Example7, Tiny Flat) | 13.65, 7.03 | 0.19, 0.07 | **0.19, 0.07** | 1.0 (proposed) |
| Night sky over the lamp-lit wall | 0.630 | 0.619 | **0.616** | below 1 |
| Median day L̄ (config `referenceLuminance`) | 196.150 (196.151) | 208.130 (196.151) | **208.132 (208.13)** | |
| Night grain over day grain | 1.0085 | 1.129 | **1.087** | 1.0 |

The night renders take 1.55 to 1.9 times Plan 2's in this run (19.0 to 20.9 s against 9.9 to 13.2 s; T7 M5: the pages
and this log now give the same range, with Task 2's 1.85 to 1.95 against 64 samples beside it). (a) and (b) are on a
knife edge again: 0.1 points of margin in (a), 0.09 in (b).

**The day clamp's light loss on the final packages** (`clean_check.py --clamp 0 80000`, the five day packages of the final run; `clean-fwdayclamp-20261121-043430`, and
Example7 again with 90000 and 100000 in `clean-fwe7clamp-20261121-043819`):

| Case | Light 80000 takes | Speckles unclamped → 80000 | `gridPeak` at 80000 | Grain ×10⁻³ at 80000 |
| --- | ---: | ---: | ---: | ---: |
| `example7` | **2.22 %**, **2.13 %** (Task 6: 1.87 %) | 12 → 0, 14 → 0 | 0.00038, 0.00033 | 0.012, 0 |
| `modern-flat` | 0.24 % | 18 → 5 | 0.00133 | 1.882 |
| `modern-flat-ceiling-off` | 0.22 % | 20 → 5 | 0.00171 | 2.061 |
| `tiny-flat-35m2` | 0.68 % | 9 → 0 | 0.00079 | 0.130 |
| `alps-hotel` | 1.06 % | 0 → 0 | 0.00012 | 0 |

**Not confirmed on Example7**: 80000 now takes 2.1 to 2.2 % of its light, over `checks.dayClampLightLossMax` (0.02).
Cause: R21. Its shiny pieces keep their colour and light the room more (the unclamped mean over the same pixels 944.6 →
983.3, +4.1 %), so the clamp takes more; the sky left out the old way (mark ≥ 0.5) gives 2.20 %, so the new coverage is
not the cause. 90000 takes 1.94 % and 100000 1.69 % of Example7's. The value stays 80000 for Suhayb's verdict (page 5,
item 5): by the design's rule (§6.2, the light wins) it would be 90000, which also moves (a) and (b) (both on a knife
edge) and needs the tone check again. `gridPeak` measured again on the day images (T7 M8): at most 0.00171 (bar 0.0074).

**At 4096 × 3072** (final review m4; Example7's package of the run, halt lifted, over protocol v1 as the plugin drives
it, stopped 12 s after the first preview; `stop4k-20261121-041917`): previews every **4.04–4.19 s** (Plan 2 3.2–3.4 s; TH-04's 1 s is set at 1024 × 768), the first after 39.1 s (load 6.5 s,
first sample 24.9 s; Plan 2 34.7 s); Stop → `done` **5.83 s** (Plan 2 5.42 s; TH-05 2 s: missed by 3.83 s, by 3.42 s
before), `done` stopped at 10 samples, not denoised, exit 0 after `bye`; VRAM idle 1535 MB, **peak 4131 MB**, 1535 MB 3 s
after the stop (delta 0). The sky layers add about 0.8 s to each preview and 0.4 s to the stopped job's final writing at
this size (the coverage and transmission's box sums on Example7's large windows, the composite, a fifth `final.npz`
layer of 50 MB).

**M3 check** (`.venv/bin/python plugin/tools/m3_check.py` on the reinstalled renderer): **exit 0**, `problems: []`
(`RendererClientWinTest` 7, `GpuPhotoWinTest` 8, `OutOfMemoryWinTest` 1, no failures). Warm hello 0.81 s; device line
0.791 s; first frame 9.235 s; **largest frame gap 0.808 s** at 1024 × 768 Standard (TH-04 1 s; Task 7 0.687 s); stop →
finished **0.487 s** (0.549 s while loading; TH-05 2 s); VRAM after hello 1543 MB, peak 2835 MB, 3 s after the stop
1543 MB (**AC-07-1: delta 0 MB**); crash detected 0.227 s, shown 0.229 s (TH-06 2 s); out of memory `out-of-core` as
before, the next render `DONE`; re-tone 0.177 s, shown 0.218 s ([TH-35] 2 s); the 0.1.0 renderer refused.

**Pages for Suhayb** (the one-off script stays out of the repo): **`C:\Users\Suhayb\AppData\Local\Sunroom\compare\look-fixes-20261121-044006`**
(35 MB; the first pages, `look-fixes-20261121-024141`, are left as they were). The index gives each page's literal Win+R
string (T7 M9). Page 1 (night grain) gives the fix wave's figures and says that the day reference moved with the day
clamp (m2); page 2 (sky) shows **Plan 2 | now, hue only (shipped) | the physical variant, dimmed by the glass (the same
render, `final.npz` toned with `tone.GLASS_DIMS_THE_SKY`) | SunFlow** for both homes' windows, with each image's pane
noise, asks A, B or C, and asks separately about Tiny Flat's yellow ground (fallback B or leave it; m3); page 3 the
ceiling light as before with the new (b); page 4 adds Alps Hotel's red shutters and Example7's brass fireplace insert
(saturated pieces with Java 3D's white shine, Plan 2 | now | SunFlow) and asks about colour as well as shine; page 5's
crop C, (0, 208) to (688, 424), holds all five of Modern Flat's isolated bright pixels, ringed on a second row (Task 7's
crop C held three of its five; T7 M3), and gives the clamp's 2.1–2.2 % with 90000 as an option.

**Folders.** Created and kept, all cited here and in contract §13: `20261121-041404` (2.1 GB), `20261121-043024` (2.1 GB),
`stop4k-20261121-041917` (0.9 GB), `clean-fwdayclamp-20261121-043430` (1.1 GB), `clean-fwe7clamp-20261121-043819`
(0.36 GB), `look-fixes-20261121-044006` (35 MB): 6.6 GB. Nothing else was created under `compare\`; nothing was deleted;
`m3_check` reused its own `jobs\ac-09-2` as before.

**Round 2** (the controller's re-review of the fix wave, 21 Nov; Suhayb approved one more round before his verdicts):

- **N1 and ruling R22, the shiny colours' hue.** R21 capped kd ÷ (1 − ks) at 1 channel by channel, so a light colour
  under a white Ks lost its hue: beige (0.8, 0.7, 0.55) became a neutral grey, light wood (0.7, 0.45, 0.25) hue
  (1, 0.90, 0.52) against (1, 0.64, 0.36), Example7's brass fireplace insert (0.66, 0.50, 0.05) `kd` (1, 1, 0.09), Tiny
  Flat's light bed (0.80, 0.83, 0.70) (1, 1, 0.91): 27 untextured materials of the four golden homes, and textures per
  texel. Now one factor s = min(1, 1 ÷ max(g × the base's brightest value)) scales all three channels after the gains g
  (for a texture, its brightest texel per channel by Pillow's extrema, taken where the scene loader decodes the image:
  0.007 to 0.032 s per golden home, Modern Flat's 90 textures the most). Off the highlight a light shiny panel keeps its
  matte hue within 0.003 (beige, light wood) and a two-colour light texture within 0.008 per texel (bar 0.02; 0.12 to
  0.42 before); it is dimmer than matte there (beige 0.66 of its brightness). R21's red panel is unchanged (1.04 of
  matte; bar 5 %).
- **N3**: a NaN or infinite sky mark is zeroed before the box sums (one had cut a pane's fully covered pixels from 960 to
  72). **N4**: `radiance_clamp`'s docstring states the rule and the result. **N5, N6**: the backlog's night times and
  review.md's [TH-39] run. **N2** (bars under about 1 px vanish through glass) is in the backlog, not fixed.
- **The day clamp, by Suhayb's rule for this round** (80000 if every day case is within 2 %, else 90000): after R22
  80000 took **2.15 %** of Example7's light (`clean-r2dayclamp-20261121-121003`), so **90000** is set
  (`render.radianceClamp`). At 90000, two runs (`clean-r2dayclamp-20261121-121003`, `clean-r2clamp90k-20261121-121547`):
  Example7 **1.90 % and 1.91 %**, Modern Flat 0.23 % and 0.34 %, with the ceiling light off 0.22 % and 0.04 %, Tiny Flat
  0.39 % and 0.34 %, Alps Hotel 0.70 % and 0.68 %: all within 2 %. Isolated bright pixels at 90000: Modern Flat 5, with
  the ceiling light off 6 and 6, the others 0; `gridPeak` at most 0.00172.
- **The second round's final run** (renderer reinstalled with R22, N3 and the clamp 90000; the nine packages exported
  again, the exporter unchanged; **`C:\Users\Suhayb\AppData\Local\Sunroom\compare\20261121-122319`**): (a) **1.096**
  (Example7 1.772, Modern Flat 0.410, Tiny Flat 1.096, Alps Hotel 0.631, Modern Flat with the ceiling light off 1.481),
  (b) **35.20 %, 69.89 %, 35.27 %**, (c) 0 % and 0 %: in band at the same tone values (0.1275, 0.82, 208.13), so they
  stay; the golden median L̄ moved to 206.780 (0.65 % under `referenceLuminance`, 0.002 EV). Visible sky 1.235 and
  1.292; pane noise 0.19 and 0.07 (SunFlow 0.42 and 0.18); night over day **1.119** (`modern-flat-night-ceiling-off`
  2.318e-3 over 2.072e-3; `example7-night` 1.866e-3 and 196 isolated bright pixels); speckles by day 0, 5, 6, 0, 0;
  the toned `final.npz` equals `final.png` in all nine. Render time: by day 5.8 to 12.0 s, at night 19.4, 21.7, 21.7 and
  22.9 s, 1.66 to 1.96 times Plan 2's (9.9 to 13.2 s).
- **Tests**: `render-core/.venv/bin/pytest -q render-core/tests` **562 passed** (146 s); `plugin/tools/test_compare.py`
  32 passed; `./gradlew build` exit 0, unit 445, `integrationTest` 9, `Sunroom-0.3.0.sh3p` 226,977 bytes (its packed
  config now `render.radianceClamp=90000`). RED first: on the code before the round the beige panel's hue (1, 1, 1)
  against matte's (1, 0.877, 0.693), light wood (1, 0.903, 0.512) against (1, 0.65, 0.37), the texture (1, 1, 0.952)
  against (1, 0.818, 0.534); the mapping tests `[1.0, 1.0, 1.0]` for beige; the NaN mark's coverage not finite.
- **M3 check** (`.venv/bin/python plugin/tools/m3_check.py` on the round's renderer): **exit 0**, `problems: []`
  (`RendererClientWinTest` 7, `GpuPhotoWinTest` 8, `OutOfMemoryWinTest` 1). Warm hello 0.814 s; device line 0.794 s;
  first frame 9.497 s; **largest frame gap 0.823 s** (TH-04 1 s); stop → finished **0.617 s** (0.640 s while loading;
  TH-05 2 s); VRAM after hello 2100 MB, peak 3392 MB, 3 s after the stop 2100 MB (**delta 0 MB**); crash detected 0.228
  s, shown 0.233 s; out of memory `out-of-core`, the next render `DONE`; re-tone 0.168 s, shown 0.200 s; the 0.1.0
  renderer refused.
- **Pages**: **`C:\Users\Suhayb\AppData\Local\Sunroom\compare\look-fixes-20261121-122756`** (35 MB; the two earlier
  folders are left as they were). Page 4 asks about shine and colour, naming the light shiny pieces (Example7's brass
  fireplace insert, crop C, and Tiny Flat's light bed, crop B) as well as Alps Hotel's red shutters; page 5 gives the
  clamp 90000 and its light loss; page 1 the second round's night figures; all five give their Win+R strings.
- **Folders** created in this round and kept (cited here and in contract §13): `20261121-122319` (2.1 GB),
  `clean-r2dayclamp-20261121-121003` (1.3 GB), `clean-r2clamp90k-20261121-121547` (1.1 GB),
  `look-fixes-20261121-122756` (35 MB). Nothing deleted.

### Rulings made during execution

The controller's rulings (R1–R19) of this work, one line each; the ledger with their reasons stayed in the scratch
workspace, and the ones that change behaviour or the contract are in `docs/decisions.md` (the 20 and 21 Nov rows). The
numbering restarts at R1 for this work (Plan 2's R1–R36 are above).

- R1: pytest functions take a `test_` prefix before the plan's names (pytest only collects `test_*`).
- R2: a “night case” in `look_summary` is a case whose package has `environment.sun.enabled` false, so `rent-A9` and the
  new ceiling-off case count.
- R3: `grain` joins `speckles` in `GoldenRenderWinTest`'s per-home report (and in `m3_check.py`'s fields), so Task 7's
  `--golden` reports it per home.
- R4: if Task 6's night-grain check failed, raise `render.nightSampleFactor` as Task 2 did, up to 2.0; if 2.0 fails, stop
  and report (design §6.1); superseded by R17.
- R5: the first grain definition (the 90th percentile of the residual's deviation over flat tiles) pinned for both
  languages; superseded by R10.
- R6: the edge test uses 32 px checker squares offset by 8 px so every tile holds an edge; R12 accepted the 16 px squares
  (period 32) that make that true.
- R7: the Python grain tests live in `render-core/tests/test_clean_check.py`, where the speckle tests are.
- R8: “the room's light unchanged” by the sky marker means the floor patch of `final.npz`'s linear radiance with and
  without the sky layer, within 1 %; toned comparisons use a fixed exposure (the automatic one changes by design).
- R9: `ks` = √(linearised `specularColorFactor`) / 2, not SunFlow's raw `Ks` (the contract linearises every colour; the
  specular-to-diffuse ratio stays nearer SunFlow's).
- **R10: the grain statistic changed** to bright dots in flat areas (the share of flat-tile pixels at least 32 levels
  above their 3 × 3 mean), because the std of the residual ranked Modern Flat by day as grainy as by night (night over
  day 0.90, a vacuous bar); his “white dots” and design §6.1's “low-threshold speckle count” point there.
- R11: `clean_check.measure()` prints `grain`, which Task 2 needed.
- R12: the 16 px checker offset by 8 px accepted for the edge test; a subagent's Sonnet commit trailer accepted as the
  accurate attribution.
- **R13: LuxCore's light-sampling cache dropped** (unusable in pyluxcore 2.10.1: unbounded memory at its defaults, 4 to
  66 s and worse grain bounded); the design's “free fix” is void; the default `LOG_POWER` stays, nothing is set.
- **R14: `render.nightSampleFactor` = 2.0**; no setting meets the bar on `example7-night` within twice the time (1.05 as
  built, 1.14 in the sweep); per design §6.1 no despeckle and no other fix, and the numbers go to Suhayb as a verdict.
- R15: the glazed-window test asserts each glazed pixel against the composite's own expectation within 2 levels, plus the
  picture colour within 2 where s ≥ 0.99 (glass passes 98.8–100 %, which is up to 3 levels against the bare picture).
- **R16: one roughness formula (SunFlow's) for every shininess above 1**; a black-specular material has no specular layer
  and keeps Plan 2's renderer mapping (`ks` 0.04) with the new roughness; a wording fix, no code change.
- **R17: the night factor is already at its 2.0 cap**, so a miss in Task 6's check (iii) is recorded for Suhayb, not
  fixed (supersedes R4).
- **R18: the sky mask of about 0.6 inside real windows is kept** (the glass's transmission, by design), which puts Tiny
  Flat's window sky at 0.495 × SunFlow's brightness; asked of Suhayb directly (accept, or as bright as SunFlow's).
- **R19: band (b)'s knife edge (69.9 % and 35.1 %) and the day clamp's 4 to 5 speckles on Modern Flat accepted** per
  design §6.2 (the light limit wins) and Plan 2's bands; both put to Suhayb.
- **R20 (fix wave, supersedes R18): the sky through glass shows the picture's colour with the glass's hue only,
  undimmed**, by default (design §8, “through glass shows those colours”; §1, “at the sky picture's own colour”;
  SunFlow); the physical variant srgb(T · lin(D)) is shown to Suhayb on page 2 as the alternative, one line away.
- **R21 (fix wave): shiny materials keep their base colour**: glossy2's dimming of its base under the coat is
  compensated, `kd` ÷ (1 − `ks`) capped at 1, verified by a render within 5 % of the matte colour (design §6.5, “the base
  colour (or texture) as today, plus a glossy specular layer”); Plan 2 packages and black-specular materials unchanged.
- **R22 (fix wave, second round): hue-keeping compensation**: after the per-channel gains, one factor
  s = min(1, 1 ÷ max(g × the base's brightest value)) for all three channels, so the hue is kept exactly and nothing
  clips; for a texture its brightest texel per channel (Pillow's extrema) times its colour factor.

### Where the look fixes leave the criteria

As of the fix wave's second round (final run `20261121-122319`, the first round's figures in brackets where they
moved).

| Criterion | Status | Evidence | Measured vs bar |
| --- | --- | --- | --- |
| [AC-20-3] night grain ([TH-37] proposed) | **Missed** at the 2.0 × cap; `modern-flat-night` and `rent-A9` clean; Suhayb's verdict | `clean_check.py`, `compare.py --summary`, final run | night over day **1.119** (1.087; Task 6 1.0085) (1.0); night 2.318e-3 (ceiling-off), 1.866e-3 (`example7-night`), 2.9e-5, 0; day maximum 2.072e-3; Plan 2's images 1.52; the figure moves 5 to 13 % between runs |
| [AC-20-4] day clamp light ([TH-38] proposed) | **Met** at 90000 (second round; 80000 took 2.15 % of Example7's after R22, 2.13–2.22 % after R21) | `clean_check.py` `lightLoss`, `clean-r2dayclamp-20261121-121003`, `clean-r2clamp90k-20261121-121547` | Example7 **1.90 %** and **1.91 %** (2 %); Modern Flat 0.23 / 0.34 %, ceiling off 0.22 / 0.04 %, Tiny Flat 0.39 / 0.34 %, Alps Hotel 0.70 / 0.68 % |
| [AC-20-2] speckles ([TH-36] proposed 5) and the grid | Day: Modern Flat at the bar, its ceiling-off pair **one over it** (6) at 90000; the grid **met**; night **missed** by `example7-night` | final run, `clean_check.py` | day 0, 5, 6, 0, 0 (0, 5, 5, 0, 0 at 80000); night 196 / 0 / 0 / 0 (385 / 0 / 0 in Plan 2); `gridPeak` at 90000 at most 0.00172 (`checks.gridPeakMax` 0.0074) |
| AC-12-3 sky at its own colour; [AC-12-4] pane noise ([TH-39] proposed) | **Met** by the tests (open window within 2 levels, glass within 2 of the picture's hue, fixture pane noise 0.17, small panes clean, a non-finite mark harmless, mirror physical, no halo, light within 1 %); look by Suhayb (hue only or physical) | `test_scene_loader.py`, `test_engine.py`, `test_sky_layers.py`, `test_tone.py`, final run | pane noise **0.19** (Example7) and **0.07** (Tiny Flat) (13.6 and 7.0 before the fix wave; SunFlow 0.42 and 0.18) (1.0); visible sky 1.235 and 1.292 × SunFlow's (0.864, 0.495; Plan 2 2.89, 3.54) |
| AC-19-1 ceiling light | **Met** as built: SunFlow's sphere per room; shadows by Suhayb at night | `CeilingLightsTest`, `SceneExporterWinTest`, `test_scene_loader.py`, calibration `20261120-233946-calibration` | floor −0.3 %, wall −0.1 % (10 %); √area rows within 0.8 %; shadow, soft shadow, not seen, watts tests; night pair 0.1421 / 0.0696 mean display luminance |
| T8 shiny materials | **Met** by the unit renders and the validator; look and colour by Suhayb | `MaterialMapperTest`, `test_materials.py`, `test_scene_loader.py`, `validateTestPackages` | roughness 0.8079 / 0.4371 / 0.2096 at s 2 / 16 / 128; highlight colour r/g 4.14 for a red specular; off the highlight 1.01–1.04 of the matte colour (0.54–0.92 before R21) (5 %); a light colour's hue within 0.003, a texture's 0.008 (0.12–0.42 before R22) (0.02); 0 validator errors |
| [AC-31-1] automatic exposure | (a), (b), (c) **met** at the re-derived values; (a) and (b) on a knife edge (R19, I2) | `compare.py --summary`, contract §13 | (a) **1.099** (0.9–1.1); (b) **35.15 %, 69.91 %, 35.29 %** (35–70 %); (c) 0 % and 0 % (≤ 1 %) |
| AC-10-1 export validates | **Met** | `validateTestPackages` | 20 packages, 0 validator errors, schema valid, hash ok; a negative MTL specular channel written as 0 (T5 M3) |
| [AC-31-2] brightness without rendering | **Still met** | `m3_check.py`, `Plan2ChecklistWinTest` | re-tone 0.177 s (fix wave) and 0.170 to 0.432 s (Task 7) ([TH-35] 2 s) |
| AC-40-1, AC-40-2 | **Still met** (Task 7; not re-run in the fix wave) | `m3_check.py --golden` | first load 3.2–5.4 s; reuse, first preview 3.8–5.9 s (10 s each) |
| AC-07-1, TH-04, TH-05 | **Still met** at 1024 × 768; at 4096 × 3072 TH-05 missed by 3.83 s (first round; 3.42 s before the fix wave) | `m3_check.py`, `stop4k-20261121-041917` | largest gap 0.823 s (1 s); VRAM delta 0 MB; stop 0.617 s (2 s) (second round; first round 0.808 s and 0.487 s, Task 7 0.687 s and 0.527 s); 4096 × 3072: previews every 4.0–4.2 s, stop 5.83 s, VRAM peak 4131 MB |

[AC-20-3], [AC-20-4], [AC-12-4], [TH-37], [TH-38] and [TH-39] are proposals in `docs/requirements/review.md` §7 until Suhayb's workbook
carries them (with [AC-31-1], [AC-31-2], [AC-20-2], [TH-35], [TH-36] and [TH-13c] of Plan 2).

### For Suhayb's judgement

Things the rules could not settle; each needs his eye or his call. Tell Claude a verdict on each (the checklist's last
step). The pages are in `C:\Users\Suhayb\AppData\Local\Sunroom\compare\look-fixes-20261121-122756` (built after the
fix wave's second round from its final run `20261121-122319`; the earlier pages, `look-fixes-20261121-024141` and
`look-fixes-20261121-044006`, are left as they were).

1. **Night grain at the cap (R14, R17).** The measure (`grain`: the share of flat-area pixels that are bright dots) fell
   from 2.81e-3 and 2.72e-3 (`example7-night`, `modern-flat-night`, Plan 2) to 1.87e-3 and 0.029e-3 in the fix wave's
   final run; `rent-A9` is 0. Night over day is **1.119** against the bar 1.0 (1.087 in the fix wave's first round,
   1.0085 before it: the figure moves 5 to 13 % between runs of the same packages), at the 2.0 × night-sample cap: the
   largest night grain is `modern-flat-night-ceiling-off` (2.318e-3 against the day maximum 2.072e-3, Modern Flat's
   ceiling-off pair by day); `example7-night` keeps 196 isolated bright pixels (385 in Plan 2, 635 before Plan 2's night
   clamp). **The day reference moved** (final review m2): the day clamp, 90000 now (item 5), leaves more grain in the day
   images (day maximum 2.07e-3 now, 1.84e-3 in Task 2's measure at the old clamp), so part of the fall from Plan 2's 1.52
   is noisier days, not cleaner nights: against Task 2's day level the figure would be about 1.26. Night renders take
   **1.66 to 1.96 times** Plan 2's in the final run (19.4 to 22.9 s against 9.9 to 13.2 s) and 1.85 to 1.95 times in
   Task 2's measure against 64 samples. Page 1. Verdict: accept the night grain as it is; or want it cleaner still (a
   longer render, or a clean-up pass: design §6.1 rules out a despeckle that removes real glints, so this means a new
   decision); or no-go.
2. **The sky through windows (R20).** Through glass the sky now shows the picture's colour with the glass's hue only,
   undimmed (what Claude ships, **A**): 1.29 × (Tiny Flat) and 1.23 × (Example7) SunFlow's brightness in the sky boxes,
   where the first pages had 0.495 and 0.864 and Plan 2 3.54 and 2.89. Page 2 shows beside it the **physical variant,
   B**, the same render with the picture dimmed by what the glass passes (about 60 % of its light), which is one line in
   `tone.py` (`GLASS_DIMS_THE_SKY`). **The panes are clean now** (the fix wave's C1): pane noise 0.19 (Example7) and 0.07
   (Tiny Flat) levels against SunFlow's 0.42 and 0.18 and 13.6 and 7.0 on the first pages. Not part of this item: the
   lower part of Tiny Flat's window is still yellow (the sunlit ground outside, not sky; final review m3). Verdict: A
   (hue only, as shipped), B (physical, dimmed by the glass) or neither (say what is wrong); and, separately, whether you
   want the design's fallback B for the ground (a tone curve that keeps the hue in bright areas, its own piece of work:
   it changes every image's look) or leave it.
3. **The ceiling light: shadows and strength (R19).** Page 3. One sphere per room as SunFlow's; the sphere casts shadows
   (tested), and the on/off pair at night now differs: mean display luminance 0.1421 with and 0.0696 without the ceiling
   light (SunFlow 0.4858 and 0.1181). Claude's reading of the crops: SunFlow's floor shows distinct shadows under the
   chairs and table, ours only a darker floor there, so look at whether the shadows are back; the ceiling-off crop also
   carries white dots (grain 2.3e-3) that the ceiling-on crop does not. Night band (b) holds on a knife edge, 69.9 % and 35.3 % (band 35 to 70 %), because
   the ceiling light roughly doubles the night image, the band's whole width. Verdict: the shadows are back and the
   strength is right; or the shadows are not enough; or the light is too strong or too weak (it is `kCeilingFactor`).
4. **Shininess and colour.** Page 4. Pieces without their own specular data (many catalogue models) take Java 3D's white
   default and now shine, as SunFlow draws them. The fix wave gave them their colour back in two steps: R21, under the
   shine they had kept only about half of it off the highlight (a red panel 0.54 of its matte red), now 1.01 to 1.04 of
   the matte colour; R22, a light colour then passed 1 in some channel and lost its tint as the renderer clipped each
   channel (a beige turned neutral grey, Example7's brass fireplace insert a pale lemon, Tiny Flat's light bed paler),
   now all three channels are scaled together, so every piece keeps its hue (within 0.003 of matte's, 0.008 for a
   texture), a light one a little dimmer than matte off the highlight (a beige at 0.66 of its matte brightness). Page 4
   shows Alps Hotel's red shutters (saturated), Example7's brass insert and Tiny Flat's light bed (light shiny colours)
   beside the sofas and the mattress. Verdict on the shine: good as it is; or still too matte; or too shiny anywhere.
   On the colour: right; or washed out (a light piece too dim or too grey); or too strong.
5. **The day clamp 90000 and daylight.** Page 5. Daylight is no longer cut (Example7 lost 18.4 % of its light at
   24158.1, Plan 2's clamp). Task 6 chose 80000; once the shiny pieces kept their colour they lit Example7's room more and
   80000 took 2.15 % of its light, so by your rule for this round the clamp is now **90000**: Example7 loses **1.90 % and
   1.91 %** (two runs), the other day homes at most 0.70 %. The price: isolated bright pixels by day (Modern Flat 5, its
   ceiling-off pair 6 in the final run, one over the proposed bar of 5; Plan 2: 0) and more grain by day than before.
   Verdict: keep 90000; or a harder clamp (it costs light: 80000 takes 2.15 %, 50000 took 4 % of Example7's and 3.5 % of
   Alps Hotel's); or no-go.
6. **`rent-A9`'s night image** is brighter on screen than before (0.1257 against 0.1230) and clean (grain 0, no
   speckles); SunFlow's (0.6744) is far brighter, as in Plan 2. Pass or not.
7. **Disk.** `%LOCALAPPDATA%\Sunroom\compare\` takes about 42 GB (92 entries; a comparison or clean-check run is 0.7 to 2.1
   GB): Plan 2's deletable folders (its checklist, “Folders Suhayb may delete”) are all still there. This work kept ten
   folders (11.7 GB) that contract §13 and this log cite: `20261121-021058` (the final run) and `20261121-013738` (the
   same packages at Plan 2's values), `clean-dayclamp-20261121-014823`, `clean-dayclamp2-20261121-015914` and
   `clean-dayclamp80k-20261121-020250` (the day-clamp sweeps), `clean-nightx2final-20261120-212213` and
   `clean-baseline64-20261120-213122` (night samples after and before), the calibration runs
   `20261120-233511-calibration` and `20261120-233946-calibration`, and the pages `look-fixes-20261121-024141` (28 MB);
   the fix wave kept six more (6.6 GB): `20261121-043024` (its final run), `20261121-041404` (the fixes at Task 6's tone
   values, where the tone search began), `clean-fwdayclamp-20261121-043430` and `clean-fwe7clamp-20261121-043819` (the
   day clamp's light loss), `stop4k-20261121-041917` (4096 × 3072) and the pages `look-fixes-20261121-044006`; its
   second round four more (4.5 GB): `20261121-122319` (the final run), `clean-r2dayclamp-20261121-121003` and
   `clean-r2clamp90k-20261121-121547` (the clamp) and the pages `look-fixes-20261121-122756`. Once you have
   judged, Claude lists the ones you may delete (you delete them); keep `sunflow\` (the references: the new one took
   3772 s), `calib\`, and the folders Plan 2's list says to keep.

### Suhayb's checklist (look fixes)

Type the commands on **Windows**, not in WSL. Each one is given for **CMD** (Command Prompt: Start → type `cmd` →
Enter) and for **PowerShell** (Start → type `powershell` → Enter); use either. The renderer is already installed and
current: Claude reinstalled this branch's renderer, 0.3.0, with the final values after the fix wave on 21 Nov 2026
(`render-core/tools/install_windows.sh`), so only the plugin needs installing (step 2). Nothing in this checklist needs a
render: the pages show the images. Read “For Suhayb's judgement” above first: each page's question is one of its items.

1. **Close Sweet Home 3D completely.** Close every SH3D window (**File → Exit**, or each window's close button; answer
   for each open home as you wish). Then open Task Manager (**Ctrl+Shift+Esc**), click **Details**, and sort by
   **Name**: no `SweetHome3D.exe` may be left. If one is, select it and click **End task**. (SH3D runs as one process:
   a new start hands over to a running one, and the running one keeps the old plugin loaded and its file open.)
   Pass: the **Details** list has no `SweetHome3D.exe`. No-go: one is still listed a few seconds after **End task**
   (do not go on to step 2: the plugin file is held open; tell Claude).
2. **Install the plugin 0.3.0 and delete 0.2.0.** Two versions in the plugins folder would both load, so the old file
   must go first.

   CMD (three lines; the first may say “Could Not Find”: then the file is already gone):

   ```
   del "%APPDATA%\eTeks\Sweet Home 3D\plugins\Sunroom-0.2.0.sh3p"
   copy /Y "\\wsl.localhost\Arch\home\suhayb\repos\sh3d\.claude\worktrees\phase2-look-fixes\plugin\build\libs\Sunroom-0.3.0.sh3p" "%APPDATA%\eTeks\Sweet Home 3D\plugins\"
   dir "%APPDATA%\eTeks\Sweet Home 3D\plugins"
   ```

   PowerShell:

   ```
   Remove-Item -ErrorAction SilentlyContinue "$env:APPDATA\eTeks\Sweet Home 3D\plugins\Sunroom-0.2.0.sh3p"
   Copy-Item -Force "\\wsl.localhost\Arch\home\suhayb\repos\sh3d\.claude\worktrees\phase2-look-fixes\plugin\build\libs\Sunroom-0.3.0.sh3p" "$env:APPDATA\eTeks\Sweet Home 3D\plugins\"
   Get-ChildItem "$env:APPDATA\eTeks\Sweet Home 3D\plugins"
   ```

   Pass: the listing shows `Sunroom-0.3.0.sh3p` (226,977 bytes) and no other `Sunroom-*.sh3p`. No-go: the copy fails,
   or a second `Sunroom-*.sh3p` is still listed (delete it the same way and list again). The file is the build of the
   branch `phase2-look-fixes` after the fix wave's last code change (21 Nov 2026), not of `main`.
3. **Start SH3D and look at GPU Photo.** Start Sweet Home 3D (Start menu → **Sweet Home 3D**), **File → Open…** →
   `C:\Users\Suhayb\OneDrive\Home\rent-A9.sh3d`, then **Tools → GPU Photo…**. Pass: the dialog opens and its device line
   names the GPU (`NVIDIA GeForce RTX 3070 Ti · 8 GB · driver 621.01 · LuxCore 2.10.1 · OptiX`), with **Render** ready.
   No-go: “This renderer is version …; GPU Photo needs 0.3.0 or later” (the installed renderer is older than the plugin:
   tell Claude), or the menu item is missing (an old plugin loaded: back to step 1). Optional (skip it if you do not want
   to wait): a render of `rent-A9` as the automated run did it. In the dialog untick **keep 3D view proportions**, type
   **1920** and **1440** in the two **Size** boxes, click **Standard** on the **Quality** row (the dialog opens at
   **Draft**), then click **Render**. Expect about **1.5 minutes** the first time: “Done in 1:27” to “Done in 1:39” in
   Claude's automated runs of this size on this PC (about 15 s loading the home, 67 s rendering at night with twice the
   samples, 4 s denoising, the rest exporting and starting), and “Done in 1:13” for a second render of the unchanged
   home. (The comparison images of page 1 are 1024 × 768, which renders in about 20 s once the home is loaded; use that
   size if you prefer, the look is the same.) The finished image should be a clean `rent-A9` without white dots. Then
   **Close**, and close `rent-A9` (**File → Close**; if SH3D asks to save, answer **Do not save**). (GPU Photo keeps the
   five newest job folders in `%LOCALAPPDATA%\Sunroom\jobs` and deletes older ones: a render makes a new one.)
4. **Open the five pages.** Each page has one question at the top, with the open point. Open the index in your browser
   (or press **Win+R**, paste `%LOCALAPPDATA%\Sunroom\compare\look-fixes-20261121-122756\index.html` and press
   **Enter**):

   CMD:

   ```
   start "" "%LOCALAPPDATA%\Sunroom\compare\look-fixes-20261121-122756\index.html"
   ```

   PowerShell:

   ```
   Start-Process "$env:LOCALAPPDATA\Sunroom\compare\look-fixes-20261121-122756\index.html"
   ```

   Every page shows the images in this order: **Plan 2** (the final image you judged on 20 Nov) | **now** (this work's
   final image) | **SunFlow**; then 2 × crops of the regions to look at, in the same order, with the rectangle stated.
   Click an image to see it at full size. For each page write down **pass** or **no-go**, with a word on why, and the
   verdict named in “For Suhayb's judgement”.

   a. **Night grain** (`Win+R`: `%LOCALAPPDATA%\Sunroom\compare\look-fixes-20261121-122756\1-night-grain.html`). Look
      at the walls and ceilings of `example7-night`, `modern-flat-night`, `rent-A9` and `modern-flat-night-ceiling-off`
      (crops A and B). Pass: no white dots on `modern-flat-night` and `rent-A9` (your no-go and your pass of 20 Nov), and
      on `example7-night` few enough that you would accept them for the time they cost. No-go: you still see white dots
      on `modern-flat-night` or `rent-A9`, or `example7-night`'s dots stop you using GPU Photo. Judge by eye, not by the
      figure: its day reference rose with the day clamp (item 1). Verdict (item 1): accept, or cleaner still, or no-go.
   b. **Sky through windows** (`Win+R`: `%LOCALAPPDATA%\Sunroom\compare\look-fixes-20261121-122756\2-sky.html`). Look at
      the window crops of Tiny Flat and Example7: Plan 2 | now (hue only) | the physical variant | SunFlow. Pass: the sky
      through the glass is the picture's blue (not white or yellow as in Plan 2) in the variant you choose, and the panes
      are clean (no grain inside the glass). No-go: still white or yellow, or grainy, or neither variant looks right.
      The yellow below Tiny Flat's sky (the ground outside) does not count for this pass. Verdicts (item 2): A (hue only,
      as shipped), B (physical) or C (neither, with a word on why); and the ground: fallback B, or leave it.
   c. **Ceiling light shadows** (`Win+R`: `%LOCALAPPDATA%\Sunroom\compare\look-fixes-20261121-122756\3-ceiling-light.html`). Look at the chairs and table of
      `modern-flat-night` against `modern-flat-night-ceiling-off`, now and SunFlow, and at `rent-A9`'s coffee table. Pass:
      shadows under the furniture, softer than SunFlow's is fine, and the on/off pair differs (the light on the walls and
      the ceiling, the shadows). No-go: no shadows, or the pair looks the same, or the light looks too strong or too weak.
      Verdict (item 3): right as it is, or not enough shadows, or too strong or too weak.
   d. **Shininess and colour** (`Win+R`: `%LOCALAPPDATA%\Sunroom\compare\look-fixes-20261121-122756\4-shininess.html`).
      Look at Example7's armchair, sofa and brass fireplace insert (crop C), Tiny Flat's mattress, light bed and pillows
      (crop B), and Alps Hotel's red shutters. Pass: the leather and the mattress show a sheen, as SunFlow's do (less is
      fine, matte is not), nothing looks like plastic, and the pieces keep their colour: the red about as saturated as
      SunFlow's, the brass and the light bed with their own tint, not white or grey. No-go: still matte, a piece too shiny,
      or colours washed out, too dim or too strong. Verdicts (item 4): shine good, too matte or too shiny; colour right,
      washed out or too strong.
   e. **Day clamp and daylight** (`Win+R`: `%LOCALAPPDATA%\Sunroom\compare\look-fixes-20261121-122756\5-daylight.html`). Look at Example7 by day (the sunlit rug and the
      fireplace wall) and at Modern Flat's lamp shade (crop C, where its isolated bright pixels are). Pass: Example7 is
      bright and natural, the sun patches not cut, and the few bright pixels on Modern Flat (all five are inside crop C,
      ringed on its second row) do not bother you. No-go: the bright dots on Modern Flat are too visible, or by day the
      image looks flat or dim. Verdict (item 5): keep 90000, or a harder clamp (fewer dots, darker daylight), or no-go.
5. **Go / no-go.** Tell Claude, in one message:
   - the five verdicts of step 4 (pass or no-go, with your notes), the item 2 choice (A, B or C) and its ground answer,
     and the item 4 shine and colour verdicts;
   - step 3: pass or no-go, with any message text you saw;
   - item 6 (`rent-A9`'s night image: pass or not) and item 7 (whether Claude may tell you which folders to delete: you
     delete them);
   - **go** or **no-go** for merging `phase2-look-fixes` into `main`.

   Claude records them here and in `docs/decisions.md`. A go lets the branch be merged (with your OK) and Plan 3 (camera
   and gate) start.

### Suhayb's checklist (look fixes): results (21 Nov 2026)

**Go: `phase2-look-fixes` merges into `main` locally.** The verdicts were collected in the chat on 21 Nov as
multiple-choice questions (after the fix wave's second round); step 3 was run by Claude. The colour, sun, tone and gloss
items he leaves to Plan 3, decided there per item with A/B renders (below).

| Step or item | Verdict | Suhayb's words and notes |
| --- | --- | --- |
| Step 3: GPU Photo opens, device line, renders `rent-A9`, home unchanged | pass (automated by Claude) | `Plan2ChecklistWinTest` passed on the final head `2a6385b` with the branch's renderer 0.3.0 installed. Installing `Sunroom-0.3.0.sh3p` stays his step after the merge |
| 1 Night grain | accept now, grain to Phase 3 | “Accept now; grain to Phase 3”. He first asked whether later phases plan grain work: none is planned; Phase 3's presets work is the natural home |
| 2 Sky through windows | A (hue only, as shipped) | The ground outside Tiny Flat: leave it (the hue-keeping tone curve for it is not wanted now) |
| 3 Ceiling light | right as it is | |
| 4 Shine | too shiny somewhere | “Too shiny somewhere” (confirmed when asked again; no piece named). After the diagnosis's candidates (his own crops would not open: a path pasted into CMD): “Leave it for Plan 3's A/B” |
| 4 Colour | not right | “dimmer than sunflow. grey colors are now brownish” (see the diagnosis below) |
| 5 Daylight | day clamp 90000 stays | “sunflow renders items behind glass layer image 25. but gpu looks dimmed. I am not sure if our modifactions to luxcore broke the gpu renderer”, with two crops of Modern Flat's glass-fronted kitchen cabinet. Claude checked: Plan 2's image is identical, so not this branch; the diagnosis found the cause (linearised colours, below). No harder clamp asked |
| 6 `rent-A9`'s night image | pass | |
| 7 Folders to delete | not asked | Claude lists them on request |

**The cabinet and the colours: the diagnosis** (the report is `docs/audit/2026-11-21-look-diagnosis.md`; “Diagnosis” in
the Look fixes section above). He chose “Diagnose now, then decide” before merging, and after it: colours (raw or
linear SH3D colours) “Decide on A/B renders”, and the schedule “Fold into Plan 3”. His question, whether our exporter or
the “exactly like SunFlow” decision limited what LuxCore can do, Claude answered:

- The exporter caps nothing: it carries the full geometry, textures, glossy, glass and mirror materials, emitters, the
  physical sun and sky, bounced light and OIDN.
- The differences are target choices. LuxCore's warm physical sun and its colour bleeding are more physical than
  SunFlow's whitened sun and white ambient light.
- Our own choices narrow LuxCore towards SunFlow's look in places and away from it in others: the linear colours, the
  tone curve, the firefly clamps, and the SunFlow-tied ceiling light, shine formulas and brightness bands.
- So Plan 3 decides per item, physical or SunFlow-like, with A/B renders of every golden home.

**Left for Plan 3** (`docs/superpowers/plans/2026-11-20-phase2-look-fixes-backlog.md`, “For Plan 3”): the raw or linear
colours A/B (it changes `CLAUDE.md` hard rule 5 and the 16 Nov decision if raw wins), a neutral sun that keeps its
brightness, a hue-keeping tone curve (also Tiny Flat's ground, which he chose to leave for now), the grazing-angle gloss
and his “too shiny somewhere”, and the per-item choice. **Left for Phase 3's presets:** the night grain
(`example7-night`, measure High).

## Plan 3: the eye as the look reference

Dates: 22–23 Nov 2026. Design: `docs/superpowers/specs/2026-11-22-phase2-plan3-eye-look-design.md` (approved by Suhayb on 22 Nov);
plan: `docs/superpowers/plans/2026-11-22-phase2-plan3-eye-look.md`. Code: branch `phase2-plan3-eye-look` (a worktree, from
`main` at `790415e`; it merges into `main` only with Suhayb's OK). Machine: Suhayb's Windows PC (RTX 3070 Ti 8 GB), driven
from WSL2; renderer **0.4.0** with LuxCore 2.10.1 and OptiX, installed in `%LOCALAPPDATA%\Sunroom\renderer` from this
branch; the plugin stays **0.3.0** and `MIN_RENDERER` stays “0.3.0”. Executed inline in one session (the coordinator,
with `superpowers:executing-plans`), not task by task through subagents as the plan's header says (the rulebook, Task 15,
was written by a fresh opus subagent while the Windows runs went on; this documents task by a sonnet one); the whole-branch
review is a fresh opus subagent. Deferred findings: `docs/superpowers/plans/2026-11-22-phase2-plan3-backlog.md`. The
execution ledger (`.superpowers/sdd/2026-11-22-phase2-plan3-eye-look/progress.md`) is git-ignored; its rulings are listed
below. Every folder named lies under `%LOCALAPPDATA%\Sunroom\compare\` (never in `jobs\`); the images are not in git.
The as-built text is in `docs/scene-contract.md` §13 and §7, `docs/protocol-v1.md` and `docs/decisions.md` (the 22 and 23
Nov rows); this section gives the numbers, the folders and the rulings.

**The reference change (22 Nov).** Judging the Plan 3 A/B pages, Suhayb said: “I don't think we are implementing this the
right way if we keep sunflow as a reference”, then: “the reference is human eye. sunflow and yafaray for comparison. use
state of the art rendering judgment rules in the industry and educate me on it to judge”. Every gate since the 5 Nov
decision had been a side by side with SunFlow, so SunFlow had become the target by default. Plan 3 changes what the look
is judged against (`docs/look-rules.md`, 46 rules) and the tone stage that decides it most. His answers D1 to D6 and what
became of his A/B picks (page 1 Linear, page 2 half-neutral sun, page 3 hue-keeping curve, page 4 shine, page 5
combined) are in `docs/decisions.md` (22 Nov): linear colours stay, the sun tint and the hue-keeping curve are replaced
by white balance from the scene's light and by a standard curve, shine is judged by the rules (MT3 to MT6 passed).

**What the plan built** (22 commits on top of `790415e`, each with its AC id, then the documents)

| Commits | What |
| --- | --- |
| `0f77cc7` | Task 1: pins that LuxCore's direct-diffuse over albedo is the light's colour (`test_light_layers.py`) (AC-31-3) |
| `3fee68b` | Task 2: `colorimetry.py`: CAT16, CIELAB, Oklab, CIEDE2000, colour temperature (AC-31-3, AC-41-3) |
| `402635a` | Task 3: AgX, PBR Neutral and a deterministic dither in `tone.py` (AC-31-4) |
| `32f1b7f` | Task 4: `white_point.py`: the white point W and the incident meter in grey-card units (AC-31-3, AC-31-1) |
| `1d6318b` | Task 5: `display()`: white balance, incident exposure, curve, put-back, one dither; `final.npz` records the job's look (AC-31-3, AC-31-4, AC-31-1, AC-12-3) |
| `dd99a2b` | Task 6: `ALBEDO`, `DIRECT_DIFFUSE` and `EMISSION` read on every job; each preview and the final are metered; `done.exposure` gains `whitePoint` and `meter` (AC-31-3, AC-31-1) |
| `3b67edf`, `875c34f`, `5d5e176` | Task 7: `--measure` and `measure.npz`, sRGB-tagged PNGs, renderer **0.4.0**; the clipped-white dither rule (AC-31-4, UC-41) |
| `5b3a6a6` | Task 8: `compare.py --summary` marks every check against config; EX1, TM5, TM6, CW1, the white point (AC-41-3, AC-31-1) |
| `2921859` | Task 9: a YafaRay reference beside SunFlow's, never failing a case; `-Xmx6144m` (UC-41, AC-41-2) |
| `a8cc1f2` | Task 10: `example7-low-sun` (15°) and `example7-dusk` as comparison cases (UC-41, AC-31-3) |
| `048a392`, `6a61bcc`, `5f7c32e`, `ecc4726` | Tasks 11, 12, 16, 17: `look_pages.py` (tone columns, crops, the curve round, rule pages, the teaching page), `look_crops.json`, the whole-frame views (AC-41-1, AC-41-2) |
| `9cdbcc8` | Task 15: `docs/look-rules.md`, 46 rules (UC-41, AC-41-1) |
| `75d8580` | Task 13: the crash test waits up to TH-06 for a killed renderer (AC-09-1) |
| `c0ae12c`, `e90061a` | Tasks 14 and 16: the tone values (AgX first, then Neutral), the bars (AC-31-1, AC-31-4) |
| `c899af5`, `19aa327` | Tasks 17 and 18: the backlog; CW1 moved to it (UC-41, AC-31-3) |
| the documents group | Task 19: `CLAUDE.md`, `docs/decisions.md`, `docs/requirements/review.md` §8, the contract and protocol, this log, the backlogs (UC-31, UC-41, AC-31-1, AC-31-3, AC-31-4) |

### The film outputs on the GPU (Task 1, 22 Nov)

Run `plan3-film-20261122-225147` (`film_check.py`, `report.json`; one-off, not in git), the installed renderer (0.3.0, from `main`), Standard,
the packages `example7`, `example7-night` and `tiny-flat-35m2` of the run `20261121-215525`. Decision (a): `ALBEDO`,
`DIRECT_DIFFUSE` and `EMISSION` are all read on PATHOCL in 47 previews and 3 finals with no LuxCore error, all finite; 0.009 to
0.016 s more per preview (TH-04/4 is 0.25 s); VRAM +12 to +36 MB; mean Y(S) ≤ mean Y(RGB). So the light-group fallback was
not needed. Example7's sun patch has S/A r/g 1.334; inside the window box the lit pixels read green (r/g 0.61), because
S/A does not divide out the outdoor colour through archglass, but W moves only from r/g 1.330 to 1.311. Glass: all 105
transmissive materials are `archglass`, none `glass` (`docs/decisions.md`). A note for the documents: Example7's lamps
export warm package colours (for example 0.57, 0.36, 0.10), so its night W is warm, 1.18, 0.98, 0.65: “lamps export as
white” is not true of every home. Ruling: “Example7's sunlit floor” is measured as the pixels above the 98th percentile of
Y(S) outside the window box (the plan names no region and its 8 × median rule found no pixel); informational only.

### The curves (Tasks 3 and 5)

AgX is the analytic recipe (not Blender's LUT; Blender is not on this PC, so the comparison with it was skipped).
**Hue drift** (Oklab, steps with chroma of at least 0.02, −3 to +5 stops from 0.18): R 9.76°, G 1.78°, B 13.70°, C 1.42°,
M 2.14°, Y 1.68° and an orange **35.08°**, so `checks.hueDriftMax_deg` is 40. Risk noted at the time (CW8, TM4): the orange's
hue walks 54° (−3 stops) to 67° (0), 77° (+2) and 89° (+5), deep orange to tan, a real lean toward yellow that bricks and
wood would show; R ≥ G ≥ B holds. PBR Neutral has no such shift by design; the same sweep through it, run while writing
this log: R 11.6°, G 2.15°, B 21.9°, C 1.29°, M 2.37°, Y 1.69°, orange 14.69°. **TM5 ramp** of AgX at −8, −6, −4, −2, 0, +2, +4
and +6 stops: 3.08, 8.64, 27.29, 67.75, 126.65, 188.03, 231.75, 251.05; 16.3 reads 254.59. Exposing Neutral to AgX's
mid-grey (for the curve round) takes **+0.48 EV** (the spec said about 0.6). **CW7 colour chart** (24 patches through
`display`, CIEDE2000 mean and largest): AgX 5.04 and 10.58, Neutral 4.56 and 9.82; reported, no mark. The dither raised no
noise test beyond re-baselining (Task 14, below).

### The comparison run (Task 13, 23 Nov)

Run **`20261123-005036`**: eleven cases (the nine of the look fixes, `example7-low-sun`, `example7-dusk`), each with
`gpu\measure.npz`, SunFlow's and YafaRay's images; the GPU renders took 6 to 21 s each. Steps and figures:

- The renderer installed from the branch (0.4.0, OptiX, the RTX 3070 Ti); `win_e2e.py` exit 0, `done.exposure` carries
  `whitePoint` and `meter` “incident”.
- `m3_check.py`: first frame 9.69 s, largest frame gap **0.768 s** (TH-04: 1 s), stop → finished **0.742 s** (TH-05: 2 s), VRAM
  return delta **3 MB**, the out-of-memory test ran; one failure, `RendererClientWinTest.AC_09_1` (“killed renderer is gone”):
  Windows keeps a process ended by `taskkill /F` listed for about 0.4 s while it tears down; the test looked at 0.14 s. The
  product's crash detection (0.12 to 0.16 s) and restart were never at fault. The test now waits up to TH-06 and the re-run
  passed 7 of 7 (gone at 0.19 s). `m3_check.py` is not re-run here; Task 20 runs it in full.
- `ComparisonWinTest` exit 0 (12 tests): SunFlow rendered `example7-low-sun` in 308.7 s and `example7-dusk` in 280.3 s (the
  other nine cached); **YafaRay rendered all eleven cases in 45 to 218 s each with `-Xmx6144m`**, no `yafarayNote`.
- The white point per case, with its colour temperature: `docs/scene-contract.md` §13. It ranges from 4,113 K (Alps Hotel)
  to 6,789 K (Example7 at dusk).
- **The first summary** (`summary-first.json`, before the values were set; exit 1): reference light (median incident reading of
  the four day homes) **159.711**; band (b) failed on `modern-flat-night` (0.779); TM5 over 25 on Alps Hotel (43.7),
  Modern Flat (26.8), its ceiling-off pair (26.2) and `rent-A9` (26.4); `cw1` failed on Alps Hotel (2.15), the ceiling-off
  pair (5.26), dusk (0.81), the low sun (0.94) and Tiny Flat (0.71) and passed on Example7 (0.10); white walls 138 to 210
  (the evidence's TM6 says 215 to 240).

### The tone values (Task 14, 23 Nov; AgX)

`referenceLuminance` is the median of the four day homes' incident readings: Example7 276.421, Modern Flat 16.286, Tiny Flat
43.001, Alps Hotel 1877.810, so **159.711**; `key` 0.18. **No `adaptation` meets band (b) for all three night pairs** under the
incident meter and AgX (a grid of 0.05, then 0.001 over 0.745 to 0.775; band (c), at most 1 % clipped in the window boxes,
holds everywhere at 0): Example7's night needs 0.767 or more, Modern Flat's 0.758 or less. The stop table
(`.superpowers/sdd/.../task-14-stop-table.md`) shows the three ratios at each 0.05 step; for example at 0.75 they are
0.319, 0.690 and 0.462, at 0.80 0.418, 0.755 and 0.559. The best compromise is **0.763** (Example7 night 34.3 %, Modern Flat
night 70.7 %, its ceiling-off pair 48.7 %); `key` cancels in the ratios, so moving it would not help. Per the plan's stop,
Suhayb was asked and chose “0.763, record misses”. Bars from the day cases: `dayCardStopsMax` 1.0 (largest EX1 0.843 stops,
Alps Hotel), `whiteWallMin`/`Max` 165/220 (day walls 169.5 to 216.1); `neutralChromaSlack` 0.10 and `flatWhiteMax` 0.001 kept.
**Dither re-baseline** (off, then on; AgX): pane noise unchanged (Example7 0.194, Tiny Flat 0.071: panes are pictures),
grain within 2 %, grid peak at most 0.0015 (bar 0.0074), `nightGrainOverDay` 0.728 to **0.715** (bar 1.0). Summary
`summary-task14.json` failed on: band (b) twice (accepted), TM5 on Alps Hotel (49.3), and `cw1` on Alps Hotel (2.14), dusk
(0.81), the low sun (0.94), the ceiling-off pair (5.26) and Tiny Flat (0.71). The CW1 diagnosis: the measure's assumption
fails, not the balance. In Alps Hotel the region's light equals W (Δuv 0.0001) but its D = 0 chroma is 2.5, because slightly
bluish albedos cancel the warm light, so a correct balance reveals blue (ratio above 1); the ceiling-off pair's D = 0 chroma
is 1.05 (at the 1.0 guard, so the ratio means nothing) and its region's light differs from W (Δuv 0.010); Tiny Flat's region
is 1,270 pixels of odd light (0.86, 1.14, 0.07); at the low sun and dusk W is neutral, so there is nothing to balance and the
region keeps its own sky tint. Only Example7, the clean case, passes (0.103).

### The curve round (Task 16, 23 Nov)

Seven crops of CW7, CW8, TM3 and EX2 (spec §5.7), the two curves unlabelled in a random order per crop (seed 1122), PBR
Neutral exposed to AgX's mid-grey for this round only. Suhayb first confirmed the viewing conditions (“Ready”: Night light
off, HDR off, sRGB mode, Edge or Chrome). Answers (`curve-round-answers.json`; the key is `curve-round-key.json`):

| # | Crop (case) | Left | Right | His answer | Picked |
| --- | --- | --- | --- | --- | --- |
| 1 | `e7-bricks` (Example7) | Neutral | AgX | Left | Neutral |
| 2 | `e7-sofa` (Example7) | Neutral | AgX | Left | Neutral |
| 3 | `mf-table` (Modern Flat) | AgX | Neutral | Right | Neutral |
| 4 | `tf-bed` (Tiny Flat) | AgX | Neutral | Can't tell | none |
| 5 | `tf-ground` (Tiny Flat) | AgX | Neutral | Can't tell | none |
| 6 | `e7-window` (Example7) | Neutral | AgX | Left | Neutral |
| 7 | `a9-walls` (`rent-A9`) | Neutral | AgX | Left | Neutral |

**Neutral 5, AgX 0, can't tell 2: PBR Neutral ships** (`tone.PRODUCT_CURVE = "neutral"`; 18 % grey reads 105). He was told
which side was which afterwards. Under Neutral: `referenceLuminance` stays 159.71 (the meter does not depend on the curve);
the grid again has no `adaptation` meeting band (b) (Example7's night needs 0.821 or more, Modern Flat's 0.808 or less);
the best compromise is **0.816** (Example7 night **33.7 %**, Modern Flat night **71.3 %**, its ceiling-off pair 43.7 %;
band (c) at most 0.12 %); the stop rule asked Suhayb again, since the 0.763 acceptance was for AgX's 0.7-point misses, and
he chose “0.816, record misses”. Bars re-proposed: `dayCardStopsMax` 0.75 (largest EX1 0.654, Alps Hotel), `whiteWallMin`/`Max`
180/225 (day walls 182.2 to 222.3). `summary-neutral.json` failed on: band (b) twice (accepted), TM5 on Example7 (1.3) and
Example7's night (0.9), under the floor of 2 (Neutral's toe crushes the darkest 1 %; Alps Hotel passes at 15), and `cw1` on
six day cases (Alps Hotel 2.14, dusk 0.85, the low sun 0.97, Modern Flat 1.73, its ceiling-off pair 5.17, Tiny Flat 0.73).
**Noise under Neutral:** `nightGrainOverDay` **1.92** (bar 1.0; 0.72 under AgX; the dither adds 1 %): Example7's night grain
0.0011 to 0.0037, because Neutral's contrast pushes more night dots over the grain threshold; pane noise unchanged; grid
peak at most 0.0029. `pbr_neutral` was rewritten in float32 (the compression on bright pixels only) after the cost test
failed at 0.387 s (bar 0.25): 0.188 s.

### The verdict round (Task 17, 23 Nov)

Suhayb answered pass, fail or can't tell for each of the **44 EYE rules** (46 less TM2 and TM7, which are automatic only), up
to four per call, each with the page's full Windows path (`...\look\1-colour.html#CW1` and the like). CW1, CW2, CW4 and CW7
first came back “can't tell” (the crops showed no lamp pool or no whole frame), so six whole-frame views were added, the pages
rebuilt and the four asked once more. Result: **41 pass, 3 fail** (`verdicts.json` in the run folder, with each rule's crops
and the automatic failures' reasons).

| Group | Rules | Verdict |
| --- | --- | --- |
| TONE and TONE-shared | CW2, CW4 (tone part), CW7, CW8, TM1, TM3, TM4, TM5, TM6, EX1, EX2, MT7, IQ7 | Pass (TM5 despite the automatic TM5: deep blacks with detail, the accepted reason) |
| TONE and MATERIAL | **CW1** | **Fail**, tone part: the white walls look bluish at dusk and at the low sun |
| MATERIAL and SCENE | CW3, CW5, CW6, EX3, EX4, EX5, MT1, MT2, MT3, MT4, MT5, MT6, MT8, MT9, MT10, MT11, LT1, LT2, LT3, LT4, LT5, LT6, LT7, IQ4, IQ5, IQ6 | Pass (MT10: as answered; the lamp finding below stands) |
| SAMPLING | IQ1, IQ8 | Pass (IQ1 with the measured night grain over day, 1.92 against 1.0, stated in the question) |
| SAMPLING | **IQ2** fireflies, **IQ3** denoiser blotches | **Fail**: seen most on the glossy black dining tables, in the night images and in fabrics; to the backlog |

Findings: the lamps are not drawn lit (the exporter writes each light source as an invisible point light, so the bulb and
shade never glow, where SunFlow shows them lit): MT10 (lamp translation), reported with CW4, to the backlog. The automatic
failures: band (b) twice (accepted by Suhayb), TM5 twice (accepted by the TM5 eye verdict), `cw1` six times (the measure's
assumption; same backlog item as the CW1 fail).

### The fix round (Task 18, 23 Nov): none applied

A TONE rule failed (CW1), so the one fix round of spec §8 opened. Diagnosis (the wall box x 380 to 560, y 10 to 150 of
Example7's low sun, dusk and day): the walls get no direct light at the low sun or at dusk (0 %) and 37 % by day; they are
lit by skylight bounced round the room at **8,100 to 9,900 K**, while W, measured from direct light only (on purpose, so a
coloured room's bounce cannot tint the image), reads **4,600 to 6,800 K**. The changes spec §8 allows were tried offline: the
weight's exponent 0, 0.25, 0.5 and 1, and the grey-card preference at R 1.1 to 1.15, all left the walls at b* −4 to −21.
Measuring W from the total light on near-neutral surfaces would move them to b* −4 (low sun), −7 (dusk) and −5 (day) from
−10, −13 and −7, but reverses §5.2's design rule and is outside the allowed list. The question to Suhayb replaced the plan's
re-ask (re-asking the same images would repeat the fail): the one helping change, or the backlog. **He chose “Backlog CW1”**
(spec §8 item 2: a TONE fail moves to the backlog with his OK). Nothing in `config/tunables.json` or the code changed.

### Rulings made during execution

One line each, from the ledger. “T” is the task.

- Setup: the plan ran inline with `superpowers:executing-plans` (Suhayb invoked it), so the per-task model lines are
  superseded; the whole-branch review stays a fresh opus subagent.
- Setup and T15: the rulebook was written by a fresh opus subagent as a file-only job alongside Task 13's Windows runs (after
  Task 12, so the 46-rule parse ran for real); the coordinator verified the parse and read it. Edits before commit: LT5 lost an
  unverified “Tiny Flat's green is bleeding” example (it could steer a CW1 or CW5 verdict); MT9's see-through wording was
  corrected to `materials.py` (alpha cut-out, not glass). TM1, TM2, MT7 and LT7 stay “no source key in the research”. 17
  research-scripted checks became EYE rules; the CW8 orange sweep was recomputed with this AgX.
- T2: `XYZ_TO_REC709` is the exact inverse of IEC 61966-2-1's matrix (not its 4-digit published inverse), and CIELAB's white
  is Rec. 709's D65 (0.9505, 1, 1.089): the identity test needs 1e-6 and linear white must be Lab-neutral.
- T4: the meter leaves out pixels whose radiance is NaN or infinite (the plan's formula is over the mask only); `ye = e @ REC709`
  is `colorimetry.REC709_Y`, the same luminance weights as `tone.luminance` (no behaviour change).
- T5: `dither_quantise` gives no noise to a pixel at 0 or below in every channel or at 255 or above in every channel (the plan's
  dither lifted true black to stray 1-codes and broke “a stopped job tones black”); the exposure oracle test changed on purpose
  (every tonemap is dithered); the highlights test's grey check is within 1 code (AgX's matrix rows do not sum to exactly 1:
  about 0.05 of a code off grey; TM2 allows 2); `tone.record` for `filmic` and `linear` says curve = the tonemap name,
  degree 0 and meter “reflected”.
- T6: `display()` adapts `radiance` and `sky_radiance` with the raw matrix and clips once after the take-out (the
  per-array clip broke M(R − S) for saturated skies: rims up to 50 levels off; the test went RED to GREEN); the “white
  balance off” note is not added when the film has no light at all (its own note says so; existing night-room tests pin the
  list); `white_point.py` reworked for speed (0.205 to 0.047 s per preview); the day fixture's W is warm (r/g above 1), the
  night fixture's white lamp measures white (Δuv at most 0.005), and the last preview and the final agree within 0.003.
- T7: a job stopped before it rendered writes no `measure.npz` even with `--measure`; the completion runs deselect
  `test_scene_loader.py::test_AC_12_3_the_sky_layer_marks_open_and_glazed_sky_only[gpu]` (it failed both full runs, wall marker
  0.00056 against 0, but uses its own film settings; main's checkout fails it 1 run in 8 alone; the plan expected the GPU test
  skipped, here WSL has a CUDA GPU): a real sky-marker regression on the GPU would be hidden, the CPU variant still runs.
- T8: the dither's clipped-white rule counts codes at 255 − 0.001 or above (float32 sRGB of 1.0 × 255 is 254.99998; the window
  clip band counted dithered 254s as unclipped), its own commit, RED to GREEN; EX1 uses the summary's own re-toned automatic EV,
  not `tone_record.autoEV`; CW1 is null when the D = 0 chroma is under 1.0 and when the case has no W; a case without
  `measure.npz` gets TM6, white wall, CW1 and the sensitivity null and a note; the white-wall check applies to every case in the
  code's first form and, since T14, to day cases only (night walls are darker by design); EX1 and CW1 are day-only.
- T9: `-Xmx` stays 6144m unless T13 shows a case failing (T13 did not); the YafaRay Windows test writes into
  `sunroom.out/yafaray/`, not the reference cache (a cache entry needs its `.json`, which `ComparisonWinTest` owns).
- T11: `curve_pairs` balances the sides (half the crops AgX-left, shuffled by the seed) instead of a coin per crop, because a coin
  could give all-left and the test needs both orders; the MT1 fail teaching crop is Modern Flat's “Black Dining table” (SunFlow
  shows it pale grey) and the TM4 fail is Example7's bricks in the today column, picked from a montage of run `20261121-215525`.
- T12: `Rule` has a `source` field and Source is a required line; `build_pages` takes a `windows` keyword and reads YafaRay's reason
  from the run's `report.json`; the curve round's image files are `round-N-left/right.png`, and the rule pages keep their
  labelled “-neutral-” crops.
- T13: the crash test waits up to TH-06 for the killed renderer to leave the process list (own commit; the product was never at fault).
- T14: the white-wall mark applies to day cases only (RED to GREEN).
- T16: look_pages' colour-rule column becomes “other”, the curve that does not ship (AgX now), not a second copy of Neutral;
  `pbr_neutral` in float32 after the cost test failed; the highlights test requires the patch means below 255 rather than every
  pixel (Neutral's top step sits at 253.6 and the dither lifts single pixels a code).
- T17: CW1, CW2, CW4 and CW7 first answered “can't tell”: six whole-frame views at scale 1 were added (per-crop scale, RED to
  GREEN) and the questions asked once more; a free-text finding (the lamps not lit) was answered and recorded as a backlog
  item, never as an option not picked.
- T18: the fix round's question to Suhayb replaced the plan's “re-ask, then move to the backlog?”: no allowed fix existed, so
  asking again on the same images would repeat the fail.
- T19: this documents task was handed to a fresh sonnet subagent with the ledger as its source of figures, while the
  coordinator ran Task 20's checks.

**Flaky tests, not made by this plan** (all in `render-core/tests/test_scene_loader.py`, low-rate sampling noise): the GPU variant
of the sky-layer marks test (wall marker 0.00056 against 0: failed 1 in 6 on this branch and 1 in 8 on main), the sky-colour
image test (a sky picture 0.085 against 0.05 at a few pixels, once in a full run, 4 of 4 alone) and the sphere-not-seen test (a
ratio outside 1.0 ± 0.02, once, 4 of 4 alone). The task-by-task completion runs: 594 at the baseline, 613 (T5), 628 (T6), 632
(T7, one GPU test deselected) and 678 passed with 1 deselected (T14, `render-core/tests` and `plugin/tools/test_compare.py`).

### Where Plan 3 leaves the criteria

As of the final values (PBR Neutral, 0.816; run `20261123-005036`). **Final checks (Task 20, 23 Nov 2026)**, with the
renderer reinstalled at the final values (`PRODUCT_CURVE = "neutral"`, `adaptation` 0.816): `pytest` of `render-core/tests`,
`test_compare.py` and `test_look_pages.py` 695 passed (the known flaky `[gpu]` sky-marks test left out, see the
decisions log); `./gradlew build windowsTest validateTestPackages` BUILD SUCCESSFUL; `m3_check.py` exit 0 (first frame
8.16 s, largest frame gap 0.814 s against TH-04's 1 s, stop to finished 0.721 s, VRAM back within 0 MB); `m3_check.py
--golden` exit 0 (speckles 0, 9, 1, 0 and grain 1.2e-5, 0.0019, 1.3e-4, 0 for Example7, Modern Flat, Tiny Flat, Alps
Hotel); `GpuPhotoWinTest` 8 of 8 (the re-tone 0.253 and 0.286 s, `checks.retoneMax_s` 2 s); `win_e2e.py` exit 0, every
check. `compare.py --summary` of the run lists as failed only what is recorded as accepted: band (b)'s two misses
(Suhayb), `tm5` on Example7 and Example7 at night (his TM5 eye verdict: deep blacks with detail) and `cw1` on six day
cases (the measure's assumption; CW1 moved to the backlog with his OK).

| Criterion | Status | Evidence | Measured vs bar |
| --- | --- | --- | --- |
| [AC-31-1] automatic exposure (band (a) removed) | **Met** except two band (b) misses, **accepted by Suhayb** | `compare.py --summary`, `summary-neutral.json` | (b) **33.7 %**, **71.3 %**, 43.7 % (35–70 %); (c) 0.008 % and 0.12 % (1 %); EX1 largest 0.654 stops (0.75); white wall 182.2–222.3 (180–225) |
| TM5, TM6 ([TH-42], [TH-43]) | TM6 **met**; TM5 **missed** on Example7 (1.3) and its night (0.9), accepted by the TM5 eye verdict | `summary-neutral.json`, `verdicts.json` | TM5 15.0 (Alps Hotel), 3.1 to 7.7 in eight cases, 1.3 and 0.9 on the two misses (floor 2); TM6 0 in every case (0.001) |
| [AC-31-3] white balance ([TH-44], [TH-48], [TH-49]) | **Met** by the tests; the eye verdict **CW1 failed** (tone part), moved to the backlog with Suhayb's OK; `cw1` marks fail on six day cases | `test_white_point.py`, `test_tone.py`, `test_engine.py`, `verdicts.json` | last preview vs final Δuv 0.00006 (0.003); white-lamp night Δuv 0.00023 (fixture), 0.00082 and 0.00025 (Modern Flat, `rent-A9`) (0.005); CW1 ratios 0.13 (Example7) to 5.17 against 0.25 |
| [AC-31-4] curve, encode, dither ([TH-45]) | **Met**; PBR Neutral ships by Suhayb's curve round (5, 0, 2); TM4, CW8, TM3, IQ7 passed by eye | `test_tone.py`, the curve round | hue drift largest 35.08° through AgX (40°), 21.9° through Neutral; 18 % grey 105 |
| [UC-41] [AC-41-1] rulebook and teaching page | **Met** | `docs/look-rules.md`, `look-rules.html`, `test_look_pages.py` | 46 rules, 44 by eye |
| [AC-41-2] rule pages with SunFlow and YafaRay | **Met** | `look_pages.py`, the run's `look\` folder, `ComparisonWinTest` | eleven cases; YafaRay rendered all eleven in 45–218 s |
| [AC-41-3] automatic checks | **Met**; ten marks fail, all explained above | `compare.py --summary`, `test_compare.py` | band (b) ×2, TM5 ×2, `cw1` ×6 |
| [AC-20-3] night grain ([TH-37]) | **Missed**: 1.92 under Neutral (0.715 under AgX, 1.119 before Plan 3); IQ1 passed by eye with the figure shown | `compare.py --summary` | night over day 1.92 (1.0) |
| AC-12-3, [AC-12-4] pane noise ([TH-39]) | **Still met** | `compare.py --summary` | Example7 0.194, Tiny Flat 0.071 (1.0) |
| AC-07-1, TH-04, TH-05, AC-09-1 | **Met** after the crash test's wait | `m3_check.py`, `RendererClientWinTest` | largest gap 0.768 s (1 s); stop 0.742 s (2 s); VRAM delta 3 MB; killed renderer gone in 0.19 s (TH-06 2 s) |
| [AC-31-2] brightness without rendering | Unit-tested (re-tone within TH-35, a 0.3.0 file re-tones the same image twice); on Windows `GpuPhotoWinTest` re-tones in 0.253 and 0.286 s (TH-35 2 s) | `test_engine.py`, `GpuPhotoWinTest` | met |

[UC-41], [AC-31-3], [AC-31-4], [AC-41-1] to [AC-41-3] and [TH-40] to [TH-49] are proposals in `docs/requirements/review.md` §8
until Suhayb's workbook carries them.

### For Suhayb's judgement

**Left for the next plans** (`docs/superpowers/plans/2026-11-22-phase2-plan3-backlog.md`): CW1's tone part (the white point may
need to include bounced light on near-neutral surfaces, with a coloured-room guard; the `cw1` check redefined with it), the
lamps not drawn lit (MT10) and lamp colour temperature, the fireflies (IQ2) and denoiser blotches (IQ3), night grain (1.92
over day), the material and lamp translation of the spec's non-goals, and lenses and the Phase 2 gate. **For the look-fixes
backlog's “For Plan 3”:** each item is marked decided, moved or dropped there.

## Plan 4: lamps that glow, white walls in bounced light

Dates: 24–25 Nov 2026. Design: `docs/superpowers/specs/2026-11-24-phase2-plan4-lamps-white-design.md` (approved by Suhayb
on 24 Nov; §12 holds his later picks: keep-archglow, camera-only bulbs, the sky-bounce cap); plan:
`docs/superpowers/plans/2026-11-24-phase2-plan4-lamps-white.md`. Code: branch `phase2-plan4-lamps-white` (a worktree; it
merges into `main` only with Suhayb's OK). Renderer **0.5.0** (LuxCore 2.10.1, OptiX, the RTX 3070 Ti), installed from the
branch on 25 Nov; the plugin stays 0.3.0. Every folder named lies under `%LOCALAPPDATA%\Sunroom\compare\`; the images are
not in git. This section holds the spikes (Tasks 1, 1b, 1c and 7), the replay of the white-point rule (Tasks 2 and 4), the
comparison's figures (Tasks 14 and 15), the lamp cases and the look pages (Tasks 10, 14 and 16), the rulings made during
execution, Suhayb's verdicts and answers (Task 17), the fix round (Task 18) and “For Suhayb's judgement”. The comparison has
14 cases: `modern-flat-lamps-night`, the fourth lamp case, was left out (see below), so there are three lamp cases.

### The spikes: how a lamp glows (Tasks 1, 1b, 1c and 7, 24 Nov)

The design first had the lamp's glass drawn frosted and carrying the light that passes it today, in place of the source's
sphere light, with a small bulb where the light is seen directly (design §5.2 and §5.3). Three spikes on the Windows GPU
(the installed renderer 0.4.0, Standard, 1024 × 768, 128–137 samples, about 21 s a render, nothing in git) showed that no
frosted way met the bars, and Suhayb picked what was built instead (design §12; `docs/decisions.md`, 24 Nov). The lamps
were Example7's hanging light (a glass bulb inside a thick bluish glass shade open at the bottom: glass 0.97 of the rays,
passing 0.33, 0.37, 0.40) and a wall uplight (glass 0.44, opaque 0.41, miss 0.16), each at night from a camera aimed at it;
the package's own camera sees neither.

**Task 1** (`plan4-glow-20261124-122837`; 21 renders, seven variants in three views). Light shared by area, sphere light
removed. Bars: the room's light within ±5 % of today's, the glow even, its core clipping to white, the edge colour within
0.005, no new fireflies. Room light as a ratio of today's (hanging view / uplight view / package view):

| Variant | Room light | Uplight speckles × off | Uplight grain × off |
| --- | --- | --- | --- |
| `archglass` with emission (reference) | 0.48 / 0.45 / 0.81 | 4.1 | 0.57 |
| `roughglass` 0.1 | 1.28 / 0.72 / 0.95 | 3.4 | 1.80 |
| `roughglass` 0.3 | 1.21 / 0.65 / 0.92 | 3.4 | 1.68 |
| `translucent` | 0.99 / 0.55 / 0.85 | 3.9 | 0.94 |
| `matte` | 0.80 / 0.41 / 0.78 | 5.0 | 0.72 |
| `matte` sphere | 0.82 / 0.87 / 0.82 | 3.3 | 0.87 |

Every variant missed. The misses came mostly from the power split, not the material: 25 % of the hanging light's rays
leave down through the open bottom crossing only the bulb (the area split handed that light to the shade), and the
uplight's 40 % that hit its white reflector counted as nothing. The edge colour passed everywhere (at most 0.0018) and the
core clipped only in blue on the hanging light (its glass is bluish), so `coreClip`, which asks for all three channels, read
0. The task stopped at its Step 6 (b) and Suhayb was asked.

**Task 1b** (`plan4-glow-hires-20261124-133209`). Suhayb answered with a request, not a pick: “re render the Example7 in
higher resolution. zoom beats the quality”. 32 renders (eight variants, two views, whole frames at 2048 × 1536 and close-ups
at the pixel density of 4096 × 3072; 34 GPU minutes) in an offline page with each image in its own tone and in `off`'s.
Seen: the hanging light's `off` white point is an outlier ((0.81, 1.04, 1.19) against (1.27, 0.97, 0.51) in the other
seven), probably because the sphere light is not geometry and the meter does not leave the lamp's lit glass out. A bulb
that replaces the sphere lit the room much less (the meter 0.051 against 0.278) and showed white speckles. With the page
he chose “Fix light sharing, re-run” and, for the sky's bounce, “Keep the cap”.

**Task 1c** (`plan4-glow2-20261124-160734`). The light shared where the rays leave (the last glass a ray crosses; one
bounce off an opaque part). On the hanging light 0.90 of the watts leave through glass only (the shade 61 %, the bulb
29 %); on the uplight 0.43, with 0.58 of the bounced share through glass. Room light (hanging / uplight / package):

| Variant | Room light | Grain, hanging view × off |
| --- | --- | --- |
| glass emits its exit share, sphere removed (`share-translucent`) | 0.98 / 0.64 / 0.89 | |
| the same plus the reflector's bounce | 1.04 / 0.84 / 0.99 | 3.95 |
| `roughglass` 0.1 plus the bounce | 1.04 / 0.81 / 0.98 | 4.59 |
| sphere kept, `archglass`, camera-only glow (keep-archglow) | 1.00 / 1.00 / 1.00 | 0.89 |
| sphere kept, translucent glass that passes shadow rays | 1.75 / 1.28 / 1.20 | |
| **keep-glow**: sphere kept, glass hidden from the camera, two camera-only glowing shells on the exit triangles | 1.004 / 1.001 / 1.001 | 1.13–1.21 |

With the sphere removed the uplight's room stayed at 0.81–0.84 (it radiates every way) and the grain at 3.9–4.6 ×; only a
kept full-watt sphere was exact. Bulbs: the night firefly clamp (`render.radianceClampNight` 1,600) is why a bulb that
replaces the sphere darkens the room, to 0.35 (uplight view) and 0.67 (package view) of today's with 778 and 1,076 speckles,
and 0.92 and 0.96 with the clamp off; the clamp already removes 57 % and 22 % of today's own light in those views. Suhayb
chose keep-glow and the same trick for bulbs (sphere kept, glow for the camera only).

**Task 7** built keep-glow and found that LuxCore 2.10.1 has no surface the camera sees while bounced rays pass through:
its black camera-only shells absorbed bounced light (glass plus opaque fixture 0.88 floor, 0.95 wall; a globe 0.97) and
showed black in mirrors; null-material shells passed every ray, the camera's too, and showed no glow at all. Three options
went to Suhayb (keep-glow as built; keep-archglow, the clear glass glowing for the camera with the inside visible; a glow
composited from a separate camera pass, a later plan) and he picked **keep-archglow** (24 Nov). Built: fixtures with the glow
on over off 0.994 to 1.003; a mirror shows the lamp as without the glow. What the camera sees is the cost: archglass stops a
camera ray only on a quarter of its samples at normal incidence, so a glow shows at about a quarter of its planned
brightness, speckled before the denoiser (measured on the GPU in the comparison section below). Task 7's fix round then
found that re-winding glass triangles away from their light changed what the glass lets through (an inside-out fixture
lit the room 1.10 times as much), so the glass keeps the package's winding and the glow is emitted from both sides.

### The replay: Task 2's light layers and Task 4's white-point rule (24 Nov)

**Task 2** (`plan4-film-20261124-125010`; `test_light_layers.py`, commit dfd6249). `INDIRECT_DIFFUSE` reads on the GPU
(PATHOCL, OptiX) in every preview and final of five cases (Example7 by day, at the low sun, at dusk and at night, Modern
Flat), with no LuxCore error, finite, never negative, at a median 2.0–4.5 ms a preview (TH-04/4 is 250 ms) and no cost in
samples. On Example7's wall box (x 380–560, y 10–150) the bounced share of the matte light is 63 % by day, 99.6 % at the low
sun, 99.7 % at dusk, 72.8 % at night (Modern Flat's box 57.7 %), and the low-sun and dusk bounce is blue (B/R 1.5 and 1.9).
Over a whole frame direct plus indirect is only 0.73–0.85 of RGB, because glossy and glass surfaces book their light under
`INDIRECT_GLOSSY` and `INDIRECT_SPECULAR`: the rule measures only near-neutral, mostly matte pixels.

**Task 4** (`white_point.py`, commits 7bfc233 and 98865cf). The rule of design §5.5 was replayed offline on Task 2's layers
(`w_replay.py`, `replay.json`; W_d reproduces the stored W to Δuv 0.0 and the re-tone is byte-identical to `final.png`).
Example7's wall box b* with W_d and with W, the rule at its shipped values (`tone.skyBounceDuvMax` 0.005,
`tone.skyBounceMoveMax` 0.010; without the cap the last two read −2.40 and −5.16):

| Case | W_d K | W_t K | W K (Δuv from W_d) | Wall b*, W_d → W |
| --- | --- | --- | --- | --- |
| example7 | 4,658 | 4,865 | 4,865 (0.0033) | −7.16 → **−4.69** |
| example7-low-sun | 6,682 | 8,139 | 8,089 (0.0100, the cap) | −9.38 → **−2.60** |
| example7-dusk | 6,800 | 8,644 | 8,270 (0.0100, the cap) | −12.92 → **−6.51** |
| example7-night | 4,814 | 4,577 | = W_d exactly | 8.13 → 8.13 |
| modern-flat | 6,159 | 6,749 | 6,748 (0.0053) | −2.00 → +2.01 (not its wall: no bar) |

All three day cases reach [TH-51] (−8). The plan's own rule (W at the higher of the two CCTs, W_d's Duv) let a tinted
bounce move W: a green room under a 4,600 K sun raised the CCT, and a magenta one under white light, by Δuv 0.015 and
0.022 against [TH-49]'s 0.005; the band fixed that (worst 0.0018 and 0.0004 over rooms of 2–90 % bounce share). A blue
room's bounce has the sky's chromaticity, so no band stops it: uncapped, a saturated blue room moved W to the 15,000 K
clamp (Δuv 0.056). The cap bounds that at 0.010 and leaves, over [TH-49]'s 0.005, blue, navy and pale blue (0.010), cyan
(0.008) and teal (0.006, under the sun only); mint, purple, green, sage, magenta and the warm hues stay within it. Suhayb
kept the cap on 24 Nov. The meter's extra cost with the indirect layer is 24–53 ms a 1024 × 768 frame.

### The comparison run (Tasks 14 and 15, 25 Nov)

Runs: comparison **`20261125-024031`** (14 cases, Standard, 1024 × 768; each lamp case also rendered with the glow off in
`gpu-noglow\`), calibration **`20261125-023213-calibration`** (20 homes, the four lamp homes twice), the glow checks
**`plan4-glowcheck-20261125-030225`** and the Alps Hotel wall images `plan4-t15-20261125-030439`. The previous run (PREV) is
`20261123-005036` (renderer 0.4.0, eleven cases). **`modern-flat-lamps-night` is not in the run.** SunFlow could not
finish its reference: it was stopped three times by its time caps (7,200 s in the first reference run on 24 Nov, 10,800 s in
the re-run of 25 Nov that ended at 02:14, 36,000 s rendering alone from 02:53 to 12:53 on 25 Nov), each time on its last
64 × 64 tile, which one thread works through very slowly (the home's lamps are meshes SunFlow samples as lights, and the tile size is fixed inside
Sweet Home 3D). No reference means no package, so Plan 4 compares 14 cases, three of them lamp cases (Suhayb, 25 Nov,
“Leave it out of Plan 4”); the case stays defined in `ComparisonCases`, and the earlier “15 cases” and “four lamp cases” of
the plan and the first drafts of these documents became 14 and three. `rent-A9` was compared from its 23 Nov package (the
home file changed on 24 Nov; Suhayb chose to keep comparing the 23 Nov version).

**Lamp kinds per golden home** (the planner, `lamps.plan_lamps`, on the comparison run's packages; the last column is the
renderer's log line: glowing covers, bulbs, sphere lights)

| Home | Sources | Inside glass | Glass plus opaque | Open shade or hood | Nearly closed | Bare | None (invisible) | Log line |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Example7 | 26 | 9 | 8 | 6 | 0 | 0 | 3 | 15 covers, 6 bulbs, 26 spheres |
| Modern Flat | 11 | 2 | 4 | 1 | 0 | 0 | 4 | 6 covers, 1 bulb, 11 spheres |
| Tiny Flat | 3 | 0 | 0 | 3 | 0 | 0 | 0 | 0 covers, 3 bulbs (the meshes they sit on), 3 spheres |
| Alps Hotel | 64 | 12 | 16 | 10 | 17 | 3 | 6 | 28 covers, 30 bulbs (17 meshes they sit on, 13 spheres), 64 spheres |

Every source keeps its sphere light at full watts (keep-archglow), so "sphere lights" equals "sources".

**Goal 2, [TH-50]: the room's light with the glow on over the glow off** (bar ±5 %, `checks.lampLightChangeMax` 0.05)

| Where | Lamp | Patch or reading | On | Off | On / off |
| --- | --- | --- | --- | --- | --- |
| `calib-lamp-bare` (GPU) | Candlestick (Alps Hotel's), bare | ceiling | 0.03374 | 0.03297 | 1.023 |
| | | wall | 0.004733 | 0.004741 | 0.998 |
| `calib-lamp-glass` (GPU) | Wall spotlight (Alps Hotel's), inside glass | floor | 0.009597 | 0.009483 | 1.012 |
| | | wall | 0.002861 | 0.002860 | 1.000 |
| `calib-lamp-glass-opaque` (GPU) | Wall uplight, glass plus opaque | ceiling | 0.3131 | 0.3104 | 1.009 |
| | | wall | 0.01885 | 0.01864 | 1.011 |
| `calib-lamp-shade` (GPU) | Floor uplight, open shade | ceiling | 0.3224 | 0.3206 | 1.006 |
| | | wall | 0.01990 | 0.01990 | 1.000 |
| `example7-lamps-night` | 24 lamp objects in the home, 20 overlapping the image, 3 judgeable (at least 40 px tall at 1024 × 768 and at least half of the body seen, `lamp_views.py`) | incident reading | 0.2081 | 0.2099 | 0.9915 |
| `example7-lamps-day` | the same view by day | incident reading | 185.68 | 185.56 | 1.0006 |
| `alps-hotel-lamps-night` | 62 lamp objects in the home, 16 overlapping the image, 3 judgeable; no glowing pixel in view, so this reading does not exercise a glow | incident reading | 0.2716 | 0.2716 | 0.9999 |
| WSL fixtures (CPU, 1024 samples, night clamp; bar `checks.lampLightChangeFixtureMax` 0.08) | glass globe as made | floor, wall | | | 1.002, 0.997 |
| | glass globe inside out | floor, wall | | | 1.000, 0.996 |
| | glass globe, 1 triangle in 40 turned | floor, wall | | | 1.001, 0.997 |
| | glass plus opaque | floor, wall | | | 1.003, 0.992 |
| | open shade | floor, wall | | | 0.991, 0.993 |
| | bare | floor, wall | | | 1.000, 0.994 |
| | two sources in one globe | floor, wall | | | 1.001, 0.997 |

Every patch is within the bar; the largest deviation is +2.3 % (the candle's ceiling). The GPU ratios (0.998 to 1.023) are
probably render noise: every sphere light is as it was, so the glow can only add what the camera sees. No GPU glow-off
repeat render was made to measure that noise; on the CPU, glow-off renders of one fixture at different seeds differed by up
to 2.4 % at 1,024 samples (Task 7), the same size as +2.3 %. `lampMissed` and `lampLeftOut`
are empty. Both uplights' wall patch is 6.0 % (glass plus opaque) and 6.2 % (shade) of its ceiling patch, above
`LAMP_PATCH_MIN_SHARE` 0.05, so both wall rows count and [TH-50] does not rest on the ceiling patch alone. But the wall
patch is close to that cut: a draft render (4.8 %) drops it.

**Goal 3, [TH-51]: Example7's wall box** (x 380–560, y 10–150), b* of the toned image, bar at least −8
(`checks.wallBoxBStarMin`): day **−4.50** (23 Nov −7.12), low sun **−3.05** (−9.99), dusk **−6.57** (−12.95). All three pass;
Task 4's replay on Task 2's layers had predicted −4.7, −2.6 and −6.5.

**Goal 4 and the night: W per case** (the white point stored in `gpu\final.npz`; "now" is Krystek's CCT, and Duv is
Krystek's too; the 23 Nov CCT is the McCamy value that run stored; Δuv in CIE 1960 from the 23 Nov run's stored W, or for a
new lamp case from its own glow-off render)

| Case | W (r, g, b) | CCT 23 Nov → now (K) | Duv | Δuv | Meter (incident) |
| --- | --- | --- | --- | --- | --- |
| alps-hotel | 1.264, 0.955, 0.672 | 4,113 → **4,639** | 0.0011 | 0.0100 (the cap) | 1,879 |
| example7 | 1.218, 0.964, 0.719 | 4,663 → **4,875** | 0.0015 | 0.0035 | 275.9 |
| example7-dusk | 0.876, 1.014, 1.225 | 6,789 → **8,255** | 0.0040 | 0.0100 (the cap) | 84.9 |
| example7-low-sun | 0.883, 1.016, 1.188 | 6,578 → **7,977** | 0.0045 | 0.0102 (the cap) | 87.9 |
| modern-flat | 0.988, 0.999, 1.044 | 6,158 → **6,748** | 0.0027 | 0.0054 | 16.3 |
| modern-flat-ceiling-off | 1.080, 0.984, 0.925 | 5,113 → **5,924** | 0.0013 | 0.0099 (the cap) | 14.4 |
| tiny-flat-35m2 | 0.991, 1.013, 0.903 | 6,141 → 6,143 | 0.0066 | 0.00001 | 43.07 |
| example7-lamps-day | 1.262, 0.954, 0.684 | 4,673 (glow off) → 4,673 | 0.0007 | 0.00002 | 185.7 |
| example7-night | 1.184, 0.980, 0.655 | 4,815 → 4,814 | 0.0054 | 0.000002 | 0.187 |
| modern-flat-night | 1.008, 0.999, 0.986 | 6,414 → 6,416 | 0.0032 | 0.000004 | 1.235 |
| modern-flat-night-ceiling-off | 1.070, 0.993, 0.866 | 5,749 → 5,749 | 0.0037 | 0.000005 | 0.234 |
| rent-A9 | 1.003, 1.000, 0.996 | 6,476 → 6,478 | 0.0032 | 0.000003 | 2.614 |
| example7-lamps-night | 1.206, 0.978, 0.616 | 4,669 (glow off) → 4,669 | 0.0059 | 0.00002 | 0.208 |
| alps-hotel-lamps-night | 1.267, 0.970, 0.507 | 4,298 (glow off) → 4,298 | 0.0074 | 0.0000 | 0.272 |

The 23 Nov column is not the same formula as the "now" column: the 23 Nov run stored McCamy's CCT. Krystek's, taken on that
run's stored W, reads 4,106 K (Alps Hotel), 4,658 (Example7), 6,793 (dusk), 6,581 (low sun), 6,158 (Modern Flat) and 5,110
(its ceiling-off pair): 0 to 7 K from the stored values, small against the moves. Δuv does not depend on the formula.

Every `nightW` mark passes (Δuv 0.000002 to 0.000005, bar 0.005): at night W is exactly the direct light's. Six of the eight
day cases moved, each toward a higher CCT with W_d's Duv kept, four of them at the 0.010 cap Suhayb kept. Tiny Flat did not
move: the near-neutral surfaces W_t is measured on cover 0.3 % of its image, under `tone.meterMinShare` (1 %), so W = W_d.
`example7-lamps-day` did not move either: W_t is W_d there (4,673 K).
Against 23 Nov, the incident meter moved −0.20 % to +0.16 % by day (Example7 −0.196 %, Tiny Flat +0.155 %; Alps Hotel
+0.058 %, 1,877.8 → 1,878.9) and −0.45 % to +0.09 % at night (`example7-night` −0.451 %, `rent-A9` +0.089 %), where W did
not move, so the renders' own noise may explain these (no repeat render was made to measure it). EX1 moved by 0.0006 stops
at most by day (Example7 −0.00052) and by 0.0012 stops at night (`example7-night` −0.0012).

**Noise ([TH-52], `noise:<case>`, limit before × 1.10 + 10 speckles or 0.00003 of grain)**: all 14 pass. Day and
night cases are compared with the 23 Nov run, and lamp cases with their own glow-off render.

| Case | Grain now (limit) | Speckles now (limit) |
| --- | --- | --- |
| alps-hotel | 0 (3.0e-5) | 0 (10) |
| example7 | 2.9e-5 (4.3e-5) | 0 (10) |
| example7-dusk | 2.3e-5 (3.6e-5) | 0 (10) |
| example7-low-sun | 3.4e-5 (6.2e-5) | 0 (10) |
| modern-flat | 1.92e-3 (2.16e-3) | 9 (19.9) |
| modern-flat-ceiling-off | 1.77e-3 (1.95e-3) | 12 (27.6) |
| tiny-flat-35m2 | 1.23e-4 (1.86e-4) | 1 (11.1) |
| example7-night | 2.98e-3 (4.12e-3) | 152 (184.9) |
| modern-flat-night | 1.17e-4 (1.73e-4) | 0 (10) |
| modern-flat-night-ceiling-off | 3.12e-3 (3.58e-3) | 7 (16.6) |
| rent-A9 | 3.2e-5 (9.3e-5) | 0 (10) |
| example7-lamps-day (vs glow off) | 1.7e-5 (4.1e-5) | 0 (10) |
| example7-lamps-night (vs glow off) | 6.08e-3 (6.23e-3) | 59 (71.6) |
| alps-hotel-lamps-night (vs glow off) | 6.96e-3 (7.73e-3) | 5 (12.2) |

Night grain over day grain (`nightGrainOverDay`, the 23 Nov case set): **1.63** (23 Nov 1.92; bar 1.0, AC-20-3 still missed).
`example7-lamps-night` is the closest to its limit: its grain is 7.9 % above its glow-off render's (5.64e-3), 2.4 % under
the limit, and it has 59 speckles against 56. Alps Hotel's lamp case is level with its glow-off render (6.96e-3 against
7.0e-3).

**m3 (renderer 0.5.0)**: `win_e2e.py` exit 0 (largest frame gap 0.72 s, stop 0.69 s, VRAM back to 13 MB under idle);
`m3_check.py` exit 0 (largest frame gap **0.805 s**, TH-04 1 s; stop to finished 0.909 s; VRAM after stop +5 MB; re-tone
0.247 s, TH-35 2 s); `m3_check.py --golden` exit 0: scene loads (lamp planning included) 6.65 s Example7, 5.77 s Modern
Flat, 3.55 s Tiny Flat, 6.65 s Alps Hotel (`checks.sceneLoadMax_s` 10); speckles 0, 9, 1, 0 and grain 2.3e-5, 2.0e-3,
1.2e-4, 0 (23 Nov: 0, 9, 1, 0 and 1.2e-5, 1.9e-3, 1.3e-4, 0). Render time against 23 Nov on the same cases: −5 % to +10 %.

**The summary** (`compare.py --summary 20261125-024031 --previous 20261123-005036`, exit 1; 23 Nov figures are the same
summary code run on PREV). Cleared since 23 Nov: `wallB` on the low sun and dusk, and `cw1` on Example7 (0.215). Failed
(13), each with its reason:

| Mark | Now | 23 Nov | Reason |
| --- | --- | --- | --- |
| `b:example7-night`, `b:modern-flat-night` | 33.5 %, 70.8 % | 33.7 %, 71.3 % | Plan 3's two accepted band (b) misses. Night W did not move, but the day image they are divided by did; Suhayb kept them accepted (25 Nov) |
| `tm5:example7`, `tm5:example7-night` | 1.21, 0.93 | 1.29, 0.93 | Plan 3's two accepted TM5 misses (his TM5 verdict: deep blacks with detail); Example7's day figure moved with its W; kept accepted (25 Nov) |
| `tm5:example7-lamps-night` | 1.35 | new case | Example7's dark end at night from the lamp camera; its glow-off render gives 1.35 too; accepted with the others (25 Nov) |
| `whiteWall:alps-hotel` | 231.6 | 222.3 | **New.** The W move alone: the light on those pixels is the same (0.9997 of 23 Nov), and the meter (+0.058 %) and EX1 (+0.00015 stops) hardly moved. Toned with the 23 Nov W, today's image gives 222.3. In Alps Hotel's outside view the pixels are sunlit snow, the snowy trees and the snowman. Red, green, blue went from 199, 218, 250 (bluish) to 218, 229, 248. Accepted by Suhayb (25 Nov); TH-47's bar stays 180 to 225 (`checks.whiteWallMin`, `checks.whiteWallMax`) |
| `cw1` ×7 | Alps Hotel 1.46, dusk 0.40, low sun 0.30, Modern Flat 1.66, its ceiling-off pair 2.60, Tiny Flat 0.71, `example7-lamps-day` 0.252 | 2.39, 0.86, 0.97, 1.79, 5.49, 0.70, new | The rules W follows, measured below; no bug. CW1 passed by eye (Task 17), and **Suhayb accepted the seven marks** (25 Nov, “Accept the 7 misses”); the marks stay failed and the redefinition stays in the backlog |

`cw1` (bar 0.25, which is (1 − D) + `checks.neutralChromaSlack` 0.10) on the same pixels with W changed one rule at a time (diagnosis only; nothing changed):

| Case | Shipped W | Cap lifted | W = W_t itself | Why it misses |
| --- | --- | --- | --- | --- |
| alps-hotel | 1.46 (4,639 K) | **0.12** (5,614 K) | 0.13 | The 0.010 cap (spec §12 item 3) |
| example7-dusk | 0.40 (8,255 K) | 0.37 (8,644 K) | **0.15** (Duv 0.0085) | W keeps W_d's Duv (0.0040), and the cap |
| example7-low-sun | 0.30 (7,977 K) | 0.29 (8,150 K) | **0.11** (Duv 0.0075) | W keeps W_d's Duv (0.0045) |
| modern-flat | 1.66 | 1.66 | 0.60 | W keeps W_d's Duv; the region is nearly neutral before balance (C\*ab 1.5, `CW1_CHROMA_MIN` 1.0), so the ratio swings |
| modern-flat-ceiling-off | 2.60 | 2.07 | 0.49 | The cap, the Duv rule, and C\*ab 1.8 before balance |
| tiny-flat-35m2 | 0.71 | 0.71 | none | The W_t region is 0.3 % of the image (under 1 %): W = W_d |
| example7-lamps-day | 0.252 | 0.252 | 0.27 | W_t is W_d here (4,673 K); 0.002 over the bar |

**The glow, measured for the verdict round** (run `plan4-glowcheck-20261125-030225`: the installed renderer's own Python and
`scene_loader.build_scene`, PATHOCL with OptiX, EMISSION only, nothing changed in the product)

- *Two-sided on the GPU.* The fixtures of `test_lamp_glow.py` (64 × 48, 256 samples) were rendered on the GPU. An
  opaque bulb mesh glowing (the sits-on fixture) shows EMISSION **15,987 as made and 15,993 inside out**. The plain
  one-sided emission, seen from its front, shows 15,903. All three are within 0.6 %, as on the CPU (15,064, 15,120 and
  15,046). A glass globe shows 825 as made and 729 inside out (0.88). Archglass stops a camera ray only on its front,
  so a globe modelled inside out shows its far side's glow through its near side. Under the night clamp (1,600) the bulb
  mesh shows 3,734 and 3,097 and the globe 539 and 510: the clamp cuts a bright glow sample by sample, and not by the
  same amount for the two windings.
- *Brightness against plan.* Each lamp case and lamp home was rendered three ways at 256 samples: as shipped (with
  its clamp), without the clamp, and with every glow drawn matte black. Drawn matte black, every camera ray stops on
  the glow and sees its planned radiance. The glow-off render's EMISSION (sky, mesh lights) was taken off each. Over the
  pixels where the glow is most of the planned EMISSION:

  | Case or home | Glow pixels | Planned radiance (median) | Shown as shipped: all pixels (10th / 50th / 90th percentile) | Without the clamp | Glow pixels white in `final.png` |
  | --- | --- | --- | --- | --- | --- |
  | `example7-lamps-night` | 2,214 | 411 | 0.26 (0.13 / 0.25 / 0.38) | 0.26 | 43 % |
  | `example7-lamps-day` | 2,211 | 411 | 0.26 (0.17 / 0.25 / 0.34) | 0.26 | 0 % |
  | `alps-hotel-lamps-night` | 0 | | no glow in view: the three pendants' bulbs sit above their shades' rims, out of the camera's sight | | |
  | `calib-lamp-bare` (candle) | 192 | 4,302 | **0.06** (0.04 / 0.06 / 0.08) | 0.25 | 92 % |
  | `calib-lamp-glass` | 72 | 303 | 0.25 (0.18 / 0.26 / 0.42) | 0.25 | 99 % |
  | `calib-lamp-glass-opaque` | 798 | 700 | 0.26 (0.00 / 0.24 / 0.37) | 0.26 | 75 % |
  | `calib-lamp-shade` | 901 | 5,487 | **0.09** (0.06 / 0.08 / 0.12) | 0.25 | 94 % |

  Every glow shows **a quarter of its planned radiance** (0.25–0.26 without the clamp). That is the low end of the
  25–75 % that Task 7 expected from archglass, which stops a camera ray on a quarter of its samples at normal incidence.
  The night clamp (1,600) leaves the dimmer glows alone. It cuts the bright small bulbs (the candle, the open shade's)
  to 6–9 % of plan, yet 92–94 % of their pixels still show white. By day, none of Example7's glow pixels reaches white.
  On the glass-plus-opaque uplight a tenth or more of the glow's pixels show nothing: glass whose front faces the light
  shows its glow only from the light's side (`docs/decisions.md`, keep-archglow).
- *The uplights' wall patch.* See [TH-50] above: 6.0 % and 6.2 % of the ceiling patch, so both patches count.

**Bars proposed** (for `docs/requirements/review.md` §9; `docs/decisions.md`, 25 Nov)

- **[TH-50]**: what the lamps send into the room changes by at most **±5 %** with the glow on against the glow off. This
  is measured per patch of a lamp calibration home, one home per class that glows (`checks.lampLightChangeMax` 0.05),
  and at ±8 % on the WSL fixtures (`checks.lampLightChangeFixtureMax` 0.08, which stays because the renders' noise sets
  it). Measured: 0.998 to 1.023 on the GPU (eight patches, four classes), 0.991 to 1.003 on the CPU fixtures, and the
  comparison lamp cases' incident readings 0.9915 to 1.0006.
- **[TH-51]**: Example7's wall box (x 380–560, y 10–150) reaches b* of at least **−8** by day, at the low sun and at dusk
  (`checks.wallBoxBStarMin`). Measured −4.50, −3.05 and −6.57 (23 Nov: −7.12, −9.99, −12.95).

**Where the goals stand after Task 15**

| Goal | Status | Figures |
| --- | --- | --- |
| 2, the room lit as before ([TH-50]) | **Met** on every class: every sphere light stays as it was (keep-archglow), and the GPU deviations are probably render noise (none measured, see the TH-50 note) | 0.998–1.023 (bar ±5 %) |
| 3, white walls in bounced light ([TH-51], AC-31-5) | **Met** | −4.50, −3.05, −6.57 (bar −8) |
| 4, only the sky's bounce moves W | **Met** at night (every `nightW` 0.000005 or less); six of eight day cases moved toward a higher CCT, four at the cap. One new white-wall miss, three moved accepted misses (band (b) twice, TM5 on Example7; TM5 on `example7-night` did not move) and one new TM5 miss (`example7-lamps-night`): all accepted by Suhayb on 25 Nov | white wall 231.6 on Alps Hotel (bar 225); band (b) 33.5 %, 70.8 %; TM5 1.21, 0.93, 1.35 |
| Anti-goal: more grain or speckles ([TH-52]) | **Met**, 14 of 14 | `example7-lamps-night` closest (grain 2.4 % under its limit) |
| Anti-goal: previews slower than TH-04 | **Met** | largest frame gap 0.805 s (1 s); loads 3.6–6.7 s (10 s) |
| CW1's mark (`cw1`) | Fails on 7 of 8 day cases (the cap explains Alps Hotel only; the Duv rule, dusk and low sun; two nearly neutral regions, Modern Flat and its ceiling-off pair; Tiny Flat's region is under 1 % of its image and `example7-lamps-day` is 0.002 over the bar); CW1 passed by eye and Suhayb accepted the seven marks (25 Nov); the redefinition is in the backlog | 0.252–2.60 (bar 0.25) |

### The lamp cases and the look pages (Tasks 10, 14 and 16, 25 Nov)

**Lamp coverage** (`lamp_views.py` on the comparison run's packages; a lamp is judgeable at 40 px and half seen).
`example7-lamps-night` and `-day` (one camera): inside glass 1, glass plus opaque 2, no bare, open shade or nearly closed.
`alps-hotel-lamps-night`: open shade or hood 3. The calibration lamp homes show one lamp each, all close enough: bare
(182 px), inside glass (57 px), glass plus opaque (110 px), open shade (907 px, half seen). The design asked for at least
two lamps of each class that glows between the cases: that holds for glass plus opaque and open shade, not for inside glass
(one) and bare (none in a case; only `calib-lamp-bare`), and they stay short because `modern-flat-lamps-night` was left out (backlog).

**Look pages** (Task 16; commits e678f0e and a872bcf; `RUN\look\index.html` of `20261125-024031`, 9 pages, 290 images, 101 MB,
offline). Built with `look_pages.py RUN --previous PREV --also CALIB_RUN`: the columns are GPU new, GPU before (23 Nov's
`final.npz` toned with today's curve, or a lamp case's glow-off render), SunFlow and YafaRay; the bulb crops come from the
calibration run's homes. Crops (detail / whole frame) per rule: CW1 8/9, CW2 0/6, CW4 3/5, CW5 4/3, CW6 4/5, EX3 0/3,
EX5 7/4, TM3 5/3, MT10 9/3, MT6 3/0, MT7 5/2, LT1 3/2, LT6 3/0, IQ2 5/4; CW2 and EX3 are whole-frame rules. The teaching
page's MT10 has a pass (new) and a fail (before: “lamp is on, drawn dark”) from Example7's hanging light. What the crops
show, for the verdict round:
- Glass glows on the lamp cases. At night the right sconce peaks at 255, 254, 252 and the pendant at 247, 250, 255 (never
  all three channels); by day nothing is near white (pendant 208, 165, 159; right sconce 251, 247, 246): the day glow reads as
  faint.
- A glowing core that clips to white (TM3) exists only on a bare bulb at night: the two calibration crops (`cb-candle` 115 px,
  `cs-shade` 421 px). `cs-shade` shows the bulb as a whole white disc above the bowl's rim, which MT10 calls a fail (“a
  glowing ball sticking out of a shade”) if read that way; it is that lamp's real bulb position.
- LT1: no bare bulb with a visible shadow is in any view; the closest are the sconce bracket and Alps Hotel's table shadows.
- MT7: the lamp cases show no lamp reflected in glass; the reflection is in `example7-night`'s window (glow on against the
  23 Nov image).
- Alps Hotel's lamp case shows no glowing pixel (its bulbs sit above the shades' rims), so its crop is the opaque-shade pass; its
  grain is the heaviest of the lamp cases (7.0e-3).
- `modern-flat-lamps-night` has no crops: its one crop (`mfl-full`) was removed from `look_crops.json` when the case was left
  out (commit b056730), so a rebuild of the pages (`--previous` and `--also`) skips nothing and exits 0.

### Rulings made during execution

Taken by the coordinator while running the plan (`.superpowers/sdd/2026-11-24-phase2-plan4-lamps-white/progress.md`), one
line each, with what a wrong call would cost.

- **Parallel start:** Task 1 (a Windows spike) beside Tasks 3 and 12; Task 6 waits for Task 3; parallel committers commit with
  explicit pathspecs. Cost if wrong: some wall-clock.
- **Pre-flight findings F1 to F29 accepted as proposed** (69 checked rows), the spec being binding: the plan's sky-bounce
  rule would let a green bounce move W, which §5.5 forbids, so a band `tone.skyBounceDuvMax` that fades the bounce to nothing
  is set by measurement in Task 4 (green and magenta tests at 30 % bounce or more; Example7 must still reach [TH-51]);
  Task 18 may change tunables only (F3); the noise allowances come from the 23 Nov run's figures (F6). Cost if wrong: one more
  tunable.
- **Look-rules minors** were fixed in one small docs dispatch before the verdict round, because Suhayb judges CW4, MT10 and CW1
  by that file. Cost: one sonnet dispatch.
- **Task 4 starts before Task 1's material decision:** it needs only Tasks 2 and 3. Cost: none expected.
- **A mesh a bulb-kind source sits on is its bulb, glass or opaque** (replaces F24): with `lamps.sitsOnGlows` it emits the
  source's watts and no sphere is added; with 0 it stays as drawn and the sphere takes `bulbMinRadius_m` only. The anti-goal
  “a bulb poking through glass or a shade” outranks F24's choice. Cost: a glass bulb model glows white instead of showing a
  sphere inside.
- **`tone.skyBounceMoveMax` 0.010 as default**, to be confirmed by Suhayb. He confirmed it on 24 Nov (“Keep the cap”).
- **Task 10 split:** its CPU work overlaps Task 1c's GPU run; the one-Windows-job rule is kept. Cost: one resume.
- **Task 1c's edge-colour target is each glass's own colour** (the source's colour times that glass's transmission), not the
  whole lamp's. Cost: none (keep-glow passed either way within 0.009).
- **`calib-lamp-glass` uses Alps Hotel's inside-glass wall spotlight:** no catalog light is inside glass, as for the candle.
  Cost: one home swap.
- **Glass keeps 0.4.0's `archglass` side exactly** (winding, normals, UVs), and a light-facing triangle may not glow rather than
  change what the glass lets through. Suhayb's keep-archglow promise is the exact room. Cost: some triangles without glow. It
  was settled by the two-sided emission (Task 7's fix round).
- **GPU before keeps 23 Nov's image toned with today's curve (PBR Neutral)**, so the column shows render changes, not the curve
  change. Cost: a one-line change in `look_pages.column_image`.
- **The reference renders start before Tasks 7 and 13 finish:** they use SH3D's exporter and the SunFlow and YafaRay
  renderers, not the branch renderer. Cost: a re-export if the exporter mattered (it does not change in Plan 4).
- **Run Tasks 14, 15 and 16 unattended** (Suhayb away overnight, 25 Nov): Task 15's stop questions (a TH-50 miss after two
  tries, a wall-box miss, a noise miss) are recorded in the pending questions with their figures instead of asked; the verdict
  round and every question waited for his return (asked on 25 Nov, answers in “Verdicts” below). Cost: Task 15 and 16's work redone if an answer changes tunables.
- **Task 14 on sonnet, not haiku:** long multi-step runs with background waits and many numbers; haiku takes two to three times
  the turns. Cost: a few cents.
- **`rent-A9` is compared from its 23 Nov package:** the home file changed on 24 Nov, so the comparison test, which checks the
  registered hash, skips it (as Plan 5 found, it fails its hash assertion rather than skipping; see Plan 5); the package comes from the previous run (the exporter is unchanged: `git diff
  main..HEAD -- plugin/src/main` is empty) with its cached references, and `golden/local-scenes.json` is never edited. Cost: its
  row shows the 23 Nov home, the same home the previous run shows. Suhayb chose to keep it so (25 Nov).

### Verdicts (Task 17, 25 Nov)

Suhayb judged the rules Plan 4 can move, each as its own question with the rule's ID, what to look at, one line each on what
a pass and a fail look like, the page's complete Windows path (`%LOCALAPPDATA%\Sunroom\compare\20261125-024031\look\1-colour.html#CW1`
and the like) and the instruction to compare with the GPU before column. The answers are in `verdicts.json` of the run folder.
**Result: 14 rules asked, 13 pass first time, and IQ2 passes on its second asking.** His setup: Night light off, HDR off,
Edge or Chrome, and no sRGB mode on the monitor (`docs/look-rules.md` asks for one; `verdicts.json` notes it on every
verdict), so each verdict is of the picture as that monitor shows it.

| Rule | What | Page | Verdict |
| --- | --- | --- | --- |
| CW1 | One white balance for the whole frame; warm lamps stay warm | `1-colour` | **Pass** |
| CW2 | The eye adapts only part of the way | `1-colour` | **Pass** |
| CW4 | Night interior with lamps only | `1-colour` | **Pass** |
| CW5 | Sun colour depends on how high the sun is (judged on the GPU new at D = 0 column) | `1-colour` | **Pass** |
| CW6 | Sky, shadow and window-view colour | `1-colour` | **Pass** |
| EX3 | Typical light strengths | `3-exposure` | **Pass** |
| EX5 | Night interior: pools of light and dark falloff | `3-exposure` | **Pass** |
| TM3 | Path to white (asked with the note that only the two bare bulbs' cores clip and no lamp-case glow does) | `2-tone` | **Pass** |
| MT10 | Lamps and lampshades (asked with the notes that the glows show at about a quarter of their planned brightness, faint by day, and that the `cs-shade` crop's white disc above the bowl's rim is that calibration lamp's real bulb position) | `4-materials` | **Pass** |
| MT6 | Glass: a little reflection, mostly see-through, faint green with thickness | `4-materials` | **Pass** |
| MT7 | Window reflection against the view (asked with the note that the reflection crop is one faint blob and the whole frame is on the page) | `4-materials` | **Pass** |
| LT1 | Shadow softness follows the light's size | `5-light` | **Pass** |
| LT6 | Light falls off with the square of distance | `5-light` | **Pass** |
| IQ2 | Fireflies (bright dots): “compared with GPU before, are there more bright dots?” | `6-quality` | First **More** (seen in Modern Flat by day and in Example7 at night); after the fix round, asked once more with its figures: **Same or fewer** |

The two rules the plan most wanted settled passed: **CW1**, which failed on 23 Nov (white walls bluish at dusk and at the low
sun), and **MT10**, which he passed on 23 Nov although the lamps were not drawn lit (the backlog's finding). The automatic `cw1`
mark still fails on 7 of 8 day cases and he accepted the seven marks (his answer 5 below; “For Suhayb's judgement”).

**His answers to the questions held for his return, and one asked after the verdicts** (the figures are in the sections above):

| Ask | Answer | Recorded |
| --- | --- | --- |
| 1. `rent-A9`'s home file changed on 24 Nov | “Keep comparing the 23 Nov version”: no new registration, no new SunFlow reference | decisions row of 25 Nov |
| 2. Alps Hotel's white wall 231.6 against TH-47's 180 to 225 (222.3 on 23 Nov) | “Accept this miss”: TH-47's bar stays 180 to 225 (`checks.whiteWallMin`, `checks.whiteWallMax`); the mark stays failed and is listed as accepted | decisions row; `docs/requirements/review.md` §8 TH-47 |
| 3. Plan 3's accepted misses moved a little, and one case is new | “Keep accepted”: band (b) on `example7-night` 33.5 % (33.7) and `modern-flat-night` 70.8 % (71.3); TM5 on `example7` 1.21 (1.29), `example7-night` 0.93, and the new `example7-lamps-night` 1.35 (1.35 with the glow off) | decisions row; review.md §9 |
| 4. `modern-flat-lamps-night` has no SunFlow reference | “Leave it out of Plan 4”: 14 cases, three lamp cases; the case stays defined | decisions row; the comparison section above |
| 5. The seven `cw1` marks that fail (Alps Hotel 1.46, dusk 0.40, low sun 0.30, Modern Flat 1.66, its ceiling-off pair 2.60, Tiny Flat 0.71, `example7-lamps-day` 0.252; bar 0.25), asked after the verdicts | “Accept the 7 misses”, because CW1 passed by eye: the marks stay failed and accepted, and the redefinition of `cw1` stays in the backlog. With it all 13 marks that failed in the final summary are accepted by him | decisions row of 25 Nov; review.md §9, [AC-41-3] note |

### Fix round (Task 18, 25 Nov): none needed

IQ2 (SAMPLING) was the one rule answered “More”, so the one fix round of spec §8 opened, limited to this plan's tunables.
Step A, the diagnosis (a “dot” here is a pixel more than 16 codes above the luma median of its 5 × 5 neighbourhood; the
8×-median rule never fires on a bright wall):

- **Modern Flat by day has the same dots, pixel for pixel.** Its package is byte-identical to the 23 Nov one. The high-pass
  correlation of new against before is 0.997 and 95 % of before's dots sit on the same pixel in new. Counts: whole frame
  28,355 against 28,670, sconce crop 2,477 against 2,424. Contrast against the wall is unchanged (CIELAB dE > 10 on light
  surfaces 7,751 against 7,735; mean dL/dC 14.0/8.0 against 14.1/8.1). Only the colour changed: the sky-bounce rule moved W
  from 6,158 to 6,748 K (the same Duv), so the wall went from blue-grey to cream and the same dots from bluish-white to
  yellowish.
- **Example7 at night: the dots moved, but there are not more of them.** The glow changes the path sampling everywhere: glow
  on against off at the same seed correlates 0.33, a re-render 0.97, and today's re-export against the 23 Nov package 0.98,
  so the new column shows different dots from the before column. Over 7 seeds each, glow on against glow off (glow off is
  0.4.0's lamps): whole frame 15,690 [15,582 to 15,830] against 15,785 [15,541 to 16,014] (−0.6 %); above 32 codes −0.4 %;
  sofa box +0.5 % (+4.8 % above 32 codes) with fully overlapping ranges; walls −1.5 %. The run's default-seed render is at the
  top of the sofa range (524 against 438 to 526), which is the +6 to 7 % the page's sofa crop shows.
- **`example7-lamps-night`** (the one case that read +9 % on the page) is the same: over 4 seeds, whole frame +0.1 %, 8×-median count
  74 against 74; the run's render has 85, the top of the 59 to 85 range.
- **The page was fair**: its before column matches a 0.5.0 glow-off re-render of the 23 Nov package (correlation 0.97). The
  dots are 0.4.0's: they survive the denoiser in both versions (TH-52 passed 14 of 14) and `lamps.glow` 0 leaves their number
  unchanged. No `lamps.*` value, `tone.neutralAlbedoRatioMax` or sky-bounce detail reduces them, and moving Modern Flat's W
  back would only undo the white-balance passes.

Step B stopped, on Task 18's stop rule (the dots are run-to-run noise that 0.4.0 shows as much): no tunable that spec §5.9 lets
the fix round change moves them, so no fix was made. Suhayb was shown the evidence and IQ2 was asked once more; he answered **Same or fewer**, and the
dots that both 0.4.0 and 0.5.0 show go to the backlog (his pick, “Backlog item”) with what each way of reducing them costs
(the decisions row of 25 Nov and the Plan 3 backlog's “Reduce bright dots”). GPU time was about 12 min, one job at a time, the installed 0.5.0 run
through its own `python.exe` with `renderengine.seed`; the spot images (`mf-sconce-8x.png`, `e7n-sofa-seeds-3x.png` and others),
23 renders and the seed and glow scripts are in `%LOCALAPPDATA%\Sunroom\compare\plan4-iq2-20261125-171557\`.

One commit came of the round, b056730: `mfl-full`, the only crop of the case left out, was removed from
`plugin/tools/look_crops.json` and the whole-frame test now asserts it is gone, so `look_pages.py RUN --previous PREV
--also CALIB_RUN` writes the run's `look\` pages and exits 0 with nothing skipped. The suite then ran 922 passed, 4
deselected (the known flaky tests), `test_lamp_views.py` 8 passed, `test_look_pages.py` 32 passed.

### For Suhayb's judgement

What stays for him to watch, each with its figures in the sections above, and what Plan 4 leaves for the next plans.

**Things to look at when he uses the renderer**
- **The glow shows at about a quarter of its planned brightness** (0.25 to 0.26 without the clamp), because `archglass`
  stops a camera ray on a quarter of its samples at normal incidence. It is faint by day (on Example7's lamp cases no glow
  pixel reaches white by day) and speckled before the denoiser; it is clear glass glowing with the bulb and fitting seen
  through it, not frosted. He passed MT10 with this in the question. A frosted look, or a glow at full planned brightness,
  needs the glow composited from a separate camera pass (a later plan).
- **`alps-hotel-lamps-night` shows no glowing pixel**: its three pendants' bulbs sit above the shades' rims, out of the
  camera's sight, so that case is the opaque-shade pass only and Alps Hotel's glow is judged by nothing in that view.
- **The night clamp (`render.radianceClampNight` 1,600) cuts the bright small bulbs**, the candle's and the open shade's, to
  6 to 9 % of their planned radiance, yet 92 to 94 % of their pixels still clip to white. It cuts a bright glow sample by
  sample, and not by the same amount for the two windings of a glow mesh: the bulb mesh shows 3,734 as made and 3,097 inside
  out, the globe 539 and 510 (without the clamp the bulb mesh shows 15,987 and 15,993). The clamp is the night firefly
  guard, so changing it belongs with the dots below.
- **The automatic `cw1` mark fails on 7 of the 8 day cases** (0.252 to 2.60; bar 0.25, which is (1 − D) +
  `checks.neutralChromaSlack` 0.10) while CW1 passed by eye, and **he accepted the seven marks** (25 Nov, “Accept the 7
  misses”). The kept cap explains Alps Hotel only (0.12 with it lifted); W keeping W_d's Duv explains the dusk and low-sun
  cases (0.15 and 0.11 with W = W_t); two regions are nearly neutral before balance (Modern Flat and its ceiling-off pair);
  Tiny Flat's region is under 1 % of its image (W = W_d) and `example7-lamps-day` is 0.002 over the bar. Lifting the cap
  would also move Alps Hotel's white wall to 240.0, over any bar of 235. A redefinition of `cw1` stays in the backlog; the cap
  is his call.
- **The accepted misses** (all 13 marks that failed in the final summary): Alps Hotel's white wall 231.6 (TH-47's bar stays 180
  to 225: `checks.whiteWallMin`, `checks.whiteWallMax`), band (b) 33.5 % and 70.8 %, TM5 on `example7` 1.21, `example7-night`
  0.93 and `example7-lamps-night` 1.35, and the seven `cw1` marks. A blue room by day may lose a little blue, up to
  the cap's Δuv 0.010 (over TH-49's 0.005): known, and kept on 24 Nov.
- **TH-50's GPU deviations (0.998 to 1.023) are probably render noise**: every sphere light is as it was, and no glow-off
  repeat render was made on the GPU to measure the noise (on the CPU, glow-off renders at different seeds differed by up to
  2.4 %).
- **The dots**: those that 0.4.0 shows, on walls and dark fabric, survive the denoiser in both versions and are in the
  backlog with the three ways of reducing them and their costs.
- **Lamp coverage**: inside-glass lamps have one judgeable lamp in the cases and bare lamps none (only `calib-lamp-bare`
  shows one), because `modern-flat-lamps-night` was left out.

**Not done by choice**: no Kelvin setting for lamps, no lamp power fitted to SunFlow, no bloom, no change to the plugin
(0.3.0), the protocol (v1) or the exporter; D3's translation list and IQ3 stay in the backlog.

**Left for the next plans** (`docs/superpowers/plans/2026-11-22-phase2-plan3-backlog.md`, “From Plan 4”): the bright dots,
bulbs hidden above Alps Hotel's shades, a frosted glow from a camera pass, lamp coverage for inside-glass and bare lamps (a
SunFlow reference for `modern-flat-lamps-night`, or a GPU-only path for lamp cases SunFlow cannot finish), `cw1` redefined
while the cap stays, and the `cw1` diagnosis script that is not in git. **The branch** `phase2-plan4-lamps-white` is not
merged; it merges into `main` only with his OK. The installed Windows renderer is 0.5.0.

## Plan 5: the denoiser stops putting noise back

Dates: 25–26 Nov 2026. Design: `docs/superpowers/specs/2026-11-25-phase2-plan5-sampling-noise-design.md` (approved by Suhayb on
25 Nov); plan: `docs/superpowers/plans/2026-11-25-phase2-plan5-sampling-noise.md`. Code: branch `phase2-plan5-sampling-noise` (a
worktree; it merges into `main` only with Suhayb's OK). Renderer **0.6.0** (LuxCore 2.10.1, OptiX, the RTX 3070 Ti, driver 621.01),
installed from the branch on 26 Nov (`render-core/tools/install_windows.sh`); the plugin stays 0.3.0, `MIN_RENDERER` stays “0.3.0”,
the protocol (v1) and the exporter are untouched. Every folder named lies under `%LOCALAPPDATA%\Sunroom\compare\`; the images are
not in git. This section holds the trial in brief, what Plan 5 changes, the comparison run, the figures read against the design's
anti-goals (§4; Task 6), Suhayb's verdicts of 26 Nov and “For Suhayb's judgement”.

### The trial in brief (25 Nov, brainstorm)

Folder **`plan5-trial-20261125-212843\`** (`results.md`, `results.json`, `scripts\`, `crops\`; `notes\` holds the LuxCore research,
`luxcore-research.md`, and the dot diagnosis of Plan 4's run `20261125-024031`). In git: the research as
`docs/audit/2026-11-25-luxcore-noise-tools.md` and, in `docs/audit/luxcore-noise-tools/`, the trial's scripts and the diagnosis
scripts, among them `sharpness_check.py` (one film, three pipelines: the raw film, OIDN's default and OIDN at `sharpness` 0, to
show the blend). Suhayb sees white dots when he zooms on sofas,
walls and window frames. On walls, at night and in Modern Flat by day they are single-pixel fireflies in the raw indirect diffuse
light; the denoiser cuts each about tenfold but LuxCore 2.10.1's `INTEL_OIDN` plugin blends `sharpness` (default **0.1**) of the
raw, un-denoised pixel back (`out = denoised + sharpness × (raw − denoised)`), which leaves it more than 16 codes over its
neighbours. The trial rendered Example7 and Modern Flat, day and night, with renderer 0.5.0 run through its own Python with
patched settings (Standard; two seeds, 11 and 12; 26 renders, 10.6 min of GPU): A today (`sharpness` 0.1), B `sharpness` 0, C
`sharpness` 0 plus early adaptive sampling, R the reference (B at 8 × the samples, seed 21). Dots more than 16 codes above the
median of their 5 × 5 neighbourhood, mean of the two seeds:

| Case | Whole frame, A → B | Light flat surfaces, A → B | Sofa box, A → B | Light, B over A |
| --- | --- | --- | --- | --- |
| `example7` | 13,248 → 9,919 | 1,584 → 1 | 697 → 610 | 0.9999 |
| `example7-night` | 15,808 → 4,516 | 6,102 → 20 | 466 → 128 | 0.9980, 0.9986 |
| `modern-flat` | 28,458 → 6,680 | 13,891 → 7 | 3,364 → 1,706 | 0.9998, 0.9995 |
| `modern-flat-night` | 17,010 → 9,134 | 2,168 → 3 | 6,503 → 5,380 | 0.9996, 1.0000 |

What stays with `sharpness` 0 is at the 8 × reference's level (4,670 and 7,244 on `example7-night` and `modern-flat`): thin bright
edges, folds and weave, which the dot rule also counts. Fabric detail improves (the correlation of textured sofa patches with the
reference rises from 0.78 and 0.82 to 0.97 and 0.95), blotchiness in smooth areas, the light and the render time do not move, and C
adds nothing over B. So the setting is the whole fix: `render.denoiseSharpness` 0.0.

### What Plan 5 changes (Tasks 1 to 4)

- `render.denoiseSharpness` **0.0** in `config/tunables.json`, set on the OIDN pipeline of a job that denoises, GPU and CPU alike;
  previews (never denoised) and a job that does not denoise get no `sharpness` property and look as in 0.5.0, and a stopped job's
  image never passes through the step (the raw film, R17) (UC-20, AC-20-1).
- Lamp planning asks Stop between its steps, and an error in it costs the glow, not the render (AC-07-1, TH-05, AC-11-4).
- A mesh a source sits on glows as its bulb only when its bounding radius is at most `lamps.bulbMeshRadiusFactor` (**3.5**) times
  the light's `radius_m` (AC-11-4; `docs/audit/plan5/bulb_mesh_sizes.py` measures it).
- `compare.py --summary` reports `dots` per case (`frame16`, `frame32`, `lightFlat16`) and, with `--previous`, `againstPrevious`
  (the mean luminance and the emitter pixels over the previous run's) (UC-41).

### The comparison run (Task 5, 26 Nov)

Runs: comparison **`20261126-005636`** (14 cases, Standard, 1024 × 768; each lamp case also rendered with the glow off in
`gpu-noglow\`; `summary-first.json` inside, the summary against `--previous`), calibration **`20261126-004750-calibration`** (20
homes, the four lamp homes twice), and the look pages in `20261126-005636\look\` (`look_pages.py RUN --previous PREV --also
CALIB_RUN`, exit 0, nothing skipped). The previous run (PREV) is Plan 4's **`20261125-024031`** (renderer 0.5.0), its calibration
`20261125-023213-calibration`. The scenes are Plan 4's, the exporter being untouched: each case's package differs from Plan 4's only
by `source.exportedAt` and, for the six Example7 cases, by the random object, light and room ids the exporter gives that home
(the `.glb` is the same size, 181,821,836 bytes for `example7`).

- **`ComparisonWinTest` exited 1** (the Windows test run: 15 tests, 1 failure): `rent-A9`'s registered home hash no longer matches
  the file on disk (the home file changed on 24 Nov; the hash check is a failing assertion, not a skip). The other 13 cases
  exported; `rent-A9` was given its 23 Nov package by hand (`scene.sh3d_render.json` and `scene.glb` byte for byte as in Plan 4's
  folder, `case.json` from the main checkout's), as the decisions row of 25 Nov says (Suhayb: “Keep comparing the 23 Nov version”).
  The test needs a new registration of that home to pass: not done, by that decision.
- Times: `windows_test.sh` calibration export 13 s, `compare.py --calibration` 400 s, the comparison export 67 s, `compare.py`
  456 s (every render exit 0, no case notes), `--summary` 29 s.
- The installed renderer's checks before the run (26 Nov): `win_e2e.py` ok (hello 1.74 s, largest frame gap 0.9 s, stop 1.17 s,
  every check true), `m3_check.py` ok (no problems), `m3_check.py --golden` ok (no problems).

### The light (spec §4: each case's mean luminance within 0.99 to 1.01 of Plan 4's)

`againstPrevious` of the summary: the mean Rec. 709 luma of the GPU job's `final.npz` over the previous job's. **All 14 cases pass:
0.9982 (`example7-low-sun`) to 1.0014 (`alps-hotel-lamps-night`).** The same table has the emitter pixels (next section) and each
case's render time (`done.times.render_s`: the preset's halts apply, so the time moves with the samples the GPU reaches; 0.99 to 1.11
times Plan 4's, the largest on `example7-lamps-night`, 23.1 s against 20.9 s, and no case over 24 s).

| Case | Mean luminance, new over Plan 4 | Emitter pixels, new over Plan 4 | Render s, Plan 4 → new |
| --- | --- | --- | --- |
| `alps-hotel` | 1.0000 | 1.0000 | 6.8 → 7.0 |
| `alps-hotel-lamps-night` | 1.0014 | none in view | 15.4 → 15.5 |
| `example7` | 1.0001 | 1.0006 | 10.7 → 11.7 |
| `example7-dusk` | 1.0008 | 1.0007 | 11.7 → 11.8 |
| `example7-lamps-day` | 1.0005 | 1.0044 | 11.9 → 12.0 |
| `example7-lamps-night` | 0.9994 | 0.9985 | 20.9 → 23.1 |
| `example7-low-sun` | 0.9982 | 0.9971 | 10.9 → 11.8 |
| `example7-night` | 0.9989 | 0.9979 | 19.2 → 21.2 |
| `modern-flat` | 0.9995 | 0.9997 | 10.7 → 10.9 |
| `modern-flat-ceiling-off` | 0.9998 | 1.0007 | 11.0 → 11.5 |
| `modern-flat-night` | 0.9999 | 1.0002 | 21.9 → 22.1 |
| `modern-flat-night-ceiling-off` | 0.9998 | 1.0009 | 22.0 → 22.3 |
| `rent-A9` | 1.0002 | none in view | 22.3 → 22.8 |
| `tiny-flat-35m2` | 1.0001 | 0.9989 | 12.6 → 12.4 |

### The bright points (spec §4: emitter pixels at least 0.90 of Plan 4's)

The emitter pixels are those where the new job's own `measure.npz` emission luma is above 0 (`compare.against_previous`).
Most of them are the sky: on `example7` by day 96 % of the emitter radiance is in sky-picture pixels, and `alps-hotel` has
193,872 emitter pixels. So the ratio guards the bright points only where the emitters are lamps, and the guard rests on the two
Example7 lamp cases, the four calibration homes below and the verdicts.
**Every measurable ratio passes: 0.9971 (`example7-low-sun`) to 1.0044 (`example7-lamps-day`).** Two cases give no ratio, and a
missing ratio is not a pass, so the reason is recorded: in `alps-hotel-lamps-night` and in `rent-A9` the `emission` layer of
`measure.npz` is 0 everywhere, in both runs. `alps-hotel-lamps-night` is the case Plan 4 found with no glowing pixel in view (its
three pendants' bulbs sit above the shades' rims, “For Suhayb's judgement” of Plan 4), and `rent-A9` shows no emitter either; the
bar is empty for them, and their light is the mean luminance above (1.0014 and 1.0002). Those two cases cannot show a bright point
lost or kept.

The four calibration lamp homes (ruling R1 of the coordinator: `docs/audit/plan5/calib_emitters.py`, which calls
`compare.against_previous` on `<home>\gpu\` of the calibration run against the previous calibration run; read only):

| Lamp home | Emitter pixels, new over Plan 4 | Mean luminance, new over Plan 4 | Glow on over glow off at the lamp patches (TH-50, bar 0.95 to 1.05; Plan 4 in brackets) |
| --- | --- | --- | --- |
| `calib-lamp-bare` | 1.0228 | 1.0185 | ceiling 1.0014 (1.0234), wall 0.9987 (0.9983) |
| `calib-lamp-glass` | 1.0115 | 1.0061 | floor 1.0046 (1.0120), wall 0.9936 (1.0004) |
| `calib-lamp-glass-opaque` | 1.0021 | 1.0011 | ceiling 1.0102 (1.0087), wall 1.0435 (1.0113) |
| `calib-lamp-shade` | 1.0004 | 1.0003 | ceiling 1.0002 (1.0056), wall 1.0005 (1.0003) |

All four pass the 0.90 bar and all eight lamp rows stay within TH-50; the closest to its bar is the opaque-glass home's wall, 1.0435
(Plan 4 1.0113), which is a glow-on render against a separate glow-off render, so it carries render noise. `calib-lamp-bare`'s
mean luminance, 1.0185, is outside 0.99 to 1.01, but the light bar is for each comparison case, not for the calibration homes:
its bulb pixels carry the figure (emitters 1.0228) and its room light ratio at the lamp patches passes TH-50 (1.0014 and 0.9987).

### The marks (spec §4: no new entry in `failed`; the accepted misses not moved past by more than noise)

`failed` of `summary-first.json` holds the **same 13 marks** as Plan 4's own summary (`compare.py --summary PREV`): no mark newly
failed, none newly passed. They are the 13 Suhayb accepted on 25 Nov (“For Suhayb's judgement” of Plan 4). Spec §4 sets no number for
“noise”, so the readings used here, which are the coordinator's, for Suhayb to call: a value is within noise when it moved toward
its bar or stayed, or moved further past it by no more than the same mark's own accepted movement between Plan 3's run and
Plan 4's. Those movements are TM5 on `example7` 1.29 to 1.21 (6.2 %), band (b) 33.7 to 33.5 and 71.3 to 70.8 per cent, and `cw1`
on `tiny-flat-35m2` 0.70 to 0.71 (about +0.01: the 23 Nov column of Plan 4's table above, re-run with Plan 4's code). TM5 is a low
percentile of the 8-bit image and moves in steps of about 0.07 code. `cw1:example7-lamps-day` alone has no earlier move (the case
is new in Plan 4), so its reading (the coordinator's ruling R7c: for a mark with no earlier move, the spread of the same mark's moves
on the other day cases of this run) is that spread. Stated exactly: its move, like for like, is +0.0030 (+0.0032 against the accepted
0.252). The other seven day cases' `cw1` moved from Plan 4's run to this one by −0.0081 (`example7-low-sun`) to +0.0008
(`example7-dusk`): `alps-hotel` −0.0003, `example7` −0.0029, `example7-dusk` +0.0008, `example7-low-sun` −0.0081, `modern-flat`
−0.0072, `modern-flat-ceiling-off` −0.0050 and `tiny-flat-35m2` −0.0017. The +0.0030 lies within the size of those moves (the largest
is −0.0081) but above their signed range: six of the seven moved down, and +0.0030 is about four times the largest upward move
(+0.0008, `example7-dusk`).
`cw1:tiny-flat-35m2` moved −0.0017 like for like (+0.0004 against the rounded accepted 0.71), well inside its own +0.01.

| Mark | Bar | Accepted 25 Nov | Plan 4's run | New | New against Plan 4's run | New against accepted | Direction (against accepted) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `whiteWall:alps-hotel` | [180, 225] | 231.6 | 231.6 | 231.6 | +0.0004 | -0.016 (-0.0 %) | unchanged |
| `b:example7-night` | [0.35, 0.7] | 33.5 % | 33.5 % | 33.3 % | -0.18 points | -0.17 points (-0.5 %) | further past |
| `b:modern-flat-night` | [0.35, 0.7] | 70.8 % | 70.8 % | 70.7 % | -0.08 points | -0.11 points (-0.2 %) | toward the bar |
| `tm5:example7` | [2, 25] | 1.21 | 1.21 | 1.14 | -0.068 | -0.066 (-5.4 %) | further past |
| `tm5:example7-night` | [2, 25] | 0.93 | 0.93 | 1.14 | +0.213 | +0.210 (+22.6 %) | toward the bar |
| `tm5:example7-lamps-night` | [2, 25] | 1.35 | 1.35 | 1.43 | +0.072 | +0.075 (+5.6 %) | toward the bar |
| `cw1:alps-hotel` | at most 0.25 | 1.460 | 1.459 | 1.459 | -0.0003 | -0.001 (-0.1 %) | toward the bar |
| `cw1:example7-dusk` | at most 0.25 | 0.400 | 0.397 | 0.398 | +0.0008 | -0.002 (-0.6 %) | toward the bar |
| `cw1:example7-low-sun` | at most 0.25 | 0.300 | 0.302 | 0.294 | -0.0081 | -0.006 (-1.9 %) | toward the bar |
| `cw1:modern-flat` | at most 0.25 | 1.660 | 1.656 | 1.649 | -0.0072 | -0.011 (-0.7 %) | toward the bar |
| `cw1:modern-flat-ceiling-off` | at most 0.25 | 2.600 | 2.605 | 2.600 | -0.0050 | -0.000 (-0.0 %) | toward the bar |
| `cw1:tiny-flat-35m2` | at most 0.25 | 0.710 | 0.712 | 0.710 | -0.0017 | +0.000 (+0.1 %) | further past |
| `cw1:example7-lamps-day` | at most 0.25 | 0.252 | 0.252 | 0.255 | +0.0030 | +0.003 (+1.3 %) | further past |

Nine of the 13 moved toward their bars or not at all, four moved a little further past their accepted values (band (b) on
`example7-night` 0.17 points, TM5 on `example7` 0.066 code, the `cw1` marks on `tiny-flat-35m2` +0.0004 and on
`example7-lamps-day` +0.0032, which like for like against Plan 4's run are −0.0017 and +0.0030): the largest relative move past is
5.4 %, under TM5's accepted 6.2 %. **All 13 are within noise, by the readings above**, the one that rests on the spread alone
being `cw1:example7-lamps-day`. TM5's movement between the two runs on all 14 cases runs from −0.07 to +0.68 code, mostly upward
(`alps-hotel-lamps-night` +0.68, `modern-flat` +0.28); the moves of 0.07 to 0.21 code on the three accepted TM5 marks are judged
within that spread, which is a judgement and not a measured noise level.

- **Every `noise:<case>` mark passes (14 of 14).** The 11 day and night cases against Plan 4's run and the three lamp cases
  against their own glow-off render: grain 0 and speckles 0 in every case (Plan 4's, for the 11: grain up to 3.1e-3 on
  `modern-flat-night-ceiling-off`, speckles up to 152 on `example7-night`; the three lamp cases' grain in Plan 4 was up to 7.0e-3,
  `alps-hotel-lamps-night` 6.96e-3), against limits of 3.0e-5 to 3.5e-3 and 10 to 177. The other marks that pass: `nightW:*` (the
  six night cases, 1.5e-7 to 5.9e-6 against the bar 0.005), `wallB:` on `example7` −4.5, `example7-low-sun` −2.8 and
  `example7-dusk` −6.6 (minimum −8); `nightGrainOverDay` is null (every case's grain is 0, so there is no day grain to divide by).
- **The m3 figures pass their bars** (the installed 0.6.0 on the RTX 3070 Ti, 26 Nov):

  | Bar | Figure |
  | --- | --- |
  | [TH-04] largest frame gap 1 s | 0.9 s (`win_e2e.py`, long render; 0.87 s the short one), 0.786 s (`m3_check.py`) |
  | [TH-05] Stop to finished 2 s | 1.17 s (`win_e2e.py`), 0.693 s (`m3_check.py`) |
  | VRAM returns (`checks.vramReturnToleranceMB` 100 within 3 s) | e2e 6,836 MB before, 7,525 peak, 6,624 after; m3 1,477 after hello, 2,801 peak, 1,504 after Stop (delta 27 MB) |
  | `load_s` at most `checks.sceneLoadMax_s` (10 s), `--golden` | Example7 7.14 s, Modern Flat 5.80 s, Tiny Flat 3.66 s, Alps Hotel 6.62 s |
  | The second render reuses the scene (AC-40-2) | `sceneReused` true on all four, first frame 4.07 to 6.47 s (bar 10 s) |
  | Speckles and grain of the first golden renders | 0 and 0 on all four (Plan 4: 0, 9, 1, 0 and 2.3e-5, 2.0e-3, 1.2e-4, 0) |

  Also from `m3_check.py`: warm hello 0.863 s, the dialog's device line 0.883 s, first frame 10.8 s, crash detection 0.194 s, the
  out-of-memory case `out-of-core` with the job `DONE` and the next render `DONE`.

### The dots (Task 6, Step 4: per case, new against Plan 4)

`dots` of the summary: the pixels of the GPU image more than 16 (`frame16`) and more than 32 (`frame32`) codes above the median of
their 5 × 5 neighbourhood, and the 16-code ones on the light flat surfaces of the case's albedo (`lightFlat16`, the figure of the
proposed [AC-20-5] and [TH-53] in `docs/requirements/review.md` §7). Plan 4's figures are `compare.py --summary PREV`, read again
with today's definition. In the trial the light flat dots fell by 99.7 to 99.95 % on its four cases.

| Case | Whole frame > 16 codes | Whole frame > 32 codes | Light flat surfaces > 16 codes |
| --- | --- | --- | --- |
| `alps-hotel` | 17,201 → 16,936 (-1.5 %) | 6,575 → 6,481 (-1.4 %) | 113 → 100 (-11.5 %) |
| `alps-hotel-lamps-night` | 40,452 → 2,315 (-94.3 %) | 13,453 → 456 (-96.6 %) | 3,613 → 36 (-99.0 %) |
| `example7` | 14,071 → 9,925 (-29.5 %) | 3,797 → 3,524 (-7.2 %) | 2,164 → 3 (-99.9 %) |
| `example7-dusk` | 13,629 → 10,685 (-21.6 %) | 3,965 → 3,746 (-5.5 %) | 1,239 → 1 (-99.9 %) |
| `example7-lamps-day` | 9,813 → 3,282 (-66.6 %) | 1,612 → 1,273 (-21.0 %) | 4,568 → 0 (-100 %) |
| `example7-lamps-night` | 16,500 → 2,026 (-87.7 %) | 7,107 → 643 (-91.0 %) | 11,855 → 12 (-99.9 %) |
| `example7-low-sun` | 14,218 → 10,564 (-25.7 %) | 3,883 → 3,624 (-6.7 %) | 1,701 → 1 (-99.9 %) |
| `example7-night` | 15,683 → 4,532 (-71.1 %) | 6,055 → 1,216 (-79.9 %) | 5,856 → 11 (-99.8 %) |
| `modern-flat` | 28,372 → 6,763 (-76.2 %) | 6,922 → 2,487 (-64.1 %) | 13,701 → 11 (-99.9 %) |
| `modern-flat-ceiling-off` | 32,262 → 5,991 (-81.4 %) | 7,781 → 2,226 (-71.4 %) | 17,412 → 10 (-99.9 %) |
| `modern-flat-night` | 16,709 → 8,813 (-47.3 %) | 2,703 → 1,816 (-32.8 %) | 1,969 → 0 (-100 %) |
| `modern-flat-night-ceiling-off` | 23,475 → 11,582 (-50.7 %) | 5,524 → 2,238 (-59.5 %) | 8,223 → 1 (-100 %) |
| `rent-A9` | 7,210 → 3,519 (-51.2 %) | 1,504 → 1,234 (-18.0 %) | 912 → 0 (-100 %) |
| `tiny-flat-35m2` | 28,981 → 4,043 (-86.0 %) | 5,057 → 1,799 (-64.4 %) | 11,997 → 109 (-99.1 %) |

- **The light flat dots fall as in the trial on 13 of 14 cases:** 99.0 to 100 % (the trial's 99.7 to 99.95 %): 12 of the 14 now have
  at most 36 (0 to 36), `tiny-flat-35m2` has 109. **`alps-hotel` does not fall: 113 → 100 (−11.5 %), and its whole frame 17,201 →
  16,936 (−1.5 %)**, where every other case falls by a fifth or more. Not a stop (the verdicts judge it). Crops, not in git, in
  `C:\Users\Suhayb\AppData\Local\Sunroom\compare\20261126-005636\plan5-crops\`: `task6-crop-alps-hotel-prev-new.png` (the
  densest 128 × 96 px tile of the 100 dots at 5 ×, Plan 4 left, new right) and the whole frames
  `task6-frames-alps-hotel-prev-new.png` (half size, same order). They show why: the grain on the wall is gone in the new crop, and
  in the densest tile (78 of the 100 dots) what is left sits along the edge of a wall's shadow and of a thin bright strip across
  it, where the albedo is flat and the picture has a real edge. `tiny-flat-35m2` (`task6-crop-tiny-flat-35m2-prev-new.png` and
  `task6-frames-tiny-flat-35m2-prev-new.png`; 66 of its 109 in the densest tile): the speckle over the table top and the vase is
  gone, no grain shows in the crop, and a thin bright strip runs along the table edge. Only those densest tiles were looked at.
- **The proposed [TH-53] (at most 100) is met by 13 of 14 cases, `alps-hotel` exactly (100, no margin: 101 would fail), and
  missed by `tiny-flat-35m2` (109).** Alps Hotel's 113 in Plan 4's run would have failed it, so the bar tells its before from its
  after, by 13 dots. The trial's four cases had 1 to 20; the bar was five times the worst of them. The proposal is Suhayb's to
  take or not and nothing marks it (`checks` has no entry); the figure and the reason are in review.md §7.
- The whole frame at 16 codes falls on every case (−1.5 % to −94.3 %) and at 32 codes on every case too (−1.4 % to −96.6 %): what
  stays is the thin edges, folds and weave of the trial's 8 × reference.
- `rent-A9` (Suhayb's own home): 7,210 → 3,519 on the whole frame, 912 → 0 on the light flat surfaces; light 1.0002.

### Verdicts (Task 8, 26 Nov)

Suhayb judged the nine rules Plan 5 can move, at full size, on `20261126-005636\look\` (`look_pages.py RUN --previous 20261125-024031
--also 20261126-004750-calibration`; the GPU before column is Plan 4's run, renderer 0.5.0), each as “GPU new against GPU before”
with the Pass and Fail words of `docs/look-rules.md`; `verdicts.json` is in the run folder. **All nine Pass, so no plan step for
a fail applies (no stop, no IQ3 item for the backlog, no fix round) and the branch's code stands as it is.**

| Rule | Page | Verdict |
| --- | --- | --- |
| IQ2 Fireflies (bright dots) | `6-quality` | **Pass** |
| IQ1 Noise | `6-quality` | **Pass** |
| IQ3 Denoiser blotches and smeared detail | `6-quality` | **Pass** (it failed on 23 Nov) |
| MT9 Sheer curtains and fabrics | `4-materials` | **Pass** |
| MT11 Textures: no painted-in light, believable scale | `4-materials` | **Pass** |
| MT5 Roughness: highlight size and reflection sharpness | `4-materials` | **Pass** |
| TM3 Path to white | `2-tone` | **Pass** |
| EX5 Night interior: pools of light and dark falloff | `3-exposure` | **Pass**, after a finding (below) |
| MT10 Lamps and lampshades | `4-materials` | **Pass**, after a finding (below) |

His answers do not name a case, so the dots that remain on `alps-hotel` (100) and `tiny-flat-35m2` (109) were not singled out; their
figures are in “The dots” above and in “For Suhayb's judgement” below. IQ3 passing means the backlog needs no IQ3 item and none of the
next tools of the research (PhotonGI's indirect cache, a firefly pre-filter before the denoiser) is taken up.

**Two findings he made while answering, and what he chose** (his words in `verdicts.json`, `note`):

| Rule | His finding | Answer given | His choice |
| --- | --- | --- | --- |
| EX5 | “lamps are not lit in Example7 at dusk: the lamp-lit right wall and doorway GPU renders” | Not new in Plan 5: the dusk frames of 0.6.0 and 0.5.0 match (mean light 1.0008 over Plan 4's, the table above, and a whole-frame check of the two dusk frames). The likely causes are the bright dusk sky through the windows, the automatic exposure and the glow at a quarter of its planned brightness | “Backlog it” |
| MT10 | “Example7 lamps by day: hanging light (inside glass) and Example7 lamps by day: right wall uplight (glass plus opaque) are not lit or too dim in today and before” | Not from Plan 5: the glow shows at about a quarter of its planned brightness since Plan 4 (`archglass` stops a camera ray on a quarter of its samples), faint by day, and it reads the same in the before column | “Add to that backlog item” (“A frosted glow, and a glow at full planned brightness”) |

Each rule was then asked again with the finding set aside: EX5 on the night cases, MT10 as “did Plan 5 change any lamp against Plan 4”,
and both passed. Both findings are in the backlog's item on the glow (`docs/superpowers/plans/2026-11-22-phase2-plan3-backlog.md`).

**A stale label on the pages while the verdicts were asked.** The GPU before column's caption read “23 Nov (renderer 0.4.0), today's
curve”, a caption hard-coded in `look_pages.py` that named the 23 Nov render whatever `--previous` was given; the image in the column is
Plan 4's 25 Nov render (renderer 0.5.0). It was found in the EX5 round. The question text he answered named the right run and
renderer, so the images he judged were the right ones; only the caption was wrong. Fixed in eb06742: `look_pages.py` names the
previous run by its folder's date, and by its renderer when `--previous-renderer VERSION` is given (no run records its renderer
version, so the rebuilt pages were given `--previous-renderer 0.5.0` by hand); the pages of `20261126-005636\look\` were rebuilt, now
“25 Nov (renderer 0.5.0), today's curve” (24 captions on `6-quality.html`, none with 23 Nov), and `verdicts.json` and `plan5-crops\`
were not touched. `docs/look-rules.md` said the same of the 23 Nov render in its “other columns” note; it now says “the previous run's
render”.

**Rulings made while executing** (the coordinator's; each by content):
- The calibration lamp homes' emitter pixels were measured against Plan 4's with the same definition as Task 4's (a small script,
  `docs/audit/plan5/calib_emitters.py`, calling `compare.against_previous`), because `--summary --previous` does not read
  calibration runs.
- `rent-A9` was given its 23 Nov package by hand (Plan 4's procedure), by Suhayb's 25 Nov answer.
- No ratio for `alps-hotel-lamps-night` and `rent-A9` (no emitter pixel in either run) is not a stop: the bar has no pixels to protect
  there, and the other lamp cases and the four calibration lamp homes cover it.
- “Within noise” for the 13 accepted marks: toward the bar, or past it by no more than that mark's own Plan 3 to Plan 4 move (TM5 on
  `example7`, 0.066 code, one quantisation step, is within); for `cw1:example7-lamps-day`, which has no earlier move, the spread of
  the same mark's moves on the other day cases of this run. Both readings are his to call (below).
- [TH-53] is proposed at 100 as the plan said, though `tiny-flat-35m2` (109) misses it; the proposal goes to him.
- The caption fix was made on this branch, not deferred, and `--previous-renderer` was accepted as the way to name the renderer.

**Minors the reviews parked** (none moves a figure): an unused probe fixture in Task 1's effect test; in lamp planning, `should_stop`
inside the `try` (it cannot raise) and the per-glow stop checks untested; the factor 3.5 would also let a bulb-kind source's mesh glow
whole if it sat on one of the parts of Alps Hotel's lamps at 2.37 or 3.02 times `radius_m` (none does today; 37 of 37 bulb meshes
unchanged); the dot counter computing its median twice per case (about 0.13 s) and
`against_previous` giving None on a previous render of zero light; `calib_emitters.py` raising `FileNotFoundError` on a missing home;
`look_pages.py`'s date parse accepting a lenient folder name, `--previous .` giving an empty name and `--previous-renderer` without
`--previous` being ignored.

### For Suhayb's judgement

What stays for him to decide or to watch, each with its figures in the sections above.

**To decide**
- **The proposed [TH-53] bar for the workbook: at most 100 dots on light flat surfaces** (`dots[case].lightFlat16`, 1024 × 768,
  Standard; [AC-20-5] and [TH-53] in `docs/requirements/review.md` §7; no `checks` entry, so nothing marks it). 13 of the 14 cases
  meet it; `tiny-flat-35m2` (109) misses it and `alps-hotel` meets it exactly (100; 101 would fail), while its 113 in Plan 4's run
  would have failed. A bar of 150 would pass all 14 with room (the figures over 36 are 100 and 109). Take 100, 150 or neither.
- **The two noise readings that are the coordinator's.** TM5 on `example7` moved from 1.21 to 1.144 (−0.066 code, −5.4 %): counted
  within noise because it is one quantisation step and under the 6.2 % that mark moved between Plan 3 and Plan 4. `cw1` on
  `example7-lamps-day` moved +0.0030 like for like (0.252 to 0.255 against the bar 0.25): inside the size of the other day cases'
  moves (−0.0081 to +0.0008) but above their signed range, about four times the largest upward move. The spec gives no number for
  “noise”. If he reads either as a real move, that accepted mark needs his word again.
- **`ComparisonWinTest` exits 1**, because `rent-A9`'s registered home hash no longer matches its file (the home file changed on
  24 Nov; the hash check is a failing assertion). Register the new version of the home (a new registration, and new SunFlow
  and YafaRay references), or keep comparing the 23 Nov one, as he chose on 25 Nov (the test then stays red and `rent-A9`'s
  package is put in by hand, as in Plans 4 and 5).
- **`--previous-renderer` is typed by hand** until `compare.py` records the renderer version in `report.json` (a backlog item): a
  look-pages run without it names the previous run by its date only.
- **Render times are up to 1.11 times Plan 4's, and no bar covers it.** 0.99 to 1.11 times (the largest `example7-lamps-night`, 23.1 s
  against 20.9 s; no case over 24 s) with the preset's halts; the design's anti-goal says renders must not get slower but gives no
  number. TH-04 and TH-05 hold (frame gap 0.9 s, Stop 1.17 s).

**Things to look at when he uses the renderer**
- **The dots that remain**: the whole frame at 16 codes still counts 2,026 to 16,936 dots. By the trial (its 8 × reference counts about
  as many) and the densest tiles looked at, they are thin edges, folds and weave; Alps Hotel's whole frame hardly moved (17,201 to
  16,936) and 78 of its 100 light-flat dots (the densest tile, the only part looked at) lie along a wall's shadow edge and a thin
  bright strip. He passed IQ1, IQ2 and IQ3.
- **Lamps by day and at dusk may read as unlit or dim** (his two findings, not from Plan 5; 0.5.0 shows them as 0.6.0 does): the glow at
  a quarter of its planned brightness, and the bright dusk sky with the automatic exposure. In the backlog.
- **Dark leather at night may keep a shine speckle.** The trial's render with `sharpness` 0.1 had 466 dots on Example7's night
  sofa, 178 with no diffuse spike and 160 of those with an `INDIRECT_GLOSSY` spike (1 % repeating across seeds); with `sharpness` 0
  the sofa has 128 dots, 20 with no diffuse spike and none with a shine spike, and over the whole frame 880 of the 4,516 dots (of
  the 3,810 with no diffuse spike) carry one. Whether any remains on the sofa at 0.6.0 was not measured. In the backlog.
- **The night clamp** (`render.radianceClampNight` 1,600) still cuts the candle's and the open shade's bulbs to 6 to 9 % of their
  planned radiance; with the denoiser no longer putting fireflies back, a looser clamp is a backlog trial.

**Left for the next plans** (`docs/superpowers/plans/2026-11-22-phase2-plan3-backlog.md`, “Plan 5 update”, “From Plan 5” and “From Plan 4”): the
frosted glow and the glow at full planned brightness, now with his two findings; the night-leather shine speckle; the trial of a
looser night clamp; the LuxCore release that carries `firefly.sigma`; `compare.py` recording the renderer version; bulbs hidden above
Alps Hotel's shades; lamp coverage for inside-glass and bare lamps; `cw1` redefined while the cap stays; the `cw1` diagnosis script;
a GPU repeat render for [TH-50]'s noise. Done in Plan 5 and marked so there: “Reduce bright dots”, the three robustness items of
Plan 4's final review, and “Night grain under Neutral” (grain 0 on all 14 cases of the run). **The branch**
`phase2-plan5-sampling-noise` is not merged; it merges into `main` only with his OK. The installed Windows renderer is 0.6.0, the
plugin 0.3.0.

**Not done by choice**: no firefly filter before or after the denoiser, no more samples or noise halt, no change to a clamp or a
preset, no change to the plugin (0.3.0), the protocol (v1) or the exporter, and the glow's brightness, lamp coverage and `cw1`
stay as Plan 4 left them.

**The suite** (the plan's `$SUITE`: `render-core/tests`, `test_compare.py`, `test_look_pages.py`, `test_lamp_views.py`, with the three known
flaky tests deselected) ran **965 passed, 4 deselected** in 252 s on 26 Nov, after the records above were written: 959 at Task 6, and
six more with the caption fix (eb06742); nothing since changed code.

## Plan 6: lamps that read as lit

Dates: 26–27 Nov 2026. Design: `docs/superpowers/specs/2026-11-26-phase2-plan6-lamps-lit-design.md` (approved by Suhayb on 26 Nov); plan:
`docs/superpowers/plans/2026-11-26-phase2-plan6-lamps-lit.md` (approved 27 Nov). Code: branch `phase2-plan6-lamps-lit` (a worktree; it
merges into `main` only with Suhayb's OK). Renderer **0.7.0** (LuxCore 2.10.1, OptiX, the RTX 3070 Ti, driver 621.01), installed from the
branch on 27 Nov (`render-core/tools/install_windows.sh`); the plugin stays 0.3.0, `MIN_RENDERER` stays “0.3.0”, the protocol (v1), the
exporter and the schema are untouched. Every folder named lies under `%LOCALAPPDATA%\Sunroom\compare\`; the images are not in git. This
section holds the design's evidence in brief, what Plan 6 changes, the runs of 27 Nov, the figures read against the design's bars (spec
§4, §8; Task 11), the one stop and Suhayb's answer, his verdicts on the round (spec §6.9; all fourteen Pass), the controller's rulings
and what stays for him.

### The design's evidence in brief (26 Nov)

Three measurements, throwaway scripts (kept in `docs/audit/lamps-lit/`), the installed renderer 0.6.0 patched at runtime, Standard,
1024 × 768, `--measure`.

- **The glass spike** (`plan6-stopglass-20261126-173947\`, 5.8 GB; `measures.json`, per case `glows.json`; report
  `docs/audit/lamps-lit/stop-glass-report.md`, scripts in `stop-glass/`). Why a quarter: lamp glass is `archglass`, which per ray picks
  transmit or reflect with `threshold = clamp(trans / (refl + trans), 0.25, 0.75)`, and a ray that passes never hits the glass, so the
  camera-only emission is added on about 25 % of the samples: 0.22–0.25 of plan, and at night the variance clamp drags those on/off
  pixels down (bulbs at 7–9 % of plan). **Stop-glass** (glass at IOR 1 with `kr` 0, so it bends and reflects nothing but stops every
  camera ray, plus `transparency.shadow` so shadow rays pass as they pass archglass): every glow at **0.993–1.005 of plan** with the
  clamp or without it (3.9–4.0 × today on single glass, 11–13 × on bulbs), the room's light within ±0.8 % of glow-off (a second seed's
  noise ±0.6 %), every [TH-50] patch within ±5 % (`calib-lamp-bare`'s ceiling 1.051 over 5 seeds, 1.067 today), render time unchanged. Its
  costs: a glow behind another glowing glass disappears (Example7's hanging light has a glass bulb inside its glowing shade; V2i, the
  specular bounce for inner glows only, brings it back at +0.3–1.4 % room light, V2b on every glow at +1.0–4 %); glass loses its
  reflections; the hanging shade stays faint by day (planned luminance 45.8, the uplight's 539).
- **The dusk wall by source** (`plan6-dusk-groups-20261126-173417\`; report `docs/audit/lamps-lit/dusk-groups-report.md`, scripts in
  `dusk-groups/`). `example7-dusk` (sun 3.87°, ceiling lights on) in one light group per family (the groups sum to the film to 1.7e-7). On
  the plain right wall the sky picture gave **94.4 %**, the ceiling lights 4.4 %, the point lamps 1.2 %, the sun 0.004 %: the lamps sat
  4.1 EV below the sky and lifted the wall by 4 display codes. The sky picture is byte for byte the day's, at the same gain 24281.
- **The sky by elevation** (`docs/audit/lamps-lit/sky-by-elevation/sky2_elev.py`; `docs/audit/2026-11-26-luxcore-lamp-tools.md`): a white
  plane under `sky2` alone (turbidity 6), relative to 45°: 30° 0.860, 15° 0.605, 5° 0.318, 3.87° 0.271, 2° 0.179, 0.5° 0.103, 0°
  0.0835, flat below. The picture's gain was calibrated at 45° and applied unchanged at every elevation while `sun.enabled`, so a picture
  home had a day-bright sky down to TH-11 (−4.3°) and then a cliff.

### What Plan 6 changes (Tasks 1 to 8)

- Glowing lamp glass is stop-glass; f, the glass's shadow transmission, is worked out per glow in planning; sphere bulbs are stop-glass,
  glass bulb meshes are stop-glass with what they pass today, opaque bulb meshes keep their own material plus the glow; a glow seen only
  through another glow of its lamp is an inner glow, seen after a specular bounce; `checks.glowPlannedMin` 0.95 and `glowPlannedMax` 1.05
  ([TH-54], proposed until the workbook carries it) (AC-11-4, TH-50, TH-54; `cfb461c` to `a339d6b`).
- The sky by elevation: two tables in `config/tunables.json`, k(e) (LuxCore's `sky2` measured at 0° to 90°, relative to 45°; 28 rows) and
  t(e) (USNO Circular 171's clear-sky illuminance at 0° to −6° over its value at 0°); by day a sky picture's gain is `texture.gain` × k(e)
  × t(e), `sky2` gets a `gain` of t(e) below the horizon only, the sun flag (not the elevation) still decides day or night, and the
  windows' painted sky is dimmed by t(e) below the horizon, recorded in `final.npz` as `sky_paint_factor` (AC-12-3, TH-11; `7bbfcef` to
  `1e7e21e`). Renderer 0.7.0, contract and protocol notes (`d1c5c94`).
- `example7-twilight`, the sun 2° below the horizon with the ceiling light on, with its crops; `compare.against_previous` gains `room`
  (the light over the pixels neither run's emission covers) (UC-41; `5437473`, `2cb9504`). Twilight keeps the day clamp (`67cd124`).
  `docs/audit/lamps-lit/glow_at_plan.py` measures [TH-54] (`8ff8fb7`).

### The runs (27 Nov)

Runs: comparison **`20261127-041543\`** (15 cases, Standard, 1024 × 768; each lamp case also with the glow off in `gpu-noglow\`; Tiny Flat
too; `summary-first.json` inside, the summary against `--previous 20261126-005636`), calibration **`20261127-035856-calibration\`** (89
rows, the four lamp homes twice), the look pages in `20261127-041543\look\` (`look_pages.py RUN --previous 20261126-005636
--previous-renderer 0.6.0 --also CALIB_RUN`, exit 0, nothing skipped), and, in the run folder, the extra renders `step\above\` (sun at
−4.2°, on), `step\below\` (−4.4°, off), `groups\dusk\` and `groups\twilight\` (light groups), and `plan6-frames\` (the whole frames the Step 4 stop and the step at TH-11 point to).
The previous run (PREV) is Plan 5's
**`20261126-005636`** (renderer 0.6.0), its calibration `20261126-004750-calibration`. Other folders: the clamp trial
`clean-plan6-clamp-20261127-043138\`, and the 5-seed renders `plan6-seeds-20261127-044922\` (1.6 GB; delete after the merge).

- **Installed renderer** (27 Nov): hello `renderer 0.7.0`, protocol 1, luxcore 2.10.1, RTX 3070 Ti (8,191 MB, driver 621.01), OptiX true,
  notes none; pre-warm 1.05 s and 0.74 s.
- **`win_e2e.py` ok, every check true:** hello 0.87 s (TH-02 5 s); short render first frame 2.44 s, 17 samples; long render first frame
  2.73 s, **largest frame gap 0.83 s (TH-04 1 s)**; **Stop to finished 0.81 s (TH-05 2 s)**; VRAM idle 1,685 MB, peak 2,730 MB, 3 s after
  Stop 1,681 MB (delta −4 MB, bar 100 MB).
- **`m3_check.py` ok, no problems** (RendererClientWinTest 7/7, GpuPhotoWinTest 8/8, OutOfMemoryWinTest 1/1): **largest frame gap 0.742 s
  (TH-04 1 s)**, first frame 10.51 s (load 6.26 s), total 19.99 s, 73 samples, VRAM peak 3,038 MB; warm hello 0.778 s, Stop to finished
  0.715 s, VRAM after hello 1,696 MB and after Stop 1,696 MB (delta 0); crash detection 0.131 s; out-of-memory `out-of-core` (the job and
  the next render `DONE`, as before).
- **`m3_check.py --golden` ok, no problems** (GoldenRenderWinTest 4/4; every render `done` on the GPU, speckles 0, grain 0.0):

  | Home | `load_s` (bar `checks.sceneLoadMax_s` 10 s) | Render s | Total s | Largest gap s | Samples | Second render: reused, first frame (bar 10 s) |
  | --- | --- | --- | --- | --- | --- | --- |
  | `example7` | 6.47 | 11.92 | 24.18 | 0.846 | 71 | yes, 5.5 s |
  | `modern-flat` | 5.58 | 11.20 | 21.93 | 0.776 | 67 | yes, 4.2 s |
  | `tiny-flat-35m2` | 3.38 | 11.05 | 18.81 | 0.837 | 64 | yes, 4.1 s |
  | `alps-hotel` | 6.68 | 6.19 | 16.56 | 0.799 | 68 | yes, 6.3 s |

- **Comparison:** `ComparisonWinTest` for `example7-twilight` alone (SunFlow 278.5 s, YafaRay 51.1 s; 333 s; its export assertion
  passed), then for every case: exit 1, 16 tests, **1 failure, the known one**: `rent-A9`'s registered home hash no longer matches the file
  (Suhayb, 25 Nov: “Keep comparing the 23 Nov version”); it was given its 23 Nov package by hand (`scene.sh3d_render.json` and `scene.glb`
  byte for byte as in Plan 5's folder, `case.json` from the main checkout's plus the cached YafaRay image). `compare.py`: exit 0, 15
  cases, every case `notes` none, about 8 min. `--summary` exit 1 (it lists 20 failed marks, below).

### Calibration ([TH-50]: glow on over glow off, bar `checks.lampLightChangeMax` 0.05)

`compare.py --calibration`: exit 0, 89 rows, none missed, two left out because SunFlow clips in `calib-mesh-1`'s floor (known). The eight
lamp rows (Plan 5's ratio, `PREV_CALIB`, beside):

| Home | Patch | On | Off | Ratio | Within | Plan 5 |
| --- | --- | ---: | ---: | ---: | --- | ---: |
| `calib-lamp-bare` | ceiling | 0.03533 | 0.03354 | **1.0535** | **no** | 1.001 |
| `calib-lamp-bare` | wall | 0.004733 | 0.004740 | 0.9986 | yes | 0.999 |
| `calib-lamp-glass` | floor | 0.009667 | 0.009528 | 1.0145 | yes | 1.005 |
| `calib-lamp-glass` | wall | 0.002887 | 0.002858 | 1.0101 | yes | 0.994 |
| `calib-lamp-glass-opaque` | ceiling | 0.3096 | 0.3119 | 0.9924 | yes | 1.010 |
| `calib-lamp-glass-opaque` | wall | 0.01867 | 0.01858 | 1.0050 | yes | 1.044 |
| `calib-lamp-shade` | ceiling | 0.3219 | 0.3208 | 1.0033 | yes | 1.000 |
| `calib-lamp-shade` | wall | 0.01989 | 0.01988 | 1.0005 | yes | 1.001 |

Seven of eight within the bar. The eighth, `calib-lamp-bare`'s ceiling (+5.3 %), is the patch the design named (a dim patch, 0.034 against
0.31 on the other homes' ceilings, carried by fireflies). **The 5-seed rule of spec §4 goal 2** (glow on over glow off at the same seed;
the run's own render is the default seed; renderer 0.7.0 on the GPU, 128 samples, night clamp 1,600 as the run's; Task 11A; the seed
renders are in `plan6-seeds-20261127-044922\calib-lamp-bare\V0-s2` to `V1-s5`, made with `render-core/.venv/bin/python
docs/audit/lamps-lit/plan6-seeds/driver.py <that folder> <CALIB_RUN> calib-lamp-bare --variants V0,V1 --seeds 2,3,4,5` and read with `seeds_analyse.py` (both in that git folder):

| Patch | default | seed 2 | seed 3 | seed 4 | seed 5 | Mean (sd) | 0.6.0's mean |
| --- | ---: | ---: | ---: | ---: | ---: | --- | ---: |
| ceiling | 1.0535 | 1.0550 | 1.0297 | 1.0402 | 1.0624 | **1.0482 (0.0130)** | 1.067 |
| wall | 0.9986 | 0.9986 | 1.0002 | 0.9988 | 0.9980 | 0.9989 (0.0008) | 0.999 |

**It passes: the 5-seed mean 1.0482 is within 0.05** (and nearer 1 than 0.6.0's). No 0.6.0 install was needed. The spike's 1.067 for 0.6.0 is
the mean of four seeds (default, 3, 4, 5: 1.000, 1.012, 1.120, 1.138), not five. **The whole frame's `room` light, glow on over glow off**
(`compare.against_previous` on the two jobs, run by `docs/audit/lamps-lit/plan6-seeds/room_ratio.py` (its `room-ratio.json` is in the workspace, not in git); the pixels neither emission covers; bar 0.05): `alps-hotel-lamps-night` 1.0017,
`example7-lamps-day` 0.9999, `example7-lamps-night` 1.0099, `tiny-flat-35m2` 1.0006 (its glow-off render is new, `gpu-noglow\`). All within.

### Every glow at its planned brightness ([TH-54]: bar 0.95 to 1.05)

`glow_at_plan.py RUN --also CALIB_RUN`: per lamp (its glows grouped by the `objectId` of their sources), the glow mask is `EMISSION` of
`gpu\measure.npz` minus that of `gpu-noglow\` above 5 % of the smallest planned luminance with the sky dilated 2 px left out; the core is
the mask eroded 2 px; the ratio is the core's mean `EMISSION` luminance over its outer glow's `lamps.planned_radiance`. n is the job's
samples (`batch.haltspp`) and the reach the variance clamp's cap on one pixel, clamp × (1 + ln n); no seen glow is planned above it.
**Every outer glow and bulb seen passes: 0.993 to 1.013 of plan** (0.6.0: 0.22 to 0.25; the inner glows are not marked, ruling 3); every
mask pixel lies in some unit's footprint.

| Case (n, clamp, reach) | Lamp object, glow | Planned Y | Ratio | Pass |
| --- | --- | ---: | --- | --- |
| `example7-lamps-night` (128, 1,600, 9,363) | light-89f1f12e, g3934 (uplight) | 411.2 | 0.998 | yes |
| | light-b185ec61, g3954 (uplight) | 538.9 | 0.994 | yes |
| | light-88cec9c7, g3956 (the hanging shade) | 45.8 | 1.000 (2-px core 0.936) | yes, ruling 1 |
| | the same lamp, g3959 (inner bulb glass) | 1,132.0 | not marked; peak 0.914 | ruling 3 |
| `example7-lamps-day` (64, 90,000, 464,299) | light-a50a9184, g3934 | 411.2 | 0.999 | yes |
| | light-edc0c87e, g3954 | 538.9 | 0.998 | yes |
| | light-b9365108, g3956 | 45.8 | 1.000 (2-px core 0.938) | yes, ruling 1 |
| | the same lamp, g3959 (inner) | 1,132.0 | not marked; peak 0.922 | ruling 3 |
| `calib-lamp-bare` (128, 1,600, 9,363) | light-75a72d23: b0 / b1 / b2 | 8,414 / 7,392 / 7,572 | 0.993 / 1.002 / 0.998 (plateau) | yes, ruling 2 |
| `calib-lamp-glass` | light-890bd31c, g33 | 1,257.2 | 0.996 (against the matte-black reference `plan6-seeds-20261127-044922\calib-lamp-glass\VP`; plateau 0.768) | yes, ruling 2 |
| `calib-lamp-glass-opaque` | light-57186e68, g31 | 720.8 | 1.000 | yes |
| | the same lamp, g30 (inner) | 678.7 | not marked | ruling 3 |
| `calib-lamp-shade` | light-d892dcb1, b0 | 5,382.3 | 1.013 | yes |

- **`alps-hotel-lamps-night`: no glow in view.** `EMISSION` glow on minus glow off is 0 over the whole frame; its 59 glowing units are 16
  hidden (bulbs in opaque shades) and 43 out of frame. Two are planned above the reach (g4099 12,518, g7963 18,393), both out of frame;
  `example7-lamps-night`'s b0 (23,619) and b13 (65,608) are planned above it too and are not seen (b13 is in frame but unseen): no bulb
  seen is planned above the clamp's reach.
- **Tiny Flat: no bulb mesh in view.** In the case's camera the three bulb meshes (g927, g928, g933, planned 1,729 each) are 1.7–2.0 m behind
  the camera. The same package rendered with a camera aimed at the kitchen pendant (glow off and on, day and night; made by `docs/audit/lamps-lit/plan6-seeds/tiny_views.py`, read with `glow_at_plan.py`; the output JSON, `glow-at-plan-tiny-views.json`, is in the workspace, not in git)
  has the three bulbs in frame and not seen (`EMISSION` identical on and off; they sit inside the opaque fixture). So no bulb-mesh reading
  exists on Tiny Flat; the choice to leave an opaque bulb mesh as it is rests on Task 2's fixture figures (`docs/decisions.md`).
- The 2-px core of the hanging shade misses (0.936 and 0.938, bar 0.95): its median is 1.000, its 4-px core 1.000, its plateau 0.992. See ruling 1.

### Noise (Step 3: [TH-52], `noise:<case>` of `summary-first.json`)

**All 14 pass: grain 0.0 and speckles 0 in every case** against the bars 3e-5 and 10 (the limits are 1.10 × the comparison's figure plus the
allowances 0.00003 and 10, the comparison's figure being 0 and 0 everywhere). Eleven are marked against Plan 5's run, `alps-hotel-lamps-night`,
`example7-lamps-day` and `example7-lamps-night` against their own glow-off renders (the glow, 4 × brighter, adds no speckle or grain). The
twilight case has no Plan 5 render (`summary` note: “not in the previous run: no noise mark”) and is judged by Task 10's figures
(`clean-plan6-clamp-20261127-043138\`, renderer 0.7.0, Standard): at the **day clamp 90,000, which it keeps** speckles 0 and grain 0.0
against the night clamp's 0 and 0.0 (bars 10 and 3e-5): pass; its own grain in the comparison run is 4.4e-6, speckles 0. `nightGrainOverDay`
is null (grain 0 everywhere).

### The clamp in twilight (Task 10; `docs/decisions.md`, 27 Nov)

| Case (k·t, sun) | Clamp | Speckles | Grain | Light lost | Samples | Render s |
| --- | --- | ---: | ---: | --- | ---: | ---: |
| `example7-twilight` (0.0179, −2.04°) | 0 | 0 | 0.0 | - | 85 | 13.06 |
| | 90,000 (day) | 0 | 0.0 | 0.32 % | 74 | 12.11 |
| | 1,600 (night) | 0 | 0.0 | 5.44 % | 75 | 12.06 |
| `example7-dusk` (0.270, +3.87°) | 0 | 0 | 0.0 | - | 65 | 10.52 |
| | 90,000 (day) | 0 | 0.0 | 0.05 % | 73 | 12.11 |
| | 1,600 (night) | 0 | 0.0 | 18.77 % | 72 | 11.55 |

[TH-52]'s rule holds on both (day clamp 0 and 0.0 against 10 and 0.00003). The day clamp's light loss is under `checks.dayClampLightLossMax`
(0.02); the night clamp's is over it on both. So twilight keeps the day clamp and the day samples, and no `render.nightBelowSkyFactor` was added.
Caveat, recorded in the decisions row: the cases are clean at every clamp (the unclamped render included), so the measure shows “no fireflies
seen” in these two views at Standard, not a margin; IQ1 and IQ2 judge the noise by eye.

### The room's light against Plan 5's run, by sky (Step 4)

`againstPrevious.room` of the summary: the ratio of the mean luminance of `final.npz` over the pixels where neither run's emission is above 0
(the glows and the sky seen directly are left out). **Bands:** night cases and physical-sky homes above the horizon 0.99 to 1.01; a
sky-picture case by day between k·t (`sky_factors.sky_factor(sun_elevation_deg(sun), tunables)`, the package's `sun.direction`) and 1 (between
1 and k·t when k·t > 1). The sun flag decides day or night, so a night package's k·t is not applied.

| Case | Sky | Sun | k·t of its elevation | `room` against Plan 5 | Band | Verdict | Render s, Plan 5 → new |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `alps-hotel` | physical | 26.20° | 0.8053 (not applied: `sky2` is the model) | 1.0000 | 0.99 to 1.01 | pass | 7.0 → 6.5 |
| `alps-hotel-lamps-night` | none | off | not applied (night rules) | 1.0028 | 0.99 to 1.01 | pass | 15.5 → 16.0 |
| `example7` | picture | 42.85° | 0.9851 | 0.9958 | 0.9851 to 1.0000 | pass | 11.7 → 13.2 |
| `example7-dusk` | picture | 3.87° | 0.2703 | 0.2781 | 0.2703 to 1.0000 | pass | 11.8 → 11.7 |
| `example7-lamps-day` | picture | 42.85° | 0.9851 | 0.9958 | 0.9851 to 1.0000 | pass | 12.0 → 12.1 |
| `example7-lamps-night` | picture | off | not applied (night rules) | 1.0108 | 0.99 to 1.01 | **outside: stop 1, accepted** | 23.1 → 20.7 |
| `example7-low-sun` | picture | 14.99° | 0.6043 | 0.6298 | 0.6043 to 1.0000 | pass | 11.8 → 11.5 |
| `example7-night` | picture | off | not applied (night rules) | 1.0110 | 0.99 to 1.01 | **outside: stop 1, accepted** | 21.2 → 19.3 |
| `example7-twilight` | picture | −2.04° | 0.0179 | - (no Plan 5 render) | - | note | new → 10.3 |
| `modern-flat` | physical | 15.46° | 0.6137 (not applied: `sky2` is the model) | 1.0013 | 0.99 to 1.01 | pass | 10.9 → 11.1 |
| `modern-flat-ceiling-off` | physical | 15.46° | 0.6137 (not applied: `sky2` is the model) | 1.0001 | 0.99 to 1.01 | pass | 11.5 → 11.3 |
| `modern-flat-night` | none | off | not applied (night rules) | 1.0000 | 0.99 to 1.01 | pass | 22.1 → 22.3 |
| `modern-flat-night-ceiling-off` | none | off | not applied (night rules) | 1.0019 | 0.99 to 1.01 | pass | 22.3 → 22.3 |
| `rent-A9` | none | off | not applied (night rules) | 1.0030 | 0.99 to 1.01 | pass | 22.8 → 22.9 |
| `tiny-flat-35m2` | picture | 51.45° | 1.0256 | 1.0198 | 1.0000 to 1.0256 | pass | 12.4 → 12.1 |

The sky's dimming shows where it should: `example7-dusk` 0.278 (k·t 0.270), `example7-low-sun` 0.630 (0.604), `example7` and
`example7-lamps-day` 0.9958 (0.985) and `tiny-flat-35m2` 1.0198 (1.026), each between k·t and 1; the seven cases the sky's dimming does not
touch (the physical-sky homes by day and the night cases that pass) read 1.0000 to 1.0030. Render times, no bar: 0.90 to 1.13 times Plan 5's (the largest `example7`, 13.2 s
against 11.7 s; no case over 23 s); the m3 figures above (TH-04, `load_s`) pass.

**Stop 1: two night cases are 0.0010 and 0.0008 over the band's top** (`example7-night` 1.0110, `example7-lamps-night` 1.0108). Measured
here for the stop (`t11b/night_room.py`, `night_excess.py` in the task's workspace, not in git): the excess is the glow's. For
`example7-lamps-night` the glow-off render over Plan 5's is **1.0010** and the glow-on over the glow-off render **1.0099** (the same figure the
[TH-50] room check above gives, within its bar 0.05). It is spread over the room, not at the lamps: keeping a ring around every pixel the
emission covers out of the figure leaves it at 1.0099 to 1.0105 on both (rings of 2, 4, 8 and 16 px), and the pixels
between 0.1 and 10 in luminance (93 to 97 % of the light) read 1.008 to 1.012 (the pixels from 10 to 100, 1 % and 7 % of the light, read 1.08 and 1.04). That is the size
of the spike's inner-glow leak (+0.3 to 1.4 % room light, V2i) which the design accepted and [TH-50] bounds; which of the glow's changes carries it
(inner glows after a specular bounce, or the stop-glass's lost reflection spending path vertices) was not separated (`example7-night` has no
glow-off render; its 1.0110 matches the lamp case's). The other night cases are
1.0000 to 1.0030 (`alps-hotel-lamps-night`, with no glow in view, 1.0028). Whole frames, Plan 5's, new, and the difference at 8 times its size about mid-grey, in `20261127-041543\plan6-frames\`:
`example7-night-prev-new-diff.png`, `example7-lamps-night-prev-new-diff.png`. **Decided (27 Nov): Suhayb chose “Accept”** (the glow's own
light, inside [TH-50]), asked with the verdicts among “Accept it (the glow's own light, inside [TH-50])” / “Judge it in the verdicts” /
“Stop and rethink” (the brief names no options for Step 4; these followed its other steps; the coordinator recommended Accept). The two
night cases stay 0.0010 and 0.0008 over the plan's band, by his word; nothing in the code changed for it.

### The lamps' share of the light on the plain right wall (Step 5, goal 6)

Light groups on `example7-twilight` and `example7-dusk` (`groups\twilight\`, `groups\dusk\` in the run; the audit worker
`docs/audit/lamps-lit/dusk-groups/dusk_groups_worker.py` ran unchanged on 0.7.0, 72 samples each, Standard; groups 0 sky, 1 marker, 2 point
lamps (26), 3 ceiling lights (5), 5 the lamps' glow (27 emitting materials), 6 sun; the groups sum to the film's RGB to 9e-8 and 5e-8). The
shares are those of `dusk-groups-report.md` §2–§3: regions A to D of the plain wall (A 885–908 × 150–380, B 885–980 × 285–390, C 960–995 ×
150–280, D 765–795 × 110–380; 25,730 px together), a group's mean luminance over the sum of the groups', **point lamps plus ceiling lights**.
A single render each; the report's seed replicate puts the noise of a share at about 0.1 point.

| Region | Twilight: sky / point lamps / ceiling lights / lamps | Dusk: sky / point lamps / ceiling lights / lamps |
| --- | --- | --- |
| A, door to picture | 26.6 / 16.7 / 56.6 / **73.3 %** | 85.4 / 2.8 / 11.7 / **14.5 %** |
| B, below the picture | 25.0 / 20.7 / 54.2 / **74.9 %** | 84.0 / 4.2 / 11.8 / **16.0 %** |
| C, right of the picture | 21.1 / 23.4 / 55.4 / **78.8 %** | 80.1 / 6.2 / 13.7 / **19.9 %** |
| D, left of the doorway | 21.7 / 11.2 / 67.1 / **78.3 %** | 80.6 / 2.8 / 16.6 / **19.3 %** |
| **Plain wall, A+B+C+D** | 23.1 / 15.9 / 61.0 / **76.9 %** | 82.2 / 3.5 / 14.3 / **17.8 %** |
| Crop `dk-lampwall` | 22.7 / 16.3 / 60.9 / 77.2 % | 81.6 / 4.0 / 14.4 / 18.4 % |
| Doorway opening | 21.7 / 30.1 / 48.2 / 78.2 % | 81.5 / 6.3 / 12.2 / 18.5 % |
| Whole frame, sky pixels left out | 62.0 / 10.9 / 26.4 / 37.3 % | 96.1 / 1.1 / 2.7 / 3.8 % |

**Twilight: the lamps give 0.769 of the light on the plain wall, above 0.5: pass** (every one of A to D above 0.73). **Dusk: 0.178**, reported (the
design expected about 0.18; Plan 5's run had 0.056: the sky picture now falls to k·t 0.270 there). The sun is under 0.05 % of every region in both;
the camera-only glow 0.09 % (twilight) and 0.02 % (dusk) on the plain wall. The whole frame without the windows is still sky-lit at dusk (96 %).

### The step at TH-11 (Step 6)

The twilight package with the sun at −4.2° (`step\above\`, `enabled` true, above TH-11's −4.301°) and −4.4° (`step\below\`, `enabled` false), each
toned as shipped with its own automatic exposure (`final.png`; 73 and 137 samples, 12.0 and 20.6 s, the night halts below). Mean display
luminance (Rec. 709 luminance of the decoded 8-bit image): the room is the frame without `LOOK_BOXES["window"]["example7"]` (0,0 to 352,336),
the window that box.

| | Above (−4.2°, on) | Below (−4.4°, off) | Above over below | Bar |
| --- | ---: | ---: | ---: | --- |
| Room | 0.1774 | 0.1945 | **0.912** (below over above 1.096) | within 2 × either way |
| Window | 0.0760 | 0.0674 | **1.128** (below over above 0.887) | within 2 × either way |
| Whole frame | 0.1622 | 0.1754 | 0.925 | not asked |
| Automatic exposure, EV | −3.919 | −3.331 | | |
| Incident meter, grey-card units | 1.087 | 0.660 | | |
| Sky's light factor | 0.00219 (k(0) × t(−4.2°); painted sky 0.0262) | 0.0001 (`sky.textureNightFactor`) | 22 × | |

**Within 2 × either way on both: recorded, TH-11 stays.** The sky's own light steps by 22 ×, as the spec expected; the automatic exposure
differs by 0.59 EV (the meter reads 0.66 below and 1.09 above), which is how the room and the window stay within 1.13 × of each other. The two packages come from
`fixturegen.sun_at`, which also turns the sun's direction to the south (the case's is west, azimuth 277°); below the horizon LuxCore's sun gives
nothing and a picture home has no `sky2`, so the azimuth changes nothing in these images (ruling 5). The case itself (−2.04°) has room 0.1756
and window 0.1978. Both frames side by side: `20261127-041543\plan6-frames\step-above-below.png`.

### The marks (Step 7: `failed` of `summary-first.json`, against Plan 5's 13 accepted marks)

`failed` holds **20 marks: the same 13 as Plan 5's summary (none cleared) and 7 new**, all of the 7 on `example7-dusk` and `example7-twilight`
(the sky changed, or the case is new). **No new failure on a case whose sky did not change: no stop.** The 13 (Plan 5 = its run's figure, the
column of Plan 5's table; “sky changed” = a sky-picture day case: `example7`, `example7-low-sun`, `example7-dusk`, `example7-twilight`,
`example7-lamps-day`, `tiny-flat-35m2`):

| Mark | Bar | Accepted 25 Nov | Plan 5 | New | New against Plan 5 | Sky changed |
| --- | --- | --- | --- | --- | --- | --- |
| `whiteWall:alps-hotel` | 180 to 225 | 231.6 | 231.58 | 231.59 | +0.002 | no |
| `b:example7-night` | 35 to 70 % | 33.5 % | 33.33 % | 33.44 % | +0.11 points | no |
| `b:modern-flat-night` | 35 to 70 % | 70.8 % | 70.69 % | 70.74 % | +0.05 points | no |
| `tm5:example7` | 2 to 25 | 1.21 | 1.144 | 1.144 | 0 | yes |
| `tm5:example7-night` | 2 to 25 | 0.93 | 1.140 | 1.140 | 0 | no |
| `tm5:example7-lamps-night` | 2 to 25 | 1.35 | 1.425 | 1.353 | −0.072 (−5.1 %) | no |
| `cw1:alps-hotel` | at most 0.25 | 1.460 | 1.4592 | 1.4589 | −0.0002 | no |
| `cw1:example7-dusk` | at most 0.25 | 0.400 | 0.3976 | **0.5623** | **+0.1647 (+41.4 %)** | yes |
| `cw1:example7-low-sun` | at most 0.25 | 0.300 | 0.2942 | **0.3642** | **+0.0700 (+23.8 %)** | yes |
| `cw1:modern-flat` | at most 0.25 | 1.660 | 1.6487 | 1.6552 | +0.0065 (+0.4 %) | no |
| `cw1:modern-flat-ceiling-off` | at most 0.25 | 2.600 | 2.5996 | 2.5945 | −0.0052 (−0.2 %) | no |
| `cw1:tiny-flat-35m2` | at most 0.25 | 0.710 | 0.7104 | 0.7102 | −0.0002 | yes |
| `cw1:example7-lamps-day` | at most 0.25 | 0.252 | 0.2552 | 0.2547 | −0.0005 (−0.2 %) | yes |

Eleven of the 13 are as in Plan 5 within the moves Plan 5 read as noise (the largest, TM5 on `example7-lamps-night`, is a step of 0.07 code,
back to its accepted 1.35). **Two moved on a case whose sky changed and are listed for Suhayb: `cw1:example7-dusk` 0.398 to 0.562 and
`cw1:example7-low-sun` 0.294 to 0.364** (both were already failing against the bar 0.25; the cause was not examined).
The **7 new marks, for Suhayb** (`example7-twilight` is a new case with no earlier figure; the bar of each is `checks` of `config/tunables.json`):

| Mark | Figure | Bar | Plan 5's figure on the same case |
| --- | --- | --- | --- |
| `tm5:example7-dusk` (the 1st percentile of the display luma) | 1.856 | 2 to 25 | 2.575 (pass) |
| `wallB:example7-dusk` ([TH-51], b\* of the wall box) | −9.60 | at least −8 | −6.61 (pass) |
| `tm5:example7-twilight` | 0.787 | 2 to 25 | new case |
| `whiteWall:example7-twilight` (the white wall's display code) | 163.5 | 180 to 225 | new case |
| `cw1:example7-twilight` | 0.513 | at most 0.25 | new case |
| `ex1:example7-twilight` (the grey card after exposure, in stops from 18 %) | −1.079 | at most 0.75 in magnitude | new case |
| `wallB:example7-twilight` ([TH-51]) | −8.65 | at least −8 | new case |

Passing, but near their bars on changed-sky cases (Plan 5 in brackets): `tm5:example7-low-sun` 2.000 (2.503; bar at least 2), `whiteWall:example7-low-sun`
181.6 (187.6; at least 180), `whiteWall:example7-dusk` 189.0 (199.9), `ex1:example7-dusk` −0.500 (−0.167). `tm6` (flat white) passes everywhere, `nightW:*`
and `wallB:example7-low-sun` (−2.75) and `wallB:example7` (−4.72) pass. **For Suhayb**, the seven new and the two moved marks: accept them as he
did the 13 on 25 Nov, judge them in the verdicts (EX5 on `example7-dusk` and `example7-twilight`, CW1, CW4 and the exposure rules on the low-sun, dusk
and twilight cases, spec §6.9), or have the tone or the elevation changed. The verdicts came on 27 Nov and passed those rules where asked
(“Verdicts”, below); the marks themselves are still his to accept, in “For Suhayb's judgement”.

### Rulings made during execution (Task 11)

1. **The hanging shade passes [TH-54] on its 4-px core, not the literal 2-px core.** Its 4-px core reads 1.000 (median 1.000, plateau 0.992); the
   2-px core reads 0.936 at night and 0.938 by day, because the faint, thin shade's 2-px core still holds edge pixels that the film's reconstruction filter blended (the final review's correction:
   the measure reads the raw `EMISSION` of `measure.npz`, which the denoiser never touches). Both figures are recorded; the script marks each unit by
   the first of four measures that lands in the band: the 2-px core, the 4-px core, the plateau (a unit with no core) and the matte-black reference,
   and prints all of them; `docs/requirements/review.md` §10's [TH-54] proposal names that order, so the bar is not quoted against a stricter measure than
   the one that passed. Cost if wrong: a 6 % miss on one faint glass (0.6.0: about 0.24); MT10 judges it by eye.
2. **`calib-lamp-bare`'s bulbs are measured by their plateau, `calib-lamp-glass` against a matte-black reference render:** their cores are all
   edge pixels (bulbs about 6 px across: core mean 0.60–0.64; the glass a 3-px crescent: plateau 0.768, as a matte-black copy also reads). The
   reference is a matte-black, clamp-off render of the glass (Plan 4's reference; `glow_at_plan.py --reference plan6-seeds-20261127-044922`, which reads
   `plan6-seeds-20261127-044922\calib-lamp-glass\VP`), made with `render-core/.venv/bin/python docs/audit/lamps-lit/plan6-seeds/driver.py <that folder>
   <CALIB_RUN> calib-lamp-glass --variants VP --seeds default --clamp 0`; rendered again with that command (27 Nov re-check, folder deleted) it
   reads 0.995, so deleting the seeds folder after the merge loses nothing. Cost if wrong: none material.
3. **Inner glows are not marked against [TH-54]:** seen through their outer glass, the plan is not their yardstick (`EMISSION` holds the first hit
   only; on the denoised image the hanging light's bulb glass reads 0.914 and 0.922 at its brightest pixel, on an object 9 × 5 px); spec goal 3 asks
   that they show (the fixture renders 12.6 × the forced-hidden case, Task 3) and MT10 judges by eye. `calib-lamp-glass-opaque`'s inner g30 reads
   0.345 on the same measure (`glow-at-plan.json`, in the workspace): the files give a likely, untested reason and no more. g30 is a sliver, 137
   pixels in an 82 × 10 px box (under 2 px thick on average) and 0.0011 m² against its outer glass's 0.0382 m², and the module's own note says the
   filter and the denoiser flatten an object a few pixels wide, so its brightest pixel stays far under its plan (the hanging light's bulb glass, 9 × 5 px,
   reads 0.91 to 0.92); the 11A report says only that g30 “cannot be told from its outer glass (peak 0.345 is not a measure)”. No matte-black or
   clamp-off render of g30 was made to separate the filter from the clamp's cap on the summed pixel or from the outer's `kt`, so the cause is not
   confirmed. Cost if wrong: an inner glow too dim goes unmeasured and the verdict round sees it.
4. **No glow is in view in `alps-hotel-lamps-night`, and Tiny Flat's bulb meshes are not in view:** recorded, no reading (above). Cost if wrong: the
   opaque bulb mesh's clamp cap is not measured on the GPU; Task 2's fixture finding stands in `docs/decisions.md`.
5. **The step packages' sun azimuth moved to the south by `sun_at` (the case's is 277°) stands:** below the horizon LuxCore's sun gives nothing
   and a picture home has no `sky2`, so azimuth changes nothing in the step images. Cost if wrong: a re-render of the two step packages.
6. The earlier tasks' rulings are in the next section, each with its figures in `docs/decisions.md`.

### Rulings made during execution (Tasks 1 to 8, 12 and 13, the coordinator's)

Each by content, with what it costs if it was wrong; the rows of `docs/decisions.md` have the figures.

1. **The fixture TH-50 tests render at the engine's path depths** (Task 1: `test_lamp_glow.render_layers`, 8 for Draft fixtures, not LuxCore's
   defaults): the design's goal 2 is the room's light as the product renders it, and a stop-glass crossing is a specular vertex that `archglass`'s
   pass-through was not. Cost if wrong: the fixture tests are slower and Plan 4's figures no longer compare directly.
2. **The mirror test's reference is the same stop-glass build with the camera glow's emission left out** (Task 1): spec §2.2 and §12 accept that
   glowing glass loses its reflections and §6.3 that a mirror shows no outer glow; the test keeps proving the glow is hidden from mirror rays.
   The lost reflection is recorded with its figure (a cover reads 0.748 of the old glow-off render at Draft's path depth 8, 0.810 at Standard's 12 and 0.831 at 24: the final review's probe; part of it is path depth, the two specular vertices a stop-glass crossing spends, not the reflection). Cost if wrong: a change in how a lamp
   looks in a mirror is no longer guarded by a test; the verdict round sees it.
3. **An opaque bulb mesh keeps today's drawing, its own material plus the glow, not black stop-glass** (Task 2): the premise (removing the
   night clamp's drag on the mesh's own lit surface) was disproven on the fixture (0.243 against 0.235), and black stop-glass would block rays a
   MASK or BLEND mesh passes today, against spec §6.2 (“keeps what it lets through today”). Cost if wrong: none measurable on the fixture; the
   mesh's glow shows as in 0.6.0, capped by the night clamp (“For Suhayb's judgement”).
4. **A glass bulb mesh is stop-glass passing what it passes today** (Task 2): `archglass` gets `kt` and shadow `kt` (f 1), volume `glass` `kt`
   and a black shadow, as spec §6.2. Cost if wrong: small; no such mesh is in view of a lamp case.
5. **The bulb [TH-54] fixture tests set the lamp's power so the bulb plans 2 × `render.radianceClampNight`** (Task 2), so they stay under the
   clamp's reach at three samples or more; the clamp's cap is recorded in `docs/decisions.md` with the fixture figures, and real bulbs above it
   were Task 11 Step 1's measurement and stop. Cost if wrong: the fixture no longer shows the cap; Task 11 looked and no bulb in view
   is planned above it.
6. **t(e) is USNO Circular 171's illuminance at the geometric elevation, without the circular's refraction step** (Task 4): SH3D's elevation,
   LuxCore's sun (gone at geometric 0°) and `sky2` are all geometric, so t must be normalised at the Sun on the geometric horizon; the
   program's step, applied only above −5/6°, is its own discontinuity and puts the refracted Sun's light into the value at 0°. Cost if
   wrong: the twilight sky is 30 % brighter at −2° than the program's own (t 0.2234 against 0.1717; the program's curve would be 23 %
   darker there), which would put the lamps' share of the twilight wall higher than the 0.769 measured; listed below for him.
7. **The horizon cusp stays exempt from the table's 1 % midpoint check** (Task 4): `sky2` is 0.0835 at 0° and 0.1000 at 0.01°, so a row near
   0° would make the table a step the continuity bar refuses. Cost if wrong: a sun between 0° and 0.1° (seconds of real time) gets a sky below
   `sky2`'s own, by 8.7 % at the interval's midpoint and about 15 % near 0.01°.
8. **The turbidity note is written only for a day sky picture, and the load-time table check runs on every day package** (Task 5): only a
   picture takes k (`sky2` uses the package's turbidity itself), and a broken table should fail at load. Cost if wrong: none (the exporter
   writes the constant 6).
9. **`test_a_night_sky_texture_is_dim`'s ratio, which the plan mandated, can no longer tell k from no k** (Task 5: NIGHT_FACTOR over k(60) is
   inside its 5 % tolerance): the rule is pinned exactly by `test_AC_12_3_the_sun_flag_decides_day_or_night` (relative 1e-6); a day scene at
   `sun_at(45)`, where k is 1, would restore the test. Cost if wrong: none while the exact test stands.
10. **`docs/protocol-v1.md`'s `final.npz` row names `sky_paint_factor`** (Task 7): the protocol document is part of the contract as built; the
    note is additive and protocol v1 is unchanged.
11. **`wallB:example7-twilight` is a [TH-51] mark** (Task 8), as `example7-dusk`'s is; Step 7 lists the moved and the new marks on changed-sky
    cases for him instead of stopping. Cost if wrong: one more failed mark in `--summary`'s exit code.
12. **EX4 was not asked** (Task 12): no crop carries it and spec §6.9 names it only through the builder's crop list. Cost if wrong: one
    exposure rule is unjudged this round.
13. **`docs/look-rules.md`: MT10's stale numbers are updated to the as-built glow and EX5 is left as it is** (Task 13): MT10 still said the
    glow shows at 25 to 75 % of its planned brightness and that the glass stays clear; the rulebook must describe the product, and what passes
    or fails is unchanged. EX5's text excludes no lamp-lit twilight room (pools round the lamps, darker corners and ceiling, no uniform
    daytime wash) and he passed it on `example7-twilight`, so it did not need a twilight interior added. Cost if wrong: none.

### Verdicts (Task 12, 27 Nov)

Suhayb judged the fourteen rules Plan 6 can move, at full size, on `20261127-041543\look\` (`look_pages.py RUN --previous 20261126-005636
--previous-renderer 0.6.0 --also 20261127-035856-calibration`; the GPU before column is Plan 5's run, renderer 0.6.0; for the two twilight
crops, which Plan 5 lacks, “not available: new case”, and for the calibration bulbs the case's glow-off render), each as “GPU new against GPU
before” with the Pass and Fail words of `docs/look-rules.md`, with whole frames beside the crops. Before judging he confirmed the viewing
conditions (Night light off, HDR off, sRGB mode, Edge or Chrome): **Ready**. Asked in four calls on 27 Nov; `verdicts.json` is in the run
folder. **All fourteen Pass: no stop, no fix round, no backlog item for a fail, and the branch's code stands as it is.**

| Rule | Page | Cases and crops he judged | Verdict |
| --- | --- | --- | --- |
| MT10 Lamps and lampshades | `4-materials` | `example7-lamps-day` (the hanging light with its glass bulb inside the shade, the right-wall uplight: `l7d-pendant`, `l7d-sconce-right`, `l7d-wall`, `l7d-full`), `example7-lamps-night` (the same two lamps and the left uplight), `calib-lamp-bare` and `calib-lamp-shade` (`cb-candle`, `cs-shade`) | **Pass** |
| TM3 Path to white | `2-tone` | the lamps' brightest parts: `l7n-sconce-right`, `l7n-full`, `l7d-full`, `cb-candle`, `cs-shade` | **Pass** |
| EX5 Night interior: pools of light and dark falloff | `3-exposure` | `example7-twilight` (`tw-lampwall`, `tw-full`), `example7-dusk` (`dk-lampwall`, `dk-full`), `example7-lamps-night`, the calibration bulbs | **Pass** (on the twilight case, the one Plan 6 set out to make read lamp-lit) |
| LT6 Light falls off with the square of distance | `5-light` | `tw-lampwall`, `dk-lampwall`, `l7n-sconce-left`, `l7n-pendant` | **Pass** |
| CW1 One white balance for the whole frame; warm lamps stay warm | `1-colour` | `example7-low-sun` (`ls-wall`, `ls-full`), `example7-dusk` (`dk-wall`, `dk-lampwall`, `dk-full`), `example7-twilight` (`tw-lampwall`, `tw-full`) | **Pass** |
| CW4 Night interior with lamps only | `1-colour` | `dk-lampwall`, `dk-full`, `tw-lampwall`, `tw-full` | **Pass** |
| EX1 Middle grey and key | `3-exposure` | `ls-full` (the low sun, its sky light 0.605 of before) | **Pass** |
| EX2 A daytime window shows the view, brighter than the room | `3-exposure` | `ls-window`, `dk-window` | **Pass** |
| IQ1 Noise | `6-quality` | `e7-window-frame` (a pane and its mullion), `l7n-sconce-left` (a lamp-lit wall at night) | **Pass** |
| IQ2 Fireflies (bright dots) | `6-quality` | `e7-window-frame`, `l7n-sconce-left`, `l7n-full` | **Pass** |
| CW2 The eye adapts only part of the way | `1-colour` | `ls-full`, `dk-full`, `tw-full` | **Pass** |
| CW5 Sun colour depends on how high the sun is | `1-colour` | the low-sun, dusk and twilight crops, on GPU new at D = 0 | **Pass** |
| CW6 Sky, shadow and window-view colour | `1-colour` | `ls-window`, `ls-full`, `dk-window`, `dk-full`, `tw-full` | **Pass** |
| TM6 Highlight roll-off and headroom | `2-tone` | `ls-wall`, `dk-wall` | **Pass** |

He answered none with a note. **EX4 was not asked** (ruling 12). Task 12 added two rules to existing crops, with no box moved (`b1da57d`):
`ls-full` carries EX1 (whole-frame rule, and the low-sun case had none) and `l7n-sconce-left` carries IQ1 (a lamp's pool, where the plan's noise
anti-goal is). `e7-window-frame`, titled “the window frame and the wall beside it”, shows a sky pane and a mullion and no wall (the pane-noise
box, as Plan 5's verdicts used it); the questions described it so.

**What the verdicts settle (spec §1):** MT10 passes on `example7-lamps-day` and `example7-lamps-night`; EX5 passes on `example7-twilight`
(and on `example7-dusk`, where the lamps give 0.178 of the plain wall and the room is still mostly daylit, as the design set out); no rule he
passed before fails (CW1, CW2, CW4, CW5, CW6, EX1, EX2, IQ1, IQ2, LT6, TM3 and TM6 pass again; the others were not asked: spec §6.9
lists the rules Plan 6 can move); the automatic checks of spec §8 pass: [TH-54] 0.993 to 1.013, [TH-50] (seven of eight, the eighth by the 5-seed rule), noise
14 of 14, the twilight wall's lamp share 0.769, the step at TH-11 within 2 ×, TH-04. The one band miss, the night cases' room light, he
accepted (Stop 1, above); the 20 failed marks of `--summary` are Plan 5's 13 and seven numeric marks on the two cases whose sky changed (below).
Because EX5 on `example7-dusk` and the exposure rules on the low sun, dusk and twilight passed, neither of the plan's two named “fail” backlog
items (approach B for a dusk still “not lit”; a brighter plan for the hanging shade by day) is created.

### For Suhayb's judgement

What stays for him to decide or to watch, each with its figures in the sections above. **Decided:** Stop 1, the night cases' room light (27 Nov,
“Accept”); the sky behind glowing glass (27 Nov, “Merge and backlog it”); the nine marks on the changed-sky cases (27 Nov, “Accept the nine”); the branch's merge (27 Nov, “Merge now”).

**To decide**
- **Decided (27 Nov, “Accept the nine”). The marks on the cases whose sky changed:** the two that moved (`cw1:example7-dusk` 0.398 to 0.562, `cw1:example7-low-sun` 0.294 to 0.364, both
  already failing against 0.25) and the seven new (`tm5:example7-dusk` 1.856 and `wallB:example7-dusk` −9.60; on `example7-twilight` `tm5` 0.787,
  `whiteWall` 163.5, `cw1` 0.513, `ex1` −1.079 and `wallB` −8.65), each with its bar in the table above. His eye rules on those cases passed
  (CW1, CW2, CW4, CW5, CW6 and EX5 on dusk and twilight, TM6 and EX2 on dusk), but EX1 was asked on the low sun only and TM5 not at all, so
  `ex1:example7-twilight`, `tm5:example7-dusk` and `tm5:example7-twilight` rest on the figures. Suhayb chose “Accept the nine” on 27 Nov 2026: they join Plan 5's 13 accepted marks.
- **The twilight curve is taken at the geometric elevation, not by the USNO program's refraction step** (ruling 6): t(−2°) is 0.2234, where the
  program would give 0.1717 (t at TH-11, 0.02363 against 0.01815). The twilight sky is 30 % brighter than the program's curve; the lamps still give
  0.769 of the wall. It is a table in `config/tunables.json` (`sky.twilightFactors`): the other curve is a config edit, a re-run and new verdicts
  on EX5, CW1 and CW4 at twilight.
- **The night clamp caps any glow planned above its reach, and no GPU view measures an opaque bulb mesh:** any emitter pixel is capped at about
  `render.radianceClampNight` × (1 + ln n), 9,363 at 128 samples, whatever its drawing (a sphere stop-glass bulb planned at 359k read 0.024 of plan
  on a WSL fixture, Task 2), so a glow planned above it shows below its plan. No glow in view of the lamp cases is (two of Alps Hotel's, planned
  12,518 and 18,393, and Example7's b0 and b13, planned 23,619 and 65,608, are not seen). The case no GPU view measures is an opaque bulb mesh, the
  one drawing that could not be moved to stop-glass (Tiny Flat's are behind its camera and, in a view aimed at them, inside an opaque fixture), so
  [TH-54] has no GPU reading for one. If a home shows a glow above the reach, raise the night clamp (a backlog trial that
  was already there) or accept it.
- **`calib-lamp-bare`'s ceiling patch passes [TH-50] narrowly:** 1.0535 on the run, 5-seed mean 1.0482 against the bar 1.05 (sd 0.0130; three of
  the five single renders are over 1.05, the mean has a standard error of about 0.006). 0.6.0's own mean (of four seeds) was 1.067. It can fail on another
  seed set; the rule (spec §4 goal 2) was written for this patch.
- **Glowing glass loses its reflections** (spec §12): a lamp whose glass is meant to sparkle (cut glass, a chandelier) may read wrong, and by
  day the uplight reads as evenly lit, milky glass. The lamp cases show only Example7's, Alps Hotel's and the calibration lamps, and he passed
  MT10 on them. A mirror shows a lamp's inner glows and not its outer ones.
- **Decided (27 Nov, “Merge and backlog it”). Behind glowing glass the windows' painted sky is not painted.** Found by the final review of the branch
  (I1), not seen in the verdict round (no crop put a lamp against a window). A camera ray that crosses a glowing lamp's stop-glass counts as a
  bounced ray, so the sky marker behind the glass is hidden, `sky_mask` is 0 there, the tone step paints no picture and the pixel shows the raw
  film sky (the glow plus `kt` × the sky); 0.6.0's archglass glow passed the camera ray on about three samples in four, so the picture showed
  through it. The same mechanism hides an unlit material and another lamp's glow behind glowing glass. Faint glowing glass (Example7's teal
  hanging shade, planned 35 to 46, “faint by day”) and a lamp against a window in twilight are where it shows; bright glass clips to white with
  or without it. **A real view, GPU, 0.7.0:** Example7's kitchen pendant (`light-456eb6a1`, `g3961`, planned 35) seen from the doorway, against the
  garden door (`Slider window`), by day: camera at (6.0, −4.6, 1.75) m looking at (6.87, −2.08, 1.9) m, 45°, the `example7-lamps-day` package with only
  its `camera` changed (`...\20261127-041543\plan6-sky-behind-glass\gpu\` glow on, 67 samples, and `gpu-noglow\`, `--no-glow`, 70 samples; both
  `done` on the GPU, 1024 × 768 Standard). Of the 7,431 pixels where the shade differs between the two, 3,694 have the painted sky behind them with
  the glow off: there `sky_mask` is 0.01 with the glow on and 0.96 off, and `final.png` reads (169, 197, 252) with the glow on against (116, 153, 188)
  off, the painted sky beside the shade being (163, 176, 191): the glow-on shade is a flat, pale-blue patch brighter than the sky it hangs against
  (luma 195 against 174), where clear teal glass reads darker (147). The frame, glow on | glow off with a 3× crop of each:
  `20261127-041543\plan6-frames\sky-behind-glass.png`. **Chosen 27 Nov 2026:** merge and backlog it (it is in `docs/scene-contract.md` §8 “Behind glowing
  glass” and the backlog's “From Plan 6”, with the review's two fix directions: a second sky marker that bounced rays see after a specular event,
  in its own light group, with the sky's radiance behind stop-glass taken out of `INDIRECT_SPECULAR`; or `skymark` visible to indirect specular, then
  handling mirror and archglass reflections), over fixing it first (a small design; the review's CPU probe becomes its WSL regression test).
- **EX4 (the exposure rule on a lamp-lit night) was not asked** (ruling 12): no crop carries it.
- **The proposals for the workbook** (`docs/requirements/review.md` §10): [AC-11-4] and [AC-12-3] amended, [TH-54] 0.95 to 1.05
  (`checks.glowPlannedMin` and `glowPlannedMax`), with this round's figures; **[TH-11] is not moved**: the step there was 0.912 for the room and
  1.128 for the window, within 2 × either way (recorded; no question put).
- **Cleanup after the merge:** `plan6-seeds-20261127-044922\` (1.6 GB; nothing in it is needed: the reference render reproduces from git),
  `clean-plan6-clamp-20261127-043138\`, and the run's `step\` and `groups\` folders (the whole frames the log points at are copied to
  `plan6-frames\`, which stays). All under `%LOCALAPPDATA%\Sunroom\compare\`.

**To watch in use:** the hanging shade's glow by day (the faintest: planned 45.8; its 4-px core reads 1.000, its 2-px core 0.94) and the bulb glass inside it
(peak 0.91 to 0.92 of its plan seen through the shade's glass); `example7-dusk`, where the lamps give 0.178 of the plain wall and the sky 82 %;
the sky within 0.1° of the horizon (a sun there gets a sky up to 15 % below `sky2`'s own); the night rooms, 1.1 % brighter than Plan 5's by his
acceptance.

**Left for the next plans** (`docs/superpowers/plans/2026-11-22-phase2-plan3-backlog.md`, “Plan 6 update” and “From Plan 6”): the glow's
brightness and the dusk are done; open: glowing glass without its reflections, the night clamp's cap on glows planned above its reach, the step at TH-11 (recorded,
within 2 ×), and the earlier items (the night-leather speckle, the looser night clamp's room-light trial, the LuxCore
release that carries `firefly.sigma`, `compare.py` recording the renderer version, bulbs hidden above Alps Hotel's shades, lamp coverage for
inside-glass and bare lamps, `cw1` redefined, the `cw1` diagnosis script, a GPU repeat render for [TH-50]'s noise). **The branch**
`phase2-plan6-lamps-lit` was to merge into `main` only with his OK; he chose “Merge now” (27 Nov 2026). The installed Windows renderer is 0.7.0, the plugin 0.3.0.

**Not done by choice**: no frosted glow (a second camera pass; his pick of 26 Nov: the stop-glass look reads as lit), no brighter plan for the
hanging shade by day, no change to TH-11, to the lamp power formula, to the plugin (0.3.0), the protocol (v1), the exporter or the schema, no
[TH-54] mark on an inner glow, no bulb-mesh reading on the GPU, and no re-run of any case after the verdicts.

**Minors the reviews parked** (none moves a figure; each is in the ledger of the branch's git-ignored workspace). The final review's fix wave
(27 Nov; no product behaviour changed) took the cheap ones: the docstrings that said a cover is drawn as the package has it or meets every
ray as 0.6.0's did (`lamps.py` `Glow`, `scene_loader._add_lamps`, `materials.stop_glass_props`, whose claim about the GPU's bounced path
is gone), the tests (one glow exactly, an inside-out globe's `transparency.shadow` of kt × 0.911, the load-time table check, `_inner_glows`
by its branches, a physical sky with no turbidity note), `scene-contract.md` lines 255 and 276 (the sun and sky are at gain 1 above the horizon),
`plugin/tools/look_crops.json`'s MT10 caption, the wording of the mirror's 0.75 (path depth 8: 0.748, 12: 0.810, 24: 0.831) and of the
hanging shade's 2-px core (the film's reconstruction filter, not the denoiser), and several figures in these records. Left as they are: the
`shadow_factor` fallback for a kept triangle whose corner normals cancel, `sky_by_elevation.py`'s exit-code logic and unchecked `--samples`,
the inner-glow share floor's flip distance (two globes 0.3 m apart: a gap of 14 cm flags one inner, which TH-50 bounds),
`plan6-seeds/driver.py`'s hard-coded Windows Python path, the glass-bulb-mesh test's emitting-pixel count (its drawing is pinned by the
property assertions and the bulb's radiance by the [TH-54] test), and a combined share cell in the twilight table that can differ by 0.1 point
from the sum of its rounded parts.

**The suite** (the plan's `$SUITE`: `render-core/tests`, `test_compare.py`, `test_look_pages.py`, `test_lamp_views.py`, with the three known
flaky tests left out): **1,025 passed, 4 deselected** in 292 s on 27 Nov (Task 13), run once in the background while the records above were written, the timing
test `test_AC_31_3_white_balance_and_the_meter_cost_a_1024_x_768_preview_little` included (it passed; no re-run needed). The count is Task 11's:
Tasks 11 to 13 changed documents, `look_crops.json` and audit scripts, none of which the suite runs apart from the look-page tests.

## Plan 7: the sky behind glowing glass, and the lens cases

Dates: 28–29 Nov 2026. Design: `docs/superpowers/specs/2026-11-28-phase2-plan7-lenses-design.md` (approved by Suhayb on 28 Nov, `5be8b91`); plan:
`docs/superpowers/plans/2026-11-28-phase2-plan7-lenses.md` (approved 29 Nov, `aa9dba4`). Code: branch `phase2-plan7-lenses` (a worktree; it merges
into `main` only with Suhayb's OK). Renderer **0.8.0** (LuxCore 2.10.1, OptiX, the RTX 3070 Ti, driver 621.01), installed from the branch on 29 Nov
(`render-core/tools/install_windows.sh`); plugin 0.4.0 (its install is Suhayb's step, Task 14), `MIN_RENDERER` "0.8.0", protocol v1 (one note's
text changes), the exporter and the schema untouched. Every folder named lies under `%LOCALAPPDATA%\Sunroom\compare\`; the images are not in git.
This section holds the GPU spike in brief, what Plan 7 changes, the runs of 29 Nov, Task 13's reading of them against the plan's bars (BL-001,
Plan 6 kept, no change elsewhere, the lenses, the costs), the four stops and one flag with his answers of 30 Nov (each is closed where it
is described), the rulings made during execution, the verdicts of Task 14 and what stays for him. The four verdicts all passed, no fix round was needed.

### The GPU spike in brief (Task 1, 29 Nov)

SPIKE = `plan7-spike-20261129-005225\` (4.3 GB, outside git); report `docs/audit/lenses/gpu-spike/report.md`, scripts and figures in `docs/audit/lenses/gpu-spike/`.
The installed renderer 0.7.0 driven as a library (PATHOCL on CUDA with OptiX, the engine's own job settings, the production clamp on).

- **Findings the plan did not expect:** PATHOCL takes one MATERIAL_ID_MASK (and one OBJECT_ID_MASK; the CPU takes two); PATHCPU segfaults at
  `Start()` with an INDIRECT_SPECULAR_TRANSMIT output and a variance clamp above 0; `film.radiancegorup.count` is a stats name, not a Film property,
  so a stand-alone Film keeps only 1 of 3 light groups; `Film.UpdateOutputFloat` accepts only USER_IMPORTANCE; pyluxcore can segfault at exit.
- **Decisions (Suhayb chose D6 on 29 Nov):** D1 as written (median of (m2 − m1) over the glow-off mark 1.0717 on the pixel's largest channel); D2 as
  written (glow group over emission 1.0000, bulb 0.99999); D3 an OBJECT id (`STOP_GLASS_ID` 4243) beside the unlit MATERIAL_ID_MASK; D4 the sky's
  radiance behind glass is S = max(RGB − G, 0) (IST − (G − E) was 1.19 of the glow-off emission); D5 the environment camera renders on PATHOCL, its horizon
  row exactly 256.0, `HORIZON_ROW_OFFSET` {gpu 0, cpu 1}; D6 the stub-scene padded film, pad 16, seam ratio 0.598 on the GPU against OIDN's own 3.80,
  `final.exr` staying LuxCore's own unwrapped denoise; D7 reported, no stop: +46 MiB at 1024 × 768 and +720 MiB at 4096 × 3072 (peak 6,257 of 8,192 MiB).
- **Depth of field:** the fitted blur matched r|d − f|/f to 0.15 px (worst case where the prediction is at least 2 px); in focus the pinhole's
  1.2 px; a lens radius of 0 renders sharp again.

### What Plan 7 changes (Tasks 2 to 11)

- **BL-001:** by day with a sky picture and glowing glass the loader adds a second camera-only marker (`skymark2`, light group 2), the shared object id
  `STOP_GLASS_ID` on every stop-glass object and the glow's light group 3; `sky_layers` settles the stop-glass share apart from the window's and merges
  them, S = max(RGB − G, 0); `tone.display` paints the sky there in the glass's hue and adds the glow back in display-linear light; `final.npz` gains an
  optional `sky_glow`. A scene with no stop-glass or no sky picture builds as 0.7.0's (`7e689ce` and the commits before it: `6e41e4b`, `a025db3`, `c662b58`).
- **The lenses:** `lenses.py` maps Depth of field to LuxCore's `perspective` (thin lens) and Spherical to the `environment` camera; the sky picture is
  painted along the job's own rays; a panorama is denoised with its edges wrapped; Fisheye stays Default (`8764b7d`, `7a6c180`, `38468c2`, `dae2e85`, `1a05ed0`).
- **The plugin:** 0.4.0 names only Fisheye as "not rendered yet" and needs renderer 0.8.0; Save… writes the GPano tags into a Spherical render's PNG and
  JPEG; `docs/tools/panorama.html` shows them offline (`6c29058`, `65c8e2a`, `37b75fa`, `96ef9aa`).
- **The tools:** the cases `example7-pendant-day`, `example7-dof` (the view `View(150, 610, 145, 3.6, 0.4, 1.0995574, NORMAL)`: 2.04 % of its pixels
  nearer than 1 m, 22.2 % beyond 5 m) and `example7-panorama`, the `skyBehindGlow:<case>` mark, the Plan 7 verdict page, `lens_check.py` (`b27b942`,
  `fd73681`, `99f326a`, `01a9815`).

### The runs (29 Nov)

Runs: comparison **`20261129-231803\`** (18 cases, Standard, 1024 × 768, the panorama 1024 × 512; every lamp case, the pendant case included, also with the
glow off in `gpu-noglow\`; `summary-first.json` inside, the summary against `--previous 20261127-041543`), calibration
**`20261129-225224-calibration\`** (89 rows), the look pages in `20261129-231803\look\` (`look_pages.py RUN --previous PREV --previous-renderer 0.7.0 --also
CALIB_RUN`, exit 0, nothing skipped; `7-lenses.html` is new) and the saved panorama in `plan7-saved\`. The previous run (PREV) is Plan 6's
**`20261127-041543`** (renderer 0.7.0), its calibration `20261127-035856-calibration`. Whole frames and crops for the stops below: `20261129-231803\plan7-frames\`.
Task 12's first attempt stopped on a game holding about 7 GB of VRAM; it resumed after Suhayb closed it.

- **Installed renderer:** hello `renderer 0.8.0`, protocol 1, luxcore 2.10.1, RTX 3070 Ti (8,191 MB, driver 621.01), OptiX true, notes none; pre-warm 10.4 s and 17.8 s.
- **`win_e2e.py`:** run 1 failed under the game (frameGaps, stopLatency); run 2, GPU free, failed `frameGaps` alone, **one 1.04 s gap** (TH-04 bar 1 s; the
  other gaps 0.58–0.80 s); **run 3 every check true:** hello 0.94 s (TH-02 5 s), short render first frame 2.73 s, long render largest gap **0.75 s**,
  Stop to finished **0.85 s** (TH-05 2 s), VRAM idle 1,428 MB, peak 2,456 MB, after Stop 1,430 MB (delta +2 MB, bar 100 MB). Plan 6's run: gap 0.83 s, stop 0.81 s, peak 2,730 MB.
- **`m3_check.py` ok, no problems** (RendererClientWinTest 7/7, GpuPhotoWinTest 9/9, OutOfMemoryWinTest 1/1): largest frame gap **0.794 s** (TH-04 1 s), first
  frame 12.2 s, warm hello 0.798 s, Stop to finished 0.811 s, VRAM after hello 1,485 MB, peak **2,834 MB**, after Stop 1,480 MB (delta −5 MB), crash
  detection 0.182 s, out-of-memory `out-of-core` (the job and the next render `DONE`). Plan 6: gap 0.742 s, peak 3,038 MB, after hello 1,696 MB.
- **`m3_check.py --golden` ok** (every render `done` on the GPU, speckles 0, grain 0.0; `load_s` bar `checks.sceneLoadMax_s` 10 s):

  | Home | `load_s` (Plan 6) | Render s | Total s | Largest gap s | Samples | VRAM peak MB | Second render: reused, first frame (bar 10 s) |
  | --- | --- | --- | --- | --- | --- | --- | --- |
  | `example7` | 6.49 (6.47) | 11.84 | 23.65 | 0.784 | 72 | 2,390 | yes, 5.3 s |
  | `modern-flat` | 5.48 (5.58) | 11.03 | 21.17 | 0.801 | 66 | 2,354 | yes, 4.2 s |
  | `tiny-flat-35m2` | 3.63 (3.38) | 11.13 | 19.04 | 0.779 | 64 | 2,244 | yes, 3.9 s |
  | `alps-hotel` | 6.62 (6.68) | 6.49 | 17.11 | 0.460 | 68 | 2,328 | yes, 4.6 s |

- **Lens check** (`lens_check.py --device gpu --width 1024`, renderer 0.8.0): exit 0; the image 1024 × 512; the horizon on row **256.0** (expected 256.0);
  the sky colour error **9e-05** (bar `checks.skyColourErrorMax` 0.05).
- **Windows tests:** `GpuPhotoDialogWinTest` 6/6; `GpuPhotoWinTest` 9/9 (the Spherical Save… test, 23.5 s, and `BL_009_aRenderer070IsRefused`, 0.5 s, among them);
  `ComparisonWinTest` for the calibration homes (21 tests, 1 skipped), then for `example7-pendant-day`, `example7-dof` and `example7-panorama` one at a time
  (exit 0 each), then for every case, all cached: exit 1, 19 tests, **1 failure, the known one** (`rent-A9`'s registered home hash, Plan 5's log; it was given its 23 Nov package by hand).
- **The saved panorama** (`plan7-saved\`): `example7-panorama.png` and `.jpg`, 1024 × 512, both carrying ProjectionType equirectangular, full size 1024 × 512, cropped full.
- **Comparison:** `compare.py`: exit 0, 18 cases, every case `notes` none. `--summary` exit 1: **27 failed marks, Plan 6's 20 (none cleared) and 7 new**.
- **Lens cases on the GPU:** `example7-dof`, `example7-panorama` and `example7-pendant-day` all rendered with `renderengine.type = "PATHOCL"` on the NVIDIA CUDA device (their `renderer.log`); none fell back to the CPU.

### BL-001: the sky behind the kitchen pendant (Step 1; [TH-55], [TH-56])

`skyBehindGlow:<case>` (`compare.sky_behind_glow`): of the pixels where the two renders' emission differs by more than half the larger (`of`), those with
the painted sky behind them in the glow-off render (`pixels`); over those, `maskDifference` (mean |`sky_mask` glow on − glow off|, bar `checks.skyBehindGlowMaskMax` 0.05)
and `darkerShare` (the share darker in the toned glow-on image than in the glow-off one by more than `checks.skyBehindGlowDarkerCodes` 3 codes in any channel,
bar `checks.skyBehindGlowDarkerShareMax` 0.01).

| Case | `pixels` of `of` | Plan 6 (0.7.0) | `maskDifference` [TH-55] | `darkerShare` [TH-56] | Mark |
| --- | ---: | --- | ---: | ---: | --- |
| `example7-pendant-day` | **3,635 of 8,244** | 3,694 of 7,431 | **0.0268 (pass)**, 0.7.0: 0.960 | **0.2514 (FAIL)**, bar 0.01 | **fails: Stop 1** |
| `example7-lamps-day` | 0 of 2,264 | | none | none | no mark (nothing to measure: its view puts no shade before the sky) |

TH-55 passes: the painted sky is back behind the pendant's shade (`sky_mask` within 0.027 of the glow-off render's, where 0.7.0's differed by 0.96). TH-56
does not. Whole frames, glow off | glow on, and a 4× crop with the darker pixels marked: `20261129-231803\plan7-frames\pendant-glow-off-on-whole.png` and
`pendant-crop-4x-off-on-darker-map.png` (Plan 6's before frame: `20261127-041543\plan6-frames\sky-behind-glass.png`).

**Stop 1: `skyBehindGlow:example7-pendant-day` `darkerShare` 0.2514 against the bar 0.01 ([TH-56]).** Diagnosis, read only on the run's `final.npz` and
`measure.npz` (the 3,635 pixels; codes are toned 8-bit values, glow off minus glow on, so positive is glow-on darker):

- **Per channel, which are darker:** share darker by more than 3 codes R 25.1 %, G 17.3 %, B 3.1 % (any channel 25.1 %, luma 19.4 %). Median (off − on) R −3,
  G −5, B −9 codes (glow-on is **brighter**: the glow lies on the painted sky); p90 R +29, G +10, B −7. The 914 darker pixels: median (off − on) R +25, G +8, B −7;
  p90 R +41, G +17, B +6. 74.9 % of the pixels are not darker by more than 3 codes in any channel; 72.1 % are at least as bright in all three.
- **Is glow-off's sky tinted by the glass?** Yes, on most of the set: on 2,588 of the 2,721 pixels that pass (95 %), the painted colour (`sky_colour`) is the same in both renders
  (linear ratio on/off within 2 %; median hue R/B 0.279 and G/B 0.589 in both). `sky_transmission` is the clearest-channel scalar in both renders by construction
  (median 0.125 on, 0.113 off), but the paint reads the per-channel tint (`sky_colour`), not that scalar, so the hypothesis "glow-off untinted, glow-on tinted" is not
  what the numbers show.
- **Where it differs:** 636 of the 914 are interior pixels (both masks above 0.95) whose painted tint differs (95 % of them in rows 404 to 414, the shade's lower edge;
  622 of the 914 lie in those 11 rows), where the glow-on painted hue is **more tinted** than glow-off's (median R/B 0.398 against 0.629, G/B 0.667 against 0.785) and
  `sky_transmission` is 0.16 on against 0.27 off (median ratio 0.60); mean (off − on) there R +23.5, G +6.6, B −7.9. The other 278 are rim pixels (a mask at or below 0.95:
  243 with the same painted colour, mean (off − on) R +23, G +14, B +8, so the rim's coverage and background differ; 35 with a different tint). Not examined: why the lower edge of the shade is clearer with the glow off
  (the glow-off glass is archglass with its reflections, the glow-on glass stop-glass, which spec §12 accepts as losing them; a likely but untested reason).
- **Darker on the clearest channel?** No: blue is brighter with the glow on by a median 9 codes; 3.1 % of the pixels (112) are darker in blue by more than 3 codes, all of them rim pixels (a mask at or below 0.95; none in the interior or the lower edge), which is itself above the 1 % bar. Leaving the 11-row lower edge out, 10.1 % of the remaining pixels are still darker in some channel.
- **So TH-56, as written (any channel, 3 codes), flags a real but local difference of the glass's hue** (a stronger tint at the shade's lower edge and at its rim,
  red and green lower, blue higher), not a loss of the sky behind the shade (TH-55 and the 72 % of the set at least as bright show the sky is there). No reading
  of the bar (blue only, luma only, without the lower edge) comes under 0.01.

Options (the brief's): **"Accept this miss"** / **"Judge it in the pendant verdict"** (Task 14 shows the shade, glow off beside glow on, whole frame and crops) /
**"Fix round"** (Task 14 Step 5's route; a fix would have to bring the stop-glass's tint at the shade's lower edge and rim to the glow-off render's, or the bar
be redefined, which the plan does not allow). **Closed 30 Nov: he chose “Judge it in the pendant verdict”, and the pendant verdict was Pass**
(Verdicts, below): he judged the shade, glow off beside glow on, whole frame and crops, so this miss is accepted by that Pass. The mark stays in `failed` (it is a
figure, not a rule of the rulebook); its definition is for review (backlog BL-089).

### Plan 6 kept (Step 2)

**Noise ([TH-52]): all 16 `noise:<case>` marks pass**, grain 0.0 and speckles 0 in every case (limits 3e-5 and 10); the lens cases have no Plan 6 render, so no
noise mark (a `summary` note); `nightGrainOverDay` null. **Glow on over glow off, the whole frame's `room` light** (bar 0.05): `example7-pendant-day` 0.9990,
`example7-lamps-day` 0.9998, `example7-lamps-night` 1.0110 (Plan 6: 1.0099), `alps-hotel-lamps-night` 0.9990.

**Calibration ([TH-50], bar `checks.lampLightChangeMax` 0.05)**: exit 0, 89 rows, none missed. The eight lamp rows, Plan 6's (`PREV_CALIB`) beside:

| Home | Patch | On | Off | Ratio | Within | Plan 6 |
| --- | --- | ---: | ---: | ---: | --- | ---: |
| `calib-lamp-bare` | ceiling | 0.03571 | 0.03289 | **1.0858** | **no** | 1.0535 |
| `calib-lamp-bare` | wall | 0.004732 | 0.004740 | 0.9983 | yes | 0.9986 |
| `calib-lamp-glass` | floor | 0.009667 | 0.009499 | 1.0177 | yes | 1.0145 |
| `calib-lamp-glass` | wall | 0.002891 | 0.002887 | 1.0014 | yes | 1.0101 |
| `calib-lamp-glass-opaque` | ceiling | 0.31273 | 0.31251 | 1.0007 | yes | 0.9924 |
| `calib-lamp-glass-opaque` | wall | 0.018553 | 0.018505 | 1.0026 | yes | 1.0050 |
| `calib-lamp-shade` | ceiling | 0.32126 | 0.32072 | 1.0017 | yes | 1.0033 |
| `calib-lamp-shade` | wall | 0.019885 | 0.019888 | 0.9999 | yes | 1.0005 |

**Stop 2: `calib-lamp-bare`'s ceiling is 1.0858, outside the bar** (Plan 6's run: 1.0535, also outside; the 5-seed rule passed it at a mean of 1.0482, sd 0.0130, seeds
1.0535 / 1.0550 / 1.0297 / 1.0402 / 1.0624). Plan 6 Task 11 Step 2's rule (spec §4 goal 2): render that home glow on and glow off at seeds 2 to 5; it passes when the
5-seed mean is within 0.05, or no further from 1 than 0.6.0's own mean (1.067, four seeds). **The coordinator ran the rule on 29 Nov** (Plan 6's driver and worker of `docs/audit/lamps-lit/plan6-seeds/`
on the installed renderer 0.8.0, the glow on and off at 128 samples, seeds 2 to 5 beside the run's own render; folder `plan7-seeds-20261129-234759\`, with its `seeds.json`; see the result below). Evidence read before it was run: the home has no sun and no sky,
so the loader adds none of Plan 7's (no `skymark2`, no `STOP_GLASS_ID`, no glow group): its `scene.glb` is byte for byte Plan 6's and its `scene.sh3d_render.json` differs only in `source.exportedAt`;
yet the glow-off render's own patch moved from 0.03354 to 0.03289 (−1.9 %) and the glow-on from 0.03533 to 0.03571 (+1.1 %), both at 128 samples: this patch is firefly-dominated and its single-render ratio moves by
about ±3 % on an unchanged build. The run's 1.0858 is 2.9 sd above Plan 6's 5-seed mean.

**The 5-seed result:** the ratios of glow on over glow off at the default seed (the run's own render), 2, 3, 4 and 5 are **1.0858 / 1.0939 / 1.0155 / 1.0559 / 1.0680, mean 1.0638,
sd 0.0308** (glow on 0.03571 / 0.03482 / 0.03232 / 0.03358 / 0.03289, glow off 0.03289 / 0.03183 / 0.03183 / 0.03180 / 0.03080). The mean is over the bar of 0.05, so the rule's first branch fails;
the second holds: it is **no further from 1 than 0.6.0's own mean (1.067, four seeds), by 0.003** (Plan 6's 5-seed mean was 1.0482, sd 0.0130, so it passed on the first branch).
**Closed, not asked:** the rule passes, by its 0.6.0 branch, so no question was put to Suhayb (Plan 6 Task 11 Step 2 asks him only on a fail). The patch is
firefly-dominated; the mean is up from Plan 6's and sits 0.003 inside the branch, so another seed set can fail it (backlog BL-095). The home's wall patch over the same five seeds reads 0.9976 to 1.0018.

**The failed marks against Plan 6's 20 accepted (`PREV\summary-first.json`):** all 20 still fail and none is cleared; the largest move in relative terms is `tm5:example7-dusk` 1.8556 → 1.7874 (−3.7 %, −0.068: one step of
the same size as Stop 3's), then `wallB:example7-dusk` −9.598 → −9.432 (−1.7 %); the other 17 move by at most 1.7 % of their figure (`cw1:example7-dusk` −1.6 %, `cw1:example7-twilight` +0.9 %, `wallB:example7-twilight` −0.8 %, the rest 0.5 % or less). Seven new:

| Mark | Figure | Bar | Case | Verdict |
| --- | --- | --- | --- | --- |
| `skyBehindGlow:example7-pendant-day` | darkerShare 0.2514 | at most 0.01 | pendant | Stop 1 |
| `tm5:example7-low-sun` | 1.9318 (Plan 6 2.0000) | 2 to 25 | **a case of Plan 6's run** | **Stop 3** |
| `tm5:example7-pendant-day` | 129.87 | 2 to 25 | pendant; passes on `example7-lamps-day` (5.51) | **Stop 4** |
| `cw1:example7-pendant-day` | 0.6901 | at most 0.25 | pendant; also fails, accepted, on `example7-lamps-day` (0.2547) | listed for Suhayb (brief: accepted) |
| `tm5:example7-dof` | 0.9318 | 2 to 25 | lens case | listed, not a stop |
| `cw1:example7-panorama` | 0.4644 | at most 0.25 | lens case | listed, not a stop |
| `whiteWall:example7-panorama` | 227.75 | 180 to 225 | lens case | listed, not a stop |

The pendant's `whiteWall` (214.46), `tm6` (0) and `ex1` (−0.077 stops) pass, and so do the dof's `whiteWall` (221.17), `cw1` (0.2048), `tm6` and `ex1` (+0.21 stops) and the panorama's `tm5` (24.08, near the bar's top 25), `tm6` and `ex1`.

**Stop 3: `tm5:example7-low-sun` 1.9318 against a bar of at least 2 (Plan 6: exactly 2.0000), a case of Plan 6's run.** Diagnosis: it is run-to-run noise, with no change in the build
(the case has no stop-glass: its mean luminance is 1.0005 and its room light 1.0003 of Plan 6's). TM5 is the 1st percentile of the display luma (index 7,864 of 786,432 pixels). Plan 6's image had **7,857** pixels below luma 2.0 and 164 at exactly 2.0000, so the percentile fell on 2.0000;
this run's has **7,897** below, so it fell on 1.9318 among the values just under 2.0: a difference of 40 pixels, 0.005 % of the frame, moved the figure by 0.0682. `example7-dusk`
moved by exactly that step (1.8556 → 1.7874) in the same direction, and `alps-hotel` and `alps-hotel-lamps-night` by 0.036 and 0.077 on unchanged builds. The mark sat on the bar's edge in Plan 6 ("passing, but near their bars": 2.000). Options (the brief's):
**"Accept"** (add it to the accepted marks as the noise it is) / **"Fix round"** / **"Move to the backlog"** (the bar on the 1st percentile of an image whose darkest shadows sit on a plateau). **Closed 30 Nov: “Accept”**: it joins the accepted marks as the noise it is.

**Stop 4: `tm5:example7-pendant-day` 129.87 against 2 to 25, a mark that does not also fail on `example7-lamps-day` (5.51 there).** Diagnosis: a property of the view, not of Plan 7. The pendant's frame (the shade against the garden door) has
no dark pixel: its minimum display luma is 39.3, its 1st percentile 129.9 (glow off 130.7), its median 192.6. Plan 6's 0.7.0 render of the same view, toned the same way, reads **131.2** (glow on) and **130.5** (glow off), and
`cw1` is 0.690 here, 0.691 glow off, 0.692 Plan 6's: the figures do not depend on the glow or on the release. Options (the brief's): **"Accept"** / **"Fix round"** / **"Move to the backlog"** (TM5 and CW1 are
frame-wide rules the pendant view is not built for). **Closed 30 Nov: “Accept”.** The pendant's `cw1` (0.690), which also fails on `example7-lamps-day`, is accepted by the brief and was listed for him (not asked).

### No change elsewhere (Step 3)

Every one of Plan 6's 15 cases (none has glowing glass before the sky picture in its view): `againstPrevious.meanLuminance` **0.9989 to 1.0007** and `room` **0.9989 to 1.0011** (bar 0.99 to 1.01): pass,
no stop. The extremes: `example7-dusk` mean 0.9989, `example7-lamps-night` room 1.0011, `example7-night` mean 1.0007.

### The lenses (Step 4)

- **The lens check and the Windows tests passed** (above); all three new cases rendered on the GPU.
- **`example7-dof`:** `paneNoise` (GPU) **0.222** against `example7`'s **0.194** (the bar `checks.paneNoiseMax` 1.0 is not a mark; SunFlow's figures 0.425 and 0.421); grain 0.0, `lightFlat16` 0. Its view is not `example7`'s (the camera
  (1.5, −6.1, 1.45) m against (0.86, −6.31, 1.64) m; the lens radius 0.01 m, focus 2.5 m, so the blur at infinity is 4 px). The window's sky share is small (rows 0 to 32): its mask edges are
  5.8 partial pixels wide per transition against `example7`'s 4.0, the wider rim the blur gives; a crop at 4× of each (`plan7-frames\dof-window-rim-4x.png` and `example7-window-rim-4x.png`, the picture left and the sky mask right) shows, by eye on those two crops, **no halo and no wrong
  coverage at the rims**; the mask speckles where the tree's leaves cross the pane, as the leaves do. The blurred parts (the sofa, the far wall, the window frames, the dark table top) show the denoiser's smearing (a painterly texture on the table), no bright dots at 1×; reported, not barred. Nothing goes to the backlog from this reading; the verdict (Task 14) is Suhayb's eye.
- **`example7-panorama`:** `final.png` and `final.npz` 1024 × 512; its seam ratio (Task 1's definition: mean |column 0 − column W − 1| over the interior's mean column-to-column difference, on luminance) **0.295** on the linear radiance of
  `final.npz` (0.279 on the toned 8-bit image; the seam mean 6.2 against an interior mean 21.1 and 95th percentile 62.8), against 0.598 in the spike and 3.80 for LuxCore's own unwrapped denoise; the plan's bar at most 1.0: pass. Its `paneNoise` 1.075 (SunFlow 0.934) is reported, not marked.

### Costs (Step 5)

Render s against Plan 6's, per case (no bar; the harness halts by time, so a sample count differs): `alps-hotel` 6.32 (6.49), `alps-hotel-lamps-night` 15.96 (15.99), `example7` 12.50 (13.20), `example7-dusk` 13.72 (11.73), `example7-lamps-day` 12.33 (12.12), `example7-lamps-night`
20.93 (20.71), `example7-low-sun` 12.52 (11.51), `example7-night` 21.31 (19.32), `example7-twilight` 12.32 (10.33), `modern-flat` 13.00 (11.09), `modern-flat-ceiling-off` 11.22 (11.33), `modern-flat-night` 22.10 (22.27),
`modern-flat-night-ceiling-off` 21.76 (22.27), `rent-A9` 23.09 (22.95), `tiny-flat-35m2` 11.48 (12.10): 0.95 to 1.19 times (on cases whose build did not change); the new cases `example7-pendant-day` 12.82 (glow off 11.97), `example7-dof` 12.57,
`example7-panorama` 8.59. VRAM: m3 peak 2,834 MB (Plan 6: 3,038), golden peaks 2,244 to 2,390 MB, the e2e peak 2,456 MB (Plan 6: 2,730); the spike's controlled A/B put the cost of the new outputs at +46 MiB at 1024 × 768. `load_s` at most 6.62 s (bar 10 s).
TH-04: m3 0.794 s, golden 0.46 to 0.80 s, e2e run 3 0.75 s: pass; **flag: one e2e run of three (run 2, GPU free) had a 1.04 s gap** (bar 1 s), which a re-run did not repeat; **closed 30 Nov: “Record as a flake”** (the same build, run 3, passed every check with the largest gap 0.75 s).


### Rulings made during execution

Each by content, with what it costs if it was wrong; the rows of `docs/decisions.md` (29 and 30 Nov) have the figures. The coordinator's unless an implementer is named.

1. **Task 1's implementer applied the plan's D1–D7 rules mechanically and the coordinator checked the figures** (the rules are fixed in the plan). The review's one Important (D1's figure
   did not say which channel it was taken on) was a docs-only fix, `399ca61`, whose 13-line diff the coordinator checked in place of a re-review. Cost if wrong: a wording slip in an audit file.
2. **Task 1's `pendant.json` records the bounding box of the pendant's pixel set** (x 358 to 627, y 354 to 443), so Task 11's crop `p7-pendant` did not have to recompute it. Cost: none.
3. **`lens_check.py` builds the environment scene itself** and does not import Task 1's, because a tool of `render-core/tools` must not depend on `docs/audit`. Cost: a small duplication.
4. **D6 (the panorama's wrap): Suhayb chose the stub-scene padded film, p 16, with `final.exr` staying LuxCore's own denoise** (29 Nov). Cost if wrong: for a denoised panorama `final.npz` is not
   the pixels of `final.exr` (the contract §13 says so).
5. **Task 2: a “sits-on” bulb alone gets nothing**, the brief's own rule. Cost if wrong: one test.
6. **Task 3: the tint behind a closed globe is kt² × T, not the brief's kt × T**: the camera ray crosses the globe's glass twice (the figure is exact: 1, 0.889, 0.756). Cost: one expected value.
7. **Task 3's review (Important): S = RGB − G darkened a part-covered rim pixel (glass over a wall) by up to (1 − s) × the wall on previews and undenoised finals; fixed in round 1**, `c662b58`, by a
   rebase from the sky-free pixels beside it, at the behind-glass pixels only. Cost if wrong: preview time; the rebase works on one bounding rectangle (two far-apart globes cost about 93 ms a preview, backlog BL-092).
8. **Task 4's review: the horizon tolerance is `checks.horizonErrorMax_rows` (0.1), not a constant of the tool**, because `lens_check`'s pass is AC-16-2's GPU verdict and spec §3 bars typed thresholds. Cost: one tunable key.
9. **Task 5: the rebase's radius grows with the blur, `checks.skyColourErrorMax` is 0.05 and `lens_check` starts at 64 px wide**, all accepted. Its review: the settle's dilation levels grew with `rim_px`
   (+0.75 GiB a preview at the default blur at 4096 px); fixed, `38468c2` (the settle keeps two levels, golden-identical; memory flat in `rim_px`, the time still grows 0.52 to 0.74 s, backlog BL-092), with an
   engine test of a Spherical job with glowing glass (23 glowing pixels), which had been unexercised.
10. **Task 6's review (Important): a failed wrap lost the render; fixed, `1a05ed0`**: LuxCore's own denoise stays in hand, the job ends `done` with the note `panorama edges not wrapped: ...`, the stub session has a
    5 s timeout. The coordinator checked the small engine hunk in place of a re-review.
11. **Task 7's review (Important): the contract and decisions row claimed the sky colour error 0.0013 at 1024; measured 0.031**, which was one pixel of LuxCore's film reading 1 + 1/32 of its colour
    (one sample too many). `lens_check.shared_error` counts an error only where the pixel's 3 × 3 neighbours carry it (0.00009 at 64, 256 and 1024), and both documents were corrected (`01a9815`). Accepted: the painted sky
    is analytic and a film outlier is not a sky error. Cost if wrong: `lens_check` misses a one-pixel defect.
12. **Task 11's review: the pendant case fails its mark when its shade covers no sky pixel** (no silent pass) and the test no longer types the bars (`99f326a`); **the look pages' GPU before column for the new
    cases comes from a stand-in of Plan 6's run**, in which `example7-pendant-day` is Plan 6's `plan6-sky-behind-glass` folder, so the column shows 0.7.0's lost sky (`docs/decisions.md`, 30 Nov). Cost: none (symlinks;
    `PREV` is read only).
13. **Task 12 started while Task 11's review was out, on sonnet and not haiku** (long multi-step failure handling). Its first `win_e2e.py` run failed under a game that held about 7 GB of VRAM and 80 % of the GPU;
    Suhayb closed it and Task 12 resumed. Cost if wrong: re-running `--summary` and the look pages if Task 11 changed (its last round, `99f326a`, landed before `compare.py` ran).
14. **Task 13: the 5-seed rule was run at once by the coordinator** (Plan 6's rule, mechanical), the crop check in parallel, and the stops batched for Suhayb after the independent work was done.
15. **Task 14: the verdict crops were corrected after a look at them** (`96c869d`: the near-edge crop `p7-dof-near` moved); the panorama's horizon crop was seen to be weak (blank wall at both edges) and goes to the
    backlog (BL-096): the panorama was judged in the viewer page with the saved files.
16. **Subagents returned their reports as text** (≤ 40 lines), the harness refusing their report files. Cost: coordinator context.

### Verdicts (Task 14, 30 Nov)

Suhayb installed plugin 0.4.0 himself (“Yes”) and confirmed the viewing conditions: **Ready**. He judged four things on
`20261129-231803\look\7-lenses.html` (GPU new, GPU before, GPU glow off on the pendant, SunFlow and YafaRay, each with its whole frame beside the crops), the offline viewer
`docs\tools\panorama.html` with the two saved files in `plan7-saved\`, and the look pages' index; `verdicts.json` is in the run folder. **All four Pass: no fix round, no backlog item for a fail, and the branch's
code stands as it is.**

| Verdict | Requirements | Page | What he judged | Verdict |
| --- | --- | --- | --- | --- |
| The pendant | BL-001 ([TH-55], [TH-56]) | `look/7-lenses.html#pendant` | `example7-pendant-day`: the shade against the garden door by day, glow on beside Plan 6's 0.7.0 render (the lost sky) and the glow-off render, whole frame and crops | **Pass**; it also settles the [TH-56] miss (`darkerShare` 0.2514, the hue at the shade's lower edge), per his stop answer |
| Depth of field | AC-16-1 ([TH-57]) | `look/7-lenses.html#dof` | `example7-dof` beside SunFlow's: in focus at 2.5 m (the table's middle distance sharp), the sofa, the far wall and the window frames blurred | **Pass** |
| The panorama | AC-16-2, AC-05-1 | `docs\tools\panorama.html` with `plan7-saved\example7-panorama.jpg` and `.png` | `example7-panorama` in the offline viewer: level horizon, no visible seam, windows painted | **Pass** |
| No change elsewhere | spec §1 | `look/index.html` | the look pages against Plan 6's run (GPU new beside GPU before): no change on the cases without a lamp before a window | **Pass** |

His answers to the stops (30 Nov):

| Stop | His answer | Outcome |
| --- | --- | --- |
| TH-56 `skyBehindGlow:example7-pendant-day` `darkerShare` 0.2514 | “Judge it in the pendant verdict” | accepted by the pendant's Pass |
| `tm5:example7-low-sun` 1.93 | “Accept” | accepted |
| `tm5:example7-pendant-day` 129.9 | “Accept” | accepted |
| the e2e 1.04 s frame gap | “Record as a flake” | recorded as a flake |
| TH-50 `calib-lamp-bare` ceiling 1.0858 | not asked | the 5-seed rule passed by the 0.6.0 branch (mean 1.0638, sd 0.0308; `plan7-seeds-20261129-234759`) |

**What the verdicts settle (spec §1):** the pendant's shade reads as the painted sky in the glass's hue with the glow on top ([TH-55] 0.0268 against 0.05; 0.7.0's 0.960), Depth of field renders as SH3D's thin lens ([TH-57] on
the spike's edges 0.15 px against 0.5), the Spherical lens renders a 2:1 panorama that saves with its 360° tags (the horizon on row 256.0 of 512, the sky colour error 0.00009, the seam ratio 0.295 against 3.80 for LuxCore's
own denoise), and nothing he passed before fails: `againstPrevious` mean luminance 0.9989 to 1.0007 and room light 0.9989 to 1.0011 on Plan 6's 15 cases (bar 0.99 to 1.01), all 16 `noise:<case>` marks, [TH-50] seven
of eight patches (the eighth by the 5-seed rule) and TH-04 pass. The 27 failed marks of `--summary` are Plan 6's 20 (none cleared) and seven new, of which three are closed by his answers above, `cw1:example7-pendant-day`
is the accepted `example7-lamps-day` mark's twin, and three (the lens cases') are listed below for him.

### For Suhayb's judgement

What stays for him to decide or to watch, each with its figures in the sections above. **Decided (30 Nov):** the four verdicts (all Pass); stops 1, 3 and 4 and the e2e flag, by the answers above; the plugin install.
Stop 2 was not asked (the rule passed). **Not yet asked: the branch's merge** (Task 17).

**To decide**
- **Listed, not asked: four failed marks on the new cases.** `tm5:example7-dof` 0.9318 (2 to 25), `cw1:example7-panorama` 0.4644 (at most 0.25), `whiteWall:example7-panorama` 227.75 (180 to 225) and `cw1:example7-pendant-day`
  0.6901 (the same rule fails, accepted, on `example7-lamps-day`, 0.2547). They are frame-wide figures on views that are not a whole room (a lens, a pendant); the by-eye verdicts on those frames passed, but TM5, CW1 and the
  white wall were not themselves asked of them. They stay in `failed`; backlog BL-094 reviews the bars. The pendant's `tm5` (129.9, “Accept”) is the same cause.
- **The shade's lower edge, [TH-56]:** the glow-off render draws the shade as archglass and the glow-on one as stop-glass, which loses its reflections (spec §12, accepted) and, at the lower edge, paints a stronger tint (median R/B 0.398
  against 0.629). He judged it by eye and passed it; whether that difference is the reflection loss is untested. The bar is for review before the workbook takes it (backlog BL-089, review.md §13).
- **The workbook proposals** (`docs/requirements/review.md` §13): [TH-55], [TH-56] and [TH-57] proposed with the runs' figures (TH-55 to TH-57 were free on 30 Nov; if the workbook takes them first the next free ones are used and renamed everywhere),
  [AC-16-1], [AC-16-2] and [AC-05-1] as built with the verdicts, notes on [AC-11-4], [AC-12-3], [TH-50] and [AC-41-3].

**Recorded, no decision needed**
- **The CPU's horizon is one row below the GPU's** (the environment camera's rays are one row too high on the CPU, spike D5): a CPU render of a panorama differs from the GPU's by that row. The GPU is the product, the CPU the fallback; the
  offset is named in `lens_check.HORIZON_ROW_OFFSET` and not corrected (spec §6.3).
- **`final.exr` of a denoised panorama stays LuxCore's own, unwrapped denoise** (D6): `Film.UpdateOutputFloat` refuses `RGB_IMAGEPIPELINE`, so the wrapped crop cannot be put into it; `final.npz` and `final.png` are the wrapped one,
  so for a denoised panorama they are not the pixels of `final.exr`. A re-tone reads `final.npz`, not the EXR.
- **Depth of field's grain:** `example7-dof` reads grain 0.0 and `paneNoise` 0.222 against `example7`'s 0.194 (no bar); its blurred parts (the sofa, the far wall, the window frames, the dark table top) show the denoiser's smearing, a painterly
  texture on the table, and no bright dots at 1×. Reported, not barred; he passed the verdict. The window's mask edges are 5.8 partial pixels wide per transition against 4.0 (the blur's wider rim), with no halo and no wrong coverage in the 4× crops.
- **The lens cases' marks:** the box marks (window, sky, wall, wall box) do not apply to `example7-dof` and `example7-panorama` and carry a note instead; the frame-wide marks that remain are the four above.
- **PATHCPU segfaults at `Start()` with an `INDIRECT_SPECULAR_TRANSMIT` output while the radiance clamp is on** (the spike's finding 2; any scene). An upstream LuxCore issue, nothing to do here: the renderer does not read that output (D4 took
  S = RGB − G), and the GPU engine takes it.

**To watch in use:** a lens radius's rims on edges well in front of the focus (`rim_px` is the blur at infinity, so a near edge, closer than half the focus, blurs wider than it says; unmeasured, backlog BL-093); a panorama
whose window crosses the seam is measured as two panes (the settle's box sums are not wrapped, BL-093); `calib-lamp-bare`'s ceiling ratio (BL-095); the wrapped denoise's note `panorama edges not wrapped: ...` (fail-soft);
the raw glow added over a denoised sky (BL-091).

**Left for the next plans:** the backlog's new items BL-089 to BL-097, from Plan 7 (BL-089 the TH-56 bar, BL-090 the id collision, BL-091 the glow over a denoised sky, BL-092 and BL-093 the sky layers' time and reach, BL-094 TM5 and CW1 on views that are not rooms, BL-095 the bare ceiling's ratio, BL-096 the panorama's horizon crop, BL-097 the reviews' minors), and the items the design created: BL-085 (an unlit material and another lamp's glow behind glowing glass), BL-084 (LuxCore's own cameras) and BL-081 (the lens picker). **The branch** `phase2-plan7-lenses` merges into `main` only with his OK (Task 17). The installed Windows renderer is 0.8.0, the plugin 0.4.0.

**Not done by choice**: no Fisheye (it renders as Default with its line and note: LuxCore has no fisheye camera, BL-084), no lens picker, no unlit materials or other lamps' glows behind glowing glass (BL-085), no `INDIRECT_SPECULAR_TRANSMIT`
output, no new eye rules (`docs/look-rules.md` is unchanged, spec §3), no change to the exporter, the schema or a protocol message (one note's text changed), and no re-run of any case after the verdicts.

**Cleanup after the merge** (under `%LOCALAPPDATA%\Sunroom\compare\`): `plan7-spike-20261129-005225\` (4.3 GB; the spike's scripts and figures are in `docs/audit/lenses/gpu-spike/`) and `plan7-seeds-20261129-234759\` (437 MB;
its result is in this section). `20261129-231803\` keeps its `plan7-frames\` and `plan7-saved\`; the look pages' index names the stand-in previous run, a folder of symlinks in the session scratchpad, which the pages do not need to open.

**Minors the reviews parked** (none moves a figure; the ledger of the branch's git-ignored workspace has each; BL-097): Task 1: the pendant's tint was not measured (Task 3's tests assume none), the S bias 1.19 (D4), the pixel set's
`DIFFER_CODES` tuned on this view, the VRAM +264 MiB of two different runs against the +46 MiB A/B, the new outputs untried on the environment camera until Task 5's engine test, an `os._exit` comment. Task 2: the second marker's block is a
near-duplicate of the first's, the `lamp_at=None` test is tautological, the BL-001 tests could move to their own file. Task 3: `rgb − glow` is built even with no rim, no test pins the window and non-rim pixels untouched. Task 4: `pixel_angle_rad` is the mean (hfov / W), so an edge pixel is narrower and `blur_at_infinity_px` understates the blur by about 0.6 px at the
image's edges; the quadrature in the predicted blur; a camera with no `lens` is the Default. Task 5: the `rim_px` 0 equality test is tautological. Task 6: the seam test's 95th-percentile bound is loose, a pad above the width is untested
in the interior, counting log lines is brittle. Task 7: a reviewer's doubt about protocol-v1.md's “two more notes” (the ledger: only `SKY_LENS_NOTE` new; `PANORAMA_WRAP_NOTE` came with Task 6's fix round `1a05ed0`, before the contract commit, so the text is probably right: to check) and the Depth of field 0.15 px being a rounding. Task 8: the label-wording test formats the
versions 0.2.0 and 0.3.0. Task 9: no controller test of a stopped or failed Spherical render, the tagged save holds the image twice, `ImageSaver` is 265 lines. Task 10: a tautological digest loop, a circular shape check, the `EXAMPLE7_DOF`
Javadoc says a 0.8.0 package (it is 27 Nov's, with the 0.8.0 loader), `dof_view` counts panes as far. Task 11: the lens cases' “no box figures” test cannot fail, `sky_behind_glow` tones twice.

**The suite** (the plan's `$SUITE`: `render-core/tests`, `test_compare.py`, `test_look_pages.py`, `test_lamp_views.py`, the known flaky tests left out with `-k`): **1,129 passed, 4 deselected** in 304 s on 30 Nov (Task 15),
the same count as Task 11's and Task 13's (Tasks 12 to 15 changed documents and no code).

## Plan 8: the gate dry run

Dates: 3–4 Dec 2026. Design: `docs/superpowers/specs/2026-12-03-phase2-plan8-gate-dry-run-design.md` (approved by Suhayb on 3 Dec, `e924462`); plan:
`docs/superpowers/plans/2026-12-03-phase2-plan8-gate-dry-run.md` (approved 3 Dec, `73d640f`). Code: branch `phase2-plan8-gate-dry-run` (a worktree; it merges into `main` only
with Suhayb's OK, Task 17, not yet asked). Renderer **0.8.1** (LuxCore 2.10.1, OptiX, the RTX 3070 Ti, 8,192 MiB, driver 621.01), installed on 3 Dec; plugin 0.4.0, unchanged;
protocol v1 unchanged. The run is the first run of `plugin/tools/gate_check.py` (the gate as one command, BL-005) over the whole pack: 18 comparison cases, the lens
cases among them, `rent-A9` from a frozen copy. Every folder named lies under `%LOCALAPPDATA%\Sunroom\compare\`; the images are not in git. This section holds the run and its
steps, the checks' figures, `rent-A9`, [TH-55] and [TH-56] against the dark-glow baseline, the gate page's counts, the verdicts with his words, the fail list and the kill
criterion, the findings for the backlog, the crop changes and the rulings. **The result: 13 of the 44 eye rules fail, and through them AC-13-1 and AC-15-2; the kill criterion
(at most 3 by 11 Dec 2026) is tripped. Suhayb decided on 4 Dec to finish Plan 8 as planned.**

### The run (3 Dec)

- **GATE** = `gate-dryrun-20261203-153937\` (`gate.json`, `logs\`, `windows\<CLASS>\`, the tools' JSON, `rollup.json`, `gate.html`, `questions.json`, `fails.md`, `verdicts.json`),
  **RUN** = `20261203-160240\` (18 cases, Standard, 1024 × 768, the panorama 1024 × 512; the look pages in `20261203-160240\look\`), **CALIB_RUN** =
  `20261203-161328-calibration\`. Previous run: Plan 7's `20261129-231803` (renderer 0.8.0), no case left out. Commit of the run: `5c09efe`. Started 15:39:37 on 3 Dec.
- **Renderer** installed from the branch on 3 Dec (`render-core/tools/install_windows.sh`): hello `0.8.1`, RTX 3070 Ti, driver 621.01, LuxCore 2.10.1; pre-warm 1.17 s and 0.85 s (the kernels were cached).
- **The first start stopped at `preflight`:** `Sunroom-0.3.0.sh3p` lay in SH3D's plugins folder beside 0.4.0 (the gate needs exactly one `Sunroom-*.sh3p`). On Suhayb's answer it was moved to
  `%LOCALAPPDATA%\Sunroom\old-plugins\` and the gate resumed with `--from preflight`.
- **No flake** (no part needed its rerun) and no missing reference (`missingReferences` none: `rent-A9`'s references were rendered in Task 11).

| Step | Status | Seconds | Parts |
| --- | --- | --- | --- |
| `preflight` | pass | 2.4 | renderer 1.0, GPU 0.1, commit 0.0 |
| `build` | pass | 341.2 | Gradle 18.7, pytest 322.5 (1,184 passed, 0 failed, 0 skipped) |
| `windows-tests` | pass | 220.9 | `AlignmentWinTest` 52.0 (3 tests), `SunShadowWinTest` 12.3 (1), `GpuPhotoWinTest` 156.4 (9) |
| `packages` | pass | 97.5 | `ComparisonWinTest` |
| `renders` | pass | 634.3 | `compare.py`, 18 cases |
| `calibration-packages` | pass | 14.0 | `ComparisonWinTest` (calibration) |
| `calibration-renders` | pass | 390.1 | `compare.py --calibration` |
| `marks` | fail-recorded | 60.8 | `--summary` 29.1 and 31.7 (the previous run's): 26 failed marks, 22 accepted by the ledger, 4 not |
| `checks` | pass | 342.3 | `lens_check` 4.2, `denoise_check` 160.1, `m3_check --golden` 151.5, `win_e2e` 26.4 |
| `look-pages` | pass | 194.7 | `look_pages.py` |
| `page` | pass | 0.1 | `gate.html`, `questions.json`, `fails.md` |

The seconds are the first full run's: **2,298 s, about 38 min** on the RTX 3070 Ti. `look-pages` and `page` were run again with `--only look-pages,page` after the crop changes of Tasks 13 and 14
(Task 13's rerun 193 s); `gate.json` keeps the last record, `look-pages` 201.8 s, `page` 0.1 s. The first roll-up (3 Dec): pass 22, accepted 22, fail 4, verdict 52, eye fails 0;
`questions.json` held 51 questions (44 eye rules, 4 marks, 3 criteria: AC-16-2, AC-19-1, AC-17-1).

### The marks

`compare.py --summary 20261203-160240` exits 1 with **26 failed marks**; 22 are on the ledger at figures within their kinds' tolerances, and **4 were not, each at the figure of Plan 7's run**:
`tm5:example7-dof` 0.9318 (2 to 25), `whiteWall:example7-panorama` 227.75 (180 to 225), `cw1:example7-panorama` 0.4644 (at most 0.25) and `cw1:example7-pendant-day` 0.6940 (0.6901 on 29 Nov).
Suhayb accepted the four on 4 Dec (BL-094; the ledger commit `fd32695`, 27 entries since), so all 26 are accepted. `grain` is 0.0 and `speckles` 0 in all 18 cases, so `nightGrainOverDay` has no
day grain to divide by (null). The dry run's `--previous` had nothing to compare: the gate's `previous\` held no case folders when the marks ran (cause not examined), so the marks against the previous run
(`noise:<case>` for the non-lamp cases, `nightW:<case>`) and `againstPrevious` are absent, and the look pages' GPU before column reads “not available: new case” (52 cells on `1-colour.html` alone).

### The checks' figures

- **`lens_check.py --device gpu`** (renderer 0.8.1): exit 0; the image 1024 × 512; the horizon on row **256.0** (expected 256.0); the sky colour error **9e-05** (bar `checks.skyColourErrorMax` 0.05).
- **`denoise_check.py`** (Example7's package, renderer 0.8.1): High denoised 133 samples (render 22.2 s, denoise 1.66 s); High without denoising 128 samples (`denoise_s` 0.0); the reference 540 samples,
  4.06 × High's (83.5 s), seed 7. **SSIM 0.9775** (0.9776 at the reference's exposure) against 0.4998 without denoising (0.504); the tool proposes [TH-13c] 0.97 (review.md has 0.94 from 20 Nov); no problems.
- **`m3_check.py --golden`** (4 tests, 0 failures; every render `done` on the GPU, speckles 0, grain 0.0; bars `checks.sceneLoadMax_s` 10 s and `reRenderFirstPreviewMax_s` 10 s):

  | Home | `load_s` | Render s | Total s | Largest gap s | Samples | VRAM peak MB | Second render: reused, first frame |
  | --- | --- | --- | --- | --- | --- | --- | --- |
  | `example7` | 6.632 | 12.363 | 25.301 | 0.764 | 69 | 3,763 | yes, 5.726 s |
  | `modern-flat` | 5.564 | 11.215 | 21.891 | 0.769 | 64 | 3,711 | yes, 4.253 s |
  | `tiny-flat-35m2` | 3.507 | 12.527 | 20.953 | 0.839 | 70 | 3,609 | yes, 4.203 s |
  | `alps-hotel` | 6.566 | 6.753 | 17.277 | 0.527 | 68 | 3,575 | yes, 4.888 s |

- **`win_e2e.py`** (all checks true, exit 0, no `\r` on stdout): hello 0.92 s (TH-02 5 s); the short render's first frame 1.18 s with the largest frame gap 0.76 s (TH-04 1 s), the long render's 0.58 s;
  Stop to finished **0.65 s** (TH-05 2 s); VRAM idle 2,278 MB, peak 3,270 MB, 2,249 MB after Stop (delta −29 MB, bar 100 MB); LuxCore 2.10.1, OptiX true.
- **Windows tests:** `AlignmentWinTest` 3/3, `SunShadowWinTest` 1/1, `GpuPhotoWinTest` 9/9; the re-tone (`AC_31_2`) took 0.317 s from `tone` to `toned` and 0.345 s to the new image at 1024 × 768 Draft ([TH-35] 2 s).
- **Calibration** (`calibration.json`, the four lamp homes twice, [TH-50] ±5 %): seven of eight patches within (bare wall 0.9984; glass floor 1.0219 and wall 1.0000; glass-and-opaque ceiling 0.9936 and
  wall 1.0195; shade ceiling 1.0029 and wall 1.0003); `calib-lamp-bare`'s ceiling **1.0662** (Plan 7 1.0858, Plan 6 1.0535). The 5-seed rule was not run again (BL-095).

### `rent-A9` (Task 11)

- **Frozen copy:** `compare\homes\rent-A9-20261203.sh3d` (copied in 8 s), SHA-256 `74eb683b8abe3a23400b61d0c979c494c68da1e60eabc160715ea10b3ffe8ed9`, 261,019,355 bytes; the home of 23 Nov was
  `a902f1f8dfb3…`, 316,344,901 bytes, so its hash had changed and its old references no longer applied.
- **References** (`ComparisonWinTest --select`, `-Dsunroom.compare.cases=rent-A9`, timeout 14,400 s): exit 0 in 8 min (14:16 to 14:24); **SunFlow 365.2 s** and **YafaRay 113.2 s**, cached as
  `compare\sunflow\rent-A9-74eb683b8abe-1024x768-day-home.png` and `compare\yafaray\...` (same name). **No SunFlow gap:** SunFlow finished in the first run, so the 4-hour fallback (`--no-sunflow`) was not needed.
- **Role: night became day.** The exported package's role was “observer camera, Default lens 120°, 23:00 Asia/Amman, ceiling light on” and is now “Default lens, 120° wide, day, sun 29°, ceiling light off”, so
  `rent-A9` counts as a day case (spec §6.5 item 4) and `nightGrainOverDay` loses the night case from Suhayb's home. `freeze_home.py set_role` did not report `changed` (finding F15).

### [TH-55] and [TH-56] against the dark-glow baseline (BL-089)

Renderer 0.8.1's `render --dark-glow` drew the lamps with the glow's gain at 0: LuxCore 2.10.1 accepted the zero gain, so the spec's fallback (a mean difference against the glow-off render) was not taken.
`example7-pendant-day`: over **4,065 of 8,331 pixels** [TH-55] `maskDifference` **0.0024** (bar 0.05) and [TH-56] `darkerShare` **0.00074** (3 pixels; bar 0.01): the mark passes, and the glow-off baseline's 0.0268 and 0.2514 of 29 Nov
(over 3,635 of 8,244) are gone. `example7-lamps-day`: 0 of 2,269 pixels (no painted sky behind its glowing glass), no verdict. `docs/requirements/review.md` §14 has the rewritten [TH-56] row.

### The gate page's counts (4 Dec)

Final roll-up of the 100 rows (30 criteria, 44 eye rules, 26 marks): **pass 59, fail 15, accepted 26, verdict 0**. Eye rules 31 pass, 13 fail; criteria 28 pass, 2 fail; marks 26 accepted.
After the final review's fixes (4 Dec, below): 102 rows (the TH-50 and `pack` rows added), **pass 60, fail 16, accepted 26**: TH-50 fails (`calib-lamp-bare` ceiling +8.4 %, and +6.6 % in the 3 Dec run, which the page had shown as pass), `pack` passes (all 18 cases rendered).
The criteria through their rules: AC-12-3 (CW5, CW6, EX2) pass, AC-13-1 (MT6, MT7) **fail**, AC-13-3 (MT9) pass, AC-14-1 (MT8) pass, AC-15-2 (MT3, MT5) **fail**; AC-16-2, AC-19-1 and AC-17-1 were asked as questions of their own.
TH-33 (largest `load_s` 6.632 s) and TH-34 (largest second first frame 5.726 s) pass.

### Verdicts (3 and 4 Dec)

Suhayb judged on `20261203-160240\look\` (`1-colour.html` to `7-lenses.html`), four questions at a time, with the options Pass, Fail (say where) and Can't tell. `verdicts.json` stamps every answer 3 Dec; the
round ran over 3 and 4 Dec (the AC-16-2 answer refers to the panorama saved on 4 Dec, the marks went on the ledger on 4 Dec).
**Asked again:** MT5 and MT9 (Can't tell, then better crops: MT5 **fail**, MT9 pass), LT6 and LT7 (Can't tell, then pass), AC-16-2 (Can't tell: “Old image, want today's”; `GpuPhotoWinTest` was run again on 4 Dec and its panorama
shown: pass). **Notes asked for and answered:** CW1, CW2, MT1, MT6, MT7, TM6, EX1, MT3, MT4, LT2 and IQ6 (where it fails), MT10 (pass, notes kept). His words, verbatim (CW1's shortened with “…”):

| Rule | What it says | Answer | His words |
| --- | --- | --- | --- |
| CW1 | One white balance for the whole frame; warm lamps stay warm | **Fail** | Fail; "fail with other important notes unrelated to the gate". Notes: Rent-A9 by day: the white wall under the pictures >> bluish cast on the wall under the middle frame, orange cast of the sun direct ray. Example7, sun at 15°: white wall >> radian warm to blue left to right. Example7 at dusk: white wall >> bluish cast. Example7 at dusk: the lamp-lit right wall and doorway: no lamps lit. Example7 in twilight, sun 2° below the horizon: the lamp-lit right wall and doorway >> warm walls no lamps lit. Example7 by day: white wall, the sun on part of it, skylight bounced on the rest and Example7 lamps by day: the wall the sun does not reach, lit by bounced skylight, with its uplight >> bliush … (the whole answer: `verdicts.json` and `fails.md`, 1,823 characters) |
| CW2 | The eye adapts only part of the way | **Fail** | Fail: "same notes as CW1", then "same as cw1" (the warm-to-blue gradient of the walls by day, the bluish bounced-light walls) |
| CW3 | Lamp colours: what each Kelvin value should look like | **Pass** |  |
| CW4 | Night interior with lamps only | **Pass** |  |
| CW5 | Sun colour depends on how high the sun is | **Pass** |  |
| CW6 | Sky, shadow and window-view colour | **Pass** |  |
| CW7 | The colour of an object must look like the object | **Fail** | Fail. bricks look  orange. not yellow orange |
| CW8 | Brightness changes colour in a predictable direction | **Pass** |  |
| TM1 | One global curve, no local tone mapping | **Pass** |  |
| TM3 | Path to white | **Pass** |  |
| TM4 | No hue skews (the "notorious six") | **Pass** |  |
| TM5 | Contrast: not milky, not crushed | **Pass** |  |
| TM6 | Highlight roll-off and headroom | **Fail** | Example7, sun at 15°: white wall, Example7 at dusk: white wall (example7-dusk), Example7 by day: white wall, the sun on part of it, skylight bounced on the rest (example7), Example7: the windows and the garden view (example7) garden umprella is a big lamp |
| EX1 | Middle grey and key | **Fail** | Too bright, washed out (the day frames are blown toward white; white walls with no shading) |
| EX2 | A daytime window shows the view, brighter than the room | **Pass** |  |
| EX3 | Typical light strengths | **Pass** |  |
| EX4 | Day interior: light falls off from the window | **Pass** |  |
| EX5 | Night interior: pools of light and dark falloff | **Pass** |  |
| MT1 | Albedo: nothing pure black or pure white | **Fail** | Fail (the table top). Notes: Modern Flat: "Black Dining table" (modern-flat) >> table top is black, Rent-A9 by day: the white wall under the pictures (rent-A9) >> picture frame black has odd shine on the left and right |
| MT2 | Energy conservation | **Pass** |  |
| MT3 | Reflections grow at grazing angles (Fresnel) | **Fail** | Rent-A9: marble floor (rent-A9) >> reflecctions are very storng and pale, looks ornage neon |
| MT4 | Metals: tinted reflections, no matt colour | **Fail** | 1 and 2: the arc lamp's chrome (matt grey or plastic, not mirror-like) and the brass fireplace insert (matt yellow or plastic, or reflects white) |
| MT5 | Roughness: highlight size and reflection sharpness | **Fail** | Fail (as noted). Notes: Rent-A9: marble floor (rent-A9) >> very bight ornage neon marbel and reflected to the kitchen cabinet.poor shadows. Example7: the dining table, glazed plates, cutlery and glasses (highlight size and sharpness) (example7) >> water glass cups shines like plastic, water bottel doesn't tell if it holds water, forks doesn't look metal they are light grey and looks mat. poor chair shadows |
| MT6 | Glass: a little reflection, mostly see-through, faint green with thickness | **Fail** | Fail (as noted). Notes: Example7: the windows and the garden view (example7) >>  glass so perfect it reflects nothing. Modern Flat: glass-fronted kitchen cabinet (modern-flat) >>  cabinate glass is grey tinted with reflections. Then: at night glass reflects room lamp modestly. but not room objects |
| MT7 | Window reflection against the view: the brighter side wins | **Fail** | Fail (as noted): at night, the room's lamps are reflected but furniture is not flected clearly in the glass |
| MT8 | Mirrors | **Pass** |  |
| MT9 | Sheer curtains and fabrics | **Pass** |  |
| MT10 | Lamps and lampshades | **Pass** | Pass, notes kept: lamp glass looks noisy in day (Example7 lamps by day: the wall the sun does not reach, lit by bounced skylight, with its uplight; screenshot); lamps on look unlit by day and at dusk (CW1 notes) |
| MT11 | Textures: no painted-in light, believable scale | **Pass** |  |
| LT1 | Shadow softness follows the light's size | **Pass** |  |
| LT2 | Sun patch on the floor | **Fail** | Not the window's shape (no sharp window shape with glazing bars) |
| LT3 | Skylight through windows | **Pass** |  |
| LT4 | Contact shadows and ambient occlusion | **Pass** |  |
| LT5 | Colour bleeding | **Pass** |  |
| LT6 | Light falls off with the square of distance | **Pass** |  |
| LT7 | Fill light: shadows in a room are never black | **Pass** |  |
| IQ1 | Noise | **Pass** |  |
| IQ2 | Fireflies (bright dots) | **Pass** |  |
| IQ3 | Denoiser blotches and smeared detail | **Pass** |  |
| IQ4 | Light leaks at wall, ceiling and floor joins | **Pass** |  |
| IQ5 | Shadow acne and overlapping surfaces | **Pass** |  |
| IQ6 | Floating shadows (peter-panning) | **Fail** | only: Whole frame (modern-flat) >> plant, table  and chairs. Whole frame (tiny-flat-35m2) >> no interleaving shadows because of multiple direction light traces |
| IQ7 | Banding | **Pass** |  |
| IQ8 | Jagged edges and moiré | **Pass** |  |

The criteria judged by eye on their own, and the four marks put to him (“Accept, or a fail for P2-9?”):

| Item | What it is | Answer | His words |
| --- | --- | --- | --- |
| AC-16-2 | The Spherical render's horizon and sky, its saved files tagged, the panorama opened in the viewer | **Pass** | Pass (today's panorama, renderer 0.8.1, saved by GpuPhotoWinTest on 4 Dec) |
| AC-19-1 | Ceiling light A/B: Modern Flat with and without the ceiling light, day and night | **Pass** |  |
| AC-17-1 | The aerial camera: rooms without ceilings or dimension lines, lit by sun and sky | **Pass** | Pass on the tests (the export tests are enough for this gate) |
| `tm5:example7-dof` | TM5: darkest 1 % of the depth-of-field frame, 0.9318 (bar 2 to 25) | **Accept** | Accept |
| `whiteWall:example7-panorama` | White wall of the panorama, 227.75 (bar 180 to 225) | **Accept** | Accept |
| `cw1:example7-panorama` | CW1 chroma ratio of the panorama, 0.4644 (bar at most 0.25) | **Accept** | Accept |
| `cw1:example7-pendant-day` | CW1 chroma ratio of the pendant frame, 0.6940 (bar at most 0.25) | **Accept** | Accept |

### The fails, and the kill criterion

- **13 eye rules:** CW1, CW2, CW7, TM6, EX1, MT1, MT3, MT4, MT5, MT6, MT7, LT2, IQ6; **2 criteria through their rules:** AC-13-1 (MT6, MT7) and AC-15-2 (MT3, MT5); **1 threshold** found by the final review's fix: [TH-50] (`calib-lamp-bare`'s ceiling patch, glow on over off, +6.6 % on 3 Dec and +8.4 % on 4 Dec against ±5 %, one seed each; BL-095). `fails.md` in GATE has each with his words and its page anchor.
- **Kill criterion** (the council's first, roadmap change log: more than 3 of the 44 eye rules failing by 11 Dec 2026 invalidates the budget's verdict and the fix work is sized from the fail list): **13 fails against at most 3, tripped**
  (`rollup.json`: `fails` 13, `max` 3, `by` 2026-12-11, `over` true). **Suhayb's call on 4 Dec: finish Plan 8 as planned** (the checkpoint, then the merge question). The plan's Task 17 slots each fail as a P2 item for P2-9 and
  puts the kill criterion's consequence into the merge question.

### Findings, to the backlog (at the checkpoint)

- **F1** (CW1, CW2 fail): white walls in bounced skylight bluish, a warm-to-blue gradient across the walls by day (`rent-A9` under the middle frame, `example7`, `example7-low-sun`, `example7-dusk`, `example7-lamps-day`).
- **F2** (MT10): lamps that are on (all 26 of Example7's) read as unlit by day and at dusk; SunFlow shows the fireplace sconce as a white spot.
- **F3** (EX, look): dusk (sun 4°) reads as midday; Plan 6's “mostly daylit, by design” is questioned by Suhayb.
- **F4** (TM6, EX2): `rent-A9`'s windows look like big lamps; `example7-low-sun`'s fence is a white block with no detail; `example7-lamps-day`'s sunlit wall is too bright to show detail.
- **F5** (LT4, IQ6): the dining table casts no shadow at night (`example7-night`) or at the low sun.
- **F6:** the kitchen behind the door left of the fireplace shows no light at dusk, unlike SunFlow (the ceiling light per room with a visible ceiling).
- **F7:** the backyard's items, details and colours look skewed (`example7` by day).
- **F8** (crops): the “lamp-lit right wall” crops of dusk and twilight are lit by the ceiling light, not by lamps: retitle.
- **F9** (TM6): the garden umbrella in Example7's window view looks like a big lamp; white walls at low sun, dusk and by day clip.
- **F10** (MT1, MT5): `rent-A9`'s black picture frame has an odd shine on its left and right sides.
- **F11** (MT10, IQ1): the glowing glass of Example7's uplight by day is noisy: white dots on the glass against the pale wall (Suhayb's screenshot, `example7-lamps-day`).
- **F12** (MT5, MT3): `rent-A9`'s marble floor is very bright, orange-neon, with its reflection on the kitchen cabinet; poor shadows.
- **F13** (MT5, MT4, MT6): Example7's water glasses shine like plastic; the bottle does not show whether it holds water; the forks are light grey and matt, not metal; poor chair shadows.
- **F14** (gate): `windows_test.sh` empties `plugin/build/windows-out` on each run, so the gate loses each Windows class's output; `GpuPhotoWinTest`'s saved panorama must be kept in `GATE\windows\GpuPhotoWinTest\`. Also AC_09_1's “killed renderer is gone” failed once on 4 Dec (an exit race).
- **F15** (tool): `freeze_home.py set_role` did not report `changed` for `rent-A9`'s night to day flip: the old role text says “23:00”, not “night”, and `_is_night` looks for the word.

Found while writing these records, not in the findings list above:

- **F16** (gate, fixed in Plan 8): the gate's `previous\` folder held no case folders when `marks` and `look-pages` ran: a comparison run holds no `case.json` (compare.py copies every package file but it), and `_previous_folder` linked only folders with one. Fixed test-first in `97640c6` (cases linked by `gpu/final.npz`; a home hash from `case.json` or `report.json`, which compare.py now records; with none, a local home's case left out), then `gate_check.py --only preflight,marks,look-pages,page` (4 Dec): 17 cases linked, `rent-A9` left out; **22 marks against Plan 7's run, all pass** (17 `noise:<case>`, every case's grain 0.0 and speckles 0; 5 `nightW:<case>`, e.g. Modern Flat at night Δuv 0.0000007 against 0.005); the look pages' GPU before cells show Plan 7's images; the gate page's counts unchanged (pass 59, fail 15, accepted 26).
- **F17** (mark): `paneNoise` of `example7-panorama` reads **1.075** against `checks.paneNoiseMax` 1.0 (SunFlow's 0.934), the same figure as Plan 7's run; no mark carries `paneNoise`, so the gate page does not show it.

### Crop changes (`plugin/tools/look_crops.json`)

- **Task 9** (`f9d8c40`): EX4's crops `e7-ex4` (Example7 by day) and `mf-ex4` (Modern Flat), BL-007; `p7-pano-horizon` moved to a stretch where a door frame crosses the horizon and a new `p7-pano-seam`, BL-096; the ceiling A/B verdict with its `ceil-*` frames, AC-19-1;
  whole frames for the 15 rules that have no crop; `notInPack` empty.
- **Task 13** (`24bc00e`): `a9-walls` moved from [304, 128, 564, 328] (curtains, ceiling light) to [0, 330, 230, 480] (the white wall under the pictures), `rent-A9` dropped from CW4, `a9-full` lost CW4 and EX5 (night rules) and “at night”, because
  the frozen copy renders by day from another camera; the four new crops checked on the dry run's images; “no crop yet” remains only on TM2 (automatic, not an eye rule).
- **Task 14** (`fd32695`): the re-asked rules got better evidence: MT5 `e7-table` and `mf-table`; MT9 `a9-curtains` and `ahl-curtains`; LT6 and LT7 `mfn-sconce`, `mfn-full` and the night whole frames.

### Rulings made during execution

Each one line, the coordinator's or the implementer's of the task named; the ledger of the branch's git-ignored workspace has the costs if wrong.

1. **Task 1:** the ledger accepts a dict mark's `darkerShare` only (`skyBehindGlow`); any other field past its own bar fails the mark, so the ledger never hides a fail it did not accept.
2. **Task 2:** AC-17-1 has no eye rule and no aerial case in the pack, so it gets a question of its own (Pass on its export tests, or a fail for P2-9).
3. **Task 2:** a mark's question has a third option, “It is a bar question” (answer `bar-question`; the row stays fail with `barQuestion`), which Task 14 Step 4 and spec §6.9 need.
4. **Task 2:** `roll_up` takes optional `tools` (each check part's JSON, for TH-33's and TH-34's largest figures) and `previous_rollup` (for “changed”); TH-33's and TH-34's status is the `m3-golden` part's.
5. **Task 2:** a step not run gives its criterion “n/a”; AC-24-1 passes when every step before `page` ended pass, flake or fail-recorded.
6. **Task 2:** the criteria map to eye rules as AC-12-3 to CW5, CW6, EX2; AC-13-1 to MT6, MT7; AC-13-3 to MT9; AC-14-1 to MT8; AC-15-2 to MT3, MT5 (self-reviewed against `requirements.md` and `look-rules.md`).
7. **Task 4** was taken before Task 3, so Task 11's Windows references (up to 4 h) started sooner; the two share only the `noSunflow` property.
8. **Task 4:** `role_text`'s fixture uses the package's real fields (`camera.lens`, `camera.horizontalFov_deg`, `environment.sun.elevation_deg`, `lights.ceiling`, `lights.area`); the plan's `yfov` and `aspect` are not in the schema.
9. **Task 4:** `freeze` copies to `<copy>.partial` and renames only after the hashes agree; a same-named copy with the same bytes is accepted, so a re-run is safe.
10. **Task 4:** the Java hash message and `noSunflow` have no WSL test (windowsTest sources run only on Windows; Gradle compiles them); Tasks 11 and 12 exercised them.
11. **Task 4:** the first suite run had two timing failures while Task 11's Windows run loaded the machine (`test_time_halt_counts_rendering_time_after_start_returns[0.0]`, `test_AC_31_3_white_balance_and_the_meter_cost_a_1024_x_768_preview_little`); both pass alone: never run the suite beside a Windows job.
12. **Task 11:** `set_role` flags night to day only when the old role says “night”; `rent-A9`'s said “23:00”, so the change (night to day, ceiling light on to off) was logged by hand (F15).
13. **Task 4:** `test_AC_12_3_window_frames_blend_without_a_halo` is a pre-existing flake (`render-core` unchanged from main; 3 of 4 runs alone failed at 3.0001 against 3): it goes into `config/gate-flakes.json` and the backlog.
14. **Task 3:** `Execute` takes an optional `stdin` (the preflight's hello needs `{"type":"bye"}`) and `Context` gains `local`, `appdata` and `to_windows`, which the plan's Context could not reach testably.
15. **Task 3:** `previous\` leaves out a case whose `case.json` `homeSha256` is not among the current declared home hashes (`scenes.json`, `local-scenes.json`), not by a case-to-home table; the same result for `rent-A9`.
16. **Task 3:** the `marks` step has the parts `summary` and `summary-previous`; the `renders` outputs' `missingReferences` is read from `compare.py`'s stdout JSON.
17. **Task 3:** `window_frames_blend_without_a_halo` is in `gate-flakes.json` and `$SUITE`'s `-k` leaves it out from then on (the gate's build step still runs it).
18. **Task 6:** the CLI dark-glow test finds the glow's pixels with the day fixture's globe against the ground (`sky_mask` < 0.01), since the sky picture is itself emission.
19. **Task 6:** `test_protocol`'s `RENDERER_VERSION` is pinned to 0.8.1 and `docs/protocol-v1.md`'s renderer row says 0.8.1 adds only the tools-only switch: no message, field or note changed.
20. **Task 6:** three test doubles of `camera_glow_props` in `test_lamp_glow` took five arguments and were widened for `emission_scale`, in a separate commit.
21. **Task 8:** `test_AC_12_3_a_job_below_the_horizon_paints_and_records_its_twilight_factor` failed once in the full suite (one sky-mask pixel 0.9985 against 1 ± 0.001), 3 of 3 alone, with `render-core` untouched: added to `gate-flakes.json`, to `$FLAKY` and, with the halo flake, to the backlog.
22. **Task 9:** `test_AC_41_2_every_plan_7_crop_names_a_verdict_and_a_case` pinned Plan 7's eight verdict crops and three verdicts; its constants were extended for the new `p7-pano-seam` and the ceiling verdict (four cases).
23. **Task 9:** `p7-pano-seam` is [−160, 380, 160, 512], not the brief's [−160, 196, 160, 316]: at the seam the horizon band is bare white wall with no edge to judge, so the crop sits on the wall–floor join (the brief's own alternative).
24. **Task 9:** `rent-A9` is left out of every `wholeFrames` list and `notInPack` is empty: the dry run renders its frozen copy by day, so Plan 7's night frame cannot stand for it, and each of the 15 rules is shown by another case (MT8 by `tiny-flat-35m2`'s dressing-table mirror).
25. **Task 13:** `a9-walls` moved and CW4 and EX5 were removed from `rent-A9`'s crops, the frozen copy rendering by day from another camera (CW4 keeps 8 crops, EX5 12).
26. **Task 14:** the gate saves no tagged panorama of its own (`windows_test.sh` empties `plugin/build/windows-out` on each run and the gate copies only the JUnit results); AC-16-2 was first to be asked on Plan 7's saved panorama, and on his “Old image, want today's” `GpuPhotoWinTest`
    was run alone on 4 Dec (the panorama test passed; AC_09_1's “killed renderer is gone” failed once, a known exit race, Plan 2 T13) and its `example7-panorama.png` and `.jpg` copied to `GATE\windows\GpuPhotoWinTest\panorama\` (F14).
27. **Task 14:** the re-asked rules got better evidence in `look_crops.json` (the crop changes above) and `LAMP_NIGHT_RULES` in `test_look_pages.py` gains LT6 and LT7.

### The final review (4 Dec)

A fresh whole-branch review (opus) found 2 Critical and 5 Important issues, all fixed test-first in `90df3d6` and `b10e70f` (suite 1190 then 1191 passed):
**C1** `calibration-renders` was judged by its exit code, and `compare.py --calibration` exits 0 on a miss, so the dry run's TH-50 miss (+6.6 %) showed AC-11-2, AC-11-3 and AC-19-1 as pass: the step now reads the JSON into parts `ratios` and `lamp`, and TH-50 has its own row;
**C2** a step no criterion reads (packages, look pages) could fail unseen: the page gains a steps table, `fails.md` lists every failed part no failing criterion names, and a `pack` row checks the run holds the 18 cases of `config/gate-criteria.json`'s `pack`;
**I1** `--from renders` now rebuilds its packages first; **I2** `--only` drops the records of the steps that read what it reran; **I3** the marks' previous column shows “—” for marks made against the previous run (noise, nightW) and “left out: its home changed” for a left-out case;
**I4** `freeze_home.py` replaced the worktree's symlinked `golden/local-scenes.json` with a file, so rent-A9's registration was in the worktree only: it now writes through the link, and the main checkout's file takes the entry at teardown;
**I5** preflight records each home's hash in `gate.json`, and a previous run with no hashes (the dry run's, made before `homeSha256`) takes them from the gate that rendered it, so the real gate compares rent-A9 against the dry run.
Eight minors are deferred to one backlog item. The dry-run gate was then updated without re-rendering the judged images: `--only preflight` (the homes' hashes) and `--from calibration-packages` (new calibration run `20261204-195102-calibration`, marks, checks, look pages, page; about 18 min), all steps pass but `calibration-renders` (TH-50) and `marks` (recorded, every mark accepted).

### What stays

- **Done here:** the workbook rows to copy (`docs/requirements/review.md`, “To copy into the workbook”: BL-010) and [TH-56]'s rewrite (§14); the workbook itself is Suhayb's.
- **Not yet:** the checkpoint (each fail and finding into the backlog, P2-8 into done, P2-9 next), the merge question and the merge (Task 17).
- **Installed:** the Windows renderer is 0.8.1, the plugin 0.4.0; nothing for Suhayb to install.
- **Left in place:** the dry run's folders under `compare\` (`gate-dryrun-20261203-153937\`, which holds the gate page and `verdicts.json`, `20261203-160240\` with its look pages, `20261203-161328-calibration\`, `homes\`, and the `rent-A9` references in `sunflow\` and `yafaray\`); nothing was deleted.

## Plan 9, part 1: the eye verdict page

Spec `docs/superpowers/specs/2026-12-05-eye-verdict-asking-design.md` (Suhayb, 5 Dec 2026), plan
`docs/superpowers/plans/2026-12-05-phase2-plan9-eye-verdict-page.md`, branch `phase2-plan9-eye-verdicts`, backlog item BL-136
(P2-9's first task: the dry run's 13 eye fails and 31 passes were answered by a man lost in about 60 % of the 51 questions, so
P2-9's fixes are sized from verdicts asked again, picture first). The fixes themselves are part 2 and wait for his answers.

### What was built

- `plugin/tools/eye_questions.py` and `eye_questions.json`: the question bank and its validation (a question's wording stays
  plain: no rule id and none of `PLAIN_BANNED`; every EYE rule is asked or declared `notEye`; every criterion with a question is
  asked; each box lies inside its image). CLI `check RUN` (the subject check), `import ANSWERS --gate GATE --run RUN` (the answers
  file from `%USERPROFILE%\Downloads` into the gate folder's `verdicts.json`, marks never touched) and `agree AI HUMAN --run RUN`
  (the blind AI pass against his answers).
- `plugin/tools/subject_check.py`: does a box show what its question asks about. A measured kind (`window-view`, `lamp-lit`,
  `wall-white`, `sun-patch`) is read from the case's own `final.npz`, `measure.npz` and package (the share of the box's pixels
  that show it must reach `shareMin` 0.5; a frame whose package has the sun off has no sun patch, share 0); a looked kind has no
  layer, so the check lists the boxes whose `seen` is null for Claude to look at, and `seen` is the day it was done.
- `plugin/tools/verdict_page.py` and `verdict_page.js`: `RUN/look/verdicts.html` (one picture and one plain question at a time,
  a one-click answer, an answers file the page downloads), with `verdicts-key.json` (which side of a pair is the GPU), `verdicts-blind.json`
  (the bank without the key, for the blind AI pass) and `look/boxes/` (each box's crop).
- `gate_page.py` and `gate_check.py`: a `notEye` status (counts neither pass nor fail); the kill criterion read from
  `config/gate-criteria.json` `kill` (a file without one keeps the council's); one `eye-round` question pointing at `verdicts.html`
  when the bank is used and the page exists, in place of the per-rule questions; the `look-pages` step runs `verdict_page.py` as
  part `verdict_page`, and the `build` step gains part `node` (`node --test plugin/tools/test_verdict_page_js.mjs`).

### The bank

15 pictures, 65 questions: 48 `looks` (does it look right?), 16 `which` (pick one of the choices) and 1 `pair` (two renders side by
side, which looks better, blind). `notEye` is empty: every EYE rule is asked, and AC-16-2, AC-19-1 and AC-17-1 are served. 74 boxes
across 16 subject kinds (wall 12, whole-frame 11, glass 9, fabric 8, floor 7, wood 6, sun-patch 5, shade 4, wall-white 3,
shadow-contact 3, and one each of brick, window-view, ceiling-join, metal, plant, mirror).

### The subject check's figures (run `20261203-160240`)

`eye_questions.py check` exits 0 with `failed` and `toLook` empty: every measured box passed its share bar, every looked box's crop
was looked at (`seen` 2026-12-05). Example7's sun-patch box shows a patch share of 0.452 over the whole frame against 0.0 for
`example7-night` (a sun-off frame gives 0, which the first version of the check missed: a night twin would have passed as the day's).

### Rulings

- **Pairs are blind.** Pair-only pictures come first in the bank, with neutral ids, so the frame is not seen on another question
  before the pair; while a pair is active the page hides the frame and the beside crop and shows only Left and Right; which side the
  GPU takes is one SHA-256 bit of `seed:qid`, so it is stable across rebuilds (the balance between sides was dropped). The blind file
  carries no key.
- **Bank bounds raised** to 10 to 15 pictures and 35 to 65 questions: one thing per question outranked the spec's "about 12 pictures,
  about 45 questions". `rent-A9` stayed in (15th picture) because the dry run's fails named it (MT1, MT3, MT5, TM6).
- **The bank was written by an Opus subagent that looked at the images** (the coordinator spot-checked crops: `a9-frame-A`,
  `mf-chrome-A` show their subjects), not by the coordinator, to keep the coordinator's context small: 44 EYE rules over 18 frames
  would not have fitted. A fresh wording review (Sonnet) followed and was applied; a `which` question on the frame's shining sides
  was added so Suhayb's own complaint is still asked.
- **Kill criterion**: it counts the re-asked verdicts, not the dry run's 13, and its date moved from 11 Dec to 12 Dec 2026 (a week
  after the page was ready, 5 Dec; `config/gate-criteria.json` `kill.by`; the roadmap's change log).

### Weakly served rules (kept, noted)

- **CW5** (no indoor sun patch at the low sun): asked on the garden paving, the frame's one low-sun surface.
- **CW6, LT3**: the nearest white surface in the pack is a beige tile, not white paint.
- Ceiling boxes use subject `wall`: the subject kinds have no ceiling kind.
- **MT9's sheer-curtain glow** is not in the pack (no camera shows a sheer curtain with daylight behind it): MT9 is asked on the alps
  hotel's red curtains as cloth only. Backlog BL-137.

### Backlog

BL-136 (this plan's item, in plan, slot P2-9), BL-137 (a camera that shows a sheer curtain with daylight behind it; P2), BL-138
(`config/gate-criteria.json`'s AC-17-1 question text says no case uses the aerial camera, but alps-hotel's camera is `top`; P3),
BL-139 (`verdict_page` leaves stale files in `look/img` and `look/boxes` on rebuild; P3).

### The re-ask (6 Dec 2026)

Suhayb answered the page on the dry run `20261203-160240` (build `afeca38508f8`; saved `answers-20261203-160240.json`, 64 of 65
answered, `a9-frame` left blank). Three answers had words pointing at another problem than the question's; asked as multiple
choice, he ruled: `e7-edges` no haze, the frames do not read as metal (a metal finding, into BL-110); `mfn-fill` the plant's far
side is too bright, not black (LT7 passes; finding BL-145); `tf-chair` looks a normal white chair (pass). The corrected file is
`<run>/look/answers-suhayb.json`, imported with `eye_questions.py import` into the dry-run gate's `verdicts.json` (backup
`verdicts-20261203.json`; `unknown` and `cantSee` empty, so Step 4 had nothing to re-ask), and `gate_check.py --only page` rebuilt the
page.

| | Rules |
| --- | --- |
| Fail, held from the dry run (7) | CW1, CW2, CW7, MT3, MT4, MT7, IQ6 |
| Fail, new (6) | CW6, LT3 (one question, BL-140), EX2 (BL-141), LT1 (BL-142), IQ4 (BL-143), IQ8 (BL-144) |
| Dry-run fail, now pass (4) | TM6, MT5, MT6, LT2 |
| Undecided, Not sure (5) | EX1, MT1 (dry-run fails), CW5, CW8, TM3 |
| Pass | 26 of the 44 EYE rules |

13 eye fails, the same count as the dry run, so the kill criterion (more than 3 by 12 Dec 2026) is still over. The pair
(`mf-floor-pair`) was answered for SunFlow's floor: evidence under MT3. CW7 now fails on Modern Flat's table top (black, its edges
grey), not on Example7's bricks, which passed.

**Agreement with the blind AI pass** (`eye_questions.py agree`, against the corrected file): 40 of 57 answers both gave (70 %); by
kind looks 31 of 45, which 9 of 11, pair 0 of 1. By subject: fabric 6/7, wall 7/9, whole-frame 6/9, glass 5/8, floor 2/5, wood 3/3,
shade 3/3, wall-white 2/3, sun-patch 2/2, shadow-contact 1/2, plant, mirror, window-view 1/1, brick, ceiling-join, metal 0/1. The
AI said Not sure on `dof-contact` and `a9-marble`. No subject or kind reaches 90 % on at least 5 questions, so under the plan's
rule the AI answers nothing at the real gate: every eye verdict stays Suhayb's. The AI was harsher on brightness and light spread
(`e7-spread`, `e7n-pools`, `l7d-white`, `a9-glare`) and missed what Suhayb saw in materials (`mf-chrome`, `p7-door-shine`,
`mf-colours`, `tf-stripes`).

### What stays

- **Not yet:** P2-9's sizing against the 13 fails (part 2), the checkpoint and the merge. The answers, the import, the blind AI
  pass and the fail list are done (The re-ask, above).

## Plan 9 part 3: the settings review (BL-135), first results (7 Dec 2026)

Review folder `%LOCALAPPDATA%\Sunroom\compare\settings-20261206-211743\` (30 cases: the pack's 18 and the three off-pack
homes `bedroom`, `factory-house`, `modern-office`, each by day and night, from two views). 17 runs on renderer 0.8.2
(RTX 3070 Ti, Standard): the baseline, the seed run (`--seed 7`) and 15 families at their defaults, 21:24 to 02:31 with
a stop at 00:49: C: was full (each run about 8.6 GB). The runs' `scene.glb` copies, `final.exr`, `preview.png` and `lux/`,
which nothing reads after the render, were deleted to free 58 GB, and the rest ran one family at a time.

**Seed noise.** The plan's check (raise ΔE00 until the seed run differs on under 0.5 % of every case's pixels) could not
pass: the seed run differs on 0.818 of `bedroom`'s pixels at ΔE00 3, 0.38 at 6, and still 0.66 at 32-pixel blocks (the
denoiser's blotches move with the seed). And three cases are not repeatable even with the same seed: in every family run
`rent-A9` differs on about 0.55, `example7-panorama` 0.47 and `modern-office-night` 0.43. Ruling R17 (`docs/decisions.md`,
7 Dec): ΔE00 3 stays; a case is visible when its share is at least 1 % above its own repeat-noise floor, the median of its
share over the family runs. Candidate pairs fell from 63 to 11 asked (24 visible, the rest on fitted homes, where no pick
can keep a setting).

**Outcomes (Rule A, before Suhayb's picks).** Kept on marks: `adaptation`, `sky-texture-gain`, `sky-bounce`,
`albedo-floor`, `sky-settle`. Dropped: `roughness-floor`, `meter-min-share` (no visible change, no mark), and
`neutral-albedo-ratio` and `sits-on-glows` (visible only on their own fitted homes). His picks decide `night-clamp`,
`night-samples`, `direct-light-floor`, `bulb-mesh-radius`, `bulb-fraction` and `lamp-classes`: 11 pairs in
`pairs-1\look\verdicts.html`.

**Second views.** All three cameras are inside their homes; none moved. `bedroom-view2` is the empty Nappali with three
windows; `factory-house-view2` a level-2 bedroom with no roof modelled over it, so the sky shows above its gable wall;
`modern-office-view2` the open office with its glazed wall and pendants.

**Seen on the way:** `bedroom` by day renders with large coloured blotches on its walls at Standard (a dark room, few
samples per unit of light); backlog.

### Plan 9 part 3: picks, the cap, the interaction check and renderer 0.9.0 (7 Dec 2026)

Run folders are under `%LOCALAPPDATA%\Sunroom\compare\settings-20261206-211743\` (`review.json`, `runs\`, `pairs-1\`,
`overrides\`); each run is a `compare.py --tag settings-<name>` folder next to it. Decisions: `docs/decisions.md`, the rows
of 7 Dec (the outcome, the cap, Small-flat, the interaction check, the known gaps, the extra runs, 0.9.0, the reference
luminance and the base run's misses).

**His answers (7 Dec).** `pairs-1` (11 pairs, 12:12): 4 the default's picture, 3 “look the same”, 4 not sure, none today's.
The cap is 0.85. `Small-flat-35mq` is the pack's `tiny-flat-35m2` (“yes same home”; the two exports are 8 bytes apart), so the
review keeps three off-pack homes. “Drop both” for the night clamp and the night samples. The four questions on the base run
(the white walls, the night darks, the two others and TH-50's bare lamp) were each answered with the recommended accept.

**Outcome (rule A, after his picks).** Kept at their fitted values: `adaptation`, `sky-texture-gain`, `sky-bounce`,
`albedo-floor`, `sky-settle`. Shipped at their ledger defaults: `roughness-floor`, `night-clamp`, `night-samples`,
`direct-light-floor`, `meter-min-share`, `neutral-albedo-ratio`, `bulb-mesh-radius`, `sits-on-glows`, `bulb-fraction`,
`lamp-classes`. Evidence per setting: `config/settings-ledger.json` (`verdict`, `evidence`) and the decisions row.

**The cap and the interaction check.** Cap-only `20261207-122222` (the cap 0.85 on the 0.8.2 baseline), then the interaction
run `20261207-123746` (every dropped default and the cap), judged against it. Marks: `cw1` on `example7`, `example7-dof`
and `example7-lamps-day` (0.440, 0.555, 0.311 against 0.204, 0.203, 0.242 cap-only), `cw1:rent-A9` 0.257, `b:modern-flat-night`
0.701 and `tm5:modern-office-view2-night` 1.566 (2.706 cap-only). Halves: `half-night` `20261207-125412` (the two night
settings and the cap) reproduces the TM5 (1.566), `half-rest` `20261207-130815` (the other eight and the cap) the three
Example7 `cw1` marks; so the TM5 is the night pair together on one home, the Example7 `cw1` marks are
`neutral-albedo-ratio`'s own effect on its fitted home, and `cw1:rent-A9` and `b:modern-flat-night` are noise. The tunables were
written at 13:51.

**Renderer 0.9.0 and plugin 0.4.1.** The defaults of the ten dropped settings and the cap are in `config/tunables.json`;
`roughnessFloor` 0 is packed into the plugin's export config, so the plugin goes to 0.4.1 (`Sunroom-0.4.1.sh3p`; Suhayb installs
it, CLAUDE.md, Install plugin locally); the protocol is unchanged, so `MIN_RENDERER` stays 0.8.0. The renderer was installed
on Windows (0.9.0, with its tunables checked). Calibration `20261207-143044` on 0.9.0 against 4 Dec's `20261204-195102` (no 6 Dec calibration run
exists): ceiling over point 0.6560 on the floor and 0.6563 on the wall (4 Dec 0.6561), so `kCeilingFactor` and the plugin's
light constants stay; every ratio row within its bar; TH-50's `calib-lamp-bare` ceiling 1.1519 (4 Dec 1.084), outside the
5 % bar, accepted by Suhayb on 7 Dec and recorded in BL-095 (the larger bare-bulb sphere of the `bulb-fraction` default is the
likely cause). `tone.referenceLuminance` is 124.09 (213.646, 13.942, 34.541 and 1858.829 on the interaction run, median 124.09; the
method gives 159.74 on the baseline run against Plan 3's 159.71).

**The base run** `20261207-155642-settings-base` (renderer 0.9.0 as installed, the shipped export, the 30 cases, 14 minutes).
`compare.py --summary` against the baseline `20261206-212412-settings-baseline`: 47 marks outside their bars, the interaction
run's 47 (the new reference luminance changes none). Fixed against the baseline: `skyBehindGlow:example7-pendant-day`,
`tm5:example7-panorama`, `whiteWall:example7-panorama` and `tm6:factory-house-night`. Under the ledger `config/gate-accepted.json`
as of the commit before the acceptances, 37 were not accepted; Suhayb accepted 15 (8 new: the white wall on `example7`,
`example7-dusk`, `example7-low-sun`, `modern-flat`, `modern-flat-ceiling-off` and `modern-office`, TM5 on
`modern-office-view2-night` at 1.64 and `cw1:rent-A9` at 0.259; 7 re-accepted at today's figures: the white wall on
`example7-twilight`, `wallB` on `example7-dusk` and `-twilight`, TM5 on `example7-night`, `-lamps-night` and `-dof`, band b on
`example7-night`), leaving 22 by the gate page's rule (`gate_page.mark_status`). Eight of the 22 are `cw1` marks that the coordinator's first comparison missed: it summarised the baseline with today's settings, and `--summary` measures `cw1` on the white point's own pixels, which `tone.neutralAlbedoRatioMax` picks. Measured at the settings it was rendered with (its run folder given the 14 old values as `tunables-override.json`), the baseline has 17 fails. The eight: `example7` 0.440 and `example7-dof` 0.557 (baseline 0.217 and 0.208, bar 0.25), and past their accepted figures `example7-dusk` 0.606 (baseline 0.571), `example7-low-sun` 0.706 (0.364), `example7-twilight` 0.652 (0.516), `example7-lamps-day` 0.317 (0.255), `modern-flat` 2.275 (1.641) and `tiny-flat-35m2` 0.984 (0.713). The cap-only run gives 0.204 and 0.203 on the first two, so dropping `neutral-albedo-ratio` (rule A: its only mark was on Example7, the home it was fitted on) accounts for them, and the wall cap adds to some. Suhayb accepted the eight at today's figures too (7 Dec, “Accept at today's figures”), so the ledger holds 37 marks and the base run has 14 fails, all fails of the baseline at its own settings: 13 on the off-pack homes (`bedroom`, `factory-house`, `modern-office`) and `tm5:example7-pendant-day`. BL-151, which the records task opened for the eight, is dropped; the by-day white point on coloured surfaces stays with the white-balance work (BL-103, BL-132).

**Tests (Task 14, before the base run).** The renderer suite and the gate's pytest set: 1659 passed, 2 failed: one known
flake (`sky_colour_image_matches_the_rendered_sky[96-64-forward0-up0]`, 3 of 3 alone) and
`test_BL_001_a_0_7_0_final_npz_retones_as_before`, which pinned the shipped reference luminance and now passes 0.7.0's 159.71
explicitly (fixed). `./gradlew test` and `checkSettingsLedger` pass (the plugin's tests 453 at Task 13). Review rule learnt: run
nothing else on the machine during a review run (a render that shared the CPU with the pytest suite got 2 samples in its
time halt and read as an outlier).

**The fingerprint.** `render --tunables` does not extend the scene cache's fingerprint (spec §5.1 asked for it): the CLI builds
one scene in one process, so a scene built under one set of overrides is never reused under another; the protocol has no
message for overrides. Recorded in the decisions row of 6 Dec.

### What stays (part 3)

- **Suhayb's steps:** install `Sunroom-0.4.1.sh3p` (CLAUDE.md, Install plugin locally); the renderer 0.9.0 is already installed.
- **Backlog from this part:** BL-147 (the bare bulb's sphere past its stick, AC-11-4), BL-148 (the glass-opaque lamp has no
  glowing cover), BL-149 (`bedroom` by day: blotches at Standard), BL-150 (the albedo cap's LRV reference), BL-151 (`cw1` after
  `neutral-albedo-ratio` was dropped; dropped the same day, Suhayb accepted the eight), BL-152 (no test for the unowned exporter-clamped key message) and BL-153 (the settings
  review tools' parked review notes); BL-095 gains 1.152.
- **Not yet:** the rest of P2-9 (white balance, bounced light, window and sky, the small items), the checkpoint and the merge.

## Plan 9, the white balance group: re-asked on 0.9.0, the redesign withdrawn (7 Dec 2026)

A design for a fixed daylight white blended toward the lamps (`docs/superpowers/specs/2026-12-07-phase2-plan9-white-balance-design.md`)
was drafted from the 6 Dec fails and reviewed by a council, whose first check (does today's failing picture fail the new
sun-patch mark?) showed the premise had moved at 0.9.0. Re-asked on the base run's images (a seven-question subset page,
`compare\20261207-155642-settings-base\look\verdicts.html`, bank `wb-bank-20261207.json`, answers
`answers-wb-reask-20261207.json`):

| Question | 6 Dec (0.8.x) | 7 Dec (0.9.0) | Expected |
| --- | --- | --- | --- |
| Low sun, the wall out of the sun (ls-wall) | cream | white | white or very faintly warm |
| Low sun against midday (ls-warmth) | cooler, bluer | cooler, bluer | a little warmer |
| Pendant by day, the walls (p7-walls) | cream | cream | white or very faintly warm |
| Tiny Flat, a tint over the picture (tf-cast) | greenish | greenish | natural |
| Rent-A9, the marble patch (a9-tint) | pale orange | not sure | white or very faintly warm |
| Shade against the sunlit floor (dof-shade) | the same, darker | the same, darker | a little bluer |
| Night, the wall by the lamp (l7n-wall) | creamy warm | white | creamy warm |

White points (CCT, Duv) 0.8.x → 0.9.0: example7 4,861 → 5,073 K; low sun 7,454 → 6,757 K; pendant by day 5,171 K
+0.0118 → 5,523 K +0.0099; Tiny Flat 6,148 K +0.0065 → 6,786 K +0.0056; lamps at night 4,670 → 4,684 K. Outcome and
next steps: `docs/decisions.md`, 7 Dec 2026 (white balance kept). The subset page was built with a scratch wrapper that
skips the bank's coverage checks; its first build reused the dry run's run name, so the page loaded the 6 Dec answers
from the browser's storage (BL-156).

## Plan 9: the off-locus white points diagnosed (8 Dec 2026)

Why Example7's pendant view by day (W 5,523 K, Duv +0.0099) and Tiny Flat (6,786 K, +0.0056) sit off the locus. Read
from the settings review's base run `compare\20261207-155642-settings-base` (renderer 0.9.0; `final.npz`,
`measure.npz`, the packages), with `white_point.py`'s own functions; then three Tiny Flat renders at `--seed 7`
in `compare\diag-wp-20261208-184932\` (the package as exported, the ground texture replaced by a grey of its mean
luminance, the sky picture replaced by its own luminance). Scratch scripts, not kept.

1. **Through glass (BL-157).** Behind window glass LuxCore's `ALBEDO` blends the outdoor surface with the room
   reflected in the glass (Tiny Flat's window shows the reflected paintings), while `DIRECT_DIFFUSE` carries the
   sunlit surface, so DIRECT / ALBEDO keeps the grass's green: Duv +0.02 to +0.05 there. The pendant view's door
   glass covers about 8 % of the pixels and 22 % of W_d's weight; leaving the door out moves W_d from +0.0099 to
   +0.0057. The same sun seen with no glass reads +0.001. The window and door glass is neutral grey (0.82), so it is
   not a tint.
2. **Scant direct light (BL-158).** On the pendant view's walls and ceiling direct light is about 0.1 % of the light
   (Y 0.4 against 350); what direct there is comes mostly from the lamps' SH3D colours (Duv +0.006 to +0.010). The
   bounce is 5,316 K, +0.001, and the sky-bounce rule only moves W toward a higher CCT, so W stays at W_d (6,301 K,
   +0.0057 without the door). The walls come out at Duv −0.006 (warm, faintly pink), SunFlow's and YafaRay's at +0.005.
3. **The lawn (BL-132).** Tiny Flat's ground texture is saturated grass (linear mean 0.078, 0.135, 0.011):

   | Variant | W_d | Bounce on the back wall (indirect / A) | Back wall in `final.png` |
   | --- | --- | --- | --- |
   | as exported | 6,295 K +0.0056 | 7,130 K +0.0101 | 6,224 K +0.0117 |
   | ground grey | 5,865 K +0.0017 | 7,444 K +0.0048 | 6,257 K +0.0095 |
   | sky picture neutral | 6,221 K +0.0056 | 5,550 K +0.0077 | 5,338 K +0.0094 |

   SunFlow and YafaRay: the back wall +0.0049 (sRGB white is +0.0033). The rest of the green with a grey ground is
   partly the cream paint (albedo 0.84, 0.83, 0.71) and partly the 24 Nov rule (W does not follow a tinted bounce).

Also seen: some off-pack review views have very cool white points, 9,268 to 11,863 K, with direct light 0.3 % to 7 % of
the measured light (BL-159, open). Next: a short design for BL-157 and BL-158; BL-132 waits for why SunFlow's bounce is
less green.

## Plan 9: the white point by day follows the bounced light (BL-157, BL-158) (9 Dec 2026)

Renderer 0.10.0 (plan `docs/superpowers/plans/2026-12-08-phase2-plan9-white-point-bounce.md`, Task 7). Every run on the
installed renderer, RTX 3070 Ti, Standard, 1024 × 768, the 30 packages of `compare\settings-20261206-211743\packages\`
(`--cases-root`), against the 0.9.0 base `compare\20261207-155642-settings-base`. Runs (slimmed): control
**`20261209-010800-wp-control`** (`whitePoint.dayFollowsTotal` and `whitePoint.maskGlass` false), new **`20261209-012312-wp-total`**
(the defaults: W = W_t by day, glass left out of W, the meter unmasked), exposure **`20261209-013535-wp-meter`**
(`tone.meterMasksGlass` true), **`20261209-014755-wp-draft`** and **`20261209-014914-wp-high`** (three cases).

A first control run, `20261209-000557-wp-control`, was thrown away: a game was running on the GPU (60 % use), the
renders took 3 to 12 times as long, twelve cases stopped on their time halt with fewer samples, and W moved up to
0.0041 Δuv from the base, nights included. Rendered again on an idle GPU (the chain watched for the game every 30 s).

**Control (step 2).** Every case's W within 0.00014 Δuv of the base (bar 0.0005), the EV within 0.031, the render
times equal (reading the glass layer costs nothing measurable); `--summary --previous` base: no mark flips, every
`nightW` and `noise` mark passes. The switches off reproduce 0.9.0.

**The new run (step 3).** W per case, base → new (Krystek CCT and Duv), the Δuv between them and the EV change
(`metered_luminance`, stops):

| Case | Before K / Duv | After K / Duv | Δuv | EV |
| --- | --- | --- | --- | --- |
| alps-hotel | 4,641 / +0.0011 | 5,524 / +0.0008 | 0.0125 | +0.001 |
| bedroom-view2 | 6,370 / +0.0008 | 7,927 / +0.0027 | 0.0117 | -0.000 |
| example7-low-sun | 6,757 / +0.0045 | 8,357 / +0.0070 | 0.0113 | -0.000 |
| factory-house-view2 | 11,863 / +0.0016 | 8,995 / -0.0031 | 0.0109 | +0.000 |
| modern-flat-ceiling-off | 6,057 / +0.0023 | 7,073 / +0.0055 | 0.0096 | -0.002 |
| example7-dusk | 7,542 / +0.0035 | 8,917 / +0.0080 | 0.0091 | +0.001 |
| example7-pendant-day | 5,523 / +0.0099 | 5,357 / +0.0012 | 0.0090 | -0.000 |
| factory-house | 5,396 / +0.0010 | 6,059 / +0.0015 | 0.0075 | -0.000 |
| tiny-flat-35m2 | 6,786 / +0.0056 | 7,198 / +0.0122 | 0.0074 | +0.000 |
| bedroom | 5,782 / +0.0060 | 5,921 / +0.0018 | 0.0046 | +0.024 |
| example7-twilight | 6,966 / +0.0036 | 7,456 / +0.0056 | 0.0042 | +0.000 |
| modern-office | 6,023 / +0.0006 | 6,405 / +0.0016 | 0.0038 | +0.001 |
| example7-dof | 5,117 / +0.0027 | 5,035 / -0.0001 | 0.0031 | -0.002 |
| modern-flat | 6,956 / +0.0026 | 6,945 / +0.0051 | 0.0025 | -0.001 |
| example7-panorama | 5,555 / +0.0029 | 5,553 / +0.0011 | 0.0018 | -0.000 |
| modern-office-view2 | 5,680 / +0.0007 | 5,833 / +0.0008 | 0.0017 | +0.001 |
| example7 | 5,073 / +0.0016 | 5,006 / +0.0003 | 0.0016 | -0.000 |
| modern-office-view2-night | 9,296 / +0.0050 | 8,996 / +0.0050 | 0.0014 | +0.009 |
| rent-A9 | 4,928 / +0.0012 | 4,851 / +0.0012 | 0.0012 | -0.010 |
| example7-lamps-day | 4,802 / +0.0010 | 4,798 / -0.0001 | 0.0011 | +0.000 |
| modern-office-night | 9,429 / +0.0055 | 9,326 / +0.0057 | 0.0005 | +0.029 |
| bedroom-view2-night | 9,268 / +0.0052 | 9,245 / +0.0055 | 0.0003 | +0.001 |
| example7-lamps-night | 4,684 / +0.0058 | 4,677 / +0.0058 | 0.0001 | +0.035 |
| example7-night | 4,833 / +0.0054 | 4,827 / +0.0054 | 0.0001 | +0.001 |
| bedroom-night | 5,022 / +0.0064 | 5,023 / +0.0063 | 0.0000 | +0.001 |
| modern-flat-night-ceiling-off | 5,778 / +0.0037 | 5,777 / +0.0037 | 0.0000 | -0.000 |
| modern-flat-night | 6,419 / +0.0032 | 6,420 / +0.0032 | 0.0000 | +0.000 |
| alps-hotel-lamps-night | 4,297 / +0.0074 | 4,297 / +0.0074 | 0.0000 | -0.003 |
| factory-house-night | 4,312 / +0.0077 | 4,312 / +0.0077 | 0.0000 | -0.009 |
| factory-house-view2-night | 11,610 / +0.0017 | 11,609 / +0.0017 | 0.0000 | -0.000 |

Night cases move at most 0.0014 (`modern-office-view2-night`: glass is left out of W at night too); the day cases move
up to 0.0125 (`alps-hotel`, 4,641 → 5,524 K). The marks that flip against the base (`--summary --previous` base, today's
tunables for both): `wallB:example7-dusk` now passes (−10.66 → −6.61, bar −8); `wallB:example7-twilight` still fails
(−9.86 → −8.005); `wallB:example7-low-sun` −7.06 → −0.22 (passes both). TM5 fails on `example7-low-sun` (2.72 → 1.72,
bar 2 to 25; accepted on 30 Nov at 1.93), `tiny-flat-35m2` (2.93 → 1.93) and `example7-panorama` (24.41 → 25.08): the
black point moves with the white balance. CW1 (reported, not evidence: it is measured on the region W is now taken from):
`bedroom-view2`, `factory-house-view2` and `rent-A9` now pass, `modern-office-view2` now fails (0.10 → 0.55, bar 0.25).
Of the marks `tone.skyBounceMoveMax` was kept for (evidence `compare\20261206-235630-settings-sky-bounce`):
`whiteWall:example7-low-sun` fails before and after, `wallB:example7-low-sun` passes, `cw1:rent-A9` now passes and
`cw1:modern-office-view2` now fails: that flip goes to Suhayb. Every `nightW` and `noise` mark passes.

**Exposure (step 4).** The median incident reading of the golden day cases (example7, modern-flat, tiny-flat-35m2,
alps-hotel): base 124.14, new 124.11, with the meter's glass masked **107.95**, 0.20 EV under `tone.referenceLuminance`
124.09: outside the plan's 0.1 EV. Masking the glass lowers the day readings (example7 −0.24 EV, the pendant −0.36,
modern-office-view2 −0.41) and raises the night ones (+0.03 to +0.11), so with the reference re-measured to 107.95 the
day exposure stays on the median and the nights come out 0.2 to 0.3 EV darker: `b:example7-night` (0.31, under its band
0.35 to 0.70) would fall further, `b:modern-flat-night` (0.704, just over) would come back inside. The switch's W is
unchanged (0.00019 Δuv). Left false pending Suhayb's choice.

**Twilight (step 5).** W along example7 → low sun → dusk → twilight → night, base: 5,073 → 6,757 → 7,542 → 6,966 →
4,833 K (Δuv between neighbours 0.0186, 0.0060, 0.0042, 0.0241); new: 5,006 → 8,357 → 8,917 → 7,456 → 4,827 K (0.0309,
0.0031, 0.0090, 0.0280). Alps Hotel by day against its lamps at night: 0.0090 base, 0.0203 new.

**Draft against High (step 5).** Δuv of W between the presets: example7 0.0023, tiny-flat-35m2 0.0031,
example7-pendant-day 0.0054 (5,634 K Draft, 5,215 K High): at Draft's 16 samples the glass layer reads 0.83 to 0.89 on
glass (Task 1), so a tenth of the glass pixels stay in W, the cost the D1 ruling named.

**The hue sweep (Task 6, `plugin/tools/hue_sweep.py`).** W of a near-neutral room (albedo 0.8) under three lights
(4,600 K, D65, 6,500 K) with a bounce of 16 hues carrying 2 to 90 % of its light, 240 rows. Under the 24 Nov rule no
row moves W more than 0.010 from its light (the cap). Under W = W_t 154 rows do, up to 0.218 (navy, 90 %): navy from a
2 % bounce; blue, magenta and red from 10 %; pale blue, cyan, teal, mint, purple, green, olive, yellow-green, pink, wood
and yellow from 30 %; sage from 60 %. W = W_t follows a coloured room as far as its bounce goes: whether that looks
right is Suhayb's blind pick (Task 8).

**The blind pairs (Task 8).** `compare\wb-pairs-20261209` (seed 9), 0.9.0's base against the new run, sides hidden,
“Which picture looks more natural?”. Suhayb's picks (9 Dec): new on `alps-hotel`, `bedroom-view2`,
`modern-flat-ceiling-off`, `example7-pendant-day` and `tiny-flat-35m2`; 0.9.0's on `example7-low-sun`; not sure on
`factory-house-view2`; the same on the controls `example7-night` and `example7-lamps-day`. Of the five largest movers
three new, one 0.9.0's, one not sure; the pendant new; no room read washed out (but none of the nine was a strongly coloured room: BL-163). By the spec's rule W = W_t is kept.
His answers to the run's questions (9 Dec, all (a)): the meter keeps the glass (`tone.meterMasksGlass` 0, the
reference stays 124.09); TM5's new figures accepted (`example7-low-sun` 1.72, `tiny-flat-35m2` 1.93,
`example7-panorama` 25.08); `cw1:modern-office-view2` 0.55 accepted.

**Records (Task 9).** W = W_t kept: `sky_bounce_white`, `tone.skyBounceDuvMax`, `tone.skyBounceMoveMax`,
`whitePoint.fade`, `whitePoint.dayFollowsTotal` and `_CAP_MIRED_TOLERANCE` removed with their ledger records. The two
glass switches ship as numbers, `whitePoint.maskGlass` 1 and `tone.meterMasksGlass` 0: every tunable is a number in the
plugin's packed config (`generateExportConfig`, `ExportConfigTest`), as `lamps.glow` is. Since the old rule is gone,
`compare.py --summary` re-measures any earlier run with W = W_t, and this plan's control, meter and Draft/High runs, whose
`tunables-override.json` names the removed switch, are refused: their 0.9.0-rule figures are those above (or come from
the commit before `5a2dc60`). Measured against `config/gate-accepted.json` (`gate_page.mark_status`), nine accepted pack
marks that already failed on 0.9.0 are now past their figure plus tolerance (BL-162): `tm5:example7-dusk` 1.86 → 1.14,
`tm5:example7-twilight` 0.787 → 0.213, `cw1:example7` 0.439 → 0.452, `cw1:example7-dof` 0.555 → 0.622,
`cw1:example7-lamps-day` 0.317 → 0.335, `cw1:example7-low-sun` 0.715 → 1.07, `cw1:example7-twilight` 0.655 → 1.30,
`whiteWall:alps-hotel` 231.7 → 240.0, `whiteWall:example7-twilight` 150.8 → 148.5.
Suhayb re-accepted all nine at 0.10.0's figures (9 Dec, (a)), so `config/gate-accepted.json` holds every failed pack
mark of the new run within its tolerance.

**Final review (9 Dec).** The glass flag is now closed with a 3 × 3 maximum (`engine.close_glass_layer`): at a few
samples `MATERIAL_ID` misses part of the glass (0.58 at 4 samples, 0.83 to 0.89 at 16), and in a view that is mostly glass
the missed pixels would decide W. The plan's runs and Suhayb's pairs predate it; at Standard the raw flag already read
about 1.0 on the GPU, so their figures stand within the Draft-against-High spread above. The contract and CLAUDE.md
named the output `MATERIAL_ID_MASK`: it is `MATERIAL_ID` (UINT), the mask being the unlit layer's.


## Plan 9: bounced light, the test room (9 Dec 2026)

BL-115, Tasks 1 to 4 of the plan `docs/superpowers/plans/2026-12-09-phase2-plan9-bounced-light.md`: does LuxCore draw the contact
shadow under a table, as an independent estimate of the same room says it should be drawn. Tool: `render-core/tools/bounce_room.py`
(`run`, `sweep`), estimate: `render-core/tools/bounce_estimate.py`. Renderer 0.10.1, installed on Windows on 9 Dec with
`install_windows.sh` (its `hello` says `0.10.1`; RTX 3070 Ti, driver 621.47, LuxCore 2.10.1; the GPU under 20 % busy before each
render, `nvidia-smi`); the CPU runs are from `render-core/.venv` (WSL).

**The room.** A closed box 4 × 4 × 2.6 m, a table in the middle (top 1 × 1 m, 3 cm thick, upper face at 0.75 m, no legs), two
floor probes of 10 × 10 cm: one under the table at (2.0, 2.0), one in the open at (3.2, 2.0). Camera at (0.6, 2.0, 0.35), 14°
wide, pitched at the floor between the probes. Two lightings of the same 400 W: `ceiling` (the whole ceiling is one mesh light
facing down; walls and table black, floor albedo 0.5: only direct light reaches the floor) and `bounce` (a 3.6 × 0.2 m strip
facing up behind a ledge that hides it from the floor; every surface, the floor too, albedo 0.85 = `materials.albedoCap`: all
light reaches the floor after one or more bounces). Sun off, no sky, no point light. 640 × 480 (ruling R3: at 320 × 240 the open
probe is 5 px tall); the probe boxes are `probe_boxes` of the package, under (233, 406, 407, 450), open (272, 131, 368, 143) (x0, y0, x1, y1).

**What is compared.** The probe's irradiance is (direct + indirect) ÷ albedo, per pixel, the mean over the box (ruling R2: LuxCore
files the BSDF-sampled hits of an area light under `INDIRECT_DIFFUSE`, so `direct` alone misses part of the ceiling light's own
light; the direct-only ratio is in the tables for information, 0.166 against 0.144 under the ceiling light). The ratio is under ÷
open. Each row of a table is 4 renders (seeds 1 to 4) with `--measure --no-denoise` at the preset's halts: Standard
(`maxPathDepth` 12) or High (16), the shipped `render.radianceClamp`/`radianceClampNight` (90000) or both at 0 (`--tunables`). The
estimates: the ceiling lighting against `analytic_ceiling_ratio` (0.14427; the exact value, its standard error 0) and, in the last
column, the path-traced `estimate` (2,000,000 paths per probe, seed 1); the bounce lighting against `estimate` at the preset's depth
(the verdict) and, in the last column, uncapped. The path-traced ceiling ratio is 0.1441 ± 0.0002 at every depth (walls and table
are black, so nothing returns); the bounce estimate is 0.7530 ± 0.0032 at depth 12, 0.7861 ± 0.0027 at depth 16 and 0.8039 ±
0.0032 uncapped. A verdict is `agree` when |mean − estimate| is at most 2 × √(SD²/n + SE²), else `differs`; `gap` is
|mean − estimate| in units of that bar (1 or less agrees). The analytic shadow uses the convex hull of all 8 corners of the table
box projected onto the ceiling plane (the 3 cm thick top's side faces shade the open probe; verified by quadrature in Task 2's
review). With the pixel centres' floor points of the two boxes in place of the squares, the analytic ratio is 0.14424 against
0.14427: the box's footprint is not a source of the differences below.

**Run folders** (`%LOCALAPPDATA%\Sunroom\compare\`): `bounce-room-20261209-145651` (GPU) and `bounce-room-20261209-145651-cpu`
(CPU), each with `report.json` (32 renders, 8 summary rows, the estimates), `estimates.json`, the packages and, per render,
`result.json`, `renderer.log`, `final.npz` and `measure.npz` (`.exr`, preview, `lux` and the scene copy deleted afterwards).
The diagnostics below: `bounce-room-sweep-20261209-151029` and `...-cpu` (`sweep.json`), `bounce-room-offdiag-20261209-153012` and
`bounce-room-deepground-20261209-153530` (`report.json`; their `.npz` and `final.png` deleted afterwards, C: had 12 GB free).

### GPU (OptiX), 32 renders

| lighting | preset | clamp | LuxCore mean ± SD | against | estimate | gap (bars) | verdict | other estimate: gap, verdict | direct only | samples | s/render |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ceiling | standard | shipped | 0.1443 ± 0.0003 | analytic | analytic 0.1443 | 0.30 | **agree** | path-traced 0.1441 ± 0.0002: 0.54, agree | 0.1665 ± 0.0003 | 86 | 3.5 |
| ceiling | standard | off | 0.1444 ± 0.0002 | analytic | analytic 0.1443 | 0.68 | **agree** | path-traced 0.1441 ± 0.0002: 0.67, agree | 0.1665 ± 0.0003 | 97 | 3.4 |
| ceiling | high | shipped | 0.1444 ± 0.0003 | analytic | analytic 0.1443 | 0.45 | **agree** | path-traced 0.1441 ± 0.0002: 0.62, agree | 0.1665 ± 0.0003 | 158 | 4.4 |
| ceiling | high | off | 0.1444 ± 0.0002 | analytic | analytic 0.1443 | 0.56 | **agree** | path-traced 0.1441 ± 0.0002: 0.65, agree | 0.1666 ± 0.0002 | 158 | 4.4 |
| bounce | standard | shipped | 0.6824 ± 0.0027 | estimate | depth 12: 0.7530 ± 0.0032 | 10.13 | **differs** | uncapped 0.8039 ± 0.0032: 17.23, differs | none (strip hidden) | 74 | 5.4 |
| bounce | standard | off | 0.6837 ± 0.0018 | estimate | depth 12: 0.7530 ± 0.0032 | 10.41 | **differs** | uncapped 0.8039 ± 0.0032: 17.84, differs | none (strip hidden) | 68 | 5.1 |
| bounce | high | shipped | 0.7097 ± 0.0089 | estimate | depth 16: 0.7861 ± 0.0027 | 7.36 | **differs** | uncapped 0.8039 ± 0.0032: 8.54, differs | none (strip hidden) | 128 | 8.6 |
| bounce | high | off | 0.7075 ± 0.0074 | estimate | depth 16: 0.7861 ± 0.0027 | 8.64 | **differs** | uncapped 0.8039 ± 0.0032: 9.81, differs | none (strip hidden) | 133 | 8.8 |

### CPU (PATHCPU), 32 renders

| lighting | preset | clamp | LuxCore mean ± SD | against | estimate | gap (bars) | verdict | other estimate: gap, verdict | direct only | samples | s/render |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ceiling | standard | shipped | 0.1441 ± 0.0001 | analytic | analytic 0.1443 | 1.27 | **differs** | path-traced 0.1441 ± 0.0002: 0.04, agree | 0.1660 ± 0.0002 | 68 | 5.9 |
| ceiling | standard | off | 0.1440 ± 0.0001 | analytic | analytic 0.1443 | 1.76 | **differs** | path-traced 0.1441 ± 0.0002: 0.03, agree | 0.1659 ± 0.0001 | 67 | 5.6 |
| ceiling | high | shipped | 0.1441 ± 0.0002 | analytic | analytic 0.1443 | 1.00 | **agree** | path-traced 0.1441 ± 0.0002: 0.07, agree | 0.1660 ± 0.0002 | 130 | 10.8 |
| ceiling | high | off | 0.1441 ± 0.0001 | analytic | analytic 0.1443 | 1.36 | **differs** | path-traced 0.1441 ± 0.0002: 0.12, agree | 0.1660 ± 0.0001 | 131 | 10.7 |
| bounce | standard | shipped | 0.7628 ± 0.0122 | estimate | depth 12: 0.7530 ± 0.0032 | 0.71 | **agree** | uncapped 0.8039 ± 0.0032: 2.99, differs | none (strip hidden) | 65 | 11.5 |
| bounce | standard | off | 0.7601 ± 0.0143 | estimate | depth 12: 0.7530 ± 0.0032 | 0.45 | **agree** | uncapped 0.8039 ± 0.0032: 2.78, differs | none (strip hidden) | 64 | 11.4 |
| bounce | high | shipped | 0.7834 ± 0.0104 | estimate | depth 16: 0.7861 ± 0.0027 | 0.24 | **agree** | uncapped 0.8039 ± 0.0032: 1.67, differs | none (strip hidden) | 128 | 24.1 |
| bounce | high | off | 0.7832 ± 0.0110 | estimate | depth 16: 0.7861 ± 0.0027 | 0.24 | **agree** | uncapped 0.8039 ± 0.0032: 1.62, differs | none (strip hidden) | 128 | 22.7 |

**Verdicts.** Ceiling lighting: GPU, all 4 rows agree (gaps 0.30 to 0.68); CPU, 1 of 4 agrees (High with the shipped clamp, gap
1.00) and 3 differ (gaps 1.27, 1.76 and 1.36), by 0.0002 to 0.0003 of a ratio of 0.1443 (0.15 to 0.2 %), against a spread of the 4
seeds of 0.0001 to 0.0002; each CPU row agrees with the path-traced estimate (gaps 0.03 to 0.12). Coordinator ruling R5: the ceiling
lighting's check passes. GPU 4 of 4 agree; the CPU's 0.15 to 0.2 % offsets are against a bar made only of the seeds' SD (about 0.0001),
the analytic estimate's SE being 0, and the pixel footprint alone moves the analytic ratio from 0.14427 to 0.14424; every CPU row agrees
with the path-traced estimate. Bounce lighting: CPU, all 4 rows agree at the preset's depth (gaps 0.24 to 0.71), on the ratio (its
absolute level is 9 to 11 % above the estimate's, unexplained, BL-170); against the uncapped estimate the CPU's Standard rows differ (2.99, 2.78) and its
High rows differ (1.67, 1.62). GPU, all 4 rows differ at the preset's depth: the render's ratio is 0.07 to 0.08 below the estimate
(gaps 7.36 to 10.41; 0.682 against 0.753 at Standard, 0.710 against 0.786 at High, about 9 % low). The clamp at 0 and the shipped
clamp read alike on both devices (the largest difference of two means is 0.003 on the CPU and 0.002 on the GPU, inside the spread
of the seeds), and the comparison says nothing about the clamp: it did not act in this room. The largest pixel of any stored
`measure.npz` is 17.8 (ceiling lighting, `direct`, GPU; 17.0 CPU) and 359.6 (bounce lighting, `indirect`, GPU; 436.3 CPU), against
the clamp's 90000; a pixel is the mean of 64 to 158 samples, so one sample at the clamp would have added at least 570 to its pixel.
Nothing here tells how the clamp acts in a real home. The direct-only ratio is not used by a verdict; under the bounce lighting the direct layer is 0 on both probes.
Times (the command's wall time, process start included): GPU 3.4 to 3.5 s (Standard) and 4.4 s (High) per render under the
ceiling light, 5.1 to 5.4 s and 8.6 to 8.8 s under the bounce lighting, 68 to 158 samples; CPU 5.6 to 5.9 s and 10.7 to 10.8 s,
11.4 to 11.5 s and 22.7 to 24.1 s, 64 to 131 samples.

### Diagnostics after the GPU rows differed

*The path depth.* `bounce_room.py sweep`: the bounce lighting at the Standard preset with `presets.standard.maxPathDepth` set from
2 to 48 (`--tunables`), 4 seeds each, against the estimate at the same depth (500,000 paths; the last two columns are the
render's mean irradiance, direct + indirect ÷ albedo, over the estimate's irradiance for an emitter of radiance 1, under and open).
At depth 2 neither device puts any light on the open probe, which the estimate does: the two depth conventions differ at the low
end (the estimate's depth counts the diffuse vertices from the emitter, depth 1 being the light straight onto the floor). The sweep's estimates are separate from
the main runs' (500,000 paths against 2,000,000: depth 12 reads 0.7459 ± 0.0059 here, 0.7530 ± 0.0032 above).

| path depth | estimate (500,000 paths) | GPU mean ± SD | GPU gap, verdict | CPU mean ± SD | CPU gap, verdict | GPU irradiance / estimate (under, open) | CPU irradiance / estimate (under, open) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2 | 0.1919 ± 0.0070 | no light on the open probe | dark | no light on the open probe | dark | 0, 0 | 0, 0 |
| 3 | 0.3909 ± 0.0096 | 0.1858 ± 0.0062 | 10.12, differs | 0.1808 ± 0.0087 | 9.92, differs | 248, 522 | 246, 532 |
| 4 | 0.5056 ± 0.0097 | 0.3579 ± 0.0119 | 6.47, differs | 0.3982 ± 0.0153 | 4.33, differs | 352, 497 | 408, 519 |
| 5 | 0.5610 ± 0.0075 | 0.4568 ± 0.0048 | 6.60, differs | 0.5041 ± 0.0081 | 3.33, differs | 506, 622 | 592, 659 |
| 6 | 0.6235 ± 0.0081 | 0.5276 ± 0.0049 | 5.67, differs | 0.5835 ± 0.0088 | 2.17, differs | 539, 637 | 648, 693 |
| 8 | 0.6847 ± 0.0063 | 0.6091 ± 0.0053 | 5.56, differs | 0.6790 ± 0.0091 | 0.37, agree | 611, 687 | 757, 764 |
| 12 | 0.7459 ± 0.0059 | 0.6836 ± 0.0017 | 5.20, differs | 0.7613 ± 0.0111 | 0.95, agree | 648, 707 | 840, 823 |
| 16 | 0.7727 ± 0.0045 | 0.7073 ± 0.0015 | 7.11, differs | 0.7900 ± 0.0113 | 1.20, differs | 648, 708 | 870, 851 |
| 24 | 0.7944 ± 0.0050 | 0.7229 ± 0.0052 | 6.34, differs | 0.8132 ± 0.0123 | 1.19, differs | 638, 702 | 890, 869 |
| 48 | 0.7933 ± 0.0059 | 0.7289 ± 0.0109 | 4.02, differs | 0.8197 ± 0.0106 | 1.67, differs | 631, 687 | 896, 868 |

*The ground.* The scene contract's ground (G3) is a square of 1E5 m whose top is 1 mm below the floor. In the GPU renders the
`ALBEDO` layer over the probe boxes is not the floor's (seed 1, Standard, shipped clamp): the box under the table reads a mean of
0.4716 (SD 0.0265) for a floor of 0.5, and 0.7908 (SD 0.0474) for 0.85 in the bounce room, the open box 0.4994 and 0.8486; the CPU
reads 0.5 and 0.85 in both boxes (SD 0). The same 32 renders on the GPU with the ground plane 1 m below the floor instead of 1 mm (a package outside the contract; the
estimates reused; `bounce-room-deepground-20261209-153530`; made then by a scratch script that moved the ground quad of the `.glb`,
and repeatable with the committed tool as `bounce_room.py run --out FOLDER --device gpu --estimates ESTIMATES.json --ground-gap 1.0`,
`make_room(..., ground_gap=1.0)`; `ground_gap` is the metres from the floor's top to the ground's top, default 0.001, contract G3's, and
moves the `.glb`'s ground node only, the JSON keeping the schema's `topElevation_m` -0.001; a render folder holding a render of another
`.glb` is refused, so a run with another gap takes a new `--out`): the albedo layer is exactly 0.5
and 0.85 over both boxes, the bounce room's mean irradiance (Standard, shipped clamp; open, under) is 78.9 and 60.0 against the
CPU's 79.7 and 60.8 and the 1 mm ground's 68.8 and 46.9, and the verdicts are:

| lighting | preset | clamp | GPU mean ± SD | against | gap, verdict |
| --- | --- | --- | --- | --- | --- |
| ceiling | standard | shipped | 0.1443 ± 0.0002 | 0.1443 | 0.31, agree |
| ceiling | standard | off | 0.1444 ± 0.0002 | 0.1443 | 0.50, agree |
| ceiling | high | shipped | 0.1443 ± 0.0002 | 0.1443 | 0.31, agree |
| ceiling | high | off | 0.1445 ± 0.0001 | 0.1443 | 1.54, differs |
| bounce | standard | shipped | 0.7606 ± 0.0024 | 0.7530 | 1.11, differs |
| bounce | standard | off | 0.7602 ± 0.0023 | 0.7530 | 1.06, differs |
| bounce | high | shipped | 0.7878 ± 0.0106 | 0.7861 | 0.14, agree |
| bounce | high | off | 0.7889 ± 0.0082 | 0.7861 | 0.28, agree |

*The diagonal.* The under probe at (2, 2) lies on the diagonal of the floor's two triangles. The probes moved to (2.0, 2.25) and
(3.2, 2.25) (`--under 2.0,2.25 --open 3.2,2.25`; GPU, 1 mm ground; `bounce-room-offdiag-20261209-153012`; the analytic ceiling
ratio is 0.2883 there) leave the GPU's bounce rows differing, and the under box's albedo still reads a mean of 0.4729 (SD 0.0250)
under the ceiling light:

| lighting | preset | clamp | GPU mean ± SD | against | gap, verdict |
| --- | --- | --- | --- | --- | --- |
| ceiling | standard | shipped | 0.2872 ± 0.0005 | 0.2883 | 2.32, differs |
| ceiling | standard | off | 0.2873 ± 0.0005 | 0.2883 | 1.87, differs |
| ceiling | high | shipped | 0.2873 ± 0.0004 | 0.2883 | 2.35, differs |
| ceiling | high | off | 0.2873 ± 0.0003 | 0.2883 | 3.16, differs |
| bounce | standard | shipped | 0.6388 ± 0.0146 | 0.7307 | 5.79, differs |
| bounce | standard | off | 0.6388 ± 0.0146 | 0.7307 | 5.79, differs |
| bounce | high | shipped | 0.6779 ± 0.0140 | 0.7619 | 5.51, differs |
| bounce | high | off | 0.6779 ± 0.0115 | 0.7619 | 6.44, differs |

Two earlier attempts, with the under probe at (2.0, 2.3) and at (1.8, 2.0), had probe boxes outside the 640 × 480 image (the camera
aims at the midpoint of the probes) and were deleted; `check_boxes` now refuses such a box.

*Absolute irradiance.* At the Standard preset the bounce room's mean irradiance (direct + indirect ÷ albedo; under, open) is, for the
same light: CPU 60.8, 79.7; GPU with the 1 mm ground 46.9, 68.8; GPU with the ground 1 m down 60.0, 78.9. The estimate, scaled by the
ceiling-lit room's 33.7 (CPU) to 34.0 (GPU) and by the two emitters' areas (16 m² ÷ 0.72 m²), gives 55 to 56 and 73 to 74 at depth 12:
the CPU is 9 to 11 % above that, the deep-ground GPU run 7 to 8 % above, the 1 mm GPU run 6 to 15 % below. In the sweep the CPU's
irradiance over the estimate's rises with the depth (757 and 764 at depth 8, 896 and 868 at depth 48): the CPU and the estimate
agree on the ratio at depths 8 and 12, not on the level (backlog: BL-170).


## Plan 9: bounced light, the ground below the floor (Task 4a, 9 Dec 2026)

*This section's 3 cm gap (renderer 0.10.2) is superseded by the tiling of renderer 0.10.3, below: the ground is back at 1 mm.*

BL-115, Task 4a of `docs/superpowers/plans/2026-12-09-phase2-plan9-bounced-light.md` (Suhayb's ruling, 9 Dec 2026, “yes”, fix 1). On the
GPU the floor's `ALBEDO` and bounced light are wrong because of the contract's ground (G3: 1E5 m square, top 1 mm under the floor). The
renderer now draws the ground `geometry.groundGap_m` under the floor (renderer **0.10.2**; the exporter and the package are unchanged).

**The cause, measured.** `ALBEDO` over the two probe boxes with the 1 mm ground (Standard, 8 renders per lighting, shipped clamp and
off): under the table 0.4904 (SD 0.0070, lowest pixel 0.4497) for the ceiling room's floor of 0.5 and 0.8096 (SD 0.0302, lowest 0.6335)
for the bounce room's 0.85; in the open 0.4998 (SD 0.0006) and 0.8491 (SD 0.0029). With the ground 3 mm or more below, every pixel is the
floor's, to float noise (SD at most 3 × 10⁻⁷).

**The sweep (step 1; GPU, the installed 0.10.1).** `bounce_room.py run --device gpu --presets standard --seeds 4 --ground-gap G
--estimates ...\bounce-room-20261209-145651\estimates.json` for G = 1, 3, 10, 30, 100 mm, one folder each
(`compare\bounce-room-gap-<G>-20261209-163051` to `-163557`; the GPU under 6 % busy before each render); then the same folders again with
`--presets standard,high` (the High rows added, the Standard ones read from `result.json`). The 1 m row is Task 4's deep-ground run
(`bounce-room-deepground-20261209-153530`). Each cell is the 4-seed mean, then the gap in bars and the verdict (`agree` is a gap of 1 or
less). The albedo SD is the largest, over the 32 renders and both probes, of the SD of `ALBEDO` over the box.

| ground gap | ALBEDO SD | bounce Standard shipped | bounce Standard off | bounce High shipped | bounce High off | ceiling Standard shipped | ceiling Standard off | ceiling High shipped | ceiling High off |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 mm | 3.0e-02 | 0.6832, 10.08 differs | 0.6836, 10.44 differs | 0.7078, 7.12 differs | 0.7081, 6.84 differs | 0.1443, 0.26 agree | 0.1443, 0.19 agree | 0.1444, 0.52 agree | 0.1444, 0.42 agree |
| 3 mm | 3.0e-07 | 0.7435, 1.40 differs | 0.7412, 1.39 differs | 0.7675, 2.21 differs | 0.7697, 1.34 differs | 0.1444, 0.93 agree | 0.1445, 1.54 differs | 0.1444, 0.54 agree | 0.1446, 5.28 differs |
| 10 mm | 2.6e-07 | 0.7610, 1.20 differs | 0.7602, 1.06 differs | 0.7875, 0.13 agree | 0.7899, 0.36 agree | 0.1444, 0.72 agree | 0.1444, 1.01 differs | 0.1444, 0.60 agree | 0.1444, 1.08 differs |
| 30 mm | 2.3e-07 | 0.7604, 0.99 agree | 0.7613, 1.14 differs | 0.7883, 0.18 agree | 0.7884, 0.23 agree | 0.1444, 0.89 agree | 0.1443, 0.31 agree | 0.1444, 0.35 agree | 0.1444, 0.49 agree |
| 100 mm | 2.0e-07 | 0.7607, 0.76 agree | 0.7610, 1.17 differs | 0.7880, 0.19 agree | 0.7869, 0.07 agree | 0.1444, 0.69 agree | 0.1444, 0.69 agree | 0.1445, 1.39 differs | 0.1443, 0.17 agree |
| 1 m (Task 4) | not kept | 0.7606, 1.11 differs | 0.7602, 1.06 differs | 0.7878, 0.14 agree | 0.7889, 0.28 agree | 0.1443, 0.31 agree | 0.1444, 0.50 agree | 0.1443, 0.31 agree | 0.1445, 1.54 differs |

*Reading it.* The albedo layer is exact from 3 mm. The probe ratio is not: at 3 mm it is still 2.3 % under its plateau (Standard 0.7435 and
0.7412 against 0.7604 to 0.7613), and from 10 mm up it is the same number, to its noise, at every gap to 1 m: the plateau. So the
ground disturbs the light of the floor a little farther than its albedo, which is why the albedo SD alone would pick 3 mm. The
float32 bound for comparison: a hit's error is about (the operand's size: the edge plus the ray's length, or the distance from
the origin) × 2⁻²³, which for the ground's 1E5 m is 1E5 × 2⁻²³ ≈ 12 mm; 6 mm is its half-size, 5E4 m.

*The verdicts, and why the High rows decide.* The Standard bounce rows (depth 12, estimate 0.7530 ± 0.0032, 2M paths) never agree
at any gap, 1 m included (1.06 to 1.20 bars from 10 mm on, but for the shipped row at 30 mm, 0.99, and at 100 mm, 0.76): the GPU sits 1.0 %
above the estimate at depth 12 at every gap from 10 mm to 1 m, and the CPU's Standard ratio does too (0.7613 ± 0.0111, Task 4's sweep).
That is not the ground. A second estimate of 16M paths (four seeds of 4M, seeds 11 to 14: bounce depth 12 gives **0.7525 ± 0.0012**,
ceiling 0.14444 ± 0.00008) has the same mean, so the offset is real and the estimate's own error is not the cause; against it the
Standard rows from 10 mm on are 1.8 to 2.8 bars away, but for the shipped row at 100 mm (0.99, SD 0.0079). At depth 16 (High) the estimate and the GPU agree at 1 m (0.7878 and 0.7889
against 0.7861), and so they do from 10 mm: 0.7875 and 0.7899 at 10 mm, gaps 0.13 and 0.36; 0.7883 and 0.7884 at 30 mm; 0.7880 and
0.7869 at 100 mm. At 3 mm they do not (2.21 and 1.34). **The onset is read on the High rows: 10 mm; the next swept value above it is
30 mm**, 5 times the float32 bound. (Read on the Standard shipped row alone, which agrees from 30 mm, the rule gives 30 mm as the
onset and 100 mm as the gap; the Standard `off` row has no onset at all.) The ceiling verdicts move between `agree` and `differs` by
0.0001 on a mean of 0.1444 (SD 0.0001): the analytic ratio is 0.14427 and every ceiling mean from 1 mm to 1 m is 0.1443 to 0.1446:
noise against a bar of about 0.0001, not a function of the gap. **`geometry.groundGap_m` is 0.03.** The Standard residual (+1 % at depth
12) is open: it belongs with the estimator and LuxCore's depth counting, not with this task.

**Implementation (steps 3 to 6).** `scene_loader._add_geometry` hands every primitive of a ground node to `_lower_ground` before it
goes to `DefineMesh`; the ground nodes are `_ground_nodes(pkg)`: every glTF node with `extras.sh3d.type = "ground"` (as the exporter
marks it) and the node `environment.ground.node` names (the fixtures, and `bounce_room`, have only that). A ground whose highest
vertex is above −`groundGap_m` has its Z (frame C: the glb's vertices are already composed to it) lowered so that it is at −`groundGap_m`;
one at or below it, or none, is drawn as it is; nothing else moves. Tests `render-core/tests/test_ground_gap.py` read the meshes back
from the LuxCore scene (`Scene.SaveMesh`): `test_the_ground_top_is_at_the_gap`, `test_the_gap_is_the_tunable`,
`test_the_ground_is_found_by_its_extras`, `test_a_ground_already_lower_stays`, `test_a_package_with_no_ground_renders`,
`test_the_room_renders_as_before_above_the_floor`. Before the change three of the six failed (the ground top read −0.001 for −0.03);
after, all pass. Full suite (`render-core/tests plugin/tools`): 1731 passed. `plugin`: `./gradlew test` passes with the new tunable
packed (`generateExportConfig`); `python3 plugin/tools/settings_ledger.py` is silent (the ledger's record: group 1, the sweep its source).

**The test room on 0.10.2 (step 7).** The renderer installed (`install_windows.sh`, `hello` 0.10.2); `bounce_room.py run --device gpu`,
default package (ground at −0.001 in it; the renderer lowers it), `compare\bounce-room-0102-20261209-165946`: `ALBEDO` exactly 0.5 and
0.85 in both boxes (SD 2 × 10⁻⁷). Verdicts (the mean, the gap in bars): ceiling Standard 0.1444, 1.03 differs (shipped) and 0.1443, 0.13
agree (off); ceiling High 0.1444, 2.23 differs and 0.1444, 1.73 differs (noise at the 0.0001 level, as at every gap); bounce Standard
0.7603, 1.07 differs and 0.7602, 1.06 differs (the 1 m ground's were 1.11 and 1.06); bounce High 0.7874, 0.14 agree and 0.7867, 0.06
agree. The plan expected `agree` on all four bounce rows and the ceiling: the two Standard bounce rows and three ceiling rows do not,
by the margins they did not agree by at 1 m or at any gap from 10 mm.

**The real homes (step 8).** `compare.py --cases-root ...\settings-20261206-211743\packages --tag ground-gap` on the installed 0.10.2,
RTX 3070 Ti, Standard, 30 cases, `compare\20261209-170321-ground-gap` (slimmed to 2.3 GB; C: had 14 GB free before it and 10 GB after),
against 0.10.0's `20261209-012312-wp-total` (the same packages, the same hashes). W per case, then the Δuv between them and the change
of the meter's reading in stops (`log2(new / previous)` of `final.npz`'s `metered_luminance`; the exposure moves by the opposite,
pulled by `tone.adaptation`):

| Case | Before K / Duv | After K / Duv | Δuv | EV |
| --- | --- | --- | --- | --- |
| bedroom | 5,921 / +0.0018 | 6,490 / +0.0021 | 0.0055 | +1.727 |
| bedroom-view2-night | 9,245 / +0.0055 | 9,432 / +0.0060 | 0.0010 | -0.003 |
| rent-A9 | 4,851 / +0.0012 | 4,831 / +0.0012 | 0.0003 | +0.014 |
| modern-office-view2-night | 8,996 / +0.0050 | 8,945 / +0.0049 | 0.0002 | +0.034 |
| modern-flat-ceiling-off | 7,073 / +0.0055 | 7,055 / +0.0055 | 0.0001 | +0.004 |
| factory-house-view2-night | 11,609 / +0.0017 | 11,560 / +0.0017 | 0.0001 | -0.001 |
| example7-dof | 5,035 / -0.0001 | 5,027 / -0.0002 | 0.0001 | +0.001 |
| modern-flat | 6,945 / +0.0051 | 6,932 / +0.0051 | 0.0001 | +0.003 |
| bedroom-view2 | 7,927 / +0.0027 | 7,943 / +0.0028 | 0.0001 | -0.002 |
| example7-pendant-day | 5,357 / +0.0012 | 5,351 / +0.0011 | 0.0001 | +0.001 |
| example7 | 5,006 / +0.0003 | 5,002 / +0.0003 | 0.0001 | +0.001 |
| example7-lamps-night | 4,677 / +0.0058 | 4,681 / +0.0058 | 0.0001 | -0.016 |
| example7-dusk | 8,917 / +0.0080 | 8,907 / +0.0080 | 0.0001 | -0.001 |
| tiny-flat-35m2 | 7,198 / +0.0122 | 7,203 / +0.0122 | 0.0001 | +0.003 |
| modern-office-view2 | 5,833 / +0.0008 | 5,829 / +0.0008 | 0.0000 | +0.001 |
| example7-twilight | 7,456 / +0.0056 | 7,450 / +0.0056 | 0.0000 | +0.001 |
| modern-office | 6,405 / +0.0016 | 6,410 / +0.0016 | 0.0000 | +0.001 |
| factory-house-view2 | 8,995 / -0.0031 | 9,003 / -0.0031 | 0.0000 | +0.000 |
| alps-hotel | 5,524 / +0.0008 | 5,521 / +0.0008 | 0.0000 | +0.000 |
| modern-office-night | 9,326 / +0.0057 | 9,321 / +0.0057 | 0.0000 | -0.009 |
| example7-low-sun | 8,357 / +0.0070 | 8,355 / +0.0070 | 0.0000 | +0.001 |
| example7-panorama | 5,553 / +0.0011 | 5,554 / +0.0011 | 0.0000 | +0.001 |
| modern-flat-night-ceiling-off | 5,777 / +0.0037 | 5,775 / +0.0037 | 0.0000 | -0.000 |
| example7-lamps-day | 4,798 / -0.0001 | 4,799 / -0.0001 | 0.0000 | +0.000 |
| bedroom-night | 5,023 / +0.0063 | 5,024 / +0.0063 | 0.0000 | +0.001 |
| example7-night | 4,827 / +0.0054 | 4,827 / +0.0054 | 0.0000 | -0.001 |
| factory-house-night | 4,312 / +0.0077 | 4,312 / +0.0077 | 0.0000 | +0.001 |
| alps-hotel-lamps-night | 4,297 / +0.0074 | 4,297 / +0.0074 | 0.0000 | -0.020 |
| modern-flat-night | 6,420 / +0.0032 | 6,420 / +0.0032 | 0.0000 | +0.000 |
| factory-house | 6,059 / +0.0015 | 6,059 / +0.0015 | 0.0000 | -0.000 |

Twenty-nine cases are where 0.10.0 had them: Δuv at most 0.0010 and the meter within 0.034 stops (most 0.001), nights included.
**`bedroom` moves: +1.73 stops at the meter (0.067 → 0.222), W 5,921 → 6,490 K, the picture's mean 76 → 89 of 255.** Marks
(`compare.py --summary`, today's tunables for both, 132 marks): none newly fails; `tm5:example7-panorama` passes now (25.08 → 24.98, the
bar 25); 46 marks fail where 47 did (the raw marks, before the accepted ledger). The failing marks that move: `whiteWall:bedroom`
100.4 → 123.6 (bar 180 to 225), `tm5:bedroom` 1.93 → 1.43 (bar 2 to 25), `ex1:bedroom` −2.00 → −1.68 (bar 0.75), `cw1:bedroom` 1.25 →
0.96 (bar 0.25); no other moves by more than 0.3 in its own unit. With `--previous`: every `noise` and `nightW` mark passes (largest
nightW Δuv 0.0010); `skyBehindGlow:example7-lamps-day` fails as in 0.10.0. Nothing accepted; the moves go to Suhayb in Task 6.

*Why the bedroom moves, and why it matters for the gap.* It is a sunlight leak. The same package rendered by the installed 0.10.2 with
`--tunables` for the gap (`compare\gg-bedroom-20261209-172010`, Standard, `--measure`): the meter reads 0.067 at 1 mm (0.10.0's reading
again; 0.069 and 0.069 at seeds 7 and 11), 0.079 at 3 mm, 0.119 at 10 mm, 0.223 at 30 mm (0.227 and 0.228 at seeds 7 and 11), 0.484 at
100 mm and 1.443 at 1 m: it goes on rising with the gap, and the indirect layer's mean with it (0.28 at 1 mm, 0.76 at 30 mm, 4.32 at
1 m; the median pixel does not move, a few per cent of the pixels carry the rise). With the sun off (the sky picture on) the reading is
0.022 at 1 mm and at 1 m, exactly; with the sky off and the sun on it is 0.028 at 1 mm and 0.715 at 1 m; `bedroom-night` does not move.
So the 1 mm ground was also sealing the underside of the building: sunlight reaches the room through a seam of the home's own
geometry that opens as the ground goes down (walls and floors float at z = 0; the seam itself is not found). The other 29 cases show no
such leak at the meter. The leak grows with the gap: the gap that gives the floor its light (10 mm) and the one the sweep's rule gives
(30 mm) cost this home +0.83 and +1.73 stops at its meter. An alternative that keeps the seal and removes the float32 error at its
source is a ground cut into tiles (the error scales with a triangle's size, 1E5 m here): not tried.

Run folders (`%LOCALAPPDATA%\Sunroom\compare\`): `bounce-room-gap-0.001-20261209-163051`, `...-0.003-163207`, `...-0.01-163322`,
`...-0.03-163438`, `...-0.1-163557` (each with `report.json`, the Standard and High renders' `final.npz` and `measure.npz`),
`bounce-room-0102-20261209-165946`, `20261209-170321-ground-gap`, `gg-bedroom-20261209-172010` (the bedroom's gap and sun renders;
slimmed). The 16M-path estimate's figures are in this section only (scratch, not kept as a file).

### Task 4a, the ground tiled instead of lowered (renderer 0.10.3, 9 Dec 2026)

Suhayb's ruling after the bedroom finding above: try tiling first, keep the ground's top at the contract's −0.001 m, and if the GPU floor
is not clean at 1 mm, pick no gap and bring the figures back. It was clean. **0.10.2's gap of 3 cm leaked the bedroom** (+1.73 stops by
day, W 5,921 → 6,490 K): sunlight reached the room through a seam under its floor that the ground 1 mm down had been sealing. Renderer
**0.10.3** puts the ground back at −0.001 m (`geometry.groundGap_m` 0.001; the key and `_lower_ground` stay as a fallback) and re-meshes
it at load instead.

**The tiling** (`render-core/sunroom_render/ground_tiles.py`, called by `scene_loader._tile_ground`). A float32 hit's error is
about (the operand's size: the edge plus the ray's length, or the distance from the origin) × 2⁻²³: 1E5 × 2⁻²³ ≈ 12 mm for the 1E5 m
ground (6 mm is its half-size, 5E4 m), which is why it failed a 1 mm gap and passed 10 mm. For the error to stay under 1 % of the 1 mm
gap the operand may be at most 0.01 × 0.001 m × 2²³ = 84 m; the 1 % is a margin, not the failure point, which needs about 1 mm, about
8 km of operand. `geometry.groundTile_m` is the longest edge allowed near the scene, **32 m**, a power of two (the lines on the
multiples of its half are exact in float32; the pieces meet because the same float64 line rounds the same on both sides of a cut
edge, not because of that), which leaves room for the ray's length or a vertex's distance from the origin being the scene's size and
more (0 is off: the ground as exported). The cell is T/2 = 16 m, so a cell's diagonal, the longest edge a triangle in it can have,
is 22.6 m: the near-field maximum edge, 3.7 times under the 84 m. The grid: lines every 16 m on its
multiples over the scene's box (everything that is not the ground) and one cell beyond it, then rings that double (16, 32, 64, ... m
wide) out to the ground's edge, so the square's extent, top, outline, material, UVs and normals are the package's. Every primitive of
the ground node is cut by the same lines, in 3D by the planes x = c and y = c, so a primitive with vertical faces (the walls of a hole)
stays closed. Each crossing is worked out from the edge it lies on, its end points ordered, never from the triangle, so two triangles
that share an edge get the same new vertices on it: no T-junction crack. Vertices that are the same are one; a piece that float32
rounding collapses to an edge is dropped; a polygon is fanned from the corner that leaves the smallest triangle the largest. SH3D's
real ground is not one square (see below): on the 30 review packages the ground goes from 16 to 157 triangles to 1,984 to 2,721, in 36
to 90 ms, with no crack (every edge in one triangle lies on an original boundary), none in more than two but a few slivers 32 km out
in `tiny-flat-35m2` (float32 spacing there is 4 mm), and the area kept to 10⁻¹⁵ relative.

**Tests first** (`render-core/tests/test_ground_tiles.py`, 20 tests; written before `ground_tiles.py` existed, so the module did not
import): the tiled ground's top is at −0.001; the corners and the extent stay; the area is conserved; no triangle that meets the scene
box has an edge longer than T (and the cell's diagonal, 22.6 m, × 2⁻²³ is under 1 % of the gap); every edge is in two triangles or on the outline, on the fixture
and on a frame with its filler and a frame with its hole, across primitives; the winding stays up; UVs follow the cuts; a closed box of
vertical faces stays closed; the tile is the tunable (T = 8 gives finer); `groundTile_m` 0 leaves the two triangles; no other
primitive moves; a package with no other geometry keeps its ground. The crack test is sensitive: cutting a frame and its filler with
different cells fails it (a T-junction). `test_ground_gap.py` now runs with a 3 cm gap and the tiling off, so it tests the gap alone.
`bounce_room.py run` takes `--tunables FILE` for the A/B (`report.json` records it). Full suite: 1,751 passed and one known flaky
(`test_AC_12_3_sky_colour_image_matches_the_rendered_sky[64-96-forward1-up1]`, passes alone); `plugin`: `./gradlew build` passes;
`settings_ledger.py` is silent (`geometry.groundGap_m` and `geometry.groundTile_m`, group 1); `check_pages.py` says `pages: ok`.

**The test room on the installed 0.10.3** (GPU, `bounce_room.py run --presets standard,high --seeds 4 --ground-gap 0.001
--estimates ...\bounce-room-20261209-145651\estimates.json`; tiled is the default, off is `--tunables {"geometry.groundTile_m": 0}`; the
test room's ground is its one 1E5 m quad; folders `bounce-room-tiles-20261209-175357` and `bounce-room-tiles-off-20261209-175710`).
`ALBEDO` SD is the largest over the 64 renders and both probes, in float64:

| ground | ALBEDO SD | ceiling Std shipped / off | ceiling High shipped / off | bounce Std shipped / off | bounce High shipped / off |
| --- | --- | --- | --- | --- | --- |
| tiled (0.10.3) | 2.3e-07 (floors exactly 0.5 and 0.85) | 0.1443, 0.31 agree / 0.1443, 0.31 agree | 0.1444, 1.86 differs / 0.1444, 0.58 agree | 0.7602, 1.06 differs / 0.7602, 1.06 differs | 0.7870, 0.06 agree / 0.7870, 0.09 agree |
| off (the 1 mm ground as exported) | 5.3e-02 (floors read 0.4716 and 0.7907 under the table) | 0.1443, 0.23 / 0.1444, 0.76 agree | 0.1444, 0.96 / 0.1444, 0.96 agree | 0.6865, 7.41 / 0.6838, 10.38 differs | 0.7093, 7.90 / 0.7075, 7.94 differs |

The tiled High rows agree as the 30 mm gap's did (0.7874, 0.14 and 0.7867, 0.06 on 0.10.2). The Standard rows are the known +1 % against
the estimate (0.7602 against 0.7530 ± 0.0032, 0.7525 ± 0.0012 at 16M paths; not the ground, as before). The tiled ceiling High shipped row's
1.86 is the 0.0001-level noise against 0.14427 that moves between agree and differs at every gap and in the 1 mm runs (2.23 on 0.10.2).

**The bedroom by day** (Standard, `--measure`, `compare\gg-tiles-bedroom-20261209-180114`; meter = `final.npz`'s `metered_luminance`):

| arm | meter (seeds 1, 7, 11) | W |
| --- | --- | --- |
| tiled 0.10.3 | 0.0678, 0.0684, 0.0681 | 5,922, 5,909, 5,917 K |
| off (ground as exported, 1 mm) | 0.0679, 0.0692 (1, 7) | 5,922, 5,915 K |
| 0.10.2's gap (3 cm, tile off) | 0.2250 (1) | 6,503 K |

So it is back at the 1 mm seal (0.067; 0.10.0's W was 5,921 K), and the tiling does not change it. The bedroom's floor `ALBEDO` is the same in
every arm: on the pixels where three tiled seeds agree to 1e-4 (50.5 %), the tiled, off and 3 cm renders each differ from the CPU's
render (`cpu-tiled`, `cpu-off`: meters 0.0805 and 0.0803, W 6,071 and 6,070 K) on the same 0.40 % of pixels (1,591 to 1,610 above 1e-3,
max 0.79: the GPU against the CPU, not the ground), and the CPU's tiled and off agree to 1e-4 on those pixels. Example7 (`gg-tiles-example7-20261209-180610`),
whose floors have ground triangles over them, the same: meters 213.31 to 213.50 and W 4,993 to 5,010 K in every arm, and 0.16 to 0.17 %
of the stable pixels differ from the CPU in each arm. **What this says about the real homes:** SH3D's ground is not one 1E5 m quad.
It is an outer frame (eight triangles from ±5E4 m in to about ±55 m) and an inner piece with holes under the rooms (edges up to 126 m,
some hundreds of vertices), so a floor never met a 1E5 m triangle; the float32 error was the test room's (its ground is a single 1E5 m
quad under a floor), and on the 30 homes the tiled and the exported ground render alike. The 3 cm gap of 0.10.2 was not needed for them
and cost the bedroom its seal; the tiling is the guard for a ground that is one big triangle under a floor, as the test room's, and for
the frame's triangles if a home reaches past 50 m.

**The 30 homes** (`compare.py --cases-root ...\settings-20261206-211743\packages --tag ground-tiles`, `compare\20261209-180957-ground-tiles`,
Standard, no seed, 8.7 GB before the slimming, 2.3 GB after; C: had 13 GB free before it, and filled while the pendant renders below ran with
the run not yet slimmed), against 0.10.0's `20261209-012312-wp-total`: **W Δuv at most 0.0004** (`example7-pendant-day`; 0.0003
`example7-panorama`, 0.0002 `rent-A9` and `tiny-flat-35m2`, 0.0001 or less for the other 26); **the meter within 0.034 stops**
(`example7-lamps-night` −0.034, `alps-hotel-lamps-night` −0.020, `factory-house-night` +0.011, the others within 0.002 or less). The
bedroom is where 0.10.0 had it (5,921 K, −0.001 stops), where 0.10.2 moved it by +1.73. `compare.py --summary` against 0.10.0's
(today's tunables for both): 47 marks fail in both, none newly but `skyBehindGlow:example7-pendant-day` (the sky-behind-glow darker
share 0.0111, the bar 0.01; 0.0034 in 0.10.0) and `tm5:example7-panorama` passes now (24.95; the bar 25) as it did on 0.10.2; with
`--previous`, every `noise` and `nightW` mark passes. Nothing accepted. Two things moved that look like change and are not:
`skyBehindGlow:example7-pendant-day`'s darker share is noise on the seed: in 12 renders of the case, six seeds (3, 5, 7, 11, 13, 17) in
each arm, 0.0000 to 0.0186 tiled and 0.0007 to 0.0128 off, one fail in each arm (tiled seed 11 at 0.0186, off seed 17 at 0.0128); and
`factory-house-night`'s mean luminance is +4.35 % against 0.10.0, but in nine renders of it (seeds 1, 7 and 11, tiled, off and the
3 cm gap) the mean radiance runs 0.00435 to 0.00453 whatever the arm (tiled 0.00437 to 0.00447, off 0.00440 to 0.00453, 3 cm 0.00435
to 0.00452): sample counts 66 to 99 in a dark, firefly-dominated image.

Run folders (`%LOCALAPPDATA%\Sunroom\compare\`, slimmed): `bounce-room-tiles-20261209-175357`, `bounce-room-tiles-off-20261209-175710`,
`gg-tiles-bedroom-20261209-180114` (with the CPU renders), `gg-tiles-example7-20261209-180610`, `gg-tiles-factorynight-20261209-184328`,
`20261209-180957-ground-tiles`, the `*-pendant-tiled-s<N>` and `*-pendant-off-s<N>` runs. To make room the earlier `gg-bedroom-20261209-172010`
and the renders of the five `bounce-room-gap-*` runs were deleted (their `report.json` kept).

**Review follow-up, minor findings (9 Dec 2026, renderer still 0.10.3, no reinstall, no GPU).**
- *The cost cap.* The near grid is quadratic in the scene's box: a ±10 km box was 3.3 million triangles in 44 s (48.6 s in the new test
  on the old code), and nothing could stop it. `ground_tiles.MAX_NEAR_CELLS` is **16,384** cells (128 × 128: 2 km at the 16 m cell); the
  cell doubles until the grid fits (`near_cell`), and `scene_loader` adds the note `ground: the scene is … m, so the ground near it is cut
  in cells of … m, coarser than the 16 m that geometry.groundTile_m asks (at most 16384 cells, to keep the load short)` to `done.notes`.
  The constant is derived from cost: `tile` takes 10 to 12.5 µs per output triangle on the CPU (a 4,000 m box: 553,352 triangles in
  7.1 s) and the ground has 2.8 triangles per cell all in (16,384 cells: 46,208 triangles), so a grid at the cap is 0.5 to 0.6 s, a sixteenth
  of `checks.sceneLoadMax_s` (10 s, the whole load); the ±10 km box is 6,724 cells of 256 m, 19,208 triangles, 0.19 s. The box is cut down to
  the ground's own extent first (a vertex 1E9 m out makes no line and no cell), and the tiling polls `should_stop` for every face (a stop
  is `LoadStopped`, as at the next primitive). The cap is ledger record `ground_tiles.MAX_NEAR_CELLS`, group 5. **Real homes do not change**:
  the old and the new `tile_ground` give the same positions and indices, to the array, on all 30 packages of the settings review
  (`settings-20261206-211743\packages`: 1,984 to 2,721 triangles, boxes of 6 to 34 m), at the cell of 16 m.
- *The bound's wording* (decisions, the two ledger records, G3, this log, the module and test docstrings): a float32 hit's error is about
  (the operand's size: the edge plus the ray's length, or the distance from the origin) × 2⁻²³; 1E5 × 2⁻²³ ≈ 12 mm, and the 6 mm figure
  is the half-size, 5E4 m. "Under the bound" is one comparison: the near-field maximum edge, the 22.6 m diagonal of the 16 m cell, against
  84 m (3.7 times under; the test measures the longest edge in the scene's box against it). The 1 % is a margin: a failure needs about
  1 mm, an operand of about 8 km. G3 now says the failure was seen on a single-quad ground (the test room) and that SH3D's own exports (a
  frame plus an inner ±50 m piece with holes) tile to the same render, so the tiling guards the contract's ground as specified.
- *Tests* (`test_ground_tiles.py`, 10 added, 30 in all): a ±10 km scene stays under `checks.sceneLoadMax_s` with at most 4 × the cap in
  triangles and a note (red: 48.6 s against 10 s), the near cell doubles to the first that fits, `tile_ground` on a huge box, a box far outside
  the ground, an empty (zero-size) box, a stop in the tiling (pure and through `build_scene`), a ground node with a translation (the top
  still at −0.001 in frame C, the near tiles small and covering the scene box), and a ground found by `extras.sh3d.type` alone with the
  tiling on. `grid_lines`' docstring no longer says the lines are exact in float32 whatever the cell: the pieces meet because the same float64
  line rounds the same on both sides.
- *`bounce_room.py`*: each kept `result.json` stores the run's `--tunables` as `extras`, and `render_cached` refuses (ValueError, “use a new
  --out folder”) to read a render made with other extras, as it does for another `.glb`; a record with none counts as `{}`. Three tests, and one
  that the extras reach both tunables files (`tunables-extra.json` alone, `tunables-clamp-off.json` over the two clamp overrides).
- *Checks:* the full suite (`render-core/tests`, `plugin/tools`): 1,765 passed and one failure, `test_AC_12_3_the_sky_image_faces_where_sunflow_puts_it`
  (a CPU sky render's noise, 1.064 against 1 ± 0.05; it passes alone, and the fixture's ground is tiled as before); `settings_ledger.py` silent;
  `check_pages.py` says `pages: ok`.


## Plan 9: bounced light, light groups on the real homes (Task 5, 9 Dec 2026)

BL-115, Task 5 of `docs/superpowers/plans/2026-12-09-phase2-plan9-bounced-light.md`: which kind of light reaches the floor under
the furniture, and how much of it, against open floor nearby. Tool: `plugin/tools/light_groups.py` (`render`, `report`, `check`),
boxes: `plugin/tools/contact_boxes.json`, tests `plugin/tools/test_light_groups_report.py` (22, in `gate_check.PYTEST_FILES`; red
first with `ModuleNotFoundError`, a swapped dip fails 6 of them). Renderer **0.10.3** reinstalled from the branch head (the installed
`sunroom_render` equals `render-core/sunroom_render` file for file; hello says `0.10.3`; RTX 3070 Ti, driver 621.47, LuxCore 2.10.1),
the GPU under 20 % busy before each render (`nvidia-smi.exe`, 0 to 8 %). Run folder `%LOCALAPPDATA%\Sunroom\compare\light-groups-20261209-193146\`
(`report.json` in it; packages from `settings-20261206-211743\packages`, Standard, `--measure --light-groups --no-denoise`, 64 to 82
samples, 10 to 13 s each, every one `done` on the GPU).

**The arithmetic.** Per pixel the irradiance is the group's radiance (summed over the channels) over the film's `ALBEDO` (summed over
the channels), the mean over the box. The albedo is pooled over the channels, not divided channel by channel as `bounce_room.probe_ratios`
does it: a floor with a blue albedo of 0.01 would read a blue irradiance 60 times its red one from the same light. A pixel whose pooled
albedo is at most `ALBEDO_EPSILON` (1e-4: the sky, an emitter, a hole) is left out and counted (`dropped`: 0 in every box here), and a box
that is more than half such pixels is refused as not floor. `shareOpen` and `shareUnder` are the group's irradiance over the sum of all
six groups' on that box; `dip` is under over open; `dipSE` is its standard error from the pixels' spread (noise and the floor's own
gradient inside a box, pixels counted as independent: it does **not** include that the two boxes lie in different places). The groups
cannot be split into direct and indirect (each `RADIANCE_GROUP` holds a kind's direct and bounced light together), so the direct and
indirect split is of the total, from the `DIRECT_DIFFUSE` and `INDIRECT_DIFFUSE` layers: on these floors their sum is the groups' sum
(modern-flat open: 104.05 both ways).

**The boxes** (pixels of the 1024 × 768 frame, chosen by looking at the 0.10.0 frames of `20261209-012312-wp-total` and, as a guide to
where the shade is, SunFlow's; `seen` 2026-12-09; each box is bare floor, no furniture, no sun patch edge):
- `modern-flat`: under `[386, 584, 416, 604]`, the floor under the left front chair's seat, inside the dark patch SunFlow draws there,
  between the chair's legs; open `[395, 634, 475, 650]`, the floor in front of the chairs, same wood.
- `tiny-flat-35m2`: under `[168, 422, 230, 448]`, the floor under the chair's seat, inside SunFlow's shadow; open `[110, 447, 138, 463]`,
  floor left of the front leg, below the skirting.
- `example7-night` (these first boxes were found invalid in Task 5's review and are replaced in Task 5a below; its rows and figures in the table are retracted): under `[388, 722, 430, 758]`, the tile between the dining table's corner leg and a chair's leg, which is 0.35 m beyond the table's edge, not under it, and lit directly through the gap (its direct light was 2.6 times the open box's, and fireflies carried 27 % of its light); open `[282, 646, 306, 680]`, tile between the armchair and the table's leg, abutting the armchair's shadow.
- `modern-office` (the off-pack day home with furniture on the floor; the bedroom's frames are a night room and an empty room): under
  `[786, 585, 824, 600]`, floor under the right-hand desk, between the drawer unit and the chair's post; open `[790, 652, 836, 668]`,
  the aisle in front of it. That side of the room has no sun patch.
The boxes were moved after the first report, once its figures had been seen, so they are not independent of them: the open boxes of `tiny-flat-35m2` and `modern-office`, and `modern-office`'s under box (6 px narrower; the 450 to 335 below is that change). With `tiny-flat-35m2`'s open box at `[182, 483, 258, 497]` the total dip read 0.37, but the floor's irradiance there rises 2.5 times from the chair's row (y 430) to y 490 (coarse map of the total, 20 px cells: 75 to 100 at y 420 to 440, 135 at 460, 200 to 250 at 480), so most of it was position; at y 447 to 463 it reads 0.74. `modern-office`'s open box moved from `[690, 640, 760, 667]` (total dip 0.64; its floor falls 15 to 28 % from x 720 to x 800) to the row beside the under box (0.57). The open boxes of `modern-flat` and `modern-office` are in columns that overlap their under boxes', 50 and 67 px lower in the frame: not in the same row. **Every dip below carries the position of its two boxes**: a box 6 px narrower moved `modern-office`'s under irradiance from 450 to 335.

**Reading the table (Task 5's review, 9 Dec).** Only the dips of the compact-source groups are measured: `modern-flat`'s sun 0.09, ceiling light 0.16 and lamps 0.27, and `modern-office`'s lamps 0.22, far below the floor's own brightness gradient between two boxes (15 to 25 %, which `dipSE` does not count). (Task 5a's four seeds: the ceiling light's 0.17 to 0.21 and the lamps' 0.36 to 0.37 in `modern-flat` repeat, `modern-office`'s lamps read 0.31 to 0.45, and the sun's 0.09 did not: 0.27 to 0.88, the sun being 0.8 % of that box's light.) The totals' dips, the sky's, and every dip near 1 are **not measured**: they are the shadow and the gradient together. The `example7-night` rows are retracted (invalid boxes).

| case | group | share open % | share under % | dip (± SE) |
| --- | --- | --- | --- | --- |
| modern-flat | sun | 3.9 | 0.3 | 0.09 ± 0.07 |
| | sky | 84.4 | 97.7 | 1.29 ± 0.04 |
| | lamps | 2.6 | 0.6 | 0.27 ± 0.08 |
| | ceiling | 9.2 | 1.3 | 0.16 ± 0.02 |
| | **total** | 100 | 100 | **1.11 ± 0.04** |
| | layers: direct / indirect | 4.5 / 95.5 | 0.2 / 99.8 | 0.05 ± 0.01 / 1.16 ± 0.04 |
| tiny-flat-35m2 | sun | 13.4 | 10.2 | 0.56 ± 0.12 |
| | sky | 85.0 | 88.5 | 0.77 ± 0.05 |
| | lamps | 1.6 | 1.4 | 0.64 ± 0.03 |
| | **total** | 100 | 100 | **0.74 ± 0.05** |
| | layers: direct / indirect | 0.5 / 99.5 | 0.2 / 99.8 | 0.28 ± 0.02 / 0.74 ± 0.05 |
| example7-night | sky | 9.6 | 7.6 | 1.02 ± 0.02 |
| | lamps | 90.4 | 92.3 | 1.32 ± 0.26 |
| | **total** | 100 | 100 | **1.29 ± 0.23** |
| | layers: direct / indirect | 8.4 / 91.6 | 17.0 / 83.0 | 2.61 ± 0.05 / 1.17 ± 0.25 |
| modern-office | sun | 19.6 | 15.5 | 0.45 ± 0.02 |
| | sky | 79.4 | 84.1 | 0.61 ± 0.01 |
| | lamps | 1.0 | 0.4 | 0.22 ± 0.07 |
| | **total** | 100 | 100 | **0.57 ± 0.01** |
| | layers: direct / indirect | 5.1 / 94.9 | 5.2 / 94.8 | 0.58 ± 0.05 / 0.57 ± 0.01 |

`room` (group 0) and `glow` (group 3) are 0 on every floor box, and the groups a home lacks (modern-flat has no sky picture; none of the
others has ceiling lights but modern-flat) are 0. `sky` is LuxCore's physical sky (`sky2`) in `modern-flat` and the sky picture's
`infinite` light in the others (night: the picture at its night factor).

**What the figures say.** The floor's light is one wide, soft group in all four homes: the sky, 79 to 85 % of the open floor's light in
the three day homes (84 to 98 % under the furniture), the 26 point lights in `example7-night` (90 %). The compact sources are the ones
that shade the floor under a chair, and they do, hard: in `modern-flat` the ceiling lights' light under the chair is 0.16 of the open
floor's, the sun's 0.09, the lamps' 0.27 (`modern-office`: sun 0.45, lamps 0.22). But together they are 16 % of the open floor's light in
`modern-flat` (ceiling 9 %, sun 4 %, lamps 3 %) and 2 % of the light under the chair, so the total does not fall: 1.11, the floor under
the chair slightly brighter than in front of it (the sky group reads 1.29: the position of the boxes, not light added by the chair).
In the direct and indirect layers the same: direct light is 4.5 % of `modern-flat`'s open floor (0.5 % in `tiny-flat-35m2`, 5 % in
`modern-office`) and dips to 0.05; the bounced 95 % does not dip (1.16). In `tiny-flat-35m2` and `modern-office` the sky group and the total dip too (sky 0.77 and 0.61, total 0.74 and 0.57), but these are **not measured**: between two boxes the floor's own gradient is 15 to 25 % and a dip of 0.6 to 0.8 may be the floor and not the furniture. They are not read as the ambient shade of a seat or a desk, and not linked to the contact shadow Suhayb sees in `tiny-flat-35m2` (“the chair seems to hover”): Task 5a measures the shade with and without the piece. `example7-night` is noise-limited and its boxes were invalid (Task 5a) (the open floor's
irradiance is 0.49 against 0.4 to 10 in a 20 px cell; the lamps' dip reads 1.32 ± 0.26): no dip is measured there. The reference
pictures' contact shadows follow from their light: SunFlow's and YafaRay's rooms are lit mostly by the ceiling light (Task 4's diagnosis),
which here is 9 % of `modern-flat`'s floor.

**The 8-group check on the GPU** (the deferred part of Task 3). `scene_loader.build_scene(..., light_groups=True)` on the packages (CPU,
`scene.ToProperties()`) gives the groups each scene occupies: `modern-flat` 0, 3, 4, 5, 6, 7 (the highest id 7: eight radiance groups);
`tiny-flat-35m2` 0 to 6; `example7-pendant-day` 0 to 6. No scene has all eight ids occupied, so one was made: `tiny-flat-35m2` with
one entry added to `lights.ceiling` (a 62.3 W sphere at (3.0, -3.4, 2.3), written to `sources\tiny-flat-35m2-8groups\` of the run folder;
the package, the glb and the code are otherwise unchanged): a sky picture (markers 1 and 2), glowing stop-glass (3), the sun (4), the
sky (5), point lights (6) and the ceiling light (7). It renders `done` on the GPU, 65 samples, 3,391 MB VRAM, with 17 film outputs. Every
group array is present, finite and not negative (`minimum` 0.0) in all seven renders and in a denoised one (`modern-flat`, `--denoise`,
82 samples, 1.4 s of OIDN, the Standard path of the plugin: `check` ok). `ceiling` is 1.4 (mean) there; `room` and `glow` are 0 in that
frame (no glowing bulb is seen); `glow` is not 0 in `modern-flat` (0.022) or `example7-pendant-day` (0.65).
- *Two group-3 outputs:* yes, in every home whose scene draws a sky picture and glowing stop-glass (`renderer.log`: `film.outputs.9` and
  `film.outputs.12` are both `RADIANCE_GROUP` with `id = 3`, the glow's output of `behind_glass_film_outputs` and the light groups'). LuxCore
  accepts it and `GetOutputFloat(..., 3)` reads by id, so the two are one image: on `example7-pendant-day` (a glow seen against the painted
  sky) the sky layers' `sky_glow` is exactly `group_glow` over its 5,958 pixels (ratio 1.0), `sky_mask`, `sky_glow`, `sky_radiance` and the
  radiance of the render with `--light-groups` (74 samples) are within 0.4 %, 1.0 %, 0.1 % and 0.01 % (`sky_transmission` 2.2 %) of a render without it (65
  samples; the sample counts differ, so these are noise, not a bound).
- *Light in group 0 (`room`):* none. Every light and every emitting material of the four homes carries an id (`ToProperties` shows no
  light at 0 and no emitting material at 0), and the `room` array is 0 in all renders.
- *The sum:* the six groups' sum equals the film's `RGB` (`final.npz`'s `radiance` of a job that did not denoise) to float32 rounding:
  the largest relative difference of any pixel is 1.7e-7, the largest absolute 0.0011 (at a film maximum of 18,886; 0.0005 to 0.0011 in
  every render), the mean signed difference −3e-9 (a light no group claims would make it negative), so the sky markers' 1e-4 is below
  what float32 shows here. `direct + indirect + emission` is 72 to 83 % of the film over the whole frame (the rest is glossy and
  specular light), and equals the groups' sum on the matte floor boxes.
- Slimmed afterwards (the scene copies, EXRs, `preview.png`, `lux\`); `measure.npz` and `final.npz` kept: the run folder is 1.0 GB, C: has
  6.0 GB free.

### Task 5a, the contact shadow measured with and without the piece (9 Dec 2026)

BL-115, Task 5a of `docs/superpowers/plans/2026-12-09-phase2-plan9-bounced-light.md`. Task 5's review (9 Dec) found that a dip read between
two image-space boxes carries the floor's own brightness gradient (15 to 25 %), so Task 5's totals are not a measurement, and that
`example7-night`'s boxes were invalid. This task renders each case twice, with the piece of furniture over the `under` box and without it,
and reads the same pixels in both: the difference is the piece's.

**Review fixes** (`plugin/tools/light_groups.py`, `test_light_groups_report.py`, `contact_boxes.json`; the wording of Task 5's section above and
of `docs/decisions.md`, 9 Dec, corrected): (1) the report refuses two boxes whose mean albedos differ by more than `MAX_ALBEDO_DIFFERENCE`
25 % (larger over smaller, less 1; Task 5's four boxes differ by 10, 15, 1 and 1 %, so all pass); (2) the pooling test now has a blue channel with light of its
own (`radiance[..., 2] += 0.01`: pooled 3.01, channel by channel 6.33), which the old test, whose light was white, did not tell apart; (3) one
exact SE case (pixels 1 and 3 under, 4 in the open: dip 0.5, `dipSE` 0.0625); (4) a `measure.npz` without `indirect` raises a `ValueError`
naming the file and renderer 0.5.0 where it raised `KeyError`; (5) the `dipSE` docstring says a standard deviation under fireflies is not a
bound; (6) `example7-night` re-boxed (below); (7) Task 5's wording: the totals are not measured, the boxes were moved after the first figures
(the open boxes of `tiny-flat-35m2` and `modern-office` and `modern-office`'s under box), the open boxes of `modern-flat` and `modern-office`
are 50 and 67 px lower in overlapping columns, the floors are brown wood (albedo about 0.30, 0.20, 0.13) and not grey (`modern-flat`'s total
dip channel by channel 1.00, 1.14, 1.25), and the sky dips are not linked to the contact shadow Suhayb sees.

**Tool.** `light_groups.py strip PACKAGE --node NAME[,NAME...] --out DIR` writes a copy of the package whose glb no longer draws those nodes: each is taken
out of its parent's `children` (the node, its mesh and what hangs below it are then not reached from the root; the binary chunk, every index
and the rest of the glTF document are byte for byte as they were, checked on the four real packages: the JSON chunk differs in one child
list, the package JSON in `gltf.sha256` alone, and each loads through `contract.load_package`). `render --seeds 1,7,11,17` renders every case once per
seed into `<case>/seed-<N>/` (first seed keeps `final.png` and `final.npz`; each `measure.npz` is written compressed, 30 to 45 MB for 97). `report FOLDER
--boxes ... --without FOLDER2` adds `shade` per case: for the `under` box the irradiance (radiance over the pooled albedo, as the dips) in the
render with the piece over the one without it, per group, for the total, and for the direct and indirect layers; each seed's ratio, the mean of
the four and its SE across them (sample SD over the square root of four), and `shadeOfMeans`, the ratio of the means. The box must be the same
floor in both renders (mean albedo within 25 %, else `shadeError`). The two-box dips are as before, on the mean of the four seeds' arrays. Tests: 37, red first (15
failed before the code, 22 passed), green after; the full suite below.

**Run.** `%LOCALAPPDATA%\Sunroom\compare\contact-20261209-200545\` (`report.json`, `with\`, `without\`, `stripped\` the stripped packages' JSON; their glbs
deleted after the run): renderer 0.10.3 on the RTX 3070 Ti, Standard, `--measure --light-groups --no-denoise`, the same camera and 1024 × 768, the GPU
under 20 % before each render (0 to 19 %), 32 renders, every one `done` on the GPU, 64 to 88 samples (Standard halts on time, so the sample count differs between renders). The
packages are the settings review's (`settings-20261206-211743\packages`), copied into the run, never written. Each group's six arrays add up to the film (`sum`
mean relative difference 2e-8 on the first seed of every case, `check` ok).

**What was stripped, and the boxes.** The piece is the one over the `under` box, found by projecting the box to the floor with the package's camera and reading each
furniture object's bounds in frame C; each is one glb node (no children: its legs are in its own mesh).
- `modern-flat`: `Light Gray Chair`, node `pieceOfFurniture-b8a60f4b-d112-4a97-b27a-409ee45c1c72`; under `[386, 584, 416, 604]`, open `[395, 634, 475, 650]`. The dining table
  (x 10.21 to 11.21 m) overhangs the box and is not stripped: the shade is the chair's beyond the table's.
- `tiny-flat-35m2`: `Salmon Soft Chair`, `pieceOfFurniture-214dc233-4462-45a4-876c-15809ce9fc31`; under `[168, 422, 230, 448]`, open `[110, 447, 138, 463]`.
- `modern-office`: `Office desk classic wood`, `pieceOfFurniture-7604e084-7bb1-48a5-91df-c628af524e95`; under `[786, 585, 824, 600]`, open `[790, 652, 836, 668]`. The laptop, mouse,
  document box and vase that stand on the desk are separate pieces and stay (the stripped frame shows the laptop in the air).
- `example7-night`: `Black table` (the dining table), `pieceOfFurniture-bfefdc84-f0b6-44f9-811f-1df556a0ce80`. Re-boxed after the review: the old under box was 0.35 m beyond the table's far edge,
  not under it. From this camera (1.64 m up, 0.7 m from the table's near edge) the floor under the table is visible only as a small triangle at the bottom right of the frame
  (the pixels whose floor point is inside the table's footprint and whose ray misses the tabletop's slab, minus chair legs and seats: about 3,800 floor-coloured pixels).
  Under is now `[765, 751, 789, 767]` (24 × 16 px), the darkest place of that triangle in the `DIRECT_DIFFUSE` layer that is floor-coloured (pooled albedo within 25 % of the floor's) and 6 px or more from any
  pixel with direct light above 0.02 (a 30 × 20 box did not fit even with 4 px, a 24 × 16 one fits with 6 px and not with 8); open is `[394, 726, 424, 746]`, the lit floor
  between the table's corner leg and the chair's leg (the old under box's place), so that it is not beside the armchair's shadow. By looking: the stripped frames show the floor where each piece was
  (the table is gone and its floor lit, the chairs under it stay); in the frame with the table the red box sits at the lower edge of a lit patch of floor
  (brightened 3 times) with a speckle of bright pixels, so the frame shows light there that the direct and indirect diffuse layers (0 in the box) do not hold.

**`shade`: the box's irradiance with the piece over without it (mean of four seeds ± SE across seeds; 1 is no shadow).** The share column is the group's share of the light in the box
without the piece.

| case | group | share without % | shade (± SE) |
| --- | --- | --- | --- |
| modern-flat | sun | 0.8 | 0.92 ± 0.05 |
|  | sky | 93.1 | 0.93 ± 0.01 |
|  | lamps | 1.0 | 0.53 ± 0.01 |
|  | ceiling | 5.1 | 0.25 ± 0.01 |
| | **total** | 100 | **0.89 ± 0.01** |
| | layers: direct / indirect | 2.5 / 97.5 | 0.10 ± 0.00 / 0.91 ± 0.01 |
| tiny-flat-35m2 | sun | 11.3 | 0.49 ± 0.02 |
|  | sky | 86.9 | 0.54 ± 0.00 |
|  | lamps | 1.8 | 0.42 ± 0.01 |
| | **total** | 100 | **0.53 ± 0.01** |
| | layers: direct / indirect | 0.8 / 99.2 | 0.12 ± 0.00 / 0.53 ± 0.01 |
| modern-office | sun | 17.3 | 0.52 ± 0.01 |
|  | sky | 82.2 | 0.59 ± 0.00 |
|  | lamps | 0.4 | 0.69 ± 0.06 |
| | **total** | 100 | **0.58 ± 0.00** |
| | layers: direct / indirect | 5.8 / 94.2 | 0.54 ± 0.01 / 0.58 ± 0.00 |
| example7-night | sky | 3.1 | 0.38 ± 0.00 |
|  | lamps | 96.3 | 0.30 ± 0.07 |
|  | glow | 0.5 | 0.00 ± 0.00 |
| | **total** | 100 | **0.30 ± 0.07** |
| | layers: direct / indirect | 0.0 / 0.0 | n/a / n/a |

`room` and, but for `example7-night`'s `glow`, `glow` are 0 in every box; `modern-flat` is the only home with ceiling lights. `shadeOfMeans` (the ratio of the four seeds' means) is within 0.01 of the mean of the
ratios in every row but `example7-night`'s lamps and total (0.24 against 0.30). `example7-night`: the direct and indirect diffuse layers are 0 in the
box in both renders, so the light there is the glossy and specular paths and fireflies; the four seeds' total ratios are 0.37, 0.31, 0.11 and 0.41, the 0.11 being a seed whose render without the table
holds a firefly (its irradiance 2.73 against 0.86 to 1.17 in the other three). Standard's SE across seeds on its total is 0.07, under the 0.1 the brief set for a High render, so it was not re-rendered at High.
Per-seed totals in the other cases agree to within 0.03.

**The two-box dips again, on the four-seed mean arrays** (the old render's single seed in brackets): `modern-flat` total 1.17 ± 0.02 (1.11), sun 0.55 (0.09), sky 1.30 (1.29), lamps 0.37 (0.27), ceiling 0.19 (0.16);
`tiny-flat-35m2` total 0.80 ± 0.02 (0.74), sun 0.83 (0.56), sky 0.80 (0.77), lamps 0.65 (0.64); `modern-office` total 0.58 ± 0.01 (0.57), sun 0.45 (0.45), sky 0.62 (0.61), lamps 0.38 (0.22);
`example7-night`, new boxes, total 0.50 ± 0.11, sky 0.37, lamps 0.51. Over the four seeds, `modern-flat`'s sun reads 0.53, 0.27, 0.47 and 0.88, its ceiling light 0.17 to 0.21, its lamps 0.36 to 0.37;
`modern-office`'s lamps 0.31 to 0.45; `tiny-flat-35m2`'s sun 0.68 to 1.11 and total 0.75 to 0.84. Side by side with `shade`, the totals read 1.17 against 0.89 (`modern-flat`), 0.80 against 0.53 (`tiny-flat-35m2`),
0.58 against 0.58 (`modern-office`) and 0.50 against 0.30 (`example7-night`). No verdict is drawn here.

## Plan 9: bounced light, Suhayb's blind answers on the contact shadow (Task 6, 9 Dec 2026)

Step 1: Task 4's verdict is `agree` on the GPU at High (the ground tiled, renderer 0.10.3) and on the CPU's ratio, so the light transport agrees with the estimate at High and the bounce is not a renderer fault; Standard reads +1 % over it (BL-166), and the absolute level is 7 to 11 % above the estimate's on the CPU and with the ground far down, unexplained (BL-170). Standard's +1 % against the estimate (both devices, depth 12) is not the ground and is too small to fade a shadow, so it goes to the backlog, not into a fix task here.

Step 2: a subset bank of six questions (`%LOCALAPPDATA%\Sunroom\compare\20261209-210000-light-ask\light-ask-bank.json`, seed 20261209; its case folders copied from `20261209-012312-wp-total`, renderer 0.10.0, which 0.10.3 renders alike on these homes; built with `verdict_page.py`'s main with only the bank's rule and criterion coverage skipped; subject check clean). Pairs are GPU against SunFlow, sides hidden; the GPU-alone questions came first.

| question | GPU side | his pick |
| --- | --- | --- |
| `mf-light`: the room's light overall looks… (GPU alone) | – | soft and even, as on an overcast day |
| `tf-light`: the same, Tiny Flat | – | soft and even, as on an overcast day |
| `mf-day-pair`: which light looks more like a real sunny day | right | right: **GPU** |
| `mf-under-pair`: the floor under the chairs and table, box [340,470,600,630] | left | right: **SunFlow** |
| `tf-day-pair`: the same, Tiny Flat | left | left: **GPU** |
| `tf-under-pair`: the floor under the chair, box [80,280,300,490] | right | left: **SunFlow** |

Answers: `answers-20261209-210000-light-ask.json` (copied into the run folder).

Step 3 (`docs/decisions.md`, 9 Dec): IQ6 stays a fail by eye. The light transport agrees with the independent estimate at High, Standard +1 % (BL-166; Tasks 4 and 4a), the shadows are there where they could be measured (Task 5a: 0.53 of the floor's light kept under Tiny Flat's chair and 0.58 under the office's desk; Modern Flat's chair could not be separated from the table's shade, 0.89 in a box the table also shades), and the room is evened by the sky's light (79 to 85 % of the floor's by day), the likely cause, still to be tested (BL-165). No change to the renderer and no hand-made darkening; whether the sky is too bright against the sun is a new backlog item with a source (measured clear-sky diffuse against direct illuminance), not tuned here.

## Plan 9: bounced light, BL-131 and BL-164 (Task 7, 9 Dec 2026)

Renderer 0.10.3 (the installed one), RTX 3070 Ti, `tone` as `config/tunables.json` has it today for every figure. The runs were made on 12 Dec 2026 by the
calendar (a first session ended unfinished); the run folders carry that date. The GPU was under 20 % busy before each render
(`light_groups.wait_for_idle_gpu`); runs slimmed (glb, exr, preview and `lux\` deleted; `final.npz`, `final.png`, `measure.npz`, `done.json` and
`renderer.log` kept). Measuring scripts are scratch, not kept; no fix is made here.

**BL-131: High on Tiny Flat** (`compare\bl131-20261212-000204\`). `tiny-flat-35m2` of `settings-20261206-211743\packages\` (its
`scene.sh3d_render.json` is byte-identical to the Standard run's), `render --device gpu --preset high --measure`, denoise as the package says (on).

| Render | Samples | `grain` (frame / wall box) | speckles | `lightFlat16` dots | Lab plane residual, wall `[185, 5, 255, 140]` (ab / L) |
| --- | --- | --- | --- | --- | --- |
| High 0.10.3 (`tiny-flat-35m2\gpu`) | 139 | 0.0 / 0.0 | 0 | 97 | 0.61 / 0.76 |
| Standard 0.10.3, a control on the same renderer (`tiny-flat-35m2-standard\gpu`) | 64 | 0.0 / 0.0 | 0 | 120 | 0.93 / 0.62 |
| Standard 0.10.0, the 9 Dec run (`20261209-012312-wp-total\tiny-flat-35m2\gpu`) | 64 | 0.0 / 0.0 | 0 | 117 | 0.96 / 0.58 |

`grain` is `clean_check.grain` on the toned `final.npz` (`compare._toned`, as `--summary` calls it); the wall box is `[180, 0, 265, 230]`. The plane
residual is mine: the toned crop in CIELAB, the best plane over the box removed, the standard deviation of the 8 × 8 block means of what is left
(the full wall box holds the roses, so the figure is of its rose-free top). High took 23.1 s to render and 1.8 s to denoise.

**`grain` cannot judge BL-131.** It counts bright dots in flat areas and reads 0.0 on every render here, including Suhayb's own 4 Dec High render
(job `Small-flat-35mq-20261204-231718`, `diag-smallflat-20261204\a-orig`, renderer 0.8.x, 128 samples) that he called blotchy: the blotches are
low-frequency colour patches the denoiser leaves, not dots. The eye is the evidence. The comparison frame (the bedroom) shows no fridge, so the
same package was also rendered through the camera and size of that 4 Dec job (960 × 540, copied from `a-orig\scene.sh3d_render.json`; the 6 Dec
export of the same home, the 4 Dec glb was slimmed away and the exporter has changed since): High 136 samples, Standard 71 (`tiny-flat-35m2-kitchen`
and `-kitchen-standard`). Lab plane residual (ab), the 4 Dec render / High / Standard: wall `[650, 100, 790, 290]` 1.56 / 1.70 / 1.80, fridge door
`[60, 70, 250, 300]` 4.92 / 4.58 / 4.54, table top `[380, 380, 760, 500]` 2.08 / 2.19 / 2.25; `lightFlat16` 239 / 204 / 123 (its proposed bar,
TH-53, is 100 and is not in `checks`; the 4 Dec render toned with today's curve reads 204).

**Claude's look** (crops 2 to 3 times up, then again with the deviation from the crop's mean multiplied by 4 or 5, in `scratchpad\t7`, not
kept). *Wall box `[180, 0, 265, 230]`*: High, Standard 0.10.3 and Standard 0.10.0 side by side are three smooth cream walls with the same soft
light fall-off; at 4 times contrast all three show the same faint, wide mottling, High's the least. Smooth. *Dressing table* (this frame's table,
`[210, 235, 440, 330]`): smooth wood, the drawers and top clean, no colour patches in either render. *The larger back wall* `[440, 40, 550, 240]`:
smooth in the plain view; High is smoother than Standard at 4 times contrast (Standard shows pinker patches). *Kitchen view, wall right of the
cabinet, fridge door and table top*: High and Standard are smooth and alike; the 4 Dec render's wall has faint green-yellow patches, which the new
High lacks. The fridge door now reads pale lavender, a cool tint, not green (a white-balance matter, not BL-131).

**BL-131 closes** on this, on Claude's look at the crops: at High (139 samples, denoised) the bounce-lit walls, the fridge and the table are smooth and no blotchier than
Standard's. Suhayb judged only Standard (smooth, the 9 Dec re-ask), not this High render. The 4 Dec blotches were of renderer 0.8.x; since then the settings review (0.9.0: BL-130's
shorter paths) and the white point (0.10.0) have changed the picture. The caveat is that nothing measured separates the two, only the look.

**BL-164: where the wall's green comes from** (`compare\bl164-20261212-000618\`). The 8 Dec diagnosis (above, "the off-locus white points
diagnosed") rendered its variants in `diag-wp-20261208-184932\`: `base` (the package as exported; its glb is the settings review's) and
`ground-grey` (the ground texture replaced by a grey of its mean luminance; `scene.glb` differs, the JSON only in its glb hash). Both rendered
again with `light_groups.py render --seeds 7 --preset standard`: `--measure --light-groups --seed 7 --no-denoise`, 66 and 65 samples; the six
groups add up to the film within 0.001 (`sum_check`). **The back wall box of that diagnosis was not written down** (its scratch scripts were not
kept). It was recovered by searching boxes in 10 px steps for those that give all six of its figures at once (the back wall in `final.png` and
`indirect / albedo` for the three variants): many boxes between the dressing-table mirror and the paintings (x 450 to 700, y 40 to 250) agree within
about 50 K and 0.0004 Duv, so the figures hold for the wall there. The box used is `[460, 40, 550, 240]` of the 1024 × 768 frame (clear of the
paintings, x from 553, and the shelf, y from about 243). It reproduces the 8 Dec bounce figures on the new renders: `indirect / A` 7,121 K +0.0103
(8 Dec 7,130 K +0.0101) as exported, 7,444 K +0.0048 (7,444 K +0.0048) ground grey.

Each group's light on the box is the sum of its radiance over the box's pixels over the sum of the albedo, per channel (the irradiance the wall
received from that group, with the albedo divided out); the share is its luminance share of the total; CCT and Duv are `colorimetry.cct_duv` (the
Krystek locus, Duv positive above it, greenish). The groups are the light of the kind with its bounces: the sun's group is the sun's light after
it reached the wall by any path (the sunlit floor patch, the sunlit lawn seen through the window, the ceiling), the sky's the sky picture's.

| Group | As exported: share | CCT, Duv | Ground grey: share | CCT, Duv |
| --- | --- | --- | --- | --- |
| sun | 8.7 % | 4,365 K, +0.0467 | 9.9 % | 4,404 K, +0.0008 |
| sky | 90.5 % | 7,642 K, +0.0080 | 89.2 % | 7,991 K, +0.0058 |
| lamps | 0.9 % | 5,437 K, +0.0033 | 0.9 % | 5,436 K, +0.0033 |
| room, glow, ceiling | 0 | none | 0 | none |
| **total** | 100 % | **7,119 K, +0.0102** | 100 % | **7,441 K, +0.0047** |
| direct / indirect layers | 0.4 / 99.6 % | 6,667 K +0.0032 / 7,121 K +0.0103 | 0.4 / 99.6 % | 6,667 K +0.0032 / 7,444 K +0.0048 |

The sun's light on the wall is almost wholly bounced (the direct layer is 0.4 % of the wall's light), and as exported it is a saturated
yellow-green: its red, green and blue are 0.78 : 1 : 0.05, the lawn's own colour (0.078, 0.135, 0.011) after one bounce. With a grey ground it is
neutral (+0.0008). The cream paint (albedo 0.85, 0.85, 0.727, Duv +0.0068 on its own) makes the wall's reflected colour 6,470 K +0.0138 as exported
and 6,651 K +0.0083 with a grey ground.

How much of the lawn's green goes through each group: the as-exported total with one group's light taken from the ground-grey render. Total Duv
+0.0102 becomes **+0.0068 with the sun group's light** from the grey-ground render (−0.0034), **+0.0081 with the sky's** (−0.0021) and +0.0047 with
both (−0.0055, the whole difference; the lamps' and every other group's replacement changes nothing).

**Finding (no fix):** the lawn adds +0.0055 Duv to the light on Tiny Flat's back wall. **About 62 % of it (0.0034) comes through the sun's light**,
which is only 8.7 % of the wall's light but at Duv +0.047 (the sunlit lawn's bounce, in at the window), and **about 38 % (0.0021) through the
sky's**, which is 90 % of the light (the sky-lit lawn's bounce moves the sky group from +0.0058 to +0.0080). What stays with a grey ground,
+0.0047 on the light and +0.0083 on the wall, is the cream paint and the sky picture's own tint, not the lawn. BL-164's design starts here: the sun
group's bounce is where the lawn's colour is strongest per unit of light, the sky group's is where most of the light is. One seed (7), Standard,
about 18,000 pixels in the box; the 8 Dec figures, on renderer 0.9.0 at the same seed, agree within 0.0002 Duv.

## Plan 9: bounced light, records (Task 8, 12 Dec 2026)

Backlog (`docs/backlog.html`, written with `write_page_data`): **BL-132 done** (its fault, the white point ignoring a green or warm bounce, was fixed by BL-158; the
green that is left is BL-164). **BL-164 new** (open, P2, M): the lawn adds +0.0055 Duv to Tiny Flat's back wall light, 62 % through the sun's light and 38 % through the
sky's (Task 7's figures above); diagnosis only. **BL-107 and BL-130** name the 9 Dec re-ask (EX1 reads “about right” on three day homes, the walls show gentle shading) and
stay in plan until P2-9's checkpoint; **BL-115** carries the outcome (the transport agrees with the independent estimate at High, Standard +1 % (BL-166), the shadows are there where they could be measured, IQ6 stays a fail by eye,
the likely cause the sky's share of the floor's light, BL-165 to test it) and stays in plan; **BL-131** carries Task 7's look (smooth at High by Claude's look, Suhayb judged only Standard; `grain` cannot judge colour blotches) and closes
at the checkpoint. BL-107 and BL-115 were `planned` and are now `in plan`, as the plan ran. BL-131 stays `open` with no slot: it is not in P2-9's list on the roadmap, and
the checkpoint marks it done. New, all open: **BL-165** (the sky's brightness against the sun's, against measured clear-sky daylight; P2, M; kind `records`, the page has no
`check` kind), **BL-166** (Standard +1 % over the estimate; P3, S), **BL-167** (the bedroom floor's seam; P3, S), **BL-168** (an unknown light name falls into light
group 0; P3, S), **BL-169** (`test_AC_12_3_the_sky_image_faces_where_sunflow_puts_it` flaked once; P3, S; also in `CLAUDE.md`'s known-flaky list, not yet in
`config/gate-flakes.json`).

`CLAUDE.md`: the renderer is 0.10.3 (0.10.1 `--light-groups`, 0.10.2 superseded, 0.10.3 the tiled ground); the CLI row gains `--light-groups`; a row “Bounced-light tools
(Plan 9, BL-115)” names `bounce_room.py`, `bounce_estimate.py` and `light_groups.py`; `test_light_groups_report.py` joins the `PYTEST_FILES` sentence. No constant moved,
so `render-core/tests/test_config.py` is unchanged.

## Plan 9: window and sky

### The daylight check (BL-165)

Step L1 of spec `docs/superpowers/specs/2026-12-12-phase2-plan9-window-sky-design.md` §4.1, Task 2 of the plan: does LuxCore's
`sky2` with its `sun` agree with a cited clear sky, in brightness (the diffuse share) and in colour, by sun elevation and
turbidity. Tool: `render-core/tools/daylight_check.py`; source: `render-core/tools/daylight_source.json` (Bird and Riordan's
SPCTRAL2 for CIBSE's standard reference clear sky, Linke turbidity 3.5; read as Preetham's T it is 2.8 by the Ångström β, 3.5
taking T = TL; band ±25 % on the share and Δuv 0.005 on each colour, written before the run; Task 1, commits `002eaf6`,
`4d5dd61`). Each light alone on a horizontal white matte patch (kd 1) seen from above, PATHCPU at path depth 2 on the WSL CPU
(`render-core/.venv`, LuxCore 2.10.1): the irradiance is π × the film's mean radiance; E is its Rec. 709 luminance, the share
E_diff / (E_dir + E_diff), the colours CIE xy, CCT and Duv (`colorimetry.cct_duv`, clamped at 15000 K) of the sun's (direct),
the sky's (diffuse) and their sum (global). `sky2` below the horizon takes t(e), as the renderer does; the sky picture takes
`texture.gain` × k(e) × t(e). Turbidities 6 (the packages'), 2.8 and 3.5 (both ends of the source's range); elevations those of
every day package of the comparison run `20261209-180957-ground-tiles` and of the settings review's `packages` folder (the same
cases, 11 elevations), plus 10, 30, 45 and 60°. The source's row between two of its rows is interpolated linearly in elevation
(`*` in the table); below its first row (4°) there is no source.

**Run.** `%LOCALAPPDATA%\Sunroom\compare\daylight-20261212-143607\report.json` (and `stderr.log`), 12 Dec 2026: 45 rows, 14 picture
rows, `--samples 512 --seed 1`, 37 s in all (a render takes about 0.1 s). Noise: seeds 1 and 2 differ by at most 0.012 % in
E_diff and 0.013 % in E_dir at 512 samples (0.035 % at 128), at 4° and 30°, far under 1 %. The ground-tiles run's folders hold
no `.glb` (slimmed), so their picture rows come from the review's packages, which are the same homes. Command:

    C=/mnt/c/Users/Suhayb/AppData/Local/Sunroom/compare
    render-core/.venv/bin/python render-core/tools/daylight_check.py --packages $C/20261209-180957-ground-tiles \
        --packages $C/settings-20261206-211743/packages --turbidities 6,2.8,3.5 --extra 10,30,45,60 --samples 512 --seed 1 \
        --out $C/daylight-20261212-143607/report.json

The cases by elevation: −2.04° example7-twilight; 3.87° example7-dusk; 14.99° example7-low-sun; 15.46° modern-flat (both);
26.20° alps-hotel; 29.43° rent-A9; 34.36° factory-house (both views); 42.85° example7 (day, dof, lamps-day, panorama,
pendant-day); 45.65° modern-office (both views); 51.45° tiny-flat-35m2; 60.14° bedroom (both views). Every row from 10° up is
inside the source's tested range (zenith ≤ 80°); no rendered row lies between 4° and 10°.

Share: measured (source; measured / source − 1). Each colour: measured CCT (the source's) and the uv distance to the source's xy.

| elevation (°) | T | share (source; off) | direct CCT K (source) Δuv | diffuse CCT K (source) Δuv | global CCT K (source) Δuv | agree: share, direct, diffuse, global |
| --- | --- | --- | --- | --- | --- | --- |
| -2.0449 | 2.8 | 1.000 (no source) | – | 5475 | 5475 | –, –, –, – |
| -2.0449 | 3.5 | 1.000 (no source) | – | 5430 | 5430 | –, –, –, – |
| -2.0449 | 6 | 1.000 (no source) | – | 5652 | 5652 | –, –, –, – |
| 3.8682 | 2.8 | 0.967 (no source) | 2260 | 7554 | 7181 | –, –, –, – |
| 3.8682 | 3.5 | 0.986 (no source) | 2033 | 7134 | 6977 | –, –, –, – |
| 3.8682 | 6 | 0.999 (no source) | 1478 | 6348 | 6340 | –, –, –, – |
| 10 | 2.8 | 0.683 (0.599; +0.141) | 3528 (3642) 0.0039 | 9940 (8477) 0.0095 | 6721 (5716) 0.0102 | yes, yes, **no**, **no** |
| 10 | 3.5 | 0.775 (0.599; +0.294) | 3294 (3642) 0.0106 | 8785 (8477) 0.0057 | 6742 (5716) 0.0104 | **no**, **no**, **no**, **no** |
| 10 | 6 | 0.942 (0.599; +0.573) | 2653 (3642) 0.0358 | 7083 (8477) 0.0096 | 6610 (5716) 0.0099 | **no**, **no**, **no**, **no** |
| 14.9852 | 2.8 | 0.501 (0.465*; +0.079) | 4081 (4135) 0.0022 | 11282 (8458) 0.0129 | 6326 (5540) 0.0083 | yes, yes, **no**, **no** |
| 14.9852 | 3.5 | 0.592 (0.465*; +0.274) | 3867 (4135) 0.0064 | 9675 (8458) 0.0073 | 6295 (5540) 0.0080 | **no**, **no**, **no**, **no** |
| 14.9852 | 6 | 0.824 (0.465*; +0.773) | 3249 (4135) 0.0236 | 7411 (8458) 0.0069 | 6254 (5540) 0.0077 | **no**, **no**, **no**, **no** |
| 15.4577 | 2.8 | 0.488 (0.457*; +0.067) | 4121 (4163) 0.0020 | 11392 (8472) 0.0131 | 6300 (5542) 0.0081 | yes, yes, **no**, **no** |
| 15.4577 | 3.5 | 0.577 (0.457*; +0.263) | 3909 (4163) 0.0060 | 9745 (8472) 0.0074 | 6264 (5542) 0.0077 | **no**, **no**, **no**, **no** |
| 15.4577 | 6 | 0.811 (0.457*; +0.775) | 3295 (4163) 0.0227 | 7438 (8472) 0.0067 | 6218 (5542) 0.0073 | **no**, **no**, **no**, **no** |
| 26.2009 | 2.8 | 0.310 (0.325*; -0.047) | 4750 (4702) 0.0016 | 13548 (8824) 0.0159 | 6152 (5618) 0.0057 | yes, yes, **no**, **no** |
| 26.2009 | 3.5 | 0.372 (0.325*; +0.145) | 4575 (4702) 0.0026 | 11163 (8824) 0.0097 | 6052 (5618) 0.0048 | yes, yes, **no**, yes |
| 26.2009 | 6 | 0.585 (0.325*; +0.799) | 4040 (4702) 0.0128 | 8021 (8824) 0.0046 | 5853 (5618) 0.0027 | **no**, **no**, yes, yes |
| 29.4338 | 2.8 | 0.280 (0.302*; -0.071) | 4870 (4803) 0.0017 | 14161 (8925) 0.0165 | 6154 (5651) 0.0054 | yes, yes, **no**, **no** |
| 29.4338 | 3.5 | 0.337 (0.302*; +0.116) | 4702 (4803) 0.0022 | 11576 (8925) 0.0103 | 6051 (5651) 0.0044 | yes, yes, **no**, yes |
| 29.4338 | 6 | 0.538 (0.302*; +0.782) | 4189 (4803) 0.0112 | 8213 (8925) 0.0040 | 5837 (5651) 0.0022 | **no**, **no**, yes, yes |
| 30 | 2.8 | 0.276 (0.298; -0.072) | 4888 (4822) 0.0016 | 14271 (8944) 0.0166 | 6158 (5656) 0.0054 | yes, yes, **no**, **no** |
| 30 | 3.5 | 0.332 (0.298; +0.115) | 4723 (4822) 0.0021 | 11650 (8944) 0.0104 | 6054 (5656) 0.0044 | yes, yes, **no**, yes |
| 30 | 6 | 0.531 (0.298; +0.784) | 4212 (4822) 0.0110 | 8248 (8944) 0.0039 | 5838 (5656) 0.0022 | **no**, **no**, yes, yes |
| 34.3641 | 2.8 | 0.245 (0.274*; -0.107) | 5015 (4922) 0.0018 | 15000 (9063) 0.0174 | 6165 (5693) 0.0051 | yes, yes, **no**, **no** |
| 34.3641 | 3.5 | 0.295 (0.274*; +0.074) | 4860 (4922) 0.0016 | 12257 (9063) 0.0113 | 6063 (5693) 0.0041 | yes, yes, **no**, yes |
| 34.3641 | 6 | 0.479 (0.274*; +0.746) | 4375 (4922) 0.0094 | 8528 (9063) 0.0029 | 5844 (5693) 0.0020 | **no**, **no**, yes, yes |
| 42.8527 | 2.8 | 0.203 (0.242*; -0.158) | 5195 (5068) 0.0021 | 15000 (9265) 0.0191 | 6196 (5747) 0.0048 | yes, yes, **no**, yes |
| 42.8527 | 3.5 | 0.245 (0.242*; +0.013) | 5055 (5068) 0.0012 | 13567 (9265) 0.0131 | 6104 (5747) 0.0040 | yes, yes, **no**, yes |
| 42.8527 | 6 | 0.407 (0.242*; +0.685) | 4612 (5068) 0.0073 | 9106 (9265) 0.0012 | 5895 (5747) 0.0020 | **no**, **no**, yes, yes |
| 45 | 2.8 | 0.195 (0.235; -0.168) | 5230 (5098) 0.0021 | 15000 (9311) 0.0195 | 6203 (5759) 0.0048 | yes, yes, **no**, yes |
| 45 | 3.5 | 0.235 (0.235; +0.002) | 5094 (5098) 0.0012 | 13914 (9311) 0.0135 | 6114 (5759) 0.0040 | yes, yes, **no**, yes |
| 45 | 6 | 0.393 (0.235; +0.672) | 4659 (5098) 0.0069 | 9256 (9311) 0.0010 | 5909 (5759) 0.0020 | **no**, **no**, yes, yes |
| 45.6492 | 2.8 | 0.193 (0.233*; -0.171) | 5240 (5106) 0.0022 | 15000 (9321) 0.0196 | 6206 (5762) 0.0047 | yes, yes, **no**, yes |
| 45.6492 | 3.5 | 0.233 (0.233*; -0.002) | 5104 (5106) 0.0012 | 14027 (9321) 0.0137 | 6117 (5762) 0.0040 | yes, yes, **no**, yes |
| 45.6492 | 6 | 0.389 (0.233*; +0.667) | 4672 (5106) 0.0068 | 9299 (9321) 0.0009 | 5914 (5762) 0.0020 | **no**, **no**, yes, yes |
| 51.451 | 2.8 | 0.176 (0.219*; -0.198) | 5318 (5167) 0.0023 | 15000 (9410) 0.0206 | 6222 (5784) 0.0047 | yes, yes, **no**, yes |
| 51.451 | 3.5 | 0.212 (0.219*; -0.033) | 5190 (5167) 0.0012 | 14919 (9410) 0.0148 | 6141 (5784) 0.0040 | yes, yes, **no**, yes |
| 51.451 | 6 | 0.357 (0.219*; +0.626) | 4778 (5167) 0.0059 | 9680 (9410) 0.0014 | 5948 (5784) 0.0022 | **no**, **no**, yes, yes |
| 60 | 2.8 | 0.158 (0.204; -0.227) | 5401 (5234) 0.0024 | 15000 (9530) 0.0214 | 6230 (5813) 0.0045 | yes, yes, **no**, yes |
| 60 | 3.5 | 0.191 (0.204; -0.066) | 5281 (5234) 0.0012 | 15000 (9530) 0.0157 | 6157 (5813) 0.0039 | yes, yes, **no**, yes |
| 60 | 6 | 0.320 (0.204; +0.570) | 4892 (5234) 0.0050 | 10158 (9530) 0.0026 | 5977 (5813) 0.0022 | **no**, **no**, yes, yes |
| 60.1428 | 2.8 | 0.158 (0.204*; -0.227) | 5402 (5235) 0.0024 | 15000 (9531) 0.0214 | 6231 (5813) 0.0045 | yes, yes, **no**, yes |
| 60.1428 | 3.5 | 0.190 (0.204*; -0.066) | 5282 (5235) 0.0012 | 15000 (9531) 0.0157 | 6158 (5813) 0.0039 | yes, yes, **no**, yes |
| 60.1428 | 6 | 0.320 (0.204*; +0.570) | 4894 (5235) 0.0050 | 10165 (9531) 0.0026 | 5978 (5813) 0.0022 | **no**, **no**, yes, yes |

**The sky picture** (the `texture` day packages; its light alone, at `texture.gain` 24281 × k(e) × t(e), beside `sky2`'s at
turbidity 6). Every home but one draws the same picture (SHA-256 `4ddad8c2…`); factory-house-view2 draws another.

| case | elevation (°) | k(e) × t(e) | picture E_diff | over sky2's (T 6) | picture CCT K, Duv | Δuv to sky2's diffuse (T 6) |
| --- | --- | --- | --- | --- | --- | --- |
| bedroom | 60.1428 | 1.0409 | 25361 | 0.999 | 12961, +0.0077 | 0.0090 |
| bedroom-view2 | 60.1428 | 1.0409 | 25360 | 0.999 | 12962, +0.0077 | 0.0090 |
| example7 | 42.8527 | 0.9851 | 24013 | 0.998 | 12956, +0.0077 | 0.0131 |
| example7-dof | 42.8527 | 0.9851 | 24001 | 0.998 | 12961, +0.0077 | 0.0131 |
| example7-dusk | 3.8682 | 0.2703 | 6585 | 0.998 | 12961, +0.0077 | 0.0314 |
| example7-lamps-day | 42.8527 | 0.9851 | 24001 | 0.998 | 12961, +0.0077 | 0.0131 |
| example7-low-sun | 14.9852 | 0.6043 | 14723 | 0.999 | 12960, +0.0077 | 0.0226 |
| example7-panorama | 42.8527 | 0.9851 | 24002 | 0.998 | 12961, +0.0077 | 0.0131 |
| example7-pendant-day | 42.8527 | 0.9851 | 24003 | 0.998 | 12959, +0.0077 | 0.0131 |
| example7-twilight | -2.0449 | 0.0179 | 436 | 1.004 | 12962, +0.0077 | 0.0386 |
| factory-house-view2 | 34.3641 | 0.9113 | 10929 | 0.491 | 15000, +0.0008 | 0.0192 |
| modern-office | 45.6492 | 1.0030 | 24437 | 0.999 | 12960, +0.0077 | 0.0123 |
| modern-office-view2 | 45.6492 | 1.0030 | 24447 | 0.999 | 12954, +0.0077 | 0.0122 |
| tiny-flat-35m2 | 51.451 | 1.0256 | 24987 | 0.997 | 12961, +0.0077 | 0.0107 |

The picture's light is `sky2`'s at turbidity 6 in brightness, within 0.4 % (k(e) does what it was measured for), except
factory-house-view2's picture (0.49). Its colour is one colour at every elevation, 12960 K at Duv +0.0077, 0.009 to 0.039 in uv
from `sky2`'s diffuse light at 6 and 0.012 to 0.017 from the source's diffuse light (outside the band at every source row).

**The answer to BL-165.**
- **Brightness (the share).** At turbidity 6 the sky's share of the light is 0.57 to 0.80 above the source's (relative) at every
  row from 10° to 60° (0.53 against 0.30 at 30°); the share alone cannot tell a too-bright sky from a too-dim sun. At 2.8 the share is within the band
  at every row from 10° to 60° (+0.14 at 10°, −0.23 at 60°), and at 3.5 from 26° up (+0.26 to +0.29 from 10° to 15.5°).
- **Colour.** The direct light agrees at 2.8 at every row and at 3.5 from 26° up; at 6 it misses at every row (the sun is
  warmer than the source's, by 0.005 to 0.036 in uv). The diffuse light misses at 2.8 and 3.5 at every row: `sky2`'s sky is
  bluer than the source's at every row (8800 K to past 15000 K against 8500 to 9500 K, Δuv 0.006 to 0.021); at 6 it agrees from 26° up.
  The global light agrees at 6 from 26° up, at 3.5 from 26° up and at 2.8 from 43° up; below 26° it misses at every turbidity.
- **No turbidity agrees in everything.** 6 agrees in the colours of the diffuse and the global light from 26° up and misses
  the share by more than half at every row and the direct colour at every row; 2.8 and 3.5 agree in the share (2.8 at every row,
  3.5 from 26° up) and in the direct colour (2.8 at every row, 3.5 from 26° up) and miss the diffuse colour at every row. Every one of the 39 rows with a source has at
  least one miss (`bandMisses`; the 6 rows at −2.04° and 3.87° have no source).
- **Turbidity 6 is not supported** by the source: its share misses the band at every row with a source, and the source's
  `turbidity.note` reads 6 as an aerosol depth of 0.51 at 500 nm, Bird and Riordan's turbid case, not a clear sky.

STOP: the figures go to Suhayb (spec §4.2, last row: `sky2` misses the source's band). What to do about LuxCore's own sky is
his choice, not a tuning. Turbidity is reported here, never selected.

**Tool notes.** The brief's test that the sun's irradiance follows sin e (30° over 60° within 2 %) cannot hold: LuxCore's sun
dims through the air mass (0.343 against 0.577 at turbidity 6), so the test checks the sine through Beer-Lambert (one optical
depth from two disjoint elevation pairs, 0.618 and 0.612 at 6, 0.307 and 0.299 at 2.8). Ruling R1: `twilight_factor` is never 0
(held at 0.003955 below −6°), so “nothing else lights the patch” is tested at −5° with the sky's gain at 0 and with the sun
below the horizon, both exactly 0. The band on the share is relative to the source (|share / source − 1| ≤ 0.25).

### The two arms (CW6)

Step L1's two-arm measurement (spec §4.1, §4.2; Task 5 of the plan; tool `plugin/tools/sky_arms.py`, commits `b179184`,
`da064f0`), on renderer 0.10.4 (installed 12 Dec 2026, `hello` 0.10.4, LuxCore 2.10.1, RTX 3070 Ti, OptiX). Packages: the
settings review's `settings-20261206-211743\packages` (exported by plugin 0.4.1; read only). Arm T at turbidity 2.8, the cited
source's preferred reading (`daylight_source.json` `turbidity.value`, range 2.8 to 3.5; the packages' 6 is not supported, so T
ran); arm S with `--sky-light physical`. Seeds 1, 7, 11, 17, preset standard, denoised.

**Run.** `%LOCALAPPDATA%\Sunroom\compare\sky-arms-20261212-151443\` (`report.json`; the commands below), 44 renders,
all `done` on the GPU, 18 min 23 s (64 to 88 samples each, the standard time halt; `example7-dof` 64 to 88, `modern-flat` 72 to 84). Modern Flat got no S (its sky is `physical`
already). The T jobs carry the note `sky: the elevation factors are for turbidity 6; the package's is 2.8`. Slimmed: the arms'
`.glb` copies deleted (3.2 GB left: each seed's `final.png`, `final.npz`, `measure.npz`, which the report reads).

    C=/mnt/c/Users/Suhayb/AppData/Local/Sunroom/compare
    render-core/.venv/bin/python plugin/tools/sky_arms.py run --cases-root $C/settings-20261206-211743/packages \
        --cases example7-dof,example7-low-sun,example7,modern-flat --out $C/sky-arms-20261212-151443 --turbidity 2.8
    render-core/.venv/bin/python plugin/tools/sky_arms.py report $C/sky-arms-20261212-151443 \
        --boxes plugin/tools/cw6_boxes.json --daylight $C/daylight-20261212-143607/report.json

**Boxes, first rule (withdrawn).** Task 4's `place_boxes` asked every pixel of a 48 px box for a sun-group share of at least
0.5 (sun) or at most 0.05 (shade), and placed nothing on any of the three cases. The rule was wrong twice: the sun group
counts the sun's bounced light too, so a floor in shade lit by bounce reads about half “sun” (`example7-dof`'s bank shade box:
0.42 on average) and never 0.05; and a pixel's share at 64 samples is noise (in that box 0.00 at the 5th percentile, 0.87 at
the 95th), so no square passes a test on every pixel.

**Boxes, fixed rule** (12 Dec 2026, ruling of the plan's controller; `place_boxes`, `test_sky_arms.py`). A box is judged by its
means over its pixels, the base's four seeds' `measure.npz` averaged: shade, a direct share (`direct` over `direct` +
`indirect`, the channels summed) of at most 0.05; sun, a sun-group share and a direct share both of at least 0.5. Unchanged:
no pixel of glass or sky, the shade's mean albedo within 0.02 per channel of the sun's, the nearest such shade box, the order.
No new renders. Placed again on the run:
- `example7`: shade [300, 720, 348, 768], sun [428, 720, 476, 768]. Crops (base, seed 1) looked at: neither shows its subject
  alone. The shade box is half the tiled floor in shade and half the dining table's black leg; the sun box is sunlit tiles
  with a black chair leg and the table's dark edge across it. `seen` stays null (the report lists it in `unseen`).
- `example7-low-sun` and `modern-flat`: no sun box. No 48 px box off glass and sky gets half its light from the sun: the
  largest mean sun-group share is 0.25 (`example7-low-sun`) and 0.26 (`modern-flat`), 0.28 and 0.30 at 24 px; their sun
  patches are narrow (about 10,400 pixels each with a pixel share of 0.5 or more). Stopped there; no threshold loosened.
- `example7-dof` keeps the bank's boxes. Its sun box [330, 330, 480, 400] is the rug by the coffee table, a different material
  from the tiled floor of its shade box [0, 560, 300, 768] (mean albedos 0.230 and 0.443, 93 % apart): its figure compares tile
  in shade with rug in sun. The crops (base, seed 1): the shade box is tiles in shade (a sofa foot at its top edge); the sun box
  is the rug with sun streaks and the table's shadow across it. The report's `sunPatch` passes it (0.827, over 0.5); the shares
  are refused for the albedo gap. Its `seen` stays the bank's “2026-12-05”.

**Figures** (CW6's relative colour, ΔE00 against the base less the base's seed noise; visible at net ≥ 3):

| case | arm | dE | noise | net | visible |
| --- | --- | --- | --- | --- | --- |
| example7-dof (bank boxes: tile vs rug) | T (2.8) | 3.711 | 0.147 | 3.564 | yes |
| example7-dof (bank boxes: tile vs rug) | S (sky2) | 1.755 | 0.147 | 1.608 | no |
| example7 (boxes not seen: half table leg) | T (2.8) | 3.692 | 0.200 | 3.492 | yes |
| example7 (boxes not seen: half table leg) | S (sky2) | 0.784 | 0.200 | 0.583 | no |
| example7-low-sun | T, S | – | – | – | no sun box |
| modern-flat (IQ6) | T | – | – | – | no sun box (S not run: sky2 already) |

**Light on the shade box** (each group's share, the mean of the four seeds; sun / sky, lamps 0.001) and `bounceShareShade`
(INDIRECT over DIRECT + INDIRECT diffuse on the shade box):

| case | arm | shade: sun / sky | sun box: sun / sky | bounceShareShade |
| --- | --- | --- | --- | --- |
| example7 | base | 0.474 / 0.525 | 0.938 / 0.062 | 0.997 |
| example7 | T | 0.582 / 0.417 | 0.959 / 0.041 | 0.998 |
| example7 | S | 0.398 / 0.602 | 0.892 / 0.108 | 0.996 |
| example7-dof | base | 0.506 / 0.493 | 0.833 / 0.167 | 0.998 |
| example7-dof | T | 0.613 / 0.387 | 0.886 / 0.113 | 0.999 |
| example7-dof | S | 0.410 / 0.589 | 0.721 / 0.278 | 0.992 |

`example7-dof`'s shares are plain radiance shares (each group's summed radiance over the box) read from `measure.npz`
directly, because the report refuses them for the albedo gap; `example7`'s are the report's irradiance shares (the radiance
divided by the albedo). The two are not the same measure. The shade is bounce-dominated in both (over 99 % indirect): its sun share is the sun's bounced light, and T raises
it, S lowers it.

**Modern Flat (the IQ6 case).** Rendered (base and T, four seeds each), but no figure: no sun box (above).

**Decision: `stop`.** The daylight check (`daylight-20261212-143607`) has 39 `bandMisses` (sky2 misses the cited band at every
row with a source), so spec §4.2 stops, whatever the arms say. The arms alone read `incomplete`: `example7-low-sun` has no
boxes and `example7-dof`'s shares are refused (the tile and the rug). On the two cases with a figure, T moves it past the floor
(net 3.56 and 3.49) and S does not (1.61 and 0.58), which would read `L2prime` were the others readable; but neither case's
boxes show one floor in shade and in sun alone (`example7-dof`: two materials; `example7`: not seen, half table leg). The
figures go to Suhayb with the stop.

### The reflection (MT7, Task 9)

Spec §3.1: the glass's reflection R is kept as `sky_reflection` in `final.npz` and added over the painted sky, after the glow,
with the glow's formula (`tone._add_the_reflection`). Fixture: the test room by day with a sky picture, window glass and a
20 kW white light panel behind the camera near the north wall (`fixturegen.make_package(light_panel=20000)`), whose mirror
image falls in the pane's right part; the left part reflects only the room. CPU, High, seed 7, 128 × 96
(`render-core/tests/test_sky_reflection.py`; boxes: the panel's reflection, 2 px in, and the empty pane, 6 px away).

**R from the raw film, not the denoised one.** The spec's R at a pixel the sky covers fully is radiance − S. Taken from the
denoised radiance less the raw S (EMISSION), it is S's own noise: archglass passes a camera ray at random, so the raw S of the
empty pane varies by about 460 (sd, luminance) round a mean of 6,500 and the denoised radiance does not; clipped at 0, that
noise reads as grain in the whole pane (64 × 48 prototype: `clean_check.pane_noise` of the empty pane 6.49 levels against 1.02
without R; bar: without + 1.0, Review Focus 1). From the raw film, raw RGB − S is the reflected samples' radiance sample for
sample (the pass-through noise cancels), so the engine takes R from the raw film for previews and finals alike, with
`background` None: raw − S where the sky covers the pixel fully, 0 at its rims (their remainder is their background, as
before). `rebase_on_denoised` returns its background ((1 − s) × background, 0 at full coverage) for
`sky_layers.sky_reflection`'s other form; the engine does not use it. Behind a lamp's glowing glass S is RGB − G already, so
R is 0 there.

**Smoothing.** The raw R is grainy (few reflected samples): on the 0.6 glass of `test_engine`'s pane test (128 × 96, 64
samples, denoised) the pane noise at +1 EV was 5.37 levels with raw R (0.17 without R; `checks.paneNoiseMax` 1.0). A plain box
mean over the fully covered pixels gave 1.61, 1.15 and 0.86 at radius 1, 2, 3 on one seed, but up to 1.29 (3) and 1.10 (5)
over eight seeds of each glass, and it blurs a bright reflection into the pane beside it. So R is smoothed by a guided filter
(He, Sun and Tang 2010) over the fully covered pixels, radius 5, eps (0.1 × the guide's median)² (`sky_layers.smooth_reflection`,
`REFLECTION_RADIUS_PX`, `REFLECTION_EDGE_SHARE`; ledger group 3, measured on this fixture only and re-measured on the pack at
Task 13). A reflection the image shows keeps its edge (within a pixel), with a soft halo on its dim side within 10 px.

**The guide, fix round 1 (textured sky).** Guided by the image's luminance alone, a textured view leaks into R: with a checker
sky picture (light and dark squares 4° across, about 8 px; `test_sky_reflection.checker_picture`), R in the empty pane, beyond
the panel's halo, was up to 17 % higher on the dark squares than on the light ones (seed 3; 2 to 3 % on seeds 1 and 2), and
within the halo 10 to 15 % on every seed. The guide is now the image's luminance divided by the painted sky's (the sky layers'
colour, linear, floored at 1e-3): beyond the halo the two means differ by −4.8 to +8.5 % over seeds 1 to 8, of both signs, as
the unsmoothed R's do (−11.9 to +6.7 %): noise, not the pattern (bar in the test: 12 %); within the halo the dark squares are
still lifted more. A render's light/dark gap is within the CPU film's run-to-run noise (seed 7 is not reproducible on the
multithreaded film), so the test that discriminates is synthetic (`test_a_textured_view_is_not_stamped_onto_the_reflection`,
seeds 11 to 13): far from a bright reflection the gap is +0.0 to +0.9 % and the grain inside a square 1.2 to 1.3 against the
raw 69.7 to 74.2; within its halo the old guide stamps the pattern (light squares 86 to 95 % above dark), the new one 20 to 26 %
the other way. The checker pane's noise, dominated by the picture's own edges, is 28.48 with R and 29.23 without (bar:
without + 1.0). Over eight seeds of each flat-sky glass the pane noise is at most 0.25, 0.29 and 0.42 at −1, 0 and +1 EV (two runs).

**Cost.** The filter runs on the bounding box of the fully covered pixels grown by its radius (the same result as over the
whole frame, `test_smoothing_the_window_alone_equals_the_whole_frame`): one call on synthetic arrays with a window of 15 % of
the frame takes 22 ms at 1024 × 768 and 320 ms at 3840 × 2160 (Ryzen 9 5900X, one thread of NumPy), once per preview and once
for the final. Two windows at opposite corners make the box the whole frame: about 2.9 s per preview call at 4K.

**Evidence.** (a) On the panel fixture (128 × 96, High, seed 7, undenoised), none of the 759 fully covered pane pixels has raw
RGB − S below 0 in any channel before the clamp (smallest 10.4; S about 6,420): the subtraction is sample for sample. (b) With
the room's floor, walls and ceiling at albedo 0 and no panel, the empty pane's R is 3.9 on average over the whole pane (largest
28.9) against S 6,369: 0.06 % of the sky, what the glass reflects when the room reflects nothing.

**The panel and the split where the glass tints S** (spec §3.1, step 5; luminance means, High, seed 7, denoised; S from the
undenoised render):

| glass | R, empty pane | R, panel's reflection | S, empty pane (raw) | R / S, empty pane | pane noise, empty pane, with / without R | toned panel box, with / without R |
| --- | --- | --- | --- | --- | --- | --- |
| clear (1, 1, 1) | 148.8 | 4,054.6 | 6,388.1 | 0.023 | 0.22 / 0.17 | 253.1 / 135.1 |
| tinted (0.7, 0.85, 0.8) | 139.4 | 4,177.7 | 5,282.5 | 0.026 | 0.22 / 0.17 | 254.1 / 133.0 |

The empty pane's R is the room's reflection, the same with and without the tint (the tinted glass's is 6 % lower, and not in
the tint's hue: RGB 152.9, 135.3, 139.8 against the clear glass's 171.2, 142.0, 149.7), so the tint did not leak into R; it is
under the 5 % of S that would have stopped the task. The panel's reflection is 27 to 30 times the empty pane's (bar: 10). The
GPU figure for `example7-pendant-day`'s `p7-door-shine` box is deferred to Task 13, after the renderer is installed.

### The horizon line (e7-seam)

Spec §3.2: the painted sky D keeps today's rule unless a measurement shows that the line where it meets the view comes from
the view's exposure, not from the picture. Measured on 12 Dec 2026 (Task 11).

**Package.** `example7` exported by this branch's plugin 0.4.2 (`windows_test.sh --select ComparisonWinTest
-Dsunroom.compare.cases=example7`; 1024 × 768, Default lens, day, the home's ceiling setting); its glb carries 3
`windowGlass` materials (`validate_package.py`: valid, 0 errors). Copied out of `plugin/build/windows-out/compare/example7/`
to a scratch folder (not kept).

**Render.** `render-core/.venv/bin/python -m sunroom_render render ... --preset draft --measure` with this branch's code
(WSL's LuxCore picked the GPU, RTX 3070 Ti): Draft, 19 samples, denoised, 6.7 s render. f (the view factor) = 0.506.

**Method.** Box `e7-seam`, x 190 to 344, y 170 to 239 (x0, y0, x1, y1 of `eye_questions.json`). Per column, the first row
where `sky_mask` falls below 0.5 after a row at 0.5 or above; the step is the mean luma (Rec. 709 weights on sRGB codes) of
the 3 rows from that row down less that of the 3 rows above it. 89 of 155 columns have such a row (the others are window
frame or leaves only); in 47 of them it is the straight edge where the sky meets the garden hedge (rows 212 to 216), the
rest are leaf edges and the pergola's corner. The picture's own step is the same difference on the sky picture's colour
along each pixel's ray (`sky_colour.sky_colour_image` of the package's sky map and camera; it equals `final.npz`'s
`sky_colour` exactly in the rows above). The picture's horizon falls on row 215 in this camera, where the hedge's edge is;
SH3D's map is mirrored below its horizon, so the picture is flat across it.

| step (codes, below − above) | all 89 columns: median [range] | hedge edge, 47 columns: median [range] |
| --- | --- | --- |
| render, with the view exposure (f = 0.506), D as is | −14.8 [−81.5, 76.6] | −19.0 [−44.7, −10.6] |
| render, without the view exposure (`tone.windowViewStops` 100, f = 1) | +24.6 [−77.8, 78.0] | +26.6 [−19.5, 35.9] |
| the picture, D as is | +0.1 [−2.2, 6.7] | 0.0 [−0.1, 0.5] |
| the picture, D dimmed by f | 0.0 [−1.7, 5.0] | 0.0 [0.0, 0.4] |
| render, with the view exposure and D dimmed by f (the change below) | +16.2 [−61.5, 112.4] | +16.7 [−33.1, 28.8] |

At the hedge edge the sky above reads 171 and the hedge below 156.5 with the view exposure; without it the hedge is 26.6
brighter than the sky. **Decision:** the picture's step (0.0) does not account for the render's (−19.0) within 3 codes, so
the line is not in the picture: by the spec's rule D is dimmed with the view exposure, srgb((1 − w + w f) × lin(D)) after
the paint factor (`tone._sky_colour`; `test_painted_sky_follows_the_view_exposure`; at f = 1 byte for byte as before;
`test_reflection_keeps_the_room_exposure` now compares against the same image with D dimmed by f and no view exposure). The
sky and the hedge are then toned at one exposure and the edge keeps the sign it has without the view exposure (the hedge
brighter, +16.7 against +26.6); what remains is the edge between two objects, not a step of the picture. Whether the line
still reads as wrong is for the eye question `e7-seam` at Task 13, on the GPU install.

The rule alone did not separate the cause here. The picture's step is flat by construction at row 215 (at most 6.7 codes
over all 89 columns), and the render without the view exposure (+26.6) fails the 3-code test too. What ties the step to the
view exposure is the sign swing: −19.0 with it against +26.6 without. The change flips the step back to +16.7; it does not
remove it (|step| 19.0 → 16.7). This is one Draft render, with no repeat and no seed, so the noise floor against a 3-code
criterion is unknown; it is measured again at Standard on the GPU at Task 13.

The change dims the whole painted sky: the mean luma over the 36,391 pixels the sky covers fully is 175.9 before and 133.4
after (about a stop in linear light), against 168.4 for the 3D view and 117.6 for the room. So the painted sky is now darker
than the 3D view below it and about 16 codes above the room, which narrows D5's "brighter than the room" for the sky. This
is for Suhayb's verdict at Task 13.

### Part W measured (renderer 0.11.0)

Task 13, 12 Dec 2026. Renderer 0.11.0 (commit 0e9840b) installed on Windows: `hello` says `"renderer": "0.11.0"`, LuxCore
2.10.1, RTX 3070 Ti, OptiX; the kernels were cached (pre-warm 0.89 s). Plugin 0.4.2 built (`Sunroom-0.4.2.sh3p`), not
installed (Suhayb's step). `pytest` 1905 passed, 1 skipped (no known flake failed); `./gradlew build` passed.

**Exports** (plugin 0.4.2, `windows_test.sh --select ComparisonWinTest`, then with `-Dsunroom.calibration=true`, then with
`-Dsunroom.compare.review=true`), copied out to `%LOCALAPPDATA%\Sunroom\compare\window-export-20261212-195653\`: `all\` (the
18 pack cases and the 12 review cases, the same 30 cases as the ground-tiles run; 4.9 GB) and `calib\` (20 calibration
homes). `validate_package.py` on all 50: valid, 0 validator errors. `windowGlass` materials: Example7's ten cases 3,
`alps-hotel` 2, `rent-A9` 2, `modern-flat` and `tiny-flat-35m2` 1, `bedroom` 3, `factory-house` 8, `modern-office` 2, the
calibration homes 0.

**The scene check** (spec §5): `scene_props.py dump` of the five night packages (`example7-night`, `modern-flat-night`,
`modern-flat-night-ceiling-off`, `example7-lamps-night`, `alps-hotel-lamps-night`; `rent-A9` is a day home) and the 20
calibration packages, with main's code (renderer 0.10.3) and this branch's, then `scene_props.py diff --allow
'scene\.materials\.[^.]+\.id'`: exit 0, **10 differences, all allowed, 0 not allowed**, each old "4244" new "4245" on a
material whose glTF material carries `windowGlass` (kind glass): `example7-night` and `example7-lamps-night` m34, m36, m51;
`modern-flat-night` and `modern-flat-night-ceiling-off` m11; `alps-hotel-lamps-night` m164, m213. The calibration homes: no
difference. The calibration renders were not run: `compare.py --summary` of a normal run does not read them, and their
scenes are identical.

**The comparison run** `compare\20261212-200348-window-view` (`compare.py --cases-root ...\window-export-20261212-195653\all
--tag window-view`, Standard, no seed, 30 cases, 12.7 min, every case compared; 8.9 GB, 2.6 GB after the glb, exr, preview
and lux copies were deleted). `compare.py --summary` of it, alone and with `--previous ...\20261209-180957-ground-tiles`, and of
the ground-tiles run alone (today's tunables for both): 46 marks fail now against 47 then; **no mark that passed fails**; one
passes now, `skyBehindGlow:example7-pendant-day` (darker share 0.0111 → 0.0042, mask difference 0.0183 → 0.0069; the bar
0.01; 0.0186 to 0.0128 was the seed noise measured on 9 Dec). With `--previous` no `noise` or `nightW` mark fails. Marks whose
figure moved by more than 2 % (pass unchanged in each): `tm5:example7-pendant-day` 133.4 → 65.7 (bar 2 to 25, fails both),
`tm5:modern-office-night` 4.34 → 3.63, `tm5:bedroom-view2` 12.16 → 11.23, `tm5:bedroom-view2-night` 2.49 → 2.20,
`tm5:modern-flat-ceiling-off` 3.99 → 3.86, `tm5:modern-office-view2-night` 1.57 → 1.50 (fails both), `b:example7-night` 0.314 →
0.332 (fails both), `b:modern-flat-night` 0.705 → 0.739 (fails both), `b:modern-flat-night-ceiling-off` 0.406 → 0.427,
`cw1:bedroom` 1.246 → 1.192, `cw1:modern-office` 0.834 → 0.809, `cw1:example7-pendant-day` 0.300 → 0.311, `cw1:example7-panorama`
0.413 → 0.427, `cw1:rent-A9` 0.200 → 0.193, `c:tiny-flat-35m2` 0.0016 → 0.0001, `wallB:example7-low-sun` −0.28 → −0.24.

**Pane noise (the stop).** `paneNoise` of the GPU image, now against the ground-tiles run (bar `checks.paneNoiseMax` 1.0):
`bedroom-view2` **1.571** (0.269), `example7-pendant-day` **1.477** (0.425), `modern-office` **1.142** (0.202),
`example7-panorama` 1.260 (1.077, above the bar before too), `example7-dof` 0.561 (0.225), `example7-low-sun` 0.517 (0.194),
`modern-office-view2` 0.446 (0.189), `example7-dusk` 0.444 (0.194), `example7` 0.349 (0.194), `example7-twilight` 0.304 (0.146),
`tiny-flat-35m2` 0.267 (0.071), `factory-house-view2` 0.241 (0.241); `bedroom` and `example7-lamps-day` none (no pane region).
Three cases that were within the bar are now above it, so Review Focus 1 fails and the task stopped here for a decision; no
code was changed. Re-toning each `final.npz` with a layer taken out (`tone.display`, the job's own EV) splits the rise:

| case | as rendered | without R | without the view factor | without both |
| --- | --- | --- | --- | --- |
| bedroom-view2 (f 0.059) | 1.571 | 1.300 | 0.307 | 0.269 |
| example7-pendant-day (f 0.218) | 1.477 | 1.014 | 0.669 | 0.438 |
| modern-office (f 0.232) | 1.142 | 1.035 | 0.376 | 0.202 |
| example7-panorama (f 0.817) | 1.260 | 1.101 | 1.232 | 1.076 |
| example7 (f 0.537) | 0.349 | 0.236 | 0.271 | 0.194 |
| tiny-flat-35m2 (f 0.062) | 0.267 | 0.032 | 0.159 | 0.071 |

Most of it is the view factor on the painted sky, not the reflection: inside the pane region (`clean_check.pane_region`) the
window coverage w is not 1 everywhere, and where it is lower the painted sky is dimmed less (1 − w + w f), so at a small f each
such pixel is a bright dot. Share of the pane region with w below 1: `bedroom-view2` 0.6 % (w = 0 on 0.17 %), `modern-office`
3.2 % (0.5 %), `example7-pendant-day` 36.6 % (w = 0 on 32.4 %: sky seen through glass that is not a window's), `example7` 0.1 %.
The reflection R adds the rest (example7 0.194 → 0.236 without the view factor's share, tiny-flat 0.071 → 0.159).

**Window figures** (`window_figures.py --new ...\20261212-200348-window-view --old ...\20261209-180957-ground-tiles`; over the
new `window_mask`, w ≥ 0.5; old → new). The off-pack home is `modern-office-view2`, the review day case with the most
window-mask pixels in the new run (193,701; `final.npz`'s `window_mask` counted, every review day case read).

| case | view pixels | share at 250+ | contrast (luma sd) | reflection share | f |
| --- | --- | --- | --- | --- | --- |
| example7 | 103,541 | 0.0014 → 0.0004 | 41.0 → 49.3 | 0 → 0.0073 | 0.537 |
| example7-pendant-day | 112,911 | 0.0002 → 0.0 | 32.9 → 57.1 | 0 → 0.0011 | 0.218 |
| rent-A9 | 5,155 | 0.318 → 0.052 | 3.7 → 70.9 | 0 → 0 | 0.018 |
| modern-office-view2 | 193,701 | 0.0 → 0.0 | 36.1 → 39.7 | 0 → 0.0051 | 0.342 |
| modern-office | 100,224 | 0.083 → 0.004 | 39.8 → 52.0 | 0 → 0.032 | 0.232 |
| modern-flat | 24,093 | 0.148 → 0.001 | 29.8 → 63.0 | 0 → 0 | 0.061 |
| bedroom-view2 | 36,855 | 0.0012 → 0.0 | 59.8 → 87.7 | 0 → 0.0010 | 0.059 |
| tiny-flat-35m2 | 24,447 | 0.0001 → 0.0 | 39.9 → 48.7 | 0 → 0.0007 | 0.062 |

**(a) The reflection on `p7-door-shine`** (`example7-pendant-day`, box x 345 to 500, y 430 to 630; luminance means over the
pixels the sky covers fully, S `final.npz`'s `sky_radiance`, which at full cover is the denoised radiance): 78 pixels, R
168.6 (90th percentile 483.9) against S 4,591.9, **R / S 0.037**; RGB R (152.1, 179.0, 113.9), S (3,908.9, 4,663.6,
5,892.0): R is not in S's blue hue. The rest of that pane band (rows 430 to 630, columns 500 to 648, inside the window mask,
2,831 pixels): R 16.7 against S 5,952.8, **R / S 0.0028**, under the 5 % stop.

**(b) Pane noise:** the table above; above the bar now: `bedroom-view2`, `example7-pendant-day`, `modern-office` (new) and
`example7-panorama` (as before).

**(c) The horizon step on `e7-seam`** (the new `example7`, Standard, GPU, f 0.537; Task 11's method): 89 columns have the row
where `sky_mask` falls below 0.5, 49 of them at rows 212 to 216 (Task 11: 47). Step (3 rows below − 3 above, luma codes):
hedge edge median **+18.1** [−2.4, +26.1] (Task 11, Draft, after the change: +16.7 [−33.1, 28.8]); all columns median +17.6
[−82.1, 108.4] (Task 11: +16.2 [−61.5, 112.4]). Mean luma: the painted sky (fully covered pixels) **136.9**, the 3D view
(w ≥ 0.5, sky below 0.5) 168.3, the room (w < 0.5, no sky) 118.8 (Task 11: 133.4, 168.4, 117.6).

**(d) The view factor per case** (`tone_record.viewFactor`). Every one of the 30 cases has a `window_mask` (every home has
window glass); it is empty (0 view pixels) in `bedroom`, `bedroom-night`, `example7-lamps-day`, `example7-lamps-night`,
`factory-house-view2` and `factory-house-view2-night`. Day: `alps-hotel` 1.0, `bedroom-view2` 0.059, `example7` 0.537,
`example7-dof` 0.589, `example7-dusk` 0.397, `example7-low-sun` 0.352, `example7-panorama` 0.817, `example7-pendant-day` 0.218,
`example7-twilight` 0.634, `factory-house` 1.0, `modern-flat` 0.061, `modern-flat-ceiling-off` 0.054, `modern-office` 0.232,
`modern-office-view2` 0.342, `rent-A9` 0.018, `tiny-flat-35m2` 0.062; `bedroom`, `example7-lamps-day`, `factory-house-view2` 1.0
(no view). **Night jobs get a factor too** (the tone stage does not ask for the sun): `bedroom-view2-night` 0.051 and
`factory-house-night` 0.513; the other night cases 1.0. `sky_reflection` is written by the day cases with sky layers only
(`alps-hotel`, `factory-house`, `modern-flat`, `modern-flat-ceiling-off` and `rent-A9` have none).

**The reference luminance:** the median `metered_luminance` of the golden day cases (`example7` 213.54, `modern-flat` 13.94,
`tiny-flat-35m2` 34.56, `alps-hotel` 1,859.54) is **124.05** against 124.09 (−0.0005 EV; ground-tiles run 124.07).

**Fix after the first run** (Task 13-fix, commit ed1b0c0; renderer still 0.11.0, reinstalled, `hello` 0.11.0). Two defects
of the run above. (1) Pane noise: the painted sky was dimmed by 1 − w + w f, and w is below 1 on parts of the pane (holes in
the window layer, sky seen through other glass such as the pendant's stop glass), so those pixels stayed bright. Now the
painted sky is dimmed by f evenly wherever glass is in front of it (`tone.glass_in_front`: the sky covers the pixel and
`sky_transmission` is below 1 − 10⁻³, or `sky_glow` is above 0, or w is above 0), whatever w is; painted sky with no glass in
front (an open doorway) keeps the room's exposure; the 3D view keeps the w blend. Every layer it reads is in the preview, the
final and `final.npz`: no new layer. An open window's T is 1 to float32 rounding (0.9999992 on `factory-house-view2`); the
pack's glass passes at most 0.93. (2) Night: a job whose sun is off records no `window_mask` (`engine.window_mask_of`), so
its previews, final and re-tones tone as before (`viewFactor` None, as for a home without window glass); the first run had f
0.051 on `bedroom-view2-night` and 0.513 on `factory-house-night`. Re-toned first (no render), the three cases' pane noise
came within the bar: `bedroom-view2` 0.514, `example7-pendant-day` 0.818, `modern-office` 0.496.

**The run again** `compare\20261212-203403-window-view-2` (the same 30 exports, Standard, no seed; 8.9 GB, 2.6 GB slimmed).
`compare.py --summary`: 46 marks fail against the ground-tiles run's 47; none that passed there fails;
`skyBehindGlow:example7-pendant-day` passes, as in the first run; the failed list is the first run's exactly. `paneNoise`
(GPU, ground-tiles run in brackets): `bedroom-view2` **0.508** (0.269), `example7-pendant-day` **0.811** (0.425),
`modern-office` **0.499** (0.202), `example7-panorama` 1.091 (1.077, above the bar before), `example7-dof` 0.464 (0.225),
`example7-low-sun` 0.418 (0.194), `example7-dusk` 0.356 (0.194), `example7` 0.285 (0.194), `example7-twilight` 0.277 (0.146),
`tiny-flat-35m2` 0.264 (0.071), `factory-house-view2` 0.241 (0.241), `modern-office-view2` 0.193 (0.189). Every night case has
no window mask and `viewFactor` None; the night figures are the ground-tiles run's within 2 % (`tm5:bedroom-view2-night` back
from 2.20 to within 2 % of 2.49), but `b` (night over day: the day images changed) is +6 % on `example7-night`,
`modern-flat-night` and `modern-flat-night-ceiling-off`, as in the first run. f by day: `alps-hotel`, `bedroom`,
`example7-lamps-day`, `factory-house`, `factory-house-view2` 1.0, `bedroom-view2` 0.059, `example7` 0.540, `example7-dof`
0.588, `example7-dusk` 0.398, `example7-low-sun` 0.352, `example7-panorama` 0.819, `example7-pendant-day` 0.218,
`example7-twilight` 0.632, `modern-flat` 0.061, `modern-flat-ceiling-off` 0.054, `modern-office` 0.231, `modern-office-view2`
0.342, `rent-A9` 0.018, `tiny-flat-35m2` 0.062. Window figures (`window_figures.py`, against the ground-tiles run; share at
250+, contrast, reflection share) are the first run's within rounding: `example7` 0.0005, 49.3, 0.0074; `example7-pendant-day`
0.0, 57.1, 0.0011; `rent-A9` 0.052, 70.9, 0; `modern-office-view2` 0.0, 39.9, 0.0051; `modern-office` 0.004, 52.6, 0.032.

**A finding of the second run: `noise:bedroom-view2` failed with `--previous`** (speckles 19 against 0, limit 10; grain 0). It is the tone, not
the render: re-toning this run's `final.npz` with Task 11's rule gives 0 speckles, and the first run's `final.npz` with this
rule gives 19. The dots are frame pixels at the pane's rim (s 0 and w 0, at the room's exposure) whose neighbours are rim
pixels of the painted sky (s 0.04 to 0.6, w 0 to 0.33, glass in front), which Task 11 left near the room's exposure and which
are now 4 stops darker (f 0.059): the frame's bright pixels stand alone. Re-toned with the even dimming only where s ≥ 0.5 and
Task 11's w blend on the rim below it, `bedroom-view2` has 1 speckle and the pane noise is unchanged (0.508, 0.811, 0.499);
applied by the controller's ruling of 12 Dec 2026 (commit 3e1ac83, `tone.EVEN_DIMMING_SKY_MIN` 0.5, a group-5 ledger record;
test `test_the_panes_rim_keeps_the_window_blend`).

**The third run** `compare\20261212-210121-window-view-3` (the same 30 exports; renderer 0.11.0 reinstalled, `hello` 0.11.0;
2.6 GB slimmed; the first two runs are kept, slimmed, as evidence). `compare.py --summary`: 46 marks fail against the
ground-tiles run's 47, none that passed there fails, `skyBehindGlow:example7-pendant-day` passes; with `--previous` no `noise`
or `nightW` mark fails: `noise:bedroom-view2` passes, speckles **2** (limit 10; 19 in the second run). `paneNoise` (GPU,
ground-tiles run in brackets; bar 1.0): `bedroom-view2` **0.509** (0.269), `example7-pendant-day` **0.811** (0.425),
`modern-office` **0.497** (0.202), `example7-panorama` 1.170 (1.077, above the bar before; 1.091 in the second run: render
noise), `example7-dof` 0.469 (0.225), `example7-low-sun` 0.414 (0.194), `example7-dusk` 0.361 (0.194), `example7-twilight`
0.294 (0.146), `example7` 0.289 (0.194), `tiny-flat-35m2` 0.270 (0.071), `factory-house-view2` 0.242 (0.241),
`modern-office-view2` 0.192 (0.189).

### Part L measured (plugin 0.4.3, renderer 0.11.1)

Task 17, 13 Dec 2026 (step L2′: the sun's turbidity 2.8, the cited clear sky's, was 6). Renderer 0.11.1 installed on Windows
(`sunroom_render.__version__` "0.11.1"; 0.11.1 only hides the turbidity note in GPU Photo, it stays in `renderer.log`:
`note: sky: the elevation factors are for turbidity 6; the package's is 2.8`). Plugin 0.4.3 built (`Sunroom-0.4.3.sh3p`,
commit 5575bf4), not installed; `./gradlew build` passed. The baseline is part W's third run, `20261212-210121-window-view-3`
(plugin 0.4.2, renderer 0.11.0).

**Exports** (plugin 0.4.3, Task 13's three `ComparisonWinTest` runs: the pack, `-Dsunroom.compare.review=true`,
`-Dsunroom.calibration=true`), copied out to `%LOCALAPPDATA%\Sunroom\compare\turbidity-export-20261213-013003\`: `all\` (the
same 30 case ids as `window-export-20261212-195653\all\`) and `calib\` (the same 20). Every one of the 50 packages carries
`environment.sun.turbidity` 2.8 (19 with the sun on, 31 with it off). `validate_package.py` on all 50: valid, 0 validator
errors.

**The scene check:** `scene_props.py dump` (this branch's `render-core/.venv`, run from each export root so the package names
match) of the 11 night packages (`example7-night`, `modern-flat-night`, `modern-flat-night-ceiling-off`,
`example7-lamps-night`, `alps-hotel-lamps-night`, and the review homes' `bedroom-night`, `bedroom-view2-night`,
`factory-house-night`, `factory-house-view2-night`, `modern-office-night`, `modern-office-view2-night`) and the 20
calibration packages, of Task 13's export and of this one, then `scene_props.py diff` with no `--allow`: **exit 1, 224
differences, all in two packages**, `bedroom-night` (123) and `bedroom-view2-night` (101); the other 29 packages: no
difference. No property names a turbidity in any dump (the night scenes' sun is off). The bedroom differences are the
materials' numbering, not their content: each dump has 114 materials and the two sets are equal (as a multiset, texture names
aside); every key outside `scene.materials.*`, `scene.textures.*` and `scene.objects.*.material` is equal. In the two
`scene.glb` files the materials are in another order, while the (node name, material content, index count) multiset of every
primitive is equal. **The bedroom export is not repeatable:** exporting the review homes a second time with the same plugin
0.4.3 gave other `scene.glb` hashes for `bedroom-night`, `bedroom-view2` and `bedroom-view2-night` (`bedroom` the same), while
`factory-house*` and `modern-office*` came out byte-equal. Task 13's check dumped only the five pack night packages, so it
did not meet this.

**RendererClientWinTest** again, the GPU idle (no compute process, 1 to 2 % load): 7 tests, 0 failures (two timing tests had
failed in Task 16 while a game used the GPU).

**The comparison run** `compare\20261213-014232-turbidity` (`compare.py --cases-root ...\turbidity-export-20261213-013003\all
--tag turbidity`, Standard, no seed, 30 cases, 13 min, every case compared; 8.9 GB, 2.6 GB after the glb, exr, preview and
lux copies were deleted). `compare.py --summary` (today's tunables): **48 marks fail against window-view-3's 46**. Passed
there and fail now: `cw1:rent-A9` 0.194 → 0.304 (bar 0.25), `ex1:alps-hotel` 0.719 → 0.760 (bar 0.75),
`whiteWall:factory-house` 184.0 → 178.6 (bar 180 to 225). Failed there and pass now: `tm5:tiny-flat-35m2` 1.93 → 2.57 (bar 2
to 25). With `--previous ...\20261212-210121-window-view-3` no further mark fails (no `noise` or `nightW` mark).
`skyBehindGlow:example7-pendant-day` passes (darker share 0.0012 → 0.0081, mask difference 0.0082 → 0.0117; bar 0.01 and
0.05). Other marks whose figure moved by more than 2 % (pass unchanged): `cw1` (bar 0.25) `example7-low-sun` 1.072 → 2.485,
`modern-flat` 1.620 → 0.940, `modern-flat-ceiling-off` 1.731 → 0.892, `alps-hotel` 0.390 → 0.512, `example7-dusk` 0.342 →
0.396, `example7` 0.453 → 0.487, `bedroom` 1.209 → 1.297, `bedroom-view2` 0.037 → 0.070, `factory-house-view2` 0.149 → 0.126,
`example7-pendant-day` 0.314 → 0.275, `tiny-flat-35m2` 0.904 → 0.844, `factory-house` 0.963 → 1.012, `example7-dof` 0.622 →
0.650, `modern-office` 0.834 → 0.862, `modern-office-view2` 0.552 → 0.537, `example7-panorama` 0.424 → 0.411,
`example7-lamps-day` 0.337 → 0.347; `ex1` (bar 0.75) `example7` 0.144 → 0.226, `example7-dof` 0.220 → 0.298,
`example7-lamps-day` 0.029 → 0.112, `example7-panorama` −0.012 → 0.049, `example7-pendant-day` −0.106 → −0.027,
`modern-office` 0.140 → 0.196, `modern-office-view2` 0.294 → 0.365, `factory-house-view2` 0.337 → 0.385, `example7-low-sun`
−0.276 → −0.242, `bedroom-view2` −0.318 → −0.277, `factory-house` 0.679 → 0.705; `tm5` (bar 2 to 25) `example7-dof` 0.93 →
0.50, `example7-low-sun` 1.72 → 1.29, `example7` 1.28 → 1.00, `rent-A9` 11.33 → 9.28, `example7-lamps-day` 6.08 → 5.00,
`modern-office-night` 3.51 → 4.34, `modern-flat` 3.78 → 4.22, `modern-flat-ceiling-off` 3.86 → 4.28, `factory-house` 6.85 →
7.28, `modern-office-view2` 12.93 → 13.86, `bedroom` 1.93 → 1.86, `modern-flat-night` 3.29 → 3.35, `alps-hotel` 23.31 → 22.82;
`wallB` (min −8) `example7-low-sun` −0.26 → 2.71, `example7` −3.67 → −2.81, `example7-dusk` −6.65 → −6.33; `whiteWall` (180 to
225) `modern-office` 174.6 → 179.4, `example7-pendant-day` 197.5 → 202.2, `example7-panorama` 217.3 → 221.7; `b:example7-night`
0.332 → 0.320 (fails both).

**The reference luminance:** `metered_luminance` of the golden day cases, window-view-3 → this run: `example7` 213.62 → 290.61
(+0.44 EV), `modern-flat` 13.95 → 14.66 (+0.07 EV), `tiny-flat-35m2` 34.60 → 36.16 (+0.06 EV), `alps-hotel` 1,859.54 →
2,176.17 (+0.23 EV); median 124.11 → **163.38**, **+0.40 EV against 124.09**. The day exposure moves by more than 0.1 EV:
`tone.referenceLuminance` stays 124.09 until Suhayb decides.

**Shade and sun** (the `cw6_boxes.json` boxes, mean linear `radiance` of `final.npz`, before white balance; no light groups,
the comparison run has none): `example7` shade/sun luminance 0.087 → 0.073, B/R shade 0.400 → 0.383, sun 0.315 → 0.387;
`example7-dof` 0.236 → 0.204, B/R shade 0.430 → 0.403, sun 0.335 → 0.376.

**The two blind pages** (`wb_pairs.py build --today ...\20261212-210121-window-view-3 --new ...\20261213-014232-turbidity
--cases example7-low-sun,tiny-flat-35m2,modern-office-view2 --seed 1213`): `compare\turbidity-pairs-20261213-shade\`
(“Which picture shows the shade beside the sunlit floor more naturally?”) and `compare\turbidity-pairs-20261213-daylight\`
(“Which picture's daylight looks more like a real day?”), each `look\verdicts.html`; each page shows its question three
times and names neither run. The off-pack home is `modern-office-view2`, as in Task 14: the comparison run has no light
groups, so the review day case with the most direct-sun floor is not measured. All three cases are in both runs.

**Reference re-measured** (Suhayb's decision, 13 Dec 2026; commit a890cc8): `tone.referenceLuminance` 163.38 (was 124.09),
the median above by Plan 3's method; renderer **0.11.2** installed (`hello` 0.11.2; the installed `tunables.json` reads
163.38), `gate_check.MIN_RENDERER` "0.11.2". The run again on the same export, `compare\20261213-114808-turbidity-ref`
(`--tag turbidity-ref`, Standard, no seed, 30 cases, 13 min, every case compared; 2.6 GB slimmed). Reference median on it:
290.848, 14.668, 36.154, 2176.719 → **163.50** (+0.001 EV against 163.38). `compare.py --summary` (163.38): **46 marks
fail, as in window-view-3** (summarised with 124.09, the value it was toned with; the 124.09 summary of
`20261213-014232-turbidity` is the 48 above). Against window-view-3, fail now: `cw1:rent-A9` 0.194 → 0.307 (bar 0.25),
`whiteWall:factory-house` 184.0 → 174.9 (bar 180 to 225); pass now: `tm5:tiny-flat-35m2` 1.93 → 2.50, `wallB:example7-twilight`
−8.05 → −7.96 (min −8). `ex1:alps-hotel` 0.719 → **0.687**, passes (bar 0.75; 0.760 in the 124.09 run). With `--previous
...\20261212-210121-window-view-3` no further mark fails. `render-core/tests/test_sky_reflection.py` and
`test_view_exposure.py` pin the reference of their 0.11.0 file (its tone record's 124.09) in their byte-for-byte checks.
The blind pages again, window-view-3 against this run (same cases, texts and seed 1213):
`compare\turbidity-pairs-20261213-shade-2\` and `compare\turbidity-pairs-20261213-daylight-2\`; each shows its question three
times and names neither run. The first pages (`turbidity-pairs-20261213-shade\`, `-daylight\`, toned with 124.09) are kept.

### Suhayb's picks (13 Dec 2026)

Four blind pages of whole frames (`wb_pairs.py build --text`: one pair of pictures of one home per question, 1024 × 768, neither
run named, which side is which in `look\verdicts-key.json`), answered on 13 Dec 2026 and read through the key into each
folder's `picks.json` (`wb_pairs.py answers`). A pick is `new`, `today`, `same` (“They look the same”) or `none` (“can't see,
not sure”). The runs below are in `%LOCALAPPDATA%\Sunroom\compare\`.

**Part W (Task 14).** Today = `20261209-180957-ground-tiles` (renderer 0.10.3), new = `20261212-210121-window-view-3` (renderer
0.11.0, plugin 0.4.2), seed 1212; the off-pack home is `modern-office-view2` (the review day case with the most window-mask
pixels). Pages `window-pairs-20261212-view` (“Which picture shows the view through the windows more naturally?”, three homes)
and `window-pairs-20261212-glass` (“Which picture shows the glass of the garden door more naturally?”, one).

| page | case | pick |
| --- | --- | --- |
| view | `example7` | new |
| view | `rent-A9` | **today** |
| view | `modern-office-view2` | none |
| glass | `example7-pendant-day` | new |

- **Example7's view: new.** The picture with the window view's own exposure and the dimmed painted sky is the more natural
  one on the home whose hard sky-to-garden line (`e7-seam`) started EX2 (BL-141, day half). On the pendant case the glass
  with its reflection kept over the painted sky is the more natural one (BL-113, day half: the 6 Dec re-ask's “0 REFLECTIONS”).
  Each is one home and one pair.
- **`modern-office-view2`: none.** He could not tell, or was not sure: the off-pack home neither supports part W's view nor
  counts against it.
- **`rent-A9`: today. A finding, not a re-tune** (the plan's Task 14 Step 3: a `today` pick on a case goes to the backlog;
  spec §6: N_d is not chosen by sweeping it against one verdict or one scene, it stays what its source says). The figures of the window view on this home (`window_figures.py`, over the
  window layer, ground-tiles run to the new run): view factor f **0.018**, so the view is dimmed about 5.8 stops (log₂ of
  1/0.018) against the room's exposure; share of the view's pixels at code 250 or above **0.318 → 0.052**; contrast (luma sd)
  **3.7 → 70.9**; 5,155 view pixels, no reflection (a physical-sky home has no sky layers). By the figures the part
  was built on, the new picture has the lower share of white and the more contrast, and he preferred the old one. What would
  explain it was not measured: one reading is that a single N_d is too blunt for a view far brighter than its room (f 0.018 is the
  smallest of the 19 day cases, the next smallest are `modern-flat-ceiling-off` 0.054, `bedroom-view2` 0.059, `modern-flat`
  0.061 and `tiny-flat-35m2` 0.062); that is a question for a later design, not for a fitted N_d. BL-181.

**Part L (Task 17).** Today = `20261212-210121-window-view-3` (sun turbidity 6, `tone.referenceLuminance` 124.09, renderer
0.11.0, plugin 0.4.2), new = `20261213-114808-turbidity-ref` (sun turbidity 2.8, reference 163.38, plugin 0.4.3, renderer
0.11.2), seed 1213; the off-pack home is `modern-office-view2`. Pages `turbidity-pairs-20261213-shade-2` (“Which picture shows
the shade beside the sunlit floor more naturally?”) and `turbidity-pairs-20261213-daylight-2` (“Which picture's daylight looks
more like a real day?”), each of three homes. The first two pages (`-shade`, `-daylight`, new = `20261213-014232-turbidity`,
toned with 124.09) were replaced by these after the reference was re-measured, and hold no picks.

| case | shade | daylight |
| --- | --- | --- |
| `example7-low-sun` | new | new |
| `tiny-flat-35m2` | same | same |
| `modern-office-view2` | same | same |

- **No `today` on any of the six.** `example7-low-sun` is the one home where he sees a difference, and it is the new
  picture on both questions; on `tiny-flat-35m2` and `modern-office-view2` he sees none. So L2′ stays: the cited turbidity
  (plugin 0.4.3) and the re-measured reference (renderer 0.11.2), as decided on 12 and 13 Dec.
- **What the pages cannot say.** New differs from today in both changes at once (the sun at 2.8, which lights the sunlit
  floor more strongly, and the exposure +0.40 EV over the golden day cases' median reading), so a pick is not about the
  turbidity alone. And CW6, LT3 and IQ6 themselves are the gate's eye rules, asked again at the gate (spec §5), not decided by
  these pairs.

**Findings, to the backlog** (BL-181 to BL-184; the picks and the notes of BL-140, BL-141, BL-113 and BL-165 are updated):
`rent-A9`'s window view, above (BL-181); the bedroom home's export is not repeatable (BL-182, “The scene check” of part L: the
same plugin 0.4.3 exports `bedroom-night`, `bedroom-view2` and `bedroom-view2-night` into other `scene.glb` files, the
materials in another order; `bedroom`, `factory-house*` and `modern-office*` came out equal, and the other 29 night and
calibration packages show no difference); `cw1:rent-A9` 0.194 → 0.307 (bar 0.25) and `whiteWall:factory-house` 184.0 → 174.9
(bar 180 to 225) fail since the cited turbidity and the re-measured reference, against `window-view-3` (BL-183;
`tm5:tiny-flat-35m2` 1.93 → 2.50 and `wallB:example7-twilight` −8.05 → −7.96 pass now, and `ex1:alps-hotel` stays within its bar at
0.687); and a finished job of a renderer before 0.11.2 re-tones about 0.073 EV darker in exposure (0.027 EV displayed), because
a re-tone reads the installed reference, not the file's (BL-184; `docs/decisions.md`, 13 Dec 2026).

**What stays.** P2-9 has no plan checkpoint here (spec §5): it is not done until its small items (LT1, IQ4, IQ8, BL-095) are.
Part L is built and asked: plugin 0.4.3 and renderer 0.11.2 stand.

### Small items (LT1, IQ4, IQ8, TH-50)

The last four items of P2-9 (13 Dec 2026; branch `plan9-small-items` from `55026e1`; spec
`docs/superpowers/specs/2026-12-13-phase2-plan9-small-items-design.md`). The rule was: ask again on renderer 0.11.2, and change only
what still fails. The renders ran on a free GPU (a game that held it was closed first). Commits: `9dfe0ab` (LT1's rule numbers),
`cdd5512` (the small bank), `4c27bc8` (l7n-join re-boxed), `7bac672` (IQ4 reworded), `ae76c43` and `2c9954c` (TH-50 accepted),
`6c1a1be` (two review nits).

**The page and the answers.** One verdict page of three questions, on `%LOCALAPPDATA%\Sunroom\compare\small-items-20261213\look\verdicts.html`
(renderer 0.11.2, run `20261213-114808-turbidity-ref`; the bank is `plugin/tools/eye_questions_small.json`, which carries the flag
`"subset": true`, so the coverage rules of the whole bank do not apply to it). Suhayb answered it on 13 Dec; the answers file is
`answers-small-items-20261213.json`.

| question | rule | Suhayb's answer | result |
| --- | --- | --- | --- |
| `dof-contact`, the floor shadows by the table leg and chair | LT1 | right | LT1 passes |
| `tf-stripes`, Tiny Flat's striped cushions | IQ8 | right | IQ8 passes |
| `l7n-join`, wall meets ceiling at night (first box) | IQ4 | off: “no clean dark crease on the left wall metting the cieling” | see below |
| `l7n-join` on the true corner (page `small-items-20261213-join`) | IQ4 | off: “do dark crease” (read as no dark crease) | see below |

LT1 is also served by `mf-soft` in the main bank, so an import from the small bank sets LT1 from `dof-contact` alone. IQ8's fail of 6
Dec (“some of the lines are wavey”) was on renderer 0.8.x; nothing was changed for it.

**IQ4, the first box was not a join (Task 4a).** The line Suhayb judged runs from about (17, 87) to (405, 263) in
`example7-lamps-night`. It is the free edge of the 2.5 m upper floor, in front of the double-height room's far wall, not a wall and
ceiling meeting. Rays cast through the package's camera, at the last ceiling sample and the first wall sample on each side of the edge:

| column | wall behind the edge, further than the ceiling's last sample |
| --- | --- |
| 20 | 4.72 m |
| 100 | 3.81 m |
| 200 | 2.36 m |
| 300 | 1.30 m |
| 400 | 0.08 m (the one place they meet) |

So no corner can darken there, and the edge has no leak: the brightest band beside it is 1.16 times the surface 5 px away (the bar is
1.5; IQ4's leak check). SunFlow and YafaRay show the same plain step. The box moved to a true corner (`4c27bc8`): the right wall
`wall5` meets the 2.5 m ceiling, the last ceiling point and the first wall point within 1.5 mm at five rows, box `[890, 10, 1020, 230]`.
Suhayb judged that too: no dark crease.

**IQ4, what physics gives (Task 4b, seed 7, no product change).** Does the renderer lose a corner's dip? The wall's luminance 2, 5 and
10 px from the true join over its value 20 px away (median over rows 10 to 180; a dip would be a ratio below 0.95):

| arm | 2 px | 5 px | 10 px |
| --- | --- | --- | --- |
| High | 1.77 | 1.56 | 1.32 |
| High, bounce depth 32 | 1.76 | 1.56 | 1.31 |
| High, `--no-denoise` (raw film) | 1.88 | 1.45 | 1.32 |
| Standard | 1.50 | 1.38 | 1.21 |

No arm has a dip; the ceiling side reads 1.04 to 1.09. The denoiser removes nothing (the raw film is the same), and depth 32 equals High's own
depth 16 within 0.02. The one trough on the join's rows (0.5 to 0.67, row 230) is the stair's edge and the end of the sconce's
uplight, in every arm, the raw film included. What should a corner show? A closed 4 × 4 × 2.6 m box (reflectance 0.85, one point lamp at
(1.0, 1.4, 1.5)), the wall patch 1, 3 and 10 cm below the wall-ceiling join over the patch 30 cm below it, by an independent numpy path
tracer (`render-core/tools/bounce_estimate.py`) and by LuxCore (Standard, four seeds, standard error 0.0014 at most):

| | 1 cm | 3 cm | 10 cm |
| --- | --- | --- | --- |
| estimator, no depth cap | 0.904 | 0.917 | 0.945 |
| estimator, depth 12 | 0.892 | 0.906 | 0.938 |
| LuxCore, Standard (depth 12) | 0.892 | 0.905 | 0.936 |

The ceiling reads the same within 0.002. The direct light alone gives 0.695, 0.713 and 0.780 and the bounced light alone 0.974, 0.985 and
1.000, so the corner's own darkening is 2.6 to 3.7 % of the bounced light over the last 10 cm, and the rest is the lamp's own falloff.
Caveats: the 1 cm patch reads 3 to 20 mm from the join, and the box is at Standard's depth 12. An inside corner in real light shows a
soft gradient over tens of centimetres, not a dark crease, and the renderer reproduces it.

**IQ4, the decision.** Suhayb chose “Reword the rule” (13 Dec). `docs/look-rules.md`: “You should see” is now a clean, unbroken join
where wall meets ceiling or floor, at most with a soft shading into the corner over tens of centimetres, and a coloured line is added
to what must not show; the leak sentence and its 1.5 times check stay; Why and Numbers carry the figures above. `l7n-join` (both banks)
asks “is the join clean, with no thin bright or coloured line along it?” (`7bac672`). Suhayb's two answers were to the old wording, so
the new wording is asked at the gate. The bluish wall in the same picture is BL-103's, not this item's.

**TH-50, the bare lamp over seeds.** Twenty renders of `calib-lamp-bare` on renderer 0.11.2 (the calibration packages of
`turbidity-export-20261213-013003`), the ceiling patch's glow-on over glow-off ratio, in `%LOCALAPPDATA%\Sunroom\compare\*-calibration-th50-*`
(each run slimmed to its `npz` files and `calibration.json`, 93 MB, 1.9 GB in all). Three sets: Standard with the shipped
`lamps.bulbFraction` (1e9, the light's own radius, BL-147), Standard with `lamps.bulbFraction` 0.5 (the value before 0.9.0, a smaller
bulb), and High. The bar is `checks.lampLightChangeMax` 0.05.

| seed | Standard ceiling | Standard wall | bulbFraction 0.5 ceiling | bulbFraction 0.5 wall | High ceiling | High wall |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 1.0556 | 0.9974 | 1.0281 | 0.9974 | 1.0197 | 1.0007 |
| 2 | 1.0519 | 1.0030 | 1.0338 | 1.0002 | 1.0273 | 0.9984 |
| 3 | 1.0091 | 1.0019 | 1.0310 | 1.0016 | 0.9763 | 0.9991 |
| 4 | 1.0584 | 0.9971 | 1.0555 | 0.9979 | 1.0531 | 1.0000 |
| 5 | 1.0001 | 1.0001 | 0.9975 | 1.0000 | | |
| 6 | 1.0515 | 1.0022 | 1.0725 | 1.0023 | | |
| 7 | 1.0201 | 0.9970 | 1.0540 | 0.9971 | | |
| 8 | 1.0692 | 0.9952 | 1.0558 | 0.9967 | | |
| mean | 1.0395 | 0.9993 | 1.0410 | 0.9992 | 1.0191 | 0.9996 |
| sd | 0.0258 | 0.0029 | 0.0233 | 0.0022 | 0.0319 | |
| median | 1.0517 | | 1.0439 | | 1.0235 | |
| worst | 1.0692 | | 1.0725 | | 1.0531 | |

- **The excess is real and small.** All 20 ceiling readings have mean 1.036 (standard error 0.006): the glow adds about 3.7 % to the
  ceiling, inside the bar of 5 %. The wall reads 0.999 on every set. A single render's spread is about 0.03, so one render can fall
  either side of the bar: 5 of the 8 Standard seeds read over 1.05, the median of the 8 (1.0517) sits on it.
- **Not the bulb's size.** The smaller bulb gives an excess of 0.0410 against 0.0395, a difference of −0.0015 ± 0.0123: the bulb sphere
  is not the cause: BL-147's larger sphere is not what raises the ratio on 0.11.2 (7 Dec's single
  reading of 1.1519, on 0.9.0, is not explained by it either way).
- **More samples do not narrow the spread.** High's four seeds (twice Standard's samples) have sd 0.0319 against Standard's 0.0258.
- **Earlier readings, for context.** Plan 6's five seeds: mean 1.0482, sd 0.0130 (renderer 0.6.0 and 0.7.0); Plan 7's five seeds
  (128 samples): mean 1.0638, sd 0.0308; renderer 0.9.0's one reading, 1.1519 (7 Dec). They are higher than any of today's 20 (worst
  1.0725); the difference is not explained.

Suhayb's decision: “Accept with today's figures”, no gate time added (the gate keeps one render per run). `config/gate-accepted.json`
gets the entry `lamp:calib-lamp-bare:ceiling`, figure 1.0692 (the worst reading), and a tolerance kind `lamp` of 0.031 (this section's
rerun evidence: one render lies about 0.03 from the mean), so a gate reading up to about 1.10 is accepted, and never one on the dimmer
side of the bar (`gate_page.mark_status`). To make that possible the gate page now reads the calibration run's `calibration.json`
`lampRows` (`gate_check.step_page` passes them) and turns each row outside the bar into a mark `lamp:<home>:<patch>` (`gate_page.lamp_marks`),
judged like any other mark; before, a lamp row had no kind in the ledger, so it always showed as a fail (`ae76c43`). The TH-50 criterion
reads as accepted when all its lamp marks are, and `fails.md` names a lamp mark's own evidence and lists a lamp part that ended in an
error (`2c9954c`). Tests: `test_TH_50_*` in `test_gate_page.py` and `test_gate_check.py`. Findings: BL-185 (why a bare lamp's glow adds
3.7 %) and BL-186 (why one render spreads by 0.03 and more samples do not narrow it).

**LT1's rule numbers (`9dfe0ab`, BL-142).** The sun is 0.53° across (NASA's Sun fact sheet), so a shadow's edge softens 9.3 mm per
metre: 4 mm under a 45 cm chair, about a pixel at 1024 × 768; a sun shadow that is crisp under furniture is correct, and LT1 now asks
for softening only over metres; `dof-contact` asks it plainly.

**`ls-sunlight`, a subject check that fails since 9 Dec.** `eye_questions.py check RUN` on the main bank fails on `ls-sunlight` box A,
subject `sun-patch`, with a share of 0.06 and 0.07 against `shareMin` 0.5 (runs `20261213-114808-turbidity-ref`, `20261213-014232`). The
last run that passes is `20261207-155642-settings-base` (renderer 0.9.0, no `glass` layer in its `measure.npz`, share 0.65 and 0.66);
the first that fails is `20261209-010800-wp-control` (the white point work of renderer 0.10.0, with the glass layer; share 0.13 and 0.14), after `acf61d9` (8 Dec, BL-157) made the
check leave pixels seen through glass out. The box is the sunlit paving seen through the garden door's glass (glass covers 64 % of the
box on 9 Dec and 74 % on the runs of 12 and 13 Dec); with glass counted the share is still 0.63 to 0.67 on
every run, so the paving did not move and the sun patch is as it was: the check and the box disagree (BL-187, fixed below).

**BL-187's fix (final review, 13 Dec).** The final review raised BL-187 to P1: it broke a check that worked, and `verdict_page.py`
exits before writing `verdicts.html` on a failed box, so the gate would fall back to rule-first eye questions. `acf61d9` left glass out so
that a box meant for the room is not passed by what lies outside (“its sunlit lawn is no sun patch”); `ls-sunlight` asks about that
outside on purpose (“the sunlit paving outside”), and the eye sees it through the glass. So the fix is a box option, not a change to the
kind: a `wall-white` or `sun-patch` box with `"throughGlass": true` counts the pixels seen through glass (`subject_check.subject_share`,
validated by `eye_questions.py`), the sun patch's threshold stays the room's (`sunPatchFactor` times the median direct light off the sky
and the glass), and every other box of both banks still leaves glass out. `ls-sunlight`'s box A and its beside box take the flag; the crop
on `example7-low-sun` (looked at on 13 Dec) is the sunlit paving and the pool's edge through the door. On `20261213-114808-turbidity-ref`
the boxes read 0.64 and 0.67, and `eye_questions.py check` exits 0 with the main bank and with `--bank plugin/tools/eye_questions_small.json`.
Tests: `test_AC_41_2_a_through_glass_box_counts_what_the_glass_shows`, `test_AC_41_2_check_bank_reads_a_boxs_through_glass_flag`
(`test_subject_check.py`) and `test_AC_41_2_through_glass_is_a_bool_on_a_kind_that_leaves_glass_out` (`test_eye_questions.py`).

**What stays.** P2-9 is done with this section: LT1 and IQ8 pass, IQ4 is reworded and asked again at the gate, TH-50 is accepted at
today's figures. BL-131 closes on Claude's look, as its own note says (the High render of 12 Dec). The gate is next.

## The Phase 2 gate (14 Dec 2026)

Gate folder `%LOCALAPPDATA%\Sunroom\compare\gate-phase2-20261214-001811\` (renderer 0.11.2, plugin 0.4.3, main `b649ab9`; previous run `20261203-160240`). Every step ran: preflight, build, windows-tests, packages, renders (`20261214-002956`), calibration-packages, checks, look-pages and page passed; calibration-renders and marks ended fail-recorded. About 39 min.

Suhayb answered `20261214-002956\look\verdicts.html` (48 answers imported). Eye fails, in his words:

| Rule | What he saw |
| --- | --- |
| CW1 | Example7 low sun: the wall in shade clearly warm or cream; Tiny Flat greenish overall |
| CW5 | the low sun's sunlit paving much more orange (expected more golden) |
| CW6, LT3 | the sky-lit floor the same colour as the sunlit one, only darker (expected a little bluer) |
| CW7 | Modern Flat's table top rendered matt black |
| MT1 | rent-A9's black frame edge dark, no sheen |
| MT4 | Modern Flat's chrome shade: very faint polish and reflections |
| MT8 | Tiny Flat's mirror: faint green tint |
| IQ6 | Modern Flat's chair legs: no shadows |

Criteria failing: AC-12-3 (through CW5, CW6), AC-14-1 (MT8), TH-50. Sixteen marks are outside their bars (BL-191). The kill criterion (at most 3 eye fails) is over at 9.

TH-50: the gate read calib-lamp-bare's ceiling at 1.162 (accepted up to 1.10 since 13 Dec). The package is the same as 13 Dec's (same glb; only `exportedAt` differs) and only `renderengine.seed` differs. Reruns: no seed 1.152, 1.163, 1.186 (alike, so LuxCore's default seed is probably fixed); seeds 123456789, 2718281828, 3141592653: 0.970, 0.875, 1.029. With seeds 1 to 8 it read 1.00 to 1.07. So one render scatters about ±10 %, and the 13 Dec acceptance rested on an underestimated spread (BL-190, BL-186).

Suhayb: **no-go**. Phase 2's budget gains exactly one plan, P2-10 Gate fixes 2, for these fails only (`docs/roadmap.html`, `docs/decisions.md` 14 Dec).

## Plan 10: gate fixes 2 (14 Dec 2026)

Branch `plan10-gate-fixes-2`; plan `docs/superpowers/plans/2026-12-14-phase2-plan10-gate-fixes-2.md`, spec `docs/superpowers/specs/2026-12-14-phase2-plan10-gate-fixes-2-design.md`. P2-10 is the one fix plan that Suhayb's no-go of 14 Dec added to Phase 2's budget (“The Phase 2 gate (14 Dec 2026)”, above). Its job was the gate's concrete faults, each from a named cause, under a stop rule: a cause that is large (a sky model, a contract change, the light calibration) stops and goes to Suhayb before any fix. Renderer 0.11.2 → **0.12.0**; the plugin stays 0.4.3 and `GpuPhotoController.MIN_RENDERER` stays “0.11.2” (no protocol or package change); the gate check's minimum is 0.12.0 (`6c3b3b3`). The packages of the four homes and the calibration homes were exported once (`%LOCALAPPDATA%\Sunroom\compare\p10-packages-20261214\`, `all\` and `calib\`); four diagnoses ran from them in parallel, their GPU jobs one at a time.

### The diagnoses

| Fault | Cause found | Verdict |
| --- | --- | --- |
| CW7: Modern Flat's table top matt black (`mf-colours`) | The home's own colour under the decided linear-colour rule. Catalogue “Black Dining table”, MTL `Top` Kd 0.1333 (sRGB 34); the home sets shininess 0 (matte, `Home.xml:66`); the exporter writes linear 0.016 and the renderer's matte `kd` is 0.016. SunFlow uses the raw Kd (`PhotoRenderer.java:1342`, `1369-1386`), 8.3 times brighter; YafaRay shows the same grey; SH3D's own 3D view is near black too. | Accepted as known (Suhayb, 14 Dec) |
| IQ6: Modern Flat's chair legs cast no shadows (`mf-legs`) | None removes them. The legs are closed tubes about 2 cm across, their feet at z = 0.000 on a floor at z = 0.000 (glb nodes 42 to 45, floor node 24), so the shadows start at the feet, with no gap; they are faint because the floor there is lit 82.4 % by the sky (the north glazing), 5.6 % by the sun (15.5° up, azimuth 164°, the glazing faces away), 9.9 % by the ceiling light and 2.1 % by lamps. SunFlow's and YafaRay's seat blobs come from the ceiling light (their under-seat reading is 0.09 to 0.14 of the open floor's). | Accepted as known (Suhayb, 14 Dec) |
| CW1, Tiny Flat greenish (`tf-cast`) | No renderer fault: the light really is green. The room is lit by indirect light, the sky picture and the sun bounced off the home's own textured lawn (ground node 2, material 0); the white point is W 7090 K, Duv +0.0132 (seeds 1 and 7 the same); D 0.85 leaves 15 % of a tint by design (CW1); and the walls are cream paint (1, 1, 0.855), capped by `materials.albedoCap` to (0.85, 0.85, 0.727), Lab a* −2.9, b* +8.1, shown at true colour (L 96 against SunFlow's 68). | Accepted as known (Suhayb, 14 Dec) |
| MT8: a green tint in Tiny Flat's mirror (`tf-mirror`) | A renderer fault from Plan 9 part W. The window layer is the film's first-hit `MATERIAL_ID` (`engine.py` `window_mask_of`, `tone.py:341-347`), so window glass seen in a mirror has mask 0 and the garden in the mirror was toned at the room's exposure, about 4.3 stops too bright (1/f, f = 0.049). | Fixed (below) |
| MT1: rent-A9's black frame, no sheen at its edge (`a9-frame-edge`) | The renderer honoured glTF's `doubleSided` for unlit materials only (`scene_loader.py:242` into `_add_reversed_copy`, :502). The exporter keeps one winding and marks `doubleSided` (contract G6, `docs/scene-contract.md:94`; `SceneExporter.java:367`), and LuxCore's glossy2 puts its coat on the front face only: from behind it is the diffuse base alone, and the frame's base is 0 (the home overrides `SquirrelFrame Wood` to FF000000, so SH3D gives diffuse 0 and specular Ns/128 = 0.75, `Object3DBranch.java:202-216`; the export is glossy2 `m417`, `kd` 0, `ks` 0.362, `urough` 0.054). The right bar's inner side read black. | Fixed (below); still fails by eye |
| TH-50: one render of the bare lamp's ceiling scatters about ±10 % | The glow does not change the room's light: `DIRECT_DIFFUSE` on against off agrees to 1e-4. All the scatter is in `INDIRECT_DIFFUSE`: rare bright camera paths on the ceiling through the bulb's stop-glass (a specular vertex, no multiple importance sampling) reach the lamp's sphere light, which shadow rays already count (`transparency.shadow` 1), so the light is counted twice and shows as fireflies (`materials.py:330-361`, `scene_loader.py:441-483`; inferred from magnitudes and one-change renders). The lamp model's own glass does it too with the glow off, less. TH-50 read the denoised mean of a 24 × 24 patch (`compare.py` `lamp_rows`), and OIDN removes only part of them. | Measurement fixed (below); the double count is BL-192 |

Evidence by fault:

- **Table top.** Box rows 448 to 468, columns 400 to 540 of the gate render (codes R/G/B): gate 11/21/28; `kd` at the raw 0.1333, 95/106/114; a dielectric coat at roughness 1, 15/26/33; SunFlow 140/139/138. The navy is the bluish sky's indirect light. The fix would reverse the linear-colour decision (`CLAUDE.md` rule 5; `docs/decisions.md` 16 and 22 Nov, “Linear (page 1 wins)”) and change every image: large, so by the stop rule it went to Suhayb.
- **Leg shadows.** Strip-chairs render, 1024 samples, seed 7, with the chairs over without them: under chair 42 total 0.88 (ceiling light 0.29), under chair 43 total 0.59 (ceiling 0.23), the open floor 0.90; the ring at the feet reads 0.77 to 0.91 (median); the planks' own albedo varies by a ratio of 0.75 between its 5th and 95th percentile. The denoised image equals the raw one, and Standard's 64 samples read the same. The levers are the sky balance (BL-165) or the ceiling light's power (`kCeiling` 9.8424, the `sunflow-parity-v1` calibration): both large. This is Plan 9's finding again (BL-115 Task 5a: the sky is 79 to 85 % of the floor's light, IQ6 left a fail, likely BL-165).
- **Tiny Flat's cast.** One change, the ground set to grey: W 7246 K, Duv +0.0049, the frame's a* −1.9 → +0.7 and b* 16.0 → 15.3. Re-toned with the white-balance degree D: 0 gives a* −8.6, 0.85 gives −1.9, 1 gives −0.8. SunFlow's frame reads a* 0.1, b* 8.7. The lawn contributes about a* −2.6, which the white balance mostly removes; the b* is the paint. The only levers are D (decided 22 Nov) or the white-balance design: large.
- **Mirror.** The mirror patch (432 px) shipped 234/251/173 (Lab 96, −18, 35); with the window mask set on it the re-tone gives 96/110/18, and the garden seen through the window directly reads 108/126/33. SunFlow's reflected window is L 45.
- **Frame edge.** Box A, luma Y (the wall about 230), mean and median: the shipped frame 100/41; as a perfect mirror 279/85; with a reversed copy of `m417` (0.1 mm behind, normals negated) 245/156; the whole image's mean 381.2 → 381.7. Not large: one rule in the loader. Primitives that are double-sided, coated and dark untextured, per home (double-sided / coated / dark): Example7 22/21/3, Modern Flat 30/23/6, rent-A9 100/29/5, Tiny Flat 21/17/2.
- **TH-50.** 23 glow on and off pairs of `calib-lamp-bare` (about 7.5 s each): denoised patch mean 1.034, sd 0.082; a 96 px patch 1.024, sd 0.066; the raw film 1.46, sd 0.79; the raw film without its brightest 1 % 1.012, sd 0.011; the patch median of the raw film 1.00002, sd 0.00024 (12 pairs); `DIRECT_DIFFUSE` mean 0.99997, sd 0.00008; a wall patch denoised 0.9998, sd 0.0038. One-change renders, seed 1: glow on 0.0378, off 0.0293, `--dark-glow` 0.0371 (the glass alone reproduces it), `lamps.bulbFraction` 0 (a 1.2 mm bulb) 0.0340. Without a seed LuxCore uses one fixed seed (the glow-off raw patch is identical, 0.040245, on two runs), but a rerun differs by its sample count (Standard halts at 64 samples and ends at 66 to 89 by GPU timing), so a seed does not repeat a render exactly either. To bring the denoised mean's scatter under 0.01 (a fifth of the bar) a mean of seeds would need about 67 pairs or 64 times the samples, and a larger patch does not help. So the measurement was changed, not the render.

### The fixes

- **TH-50 measured by the patch median of the light layers** (`8986624`, BL-190, BL-186): `compare.py` `lamp_rows` takes each patch's light as the median over the patch of the luminance of `measure.npz`'s `direct` + `indirect` layers (`layer_medians`), glow on over glow off; each row gains `measuredBy` (`layers-median`, or `denoised-mean` with a note for a run with no layers) and `denoisedRatio` (reported, never judged); `calibration.md` shows both. The 13 Dec ledger entry `lamp:calib-lamp-bare:ceiling` (1.0692, the worst of 20 denoised means) and the tolerance kind `lamp` (0.031) are removed from `config/gate-accepted.json`: they rested on the denoised scatter. The lamp-mark mechanism stays; a lamp ledger entry is refused until it has a tolerance of its own with a source. No renderer change. On the 13 Dec calibration lamp homes (copied to `compare\p10-calib-from-20261214\`): bare ceiling 1.00007 (denoised 1.1615), bare wall 0.9977, glass floor 0.9953, glass wall 0.9855 (denoised 0.9948), glass-opaque ceiling 1.0002 and wall 0.9989, shade ceiling 0.9999 and wall 1.0011.
- **A double-sided coated material is coated on both faces** (`07d6133`, `efbe95e`; renderer 0.12.0 in `6c3b3b3`; MT1): `scene_loader._add_geometry` calls `_add_reversed_copy` for every `doubleSided` primitive whose LuxCore type is in `materials.ONE_SIDED_COAT_TYPES` (glossy2, the specular layer and the dielectric coat of a roughness below 1), as for unlit; the copy sits `sceneLoader.reversedCopyOffset_m` (1e-4) behind the face, glTF 2.0's `doubleSided` and contract G6 and “Both faces” are the sources. Not copied: matte (0.402 from the front, 0.405 from the back at base 0.5 under one sky) and mirror (0.5 and 0.5), which LuxCore shades alike on both faces; glass and architectural glass, whose two sides are the faces of one body; emitters (watts would double); and, after the review's fix round (`efbe95e`), a coated material with transparency: LuxCore applies transparency at each surface a ray meets, so the copy squared the alpha (at alpha 0.5 the panel read 0.4465 where the front alone reads 0.659). A glossy2 panel of base 0 and roughness 0.3 read 0.45 from the front and 0 from the back before; front and back agree within 5 % now. Tests (CPU, `render-core/tests/test_scene_loader.py`, which failed before the change): a double-sided glossy2 panel's front equals its back; a single-sided one stays black from behind; the copy adds one object and no counted triangles and is not unlit; matte, mirror and glass get no copy; an alpha-blended coated panel gets none and keeps its front.
- **The window seen in a mirror gets the window's exposure** (`731957d`, `7c0ad6a`; MT8): `render-core/sunroom_render/mirror_view.py` `window_layer`, one extra pass before the job's render, only for a day job whose scene has a mirror and window glass. It swaps the scene's materials object by object (`Scene.UpdateObjectMaterial`: every mirror a perfect mirror with id `MIRROR_VIEW_ID` 4246, window glass matte white, everything else matte black), renders one sample a pixel on the CPU (TILEPATHCPU, one pass, no filter), and reads LuxCore's `ALBEDO`, which follows a mirror (`path.albedospecular.type` REFLECT_TRANSMIT; `BSDF::IsAlbedoEndPoint`): the layer is 1 where the first hit is a mirror and the albedo is above 0. Every other first-hit output (`MATERIAL_ID`, `OBJECT_ID`, their masks, `BY_*`) was checked in the `.so` and stops at the mirror. `read_light_layers` merges the layer with the `MATERIAL_ID` window layer by `np.maximum` before `window_coverage`, for previews and the final image; the originals are restored and the three pass materials removed afterwards, so the cached scene is the loader's. A failed pass renders the job without the layer and says so in `renderer.log`; a failed restore ends the job in an error and clears the scene cache; Stop is asked every 10 ms during the pass (`7c0ad6a`). Considered and rejected (the diagnosis's list): an emissive glass in a light group, a numpy reflection of the window, a GPU pass (it compiles kernels of its own), a second scene. Tiny Flat (WSL GPU, Standard, seed 7): the mirror's garden 234/252/183 → 113/128/44, against 108/126/33 seen directly; the pass 0.29 s against a 14.3 s render; 66 px of the window layer differ outside the mirror box (pane edges). Ledger records: `MIRROR_VIEW_ID` (group 5), `SAMPLES_A_PIXEL` 1 (group 3), `_POLL_S`. Tests `render-core/tests/test_mirror_view.py` (the pane in a mirror gets the mask, nothing more than 5 px outside, a direct pane unchanged, the re-tone is byte-identical, the scene's properties equal after the pass, also after a failed pass, the scene cache still reuses and the mirror still shows, the gating on day, mirror and glass, a Stop during the pass).
- **The eye bank** (`4230727`): `plugin/tools/eye_questions_p10.json`, a subset bank (`"subset": true`) with the two questions P2-10 fixed (`tf-mirror`, `a9-frame-edge`), copied unchanged from the main bank, built on `20261214-142447-p10` (the other three in-scope fails were accepted as known and are not asked again).

The whole of `render-core/tests` and `plugin/tools` after `731957d`: 1989 passed, 1 skipped, 1 known flake (`CLAUDE.md`'s list); the fix rounds' files were rerun green (`test_mirror_view.py` and `test_engine.py` 246 passed after `7c0ad6a`, `test_scene_loader.py` 153 passed after `efbe95e`).

### The pack again

Renderer 0.12.0 installed; the full pack rendered as run `20261214-142447-p10` and the calibration homes as `20261214-143439-calibration-p10` (all exit 0; both slimmed to `final.npz`, `measure.npz`, `final.png` and `renderer.log`). Movement against the gate run `20261214-002956` (renderer 0.11.2), the share of pixels whose ΔE00 differs by more than 3 and the share of them in clusters (`delta_e.py`, as the settings review measures it; both runs seedless, with slightly different sample counts, so these are raw shares and no noise floor was measured; the smallest are read as noise):

| Case | Moved | Clustered | Explained by |
| --- | --- | --- | --- |
| alps-hotel | 0.11 % | 0.00 % | noise |
| alps-hotel-lamps-night | 0.30 % | 0.15 % | noise |
| the Example7 family (the cases not listed separately) | 0.39 to 0.78 % | 0.29 to 0.53 % | the double-sided coat: the plant, frame edges, the mantel |
| example7-low-sun | 1.22 % | 0.36 % | the same, and the tree's noise |
| example7-panorama, example7-pendant-day | 0.24 %, 0.15 % | | noise |
| modern-flat, modern-flat-ceiling-off | 1.75 %, 1.92 % | 1.05 %, 1.11 % | the Yucca's leaves, lit on both faces now (2.3 m² of double-sided coated surface) |
| modern-flat-night, modern-flat-night-ceiling-off | 0.73 %, 0.63 % | 0.35 %, 0.21 % | the Yucca |
| rent-A9 | 1.28 % | 0.88 % | in part the frames' edges (MT1); the LÄCKÖ chair is not explained (finding, below) |
| tiny-flat-35m2 | 0.34 % | 0.16 % | the mirror |

The moved objects match the loader rule's list: the plants, the frames, the Yucca, the ikea and pax pieces and a door. No home moved where no fix acts, except rent-A9's chair:

- **Finding, rent-A9's LÄCKÖ chair.** It went from dull dark green to pale green (albedo 0.28 → 0.45, light 0.38 → 1.09). It has 1122 primitives in exactly coincident pairs, the green material (337) facing one way and a near-black one (97) the other way, so which one the ray meets is z-fighting, and it flips when the acceleration structure changes (presumably the new double-sided copies here). It is the only home of the pack with such pairs. Ideas: honour `doubleSided` false (cull the back face) or drop such pairs; BL-193.
- **Mirror pass seconds** (`mirror view:` lines of each `renderer.log`): 0.38 to 0.91 s on the day jobs whose scene has a mirror and window glass (rent-A9 0.91 s); a night job has no pass; only Tiny Flat shows mirror pixels (471). `render_s` is unchanged within noise (example7-pendant-day 24.3 s once, and 13.2 and 11.2 s on its re-renders).
- **A pre-existing 1-px bright rim** at the window view's edge, on direct windows too since Plan 9 part W, shows in the mirror now as well (BL-194).

### TH-50, the calibration run

All eight lamp rows of `20261214-143439-calibration-p10` are measured by `layers-median` and read 0.986 to 1.0003, inside the bar of 5 % (`checks.lampLightChangeMax`). The bare lamp's ceiling reads 1.0000, where the denoised mean reads 1.145 (the gate's was 1.162). So TH-50's figure no longer depends on LuxCore's seed or on how much OIDN leaves of the stop-glass's paths, and the light itself is what the figure says: the glow does not change the room's light. The fireflies above lamps are still in the image, mostly removed by OIDN, and the denoised patch keeps a bias of about +3 % (the stop-glass's double count, BL-192; this answers BL-185).

### The marks

`compare.py --summary` of the new run against the gate run: 31 marks sit outside their bars (the same set as at the gate); the ledger accepts 16; 15 fail. None is caused by a P2-10 change. The lamp mark (`lamp:calib-lamp-bare:ceiling`) no longer fails: its row is measured by `layers-median`. Of BL-191's 16, `whiteWall:example7-low-sun` read 165.49 at the gate and 166.84 now, within the ledger's accepted figure (noise), so the 15 below are the other 15.

| Mark (bar) | Gate | Now | Cause |
| --- | --- | --- | --- |
| `b:example7-night` ([0.35, 0.7]) | 0.310 | 0.309 | exposure: reference 163.38 (BL-191, BL-183); the ledger's 0.316 is just past its tolerance |
| `b:modern-flat-night` | 0.736 | 0.736 | exposure: reference 163.38 |
| `tm5:example7` ([2, 25]) | 1.0 | 1.0 | exposure: reference 163.38 |
| `tm5:example7-dof` | 0.285 | 0.285 | exposure: reference 163.38 |
| `tm5:example7-low-sun` | 1.144 | 1.144 | exposure: reference 163.38 |
| `whiteWall:example7-dusk` ([180, 225]) | 175.8 | 175.9 | exposure: reference 163.38 |
| `whiteWall:example7-twilight` | 144.4 | 144.5 | exposure: reference 163.38 |
| `whiteWall:modern-flat` | 173.0 | 172.6 | exposure: reference 163.38 |
| `whiteWall:modern-flat-ceiling-off` | 168.4 | 168.1 | exposure: reference 163.38 |
| `ex1:example7-twilight` (0.75) | −1.144 | −1.144 | exposure: reference 163.38 |
| `cw1:example7` (0.25) | 0.487 | 0.484 | CW1, out of scope (BL-103) |
| `cw1:example7-dof` | 0.648 | 0.646 | CW1, out of scope |
| `cw1:example7-low-sun` | 2.448 | 2.414 | CW1 at low sun, out of scope |
| `cw1:example7-twilight` | 1.374 | 1.344 | CW1, out of scope |
| `cw1:rent-A9` | 0.297 | 0.307 | CW1, out of scope (BL-183) |

Five are CW1's and ten are the exposure marks the re-measured reference (163.38, 13 Dec) moved; both groups are tied to causes the plan did not touch, so Suhayb accepts or rejects them at the gate with the reason (BL-183, BL-191).

### Suhayb's answers

- **14 Dec, after the diagnoses** (stop rule): the table top, Tiny Flat's cast and the faint chair-leg shadows are **accepted as known**, no change; each cause and its evidence are above, and they were left off the re-ask page. “Yes, both” to the mirror fix (MT8) and the TH-50 measurement fix.
- **14 Dec, 17:13, the re-ask page** (`20261214-142447-p10\look\verdicts.html`, renderer 0.12.0, bank `plugin/tools/eye_questions_p10.json`), imported into the gate folder's `verdicts.json` (`gate-phase2-20261214-001811`, two answers written):
  - `tf-mirror` (MT8): **right**, so MT8 passes.
  - `a9-frame-edge` (MT1): “dark, like the rest of the frame” where “a little sheen” was expected, so MT1 **fails again**. Claude looked at the crop: the frame's side edge in box A is a thin strip now a little lighter (pale grey) than in the gate run, and it still reads as part of the dark outline. The double-sided coat fix changed it, but not enough for the eye. MT1 is reopened (BL-108, whose note carries it). Crops of both renders: `a9edge-new.png` and `a9edge-old.png` (the plan's working folder, not committed); the question's boxes are in the run's `look\boxes\`.

### Records and runs

Pack run `20261214-142447-p10`, calibration run `20261214-143439-calibration-p10` (both under `%LOCALAPPDATA%\Sunroom\compare\`, slimmed); the diagnoses' scratch folders were deleted after their reports. `docs/decisions.md` 14 Dec holds the five decisions (the TH-50 measurement, the coat on both faces, the mirror view pass, the three accepted-as-known fails, renderer 0.12.0). `docs/scene-contract.md` “Both faces” says a double-sided coated material is coated on both faces. `CLAUDE.md`: the renderer row (0.12.0), the gate check's row (minimum 0.12.0, TH-50's measurement) and the eye verdicts row (`eye_questions_p10.json`). Backlog: BL-185, BL-186, BL-189 and BL-190 done (slot P2-10); BL-103, BL-108, BL-110, BL-115, BL-116, BL-117, BL-140, BL-183, BL-188 and BL-191 reopened with their notes (no slot, still Phase 2, judged at the gate; what is still open then moves to Phase 3); BL-105 gains the table top's cause; new BL-192 to BL-198 (the stop-glass double count, the chair's coincident pairs, the window view's 1-px rim, rent-A9's picture glare, the window seen in a mirror through other glass and glossy reflections of windows, an unlit double-sided alpha copy, the review's leftovers). P2-10 is the budget's last plan, so no plan is next: the gate is next.

## The Phase 2 gate, judged again (15 Dec 2026)

Gate folder `%LOCALAPPDATA%\Sunroom\compare\gate-phase2-2-20261215-114537\` (renderer 0.12.0, plugin 0.4.3, main `d38d3f0`; previous run `20261214-002956`). Every step ran: build ended flake (`test_AC_12_3_the_sky_layer_marks_open_and_glazed_sky_only[gpu]`, a known flake, passed on its rerun), marks fail-recorded, the rest passed. Runs: pack `20261215-115721`, calibration `20261215-120627-calibration` (both slimmed).

Suhayb answered `20261215-115721\look\verdicts.html` (48 answers imported). Seven eye fails, down from 9:

| Rule | What he saw |
| --- | --- |
| CW1 | Tiny Flat greenish overall (accepted as known on 14 Dec) |
| CW2, CW3 | Example7's wall by the lamps at night white or very faintly warm (expected creamy warm); new, though the box's mean is the same as the last gate's to within 0.1 of a code (BL-199) |
| CW5 | the low sun's sunlit paving much more orange (expected more golden) |
| CW6, LT3 | the sky-lit floor the same colour as the sunlit one, only darker (expected a little bluer) |
| MT1 | rent-A9's black frame edge dark, no sheen |

Now passing: CW7, MT4, MT8, IQ6, TH-50 (all eight lamp rows by the layers' median) and AC-14-1. AC-12-3 still fails through its eye rules. The same 15 marks as after P2-10 sit outside their bars (five CW1, ten exposure; BL-183, BL-191). The kill criterion is over at 7.

Suhayb: **go**. Phase 2's gate passed on 15 Dec 2026; its 75 open items move to Phase 3 with their priorities (`docs/roadmap.html`, `docs/backlog.html`). Phase 3 starts with its design and budget, for Suhayb to approve.
