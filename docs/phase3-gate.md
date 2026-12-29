# Phase 3 gate: the public stills release

Suhayb judges this gate: his go is to **announce** (the SourceForge ticket posted, the pre-release mark of v0.9.0
dropped). Criteria: the Phase 3 design §5 (`docs/superpowers/specs/2026-12-17-phase3-ship-locally-design.md`); how P3-6
feeds them: `docs/superpowers/specs/2026-12-28-phase3-plan6-release-design.md` §5.7 to §5.9. Written 29 Dec 2026,
before the merge, the publishing and Suhayb's checklist; rows marked **pending** are filled by the records commit after
the release steps. Figures are in `docs/phase3-log.md`.

**Two limits of the evidence.** There is no Ubuntu machine with an NVIDIA GPU: the Linux install and GPU path is checked
only under WSL on Suhayb's PC, headless (design §7; BL-244). The other Linux machine has no NVIDIA GPU.

| # | Criterion | Check | Evidence | Result |
| --- | --- | --- | --- | --- |
| R1 | From the release files alone the plugin installs, offers the renderer, installs it without admin rights and renders, on Windows and Linux (AC-23-1) | Suhayb's checklist (P3-6) parts 1 and 2; `linux_test.sh`; the real download test (BL-243) | Before publishing, on the 0.15.1 zips from a local server (29 Dec): `RendererInstallWinTest` and `linux_test.sh` exit 0 | **pending**: `RealDownloadNetTest` and `linux_test.sh --real-download` after publishing, and the checklist's parts 1 and 2 |
| R2 | A plugin and renderer of different versions: the dialog says so and offers the update (AC-23-2) | Automated tests | `GpuPhotoControllerTest`, `PointsOfViewControllerTest` `AC_23_2_anOlderRendererIsOfferedTheInstall`, `RendererReadinessTest` `test_AC_23_2_an_older_renderer_is_offered_the_install`, in `./gradlew build` (29 Dec) | pass |
| R3 | Draft, Standard, High and a custom setting, halts documented; High measured against TH-08 and TH-07, reported, not pass/fail (AC-21-1, AC-21-2) | Inspection; benchmark report | `docs/scene-contract.md`'s preset table; `docs/phase3-log.md` "P3-1: preset timing" (22 Dec, renderer 0.12.0; `docs/audit/p3-1-preset-timing.json`) | reported: TH-08 met, TH-07 missed (6.845 x); the proposal is in `docs/requirements/review.md` §7 |
| R4 | A killed renderer, a full GPU, textures over VRAM, Stop at 4096 × 3072 within TH-05: SH3D stays up, says why, the home unchanged (AC-09-1, AC-09-2, AC-22-1, AC-07-1) | Automated Windows tests | `m3_check.py --cold`, all five classes, 27 Dec on renderer 0.14.0 (`docs/phase3-log.md`, P3-4's checklist results; P3-3's figures). Not re-run on 0.15.0 or 0.15.1; that run also came before the plugin changes of 0.8.0 and 0.9.0 | pass on the last run. The stop at the largest size that fits is over TH-05 and passes under Suhayb's reading by size (25 Dec). `--driver-fail` (BL-027) has not been run |
| R5 | No NVIDIA GPU or too old a driver: said before any download, Render off, Use SH3D photo… offered (AC-04-2) | Automated test (forced); checklist on the Linux machine | `AC_04_2_*` in `GpuPhotoControllerTest`, `PointsOfViewControllerTest`, `RendererReadinessTest`, `GpuCheckTest` (29 Dec build) | automated: pass; **pending**: the checklist's part 3 |
| R6 | Several saved points of view in one batch, one image each, one size and quality, a folder picked, named after the camera, the scene loaded once where shared (UC-38) | Automated test | `PointsOfViewWinTest` `AC_38_1_AC_38_2_*` (23 Dec, renderer 0.12.0; `docs/audit/p3-2-points-of-view.json`), `PointsOfViewDialogWinTest` 11 of 11 (28 Dec), the controller's tests in the 29 Dec build | pass |
| R7 | One button writes a support file (logs, versions, device line, `nvidia-smi`, the last `renderer.log`; never the home or images unless ticked) | Automated test | `SupportFileTest` (41 tests, the redaction included) in the 29 Dec build; `SupportWindowWinTest` compiled but not run since the window's text changed | pass; the window's new text is looked at in the checklist's step 2.6 (**pending**) |
| R8 | Licence files, third-party notices, README for strangers, secrets scan clean, no personal paths, the SourceForge ticket text ready | Inspection and scripted scans | `release_check.py`: repo checks and, on the built files, `forbidden_assets`, `notices`, `assets_match_pin` pass (29 Dec); `reuse lint` compliant; `README.md`, `docs/release/sourceforge-ticket.md` | pass on the branch; **pending**: `release_check.py --assets --tag v0.9.0` after the merge, the publish's read-back, and Suhayb's look at the public page |
| R9 | The plugin loads in SH3D 7.6.1 and the latest release on both platforms (`applicationMinimumVersion` 7.4) | Integration test and checklist | `PluginLoadingIT` with 7.6.1's `PluginManager` (29 Dec build). 29 Dec: 7.6.1 is the newest desktop release, 7.5 the newest Linux bundle. `linux_test.sh` runs the plugin's install code in 7.5's Java, headless | integration test: pass; **pending**: loading in the app on Windows (checklist parts 1 and 2) and on Linux with a window (part 3) |

## Open items the gate is judged with

The backlog's open P2 items of Phase 3, among them BL-215 and BL-216 (product bugs the budget had no room for), BL-245
until Suhayb's install reaches 0.15.1, and the GPU driver crashes (`docs/backlog.html`).
