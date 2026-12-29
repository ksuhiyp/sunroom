# Phase 3 Plan 6 (P3-6): Release — design

Date: 28 Dec 2026. Status: **approved by Suhayb on 28 Dec 2026** (builder check §8). Roadmap plan P3-6 (`docs/roadmap.html`), size M, target
2027-W01, the last plan of Phase 3's budget; the gate follows it. Parent design:
`docs/superpowers/specs/2026-12-17-phase3-ship-locally-design.md` (§2 Licences, Listing, Source, Git identity, Public
repo; §4 item 6; §5 R1, R8, R9; §6 P3-6; §7). Backlog: BL-099, BL-202, BL-205, BL-237, BL-243.

## 1. Intent

Phase 3 is the public stills release for the Sweet Home 3D community. Plans P3-1 to P3-5 built the product. P3-6 makes
the repo fit to be public and puts the release where strangers can get it. That covers:

- licences and notices;
- a README and a short user guide;
- a scrub of personal paths;
- the history's email rewritten;
- the repo made public, with a GitHub Release;
- the SourceForge ticket text;
- the checks that feed the gate (R1, R8, R9).

Where things stand on 28 Dec 2026:

- **Repo:** `github.com/ksuhiyp/sunroom` is private. It holds main as pushed on 28 Dec (`205c81d`). No forks, issues or
  releases.
- **Licences:** only `plugin/LICENSE` (GPL-2.0) exists. 146 tracked files carry the header "Licence to be chosen before
  first distribution". Of these, 26 are renderer sources, 43 renderer tests, 17 renderer tools, 30 plugin tools and 28
  audit scripts. The Java sources already carry `SPDX-License-Identifier: GPL-2.0-or-later`.
- **README:** `README.md` is the Phase 0 starter (BL-099). It still calls the renderer a native sidecar, and its setup
  is "unzip, git init, paste `KICKOFF.md`".
- **Zip contents:** the renderer zips carry each Python package's own licence file, and NVRTC's `License.txt`. They
  lack three things: the renderer's own licence; a list of the native libraries pyluxcore and numpy bundle (Open Image
  Denoise, Embree, TBB, the Microsoft C++ runtime, OpenBLAS); and any statement of NVIDIA's terms.
- **History:** 656 of the 860 commits carry the work address in both the author and the committer field; the other 204
  carry `ksuhiyp@gmail.com` in both. No tracked file, commit message or blob of the history contains the work domain.
  That was checked on 28 Dec over all 3,119 blobs, and over the workbook's metadata, which names openpyxl.
- **Personal paths:** 35 tracked files hold them. There are 47 instances of `C:\Users\<owner>`, plus `/home/<owner>` and
  the repo's WSL path `\\wsl.localhost\<distro>\home\<owner>\repos\sh3d\…`.
- **Support file:** the plugin tells the user to save one and "send it", but never says where.

## 2. Decided

