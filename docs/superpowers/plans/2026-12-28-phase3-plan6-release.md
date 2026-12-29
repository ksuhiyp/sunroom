# P3-6 Release Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Status:** approved by Suhayb on 28 Dec 2026, with the "Terms for NVRTC" wording as written; subagent-driven on branch `p3-6-release`.

**Goal:** Make the repo fit to be public and publish v0.9.0 as a quiet GitHub pre-release for the gate. In order:

1. Rewrite the history's email.
2. Recreate the GitHub repo empty.
3. On a branch: licences, notices, the NVRTC terms, README and user guide, the path scrub, BL-202, BL-205, and the scan
   and publish tools.
4. Build the release and merge.
5. Make the repo public, publish the pre-release, and check against the real files.

**Architecture:**

- **Coordinator only.** The history rewrite (Task 2), the repo's recreation (Task 3) and every step after the merge
  run on main, one at a time. Each outward step waits for Suhayb's OK at that moment. Subagents never push, publish, or
  run `gh`.
- **The branch.** The in-repo work runs on branch `p3-6-release`, subagent-driven.
- **The notices.** A new module, `render-core/tools/notices.py`, writes the zips' notices from the tree being zipped,
  against a pinned catalogue in `render-core/notices/`.
- **The release tools.** `plugin/tools/release_check.py` runs every R8 scan. `plugin/tools/publish_release.py` uploads
  the release and reads it back.

**Tech Stack:** Python 3.13 (render-core venv; the release tools use the standard library plus `gh` and `git`), pytest;
Java 8 bytecode (JDK 11 toolchain, Gradle on Temurin 21), JUnit 5; user-local `git-filter-repo`, `reuse` (both through
`uvx`, versions pinned with `==`) and `gitleaks` (binary pinned by SHA-256).

**Spec:** `docs/superpowers/specs/2026-12-28-phase3-plan6-release-design.md` (approved 28 Dec 2026). Every §x below is
the spec's. Executors read both.

## Global Constraints

- **Versions.**
  - Renderer **0.15.1**, in `render-core/pyproject.toml` and `sunroom_render.__version__`.
  - Plugin **0.9.0**, in `plugin/build.gradle.kts`.
  - `GpuPhotoController.MIN_RENDERER` stays **"0.15.0"**.
  - `plugin/tools/gate_check.py`: `MIN_RENDERER` stays "0.15.0", and `PLUGIN_VERSION` becomes **"0.9.0"**.
- **Release naming.**
  - Tag `v0.9.0`, published as a GitHub **pre-release**.
  - Asset URL: `https://github.com/ksuhiyp/sunroom/releases/download/v0.9.0/<file>`.
  - Page: `https://github.com/ksuhiyp/sunroom/releases/tag/v0.9.0`.
  - Release title: "Sunroom 0.9.0".
- **Where to send.**
  - Issues: `https://github.com/ksuhiyp/sunroom/issues`, written `github.com/ksuhiyp/sunroom/issues` in the plugin's texts.
  - Contact: `suhaybapps@gmail.com`.
  - Commit identity: `ksuhiyp@gmail.com`.
- **The work address and its domain appear in no committed file** (code, tests, allow lists, this plan). Tools read
  them from `~/.config/sunroom-release/forbidden.txt`, which Task 2 writes from the old history: one string per line,
  mode 600, outside the repo. A tool that needs the file and finds it missing exits 2 and names the file. It never
  skips the check.
- **Licences by path.**
  - `plugin/**` is GPL-2.0-or-later; everything else is Apache-2.0.
  - Python and TOML headers read `# SPDX-License-Identifier: <id>`, then `# Copyright (C) 2026 Suhayb.`
  - Java headers stay as they are.
- **Email allow list** (everything else found in a tracked file fails):
  - `ksuhiyp@gmail.com`, `suhaybapps@gmail.com`, `noreply@anthropic.com`;
  - any address in `*.example.invalid` or `example.com`;
  - addresses inside upstream licence texts (`LICENSES/`, `render-core/notices/texts/`, `plugin/LICENSE`).
