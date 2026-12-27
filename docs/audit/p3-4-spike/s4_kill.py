"""P3-4 spike S4: is it safe to kill a cold kernel compile? Runs in WSL from the repo root:

    render-core/.venv/bin/python docs/audit/p3-4-spike/s4_kill.py --platform windows|linux [--report FILE] [--work DIR]

Windows renders with the installed renderer's CLI, Linux with render-core/.venv; the test fixture at Draft on the GPU.
Every cold run starts with new, empty caches: LuxCore's (Windows TEMP/TMP, Linux HOME), OptiX's (OPTIX_CACHE_PATH) and
the CUDA driver's (CUDA_CACHE_PATH).

  cold   one full cold run: its start_s sets the kill times, its image is the reference
  kills  a cold run killed (Windows: taskkill /T /F on its python.exe; Linux: SIGKILL) 5 s, 50 % and 90 % of the cold
         start_s after `preparing-gpu`; then a next run on the same caches, then one more
  s4c    two cold runs started at once on one empty cache, then one more

The next run's outcome: compiled-again-and-done (preparing-gpu), warm-and-done, nvidia-recompiled-and-done (no
preparing-gpu, a long start_s, LuxCore's cache files untouched: NVIDIA's cache was not written; acceptable),
false-warm (no preparing-gpu, a long start_s and LuxCore's cache files written again), crash, black or wrong-image.
The user's caches are listed before and after and must be unchanged. The trial folders are deleted. Exit 1 when a
trial's outcome is not acceptable, the run after it is not warm, or a user cache changed.
"""
import argparse
import json
import os
import shutil
import signal
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from s3_filler import (REPO, Render, cache_files, empty_cache, fixture, good, listings, log, m3,  # noqa: E402
                       wait_for_gpu, windows_render, windows_setup)

LIMIT_S = 900
MEAN_TOLERANCE = 0.05  # a next run's mean pixel within this share of the cold run's image
LONG_START = 0.25  # a start_s over this share of the cold one is "close to a cold one"; warm starts are under 1 s
ACCEPTABLE = ("compiled-again-and-done", "warm-and-done", "nvidia-recompiled-and-done")


class Windows:
    name = "windows"

    def __init__(self, work: Path | None):
        self.setup = windows_setup()
        self.root = self.setup["spike"] / "s4"
        self.user_caches = self.setup["userCaches"]

    def new_cache(self, cache: Path):
        empty_cache(cache)

    def luxcore(self, cache: Path) -> Path:
        return cache / "temp" / "luxcorerender.org"

    def render(self, scene: Path, cache: Path) -> Render:
        return windows_render(self.setup, scene, cache)

    def pids(self, scene: Path) -> list[str]:
        marker = m3().windows_path(scene).replace("'", "''")
        return m3().powershell("Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object { "
                               "$_.CommandLine -and $_.CommandLine.Contains('%s') } | ForEach-Object { $_.ProcessId }"
                               % marker).split()

    def killer(self, scene: Path, render: Render):
        pids = self.pids(scene)  # looked up ahead, so the kill itself comes on time
        if not pids:
            raise SystemExit("no python.exe found for the render")

        def kill():
            import subprocess
            for pid in pids:
                subprocess.run(["taskkill.exe", "/T", "/F", "/PID", pid], capture_output=True, cwd="/mnt/c")
        return kill

    def stop_all(self, scene: Path, render: Render):
        m3().kill_windows_processes(m3().windows_path(scene))
        render.process.kill()

    def alive(self, scene: Path, render: Render) -> bool:
        return bool(self.pids(scene))


