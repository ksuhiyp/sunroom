# P3-2 Photos at points of view Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A new window, "GPU photos at points of view…", renders the home's ticked saved points of view one after
another through the GPU renderer and saves one image per view into a folder the user picks, as SH3D's Create photos at
points of view does.

**Architecture:** Plugin only (`plugin/`); the renderer does not change. GPU Photo's one-job steps (job folder, export,
render, previews, final image, prune) move out of `GpuPhotoController` into a shared `ui/JobRun`, and its renderer
texts into `ui/RenderTexts`, so GPU Photo and the batch run the same job path. A Swing-free `ui/PointsOfViewController`
runs a batch on one copy of the home, setting each view's camera on it, while holding the renderer's job slot for the
whole batch (`sidecar/RendererHold`). The size and proportions controls move out of `GpuPhotoDialog` into
`ui/PhotoSizeRow` so both windows share them. Job folders an open window still needs are held from the prune.

**Tech Stack:** Java 8 bytecode (`--release 8`, JDK 11 toolchain, Gradle on Temurin 21), Swing, SH3D 7.6.1 API
(`applicationMinimumVersion` 7.4), JUnit 5 (WSL headless `test`, Windows `windowsTest`).

**Spec:** `docs/superpowers/specs/2026-12-22-phase3-plan2-points-of-view-design.md` (approved 22 Dec 2026, commit
`08c6230`); parent `docs/superpowers/specs/2026-12-17-phase3-ship-locally-design.md` (R6). Backlog BL-082; UC-38,
AC-38-1 to AC-38-3 proposed in `docs/requirements/review.md` §15.

**Status:** written 22 Dec 2026 from the approved design; approved by Suhayb on 22 Dec 2026 ("yes"); executing. Execution: subagent-driven, on branch
`p3-2-points-of-view` in its own worktree; merge only on Suhayb's OK.

## Global Constraints

- Work on branch `p3-2-points-of-view` in its own worktree (memory: sh3d worktree setup); merge only on Suhayb's OK.
- Never edit `vendor/`; cite it as `vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/...:LINE` (`grep -a`: the
  sources are ISO-8859-1).
- Read and write SH3D model objects of the open home on the Swing event thread only. The batch's copy of the home
  (`HomeSnapshot`) belongs to the batch and is read and changed only on the worker.
- Java 8 API only; no new library.
- New Java files start with `// SPDX-License-Identifier: GPL-2.0-or-later` and `// Copyright (C) 2026 Suhayb. Part of
  Sunroom, a GPU photo renderer for Sweet Home 3D.`
- Every sentence a user sees comes from `plugin/src/main/resources/sh3dgpu/plugin/package.properties`: ASCII with
  `\uXXXX` escapes, MessageFormat patterns with no single quotes, figures passed as text, other programs' words last as
  "Details: …". Each reader lists its keys in a `LABEL_KEYS` that `PackagePropertiesTest` checks both ways. The wording
  is plain and short; record the final wording in `docs/decisions.md`.
- **The home:** a batch never changes the open home. Only a size or proportions change the user makes in the batch
  window is written, through `PhotoSettings`, as GPU Photo writes it. Opening the window writes nothing. Nothing saves
  the home file.
- No renderer change: `GpuPhotoController.MIN_RENDERER` stays `"0.11.2"`. No network use.
- Behaviour of GPU Photo is unchanged except: its shown job's folder is held from the prune (Task 1), and its busy line
  can name a batch (the owner text, Task 5). Every existing test of GPU Photo passes unchanged unless a task says why.
- Plugin version **0.6.0** (Task 10).
- Values: views in the home's order, all ticked at first; format `png` or `jpg` (JPEG at `client.jpegQuality`, 0.92);
  file name `<home> - <view>.<ext>` (`<view>.<ext>` for a home never saved); Custom minutes count per view;
  `client.keepJobs` 5 newest job folders kept, held ones not counted.
- Tests never write to the user's Sunroom folder: jobs to `sunroom.jobs` or a temp folder, settings to a temp root.
- Commands:
  - unit tests: `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew test --tests 'CLASS'`;
  - full build: `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew build`;
  - Windows tests: `plugin/tools/windows_test.sh --select CLASS` (they open windows on Suhayb's desktop; the GPU ones
    need `nvidia-smi` clear of other GPU users; if Suhayb is gaming or asks to pause, stop at once).
- Commit messages name the AC or BL ids they serve and end with the line
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. **A view name Windows cannot take as a file name.** Cases: `Kitchen?`, `a/b`, a control character, a home never
   saved with a view named `CON` or `nul`, a 300-character name. Expected: every image still saves under a readable
   name, none overwrites another. Pinned by Task 4's `eachForbiddenCharacterBecomesADash`,
   `aReservedDeviceNameGetsADash` and `aLongNameIsCut`.
2. **Another home's GPU Photo holds the renderer when Render… is pressed, or a batch holds it when GPU Photo renders.**
   Expected: the second is refused with a line naming the first; nothing is written to disk by the refused one. Pinned
   by Task 2's `aHeldSlotRefusesOtherOwnersBetweenJobs` and Task 5's `aBusyRendererRefusesTheBatchAndWritesNothing`.