- **Personal-path replacements** in the current files:
  - `C:\Users\<owner>` → `%USERPROFILE%`, or `C:\Users\<user>` where a literal path reads better, in every spelling:
    `\`, `\\`, `/`, `/mnt/c/Users/<owner>`;
  - `/home/<owner>` → `~`;
  - `\\wsl.localhost\<distro>\home\<owner>\repos\sh3d` → `<repo>`.

  Invented test names stay: `Alice`, `Al`, `ABCDEF`, `Name`, `x`.
- **The "Terms for NVRTC" clause, verbatim.** Suhayb approved this wording with the plan on 28 Dec 2026. Any change made after that
  needs Suhayb's OK before Task 12 builds the zips. It lives in `render-core/notices/nvrtc-terms.txt`, and is copied
  byte for byte into each zip's notices and the README's licence section:

  ```
  Terms for NVRTC

  This renderer includes NVIDIA's CUDA runtime compiler (NVRTC), version 12.8, unmodified. NVRTC is NVIDIA's
  software. It is licensed under the NVIDIA CUDA Toolkit End User License Agreement, whose full text is the
  License.txt file in the nvidia_cuda_nvrtc_cu12-12.8.93.dist-info folder of the renderer's site-packages, and not under the Apache
  License 2.0 that covers the rest of the renderer. Using NVRTC means accepting these terms:

  - Use NVRTC only as part of this renderer, on a system with an NVIDIA GPU.
  - Do not copy NVRTC out of this renderer to distribute it on its own, and do not sublicense it.
  - Do not reverse engineer, decompile or disassemble NVRTC, and do not remove NVIDIA's copyright or other notices.
  - Do not use NVRTC in a system whose failure could cause injury, death or catastrophic loss.
  - NVRTC is subject to U.S. export control and sanctions laws: do not export it or use it where those laws forbid.
  - NVIDIA provides NVRTC "as is", without warranty. NVIDIA does not sponsor or endorse this project.
  ```
- **Outward steps** (a push, `gh` writes, deleting or recreating the repo, making it public, publishing, editing the
  release) are the coordinator's, each on Suhayb's OK at that step. A published asset name never gets different bytes;
  a fix is a new version.
- **CLAUDE.md rules.**
  - Rule 1: never edit `vendor/`.
  - Rule 7: tools are user-local, with no admin rights.
  - Rule 9: no secrets.
  - Never edit the requirements workbook.
  - **No test writes into the user's `%LOCALAPPDATA%\Sunroom`, kernel cache, `~/.config/luxcorerender.org` or
    `~/.local/share/Sunroom`.**
  - One GPU job at a time; run `nvidia-smi` before each GPU step and wait if another program uses the GPU.
- **The plugin stays Java 8** (`--release 8`), JDK only. User-facing texts follow the plain-word rule
  (`docs/decisions.md`, 22 Dec 2026). A `{n}` that carries Java or system text is the last parameter, after "Details:"
  or "Reason:".
- **Byte-identical builds.** `build_zips.py` stays byte-identical for the same commit. Every file the zips are built
  from is in `WATCHED`.
- **Records.** Results go in `docs/phase3-log.md`, new section "## P3-6: release". Surprises become rulings
  (`R`-numbered, in `docs/decisions.md`).
- **Subagents.** They return their report (at most 40 lines) as their final message, never as a file.
- **Models.**
  - sonnet for Tasks 1, 4, 5 and 7 to 13;
  - opus for Task 6 (the notices research) and the final whole-branch review;
  - Tasks 2 and 3 are the coordinator's.

## Review Focus

1. **A wheel whose licence file has an unusual name or place** (`licenses/` subfolder, `LICENSE.md`, `COPYING`,
   `License.txt`, `AUTHORS` only). Expected: found wherever the dist-info keeps it, and a wheel with no licence file at
   all fails the build. Test: Task 6, `test_licence_files_are_found_in_any_dist_info_layout` and
   `test_a_wheel_without_a_licence_file_fails_the_build`.
2. **A user name that is also part of ordinary words** (`Al` in "Also", "alpha"), or one that is not ASCII (`Jöhn Ω`,
   written `J\u00f6hn` in JSON). Expected: hidden as a whole word only, in each spelling. A name under 3 letters is not
   hidden alone, and the window says so. Test: Task 8, `userNameIsHiddenAsAWholeWordOnly` and
   `aNonAsciiUserNameIsHiddenInItsJsonEscapedSpelling`.
3. **A personal path in a spelling other than the plain one** (`C:\\Users\\<owner>`, `C:/Users/<owner>`,
   `/mnt/c/Users/<owner>`, any case). Expected: `release_check.py` finds each spelling. Test: Task 10,
   `test_every_spelling_of_a_personal_path_is_found`.
4. **GitHub's redirect to a signed URL with encoded characters** (`%2F`, `=` and `&` in the query). Expected: the
   download follows it unchanged and verifies. Test: Task 11, `aRedirectToASignedUrlWithEncodedCharactersIsFollowed`
   (local server).
5. **`publish_release.py` run a second time, or against a release that already holds an asset of that name.**
   Expected: the same bytes are skipped, different bytes are refused with exit 1, and nothing is overwritten. Test:
   Task 11, `test_an_existing_asset_with_other_bytes_is_refused` and
   `test_a_second_run_with_the_same_files_uploads_nothing`.

---

### Task 1: Spike: the download from SH3D's Java, and the rewrite's dry run (§5.10)

On main, before Task 2. Throwaway scripts and figures. No stop points: a failure is recorded and goes to Suhayb at
Task 2's stop.

**Files:**
- Create: `docs/audit/p3-6-spike/README.md` (each check, how to run it again, its figures)
- Create: `docs/audit/p3-6-spike/RealFetch.java` (a `main` that calls `sh3dgpu.install.Download`)
- Modify: `docs/phase3-log.md` (new section "## P3-6: release", subsection "### Spike")

- [ ] **Step 1: S1, Windows.** Run `RealFetch` in SH3D's own `runtime\bin\java.exe`, with the plugin's classes on the
  class path.
  - It fetches the Linux python-build-standalone archive that `build_zips.PYTHONS["linux-x86_64"]` pins, with its
    size and SHA-256 from the cached copy in `~/.cache/sunroom-render`, following GitHub's redirects.
  - It uses `new Download(URI, false, "Sunroom/spike")` and `fetch(tempDir, new PinnedZip(...), progress, () -> false)`.
  - Record: verified or not, the bytes, the seconds, and the exception text if any.
- [ ] **Step 2: S2, Linux.** Run the same in the Java of `~/.local/opt/SweetHome3D-7.5/runtime/bin/java` (1.8.0_202),
  headless, from WSL. If it fails on trust or TLS, record the exception and the server's certificate chain
  (`openssl s_client -showcerts` against the redirect's host).
- [ ] **Step 3: S3, the rewrite's dry run.**
  - Clone into the scratchpad: `git clone --no-local <repo> <scratch>/rewrite-dry`.
  - Write a mailmap to the scratchpad (never the repo). It maps every author or committer email that is not
    `ksuhiyp@gmail.com`, read from `git log --format='%ae%n%ce' | sort -u`, to `ksuhiyp@gmail.com`.
  - Run `uvx git-filter-repo==<current version> --force --mailmap <file>`.
  - Check, and record each result:
    1. the same number of commits;
    2. the sequence of `%T` trees is identical, old and new;
    3. `git log --format='%ae%n%ce' | sort -u` prints only `ksuhiyp@gmail.com`;
    4. every message line that changed differs only in commit hashes (list them);
    5. `.git/filter-repo/commit-map` has one line per commit.

  Record the `git-filter-repo` version used. Delete the scratch clone.
- [ ] **Step 4: Commit** `git commit -m "P3-6 spike: the real download from SH3D's Java; the rewrite's dry run"`.

### Task 2: The history's email rewritten (coordinator, §5.1 steps 1 and 2)

**STOP before Step 3.** Show Suhayb Task 1's figures (S1, S2, S3), then ask: "Rewrite the email of every commit on
main in this repo from the old work address to ksuhiyp@gmail.com, in author and committer?"

- [ ] **Step 1: Preconditions.** `git status` clean on main; `git worktree list` shows only main; no tags.
  `git branch -d chore/flatten-repo` (merged 3 Dec).
- [ ] **Step 2: The way back.** Run `git bundle create ~/backups/sh3d-before-rewrite-20261228.bundle --all`, then
  `git bundle verify` on it. It stays on this machine.
- [ ] **Step 3: Rewrite in place** with S3's mailmap procedure and version: `uvx git-filter-repo==<S3's version>
  --force --mailmap <scratch file>`.
- [ ] **Step 4: Verify.** Clone the bundle into the scratchpad, then run S3's five checks old against new. Any
  difference stops the plan; restore from the bundle.
- [ ] **Step 5: `~/.config/sunroom-release/forbidden.txt`** (mode 600): the old address, and its domain with the `@`.
- [ ] **Step 6: The map.**
  - Copy `.git/filter-repo/commit-map` to `docs/history/commit-map.txt`, keeping its header and using LF line endings.
  - Write `docs/history/README.md`, short. The docs and logs cite commit hashes from before 28 Dec 2026; look an old
    hash up in `commit-map.txt` (old in the first column, new in the second). Only the commit email changed, so files
    and trees are the same.
  - Commit `git commit -m "History: email rewritten; old-to-new hash map"`.
- [ ] **Step 7: Claude's memory.** Map the hashes the memory files cite (for example `5eebfde` and `205c81d`) to the
  new ones.

### Task 3: The GitHub repo recreated, and the worktree (coordinator, §5.1 steps 3 and 4)

- [ ] **Step 1: STOP for Suhayb.** Suhayb deletes `github.com/ksuhiyp/sunroom` in one of two ways:
  - in the browser (Settings → Danger zone → Delete this repository);
  - by running `! gh auth refresh -h github.com -s delete_repo`, then giving Claude the OK to run
    `gh repo delete ksuhiyp/sunroom --yes`.

  Confirm that `gh repo view ksuhiyp/sunroom` fails.
- [ ] **Step 2: Create and push.**
  - `gh repo create ksuhiyp/sunroom --private --disable-wiki`.
  - `git remote add origin https://github.com/ksuhiyp/sunroom.git`.
  - **STOP:** ask "Push main of this repo to the new private GitHub repository ksuhiyp/sunroom?"
  - Then `git push -u origin main`.
