import sys; sys.path.insert(0,'.')
import numpy as np, pyluxcore as lux
from lib import *
def room(cam):
    sc=lux.Scene(); box_mesh(sc,"walls",(0,0,0),2.0)
    # lamp: small box at one side, emissive
    box_mesh(sc,"lamp",(1.2,0.5,0.3),0.2)
    p=lux.Properties()
    p.SetFromString("""scene.materials.wall.type = matte
scene.materials.wall.kd = 0.6 0.5 0.4
scene.materials.lampm.type = matte
scene.materials.lampm.kd = 0.0 0.0 0.0
scene.materials.lampm.emission = 20 20 20
scene.materials.lampm.emission.id = 1
scene.objects.w.shape = walls
scene.objects.w.material = wall
scene.objects.l.shape = lamp
scene.objects.l.material = lampm
scene.lights.pt.type = point
scene.lights.pt.position = -0.5 0.5 1.0
scene.lights.pt.color = 1 1 1
scene.lights.pt.power = 800
scene.lights.pt.id = 0
""")
    for k,v in cam.items(): p.Set(lux.Property(k,v))
    sc.Parse(p); return sc
def cam(deg, ctype="environment"):
    c={"scene.camera.type":ctype,"scene.camera.lookat.orig":[0.,-0.5,0.],"scene.camera.lookat.target":[0.,0.5,0.],"scene.camera.up":[0.,0.,1.]}
    if ctype=="environment": c["scene.camera.environment.degrees"]=deg
    return c
outs=["RGB_IMAGEPIPELINE","RGB","ALBEDO","DIRECT_DIFFUSE","EMISSION","INDIRECT_DIFFUSE","AVG_SHADING_NORMAL","RADIANCE_GROUP"]
def props(W,H,extra={}):
    d={"film.width":W,"film.height":H}
    for i,o in enumerate(outs):
        d[f"film.outputs.{i}.type"]=o; d[f"film.outputs.{i}.filename"]=f"/tmp/x_{o}.exr"
    d["film.outputs.0.index"]=0
    d["film.outputs.7.id"]=0
    d["film.imagepipelines.1.0.type"]="INTEL_OIDN"; d["film.imagepipelines.1.0.sharpness"]=0.0
    d.update(extra); return d
K=lux.FilmOutputType
def getall(s,W,H):
    f=s.GetFilm(); r={}
    for o in outs:
        a=np.zeros((H,W,3),np.float32)
        if o=="RGB_IMAGEPIPELINE": f.GetOutputFloat(K.RGB_IMAGEPIPELINE,a,0)
        elif o=="RADIANCE_GROUP": f.GetOutputFloat(K.RADIANCE_GROUP,a,0)
        else: f.GetOutputFloat(getattr(K,o),a)
        r[o]=a
    den=np.zeros((H,W,3),np.float32); f.GetOutputFloat(K.RGB_IMAGEPIPELINE,den,1); r["OIDN(pipeline1)"]=den
    return r
for ctype,deg,W,H in (("environment",360.,128,64),("environment",180.,64,64)):
    sc=room(cam(deg,ctype)); s=render(props(W,H),sc,32)
    r=getall(s,W,H)
    print(f"--- {ctype} degrees={deg} {W}x{H}, PATHCPU")
    for k,a in r.items(): print(f"  {k:22s} finite={np.isfinite(a).all()} mean={a.mean():.4g} max={a.max():.4g} nonzero_frac={float((np.abs(a).sum(-1)>0).mean()):.3f}")
# hybrid
for deg,W,H in ((360.,128,64),(180.,64,64)):
    res={}
    for hy in (0,1):
        d={"film.width":W,"film.height":H,"film.filter.type":"BOX","film.filter.width":1.0}
        if hy: d.update({"path.hybridbackforward.enable":1,"path.hybridbackforward.partition":0.5})
        sc=room(cam(deg)); s=render(d,sc,256)
        a=np.zeros((H,W,3),np.float32); s.GetFilm().GetOutputFloat(K.RGB,a); res[hy]=a
    rr=res[1].mean()/res[0].mean()
    print(f"hybrid back/forward (partition .5) vs plain path, env degrees={deg}: mean RGB ratio hybrid/path = {rr:.3f}  (path mean {res[0].mean():.4g}, hybrid {res[1].mean():.4g})")
