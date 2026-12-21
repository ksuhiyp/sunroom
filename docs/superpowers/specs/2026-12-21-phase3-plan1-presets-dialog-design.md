# Phase 3 Plan 1 (P3-1): Presets and the dialog — design

Date: 21 Dec 2026. Status: draft for Suhayb's approval. Parent: the Phase 3 design
(`docs/superpowers/specs/2026-12-17-phase3-ship-locally-design.md`, §5 R3 and R7, §6 P3-1). Roadmap: P3-1, the first
plan of Phase 3's budget.

## 1. Intent

Phase 3 puts GPU Photo in front of strangers. Before the renderer download and the release, the dialog itself has to
make sense to a designer who has never seen it:

- quality choices they understand, including a custom one;
- the same proportions and date and time they set in SH3D's Create photo, which they can also change here;
- a right-click way in, next to SH3D's own photo items;
- one button that collects what a bug report needs;
- every text in one file, so the community can translate it.

The presets also stop being "placeholders". They are timed on Suhayb's GPU and documented, and High is compared with
SunFlow, as AC-21-2 asks.

## 2. Decisions

| Topic | Decision | By |
| --- | --- | --- |
| Date, time and proportions | GPU Photo gets its own date and time controls and a proportions list | Suhayb, 20 Dec |
| Lens | No lens picker. The lens still comes from Create photo | Suhayb, 20 Dec |
| Where those values go | Written into the open home the way Create photo writes them, so each window shows what the other set | Proposed by Claude, agreed by Suhayb (21 Dec, "OK") |
| How they are written | **Approach B** (§4): GPU Photo writes the values itself, copying Create photo's rules with line citations | Suhayb, 21 Dec |
| Custom | A time budget in minutes ("the best image in N minutes"), 1 to 120, with no samples field | Proposed by Claude, agreed by Suhayb (21 Dec) |
| Default quality | Opens on Standard the first time, then on the last choice, remembered across sessions | Proposed by Claude, agreed by Suhayb (20 Dec) |
| Right-click menu | As the approved 28 Nov design (`2026-11-28-gpu-photo-right-click-design.md`, BL-079) | Suhayb, 28 Nov |
| Support file | One button, one zip; the home and images only when ticked | Phase 3 design R7; contents proposed by Claude, agreed 20 Dec |
| Texts | The plugin's remaining hard-coded English that a user can see moves into `package.properties`. Renderer errors get texts there, keyed by error code. The renderer's notes stay English | Proposed by Claude, agreed 20 Dec |
| Benchmark | High at 1024 × 1024 on the example home is reported against TH-08 and TH-07, not judged pass or fail | Phase 3 design R3 |

## 3. Goals, non-goals, anti-goals

**Goals**

1. Draft, Standard, High and Custom, with each preset's halts and measured times documented in the scene contract
   (AC-21-1). Custom renders for a number of minutes the user picks.
2. GPU Photo opens with the home's own photo size, proportions (BL-080) and date and time, and lets the user change them.
   The changes land in the home as if made in Create photo.
3. GPU Photo… is in the 3D view's right-click menu (BL-079). The Tools entry stays.
4. **Support file…** writes one zip a user can attach to a bug report (R7).
5. Every text a user sees in GPU Photo and in Export Render Scene… comes from `package.properties`.
6. A timing report: each preset on the example home, and High at 1024 × 1024 against SunFlow (AC-21-2, R3).

**Non-goals**

- A lens picker (Suhayb), and a Fisheye projection (BL-084).
- Translations. Only the English file ships; the structure lets a `package_xx.properties` be added later.
- New preset values. P3-1 measures the presets and does not retune them. Any change is Suhayb's call from the
  report, made later with a source (the settings ledger's rule).
- A samples field for Custom.
- Removing **Render on CPU**, the no-GPU path and the renderer download. Those are P3-5.
- Photos at points of view (P3-2) and crash and VRAM handling (P3-3).

**Anti-goals (a failure even if it works)**

- GPU Photo saving the home file, or changing anything in the home that the user did not change in GPU Photo. The
  Phase 3 anti-goal "writing to the user's home file" holds. A change made in GPU Photo is saved only when the user
  saves, as with Create photo.
- The support file leaving the machine by itself, or holding the home or images when those boxes were not ticked.
- Losing what works today: the second Render of an unchanged home reuses the kept scene (AC-40-1, AC-40-2); Brightness
  re-tones without rendering; Stop and Save… behave as before.
- Any network use.

## 4. Approaches (how the date, time and proportions controls change the home)

The dialog looks the same either way. The choice is who applies Create photo's rules.

**A. Use SH3D's own photo controller** (`viewcontroller/PhotoController`, Create photo's controller, without its
window). The rules are SH3D's own, so a later SH3D that changes them is followed, and an open Create photo stays in step
for free. Against it:

