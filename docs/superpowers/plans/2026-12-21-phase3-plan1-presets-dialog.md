# P3-1 Presets and the dialog Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** GPU Photo gains:
- Draft, Standard and High, plus a Custom time budget in minutes;
- its own proportions and date and time controls, written into the home as Create photo writes them;
- a right-click entry in the 3D view;
- a Support file… zip;
- every user-visible sentence in `package.properties`;
- the presets timed and High benchmarked against SunFlow.

**Architecture:** Plugin only (Java, `plugin/`); the renderer does not change. Custom reuses the protocol's existing
path: with no `preset` in the render message, the halts come from the package's `quality` block. Create photo's rules
are copied into one Swing-free class (`ui/PhotoSettings`) with vendor line citations, and the dialog calls it. The
support zip is built by a Swing-free class (`support/SupportFile`) and shown by a small window. Renderer-unavailable
reasons become keyed values (`sidecar/Reason`).

**Tech Stack:** Java 8 bytecode (`--release 8`, JDK 11 toolchain, Gradle on Temurin 21), Swing, SH3D 7.6.1 API
(`applicationMinimumVersion` 7.4), JUnit 5 (WSL headless `test`, Windows `windowsTest`).

**Spec:** `docs/superpowers/specs/2026-12-21-phase3-plan1-presets-dialog-design.md` (approved 21 Dec 2026, commit
`0c86c49`); parent `docs/superpowers/specs/2026-12-17-phase3-ship-locally-design.md` (R3, R7).

**Status:** written 21 Dec 2026 from the approved design; approved by Suhayb on 21 Dec 2026 ("yes"); executing. Execution: subagent-driven, on branch `p3-1-presets-dialog` in its own worktree; merge only on Suhayb's OK.

## Global Constraints

- Work on branch `p3-1-presets-dialog` in its own worktree (memory: sh3d worktree setup); merge only on Suhayb's OK.
- Never edit `vendor/`; cite it as `vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/...:LINE` (`grep -a`: the
  sources are ISO-8859-1).
- Read and write SH3D model objects on the Swing event thread only; heavy work (zip, `nvidia-smi`) off it.
- Java 8 API only; no new library.
- New Java files start with `// SPDX-License-Identifier: GPL-2.0-or-later` and `// Copyright (C) 2026 Suhayb. Part of
  Sunroom, a GPU photo renderer for Sweet Home 3D.`
- `package.properties` stays ASCII with `\uXXXX` escapes, and its values are MessageFormat patterns with no single
  quotes. The wording is plain and short; record the final wording in `docs/decisions.md`.
- **The home:**
  - GPU Photo never saves the home file.
  - It writes into the home only what the user changed in it: width, height, proportions, and the current camera's
    time. It never writes quality or Ceiling lights.
  - Opening the dialog writes nothing.
- No renderer change: `GpuPhotoController.MIN_RENDERER` stays `"0.11.2"`. No network use.
- Tests never write to the user's Sunroom folder: jobs go to `sunroom.jobs` or a temp folder, and settings and logs
  to a temp root.
- Custom: `ExportOptions.CUSTOM = "custom"`, minutes 1 to 120, default 20, `haltSamples` null, `haltTime_s` =
  minutes × 60, `maxPathDepth` = `presets.high.maxPathDepth`.
- Default quality `"standard"`. The memory file is `<Sunroom root>/gpu-photo.properties`.
- Support zip name `sunroom-support-<yyyyMMdd-HHmmss>.zip`; log tails 5 MiB (5 × 1024 × 1024 bytes); `nvidia-smi`
  timeout 10 s; the user's home folder becomes `~`.
- Commands:
  - unit tests: `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew test --tests 'CLASS'`;
  - full build: `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew build`;
  - Windows tests: `plugin/tools/windows_test.sh --select CLASS`.
- Commit messages name the AC or BL ids they serve and end with the line
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. **A hand-edited or corrupt `gpu-photo.properties`.** Examples: `quality=ultra`, `customMinutes=abc`, `0`, `999`, an
   empty file, a directory in its place. Expected: the dialog opens on the defaults and nothing throws. Pinned by
   Task 2's `aCorruptFileGivesTheDefaults` and `aFileThatCannotBeWrittenIsNotAnError`.
2. **Opening GPU Photo and rendering on an unchanged home.** Expected: no home or camera property changes and no
   unsaved-changes mark. Pinned by Task 4's `openingAndRenderingChangeNothingInTheHome`.
3. **The user's folder in every spelling.** Logs and package JSON carry it as `C:\Users\Name`, `c:/users/name` and
   JSON's `C:\\Users\\Name`. Expected: each becomes `~` in the zip. Pinned by Task 8's `theUsersFolderBecomesATilde`.
4. **A fresh machine:** no Sunroom folders, no renderer, no jobs, no `nvidia-smi`. Expected: Support file… still writes
   a zip that names what is missing. Pinned by Task 8's `aFreshMachineStillGetsAZip`.
5. **A 3D view whose menu is not laid out as SH3D 7.6.1's.** Cases: no popup menu, or no Export to OBJ item. Expected:
   GPU Photo… is appended or skipped quietly, and Tools → GPU Photo… still works. Pinned by Task 5's
   `appendsAtTheEndWhenExportToObjIsMissing` and `aViewWithoutAPopupMenuIsNotAnError`.

---

### Task 1: Custom quality in the package and the request

**Files:**
- Modify: `plugin/src/main/java/sh3dgpu/exporter/ExportOptions.java:17-80` (constants, constructors, accessors)
- Modify: `plugin/src/main/java/sh3dgpu/exporter/RenderJsonWriter.java:195-204` (`quality`)
- Modify: `plugin/src/main/java/sh3dgpu/ui/GpuPhotoController.java:250-270, 391-393` (`render`, the request)
- Test: `plugin/src/test/java/sh3dgpu/exporter/RenderJsonWriterTest.java`, `plugin/src/test/java/sh3dgpu/ui/GpuPhotoControllerTest.java`

**Interfaces:**
- Produces:
  - `ExportOptions.CUSTOM` (`"custom"`), `ExportOptions.MIN_CUSTOM_MINUTES` (1), `ExportOptions.MAX_CUSTOM_MINUTES` (120).
  - A new constructor `ExportOptions(int width, int height, String preset, int customMinutes, String device, boolean
    denoise, double exposureEv, boolean ceilingLights, String applicationVersion, String pluginVersion, Instant
    exportedAt, String homeName)`. The existing 11-argument constructor delegates with `customMinutes` 0.
  - `int customMinutes()` (0 for a preset) and `String requestPreset()` (the preset, or null for Custom).
  - `GpuPhotoController.render(int width, int height, String preset, int customMinutes, boolean ceilingLights)`. The
    existing 4-argument `render` delegates with 0.

- [ ] **Step 1: Write the failing tests**

