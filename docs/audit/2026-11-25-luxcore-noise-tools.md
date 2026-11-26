> Status: written by a research agent on 25 Nov 2026; source-code and binary-checked claims are marked [SRC]/[BIN], forum claims come from search snippets.

# LuxCore 2.10.1: what it offers against fireflies and denoiser blotches

Research only. Nothing was rendered, installed or edited in the repo. Prepared 2026-11-25.

## 0. How to read this

Evidence tags on every fact:

- **[SRC]** read in the LuxCore source at tag `wheels-v2.10.1` (the tag the installed wheel was built from; commit `54ee101` is its parent merge, the release branch is `bugfix_v2.10`). Local clone used: `.../scratchpad/plan5/lux2101/repo`.
- **[KERNEL]** read in the OpenCL/CUDA kernel source that is embedded as plain text inside the installed binary (`strings` on the `.so`). This is the code PATHOCL really runs.
- **[BIN]** a count from `grep -a -c` on the installed `pyluxcore.cpython-313-x86_64-linux-gnu.so`.
- **[DOC]** vendor docs (OIDN 2.3.1 `doc/api.md`, BlendLuxCore UI text).
- **[FORUM]** LuxCore forum or wiki, known only from web-search snippets: `wiki.luxcorerender.org` and `forums.luxcorerender.org` both answer automated fetches with HTTP 403, so I could not open the pages.
- **[GIT]** a commit or PR on GitHub (found with the GitHub search API).
- **[OWN]** my own inference or knowledge, not read in a source. Flagged so you can discount it.

Environment facts [BIN/files]: `pyluxcore.Version()` returns `2.10.1`. The Linux wheel bundles OIDN **2.3.1** (`libOpenImageDenoise*.so.2.3.1`) with the CPU device module only (`libOpenImageDenoise_device_cpu`), plus a stand-alone `oidnDenoise` executable in `pyluxcore.oidn/`. The Windows wheel is built by the same recipe; I could not open it, so "Windows also has OIDN 2.3.1" is [OWN] inference. (LuxCoreDeps `main` today pins OIDN 2.5.0, which is what 2.11+ uses.)

Caveat on [BIN]: LuxCore builds many property names at run time or stores them as split 8-byte immediates, so a full-string count of 0 is a warning, not proof. Where I got 0 I list the fragment I found and the source line that settles it. The full table is in section 14.

---

## 1. Findings that change the picture (read these first)