| Topic | Decision |
| --- | --- |
| NVRTC (BL-237) | **Accept NVIDIA's terms and ship NVRTC inside the zips as now** (Suhayb, 28 Dec 2026). The notices carry NVIDIA's licence and say that NVRTC is under NVIDIA's terms, not Apache-2.0. The alternative was to have the installer fetch NVIDIA's own package from PyPI; it was set aside (a second download host, P3-5's flow reworked) |
| NVRTC's end-user terms | **(b): a short "Terms for NVRTC" clause in each zip's notices and in the README's licence section** (Suhayb, 28 Dec 2026), as EULA §1.1.2 item 5 asks: NVRTC is NVIDIA's software under the CUDA Toolkit licence; use only as part of this renderer, on a system with an NVIDIA GPU; no copying it out to distribute on its own, no reverse engineering, no removing NVIDIA's notices; U.S. export laws; as is, no NVIDIA endorsement. Claude drafts the final wording and **Suhayb approves it before the zips are built**. (a), the three statements alone, may not meet item 5; (c), an "I accept" step in the Install renderer… window, was set aside (a click for every user, new plugin screens and tests) |
| Going public and the gate | **Publish quietly as a GitHub pre-release before the gate** (Suhayb, 28 Dec 2026, option A). Once the repo is public and v0.9.0 is up as a pre-release, Suhayb's clean-account test installs from the real files, which also proves the GitHub download path (BL-243). The gate becomes Suhayb's go to **announce**: the SourceForge ticket is posted and the pre-release mark dropped. A fix after that ships as a new version. Option B, private until the gate with R1 against a local server, was set aside |
| Old commits on GitHub | **Delete `ksuhiyp/sunroom` and create it again, empty, under the same name, before the rewritten history is pushed** (Suhayb, 28 Dec 2026). Why: GitHub keeps rewritten-away commits reachable by hash, and the repo's own files cite hundreds of old hashes (the roadmap's `commit` fields, `docs/decisions.md`, the phase logs, CLAUDE.md's "commit `0da919f`"). A force-push over the repo would leave the work address readable at `…/commit/<old hash>`. The plugin's download address is unchanged because the name is |
| Support reports | **GitHub Issues**, with an issue template that asks for the support zip. **suhaybapps@gmail.com** is announced in the README, the support window, the issue template and the SourceForge ticket text, for anyone who would rather send their zip privately and for general contact (Suhayb, 28 Dec 2026: "A and announce my email suhaybapps@gmail.com"). The commits keep `ksuhiyp@gmail.com` |
| Order of the work | **Approach A, rewrite first** (Suhayb, 28 Dec 2026; §4) |
| The rewrite's scope | Only the email changes, in **both the author and the committer field**. Names, messages, dates and trees stay. Claude's reading of the parent design's "author email only", stated on 28 Dec and not corrected: every one of the 656 commits carries the work address in both fields, so rewriting only the author would leave it on all of them |
| From the parent design | Plugin GPL-2.0-or-later, renderer Apache-2.0. The whole repo goes public. The history rewrite runs only on Suhayb's explicit OK at that step. Personal paths are scrubbed from the current files, not from history (Suhayb, 17 Dec: the old paths show only the name the commits already carry). The listing is a ticket on SH3D's SourceForge plug-ins tracker. A GitHub Release holds the `.sh3p` and both zips of one version |

## 3. Goals, non-goals, anti-goals

**Goals**

1. A stranger installs from the release page alone: README → `.sh3p` → GPU Photo installs its renderer → an image (R1).
2. The repo is fit to be public (R8). Concretely:
   - every file has a licence by its path;
   - each zip's notices cover everything it bundles;
   - a secrets scan of the whole history is clean;
   - no personal paths remain in the current files;
   - the work address is nowhere on GitHub.
3. The plugin loads in SH3D 7.6.1 and in the latest release, on both platforms (R9).
4. A stranger with a problem knows where to send the support file, and that an issue is public.
5. The gate's evidence is in one page, `docs/phase3-gate.md`, for Suhayb's judgment.

**Non-goals**

- **The announcement page and gallery (BL-231):** after the gate's go.
- **Registration in SH3D's Plugin Manager:** its procedure is unknown.
- **Look work.**
- **CI on GitHub Actions; code signing.**
- **BL-215 and BL-216 (product bugs, P2):** the budget has no room. They stay open, and the gate decides with the rest.

**Anti-goals** (failures even if everything else works)

- The work address readable anywhere on GitHub: an old hash, a cached view, a release asset.
- A published file that differs from what the plugin pins: a re-upload, or a zip rebuilt under the same name.
- A step that cannot be undone taken without Suhayb's OK at that step. These are the rewrite, the repo deletion, a
  push, making the repo public, publishing the pre-release, dropping its mark, and posting the ticket.
- A stranger told to send a file with no address. A stranger's home or images in a public issue that they did not
  choose to attach. The zip already leaves those out unless ticked.

## 4. Approaches

Five choices were laid out with Suhayb on 28 Dec 2026, one at a time.

- **NVRTC:**
  - **A. Ship it, accepting NVIDIA's terms (picked).**
  - B. Fetch it from PyPI during Install. This would be a second host, and P3-5's flow reworked.
- **Going public and the gate:**
  - **A. A quiet pre-release before the gate (picked).** Its cost: the repo and files are visible before the gate,
    though nobody is told.
  - B. Private until the gate. R1 would be "from the release files" only by way of a local server, and the GitHub path
    would first be tried once the release is public.
- **Old commits:**
  - **Recreate the repo (picked).**
  - Force-push over it. The old commits, with the work address, would stay reachable by hash.
- **Support reports:**
  - **A. Issues, plus the announced address (picked as A with the address).**
  - B. Issues plus the commit address.
- **Order of the work.** Each zip's `renderer/build-info.json` records the commit it was built from (the Windows zip of
  0.15.0 names `0340274…`). The rewrite changes every hash, so the release files must be built after it.
  - **A. Rewrite first (picked).** Rewrite, recreate and push (still private), then do the work on a branch, build and
    merge, then go public. Every hash in the release is a commit of the public history: the zips' recorded commit, the
    tag, the roadmap's P3-6 entry. The rewrite runs once, with nothing else in flight. Its cost: the steps that cannot
    be undone come first, before the rest is reviewed.
  - B. Rewrite last. It leaves the irreversible steps to the end, but builds the release twice. Its final build would
    come after the reviews, and P3-6's own commits would be rewritten too.

