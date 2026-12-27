# P3-5 Renderer install in GPU Photo Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Status:** approved by Suhayb ("Start the plan"), 27 Dec 2026. Execution: subagent-driven, branch `p3-5-renderer-install` in its own worktree, merge only on his OK.

**Goal:** GPU Photo installs its own pinned renderer. It checks the GPU before any download. A window of its own downloads (with resume) or takes a file, verifies, unpacks, smoke-tests, swaps and pre-warms the renderer. Both windows then render without an SH3D restart. Renderer 0.15.0 (`driver-too-old`, the driver record), plugin 0.8.0.

**Architecture:** A committed `plugin/renderer-pin.json`, written from the zip manifest by `render-core/tools/pin_renderer.py`, is packed into the `.sh3p`. A new package `sh3dgpu.install` holds the Swing-free parts: `RendererPin`, `Download`, `Unpacker`, `RendererSwap`, `RendererInstaller` with its `InstallSteps` seam, and `RendererSetup`, one per SH3D session. `sh3dgpu.sidecar` gains `Platform`, `GpuCheck` and `RendererLock`. `RendererCommand` and `RendererClient` learn to locate the renderer again and to end its process for a swap. A Swing-free `RendererReadiness` decides the states of §5.3 for both controllers. `InstallWindow` is the only new Swing class. The renderer adds one error code, one test switch and a driver record that forces a kernel fill after a driver change.

**Tech Stack:** Java 8 bytecode (`--release 8`, JDK 11 toolchain, Gradle on Temurin 21), JDK only (`HttpURLConnection`, `java.util.zip`, `MessageDigest`, `java.nio.file`, `com.sun.net.httpserver` in tests), JUnit 5; Python 3.13 and pyluxcore 2.10.1, pytest; bash.

**Spec:** `docs/superpowers/specs/2026-12-27-phase3-plan5-renderer-install-design.md` (approved 27 Dec 2026, commit `2aeb2f4`). Every section number below (§x) is the spec's. Executors read both.

## Before Task 1: the worktree

Branch `p3-5-renderer-install`, worktree `~/repos/sh3d/.claude/worktrees/p3-5-renderer-install` (`git worktree add -b p3-5-renderer-install .claude/worktrees/p3-5-renderer-install main`, then EnterWorktree by path). Symlink `vendor`, `.venv`, `golden/scenes`, `plugin/tools/gltf-validator/node_modules` and `golden/local-scenes.json` from the main checkout. Give it its **own** `render-core/.venv` from the lock (CLAUDE.md "Renderer tests", first line). Baseline before Task 1:
- `render-core/.venv/bin/pytest -q -p no:cacheprovider render-core/tests plugin/tools` passes, apart from the known flakes.
- `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew build` passes.

## Global Constraints