In `RenderJsonWriterTest` (tag `AC-21-1`):
```java
@Test @Tag("AC-21-1")
void customQualityIsATimeBudgetAtHighsDepth() {
  ExportOptions custom = new ExportOptions(64, 48, ExportOptions.CUSTOM, 20, "auto", true, 0, false, "7.6.1",
      "0.5.0", EXPORTED_AT, null);
  Map<String, Object> quality = /* the written document's "quality" object, as the other tests read it */;
  assertEquals("custom", quality.get("preset"));
  assertNull(quality.get("haltSamples"));
  assertTrue(quality.containsKey("haltSamples"));            // written as JSON null, the schema needs the key
  assertEquals(1200.0, ((Number) quality.get("haltTime_s")).doubleValue());
  assertEquals((int) Math.round(CONFIG.tunable("presets.high.maxPathDepth")), quality.get("maxPathDepth"));
  assertNull(custom.requestPreset());
}

@Test
void customMinutesOutsideOneTo120OrOnAPresetAreRefused() {
  assertThrows(IllegalArgumentException.class, () -> options(ExportOptions.CUSTOM, 0));
  assertThrows(IllegalArgumentException.class, () -> options(ExportOptions.CUSTOM, 121));
  assertThrows(IllegalArgumentException.class, () -> options("standard", 5));
  assertEquals(1, options(ExportOptions.CUSTOM, 1).customMinutes());
  assertEquals(120, options(ExportOptions.CUSTOM, 120).customMinutes());
  assertEquals("high", options("high", 0).requestPreset());
}
```
- Add `aCustomPackageIsSchemaValid`. It writes a Custom package into `sunroom.testPackages/custom-quality/` the way
  the `json-only` test does (`RenderJsonWriterTest.java:233`), so `validateTestPackages` checks it against the schema.
- The existing assertion at `RenderJsonWriterTest.java:574` (11-argument `"custom"` throws) stays true.

In `GpuPhotoControllerTest`:
```java
@Test @Tag("AC-21-1")
void aCustomRenderSendsNoPresetAndItsTimeInThePackage() {
  // open as the other render tests do, then:
  onEdt(() -> controller.render(320, 240, ExportOptions.CUSTOM, 20, false));
  ScriptedRenderer.Sent sent = /* the scripted renderer's last request */;
  assertNull(sent.request.preset());
  // read the exported JSON in sent.request.job(): quality.haltTime_s == 1200.0, quality.haltSamples is null
}

@Test
void withNoSampleTargetTheSamplesFigureIsTheCountAlone() {
  // a frame with samples 24, target 0  ->  the shown state's samples() equals "24"
}
```

- [ ] **Step 2: Run them and see them fail**

Run: `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew test --tests 'sh3dgpu.exporter.RenderJsonWriterTest' --tests 'sh3dgpu.ui.GpuPhotoControllerTest'`
Expected: compile errors (`CUSTOM`, the 12-argument constructor and the 5-argument `render` do not exist).

- [ ] **Step 3: Implement**

- **`ExportOptions` validation:** a preset in `PRESETS` must have `customMinutes` 0; `CUSTOM` must have 1 to 120;
  anything else throws `IllegalArgumentException`.
- **`RenderJsonWriter.quality`:** for Custom, write `preset` `"custom"`, `haltSamples` null (`JsonWriter` writes null,
  `JsonWriter.java:34`), `haltTime_s` minutes × 60.0, and `maxPathDepth` from `presets.high.maxPathDepth`. A preset
  is written as today.
- **`GpuPhotoController`:** the 5-argument `render` builds the 12-argument `ExportOptions`, and the request uses
  `options.requestPreset()`.
- **Unchanged:** `samplesText` already prints the count alone when the target is 0
  (`GpuPhotoController.java:889-891`); the new test pins that.

- [ ] **Step 4: Run the tests and see them pass**

Same command; expected PASS. Then `./gradlew validateTestPackages`; expected: `custom-quality` valid.

- [ ] **Step 5: Commit**

```bash
git add plugin/src/main/java/sh3dgpu/exporter/ExportOptions.java plugin/src/main/java/sh3dgpu/exporter/RenderJsonWriter.java plugin/src/main/java/sh3dgpu/ui/GpuPhotoController.java plugin/src/test/java/sh3dgpu/exporter/RenderJsonWriterTest.java plugin/src/test/java/sh3dgpu/ui/GpuPhotoControllerTest.java
git commit -m "P3-1: Custom quality, a time budget in minutes at High's depth, sent with no preset (AC-21-1, BL-031)"
```

### Task 2: Quality memory and the quality row

**Files:**
- Create: `plugin/src/main/java/sh3dgpu/ui/QualityMemory.java`
- Modify:
  - `plugin/src/main/java/sh3dgpu/ui/GpuPhotoDialog.java`: the constructor at :171, the quality buttons at :186-191, `layOut` at :322-325, `render` at :507-521, `selectedPreset` at :664, `Key` at :809-840; `DEFAULT_PRESET` at :97 goes.
  - `plugin/src/main/java/sh3dgpu/plugin/GpuPhotoAction.java:87-96`
  - `plugin/src/main/resources/sh3dgpu/plugin/package.properties`
- Test:
  - Create: `plugin/src/test/java/sh3dgpu/ui/QualityMemoryTest.java`
  - Modify: `plugin/src/windowsTest/java/sh3dgpu/ui/GpuPhotoDialogWinTest.java`

**Interfaces:**
- Consumes: Task 1's `ExportOptions.CUSTOM`, `MIN_CUSTOM_MINUTES`, `MAX_CUSTOM_MINUTES`, and `GpuPhotoController.render(int, int, String, int, boolean)`.
- Produces:
  - **`final class QualityMemory`:**
    - constants `FILE_NAME = "gpu-photo.properties"`, `DEFAULT_PRESET = "standard"`, `DEFAULT_MINUTES = 20`;
    - `QualityMemory(Path file)`, which reads the file at construction;
    - `static QualityMemory inMemory()`, which never touches disk;
    - `String preset()`, one of `ExportOptions.PRESETS` or `CUSTOM`;
    - `int minutes()`, 1 to 120;
    - `void remember(String preset, int minutes)`, which writes the keys `quality` and `customMinutes`, creates the
      parents, never throws, and logs an `IOException`.
  - **`GpuPhotoDialog`:**
    - `GpuPhotoDialog(Window owner, Home home, HomeController homeController, ExportConfig config, ResourceBundle
      labels, QualityMemory memory)`; the 5-argument constructor uses `QualityMemory.inMemory()`;
    - test accessors `JRadioButton qualityButton(String preset)`, which also takes `"custom"`, and
      `JSpinner minutesSpinner()`.

- [ ] **Step 1: Write the failing unit tests** (`QualityMemoryTest`)

```java
@Test void withNoFileItIsStandardAnd20Minutes()      // preset "standard", minutes 20
@Test void rememberWritesAndANewInstanceReadsIt()     // remember("custom", 45) -> new QualityMemory(file): "custom", 45
@Test void aCorruptFileGivesTheDefaults()             // each of: "quality=ultra", "customMinutes=abc", "customMinutes=0",
                                                       // "customMinutes=999", an empty file -> the default of that key
                                                       // (a bad key does not reset a good one: "quality=high\ncustomMinutes=abc" -> "high", 20)
@Test void aFileThatCannotBeWrittenIsNotAnError()     // file path is an existing directory: remember(...) returns normally
```

- [ ] **Step 2: Run and see them fail**

Run: `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew test --tests 'sh3dgpu.ui.QualityMemoryTest'`. Expected: compile error.