3. **The home or the window closed mid-batch, including while the renderer does not honour Stop in time.** Expected:
   the batch ends, nothing more is saved, and the renderer's slot is free for GPU Photo afterwards. Pinned by Task 5's
   `closeDuringABatchStopsItAndFreesTheRenderer` and `aStopTimeoutEndsTheBatchAndFreesTheRenderer`.
4. **A batch of more views than `client.keepJobs` while GPU Photo shows a finished image of the same home.** Expected:
   GPU Photo's image can still be re-toned (its folder survives). Pinned by Task 1's
   `pruneKeepsAHeldFolderAndDoesNotCountIt` and Task 5's `sevenViewsLeaveAHeldFolderAlone`.
5. **The home's list of saved views changes while the window is open** (a view deleted, renamed or added in SH3D).
   Expected: the list follows while no batch runs; a ticked view no longer in the home is left out at Render…; a
   running batch is not affected. Pinned by Task 5's `aViewNoLongerInTheHomeIsLeftOut` and
   `editsToTheHomeDuringABatchDoNotReachIt`, and Task 7's `theListFollowsTheHome`.

---

### Task 1: Held job folders

**Files:**
- Modify: `plugin/src/main/java/sh3dgpu/sidecar/JobFolders.java`
- Modify: `plugin/src/main/java/sh3dgpu/ui/GpuPhotoController.java` (`keepToneFolder`, `forgetToneFolder`, `close`)
- Modify: `plugin/src/main/java/sh3dgpu/ui/SupportWindow.java` (the job it is pinned to)
- Test: `plugin/src/test/java/sh3dgpu/sidecar/JobFoldersTest.java`, `plugin/src/test/java/sh3dgpu/ui/GpuPhotoControllerTest.java`

**Interfaces:**
- Produces: `public static void JobFolders.hold(Object holder, Path folder)` (a holder holds at most one folder; a new
  one replaces its old; `folder` null releases), `public static void JobFolders.release(Object holder)`. `prune()`
  neither deletes nor counts a held folder. The holds are one static map for the SH3D session (every `JobFolders`
  instance shares them: GPU Photo and the batch each make their own), keyed by holder identity, folders compared as
  absolute normalized paths; thread-safe.

- [ ] **Step 1: Write the failing tests** in `JobFoldersTest`:
  - `pruneKeepsAHeldFolderAndDoesNotCountIt`: keep 5; create 7 marked folders; hold the oldest; prune → the held one
    and the 5 newest remain (6 folders).
  - `releaseLetsTheNextPruneDeleteIt`: as above, then `release(holder)`, prune → 5 remain, the old one gone.
  - `holdingAnotherFolderReleasesTheFirst`: hold A then B with one holder → a prune may delete A, never B.
  - `twoHoldersOfOneFolderKeepItUntilBothRelease`.
  - Each test releases its holders in `@AfterEach` (the map is static).
- [ ] **Step 2:** In `GpuPhotoControllerTest`, `theShownJobsFolderIsHeldUntilAnotherImageReplacesIt`: a finished job
  holds its folder (`JobFolders` prune with keep 0 leaves it); the next Render releases it; `close()` releases it.
- [ ] **Step 3: Run them to see them fail** (`./gradlew test --tests 'sh3dgpu.sidecar.JobFoldersTest' --tests
  'sh3dgpu.ui.GpuPhotoControllerTest'`).
- [ ] **Step 4: Implement.** `keepToneFolder` calls `JobFolders.hold(this, folder)`; `forgetToneFolder` and `close`
  call `JobFolders.release(this)`. `SupportWindow` holds the job it is pinned to (holder: the window) and releases it
  when it closes.
- [ ] **Step 5: Run the two test classes, then the whole `test` task; all pass.**
- [ ] **Step 6: Commit** — "P3-2: job folders an open window shows are held from the prune (design §5.5)".

### Task 2: Holding the renderer for a batch

**Files:**
- Create: `plugin/src/main/java/sh3dgpu/sidecar/RendererHold.java`
- Modify: `plugin/src/main/java/sh3dgpu/sidecar/Renderer.java`, `plugin/src/main/java/sh3dgpu/sidecar/RendererClient.java`
- Modify (implementations of `Renderer`): `plugin/src/test/java/sh3dgpu/ui/ScriptedRenderer.java`,
  `plugin/src/windowsTest/java/sh3dgpu/WinTestKit.java` (`SpyRenderer`),
  `plugin/src/windowsTest/java/sh3dgpu/ui/GpuPhotoDialogWinTest.java` (`NoRenderer`)
- Test: `plugin/src/test/java/sh3dgpu/sidecar/RendererClientTest.java`

**Interfaces:**
- Produces:
  ```java
  // Renderer
  /** Reserves the job slot for a series of jobs of one owner until released; busyOwner() is owner meanwhile. */
  RendererHold hold(String owner) throws RendererBusyException;

  public interface RendererHold {
    String owner();
    /** As Renderer.render, in the held slot: refused (busy, naming this owner) while this hold's previous job runs. */
    RenderHandle render(RenderRequest request, JobListener listener)
        throws RendererBusyException, RendererUnavailableException;
    /** Frees the slot, at once or, while a job of this hold runs, when it ends. Idempotent; never throws. */
    void release();
  }
  ```
