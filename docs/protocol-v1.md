# Renderer protocol v1, as built

The renderer side of Phase 1 design §6.3 (`docs/superpowers/specs/2026-11-16-phase1-first-gpu-image-design.md`),
as built in Phase 1 Plan 1 and verified on the Windows PC (`docs/phase1-log.md`, M1). The code is the final
authority (`render-core/sunroom_render/protocol.py`, `engine.py`, `scene_cache.py`, `__main__.py`); this page
records what it sends and accepts today, plus the facts the plugin's client (Plan 3) must respect. The scene
package is specified in `docs/scene-contract.md`.

Where this differs from §6.3: error code `bad-message` is added (R7); `render` accepts `preset` only, not
separate halts (§5.1); the messages carry no job id because there is one job at a time (`tone` and `toned` name a
job folder, §3.6, §5.4).

Phase 2 Plan 1 added, still protocol v1 (additive; a client that does not know them ignores them): the status phase
`reusing` (§3.2), `done.sceneReused` and `done.times.start_s` (§3.4), the kept scene they report (§7.1), and a
different moment for the first status (§2).

Phase 2 Plan 2 added, still protocol v1 and additive (renderer **0.2.0**): the renderer tones its images itself (one
function for previews, `final.png` and re-tones: automatic exposure, filmic curve, sRGB; `docs/scene-contract.md`
§13); `frame.exposure_EV` (§3.3); `done.exposure` (§3.4); the client message `tone` (§5.4) and its answer `toned`
(§3.6), which re-tone a finished job without rendering or change the running job's exposure; `final.npz` in the job
folder (§7). The image pipeline note of `done.notes` is gone: the package's `imagePipeline` is applied.

The Phase 2 look fixes changed no message, only the version (renderer **0.3.0**): the renderer reads `lights.ceiling`
of the package, the ceiling light as SunFlow's sphere (`docs/scene-contract.md` §8). A renderer 0.2.0 does not know that
field: its copy of the schema lets `lights` hold no other, and the exporter 0.3.0 always writes it (empty with the
Ceiling lights box off), so 0.2.0 refuses every 0.3.0 package as `bad-scene`. GPU Photo 0.3.0 therefore needs renderer
0.3.0 or later and says “Update the renderer…” with an older one.

Phase 2 Plan 3 (the eye as the look reference) changed no message, only the version (renderer **0.4.0**) and one
additive part of `done`: `done.exposure` gains `whitePoint` and `meter` (§3.4). The renderer tones `auto` as a good
photograph: it measures the scene's light and balances the white (`whitePoint`), meters the exposure on the light
falling on the surfaces (`meter` “incident”), applies PBR Neutral and quantises once with a dither
(`docs/scene-contract.md` §13), and `final.npz` records the white point, the meter's reading and how the job was toned
(§7). The client's messages and the schema are unchanged, so the plugin stays 0.3.0 and GPU Photo still accepts a
renderer 0.3.0 (`MIN_RENDERER` “0.3.0”); a client that does not know the two fields ignores them
(`RendererMessages.java:34`). The CLI's `render --measure` (tools only) writes `measure.npz`; it is not part of the
protocol.

Phase 2 Plan 4 (lamps that glow, white walls in bounced light) changed no message either, only the version (renderer
**0.5.0**) and what the renderer draws and measures: a lamp that is on glows for the camera, its light into the room as
before (`docs/scene-contract.md` §8), and by day the white point also counts the sky's bounced light (§13). The client's
messages, the schema and `done` are unchanged, so the plugin stays 0.3.0 and `MIN_RENDERER` stays “0.3.0”. The CLI's
`render --no-glow` (tools only, this run only) draws the lamps as renderer 0.4.0 did, the baseline of the lamp checks; the
protocol cannot ask for it.

Phase 2 Plan 6 (lamps that read as lit, the sky by the sun's elevation) changed no message either, only the version
(renderer **0.7.0**), what the renderer draws (a glowing lamp's glass is stop-glass and shows its plan, `docs/scene-contract.md`
§8; by day the sky's light follows the sun's elevation and fades through twilight, the windows' painted sky with it,
`docs/scene-contract.md` §7) and one additive, optional entry of `final.npz`: `sky_paint_factor` (this document's §7;
`docs/scene-contract.md` §13). Protocol v1 itself,
the client's messages, the schema and `done` are unchanged, so the plugin stays 0.3.0 and `MIN_RENDERER` stays “0.3.0”.

Phase 2 Plan 7 (the lenses, the sky behind glowing glass) changed no message and no field either, only the version
(renderer **0.8.0**), what the renderer draws (SH3D's Depth of field and Spherical lenses as LuxCore's own thin-lens
`perspective` and `environment` cameras, `docs/scene-contract.md` §6; the painted sky behind a lamp's glowing glass, §7 and
§8; a Spherical job's final image denoised with its edges wrapped, §13), the text of one note (the lens note below: Fisheye
only, without “(Phase 1)”), two more notes (`sky: the <lens> lens has no sky layers; ...` and `panorama edges not wrapped:
<reason>`, below) and one additive, optional entry of `final.npz`: `sky_glow` (this document's §7; `docs/scene-contract.md`
§13). The client's messages, the schema and `done` are unchanged. The plugin's side of the plan (0.4.0, `MIN_RENDERER`
“0.8.0”: an older renderer would draw Depth of field and Spherical as the Default lens while the dialog no longer says so)
is recorded with the plugin.

Phase 3 Plan 3 (crash, VRAM and large homes; renderer **0.13.0**, design
`docs/superpowers/specs/2026-12-23-phase3-plan3-crash-vram-design.md` §5.4 to §5.7) adds, still protocol v1 and additive
(a client that does not know them ignores them): a GPU job is checked against the GPU's memory before it loads, and one
that cannot fit ends with the error code `too-large` and its figures (§4) before any status, while one that fits only with
smaller textures has them halved in the renderer's own copy (§7) and says so in `done.texturesReduced` (§3.4); the kept
scene is reused only for an equal texture plan (§7.1); the first status carries `stopWithin_s` (§3.2); two statuses,
`stopping` (a stop has halted the session; the stopped images follow) and `finishing` (the job reached its halt; a stop
from then on changes nothing), with previews made off the render loop, so that their tone and PNG write never keep a
stop waiting (§3.2, §3.3, §6); an `out-of-memory` error says whose memory ran
out, `memory` (§3.5, §4); and two test switches (§9).

References in brackets (R5, R7, R13, R15, R16b, R17, R18, R19, R-T7d) are rulings made while building the
renderer; R5, R7, R16b, R17, R19 and R-T7d (Plan 3, Task 7) are in `docs/decisions.md`, the others are explained
where they appear. TH-02, TH-04 and TH-05 are thresholds from `config/thresholds.json`: `hello` within 5 s, a
preview at least every 1 s, a stop honoured within 2 s.

## 1. Transport

- The client starts the renderer without arguments: `%LOCALAPPDATA%\Sunroom\renderer\sunroom-render.cmd`
  (it runs `python.exe -X utf8 -m sunroom_render`) or, in WSL, `python -m sunroom_render`. With arguments the
  same program is a command-line renderer (`render JSON ...`), not this protocol.
- `python -m sunroom_render prewarm` (renderer 0.14.0), one of those commands and not a protocol message, fills
  LuxCore's GPU kernel cache (§9); the install runs it. Its stdout is one JSON object per line: `{"type": "prewarm",
  "phase": "checking"}`; when the kernels are not cached, or the driver record is missing or names another driver
  (renderer 0.15.0, §3.2), `{"type": "prewarm", "phase": "compiling"}`, then perhaps the
  same with `step` and `count` (integers, `step` from 1; LuxCore filling the path tracer alone reports none); last
  `{"type": "prewarmed", "gpu": true, "cold": <it compiled>, "seconds", "device", "luxcore", "kernelCache": <folder>,
  "forced": <renderer 0.15.0: the fill ran for a stale driver record with the kernels cached>}` (`forced`, like `cold`,
  appears only when `gpu` is true), or without a CUDA GPU `{"type": "prewarmed", "gpu": false, "notes": [...]}`; exit code 0. A failure, the kernels still
  not cached after the fill included, ends with `{"type": "error", "code": "prewarm-failed", "message"}`; exit code 1.
  A driver too old for the kernels (renderer 0.15.0) ends it instead with `{"type": "error", "code": "driver-too-old",
  "message", "driver"}` (§4), exit code 1.
- One JSON object per line, UTF-8, terminated by `\n` (never `\r\n`). Every message has a string `type`.
- The renderer's output is pure ASCII: `json.dumps` escapes non-ASCII characters as `\uXXXX`, so a path such
  as `jöb Ω 1` arrives escaped and decodes to the same string.
- stdout carries only protocol lines. LuxCore's log goes to `renderer.log` in the job folder; native code that
  prints (OIDN's banner) is pointed at stderr (file descriptor 1 is redirected to stderr at start-up).
- stdin is decoded as UTF-8 with `errors="replace"`. Unknown fields in a message are ignored. A blank line is
  not skipped: it is an unparseable line and gets `error bad-message`.
- Lines written before `hello` has been read are queued by the pipe and handled after `hello`.
- One job at a time. The job in flight is the one the client last sent `render` for, so no message about it carries
  a job id. Only `tone` and `toned` name a job folder, because a re-tone can be for any finished job (§5.4).

## 2. Conversation

```
renderer -> hello
client   -> render
renderer -> status loading or reusing, [status preparing-gpu], status rendering, frame (at least every TH-04), ...,
            status finishing, done
client   -> stop            (any time while a job runs: it ends with done, stopped true; while rendering, the renderer
                             sends status stopping, then done; once finishing is out, the stop changes nothing)
client   -> tone            (any time; the running job's folder: no answer, its next frames carry the exposure;
                             any other folder: renderer -> toned)
