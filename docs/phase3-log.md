# Phase 3 log

Running notes for Phase 3 (design: `docs/superpowers/specs/2026-12-17-phase3-ship-locally-design.md`). One section per
plan. The renderer's protocol as built is in `docs/protocol-v1.md`; Phase 2's log is `docs/phase2-log.md`.

## P3-1: preset timing

Dates: 22 Dec 2026. Plan: `docs/superpowers/plans/2026-12-21-phase3-plan1-presets-dialog.md`, Task 10; design §5.7:
`docs/superpowers/specs/2026-12-21-phase3-plan1-presets-dialog-design.md`. Code: branch `p3-1-presets-dialog` (a
worktree; it merges into `main` only with Suhayb's OK), the test
`plugin/src/windowsTest/java/sh3dgpu/ui/PresetTimingWinTest.java` (tags `slow`, `AC-21-1`, `AC-21-2`). Machine:
Suhayb's Windows PC (AMD Ryzen 9 5900X, NVIDIA GeForce RTX 3070 Ti 8 GB, driver 621.47), driven from WSL2 through
interop; installed renderer 0.12.0, plugin 0.4.3 (the classes of this branch, staged). Before the run `nvidia-smi`
showed no compute app and 4 % GPU utilisation, the CPU was at 1 to 8 %, and nothing else was started on the machine
while the test ran. The figures are reported, not judged (Phase 3 design R3).

**What was timed.** The golden home `example7`, at its stored observer camera and with its own Ceiling lights setting
(off: `golden/scenes.json`), rendered through GPU Photo's controller with the real renderer client and the real
exporter, as `GoldenRenderWinTest` renders it: Draft, Standard and High at 1024 × 768 and 1024 × 1024, three runs each.

- Every timed run has a new renderer process and a new controller, so each is the first Render of a session: the scene
  is built, never reused (`sceneReused` false in all 18). One Draft render at 320 × 240 on a throwaway renderer came
  first and is not recorded, so no timed run pays the first-ever compile of the GPU kernels.
- After the third run of a size and preset, Render was clicked again on that renderer with nothing changed: the
  scene was reused (`sceneReused` true in all 6) and its total is the `reused` figure.
- `total_s` is Render to the dialog showing "Done", as the user waits. It is the headline figure: SunFlow's time
  counts its own scene export too (`docs/phase0-results.md`, line 29). `export_s` is Render to the render message sent
  (the snapshot and the export), `load_s`, `render_s` and `denoise_s` are the renderer's own `done.times`.
- SunFlow level 4 (SH3D's photo at its best quality, `ReferenceRenderer`, SunFlow quality `HIGH`) rendered the
  home once at 1024 × 1024 on a snapshot clone, after the GPU runs, timed fresh (not the comparison cache), in a test
  JVM with `-Xmx6144m`. Its image was `plugin/build/windows-out/preset-timing-sunflow.png` (git-ignored, and gone
  with the next `windows_test.sh` run; not committed).
- The full run took 14 min 7 s (847 s) and ended `done` on the GPU, not stopped, at the size asked for, in every
  render. Every render ended by its sample halt, never by the time cap.

Run file: `docs/audit/p3-1-preset-timing.json` (the recorded file, copied unchanged from `sunroom.out` after the run and
committed on 22 Dec 2026, because every `windows_test.sh` run empties `plugin/build/windows-out`; a new run writes
`plugin/build/windows-out/preset-timing.json`, git-ignored, by `plugin/tools/windows_test.sh --select
PresetTimingWinTest --timeout 5400`). All its runs are in the last table below.

### Medians of three runs (seconds)

| Size | Preset | Export | Load | Render | Denoise | Render → image | Samples (target) | Range of Render → image |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1024 × 768 | Draft | 0.787 | 6.415 | 6.222 | 1.742 | **16.305** | 28 (16) | 16.216 to 16.448 |
| 1024 × 768 | Standard | 0.716 | 6.423 | 10.844 | 1.75 | **20.916** | 65 (64) | 20.868 to 21.498 |
| 1024 × 768 | High | 0.776 | 6.406 | 19.93 | 1.786 | **30.242** | 135 (128) | 29.159 to 30.817 |
| 1024 × 1024 | Draft | 0.703 | 6.387 | 6.841 | 2.458 | **17.596** | 21 (16) | 17.578 to 17.709 |
| 1024 × 1024 | Standard | 0.704 | 6.373 | 15.063 | 2.41 | **25.874** | 70 (64) | 25.725 to 26.337 |
| 1024 × 1024 | High | 0.698 | 6.366 | 26.591 | 2.364 | **37.425** | 135 (128) | 36.976 to 38.495 |

- Render → image is a little more than the four parts added: 1.1 to 1.4 s of the renderer reading the package, its
  first pass and GPU Photo reading the final image and showing it.
- A render takes more samples than its halt: 62.5 to 75 % more at Draft at 1024 × 768, 31.3 % more at 1024 × 1024, 0
  to 9.4 % more at Standard and 0 to 12.5 % more at High (runs 1 to 3; `samples` per run in the last table).
- Render plus denoise alone, the figure Phase 0 compared (design §5.7): Draft 7.96 s and 9.30 s, Standard 12.59 s and
  17.47 s, High 21.72 s and 28.96 s, at 1024 × 768 and 1024 × 1024. Phase 0 measured 18.3 s for 64 spp with guided
  OIDN at 1024 × 1024 (Standard's samples; 17.47 s now) and 24.5 s for 128 spp with unguided OIDN.

### The second Render of the same home (the scene reused), seconds

| Size | Draft | Standard | High |
| --- | --- | --- | --- |
| 1024 × 768 | 9.571 | 15.309 | 24.139 |
| 1024 × 1024 | 11.825 | 19.865 | 30.626 |

The renderer's load drops from 6.4 s to 0.32 s; a second image of an unchanged home is 5.6 to 6.8 s faster than the
first (AC-40-2).

### SunFlow level 4, Example7 at 1024 × 1024

**256.162 s** (one render, `ReferenceRenderer.render` with SunFlow, level 4, camera and Ceiling lights setting of the
home; Phase 0 measured 248.1 s on the same machine, `docs/phase0-results.md`).

### AC-21-2: High at 1024 × 1024 against TH-08 and TH-07

| Figure | Value | Bar | Result |
| --- | --- | --- | --- |
| High, Render → image, median of three | 37.425 s | TH-08: 120 s (`config/thresholds.json`) | within it |
| SunFlow level 4 over High | 256.162 / 37.425 = **6.845 ×** | TH-07: at least 10 × | **under it** |

Reported, not judged (R3). The same figures, other ways:

- High's render plus denoise alone, 28.955 s, is 8.85 × faster than SunFlow's total, also under 10 ×.
- Standard's Render → image, 25.874 s, is 9.90 × faster; its render plus denoise alone, 17.473 s, is 14.66 ×. Phase 0's
  13.5 × was Standard's samples (64 spp), not High's (128 spp).
- High would need a Render → image of 25.6 s or less for 10 ×. Phase 0's suggestion for TH-08, 25 s
  (`docs/requirements/review.md` §2), is not what High costs through GPU Photo: 37.4 s.
- Of High's 37.4 s, 6.4 s is the scene load and 2.4 s the denoise; neither shrinks with the samples.

Both thresholds are the workbook's, which Suhayb edits: the proposal for TH-07 and TH-08 is in
`docs/requirements/review.md` §7 (P3-1, 22 Dec 2026).

### Every run (seconds)

Run 4 is the second Render on run 3's renderer, with the scene reused. Every run ended by its samples.

| Size | Preset | Run | Export | Load | Render | Denoise | Render → image | Samples |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1024 × 768 | draft | 1 | 0.865 | 6.415 | 6.354 | 1.72 | 16.448 | 28 |
| 1024 × 768 | draft | 2 | 0.787 | 6.381 | 6.222 | 1.809 | 16.305 | 26 |
| 1024 × 768 | draft | 3 | 0.719 | 6.476 | 6.174 | 1.742 | 16.216 | 28 |
| 1024 × 768 | draft | 4 | 0.747 | 0.318 | 5.697 | 1.778 | 9.571 | 28 |
| 1024 × 768 | standard | 1 | 0.716 | 6.461 | 10.844 | 1.749 | 20.916 | 65 |
| 1024 × 768 | standard | 2 | 0.75 | 6.404 | 11.542 | 1.75 | 21.498 | 67 |
| 1024 × 768 | standard | 3 | 0.716 | 6.423 | 10.79 | 1.853 | 20.868 | 64 |
| 1024 × 768 | standard | 4 | 0.784 | 0.316 | 11.434 | 1.744 | 15.309 | 65 |
| 1024 × 768 | high | 1 | 0.994 | 6.396 | 19.93 | 1.818 | 30.242 | 135 |
| 1024 × 768 | high | 2 | 0.776 | 6.409 | 20.735 | 1.754 | 30.817 | 138 |
| 1024 × 768 | high | 3 | 0.756 | 6.406 | 19.1 | 1.786 | 29.159 | 128 |
| 1024 × 768 | high | 4 | 0.75 | 0.322 | 20.297 | 1.752 | 24.139 | 136 |
| 1024 × 1024 | draft | 1 | 0.703 | 6.447 | 6.86 | 2.482 | 17.709 | 21 |
| 1024 × 1024 | draft | 2 | 0.7 | 6.387 | 6.798 | 2.458 | 17.578 | 21 |
| 1024 × 1024 | draft | 3 | 0.704 | 6.362 | 6.841 | 2.441 | 17.596 | 21 |
| 1024 × 1024 | draft | 4 | 0.705 | 0.318 | 7.246 | 2.36 | 11.825 | 20 |
| 1024 × 1024 | standard | 1 | 0.732 | 6.359 | 15.063 | 2.481 | 25.874 | 68 |
| 1024 × 1024 | standard | 2 | 0.7 | 6.397 | 14.973 | 2.41 | 25.725 | 70 |
| 1024 × 1024 | standard | 3 | 0.704 | 6.373 | 15.592 | 2.36 | 26.337 | 70 |
| 1024 × 1024 | standard | 4 | 0.734 | 0.319 | 15.183 | 2.432 | 19.865 | 69 |
| 1024 × 1024 | high | 1 | 0.698 | 6.356 | 26.591 | 2.488 | 37.425 | 135 |
| 1024 × 1024 | high | 2 | 0.682 | 6.46 | 27.761 | 2.364 | 38.495 | 144 |
| 1024 × 1024 | high | 3 | 0.712 | 6.366 | 26.297 | 2.335 | 36.976 | 133 |
| 1024 × 1024 | high | 4 | 0.765 | 0.33 | 25.893 | 2.461 | 30.626 | 132 |

### How to run it again

`plugin/tools/windows_test.sh --select PresetTimingWinTest --timeout 5400` (about 14 minutes; the script gives this
class `-Xmx6144m` for SunFlow's 2.7 GB). Check `nvidia-smi` for other GPU users first, and run nothing else on the
machine meanwhile. `-Dsunroom.presetTiming.quick=true` runs one size, Draft, one run and no SunFlow, to see the test
work; it writes `preset-timing-quick.json`, never the real file. Times are never asserted: only that every render ended
`done` on the GPU, not stopped, at the size asked for, and that a timed run built its scene and a second one reused it.

## P3-1: findings

Found while P3-1 was built; each is in `docs/backlog.html` with priority and size, slot null (Workflow rule 2). Dates: 22
Dec 2026.

- **BL-200** (P3, S): `Plan2ChecklistWinTest` assumes rent-A9's ceiling light is on, but the frozen copy of 3 Dec has it
  off, so the test exits 1 on 5 ceiling rules. Pre-existing since cc35ee3 (20 Nov); its step g (the home unchanged, not
  modified) passes. Found in Task 4.
- **BL-201** (P3, S): Windows tests that start a renderer through `RendererClient` append to the user's real
  `%LOCALAPPDATA%\Sunroom\logs\renderer-stderr.log`, and the support zip `GpuPhotoDialogWinTest` makes reads the user's
  real logs folder, not the stage's. Found in Tasks 5 and 9.
- **BL-202** (P2, S; the public release sends support files to strangers): the support zip's redaction misses the 8.3
  short name (`C:\Users\ABCDEF~1`), a `/mnt/c/Users/...` path, `\uXXXX` JSON escapes of a non-ASCII user name, the
  drive-less `\Users\Name` (`%HOMEPATH%`) and `%5C`-encoded paths; the user name alone is not hidden. Found in Task 8;
  the limit is written in `docs/decisions.md` (22 Dec 2026).
- **BL-203** (P3, S): the support zip runs a bare `nvidia-smi`; on Windows the launcher's folder and the current folder
  are searched before System32. Prefer `%SystemRoot%\System32\nvidia-smi.exe` when it exists. Found in the final review.
- **BL-204** (P3, S): the support zip never holds `plugin.log.old`; after the 5 MiB rotation the failure being reported
  may be there. Add its tail when the current log is small. Found in the final review.
- **BL-205** (P2, S; before P3-6): plain words for the why.* texts a stranger reads (“hello”, “protocol v1”, “bye”) and
  for “After installing the renderer, restart…” when an installed renderer crashed (P3-5 reworks that path). Found in
  the final review.
- **BL-206** (P3, S): the final review's small items, one clause each (m7, m13, m14, m3, m15, m23, m24, m25, m27, m28,
  m29, m30, m38, m40, m42, m43, m44, m49, and keyboard mnemonics and accessibility names of the new controls).
- **BL-207** (P3, S): the fix wave's re-review leftovers. `PluginLog.session()` can throw on an unusable
  `LOCALAPPDATA`, which would skip the new one-line IOException logs' `post(notSent)` or `saveEnded`. A locked
  `plugin.log.old` lets `plugin.log` grow past 5 MiB. GPU Photo's 12- or 24-hour clock reads the format locale where
  Create photo reads the default locale. A few failure paths have no test. Found in the re-review of the final fix wave.

## P3-1: the coordinator's rulings

Taken by the coordinator while running the plan (the execution ledger was git-ignored and is deleted), each with what it
costs if wrong.

- **R1.** Line numbers in the plan are as of 85096ce; every task finds its sites by content. Cost if wrong: none.
- **R2.** `SunroomFolders.SETTINGS_PROPERTY` (`sunroom.settings`): when set, `gpu-photo.properties` and `plugin.log` go
  there; `windows_test.sh` sets it to the stage folder and refuses a user-given one, so a Windows test never overwrites
  the remembered quality or writes `plugin.log` in the user's Sunroom folder. Cost if wrong: one extra property.
- **R3.** The support window's save chooser is `SupportWindow.fileChooser` (a save-mode `JFileChooser` that asks before
  replacing a file), held by the dialog as a function with a test setter; the zip reads the jobs folder GPU Photo really
  uses and the logs folder. Cost if wrong: trivial rework.
- **R4.** Task 5 wrote the decisions row on how the right-click entry finds Export to OBJ; Task 11 only checked it.
  Cost: none.
- **R5.** If the one-minute Custom render missed its bound because of what `render_s` measures, the figures were to be
  reported, not the bound widened. It did not miss (60.41 s). Cost: none.
- **R6.** Commit trailers name the model that wrote each commit; no history rewrite. Cost: none.
- **R7.** The renderer path's origin (`sunroom.renderer`, `SUNROOM_RENDERER` or the install folder) stays an English
  argument in two renderer-missing texts: it names technical identifiers. Cost if wrong: one small follow-up (BL-205's
  wording pass).
- **R8.** Gradle's `test` and `integrationTest` set `sunroom.settings` to `plugin/build/test-settings`, so a WSL unit test
  never writes the user's Sunroom folder. Cost if wrong: small.
- **R9.** `GPU_PHOTO.finalUnreadable` takes the image's path as a parameter of its sentence, not after "Details:" (spec
  §5.6). Cost: none.
- **Custom's memory** is written when Render is pressed (spec §5.2), not when the dialog closes; the checklist follows the
  spec. Cost if wrong: one checklist step's wording.
- **The final review's triage** was taken as written: one fix wave for the Important finding and the cheap minors, the
  rest in the backlog (BL-203 to BL-206) or dropped (m5, m20, m37, m56: a harmless round trip, a nit, two style points).
  Cost if wrong: some minors land in a later plan.
- **The support window refuses to save** when a newer job began after it listed, shows the new list and asks for Save
  again, rather than zipping a job it did not name: its "Last job" line is the user's only view of which home leaves the
  machine. Cost if wrong: one extra click.
- **No second fix wave:** the re-review's leftovers are BL-207. Cost if wrong: on an unusable `LOCALAPPDATA`, a stuck
  "Exporting…" until a later plan fixes `PluginLog.session()`.

## Suhayb's checklist (P3-1)

Type the commands on **Windows**, not in WSL. Each one is given for **CMD** (Command Prompt: Start → type `cmd` →
Enter) and for **PowerShell** (Start → type `powershell` → Enter); use either. The plugin is 0.5.0, built on the branch
`p3-1-presets-dialog` (a worktree: after the merge the file is at the same place under `repos\sh3d\plugin\build\libs`,
without `.claude\worktrees\p3-1-presets-dialog`). P3-1 changed no renderer: the renderer you have installed (0.11.2 or
later) is the one used. Close games and other programs that use the GPU before step 5: a Custom render is timed by the
minutes. Each step ends with a verdict: write down the letter that fits; where none does, say so in a few words, or send
a screenshot.

1. **Close Sweet Home 3D completely and install the plugin 0.5.0.** Close every SH3D window (**File → Exit**, or each
   window's close button; answer for each open home as you wish). Open Task Manager (**Ctrl+Shift+Esc**), click
   **Details**, and sort by **Name**: no `SweetHome3D.exe` may be left; if one is, select it and click **End task**.
   Two plugin versions in the plugins folder would both load, so the old file goes first.

   CMD (the first line may say “Could Not Find”: then there is no old file):

   ```
   del "%APPDATA%\eTeks\Sweet Home 3D\plugins\Sunroom-*.sh3p"
   copy /Y \\wsl.localhost\Arch\home\suhayb\repos\sh3d\.claude\worktrees\p3-1-presets-dialog\plugin\build\libs\Sunroom-0.5.0.sh3p "%APPDATA%\eTeks\Sweet Home 3D\plugins\"
   dir "%APPDATA%\eTeks\Sweet Home 3D\plugins"
   ```

   PowerShell:

   ```
   Remove-Item -ErrorAction SilentlyContinue "$env:APPDATA\eTeks\Sweet Home 3D\plugins\Sunroom-*.sh3p"
   Copy-Item -Force "\\wsl.localhost\Arch\home\suhayb\repos\sh3d\.claude\worktrees\p3-1-presets-dialog\plugin\build\libs\Sunroom-0.5.0.sh3p" "$env:APPDATA\eTeks\Sweet Home 3D\plugins\"
   Get-ChildItem "$env:APPDATA\eTeks\Sweet Home 3D\plugins"
   ```

   Then start Sweet Home 3D (Start menu → **Sweet Home 3D**) and open a home you have saved: **File → Open…** →
   `C:\Users\Suhayb\OneDrive\Home\rent-A9.sh3d` (any saved home does; the steps below say “the home”).
   Verdict, the listing:
   - a) a second `Sunroom-*.sh3p` is listed, or the copy failed (delete the extra one the same way and list again)
   - b) it shows `Sunroom-0.5.0.sh3p` and no other `Sunroom-*.sh3p`, and the home is open
   - c) something else (write it)

