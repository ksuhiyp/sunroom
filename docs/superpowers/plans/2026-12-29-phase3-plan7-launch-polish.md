# P3-7 Ready to Announce (0.9.1) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Status:** approved by Suhayb on 30 Dec 2026 ("start p3-7"); executed subagent-driven on branch `p3-7-launch-polish`. Task 5 step 6 moves to Suhayb's checklist (P3-7) (coordinator ruling, GPU runs and the viewer are his to see).

**Goal:** Publish v0.9.1 with Open in viewer, the LuxCoreRender credit and a README fit for the announcement.

**Architecture:** Two small plugin units (`SystemOpener`, `ViewCopy`) used by the existing dialogs; no renderer change. The README, its images and the user guide are texts. The release reuses P3-6's tools and the same renderer 0.15.1 zips, pinned at v0.9.1.

**Tech Stack:** Java 8 bytecode (Swing, JUnit 5, Gradle on Temurin 21), Markdown, Python with Pillow (`render-core/.venv`) for the JPEGs.

**Spec:** `docs/superpowers/specs/2026-12-29-phase3-plan7-launch-polish-design.md` (approved 29 Dec 2026). Every §x below is the spec's.

## Global Constraints

- Branch `p3-7-launch-polish` in its own worktree. Only the coordinator merges, pushes, tags or runs `gh`, each on Suhayb's OK at that step.
- Plugin **0.9.1**; renderer stays **0.15.1**, its zips byte for byte those in `~/backups/sunroom-release/v0.9.0/` (never rebuilt); `GpuPhotoController.MIN_RENDERER` stays "0.15.0". Nothing under `render-core/` changes.
- No file of the published v0.9.0 release changes. `docs/release/v0.9.0.md` is not edited.
- `--release 8`, JDK only. Texts live in `plugin/src/main/resources/sh3dgpu/plugin/package.properties` in plain words; a `{n}` with Java or system text comes last, after "Details:".
- The donation address is exactly `0x2cd3aee006eaa534e5c5b87126903936cbfb51ae`, labelled "BTCB (Bitcoin on BNB Smart Chain, BEP20)". It is already in the spec and this plan, so **nothing is pushed before Suhayb confirms it**.
- Renders of `rent-A9` are never used. `.sh3d` files are never committed. No personal path in a tracked file.
- No GPU run except Task 5's one, with Suhayb's knowledge (BL-256). No test writes into the user's `%LOCALAPPDATA%\Sunroom`.
- Never edit `vendor/` or the requirements workbook.
- Commits end with `Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>`. Subagents return reports as text, at most 40 lines.

## Review Focus

1. The viewer still holds the last copy (Windows may lock it): the next click still opens, under a new name. Task 1.
2. The home's name has characters Windows refuses, is very long, or was never set: a valid, new file name. Task 1.
3. The job folder is gone when the button is clicked: a plain message, never a silent click. Tasks 1 and 2.
4. A second click, or a Brightness move, while the copy is written: one copy, and never a half-written image. Task 2.
5. No browser or viewer is registered: a message for the image, and the address readable in the tooltip for the link. Tasks 2 and 3.

---

### Task 1: The copy and the opener

**Files:**
- Create: `plugin/src/main/java/sh3dgpu/ui/ViewCopy.java`, `plugin/src/main/java/sh3dgpu/ui/SystemOpener.java`
- Test: `plugin/src/test/java/sh3dgpu/ui/ViewCopyTest.java`

