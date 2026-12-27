# Phase 3 — Ship locally: the public stills release (design)

Date: 17 Dec 2026. Phase 3's design and plan budget, **approved by Suhayb on 17 Dec 2026** (CLAUDE.md, Workflow: no Phase 3 plan
starts before that). Phase 2's gate passed on 15 Dec 2026 (`a90fa27`); its open items are Phase 3's backlog.

## 1. Intent

Phase 3 is for **the Sweet Home 3D community**. The goal is **public usage**: strangers install GPU Photo from SH3D's
plugin listing and render their own homes on their own PCs, with no one helping (Suhayb, 16 Dec 2026).

The phase ends with a **public release of stills**. Video comes after it, in a phase of its own, still before the cloud
MVP (Suhayb chose "release stills first", 16 Dec). So the 28 Nov 2026 decision (video in Phase 3, before the cloud) is
kept in spirit: video stays ahead of the cloud and moves one phase later.

This changes the distribution path in CLAUDE.md's decisions table ("personal POC first; then one-click cloud service")
to: personal POC → **public local release** → video → cloud. To be recorded in `docs/decisions.md` on approval.

## 2. Decided in the conversation (16–17 Dec 2026, Suhayb)

| Topic | Decision |
| --- | --- |
| Audience | The SH3D community; success is public usage |
| Look | Released **as it is** at the Phase 2 gate, the accepted eye fails included. No Phase 3 plan is spent on look work; the look items stay in the backlog |
| Order | Stills release first (presets, failure handling, renderer delivery, points of view, release), video after it |
| Licences | Plugin **GPL-2.0-or-later** (it runs in SH3D's JVM on SH3D's GPL classes). Renderer (`render-core/`) **Apache-2.0** (a separate process over stdin/stdout; LuxCore and OIDN are Apache-2.0). The Waqf General Public License was considered and set aside: Debian and Fedora class it as non-free (a field-of-endeavour restriction), it is not GPL-compatible, and its binding text is the Arabic one |
| Listing | The `.sh3p` is listed through a ticket on SH3D's SourceForge plug-ins tracker (`sourceforge.net/p/sweethome3d/plug-ins`); registration in SH3D's Plugin Manager is a later step whose procedure is not known |
| Source | **The whole repo goes public** (it is 3.8 MB, 473 files; `vendor/`, `golden/scenes/` and `golden/local-scenes.json` are git-ignored) |
| Git identity | The repo's git config uses `ksuhiyp@gmail.com` from 17 Dec 2026 (set). The 656 earlier commits carry the work address; rewriting the history is a step of the release plan, run only on Suhayb's explicit OK at that point (§6, P3-6). It rewrites **the author email only**; personal paths are scrubbed from the current files, not from history (Suhayb, 17 Dec: the old paths show only the name the commits already carry) |
| Public repo | A **private GitHub repo is created now**: `github.com/ksuhiyp/sunroom` (created 18 Dec 2026, the git remote `origin`, nothing pushed yet; its Releases are the download address the plugin build carries); it goes public at the release plan, after the history rewrite. Until then the install flow is tested against a local server (Suhayb, 17 Dec) |
| Renderer delivery | **Approach A**: the plugin installs the renderer (§4) |

## 3. Goals, non-goals, anti-goals

**Goals**

1. A stranger with an NVIDIA GPU on Windows 10/11 or Linux installs the `.sh3p`, opens Tools → GPU Photo…, accepts
   the renderer install, and gets an image, without admin rights, a terminal or this repo.
2. A stranger without an NVIDIA GPU (or on a driver too old for LuxCore's CUDA) is told so plainly, before any
   download, and pointed to SH3D's own photo (SunFlow or YafaRay); GPU Photo offers no CPU render (Suhayb, 18 Dec
   2026: “if no GPU is available there is no point in using GPU Photo”; this is AC-04-2 as written).
3. Nothing the renderer does (a crash, a full GPU, a huge home, a Stop at the wrong moment) takes SH3D down or touches
   the open home.
4. When it does go wrong, the user can send one file that holds what is needed to diagnose it.
5. Presets the designer understands, a custom setting, and photos at points of view, so it covers what SH3D's own
   Create photo and Create photos at points of view do (video aside).
