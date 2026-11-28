import sys; sys.path.insert(0,'.')
import numpy as np, pyluxcore as lux
from lib import *
O=np.array([1.,2.,3.])
def build(cam_props, sphere=True):
    sc=lux.Scene(); sphere_mesh(sc,"room",O,50.0,60,120)
    p=lux.Properties()
    p.SetFromString("scene.materials.m.type = matte\nscene.materials.m.kd = 0.5 0.5 0.5\nscene.objects.o.shape = room\nscene.objects.o.material = m\nscene.lights.l.type = constantinfinite\nscene.lights.l.color = 1 1 1\n")
    for k,v in cam_props.items(): p.Set(lux.Property(k,v))
    sc.Parse(p); return sc
base_cam={"scene.camera.type":"environment","scene.camera.lookat.orig":[1.,2.,3.],"scene.camera.lookat.target":[1.,3.,3.],"scene.camera.up":[0.,0.,1.]}
def pos(W,H,cam,extra={},spp=4):
    sc=build(cam)
    d={"film.width":W,"film.height":H,"film.filter.type":"BOX","film.filter.width":0.001,"film.outputs.0.type":"POSITION","film.outputs.0.filename":"/tmp/x.exr"}
    d.update(extra); s=render(d,sc,spp); f=s.GetFilm()
    a=np.zeros((f.GetHeight(),f.GetWidth(),3),np.float32); f.GetOutputFloat(lux.FilmOutputType.POSITION,a); return a,(f.GetWidth(),f.GetHeight())
# A screenwindow
cam=dict(base_cam); cam["scene.camera.environment.degrees"]=180.0
A,_=pos(32,32,cam)
cam2=dict(cam); cam2["scene.camera.screenwindow"]=[-0.3,0.2,-0.7,0.1]
B,_=pos(32,32,cam2)
print("A screenwindow ignored by environment camera? max |diff| =",float(np.abs(A-B).max()))
# B subregion
S,(w,h)=pos(32,32,cam,{"film.subregion":[8,23,4,27]})
print("B subregion: film size",w,h,"nonzero pixel bbox cols",np.where(np.abs(S).sum((0,2))>0)[0][[0,-1]],"rows",np.where(np.abs(S).sum((1,2))>0)[0][[0,-1]])
m=np.abs(S).sum(-1)>0
print("   within region, same position as full render? max diff =",float(np.abs(S[m]-A[m]).max()))
# C degrees clamp and 90
cam3=dict(base_cam); cam3["scene.camera.environment.degrees"]=90.0
C,_=pos(16,16,cam3)
d=C-O; d/=np.linalg.norm(d,axis=-1,keepdims=True)
lon=np.degrees(np.arctan2(d[...,0],d[...,1]))
print("C degrees=90: lon range across columns (row 8):",lon[8,0].round(2),lon[8,-1].round(2),"expected centres",-45+45/16,45-45/16)
fin=np.isfinite(S).all(-1)
print("B: finite pixel count",int(fin.sum()),"of",S.shape[0]*S.shape[1],"expected region",(23-8+1)*(27-4+1))
print("   finite bbox cols",np.where(fin.any(0))[0][[0,-1]],"rows",np.where(fin.any(1))[0][[0,-1]])
print("   max diff on finite:",float(np.abs(S[fin]-A[fin]).max()))
