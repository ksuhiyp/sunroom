"""P3-5 spike S5: with LuxCore's kernel cache warm and NVIDIA's caches empty, does a forced KernelCacheFill leave the
next render's first frame within checks.prewarmedFirstFrameGapMax_s of a warm render's?

From the repo root, in WSL:  render-core/.venv/bin/python docs/audit/p3-5-spike/s5_forced_fill.py
It renders on the GPU with the INSTALLED renderer (about 5 minutes; check nvidia-smi first and run nothing else),
in %LOCALAPPDATA%\\Sunroom\\compare\\p3-5-s5\\, which it deletes afterwards. The user's kernel cache is only copied.
The installed renderer and the caches are listed before and after; a change exits 1.
With the argument `fill` it is the step the installed renderer's own python.exe runs on Windows."""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path


def fill():
    from sunroom_render import kernel_cache
    cache = kernel_cache.place()  # before pyluxcore is imported, as `python -m sunroom_render` does
    from sunroom_render import prewarm  # imports pyluxcore
    started = time.monotonic()
    steps = []
    prewarm._fill(lambda step, count: steps.append((step, count)))
    print(json.dumps({"fill_s": round(time.monotonic() - started, 2), "steps": len(steps), "kernelCache": cache.folder}))


def user_listing(sunroom):
    """Every file and folder of the user's renderer and cache: relative path to (size, or None for a folder; mtime)."""
    found = {}
    for name in ("renderer", "cache"):
        root = sunroom / name
        for path in [root, *root.rglob("*")] if root.exists() else []:
            stat = path.stat()
            found[path.relative_to(sunroom).as_posix()] = (None if path.is_dir() else stat.st_size, stat.st_mtime_ns)
    return found


def compare(before, after):
    """Prints CHANGED or UNCHANGED, with each entry that differs; True when unchanged."""
    unchanged = before == after
    print("user's renderer and cache (%d entries before, %d after): %s"
          % (len(before), len(after), "UNCHANGED" if unchanged else "CHANGED"))
    for name in sorted(before.keys() | after.keys()):
        if before.get(name) != after.get(name):
            print("  %s: %s -> %s" % (name, before.get(name), after.get(name)))
    return unchanged


def main():
    repo = Path(__file__).resolve().parents[3]
    sys.path[:0] = [str(repo / "plugin" / "tools"), str(repo / "render-core" / "tests")]
    import fixturegen
    import m3_check

    local = m3_check.powershell("[Console]::Out.Write($env:LOCALAPPDATA)")
    renderer = local + "\\Sunroom\\renderer"
    folder = m3_check.wsl_path(local + "\\Sunroom\\compare\\p3-5-s5")
    warm_cache = m3_check.wsl_path(local + m3_check.SUNROOM_CACHE)
    sunroom = m3_check.wsl_path(local + "\\Sunroom")
    before = user_listing(sunroom)
    gap_max_s = m3_check.read_json(repo / "config" / "tunables.json")["checks"]["prewarmedFirstFrameGapMax_s"]
    shutil.rmtree(folder, ignore_errors=True)  # this spike's own folder
    fixturegen.make_package(folder / "scene", width=1024, height=768)
    scene_json = m3_check.windows_path(folder / "scene" / m3_check.COLD_SCENE)
    shutil.copyfile(Path(__file__), folder / "s5.py")
    report = {"nvidiaSmi": m3_check.powershell(
        "nvidia-smi.exe --query-gpu=name,driver_version,memory.used --format=csv,noheader")}

    def variables(arm, nvidia_new):
        """A copy of the warm LuxCore cache for the arm, and new empty NVIDIA caches when asked."""
        shutil.copytree(warm_cache, folder / arm / "luxcore")
        result = {"SUNROOM_KERNEL_CACHE": m3_check.windows_path(folder / arm / "luxcore")}
        if nvidia_new:
            for name, sub in (("OPTIX_CACHE_PATH", "optix"), ("CUDA_CACHE_PATH", "cuda")):
                (folder / arm / sub).mkdir()
                result[name] = m3_check.windows_path(folder / arm / sub)
        return result

    def files(arm):
        return {sub: sum(1 for p in (folder / arm / sub).rglob("*") if p.is_file()) for sub in ("luxcore", "optix", "cuda")}

    def render(key, values):
        result = m3_check.timed_render(renderer + "\\sunroom-render.cmd", scene_json, 600, folder / "kept" / key, values)
        report[key] = {k: result.get(k) for k in ("status", "device", "phases", "firstFrame_at_s", "total_s", "samples")}
        print(key, json.dumps(report[key]), flush=True)

    try:
        a = variables("a", nvidia_new=False)
        render("a_first", a)
        render("a", a)
        b = variables("b", nvidia_new=True)
        report["b_filesBefore"] = files("b")
        ran = subprocess.run(
            [str(m3_check.wsl_path(renderer + "\\python\\python.exe")), "-X", "utf8",
             m3_check.windows_path(folder / "s5.py"), "fill"], cwd="/mnt/c", capture_output=True, text=True,
            env=dict(os.environ, WSLENV=":".join(b), **b), stdin=subprocess.DEVNULL, timeout=900)
        report["b_fill"] = json.loads(ran.stdout.strip().splitlines()[-1]) if ran.returncode == 0 else ran.stderr[-2000:]
        report["b_filesAfterFill"] = files("b")
        print("fill", json.dumps([report["b_fill"], report["b_filesBefore"], report["b_filesAfterFill"]]), flush=True)
        render("b", b)
        render("c", variables("c", nvidia_new=True))
        report["c_filesAfter"] = files("c")
        report["b_minus_a_s"] = round(report["b"]["firstFrame_at_s"] - report["a"]["firstFrame_at_s"], 2)
        report["warms"] = report["b_minus_a_s"] <= gap_max_s
    finally:
        print(json.dumps(report, indent=1))
        shutil.rmtree(folder, ignore_errors=True)
        print("deleted:", not folder.exists())
        unchanged = compare(before, user_listing(sunroom))
    if not unchanged:
        sys.exit(1)


if __name__ == "__main__":
    fill() if sys.argv[1:] == ["fill"] else main()
