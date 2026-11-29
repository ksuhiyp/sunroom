# GPU spike for P2-7 (Task 1, 29 Nov 2026)

`spike.py` drives the installed renderer 0.7.0 as a library (RTX 3070 Ti, LuxCore 2.10.1, PATHOCL on CUDA with OptiX, the engine's own `RenderJob._settings`, production clamp on). It wraps `materials.stop_glass_props`, `materials.camera_glow_props` and `scene_loader._add_sky_texture` from the script (`.id` 4243, `.emission.id` 3, `skymark2`); nothing installed or in `render-core/` was edited. SPIKE (outside git, 4.3 GB): `C:\Users\Suhayb\AppData\Local\Sunroom\compare\plan7-spike-20261129-005225\` (`<sub>.json`, `<sub>.npz`, `pendant\gpu\` and `cost\` job folders). Figures in git: `figures/gpu/*.json`, `figures/cpu/*.json`. CPU = WSL `render-core/.venv`, PATHCPU, clamp off (finding 2); probe 280x140 at 256 spp, pendant 1024x768 at 16 spp, the rest as the GPU.

## Findings the plan did not expect
1. PATHOCL takes one MATERIAL_ID_MASK ("PathOCL supports only 1 MATERIAL_ID_MASK", raised at `Start()`; the same for OBJECT_ID_MASK, BY_MATERIAL_ID, BY_OBJECT_ID; up to 8 radiance groups). The CPU takes two. An OBJECT_ID_MASK beside the unlit MATERIAL_ID_MASK works.
2. PATHCPU segfaults at `Start()` with an INDIRECT_SPECULAR_TRANSMIT output and `path.clamping.variance.maxvalue` above 0 (any scene, other outputs fine, PATHOCL fine).
3. `film.radiancegorup.count` is a stats name (`Film::GetStats`), not a Film property: a stand-alone Film ignores it (count stays 1).
4. `Film.UpdateOutputFloat` accepts only USER_IMPORTANCE.
5. pyluxcore can segfault at interpreter exit; `spike.py` ends with `os._exit(0)`.

## 1. probe (GPU 280x140, 256 spp; means in a box in each region; m = RADIANCE_GROUP / 1e-4, green)
| region | m1 | m2 | 4242 (mat, idx 0) | 4243 (obj) | 4243 (mat, alone, idx 0) | IST | G | E | ALPHA |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| stop-glass kt 0.6 | 0 | 0.600 | 0 | 1 | 1 | 4540 | 0 | 0 | 0 |
| band (glowing stop-glass) | 0 | 0.600 | 0 | 1 | 1 | 4297 | 2172.7 | 2172.7 | 0 |
| bulb seen through the band | 0 | 0.600 | 0 | 1 | 1 | 7241 | 4975.8 | 2172.7 | 0 |
| open sky | 1.000 | 1.000 | 0 | 0 | 0 | 0 | 0 | 7499 | 0 |
| mirror | 0 | 0.900 | 0 | 0 | 0 | 0 | 0 | 0 | 1 |
| floor | 0 | 0.017 (max 0.044) | 0 | 0 | 0 | 0 | 0 | 0 | 1 |
| unlit panel | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 1 |

Band G/E = 1.0000. Bulb G−E = 2803.13 against its IST share (7240.7 with its glow, 4437.5 without: 2803.14) = 0.99999. Two MATERIAL_ID_MASK outputs (4242 then 4243): refused on the GPU; the CPU read 4243 at index 1 as 1/1/1/0/0/0/0. CPU: the same within noise (floor 0.017, max 0.049; band G/E 1.0000; bulb 1.00002).

## 2. pendant (GPU 1024x768, Standard halts, 78 samples; CPU 16 spp)
Pixel set: PNGs of two independent renders differ everywhere by noise (727,426 pixels), so "differ" is a channel more than 29 codes apart: 7,455 differ, 3,694 with glow-off `sky_mask` at least 0.5, which is Plan 6's 3,694 exactly (its 7,431 is not reproduced). Emission-based "shade differs" (Task 11): 8,260 and 3,632. Bounding box of the 3,694: x0 358, y0 354, x1 627, y1 443.

| figure | GPU | CPU 16 spp |
| --- | --- | --- |
| median (m2−m1)/glow-off mark: of the pixel's largest channel (`median_of_max_channel`; D1's figure); per channel green; red (blue 1.072) | 1.0717; 0.770; 0.431 | 1.0721; 0.770; 0.435 |
| share of the set with stop-glass mask at least 0.5 | 0.991 | 0.978 |
| G/E on the shade (mask at least 0.99): median; within 2 %; sum ratio | 1.000; 0.969; 1.180 (the bulb's glow adds to G) | 1.000; 0.975; 1.176 |
| IST filled in the set | 0.998 | 0.998 |
| (IST−(G−E))/glow-off EMISSION: median; sum ratio; stop-glass-only median | 1.194; 1.184; 1.209 | 1.226; 1.187; 1.240 |
| (1−ALPHA)/glow-off coverage, median (q undefined; q=1) | 0.568 | 0.588 |
| m2 outside the stop-glass share: mean; share above 0.05 | 0.0077; 0.014 | 0.0077; 0.014 |
| render s; samples; VRAM peak (whole GPU) | 13.73; 78; 3,925 MiB | 12.34; 17; n/a |

The glow-off mark is the clearest channel by construction (`sky_layers` stores `sky_transmission` as the clearest channel of T), so the glow-on clearest channel, the pixel's largest of (m2−m1), is the like-for-like figure; the per-channel medians show the glass's hue. Plan 6's glow-on GPU run (render-stdout.txt; renderer.log has no VRAM line): 11.47 s, 67 samples, 3,661 MiB, i.e. 0.176 s per sample against 0.171, and +264 MiB (a different run, at another moment: §6's +46 MiB is the controlled A/B). Mean over the 3,210 whole-stop-glass pixels, GPU RGB: IST−(G−E) 451/908/1496 against glow-off EMISSION 359/752/1264 and glow-off radiance 484/865/1360; RGB−G is 0.93/1.05/1.10 of that radiance. IST holds what lies behind the shade beyond emitters (the window glass's reflections of the room, frames).

## 3. environment (1024x512 and 64x32; 32 spp; the white half of the sphere is an emitter, since a closed sphere cannot be lit from outside)
| | GPU | CPU |
| --- | --- | --- |
| horizon row, median (min..max), 1024x512 | 256.0 (255.98..256.02) | 257.0 (256.92..257.11) |
| horizon row, 64x32 | 16.0 | 17.0 |
| red patch (ahead) x; green patch (90 degrees right) x | 511.99; 767.98 (expected 512, 768) | 512.05; 768.03 |
| patch row (expected 170.67) | 170.37 | 171.32 |

All 11 outputs of `film_outputs` with all flags on are finite and filled on both; INTEL_OIDN ran (0.07 s at 256x128). Centre column looks forward, x runs right. Sign: the CPU horizon is one row lower than the GPU's (rays one row too high, audit §2); the brief's 255.0 had the other sign.

## 4. dof (256x16, BOX filter 1.0, 128 spp, fov 100; fitted blur as exp5.py, px, against r|d−f|/f)
| r, f, edge (m) | 0.1,1,0.5 | 0.1,1,5 | 0.1,2.5,0.5 | 0.1,2.5,5 | 0.01,1,0.5 | 0.01,2.5,0.5 |
| --- | --- | --- | --- | --- | --- | --- |
| GPU fitted / predicted | 10.8/10.7 | 8.6/8.6 | 17.2/17.2 | 2.3/2.1 | 1.4/1.1 | 2.0/1.7 |

Worst error where the prediction is at least 2 px: 0.15 px (CPU 0.15). The audit's case r 0.1, f 1, edge 2 m: 5.4 on both. The box filter's own blur fits as 1.2 px (rise 10–90 2.21 px) for every pinhole edge, so the smallest cases carry that floor. In focus: all six edges at d=f fit 1.2 px, rise 2.21 px, the pinhole's (CPU the same). Camera parsed again on the same scene without `lensradius` (or with 0): 1.2 px, rise 2.21, sharp again (CPU the same).

## 5. denoise (1024x512, 16 spp, 3 radiance groups, sharpness 0)
| | GPU | CPU |
| --- | --- | --- |
| (a) session film's own LINEAR, seam ratio (raw film 0.99 / 0.92) | 3.80 | 3.85 |
| (b) plan: stand-alone Film + `film.radiancegorup.count`: groups carried | 1 of 3; centre RGB off by up to 45.7 | 1 of 3; 46.2 |
| (b') amended: padded film = one-sample PATHCPU session of a stub scene (lights in groups 0..2), Clear(), the same 3 AddFilm: carried | 3 of 3, centre and both pads exactly equal | 3 of 3, exact |
| (b') seam ratio at p=16/32/64 | 0.598/0.339/0.405 | 0.901/0.580/0.435 |
| (b') wrap seconds (one OIDN run on 1056 to 1152 columns) | 0.84/0.86/0.97 (a: 0.79) | 1.0/1.0/1.1 |

`final.exr`: `UpdateOutputFloat(RGB_IMAGEPIPELINE, crop, LINEAR[, False])` raised on a stand-alone WxH film and on the session film, so it cannot hold the crop.

## 6. cost (pendant, 8 spp, GPU, whole-GPU VRAM peak, idle 2,553 MiB; "with" = skymark2, glow group 3, four extra outputs)
| size | without | with | added |
| --- | --- | --- | --- |
| 1024x768 | 3,873 MiB (twice) | 3,919 MiB | +46 MiB |
| 4096x3072 | 5,537 MiB (twice) | 6,257 MiB of 8,192 | +720 MiB; no out-of-memory; render 41–46 s without, 52 s with |

§6's +46 MiB is the controlled A/B (same scene, size and idle); §2's +264 MiB compares different runs (Plan 6's, 27 Nov, against this one).

## 7. Decisions, by Task 1 Step 8's rules
- **D1** Tasks 2–3 as written: the median of (m2−m1) over the glow-off mark, taken on the pixel's largest channel (`median_of_max_channel`), is 1.0717 (0.9–1.1); the glow-off mark is the clearest channel by construction (`sky_layers` stores `sky_transmission` as the clearest channel of T), so this is the like-for-like figure; mirror and floor have mask 0.
- **D2** as written (G/E 1.0000; bulb 0.99999).
- **D3** amend Tasks 2–3 to object ids (`scene.objects.<name>.id`, OBJECT_ID_MASK): index 1 after the unlit mask is refused on the GPU (alone at index 0 it reads); OBJECT_ID_MASK 4243 beside MATERIAL_ID_MASK 4242 reads 1 on stop-glass, band, bulb and 0 elsewhere on GPU and CPU.
- **D4** S = max(RGB − G, 0) where the stop-glass coverage is above 0 (IST − (G − E) is 1.19 of the glow-off EMISSION, not within 10 %).
- **D5** Tasks 4–6 (renders on PATHOCL, outputs finite, OIDN runs, GPU row 256.0 a whole row; `HORIZON_ROW_OFFSET` {gpu 0, cpu +1} in top-first rows; contract: the GPU is pixel-exact, the CPU's horizon is one row lower).
- **D6** the plan's stand-alone film drops groups 1 and 2, so the rule stopped; Suhayb chose (29 Nov) the stub-scene padded film (a one-sample PATHCPU session of a stub scene, carrying every group), pad 16, seam ratio 0.598 GPU against OIDN's own 3.80; `final.exr` cannot hold the crop and stays LuxCore's own unwrapped denoise.
- **D7** reported, no stop: +46 MiB at 1024x768, +720 MiB at 4096x3072, peak 6,257 of 8,192 MiB, no out-of-memory.
