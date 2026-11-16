# Phase 1 design: first GPU image inside SH3D

Status: **for Suhayb's approval**, 16 Nov 2026. Builds on `docs/rnd.md`, `CLAUDE.md`,
`docs/scene-contract.md` (v0.1), `docs/decisions.md` (P-001), `docs/phase0-results.md` and
`docs/requirements/review.md`. Reviewed once by a builder check; its three open questions were
answered by Suhayb (section 2).

## 1. Intent

Suhayb wants SH3D photos rendered on his NVIDIA GPU, from inside SH3D, through the Sunroom
plugin, with a renderer that can later run unchanged as a cloud worker. Phase 0 proved the parts
separately: the plugin loads in his SH3D 7.6.1 on Windows, and LuxCore renders an exported home
on his RTX 3070 Ti about 13.5× faster than SunFlow level 4 with denoising.

**Phase 1 joins them:** in SH3D, **Tools → GPU Photo…** renders the current view of a real home
on the GPU, lit by its lamps and by daylight through its windows, with a live preview, progress,
stop, save, a CPU fallback, and no way for a renderer failure to hurt SH3D or the open home.

**Success = the Phase 1 gate:** on Suhayb's Windows PC, the four golden homes render from inside
SH3D, and these criteria pass, using the `review.md` wording where it proposes one (section 2):
AC-03-1/2 (done), AC-04-1/2/3, AC-05-1/2/3, AC-06-1, AC-07-1, AC-08-1, AC-09-1/2, AC-10-1/2,
AC-11-1. The final look is judged at the Phase 2 gate.

## 2. Decided with Suhayb (16 Nov 2026)