- [ ] **Step 3: Implement `QualityMemory`** with `java.util.Properties`, ISO-8859-1. An unreadable file is the
  defaults. The log line goes to `System.err` until Task 7's `PluginLog` exists; Task 7 switches it.

- [ ] **Step 4: Run and see them pass.** Same command; PASS.

- [ ] **Step 5: Write the failing Windows tests** (`GpuPhotoDialogWinTest`)

```java
@Test void aNewUserOpensOnStandardWithTheMinutesOff()
    // inMemory(): qualityButton("standard") selected, minutesSpinner() value 20 and disabled
@Test void theDialogOpensOnTheRememberedQuality()
    // a QualityMemory on a temp file holding custom/45: qualityButton("custom") selected, spinner 45, enabled
@Test @Tag("AC-21-1") void renderRemembersTheChoice()
    // temp-file memory; click Custom, set 45, Render until the first preview (renderUntilTheFirstPreview),
    // Stop; new QualityMemory(sameFile): "custom", 45
@Test @Tag("AC-21-1") void aOneMinuteCustomRenderEndsOnItsTime()
    // Custom, 1 minute, 320 x 240, Render to the end: done, not stopped, samples > 0, the frames' target 0,
    // done's render_s at least 60 and under 60 + 10 (the time halt is checked every 0.1 s, protocol §5)
```
Update the existing tests that relied on the default Draft, or on `DEFAULT_PRESET`, so they click their quality.

- [ ] **Step 6: Implement the quality row**

- **The row:** a fourth radio `Custom` (key `GPU_PHOTO.custom=Custom`, added to `Key.QUALITIES` after `high`), then a
  `JSpinner(new SpinnerNumberModel(memory.minutes(), 1, 120, 1))` and a label `GPU_PHOTO.customMinutes=min`. The
  spinner is enabled only while Custom is selected.
- **The initial selection** is `memory.preset()`.
- **`render()`:** commits the minutes spinner's edit as it commits the size spinners, then calls
  `controller.render(width(), height(), preset, CUSTOM.equals(preset) ? minutes : 0, ceilingLights)` and then
  `memory.remember(preset, minutes)`.
- **`GpuPhotoAction`:** passes
  `new QualityMemory(SunroomFolders.root(System.getenv(), System.getProperty("user.home")).resolve(QualityMemory.FILE_NAME))`.

- [ ] **Step 7: Run the Windows tests**

Run: `plugin/tools/windows_test.sh --select GpuPhotoDialogWinTest`. Expected: exit 0.

- [ ] **Step 8: Commit**

```bash
git add plugin/src/main/java/sh3dgpu/ui/QualityMemory.java plugin/src/main/java/sh3dgpu/ui/GpuPhotoDialog.java plugin/src/main/java/sh3dgpu/plugin/GpuPhotoAction.java plugin/src/main/resources/sh3dgpu/plugin/package.properties plugin/src/test/java/sh3dgpu/ui/QualityMemoryTest.java plugin/src/windowsTest/java/sh3dgpu/ui/GpuPhotoDialogWinTest.java
git commit -m "P3-1: Custom minutes in the quality row; opens on Standard, then on the last choice (BL-031, AC-21-1)"
```

### Task 3: `PhotoSettings`, Create photo's size and time rules

**Files:**
- Create: `plugin/src/main/java/sh3dgpu/ui/PhotoSettings.java`
- Test: `plugin/src/test/java/sh3dgpu/ui/PhotoSettingsTest.java`

**Interfaces:**
- Consumes: `PhotoSize.hasProportions(Dimension)`, `PhotoSize.heightFor(int, Dimension)`.
- Produces `final class PhotoSettings` (static, no Swing). Each rule cites its vendor lines in its Javadoc:
  - `static final List<AspectRatio> CHOICES`: `VIEW_3D_RATIO, SQUARE_RATIO, RATIO_4_3, RATIO_3_2, RATIO_16_9,
    RATIO_2_1, RATIO_24_10, FREE_RATIO`. This is `swing/PhotoSizeAndQualityPanel.java:147-154`'s order; Free is the
    panel's unticked "apply proportions" box.
  - `static int heightFor(AspectRatio ratio, int width, int height, Dimension view3D)` and
    `static int widthFor(AspectRatio ratio, int width, int height, Dimension view3D)`:
    - `viewcontroller/AbstractPhotoController.java:170-221`, and `:181`, `:212` for a view with no area;
    - a fixed ratio uses `Math.round(width / ratio.getValue())` or `Math.round(height * ratio.getValue())`;
    - VIEW_3D uses the 3D view's float ratio, and keeps the given side when the view has no area;
    - FREE returns the given side; the result is never below 1.
  - `static boolean proportionsLocked(Camera.Lens lens)`: FISHEYE or SPHERICAL (`swing/PhotoPanel.java:668-673`).
  - `static int[] dateTimeFields(long cameraTime)` returns {year, month 1-12, day, hour, minute, second} read in UTC.
    These are the fields Create photo shows: `swing/PhotoPanel.java:295` and
    `model/Camera.java:291-303`.
  - `static long cameraTime(int year, int month, int day, int hour, int minute, int second)`: those fields in a UTC
    calendar, milliseconds 0 (`swing/PhotoPanel.java:356-366`).
  - `static void writeSize(HomeEnvironment environment, int width, int height)`,
    `static void writeProportions(HomeEnvironment environment, AspectRatio ratio)` and
    `static void writeTime(Home home, long cameraTime)` (on `home.getCamera()`, `viewcontroller/PhotoController.java:167-178`):
    each sets only a value that differs from the home's.

- [ ] **Step 1: Write the failing tests** (`PhotoSettingsTest`, headless: model classes only)

```java
@Test void eachFixedRatioGivesCreatePhotosHeight()
    // width 1024: SQUARE 1024, 4:3 768, 3:2 683, 16:9 576, 2:1 512, 2.4:1 427
@Test void aFixedRatioGivesCreatePhotosWidth()        // height 576 at 16:9 -> 1024
@Test void theViewRatioFollowsThe3DView()             // view 1000x500, width 1024 -> 512; height 300 -> width 600
@Test void aViewWithNoAreaKeepsTheStoredSide()        // view 0x0 or null, VIEW_3D: heightFor(.., 1024, 700, ..) == 700
@Test void freeKeepsBothSides()
@Test void onlyFisheyeAndSphericalLockTheProportions()
@Test void dateAndTimeFieldsRoundTrip()               // dateTimeFields(cameraTime(2027,6,21,14,0,0)) == {2027,6,21,14,0,0}
@Test void theFieldsAreWhatCreatePhotoShowsInAnotherZone()
    // with TimeZone.setDefault(Asia/Amman) (restored in finally): a Date d = new Date(Camera.convertTimeToTimeZone(t,
    // TimeZone.getDefault().getID())) has, in the default zone, the fields dateTimeFields(t)
@Test void writesOnlyWhatChanged()
    // property listeners on the environment and the camera count events: writing the current width/height,
    // ratio or time fires none; a new width fires PHOTO_WIDTH once; a new time fires the camera's TIME once
```

- [ ] **Step 2: Run and see them fail**

Run: `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew test --tests 'sh3dgpu.ui.PhotoSettingsTest'`. Expected: compile error.

- [ ] **Step 3: Implement `PhotoSettings`** per the Interfaces block.

