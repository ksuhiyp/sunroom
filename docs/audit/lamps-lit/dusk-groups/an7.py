# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
import sys, json
sys.path.insert(0,'/home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu/render-core')
import numpy as np
from sunroom_render.linear_image import LinearImage
S='/tmp/claude-1000/-home-suhayb-repos-sh3d/c4c6a455-d906-4299-a38e-9542d0570294/scratchpad/'
RUN=open(S+'runpath.txt').read().strip()
Y=np.array([0.2126,0.7152,0.0722])
runs={k:np.load(f'{RUN}/{k}/groups.npz') for k in ['dusk','dusk-seed2','dusk-lamps-only']}
fin=LinearImage.load(RUN+'/dusk/final.npz'); fin2=LinearImage.load(RUN+'/dusk-seed2/final.npz')
H,W=768,1024
def box(x0,y0,x1,y1):
    m=np.zeros((H,W),bool); m[y0:y1,x0:x1]=True; return m
A=box(885,150,908,380);B=box(885,285,980,390);C=box(960,150,995,280);D=box(765,110,795,380)
regs={'crop dk-lampwall (760-1020 x 100-400)':box(760,100,1020,400),
 'plain wall (A+B+C+D)':A|B|C|D,'  A door-to-picture':A,'  B below picture':B,'  C right of picture':C,'  D left of doorway':D,
 'doorway opening (822-848 x 165-380)':box(822,165,848,380),
 'whole frame, window/sky pixels left out':np.asarray(fin.sky_mask)<0.5,
 'whole frame, all pixels':np.ones((H,W),bool)}
def gy(run,i): return runs[run][f'g{i}'].astype(np.float64)@Y
def fam(run):
    return dict(sky=gy(run,0),sun=gy(run,6) if 'g6' in runs[run].files else 0*gy(run,0),pt=gy(run,2),ce=gy(run,3),gl=gy(run,5))
F={k:fam(k) for k in runs}
out=[]
print('| region | total Y | sky % | sun % | point lamps % | ceiling lights % | lamps total % | (seed 2: sky / lamps %) | (lamps from lamps-only render: lamps %) |')
for n,m in regs.items():
    r={}
    for k in ['dusk','dusk-seed2']:
        f=F[k]; t=sum(v[m].mean() for v in f.values()); r[k]={a:float(v[m].mean()) for a,v in f.items()}; r[k]['total']=float(t)
    f=F['dusk']; t=r['dusk']['total']
    lo=F['dusk-lamps-only']; lo_l=float(lo['pt'][m].mean()+lo['ce'][m].mean())
    skysun=r['dusk']['sky']+r['dusk']['sun']
    lamps=r['dusk']['pt']+r['dusk']['ce']+r['dusk']['gl']
    lamps2=r['dusk-seed2']['pt']+r['dusk-seed2']['ce']+r['dusk-seed2']['gl']
    t2=r['dusk-seed2']['total']
    lowl=lo_l/(lo_l+skysun)
    row=dict(region=n,total=t,sky=r['dusk']['sky']/t,sun=r['dusk']['sun']/t,point=r['dusk']['pt']/t,ceil=r['dusk']['ce']/t,glow=r['dusk']['gl']/t,lamps=lamps/t,seed2_sky=r['dusk-seed2']['sky']/t2,seed2_lamps=lamps2/t2,lowNoiseLamps=lowl,Y_lamps=lamps,Y_skysun=skysun,Y_total_seed2=t2)
    out.append(row)
    print(f"| {n} | {t:.1f} | {100*row['sky']:.2f} | {100*row['sun']:.3f} | {100*row['point']:.2f} | {100*row['ceil']:.2f} | {100*row['lamps']:.2f} | {100*row['seed2_sky']:.2f} / {100*row['seed2_lamps']:.2f} | {100*lowl:.2f} |")
json.dump(out,open(S+'table.json','w'),indent=1)
# EV figures
pw=out[1]
print('plain wall: lamps Y',pw['Y_lamps'],'sky+sun Y',pw['Y_skysun'],'ratio',pw['Y_skysun']/pw['Y_lamps'],'EV',np.log2(pw['Y_skysun']/pw['Y_lamps']),'lamps effect EV',np.log2(1/(1-pw['lamps'])))
# denoised group sum vs final: where is the max code diff
