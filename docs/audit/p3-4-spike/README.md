# P3-4 spike: scripts

Run from the repo root in WSL, with the renderer installed in `%LOCALAPPDATA%\Sunroom\renderer`. One GPU job at a time:
check `nvidia-smi` first. Results: `docs/phase3-log.md`, "P3-4: renderer zips".

## export_coverage.sh

`docs/audit/p3-4-spike/export_coverage.sh` exports the coverage packages (ComparisonWinTest, seven cases) into
`%LOCALAPPDATA%\Sunroom\compare\p3-4-coverage\<id>\` and checks them. Later tasks read them.

The 0.13.0 property dumps were made in the main checkout (renderer code 0.13.0), for each of `example7`, `modern-flat`,
`tiny-flat-35m2`, `alps-hotel` (`C` is the coverage folder's WSL path, `M` the checkout):

    $M/render-core/.venv/bin/python $M/render-core/tools/scene_props.py dump \
        --out $C/props-0.13.0/$id.json --preset standard $C/$id/scene.sh3d_render.json

The dump keys a package by the path it was given, so dump with the same paths when comparing.

## s1_cache_place.py (S1)

Runs in the installed renderer's Python. Run it twice with one `CACHE_DIR`: first cold, then from a process whose own
`TEMP`/`TMP` point at another empty folder. `R` is the install folder (WSL path), `S` is
`%LOCALAPPDATA%\Sunroom\p3-4-spike` (WSL path; delete it afterwards).

    script=$(wslpath -w docs/audit/p3-4-spike/s1_cache_place.py)
    cd /mnt/c
    "$R/python/python.exe" -X utf8 "$script" "$(wslpath -w "$S/cache é Ω 1")" "$(wslpath -w "$S/job1")"
    other=$(wslpath -w "$S/other temp")   # made empty beforehand
    env TEMP="$other" TMP="$other" WSLENV=TEMP:TMP \
        "$R/python/python.exe" -X utf8 "$script" "$(wslpath -w "$S/cache é Ω 1")" "$(wslpath -w "$S/job2")"

Pass: run 1 has `preparing-gpu`, `done` on the GPU with samples, `cacheWritten`; run 2 has no `preparing-gpu` and
`other temp` stays without `luxcorerender.org`.

So that the user's NVIDIA caches are not written, the recorded run also pointed `CUDA_CACHE_PATH` and
`OPTIX_CACHE_PATH` (added to `WSLENV`) at copies of `%APPDATA%\NVIDIA\ComputeCache` and
`%LOCALAPPDATA%\NVIDIA\OptixCache` under `S`. List `%TEMP%\luxcorerender.org` and both NVIDIA caches before and after.

## s2_cold_split.py (S2)

`render-core/.venv/bin/python docs/audit/p3-4-spike/s2_cold_split.py` renders the fixture three times with the installed
CLI (all warm; LuxCore's cache empty; NVIDIA's caches empty) and prints one JSON report. It lists the user's caches before
and after and deletes its own folder. About 3 minutes.
