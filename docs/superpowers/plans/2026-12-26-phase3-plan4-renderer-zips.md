# P3-4 Renderer zips Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Status:** approved by Suhayb on 26 Dec 2026 ("yes"). Execution: subagent-driven, branch `p3-4-renderer-zips` in its own worktree, merge only on his OK.

**Goal:** One self-contained, byte-identical renderer zip per platform (Windows x64, Linux x86-64) and a manifest, built in WSL from pinned, hash-checked inputs. On Windows the kernel cache moves out of `%TEMP%`. A `prewarm` command ships in the zip, and the developer install unpacks the same zip. Renderer 0.14.0.

**Architecture:** A standard-library Python build script (`render-core/tools/build_zips.py`) stages each platform's Python (python.org embeddable for Windows, python-build-standalone for Linux) and installs the locked wheels with `uv pip install --target --require-hashes`. It copies in `sunroom_render` and its config, then writes a deterministic zip (sorted entries, the commit's date, fixed modes) and a manifest. Inside the renderer, a new module `kernel_cache` points `TMP`/`TEMP` at `%LOCALAPPDATA%\Sunroom\cache\luxcore` before `pyluxcore` is imported, and a new module `prewarm` fills LuxCore's kernel cache. A spike (S1 to S7) comes first. Four of its items are stop points.

**Tech Stack:** Python 3.13 (standard library for the build), uv 0.14.0, pyluxcore 2.10.1 (LuxCore 2.10.1, CUDA + OptiX), pytest, bash (`install_windows.sh`), WSL interop to Windows.

**Spec:** `docs/superpowers/specs/2026-12-25-phase3-plan4-renderer-zips-design.md` (approved 25 Dec 2026, commit `5af07cc`). Every section number below (§x) is the spec's. Executors read both.

## Before Task 1: the worktree