**Interfaces:**
- Consumes: `ImageSaver.saveFile(Path finalPng, Path target, ExportConfig config, boolean panorama) throws IOException`; `ViewFiles.names(String homeName, List<String> viewNames, String format)`.
- Produces:
  - `static Path ViewCopy.write(Path shown, String homeName, ExportConfig config, boolean panorama) throws IOException`: copies into `shown.getParent()` as `ViewFiles.names(null, ["view N - <homeName>"], "png")` (`"view N"` for a null name), N the first from 1 whose file does not exist, and returns the path. The number comes first because `ViewFiles` cuts long names at the end. `homeName` is `HomeSnapshot.displayName(home.getName())`.
  - `interface SystemOpener { void open(Path file) throws IOException; void browse(URI address) throws IOException; SystemOpener DESKTOP = …; }`: `DESKTOP` uses `java.awt.Desktop` and throws `UnsupportedOperationException` when the desktop or the action is not supported.

- [ ] **Step 1: Write the failing tests** in `ViewCopyTest` (JUnit `@TempDir`; a small PNG written with `ImageIO`; `ExportConfig` and the tag reader `sh3dgpu.PanoramaTags` as `ImageSaverTest` uses them):

```java
@Test void theCopyIsTheShownFilesBytesBesideIt()      // same folder; assertArrayEquals(bytes(shown), bytes(copy)); name ends ".png"
@Test void eachCopyHasANewNameAndTheEarlierStays()    // assertNotEquals(first, second); assertTrue(Files.exists(first))
@Test void aPanoramasCopyCarriesThe360Tags()          // panorama=true: the GPano tags are there; false: they are not
@Test void aHomeNameWindowsRefusesGivesAValidName()   // "a:b?/c" and null: write() succeeds, no char of \/:*?"<>| in the name
@Test void aVeryLongHomeNameStillGivesTwoNames()      // 400 letters: two writes, two different files (assertTimeoutPreemptively 5 s)
@Test void aMissingImageThrowsAndLeavesNoCopy()       // assertThrows(IOException.class, …); the folder is still empty
```

- [ ] **Step 2: Run** `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew test --tests '*ViewCopyTest'`. Expected: does not compile, `ViewCopy` is missing.
- [ ] **Step 3: Implement both files.** `ViewFiles` stays unchanged.
- [ ] **Step 4: Run the same command.** Expected: PASS.
- [ ] **Step 5: Commit** `Open in viewer: the copy in the job folder and the system's opener (BL-154)`.

### Task 2: The Open in viewer button

**Files:**
- Modify: `plugin/src/main/java/sh3dgpu/ui/GpuPhotoDialog.java` (constructor, `show`, `layOut`, `listen`, `saveTo`/`saveEnded`, `Key`), `package.properties`
- Create: `plugin/src/windowsTest/java/sh3dgpu/ui/ViewerAndCreditWinTest.java`

**Interfaces:**
- Consumes: Task 1's two units; `GpuPhotoController.savedImage()`, `imageIsPanorama()`.
- Produces: package-private `JButton openButton()`, `void setOpener(SystemOpener)` (default `SystemOpener.DESKTOP`), `CompletableFuture<Path> openInViewer()` in `GpuPhotoDialog`.

- [ ] **Step 1: Add the texts:**

```properties
GPU_PHOTO.openInViewer=Open in viewer
GPU_PHOTO.openInViewerTip=Opens a temporary copy in your image viewer. Use Save\u2026 to keep the image.
GPU_PHOTO.openFailed=The image could not be opened in a viewer. Save it with Save\u2026 and open the file yourself.\nDetails: {0}
GPU_PHOTO.openUnsupported=This system cannot open images from Sweet Home 3D. Save it with Save\u2026 and open the file yourself.
```

- [ ] **Step 2: Write the failing Windows tests**, with a scripted renderer (the pattern of `PointsOfViewDialogWinTest`, no GPU work) and a recording `SystemOpener`:

```java
@Test void openIsOnExactlyWhenSaveIs()                    // before a render, while it runs, after done
@Test void openHandsTheViewerACopyInTheJobFolder()        // opener got one path; its parent is the job folder; it is not final.png
@Test void saveOpenAndBrightnessAreOffWhileTheCopyIsWritten() // opener blocks on a latch: all off, a second click opens nothing; then all on
@Test void aFailedOpenSaysSoAndTheButtonsComeBack()       // opener throws IOException: openFailed is shown, plugin.log has a line
@Test void aDeletedJobFolderSaysSo()                      // the folder is deleted first: openFailed, the opener is not called
@Test void theButtonRowFitsTheDialog()                    // every button's bounds lie inside the content pane after pack()
```

