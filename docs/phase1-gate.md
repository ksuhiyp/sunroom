# Phase 1 gate

Status on 18 Nov 2026: **passed, Suhayb's go** (section 4, step 12; `docs/decisions.md`, 18 Nov). Phase 2 may
start.

- **All 16 gate criteria have passed.** Thirteen passed before Suhayb's check:
  - 12 by automated tests on the Windows PC and in WSL;
  - AC-03-1 in Phase 0, when Suhayb checked it on 16 Nov; the PluginManager test still passes.
- **Suhayb's checklist on 18 Nov passed the other three:** AC-04-2 (screenshots), AC-05-3 (a screen recording) and
  AC-08-1 (saved files opened in a viewer). The logic behind each was already tested; the workbook asks for hands-on
  evidence.
- **The four golden homes render from inside SH3D.** In SH3D's own Java, through GPU Photo's controller and the real
  renderer, at 1024 × 768, Standard: all four ended `done` on the GPU (section 2). Their look is for Suhayb to judge,
  side by side with SunFlow (step 11).
- **Three weak points** (section 3): AC-05-2 passes exactly at its threshold; AC-09-2 passes as an out-of-core render
  on this PC, so its error message was never shown by the real renderer; the preview-interval margin (TH-04) is 0.12 s.

Machine: Suhayb's Windows PC (RTX 3070 Ti 8 GB, driver 621.01), SH3D 7.6.1, renderer 0.1.0 with LuxCore 2.10.1 and
OptiX, installed in `%LOCALAPPDATA%\Sunroom\renderer`. Code: branch `phase1-gpu-photo`, not yet merged into `main`.
Design: `docs/superpowers/specs/2026-11-16-phase1-first-gpu-image-design.md` §1. Criteria wording: `review.md` where
it rewords one (design §2 item 5). Details of every measurement: `docs/phase1-log.md` (M2–M5). Rulings:
`docs/decisions.md`.

## 1. The criteria

Thresholds come from `config/thresholds.json`; the VRAM bar of AC-07-1 from `checks` in `config/tunables.json`
(ruling R-T7a). Ranges are over the M3 runs of 17 Nov (`m3_check.py`, four runs). WSL tests run in `./gradlew build`;
Windows tests run in SH3D's `javaw.exe` against the installed renderer.

