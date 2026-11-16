#!/usr/bin/env python3
"""Phase 0 throwaway (UC-02, AC-02-1, AC-02-2): render an ExportForLux export with pyluxcore.

    .venv-lux/bin/python bench/lux/render_lux.py out/lux/example7 --device gpu --size 1024 --spp 256

Converts to the scene contract's frame (metres, Z-up) and colour rule (sRGB -> linear),
renders with a fixed sample count, and writes <tag>.png, <tag>.npy (linear float image) and
<tag>.json (device, timings, VRAM, stats). Not the Phase 1 renderer: OBJ input, simplified
materials (contract section 5), point lights with SunFlow-parity watts (section 8), sun + sky2.
"""
import argparse
import json
import math
import re
import subprocess
import threading
import time
from pathlib import Path

import numpy as np
import pyluxcore

K_POINT_W = 240.0          # scene-contract section 8 (proposed constants)
EFFICACY = 13.3
LIN_D0 = ((0xD0 / 255 + 0.055) / 1.055) ** 2.4


def lin(c):
    """sRGB-encoded 0..1 -> linear (scene-contract section 3)."""
    c = np.asarray(c, dtype=np.float64)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def rgb_int(v):
    return np.array([(v >> 16) & 0xFF, (v >> 8) & 0xFF, v & 0xFF]) / 255.0


def to_c(p):
    """Java 3D cm (x, up, plan y) -> contract metres Z-up (x, -plan y, up)."""
    return (p[0] / 100.0, -p[2] / 100.0, p[1] / 100.0)


def parse_mtl(path):
    mats, cur = {}, None
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = line.strip().split(maxsplit=1)
        if not parts or parts[0].startswith("#"):
            continue
        key, rest = parts[0], (parts[1] if len(parts) > 1 else "")
        if key == "newmtl":
            cur = mats.setdefault(rest, {"Kd": (0.8, 0.8, 0.8), "Ns": 1.0, "d": 1.0, "illum": 2})
        elif cur is None:
            continue
        elif key in ("Kd", "Ks", "Ka"):
            cur[key] = tuple(float(x) for x in rest.split()[:3])
        elif key in ("Ns", "d", "Ni"):
            cur[key] = float(rest.split()[0])
        elif key == "illum":
            cur["illum"] = int(rest.split()[0])
        elif key == "map_Kd":
            cur["map_Kd"] = str((path.parent / rest).resolve())
    return mats


