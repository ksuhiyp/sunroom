# Phase 3 Plan 2 (P3-2): Photos at points of view — design

Date: 22 Dec 2026. Status: **approved by Suhayb on 22 Dec 2026**. Parent: the Phase 3 design
(`docs/superpowers/specs/2026-12-17-phase3-ship-locally-design.md`, §3 goal 5, §5 R6, §6 P3-2). Roadmap: P3-2, the
second plan of Phase 3's budget. Backlog: BL-082. Requirement: UC-38 (proposed, `docs/requirements/review.md` §4, §11).

SH3D sources are cited as `vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/<path>:LINE`, shortened here to
`<path>:LINE`.

## 1. Intent

SH3D has two photo commands: **Create photo…** and **Create photos at points of view…**. P3-1 made GPU Photo the GPU
counterpart of the first. P3-2 makes the GPU counterpart of the second, so a designer who saved points of view in a home
can get a GPU image of each in one go, without watching. This is Phase 3's goal 5: GPU Photo covers what SH3D's own two
photo commands do (video aside), for strangers in the SH3D community.

## 2. Decisions

| Topic | Decision | By |
| --- | --- | --- |
| Where it lives | **Its own window**, "GPU photos at points of view…", beside GPU Photo… in Tools and in the 3D view's right-click group. The GPU Photo dialog stays as P3-1 left it | Suhayb, 22 Dec ("a") |
| What the window does | As played back on 22 Dec (§5): views ticked at first, size and proportions shared with the home, quality as in GPU Photo, each view's own date, time and lens, one folder, files named after the views, one replace question, a live preview, a failed view skipped, a summary with Open folder | Proposed by Claude, approved by Suhayb (22 Dec, "approved") |
| How it is built | **Approach A** (§4): the window drives GPU Photo's own pieces one view at a time; no renderer change | Proposed by Claude as the one sensible way, agreed by Suhayb (22 Dec, "yes") |

## 3. Goals, non-goals, anti-goals

**Goals**

1. From a home with saved points of view, the user ticks some, picks a size, quality and format, picks a folder, and
   gets one image per ticked view in that folder, named after the view, without touching anything while it runs (R6,
   UC-38).
2. Each view is rendered as SH3D's own batch renders it: with that view's camera, date and time, and lens
   (`swing/PhotosPanel.java:643`, `home.setCamera(camera)` on a copy of the home).
3. Views that share the same scene are loaded once: from the second such view on, the renderer reuses the loaded home
   and starts within seconds (AC-40-1, AC-40-2).
4. One failed view does not stop the batch; the end says which views were saved and which failed, and why.

**Non-goals**

- A date and time or lens control in the batch window: each view keeps its own (Suhayb, 22 Dec; SH3D's batch window has
  none either, `swing/PhotosPanel.java`).
- Changing GPU Photo's own dialog, apart from the busy line naming the batch (§5.5).
- A renderer change. `MIN_RENDERER` stays "0.11.2" and the installed 0.12.0 is used.
- Reordering the views to save reloads (§5.3), a batch across several homes, or a queue of batches.
- A Fisheye projection (BL-084): a Fisheye view renders as GPU Photo renders it today.
- Video (Phase 4).

**Anti-goals (a failure even if it works)**

- The batch changing the home. It renders from a copy taken at Render…; the user may go on editing. Only a size or
  proportions change made in the batch window is written into the home, as GPU Photo writes it (P3-1, `PhotoSettings`).
  GPU Photo never saves the home file.
- Overwriting the user's files without asking, or writing anywhere but the folder the user picked (and the job folders).
- A batch deleting the job folder of an image an open GPU Photo still shows (§5.5).
- Losing what works today: GPU Photo's render, reuse, Brightness re-tone, Stop and Save… are unchanged.
- Any network use.

## 4. Approaches (how the batch is built)

