"""P3-4 spike S3: can LuxCore's own cache filler (pyluxcore.KernelCacheFill) warm everything a render compiles?
Runs in WSL from the repo root:

    render-core/.venv/bin/python docs/audit/p3-4-spike/s3_filler.py [--arms i,ii,iii] [--report FILE]

Each arm fills three new, empty caches (LuxCore's through TMP/TEMP, OptiX's through OPTIX_CACHE_PATH, the CUDA
driver's through CUDA_CACHE_PATH):

    i    KernelCacheFill() with no properties (run by this file's `fill` mode in the installed renderer's Python)
    ii   KernelCacheFill(renderengine.types = PATHOCL, opencl.devices.select = the CUDA GPU only)
    iii  today's pre-warm: the test fixture rendered once with the installed CLI at Draft (as prewarm_gpu.py does)

Then every coverage package is rendered twice with the installed CLI at Draft on the GPU, from a fresh copy of what the
arm filled, so one package's compile cannot warm the next. An arm passes when no first render sends `preparing-gpu` and
each first `firstSample_s` is within GAP_MAX_S of the second's. The user's three caches are listed before and after and
must be unchanged. Everything is under %LOCALAPPDATA%\\Sunroom\\p3-4-spike\\s3\\, deleted at the end. Exit 1 when a
render is not a good GPU render, an arm fails its criteria or a user cache changed.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
CLI_SCENE_FILES = ("scene.glb", "scene.sh3d_render.json")
COVERAGE = ("example7", "modern-flat", "tiny-flat-35m2", "alps-hotel", "example7-lamps-night", "example7-dof",
            "example7-panorama")
GAP_MAX_S = 5.0  # design section 6, check 5: checks.prewarmedFirstFrameGapMax_s (not yet in config/tunables.json)
FILL_LIMIT_S = 20 * 60
RENDER_LIMIT_S = 900
CACHES = ("temp", "optix", "cuda")  # folder names under a cache root
GPU_BUSY_MIB = 2500  # more in use than this before a GPU step means another program is using the GPU
ARMS = ("i", "ii", "iii")


def log(message: str) -> None:
    print(f"spike: {message}", file=sys.stderr, flush=True)


# ---------------------------------------------------------------- the filler, in the installed renderer's Python

def fill(cache_root: Path, arm: str, lines_file: Path) -> int:
    """Sets the cache variables, then imports pyluxcore and runs KernelCacheFill. Prints one JSON line; LuxCore's log
    goes to `lines_file`, one line with its time as it arrives, so a fill that is ended still leaves its progress."""
    for name in CACHES:
        folder = cache_root / name
        if folder.exists() and any(folder.iterdir()):
            raise SystemExit(f"cache folder not empty: {folder}")
        folder.mkdir(parents=True, exist_ok=True)
    os.environ["TMP"] = os.environ["TEMP"] = str(cache_root / "temp")
    os.environ["OPTIX_CACHE_PATH"] = str(cache_root / "optix")
    os.environ["CUDA_CACHE_PATH"] = str(cache_root / "cuda")
    os.environ["APPDATA"] = os.environ["LOCALAPPDATA"] = str(cache_root / "appdata")  # in case a driver reads them
    assert "pyluxcore" not in sys.modules
    from sunroom_render import devices
    import pyluxcore

    devices.init_luxcore()
    listed = pyluxcore.GetOpenCLDeviceList()
    props = pyluxcore.Properties()
    used = {}
    if arm == "ii":
        used = {"kernelcachefill.renderengine.types": "PATHOCL",
                "opencl.devices.select": devices.cuda_selection(listed)[0]}
        for name, value in used.items():
            props.Set(pyluxcore.Property(name, value))
    began = time.monotonic()
    with open(lines_file, "w", encoding="utf-8") as out:
        def sink(line):
            out.write(f"{time.monotonic() - began:.2f} {line}\n")
            out.flush()

        with devices.log_sink(sink):
            pyluxcore.KernelCacheFill(props)
    print(json.dumps({"fill_s": round(time.monotonic() - began, 2), "properties": used,
                      "devices": [[d[0], d[1]] for d in listed]}), flush=True)
    return 0


# ---------------------------------------------------------------- shared by s3 and s4 (WSL side)

def m3():
    sys.path.insert(0, str(REPO / "plugin" / "tools"))
    import m3_check
    return m3_check


def windows_setup() -> dict:
    """The install, the spike folder, and the user's caches; refuses while a renderer runs from the install."""
    tools = m3()
    local_w = tools.powershell("[Console]::Out.Write($env:LOCALAPPDATA)")
    local = tools.wsl_path(local_w)
    temp = tools.wsl_path(tools.powershell("[Console]::Out.Write($env:TEMP)"))
    roaming = tools.wsl_path(tools.powershell("[Console]::Out.Write($env:APPDATA)"))
    running = tools.renderers_running(local_w)
    if running:
        raise SystemExit("a renderer runs from the install: " + ", ".join(running))
    return {"local": local, "local_w": local_w, "spike": local / "Sunroom" / "p3-4-spike",
            "renderer": local_w + "\\Sunroom\\renderer\\sunroom-render.cmd",
            "python": local / "Sunroom" / "renderer" / "python" / "python.exe",
            "userCaches": {"luxcore": temp / "luxcorerender.org", "cuda": roaming / "NVIDIA" / "ComputeCache",
                           "optix": local / "NVIDIA" / "OptixCache"}}


