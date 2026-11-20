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
   copy /Y "\\wsl.localhost\Arch\home\suhayb\repos\sh3d\sh3d-gpu-starter\sh3d-gpu\plugin\build\libs\Sunroom-0.1.0.sh3p" "%APPDATA%\eTeks\Sweet Home 3D\plugins\"
   ```

   or in **PowerShell**:

   ```
   Copy-Item -Force "\\wsl.localhost\Arch\home\suhayb\repos\sh3d\sh3d-gpu-starter\sh3d-gpu\plugin\build\libs\Sunroom-0.1.0.sh3p" "$env:APPDATA\eTeks\Sweet Home 3D\plugins\"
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
| [AC-31-1] automatic exposure | (a), (b) met, (c) **missed** by Tiny Flat (R31); Suhayb's review | `compare.py --summary`, contract §13 | (a) 0.916 (0.9–1.1); (b) 41.2 %, 49.6 % with the night clamp (42.8 %, 50.7 % before) (35–70 %); (c) 1.026 % (≤ 1 %) |
| [AC-31-2] brightness without rendering | **Met** | `GpuPhotoWinTest` (AC-31-2), `GpuPhotoControllerTest`, `test_engine.py`, `test_protocol.py` | `tone` → `toned` 0.146–0.192 s ([TH-35] 2 s); Save writes the shown image |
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
   copy /Y "\\wsl.localhost\Arch\home\suhayb\repos\sh3d\sh3d-gpu-starter\sh3d-gpu\plugin\build\libs\Sunroom-0.2.0.sh3p" "%APPDATA%\eTeks\Sweet Home 3D\plugins\"
   dir "%APPDATA%\eTeks\Sweet Home 3D\plugins"
   ```

   PowerShell:

   ```
   Remove-Item -ErrorAction SilentlyContinue "$env:APPDATA\eTeks\Sweet Home 3D\plugins\Sunroom-0.1.0.sh3p"
   Copy-Item -Force "\\wsl.localhost\Arch\home\suhayb\repos\sh3d\sh3d-gpu-starter\sh3d-gpu\plugin\build\libs\Sunroom-0.2.0.sh3p" "$env:APPDATA\eTeks\Sweet Home 3D\plugins\"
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
