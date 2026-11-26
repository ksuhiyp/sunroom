# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
import sys, json
sys.path.insert(0,'/home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu/render-core')
import numpy as np
from PIL import Image, ImageDraw
from dataclasses import replace
from sunroom_render import tone
from sunroom_render.linear_image import LinearImage
S='/tmp/claude-1000/-home-suhayb-repos-sh3d/c4c6a455-d906-4299-a38e-9542d0570294/scratchpad/'
RUN=open(S+'runpath.txt').read().strip()
CMP='/mnt/c/Users/Suhayb/AppData/Local/Sunroom/compare/20261126-005636/'
tun=json.load(open('/mnt/c/Users/Suhayb/AppData/Local/Sunroom/renderer/python/Lib/site-packages/sunroom_render/data/tunables.json'))
Y=np.array([0.2126,0.7152,0.0722])
OUT=RUN+'/images/'
import os; os.makedirs(OUT,exist_ok=True)

fin=LinearImage.load(RUN+'/dusk/final.npz'); g=np.load(RUN+'/dusk/groups.npz')
night=LinearImage.load(CMP+'example7-night/gpu/final.npz'); day=LinearImage.load(CMP+'example7/gpu/final.npz')
lo=LinearImage.load(RUN+'/dusk-lamps-only/final.npz')

# 0. the re-tone reproduces the job's own final.png exactly
rgb,auto=tone.display(fin,0.0,tun)
png=np.asarray(Image.open(RUN+'/dusk/final.png').convert('RGB'))
print('re-tone of final.npz vs final.png: max abs code diff',int(np.abs(rgb.astype(int)-png.astype(int)).max()),'auto_EV',auto)

def mk(radiance, base=None, sky=False, w=None, m=None):
    b=base or fin
    kw=dict(radiance=np.ascontiguousarray(radiance.astype(np.float32)),unlit_mask=None,unlit_colour=None,tonemap='auto',
            white_point=b.white_point if w is None else w, metered_luminance=b.metered_luminance if m is None else m, tone_record=None)
    if sky: kw.update(sky_mask=b.sky_mask,sky_colour=b.sky_colour,sky_radiance=b.sky_radiance,sky_transmission=b.sky_transmission)
    return LinearImage(**kw)

d=lambda k: g[f'd{k}'].astype(np.float64)
lamps=d(2)+d(3)+d(5); skysun=d(0)+d(6)
imgs={}
imgs['lamps-at-dusk-exposure']=tone.display(mk(lamps),0.0,tun)[0]
imgs['skysun-at-dusk-exposure']=tone.display(mk(skysun,sky=True),0.0,tun)[0]
imgs['groups-summed-at-dusk-exposure']=tone.display(mk(lamps+skysun,sky=True),0.0,tun)[0]
print('groups-summed vs final.png: mean abs code diff',float(np.abs(imgs['groups-summed-at-dusk-exposure'].astype(int)-png.astype(int)).mean()),'max',int(np.abs(imgs['groups-summed-at-dusk-exposure'].astype(int)-png.astype(int)).max()))
# lamps-only render: at the night case's exposure and white point, and at its own
imgs['lamps-only-render-at-night-exposure']=tone.display(mk(lo.radiance,base=lo,w=night.white_point,m=night.metered_luminance),0.0,tun)[0]
imgs['lamps-only-render-own-exposure']=tone.display(mk(lo.radiance,base=lo),0.0,tun)[0]
glo=np.load(RUN+'/dusk-lamps-only/groups.npz')
imgs['pointlamps-only-render-at-night-exposure']=tone.display(mk(glo['d2'].astype(np.float64),base=lo,w=night.white_point,m=night.metered_luminance),0.0,tun)[0]
imgs['night-case-final']=np.asarray(Image.open(CMP+'example7-night/gpu/final.png').convert('RGB'))
for k,v in imgs.items(): Image.fromarray(v).save(OUT+k+'.png')
box=(760,100,1020,400)
crops={k:Image.fromarray(v).crop(box) for k,v in imgs.items()}
for k,v in crops.items(): v.save(OUT+k+'-crop.png')
finalc=Image.fromarray(png).crop(box); finalc.save(OUT+'final-crop.png')
sf=Image.open(CMP+'example7-dusk/sunflow.png').convert('RGB').crop(box); ya=Image.open(CMP+'example7-dusk/yafaray.png').convert('RGB').crop(box)
def strip(items,name,scale=1):
    w,h=260*scale,300*scale; pad=6; cap=18
    im=Image.new('RGB',(len(items)*(w+pad)-pad,h+cap),(30,30,30)); dr=ImageDraw.Draw(im)
    for i,(label,c) in enumerate(items):
        im.paste(c.resize((w,h),Image.LANCZOS) if scale!=1 else c,(i*(w+pad),cap)); dr.text((i*(w+pad)+3,3),label,fill=(255,255,255))
    im.save(OUT+name)
