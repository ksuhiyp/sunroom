"""Raw indirect/direct outliers inside the wall box (where a >16-code dot cannot show on a near-white wall)."""
import json
import numpy as np
import dotlib as L
from pathlib import Path
OUT = Path(__file__).resolve().parent.parent / 'out'
res = {}
for c in L.CASES:
    d = L.load_case(c)
    ymed = L.med5(d['yf'])
    out = {}
    for k, y in (('direct', d['yd']), ('indirect', d['yi'])):
        m5 = L.med5(y)
        for ratio in (4, 8):
            out[f'{k}_{ratio}x'] = ((y > ratio * m5) & (y > 0.25 * ymed))
    bm = L.box_mask(L.BOXES[c]['wall'])
    z = np.load(OUT / f'{c}_dots.npz'); D = z['dev'] > 16
    res[c] = {'pixels': int(bm.sum()), 'dots16': int((D & bm).sum()),
              **{f'{k}_per_kpx': round(float((v & bm).sum() / bm.sum() * 1000), 1) for k, v in out.items()},
              'whole_frame_indirect_4x_per_kpx': round(float(out['indirect_4x'].sum() / out['indirect_4x'].size * 1000), 1),
              'whole_frame_dots16_per_kpx': round(float(D.sum() / D.size * 1000), 1)}
    print(c, res[c])
(OUT / 'wallbox_fireflies.json').write_text(json.dumps(res, indent=1))