- `Renderer.render(request, owner, listener)` throws `RendererBusyException(holdOwner)` while a hold exists;
  `hold` throws it while a job runs or another hold exists. Busy listeners run when a hold is taken and when it is
  freed, as for a job. A renderer that crashed during a held job is restarted by the hold's next `render`, as by
  `Renderer.render`. `ScriptedRenderer` records holds (`holds`, each with `released`) so Task 5's tests can assert them.

- [ ] **Step 1: Write the failing tests** in `RendererClientTest` (with its `FakeRenderer`):
  - `aHoldRendersJobsOneAfterAnother`: hold("Villa, points of view"), two jobs through it, both end `done`.
  - `aHeldSlotRefusesOtherOwnersBetweenJobs`: after the hold's first job ends and before its second,
    `render(request, "Other", listener)` throws `RendererBusyException` whose owner is the hold's.
  - `holdIsRefusedWhileAJobRuns` and `aSecondHoldIsRefused`.
  - `releaseFreesTheSlotAndTellsTheBusyListeners`: `busyOwner()` null after release; a busy listener ran on hold and
    on release.
  - `releaseDuringAJobFreesTheSlotWhenItEnds`.
  - `aHeldJobAfterACrashRestartsTheRenderer`: the fake exits during job 1; job 2 through the hold gets a new hello and
    ends `done`.