- [ ] **Step 3: Run** `plugin/tools/windows_test.sh --select ViewerAndCreditWinTest`. Expected: does not compile, `openButton()` is missing.
- [ ] **Step 4: Implement.** The button goes straight after Save…. `openInViewer()` shares `saving` and the off/on handling with `saveTo`, so that logic is extracted, not copied. The copy and `open` run on a daemon thread named "Sunroom open image". `UnsupportedOperationException` shows `openUnsupported`; any other failure shows `openFailed`. Both show as `saveEnded` shows its message.
- [ ] **Step 5: Run** the Windows class, then `./gradlew build`. Expected: both pass (`PackagePropertiesTest` checks the new keys).
- [ ] **Step 6: Commit** `GPU Photo: Open in viewer beside Save… (BL-154)`.

### Task 3: The LuxCoreRender credit in both windows

**Files:**
- Create: `plugin/src/main/java/sh3dgpu/ui/CreditLink.java`
- Modify: `GpuPhotoDialog.layOut`, `PointsOfViewDialog.layOut` and their `Key` classes, `package.properties`
- Test: `ViewerAndCreditWinTest`

**Interfaces:**
- Consumes: `SystemOpener.browse(URI)`.
- Produces: `final class CreditLink extends JButton` with `CreditLink(String text, URI address, SystemOpener opener)`, drawn as a link (no border, hand cursor, focusable, so the keyboard works); package-private `CreditLink creditLink()` in both dialogs. The address is the constant `CreditLink.LUXCORE = URI.create("https://luxcorerender.org")`.

- [ ] **Step 1: Check the address** by opening it (web fetch). It answered 403 to `curl` on 29 Dec. If the site is down for a browser too, use `https://github.com/LuxCoreRender/LuxCore` here and in Task 4, and say so in the report.
- [ ] **Step 2: Add** `GPU_PHOTO.renderedWith=Rendered with LuxCoreRender`; the points-of-view window reads the same key.
- [ ] **Step 3: Write the failing tests:**

```java
@Test void bothWindowsShowTheCreditBeforeAnyRendererStarts()  // text "Rendered with LuxCoreRender", showing, inside the content pane
@Test void aClickOpensLuxCoresSite()                          // opener.browse got CreditLink.LUXCORE, once
@Test void withNoBrowserTheAddressIsInTheTooltip()            // opener throws: no exception escapes; the tooltip is the address, before and after
```

- [ ] **Step 4: Run them, expect failure; implement.** The link has its own row under the buttons, at the line's end, in both windows. `browse` runs off the event thread, and a failure adds one line to `plugin.log`.
- [ ] **Step 5: Run** `ViewerAndCreditWinTest`, `PointsOfViewDialogWinTest` and `./gradlew build`. `PointsOfViewDialogWinTest` needs a 0.15.1 renderer: if the PC still has an older one, use the temporary-root recipe of CLAUDE.md's "Plugin tests on Windows" row, but only with Suhayb's OK, because its prewarm uses the GPU. Otherwise report the class as not run.
- [ ] **Step 6: Commit** `LuxCoreRender credited in both render windows (BL-263)`.

### Task 4: The README, its images and the user guide

**Files:**
- Create: `docs/images/` with `example7-day.jpg`, `example7-night.jpg`, `example7-dof.jpg`, `modern-flat.jpg`, `tiny-flat.jpg`, `alps-hotel.jpg`, `alps-hotel-dining-room.jpg`
- Modify: `README.md`, `docs/user-guide.md`, `REUSE.toml`, `LICENSE`