2. **Proportions: Create photo to GPU Photo.** In SH3D's menu bar click **3D view → Create photo…**. In the window, on
   the row under the **Width** and **Height** boxes, tick **Apply proportions** if it is not ticked, click the list next
   to it and click **16:9**. Leave Create photo open, or close it with **Close**, as you like. Then click
   **Tools → GPU Photo…** and wait until the device line names the GPU. Look at the **Size** row: the list after
   **Proportions** and the two boxes.
   Verdict:
   - a) the list says something else (write what it says and the two numbers)
   - b) the list says 16:9 but the height does not follow it (write the two numbers)
   - c) the list says **16:9** and the height is the width × 9 ÷ 16 (for a width of 1024, a height of 576)

3. **Date and time: GPU Photo to Create photo.** In GPU Photo, on the **Date, time:** row, click the hour part of the
   time box and press the **Up arrow** key until it reads 18 (or another hour you remember). Then go to Create photo
   (**3D view → Create photo…** if it is closed; if it is still open, click its window). In Create photo, move the
   quality slider to its **third** position or higher: the **Date** and **Time** boxes show from there. Look at the
   time.
   Verdict:
   - a) Create photo shows the same time you set in GPU Photo
   - b) Create photo shows another time (write both)
   - c) Create photo shows no Date and Time boxes even at the third position or higher

   Close Create photo, and close GPU Photo with **Close**.