- [ ] **Step 2: Run them to see them fail.**
- [ ] **Step 3: Implement** in `RendererClient` beside its job slot (one lock, as the slot today); add `hold` to the
  three test `Renderer`s (`NoRenderer`'s hold renders nothing: its `render` throws `RendererUnavailableException`).
- [ ] **Step 4: Run `RendererClientTest`, then the whole `test` task, and compile `windowsTest`
  (`./gradlew compileWindowsTestJava`); all pass.**
- [ ] **Step 5: Commit** — "P3-2: a renderer hold keeps the job slot for a batch (BL-082, design §5.5)".

### Task 3: One job path for GPU Photo and the batch

GPU Photo's job steps move into `JobRun` and its renderer texts into `RenderTexts`, with **no change in behaviour**:
every existing `GpuPhotoControllerTest` test passes unchanged. This is the job path P3-3 will harden, so it exists
once.

**Files:**
- Create: `plugin/src/main/java/sh3dgpu/ui/JobRun.java`, `plugin/src/main/java/sh3dgpu/ui/RenderTexts.java`
- Modify: `plugin/src/main/java/sh3dgpu/ui/GpuPhotoController.java`
- Test: `plugin/src/test/java/sh3dgpu/ui/JobRunTest.java` (new), `GpuPhotoControllerTest` (unchanged)

**Interfaces:**
- Produces (package `sh3dgpu.ui`, package-private):
  ```java
  /** One render job off the event thread: folder, export, render sent, previews decoded, final image read, prune. */
  final class JobRun implements JobListener {
    interface Sender {   // Renderer.render with an owner, or RendererHold.render
      RenderHandle send(RenderRequest request, JobListener listener)
          throws RendererBusyException, RendererUnavailableException;
    }
    interface Events {   // every call on the ui executor, never after over()
      void exportFailed(Throwable failure);
      void notSent(boolean busy);            // busy: the slot was taken; else Stop came during the export
      void unavailable(Reason why);
      void sendFailed(Throwable failure);
      void sent(RenderHandle handle);
      void status(Status status);
      void preview(Frame frame, BufferedImage decoded);   // decoded null when the PNG could not be read
      void finished(JobOutcome outcome);                   // every end but a done that ran to its halt
      void finalRead(Done done, BufferedImage image, boolean linearThere);
    }
    JobRun(SceneExport export, JobFolders jobs, Executor ui, Executor worker, Sender sender, Events events);
    /** Submits the job to the worker: folder named after homeName, the export, then the render; false if refused. */
    boolean start(HomeSnapshot snapshot, ExportOptions options, String homeName);
    void requestStop();   // before the render is sent: none is sent; afterwards the caller stops the handle
    void over();          // previews are no longer decoded; later events are dropped
    Path folder();        // null until the worker made it
  }

  /** The texts both windows show of the renderer: from GPU_PHOTO.* keys. */
  final class RenderTexts {
    static final List<String> LABEL_KEYS;
    RenderTexts(ResourceBundle labels);
    String deviceLine(Hello hello);
    /** null when the renderer can render; else why not (failure, too old). */
    String unavailable(Hello hello, Throwable failure);
    String rendererError(RendererError error);
    String crashed();
    String stopTimeout();
    String why(Reason reason);
    String reason(Throwable failure);
    String exportFailed(Throwable failure);
    String text(String key, Object... arguments);
  }
  ```
- `JobRun` keeps today's rules: a prune after every end (and after a render that was not sent); a refused worker task
  never raises on the event or renderer thread (a refused render ends with `notSent`-style failure, a refused preview
  is dropped, a refused final read ends as unreadable); `final.png` read, and `final.npz` looked for when it cannot
  be.

- [ ] **Step 1: Write `JobRunTest`** (scripted renderer, a recording `Events`, direct executors):
  - `aStopDuringTheExportSendsNoRender`: `requestStop()` inside the fake export → `notSent(false)`, no render sent,
    the folder pruned.
  - `anExportFailureIsReportedAndNothingIsSent`.
  - `aBusySlotIsReportedAsNotSent`: `notSent(true)`.
  - `aDoneThatRanToItsHaltReadsTheFinalImage`: `finalRead` with the PNG's pixels, `linearThere` false.
  - `anUnreadableFinalImageLooksForTheLinearImage`: `finalRead(done, null, true)` when `final.npz` is there.
  - `noPreviewIsDecodedAfterOver`.
- [ ] **Step 2: Run it to see it fail.**
- [ ] **Step 3: Implement `JobRun` and `RenderTexts`; make `GpuPhotoController` use them** (its `Job` keeps the
  dialog's state and implements `Events`; `runJob`, `decodeFrame`, `loadFinal`, `read`, `rendererErrorText`,
  `deviceLine`'s text and the hello's checks move). `GpuPhotoController.LABEL_KEYS` still lists every key it reads.
- [ ] **Step 4: Run `JobRunTest`, `GpuPhotoControllerTest` and `PackagePropertiesTest`, then the whole `build`; all
  pass, `GpuPhotoControllerTest` unchanged.**
- [ ] **Step 5: Commit** — "P3-2: GPU Photo's job steps and renderer texts in JobRun and RenderTexts, shared with the
  batch (design §9)".

### Task 4: The batch's file names

**Files:**
- Create: `plugin/src/main/java/sh3dgpu/ui/ViewFiles.java`
- Test: `plugin/src/test/java/sh3dgpu/ui/ViewFilesTest.java`

**Interfaces:**
- Produces (package-private):
  ```java
  final class ViewFiles {
    static final int MAX_BASE = 200;   // characters before " (n)" and the extension (plan ruling: Windows allows 255)
    /** One file name per view, in order: "<home> - <view>.<ext>", or "<view>.<ext>" when homeName is null. */
    static List<String> names(String homeName, List<String> viewNames, String format);   // format "png" or "jpg"
    /** The names of names that exist as files in folder, in order. */
    static List<String> existing(Path folder, List<String> names);
  }
  ```
- Rules, in order (design §5.3): join; `/`, `\`, `:`, `;`, `File.pathSeparatorChar`, `File.separatorChar` (SH3D's,
  `swing/PhotosPanel.java:583`) and `* ? " < > |` and every char below U+0020 and U+007F become `-`; a base that is a
  Windows device name (`CON`, `PRN`, `AUX`, `NUL`, `COM1`–`COM9`, `LPT1`–`LPT9`, any case) gets `-` appended; a base
  longer than `MAX_BASE` is cut to it; then a name equal to an earlier one ignoring case (`Locale.ROOT`) gets ` (2)`,
  ` (3)`… (the first free number); then `.png` or `.jpg`.

- [ ] **Step 1: Write the failing tests:**
  - `namesFollowSh3dsPattern`: `names("Villa", ["Kitchen"], "png")` → `["Villa - Kitchen.png"]`.
  - `aHomeNeverSavedGivesTheViewNameAlone`: `names(null, ["Kitchen"], "jpg")` → `["Kitchen.jpg"]`.
  - `eachForbiddenCharacterBecomesADash`: view `a/b\c:d;e*f?g"h<i>j|k` + `\u0001` + `l` →
    `"Villa - a-b-c-d-e-f-g-h-i-j-k-l.png"`.
  - `aReservedDeviceNameGetsADash`: `names(null, ["con", "Kitchen"], "png")` → `["con-.png", "Kitchen.png"]`.
  - `namesEqualIgnoringCaseGetNumbered`: `["Kitchen", "kitchen", "KITCHEN"]` → `"Villa - Kitchen.png"`,
    `"Villa - kitchen (2).png"`, `"Villa - KITCHEN (3).png"`.
  - `aNameThatCleansToAnotherGetsNumbered`: `["a/b", "a-b"]` → `"Villa - a-b.png"`, `"Villa - a-b (2).png"`.
  - `aLongNameIsCut`: a 300-character view → base of 200 characters, then `.png`.
  - `existingListsOnlyFilesThatAreThere` (a temp folder with one of two names).
- [ ] **Step 2: Run to see them fail. Step 3: Implement. Step 4: Run; all pass.**
- [ ] **Step 5: Commit** — "P3-2: file names of the batch's images, as SH3D names them, safe on Windows (design
  §5.3)".

### Task 5: The batch controller

**Files:**
- Create: `plugin/src/main/java/sh3dgpu/ui/PointsOfViewController.java`, `ui/BatchSettings.java`, `ui/BatchState.java`,
  `ui/PointsOfViewView.java`, `ui/ImageWriter.java`
