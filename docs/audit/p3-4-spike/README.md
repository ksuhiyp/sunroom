# P3-4 spike: scripts

Run from the repo root in WSL, with the renderer installed in `%LOCALAPPDATA%\Sunroom\renderer`. One GPU job at a time:
check `nvidia-smi` first. Results: `docs/phase3-log.md`, "P3-4: renderer zips".

Written for renderer 0.13.0. With 0.14.0 or later also set `SUNROOM_KERNEL_CACHE` to a new empty folder, or the scripts
read and write `%LOCALAPPDATA%\Sunroom\cache\luxcore`.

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

## s3_filler.py (S3)

    render-core/.venv/bin/python docs/audit/p3-4-spike/s3_filler.py --report /tmp/p3-4-s3/report.json

Needs the coverage packages (`export_coverage.sh`). `--arms` picks from `i`, `ii` and `iii` (all three by default).
About 8 to 12 minutes an arm. The script makes every cache itself, new and empty, under
`%LOCALAPPDATA%\Sunroom\p3-4-spike\s3\<arm>\filled\` (`temp`, `optix`, `cuda`) and passes them to the fill in-process
and to every render through `WSLENV` as `TEMP`, `TMP`, `OPTIX_CACHE_PATH` and `CUDA_CACHE_PATH`. On 0.13.0 it never renders with
the user's own caches (0.14.0 or later: see the note at the top). It lists them before and after, and deletes its folders. LuxCore's log of each fill lands beside
the report.

Pass (per arm): no first render sends `preparing-gpu`, and each first `firstSample_s` is within 5 s of the second's.

## s4_kill.py (S4)

    render-core/.venv/bin/python docs/audit/p3-4-spike/s4_kill.py --platform windows --report /tmp/p3-4-s4/windows.json
    render-core/.venv/bin/python docs/audit/p3-4-spike/s4_kill.py --platform linux --report /tmp/p3-4-s4/linux.json

Run one at a time, about 16 minutes each. Every cold run gets new, empty folders, made by the script: `TEMP`/`TMP` (on
Linux `HOME`, set to `<folder>/home`), `OPTIX_CACHE_PATH` and `CUDA_CACHE_PATH`. It refuses a folder that holds
something. On Windows they are under `%LOCALAPPDATA%\Sunroom\p3-4-spike\s4\`; on Linux in a new temporary folder
(`--work DIR` picks where). The user's caches are listed before and after and must be unchanged.
`--trials late,s4c` runs only those (the cold run is always made first, to set the kill times).

## s5_linux_runtime.sh (S5)

    docs/audit/p3-4-spike/s5_linux_runtime.sh

About 3 minutes (a cold compile), one GPU job. It makes `HOME` and `OPTIX_CACHE_PATH` new and empty itself, so no cache
of the user's is used, and deletes its folder at the end. `--wsl-lib` adds `LD_LIBRARY_PATH=/usr/lib/wsl/lib` (not
needed on 26 Dec 2026).

## S6 (no script)

    render-core/tools/install_windows.sh --target '%LOCALAPPDATA%\Sunroom test\rendérer Ω' --no-prewarm

Then start that install's `python\python.exe -X utf8 -m sunroom_render render <fixture json> --device gpu --preset draft`
with `TEMP`, `TMP`, `CUDA_CACHE_PATH` and `OPTIX_CACHE_PATH` each set to a new empty folder under
`%LOCALAPPDATA%\Sunroom test\` and named in `WSLENV`. List the user's three caches before and after.
