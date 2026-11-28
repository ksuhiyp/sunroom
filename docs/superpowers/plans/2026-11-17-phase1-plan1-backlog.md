> **Frozen 27 Nov 2026.** Open items moved to `docs/backlog.html` (each item's `source` names the file and section it was first found in); this file is history and is not edited.

# Phase 1 Plan 1 (renderer): deferred items and carries

Extracted from the execution ledger when Plan 1 finished (branch phase1-renderer), so findings that
were deliberately deferred survive the scratch workspace. Protocol facts for the plugin are in
`docs/protocol-v1.md`; measurements in `docs/phase1-log.md`; decisions in `docs/decisions.md`.

## Carries to later plans

- ~~Note for Plan 2: Khronos gltf-validator install via `npm install` was refused by the permission classifier; AC-10-1 needs it — plan an approved way (npx or user-approved install).~~ **Closed 17 Nov 2026 (Plan 2):** approved with the plan; `gltf-validator` 2.0.0-dev.3.10 is installed project-local with `npm ci --prefix plugin/tools/gltf-validator` (lockfile committed, ruling R9) and run by `plugin/tools/validate_package.py`; M2 validated the four golden exports with it (`docs/phase1-log.md`).
- Carry to Phase 2 (contract §7 fields not applied in Phase 1): sun.gain, sun.tint, sky.groundAlbedo; fisheye/spherical/DOF lenses (design says rendered as pinhole in Phase 1).
- ~~Carry to Plan 3: bye/EOF waits for the running job without a timeout (uninterruptible cold-kernel compile inside Start()) — the Java client kills the process after its own timeout (same as R16b).~~ **Closed 17 Nov 2026 (Plan 3):** `RendererClient.close()` sends `bye` and kills the process if it has not exited within TH-05 (plan ruling “Process”, `docs/decisions.md` Plan 3); `RendererClientTest.closeKillsARendererThatIgnoresByeAfterTH05`; on Windows the process is gone 0.46–0.49 s after `close()` mid-render (`docs/phase1-log.md` M3).
- ~~Carry to Plan 3: spec §6.3 "preset or halts" — protocol accepts `preset` only; halts come from the JSON quality block.~~ **Closed 17 Nov 2026 (Plan 3):** `RenderRequest` sends `preset` only (Task 1); a custom samples setting stays out of Phase 1 (Phase 3, UC-21; plan “Dialog defaults”).
- ~~Carry to Plan 3: LuxCore kernel cache lives in %TEMP% (a Temp clean-up makes the next render cold, ~2 min, uninterruptible) — client shows preparing-gpu and kills/restarts on late stop; sunroom-render.cmd leaves cmd.exe as python.exe's parent — send bye or kill the process tree (or launch python.exe directly); VRAM readings are whole-GPU.~~ **Closed 17 Nov 2026 (Plan 3):** the client starts `python.exe -X utf8 -m sunroom_render` directly, so `destroyForcibly()` ends the renderer (plan ruling “Process”); GPU Photo shows “Preparing GPU… m:ss” (`GpuPhotoControllerTest.AC_04_3_preparingGpuShowsElapsed`) and kills the renderer when `done` does not follow `stop` within TH-05; `m3_check.py --cold` times a true first run (R-T7c's empty caches; 126.9 s to the first frame in the run after the R-T7d fix, TH-03 600 s); VRAM stays whole-GPU in every report (`docs/protocol-v1.md` §8, §9).
- Note for Phase 2/3: pre-warm covered only the fixture's features (matte, glass, textures, point light, sun/sky, presets, denoise); mesh lights/mirrors not pre-warmed. Consider a persistent kernel-cache location (Phase 3 installer).

## Final-review triage (what goes where)

