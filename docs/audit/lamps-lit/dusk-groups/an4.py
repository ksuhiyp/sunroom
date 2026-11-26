# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
import sys, json
import numpy as np
S='/tmp/claude-1000/-home-suhayb-repos-sh3d/c4c6a455-d906-4299-a38e-9542d0570294/scratchpad/'
RUN=open(S+'runpath.txt').read().strip()
g=np.load(RUN+'/dusk-seed2/groups.npz'); pos=g['position']
d=json.load(open(RUN+'/dusk/scene.sh3d_render.json'))
cam=np.array(d['camera']['position']); fwd=np.array(d['camera']['forward']); up=np.array(d['camera']['up'])
right=np.cross(fwd,up); right/=np.linalg.norm(right); up2=np.cross(right,fwd)
t=np.tan(np.radians(d['camera']['horizontalFov_deg'])/2); W,H=1024,768
def project(p):
    v=np.array(p)-cam; z=v@fwd
    if z<=0: return None, z
    x=(v@right)/z/t; y=(v@up2)/z/t
    return (( x*0.5+0.5)*W, (0.5-y*0.5*W/H)*H), z
boxes={'crop wall A':(885,150,908,380),'wall B':(885,285,980,390),'wall C':(960,150,995,280),'wall D':(765,110,795,380),'doorway':(822,165,848,380)}
wp={}
for k,(x0,y0,x1,y1) in boxes.items():
    p=pos[y0:y1,x0:x1].reshape(-1,3); p=p[np.isfinite(p).all(1)]
    wp[k]=np.median(p,axis=0); print(k,'median world pos',np.round(wp[k],2),'min',np.round(p.min(0),2),'max',np.round(p.max(0),2))
lights=[]
for i,l in enumerate(d['lights']['point']): lights.append((f'p{i}',l['position'],l['power_W'],'point'))
for i,l in enumerate(d['lights']['ceiling']): lights.append((f'c{i}',l['position'],l['power_W'],'ceiling'))
ref=wp['wall B']
print('reference wall B point',np.round(ref,2))
rows=[]
for n,p,w,k in lights:
    pr,z=project(p)
    dist=float(np.linalg.norm(np.array(p)-ref))
    dw={kk:float(np.linalg.norm(np.array(p)-v)) for kk,v in wp.items()}
    rows.append((n,k,np.round(p,2).tolist(),round(w,1),None if pr is None else [round(pr[0]),round(pr[1])],round(z,1),round(dist,2),round(dw['doorway'],2)))
rows.sort(key=lambda r:r[6])
for r in rows[:14]: print(r)
json.dump({'wallpoints':{k:v.tolist() for k,v in wp.items()},'lights':rows},open(S+'lamps_near.json','w'))