## 5. Design

### 5.1 The sequence

Steps 1 to 3 and 6 to 10 run on main and are the coordinator's. Each step marked **[OK]** waits for Suhayb's OK at that
moment, and the plan writes it as a stop.

1. **Backup.**
   - Make a `git bundle` of every ref, in a folder outside the repo, on this machine only. It holds the work address and
     is never pushed. This is the way back.
   - Delete the local branch `chore/flatten-repo`. It was merged into main on 3 Dec, so nothing is lost.
   - The repo has no tags.
2. **Rewrite [OK].**
   - Tool: `git filter-repo`, run user-locally through uv.
   - An email callback maps the work address to `ksuhiyp@gmail.com`, in both author and committer.
   - Checks that must pass:
     - the same number of commits;
     - every new commit's tree hash equals its old commit's;
     - no commit header carries the work domain;
     - messages and trailers unchanged, except the commit hashes inside them. filter-repo updates those by default
       (for example "Roadmap: P3-5 merged as 5eebfde" names the new hash), and the check lists every such change. File
       contents are untouched, so the hashes cited in the docs stay old, which is what the map is for.
   - filter-repo's commit map (old full hash → new) is committed as `docs/history/commit-map.txt`. A short
     `docs/history/README.md` beside it says that the docs cite pre-rewrite hashes, and how to look them up there.
   - Commit message: "History: email rewritten; old-to-new hash map".
3. **Recreate the repo [OK].**
   - Suhayb deletes `ksuhiyp/sunroom`, in the browser (Settings → Delete this repository) or by
     `! gh auth refresh -h github.com -s delete_repo` and then letting Claude run `gh repo delete`.
   - Claude runs `gh repo create ksuhiyp/sunroom --private`, pushes main [OK], and sets `origin`.
   - Check: a sample of old hashes is not found on GitHub through `gh api repos/ksuhiyp/sunroom/commits/<hash>`. The
     sample includes `0340274`, `5eebfde`, `205c81d` and `0da919f`.
4. **Branch `p3-6-release`** from the new main, in a worktree: the work of §5.2 to §5.6, subagent-driven as P3-5 was.
5. **Release build on the branch.**
   - Before it: Suhayb approves the wording of the "Terms for NVRTC" clause (§2). The plan writes this as a stop.
   - The renderer 0.15.1 zips (`build_zips.py`, from the committed tree).
   - The pin (`pin_renderer.py --release-tag v0.9.0`).
   - The plugin 0.9.0 `.sh3p`.
   - The scans of §5.6, clean.
   - The task reviews and the final whole-branch review.
   - Merge on Suhayb's OK, then push [OK].