6. The repo is fit to be public: licences, notices, a README for strangers, no secrets, no personal paths.

**Non-goals (this phase)**

- Look work: the accepted eye fails (CW1, CW5, CW6, CW7, MT1, MT4, IQ6 and the rest) stay in the backlog.
- Video (its own phase next), the cloud (after it).
- macOS; AMD and Intel GPUs; rendering on the CPU in GPU Photo (such machines use SH3D's own photo).
- Translations: the dialog ships in English, with its texts in `.properties` files so translators can add languages.
- Registration in SH3D's Plugin Manager (later, once the procedure is known).
- A signed Windows installer (approach A has none).

**Anti-goals (a failure even if it works)**

- Any telemetry or phoning home. The only network use is the renderer download, started by the user from the dialog.
  There is no update check and no “latest” endpoint: a renderer update arrives only as “this plugin needs renderer X:
  install it”, and a plugin update arrives through the listing (Claude's call, builder check).
- Needing admin rights, a system-wide install, or a driver/CUDA install by the plugin (CLAUDE.md hard rule 7 holds for
  users too: the plugin never installs drivers; it names the driver needed).
- Writing to the user's home file, or deleting anything outside Sunroom's own marked folders.
- A first run that hangs without saying why (the about 2 min kernel compile must show progress and be stoppable).

## 4. Renderer delivery (approach A)

**Approaches considered** (Suhayb picked A, 16 Dec):

- **A. The plugin installs the renderer.** First use of GPU Photo with no renderer: “GPU Photo needs its renderer
  (about 400 MB). Install?” The plugin downloads the platform's zip from the repo's GitHub Releases, checks its SHA-256
  against the value pinned in the plugin build, unpacks it into the user's own folder, then warms the GPU kernels with
  progress. An update is the same flow: a new plugin names the renderer version it needs and offers it. One step, no
  admin rights. Costs: download, resume and unpack code in the plugin, and a release build that makes the zips.
- **B. A separate installer per platform** (an Inno Setup per-user `.exe`, a Linux script), linked from the dialog.
  Less plugin code, but two downloads, more ways to mismatch versions, and SmartScreen warnings on an unsigned `.exe`.
- **C. The renderer inside the `.sh3p`.** Rejected: SH3D loads the plugin file into its JVM, and a 400 MB plugin is
  slow to load and too big for the plug-in tracker.

**Today:** `render-core/tools/install_windows.sh` (WSL-only, a developer tool) builds `%LOCALAPPDATA%\Sunroom\renderer`
(379 MB installed: embedded Python 3.13, pinned wheels, `sunroom_render`, `sunroom-render.cmd`), swaps it in after
smoke tests, and pre-warms kernels. `RendererCommand.locate` already finds `python/python.exe` (Windows) or
`bin/python` (a Linux venv) in `SunroomFolders.rendererRoot`. (27 Dec 2026, P3-4: the Linux zip's Python is `python/bin/python3`, started with `-I`; see the P3-4 design §5.9.) `GpuPhotoController.MIN_RENDERER` refuses an old renderer
with “Update the renderer, then restart Sweet Home 3D.”

**What A needs (decided here):**

1. **A release build** that makes one self-contained renderer zip per platform (Windows x64; Linux x86-64 with an
   embedded or relocatable Python, so no system Python is needed), with a manifest (renderer version, platform,
   SHA-256, size). It runs from the repo, reproducibly, from pinned inputs (BL-033's pinned transitive dependencies).
2. **The plugin's install and update flow** in GPU Photo: offer, download with progress and resume, verify the pinned
   SHA-256, unpack into a new folder and swap it in after a smoke test (the `renderer.new` pattern of
   `install_windows.sh`), pre-warm with progress and Stop, then render. A failed or cancelled install leaves the old
   renderer (or none) as it was. The plugin pins exactly one renderer version and its hashes per platform.
3. **A kernel cache that survives** updates and `%TEMP%` cleaners (BL-033), so an update does not cost the 2 min
   compile again unless LuxCore changed.
4. **Finding a renderer installed while SH3D runs** (BL-032) and the mismatch message (AC-23-2) become part of the
   same flow: the dialog re-checks on open and offers the update itself instead of “restart Sweet Home 3D”.
5. **The no-GPU path** (Suhayb, 18 Dec 2026; AC-04-2): before offering the download, the plugin checks for an
   NVIDIA GPU and a new enough driver itself (no 400 MB download to find out). Without one, GPU Photo says why (no
   NVIDIA GPU, or the driver is too old and which version is needed), Render is disabled, and **Use SH3D photo…**
   (which opens SH3D's own photo, SunFlow or YafaRay) is the offered action. An installed renderer that reports no
   usable GPU (a driver that disappeared) is handled the same way. Phase 1's **Render on CPU** is removed from the
   dialog; the renderer keeps its CPU device for the developer tools and tests.
7. **When the download cannot be made** (no network, a proxy, an old JRE whose CA store rejects GitHub's chain: SH3D's
   Linux bundle carries JRE 8u202), the dialog says why and gives the release page's URL and the folder to unpack the
   zip into by hand; the plugin finds a hand-unpacked renderer as it finds a downloaded one. No trust anchor is shipped
   in the plugin (Claude's call, builder check).
6. **Releases** are GitHub Releases of the public repo: the `.sh3p` and the renderer zips of one version together.

## 5. Release-gate criteria (Phase 3's gate)

The gate is Suhayb's go to publish. Each criterion names its check; new criteria are proposed in
`docs/requirements/review.md` (Suhayb edits the workbook; any new threshold lives only in its Thresholds sheet).

| # | Criterion | Check |
| --- | --- | --- |
| R1 | From the release files alone, the plugin installs, offers the renderer, installs it without admin rights and renders, on Windows 11 and on Ubuntu LTS with an NVIDIA driver (AC-23-1) | Manual install checklist on a clean user profile (§7) |
| R2 | A plugin and renderer of different versions: the dialog says so and offers the update (AC-23-2) | Automated test |
| R3 | Draft, Standard, High and a custom samples or time setting; each preset's halt is documented in the scene contract; High on the example home at 1024 × 1024 measured against TH-08 and the TH-07 speed-up (AC-21-1, AC-21-2). The benchmark is **reported** at the gate, not a pass/fail: TH-08 is a placeholder and TH-07 proposed, so a miss goes to Suhayb to re-set the thresholds from the measurement, and forces no performance plan (Claude's call, builder check) | Inspection; benchmark report |
| R4 | A killed renderer, a full GPU, a home whose textures exceed VRAM, Stop at 4096 × 3072 within TH-05: SH3D stays up, says why, the home is unchanged (AC-09-1, AC-09-2, AC-22-1, AC-07-1; BL-024 to BL-030) | Automated tests (Windows) |
| R5 | No NVIDIA GPU or too old a driver: the dialog says which before any download, Render is disabled and Use SH3D photo… is offered (AC-04-2) | Automated test (forced no-GPU) + checklist on the Linux machine without a GPU |
| R6 | Several saved points of view render in one batch, one image each, as SH3D's own Create photos at points of view does: the user ticks which of the home's stored cameras to render, one size and quality for all, the images saved unattended into a folder the user picks, each named after its camera; the scene is loaded once for the views that share a scene (UC-38, proposed; Claude's call, builder check) | Automated test |
| R7 | One button writes a support file (logs, versions, device line, `nvidia-smi`, the last job's `renderer.log`; never the home or images unless the user ticks them) | Automated test |
| R8 | Licence files, third-party notices (LuxCore, OIDN, Python, every bundled wheel), README for strangers; secrets scan clean; no personal paths in the repo; the SourceForge ticket text ready | Inspection + scripted scans |
| R9 | The plugin loads in SH3D 7.6.1 and the latest SH3D release on both platforms (`applicationMinimumVersion` 7.4) | Existing integration test + checklist |

## 6. Plan budget (proposed; only Suhayb sets it)

Six plans, then the gate, **in id order, P3-1 to P3-6** (Suhayb, 20 Dec 2026: presets and the dialog, points of
view and failure handling before renderer delivery; the same day the plans were renumbered to follow that order, so the
17 Dec ids changed: Renderer zips P3-1 → P3-4, Renderer install P3-2 → P3-5, Presets P3-4 → P3-1, Points of view
P3-5 → P3-2). The 17 Dec draft put delivery first as the riskiest piece. Delivery was sized L, which the Workflow's
size rule makes more than one plan, so it is split in two (Claude's call, builder check).

| Plan | Title | Size | Holds |
| --- | --- | --- | --- |
| P3-1 | Presets and the dialog | M | R3; BL-031, BL-079, BL-080; the support file (R7); dialog texts into `.properties` |
| P3-2 | Photos at points of view | M | R6; BL-082 |
| P3-3 | Crash, VRAM and large homes | M | R4; BL-024, BL-025, BL-027, BL-028, BL-029, BL-030; AC-22-1's texture downscale policy (the VRAM side of BL-026; its host-memory side stays in the backlog unless the policy covers it) |
| P3-4 | Renderer zips | M | §4 item 1 and 3: the release build, the Windows and Linux zips and manifest, the persistent kernel cache; BL-033 |
| P3-5 | Renderer install in GPU Photo | M | §4 items 2, 4 to 7: the dialog's install and update flow against the zips (a local test server until the repo is public), the no-GPU path; R2, R5; BL-032; the Linux SH3D smoke test |
| P3-6 | Release | M | R8, R9; licences and notices, README and a short user guide, secrets and path scrub, the history rewrite to `ksuhiyp@gmail.com` with an old-to-new hash table (only on Suhayb's explicit OK when the plan reaches it), the GitHub Release, the SourceForge ticket text, the clean-machine checklist (§7) |

**Roadmap changes on approval:** the current proposed P3-1 to P3-5 are replaced by the table above. **Video** (BL-083, old P3-5)
becomes **Phase 4 Video**, its plans `proposed`, no budget until its own design. **Cloud MVP** becomes **Phase 5**
(old P4-1 to P4-3 renumbered P5-1 to P5-3; P3-1 to P3-6 are new ids replacing the old proposed P3-1 to P3-5). CLAUDE.md's phase plan and decisions table are updated to match. Phase 3's
backlog items that none of these plans hold stay open (P2 look items included: they serve no Phase 3 goal now, so
they become P3 per the Priority rule, with a change-log line).

## 7. Constraints

- CLAUDE.md's hard rules hold; in particular rule 7 (no system packages, drivers or CUDA installed by us, on any
  machine) and rule 9 (no secrets).
- The plugin stays Java 8-compatible (`--release 8`): SH3D's Linux bundle runs on its own JRE 8u202. The download code
  uses only the JDK (no new library in the plugin unless GPL-compatible and small).
- The renderer zip must not depend on anything installed on the machine except the NVIDIA driver.
- **Test machines.** Windows R1 on Suhayb's PC (RTX 3070 Ti) under a new local Windows user account (empty
  `%LOCALAPPDATA%`, no repo, no dev tools on PATH); creating the account needs admin rights, so it is Suhayb's step.
  Linux R1 on **Suhayb's other Linux machine** (Suhayb, 17 Dec), native, with SH3D's Linux bundle; whether it has an
  It has **no NVIDIA GPU** (Suhayb, 17 Dec), so natively it checks R5 (the no-GPU message) and the plugin loading; the
  Linux install and GPU path
  is checked only under WSL on Suhayb's PC (its LuxCore sees the RTX 3070 Ti), and the gate page says so.
- One GPU job at a time on the machine; check `nvidia-smi` for other GPU users before a GPU run.

## 8. Left to the builder

- The release build's tooling (where it runs, how the Linux Python is made relocatable), the zip layout, and the
  download code's structure, within §4.
- The exact dialog wording (plain, short), the support file's format, and the texture downscale policy's details,
  each recorded in `docs/decisions.md`.
- Which existing Windows tests extend to the new paths, and the order of tasks inside each plan.
- Each plan gets its own short design and implementation plan (CLAUDE.md, Workflow), as Phase 2's did.