| Criterion | Asks | Status | Evidence | Measured vs threshold |
| --- | --- | --- | --- | --- |
| AC-03-1 | “GPU Photo…” in the Tools menu after install | **Passed** (done before Plan 3); re-checked in step 1 | `PluginLoadingIT.ac03_1_gpuPhotoAndExportRenderSceneAreInTheToolsMenu` (SH3D's real `PluginManager` loads the `.sh3p`); Suhayb checked it by hand in Phase 0, 16 Nov (`docs/phase0-results.md:19`) | both items in Tools, enabled |
| AC-03-2 | `applicationMinimumVersion` not above 7.4 | **Passed** | `PluginLoadingIT` (three tests tagged AC-03-2) | 7.4 ≤ TH-01 7.4 |
| AC-04-1 | GPU name, VRAM, driver and engine version shown within TH-02 | **Passed** | Windows: `RendererClientWinTest.AC_04_1_helloWithinTH02Warm`, `GpuPhotoWinTest.AC_04_1_theDeviceLineIsShownWithinTH02` (renderer started by the open), `GpuPhotoDialogWinTest.AC_04_1_theDeviceLineAppearsWithinTH02` (the real dialog) | hello 0.760–0.785 s; device line 0.749–0.798 s; in the dialog with a warm renderer 0.015–0.032 s; TH-02 5 s |
| AC-04-2 | No usable GPU: a plain message names the cause, offers SunFlow; GPU render disabled | **Passed** (Suhayb's screenshots, step 9, 18 Nov) | WSL: `GpuPhotoControllerTest.AC_04_2_noGpuOffersCpuAndNamesTheCause`; no-renderer cases in `RendererClientTest`. Checked 17 Nov: with `CUDA_VISIBLE_DEVICES=-1` the installed renderer reports no CUDA GPU | — |
| AC-04-3 | First run: “Preparing GPU” with elapsed time, done within TH-03; later runs reuse the cache | **Passed** | `m3_check.py --cold` (true first run with empty LuxCore, OptiX and CUDA caches, ruling R-T7c; it passes because of the time-halt fix, ruling R-T7d: before it, the first-ever Draft render ended `done` with 0 samples and a black image); WSL: `GpuPhotoControllerTest.AC_04_3_preparingGpuShowsElapsed` | `preparing-gpu` at 0.85 s; compile 124.4 s; `preparing-gpu` → first frame 126.89 s, TH-03 600 s; warm run: no `preparing-gpu`, first frame 1.77 s |
| AC-05-1 | The requested width × height, with the fisheye and spherical rules | **Passed** | WSL: `PhotoSizeTest.AC_05_1_lensRulesApplyToTheRenderedSize`; Windows: `GpuPhotoWinTest.AC_05_1_theImageHasTheRequestedSizeAndAFisheyeIsSquare`; the four golden renders | Example7 1024 × 768 → 1024 × 768; fisheye → 1024 × 1024 (TH-25 1:1); golden homes 1024 × 768 each |
| AC-05-2 | GPU edges within TH-09 of SH3D's 3D view (review.md method: 95th percentile of the edge distance) | **Passed at the limit** (weak point 1) | Windows: `AlignmentWinTest.AC_05_2_gpuEdgesLieWithinTH09OfThe3DView` on a test home of flat-coloured walls and boxes (plan ruling); edges thinned (R-T8a) | p95 2.0 px, TH-09 2 px (p99 2.0, max 5.83). Example7, logged only: p95 48.4 px, from lighting and textures, not framing |
| AC-05-3 | The render uses the snapshot taken at start; SH3D stays responsive | **Passed** (automated part; Suhayb's screen recording, step 6, 18 Nov) | Windows: `GpuPhotoWinTest.AC_05_3_aWallMovedDuringTheRenderIsNotInItsPackage`; WSL: `GpuPhotoControllerTest.AC_05_3_theRenderUsesTheSnapshotTakenAtRender` | wall moved 10 m in the same event as Render: the package's wall spans 15.43–15.68 m, inside its old place 15.295–15.815 m; slowest event-thread round trip 0.002–0.003 s |
| AC-06-1 | After the first preview, a refresh at least every TH-04, with progress % and elapsed time | **Passed** (thin margin, weak point 3) | Windows: `RendererClientWinTest.AC_06_1_framesArriveWithinTH04AfterTheFirst` (Example7, Standard, 1024 × 768); WSL: `GpuPhotoControllerTest.AC_06_1_frameShowsProgressElapsedAndSamples` | largest gap 0.770–0.879 s, TH-04 1 s |
| AC-07-1 | Stop halts within TH-05, the last preview stays, GPU memory returns to idle (review.md) | **Passed** | Windows: `RendererClientWinTest.AC_07_1_stopEndsTheJobWithinTH05AndVramReturns` (Stop while rendering), `RendererClientWinTest.AC_07_1_aStopDuringLoadingKillsTheRendererAfterTH05` (Stop while the scene loads: the kill path, ruling R-F5); WSL: `GpuPhotoControllerTest.AC_07_1_stopKeepsTheLastPreview`, `RendererClientTest.AC_07_1_aStopThatIsNotHonouredKillsTheRendererAfterTH05` | Stop while rendering: stop → finished 0.412–0.517 s, TH-05 2 s; VRAM 3 s after stop minus after hello: 0 MB in every M3 run, bar 100 MB. A stop the renderer cannot see (while it builds the scene, during the cold kernel compile or during denoising) is ended by the client: it kills the renderer at TH-05, by design, and the job ends stopped with its last preview (STOP_TIMEOUT). So the kill fires just after 2 s: 2.055–2.109 s with the scripted renderer that ignores stop (WSL); on Windows, Stop 1 s into Example7's loading (two runs of the final fix wave): STOP_TIMEOUT after 2.007–2.109 s (limit TH-05 + 0.5 s), the process gone (`tasklist`), VRAM 3 s after stop minus after hello −21 and 0 MB (bar 100 MB), the next Draft render `done` on a new process (23.5–25.7 s) |
| AC-08-1 | Saved PNG or JPEG has the full resolution and opens in a standard viewer | **Passed** (automated part; Suhayb's saved files, step 3, 18 Nov) | WSL: `ImageSaverTest.AC_08_1_pngAndJpegKeepTheFullResolution`; Windows: `GpuPhotoDialogWinTest` saves PNG and JPEG | 1600 × 1200 read back at 1600 × 1200 (WSL); 320 × 240 read back at 320 × 240 (Windows) |
| AC-09-1 | Renderer killed: an error within TH-06, SH3D usable, the home unchanged | **Passed** | Windows: `RendererClientWinTest.AC_09_1_aKilledRendererIsReportedWithinTH06`, `GpuPhotoWinTest.AC_09_1_aCrashIsShownWithinTH06AndTheHomeIsUnchanged` | crash detected 0.160–0.212 s, shown in GPU Photo 0.154–0.223 s, TH-06 2 s; home not modified; next render on a new process `done` |
| AC-09-2 | A scene larger than VRAM: a clear out-of-memory message or an out-of-core render; SH3D never crashes | **Passed as out-of-core** (weak point 2) | Windows, slow: `OutOfMemoryWinTest.AC_09_2_aSceneLargerThanVramEndsClearlyOrRendersOutOfCoreAndTheNextRenderWorks` (ruling R-T7b); WSL: `GpuPhotoControllerTest.AC_09_2_outOfMemoryShowsAClearMessage` | textures 9216 MB against 8191 MB of VRAM; `done` on the GPU in 68–83 s, VRAM peak 7768–7827 MB; next Draft render `done`; home unchanged |
| AC-10-1 | Each golden export: validator errors ≤ TH-14, the JSON validates against the schema | **Passed** (M2) | `GoldenExportWinTest` + `validate_package.py` (`m2_check.py`) | 0 errors and 0 warnings in all four packages, TH-14 0; schema valid; hash matches |
| AC-10-2 | Metres, Z-up under `SH3D_world`; G1, G3, G5–G8 hold (review.md) | **Passed** (M2) | `GoldenExportWinTest`, `GeometryExtractorWinTest` (tests named AC_10_2) | every rule check holds on the four homes |
| AC-11-1 | An off light contributes nothing (review.md: it is not exported) | **Passed** | WSL: `LightExporterTest.AC_11_1_offLightIsNotExported`; Windows: `SceneExporterWinTest.AC_11_1_theLampsSourcesAreThePointLights` | a light at power 0 gives no light entry |

Review Focus of Plan 3, all passed on Windows: closing GPU Photo while it renders (after the first preview) leaves the
renderer idle in 0.33–0.39 s (the controller's `close()` 0.345–0.390 s in the four M3 runs; in the real dialog, M4,
the Close button 0.34–0.36 s and closing the home 0.33–0.36 s), and the next dialog renders (a close while the
scene loads ends in the TH-05 kill instead: AC-07-1 row);
while home A renders, home B shows “Rendering SweetHome3DExample7…” with Render disabled, then offers Render;
`Maison d'été` renders in a job folder `m3 jöb Ω\jobs\…`; closing the client mid-render leaves no renderer process
(0.459–0.488 s). Limits: TH-05 + 1 s.

## 2. The golden homes from inside SH3D (M5)

`.venv/bin/python plugin/tools/m3_check.py --golden` (17 Nov 2026, exit 0): `GoldenRenderWinTest`, 4 tests, 0
failures, 158 s. Each home is read with SH3D's own `HomeFileRecorder` and rendered as Tools → GPU Photo… renders it:
its own camera, 1024 × 768, Standard (64 samples per pixel), device `auto`, denoising on, one renderer for the four.
Export and the first frame and total count from the Render click; load, render and denoise are the renderer's own
times; VRAM is the whole GPU's.

| Home | Camera | Export | Load | First frame | Render | Denoise | Total | Samples | VRAM peak | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `example7` | observer | 3.6 s | 19.5 s | 26.8 s | 10.5 s | 2.1 s | 36.1 s | 65 | 3041 MB | none |
| `modern-flat` | observer | 3.5 s | 11.9 s | 18.5 s | 10.7 s | 2.1 s | 28.7 s | 67 | 3073 MB | none |
| `tiny-flat-35m2` | observer | 2.3 s | 7.6 s | 12.7 s | 10.5 s | 2.1 s | 23.0 s | 64 | 2960 MB | none |
| `alps-hotel` | top | 2.2 s | 47.8 s | 53.1 s | 6.3 s | 2.2 s | 58.8 s | 69 | 3052 MB | none |

Every image is 1024 × 768, upright and framed as the home's stored camera. What they show:

- **Example7:** the living and dining room by day. The garden, pool, deck chair, fence and trees through the tall
  windows; the glass-topped coffee table; the brick fireplace with the sailing-boat painting; the dark dining table
  set with plates, glasses and a bottle.
- **Modern Flat:** the open-plan living room towards the kitchen: wood floor, dark oval table with grey chairs, a
  palm, the wall clock, the glazed doors on the left, the sofa in front. Dim and grainy: white speckles on the
  walls and ceiling. The recessed ceiling spots are mesh lights, which Phase 1 renders as matte.
- **Tiny flat:** the bedroom: teal blanket, striped cushions, the wooden headboard shelf with books, the dressing
  table whose mirrors reflect the roses. The window is clipped to flat yellow (sunlit grass with the exposure set for
  the room), as in M2.
- **Alps Hotel:** the chalet from the aerial camera: log walls, red shutters, the balcony with deck chairs, the
  first-floor rooms seen from above (upper levels hidden, as in SH3D's 3D view), snowy firs, a snowman with its sun
  shadow, the sky to the horizon.

Images: on the Windows PC in `%LOCALAPPDATA%\Sunroom\gate\phase1-m5\` (`example7.png`, `modern-flat.png`,
`tiny-flat-35m2.png`, `alps-hotel.png`, and `gpu-photo-dialog.png`, the dialog test's screenshot), copied there from
the run's `plugin/build/m3/GoldenRenderWinTest/gate/<id>/final.png`. They are not in git: renders of the gallery
homes stay internal (`golden/README.md`).

## 3. Weak points

1. **AC-05-2 passes exactly at TH-09** (p95 2.0 px against 2 px; ruling R-T8c). The GPU image sits 1.0–1.3 px lower
   than the camera's pinhole projection; SH3D's 3D view matches the projection within 0.15 px, and horizontally the
   GPU image does too. The likely cause is LuxCore's camera raster or film row convention (R-T8b). Another 0.5 px of
   offset would fail the gate. The fix is a Phase 2 item.
2. **AC-09-2 passes as an out-of-core render on this PC** (ruling R-T7b). The NVIDIA driver's system-memory
   fallback (its setting “CUDA – Sysmem Fallback Policy”) lets the 9 GB of textures spill into system memory, so the
   render finishes instead of failing. The out-of-memory message path is proven only in WSL, against a scripted
   renderer. Another PC, or this one with “Prefer No Sysmem Fallback”, may take that path instead. The cost, from one
   CLI trial of the test package (`docs/phase1-log.md` M3): free host memory fell from 18 GB to 15 MB, with about
   30 s of heavy paging; every `m3_check.py` run (without `--golden`) renders that package again, and a 16 GB PC would
   thrash (AC-22-1, Phase 3).
3. **TH-04 margin is thin:** the largest gap between previews was 0.770–0.879 s against 1 s at 1024 × 768 on this
   GPU. A larger image or a slower GPU can exceed it.

Also visible, for Phase 2: small dim renders show a fine grid pattern and fireflies, and Modern Flat shows white
speckles at Standard. The dialog's samples figure now stops at the target (`16/16` where it read “122/16”: LuxCore
works in batches; ruling R-F1).

## 4. Suhayb's checklist

Commands are for **Windows CMD** (Command Prompt) unless marked PowerShell; type them on Windows, not in WSL. The
renderer is already installed and current. Keep the screenshots, the recording and the saved images: they are the
evidence for AC-03-1, AC-04-2, AC-05-3 and AC-08-1.

1. **Install the plugin (AC-03-1).** Close every SH3D window first: SH3D holds the plugin file open, and a new start
   hands over to a running SH3D (`SweetHome3D.java:400-401`). The branch is not merged, so install the build in its
   worktree (built on 17 Nov with the final review's fixes). In **CMD**:

   ```
   copy /Y "\\wsl.localhost\Arch\home\suhayb\repos\sh3d\sh3d-gpu-starter\sh3d-gpu\.claude\worktrees\phase1-gpu-photo\plugin\build\libs\Sunroom-0.1.0.sh3p" "%APPDATA%\eTeks\Sweet Home 3D\plugins\"
   ```

   or the same in **PowerShell**:

   ```
   Copy-Item -Force "\\wsl.localhost\Arch\home\suhayb\repos\sh3d\sh3d-gpu-starter\sh3d-gpu\.claude\worktrees\phase1-gpu-photo\plugin\build\libs\Sunroom-0.1.0.sh3p" "$env:APPDATA\eTeks\Sweet Home 3D\plugins\"
   ```

   *After the merge, once Claude has rebuilt `main`:* the same copy from the main checkout,
   `\\wsl.localhost\Arch\home\suhayb\repos\sh3d\sh3d-gpu-starter\sh3d-gpu\plugin\build\libs\Sunroom-0.1.0.sh3p`.
   Not before: until then that file is the old Plan 2 build, without the GPU Photo dialog.

   Start SH3D. **Tools** shows **GPU Photo…** and **Export Render Scene…** (screenshot).
2. **GPU Photo on your own home (AC-04-1).** Open one of your homes, **Tools → GPU Photo…**. Within a second or two
   the device line reads `NVIDIA GeForce RTX 3070 Ti · 8 GB · driver 621.01 · LuxCore 2.10.1 · OptiX`. Click
   **Tools → GPU Photo…** again: the same dialog comes to the front, no second one opens.
3. **Render, Stop, Render again, Save (AC-07-1, AC-08-1).** Pick Standard and click **Render**: “Exporting the
   home… m:ss”, “Loading the scene… m:ss”, then the preview with the progress bar, percent, elapsed time and samples
   (`n/64`, never above 64). Once the preview shows, click **Stop**: “Stopped after m:ss” within 2 s, and the last
   preview stays (a Stop while it still says “Loading the scene…” ends differently: step 8). Click **Render** again
   and let it finish (“Done in m:ss”). Then **Save…** once as PNG and once as JPEG through the file chooser; open
   both in Photos: they have the size shown in the dialog. Then hold one of the saved files open in **PowerShell**
   (put in your file's path):

   ```
   $f = [System.IO.File]::Open("C:\Users\Suhayb\Pictures\test.png", 'Open', 'Read', 'None')
   ```

   Save over that file from GPU Photo: expect a plain message “The image could not be saved to …”, no crash. Then
   release it with `$f.Close()`.
4. **3D view proportions.** With “keep 3D view proportions” ticked, change the width: the height follows the 3D
   view's shape. Drag the border between the plan and the 3D view: the height changes with it. Untick the box: the
   height can be typed.
5. **Use SH3D photo….** The button opens SH3D's own photo dialog (SunFlow).
6. **Edit while rendering (AC-05-3, screen recording).** Start recording the screen (Snipping Tool, Record). Render
   at High, and while it runs move a piece of furniture and a wall in the plan. SH3D stays responsive. The finished
   image shows the home as it was when you clicked Render. Stop the recording.
7. **Two homes open.** Open a second home (File → Open) and GPU Photo… in both windows. Render home A at Standard:
   home B's dialog shows “Rendering *A*…” and its Render button is disabled. When A finishes, B's Render is enabled.
8. **Stop or close while rendering.** Keep Task Manager open on **Details** to watch the renderer's `python.exe`
   (its PID and GPU use). Use a home that takes a while to load, such as Example7 (copied in step 11; it loads for
   about 20 s, Alps Hotel for about 48 s), and render at Standard.
   - **After the first preview:** close the home (File → Close). The dialog closes and the render stops cleanly: the
     same `python.exe` (same PID) stays, because one renderer serves the whole SH3D session, and its GPU use drops to
     0 within about 2 s.
   - **While it still says “Loading the scene… m:ss”:** open the home again, GPU Photo…, Render, and click **Stop**.
     The renderer cannot stop while it builds the scene, so the client kills it after TH-05 (2 s), by design: the
     status reads “Stopping…”, then about 2 s later “Stopped after m:ss” with “The renderer did not stop in time, so
     it was closed. The next render starts it again.”, and that `python.exe` disappears from Task Manager. Click
     **Render**: a new `python.exe` (another PID) starts and the render works. Closing the dialog or the home while
     it loads ends the same way, without the message (the dialog is gone).
   - Quit SH3D while a render runs: `python.exe` is gone within a few seconds.
9. **No usable GPU (AC-04-2, screenshots).** Close SH3D. In a new CMD window:

   ```
   set SUNROOM_RENDERER=C:\nowhere
   "C:\Program Files\Sweet Home 3D\SweetHome3D.exe"
   ```

   Open a home, GPU Photo…: the device line reads “No GPU renderer”; a red message says the GPU renderer cannot be
   used because `C:\nowhere` does not exist, says to restart Sweet Home 3D after installing the renderer (a renderer
   installed while SH3D runs is found only after a restart, ruling R-F4), and points to Use SH3D photo…; Render is
   disabled (screenshot). Close every SH3D window and that CMD window, and check in Task Manager that no
   `SweetHome3D.exe` is left: SH3D runs as one process, and a start while it still runs only opens a window in that
   process, which keeps its old variables (`vendor/.../SweetHome3D.java:400`). In another new CMD window:

   ```
   set SUNROOM_RENDERER
   set CUDA_VISIBLE_DEVICES=-1
   "C:\Program Files\Sweet Home 3D\SweetHome3D.exe"
   ```

   The first line must print “Environment variable SUNROOM_RENDERER not defined”.

   GPU Photo…: the device line reads `CPU (no CUDA GPU found (OpenCL only: NVIDIA GeForce RTX 3070 Ti): renders use
   the CPU) · LuxCore 2.10.1`, the button reads **Render on CPU**, and the message says that without a usable
   NVIDIA (CUDA) GPU the render runs on the CPU, which takes longer, and offers Use SH3D photo… (screenshot). A small
   Draft render on the CPU works but is slow. Close SH3D and the CMD window: the variables live only in that window.
10. **Export Render Scene….** Open Example7 or Alps Hotel (copied in step 11; their export takes about 3 s), run
    **Tools → Export Render Scene…**, pick a folder, and at once open the **Tools** menu again: **Export Render
    Scene…** is greyed out until the export ends. Then a message lists the package, in a new
    `<home>-<yyyyMMdd-HHmmss>` folder. Export again and pick `C:\Program Files` as the folder: one plain failure
    message, nothing created there, and the command is enabled again. That failure happens when the export thread
    creates the folder; neither the message for a failure before the export starts nor the deletion of the empty
    folder a failed export leaves is provoked here or by any test (Plan 3 backlog).
11. **Golden images side by side with SunFlow.** Copy the golden homes to your PC (CMD):

    ```
    mkdir "%USERPROFILE%\Documents\Sunroom golden"
    copy "\\wsl.localhost\Arch\home\suhayb\repos\sh3d\sh3d-gpu-starter\sh3d-gpu\golden\scenes\*.sh3d" "%USERPROFILE%\Documents\Sunroom golden\"
    ```

    Then, for each of the four gate homes in that folder (`SweetHome3DExample7.sh3d`, `Modern_Flat.sh3d`,
    `Small-flat-35mq.sh3d`, `AlpsHotel.sh3d`):

    1. **File → Open** the home. Leave the 3D view alone until both images are saved: both renders use the camera
       it shows. All four homes are stored with the Default lens.
    2. **Tools → GPU Photo…**: untick “keep 3D view proportions”, type 1024 and 768, pick **Standard**, **Render**
       (25–60 s; Alps Hotel loads longest). **Save…** as `<home>-gpu.png` in `Documents\Sunroom golden`.
    3. **Use SH3D photo…** (same dialog). In SH3D's photo dialog: drag **Quality** to **Best** (far right), tick
       **Apply proportions:** and pick **4:3**, type 1024 as the width (the height becomes 768), leave **Lens** on
       Default and leave Date, Time and **Add ceiling lights** as the home has them. **Create** (SunFlow on the
       CPU: 3–5 min each). **Save…** as `<home>-sunflow.png`.
    4. Close the home. These are copies, so saving it or not makes no difference.

    Then compare each pair: open both images and press Windows key + ← on one and Windows key + → on the other.
    The question is whether the GPU image is a fair first GPU image of its home. That means the framing matches
    SunFlow's, and every object SunFlow shows is there at the same place and size, with the right materials and
    textures. The lights, sun and sky must also sit where SunFlow has them.

    Expected differences, judged at the Phase 2 gate:
    - brightness and exposure (Phase 1 has no exposure control);
    - glass tint, shadow softness, and grain or white speckles in dim rooms;
    - in Modern Flat, SunFlow adds the home's ceiling lights and lights the recessed spots. Phase 1 renders those
      spots as matte, because mesh lights and the ceiling-light option are Phase 2.

    A no-go is anything wrong with the scene itself: objects missing, moved, stretched or the wrong size; wrong or
    misplaced textures; a black or washed-out image; a different framing.

    The automated renders of section 2 should look like your GPU images. Open them in CMD with
    `explorer "%LOCALAPPDATA%\Sunroom\gate\phase1-m5"`. Alps Hotel's framing can differ slightly, because SH3D
    re-fits the aerial view to the home when it opens the home (`vendor/.../HomeController3D.java:953`). The test read the
    file without a 3D view.
12. **Go / no-go.** Tell Claude “go” or “no-go”, with what you found. Claude records the decision in
    `docs/decisions.md`. A go lets the branch be merged into `main` (with your OK) and Phase 2 start.

## 5. Carried to Phase 2 and later

The full list, per task, is `docs/superpowers/plans/2026-11-17-phase1-plan3-backlog.md`. The main items:

- The GPU image's 1.0–1.3 px vertical offset (R-T8b), the first thing to fix: AC-05-2 has no margin until then.
- `done.times.render_s` and `firstSample_s` still include a cold kernel compile (R-T7d kept the fields).
- Out-of-core host memory: about 2.5 × the texture size in host RAM (AC-22-1, Phase 3).
- The TH-04 margin (0.12–0.23 s at 1024 × 768 Standard on the RTX 3070 Ti).
- Grid pattern and fireflies on small dim renders; speckles at Standard (Phase 2 look and firefly work).
- A stop while the scene loads, during the cold kernel compile or during denoising ends in the TH-05 kill (by design,
  now tested on Windows for loading: AC-07-1 row). Making loading stoppable, and a `denoising` status so the dialog
  can show “Finishing…” and disable Stop, are backlog items; a stop during the cold compile is not automated.
- Previews are decoded at full size and the final image is rescaled on every repaint: at 8k a preview is about
  200 MB of SH3D's 2 GB heap.
- A renderer missing when GPU Photo first opens is found only after an SH3D restart (ruling R-F4; the message says so).
- The Fisheye, Spherical and Depth of field lenses render as a pinhole. `done.notes` says so; the dialog does not yet.
  In step 2, Suhayb's fisheye camera made his home look stretched.
