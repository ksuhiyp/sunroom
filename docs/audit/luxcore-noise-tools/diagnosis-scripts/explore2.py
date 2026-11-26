import numpy as np
from numpy.lib.stride_tricks import sliding_window_view as swv
from PIL import Image
RUN='/mnt/c/Users/Suhayb/AppData/Local/Sunroom/compare/20261125-024031/'
LUMA=np.array([0.2126,0.7152,0.0722])
def med5(a):
    p=np.pad(a,2,mode='reflect')
    return np.median(swv(p,(5,5)).reshape(a.shape+(25,)),axis=-1)
for c in ['example7-night','modern-flat-night','example7','modern-flat','example7-low-sun']:
    f=np.load(RUN+c+'/gpu/final.npz'); m=np.load(RUN+c+'/gpu/measure.npz')
    Yf=f['radiance']@LUMA
    yd=m['direct']@LUMA; yi=m['indirect']@LUMA; ye=m['emission']@LUMA
    print(c,'Yfinal pct 1,10,50,90,99:',np.percentile(Yf,[1,10,50,90,99]).round(4))
    for n,y in [('direct',yd),('indirect',yi),('emis',ye)]:
        print('  ',n,'pct 1,10,50,90,99',np.percentile(y,[1,10,50,90,99]).round(4),'zero frac %.3f'%(y==0).mean())
    if 'sky_mask' in f.files:
        sm=f['sky_mask']; print('   sky frac>=.5 %.3f partial(0<m<1) %.4f'%((sm>=.5).mean(),((sm>0)&(sm<1)).mean()))
        print('   in sky: Yd med',np.median(yd[sm>=.5]),'Yi',np.median(yi[sm>=.5]),'Ye',np.median(ye[sm>=.5]),'alb',np.median((m['albedo']@LUMA)[sm>=.5]))
