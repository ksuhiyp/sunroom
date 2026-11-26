# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Stop-glass spike driver (WSL side; run with render-core/.venv/bin/python). Copies each case package into the run
folder once, works out per glow primitive the shadow factor archglass gives today, renders every variant on the Windows
GPU under the GPU lock with worker.py, and moves the outputs into <run>/<case>/<variant>/.

    driver.py RUN_FOLDER [--cases a,b] [--variants V0,V1,V2,V2b] [--ior 1.0] [--tag SUFFIX]
"""
import argparse
import json
import math
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
LOCK = HERE.parent / "gpu.lock"
COMPARE = Path("/mnt/c/Users/Suhayb/AppData/Local/Sunroom/compare")
PYTHON = Path("/mnt/c/Users/Suhayb/AppData/Local/Sunroom/renderer/python/python.exe")
CAL = COMPARE / "20261126-004750-calibration"
CASES = {
    "e7-day": COMPARE / "20261126-005636/example7-lamps-day/gpu/scene.sh3d_render.json",
    "e7-night": COMPARE / "20261126-005636/example7-lamps-night/gpu/scene.sh3d_render.json",
    "hanging": COMPARE / "plan4-glow2-20261124-160734/views/hanging/scene.sh3d_render.json",
    "uplight": COMPARE / "plan4-glow2-20261124-160734/views/uplight/scene.sh3d_render.json",
    "calib-lamp-bare": CAL / "calib-lamp-bare/gpu/scene.sh3d_render.json",
    "calib-lamp-glass": CAL / "calib-lamp-glass/gpu/scene.sh3d_render.json",
    "calib-lamp-glass-opaque": CAL / "calib-lamp-glass-opaque/gpu/scene.sh3d_render.json",
    "calib-lamp-shade": CAL / "calib-lamp-shade/gpu/scene.sh3d_render.json",
}
MOVED = ("final.png", "final.npz", "final.exr", "preview.png", "renderer.log", "albedo.exr", "normal.exr", "measure.npz")


def win(path: Path) -> str:
    return subprocess.run(["wslpath", "-w", str(path)], capture_output=True, check=True, text=True).stdout.strip()


def fresnel(eta, cosi):  # LuxCore's FresnelCauchy_Evaluate (FrDiel2)
    entering = cosi > 0
    sint2 = (1 / eta ** 2 if entering else eta ** 2) * max(0.0, 1 - cosi * cosi)
    if sint2 >= 1:
        return 1.0
    cost = math.sqrt(max(0.0, 1 - sint2))
    e = eta if entering else 1 / eta
    c = abs(cosi)
    rpar = (cost - e * c) / (cost + e * c)
    rperp = (c - e * cost) / (c + e * cost)
    return (rpar * rpar + rperp * rperp) / 2


def arch_factor(ntc, costheta):
    """ArchGlassMaterial_EvalSpecularTransmission / kt: 1 entering (fixedDir on the normal's side), else 1 - (1 + (1 -
    ce)^2) ce with ce the exiting Fresnel term. On a shadow ray the mean of the pass-through is this x kt."""
    if costheta > 0:
        return 1.0
    ce = fresnel(ntc, -costheta)
    return 1 - (1 + (1 - ce) ** 2) * ce


def glow_factors(json_path: Path) -> tuple[dict, list]:
    """{g<prim>: the light-weighted archglass shadow factor} (a shadow ray from outside towards the glow's source(s),
    weighted by the solid angle each triangle subtends at the source) and a description per glow."""
    from sunroom_render import lamps
    from sunroom_render.config import load_config
    from sunroom_render.contract import load_package
    from sunroom_render.materials import material_props
    tunables = load_config().tunables
    pkg = load_package(json_path)
    plans, covers = lamps.plan_lamps(pkg, tunables)
    glows = lamps.plan_glows(pkg, plans, covers, tunables)
    lights = pkg.render["lights"].get("point", [])
    efficacy = float(tunables["lightUnits"]["luminousEfficacy_lm_per_W"])
    mats = pkg.gltf.json.get("materials", [])
    factors, info = {}, []
    for g in glows:
        prim = pkg.gltf.primitives[g.primitive]
        name = f"g{g.primitive}"
        props = material_props(name, {} if prim.material is None else mats[prim.material], {}, tunables)
        kind = props.get(f"scene.materials.{name}.type")
        ior = float(props.get(f"scene.materials.{name}.interiorior") or 1.5)
        tris = prim.positions[prim.indices[g.triangles]].astype(np.float64)
        cross = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
        area = 0.5 * np.linalg.norm(cross, axis=1)
        normals = (prim.normals[prim.indices[g.triangles]].astype(np.float64).sum(axis=1)
                   if prim.normals is not None else cross.copy())
        normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-12)
        source = np.mean([lights[i]["position"] for i in g.sources], axis=0)
        d = tris.mean(axis=1) - source
        dist = np.linalg.norm(d, axis=1)
        dh = d / dist[:, None]
        cos = (normals * dh).sum(axis=1)
        flat = cross / np.maximum(np.linalg.norm(cross, axis=1, keepdims=True), 1e-12)
        solid = area * np.abs((flat * dh).sum(axis=1)) / np.maximum(dist ** 2, 1e-12)
        fac = np.array([arch_factor(ior, c) for c in cos]) if kind == "archglass" else np.ones(len(cos))
        factor = float((fac * solid).sum() / solid.sum())
        factors[name] = factor
        total = float(area.sum())
        info.append({"name": name, "type": kind, "kt": props.get(f"scene.materials.{name}.kt"), "ior": ior,
                     "sources": list(g.sources), "power_W": g.power_W, "colour": list(g.colour), "area_m2": total,
                     "centroid": [float(v) for v in (tris.mean(axis=1) * area[:, None]).sum(axis=0) / total],
                     "shareFacingAway": float(solid[cos > 0].sum() / solid.sum()), "shadowFactor": factor,
                     "plannedRadiance": [c * g.power_W * efficacy / (math.pi * total) for c in g.colour]})
    for p in plans:
        if p.kind == lamps.BULB and not p.off and p.bulb_radius_m is not None:
            light = lights[p.index]
            r = p.bulb_radius_m
            info.append({"name": f"b{p.index}", "type": "bulb", "radius_m": r, "power_W": light["power_W"],
                         "colour": light["color"], "centroid": light["position"],
                         "plannedRadiance": [c * light["power_W"] * efficacy / (math.pi * 4 * math.pi * r * r)
                                             for c in light["color"]]})
    return factors, info


def copy_package(src: Path, folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    render = json.loads(src.read_text(encoding="utf-8"))
    for name in (src.name, render["gltf"]["uri"]):
        if not (folder / name).exists():
            shutil.copyfile(src.parent / name, folder / name)
    patches = src.parent / "patches.json"
    if not patches.exists():
        patches = src.parent.parent / "patches.json"
    if patches.exists() and not (folder.parent / "patches.json").exists():
        shutil.copyfile(patches, folder.parent / "patches.json")
    return folder / src.name


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    parser.add_argument("--cases", default=",".join(CASES))
    parser.add_argument("--variants", default="V0,V1,V2,V2b")
    parser.add_argument("--ior", type=float, default=1.0)
    parser.add_argument("--tag", default="")
    parser.add_argument("--seed", type=int, default=None, help="renderengine.seed for the run")
    parser.add_argument("--clamp", type=float, default=None, help="both firefly clamps for the run (0 = off)")
    args = parser.parse_args()
    run = args.run
    run.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(HERE / "worker.py", run / "worker.py")
    for case in args.cases.split(","):
        package = copy_package(CASES[case], run / case / "package")
        glows_file = run / case / "glows.json"
        if glows_file.exists():
            factors = json.loads(glows_file.read_text())["factors"]
        else:
            factors, info = glow_factors(package)
            glows_file.write_text(json.dumps({"factors": factors, "glows": info}, indent=1))
        info = json.loads(glows_file.read_text())["glows"]
        groups = {}
        for g in info:
            if g["type"] != "bulb":
                groups.setdefault(tuple(g["sources"]), []).append(g)
        inner = [g["name"] for members in groups.values() if len(members) > 1
                 for g in sorted(members, key=lambda g: g["area_m2"])[:-1]]  # all but the largest glass of a source
        for variant in args.variants.split(","):
            out = run / case / (variant + args.tag)
            out.mkdir(parents=True, exist_ok=True)
            setting = {"variant": variant.split("-")[0], "ior": args.ior, "factors": factors, "preset": None,
                       "denoise": None, "clamp": args.clamp, "seed": args.seed, "inner": inner}
            (out / "setting.json").write_text(json.dumps(setting), encoding="utf-8")
            command = ["flock", str(LOCK), str(PYTHON), "-X", "utf8", win(run / "worker.py"), win(package),
                       win(out / "setting.json")]
            print(f"driver: {case} {out.name}", file=sys.stderr, flush=True)
            started = time.time()
            with (out / "worker-stderr.log").open("wb") as stderr:
                proc = subprocess.run(command, cwd="/mnt/c", stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                      stderr=stderr)
            wall = time.time() - started
            lines = [l for l in proc.stdout.decode("utf-8", "replace").splitlines() if l.startswith("{")]
            done = json.loads(lines[-1]) if lines else {"type": "error", "message": f"no output (exit {proc.returncode})"}
            for name in MOVED:
                if (package.parent / name).exists():
                    shutil.move(package.parent / name, out / name)
            done["case"], done["folder"], done["wall_s"] = case, str(out), round(wall, 1)
            (out / "done.json").write_text(json.dumps(done, indent=1))
            with (run / "results.jsonl").open("a") as f:
                f.write(json.dumps({k: done.get(k) for k in ("case", "variant", "type", "device", "samples", "times",
                                                             "wall_s", "message", "notes")}) + "\n")
            print(f"driver: {case} {out.name} {done['type']} wall {wall:.0f}s "
                  f"{(done.get('times') or {}).get('render_s')}", file=sys.stderr, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
