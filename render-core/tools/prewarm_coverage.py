# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""P3-4 checks 3 and 5 (BL-033, AC-04-3): does one `prewarm` cover what real homes need? Runs in WSL from the repo root:

    render-core/.venv/bin/python render-core/tools/prewarm_coverage.py --platform windows|linux --renderer DIR \\
        --packages DIR --out FILE [--cases ID,...]

From new, empty GPU caches it runs `prewarm` twice, then renders each coverage package twice with the CLI at Draft on
the GPU, each render from its own copy of the package. A first render must show no `preparing-gpu`, and its
`firstSample_s` must be within `checks.prewarmedFirstFrameGapMax_s` of the second's.

Windows: DIR is the install folder, whose python.exe is started directly; the caches and job folders are in a new
%LOCALAPPDATA%\\Sunroom\\compare\\p3-4-coverage\\caches-<time>\\ (SUNROOM_KERNEL_CACHE, OPTIX_CACHE_PATH and
CUDA_CACHE_PATH through WSLENV). DIR arguments may be Windows paths with %VARIABLES%. Linux: DIR is an unpacked zip's
`renderer/` folder, whose launcher runs under `env -i` with HOME and the caches in new empty folders.

One JSON report goes to --out, with the user's home folders written as `~` (the repo goes public). The user's own
caches are listed before and after. The folders the tool made are deleted at the end. Exit 1 when `problems` is not
empty.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "plugin" / "tools"))
import m3_check  # noqa: E402  (PowerShell, wslpath, listings and process ends on the Windows side)

COVERAGE_CASES = ("example7", "modern-flat", "tiny-flat-35m2", "alps-hotel", "example7-lamps-night", "example7-dof",
                  "example7-panorama")
PACKAGE_FILES = ("scene.sh3d_render.json", "scene.glb")
RENDER_LIMIT_S = 900
GPU_BUSY_MIB = 2500  # more in use than this before a GPU step means another program is using the GPU


def log(message: str) -> None:
    print(f"coverage: {message}", file=sys.stderr, flush=True)


# ---------------------------------------------------------------- the report's verdict

def problems(report: dict, gap_max_s: float, th03_s: float) -> list[str]:
    """One line for each thing in the report that a pre-warmed renderer must not do."""
    found = []
    prewarms = report.get("prewarm", [])
    first, second = ((prewarms + [{}, {}])[i] for i in (0, 1))
    last = _last(first)
    if last.get("type") != "prewarmed" or last.get("cold") is not True:
        found.append(f"first prewarm: did not end prewarmed and cold ({json.dumps(last, ensure_ascii=False)})")
    elif first["wall_s"] > th03_s:
        found.append(f"first prewarm: took {first['wall_s']} s, over TH-03 ({th03_s:g} s)")
    last = _last(second)
    if last.get("type") != "prewarmed" or last.get("cold") is not False:
        found.append(f"second prewarm: did not end prewarmed and warm ({json.dumps(last, ensure_ascii=False)})")
    for case, renders in report.get("cases", {}).items():
        good = True
        for which in ("first", "second"):
            run = renders.get(which) or {}
            if (run.get("status") != "done" or run.get("device") != "gpu" or not run.get("samples")
                    or not run.get("finalPngMax") or run.get("firstSample_s") is None):
                good = False
                found.append(f"{case}: the {which} render was not done on the GPU with samples and an image "
                             f"(status {run.get('status')}, device {run.get('device')}, samples {run.get('samples')}, "
                             f"finalPngMax {run.get('finalPngMax')})")
        if "preparing-gpu" in (renders.get("first") or {}).get("phases", []):
            found.append(f"{case}: the first render sent preparing-gpu")
        if good:
            gap = round(renders["first"]["firstSample_s"] - renders["second"]["firstSample_s"], 2)
            if gap > gap_max_s:
                found.append(f"{case}: the first frame came {gap} s later than the second render's, over "
                             f"{gap_max_s:g} s")
    changed = [name for name, same in report.get("userCachesUnchanged", {}).items() if not same]
    if changed:
        found.append("a user cache changed: " + ", ".join(changed))
    return found


