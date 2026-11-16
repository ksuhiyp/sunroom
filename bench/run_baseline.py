#!/usr/bin/env python3
"""Phase 0 baseline benchmark (UC-01, AC-01-1).

Renders the required golden scenes with SunFlow level 3, SunFlow level 4 and YafaRay
(level 4 settings) at 360, 720 and 1024 px, on Windows, with the installed SH3D's own
runtime and jars (all CPU threads; WSL is capped by .wslconfig). Driven from WSL.

    python3 bench/run_baseline.py                 # full matrix, resumable
    python3 bench/run_baseline.py --smoke         # one quick render to check the setup

Results: out/bench/<run-id>/results.csv, metadata.json, images/, logs/ (git-ignored).
Standard library only.
"""
import argparse
import csv
import datetime
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SH3D_HOME = Path("/mnt/c/Program Files/Sweet Home 3D")
JAVAW = SH3D_HOME / "runtime/bin/javaw.exe"
JAVAC = Path.home() / ".local/opt/jdk-11.0.33+10/bin/javac"
CONFIGS = [  # (id, engine, SH3D quality, dialog level)
    ("sunflow-l3", "sunflow", "LOW", 3),
    ("sunflow-l4", "sunflow", "HIGH", 4),
    ("yafaray-l4", "yafaray", "HIGH", 4),
]
SIZES = [360, 720, 1024]
FIELDS = ["scene", "config", "engine", "level", "size", "status", "load_s", "render_s",
          "peak_memory_mb", "cpus", "camera", "lens", "java", "image", "note"]


def sh(*cmd):
    return subprocess.run(cmd, check=True, capture_output=True, text=True).stdout.strip()


def win(path):
    return sh("wslpath", "-w", str(path))


def windows_temp():
    out = subprocess.run(["cmd.exe", "/c", "echo %TEMP%"], capture_output=True, text=True,
                         cwd="/mnt/c").stdout.strip()
    return Path(sh("wslpath", out))


def powershell(command):
    return subprocess.run(["powershell.exe", "-NoProfile", "-Command", command],
                          capture_output=True, text=True).stdout.strip()


def metadata(run_id, args):
    jar = SH3D_HOME / "lib/SweetHome3D.jar"
    props = subprocess.run(["unzip", "-p", str(jar), "com/eteks/sweethome3d/package.properties"],
                           capture_output=True, text=True, errors="replace").stdout
    version = next((l.split("=", 1)[1].strip() for l in props.splitlines()
                    if l.startswith("SweetHome3D.applicationVersion")), "?")
    return {
        "runId": run_id,
        "started": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "cpu": powershell("(Get-CimInstance Win32_Processor).Name"),
        "logicalProcessors": powershell("(Get-CimInstance Win32_Processor).NumberOfLogicalProcessors"),
        "ramGB": powershell("[math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory/1GB)"),
        "windows": powershell("(Get-CimInstance Win32_OperatingSystem).Caption + ' ' + (Get-CimInstance Win32_OperatingSystem).Version"),
        "sh3dVersion": version,
        "sh3dHome": str(SH3D_HOME),
        "jvmArgs": f"-Xmx{args.xmx} (photo dialog path: home clone, empty selection, stored camera)",
        "imageShape": "square size x size, as in the 2018 SH3D benchmark",
        "timeoutPerRun_s": args.timeout,
        "configs": [{"id": c[0], "engine": c[1], "quality": c[2], "dialogLevel": c[3]} for c in CONFIGS],
    }


def done_runs(results):
    if not results.exists():
        return set()
    with results.open(newline="", encoding="utf-8") as f:
        return {(r["scene"], r["config"], r["size"]) for r in csv.DictReader(f) if r["status"] == "ok"}


