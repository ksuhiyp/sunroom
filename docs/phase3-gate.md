# Phase 3 gate: the public stills release

**Verdict: go** (Suhayb, 30 Dec 2026), judged on this page with the checklist's part 3 put off. Phase 3's
`gatePassed` is 30 Dec 2026, and its 193 open items moved to Phase 4 with their priority. 0.9.1 was
announced the same day: v0.9.1's pre-release mark dropped, and the SourceForge ticket posted by Suhayb
(https://sourceforge.net/p/sweethome3d/plug-ins/72/).

Suhayb judges this gate. His **go** is to **announce** 0.9.1: he posts the SourceForge plug-ins ticket, and the
pre-release mark of v0.9.1 is dropped. Criteria R1 to R9: the Phase 3 design §5
(`docs/superpowers/specs/2026-12-17-phase3-ship-locally-design.md`); how P3-6 feeds them:
`docs/superpowers/specs/2026-12-28-phase3-plan6-release-design.md` §5.7 to §5.9. Written 29 Dec 2026; written up for
the verdict on 30 Dec 2026, after 0.9.1's release steps and Suhayb's checklist (P3-7) parts 1 and 2 and item 4.1.
Figures are in `docs/phase3-log.md`: "P3-6: release", "The release" and its checklist's "Results" for 0.9.0; "P3-7:
ready to announce", "The release (30 Dec 2026)" and its checklist's "Results" for 0.9.1.

## Where it stands (30 Dec 2026)

- **The release.** Plugin 0.9.1 and renderer 0.15.1 are public on GitHub as the pre-release
  [v0.9.1](https://github.com/ksuhiyp/sunroom/releases/tag/v0.9.1) (merge `e3bdb5b`, tag `v0.9.1`); v0.9.0 stays up,
  its notes pointing to v0.9.1. The release check passed on the tagged files (11 checks), every file was read back
  signed out, and the plugin's own download code fetched both renderer zips from their v0.9.1 addresses, on Windows and
  on Linux.
- **Pass:** R1 (on Windows; on Linux headless under WSL only), R2, R6, R7, R8; R9 on Windows.
- **Reported, not pass or fail:** R3: High at 1024 × 1024 meets TH-08 and misses TH-07 (6.845 × against SunFlow
  level 4); the proposal to re-set the thresholds is in `docs/requirements/review.md` §7.
- **Pass on the last run, not re-run since:** R4, on 27 Dec with renderer 0.14.0, before plugins 0.8.0 to 0.9.1 and
  renderer 0.15.x (0.15.0 changed the driver checks; 0.15.1 changed no code). The stop at the largest size that fits
  is over TH-05 and passes under Suhayb's reading by size (25 Dec). `m3_check.py` would re-run it on the release build
  (about 19 min on the GPU; BL-256).
- **Pending, put off by Suhayb on 30 Dec:** the checklist's part 3 on the Linux machine with no NVIDIA card: R5's
  checklist half (its automated half passes) and R9 on Linux with a window. He may judge the gate without it.
- **Not a criterion:** item 4.2, a second copy of the source archive off this PC, put off (BL-266).

**Two limits of the evidence.** There is no Ubuntu machine with an NVIDIA GPU: R1's Linux install and render is
checked only under WSL on Suhayb's PC, headless (design §7; BL-244). The other Linux machine has no NVIDIA GPU.

## Criteria

| # | Criterion | Check | Evidence | Result |
| --- | --- | --- | --- | --- |
| R1 | From the release files alone the plugin installs, offers the renderer, installs it without admin rights and renders, on Windows and Linux (AC-23-1) | Suhayb's checklists (P3-6 and P3-7) parts 1 and 2; `linux_test.sh`; the real download test (BL-243) | Before publishing, on the 0.15.1 zips from a local server (29 Dec): `RendererInstallWinTest` and `linux_test.sh` exit 0 | pass. **0.9.1** (30 Dec): `RealDownloadNetTest` (SH3D 7.6.1's Java 11.0.18, 167,512,486 bytes in 197 s) and `linux_test.sh --real-download` (the 7.5 bundle's Java 1.8.0_202, 230,509,129 bytes in 203 s) from the v0.9.1 addresses, exit 0, size and SHA-256 as pinned; the checklist (P3-7) part 1 (his account, the plugin from the release page, a Draft render, Open in viewer) and part 2 (a new account: the guide as written, the renderer from the v0.9.1 release with no admin prompt, render, Save…, Open in viewer, the support file) pass. **0.9.0** (29 and 30 Dec): the same download test (237 s and 184 s) and the checklist (P3-6) parts 1 and 2 pass. Linux's install and render: under WSL only, headless (BL-244) |
| R2 | A plugin and renderer of different versions: the dialog says so and offers the update (AC-23-2) | Automated tests | `GpuPhotoControllerTest`, `PointsOfViewControllerTest` `AC_23_2_anOlderRendererIsOfferedTheInstall`, `RendererReadinessTest` `test_AC_23_2_an_older_renderer_is_offered_the_install`, in `./gradlew build` (29 Dec; 0.9.1's build on 30 Dec) | pass |
| R3 | Draft, Standard, High and a custom setting, halts documented; High measured against TH-08 and TH-07, reported, not pass/fail (AC-21-1, AC-21-2) | Inspection; benchmark report | `docs/scene-contract.md`'s preset table; `docs/phase3-log.md` "P3-1: preset timing" (22 Dec, renderer 0.12.0; `docs/audit/p3-1-preset-timing.json`) | reported: TH-08 met, TH-07 missed (6.845 ×); the proposal is in `docs/requirements/review.md` §7 |
| R4 | A killed renderer, a full GPU, textures over VRAM, Stop at 4096 × 3072 within TH-05: SH3D stays up, says why, the home unchanged (AC-09-1, AC-09-2, AC-22-1, AC-07-1) | Automated Windows tests | `m3_check.py --cold`, all five classes, 27 Dec on renderer 0.14.0 (`docs/phase3-log.md`, P3-4's checklist results; P3-3's figures). Not re-run on 0.15.0 or 0.15.1, nor on plugins 0.8.0 to 0.9.1. `GpuPhotoDialogWinTest` on the real GPU on 0.9.1: 25 of 25 (30 Dec) | pass on the last run. The stop at the largest size that fits is over TH-05 and passes under Suhayb's reading by size (25 Dec). `--driver-fail` (BL-027) has not been run |
| R5 | No NVIDIA GPU or too old a driver: said before any download, Render off, Use SH3D photo… offered (AC-04-2) | Automated test (forced); checklist on the Linux machine | `AC_04_2_*` in `GpuPhotoControllerTest`, `PointsOfViewControllerTest`, `RendererReadinessTest`, `GpuCheckTest` (29 Dec build) | automated: pass; **pending**: the checklist (P3-7) part 3, put off by Suhayb on 30 Dec |
| R6 | Several saved points of view in one batch, one image each, one size and quality, a folder picked, named after the camera, the scene loaded once where shared (UC-38) | Automated test | `PointsOfViewWinTest` `AC_38_1_AC_38_2_*` (23 Dec, renderer 0.12.0; `docs/audit/p3-2-points-of-view.json`), `PointsOfViewDialogWinTest` 11 of 11 (28 Dec), the controller's tests in the 29 Dec build | pass |
| R7 | One button writes a support file (logs, versions, device line, `nvidia-smi`, the last `renderer.log`; never the home or images unless ticked) | Automated test | `SupportFileTest` (41 tests, the redaction included) in the 29 Dec build; `SupportWindowWinTest` compiled but not run since the window's text changed | pass; the window's text and the `~` in `about.txt`: step 2.6 of both checklists, pass (P3-6 on 0.9.0, P3-7 on 0.9.1, 30 Dec) |
| R8 | Licence files, third-party notices, README for strangers, secrets scan clean, no personal paths, the SourceForge ticket text ready | Inspection and scripted scans | `release_check.py` (repo checks and, on the release files, `forbidden_assets`, `notices`, `assets_match_pin`, `tag`); `reuse lint` compliant; `README.md`, `docs/release/sourceforge-ticket.md` (0.9.1) | pass. **0.9.1**: `release_check.py --assets ~/backups/sunroom-release/v0.9.1 --tag v0.9.1` exit 0, all 11 checks (30 Dec, `e3bdb5b`); the publish read every file back, matching; Suhayb's look at the public page signed out: pass (P3-7's item 4.1, 30 Dec; the Tiny flat picture kept). **0.9.0**: the same check exit 0 (29 Dec, `dae5a94`); the repo public with private vulnerability reporting on |
| R9 | The plugin loads in SH3D 7.6.1 and the latest release on both platforms (`applicationMinimumVersion` 7.4) | Integration test and checklist | `PluginLoadingIT` with 7.6.1's `PluginManager` (29 Dec build; 0.9.1's build on 30 Dec). 29 Dec: 7.6.1 is the newest desktop release, 7.5 the newest Linux bundle. `linux_test.sh` runs the plugin's install code in 7.5's Java, headless | integration test: pass; in the app on Windows 7.6.1: pass (checklist parts 1 and 2 of P3-6 on 0.9.0, and of P3-7 on 0.9.1); **pending**: Linux with a window (the checklist (P3-7) part 3, put off on 30 Dec) |

## Open items the gate is judged with

Phase 3's open P2 items in `docs/backlog.html` (no P1 was open; 188 P3 items were open). Since the go they are Phase 4's,
with their priority:

- **BL-215:** the renderer holds about 20 GB of host memory at the largest size that fits, so a PC with 16 GB of RAM
  may page hard or run out of host memory at a size the windows allow.
- **BL-216:** Draft at 4096 × 3072 and larger ends with 0 samples and no preview.
- **BL-231:** the announcement itself. Its page is the README since P3-7 (BL-263, done); the go posts the SourceForge
  ticket (`docs/release/sourceforge-ticket.md`).
- **BL-256:** the PC crashes in GPU test runs (bugcheck 0x133, 22 and 28 Dec); the minidump analysis is still owed.
- **BL-257:** the renderer zip ships NVRTC beside GPL code in pyluxcore; shipped as is by Suhayb's decision of 29 Dec.

## What the verdict does

- **Go:** Suhayb posts the SourceForge ticket (attach `Sunroom-0.9.1.sh3p`; title and text in
  `docs/release/sourceforge-ticket.md`). On his OK, `publish_release.py final --tag v0.9.1` drops the pre-release mark.
  Phase 3's `gatePassed` becomes that day, its open items move to Phase 4 with their priority, and a change-log line
  goes in. Phase 4 (video) then has no budget: nothing starts before Suhayb approves its design and budget. The
  pending part 3 and BL-266 can still be done after the go.
- **No-go:** one plan is added to Phase 3's budget for the gate's fails and only those, and the gate is judged again.
