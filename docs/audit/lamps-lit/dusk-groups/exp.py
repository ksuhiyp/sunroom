# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
import sys, json
sys.path.insert(0,'/home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu/render-core')
import numpy as np
from sunroom_render.linear_image import LinearImage
base='/mnt/c/Users/Suhayb/AppData/Local/Sunroom/compare/20261126-005636/'
R=np.array([0.2126,0.7152,0.0722])
for c in ['example7','example7-dusk','example7-night']:
    im=LinearImage.load(base+c+'/gpu/final.npz')
    print(c, 'tonemap',im.tonemap,'metered',im.metered_luminance,'wp',im.white_point)
    print('  record',json.dumps(im.tone_record))
    Y=im.radiance@R
    print('  meanY',Y.mean(),'median',np.median(Y),'sky_mask', None if im.sky_mask is None else float((im.sky_mask>=0.5).mean()))
    d=np.load(base+c+'/gpu/final.npz'); print('  keys',d.files)
