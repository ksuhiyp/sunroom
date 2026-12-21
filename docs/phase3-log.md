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
  JVM with `-Xmx6144m`. Its image is `plugin/build/windows-out/preset-timing-sunflow.png` (git-ignored).
- The full run took 14 min 7 s (847 s) and ended `done` on the GPU, not stopped, at the size asked for, in every
  render. Every render ended by its sample halt, never by the time cap.

Run file: `plugin/build/windows-out/preset-timing.json` (git-ignored; written by `plugin/tools/windows_test.sh --select
PresetTimingWinTest --timeout 5400`, copied from `sunroom.out`). All its runs are in the last table below.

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
- A render takes more samples than its halt: 63 to 75 % more at Draft at 1024 × 768, 31 % more at 1024 × 1024, 0 to
  9 % more at Standard and 0 to 12 % more at High (`samples` per run in the last table).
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
