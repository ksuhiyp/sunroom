# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
import sys, json
sys.path.insert(0,'/home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu/render-core')
import numpy as np
from sunroom_render.linear_image import LinearImage
RUN=open('/tmp/claude-1000/-home-suhayb-repos-sh3d/c4c6a455-d906-4299-a38e-9542d0570294/scratchpad/runpath.txt').read().strip()
ORIG='/mnt/c/Users/Suhayb/AppData/Local/Sunroom/compare/20261126-005636/example7-dusk/gpu/'
Y=np.array([0.2126,0.7152,0.0722])
g=np.load(RUN+'/dusk/groups.npz')
print(g.files)
rgb=g['rgb_raw'].astype(np.float64)
ids=[0,1,2,3,5,6]
tot=sum(g[f'g{i}'].astype(np.float64) for i in ids)
fin=LinearImage.load(RUN+'/dusk/final.npz'); orig=LinearImage.load(ORIG+'final.npz')
print('shapes',rgb.shape,fin.radiance.shape)
d=np.abs(tot-rgb)
print('max abs diff sum-vs-RGB',d.max(),'mean abs',d.mean(),'max rel (rgb>1)',(d/np.maximum(rgb,1)).max())
print('mean Y rgb_raw',(rgb@Y).mean(),'sum groups',(tot@Y).mean(),'final(denoised)',(fin.radiance@Y).mean(),'orig final',(orig.radiance@Y).mean())
for i in ids+[]:
    print(i, 'meanY',(g[f'g{i}'].astype(np.float64)@Y).mean(), 'max', (g[f'g{i}']@Y).max())
for i in [0,2,3,5,6]:
    print('d',i,'meanY denoised',(g[f'd{i}'].astype(np.float64)@Y).mean())
dd=sum(g[f'd{i}'].astype(np.float64) for i in [0,2,3,5,6])
print('sum denoised groups mean Y',(dd@Y).mean(),' vs final',(fin.radiance@Y).mean())
