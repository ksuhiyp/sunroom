# Phase 3 Plan 5 (P3-5): Renderer install in GPU Photo — design

Date: 27 Dec 2026. Status: **approved by Suhayb on 27 Dec 2026**. Roadmap plan P3-5 (`docs/roadmap.html`), size M, target 2026-W53.
Parent design: `docs/superpowers/specs/2026-12-17-phase3-ship-locally-design.md` (§4 items 2, 4 to 7; R2, R5). It takes
over the hand-offs of P3-4's design §5.9 (`docs/superpowers/specs/2026-12-25-phase3-plan4-renderer-zips-design.md`).
Backlog: BL-032, BL-232, BL-233, BL-234, BL-242.

## 1. Intent

Phase 3 is for strangers in the Sweet Home 3D community. They install the `.sh3p`, open Tools → GPU Photo…, accept the
renderer install and get an image, with no admin rights, no terminal and no copy of this repo (Phase 3 design §3,
goal 1). P3-4 made the renderer zips. P3-5 is the plugin's half: GPU Photo offers the pinned renderer, downloads,
verifies and unpacks it, swaps it in, and warms the GPU. A newer plugin offers its renderer the same way. A PC that
cannot run it is told why before any download (goal 2, AC-04-2).

Today a missing or old renderer gives "Update the renderer, then restart Sweet Home 3D." and the only installer is
`render-core/tools/install_windows.sh`, a developer tool run from WSL.

## 2. Decided

