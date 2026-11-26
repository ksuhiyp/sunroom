import numpy as np, sys
from PIL import Image
RUN='/mnt/c/Users/Suhayb/AppData/Local/Sunroom/compare/20261125-024031/'
LUMA=np.array([0.2126,0.7152,0.0722])
c=sys.argv[1]
m=np.load(RUN+c+'/gpu/measure.npz'); f=np.load(RUN+c+'/gpu/final.npz')
def tone(y,ref):
    v=np.clip(y/ref,0,1)**(1/2.2); return (v*255).astype(np.uint8)
ref=np.median(f['radiance']@LUMA)*3
tiles=[]
for k in ['direct','indirect','emission']:
    tiles.append(tone(m[k]@LUMA,ref))
tiles.append(tone(m['albedo']@LUMA,1.0))
tiles.append(tone(f['radiance']@LUMA,ref))
png=np.asarray(Image.open(RUN+c+'/gpu/final.png').convert('L'))
tiles.append(png)
row1=np.hstack(tiles[:3]); row2=np.hstack(tiles[3:])
Image.fromarray(np.vstack([row1,row2])).resize((1536,768)).save('img/_explore_%s.png'%c)