client   -> bye             (or closes stdin: stops a running job, its done goes out, the renderer exits 0)
```

- A `toned` can come between a running job's `frame`s, or after its `done`: it answers a `tone` for another folder,
  not the job. It is never the last message of a job and does not end one.

- `done` or `error` (other than `busy` and `bad-message`) is always the last message of a job; nothing follows
  it for that job. A `render` sent as soon as `done` is received is never `busy`.
- A job that fails ends with `error` instead of `done`. The process stays up and idle; the next `render` works.
- The first `status` of a job, `loading` or `reusing`, comes after the renderer has read the package and
  fingerprinted its scene (§7.1), so it says which of the two the job does. A job that is stopped or fails before
  that point (a package that cannot be read or fingerprinted, `no-device`, a `stop` right after `render` or while the
  package is read) sends no `status`: its `done` or `error` is its first message. A job that fails later (building the
  scene, rendering) has had its `status` first.

## 3. Messages, renderer to client

Types: JSON string, integer, number (float), boolean, array, object. "or null" means the field is always
present and may be `null`.

### 3.1 `hello`

Sent once, first, after start-up (LuxCore and CUDA are probed before it; warm, 0.78 to 0.83 s on the Windows
PC, limit TH-02 5 s).

| Field | Type | Meaning |
| --- | --- | --- |
| `type` | string | `"hello"` |
| `protocol` | integer | `1` |
| `renderer` | string | renderer version, `"0.15.1"` (`render-core/pyproject.toml`; 0.15.1, P3-6, adds the licence and notices to the zips and changes no code and nothing of the protocol); what each earlier version changed is in CLAUDE.md's “Install renderer on Windows” row and `docs/decisions.md` |
| `luxcore` | string | `pyluxcore` version, `"2.10.1"` |
| `devices` | array | the CUDA GPUs, one entry per GPU (empty without a CUDA GPU) |
| `optix` | boolean | LuxCore opened the first CUDA GPU with OptiX available (true on Windows, false in WSL) |
| `notes` | array of strings | why renders will use the CPU, or that the OptiX check failed with an error; empty when all is well (an OptiX that is simply not available gives `optix` false and no note) |

`devices[]`:

| Field | Type | Meaning |
| --- | --- | --- |
| `name` | string | GPU name, e.g. `"NVIDIA GeForce RTX 3070 Ti"` |
| `type` | string | always `"CUDA_GPU"` (OpenCL duplicates of the same GPU and OpenCL CPUs are not listed) |
| `vramMB` | integer | the device's total memory in MiB as LuxCore reports it (8191 on the 8 GB card) |
| `driver` | string or null | NVIDIA driver version from `nvidia-smi`; null when `nvidia-smi` cannot be run |

```json
{"type": "hello", "protocol": 1, "renderer": "0.15.1", "luxcore": "2.10.1", "devices": [{"name": "NVIDIA GeForce RTX 3070 Ti", "type": "CUDA_GPU", "vramMB": 8191, "driver": "621.01"}], "optix": false, "notes": []}
```

A start-up failure (LuxCore or the configuration cannot load) sends `error` with code `internal` instead of
`hello`, then the process exits with code 1.

### 3.2 `status`

| Field | Type | Meaning |
| --- | --- | --- |
| `type` | string | `"status"` |
| `phase` | string | `"loading"`, `"reusing"`, `"preparing-gpu"`, `"rendering"`, `"stopping"` or `"finishing"` (the last two since Phase 3 Plan 3) |
| `elapsed_s` | number | seconds since the job started (the package was already read), 3 decimals |
| `stopWithin_s` | number | only on the job's first status, `loading` or `reusing` (Phase 3 Plan 3): the renderer's estimate, in seconds (3 decimals), of the longest stretch a `stop` sent now may have to wait for before rendering starts (parsing the package, LuxCore's `Parse`, which reads the textures in one step, the sky view, a warm `Start()`; §6). It is `vram_check.stop_within_s`: `client.startStopBase_s` + `client.startStopPerMB_s` × the package's MiB (its JSON and `.glb` on disk) + `client.startStopPerMP_s` × the image's megapixels + `client.startStopPerTextureGB_s` × the GiB of textures the job parses (each texture as the job's texture plan writes it, so smaller for a GPU job whose textures are halved, whole for a CPU job, plus the sky picture). No margin: the client multiplies it by `client.slowPcMargin` for its deadline (`config/tunables.json`). Absent on every later status |

- `loading`: the package has been read and its scene is not the one the renderer kept, so the scene is being built
  (textures, meshes, materials, lights). Sent before the build starts.
- `reusing`: the package has been read and its scene is the one the renderer kept from an earlier job (§7.1): nothing
  is built, the job's own camera was applied to it, and the job goes on to render. Sent instead of `loading`.
- A GPU job is checked against the GPU's memory before its first status (§4, `too-large`): a job refused there sends no
  status at all.
- `preparing-gpu`: sent only on a GPU job whose kernels are not cached (LuxCore's `HasCachedKernels()` is
  false; `Start()` then compiles for about 2 minutes, R16b) or, since renderer 0.15.0, whose driver record is stale
  (BL-234): LuxCore's cache outlives a driver update and NVIDIA's caches do not. The record is `driver.json`
  (`{"driver": "<version>"}`) in the folder `SUNROOM_KERNEL_CACHE` names, else `<Sunroom>/cache/`. It is stale when it
  is missing, unreadable or names another driver than `hello`'s (a GPU whose driver is unknown is never compared). A
  GPU job writes it once it has its first sample; `prewarm` writes it after a fill that ran. Show
  "Preparing GPU... m:ss" (AC-04-3).
- `rendering`: samples are being taken. On a warm GPU job and on CPU jobs it follows `Start()`; after
  `preparing-gpu` it comes with the first finished pass, just before the first `frame`.
- `stopping` (Phase 3 Plan 3, AC-07-1): sent once, when a stop ends rendering. The session has halted (`Stop()`); the
  job then copies the film's outputs and saves `final.exr`, closes the session, which gives the GPU's memory back, and
  writes `final.npz` and `final.png` from the copy (not denoised, §6), and ends `done` with `stopped` true. No `frame`
  follows it. It comes after `rendering`, or after `preparing-gpu` when the stop came once the kernels were compiled but
  before the first pass finished (the session had started). It is meant to come within TH-05 of the `stop` (the bar,
  AC-07-1): the render loop sees a stop within 0.1 s, or once the LuxCore call it is in returns (pyluxcore holds the GIL
  through it, so the renderer cannot even read the `stop` meanwhile; now and then it is taken only after the next call,
  §6): a film output read when it is copying a preview's outputs (0.30 to 0.36 s at 24.9 MP, 0.6 s at most at 33.9 MP,
  the PREVIEW pipeline) or a poll of the session's samples (`UpdateStats`: 0.59 to 0.72 s at 27 to 34 MP, D4; 0.77 to
  1.09 s at 23.5 to 24.9 MP, ruling R38); while the preview worker makes a preview the loop makes no LuxCore call (R38).
  It then halts the session at once, keeping the samples of its last poll (since the P3-3 final review, 24 Dec 2026,
  ruling R34: it no longer polls again first), `Stop()` taking 0.8 to 0.93 s at 12.6 MP and 1.28 to 1.44 s at 20.7 to
  33.9 MP in the spike (D3, D4), and 1.50 to 1.68 s at 23.5 MP and 1.62 to 1.95 s at 24.9 MP in R38's runs, on the
  Windows PC (`docs/phase3-log.md`, D3, D4 and “After ruling R38's fix”). So at the largest sizes the check allows a stop
  that lands in such a call takes longer than TH-05 (2.2 to 2.9 s at 23.5 to 24.9 MP, §9; since Suhayb's reading of
  25 Dec 2026 TH-05 is the bar up to 4096 x 3072 only, and above it the bar is that the stop is never killed and comes
  within the halt deadline), and one that comes while the worker makes a preview meets it with `Stop()` alone
  (1.62 to 1.75 s). The client therefore kills the renderer not at TH-05 but at its halt deadline, which grows with the
  image (§6, “The client's deadlines”). What follows `stopping` grows with the image (the client's deadline: `client.finishBase_s` +
  `client.finishPerMP_s` × megapixels, times its margin).
- `finishing` (Phase 3 Plan 3, BL-028): sent once, when rendering reached its halt on its own (the sample halt or the time
  halt), after the job's last `frame` and before denoising and the final writes; then `done` with `stopped` false. A
  `stop` that comes after it, or crosses it on the pipe, changes nothing: no `stopping`, and the job ends `done`, not
  stopped, with its denoised image. The writes after it run on the CPU and grow with the image (28.6 s at 4096 × 3072 on
  the Windows PC, D4), so a client must not kill a job for its time here.
- A job stopped before it starts rendering sends only `loading` or `reusing` (and perhaps `preparing-gpu`), never
  `rendering`, `stopping` or `finishing`; if it was stopped before the first of them, it sends no `status` (§2).

### 3.3 `frame`

A preview image is ready. Sent at least every TH-04 once the first sample exists, and not before.

| Field | Type | Meaning |
| --- | --- | --- |
| `type` | string | `"frame"` |
| `image` | string | absolute path of `preview.png` in the job folder: the same file for every frame |
| `seq` | integer | 1, 2, 3, ... per job |
| `samples` | integer | samples per pixel so far (at least 1); may exceed `target`, LuxCore works in batches |
| `target` | integer | the sample halt of the job (the JSON's `haltSamples`, or the preset's; times `render.nightSampleFactor` when the package's sun is off, contract §13); **0 when there is no sample halt** |
| `progress` | integer | 0 to 100: percent of the way to the halt that comes first (samples or time; time counted as the time halt counts it, from the end of kernel preparation, §5.1); 0 if neither can be computed |
| `elapsed_s` | number | seconds since the job started |
| `exposure_EV` | number | the exposure this preview was toned with (renderer 0.2.0): the package's `imagePipeline.exposure_EV`, or the value of the last `tone` for this job's folder (§5.4) that came before the preview was toned |

```json
{"type": "frame", "image": "C:\\jobs\\a\\preview.png", "seq": 3, "samples": 24, "target": 64, "progress": 37, "elapsed_s": 4.512, "exposure_EV": 0.667}
```

The preview is the film's linear image toned by the renderer exactly as `final.png` is (`docs/scene-contract.md`
§13), so the previews and the final image look the same; with denoising on, only the final image is denoised. The
toning runs on the CPU for every preview (at 1024 x 768 about a tenth of a second in WSL, plus the PNG write; at
4096 x 3072 about 11 s on the Windows PC, `docs/phase3-log.md` D4, so the frames then come as fast as they are made,
not every TH-04).

Since Phase 3 Plan 3 a preview is made off the render loop (ruling R10): the loop copies the film outputs the preview
reads, then a preview worker tones it and writes it, one preview at a time, while the loop goes on polling for the halt
and for `stop`. The copy is let go as soon as the preview's layers are read from it, before the meter, the tone and the
PNG (at 33.9 MP a copy with every layer is about 4.9 GB). A preview still being made when a `stop` comes, or when
rendering ends, is abandoned: it sends no `frame` and `preview.png` keeps the last complete preview. No `frame` comes
after `stopping` or `finishing`; at a halt, the preview being made is finished first, so its `frame` comes before
`finishing`, and no new preview is started once a `frame` has gone out, so `finishing` follows the halt at once (a job
that has sent no `frame` yet makes one first). A preview the computer has no memory for (a `MemoryError` in the copy or
on the worker) is dropped, not the job: no `frame` for it, a line in `renderer.log` (`preview dropped: …`; when more
are dropped, their count when the job ends), and the next preview is tried TH-04 later.

`preview.png` is written to a temporary file and moved over the old one, so a reader never sees half an image.
On Windows the move fails while another program holds `preview.png` open; that frame is then skipped (nothing is
announced), so open it only to read it, and close it at once.

### 3.4 `done`

The job ended with images on disk: it ran to a halt, or it was stopped (`stopped` true).

| Field | Type | Meaning |
| --- | --- | --- |
| `type` | string | `"done"` |
| `images` | object | `{"png": <absolute path of final.png>, "exr": <absolute path of final.exr>}` |
| `stopped` | boolean | true when `stop`, `bye` or end of input ended it (see §6) |
| `device` | string | `"gpu"` or `"cpu"`: the device actually used (`auto` may fall back, with a note) |
| `deviceName` | string | the GPU's name, or the CPU's model name |
| `samples` | integer | samples per pixel taken; 0 when stopped before rendering |
| `times` | object | see below |
| `vramPeakMB` | integer or null | peak VRAM in use on the whole GPU during a GPU job (MiB); null for CPU jobs, for a GPU job stopped before its LuxCore session was created, and when `nvidia-smi` cannot answer (no reading of the job answered before `done`: §6) |
| `notes` | array of strings | anything the user should know; free text, may be empty |
| `sceneReused` | boolean | true when the job took the scene the renderer kept from an earlier job instead of building one (its first `status` was `reusing`, §7.1), a job stopped right then included; false when it built the scene, and for a job that ended before it had a fingerprint |
| `exposure` | object | how `final.png` was toned (renderer 0.2.0); see below |
| `texturesReduced` | object or null | the textures the renderer halved in its own copy so that the GPU job fits (Phase 3 Plan 3; §7, `docs/scene-contract.md` §1); null when nothing was shrunk: every CPU job, a GPU job whose textures fit whole (the usual case), and a job stopped before its scene was built or reused. See below |

`texturesReduced` (the job's texture plan, `vram_check.TexturePlan.reduced`; the plan halves the texture that takes the
most GPU memory, ties by index, again and again until the job fits, never below `memory.textureFloorPx` (512 px) on the
longer side, and never the sky picture):

| Field | Type | Meaning |
| --- | --- | --- |
| `count` | integer | how many textures were halved (once or more) |
| `of` | integer | how many textures the package has (those a material's base colour names, each once) |
| `largestFrom` | integer | the longer side, in pixels, of the halved texture that was largest before |
| `largestTo` | integer | that texture's longer side after halving |
| `savedMB` | integer | the GPU memory the halving saved, MiB, rounded |

`exposure`:

| Field | Type | Meaning |
| --- | --- | --- |
| `tonemap` | string | the package's `imagePipeline.tonemap`: `"auto"`, `"filmic"` or `"linear"` (`docs/scene-contract.md` §13) |
| `auto_EV` | number | the automatic exposure `final.png` got, in EV (log2 of the scale); `0.0` unless `tonemap` is `auto` |
| `exposure_EV` | number | the exposure `final.png` was toned with: the package's `imagePipeline.exposure_EV`, or the last `tone` for the job's folder (§5.4) that came before `final.png` was toned. A `tone` that came later is not in `final.png`: when this differs from the brightness the client wants, it sends `tone` again, which re-tones the finished job |
| `whitePoint` | array or null | the white point W the image was balanced from (renderer 0.4.0): the colour of the light the scene's sources send straight to the visible surfaces (since renderer 0.5.0, by day, also the sky's bounced light on near-neutral surfaces, moving W only toward a higher colour temperature and at most Δuv 0.010 from the direct light's: `docs/scene-contract.md` §13), linear Rec. 709, luminance 1, unadapted, `[r, g, b]`; null when nothing in view could be measured, for another `tonemap` than `auto`, or for a job stopped before it rendered. The adaptation itself is partial (`tone.whiteBalanceDegree`, `docs/scene-contract.md` §13) |
| `meter` | string | the exposure meter of the automatic exposure (renderer 0.4.0): `"incident"`, the light falling on the surfaces (grey-card units), or `"reflected"`, the log-average of what the surfaces send back (nothing could be metered, another `tonemap`, a stopped job) |

`final.png` is `final.npz` toned with `exposure_EV` (§7), byte for byte, so a `tone` with the same value gives the
same image.

`times` (seconds, 3 decimals):

| Field | Type | Meaning |
| --- | --- | --- |
| `load_s` | number | from the start of the job until the scene was ready: reading the package and fingerprinting its scene, and then, when the scene is not reused, building it (small when it is reused: only the camera is applied) |
| `start_s` | number | seconds spent inside `RenderSession.Start()`, a cold kernel compile included (§6); 0.0 when the session was not started |
| `firstSample_s` | number or null | from `Start()` to the first finished pass; **null when no sample was taken** (R18) |
| `render_s` | number | from `Start()` to the end of rendering, a cold kernel compile included (§6); 0.0 when none. `render_s - start_s` is the rendering without the start, comparable between a cold and a warm run |
| `denoise_s` | number | time spent writing the final images, including OIDN (one run; a Spherical job's wrapped denoise is a second one, about 0.8 s at 1024 × 512 on the GPU) and toning `final.png`; 0.0 when OIDN did not run |

Notes the renderer writes today (the client displays them and must not parse them): `no CUDA GPU found:
rendered on the CPU` (`auto` without a CUDA GPU), `stopped: not denoised` (R17), `the scene has no light
source: the image is black` (a night scene with no lights: a black image and `done`, not an error), `panorama edges
not wrapped: <reason>` (a Spherical render whose wrapped denoise failed keeps LuxCore's own denoised image and ends `done`),
`sky: the <lens> lens has no sky layers; the windows show the rendered sky` (a day job with a sky picture whose lens the
sky code cannot map: no sky layers, the windows as LuxCore renders them; no lens is unmapped today, the note is for the next
one), and the scene loader's notes (`texture 3 unreadable`: a broken texture is replaced by the base colour; `sky texture
unreadable: ...`: the physical sky is rendered instead by day; until Phase 2 Plan 2 every sky texture had a note, `sky
texture is not supported in Phase 1`). One more says what the package asks and Phase 1 does not do; it appears at most
once per job, and not for a package that asks for nothing of it:

- `fisheye lens rendered as pinhole` (`camera.lens` `fisheye`, renderer 0.8.0): the Fisheye is not drawn, the image is the
  Default lens's at the square size (TH-25). No note for `pinhole`, `normal` (SH3D's Depth of field: a thin lens since
  0.8.0) or `spherical` (a 360° panorama since 0.8.0). Until 0.8.0 the note read `<lens> lens rendered as pinhole (Phase 1)`
  for `normal`, `fisheye` and `spherical` alike, as every lens but the Default was drawn as one.

(Until Phase 2 Plan 2 a second one read `mesh and area lights are not rendered in Phase 1`, then `area lights are not
rendered in Phase 1`; mesh lights and ceiling lights are rendered now.)

The scene loader's notes include `mesh light <objectId> has no geometry`, one for each `lights.mesh` entry whose glTF
node and material no drawn primitive of any area carries: the entry lights nothing; `ceiling light <roomId> has no
area`, for a `lights.area` entry whose polygon encloses none: it lights nothing; `ceiling light <roomId> is
two-sided: rendered one-sided`, for an entry with `oneSided` false (LuxCore emits from the front face only); and
`ceiling light <roomId> is visible to the camera: rendered invisible`, for a `lights.ceiling` sphere with
`visibleToCamera` true and a colour that is not black (the exporter writes false: SunFlow's sphere has no body, so the
renderer never draws one; `docs/scene-contract.md` §8).

(Renderer 0.1.0 also noted `image pipeline settings are not applied in Phase 1`; since 0.2.0 the package's
`imagePipeline` is applied.)

```json
{"type": "done", "images": {"png": "C:\\jobs\\a\\final.png", "exr": "C:\\jobs\\a\\final.exr"}, "stopped": false, "device": "gpu", "deviceName": "NVIDIA GeForce RTX 3070 Ti", "samples": 160, "times": {"load_s": 0.014, "start_s": 0.203, "firstSample_s": 0.268, "render_s": 0.514, "denoise_s": 0.061}, "vramPeakMB": 2957, "notes": [], "sceneReused": true, "exposure": {"tonemap": "auto", "auto_EV": -10.439, "exposure_EV": 0.667, "whitePoint": [1.255, 0.957, 0.670], "meter": "incident"}, "texturesReduced": null}
```

### 3.5 `error`

| Field | Type | Meaning |
| --- | --- | --- |
| `type` | string | `"error"` |
| `code` | string | one of the codes in §4 |
| `message` | string | English text for a log or a dialog; free text, not for parsing |

`too-large` (Phase 3 Plan 3) has more fields, always present; the client builds its own sentence from them:

| Field | Type | Meaning |
| --- | --- | --- |
| `needMB` | integer | the GPU memory the job needs, MiB, rounded down: the memory model's prediction (`config/tunables.json` `memory`, with every texture at its floor) plus the reserve |
| `freeMB` | integer | the GPU memory free now, MiB, rounded down: `nvidia-smi`'s `memory.free` (which leaves out the driver's reserved memory) rounded down to `memory.freeRoundMB`; without `nvidia-smi`, the GPU's total (`hello.devices[0].vramMB`) less `memory.assumedInUseMB`, rounded the same way |
| `othersMB` | integer | the GPU memory other programs use, MiB, rounded down: `nvidia-smi`'s `memory.used` less the renderer's own share between jobs (measured at start-up), or `memory.assumedInUseMB` without `nvidia-smi` |
| `fits` | object or null | `{"width", "height"}`: the largest image of the job's proportions that would fit now, with every texture at its floor (its width a multiple of 8, of 1 below 64 pixels); null when none would |
| `part` | string | `"image"` when a smaller image would fit (`fits` is not null), `"home"` when none would |

The test fixture room at 8192 × 6144 on the 8 GB card (8191 MiB), with `nvidia-smi` reading 1210 MiB in use and 6806
MiB free:

```json
{"type": "error", "code": "too-large", "message": "the job needs 8300 MB of GPU memory and 6656 MB is free (1210 MB in use by other programs): 7120 x 5340 would fit", "needMB": 8300, "freeMB": 6656, "othersMB": 1210, "fits": {"width": 7120, "height": 5340}, "part": "image"}
```

`out-of-memory` (Phase 3 Plan 3, BL-051) has one more field, always present:

| Field | Type | Meaning |
| --- | --- | --- |
| `memory` | string | whose memory ran out: `"gpu"` or `"host"` (the computer's); the client builds its sentence from it (§4) |

```json
{"type": "error", "code": "out-of-memory", "message": "MemoryError: ", "memory": "host"}
```

**Errors carry no job id.** Whether an `error` ends the job in flight depends on its code (§4).

### 3.6 `toned`

The answer to a `tone` for a folder that is not the running job's (§5.4), renderer 0.2.0. Every well-formed `tone`
for such a folder gets exactly one `toned`, never an `error`; it can come between the running job's frames and does
not end that job.

| Field | Type | Meaning |
| --- | --- | --- |
| `type` | string | `"toned"` |
| `job` | string | the request's `job`, exactly as sent: the client matches a `toned` to its request by it |
| `image` | string or null | absolute path of the job's `final.png`, now toned with `exposure_EV`; null when it could not be: the folder is gone (pruned, deleted), it holds no readable `final.npz`, or another program holds `final.png` open (Windows refuses the replace; the old image stays) |
| `exposure_EV` | number | the exposure asked for |
| `message` | string or null | null with an image; else one line of English saying why (it names the folder or the file), for a log or a dialog, not for parsing |

```json
{"type": "toned", "job": "C:\\jobs\\a", "image": "C:\\jobs\\a\\final.png", "exposure_EV": 0.667, "message": null}
```

The re-tone reads `final.npz` and writes `final.png` like a job does (temporary file, then one move). It runs on the
renderer's re-tone worker, one thread that takes the re-tones one at a time in the order the `tone`s came (a Phase 2
Plan 2 choice, `docs/decisions.md`, 20 Nov 2026), so the renderer keeps reading messages meanwhile: a `stop` is never
held behind a re-tone, however large the image. At 1024 x 768 a re-tone takes well under TH-35 (`checks.retoneMax_s`
in `config/tunables.json`, 2 s; about 0.75 s in all measured in WSL under load: about 0.1 s of toning, the rest mostly
the PNG write); 4096 x 3072 toning alone takes about 0.7 s. The `toned` goes out when the re-tone is done, through the
same stdout lock as every other message, so it may come after messages the renderer sent meanwhile (a running job's
`frame`s or `done`).

## 4. Error codes

| Code | When | Ends the job in flight? |
| --- | --- | --- |
| `out-of-memory` | the GPU's or the host's memory ran out, told apart in `memory` (§3.5). `"host"`: a `MemoryError`, an `OSError` with `ENOMEM`, or a message holding `std::bad_alloc` or `OPTIX_ERROR_HOST_OUT_OF_MEMORY`. `"gpu"`: a message holding `CUDA_ERROR_OUT_OF_MEMORY`, `CL_MEM_OBJECT_ALLOCATION_FAILURE` or `CL_OUT_OF_RESOURCES`. A message is an exception's or a LuxCore log line's while rendering (render threads only log). The words "out of memory" alone say nothing: a file path can hold them. Also during scene building and while the package is read and fingerprinted. A preview the host has no memory for is dropped, not the job (§3.3) | Yes. The job's LuxCore objects are released; the process stays up |
| `driver-too-old` | renderer 0.15.0 (BL-232): the NVIDIA driver is too old for the kernels: a GPU job's start, or `prewarm`, fails with an exception whose text holds `CUDA_ERROR_UNSUPPORTED_PTX_VERSION` or `OPTIX_ERROR_UNSUPPORTED_ABI_VERSION`. Carries `message` and `driver` (string, the driver `hello` reported, or null). It names no oldest driver: a wrong floor in the client is why this error exists | Yes (the job ends); `prewarm` exits 1 |
| `no-device` | the effective device is `gpu` and there is no CUDA GPU | Yes (the job ends here, before any rendering) |
| `too-large` | Phase 3 Plan 3: a GPU job cannot fit in the GPU memory free now, even with every texture halved down to its floor (design §5.4). Checked after the package is read and fingerprinted and before any status, so no status is sent, nothing is built and the kept scene (§7.1) stays as it was; `renderer.log` has the check's figures. Its fields: §3.5. A CPU job is never checked, so never refused; `SUNROOM_TEST_NO_VRAM_CHECK` turns the check off (§9) | Yes (the job ends before anything is loaded; the process stays) |
| `bad-scene` | the package cannot be used: the JSON is missing, unreadable or breaks the schema; the `.glb` is missing, does not match the JSON's sha256 or cannot be read (its arrays disagree included: a NORMAL or TEXCOORD_0 count other than POSITION's, an index past the last vertex); LuxCore or the scene builder rejects the scene, or the camera applied to a kept scene (an `OSError` while building it is not this: see `internal`) | Yes |
| `busy` | a `render` arrived while a job is running | **No.** The running job continues; the new `render` is dropped |
| `bad-message` | a line the renderer cannot act on (R7, extra to §6.3): not JSON, not a JSON object, no string `type`, an unknown `type` (`hello` included, and `tone` for a renderer older than 0.2.0), or a `render` or `tone` with a missing or invalid field (§5) | **No.** Nothing starts, a running job continues, the loop goes on |
| `internal` | any other failure: a bug, an unexpected exception, a locked `final.png`; a disk error while the scene is built (an `OSError` that is not out of memory: disk full, a file locked by antivirus, a `lux/` folder that cannot be written); a job's result that cannot be written as JSON, which is replaced by this error so that the job still ends with a message; also a start-up failure | Yes. At start-up it comes instead of `hello`, and the process then exits with code 1 |

Because `busy` and `bad-message` leave a running job alone and `error`s have no job id, the client's rule is:
a job is over when it receives `done`, or an `error` whose code is not `busy` or `bad-message`.

## 5. Messages, client to renderer

### 5.1 `render`

Starts a job. Answered by `status`, `frame`..., then `done` or `error`.

| Field | Type | Required | Meaning |
| --- | --- | --- | --- |
| `type` | string | yes | `"render"` |
| `job` | string | yes | the job folder: an **absolute** path (on Windows a drive or UNC path), non-empty. Every output goes here |
| `scene` | string | yes | the package's JSON file name (`*.sh3d_render.json`): a **bare file name** inside `job`, non-empty |
| `device` | string | no | `"auto"`, `"gpu"` or `"cpu"`; overrides `quality.device` of the JSON only when present (R19) |
| `preset` | string | no | `"draft"`, `"standard"` or `"high"` (the keys of `config/tunables.json`, `custom` is not accepted); replaces the JSON's `haltSamples`, `haltTime_s` and `maxPathDepth` |
| `denoise` | boolean | no | a JSON `true` or `false` (`1` and `"yes"` are rejected); overrides `quality.denoise` of the JSON only when present (R19) |

- The renderer opens `job` + `scene`. `job` must be absolute: the renderer opens nothing relative to its working
  directory, which is wherever the client started it (R13; the rule dates from the time LuxCore read the meshes from
  files and the renderer switched its working directory while it did, which a relative path would not survive. The
  meshes now go to LuxCore in memory and nothing is switched, but the rule stays). A relative `job` gets
  `bad-message`. `scene` is not checked: a name with folders or an absolute path would put the outputs next to that
  file instead of in `job`, so send a bare name.
- `device`, `preset` and `denoise` set to `null` count as absent.
- Halts: the only way to choose them in the message is `preset`. Without it they come from the JSON's
  `quality` block (`haltSamples`, `haltTime_s`, `maxPathDepth`; at least one halt is required by the schema).
  Rendering stops at whichever halt comes first. A custom halt goes in the JSON.
- **The time halt counts rendering time after kernel preparation (R-T7d).** The renderer measures `haltTime_s`
  itself, from the moment LuxCore's `RenderSession.Start()` returns, and checks it every 0.1 s, as it checks
  `stop`; LuxCore is not given a time halt (`batch.halttime`), because LuxCore's counts from the start of
  `Start()`, where a cold GPU compiles its kernels for about 2 minutes (§6). The sample halt (`haltSamples`) is
  LuxCore's own (`batch.haltspp`). A job that reaches either halt ends like any halted job: `done` with `stopped`
  false, denoised when denoising is on.
- Device: `auto` uses the first CUDA GPU and falls back to the CPU with a note; `gpu` without a CUDA GPU is
  `no-device`; `cpu` never touches the GPU.
- Defaults (R19): without `device` and `denoise`, the package JSON's `quality.device` and `quality.denoise`
  apply. The message overrides them only when it carries the field.

### 5.2 `stop`

`{"type": "stop"}`. Ends the running job with `done` (`stopped` true), within TH-05 (§6). With no job
running it is ignored and nothing is sent back.

### 5.3 `bye`

`{"type": "bye"}`. Stops a running job, lets its `done` go out (and the `toned` of a re-tone in progress, waiting
for it at most TH-05, §5.4), then the renderer exits with code 0. Closing stdin (end of input) does the same.

### 5.4 `tone`

Sets the brightness of a job's image (renderer 0.2.0; AC-31-2). Answered by `toned` (§3.6), or by nothing for the
running job.

| Field | Type | Required | Meaning |
| --- | --- | --- | --- |
| `type` | string | yes | `"tone"` |
| `job` | string | yes | a job folder: an **absolute** path, non-empty, as for `render` (R13) |
| `exposure_EV` | number | yes | a JSON number from -20 to 20 (the schema's range for `imagePipeline.exposure_EV`); `true`, `"1"`, `null` and NaN are rejected. For tonemap `auto` it is the offset on the automatic exposure (0 = automatic), for `filmic` and `linear` the whole exposure (`docs/scene-contract.md` §13) |

```json
{"type": "tone", "job": "C:\\jobs\\a", "exposure_EV": 0.667}
```

- **The running job's folder** (the `job` of its `render`, compared as paths): the job's next previews and its
  `final.png` are toned with `exposure_EV`, and nothing is sent; the next `frame`s carry it (§3.3; a preview already
  being written keeps the old value). A `tone` that comes after the job has toned `final.png` (it is finishing) is
  not in it: `done.exposure.exposure_EV` says which value `final.png` has, and the client sends `tone` again once
  `done` is in, which re-tones the finished job.
- **Any other folder**: a re-tone. The renderer reads `<job>\final.npz`, tones it with `exposure_EV` and writes
  `<job>\final.png` over the old one, without rendering (no LuxCore, no GPU), and answers `toned`. It works for any
  finished job folder, from this renderer process or an earlier one; a job stopped before it rendered re-tones to
  black. With no job running, every `tone` is a re-tone.
- **Re-tones run on the re-tone worker** (§3.6), not on the thread that reads the messages: one at a time, in
  the order the `tone`s came, each answered by its own `toned` in that order. Two `tone`s for one folder sent back to
  back (a slider being dragged) therefore never write `final.png` at once, and the image ends as the last one asked
  for. Meanwhile every other message is read and acted on at once: a `stop` (or another `tone` for the running job)
  is never delayed by a re-tone, so TH-05 holds (AC-07-1). Should a re-tone fail in an unexpected way, its `toned`
  still comes, with `image` null and the error in `message`, and the next re-tone runs.
- On `bye` or the end of input, re-tones still waiting are dropped (they get no `toned`); the one in progress gets
  until TH-05 after the stop to finish and send its `toned`, then the renderer exits regardless, with exit code 0
  (§6). A re-tone cut off that way sends no `toned` and leaves the job's `final.png` as it was (at most a
  `final.png.tmp` beside it).
- A malformed `tone` (no `job`, a relative one, an `exposure_EV` that is missing, not a number or out of range) gets
  `error bad-message`, like a malformed `render`; nothing else is a reason for an `error`.
- The client must not hold `final.png` open while it waits (§7); it reads the new image when `toned` arrives.
- **A job from before 0.4.0 re-toned by a renderer 0.4.0 or later** has no white point and no incident reading in its `final.npz`: it is re-toned with PBR Neutral, `key` 0.18 and the reflected meter, **without white balance** (D = 0), so a stored `final.npz` of 0.2.0 or 0.3.0 changes look with the curve and the tone values (its exposure is the formula with the reflected L̄ and the installed values, not the brightness a new render of the home would get), and always re-tones to the same image. A job of 0.4.0 or later re-tones with its stored W at the installed `tone.whiteBalanceDegree`: a 0.4.0 job's W is the direct light's, a 0.5.0 job's has the sky's bounce in it by day, and neither is measured again.
- **A job from before 0.7.0 re-toned by a renderer 0.7.0 or later** has no `sky_paint_factor` in its `final.npz`: its painted
  sky is shown as the picture is, as it was (a day job of 0.7.0 or later records the factor, 1 above the horizon, and a re-tone
  dims the windows by it below, `docs/scene-contract.md` §7 and §13).
- **A job from before 0.8.0 re-toned by a renderer 0.8.0 or later** has no `sky_glow` in its `final.npz`: it is toned as it
  was, byte for byte (a job of 0.8.0 or later whose scene has glowing glass before a window by day records the glow, and a
  re-tone puts it back over the painted sky, `docs/scene-contract.md` §13).
- **An older job re-toned by a newer renderer** takes the newer renderer's tone values (`tone` of its
  `config/tunables.json`), not the ones it was rendered with: the automatic exposure of a renderer 0.2.0 job (Plan 2's
  key 0.105, adaptation 0.85, reference luminance 191.402) re-toned by 0.3.0 (0.1275, 0.82, 208.13 since the look fixes'
  fix wave) moves by 0.031 + 0.03 × log2(L̄) EV, L̄ being the image's log-average luminance: about +0.26 EV for a
  typical day home (L̄ about 200), +0.12 EV for `rent-A9` at night (8.5), −0.04 EV for `example7-night` (0.21). The
  layers it has are toned as the newer renderer tones them; a look-fixes job from before the fix wave (sky layers
  without `sky_transmission`, its `sky_mask` the glass's mark) keeps that mask as its coverage, as it was shown then.

## 6. Stop, bye and exit

- **Where a stop is seen.** `stop()` sets a flag that the job checks when the package has been read, when its scene
  has been fingerprinted and when it has been checked against the GPU's memory (before anything is built or dropped;
  the check's scan reads the `.glb`'s JSON and image headers and cannot be interrupted: a stop that comes during it
  is seen after it, unless the check refused the job, which then ends `too-large`), when the `.glb` has been parsed
  (`parse_package`), before each texture and each primitive while the scene is built, before LuxCore parses the scene,
  before the LuxCore session is created, before it is started, every 0.1 s while rendering, and between two film output
  reads while the render loop copies a preview's outputs (Phase 3 Plan 3: the preview's tone, layers, meter and PNG
  write run on a worker, which abandons the preview, §3.3; while the worker makes a preview the loop does not poll
  LuxCore, ruling R38, §9). A LuxCore call in progress (a poll, a film output read, `Start()`, `Stop()`) holds the stop
  until it returns: pyluxcore holds Python's GIL through a poll and a read (and most of `Start()`), so the renderer
  cannot even read the `stop` line meanwhile, and as Python hands the GIL between threads it can miss the gap before
  the next call too (one stop at 5760 x 4320 was taken only after the film read that followed the poll). A stop during loading therefore ends the job at the next of
  these checks with `done` (stopped); the partly built scene is dropped (§7.1). A stop while rendering sends `stopping`
  (§3.2) once the session has halted; a stop once `finishing` is out changes nothing.
- **Not interruptible**, so a stop that arrives during them is seen only when they return: reading and hashing the
  package and fingerprinting it (0.15 to 0.43 s on the golden homes on the Windows PC, the `load_s` of a reused
  scene); a GPU job's memory check, whose one `nvidia-smi` call (in use and free together) waits up to 10 s
  (`client.nvidiaSmiTimeout_s` of `config/tunables.json`, which the client adds to its start-stop deadline; until the
  P3-3 final review the code constant `devices._NVIDIA_SMI_TIMEOUT_S`) when `nvidia-smi` hangs, and whose scan reads
  the `.glb`'s JSON and image headers
  (the probe at start-up likewise asks `nvidia-smi` once more only when its first call answered, so a hung one costs
  `hello` one wait, not two); `parse_package`, which reads the `.glb`'s arrays (about 1 s for Alps Hotel's 170 MB
  package, 8,570 primitives: 1.0 to 1.1 s in the whole-branch review, 0.78 to 0.94 s after the fix wave, both in WSL;
  larger homes longer); LuxCore's own `Parse` of the scene (it reads the textures; not timed on its own: the whole
  first load, `times.load_s`, is 3.1 to 5.5 s on the four golden homes, 4.75 s for Alps Hotel, on the Windows PC in
  Phase 2 Plan 1, `docs/phase2-log.md`); creating the session; a warm `RenderSession.Start()` (`start_s` 0.64 to
  2.42 s on the golden homes, Alps Hotel 2.41 to 2.42 s); besides the cold kernel compile and denoising below. A stop
  that comes during LuxCore's `Parse` is seen once the scene is complete, and that scene is kept (§7.1). **On a large
  home a Stop in the first seconds of loading, or just as rendering starts, can therefore miss TH-05.** Since Phase 3
  Plan 3 the client waits for such a stop by the home's size and the renderer's own `stopWithin_s` (“The client's
  deadlines” below); one that misses that deadline too is killed ("The renderer did not stop in time…"), and a killed
  renderer takes its kept scene with it; the next render starts a new renderer and loads the home again.
- **Latency.** A stop while rendering ended with `done` in 0.30 to 0.47 s on the Windows PC (GPU, four runs;
  limit TH-05, 2 s), at 1024 × 768 before Phase 3 Plan 3. At large sizes the stopped write grows with the image (13.5 s
  from `Stop()` to `done` at 4096 × 3072 before Phase 3 Plan 3, D4), so since then the bar TH-05 is for `stopping`, which
  comes before the write (§3.2), and the client waits for `done` after it by the image's size. The client's kill is not
  the bar: it waits for `stopping` for its halt deadline, TH-05 or longer (below). A stop during loading
  (Example7, sent 200 ms after the first status) ended with `done` in 0.48 and 0.49 s (two runs, Phase 2 Plan 1), the
  renderer process staying. A stop before rendering starts gives `done` almost at once.
- **The client's deadlines (Phase 3 Plan 3, design §5.6).** After it sends `stop`, the client waits for `done` for a
  time set by the job's last `status`, and kills the renderer process when it has not come (`RendererClient`). The
  figures are `config/tunables.json`'s `client` block, fitted on the reference PC (P3-3 spike, D5) and multiplied by
  `client.slowPcMargin` (4) for slower PCs; a MB is a MiB, a megapixel (MP) 10^6 pixels, as the renderer counts them;
  the package is its JSON and `.glb` on disk, the image the size the package names (a Fisheye or Spherical lens's
  own shape):

  | Last status when `stop` is sent | The client waits for `done` | Then |
  | --- | --- | --- |
  | none | the start-stop deadline: margin × (`startStopBase_s` + `startStopPerMB_s` × package MiB + `startStopPerMP_s` × MP) + `nvidiaSmiTimeout_s` (a GPU job's memory check comes before the first status, §6 “Not interruptible”) | kill, `STOP_TIMEOUT`, “No done within … of stop” |
  | `loading`, `reusing` | margin × that status's `stopWithin_s` (§3.2; the start-stop deadline when it has none) | as above |
  | `preparing-gpu` | TH-05 (the compile cannot be interrupted) | as above |
  | `rendering` | the halt deadline: the later of TH-05 and margin × (`stopHaltBase_s` + `stopHaltPerMP_s` × MP), for the step in progress and `Stop()` (§3.2); TH-05 stays the bar `stopping` is held to | as above |
  | a `stopping` comes after the `stop` | from its arrival, the finish deadline: margin × (`finishBase_s` + `finishPerMP_s` × MP) | kill, `FINISH_TIMEOUT`, “No done within … of stopping” |
  | `finishing` | none: no `stop` is sent, and a deadline already running is dropped | the process watch (TH-06) only |

  A `loading` or `reusing` that comes after the `stop` (the two crossed on the pipe) moves the deadline to the later of
  the one running and its arrival + margin × `stopWithin_s`; a `preparing-gpu` or `rendering` that comes after it moves
  it likewise, to the later of the one running and its arrival + TH-05 or the halt deadline (since the P3-3 final
  review, ruling R34; before it they left the running deadline as it was); a phase the client does not know changes no
  deadline, and nothing changes once `finishing` came (a job that reached its
  halt is finished work: its denoise and writes run on the CPU, slower on a slower PC, and a kill would lose the image
  and the kept scene). A `stopWithin_s` that is not a positive number counts as absent. With the figures of 24 Dec
  2026, a stop before any status of a 10 MiB package at 1024 × 768 waits 17.1 s, of a 100 MiB one at 4096 × 3072
  35.9 s (each 10 s of it the `nvidia-smi` wait); with the halt fit of 25 Dec 2026 (ruling R44), the halt deadline is
  11.1 s at 1024 × 768 (11.2 s at 1 MP), 12.4 s at 4096 × 3072, 13.3 s at 5248 × 3936, 13.7 s at 5760 ×
  4320, 14.7 s at 6720 × 5040 and 15.3 s at 40 MP; the finish deadline is 4.3 s at 1024 × 768 and 55.1 s at 4096 ×
  3072. The halt fit (`stopHaltBase_s` 2.761, `stopHaltPerMP_s` 0.0267; R41's of 25 Dec were 2.053 and 0.0343, R34's of
  24 Dec 1.318 and 0.0304, and measured stops lay above both earlier lines) is `render-core/tools/vram_spike.py`'s (`vram_spike.py halt`), on the
  slowest step the render loop cannot leave plus the slowest `Stop()` at 12.6, 20.7, 27.1 and 33.9 MP (1.36 to 2.06 s)
  R38's whole stops, `stop` to `stopping`, at 23.5 and 24.9 MP (up to 2.444 and 2.906 s), and those of the re-runs of
  25 Dec at 12.6, 22.2 and 23.5 MP (up to 3.353 s at 22.2 MP), the base raised so no row lies above the line
  (`config/settings-ledger.json`, the `client` record): at 22.2 MP the kill is 4.0 times the slowest stop measured there. `bye` keeps
  TH-05 (“Cold first run” below).
- **A stopped render is not denoised (R17).** `final.exr` and `final.npz` are the raw film at the moment of the stop
  (not denoised), `final.png` is that film toned as the previews are (no OIDN), and `notes` contains `stopped: not
  denoised`. Since Phase 3 Plan 3 they are written in this order: the session is halted (`Stop()`), `stopping` goes out,
  the film's outputs are copied and `final.exr` saved, the session is closed, which gives the GPU's memory back (`Stop()`
  alone keeps about 285 MiB until the close, `docs/phase3-log.md` D3; with the copy first the memory was back 1.2 s after
  `Stop()` returned at 4096 × 3072), and only then are `final.npz` and `final.png` made from the copy, which is let go
  once its layers are read, before the meter and the tone. Before `done` the job waits for a preview worker still busy
  with an abandoned preview's step (§3.3: at most that one step, up to about 10 s at 20.7 MP, D4), even when closing the
  session fails, and an error that worker met once rendering had ended goes to `renderer.log`. The note is
  added to every stopped job, also when denoising was off anyway. OIDN is skipped because it would take a large part of
  the TH-05 budget at 1024 x 768: two runs took 2.0 to 2.1 s (`denoise_s`) on the Windows PC before Phase 2 Plan 2; a
  job now runs OIDN once (§7).
- **A job stopped before it rendered** (a `stop` or `bye` right after `render`, or during `loading` or
  `reusing`): `done` with `stopped` true, `samples` 0, `times.firstSample_s` null, `times.start_s` 0.0, black
  `final.png` (at the requested size) and black `final.exr`, both on disk. A scene it was building is dropped; a
  kept scene it was reusing stays (§7.1). A stop that came during LuxCore's `Parse` is seen only after it, when the
  scene is complete: that scene is kept (it is valid, and it saves the next render of the home its load).
- **The last VRAM reading (Phase 3 Plan 3, ruling R24).** A GPU job samples `nvidia-smi` on a thread of its own every
  0.5 s for `vramPeakMB`. When rendering ends it asks for one last reading without waiting for it, so neither
  `stopping` nor `finishing` waits on `nvidia-smi`. Before `done` it waits for that reading only while `nvidia-smi`
  answers: at most one call, which waits up to 10 s (`client.nvidiaSmiTimeout_s`) only should `nvidia-smi` stop
  answering at that very call, having answered the job's earlier readings. When the job's latest reading (or, before the
  first, the memory check's) went unanswered (no `nvidia-smi`, or a hung one), `done` waits on no `nvidia-smi` call and
  `vramPeakMB` holds what was read before, null if nothing was.
- **Cold first run (R16b).** On a GPU whose kernels are not cached, LuxCore's `RenderSession.Start()` compiles
  them for about 2 minutes and cannot be interrupted. A `stop` or `bye` sent meanwhile is not seen until
  `Start()` returns. The renderer cannot fix this; the remedies are the installer's kernel pre-warm (`prewarm`,
  §1; on Windows the kernels stay in `%LOCALAPPDATA%\Sunroom\cache\luxcore`, §9) and the
  client: **if `done` does not arrive within TH-05 after a `stop` sent once `preparing-gpu` came, kill the renderer
  process tree** (and start a fresh one for the next job; a `stop` sent while the job was still loading keeps its
  start-stop deadline, and one sent once `rendering` came the halt deadline, “The client's deadlines” above). Apply TH-05 after `bye` or closing stdin too: if the process
  has not exited within TH-05 plus a little slack, kill the tree. `bye` waits for the job without a timeout of its
  own.
- **A time halt does not end a cold first run during the compile (R-T7d, §5.1).** The job renders for its whole
  `haltTime_s` after `Start()` returns, or until its sample halt. Before R-T7d, LuxCore's own time halt counted
  the compile (123 s on the Windows PC), so a first-ever Draft (30 s) or Standard (120 s) GPU render ended
  `done` with 0 samples and a black image after "Preparing GPU... 2:03"; only High (600 s) rendered. With R-T7d
  (`m3_check.py --cold`, 17 Nov, Draft, 1024 x 768 fixture): compile 124.4 s, `preparing-gpu` to the first
  `frame` 126.9 s (TH-03: 10 min), then 16 samples and a denoised image.
- **Exit codes.** `bye` and end of input: 0, after the running job's `done` has been written, also when a re-tone
  is still in progress after TH-05 (§5.4: the renderer then ends at once, its output flushed). 1: the start-up probe
  failed (`error internal` was sent instead of `hello`), or stdout is a broken pipe (the client is gone).
- If the client dies, stdin closes, which acts as `bye`: the renderer stops the job and exits (but see the cold
  compile above).

## 7. The job folder

The renderer writes only inside `job` (a job's, or a `tone`'s, §5.4) and never deletes anything. After a job it holds:

| File | Content |
| --- | --- |
| `preview.png` | the latest preview (§3.3), present from the first `frame` |
| `final.png`, `final.exr` | the final images (`done.images`); on a job that ran to a halt with denoising on and some light in the scene, both are guided-OIDN denoised (one OIDN run), the EXR linear and without tonemapping (R15). `final.png` is `final.npz` toned (`done.exposure`); a `tone` for the folder writes it again. A Spherical job's `final.exr` is LuxCore's own denoise, whose left and right edges do not meet; its `final.npz` and `final.png` are denoised with the edges wrapped (renderer 0.8.0, `docs/scene-contract.md` §13), so for a denoised panorama `final.png` is not `final.exr` toned |
| `final.npz` | the linear image (renderer 0.2.0): the pixels of `final.exr` (except a denoised panorama's: above), top row first, with the package's tonemap, as an uncompressed NumPy archive (`render-core/sunroom_render/linear_image.py`), and the layers the toning puts back: the unlit materials' (contract §5) and, by day with a sky picture, the sky's (contract §7, Phase 2 look fixes: `sky_mask`, `sky_colour`, `sky_radiance` and, since the look fixes' fix wave, `sky_transmission`, an additive layer a file without it re-tones without); a job stopped before it rendered writes zeros. Since renderer 0.4.0 also `white_point` (W, (3,) float32), `metered_luminance` (the incident reading, a 0-d float64) and `tone_record` (how the job was toned, JSON in a 0-d unicode array: curve, tone values, white-balance degree, meter, W and the EVs): optional entries, a file without them re-tones without white balance. Since renderer 0.7.0 also `sky_paint_factor` (a 0-d float64: the factor the painted sky is dimmed by in linear light, t(e) below the horizon and 1 above it; `tone_record` gains `skyPaintFactor`), an additive optional entry on a day job with a sky picture: a file without it (any before 0.7.0, or a night job) re-tones as before, with the sky picture as it is. Since renderer 0.8.0 also `sky_glow` ((height, width, 3) float32: the glow of a lamp's glowing glass where the painted sky is seen behind it, 0 elsewhere), an additive optional entry on a day job with a sky picture whose scene has such glass: a file without it (any before 0.8.0, or a job with no such glass) re-tones as before (`docs/scene-contract.md` §13). What a `tone` re-tones; the client never reads it |
| `measure.npz` | only for a CLI `render --measure` of a finished job (renderer 0.4.0; tools, never the protocol path): the raw film's `direct` (`DIRECT_DIFFUSE`), `albedo` and `emission` and, since renderer 0.5.0, `indirect` (`INDIRECT_DIFFUSE`: the diffuse light that reached the surface after at least one bounce, times its albedo), (height, width, 3) float32, top row first, uncompressed; a job stopped before it rendered writes none |
| `renderer.log` | LuxCore's log, created once the package has been read and the device is chosen (no file for a `bad-scene` from an unreadable package, nor for `no-device`) |
| `lux/` | the texture files LuxCore reads (`texture_<N>.<ext>`, and `sky.<ext>`, the sky texture's map, when the package has one; the meshes go to LuxCore in memory), written while a scene is built; a job that reuses the kept scene writes none. A texture the job's texture plan halves (Phase 3 Plan 3, `done.texturesReduced`) is written as `texture_<N>.png`, halved as many times as the plan says (area average, lossless) and logged in `renderer.log`; every other texture is the package's bytes as they are. The package itself is never changed |

`final.png` must not be held open when the job ends, nor while a `tone` for its folder runs: if another program
holds it, the renderer cannot replace it, and the job ends with `error internal` (its `final.npz` is written first,
so a later `tone` can still make the image), or the `toned` comes without an image. Job folders may contain spaces
and non-ASCII characters (tested with `jöb Ω 1`). Keeping or deleting old jobs is the client's business: a kept
scene needs nothing from the folder it was built in (§7.1); a deleted folder can no longer be re-toned (§3.6).

### 7.1 The kept scene

The renderer keeps the scene of the last job that built one, so rendering an unchanged home again does not load it
again.

- **What is kept.** One LuxCore `Scene` per renderer process (not per home or per job folder), with the notes its build
  produced and the texture plan it was built with (Phase 3 Plan 3: the textures the renderer halved so that a GPU job
  fits; "nothing shrunk" for every CPU job and for a GPU job whose textures fit whole), under the *scene fingerprint*
  of the package it was built from: a SHA-256 over three digests, the `.glb`'s
  glTF JSON without its cameras (a camera node becomes an empty node), its BIN chunk, and the `environment`, `lights`,
  `objects` (since renderer 0.5.0: they say which nodes are a lamp's body, which its glow is built from) and root node
  of the `SH3D_render` JSON. The camera, image size, quality, image pipeline and source do not
  count: a different view, size or preset of an unchanged home has the same fingerprint, and a changed wall, material,
  lamp or sun has another. `python -m sunroom_render fingerprint JSON` prints the fingerprint and its three parts for
  a package, to check whether two exports of one home match.
- **Where.** Host memory only. A `Scene` kept after its session and render configuration are deleted holds no VRAM
  (measured on the RTX 3070 Ti, 19 Nov: 2289 MB with the scene kept, 2300 MB after the probe), so VRAM returns to idle
  after every job as before (AC-07-1). It also holds its textures in memory, so the job folder it was built in may be
  deleted.
- **Reuse.** A job whose fingerprint equals the kept one and whose texture plan equals the kept scene's takes the kept
  scene, applies its own camera to it (field of view, screen window for its image size, position and direction), sends
  `status reusing` and renders: `done.sceneReused` is true. The device, preset, halts and denoising are not part of the
  scene. A home whose textures fit has the plan "nothing shrunk" on every job, so it is reused as before (AC-40-1); for
  a home whose GPU jobs need smaller textures, a bigger image or a fuller GPU can change the plan, and a CPU job after a
  shrunk GPU job has another plan too: that job loads the home again, with its own plan.
- **What clears it.** A job whose fingerprint differs empties the cache before it builds, so the old home is gone
  before the new one is built (host memory never holds two) and the new scene is kept once it is built. A build that
  fails (`bad-scene`, `out-of-memory`, `internal`) or is stopped while parsing or building therefore leaves the cache
  empty; that includes a damaged `.glb` that fingerprints but fails to parse (`bad-scene` after the `loading`
  status). A stop that came during LuxCore's `Parse` is seen only when the scene is complete, and that scene is kept
  (§6). A job that is stopped or fails after its scene is built or reused (while rendering, `out-of-memory` included)
  leaves it. A job that fails or is stopped before its fingerprint is taken (package unreadable, a `.glb` that cannot
  be fingerprinted, `no-device`, a stop right after `render`) does not touch it, nor does a job refused `too-large`.
  The process ending (`bye`, end of input, a kill) discards it: the next process loads every home once.

## 8. Client obligations (Plan 3), and where the plugin meets them

The plugin's client is `plugin/src/main/java/sh3dgpu/sidecar/` (`RendererClient` and its inner `Connection`,
`RendererCommand`, `RendererMessages`, `RenderRequest`) and the GPU Photo controller
`plugin/src/main/java/sh3dgpu/ui/GpuPhotoController.java`. Rulings R-T2a–R-T2c are in `docs/decisions.md` (Plan 3).

1. **Write stdin as UTF-8, explicitly.** SH3D's Java 11 defaults to Cp1252 on Windows. The renderer decodes
   stdin with `errors="replace"`, so a non-ASCII path written in Cp1252 would not fail loudly: it would become
   a different path and the job would end with `bad-scene`.
   *Met by* `RendererClient.Connection.write()`: one writer thread writes each line as
   `line.getBytes(StandardCharsets.UTF_8)` and flushes it. Proven on Windows by `RendererClientWinTest`'s Review
   Focus 4 test (`Maison d'été` in `m3 jöb Ω\jobs`).