- [ ] **Step 4: Run and see them pass.** PASS.

- [ ] **Step 5: Commit**

```bash
git add plugin/src/main/java/sh3dgpu/ui/PhotoSettings.java plugin/src/test/java/sh3dgpu/ui/PhotoSettingsTest.java
git commit -m "P3-1: PhotoSettings, Create photo's proportions, size and time rules with vendor citations (BL-080, BL-081)"
```

### Task 4: Size, proportions, date and time rows, written into the home

**Files:**
- Modify:
  - `plugin/src/main/java/sh3dgpu/ui/GpuPhotoDialog.java`: the constructor at :180-191, `layOut` at :313-357, `listen` at :459-504, the size methods at :523-556, `close` at :300-309, `Key`.
  - `plugin/src/main/resources/sh3dgpu/plugin/package.properties`
- Test: `plugin/src/windowsTest/java/sh3dgpu/ui/GpuPhotoDialogWinTest.java`, `plugin/src/windowsTest/java/sh3dgpu/ui/Plan2ChecklistWinTest.java:255-256`

**Interfaces:**
- Consumes: Task 3's `PhotoSettings` (all of it).
- Produces test accessors on `GpuPhotoDialog`:
  - `JComboBox<AspectRatio> proportionsList()`;
  - `JSpinner widthSpinner()`, `heightSpinner()`, `dateSpinner()`, `timeSpinner()`.
- Removed: `keepProportionsBox()` and the key `GPU_PHOTO.keepProportions`.

- [ ] **Step 1: Write the failing Windows tests** (`GpuPhotoDialogWinTest`)

```java
@Test void opensWithTheHomesProportionsSizeAndTime()          // BL-080
    // home: ratio RATIO_16_9, photo width 1024, current camera time cameraTime(2027,6,21,14,0,0)
    // -> list shows RATIO_16_9, width 1024, height 576; date and time spinners show 2027-06-21 14:00
@Test void aChangeInGpuPhotoIsWrittenIntoTheHome()
    // pick RATIO_4_3 -> environment ratio RATIO_4_3 and height 768; time spinner +1 h -> the camera's hour 15
@Test void aChangeToTheHomeShowsInGpuPhoto()
    // on the EDT: environment.setPhotoAspectRatio(SQUARE_RATIO) -> list SQUARE_RATIO; camera.setTime(..) -> spinners
    // follow; home.setCamera(observer camera with another time) -> spinners show the observer's time
@Test void aFisheyeOrSphericalLensLocksTheProportions()       // list disabled for those lenses, enabled for Default
@Test void openingAndRenderingChangeNothingInTheHome()        // Review Focus 2
    // listeners on the environment, both cameras and the home count events from before the dialog is built;
    // build + attach + one Draft render to the first preview + Stop  ->  zero events; home.isModified() false
```
- Update `GpuPhotoDialogWinTest.java:160,468` and `Plan2ChecklistWinTest.java:255-256`: they use
  `proportionsList().setSelectedItem(AspectRatio.FREE_RATIO)` and report the selected ratio.

- [ ] **Step 2: Run and see them fail**

Run: `plugin/tools/windows_test.sh --select GpuPhotoDialogWinTest`. Expected: compile errors (no `proportionsList()`).

- [ ] **Step 3: Implement the rows**

- **The Size row:**
  - Width and height are followed by `Proportions` (`GPU_PHOTO.proportionsLabel`) and a combo over
    `PhotoSettings.CHOICES`, then the lens size as today.
  - The combo's labels are `GPU_PHOTO.ratio.<ENUM_NAME>`. A ratio the home holds that is not in `CHOICES` is added
    and shown by its enum name; it is kept until the user picks another.
- **The new Date and time row** sits under the Fisheye line (`GPU_PHOTO.dateTimeLabel`). It has two `SpinnerDateModel`
  spinners with the default locale's date and time patterns, as `swing/PhotoPanel.java:297-342` builds them.
- **On opening:**
  - the ratio, width and height come from the environment; the height comes from `PhotoSettings.heightFor`;
  - the spinners are filled from `PhotoSettings.dateTimeFields(home.getCamera().getTime())`;
  - nothing is written.
- **When the user edits:**
  - width → `heightFor`, then `writeSize`;
  - height → `widthFor`, then `writeSize`;
  - both spinners stay enabled, as in Create photo;
  - ratio → `writeProportions`, then the height again via `heightFor`, then `writeSize`;
  - date or time → `writeTime(home, cameraTime(...))` from the spinners' default-zone fields.
- **Following the home:** listen to the environment's `PHOTO_WIDTH`, `PHOTO_HEIGHT` and `PHOTO_ASPECT_RATIO`, to both
  cameras' `TIME` and `LENS`, and to `Home.Property.CAMERA`. While the controls are updated from the home, a
  `boolean updatingFromHome` stops their listeners from writing back. All listeners are removed in `close()`.
- **The lens lock:** `proportionsList` is enabled unless `PhotoSettings.proportionsLocked(home.getCamera().getLens())`.
- **The 3D view resizing** (`view3DListener`) recomputes the height only for VIEW_3D. It writes it only after a user
  edit, never on its own.

- [ ] **Step 4: Run and see them pass.** Same command; exit 0. Also `./gradlew build` (WSL) passes.

- [ ] **Step 5: Commit**

```bash
git add plugin/src/main/java/sh3dgpu/ui/GpuPhotoDialog.java plugin/src/main/resources/sh3dgpu/plugin/package.properties plugin/src/windowsTest/java/sh3dgpu/ui/GpuPhotoDialogWinTest.java plugin/src/windowsTest/java/sh3dgpu/ui/Plan2ChecklistWinTest.java
git commit -m "P3-1: GPU Photo's proportions and date and time, written into the home as Create photo writes them (BL-080, BL-081)"
```

### Task 5: GPU Photo… in the 3D view's right-click menu

**Files:**
- Create: `plugin/src/main/java/sh3dgpu/plugin/ViewPopupEntry.java`
- Modify: `plugin/src/main/java/sh3dgpu/plugin/GpuRenderPlugin.java:21-26`
- Test:
  - Create: `plugin/src/test/java/sh3dgpu/plugin/ViewPopupEntryTest.java` (headless: menus are built, never shown)
  - Create: `plugin/src/windowsTest/java/sh3dgpu/plugin/ViewPopupEntryWinTest.java`

**Interfaces:**
- Produces `final class ViewPopupEntry` (package-private):
  - `static void installLater(HomeController homeController, PluginAction action)`. On the event thread, a
    `javax.swing.Timer` tries every 250 ms, at most 40 times, until `homeController.getHomeController3D().getView()`
    is a `JComponent` with a component popup menu, then calls `install`; otherwise it stops quietly.
  - `static boolean install(JPopupMenu menu, Action exportToObj, PluginAction action)`:
    - inserts `GPU Photo…` followed by a separator directly above the Export to OBJ item;
    - it appends a separator and the item at the end when no item matches;
    - it is idempotent: the item carries the client property `"sunroom.gpuPhoto"`;
    - it returns whether the item is in the menu.
  - An item matches Export to OBJ when its action is `exportToObj`, or wraps it, or its text equals `exportToObj`'s
    `Action.NAME`. `exportToObj` is `((JComponent) homeController.getView()).getActionMap()` entry
    `HomeView.ActionType.EXPORT_TO_OBJ`; check it against `swing/HomePane.java:3544-3550` and record in
    `docs/decisions.md` which way matched.
  - The item's action runs `action.execute()`; its name and enabled state follow the `PluginAction`'s `NAME` and
    `ENABLED`.

