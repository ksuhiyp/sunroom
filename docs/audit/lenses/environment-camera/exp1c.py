FILT="BOX"; FW=0.001
import sys, numpy as np, pyluxcore as lux
from lib import *
O = np.array([1.0, 2.0, 3.0])
def build(cam_props):
    sc = lux.Scene()
    sphere_mesh(sc, "room", O, 50.0)
    p = lux.Properties()
    p.SetFromString("scene.materials.m.type = matte\nscene.materials.m.kd = 0.5 0.5 0.5\nscene.objects.o.shape = room\nscene.objects.o.material = m\n")
    p.SetFromString("scene.lights.l.type = constantinfinite\nscene.lights.l.color = 1 1 1\n")
    for k, v in cam_props.items():
        p.Set(lux.Property(k, v))
    sc.Parse(p)
    return sc

def run(cam, W, H, spp=64):
    sc = build(cam)
    s = render({"film.width": W, "film.height": H, "film.filter.type": FILT, "film.filter.width": FW,
                "film.outputs.0.type": "POSITION", "film.outputs.0.filename": "/tmp/x_pos.exr",
                "film.outputs.1.type": "RGB", "film.outputs.1.filename": "/tmp/x_rgb.exr"}, sc, spp)
    P = out(s, lux.FilmOutputType.POSITION, W, H)
    s.Stop()
    return P

def basis(fwd, up):
    fwd = np.array(fwd, float); fwd /= np.linalg.norm(fwd)
    right = np.cross(fwd, up); right /= np.linalg.norm(right)
    nup = np.cross(right, fwd)
    return right, nup, fwd

def formula(W, H, degrees, variant):
    # returns camera-space dirs for pixel centres; rows are bottom-up (row index = filmY floor)
    ys, xs = np.mgrid[0:H, 0:W]
    fx = xs + 0.5; fy = ys + 0.5
    if variant == "cpu":
        th = np.pi*(H - fy - 1)/H
    else:
        th = np.pi*(H - fy)/H
    ph = np.radians((360-degrees)/2 + degrees*fx/W)
    return np.stack([-np.sin(th)*np.sin(ph), np.cos(th), -np.sin(th)*np.cos(ph)], -1)

def angerr(d_meas, d_pred):
    d_meas = d_meas/np.linalg.norm(d_meas, axis=-1, keepdims=True)
    c = np.clip((d_meas*d_pred).sum(-1), -1, 1)
    return np.degrees(np.arccos(c))

fwd = (0.3, 1.0, 0.6); up = (0, 0, 1)
right, nup, f = basis(fwd, up)
print("our right,up,fwd (right-handed fwd x up):", right, nup, f)
for deg in (180.0,):
    W = 64 if deg == 360 else 32; H = 32
    cam = {"scene.camera.type": "environment", "scene.camera.lookat.orig": [float(x) for x in O], "scene.camera.lookat.target": [float(x) for x in (O + np.array(fwd))],
           "scene.camera.up": list(up), "scene.camera.environment.degrees": deg}
    P = run(cam, W, H)
    d = P - O
    # to camera space using candidate basis
    for sgn in (+1, -1):
        cs = np.stack([sgn*(d*right).sum(-1), (d*nup).sum(-1), (d*f).sum(-1)], -1)
        for variant in ("cpu", "gpu"):
            e = angerr(cs, formula(W, H, deg, variant))
            inner = e[2:-2]  # skip edge rows
            print(f"deg={deg} xsign={sgn:+d} variant={variant}: mean err {inner.mean():.2f} deg, median {np.median(inner):.2f}, max {inner.max():.2f}")
    np.save(f"pos_{int(deg)}.npy", P)