- Constructing it writes the photo engine's name into the home's top and observer cameras when the current camera has
  none (`PhotoController.java:150-158`, `setRenderer(renderer, false)`). That is a change the user did not ask for.
- It has its own width and height logic (`AbstractPhotoController.java:144-232`), which would sit beside GPU Photo's
  `PhotoSize` and the lens shapes (`CameraExporter.imageShape`). That gives two sources of truth for the image size.

**B. GPU Photo writes the values itself, copying Create photo's rules** (chosen by Suhayb, 21 Dec). The rules are short
and cited line by line: `AbstractPhotoController.java:144-232` (proportions, width, height) and
`PhotoController.java:167-200` (time; the lens's forced shapes). For B:

- It changes only what the user changed, as GPU Photo already does: Brightness and Ceiling lights never touch the home.
- The size logic stays in one place (`PhotoSize`), and it is testable without SH3D's window classes.

Against B: a later SH3D that changes Create photo's rules is not followed (R9's check on the latest SH3D is where a
difference would show), and GPU Photo needs its own listeners to stay in step with an open Create photo.

Dropped:

- **Keeping the values GPU Photo's own.** Against Suhayb's decision that they go into the home.
- **A button that opens Create photo.** Its date and time show only from its third quality step
  (`PhotoPanel.java:651-654`, `setAdvancedComponentsVisible`), and its window carries SunFlow's settings.

## 5. Design

### 5.1 The dialog

Rows as built today (`GpuPhotoDialog.layOut()`, `GpuPhotoDialog.java:313-357`), with three changes: the device row
gains **Support file…**; the size row's "Keep 3D view proportions" box becomes a **Proportions** list; and new **Date
and time** and Custom controls are added.

```
Device:      NVIDIA GeForce RTX 3070 Ti, 8 GB, driver 566.36, LuxCore 2.10.1        [Support file…]
Size:        [ 1024 ] × [ 576 ] px   Proportions [ 16:9    ▾]   (lens size, as today)
             (Fisheye line, as today)
Date, time:  [ 21/06/2027 ] [ 14:00 ]
Quality:     ( ) Draft (•) Standard ( ) High ( ) Custom [ 20 ] min        [x] Ceiling lights
             (preview)
Brightness:  (as today)
             (status, progress, message, as today)
[Render] [Stop] [Save…]                                         [Use SH3D photo…] [Close]
```

The wording is the builder's (Phase 3 design §8), plain and short. It is recorded in `docs/decisions.md`.

### 5.2 Quality

- **Draft, Standard, High** are as today: `config/tunables.json` `presets`, sent as the render message's `preset`.
- **Custom** is a minutes field from 1 to 120, step 1, starting at 20. It is enabled only while Custom is chosen.
  Custom sends **no `preset`**. The package's `quality` block carries `preset` `"custom"`, `haltSamples` null,
  `haltTime_s` = minutes × 60 and `maxPathDepth` = High's (`presets.high.maxPathDepth`). `denoise` and `device` are
  as today.
- **No renderer change is needed.** Renderer 0.11.2 and later already render this:
  - without a `preset` the halts come from the package (`engine.py:479-481`, protocol §5 "Halts");
  - an unset sample halt is left out (`engine.py:520-521`);
  - progress counts toward the time (`engine.py:1129-1133`), and `frame.target` is 0 (protocol §3.3);
  - the schema allows `custom` and a null `haltSamples` (`schema/sh3d_render.schema.json:290-300`).
  - A change of halt does not reload the kept scene: the scene's fingerprint leaves quality out (`scene_cache.py`).
- The minutes are **rendering minutes**. Like the presets' time halts, they count from the end of the GPU's kernel
  preparation (protocol §5, R-T7d), so loading the scene comes on top.
- A night package (sun off) gets `render.nightSampleFactor` times the time, as every preset does (×1 today).
- With no sample target, the samples figure shows the count alone (today it shows `n/target`).
- `ExportOptions` (today it rejects anything but the three presets, `ExportOptions.java:61-62`), `RenderRequest` (a
  preset name only, `RenderRequest.java:34-42`) and `RenderJsonWriter.quality` (`RenderJsonWriter.java:196-201`)
  learn to carry a custom time.