class Linux:
    name = "linux"

    def __init__(self, work: Path | None):
        self.root = Path(tempfile.mkdtemp(prefix="s4-linux-", dir=work))
        home = Path.home()
        self.user_caches = {"luxcore": home / ".config" / "luxcorerender.org", "cuda": home / ".nv"}
        self.user_caches |= {f"optix {p}": p for p in Path("/var/tmp").glob("OptixCache*")}

    def new_cache(self, cache: Path):
        empty_cache(cache)
        (cache / "home").mkdir()

    def luxcore(self, cache: Path) -> Path:
        return cache / "home" / ".config" / "luxcorerender.org"

    def render(self, scene: Path, cache: Path) -> Render:
        env = {key: value for key, value in os.environ.items() if key not in ("XDG_CONFIG_HOME", "XDG_CACHE_HOME")}
        env |= {"HOME": str(cache / "home"), "OPTIX_CACHE_PATH": str(cache / "optix"),
                "CUDA_CACHE_PATH": str(cache / "cuda")}
        return Render([str(REPO / "render-core" / ".venv" / "bin" / "python"), "-m", "sunroom_render", "render",
                       str(scene), "--device", "gpu", "--preset", "draft"], env, scene.parent, cwd=str(scene.parent))

    def killer(self, scene: Path, render: Render):
        return lambda: os.killpg(render.process.pid, signal.SIGKILL)

    def stop_all(self, scene: Path, render: Render):
        os.killpg(render.process.pid, signal.SIGKILL)

    def alive(self, scene: Path, render: Render) -> bool:
        return render.process.poll() is None


def finish(platform, scene: Path, render: Render) -> dict:
    return render.result(LIMIT_S, lambda: platform.stop_all(scene, render))


def full_render(platform, scene: Path, cache: Path) -> dict:
    wait_for_gpu()
    return finish(platform, scene, platform.render(scene, cache))


def stamps(folder: Path) -> dict:
    return m3().listing(folder) or {}


def classify(platform, scene: Path, cache: Path, cold: dict) -> dict:
    """The next run on `cache`, with its outcome."""
    before = stamps(platform.luxcore(cache))
    run = full_render(platform, scene, cache)
    after = stamps(platform.luxcore(cache))
    run["luxcoreWritten"] = sorted(name for name, stamp in after.items() if before.get(name) != stamp)
    if run["status"] != "done" or run["exitCode"] != 0:
        outcome = "crash"
    elif not good(run):
        outcome = "black" if not run.get("pngMax") else "crash"
    elif abs(run["pngMean"] - cold["pngMean"]) > MEAN_TOLERANCE * cold["pngMean"]:
        outcome = "wrong-image"
    elif run["preparingGpu"]:
        outcome = "compiled-again-and-done"
    elif run["start_s"] <= LONG_START * cold["start_s"]:
        outcome = "warm-and-done"
    else:
        outcome = "false-warm" if run["luxcoreWritten"] else "nvidia-recompiled-and-done"
    run["outcome"] = outcome
    return run


def is_warm(run: dict, cold: dict) -> bool:
    return run["outcome"] == "warm-and-done"


def job(platform, name: str, source: Path) -> Path:
    folder = platform.root / name
    shutil.copytree(source.parent, folder)
    return folder / source.name


def kill_trial(platform, source: Path, label: str, after_s: float, cold: dict) -> tuple[dict, list[str]]:
    scene = job(platform, f"{label}-job", source)
    cache = platform.root / f"{label}-cache"
    platform.new_cache(cache)
    wait_for_gpu()
    render = platform.render(scene, cache)
    try:
        compiling_at = render.wait_phase("preparing-gpu", 120)
        if compiling_at is None:
            platform.stop_all(scene, render)
            return {"error": "no preparing-gpu"}, [f"{label}: the cold run sent no preparing-gpu"]
        kill = platform.killer(scene, render)
        time.sleep(max(0.0, compiling_at + after_s - (time.monotonic() - render.started)))
        finished_first = any(e.get("type") in ("done", "error") for _, e in render.events)
        killed_at = round(time.monotonic() - render.started - compiling_at, 2)
        kill()
        killed = render.result(60, lambda: platform.stop_all(scene, render))
    except BaseException:
        platform.stop_all(scene, render)
        raise
    trial = {"killAfter_s": round(after_s, 1), "killedAt_s": killed_at, "killedStatus": killed["status"],
             "leftAfterKill": cache_files_of(platform, cache)}
    time.sleep(2)
    if finished_first or killed["status"] == "done" or platform.alive(scene, render):
        return trial, [f"{label}: the kill did not end the compile"]
    trial["next"] = classify(platform, scene, cache, cold)
    trial["then"] = classify(platform, scene, cache, cold)
    log(f"{label}: killed at {killed_at} s; next {trial['next']['outcome']} ({trial['next'].get('start_s')} s), "
        f"then {trial['then']['outcome']}")
    failures = []
    if trial["next"]["outcome"] not in ACCEPTABLE:
        failures.append(f"{label}: next run {trial['next']['outcome']}")
    if not is_warm(trial["then"], cold):
        failures.append(f"{label}: the run after it was {trial['then']['outcome']}")
    return trial, failures