- [ ] **Step 3: Old hashes gone.**
  - Look up the old full hashes of `0340274`, `5eebfde`, `205c81d` and `0da919f` in `docs/history/commit-map.txt`.
  - For each, `gh api repos/ksuhiyp/sunroom/commits/<old>` must fail with "No commit found".
  - For one mapped new hash, the same call must succeed.
- [ ] **Step 4: The worktree.**
  - Branch `p3-6-release`, worktree `.claude/worktrees/p3-6-release`: run
    `git worktree add -b p3-6-release .claude/worktrees/p3-6-release main`, then EnterWorktree by path.
  - Symlink `vendor`, `.venv`, `golden/scenes`, `plugin/tools/gltf-validator/node_modules` and
    `golden/local-scenes.json` from the main checkout.
  - Give the worktree its own `render-core/.venv` from the lock (CLAUDE.md "Renderer tests").
  - Baseline: the renderer suite passes apart from the known flakes, and `./gradlew build` passes.

### Task 4: Licences (§5.2)

**Files:**
- Create: `LICENSES/Apache-2.0.txt`, `LICENSES/GPL-2.0-or-later.txt` (`uvx reuse==<version> download Apache-2.0
  GPL-2.0-or-later`), `REUSE.toml`, `LICENSE` (root: which licence covers which path, and where each text is),
  `render-core/LICENSE` (the Apache-2.0 text), `docs/audit/README.md` (quoted material keeps its own licence)
- Modify: the 146 files whose header reads "Licence to be chosen before first distribution" (find them with
  `git grep -l "Licence to be chosen"`); `render-core/pyproject.toml` (`license = "Apache-2.0"`,
  `license-files = ["LICENSE"]`); `docs/decisions.md` (the renderer's file-header rule); `.gitattributes` if needed
- Test: `plugin/tools/test_licences.py`

- [ ] **Step 1: Write the failing test** `plugin/tools/test_licences.py`. It runs `git grep` and `uvx reuse lint` from
  the repo root:
  - `test_no_file_still_says_licence_to_be_chosen`: `git grep -l "Licence to be chosen"` prints nothing.
  - `test_reuse_lint_passes`: exit 0. It skips with a message when `uvx` is absent.
  - `test_plugin_files_are_gpl_and_the_rest_apache`: `uvx reuse spdx` (or `reuse lint --json`) gives
    `plugin/tools/gate_check.py` GPL-2.0-or-later, and `render-core/sunroom_render/engine.py` and
    `docs/tools/check_pages.py` Apache-2.0.
- [ ] **Step 2: Run** `render-core/.venv/bin/pytest -q plugin/tools/test_licences.py`. Expected: three FAILs.
- [ ] **Step 3: Write the licence files and replace the headers** by path. One header line becomes two:
  `# SPDX-License-Identifier: Apache-2.0` (GPL-2.0-or-later under `plugin/`), then `# Copyright (C) 2026 Suhayb.`
  - `REUSE.toml` gives `plugin/**` GPL-2.0-or-later and everything else Apache-2.0, and keeps any file's own SPDX
    header.
  - Task 6's catalogue texts are added in Task 6.
- [ ] **Step 4: The renderer inspection** (§5.2). Read `render-core/sunroom_render/` for code translated from SH3D or
  SunFlow, as opposed to a formula reproduced and cited.
  - Record the finding in `docs/decisions.md` (28 Dec 2026): the files read, and what is a cited formula.
  - Anything that looks copied: report BLOCKED with the lines, and do not continue.
- [ ] **Step 5: Run** the test file. Expected: PASS. Then run the renderer suite and `./gradlew build`.
- [ ] **Step 6: Commit** `git commit -m "Licences: GPL-2.0-or-later for plugin/, Apache-2.0 for the rest (REUSE); SPDX headers"`.

### Task 5: The path scrub, `<repo>`, KICKOFF (§5.6, BL-099)

**Files:**
- Modify: every tracked file holding a personal path (35 on 28 Dec), including `CLAUDE.md`, the phase logs, the plans
  and the JSON run records under `docs/audit/`
- Move: `KICKOFF.md` → `docs/history/KICKOFF.md` (`git mv`)

- [ ] **Step 1: List the hits.** `git grep -n -I -i -E '(home/<owner>|users[\\/]+<owner>|wsl\.localhost[\\/]+arch)'` →
  save the count.
- [ ] **Step 2: Replace** them as Global Constraints say.
  - CLAUDE.md defines `<repo>` once, in the Commands table: "the repo's folder as Windows sees it, for example
    `\\wsl.localhost\<distro>\home\<user>\repos\sh3d`". Its Win+R lines then read `<repo>\docs\roadmap.html` and the
    like.
  - In a JSON run record, only the path string changes, and the JSON must still parse.
- [ ] **Step 3: Verify.** Step 1's command prints nothing. Every changed `.json` parses (`python3 -m json.tool` on
  each). `python3 docs/tools/check_pages.py` prints `pages: ok`.