- **Default and memory.** The first time, the dialog opens on Standard; `DEFAULT_PRESET` is `"draft"` today
  (`GpuPhotoDialog.java:97`). After that it opens on the last choice and the last minutes, for every home. Both are
  kept in a small `java.util.Properties` file in the Sunroom folder (`<Sunroom root>/gpu-photo.properties`,
  `SunroomFolders.root`), written when Render is pressed. Nothing goes in the registry. An unreadable or missing file
  means the defaults, with a line in the log. Tests point the root at their own folder, never the user's.
- Ceiling lights still starts from the home, as today, and Brightness stays per home for the session, as today.

### 5.3 Size, proportions, date and time

**On opening**, the dialog reads the home:

- the stored photo width and height (`HomeEnvironment.getPhotoWidth/Height`);
- the stored proportions (`getPhotoAspectRatio`), which GPU Photo never reads today (BL-080);
- the current camera's time and lens (`home.getCamera()`).

The height follows SH3D's rules for the chosen proportions: the 3D view's shape for "3D view" (`PhotoSize` already
copies it), the ratio for a fixed one, and free typing for Free (`AbstractPhotoController.java:144-232`).

**Proportions** offers SH3D's `AspectRatio` values (`model/AspectRatio.java:26-34`): 3D view, Square, 4:3, 3:2, 16:9,
2:1, 2.4:1 and Free. Free replaces today's unticked "Keep 3D view proportions" box. While the lens is Fisheye or
Spherical, the list is disabled, as Create photo disables it (`PhotoPanel.java:668-673`). The lens-size label shows the
shape the lens makes, as today.

**Date and time** are two spinners in the machine's time zone, converted to and from the camera's UTC time exactly as
Create photo converts them (`PhotoPanel.java:295-370`, `Camera.convertTimeToTimeZone`). They are always shown. Create
photo shows them only from its third quality step, because SunFlow's lower levels have no sun; GPU Photo always renders
the sun.

**Writes**, each when the user changes the control, as Create photo does them:

| Control | Written to | Create photo's rule |
| --- | --- | --- |
| Width, height | `home.getEnvironment().setPhotoWidth/Height` | `AbstractPhotoController.java:170-232` |
| Proportions | `home.getEnvironment().setPhotoAspectRatio` | `AbstractPhotoController.java:144-160` |
| Date and time | `home.getCamera().setTime` (the current camera only) | `PhotoController.java:167-178` |

- Writing width and height is Claude's call. Create photo writes them, so without it the two windows would disagree on
  the size.
- SH3D itself marks each of these writes as an unsaved modification (`HomeController.java:696-730`: the proportions
  always, the width and height unless the proportions are 3D view, the time and lens of either camera). The user is
  asked to save on close, as after Create photo.
- Quality is **not** written: the home's `photoQuality` is SH3D's four-step slider, which has nothing to do with GPU
  Photo's presets. Ceiling lights stays export-only, as today.

**Staying in step.** GPU Photo listens to the home's photo width, height and proportions, to the cameras' time and lens,
and to the home switching camera (`Home.Property.CAMERA`). That way a change made in an open Create photo, or a switch
between the aerial and the virtual visitor's view, shows in GPU Photo. Its own writes must not loop: Create photo
removes its listener around its write (`PhotoController.java:172-176`).

**Effects on rendering.** A new time moves the sun, so the next Render reloads the scene ("Loading the scene…"), as a
Ceiling lights change does today. A size or proportions change does not reload. A change made while a job runs applies
to the next Render, as a size change does today.

### 5.4 Right-click menu

Built as the approved 28 Nov design (`docs/superpowers/specs/2026-11-28-gpu-photo-right-click-design.md`):

- its own group between separators, under Create video… and above Export to OBJ format…;
- added after the home's window is built, through the 3D view's `getComponentPopupMenu()`;
- the same action as Tools → GPU Photo…;
- skipped quietly when the menu is not found.

### 5.5 Support file