def _last(prewarm: dict) -> dict:
    lines = prewarm.get("lines") or [{}]
    return lines[-1]


# ---------------------------------------------------------------- the home folder is not written

def home_forms(windows_home: str | None, windows_home_wsl: Path | None, linux_home: str | None) -> list[str]:
    """The user's home folders as the report may hold them, longest first; `scrub` takes any separator spelling."""
    return sorted({str(form) for form in (windows_home, windows_home_wsl, linux_home) if form}, key=len, reverse=True)


def scrub(value, homes: list[str]):
    """`value` with every home folder in its strings written `~`, whatever the case and however its separators are
    written: `\\`, `/`, or the doubled backslashes of json.dumps and repr."""
    if isinstance(value, dict):
        return {scrub(key, homes): scrub(item, homes) for key, item in value.items()}
    if isinstance(value, list):
        return [scrub(item, homes) for item in value]
    if isinstance(value, str):
        for home in homes:
            pattern = r"[\\/]+".join(re.escape(part) for part in re.split(r"[\\/]+", home))
            value = re.sub(pattern, "~", value, flags=re.IGNORECASE)
    return value


# ---------------------------------------------------------------- the two platforms

def windows_folder(argument: str) -> Path:
    """A folder given as a WSL path, or as a Windows path that may hold %VARIABLES%."""
    if argument.startswith("/"):
        return Path(argument)
    quoted = argument.replace("'", "''")
    return m3_check.wsl_path(m3_check.powershell(f"[Environment]::ExpandEnvironmentVariables('{quoted}')"))


def windows_variable(name: str) -> str:
    return m3_check.powershell(f"[Console]::Out.Write($env:{name})")


class Windows:
    """The installed renderer's python.exe, with the three GPU caches in new folders on the Windows drive."""

    def __init__(self, renderer: str):
        local = m3_check.wsl_path(windows_variable("LOCALAPPDATA"))
        temp = m3_check.wsl_path(windows_variable("TEMP"))
        roaming = m3_check.wsl_path(windows_variable("APPDATA"))
        self.renderer = windows_folder(renderer)
        self.python = self.renderer / "python" / "python.exe"
        if not self.python.is_file():
            raise SystemExit(f"no python.exe under {self.renderer}")
        self.user_caches = {"luxcore": temp / "luxcorerender.org", "cuda": roaming / "NVIDIA" / "ComputeCache",
                            "optix": local / "NVIDIA" / "OptixCache",
                            "sunroomKernels": local / "Sunroom" / "cache" / "luxcore"}
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        self.root = local / "Sunroom" / "compare" / "p3-4-coverage" / f"caches-{stamp}"
        self.root.mkdir(parents=True, exist_ok=False)
        caches = {"SUNROOM_KERNEL_CACHE": self.root / "luxcore é Ω", "OPTIX_CACHE_PATH": self.root / "optix",
                  "CUDA_CACHE_PATH": self.root / "cuda"}
        for folder in caches.values():
            folder.mkdir()
        variables = {name: m3_check.windows_path(folder) for name, folder in caches.items()}
        self.env = dict(os.environ) | variables
        self.env["WSLENV"] = ":".join(list(variables) + ([os.environ["WSLENV"]] if os.environ.get("WSLENV") else []))
        # an -X option of no meaning to Python: it marks the processes this run started, so only they are ended
        self.marker = f"sunroom_coverage={self.root.name}"

    def command(self, *arguments: str) -> list[str]:
        return [str(self.python), "-X", "utf8", "-X", self.marker, "-m", "sunroom_render", *arguments]

    def path(self, path: Path) -> str:
        return m3_check.windows_path(path)

    cwd = "/mnt/c"

    def end(self, process: subprocess.Popen) -> None:
        m3_check.kill_windows_processes(self.marker)
        process.kill()


