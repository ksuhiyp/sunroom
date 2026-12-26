"""P3-4 spike S2: where a cold start's time goes on Windows. Runs in WSL:

    render-core/.venv/bin/python docs/audit/p3-4-spike/s2_cold_split.py

Three GPU renders of the test fixture (1024 x 768, Draft) with the installed renderer's CLI, started and timed as
`plugin/tools/m3_check.py --cold` does:

    a  every cache warm (LuxCore's: the user's own %TEMP%; NVIDIA's: a copy of the user's)
    b  LuxCore's cache empty (TEMP/TMP at a new empty folder), NVIDIA's warm (a fresh copy of the user's)
    c  LuxCore's cache warm (the user's own %TEMP%), NVIDIA's empty (OPTIX_CACHE_PATH and CUDA_CACHE_PATH at new folders)

NVIDIA's caches are always given as copies (or empty folders), so the renders cannot write into the user's own. The
user's LuxCore and NVIDIA caches are listed before and after and must be unchanged. Everything is under
%LOCALAPPDATA%\\Sunroom\\p3-4-spike\\s2\\, which is deleted at the end. Prints one JSON report; exit 1 on a problem.
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "plugin" / "tools"))
from m3_check import (COLD_SCENE, RENDER_CORE, RENDER_CORE_PYTHON, listing, log, powershell,  # noqa: E402
                      renderers_running, timed_render, windows_path, wsl_path)

LIMIT_S = 900
NVIDIA_FLAG_S = 10.0  # design section 5.4: over this, a backlog item


def user_caches(temp: Path, roaming: Path, local: Path) -> dict[str, Path]:
    return {"luxcore": temp / "luxcorerender.org", "cuda": roaming / "NVIDIA" / "ComputeCache",
            "optix": local / "NVIDIA" / "OptixCache"}


def main() -> int:
    local_w = powershell("[Console]::Out.Write($env:LOCALAPPDATA)")
    local = wsl_path(local_w)
    caches = user_caches(wsl_path(powershell("[Console]::Out.Write($env:TEMP)")),
                         wsl_path(powershell("[Console]::Out.Write($env:APPDATA)")), local)
    running = renderers_running(local_w)
    if running:
        print(json.dumps({"problems": ["a renderer runs from the install: " + ", ".join(running)]}))
        return 1
    before = {name: listing(folder) for name, folder in caches.items()}

    root = local / "Sunroom" / "p3-4-spike" / "s2"
    shutil.rmtree(root, ignore_errors=True)
    subprocess.run([str(RENDER_CORE_PYTHON), "-c", "import sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); "
                    "import fixturegen; fixturegen.make_package(Path(sys.argv[2]), width=1024, height=768)",
                    str(RENDER_CORE / "tests"), str(root / "job")], check=True, stdin=subprocess.DEVNULL)
    renderer = local_w + "\\Sunroom\\renderer\\sunroom-render.cmd"
    scene = windows_path(root / "job" / COLD_SCENE)
    report = {"runs": {}}
    problems = []
    try:
        for name in ("a", "b", "c"):
            folder = root / name
            variables = {}
            empty = {"a": (), "b": ("TEMP",), "c": ("cuda", "optix")}[name]
            for cache, variable in (("cuda", "CUDA_CACHE_PATH"), ("optix", "OPTIX_CACHE_PATH")):
                if cache in empty:
                    (folder / cache).mkdir(parents=True)
                else:
                    shutil.copytree(caches[cache], folder / cache)
                variables[variable] = windows_path(folder / cache)
            if "TEMP" in empty:
                (folder / "temp").mkdir(parents=True)
                variables["TEMP"] = variables["TMP"] = windows_path(folder / "temp")
            gpu = subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used", "--format=csv,noheader"],
                                 capture_output=True, text=True).stdout.strip()
            log("S2 (%s), GPU before: %s" % (name, gpu))
            run = timed_render(renderer, scene, LIMIT_S, root / "kept" / name, variables)
            times = run.get("times") or {}
            report["runs"][name] = {"status": run["status"], "device": run.get("device"), "samples": run.get("samples"),
                                    "start_s": times.get("start_s"), "firstSample_s": times.get("firstSample_s"),
                                    "load_s": times.get("load_s"), "firstFrame_at_s": run.get("firstFrame_at_s"),
                                    "total_s": run["total_s"], "phases": run["phases"],
                                    "finalPngMax": run.get("finalPngMax"), "gpuBefore": gpu,
                                    "filesAfter": {sub.name: len(listing(sub) or {}) for sub in sorted(folder.iterdir())}}
            if run["status"] != "done" or run.get("device") != "gpu":
                problems.append("run %s ended %s on %s: %s" % (name, run["status"], run.get("device"), run.get("stderr")))
    finally:
        shutil.rmtree(root, ignore_errors=True)
    report["deleted"] = not root.exists()
    after = {name: listing(folder) for name, folder in caches.items()}
    report["userCachesUnchanged"] = {name: before[name] == after[name] for name in caches}
    if not all(report["userCachesUnchanged"].values()):
        problems.append("a user cache changed")
    a, c = (report["runs"].get(n, {}) for n in ("a", "c"))
    if a.get("firstSample_s") is not None and c.get("firstSample_s") is not None:
        report["nvidiaEmptyCost_s"] = round(c["firstSample_s"] - a["firstSample_s"], 2)
        report["backlogItem"] = report["nvidiaEmptyCost_s"] > NVIDIA_FLAG_S
    report["problems"] = problems
    print(json.dumps(report, indent=1))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