- [ ] **Step 1: Write the failing unit tests** (`ViewPopupEntryTest`)

```java
@Test void insertsItsOwnGroupAboveExportToObj()
    // menu as HomePane:3544-3549: Create photo…, Create photos at points of view…, Create video…, separator,
    // Export to OBJ format…  ->  …, Create video…, separator, GPU Photo…, separator, Export to OBJ format…
@Test void installingTwiceAddsOneItem()
@Test void appendsAtTheEndWhenExportToObjIsMissing()      // Review Focus 5
@Test void aViewWithoutAPopupMenuIsNotAnError()           // Review Focus 5: installLater on a 3D view JComponent with no
                                                           // popup: no exception; after the tries, still no item anywhere
@Test void theItemFollowsTheActionsEnabledState()
```

- [ ] **Step 2: Run and see them fail**

Run: `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew test --tests 'sh3dgpu.plugin.ViewPopupEntryTest'`. Expected: compile error.

- [ ] **Step 3: Implement `ViewPopupEntry`**, and call `installLater(getHomeController(), gpuPhoto)` from `getActions()` after `gpuPhoto` is made.

- [ ] **Step 4: Run and see them pass.** PASS.

- [ ] **Step 5: Write the Windows test** (`ViewPopupEntryWinTest`, BL-079)

```java
@Test void theThreeDViewsMenuOpensGpuPhoto()
    // as GpuPhotoDialogWinTest.closingTheHomeWhileItRendersClosesItsDialogAndStopsTheJob builds it (PluginManager,
    // HomePluginController, SwingViewFactory), then controller.getView() builds the HomePane; waitUntil the 3D view's
    // popup holds the GPU Photo… item directly above Export to OBJ format…; doClick() -> one GPU Photo dialog opens;
    // close it and delete the home (jobs in sunroom.jobs)
```

- [ ] **Step 6: Run it.** `plugin/tools/windows_test.sh --select ViewPopupEntryWinTest`. Expected: exit 0.

- [ ] **Step 7: Commit**

```bash
git add plugin/src/main/java/sh3dgpu/plugin/ViewPopupEntry.java plugin/src/main/java/sh3dgpu/plugin/GpuRenderPlugin.java plugin/src/test/java/sh3dgpu/plugin/ViewPopupEntryTest.java plugin/src/windowsTest/java/sh3dgpu/plugin/ViewPopupEntryWinTest.java docs/decisions.md
git commit -m "P3-1: GPU Photo… in the 3D view's right-click menu, its own group above Export to OBJ (BL-079)"
```

### Task 6: Keyed reasons when the renderer cannot be used

**Files:**
- Create: `plugin/src/main/java/sh3dgpu/sidecar/Reason.java`
- Modify:
  - `plugin/src/main/java/sh3dgpu/sidecar/RendererUnavailableException.java`
  - `plugin/src/main/java/sh3dgpu/sidecar/RendererClient.java`: every literal at :175-366 and :539-800
  - `plugin/src/main/java/sh3dgpu/sidecar/RendererCommand.java:70-110`
  - `plugin/src/main/java/sh3dgpu/ui/GpuPhotoController.java`: `UNAVAILABLE` at :399, :491, :535 and :900-911
  - `plugin/src/main/resources/sh3dgpu/plugin/package.properties`
  - `plugin/src/integrationTest/java/sh3dgpu/plugin/PluginLoadingIT.java:47`: adds `Reason` to the label readers
- Test:
  - Create: `plugin/src/test/java/sh3dgpu/sidecar/ReasonTest.java`
  - Modify: `RendererClientTest.java`, `RendererCommandTest.java`, `GpuPhotoControllerTest.java`

**Interfaces:**
- Produces **`final class Reason`** (`sidecar`):
  - constants `PREFIX = "GPU_PHOTO.why."` and `public static final List<String> LABEL_KEYS`, which is `PREFIX` plus each
    key below;
  - `static Reason of(String key, String english, Object... arguments)`; an undeclared key throws
    `IllegalArgumentException`;
  - accessors `String key()`, `String labelKey()`, `Object[] arguments()`, `String english()`, and `toString()`, which
    returns `english()`.
- **`RendererUnavailableException`:**
  - `RendererUnavailableException(Reason why)` and `Reason why()`;
  - `reason()` still returns the English, so logs and existing assertions keep their text;
  - the `String` constructor goes.
- **`RendererClient`:** `kill` and `end` take a `Reason`, and `endReason` and `killReason` become `Reason`.
- **`RendererCommand`:** gains `Reason problemWhy()`; `problem()` stays the English.
- **The keys** cover one sentence each, and the English stays exactly as today. The implementer lists every sentence
  at those lines and gives each a key. A detail that comes from outside the plugin is the last argument, shown in
  the properties text after `Details:`: an exception's message, the renderer's own error message, or a line it
  wrote. The known sentences:

  | Key | Sentence today |
  | --- | --- |
  | `notInstalled` | `RendererCommand.java:74`, `:80` |
  | `noHello` | `RendererClient.java:366` |
  | `interrupted` | `RendererClient.java:318` |
  | `failed` | `RendererClient.java:358` |
  | `clientClosed` | `RendererClient.java:362` |
  | `cannotStart` | `RendererClient.java:566` |
  | `exited` | `RendererClient.java:756` |
  | `notProtocol` | `RendererClient.java:616`, `:640` |
  | `startError` | `RendererClient.java:620` |
  | `notHello` | `RendererClient.java:622` |
  | `wrongProtocol` | `RendererClient.java:624` |
  | `stoppedReading` | `RendererClient.java:740` |
  | `clientFailure` | `RendererClient.java:552`, `:599`, `:744` |
  | `noDoneAfterStop` | `RendererClient.java:542` |
  | `noExitAfterBye` | `RendererClient.java:265` |

- [ ] **Step 1: Write the failing tests**

```java
// ReasonTest
@Test void everyKeyHasATextThatFormats()
    // for each LABEL_KEYS: package.properties has it; MessageFormat.format(text, n sample args) leaves no "{"
@Test void anUndeclaredKeyIsRefused()
// RendererCommandTest: a missing renderer's problemWhy().key() is "notInstalled", problem() unchanged
// RendererClientTest: no hello in time -> the exception's why().key() is "noHello", reason() as today
// GpuPhotoControllerTest
@Test void anUnavailableRendererShowsTheTranslatedReason()
    // hello fails with new RendererUnavailableException(Reason.of("noHello", "The renderer sent no hello within 60 s", "60 s"))
    // -> message equals text("GPU_PHOTO.unavailable", text("GPU_PHOTO.why.noHello", "60 s"))
```

- [ ] **Step 2: Run and see them fail**

Run: `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew test --tests 'sh3dgpu.sidecar.*' --tests 'sh3dgpu.ui.GpuPhotoControllerTest'`. Expected: compile errors.

- [ ] **Step 3: Implement**