def cache_files_of(platform, cache: Path) -> dict:
    return {"luxcore": {name: stamp[0] for name, stamp in stamps(platform.luxcore(cache)).items()},
            "caches": cache_files(cache)}


def both_at_once(platform, source: Path, cold: dict) -> tuple[dict, list[str]]:
    scenes = [job(platform, f"s4c-job{n}", source) for n in (1, 2)]
    cache = platform.root / "s4c-cache"
    platform.new_cache(cache)
    wait_for_gpu()
    renders = [platform.render(scene, cache) for scene in scenes]
    runs = [finish(platform, scene, render) for scene, render in zip(scenes, renders)]
    trial = {"runs": runs, "then": classify(platform, scenes[0], cache, cold)}
    failures = [f"s4c: run {n} {run['status']}" for n, run in enumerate(runs, 1)
                if not good(run) or run["exitCode"] != 0
                or abs(run["pngMean"] - cold["pngMean"]) > MEAN_TOLERANCE * cold["pngMean"]]
    if not is_warm(trial["then"], cold):
        failures.append(f"s4c: the next run was {trial['then']['outcome']}")
    log(f"s4c: {[r['status'] for r in runs]}, then {trial['then']['outcome']}")
    return trial, failures


def main() -> int:
    parser = argparse.ArgumentParser(description="P3-4 spike S4")
    parser.add_argument("--platform", required=True, choices=("windows", "linux"))
    parser.add_argument("--report", default="s4-report.json")
    parser.add_argument("--work", help="Linux: the folder under which the trial folder is made")
    parser.add_argument("--trials", default="early,mid,late,s4c", help="which to run; the cold run is always made")
    args = parser.parse_args()
    report_file = Path(args.report).resolve()
    report_file.parent.mkdir(parents=True, exist_ok=True)
    platform = (Windows if args.platform == "windows" else Linux)(args.work and Path(args.work))
    before = listings(platform.user_caches)
    shutil.rmtree(platform.root, ignore_errors=True)
    platform.root.mkdir(parents=True)
    report = {"platform": platform.name, "gpuBefore": wait_for_gpu(), "trials": {}}
    failures = []

    def save():
        report["failures"] = failures
        report_file.write_text(json.dumps(report, indent=1), encoding="utf-8")

    try:
        source = fixture(platform.root / "fixture")
        cache = platform.root / "cold-cache"
        platform.new_cache(cache)
        cold = full_render(platform, job(platform, "cold-job", source), cache)
        report["cold"] = cold
        save()
        if not (good(cold) and cold["preparingGpu"] and cold["exitCode"] == 0):
            failures.append("the cold run was not a good cold GPU render")
        else:
            log(f"cold: start_s {cold['start_s']} s")
            times = {"early": 5.0, "mid": 0.5 * cold["start_s"], "late": 0.9 * cold["start_s"]}
            wanted = args.trials.split(",")
            for label, after_s in times.items():
                if label not in wanted:
                    continue
                report["trials"][label], found = kill_trial(platform, source, label, after_s, cold)
                failures += found
                save()
            if "s4c" in wanted:
                report["s4c"], found = both_at_once(platform, source, cold)
                failures += found
            save()
    finally:
        shutil.rmtree(platform.root, ignore_errors=True)
    after = listings(platform.user_caches)
    report["userCachesUnchanged"] = {name: before[name] == after[name] for name in before}
    if not all(report["userCachesUnchanged"].values()):
        failures.append("a user cache changed")
    report["deleted"] = not platform.root.exists()
    save()
    print(json.dumps(report, indent=1))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