- **The last job** is the newest marked job folder in the jobs root, whichever home and session it came from: after a
  crash or a restart, the job that failed is still there. The support window names it (its home and time), so the user
  sees what a ticked box would add (Claude's call, builder check).
- **Support file…** on the device row opens a small window. It lists what the zip holds and has two boxes, both
  unticked:
  - **Add the last scene**: the last job's package, `.sh3d_render.json` and `.glb`, i.e. the home's geometry,
    materials and textures as exported;
  - **Add the last images**: the last job's `final.png` and `preview.png`.
- The zip always holds:
  - `about.txt`: plugin version; the renderer and LuxCore versions from the hello, or "not started"; SH3D version;
    Java version and vendor; OS name, version and architecture; the device line as shown; and, when this dialog has
    shown one in this session, its last status and message;
  - `nvidia-smi.txt`: the output of `nvidia-smi`, run with a 10 s timeout, or why it could not run;
  - the renderer's `logs/renderer-stderr.log` (its last 5 MB);
  - the last job's `renderer.log`;
  - the plugin's own failure traces. Today they go to SH3D's console through `printStackTrace` (`GpuPhotoAction.java:68`,
    `GpuPhotoController.java:270`, `ExportSceneAction.java:93`, among others), which no zip can reach. They move to a
    log under `<Sunroom root>/logs` (Claude's call, builder check).
- A missing part is named as missing in `about.txt`.
- It is built by the plugin from files, so it works when the renderer never started, failed or is not installed.
- The user's home folder is replaced by `~` in every text the plugin writes into the zip (Claude's call; the release is
  public and logs carry `C:\Users\<name>`).
- It is saved where the user picks, with a file chooser, as `sunroom-support-<yyyyMMdd-HHmmss>.zip`. Nothing is sent
  anywhere.
- The format is recorded in `docs/decisions.md` (Phase 3 design §8).

### 5.6 Texts

- **Rule** (Claude's call, builder check): every sentence a user can see in GPU Photo, its support window and Export
  Render Scene… comes from `plugin/src/main/resources/sh3dgpu/plugin/package.properties`. Lines written only to logs
  stay English. Two cases:
  - **A message the plugin composes itself** is a key, with its figures as parameters, so a translator gets the whole
    sentence. Examples: the client's kill reasons, such as "The renderer sent no hello within 60 s"
    (`RendererClient.java`, about 36 literals), and the `RendererUnavailableException` messages.
  - **Text that comes from elsewhere** follows a keyed sentence as "Details: …", in English, because a bug report needs
    it. Examples: an exception's own message (the exporter's, a read or save error's, `failure.toString()` in Export
    Render Scene…'s `failedMessage`), the renderer's error message, and the hello's notes on the device line.
- **Where this reaches:** `GpuPhotoAction`'s failure reason (`GpuPhotoAction.java:69`), the re-tone failure
  (`GpuPhotoController.java:651`), the dialog's own (`GpuPhotoDialog.java:693`), `exportFailed`, `finalUnreadable`,
  `saveFailed`, and Export Render Scene…'s `failedMessage` and report lines. The details also go to the log.
- **Renderer errors** (protocol §4): `out-of-memory` (it has a text already), `no-device`, `bad-scene`, `internal`, and a
  generic text for a code the plugin does not know. Each is followed by the renderer's own words as "Details: …" in
  English, which a bug report needs (today `RENDER_FAILED` embeds them, `GpuPhotoController.java:591-592`).
- The renderer's `done.notes` stay English, as today.

### 5.7 Preset timing and the High benchmark

- **What is timed:** the example home, golden `example7`, at its stored camera, rendered through GPU Photo's controller
  with the real renderer client and exporter, as `GoldenRenderWinTest` does it.
- **Each timed run loads the scene fresh**, in a new renderer process. LuxCore's GPU kernels are already in their disk
  cache, so no run pays the first-ever compile. A renderer kept across runs would reuse its scene from the second run on
  (the fingerprint leaves quality and size out), which would mix two cases in one median (Claude's call, builder
  check). The runs:
  - Draft, Standard and High;
  - at 1024 × 768 (the gate's size) and 1024 × 1024 (AC-21-2);
  - three runs each, the median reported.
- **What each run records:**
  - Render → final image, as GPU Photo shows it (export, load, render, denoise). This is the **headline figure** against
    TH-08 and TH-07: it is like with like with SunFlow, whose time includes its own scene export
    (`docs/phase0-results.md:29`);
  - each part on its own;
  - the samples reached and which halt ended it (samples or time).
- **Also reported, not as the headline:** for each preset and size, one second Render of the same home in the same
  renderer, which reuses the kept scene (what a user sees from their second image on); and render + denoise alone (the
  figure Phase 0 compared, 18–25 s at 1024 px).
- **SunFlow:** SH3D's photo at its best quality (level 4) at 1024 × 1024 on the same camera, once, through
  `ReferenceRenderer` as `ComparisonWinTest` renders it. Its time counts its own export, as Phase 0's did (248.1 s).
- **The report** is one JSON and a section of a new `docs/phase3-log.md`. AC-21-2 compares High at 1024 × 1024 with
  TH-08 (120 s, a placeholder) and with TH-07 (a 10× speed-up, proposed). Both are **reported, not judged**: a miss goes
  to Suhayb to re-set the thresholds (Phase 3 design R3).
- **Scene contract §9:** "placeholders until the Phase 0 benchmark" goes. The table gains the measured times, and the
  `custom` row says what GPU Photo's Custom sends (time only, High's depth).
- One GPU job at a time; check `nvidia-smi` for other GPU users before the run (Phase 3 design §7).

### 5.8 Versions and documents

- **Plugin:** 0.4.3 → **0.5.0** (`plugin/build.gradle.kts`). **Renderer:** unchanged, so `MIN_RENDERER` stays
  "0.11.2" and the installed 0.12.0 is used.
- **Updated when the plan ends:**
  - CLAUDE.md's GPU Photo row and the plugin version and install rows;
  - the gate tool's expected plugin version (`gate_check.py` preflight);
  - scene contract §9;
  - `docs/decisions.md` (approach B, Custom as minutes, Standard as the default, the writes into the home, the
    support file's format, the dialog wording).
- `docs/protocol-v1.md` is unchanged: its "a custom halt goes in the JSON" already covers Custom.

## 6. Checks

- **Unit tests** (WSL, headless):
  - the custom quality block (schema-valid, through `validateTestPackages`) and the render request without a preset;
  - `PhotoSize` for each proportion, Free, and the lens-forced shapes;
  - the date and time conversion against `PhotoPanel`'s rule;
  - the settings file: written, read, unreadable;
  - the support zip from a fixture Sunroom folder: its entries, both boxes, the `~` replacement, missing parts;
  - every key the plugin asks for exists in `package.properties`, and every key there is used.
- **Windows tests:**
  - the right-click entry (from the 28 Nov design);
  - GPU Photo opening with a home's 16:9 proportions and its date and time;
  - a change in GPU Photo seen by the home, and a change to the home seen by GPU Photo;
  - one short Custom render (1 minute) ending `done`, with time as its halt;
  - the second-render reuse (AC-40-1, AC-40-2) and Brightness still working, through `m3_check.py --golden`.
- **The timing report** (§5.7), on Suhayb's GPU.
- **Suhayb's hands-on checklist:**
  - open a home with a 16:9 photo set in Create photo, and see GPU Photo open at 16:9;
  - change the time in GPU Photo, then see it in Create photo;
  - right-click the 3D view;
  - render on Custom;
  - save a support file and look inside.

  Clickable steps are automated where they can be; verdicts are asked as multiple choice.

## 7. Records

**On approval:**

- BL-081 is slotted into P3-1, status `planned`. Its note says the lens picker is not built (Suhayb, 20 Dec 2026), so
  the item closes with P3-1 for proportions and date and time.
- BL-031, BL-079 and BL-080 stay slotted in P3-1.
- A roadmap change-log line, and a `docs/decisions.md` row for this design.

**At the plan's checkpoint:** the Workflow's usual records.

## 8. Constraints

- CLAUDE.md's hard rules: never edit `vendor/` (cite it); read SH3D model objects on the event thread; Java 8
  (`--release 8`); no new library.
- SH3D API as of `applicationMinimumVersion` 7.4. Everything used here (`AspectRatio`, `getPhotoAspectRatio`,
  `Camera.convertTimeToTimeZone`, `getComponentPopupMenu`) exists in 7.6.1; the builder checks 7.4.
- Tests never write to the user's Sunroom folder or jobs (`sunroom.jobs`, a test root for the settings file).
- Size: one plan (M). It is at the top of M. If it outgrows one plan, the split is Suhayb's call (the budget is his).

## 9. Left to the builder

- The dialog's exact wording and spacing, and the support window's layout.
- How a proportions value the plugin has no label for (a later SH3D's) is shown. It must be kept, not overwritten,
  unless the user changes it.
- The listener wiring and how the dialog's own writes avoid loops.
- Whether the timing runs as a new Windows test class or as a mode of `m3_check.py`, and the JSON's shape.
- The order of tasks inside the plan.