- [ ] **Step 1: Make the images** from `%LOCALAPPDATA%\Sunroom\compare\20261215-115721\<case>\gpu-auto.png`, cases in the order above: `example7`, `example7-night`, `example7-dof`, `modern-flat`, `tiny-flat-35m2`, `alps-hotel`, `alps-hotel-lamps-night`. 1024 × 768, JPEG quality 88, no EXIF. Check: `du -cb docs/images/*.jpg` is at most 2,000,000. Look at each one.
- [ ] **Step 2: Rights.** Add a `REUSE.toml` entry for `docs/images/**` with `LicenseRef-Golden-Renders` and its text in `LICENSES/`: renders made by Suhayb of homes from sweethome3d.com, © their authors and Space Mushrooms, published with eTeks' permission of 25 Dec 2026, not covered by the repo's licences. Add one line to `LICENSE`.
- [ ] **Step 3: Read every source of §5 again** and check each date and quotation: forum threads 2286, 11612 and 12635, feature requests #593 and #936, the 2018 engine test, and the 2020 YafaRay plug-in post. Drop what cannot be confirmed, and list it in the report.
- [ ] **Step 4: Write the README** in §4's order. The page's version is 0.9.1. The badges, each linked:

```markdown
[![Release](https://img.shields.io/github/v/release/ksuhiyp/sunroom?include_prereleases)](https://github.com/ksuhiyp/sunroom/releases)
[![Downloads](https://img.shields.io/github/downloads/ksuhiyp/sunroom/total)](https://github.com/ksuhiyp/sunroom/releases)
[![Issues](https://img.shields.io/github/issues/ksuhiyp/sunroom)](https://github.com/ksuhiyp/sunroom/issues)
[![Licences](https://img.shields.io/badge/licences-GPL--2.0--or--later%20%7C%20Apache--2.0-blue)](LICENSE)
[![Platforms](https://img.shields.io/badge/platforms-Windows%20%7C%20Linux-informational)](#what-you-need)
[![Sweet Home 3D](https://img.shields.io/badge/Sweet%20Home%203D-7.4%2B-orange)](https://www.sweethome3d.com/download/)
[![GPU](https://img.shields.io/badge/GPU-NVIDIA-76B900)](#what-you-need)
[![Donate](https://img.shields.io/badge/donate-BTCB%20(BEP20)-F7931A)](#support-the-project)
```

  The donation section, exactly:

```markdown
## Support the project

Sunroom is free. If it helps you, you can send BTCB (Bitcoin on BNB Smart Chain, BEP20) to:

    0x2cd3aee006eaa534e5c5b87126903936cbfb51ae

Use the BNB Smart Chain (BEP20) network only. Do not send native Bitcoin (BTC) to this address: it would be lost.
```

  The NVRTC block and everything under Licences keep their words. Every feature named is one `docs/user-guide.md` describes. The history is about 150 words and praises SH3D and eTeks where it is due.
- [ ] **Step 5: The user guide.** A first section "Get Sweet Home 3D" (§6); "Open in viewer" after "Save…" under "Make a photo", saying the copy is temporary; every 0.9.0 becomes 0.9.1.
- [ ] **Step 6: Check.** `render-core/.venv/bin/python plugin/tools/release_check.py`: exit 0 (`links`, `reuse`, `nvrtc_terms`, `secrets` among its checks). Every external link and badge opens. The pages show no text a stranger would not understand.
- [ ] **Step 7: Commit** `README: features, gallery, badges, history, credits, donation; the guide starts with Sweet Home 3D (BL-263)`.

### Task 5: Version 0.9.1, pin and release texts

**Files:**
- Modify: `plugin/build.gradle.kts:15`, `plugin/renderer-pin.json`, `plugin/tools/gate_check.py:52` and `plugin/tools/test_gate_check.py`, `docs/release/sourceforge-ticket.md`
- Create: `docs/release/v0.9.1.md`