**A. The window drives GPU Photo's own pieces, one view at a time** (chosen). For each ticked view: set the view's
camera on the copy of the home, export it with the existing exporter into a job folder, render it through the
session's one renderer, read the final image, save it into the user's folder. The renderer is unchanged, so there is no
new renderer version and no update for anyone. A repeat export takes 0.5 to 0.8 s on the golden homes
(`plugin/build/m3/GoldenRenderWinTest/M5-golden-*.json`, `second.export_s`); a reused scene loads in about 0.3 s, a
reloaded one in about 6 s (`load_s` there: 5.98 s for Alps Hotel, 6.27 s for Example7).

Dropped:

- **Export the home once, swap only the camera per view.** Saves under a second per view, but needs a new way to patch
  the scene file's cameras, and an aerial view and a visitor's view do not even export the same geometry: the aerial
  camera's rooms are built without ceilings (`exporter/PhotoObjectFactory.java`, from
  `j3d/AbstractPhotoRenderer.java:534-549`).
- **A renderer-side batch** (one package, several cameras, a new protocol command). It needs a renderer release that
  every user must install, just before P3-4 and P3-5 rework how the renderer is delivered, and views at different times
  would still reload the home. No gain.

## 5. Design

### 5.1 Where it opens

- **Tools → GPU photos at points of view…**, a new plugin action under GPU Photo… (`plugin/GpuRenderPlugin.java`
  `getActions`).
- **The 3D view's right-click menu:** the same action, added to GPU Photo's own group (`plugin/ViewPopupEntry.java`),
  under GPU Photo….
- Both are **greyed out while the home has no saved points of view**, and follow the home's list as it changes
  (`Home.Property.STORED_CAMERAS`), as SH3D's own action is (`viewcontroller/HomeController.java:322`).
- One window per home. Opening it again brings the open one to the front. It is not modal: the user can go on working
  in SH3D, as with GPU Photo.

### 5.2 The window

```
GPU photos at points of view — <home>
 Device:       NVIDIA GeForce RTX 3070 Ti, 8 GB, driver 621.47, LuxCore 2.10.1      (as GPU Photo's)
 Points of view:  ┌──────────────────────────┐
                  │ [x] Kitchen              │
                  │ [x] Living room          │
                  │ [x] Garden               │
                  └──────────────────────────┘
                  (Fisheye line, when a ticked view is a Fisheye)
 Size:         [ 1024 ] × [ 768 ] px   Proportions [ 3D view ▾]
 Quality:      ( ) Draft (•) Standard ( ) High ( ) Custom [ 20 ] min per view     [x] Ceiling lights
 Format:       [ PNG ▾]
 Brightness:   ───●───  +0.0 EV  [Auto]
               (live preview of the view being rendered)
               View 2 of 3: Living room — Rendering…  (progress, as GPU Photo's)
 [Render…] [Stop]                                                    [Open folder] [Close]
```

- **Device line:** the same line as GPU Photo's, from the same renderer hello. Without a usable renderer, Render… stays
  off and the line says why, as in GPU Photo. Support file… stays in GPU Photo only (Claude's call).
- **Points of view:** the home's saved points of view (`Home.getStoredCameras()`), in the home's order, each with a
  tick box. **All ticked when the window opens**, as SH3D's own (`viewcontroller/PhotosController.java`,
  `updateProperties` selects every stored camera). The list follows the home while no batch runs. Render… is off when
  none is ticked.
- **Fisheye line:** when a ticked view uses the Fisheye lens, a line says it is drawn with the Default lens at a square
  image, as GPU Photo's Fisheye line does (`PhotoSize.rendersAsDefault`, BL-084).
- **Size and Proportions:** the home's own photo width, height and proportions, as GPU Photo shows them and with the
  same rules (`PhotoSettings`, `PhotoSize`, P3-1 §5.3). They are written into the home only when the user changes them
  here, as GPU Photo writes them, so GPU Photo, Create photo and this window agree. The Proportions list is never
  disabled here: the lens is each view's own, and each view's image takes its lens's shape (§5.3).
