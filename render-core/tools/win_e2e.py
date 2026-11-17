# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Timed GPU checks of the installed Windows renderer, run from WSL (M1: AC-04-1, AC-06-1, AC-07-1).

    render-core/.venv/bin/python render-core/tools/win_e2e.py [--install DIR] [--jobs DIR] [--keep]

Not part of the pytest suite: it needs Windows, an NVIDIA GPU and `tools/install_windows.sh` run first (that also
warms the GPU kernels; a render that has to prepare them fails the `kernelsWarm` check, because the timings are only
valid warm). It starts the plugin's command, `sunroom-render.cmd`, through WSL interop with its stdin and stdout
piped, and speaks protocol v1 with Windows paths (job folders on the Windows disk, not on \\\\wsl.localhost):

  1. `hello`: time from process start (AC-04-1, TH-02); the GPU's VRAM in use then is the idle baseline (ruling R5)
  2. a short render in the job folder `jöb Ω 1`: `done` on the GPU, images on disk
  3. a long render, stopped LONG_RUN_S after its first frame: gaps between frames (AC-06-1, TH-04), `stop` to
     `done` (AC-07-1, TH-05), VRAM at its peak and `vramReturnAfter_s` after `stop`, which must be within
     `vramReturnToleranceMB` of the baseline (AC-07-1 as reworded in review.md; ruling R5)
  4. `bye`: the renderer exits with code 0

