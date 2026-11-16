# Phase 0 results (16 Nov 2026)

For Suhayb's go/no-go on Phase 1 (CLAUDE.md, Phase plan). Raw data and images are local and
git-ignored: `out/bench/phase0-baseline/`, `out/lux/example7/`, `out/phase0/`. The golden homes
carry no redistribution licence, so their renders stay internal.

**Recommendation: GO for Phase 1**, with the findings in section 5 folded into the Phase 1 and
Phase 2 plans. The GPU path works on this machine, reaches the 10× target against SunFlow level 4
with denoising, and the integration risks (plugin loading, Java 8, menus) are already retired.

## 1. What Phase 0 delivered

| Task | Result | Where |
| --- | --- | --- |
| Verify the audits | 26 tuning rows: 19 Yes, 7 Corrected, 0 Wrong; 7 extension claims checked; missed rules G14–G20, T13 proposed | `docs/audit/` |
| Build SH3D from source | Builds on JDK 11 with no fixes | CLAUDE.md Commands |
| Scene contract | glTF + `SH3D_render` spec, JSON Schema, decisions on axes, unlit, colours, mesh-light power | `docs/scene-contract.md`, `schema/` |
| Requirements review | 21 untestable criteria, 6 thresholds, 9 missing use cases | `docs/requirements/review.md` |
| Plugin skeleton (beyond plan) | Sunroom loads in SH3D 7.6.1 on Windows; AC-03-1 checked by Suhayb, AC-03-2 automated | `plugin/` |
| Golden scenes | 4 required + 3 optional homes, manifest and fetcher | `golden/` |
| UC-01 baseline | Rescoped (section 2) | `bench/` |
| UC-02 LuxCore on the GPU | Works; numbers in section 3 | `bench/lux/` |

## 2. Baseline: SunFlow and YafaRay (UC-01, AC-01-1 as rescoped)

Machine: AMD Ryzen 9 5900X (12 cores, 24 threads), 48 GB, Windows 11 Pro 10.0.26300. SH3D 7.6.1
with its bundled Zulu 11.0.18, run from WSL on **Windows** so all 24 threads count (WSL is
capped at 18 by `.wslconfig`). Photo-dialog path: home clone, empty selection, stored camera,
square image. Times are `render()` only, which includes the scene export to the engine.

**Example7 at 1024 × 1024** (the reference for AC-21-2 and TH-08):

| Engine | Render | Peak memory |
| --- | --- | --- |
| SunFlow level 3 | 30.5 s | 2.0 GB |
| SunFlow level 4 | **248.1 s** | 2.7 GB |
| YafaRay (level 4 settings) | 55.7 s | 1.6 GB |

**All four homes at 360 × 360** (render seconds):

| Home | SunFlow L3 | SunFlow L4 | YafaRay |
| --- | --- | --- | --- |
| Example7 | 8.9 | 56.5 | 22.2 |
| Modern Flat | 95.7 | 1,051.8 ¹ | 42.1 |
| Tiny flat 35 m² | 20.1 | 207.5 | 41.6 |
| Alps Hotel (top camera) | 9.6 | 42.4 | — ² |

¹ Overlapped the first LuxCore kernel compile (21:27–21:37); not comparable.
² Run stopped by Suhayb before this render (full matrix projected at 10–12 h).

The 2018 SH3D blog measured SunFlow at 2,333 s for Example7 at 1024 px on its machine, about
9× slower than this PC, with an OBJ export plus scripted lights. Using it as the baseline would
overstate any speed-up roughly ninefold, which is why this run was needed.

## 3. LuxCore on the RTX 3070 Ti (UC-02, AC-02-1, AC-02-2)

LuxCore 2.10.1 (`pyluxcore` wheel, its own CUDA 12.8 NVRTC, no system CUDA) in WSL2, CUDA
device "NVIDIA GeForce RTX 3070 Ti", 8 GB, driver 621.01. Example7 exported with SH3D's
`OBJWriter` on the photo-renderer graph (G1–G3, G15): 2.06 M triangles, 26 point lights with
the contract's watts, physical sun and sky. Throwaway code; Phase 1 replaces it.

| Run, 1024 × 1024 | Time | Notes |
| --- | --- | --- |
| First render ever, 256 spp | 415 s | 368 s to first sample = one-time kernel compile (TH-03 10 min: pass, AC-04-3) |
| Same, kernels cached | 55.4 s | 8.9 s to first sample, then sampling |
| 64 spp + OIDN, guided by albedo and normals | **18.3 s** | **13.5× SunFlow L4**, 3× YafaRay |
| 64 spp + OIDN, unguided | 13.7 s | Smears textures (bricks); not acceptable |
| 128 spp + OIDN, unguided | 24.5 s | 10× SunFlow L4 |
| 1024 spp + OIDN (quality reference) | 188 s | Still shows caustic speckles (section 5) |
| LuxCore **CPU**, 256 spp, 18 threads | 153.9 s | For AC-02-2 |