- Final triage: dropped (resolved/wrong) — T3 Minor 5 (docstring now present), T4 out-of-range material index (engine maps build errors to bad-scene), T4 cosmetic RED line, T6 \r\n test (win_e2e noCR covers it), T7 one-sided vramReturns (one-sided is correct). Plan 3 — VRAM read at TH-05 in win_e2e, OOM flag preferred over internal, OSError→internal, OOM log scan, MemoryError→bad-scene, worker send catch-all, win_e2e stranded python.exe, lens/imagePipeline/mesh/area notes, non-ASCII %TEMP% kernel-cache check, lux/ cleanup policy, renderer.log job summary, AC tags on engine tests, test helper duplication. Everything else stays deferred/parked as listed. **17 Nov 2026 (Plan 3):** closed by Task 3 (`7ccc184`): OSError→internal, the worker's send catch-all, the lens / imagePipeline / mesh and area notes (`docs/protocol-v1.md` §3.4, §4); still open: VRAM read at TH-05 in win_e2e, OOM flag preferred over internal, OOM log scan, MemoryError→bad-scene, win_e2e stranded python.exe, non-ASCII %TEMP% kernel-cache check, lux/ cleanup policy, renderer.log job summary, AC tags on engine tests, test helper duplication.

## Deferred minor findings (per task)