It also checks that no raw protocol line from the Windows renderer contains `\\r` and that stdout holds nothing but
protocol lines. VRAM is the whole GPU's, from `nvidia-smi.exe`. Thresholds come from config/thresholds.json, the VRAM
pass bar from the `checks` block of config/tunables.json (ruling R-T7a). Prints one JSON report; the exit code is 1
when a check fails or cannot run.
"""
import argparse
import json
import queue
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))  # fixturegen, a test utility
import fixturegen  # noqa: E402
from sunroom_render.config import load_config  # noqa: E402

JOB_FOLDER = "jöb Ω 1"  # non-ASCII and a space, through Windows stdin/stdout and LuxCore (review focus 1)
SCENE = "room.sh3d_render.json"
SIZE = (1024, 768)  # the frame cadence is a full-size property (Task 5)
LONG_HALT_S = 3600  # the long render never reaches its halt: it is stopped
LONG_RUN_S = 12.0  # how long the long render runs, from its first frame, before `stop`
VRAM_SAMPLE_S = 0.5
SETTLE_S = 1.0  # after `hello`, before the idle baseline is read
HELLO_TIMEOUT_S, JOB_TIMEOUT_S, EXIT_TIMEOUT_S = 60.0, 180.0, 15.0  # the tool's own limits, far above the thresholds
CHECKS = ("hello", "shortRender", "kernelsWarm", "frameGaps", "stopLatency", "vramReturns", "exitCode0", "noCR",
          "onlyProtocolOnStdout")  # `ok` needs every one of them to have run and passed


def powershell(command: str) -> str:
    """Output of a PowerShell command as UTF-8 text (cmd.exe would answer in the OEM code page)."""
    run = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
         "[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false; " + command],
        capture_output=True, check=True, stdin=subprocess.DEVNULL)
    return run.stdout.decode("utf-8").strip("\r\n")


def wsl_path(windows_path: str) -> Path:
    return Path(subprocess.run(["wslpath", "-u", windows_path], capture_output=True, check=True, text=True).stdout.strip())


def windows_path(path: Path) -> str:
    return subprocess.run(["wslpath", "-w", str(path)], capture_output=True, check=True, text=True).stdout.strip()


def vram_used_mb() -> int:
    """VRAM in use on the first GPU, whole GPU, MiB."""
    run = subprocess.run(["nvidia-smi.exe", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                         capture_output=True, text=True, check=True, stdin=subprocess.DEVNULL)
    return int(run.stdout.splitlines()[0])


class VramSampler:
    """Samples `vram_used_mb` every VRAM_SAMPLE_S on a thread; `peak_since(t)` is the largest sample taken since t."""

    def __init__(self):
        self.samples: list[tuple[float, int]] = []
        self._done = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self) -> None:
        while not self._done.is_set():
            try:
                self.samples.append((time.monotonic(), vram_used_mb()))
            except (subprocess.SubprocessError, ValueError, IndexError):
                pass  # one failed reading is a missing sample
            self._done.wait(VRAM_SAMPLE_S)

    def stop(self) -> None:
        self._done.set()
        self._thread.join()

    def peak_since(self, start: float) -> int | None:
        return max((used for at, used in self.samples if at >= start), default=None)


class Renderer:
    """The renderer process with its protocol streams. Every raw stdout line is kept with its arrival time."""

    def __init__(self, command: Path, cwd: Path):
        self.started = time.monotonic()
        # `call` keeps cmd.exe from splitting a command path that has an `&` in it
        self.process = subprocess.Popen(["cmd.exe", "/c", "call", windows_path(command)], cwd=cwd,
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.lines: list[tuple[float, bytes]] = []  # raw stdout lines, `\n` removed
        self.messages: queue.Queue = queue.Queue()  # (arrival time, message) per stdout line; None at its end
        self.stderr = bytearray()
        threading.Thread(target=self._read_stdout, daemon=True).start()
        threading.Thread(target=self._read_stderr, daemon=True).start()

    def _read_stdout(self) -> None:
        for raw in self.process.stdout:
            at = time.monotonic()
            raw = raw[:-1] if raw.endswith(b"\n") else raw  # a last line without `\n` is kept; `noCR` and the shape check see it
            self.lines.append((at, raw))
            try:
                self.messages.put((at, json.loads(raw.decode("utf-8"))))
            except ValueError:
                self.messages.put((at, {"type": "unparseable", "line": raw.decode("utf-8", "replace")}))
        self.messages.put(None)

    def _read_stderr(self) -> None:
        for chunk in iter(lambda: self.process.stderr.read1(4096), b""):
            self.stderr += chunk

    def send(self, message: dict) -> float:
        """One UTF-8 line, non-ASCII as it is (the plugin does not escape it); returns the time it was written."""
        self.process.stdin.write(json.dumps(message, ensure_ascii=False).encode("utf-8") + b"\n")
        self.process.stdin.flush()
        return time.monotonic()

    def next(self, timeout: float) -> tuple[float, dict]:
        try:
            item = self.messages.get(timeout=timeout)
        except queue.Empty:
            raise TimeoutError(f"no message within {timeout:.0f} s") from None
        if item is None:
            raise EOFError("the renderer ended its output")
        return item

    def until(self, kinds: tuple[str, ...], timeout: float, seen: list) -> tuple[float, dict]:
        """The next message of one of these types; the messages before it are appended to `seen`, it is not."""
        deadline = time.monotonic() + timeout
        while True:
            at, message = self.next(max(deadline - time.monotonic(), 0.001))
            if message["type"] in kinds:
                return at, message
            seen.append((at, message))

    def collect(self, seconds: float, seen: list) -> None:
        """Every message of the next `seconds`, appended to `seen`; stops early after a `done` or `error`."""
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            try:
                item = self.next(max(deadline - time.monotonic(), 0.001))
            except TimeoutError:
                return
            seen.append(item)
            if item[1]["type"] in ("done", "error"):
                return


def make_job(folder: Path, long: bool) -> None:
    """The fixture room in `folder`, 1024 x 768; a long job halts after LONG_HALT_S only."""
    path = fixturegen.make_package(folder, width=SIZE[0], height=SIZE[1])
    if long:
        render = json.loads(path.read_text(encoding="utf-8"))
        render["quality"].update({"haltSamples": None, "haltTime_s": LONG_HALT_S})
        path.write_text(json.dumps(render), encoding="utf-8")


def of_type(seen: list, kind: str) -> list[tuple[float, dict]]:
    return [(at, message) for at, message in seen if message["type"] == kind]


def frame_stats(sent: float, seen: list) -> dict:
    """First-frame time (from `sent`) and the gaps between consecutive frames, from the messages in `seen`."""
    times = [at for at, _ in of_type(seen, "frame")]
    gaps = [b - a for a, b in zip(times, times[1:])]
    return {"frames": len(times), "firstFrame_s": round(times[0] - sent, 2) if times else None,
            "maxFrameGap_s": round(max(gaps, default=0), 2), "gaps_s": [round(gap, 2) for gap in gaps]}


def phases(seen: list) -> list[str]:
    return [message["phase"] for _, message in of_type(seen, "status")]


def measure(report: dict, renderer: Renderer, sampler: VramSampler, job_folder: Path) -> None:
    thresholds, checks, vram_bar = report["thresholds"], report["checks"], report["vramReturnBar"]

    # 1. hello and the idle baseline
    at, hello = renderer.until(("hello",), HELLO_TIMEOUT_S, [])
    report["hello_s"] = round(at - renderer.started, 2)
    report |= {"luxcore": hello["luxcore"], "optix": hello["optix"], "devices": hello["devices"]}
    checks["hello"] = hello["protocol"] == 1 and bool(hello["devices"]) and report["hello_s"] <= thresholds["TH-02"]
    time.sleep(SETTLE_S)
    report["vramIdleBefore_MB"] = vram_used_mb()

    # 2. a short render in the non-ASCII job folder
    make_job(job_folder, long=False)
    request = {"type": "render", "job": windows_path(job_folder), "scene": SCENE, "device": "gpu"}
    sent, seen = renderer.send(request), []
    at, done = renderer.until(("done", "error"), JOB_TIMEOUT_S, seen)
    images = {kind: wsl_path(path) for kind, path in done.get("images", {}).items()}
    report["short"] = {"phases": phases(seen), "total_s": round(at - sent, 2), **frame_stats(sent, seen), "done": done}
    checks["shortRender"] = (done["type"] == "done" and done["device"] == "gpu" and done["stopped"] is False
                             and set(images) == {"png", "exr"} and JOB_FOLDER in done["images"]["png"]
                             and all(path.is_file() and path.stat().st_size > 0 for path in images.values()))

    # 3. a long render, stopped
    make_job(job_folder, long=True)
    sent, seen = renderer.send(request), []
    began = sent
    seen.append(renderer.until(("frame", "done", "error"), JOB_TIMEOUT_S, seen))  # the first preview: it renders
    renderer.collect(LONG_RUN_S, seen)
    ended = of_type(seen, "done") + of_type(seen, "error")  # a long render that ended by itself is a failure
    if ended:
        at, done = ended[0]
        stopped_at = at
    else:
        stopped_at = renderer.send({"type": "stop"})
        at, done = renderer.until(("done", "error"), JOB_TIMEOUT_S, seen)
    stats = frame_stats(sent, seen)
    report["long"] = {"phases": phases(seen), **stats, "done": done}
    report["stopLatency_s"] = round(at - stopped_at, 2)
    time.sleep(max(stopped_at + vram_bar["vramReturnAfter_s"] - time.monotonic(), 0))
    report["vramAfterStop_MB"] = vram_used_mb()
    report["vramPeak_MB"] = sampler.peak_since(began)
    report["vramReturnDelta_MB"] = report["vramAfterStop_MB"] - report["vramIdleBefore_MB"]
    report["deviceName"] = done.get("deviceName")
    checks["frameGaps"] = stats["frames"] >= 2 and stats["maxFrameGap_s"] <= thresholds["TH-04"]
    checks["stopLatency"] = (not ended and done["type"] == "done" and done["stopped"] is True
                             and report["stopLatency_s"] <= thresholds["TH-05"])
    checks["vramReturns"] = report["vramReturnDelta_MB"] <= vram_bar["vramReturnToleranceMB"]
    checks["kernelsWarm"] = "preparing-gpu" not in report["short"]["phases"] + report["long"]["phases"]

    # 4. bye
    renderer.send({"type": "bye"})
    renderer.process.stdin.close()
    report["exitCode"] = renderer.process.wait(timeout=EXIT_TIMEOUT_S)
    checks["exitCode0"] = report["exitCode"] == 0


def is_protocol_line(raw: bytes) -> bool:
    """A stdout line that is one JSON object with a string `type`."""
    try:
        message = json.loads(raw.decode("utf-8"))
    except ValueError:
        return False
    return isinstance(message, dict) and isinstance(message.get("type"), str)


def run(install: Path, jobs: Path, keep: bool) -> dict:
    config = load_config()
    job_folder = jobs / JOB_FOLDER
    report: dict = {"thresholds": {key: config.thresholds[key]["value"] for key in ("TH-02", "TH-04", "TH-05")},
                    "vramReturnBar": {key: config.tunables["checks"][key]  # ruling R-T7a (R5's pass bar)
                                      for key in ("vramReturnToleranceMB", "vramReturnAfter_s")},
                    "jobFolder": windows_path(job_folder), "checks": {}}
    shutil.rmtree(job_folder, ignore_errors=True)
    renderer = Renderer(install / "sunroom-render.cmd", cwd=jobs)  # cwd on a Windows drive: no UNC warning from cmd.exe
    sampler = VramSampler()
    try:
        measure(report, renderer, sampler, job_folder)
    except Exception as error:  # a check that cannot run is a failed check, with the reason in the report
        report["error"] = f"{type(error).__name__}: {error}"
    finally:
        sampler.stop()
        if renderer.process.poll() is None:
            renderer.process.kill()
        renderer.process.wait()
        if not keep:
            shutil.rmtree(job_folder, ignore_errors=True)
    time.sleep(0.2)  # the reader threads drain the pipes
    checks = report["checks"]
    report["stdoutLines"] = len(renderer.lines)
    report["linesWithCR"] = sum(1 for _, raw in renderer.lines if b"\r" in raw)
    checks["noCR"] = bool(renderer.lines) and report["linesWithCR"] == 0
    checks["onlyProtocolOnStdout"] = bool(renderer.lines) and all(is_protocol_line(raw) for _, raw in renderer.lines)
    report["stderr"] = renderer.stderr.decode("utf-8", "replace").strip()[-2000:]
    report["ok"] = "error" not in report and all(checks.get(name) is True for name in CHECKS)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--install", help=r"renderer folder, a Windows path (default %%LOCALAPPDATA%%\Sunroom\renderer)")
    parser.add_argument("--jobs", help=r"folder for the job folder, a Windows path (default %%LOCALAPPDATA%%\Sunroom\jobs)")
    parser.add_argument("--keep", action="store_true", help="keep the job folder (images, renderer.log) afterwards")
    args = parser.parse_args()
    local = powershell("[Console]::Out.Write($env:LOCALAPPDATA)")
    install = wsl_path(args.install or local + r"\Sunroom\renderer")
    jobs = wsl_path(args.jobs or local + r"\Sunroom\jobs")
    if not (install / "sunroom-render.cmd").is_file():
        print(f"win_e2e: {install / 'sunroom-render.cmd'} not found: run render-core/tools/install_windows.sh", file=sys.stderr)
        return 2
    jobs.mkdir(parents=True, exist_ok=True)
    report = run(install, jobs, args.keep)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
