# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
import math, sys, time
import numpy as np
import pyluxcore
pyluxcore.Init(lambda m: None)

def irradiance(elev_deg, sun=False):
    e = math.radians(elev_deg)
    d = [math.cos(e), 0.0, math.sin(e)]
    scene = pyluxcore.Scene()
    s = 1000.0
    scene.DefineMesh("plane", [(-s,-s,0),(s,-s,0),(s,s,0),(-s,s,0)], [(0,1,2),(0,2,3)], None, None, None, None)
    p = pyluxcore.Properties()
    p.Set(pyluxcore.Property("scene.camera.type", "perspective"))
    p.Set(pyluxcore.Property("scene.camera.lookat.orig", [0.0, 0.0, 1.0]))
    p.Set(pyluxcore.Property("scene.camera.lookat.target", [0.0, 0.0, 0.0]))
    p.Set(pyluxcore.Property("scene.camera.up", [0.0, 1.0, 0.0]))
    p.Set(pyluxcore.Property("scene.camera.fieldofview", 10.0))
    p.Set(pyluxcore.Property("scene.materials.white.type", "matte"))
    p.Set(pyluxcore.Property("scene.materials.white.kd", [1.0, 1.0, 1.0]))
    p.Set(pyluxcore.Property("scene.objects.plane.shape", "plane"))
    p.Set(pyluxcore.Property("scene.objects.plane.material", "white"))
    p.Set(pyluxcore.Property("scene.lights.sky.type", "sky2"))
    p.Set(pyluxcore.Property("scene.lights.sky.dir", d))
    p.Set(pyluxcore.Property("scene.lights.sky.turbidity", 6.0))
    if sun:
        p.Set(pyluxcore.Property("scene.lights.sun.type", "sun"))
        p.Set(pyluxcore.Property("scene.lights.sun.dir", d))
        p.Set(pyluxcore.Property("scene.lights.sun.turbidity", 6.0))
    scene.Parse(p)
    c = pyluxcore.Properties()
    for k, v in {"renderengine.type": "PATHCPU", "sampler.type": "SOBOL", "film.width": 16, "film.height": 16,
                 "film.outputs.0.type": "RGB", "film.outputs.0.filename": "x.exr", "batch.haltspp": 512,
                 "path.pathdepth.total": 2}.items():
        c.Set(pyluxcore.Property(k, v))
    cfg = pyluxcore.RenderConfig(c, scene)
    sess = pyluxcore.RenderSession(cfg)
    sess.Start()
    while not sess.HasDone():
        time.sleep(0.2); sess.UpdateStats()
    sess.Stop()
    film = sess.GetFilm()
    buf = np.zeros((16, 16, 3), dtype=np.float32)
    film.GetOutputFloat(pyluxcore.FilmOutputType.RGB, buf)
    rgb = buf.reshape(-1, 3).mean(0)
    return float(0.2126*rgb[0] + 0.7152*rgb[1] + 0.0722*rgb[2])

ref = irradiance(45.0)
for e in [45.0, 42.85, 30.0, 15.0, 10.0, 5.0, 3.87, 2.0, 0.5]:
    v = irradiance(e)
    print(f"sky only  elev {e:6.2f}  Y {v:10.4f}  /45deg {v/ref:7.4f}  EV {math.log2(v/ref):6.2f}", flush=True)
