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
   copy /Y <repo>\.claude\worktrees\p3-1-presets-dialog\plugin\build\libs\Sunroom-0.5.0.sh3p "%APPDATA%\eTeks\Sweet Home 3D\plugins\"
   dir "%APPDATA%\eTeks\Sweet Home 3D\plugins"
   ```

   PowerShell:

   ```
   Remove-Item -ErrorAction SilentlyContinue "$env:APPDATA\eTeks\Sweet Home 3D\plugins\Sunroom-*.sh3p"
   Copy-Item -Force "<repo>\.claude\worktrees\p3-1-presets-dialog\plugin\build\libs\Sunroom-0.5.0.sh3p" "$env:APPDATA\eTeks\Sweet Home 3D\plugins\"
   Get-ChildItem "$env:APPDATA\eTeks\Sweet Home 3D\plugins"
   ```

   Then start Sweet Home 3D (Start menu → **Sweet Home 3D**) and open a home you have saved: **File → Open…** →
   `%USERPROFILE%\OneDrive\Home\rent-A9.sh3d` (any saved home does; the steps below say “the home”).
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
   like `%LOCALAPPDATA%\Temp\sunroom-support-check`).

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
   Get-ChildItem "$env:TEMP\sunroom-support-check\unzipped" -Recurse -File -Include *.txt,*.log,*.json | Select-String -SimpleMatch -Pattern "Users\$env:USERNAME","Users\\$env:USERNAME" -List | ForEach-Object Path
   ```

   The last command prints the names of the text files that still hold your user folder (written `Users\<user>`, or
   `Users\\<user>` in a JSON file): it should print nothing.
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
   copy /Y <repo>\plugin\build\libs\Sunroom-0.6.0.sh3p "%APPDATA%\eTeks\Sweet Home 3D\plugins\"
   dir "%APPDATA%\eTeks\Sweet Home 3D\plugins"
   ```

   PowerShell:

   ```
   Remove-Item -ErrorAction SilentlyContinue "$env:APPDATA\eTeks\Sweet Home 3D\plugins\Sunroom-*.sh3p"
   Copy-Item -Force "<repo>\plugin\build\libs\Sunroom-0.6.0.sh3p" "$env:APPDATA\eTeks\Sweet Home 3D\plugins\"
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
   1. Click **File → Open…** and open `%USERPROFILE%\OneDrive\Home\rent-A9.sh3d` (any saved home with rooms does).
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
   (`%USERPROFILE%\Pictures\sunroom-pov-check`) and click **Choose**. While it renders, try to untick a view and to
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

## P3-3: the VRAM spike

Task 1 of P3-3 (design `docs/superpowers/specs/2026-12-23-phase3-plan3-crash-vram-design.md`, sections 5.2 and 5.6). It
measures the GPU memory a job needs and the times Stop and finish are built on. Measured on 24 Dec 2026: RTX 3070 Ti
(8192 MiB, driver 621.47), the installed renderer 0.12.0, LuxCore 2.10.1 with OptiX, one GPU job at a time, only desktop
programs on the GPU (`nvidia-smi` checked before each run).

- The tool is `render-core/tools/vram_spike.py`: `prepare` writes the packages (WSL), `measure` runs in the installed
  renderer's Python on Windows, `fit` fits the model (WSL). Its tests are `render-core/tests/test_vram_spike.py`.