4. **The right-click entry.** Right-click the **3D view** (the 3D picture of the home). Look at the menu: after
   **Create photo…**, **Create photos at points of view…** and **Create video…**, and before **Export to OBJ format…**.
   Click **GPU Photo…** in it.
   Verdict:
   - a) it is in the menu but somewhere else (write where)
   - b) **GPU Photo…** is its own entry directly under **Create video…** and above **Export to OBJ format…**, a line
     between it and each neighbour, and clicking it opens the GPU Photo window
   - c) it is not in the menu, or clicking it opens nothing

5. **Custom, 2 minutes.** In GPU Photo click **Custom** on the **Quality** row (a number box and “min” follow it), set
   the box to **2** (select the number, type 2, press **Tab**), leave the size as it is, and click **Render**. Watch
   the **elapsed** time beside the progress bar and the status line, and note the time it says in “Done in …”.
   Loading the home comes on top of the 2 minutes of rendering (a few seconds to about 15), and the denoise at the end
   takes about 2 seconds.
   Verdict:
   - a) it stopped by itself, but sooner than 2:00 (write the time)
   - b) it stopped by itself, but later than 2:45 (write the time)
   - c) it did not stop by itself, or it failed (write the message)
   - d) it stopped by itself and said “Done in …” between 2:00 and 2:45

