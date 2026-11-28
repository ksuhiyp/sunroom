"""Throwaway CPU probe (BL-001 research): what the sky marker, ALPHA and INDIRECT_SPECULAR_TRANSMIT read behind
stop-glass, in a mirror, on open sky and on a floor, with the marker as today and with visibility.indirect.specular on."""
import sys
import time
from pathlib import Path

import numpy as np
import pyluxcore

W, H = 60, 30
WORK = Path(sys.argv[1])
WORK.mkdir(parents=True, exist_ok=True)


def quad(x0, x1, y, z0, z1):
    return [(x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1)], [(0, 1, 2), (0, 2, 3)]


def build(marker_specular: bool, extra_marker: bool):
    scene = pyluxcore.Scene()
    p = pyluxcore.Properties()
    vals = {
        "scene.camera.type": "perspective", "scene.camera.lookat.orig": [0.0, 0.0, 0.0],
        "scene.camera.lookat.target": [0.0, 1.0, 0.0], "scene.camera.up": [0.0, 0.0, 1.0],
        "scene.camera.fieldofview": 100.0,
        "scene.lights.sky.type": "sky2", "scene.lights.sky.dir": [0.3, 0.2, 0.9], "scene.lights.sky.turbidity": 3.0,
        "scene.lights.skymark.type": "constantinfinite", "scene.lights.skymark.color": [1e-4] * 3,
        "scene.lights.skymark.id": 1, "scene.lights.skymark.importance": 0.0,
        "scene.lights.skymark.visibility.indirect.diffuse.enable": False,
        "scene.lights.skymark.visibility.indirect.glossy.enable": False,
        "scene.lights.skymark.visibility.indirect.specular.enable": marker_specular,
        # stop-glass, as materials.stop_glass_props builds it (kt 0.6, shadow 0.6)
        "scene.materials.stop.type": "glass", "scene.materials.stop.kt": [0.6, 0.6, 0.6],
        "scene.materials.stop.kr": [0.0, 0.0, 0.0], "scene.materials.stop.interiorior": 1.0,
        "scene.materials.stop.exteriorior": 1.0, "scene.materials.stop.transparency.shadow": [0.6, 0.6, 0.6],
        "scene.materials.stop.id": 4243,
        "scene.materials.mir.type": "mirror", "scene.materials.mir.kr": [0.9, 0.9, 0.9],
        "scene.materials.floor.type": "matte", "scene.materials.floor.kd": [0.8, 0.8, 0.8],
    }
    if extra_marker:  # option (b): a second marker, group 2, seen after a specular event only
        vals |= {"scene.lights.skymark2.type": "constantinfinite", "scene.lights.skymark2.color": [1e-4] * 3,
                 "scene.lights.skymark2.id": 2, "scene.lights.skymark2.importance": 0.0,
                 "scene.lights.skymark2.visibility.indirect.diffuse.enable": False,
                 "scene.lights.skymark2.visibility.indirect.glossy.enable": False,
                 "scene.lights.skymark2.visibility.indirect.specular.enable": True}
    shapes = {"stop": quad(-2.4, -0.8, 2.0, -0.2, 1.6), "mir": quad(0.8, 2.4, 2.0, -0.2, 1.6),
              "floor": ([(-6, 0, -1), (6, 0, -1), (6, 6, -1), (-6, 6, -1)], [(0, 1, 2), (0, 2, 3)])}
    for name, (v, f) in shapes.items():
        scene.DefineMesh(name, v, f, None, None, None, None)
        vals |= {f"scene.objects.{name}.shape": name, f"scene.objects.{name}.material": name}
    for k, val in vals.items():
        p.Set(pyluxcore.Property(k, val))
    scene.Parse(p)
    return scene


def render(scene, extra_marker):
    outs = [("RGB", None), ("RADIANCE_GROUP", 1), ("ALPHA", None), ("EMISSION", None),
            ("INDIRECT_SPECULAR_TRANSMIT", None), ("INDIRECT_SPECULAR_REFLECT", None), ("MATERIAL_ID_MASK", 4243)]
    if extra_marker:
        outs.append(("RADIANCE_GROUP", 2))
    vals = {"renderengine.type": "PATHCPU", "sampler.type": "SOBOL", "batch.haltspp": 256,
            "film.width": W, "film.height": H, "path.pathdepth.total": 8}
    for i, (t, ident) in enumerate(outs):
        vals[f"film.outputs.{i}.type"] = t
        vals[f"film.outputs.{i}.filename"] = str(WORK / f"o{i}.exr")
        if ident is not None:
            vals[f"film.outputs.{i}.id"] = ident
    s = pyluxcore.Properties()
    for k, val in vals.items():
        s.Set(pyluxcore.Property(k, val))
    session = pyluxcore.RenderSession(pyluxcore.RenderConfig(s, scene))
    session.Start()
    while not session.HasDone():
        time.sleep(0.05)
        session.UpdateStats()
    session.Stop()
    film = session.GetFilm()

    def get(t, n=3, idx=0):
        a = np.zeros((H, W, n) if n > 1 else (H, W), dtype=np.float32)
        film.GetOutputFloat(getattr(pyluxcore.FilmOutputType, t), a, idx)
        return a[::-1]
    res = {"mark1": get("RADIANCE_GROUP", 3, 1)[..., 1] / 1e-4, "alpha": get("ALPHA", 1),
           "emission": get("EMISSION")[..., 1], "ist": get("INDIRECT_SPECULAR_TRANSMIT")[..., 1],
           "isr": get("INDIRECT_SPECULAR_REFLECT")[..., 1], "rgb": get("RGB")[..., 1],
           "stopmask": get("MATERIAL_ID_MASK", 1)}
    if extra_marker:
        res["mark2"] = get("RADIANCE_GROUP", 3, 2)[..., 1] / 1e-4
    del film, session
    return res


pyluxcore.Init(lambda msg: None)
regions = {"stop-glass": (slice(3, 11), slice(6, 15)), "open sky": (slice(3, 11), slice(26, 34)),
           "mirror": (slice(3, 11), slice(45, 54)), "floor": (slice(24, 30), slice(5, 55))}
for label, spec, extra in (("today (marker hidden from bounced rays)", False, False),
                           ("(a) marker visibility.indirect.specular true", True, False),
                           ("(b) second marker, group 2, specular only", False, True)):
    r = render(build(spec, extra), extra)
    print(f"== {label}")
    for name, (rows, cols) in regions.items():
        cells = " ".join(f"{k}={np.mean(v[rows, cols]):.4g}" + (f"(max {np.max(v[rows, cols]):.3g})" if k.startswith('mark') else "")
                         for k, v in r.items() if k != "rgb")
        print(f"  {name:10s} {cells}")