- Modify: `plugin/src/main/resources/sh3dgpu/plugin/package.properties`,
  `plugin/src/test/java/sh3dgpu/plugin/PackagePropertiesTest.java`
- Test: `plugin/src/test/java/sh3dgpu/ui/PointsOfViewControllerTest.java`

**Interfaces:**
- Consumes: `JobRun`, `RenderTexts` (Task 3), `ViewFiles` (Task 4), `Renderer.hold` (Task 2), `JobFolders.hold`
  (Task 1), `HomeSnapshot.take`, `PhotoSize.rendered`, `ExportOptions`.
- Produces:
  ```java
  public interface ImageWriter {   // ImageSaver::save in SH3D (with the config bound), a fake in tests
    void write(BufferedImage image, Path target, boolean panorama) throws IOException;
  }
  public interface PointsOfViewView { void show(BatchState state); }   // on ui, never after close
  public final class BatchSettings {   // immutable
    public BatchSettings(List<Camera> views, int width, int height, String preset, int customMinutes,
                         boolean ceilingLights, double exposureEv, String format);   // views: the home's own cameras
    // getters of the same names
  }
  public final class BatchState {   // immutable; getters of these names
    String deviceLine(); boolean renderEnabled(); boolean stopEnabled(); boolean running();
    String statusLine(); int progress(); String elapsed(); String samples(); BufferedImage image();
    String message(); boolean error(); Path folder();   // folder: the last batch's, for Open folder; null before
  }
  public final class PointsOfViewController {
    public static final List<String> LABEL_KEYS;
    public PointsOfViewController(Home home, String applicationVersion, String pluginVersion, Renderer renderer,
        SceneExport export, JobFolders jobs, Executor ui, Executor worker, LongSupplier nanoClock,
        ExportConfig config, ResourceBundle labels, ImageWriter writer, PointsOfViewView view);
    public void open();                                  // hello, busy listener, first state
    public void render(BatchSettings settings, Path folder);   // ui thread
    public void stop();
    public void tick();                                  // the elapsed clock, as GPU Photo's
    public void close();                                 // stops a batch; nothing shown afterwards
    public static String owner(ResourceBundle labels, String homeName);   // POINTS_OF_VIEW.owner
  }
  ```
- Behaviour (design §5.3, §5.4): `render` takes one `HomeSnapshot` on the ui thread, maps the ticked cameras to the
  copy's stored cameras by their index in `home.getStoredCameras()` (a ticked camera no longer in the home is left
  out; none left → nothing happens), builds the file names (`ViewFiles`), takes `renderer.hold(owner(...))` (busy →
  the busy line, nothing written, no folder made), then per view on the worker: `copy.setCamera(view)`, size
  `PhotoSize.rendered(view.getLens(), width, height, config)`, one `JobRun` through the hold; on `finalRead` with an
  image: `writer.write(image, folder.resolve(name), lens == SPHERICAL)` on the worker, then the next view. A view
  that fails (export failure, renderer error, crash, unreadable final image) is skipped with its reason; a renderer
  that cannot be started ends the batch, naming the views not rendered; a write failure ends the batch; Stop stops
  the running job and ends the batch without saving its image; a stop timeout ends it too. The hold is released at
  every end. The batch uses the settings' `exposureEv` (the window stores it in `ExposureMemory`, Task 7). Elapsed and
  progress as GPU Photo's; the status line names "View N of M: <view>" and the job's phase.
- Keys (wording is the builder's; record it): `POINTS_OF_VIEW.owner` (`{0}, points of view`: GPU Photo's busy line
  becomes "Rendering Villa, points of view…"), `.view`, `.saved`, `.stopped`, `.viewFailed`, `.saveFailed`,
  `.notRendered`, `.noViews`, plus the shared `GPU_PHOTO.*` texts through `RenderTexts`.