Throughput: GPU only (CUDA) 4.8 M samples/s; LuxCore default “GPU” mode also runs one CPU
thread per core, 6.25 M samples/s; CPU only 1.75 M samples/s on 18 threads. **GPU-only is
2.7× the CPU** here (about 2.2× against all 24 threads), with RT cores unused (section 5).
VRAM used by the render: 1.1–1.3 GB of 8 GB (TH-24). GPU utilisation 95 % while rendering.

**AC-02-1: pass.** Image produced; log has GPU name, VRAM and time.
**AC-02-2: speed-up reported (2.7× GPU-only, 3.6× hybrid); visual agreement for Suhayb to
confirm** on `out/phase0/example7_gpu_vs_cpu.png`. The two images match in lighting and
materials; SSIM on raw 256-spp noise (0.52) is not meaningful.

## 4. Against the targets

| Target | Now | Verdict |
| --- | --- | --- |
| TH-07: ≥ 10× SunFlow L4, same machine | 13.5× at 64 spp + guided OIDN | Reachable; quality still to be judged (Phase 2) |
| TH-08: High preset GPU time (placeholder 120 s) | 18–25 s at 1024 px | **Suggest 25 s** (keeps ≥ 10× vs 248.1 s) |
| TH-03: first-run kernel preparation ≤ 10 min | 368 s | Pass |
| TH-24: VRAM | 1.3 GB on an 8 GB card | Large margin for Example7 |
| TH-13: SSIM ≥ 0.98 | 0.87 (64 spp vs 1024 spp reference) | Method not valid yet: per-image auto exposure and a noisy reference. Fixed exposure, linear data, archglass first |

## 5. Findings that change the plan

1. **Window glass must be “architectural”.** Real refracting panes block shadow rays, so sunlight
   indoors only arrives as caustics: no sun patches at 64 spp, speckles even at 1024 spp. SunFlow
   shows clean sun patches. Map thin glass (contract: transmission without volume) to LuxCore
   `archglass` (Phase 2, UC-13). Expect this to fix most of the remaining noise.
2. **OIDN needs albedo and normal guides.** Without them it smears textures. The sidecar must
   render those passes (contract §9).
3. **OptiX was not available in WSL** (“Optix support: not available”), so all GPU numbers use
   plain CUDA with the RT cores idle. The production renderer runs natively on Windows: test
   OptiX there first in Phase 1. Upside, not a risk to the current numbers.
4. **Most of the gain over SunFlow comes from path tracing plus denoising, not from the GPU.**
   GPU-only is about 2.2–2.7× LuxCore on this CPU. LuxCore on the CPU with OIDN would already beat
   SunFlow level 4 several times over: a better **CPU fallback** than SunFlow for AC-04-2
   (decision for Suhayb).
5. **YafaRay is a strong baseline** (55.7 s at 1024 px). Users who know it will compare against it.
6. **Fireflies** remain on bright glossy and glass paths: add radiance clamping in Phase 2.
7. **Look:** linearised colours and physical light render darker and flatter than SunFlow (which
   also uses the home's sky texture here; the test used a physical sky). Exposure control
   ([UC-31]) and G11 sky textures matter for the first golden review.
8. **Java 3D cannot run headless** (`HeadlessException`): server-side export needs a virtual
   display. Recorded in `docs/audit/extension-points.md`.
9. **LuxCore 2.11.2** is out; the decision says 2.10.x. Worth a try in Phase 1 (OptiX, fixes).
10. `pyluxcore` quirks (Python only, irrelevant to the C++ sidecar): `DefineMesh` takes lists of
    tuples; an inline `lambda` log callback crashes at exit.

## 6. For Suhayb

- **Look at:** `out/phase0/example7_quality_compare.png` (SunFlow L4 | GPU 64 spp | 1024 spp
  reference) and `out/phase0/example7_gpu_vs_cpu.png` (AC-02-2).
- **Decide:** go/no-go for Phase 1; TH-08 = 25 s; AC-01-1 rescope (review.md); CPU fallback =
  LuxCore CPU or SunFlow (finding 4).
- **Phase 1 adds, from these findings:** OptiX check on native Windows; guided OIDN passes in the
  sidecar; LuxCore 2.11 trial. Phase 2: archglass, clamping, fixed-exposure image comparison.