def listings(folders: dict) -> dict:
    tools = m3()
    return {name: tools.listing(folder) for name, folder in folders.items()}


def wait_for_gpu() -> str:
    """Waits while another program uses the GPU; returns nvidia-smi's line."""
    while True:
        line = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,utilization.gpu", "--format=csv,noheader,nounits"],
                              capture_output=True, text=True, check=True).stdout.strip()
        if int(line.split(",")[0]) < GPU_BUSY_MIB:
            return line + " (MiB used, % busy)"
        log(f"GPU busy ({line}); waiting")
        time.sleep(60)


def empty_cache(root: Path) -> None:
    """New cache folders for a cold run; refuses any that holds something."""
    for name in CACHES:
        folder = root / name
        if folder.exists() and any(folder.iterdir()):
            raise SystemExit(f"cache folder not empty: {folder}")
        folder.mkdir(parents=True, exist_ok=True)


def windows_env(root: Path) -> dict:
    tools = m3()
    temp = tools.windows_path(root / "temp")
    return {"TEMP": temp, "TMP": temp, "OPTIX_CACHE_PATH": tools.windows_path(root / "optix"),
            "CUDA_CACHE_PATH": tools.windows_path(root / "cuda")}


class Render:
    """One CLI render (Draft, GPU) started in the background; its events with their times from the start."""

    def __init__(self, command, env: dict, job: Path, cwd=None):
        self.job = job
        (job / "final.png").unlink(missing_ok=True)
        self.events, self._errors = [], bytearray()
        self.started = time.monotonic()
        self.process = subprocess.Popen(command, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                        stderr=subprocess.PIPE, start_new_session=True)
        self._readers = [threading.Thread(target=self._read_events, daemon=True),
                         threading.Thread(target=lambda: self._errors.extend(self.process.stderr.read()), daemon=True)]
        for reader in self._readers:
            reader.start()

    def _read_events(self):
        for raw in self.process.stdout:
            at = round(time.monotonic() - self.started, 2)
            try:
                self.events.append((at, json.loads(raw.decode("utf-8"))))
            except ValueError:
                self.events.append((at, {"type": "unparseable", "line": raw.decode("utf-8", "replace").strip()}))

    def wait_phase(self, phase: str, limit_s: float) -> float | None:
        """When the status `phase` arrived (seconds from the start); None if the render ended without it."""
        end = time.monotonic() + limit_s
        while time.monotonic() < end:
            for at, event in list(self.events):
                if event.get("type") == "status" and event.get("phase") == phase:
                    return at
            if self.process.poll() is not None and not self._readers[0].is_alive():
                return None
            time.sleep(0.05)
        return None

    def result(self, limit_s: float, on_timeout) -> dict:
        timed_out = False
        try:
            self.process.wait(timeout=limit_s)
        except subprocess.TimeoutExpired:
            timed_out = True
            on_timeout()
            self.process.wait()
        for reader in self._readers:
            reader.join(10)
        last = self.events[-1][1] if self.events else {}
        phases = [e["phase"] for _, e in self.events if e.get("type") == "status"]
        out = {"status": "timeout" if timed_out else last.get("type", "no output"), "exitCode": self.process.returncode,
               "phases": phases, "preparingGpu": "preparing-gpu" in phases,
               "wall_s": round(time.monotonic() - self.started, 2)}
        if last.get("type") == "done":
            times = last.get("times") or {}
            out.update({"device": last.get("device"), "samples": last.get("samples"), "start_s": times.get("start_s"),
                        "firstSample_s": times.get("firstSample_s")})
        else:
            out["last"] = last
            out["stderr"] = self._errors.decode("utf-8", "replace").strip()[-1500:]
        png = self.job / "final.png"
        out["pngMax"], out["pngMean"] = image_stats(png) if png.is_file() else (None, None)
        return out