- [ ] **Step 1: Write the failing tests** (`ScriptedRenderer`, a fake `SceneExport` recording each export's
  `snapshot.home().getCamera()` name, time and lens and its `ExportOptions`, a fake `ImageWriter`, direct
  executors; a home with saved views `Kitchen`, `Living room` (another time) and `Garden` (Spherical), home name
  `Villa`):
  - `aBatchRendersEachViewInOrderAndSavesEachImage` (AC-38-1): three jobs in order; exported cameras' names
    `[Kitchen, Living room, Garden]` with each view's own time and lens; writes to `Villa - Kitchen.png`,
    `Villa - Living room.png`, `Villa - Garden.png`, panorama only for Garden; the end message says 3 of 3 saved.
  - `eachViewsPackageCarriesTheBatchSettings`: 1024 × 768 asked → `ExportOptions` 1024 × 768, 1024 × 768,
    1024 × 512; preset, minutes, ceiling lights and exposure as asked.
  - `theRendererIsHeldFromTheFirstViewToTheEnd`: one hold, owner `owner(labels, "Villa")`, released after the third.
  - `aFailedViewIsSkippedAndNamedAtTheEnd` (AC-38-3): view 2 ends with an `out-of-memory` error → views 1 and 3 saved;
    the message names `Living room` with GPU Photo's out-of-memory text.
  - `aCrashedViewIsSkippedAndTheNextOneRenders`.
  - `aRendererThatCannotStartEndsTheBatch`: `unavailableOnRender` from view 2 → no third job; the message names
    `Living room` and `Garden` as not rendered.
  - `aSaveFailureEndsTheBatch`: the writer throws on view 2 → no third job; the message names view 2 and the reason.
  - `stopDuringTheSecondViewSavesTheFirstOnly` (AC-38-3): the handle got `stop()`; a stopped `done` writes nothing;
    no third job; the message says 1 of 3 saved; the hold is released.
  - `aStopTimeoutEndsTheBatchAndFreesTheRenderer`.
  - `closeDuringABatchStopsItAndFreesTheRenderer`: after `close()` the hold is released once the job ends, and
    nothing is shown.
  - `aBusyRendererRefusesTheBatchAndWritesNothing`: `takeFor("Other")` before Render… → no hold, no export, no
    folder, the state's busy line names `Other`; Render is enabled again when it is freed.
  - `editsToTheHomeDuringABatchDoNotReachIt`: after Render…, change `Garden`'s time on the open home → the exported
    Garden has the old time.
  - `theOpenHomeIsNotChanged`: the home's camera and stored cameras are the same objects with the same values after a
    batch; no home property change event fired.
  - `aViewNoLongerInTheHomeIsLeftOut`: a ticked camera removed from the home before Render… is not rendered.
  - `sevenViewsLeaveAHeldFolderAlone`: a folder held by another holder survives a seven-view batch with keep 5.
  - `anOutOfMemoryErrorTakingTheCopyIsAMessage`: a home whose `clone()` throws `OutOfMemoryError` → a message, no
    throw from `render`.
- [ ] **Step 2: Run to see them fail.**
- [ ] **Step 3: Implement**; add the keys; add `PointsOfViewController` to both checks of `PackagePropertiesTest`.
- [ ] **Step 4: Run `PointsOfViewControllerTest`, `PackagePropertiesTest`, then the whole `test` task; all pass.**
- [ ] **Step 5: Commit** — "P3-2: the batch controller, each view on one copy of the home through the held renderer
  (BL-082, AC-38-1, AC-38-3)".

### Task 6: The size and proportions controls, shared

`GpuPhotoDialog`'s width, height and Proportions controls, with their home listeners and writes, move into one
Swing class used by both windows, with **no change in GPU Photo's behaviour**.

**Files:**
- Create: `plugin/src/main/java/sh3dgpu/ui/PhotoSizeRow.java`
- Modify: `plugin/src/main/java/sh3dgpu/ui/GpuPhotoDialog.java`
- Test: `plugin/src/windowsTest/java/sh3dgpu/ui/GpuPhotoDialogWinTest.java` (unchanged; it is the gate)

**Interfaces:**
- Produces (package-private):
  ```java
  final class PhotoSizeRow {
    PhotoSizeRow(Home home, Component view3D, ResourceBundle labels);   // view3D may be null
    JSpinner widthSpinner(); JSpinner heightSpinner(); JComboBox<AspectRatio> proportionsList();
    int width(); int height(); AspectRatio proportions();
    void setProportionsEnabled(boolean enabled);   // GPU Photo: off for a Fisheye or Spherical lens
    void setEnabled(boolean enabled);               // the batch: locked while it runs
    void onChange(Runnable listener);               // after each user change (GPU Photo updates its lens size)
    void showHomeSettings();                         // reads the home, writes nothing
    void close();                                    // removes every listener it added
  }
  ```
- It owns: the photo width, height and proportions listeners on `HomeEnvironment`, the 3D view's resize listener,
  `PhotoSettings.writeSize`/`writeProportions` on the user's changes, and its own quiet and writing-to-home flags.
  `GpuPhotoDialog` keeps date and time, the lens, and its camera listeners.

- [ ] **Step 1: Move the code; `GpuPhotoDialog` builds one `PhotoSizeRow` and lays out its three controls where they
  are today.**
- [ ] **Step 2: Run `./gradlew build` (headless compile and unit tests) and `plugin/tools/windows_test.sh --select
  GpuPhotoDialogWinTest`; both pass with the test unchanged.**
- [ ] **Step 3: Commit** — "P3-2: GPU Photo's size and proportions controls in PhotoSizeRow, for the batch window
  too".

### Task 7: The batch window

**Files:**
- Create: `plugin/src/main/java/sh3dgpu/ui/PointsOfViewDialog.java`
- Modify: `plugin/src/main/java/sh3dgpu/ui/QualityMemory.java`, `package.properties`, `PackagePropertiesTest`
- Test: `plugin/src/test/java/sh3dgpu/ui/QualityMemoryTest.java`,
  `plugin/src/windowsTest/java/sh3dgpu/ui/PointsOfViewDialogWinTest.java` (new)

**Interfaces:**
- Consumes: `PointsOfViewController`, `BatchSettings`, `BatchState`, `PointsOfViewView` (Task 5); `PhotoSizeRow`
  (Task 6); `ViewFiles` (Task 4); `ExposureMemory`; `PreviewPanel`.