class Linux:
    """An unpacked zip's launcher under `env -i`, with HOME and the caches in new folders in WSL's file system."""

    def __init__(self, renderer: str):
        self.launcher = Path(renderer).resolve() / "sunroom-render"
        if not self.launcher.is_file():
            raise SystemExit(f"no sunroom-render in {renderer}")
        home = Path.home()
        self.user_caches = {"luxcore": home / ".config" / "luxcorerender.org", "nv": home / ".nv"}
        for folder in sorted(Path("/var/tmp").glob("OptixCache*")):
            self.user_caches[folder.name] = folder
        base = home / ".cache" / "sunroom-render"
        base.mkdir(parents=True, exist_ok=True)
        self.root = Path(tempfile.mkdtemp(prefix="coverage-", dir=base))
        for name in ("home", "optix", "cuda"):
            (self.root / name).mkdir()
        self.env = None  # `env -i` in the command builds it

    def command(self, *arguments: str) -> list[str]:
        return ["/usr/bin/env", "-i", f"HOME={self.root / 'home'}", f"OPTIX_CACHE_PATH={self.root / 'optix'}",
                f"CUDA_CACHE_PATH={self.root / 'cuda'}", "PATH=/usr/bin:/bin", "PYTHONPATH=/junk",
                "PYTHONHOME=/junk", str(self.launcher), *arguments]

    def path(self, path: Path) -> str:
        return str(path)

    @property
    def cwd(self) -> str:
        return str(self.root)

    def end(self, process: subprocess.Popen) -> None:
        process.kill()  # env and the launcher both exec: this is the renderer itself


# ---------------------------------------------------------------- the runs

def wait_for_gpu() -> str:
    """Waits while another program uses the GPU; returns nvidia-smi's figures."""
    while True:
        line = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,utilization.gpu", "--format=csv,noheader,nounits"],
                              capture_output=True, text=True, check=True).stdout.strip()
        if int(line.split(",")[0]) < GPU_BUSY_MIB:
            return line + " (MiB used, % busy)"
        log(f"GPU busy ({line}); waiting")
        time.sleep(180)