6. **Support file….** First make an empty folder for the files this step saves and unpacks (a new one, so the cleanup
   at the end of the step deletes nothing of yours). CMD: `mkdir "%TEMP%\sunroom-support-check"` then
   `echo %TEMP%\sunroom-support-check`; PowerShell: `New-Item -ItemType Directory
   "$env:TEMP\sunroom-support-check"` (it prints the full path). If it says the folder already exists, it is left from an
   earlier check: remove it with the cleanup commands at the end of this step first. Write the full path down (it is
   like `C:\Users\Suhayb\AppData\Local\Temp\sunroom-support-check`).

   In GPU Photo click **Support file…** (at the right of the **Device:** row). A window opens.
   First read it: it lists the files the zip will hold, and says “Last job: <home>, <time>”, the newest job when the
   list was made (it names that job until you click **Support file…** again, which makes the list again). Compare that
   line with the render you just made in step 5. Tick **Add the last scene** and **Add the last images**: the list
   grows by the scene's two files and `final.png` and `preview.png`. Click **Save…**. The save window opens: read the
   suggested name in the file name box, then select the box's text and type the full path of the check folder, a
   backslash and that name (for example `...\sunroom-support-check\sunroom-support-20261222-101500.zip`), and click
   **Save**. Then click **Save…** again, click the file you just saved in the list (its name goes into the file name
   box; the suggested name has a new time in it) and click **Save**: it must ask before it replaces the file; click
   **No** (or **Cancel**).
   Verdict, the window and the saving:
   - a) one of these is not so (write which: the Last job line, the name, the save, or the question)
   - b) the “Last job:” line names the home and the time you started step 5's render, the suggested name is
     `sunroom-support-<date and time>.zip`, the file saved in the check folder, and saving it again asked
     “… already exists. Replace it?” first
   - c) an error showed instead (write the message)

   Now open the zip's content, in the folder `unzipped` inside the check folder.

   CMD:

   ```
   mkdir "%TEMP%\sunroom-support-check\unzipped"
   for %f in ("%TEMP%\sunroom-support-check\sunroom-support-*.zip") do tar -xf "%f" -C "%TEMP%\sunroom-support-check\unzipped"
   dir /s /b "%TEMP%\sunroom-support-check\unzipped"
   type "%TEMP%\sunroom-support-check\unzipped\about.txt"
   findstr /s /i /m /r /c:"Users\\*Suhayb" "%TEMP%\sunroom-support-check\unzipped\*.txt" "%TEMP%\sunroom-support-check\unzipped\*.log" "%TEMP%\sunroom-support-check\unzipped\*.json"
   ```

   PowerShell:

   ```
   New-Item -ItemType Directory -Force "$env:TEMP\sunroom-support-check\unzipped" | Out-Null
   Get-ChildItem "$env:TEMP\sunroom-support-check\sunroom-support-*.zip" | ForEach-Object { Expand-Archive -Force $_.FullName "$env:TEMP\sunroom-support-check\unzipped" }
   Get-ChildItem "$env:TEMP\sunroom-support-check\unzipped" -Recurse -File | ForEach-Object FullName
   Get-Content "$env:TEMP\sunroom-support-check\unzipped\about.txt"
   Get-ChildItem "$env:TEMP\sunroom-support-check\unzipped" -Recurse -File -Include *.txt,*.log,*.json | Select-String -SimpleMatch -Pattern 'Users\Suhayb','Users\\Suhayb' -List | ForEach-Object Path
   ```

   The last command prints the names of the text files that still hold your user folder (written `Users\Suhayb`, or
   `Users\\Suhayb` in a JSON file): it should print nothing.
   Verdict, the content:
   - a) a file the window listed is not in the zip, or one it did not list is (write which)
   - b) the files are the ones the window listed (`about.txt`, `nvidia-smi.txt`, `logs\renderer-stderr.log`,
     `last-job\...`, with the scene and the images; `logs\plugin.log` too when the plugin has logged a failure, and
     there is none on a run without one: then `about.txt` says `missing: logs/plugin.log`, which is right),
     `about.txt` names the plugin 0.5.0, the renderer, your GPU and “lastJob: <home>-<date>”, and the last command
     printed nothing
   - c) the last command printed a file name (write it; do not send that zip to anyone)

   When done, delete the check files; this removes only the check folder. CMD: `rmdir /s /q
   "%TEMP%\sunroom-support-check"`. PowerShell: `Remove-Item -Recurse -Force "$env:TEMP\sunroom-support-check"`. Close
   the support window.

