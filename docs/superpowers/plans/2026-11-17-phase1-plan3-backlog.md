> **Frozen 27 Nov 2026.** Open items moved to `docs/backlog.html` (each item's `source` names the file and section it was first found in); this file is history and is not edited.

# Phase 1 Plan 3 (GPU Photo): deferred items and carries

Extracted from the execution ledger when Plan 3's tasks finished (branch phase1-gpu-photo), so findings that were
deliberately deferred survive the scratch workspace. Rulings and implementation choices are in `docs/decisions.md`
(Plan 3 section); measurements in `docs/phase1-log.md` (M3–M5); the gate and Suhayb's checklist in
`docs/phase1-gate.md`; the protocol in `docs/protocol-v1.md`. Completed after the final whole-branch review by its
fix wave (17 Nov 2026, rulings R-F1–R-F5 in `docs/decisions.md`): every deferred finding of the ledger is here, and
those resolved since are marked **Resolved** with how, not removed; everything else is open. Phase 2 Plan 1
(19 Nov 2026) resolved four of the carries below; what it deferred is in `2026-11-19-phase2-plan1-backlog.md`. File and
line references are as of the task's review.

## Carries to Phase 2 and later

- ~~Carry to Phase 2 (renderer camera, ruling R-T8b): the GPU image sits 1.0–1.3 px lower than the pinhole projection
  of the contract camera; SH3D's 3D view and the GPU image's horizontal position agree with it within 0.15 px. The
  shift is the same at every depth and is not half a pixel; likely LuxCore's camera raster mapping or its film's row
  convention, possibly with a vertical scale of about −0.1 %. AC-05-2 has no margin until it is fixed (p95 2.0 px at
  TH-09 2 px; R-T8c). A first check: render a 1 px horizontal line at a known height straight ahead (pitch 0) and see
  which row LuxCore puts it in.~~ **Resolved 19 Nov 2026 (Phase 2 Plan 1, `6f3a37e`):** the offset is exactly one row
  (WSL, CPU: +1.000 and +0.969 px for horizontal edges, about 0 px for vertical ones), so the cause is LuxCore's
  camera and film mapping, not the GPU, and there is no scale error. The renderer sets `scene.camera.screenwindow` on
  every job to LuxCore's default window for the image shape, moved by one pixel along the vertical axis
  (`scene_loader._screen_window`; it follows the image size). WSL: `test_edges_land_on_the_pinhole_projection` puts
  edges within 0.045 px of the projection in six cases (three image shapes). Windows: `AlignmentWinTest` p95 1.0, p99
  1.0, max 4.0 px (Phase 1: 2.0, 2.0, 5.83) against TH-09 2 px (`docs/phase2-log.md`).
- ~~Carry to Phase 2 (renderer): `done.times.render_s` and `firstSample_s` still include a cold kernel compile (126.9 s
  and 126.4 s in the cold run); R-T7d kept the fields. A separate kernel-preparation time in `done`, or timing from
  the end of `Start()`, would make them comparable.~~ **Resolved 19 Nov 2026 (Phase 2 Plan 1, `ee4ac5a`):** `done.times`
  has `start_s`, the seconds inside `RenderSession.Start()` (a cold compile included, 0.0 when the session was not
  started); `render_s` and `firstSample_s` keep their meaning, so `render_s − start_s` compares a cold and a warm run
  (`docs/protocol-v1.md` §3.4, §6). The plugin reads it as `Done.startS()` (null from a Phase 1 renderer). Warm starts
  read 0.64 to 2.4 s on the golden homes; a cold run was not re-timed in Plan 1.
- Carry to Phase 3 (AC-22-1, UC-22): an out-of-core render holds about 2.5 × the texture size in host memory (22.6 GB
  working set for 9 GB of textures, from one CLI trial of the AC-09-2 package); a 16 GB PC would thrash. In that trial
  free host memory fell from 18 GB to 15 MB with about 30 s of heavy paging; every `m3_check.py` run (without
  `--golden`) renders that package again (`docs/phase1-log.md` M3).
- Carry to Phase 2: AC-09-2's out-of-memory message path is proven only in WSL against the scripted renderer
  (R-T7b). A run with NVIDIA's “CUDA – Sysmem Fallback Policy” set to “Prefer No Sysmem Fallback” for the renderer's
  `python.exe` would exercise it on Windows.
- Watch: the TH-04 margin is 0.12–0.23 s (largest gap 0.77–0.88 s at 1024 × 768 Standard on the RTX 3070 Ti). A larger
  image, a slower GPU or a busy disk can exceed it; previews came up to 2.45 s apart while the AC-09-2 package paged.
- Carry to Phase 2 (look): small, dim renders show a fine grid pattern and fireflies (Task 6's 320 × 240 test room at
  night); Modern Flat shows white speckles at Standard (M5). Firefly clamping and exposure are Phase 2 work.
- Not automated: a stop during the cold kernel compile on the real renderer (Review Focus 5's cold case). The kill
  path it takes is now proven on Windows with a stop while the scene loads
  (`RendererClientWinTest.AC_07_1_aStopDuringLoadingKillsTheRendererAfterTH05`, ruling R-F5), and the scripted
  renderer's `ignore-stop` test covers the logic (`RendererClientTest`). **Update 19 Nov 2026 (Phase 2 Plan 1):** that
  Windows test was replaced by `AC_07_1_aStopDuringLoadingEndsTheJobStoppedWithinTH05` (a stop during loading no longer
  needs the kill), so **no Windows test drives the kill path any more**: it is covered by `RendererClientTest`'s
  `ignore-stop` renderer and the Phase 1 run of R-F5 only (`docs/phase2-log.md`).
- ~~Carry to the next plan (renderer, ruling R-F5): make scene loading stoppable. A Stop or Close while the scene loads
  (Example7 17–20 s, Alps Hotel 48 s) always ends in the TH-05 kill, because the renderer checks for a stop only
  between steps (protocol §6); check the stop flag between shapes in `scene_loader.build_scene`, so the job ends
  `done` stopped and the renderer stays for the session.~~ **Resolved 19 Nov 2026 (Phase 2 Plan 1, `b18dcda`,
  `ee4ac5a`):** meshes go to LuxCore in memory (`Scene.DefineMesh`, no PLY files), and `build_scene` asks
  `should_stop` before every primitive and before `Parse`; a stop ends the job `done` (stopped), drops the half-built
  scene, and the renderer stays. The final fix wave (`a852173`) added checks right after `parse_package` and before
  every texture. Not interruptible (protocol §6): reading, hashing and fingerprinting the package, `parse_package`
  (about 1 s for Alps Hotel's 170 MB package in WSL; larger homes longer), LuxCore's own `Parse`, creating the session
  and a warm `Start()` (`start_s` 0.64 to 2.42 s on the golden homes), besides the cold compile and denoising, so a Stop
  in those windows on a large home can still end in the TH-05 kill, which drops the kept home. `RendererClientWinTest.AC_07_1_aStopDuringLoadingEndsTheJobStoppedWithinTH05`:
  stop → finished 0.492 s (TH-05 2 s), phases `[loading]`, the same renderer process, VRAM delta 0 MB, the next render
  `done`. The first load itself is now 3.1 to 5.5 s on the golden homes (47.8 s for Alps Hotel before).
- Carry to the next plan (renderer and dialog): a `denoising` status, so the dialog can show “Finishing…” and disable
  Stop. A Stop during OIDN (about 2 s at 1024 × 768, more at large sizes) is not seen, so it kills a nearly
  finished image.
- Carry to the next plan (dialog memory, revisits R-T4a): decode previews subsampled to the preview's size
  (`ImageReadParam.setSourceSubsampling`) and only `final.png` at full size, and cache a copy scaled to fit for
  painting. At 8k a full-size preview is about 200 MB of SH3D's 2 GB heap, and the full-size image is rescaled on
  every repaint on the event thread (Task 6 item below). R-T4a keeps the last decoded preview as the image after a
  stop, so a subsampled preview needs that ruling revisited (save a stopped job's own `final.png`, or decode the
  last preview at full size).
- Carry to the next plan (client, ruling R-F4): locate the renderer again when it was missing.
  `RendererClient.session()` locates it once, when GPU Photo first opens in an SH3D session, so a renderer installed
  while SH3D runs is found only after a restart; the not-installed message now says to restart Sweet Home 3D.
- ~~For the final review: the dialog shows samples above the target (“29/16”, “122/16”; LuxCore works in batches;
  `GpuPhotoController.samplesText`, GpuPhotoController.java:565-567).~~ **Resolved 17 Nov 2026 (ruling R-F1):** the
  figure is `min(samples, target)/target`, or the count alone without a sample halt; the exact count stays in
  `done.samples` and the logs (`GpuPhotoControllerTest.AC_06_1_theSamplesFigureNeverExceedsTheTarget`, protocol §8.5).
- ~~Carry to Phase 2 (dialog; lenses are Phase 2 work): GPU Photo renders the Fisheye, Spherical and Depth of field
  lenses as a pinhole, and `done.notes` says so, but the dialog does not. At the gate, in step 2, Suhayb's own home
  had a fisheye camera at 120°, and its objects looked stretched; a size check of the export found 199 of 211 pieces
  within 2 %. Until the lenses are implemented, add a line in the dialog when the camera's lens is not Default.~~
  **Resolved 19 Nov 2026 (Phase 2 Plan 1, `2dd931b`):** `GpuPhotoDialog` shows a line under the size row, “The
  Fisheye lens is not rendered yet: GPU Photo renders this view with the Default lens.” (the lens named; Normal,
  Fisheye or Spherical), and keeps the row blank for the Default lens so the preview does not jump
  (`PhotoSize.rendersAsDefault`; `PhotoSizeTest.everyLensButThePinholeIsRenderedWithTheDefaultLens`,
  `GpuPhotoDialogWinTest.theLensLineNamesALensThatIsNotRenderedYetAndIsBlankForPinhole`). Suhayb judges the blank row in
  his Plan 1 checklist (`docs/phase2-log.md`). The line goes when Plan 3 renders the lenses.
- For Suhayb's workbook: the AC-07-1 VRAM bar (now `checks` in `config/tunables.json`) and the AC-09-2 wording
  (`docs/requirements/review.md` §6).

## Not covered by automation (Suhayb's hands-on, `docs/phase1-gate.md` §4)

- “keep 3D view proportions” with a 3D view on screen (the tests' 3D view has no area).
- Export Render Scene…: disabled while it runs, and a failure dialog, are checked by hand (gate step 10). The
  failure dialog for a failure before the export thread, and the deletion of the empty folder of a failed export
  (`ExportSceneAction.java:154-163`), are not provoked by any test or hand step: picking a folder Windows refuses
  (`C:\Program Files`) fails in `createUniqueFolder` on the export thread, before a folder exists.
- Save… through the file chooser, and onto a file another program holds open (the `IOException` path is coded, not
  provoked).

## Deferred minor findings (per task)

- Task 1: `RendererError` (via `Fields`) throws on a missing or non-string `code` or `message` instead of surfacing
  as `internal` (RendererMessages.java:872); for the client, R-T2a covers it.
- Task 1: `RenderRequest`'s bare-name check is only `/` and `\` (`.`, `..`, `C:x` pass); scene names come from the
  plugin.
- Task 1: the public `Hello` and `Done` constructors throw `NullPointerException` on a null list (`copy(null)`).
- Task 1: RendererMessages.java is 591 lines; move `Fields` out if it grows.
- Task 2: races in millisecond windows: a render can attach to a connection the watchdog has decided to kill
  (`stopTimedOut` is per connection and applies to the next job), `connect()` checks only `ended`, the hello is
  completed outside the lock (RendererClient.java:162-171, 259, 428, 474-482, 566, 697). Fix: a `dying` flag,
  `stopTimedOut` on the `Job`, the hello completed under the lock.
- Task 2: `render()` waits `helloTimeoutMs` + `crashDetectMs` (and the kill's `waitFor`), not `helloTimeoutMs` as
  R-T2b first read. **Resolved:** recorded in R-T2b as built (`docs/decisions.md`).
- Task 2: the end of `read()` (`waitFor`, `destroyForcibly`, `end(exitReason())`) is outside its `catch Throwable`
  (RendererClient.java:538-543), against the rule that every thread catches `Throwable`.
- Task 2: a truncated last line at EOF is logged as a protocol breach and replaces the exit reason in the log
  (574-578, 689).
- Task 2: the events executor uses `allowCoreThreadTimeOut`, which can in theory reorder callbacks at the idle-timeout
  boundary (96-98); a single dispatcher thread would not.
- ~~Task 2: the `Renderer` javadoc says callbacks start “once this returns”, but `render` is sent before `render()`
  returns, so a `status` can come before the handle (the controller handles it); `hello().get()` inside a callback
  would deadlock the events thread.~~ **Resolved 17 Nov 2026 (final fix wave):** the javadoc says both.
- Task 2: `session()` locates the renderer once (111): a renderer installed while SH3D runs needs an SH3D restart.
  **Partly resolved 17 Nov 2026 (ruling R-F4):** the not-installed message says to restart Sweet Home 3D, and
  `GpuPhotoAction` and `docs/decisions.md` no longer claim that reopening the dialog finds it; locating it again is a
  carry above.
- Task 2: a file given as the renderer (for example `sunroom-render.cmd`) runs as it is, losing protocol §8.3's kill
  guarantee, with no warning (RendererCommand.java:69-72).
- Task 2: RendererClient.java is 710 lines (`Connection`, about 300, could be its own file); `Math.max(1,
  crashDetectMs / 2)` three times.
- Task 2: a second `stop()` after a stop, and a stop after `done`, are never asserted inert (RendererClientTest.java:249,
  345); `JobOutcome`'s factory names are mixed (`ofDone`/`ofError` beside `crashed`/`stopTimeout`).
- Task 3: protocol.py:150-156 duplicates its try/send/`except OSError`; the inner try covers only `OSError` (a
  closed-file `ValueError` would end the worker; the slot is already free).
- Task 3: `ResultJob.result` is class-level mutable state (test_protocol.py:402).
- Task 3: an `OSError` with ENOMEM becomes `internal`, not `out-of-memory` (engine.py:187); `MemoryError` is the usual
  host signal.
- Task 3: `json.dumps` would send `NaN` or `Infinity` (no current field can be non-finite).
- Task 4: no test of `close()` while `final.png` is being read, nor of a `done` that ran to its halt after Stop (status
  “Stopping…” while it finishes) (GpuPhotoController.java:225-237, 401-405).
- Task 4: `render()` catches only `RuntimeException` around `HomeSnapshot.take`: an `OutOfMemoryError` from cloning a
  huge home escapes on the event thread (:185).
- Task 4: the `ExportConfig` parameter is accepted and never read (plan-mandated signature). **Resolved 17 Nov 2026
  (ruling R-F3):** kept.
- Task 4: `JobFolders.create`'s javadoc (“no unmarked folder is left behind”) overpromises when the clean-up's
  `deleteIfExists` fails (JobFolders.java:68, 78).
- Task 4: `render()` clears the image before it submits, so a refused render loses the previous image and Save
  (GpuPhotoController.java:199-209); only with a dead worker.
- Task 5: the JPEG copy starts black, so transparent pixels are composited over black (ImageSaver.java:96-102); renders
  are opaque in practice.
- Task 5: ImageIO's `OutputStream` route keeps a disk cache in `java.io.tmpdir`, a second full-size temporary copy
  (ImageSaver.java:89, 110).
- Task 5: a missing JPEG writer gives a bare `NoSuchElementException`, where PNG gives an `IOException`
  (ImageSaver.java:104).
- Task 5: `ImageSaverTest:387`'s upper bound fails if `jpegQuality` reaches 0.95 or more; no test of a failure during
  the write (only the move); `PhotoSizeTest` parses TH-25 with its own regex and asserts the literals 1024/512 beside
  the JSON-derived values.
- Task 5: `PhotoSize`'s `Math.max(1, …)` clamp (PhotoSize.java:187) differs from SH3D and the code comment does not say
  so.
- Task 6: `GpuPhotoAction` keeps the disposed dialog, with its full-size image (possibly hundreds of MB), until the
  next open or the home's close (GpuPhotoAction.java:47, 64).
- Task 6: Escape closes the dialog and stops a running render without asking; not in design §6.1
  (GpuPhotoDialog.java:432-433).
- Task 6: the full-size final image is rescaled (bilinear) on every repaint on the event thread
  (PreviewPanel.java:62-63); cache a copy scaled to fit (with the subsampled previews, carry above).
- Task 6: the elapsed label is sized for “00:00”; 100 minutes or more is cut (GpuPhotoDialog.java:194).
- Task 6: the Windows test reads `home.isModified()` and the photo size off the event thread
  (GpuPhotoDialogWinTest.java:129-132, 183-185).
- Task 6: `console.log` shows U+00B7 as `�` (javaw's stdout is Cp1252); the dialog shows `·`.
- Task 6: `PluginLoadingIT`'s `ACTION_LABELS` is a hand-kept list (PluginLoadingIT.java:51-52); the dialog's
  `LABEL_KEYS` on a `JDialog` subclass forces AWT to load (GpuPhotoDialog.java:86, 695-743).
- Task 6: GpuPhotoDialog.java is 744 lines (test accessors about 60; the Save flow could be its own class); the empty
  two-line message area leaves a gap above the buttons.
- Task 6: the `ExportSceneAction` carry (`deleteIfEmpty`, re-enabling the command) is untested
  (ExportSceneAction.java:154-163); see “Not covered by automation” above.
- ~~Task 6: samples shown above the target (“29/16”, “122/16”), the controller's format
  (GpuPhotoController.java:565-567).~~ **Resolved 17 Nov 2026 (ruling R-F1)**, as above.
- ~~Task 6: the home-close test writes a job folder into the user's real `%LOCALAPPDATA%\Sunroom\jobs` (the keep-5 prune
  applies; said in its javadoc).~~ **Cost seen 19 Nov 2026:** the Windows dialog tests' folders pushed Suhayb's own job
  folders of 18 Nov out through the prune (render outputs lost, no homes). **Resolved 19 Nov 2026 (Phase 2 Plan 1 fix
  wave, `2b2c03d`):** GPU Photo… reads `-Dsunroom.jobs`, `windows_test.sh` sets it to `sunroom.out/plugin-jobs`, and
  the test checks its job folder lies there (`2026-11-19-phase2-plan1-backlog.md`, first item).
- Task 6: the close-mid-render proof relies on Standard 1024 × 768 outlasting TH-05 + 1 s after the first preview (a
  much faster GPU could make it vacuous; guarded by `assertNotNull(busyOwner)`); the TH-05 + 1 s limit cannot tell a
  clean stop from the kill path.
- Task 6: the test scaffolding (the `HomePluginController` view, the plugin's `URLClassLoader`) lives as long as the
  test JVM; the first test's `assertNull(busyOwner)` after `done` is still vacuous; its inline Draft render duplicates
  `renderToTheEnd`.
- Task 7: the Review Focus 1 test does not `tasklist`-check the old process on the STOP_TIMEOUT path
  (GpuPhotoWinTest.java:335, `renderingPid` not added to `pids`).
- Task 7: `SpyRenderer`'s catch misses the checked `RendererBusyException`, so a refused job stays in `jobs`
  (WinTestKit.java:469).
- Task 7: `VramSampler`'s `catch (Throwable)` skips the sleep: a tight `nvidia-smi` loop when it fails
  (WinTestKit.java:332).
- Task 7: `WinTestKit.run()` reads stdout to EOF before `waitFor(60 s)`, so the limit is not enforced
  (WinTestKit.java:302-316).
- Task 7: stale text: make_vram_hog.py:57 “distinct up to 2**24” (colours repeat at 65536); GpuPhotoWinTest.java:131
  `rendererStarted` is hard-coded true.
- Task 7: `m3_check.py` edge cases: a failed generator leaves `ac-09-2.new`, empty stdout gives an `IndexError`
  (:101-121); an exception outside the cold `try` exits without the JSON; Ctrl-C during the cold render does not kill
  the compiling `python.exe` (:291).
- Task 7: `OutOfMemoryWinTest` closes its controllers only on the success path (:189-190); commit `5be8a8e` names no AC
  id.
- Task 7: WinTestKit.java (about 630 lines after Task 9) and GpuPhotoWinTest.java (about 430): split the kit by concern
  before adding more.
- Task 7: the 3 s engine timing test for R-T7d needs a quiet machine (it failed with four copies running at once).
- Task 7: `GpuPhotoDialogWinTest`'s `waitUntil` (:427) and `seconds` (:435) still duplicate WinTestKit's.
- Task 7: the dialog test shares the single `WORKER` with the M3 classes under a full `./gradlew windowsTest` (one JVM).
  **Resolved:** the full run at `9c43105` (69 tests, 0 failures) and the final fix wave's full run passed with it.
- Task 7: the carries to Task 9 (the R5 row of `docs/decisions.md`, protocol-v1.md's R5 numbers and TH-04 margin,
  `win_e2e.py`'s literals) and the stale `--cold` help of `m3_check.py`. **Resolved** by Task 9 (`02e324f`,
  `991c522`).
- Task 8: no test pins the diagonal branch of the non-maximum suppression: swapping `width ± 1` passes all 9 tests but
  under-reads 45° edges (EdgeAlignment.java:106). Add a blurred diamond shifted 3 px, expect 3/√2 ± 0.5.
- Task 8: `AlignmentWinTest`'s javadoc cites PhotoPanel.java:852-858 wrongly for “no floor shadow” (the lowest-quality
  photo does draw it); justify by the 3D view (AlignmentWinTest.java:64-66).
- Task 8: an edgeless GPU image throws before `writeMetrics`; `round3(+Infinity)` writes 9.2e15; the assertion reads
  the rounded value (AlignmentWinTest.java:203-206, 139).
- Task 8: AC-05-2's (M4) measurements land in `sunroom.out/m3/` through `WinTestKit.writeMetrics`
  (AlignmentWinTest.java:214).
- Task 9: `GoldenRenderWinTest.java:134` calls `job.outcome.get()` without a timeout. The `waitUntil` before it makes
  a hang unlikely, but a recorder that never gets an outcome (for example a render refused with the checked
  `RendererBusyException`, which `SpyRenderer` leaves in `jobs`: Task 7 item) would block the run until
  `windows_test.sh`'s timeout instead of failing with a message.
- Task 9: `GoldenRenderWinTest.java:225` (`largestGap`) duplicates the gap computation of
  `RendererClientWinTest.java:164-175`; move one copy into WinTestKit.
- Task 9 and the final review, documentation: **Resolved 17 Nov 2026 (final fix wave)**: the install step (the
  worktree build first, `main`'s only after the merge and rebuild); step 8 (a close while the scene loads ends in the
  TH-05 kill) and step 10 (what picking `C:\Program Files` exercises); the AC-03-1 evidence
  (`docs/phase0-results.md:19`), the Review Focus idle range, AC-04-3's R-T7d, the AC-07-1 kill-path numbers; the
  “15 MB” cost as one CLI trial; the unsourced driver version; the gate images in
  `%LOCALAPPDATA%\Sunroom\gate\phase1-m5\` (R-F2); `review.md`'s R5 bar; the Plan 1 backlog's ruling names and
  the R-T7d run; “3.3 s or less” for the M2 exports; CLAUDE.md's R-T7a; phase1-log's full-run citation; the Plan 2
  carries Plan 3 did not take; `GPU_PHOTO.noGpu` (“a usable NVIDIA (CUDA) GPU”).
- Task 9: `GoldenRenderWinTest` asserts that a render was sent before it writes its measurements, so an export that
  fails leaves no `M5-golden-<id>.json` (`m3_check.py --golden` then reports “no measurements”, and the JUnit message
  carries the dialog's state).
