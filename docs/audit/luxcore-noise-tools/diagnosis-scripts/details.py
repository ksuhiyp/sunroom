"""Sofa-box and window-frame detail (reads ../out/<case>_dots.npz written by dots_analysis.py). Writes ../out/details.json."""
import json
from pathlib import Path

import numpy as np

import dotlib as L

OUT = Path(__file__).resolve().parent.parent / 'out'
CATN = ['direct only', 'indirect only', 'both', 'neither']
res = {}
for c in L.CASES:
    d = L.load_case(c)
    z = np.load(OUT / f'{c}_dots.npz')
    dev, od, oi, reg = z['dev'], z['od'], z['oi'], z['reg']
    D = dev > 16
    D32 = dev > 32
    cat = np.where(od & oi, 2, np.where(od, 0, np.where(oi, 1, 3)))
    ssum = d['yd'] + d['yi'] + d['ye']
    sfrac = ssum / np.maximum(d['yf'], 1e-12)
    out = {}
    for name in ('sofa', 'wall', 'table'):
        if name not in L.BOXES[c]:
            continue
        bm = L.box_mask(L.BOXES[c][name]) & (reg == L.REGION_ORDER.index(name))
        blind = sfrac < 0.1
        e = {'pixels': int(bm.sum()), 'dots16': int((D & bm).sum()), 'dots32': int((D32 & bm).sum())}
        for tag, m in (('diffuse<10% of final', bm & blind), ('diffuse>=10% of final', bm & ~blind)):
            e[tag] = {'pixels': int(m.sum()), 'dots16': int((D & m).sum()), 'per_kpx16': float((D & m).sum() / max(m.sum(), 1) * 1000),
                      'dots32': int((D32 & m).sum()), 'per_kpx32': float((D32 & m).sum() / max(m.sum(), 1) * 1000),
                      'attr16': {CATN[i]: int((D & m & (cat == i)).sum()) for i in range(4)}}
        # dark upholstery pixels only (albedo<0.3 and not diffuse-blind) not needed; give dot colour of sofa dots: mean final code
        out[name] = e
    sm, src = L.sky_mask_for(c, d)
    if sm is not None:
        sky = sm >= 0.5
        # Euclidean distance (1..6) to the sky region for the non-sky pixels
        ring = {}
        prev = sky.copy()
        for r in range(1, 7):
            cur = L.dilate(sky, r)
            m = cur & ~prev
            prev = cur
            ring[str(r)] = {'pixels': int(m.sum()), 'dots16': int((D & m).sum()), 'per_kpx16': float((D & m).sum() / max(m.sum(), 1) * 1000),
                            'dots32': int((D32 & m).sum()), 'per_kpx32': float((D32 & m).sum() / max(m.sum(), 1) * 1000)}
        near = L.dilate(sky, 6) & ~sky
        part = (sm > 0) & (sm < 1)
        p = np.pad(d['alb'].astype(np.float32), 2, mode='reflect')
        win = L.swv(p, (5, 5)).reshape(d['alb'].shape + (25,))
        flat = (win.max(-1) - win.min(-1)) < np.maximum(0.1 * win.mean(-1), 0.02)
        e = {'source_of_sky_mask': src, 'near_pixels': int(near.sum()), 'dots16': int((D & near).sum()), 'dots32': int((D32 & near).sum()),
             'per_kpx16_by_distance_to_sky_edge': ring,
             'dots16_in_partial_mask_pixels': int((D & near & part).sum()),
             'dots16_albedo_structure': int((D & near & ~flat).sum()),
             'dots16_diffuse_blind(<10%)': int((D & near & (sfrac < 0.1)).sum()),
             'attr16': {CATN[i]: int((D & near & (cat == i)).sum()) for i in range(4)},
             'neighbour_rate_per_kpx16_elsewhere_outside_sky': float((D & ~sky & ~near).sum() / (~sky & ~near).sum() * 1000)}
        out['window_frame'] = e
    res[c] = out
(OUT / 'details.json').write_text(json.dumps(res, indent=1))
for c, o in res.items():
    print('==', c)
    for k, v in o.items():
        print(' ', k, json.dumps(v)[:900])
