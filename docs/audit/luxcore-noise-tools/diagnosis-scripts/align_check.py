import numpy as np, sys
import dotlib as L
for c in ['example7-night','modern-flat']:
    d=L.load_case(c)
    a=np.log1p(d['yf']/np.median(d['yf'])); 
    b=np.log1p((d['yd']+d['yi']+d['ye'])/np.median(d['yf']))
    # compare high-pass of the two to catch 1-px shifts
    def hp(x): return x-L.med5(x)
    ha=hp(a); hb=hp(b)
    out={}
    for dy in (-2,-1,0,1,2):
        row=[]
        for dx in (-2,-1,0,1,2):
            bb=np.roll(np.roll(hb,dy,0),dx,1)
            row.append(round(float(np.corrcoef(ha[5:-5,5:-5].ravel(),bb[5:-5,5:-5].ravel())[0,1]),3))
        out[dy]=row
    print(c,'rows dy=-2..2, cols dx=-2..2'); [print(' ',k,v) for k,v in out.items()]
