# Phase 1 Plan 3 (GPU Photo): deferred items and carries

Extracted from the execution ledger when Plan 3's tasks finished (branch phase1-gpu-photo), so findings that were
deliberately deferred survive the scratch workspace. Rulings and implementation choices are in `docs/decisions.md`
(Plan 3 section); measurements in `docs/phase1-log.md` (M3–M5); the gate and Suhayb's checklist in
`docs/phase1-gate.md`; the protocol in `docs/protocol-v1.md`. Only items still open on 17 Nov 2026 are listed; the
final whole-branch review may still move some of them. File and line references are as of the task's review.

## Carries to Phase 2 and later

- Carry to Phase 2 (renderer camera, ruling R-T8b): the GPU image sits 1.0–1.3 px lower than the pinhole projection
  of the contract camera; SH3D's 3D view and the GPU image's horizontal position agree with it within 0.15 px. The
  shift is the same at every depth and is not half a pixel; likely LuxCore's camera raster mapping or its film's row
  convention, possibly with a vertical scale of about −0.1 %. AC-05-2 has no margin until it is fixed (p95 2.0 px at
  TH-09 2 px; R-T8c). A first check: render a 1 px horizontal line at a known height straight ahead (pitch 0) and see
  which row LuxCore puts it in.
- Carry to Phase 2 (renderer): `done.times.render_s` and `firstSample_s` still include a cold kernel compile (126.9 s
  and 126.4 s in the cold run); R-T7d kept the fields. A separate kernel-preparation time in `done`, or timing from
  the end of `Start()`, would make them comparable.
- Carry to Phase 3 (AC-22-1, UC-22): an out-of-core render holds about 2.5 × the texture size in host memory (22.6 GB
  working set for 9 GB of textures); a 16 GB PC would thrash. Every `m3_check.py` run (without `--golden`) takes free
  host memory down to about 15 MB with about 30 s of heavy paging.
- Carry to Phase 2: AC-09-2's out-of-memory message path is proven only in WSL against the scripted renderer
  (R-T7b). A run with NVIDIA's “CUDA – Sysmem Fallback Policy” set to “Prefer No Sysmem Fallback” for the renderer's
  `python.exe` would exercise it on Windows.
- Watch: the TH-04 margin is 0.12–0.23 s (largest gap 0.77–0.88 s at 1024 × 768 Standard on the RTX 3070 Ti). A larger
  image, a slower GPU or a busy disk can exceed it; previews came up to 2.45 s apart while the AC-09-2 package paged.
- Carry to Phase 2 (look): small, dim renders show a fine grid pattern and fireflies (Task 6's 320 × 240 test room at
  night); Modern Flat shows white speckles at Standard (M5). Firefly clamping and exposure are Phase 2 work.
- Not automated: a stop during the cold kernel compile on the real renderer (the kill after TH-05, Review Focus 5's
  cold case). The scripted renderer's `ignore-stop` test covers the logic (`RendererClientTest`).
- For the final review: the dialog shows samples above the target (“29/16”, “122/16”; LuxCore works in batches;
  `GpuPhotoController.samplesText`, GpuPhotoController.java:565-567). Options: `min(samples, target)/target`, or the
  count alone once past the target.
- For Suhayb's workbook: the AC-07-1 VRAM bar (now `checks` in `config/tunables.json`) and the AC-09-2 wording
  (`docs/requirements/review.md` §6).

## Not covered by automation (Suhayb's hands-on, `docs/phase1-gate.md` §4)

- “keep 3D view proportions” with a 3D view on screen (the tests' 3D view has no area).
- Export Render Scene…: disabled while it runs, the failure dialog before the export thread, the empty folder of a
  failed export deleted (`ExportSceneAction.java:154-163`, untested).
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
- Task 2: the end of `read()` (`waitFor`, `destroyForcibly`, `end(exitReason())`) is outside its `catch Throwable`
  (RendererClient.java:538-543), against the rule that every thread catches `Throwable`.
- Task 2: a truncated last line at EOF is logged as a protocol breach and replaces the exit reason in the log
  (574-578, 689).
- Task 2: the events executor uses `allowCoreThreadTimeOut`, which can in theory reorder callbacks at the idle-timeout
  boundary (96-98); a single dispatcher thread would not.
- Task 2: the `Renderer` javadoc says callbacks start “once this returns”, but `render` is sent before `render()`
  returns, so a `status` can come before the handle (the controller handles it); `hello().get()` inside a callback
  would deadlock the events thread.
- Task 2: `session()` locates the renderer once (111): a renderer installed while SH3D runs needs an SH3D restart.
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
- Task 4: the `ExportConfig` parameter is accepted and never read (plan-mandated signature): keep or drop in the final
  review.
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
  (PreviewPanel.java:62-63); cache a copy scaled to fit.
- Task 6: the elapsed label is sized for “00:00”; 100 minutes or more is cut (GpuPhotoDialog.java:194).
- Task 6: the Windows test reads `home.isModified()` and the photo size off the event thread
  (GpuPhotoDialogWinTest.java:129-132, 183-185).
- Task 6: `console.log` shows U+00B7 as `�` (javaw's stdout is Cp1252); the dialog shows `·`.
- Task 6: `PluginLoadingIT`'s `ACTION_LABELS` is a hand-kept list (PluginLoadingIT.java:51-52); the dialog's
  `LABEL_KEYS` on a `JDialog` subclass forces AWT to load (GpuPhotoDialog.java:86, 695-743).
- Task 6: GpuPhotoDialog.java is 744 lines (test accessors about 60; the Save flow could be its own class); the empty
  two-line message area leaves a gap above the buttons.
- Task 6: the home-close test writes a job folder into the user's real `%LOCALAPPDATA%\Sunroom\jobs` (the keep-5 prune
  applies; said in its javadoc).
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
- Task 8: no test pins the diagonal branch of the non-maximum suppression: swapping `width ± 1` passes all 9 tests but
  under-reads 45° edges (EdgeAlignment.java:106). Add a blurred diamond shifted 3 px, expect 3/√2 ± 0.5.
- Task 8: `AlignmentWinTest`'s javadoc cites PhotoPanel.java:852-858 wrongly for “no floor shadow” (the lowest-quality
  photo does draw it); justify by the 3D view (AlignmentWinTest.java:64-66).
- Task 8: an edgeless GPU image throws before `writeMetrics`; `round3(+Infinity)` writes 9.2e15; the assertion reads
  the rounded value (AlignmentWinTest.java:203-206, 139).
- Task 8: AC-05-2's (M4) measurements land in `sunroom.out/m3/` through `WinTestKit.writeMetrics`
  (AlignmentWinTest.java:214).
- Task 9: `GoldenRenderWinTest` asserts that a render was sent before it writes its measurements, so an export that
  fails leaves no `M5-golden-<id>.json` (`m3_check.py --golden` then reports “no measurements”, and the JUnit message
  carries the dialog's state).
