import numpy as np, pyluxcore as lux

def box_mesh(scene, name, center, half, flip=False):
    cx, cy, cz = center
    pts = []
    for sx in (-1, 1):
        for sy in (-1, 1):
            for sz in (-1, 1):
                pts.append((cx + sx*half, cy + sy*half, cz + sz*half))
    idx = {(sx, sy, sz): i for i, (sx, sy, sz) in enumerate((a, b, c) for a in (-1, 1) for b in (-1, 1) for c in (-1, 1))}
    quads = [((-1,-1,-1),(1,-1,-1),(1,1,-1),(-1,1,-1)), ((-1,-1,1),(-1,1,1),(1,1,1),(1,-1,1)),
             ((-1,-1,-1),(-1,-1,1),(1,-1,1),(1,-1,-1)), ((-1,1,-1),(1,1,-1),(1,1,1),(-1,1,1)),
             ((-1,-1,-1),(-1,1,-1),(-1,1,1),(-1,-1,1)), ((1,-1,-1),(1,-1,1),(1,1,1),(1,1,-1))]
    tris = []
    for q in quads:
        a, b, c, d = [idx[v] for v in q]
        tris += [(a, b, c), (a, c, d)]
    if flip: tris = [(t[0], t[2], t[1]) for t in tris]
    scene.DefineMesh(name, [tuple(map(float, p)) for p in pts], [tuple(map(int, t)) for t in tris], None, None, None, None)

def render(props_dict, scene, spp, threads=4):
    p = lux.Properties()
    d = {"renderengine.type": "PATHCPU", "sampler.type": "SOBOL", "batch.haltspp": spp,
         "film.opencl.enable": False, "native.threads.count": threads,
         "path.pathdepth.total": 4, "film.imagepipelines.0.0.type": "TONEMAP_LINEAR",
         "film.imagepipelines.0.0.scale": 1.0}
    d.update(props_dict)
    for k, v in d.items():
        p.Set(lux.Property(k, v))
    cfg = lux.RenderConfig(p, scene)
    s = lux.RenderSession(cfg)
    s.Start()
    import time
    t0=time.time()
    while True:
        s.UpdateStats()
        if s.HasDone() or time.time()-t0>60: break
        time.sleep(0.05)
    s.Stop()
    return s

def out(session, kind, w, h, ch=3):
    f = session.GetFilm()
    a = np.zeros((h, w, ch), dtype=np.float32)
    f.GetOutputFloat(kind, a)
    return a

def sphere_mesh(scene, name, center, R, nlat=120, nlon=240):
    cx, cy, cz = center
    pts = []
    for i in range(nlat + 1):
        th = np.pi * i / nlat
        for j in range(nlon):
            ph = 2*np.pi*j/nlon
            pts.append((cx + R*np.sin(th)*np.cos(ph), cy + R*np.sin(th)*np.sin(ph), cz + R*np.cos(th)))
    tris = []
    for i in range(nlat):
        for j in range(nlon):
            a = i*nlon + j; b = i*nlon + (j+1) % nlon
            c = (i+1)*nlon + j; d = (i+1)*nlon + (j+1) % nlon
            tris += [(a, c, b), (b, c, d)]
    scene.DefineMesh(name, [tuple(map(float, p)) for p in pts], [tuple(map(int, t)) for t in tris], None, None, None, None)
