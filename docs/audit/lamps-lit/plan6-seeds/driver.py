# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Plan 6 Task 11 driver (adapted from docs/audit/lamps-lit/stop-glass/driver.py): copies a case's package from a comparison or
calibration run into the seeds folder once, renders each variant on the Windows GPU with the installed renderer (0.7.0) and
`worker.py`, one job at a time under flock (`FOLDER/gpu.lock`), and moves the outputs into <folder>/<case>/<variant>[-s<seed>]/.
WSL, `render-core/.venv/bin/python`; the folder is on a Windows drive (the renderer cannot read `\\\\wsl.localhost`).

    driver.py FOLDER SOURCE_RUN CASE [--variants V0,V1] [--seeds 2,3,4,5 | --seeds default] [--clamp V]

The commands of the Plan 6 figures (Task 11; C = %LOCALAPPDATA%\\Sunroom\\compare, as /mnt/c/Users/<user>/AppData/Local/Sunroom/compare):
  [TH-50] 5-seed rule, `calib-lamp-bare` (glow off V0 and shipped glow V1 at renderer seeds 2 to 5; the default seed is the
  calibration run's own `gpu\\` and `gpu-noglow\\`; then `seeds_analyse.py`):
    driver.py C/plan6-seeds-20261127-044922 C/20261127-035856-calibration calib-lamp-bare --variants V0,V1 --seeds 2,3,4,5
  [TH-54] matte-black, clamp-off reference of `calib-lamp-glass` (Plan 4's reference: every glow drawn matte black, still
  glowing; its folder is C/plan6-seeds-20261127-044922/calib-lamp-glass/VP, read by `glow_at_plan.py --reference`):
    driver.py C/plan6-seeds-20261127-044922 C/20261127-035856-calibration calib-lamp-glass --variants VP --seeds default --clamp 0
  Tiny Flat's pendant (`tiny_views.py` makes the source folder `C/plan6-seeds-.../tiny-views`):
    driver.py C/plan6-seeds-20261127-044922 C/plan6-seeds-20261127-044922/tiny-views tiny-bulbs-day --variants V0,V1 --seeds default
    (and `tiny-bulbs-night`)
"""
import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PYTHON = Path("/mnt/c/Users/Suhayb/AppData/Local/Sunroom/renderer/python/python.exe")
MOVED = ("final.png", "final.npz", "final.exr", "preview.png", "renderer.log", "albedo.exr", "normal.exr", "measure.npz")


def win(path: Path) -> str:
    return subprocess.run(["wslpath", "-w", str(path)], capture_output=True, check=True, text=True).stdout.strip()


def copy_package(source: Path, folder: Path) -> Path:
    """source: <run>/<case>/gpu; the package goes to <folder>/package/ (and the patches file beside it)."""
    package = folder / "package"
    package.mkdir(parents=True, exist_ok=True)
    src = source / "scene.sh3d_render.json"
    render = json.loads(src.read_text(encoding="utf-8"))
    for name in (src.name, render["gltf"]["uri"]):
        if not (package / name).exists():
            shutil.copyfile(source / name, package / name)
    for patches in (source / "patches.json", source.parent / "patches.json"):
        if patches.exists() and not (folder / "patches.json").exists():
            shutil.copyfile(patches, folder / "patches.json")
    return package / src.name


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("source_run", type=Path)
    parser.add_argument("case")
    parser.add_argument("--variants", default="V0,V1")
    parser.add_argument("--seeds", default="default")
    parser.add_argument("--clamp", type=float, default=None)
    args = parser.parse_args()
    args.folder.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(HERE / "worker.py", args.folder / "worker.py")
    lock = args.folder / "gpu.lock"
    case_dir = args.folder / args.case
    package = copy_package(args.source_run / args.case / "gpu", case_dir)
    for seed in args.seeds.split(","):
        for variant in args.variants.split(","):
            tag = "" if seed == "default" else f"-s{seed}"
            out = case_dir / (variant + tag)
            out.mkdir(parents=True, exist_ok=True)
            setting = {"variant": variant, "seed": None if seed == "default" else int(seed), "clamp": args.clamp,
                       "preset": None, "denoise": None}
            (out / "setting.json").write_text(json.dumps(setting), encoding="utf-8")
            command = ["flock", str(lock), str(PYTHON), "-X", "utf8", win(args.folder / "worker.py"), win(package),
                       win(out / "setting.json")]
            print(f"driver: {args.case} {out.name}", file=sys.stderr, flush=True)
            started = time.time()
            with (out / "worker-stderr.log").open("wb") as stderr:
                proc = subprocess.run(command, cwd="/mnt/c", stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=stderr)
            wall = time.time() - started
            lines = [l for l in proc.stdout.decode("utf-8", "replace").splitlines() if l.startswith("{")]
            done = json.loads(lines[-1]) if lines else {"type": "error", "message": f"no output (exit {proc.returncode})"}
            for name in MOVED:
                if (package.parent / name).exists():
                    shutil.move(package.parent / name, out / name)
            done["case"], done["folder"], done["wall_s"] = args.case, str(out), round(wall, 1)
            (out / "done.json").write_text(json.dumps(done, indent=1))
            print(f"driver: {args.case} {out.name} {done['type']} wall {wall:.0f}s samples {done.get('samples')} "
                  f"{(done.get('times') or {}).get('render_s')}", file=sys.stderr, flush=True)
            if done["type"] != "done":
                print(f"driver: FAILED {done.get('message')}", file=sys.stderr, flush=True)
                return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