2. **Drain or redirect stderr.** Native code that prints to stdout is pointed at stderr; an undrained stderr
   pipe can fill up and block the renderer. Redirect it to a file or read it on a thread.
   *Met by* `RendererClient.Connection.start()`: `ProcessBuilder.Redirect.appendTo` the log
   `<Sunroom>\logs\renderer-stderr.log`, where the client also appends its own `[Sunroom client …]` lines.
3. **Kill the process tree, not just the `.cmd`.** `sunroom-render.cmd` leaves `cmd.exe` as the parent of
   `python.exe`. Killing only the `cmd.exe` process was not tested and may leave `python.exe` running. Kill the
   tree (for example `taskkill /PID <pid> /T /F`), or start `python\python.exe -X utf8 -m sunroom_render`
   directly. Needed for the cold-compile rule in §6.
   *Met by* `RendererCommand.locate()`, which starts `python\python.exe -X utf8 -m sunroom_render` from the
   renderer folder (plan ruling “Process”), so `Connection.kill()`'s `destroyForcibly()` ends the renderer itself.
   A file named by `-Dsunroom.renderer` or `SUNROOM_RENDERER` is run as it is, so a `.cmd` given there loses this
   guarantee (Plan 3 backlog).
4. **Show `preparing-gpu`** as "Preparing GPU... m:ss" (AC-04-3), and apply the TH-05 kill rule of §6 to a
   `stop` sent during it.
   *Met by* `GpuPhotoController`, which shows `GPU_PHOTO.preparing` with the job's one clock (ruling R-P3), and by
   `RendererClient.Connection.watch()`, which kills the process when no `done` comes within TH-05 of a `stop` sent
   after `preparing-gpu` (item 11 for the other statuses: after `rendering`, the halt deadline, TH-05 or longer); the
   job then ends `STOP_TIMEOUT` and the next use starts a new process (`RendererClientTest`, `ignore-stop`,
   `aStopDuringTheCompileKeepsTH05`).
