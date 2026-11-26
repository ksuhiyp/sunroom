"""4x crops of typical dots with their raw layers side by side.
Panels: final.png | final + dot markers | indirect (raw) | direct (raw) | albedo.
Raw layers are the layer's luminance, grey, gamma 2.2, white = 2 x the crop's median denoised luminance.
Marker colours (dots > 16 codes): green = indirect outlier only, red = direct only, yellow = both, blue = neither.
Usage: make_crops.py   (writes ../img/*.png)
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

import dotlib as L

OUT = Path(__file__).resolve().parent.parent
IMG = OUT / 'img'
S = 4
W, H = 64, 48


def best_window(score, box, w=W, h=H):
    """Top-left of the w x h window inside box [x0,y0,x1,y1] maximising the summed score."""
    x0, y0, x1, y1 = box
    ii = np.pad(score.astype(np.float64), ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    best, pos = -1, (x0, y0)
    for y in range(y0, y1 - h + 1, 2):
        for x in range(x0, x1 - w + 1, 2):
            v = ii[y + h, x + w] - ii[y, x + w] - ii[y + h, x] + ii[y, x]
            if v > best:
                best, pos = v, (x, y)
    return pos


def tone(y, white):
    v = np.clip(y / white, 0, 1) ** (1 / 2.2)
    return (v * 255).astype(np.uint8)


def up(a):
    return np.kron(a, np.ones((S, S) + (1,) * (a.ndim - 2), dtype=a.dtype))


def panel(img, label, w=W * S):
    im = Image.fromarray(img)
    strip = Image.new('RGB', (im.width, 14), (30, 30, 30))
    ImageDraw.Draw(strip).text((3, 1), label, fill=(255, 255, 255))
    out = Image.new('RGB', (im.width, im.height + 14))
    out.paste(strip, (0, 0)); out.paste(im, (0, 14))
    return out


def make(case, box, name, score_kind, title, region=None, flat_only=False):
    d = L.load_case(case)
    z = np.load(Path(__file__).resolve().parent.parent / 'out' / f'{case}_dots.npz')
    dev, od, oi = z['dev'], z['od'], z['oi']
    D = dev > 16
    cat = np.where(od & oi, 2, np.where(od, 0, np.where(oi, 1, 3)))
    if score_kind == 'indirect':
        score = D & (cat == 1)
    elif score_kind == 'neither':
        score = D & (cat == 3)
    else:
        score = D
    if region is not None:
        score = score & (z['reg'] == L.REGION_ORDER.index(region))
        if flat_only:
            p = np.pad(d['alb'].astype(np.float32), 2, mode='reflect')
            win = L.swv(p, (5, 5)).reshape(d['alb'].shape + (25,))
            fl = (win.max(-1) - win.min(-1)) < np.maximum(0.1 * win.mean(-1), 0.02)
            score = score & fl
    x, y = best_window(score, box)
    sl = (slice(y, y + H), slice(x, x + W))
    final = d['png'].astype(np.uint8)[sl]
    white = 2 * float(np.median(d['yf'][sl]))
    ind = tone(d['yi'][sl], white); dr = tone(d['yd'][sl], white)
    alb = tone(d['alb'][sl], 1.0)
    # markers
    mk = up(final).copy()
    cols = {0: (255, 40, 40), 1: (40, 255, 40), 2: (255, 255, 0), 3: (60, 140, 255)}
    ys, xs = np.nonzero(D[sl])
    n = {k: 0 for k in range(4)}
    for yy, xx in zip(ys, xs):
        c = int(cat[sl][yy, xx]); n[c] += 1
        col = np.array(cols[c], np.uint8)
        b = mk[yy * S:(yy + 1) * S, xx * S:(xx + 1) * S]
        b[0, :] = col; b[-1, :] = col; b[:, 0] = col; b[:, -1] = col
    gray = lambda a: np.repeat(up(a[..., None]), 3, -1)
    panels = [panel(up(final), f'{case} final.png  ({x},{y}) 64x48 @4x'),
              panel(mk, f'dots >16 codes: {sum(n.values())}  (green {n[1]} indirect, red {n[0]} direct, yellow {n[2]} both, blue {n[3]} neither)'),
              panel(gray(ind), 'indirect (raw), white = 2x local final'),
              panel(gray(dr), 'direct (raw), same scale'),
              panel(up(alb) if alb.ndim == 3 else gray(alb), 'albedo (white = 1)')]
    gap = 4
    total_w = sum(p.width for p in panels) + gap * (len(panels) - 1)
    canvas = Image.new('RGB', (total_w, panels[0].height + 18), (0, 0, 0))
    ImageDraw.Draw(canvas).text((3, 3), title, fill=(255, 255, 255))
    xx = 0
    for p in panels:
        canvas.paste(p, (xx, 18)); xx += p.width + gap
    canvas.save(IMG / name)
    return {'name': name, 'case': case, 'window': (x, y, W, H), 'dots': n, 'white': white}


if __name__ == '__main__':
    only = sys.argv[1:]
    jobs = {
        'wall': ('example7-night', [380, 10, 700, 150], 'dots-1-e7n-wall.png', 'indirect', 'Example7 at night, wall box: white dots on a wall', None, False),
        'sofa': ('example7-night', [0, 540, 240, 660], 'dots-2-e7n-sofa.png', 'all', 'Example7 at night, sofa upholstery', None, False),
        'window': ('example7', [0, 0, 352, 336], 'dots-3-e7-window-frame.png', 'all', 'Example7 by day, window frame next to the sky picture (region: near window frame)', 'window frame', True),
        'mf': ('modern-flat', [0, 650, 760, 768], 'dots-4-mf-wall-sofa.png', 'all', 'Modern Flat by day, white wall above and sofa weave below', None, False),
    }
    for k, (case, box, name, kind, title, region, flat_only) in jobs.items():
        if only and k not in only:
            continue
        print(make(case, box, name, kind, title, region, flat_only))
