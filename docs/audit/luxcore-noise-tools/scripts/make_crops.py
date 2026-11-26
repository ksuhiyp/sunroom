"""4x crops, A | B | C | R side by side (seed 11; R is seed 21), into ../crops/.
Each window (120 x 90 px, 480 x 360 after 4x) is the place inside the named box where A (seed 11) has the most dots > 16
(or, for the sofa weave, the most textured albedo).
Run: render-core/.venv/bin/python make_crops.py
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
TRIAL = HERE.parent
sys.path.insert(0, str(TRIAL / 'notes' / 'diagnosis-scripts'))
sys.path.insert(0, str(HERE))
import dotlib as L  # noqa: E402
import analyze as an  # noqa: E402

R = TRIAL / 'renders'
OUT = TRIAL / 'crops'
OUT.mkdir(exist_ok=True)
W, H, Z = 120, 90, 4

CROPS = [  # file, case, box [x0,y0,x1,y1], score
    ('e7n-wall-4x.png', 'example7-night', [380, 10, 560, 150], 'dots'),
    ('e7n-sofa-4x.png', 'example7-night', [0, 440, 260, 660], 'dots'),
    ('mf-sofa-weave-4x.png', 'modern-flat', [0, 650, 760, 768], 'texture'),
    ('e7-window-frame-4x.png', 'example7', [100, 0, 260, 120], 'dots'),
]
RUNS = [('A today', 'A', 11), ('B sharpness 0', 'B', 11), ('C sharpness 0 + early adaptive', 'C', 11), ('R reference 8x', 'R', 21)]


def best_window(score, box):
    x0, y0, x1, y1 = box
    sub = score[y0:y1, x0:x1].astype(np.float64)
    c = np.pad(sub, ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    h, w = sub.shape
    best, pos = -1, (x0, y0)
    for y in range(0, h - H + 1, 3):
        for x in range(0, w - W + 1, 3):
            s = c[y + H, x + W] - c[y, x + W] - c[y + H, x] + c[y, x]
            if s > best:
                best, pos = s, (x0 + x, y0 + y)
    return pos, best


def main():
    runs = an.names()
    for fname, case, box, mode in CROPS:
        d = runs[(case, 'A', 11)]
        y = np.asarray(Image.open(d / 'final.png').convert('RGB')).astype(np.float64) @ L.LUMA
        if mode == 'dots':
            if 'window' in fname:  # the ring just outside the sky picture
                sky = np.load(runs[('example7', 'A', 11)] / 'final.npz')['sky_mask'] >= 0.5
                ring = L.dilate(sky, 6) & ~sky
                score = ((y - L.med5(y, np.float64)) > 16) & ring
            else:
                score = (y - L.med5(y, np.float64)) > 16
        else:
            alb = L.lum(np.load(d / 'measure.npz')['albedo'])
            score = np.abs(alb - an.box5(alb)) / np.maximum(an.box5(alb), 1e-3)
        (x, y0), best = best_window(score, box)
        panels = []
        for label, v, s in RUNS:
            r = runs.get((case, v, s))
            if r is None:
                continue
            im = Image.open(r / 'final.png').convert('RGB').crop((x, y0, x + W, y0 + H)).resize((W * Z, H * Z), Image.NEAREST)
            panels.append((label, im))
        gap, bar = 8, 22
        sheet = Image.new('RGB', (len(panels) * (W * Z + gap) - gap, H * Z + bar), (30, 30, 30))
        dr = ImageDraw.Draw(sheet)
        for i, (label, im) in enumerate(panels):
            sheet.paste(im, (i * (W * Z + gap), bar))
            dr.text((i * (W * Z + gap) + 6, 5), label, fill=(255, 255, 255))
        sheet.save(OUT / fname)
        print(fname, case, 'window x,y =', x, y0, 'size', W, H, 'score', best, 'panels', [p[0] for p in panels])


if __name__ == '__main__':
    main()