- Produces:
  ```java
  public final class PointsOfViewDialog extends JDialog implements PointsOfViewView {
    public static final List<String> LABEL_KEYS;
    public PointsOfViewDialog(Window owner, Home home, HomeController homeController, ExportConfig config,
                              ResourceBundle labels, QualityMemory quality);
    public void attach(PointsOfViewController controller);
    public void close();   // stops a batch, removes listeners, disposes
    // package-private accessors for the Windows test: viewList(), tickedViews(), widthSpinner(), qualityButton(p),
    // minutesSpinner(), ceilingLightsBox(), formatList(), brightnessSlider(), fisheyeLine(), renderButton(),
    // stopButton(), openFolderButton(), statusText(), messageText()
  }
  // QualityMemory
  public static final String DEFAULT_FORMAT = "png";
  public String format();
  public void rememberFormat(String format);   // "png" or "jpg"; anything else leaves it; never throws
  ```
- The layout and rules of design §5.2: device line; the views with tick boxes (all ticked at first, the home's order;
  space toggles a view); the Fisheye line when a ticked view is a Fisheye; `PhotoSizeRow` (its proportions never
  disabled here); Draft, Standard, High, Custom with "min per view" and Ceiling lights (starting from the home's ceiling
  light colour, as GPU Photo); Format (PNG, JPEG); Brightness −3 to +3 EV in thirds and Auto, starting at
  `ExposureMemory.get(home)` and stored with `ExposureMemory.put` on each move; the preview; the status, progress and
  message; Render…, Stop, Open folder, Close. Not modal, placed and closed as `GpuPhotoDialog` is (Escape, the
  window's close box, the home's window closing); a `Timer` calls `controller.tick()` each second, as
  `GpuPhotoDialog`'s does. While a batch runs every setting is locked. The list follows
  `Home.Property.STORED_CAMERAS` while no batch runs (ticks kept by camera identity; a new view ticked).
- **Render…:** a `JFileChooser` in `DIRECTORIES_ONLY` mode, starting in the folder chosen last in this session, else
  the home file's folder, else `user.home`; then `ViewFiles.existing` → one `JOptionPane` yes/no question naming the
  folder; No returns; then `quality.remember(preset, minutes)`, `quality.rememberFormat(format)` and
  `controller.render(...)`.
- **Open folder:** `Desktop.getDesktop().open(folder)`; on failure (or no `Desktop`), the message says so with the
  path.

- [ ] **Step 1: Write the failing unit tests** in `QualityMemoryTest`: `theFormatIsRememberedAcrossInstances`,
  `aBadFormatLeavesTheOldOne` (`"gif"`), `aFileWithoutTheFormatGivesPng`.
- [ ] **Step 2: Write `PointsOfViewDialogWinTest`** (a `SpyRenderer` or `NoRenderer`, never the user's settings):
  - `itOpensWithEveryViewTicked`;
  - `untickingEveryViewTurnsRenderOff`;
  - `aTickedFisheyeShowsTheLine`;
  - `aSizeChangeIsWrittenIntoTheHome` and `openingWritesNothing` (no property change event on the home);
  - `everySettingIsLockedWhileABatchRuns` (drive `show(...)` with a running state);
  - `theListFollowsTheHome` (a view added, one removed, while no batch runs).
- [ ] **Step 3: Run them to see them fail. Step 4: Implement. Step 5: Run `QualityMemoryTest`,
  `PackagePropertiesTest`, the `build`, and `windows_test.sh --select PointsOfViewDialogWinTest`; all pass.**
- [ ] **Step 6: Commit** — "P3-2: the GPU photos at points of view window (BL-082, design §5.2)".

### Task 8: The menu entries

**Files:**
- Create: `plugin/src/main/java/sh3dgpu/plugin/PointsOfViewAction.java`
- Modify: `plugin/src/main/java/sh3dgpu/plugin/GpuRenderPlugin.java`, `plugin/ViewPopupEntry.java`,
  `package.properties`, `PackagePropertiesTest`
- Test: `plugin/src/test/java/sh3dgpu/plugin/ViewPopupEntryTest.java`,
  `plugin/src/windowsTest/java/sh3dgpu/plugin/ViewPopupEntryWinTest.java`,
  `plugin/src/integrationTest/java/sh3dgpu/plugin/PluginLoadingIT.java`

**Interfaces:**
- Produces: `PointsOfViewAction extends PluginAction` (prefix `POINTS_OF_VIEW`, menu `Tools`, `NAME` "GPU photos at
  points of view…"), enabled exactly while `home.getStoredCameras()` is not empty (a `Home.Property.STORED_CAMERAS`
  listener, as `viewcontroller/HomeController.java:322`), one window per home (`execute` brings an open one to the
  front, as `GpuPhotoAction`), `void closeWindow()`. Built like `GpuPhotoAction.open` (the session's
  `RendererClient`, `SceneExporter::export`, a `JobFolders` from `SunroomFolders.jobsRoot`, `EventQueue::invokeLater`,
  the shared worker, `ImageSaver::save` with the config bound).
- `GpuRenderPlugin.getActions()` returns `{gpuPhoto, pointsOfView, export}`; `destroy()` closes both windows;
  `ViewPopupEntry.installLater(homeController, gpuPhoto, pointsOfView)`.
- `ViewPopupEntry.install(JPopupMenu menu, Action exportToObj, List<PluginAction> actions)`: the items in that order
  then one separator, directly above Export to OBJ (or a separator and the items at the end); each item marked with
  its own client property value; a second install adds nothing. A disabled item is hidden by SH3D's own
  `hideDisabledMenuItems` when the popup opens.

- [ ] **Step 1: Write the failing tests:** `ViewPopupEntryTest`: `bothItemsGoAboveExportToObjInOrder`,
  `aSecondInstallAddsNothing`, and the existing tests adapted to the list; `PluginLoadingIT`: the plugin's actions
  include `POINTS_OF_VIEW` in Tools; `ViewPopupEntryWinTest`: the item is hidden on a home with no saved views and
  shown after one is stored.
- [ ] **Step 2: Run to see them fail. Step 3: Implement. Step 4: Run the `build` (unit and integration) and
  `windows_test.sh --select ViewPopupEntryWinTest`; all pass.**
- [ ] **Step 5: Commit** — "P3-2: GPU photos at points of view… in Tools and the 3D view's right-click menu (BL-082,
  design §5.1)".