7. **Custom's minutes are remembered.** In GPU Photo click **Custom**, set its box to **3**, click **Render**, wait
   until the status line says it is rendering (a few seconds), then click **Stop**. The choice is kept when Render is
   pressed, not when the window closes. Click **Close**, then open **Tools → GPU Photo…** again and look at the
   **Quality** row. Then look at the file it is kept in.

   CMD:

   ```
   type "%LOCALAPPDATA%\Sunroom\gpu-photo.properties"
   ```

   PowerShell:

   ```
   Get-Content "$env:LOCALAPPDATA\Sunroom\gpu-photo.properties"
   ```

   Verdict:
   - a) it opens on another quality, or on Custom with another number (write what it shows)
   - b) the file is missing or says something else (write it)
   - c) the dialog opens with **Custom** chosen and **3** in the box, and the file says `quality=custom` and
     `customMinutes=3`

   Close GPU Photo.

8. **Closing SH3D after only opening GPU Photo.** Close SH3D completely (**File → Exit**; if it asks to save the home
   because of steps 2 and 3, which changed its photo settings, click **Don't save**), start it again, and open a saved
   home with **File → Open…**. Touch nothing in the home. Click **Tools → GPU Photo…**, wait until the device line
   names the GPU, click **Close**, then click **File → Exit**.
   Verdict:
   - a) SH3D asked whether to save the home (click **Cancel**, and write whether it also asks when GPU Photo was never
     opened: **File → Exit** on a freshly opened home)
   - b) something else (write it)
   - c) SH3D closed with no question about saving the home