- [ ] **Step 4: Commit** `git commit -m "Personal paths scrubbed from the current files; <repo> placeholder; KICKOFF.md to docs/history"`.
  The coordinator then saves Suhayb's real Win+R paths in Claude's memory.

### Task 6: Notices in the zips (§5.3, BL-237)

**Files:**
- Create: `render-core/tools/notices.py`, `render-core/notices/catalogue.json`, `render-core/notices/texts/*.txt`,
  `render-core/notices/nvrtc-terms.txt` (Global Constraints, verbatim), `render-core/tests/test_notices.py`
- Modify: `render-core/tools/build_zips.py`: `stage()` writes `renderer/LICENSE` (from `render-core/LICENSE`) and
  `renderer/THIRD-PARTY-NOTICES.txt`. `WATCHED` gains `render-core/LICENSE`, `render-core/notices` and
  `render-core/tools/notices.py`.
- Modify: `REUSE.toml` (each text in `render-core/notices/texts/` under its own licence)

**Interfaces:**
- Produces:
  - `notices.render(renderer: Path, platform: str, catalogue: Path) -> bytes`. The notices file for the tree under
    `renderer` (the folder that holds `python/`). It raises `build_zips.BuildError` and names, all at once, every
    native library no catalogue row matches and every wheel with no licence file.
  - `notices.native_libraries(renderer: Path, platform: str) -> list[str]`. The paths, relative to `renderer`, of the
    `.dll` and `.so*` files inside `site-packages` that are not a package's own Python extension (`*.pyd`,
    `*.cpython-313*.so`).
  - Task 10 calls `render` on unpacked zips.
- **Catalogue shape** (`catalogue.json`), each entry with `text` (a file in `texts/`) and `sha256` (of that text):
  - `python` rows, by platform;
  - `native` rows: `pattern`, a glob on the file name with the auditwheel or delvewheel `-<hash>` suffix removed; plus
    `project`, `version`, `licence` (SPDX) and `url`;
  - `linked` rows, the libraries inside pyluxcore's extension: `project`, `version`, `licence`, `url`, and `evidence`
    (the recipe's URL and commit, or the strings found in the binary);
  - `nvrtc`: the path of NVIDIA's `License.txt` and of `nvrtc-terms.txt`.

- [ ] **Step 1: Research.** Two parts.
  - Unpack the 0.15.0 zips from `render-core/dist/0.15.0/` (or build with `--dev`). List every native library and
    every wheel's licence files on both platforms.
  - For the linked libraries: find LuxCore 2.10.1's wheel build and its dependency recipe (LuxCoreRender's
    repositories), and check it against the version strings in `pyluxcore.pyd` and `pyluxcore.cpython-313-*.so`.

  Fetch each licence text the zips do not already carry from upstream, at the bundled version, and record its SHA-256.
  Python's own `LICENSE.txt` and python-build-standalone's licence notes are referenced in place. If the linked list
  cannot be established from evidence, or grows past what fits this task, report BLOCKED with what was found (§5.3).
- [ ] **Step 2: Write the failing tests** in `render-core/tests/test_notices.py`. They use a fake renderer tree under
  `tmp_path` with dist-infos and dummy library files.
  - `test_every_bundled_library_and_wheel_is_in_the_notices`: each wheel's name, version, licence and licence path,
    and each library's project and licence, appear in the output.
  - `test_an_unknown_native_library_fails_the_build`: `BuildError` names the file.
  - `test_a_wheel_without_a_licence_file_fails_the_build`.
  - `test_licence_files_are_found_in_any_dist_info_layout`: `licenses/LICENSE`, `LICENSE.txt`, `COPYING` and
    `License.txt` are each found.
  - `test_the_nvrtc_section_carries_the_approved_terms_verbatim`: the bytes of `nvrtc-terms.txt` appear unchanged.
  - `test_a_catalogue_text_whose_hash_differs_fails`.
  - `test_the_notices_are_byte_identical_for_the_same_tree`.
  - `test_UC_23_the_built_zips_are_fully_covered`: for every zip in `render-core/dist/*/`, unpack it and run `render`
    with no error. Skip when there are none.
  - In `test_build_zips.py`: `test_the_watched_paths_are_the_designs` updated, and
    `test_the_stage_writes_the_licence_and_the_notices`.
- [ ] **Step 3: Run** `render-core/.venv/bin/pytest -q render-core/tests/test_notices.py render-core/tests/test_build_zips.py`.
  Expected: the new tests FAIL.
- [ ] **Step 4: Implement** `notices.py`, the catalogue, the texts and `build_zips.py`'s changes. The output is
  sorted plain text, LF, UTF-8, with sections in this order:
  1. the renderer (Apache-2.0, `renderer/LICENSE`);
  2. Python;
  3. the wheels;
  4. the native libraries;
  5. the linked libraries;
  6. NVRTC, with its terms last.
- [ ] **Step 5: Run** Step 3's command. Expected: PASS. Then `uvx reuse lint` passes, and the renderer suite passes.
- [ ] **Step 6: Commit** `git commit -m "Renderer zips carry their licence and full third-party notices, with the Terms for NVRTC"`.

### Task 7: Plugin 0.9.0: where to send, plain words (BL-205), the commit in the `.sh3p`

**Files:**
- Modify: `plugin/src/main/resources/sh3dgpu/plugin/package.properties`, `plugin/build.gradle.kts` (version 0.9.0;
  manifest attribute `Sunroom-Commit`), `plugin/tools/gate_check.py` (`PLUGIN_VERSION = "0.9.0"`), and the tests that
  assert these texts (`plugin/src/test/java/sh3dgpu/sidecar/ReasonTest.java` and others, found with `grep`)