### Task 9: The batch on the GPU

**Files:**
- Create: `plugin/src/windowsTest/java/sh3dgpu/ui/PointsOfViewWinTest.java` (tagged `slow`)

**Interfaces:**
- Consumes: `PointsOfViewController` with the real `RendererClient` (`WinTestKit.newClient()`),
  `SceneExporter::export`, `ImageSaver::save`, `JobFolders` under `sunroom.jobs`; `WinTestKit.readGolden("example7")`.

- [ ] **Step 1: Write the test.** Example7 with four saved views set in code from its own camera: `A` and `B`
  (Default, the same time, two directions), `C` (another time), `D` (Spherical, `C`'s time); Draft, 1024 × 768, PNG,
  into `sunroom.out/points-of-view/`. Assert (AC-38-1, AC-38-2): four files named `SweetHome3DExample7 - A.png` …
  (the home's own name), each read back at 1024 × 768 (D at 1024 × 512) and not black; D carries the GPano tags; the
  jobs' `done` say `sceneReused` false, true, false, true; B's and D's start → first preview within
  `CONFIG.tunable("checks.reRenderFirstPreviewMax_s")` (10 s; TH-34 is not in `config/thresholds.json` yet), as
  `GoldenRenderWinTest` reads it; the open home unchanged. Write the figures to `sunroom.out/points-of-view.json`.
- [ ] **Step 2: Run** `plugin/tools/windows_test.sh --select PointsOfViewWinTest` (renderer 0.12.0 installed; check
  `nvidia-smi` first). Expected: exit 0. Copy `points-of-view.json` to `docs/audit/p3-2-points-of-view.json`.
- [ ] **Step 3: Commit** — "P3-2: the batch on the GPU: Example7's four views saved, the scene reused where it is the
  same (AC-38-1, AC-38-2)".

### Task 10: Records

**Files:**
- Modify: `plugin/build.gradle.kts` (version `0.6.0`), `plugin/tools/gate_check.py` (`PLUGIN_VERSION`) and its test,
  `CLAUDE.md`, `docs/decisions.md`, `docs/phase3-log.md`, `docs/superpowers/specs/2026-12-17-phase3-ship-locally-design.md`
  (R6), `docs/backlog.html`

- [ ] **Step 1:** Version 0.6.0 in `build.gradle.kts` and `gate_check.py`; run `render-core/.venv/bin/pytest -q
  plugin/tools/test_gate_check.py`; passes.
- [ ] **Step 2:** `CLAUDE.md`: the plugin version and install rows (`Sunroom-0.6.0.sh3p`); the GPU Photo row gains the
  batch window (where it opens, what it saves, the file names, the busy line, the held folders); the Windows tests row
  names `PointsOfViewWinTest` (slow) and `PointsOfViewDialogWinTest`.
- [ ] **Step 3:** `docs/decisions.md` rows: the file-name rules and `MAX_BASE` 200, the renderer hold, the held
  folders, `JobRun` and `PhotoSizeRow`, the final wording.
- [ ] **Step 4:** `docs/phase3-log.md`: "P3-2" with Task 9's figures, and "Suhayb's checklist (P3-2)" (design §6),
  click by click in Windows terms, with the install step for `Sunroom-0.6.0.sh3p` from main's path.
- [ ] **Step 5:** Phase 3 design R6: "the scene is loaded once for the views that share a scene" (design §5.3).
- [ ] **Step 6:** Backlog: new items for anything found and not done; run `python3 docs/tools/check_pages.py` →
  `pages: ok`.
- [ ] **Step 7:** `./gradlew build` → `Sunroom-0.6.0.sh3p`, all tests pass.
- [ ] **Step 8: Commit** — "P3-2: plugin 0.6.0; records (BL-082)".