5. **Accept the nullable fields:** `done.times.firstSample_s`, `done.vramPeakMB`, `hello.devices[].driver`;
   and `frame.target` 0. Tolerate a missing `done.sceneReused` or `done.times.start_s` (a renderer from before Phase
   2 Plan 1 does not send them): read them as false and null. Treat an unknown `error` code like `internal` (the code
   list can grow), and ignore unknown message types and fields.
   *Met by* `RendererMessages.parse()`: `Done.firstSampleS()` and `vramPeakMB()` and `Device.driver()` may be
   null; a missing (or null) `sceneReused` is false and a missing `start_s` null (`RendererMessagesTest`); an unknown
   code becomes `internal` with `rawCode()` kept; an unknown `type` is `Unknown`, which the client
   ignores, as it ignores unknown fields. The controller shows the samples as `min(samples, target)/target`
   (`30/64`; `16/16` for 122 samples of a 16-sample halt, since LuxCore works in batches), and the count alone
   (`30`) when `target` is 0; the exact count stays in `done.samples` and the logs (ruling R-F1).
6. **Track the job yourself** (§4): `done`, or an `error` other than `busy` and `bad-message`, ends it.
   *Met by* `RendererClient.Connection.readMessage()`: `done`, an `error` whose `endsJob()` is true, or any
   `error` before the job's first `status`, ends the job; a line that cannot be parsed after `hello` is a protocol
   breach: the process is killed and the job ends CRASHED (R-T2a).