def run(target, arguments: tuple[str, ...], limit_s: float) -> tuple[list[dict], int, float, str]:
    """One renderer command: its JSON lines, exit code, wall time and the end of its stderr."""
    wait_for_gpu()
    began = time.monotonic()
    process = subprocess.Popen(target.command(*arguments), cwd=target.cwd, env=target.env, stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        out, err = process.communicate(timeout=limit_s)
        timed_out = False
    except subprocess.TimeoutExpired:
        target.end(process)
        out, err = process.communicate()
        timed_out = True
    wall_s = round(time.monotonic() - began, 2)
    lines = []
    for text in out.decode("utf-8", "replace").splitlines():
        try:
            lines.append(json.loads(text))
        except ValueError:
            lines.append({"type": "unparseable", "line": text})
    if timed_out:
        lines.append({"type": "timeout", "after_s": limit_s})
    return lines, process.returncode, wall_s, err.decode("utf-8", "replace").strip()[-1500:]


def prewarm(target, limit_s: float) -> dict:
    lines, code, wall_s, stderr = run(target, ("prewarm",), limit_s)
    record = {"lines": lines, "exitCode": code, "wall_s": wall_s}
    if code:
        record["stderr"] = stderr
    log(f"prewarm: {wall_s} s, {json.dumps(_last(record))}")
    return record


def render(target, package: Path, job: Path) -> dict:
    """One CLI render (Draft, GPU) of a fresh copy of `package` in the new folder `job`."""
    job.mkdir(parents=True, exist_ok=False)
    for name in PACKAGE_FILES:
        shutil.copyfile(package / name, job / name)
    lines, code, wall_s, stderr = run(target, ("render", target.path(job / PACKAGE_FILES[0]), "--device", "gpu",
                                               "--preset", "draft"), RENDER_LIMIT_S)
    last = lines[-1] if lines else {}
    png = job / "final.png"
    record = {"phases": [line.get("phase") for line in lines if line.get("type") == "status"],
              "status": last.get("type", "no output"), "device": last.get("device"), "samples": last.get("samples"),
              "firstSample_s": (last.get("times") or {}).get("firstSample_s"),
              "finalPngMax": brightest(png) if png.is_file() else None, "wall_s": wall_s}
    if record["status"] != "done":
        record.update({"exitCode": code, "last": last, "stderr": stderr})
    return record


def brightest(png: Path) -> int:
    """The largest channel value (0 to 255) of a PNG."""
    from PIL import Image  # render-core's venv, which runs this tool

    with Image.open(png) as image:
        return max(high for _, high in image.convert("RGB").getextrema())


def main() -> int:
    parser = argparse.ArgumentParser(description="One prewarm, then each coverage package's first frame against its "
                                                 "second (BL-033, AC-04-3)")
    parser.add_argument("--platform", choices=("windows", "linux"), required=True)
    parser.add_argument("--renderer", required=True, metavar="DIR",
                        help="the install folder (windows) or the unpacked zip's renderer/ folder (linux)")
    parser.add_argument("--packages", required=True, metavar="DIR", help="the folder of coverage packages")
    parser.add_argument("--out", required=True, type=Path, metavar="FILE", help="the JSON report")
    parser.add_argument("--cases", default=",".join(COVERAGE_CASES), metavar="ID,...")
    args = parser.parse_args()

    config = REPO / "config"
    gap_max_s = m3_check.read_json(config / "tunables.json")["checks"]["prewarmedFirstFrameGapMax_s"]
    th03_s = m3_check.threshold_seconds(m3_check.read_json(config / "thresholds.json")["thresholds"]["TH-03"])
    cases = args.cases.split(",")
    packages = windows_folder(args.packages) if args.platform == "windows" else Path(args.packages)
    for case in cases:
        for name in PACKAGE_FILES:
            if not (packages / case / name).is_file():
                raise SystemExit(f"no {name} in {packages / case}")
    homes = home_forms(*_windows_homes(), os.environ.get("HOME"))
    target = (Windows if args.platform == "windows" else Linux)(args.renderer)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    report = {"platform": args.platform, "renderer": args.renderer, "packages": args.packages,
              "date": datetime.now().strftime("%Y-%m-%d %H:%M"), "gapMax_s": gap_max_s, "th03_s": th03_s,
              "prewarm": [], "cases": {}}

    def write() -> None:
        args.out.write_text(json.dumps(scrub(report, homes), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    try:
        before = {name: m3_check.listing(folder) for name, folder in target.user_caches.items()}
        report["userCacheFiles"] = {name: None if files is None else len(files) for name, files in before.items()}
        report["gpuBefore"] = wait_for_gpu()
        for _ in range(2):
            report["prewarm"].append(prewarm(target, 2 * th03_s))
            write()
        for case in cases:
            report["cases"][case] = renders = {}
            for which in ("first", "second"):
                renders[which] = render(target, packages / case, target.root / "jobs" / f"{case}-{which}")
                write()
            first, second = renders["first"], renders["second"]
            log(f"{case}: first {first['firstSample_s']} s, second {second['firstSample_s']} s, "
                f"first phases {first['phases']}")
        after = {name: m3_check.listing(folder) for name, folder in target.user_caches.items()}
        if args.platform == "linux":  # one made during the run would be a change too
            for folder in Path("/var/tmp").glob("OptixCache*"):
                if folder.name not in before:
                    before[folder.name], after[folder.name] = None, m3_check.listing(folder)
        report["userCachesUnchanged"] = {name: before[name] == after[name] for name in before}
    finally:
        shutil.rmtree(target.root, ignore_errors=True)
        if target.root.exists():
            log(f"could not delete all of {scrub(str(target.root), homes)}")
    report["problems"] = problems(report, gap_max_s, th03_s)
    write()
    print(json.dumps(scrub({"problems": report["problems"], "userCachesUnchanged": report["userCachesUnchanged"],
                            "userCacheFiles": report["userCacheFiles"]}, homes), indent=1))
    return 1 if report["problems"] else 0


def _windows_homes() -> tuple[str | None, Path | None]:
    """%USERPROFILE% in its Windows and WSL forms; Nones where there is no Windows side."""
    if shutil.which("powershell.exe") is None:
        return None, None
    home = windows_variable("USERPROFILE")
    return home, m3_check.wsl_path(home)


if __name__ == "__main__":
    sys.exit(main())