1. **The INTEL_OIDN plugin's `sharpness` defaults to 0.1 and blends 10 % of the noisy, undenoised pixel back into the output.** Code: `out = denoised + sharpness * (original - denoised)` [SRC `intel_oidn.cpp`, `Lerp` in `luxrays/utils/utils.h`; default in `filmparse.cpp:738` `Property(prefix + ".sharpness")(.1f)`; added in commit 9fa0e136, 2020-03-02, "default value 0.1" [GIT]]. A raw firefly of value F therefore re-appears at 0.1 F after the denoiser, on top of whatever OIDN itself does with it. BlendLuxCore sets `sharpness = 0` in its own OIDN export [BlendLuxCore `export/aovs.py get_OIDN_props`]. Your settings say OIDN is "at its defaults", so you are at 0.1. Your own figure of raw night fireflies at luminance 5 to 41 would leave 0.5 to 4.1 per dot.
2. **`path.clamping.variance.maxvalue` (K) is not an absolute cap. It clamps each sample to the pixel's own running mean plus K**, and a firefly can still add K/N to the pixel. With your night value (K = 1600, 128 spp) one firefly adds up to 12.5 to a pixel whose true value may be 0.05 to 1. By day (K = 90000, 64 spp) it adds up to 1400, so the day clamp does nothing to fireflies. The same rule explains the "6 to 9 % of radiance" you measured on bulbs: a constant bright emitter of radiance S in a pixel converges to about **K x (ln N + 0.577)**, not to S (section 2.1, numbers confirmed by simulation).
3. **`path.clamping.pdf.value` does not exist in 2.10.1.** It was removed in 2017 ("now useless because of radiance clamping", commit 9e123515 [GIT]); not in the 2.10.1 source, not in the binary.
4. **Adaptive sampling cannot engage inside your budget at the defaults.** The noise map (`NOISE`) is only valid after two noise tests, which need more than `film.noiseestimation.warmup` (32) spp and then more than `film.noiseestimation.step` (32) further spp, so the first valid map exists after about 65 spp. At `batch.haltspp 64` it never exists (the sampler then treats every pixel as "infinitely noisy" and samples uniformly). At 128 spp it steers only the last ~60 spp. That is a plausible reason for "no measurable effect" (section 2.2) [SRC `filmnoiseestimation.cpp`, `sobol.cpp`, `film.cpp`; the GPU kernel has the same logic [KERNEL]].
5. **`opencl.native.threads.count = 0` cripples two of the best tools.** PhotonGI photon tracing runs on `renderNativeThreads.size() + renderOCLThreads.size()` CPU threads (one OCL thread per GPU, so 1 thread when native threads are 0) [SRC `pathoclbase.cpp:315`, `oclrenderengine.cpp:147`]. PATHOCL hybrid back/forward light tracing runs **only on the native CPU threads**; with 0 native threads no light paths are traced at all while the GPU eye paths still drop the caustic paths, so those paths would silently vanish [SRC `pathocl.cpp:144-148`, `pathoclnativethread.cpp:118`, kernel `pathoclbase_kernels_micro.cl:154,291`; BlendLuxCore text confirms "the GPU can only compute camera rays"]. The default of that property is the hardware thread count; you set 0 on purpose.
6. **Your night lights are probably not hit by BSDF-sampled rays at all.** LuxCore's `sphere`/`point` light types are `NotIntersectableLightSource` (`IsVisibleIndirect*` return false for them) [SRC `light.h:165-167`, `parselights.cpp`]. So night fireflies from such lamps are next-event-estimation (light picking) variance: a rarely picked lamp that sits close to a wall gives a huge 1/pick-probability value. MIS, `visibility.indirect.*` flags, hybrid light tracing and the PhotonGI caustic cache do not touch that mechanism. The variance clamp and sampling effort do. (Mesh lights are intersectable and do have the flags.) [OWN reasoning on top of SRC]
7. **LuxCore has no firefly filter in any release.** `master` gained one on 2026-10-09 (PR #731, `firefly.sigma` on `INTEL_OIDN`: 5x5 median/MAD outlier scaling before OIDN, "the network interprets [fireflies] as features and smears them into large blobs" [SRC code comment, GIT]). It is absent from 2.10.1 (`grep -c firefly` = 0 [BIN]) and from 2.11.0 to 2.11.2 (latest tag, 2026-09-06). BlendLuxCore master already exposes it, so it will arrive in the next release.
8. **BCD has a spike filter that can be used alone** (`filterspikes=true`, `applydenoise=false`), and BCD's sample statistics are collected on the GPU in PATHOCL. This is the only in-pipeline firefly filter available in 2.10.1 (section 2.6).

---

## 2. Tool by tool

### 2.1 Clamping: `path.clamping.variance.maxvalue`, `path.clamping.radiance.maxvalue`, `path.clamping.pdf.value`

| Item | Value |
|---|---|
| `path.clamping.variance.maxvalue` | default **0** (off) [SRC `pathtracer.cpp:1073`]. Internally named `sqrtVarianceClampMaxValue`; the number is used as an additive radiance margin K, not as a variance. |
| `path.clamping.radiance.maxvalue` | legacy alias of the same value (old radiance clamp "now converted in variance clamping"); the new name wins if both are set [SRC `pathtracer.cpp:985-989`]. |
| `path.clamping.pdf.value` | **removed in 2017**; not in source, not in binary (0 hits; the `value` tail is too common to prove anything, the commit history does) [GIT 9e123515, 4180f1b5]. |
| BIN | `path.clamping.variance.maxvalue` 1, `path.clamping.radiance.maxvalue` 1. |
| PATHOCL | Yes, same formula in the GPU kernel (`VarianceClamping_Clamp3` in `varianceclamping_funcs.cl`) [KERNEL]. Changing K needs no kernel recompile (commit d67a3eb4, 2019-12-26 [GIT]). |

**What exactly is clamped** [SRC `varianceclamping.cpp`, KERNEL]. For every eye-path sample, before it is added to the film, and separately for each radiance (light) group:

```
mean   = pixel's current film value for that group  (RADIANCE_PER_PIXEL_NORMALIZED / weight)
high   = max_channel(mean) + K
low    = max(min_channel(mean) - K, 0)
sample = sample scaled (all three channels by one factor, hue kept) so that its max channel is <= high
         (and scaled up if its max channel is < low)
if the pixel has no samples yet:  sample is scaled so its max channel <= K
```

- It acts on the **whole path's summed radiance** per radiance group (direct + indirect + emission together), not per light and not per bounce. It also clamps these AOV contributions against their own film means: DIRECT_DIFFUSE/GLOSSY, EMISSION, INDIRECT_DIFFUSE/GLOSSY/SPECULAR.
- It is applied **only to eye samples** (`RADIANCE_PER_PIXEL_NORMALIZED`); light-tracing splats (hybrid mode) are never clamped [SRC `pathtracer.cpp:916-928`, comment "I clamp only eye paths samples"].
- The film in PATHOCL is cumulative on the GPU, so "mean" is the true running mean [SRC `pathoclopenclthread.cpp`; film is only cleared at start/edit].
- Consequences (my derivation from the formulas, **[OWN]**, checked by a 5-line simulation):
  - A firefly of any size F in a pixel with mean m adds at most `(m + K) / N` to that pixel after N samples. K=1600, N=128: +12.5. K=90000, N=64: +1406. K=100, N=128: +0.8. K=30: +0.24.
  - A constant bright emitter (S per sample) converges to `K x H_N` (H_N is the harmonic number, about ln N + 0.577), because each sample may only exceed the running mean by K. K=1600, N=128, S=1e5: **8.7 %** of S. This matches your measured "6 to 9 %". For S=1e6 it is 0.9 %. K=50 would cap the same emitter at 272.
  - So the clamp cannot tell a camera-visible emitter from a firefly in the same pixel. Lowering K for fireflies always eats the lamp faces and glow meshes first, and next the walls right next to lamps (their legitimate samples exceed mean + K).
- Way around the emitter loss (not tried by you, **[OWN]** design idea built on [SRC]): clamping is per radiance group against that group's own mean, and each group is scaled after the clamp by `film.imagepipelines.<N>.radiancescales.<G>.globalscale` (also `.rgbscale`, `.enabled`, `.temperature`, `.reverse`, `.normalize`; names verified in `filmparse.cpp:554-562`, `.radiancescales`/`.globalscale`/`.rgbscale` in the binary). Put the camera-only glow meshes and lamp faces in their own light group (`scene.materials.<m>.emission.id`), give them `emission.gain` of 1/s, and scale that group by s in the denoise pipeline. The clamp then sees `R/s`, which stays below `K x H_N`, while the other group can be clamped with a small K. You already read `RADIANCE_GROUP` outputs for the sky, so the plumbing exists. Remaining bias: walls near lamps.
- BlendLuxCore's heuristic for K: `K = (10 x Y)^2`, with Y the average film luminance (`session.GetFilm().GetFilmY()` after about 10 s of unclamped rendering) [BlendLuxCore `utils/render.py find_suggested_clamp_value`]. Its UI default "Max Brightness" is 10; "Clamp Output" is off by default. `Film.GetFilmY` exists in 2.10.1 [BIN 3 hits].
- Risks: bias (energy loss, darker lamp-adjacent surfaces, loss of speculars); no cost in time.
- Addresses: fault 1 (fireflies) only, and only to the extent K is small compared with N times the tolerated dot brightness (dot residual = (m+K)/N).

### 2.2 Adaptive sampling and noise estimation

| Property | Default | BIN | Notes |
|---|---|---|---|
| `sampler.sobol.adaptive.strength` | **0.95**, clamped to [0, 0.95] | 1 | 0 = uniform. [SRC `sobol.cpp:313,353`] |
| `sampler.sobol.adaptive.userimportanceweight` | **0.75** | 0 as a full string (fragment `sampler.sobol.adaptive.userimpor` found, 1) | Only used if a `USER_IMPORTANCE` channel exists. [SRC `sobol.cpp:314,354`] |
| `sampler.random.adaptive.strength` | 0.95 | 2 | Same for RANDOM. |
| `film.noiseestimation.warmup` | **32** | 1 | spp before the first test. [SRC `filmproperties.cpp:35`, `film.cpp:176`] |
| `film.noiseestimation.step` | **32** | 1 | spp between tests. |
| `film.noiseestimation.filter.scale` | **4** | 1 | Averaging window `(scale+1)^2` px; 0 disables the filtering and the NOISE update. |
| `film.noiseestimation.index` | **0** | 1 | Image pipeline the test measures. |

How it works [SRC `filmnoiseestimation.cpp`, `sobol.cpp:165-190`, `film.cpp:294,1391-1411`]:

- A NOISE estimator is created automatically when the sampler needs the NOISE channel (strength > 0), with the defaults above; you only need to set the `film.noiseestimation.*` properties to change them. Tests run inside `UpdateStats()` (your poll loop calls it), so the cost is one extra image-pipeline run of `film.noiseestimation.index` plus CPU loops over the image per test (tens of ms at 1024x768, **[OWN]** estimate).
- Per pixel: `error = (|dR|+|dG|+|dB|) / sqrt(R+G+B)` between the pipeline image now and at the previous test; box-averaged over `scale`; converted to a z-score clamped to +-6 sigma; normalised to [0, 1]. The first test only stores the reference image; the second test is the first to produce NOISE. Needs `> warmup` spp for test 1 and `> step` more spp for test 2.
- The sampler then draws a pixel in a pass with probability `max(noise, 1 - strength)`. With strength 0.95 a converged pixel still gets 5 % of passes, the noisiest 100 %, an average pixel about 50 %. So the average spp (what `batch.haltspp` counts) is spent about 2:1 on noisy against typical pixels. Same code in the GPU kernel [KERNEL].
- Timeline at your halts: haltspp 64: NOISE never valid, uniform sampling. haltspp 128: NOISE valid from about 65 spp, so about 60 spp are steered.
- The default metric is linear radiance (your pipeline index 0 is `TONEMAP_LINEAR` scale 1). The z-score normalisation helps, but bright regions (windows, lamps) dominate absolute differences, and dark shadow/ceiling noise, the thing OIDN turns into blotches, is under-weighted. BlendLuxCore builds a **separate noise-detection pipeline** (its tone mapper + `GAMMA_CORRECTION` value 2.2) and sets `film.noiseestimation.index` to it [BlendLuxCore `export/aovs.py:140-143, 272-281`]; its defaults are `warmup` 8 and `step` 32 [BlendLuxCore `properties/config.py`]. This is the variant that differs from your "adaptive sampling on the linear image" trial.
- Optional extra: a per-pixel `USER_IMPORTANCE` map (declare a film output of type `USER_IMPORTANCE`, fill with `Film.UpdateOutputFloat`; `UpdateOutputFloat` 4 hits [BIN]). Threshold = `lerp(0.75, noise, importance)` when importance > 0 (so 75 % user, 25 % noise); importance 0 means the floor `1 - strength` only. Not explored further.
- GPU memory: none beyond one float per pixel. PATHOCL support: yes (NOISE buffer is copied to the GPU, `pathoclbaseoclthreadfilm.cpp:349`).
- Risks: the noise estimate counts fireflies as noise (fireflies attract samples, which dilutes them, usually fine); measuring a denoised pipeline would be both slow and wrong (point `.index` at a non-OIDN pipeline).
- Addresses: fault 2 (dark, noisy regions get more samples before OIDN sees them); mildly fault 1 (more samples around fireflies dilute them).

### 2.3 Noise halt: `batch.haltnoisethreshold` and sub-properties (and its older alias `batch.haltthreshold*`)

| Property | Default | BIN |
|---|---|---|
| `batch.haltnoisethreshold` | **-1** (off) | 8 |
| `batch.haltnoisethreshold.warmup` | **64** | 1 |
| `batch.haltnoisethreshold.step` | **64** | 1 |
| `batch.haltnoisethreshold.filter.enable` | true | 1 |
| `batch.haltnoisethreshold.stoprendering.enable` | true | 1 |
| `batch.haltnoisethreshold.index` | 0 | 1 |

[SRC `filmproperties.cpp:37-41`, `filmparse.cpp:878-912`, `filmconvtest.cpp`, `film.cpp:1389-1411`]

- Test: max over RGB of `|image_now - image_at_last_test|` per pixel (linear pipeline value, not tone-mapped); a pixel is "to do" if that exceeds the threshold. Rendering stops when **zero** pixels are to do (convergence 100 %), checked every `step` spp after `warmup`. One firefly pixel that changes by more than the threshold between two tests blocks the halt, so this halt is hostile to fireflies and needs a `haltspp` backstop. With warmup/step 64 it cannot fire before 129 spp.
- `filter.enable`: in 2.10.1 only blurs the optional `CONVERGENCE` AOV; it does not change when rendering stops (the to-do count is taken before the blur) [SRC `filmconvtest.cpp`]. `stoprendering.enable`: parsed and serialised but **not read anywhere else in the 2.10.1 source** [SRC grep], so it appears inert here (my reading; I did not run it).
- BlendLuxCore passes the threshold as `value/256` and keeps the default pipeline index [BlendLuxCore `export/halt.py`].
- Does not help either fault directly. Not recommended as a trial.

### 2.4 INTEL_OIDN plugin (what LuxCore 2.10.1 actually does with OIDN)

Properties (`film.imagepipelines.<N>.<M>.<name>`) [SRC `filmparse.cpp:735-741`]:

| Property | Default | BIN | Meaning |
|---|---|---|---|
| `.type` = `INTEL_OIDN` | | 1 | |
| `.filter.type` | `"RT"` | (`.filter.type` ambiguous: also `film.filter.type`; source settles it) | OIDN filter. Only `RT` makes sense; `RTLightmap` is for lightmaps. |
| `.oidnmemory` | **6000** (MB) | 1 | Passed as OIDN `maxMemoryMB`. |
| `.sharpness` | **0.1**, clamped [0, 1] | 3 (shared with `OPTIX_DENOISER`) | `out = denoised + s*(raw - denoised)`. |
| `.prefilter.enable` | **true** | 1 | See below. |
| anything else | no | | `firefly.sigma` exists only in unreleased master. |

What the plugin does [SRC `intel_oidn.cpp`; confirmed by the binary strings `cleanAux`, `maxMemoryMB`, `oidnSetFilterBool`, `oidnSetFilterInt`, and the absence of `inputScale`, `oidnSetFilterFloat`, `oidnNewCUDADevice`, `quality`]:

1. Creates an OIDN device with **`DeviceType::CPU` always**, on every platform. No GPU OIDN, even though the wheel's OIDN supports it.
2. For the main image it sets: `hdr = true` (always), `cleanAux = enablePrefiltering`, `maxMemoryMB = oidnmemory`. It does **not** set `quality` (OIDN default for `RT` is HIGH), `inputScale` (left NaN, so OIDN computes an automatic exposure for HDR), `srgb`, or `directional`.
3. Aux inputs: `ALBEDO` and `AVG_SHADING_NORMAL` film channels (their weighted averages). With `prefilter.enable` (default true) each is first denoised on its own (two extra OIDN runs, `cleanAux=false` for those) and then the colour pass runs with `cleanAux = true`. With prefilter off: aux are used raw and `cleanAux = false`. If ALBEDO is missing, no aux at all; normal is only used together with albedo. Log lines: "[IntelOIDNPlugin] Applying single OIDN".
4. The colour input is the film's `IMAGEPIPELINE` buffer at that point in the pipeline (so INTEL_OIDN placed first sees raw radiance). Output is blended with the input by `sharpness` (point above).
5. Everything runs on the CPU after the GPU film is copied back; it has no hardware-pipeline version.

OIDN version and behaviour [DOC, OIDN `CHANGELOG.md` v2.3.0]: 2.3.1 is bundled. v2.3.0 made the HIGH-quality filter "significantly" better for exactly the combination LuxCore uses (HDR colour + albedo + normal + `cleanAux`, i.e. prefilter on) at about **2x the cost** of before; the older speed is the BALANCED mode, which the plugin cannot select. OIDN's docs say `cleanAux` "should *not* be enabled for noisy auxiliary images to avoid residual noise" and that aux should be prefiltered when noisy; OIDN does not say anything about fireflies. Importance-sampled pixel filters are supported, splatted (weighted) ones are not [DOC api.md ~1042-1049]; PATHOCL eye paths use an importance-sampled filter, light-tracing splats do not (BlendLuxCore forces `film.filter.type = NONE` when it combines the denoiser with hybrid light tracing: "Light traced caustics are not properly denoised with pixel filtering" [BlendLuxCore `utils/__init__.py:581`]).

What is known about fireflies and OIDN: [FORUM, snippet] a LuxCore developer (B.Y.O.B.) wrote that OIDN may extrapolate bright fireflies into artifacts and suggested clamping or turning off indirect-specular visibility of the offending material/light; [GIT 49013343 code comment] "Fireflies are the worst OIDN input: the network interprets them as features and smears them into large blobs"; Blender reports show OIDN producing black spots next to fireflies (negative output clamped to zero) [FORUM-like, search snippets]. No official OIDN statement.

Cost: three CPU OIDN runs (2 aux + 1 colour at about 2x HIGH cost). Not measured here; at 1024x768 it is a few seconds on a desktop CPU [OWN]. Memory: bounded by `oidnmemory`.

Known 2.10 issues: the 2.10.1 release only fixed an nvrtc version pin and a luxcoreui crash [GIT]. Aux prefilter runs serially in 2.10.1 (parallelised in 2.11) [SRC diff]. 2.11.0 carries a note "small residual bug left in OIDN: DO NOT USE" (fixed in 2.11.1/2.11.2), irrelevant to 2.10.1.

- Addresses: fault 1 via `sharpness` (largest, free lever) and fault 2 via `prefilter.enable` A/B and the `sharpness` dial in the other direction.

### 2.5 Firefly suppression before OIDN (not in 2.10.1: the two ways to get it)

(a) **LuxCore master `firefly.sigma`** [SRC master `intel_oidn.cpp`, GIT 49013343 / PR #731, merged 2026-10-09]: default 0 = off. On a copy of the colour input: luma = 0.2126 R + 0.7152 G + 0.0722 B; 5x5 median and MAD; a pixel is a firefly if `luma > med + sigma x (1.4826 x MAD + 1e-4)` **and** `luma > 1.3 x` the maximum of the ring outside its 3x3 core (isolation test, so real detail and 2x2 clusters are handled); a firefly is scaled by `limit/luma` (Inf is dropped). The raw film is untouched and the sharpness blend still mixes the raw input back in. BlendLuxCore default sigma 4.0, min 1.0. Not in any tagged release (latest tag 2.11.2, 2026-09-06; `firefly` count in the 2.10.1 binary = 0). Using it means building LuxCore from `master`; not a drop-in.

(b) **Do it in the project** [OWN design, using facts above]: the engine already reads raw film outputs as numpy arrays. A project-side step could (1) take the raw colour (and ALBEDO and AVG_SHADING_NORMAL), (2) apply the same median/MAD isolation filter, (3) run OIDN outside LuxCore with the bundled `oidnDenoise` (usage printed by `--help`: `--hdr`, `--alb`, `--nrm`, `--clean_aux`, `-q default|balanced|high|fast`, `--is/--input_scale`, `-d cpu|cuda|...`, `--maxmem`; PFM files; two runs for prefiltering aux, then colour with `--clean_aux`). Gains: control over `quality`, `inputScale`, masking of camera-visible emitters, and the filter; also the `sharpness` blend can be done on the cleaned image. Costs: engineering, file I/O, same CPU time. The Linux wheel's `oidnDenoise` is a CPU build; whether the Windows one has the CUDA device module is unknown (the wheel contents were not inspected).

### 2.6 BCD_DENOISER

Properties (`film.imagepipelines.<N>.<M>.<name>`) [SRC `filmparse.cpp:698-731`]; all 12 suffixes present in the binary (1 hit each):

| Property | Default |
|---|---|
| `.warmupspp` | 2 (min 1) |
| `.histdistthresh` | 1.0 |
| `.patchradius` | 1 |
| `.searchwindowradius` | 6 |
| `.mineigenvalue` | 1e-8 |
| `.userandompixelorder` | true |
| `.markedpixelsskippingprobability` | 1.0 |
| `.threadcount` | 0 (all hardware threads) |
| `.scales` | 3 |
| `.filterspikes` | **false** |
| `.applydenoise` | **true** |
| `.spikestddev` | **2.0** |

- **PATHOCL: supported.** When a BCD plugin is in any pipeline, the GPU film allocates and updates per-pixel sample statistics (count, squared weight sum, mean RGB, 6 covariance floats, a 20-bin x 3 histogram = 71 floats = 284 B per pixel, about **223 MB at 1024x768**) and `Film_AddSample` feeds them from every sample [SRC `pathoclbaseoclthreadfilm.cpp:363-378,851`, KERNEL `film_funcs.cl`, `SamplesAccumulator.h`]. They are copied back to the host when the film is received. The denoise itself is **CPU only** (`m_useCuda = false`) [SRC `bcddenoiser.cpp`].
- Algorithm: denoises from sample histograms and covariances; designed "in a high spp context (production rendering)" [BCD README]. LuxCore scales samples so the film maximum at warm-up maps to 2.5 and clamps each sample to 2.5 before histogramming; the image it rebuilds is clamped to the same range [SRC `filmdenoiser.cpp`, `bcddenoiser.cpp`]. BlendLuxCore recommends the RANDOM sampler for BCD [BlendLuxCore `RANDOM_DESC`] and suggests more `scales` for blotchiness. Speed not measured; CPU multi-threaded, slower than OIDN [OWN]. At 64 to 128 spp I would not expect it to beat OIDN [OWN].
- **Quality on fireflies:** the denoiser proper keeps spikes unless the spike filter runs; the LuxCore developer wrote on the forum that a "remove fireflies only" mode was not added [FORUM snippet], but the code now has one: `filterspikes=true` with `applydenoise=false` runs only `SpikeRemovalFilter`: for each pixel the 3x3 neighbourhood mean and standard deviation (n-1) are computed on the **mean image**; if any channel deviates by more than `spikestddev` sigma, the pixel (colour, sample count, histogram, covariance) is replaced by the neighbourhood's L1 medoid pixel [SRC `SpikeRemovalFilter.cpp`]. A lone outlier in a 3x3 window reaches at most **8/3 = 2.67 sigma** (my arithmetic), so useful `spikestddev` values lie in about 2.0 to 2.6: 2.0 (default) also replaces roughly 10 to 20 % of ordinary noisy pixels by a neighbour (texture loss), values near 2.5 only catch near-isolated spikes, 2.7 or more catches nothing.
- Chain: BCD plugin first (it clears the pipeline buffer and rewrites it from its accumulators), then `INTEL_OIDN` as a later plugin in the same pipeline [SRC `bcddenoiser.cpp Apply`; **chain not run by me**].
- Risks: +223 MB VRAM at 1024x768 (8 GB card), per-sample atomic cost [OWN], colour range clamp at warm-up film max, the BCD image is built from sample statistics rather than the film buffer (differences in HDR highlights possible), medoid substitution blurs texture, interplay with the `radiancescales`.
- Addresses: fault 1 (spike pre-pass); not recommended for fault 2.

### 2.7 OPTIX_DENOISER (not asked, but you run CUDA + OptiX)

`film.imagepipelines.<N>.<M>.type = OPTIX_DENOISER`; `.sharpness` default 0.1, `.minspp` default 0 [SRC `filmparse.cpp:763-766`; BIN `OPTIX_DENOISER` 1, `.minspp` 1]. Runs on the CUDA device in the GPU image pipeline (needs `film.opencl.enable` true on that device and OptiX available; throws otherwise), HDR model (`OPTIX_DENOISER_MODEL_KIND_HDR`), uses ALBEDO and AVG_SHADING_NORMAL when present, no aux prefiltering [SRC `optixdenoiser.cpp`]. Milliseconds on the GPU, no CPU OIDN time. Quality against OIDN here is unknown; no reason to expect better firefly handling [OWN]. Windows only for you (no OptiX in WSL). Worth an A/B for fault 2 only.

### 2.8 PhotonGI (`path.photongi.*`): indirect and caustic caches

Defaults [SRC `pgicproperties.cpp:63-98`] and binary check (all present as full strings except `safesave`, whose fragment `path.photongi.persistent.safesav` is there):

| Property | Default (2.10.1) | BlendLuxCore default |
|---|---|---|
| `path.photongi.indirect.enabled` | **false** | (UI) |
| `path.photongi.caustic.enabled` | **false** | false |
| `path.photongi.sampler.type` | `METROPOLIS` (`RANDOM` allowed) | not exposed |
| `path.photongi.photon.maxcount` | 100,000,000 | 20,000,000 |
| `path.photongi.photon.maxdepth` | 4 | 8 |
| `path.photongi.photon.time.start/.end` | 0 / -1 (off) | |
| `path.photongi.glossinessusagethreshold` | 0.05 | 0.049 ("so that default roughness 0.05 is cached") |
| `path.photongi.visibility.lookup.radius` | 0 = auto | |
| `path.photongi.visibility.lookup.normalangle` | 10 | |
| `path.photongi.visibility.targethitrate` | 0.99 | |
| `path.photongi.visibility.maxsamplecount` | 1,048,576 | |
| `path.photongi.indirect.maxsize` | 0 = stop on `haltthreshold` | 0 |
| `path.photongi.indirect.haltthreshold` | 0.05 | 5 % ("final"), 15 % ("preview") |
| `path.photongi.indirect.lookup.radius` | 0 = auto | auto |
| `path.photongi.indirect.lookup.normalangle` | 10 | 10 deg |
| `path.photongi.indirect.usagethresholdscale` | 8 | 8 |
| `path.photongi.indirect.filter.radiusscale` | 3 | |
| `path.photongi.caustic.maxsize` | 100,000 | 100,000 |
| `path.photongi.caustic.updatespp` | 8 | 8 (periodic update on) |
| `path.photongi.caustic.updatespp.radiusreduction` | 0.96 | 0.96 |
| `path.photongi.caustic.updatespp.minradius` | 0.003 | 0.003 |
| `path.photongi.caustic.lookup.radius` | 0.15 | 0.075 |
| `path.photongi.caustic.lookup.normalangle` | 10 | 10 deg |
| `path.photongi.debug.type` | `none` (also `showindirect`, `showcaustic`, `showindirectpathmix`) | off |
| `path.photongi.persistent.file` / `.safesave` | "" / true | |

Material switch: `scene.materials.<name>.photongi.enable` (default true; volumes default false) [SRC `parsematerials.cpp:555`].

- **PATHOCL: supported** (cache uploaded to the GPU, `compilephotongi.cpp`, `pathoclbaseoclthreadinit.cpp InitPhotonGI`); **not** for RTPATHOCL [SRC `pathoclbase.cpp:309`]. BlendLuxCore says it is "only supported by the unidirectional Path engine" and only used for final renders.
- How it works [SRC `photongicache.cpp`, `pathtracer.cpp:486-545`, `pgicvisibility.cpp`]: (1) **visibility pass from the camera** places cache entries only where the camera sees (so the cache depends on camera and scene); radius auto = 2 % of the image plane; (2) photons are traced from the lights in steps of 2,000,000 until the estimated error is below `haltthreshold` or `photon.maxcount` is reached (indirect), or until `caustic.maxsize` is filled; (3) a radiance photon is stored per entry. At render time, on the **second and later diffuse (or sufficiently glossy) hit, if the hit is farther than `usagethresholdscale x radius` from the previous vertex, the path is terminated and the cached indirect radiance is used**; near corners it falls back to brute force. The caustic cache adds photon-density lookups on diffuse/glossy hits for paths that came through specular events. Direct light (first hit) is still sampled normally, so night near-lamp NEE fireflies stay.
- Not cached: transmitting and specular materials, glossy ones below the glossiness threshold.
- **Build time/CPU:** all CPU. Visibility particles use all hardware threads; photon tracing uses `renderNativeThreads + renderOCLThreads` threads, i.e. **1 thread with `opencl.native.threads.count = 0`** (section 1, item 5). Throughput is logged as "M photons/sec". Typical interior needs tens of millions of photons [OWN guess; BlendLuxCore default cap is 20 M]; at an assumed 0.3 to 1 M photons/s per thread that is tens of seconds to minutes on one thread; I did not measure. Your previous DLS_CACHE experience (4 to 66 s start delay) is the right order of magnitude to expect.
- **Memory:** bounded, unlike DLS_CACHE: radiance photons = number of cache entries (~100 B each, scene dependent, likely < 100 MB for a room), caustic photons <= `caustic.maxsize` (100,000 x ~60 B), BVH on top; the log prints "PhotonGI total memory usage". Photon count is bounded by `photon.maxcount`. The caches are also uploaded to the GPU (VRAM).
- **Caustic cache updates:** every `updatespp` spp (default 8) the cache is dropped, the lookup radius is reduced, photons are re-traced and re-uploaded, stalling rendering each time [SRC `pgicupdate.cpp`]; `updatespp = 0` disables updates (a static, blurrier cache).
- **Persistence:** `path.photongi.persistent.file`: if the file exists it is **loaded without any check against scene, camera or settings**; if not, it is built and saved [SRC `photongicache.cpp:366-381,516`]. Valid only for a repeat of the same camera + scene.
- **Known artifacts:** [BlendLuxCore UI text] "splotches and light leaks near corners; use a larger Brute Force Radius Scale (`indirect.usagethresholdscale`)" and caustic cache "at the cost of blurring"; [FORUM snippets, 2019 thread + wiki] cache splotches/bleeding in corners and complex areas, the developer said they could not fully eliminate them, interior leaks through thin geometry (single-plane roofs); metropolis caches can flicker between frames; one user needed a clamp of 20000 with a 10 M-photon caustic cache and still had fireflies. [GIT 45cea738, 2026-11-12, master] the METROPOLIS photon sampler's mutation-size adaptation can drift non-positive; a master-only fmod patch turned that into caustic fireflies and flicker (mean |d| 0.09, max 5.3 at 32 spp) and was corrected; 2.10.1 has the same single-wrap `Mutate` as 2.11.2 and therefore the old, harmless behaviour (invalid candidates filtered at the deposit site). `path.photongi.sampler.type = RANDOM` avoids Metropolis entirely [SRC] (cost: noisier cache, [OWN]).
- Addresses: fault 2 (smooth, nearly noise-free indirect light on ceilings and in shadows, the soft clouds OIDN produces from low-frequency GI noise); fault 1 only for caustic-type fireflies (lamp in `glass` cover, glossy table lit by a lamp) via the caustic cache. Does not touch direct-light fireflies.

### 2.9 Hybrid back/forward light tracing (`path.hybridbackforward.*`)

| Property | Default (2.10.1) | BlendLuxCore |
|---|---|---|
| `path.hybridbackforward.enable` | false | "Add Light Tracing" off |
| `path.hybridbackforward.partition` | **0.8** | OpenCL default 0 (sent as `1 - 100 %`) |
| `path.hybridbackforward.glossinessthreshold` | 0.05 | 0.049 |

[SRC `pathtracer.cpp:1064-1066`; BIN all 3 present]

- **Meaning of "partition"** [SRC `pathtracer.cpp:895-912`]: each CPU native thread tracks `eyeSamples / lightSamples` (start 0/1) and traces an eye path when that ratio is below `partition`, otherwise a light path. 0.8 therefore gives about 44 % eye / 56 % light paths per CPU thread; **0 = light paths only; 1.0 = eye paths only** (special case). BlendLuxCore's OpenCL default sends `partition = 0`, i.e. CPU threads do pure light tracing and the GPU does all the eye paths.
- **PATHOCL: supported, but split.** GPU kernel: eye paths only, with caustic eye paths dropped (`EyePathInfo_IsCausticPath` in `pathoclbase_kernels_micro.cl`). Light paths: **CPU native threads only**, using a METROPOLIS sampler with `sampler.metropolis.addonlycaustics = true`, splatted to the `RADIANCE_PER_SCREEN_NORMALIZED` channel [SRC `pathoclnativethread.cpp:118-140`, `pathocl.cpp:144-160`, `pathoclbase.cpp:203-206`]. Needs `opencl.native.threads.count > 0`; with 0 nothing traces light paths.
- **What a "caustic path" is** [SRC `pathinfo.cpp:96-113`]: eye path whose first vertex is non-specular and **all later vertices are (nearly) specular** (specular, or glossy with glossiness <= `glossinessthreshold`), i.e. diffuse-specular-light: a lamp inside a `glass` cover lighting a sofa, a mirror-like glossy table lit by a lamp. Those eye paths are removed from the eye estimate (both the BSDF-hit and the NEE connection) and the light paths supply them. Archglass is shadow-transparent, so NEE already handles lamps behind archglass; the gain is for real `glass` and near-mirror glossy materials.
- **Costs:** CPU threads (you have them off), a second film channel, and `batch.haltspp` can take two values (eye, light); a single value counts eye+light samples together [SRC `film.cpp:1349-1368`].
- **Risks:** light-tracing splats are **not variance-clamped** (clamp applies to eye samples only), so any firefly they produce passes straight through; light-traced caustics are "not properly denoised with pixel filtering" (BlendLuxCore forces `film.filter.type = NONE` with the denoiser) [BlendLuxCore]; light tracing from many small lamps at night is noisy; the glossy threshold needs care (a glossy table with glossiness above the threshold stays on the eye path).
- Addresses: fault 1, only the specular-chain class (not near-lamp NEE fireflies, not sky/sun through windows).

### 2.10 Environment-light visibility cache (sky, sky picture)

Per env light, `scene.lights.<name>.visibilitymapcache.<x>` [SRC `parselights.cpp:253,276,421`, `envlightvisibilitycache.cpp:821-834`]; supported light types: **`sky2`, `infinite`, `constantinfinite`**. **Not the sun.** All names present in the binary (1 hit each).

| Property | Default | BlendLuxCore |
|---|---|---|
| `.enable` | **false** | UI option, applied to env lights; "Quality" 0.5 |
| `.map.quality` | 0.5 (0..1) | 0.5 |
| `.map.tilewidth`, `.map.tileheight` | 0 = auto from quality | 0 |
| `.map.tilesamplecount` | 0 (auto; parsed as max(1, v)) | 0 |
| `.map.sampleupperhemisphereonly` | false | passed from light setting |
| `.visibility.maxsamplecount` | 1,048,576 | |
| `.visibility.maxdepth` | 4 | |
| `.visibility.targethitrate` | 0.99 | |
| `.visibility.radius` | 0 = auto (7.5 % of image plane) | |
| `.visibility.normalangle` | 25 | |
| `.persistent.file` / `.safesave` | "" / true | file option |

- **What it is:** a camera-driven grid of cache entries; each holds a map of which parts of the env map (the sky luminance map, 1024x512 by default) are **visible** from that spot; direct-light sampling and the MIS pdf of the BSDF hit both use it. In effect automatic portals: sky/sun-picture samples go to the windows. There are no manual portals in the 2.10.1 scene API (only in the `.lxs` parser). BlendLuxCore text: "Enable in scenes where the world environment is only visible through small openings (e.g. a room with small windows). Do not use in open scenes ... might consume a lot of RAM. Only used during final render" [DOC].
- **PATHOCL: supported** (kernels `elvc_funcs.cl`, `elvc_types.cl`; uploads in `pathoclbaseoclthreadinit.cpp`, `compilelights.cpp`); a forum post says the developer added OpenCL support and a user ran out of 8 GB VRAM on an interior [FORUM snippet].
- **Build cost** [SRC `envlightvisibilitycache.cpp:136-160, 515-570`]: runs at scene preprocessing, on **all hardware threads** (OpenMP; independent of `opencl.native.threads.count`). Per cache entry it traces `tilesX x tilesY x tileSampleCount` shadow rays. From `ParamsEvaluation` for a 1024x512 map: quality < 0.33 gives 16x16 tiles and 4 to 12 samples (about 1,000 to 3,000 rays per entry); 0.33 to 0.66 gives 32x32 tiles and 12 to 22 samples (about 12,000 to 22,000 rays); >= 0.66 gives 64x64 tiles and 22 to 32 samples (90,000 to 131,000 rays). Entry count depends on the view (1e3 to 1e5, **[OWN]**). So **the default 0.5 is roughly 10x dearer than 0.3**. I did not time it; expect seconds to a minute or more per view at 0.5 on a desktop CPU, [OWN].
- **Memory:** per entry a `tilesX x tilesY` float distribution (about 2 KB at 16x16 tiles, 8 KB+ at 32x32, 32 KB+ at 64x64), uploaded to the GPU; shared tile distributions on top. 20,000 entries at quality 0.5 is on the order of 100 to 200 MB [OWN].
- **Persistence:** same unchecked load-if-exists logic as PhotonGI.
- **Risks/known:** results scene dependent; one forum comparison: interior best with the cache, product-viz worst [FORUM snippet]; camera dependent (rebuild per view; the sh3d render is per view anyway); a user reported VRAM exhaustion on 8 GB.
- Addresses: fault 1 **by day** (white dots on walls and window frames from sky/sky-picture light that reaches surfaces only by lucky BSDF rays through the windows) and the day noise generally. Does nothing at night (no env light) and nothing for the sun.

### 2.11 Visibility flags, light importance, emission settings

- **Light flags** `scene.lights.<name>.visibility.indirect.diffuse.enable`, `.glossy.enable`, `.specular.enable` (default true) exist for `sky2`, `infinite`, `sun`, `constantinfinite` only [SRC `parselights.cpp:244-246,271-273,291-293,416-418`]. For emissive materials the same flags are `scene.materials.<name>.visibility.indirect.*` [SRC `parsematerials.cpp:548-550`]. `sphere`/`point`/`spot` lights have no flags because they are not hit by BSDF rays. All names present in the binary.
- **Exact semantics** [SRC `pathtracer.cpp:251-262, 267-330, 218-224`]: depth 0 (camera sees the light) is always visible. At a later path vertex the BSDF-sampled "hit the light" contribution is added only if the flag for the previous bounce type (diffuse/glossy/specular) is true. In the NEE code, `misEnabled` requires the same flag; when the flag is false MIS is off and the NEE sample takes the **full weight 1**. So setting a flag to false for a bounce type means "that light is only found by next-event sampling after such bounces": unbiased wherever NEE can reach it (not through real refractive glass or mirrors), and it removes the high-variance BSDF-hit fireflies of that light. If NEE cannot reach the light (via real `glass` windows, perfect mirrors) that light is lost for those paths.
  - Candidate: sun and sky lights with `indirect.diffuse/glossy = false` (sky behind archglass windows: archglass is shadow-transparent, so NEE passes). The forum developer's tip for fireflies that OIDN smears is the same idea (disable indirect specular visibility of the offender) [FORUM snippet].
  - The sun's BSDF hits already get near-zero MIS weight (very high NEE pdf), so the gain is mainly for the sky/sky picture, where the env visibility cache is the more principled fix.
- **Importance:** `scene.lights.<name>.importance` (default 1) and `scene.materials.<name>.emission.importance` (default 1) multiply the light's selection weight. LOG_POWER weight is `log(1 + power) x importance`, POWER `power x importance`, UNIFORM `importance` [SRC `logpower.cpp:48`, `power.cpp:48`, `uniform.cpp`]. The weights are global (not per shading point), so importance can only bias the global pick table; one light per room cannot be preferred locally. `lightstrategy.type` is `LOG_POWER` by default [SRC] (binary: assembled at run time, count 0 as a full string).
- **Other per-material:** `scene.materials.<name>.emission.directlightsampling.type` = `AUTO|ENABLED|DISABLED`; `.photongi.enable`.
- Addresses: fault 1 by day (sky/sun) mostly; nothing for night sphere-light NEE.

### 2.12 Russian roulette (`path.russianroulette.*`)

`path.russianroulette.depth` default **3** (min 1), `path.russianroulette.cap` default **0.5**, clamped [0, 1] [SRC `pathtracer.cpp:1071-1072, 981-982`; BIN 1 hit each]. RR starts when `diffuseDepth + glossyDepth >= depth` and the last bounce was not specular; survival probability is `clamp(mean_rgb(bsdf weight), cap, 1)` and survivors are divided by it [SRC `pathinfo.cpp:34`, `renderengine.h:139`, `pathtracer.cpp:621-630`, `pathdepthinfo.cpp:54`]. Dark fabrics (weight about 0.05) therefore survive with probability 0.5 and are boosted x2: a mild variance source. `cap = 1` turns RR off at the cost of longer paths (your depth is 12): small change in dot count, some cost, **[OWN]** expectation. BlendLuxCore deliberately does not expose RR ("good default values that should very rarely need adjustment"); a 2012 commit says the cap was tuned to reduce fireflies on long paths [GIT 8c43342d]. Low priority.

### 2.13 Other knobs that matter

- **Pixel filter:** `film.filter.type` default `BLACKMANHARRIS`, `film.filter.width` default **2.0** in LuxCore (BlendLuxCore uses 1.5) [SRC `filter.cpp:111`]. PATHOCL importance-samples it, so OIDN is happy; it still spreads a firefly over about 2 px radius before the denoiser sees it. `NONE` keeps dots to one pixel (the shape spike filters and median filters handle best, **[OWN]**); BlendLuxCore only forces `NONE` for hybrid light tracing or BIDIR. A free A/B, but it also changes AA softness.
- **`path.albedospecular.type`** (`REFLECT_TRANSMIT` default, also `ONLY_REFLECT`, `ONLY_TRANSMIT`, `NO_REFLECT_TRANSMIT`) and `.glossinessthreshold` (0.05): decides what the ALBEDO/NORMAL guides show behind glass and mirrors [SRC `bsdf.cpp:160-178, 399-410`]. Noisy or misaligned guides produce blotches and smear (forum threads on albedo/normal alignment through glass and "noise in the albedo AOV really wrecks OIDN" [FORUM snippets]). Relevant to windows of `archglass` by day.
- **Per-group radiance scale** (section 2.1) and `USER_IMPORTANCE` (section 2.2).
- **`path.pathdepth.*`** you already set to 12; the Blender exporter adds +1 to the non-specular depths because LuxCore does MIS only on the last bounce [BlendLuxCore comment].

### 2.14 What BlendLuxCore exposes and recommends (Nov 2026 master, its LuxCore 2.10/2.11 era)

| UI | LuxCore property | Default | Advice in its text |
|---|---|---|---|
| Clamp Output / Max Brightness | `path.clamping.variance.maxvalue` | off / 10; suggested value `(10 x Y)^2` | "Use to reduce fireflies" |
| (not exposed) | `path.clamping.pdf.value` | n/a | no PDF clamp |
| (not exposed) | `path.russianroulette.*` | | defaults are fine |
| Add Light Tracing | `path.hybridbackforward.*` | off; OpenCL light share 100 % (CPU only) | "Enable if your scene contains caustics"; with denoiser forces `film.filter.type = NONE` |
| PhotonGI indirect/caustic | `path.photongi.*` | off; 20 M photons, depth 8, indirect halt 5 %, caustic radius 0.075, 0.1 M caustic photons | splotches/leaks near corners: raise Brute Force Radius Scale; caustic cache blurs |
| Env. Light Cache | `visibilitymapcache.*` on lights | off, quality 0.5 | "rooms with small windows"; RAM heavy; final render only |
| Light strategy | `lightstrategy.type` | LOG_POWER | LOG_POWER for env + few small lights; POWER with sun + highpoly meshlights; DLSC for many lights each lighting a small area |
| Adaptive strength / noise warmup/step | `sampler.sobol.adaptive.strength`, `film.noiseestimation.warmup/step` | warmup 8, step 32 | separate gamma-2.2 noise pipeline |
| Denoiser OIDN | `INTEL_OIDN`: `oidnmemory` 6000, **`sharpness` 0**, `prefilter.enable` true; `path.albedospecular.type` | | newest: **Firefly Suppression** (`firefly.sigma`, sigma 4) |
| Denoiser BCD | `BCD_DENOISER`: scales 3, histdistthresh 1, patchradius 1, searchwindowradius 6, **filterspikes ("Remove Fireflies") off** | | "Try more scales if blotchiness"; RANDOM sampler recommended |

Sources: BlendLuxCore `properties/config.py`, `export/config.py`, `export/aovs.py`, `properties/denoiser.py`, `utils/__init__.py`.

---

## 3. Interactions with the current engine settings (`engine.py` `_settings`)

- `opencl.native.threads.count = 0` (GPU only): blocks hybrid light tracing, slows PhotonGI to one photon thread; leaves env visibility cache unaffected. Enabling native threads also makes CPU threads render eye paths into the same film (default behaviour of PATHOCL), unless hybrid partition 0 is used, in which case they only light-trace.
- `sampler.sobol.bucketsize = 1`: fine; unrelated to the noise map.
- `film.imagepipelines.{PREVIEW}.0` is `TONEMAP_LINEAR` scale 1: it is both `film.noiseestimation.index` and `batch.haltnoisethreshold.index` by default (0), linear radiance, no gamma.
- `film.outputs`: you already read raw `DIRECT_DIFFUSE`, `EMISSION`, `INDIRECT_DIFFUSE`, `ALBEDO`, `AVG_SHADING_NORMAL` outputs; those are also variance-clamped, as AOVs, against their own means.
- `accelerator OPTIX` with CUDA: unaffected by any property above.
- VRAM (RTX 3070 Ti, 8 GB): BCD +223 MB at 1024x768; env cache and PhotonGI add entries; check the log lines ("PhotonGI total memory usage", EnvLightVisibilityCache lines).

---

## 4. Ranked shortlists

### 4.1 Fault 1: white dots that survive the denoiser

Order is by (expected effect) / (cost x risk), and what is new against your "already tried" list.

1. **`sharpness = 0` on the INTEL_OIDN plugin** (`film.imagepipelines.<LINEAR>.0.sharpness`). Why: removes the 10 % raw-pixel blend, which re-adds every firefly at 0.1 F (about 0.5 to 4 per dot at your measured night dots, up to ~140 by day). Cost: none. New: not tried. Main risk: slightly waxier, smoother output (and it moves fault 2 the wrong way); if grain returns are wanted, add them back as an explicit, controlled step. Check: count dots in a fixed crop at 0.1 vs 0.
2. **Firefly pre-filter in front of OIDN.** (a) In-pipeline now: `BCD_DENOISER` with `filterspikes=true`, `applydenoise=false`, `spikestddev` 2.3 to 2.6, `warmupspp` 2, then `INTEL_OIDN`. Cost: +223 MB VRAM, per-sample atomics, small CPU pass. Risk: medoid replacement can blur texture (watch fabric), BCD clamps colour to the warm-up film max range, chain unverified. (b) In the project: own 5x5 median/MAD isolation filter on the raw colour (the algorithm of unreleased `firefly.sigma`, sigma 4 default, isolation ratio 1.3) then external `oidnDenoise` (`--hdr --alb --nrm --clean_aux`, prefiltered aux, `-q high`, optional `--is`). Cost: engineering plus the same CPU OIDN time. Risk: replicating the plugin's prefilter and blend exactly; fewer surprises later because you control `quality`/`inputScale`. New: neither tried.
3. **Re-tune the variance clamp with the real formula** (section 2.1). Compute K from `Film.GetFilmY()` as `(10 Y)^2` as a starting point, or choose K from the dot you will tolerate: dot residual = `(m+K)/N`. To stop it eating lamp faces and glow meshes, move camera-visible emitters into their own light group with `emission.gain` 1/s and scale that group by s with `...radiancescales.<G>.globalscale`. Cost: none in time. Risk: still bias near lamps; the emitter group trick is untried and needs a check that exposure and the white-point meter (they read EMISSION) stay right. New: you tried lowering K, not decoupling emitters.
4. **By day: env visibility cache on the `sky2` and the sky-picture `infinite` light** (`scene.lights.<name>.visibilitymapcache.enable = 1`, `.map.quality` 0.3 to start; leave `.sampleupperhemisphereonly` per light), optionally `visibility.indirect.diffuse/glossy.enable = 0` on the sky and sun lights. Why: fixes the cause of day dots on walls and window frames (sky only reached by lucky BSDF rays through windows). Cost: build time (hardware threads, 10x cheaper at 0.3 than 0.5), VRAM, camera dependent. Risk: scene dependent; if windows are `glass` (not archglass) NEE cannot pass and the flags lose light. Does nothing at night.
5. **Only if dots trace to specular chains: hybrid light tracing, or PhotonGI caustic cache.** Needs `opencl.native.threads.count > 0`, `film.filter.type = NONE`, two-value `batch.haltspp`; splats unclamped. PhotonGI caustic: `path.photongi.caustic.enabled = 1`, `caustic.updatespp = 0`, `photon.maxcount` about 2e7. Do not expect effect on near-lamp NEE fireflies.
6. Low: RR `cap = 1`, `film.filter.type = NONE`, `film.filter.width` 1.5.

Not worth trying: `path.clamping.pdf.value` (gone), `stoprendering.enable` (inert), BCD denoise proper.

### 4.2 Fault 2: denoiser blotches and smeared detail, mostly at night

1. **Make adaptive sampling really engage, on a perceptual measure.** `film.noiseestimation.warmup` 8, `film.noiseestimation.step` 8 to 16 (so the first usable map exists by about 17 to 25 spp), add a pipeline with `TONEMAP_AUTOLINEAR` (or `TONEMAP_LINEAR`) + `GAMMA_CORRECTION` (`.value` 2.2) and set `film.noiseestimation.index` to it (BlendLuxCore's approach); keep `sampler.sobol.adaptive.strength` 0.95 or try 0.8. Cost: negligible; tests run in your `UpdateStats()`. Risk: the sampler is only as good as the estimate; at 64 spp the benefit may still be small; fireflies attract samples. Differs from your trial (linear, default warmup/step that cannot fire).
2. **A/B `prefilter.enable` and `sharpness` for the blotch case** (never tested against blotches). Prefilter on (default) gives `cleanAux=true` and the OIDN 2.3 "prefiltered" model (2x cost); off gives noisy-aux handling that is smoother and less detailed. `sharpness` 0 to 0.2 trades waxiness against grain/dots (it conflicts with fault 1, so decide jointly). Cost: none.
3. **PhotonGI indirect cache** (`path.photongi.indirect.enabled = 1`, `photon.maxcount` 2e7, `indirect.haltthreshold` 0.05 to 0.1, `indirect.usagethresholdscale` 8 or higher, `caustic.enabled` stays 0, `opencl.native.threads.count` > 0 for the build). Why: gives OIDN near-noise-free low-frequency indirect light on ceilings and in shadows. Cost: CPU build time (tens of seconds likely, unmeasured), bounded memory; camera dependent. Risk: its own splotches and leaks near corners (check `path.photongi.debug.type = showindirectpathmix`), blur of the lamp-lit gradients; many small lamps spread photons thin. Different from `DLS_CACHE`: that is direct-light selection, this is indirect light.
4. **Move OIDN out of LuxCore** (shared with fault 1 item 2b) to control `quality`, `inputScale`, and to mask camera-visible emitters (denoise colour minus the EMISSION layer, add it back), which removes the huge-dynamic-range lamp faces from OIDN's HDR input at night [OWN idea, not verified].
5. **`OPTIX_DENOISER` on the GPU** as an A/B for blotch character (needs `film.opencl.enable` true, Windows only; untested).
6. Not recommended: BCD denoise proper (high-spp design, CPU, +223 MB VRAM), `light strategies` (tried), more native threads without a use for them.

---

## 5. What I could not do or verify

- No timings: PhotonGI build, env cache build, BCD, OIDN run times are structural estimates from the source, not measurements (read-only task).
- `wiki.luxcorerender.org` and `forums.luxcorerender.org` returned 403 to curl and WebFetch; forum claims are from search-result snippets and are marked. I did not try to bypass the block.
- The Windows wheel was not opened: its OIDN version, and whether `oidnDenoise.exe` has the CUDA module, are inferred.
- The BCD-then-OIDN chain, the light-group radiance-scale trick and a gamma-pipeline noise estimate are designs built on the source; none was run.
- `stoprendering.enable` being inert is from grepping the source for its use, not from running it.

---

## 6. Sources

LuxCore source, tag `wheels-v2.10.1` (https://github.com/LuxCoreRender/LuxCore/tree/wheels-v2.10.1):
`src/slg/engines/pathtracer.cpp`, `src/slg/utils/varianceclamping.cpp`, `src/slg/utils/pathinfo.cpp`, `src/slg/film/imagepipeline/plugins/intel_oidn.cpp`, `.../bcddenoiser.cpp`, `.../optixdenoiser.cpp`, `src/slg/film/filmparse.cpp`, `filmproperties.cpp`, `film.cpp`, `noiseestimation/filmnoiseestimation.cpp`, `convtest/filmconvtest.cpp`, `denoiser/filmdenoiser.cpp`, `src/slg/samplers/sobol.cpp`, `src/slg/engines/caches/photongi/*`, `src/slg/lights/visibility/envlightvisibilitycache.cpp`, `src/slg/scene/parselights.cpp`, `parsematerials.cpp`, `src/slg/engines/pathoclbase/*`, `src/slg/engines/pathocl/*`, `src/slg/lights/strategies/*`, `deps/bcd-1.1/*`.
LuxCore `master` (Nov 2026): `src/slg/film/imagepipeline/plugins/intel_oidn.cpp` (firefly.sigma).
Commits and PRs (GitHub): 9e123515 and 4180f1b5 (PDF clamping removed, 2017), 9fa0e136 (OIDN sharpness, 2020), d67a3eb4 (variance clamp no recompile), 49013343 / PR #731 (OIDN firefly prefilter, 2026-10-09), 45cea738 (PhotonGI Mutate, 2026-11-12), 8c43342d (RR cap, 2012).
Releases: https://github.com/LuxCoreRender/LuxCore/releases (2.6 notes: OIDN 1.4, aux prefilter, `.prefilter.enable`; wheels-v2.10.1: two small fixes; wheels-v2.11.0 "DO NOT USE" note; wheels-v2.11.2 latest).
LuxCoreDeps: https://github.com/LuxCoreRender/LuxCoreDeps (`conanfile.py`: OIDN 2.5.0 on main).
BlendLuxCore (https://github.com/LuxCoreRender/BlendLuxCore, master): `properties/config.py`, `export/config.py`, `export/aovs.py`, `export/halt.py`, `export/light.py`, `properties/denoiser.py`, `utils/render.py`, `utils/__init__.py`.
OIDN 2.3.1 docs: https://github.com/RenderKit/oidn/blob/v2.3.1/doc/api.md and `CHANGELOG.md`.
Forum / wiki (snippets only): https://wiki.luxcorerender.org/PhotonGI, https://forums.luxcorerender.org/viewtopic.php?p=19371 ("Denoiser issues"), p=9218 ("PhotonGI cache"), p=14837 ("Env. Light Visibility Cache"), p=36814 ("animation settings"), p=30518 ("New OIDN 1.4 ...").
Blender tracker reports on OIDN and fireflies (search snippets only, not LuxCore): https://projects.blender.org/blender/blender/issues/52802, https://developer.blender.org/T51560, https://developer.blender.org/T52069.

---

## 14. Appendix: binary check table (`grep -a -c` on the 2.10.1 `.so`)

Full-string counts; `0*` = built at run time or split into immediates, fragment/source evidence in the notes column.

| Name | Count | Note |
|---|---|---|
| `path.clamping.variance.maxvalue` | 1 | |
| `path.clamping.radiance.maxvalue` | 1 | legacy |
| `path.clamping.pdf.value` | 0 | removed 2017 [GIT]; not in source |
| `sampler.sobol.adaptive.strength` | 1 | |
| `sampler.sobol.adaptive.userimportanceweight` | 0* | fragment `sampler.sobol.adaptive.userimpor` 1; in `sobol.cpp` |
| `sampler.sobol.bucketsize` / `.tilesize` / `.supersampling` / `.overlapping` | 0* | tails `bucketsize` 1, `supersampling` 2; in `sobol.cpp`; you already use bucketsize |
| `sampler.random.adaptive.strength` | 2 | |
| `film.noiseestimation.warmup` / `.step` / `.filter.scale` / `.index` | 1 each | |
| `batch.haltnoisethreshold` (+ `.warmup .step .filter.enable .stoprendering.enable .index`) | 8, 1,1,1,1,1 | `batch.haltthreshold*` aliases also present |
| `batch.haltspp` | 2 | |
| `film.filter.type` | 2 | `film.filter.width` 0* (tail `width` 273; in `filter.cpp:111`) |
| `path.russianroulette.depth` / `.cap` | 1 / 1 | |
| `path.hybridbackforward.enable` / `.partition` / `.glossinessthreshold` | 1 each | |
| `path.photongi.*` (sampler.type, photon.maxcount/maxdepth/time.start/time.end, visibility.lookup.radius/normalangle/targethitrate/maxsamplecount, glossinessusagethreshold, indirect.enabled/maxsize/haltthreshold/lookup.radius/lookup.normalangle/usagethresholdscale/filter.radiusscale, caustic.enabled/maxsize/updatespp(4)/updatespp.radiusreduction/updatespp.minradius/lookup.radius/lookup.normalangle, debug.type, persistent.file) | 1 each | `path.photongi.persistent.safesave` 0* (fragment `path.photongi.persistent.safesav` present) |
| `path.albedospecular.type` / `.glossinessthreshold` | 1 / 1 | `path.forceblackbackground.enable` 1 |
| `opencl.native.threads.count` | 1 | |
| `lightstrategy.type` | 0* | built at run time; works (you use `DLS_CACHE`); source `lightstrategy.cpp:31` |
| `INTEL_OIDN` | 1 | `.oidnmemory` 1, `.sharpness` 3, `.prefilter.enable` 1 (`.filter.type` ambiguous); `cleanAux` 1, `maxMemoryMB` 1, `oidnSetFilterBool` 1, `oidnSetFilterInt` 1, `oidnNewDevice` 1; `inputScale` 0, `oidnSetFilterFloat` 0, `oidnNewCUDADevice` 0, `firefly` 0 |
| `BCD_DENOISER` | 1 | suffixes `.warmupspp .histdistthresh .patchradius .searchwindowradius .mineigenvalue .userandompixelorder .markedpixelsskippingprobability .threadcount .scales .filterspikes .applydenoise .spikestddev` 1 each (`.scales` 7 shared) |
| `OPTIX_DENOISER` | 1 | `.minspp` 1 |
| `visibilitymapcache.enable` / `.map.quality` / `.map.tilewidth` / `.map.tileheight` / `.map.tilesamplecount` / `.map.sampleupperhemisphereonly` | 1 each | |
| `visibilitymapcache.visibility.maxsamplecount` / `.maxdepth` / `.targethitrate` / `.radius` / `.normalangle` | 1 each | `.persistent.file` 1, `.persistent.safesave` 1 |
| `.visibility.indirect.diffuse.enable` / `.glossy.enable` / `.specular.enable` | 1 each | |
| `.importance` (light) / `.emission.importance` (material) | 2 / 1 | |
| `.photongi.enable` (material) | 2 | |
| `.emission.directlightsampling.type` | 1 | |
| `film.imagepipelines.` / `.radiancescales` / `.globalscale` / `.rgbscale` | 1 / 3 / 1 / 1 | |
| `GAMMA_CORRECTION`, `TONEMAP_LINEAR`, `TONEMAP_AUTOLINEAR`, `USER_IMPORTANCE` | 1, 1, 1, 2 | |
| `GetFilmY`, `UpdateOutputFloat`, `GetOutputFloat` (pyluxcore API) | 3, 4, 4 | |
