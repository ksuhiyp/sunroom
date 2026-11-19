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
