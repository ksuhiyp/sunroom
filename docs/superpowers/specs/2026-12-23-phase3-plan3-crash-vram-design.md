# Phase 3 Plan 3 (P3-3): Crash, VRAM and large homes — design

Date: 23 Dec 2026 (written up 24 Dec). Status: **approved by Suhayb on 24 Dec 2026**. Parent: the Phase 3 design
(`docs/superpowers/specs/2026-12-17-phase3-ship-locally-design.md`, §3 goal 3, §5 R4, §6 P3-3, §8). Roadmap: P3-3, the
third plan of Phase 3's budget (size M). Backlog: BL-024, BL-025, BL-027, BL-028, BL-029, BL-030, and BL-051 (proposed
here, §2). Requirements: UC-07, UC-09, UC-22; AC-07-1, AC-09-1, AC-09-2, AC-22-1; TH-05, TH-06, TH-24.

SH3D sources are cited as `vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/<path>:LINE`, shortened here to
`<path>:LINE`.

## 1. Intent

Phase 3 ships GPU Photo to strangers whose GPUs, homes and habits we have never seen. Today four things can go wrong in
front of them:

1. **Stop at a large size fails.** At 4096 × 3072 a Stop takes 5.4 to 5.8 s (`docs/phase2-log.md:1965`), so the
   client's TH-05 rule (2 s) kills the renderer every time: the stopped image is lost and the loaded home with it. A
   Stop during a large home's warm start can do the same (BL-024, BL-025).
2. **A render that does not fit in the GPU's memory does not fail; it crawls.** On Windows the NVIDIA driver's default
   spills to system memory instead of reporting out of memory: the AC-09-2 test home rendered "out of core" with a
   22.6 GB working set and heavy paging (`docs/phase1-log.md:358`). The user gets no message, just a machine that
   grinds. The image size alone can do this: the film at 4096 × 3072 took 2.6 GB on top of the idle 1.5 GB
   (`docs/phase2-log.md:1819`), and GPU Photo accepts sides up to 16384.
3. **The out-of-memory message has never been seen on Windows** (BL-027), and two messages around it mislead
   (BL-051; "Try … Draft quality", which saves no memory).
4. **SH3D itself can run out of Java memory** copying a huge home (BL-029) or holding a huge image in the dialog
   (BL-030), and the first escapes on the event thread.

P3-3 makes all of this end in a plain sentence: Phase 3's goal 3, "nothing the renderer does takes SH3D down or touches
the open home", and R4: a killed renderer, a full GPU, a home whose textures exceed VRAM, Stop at 4096 × 3072 within
TH-05, with SH3D up, saying why, the home unchanged.

## 2. Decisions

| Topic | Decision | By |
| --- | --- | --- |
| A render that will not fit in GPU memory | **Check before rendering.** Shrink the home's textures to a budget set by the GPU's memory, the same for every camera. When the image size alone cannot fit, do not start: say so and name a size that fits | Suhayb, 23 Dec ("A") |
| Where the size is checked | **Both windows check the size up front**, as it is typed, against hello's GPU memory and per-pixel figures kept once in `config/tunables.json`. The renderer shrinks textures and makes the last check against the memory actually free, refusing with a message that names other programs' use | Suhayb, 23 Dec ("2") |
| How textures shrink | By the renderer while it reads them; biggest first, by halving, never below SH3D's own preferred texture size (512 px); the sky picture never; the same for every camera. Not LuxCore's own resize policies (§4) | Claude's call, shown to Suhayb on 23 Dec |
| Stop | The renderer halts LuxCore and says `stopping` within TH-05, frees the GPU's memory, then writes the stopped image under a longer deadline that grows with the image size. A Stop while the scene loads or starts waits for it instead of killing the renderer | Claude's call, shown on 23 Dec |
| What the check counts before anything is built | A pre-scan of the package (materials, sky picture, lamps, triangle counts) gives, per home, every film output the job *can* read; the build's own findings never feed the check, so a home's first render and its reuse get the same texture plan (§5.4) | Claude's call, 24 Dec (builder check) |
| The client's deadlines on slower PCs | They grow with the job (package size, megapixels), sized from the reference PC with a margin of 4; a render that reached its end (`finishing`) is never killed, as today: only the process watch (TH-06) stays (§5.6) | Claude's call, 24 Dec (builder check) |
| The spike as a stop point | When the fitted model under-predicts any job of the grid, or over-predicts by more than the larger of 512 MB and 10 % of the need, the plan stops for Suhayb's call, as P2-7's spike did (§5.2) | Claude's call, 24 Dec (builder check) |
| Which memory ran out | `out-of-memory` says whether it was the GPU's or the PC's, each with its own sentence (§5.7, §5.10) | Claude's call, 24 Dec (builder check) |
| BL-027's Windows test | Needs NVIDIA's "Prefer No Sysmem Fallback" set for the renderer's `python.exe` (NVIDIA Control Panel, may need admin rights), set and later reset by Suhayb as a checklist step. We never change a user's driver settings (CLAUDE.md rule 7) | Claude's call; the step is Suhayb's |
| BL-051 (out-of-memory classified loosely) | Joins P3-3: it decides which message a memory failure gets, which is this plan's subject (size S) | Claude's call; Suhayb may drop it |
| Size | One plan, the top end of M (about 15 tasks), as budgeted | Claude's call |

