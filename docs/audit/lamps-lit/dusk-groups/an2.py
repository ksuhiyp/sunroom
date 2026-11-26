# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
import sys, json
sys.path.insert(0,'/home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu/render-core')
import numpy as np
from sunroom_render.linear_image import LinearImage
S='/tmp/claude-1000/-home-suhayb-repos-sh3d/c4c6a455-d906-4299-a38e-9542d0570294/scratchpad/'
RUN=open(S+'runpath.txt').read().strip()
Y=np.array([0.2126,0.7152,0.0722])
g=np.load(RUN+'/dusk/groups.npz')
fin=LinearImage.load(RUN+'/dusk/final.npz')
ids={'sky':0,'point lamps':2,'ceiling lights':3,'lamp glow (camera only)':5,'sun':6,'sky marker':1}
gy={k:g[f'g{i}'].astype(np.float64)@Y for k,i in ids.items()}
tot=sum(gy.values())
H,W=tot.shape
def box(x0,y0,x1,y1):
    m=np.zeros((H,W),bool); m[y0:y1,x0:x1]=True; return m
sky=np.asarray(fin.sky_mask)>=0.5
reg={
 'crop dk-lampwall (760-1020 x 100-400)':box(760,100,1020,400),
 'wall A: between door and picture (885-908 x 150-380)':box(885,150,908,380),
 'wall B: right of door, below picture (885-980 x 285-390)':box(885,285,980,390),
 'wall C: right of picture (960-995 x 150-280)':box(960,150,995,280),
 'wall D: left of doorway (765-795 x 110-380)':box(765,110,795,380),
 'doorway opening (822-848 x 165-380)':box(822,165,848,380),
 'picture frame (905-960 x 135-275)':box(905,135,960,275),
}
plain=reg['wall A: between door and picture (885-908 x 150-380)']|reg['wall B: right of door, below picture (885-980 x 285-390)']|reg['wall C: right of picture (960-995 x 150-280)']|reg['wall D: left of doorway (765-795 x 110-380)']
reg['plain wall = A+B+C+D']=plain
reg['whole frame, sky_mask>=0.5 left out']=~sky
reg['whole frame incl. window pixels']=np.ones((H,W),bool)
reg['whole frame left out + 8px dilation of the sky']=None
out={}
rows=[]
for name,m in reg.items():
    if m is None: continue
    t=tot[m].mean()
    row={'region':name,'pixels':int(m.sum()),'total_Y':float(t)}
    for k in ['sky','sun','point lamps','ceiling lights','lamp glow (camera only)']:
        row[k+'_Y']=float(gy[k][m].mean()); row[k+'_share']=float(gy[k][m].mean()/t)
    row['lamps_share']=row['point lamps_share']+row['ceiling lights_share']
    row['lamps_incl_glow_share']=row['lamps_share']+row['lamp glow (camera only)_share']
    row['sun_plus_sky_share']=row['sky_share']+row['sun_share']
    rows.append(row)
json.dump(rows,open(S+'regions.json','w'),indent=1)
for r in rows:
    print(f"{r['region'][:60]:60s} n={r['pixels']:7d} Y={r['total_Y']:10.3f} sky={100*r['sky_share']:6.2f}% sun={100*r['sun_share']:6.3f}% point={100*r['point lamps_share']:6.3f}% ceil={100*r['ceiling lights_share']:6.3f}% glow={100*r['lamp glow (camera only)_share']:6.3f}% | lamps={100*r['lamps_share']:6.3f}%")
