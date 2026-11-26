# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
import sys, json
sys.path.insert(0,'/home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu/render-core')
import numpy as np
from sunroom_render.linear_image import LinearImage
S='/tmp/claude-1000/-home-suhayb-repos-sh3d/c4c6a455-d906-4299-a38e-9542d0570294/scratchpad/'
RUN=open(S+'runpath.txt').read().strip()
Y=np.array([0.2126,0.7152,0.0722])
a=np.load(RUN+'/dusk/groups.npz'); b=np.load(RUN+'/dusk-lamps-only/groups.npz')
fin=LinearImage.load(RUN+'/dusk/final.npz'); lo=LinearImage.load(RUN+'/dusk-lamps-only/final.npz')
print('lamps-only meter',lo.metered_luminance, 'dusk meter',fin.metered_luminance, json.dumps(lo.tone_record))
H,W=768,1024
def box(x0,y0,x1,y1):
    m=np.zeros((H,W),bool); m[y0:y1,x0:x1]=True; return m
sky=np.asarray(fin.sky_mask)>=0.5
regs={'crop':box(760,100,1020,400),'plain wall':box(885,150,908,380)|box(885,285,980,390)|box(960,150,995,280)|box(765,110,795,380),'doorway':box(822,165,848,380),'frame(no sky)':~sky}
for r,m in regs.items():
    line=[r]
    for gid,nm in [(2,'point'),(3,'ceil'),(5,'glow')]:
        ya=(a[f'g{gid}'].astype(np.float64)@Y)[m]; yb=(b[f'g{gid}'].astype(np.float64)@Y)[m]
        # spread of pixel values / sqrt(n) as a rough standard error (pixels are ~independent noise)
        line.append(f"{nm}: main {ya.mean():.4f}±{ya.std()/np.sqrt(len(ya)):.4f}  lamps-only {yb.mean():.4f}±{yb.std()/np.sqrt(len(yb)):.4f}")
    print(' | '.join(line))