## P3-2: photos at points of view

Plugin 0.6.0 adds **GPU photos at points of view…** (BL-082; design
`docs/superpowers/specs/2026-12-22-phase3-plan2-points-of-view-design.md`), the GPU counterpart of SH3D's Create photos
at points of view. The user ticks saved views, picks one size, quality and format, picks a folder, and gets one image
per view. It drives GPU Photo's own pieces one view at a time, so the renderer is unchanged (0.12.0 installed,
`MIN_RENDERER` “0.11.2”). The choices are in `docs/decisions.md` (22 Dec 2026).

- Job folders an open window shows are held from the prune (90454f6).
- A renderer hold keeps the job slot for a batch (4c617ea).
- GPU Photo's job steps and renderer texts are shared with the batch (b7c5f94).
- File names as SH3D's batch gives them, safe on Windows (33275a7, d8bf242).
- The batch controller (fbd7a2c, 9ea9820) and its window (9ef269d, c6f8a71).
- The size and Proportions controls in one class for both windows (2aa6a83, eee0461).
- The menu entry and the right-click entry (1e81d17).
- A fix found on the way: the renderer client's `close()` now returns after the renderer's end is logged (7a2e5b2,
  c54e790).
- The final review's small fixes (55db580 to 2801381): a folder that cannot be written is said before the batch
  renders; a view with no name is shown and saved as “View N”; one window failing to close no longer skips the other;
  the shared worker is named for Sunroom; the GPU test writes its figures on a timeout.

The headless tests run in `./gradlew build` (662 unit, 11 integration tests). The Windows tests ran on 23 Dec 2026,
after the final review's fixes, and all passed: `GpuPhotoDialogWinTest` 19 tests, `PointsOfViewDialogWinTest` 8,
`ViewPopupEntryWinTest` 2 and `PointsOfViewWinTest` 1 (below).

### The batch on the GPU

`PointsOfViewWinTest` (AC-38-1, AC-38-2), 23 Dec 2026, RTX 3070 Ti, renderer 0.12.0: four views of Example7 on Draft
at 1024 × 768 through the batch's controller, with the real renderer client and exporter: A, the home's camera; B, A
turned 45 degrees; C, A three hours later; D, C through the Spherical lens. It passed. The record is
`docs/audit/p3-2-points-of-view.json`.

| View | Lens | Scene reused | Export s | Load s | First preview s | Render s | Total s | Samples | Image |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A | Default | no | 3.722 | 6.232 | 15.008 | 6.537 | 19.542 | 28 | 1024 × 768 |
| B | Default | yes | 1.038 | 0.343 | 6.385 | 8.124 | 12.372 | 38 | 1024 × 768 |
| C | Default | no | 0.810 | 6.190 | 11.928 | 6.435 | 16.384 | 27 | 1024 × 768 |
| D | Spherical | yes | 0.830 | 0.323 | 5.359 | 3.677 | 7.776 | 18 | 1024 × 512 |

The whole batch took 56 s; the window then read “Done in 0:56” and “4 of 4 saved in …”. The four files are named
`SweetHome3DExample7 - A.png` to `- D.png`. B and D reused the loaded home, as views with the same time do; A and C
loaded it. B's and D's Render → first preview, 6.4 s and 5.4 s, are within [TH-34] (`checks.reRenderFirstPreviewMax_s`,
10 s). D's PNG carries the GPano tags and the others none. The home was unchanged. The four images look right: B looks
along the hall, C's shadows are the afternoon's, D is the whole room. To run it again, close other GPU users first:

```
plugin/tools/windows_test.sh --select PointsOfViewWinTest --timeout 3600
```

It writes `plugin/build/windows-out/points-of-view.json`. The next `windows_test.sh` run empties that folder, so copy
what you keep.

## P3-2: findings

Found while P3-2 was built and reviewed; each is in `docs/backlog.html` with priority and size, slot null (Workflow rule
2). Dates: 22 Dec 2026.

- **BL-208** (P3, S): batch test gaps: the support window's held folder, a held job that fails to start, a hold after
  the client closed, the test fakes' handling of a hold, three `JobRun` paths, the controller's invalid-path branch,
  `PointsOfViewAction.execute()` (the checklist covers it), the “View N” name, and no floor on the GPU test's mean
  luma (no cited value exists).
- **BL-209** (P3, S): file names on Windows that `ViewFiles` does not handle: a Greek final sigma in its
  case-insensitive key, and `COM¹` to `COM³`, `LPT¹` to `LPT³`, `CONIN$` and `CONOUT$`.
