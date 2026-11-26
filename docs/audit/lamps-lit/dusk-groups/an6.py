# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
import sys, json
sys.path.insert(0,'/home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu/render-core')
import numpy as np
from PIL import Image
from sunroom_render import tone
S='/tmp/claude-1000/-home-suhayb-repos-sh3d/c4c6a455-d906-4299-a38e-9542d0570294/scratchpad/'
RUN=open(S+'runpath.txt').read().strip()
CMP='/mnt/c/Users/Suhayb/AppData/Local/Sunroom/compare/20261126-005636/'
Y=np.array([0.2126,0.7152,0.0722])
boxes={'D left of door (765-795 x 110-380)':(765,110,795,380),'A door-to-picture (885-908 x 150-380)':(885,150,908,380),'B below picture (885-980 x 285-390)':(885,285,980,390),'C right of picture (960-995 x 150-280)':(960,150,995,280),'doorway opening (822-848 x 165-380)':(822,165,848,380)}
def lin(path):
    a=np.asarray(Image.open(path).convert('RGB')).astype(float)/255
    return tone.srgb_decode(a)@Y
ims={'GPU final':RUN+'/dusk/final.png','GPU auto (comparison run)':CMP+'example7-dusk/gpu-auto.png','GPU fixed-exposure':CMP+'example7-dusk/gpu-fixed.png','SunFlow':CMP+'example7-dusk/sunflow.png','YafaRay':CMP+'example7-dusk/yafaray.png'}
res={}
for n,p in ims.items():
    L=lin(p); row={}
    for b,(x0,y0,x1,y1) in boxes.items(): row[b]=float(L[y0:y1,x0:x1].mean())
    wall=[row[k] for k in list(boxes)[:4]]
    row['wall max/min']=max(wall)/min(wall)
    # code values (display) of the wall boxes
    img=np.asarray(Image.open(p).convert('RGB')).astype(float)@Y
    row['mean code plain wall']=float(np.mean([img[y0:y1,x0:x1].mean() for (x0,y0,x1,y1) in list(boxes.values())[:4]]))
    res[n]=row
    print(n, {k:round(v,4) for k,v in row.items()})
json.dump(res,open(S+'gradient.json','w'),indent=1)