- Versions: renderer **0.15.0** (`render-core/pyproject.toml`, `sunroom_render.__version__`); plugin **0.8.0** (`plugin/build.gradle.kts`); `GpuPhotoController.MIN_RENDERER` **"0.15.0"**, equal to the pin's `renderer`. `plugin/tools/gate_check.py`: `MIN_RENDERER = "0.15.0"`, `PLUGIN_VERSION = "0.8.0"`.
- Release naming: tag `v0.8.0`. Zip URL `https://github.com/ksuhiyp/sunroom/releases/download/v0.8.0/<file>`. Release page `https://github.com/ksuhiyp/sunroom/releases/tag/v0.8.0`.
- Driver floors, from the manifest: `windows` 570.65, `linux` 570.26. Versions compare as dotted numbers (`RendererVersion.atLeast`): 570.124.06 ≥ 570.26, and 566.36 < 570.65.
- Test download address: system property `sunroom.rendererDownload`, else variable `SUNROOM_RENDERER_DOWNLOAD`. It replaces the folder part of each `url`. Plain `http` is allowed only for host `127.0.0.1` or `localhost`; everything else must be `https`, redirects included.
- Network: only the download the user clicks. No update check, no telemetry. User-Agent `Sunroom/<plugin version>`.
- Download: at most 5 redirects; connect timeout 30 s, read timeout 60 s. It sends `Range: bytes=N-` when a part is there: a 206 appends, a 200 starts again from 0.
- Space needed: the bytes still to download, plus `unpackedSize`, plus 100 MB (100 000 000 bytes). Sizes are shown in decimal MB, rounded: 167 387 804 bytes is "167 MB".
- Smoke test: `hello` with protocol 1 and the pinned version within 60 s, then `bye`. A refused rename is retried for up to 5 s. Pre-warm Stop: `destroy()`, then `destroyForcibly()` after 5 s.
- GPU check: `nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv,noheader,nounits` with `SupportFile.NVIDIA_SMI_TIMEOUT_MS` (10 s). On Windows `%SystemRoot%\System32\nvidia-smi.exe`, then `PATH`. On Linux `PATH`, then `/proc/driver/nvidia/version` for the driver alone.
- Linux launch: `<renderer>/python/bin/python3 -I -X utf8 -m sunroom_render`. Windows is unchanged: `python\python.exe -X utf8 -m sunroom_render`. The venv's `bin/python` stays, for developers.
- Files, all in the install root (`<Sunroom>`, or the test property of Task 7): `renderer`, `renderer.new`, `renderer.old`, `downloads/<file>.part`, `downloads/<file>`, `install.lock`, `renderer.lock`. The renderer's `driver.json` goes in the folder `SUNROOM_KERNEL_CACHE` names, else `<Sunroom>/cache/`.
- Renderer error `driver-too-old` (`message`, `driver` or null). It is matched on `CUDA_ERROR_UNSUPPORTED_PTX_VERSION` or `OPTIX_ERROR_UNSUPPORTED_ABI_VERSION` in the exception text. Test switch `SUNROOM_TEST_DRIVER_TOO_OLD=1`.
- CLAUDE.md rules 4, 7 and 9: Swing work on the event thread only; downloads, hashing, unpacking and processes off it. No admin rights; nothing written outside the install root (a test's own temp folders aside). No secrets and no personal paths in committed files. `vendor/` is untouched.
- **No test writes into the user's `%LOCALAPPDATA%\Sunroom\renderer`, kernel cache or `~/.config/luxcorerender.org`.** Each Windows and Linux test lists them before and after, and fails on any change. Never end a process the plan did not start.
- One GPU job at a time. Run `nvidia-smi` before every GPU step, because Suhayb may be playing a game; if another program uses the GPU, wait.
- Every new module-level number in `render-core/sunroom_render/` needs a `code:` record in `config/settings-ledger.json` (group 5, with a source).
- A test that proves a criterion carries its ID: `AC_04_2` (told before any download), `AC_23_2` (older renderer offered the install), `AC_04_3` ("Preparing the GPU…").
- Spike scripts and figures go in `docs/audit/p3-5-spike/`. Results go in `docs/phase3-log.md`, new section "## P3-5: renderer install". A surprise becomes a ruling (`R`-numbered, in `docs/decisions.md`). The spike has no stop points (§5.9).
- Subagents return their report (at most 40 lines) as their final message, never as a file.
- Models: sonnet for Tasks 1 to 11 and 13 to 16; opus for Task 12 (two controllers, many states) and the final whole-branch review.

## Review Focus

1. **A 206 whose `Content-Range` does not start at the part's length** (a proxy or CDN that ignores the offset). Expected: the bytes are not appended; the download starts again from 0 and still verifies. Test: Task 9, `a_206_from_the_wrong_offset_starts_again`.
2. **A complete, verified `<file>` already in `downloads`**, from a try whose swap failed. Expected: it is reused without a request. A file of the right name with a wrong hash is deleted and fetched again. Test: Task 11, `a_kept_verified_zip_is_used_without_downloading` and `a_kept_zip_with_a_wrong_hash_is_fetched_again`.
3. **A non-ASCII install root** (a Windows user name such as `Jöhn Ω`). Expected: download, unpack, swap, smoke test and pre-warm all work. Test: Task 11's end-to-end test runs in a root named `Sünroom Ω`; Task 14's test root is `sunroom-wintest\jöb Ω install`.
4. **`nvidia-smi` output with CRLF, padding or a second GPU, and a hello whose driver is null or not dotted numbers.** Expected: the first GPU is read, trimmed. An unreadable driver never blocks Render: the renderer's own `driver-too-old` is the net. Test: Task 6, `windows_crlf_and_padding_are_trimmed`; Task 12, `a_hello_driver_that_cannot_be_read_does_not_block`.
5. **SH3D quits in the middle of an install** (daemon threads die). Expected: the next open restores a lone `renderer.old`, and the next install deletes a leftover `renderer.new` and resumes the `.part`. Test: Task 10, `a_lone_old_is_restored_and_a_leftover_new_is_cleared`; Task 9, `a_cut_then_resume`.

---

### Task 1: Spike S1 to S5

**Files:**
- Create: `docs/audit/p3-5-spike/README.md` (each check, how to run it again)
- Create: `docs/audit/p3-5-spike/GithubReach.java`, `s2_swap.ps1` (or `.py` in the installed renderer's Python), `s5_forced_fill.py`
- Modify: `docs/phase3-log.md` (new section "## P3-5: renderer install", subsection "### Spike")

**Interfaces:**
- Produces, for Task 15: the SH3D 7.6.1 Linux bundle unpacked in `~/.local/opt/SweetHome3D-7.6.1/`, its SHA-256 and the path of its `java`.
- Produces, for Task 3: S5's verdict, `warms: true|false`.
- Produces, for Tasks 7 and 10: what the Linux launcher sets (S4) and whether Windows renames a folder under a running `python.exe` (S2).

- [ ] **Step 1: S1, reaching GitHub.** `GithubReach.java` (compiled `--release 8`, JDK only) fetches `https://github.com/astral-sh/python-build-standalone/releases/download/20261021/SHA256SUMS` with `Range: bytes=0-99` and User-Agent `Sunroom/0.8.0`. It follows redirects by hand, at most 5, https only, and prints each hop's status, the final status (expect 206) and the bytes read. Run it with Windows SH3D's own `runtime\bin\java.exe` (record the version from `runtime\release`) and with the Linux bundle's `java` (Step 4). A TLS failure on the Linux Java is recorded, not fixed: that Java then gets the manual route.
- [ ] **Step 2: S2, the swap on Windows.** Copy the installed renderer to `%TEMP%\sunroom-p3-5-spike\renderer`; never touch the installed one. Start its `python.exe -X utf8 -m sunroom_render` and wait for `hello`. Try `Files.move(renderer, renderer.old)` from SH3D's Java (or PowerShell `Rename-Item`) and record allowed or refused. Then try deleting one `.py` file under it and record that too. Send `bye`, wait for the exit, rename again and record. Delete the spike folder.
- [ ] **Step 3: S3, `nvidia-smi`.** Record where it is and what the Global Constraints query prints: Windows `%SystemRoot%\System32\nvidia-smi.exe` and `where nvidia-smi`; WSL `command -v nvidia-smi` and whether `/proc/driver/nvidia/version` exists. Save each output verbatim as a fixture: `plugin/src/test/resources/sh3dgpu/sidecar/smi-windows.txt` and `smi-wsl.txt` (Task 6 reads them).
- [ ] **Step 4: S4, SH3D's Linux launcher.** Download `https://sourceforge.net/projects/sweethome3d/files/SweetHome3D/SweetHome3D-7.6.1/SweetHome3D-7.6.1-linux-x64.tgz/download` into `~/.cache/sunroom-render/`. Check it against the SHA-1 SourceForge publishes on the file's page, record its SHA-256, and unpack it into `~/.local/opt/` (user-local, no admin). Read its launcher script and record every variable it sets (`LD_LIBRARY_PATH`, `PYTHON*`, others), the bundle's `java -version`, and whether `java.home`'s parent is the bundle folder.
- [ ] **Step 5: S5, the forced fill.** Run `nvidia-smi` first. In `%LOCALAPPDATA%\Sunroom\compare\p3-5-s5\`, write the fixture room (`render-core/tests/fixturegen.py make_package`, 1024 × 768). Copy the user's warm LuxCore cache into `s5\luxcore`; the original is only read. Run the installed renderer's CLI with `SUNROOM_KERNEL_CACHE` pointing at that copy:
  - (a) a warm render, with NVIDIA's caches as they are;
  - (b) `OPTIX_CACHE_PATH` and `CUDA_CACHE_PATH` set to new empty folders, then `pyluxcore.KernelCacheFill` forced through `prewarm._fill`, then a render with those same caches;
  - (c) new empty NVIDIA caches and no fill, then a render (the control, about 114 s more).

  Pass the variables through `WSLENV`, as `m3_check.py --cold` does. Record each first-frame time. `warms` is true when (b)'s first frame is within `checks.prewarmedFirstFrameGapMax_s` (5 s) of (a)'s. Delete `p3-5-s5` afterwards.
- [ ] **Step 6: Write the results** in `docs/phase3-log.md` "### Spike", one paragraph per check with its figures. S2 decides how Task 10 treats a rename under a running program. If Windows allows it, the swap stays as designed (the `renderer.lock` guards every SH3D renderer), and the decision records that a developer's CLI run from the install folder is not guarded. Record that as a ruling.
- [ ] **Step 7: Commit** `docs/audit/p3-5-spike/`, the two fixtures and the log: `git commit -m "P3-5 spike S1-S5: GitHub from SH3D's Java, the Windows swap, nvidia-smi, the Linux launcher, the forced fill"`.

### Task 2: Renderer 0.15.0, `driver-too-old` (BL-232)

**Files:**
- Modify: `render-core/sunroom_render/engine.py` (`error_code`, `RenderJob.run`, the GPU `Start()`), `render-core/sunroom_render/prewarm.py`, `render-core/sunroom_render/__init__.py`, `render-core/pyproject.toml`
- Test: `render-core/tests/test_engine.py`, `render-core/tests/test_prewarm.py`, `render-core/tests/test_protocol.py`

**Interfaces:**
- Produces: `engine.DRIVER_TOO_OLD = "driver-too-old"`; `engine.DRIVER_TOO_OLD_ENV = "SUNROOM_TEST_DRIVER_TOO_OLD"`; `engine.driver_too_old(error: BaseException) -> bool`. An `error` dict `{"type": "error", "code": "driver-too-old", "message": str, "driver": str | None}`, from a job and from `prewarm`.

- [ ] **Step 1: Write the failing tests**

```python
def test_driver_too_old_is_matched_in_the_exception_text():
    assert engine.driver_too_old(RuntimeError("CUDA driver error CUDA_ERROR_UNSUPPORTED_PTX_VERSION (222)"))
    assert engine.driver_too_old(RuntimeError("OPTIX_ERROR_UNSUPPORTED_ABI_VERSION"))
    assert not engine.driver_too_old(RuntimeError("CUDA_ERROR_OUT_OF_MEMORY"))

def test_a_gpu_job_whose_start_fails_that_way_ends_driver_too_old(monkeypatch, gpu_job_with_stub_session):
    # the stub session's Start() raises RuntimeError("... CUDA_ERROR_UNSUPPORTED_PTX_VERSION ...")
    result = gpu_job_with_stub_session.run()
    assert result["code"] == "driver-too-old" and "driver" in result

def test_the_test_switch_makes_a_gpu_start_fail_that_way(monkeypatch, gpu_job_with_stub_session):
    monkeypatch.setenv("SUNROOM_TEST_DRIVER_TOO_OLD", "1")
    assert gpu_job_with_stub_session.run()["code"] == "driver-too-old"

def test_prewarm_says_driver_too_old_not_prewarm_failed():
    lines = []
    def fill(_):
        raise RuntimeError("OPTIX_ERROR_UNSUPPORTED_ABI_VERSION")
    assert prewarm.run(lines.append, probe=gpu_probe, has_cached=lambda: False, fill=fill) == 1
    assert lines[-1]["code"] == "driver-too-old"
```

  `gpu_job_with_stub_session` and `gpu_probe` follow the existing stub-session and probe fakes of `test_engine.py` and `test_prewarm.py`. The version test asserts `__version__ == "0.15.0"`.
- [ ] **Step 2: Run** `render-core/.venv/bin/pytest -q -p no:cacheprovider render-core/tests/test_engine.py render-core/tests/test_prewarm.py render-core/tests/test_protocol.py -k "driver or version"`. Expected: FAIL.
- [ ] **Step 3: Implement.**
  - `error_code` returns `driver-too-old` before its out-of-memory check when `driver_too_old(error)`.
  - `RenderJob.run`'s error fields gain `driver`: the probe's first device's `driver`, or None.
  - With the switch at "1", a GPU job raises `RuntimeError("SUNROOM_TEST_DRIVER_TOO_OLD: CUDA_ERROR_UNSUPPORTED_PTX_VERSION")` just before `lux.session.Start()`. `prewarm` raises the same before its cache check.
  - `prewarm.run`'s `except` emits `driver-too-old` (with `driver`) when matched, else `prewarm-failed`.
  - Version 0.15.0 in both places.
- [ ] **Step 4: Run** the Step 2 command, then the whole renderer suite. Expected: PASS (known flakes aside).
- [ ] **Step 5: Commit** `git commit -m "Renderer 0.15.0: driver-too-old from a GPU start or prewarm, SUNROOM_TEST_DRIVER_TOO_OLD (BL-232)"`.

### Task 3: Renderer, the driver record and the forced fill (BL-234, AC-04-3)

**Files:**
- Create: `render-core/sunroom_render/driver_record.py`
- Modify: `render-core/sunroom_render/engine.py` (the `preparing` decision, the record after a first sample), `render-core/sunroom_render/prewarm.py`
- Test: `render-core/tests/test_driver_record.py`, `render-core/tests/test_prewarm.py`, `render-core/tests/test_engine.py`

**Interfaces:**
- Consumes: Task 1's S5 `warms`.
- Produces:
  - `driver_record.path(environ: Mapping[str, str] = os.environ, platform: str = sys.platform) -> Path`: `$SUNROOM_KERNEL_CACHE/driver.json` when set; else `%LOCALAPPDATA%\Sunroom\cache\driver.json` on Windows; else `$XDG_DATA_HOME/Sunroom/cache/driver.json` or `$HOME/.local/share/Sunroom/cache/driver.json` (`SunroomFolders.root`'s rule).
  - `read(path) -> str | None`; `write(path, driver: str) -> None` (`{"driver": "<version>"}`, atomic: a temporary file, then `os.replace`, folder made); `stale(path, driver: str | None) -> bool` (True when the record is missing, unreadable or names another driver; False when `driver` is None, because an unknown driver is never compared).
  - `prewarmed` gains `"forced": bool`.

- [ ] **Step 1: Write the failing tests**
  - `test_driver_record.py`: the path in each case of the rule above; a write then a read; `stale` for a missing file, the same driver (False), another driver (True), a file that is not JSON (True), and `driver` None (False).
  - `test_prewarm.py`, `test_AC_04_3_a_missing_record_forces_the_fill_even_when_cached`: `has_cached` returns True and no record exists. Assert that `fill` ran, `prewarmed["forced"] is True` and the record names the probe's driver.
  - `test_a_matching_record_skips_the_fill`: the fill does not run and `forced` is False.
  - `test_the_record_is_written_only_after_the_fill`: `fill` raises, so the record stays missing.
  - `test_engine.py`, `test_AC_04_3_a_job_says_preparing_gpu_when_the_driver_changed`: `HasCachedKernels()` is True and the record names another driver; the first status after `loading` is `preparing-gpu`. Also: the record is written after the first sample.
- [ ] **Step 2: Run** `render-core/.venv/bin/pytest -q -p no:cacheprovider render-core/tests/test_driver_record.py render-core/tests/test_prewarm.py render-core/tests/test_engine.py -k "record or forced or preparing"`. Expected: FAIL.
- [ ] **Step 3: Implement.**
  - In `engine`: `preparing = not lux.config.HasCachedKernels() or driver_record.stale(driver_record.path(), driver)`, where `driver` is the probe's first device's driver. The record is written once the first sample of a GPU job is in (best effort: an `OSError` is logged, never fails the job).
  - In `prewarm.run`, if `warms` is true: `stale = driver_record.stale(...)`; the fill runs when `cold or stale`; after it, `has_cached()` must be True; then the record is written; `forced = stale and not cold`.
  - If `warms` is false: `prewarm` never forces a fill and writes no record when `cold` was false and the record is stale (`forced` stays False). The first GPU job says `preparing-gpu` and writes the record after its first sample.
  - Record the branch taken in the module docstring.
- [ ] **Step 4: Run** Step 2, then the whole renderer suite. Expected: PASS.
- [ ] **Step 5: Commit** `git commit -m "Renderer: driver.json, preparing-gpu after a driver change, prewarm's forced fill (BL-234, AC-04-3)"`.

### Task 4: The 0.15.0 zips and the pin

**Files:**
- Create: `render-core/tools/pin_renderer.py`, `plugin/renderer-pin.json`
- Modify: `render-core/tools/build_zips.py` (a comment at `MAX_ENTRY_CHARS`: `renderer.new` adds 4 characters, inside the 63-character margin measured in P3-4)
- Test: `render-core/tests/test_pin_renderer.py`

**Interfaces:**
- Produces: `render-core/dist/0.15.0/` (git-ignored): both zips and `sunroom-renderer-0.15.0-manifest.json`.
- Produces `plugin/renderer-pin.json`, exactly these keys:

```json
{"pin": 1, "renderer": "0.15.0", "minDriver": {"windows": "570.65", "linux": "570.26"},
 "release": "https://github.com/ksuhiyp/sunroom/releases/tag/v0.8.0",
 "zips": {"windows-x64": {"file": "...", "url": "https://github.com/ksuhiyp/sunroom/releases/download/v0.8.0/...",
                          "size": 0, "sha256": "...", "unpackedSize": 0, "files": 0, "executables": []},
          "linux-x86_64": {"...": "the same keys"}}}
```

- Produces: `pin_renderer.py --manifest FILE --release-tag TAG [--repo ksuhiyp/sunroom] [--out plugin/renderer-pin.json]`, and `pin_renderer.pin(manifest: dict, tag: str, repo: str) -> dict`.

- [ ] **Step 1: Write the failing tests:** `pin` of a manifest dict (0.14.0's shape) gives the keys above, with each zip's figures copied unchanged and each `url` built from the repo, the tag and `file`. A manifest without `minDriver.windows` or `minDriver.linux`, or without both platforms, raises `ValueError` naming what is missing. The output ends with a newline, with keys in the order above.
- [ ] **Step 2: Run** `render-core/.venv/bin/pytest -q -p no:cacheprovider render-core/tests/test_pin_renderer.py`. Expected: FAIL.
- [ ] **Step 3: Implement** `pin_renderer.py` (standard library only) and the `build_zips.py` comment.
- [ ] **Step 4: Run** Step 2. Expected: PASS. Commit: `git commit -m "pin_renderer.py: the plugin's renderer pin from a zip manifest"`.
- [ ] **Step 5: Build the zips** from this commit: `render-core/.venv/bin/python render-core/tools/build_zips.py --platform all`. Expected: two zips and a manifest naming 0.15.0 and this commit. Then `render-core/.venv/bin/python render-core/tools/pin_renderer.py --manifest render-core/dist/0.15.0/sunroom-renderer-0.15.0-manifest.json --release-tag v0.8.0`.
- [ ] **Step 6: Commit** `plugin/renderer-pin.json`: `git commit -m "Pin renderer 0.15.0 for plugin 0.8.0"`. These zips are the release's. If a later task changes any input of the zips, rebuild at that commit, re-pin, and say so in the report.

### Task 5: The pin in the plugin, `Platform`, the download address, versions

**Files:**
- Create: `plugin/src/main/java/sh3dgpu/sidecar/Platform.java`, `plugin/src/main/java/sh3dgpu/install/RendererPin.java`, `plugin/src/main/java/sh3dgpu/install/PinnedZip.java`, `plugin/src/main/java/sh3dgpu/install/DownloadAddress.java`
- Modify: `plugin/build.gradle.kts` (version `0.8.0`; `processResources` packs `renderer-pin.json` as `sh3dgpu/install/renderer-pin.json`), `plugin/src/main/java/sh3dgpu/ui/GpuPhotoController.java` (`MIN_RENDERER = "0.15.0"`, its Javadoc), `plugin/tools/gate_check.py` (the two versions), test fixtures that hello as 0.13.0 or 0.14.0 (`ScriptedRenderer`, `FakeRenderer`, both controller tests, `PointsOfViewDialogWinTest`)
- Test: `plugin/src/test/java/sh3dgpu/install/RendererPinTest.java`, `DownloadAddressTest.java`; `plugin/src/integrationTest/java/sh3dgpu/plugin/PluginLoadingIT.java`

**Interfaces:**
- Produces:
  - `enum Platform { WINDOWS_X64, LINUX_X86_64; static Platform current(); String zipKey(); String driverKey(); }`. `current()` reads `os.name` and `os.arch` and returns null for any other platform; `zipKey()` is `windows-x64` or `linux-x86_64`; `driverKey()` is `windows` or `linux`.
  - `RendererPin`: `static RendererPin load()` (the packed resource; `IllegalStateException` when missing), `static RendererPin parse(String json)`, `String renderer()`, `String minDriver(Platform)`, `String release()`, `PinnedZip zip(Platform)` (null for a null platform).
  - `PinnedZip`: `String file()`, `String url()`, `long size()`, `String sha256()`, `long unpackedSize()`, `int files()`, `List<String> executables()`.
  - `DownloadAddress`: `static final String PROPERTY = "sunroom.rendererDownload"`, `static final String VARIABLE = "SUNROOM_RENDERER_DOWNLOAD"`; `static URI of(PinnedZip zip, Map<String, String> env, Properties props)` (throws `IllegalArgumentException` for a refused address); `static boolean testAddress(Map<String, String> env, Properties props)`; `static boolean allowed(URI uri, boolean testAddress)`.

- [ ] **Step 1: Write the failing tests**

```java
@Test void the_pin_matches_the_manifest_when_the_zips_are_there() {   // skipped (assumeTrue) without render-core/dist/<renderer>/
  RendererPin pin = RendererPin.parse(read("../plugin/renderer-pin.json"));
  Map<?, ?> manifest = manifest(pin.renderer());
  // renderer, both minDriver values, and per platform file, size, sha256, unpackedSize, files, executables equal
}
@Test void min_renderer_is_the_pins_renderer() {
  assertEquals(RendererPin.parse(read("../plugin/renderer-pin.json")).renderer(), GpuPhotoController.MIN_RENDERER);
}
@Test void the_test_address_replaces_the_folder_part() {
  assertEquals(URI.create("http://127.0.0.1:8123/zips/sunroom-renderer-0.15.0-windows-x64.zip"),
      DownloadAddress.of(zip, env(), props("sunroom.rendererDownload", "http://127.0.0.1:8123/zips/")));
}
@Test void plain_http_is_refused_for_any_other_host() {
  assertThrows(IllegalArgumentException.class,
      () -> DownloadAddress.of(zip, env(), props("sunroom.rendererDownload", "http://example.com/zips/")));
  assertFalse(DownloadAddress.allowed(URI.create("http://github.com/x"), false));
  assertTrue(DownloadAddress.allowed(URI.create("http://localhost:9/x"), true));
}
```

  `PluginLoadingIT` asserts that `/sh3dgpu/install/renderer-pin.json` loads through the plugin's class loader and parses.
- [ ] **Step 2: Run** `cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew test --tests 'sh3dgpu.install.*'`. Expected: FAIL.
- [ ] **Step 3: Implement** with `JsonReader`. The address's folder part ends with `/`; one is added when missing. Bump the versions and fix every fixture that hellos as an older renderer to "0.15.0".
- [ ] **Step 4: Run** `./gradlew build`. Expected: PASS, producing `build/libs/Sunroom-0.8.0.sh3p`.
- [ ] **Step 5: Commit** `git commit -m "Plugin 0.8.0: the renderer pin packed, Platform, the download address, MIN_RENDERER 0.15.0"`.

### Task 6: `GpuCheck` (AC-04-2)

**Files:**
- Create: `plugin/src/main/java/sh3dgpu/sidecar/GpuCheck.java`
- Test: `plugin/src/test/java/sh3dgpu/sidecar/GpuCheckTest.java` (and Task 1's fixtures)

**Interfaces:**
- Consumes: `Platform`, `RendererVersion.atLeast`, `SupportFile.NVIDIA_SMI_TIMEOUT_MS`.
- Produces:
  - `GpuCheck(Runner runner, Platform platform, Map<String, String> env, Path procVersion)` and `Result check(String floor)`. The real one is `GpuCheck.system()`, with `/proc/driver/nvidia/version`.
  - `interface Runner { Output run(List<String> argv, long timeoutMs) throws IOException, InterruptedException; }`. An `IOException` means it could not start; a timeout throws `GpuCheck.Timeout` (an `IOException`). `Output` holds `int exitCode()` and `String text()`.
  - `enum Kind { OK, NO_GPU, DRIVER_TOO_OLD, UNKNOWN }`.
  - `Result`: `Kind kind()`, `String gpuName()` (null when unknown), `String driver()`, `Integer memoryMB()`, `String floor()`, `String detail()` (nvidia-smi's first line, or why it could not run).
  - `static Result fromSmi(int exitCode, String text, String floor)` and `static String driverFromProc(String text)`.

- [ ] **Step 1: Write the failing tests**, each asserting `kind()` and the fields:
  - one GPU (`NVIDIA GeForce RTX 3070 Ti, 576.88, 8192`) is OK;
  - two GPUs: the first line wins;
  - `windows_crlf_and_padding_are_trimmed` (`"  NVIDIA GeForce RTX 3070 Ti ,  576.88 , 8192 \r\n"`);
  - `No devices were found` (exit 6) is NO_GPU with that detail;
  - `NVIDIA-SMI has failed because it couldn't communicate with the NVIDIA driver.` (exit 9) is NO_GPU;
  - a Runner that throws `IOException` on Windows for both System32 and PATH is NO_GPU, detail "no NVIDIA driver";
  - on Linux, nvidia-smi missing and `/proc` reading `NVRM version: NVIDIA UNIX x86_64 Kernel Module  570.124.06  Thu Feb 13 ...` is OK with driver `570.124.06` and gpuName null;
  - `test_AC_04_2_a_driver_below_the_floor_is_too_old`: 566.36 against 570.65 is DRIVER_TOO_OLD with both;
  - 570.124.06 against 570.26 is OK;
  - a Timeout is UNKNOWN;
  - a driver field that is not dotted numbers is UNKNOWN;
  - Task 1's `smi-windows.txt` and `smi-wsl.txt` parse as OK.
  - On Windows the first argv is `%SystemRoot%\System32\nvidia-smi.exe` (from `env`), and `nvidia-smi` is tried after an `IOException`.
- [ ] **Step 2: Run** `./gradlew test --tests 'sh3dgpu.sidecar.GpuCheckTest'`. Expected: FAIL.
- [ ] **Step 3: Implement** `GpuCheck`. Its real Runner follows `SupportFile.process`'s way of killing a process that does not end in time.
- [ ] **Step 4: Run** Step 2. Expected: PASS.
- [ ] **Step 5: Commit** `git commit -m "GpuCheck: nvidia-smi before any download, the driver against the pin's floor (AC-04-2)"`.

### Task 7: `RendererCommand`, origins, the Linux launch, pre-warm, the install root

**Files:**
- Modify: `plugin/src/main/java/sh3dgpu/sidecar/RendererCommand.java`, `plugin/src/main/java/sh3dgpu/sidecar/SunroomFolders.java`
- Test: `plugin/src/test/java/sh3dgpu/sidecar/RendererCommandTest.java`, `SunroomFoldersTest.java`

**Interfaces:**
- Produces:
  - `SunroomFolders.INSTALL_PROPERTY = "sunroom.installRoot"` and `static Path installRoot(Map<String, String> env, String userHome, String installProperty)`: the property's absolute folder when set, else `root(...)`. `rendererRoot` becomes `installRoot(...).resolve("renderer")`, reading the property from `System.getProperties()` through `locate`'s `properties`.
  - `enum RendererCommand.Origin { INSTALL_FOLDER, PROPERTY, VARIABLE, GIVEN }`, with `Origin origin()`, `boolean replaceable()` (`origin() == INSTALL_FOLDER`) and `Path folder()` (the renderer folder looked at; null for a program file and for `GIVEN`).
  - `static RendererCommand inFolder(Path folder, Origin origin)`: the folder rules alone, for the smoke test on `renderer.new`.
  - `List<String> prewarmArgv()`: `argv()` plus `prewarm`, empty when not installed.
  - `static RendererCommand of(Origin origin, Path folder, List<String> argv)` and `static RendererCommand missing(Origin origin, Path folder, Reason why)`, for tests.
  - `static String filteredLibraryPath(String value, Path sh3dFolder)`: `value` without the entries inside `sh3dFolder`.

- [ ] **Step 1: Write the failing tests:**
  - a folder holding `python/bin/python3` gives `[<folder>/python/bin/python3, -I, -X, utf8, -m, sunroom_render]`;
  - `python/python.exe` still gives `-X utf8 -m sunroom_render` without `-I`;
  - a venv `bin/python` is unchanged;
  - the install folder with `sunroom.installRoot` set is `INSTALL_FOLDER` under that root, and the property and variable give `PROPERTY` and `VARIABLE`;
  - `prewarmArgv()` ends in `prewarm`;
  - on Linux, `LD_LIBRARY_PATH=/opt/SweetHome3D-7.6.1/lib:/usr/lib/wsl/lib` with SH3D's folder `/opt/SweetHome3D-7.6.1` gives `environment()` `LD_LIBRARY_PATH=/usr/lib/wsl/lib`;
  - a value with no SH3D entry adds nothing;
  - `installRoot` with and without the property.
- [ ] **Step 2: Run** `./gradlew test --tests 'sh3dgpu.sidecar.RendererCommandTest' --tests 'sh3dgpu.sidecar.SunroomFoldersTest'`. Expected: FAIL.
- [ ] **Step 3: Implement.** SH3D's folder is the parent of `java.home`, unless Task 1's S4 recorded another layout; then use what S4 found and cite it. The filtered `LD_LIBRARY_PATH` goes into `environment()` only when it differs from the inherited value.
- [ ] **Step 4: Run** Step 2. Expected: PASS.
- [ ] **Step 5: Commit** `git commit -m "RendererCommand: origins, the Linux python3 -I launch, prewarm argv, sunroom.installRoot (BL-242)"`.

### Task 8: `RendererLock` and `RendererClient` (BL-032)

**Files:**
- Create: `plugin/src/main/java/sh3dgpu/sidecar/RendererLock.java`, `plugin/src/test/java/sh3dgpu/sidecar/LockHolder.java` (a child JVM's main)
- Modify: `plugin/src/main/java/sh3dgpu/sidecar/Renderer.java`, `RendererClient.java`; `plugin/src/test/java/sh3dgpu/ui/ScriptedRenderer.java` and `WinTestKit.SpyRenderer` (the new methods)
- Test: `plugin/src/test/java/sh3dgpu/sidecar/RendererLockTest.java`, `RendererClientTest.java`

**Interfaces:**
- Produces:
  - `RendererLock.FILE_NAME = "renderer.lock"`; `static Path of(Path rendererFolder)` (its parent's `renderer.lock`).
  - `static Held shared(Path lockFile) throws IOException`: blocks while another process holds it exclusively. It is counted per file in this JVM, so two clients share one OS lock; the channel is opened READ, WRITE, CREATE.
  - `static Held tryExclusive(Path lockFile) throws IOException`: null when this JVM's count is above 0 or another process holds it.
  - `interface Held extends AutoCloseable { void close(); }`.
- Produces in `Renderer` (and `RendererClient`):
  - `RendererCommand command()`.
  - `void refresh()`: locates again when no process runs.
  - `boolean endRenderer()`: sends `bye`, waits `stopGraceMs`, kills otherwise, and returns true once no process runs. It returns false, sending nothing, when a job or hold has the slot.
- `RendererClient(Supplier<RendererCommand> locator, ClientTimings timings, Path stderrLog)`. The old constructor wraps its command. `session()` uses `() -> RendererCommand.locate(System.getenv(), System.getProperties())`.

- [ ] **Step 1: Write the failing tests:**
  - two `shared` holds in one JVM, then `tryExclusive` is null; after both close, it is not null;
  - `the_swap_lock_is_refused_while_a_child_jvm_holds_it`: `LockHolder <lockFile>` prints `locked` and waits for stdin to close; `tryExclusive` is null until the child ends;
  - a client whose command is `INSTALL_FOLDER` holds the shared lock while its process runs and releases it when the process ends (`tryExclusive` before and after `endRenderer()`);
  - a `GIVEN` command takes no lock;
  - `refresh()` while a process runs keeps the command; after `endRenderer()` it calls the locator again, and a renderer that appeared answers `hello` (BL-032);
  - `endRenderer()` during a job returns false and the job goes on.
- [ ] **Step 2: Run** `./gradlew test --tests 'sh3dgpu.sidecar.RendererLockTest' --tests 'sh3dgpu.sidecar.RendererClientTest'`. Expected: FAIL.
- [ ] **Step 3: Implement.** The watchdog takes the shared lock before `builder.start()` and closes it in `end(...)`. A lock that cannot be taken (an `IOException`) is logged, and the renderer starts without it: rendering is never blocked by the guard. `endRenderer()` shares its bye-wait-kill code with `close()`, without setting `closed`.
- [ ] **Step 4: Run** Step 2, then `./gradlew test`. Expected: PASS.
- [ ] **Step 5: Commit** `git commit -m "RendererClient: renderer.lock while a renderer runs, refresh() and endRenderer() for the install (BL-032)"`.

### Task 9: `Download`

**Files:**
- Create: `plugin/src/main/java/sh3dgpu/install/Download.java`, `InstallFailure.java`, `InstallStopped.java`
- Test: `plugin/src/test/java/sh3dgpu/install/DownloadTest.java` (an in-process `com.sun.net.httpserver.HttpServer` on 127.0.0.1)

**Interfaces:**
- Consumes: `PinnedZip`, `DownloadAddress.allowed`.
- Produces:
  - `Download(URI uri, boolean testAddress, String userAgent)` and `Path fetch(Path downloads, PinnedZip zip, Progress progress, BooleanSupplier stopped) throws InstallFailure, InstallStopped`. It returns `downloads/<file>`, verified.
  - `interface Progress { void bytes(long have, long total); }`, top-level in `sh3dgpu.install` (Tasks 10 and 11 use it too).
  - Constants `MAX_REDIRECTS = 5`, `CONNECT_TIMEOUT_MS = 30_000`, `READ_TIMEOUT_MS = 60_000`.
  - `InstallFailure extends Exception`, with `Kind kind()`, `Object[] arguments()` and `boolean manualRoute()`. Kinds: `NO_SPACE, NETWORK, HTTP_STATUS, REDIRECT_REFUSED, TOO_MANY_REDIRECTS, WRONG_SIZE, WRONG_HASH, NOT_PINNED, BAD_ZIP, SMOKE_FAILED, IN_USE_OTHER_SH3D, IN_USE_FOLDER, SWAP_FAILED, INSTALLING_ELSEWHERE, IO`. `manualRoute()` is true for every download kind (`NETWORK` to `WRONG_HASH`).
  - `InstallStopped extends Exception`.

- [ ] **Step 1: Write the failing tests.** The server serves a 300 000-byte body with a known SHA-256, and a `PinnedZip` matches it.
  - a whole download is renamed to `<file>`, and the progress ends at 300 000 of 300 000;
  - `a_resume_sends_range_and_appends_a_206`: a 100 000-byte `.part` gets `Range: bytes=100000-`;
  - a server that ignores Range (200) starts again from 0;
  - `a_206_from_the_wrong_offset_starts_again` (Review Focus 1): `Content-Range: bytes 0-…` for a request from 100 000;
  - `a_cut_then_resume`: the server closes after 150 000 bytes, so the part is kept (an `InstallFailure` NETWORK), and the next fetch completes;
  - a body longer than `size` is WRONG_SIZE and deletes the part;
  - a wrong hash is WRONG_HASH, the file is deleted, and `manualRoute()` is true;
  - a 302 to `http://127.0.0.1/...` with `testAddress` false is REDIRECT_REFUSED;
  - six redirects are TOO_MANY_REDIRECTS;
  - a 404 and a 500 are HTTP_STATUS with the code, `manualRoute()` true;
  - `stop_keeps_the_part`: `stopped` turns true at 100 000 bytes, so `InstallStopped` is thrown and the `.part` holds those bytes;
  - the User-Agent header is `Sunroom/0.8.0`.
- [ ] **Step 2: Run** `./gradlew test --tests 'sh3dgpu.install.DownloadTest'`. Expected: FAIL.
- [ ] **Step 3: Implement** with `HttpURLConnection`, `setInstanceFollowRedirects(false)`, and the hops checked by `DownloadAddress.allowed`. Stop also disconnects the connection from the caller's thread, so a blocked read ends. The hash is checked by streaming the file through `MessageDigest` once `size` bytes are in.
- [ ] **Step 4: Run** Step 2. Expected: PASS.
- [ ] **Step 5: Commit** `git commit -m "Download: resume with Range, redirects https-only, the pinned size and SHA-256, Stop keeps the part"`.

### Task 10: `Unpacker` and `RendererSwap`

**Files:**
- Create: `plugin/src/main/java/sh3dgpu/install/Unpacker.java`, `RendererSwap.java`
- Test: `plugin/src/test/java/sh3dgpu/install/UnpackerTest.java`, `RendererSwapTest.java`

**Interfaces:**
- Produces:
  - `static void Unpacker.unpack(Path zip, Path target, PinnedZip pin, Progress progress, BooleanSupplier stopped) throws InstallFailure, InstallStopped`. It deletes `target` first; every entry must start with `renderer/`, which is stripped; the count must equal `files()` and the total size `unpackedSize()`; on POSIX the `executables()` get mode 0755. On any failure it deletes `target`.
  - `RendererSwap(Mover mover, Sleeper sleeper)` and `RendererSwap.system()`:
    - `boolean restoreLoneOld(Path installRoot) throws IOException`: a `renderer.old` with no `renderer` is moved back;
    - `void swap(Path installRoot) throws InstallFailure`: `renderer` → `renderer.old`, `renderer.new` → `renderer`, then deletes `renderer.old` (a failed delete is left for the next install). A refused move is retried every 250 ms for up to 5 s, then IN_USE_FOLDER. A failed second rename moves `renderer.old` back. With no `renderer` yet, there is only the second rename.
  - `interface Mover { void move(Path from, Path to) throws IOException; }`, `interface Sleeper { void sleep(long ms) throws InterruptedException; }`.

- [ ] **Step 1: Write the failing tests.** Zips are made in the test, the install root is named `Sünroom Ω`, and each test asserts `renderer`'s listing unchanged on failure:
  - unpack refuses an entry outside `renderer/`, one with `..`, an absolute path, a backslash, a count mismatch and a size mismatch, each as BAD_ZIP with `renderer.new` deleted;
  - the executable bits are 0755 on the listed files only;
  - a leftover `renderer.new` is replaced;
  - Stop mid-unpack deletes `renderer.new`;
  - the swap in the normal order;
  - `a_lone_old_is_restored_and_a_leftover_new_is_cleared` (Review Focus 5);
  - a Mover that refuses the second rename leaves `renderer` as it was;
  - `a_busy_folder_is_retried_then_refused`: a Mover that throws `AccessDeniedException` 25 times gives IN_USE_FOLDER after 5 s of the fake Sleeper's time, then succeeds on a later call;
  - a first install, with no `renderer` before.
- [ ] **Step 2: Run** `./gradlew test --tests 'sh3dgpu.install.UnpackerTest' --tests 'sh3dgpu.install.RendererSwapTest'`. Expected: FAIL.
- [ ] **Step 3: Implement.** Resolve each entry with `target.resolve(name).normalize()` and require `startsWith(target)`. Set modes with `Files.setPosixFilePermissions` when the file store supports POSIX.
- [ ] **Step 4: Run** Step 2. Expected: PASS.
- [ ] **Step 5: Commit** `git commit -m "Unpacker and RendererSwap: renderer/ entries only, the pinned count and size, 0755, renderer.old restored, rollback"`.

### Task 11: `RendererInstaller`, `RealInstallSteps`, `RendererSetup`

**Files:**
- Create: `plugin/src/main/java/sh3dgpu/install/RendererInstaller.java`, `InstallSteps.java`, `RealInstallSteps.java`, `RendererSetup.java`
- Test: `plugin/src/test/java/sh3dgpu/install/RendererInstallerTest.java` (fakes), `RealInstallStepsTest.java` (end to end in WSL: a local server, a tiny renderer zip), `plugin/src/test/java/sh3dgpu/install/TinyRendererZip.java`

**Interfaces:**
- Consumes: Tasks 5 to 10.
- Produces:
  - `RendererInstaller(InstallSteps steps, Executor background)`; `void install(Listener l)` (network); `void installFromFile(Path zip, Listener l)`; `void stop()`; `boolean running()`; `void addRunningListener(Runnable r)` and `removeRunningListener` (run when an install starts and when it ends).
  - `enum Step { SPACE, DOWNLOAD, CHECK, UNPACK, TEST, SWAP, PREWARM, DONE }`.
  - `interface Listener { void step(Step s); void progress(long done, long total); void prewarm(String phase, Integer step, Integer count); void failed(Step s, InstallFailure f); void stopped(Step s); void finished(Outcome o, String detail); }`.
  - `enum Outcome { INSTALLED, INSTALLED_NOT_PREWARMED, INSTALLED_NO_USABLE_GPU }`.
  - `InstallSteps`:
    - `void checkSpace(boolean fromFile)`;
    - `Path download(Progress p, BooleanSupplier stopped)` (a verified `<file>` already in `downloads` is returned at once);
    - `void checkFile(Path zip)` (size and SHA-256 equal the pin's, else NOT_PINNED with the file name);
    - `void unpack(Path zip, Progress p, BooleanSupplier stopped)`;
    - `void smokeTest(BooleanSupplier stopped)`;
    - `void swap()`;
    - `Outcome prewarm(Listener l, BooleanSupplier stopped)`;
    - `void cleanUp(boolean installed)`: deletes `renderer.new`; once installed, also the zip and stale `.part` files.
  - `RendererSetup`:
    - `RendererSetup(Renderer renderer, RendererPin pin, Platform platform, Path installRoot, GpuCheck gpuCheck, RendererInstaller installer, String pluginVersion)` and `static synchronized RendererSetup session()`;
    - getters for each;
    - `void prepare()` (on a worker: `RendererSwap.restoreLoneOld`, then `renderer.refresh()`; logs and never throws);
    - `GpuCheck.Result checkGpu()` (with the pin's floor for this platform);
    - `boolean installing()`, `addChangeListener(Runnable)` and `removeChangeListener(Runnable)`.

- [ ] **Step 1: Write the failing tests.**
  - `RendererInstallerTest` uses a real temp install root and real unpack and swap on a tiny zip, with fake download, smoke test and pre-warm:
    - `a_failure_at_each_step_leaves_the_renderer_as_it_was`, parameterised over SPACE, DOWNLOAD, CHECK, UNPACK, TEST and SWAP: `renderer`'s listing and bytes are unchanged, `renderer.new` is gone, and `failed(step, …)` is called once;
    - `a_stop_at_each_step_leaves_the_renderer_as_it_was`, over SPACE to TEST;
    - a failure or a Stop in PREWARM keeps the new renderer, with `finished(INSTALLED_NOT_PREWARMED, …)`;
    - a pre-warm that says `gpu` false, or `driver-too-old`, gives `INSTALLED_NO_USABLE_GPU`;
    - a second `install` while running is refused;
    - `install.lock` held by a child JVM (`LockHolder`) gives INSTALLING_ELSEWHERE;
    - `renderer.lock` held by a child JVM gives IN_USE_OTHER_SH3D, and the zip is kept;
    - the running listeners fire at the start and at the end.
  - `RealInstallStepsTest`, in the root `Sünroom Ω`, against the local server. `TinyRendererZip.write(zip, version)` makes `renderer/python/bin/python3`, a POSIX `sh` script: it prints a protocol-1 hello naming `version`, exits on `bye`, and given `prewarm` as its last argument prints `{"type":"prewarm","phase":"checking"}`, then `{"type":"prewarmed","gpu":true,"cold":false,"forced":false}`. Its `executables` lists that script.
    - The whole flow installs, the hello says the pin's version, and a second client finds it.
    - `a_kept_verified_zip_is_used_without_downloading` (Review Focus 2) makes the server count requests.
    - `a_kept_zip_with_a_wrong_hash_is_fetched_again`.
    - Install from a file: the pinned zip is accepted, while a byte changed, or a wrong size, gives NOT_PINNED with `This is not the renderer GPU Photo 0.8.0 needs: <file>`'s arguments.
    - A smoke test whose script hellos `0.14.0` is SMOKE_FAILED.
    - No space (a `checkSpace` with a fake usable space) is NO_SPACE with the bytes needed and the folder.
- [ ] **Step 2: Run** `./gradlew test --tests 'sh3dgpu.install.*'`. Expected: FAIL.
- [ ] **Step 3: Implement.**
  - The machine runs on `background` and stops at the first failure or Stop, calling `cleanUp(false)`.
  - `swap` first calls `renderer.endRenderer()`; false means a job holds this SH3D's renderer, which is SWAP_FAILED, saying GPU Photo is busy. It then takes `RendererLock.tryExclusive(installRoot/renderer.lock)`, refused meaning IN_USE_OTHER_SH3D, and holds it across `RendererSwap.swap` and `renderer.refresh()`.
  - `prewarm` runs `RendererCommand.inFolder(installRoot/renderer, INSTALL_FOLDER).prewarmArgv()` with the setup's extra environment (empty in the product), parses each line with `JsonReader`, and on Stop calls `destroy()`, then `destroyForcibly()` after 5 s.
  - `install.lock` is taken with `tryLock` for the whole install.
  - `RendererSetup.session()` uses `RendererClient.session()`, `RendererPin.load()`, `Platform.current()`, `SunroomFolders.installRoot(System.getenv(), user.home, System.getProperty(INSTALL_PROPERTY))`, `GpuCheck.system()`, and the plugin's version from `ApplicationPlugin.properties`.
- [ ] **Step 4: Run** Step 2, then `./gradlew test`. Expected: PASS.
- [ ] **Step 5: Commit** `git commit -m "RendererInstaller: space, download or file, check, unpack, smoke test, swap under renderer.lock, pre-warm; RendererSetup"`.

### Task 12: Readiness in both controllers; Render on CPU gone (AC-04-2, AC-23-2, BL-232, BL-233)

**Files:**
- Create: `plugin/src/main/java/sh3dgpu/ui/RendererReadiness.java`
- Modify: `GpuPhotoController.java`, `PointsOfViewController.java`, `RenderTexts.java`, `ViewState.java`, `BatchState.java`, `plugin/src/main/java/sh3dgpu/sidecar/RendererMessages.java` (`RendererError.DRIVER_TOO_OLD`, `driver()`), `plugin/src/main/resources/sh3dgpu/plugin/package.properties`
- Test: `plugin/src/test/java/sh3dgpu/ui/RendererReadinessTest.java`, `GpuPhotoControllerTest.java`, `PointsOfViewControllerTest.java`, `plugin/src/test/java/sh3dgpu/plugin/PackagePropertiesTest.java`

**Interfaces:**
- Consumes: `RendererSetup` (Task 11), `GpuCheck.Result`, `RendererCommand.origin()`, `Renderer.refresh()`.
- Produces:
  - `enum RendererReadiness.State { CHECKING, NO_USABLE_GPU, NO_RENDERER, OLDER_RENDERER, WONT_START, INSTALLING, READY, UNAVAILABLE, UNSUPPORTED }` and `enum Offer { NONE, INSTALL, REINSTALL }`.
  - Static deciders:
    - `ofCommand(RendererCommand c, Platform p, RendererPin pin)`: null when the GPU check or the hello must decide;
    - `ofGpuCheck(GpuCheck.Result r, RendererPin pin, Platform p)`;
    - `ofHello(Hello h, RendererCommand c, RendererPin pin, Platform p, String pluginVersion)`;
    - `ofFailure(Throwable f, RendererCommand c)`;
    - `ofRendererError(RendererError e)`: null unless `no-device` or `driver-too-old`.
  - `WONT_START_KEYS = cannotStart, exitedBeforeHello, closedOutputBeforeHello, noHello, notProtocol, notHello, wrongProtocol, startError, noPython`, offering REINSTALL only when `replaceable()`.
  - Getters `state()`, `offer()`, `arguments()`.
  - `ViewState` and `BatchState` gain `RendererReadiness.Offer offer()`. Both controllers gain the constructor parameter `RendererSetup setup` and send `device` `"gpu"`.

- [ ] **Step 1: Write the failing tests.** `RendererReadinessTest`:
  - `test_AC_04_2_no_nvidia_gpu_offers_no_install`;
  - `test_AC_04_2_a_driver_below_the_floor_offers_no_install` (GpuCheck 566.36 against 570.65);
  - an `unknown` check offers INSTALL with the unchecked line;
  - `test_AC_23_2_an_older_renderer_is_offered_the_install` (a hello of 0.14.0 with an INSTALL_FOLDER command; the arguments are `0.8.0`, `0.15.0`, `0.14.0`, plus the pin's MB);
  - a newer one (0.16.0) is READY;
  - a too-old `PROPERTY` renderer is UNAVAILABLE with no offer;
  - each of `WONT_START_KEYS` on an INSTALL_FOLDER command gives WONT_START and REINSTALL, and on a `PROPERTY` command gives UNAVAILABLE;
  - a hello with no GPU is NO_USABLE_GPU;
  - a hello whose driver is 566.36 is NO_USABLE_GPU naming 570.65;
  - `a_hello_driver_that_cannot_be_read_does_not_block` (null, and `"n/a"`), Review Focus 4;
  - `driver-too-old` from a render is NO_USABLE_GPU with no floor named;
  - a null platform is UNSUPPORTED.

  `GpuPhotoControllerTest` and `PointsOfViewControllerTest`, with `ScriptedRenderer` and a fake `RendererSetup` (fake `GpuCheck` Runner, a test pin):
  - each state's `ViewState`/`BatchState`: device line, message, `renderEnabled`, `offer`;
  - `render_on_cpu_is_gone`: the Render label is `Render` for every hello, and the request's `device` is `gpu`;
  - INSTALLING while `setup.installing()` (Render off), and after the change listener fires with the install done, `refresh()` was called, a new hello asked and READY shown, with no new controller (BL-032);
  - the GPU check runs on the worker executor, never on the ui one.

  `PackagePropertiesTest` checks the new keys.
- [ ] **Step 2: Run** `./gradlew test --tests 'sh3dgpu.ui.*' --tests 'sh3dgpu.plugin.PackagePropertiesTest'`. Expected: FAIL.
- [ ] **Step 3: Implement.**
  - `open()`: show CHECKING. Then on the worker, `setup.prepare()`. Then `ofCommand`: null means the hello, when installed, or `setup.checkGpu()`, when not installed and replaceable.
  - INSTALLING overrides every state while `setup.installing()`. A change listener re-runs `open()`'s check when an install ends; `close()` removes it.
  - `renderEnabled()` needs READY. Remove `Key.RENDER_ON_CPU` and `GPU_PHOTO.renderOnCpu`.
  - New keys in `package.properties` (`RENDERER_SETUP.`, read through `RenderTexts`, so both windows say the same):

```properties
RENDERER_SETUP.checking=Checking the GPU\u2026
RENDERER_SETUP.noNvidiaGpu=GPU Photo needs an NVIDIA graphics card, and none was found ({0}).
RENDERER_SETUP.driverTooOld=The NVIDIA driver {0} is too old: GPU Photo needs {1} or later. Update the driver from nvidia.com.
RENDERER_SETUP.driverTooOldRenderer=The NVIDIA driver is too old for the renderer. Update the driver from nvidia.com.
RENDERER_SETUP.noRenderer=GPU Photo needs its renderer: about {0} MB to download, {1} MB on disk.
RENDERER_SETUP.olderRenderer=GPU Photo {0} needs renderer {1}; {2} is installed.
RENDERER_SETUP.gpuUnchecked=The GPU could not be checked ({0}); the renderer checks it after the install.
RENDERER_SETUP.wontStart=The renderer in {0} could not start: {1}. Reinstall it; if it fails again, save a Support file\u2026 and send it.
RENDERER_SETUP.installing=Installing the renderer\u2026
RENDERER_SETUP.unsupported=GPU Photo's renderer runs on Windows (x64) and Linux (x86-64) only.
RENDERER_SETUP.install=Install renderer\u2026
RENDERER_SETUP.reinstall=Reinstall renderer\u2026
```

  - `GPU_PHOTO.noGpu`, `GPU_PHOTO.unavailable`, `GPU_PHOTO.rendererTooOld`, `POINTS_OF_VIEW.noGpu` and `POINTS_OF_VIEW.unavailable` lose "restart Sweet Home 3D" and the CPU sentence.
- [ ] **Step 4: Run** Step 2, then `./gradlew build`. Expected: PASS.
- [ ] **Step 5: Commit** `git commit -m "GPU Photo and points of view: the GPU checked before any download, Install/Reinstall renderer offered, Render on CPU removed (AC-04-2, AC-23-2, BL-232, BL-233)"`.

### Task 13: `InstallWindow`, the dialogs' buttons, the actions

**Files:**
- Create: `plugin/src/main/java/sh3dgpu/ui/InstallWindow.java`, `plugin/src/main/java/sh3dgpu/ui/InstallTexts.java` (Swing-free: installer events into lines)
- Modify: `GpuPhotoDialog.java`, `PointsOfViewDialog.java` (the main button follows `offer()`; Install and Reinstall open the window), `plugin/src/main/java/sh3dgpu/plugin/GpuPhotoAction.java`, `PointsOfViewAction.java` (pass `RendererSetup.session()`; drop the "until SH3D restarts" Javadoc), `package.properties`
- Test: `plugin/src/test/java/sh3dgpu/ui/InstallTextsTest.java`, `PackagePropertiesTest.java`

**Interfaces:**
- Consumes: `RendererInstaller`, `RendererSetup`.
- Produces:
  - `static void InstallWindow.open(Component parent, RendererSetup setup, boolean reinstall)`, on the event thread. There is one window per session: a second call brings it to the front.
  - `InstallTexts`: `String header(RendererPin pin, Platform p)`, `String line(Step s, long done, long total, long elapsedMs, Integer step, Integer count)`, `String failure(InstallFailure f, PinnedZip zip, String release)` and `String outcome(Outcome o, String detail)`.

- [ ] **Step 1: Write the failing tests** (`InstallTextsTest`, exact strings):
  - the header `Renderer 0.15.0: about 167 MB to download, 360 MB on disk` (from a pin with 0.14.0's figures);
  - `Downloading 98 of 167 MB`;
  - `Preparing the GPU… 1:12`, and with a step line (`step` 2 of `count` 8) `Preparing the GPU… 1:12 (step 3 of 8)`;
  - each `InstallFailure.Kind`'s sentence;
  - every download kind ends with the manual route, `Download <file> from <release page> in your browser, then choose Install from a file….`;
  - NOT_PINNED reads `This is not the renderer GPU Photo 0.8.0 needs: <file>`;
  - each `Outcome`'s line, and INSTALLED reads `The renderer is installed.`.
- [ ] **Step 2: Run** `./gradlew test --tests 'sh3dgpu.ui.InstallTextsTest'`. Expected: FAIL.
- [ ] **Step 3: Implement.**
  - The window holds the header, a progress bar, the line, and the buttons Stop, Try again, Install from a file… (a `JFileChooser` filtered to `.zip`) and Close.
  - It runs the installer at once when opened, and its lines follow the installer's events, posted with `EventQueue.invokeLater`. The pre-warm's elapsed time ticks on a Swing `Timer`.
  - `INSTALL_WINDOW.*` keys hold the texts; `InstallWindow.LABEL_KEYS` and `InstallTexts.LABEL_KEYS` go into `PackagePropertiesTest`.
  - The dialogs show `RENDERER_SETUP.install` or `.reinstall` on the main button when `offer()` asks for it. The button's preferred width covers its widest label.
- [ ] **Step 4: Run** `./gradlew build` (unit, integration and packaging). Expected: PASS.
- [ ] **Step 5: Commit** `git commit -m "Install renderer… window, shared by GPU Photo and points of view"`.

### Task 14: Windows tests

**Files:**
- Create: `plugin/src/windowsTest/java/sh3dgpu/install/RendererInstallWinTest.java` (tag `slow`), `plugin/src/windowsTest/java/sh3dgpu/install/ZipServer.java` (a `com.sun.net.httpserver` server over a folder, with a switch that cuts the body once at a byte count), `plugin/src/windowsTest/java/sh3dgpu/install/RendererHolderMain.java` (a child JVM that starts a `RendererClient` on the test root, prints `ready` after `hello`, and ends on stdin's close)
- Modify: `GpuPhotoDialogWinTest.java`, `PointsOfViewDialogWinTest.java`; `plugin/tools/windows_test.sh` (exclude the tag `linux`)

**Interfaces:**
- Consumes: `-Dsunroom.rendererZips=<Windows path of render-core/dist/0.15.0>`. The test root is `%TEMP%\sunroom-wintest\jöb Ω install\`, passed in its own `Properties` as `sunroom.installRoot`, never as a JVM-wide property. `SUNROOM_KERNEL_CACHE` is `<root>\cache\luxcore` (through `RendererCommand.withEnvironment` and the installer's extra environment), and the NVIDIA caches are new empty folders under the root (`OPTIX_CACHE_PATH`, `CUDA_CACHE_PATH`).

- [ ] **Step 1: Write `RendererInstallWinTest`.** It first lists `%LOCALAPPDATA%\Sunroom\renderer` and `%LOCALAPPDATA%\Sunroom\cache` (names, sizes, times); it lists them again at the end and fails on any change. It fails with a hint when the packed pin's `sha256` differs from `sunroom.rendererZips`' manifest. It checks:
  - a download cut at 50 MB, then resumed (the server saw `Range: bytes=50000000-`);
  - the unpack, the smoke test and the swap;
  - a cold pre-warm into the test kernel cache, recording its seconds and `forced`;
  - one Draft render of Example7 at 640 × 480 through `GpuPhotoController`, with a real `RendererClient` on the test root, ending `done` on the GPU;
  - a reinstall refused with IN_USE_OTHER_SH3D while `RendererHolderMain` runs, and the zip kept;
  - after the holder ends, the reinstall from the kept zip succeeds without a request.

  It writes `sunroom.out/p3-5/install.json` (download, unpack, smoke test, swap and pre-warm seconds, `forced`, and the render's first frame), then deletes its root.
- [ ] **Step 2: Extend the dialog tests.** Using scripted renderers and a `RendererSetup` with a fake `GpuCheck`, in the real windows:
  - no GPU: GPU Photo's message, Render off, Use SH3D photo… on, no install button;
  - no renderer: the size line, and **Install renderer…** opens `InstallWindow` with the header; a fake installer finishes and GPU Photo shows Render enabled without reopening;
  - an older renderer: both versions named, Install renderer…;
  - the same three states in the points-of-view window.
- [ ] **Step 3: Run**, after `nvidia-smi` shows the GPU free: `plugin/tools/windows_test.sh --select RendererInstallWinTest --timeout 2400 -Dsunroom.rendererZips="$(wslpath -w render-core/dist/0.15.0)"`, then `--select GpuPhotoDialogWinTest` and `--select PointsOfViewDialogWinTest`. Expected: exit 0 each. Copy `plugin/build/windows-out/p3-5/` to `plugin/build/p3-5-runs/` (the next run empties `windows-out`).
- [ ] **Step 4: Commit** `git commit -m "Windows tests: RendererInstallWinTest (cut and resume, swap, cold pre-warm, a Draft render, the swap refused in use); the dialogs' install states"`.

### Task 15: Linux in WSL (BL-242)

**Files:**
- Create: `plugin/tools/linux_test.sh`, `plugin/src/windowsTest/java/sh3dgpu/install/RendererInstallLinuxTest.java` (tag `linux`)

**Interfaces:**
- Consumes: Task 1's bundle path, its SHA-256 (a constant in the script, checked before each run) and the launcher's variables; `ZipServer`; the fixture room.

- [ ] **Step 1: Write `linux_test.sh [--bundle DIR] [--timeout SECONDS]`.**
  - It checks the bundle's SHA-256 file and builds with `./gradlew windowsTestClasses windowsTestClasspath`.
  - It makes a test HOME under `$TMPDIR/sunroom-linuxtest/` and writes the fixture room package there with `render-core/.venv/bin/python` (`fixturegen.make_package`, 640 × 480).
  - It runs `junit-platform-console-standalone` with the bundle's own `java`, under the variables its launcher sets, selecting `RendererInstallLinuxTest`. It passes `-Dsunroom.rendererZips=render-core/dist/0.15.0`, `-Dsunroom.installRoot=<test HOME>/Sunroom` and `-Dsunroom.fixturePackage=...`, and gives the renderer `HOME=<test HOME>` and `XDG_DATA_HOME=<test HOME>/.local/share`, so LuxCore's cache and `driver.json` land there.
  - It lists `~/.config/luxcorerender.org` and `~/.local/share/Sunroom` before and after, and exits 1 on a change.
  - Exit codes are the launcher's; the test HOME is deleted at the end.
- [ ] **Step 2: Write `RendererInstallLinuxTest`:**
  - an install from `ZipServer`;
  - `python/bin/python3` and `sunroom-render` are 0755;
  - `hello` names 0.15.0, with a GPU;
  - `prewarm` ends `prewarmed` `gpu` true;
  - one Draft render of the fixture package through `RendererClient` ends `done` on the GPU with a `final.png` that is not black.
- [ ] **Step 3: Run**, after `nvidia-smi`: `plugin/tools/linux_test.sh`. Expected: exit 0. Record the figures in the log.
- [ ] **Step 4: Commit** `git commit -m "linux_test.sh: the installer and the Linux renderer under SH3D 7.6.1's own Java in WSL (BL-242)"`.

### Task 16: Records and the checkpoint

**Files:**
- Modify: `docs/protocol-v1.md` (§1 `prewarmed.forced`; the `hello` section's stale "0.8.1" becomes "0.15.0", with history by pointer; §3.2 `preparing-gpu`'s driver-record rule; §4 `driver-too-old`; §9 `SUNROOM_TEST_DRIVER_TOO_OLD`), `docs/decisions.md`, `CLAUDE.md`, `docs/roadmap.html`, `docs/backlog.html`, `docs/phase3-log.md`

- [ ] **Step 1: `docs/decisions.md`** (27 Dec 2026, each with why and alternatives): the wording; the pin and `pin_renderer.py`; the release naming; the test address and its loopback rule; the GPU check and `unknown`; a developer's renderer never replaced; Install from a file…; Reinstall renderer…; `renderer.lock`; the pre-warm's forced fill (and S5's branch); `sunroom.installRoot`; the spike's rulings.
- [ ] **Step 2: CLAUDE.md:**
  - the GPU Photo (use) row gets the install flow and its states;
  - the renderer row is at 0.15.0 (`driver-too-old`, `driver.json`, `forced`);
  - the build row is at 0.8.0 (`Sunroom-0.8.0.sh3p`), and the install row names that file;
  - the Windows row gets `RendererInstallWinTest` (how to run it, about how long) and the dialog tests' new states;
  - a new "Linux install test" row for `linux_test.sh`;
  - `install_windows.sh` is marked the developer's path;
  - the gate check's preflight is at 0.15.0 and 0.8.0.
- [ ] **Step 3: `docs/phase3-log.md`:**
  - the P3-5 section: the spike, the test figures, what changed for the user.
  - "Suhayb's checklist (P3-5)", click by click, in PowerShell and CMD:
    1. Install `Sunroom-0.8.0.sh3p` (SH3D closed; remove the 0.7.0 file).
    2. Start a local server for the zips (exact command), and SH3D with `-Dsunroom.rendererDownload` (exact command, in a new CMD window, every SH3D window closed first).
    3. Open GPU Photo: it offers 0.15.0 over the installed 0.14.0. Install renderer…, watch Downloading, Checking, Unpacking, Testing, Preparing the GPU, then Render.
    4. The manual route: stop the server, Try again, then Install from a file… with the zip.
  - Each verdict is multiple choice (pass, fail, or a note).
- [ ] **Step 4: Roadmap and backlog** (CLAUDE.md "Workflow", with `write_page_data`): P3-5 moves to `done` (`origin` `roadmap plan`); P3-6 becomes `next`; BL-032, BL-232, BL-233, BL-234 and BL-242 are `done`; findings become new items with priority, size and slot; target weeks; a change-log line. `python3 docs/tools/check_pages.py` prints `pages: ok`.
- [ ] **Step 5: Final checks:**
  - `./gradlew build` (unit, integration, `validateTestPackages`, `checkSettingsLedger`);
  - the renderer suite;
  - `graphify update .`.
- [ ] **Step 6: Commit** `git commit -m "P3-5 records: protocol, decisions, CLAUDE.md, the log and Suhayb's checklist; roadmap checkpoint"`. Then the whole-branch review (opus) and the merge question.