6. **Tag `v0.9.0`** at the merge commit and push it [OK]. Two conditions: the tag's tree equals the tree the `.sh3p` was
   built from, and the zips' recorded commit is an ancestor of the tag. `release_check.py` (§5.6) checks both.
7. **Public [OK].**
   - `gh repo edit --visibility public`.
   - Settings: description, topics, Issues on, Wiki off, private vulnerability reporting on.
8. **Pre-release [OK].**
   - `publish_release.py` uploads the following to a pre-release `v0.9.0`, with `docs/release/v0.9.0.md` as its notes:
     - the `.sh3p`;
     - both zips;
     - the manifest;
     - a `SHA256SUMS` file.
   - It then downloads every asset back from its public URL and compares the size and SHA-256 with the pin and the
     manifest. Exit 1 on any difference.
   - A published name is never given different bytes. A fix is a new version.
9. **Checks against the real files** (§5.7) and **Suhayb's checklists** (§5.8). These are the plan's own acceptance
   checks, so a failure here is not a finding for a later plan. Claude's call (builder check):
   - **A fix that is small and inside this design** is made in P3-6 and published as a new pre-release, v0.9.1. The
     failed check and Suhayb's checklists then run on v0.9.1. `release_check.py` and `publish_release.py` take the
     version from the pin, so a second version needs no change to them.
   - **A fix that needs a design of its own** goes to Suhayb as a finding. An example is a certificate bundle for Java
     8u202 (§5.7). The gate then judges with the failure known.
   - **A superseded pre-release stays up.** Its notes gain a line pointing to the newer one. Nobody was told about it,
     deleting it gains nothing, and its plugin still finds its own renderer.
10. **Records and the gate page** (§5.9). Then the gate. On Suhayb's go:
    - Suhayb posts the SourceForge ticket from their own account;
    - Claude drops the pre-release mark [OK];
    - the roadmap's `gatePassed` is set (CLAUDE.md, The gate).

    A no-go adds one fix plan, which ships as v0.9.1.

### 5.2 Licences (R8)