strip([('final (dusk exposure)',finalc),('sun+sky only, dusk exposure',crops['skysun-at-dusk-exposure']),('lamps only, dusk exposure',crops['lamps-at-dusk-exposure'])],'crops-final-skysun-lamps.png')
strip([('final (dusk)',finalc),('lamps-only render, NIGHT exposure',crops['lamps-only-render-at-night-exposure']),('lamps-only render, its own exposure',crops['lamps-only-render-own-exposure']),('SunFlow (dusk)',sf),('YafaRay (dusk)',ya)],'crops-lamps-only-render.png')
strip([('night case, its own render',crops['night-case-final']),('26 point lamps only (sky off), night exposure',crops['pointlamps-only-render-at-night-exposure'])],'crops-night-vs-pointlamps.png')
strip([('final',finalc),('sun+sky only',crops['skysun-at-dusk-exposure']),('lamps only',crops['lamps-at-dusk-exposure'])],'crops-final-skysun-lamps-2x.png',scale=2)

# display codes on the plain wall
H,W=768,1024
def box_(x0,y0,x1,y1):
    m=np.zeros((H,W),bool); m[y0:y1,x0:x1]=True; return m
plain=box_(885,150,908,380)|box_(885,285,980,390)|box_(960,150,995,280)|box_(765,110,795,380)
def code(im,m): return float((im[m].astype(float)@Y).mean())
print('mean display code (luma of sRGB codes) on the plain wall: final',code(png,plain),' sun+sky',code(imgs['skysun-at-dusk-exposure'],plain),' lamps',code(imgs['lamps-at-dusk-exposure'],plain),
      ' lamps-only@night',code(imgs['lamps-only-render-at-night-exposure'],plain),' lamps-only@own',code(imgs['lamps-only-render-own-exposure'],plain),' pointlamps@night',code(imgs['pointlamps-only-render-at-night-exposure'],plain),' night case final',code(imgs['night-case-final'],plain))
cropm=box_(*box)
print('crop: final',code(png,cropm),' sun+sky',code(imgs['skysun-at-dusk-exposure'],cropm),' lamps',code(imgs['lamps-at-dusk-exposure'],cropm),
      ' lamps-only@night',code(imgs['lamps-only-render-at-night-exposure'],cropm),' lamps-only@own',code(imgs['lamps-only-render-own-exposure'],cropm))
# exposure figures
def rec(n,im): 
    r=im.tone_record; return dict(case=n,meter=r['meteredLuminance'],autoEV=r['autoEV'],scale=2**r['autoEV'],W=r['whitePoint'],curve=r['curve'],key=r['key'],a=r['adaptation'],ref=r['referenceLuminance'],deg=r['whiteBalanceDegree'],meterkind=r['meter'])
rows=[rec('example7 (day) 20261126-005636',day),rec('example7-dusk 20261126-005636',LinearImage.load(CMP+'example7-dusk/gpu/final.npz')),rec('example7-night 20261126-005636',night),rec('dusk, this study (groups run)',fin),rec('dusk lamps-only render (sky off)',lo)]
for r in rows: print(json.dumps(r))
json.dump(rows,open(S+'exposure.json','w'),indent=1)
