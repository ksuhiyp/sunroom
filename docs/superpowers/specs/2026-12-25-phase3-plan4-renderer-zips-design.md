# Phase 3 Plan 4 (P3-4): Renderer zips — design

Date: 25 Dec 2026. Status: **approved by Suhayb on 25 Dec 2026**. Parent: the Phase 3 design
(`docs/superpowers/specs/2026-12-17-phase3-ship-locally-design.md`, §4 items 1 and 3, §6 P3-4, §7, §8). Roadmap: P3-4,
the fourth plan of Phase 3's budget (size M). Backlog: BL-033. Requirements: UC-23; AC-04-3 (TH-03); the renderer half
of AC-23-1 (the plugin half is P3-5's, the clean-machine check P3-6's).

## 1. Intent

Phase 3 ships GPU Photo to strangers. P3-5 will have GPU Photo download its renderer, check it against a pinned
SHA-256, unpack it into the user's own folder and warm the GPU kernels. P3-4 makes the thing it downloads: **one
self-contained renderer zip per platform**, Windows x64 and Linux x86-64, built from the repo, plus a manifest naming
each zip's version, size and SHA-256. Each zip must run on a PC that has nothing installed but the NVIDIA driver.

Today the renderer reaches a PC one way only: `render-core/tools/install_windows.sh`, a developer tool run from WSL
that builds `%LOCALAPPDATA%\Sunroom\renderer` in place (379 MB: python.org's embeddable Python 3.13.17, the wheels of
`render-core/requirements-windows.txt`, the `sunroom_render` package with its config, `sunroom-render.cmd`), swaps it
in after smoke tests and pre-warms the kernels. There is no Linux equivalent, and three things in it are not fit to
ship (BL-033):

1. **The renderer's indirect dependencies are not pinned.** Each install takes the newest `attrs`,
   `jsonschema-specifications`, `referencing` and `rpds-py` that `jsonschema` accepts: the Windows install holds
   rpds-py 2026.12.2, the WSL test venv 2026.9.1. Two builds of one commit can differ.