1. **Go for Phase 1** (Phase 0 gate).
2. **Renderer in Python:** private Python 3.13 + LuxCore's official Python package (section 4).
3. **Claude runs the Windows-side work from WSL:** installs the renderer into
   `%LOCALAPPDATA%\Sunroom\`, runs SH3D's `javaw.exe` and the Windows renderer for automated
   tests. Suhayb does the hands-on checks inside SH3D and signs off the gate. No admin rights.
4. **Daylight is in Phase 1:** sun and physical sky, **architectural glass** for thin glass (lets
   sunlight through), textures and guided denoising, all proven in Phase 0. This moves sun/sky
   and OIDN from Phase 2 (CLAUDE.md phase plan) into Phase 1.
5. **Pass bar = `review.md` wording** where it rewords a criterion (e.g. AC-07-1: after Stop the
   renderer's GPU memory returns to its idle level; AC-06-1: timed from the first preview;
   AC-11-1: an exporter test that an off light is not exported). Suhayb updates the workbook.

## 3. Goals, non-goals, anti-goals

**Goals**

1. **Exporter** (plugin, Java): photo-renderer scene graph → `.glb` + `SH3D_render` JSON per the
   contract: meshes, UVs, textures, all material fields of contract §5, camera, point lights in
   watts (`LightUnits`), sun and physical sky, ground, object ids.
2. **Renderer** (`render-core/`, Python): reads a contract package and renders it with LuxCore on
   the GPU (CPU fallback): matte and glossy materials, textures with opacity, architectural glass,
   mirrors, point lights, sun and sky; progress frames, stop, guided OIDN; logs device, driver,
   VRAM, time and samples.
3. **Protocol** between them over the renderer's stdin/stdout (section 6.3).
4. **GPU Photo dialog** in the plugin (section 6.1).
5. **Phase 0 follow-ups:** OptiX on native Windows; LuxCore 2.11.2 trial.

**Non-goals (later phases)**

- Phase 2: glass tint and volume calibration, mesh lights (G10), ceiling light option (T3), sky
  textures (G11), depth of field, fisheye and spherical rendering, light calibration, firefly
  clamping, fixed-exposure image comparison, exposure control, the look review.
- Phase 3: presets polish, large homes (UC-22), installer and version checks (UC-23).
- Phase 4: cloud. Never: video.

**Anti-goals** (failure even if it “works”)

- Anything that can freeze or crash SH3D or change the open home.
- Export work on the Swing event thread long enough to freeze the UI (CLAUDE.md rule 4).
- SH3D (GPL) code inside the renderer: it must stay separately licensable.
- Threshold or tuning values typed into code or tests.

## 4. Approaches considered (renderer build)

| | Approach | Trade-off | Outcome |
| --- | --- | --- | --- |
| 1 | **Python renderer:** private Python 3.13 + LuxCore's official Python package | No compiler; quickest to a first image; same program runs on Linux cloud workers; proven in Phase 0. ~250 MB install, 1–2 s start-up, less low-level control | **Picked by Suhayb** |
| 2 | C++ renderer against `luxcore.dll` (LuxCore ships no headers or SDK any more) | Lean, fast to start; needs Visual Studio Build Tools on Windows (admin, several GB), more code, two toolchains | Original plan; can replace 1 later because contract and protocol are language-neutral |
| 3 | LuxCore scene files run by `luxcoreconsole.exe` | Least code, but no live preview, stop or device report; still needs a converter | Dropped |

Cycles (Blender's engine) was raised and not reopened: it means compiling Cycles or shipping GPL
Blender (`bpy`), which conflicts with the renderer licence plan.

## 5. Constraints

- SH3D 7.6.1 on Windows with bundled Java 11.0.18; plugin bytecode Java 8 (decided).
- Java 3D cannot run headless: exports run in SH3D's desktop JVM (inside the plugin) or, for
  tests, in SH3D's `javaw.exe` on Windows started from WSL (as in Phase 0).
- Renderer: Python 3.13 embeddable distribution + `pyluxcore` 2.10.1 (decided version); Windows
  wheels exist for 2.10.1 and 2.11.2. 2.10.1 `DefineMesh` takes only lists of tuples (slow for
  2 M triangles); an inline `lambda` log callback crashes at exit.
- GPU: RTX 3070 Ti, 8 GB, driver 621.01. OptiX did not start under WSL; untested on Windows.
- No runtime dependencies in the `.sh3p` (P-001).
- Licences: plugin GPL v2 or later; renderer licence chosen before first distribution
  (proprietary or Apache-2.0); Python, pyluxcore and numpy allow both.

## 6. Design

```
 SH3D (Windows, Java 11)                          sunroom-render (Python 3.13 + LuxCore)
 ┌────────────────────────────────┐  stdin: JSON lines   ┌───────────────────────────────┐
 │ GpuPhotoAction → GpuPhotoDialog │ ───────────────────▶ │ protocol loop                 │
 │   SidecarClient (process)       │ ◀─────────────────── │ scene_loader (glb+json → Lux) │
 │   exporter/* (Java 3D graph)    │  stdout: JSON lines  │ engine (GPU/CPU, OIDN, halts) │
 └───────────────┬────────────────┘                       └───────────────┬───────────────┘
                 │ scene.glb + scene.sh3d_render.json                     │ preview and final images
                 └──────────── job folder %LOCALAPPDATA%\Sunroom\jobs\<id>\ ◀┘
```

### 6.1 Plugin

**Packages** (P-001): `plugin` (actions), `ui` (dialog), `sidecar` (process client), `exporter`
(the only package touching Java 3D).

**GPU Photo dialog** (non-modal, one per home, like SH3D's photo dialog):

```
┌ GPU Photo — Sunroom ─────────────────────────────────────────────────┐
│ Device: NVIDIA GeForce RTX 3070 Ti · 8 GB · driver 621.01 · OptiX     │
│ Size: [1024] × [ 768] px  ☑ keep 3D view proportions                  │
│ Quality: (•) Draft  ( ) Standard  ( ) High                             │
│ ┌──────────────────────────────────────────────────────────────────┐ │
│ │                          preview image                            │ │
│ └──────────────────────────────────────────────────────────────────┘ │
│ ███████████░░░░░░░░  47 %   0:12 elapsed   30/64 samples              │
│ [Render]  [Stop]  [Save…]                  [Use SH3D photo…]  [Close] │
└────────────────────────────────────────────────────────────────────────┘
```

- **Device line:** GPU name, VRAM, driver, LuxCore version and OptiX, within TH-02 of opening
  (AC-04-1); or why there is no GPU and that the CPU will be used (AC-04-2). The first GPU use
  shows “Preparing GPU… m:ss” during kernel compilation (AC-04-3).
- **Size** defaults to SH3D's stored photo size; the lens decides the shape as in G13 (AC-05-1).
  **Quality** maps to contract §9 presets.
- **Render** snapshots on the event thread (clone, empty selection: G18), exports on a worker
  thread into a new job folder, then sends `render`. The home can be edited meanwhile (AC-05-3).
- **Preview** refreshes at least every TH-04 once the first preview exists, with progress,
  elapsed time and samples (AC-06-1).
- **Stop** halts within TH-05, keeps the last preview, and the renderer frees the scene so its
  GPU memory returns to idle (AC-07-1). **Save…** writes PNG or JPEG at full size (AC-08-1).
  **Use SH3D photo…** opens SH3D's own photo dialog (SunFlow).
- **One render at a time per SH3D session:** a second home's dialog shows “Rendering *other
  home*…” and disables Render until the first finishes.

**Exporter** (classes from P-001). Phase 1 implements `HomeSnapshot`, `PhotoObjectFactory`,
`GroundBuilder`, `SceneGraphWalker`, `GeometryExtractor`, `TriangleDeduplicator`,
`GeometryGuards`, `MaterialMapper`, `LightUnits`, `LightExporter`, `SunSky`, `CameraExporter`,
`AxisConvention`, `GlbWriter`, `RenderJsonWriter`, `ExportReport`, `SceneExporter`.
Rules: G1–G9, G12, G13 (image shape; lenses other than pinhole exported per contract but rendered
as pinhole), G14–G20. Light-source shapes (G10) export as ordinary materials and are counted in
`exportReport`. Runtime values (TH-11, light constants) come from `thresholds.json` and
`tunables.json` packed into the `.sh3p` at build time.

**Sidecar client:** finds the renderer at `%LOCALAPPDATA%\Sunroom\renderer\sunroom-render.cmd`
(override: system property `sunroom.renderer`); starts it once per SH3D session on first use,
reuses it, restarts it after a crash. Detects exit or a broken pipe within TH-06 (AC-09-1); an
out-of-memory `error` gives a clear message (AC-09-2).

### 6.2 Renderer (`render-core/`, Python)

- Package `sunroom_render`: `protocol` (message loop), `contract` (schema and `.glb` hash check),
  `scene_loader` (glb → LuxCore), `engine` (device, OptiX, OIDN with albedo and normal guides,
  halts, frames, stop), `report` (device, driver, VRAM, timings).
- **Materials:** contract §5 cases map to LuxCore `matte`, `glossy2` (roughness per contract),
  textures with opacity, `archglass` for glass without `KHR_materials_volume`, `mirror`; unlit and
  emissive render as matte until Phase 2.
- **Device:** GPU through CUDA, with OptiX when LuxCore reports it available, unless the job asks
  for CPU or no GPU is found; the reason is reported. GPU-only by default (no CPU helper threads).
- **Frames:** at least every TH-04 the current image is written as a preview PNG in the job folder
  and announced. The final image is denoised (guided OIDN) and saved as PNG and EXR.
- **Stop:** halts the session and frees the scene and film; the process stays for the next job.
- **Install:** `render-core/tools/install_windows.sh` (run from WSL) builds
  `%LOCALAPPDATA%\Sunroom\renderer\` from the Python 3.13 embeddable zip and pinned wheels.

### 6.3 Protocol v1 (JSON, one message per line)

| Direction | Message | Main fields |
| --- | --- | --- |
| R → P | `hello` | protocol 1, renderer and LuxCore versions, devices (name, type, VRAM, driver), OptiX available, notes |
| P → R | `render` | job folder, JSON file name, device `auto`/`gpu`/`cpu`, preset or halts, denoise |
| R → P | `status` | phase `loading`, `preparing-gpu`, `rendering`; elapsed |
| R → P | `frame` | image path, samples done/target, progress %, elapsed |
| R → P | `done` | final image paths, stopped yes/no, device, times, VRAM peak, samples |
| P → R | `stop` | — |
| R → P | `error` | code (`out-of-memory`, `no-device`, `bad-scene`, `busy`, `internal`), message |
| P → R | `bye` | — (renderer exits) |

## 7. Order of work

| | Milestone | Proves |
| --- | --- | --- |
| M0 | Windows renderer install; OptiX check with 2.10.1 and 2.11.2. **Checkpoint with Suhayb** if 2.11.2 is needed (the decided version is 2.10.x) | Phase 0 findings 3, 9 |
| M1 | Renderer renders a hand-made contract package from the command line: frames, stop, archglass | Renderer works on its own |
| M2 | Exporter writes `.glb` + JSON for the four golden homes; glTF validator 0 errors (TH-14), schema valid, rule tests | AC-10-1, AC-10-2, AC-11-1 |
| M3 | Plugin and renderer connected: device line, render, frames, stop, crash handling | AC-04-1/2/3, AC-06-1, AC-07-1, AC-09-1/2 |
| M4 | Dialog complete (size, presets, save, CPU fallback, SH3D photo button); Suhayb's hands-on check | AC-05-1/2/3, AC-08-1 |
| M5 | Gate pack: golden renders from inside SH3D, timings, checklist | Phase 1 gate |

## 8. Testing

- **Plugin:** the `.sh3p` integration tests; exporter tests on the four golden homes, run in SH3D's
  `javaw.exe` on Windows from WSL (Java 3D needs a desktop); protocol tests against a fake
  renderer. Tests tagged with AC ids.
- **Renderer:** `pytest` on small hand-made `.glb` fixtures (loader, protocol, stop) in WSL; GPU
  tests on the Windows install from WSL, skipped when no GPU is present.
- **Timed criteria** (AC-04-1, AC-06-1, AC-07-1, AC-09-1) run against the Windows renderer, with
  `nvidia-smi.exe` for VRAM. **AC-09-2** uses a generated scene with enough large textures to
  exceed 8 GB.
- **Hands-on (Suhayb):** a short checklist per milestone M3–M5 with screenshots as evidence.

## 9. Calls made in this design (for Suhayb to check)

1. **CPU fallback = LuxCore on the CPU** in the same renderer, plus **Use SH3D photo…** for SunFlow
   (Phase 0 finding 4; satisfies AC-04-2's “offers SunFlow”).
2. **Images as files** in `%LOCALAPPDATA%\Sunroom\jobs\`, keeping the last 5 jobs.
3. **One renderer process per SH3D session**, reused, restarted after a crash; one render at a time.
4. **GPU-only by default** (LuxCore's CPU helper threads off).
5. **Mirrors (G9) render in Phase 1**: one material type, exported anyway.
6. **Light constants** (`K_POINT`, `K_CEILING`, efficacy, roughness floor, preset values) live in
   `config/tunables.json`, hand-maintained until the workbook has a Tunables sheet.
7. **Renderer install by script** into `%LOCALAPPDATA%\Sunroom\renderer\`.

## 10. Left to the builder

Module and class internals, PLY files vs `DefineMesh` for meshes, preview cadence mechanics,
message and error wording, exact preset sample counts within contract §9, test fixtures, the
generated large scene for AC-09-2.
