import numpy as np, sys
from PIL import Image
sys.path.insert(0,'scripts')
import dotlib as L
c=sys.argv[1]
d=L.load_case(c); z=np.load('out/%s_dots.npz'%c)
dev=z['dev']; od=z['od']; oi=z['oi']
D=dev>16
png=d['png'].astype(np.uint8).copy()
ov=(png*0.5).astype(np.uint8)
col=np.zeros_like(png)
col[D&od&~oi]=(255,0,0); col[D&~od&oi]=(0,255,0); col[D&od&oi]=(255,255,0); col[D&~od&~oi]=(0,160,255)
ov[D]=col[D]
Image.fromarray(np.hstack([png,ov])).save('img/_explore_ov_%s.png'%c)