| Topic | Decision |
| --- | --- |
| Delivery | Approach A: the plugin installs the renderer (Phase 3 design §4; Suhayb, 16 Dec 2026) |
| Where the install happens | **Its own small window**, opened by "Install renderer…" from GPU Photo and from GPU photos at points of view (Suhayb, 27 Dec 2026, option a; option b, the install inside GPU Photo's dialog, was set aside) |
| The flow | As played back on 27 Dec 2026 and accepted ("ok"): the plugin checks the GPU itself; a size line and Install renderer… in place of Render; the install window checks space, downloads with resume, verifies, unpacks into `renderer.new`, smoke-tests, swaps, pre-warms with Stop; both windows find the new renderer at once; a failure leaves the old renderer as it was; another SH3D using the renderer refuses the swap; renderer 0.15.0 for BL-232 and BL-234; Render on CPU removed; a committed pin; tests against a local server; a spike first |
| Driver below the floor | **Render stays off** (Phase 3 R5 and goal 2: "too old a driver: the dialog says which before any download, Render is disabled"). P3-4 left block-or-warn to P3-5; R5 settles it |
| No CPU render | GPU Photo renders on the GPU only (Suhayb, 18 Dec 2026); the renderer keeps its CPU device for the tools and tests |
| Network | Only the download, started by the user's click. No update check, no "latest" endpoint, no telemetry (Phase 3 anti-goal) |
| Download source until P3-6 | The GitHub repo is private until the release plan, so the flow is tested against a local server (Suhayb, 17 Dec 2026) |

## 3. Goals, non-goals, anti-goals

**Goals**

1. With an NVIDIA GPU, a new enough driver and no renderer, GPU Photo and the points-of-view window show the download
   and disk sizes and Install renderer…. The install window installs the pinned renderer into the user's own Sunroom
   folder and warms the GPU. The windows then render without an SH3D restart (BL-032, BL-233, BL-242).
2. A renderer older than the plugin's pin gets the same offer, naming both versions (R2, AC-23-2).
3. With no NVIDIA GPU, or a driver below the pin's `minDriver`, both windows say which, before any download. Render
   stays off and Use SH3D photo… is offered (R5, AC-04-2). An installed renderer that reports no usable GPU, or a
   driver its GPU code cannot use, gets the same message (BL-232).
4. A start after a driver update says "Preparing the GPU…" with its elapsed time, as a first start does (BL-234,
   AC-04-3).
5. The Linux renderer installs and renders from the plugin, run under SH3D's own Linux Java in WSL (BL-242).

**Non-goals**

- The real download from GitHub: the repo is private until P3-6. The clean-profile install checklist (R1) belongs to
  P3-6 and the gate.
- An uninstall command (P3-6's README says which folder to delete), proxy settings in the plugin, an update check,
  macOS, AMD or Intel GPUs, installing drivers.
- Making `install_windows.sh` call the plugin. It stays the developer's tool.

**Anti-goals**

- A half-installed renderer: a failure or a Stop at any step leaves `renderer` exactly as it was.
- A test that writes into the user's own renderer folder or kernel cache. Each test run lists both before and after.
- Deleting anything outside Sunroom's own folders, or any name there but `renderer.new`, `renderer.old`, the
  `downloads` files this flow wrote, and the old `renderer` once it is replaced.
- A wait with no word: every step shows what it does, and the long ones show their elapsed time and Stop.
- Anything personal in a request. The User-Agent is `Sunroom/<plugin version>`.

## 4. Approaches

**Where the install happens** (Suhayb picked a):

- **a. Its own window**, shared by both entry points. There is one install path, tested on its own, and the two
  dialogs gain only a button and a state.
- **b. Inside GPU Photo's dialog**: the preview area becomes the install panel. There is no extra window, but only GPU
  Photo could install (the batch window would point there), and the dialog, 1140 lines already, gains a second state
  machine.

**How the plugin knows the GPU before any download** (Claude's call):

- `nvidia-smi`, which every NVIDIA driver ships, with the driver's `/proc/driver/nvidia/version` as Linux's fallback.
  Chosen: it gives the GPU's name and driver version on both platforms. The support file already runs it.
- Windows' WMI `Win32_VideoController`: Windows-only, and its driver version is in Windows' own numbering.
- Download first and ask the renderer: this is what goal 2 forbids.

**Where the pin lives** (Claude's call):

- A committed `plugin/renderer-pin.json`, copied from the zip build's manifest by a small tool. Chosen: the Gradle build
  then needs no 400 MB of zips, and a test compares the pin with the manifest whenever `render-core/dist/<version>/` is
  there.
- Read `render-core/dist/<version>/…-manifest.json` at build time: every plugin build would need the zips built first.

## 5. Design

### 5.1 The pin and the versions

`plugin/renderer-pin.json`: `renderer`, `minDriver` (`windows`, `linux`), `release` (the release page's URL) and, per
platform, `file`, `url`, `size`, `sha256`, `unpackedSize`, `files` and `executables`, all from the manifest.
`render-core/tools/pin_renderer.py --manifest FILE --release-tag TAG` writes it. The build packs it into the `.sh3p`
beside `config.properties`. A plugin test compares it with the manifest when the zips are present.

- **Release naming.** One GitHub Release per plugin version, tag `v<plugin version>`, holding the `.sh3p` and the
  renderer zips together (Phase 3 design §4 item 6). The URL is
  `https://github.com/ksuhiyp/sunroom/releases/download/v0.8.0/sunroom-renderer-0.15.0-windows-x64.zip`. A later plugin
  that keeps the same renderer uploads the same zips (byte-identical, same hashes) to its own release.
- **Versions.**
  - Renderer **0.15.0**, for BL-232 and BL-234.
  - Plugin **0.8.0**.
  - `MIN_RENDERER` **"0.15.0"**, equal to the pin's `renderer`, which a test checks.
  - A renderer older than the pin is offered the install. One newer than the pin (a developer's) is used as it is and
    never downgraded.
- **Test download address.** The system property `sunroom.rendererDownload`, or the variable
  `SUNROOM_RENDERER_DOWNLOAD`, replaces the folder part of each `url`. Plain `http` is accepted only for a loopback host
  (`127.0.0.1`, `localhost`); every other address must be `https`. The pinned SHA-256 guards the bytes whatever the
  address.

### 5.2 The GPU check

A Swing-free `GpuCheck` (sidecar) runs off the event thread when a window opens and no usable renderer is installed.

- **Running it.** It runs `nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv,noheader,nounits`
  with `SupportFile`'s 10 s timeout:
  - on Windows `%SystemRoot%\System32\nvidia-smi.exe`, then `PATH`;
  - on Linux `PATH`, then `/proc/driver/nvidia/version` for the driver version alone.
- **Results:**
  - `ok`: GPU name, driver, memory.
  - `noGpu`: no NVIDIA driver, or none that sees a GPU, with nvidia-smi's first line.
  - `driverTooOld`: the driver found and the pin's floor.
  - `unknown`: the check could not run to an answer, for example a timeout. The install is offered, with a line saying
    the GPU could not be checked; the renderer's hello then decides.
- **Comparing versions.** Dotted numeric, so 570.124.06 ≥ 570.26 and 566.36 < 570.65. The first GPU is the renderer's.
- **With a renderer installed,** the hello decides as today, with one addition: its device's `driver` is compared with
  the pin's floor in the same way.

### 5.3 What GPU Photo and the points-of-view window show

| State | Device line or message | Main button |
| --- | --- | --- |
| Checking | "Checking the GPU…" | Render off |
| No usable GPU | Why: no NVIDIA GPU, or "The NVIDIA driver 566.36 is too old: GPU Photo needs 570.65 or later. Update the driver from nvidia.com." | Render off; Use SH3D photo… offered (GPU Photo) |
| No renderer | "GPU Photo needs its renderer: about 167 MB to download, 360 MB on disk." (the pin's figures for this platform, BL-233) | **Install renderer…** |
| Older renderer | "GPU Photo 0.8.0 needs renderer 0.15.0; 0.14.0 is installed." plus the size line | **Install renderer…** |
| Renderer won't start | The pinned version is installed (or its folder is there) but it ends or fails before `hello` (`cannotStart`, `exitedBeforeHello`, `noHello`, `notProtocol`, a missing `python`): "The renderer in <folder> could not start: <why>. Reinstall it; if it fails again, save a Support file… and send it." (Claude's call, builder check) | **Reinstall renderer…** (the same window; the same version may be installed again) |
| Installing | "Installing the renderer…" | Render off |
| Ready | As today | Render |

- **Render on CPU** goes. Today it is only Render's label when the hello has no GPU; the request stays `auto`, and the
  renderer falls back to the CPU itself (`engine.py`, about lines 825 to 836). Both controllers now send `device`
  `gpu`. A hello with no GPU, or a `no-device` error, shows the no-usable-GPU state. `GPU_PHOTO.noGpu`,
  `POINTS_OF_VIEW.noGpu` and the `unavailable` texts lose "restart Sweet Home 3D" and the CPU sentence.
- **A renderer named by `-Dsunroom.renderer` or `SUNROOM_RENDERER`** (a developer's) is never replaced. When it is too
  old, the message says so and offers no install.
- All texts go in `package.properties`. The exact wording is the builder's, kept plain and short, and recorded in
  `docs/decisions.md` (Phase 3 design §8).

### 5.4 The install window

There is one `RendererInstaller` (Swing-free, its steps and events testable with fakes) and one window per SH3D
session. A second Install renderer… brings the open window to the front. A lock file, `<Sunroom>/install.lock`
(`FileChannel.tryLock`), refuses a second SH3D process with "Another Sweet Home 3D is installing the renderer."

```
Install the GPU renderer
Renderer 0.15.0: about 167 MB to download, 360 MB on disk
[██████░░░░] Downloading 98 of 167 MB                  [Stop]
then: Checking the download… / Unpacking… / Testing the renderer… /
      Preparing the GPU… 1:12 (step 3 of 8)            [Stop]
then: The renderer is installed.                       [Close]
```

**Steps.** Each failure leaves `renderer` as it was and offers Try again.

1. **Space.** The drive of the Sunroom folder (`Files.getFileStore(...).getUsableSpace()`) must have the download
   still to fetch, plus `unpackedSize`, plus 100 MB. Otherwise the window says how much is needed and where.
2. **Download.**
   - It writes `<Sunroom>/downloads/<file>.part` with `HttpURLConnection` and its own redirect handling: at most 5
     redirects, `https` only (loopback `http` under the test address).
   - It sends `Range: bytes=N-` when a part is there. A 206 appends; a 200 starts again from 0.
   - Timeouts: connect 30 s, read 60 s. Progress counts the bytes. Stop closes the connection and keeps the part.
   - Once `size` bytes are in, it checks the SHA-256 and renames the file to `<file>`. A wrong hash deletes the file
     and says so.
   - A download that cannot be made (no network, a proxy, a TLS failure, 404) offers the manual route instead:
     "Download `<file>` from `<release page>` in your browser, then choose Install from a file…". **Install from a
     file…** is a button of the window from the start. It takes a zip the user picks, accepts it only when its size and
     SHA-256 equal the pin's for this platform (otherwise: "This is not the renderer GPU Photo 0.8.0 needs: `<file>`"),
     and goes on with steps 3 to 7. So a user behind a proxy, or on an old Java that refuses GitHub's certificates, gets
     the same checks, the same unpack and the same swap, with no hand unpacking and no files mixed over an old
     `renderer/` (Claude's call, builder check). A renderer unpacked by hand is still found as a downloaded one is
     (Phase 3 design §4 item 7), but the window does not suggest it.
3. **Unpack** into `<Sunroom>/renderer.new`, after deleting any leftover there.
   - Every entry must start with `renderer/` and stay inside the target once resolved, with no `..`, no absolute path
     and no backslash. `renderer/` is stripped.
   - The count and the total size must equal the pin's `files` and `unpackedSize`.
   - On POSIX, `executables` get mode 0755 (Java's unzip leaves them 0644, P3-4 §5.9).
4. **Smoke test.** `RendererCommand.locate` on `renderer.new` starts it. Its `hello` must carry protocol 1 and the
   pinned version within 60 s, then `bye`.
5. **Swap.**
   - GPU Photo's own renderer process is ended (`bye`). The client stays usable and starts the new one on next use.
     No job can be running: Install is only offered when no usable renderer exists.
   - **The in-use guard, on both platforms** (Claude's call, builder check). Each `RendererClient` holds a shared lock
     on `<Sunroom>/renderer.lock` (`FileChannel.lock(0, Long.MAX_VALUE, true)`) while its renderer process runs and
     releases it when the process ends. The installer ends its own renderer first, which releases this JVM's lock
     (one JVM cannot hold two overlapping locks on a file), then takes the lock exclusively with `tryLock`. If that
     fails, another SH3D's renderer is running: the window says so and asks to close it. Linux needs this because a
     rename there succeeds under a running process, whose later imports would then load the new renderer's files.
   - `renderer` → `renderer.old`, then `renderer.new` → `renderer`, then `renderer.old` is deleted. A failed second
     rename moves `renderer.old` back.
   - On Windows a rename is also refused while any process holds files in the folder, such as a developer's CLI run,
     which takes no lock. The installer retries for up to 5 s (an antivirus scan), then says the renderer is in use and
     to close what uses it. It keeps the verified zip for the next try.
   - On every open, before anything else, a lone `renderer.old` with no `renderer` is moved back, as
     `install_windows.sh` does (P3-4, 0da919f).
   - A delete that fails is left for the next install.
6. **Pre-warm.** It runs the installed renderer with `prewarm` (P3-4 §5.5) and reads its lines:
   - "Checking the GPU…", then "Preparing the GPU… m:ss", the elapsed time counted by the window, with "(step n of m)"
     when a step line comes.
   - Stop ends the process: `destroy`, then `destroyForcibly` after 5 s; P3-4's S4 found a kill mid-compile safe. The
     renderer stays installed, and the first render compiles under "Preparing the GPU…".
   - `prewarmed` with `gpu` false, or `error` `driver-too-old`, shows the no-usable-GPU message.
   - `prewarm-failed` says so. The renderer stays installed.
7. **Done.** The zip and stale `.part` files are deleted. Both windows re-check at once.

### 5.5 Finding the renderer again (BL-032)

`RendererClient`'s command stops being final. When no renderer process runs and the last command was not installed or
too old, `locate` runs again, on each window's open and when the installer finishes. `RendererCommand.locate` gains
`prewarmArgv()` for the install window.

### 5.6 Linux (BL-242)

- **Launching.** `RendererCommand.locate` finds `python/bin/python3` and starts it with
  `-I -X utf8 -m sunroom_render`. The venv layout `bin/python` stays, for developers.
- **The environment.** The renderer inherits SH3D's environment, as on Windows. The spike reads what SH3D's Linux
  launcher sets (`LD_LIBRARY_PATH`, `PYTHON*`). `-I` already ignores `PYTHON*`. If `LD_LIBRARY_PATH` names SH3D's own
  folders, the command removes those entries for the renderer.
- **Executables** are set after the unpack (§5.4 step 3).
- **`MAX_ENTRY_CHARS`** (`build_zips.py`, 187) already counts the `Sunroom\renderer\` place. `renderer.new` adds 4
  characters, inside the 63-character margin measured in P3-4. A comment in `build_zips.py` says so.

### 5.7 Renderer 0.15.0

- **Driver too old (BL-232).**
  - A new error code `driver-too-old` (protocol §4, additive) carries `message` and `driver` (or null).
  - The renderer sends it when a GPU job's start or `prewarm` fails with CUDA's `CUDA_ERROR_UNSUPPORTED_PTX_VERSION`
    or OptiX's `OPTIX_ERROR_UNSUPPORTED_ABI_VERSION`, matched in the exception text. Today both end as `internal`
    (`engine.py` `RenderJob.run`).
  - GPU Photo shows the no-usable-GPU message, which tells the user to update the driver. It names no floor here,
    because a wrong floor is why this net exists.
  - A test switch, `SUNROOM_TEST_DRIVER_TOO_OLD` (protocol §9, test only), makes the job start fail that way.
- **A driver update (BL-234).** A GPU job or `prewarm` that got its first sample, or `prewarmed` with `gpu` true,
  writes the driver version to `driver.json`. The file sits in the folder `SUNROOM_KERNEL_CACHE` names, else
  `<Sunroom>/cache/` on both platforms. A job start whose driver differs from the record, or that has no record, says
  `preparing-gpu` even when `HasCachedKernels()` is true.
- **The pre-warm and the record** (Claude's call, builder check). LuxCore's cache survives a renderer update, so
  `HasCachedKernels()` can be true while NVIDIA's caches are empty: after a driver update, say. Spike S2 measured that
  case at 114 s more to the first sample. So when the record is missing or names another driver, `prewarm` runs
  LuxCore's fill even when `HasCachedKernels()` is true, and writes the record only after the fill. An update from
  0.14.0, which has no record, costs about 11 s more with NVIDIA's caches warm and about 2 min with them cold, shown in
  the install window. The spike (§5.9 item 5) checks that this fill warms NVIDIA's side. If it does not, `prewarm`
  writes no record after a fill that compiled nothing, and the first job says `preparing-gpu` instead.
- **Building and pinning.** The zips are rebuilt with `build_zips.py`, and the pin is written from their manifest.

### 5.8 Tests

**WSL unit tests**, headless, JUnit and pytest:

- **The pin:** it matches the manifest, and `MIN_RENDERER` equals its renderer.
- **`GpuCheck`:** parses the outputs of one GPU, two GPUs, "No devices were found", "NVIDIA-SMI has failed", the
  `/proc` formats and a timeout, and compares versions.
- **The download,** against an in-process `com.sun.net.httpserver` server:
  - a whole download, a resume (206), and a server that ignores Range (200);
  - a cut mid-way, then a resume; a wrong size; a wrong hash, which deletes the part;
  - a redirect to `http` (refused) and too many redirects;
  - a 404 and a 500, each giving the manual route;
  - Stop, which keeps the part.
- **The unpack:** an entry outside `renderer/`, a `..`, an absolute path, a count or size mismatch, the executable
  bits, and a leftover `renderer.new`.
- **The swap:** the normal order, a lone `renderer.old` restored, a refused rename rolled back, a busy folder, and
  `renderer.lock` held by another process (a child JVM), which refuses the swap.
- **Install from a file…:** the pinned zip is accepted; a wrong size or hash is refused with its sentence.
- **The installer's step machine,** with fakes: a failure and a Stop at each step leave `renderer` unchanged.
- **Both controllers,** with `ScriptedRenderer` and a fake `GpuCheck`:
  - each state of §5.3, the renderer that won't start (Reinstall renderer…) included; Render on CPU gone; `device`
    `gpu`;
  - **R2:** a fake renderer 0.14.0 gets the install offer;
  - **R5:** forced no GPU, and a driver below the floor: the message, no install, Use SH3D photo… on.
- **The client finds the renderer again** after an install (BL-032).
- **Renderer pytest:** the error-text mapping, the test switch, the driver record (written, missing, different), the
  forced fill when the record is missing or different, and the version.

**Windows tests** (Suhayb's PC; run `nvidia-smi` first):

- **`RendererInstallWinTest`**, tagged `slow`. A local HTTP server inside the test JVM serves
  `render-core/dist/0.15.0/`. The installer installs into a test Sunroom folder (a test-only system property moves the
  installer's root, as `sunroom.jobs` moves the jobs). It checks:
  - a download cut and resumed;
  - the unpack, the smoke test and the swap;
  - a cold pre-warm into a test kernel cache (about 2 min);
  - one Draft render through `GpuPhotoController`;
  - a swap refused while a renderer from the test folder runs.
  
  It lists the user's `%LOCALAPPDATA%\Sunroom\renderer` and kernel cache before and after, and fails on any change.
- **The dialogs' new states** in the real windows: an extension of `GpuPhotoDialogWinTest` and the points-of-view
  window's test, with no GPU, no renderer and an older one.

**Linux in WSL:**

- `plugin/tools/linux_test.sh` runs the installer and `RendererClient` under SH3D 7.6.1's Linux bundle's own Java, with
  the environment its launcher sets. The bundle is unpacked into `~/.local/opt/`, user-local, no admin, its checksum
  checked.
- The test installs from the local server into a test HOME, then checks the executables, `hello`, `prewarm` and one
  Draft render.

### 5.9 Spike (first task)

1. **Reaching GitHub** from SH3D's own Java: the Linux bundle's (expected 8u202) and Windows' (Zulu 11.0.18, read from
   `runtime\release`). It fetches a small public GitHub Release asset, through the redirect to GitHub's file host, with
   a Range request (expect 206). A refused TLS chain on the Linux Java is not a stop: that Java then gets the manual
   route (§5.4 step 2), and the spike records it.
2. **The swap on Windows:** whether renaming a renderer folder is refused while its `python.exe` runs, and whether it is
   allowed once the process has ended.
3. **`nvidia-smi`:** where it is and what it prints on Windows and in WSL.
4. **SH3D's Linux launcher:** the environment it gives the JVM (§5.6).
5. **The forced fill.** With LuxCore's cache warm and NVIDIA's caches empty (`OPTIX_CACHE_PATH` and `CUDA_CACHE_PATH`
   pointing at new empty folders, as `m3_check.py --cold` does), does a forced `KernelCacheFill` leave the next render's
   first frame within `checks.prewarmedFirstFrameGapMax_s` of a warm render's? This decides §5.7's fallback.

None is a stop point. Each result goes in `docs/phase3-log.md`, and a surprise becomes a ruling.

### 5.10 Records

- **`docs/protocol-v1.md`:**
  - §4: `driver-too-old`;
  - §9: `SUNROOM_TEST_DRIVER_TOO_OLD`;
  - the `hello` section's stale version 0.8.1;
  - `preparing-gpu`'s driver-record rule.
- **`docs/decisions.md`:** the wording, the pin, the release naming, the test address, the GPU check and `unknown`,
  the developer renderer never replaced, Install from a file…, Reinstall renderer…, `renderer.lock`, and the
  pre-warm's forced fill.
- **CLAUDE.md:**
  - GPU Photo's install flow;
  - the renderer row at 0.15.0;
  - the plugin row at 0.8.0;
  - the new test classes and `linux_test.sh`;
  - `install_windows.sh` as the developer's path.
- **Roadmap and backlog:** BL-032, BL-232, BL-233, BL-234 and BL-242 done, plus new items.
- **`docs/phase3-log.md`:** the P3-5 section and "Suhayb's checklist (P3-5)". The checklist covers an update of the
  installed 0.14.0 through the install window, from a local server started for it, and the manual route.

## 6. Constraints

- **Java and libraries.** Java 8 (`--release 8`). JDK only: `HttpURLConnection`, `java.util.zip`, `MessageDigest`,
  `java.nio.file`. No new library.
- **Swing threads.** Swing on the event thread; downloads, hashing, unpacking and processes off it (CLAUDE.md rule 4).
- **No admin rights.** Nothing is written outside the Sunroom folder (CLAUDE.md rule 7, for users too).
- **One GPU job at a time.** Run `nvidia-smi` before a GPU run, because Suhayb may be gaming. Never end a process the
  plan did not start: the user's SH3D and its renderer included.
- **Ready for the public repo.** No secrets and no personal paths in committed files.

## 7. Left to the builder

- The window's layout and exact wording, within §5.3 and §5.4.
- Class names and packages, keeping `exporter` the only package that touches Java 3D.
- How `RendererClient` ends its process for the swap and finds the renderer again.
- The test-only property that moves the installer's root.
- Which existing Windows tests extend, and the order of tasks after the spike.

## 8. Builder check (27 Dec 2026)

A fresh reviewer read this design as its builder and asked four questions. None was Suhayb's to answer: each is
settled above as Claude's call.

1. **A driver update with LuxCore's cache warm** would let the pre-warm record the new driver without warming NVIDIA's
   caches. Settled: the forced fill, with a spike check and a fallback (§5.7, §5.9 item 5).
2. **On Linux, nothing stopped the swap** under another SH3D's running renderer. Settled: `renderer.lock`, shared per
   running renderer and exclusive for the swap (§5.4 step 5).
3. **A pinned renderer that won't start** had no state. Settled: Reinstall renderer…, with the Support file pointer
   against a repair loop (§5.3).
4. **The manual route** could mix files over an old `renderer/`, and Windows' Extract All adds a folder. Settled:
   Install from a file…, which checks the pinned size and hash (§5.4 step 2).