def image_stats(png: Path) -> tuple[int, float]:
    """The largest channel value and the mean over all channels of a PNG (0 to 255)."""
    code = ("import sys; from PIL import Image, ImageStat; im = Image.open(sys.argv[1]).convert('RGB'); "
            "s = ImageStat.Stat(im); print(max(h for _, h in im.getextrema()), sum(s.mean) / 3)")
    out = subprocess.run([str(REPO / "render-core" / ".venv" / "bin" / "python"), "-c", code, str(png)],
                         capture_output=True, check=True, text=True, stdin=subprocess.DEVNULL).stdout.split()
    return int(out[0]), round(float(out[1]), 2)


def good(run: dict) -> bool:
    """Done on the GPU with samples and an image that is not black."""
    return (run["status"] == "done" and run.get("device") == "gpu" and (run.get("samples") or 0) > 0
            and (run.get("pngMax") or 0) > 0)


def windows_render(setup: dict, scene: Path, root: Path) -> Render:
    """The installed CLI on `scene` (WSL path on a Windows drive) with the caches under `root`."""
    variables = windows_env(root)
    env = dict(os.environ) | variables
    env["WSLENV"] = ":".join(list(variables) + ([env["WSLENV"]] if env.get("WSLENV") else []))
    command = ["cmd.exe", "/c", "call", setup["renderer"], "render", m3().windows_path(scene),
               "--device", "gpu", "--preset", "draft"]
    return Render(command, env, scene.parent, cwd="/mnt/c")


def windows_timeout(scene: Path, render: Render):
    def kill():
        m3().kill_windows_processes(m3().windows_path(scene))
        render.process.kill()
    return kill


def windows_full_render(setup: dict, scene: Path, root: Path, limit_s: float = RENDER_LIMIT_S) -> dict:
    wait_for_gpu()
    render = windows_render(setup, scene, root)
    return render.result(limit_s, windows_timeout(scene, render))