def kill_windows_pid(pidfile):
    if pidfile.exists():
        pid = pidfile.read_text().strip()
        if pid.isdigit():
            subprocess.run(["taskkill.exe", "/PID", pid, "/T", "/F"], capture_output=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", default="phase0-baseline")
    ap.add_argument("--smoke", action="store_true", help="example7, 360 px, SunFlow level 3 only")
    ap.add_argument("--timeout", type=int, default=3 * 3600, help="seconds per render")
    ap.add_argument("--xmx", default="8g")
    ap.add_argument("--scenes", help="comma-separated scene ids (default: all required)")
    ap.add_argument("--sizes", help="comma-separated sizes in px (default: 360,720,1024)")
    args = ap.parse_args()

    scenes = [s for s in json.loads((REPO / "golden/scenes.json").read_text())["scenes"] if s["required"]]
    configs, sizes = CONFIGS, SIZES
    if args.scenes:
        wanted = args.scenes.split(",")
        scenes = [s for s in scenes if s["id"] in wanted]
    if args.sizes:
        sizes = [int(x) for x in args.sizes.split(",")]
    if args.smoke:
        args.run_id += "-smoke"
        scenes = [s for s in scenes if s["id"] == "example7"]
        configs, sizes = CONFIGS[:1], SIZES[:1]
    for s in scenes:
        if not (REPO / "golden/scenes" / s["file"]).exists():
            sys.exit(f"missing golden/scenes/{s['file']}: run python3 golden/fetch.py")

    out = REPO / "out/bench" / args.run_id
    (out / "images").mkdir(parents=True, exist_ok=True)
    (out / "logs").mkdir(exist_ok=True)
    work = windows_temp() / "sunroom-bench" / args.run_id
    (work / "scenes").mkdir(parents=True, exist_ok=True)
    (work / "classes").mkdir(exist_ok=True)

    # Compile against the installed SH3D jars, for the bundled Java 11 runtime
    cp_jars = [SH3D_HOME / "lib/SweetHome3D.jar"] + sorted((SH3D_HOME / "lib/java3d-1.6").glob("*.jar"))
    subprocess.run([str(JAVAC), "--release", "11", "-d", str(work / "classes"),
                    "-cp", ":".join(map(str, cp_jars)), str(REPO / "bench/BenchRender.java")], check=True)
    # Scenes on the Windows disk, so model loading does not go through the WSL file share
    for s in scenes:
        target = work / "scenes" / s["file"]
        if not target.exists():
            shutil.copy2(REPO / "golden/scenes" / s["file"], target)

    meta_path = out / "metadata.json"
    if not meta_path.exists():
        meta_path.write_text(json.dumps(metadata(args.run_id, args), indent=2) + "\n")
    results = out / "results.csv"
    new_file = not results.exists()
    done = done_runs(results)
    classpath = ";".join([win(SH3D_HOME / "lib") + "\\*", win(SH3D_HOME / "lib/java3d-1.6") + "\\*",
                          win(work / "classes")])
    libpath = win(SH3D_HOME / "lib/java3d-1.6") + ";" + win(SH3D_HOME / "lib/yafaray")

    matrix = [(size, s, c) for size in sizes for s in scenes for c in configs]
    with results.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        if new_file:
            writer.writeheader()
        for i, (size, s, (cid, engine, quality, level)) in enumerate(matrix, 1):
            key = (s["id"], cid, str(size))
            if key in done:
                continue
            name = f"{s['id']}_{cid}_{size}"
            result, image = work / f"{name}.json", work / f"{name}.png"
            for stale in (result, image, Path(str(result) + ".pid")):
                stale.unlink(missing_ok=True)
            cmd = [str(JAVAW), f"-Xmx{args.xmx}",  # not headless: Java 3D throws HeadlessException (MasterControl.loadLibraries)
                   f"-Djava.library.path={libpath}", "-Djogamp.gluegen.UseTempJarCache=false",
                   "-cp", classpath, "BenchRender",
                   "--scene", win(work / "scenes" / s["file"]), "--engine", engine, "--quality", quality,
                   "--size", str(size), "--out", win(image), "--result", win(result)]
            print(f"[{i}/{len(matrix)}] {name} ...", end=" ", flush=True)
            started = time.time()
            note = ""
            try:
                subprocess.run(cmd, timeout=args.timeout, cwd=str(SH3D_HOME))
            except subprocess.TimeoutExpired:
                kill_windows_pid(Path(str(result) + ".pid"))
                note = f"timeout after {args.timeout} s"
            row = {"scene": s["id"], "config": cid, "engine": engine, "level": level, "size": size, "note": note}
            if result.exists():
                r = json.loads(result.read_text(encoding="utf-8"))
                row.update({k: r.get(k, "") for k in ("status", "load_s", "render_s", "peak_memory_mb",
                                                      "cpus", "camera", "lens", "java")})
                if r.get("status") != "ok":
                    (out / "logs" / f"{name}.txt").write_text(r.get("error", ""), encoding="utf-8")
                    row["note"] = (r.get("error", "").splitlines() or [""])[0][:200]
            else:
                row["status"] = "timeout" if note else "crashed"
            if image.exists():
                shutil.copy2(image, out / "images" / image.name)
                row["image"] = f"images/{image.name}"
            writer.writerow(row)
            f.flush()
            print(f"{row['status']} render {row.get('render_s', '')} s (wall {time.time() - started:.0f} s)", flush=True)


if __name__ == "__main__":
    main()