- Add `Reason` and the keys' texts.
- Move every listed site to `Reason.of`.
- The controller formats `why.labelKey()` with `why.arguments()` wherever it showed `reason()`, inside the existing
  `GPU_PHOTO.unavailable` pattern.

- [ ] **Step 4: Run and see them pass.** Same command; PASS. Then `./gradlew build`, which runs `integrationTest`: PASS.

- [ ] **Step 5: Commit**

```bash
git add plugin/src/main/java/sh3dgpu/sidecar plugin/src/main/java/sh3dgpu/ui/GpuPhotoController.java plugin/src/main/resources/sh3dgpu/plugin/package.properties plugin/src/test/java/sh3dgpu plugin/src/integrationTest/java/sh3dgpu/plugin/PluginLoadingIT.java
git commit -m "P3-1: why the renderer cannot be used, as keyed texts with English details (dialog texts in .properties)"
```

### Task 7: Error texts by code, the plugin log, and the properties check

**Files:**
- Create:
  - `plugin/src/main/java/sh3dgpu/sidecar/PluginLog.java`
  - `plugin/src/test/java/sh3dgpu/sidecar/PluginLogTest.java`
  - `plugin/src/test/java/sh3dgpu/plugin/PackagePropertiesTest.java`
- Modify:
  - `GpuPhotoController.java`: :270, :381-404, :591-592, :651 and `describe`
  - `GpuPhotoDialog.java`: :609 and :693
  - `GpuPhotoAction.java`: :68 and :128
  - `ExportSceneAction.java`: :93, :112 and the `failedMessage` use
  - `QualityMemory.java`: its log line
  - `package.properties`
- Test: `GpuPhotoControllerTest.java`

**Interfaces:**
- Consumes: Task 6's `Reason.LABEL_KEYS`.
- Produces **`final class PluginLog`** (`sidecar`):
  - constants `FILE_NAME = "plugin.log"` and `MAX_BYTES = 5L * 1024 * 1024`;
  - `PluginLog(Path file)` and `PluginLog(Path file, long maxBytes)` (package-private, for the test);
  - `static PluginLog session()`, which writes to `SunroomFolders.logsRoot(System.getenv(), user.home)/plugin.log`;
  - `void failure(String context, Throwable failure)`: appends a `yyyy-MM-dd HH:mm:ss` line, the context and the stack
    trace;
  - `void line(String text)`;
  - neither method ever throws; over `maxBytes`, the file first moves to `plugin.log.old`, replacing it.
- **Error texts by renderer error code**, in `GpuPhotoController` where `failure.code()` is read:
  - `out-of-memory` keeps `GPU_PHOTO.outOfMemory`;
  - `no-device` → `GPU_PHOTO.error.noDevice`, `bad-scene` → `GPU_PHOTO.error.badScene` and `internal` →
    `GPU_PHOTO.error.internal`, each `{0}` being the renderer's message after `Details:`;
  - any other code → `GPU_PHOTO.error.unknown`, `{0}` the code and `{1}` the message.
- **Messages built from an exception** become a sentence plus `Details: {n}`: `exportFailed`, `finalUnreadable`,
  `saveFailed`, `retoneFailed`, `openFailed`, `renderFailed` and `EXPORT_RENDER_SCENE.failedMessage`, the last showing
  `describe(failure)`, not `toString()`.
- **Every `printStackTrace()`** in `plugin/src/main` becomes `PluginLog.session().failure(context, failure)`. The one
  exception is `RendererClient.java:395`, which already writes into its own log.

- [ ] **Step 1: Write the failing tests**

```java
// GpuPhotoControllerTest
@ParameterizedTest @ValueSource(strings = {"no-device", "bad-scene", "internal", "something-new"})
void eachRendererErrorCodeHasItsOwnText(String code)
    // the job ends with error(code, "the renderer's words") -> message is the code's keyed sentence and ends with
    // "Details: the renderer's words" (for something-new it also names the code)
// PluginLogTest
@Test void aFailureIsAppendedWithItsContextAndTrace()
@Test void overTheLimitTheOldLogMovesAside()          // maxBytes 100: second write finds plugin.log.old
@Test void anUnwritablePlaceIsNotAnError()            // the file path is a directory: failure(..) returns normally
// PackagePropertiesTest
@Test void everyLabelAReaderAsksForIsInTheFile()       // GpuPhotoController, GpuPhotoDialog, Reason LABEL_KEYS
@Test void everyGpuPhotoLabelInTheFileIsAskedFor()     // GPU_PHOTO.* keys minus NAME, SHORT_DESCRIPTION, MENU and the
                                                        // keys GpuPhotoAction reads (openFailed, title)
@Test void theFileIsAsciiAndHasNoSingleQuote()
```

- [ ] **Step 2: Run and see them fail.** Run: `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew test`. Expected: the new tests fail or do not compile.

- [ ] **Step 3: Implement** per the Interfaces block. Remove any key the file holds that no reader asks for; `keepProportions` went in Task 4.

- [ ] **Step 4: Run and see them pass.** `./gradlew build`: PASS.

- [ ] **Step 5: Commit**

```bash
git add plugin/src/main plugin/src/test
git commit -m "P3-1: renderer errors keyed by code, exception texts as Details, plugin failures into plugin.log"
```

### Task 8: `SupportFile`, the zip

**Files:**
- Create: `plugin/src/main/java/sh3dgpu/support/SupportFile.java`
- Modify: `plugin/src/main/java/sh3dgpu/sidecar/JobFolders.java`, adding `newest`
- Test: Create `plugin/src/test/java/sh3dgpu/support/SupportFileTest.java`; modify `JobFoldersTest.java`

**Interfaces:**
- Consumes: Task 7's `PluginLog.FILE_NAME`.
- Produces:
  - `JobFolders.newest(Path jobsRoot)`, `public static Path`: the newest marked job folder by `NEWEST_FIRST`; null when
    there is none or the root is missing.
  - **`final class SupportFile`:**
    - constants `LOG_TAIL_BYTES = 5L * 1024 * 1024` and `NVIDIA_SMI_TIMEOUT_MS = 10_000`;
    - `interface NvidiaSmi { String run() throws IOException, InterruptedException; }`;
    - `static NvidiaSmi systemNvidiaSmi()`, which runs `nvidia-smi` with no arguments and kills it after the timeout;
    - `static final class Inputs`, built by `Inputs(Path logsRoot, Path jobsRoot, String userHome,
      Map<String, String> about, NvidiaSmi nvidiaSmi)`, with `Inputs withScene(boolean add)` and
      `Inputs withImages(boolean add)`;
    - `static List<String> entries(Inputs inputs)` (the window lists it) and
      `static void write(Path zip, Inputs inputs) throws IOException`;
    - `static String redact(String text, String userHome)`.
- **What the zip holds:**
  - **`about.txt`:** the `about` lines as `key: value`, then `lastJob: <folder name>` or `lastJob: none`, then
    `missing: <entry>` for each absent part.
  - **`nvidia-smi.txt`:** the output, or `nvidia-smi could not run: <why>`.
  - **`logs/renderer-stderr.log` and `logs/plugin.log`:** each its last `LOG_TAIL_BYTES`.
  - **`last-job/renderer.log`.**
  - **With the scene box:** `last-job/<name>.sh3d_render.json` and the `.glb` it names.
  - **With the images box:** `last-job/final.png` and `last-job/preview.png`.
  - Every `.txt`, `.log` and `.json` entry is redacted.
