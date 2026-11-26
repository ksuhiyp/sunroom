# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
import sys, json
sys.path.insert(0,'/home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu/render-core')
import numpy as np
from PIL import Image, ImageDraw
from sunroom_render import tone
S='/tmp/claude-1000/-home-suhayb-repos-sh3d/c4c6a455-d906-4299-a38e-9542d0570294/scratchpad/'
RUN=open(S+'runpath.txt').read().strip()
Y=np.array([0.2126,0.7152,0.0722])
for k in ['dusk','dusk-seed2','dusk-lamps-only']:
    g=np.load(f'{RUN}/{k}/groups.npz'); ids=[int(f[1:]) for f in g.files if f[0]=='g']
    tot=sum(g[f'g{i}'].astype(np.float64) for i in ids); rgb=g['rgb_raw'].astype(np.float64)
    d=np.abs(tot-rgb)
    print(k,'groups',ids,'sum-vs-RGB: max abs diff %.2e, max rel diff (RGB>1) %.2e, mean Y sum %.4f vs RGB %.4f'%(d.max(),(d/np.maximum(rgb,1)).max(),(tot@Y).mean(),(rgb@Y).mean()))
    for i in ids:
        y=g[f'g{i}'].astype(np.float64)@Y
        print('   group',i,'meanY %.5g'%y.mean(),'maxY %.4g'%y.max(),'share of pixels > 0: %.3f'%(y>0).mean())
g=np.load(RUN+'/dusk/groups.npz')
# contact sheet: each group alone, scaled so its 99.5th percentile Y is white, sRGB (visual check only, not toned like the final)
names={0:'0 sky',2:'2 point lamps',3:'3 ceiling lights',5:'5 lamp camera glow',6:'6 sun'}
tiles=[]
for i,n in names.items():
    r=g[f'd{i}'].astype(np.float64); y=r@Y; p=np.percentile(y,99.5); p=p if p>0 else y.max(); sc=1.0/p
    im=(tone.srgb_encode(np.clip(r*sc,0,1))*255+.5).astype(np.uint8)
    t=Image.fromarray(im).resize((512,384),Image.LANCZOS); ImageDraw.Draw(t).text((4,4),f'group {n} (denoised, 99.5th pct (or max) = white; mean Y {y.mean():.3g})',fill=(255,255,0)); tiles.append(t)
sheet=Image.new('RGB',(512*3,384*2),(0,0,0))
for j,t in enumerate(tiles): sheet.paste(t,((j%3)*512,(j//3)*384))
sheet.save(RUN+'/images/groups-contact-sheet.png')
q=lambda a,p: np.percentile(a,p)
# groups summed vs final: where the big code diff is
