import sys; sys.path.insert(0,'.')
import numpy as np, pyluxcore as lux
from lib import *
def quad(sc,name,x0,x1,y,z0,z1):
    pts=[(x0,y,z0),(x1,y,z0),(x1,y,z1),(x0,y,z1)]
    sc.DefineMesh(name,pts,[(0,1,2),(0,2,3)],None,None,None,None)
def edge_profile(d,fov,r,f,xedge,W=256,H=16,spp=64,bokeh=None):
    sc=lux.Scene()
    quad(sc,"white",xedge,xedge+10,d,-4,4); quad(sc,"black",xedge-10,xedge,d,-4,4)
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
    if r>0:
        cam["scene.camera.lensradius"]=r; cam["scene.camera.focaldistance"]=f
    if bokeh: cam.update(bokeh)
    for k,v in cam.items(): p.Set(lux.Property(k,v))
    sc.Parse(p)
    s=render({"film.width":W,"film.height":H,"film.filter.type":"BOX","film.filter.width":1.0},sc,spp)
    a=np.zeros((H,W,3),np.float32); s.GetFilm().GetOutputFloat(lux.FilmOutputType.RGB,a)
    return a[...,0].mean(0)
def esf(x,R):
    x=np.asarray(x,float)
    if R<1e-6: return (x>0).astype(float)
    c=np.clip(x/R,-1,1)
    return 0.5+(x*np.sqrt(np.clip(R*R-x*x,0,None))+R*R*np.arcsin(c))/(np.pi*R*R)*1.0+0*x
def model(xs,R,x0):  # disk-blurred step convolved with 1 px box
    fine=np.linspace(-0.5,0.5,21)
    return np.mean([np.interp(0,[0],[0])*0+esf(xs-x0+t,R) for t in fine],axis=0)
def fit(prof):
    xs=np.arange(len(prof))+0.5
    best=None
    for x0 in np.arange(xs[0],xs[-1],0.05):
        pass
    # coarse: locate x0 by 50% crossing
    i=np.argmin(np.abs(prof-0.5*prof.max())); 
    best=(1e9,0,0)
    lo=max(0,i-30); hi=min(len(prof),i+30)
    for R in np.arange(0,12.01,0.1):
        for x0 in np.arange(xs[i]-3,xs[i]+3,0.05):
            m=model(xs[lo:hi],R,x0)*prof.max()
            e=((m-prof[lo:hi])**2).sum()
            if e<best[0]: best=(e,R,x0)
    return best[1],best[2]
def half_cross(prof):
    xs=np.arange(len(prof))+0.5; t=0.5*prof.max()
    i=np.where((prof[:-1]<t)&(prof[1:]>=t))[0][0]
    return xs[i]+(t-prof[i])/(prof[i+1]-prof[i])
if __name__=="__main__":
    d=2.0; fov=100.0; W=256
    half=d*np.tan(np.radians(fov/2)); pxm=2*half/W
    print(f"plane at depth {d} m, fov {fov}, pixel footprint on plane {pxm*1000:.2f} mm")
    cases=[("pinhole",0,2.0,0.0),("r=.1 f=2 (in focus)",0.1,2.0,0.0),("pinhole",0,2.0,2.0),("r=.1 f=2 (in focus), off-axis x=2",0.1,2.0,2.0),
           ("r=.1 f=1",0.1,1.0,0.0),("r=.1 f=3",0.1,3.0,0.0),("r=.05 f=1",0.05,1.0,0.0)]
    for name,r,f,xe in cases:
        prof=edge_profile(d,fov,r,f,xe,W=W)
        R,x0=fit(prof); xc=half_cross(prof)
        pred=0 if r==0 else r*abs(d-f)/f/pxm
        xe_px=W/2+xe/pxm  # edge position in pixels (continuous coords)
        print(f"{name:36s} edge expected at {xe_px:7.2f} px, 50% crossing {xc:7.2f} px (diff {xc-xe_px:+.2f}); fitted blur radius {R:4.1f} px, predicted r|d-f|/f = {pred:4.1f} px")
