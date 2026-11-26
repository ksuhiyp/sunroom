"""Shared helpers for the dot diagnosis (read-only on the run folder).

Dot  : pixel whose Rec.709 luma of the 8-bit codes of final.png exceeds the median luma of its 5x5 neighbourhood
       (centre included, reflect padding) by more than 16 codes (strict: more than 32).
Layer outlier: layer luminance (Rec.709 weights on the linear layer RGB) > 4x the 5x5 median of the same layer
       AND > FLOOR * (5x5 median of the denoised final.npz luminance at that pixel)  (a local floor, see dot-diagnosis.md).
"""
import json
from pathlib import Path

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view as swv
from PIL import Image

RUN = Path('/mnt/c/Users/Suhayb/AppData/Local/Sunroom/compare/20261125-024031')
LUMA = np.array([0.2126, 0.7152, 0.0722])
CASES = ['example7-night', 'modern-flat-night', 'example7', 'modern-flat', 'example7-low-sun']
MPX = 768 * 1024 / 1e6

# boxes [x0,y0,x1,y1] from plugin/tools/look_crops.json (same camera for the three example7 cases)
BOXES = {
    'example7': {'sofa': [[0, 440, 260, 660]], 'wall': [[380, 10, 560, 150], [560, 30, 700, 110]],
                 'window_crop': [[0, 0, 352, 336]]},
    'example7-night': {'sofa': [[0, 440, 260, 660]], 'wall': [[380, 10, 560, 150], [560, 30, 700, 110]],
                       'window_crop': [[0, 0, 380, 420]]},
    'example7-low-sun': {'sofa': [[0, 440, 260, 660]], 'wall': [[380, 10, 560, 150], [560, 30, 700, 110]],
                         'window_crop': [[0, 0, 380, 380]]},
    'modern-flat': {'table': [[320, 400, 600, 520]], 'wall': [[720, 230, 880, 370]],
                    'cabinet': [[560, 230, 720, 480]], 'sofa': [[0, 650, 760, 768]]},   # sofa = ad hoc box (not in look_crops.json)
    'modern-flat-night': {'table': [[320, 400, 600, 520]], 'wall': [[720, 230, 880, 370]],
                          'cabinet': [[560, 230, 720, 480]], 'sofa': [[0, 650, 760, 768]]},
}
REGION_ORDER = ['sky', 'sofa', 'table', 'wall', 'cabinet', 'window frame', 'elsewhere']


def med5(a, dtype=np.float32):
    a = np.asarray(a, dtype=dtype)
    p = np.pad(a, 2, mode='reflect')
    return np.median(swv(p, (5, 5)).reshape(a.shape + (25,)), axis=-1)


def lum(rgb):
    return np.asarray(rgb, dtype=np.float64) @ LUMA


def box_mask(boxes, shape=(768, 1024)):
    m = np.zeros(shape, bool)
    for x0, y0, x1, y1 in boxes:
        m[y0:y1, x0:x1] = True
    return m


def dilate(mask, r):
    """Disk dilation (Euclidean radius r) without scipy."""
    out = np.zeros_like(mask)
    h, w = mask.shape
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if dy * dy + dx * dx <= r * r:
                ys, ye = max(0, dy), min(h, h + dy)
                xs, xe = max(0, dx), min(w, w + dx)
                out[ys - dy:ye - dy, xs - dx:xe - dx] |= mask[ys:ye, xs:xe]
    return out


def box_dilate(mask, r):
    """Chebyshev (square) dilation by r."""
    out = np.zeros_like(mask)
    h, w = mask.shape
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            ys, ye = max(0, dy), min(h, h + dy)
            xs, xe = max(0, dx), min(w, w + dx)
            out[ys - dy:ye - dy, xs - dx:xe - dx] |= mask[ys:ye, xs:xe]
    return out


def components(mask):
    """8-connected components of a boolean mask: (label image, sizes array indexed by label (0 unused))."""
    h, w = mask.shape
    lab = np.zeros(mask.shape, np.int32)
    ys, xs = np.nonzero(mask)
    n = 0
    sizes = [0]
    for y0, x0 in zip(ys, xs):
        if lab[y0, x0]:
            continue
        n += 1
        stack = [(y0, x0)]
        lab[y0, x0] = n
        cnt = 0
        while stack:
            y, x = stack.pop()
            cnt += 1
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    yy, xx = y + dy, x + dx
                    if 0 <= yy < h and 0 <= xx < w and mask[yy, xx] and not lab[yy, xx]:
                        lab[yy, xx] = n
                        stack.append((yy, xx))
        sizes.append(cnt)
    return lab, np.array(sizes)


def load_case(c):
    b = RUN / c / 'gpu'
    png = np.asarray(Image.open(b / 'final.png').convert('RGB')).astype(np.float64)
    f = np.load(b / 'final.npz')
    m = np.load(b / 'measure.npz')
    out = dict(png=png, ypng=png @ LUMA, yf=lum(f['radiance']),
               yd=lum(m['direct']), yi=lum(m['indirect']), ye=lum(m['emission']),
               emis_any=(m['emission'] > 0).any(-1), alb=lum(m['albedo']),
               sky_mask=f['sky_mask'] if 'sky_mask' in f.files else None)
    return out


def sky_mask_for(c, d):
    """sky_mask of the case, or the same-camera day's mask as proxy (example7-night), else None."""
    if d['sky_mask'] is not None:
        return d['sky_mask'], 'own'
    if c == 'example7-night':
        z = np.load(RUN / 'example7' / 'gpu' / 'final.npz')
        return z['sky_mask'], 'proxy: example7 (same camera)'
    return None, 'none (final.npz has no sky_mask)'


def region_map(c, d):
    """Exclusive region id per pixel following REGION_ORDER priority: sky, then boxes, then window frame."""
    shape = d['ypng'].shape
    reg = np.full(shape, REGION_ORDER.index('elsewhere'), np.int8)
    sm, _ = sky_mask_for(c, d)
    sky = (sm >= 0.5) if sm is not None else np.zeros(shape, bool)
    near = np.zeros(shape, bool)
    if sm is not None:
        near = dilate(sky, 6) & ~sky
    bx = BOXES[c]
    order = ['sofa', 'table', 'wall', 'cabinet']
    # lowest priority first, so higher priority overwrites
    reg[near] = REGION_ORDER.index('window frame')
    for name in reversed(order):
        if name in bx:
            reg[box_mask(bx[name]) & ~sky] = REGION_ORDER.index(name)
    reg[sky] = REGION_ORDER.index('sky')
    return reg, sky, near
