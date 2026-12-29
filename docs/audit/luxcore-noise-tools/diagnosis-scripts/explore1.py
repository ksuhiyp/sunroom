import numpy as np
from numpy.lib.stride_tricks import sliding_window_view as swv
from PIL import Image
RUN='/mnt/c/Users/<user>/AppData/Local/Sunroom/compare/20261125-024031/'
LUMA=np.array([0.2126,0.7152,0.0722])
def med5(a):
    p=np.pad(a,2,mode='reflect')
    return np.median(swv(p,(5,5)).reshape(a.shape+(25,)),axis=-1)
for c in ['example7-night','modern-flat-night','example7','modern-flat','example7-low-sun']:
    png=np.asarray(Image.open(RUN+c+'/gpu/final.png').convert('RGB')).astype(np.float64)
    y=png@LUMA
    d=y-med5(y)
    print(c,'dots>16',(d>16).sum(),'>32',(d>32).sum(), 'neg<-16',(d<-16).sum(),'mean luma',y.mean(),'sat255',(png.min(-1)>=254).mean())