- **Layout (Claude's call): REUSE.**
  - `LICENSES/Apache-2.0.txt` and `LICENSES/GPL-2.0-or-later.txt`.
  - `REUSE.toml` gives every file its licence by path: `plugin/**` GPL-2.0-or-later, everything else Apache-2.0.
  - Material quoted from others keeps its own licence, and `docs/audit/README.md` says so. Example: SH3D 7.6.1's source
    lines cited in `docs/audit/`, under GPL-2.0-or-later.
  - `reuse lint` (user-local through uv) must pass.
- **Copies where tools look for them.**
  - `plugin/LICENSE` stays; the build packs it into the `.sh3p`.
  - New `render-core/LICENSE` (Apache-2.0), packed into the zips as `renderer/LICENSE`.
  - A root `LICENSE` names the split and points to both texts.
- **Headers.** The 146 "Licence to be chosen…" lines become an SPDX line plus the existing copyright line ("Copyright
  (C) 2026 Suhayb"), by path: Apache-2.0 outside `plugin/`, GPL-2.0-or-later in `plugin/tools/`. The rule's wording in
  `docs/decisions.md` (the renderer's file header) is updated to match.
- **No copied code in the renderer.** `render-core/` reproduces formulas of SH3D's `PhotoRenderer` and SunFlow, cited by
  line, but must carry no copied code. Its licence depends on that. The builder inspects it and records the inspection
  in `docs/decisions.md`. Anything that looks copied stops the plan and goes to Suhayb.

### 5.3 Notices in the zips (R8, BL-237)

`build_zips.py` writes two files into each zip: `renderer/LICENSE` and `renderer/THIRD-PARTY-NOTICES.txt`. The notices
are generated at build time from the tree being zipped:

- **Python:** python.org's embeddable build on Windows, python-build-standalone on Linux. Its version and licence, the
  path of its licence file in the zip, and python-build-standalone's own notes on the libraries it bundles.
- **Every wheel** in `site-packages`: name, version, the licence from its `METADATA`, and the paths of its licence files.
- **Every native library bundled inside a wheel.** Examples: pyluxcore's Open Image Denoise, Embree, TBB and Microsoft
  C++ runtime DLLs; numpy's OpenBLAS; on Linux, whatever its wheels bundle.
  - Each is listed from a table in `build_zips.py` that maps file-name patterns to project, licence and source URL.
  - **A library that matches no row fails the build**, so a new one cannot slip in.
  - Upstream `NOTICE` files (Apache-2.0 §4(d)) are kept and referenced.
- **Full licence texts, not links (Claude's call, builder check).** BSD, MIT and FreeType ask that their text travel
  with the binary, and a URL does not do that. Every row therefore carries its licence's full text in the zip.
  - A text that a wheel does not already carry is fetched from upstream at the bundled version and pinned by SHA-256.
    pyluxcore's dist-info, for example, holds only its own COPYING and AUTHORS.
  - Such texts are kept in the repo under `render-core/notices/` and copied into the zips. `REUSE.toml` gives each text
    its own licence.
  - Where a wheel's own licence file already reproduces its bundled libraries' texts, the row points to it. Pillow's may
    do this for FreeType, HarfBuzz, libtiff, xcb and the rest; the builder checks.
- **Libraries linked into pyluxcore's extension** do not show up as files, so the unknown-file rule cannot catch them.
  Examples are Boost and the image and colour libraries LuxCore builds in. They are found from the dependency build of
  LuxCore 2.10.1's wheels (LuxCoreRender's own dependency recipe). Each is listed with its text, and the source of the
  list is recorded in the notices. If this research outgrows the plan, the builder stops and says so rather than ship
  a partial list.
- **NVRTC, a section of its own.** It says:
  - NVIDIA's CUDA runtime compiler (NVRTC) 12.8 is distributed unmodified under the NVIDIA CUDA Toolkit End User
    License Agreement, whose text is in the zip (`…/nvidia_cuda_nvrtc_cu12-12.8.93.dist-info/License.txt`);
  - it is not under Apache-2.0;
  - it is there only for this renderer's use.

  That last point is the EULA's §1.1.2 item 2 (`docs/audit/p3-4-spike/s7_driver.md` §5).

  It is followed by the **"Terms for NVRTC" clause** of §2, in the wording Suhayb approved. The README's licence
  section carries the same clause.

`test_build_zips.py` gains tests: every wheel and native library of a built tree appears in the notices, and an unknown
library fails. The build stays byte-identical for the same commit.

**Renderer 0.15.1:**

- The version changes (in `pyproject.toml` and `__version__`), and the zips gain the licence and the notices. No code
  changes. The protocol and images are unchanged.
- `MIN_RENDERER` stays "0.15.0".
- The pin names 0.15.1. So GPU Photo offers the update over a 0.15.0 in its own folder (`RendererReadiness` compares
  with the pin), and a developer's 0.15.0 is still accepted.

### 5.4 README, user guide and release texts (BL-099)

- **`README.md` for strangers.** It covers:
  - what GPU Photo is, in one paragraph;
  - what it needs:
    - an NVIDIA GPU, with a driver of at least 570.65 on Windows or 570.26 on Linux;
    - Windows 10 or 11 x64, or Linux x86-64;
    - SH3D 7.4 or later (tested on 7.6.1, and on 7.5's Linux bundle);
    - about 167 MB to download and 360 MB on disk;
    - no admin rights;
  - the install in a few steps;
  - where to get help: Issues, or the address for a private zip;
  - the licences, with the "Terms for NVRTC" clause (§2);
  - known limits:
    - the look ships as it is;
    - Fisheye renders as the Default lens;
    - there is no CPU render;
    - the Linux bundle's window with the plugin is checked only on a machine without a GPU (BL-244);
  - "For developers": CLAUDE.md, the roadmap, the backlog, `docs/`.

  `KICKOFF.md` moves to `docs/history/KICKOFF.md`.
- **`docs/user-guide.md`.** Each step is checked in SH3D 7.6.1. How SH3D installs a `.sh3p` is read from
  `vendor/`, not assumed. It covers:
  - installing the plugin;
  - installing the renderer (Install renderer…, Stop, Try again, Install from a file… for a proxy or no network, where
    it goes);
  - GPU Photo:
    - size, Proportions, and Date and time;
    - the quality presets and Custom;
    - Ceiling lights;
    - Render and Stop;
    - Brightness;
    - Save…;
  - GPU photos at points of view;
  - each message (no GPU, old driver, too large, not enough memory, textures shrunk, ran out of memory) and what to do;
  - Support file… and where to send it;
  - uninstalling: the plugin file, and `%LOCALAPPDATA%\Sunroom` or `~/.local/share/Sunroom`.
- **Images in either:** optional. They may show only a home whose rights are clear, such as one made for the guide. No
  golden home may appear: `golden/README.md` notes that the gallery states no licence.
- **`docs/release/v0.9.0.md`:** the release notes. What it is, what it needs, the install, the known limits, the
  checksums.
- **`docs/release/sourceforge-ticket.md`:** the ticket's title and text, the `.sh3p` to attach, the link to the
  release, the contact address. Suhayb posts it at the gate's go.
- **GitHub files.**
  - `.github/ISSUE_TEMPLATE/problem.yml`, a form. It asks for the SH3D version, the system, the GPU, what happened, and
    the support zip attached. Its first line says that issues are public, and gives the address for a zip sent
    privately.
  - `.github/ISSUE_TEMPLATE/config.yml` with the contact link.
  - `SECURITY.md`: report security problems privately, by GitHub's private reporting or to the address.

### 5.5 Plugin changes (plugin 0.9.0)

- **Where to send.** The support window's intro (`GPU_PHOTO.support.intro`), `RENDERER_SETUP.wontStart` and any other
  "send it" text get three things:
  - the Issues page;
  - the address;
  - that an issue is public.

  The plain-word rule applies (`docs/decisions.md`, 22 Dec 2026).
- **BL-202, the redaction gaps.** Each spelling listed in the item is redacted, with a test per spelling: the 8.3 short
  name, `/mnt/c/Users/Name`, `\uXXXX` escapes of a non-ASCII name, `\Users\Name` with no drive, and `%5C`-encoded paths.
  The user name alone is hidden in the zip's text files. The support window says what is still not hidden.
- **BL-205, plain words.** One pass over `package.properties`:
  - the `why.*` texts lose the protocol's words ("hello", "protocol v1", "bye");
  - the advice "After installing the renderer, restart Sweet Home 3D." is no longer shown when an installed renderer
    crashed;
  - the "Details:"/"Reason:" last-parameter rule stays.
- Unit tests for each. The Windows dialog tests are updated where they assert a changed text.
- `gate_check.py`'s preflight wants plugin 0.9.0. Its renderer minimum stays 0.15.0.

### 5.6 Scans and the path scrub (R8)

**`release_check.py`.** One JSON report; exit 1 on any failure. It runs three times: before the merge, before
publishing, and against the published assets. It checks:

1. **Secrets.** gitleaks scans the whole history and the working tree.
   - gitleaks is a user-local binary, its release pinned by SHA-256, as the JDK was.
   - Each finding is either a false positive, listed with its reason in an allow file, or a real secret. A real secret
     stops the release and goes to Suhayb, because the history's file contents are not rewritten.
2. **Personal data in the tracked files.** Each of these fails the check:
   - a `/home/<user>/` path;
   - a `\\wsl.localhost\<distro>\home\` path;
   - a `C:\Users\<real name>` path (the invented names of test fixtures, such as `Alice` and `ABCDEF`, are allowed by
     list);
   - an email outside an allow list. The list: `ksuhiyp@gmail.com`, `suhaybapps@gmail.com`, `noreply@anthropic.com`,
     addresses inside upstream licence texts, and `example.invalid`.
3. **The work domain.** Absent from every commit header, every tracked file, every blob of the history, and every
   release asset. The zips and the `.sh3p` are unpacked and scanned.
4. **`reuse lint`** is clean.
5. **The notices** cover every wheel and native library of the built zips: the build's check, run again on the files.
6. **The assets match the pin.** Each one's size and SHA-256 equal the pin's and the manifest's. The tag conditions of
   §5.1 step 6 hold.

**Path scrub, current files only.**

- `C:\Users\<owner>` becomes `%USERPROFILE%`, or `C:\Users\<user>` where a literal path reads better.
- `/home/<owner>` becomes `~`.
- `\\wsl.localhost\<distro>\home\<owner>\repos\sh3d` becomes `<repo>`. CLAUDE.md defines it once, as the repo's folder as
  Windows sees it.
- Suhayb's own Win+R paths move to Claude's local memory, not the repo.
- The JSON run records under `docs/audit/` are scrubbed the same way.

### 5.7 Checks against the real release

- **BL-243, the real download.**
  - `RealDownloadWinTest` runs in SH3D's own Windows Java. It is tagged `network` and left out of `windowsTest`.
  - The plugin's own download code fetches the pinned Windows zip from the pin's real URL, through GitHub's redirect to
    its file host, into a temporary folder. It checks the size and SHA-256, then deletes the file.
  - On Linux, the same runs in the Java of the Linux bundle (1.8.0_202), as a mode of `linux_test.sh` against the real
    URL.
  - **Risk:** 8u202's trust store dates from January 2019. It may lack the authority that GitHub's file host uses
    today, or a TLS feature it needs. §5.10's spike finds out before the release. If it fails, the Linux route is
    Install from a file…, documented in the guide, and the remedy goes to Suhayb as a finding before the gate. One
    option is a certificate bundle the plugin carries, which would need its own design.
- **R9.**
  - The existing `PluginLoadingIT` with 7.6.1, plus the latest SH3D release. Confirm which at the plan: 7.6.1 still
    appears to be the latest on 28 Dec 2026.
  - On Linux, the newest Linux bundle there is: 7.5's per ruling R46, unless a newer one exists. Headless in
    `linux_test.sh`, and with its window on Suhayb's other Linux machine (§5.8).

### 5.8 Suhayb's checklists (R1, R5, R9)

They are written click by click in `docs/phase3-log.md` as "Suhayb's checklist (P3-6)", in CMD and PowerShell forms
where a command is needed. The verdicts are asked as multiple choice.

1. **Suhayb's own account.**
   - Install plugin 0.9.0 from the pre-release page.
   - GPU Photo offers the renderer update from GitHub (0.14.0 → 0.15.1). Install it.
   - Render a Draft and Save.

   This replaces P3-5's checklist, which can still be run earlier. With 0.15.1 installed, BL-245 no longer holds.
2. **A clean Windows account (R1).**
   - Suhayb creates a local Windows account. That needs admin rights, so it is Suhayb's step.
   - Sign in. Download the `.sh3p` from the release page in the browser and install it into SH3D. SH3D is installed for
     all users.
   - Open a home. Install renderer…, render a Draft, Save, then Support file….
   - Suhayb deletes the account afterwards.
3. **The other Linux machine, no NVIDIA GPU (R5, and R9 on Linux with a window).**
   - SH3D's Linux bundle and the `.sh3p`.
   - GPU Photo says there is no NVIDIA GPU, before any download. Render is off, and Use SH3D photo… opens SH3D's photo.

The Linux install with a GPU is checked under WSL by `linux_test.sh`, against the real URL, headless. The gate page says
so (parent design §7).

### 5.9 Records

- **`docs/decisions.md`:**
  - the decisions of §2, with the NVRTC acceptance;
  - the rewrite: date, counts, the map;
  - the recreated repo;
  - REUSE;
  - the support route;
  - the renderer inspection of §5.2.
- **CLAUDE.md:**
  - the Licences and Distribution rows;
  - Commands rows: `release_check.py`, `publish_release.py`, the real download tests, the `<repo>` placeholder;
  - the versions, 0.9.0 and 0.15.1;
  - the preflight.
- **`docs/protocol-v1.md`:** renderer 0.15.1, with no protocol change.
- **`docs/phase3-gate.md`:** R1 to R9, each with its check, its evidence and its result. R1's rows are filled from
  Suhayb's checklist answers.
- **Roadmap and backlog:**
  - P3-6 done;
  - BL-099, BL-202, BL-205, BL-237 and BL-243 done;
  - BL-245 done once Suhayb's own install reaches 0.15.1;
  - new items in;
  - the gate next.
- **Claude's memory:** the commit hashes it cites, mapped to the new ones.

**On approval of this design:** BL-202 and BL-205 are slotted into P3-6 (`planned`). The roadmap's P3-6 `items` gain
them, and the change log gets a line. Both are P2 items marked "before the public release", so by the Workflow's
priority rule they go into this plan.

### 5.10 Spike (first task, before step 2)

Throwaway; the results go in the plan's ledger and `docs/decisions.md`.

1. **The download path.** From SH3D's Windows Java and from the Linux bundle's Java 1.8.0_202, fetch a public GitHub
   release asset through the same redirect chain. `build_zips.py` already downloads python-build-standalone's assets,
   so one of those will do. This tells, before the rewrite, whether BL-243's risk is real.
2. **The rewrite, dry run.** On a scratch clone: run the filter-repo callback, the tree-equality check and the map. The
   real rewrite on main then repeats a tested procedure.

## 6. Constraints

- **CLAUDE.md's hard rules.**
  - Rule 7: gitleaks, git-filter-repo and reuse are user-local, with no admin rights, as the JDK and Ant are.
  - Never edit `vendor/`.
  - Never edit the requirements workbook. Its metadata carries no work identity (checked 28 Dec).
- **Every outward step waits for Suhayb's OK at that step** (§5.1).
- **A published name never gets different bytes.**
- **The backup bundle of the old history stays on this machine.**
- **No test writes into the user's real Sunroom folders, kernel cache or `~/.config/luxcorerender.org`.**
- **One GPU job at a time, with `nvidia-smi` checked first.**
- **The plugin stays Java 8-compatible (`--release 8`).** Its download code uses only the JDK.

## 7. Left to the builder

- Where `release_check.py` and `publish_release.py` live.
- The exact globs of `REUSE.toml`.
- The notices' format.
- The wording of the README, the guide, the release notes, the ticket and the issue template, and their images (§5.4's
  rule on rights).
- How BL-202 matches the user name alone without hiding ordinary words.
- The repo's description and topics.
- Test names and tags, and the task split.

## 8. Builder check (28 Dec 2026)

A fresh reviewer read this design as its builder and asked three questions.

1. **The end-user terms that NVIDIA's EULA §1.1.2 item 5 asks for.** Suhayb's to answer, and answered: (b), a short
   clause in the notices and the README, its wording approved before the zips are built (§2, §5.1 step 5, §5.3).
2. **How complete the notices must be.** Two gaps: licence texts for bundled libraries the wheels do not carry, and
   libraries linked into pyluxcore's extension, which leave no file to find. Settled as Claude's call: full texts
   pinned and carried, and the linked libraries found from LuxCore's dependency recipe, or a stop if that outgrows the
   plan (§5.3).
3. **A failure while v0.9.0 is a public pre-release, before the gate.** Settled as Claude's call: a small fix inside
   this design ships as v0.9.1 within P3-6; one that needs its own design goes to Suhayb as a finding; superseded
   pre-releases stay up (§5.1 step 9).
