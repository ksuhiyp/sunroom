# Phase 1 · Plan 1: the renderer (`sunroom-render`) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Python program that renders a scene-contract package with LuxCore on the GPU (CPU fallback), streams preview frames, stops on request, and speaks protocol v1 over stdin/stdout, installed on Suhayb's Windows PC.

**Architecture:** Package `render-core/sunroom_render`: `glb` and `contract` read a package; `materials` and `scene_loader` turn it into a LuxCore scene (meshes as binary PLY files); `devices` and `engine` run a render job; `protocol` wraps the job in the message loop. Developed and unit-tested in WSL (CPU renders of tiny fixtures); installed on Windows from WSL and tested there on the GPU.

**Tech Stack:** Python 3.13, `pyluxcore` 2.10.1, numpy 2.5.5, Pillow 13.0.0, jsonschema 4.26.0, pytest; Windows: Python 3.13.17 embeddable; `uv` for installs.

**Spec:** `docs/superpowers/specs/2026-11-16-phase1-first-gpu-image-design.md` (milestones M0, M1; renderer side of M3). Also `docs/scene-contract.md`, `schema/sh3d_render.schema.json`.

Plans 2 (exporter) and 3 (plugin connection and dialog) follow this one.

## Global Constraints

- Python **3.13**; Windows runtime = `python-3.13.17-embed-amd64.zip`, SHA-256 `9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38` (Sigstore-verified, identity `thomas@python.org`).
- Pins: `pyluxcore==2.10.1` (decided; 2.11.2 only after Suhayb's OK at the Task 1 checkpoint), `numpy==2.5.5`, `pillow==13.0.0`, `jsonschema==4.26.0`.
- No SH3D code or files under `render-core/` (renderer stays separately licensable). File header: `# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).`
- Thresholds come only from `config/thresholds.json`, tuning values only from `config/tunables.json`; no literals in code or tests.
- The LuxCore log callback is a named module-level function (an inline `lambda` crashes at exit).
- GPU renders set `opencl.native.threads.count = 0` (GPU only); OIDN always gets `ALBEDO` and `AVG_SHADING_NORMAL` film outputs.
- Contract frame: metres, Z-up; the `.glb` root node named in `gltf.rootNode` is dropped, never applied.
- Protocol: one JSON object per line, UTF-8, `\n`; stdout carries only protocol messages; LuxCore logs go to `renderer.log` in the job folder.
- Windows install location: `%LOCALAPPDATA%\Sunroom\renderer\`; no admin rights.

## Review Focus

1. **Paths with spaces and non-ASCII characters** (Windows user folders, job folders): render and protocol must work; a fixture in a folder named `jöb Ω 1` (Task 5, Task 7).
2. **A night scene with no lights** (sun off, no point lights): a valid black image and `done`, not an error (Task 5).
3. **A broken texture** (corrupt PNG bytes in the `.glb`): render continues with the base colour and a note in `done.notes` (Task 4).
4. **Bad message order**: `render` while busy → `error busy`; `stop` while idle → ignored; an unparseable line → `error bad-message`, loop continues (Task 7).
5. **Portrait images** (768 × 1024): the field-of-view rule gives the correct framing (Task 4) and the image has the requested shape (Task 5).

---

### Task 1: Windows runtime install and OptiX check (M0)

**Files:**
- Create: `render-core/tools/install_windows.sh`, `render-core/tools/optix_check.py`, `render-core/requirements-windows.txt`
- Create: `docs/phase1-log.md`
- Modify: `CLAUDE.md` (layout line `render-core/`, Commands rows), `docs/decisions.md` (rows below)

**Interfaces:**
- Produces: `install_windows.sh [--luxcore VERSION] [--target DIR]` → `DIR\python\python.exe` with site-packages enabled and wheels installed; prints the Windows path. Default `--luxcore 2.10.1`, `--target %LOCALAPPDATA%\Sunroom\renderer`.
- Produces: `optix_check.py` prints one JSON line `{"luxcore", "devices", "optixSupportLine", "optixRender": "ok"|"failed", "error"}`.

- [ ] **Step 1:** Write `requirements-windows.txt` with the four pins above.
- [ ] **Step 2:** Write `install_windows.sh`: download the embeddable zip, check SHA-256 (abort on mismatch), unzip to `DIR\python`, append `Lib\site-packages` and `import site` to `python313._pth`, then `uv pip install --python-platform x86_64-pc-windows-msvc --python-version 3.13 --target DIR/python/Lib/site-packages -r requirements-windows.txt` (with `pyluxcore==VERSION` overriding the pin). Paths via `wslpath`.
- [ ] **Step 3:** Write `optix_check.py`: `pyluxcore.Init(log)` with a named `log`, list devices, keep the log line starting `Optix support:`, render a 64 × 64 one-triangle scene with `context.cuda.optix.enable = true`, `accelerator.type = OPTIX`, `opencl.native.threads.count = 0`, 1 spp; print the JSON line.
- [ ] **Step 4:** Run: `render-core/tools/install_windows.sh` then `"$W/python/python.exe" render-core/tools/optix_check.py` (W = install dir via `wslpath`). Expected: JSON with the RTX 3070 Ti listed.
- [ ] **Step 5:** Repeat with `--luxcore 2.11.2 --target %LOCALAPPDATA%\Sunroom\optix-2.11.2`.
- [ ] **Step 6:** Record both results in `docs/phase1-log.md` (M0 section). **Checkpoint:** if 2.10.1's `optixRender` is `failed` and 2.11.2's is `ok`, stop and ask Suhayb whether to switch the pin; otherwise continue with 2.10.1 and record why.
- [ ] **Step 7:** Update `CLAUDE.md`: layout `render-core/  Python renderer / cloud worker (pyluxcore, OIDN)  [licence TBD]`; Commands rows “Install renderer on Windows” and “Renderer tests”. Add `docs/decisions.md` rows: renderer in Python (Suhayb, 16 Nov); Claude runs Windows-side tests from WSL (amends the 16 Nov row); daylight pulled into Phase 1; pass bar = review.md wording.
- [ ] **Step 8:** Commit: `git commit -m "Install Windows renderer runtime and check OptiX (M0, AC-04-1)"`.

### Task 2: Package skeleton, config, GLB reader

**Files:**
- Create: `render-core/pyproject.toml`, `render-core/sunroom_render/__init__.py`, `render-core/sunroom_render/config.py`, `render-core/sunroom_render/glb.py`
- Create: `config/tunables.json`; `render-core/tests/fixturegen.py` (test utility), `render-core/tests/test_glb.py`, `render-core/tests/test_config.py`
- Modify: `docs/scene-contract.md` §9 (preset values point to `config/tunables.json`)

**Interfaces:**
- Produces: `config.load_config() -> Config` where `Config(thresholds: dict, tunables: dict)`, read from `sunroom_render/data/` if present, else the repo's `config/`.
- Produces: `glb.read_glb(path: Path, root_node: int) -> Gltf` with
  `Gltf(json: dict, primitives: list[Primitive], images: list[bytes])` and
  `Primitive(positions: ndarray[N,3] float32, normals: ndarray[N,3] | None, uvs: ndarray[N,2] | None, indices: ndarray[M,3] uint32, material: int | None, node: int)`;
  positions and normals in world space of frame C (node transforms composed below the root; the root's own transform is not applied).
- Produces (tests): `fixturegen.make_package(folder: Path, *, glass=True, point_light=True, sun=True, texture=b"png"|b"corrupt"|None, width=64, height=48) -> Path` (returns the JSON path): a 4 × 4 × 2.5 m room with one window opening covered by a glass quad, a floor, a point light at (2, 2, 2.3), contract-valid JSON. Writes a real `.glb` (JSON + BIN chunks).

`config/tunables.json`:
```json
{"lightUnits": {"kPoint_W": 240, "aRef_m2": 0.05007, "kCeilingFactor": 0.04101, "luminousEfficacy_lm_per_W": 13.3},
 "roughnessFloor": 0.05,
 "presets": {"draft":    {"haltSamples": 16,  "haltTime_s": 30,  "maxPathDepth": 8},
             "standard": {"haltSamples": 64,  "haltTime_s": 120, "maxPathDepth": 12},
             "high":     {"haltSamples": 128, "haltTime_s": 600, "maxPathDepth": 16}}}
```

- [ ] **Step 1:** Write `tests/test_glb.py::test_reads_fixture_in_contract_frame`: fixture room → the floor primitive's positions have Z = 0 (±1e-6) and X, Y spanning 0..4; the total triangle count equals `fixturegen.TRIANGLES` (a constant the fixture module defines from what it writes); and `test_root_rotation_not_applied`: the fixture's root rotation is `[-0.70710678, 0, 0, 0.70710678]`, yet ceiling vertices have Z = 2.5 (±1e-6).
- [ ] **Step 2:** Write `tests/test_config.py::test_tunables_and_thresholds_load`: `load_config().thresholds["TH-04"]["value"]` equals the value in `config/thresholds.json` read independently; presets have keys `draft`, `standard`, `high`.
- [ ] **Step 3:** Run `cd render-core && uv venv --python 3.13 .venv && uv pip install -e '.[test]' && .venv/bin/pytest -q`. Expected: failures (modules missing).
- [ ] **Step 4:** Implement `pyproject.toml` (name `sunroom-render`, version `0.1.0`, deps = pins, extra `test = ["pytest"]`), `config.py`, `glb.py` (parse the 12-byte header and the JSON and BIN chunks; read accessors with numpy `frombuffer` by component type and `byteStride`; images from `bufferView`), `fixturegen.py`, `config/tunables.json`.
- [ ] **Step 5:** Run `.venv/bin/pytest -q`. Expected: all pass.
- [ ] **Step 6:** Commit: `git commit -m "Add renderer package, config and GLB reader (UC-10, AC-10-2)"`.

### Task 3: Contract loader and material mapping

**Files:**
- Create: `render-core/sunroom_render/contract.py`, `render-core/sunroom_render/materials.py`, `render-core/sunroom_render/data/sh3d_render.schema.json` (copy of `schema/`)
- Test: `render-core/tests/test_contract.py`, `render-core/tests/test_materials.py`

**Interfaces:**
- Consumes: `read_glb`, `Config` (Task 2).
- Produces: `contract.load_package(json_path: Path) -> Package` where `Package(render: dict, gltf: Gltf, folder: Path)`; raises `ContractError(code: str, message: str)` with `code` `"bad-scene"`.
- Produces: `materials.material_props(name: str, mat: dict, texture_files: dict[int, Path], tunables: dict) -> dict[str, object]` (flat LuxCore property names → values, including any `scene.textures.*`).

- [ ] **Step 1:** `test_contract.py`: `test_valid_fixture_loads`; `test_schema_copy_matches_repo` (bytes equal to `schema/sh3d_render.schema.json`); `test_hash_mismatch_is_bad_scene` (flip one byte of the `.glb` → `ContractError.code == "bad-scene"`); `test_schema_violation_is_bad_scene` (`units.length = "cm"`).
- [ ] **Step 2:** `test_materials.py`, one test per contract §5 row, asserting the LuxCore type and key values:
  - mirror (`extras.sh3d.kind = "mirror"`) → `type == "mirror"`, `kr == baseColor[:3]`
  - transmission without volume → `type == "archglass"`, `kt == baseColor[:3]`, `interiorior == KHR_materials_ior.ior`
  - roughness 1, no texture → `type == "matte"`, `kd == baseColor[:3]`
  - roughness 0.29 → `type == "glossy2"`, `uroughness == vroughness == 0.29 ** 2` (±1e-6), `ks == [0.04, 0.04, 0.04]`
  - roughness 0.01 → `uroughness == roughnessFloor ** 2`
  - texture + `alphaMode BLEND`, `baseColorFactor[3] = 0.6` → `kd` names an `imagemap` texture with `gamma == 2.2`; `transparency` names an alpha texture scaled by 0.6
  - `KHR_materials_unlit` → `type == "matte"` (Phase 1)
- [ ] **Step 3:** Run `.venv/bin/pytest -q tests/test_contract.py tests/test_materials.py`. Expected: FAIL (missing modules).
- [ ] **Step 4:** Implement `contract.py` (jsonschema Draft 2020-12 on the bundled schema; SHA-256 of the `.glb` named in `gltf.uri`; `read_glb(..., root_node=render["gltf"]["rootNode"])`) and `materials.py` (rules in the order of contract §5; alpha via an `imagemap` with `channel = "alpha"` times a `scale` texture).
- [ ] **Step 5:** Run the same command. Expected: PASS.
- [ ] **Step 6:** Commit: `git commit -m "Load contract packages and map materials (AC-10-1, AC-13-1, AC-15-2)"`.

### Task 4: Scene builder

**Files:**
- Create: `render-core/sunroom_render/scene_loader.py`
- Test: `render-core/tests/test_scene_loader.py`

**Interfaces:**
- Consumes: `Package`, `material_props`, `Config`.
- Produces: `scene_loader.build_scene(pkg: Package, work: Path, config: Config) -> tuple[pyluxcore.Scene, SceneStats]`, `SceneStats(triangles: int, point_lights: int, sun: bool, notes: list[str])`.
- Produces: `scene_loader.camera_fov_deg(horizontal_fov_deg: float, width: int, height: int) -> float` (the FOV LuxCore expects: it applies to the **shorter** image side).
- Produces: `scene_loader.write_ply(path: Path, prim: Primitive) -> None` (binary little-endian; `x y z`, optional `nx ny nz`, optional `u v` with `v = 1 - v_gltf`; faces `uchar`/`uint` lists).

- [ ] **Step 1:** Tests:
  - `test_fov_landscape`: `camera_fov_deg(63.0, 1024, 768)` == `2 * degrees(atan(tan(radians(31.5)) * 768 / 1024))` ±1e-6
  - `test_fov_portrait_and_square`: `camera_fov_deg(63.0, 768, 1024) == 63.0`, `camera_fov_deg(63.0, 512, 512) == 63.0`
  - `test_scene_counts`: fixture → `SceneStats.triangles` equals the fixture count, `point_lights == 1`, `sun is True`
  - `test_point_light_power`: the sphere light's `power` equals `power_W` from the JSON, its `efficency` equals `luminousEfficacy_lm_per_W` from tunables
  - `test_corrupt_texture_is_a_note`: fixture with `texture=b"corrupt"` → builds, `notes` contains `"texture 0 unreadable"`
- [ ] **Step 2:** Run `.venv/bin/pytest -q tests/test_scene_loader.py`. Expected: FAIL.
- [ ] **Step 3:** Implement: one PLY per primitive under `work/lux/`, `scene.shapes.s<i>.type = mesh`, `.ply = path`; objects bind shape and material; textures written as files from `Gltf.images` (validated with Pillow; unreadable → note, material falls back to base colour); point lights → `type = sphere`, `position`, `radius = radius_m`, `color`, `power = power_W`, `efficency`; sun and `sky2` from `environment.sun` when `enabled`, `turbidity`, `dir = direction`; camera `perspective` from `camera.position`, `forward`, `up`, `fieldofview = camera_fov_deg(...)`.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5:** Commit: `git commit -m "Build LuxCore scenes from contract packages (UC-05, AC-05-1, AC-11-1)"`.

### Task 5: Devices and render engine (M1)

**Files:**
- Create: `render-core/sunroom_render/devices.py`, `render-core/sunroom_render/engine.py`, `render-core/sunroom_render/__main__.py` (CLI part)
- Test: `render-core/tests/test_engine.py`

**Interfaces:**
- Produces: `devices.probe() -> Probe`, `Probe(luxcore: str, devices: list[DeviceInfo], optix: bool, notes: list[str])`, `DeviceInfo(name: str, type: str, vram_mb: int, driver: str | None)`; `optix` is true when the init log has a line starting `Optix support:` without `not available`; `driver` from `nvidia-smi --query-gpu=driver_version`.
- Produces: `engine.RenderRequest(package: Path, device: str = "auto", preset: str | None = None, denoise: bool = True)` and `engine.RenderJob(req, emit: Callable[[dict], None], config: Config, probe: Probe)` with `run() -> dict` (blocks; emits `status` and `frame` dicts; returns the `done` dict of protocol §6.3 plus `notes`) and thread-safe `stop() -> None`.
- Produces: CLI `python -m sunroom_render render JSON [--device auto|gpu|cpu] [--preset NAME] [--no-denoise]` printing each event as a JSON line.
- Produces (event shapes, used verbatim by Task 6 and Plan 3):
  - `{"type": "status", "phase": "loading"|"preparing-gpu"|"rendering", "elapsed_s": float}`
  - `{"type": "frame", "image": str, "seq": int, "samples": int, "target": int, "progress": int, "elapsed_s": float}`
  - `{"type": "done", "images": {"png": str, "exr": str}, "stopped": bool, "device": "gpu"|"cpu", "deviceName": str, "samples": int, "times": {"load_s": float, "firstSample_s": float, "render_s": float, "denoise_s": float}, "vramPeakMB": int|None, "notes": [str]}`
  - `{"type": "error", "code": str, "message": str}`

Engine rules: device `auto` = first `CUDA_GPU` else CPU (note the reason); halts from `SH3D_render.quality` unless `preset` overrides from tunables; image pipeline 0 = `INTEL_OIDN` (when denoising), `TONEMAP_AUTOLINEAR`, `GAMMA_CORRECTION 2.2` for the final image; pipeline 1 = same without OIDN for previews; a preview is written to `preview.png` (temp file + atomic replace) and announced at least every TH-04 once samples exist; `status` `preparing-gpu` while no pass has finished on a GPU; final files `final.png`, `final.exr`; LuxCore errors containing `out of memory` → error code `out-of-memory`; after `run()` the session, config and scene are released.

- [ ] **Step 1:** Tests (CPU, tiny fixtures; GPU test marked `@pytest.mark.gpu`, skipped without a CUDA device):
  - `test_render_produces_final_image`: `done["stopped"] is False`, `final.png` exists with the JSON's width × height, `done["samples"] >= 1`
  - `test_frames_arrive_within_th04`: with `haltTime_s` high and denoise off, gaps between consecutive `frame` events ≤ TH-04 + 0.5 s
  - `test_stop_within_th05`: `stop()` 2 s into a long render → `run()` returns within TH-05 s, `stopped is True`, `preview.png` exists
  - `test_night_without_lights_is_black_not_error`: fixture with `point_light=False, sun=False` → `done` returned, mean pixel < 0.01
  - `test_portrait_dimensions`: fixture with `width=48, height=64` → `final.png` is 48 wide and 64 high (framing is covered by Task 4's FOV tests; on-screen alignment is AC-05-2 in Plan 3)
  - `test_job_folder_with_spaces_and_unicode`: fixture under `jöb Ω 1` renders
  - `test_gpu_render` (gpu): `done["device"] == "gpu"`
- [ ] **Step 2:** Run `.venv/bin/pytest -q tests/test_engine.py`. Expected: FAIL.
- [ ] **Step 3:** Implement `devices.py`, `engine.py`, CLI.
- [ ] **Step 4:** Run `.venv/bin/pytest -q`. Expected: PASS (gpu test runs in WSL: CUDA is available there).
- [ ] **Step 5:** Commit: `git commit -m "Render jobs with frames, stop and guided OIDN (M1, AC-06-1, AC-07-1)"`.

### Task 6: Protocol loop

**Files:**
- Create: `render-core/sunroom_render/protocol.py`; Modify: `render-core/sunroom_render/__main__.py` (no arguments → protocol mode)
- Test: `render-core/tests/test_protocol.py`

**Interfaces:**
- Consumes: `probe`, `RenderJob`, `load_config`.
- Produces: `protocol.serve(stdin: TextIO, stdout: TextIO) -> int`. Messages exactly as design §6.3. `hello` = `{"type": "hello", "protocol": 1, "renderer": "0.1.0", "luxcore": ..., "devices": [{"name", "type", "vramMB", "driver"}], "optix": bool, "notes": []}`. `render` fields: `job` (folder), `scene` (JSON file name), `device`, `preset`, `denoise`. Error codes: `out-of-memory`, `no-device`, `bad-scene`, `busy`, `bad-message`, `internal`. A job runs on a worker thread; stdout writes are serialised by one lock and flushed per line.

- [ ] **Step 1:** Tests spawn `python -m sunroom_render` as a subprocess:
  - `test_hello_first_within_th02`: first line is `hello` within TH-02 s, `protocol == 1`
  - `test_render_then_done`: `render` of a CPU fixture → `status`, ≥1 `frame`, then `done`
  - `test_render_while_busy`: second `render` → `{"type": "error", "code": "busy"}`; first job still ends with `done`
  - `test_stop_when_idle_is_ignored` and `test_garbage_line`: `stop` with no job → no output; `not json` → `error bad-message`; a later `render` still works
  - `test_bye_exits_zero`: `bye` → process exit code 0 within 2 s
- [ ] **Step 2:** Run `.venv/bin/pytest -q tests/test_protocol.py`. Expected: FAIL.
- [ ] **Step 3:** Implement `protocol.py` and the no-argument entry point.
- [ ] **Step 4:** Run `.venv/bin/pytest -q`. Expected: PASS.
- [ ] **Step 5:** Commit: `git commit -m "Serve protocol v1 over stdin/stdout (AC-04-1, AC-07-1, AC-09-1)"`.

### Task 7: Windows install of the renderer and GPU tests on Windows

**Files:**
- Modify: `render-core/tools/install_windows.sh` (also copies `sunroom_render/` and `config/*.json` into `sunroom_render/data/`, writes `sunroom-render.cmd`)
- Create: `render-core/tools/win_e2e.py` (run from WSL against the Windows renderer)
- Modify: `docs/phase1-log.md` (M1 results)

**Interfaces:**
- Produces: `%LOCALAPPDATA%\Sunroom\renderer\sunroom-render.cmd` = `@"%~dp0python\python.exe" -X utf8 -m sunroom_render %*` (the plugin's default path, design §6.1).
- Produces: `win_e2e.py` runs the Windows renderer through WSL interop with Windows paths and reports JSON: hello time, first-frame time, frame gaps, stop latency, VRAM idle before, peak, and 3 s after `stop` (via `nvidia-smi.exe`).

- [ ] **Step 1:** Extend the install script; run it. Expected: `sunroom-render.cmd` exists; `cmd.exe /c "%LOCALAPPDATA%\Sunroom\renderer\sunroom-render.cmd" render <fixture>` prints `done` with `device == "gpu"`.
- [ ] **Step 2:** Write `win_e2e.py`; run it on a fixture placed under a Windows job folder named `jöb Ω 1`. Expected: hello ≤ TH-02, frame gaps ≤ TH-04, stop ≤ TH-05, VRAM 3 s after stop ≤ idle-before + 300 MB (the CUDA context stays; AC-07-1 as reworded).
- [ ] **Step 3:** Record the numbers, OptiX state and LuxCore version in `docs/phase1-log.md` (M1 section).
- [ ] **Step 4:** Commit: `git commit -m "Install renderer on Windows and check GPU timings (M1, AC-04-1, AC-06-1, AC-07-1)"`.