## 3. Goals, non-goals, anti-goals

**Goals**

1. A size that cannot fit in the GPU's memory even on an empty GPU is refused in the window as it is typed, with the
   memory it needs, the memory the GPU has and the largest size of the same proportions that fits (both windows).
2. A home whose textures do not fit renders on the GPU with some textures shrunk, at about the speed of a home that
   fits; the renderer's log lists each texture shrunk and the window says how many (AC-22-1).
3. A job that cannot fit in the memory free right now is refused by the renderer before it loads anything, with what it
   needs, what is free and what other programs use (AC-09-2).
4. Stop at 4096 × 3072, and at the largest size the check allows, is acted on within TH-05: the renderer says
   `stopping`, the GPU's memory comes back, the stopped image is saved, and the same renderer renders the next job
   with the home still loaded (AC-07-1; BL-024).
5. A Stop while the home loads or starts never kills the renderer (BL-025). When rendering has ended on its own and the
   image is being denoised and written, the window says "Finishing…" and Stop is off (BL-028).
6. On Windows, with the driver set to fail rather than spill, a job that runs out of GPU memory ends with the
   out-of-memory message, SH3D up, and the next render works (AC-09-2's message path; BL-027).
7. SH3D running out of its own memory during a render's preparation or display gives a message, never an escaped
   error, and the home is unchanged; the dialog holds images at display size, not at render size (BL-029, BL-030).
8. A renderer crash still ends with a message within TH-06, SH3D usable and the home unchanged (AC-09-1, re-checked).

**Non-goals**

- Previews every second (TH-04) at large sizes, and a cap on the preview's size.
- A host-memory budget: a home whose textures fit the GPU but not the PC's RAM is BL-026's, which stays open. (Shrunk
  textures also shrink the renderer's host memory, so the AC-09-2 test home's 22.6 GB goes with them.)
- More than one GPU, non-NVIDIA GPUs, and the memory of CPU jobs (the checks apply to GPU jobs only).
- The first-run kernel compile (about 2 min, uninterruptible): a Stop during it still kills the renderer at TH-05, as
  today (protocol §6).
- Testing on native Linux; LuxCore's out-of-core mode.
- Rewording the older `why.*` texts and the crash advice: BL-205, still open (P3-5 reworks the install advice). P3-3
  writes its own new and changed texts in plain words.

**Anti-goals** (failure even if it works)

- Any change to the image of a home whose textures fit, at a size that fits: no texture shrunk, the golden homes as
  before.
- A size refused up front that would render on an empty GPU.
- SH3D going down, or the open home changed, whatever the renderer or the GPU does.
- A wait with no end: every client wait keeps a deadline or a watch on the renderer's process.

## 4. Approaches

**When a render will not fit** (Suhayb chose A):

- **A, check first and fit (chosen).** Predict the job's GPU memory from the image size, its outputs, the home's
  geometry and textures; shrink textures to fit; refuse what cannot fit. The user hears before waiting, and a home
  with oversized textures still renders.
- *B, let it run and catch the failure.* Dropped: on Windows the driver's default turns the failure into a crawl, and
  we cannot change a user's driver settings (rule 7); the failure would also come after the whole load.
- *C, LuxCore's own resize policies.* `scene.images.resizepolicy.type` `MINMEM` and `MIPMAPMEM` size each texture by
  what the camera sees, so every new camera would need the scene rebuilt (losing the reuse between renders and between
  points of view, AC-40-1, AC-38-2); `FIXED` shrinks every texture of every home, changing homes that fit. Dropped.
- *D, LuxCore's out-of-core mode* (`opencl.outofcore.enable`): what the driver's spill does in effect, slow, untested
  with OptiX, and still no message. Dropped.

**Where the check lives** (Suhayb chose 2):

- *1, the renderer only:* the user learns only after Render. Dropped.
- **2, both (chosen):** the window refuses what can never fit as the size is typed, from figures it already has (the
  GPU's total memory from hello, the per-pixel figures from `config/tunables.json`); the renderer knows the home and
  the free memory and makes the last check.
- *3, a protocol request for an estimate:* a round trip per keystroke and more protocol, for what the window can work
  out itself. Dropped.

**Stop at large sizes:**

- **A `stopping` status, then a deadline that grows with the image (chosen).** The halt is prompt and visible; the
  writing of a 12.6-megapixel stopped image gets the time it needs.
- *A longer TH-05:* TH-05 is the workbook's, and a Stop must look prompt. Dropped.
- *Skip the stopped image:* the user stopped because the preview was good enough; losing it is the bug. Dropped.

## 5. Design

### 5.1 What the user sees

The figures in these sketches are illustrative; the real ones come from the spike (§5.2).

The size row of GPU Photo and of the points-of-view window, when the size cannot fit even on an empty GPU (line under
the row, Render off until the size changes):

```
Size:  [ 8192 ] × [ 6144 ]   Proportions: [ 4:3 ▾]
Too large for this GPU: this size needs about 9.8 GB of GPU memory and the GPU has 8.0 GB.
6912 × 5184 or smaller fits.
```

A Render the renderer refuses (status line; Render on again; nothing rendered):

```
Not enough free GPU memory for this size: it needs about 5.2 GB and 3.9 GB is free
(other programs are using 4.1 GB). Close programs that use the GPU, or try 3072 × 2304 or smaller.
```

A home whose textures were shrunk (the done line, beside the samples and time):

```
Done: 412 samples, 1:58. Some textures were shrunk to fit in GPU memory (12 of 48; the largest from 8192 to 2048 px).
```

Stop: the button greys out and the status reads "Stopping…" at once, as today; the last preview stays; the stopped
image follows in a few seconds and **Save…** works on it. A render that reached its end: "Finishing…" with Stop off
until the image is there. SH3D out of its own memory while preparing a render: "Sweet Home 3D ran out of memory while
preparing this render. Your home is unchanged." with advice (close other homes, a smaller size). Exact wording: §5.11.

### 5.2 The memory model and the spike

The plan's first task is a spike on the RTX 3070 Ti (Windows, OptiX, the installed renderer), one GPU job at a time,
`nvidia-smi` checked first. It measures the GPU memory a job adds above the memory in use just before it (so the
renderer's own CUDA context, already in use, is not counted twice):

```
need = base + film × pixels + geometry × triangles + Σ textures (width × height × channels × bytes per channel)
```

- `film`, bytes per pixel, for each kind of output a job can read (the plainest job; glass's `MATERIAL_ID`; the unlit
  pair; the window layer; the sky layers; the three outputs of glowing glass before a sky picture, which alone added
  720 MiB at 4096 × 3072 in P2-7's spike D7, `docs/decisions.md` 29 Nov), at four sizes from 1024 × 768 to the largest
  that fits;
- `geometry` per triangle, from the fixture room to Alps Hotel, and what the build adds to the glTF's own triangles
  (reversed copies of double-sided coated materials, ground tiles, lamp glows and bulbs) as factors or allowances;
- textures as LuxCore stores them (the hog's log: "ImageMaps buffer size: 9440256Kbytes" for 48 × 8192² is 3 bytes a
  texel, so 8-bit RGB is kept at 1 byte a channel), checked against LuxCore's own logged buffer sizes;
- a `reserve`, chosen so the model never under-predicts any job of the grid, with the largest over-prediction
  reported. Other GPUs' fixed costs differ (LuxCore picks its number of tasks per GPU, OptiX's own structures), so the
  spike also measures the base at LuxCore's automatic task count and at twice it, and the reserve is `reserveMB` plus
  `reserveShare` of the GPU's total memory, the share covering a card with twice the reference's tasks.

**The spike is a stop point.** When the fitted model, reserve included, under-predicts any job of the grid, or
over-predicts one by more than the larger of 512 MB and 10 % of its need, the builder stops and brings the figures to
Suhayb before any later task builds on them. Every GPU job also writes its predicted and measured peak to
`renderer.log`, so a support file from a stranger's card shows how the model does there.

It also measures what §5.6 needs: each step of a preview write and of the stopped and finished writes at 4096 × 3072
and at the largest allowed size; the longest stretch a Stop cannot interrupt before rendering (Alps Hotel: parse, LuxCore
`Parse`, the sky view, the mirror view, a warm `Start`); and whether `RenderSession.Stop()` alone gives the memory back
or only closing the session does.

The figures go into `config/tunables.json` (a `memory` block: `baseMB`, `filmBytesPerPixel` per output set,
`bytesPerTriangle`, `reserveMB`, `textureFloorPx` 512, `assumedInUseMB`; the client's deadlines in `client`), each with a
record in `config/settings-ledger.json` whose source is the spike (`docs/audit/p3-3-vram-model.json`, the grid and the
fit) or, for `textureFloorPx`, SH3D's own `IMAGE_PREFERRED_MAX_SIZE` 512 (`swing/ImportedTextureWizardStepsPanel.java:97`,
the size SH3D offers to reduce an imported texture to). `assumedInUseMB` (used only when `nvidia-smi` cannot answer) is
the highest idle reading on the reference PC. The model and its fit are a `docs/decisions.md` row.

### 5.3 The check in the windows

`PhotoSizeRow` (shared by GPU Photo and the points-of-view window) checks each size as it is typed, once hello has
arrived and when the job will run on a GPU (hello lists a CUDA GPU):

```
need = baseMB + filmBytesPerPixel[plainest] × width × height      (no textures, no geometry)
refuse when need + reserveMB > hello.devices[0].vramMB
```

It counts only what every job needs, against the whole GPU, so it refuses only sizes that cannot fit on an empty GPU.
The size it names keeps the proportions: the largest width and height in that ratio within the GPU's memory, rounded
down. The size checked is the lens's: the square of a Fisheye, the 2:1 of a Spherical; in the points-of-view window,
each ticked view's lens shape at the batch's size, and the line names the first that does not fit. The figures come
from the plugin's packed `config/tunables.json` (`ExportConfig`), so the plugin and the renderer use one set.

### 5.4 The renderer's check and the texture plan

For a GPU job, after the package is read and fingerprinted and before the first status:

0. **The pre-scan.** Nothing is built yet, and the build learns which outputs a job reads (`SceneStats`: unlit, glass,
   window glass, sky picture, sky behind glowing glass, mirror) only as it goes. So the check reads the package
   instead: its materials (unlit, transmission, `extras.sh3d.windowGlass`), the environment's sky picture and sun, the
   lamps that are on, and the glTF's triangle counts. From them it counts every output the job *can* read: the
   glowing-glass outputs whenever a day sky picture and a lamp that is on are both there, though the build may find
   no glass before the sky. The count is a function of the package alone, and the kept scene keeps it, so a home's
   first render and its reuse are checked alike; `SceneStats` never feeds the check. Counting what a job can read
   errs on the safe side by film memory only: 46 MiB at 1024 × 768 for the glowing-glass outputs (spike D7), so a
   home that fits keeps its textures whole at the usual sizes.
1. **Free memory** = the GPU's total − the memory in use (`devices.vram_used_mb()`); `nvidia-smi` missing: total −
   `assumedInUseMB`. "Other programs" in the message is the memory in use less the renderer's own share (recorded at
   start-up; builder).
2. **The texture plan.** Each texture's size and channels are read from its image header in the `.glb` (no decode). The
   budget for textures is free − reserve − base − film × pixels − geometry × triangles. When the full textures fit,
   the plan is "nothing shrunk". Otherwise the texture taking the most memory is halved (ties by index), again and again,
   until the total fits; a texture is not halved when its longer side would fall below `textureFloorPx` (512); the sky
   picture is never in the plan. The plan is a pure function of the textures and the budget, so the same inputs always
   give the same plan.
3. **Refusal.** When the job does not fit with every texture at its floor, it ends with `error` `too-large` (§5.7)
   before any status: nothing built, the kept scene kept. Its fields carry the need, the free memory, other programs'
   use and the largest size of the same proportions that would fit now with textures at their floor, or none when the
   home does not fit at any size.
4. **Shrinking.** `scene_loader._write_textures` writes a planned texture halved as many times as the plan says (area
   average, Pillow `reduce`), losslessly; an unplanned texture is written byte for byte as today, so a home that fits
   is unchanged. `texel_peak` is still measured on the full-size image. Each shrink is a line in `renderer.log`:
   index, name, from, to, bytes saved (AC-22-1).
5. CPU jobs skip steps 1 to 3 and shrink nothing.

### 5.5 Reusing the kept scene

The kept scene (`scene_cache.py`) is reused when its fingerprint is equal **and** its texture plan is the job's plan;
otherwise the home is loaded again. For a home that fits, the plan is always "nothing shrunk", so reuse is as today
(AC-40-1, AC-40-2, AC-38-2). For a home that needs shrinking, a bigger image or a fuller GPU can change the plan, and the
home is then loaded again with the new one. Because each step halves a texture, small changes in free memory rarely
change the plan; the builder may round the free memory down to a coarse step to make it rarer still.

### 5.6 Stop and finish

**In the renderer**, while rendering:

```
stop seen ─► session.Stop() ─► status "stopping" ─► copy the film outputs the stopped image needs
          ─► close the session (GPU memory back) ─► final.exr, final.npz, final.png ─► done (stopped)
```

- The preview write inside the render loop (about 3 s at 4096 × 3072) checks the stop flag between its steps (each
  output read, the tone, the PNG) and abandons the preview when it is set; `preview.png` is replaced only when a
  preview is complete. Any single step that cannot finish inside TH-05 at the largest allowed size is split or moved
  off the loop (builder, from the spike's figures), so `stopping` comes within TH-05 at every size the check allows.
- When the spike shows `Stop()` alone frees the memory, the copy can come after it; otherwise the copy comes first. The
  bar is the same: GPU memory back within `checks.vramReturnAfter_s` (3 s) of `stopping`.
- **Natural end.** When the job reaches its halt, the renderer sends `finishing` before denoising and the final writes.
  A stop that arrives after `finishing` is ignored: the job ends `done`, not stopped, with its denoised image.

**In the client** (`RendererClient`), the deadline after a `stop` depends on the job's last status:

| Last status when Stop is pressed | Deadline for `done` | Then |
| --- | --- | --- |
| none, `loading`, `reusing` | `client.startStopBase_s + client.startStopPerMB_s × package MB + client.startStopPerMP_s × megapixels` | kill, as today's message |
| `preparing-gpu` | TH-05 | kill, as today (the compile cannot be stopped) |
| `rendering` | TH-05 for `stopping` or `done` | kill, as today's message |
| `stopping` | `client.finishBase_s + client.finishPerMP_s × megapixels` | kill, "did not finish in time" |
| `finishing` | none: Stop is off, no stop is sent, and the job is never killed, as a natural end is not today | the process watch only |

The steps before rendering that a Stop cannot interrupt (parsing the `.glb`, LuxCore's `Parse`, the sky view, a warm
`Start()`) grow with the home and the image, so the first deadline grows with the package's size and the megapixels;
the stopped write grows with the megapixels. Both are fitted on the spike's slowest figures on the golden homes and the
hog, then multiplied by a margin of 4 for PCs slower than the reference (the margin and its reason a
`docs/decisions.md` row and the tunables' ledger records). A render that reached `finishing` is finished work: the
denoise and the writes run on the CPU and are slower on a slow PC, and a kill there would throw the image and the
loaded home away, so it has no deadline. Closing a window during `finishing` does not wait for it (the image stays in
the job folder). `bye` and closing SH3D are unchanged (protocol §6). The renderer's process exit is still watched
throughout (TH-06).

**Amended 24 Dec 2026 (Suhayb, at the spike's stop point, `docs/phase3-log.md` "P3-3: the VRAM spike"):** the
fitted model over-asked by 565 to 665 MiB on every job at the reference card's own task count, all of it the reserve
share for cards that run twice the tasks; Suhayb kept the margin. LuxCore parses a home's textures in one step that
cannot be interrupted (about 3.5 s per GiB of decoded textures), which a package's file size does not show, so the
renderer announces the wait: every job's first status (`loading` or `reusing`) carries `stopWithin_s`, its estimate
of the longest stretch a stop must wait for before rendering (base, package MB, megapixels and the texture GiB it will
parse, after the plan), and the client's deadline after `loading` or `reusing` is `client.slowPcMargin` × that figure.
Before the first status the table's first formula stays.

### 5.7 Protocol changes (renderer 0.13.0, all additive)

- `status` `stopping`: sent once, when a stop is acted on after `rendering`; the session has halted; the job then
  writes its stopped images and ends `done` with `stopped` true. Not sent for a stop before rendering.
- `status` `finishing`: sent once, when rendering reached its halt on its own, before denoising and the final writes.
- `error` code `too-large`: the job cannot fit in the GPU's memory free now (§5.4). Ends the job; the process stays;
  the kept scene stays. Extra fields: `needMB`, `freeMB`, `othersMB`, `fits` (`{"width", "height"}` or null), `part`
  (`"image"` when a smaller size would fit, `"home"` when none would). The window builds its own sentence from them.
- `done` gains `texturesReduced`: null, or `{"count", "of", "largestFrom", "largestTo", "savedMB"}`.
- `out-of-memory` stays for a failure while rendering (now rare: the check comes first; with the driver set to fail it
  is what a job that slipped past the check gets), and gains `memory`: `"gpu"` (CUDA's or LuxCore's out of memory) or
  `"host"` (a Python `MemoryError`, `ENOMEM`: the PC's memory, which large stopped and final writes can also exhaust,
  about 430 MB per full-size float layer at 36 megapixels). An error without the field reads as `"gpu"`.
- Test switches, read from the environment and named in `docs/protocol-v1.md` §9 as test-only: one turns the
  renderer's check off (BL-027's test), one adds a fake "in use" figure (the `too-large` test). Their names are the
  builder's.

### 5.8 The points-of-view window

- The up-front check of §5.3 for each ticked view's lens shape; Render… off with the line until the size fits.
- A `too-large` from the renderer is a failed view like any other (P3-2's rule, AC-38-3): skipped, and named at the
  end with why and the size that fits. Views of other lens shapes at the same size have other pixel counts, so a later
  one may fit; and the refusal comes before anything is loaded, so a run of refused views costs seconds.
- Stop during a view's `finishing`: no stop is sent (the renderer would ignore it); the batch ends when that view's
  `done` arrives, and, as P3-2's rule says, Stop saves nothing more, so that view is not saved.
- Textures shrunk on any view: one line in the end summary.

### 5.9 SH3D's own memory (BL-029, BL-030)

- `GpuPhotoController` catches `OutOfMemoryError` around `HomeSnapshot.take` (lines 264 to 274), as
  `PointsOfViewController.java:259` already does; the builder sweeps the other places that copy, export, decode or save
  in SH3D's Java for the same gap. The message says SH3D ran out of memory and the home is unchanged; the stack trace
  goes to `plugin.log`.
- Images held at display size: previews and the final image are decoded subsampled to the panel's size (ImageIO's
  source subsampling), and the scaled image is kept, not rescaled from the full image on each repaint
  (`PreviewPanel`). **Save…** reads the full-size image from `final.png` only when saving: a PNG is the file's bytes
  copied (with the GPano tags added for a panorama), a JPEG is decoded and encoded then, with an out-of-memory caught.
  The saved PNG is then exactly the renderer's image (today's is re-encoded).
- `GpuPhotoAction` no longer keeps a closed dialog.

### 5.10 Out-of-memory classification (BL-051) and the Windows path (BL-027)

- A Python `MemoryError` and an `OSError` whose errno is `ENOMEM` become `out-of-memory` with `memory` `"host"`, not
  `bad-scene` or `internal`; a LuxCore log line counts as out of memory only when it matches LuxCore's or CUDA's own out-of-memory
  wording, not any line containing the words (a file path, for one).
- `OutOfMemoryWinTest` gains a run with the renderer's check off: with "Prefer No Sysmem Fallback" set for the test's
  `python.exe`, the hog package must end `error` `out-of-memory`, SH3D up, the next render `done`. When it renders out
  of core instead, the test fails saying the driver setting is not on. Its usual run (check on) expects the new
  outcome `fitted`: rendered on the GPU, textures shrunk and logged.

### 5.11 Texts

New or changed keys in `package.properties`, in plain words (sketches in §5.1): the size row's line; `too-large` for
`part` image and for `part` home; the textures-shrunk note; "Finishing…"; "The renderer did not finish in time, so it
was closed. The next render starts it again."; SH3D out of memory; `GPU_PHOTO.outOfMemory` without the Draft
advice ("The GPU ran out of memory. Close programs that use the GPU, or try a smaller size."); and its host twin
("This PC ran out of memory for this render. Close other programs, or try a smaller size."). Sizes in GB with one
decimal. P3-1's key check (every key used exists, every key there is used) covers them.

### 5.12 Versions and documents

Renderer 0.13.0 (protocol additions; images unchanged for homes that fit). Plugin 0.7.0, `MIN_RENDERER` "0.13.0": the
client's new deadlines rely on `stopping`, which an older renderer never sends, so a 4096 × 3072 Stop would still be
killed. The gate check's preflight minimums move to 0.13.0 and 0.7.0.

## 6. Checks

**Criteria.** AC-07-1, AC-09-1, AC-09-2 and AC-22-1 stand. To `docs/requirements/review.md` (a new section):

| Proposed | What |
| --- | --- |
| AC-07-1, reading | "Rendering halts within TH-05" is read as the renderer's `stopping` within TH-05 of `stop`; "GPU memory is released" as the memory back within `checks.vramReturnAfter_s` of `stopping`; the stopped image follows within the finish deadline. Recorded in `docs/decisions.md` |
| AC-09-3 (new) | Given an image size that cannot fit in the GPU's memory, when the user sets it, then the window says so before any render, names a size of the same proportions that fits, and keeps Render off |
| AC-22-2 (new) | Given a home whose textures fit in the GPU's memory, when it is rendered at a size that fits, then no texture is shrunk and the image is as before |
| AC-09-2, outcome | On Windows the "clear out-of-memory message" is either the check's refusal (before rendering) or `out-of-memory` with the driver set to fail; the driver's spill is no longer an accepted outcome for a home that can be fitted |

**Renderer unit tests** (WSL): the model's arithmetic and the named size; the pre-scan (each kind of output found from
the package alone, the same count on a first build and on reuse); the plan (biggest first, ties, the floor, the
sky left out, the same plan for the same inputs); the reuse rule (equal plan reused, a changed plan rebuilt); a
shrunk texture's size and an unshrunk one byte for byte; `too-large` before any status with its fields; the status
order (`stopping` after `rendering`, `finishing` before `done`, a stop after `finishing` ignored); a preview abandoned
on stop; BL-051's three cases, with `memory` set.

**Plugin unit tests** (WSL, scripted renderer): the size row's refusal and named size for each lens shape and both
windows; the stop deadlines per status (a scripted renderer that is slow in each phase, never killed inside its
deadline, killed after it, and never killed during `finishing`); "Finishing…" with Stop off; `too-large` shown with
its sentence; the GPU and host out-of-memory sentences; a `too-large` view skipped and named in a batch, and a batch
Stop during `finishing`; an `OutOfMemoryError` from the snapshot shown and never escaping;
previews decoded at display size; **Save…** of a PNG byte for byte from `final.png`, of a panorama with its tags.

**Windows tests** (writing only under `sunroom.out`, `sunroom.jobs` and `sunroom.settings`; one GPU job at a time):

- Stop at 4096 × 3072 (Example7, Standard) and at the largest size the renderer accepts at the time (the test renders
  at an impossible size, takes the `fits` of its `too-large`, and renders at that): `stopping` within TH-05, no kill,
  the stopped image saved, GPU memory back within 3 s of `stopping`, and the next render on the same renderer reuses
  the home (AC-07-1).
- Stop during a large home's load and warm start (Alps Hotel, stops sent at several moments after the first status):
  never killed, the next render reuses the home (BL-025).
- `finishing` seen before `done` at 4096 × 3072; GPU Photo's Stop off meanwhile (BL-028).
- `too-large` from the real renderer through GPU Photo, by the fake "in use" switch: the sentence shown, SH3D up, the
  next render `done`.
- `m3_check.py`: the hog package `fitted` (textures shrunk and logged, `done` on the GPU, the renderer's peak working
  set reported and below the textures' full-size total, the AC-09-2 test's old 22.6 GB); the crash test as before
  (AC-09-1, TH-06); BL-027's run with the check off (needs Suhayb's driver step).
- `m3_check.py --golden`: no golden home has a texture shrunk; the renders as before (AC-22-2).

**Suhayb's hands-on checklist** (clickable steps automated where they can be; verdicts asked as multiple choice): set
"Prefer No Sysmem Fallback" for the renderer's `python.exe` before BL-027's run and reset it after (click by click, in
NVIDIA Control Panel); in GPU Photo type a size too large and read the line; render at 4096 × 3072 and press Stop, then
Save… the stopped image; render the hog package and read the textures line.

## 7. Records

**On approval:** BL-051 slotted into P3-3 (status `planned`); a roadmap change-log line; a `docs/decisions.md` row for
this design (the approach, the check's split, the texture policy, the stop deadlines); the criteria of §6 into
`docs/requirements/review.md`.

**During the plan:** `docs/protocol-v1.md` (§3.2's two statuses, §3.4's field, §4's code, §6's stop and deadlines, §8,
§9's test switches); `docs/scene-contract.md` (the renderer may shrink a package's textures in its own copy when the
GPU needs it; the package is never changed); `docs/decisions.md` (the model and its fit, the texture floor's source, the
AC-07-1 reading, the deadlines' figures); `docs/audit/p3-3-vram-model.json`; `docs/phase3-log.md`; the ledger; CLAUDE.md's
rows (renderer 0.13.0, plugin 0.7.0, the M3 check's `fitted`, GPU Photo's new lines).

**At the plan's checkpoint:** the Workflow's usual records. BL-026 stays open with a note: its GPU side is done (a home
whose textures exceed VRAM is fitted, and its host memory falls with it); a home that fits the GPU but not the PC's RAM
is still its subject.

## 8. Constraints

- CLAUDE.md's hard rules: never edit `vendor/`; SH3D model objects read on the event thread, heavy work off it; Java 8
  (`--release 8`); no new library in the plugin; the renderer's new code uses what it has (Pillow, numpy, pyluxcore).
- No change to a user's drivers or system settings (rule 7): the driver setting is Suhayb's step on his own PC, for one
  test.
- Thresholds stay in the workbook; the model's figures and the client's deadlines are tunables with ledger records and
  sources (no scene-fitted value).
- Tests never write to the user's Sunroom folder, jobs or settings.
- One GPU job at a time on the machine; `nvidia-smi` checked for other GPU users before a GPU run. The spike measures
  memory, so nothing else runs on the GPU meanwhile, and the idle reading is recorded with each figure.
- Size: one plan (M).

## 9. Left to the builder

- The tunables' exact names and the spike's grid, within §5.2; rounding of the named size.
- How the pre-scan recognises each kind of output from the package (§5.4 step 0), as long as it errs only toward
  counting an output the build then leaves out.
- How "other programs' use" subtracts the renderer's own share.
- How each preview step is made abandonable or moved off the loop, within §5.6's bar.
- Whether the film is copied before or after `Stop()`, from the spike's figure.
- Rounding free memory for the plan (§5.5).
- The test switches' names and how a test sets them.
- The exact wording and layout of the new lines, within §5.1 and §5.11.
- Which other places in the plugin's Java need the `OutOfMemoryError` catch (§5.9).
- The order of tasks inside the plan, the spike first.