7. **Send what the renderer validates:** an absolute `job`, a bare `scene`, a JSON boolean for `denoise`.
   *Met by* the `RenderRequest` constructor, which refuses a relative `job`, a `scene` with `/` or `\`, and a
   preset or device the renderer does not know; `toLine()` writes `denoise` as a JSON boolean and `preset` only,
   never separate halts.
8. **Read `preview.png` and `final.png` briefly** and close them (§3.3, §7).
   *Met by* `GpuPhotoController.decodeFrame()` and `loadFinal()`: `ImageIO.read(File)` on the worker thread, which
   closes the file at once; Save writes the image held in memory and never opens the job's files.
9. **Say whose memory ran out** (Phase 3 Plan 3): on `out-of-memory` read `memory` (§3.5) and tell the user about the
   GPU's memory or the computer's; treat a missing one (a renderer older than 0.13.0) as unknown.
   The plugin's part is P3-3's later tasks.
10. **On SH3D exit** send `bye` (or close stdin) and kill the tree if the process has not exited in time.
   *Met by* the shutdown hook that `RendererClient.session()` registers: `close()` sends `bye` and kills the
   process if it has not exited within TH-05 (plan ruling “Process”). Closing a home or its dialog stops that
   home's job only; the renderer stays for the session.
11. **Wait for a stopped job by its last status, and never kill a finishing one** (Phase 3 Plan 3, §6 “The client's
   deadlines”): the start-stop deadline, `stopWithin_s`, TH-05, the halt deadline and the finish deadline; no `stop`
   and no deadline after `finishing`.
   *Met by* `RendererClient`: each `status` sets the running job's deadline as it is read (`Job.statusCame()`, under
   the client's lock), `RenderHandle.stop()` starts it from the last status (and sends nothing once it is
   `finishing`), and the watchdog kills the process at the deadline: the job ends `STOP_TIMEOUT` (reason
   `noDoneAfterStop`), or `FINISH_TIMEOUT` once `stopping` came (reason `noDoneAfterStopping`). `ClientTimings.from()`
   reads the `client` figures and the margin; `JobRun` gives each request the package's bytes and its image's pixels
   (`RenderRequest.withSize`, never written on the line). `GpuPhotoController.MIN_RENDERER` is 0.13.0, the first
   renderer that sends `stopWithin_s`, `stopping` and `finishing`. Proven by `RendererClientTest`'s FakeRenderer
   scenarios `slow-load`, `slow-stopping` and `finishing` (`aStopWhileLoadingWaitsTheStartDeadline`,
   `aLoadingAnnouncementSetsTheStopDeadline`, `aStopWhileRenderingWaitsTheHaltDeadlineThenFinishDeadlineAfterStopping`,
   `aStoppingPastTH05ButWithinTheHaltDeadlineIsNotKilled`, `aRenderingThatCrossesTheStopGivesTheHaltDeadlineFromItsArrival`,
   `aPreparingGpuThatCrossesTheStopGivesTH05FromItsArrival`, `aStopDuringTheCompileKeepsTH05`,
   `noDoneAfterStoppingIsAFinishTimeout`, `finishingIsNeverKilled`, `aStopThatCrossesFinishingIsNeverKilled`,
   `stopSendsNothingDuringFinishing`) and `ClientTimingsTest.deadlinesGrowWithPackageAndPixels` (ruling R34, the P3-3
   final review, 24 Dec 2026: the halt deadline and the crossed `preparing-gpu` and `rendering`). GPU Photo and the
   batch window show the end of a `FINISH_TIMEOUT` as P3-3's later tasks have it.

## 9. Machine facts

- **Kernel cache.** Since renderer 0.14.0, on Windows LuxCore's GPU kernel cache lives in
  `%LOCALAPPDATA%\Sunroom\cache\luxcore\luxcorerender.org\cuda_kernel_cache\` (before, under `%TEMP%`; an old
  `%TEMP%\luxcorerender.org` is left where it is). At start, before `pyluxcore` loads, the renderer sets its own
  process's `TMP` and `TEMP` to that folder. It writes one line to stderr (`renderer-stderr.log`), `sunroom_render
  <version>: kernel cache <folder>`, and each job's `renderer.log` has `kernel cache: <folder>`. On Linux nothing
  changes (`$HOME/.config/luxcorerender.org/`).
- **`SUNROOM_KERNEL_CACHE`** (Windows only, for tools and tests): the folder to use in place of the default, so a cold
  run can point it at a new empty one. When neither it nor `LOCALAPPDATA` is set, or the folder cannot be made or
  written, `TMP`/`TEMP` stay as they were, the stderr line ends `; not placed: <why>`, and the renderer renders with
  the cache in `%TEMP%`, as before.
- **What the cache holds** (5 PTX files, 6.2 MB for 2.10.1). `HasCachedKernels()`, and so `preparing-gpu`,
  also depends on LuxCore's
  0-byte entry `<cache>\luxcorerender.org\ocl_kernel_cache\LUXCORE_2_10_1\<hash>.ck`, not only on the PTX
  files: with the `.ck` there and the PTX files gone, no `preparing-gpu` is sent and the PTX files are rebuilt
  in about 11 s. A cache that is gone makes the next GPU render cold (before 0.14.0 a Temp clean-up, Storage Sense,
  could empty it): 126.7 s in the pre-warm
  measurement, uninterruptible, announced by `preparing-gpu`; the time halt starts after it (§5.1). TH-03 allows
  10 min. The installer pre-warms once; one warm-up covers 30 combinations of 5 fixture variants, 3 presets and
  denoise on or off.
- **A true cold run** also needs OptiX's cache and the CUDA driver's compute cache empty, not only LuxCore's.
  `plugin/tools/m3_check.py --cold` makes one without touching the user's caches: the renderer gets new empty
  folders as `SUNROOM_KERNEL_CACHE`, `TEMP`/`TMP`, `OPTIX_CACHE_PATH` and `CUDA_CACHE_PATH`, deleted afterwards. With
  LuxCore's cache full and NVIDIA's empty, a start takes about 2 min and, before renderer 0.15.0, sent no
  `preparing-gpu` (P3-4, spike S2). Since 0.15.0 a driver update is covered by the driver record (§3.2); NVIDIA caches
  emptied with the same driver still send none.
- **VRAM is the whole GPU's.** `done.vramPeakMB` and the AC-07-1 check read `nvidia-smi`, which counts every
  program: idle 2622 MB, peak 3612 MB, 3 s after `stop` 2622 MB on the Windows PC. The AC-07-1 pass bar is
  measured against the reading taken after `hello` and must be within 100 MB 3 s after `stop` (R5; both numbers
  are `checks.vramReturnToleranceMB` and `checks.vramReturnAfter_s` in `config/tunables.json`, ruling R-T7a). Samples
  are taken every 0.5 s plus one at the end, so a very short job can peak between samples.
- **The TH-04 margin is thin.** The largest gap between previews was 0.76 to 0.80 s in M1 (the fixture room,
  four runs) and 0.77 to 0.88 s in M3 (Example7 at Standard through the plugin's client, four runs; 0.879 s in the
  final run), against the 1 s limit, at 1024 x 768 on the RTX 3070 Ti. A larger image, a slower GPU or a busy disk can exceed it; the
  client should add no delay of its own between receiving a `frame` and showing it. With renderer 0.13.0 (25 Dec
  2026) it was exceeded: 1.088 and 1.060 s for Example7 at Standard in two runs (`RendererClientWinTest` `AC_06_1`),
  and 1.04 s in its golden render: the render loop polled LuxCore every 0.1 s while the preview worker made a preview,
  and each poll held the worker up (pyluxcore holds the GIL through its calls), so a preview took 0.90 to 1.03 s from
  its poll to its frame. Since ruling R38 (25 Dec) the loop does not poll while a preview is made: previews take 0.64 to
  0.94 s and the largest gap was 0.80 to 0.86 s (three runs of the renderer alone), 0.906 s in
  `RendererClientWinTest`, 0.74 s in `win_e2e.py` and 0.63 to 0.94 s on the golden homes (Example7 0.928 s).
- **Stop and finish at large sizes** (renderer 0.13.0, RTX 3070 Ti, 24 and 25 Dec 2026, two runs each;
  `docs/phase3-log.md`, “P3-3” → “Windows results”). `stop` to `stopping` at 4096 x 3072: 0.90 to 1.43 s; at the
  largest size that fits (5760 x 4320 and 5600 x 4200): **2.364 and 2.444 s, over TH-05**, with no kill; after R38's
  fix 2.83 s (below). Ruling R39 kept it a failing measured miss until Suhayb chose the reading; he chose it on 25 Dec
  2026: TH-05 is the bar for `stopping` up to 4096 x 3072 (`checks.stopTh05MaxPixels`); above it the stop is never
  killed, keeps the image and comes within the client's halt deadline, max(TH-05, 4 x (2.761 s + 0.0267 s x MP))
  (§6), and `StopLargeWinTest` holds it to that. In the re-runs of that day the largest size's stop read up to 3.35 s
  at 5440 x 4080, above the line the halt deadline was then fitted on; it was refitted with those stops the same day
  (ruling R44, BL-230).
  A stop 1 s into a warm start at 1024 x 768 reached `stopping` after 2.2 and 2.4 s (2.25 s after R38): it waits for
  `Start()`, as the design has a Stop while the scene loads or starts wait for it; reading that as outside TH-05 is
  proposed in `docs/requirements/review.md` §16 and waits for Suhayb's OK. `stopping` to
  `done`: 11.7 to 13.0 s at 4096 x 3072, 23.3 and 23.9 s at the largest size, about 0.5 s at 1024 x 768. GPU memory
  was back within 100 MB of its level before the job 1.0 to 2.2 s after `stopping`. Draft at 4096 x 3072 reaches its
  30 s halt before any preview (no `frame`, `samples` 0; `finishing` about 48 s after the job began, `done` 31 s later);
  Standard's first `frame` there came 90 s after the renderer started.
  Where the largest size's stop goes (ruling R38, 25 Dec, renderer.log's `stop:` lines; `docs/phase3-log.md`, “After
  ruling R38's fix”): a preview at that size cannot be made within TH-04, so the next one's poll (it merges the film)
  begins within 0.1 s of each frame, and a stop sent just after a frame, as the test sends it, lands in it. The polls
  the stops waited for before the fix took 0.77 to 0.89 s at 23.5 MP and 0.94 to 1.04 s at 24.9 MP (the temporary
  timing lines); after it, renderer.log's `previews:` lines of the six stops at 24.9 MP give 74 to 80 polls a job, 0.79
  to 0.82 s on average, the longest 0.98 to 1.09 s. The renderer takes the stop when the poll returns, or after the film read that follows it (0.30
  to 0.36 s), 0.58 to 1.10 s after it was sent; then `Stop()` takes 1.50 to 1.68 s at 23.5 MP and 1.62 to 1.95 s at
  24.9 MP (the spike's D3 and D4: 1.28 to 1.44 s at 20.7 to 33.9 MP). So such a stop reaches `stopping` after 2.2 to
  2.9 s (since R38: 2.53, 2.76 and 2.83 s at 5760 x 4320), and one sent while the worker makes a preview, most of each
  cycle, after `Stop()` alone (1.62, 1.75 and 1.67 s, sent 5 s after the first frame). The first preview took 138 to
  147 s from its poll to its frame at 23.5 MP while the loop polled meanwhile (148 to 150 polls, 120 to 128 s), and
  24.1 to 30.4 s at 24.9 MP with no poll meanwhile (R38); the first frame still comes about 2 minutes after `render`.
- **OptiX** is on under native Windows (`hello.optix` true) and off in WSL.
- **First preview.** About 2.2 to 2.4 s after `render` for the 1024 x 768 fixture on a warm GPU (the first
  sample comes at 1.8 to 2.0 s); there is no `frame` before it.
- **Where a stop's and a preview's time went, in `renderer.log`** (ruling R38, 25 Dec 2026). Times are the job's,
  seconds from its start. A stop that ends rendering: `stop: seen at <t> s, during <what the render loop was doing>
  begun at <t0> s; Stop() <s> s; stopping sent at <t1> s, <s> s after the stop was seen`, where the loop's step is
  `the wait between polls`, `the wait while a preview is made`, `a LuxCore poll`, `a film read (<k> of <n>)` or
  `Start()` (a LuxCore call is what the stop waited for: “seen” is when the renderer could take it), then `stop: copy and
  final.exr <s> s, session closed <s> s, images <s> s`. A job that reached its halt: `halt: seen at <t> s; Stop() <s>
  s`. The first frame, and a frame more than TH-04 after the one before it: `preview <n>: poll at <t> s (<s> s), copy
  <s> s (<k> outputs), made in <s> s (light <s>, unlit <s>, sky <s>, reflection <s>, meter <s>, tone <s>, png <s>),
  sent at <t> s[, <s> s after frame <n-1>]` (made: from the poll that asked for it to the frame). When rendering ends:
  `previews: <n> frames, gaps <s> to <s> s (largest after frame <k>), made in <s> to <s> s; <n> polls, <s> s on
  average, longest <s> s` (`previews: 1 frame, made in <s> s; …`, `previews: none; …`, `…; no polls`).
- **The memory check's figures in `renderer.log`** (Phase 3 Plan 3). Each GPU job writes, before its first status,
  `vram: need <need> MB (<predicted> MB predicted + reserve), free <free> MB, others <others> MB, <n> of <m> textures
  shrunk` (or, for a refused job, `..., too large: <w> x <h> would fit` or `..., too large: no image size would fit`),
  and, after rendering (a job whose LuxCore session was started; a job stopped before `Start()` writes none),
  `vram: predicted <predicted> MB, measured <peak − in use, never below 0> MB above <in use> MB in use` (`not
  measured (nvidia-smi did not answer)` without `nvidia-smi`; `not predicted (check off)` with the check off, §9's
  switch), so a support file shows how the memory model does on the card it ran on.
  "MB" is MiB throughout, as `nvidia-smi` and `hello` give it. A CPU job writes neither line.
- **Test switches** (test only: read from the renderer's environment by every GPU job; no user sets them, and the
  plugin never does). `SUNROOM_TEST_NO_VRAM_CHECK=1` turns the memory check's decisions off: the job is neither
  refused nor given a texture plan (nothing shrunk), and `renderer.log` says `check off (SUNROOM_TEST_NO_VRAM_CHECK=1)`
  after the figures, so a job the GPU cannot hold reaches LuxCore (BL-027's test of what the driver then does).
  `SUNROOM_TEST_VRAM_IN_USE_MB=<whole MiB>` adds that much to `nvidia-smi`'s in-use reading (to
  `memory.assumedInUseMB` when `nvidia-smi` cannot answer) and takes it from its free reading (never below 0), so a test
  can make a job `too-large` on any GPU; a value that is not a whole number ends the job `internal`.
  `SUNROOM_TEST_DRIVER_TOO_OLD=1` (renderer 0.15.0) makes a GPU job fail just before `Start()`, and `prewarm` after it
  has probed the GPU, as on a driver too old: `driver-too-old` (§4).
