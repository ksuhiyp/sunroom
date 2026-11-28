import sys; sys.path.insert(0,'.')
import numpy as np, pyluxcore as lux
from lib import *
from exp5 import quad, half_cross
def hprofile(d,fov,r,f,fix,H=256,W=256,spp=64):
    sc=lux.Scene()
    sc.DefineMesh("white",[(-10,d,0),(10,d,0),(10,d,10),(-10,d,10)],[(0,1,2),(0,2,3)],None,None,None,None)
    sc.DefineMesh("black",[(-10,d,-10),(10,d,-10),(10,d,0),(-10,d,0)],[(0,1,2),(0,2,3)],None,None,None,None)
    p=lux.Properties()
    p.SetFromString("""scene.materials.w.type = matte
scene.materials.w.kd = 1 1 1
scene.materials.b.type = matte
scene.materials.b.kd = 0 0 0
scene.objects.ow.shape = white
scene.objects.ow.material = w
scene.objects.ob.shape = black
scene.objects.ob.material = b
scene.lights.l.type = constantinfinite
scene.lights.l.color = 1 1 1
""")
    cam={"scene.camera.type":"perspective","scene.camera.lookat.orig":[0.,0.,0.],"scene.camera.lookat.target":[0.,1.,0.],"scene.camera.up":[0.,0.,1.],"scene.camera.fieldofview":fov}
    if fix:
        x0,x1,y0,y1=-1.0,1.0,-H/W,H/W
        pix=(y1-y0)/H
        cam["scene.camera.screenwindow"]=[x0,x1,y0-pix,y1-pix]
    if r>0: cam["scene.camera.lensradius"]=r; cam["scene.camera.focaldistance"]=f
    for k,v in cam.items(): p.Set(lux.Property(k,v))
    sc.Parse(p)
    s=render({"film.width":W,"film.height":H,"film.filter.type":"BOX","film.filter.width":1.0},sc,spp)
    a=np.zeros((H,W,3),np.float32); s.GetFilm().GetOutputFloat(lux.FilmOutputType.RGB,a)
    return a[...,0].mean(1)   # per row, bottom-up
for fix in (False,True):
    for name,r,f in (("pinhole",0,2.0),("r=.1 f=2 (focus)",0.1,2.0),("r=.1 f=1 (defocus)",0.1,1.0),("r=.1 f=3 (defocus)",0.1,3.0)):
        prof=hprofile(2.0,60.0,r,f,fix)
        print(f"1px screen-window fix={'on ' if fix else 'off'} {name:20s}: horizontal edge (expected at bottom-up y=128.00 px) 50% crossing at {half_cross(prof):7.3f}")