def fixture(folder: Path) -> Path:
    """The test fixture package (1024 x 768) written into `folder`; its JSON's path."""
    code = ("import sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); import fixturegen; "
            "print(fixturegen.make_package(Path(sys.argv[2]), width=1024, height=768))")
    out = subprocess.run([str(REPO / "render-core" / ".venv" / "bin" / "python"), "-c", code,
                          str(REPO / "render-core" / "tests"), str(folder)],
                         check=True, capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout
    return Path(out.strip().splitlines()[-1])


def cache_files(root: Path) -> dict:
    """What got files under a cache root: per sub-folder of each cache, the number of files and their bytes."""
    found = {}
    for path in sorted(root.rglob("*")):
        if path.is_file():
            parts = path.relative_to(root).parts
            key = "/".join(parts[:3] if parts[:2] == ("temp", "luxcorerender.org") else parts[:1])
            count, size = found.get(key, (0, 0))
            found[key] = (count + 1, size + path.stat().st_size)
    return {key: {"files": count, "bytes": size} for key, (count, size) in found.items()}


# ---------------------------------------------------------------- S3

def fill_arm(setup: dict, arm: str, root: Path, report_dir: Path) -> dict:
    tools = m3()
    wait_for_gpu()
    filled = root / "filled"
    lines_file = report_dir / f"s3-arm-{arm}-luxcore.log"
    result = {}
    if arm == "iii":
        empty_cache(filled)
        scene = fixture(root / "fixture")
        run = windows_full_render(setup, scene, filled)
        result = {"fill_s": run["wall_s"], "run": run}
        if not good(run):
            result["error"] = "the fixture pre-warm did not render"
        shutil.copyfile(scene.parent / "renderer.log", lines_file)
    else:
        filled.parent.mkdir(parents=True, exist_ok=True)
        windows_log = root / "fill.log"
        command = [str(setup["python"]), "-X", "utf8", tools.windows_path(Path(__file__).resolve()), "fill",
                   tools.windows_path(filled), arm, tools.windows_path(windows_log)]
        began = time.monotonic()
        process = subprocess.Popen(command, cwd="/mnt/c", stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE)
        try:
            out, err = process.communicate(timeout=FILL_LIMIT_S)
        except subprocess.TimeoutExpired:
            tools.kill_windows_processes(tools.windows_path(filled))
            process.kill()
            out, err = process.communicate()
            result = {"error": f"ended after {FILL_LIMIT_S} s", "fill_s": round(time.monotonic() - began, 2)}
        else:
            if process.returncode:
                result = {"error": f"exit {process.returncode}: {err.decode('utf-8', 'replace')[-1500:]}",
                          "fill_s": round(time.monotonic() - began, 2)}
            else:
                result = json.loads(out.decode("utf-8").strip().splitlines()[-1])
        if windows_log.is_file():
            shutil.copyfile(windows_log, lines_file)
    text = lines_file.read_text(encoding="utf-8", errors="replace").splitlines() if lines_file.is_file() else []
    result["logLines"] = len(text)
    result["stepLines"] = [line for line in text if "Step" in line][:40]
    result["entries"] = sum("Creating kernel cache entry" in line for line in text)
    result["cachesWritten"] = cache_files(filled)
    return result


def judge_arm(setup: dict, root: Path, coverage: Path) -> tuple[dict, list[str]]:
    packages, failures = {}, []
    for package in COVERAGE:
        work = root / "work"
        shutil.rmtree(work, ignore_errors=True)
        shutil.copytree(root / "filled", work / "cache")
        (work / "job").mkdir()
        for name in CLI_SCENE_FILES:
            shutil.copyfile(coverage / package / name, work / "job" / name)
        scene = work / "job" / "scene.sh3d_render.json"
        first = windows_full_render(setup, scene, work / "cache")
        second = windows_full_render(setup, scene, work / "cache")
        row = {"first": first, "second": second}
        if not (good(first) and good(second)):
            failures.append(f"{package}: a render was not a good GPU render")
        else:
            row["gap_s"] = round(first["firstSample_s"] - second["firstSample_s"], 2)
            if first["preparingGpu"]:
                failures.append(f"{package}: the first render sent preparing-gpu")
            if second["preparingGpu"]:
                failures.append(f"{package}: the second render sent preparing-gpu")
            if row["gap_s"] > GAP_MAX_S:
                failures.append(f"{package}: gap {row['gap_s']} s")
        packages[package] = row
        log(f"  {package}: first {first.get('firstSample_s')} s (preparing-gpu {first['preparingGpu']}), "
            f"second {second.get('firstSample_s')} s")
        shutil.rmtree(work, ignore_errors=True)
    return packages, failures


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "fill":
        return fill(Path(sys.argv[2]), sys.argv[3], Path(sys.argv[4]))
    parser = argparse.ArgumentParser(description="P3-4 spike S3")
    parser.add_argument("--arms", default="i,ii,iii")
    parser.add_argument("--report", default="s3-report.json", help="JSON report; the fill logs go beside it")
    args = parser.parse_args()
    report_file = Path(args.report).resolve()
    report_file.parent.mkdir(parents=True, exist_ok=True)
    setup = windows_setup()
    coverage = setup["local"] / "Sunroom" / "compare" / "p3-4-coverage"
    before = listings(setup["userCaches"])
    report = {"gpuBefore": wait_for_gpu(), "arms": {}}
    failures = []
    for arm in args.arms.split(","):
        assert arm in ARMS
        root = setup["spike"] / "s3" / arm
        shutil.rmtree(root, ignore_errors=True)
        root.mkdir(parents=True)
        try:
            log(f"arm {arm}: filling")
            row = fill_arm(setup, arm, root, report_file.parent)
            log(f"arm {arm}: filled in {row['fill_s']} s, {row.get('error', 'no error')}")
            if "error" in row:
                row["failures"] = [row["error"]]
            else:
                row["packages"], row["failures"] = judge_arm(setup, root, coverage)
            row["passed"] = not row["failures"]
            report["arms"][arm] = row
            failures += [f"arm {arm}: {f}" for f in row["failures"]]
            report_file.write_text(json.dumps(report, indent=1), encoding="utf-8")
        finally:
            shutil.rmtree(root, ignore_errors=True)
    after = listings(setup["userCaches"])
    report["userCachesUnchanged"] = {name: before[name] == after[name] for name in before}
    if not all(report["userCachesUnchanged"].values()):
        failures.append("a user cache changed")
    try:
        (setup["spike"] / "s3").rmdir()
    except OSError:
        pass
    report["failures"] = failures
    report_file.write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(report, indent=1))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