Branch `p3-4-renderer-zips`, worktree `~/repos/sh3d/.claude/worktrees/p3-4-renderer-zips` (`git worktree add -b p3-4-renderer-zips .claude/worktrees/p3-4-renderer-zips main`, then EnterWorktree by path). Symlink the four git-ignored resources from the main checkout: `vendor`, `.venv`, `golden/scenes` and `plugin/tools/gltf-validator/node_modules` (they are already in `.git/info/exclude`). Also symlink `golden/local-scenes.json`. Give the worktree its **own** `render-core/.venv`; never symlink it. Until Task 5 use the old way: `uv venv --python 3.13 render-core/.venv && uv pip install --python render-core/.venv/bin/python -e 'render-core[test]'`. From Task 5 on, use the lock (that task's Step 6). Baseline before Task 1: `render-core/.venv/bin/pytest -q -p no:cacheprovider render-core/tests plugin/tools` passes, apart from the known flakes (CLAUDE.md "Renderer tests").

## Global Constraints

- Renderer version **0.14.0** (`render-core/pyproject.toml` `version`, `sunroom_render.__version__`). Plugin unchanged: 0.7.0, `MIN_RENDERER` "0.13.0". The gate check's preflight minimum stays 0.13.0.
- Top-level pins, one file for both platforms, equal to `pyproject.toml`'s dependencies: `pyluxcore==2.10.1`, `numpy==2.5.5`, `pillow==13.0.0`, `jsonschema==4.26.0`.
- Python 3.13.17 on both platforms:
  - Windows: `https://www.python.org/ftp/python/3.13.17/python-3.13.17-embed-amd64.zip`, SHA-256 `9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38`.
  - Linux: `https://github.com/astral-sh/python-build-standalone/releases/download/20261021/cpython-3.13.17%2B20261021-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz`, SHA-256 `f829adc9d888e76c8801b4799ed444188d35239fcae3a9808a99ec5cb0d8d92c` (from that release's `SHA256SUMS`, fetched 26 Dec 2026).
  - Downloads are cached in `~/.cache/sunroom-render/`.
- Outputs go in `render-core/dist/<version>/` (git-ignored): `sunroom-renderer-<version>-windows-x64.zip`, `sunroom-renderer-<version>-linux-x86_64.zip` and `sunroom-renderer-<version>-manifest.json`. Every zip entry sits under `renderer/`.
- Launchers, exact text:
  - Windows `renderer/sunroom-render.cmd`: `@"%~dp0python\python.exe" -X utf8 -m sunroom_render %*` followed by CRLF.
  - Linux `renderer/sunroom-render`: `#!/bin/sh` LF, then `exec "$(dirname "$0")/python/bin/python3" -I -X utf8 -m sunroom_render "$@"` LF.
- Kernel cache: on Windows `SUNROOM_KERNEL_CACHE` if set, else `%LOCALAPPDATA%\Sunroom\cache\luxcore`. On Linux nothing changes (LuxCore keeps `$HOME/.config/luxcorerender.org`).
- Test bar: `checks.prewarmedFirstFrameGapMax_s` = 5 in `config/tunables.json`. TH-03 (10 min) is read from `config/thresholds.json`, never written into code.
- The `prewarm` lines (§5.5), exact `type`/`phase` values: `prewarm` with phase `checking` or `compiling` (optional `step`, `count`); `prewarmed` (`gpu`, `cold`, `seconds`, `device`, `luxcore`, `kernelCache`, or `gpu` false with `notes`); `error` with code `prewarm-failed`.
- The images must not change. Never delete anything outside Sunroom's own folders: the old `%TEMP%\luxcorerender.org` is left where it is.
- CLAUDE.md rule 7: no admin rights, nothing system-wide, no driver or CUDA install. Rule 9: no credentials. `vendor/` and the plugin's code stay untouched.
- One GPU job at a time. Before every GPU step run `nvidia-smi` and make sure no other program uses the GPU (Suhayb may be playing a game). If one does, wait.
- Zips and staging live in WSL's file system, never on C: (C: filled on 7 and 17 Dec). Delete Windows-side test folders when their task ends.
- A test that proves a criterion carries its ID in its name (`test_AC_04_3_…`, `test_UC_23_…`).
- Every new module-level number or switch in `render-core/sunroom_render/` needs a `code:` record in `config/settings-ledger.json` (group 5, with a source), or `checkSettingsLedger` fails the build.
- Subagents return their report (at most 40 lines) as their final message, never as a file. The coordinator writes the files.
- Spike scripts and their figures go in `docs/audit/p3-4-spike/`. Results go in `docs/phase3-log.md`, under a new section "## P3-4: renderer zips".

**Stop points** (stop, report, and wait for Suhayb's call): S1 fails; S5 fails; S6 fails; S4 fails on Linux.

## Review Focus

1. **Two renderers compiling into one cold cache at once** (two SH3D windows, or a pre-warm while GPU Photo renders). Expected: neither crashes, the next run is warm or compiles cleanly, at worst both compile. Test: Task 3, trial S4c.
2. **A zip unpacked by a tool that drops Unix modes** (Java's `ZipFile`, as P3-5's unpack will be; Python's `zipfile`). Expected: after setting executable only the files in the manifest's `executables`, the Linux renderer says `hello`. Test: Task 11, Step 5.
3. **A deep install path on Windows** (a long user name). Expected: every entry fits Windows' 260-character path limit under `C:\Users\<40 letters>\AppData\Local\Sunroom\`. Test: Task 8, `test_an_entry_too_long_for_windows_is_refused` (budget 187 characters). Task 9's build prints the longest entry.
4. **A cached download that is partial or corrupt** (an earlier build was interrupted). Expected: the build fetches it again, and if the fresh copy also mismatches it fails with a clear message. It never builds from a bad archive. Test: Task 9, the `fetch` tests.
5. **A kernel-cache folder that exists but cannot be written** (read-only, an antivirus lock). Expected: the renderer leaves `TMP`/`TEMP` as they were, says why, and renders. It never points LuxCore at a folder it cannot write. Test: Task 6, `test_an_unwritable_cache_folder_is_not_used`.

---

### Task 1: Spike S1 and S2 (where the Windows cache goes), the coverage packages, and the 0.13.0 baseline

S1 is a **stop point**.

**Files:**
- Create: `docs/audit/p3-4-spike/README.md` (what each script does, how to run it again)
- Create: `docs/audit/p3-4-spike/export_coverage.sh`
- Create: `docs/audit/p3-4-spike/s1_cache_place.py`, `docs/audit/p3-4-spike/s2_cold_split.py`
- Modify: `docs/phase3-log.md` (new section "## P3-4: renderer zips", subsection "### Spike")

**Interfaces:**
- Produces: the coverage packages in `%LOCALAPPDATA%\Sunroom\compare\p3-4-coverage\<id>\` for the ids `example7`, `modern-flat` (ceiling light), `tiny-flat-35m2` (mirror), `alps-hotel`, `example7-lamps-night` (glowing lamp glass by night), `example7-dof`, `example7-panorama`. Each folder holds a `.sh3d_render.json` and the `.glb` it names. Tasks 3, 11 and 12 read them.
- Produces: `%LOCALAPPDATA%\Sunroom\compare\p3-4-coverage\props-0.13.0\<id>.json`, the `scene_props.py dump` of the four golden packages made by the 0.13.0 renderer code. Task 12 diffs against it.

- [ ] **Step 1: Export the coverage packages.** `export_coverage.sh` runs `plugin/tools/windows_test.sh --select ComparisonWinTest --timeout 3600 -Dsunroom.compare.cases=example7,modern-flat,tiny-flat-35m2,alps-hotel,example7-lamps-night,example7-dof,example7-panorama` (the SunFlow and YafaRay references are cached, so this only exports). Each `plugin/build/windows-out/compare/<id>/` then goes into the coverage folder, because the next `windows_test.sh` run empties `windows-out`. The script checks each package:
  - `modern-flat`'s `lights` holds a ceiling light;
  - `tiny-flat-35m2` holds a mirror material;
  - `example7-lamps-night` has its sun off and a lamp that is on.

  A check that fails names the case and exits 1.

- [ ] **Step 2: Dump the 0.13.0 baseline.** In the **main** checkout's `render-core/.venv` (0.13.0 code): `render-core/.venv/bin/python render-core/tools/scene_props.py dump --out <coverage>/props-0.13.0/<id>.json --preset standard <package>` for each of the four golden ids.

- [ ] **Step 3: Write `s1_cache_place.py`.** It runs in the installed renderer's Python (0.13.0): `"$R/python/python.exe" "$(wslpath -w docs/audit/p3-4-spike/s1_cache_place.py)" CACHE_DIR JOB_DIR`.
  - Before importing `sunroom_render` it sets `os.environ["TMP"]` and `os.environ["TEMP"]` to `CACHE_DIR`, the way the renderer will.
  - It writes the fixture package into `JOB_DIR` (the repo's `render-core/tests/fixturegen.make_package`, as `prewarm_gpu.py` does).
  - It renders the package on the GPU at Draft with `RenderJob`.
  - It prints one JSON line: `phases`, `device`, `samples`, `cacheWritten` (whether `CACHE_DIR\luxcorerender.org\` exists) and the cache's file list.

- [ ] **Step 4: Run S1.** The cache folder is `%LOCALAPPDATA%\Sunroom\p3-4-spike\cache é Ω 1` (new and empty).
  - Run 1: a cold run. Pass when `preparing-gpu` is in `phases`, the job is `done` on the GPU with samples, and `cacheWritten` is true.
  - Run 2: a second process whose own `TEMP`/`TMP` (passed through `WSLENV`) point at another new empty folder, with the same `CACHE_DIR`. Pass when there is no `preparing-gpu` and no `luxcorerender.org` appears in the other folder.
  - Also list the user's `%TEMP%\luxcorerender.org` before and after: it must be unchanged.
  - **If S1 fails, stop and report to Suhayb.** The fallback (§4) is the launchers and the plugin setting the variables.

- [ ] **Step 5: Write and run `s2_cold_split.py`** (WSL Python; it starts the installed renderer's CLI as `m3_check.py`'s `--cold` does). It makes three GPU renders of the fixture at Draft and records each one's `done.times.start_s`, `done.times.firstSample_s` and phases:
  - (a) every cache warm (the user's own);
  - (b) `TEMP`/`TMP` at a new empty folder, NVIDIA's caches warm;
  - (c) LuxCore's cache warm, `OPTIX_CACHE_PATH` and `CUDA_CACHE_PATH` at new empty folders.

  It deletes its folders afterwards and lists the user's caches before and after (they must be unchanged). When (c)'s `firstSample_s` exceeds (a)'s by more than 10 s, note it for a backlog item (§5.4). Task 13 files it.

- [ ] **Step 6: Record and commit.** Write the figures into `docs/phase3-log.md` → "## P3-4: renderer zips" → "### Spike" (S1, S2, plus the coverage set's ids and what each covers). Delete `%LOCALAPPDATA%\Sunroom\p3-4-spike\`.

```bash
git add docs/audit/p3-4-spike docs/phase3-log.md
git commit -m "P3-4 spike S1, S2: LuxCore's cache follows TMP/TEMP set in-process; cold start split; coverage packages (BL-033)"
```

### Task 2: Spike S7 (the oldest driver) and the NVRTC licence (desk research, no GPU)

This task is independent of Task 1, so it can run in parallel with it.

**Files:**
- Modify: `docs/phase3-log.md` (subsection "### S7: the oldest driver")
- Create: `docs/audit/p3-4-spike/s7_driver.md` (the sources, quoted with their URLs)

**Interfaces:**
- Produces: the manifest's `minDriver` values, i.e. `windows`, `linux`, `verified` (always `false`) and `sources` (a list of short citations). Task 9's `MIN_DRIVER` constant copies them.

- [ ] **Step 1: Find the OptiX ABI version pyluxcore 2.10.1 asks for.**
  - Search the wheel's binaries in the WSL venv (`pyluxcore*.so`, `pyluxcore.libs/`) for OptiX version strings.
  - Read LuxCore 2.10.1's build files on GitHub (the LuxCoreRender `LuxCore` repository at the 2.10.1 tag, and `LuxCoreDeps`, for the OptiX SDK version they build with).
  - Map the SDK version to its ABI and to the driver minimum in NVIDIA's OptiX release notes.
- [ ] **Step 2: Confirm the NVRTC floor.** Confirm the NVRTC version the `nvidia-cuda-nvrtc-cu12` wheel brings (12.8.93) and the PTX ISA in the cached kernels (`.version 8.7`). Cite CUDA 12.8's "Corresponding Driver Versions": Linux 570.26, Windows 570.65. Check the source of the forum post (blenderartists.org "LuxCoreRender v2.10", page 2: 576.02 / 575.51.03): does it come from a LuxCore build with a newer NVRTC than the wheel's? (§5.10)
- [ ] **Step 3: Confirm NVRTC's redistribution terms.** Confirm that NVRTC (`nvrtc64_*.dll`, `nvrtc-builtins64_*.dll`, `libnvrtc.so*`, `libnvrtc-builtins.so*`) is on the CUDA EULA's list of redistributable files (Attachment A), with the URL and the quoted line (§8).
- [ ] **Step 4: Record and commit.** The floor is the larger of the OptiX and CUDA minimums. If the ABI cannot be found, the floor stays CUDA 12.8's and `sources` says the OptiX ABI was not found.

```bash
git add docs/audit/p3-4-spike/s7_driver.md docs/phase3-log.md
git commit -m "P3-4 spike S7: the oldest driver for pyluxcore 2.10.1 and NVRTC's redistribution terms (BL-033)"
```

### Task 3: Spike S3 (LuxCore's cache filler) and S4 (killing a cold compile, both platforms)

S4 is a **stop point on Linux**.

**Files:**
- Create: `docs/audit/p3-4-spike/s3_filler.py`, `docs/audit/p3-4-spike/s4_kill.py`
- Modify: `docs/phase3-log.md` ("### S3", "### S4")

**Interfaces:**
- Consumes: the coverage packages (Task 1).
- Produces for Task 7:
  - (a) whether `prewarm` fills the cache with `pyluxcore.KernelCacheFill(props)` (and which `props`) or by rendering a built-in scene;
  - (b) whether LuxCore's log names the filler's steps, and the regular expression for them;
  - (c) whether Windows needs S4's marker.

- [ ] **Step 1: Write and run `s3_filler.py`** in the installed renderer's Python, with the three caches new and empty. It sets `TMP`, `TEMP`, `OPTIX_CACHE_PATH` and `CUDA_CACHE_PATH` in-process, before importing `pyluxcore`.
  - It calls `pyluxcore.KernelCacheFill(props)`. The binding takes a `Properties` object and **no callback**: `KernelCacheFill(arg0: luxrays::Properties)`. Use LuxCore's own logging through `devices.log_sink` to record its log lines during the fill.
  - Two arms, each from empty caches: (i) `KernelCacheFill()` with no properties (LuxCore's full default set); (ii) properties narrowed to what the renderer uses, starting with `kernelcachefill.renderengine.types` = `PATHOCL` (read LuxCore 2.10.1's `kernelcachefill.cpp` for the property names and their defaults).
  - For each arm record: seconds, which cache folders got files (`cuda_kernel_cache`, `ocl_kernel_cache`, OptiX's, the driver's), and the log lines that name steps.
- [ ] **Step 2: Judge S3.** With the caches each arm filled (passed to the CLI through `WSLENV`: `TEMP`/`TMP` at the filled LuxCore folder, as 0.13.0 reads them), render each coverage package twice with the installed renderer's CLI at Draft on the GPU. **Pass** when no first render sends `preparing-gpu` and each first `done.times.firstSample_s` is within 5 s (`checks.prewarmedFirstFrameGapMax_s`) of the second's. For comparison, also run arm (iii): today's pre-warm (the fixture rendered once, `prewarm_gpu.py`'s way) in place of the filler. Record each package's figures per arm. Pick the fastest arm that passes. If none of (i) and (ii) passes, Task 7 renders the built-in scene.
- [ ] **Step 3: Write `s4_kill.py`.**
  - Windows: it starts a cold CLI render of the fixture with `TEMP`/`TMP` at a new empty folder through `WSLENV`, kills it after `t` seconds with `taskkill.exe /T /F` on its `python.exe`, then renders again on the same cache and records the outcome.
  - Linux: the same with the worktree's `render-core/.venv` (pyluxcore's manylinux wheel on WSL's GPU), `HOME` at a new empty folder, killed with `SIGKILL`.
  - Each trial's outcome is one of: `compiled-again-and-done`, `warm-and-done`, `crash`, `black`, `false-warm` (`HasCachedKernels()` said warm and it compiled anyway: no `preparing-gpu`, yet a `start_s` close to a cold one).
- [ ] **Step 4: Run S4.** On each platform, three kill times: early (5 s), midway and late (50 % and 90 % of S2's cold `start_s`). Also trial **S4c** (Review Focus 1): two cold renders started at once on one empty cache. Pass when both end `done` on the GPU, are not black, and the next render is warm. Then:
  - **Pass** (every trial `compiled-again-and-done` or `warm-and-done`): no marker.
  - **Windows fails**: Task 7 adds the marker (§5.5).
  - **Linux fails: stop and report to Suhayb.**
  - **S4c fails**: not a stop. Note a backlog item for P3-5 (Task 13 files it).
- [ ] **Step 5: Record and commit.** Delete the trial folders and check that the user's caches are unchanged.

```bash
git add docs/audit/p3-4-spike/s3_filler.py docs/audit/p3-4-spike/s4_kill.py docs/phase3-log.md
git commit -m "P3-4 spike S3, S4: LuxCore's cache filler against the coverage set; killing a cold compile (BL-033)"
```

### Task 4: Spike S5 (the Linux runtime from a bare folder) and S6 (Windows install under a non-ASCII path)

Both are **stop points**.

**Files:**
- Create: `docs/audit/p3-4-spike/s5_linux_runtime.sh`
- Modify: `docs/phase3-log.md` ("### S5", "### S6")

**Interfaces:**
- Produces: proof that the Linux layout runs (Task 9 builds it for real), and any library the WSL run needs from outside the folder, with its reason.

- [ ] **Step 1: Write and run `s5_linux_runtime.sh`.**
  - Fetch the pinned python-build-standalone archive (Global Constraints) into `~/.cache/sunroom-render/` and check its SHA-256.
  - Unpack it into `~/.cache/sunroom-render/s5/rendérer Ω test/python/`.
  - `uv pip install --python-platform x86_64-unknown-linux-gnu --python-version 3.13 --only-binary :all: --link-mode copy --target <python>/lib/python3.13/site-packages -r render-core/requirements-windows.txt` (the lock does not exist yet).
  - Copy `render-core/sunroom_render` (no `__pycache__`), and copy `config/thresholds.json` and `config/tunables.json` into its `data/`.
  - Then run `env -i HOME=<new empty folder> PATH=/usr/bin:/bin PYTHONPATH=/junk PYTHONHOME=/junk <python>/bin/python3 -I -X utf8 -m sunroom_render` with `{"type": "bye"}` on stdin. Expected: a `hello` line, exit 0.
  - Then `render` the fixture package (written by the worktree's venv) with `--device gpu --preset draft`. Expected: `done` on the GPU with samples.
  - Record which shared libraries the process loaded from outside the folder (`/proc/<pid>/maps` during the render): glibc, libstdc++ and libgcc are expected, plus WSL's driver in `/usr/lib/wsl/lib`.
  - If WSL needs `LD_LIBRARY_PATH=/usr/lib/wsl/lib` under `env -i`, record it as WSL's driver location. It is never something the launcher sets.
  - **If S5 fails, stop and report to Suhayb.**
- [ ] **Step 2: Run S6.**
  - `render-core/tools/install_windows.sh --target '%LOCALAPPDATA%\Sunroom test\rendérer Ω' --no-prewarm`, with today's script.
  - Then a GPU render of the fixture through that install's `python.exe -X utf8 -m sunroom_render render …` (started directly, as the plugin starts it). Expected: the script's smoke tests pass, `hello`, and `done` on the GPU.
  - If only the script's own `cmd.exe /c call …sunroom-render.cmd` step fails, because of how WSL passes a non-ASCII path to `cmd.exe`, while `python.exe` started directly works, that is a tool fix for Task 10, not a stop. Record it.
  - **Any other failure: stop and report to Suhayb.**
  - Leave the S6 folder in place for Task 10. Task 10 deletes it.
- [ ] **Step 3: Record and commit.** Delete `~/.cache/sunroom-render/s5/` (keep the cached archive).

```bash
git add docs/audit/p3-4-spike/s5_linux_runtime.sh docs/phase3-log.md
git commit -m "P3-4 spike S5, S6: the Linux runtime from a bare folder on WSL's GPU; a Windows install under a non-ASCII path (BL-033)"
```

### Task 5: One lock for both platforms (BL-033)

**Files:**
- Rename: `render-core/requirements-windows.txt` → `render-core/requirements.txt` (`git mv`). Its comment says: both platforms; equal to `pyproject.toml`'s dependencies; regenerate the lock after any change.
- Create: `render-core/requirements.lock`
- Modify: `render-core/pyproject.toml` (the comment naming the pins file)
- Modify: `render-core/tools/install_windows.sh` (install from the lock; `--luxcore` removed)
- Create: `render-core/tests/test_lock.py`

**Interfaces:**
- Produces: `render-core/requirements.lock`, a `uv pip compile --universal --generate-hashes` file. Task 9's build installs from it with `--require-hashes --only-binary :all:`.

- [ ] **Step 1: Write the failing tests** in `render-core/tests/test_lock.py`:

```python
def test_UC_23_the_pins_are_pyprojects_dependencies():
    assert pins(RENDER_CORE / "requirements.txt") == pins_from_pyproject(RENDER_CORE / "pyproject.toml")
    # {"pyluxcore": "2.10.1", "numpy": "2.5.5", "pillow": "13.0.0", "jsonschema": "4.26.0"}

def test_UC_23_the_lock_holds_every_pin_at_its_version_with_hashes():
    lock = locked(RENDER_CORE / "requirements.lock")      # {normalised name: (version, [sha256...], marker or None)}
    for name, version in pins(RENDER_CORE / "requirements.txt").items():
        assert lock[name][0] == version
    assert all(entry[1] for entry in lock.values())       # every entry has at least one --hash=sha256:
    assert {"rpds-py", "referencing", "attrs", "jsonschema-specifications", "nvidia-cuda-nvrtc-cu12"} <= lock.keys()

def test_UC_23_the_lock_names_its_regeneration_command():
    assert REGEN_COMMAND in (RENDER_CORE / "requirements.lock").read_text(encoding="utf-8")

def test_UC_23_the_test_venv_runs_the_locked_versions():
    for name, (version, _, marker) in locked(RENDER_CORE / "requirements.lock").items():
        if not windows_only(marker):
            assert importlib.metadata.version(name) == version, name
```

`REGEN_COMMAND` is the exact command of Step 3. Names are normalised (PEP 503: lower case, runs of `-_.` become `-`).

- [ ] **Step 2: Run them.** `render-core/.venv/bin/pytest -q -p no:cacheprovider render-core/tests/test_lock.py`. Expected: they fail, because `requirements.txt` and `requirements.lock` do not exist.

- [ ] **Step 3: Rename the pins and write the lock.** Run from the repo root:

```bash
uv pip compile --universal --generate-hashes --python-version 3.13 \
  --custom-compile-command "uv pip compile --universal --generate-hashes --python-version 3.13 render-core/requirements.txt -o render-core/requirements.lock" \
  render-core/requirements.txt -o render-core/requirements.lock
```

- [ ] **Step 4: Change `install_windows.sh`** to `uv pip install … --require-hashes --only-binary :all: -r "$here/requirements.lock"` (the `sed` pin swap goes). Remove `--luxcore` from its options and its help (§5.2). Its file checks name `requirements.lock`.

- [ ] **Step 5: Rebuild the worktree's venv from the lock.**

```bash
rm -rf render-core/.venv && uv venv --python 3.13 render-core/.venv \
 && uv pip install --python render-core/.venv/bin/python --require-hashes --only-binary :all: -r render-core/requirements.lock \
 && uv pip install --python render-core/.venv/bin/python --no-deps -e render-core \
 && uv pip install --python render-core/.venv/bin/python pytest
```

- [ ] **Step 6: Run the tests and the suite.** `render-core/.venv/bin/pytest -q -p no:cacheprovider render-core/tests plugin/tools`. Expected: all pass, apart from the known flakes.

- [ ] **Step 7: Check the install script still installs.** `render-core/tools/install_windows.sh --target '%LOCALAPPDATA%\Sunroom test\lock-check' --no-prewarm` → it prints the `python.exe` path and the smoke tests pass. Then delete that folder.

- [ ] **Step 8: Commit.**

```bash
git add render-core/requirements.txt render-core/requirements.lock render-core/pyproject.toml render-core/tools/install_windows.sh render-core/tests/test_lock.py
git commit -m "BL-033: one lock with hashes for both platforms; the test venv and the Windows install take it; --luxcore removed (UC-23)"
```

### Task 6: The kernel cache out of `%TEMP%` on Windows, and renderer 0.14.0

**Files:**
- Create: `render-core/sunroom_render/kernel_cache.py`
- Modify: `render-core/sunroom_render/__main__.py` (place the cache before any import that loads pyluxcore; print the startup line)
- Modify: `render-core/sunroom_render/engine.py` (a `kernel cache: <folder>` line at the top of each job's `renderer.log`, beside the `tunables overrides:` line, around `engine.py:557`)
- Modify: `render-core/sunroom_render/__init__.py`, `render-core/pyproject.toml` (version 0.14.0)
- Modify: `docs/protocol-v1.md` §9 (`SUNROOM_KERNEL_CACHE` beside the other environment switches)
- Create: `render-core/tests/test_kernel_cache.py`

**Interfaces:**
- Produces, in `sunroom_render.kernel_cache` (it imports nothing that loads `pyluxcore`):

```python
ENV = "SUNROOM_KERNEL_CACHE"

@dataclass(frozen=True)
class KernelCache:
    folder: str        # the folder that holds LuxCore's `luxcorerender.org` cache folder for this process
    placed: bool       # True when place() set TMP and TEMP to `folder`
    note: str | None   # why it was not placed (Windows), else None

def wanted(argv: list[str]) -> bool                      # False only for the `fingerprint` command
def place(environ: MutableMapping[str, str] = os.environ, platform: str = sys.platform) -> KernelCache
def current() -> KernelCache                             # the last place() result; before any, what place() would report without changing anything
def startup_line(cache: KernelCache, version: str) -> str
```

- `folder` and `place()`:
  - Windows: `environ[ENV]` when set, else `Path(environ["LOCALAPPDATA"]) / "Sunroom" / "cache" / "luxcore"`. The folder is created with its parents and must pass a write test: create and delete a file `.sunroom-write-test`.
  - On Windows, when there is no `LOCALAPPDATA`, or the folder cannot be made or written, `TMP`/`TEMP` stay as they were, `placed` is false, `note` names the reason, and `folder` is `environ.get("TEMP", "")`.
  - Linux: nothing changes; `folder` is `Path(environ["HOME"]) / ".config"`, `placed` false, `note` None.
- `startup_line` gives `sunroom_render <version>: kernel cache <folder>`, plus `; not placed: <note>` when there is a note.
- In `__main__.py`, at module level, before the first import of any `sunroom_render` module that imports `pyluxcore` (today `devices`, `protocol`, `engine`, `scene_cache` and `scene_loader`): `if __name__ == "__main__" and kernel_cache.wanted(sys.argv[1:]): print(kernel_cache.startup_line(kernel_cache.place(), __version__), file=sys.stderr, flush=True)`. The plugin already writes the renderer's stderr into `renderer-stderr.log`.

- [ ] **Step 1: Write the failing tests** in `render-core/tests/test_kernel_cache.py`. They run on Linux with `platform="win32"`, a dict for `environ`, and `tmp_path` folders whose names have spaces and non-ASCII letters:

```python
def test_AC_04_3_windows_points_tmp_and_temp_at_the_sunroom_cache(tmp_path):
    local = tmp_path / "Local é Ω"
    env = {"LOCALAPPDATA": str(local), "TEMP": "T", "TMP": "T"}
    cache = kernel_cache.place(env, platform="win32")
    want = local / "Sunroom" / "cache" / "luxcore"
    assert env["TMP"] == env["TEMP"] == cache.folder == str(want) and cache.placed and cache.note is None
    assert want.is_dir() and not (want / ".sunroom-write-test").exists()

def test_the_override_variable_wins(tmp_path): ...            # ENV set → TMP == TEMP == ENV's folder, created
def test_without_localappdata_nothing_changes(tmp_path): ...  # env == before, placed False, "LOCALAPPDATA" in note
def test_a_folder_that_cannot_be_made_is_not_used(tmp_path): ...   # a file where the folder would go
def test_an_unwritable_cache_folder_is_not_used(tmp_path): ...     # existing folder chmod 0o500 → env unchanged, note says so (skip as root)
def test_linux_leaves_the_environment_alone(tmp_path): ...    # env == before, folder == HOME/.config, placed False
def test_fingerprint_is_not_placed():
    assert not kernel_cache.wanted(["fingerprint", "x.json"])
    assert kernel_cache.wanted([]) and kernel_cache.wanted(["render", "x.json"]) and kernel_cache.wanted(["prewarm"])

def test_kernel_cache_imports_no_pyluxcore():   # subprocess: python -c "import sys, sunroom_render.kernel_cache; assert 'pyluxcore' not in sys.modules"
def test_main_places_the_cache_before_any_pyluxcore_import():
    # ast of __main__.py: the statement holding kernel_cache.place() comes before the first import of any
    # sunroom_render module whose source contains "import pyluxcore" (found by scanning the package, not a fixed list)
def test_startup_line_names_the_folder_and_why_not():
    assert kernel_cache.startup_line(KernelCache("C:/c", True, None), "0.14.0") == "sunroom_render 0.14.0: kernel cache C:/c"
    assert kernel_cache.startup_line(KernelCache("C:/t", False, "no LOCALAPPDATA"), "0.14.0").endswith("; not placed: no LOCALAPPDATA")
def test_the_renderer_says_its_cache_on_stderr_at_start():   # subprocess: python -m sunroom_render with {"type": "bye"} → stderr has "kernel cache "
def test_renderer_log_names_the_kernel_cache(tmp_path):       # a tiny CPU render of the fixture (as test_engine's CPU tests do) → renderer.log has "kernel cache: "
```

- [ ] **Step 2: Run them.** `render-core/.venv/bin/pytest -q -p no:cacheprovider render-core/tests/test_kernel_cache.py`. Expected: they fail, because there is no module `sunroom_render.kernel_cache`.
- [ ] **Step 3: Implement `kernel_cache.py`, the `__main__.py` placement and the `renderer.log` line.** The log line reads `kernel_cache.current()`. Then set the version to 0.14.0 in `__init__.py` and `pyproject.toml`.
- [ ] **Step 4: Run the new tests and the suite.** `render-core/.venv/bin/pytest -q -p no:cacheprovider render-core/tests plugin/tools` and `python3 plugin/tools/settings_ledger.py`. Expected: all pass (`test_protocol` checks that `__version__` equals `pyproject.toml`), and the ledger prints nothing.
- [ ] **Step 5: Update `docs/protocol-v1.md` §9.** Add a bullet for `SUNROOM_KERNEL_CACHE` (Windows only: the folder LuxCore's kernel cache goes to, for tools and tests; the default `%LOCALAPPDATA%\Sunroom\cache\luxcore`; the fallback to `%TEMP%` and its stderr line). Say that the startup line and `renderer.log` name the folder. There is no protocol change.
- [ ] **Step 6: Commit.**

```bash
git add render-core/sunroom_render/kernel_cache.py render-core/sunroom_render/__main__.py render-core/sunroom_render/engine.py render-core/sunroom_render/__init__.py render-core/pyproject.toml render-core/tests/test_kernel_cache.py docs/protocol-v1.md
git commit -m "Renderer 0.14.0: on Windows LuxCore's kernel cache goes to %LOCALAPPDATA%\\Sunroom\\cache\\luxcore (SUNROOM_KERNEL_CACHE), placed before pyluxcore loads (AC-04-3, BL-033)"
```

### Task 7: The `prewarm` command

**Files:**
- Create: `render-core/sunroom_render/prewarm.py`
- Create (**only if S3 failed**): `render-core/sunroom_render/prewarm_scene.py`
- Modify: `render-core/sunroom_render/__main__.py` (subcommand `prewarm`, no arguments, its lines on `protocol_stdout()`)
- Modify: `config/tunables.json` (`checks.prewarmedFirstFrameGapMax_s`: 5) and `config/settings-ledger.json` (the `checks` record's `value` gains it)
- Modify: `render-core/tools/install_windows.sh` (its pre-warm runs `"$dir/python/python.exe" -X utf8 -m sunroom_render prewarm`, logs each line to stderr, stays non-fatal; stdout is still only the `python.exe` path)
- Delete: `render-core/tools/prewarm_gpu.py`
- Modify: `docs/protocol-v1.md` (one paragraph on `prewarm` near the CLI commands: its lines, its exit codes, and that it is not a protocol message)
- Create: `render-core/tests/test_prewarm.py`

**Interfaces:**
- Consumes: `kernel_cache.current()` (Task 6), `devices.probe()`, and S3's and S4's results (Task 3).
- Produces, in `sunroom_render.prewarm`:

```python
def run(emit: Callable[[dict], None], *, probe: Callable[[], Probe] = devices.probe,
        has_cached: Callable[[], bool] | None = None,
        fill: Callable[[Callable[[int, int], None]], None] | None = None,
        clock: Callable[[], float] = time.monotonic) -> int
```

The exit code is 0 or 1. `None` means the real implementation:
- `has_cached` is `RenderConfig.HasCachedKernels()` over a one-triangle scene with the renderer's own GPU job properties at Draft. Factor the properties out of `RenderJob._settings` so both use one source.
- `fill(on_step)` is S3's winner. Either `pyluxcore.KernelCacheFill(props)` with S3's properties, turning LuxCore log lines that match S3's step pattern into `on_step(step, count)` (when S3 found no such lines, there are no step lines), or `prewarm_scene` rendered on the GPU at Draft.

The lines, in order:
1. `{"type": "prewarm", "phase": "checking"}`, before the probe.
2. If there is no CUDA GPU: `{"type": "prewarmed", "gpu": false, "notes": probe.notes}`, exit 0.
3. If `has_cached()`: `{"type": "prewarmed", "gpu": true, "cold": false, "seconds": …, "device": …, "luxcore": …, "kernelCache": …}`, exit 0.
4. Otherwise `{"type": "prewarm", "phase": "compiling"}`, then any number of `{"type": "prewarm", "phase": "compiling", "step": s, "count": n}`, then `fill()`, then `has_cached()` must be true, then the same `prewarmed` with `"cold": true`, exit 0.
5. Any exception, or still not cached after the fill: `{"type": "error", "code": "prewarm-failed", "message": "<type>: <text>"}`, exit 1.

`seconds` is rounded to 0.1 and counts from just after `checking`. `kernelCache` is `kernel_cache.current().folder`.

- **If S4 failed on Windows:** before `fill()`, `run` writes `<kernelCache>/prewarm-in-progress` and removes it afterwards. Any renderer start on Windows that finds it (in `kernel_cache.place()`, Task 6's module) deletes that folder's `luxcorerender.org` and the marker before LuxCore loads. Add tests for both halves in `test_kernel_cache.py`.
- **If S3 failed:** `prewarm_scene.make_package(folder: Path) -> Path` writes a package that `contract.read_package` accepts. It holds matte, glossy, textured, glass, a mirror, a point light, glowing lamp glass, a ceiling light, sun and sky picture, and one camera type at a time (`perspective`, thin lens, `environment`). `fill` renders it once per camera at Draft on the GPU in a temporary folder and deletes it. `render-core/tests/fixturegen.py` shows how to write the GLB, but none of its code is imported. Test it with `test_prewarm_scene_renders_on_the_cpu` (each camera, 32 × 24, `done`).

- [ ] **Step 1: Write the failing tests** in `render-core/tests/test_prewarm.py`, with fakes for `probe`, `has_cached`, `fill` and `clock`:

```python
def test_without_a_gpu_it_says_so_and_exits_0():
    lines = []
    assert prewarm.run(lines.append, probe=lambda: no_gpu_probe(notes=["no CUDA device"])) == 0
    assert lines == [{"type": "prewarm", "phase": "checking"},
                     {"type": "prewarmed", "gpu": False, "notes": ["no CUDA device"]}]

def test_cached_kernels_mean_warm_and_nothing_compiled():      # no "compiling" line, fill never called, cold False
def test_AC_04_3_a_cold_cache_compiles_and_reports_cold_with_its_time():
    lines, steps = [], iter([False, True])
    code = prewarm.run(lines.append, probe=gpu_probe("RTX"), has_cached=lambda: next(steps),
                       fill=lambda on_step: (on_step(1, 2), on_step(2, 2)), clock=iter([10.0, 128.2]).__next__)
    assert code == 0
    assert [(l["type"], l.get("phase"), l.get("step")) for l in lines] == [
        ("prewarm", "checking", None), ("prewarm", "compiling", None),
        ("prewarm", "compiling", 1), ("prewarm", "compiling", 2), ("prewarmed", None, None)]
    assert lines[-1]["cold"] is True and lines[-1]["seconds"] == 118.2 and lines[-1]["device"] == "RTX"
def test_a_fill_that_raises_is_prewarm_failed_and_exits_1():
def test_still_not_cached_after_the_fill_is_prewarm_failed():
def test_the_command_prints_json_lines_only(tmp_path):        # subprocess `python -m sunroom_render prewarm`: every stdout line parses, the last is prewarmed or error
@pytest.mark.gpu
def test_prewarm_on_the_gpu_ends_warm_when_run_twice():       # subprocess twice: the second line's "cold" is False
```

- [ ] **Step 2: Run them.** `render-core/.venv/bin/pytest -q -p no:cacheprovider render-core/tests/test_prewarm.py`. Expected: they fail, because there is no module `sunroom_render.prewarm`.
- [ ] **Step 3: Implement `prewarm.run`, the real `has_cached` and `fill`, and the subcommand.** Add S4's marker and `prewarm_scene` only if Task 3 says so. Then add the tunable and its ledger value, switch `install_windows.sh` to the command, and delete `prewarm_gpu.py`.
- [ ] **Step 4: Run the tests and the checks.**
  - `render-core/.venv/bin/pytest -q -p no:cacheprovider render-core/tests plugin/tools`
  - `python3 plugin/tools/settings_ledger.py` (prints nothing)
  - `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew test checkSettingsLedger` (`ExportConfigTest` reads every tunable)
  - `grep -rn prewarm_gpu --include=*.py --include=*.sh --include=*.md . | grep -v "docs/superpowers\|phase[123]-log\|docs/audit"` (prints nothing)

  Expected: all pass.
- [ ] **Step 5: Try it on the GPU in WSL.** Run the command once with `HOME` at a new empty folder: `cold` true. Run it again: `cold` false. Note the seconds for the log.
- [ ] **Step 6: Commit.**

```bash
git add render-core/sunroom_render/prewarm.py render-core/sunroom_render/__main__.py config/tunables.json config/settings-ledger.json render-core/tools/install_windows.sh render-core/tests/test_prewarm.py docs/protocol-v1.md
git rm render-core/tools/prewarm_gpu.py
git commit -m "Renderer prewarm command: fills LuxCore's kernel cache, says checking/compiling/prewarmed; the install uses it; prewarm_gpu.py removed (AC-04-3, BL-033)"
```

(Add `prewarm_scene.py` and its test to the commit if they were made.)

### Task 8: The deterministic zip writer, the manifest and the build's refusals

**Files:**
- Create: `render-core/tools/build_zips.py` (this task: the writer and the checks; Task 9 adds staging and the command)
- Create: `render-core/tests/test_build_zips.py`

**Interfaces:**
- Produces, in `render-core/tools/build_zips.py` (standard library only; tests import it by path, as the other `render-core/tests` do for tools):

```python
class BuildError(Exception): ...

@dataclass(frozen=True)
class ZipFacts:
    size: int; sha256: str; unpacked_size: int; files: int; longest_entry: str

ZIP_EPOCH = 315532800          # 1980-01-01 00:00:00 UTC, the zip format's first date
MAX_ENTRY_CHARS = 187          # 260 - 1 - len("C:\\Users\\") - 40 (a user name) - len("\\AppData\\Local\\Sunroom\\")
DEFLATE_LEVEL = 9

def write_zip(stage: Path, out: Path, *, source_date: int, executables: frozenset[str]) -> ZipFacts
def manifest(renderer: str, luxcore: str, commit: str, min_driver: dict, zips: list[dict]) -> dict
def source_date(repo: Path) -> int                                   # git log -1 --format=%ct
def commit_of(repo: Path, watched: list[str], dev: bool) -> str      # "<40 hex>" or "<40 hex>+dirty"
def check_versions(render_core: Path) -> str                         # the version, or BuildError
```

How each behaves:
- `write_zip` zips every regular file under `stage` (which holds `renderer/…`):
  - entries in sorted order with `/` separators; no directory entries;
  - `date_time` = `time.gmtime(max(source_date, ZIP_EPOCH))[:6]`;
  - `create_system` 3; `external_attr` = (0o100755 for paths in `executables`, else 0o100644) << 16;
  - `ZIP_DEFLATED` at `DEFLATE_LEVEL`; an empty `extra`.
  - It raises `BuildError` for a symbolic link, a `__pycache__` path, an entry outside `renderer/`, or an entry longer than `MAX_ENTRY_CHARS` (naming the entry).
- `commit_of` uses `git status --porcelain -- <watched>`, untracked files included. A dirty result without `dev` raises `BuildError` listing the files. With `dev`, the commit is `<hash>+dirty` only when the checkout is dirty.
- `watched` is `render-core/sunroom_render`, `config/thresholds.json`, `config/tunables.json`, `render-core/requirements.txt`, `render-core/requirements.lock`, `render-core/pyproject.toml` and `render-core/tools/build_zips.py`.
- `check_versions` compares `sunroom_render/__init__.py`'s `__version__` with `pyproject.toml`'s `version`, reading both as text, never importing.
- `manifest` gives exactly §5.1's shape: `manifest` 1, `renderer`, `luxcore`, `commit`, `minDriver`, `zips` (each with `platform`, `file`, `size`, `sha256`, `unpackedSize`, `files`, `python`, `executables`, and `glibc` for Linux).

- [ ] **Step 1: Write the failing tests** in `render-core/tests/test_build_zips.py`:

```python
def test_UC_23_the_zip_is_byte_identical_sorted_dated_and_moded(tmp_path):
    stage = make_stage(tmp_path / "s", {"renderer/b.txt": b"b", "renderer/a/x.py": b"x", "renderer/sunroom-render": b"#!/bin/sh\n"})
    exe = frozenset({"renderer/sunroom-render"})
    one = build_zips.write_zip(stage, tmp_path / "1.zip", source_date=1766700000, executables=exe)
    os.utime(stage / "renderer" / "b.txt", (0, 0))
    two = build_zips.write_zip(stage, tmp_path / "2.zip", source_date=1766700000, executables=exe)
    assert one.sha256 == two.sha256 == hashlib.sha256((tmp_path / "1.zip").read_bytes()).hexdigest()
    infos = zipfile.ZipFile(tmp_path / "1.zip").infolist()
    assert [i.filename for i in infos] == ["renderer/a/x.py", "renderer/b.txt", "renderer/sunroom-render"]
    assert all(i.date_time == time.gmtime(1766700000)[:6] and i.extra == b"" and i.create_system == 3 for i in infos)
    assert [i.external_attr >> 16 for i in infos] == [0o100644, 0o100644, 0o100755]
    assert (one.files, one.unpacked_size, one.size) == (3, 12, (tmp_path / "1.zip").stat().st_size)

def test_a_date_before_1980_is_clamped(tmp_path):                 # source_date 0 → (1980, 1, 1, 0, 0, 0)
def test_a_symlink_or_pycache_in_the_stage_is_refused(tmp_path):  # BuildError for each
def test_an_entry_outside_renderer_is_refused(tmp_path):
def test_an_entry_too_long_for_windows_is_refused(tmp_path):      # 188 characters → BuildError naming it; 187 → fine, longest_entry == it
def test_UC_23_the_manifest_has_the_designs_shape():              # keys and types as §5.1, zips in the order given
def test_UC_23_a_dirty_checkout_is_refused_unless_dev(tmp_path):  # tmp git repo: clean → 40 hex; a modified watched file → BuildError naming it;
                                                                  # the same with dev → "<hex>+dirty"; an untracked file in a watched folder → dirty;
                                                                  # a change outside the watched paths → clean
def test_UC_23_versions_must_agree(tmp_path):                     # __version__ "0.14.0" vs pyproject "0.13.0" → BuildError
```

- [ ] **Step 2: Run them.** `render-core/.venv/bin/pytest -q -p no:cacheprovider render-core/tests/test_build_zips.py`. Expected: they fail, because there is no `build_zips.py`.
- [ ] **Step 3: Implement the writer, `manifest`, `source_date`, `commit_of` and `check_versions`** in `render-core/tools/build_zips.py`.
- [ ] **Step 4: Run them again.** Expected: all pass.
- [ ] **Step 5: Commit.**

```bash
git add render-core/tools/build_zips.py render-core/tests/test_build_zips.py
git commit -m "Renderer zips: a deterministic zip writer, the manifest, and the build's refusals of a dirty checkout and mismatched versions (UC-23, BL-033)"
```

### Task 9: Staging both platforms and the build command; two builds give the same bytes (check 2)

**Files:**
- Modify: `render-core/tools/build_zips.py` (fetch, staging, the leave-out list, symlinks, launchers, `build-info.json`, the lock check, `main`)
- Modify: `render-core/tests/test_build_zips.py`
- Modify: `.gitignore` (`render-core/dist/`)

**Interfaces:**
- Consumes: `requirements.lock` (Task 5), S7's `minDriver` (Task 2), and the writer (Task 8).
- Produces the command, run in WSL:

```
render-core/.venv/bin/python render-core/tools/build_zips.py [--platform windows|linux|all] [--dev] [--out DIR]
```

  - The default is `--platform all` and `--out render-core/dist/<version>/`. The folder is replaced only after every asked zip is made.
  - It prints the manifest's path on stdout; progress (the longest entry included) goes to stderr.
  - Exit codes: 0 done; 1 on a `BuildError` (its message on stderr).
  - `install_windows.sh` (Task 10) calls it with `--platform windows --dev`.
- Produces these functions:

```python
@dataclass(frozen=True)
class Pinned:
    url: str; sha256: str; version: str

PYTHONS: dict[str, Pinned]   # "windows-x64", "linux-x86_64": the two archives of Global Constraints, version "3.13.17"
MIN_DRIVER: dict             # from Task 2: {"windows": ..., "linux": ..., "verified": False, "sources": [...]}
GLIBC = "2.28"               # pyluxcore's manylinux_2_28 wheel

def fetch(pinned: Pinned, cache: Path, download: Callable[[str, Path], None]) -> Path
def stage(platform: str, work: Path, repo: Path, commit: str, date: int) -> tuple[Path, frozenset[str]]   # stage root, executables
def leave_out(python_root: Path, site: Path, platform: str) -> list[str]
def replace_symlinks(root: Path) -> list[str]
def installed_dists(site: Path) -> dict[str, str]
def check_locked(site: Path, lock: Path) -> None
```

How each behaves:
- `fetch` uses the cached file when its SHA-256 matches. Otherwise it downloads to a `.part` file, checks it, and moves it into place. When the fresh download also mismatches, it raises `BuildError` naming the URL and both hashes.
- `stage` builds `renderer/` in `work` for the platform (§5.1 layout):
  - Windows: unzip the embeddable Python into `renderer/python/` and append `Lib\site-packages` and `import site` (CRLF) to `python313._pth`, as `install_windows.sh` does today.
  - Linux: unpack the archive's `python/` into `renderer/python/` (`tarfile`, `filter="data"`).
  - Then `uv pip install --python-platform <x86_64-pc-windows-msvc | x86_64-unknown-linux-gnu> --python-version 3.13 --target <site> --require-hashes --only-binary :all: --link-mode copy -r render-core/requirements.lock`. `<site>` is `renderer/python/Lib/site-packages` on Windows and `renderer/python/lib/python3.13/site-packages` on Linux.
  - Copy in the files git tracks under `render-core/sunroom_render/` (`git ls-files`), so an untracked or ignored file never ships, and copy `config/thresholds.json` and `config/tunables.json` into its `data/`.
  - Write the launcher (Global Constraints) and `renderer/build-info.json`: `renderer`, `platform`, `commit`, `sourceDate`, `luxcore`, `python`, `lockSha256`, `tools` {`uv`, `buildPython`, `zlib`}. Write it with sorted keys, indent 2 and a final newline, and no build time.
  - Apply `leave_out`, then `replace_symlinks`, then `check_locked`.
  - Return the executables: none on Windows; `renderer/python/bin/python3` and `renderer/sunroom-render` on Linux.
- `leave_out` removes, and returns, exactly these:
  - Both platforms: every `__pycache__/`; `pyluxcoretest/` (first raise `BuildError` if any `.py` under `pyluxcore/` mentions `pyluxcoretest`); the console-script launchers uv writes into the target (its `bin/` or `Scripts/` folder inside site-packages).
  - Linux, under `python/`: `lib/python3.13/test/`, `idlelib/`, `tkinter/`, `turtledemo/`, `ensurepip/`, `lib/python3.13/lib-dynload/_tkinter*.so`, and the Tcl/Tk files the archive holds (`lib/libtcl*`, `lib/libtk*`, `lib/tcl*/`, `lib/tk*/`, and the `itcl*`/`thread*` Tcl packages beside them, found by listing the archive).
  - Every rule carries a one-line comment with its reason (§5.1).
- `replace_symlinks` makes `bin/python3` a copy of its target. For a library a binary needs by name (its `DT_NEEDED`, e.g. `libpython3.13.so.1.0`), it copies the target under that name. Every other link is dropped. No symbolic link remains.
- `check_locked` raises `BuildError` when a distribution in site-packages (from `*.dist-info/METADATA` `Name`/`Version`) is missing from the lock or has another version.

- [ ] **Step 1: Write the failing tests** (no network: `download` is a fake that writes given bytes):

```python
def test_fetch_uses_a_good_cached_file_without_downloading(tmp_path):
def test_fetch_replaces_a_corrupt_cached_file(tmp_path):            # cached bytes with a wrong hash → downloaded again, now correct
def test_fetch_refuses_a_download_that_does_not_match(tmp_path):    # BuildError naming the URL and both hashes; no file left at the cache path
def test_UC_23_the_leave_out_list_is_removed(tmp_path):             # a fake Linux tree holding each listed name plus os.py and a numpy file → exactly the listed ones gone
def test_pyluxcoretest_is_kept_out_only_when_nothing_imports_it(tmp_path):
def test_symlinks_become_copies_or_go(tmp_path):                    # bin/python3 -> python3.13 becomes a file of the same bytes; an unused link is gone; none left
def test_UC_23_every_installed_package_is_in_the_lock(tmp_path):    # a fake dist-info not in the lock → BuildError naming it; a version mismatch → BuildError
def test_the_launchers_are_exact():                                 # the two strings of Global Constraints, byte for byte
def test_build_info_has_no_time_and_sorted_keys(tmp_path):
```

- [ ] **Step 2: Run them.** Expected: they fail on the missing functions.
- [ ] **Step 3: Implement the functions and `main`.** Add `render-core/dist/` to `.gitignore`. `MIN_DRIVER` carries Task 2's figures and sources.
- [ ] **Step 4: Run the tests.** `render-core/.venv/bin/pytest -q -p no:cacheprovider render-core/tests/test_build_zips.py`. Expected: all pass.
- [ ] **Step 5: Commit the code** (the clean build in Step 6 needs a clean checkout).

```bash
git add render-core/tools/build_zips.py render-core/tests/test_build_zips.py .gitignore
git commit -m "Renderer zips: stage Windows and Linux from pinned Pythons and the lock, the leave-out list, no symlinks, build-info, the build command (UC-23, BL-033)"
```

- [ ] **Step 6: Check 2, byte-identical builds.** From the clean checkout, `time render-core/.venv/bin/python render-core/tools/build_zips.py`, then copy the two SHA-256s from the manifest. Build again. Expected: both zips have the same SHA-256 as before, and the manifest is the same file. Also run `sha256sum` and `stat -c %s` on each zip: they must equal its manifest entry's `sha256` and `size` (check 1's "the manifest matches the zips", on the real files). Record in `docs/phase3-log.md` ("### Check 2"): the zips' sizes, their unpacked sizes and file counts, the longest entry, the build times (first build with downloads, second from the cache), and uv's and zlib's versions.
- [ ] **Step 7: Commit the log.**

```bash
git add docs/phase3-log.md
git commit -m "P3-4 check 2: two builds of one commit give byte-identical zips"
```

### Task 10: The Windows install from the zip, `m3_check.py --cold` on the new cache, checks 4 and 6

**Files:**
- Modify: `render-core/tools/install_windows.sh`
- Modify: `plugin/tools/m3_check.py` (the `--cold` part), `plugin/tools/test_m3_check.py`
- Modify: `docs/phase3-log.md` ("### Check 4", "### Check 6")

**Interfaces:**
- Consumes: `build_zips.py` (Task 9), `prewarm` (Task 7), `SUNROOM_KERNEL_CACHE` (Task 6).
- Produces: `install_windows.sh [--target DIR] [--no-prewarm] [--zip FILE]`. Without `--zip` it first runs `render-core/.venv/bin/python render-core/tools/build_zips.py --platform windows --dev`. Then it:
  - checks the zip's SHA-256 against the manifest beside it;
  - writes `.sunroom-staging` into `DIR.new` first;
  - unpacks the zip's `renderer/` contents into `DIR.new`;
  - runs today's two smoke tests (imports; `hello`, and exit 0 on `bye`);
  - swaps `DIR.new` into `DIR` (keeping `DIR.old` until the swap succeeds);
  - pre-warms with `prewarm`.

  Its stdout is unchanged: only the Windows path of `python.exe`. Every safety rule of today's script stays (refuse while a program runs from the install, only ever delete a marked folder, nothing deleted until the new install is in place). Per S6, the `hello` smoke test starts `python.exe` directly if `cmd.exe` cannot take the non-ASCII path.
- `m3_check.py --cold` sets new empty folders for each variable in `CACHE_VARIABLES = {"SUNROOM_KERNEL_CACHE": "luxcore é Ω", "OPTIX_CACHE_PATH": "optix", "CUDA_CACHE_PATH": "cuda", "TEMP": "temp", "TMP": "temp"}`. It lists the user's `%LOCALAPPDATA%\Sunroom\cache\luxcore` and `%TEMP%\luxcorerender.org` before and after; a change is a problem. Its old check, "LuxCore wrote no cache under the empty TEMP", becomes two problems: no `luxcorerender.org` under the `SUNROOM_KERNEL_CACHE` folder, and any `luxcorerender.org` under the empty `TEMP`.

- [ ] **Step 1: Write the failing tests** in `plugin/tools/test_m3_check.py`, on recorded folder listings, as its other tests do:
  - `test_AC_04_3_cold_points_the_kernel_cache_variable_at_a_non_ascii_folder` (the variables `cold_check` passes include `SUNROOM_KERNEL_CACHE`, whose folder name has non-ASCII letters);
  - `test_AC_04_3_a_cache_under_temp_is_a_problem`;
  - `test_AC_04_3_no_cache_under_the_kernel_cache_folder_is_a_problem`;
  - `test_AC_04_3_a_changed_sunroom_cache_is_a_problem`.
- [ ] **Step 2: Run them.** `render-core/.venv/bin/pytest -q -p no:cacheprovider plugin/tools/test_m3_check.py`. Expected: the new tests fail.
- [ ] **Step 3: Implement the `m3_check.py` changes and the `install_windows.sh` changes.**
- [ ] **Step 4: Run them again.** Expected: all pass.
- [ ] **Step 5: Commit.**

```bash
git add render-core/tools/install_windows.sh plugin/tools/m3_check.py plugin/tools/test_m3_check.py
git commit -m "install_windows.sh installs by unpacking the Windows zip (--zip), pre-warms with the prewarm command; m3_check --cold empties the Sunroom kernel cache (AC-04-3)"
```

- [ ] **Step 6: Check 4 (Windows; `nvidia-smi` first, close SH3D):**
  1. `render-core/tools/install_windows.sh` into the default folder. Expected: the `python.exe` path; `prewarmed` in its stderr.
  2. `render-core/.venv/bin/python render-core/tools/win_e2e.py`. Expected: exit 0.
  3. `.venv/bin/python plugin/tools/m3_check.py --cold` (about 20 min). Expected: exit 0, the cold run within TH-03, then warm, and the user's caches unchanged.
  4. `hello` from the installed `python.exe` with junk `PYTHONPATH=C:\junk` and `PYTHONHOME=C:\junk` passed through `WSLENV`. Expected: `hello`, exit 0.
  5. `install_windows.sh --target '%LOCALAPPDATA%\Sunroom test\rendérer Ω' --zip render-core/dist/0.14.0/sunroom-renderer-0.14.0-windows-x64.zip`, then `win_e2e.py --install '<that folder>'`. Expected: exit 0.
  6. Delete `%LOCALAPPDATA%\Sunroom test\`, including S6's folder.
- [ ] **Step 7: Check 6 (Windows).**
  1. With the default install warm, render the fixture through the CLI with `TEMP`/`TMP` at a new empty folder (through `WSLENV`). Expected: no `preparing-gpu`, and no `luxcorerender.org` in that folder.
  2. Update: set both version strings to `0.14.0+update-test`, run `install_windows.sh` (its `--dev` build), render the fixture. Expected: `hello` says `0.14.0+update-test` and the render sends no `preparing-gpu`.
  3. Revert the version strings (`git checkout -- render-core/sunroom_render/__init__.py render-core/pyproject.toml`) and reinstall from a clean build: `build_zips.py`, then `install_windows.sh --zip …`. Expected: `hello` says 0.14.0.
- [ ] **Step 8: Record and commit** the figures of checks 4 and 6 (times, the cold run's `preparingGpuToFirstFrame_s`, exit codes).

```bash
git add docs/phase3-log.md
git commit -m "P3-4 checks 4 and 6: the Windows zip installed in the default and a non-ASCII folder; cold within TH-03; a Temp clean-up and an update start warm"
```

### Task 11: The coverage tool; check 5 (Windows) and check 3 (the Linux zip)

**Files:**
- Create: `render-core/tools/prewarm_coverage.py`
- Create: `render-core/tests/test_prewarm_coverage.py`
- Modify: `docs/phase3-log.md` ("### Check 3", "### Check 5")

**Interfaces:**
- Consumes: the coverage packages (Task 1), the installed renderer (Task 10), the Linux zip (Task 9), `checks.prewarmedFirstFrameGapMax_s` (Task 7) and TH-03.
- Produces the command:

```
render-core/.venv/bin/python render-core/tools/prewarm_coverage.py --platform windows|linux --renderer DIR --packages DIR --out FILE [--cases ID,...]
```

  - Windows: `DIR` is the install folder; the tool starts `python.exe -X utf8 -m sunroom_render` there directly. The new empty cache folders go under `%LOCALAPPDATA%\Sunroom\compare\p3-4-coverage\caches-<yyyyMMdd-HHmmss>\`: `SUNROOM_KERNEL_CACHE` (a non-ASCII name), `OPTIX_CACHE_PATH`, `CUDA_CACHE_PATH`, all passed through `WSLENV`.
  - Linux: `DIR` is an unpacked zip's `renderer/` folder; the tool starts `renderer/sunroom-render` with `env -i`: `HOME`, `OPTIX_CACHE_PATH` and `CUDA_CACHE_PATH` at new empty folders, `PATH=/usr/bin:/bin`, junk `PYTHONPATH`/`PYTHONHOME`, plus `LD_LIBRARY_PATH=/usr/lib/wsl/lib` only if S5 found WSL needs it.
  - The tool runs `prewarm` twice, then renders each case twice at `--device gpu --preset draft`, each render from its own copy of the package in a job folder.
  - It writes one JSON report: the two pre-warms' lines, and per case, per render: `phases`, `status`, `device`, `samples`, `firstSample_s`, `finalPngMax`. Plus `problems`. Exit 1 when `problems` is not empty. Cleans its cache folders afterwards.
  - `--cases` defaults to `COVERAGE_CASES = ("example7", "modern-flat", "tiny-flat-35m2", "alps-hotel", "example7-lamps-night", "example7-dof", "example7-panorama")`.

```python
def problems(report: dict, gap_max_s: float, th03_s: float) -> list[str]
```

It reports one line for each of:
- the first `prewarm` not ending `prewarmed` with `cold` true, or taking longer than `th03_s`;
- the second not `cold` false;
- a render not `done` on the GPU, with no samples, or black (`finalPngMax` 0);
- a first render with `preparing-gpu`;
- first `firstSample_s` minus second `firstSample_s` above `gap_max_s`.

- [ ] **Step 1: Write the failing tests** in `render-core/tests/test_prewarm_coverage.py`, on hand-made reports: `test_AC_04_3_a_clean_report_has_no_problems`; `test_a_slow_cold_prewarm_is_a_problem`; `test_a_second_prewarm_that_compiles_is_a_problem`; `test_BL_033_a_first_render_that_prepares_the_gpu_is_a_problem`; `test_BL_033_a_first_frame_gap_over_the_bar_is_a_problem` (5.01 s fails, 5.0 passes); `test_a_black_or_cpu_render_is_a_problem`.
- [ ] **Step 2: Run them.** Expected: they fail, because there is no module.
- [ ] **Step 3: Implement `prewarm_coverage.py`.**
- [ ] **Step 4: Run them again.** Expected: all pass. Then commit:

```bash
git add render-core/tools/prewarm_coverage.py render-core/tests/test_prewarm_coverage.py
git commit -m "prewarm_coverage.py: from empty caches, prewarm, then each coverage package's first frame against its second (BL-033, AC-04-3)"
```

- [ ] **Step 5: Check 3 (WSL GPU).**
  - Unpack the Linux zip with `unzip` into `~/.cache/sunroom-render/check3/zip é Ω test/`.
  - `hello` with the bare environment.
  - `prewarm_coverage.py --platform linux --renderer '<that>/renderer' --packages <coverage folder as a WSL path> --out <log folder>/check3.json`. Expected: exit 0.
  - **Review Focus 2:** unpack the zip again with Python's `zipfile.extractall` (which drops modes) into a second new folder, set executable only the manifest's `executables`, and run `hello`. Expected: `hello`.
  - Delete both folders.
- [ ] **Step 6: Check 5 (Windows GPU; `nvidia-smi` first).** `prewarm_coverage.py --platform windows --renderer '%LOCALAPPDATA%\Sunroom\renderer' --packages '%LOCALAPPDATA%\Sunroom\compare\p3-4-coverage' --out …/check5.json`. Expected: exit 0. If a case fails, add what that package has to the fill (S3's properties, or the built-in scene) in a fix commit to `prewarm.py`, reinstall, and run again.
- [ ] **Step 7: Record and commit.** Copy each report into `docs/audit/p3-4-spike/` (`check3.json`, `check5.json`). In the log, record per case the gap, the pre-warm's seconds, and cold versus warm.

```bash
git add docs/audit/p3-4-spike/check3.json docs/audit/p3-4-spike/check5.json docs/phase3-log.md
git commit -m "P3-4 checks 3 and 5: the Linux zip from a bare non-ASCII folder on WSL's GPU; one prewarm covers every coverage package on both platforms"
```

### Task 12: Nothing else changed (check 7)

**Files:**
- Modify: `docs/phase3-log.md` ("### Check 7")

- [ ] **Step 1: The Gradle build.** `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew build`. Expected: BUILD SUCCESSFUL.
- [ ] **Step 2: The golden renders.** `.venv/bin/python plugin/tools/m3_check.py --golden`. Expected: exit 0, every home `done`, `texturesReduced` null.
- [ ] **Step 3: GPU Photo.** `plugin/tools/windows_test.sh --select GpuPhotoWinTest`. Expected: exit 0.
- [ ] **Step 4: The scene's properties are unchanged.** Run `scene_props.py dump` with the unpacked **Linux zip's** Python (`<renderer>/python/bin/python3 render-core/tools/scene_props.py dump --out <coverage>/props-0.14.0/<id>.json --preset standard <package>`; without `-I`, so the script's own folder stays on its path) for the four golden ids. Then run `render-core/.venv/bin/python render-core/tools/scene_props.py diff <coverage>/props-0.13.0/<id>.json <coverage>/props-0.14.0/<id>.json` for each. Expected: exit 0 (no key differs except `<auto>` ids).
- [ ] **Step 5: Record and commit.**

```bash
git add docs/phase3-log.md
git commit -m "P3-4 check 7: Gradle build, golden renders, GpuPhotoWinTest and the scene properties unchanged on the 0.14.0 zip"
```

### Task 13: Records and the checkpoint

**Files:**
- Modify: `docs/decisions.md` (newest first, one row each, §7's list): the local byte-identical build; python-build-standalone 3.13.17+20261021; the universal lock and its command; the cache's place and `SUNROOM_KERNEL_CACHE`; `prewarm` and how it fills the cache (S3); the zip layout and the leave-out list; the oldest driver with its sources (S7); `--luxcore` dropped; S4's Stop rule; the test bar `checks.prewarmedFirstFrameGapMax_s`.
- Modify: `docs/phase3-log.md`: the P3-4 section's summary at its top (zip sizes, build time, S1 to S7, checks 2 to 7); "## Suhayb's checklist (P3-4)": open SH3D, GPU Photo… on any home, Render, and say whether the image or the speed looks any different from before (one multiple-choice verdict).
- Modify: `CLAUDE.md` Commands:
  - a new row "Build renderer zips" (the command, its options, `render-core/dist/<version>/`, byte-identical, about how long it takes);
  - "Install renderer on Windows" (0.14.0, from the zip, `--zip`, `--luxcore` gone, `prewarm`, the kernel cache in `%LOCALAPPDATA%\Sunroom\cache\luxcore`);
  - "Renderer tests" (the venv from the lock: Task 5 Step 5's commands; the new test files);
  - "M3 check" (`--cold`'s variables);
  - "Python tools" if it names `requirements-windows.txt`.

  Keep the edits short.
- Modify: `docs/backlog.html`, `docs/roadmap.html` (through `write_page_data`, `docs/tools/check_pages.py`).

- [ ] **Step 1: Write the records** above.
- [ ] **Step 2: Update the backlog.**
  - BL-033 becomes `done`, slot P3-4.
  - New items with priority, size and slot:
    - the renderer's safety net for a driver that is too old (§5.9, P2, S, phase 3, slot P3-5);
    - the dialog's size line at about 175 MB / 380 MB (P2, S, slot P3-5), if not already in BL-032;
    - S2's NVIDIA-cache cost, if it is over 10 s;
    - S4c's concurrency finding, if any;
    - anything else the tasks noted.
- [ ] **Step 3: Write the roadmap checkpoint** (CLAUDE.md Workflow rule 3):
  - P3-4 moves into `done`: `started` 2026-12-26, `merged` = the day, `origin` "roadmap plan", `commit` = the branch's last commit before the checkpoint commit.
  - P3-5 becomes `next`.
  - Re-estimate the target weeks.
  - Add a change-log line.
- [ ] **Step 4: Check the pages.** `python3 docs/tools/check_pages.py`. Expected: `pages: ok`.
- [ ] **Step 5: Run the whole suite one last time.** `render-core/.venv/bin/pytest -q -p no:cacheprovider render-core/tests plugin/tools`. Expected: all pass, apart from the known flakes.
- [ ] **Step 6: Commit.**

```bash
git add docs/decisions.md docs/phase3-log.md CLAUDE.md docs/backlog.html docs/roadmap.html
git commit -m "P3-4 checkpoint: renderer zips done (BL-033); P3-5 Renderer install next; records (roadmap plan)"
```

Then ask Suhayb about the merge (superpowers:finishing-a-development-branch). Do not push without his OK.