- [ ] **Step 1:** Version "0.9.1" in `build.gradle.kts` and `PLUGIN_VERSION`; the gate test's names follow, and 0.9.0 joins the refused versions.
- [ ] **Step 2: Pin.** `render-core/.venv/bin/python render-core/tools/pin_renderer.py --manifest ~/backups/sunroom-release/v0.9.0/sunroom-renderer-0.15.1-manifest.json --release-tag v0.9.1`. Expected `git diff`: only `v0.9.0` → `v0.9.1` in three addresses; sizes and hashes unchanged.
- [ ] **Step 3: Release notes** in `v0.9.0.md`'s shape, starting with what is new: Open in viewer, the credit, the same renderer as 0.9.0 (nothing to download again when 0.15.1 is installed). The ticket names 0.9.1 and its page.
- [ ] **Step 4: Run** `./gradlew build` and `render-core/.venv/bin/pytest -q -p no:cacheprovider plugin/tools`. Expected: PASS, and `plugin/build/libs/Sunroom-0.9.1.sh3p` exists.
- [ ] **Step 5: Commit** `Plugin 0.9.1, renderer 0.15.1 pinned at v0.9.1; release texts`.
- [ ] **Step 6: One real look, with Suhayb's knowledge (GPU).** One Draft render of Example7 in GPU Photo on 0.9.1, then Open in viewer: Windows' own viewer shows the image. If the PC's renderer is older than 0.15.1, this moves to Suhayb's checklist.

### Task 6: Records

- [ ] **Step 1:** `docs/phase3-log.md`: "## P3-7: ready to announce" and "## Suhayb's checklist (P3-7)", which replaces P3-6's: the same parts on 0.9.1, plus "Did Open in viewer show the image?" and "Do the credit and the README read right?", as multiple choice, with CMD and PowerShell forms.
- [ ] **Step 2:** `docs/decisions.md`: 0.9.1 before the announcement; the copy in the job folder; the same zips under v0.9.1; the donation label.
- [ ] **Step 3:** CLAUDE.md's rows that name 0.9.0 as current (build, install, release check, publish, real download, GPU Photo (use), gate check); `docs/phase3-gate.md`'s rows and its announcement line.
- [ ] **Step 4:** `python3 docs/tools/check_pages.py` → `pages: ok`. **Commit** `P3-7 records`.

### After the branch (coordinator)

- [ ] **Step 1:** Whole-branch review and one fix wave. Rebuild the `.sh3p` from the final commit. Make `~/backups/sunroom-release/v0.9.1/` with it and the two zips and manifest copied from `v0.9.0/`; compare their SHA-256.
- [ ] **Step 2: STOP.** Show Suhayb the README as rendered and pictures of both windows, and ask: "Is `0x2cd3aee006eaa534e5c5b87126903936cbfb51ae` your BEP20 address, compared with your wallet?" If it is another one, it is corrected in the README, the spec and this plan, and the unpushed commits that hold the old one are rewritten before any push.
- [ ] **Step 3: STOP. Merge** on his OK, `--no-ff`. Tag `v0.9.1` locally on the merge commit; `release_check.py --assets ~/backups/sunroom-release/v0.9.1 --tag v0.9.1` exits 0. Move the SDD workspace, remove the worktree.
- [ ] **Step 4: STOP. Push and publish** on his OK: `git push origin main v0.9.1`, then at once `publish_release.py publish --tag v0.9.1 --assets ~/backups/sunroom-release/v0.9.1 --notes docs/release/v0.9.1.md`, then `publish_release.py supersede --tag v0.9.0 --by v0.9.1`.
- [ ] **Step 5:** The real download test on Windows and Linux (BL-243), then Suhayb's checklist (P3-7).
- [ ] **Step 6:** One records commit: P3-6 and P3-7 move to `done` with their merge commits; BL-154, BL-243 and BL-263 done, BL-245 if his PC reached 0.15.1; the gate page filled in. No plan is `next`: the gate is. Its go announces 0.9.1.