def parse_obj(path):
    """Returns {(group, material): (points Nx3, normals Nx3 | None, uvs Nx2 | None)} with one vertex per corner."""
    V, VT, VN = [], [], []
    faces = {}
    group, mat = "default", None
    with path.open(encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.startswith("v "):
                V.append([float(x) for x in line.split()[1:4]])
            elif line.startswith("vt "):
                VT.append([float(x) for x in line.split()[1:3]])
            elif line.startswith("vn "):
                VN.append([float(x) for x in line.split()[1:4]])
            elif line.startswith("f "):
                corners = [c.split("/") for c in line.split()[1:]]
                for i in range(1, len(corners) - 1):           # fan-triangulate
                    faces.setdefault((group, mat), []).append((corners[0], corners[i], corners[i + 1]))
            elif line.startswith(("g ", "o ")):
                group = line.split(maxsplit=1)[1].strip()
            elif line.startswith("usemtl "):
                mat = line.split(maxsplit=1)[1].strip()
    V, VT, VN = np.array(V or [[0, 0, 0]]), np.array(VT or [[0, 0]]), np.array(VN or [[0, 0, 1]])
    meshes = {}
    for key, tris in faces.items():
        flat = [c for t in tris for c in t]
        vi = np.array([int(c[0]) for c in flat]) - 1
        has_uv = all(len(c) > 1 and c[1] for c in flat)
        has_n = all(len(c) > 2 and c[2] for c in flat)
        pts = V[vi]
        nrm = VN[np.array([int(c[2]) for c in flat]) - 1] if has_n else None
        uv = VT[np.array([int(c[1]) for c in flat]) - 1] if has_uv else None
        meshes[key] = (pts, nrm, uv)
    return meshes


def j3d_to_c(arr, scale):
    out = np.empty_like(arr, dtype=np.float32)
    out[:, 0], out[:, 1], out[:, 2] = arr[:, 0] * scale, -arr[:, 2] * scale, arr[:, 1] * scale
    return out


def tuples(arr):
    return list(map(tuple, arr.tolist()))


def roughness(ns):
    return float(min(1.0, max(0.05, 1 - math.log(max(ns, 1.0)) / math.log(128))))


def material_props(name, m, opaque):
    p = pyluxcore.Properties()
    pre = f"scene.materials.{name}"
    kd = lin(m["Kd"])
    t = 0.0 if opaque else 1.0 - m.get("d", 1.0)       # Java 3D transparency (G4: walls/rooms opaque)
    if "map_Kd" in m:
        tex = f"{name}_tex"
        p.Set(pyluxcore.Property(f"scene.textures.{tex}.type", "imagemap"))
        p.Set(pyluxcore.Property(f"scene.textures.{tex}.file", m["map_Kd"]))
        p.Set(pyluxcore.Property(f"scene.textures.{tex}.gamma", 2.2))
        p.Set(pyluxcore.Property(f"scene.textures.{tex}.mapping.uvscale", [1.0, -1.0]))
        kd_ref = tex
    else:
        kd_ref = None
    if t > 0 and kd_ref is None:                          # T9: untextured transparent -> glass
        tint = t + (1 - t) * kd
        p.Set(pyluxcore.Property(f"{pre}.type", "glass"))
        p.Set(pyluxcore.Property(f"{pre}.kt", [float(x) for x in tint]))
        p.Set(pyluxcore.Property(f"{pre}.kr", [1.0, 1.0, 1.0]))
        p.Set(pyluxcore.Property(f"{pre}.interiorior", m.get("Ni", 1.55) if m.get("Ni", 0) > 1 else 1.55))
        return p
    if m.get("Ns", 1.0) > 1 and m.get("illum", 2) != 0:   # T8: shiny -> glossy, roughness per contract
        r = roughness(m["Ns"])
        p.Set(pyluxcore.Property(f"{pre}.type", "glossy2"))
        p.Set(pyluxcore.Property(f"{pre}.ks", [0.04, 0.04, 0.04]))
        p.Set(pyluxcore.Property(f"{pre}.uroughness", r))
        p.Set(pyluxcore.Property(f"{pre}.vroughness", r))
    else:
        p.Set(pyluxcore.Property(f"{pre}.type", "matte"))
    p.Set(pyluxcore.Property(f"{pre}.kd", kd_ref if kd_ref else [float(x) for x in kd]))
    if t > 0:                                             # T10: textured transparency -> opacity
        p.Set(pyluxcore.Property(f"{pre}.transparency", float(1 - t)))
    return p


class VramSampler(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.peak, self.running = 0, True

    @staticmethod
    def used_mb():
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True).stdout.strip()
        return int(out.splitlines()[0]) if out else -1

    def run(self):
        while self.running:
            self.peak = max(self.peak, self.used_mb())
            time.sleep(0.5)


LOG_LINES = []


def luxcore_log(message):          # named function: an inline lambda crashes pyluxcore at exit
    LOG_LINES.append(message)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("export_dir")
    ap.add_argument("--device", choices=["gpu", "cpu"], default="gpu")
    ap.add_argument("--size", type=int, default=1024)
    ap.add_argument("--spp", type=int, default=256)
    ap.add_argument("--optix", type=int, choices=[0, 1], default=1)
    ap.add_argument("--tag", default=None)
    ap.add_argument("--denoise", action="store_true", help="Intel OIDN in the image pipeline (bundled CPU device)")
    ap.add_argument("--native-threads", type=int, default=None,
                    help="PATHOCL CPU helper threads (LuxCore default: one per core, i.e. hybrid); 0 = GPU only")
    args = ap.parse_args()
    d = Path(args.export_dir)
    tag = args.tag or f"{args.device}_{args.size}_{args.spp}spp" + ("_oidn" if args.denoise else "")
    info = json.loads((d / "scene.json").read_text())

    pyluxcore.Init(luxcore_log)
    t_parse = time.time()
    mats = parse_mtl(d / "scene.mtl") if (d / "scene.mtl").exists() else {}
    meshes = parse_obj(d / "scene.obj")
    scene = pyluxcore.Scene()
    props = pyluxcore.Properties()
    defined = set()
    triangles = 0
    for i, ((group, mname), (pts, nrm, uv)) in enumerate(meshes.items()):
        opaque = group.startswith(("wall", "room", "ground"))
        mat_id = f"m{abs(hash((mname, opaque))) % 10**9}"
        if mat_id not in defined:
            props.Set(material_props(mat_id, mats.get(mname, {"Kd": (0.8, 0.8, 0.8)}), opaque))
            defined.add(mat_id)
        n = len(pts) // 3
        triangles += n
        tri = np.arange(n * 3, dtype=np.int32).reshape(n, 3)
        # pyluxcore 2.10.1 DefineMesh accepts only lists of tuples (not numpy arrays or lists of lists)
        scene.DefineMesh(f"mesh{i}", tuples(j3d_to_c(pts, 0.01)), tuples(tri),
                         tuples(j3d_to_c(nrm, 1.0)) if nrm is not None else None,
                         tuples(uv) if uv is not None else None, None, None)
        props.Set(pyluxcore.Property(f"scene.objects.obj{i}.shape", f"mesh{i}"))
        props.Set(pyluxcore.Property(f"scene.objects.obj{i}.material", mat_id))

    # Point lights: SunFlow-parity watts (scene-contract section 8)
    home_light = lin(rgb_int(info["lightColor"])) / LIN_D0
    for i, l in enumerate(info["lights"]):
        colour = lin(rgb_int(l["color"])) * home_light
        m = float(colour.max()) or 1.0
        pre = f"scene.lights.p{i}"
        props.Set(pyluxcore.Property(f"{pre}.type", "point"))
        props.Set(pyluxcore.Property(f"{pre}.position", list(to_c(l["pos"]))))
        props.Set(pyluxcore.Property(f"{pre}.color", [float(x) for x in colour / m]))
        props.Set(pyluxcore.Property(f"{pre}.power", K_POINT_W * l["power"] ** 2 * m))
        props.Set(pyluxcore.Property(f"{pre}.efficency", EFFICACY))
    # Sun + sky2 by day (G12: sin(elevation) > TH-11)
    th11 = json.loads(Path("config/thresholds.json").read_text())["thresholds"]["TH-11"]["value"]
    sd = info["sun"]["dir"]
    sun_c = [sd[0], -sd[2], sd[1]]
    if sd[1] > th11:
        for name, typ in (("sun", "sun"), ("sky", "sky2")):
            props.Set(pyluxcore.Property(f"scene.lights.{name}.type", typ))
            props.Set(pyluxcore.Property(f"scene.lights.{name}.dir", sun_c))
            props.Set(pyluxcore.Property(f"scene.lights.{name}.turbidity", 6.0))
    # Camera (scene-contract section 6)
    cam = info["camera"]
    eye = to_c(cam["eye"])
    fwd = np.array([cam["forward"][0], -cam["forward"][2], cam["forward"][1]])
    right = np.array([-math.cos(cam["yaw"]), math.sin(cam["yaw"]), 0.0])
    up = np.cross(right, fwd)
    props.Set(pyluxcore.Property("scene.camera.type", "perspective"))
    props.Set(pyluxcore.Property("scene.camera.lookat.orig", list(eye)))
    props.Set(pyluxcore.Property("scene.camera.lookat.target", [float(x) for x in np.array(eye) + fwd]))
    props.Set(pyluxcore.Property("scene.camera.up", [float(x) for x in up]))
    props.Set(pyluxcore.Property("scene.camera.fieldofview", cam["hfovDeg"]))  # square image: h = v
    scene.Parse(props)
    parse_s = time.time() - t_parse

    out = Path(d) / tag
    cfg = pyluxcore.Properties()
    pipeline = (["INTEL_OIDN"] if args.denoise else []) + ["TONEMAP_AUTOLINEAR", "GAMMA_CORRECTION"]
    for k, v in {
        "renderengine.type": "PATHOCL" if args.device == "gpu" else "PATHCPU",
        "sampler.type": "SOBOL",
        "batch.haltspp": args.spp,
        "path.pathdepth.total": 12, "path.pathdepth.diffuse": 6, "path.pathdepth.glossy": 6,
        "path.pathdepth.specular": 12,
        "film.width": args.size, "film.height": args.size,
        "film.outputs.0.type": "RGB_IMAGEPIPELINE", "film.outputs.0.filename": f"{out}.png",
        "film.outputs.1.type": "RGB", "film.outputs.1.filename": f"{out}.exr",
    }.items():
        cfg.Set(pyluxcore.Property(k, v))
    if args.denoise:
        # OIDN uses albedo and normal guides only when these film channels exist; without them it
        # blurs textures (seen on the fireplace bricks at 64 spp).
        cfg.Set(pyluxcore.Property("film.outputs.2.type", "ALBEDO"))
        cfg.Set(pyluxcore.Property("film.outputs.2.filename", f"{out}_albedo.exr"))
        cfg.Set(pyluxcore.Property("film.outputs.3.type", "AVG_SHADING_NORMAL"))
        cfg.Set(pyluxcore.Property("film.outputs.3.filename", f"{out}_normal.exr"))
    for i, plugin in enumerate(pipeline):
        cfg.Set(pyluxcore.Property(f"film.imagepipelines.0.{i}.type", plugin))
        if plugin == "GAMMA_CORRECTION":
            cfg.Set(pyluxcore.Property(f"film.imagepipelines.0.{i}.value", 2.2))
    if args.device == "gpu":
        devices = pyluxcore.GetOpenCLDeviceList()
        cfg.Set(pyluxcore.Property("opencl.cpu.use", False))
        cfg.Set(pyluxcore.Property("opencl.gpu.use", True))
        cfg.Set(pyluxcore.Property("opencl.devices.select",
                                   "".join("1" if "GPU" in dev[1] else "0" for dev in devices)))
        cfg.Set(pyluxcore.Property("context.cuda.optix.enable", bool(args.optix)))
        if args.optix:
            # AUTO builds a plain BVH even with OptiX enabled; ask for the OptiX accelerator (RT cores)
            cfg.Set(pyluxcore.Property("accelerator.type", "OPTIX"))
        if args.native_threads is not None:
            cfg.Set(pyluxcore.Property("opencl.native.threads.count", args.native_threads))
    config = pyluxcore.RenderConfig(cfg, scene)
    session = pyluxcore.RenderSession(config)

    vram = VramSampler()
    vram_base = VramSampler.used_mb()
    vram.start()
    t0 = time.time()
    session.Start()
    first_sample_s = None
    while True:
        time.sleep(0.2)
        session.UpdateStats()
        stats = session.GetStats()
        if first_sample_s is None and stats.Get("stats.renderengine.pass").GetInt() > 0:
            first_sample_s = time.time() - t0
        if session.HasDone():
            break
    render_s = time.time() - t0
    vram.running = False
    session.Stop()
    film = session.GetFilm()
    t_pipe = time.time()
    film.Save()                       # runs the image pipeline (incl. OIDN when enabled) and writes files
    pipeline_s = time.time() - t_pipe
    buf = np.zeros((args.size, args.size, 3), dtype=np.float32)
    film.GetOutputFloat(pyluxcore.FilmOutputType.RGB_IMAGEPIPELINE, buf)
    np.save(f"{out}.npy", buf)

    stats_keys = {k: stats.Get(k).GetString() for k in stats.GetAllNames()
                  if any(s in k for s in ("device", "memory", "samplesec", "pass", "trianglecount", "elapsedtime"))}
    driver = subprocess.run(["nvidia-smi", "--query-gpu=name,driver_version,memory.total", "--format=csv,noheader"],
                            capture_output=True, text=True).stdout.strip()
    result = {
        "tag": tag, "luxcore": pyluxcore.Version(), "engine": "PATHOCL" if args.device == "gpu" else "PATHCPU",
        "device": args.device, "optix": bool(args.optix) if args.device == "gpu" else None,
        "gpu": driver, "size": args.size, "spp": args.spp,
        "triangles": triangles, "pointLights": len(info["lights"]), "sun": sd[1] > th11,
        "sceneBuild_s": round(parse_s, 2), "firstSample_s": round(first_sample_s or -1, 2),
        "render_s": round(render_s, 2), "denoise": args.denoise, "pipelineAndSave_s": round(pipeline_s, 2),
        "total_s": round(render_s + pipeline_s, 2),
        "vramBaseline_mb": vram_base, "vramPeak_mb": vram.peak, "vramUsedByRender_mb": vram.peak - vram_base,
        "stats": stats_keys,
        "luxcoreLogTail": [l for l in LOG_LINES if re.search(r"(?i)error|warn|optix|cuda|compil|device", l)][-40:],
    }
    Path(f"{out}.json").write_text(json.dumps(result, indent=2))
    Path(f"{out}.log").write_text("\n".join(LOG_LINES))
    print(json.dumps({k: v for k, v in result.items() if k not in ("stats", "luxcoreLogTail")}, indent=2))


if __name__ == "__main__":
    main()