- **`redact`:** replaces `userHome` with `~`, case-insensitively, written with `\`, `/` or JSON's `\\`.

- [ ] **Step 1: Write the failing tests** (`SupportFileTest`, a temp fixture of a Sunroom root; `JobFoldersTest.newestIsTheNewestMarkedFolderOfAnyHome`)

```java
@Test void alwaysHoldsAboutNvidiaSmiTheLogsAndTheLastJobsLog()
@Test void theSceneAndTheImagesOnlyWhenTicked()          // neither box: no .glb, .json, .png entry; both: all four
@Test void theLastJobIsTheNewestMarkedFolderOfAnyHome()   // two homes' marked folders and a newer unmarked one
@Test void theUsersFolderBecomesATilde()                  // Review Focus 3: C:\Users\Name\AppData, c:/users/name/x,
                                                           // "C:\\Users\\Name\\x" in a .json -> each "~"; the zip
                                                           // holds no "Users\Name" in any spelling
@Test void aFreshMachineStillGetsAZip()                   // Review Focus 4: no root at all, nvidia-smi throws
                                                           // IOException("not found"): zip written, about.txt names
                                                           // every missing part, nvidia-smi.txt says why
@Test void onlyTheLastFiveMebibytesOfALog()                // a 6 MiB log: entry is LOG_TAIL_BYTES long and ends with
                                                           // the file's last bytes
```

- [ ] **Step 2: Run and see them fail.** Run: `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew test --tests 'sh3dgpu.support.*' --tests 'sh3dgpu.sidecar.JobFoldersTest'`. Expected: compile error.

- [ ] **Step 3: Implement** with `java.util.zip.ZipOutputStream`. The zip is written to a temp file beside the target and moved into place.

- [ ] **Step 4: Run and see them pass.** PASS.

- [ ] **Step 5: Commit**

```bash
git add plugin/src/main/java/sh3dgpu/support plugin/src/main/java/sh3dgpu/sidecar/JobFolders.java plugin/src/test/java/sh3dgpu/support plugin/src/test/java/sh3dgpu/sidecar/JobFoldersTest.java
git commit -m "P3-1: the support zip, logs, versions, nvidia-smi and the last job, the home and images only when ticked (R7)"
```

### Task 9: The Support file… window

**Files:**
- Create: `plugin/src/main/java/sh3dgpu/ui/SupportWindow.java`
- Modify:
  - `GpuPhotoDialog.java`: the device row at :317 and `listen`
  - `GpuPhotoController.java`: adds `supportFacts`
  - `package.properties`
  - `PackagePropertiesTest.java` and `PluginLoadingIT.java`: add `SupportWindow` to the readers
- Test: `plugin/src/windowsTest/java/sh3dgpu/ui/GpuPhotoDialogWinTest.java`; `GpuPhotoControllerTest.java`

**Interfaces:**
- Consumes: Task 8's `SupportFile.Inputs`, `entries`, `write` and `systemNvidiaSmi`; Task 7's `PluginLog`.
- Produces:
  - `GpuPhotoController.supportFacts()`, a `LinkedHashMap<String, String>` with the keys `plugin`, `renderer`,
    `luxcore`, `sh3d`, `java` and `os`. `renderer` and `luxcore` are `"not started"` without a hello; `java` is
    `java.version` and `java.vendor`; `os` is `os.name`, `os.version` and `os.arch`.
  - `final class SupportWindow extends JDialog`, built by `SupportWindow(Window owner, ResourceBundle labels,
    SupportFile.Inputs inputs, Function<Component, Path> chooser)`, with `public static final List<String> LABEL_KEYS`:
    - it lists `SupportFile.entries`, relisting them when either box changes;
    - its boxes are `Add the last scene` and `Add the last images`, both unticked;
    - **Save…** asks `chooser` for the path (default name `sunroom-support-<yyyyMMdd-HHmmss>.zip`) and writes on a
      worker thread;
    - it then shows "Saved to …" or the keyed failure with Details.
  - `GpuPhotoDialog.supportButton()`, a test accessor for **Support file…** on the device row, right-aligned and
    always enabled. It is clicked with `about` = `supportFacts()` plus `device`, `status` and `message` from the last
    `ViewState` shown.

- [ ] **Step 1: Write the failing tests**

```java
// GpuPhotoControllerTest
@Test void supportFactsSayNotStartedBeforeAHello()
// GpuPhotoDialogWinTest
@Test @Tag("R7") void theSupportButtonWritesAZipWithTheDialogsFacts()
    // chooser injected to return sunroom.out/support/test.zip; click; wait for the file; about.txt holds the device
    // line shown and "renderer: "; no "last-job/final.png" (box unticked)
@Test void theSupportButtonWorksWithNoRenderer()
    // a controller whose hello failed: the button is enabled and writes a zip