- **BL-210** (P3, S): batch window polish: two log lines on the event thread, the locked size row following the home,
  SH3D's own folder chooser, the write probe in a create-only folder, a Stop just before an export, previews decoded
  after close, a deferred slot free not logged.
- **BL-211** (P3, S): the renderer client's last log notes can land after `close()` has returned.
- **BL-212** (P3, S): `GpuPhotoDialog`'s constructor does not close the size row if a later step throws.
- **BL-213** (P3, S): the batch window has no “Render on CPU…”; with no GPU it says so.

## P3-2: the coordinator's rulings

Taken by the coordinator while running the plan (the execution ledger was git-ignored and is deleted), each with what it
costs if wrong.

- **R1.** Every view's export options carry the asked size; the exporter shapes it per lens, as for GPU Photo, so a
  Spherical view is 1024 × 512, not shaped twice. Cost if wrong: one test's expectation.
- **R2.** The batch sets the copy's camera on the worker, then starts the job from there; no `JobRun` change. Cost if
  wrong: an ordering bug the controller's tests would show.
- **R3.** `HomeSnapshot.displayName` is public, so the controller and the window name files by one rule. Cost: none.
- **R4.** The GPU test builds its expected file names with `ViewFiles.names`, not a literal. Cost: none.
- **R5.** The renderer client's `hold()` is allowed after `close()`; its jobs are then refused as any job is. Cost if
  wrong: one test.
- **R6.** Rendering through a released hold throws `IllegalStateException` (a caller's bug, not a user's state). Cost
  if wrong: a batch bug would show as a logged failure instead of a refusal.
- **R7.** `JobRun`'s log lines keep GPU Photo's wording (“GPU Photo could not export…”), which its tests pin. Cost if
  wrong: a batch failure logged under GPU Photo's name.
- **R8.** A view name whose part before its first dot is a Windows device name (`CON.txt`, `nul .x`) gets a `-` after
  that part. Cost if wrong: an odd file name for such a view.
- **R9.** An image write not yet begun when Stop or close comes is skipped; one under way finishes and counts. Cost if
  wrong: one more or one fewer saved file at a Stop.
- **R10.** While Suhayb played a game on the machine (22 Dec, the GPU in use), no Windows or GPU work ran; tasks went on
  headless. Cost: the Windows tests ran late, after the final review.
- **R11.** The GPU test was written and compiled first and run once the GPU was free. Cost if wrong: a failure found
  late would have meant fix commits after the review (it passed).
- **R12.** The records task was split: the records first, the GPU figures and the backlog after the run. Cost: one
  more records commit.
- **R13.** The final review's one fix wave took the cheap minors (the write check, a nameless view, the window
  closing, the worker's name, the test's timeout figures, rewraps); the rest went to the backlog. Cost if wrong: a few
  lines of churn in reviewed code.
- **R14.** The backlog items went in grouped (BL-208 to BL-213), all P3 S. Cost if wrong: a regrouping edit.

## Suhayb's checklist (P3-2)

Type the commands on **Windows**, not in WSL. Each one is given for **CMD** (Start → type `cmd` → Enter) and for
**PowerShell** (Start → type `powershell` → Enter); use either. The plugin is 0.6.0. The path below is the main
checkout's: the file is there once the branch `p3-2-points-of-view` is merged and the plugin is built on main (before
that it is at the same place under `repos\sh3d\.claude\worktrees\p3-2-points-of-view`). P3-2 changed no renderer: the
renderer you have installed (0.11.2 or later) is the one used. Close games and other programs that use the GPU before
you start. Each step ends with a verdict: write down the letter that fits; where none does, say so in a few words, or
send a screenshot.

1. **Close Sweet Home 3D completely and install the plugin 0.6.0.** Close every SH3D window (**File → Exit**). Open
   Task Manager (**Ctrl+Shift+Esc**), click **Details**, sort by **Name**: no `SweetHome3D.exe` may be left; if one is,
   select it and click **End task**. Two plugin versions in the plugins folder would both load, so the old file goes
   first.

   CMD (the first line may say “Could Not Find”: then there is no old file):

   ```
   del "%APPDATA%\eTeks\Sweet Home 3D\plugins\Sunroom-*.sh3p"
   copy /Y \\wsl.localhost\Arch\home\suhayb\repos\sh3d\plugin\build\libs\Sunroom-0.6.0.sh3p "%APPDATA%\eTeks\Sweet Home 3D\plugins\"
   dir "%APPDATA%\eTeks\Sweet Home 3D\plugins"
   ```

   PowerShell:

   ```
   Remove-Item -ErrorAction SilentlyContinue "$env:APPDATA\eTeks\Sweet Home 3D\plugins\Sunroom-*.sh3p"
   Copy-Item -Force "\\wsl.localhost\Arch\home\suhayb\repos\sh3d\plugin\build\libs\Sunroom-0.6.0.sh3p" "$env:APPDATA\eTeks\Sweet Home 3D\plugins\"
   Get-ChildItem "$env:APPDATA\eTeks\Sweet Home 3D\plugins"
   ```

   Verdict, the listing:
   - a) a second `Sunroom-*.sh3p` is listed, or the copy failed
   - b) it shows `Sunroom-0.6.0.sh3p` and no other `Sunroom-*.sh3p`
   - c) something else (write it)