- [ ] **Step 1: Write the failing tests.**
  - In `ReasonTest`: `noReasonTextUsesTheProtocolsWords`. No `GPU_PHOTO.why.*` value contains "hello", "protocol v1"
    or "bye", in any case.
  - New `PackageTextsTest`:
    - `theSupportIntroNamesTheIssuesPageTheAddressAndThatIssuesArePublic`;
    - `wontStartSaysWhereToSendTheSupportFile`;
    - `noTextTellsTheUserToRestartSweetHome3D` (BL-205's second half: no value contains "restart Sweet Home 3D").
  - In `gate_check`'s tests: the preflight wants 0.9.0.
- [ ] **Step 2: Run** `./gradlew test --tests '*ReasonTest' --tests '*PackageTextsTest'` and the gate_check test.
  Expected: FAIL.
- [ ] **Step 3: The texts, exactly:**
  - `GPU_PHOTO.support.intro=This zip file helps to find a problem. Nothing is sent: you save it and send it yourself,
    with a problem report at github.com/ksuhiyp/sunroom/issues (public: anyone can read the report and download the
    file) or by email to suhaybapps@gmail.com to keep it private. Your user folder is written as ~ in its text files.
    It holds:`
  - `RENDERER_SETUP.wontStart=The renderer in {0} could not start. Reinstall it; if it fails again, save a Support
    file\u2026 and send it to github.com/ksuhiyp/sunroom/issues or suhaybapps@gmail.com. Reason: {1}`. It keeps `{1}`
    last. Check the callers' parameter order.
  - `GPU_PHOTO.why.noHello=The renderer did not answer within {0}`
  - `GPU_PHOTO.why.interrupted=Interrupted while waiting for the renderer to answer`
  - `GPU_PHOTO.why.exitedBeforeHello=The renderer exited with code {0} before it answered`
  - `GPU_PHOTO.why.closedOutputBeforeHello=The renderer closed its output before it answered`
  - `GPU_PHOTO.why.notProtocol=The renderer's first answer could not be read. Details: {0}`
  - `GPU_PHOTO.why.lineNotProtocol=The renderer wrote a line that could not be read`
  - `GPU_PHOTO.why.notHello=The renderer's first message was not the answer expected`
  - `GPU_PHOTO.why.wrongProtocol=The renderer is for another version of GPU Photo (it speaks version {0}; this plugin
    needs {1})`
  - `GPU_PHOTO.why.noExitAfterBye=The renderer did not close within {0} when asked: it was ended`

  Add a comment line above any key whose meaning changed.
- [ ] **Step 4: `Sunroom-Commit`.** The jar task writes `Sunroom-Commit: <git rev-parse HEAD>` into
  `META-INF/MANIFEST.MF`, with `-dirty` appended when a tracked file differs from HEAD.
- [ ] **Step 5: Run** Step 2's tests, then the whole `./gradlew build`. Expected: PASS.
  `unzip -p plugin/build/libs/Sunroom-0.9.0.sh3p META-INF/MANIFEST.MF` shows `Sunroom-Commit`.
- [ ] **Step 6: Commit** `git commit -m "Plugin 0.9.0: where to send the support file; plain words in the renderer's reasons (BL-205); the commit in the .sh3p"`.

### Task 8: The support zip's redaction gaps (BL-202)

**Files:**
- Modify: `plugin/src/main/java/sh3dgpu/support/SupportFile.java`: `redact(String text, String userHome)` becomes
  `redact(String text, String userHome, String userName)`. The callers pass `System.getProperty("user.name")`.
- Modify: `package.properties`, new key `GPU_PHOTO.support.notHidden`, shown in the support window under the intro
- Test: `plugin/src/test/java/sh3dgpu/support/SupportFileTest.java`

- [ ] **Step 1: Write the failing tests**, each with home `C:\Users\Jöhn Smith` (or as named) and asserting `~`, or
  `<user>` for the name alone:
  - `redactsTheShortNameOfTheHome`: `C:\Users\JHNSMI~1\AppData\Local\Temp` → `~\AppData\Local\Temp`. The 8.3 name is
    the first 6 letters or digits of the folder name, upper-cased, then `~` and a digit.
  - `redactsTheWslSpellingOfTheHome`: `/mnt/c/Users/Jöhn Smith/x` → `~/x`.
  - `redactsTheDrivelessHome`: `\Users\Jöhn Smith\x` → `~\x`.
  - `redactsAPercentEncodedHome`: `C%3A%5CUsers%5CJ%C3%B6hn%20Smith%5Cx` → `~%5Cx`.
  - `aNonAsciiUserNameIsHiddenInItsJsonEscapedSpelling`: `C:\\Users\\J\u00f6hn Smith` (JSON escape) → `~`.
  - `userNameIsHiddenAsAWholeWordOnly`, with user name `Alice`:
    - "Alice started" → "<user> started";
    - "Malice" is unchanged.
    - With user name `Al`, "Also Al" is unchanged: a name under 3 letters is not hidden alone.
  - The existing redaction tests still pass.
- [ ] **Step 2: Run** `./gradlew test --tests '*SupportFileTest'`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement.** The user name alone is replaced by `<user>`: case-insensitive, Unicode, bounded by
  non-letters and non-digits, only when it has 3 letters or more.
  `GPU_PHOTO.support.notHidden=Your user name is hidden too, unless it is shorter than 3 letters. The names of your
  homes and of other folders are not hidden.`
- [ ] **Step 4: Run** the tests, then `./gradlew build`. Expected: PASS. Update `GpuPhotoDialogWinTest`'s support
  window assertions if they read the window's text.
- [ ] **Step 5: Commit** `git commit -m "Support zip: every spelling of the user folder and the user name hidden (BL-202)"`.

### Task 9: README, user guide, release texts, GitHub files (§5.4, BL-099)

**Files:**
- Modify: `README.md` (rewritten for strangers, §5.4)
- Create: `docs/user-guide.md`, `docs/release/v0.9.0.md` (no checksums; `publish_release.py` adds them),
  `docs/release/sourceforge-ticket.md`, `.github/ISSUE_TEMPLATE/problem.yml`, `.github/ISSUE_TEMPLATE/config.yml`,
  `SECURITY.md`

- [ ] **Step 1: README.md.** It has §5.4's parts in that order. The licence section carries `nvrtc-terms.txt`'s text
  verbatim, inside a fenced block. The needs read: an NVIDIA GPU with driver 570.65 or later (Windows) or 570.26 or
  later (Linux); Windows 10 or 11 x64, or Linux x86-64; SH3D 7.4 or later; about 167 MB to download and 360 MB on disk;
  no admin rights.
- [ ] **Step 2: docs/user-guide.md.** It has §5.4's parts.
  - Find how SH3D 7.6.1 installs a `.sh3p` in `vendor/` and cite it as `vendor/...:LINE` in a comment line at the
    guide's end.
  - Each message is quoted from `package.properties` as it reads after Tasks 7 and 8.
  - Images are optional, and only of a home made for the guide.
- [ ] **Step 3: The release texts.**
  - `v0.9.0.md`: what it is, what it needs, the install steps, the known limits (§5.4), and a pointer to the
    notices in each zip.
  - `sourceforge-ticket.md`: a title, the body text, "attach `Sunroom-0.9.0.sh3p`", the release URL and the contact
    address.
- [ ] **Step 4: GitHub files.**
  - `problem.yml` is a form. Its first markdown block reads: "Issues are public: anyone can read this report and
    download what you attach. To keep your support file private, email it to suhaybapps@gmail.com instead." Its
    fields: SH3D version, system, GPU, what happened, and the support file, as an attachment drop.
  - `config.yml`: `blank_issues_enabled: true`, plus a contact link to the email.
  - `SECURITY.md`: report security problems privately, through GitHub's private reporting or to the address.
- [ ] **Step 5: Verify.** Every relative link in `README.md` and `docs/user-guide.md` resolves to a tracked file (a
  one-off command; Task 10 adds the lasting check).
- [ ] **Step 6: Commit** `git commit -m "README for strangers, user guide, release notes, SourceForge ticket text, issue template (BL-099)"`.

### Task 10: `release_check.py` (§5.6)

**Files:**
- Create: `plugin/tools/release_check.py`, `plugin/tools/release-allow.json` (gitleaks fingerprints with reasons,
  invented test names, extra allowed emails), `plugin/tools/test_release_check.py`
- Modify: `plugin/tools/gate_check.py` (`PYTEST_FILES` gains `test_release_check.py` and `test_licences.py`)

**Interfaces:**
- Consumes: `render-core/tools/notices.py` `render` (Task 6); the pin `plugin/renderer-pin.json`; the manifest.
- Produces:
  - CLI `release_check.py [--forbidden FILE] [--assets DIR] [--tag TAG]`. It prints one JSON object
    `{"checks": {name: {"pass": bool, "findings": [...]}}}`.
  - Exit codes: 0 all pass; 1 a check failed; 2 a tool or the forbidden file is missing.
  - Without `--assets` it runs only the repo checks.
  - `ensure_gitleaks() -> Path`: downloads the pinned gitleaks release into `~/.local/opt/gitleaks-<version>/` after
    a SHA-256 check (constants `GITLEAKS_VERSION`, `GITLEAKS_SHA256`, current at this task).
  - Check names: `secrets`, `personal_paths`, `emails`, `forbidden_history`, `forbidden_assets`, `reuse`, `notices`,
    `assets_match_pin`, `tag`, `links`, `nvrtc_terms`.

- [ ] **Step 1: Write the failing tests**, each check with a pass and a fail case on a temporary git repo or folder:
  - `test_every_spelling_of_a_personal_path_is_found`: `C:\Users\<owner>`, `C:\\Users\\<owner>`, `C:/Users/<owner>`,
    `/mnt/c/Users/<owner>`, `/home/<owner>/x`, `\\wsl.localhost\<distro>\home\<owner>` are each found. `C:\Users\Alice` is
    allowed.
  - `test_an_email_outside_the_allow_list_fails`; `test_an_email_in_an_upstream_licence_text_passes`.
  - `test_the_forbidden_string_in_a_commit_header_a_file_or_an_old_blob_fails`.
  - `test_the_forbidden_string_inside_a_zip_or_sh3p_fails`.
  - `test_a_missing_forbidden_file_exits_2`.
  - `test_an_asset_whose_size_or_hash_differs_from_the_pin_fails`.
  - `test_the_tag_check`. It fails when either condition fails:
    - the `.sh3p`'s `Sunroom-Commit` is an ancestor of the tag, with an identical tree;
    - each zip's `build-info.json` commit is an ancestor of the tag, with no change to `build_zips.WATCHED` paths
      between them.

    A `-dirty` commit fails.
  - `test_a_broken_relative_link_in_the_readme_or_guide_fails`.
  - `test_the_readme_carries_the_nvrtc_terms_verbatim`.
  - `test_a_gitleaks_finding_not_in_the_allow_file_fails`, with gitleaks's JSON report faked.
- [ ] **Step 2: Run** `render-core/.venv/bin/pytest -q plugin/tools/test_release_check.py`. Expected: FAIL.
- [ ] **Step 3: Implement.** The forbidden-string scan covers:
  - commit headers (`git log --format='%an%n%ae%n%cn%n%ce'`);
  - every blob of `git rev-list --objects --all`, as bytes;
  - each asset, and each member of each zip.

  `reuse` runs as `uvx reuse==<version> lint`. gitleaks runs as `gitleaks git --report-format json` over the history,
  plus `gitleaks dir` over the working tree.
- [ ] **Step 4: Run** the tests. Expected: PASS. Then `release_check.py` on the branch, with no assets. Expected:
  exit 0, or real findings, which are fixed or allowed with a reason. Any secret found in the history stops the plan
  and goes to Suhayb.
- [ ] **Step 5: Commit** `git commit -m "release_check.py: secrets, personal data, the work address, licences, notices, pin and tag"`.

### Task 11: `publish_release.py`, the real download test, BL-243

**Files:**
- Create: `plugin/tools/publish_release.py`, `plugin/tools/test_publish_release.py`,
  `plugin/src/windowsTest/java/sh3dgpu/install/RealDownloadNetTest.java`
- Modify: `plugin/src/test/java/sh3dgpu/install/DownloadTest.java`, `plugin/tools/windows_test.sh` (`--exclude-tag
  network` unless `--select` names the class), `plugin/tools/linux_test.sh` (option `--real-download`)

**Interfaces:**
- Produces:
  - `publish_release.py publish --tag v0.9.0 --assets DIR --notes docs/release/v0.9.0.md [--dry-run]`:
    1. runs `release_check.py --assets DIR --tag TAG` and stops on a failure;
    2. `gh release create TAG --prerelease --verify-tag --title "Sunroom 0.9.0" --notes-file <notes plus a checksum
       table>`, or uses the release if it exists;
    3. uploads each asset with `gh release upload` and never `--clobber`; an asset already there with the same size
       and SHA-256 is skipped, and one with different bytes exits 1;
    4. uploads `SHA256SUMS`;
    5. downloads every asset back from its public URL without authentication, and compares.
  - `publish_release.py final --tag TAG` drops the pre-release mark.
  - `publish_release.py supersede --tag OLD --by NEW` adds a line to OLD's notes.
  - All `gh` calls go through one injectable runner, so that tests fake it.

- [ ] **Step 1: Write the failing tests.**
  - `test_an_existing_asset_with_other_bytes_is_refused`.
  - `test_a_second_run_with_the_same_files_uploads_nothing`.
  - `test_publish_stops_when_release_check_fails`.
  - `test_the_read_back_compares_size_and_hash`, against a local http server.
  - `test_the_notes_gain_the_checksum_table`.
  - Java `DownloadTest.aRedirectToASignedUrlWithEncodedCharactersIsFollowed`. A local server answers 302 with
    `Location: http://127.0.0.1:<port>/file?X-Amz-Signature=a%2Fb%3D&response-content-disposition=attachment%3B%20filename%3Dz.zip`.
    The fetched URL arrives with its query unchanged, and the zip verifies.
- [ ] **Step 2: Run** the pytest file and `./gradlew test --tests '*DownloadTest'`. Expected: FAIL.
- [ ] **Step 3: Implement**, including `RealDownloadNetTest`, tagged `network`.
  - It takes the pin's zip for `Platform.current()` and runs `Download.fetch` against the pin's real URL (no test
    address) into a temporary folder.
  - It asserts size and SHA-256 equal the pin's, and deletes the folder.
  - It writes `sunroom.out/p3-6/real-download.json`: platform, `java.version`, bytes, seconds.
  - `linux_test.sh --real-download` runs that class in the Linux bundle's Java. It needs no zips, no fixture and no
    GPU, and keeps the user-folder listing.
- [ ] **Step 4: Run** Step 2's tests. Expected: PASS. `./gradlew build` passes. `windows_test.sh` without
  `--select` does not run `RealDownloadNetTest`.
- [ ] **Step 5: Commit** `git commit -m "publish_release.py; the real download test from SH3D's Java (BL-243)"`.

### Task 12: The release build: renderer 0.15.1, zips, pin, `.sh3p`

**Files:**
- Modify: `render-core/pyproject.toml`, `render-core/sunroom_render/__init__.py` (`0.15.1`), the test that checks the
  version, `plugin/renderer-pin.json` (written by the tool)

- [ ] **Step 1: Renderer 0.15.1.** Change the version and run the renderer suite. Commit
  `git commit -m "Renderer 0.15.1: licence and notices in the zips, no code change"`.
- [ ] **Step 2: Zips.** `render-core/.venv/bin/python render-core/tools/build_zips.py --platform all` →
  `render-core/dist/0.15.1/`. Unpack each zip and confirm `renderer/LICENSE` and `renderer/THIRD-PARTY-NOTICES.txt`.
- [ ] **Step 3: The pin.** `render-core/.venv/bin/python render-core/tools/pin_renderer.py --manifest
  render-core/dist/0.15.1/sunroom-renderer-0.15.1-manifest.json --release-tag v0.9.0`. The pin names 0.15.1, and its
  URLs are under `v0.9.0`. Commit `git commit -m "Pin renderer 0.15.1 at v0.9.0"`.
- [ ] **Step 4: Build and regressions.**
  - `./gradlew build`: the pin-manifest test runs against `dist/0.15.1`, and `PluginLoadingIT` covers R9 on 7.6.1.
  - Check `nvidia-smi`, then run `windows_test.sh --select RendererInstallWinTest
    -Dsunroom.rendererZips=<Windows path of render-core\dist\0.15.1>`.
  - Then `plugin/tools/linux_test.sh`.
  - Both exit 0.
- [ ] **Step 5: R9's latest SH3D.** Check sweethome3d.com's version history. If a release newer than 7.6.1 exists:
  - fetch its `SweetHome3D.jar` into `~/.local/opt/`;
  - run `PluginLoadingIT` with `-Psunroom.sh3dJar=<it>`;
  - record the result.

  Either way, record the version checked. Do the same for Linux. If a Linux bundle newer than 7.5 exists (ruling R46),
  unpack it user-locally and run `linux_test.sh --bundle <it>`. Otherwise record that 7.5's is the newest.
- [ ] **Step 6: Assets folder and check.**
  - Copy the `.sh3p` and `render-core/dist/0.15.1/*` into `plugin/build/release/v0.9.0/`, which is git-ignored.
  - Run `release_check.py --assets plugin/build/release/v0.9.0`. Exit 0, except `tag`, which is checked after the
    merge.

### Task 13: Records

**Files:**
- Modify: `docs/decisions.md`, `CLAUDE.md`, `docs/protocol-v1.md`, `docs/phase3-log.md`, `docs/roadmap.html`,
  `docs/backlog.html`
- Create: `docs/phase3-gate.md`

- [ ] **Step 1: `docs/decisions.md`** (28 Dec 2026, each with why and alternatives):
  - the six decisions of §2;
  - the rewrite: counts, tool version, the map;
  - the recreated repo;
  - REUSE and the headers;
  - the renderer inspection (Task 4);
  - the notices catalogue and the linked-library evidence;
  - the NVRTC terms;
  - the support route;
  - `Sunroom-Commit`;
  - the forbidden file;
  - the spike's rulings.
- [ ] **Step 2: CLAUDE.md.**
  - The Licences row names REUSE and the split.
  - The Distribution row says public, with releases on GitHub.
  - The build row moves to 0.9.0 (`Sunroom-0.9.0.sh3p`) and the renderer row to 0.15.1.
  - The gate check's preflight is at 0.15.0 and 0.9.0.
  - New Commands rows: "Release check" (`release_check.py`, the forbidden file, the exit codes), "Publish a release"
    (`publish_release.py` and its three subcommands, coordinator only, on Suhayb's OK), and "Real download test"
    (`windows_test.sh --select RealDownloadNetTest`, `linux_test.sh --real-download`).
- [ ] **Step 3: `docs/protocol-v1.md`:** renderer 0.15.1, no protocol change.
- [ ] **Step 4: `docs/phase3-log.md`.**
  - The P3-6 section: the spike, the notices, the scans' results, the test figures.
  - "Suhayb's checklist (P3-6)", click by click in CMD and PowerShell, with multiple-choice verdicts. Its three parts
    are §5.8's: Suhayb's own account (update to 0.15.1 from GitHub), a clean Windows account, and the other Linux
    machine.
- [ ] **Step 5: `docs/phase3-gate.md`.** R1 to R9, each with its check, evidence (file or run) and result. The rows
  that wait for the steps after the merge or for Suhayb's checklist read "pending", naming what fills them.
- [ ] **Step 6: Roadmap and backlog**, with `write_page_data`.
  - BL-099, BL-202, BL-205 and BL-237 become `done`.
  - New items go in, with priority, size and slot.
  - A change-log line: "P3-6 in-repo work done; the release steps follow on main".
  - **P3-6 stays `next` (ruling).** The checkpoint moves to the records commit after the release steps, because P3-6
    goes on after its merge (§5.1 steps 6 to 9).

  `python3 docs/tools/check_pages.py` prints `pages: ok`.
- [ ] **Step 7: Final checks.** `./gradlew build`, the renderer suite, `release_check.py` (repo checks), then
  `graphify update .`.
- [ ] **Step 8: Commit** `git commit -m "P3-6 records: decisions, CLAUDE.md, the log, Suhayb's checklist, the gate page"`.

### After the branch (coordinator, §5.1 steps 5 to 10)

- [ ] **Step 1: Final review and fix wave.** The whole-branch review runs on opus, followed by its fix wave. If
  `plugin/` changed after Task 12, rebuild the `.sh3p` and copy it into the assets folder. If a `WATCHED` path
  changed, rebuild the zips and the pin, which means a new Task 12 Step 3 commit. Then run
  `release_check.py --assets ~/backups/sunroom-release/v0.9.0`.

  **The release assets folder is `~/backups/sunroom-release/v0.9.0/`** (ruling R-fr1, final review), outside any worktree, not
  Task 12 Step 6's `plugin/build/release/v0.9.0/`: removing the worktree deletes its ignored files, and the zips cannot
  be rebuilt with the same bytes. It holds the GPU-tested zips, the manifest and the `.sh3p`.
- [ ] **Step 2: STOP. Merge.** Ask: "Merge branch p3-6-release into main locally?" Merge with `--no-ff`, run
  `release_check.py`. Before the worktree is removed, the coordinator moves the plan's SDD workspace
  (`.superpowers/sdd/2026-12-28-phase3-plan6-release/`) into the main checkout's `.superpowers/sdd/`. Then remove the
  worktree and delete the branch.
- [ ] **Step 3: STOP. Push and tag.** Ask: "Push main and the tag v0.9.0 (on the merge commit) to the private GitHub
  repository ksuhiyp/sunroom?" Before asking, make the tag locally (`git tag v0.9.0`) and run
  `release_check.py --assets ~/backups/sunroom-release/v0.9.0 --tag v0.9.0`, which must exit 0. On the OK, run
  `git push origin main v0.9.0`.
- [ ] **Step 4: STOP. Public.** Ask: "Make the GitHub repository ksuhiyp/sunroom public?"
  - `gh repo edit ksuhiyp/sunroom --visibility public --accept-visibility-change-consequences`.
  - Description "GPU photo rendering for Sweet Home 3D (NVIDIA)", topics `sweethome3d`, `luxcorerender`, `rendering`,
    `nvidia`.
  - Issues on.
  - `gh api -X PUT repos/ksuhiyp/sunroom/private-vulnerability-reporting`.
- [ ] **Step 5: STOP. Pre-release.** Ask: "Publish v0.9.0 as a GitHub pre-release on ksuhiyp/sunroom with the .sh3p,
  both renderer zips, the manifest and SHA256SUMS?" Then run `publish_release.py publish --tag v0.9.0 --assets
  ~/backups/sunroom-release/v0.9.0 --notes docs/release/v0.9.0.md`. It must exit 0, read-back included.
- [ ] **Step 6: Real download (BL-243).** Run `windows_test.sh --select RealDownloadNetTest` and
  `linux_test.sh --real-download`. Record the figures. A failure follows §5.1 step 9.
- [ ] **Step 7: Suhayb's checklists.** Suhayb runs "Suhayb's checklist (P3-6)". A failure follows §5.1 step 9.
- [ ] **Step 8: The records commit on main.**
  - `docs/phase3-gate.md` filled in.
  - The roadmap checkpoint: P3-6 moves to `done`, with `origin` `roadmap plan`, `commit` the merge commit, `merged`
    the day. No plan is `next`, so the gate is.
  - BL-243 done; BL-245 done if Suhayb's own install reached 0.15.1.
  - Target weeks and the change log.
  - `pages: ok`.
  - Commit `git commit -m "Roadmap: P3-6 merged as <hash>; release v0.9.0 up as a pre-release; the gate is next"`.
  - **STOP:** ask "Push main to ksuhiyp/sunroom?"
- [ ] **Step 9: The gate.** Suhayb judges with `docs/phase3-gate.md`. On Suhayb's go:
  - Suhayb posts the SourceForge ticket from their own account;
  - **STOP:** ask "Drop the pre-release mark of v0.9.0 on ksuhiyp/sunroom?" Then run
    `publish_release.py final --tag v0.9.0`;
  - set the roadmap's `gatePassed` (CLAUDE.md, The gate).

  On a no-go, Claude adds one fix plan, which ships as v0.9.1.