- The record is `docs/audit/p3-3-vram-model.json` (the grid, the fit, the misses, the stop checks, D3 to D6).
- The run folder is `%LOCALAPPDATA%\Sunroom\compare\p3-3-spike-20261224-154138\run\`: `rows.json` (every logged
  LuxCore buffer of each job too), `timings.json` and each timed job's `renderer.log`.
- The grid has 84 jobs: the fixture room in four variants (no sky picture, a sky picture, a sky picture with a lamp's
  glowing glass, no glass), the four golden homes, and nine texture packages (4, 8 and 16 RGB textures of 4096², and 4 of
  each other mode). 75 jobs at 1024 × 768, 2048 × 1536 or 4096 × 3072, and one per package at the largest size the
  first fit allowed it. 27 jobs ran with twice LuxCore's task count (`opencl.task.count` 524288; its own is 262144).

### The stop point: tripped

`fit` exits 3: **57 of the 84 jobs miss** the criterion of spec 5.2: every job at LuxCore's own task count. Every miss
is an over-prediction, by 565 to 665 MiB. No job is under-predicted. The other two conditions of step 6 hold: the
mirror pass adds no GPU memory (it renders on the CPU: −4 to +0.1 MiB against its job's 1268 to 3628 MiB), and
`Stop()` at the largest size measured takes 1.42 s, under TH-05 − 0.2 s = 1.8 s.

Why it trips: the model without its reserve is within −45 and +55 MiB of every job at LuxCore's own task count. Twice
the task count adds 427 to 558 MiB (LuxCore's per-task buffers). The rule makes that a reserve share: 464 MiB of 8192 is
0.0566, rounded up to 0.06, which is 492 MiB on this card. `reserveMB` then covers the largest double job: 128 MiB. So
every job at the card's own task count gets about 620 MiB of reserve, more than the 512 MiB the criterion allows. The 27
double jobs are covered by 61 to 193 MiB and do not miss. A share of 0 does not help: `reserveMB` would then be about
576 MiB, and the same jobs would miss. The model was not tuned to hide this; Suhayb rules on it. Two ways it could go:
keep the model and accept over-predictions up to about 670 MiB (8 % of this card); or give the model a term per task,
which needs the task count LuxCore will choose before the job starts (it only logs it at `Start()`).

The misses (job: package / output sets / size / task count):

| Job | Predicted MiB | Measured MiB | Over by |
| --- | --- | --- | --- |
| `fixture-plain/plain/1024x768/auto` | 1632 | 1014 | 618 |
| `fixture-plain/plain/2048x1536/auto` | 1895 | 1274 | 621 |
| `fixture-plain/plain/4096x3072/auto` | 2946 | 2318 | 628 |
| `fixture-plain/plain+denoise/1024x768/auto` | 1644 | 1026 | 618 |
| `fixture-plain/plain+denoise/2048x1536/auto` | 1942 | 1322 | 620 |
| `fixture-plain/plain+denoise/4096x3072/auto` | 3134 | 2510 | 624 |
| `fixture-plain/plain+unlit/1024x768/auto` | 1651 | 1036 | 615 |
| `fixture-plain/plain+unlit/2048x1536/auto` | 1969 | 1358 | 611 |
| `fixture-plain/plain+unlit/4096x3072/auto` | 3241 | 2676 | 565 |
| `fixture-plain/plain+glass/1024x768/auto` | 1639 | 1022 | 617 |
| `fixture-plain/plain+glass/2048x1536/auto` | 1920 | 1298 | 622 |
| `fixture-plain/plain+glass/4096x3072/auto` | 3046 | 2414 | 632 |
| `fixture-plain/plain+denoise+unlit+glass/1024x768/auto` | 1669 | 1052 | 617 |
| `fixture-plain/plain+denoise+unlit+glass/2048x1536/auto` | 2041 | 1418 | 623 |
| `fixture-plain/plain+denoise+unlit+glass/4096x3072/auto` | 3530 | 2894 | 636 |
| `fixture-sky/plain+sky/1024x768/auto` | 1642 | 1026 | 616 |
| `fixture-sky/plain+sky/2048x1536/auto` | 1941 | 1322 | 619 |
| `fixture-sky/plain+sky/4096x3072/auto` | 3138 | 2510 | 628 |
| `fixture-sky/plain+denoise+sky+glass/1024x768/auto` | 1660 | 1046 | 614 |
| `fixture-sky/plain+denoise+sky+glass/2048x1536/auto` | 2013 | 1395 | 618 |
| `fixture-sky/plain+denoise+sky+glass/4096x3072/auto` | 3426 | 2798 | 628 |
| `fixture-glow/plain+sky+behindGlass/1024x768/auto` | 1675 | 1060 | 615 |
| `fixture-glow/plain+sky+behindGlass/2048x1536/auto` | 2074 | 1454 | 620 |
| `fixture-glow/plain+sky+behindGlass/4096x3072/auto` | 3671 | 3038 | 633 |
| `fixture-glow/plain+denoise+sky+behindGlass+glass/1024x768/auto` | 1693 | 1080 | 613 |
| `fixture-glow/plain+denoise+sky+behindGlass+glass/2048x1536/auto` | 2147 | 1526 | 621 |
| `fixture-glow/plain+denoise+sky+behindGlass+glass/4096x3072/auto` | 3959 | 3326 | 633 |
| `example7/plain+denoise+sky+behindGlass+glass/1024x768/auto` | 2027 | 1382 | 645 |
| `example7/plain+denoise+sky+behindGlass+glass/2048x1536/auto` | 2480 | 1828 | 652 |
| `example7/plain+denoise+sky+behindGlass+glass/4096x3072/auto` | 4293 | 3628 | 665 |
| `modern-flat/plain+denoise+glass/1024x768/auto` | 1981 | 1358 | 623 |
| `modern-flat/plain+denoise+glass/2048x1536/auto` | 2298 | 1670 | 628 |
| `modern-flat/plain+denoise+glass/4096x3072/auto` | 3565 | 2985 | 581 |
| `tiny-flat-35m2/plain+denoise+sky+behindGlass+glass/1024x768/auto` | 1866 | 1268 | 598 |
| `tiny-flat-35m2/plain+denoise+sky+behindGlass+glass/2048x1536/auto` | 2319 | 1714 | 605 |
| `tiny-flat-35m2/plain+denoise+sky+behindGlass+glass/4096x3072/auto` | 4132 | 3514 | 618 |
| `alps-hotel/plain+denoise+glass/1024x768/auto` | 1954 | 1316 | 639 |
| `alps-hotel/plain+denoise+glass/2048x1536/auto` | 2271 | 1636 | 636 |
| `alps-hotel/plain+denoise+glass/4096x3072/auto` | 3538 | 2909 | 630 |
| `hog-RGB-4/plain/1024x768/auto` | 1822 | 1210 | 612 |
| `hog-RGB-8/plain/1024x768/auto` | 2014 | 1402 | 612 |
| `hog-RGB-16/plain/1024x768/auto` | 2398 | 1786 | 612 |
| `hog-L-4/plain/1024x768/auto` | 1694 | 1078 | 616 |
| `hog-LA-4/plain/1024x768/auto` | 1758 | 1142 | 616 |
| `hog-RGBA-4/plain/1024x768/auto` | 1886 | 1274 | 612 |
| `hog-I16-4/plain/1024x768/auto` | 1886 | 1274 | 612 |
| `hog-CMYK-4/plain/1024x768/auto` | 1822 | 1210 | 612 |
| `hog-P-4/plain/1024x768/auto` | 1822 | 1210 | 612 |
| `fixture-plain/plain+denoise+unlit+glass/6016x4512/auto` | 5826 | 5188 | 638 |
| `fixture-sky/plain+denoise+sky+glass/6208x4656/auto` | 5869 | 5264 | 606 |
| `fixture-glow/plain+denoise+sky+behindGlass+glass/5504x4128/auto` | 5906 | 5334 | 573 |
| `example7/plain+denoise+sky+behindGlass+glass/5248x3936/auto` | 5844 | 5182 | 662 |
| `modern-flat/plain+denoise+glass/6272x4704/auto` | 5837 | 5223 | 615 |
| `tiny-flat-35m2/plain+denoise+sky+behindGlass+glass/5376x4032/auto` | 5878 | 5290 | 588 |
| `alps-hotel/plain+denoise+glass/6336x4752/auto` | 5892 | 5245 | 647 |
| `hog-RGB-16/plain/6528x4896/auto` | 5869 | 5254 | 614 |
| `fixture-bare/plain+denoise/6720x5040/auto` | 5823 | 5198 | 625 |

### Rulings

Suhayb ruled on 24 Dec 2026:

- The margin stays: `reserveMB` 128 and `reserveShare` 0.06. Over-asks of 565 to 665 MiB are accepted.
- The renderer announces the wait (`stopWithin_s`), with a texture term (D5).

Also decided: the free memory comes from `nvidia-smi`'s `memory.free`, which already leaves out the 175 MiB the driver
reserves. The preview write moves off the render loop in Task 6.

### D1: the model

need = base + film × pixels + bytes per triangle × triangles + textures, in MiB (`nvidia-smi`'s unit). Fitted by least
squares with every term non-negative; textures as LuxCore logs them.

| Figure | Value | Note |
| --- | --- | --- |
| `baseMB` | 922.4 | the CUDA context, OptiX and LuxCore's per-task buffers (logged at 262144 tasks: GPUTask 166 MiB, SampleResult 107 MiB, GPUTaskState 98 MiB) |
| `filmBytesPerPixel.plain` | 116.76 | the film of every job (`RenderJob._settings` with no flag set) |
| `filmBytesPerPixel.denoise` | 15.70 | what its denoise flag adds |
| `filmBytesPerPixel.unlit` | 24.60 | what its unlit flag adds (a scene with unlit materials) |
| `filmBytesPerPixel.sky` | 16.18 | what its sky flag adds (a scene with a sky picture) |
| `filmBytesPerPixel.behindGlass` | 44.43 | what its flag for glowing glass before the sky adds |
| `filmBytesPerPixel.glass` | 8.34 | what its window-glass flag adds |
| `bytesPerTriangle` | 149.8 | per triangle LuxCore counts (its log's “Total triangle count”) |
| `buildTriangleFactor` | 1.095 | LuxCore's triangles over the glTF's, largest of the golden homes (Tiny Flat; Example7 1.037, Modern Flat 1.087, Alps Hotel 1.034) |
| `reserveMB` | 128 | the smallest multiple of 64 that leaves no job under-predicted |
| `reserveShare` | 0.06 | twice the task count adds 464 MiB, 0.0566 of 8192 |
| `assumedInUseMB` | 2204 | the highest idle `nvidia-smi` reading |

- The ground tiles add about 1,450 triangles to any scene (the fixture room has 22 to 342 glTF triangles and LuxCore
  counts 1,478 to 1,798). At 150 bytes each that is 0.2 MiB, so an allowance, not a factor.
- `nvidia-smi`'s `memory.used` leaves out the driver's reserved memory: 175 to 182 MiB here (`memory.reserved`; NVML's
  `used` and total − free count it). The check of Task 5 must add it, or it allows 180 MiB too much.
- The largest 4:3 size the model allows on this GPU, with 2379 MiB in use (NVML, the highest idle reading): 7104 × 5328
  for a job with no denoise, **6656 × 4992 for a denoised job with nothing in it** (GPU Photo always denoises), 6208 ×
  4656 for a home of 2 million triangles and 60 MiB of textures with window glass, and 5184 × 3888 for Example7 with its
  own flags. The record's `largestSizes` per package are printed by `fit`.
- The nine jobs at the first fit's largest sizes all ran: 5182 to 5334 MiB measured, the GPU at 7457 to 7663 MiB of
  8192.

### D2: texture bytes per texel

| Pillow mode | L | LA | RGB | RGBA | I;16 | CMYK (JPEG) | P |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Bytes per texel | 1 | 2 | 3 | 4 | 4 | 3 | 3 |

Measured on 4 textures of 4096² each (RGB also on 8 and 16). P (palette PNG) is added because the golden homes have it.
The check holds on every package: the texels counted as the product will count them (each glTF texture a material's
`baseColorTexture` names, once; its alpha plane again as an `L` map when the material blends or masks; the sky picture)
times these figures equal LuxCore's logged “ImageMaps buffer size” less 3 MiB. LuxCore allocates those 3 MiB with no
texture too, so they are in `baseMB`.

### D3: does `Stop()` alone give the memory back?

No. `Stop()` frees most of it, but 285 MiB stays held 3 s later, at 1024 × 768, 4096 × 3072 and 5248 × 3936 alike. Only
closing the session frees it, within 0.05 to 0.37 s. So the copy comes first, then the close (spec 5.6). Example7,
seconds from the start of `Stop()` (each order its own job):

| Size | `Stop()` | Stop alone: memory back | A: reads and `final.exr` | A: memory back | B: copy and `final.exr` | B: memory back | B: tone and PNG after the close | Today's engine (D4): memory back |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 4096 × 3072 | 0.80 to 0.93 | 4.1 (closed after 3 s) | 1.05 | 2.0 | 1.01 | 2.0 | 3.2 | 13.5 |
| 5248 × 3936 | 1.28 to 1.37 | 4.7 (closed after 3 s) | 1.70 | 3.3 | 1.71 | 3.2 | 4.9 | 22.5 (at `done`) |

With the copy first, the memory is back 1.2 s and 1.95 s after `Stop()` returned (when `stopping` is sent), within
`checks.vramReturnAfter_s` (3 s). Today's engine holds it until the stopped write is done.

### D4: the writes and `Stop()`

Seconds, each step's slowest. The preview write is all its steps; a step over TH-05 (2 s) is named.

| Package | Size | MP | Preview write | Its steps over 2 s | `Stop()` | Stopped write (stop to done) | Finished write | First sample |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Example7 | 4096 × 3072 | 12.6 | 11.1 | `tone.display` 4.6, `read_sky_layers` 2.1 | 0.91 | 13.5 | 28.6 | 39.5 |
| Example7 | 5248 × 3936 | 20.7 | 22.8 | `tone.display` 10.1, `read_sky_layers` 4.3, `white_point.meter` 2.8 | 1.44 | 22.5 | 48.9 | 61.1 |
| fixture room | 6016 × 4512 | 27.1 | 14.5 | `tone.display` 6.4, `white_point.meter` 3.3 | 1.33 | 17.5 | 47.1 | 53.9 |
| fixture, no glass | 6720 × 5040 | 33.9 | 17.6 | `tone.display` 8.6, `white_point.meter` 4.8, `_save_png` 2.8 | 1.42 | 17.6 | 56.8 | 55.9 |

- `Stop()` is under 1.8 s at every size, 1.44 s at most.
- The preview write at 4096 × 3072 takes 11.1 s, not the spec's “about 3 s”. Each output read is short (0.6 s at most,
  the PREVIEW pipeline at 33.9 MP); the time is in the tone (`tone.display`, its white point and sky layers) and the PNG.
  These steps must be split or moved off the render loop (spec 5.6).
- The finished write is mostly `final.exr`'s save, which runs OIDN: 14.5 s at 12.6 MP to 40.9 s at 33.9 MP.

### D5: what a stop cannot interrupt before rendering

Seconds per stretch, between two of the engine's stop checks. Stop to done before rendering is the longest stretch plus
the blank write.

| Package | Size | MB | Read and hash | `parse_package` | LuxCore `Parse` | Sky view | Mirror view | Session | `Start()` | Blank write | Stop to done | Stopped write |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Alps Hotel | 1024 × 768 | 162.8 | 0.50 | 0.76 | 0.71 | – | 0.63 | 0.11 | 2.76 | 0.14 | 2.90 | 0.69 |
| Alps Hotel | 4096 × 3072 | 162.8 | 0.40 | 0.83 | 0.67 | – | 3.56 | 0.11 | 4.00 | 2.73 | 6.73 | 7.56 |
| Example7 | 1024 × 768 | 173.5 | 0.41 | 0.91 | 0.50 | 0.24 | 0.48 | 0.12 | 1.57 | 0.14 | 1.71 | 1.04 |
| Example7 | 4096 × 3072 | 173.5 | 0.36 | 0.62 | 0.50 | 3.03 | 3.80 | 0.12 | 3.38 | 2.32 | 6.13 | 13.38 |
| Modern Flat | 1024 × 768 | 168.9 | 0.35 | 0.44 | 0.85 | – | 0.44 | 0.12 | 1.03 | 0.14 | 1.16 | 0.75 |
| Modern Flat | 4096 × 3072 | 168.9 | 0.25 | 0.48 | 0.84 | – | 3.56 | 0.13 | 2.35 | 2.24 | 5.79 | 7.60 |
| Tiny Flat | 1024 × 768 | 88.9 | 0.19 | 0.23 | 0.65 | 0.22 | 0.34 | 0.11 | 0.70 | 0.14 | 0.84 | 0.96 |
| Tiny Flat | 4096 × 3072 | 88.9 | 0.14 | 0.22 | 0.62 | 3.07 | 3.53 | 0.12 | 2.57 | 2.25 | 5.77 | 11.92 |
| hog, 16 × 4096² | 1024 × 768 | 0.9 | 0.01 | 0.00 | 2.79 | – | – | 0.12 | 1.18 | 0.14 | 2.92 | 0.67 |
| hog, 16 × 4096² | 4096 × 3072 | 0.9 | 0.02 | 0.00 | 2.78 | – | – | 0.13 | 2.35 | 2.31 | 5.10 | 6.64 |

Texture totals (Task 1b), added because `Parse` had one texture total. RGB textures at 1024 × 768, one job each, run
folder `%LOCALAPPDATA%\Sunroom\compare\p3-3-spike-20261224-171343\run\` (the earlier rows and timings copied into it, its packages
deleted afterwards):

| Textures | Decoded GiB | `Parse` | `Start()` | Start-stop (longest stretch + blank write) | Stopped write |
| --- | --- | --- | --- | --- | --- |
| 4 × 4096² | 0.19 | 0.75 | 0.41 | 0.89 | 0.68 |
| 16 × 4096² | 0.75 | 2.82 | 1.31 | 2.96 | 0.66 |
| 32 × 4096² | 1.50 | 5.62 | 2.07 | 5.84 | 0.74 |
| 64 × 4096² | 3.00 | 12.26 | 4.37 | 12.43 | 0.64 |
| 24 × 8192² | 4.50 | 15.51 | 7.45 | 15.65 | 0.91 |

`Parse` costs 3.4 to 4.1 s per GiB. All five jobs ran on the GPU (7313 MiB of 8192 at 4.5 GiB).

The fits, before the client's margin of 4 (each on the slowest figure of each point, its base raised so no figure lies
above it):

- `client.startStopBase_s` 1.412, `client.startStopPerMB_s` 0.0111, `client.startStopPerMP_s` 0.3137,
  `client.startStopPerTextureGB_s` 3.5775 (GiB of decoded textures; the fifteen D5 runs).
- `client.finishBase_s` 0.225, `client.finishPerMP_s` 1.0773 (today's whole stopped write, `Stop()` to done, of the
  golden homes and the hog, D5, and of Example7, D4; with the copy first the write after `stopping` is shorter).

- The package's MB barely counts for time; the textures do. A 1 MB hog can hold GiB of textures, so the deadline has a
  texture term. The fit is within 2.5 s of every hog run but one (16 × 4096² at 4096 × 3072: 8.05 against 5.10) and
  never under a run.
- The full AC-09-2 hog (48 textures of 8192², 9 GiB) was not run: it holds about 22 GB of host memory. The fit gives it
  about 34 s at 1024 × 768.
- The mirror view is counted whole, as the brief lists it. It asks for the stop every 0.01 s while it renders, so only
  its swap and restore cannot be stopped.

### D6: the renderer's own GPU memory between jobs

None. In use at hello less in use before LuxCore started: 0 MiB in 15 of 17 runs, −1.5 and +12 MiB once each. After
each job, when its memory had come back: within ±40 MiB of the reading before LuxCore started in all but 8 of 113
readings (from −83 to +237 MiB). The rises stayed after the spike's process had ended (the next run,
or `nvidia-smi` after the last, started that much higher), so other programs took them. LuxCore's CUDA context goes
with the session.

### Findings

For the backlog at the plan's checkpoint (Workflow rule 2):

- At 4096 × 3072 and above the engine counts no sample for 40 to 61 s after `Start()` (D4), so the first preview
  comes that late. A Draft job (its time halt 30 s) at those sizes ends with `samples` 0 and no preview, though its
  `final.png` is not black (mean 120 of 255). The grid's 16-sample jobs on Example7 took 5 s at 1024 × 768, 39 s at
  4096 × 3072 and 58 s at 5248 × 3936. Why the count lags was not found.
- `nvidia-smi`'s `memory.used` leaves out about 180 MiB of reserved memory (D1).
- The preview write is about four times the spec's figure (D4).
- The start-stop deadline had no texture term (D5); Task 1b added it.

### What the spike did differently from its brief

- `prepare` is a third subcommand, and `make_vram_hog.make_package` takes an `encode` argument for the other modes.
- The golden homes were exported by `windows_test.sh --select GoldenExportWinTest` alone (the export step of
  `m2_check.py`), so nothing was rendered in `jobs\`.
- D2 adds mode P. D4 adds the fixture room at its largest size and a fixture with no glass at the largest denoised
  size. D5 uses the 16-texture hog, not the full one (host memory, above).
- The GPU memory was sampled every 0.02 s through NVML; `beforeMB` and `idleMB` are `nvidia-smi`'s, as the product reads
  them.

### How to run it again

Close other GPU users first. From the repo (Windows paths for `measure`):

```
render-core/.venv/bin/python render-core/tools/vram_spike.py prepare --out RUN_ROOT --golden plugin/build/windows-out/golden
render-core/.venv/bin/python render-core/tools/vram_spike.py prepare --out RUN_ROOT --textures 4x4096,16x4096,32x4096,64x4096,24x8192
python.exe render-core/tools/vram_spike.py measure --packages DIR... --out RUN --sizes 1024x768 --no-grid --timings d5
python.exe render-core/tools/vram_spike.py measure --packages DIR... --out RUN [--sizes WxH,...] [--tasks auto,double] [--sets ...] [--timings d3,d4,d5]
render-core/.venv/bin/python render-core/tools/vram_spike.py fit RUN/rows.json --out docs/audit/p3-3-vram-model.json
```

`python.exe` is `%LOCALAPPDATA%\Sunroom\renderer\python\python.exe`. Each package and output stays under
`%LOCALAPPDATA%\Sunroom\compare\`, never in `jobs\`.

## P3-3: crash, VRAM and large homes

Renderer 0.13.0 and plugin 0.7.0 (BL-024, BL-025, BL-027 to BL-030, BL-051; design
`docs/superpowers/specs/2026-12-23-phase3-plan3-crash-vram-design.md`, approved by Suhayb on 24 Dec 2026). Its choices
are in `docs/decisions.md` (24 Dec 2026), the protocol in `docs/protocol-v1.md`, and the figures it rests on in "P3-3:
the VRAM spike" above.

**The memory check and shrinking.** Before a GPU job loads anything, the renderer reads the package and works out the
memory the job needs (image size, film outputs, triangles, textures) against what is free on the GPU now. A job that
fits renders as before. One that fits only with smaller textures has the biggest halved, never below 512 px and never
the sky picture, in the renderer's own copy; `done.texturesReduced` counts them and `renderer.log` lists each. One that
cannot fit ends with `too-large` before anything is built, with the size that would fit. A CPU job is never checked.
`out-of-memory` now says whether the GPU or the PC ran out.

**Stop and finishing.** A Stop halts LuxCore and the renderer says `stopping`; it gives the GPU's memory back and then
writes the stopped image. A job that reaches its halt says `finishing` before its final writes, and a Stop then changes
nothing. Previews are written off the render loop, so they no longer hold up a Stop. The client waits for each stage
with its own deadline, which grows with the home and the image; the first status carries `stopWithin_s`, and a finishing
job is never killed. TH-05 is the bar for `stopping`; the client kills a renderer that said `rendering` only at its halt
deadline, the later of TH-05 and 4 × (1.318 s + 0.0304 s × MP): 5.4 s at 1 MP, 6.8 s at 12.6, 9.4 s at 33.9 (the final
review's ruling R34, `docs/decisions.md`; fitted on the spike's D3 and D4, `timings.D5.fits.stopHalt`). Refitted on 25
Dec with R38's measured stops (ruling R41, “After ruling R38's fix” below): 4 × (2.053 s + 0.0343 s × MP), 8.3 s at
1 MP, 9.9 s at 12.6, 11.6 s at 24.9, 13.7 s at 40. Refitted once more the same day with the re-runs' stops (ruling
R44, “Refit with the re-runs' stops” below): 4 × (2.761 s + 0.0267 s × MP). A stopped job
no longer polls its samples before it halts (0.59 to 0.72 s at 27 to 34 MP), and a stop before any status also waits
for one hung `nvidia-smi` call (`client.nvidiaSmiTimeout_s`, 10 s, ruling R35).

**The windows.** GPU Photo and the points-of-view window refuse, as it is typed, a size that cannot fit on the GPU even
for an empty home, and name the largest size of the same proportions that fits. New sentences: "Finishing…", too large
for the image and for the home, textures shrunk, the two out-of-memory sentences, and "did not finish in time".

**SH3D's memory.** Running out of SH3D's own memory gives a sentence in both windows and leaves the home unchanged.
Previews and the final image are held at the preview's size. **Save…** writes the renderer's `final.png`: a PNG byte for
byte (a panorama's gains its GPano tags), a JPEG encoded then; after a crash, an error or a timeout it writes the
`preview.png` shown.

**Versions.** Renderer 0.13.0, plugin 0.7.0, `MIN_RENDERER` "0.13.0" (an older renderer never says `stopping`, so a
large Stop would still be killed). The gate check's preflight needs both.

### Windows results

#### Install and `win_e2e.py`

Run on 24 and 25 Dec 2026 on Suhayb's PC (RTX 3070 Ti, 8 GB, driver 621.47), one GPU run at a time. Before each run the
GPU was read four times with `nvidia-smi`; the figure given is the highest reading of GPU memory other programs held
(the desktop). No game ran. Outputs are kept, git-ignored, under `plugin/build/p3-3-runs/<name>/`.

- `install_windows.sh`: exit 0 in 17 s, renderer 0.13.0, hello with the RTX 3070 Ti and OptiX; the pre-warm found the
  kernels cached (`coldBefore` false, first run 0.9 s). In use before: 1,322 MiB.
- `win_e2e.py`: exit 0 in 25 s, all nine checks true. Hello 0.92 s (TH-02 5 s, with the two `nvidia-smi` calls); short
  render's first frame 2.6 s; largest frame gap 0.73 s; stop to finished 0.58 s; GPU memory 1,322 MiB before, 2,356
  peak, 1,318 after the stop.

#### `StopLargeWinTest`

Run twice: alone on 24 Dec (654 s, in use before 1,318 MiB) and inside `m3_check.py` on 25 Dec (706 s). Both times 3 of
4 tests passed and the stop at the largest size that fits **missed TH-05** (2 s). No job was killed, and every job ran on
the same renderer process. These figures are from before any fix; after ruling R38's fix it still misses (2.83 s), and
ruling R39 kept it a measured miss, failing on purpose, until Suhayb chose how the bar is read; he chose it the same
day, by size (“After ruling R38's fix” below).

| Stop | `stop` to `stopping`, run 1 / run 2 | `stopping` to `done` | GPU memory back (before / after, MiB; time after `stopping`) |
| --- | --- | --- | --- |
| 4096 x 3072 Standard, after the first frame | 0.899 / 0.940 s | 11.7 / 12.2 s | 1,325 / 1,325 in 1.0 s; 1,598 / 1,416 in 1.2 s |
| 4096 x 3072, TH-04 + 1 s after the first frame (during a preview) | 0.960 / 1.426 s | 12.1 / 13.0 s | 1,325 / 1,337 in 1.2 s; 1,427 / 1,473 in 1.2 s |
| Largest that fits, High: 5760 x 4320 (run 1), 5600 x 4200 (run 2) | **2.364 / 2.444 s** | 23.3 / 23.9 s | 1,337 / 1,337 in 2.2 s; 1,406 / 1,401 in 2.1 s |

- The fitting size comes from the refusal of 16384 x 12288: run 1 needs 40,546 MB, 6,656 free, 1,337 used by others,
  fits 5760 x 4320; run 2 the same need, 6,400 free, 1,390 others, fits 5600 x 4200. The next render reused the kept
  home both times (`sceneReused` true).
- Renderer's peak working set at the fitting size: 19.9 GB (run 1) and 19.0 GB (run 2), in 10^9 bytes (18.5 and 17.7
  GiB), reached before the stop; the peak sampled during the stopped write was 15.0 and 14.2 GB (14.0 and 13.2 GiB). No run reported the PC's free memory.
- Predicted against measured GPU memory: 6,036 against 5,982 MB at 5760 x 4320; 3,673 against 3,628 MB at 4096 x 3072.
- BL-025, Alps Hotel at 1024 x 768, stops at 0.2, 1 and 3 s after a job's first status: never killed, and the renders on
  the kept home reused it. A stopped load ended in 0.21 to 0.87 s and did not keep the home. A stop during a warm start
  ended `done` in 0.39 to 2.9 s; its `stopping`, where one was sent, came after 0.18 to 2.4 s, **over 2 s for the 1 s
  delay in both runs (2.227 and 2.386 s)**; the test does not judge that figure.
- BL-028, Example7 Draft at 4096 x 3072: `loading`, `rendering`, `finishing`, `done`; 48.0 / 48.1 s to `finishing`, then
  31.3 / 31.4 s to `done`. It sent **no frame and reported 0 samples**: Draft's 30 s halt came before the first preview.

Where the 2.364 s went (run 1; its metrics JSON and `P33-AC-07-1-stop-fits-renderer.log`): the files do not show it.
The renderer log records neither the `stop` nor `Stop()`, and LuxCore's clock (render threads started at 31.0 s, first
film pipeline use at 107.6 s, "Noise estimation: first pass" at 181.6 s, `final.exr` written at 249.6 s, after
`stopping`) cannot be tied to the client's. So they cannot say whether the step in progress was a film read, a poll or
`Stop()` itself. For comparison, the spike measured on their own: a poll 0.59 to 0.72 s at 27 to 34 MP, a film read up to
0.6 s at 33.9 MP, `Stop()` up to 1.44 s (D3, D4). Ruling R38 added the lines that show it, and measured it: below.

#### `TooLargeWinTest`

3 of 3 passed, alone on 24 Dec (91 s, in use before 1,330 MiB) and again inside `m3_check.py` (95 s). With the in-use
switch (3,532 MB added; 3,439 in the second run) a 4096 x 3072 job was refused `too-large`, part `image`: needs 4,292 MB,
3,072 free, 4,887 used by others (4,896), fits 2880 x 2160. The sentence: "Not enough free GPU memory for this size: it
needs about 4.2 GB and 3.0 GB is free (other programs are using 4.8 GB). Close programs that use the GPU, or try
2880 × 2160 or smaller." Render stayed on, and the next render ended `done` with no texture shrunk. The batch window's
line, on two lines of its 32 px height: "…: too large for this GPU: this size needs about 2.7 GB of GPU memory and the
GPU has 2.0 GB. 3032 × 2274 or smaller fits."

#### `m3_check.py`

Default run, 25 Dec: **exit 1** in 1,150 s (in use before 966 MiB). `GpuPhotoWinTest` 9 of 9, `OutOfMemoryWinTest` 1 of 1,
`TooLargeWinTest` 3 of 3; `StopLargeWinTest` 3 of 4 (above); `RendererClientWinTest` 6 of 7. A first try on 24 Dec was cut
off during `GpuPhotoWinTest` when Claude's session ended, and is not counted.

- **`RendererClientWinTest` `AC_06_1`: largest gap between frames 1.088 s, over TH-04's 1 s** (gaps 0.877, 0.989,
  1.088, 0.976, 0.990, 0.830 s; Example7's Standard). Run again alone (in use before 1,632 MiB): **1.060 s**, again over
  (0.977, 0.988, 1.060, 1.013, 0.981, 1.001, 0.956 s). Phase 2 measured 0.69 to 0.83 s. `win_e2e.py`'s scene gave 0.73 s.
  After ruling R38's fix: 0.906 s, 7 of 7 (below).
- Hog (48 textures of 8192 x 8192): outcome `fitted`, `done`; 28 of 48 shrunk, the largest from 8192 to 4096 px, 4,032
  MB saved, 28 shrink lines; predicted 6,205 MB, measured 6,214 MB above 897 in use; VRAM peak 7,111 MiB. Renderer's
  peak working set 13,757,444,096 bytes (under `checks.hogUnshrunkPeakMB`, 23,142 MB; 1.42 times the textures' need).
  45 s to the end; the controller said "Some textures were shrunk to fit in GPU memory (28 of 48; the largest from 8192
  to 4096 px)."; the next render ended `done`.
- Other figures: warm hello 0.84 s, device line 0.87 s, first frame 11.8 s (load 6.6 s), stop to finished 1.009 s, GPU
  memory 879 MiB after hello, 2,261 peak, 879 after the stop; crash detected in 0.14 s; re-tone 0.40 s; close-while-
  rendering idle in 1.01 s (limit 6.4 s).

**After R38's fix and R41's refit** (25 Dec, 10:20; the renderer reinstalled from the branch with the refitted halt
figures; in use before 1,674 MiB, no game; outputs in `plugin/build/p3-3-runs/r41-m3-default/`): **exit 1** in 862 s, by
ruling R39 only. `RendererClientWinTest` 7 of 7, `GpuPhotoWinTest` 9 of 9, `OutOfMemoryWinTest` 1 of 1,
`TooLargeWinTest` 3 of 3; `StopLargeWinTest` 3 of 4 (442 s), the fits-size stop failing as ruled.

- `AC_06_1`: largest gap **0.768 s** (0.733, 0.669, 0.715, 0.716, 0.754, 0.71, 0.768, 0.678, 0.731 s; 10 frames).
- The stop at the largest size that fits: 5440 x 4080 this time (1,694 MiB in use by other programs; 6,144 MB free),
  **2.27 s** from `stop` to `stopping`. renderer.log: `stop: seen at 107.536 s, during a LuxCore poll begun at 106.769
  s; Stop() 1.570 s`, the poll having begun 0.27 s after the first frame. `stopping` to `done` 20.7 s, GPU memory back
  in 1.8 s, the next render reused the home. Under the refitted halt deadline (11.3 s at 22.2 MP) by 5.0 times.
- At 4096 x 3072: 0.993 s after the first frame, 0.880 s during a preview (both taken at once while the worker made a
  preview; `Stop()` 0.96 and 0.88 s). BL-025's stop 1 s into a warm start: 2.166 s (it waited for `Start()`, begun at
  1.251 s, until about 3.6 s). BL-028: `finishing` 46.7 s after the job began, `done` 30.6 s later, no frame.
- Hog: outcome `fitted`, `done`; 33 of 48 textures shrunk (8192 to 4096 px at most); the renderer's peak working set
  13,102,837,760 bytes (12.2 GiB), 1.36 times the textures' need; VRAM peak 7,139 MiB.
- Other figures: warm hello 0.81 s, device line 0.80 s, first frame 11.3 s, stop to finished 0.96 s, GPU memory 1,676
  MiB after hello, 3,045 peak, 1,663 after the stop; crash detected in 0.12 s.

#### `m3_check.py --golden`

25 Dec, exit 0 in 144 s (in use before 1,451 MiB): all four golden homes, twice each. `texturesReduced` was null for every
home (AC-22-2), and every second render reused the scene (AC-40-1, AC-40-2).

| Home | Load | First preview | Total | Second render: load / first preview / total | Largest gap | VRAM peak | Predicted / measured GPU memory |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Example7 | 6.55 s | 15.4 s | 23.2 s | 0.44 / 8.2 / 14.1 s | 1.04 s | 2,870 MiB | 1,407 / 1,382 MB |
| Modern flat | 5.84 s | 13.0 s | 20.6 s | 0.38 / 5.3 / 12.9 s | 0.81 s | 2,823 MiB | 1,361 / 1,358 MB |
| Tiny flat | 3.70 s | 11.2 s | 20.1 s | 0.25 / 4.9 / 14.2 s | 0.93 s | 2,733 MiB | 1,246 / 1,268 MB |
| Alps Hotel | 6.41 s | 14.6 s | 17.4 s | 0.59 / 7.6 / 10.2 s | 0.65 s | 2,781 MiB | 1,334 / 1,316 MB |

Example7's largest gap, 1.04 s, is also over TH-04; this run does not judge it. After ruling R38's fix: 0.928 s (below).

**A first preview at 4096 x 3072**, which no test records: the installed renderer's CLI, Standard, on a copy of the
Example7 package of 25 Nov with its image size changed (in use before 1,731 MiB). Loading ended at 14.3 s after the
process started, the first frame came at **90.5 s** (16 samples), the next at 131.3 and 144.8 s, `finishing` at 144.8 s,
`done` at 173.8 s. GPU Photo adds the export before that.

#### Other Windows tests

25 Dec:

- `Plan2ChecklistWinTest`: exit 1 in 194 s (in use before 1,458 MiB): the 5 ceiling-light rules of BL-200, pre-existing,
  and nothing else.
- `GpuPhotoWinTest`: 8 of 9 in 153 s (1,482 MiB): `AC_09_1`'s "the killed renderer is gone", the known flake BL-125 (the
  crash was shown in 0.15 s). Run once more: 9 of 9, exit 0, 152 s (1,554 MiB).
- `GpuPhotoDialogWinTest`: 19 of 19, 91 s (1,482 MiB).
- `PointsOfViewDialogWinTest`: 8 of 8, 10 s (1,509 MiB).
- The renderer's `gpu`-marked tests in WSL (`pytest render-core/tests -m gpu`): 7 passed, 1,405 deselected, 11 s
  (1,449 MiB).

#### After ruling R38's fix (25 Dec)

Task 6's fix (ruling R38, `docs/decisions.md`): the render loop no longer polls LuxCore while the preview worker makes a
preview, and `renderer.log` gets `stop:`, `halt:`, `preview N:` and `previews:` lines (`docs/protocol-v1.md` §9). The
renderer (0.13.0) was reinstalled from the branch. In use before each run 1,164 to 1,174 MiB, no game. Outputs in
`plugin/build/p3-3-runs/r38-*/`. The runs driven over the protocol used a scratch client run by the renderer's own
`python.exe`, so its times and the renderer's are on one clock (Windows' QueryPerformanceCounter), in
`%LOCALAPPDATA%\Sunroom\compare\r38-debug\` with Example7's package as `GoldenExportWinTest` exports it (25 Dec), its
image size changed for the large runs.

**Where the time went before the fix** (the same client, the renderer with temporary timing lines):

- Frame gaps, Example7 at Standard, 1024 x 768, three renders on one renderer: largest 1.101, 1.125 and 1.057 s. Each
  preview took 0.90 to 1.03 s from its poll to its frame (on the worker: tone 0.26 to 0.47 s, sky 0.13 to 0.15 s, meter
  0.12 to 0.16 s, PNG 0.07 to 0.13 s), and about 6 polls (0.17 to 0.21 s in all) ran on the render loop meanwhile. A
  thread waking every 5 ms woke 20 to 40 ms late at each poll and 1.07 s late across `Start()`: pyluxcore holds Python's
  GIL through its calls, so the polls held the worker up. With no poll while a preview is made (a temporary switch):
  largest 0.887, 0.863 and 0.896 s.
- The first preview at 5600 x 4200 took 138 to 147 s from its poll to its frame, of which 148 to 150 polls of 0.7 to
  1.0 s took 120 to 128 s; with no poll meanwhile, 25.7 to 30.4 s at 5760 x 4320.

**The stop at the largest size**, High; “took” is when the renderer could take the `stop` (its `stop()` ran), after the
client sent it:

| Renderer | Stop sent | `stop` to `stopping` | Took the stop after | It waited for | `Stop()` |
| --- | --- | --- | --- | --- | --- |
| Before, 5600 x 4200 | 0.3 s after the first frame | 2.178, 2.197, 2.255 s | 0.68, 0.59, 0.58 s | the next preview's poll (0.77 to 0.89 s) | 1.50, 1.61, 1.68 s |
| No poll during previews, 5760 x 4320 | 0.3 s after | 2.527, 2.906, 2.716 s | 0.88, 0.95, 0.88 s | the poll (0.94 to 1.04 s) | 1.64, 1.95, 1.83 s |
| After the fix, 5760 x 4320 (`StopLargeWinTest`, then two) | after the first frame; 0.3 s after | 2.830; 2.529, 2.762 s | 1.10; 0.87, 1.08 s | the poll and the first film read (0.36 s); the poll; the poll and the first read (0.30 s) | 1.72; 1.66, 1.67 s |
| After the fix, 5760 x 4320 | 5 s after the first frame | 1.622, 1.749, 1.674 s | at once | nothing: the loop waited while the worker made a preview | 1.62, 1.75, 1.67 s |

At this size a preview cannot be made within TH-04, so the next preview's poll begins within 0.1 s of each frame and a
stop sent just after a frame lands in it: that poll (it merges the film for the next preview) and `Stop()` then take 2.5
to 2.9 s together, and `Stop()` alone 1.62 to 1.95 s, which leaves at most 0.38 s of TH-05 for a LuxCore call in
progress. Twice of three, as Python handed the GIL on, the renderer took the stop only after the film read that followed
the poll. A stop that comes while the worker makes a preview (22 to 24 s of each 24 to 26 s cycle at this size) meets TH-05. After the
fix the first preview at 5760 x 4320 took 24.1 to 26.3 s from its poll to its frame (six runs); the first frame still
came 111 to 120 s after the job began, its poll at 87.3 to 95.2 s. The polls at 5760 x 4320 after the fix, from
renderer.log's `previews:` lines of these six stops: 74 to 80 a job, 0.79 to 0.82 s on average, the longest 0.98 to
1.09 s.

**`StopLargeWinTest`** after the fix: exit 1 in 470 s, 3 of 4, the stop at the largest size that fits missing TH-05
(**2.83 s**, 5760 x 4320; above); no job killed, one renderer process throughout, the next render reused the home. At
4096 x 3072, after the first frame 0.947 s and during a preview 1.003 s (`Stop()` 0.91 and 1.00 s, both taken at once
while the worker made a preview); `stopping` to `done` 11.9, 12.8 and, at the largest size, 25.1 s; GPU memory back to
1,174 MiB 1.2, 1.3 and 2.4 s after `stopping`. BL-025: the stop 1 s into a warm start reached `stopping` after 2.253 s
(over 2 s; not judged): it waited for `Start()` (2.4 to 2.8 s on Alps Hotel here; `stop: seen at 3.192 s, during
Start() begun at 1.213 s; Stop() 0.108 s`), which R38 does not change.

**Frame gaps after the fix:**

- The scratch client, Example7 at Standard, 1024 x 768, three renders: largest 0.806, 0.861 and 0.798 s (all gaps 0.636
  to 0.861 s); previews made in 0.65 to 0.94 s; 22 polls of 0.031 s on average in a render.
- `RendererClientWinTest`: 7 of 7, exit 0, 121 s. `AC_06_1`: largest gap **0.906 s** (0.803, 0.73, 0.836, 0.906, 0.86,
  0.773, 0.739, 0.681 s). Warm hello 0.817 s; stop to finished 0.956 s, during loading 0.601 s; GPU memory back to its
  level (delta 0).
- `win_e2e.py`: exit 0, all nine checks; largest gap 0.74 s (18 frames), stop 0.6 s, GPU memory 1,167 / 2,201 / 1,167
  MiB.
- `m3_check.py --golden`: exit 0, no problem; largest gaps Example7 **0.928 s** (1.04 before), Modern flat 0.747 (0.81),
  Tiny flat 0.944 (0.93), Alps Hotel 0.629 (0.65); every second render reused the scene. The margin under TH-04 stays
  thin, as §9 of the protocol says.

**What stayed failing, by ruling R39 (25 Dec), and how it was resolved.** The coordinator ruled on R38's report: AC-06-1's fix stands, and AC-07-1
at the largest size that fits stays a measured miss against TH-05, neither loosened nor hidden. `StopLargeWinTest`'s
fits-size assertion (2.83 s after the fix) and so `m3_check.py`'s default run stay failing, exit 1, on purpose. Poll and
`Stop()` at 24.9 MP take 2.5 to 2.9 s together, and the poll cannot be dropped (it makes the next preview's film), nor
can `stopping` come before `Stop()`. The choice goes to Suhayb: (a) TH-05 for `stopping` holds up to a measured size, and
above it the bar is read from the halt fit; (b) GPU Photo caps the size where the stop meets TH-05; or (c) a later spike
on LuxCore's `Pause()` before `Stop()`. Not taken: a 1 ms GIL release before each LuxCore call, which would let a stop
through between two calls and save at most one film read (0.30 to 0.36 s), not enough for the bar; it goes to the
backlog with the thin TH-04 margin (`docs/decisions.md`, 25 Dec). The stop during a warm start (2.227 and 2.386 s
before, 2.253 s after) is not a regression: it waits for `Start()` by the design's rule that “a Stop while the scene
loads or starts waits for it”, and it goes to Suhayb with the AC-07-1 question (the backlog item comes at Task 15).

*Outcome (25 Dec):* Suhayb chose (a). [TH-05] for `stopping` is asserted up to 4096 × 3072; above that size the test and
`m3_check.py` check that the Stop is never killed, keeps the image and the home and comes within the client's halt
deadline, and report the time (ruling R43, `docs/decisions.md`; the wording for his workbook is in
`docs/requirements/review.md` §16). Both pass again; the figures are in “Re-run under the reading by size” below. The
warm-start reading is proposed there; Suhayb accepted it on 25 Dec 2026 (“OK as proposed”, BL-218).

**The halt deadline refitted (ruling R41).** R38's whole stops at 23.5 to 24.9 MP, 2.18 to 2.91 s from `stop` to
`stopping`, lay above R34's line (2.074 s at 24.9 MP), so a Stop at the largest size had 2.9 times its time before the
kill, not 4. `render-core/tools/vram_spike.py halt docs/audit/p3-3-vram-model.json` refits the line by R34's method on
the spike's D3 and D4 rows and these 14 stops (`timings.R38`, from this table and the `StopLargeWinTest` one): 2.053 s
+ 0.0343 s × MP, the base raised 0.748 s so no row lies above it. The client's kill after `rendering` (× 4):

| Image | R34 (24 Dec) | R41 (25 Dec) | Slowest stop measured there | Kill over it |
| --- | --- | --- | --- | --- |
| 1 MP | 5.4 s | 8.3 s | not measured as a halt row | — |
| 4096 x 3072, 12.6 MP | 6.8 s | 9.9 s | 1.426 s (`StopLargeWinTest`, 24 Dec; D4's halt row 1.356 s) | 7.0 times |
| 5760 x 4320, 24.9 MP | 8.3 s | 11.6 s | 2.906 s (R38's A/B run 1) | 4.0 times (R34: 2.9) |
| 40 MP | 10.1 s | 13.7 s | none measured | — |

## Suhayb's checklist (P3-3)

What a test or script covers is not in your steps: the size line in both windows is `TooLargeWinTest`; Stop at
4096 × 3072 and its image are `StopLargeWinTest`; the hog package (48 textures of 8192 × 8192; it is a package, not a
home, so GPU Photo cannot open it) is rendered by `OutOfMemoryWinTest` in Claude's M3 check: on 25 Dec 28 of its 48
textures were shrunk (the largest from 8192 to 4096 px) and the render ended well. Your steps are the plugin install, the one run
that needs a driver setting, and a look at GPU Photo itself.

Type the commands on **Windows**, not in WSL. Each one is given for **CMD** (Start → type `cmd` → Enter) and for
**PowerShell** (Start → type `powershell` → Enter); use either. Claude installs renderer 0.13.0 and builds the plugin
before you start (done on 24 Dec 2026). You run these steps before the branch
`p3-3-crash-vram` is merged, so the commands take the plugin from the branch's own folder,
`repos\sh3d\.claude\worktrees\p3-3-crash-vram`. Close games and other programs that use the GPU before you start. Claude
asks you each verdict below as a multiple-choice question; where no letter fits, say so in a few words, or send a
screenshot.

1. **Close Sweet Home 3D completely and install the plugin 0.7.0.** Close every SH3D window (**File → Exit**). Open
   Task Manager (**Ctrl+Shift+Esc**), click **Details**, sort by **Name**: no `SweetHome3D.exe` may be left; if one is,
   select it and click **End task**. The old file goes first, or both versions load.

   Close Sweet Home 3D first. Each command below touches the old plugin only when the new file is there.

   CMD (one line; "Could Not Find" from it means there was no old file):

   ```
   if exist "<repo>\.claude\worktrees\p3-3-crash-vram\plugin\build\libs\Sunroom-0.7.0.sh3p" (del "%APPDATA%\eTeks\Sweet Home 3D\plugins\Sunroom-*.sh3p" & copy /Y "<repo>\.claude\worktrees\p3-3-crash-vram\plugin\build\libs\Sunroom-0.7.0.sh3p" "%APPDATA%\eTeks\Sweet Home 3D\plugins\") else echo The new plugin is not there, so nothing was changed
   dir "%APPDATA%\eTeks\Sweet Home 3D\plugins"
   ```

   PowerShell:

   ```
   $src = "<repo>\.claude\worktrees\p3-3-crash-vram\plugin\build\libs\Sunroom-0.7.0.sh3p"
   if (Test-Path $src) { Remove-Item -ErrorAction SilentlyContinue "$env:APPDATA\eTeks\Sweet Home 3D\plugins\Sunroom-*.sh3p"; Copy-Item -Force $src "$env:APPDATA\eTeks\Sweet Home 3D\plugins\" } else { "The new plugin is not there, so nothing was changed" }
   Get-ChildItem "$env:APPDATA\eTeks\Sweet Home 3D\plugins"
   ```

   Verdict, the listing:
   - a) pass: it shows `Sunroom-0.7.0.sh3p` and no other `Sunroom-*.sh3p`
   - b) no-go: a second `Sunroom-*.sh3p` is listed, the copy failed, or it says the new plugin is not there
   - c) something else (write it)

2. **The driver setting, then the run with the memory check off.** This proves the out-of-memory message on your PC.
   Windows normally lets the GPU spill into the PC's memory instead of saying it ran out, so the setting turns that off
   for the renderer only.
   1. Right-click the desktop → **NVIDIA Control Panel** (or Start → type `NVIDIA Control Panel` → Enter).
   2. In the left column click **Manage 3D settings**, then the **Program Settings** tab.
   3. Under "1. Select a program to customize" click **Add**, then **Browse…**.
   4. In the file name box paste `%LOCALAPPDATA%\Sunroom\renderer\python\python.exe` and click **Open**.
   5. In the list of settings find **CUDA - Sysmem Fallback Policy**, choose **Prefer No Sysmem Fallback** and click
      **Apply**.
   6. Tell Claude. Claude runs `plugin/tools/m3_check.py --driver-fail` (not run yet, so how long it takes is not measured). No window
      opens; leave the PC alone until Claude says it is done. If the setting is not on, the render holds about
      22 GB of the PC's memory and Windows becomes very slow until it ends.
   7. When Claude says it is done, go back to the same place (**Manage 3D settings → Program Settings**, pick
      `python.exe`), set **CUDA - Sysmem Fallback Policy** to **Driver Default** and click **Apply**.

   Verdict, your part:
   - a) pass: the setting was there, you set it, and after the run you set it back to **Driver Default**
   - b) no-go: there is no such setting, or it would not stay set (write what you see)
   - c) something else (write it)

   Claude reports the run: it passes when the render ends with "The GPU ran out of memory…" and the next render works.

3. **A size too large, then a Stop at a large size.** Start Sweet Home 3D, open one of your homes and click **Tools →
   GPU Photo…**.
   1. Set **Proportions** to **4:3** and type `16384` as the width (the height becomes 12288). Press **Tab**.

      Verdict, the line under the size:
      - a) pass: it reads "Too large for this GPU: this size needs about … GB of GPU memory and the GPU has 8.0 GB. … ×
        … or smaller fits.", and **Render** is off
      - b) no-go: no line, or **Render** can be clicked
      - c) something else (write it)

   2. Type `4096` as the width (the height becomes 3072), choose **Standard**, click **Render** and wait for the first
      preview: at this size it takes one to two minutes (measured: 90 s after the renderer started). Click
      **Stop** as soon as it shows. If "Finishing…" appears before you press Stop, that is not a fail (Standard halts at
      120 s and Stop is then off): when it is done, click **Render** again and press **Stop** sooner, as soon as the
      first preview shows.

      Verdict, the stop:
      - a) pass: the status read "Stopping…" at once, then "Stopped after …", the stopped image stayed, and no error
        came
      - b) no-go: an error such as "The renderer did not stop in time…" or "did not finish in time", or no image
      - c) something else (write it)

   3. Click **Save…**, choose **PNG**, save it on the Desktop and open it.

      Verdict, the file:
      - a) pass: it opens at 4096 × 3072 and is the picture the window showed
      - b) no-go: it does not open, has another size, or shows something else
      - c) something else (write it)

   4. Delete the file from the Desktop, close SH3D (**File → Exit**) and click **Don't save**. No verdict.

### Verdicts (25 Dec 2026)

- **Step 1: pass.** The plugins folder holds only `Sunroom-0.7.0.sh3p`, byte for byte the build of 25 Dec 10:18.
- **Step 2: pass.** His part: the setting was there, he set it, and after the run he set it back to **Driver Default**.
  Claude's run, `m3_check.py --driver-fail`: exit 0 in about 92 s. `OutOfMemoryWinTest` 1 of 1, outcome
  `out-of-memory`, `memory` `gpu`; the dialog read "The GPU ran out of memory. Close programs that use the GPU, or try a
  smaller size.", status "Failed after 1:05"; the renderer survived, the home was unchanged, and the next render ended
  `done` at 1024 × 768 in 12.2 s. The renderer's peak working set during the load was 23,370,514,432 bytes (21.8 GiB).
  Outputs: `plugin/build/p3-3-runs/driver-fail/`, the metrics in its `report.json`.
- **Step 3: pass**, on his own home rent-A9. 3.1: at 16384 × 12288 the too-large line showed and Render was off. 3.2:
  at 4096 × 3072, Standard, "Stopping…" came at once; `renderer.log`: `stopping` sent 0.936 s after the stop was seen,
  `Stop()` 0.935 s, the stop taken while a preview was being made, and the stopped images written in 6.1 s. 3.3: the
  saved PNG was 4096 × 3072, byte for byte the job's `final.png`.

### Re-run under the reading by size (25 Dec 2026)

Renderer 0.13.0 as installed, the branch's test and tool, RTX 3070 Ti, one GPU run at a time, no game and no other
SH3D running. Other programs held 1.6 to 1.85 GiB (more than in the runs above), so the size that fits was mostly
5440 x 4080 (22.2 MP). Every run is kept under `plugin/build/p3-3-runs/r43-*`.

| Run | Exit | Fits size | Fits stop: `stop` to `stopping` (bar: halt deadline) | 4096 x 3072 stops (bar: TH-05) |
| --- | --- | --- | --- | --- |
| `StopLargeWinTest`, 1st (`r43-stoplarge-run1`) | 1, 3 of 4 | 5600 x 4200 | 2.171 s (11.44 s) | 1.331, 1.371 s |
| `StopLargeWinTest`, 2nd (`r43-stoplarge`) | 0, 4 of 4 | 5440 x 4080 | 2.714 s (11.26 s) | 1.294, 1.124 s |
| `m3_check.py`, 1st (`r43-m3-default-run1`) | 1 | 5440 x 4080 | 3.320 s (11.26 s) | 1.261, 1.156 s |
| `m3_check.py`, 2nd (`r43-m3-default`) | 1 | 5440 x 4080 | 3.353 s (11.26 s) | 1.264, 1.206 s |
| `GpuPhotoWinTest` alone (`r43-GpuPhotoWinTest-rerun`) | 0, 9 of 9 | | | |

- No Stop killed a renderer in any run.
- `StopLargeWinTest`'s 1st run failed on the GPU memory check, not on a stop's time: 1,721 MiB after the stop against
  1,605 before the job, over `checks.vramReturnToleranceMB` (100). With no process of ours running, the card's use
  then read between 1,594 and 1,833 MiB, so other programs' use moved; the render that followed was refused
  `too-large` for the same reason.
- Both `m3_check.py` runs: the only problem is `GpuPhotoWinTest`'s `AC_09_1` "the killed renderer is gone", the known
  flake BL-125. Every other class passed, with `StopLargeWinTest` 4 of 4; the report's fits stop names its bar
  (`fitsStoppingBar`, "halt deadline") and no check of `summarise` failed. The class passed 9 of 9 alone.
- **The fits stop now reads above R41's line.** 3.353 s at 22.2 MP is over the 2.81 s that 2.053 + 0.0343 x MP gives,
  so the kill there is 3.4 times the slowest measured stop, not 4 (BL-230; refitted, “Refit with the re-runs' stops” below). In the last run it waited for a film read
  begun 0.46 s earlier, then `Stop()` took 2.06 s.
- Warm-start stop, 1 s in (BL-218): 2.352 to 2.730 s in the five runs since R38's fix (2.352 and 2.654 s in the two
  `StopLargeWinTest` runs, 2.730 and 2.600 s in the two `m3_check.py` runs, 2.561 s in the `m3_check.py` run of R44).

**Refit with the re-runs' stops (ruling R44, BL-230 and BL-125).** `GpuPhotoWinTest`'s `AC_09_1` now waits up to
[TH-06] for the killed renderer to be gone and records the time (BL-125). The default `m3_check.py` then passed (25
Dec, `plugin/build/p3-3-runs/r44-m3-default/`, exit 0): the crash was shown in 0.128 s and the killed process was gone
0.371 s after `taskkill`; the fits stop at 5440 x 4080 read 3.306 s (halt deadline 11.26 s then), the 4096 x 3072 stops
1.159 and 1.218 s. The halt line was then refitted with the 15 stops of the five runs since R38's fix (`timings.R43`:
`r43-stoplarge-run1`, `r43-stoplarge`, `r43-m3-default-run1`, `r43-m3-default`, `r44-m3-default`; the fits-size stop and
the two 4096 x 3072 stops of each), by R41's method: **2.761 s + 0.0267 s × MP** (were 2.053 and 0.0343; 33 rows at 7
sizes, the base raised 1.091 s, the line over the nearest row 1.0002). The kill after `rendering` (× 4):

| Image | R41 | R44 | Slowest stop measured there |
| --- | --- | --- | --- |
| 1 MP | 8.3 s | 11.2 s | not measured as a halt row |
| 4096 x 3072, 12.6 MP | 9.9 s | 12.4 s | 1.426 s |
| 5440 x 4080, 22.2 MP | 11.3 s | 13.4 s | 3.353 s (4.0 times; R41: 3.4) |
| 5760 x 4320, 24.9 MP | 11.6 s | 13.7 s | 2.906 s |
| 40 MP | 13.7 s | 15.3 s | none measured |

The stop at 3.353 s at 22.2 MP now has the margin of 4. No Windows run was repeated after the refit: the bars move only
where rows were measured, and the runs above were judged against the older line.

## P3-4: renderer zips

### Summary (26 to 27 Dec 2026)

Renderer 0.14.0; plugin unchanged at 0.7.0 (`MIN_RENDERER` "0.13.0"). Images unchanged (check 7).

- **Zips** (commit `0da919f`, their manifest): windows-x64 167,387,804 bytes (359.5 MB unpacked, 1313 files),
  linux-x86_64 231,266,485 bytes (561.4 MB unpacked, 3944 files). SHA-256 in
  `render-core/dist/0.14.0/sunroom-renderer-0.14.0-manifest.json` (git-ignored). Built in 172.8 s with empty caches,
  69.1 s from the caches (check 2).
- **S1** passed: LuxCore's cache follows `TMP`/`TEMP` set inside the process. **S2**: first sample 2.11 s warm, 12.62 s
  with LuxCore's cache empty, 116.18 s with NVIDIA's empty, with no `preparing-gpu`. **S3**: the filler works with the
  path tracer and the job's device (133.56 s); with no properties it fails. **S4** passed: no marker. **S5** passed: the
  Linux runtime from a bare folder (OptiX off on WSL, as before). **S6** passed: a Windows install under a non-ASCII path.
  **S7**: oldest driver Windows 570.65, Linux 570.26, not tried on an older driver.
- **Check 2** passed: byte-identical builds. **Check 3** passed: the Linux zip on WSL's GPU, pre-warm 129.4 s cold and
  0.5 s warm, 14 of 14 renders, largest gap 0.20 s. **Check 4** passed: install 91 s, `win_e2e.py` exit 0,
  `m3_check.py --cold` cold first frame 120.56 s after `preparing-gpu` (TH-03: 600 s). **Check 5** passed: pre-warm
  118.2 s cold and 0.9 s warm on Windows, 14 of 14 renders, no `preparing-gpu`. **Check 6** passed: an empty `TEMP` and a
  version-only update start warm. **Check 7** passed: Gradle 740 and 11 tests, `m3_check.py --golden` exit 0,
  `GpuPhotoWinTest` 9 of 9, no scene property differs on the four golden homes.

### Spike

Scripts: `docs/audit/p3-4-spike/`. RTX 3070 Ti, installed renderer 0.13.0, 26 Dec 2026.

**S1, where LuxCore's cache goes on Windows: passed.** `TMP` and `TEMP` were set inside the renderer's process before
`pyluxcore` was imported, to a new empty folder `...\Sunroom\p3-4-spike\cache é Ω 1`.

| Run | Process's own `TEMP` | Phases | `start_s` | `firstSample_s` | Samples |
| --- | --- | --- | --- | --- | --- |
| 1, cold | the user's `%TEMP%` | loading, preparing-gpu, rendering, finishing | 11.14 s | 11.46 s | 20 |
| 2, second process | another empty folder | loading, rendering, finishing | 0.24 s | 0.34 s | 20 |

Both ended `done` on the GPU. Run 1 wrote `luxcorerender.org` into the cache folder: four CUDA `.ptx` files (6.2 MB, one
of 6.16 MB) and one OpenCL file of 0 bytes. The other folder stayed empty. The user's `%TEMP%\luxcorerender.org` and
both NVIDIA caches were unchanged (path, size and time of every file). Both runs used copies of the NVIDIA caches.

**S2, where a cold start's time goes.** Fixture, 1024 x 768, Draft, installed CLI.

| Case | LuxCore's cache | NVIDIA's caches | `start_s` | `firstSample_s` | Phases |
| --- | --- | --- | --- | --- | --- |
| a | warm | warm | 0.36 s | 2.11 s | loading, rendering, finishing |
| b | empty | warm | 10.92 s | 12.62 s | loading, preparing-gpu, rendering, finishing |
| c | warm | empty | 114.47 s | 116.18 s | loading, rendering, finishing |

All three ended `done` on the GPU. The user's caches were unchanged: NVIDIA's were given as copies (a, b) or empty
folders (c).

- Most of a cold start is NVIDIA's compile, not LuxCore's. With LuxCore's cache empty and NVIDIA's warm it costs about
  11 s. With NVIDIA's empty it costs about 114 s more than case a.
- In case c the renderer sends no `preparing-gpu`: `HasCachedKernels()` sees only LuxCore's cache. The user would see
  about 2 minutes of no progress. A driver update can empty NVIDIA's caches (not tested here).
- This is over the 10 s of design §5.4, so it needs a backlog item (Task 13 files it).
- Which of the two NVIDIA caches costs the time was not measured.

**Coverage packages**, in `%LOCALAPPDATA%\Sunroom\compare\p3-4-coverage\<id>\` (all checks passed):

| Id | What it covers | From the package |
| --- | --- | --- |
| `example7` | the common day home | 26 point lights, sun on |
| `modern-flat` | ceiling lights | 5 ceiling lights, 11 point, 11 mesh |
| `tiny-flat-35m2` | mirror | 2 mirror materials |
| `alps-hotel` | the large home | 64 point lights, 4 mirror materials |
| `example7-lamps-night` | glowing lamp glass by night | sun off, 26 point lights |
| `example7-dof` | depth of field lens | 1024 x 768 |
| `example7-panorama` | spherical lens | 1024 x 512 |

The 0.13.0 baseline of the scene properties (`scene_props.py dump`, Standard, CPU) for `example7`, `modern-flat`,
`tiny-flat-35m2` and `alps-hotel` is in `p3-4-coverage\props-0.13.0\`.

### S7: the oldest driver

Desk research, 26 Dec 2026. No older driver was tried. The quoted sources are in `docs/audit/p3-4-spike/s7_driver.md`.

- **OptiX.** pyluxcore 2.10.1 asks the driver for ABI 36. That is OptiX SDK 7.1.0, which LuxCore carries in
  `deps/optix-7.1.0`. The Linux binary passes the same number. OptiX 7.1 needs R450 or newer. It does not set the floor.
- **NVRTC.** The wheel brings NVRTC 12.8.93. The cached kernels read `.version 8.7` and `.target sm_86`. PTX ISA 8.7
  needs R570. CUDA 12.8 GA lists Linux 570.26 and Windows 570.65.
- **The floor** is CUDA's: Windows 570.65, Linux 570.26.
- **One open point.** 12.8.93 is the NVRTC of CUDA 12.8 Update 1. NVIDIA lists Update 1 with Linux 570.124.06 and
  Windows 572.61. These are the drivers packaged with the toolkit. NVIDIA's pages disagree even on GA (570.117 /
  572.30). No source settles the drivers between GA and Update 1. The Windows `.pyd` was not disassembled.
- **The forum post** (576.02 and 575.51.03) is about pyluxcore 2.10.0. It did not pin NVRTC, so it installed 12.9.
  2.10.1 pins 12.8.93. The figures do not apply. Keep the pin.
- **Redistribution.** NVRTC and its builtins are in the CUDA EULA's Attachment A: "nvrtc.dll, nvrtc-builtins.dll" and
  "libnvrtc.so, libnvrtc-builtins.so". The online EULA also covers names with a version or architecture in them. The
  zips must carry the files unmodified, inside the renderer, with the wheel's `License.txt`. The renderer's Apache-2.0
  licence does not cover them. The licence also puts obligations on whoever distributes the zips (matching terms, notice
  to NVIDIA of misuse, indemnity and more; the audit file, §5): the owner's decision before release.

The manifest's `minDriver`:

```json
{"windows": "570.65", "linux": "570.26", "verified": false, "sources": [
  "CUDA 12.8 release notes, Toolkit Driver Version: CUDA 12.8 GA, Linux >=570.26, Windows >=570.65",
  "NVIDIA CCCL ptx_isa.h: PTX ISA 8.7 is available from CUDA 12.8, driver r570 (pyluxcore 2.10.1 pins NVRTC 12.8.93)",
  "OptiX 7.1.0 (ABI 36, LuxCore wheels-v2.10.1 deps/optix-7.1.0): requires R450 or newer, below the CUDA floor"
]}
```

### S3

26 Dec 2026, installed renderer 0.13.0, RTX 3070 Ti, `s3_filler.py`. Each arm filled three new, empty caches
(LuxCore's, OptiX's, the CUDA driver's). Then every coverage package was rendered twice with the installed CLI at Draft
on the GPU, each package from a fresh copy of what the arm filled. All 42 renders ended `done` on the GPU with samples,
and none was black. The bar: no `preparing-gpu` on a first render, and a first `firstSample_s` within 5 s of the second.

| Arm | What filled the caches | Fill time | LuxCore `.ptx` files | CUDA driver cache | OptiX cache | Result |
| --- | --- | --- | --- | --- | --- | --- |
| i | `KernelCacheFill()`, no properties | 378.04 s | 4 (18.5 MB) | 5 files, 28.0 MB | 1 file, 0.6 MB | **fails**: all 7 first renders send `preparing-gpu` |
| ii | `KernelCacheFill(PATHOCL, CUDA GPU only)` | 133.56 s | 2 (6.2 MB) | 3 files, 9.4 MB | 1 file, 0.6 MB | **passes** |
| iii | today's pre-warm (the fixture rendered once) | 133.69 s | 4 (6.2 MB) | 5 files, 9.4 MB | 1 file, 0.6 MB | passes |

LuxCore's `ocl_kernel_cache` holds only empty `.ck` marker files: 3 in arm i, 1 in arms ii and iii.

`firstSample_s`, first render / second render (s):

| Package | i | ii | iii |
| --- | --- | --- | --- |
| `example7` | 4.83 / 3.27 | 3.30 / 3.15 | 3.23 / 5.14 |
| `modern-flat` | 2.73 / 2.83 | 2.67 / 2.68 | 2.82 / 2.82 |
| `tiny-flat-35m2` | 2.46 / 2.47 | 4.05 / 2.45 | 4.06 / 2.31 |
| `alps-hotel` | 4.44 / 4.47 | 4.18 / 4.44 | 4.34 / 4.48 |
| `example7-lamps-night` | 3.23 / 3.20 | 3.37 / 3.22 | 3.33 / 3.34 |
| `example7-dof` | 4.82 / 3.33 | 4.86 / 4.96 | 3.33 / 3.30 |
| `example7-panorama` | 3.18 / 3.46 | 3.20 / 3.06 | 3.34 / 3.20 |
| `preparing-gpu`, first render | yes, all 7 | no | no |

The largest gap is 1.56 s (i), 1.59 s (ii) and 1.75 s (iii).

**Result for Task 7: `prewarm` can use the filler, with arm ii's properties.**

    kernelcachefill.renderengine.types = PATHOCL
    opencl.devices.select              = <the renderer's own selection: devices.cuda_selection(listed)[0]>

- The selection was `0001` on this PC (two OpenCL entries and an OpenCL CPU before the CUDA GPU). It must be computed,
  never written down.
- **Why arm i fails.** `HasCachedKernels()` only looks for a marker file, `<hash>.ck`. LuxCore 2.10.1 makes the hash
  from the engine type, the two scene epsilons, `opencl.cpu.use`, `opencl.gpu.use`, the `opencl.devices.select` string
  and the kernel source (`pathoclbase.cpp`). With no `opencl.devices.select`, the marker is not the one the renderer's
  jobs look for. Arm i's frames were fast, but every job would still have said it was preparing the GPU.
- **Step lines.** LuxCore logs `Step: 0/3`, `Step: 1/3`, `Step: 2/3`, one per engine type, counted from 0. The
  expression is `Step: (\d+)/(\d+)`. With arm ii's properties there is one line only, `Step: 0/1`, at the start. So it
  gives no progress. The elapsed time is the progress.
- `kernelcachefill.cpp` reads only the engine types, the two scene epsilons and `opencl.devices.select` from the
  properties given. The geometry, light, material and texture properties are not passed on to the test scene.
- Arm ii writes 2 `.ptx` files where a real render writes 4. No coverage package showed a cost for it.
- The filler is no faster than today's pre-warm (133.56 s against 133.69 s).
- The user's LuxCore and NVIDIA caches were unchanged in all three arms.

### S4

26 Dec 2026, `s4_kill.py`, the test fixture at Draft on the GPU. **Passed on both platforms.** Linux's late kill and
Linux's S4c ran later than the rest, after a game had freed the GPU, with their own cold run to set the kill time.

Each trial starts with new, empty caches (LuxCore's, OptiX's, the CUDA driver's). The render is killed a set time after
`preparing-gpu`. A next run then uses the same caches, and one more run after it. The kill times are 5 s, 50 % and 90 %
of that platform's own fully cold `start_s`. Windows kills with `taskkill /T /F`, Linux with `SIGKILL`.

Fully cold `start_s`: Windows 129.94 s; Linux 145.57 s, and 133.38 s in the later Linux run.

| Platform, trial | Killed at | LuxCore `.ptx` files left | Next run | Next `start_s` | Run after it |
| --- | --- | --- | --- | --- | --- |
| Windows, early | 5.00 s | 1 (3 KB) | `compiled-again-and-done` | 125.40 s | warm, 0.32 s |
| Windows, mid | 64.97 s | 2 (6.2 MB) | `compiled-again-and-done` | 114.64 s | warm, 0.23 s |
| Windows, late | 116.94 s | 2 (6.2 MB) | `compiled-again-and-done` | 114.51 s | warm, 0.23 s |
| Linux, early | 5.00 s | 1 (7 KB) | `compiled-again-and-done` | 141.03 s | warm, 0.42 s |
| Linux, mid | 72.79 s | 2 (6.2 MB) | `compiled-again-and-done` | 132.47 s | warm, 0.40 s |
| Linux, late | 120.04 s | 2 (6.2 MB) | `compiled-again-and-done` | 129.70 s | warm, 0.36 s |

**S4c, two cold renders at once on one empty cache.**

| Platform | The two runs | Their `start_s` | The next run |
| --- | --- | --- | --- |
| Windows | both `done` on the GPU, not black | 181.88 s and 183.40 s | warm, 0.32 s |
| Linux | both `done` on the GPU, not black | 152.96 s and 152.43 s | warm, 0.39 s |

- **Windows passes.** No marker is needed (§5.5). **Linux passes.** The plan does not stop.
- Every image was right: the brightest pixel 255, the mean within 0.2 of 208.5.
- No trial left a false "warm". LuxCore writes its `.ck` marker only after a start succeeds, so the next
  run sends `preparing-gpu`. A `.ptx` file that was already written whole is used again.
- On Windows the user's LuxCore and NVIDIA caches were unchanged. In the later Linux run `~/.config/luxcorerender.org`
  and `~/.nv` were unchanged. The first Linux run was ended early and made no after-listing; no file in those two
  folders was newer than its start.

### S5

26 Dec 2026, `s5_linux_runtime.sh`, WSL (Arch), RTX 3070 Ti. **Passed.**

The folder `~/.cache/sunroom-render/s5/rendérer Ω test` (579 MB) held python-build-standalone 3.13.17 (release
20261021, SHA-256 checked), the Linux wheels of `requirements-windows.txt` and `sunroom_render` 0.13.0. It ran under
`env -i` with `PATH=/usr/bin:/bin`, junk `PYTHONPATH` and `PYTHONHOME`, and `-I`. `HOME` and `OPTIX_CACHE_PATH` were
new empty folders. These are cache places for the test, not settings of the launcher.

- **`hello`**: exit 0 after 1.01 s.
- **Render** of the fixture, 1024 x 768, Draft: `done` on the GPU, 29 samples, `start_s` 138.1 s, `firstSample_s`
  139.7 s (a cold compile).
- **`LD_LIBRARY_PATH` was not needed.** WSL lists `/usr/lib/wsl/lib` in `/etc/ld.so.conf.d`, so the loader finds the
  driver by itself.
- The user's `~/.config/luxcorerender.org` and `~/.nv` were unchanged. There was no `/var/tmp/OptixCache*` before or
  after.

Libraries loaded from outside the folder, read from `/proc/<pid>/maps` every 0.2 s during the render:

| Path | Why |
| --- | --- |
| `/usr/lib/ld-linux-x86-64.so.2` | glibc's loader |
| `/usr/lib/libc.so.6`, `libm.so.6`, `libdl.so.2`, `libpthread.so.0`, `librt.so.1`, `libutil.so.1` | glibc |
| `/usr/lib/libstdc++.so.6.0.36` | C++ runtime, expected of a manylinux wheel |
| `/usr/lib/libgcc_s.so.1` | GCC runtime, expected of a manylinux wheel |
| `/usr/lib/libz.so.1.4` | zlib. Pillow's wheel asks the system for it (`PIL/_imaging` and its `libtiff`, `libpng16`, `libfreetype`). The manylinux rules allow this |
| `/usr/lib/wsl/lib/libcuda.so.1`, `libdxcore.so` | WSL's driver |
| `/usr/lib/wsl/drivers/nv_dispi.inf_amd64_da51e5796702c926/`: `libcuda.so.1.1`, `libnvidia-ptxjitcompiler.so.1`, `libnvdxgdmal.so.1`, `libnvdiagclt.so.1` | WSL's driver |

The other files mapped from outside are not libraries: `/etc/ld.so.cache`, glibc's locale and `gconv` files,
`/dev/zero`, and the CUDA driver cache under the new `HOME`.

Two things differ from Windows. Neither stops the plan. OptiX is off on WSL already (`docs/phase1-log.md:58`), not
because of the bare folder.

- `hello` says `"optix": false`. The render ran on CUDA without OptiX, and nothing was written to the OptiX cache
  folder. Native Linux was not tried.
- `hello` says `"driver": null`, and `done` has `vramPeakMB` null. `nvidia-smi` is in `/usr/lib/wsl/lib`, which was not
  on the test's `PATH`. The renderer asks `nvidia-smi` for the GPU's free memory, so without it that figure is unknown.
  This holds for WSL only if a caller cuts `PATH` this far.

### S6

26 Dec 2026, today's `install_windows.sh --target '%LOCALAPPDATA%\Sunroom test\rendérer Ω' --no-prewarm`. **Passed.
No tool fix is needed for Task 10.**

| Step | Result |
| --- | --- |
| Python zip SHA-256, wheels, package | ok |
| Import smoke test | ok: Python 3.13.17, pyluxcore 2.10.1, `sunroom_render` 0.13.0 |
| `cmd.exe /c call …sunroom-render.cmd` on the non-ASCII path | ok: `hello` |
| Move into place | ok, exit 0, 395 MB |
| `python.exe -X utf8 -m sunroom_render`, started directly, `bye` | `hello` after 1.03 s, exit 0, driver 621.47, `optix` true |
| The fixture rendered by that `python.exe`, Draft, from a job folder `s6 jöb Ω` | `done` on the GPU, 29 samples, `start_s` 120.7 s, `firstSample_s` 122.3 s, not black |

The render used new, empty caches under `%LOCALAPPDATA%\Sunroom test\` (`TEMP`/`TMP`, `CUDA_CACHE_PATH`,
`OPTIX_CACHE_PATH`), so it was a cold start. The caches and the job folder were deleted. The install stays for Task 10.

The user's caches: `%TEMP%\luxcorerender.org` and the CUDA driver cache were unchanged. The install script's own smoke
tests rewrote one file, the OptiX cache `optix7cache.db`: a new time, the same size (3,014,656 bytes). This is what
today's install does. The direct `hello` and the render changed nothing. The renderer in
`%LOCALAPPDATA%\Sunroom\renderer` was not touched.

### Check 2

27 Dec 2026, `build_zips.py` in WSL, commit `eeae8e829d0ff8780be5f41bee3f961bf2094c06`, a clean checkout. **Passed.** Six
builds of that commit gave the same bytes: the same SHA-256 for each zip, and the same manifest file. `sha256sum` and
`stat -c %s` of each zip equal its manifest entry.

| Zip | Size | Unpacked | Files | Longest entry | SHA-256 |
| --- | --- | --- | --- | --- | --- |
| windows-x64 | 167,387,802 bytes (167.4 MB) | 359,526,360 bytes | 1313 | 113 characters | `9e8a204c6b160166146339a5e1a4643e8f34a7dab0ddf414ce90bc3a95da9bf7` |
| linux-x86_64 | 231,266,483 bytes (231.3 MB) | 561,437,757 bytes | 3944 | 124 characters | `03c7da12a8f9196cbd7037a2ff52bde28d65e86800be964b45d00dcc50a86cb5` |

- The manifest is 1,338 bytes, SHA-256 `046df56fb576166b90e3e4378711d0b705aba6fbe55fb7370e8222870e21bc46`.
- The longest entry on both is numpy's
  `…/site-packages/numpy-2.5.5.dist-info/licenses/numpy/_core/src/common/pythoncapi-compat/COPYING`. The limit is 187.
- Build time with empty caches (the two Pythons and all wheels downloaded): 172.8 s. Build time from the caches:
  69.1 s. The first time depends on the network (another run took 245 s with a second job running).
- Tools: uv 0.14.0 (5fa93ac02), zlib 1.3.2, the build's Python 3.13.15.
- The leave-out list saves, unpacked: Windows 130 files, 31.1 MB; Linux 459 files, 43.6 MB. Nearly all of the Windows
  figure and 31.1 MB of the Linux one is `pyluxcoretest/`. This python-build-standalone archive has no
  `lib/python3.13/test/`. It does hold a few `__pycache__` files, which go.
- The Linux archive also brings `pip`, which is not in the lock. The build removes it before it installs the wheels
  (481 files, 5.7 MB).
- Symbolic links in the Linux Python: 1048. `bin/python3` became a copy of `python3.13` (31.6 MB). The other 1047 were
  dropped, most of them terminfo names. No ELF file asks for a link's name.
- pyluxcore's `*.alt` libraries stay in the zips for now.

### Check 4

27 Dec 2026, RTX 3070 Ti, driver 621.47, Sweet Home 3D closed. **Passed.** All six steps ended with exit 0.

| Step | Result |
| --- | --- |
| 1. `install_windows.sh` into `%LOCALAPPDATA%\Sunroom\renderer` | 91 s in all, the Windows zip's build included. `hello` 0.14.0. Pre-warm: `prewarmed`, `cold` true, 11.5 s |
| 2. `win_e2e.py` | Exit 0, every check true. `hello` 0.87 s. First frame 2.80 s (short job) and 2.59 s (long job). Largest gap 0.87 s. Stop to done 0.54 s. GPU memory 1661 MiB idle, 2695 MiB peak, 1661 MiB after the stop |
| 3. `m3_check.py --cold` | Exit 0, no problems, all five test classes passed (about 18 min). Figures below |
| 4. `hello` with `PYTHONPATH` and `PYTHONHOME` set to `C:\junk` | `hello` and exit 0, both from `python.exe` and from `sunroom-render.cmd` |
| 5. Install into `%LOCALAPPDATA%\Sunroom test\rendérer Ω` from the release zip, then `win_e2e.py --install` | Install exit 0 in 56 s, with `cmd.exe` on the non-ASCII path. Pre-warm `cold` false, 0.5 s. `win_e2e.py` exit 0: `hello` 0.94 s, first frame 2.63 s, stop to done 0.67 s, GPU memory 1723 to 2757 and back to 1723 MiB |
| 6. Delete `%LOCALAPPDATA%\Sunroom test\` | Deleted |

The pre-warm of step 1 was cold for LuxCore only. NVIDIA's compiled-code cache was warm, so it took 11.5 s.

The cold run of `m3_check.py --cold` had every cache empty, in folders of its own, with a non-ASCII name for the kernel
cache (`luxcore é Ω`):

| Figure | Cold | Warm |
| --- | --- | --- |
| `preparing-gpu` | yes, at 0.94 s | none |
| `preparing-gpu` to the first frame | 120.56 s (TH-03: 600 s) | - |
| Render to the first frame | 121.5 s | 5.1 s |
| Samples | 31 | 34 |
| Total | 123.01 s | 6.61 s |

LuxCore wrote its cache (5 files) under `SUNROOM_KERNEL_CACHE` and none under the empty `TEMP`. The user's
`%LOCALAPPDATA%\Sunroom\cache\luxcore` and `%TEMP%\luxcorerender.org` did not change.

The user's caches over checks 4 and 6: `%TEMP%\luxcorerender.org` (5 files) and NVIDIA's `ComputeCache` (222 files) did
not change. OptiX's `optix7cache.db` has a new time and the same size, as in S6. `Sunroom\cache\luxcore` was not there
before; the install's pre-warm made it (5 files, 6.2 MB).

### Check 6

27 Dec 2026. **Passed.** The fixture room, Draft, through the installed `sunroom-render.cmd`.

| Step | Result |
| --- | --- |
| 1. Render with `TEMP`/`TMP` at a new empty folder | `done` on the GPU, 17 samples, no `preparing-gpu`, the folder stayed empty |
| 2. Update: version `0.14.0+update-test`, `install_windows.sh` (its own build), render | Install exit 0 in 79 s. `hello` 0.14.0+update-test. Pre-warm `cold` false, 0.5 s. Render `done`, 17 samples, no `preparing-gpu` |
| 3. Version change reverted, `build_zips.py`, `install_windows.sh --zip` | Build 69 s, install 55 s, both exit 0. `hello` 0.14.0 |

So a clean-up of the temporary folder and an update that changes only the version both start warm. The version change was not
committed.

The default install is now 0.14.0, built from commit `0da919f`. Step 3 also replaced the zips in
`render-core/dist/0.14.0/`; their bytes differ from check 2's, because the commit and its date are inside them.

### Check 3

27 Dec 2026, WSL (Arch), RTX 3070 Ti, the Linux zip of renderer 0.14.0 built from commit `0da919f` (SHA-256 as in its
manifest). **Passed.** Report: `docs/audit/p3-4-spike/check3.json`.

The zip was unpacked with `unzip` into `~/.cache/sunroom-render/check3/zip é Ω test/`. Everything ran under `env -i`
with `PATH=/usr/bin:/bin`, junk `PYTHONPATH` and `PYTHONHOME`, and new empty `HOME` and cache folders.

- **`hello`** from the bare folder: renderer 0.14.0, exit 0. It says `optix` false and `driver` null, as in S5.
- **Pre-warms** (`prewarm_coverage.py --platform linux`, exit 0, no problems). The first was cold: 129.4 s (TH-03:
  600 s). The second was warm: 0.5 s.
- **Coverage.** Every package was rendered twice at Draft, each time from its own copy. All 14 renders ended `done` on
  the GPU with samples, and none was black. No first render sent `preparing-gpu`.

| Package | First `firstSample_s` | Second `firstSample_s` | Gap (bar: 5 s) |
| --- | --- | --- | --- |
| `example7` | 4.21 s | 4.27 s | -0.06 s |
| `modern-flat` | 3.54 s | 3.49 s | 0.05 s |
| `tiny-flat-35m2` | 3.60 s | 3.53 s | 0.07 s |
| `alps-hotel` | 3.31 s | 3.28 s | 0.03 s |
| `example7-lamps-night` | 3.49 s | 3.29 s | 0.20 s |
| `example7-dof` | 4.23 s | 4.14 s | 0.08 s |
| `example7-panorama` | 3.26 s | 3.19 s | 0.08 s |

- **A zip unpacked without file modes.** The zip was unpacked again with Python's `zipfile.extractall`, into a second
  new folder. Both files the manifest lists as `executables` came out as 0644. They were then set executable, and no
  other file was. `hello` worked, exit 0.
- **The user's caches** (`~/.config/luxcorerender.org`, `~/.nv`) did not change. There was no `/var/tmp/OptixCache*`
  before or after.
- Both check 3 folders and the tool's own folder were deleted.

### Check 5

27 Dec 2026, Windows, RTX 3070 Ti, the default install (renderer 0.14.0 from commit `0da919f`). **Passed.** Report:
`docs/audit/p3-4-spike/check5.json`. `prewarm_coverage.py --platform windows`, exit 0, no problems.

LuxCore's, OptiX's and the CUDA driver's caches were new empty folders, so the first pre-warm was fully cold. It took
118.2 s (TH-03: 600 s). The second was warm: 0.9 s. All 14 renders ended `done` on the GPU with samples, and none was
black. No first render sent `preparing-gpu`.

| Package | First `firstSample_s` | Second `firstSample_s` | Gap (bar: 5 s) |
| --- | --- | --- | --- |
| `example7` | 3.35 s | 4.79 s | -1.44 s |
| `modern-flat` | 2.77 s | 2.63 s | 0.14 s |
| `tiny-flat-35m2` | 2.43 s | 2.34 s | 0.09 s |
| `alps-hotel` | 4.16 s | 4.35 s | -0.19 s |
| `example7-lamps-night` | 3.10 s | 3.11 s | -0.01 s |
| `example7-dof` | 3.28 s | 4.80 s | -1.52 s |
| `example7-panorama` | 3.17 s | 4.54 s | -1.37 s |

A negative gap means the first render's frame came sooner than the second's. So one pre-warm covers every coverage
package on both platforms, and `prewarm` needs nothing added.

The user's caches did not change: `%TEMP%\luxcorerender.org` (5 files), NVIDIA's `ComputeCache` (222 files) and
`OptixCache` (1 file), and `%LOCALAPPDATA%\Sunroom\cache\luxcore` (5 files). The tool's cache and job folders were
deleted.

### Check 7

27 Dec 2026, RTX 3070 Ti, the default Windows install (renderer 0.14.0 from commit `0da919f`). **Passed: nothing else
changed.** `nvidia-smi` showed 0 % GPU use and no other render or game before the GPU steps.

**Gradle build.** `./gradlew build`: BUILD SUCCESSFUL in 3 s, with most tasks up to date, `test` among them. So it was
run again with `--rerun-tasks`: BUILD SUCCESSFUL in 54 s, all 13 tasks executed. `test` ran 740 tests and
`integrationTest` 11, with no failure, error or skip. The 4 test packages passed validation.

**Golden renders through GPU Photo.** `m3_check.py --golden`: exit 0, no problems, about 2 min 30 s. Standard,
1024 x 768. All 8 renders ended `done` on the GPU, with no notes. `texturesReduced` was null in all 8.

| Home, render | `load_s` | `start_s` | `firstFrame_s` | `total_s` | Samples | `sceneReused` |
| --- | --- | --- | --- | --- | --- | --- |
| `example7`, first | 6.10 s | 1.48 s | 16.34 s | 22.87 s | 64 | false |
| `example7`, second | 0.43 s | 1.48 s | 6.35 s | 15.13 s | 66 | true |
| `modern-flat`, first | 5.47 s | 1.01 s | 12.34 s | 20.96 s | 72 | false |
| `modern-flat`, second | 0.35 s | 1.05 s | 5.00 s | 14.01 s | 73 | true |
| `tiny-flat-35m2`, first | 3.40 s | 0.73 s | 11.48 s | 20.92 s | 78 | false |
| `tiny-flat-35m2`, second | 0.22 s | 0.69 s | 6.28 s | 14.21 s | 67 | true |
| `alps-hotel`, first | 6.00 s | 2.97 s | 14.07 s | 16.99 s | 66 | false |
| `alps-hotel`, second | 0.54 s | 2.94 s | 7.52 s | 12.44 s | 103 | true |

**GPU Photo.** `windows_test.sh --select GpuPhotoWinTest`: exit 0. 9 tests, no failure, error or skip. The tests took
151.9 s, the whole command about 2 min 35 s.

**Scene properties.** The Linux zip was unpacked into a new folder under `~/.cache/sunroom-render/check7/`, deleted
afterwards. Its Python ran `scene_props.py dump` (Standard) on the four packages of the 0.13.0 baseline, by the same
paths. It imported `sunroom_render` 0.14.0 from the zip's own `site-packages` (LuxCore 2.10.1). `scene_props.py diff` then
compared each with the dump in `p3-4-coverage\props-0.13.0\`; the new dumps are in `p3-4-coverage\props-0.14.0\`.

| Package | Properties | `diff` |
| --- | --- | --- |
| `example7` | 28,891 | exit 0, 0 differ |
| `modern-flat` | 18,786 | exit 0, 0 differ |
| `tiny-flat-35m2` | 13,101 | exit 0, 0 differ |
| `alps-hotel` | 55,383 | exit 0, 0 differ |

## Suhayb's checklist (P3-4)

Nothing to install: the renderer 0.14.0 is already on your PC, and the plugin (0.7.0) did not change. Scripts cover the
zips, the install, the kernel cache and the images (checks 2 to 7). Your one step is a look at GPU Photo itself. Close
games and other programs that use the GPU first. Claude asks the verdict as a multiple-choice question.

1. Start **Sweet Home 3D** on Windows.
2. Open any home.
3. Click **Tools → GPU Photo…**.
4. Click **Render** and wait for the image.

   Verdict, "Does the image or the speed look any different from before?":
   - a) No difference
   - b) The image looks different
   - c) It is slower
   - d) Something else (write it)

## P3-5: renderer install

### Spike

27 Dec 2026, RTX 3070 Ti, driver 621.47, installed renderer 0.14.0. Scripts and how to run each check again:
`docs/audit/p3-5-spike/README.md`. The installed renderer's files and the user's kernel cache files were not changed, checked for this run by listing
both folders (paths, sizes, modification times) before and after by hand; both scripts now do that listing themselves
and exit 1 on a change.
One exception to "never write into them": the first S2 run started the copied renderer without
`SUNROOM_KERNEL_CACHE`, so the renderer's write probe (`kernel_cache.place`, a file made and removed at once) touched
the user's `cache\luxcore` folder; its modification time changed and nothing in it did. `S2Swap.java` now sets the
variable, and its second run (same results) changed nothing.

**S1, reaching GitHub: both Javas reach it.** `GithubReach` asked for the first 100 bytes of a public release asset.
SH3D's Windows Java (`runtime\release`: Zulu11.62+17-CA, 11.0.18) and the Linux bundle's (Oracle 1.8.0_202) gave the
same hops: `github.com` 302, `release-assets.githubusercontent.com` 206, 100 bytes, `Content-Range: bytes
0-99/142015`. Neither needs the manual route for TLS. SH3D's Windows runtime has `javaw.exe` and no `java.exe`.

**S2, the swap on Windows: a rename is allowed under a running renderer.** A copy of the renderer (1,492 files),
its `python.exe` started by SH3D's Java and past `hello`: `Files.move(renderer, renderer.old)` **allowed**; deleting
the imported `sunroom_render\engine.py` **allowed**; deleting `python313.dll` and `python.exe` refused
(`AccessDeniedException`). After `bye` (exit 0) the rename was allowed again. So design §5.4 step 5's "on Windows a
rename is also refused while any process holds files in the folder" does not hold for a running renderer. **Ruling R45:** the swap stays as designed, guarded by `renderer.lock`, which covers every SH3D renderer; a developer's
CLI run from the install folder is **not** guarded (its later imports would load the new renderer's files, and the
delete of `renderer.old` would fail on its loaded files and be left for the next install). The 5 s retry stays for an
antivirus scan. Not tested: a process whose working directory is inside the folder.

**S3, `nvidia-smi`.** Windows: `C:\Windows\System32\nvidia-smi.exe`, which is also what `where nvidia-smi` finds. WSL:
`/usr/lib/wsl/lib/nvidia-smi`, and `/proc/driver/nvidia/version` does **not** exist there. Both print
`NVIDIA GeForce RTX 3070 Ti, 621.47, 8192` for the GPU check's query, Windows with CRLF
(`plugin/src/test/resources/sh3dgpu/sidecar/smi-windows.txt`, `smi-wsl.txt`, as printed). WSL's table header names
its own `NVIDIA-SMI 620.85.01`; the queried driver version is the Windows one.

**S4, SH3D's Linux launcher: it sets no environment variable.** SourceForge has **no 7.6.1 Linux bundle** (that folder
holds the Windows and macOS files); sweethome3d.com offers **7.5** for Linux, so
`SweetHome3D-7.5-linux-x64.tgz` was checked (71,733,932 bytes; SHA-1 `76059e54850879567b87d91e4ba594fbba59b808` and
SHA-256 `53487eed09650d5cd4310733e3ec80434633ed9df372793acd6fab2c319c2322`, both equal to what SourceForge
publishes), unpacked into `~/.local/opt/SweetHome3D-7.5/`. Its launcher script `SweetHome3D` runs
`runtime/bin/java -Xmx2g` with a class path, `-Djava.library.path=<bundle>/lib/java3d-1.6:<bundle>/lib/yafaray` and two
other `-D` properties: no `LD_LIBRARY_PATH`, no `PYTHON*`, nothing exported. A child process started from that Java
with a bare environment saw only `PATH` and `HOME`, so no `LD_LIBRARY_PATH`. `java -version`: 1.8.0_202. `java.home`
is `<bundle>/runtime`, so its parent is the bundle folder. **Ruling R46:** Linux (design §5.6, §5.8;
`linux_test.sh`) is built and tested against the 7.5 bundle, its Java at
`~/.local/opt/SweetHome3D-7.5/runtime/bin/java`.

**S5, the forced fill: it warms NVIDIA's caches (`warms: true`).** The fixture room at 1024 x 768, Draft, the
installed CLI, each arm on its own copy of the warm LuxCore cache; time from process start to the first frame:
(a) warm, NVIDIA's caches as they are: 3.57 s (the run before it: 3.65 s); (b) new empty `OPTIX_CACHE_PATH` and
`CUDA_CACHE_PATH`, `prewarm._fill` (112.82 s; then 1 file in the OptiX folder, 3 in CUDA's), then the render:
3.52 s; (c) new empty caches and no fill: 115.08 s. (b) is within `checks.prewarmedFirstFrameGapMax_s` (5 s) of (a),
so design §5.7's forced fill stands and its fallback is not needed. In (c) the job sent no `preparing-gpu` (LuxCore's
cache was warm) over its 115 s, which is BL-234's case. The fill reported no step (`(step n of m)` never came with
PATHOCL alone, ruling R15), so the install window shows the elapsed time only.

### Task 15: Linux in WSL

28 Dec 2026, RTX 3070 Ti, driver 621.47. `plugin/tools/linux_test.sh` (BL-242) runs `RendererInstallLinuxTest` in
SH3D 7.5's bundle Java (1.8.0_202, ruling R46) with a new, empty, non-ASCII `HOME`: exit 0. Install from the local
server, measured per step: space 0.001 s, download 2.18 s, check 0.82 s, unpack 2.30 s, smoke test 1.09 s, swap
0.003 s, pre-warm 134.9 s (`checking`, `compiling`; `gpu` true, inferred from the outcome `INSTALLED`). `hello` 0.65 s
(renderer 0.15.0, 8191 MB, OptiX off as on WSL before). One Draft render of the fixture room at 640 x 480: first frame
1.77 s, done 2.90 s, 32 samples, on the GPU, `final.png` not black. The user's `~/.config/luxcorerender.org` and
`~/.local/share/Sunroom` were unchanged (15 listed entries). The JVM runs headless: this WSL has no `libXtst.so.6` (nor `libXi.so.6`), so
with `DISPLAY` set `ImageIO`'s first use failed on AWT's X11 toolkit (the first run's one failure); the bundle's GUI
would need that library here.

### What changed for the user

Plugin 0.8.0 with renderer 0.15.0 (28 Dec 2026):

- GPU Photo and GPU photos at points of view check the GPU before any download. Without an NVIDIA GPU, or with a driver
  older than 570.65 on Windows (570.26 on Linux), they say which, keep Render off and offer SH3D's own photo. Render on
  CPU is gone.
- **Install renderer…** opens its own window: download with resume (about 167 MB on Windows, 360 MB on disk; 231 MB and
  561 MB on Linux), checksum, unpack, smoke test, swap and the GPU's preparation, with Stop, Try again and Install from a
  file…. No SH3D restart, no admin rights, no terminal.
- A renderer older than the plugin's is offered the update; one that will not start, Reinstall renderer….
- A driver older than the renderer's GPU code needs is now said as such (BL-232), and the first start after a driver
  update says “Preparing the GPU…” (BL-234).

The rulings are in `docs/decisions.md` (R45 to R60). The real download from GitHub waits for the repo to be public
(P3-6, BL-243).

### Test figures

- **`RendererInstallWinTest`** (Windows, SH3D's Java, 28 Dec, RTX 3070 Ti; exit 0, the user's renderer and caches
  unchanged, 1703 entries listed): download cut at 0.55 s and resumed in 1.29 s, unpack 1.93 s, smoke test 3.38 s, swap
  0.007 s, cold pre-warm 133.2 s, one Draft render 15.7 s (first frame 13.5 s); then refused while another renderer from
  the test folder ran, and done from the kept zip (unpack 1.86 s, smoke test 2.91 s, swap 0.47 s, pre-warm 0.99 s).
- **The dialogs:** `GpuPhotoDialogWinTest` 25 tests and `PointsOfViewDialogWinTest` 11, exit 0.
- **`DeleteTreeWinTest`** (the swap's delete never follows a junction): 3 of 3 on Windows.
- **Linux:** above, “Task 15: Linux in WSL”.

## Suhayb's checklist (P3-5)

This updates the renderer on your PC from 0.14.0 to 0.15.0 the way a user would, through GPU Photo, from a small server
on your own PC (GitHub is still private). Then it tries the manual route. Close games and other programs that use the
GPU. Claude asks each verdict as a multiple-choice question; a screenshot helps when something looks wrong.

Before you start, Claude has put `Sunroom-0.8.0.sh3p` and the renderer zips into your main folder
`repos\sh3d` (`plugin\build\libs\` and `render-core\dist\0.15.0\`).

**1. Install the plugin.** Close every Sweet Home 3D window (**File → Exit**). Then, in **CMD** (Start → type `cmd` →
Enter):

```
del "%APPDATA%\eTeks\Sweet Home 3D\plugins\Sunroom-*.sh3p"
copy "<repo>\plugin\build\libs\Sunroom-0.8.0.sh3p" "%APPDATA%\eTeks\Sweet Home 3D\plugins\"
```

or in **PowerShell** (Start → type `powershell` → Enter):

```
Remove-Item "$env:APPDATA\eTeks\Sweet Home 3D\plugins\Sunroom-*.sh3p"
Copy-Item "<repo>\plugin\build\libs\Sunroom-0.8.0.sh3p" "$env:APPDATA\eTeks\Sweet Home 3D\plugins\"
```

**2. Start the server and Sweet Home 3D.** Open a WSL (Arch) terminal and run this; leave the window open:

```
cd ~/repos/sh3d && python3 -m http.server 8765 --bind 127.0.0.1 --directory render-core/dist/0.15.0
```

Then, with no Sweet Home 3D window open, in a **new CMD** window:

```
set SUNROOM_RENDERER_DOWNLOAD=http://127.0.0.1:8765
"C:\Program Files\Sweet Home 3D\SweetHome3D.exe"
```

or in a **new PowerShell** window:

```
$env:SUNROOM_RENDERER_DOWNLOAD="http://127.0.0.1:8765"; & 'C:\Program Files\Sweet Home 3D\SweetHome3D.exe'
```

**3. The update.**

1. Open any home and click **Tools → GPU Photo…**. It should say that GPU Photo 0.8.0 needs renderer 0.15.0 and that
   0.14.0 is installed, with the size line, and the button **Install renderer…**.

   Verdict, “Did GPU Photo offer the update?”:
   - a) Pass
   - b) Fail
   - c) A note (write it)

2. Click **Install renderer…** and watch the window: Downloading, Checking the download, Unpacking, Testing the
   renderer, Preparing the GPU, then “The renderer is installed.” The download from your own PC takes only a few
   seconds; preparing the GPU takes from about 10 seconds to 2 minutes. Click **Close**.

   Verdict, “Did the install window show what it was doing and finish?”:
   - a) Pass
   - b) Fail
   - c) A note (write it)

3. Back in GPU Photo, without restarting Sweet Home 3D, click **Render**.

   Verdict, “Did the render work, and does the image look as before?”:
   - a) Pass
   - b) Fail
   - c) A note (write it)

**4. The manual route.** Close Sweet Home 3D. Put the new renderer aside so that GPU Photo offers the install again, in
**CMD**:

```
ren "%LOCALAPPDATA%\Sunroom\renderer" renderer.set-aside
```

or in **PowerShell**:

```
Rename-Item "$env:LOCALAPPDATA\Sunroom\renderer" renderer.set-aside
```

Stop the server (in its WSL window, **Ctrl+C**). Start Sweet Home 3D again with the same two CMD lines (or the
PowerShell line) of step 2.

1. Open a home, **Tools → GPU Photo…**, **Install renderer…**. The window should say the renderer could not be
   downloaded and offer the manual route. (The release page it names is not public yet; do not open it.)
2. Click **Try again**. It should say the same.
3. Click **Install from a file…** and pick this file (paste the path into the file name box):
   `<repo>\render-core\dist\0.15.0\sunroom-renderer-0.15.0-windows-x64.zip`
4. Wait for “The renderer is installed.”, click **Close**, then **Render**.

   Verdict, “Did the manual route install the renderer and render?”:
   - a) Pass
   - b) Fail
   - c) A note (write it)

**If step 4 failed** and there is no `renderer` folder in `%LOCALAPPDATA%\Sunroom`, put the old one back (Sweet Home 3D
closed). Use this only when no `renderer` folder exists, in **CMD**:

```
ren "%LOCALAPPDATA%\Sunroom\renderer.set-aside" renderer
```

or in **PowerShell**:

```
Rename-Item "$env:LOCALAPPDATA\Sunroom\renderer.set-aside" renderer
```

**5. Points of view.** Open a home that has saved points of view and click **Tools → GPU photos at points of view…**. It
should name your GPU and offer **Render…**, with no install button.

Verdict, “Is the points-of-view window ready with the new renderer?”:
- a) Pass
- b) Fail
- c) A note (write it)

**6. Tidy up.** Close Sweet Home 3D and the CMD or PowerShell window you started it from (so that the test address is
gone). When steps 3 to 5 passed, delete the renderer you put aside:

```
rmdir /s /q "%LOCALAPPDATA%\Sunroom\renderer.set-aside"
```

(PowerShell: `Remove-Item -Recurse -Force "$env:LOCALAPPDATA\Sunroom\renderer.set-aside"`.) If something failed, keep it
and tell Claude.

If there is then no `renderer` folder in `%LOCALAPPDATA%\Sunroom`, give the old one its name back. Use this only when no
`renderer` folder exists, in **CMD**:

```
ren "%LOCALAPPDATA%\Sunroom\renderer.set-aside" renderer
```

or in **PowerShell**:

```
Rename-Item "$env:LOCALAPPDATA\Sunroom\renderer.set-aside" renderer
```

## P3-6: release

### Spike

28 Dec 2026. How to run each check again, and the full figures: `docs/audit/p3-6-spike/README.md`. Nothing was
installed, no Sunroom folder or kernel cache was touched, and the downloads and the scratch clone were deleted.

**S1 and S2, the real download from GitHub: both Javas verify it.** `sh3dgpu.install.Download` fetched the pinned
python-build-standalone archive (35,356,674 bytes) and checked its SHA-256: in SH3D's Windows Java (11.0.18) in
11.20 s, and in the Linux 7.5 bundle's (1.8.0_202, headless, WSL) in 13.39 s. No exception. The redirect goes from
`github.com` to `release-assets.githubusercontent.com`. BL-243's risk did not show for this asset; Sunroom's own
release asset is still to be fetched once the repo is public.

**S3, the rewrite's dry run (`git-filter-repo` 2.47.0): all five checks pass.** 865 commits before and after; the 865
trees identical; `ksuhiyp@gmail.com` the only address left (every id changed; the 656 commits that carried the other address got the new one, names kept); 23 message lines changed,
each only in commit hashes; the commit map has 865 entries. No replace refs are left or added (the default is
`delete-no-add`), so old ids do not resolve afterwards. For Task 2: tracked files cite old hashes (440 mentions in 47
files), which the rewrite does not change.

### The rewrite and the new repository

28 Dec 2026, on main. The real rewrite ran as the dry run had: 867 of 867 commits, the tree sequence identical,
`ksuhiyp@gmail.com` the only address left, 0 hits of the old work address in headers, messages and tracked files, 23
message lines changed (only in hashes), 867 entries in `docs/history/commit-map.txt`, no replace refs. A bundle of
every ref was made first, outside the repo. `ksuhiyp/sunroom` was deleted and created again, private and empty, and
main pushed (868 commits; 3,132 blobs scanned before the push). Old hashes are not found on GitHub. The decisions are
in `docs/decisions.md` (28 and 29 Dec).

### Licences and notices

- **By path (REUSE 6.3.0):** `plugin/**` GPL-2.0-or-later, everything else Apache-2.0; 146 headers replaced; `reuse
  lint` compliant. The renderer inspection found no code copied from Sweet Home 3D or SunFlow.
- **In each zip:** `renderer/LICENSE` and `renderer/THIRD-PARTY-NOTICES.txt`, built from
  `render-core/notices/catalogue.json` and the texts beside it: the Python build, every wheel, every native library (a
  file no row covers fails the build), the libraries linked into pyluxcore (44 from LuxCoreDeps v1.0.0 and 11 of
  LuxCore's own tree), the written source offer and NVRTC with its terms.
- **Found on the way:** pyluxcore holds GPL code (JBIG-KIT, Blender header types) on both systems and GNU libiconv
  (LGPL-2.1) on Linux, hence the source offer; the Linux Python's `_dbm` held Berkeley DB and is left out (R-t6a);
  numpy's Linux wheel needs nothing more. The offer's source is archived outside the repo (637 MB, 121 files).

### The product changes (plugin 0.9.0) and the texts

- The support window and the "will not start" sentence name the Issues page and the address, and say an issue is public
  (BL-205 also takes the protocol's words out of the reasons a user reads).
- The support zip hides every listed spelling of the user's folder and the user's name (BL-202).
- `Sunroom-Commit` in the `.sh3p`'s manifest.
- `README.md` for strangers, `docs/user-guide.md`, `docs/release/v0.9.0.md`, the SourceForge ticket text, the issue
  form and `SECURITY.md` (BL-099). The guide's install steps were written from SH3D's source and have not been clicked
  through in the app: that is part 2 of the checklist below.
- **Versions:** renderer 0.15.1 (no code, protocol or image change), plugin 0.9.0, `MIN_RENDERER` "0.15.0".

**R9's "latest SH3D".** 29 Dec 2026: SourceForge's newest desktop release of Sweet Home 3D is 7.6.1 (Windows and
macOS), which the build and `PluginLoadingIT` already use; the newest Linux bundle is 7.5;
`sweethome3d.com/history.jsp` lists nothing newer (its top entry is 7.5.2). Nothing further to test against.

### The release files (from commit `99d53dc`, zips)

| File | Bytes | Unpacked | SHA-256 |
| --- | --- | --- | --- |
| `sunroom-renderer-0.15.1-windows-x64.zip` | 167,512,486 | 360,081,927 | `89d97f6647bfaad12e0a5cb66302d8f8b09496b592c01f06c6a1211c25e8fd04` |
| `sunroom-renderer-0.15.1-linux-x86_64.zip` | 230,509,129 | 559,726,227 | `2fa5ffe87ac9439f107981b6d41092ceadd10b93b2fe39b828ea291505719998` |

The pin (`plugin/renderer-pin.json`) names them under `releases/download/v0.9.0/`. `Sunroom-0.9.0.sh3p` is rebuilt
from the branch's final head before the merge (ruling R-pf3), so its hash is recorded at publishing, in `SHA256SUMS`.

### Test figures

Both GPU runs on 29 Dec 2026, RTX 3070 Ti, driver 621.47, the 0.15.1 zips from a local server, on Suhayb's go.

- **`RendererInstallWinTest`** (Windows, SH3D's Java): exit 0. Download cut at 0.48 s and resumed in 1.17 s, unpack
  2.00 s, smoke test 4.02 s, cold pre-warm 117.1 s (again 0.5 s), first frame 14.6 s, render 15.5 s (37 samples); done
  again from the kept zip (unpack 1.85 s, smoke test 2.81 s, swap 0.46 s, pre-warm 0.91 s).
- **`linux_test.sh`** (Java 1.8.0_202 of SH3D 7.5's bundle, headless, WSL): exit 0. GPU check OK, download 2.17 s,
  unpack 2.13 s, smoke test 1.06 s, cold pre-warm 128.6 s, `hello` 0.55 s (renderer 0.15.1, OptiX off), first frame
  1.6 s, Draft done in 2.56 s (21 samples); the user's folders unchanged (15 entries).
- **Renderer suite, GPU hidden** (ruling R-gpu): 29 Dec, on this branch: 2,378 passed, 1 failed, 1 skipped, 8 deselected (388 s); the failure is the known
  flake `test_AC_12_3_window_frames_blend_without_a_halo` (`config/gate-flakes.json`), which passed when run alone.
- **`./gradlew build`:** 29 Dec: successful; 983 unit and 12 integration tests, 0 failed, 0 skipped.
- **`release_check.py`:** on the built files (29 Dec, commit `4a42355`, with `--assets`): exit 0, all seven repo checks and
  `forbidden_assets`, `notices` and `assets_match_pin` pass; the assets were `Sunroom-0.9.0.sh3p`, both zips and the
  manifest. `--tag` has not run: it needs the tag, after the merge. The repo checks pass again on this records commit.

The GPU suite (`-m gpu`) and the other Windows classes were not run for P3-6: the renderer's code is unchanged. The PC
has crashed in GPU test runs (bugcheck 0x133, 22 and 28 Dec), and finding the cause is in the backlog.

### The release (29 Dec 2026)

- **Merge:** `p3-6-release` merged into main as `dae5a94` (`--no-ff`, its tree that of the branch's head `68ca5c8`).
  `Sunroom-0.9.0.sh3p` was rebuilt from `68ca5c8` (`Sunroom-Commit` `68ca5c8`): 485,440 bytes, SHA-256
  `d6b86a639843d756dd710362e74dd7353c64a1afeb75f6271569ed2da026753d`. The release files are kept outside any worktree,
  in `~/backups/sunroom-release/v0.9.0/` (ruling R-fr1).
- **Tag and check:** the tag `v0.9.0` on `dae5a94`; `release_check.py --assets ~/backups/sunroom-release/v0.9.0 --tag
  v0.9.0`: exit 0, all 11 checks pass, `tag` included.
- **Public:** main and the tag pushed; the repository made public with its description and topics, Issues on, the Wiki
  off and private vulnerability reporting on; the repository page and the raw README read without signing in.
- **Published:** v0.9.0 as a GitHub pre-release, <https://github.com/ksuhiyp/sunroom/releases/tag/v0.9.0>, with five
  files: the `.sh3p`, both zips, the manifest and `SHA256SUMS` (402 bytes). Each was downloaded back without signing in
  and matched its size and SHA-256.
- **Real download test (BL-243):** after publishing, the plugin's own download code fetched the pinned zip from its
  GitHub address, through GitHub's redirect: Windows `RealDownloadNetTest` in SH3D 7.6.1's Java 11.0.18, 167,512,486
  bytes in 237.45 s; Linux `linux_test.sh --real-download` in the 7.5 bundle's Java 1.8.0_202, 230,509,129 bytes in
  183.67 s. Both exit 0, size and SHA-256 as pinned, the user's folders unchanged.

## Suhayb's checklist (P3-6)

**Run these after the release is published:** the repository public and v0.9.0 up as a pre-release. Claude says when.
They replace P3-5's checklist. Close games and other programs that use the GPU. Claude asks each verdict as a
multiple-choice question; a screenshot helps when something looks wrong. The commands are given for **CMD** (Start,
type `cmd`, Enter) and **PowerShell** (Start, type `powershell`, Enter); use one.

The release page is <https://github.com/ksuhiyp/sunroom/releases/tag/v0.9.0>.

### Part 1: your own account (the update to renderer 0.15.1 from GitHub)

**1.1** Close every Sweet Home 3D window (**File → Exit**), and any CMD or PowerShell window left from an earlier
checklist. Remove the old plugin.

CMD:

```
del "%APPDATA%\eTeks\Sweet Home 3D\plugins\Sunroom-*.sh3p"
```

PowerShell:

```
Remove-Item "$env:APPDATA\eTeks\Sweet Home 3D\plugins\Sunroom-*.sh3p"
```

**1.2** In your browser, open the release page and click `Sunroom-0.9.0.sh3p` to download it. Double-click the file in
your Downloads folder. When Sweet Home 3D says the plug-in was imported, close it completely and start it again from
the Start menu.

**1.3** Open a home, **Tools → GPU Photo…**. It should say that GPU Photo 0.9.0 needs renderer 0.15.1 and name the
version installed (0.14.0, or 0.15.0 if you ran P3-5's checklist), with the size line, and **Install renderer…**.

Verdict, "Did GPU Photo offer the update?":
- a) Pass
- b) Fail
- c) A note (write it)

**1.4** Click **Install renderer…**. It downloads about 168 MB from GitHub, checks, unpacks, tests and prepares the
graphics card. Wait for "The renderer is installed.", then **Close**.

Verdict, "Did the download from GitHub and the install finish?":
- a) Pass
- b) Fail
- c) A note (write it)

**1.5** Choose **Draft**, click **Render**, then **Save…** and save the image as PNG.

Verdict, "Did the render and Save work?":
- a) Pass
- b) Fail
- c) A note (write it)

**1.6** Check the installed version. It should print `0.15.1`.

CMD:

```
findstr /b "__version__" "%LOCALAPPDATA%\Sunroom\renderer\python\Lib\site-packages\sunroom_render\__init__.py"
```

PowerShell:

```
Select-String "^__version__" "$env:LOCALAPPDATA\Sunroom\renderer\python\Lib\site-packages\sunroom_render\__init__.py"
```

Verdict, "What did it print?":
- a) 0.15.1
- b) Another version or an error (write it)

### Part 2: a clean Windows account (R1)

This checks what a stranger gets, and whether the user guide's steps are right for Sweet Home 3D 7.6.1. Follow
[the guide](user-guide.md) as written, and note anything it says that you do not see.

**2.1** Create a local account (it needs admin rights). **Settings → Accounts → Other users → Add account → I don't
have this person's sign-in information → Add a user without a Microsoft account**; name it `sunroomtest`. Or, in a CMD
or PowerShell window **run as administrator** (the same line in both; it asks for a new password):

```
net user sunroomtest * /add
```

**2.2** Sign out, and sign in as `sunroomtest`. Sweet Home 3D is installed for all users, so it is there.

**2.3** In the browser, open the release page, download `Sunroom-0.9.0.sh3p` and double-click it, as the guide's
"Install the plugin" says. Close Sweet Home 3D completely and start it again.

Verdict, "Did the guide's install steps work as written?":
- a) Pass
- b) Fail
- c) A note (write what differed)

**2.4** Make a small home (a room, a piece of furniture), or open one of Sweet Home 3D's examples. **Tools → GPU
Photo…** should check the graphics card and offer **Install renderer…** with the size line. Install it. The first
preparation of the graphics card takes about 2 minutes.

Verdict, "Did the renderer install without asking for administrator rights?":
- a) Pass
- b) Fail
- c) A note (write it)

**2.5** Choose **Draft**, **Render**, then **Save…**.

Verdict, "Did you get an image and save it?":
- a) Pass
- b) Fail
- c) A note (write it)

**2.6** Click **Support file…**. The window should name the Issues page and the address, say that an issue is public and
what stays unhidden, and save the zip. Open `about.txt` in the zip: your account's folder reads `~`.

Verdict, "Is the support window clear, and is the name hidden?":
- a) Pass
- b) Fail
- c) A note (write it)

**2.7** Sign out, sign in as yourself, and delete the account: **Settings → Accounts → Other users → sunroomtest →
Remove → Delete account and data**. Or, as administrator, `net user sunroomtest /delete` (CMD or PowerShell; this
leaves its folder under `C:\Users`).

### Part 3: the other Linux machine, no NVIDIA card (R5, R9)

These are Linux terminal commands.

**3.1** Download Sweet Home 3D's Linux bundle (7.5, 64-bit) from <https://www.sweethome3d.com/download.jsp> and
`Sunroom-0.9.0.sh3p` from the release page, both into `~/Downloads`. Then:

```
cd ~/Downloads && tar -xzf SweetHome3D-7.5-linux-x64.tgz
./SweetHome3D-7.5/SweetHome3D ~/Downloads/Sunroom-0.9.0.sh3p
```

When it says the plug-in was imported, close it and start it again with `./SweetHome3D-7.5/SweetHome3D`.

Verdict, "Did the plugin load, with GPU Photo… in the Tools menu?":
- a) Pass
- b) Fail
- c) A note (write it)

**3.2** Open a home, **Tools → GPU Photo…**. It should say "GPU Photo needs an NVIDIA graphics card, and none was
found", with no download offered, **Render** off, and **Use SH3D photo…**.

Verdict, "Did it say there is no NVIDIA card, before any download?":
- a) Pass
- b) Fail
- c) A note (write it)

**3.3** Click **Use SH3D photo…**.

Verdict, "Did Sweet Home 3D's own photo window open?":
- a) Pass
- b) Fail
- c) A note (write it)

### Two short items

**Keep a second copy of the source archive off this PC.** The source offer runs for at least three years, and
`~/backups/sunroom-source-offer/` (637 MB, 121 files) is the only copy. With a USB drive as `E:` (change the letter),
and `<distro>` and `<user>` being your WSL distribution and Linux user:

CMD:

```
robocopy "\\wsl.localhost\<distro>\home\<user>\backups\sunroom-source-offer" "E:\sunroom-source-offer" /E
```

PowerShell:

```
Copy-Item -Recurse "\\wsl.localhost\<distro>\home\<user>\backups\sunroom-source-offer" "E:\sunroom-source-offer"
```

Verdict, "Is there a second copy?":
- a) Yes
- b) Not yet

**Look over the public repository page**, <https://github.com/ksuhiyp/sunroom>, signed out or in a private window: the
README, the licence line, the release, and the **Security** tab's "Report a vulnerability" button.

Verdict, "Is the public page as you want it?":
- a) Pass
- b) Fail
- c) A note (write it)

### Results

- **Part 1** (29 Dec 2026): 1.3, 1.4 and 1.5 pass. 1.6: renderer 0.15.1 installed, its `build-info.json` naming commit
  `99d53dc`; both Draft jobs ended done on the GPU. Windows neither restarted nor reset its display driver during the
  steps. BL-245 closed.
- **Part 2** (30 Dec 2026, a new local account): 2.3, 2.4, 2.5 and 2.6 pass: the guide's install steps as written, the
  renderer installed with no administrator prompt, an image rendered and saved, the support window clear and the
  account's folder written `~` in `about.txt`. Step 2.7, deleting the account, was still to do when this was written.
- **Part 3 and the two short items:** set aside by Suhayb on 30 Dec 2026, pending: the Linux machine without an NVIDIA
  card (R5, R9), the second copy of the source archive, and his look at the public page signed out (R8).

## P3-7: ready to announce

30 Dec 2026, on the branch `p3-7-launch-polish` from main `e4d113e`. Design:
`docs/superpowers/specs/2026-12-29-phase3-plan7-launch-polish-design.md` (approved 29 Dec). Suhayb approved the plan on
30 Dec. v0.9.0 is public and not announced: 0.9.1 comes first. The merge, the publishing of v0.9.1, the real download
test and the checklist below are still to come.

### What was built

- **Open in viewer** (BL-154), a button beside **Save…** in GPU Photo. Each click writes the image as shown, a PNG at
  full size (a Spherical image with its 360° tags), as `view N - <home>.png` in the render's job folder, N being the
  first free number, and opens it with the system's viewer. Save…, Open in viewer and the Brightness row are off
  meanwhile (`ViewCopy`, `SystemOpener`).
- **The credit** (BL-263): "Rendered with LuxCoreRender", a link to <https://luxcorerender.org>, on a row of its own in
  GPU Photo and in GPU photos at points of view (`CreditLink`). The tooltip is the address; a browser that cannot be
  started adds one line to `plugin.log`. Tools get HTTP 403 and a Cloudflare check from the address, so its page has
  not been seen.
- **README** (BL-263): badges, one large render, features with one measured time, a gallery, why this exists, credits,
  a donation address. Seven JPEGs in `docs/images/` (803,131 bytes), from the 15 Dec gate run, with their own
  `REUSE.toml` entry and `LICENSES/LicenseRef-Golden-Renders.txt`.
- **User guide:** "Get Sweet Home 3D" first, "Open in viewer", a "Lamps" paragraph and a sentence on what GPU Photo
  fetches from the internet.
- **Plugin 0.9.1.** The renderer is unchanged: the same 0.15.1 zips, the pin's three addresses moved to v0.9.1, sizes
  and hashes as they were. `docs/release/v0.9.1.md` is new; the SourceForge ticket text and the gate check's plugin
  version say 0.9.1.

Commits: `564f8d3` (the copy and the opener), `72fbfaf` (the button), `2c6cae4` (the credit), `02b6f4d` (the gallery),
`0e8251d`, `3deecbf`, `9865da3` (README and guide), `6691ed6` (0.9.1, the pin and the release texts), `0c7334b` (Open in viewer's own
failure text).

### Test figures

No GPU work on this branch (the renderer's code is unchanged), so the GPU suite was not run.

- **Plugin unit tests** (after the first commit): 990 tests, 0 failed, 1 skipped; `ViewCopyTest` 7 of them.
- **Windows, scripted renderer** (after the credit): `ViewerAndCreditWinTest` 10 tests and `PointsOfViewDialogWinTest`
  11, 0 failed.
- **`GpuPhotoDialogWinTest`**, which needs the real GPU: run once at the end of the branch with Suhayb's OK (30 Dec
  2026, on `e65289a`, the GPU idle before and after): 25 tests, 0 failures, 0 errors, 0 skipped.
- **`plugin/tools` pytest**, GPU hidden, `-m "not gpu"` (after the version change): 858 passed.
- **`./gradlew build`** (after the version change): successful. The `.sh3p` it built predates its commit, so the release
  file is rebuilt from the final commit.
- **`release_check.py`** (at `6691ed6`): exit 0, all seven repo checks. `--assets` and `--tag` have not run for 0.9.1.

### The history: what was kept, changed and left out

Each quotation in the README was matched byte for byte at its source, the typo "avalaible" included.

- "LuxRender's runs included", from the design's line on the 2018 test, is left out for length; the source confirms it.
- Dates are given as years. The design's "Dec 2023: asked again" was imprecise (the thread began in August 2023), and
  the 2020 post's page and address give different days.
- The 2018 article names no author, so it is "a 2018 test", not one "eTeks publishes".
- The text is 173 words against the design's "about 150".

### The coordinator's rulings

- **R1, R1a:** commits name the model that wrote them in their trailer, not the model the plan's text names.
- **R2:** the real look at a render and Windows' viewer (the plan's Task 5, step 6) moved to Suhayb's checklist: the
  plugin's install is his step, the viewer's window can only be judged on his screen, and GPU runs have crashed this PC.
- **R3, R3a:** P3-6, BL-243 and BL-245 were already done and are left as they are. P3-7's checkpoint on the roadmap and
  backlog pages is made after the final review's fixes, as the branch's last commit before the merge question.
- **R4:** subagents returned their reports as text.
- **R5:** no subagent runs tests with the GPU visible; Windows tests here use the scripted renderer, one class at a time.
- **R6:** `GpuPhotoDialogWinTest` renders for real, so it was not run per task: it ran once at the end of the branch,
  with Suhayb's OK (25 of 25). **R15:** that result is recorded after the merge, so the release's `.sh3p` (built from
  `e65289a`) has the same tree as the tagged merge commit `e3bdb5b`.
- **R7:** the README task was split in two: the images and their rights, then the texts.
- **R8:** "Lamps that glow" stays in the README's features, as the design lists it; the guide got a paragraph, so that
  every feature is in the guide.
- **R9:** the README says "Day, dusk or night", as the design does.
- **R10:** the records were split in two: this log and the decisions, then CLAUDE.md and the gate page.

### Open for the final review

- **Fixed: a duplicate text key, found while writing this record.** `GPU_PHOTO.openFailed` was in the plugin's
  `package.properties` twice (Open in viewer's message, and "GPU Photo could not open"); the later one won, so a failed
  Open in viewer did not suggest **Save…**, against the design and the guide. Fixed in 0c7334b: the key is now
  `GPU_PHOTO.openInViewerFailed`, a duplicate-key test was added, and the Windows tests assert the shown text.
- A long home name is in the copy's path twice (job folder and file name), which may pass Windows' 260 characters;
  the coordinator recommends cutting the name in the copy at about 40.
- Smaller test gaps: the long-name test has no time limit, the button row is checked only at its packed size, the
  one-copy test counts opener calls, and some test helpers touch Swing off the event thread.
- Wording: the history's length and its thin praise of SH3D, "lit as before" in the guide, the independence line without
  Space Mushrooms, and "the only thing GPU Photo fetches" (a home with textures at web addresses would have them read
  too).

### The release (30 Dec 2026)

Each step on Suhayb's OK. He compared the donation address with his wallet ("Matches my wallet") and read the README
preview and the pictures of both windows ("Reads right") before the merge.

- **Merge:** `p3-7-launch-polish` into main with `--no-ff` as `e3bdb5b`, whose tree is the branch tip `e65289a`'s (the
  `.sh3p`'s `Sunroom-Commit`); tag `v0.9.1` on it (lightweight, as `v0.9.0`); records commit `4f0b34d`. The worktree and
  the branch removed.
- **Release check:** `release_check.py --assets ~/backups/sunroom-release/v0.9.1 --tag v0.9.1` exit 0, all 11 checks.
  The folder holds `Sunroom-0.9.1.sh3p` (492,874 bytes, SHA-256 `f2d41ce8…`) and the two renderer zips and manifest
  copied from `v0.9.0/`, byte for byte (SHA-256 compared).
- **Pushed** main (`e4d113e..4f0b34d`) and the tag `v0.9.1`.
- **Published:** `publish_release.py publish --tag v0.9.1` created the pre-release and uploaded the `.sh3p`, both zips,
  the manifest and `SHA256SUMS`, then downloaded each back signed out: sizes and SHA-256 matching. `supersede --tag
  v0.9.0 --by v0.9.1` added "Superseded by Sunroom 0.9.1: use that version instead." to v0.9.0's notes.
- **Real download test (BL-243) on 0.9.1:** the plugin's own download code fetched the pinned zips from their v0.9.1
  addresses. Windows, `RealDownloadNetTest` in SH3D 7.6.1's Java 11.0.18: 167,512,486 bytes in 197 s; Linux,
  `linux_test.sh --real-download` in the 7.5 bundle's Java 1.8.0_202: 230,509,129 bytes in 203 s, the user's folders
  unchanged. Both exit 0, size and SHA-256 as pinned.
- **Next:** Suhayb's checklist (P3-7), below; then the gate.

## Suhayb's checklist (P3-7)

**Run these after v0.9.1 is published.** Claude says when. They replace P3-6's checklist. Close games and other programs
that use the GPU. Claude asks each verdict as a multiple-choice question; a screenshot helps when something looks wrong.
The commands are given for **CMD** (Start, type `cmd`, Enter) and **PowerShell** (Start, type `powershell`, Enter); use
one.

The release page is <https://github.com/ksuhiyp/sunroom/releases/tag/v0.9.1>.

Left out from P3-6's: the renderer's update and download on your own account and the version command. Your account has
renderer 0.15.1 since 29 Dec, and 0.9.1 uses the same one.

### Part 1: your own account (plugin 0.9.1)

**1.1** Close every Sweet Home 3D window (**File → Exit**). Remove the old plugin files.

CMD:

```
del "%APPDATA%\eTeks\Sweet Home 3D\plugins\Sunroom-*.sh3p"
```

PowerShell:

```
Remove-Item "$env:APPDATA\eTeks\Sweet Home 3D\plugins\Sunroom-*.sh3p"
```

**1.2** In your browser, open the release page and click `Sunroom-0.9.1.sh3p` to download it. Double-click the file in
your Downloads folder. When Sweet Home 3D says the plug-in was imported, close it completely and start it again from
the Start menu.

**1.3** In the browser, download <https://www.sweethome3d.com/examples/SweetHome3DExample7.sh3d>, then in Sweet Home 3D
open it with **File → Open…** from your Downloads folder. Choose **Tools → GPU Photo…**. It should name your graphics
card and offer **Render**, with no **Install renderer…** button and no download.

Verdict, "Did GPU Photo start without asking for the renderer?":
- a) Pass
- b) Fail
- c) A note (write it)

**1.4** Before rendering, look below the buttons: "Rendered with LuxCoreRender" is there, at the right. **Save…** and
**Open in viewer** are off.

Verdict, "Is the credit there before a render, and does the link look right?":
- a) Pass
- b) Fail
- c) A note (write it)

**1.5** Choose **Draft**, click **Render** and wait for the finished image. Click **Open in viewer**, to the right of
**Save…**. Windows' image viewer (Photos, or the one you use for PNG files) should open with the same image.

Verdict, "Did Open in viewer show the image?":
- a) Pass
- b) Fail
- c) A note (write it)

**1.6** Leave the viewer open and click **Open in viewer** again. Then press Win+R, type `%LOCALAPPDATA%\Sunroom\jobs`,
Enter, and open the newest folder whose name begins with `SweetHome3DExample7`. It should hold
`view 1 - SweetHome3DExample7.png` and `view 2 - SweetHome3DExample7.png`, and no message should have appeared.

Verdict, "Did the second click open a second copy?":
- a) Pass
- b) Fail
- c) A note (write it)

**1.7** Click the text **Rendered with LuxCoreRender**. Your browser should open <https://luxcorerender.org>. The site
may show a Cloudflare check first; wait for the page.

Verdict, "Did the credit open LuxCoreRender's site?":
- a) Pass
- b) Fail
- c) A note (write what you saw)

**1.8** Close the GPU Photo window. With the same home, choose **Tools → GPU photos at points of view…**. "Rendered with
LuxCoreRender" should be there before anything is rendered; a click opens the same site. Close the window without
**Render…**.

Verdict, "Is the credit right in the points-of-view window?":
- a) Pass
- b) Fail
- c) A note (write it)

### Part 2: a clean Windows account (R1), on 0.9.1

P3-6's part passed on 0.9.0; this is the same check on the release that will be announced. Follow
[the guide](user-guide.md) as written, and note anything it says that you do not see.

**2.1** If the account `sunroomtest` from P3-6's checklist still exists, delete it first: **Settings → Accounts → Other
users → sunroomtest → Remove → Delete account and data**. Then create it again (it needs admin rights): **Settings →
Accounts → Other users → Add account → I don't have this person's sign-in information → Add a user without a Microsoft
account**; name it `sunroomtest`. Or, in a CMD or PowerShell window **run as administrator** (the same line in both; it
asks for a new password):

```
net user sunroomtest * /add
```

**2.2** Sign out, and sign in as `sunroomtest`. Start Sweet Home 3D once and close it.

**2.3** In the browser, open the release page, download `Sunroom-0.9.1.sh3p` and double-click it, as the guide's
"Install the plugin" says. Close Sweet Home 3D completely and start it again.

Verdict, "Did the guide's install steps work as written?":
- a) Pass
- b) Fail
- c) A note (write what differed)

**2.4** Make a small home (a room, a piece of furniture), or download the example home of step 1.3 and open it. **Tools
→ GPU Photo…** should check the graphics card and offer **Install renderer…** with the size line. Install it. It
downloads about 168 MB from GitHub; the first preparation of the graphics card takes about 2 minutes. Wait for "The
renderer is installed.", then **Close**.

Verdict, "Did the renderer download and install without asking for administrator rights?":
- a) Pass
- b) Fail
- c) A note (write it)

**2.5** Choose **Draft**, **Render**, then **Save…**, and then **Open in viewer**.

Verdict, "Did you get an image, save it and open it in the viewer?":
- a) Pass
- b) Fail
- c) A note (write it)

**2.6** Click **Support file…**. The window should name the Issues page and the address, say that an issue is public and
what stays unhidden, and save the zip. Open `about.txt` in the zip: your account's folder reads `~`.

Verdict, "Is the support window clear, and is the name hidden?":
- a) Pass
- b) Fail
- c) A note (write it)

**2.7** Sign out, sign in as yourself, and delete the account: **Settings → Accounts → Other users → sunroomtest →
Remove → Delete account and data**. Or, as administrator, `net user sunroomtest /delete` (CMD or PowerShell; this
leaves its folder under `C:\Users`).

### Part 3: the other Linux machine, no NVIDIA card (R5, R9)

Set aside on 30 Dec and still pending. These are Linux terminal commands.

**3.1** Download Sweet Home 3D's Linux bundle (7.5, 64-bit) from <https://www.sweethome3d.com/download.jsp> and
`Sunroom-0.9.1.sh3p` from the release page, both into `~/Downloads`. Then:

```
cd ~/Downloads && tar -xzf SweetHome3D-7.5-linux-x64.tgz
./SweetHome3D-7.5/SweetHome3D ~/Downloads/Sunroom-0.9.1.sh3p
```

When it says the plug-in was imported, close it and start it again with `./SweetHome3D-7.5/SweetHome3D`.

Verdict, "Did the plugin load, with GPU Photo… in the Tools menu?":
- a) Pass
- b) Fail
- c) A note (write it)

**3.2** Open a home, **Tools → GPU Photo…**. It should say "GPU Photo needs an NVIDIA graphics card, and none was
found", with no download offered, **Render** off, and **Use SH3D photo…**.

Verdict, "Did it say there is no NVIDIA card, before any download?":
- a) Pass
- b) Fail
- c) A note (write it)

**3.3** Click **Use SH3D photo…**.

Verdict, "Did Sweet Home 3D's own photo window open?":
- a) Pass
- b) Fail
- c) A note (write it)

### The public page and the source archive

**4.1** In a private browser window (not signed in), open <https://github.com/ksuhiyp/sunroom> and read the README: the
badges, the gallery, "Why this exists", "Support the project", the licence line, the release and the **Security** tab's
"Report a vulnerability" button. In the gallery, the Tiny flat picture's window shows the home's own flat green ground
under a dark sky band: that is the render as made.

Verdict, "Do the credit and the README read right?":
- a) Pass
- b) Fail
- c) A note (write it)

Verdict, "Does the Tiny flat picture belong in the gallery?":
- a) Keep it
- b) Replace or remove it
- c) A note (write it)

**4.2** Keep a second copy of the source archive off this PC, if you have not yet. The source offer runs for at least
three years, and `~/backups/sunroom-source-offer/` (637 MB, 121 files) is the only copy. With a USB drive as `E:`
(change the letter), and `<distro>` and `<user>` being your WSL distribution and Linux user:

CMD:

```
robocopy "\\wsl.localhost\<distro>\home\<user>\backups\sunroom-source-offer" "E:\sunroom-source-offer" /E
```

PowerShell:

```
Copy-Item -Recurse "\\wsl.localhost\<distro>\home\<user>\backups\sunroom-source-offer" "E:\sunroom-source-offer"
```

Verdict, "Is there a second copy?":
- a) Yes
- b) Not yet

### Results

- **Part 1** (30 Dec 2026, Suhayb's account, plugin 0.9.1 from the release page): 1.3 to 1.8 pass. GPU Photo started on
  the installed renderer 0.15.1 with no download; the credit showed before a render; on a real Draft render of Example 7,
  **Open in viewer** showed the image in Windows' viewer, and a second click wrote a second copy (`view 1 - …` and
  `view 2 - …` in the job folder) with no message; the credit opened luxcorerender.org in the browser from GPU Photo and
  from the points-of-view window. This is also the GPU look that ruling R2 moved out of Task 5.
- **Part 2** (30 Dec 2026, a new local account `sunroomtest`): 2.3 to 2.6 pass: the guide's install steps as written,
  the renderer downloaded from the v0.9.1 release and installed with no administrator prompt, an image rendered, saved
  and opened in the viewer, the support window clear and the account's folder written `~` in `about.txt`. 2.7: the
  account deleted.
- **4.1** (30 Dec 2026): pass. Suhayb read the public page signed out (the README's badges, gallery, "Why this exists",
  "Support the project", the licence line, the release and the Security tab's "Report a vulnerability"); the Tiny flat
  picture stays in the gallery.
- **4.2** (30 Dec 2026): not yet. Suhayb put the second copy of the source archive off for later; it is BL-266 (P3)
  in the backlog. It is no gate criterion.
- **Part 3:** put off by Suhayb on 30 Dec 2026 ("part 3 later"), pending: the Linux machine without an NVIDIA card
  (R5, R9). The gate page was written up for his verdict without it (`docs/phase3-gate.md`).
- **The gate:** Suhayb's go on 30 Dec 2026 (`docs/phase3-gate.md`).
- **The announcement:** Suhayb posted the SourceForge ticket on 30 Dec 2026, https://sourceforge.net/p/sweethome3d/plug-ins/72/.
  Checked the same day: public, its `Sunroom-0.9.1.sh3p` has the release file's SHA-256 (`f2d41ce8…`), its GitHub links
  open, and v0.9.1 is no longer a pre-release. Its text is fuller than the prepared one; `docs/release/sourceforge-ticket.md`
  now holds it as posted.