2. **No saved views: the entries are off.** Start Sweet Home 3D. It opens a new, empty home (if it opens another, click
   **File → New**). Click **Tools** and look at **GPU photos at points of view…**, under **GPU Photo…**. Press **Esc**.
   Then right-click the **3D view** and look for the same entry under **GPU Photo…**.
   Verdict:
   - a) one of the two can be clicked (write which)
   - b) in **Tools** it is greyed out, and the right-click menu shows **GPU Photo…** with no points of view entry
   - c) something else (write it)

3. **Store a point of view: the entries come on.** In the same new home click **3D view → Store point of view…**, keep
   the name it offers and click **OK**. Look in **Tools** and in the right-click menu again.
   Verdict:
   - a) one of the two is still off (write which)
   - b) both show **GPU photos at points of view…** and it can be clicked
   - c) something else (write it)

4. **Three views in a saved home.** You do not need to save the home. If it already has saved views, they are listed
   too in the window: untick them in step 5.
   1. Click **File → Open…** and open `C:\Users\Suhayb\OneDrive\Home\rent-A9.sh3d` (any saved home with rooms does).
   2. Click **3D view → Store point of view…**, name it `One`, click **OK**.
   3. Click **3D view → Virtual visit**, then turn or walk to another spot.
   4. Click **3D view → Store point of view…**, name it `Two`, click **OK**.
   5. Turn or walk to a third spot.
   6. Click **Tools → GPU Photo…**.
   7. On the **Date, time:** row set the hour to 18 (to 9 if it already reads about 18).
   8. Click **Close** in GPU Photo.
   9. Click **3D view → Store point of view…**, name it `Three`, click **OK**.
   10. Right-click the **3D view** and click **GPU photos at points of view…**.

   Verdict, the window:
   - a) it does not open, or a view is missing from the list (write which)
   - b) it opens with the device line naming your GPU and every saved view listed and ticked
   - c) something else (write it)

5. **Render two of the three into a new folder.** First make the folder. CMD:
   `mkdir "%USERPROFILE%\Pictures\sunroom-pov-check"`. PowerShell:
   `New-Item -ItemType Directory "$env:USERPROFILE\Pictures\sunroom-pov-check"`. If it says the folder exists, delete
   it first (step 11).

   In the window untick `Two` (and any view that is not `One` or `Three`), choose **Draft**, keep **PNG**, and click
   **Render…**. In the folder chooser type the folder's full path in the name box
   (`C:\Users\Suhayb\Pictures\sunroom-pov-check`) and click **Choose**. While it renders, try to untick a view and to
   change the size.
   Verdict, while it runs:
   - a) the list, size or quality could be changed (write which)
   - b) they were all locked, the preview showed the view being rendered, and the status line said
     “View 1 of 2: One · …” and then “View 2 of 2: Three · …”
   - c) something failed (write the message)

6. **Open folder and the images.** The window has two lines of text at the end: the status line above the progress
   bar, and a message below it. Read both, then click **Open folder** and open both images.
   Verdict, the end:
   - a) the status line does not read “Done in …”, or the message below does not read “2 of 2 saved in …”, or
     **Open folder** did not open the folder (write what they say)
   - b) the status line reads “Done in …”, the message below it reads “2 of 2 saved in …”, and the folder holds
     `<home> - One.png` and `<home> - Three.png` (for rent-A9: `rent-A9 - One.png`)

   Verdict, the images:
   - a) an image is not the view its name says (write which)
   - b) each shows its own view, and the light of `Three` shows the other hour you set
   - c) both views are right, but the light of the two looks the same

7. **Render again into the same folder.** Click **Render…** again. The folder chooser should start at the folder you
   chose. Type nothing and click **Choose**.
   Verdict, the chooser:
   - a) it did not start at `sunroom-pov-check` (write where it started)
   - b) **Choose** with nothing typed took that folder and a question came: “Some of these images are already in …
     Replace them?”
   - c) **Choose** with nothing typed did something else: another folder, or no question (write what)

   Answer **No**.
   Verdict, the answer:
   - a) something was rendered, or a file changed
   - b) the window came back and nothing was rendered

8. **Stop during the second view.** Click **Render…**, **Choose**, and answer **Yes**. When the status line says
   “View 2 of 2”, click **Stop**.
   Verdict:
   - a) it went on rendering, or `Three`'s file got a new time in the folder
   - b) it stopped; the status line reads “Stopped after …” and the message below it “Stopped: 1 of 2 saved in …”;
     `One`'s file is new, `Three`'s is the earlier one
   - c) something else (write it)

9. **GPU Photo while a batch runs.** Choose **High**, click **Render…**, **Choose**, **Yes**. While it renders, click
   **Tools → GPU Photo…** and look at its **Render** button and status line. Leave GPU Photo open.
   Verdict:
   - a) **Render** was on in GPU Photo
   - b) **Render** was off and the line said “Rendering <home>, points of view…”
   - c) something else (write it)

10. **Close the window during a batch.** While the batch of step 9 still runs (if it has ended, start it again), click
    **Close** in the points of view window. Wait about 10 seconds and look at GPU Photo.
    Verdict:
    - a) GPU Photo's **Render** stayed off, or SH3D froze or showed an error
    - b) the window closed, and within a few seconds GPU Photo's **Render** came on
    - c) something else (write it)

    Close GPU Photo.

11. **Clean up.** Delete the check folder. CMD: `rmdir /s /q "%USERPROFILE%\Pictures\sunroom-pov-check"`. PowerShell:
    `Remove-Item -Recurse -Force "$env:USERPROFILE\Pictures\sunroom-pov-check"`. Close SH3D (**File → Exit**) and click
    **Don't save** for both homes. No verdict.