- Task 3: minor (deferred): R8 tests assert only the code, not text="cannot be read" (Minor 1)
- Task 3: minor (deferred): NORMAL float/normalized guard untested; POSITION/NORMAL normalized untested (Minor 4)
- Task 3: minor (deferred): material_props docstring should state name must be LuxCore-safe/unique and derived texture names (Minor 5) — carried to Task 4 dispatch anyway
- Task 3: minor (deferred): DEFAULT_IOR 1.5 (glTF default) vs TH-12 1.55 — comment should name the distinction (Minor 6)
- Task 3: minor (deferred): singular-node test uses private glb._split_chunks and fixture node order (Minor 7)
- Task 3: minor (deferred): .glb read twice (hash, parse) (Minor 8)
- Task 3: minor (deferred): test asserting JSON-plain props allows ints/bools/None (Minor 9)
- Task 3: minor (deferred): broad `except Exception` around open/hash and read_glb also labels a genuine glb.py bug or MemoryError as bad-scene (cause kept via `from error` and type name) — re-review Minor
- Task 4: minor (deferred): R9 texture→image indirection not pinned by a test (fixture has texture 0 = image 0)
- Task 4: minor (deferred): out-of-range/missing material index raises raw IndexError from build_scene (should be bad-scene); Task 5 engine maps unexpected errors anyway
- ~~Task 4: minor (deferred): fisheye/spherical/dof silently rendered as pinhole — add a note in done.notes (Phase 2 does lenses)~~ **Closed 17 Nov 2026 (Plan 3, Task 3):** the note `<lens> lens rendered as pinhole (Phase 1)`.
- Task 4: minor (deferred): _image_suffix catches every exception; huge images (Pillow DecompressionBombError) reported unreadable
- Task 4: minor (deferred): test polish (Windows-unsafe path join, lights_of_type helper, default-material binding not asserted, nested helper, long signature)
- Task 4: minor (deferred): RED evidence line in report predates the second parametrisation (cosmetic)
- Task 5: minor (deferred): preview cadence uses all-time maxima of slowest/cost and double-counts the poll — one spike makes every later poll write a PNG (decaying max)
- Task 5: minor (deferred): out-of-memory log scan matches any line incl. echoed paths; log→JobError path untested
- ~~Task 5: minor (deferred): every build_scene exception → bad-scene, incl. OSError (disk full/AV lock) — map OSError to internal~~ **Closed 17 Nov 2026 (Plan 3, Task 3):** an `OSError` that is not out-of-memory is `internal`.
- Task 5: minor (deferred): tests — denoise_s>0 holds without OIDN; no property-level test of native threads=0 / OptiX keys only when probe.optix / ALBEDO+NORMAL outputs; VRAM release tested only on success path; nvidia-smi failure → TypeError in test
- ~~Task 5: minor (deferred): imagePipeline tonemap/exposure ignored without a note~~ **Closed 17 Nov 2026 (Plan 3, Task 3):** the note `image pipeline settings are not applied in Phase 1`.
- Task 5: minor (deferred): dict→Properties loop written three times (engine, devices, scene_loader)
- Task 5: minor (deferred): test_scene_loader hard-codes expected UVs instead of deriving
- Task 5: minor (deferred): EXR test would not catch writing from the tonemapped pipeline instead of LINEAR (assert values > 1.0)
- Task 5: minor (deferred): stop checks after build_scene and before Start() have no direct test (both early-stop tests hit the first check)
- Task 5: minor (deferred): "stopped: not denoised" note also added when --no-denoise was requested (matches R17 wording)
- ~~Task 6: minor (deferred): worker catches only OSError around send(result) — a non-JSON-serialisable result kills the worker silently (catch Exception → error internal)~~ **Closed 17 Nov 2026 (Plan 3, Task 3):** an unsendable result becomes `error internal` and the slot is free.
- ~~Task 6: minor (deferred): no regression test for _work's last-resort except → error internal, next render not busy~~ **Closed 17 Nov 2026 (Plan 3, Task 3):** `test_an_unsendable_result_becomes_error_internal_and_the_next_render_is_accepted`.
- Task 6: minor (deferred): `scene` not constrained to a bare file name (Path(scene).name == scene)
- Task 6: minor (deferred): newline test passes for \r\n (assert no \r) — Task 7 checks on Windows
- Task 6: minor (deferred): 18 malformed-message cases each run a full CPU render (~30 s file) — read to first status then bye
- Task 6: minor (deferred): __main__ render emit duplicates protocol._Out.send; engine re-validates device/preset (two copies can drift)
- Task 6: minor (deferred): possible "Exception ignored" stderr noise after BrokenPipeError at shutdown
- Task 7: minor (deferred): win_e2e's finally only kills the WSL-side cmd.exe stub — a stranded Windows python.exe (3600 s halt) could hold the GPU; send stop+bye / close stdin or taskkill /T
- ~~Task 7: minor (deferred): VRAM_RETURN_MB=100 and VRAM_AFTER_STOP_S=3.0 are R5 pass-bar literals not in thresholds.json (workbook gap); win_e2e ignores TH units~~ **Closed 17 Nov 2026 (Plan 3):** `win_e2e.py` reads both from the `checks` block of `config/tunables.json` (ruling R-T7a); the workbook rows are suggested in `docs/requirements/review.md` §6. Still open: win_e2e ignores TH units.
- Task 7: minor (deferred): vramReturns is one-sided (delta <= 100) — use abs()
- Task 7: minor (deferred): sleep(0.2) instead of joining stdout reader threads before the noCR check
- Task 7: minor (deferred): running_from_install silently disables the guard when the CIM query fails; double-mv failure message lacks manual recovery steps
- Task 7: minor (deferred): CLAUDE.md OptiX row reads %LOCALAPPDATA% via cmd.exe (OEM code page) and the CLI row prints a UNC warning
- ~~Task 7: minor (deferred): "sidecar" wording remains in CLAUDE.md Acceptance/Phase plan; thin TH-04 margin (0.8 of 1 s) and the Java ProcessBuilder/.cmd `&` note not in phase1-log~~ **Closed 17 Nov 2026 (Plan 3):** CLAUDE.md says “renderer”; the TH-04 margin is in `docs/phase1-log.md` M3 and `docs/protocol-v1.md` §9; the `.cmd` `&` note no longer applies, because the client starts `python.exe` directly.
- Task 7: minor (deferred): Review Focus 4 (bad message order) not exercised over Windows pipes (covered in WSL)
- Task 7: minor (deferred): polish — PowerShell UTF-8 prefix ×3, measure() too broad, rounding before comparisons, vram_used_mb first GPU only

## Parked

- Parked: Minor 6 (2.11.2 stdout noise, pin is 2.10.1), Minor 7 (diagnostic constants in optix_check.py are not product tunables), Minor 9 (transitive pins: revisit with an installer in Phase 3), Minor 11 polish.
- Parked: Minor 3 (untested reader error paths), 4 (bounds/cycle hardening), 5 (fixture helper duplication, format checking) — input comes from our own exporter; revisit if Plan 2 finds malformed exports. Minor 6 → Task 7 docs (example quality block).
- Final fix wave re-review: F1–F4 ADDRESSED, no new Critical/Important. ~~Parked — Ruling: three protocol-v1.md wording inexactnesses (renderer.log absent on no-device; hello.notes only when the OptiX check raised; vramPeakMB also null when stopped before the session) are doc polish for Plan 3's protocol pass — cost if wrong: a client author misreads an edge case.~~ **Closed 17 Nov 2026 (Plan 3, Task 9):** `docs/protocol-v1.md` §3.1, §3.4 and §7 now say so.