```

- [ ] **Step 2: Run and see them fail.** `./gradlew test --tests 'sh3dgpu.ui.GpuPhotoControllerTest'`, then `plugin/tools/windows_test.sh --select GpuPhotoDialogWinTest`. Expected: compile errors.

- [ ] **Step 3: Implement** per the Interfaces block. `GpuPhotoAction` gives the window a chooser: a `JFileChooser`
  in save mode that confirms a replace with `GPU_PHOTO.replace`.

- [ ] **Step 4: Run and see them pass.** Both commands pass; `./gradlew build` passes.

- [ ] **Step 5: Commit**

```bash
git add plugin/src
git commit -m "P3-1: Support file… on the device row writes the support zip (R7)"
```

### Task 10: Preset timing and the High benchmark

**Files:**
- Create:
  - `plugin/src/windowsTest/java/sh3dgpu/ui/PresetTimingWinTest.java`
  - `docs/phase3-log.md`
- Modify:
  - `docs/scene-contract.md:1036-1050` (§9)
  - `docs/requirements/review.md` §7, only if High misses TH-08 or TH-07
- Test: the test is the measurement.

**Interfaces:**
- Consumes:
  - `WinTestKit.readGolden`, `newClient`, `openController`, `hello`, `waitUntil` and `CONFIG.threshold`;
  - `ReferenceRenderer.render(Engine.SUNFLOW, clone, 1024, 1024, png)`, quality `HIGH`, which is SH3D's level 4
    (`ReferenceRenderer.java:82`);
  - `GoldenRenderWinTest`'s way of clicking Render and reading `done`'s times.
- Produces `sunroom.out/preset-timing.json` (copied to `plugin/build/windows-out/`) with this shape:
  - `gpu`, `driver`, `renderer`, `plugin`;
  - `runs`: one per run, each with `size`, `preset`, `run`, `export_s`, `load_s`, `render_s`, `denoise_s`, `total_s`,
    `samples`, `target`, `endedBy` (`"samples"` or `"time"`) and `sceneReused`;
  - `medians`: per size and preset, the median of each figure;
  - `reused`: per size and preset, the second render's `total_s`;
  - `sunflow`: `total_s` and `png`;
  - `ac21_2`: `highTotal_s` (the 1024 × 1024 median), `th08_s`, `speedUp` (SunFlow / High), `th07`, `withinTh08` and
    `meetsTh07`.

- [ ] **Step 1: Write `PresetTimingWinTest`** (tags `slow`, `AC-21-1`, `AC-21-2`)

- **Warm-up:** one Draft render of `example7` at 320 × 240 with a throwaway client. It is not recorded, so no timed
  run pays the first-ever kernel compile.
- **Timed runs:** for each size (1024 × 768, 1024 × 1024), each preset (draft, standard, high) and each of three runs:
  - a **new** `RendererClient` (`WinTestKit.newClient()`) and controller;
  - one Render to `done`, with `example7`'s own Ceiling lights setting;
  - record the figures; `endedBy` is `"samples"` when `target > 0` and `samples >= target`, else `"time"`;
  - after the third run, a second Render on the same client is the `reused` figure;
  - close the client.
- **SunFlow:** once at 1024 × 1024 on a snapshot clone, made as `ComparisonWinTest` makes one, timed around
  `ReferenceRenderer.render`. Phase 0 measured 2.7 GB of heap (`docs/phase0-results.md:36`): run the test JVM with
  the heap `ComparisonWinTest` uses.
- **Assertions:**
  - every run ended `done` on the GPU, not stopped, with the size asked for;
  - every timed run has `sceneReused` false, and every reused run true;
  - times are **not** asserted (Phase 3 design R3).

- [ ] **Step 2: Run it on Suhayb's GPU**

- First check `nvidia-smi` for other GPU users.
- Run: `plugin/tools/windows_test.sh --select PresetTimingWinTest --timeout 5400`. Expected: exit 0, and
  `plugin/build/windows-out/preset-timing.json` written.

- [ ] **Step 3: Write the results**

- **`docs/phase3-log.md`:** a new file with a section "P3-1: preset timing". It holds the medians table, the reused
  figures, SunFlow, and AC-21-2 against TH-08 and TH-07, reported and not judged.
- **Scene contract §9:**
  - "They are placeholders until the Phase 0 benchmark (TH-08) sets them:" becomes the measured statement: the GPU,
    the date and the run file;
  - the table gains the median Render → final image at 1024 × 768 and 1024 × 1024;
  - the `custom` row adds "GPU Photo's Custom: no sample halt, the minutes × 60 s, High's depth".
- **If High misses TH-08 or TH-07:** add a proposal to `docs/requirements/review.md` §7 with the measured figure.
  Suhayb edits the workbook.

- [ ] **Step 4: Commit**

```bash
git add plugin/src/windowsTest/java/sh3dgpu/ui/PresetTimingWinTest.java docs/phase3-log.md docs/scene-contract.md docs/requirements/review.md
git commit -m "P3-1: the presets timed on the RTX 3070 Ti and High against SunFlow, reported (AC-21-1, AC-21-2, R3)"
```

### Task 11: Version, documents, records and Suhayb's checklist

**Files:**
- Modify:
  - `plugin/build.gradle.kts:13`: `0.5.0`
  - `plugin/tools/gate_check.py:51`: `PLUGIN_VERSION = "0.5.0"`, with a dated comment
  - `CLAUDE.md`: the Build, Install plugin locally and GPU Photo (use) rows
  - `docs/decisions.md`
  - `docs/phase3-log.md`
  - `docs/backlog.html`, `docs/roadmap.html` (findings only)

- [ ] **Step 1: Bump the version and run the build**

- Set `version = "0.5.0"` and `PLUGIN_VERSION = "0.5.0"`.
- Run: `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew build` and `render-core/.venv/bin/pytest -q -p no:cacheprovider plugin/tools/test_gate_check.py`.
  Expected: `Sunroom-0.5.0.sh3p` built; the tests pass. Fix any test that pins 0.4.3.
- Run: `.venv/bin/python plugin/tools/m3_check.py --golden` (about 3 min). Expected: exit 0. This checks that the
  second Render of an unchanged home still reuses the kept scene, and that the gate homes still render (AC-40-1,
  AC-40-2; design §3 anti-goals).
- Run: `plugin/tools/windows_test.sh --select GpuPhotoWinTest`. Expected: exit 0 (Brightness re-tone, Stop, Save…).

- [ ] **Step 2: Update CLAUDE.md**

- The Build and Install rows name `Sunroom-0.5.0.sh3p`. Keep the version history sentence: "0.5.0 since P3-1's
  dialog".
- The GPU Photo (use) row:
  - the quality row: Draft, Standard, High and Custom minutes; it opens on Standard, then on the last choice, kept in
    `<Sunroom>/gpu-photo.properties`;
  - Proportions and Date and time are written into the home as Create photo writes them;
  - the right-click entry;
  - **Support file…** and what the zip holds;
  - `logs/plugin.log`;
  - "GPU Photo has no lens picker (Suhayb, 20 Dec 2026)" replaces the BL-081 reference.

- [ ] **Step 3: Add the `docs/decisions.md` rows**, dated with the day each was made:
  - the dialog's final wording;
  - the support zip's format;
  - how the right-click entry found Export to OBJ (Task 5);
  - the timing method and its result;
  - Free as a proportions choice, where Create photo has an "apply proportions" box.

- [ ] **Step 4: Write Suhayb's checklist** as a section "Suhayb's checklist (P3-1)" at the end of `docs/phase3-log.md`.

- **Install:** close SH3D, then copy `Sunroom-0.5.0.sh3p` into `%APPDATA%\eTeks\Sweet Home 3D\plugins` after
  deleting `Sunroom-*.sh3p` there. Give both forms:
  - CMD: `del "%APPDATA%\eTeks\Sweet Home 3D\plugins\Sunroom-*.sh3p"` and
    `copy \\wsl.localhost\Arch\home\suhayb\repos\sh3d\plugin\build\libs\Sunroom-0.5.0.sh3p "%APPDATA%\eTeks\Sweet Home 3D\plugins\"`;
  - the PowerShell equivalents.
- **Steps, click by click, each with a multiple-choice verdict:**
  1. In Create photo, set 16:9 → open GPU Photo: is it 16:9?
  2. Change the time in GPU Photo → open Create photo: same time?
  3. Right-click the 3D view: GPU Photo… under Create video…?
  4. Custom 2 min → Render: did it stop at about 2 min of rendering?
  5. Support file… → open the zip: does it hold what the window listed, and no `C:\Users\<you>`?
  6. Close SH3D after only opening GPU Photo on a saved home: asked to save? (Expected: no.)

- [ ] **Step 5: Records**

- New findings go into `docs/backlog.html` with priority, size and slot null (Workflow rule 2).
- Run `python3 docs/tools/check_pages.py`; expected `pages: ok`.
- The checkpoint is the coordinator's step after the final review and before the merge question (Workflow rule 3):
  - P3-1 goes into `done`, and P3-2 becomes `next`;
  - BL-031, BL-079, BL-080 and BL-081 become `done`;
  - add a change-log line.

- [ ] **Step 6: Commit**

```bash
git add plugin/build.gradle.kts plugin/tools/gate_check.py CLAUDE.md docs/decisions.md docs/phase3-log.md docs/backlog.html docs/roadmap.html
git commit -m "P3-1: plugin 0.5.0, CLAUDE.md, decisions and Suhayb's checklist"
```