2. **On Windows, LuxCore keeps its compiled GPU kernels in `%TEMP%`** (`%TEMP%\luxcorerender.org\`, 5.9 MB). A Temp
   clean-up makes the next render cold: about 2 min of compile before the first frame (126.7 s in Phase 1's cold run,
   `docs/phase1-log.md` M1), which `RenderSession.Start()` cannot interrupt. On Linux LuxCore already keeps them in
   `~/.config/luxcorerender.org/` (6.0 MB here), which nothing cleans.
3. **The pre-warm is a repo tool** (`render-core/tools/prewarm_gpu.py`, which imports `render-core/tests/fixturegen.py`),
   so it cannot travel in a zip, and it reports nothing until it ends. P3-5 needs a pre-warm it can call from the
   unpacked renderer, with an elapsed time to show (AC-04-3 asks for "a Preparing GPU status with elapsed time").

Measured on 25 Dec 2026: the Windows install zips to **175 MB** (deflate level 6, no `__pycache__`), 379 MB on disk.
Half of it is NVIDIA's NVRTC compiler (`nvidia/cuda_nvrtc`, 172 MB, the `nvidia-cuda-nvrtc-cu12==12.8.93` wheel that
pyluxcore 2.10.1 requires); then `pyluxcore.libs` 66 MB, `pyluxcoretest` 30 MB, `pyluxcore` 28 MB, numpy 45 MB, Pillow
15 MB. The Phase 3 design's dialog text says "about 400 MB"; the download is under half that.

## 2. Decisions

| Topic | Decision | By |
| --- | --- | --- |
| The approach | One build script in the repo, run in WSL, makes both zips from pinned, hash-checked inputs; byte-identical output for the same commit and tools; the developer install unpacks the same zip; the Linux zip is proven in WSL on the GPU (§4) | Suhayb, 25 Dec ("yes, write the design", on the approach shown that day) |
| Where the zips are built | Locally in WSL, not GitHub Actions (no GPU there to test on, the repo private until P3-6). Byte-identical builds let anyone, CI included, rebuild a release and compare hashes later | Claude's call, shown 25 Dec |
| Linux Python | python-build-standalone (the relocatable CPython builds uv itself installs), baseline x86-64, the `install_only` archive, pinned by SHA-256 | Claude's call, shown 25 Dec |
| Indirect dependencies | One lock file with hashes covering both platforms; wheels only (nothing compiled during the build) | Claude's call, shown 25 Dec |
| The kernel cache | On Windows the renderer points LuxCore's cache at `%LOCALAPPDATA%\Sunroom\cache\luxcore`, outside the renderer folder, so a Temp clean-up or a renderer update keeps it. Linux unchanged. NVIDIA's own caches stay where NVIDIA puts them (measured, §5.7 S2) | Claude's call, shown 25 Dec |
| The pre-warm | A renderer command, `prewarm`, in the zip, printing progress lines with the elapsed time; the developer install uses it now, GPU Photo in P3-5 | Claude's call, shown 25 Dec |
| Versions | Renderer 0.14.0 (a new command, the cache's new place; images unchanged). Plugin unchanged (0.7.0, `MIN_RENDERER` "0.13.0"); P3-5 raises it when it calls `prewarm` | Claude's call |
| The oldest driver | At least a driver for CUDA 12.8, **R570** (CUDA 12.8 GA: Linux ≥ 570.26, Windows ≥ 570.65, NVIDIA's CUDA toolkit release notes, table "Corresponding Driver Versions"): the kernels NVRTC 12.8 writes are PTX ISA 8.7 (`.version 8.7` in the cached PTX). The OptiX ABI pyluxcore asks the driver for may raise it; the plan's first task finds it, and the manifest records the larger floor with its sources, marked not tested on an older driver (§5.10) | Claude's call, cited |
| Size | One plan, M (about 12 tasks, the spike first) | Claude's call |

## 3. Goals, non-goals, anti-goals

**Goals**

1. `render-core/dist/<version>/` holds `sunroom-renderer-<version>-windows-x64.zip`,
   `sunroom-renderer-<version>-linux-x86_64.zip` and a manifest with each zip's size, unpacked size and SHA-256,
   made by one command from a clean checkout.
2. The same commit and the same tools give byte-identical zips; the build refuses a dirty checkout unless asked for a
   developer build, which says so in its build record.
3. Each zip, unpacked anywhere (a path with spaces and non-ASCII letters included, on both platforms: a Windows user
   whose name has such letters gets one under `%LOCALAPPDATA%`), runs the renderer with nothing on
   the machine but the NVIDIA driver: no system Python, no `PATH` entry, no admin rights, and the user's own `PYTHON*`
   variables cannot break it.
4. On Windows, a Temp clean-up or a renderer update does not make the next render cold; a cold first run still finishes
   within TH-03 (10 min) and later runs reuse the cache (AC-04-3).
5. `python -m sunroom_render prewarm` fills the kernel caches for every kind of job GPU Photo sends (mesh lights,
   mirrors and the three lenses included), so that a pre-warmed PC's first render starts about as fast as its second;
   it says when compiling starts and how it ended (the caller counts the elapsed time, as GPU Photo already does for
   "Preparing GPU… m:ss"), and says when there is no GPU to warm.
6. Suhayb's PC runs the zip strangers will get: `install_windows.sh` installs by unpacking the Windows zip, and every
   existing check that drives the installed renderer passes on it.

**Non-goals**

- GPU Photo's download, unpack, update and no-GPU flow, and the plugin's pins (P3-5).
- The GitHub Release, licence files and third-party notices, the README (P3-6). The zips keep every licence file their
  inputs carry (Python's `LICENSE.txt`, each wheel's `dist-info`), so P3-6 has them.
- macOS, ARM, 32-bit, other Python versions; code signing of the zips (P3-5's pinned SHA-256 is the trust); a CI build.
- Kernels compiled ahead of time and shipped in the zip (they depend on the GPU's architecture and the driver).
- Shrinking the 172 MB of NVRTC (pyluxcore requires that wheel as it is).

**Anti-goals** (a failure even if it works)

- A zip that works only because something on the build machine leaks into it or onto its path.
- Any change to the images: P3-4 changes how the renderer is delivered, not what it draws.
- Deleting LuxCore's old cache in the user's `%TEMP%`, or anything else outside Sunroom's own folders. The old cache is
  left where it is (about 6 MB).
- A build that needs admin rights, a system package or a compiler.

## 4. Approaches

Shown to Suhayb on 25 Dec 2026 as the one sensible way; he said "yes, write the design".

- **Chosen: a local, byte-identical build in WSL.** WSL already resolves the Windows wheels on Linux
  (`uv pip install --python-platform x86_64-pc-windows-msvc`, as `install_windows.sh` does), nothing has to be compiled,
  and only Suhayb's PC has the NVIDIA GPU the zips must be tested on.
- **GitHub Actions** (rejected for now): its runners have no NVIDIA GPU, so every zip would still be tested here; the
  repo is private until P3-6. Because the build is byte-identical, a CI rebuild can be added later and checked against
  the released hashes.
- **Each zip built on its own platform** (rejected): adds a Windows build path to keep working, for no gain, since
  every input is a ready-made archive or wheel.
- **Linux Python by other means** (rejected): a venv over the user's own Python needs a Python 3.13 they may not have
  and breaks when it is upgraded; conda-pack brings conda's own packages, not the pinned wheels; freezing with
  PyInstaller adds a toolchain, trips antivirus heuristics and hides the code from support.
- **The kernel cache moved by the plugin** (rejected): the plugin could set `TMP`/`TEMP` in the renderer's environment
  (`RendererCommand` carries one), but the CLI tools and tests start the renderer without the plugin. It is the
  fallback if the in-process move fails (§5.7 S1).

## 5. Design

### 5.1 What comes out

`render-core/dist/<version>/` (git-ignored; a rebuild of the same version replaces the folder):

- `sunroom-renderer-<version>-windows-x64.zip` and `sunroom-renderer-<version>-linux-x86_64.zip`.
- `sunroom-renderer-<version>-manifest.json`, the one file P3-5's plugin build will pin from:

```json
{
  "manifest": 1,
  "renderer": "0.14.0",
  "luxcore": "2.10.1",
  "commit": "<40 hex, or <40 hex>+dirty for a developer build>",
  "minDriver": {"windows": "570.65", "linux": "570.26", "verified": false,
                "sources": ["CUDA 12.8 release notes, Corresponding Driver Versions", "OptiX ABI (S7)"]},
  "zips": [
    {"platform": "windows-x64", "file": "sunroom-renderer-0.14.0-windows-x64.zip", "size": 0, "sha256": "...",
     "unpackedSize": 0, "files": 0, "python": "3.13.17", "executables": []},
    {"platform": "linux-x86_64", "file": "sunroom-renderer-0.14.0-linux-x86_64.zip", "size": 0, "sha256": "...",
     "unpackedSize": 0, "files": 0, "python": "3.13.x", "glibc": "2.28",
     "executables": ["renderer/python/bin/python3", "renderer/sunroom-render"]}
  ]
}
```

**Layout.** Every entry sits under one top folder, `renderer/`, so a zip unpacked by hand into the Sunroom folder
(`%LOCALAPPDATA%\Sunroom`, `~/.local/share/Sunroom`) lands where the plugin looks.

| Windows (`renderer/…`) | Linux (`renderer/…`) |
| --- | --- |
| `python/` python.org's embeddable Python, its `python313._pth` set up as today, the wheels in `python/Lib/site-packages/` | `python/` python-build-standalone, the wheels in `python/lib/python3.13/site-packages/` |
| `sunroom-render.cmd` (as today: `@"%~dp0python\python.exe" -X utf8 -m sunroom_render %*`) | `sunroom-render`, a POSIX `sh` script: `exec "$(dirname "$0")/python/bin/python3" -I -X utf8 -m sunroom_render "$@"` |
| `build-info.json` | `build-info.json` |

`sunroom_render` sits in site-packages with `config/thresholds.json` and `config/tunables.json` in its `data/` folder,
as today (ruling R2). `build-info.json` records the renderer version, platform, commit, the source date used for the
zip's timestamps, the LuxCore and Python versions, the lock file's SHA-256, and the versions of the tools that made it
(uv, the build's Python and its zlib). Nothing reads it yet; P3-5's support file will.

**What is left out**, each for a stated reason in the build script: `__pycache__` folders; `pyluxcoretest/` (LuxCore's
own test scenes, shipped inside the pyluxcore wheel; the plan first checks that nothing imports it); the console-script
launchers uv writes for the wheels (`jsonschema`, `f2py`, …), which the renderer never runs; and in the Linux Python the
standard library's `test`, `idlelib`, `tkinter` with Tcl/Tk, and `ensurepip`. Nothing that `sunroom_render`, numpy,
Pillow, jsonschema or pyluxcore imports.

The Linux zip holds no symbolic links: python-build-standalone's links (`bin/python3`, the `libpython` names) become
copies of their targets, or are dropped when nothing uses the name. Zip files cannot carry Unix permissions to Java's
unzip, so the manifest lists the files that must be executable; the zip's own entries also carry mode 0755 for them, so
`unzip` on Linux gets it right by itself.

### 5.2 Inputs and the lock (BL-033)

- **Top-level pins** stay where they are, in one file for both platforms (today `requirements-windows.txt`, renamed to
  say so), equal to `pyproject.toml`'s dependencies (a test checks): pyluxcore 2.10.1, numpy 2.5.5, Pillow 13.0.0,
  jsonschema 4.26.0.
- **The lock** pins every package that file pulls in, with its hashes, for both platforms in one file
  (`uv pip compile --universal --generate-hashes --python-version 3.13`). The build installs with hashes required and
  wheels only. The WSL test venv (`render-core/.venv`) is installed from the same lock, so tests and zips run the
  same versions.
- **The two Pythons** are pinned in the build script by URL and SHA-256, as `install_windows.sh` pins the embeddable
  zip today: python.org's `python-3.13.17-embed-amd64.zip` (Sigstore-verified when pinned), and a python-build-standalone
  `cpython-3.13.<n>+<date>-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz` checked against that release's
  published `SHA256SUMS`. The same CPython patch on both platforms where a build of it exists. Downloads are cached in
  `~/.cache/sunroom-render/` as today.
- `install_windows.sh`'s `--luxcore VERSION` (a LuxCore trial) goes: trying a new LuxCore now means changing the pin and
  the lock, which a build then carries (BL-053 is that trial, P3).

### 5.3 The build

One command in WSL (script name and language left to the builder; Python with the standard library is the obvious fit),
for example `render-core/.venv/bin/python render-core/tools/build_zips.py [--platform windows|linux|all] [--dev]`:

1. Refuse a checkout with uncommitted changes to anything the zips are made of (`render-core/sunroom_render/`,
   `config/thresholds.json`, `config/tunables.json`, the pins, the lock, `pyproject.toml`, the build script) unless
   `--dev`, which records the commit as `<hash>+dirty`. Refuse when the renderer's `__version__` and `pyproject.toml`
   differ.
2. Fetch and check the Python archive; unpack it into a staging folder under the build's own temporary folder.
3. Install the locked wheels into its site-packages for that platform (`--python-platform`, `--target`, hashes
   required, wheels only); copy in `sunroom_render` and its config.
4. Write the launcher and `build-info.json`; apply the leave-out list; replace symbolic links.
5. Write the zip **deterministically**: entries in sorted order with `/` separators; every timestamp the commit's date
   (`git log -1 --format=%ct`, clamped to 1980 for the zip format); modes 0644, or 0755 for the executables; one fixed
   deflate level; no extra fields; no directory entries unless the plan finds unzip needs them.
6. Write the manifest from the finished zips (size, SHA-256, unpacked size, file count).

Byte-identical means: built twice from the same commit with the same uv and the same zlib, each zip has the same
SHA-256. A different zlib can compress differently, which is why `build-info.json` records the tools. The build takes
the network only to fetch pinned, hash-checked inputs, which are cached after the first build.

### 5.4 The kernel cache

**Windows.** LuxCore 2.10.1 puts its kernel cache under Boost's `temp_directory_path()`, i.e. the process's `TMP` or
`TEMP` (strings in the pyluxcore binary; the observed `%TEMP%\luxcorerender.org\`). So the renderer, at start and
**before `pyluxcore` is imported**, sets both `TMP` and `TEMP` for its own process to the kernel-cache folder and leaves
them set while it runs (LuxCore reads them whenever it looks a kernel up):

- the folder is `SUNROOM_KERNEL_CACHE` when that environment variable is set (tools and tests: a cold run points it at a
  new empty folder), else `%LOCALAPPDATA%\Sunroom\cache\luxcore`; it is created when missing.
- LuxCore then writes `<folder>\luxcorerender.org\cuda_kernel_cache\…` and `…\ocl_kernel_cache\…`.
- When the folder cannot be made (no `LOCALAPPDATA`, no permission), the renderer leaves `TMP`/`TEMP` as they were,
  writes one line saying so to its stderr log, and renders anyway (the cache is then in `%TEMP%`, as before).
- Applies to every way the renderer starts: the protocol (GPU Photo), `render`, `prewarm`. `fingerprint` needs no
  LuxCore and is untouched.
- The startup line in `renderer-stderr.log` and each job's `renderer.log` name the cache folder, so a support file shows
  it.
- Anything else in the renderer process that uses the temporary folder also lands there; `sunroom_render` itself makes
  no temporary files today.
- Nothing prunes it: LuxCore adds one folder per LuxCore version (about 6 MB each).

An update replaces only `renderer\`, so the same LuxCore finds its kernels and starts warm; a new LuxCore compiles
once, as it must.

**Linux.** LuxCore keeps the cache in `$HOME/.config/luxcorerender.org/` (the pyluxcore binary reads `HOME`; observed in
WSL), which survives reboots, `/tmp` clean-ups and renderer updates. Nothing changes; `SUNROOM_KERNEL_CACHE` is
Windows-only, and a Linux cold run points `HOME` at an empty folder for that one process.

**NVIDIA's caches** (the driver's compiled-code cache `CUDA_CACHE_PATH`, default `%APPDATA%\NVIDIA\ComputeCache`;
OptiX's `OPTIX_CACHE_PATH`, default `%LOCALAPPDATA%\NVIDIA\OptixCache`) are outside `%TEMP%` already and stay where
NVIDIA keeps them. The spike measures what an empty one costs (§5.7 S2). When it is more than 10 s, a backlog item
records it: such a start shows no `preparing-gpu`, because `HasCachedKernels()` sees only LuxCore's cache.

### 5.5 The pre-warm command

`python -m sunroom_render prewarm` (also through `sunroom-render.cmd` / `sunroom-render`) fills the kernel caches on
the first GPU and prints one JSON object a line on stdout:

- `{"type": "prewarm", "phase": "checking"}` at start;
- `{"type": "prewarm", "phase": "compiling"}` when a compile begins (absent when the kernels are already cached), and
  `{"type": "prewarm", "phase": "compiling", "step": 3, "count": 8}` each time LuxCore's filler reports a step (below);
- at the end `{"type": "prewarmed", "gpu": true, "cold": true, "seconds": 118.2, "device": "…", "luxcore": "2.10.1",
  "kernelCache": "…"}` and exit code 0. `cold` false means the kernels were already cached and nothing was compiled.
  With no usable CUDA GPU: `{"type": "prewarmed", "gpu": false, "notes": [...]}`, exit 0;
- on failure `{"type": "error", "code": "prewarm-failed", "message": "…"}`, exit 1.

**No heartbeat from the renderer.** pyluxcore holds Python's GIL through most of `Start()`
(`render-core/sunroom_render/engine.py`, `stop()`; `docs/protocol-v1.md` §8), so no thread of the compiling process can
print, or read stdin, while a kernel compiles. The caller counts the elapsed time itself, as GPU Photo's dialog already
does for `preparing-gpu` (`GpuPhotoController`, "Preparing GPU… m:ss", refreshed each second by the dialog), which is
what AC-04-3 asks for. A step line arrives only when the filler hands control back between steps.

**How it fills the cache.** pyluxcore 2.10.1 exposes LuxCore's own cache filler, `pyluxcore.KernelCacheFill(props,
callback)` (properties `kernelcachefill.renderengine.types`, `.geometry.type`, `.light.types`, `.material.types`,
`.texture.types`; the callback gets a step and a count). The command uses it when the spike shows it fills everything the renderer's own jobs
compile, NVIDIA's side included (§5.7 S3): the filler may write LuxCore's PTX without the driver ever compiling it to
the GPU's code or OptiX building its modules, and `HasCachedKernels()` cannot tell, because it sees only LuxCore's
cache. Otherwise the command renders a small built-in scene on the GPU at Draft:
code inside `sunroom_render` (not the tests' `fixturegen.py`) that builds a package with every feature GPU Photo can
send: matte, glossy, textured, glass, a mirror, a point light, glowing lamp glass, a ceiling light, sun and sky
picture, and each camera (perspective, thin lens, environment). Step counts are then absent and the elapsed time is the
progress.

**Coverage.** The cache is small and does not grow with each new scene: after weeks of varied renders it holds four PTX
files and one `.ck` on Windows. Phase 1 found one pre-warm serving every preset, denoise on and off and the fixture's
variants (30 combinations, `docs/phase1-log.md` M1). So LuxCore 2.10 does not appear to compile kernels per scene, and
"pre-warm of mesh lights and mirrors" (BL-033) may need nothing. A check settles it (§6, check 5), judged by time, not
by `HasCachedKernels()` alone: with LuxCore's, OptiX's and the CUDA driver's caches all empty before `prewarm`, every
package of the coverage set then starts without `preparing-gpu`, and its first frame comes within
`checks.prewarmedFirstFrameGapMax_s` (5 s, a test bar in `config/tunables.json`'s `checks`, beside the other bars there)
of the same package's second render, when every cache is warm. If one does not, the built-in scene (or the filler's
properties) gains what that package has.

**Stop.** P3-5's Stop ends the pre-warm by ending the process (no `stop` line: the process cannot read one while a
kernel compiles). Whether that is safe mid-compile is the spike's question (§5.7 S4). If a kill can leave a cache that
breaks the next run, the fallback is a marker: `prewarm` writes `prewarm-in-progress` into the cache folder before it
compiles and removes it after; a renderer start that finds it clears that folder's `luxcorerender.org` and compiles
afresh. That works on Windows, where the folder is Sunroom's own. On Linux the cache is LuxCore's `~/.config` folder,
which is not Sunroom's to clear, so a failing S4 there stops the plan for Suhayb's call.

`render-core/tools/prewarm_gpu.py` is removed; its callers (`install_windows.sh`, the docs) use the command.

### 5.6 The developer install and the test venv

`install_windows.sh [--target DIR] [--no-prewarm] [--zip FILE]` installs **from a Windows zip**: without `--zip` it
first runs a developer build of the Windows zip from the checkout. It keeps everything that makes it safe today: the
`.sunroom-staging` marker, the refusal while a program runs from the install, the `DIR.new` build and `DIR.old` swap,
nothing deleted until the new install is in place. It also keeps the two smoke tests (the imports, then `hello` and
exit 0 on `bye` through `sunroom-render.cmd`) and the non-fatal pre-warm, now `prewarm`. It unpacks the zip's
`renderer/` folder into `DIR.new` and checks the zip's SHA-256 against its manifest first. Its output is unchanged (the
Windows path of `python.exe`), so every tool that reads it keeps working.

The WSL venv `render-core/.venv` is set up from the lock (the "Renderer tests" row of CLAUDE.md changes to say how).

### 5.7 The spike (first tasks; stop points)

Each item records its figures in `docs/phase3-log.md` (P3-4 section). One GPU job at a time; check `nvidia-smi` for
another GPU user first.

| # | Question | Pass | When it fails |
| --- | --- | --- | --- |
| S1 | Does LuxCore's cache follow `TMP`/`TEMP` set inside the renderer process before `pyluxcore` is imported (Windows)? | A cold GPU render with the cache pointed at an empty folder whose path has spaces and non-ASCII letters writes `luxcorerender.org` there and sends `preparing-gpu`; a second process with its own `TEMP` pointed at another empty folder starts warm from it | **Stop for Suhayb's call**; the fallback is the launchers and the plugin setting the variables (§4) |
| S2 | Where does a cold start's time go (Windows)? | Recorded: first-frame time with all caches warm; LuxCore's empty, NVIDIA's warm; LuxCore's warm, NVIDIA's empty | No fail; over 10 s with LuxCore's warm adds a backlog item (§5.4) |
| S3 | Does `KernelCacheFill` fill everything the renderer's own jobs compile? | With LuxCore's, OptiX's and the CUDA driver's caches all empty, after the filler alone, `HasCachedKernels()` is true for the renderer's job configs of the coverage set **and** each package's first frame is within `checks.prewarmedFirstFrameGapMax_s` of its second render's; the filler's time and step count recorded | The command renders the built-in scene instead (§5.5), which check 5 then holds to the same bar |
| S4 | Is it safe to kill a cold compile? | Killed early, midway and late in a cold compile, the next run either compiles again and finishes, or starts warm and renders a correct image; never a crash, a black image or a false "warm" that then compiles anyway | The marker (§5.5) on Windows; on Linux **stop for Suhayb's call** |
| S5 | Does the Linux zip run from an unpacked folder with a bare environment (WSL)? | python-build-standalone with pyluxcore's manylinux wheel and the NVRTC wheel, unpacked into a new folder, started with `env -i HOME=… PATH=/usr/bin:/bin` plus junk `PYTHONPATH`/`PYTHONHOME`, says `hello` and renders the fixture on the GPU | **Stop for Suhayb's call** (the Linux path of Phase 3 depends on it) |
| S6 | Does the Windows zip run from an install folder with spaces and non-ASCII letters? | `install_windows.sh --target` into such a folder under `%LOCALAPPDATA%` (for example `Sunroom test\rendérer Ω`): its smoke tests, `hello`, and a GPU render `done` (LuxCore and NVRTC load files from inside the install) | **Stop for Suhayb's call**: it would mean another install place for users with such names, which P3-5 and `RendererCommand` depend on |
| S7 | Which driver does the OptiX side need? | The OptiX ABI version pyluxcore 2.10.1 asks for found (LuxCore 2.10.1's build files, or the value it passes to `optixQueryFunctionTable`), and its driver minimum taken from NVIDIA's OptiX release notes; the floor is the larger of it and CUDA 12.8's | No fail: when the ABI cannot be found, the manifest says so beside the CUDA floor (§5.10) |

### 5.8 Versions and documents

- Renderer 0.14.0 (`pyproject.toml`, `__version__`). No protocol change: the startup line and `renderer.log` name the
  cache folder, and `prewarm` is a CLI command, not a protocol message. `docs/protocol-v1.md` gets `SUNROOM_KERNEL_CACHE`
  beside the other environment switches (§9) and a line on `prewarm`.
- Plugin unchanged: 0.7.0 runs renderer 0.14.0 (`MIN_RENDERER` "0.13.0"). The gate check's preflight minimum stays
  0.13.0, since the images are unchanged.
- `docs/scene-contract.md` unchanged.

### 5.9 Handed to P3-5 (not built here)

- `RendererCommand.locate` learns the Linux layout (`python/bin/python3`, started with `-I`), and the renderer's
  environment from SH3D's Linux launcher is checked (`LD_LIBRARY_PATH`, `PYTHON*`) in P3-5's Linux smoke test.
- The plugin build pins `renderer`, each zip's `sha256` and `size` from the manifest; the unpack strips `renderer/`,
  sets the `executables` executable, and checks free disk space against `unpackedSize`; the driver check uses
  `minDriver`.
- The pre-warm's progress and Stop in the dialog read §5.5's lines; `MIN_RENDERER` becomes "0.14.0" then.
- The dialog's size line says about 175 MB to download and 380 MB on disk, not "about 400 MB", measured on the
  release's zips.
- A safety net for a wrong driver floor: the renderer turns CUDA's `UNSUPPORTED_PTX_VERSION` (and an OptiX ABI refusal)
  into an error saying the driver is too old and which one is needed, which GPU Photo shows as its no-GPU path shows a
  too-old driver (Phase 3 design §4 item 5). It touches the protocol and the dialog together, so it goes to the backlog
  for P3-5 at this plan's checkpoint.

### 5.10 The oldest driver

The zips need nothing from the PC but the NVIDIA driver, so the driver's version is the one requirement P3-5 must check
before it offers a download. Two things set the floor:

- **NVRTC.** The kernels LuxCore compiles with NVRTC 12.8.93 are PTX ISA 8.7 (the cached files read `.version 8.7`,
  `.target sm_86` here), which the driver must JIT-compile: a driver for CUDA 12.8, R570 or later (Linux ≥ 570.26,
  Windows ≥ 570.65). CUDA's minor-version compatibility (12.x on ≥ 525) does not cover JIT-compiling newer PTX.
- **OptiX.** The driver supplies OptiX (`libnvoptix.so.1`, `nvoptix.dll`); the ABI version pyluxcore asks for has its own
  driver minimum (S7).

A LuxCore forum post on 2.10 reports `UNSUPPORTED_PTX_VERSION` below 576.02 (Windows) and 575.51.03 (Linux), CUDA
12.9's figures (blenderartists.org, "LuxCoreRender v2.10", page 2). That may be a LuxCore build that bundles a newer
NVRTC than the pyluxcore 2.10.1 wheel does; S7's task checks which and cites what it finds. No older driver can be tried
here (installing one is CLAUDE.md rule 7, and Suhayb's PC runs a newer driver), so the manifest's `minDriver` carries
`"verified": false` and its sources. Whether GPU Photo then blocks or warns below the floor is P3-5's call.

## 6. Checks

| # | Check | Where | Criteria |
| --- | --- | --- | --- |
| 1 | Unit tests of the build: the zip writer is deterministic on small inputs (same bytes twice, sorted, fixed dates, modes, no links, no `__pycache__`); the manifest matches the zips; a dirty checkout is refused without `--dev`; every package in a built site-packages is in the lock; the leave-out list is absent; pins equal `pyproject.toml` | WSL pytest, added to the suite and the gate's `PYTEST_FILES` | UC-23 |
| 2 | Two full builds from one commit give the same SHA-256 for each zip | WSL, once in the plan, figures in the log | Goal 2 |
| 3 | The Linux zip, unpacked into a new folder named with spaces and non-ASCII letters, bare environment (S5's): `hello`; `prewarm` with `HOME` at an empty folder is cold, a second is warm; the four golden packages and the coverage set render `done` on the GPU, with samples, not black, no `preparing-gpu` after the pre-warm | WSL GPU | AC-04-3 (TH-03), goals 3 and 5 |
| 4 | The Windows zip through `install_windows.sh`, once into the default folder and once into S6's folder with spaces and non-ASCII letters: `win_e2e.py` exit 0; `m3_check.py --cold` (now pointing `SUNROOM_KERNEL_CACHE`, `OPTIX_CACHE_PATH` and `CUDA_CACHE_PATH` at new empty folders, the first with a non-ASCII name; the user's Sunroom cache and `%TEMP%\luxcorerender.org` listed before and after, unchanged) cold within TH-03 and then warm; junk `PYTHONPATH`/`PYTHONHOME` change nothing | Windows | AC-04-3, goals 3, 4 and 6 |
| 5 | Coverage: with LuxCore's, OptiX's and the CUDA driver's caches all empty, then `prewarm`, each package of the coverage set starts without `preparing-gpu` and its first frame is within `checks.prewarmedFirstFrameGapMax_s` of its second render's (Windows; on Linux in check 3). The set: the four golden packages, a lamp case with glowing glass by night, a home with a mirror, a ceiling-light case, `example7-dof` and `example7-panorama` | Windows GPU, WSL GPU | BL-033, goal 5 |
| 6 | Temp clean-up: a render with `TEMP`/`TMP` pointed at a new empty folder starts warm when the Sunroom cache is warm; update: reinstalling from a rebuilt zip (version string changed) starts warm | Windows | Goal 4 |
| 7 | Nothing else changed: the Gradle build; `m3_check.py --golden` (GoldenRenderWinTest) and `GpuPhotoWinTest` pass on the zip install; `scene_props.py diff` of the golden packages between the 0.13.0 install and the 0.14.0 zip shows no key outside the allowed `<auto>` ids | WSL, Windows | Anti-goal: images unchanged |

Tests that prove a criterion carry its ID (`test_AC_04_3_…`). No new threshold: TH-03 is read from
`config/thresholds.json`.

## 7. Records

- `docs/decisions.md`: the local byte-identical build; the test bar `checks.prewarmedFirstFrameGapMax_s`; python-build-standalone; the lock; the cache's place and its
  override; the `prewarm` command and how it fills the cache (S3's result); the zip layout and leave-out list; the oldest
  driver with its source; `--luxcore` dropped; S4's Stop rule.
- `docs/phase3-log.md`, "P3-4": zip sizes, build time, S1 to S7, checks 2 to 7 with their figures.
- CLAUDE.md, Commands: a new "Build renderer zips" row; "Install renderer on Windows" (0.14.0, from the zip);
  "Renderer tests" (the venv from the lock); "M3 check" (`--cold`'s variables); "Check OptiX and the GPU" unchanged.
- Backlog: BL-033 done; findings as new items. Roadmap: P3-4's checkpoint, P3-5 next.
- `.gitignore`: `render-core/dist/`.

## 8. Constraints

- CLAUDE.md hard rule 7 on every machine: nothing system-wide, no admin rights, no driver or CUDA install; the zips
  depend on the NVIDIA driver alone (R570 or later), glibc 2.28 or later on Linux (pyluxcore's `manylinux_2_28`
  wheel), Windows 10 or 11 x64.
- Rule 9: the build uses no credentials; downloads are public and hash-checked.
- The Windows zip needs no Visual C++ redistributable: the wheels carry their own `msvcp140` and `vcruntime140`
  (builder check, 25 Dec). The Linux zip uses the system's glibc, libstdc++ and libgcc, which `manylinux_2_28` allows
  and every desktop Linux has (the direct dependencies of pyluxcore's and NVRTC's libraries, checked in WSL; what they
  load at run time is S5's to show).
- The zips redistribute NVIDIA's NVRTC under the CUDA EULA's redistributable-files terms; the plan confirms NVRTC is on
  that list and records it, and P3-6 writes the notice.
- Disk: zips and staging live in WSL's file system, not on C: (C: filled on 7 and 17 Dec); about 350 MB a build, one
  folder per version, a rebuild replacing its own.
- Tests on Suhayb's PC under his own account (the clean-account check is P3-6's); Linux on the GPU only in WSL (the
  Phase 3 design, §7).
- `vendor/` untouched; the plugin's code untouched.

## 9. Left to the builder

- The build script's name, language and options within §5.3; the exact python-build-standalone release; the deflate
  level; whether site-packages are compiled to `.pyc` at build time (only if deterministic: checked-hash pycs).
- The lock's file names and how it is regenerated (a documented command).
- The exact leave-out list within §5.1's rule, and the field names of §5.5's lines beyond those given.
- Which lamp, mirror and ceiling-light packages form the coverage set, from the comparison cases on disk.
- The order of tasks after the spike, and where the new tests live.

## 10. Builder check (25 Dec 2026)

A fresh reviewer with no conversation context read the draft and the code it names. Four questions; all four settled
here, none needed Suhayb:

1. **A heartbeat while compiling cannot work**: pyluxcore holds the GIL through most of `Start()` (checked in
   `engine.py` and `docs/protocol-v1.md`). Taken: the caller counts the elapsed time, as GPU Photo already does for
   "Preparing GPU… m:ss"; Stop ends the process; S4's fallback is a marker, not a `stop` line (§5.5, goal 5, S4).
2. **`HasCachedKernels()` cannot prove the pre-warm covered NVIDIA's side** (the driver's JIT, OptiX's modules).
   Taken: S3 and check 5 start from all three caches empty and judge by the first frame's time against the warm
   second render, `checks.prewarmedFirstFrameGapMax_s` 5 s (§5.5, §5.7, §6).
3. **The R570 floor was derived from NVRTC alone**, and a forum post reports 2.10 needing CUDA 12.9's drivers. Checked:
   the cached PTX reads `.version 8.7` (CUDA 12.8). Taken: S7 finds the OptiX ABI's floor and the source of the post's
   figures; the manifest marks the floor unverified; a renderer safety net for a too-old driver goes to P3-5 (§5.9,
   §5.10).
4. **The Windows zip was not tested from a non-ASCII install folder**, which a user with such a name gets. Taken: S6 and
   check 4 install into one; a failure stops for Suhayb's call (§5.7, §6).

The reviewer also confirmed that no Visual C++ redistributable is needed on Windows and that the Linux libraries' direct
dependencies are glibc, libstdc++ and libgcc only (§8).