- **Quality:** Draft, Standard, High or Custom, as in GPU Photo (P3-1 §5.2). Custom's minutes count **per view**, and
  the label says so. The choice is the one GPU Photo remembers (`QualityMemory`, `gpu-photo.properties`): one remembered
  quality for both windows, written when Render… is pressed (Claude's call).
- **Ceiling lights:** starts ticked when the home's ceiling light colour is above 0, and changes only the export, as in
  GPU Photo.
- **Format:** PNG or JPEG, JPEG at `client.jpegQuality` (0.92), as GPU Photo's Save… writes it (`ImageSaver`).
  Remembered in `gpu-photo.properties` (Claude's call).
- **Brightness:** the same −3 to +3 EV in thirds, with Auto (Claude's calls, builder check):
  - When the window opens, it starts at the value GPU Photo has for this home in this session (`ExposureMemory`).
  - A move here is stored there, so a GPU Photo opened later starts from it.
  - Neither window follows the other while both are open. GPU Photo is unchanged: it still reads the value only when it
    opens.
  - The batch takes the slider's value at Render… and puts it in every view's package. A move in GPU Photo during a batch
    does not reach the batch.
  - After a batch, a move only sets the next batch's value. Nothing is re-toned, and the saved files are not rewritten.
- **While a batch runs**, the list, size, proportions, quality, ceiling lights, format and Brightness are locked, as
  SH3D's own batch locks its controls (`swing/PhotosPanel.java:604-606`), so every image of a batch is made the same way.
- The wording is the builder's (Phase 3 design §8), plain and short, every text in `package.properties`, and recorded in
  `docs/decisions.md`.

### 5.3 A batch

**Render…**

1. Asks for a folder (a directory chooser, starting in the last folder used in this session, else the home file's
   folder, else the user's home folder).
2. Builds the file names, in the list's order, for the ticked views, as SH3D builds them
   (`swing/PhotosPanel.java:569-588`):
   - `<home name> - <view name>.<ext>`, the home name without its `.sh3d`; for a home never saved, `<view name>.<ext>`;
   - `/`, `\`, `:` and `;` become `-`, as in SH3D. GPU Photo also turns the other characters Windows forbids in a file
     name (`* ? " < > |` and control characters) into `-`, so a name SH3D would fail to save on Windows still saves
     (Claude's call);
   - two views whose names end up equal, ignoring case (Windows), get ` (2)`, ` (3)` after the second and later ones,
     so no image of the batch overwrites another (Claude's call; SH3D's would);
   - the extension is `.png` or `.jpg`.
3. If any of those files exists, asks **once** whether to replace them; No goes back to the window and nothing is
   rendered (`swing/PhotosPanel.java:589-597`).
4. Takes **one copy of the home**, on the event thread (`HomeSnapshot.take`, as GPU Photo does; SH3D clones too,
   `swing/PhotosPanel.java:617`). The ticked views are matched to the copy's own stored cameras. Edits made while the
   batch runs do not reach it.
5. Holds the renderer for the whole batch (§5.5), then renders the views **in the list's order**.

**Each view**

- The copy's camera is set to the view (`Home.setCamera`, `model/Home.java:1735`, as `swing/PhotosPanel.java:643`). A
  saved view carries its own position, direction, field of view, **date and time, and lens**
  (`viewcontroller/HomeController3D.java:208-237`, `storeCamera` duplicates the current camera), so the sun, the sky
  and the lens follow the view.
- The image size is the window's size with the view's lens shape (`PhotoSize.rendered`): the size asked for a Default
  or Depth of field view, a square for a Fisheye (drawn as Default), 2:1 for a Spherical, as SH3D's batch
  (`swing/PhotosPanel.java:652-659`) and GPU Photo do.
- The copy is exported into a new job folder and rendered, as one GPU Photo job, with the window's quality, ceiling
  lights and brightness. The live preview and the progress show as in GPU Photo, under "View N of M: <view name>".
- At `done`, `final.png` is read and saved into the user's folder in the chosen format, at once, before the next view
  starts. A Spherical view's image carries the GPano 360° tags, as GPU Photo's Save… writes them (`ImageSaver`,
  decided by the view's lens). The saved image shows in the window until the next view's first preview.
- The image saved is the finished, denoised `final.png` of a job that ran to its halt.

**Reuse.** The renderer reuses the loaded home when the scene is the same (`render-core/sunroom_render/scene_cache.py`:
the fingerprint leaves the camera, size and quality out). So, from one view to the next:

- the same date and time and the same kind of camera (both aerial, or both the visitor's) → "Using the loaded home…",
  about 0.3 s to load (§4);
- a different date and time (another sun) or a switch between an aerial view and a visitor's view (rooms with and
  without ceilings) → "Loading the scene…", about 6 s on the golden homes.

R6's "the scene is loaded once and kept" therefore holds for the views that share a scene. The order is not changed to
group them (Claude's call): the views render in the list's order, as SH3D's batch does, which is also the order the
` (2)` suffixes follow; a reload costs about 6 s.

**The end.** The status says what happened, for example "3 of 3 saved in <folder>." or "2 of 3 saved in <folder>.
Garden failed: <reason>." Each failed view is named with its reason. **Open folder** opens the folder in the system's
file browser (`java.awt.Desktop`; when that fails, the message says so and gives the path). The last image stays shown.

### 5.4 Failures, Stop and closing

- **A view fails** (export failure, renderer `error`, the renderer crashing, an unreadable `final.png`): the view is
  skipped with its reason, and the batch goes on with the next view. A crashed renderer is restarted for the next view as
  GPU Photo's next Render restarts it. If the renderer cannot be started at all, the batch ends there and the remaining
  views are named as not rendered.
- **A save fails** (the folder cannot be written, the disk is full): the batch **ends**, because the next save would
  fail too; images already saved stay, and the message names the view and why (as SH3D's batch ends on a save error,
  `swing/PhotosPanel.java:676-682`).
- **Stop** stops the running view (as GPU Photo's Stop) and renders nothing more. The stopped view's image is not
  saved, because it is unfinished (Claude's call; SH3D's batch saves nothing once stopped,
  `swing/PhotosPanel.java:676-686`). Images already saved stay. The status says how many were saved.
- **Closing the window or the home** during a batch stops it the same way. Closing SH3D stops it with the renderer, as
  GPU Photo's job is.
- **Out of memory** in SH3D's JVM while copying or exporting ends the batch with a message, never on the event thread
  as an uncaught error (the copy's side of BL-029, which P3-3 holds for GPU Photo, is handled here for the batch).

### 5.5 Sharing the renderer and the job folders

- **One renderer, one job at a time** (the session's `RendererClient`). The batch **holds the renderer from its first
  view to its end**, so no other job slips in between two views (a GPU Photo of this or another home would otherwise
  take the free slot, and the next view would find the renderer busy).
- While the batch holds it, GPU Photo of any home shows Render off and its busy line names the holder:
  "GPU photos at points of view is rendering <home>" (today it names a home only). The reverse too: while a GPU Photo
  job runs, the batch window's Render… is off and its line names that home.
- **Job folders:** each view is one job folder in the jobs root, marked as every GPU Photo job is, so the support file's
  "last job" after a batch is its last view. The keep-the-newest-`client.keepJobs` (5) prune runs after each view, as
  after a GPU Photo job, with one change: **a folder an open window still holds is not pruned and does not count toward
  the five**: the job whose image an open GPU Photo shows (its Brightness re-tones that folder's `final.npz`), and the
  job an open support window names (P3-1's I1 fix). Today a batch of five or more views would delete the folder of an
  image GPU Photo still shows, and its Brightness would then fail.

### 5.6 Texts

Every sentence a user sees in the new window, its menu entry and the busy line is a key in
`plugin/src/main/resources/sh3dgpu/plugin/package.properties`, with figures as parameters and other programs' words as
"Details: …", as P3-1 §5.6 set. The renderer's error texts and the crash advice are the ones GPU Photo uses (P3-1),
shown per failed view.

### 5.7 Versions and documents

- **Plugin:** 0.5.0 → **0.6.0** (`plugin/build.gradle.kts`, `gate_check.py`'s preflight). **Renderer:** unchanged.
- **Updated when the plan ends:** CLAUDE.md's GPU Photo row (the new window, the busy line, the held folders) and the
  plugin version and install rows; `docs/decisions.md` (this design's decisions, the file-name rules, the held folders,
  the wording); the Phase 3 design's R6 wording ("loaded once for the views that share a scene", §5.3).
- `docs/protocol-v1.md` and `docs/scene-contract.md` are unchanged.

## 6. Checks

**Proposed criteria** (to `docs/requirements/review.md`; Suhayb edits the workbook; no new threshold):

| Proposed | What |
| --- | --- |
| AC-38-1 | Given a home with saved points of view, when the user ticks K of them and renders into a folder, then K images are saved there, one per ticked view, named `<home> - <view>.<ext>`, each at the size asked in its lens's shape, each with its view's camera, date and time and lens; the home is not changed by the batch |
| AC-38-2 | Given a batch whose views share a scene (same date and time, same kind of camera), when the second and later of them render, then each reuses the loaded home (`sceneReused` true) and shows its first preview within `checks.reRenderFirstPreviewMax_s` (10 s, as AC-40-2) |
| AC-38-3 | Given a running batch, when one view fails, then the other views are still rendered and saved and the end names the failed view and why; when the user presses Stop, then nothing more is rendered or saved and the images already saved stay |

**Unit tests** (WSL, headless, with the scripted renderer GPU Photo's tests use):

- the file names: the home name, a never-saved home, each replaced character, a case-only clash, the extension;
- the replace question asked once, and No rendering nothing;
- a batch of three through a scripted renderer: three jobs in order, three files, each view's camera, time and lens in
  its package, the lens shapes, the brightness and quality in every package;
- a failed second view: views one and three saved, the end names view two;
- a save failure ends the batch; Stop during view two saves view one only; closing during a batch stops it;
- the renderer held across views: a GPU Photo render between two views is refused with the batch named;
- the prune keeps held folders and does not count them;
- every key the new code asks for exists in `package.properties`, and every key there is used (the P3-1 check).

**Windows tests** (`plugin/src/windowsTest/java`, writing only under `sunroom.out`, `sunroom.jobs` and
`sunroom.settings`):

- a new batch test: Example7 read with `HomeFileRecorder`, four saved views set on it in code (two at one date and time,
  one at another, one Spherical), rendered on Draft through the batch's controller with the real renderer client and
  exporter: four files, sizes and names right, none black, `sceneReused` as §5.3 predicts, the Spherical one with its
  GPano tags (AC-38-1, AC-38-2);
- the menu entries: present in Tools and in the right-click group, greyed out on a home with no saved views.

**Suhayb's hands-on checklist** (clickable steps automated where they can be; verdicts asked as multiple choice): open a
home with saved points of view, open the window from the right-click menu, untick one view, render into a new folder,
look at the images, render again into the same folder and answer the replace question, and press Stop during a view.

## 7. Records

**On approval:** BL-082 stays slotted in P3-2. A roadmap change-log line, and a `docs/decisions.md` row for this design.
The criteria of §6 go to `docs/requirements/review.md` as a new section.

**At the plan's checkpoint:** the Workflow's usual records.

## 8. Constraints

- CLAUDE.md's hard rules: never edit `vendor/` (cite it); read SH3D model objects on the event thread, export off it;
  Java 8 (`--release 8`); no new library.
- SH3D API as of `applicationMinimumVersion` 7.4: `Home.getStoredCameras`, `Home.Property.STORED_CAMERAS`,
  `Camera.getName`, `getTime`, `getLens` and `Home.setCamera` exist in 7.6.1; the builder checks 7.4.
- Tests never write to the user's Sunroom folder, jobs or settings (`sunroom.out`, `sunroom.jobs`,
  `sunroom.settings`).
- One GPU job at a time on the machine; check `nvidia-smi` for other GPU users before a GPU run.
- Size: one plan (M).

## 9. Left to the builder

- The window's exact wording and layout, within §5.2.
- How the batch shares GPU Photo's job code (one job's export, render, follow and final-image steps) without copying
  it, and how the renderer is held across views.
- How the held folders are told to the prune.
- How a view removed from the home while unticked, or a list that changes while the window is open, shows.
- A file name too long for the file system: cut, and how.
- The order of tasks inside the plan.
