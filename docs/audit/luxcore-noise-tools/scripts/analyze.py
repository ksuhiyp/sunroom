"""Analysis of the plan 5 trial renders (A today, B sharpness 0, C sharpness 0 + early adaptive, R reference).

Run (WSL):  render-core/.venv/bin/python analyze.py
Reads  ../renders/<case>-<variant>-s<seed>/  (final.png, final.npz, measure.npz, shine.npz, adapt.npz, done.json, checks.json)
Writes ../results.json and ../results.md.  Read-only on the renders.

Definitions (dotlib.py of the earlier diagnosis, reproduced by importing it):
  dot16 / dot32  pixel whose final.png Rec.709 luma (8-bit codes) is > 16 / > 32 codes above its 5x5 median (centre included).
  layer spike    layer luminance > 4 x its own 5x5 median AND > 0.25 x the 5x5 median of the denoised final.npz luminance.
  light flat     albedo luma > 0.5 and 5x5 albedo range < max(10 % of its mean, 0.02)   (dotlib 'lf')
Region masks are taken from one render per case (A seed 11: its albedo; example7's sky_mask for the window ring, also for
example7-night), so every variant is counted over the same pixels.
"""
import json
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
TRIAL = HERE.parent
RENDERS = TRIAL / 'renders'
sys.path.insert(0, str(TRIAL / 'notes' / 'diagnosis-scripts'))
import dotlib as L  # noqa: E402

CASES = ['example7', 'example7-night', 'modern-flat', 'modern-flat-night']
VARIANTS = ['A', 'B', 'C', 'R']
BOXES = {
    'example7': {'sofa': [0, 440, 260, 660]},
    'example7-night': {'sofa': [0, 440, 260, 660]},
    'modern-flat': {'sofa': [0, 650, 760, 768], 'table': [320, 400, 600, 520]},
    'modern-flat-night': {'sofa': [0, 650, 760, 768], 'table': [320, 400, 600, 520]},
}
TEX_REL = 0.05      # textured patch: |albedo 5x5 high-pass| > TEX_REL x local 5x5 mean albedo (and > TEX_ABS)
TEX_ABS = 0.004
BLUR_SIGMA = 16.0
SPIKE_RATIO, SPIKE_FLOOR = 4.0, 0.25
SHINE = ['direct_glossy', 'indirect_glossy', 'indirect_specular']


# ---------------------------------------------------------------- helpers
def box5(a):
    p = np.pad(np.asarray(a, np.float64), 2, mode='reflect')
    return L.swv(p, (5, 5)).mean(axis=(-1, -2))


def gblur(a, sigma):
    """Gaussian blur (sigma in px, reflect padding), separable, by FFT."""
    r = int(round(3 * sigma))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    out = np.asarray(a, np.float64)
    for axis in (0, 1):
        pad = [(0, 0), (0, 0)]
        pad[axis] = (r, r)
        p = np.pad(out, pad, mode='reflect')
        n = p.shape[axis]
        kk = np.zeros(n)
        kk[:r + 1] = k[r:]
        kk[n - r:] = k[:r]
        shape = [1, 1]
        shape[axis] = -1
        q = np.fft.irfft(np.fft.rfft(p, axis=axis) * np.fft.rfft(kk).reshape(shape), n, axis=axis)
        out = q[r:n - r, :] if axis == 0 else q[:, r:n - r]
    return out


def box_mask(box, shape=(768, 1024)):
    m = np.zeros(shape, bool)
    x0, y0, x1, y1 = box
    m[y0:y1, x0:x1] = True
    return m


def spike(layer_y, ymed):
    return (layer_y > SPIKE_RATIO * L.med5(layer_y)) & (layer_y > SPIKE_FLOOR * ymed)


def names():
    out = {}
    for d in sorted(RENDERS.iterdir()):
        m = re.fullmatch(r'(.+)-([ABCR])-s(\d+)', d.name)
        if m and (d / 'final.npz').exists() and (d / 'done.json').exists():
            out[(m.group(1), m.group(2), int(m.group(3)))] = d
    return out


def mean2(vals):
    v = [x for x in vals if x is not None]
    return float(np.mean(v)) if v else None


# ---------------------------------------------------------------- per render
def regions_for(case, runs):
    """Region masks of a case from its A seed-11 render (own albedo), and the window ring from example7's sky_mask."""
    d = runs[(case, 'A', 11)]
    m = np.load(d / 'measure.npz')
    alb = L.lum(m['albedo'])
    p = np.pad(alb.astype(np.float32), 2, mode='reflect')
    win = L.swv(p, (5, 5)).reshape(alb.shape + (25,))
    flat = (win.max(-1) - win.min(-1)) < np.maximum(0.1 * win.mean(-1), 0.02)
    regs = {'light flat surfaces': (alb > 0.5) & flat}
    for name, box in BOXES[case].items():
        regs[name] = box_mask(box)
    # textured patches: albedo high-pass strong, inside the sofa box
    hp = alb - box5(alb)
    tex = (np.abs(hp) > np.maximum(TEX_REL * box5(alb), TEX_ABS)) & box_mask(BOXES[case]['sofa'])
    regs['textured sofa'] = tex
    src = runs.get(('example7', 'A', 11))
    if case.startswith('example7') and src is not None:
        sm = np.load(src / 'final.npz')['sky_mask']
        sky = sm >= 0.5
        regs['window frame ring'] = L.dilate(sky, 6) & ~sky
    return regs, alb, flat


def render_data(d, full):
    """What one render needs. full: also the layers for the spike analysis."""
    png = np.asarray(Image.open(d / 'final.png').convert('RGB')).astype(np.float64)
    y = png @ L.LUMA
    f = np.load(d / 'final.npz')
    out = {'y': y, 'dev': y - L.med5(y, np.float64), 'yf_mean': float(L.lum(f['radiance']).mean())}
    done = json.load(open(d / 'done.json'))
    out['done'] = done
    out['checks'] = json.load(open(d / 'checks.json')) if (d / 'checks.json').exists() else None
    a = np.load(d / 'adapt.npz') if (d / 'adapt.npz').exists() else None
    if a is not None:
        sc = a['samplecount'].astype(np.float64)
        nz = a['noise']
        out['adapt'] = {'spp_min': float(sc.min()), 'spp_mean': float(sc.mean()), 'spp_max': float(sc.max()),
                        'spp_p1': float(np.percentile(sc, 1)), 'spp_p99': float(np.percentile(sc, 99)),
                        'spp_cv': float(sc.std() / max(sc.mean(), 1e-9)),
                        'noise_mean': float(nz.mean()), 'noise_max': float(nz.max())}
    if full:
        m = np.load(d / 'measure.npz')
        s = np.load(d / 'shine.npz')
        yf = L.lum(f['radiance'])
        ymed = L.med5(yf)
        yd, yi = L.lum(m['direct']), L.lum(m['indirect'])
        out['spk'] = {'direct': spike(yd, ymed), 'indirect': spike(yi, ymed)}
        out['spk'] |= {k: spike(L.lum(s[k]), ymed) for k in SHINE}
        out['shine_peak'] = {k: float(L.lum(s[k]).max()) for k in SHINE}
    return out


def dot_counts(dev, regs):
    res = {}
    for t in (16, 32):
        D = dev > t
        res[f'dots{t}'] = {'whole frame': int(D.sum())}
        for name, R in regs.items():
            res[f'dots{t}'][name] = int((D & R).sum())
    return res


# ---------------------------------------------------------------- pairs
def detail_vs(yv, yr, regs):
    """Textured-patch detail of image yv against reference yr, and blotchiness over light flat surfaces."""
    tex = regs['textured sofa']
    flat = regs['light flat surfaces']
    hv, hr = yv - box5(yv), yr - box5(yr)
    res = {'tex_pixels': int(tex.sum()),
           'tex_corr': float(np.corrcoef(hv[tex], hr[tex])[0, 1]),
           'tex_hp_energy_ratio': float((hv[tex] ** 2).mean() / (hr[tex] ** 2).mean()),
           'tex_hp_rms_ratio': float(np.sqrt((hv[tex] ** 2).mean() / (hr[tex] ** 2).mean())),
           'flat_hp_rms_codes': float(np.sqrt((hv[flat] ** 2).mean())),
           'flat_hp_rms_ref_codes': float(np.sqrt((hr[flat] ** 2).mean()))}
    diff = gblur(yv, BLUR_SIGMA) - gblur(yr, BLUR_SIGMA)
    res['blotch_codes'] = float(diff[flat].std())
    return res


def repeat_shares(Da, Db, classes):
    """For each class (a mask over the dots of render a), the share that is also a dot of render b at +-0 px (and +-1)."""
    Db1 = L.box_dilate(Db, 1)
    res = {'base_rate_pixel_is_dot_in_b': float(Db.mean()), 'base_rate_within1': float(Db1.mean())}
    for name, M in classes.items():
        M = M & Da
        n = int(M.sum())
        res[name] = {'n': n, 'same_pixel': float((M & Db).sum() / n) if n else None,
                     'within1': float((M & Db1).sum() / n) if n else None}
    return res


def classes_for(dev, spk, flat_albedo, alb, T=16):
    D = dev > T
    diffuse = spk['direct'] | spk['indirect']
    shine_any = spk['direct_glossy'] | spk['indirect_glossy'] | spk['indirect_specular']
    shine_any3 = L.box_dilate(shine_any, 1)
    diffuse3 = L.box_dilate(diffuse, 1)
    cls = {'all dots': D, 'diffuse spike': D & diffuse, 'no diffuse spike': D & ~diffuse,
           'no diffuse spike, shine spike': D & ~diffuse & shine_any,
           'no diffuse spike, no shine spike': D & ~diffuse & ~shine_any,
           'no diffuse spike within 3x3': D & ~diffuse3,
           'no diffuse spike within 3x3, shine spike within 3x3': D & ~diffuse3 & shine_any3,
           'no diffuse spike within 3x3, no shine spike within 3x3': D & ~diffuse3 & ~shine_any3}
    return cls


def classification(dev, spk, flat_albedo, alb, T=16, region=None):
    D = dev > T
    cls = classes_for(dev, spk, flat_albedo, alb, T)
    if region is not None:
        cls = {k: v & region for k, v in cls.items()}
        D = D & region
    res = {'dots': int(D.sum())}
    for k, M in cls.items():
        res[k] = int(M.sum())
    nod = cls['no diffuse spike']
    res['no diffuse spike: by shine layer'] = {k: int((nod & spk[k]).sum()) for k in SHINE}
    res['no diffuse spike: albedo'] = {'flat albedo': int((nod & flat_albedo).sum()),
                                       'albedo structure': int((nod & ~flat_albedo).sum()),
                                       'dark albedo <0.1': int((nod & (alb < 0.1)).sum())}
    return res


def region_set(regs):
    """The regions the classification and the seed repeat are reported for (whole frame, and the places named in the
    question: sofa = dark leather at night, the table, the window frame ring, light flat surfaces = walls)."""
    out = {'whole frame': None}
    for k in ('light flat surfaces', 'sofa', 'table', 'window frame ring'):
        if k in regs:
            out[k] = regs[k]
    return out


# ---------------------------------------------------------------- main
def main():
    runs = names()
    print(f'{len(runs)} renders', flush=True)
    results = {'renders': sorted('-'.join(map(str, k)) for k in runs), 'cases': {}}
    for case in CASES:
        if (case, 'A', 11) not in runs:
            continue
        regs, alb, flat = regions_for(case, runs)
        cr = {'region_pixels': {k: int(v.sum()) for k, v in regs.items()}, 'renders': {}}
        data = {}
        for (c, v, s), d in runs.items():
            if c != case:
                continue
            print('  render', case, v, s, flush=True)
            full = v == 'A' or v in ('B', 'C')  # layers for every non-R render (repeat shares for B and C too)
            data[(v, s)] = rd = render_data(d, full)
            done = rd['done']
            entry = {'samples': done.get('samples'), 'render_s': done['times']['render_s'],
                     'denoise_s': done['times']['denoise_s'], 'load_s': done['times']['load_s'],
                     'start_s': done['times']['start_s'], 'stopped': done.get('stopped'),
                     'mean_luminance_linear': rd['yf_mean'], 'adapt': rd.get('adapt'), 'checks': rd['checks']}
            entry |= dot_counts(rd['dev'], regs)
            cr['renders'][f'{v}-s{s}'] = entry
        # light change vs A (same seed; R against the mean of A's seeds)
        a_mean = mean2([data[('A', s)]['yf_mean'] for s in (11, 12) if ('A', s) in data])
        for (v, s), rd in data.items():
            ref = data.get(('A', s), {}).get('yf_mean') if v != 'R' else a_mean
            cr['renders'][f'{v}-s{s}']['light_vs_A'] = rd['yf_mean'] / ref if ref else None
        # detail and blotchiness against R and against A
        det = {}
        for (v, s), rd in data.items():
            if v == 'R':
                continue
            e = {}
            if ('R', 21) in data:
                e['vs_R'] = detail_vs(rd['y'], data[('R', 21)]['y'], regs)
            if v != 'A' and ('A', s) in data:
                e['vs_A_same_seed'] = detail_vs(rd['y'], data[('A', s)]['y'], regs)
            if v == 'A' and ('A', 12 if s == 11 else 11) in data and s == 11:
                e['vs_A_other_seed'] = detail_vs(rd['y'], data[('A', 12)]['y'], regs)
            if v != 'A' and ('A', 12 if s == 11 else 11) in data:
                e['vs_A_other_seed'] = detail_vs(rd['y'], data[('A', 12 if s == 11 else 11)]['y'], regs)
            det[f'{v}-s{s}'] = e
        cr['detail'] = det
        # seed-pair blotchiness (no reference needed): std of the blurred difference of the two seeds / sqrt 2
        sp = {}
        flatm = regs['light flat surfaces']
        for v in ('A', 'B', 'C'):
            if (v, 11) in data and (v, 12) in data:
                diff = gblur(data[(v, 11)]['y'], BLUR_SIGMA) - gblur(data[(v, 12)]['y'], BLUR_SIGMA)
                sp[v] = float(diff[flatm].std() / np.sqrt(2))
        cr['blotch_from_seed_pair'] = sp
        # shine classification and seed repeat, per variant that has both layers
        cls_res, rep = {}, {}
        rsets = region_set(regs)
        for (v, s), rd in data.items():
            if 'spk' in rd:
                cls_res[f'{v}-s{s}'] = {str(T): {rn: classification(rd['dev'], rd['spk'], flat, alb, T, rm)
                                                 for rn, rm in rsets.items()} for T in (16, 32)}
        for v in ('A', 'B', 'C'):
            if (v, 11) in data and (v, 12) in data and 'spk' in data[(v, 11)] and 'spk' in data[(v, 12)]:
                rep[v] = {}
                for T in (16, 32):
                    d11, d12 = data[(v, 11)], data[(v, 12)]
                    c11 = classes_for(d11['dev'], d11['spk'], flat, alb, T)
                    c12 = classes_for(d12['dev'], d12['spk'], flat, alb, T)
                    D11, D12 = d11['dev'] > T, d12['dev'] > T
                    rep[v][str(T)] = {}
                    for rn, rm in rsets.items():
                        m = np.ones_like(D11) if rm is None else rm
                        rep[v][str(T)][rn] = {
                            '11_in_12': repeat_shares(D11 & m, D12, {k: x & m for k, x in c11.items()}),
                            '12_in_11': repeat_shares(D12 & m, D11, {k: x & m for k, x in c12.items()})}
        cr['classification'] = cls_res
        cr['seed_repeat'] = rep
        results['cases'][case] = cr
    (TRIAL / 'results.json').write_text(json.dumps(results, indent=1))
    write_md(results)
    print('done')


# ---------------------------------------------------------------- report
def f1(x, nd=1):
    return '-' if x is None else f'{x:.{nd}f}'


def cell(vals, nd=0):
    v = [x for x in vals if x is not None]
    if not v:
        return '-'
    if len(v) == 1:
        return f'{v[0]:.{nd}f} ({v[0]:.{nd}f})'
    return f'{np.mean(v):.{nd}f} ({", ".join(f"{x:.{nd}f}" for x in v)})'


def get(cr, v, key, region, T=16, seeds=(11, 12)):
    out = []
    for s in seeds:
        e = cr['renders'].get(f'{v}-s{s}')
        out.append(None if e is None else e[f'dots{T}'].get(region))
    return out


def write_md(res):
    lines = ['# Plan 5 trial: sharpness 0 and early adaptive sampling', '',
             'Variants: A today (OIDN sharpness 0.1, default adaptive), B sharpness 0, C sharpness 0 + noise estimation on its '
             'own AUTOLINEAR+gamma pipeline (warmup 8, step 8), R reference (B at 8x the samples, seed 21). '
             'Seeds 11 and 12. Tables show the mean of the two seeds, then both values (seed 11, seed 12).', '']
    for T in (16, 32):
        lines += [f'## Dots > {T} codes (count; mean of seeds, then each seed)', '']
        for case, cr in res['cases'].items():
            regions = ['whole frame'] + list(cr['region_pixels'])
            lines += [f'### {case}', '', '| region (pixels) | A | B | C | R (s21) |', '|---|---|---|---|---|']
            for reg in regions:
                px = '' if reg == 'whole frame' else f' ({cr["region_pixels"][reg]})'
                row = [cell(get(cr, v, 'dots', reg, T, (21,) if v == 'R' else (11, 12))) for v in VARIANTS]
                lines.append(f'| {reg}{px} | ' + ' | '.join(row) + ' |')
            lines.append('')
    lines += ['## Light change (mean linear luminance of final.npz relative to A, same seed; R against the mean of A)', '',
              '| case | B s11 | B s12 | C s11 | C s12 | R |', '|---|---|---|---|---|---|']
    for case, cr in res['cases'].items():
        r = cr['renders']
        lines.append(f'| {case} | ' + ' | '.join(f1(r.get(k, {}).get('light_vs_A'), 4) for k in
                                                 ('B-s11', 'B-s12', 'C-s11', 'C-s12', 'R-s21')) + ' |')
    lines += ['', '## Time and samples (per render: samples, render_s, denoise_s)', '',
              '| case | variant | s11 | s12 | s21 |', '|---|---|---|---|---|']
    for case, cr in res['cases'].items():
        for v in VARIANTS:
            row = []
            for s in (11, 12, 21):
                e = cr['renders'].get(f'{v}-s{s}')
                row.append('-' if e is None else f'{e["samples"]} spp, {f1(e["render_s"])} s, den {f1(e["denoise_s"])} s')
            if any(x != '-' for x in row):
                lines.append(f'| {case} | {v} | ' + ' | '.join(row) + ' |')
    lines += ['', '## Samples per pixel after the render (SAMPLECOUNT) and the noise map', '',
              '| render | spp min / p1 / mean / p99 / max | spp CV | noise mean | noise max |', '|---|---|---|---|---|']
    for case, cr in res['cases'].items():
        for k, e in cr['renders'].items():
            a = e.get('adapt')
            if a:
                lines.append(f'| {case} {k} | {a["spp_min"]:.0f} / {a["spp_p1"]:.0f} / {a["spp_mean"]:.1f} / {a["spp_p99"]:.0f} / '
                             f'{a["spp_max"]:.0f} | {a["spp_cv"]:.3f} | {a["noise_mean"]:.3f} | {a["noise_max"]:.3f} |')
    lines += ['', '## Detail on textured sofa patches and blotchiness on light flat surfaces', '',
              'Textured patch: pixels in the sofa box where the albedo 5x5 high-pass exceeds '
              f'{TEX_REL:.0%} of the local mean albedo (and {TEX_ABS}). tex_corr: correlation of the luma 5x5 high-pass with the '
              'reference image; energy: mean square of that high-pass relative to the reference (below 1 = smeared, above 1 = '
              f'noisier). Blotchiness: std (codes) of the {BLUR_SIGMA:g}-px Gaussian blur of the variant minus that of the '
              'reference over light flat surfaces. flat hp rms: fine-scale (5x5 high-pass) rms on light flat surfaces, in codes.', '']
    for case, cr in res['cases'].items():
        for refkey, title in (('vs_R', 'against R (seed 21, 8x samples)'), ('vs_A_same_seed', 'against A, same seed'),
                              ('vs_A_other_seed', 'against A, the other seed')):
            rows = [(k, e[refkey]) for k, e in cr['detail'].items() if refkey in e]
            if not rows:
                continue
            lines += [f'### {case}: {title}', '', '| render | tex px | tex corr | hp energy ratio | hp rms ratio | blotch (codes) | '
                      'flat hp rms (codes) | ref flat hp rms |', '|---|---|---|---|---|---|---|---|']
            for k, e in rows:
                lines.append(f'| {k} | {e["tex_pixels"]} | {e["tex_corr"]:.3f} | {e["tex_hp_energy_ratio"]:.3f} | '
                             f'{e["tex_hp_rms_ratio"]:.3f} | {e["blotch_codes"]:.3f} | {e["flat_hp_rms_codes"]:.3f} | '
                             f'{e["flat_hp_rms_ref_codes"]:.3f} |')
            lines.append('')
        if cr['blotch_from_seed_pair']:
            lines.append(f'Blotchiness from the seed pair (std of blurred s11 - s12, / sqrt 2, codes), {case}: ' +
                         ', '.join(f'{v} {x:.3f}' for v, x in cr['blotch_from_seed_pair'].items()))
            lines.append('')
    lines += ['## Shine classification of the dots (A today, then B; the spike rule: layer > 4x its own 5x5 median and > 0.25 x local denoised '
              'luminance; mean of the two seeds, then each)', '']
    cols = [('dots', 'dots'), ('diffuse spike', 'diffuse spike'), ('no diffuse spike', 'no diffuse spike'),
            ('no diffuse spike, shine spike', '+ shine spike'), ('no diffuse spike, no shine spike', '+ no shine spike'),
            ('no diffuse spike within 3x3', 'no diffuse spike within 3x3'),
            ('no diffuse spike within 3x3, shine spike within 3x3', '+ shine within 3x3'),
            ('no diffuse spike within 3x3, no shine spike within 3x3', '+ no shine within 3x3')]
    for var in ('A', 'B'):
        for T in ('16', '32'):
            for case, cr in res['cases'].items():
                ks = [k for k in cr['classification'] if k.startswith(var + '-')]
                if not ks:
                    continue
                lines += [f'### {var}: {case}, dots > {T}', '', '| region | ' + ' | '.join(c[1] for c in cols) + ' |',
                          '|---|' + '---|' * len(cols)]
                for rn in cr['classification'][ks[0]][T]:
                    cells = [cell([cr['classification'][k][T][rn][c[0]] for k in ks]) for c in cols]
                    lines.append(f'| {rn} | ' + ' | '.join(cells) + ' |')
                lines.append('')
        lines += [f'### {var}: which shine layer, and what albedo, the no-diffuse-spike dots (> 16) have (mean of the seeds)', '',
                  '| case | region | no diffuse spike | direct glossy | indirect glossy | indirect specular | flat albedo | '
                  'albedo structure | dark albedo <0.1 |', '|---|---|---|---|---|---|---|---|---|']
        for case, cr in res['cases'].items():
            ks = [k for k in cr['classification'] if k.startswith(var + '-')]
            if not ks:
                continue
            for rn in cr['classification'][ks[0]]['16']:
                g = [cr['classification'][k]['16'][rn] for k in ks]
                lines.append(f'| {case} | {rn} | {cell([x["no diffuse spike"] for x in g])} | '
                             + ' | '.join(cell([x['no diffuse spike: by shine layer'][l] for x in g]) for l in SHINE) + ' | '
                             + ' | '.join(cell([x['no diffuse spike: albedo'][l] for x in g])
                                          for l in ('flat albedo', 'albedo structure', 'dark albedo <0.1')) + ' |')
    lines += ['', '## Seed repeat: share of a seed\'s dots that is also a dot at the same pixel (+-0 px; in brackets +-1 px) in the '
              'other seed', '', 'Structure repeats across seeds, noise does not. Cells: mean of the two directions (11 in 12, 12 in 11), '
              'n dots. base = chance that a given pixel is a dot in the other seed (+-0 / within +-1).', '']
    for T in ('16', '32'):
        for v in ('A', 'B', 'C'):
            rows = [(case, cr['seed_repeat'][v][T]) for case, cr in res['cases'].items()
                    if v in cr['seed_repeat'] and T in cr['seed_repeat'][v]]
            if not rows:
                continue
            lines += [f'### {v}, dots > {T}', '', '| case | region | base | diffuse spike | no diffuse spike | no spike + shine spike | '
                      'no spike, no shine spike | no spike within 3x3 + no shine within 3x3 |', '|---|---|---|---|---|---|---|---|']
            for case, r_all in rows:
                for rn, r in r_all.items():
                    def sh(name):
                        a, b = r['11_in_12'][name], r['12_in_11'][name]
                        xs = [x['same_pixel'] for x in (a, b) if x['same_pixel'] is not None]
                        x1 = [x['within1'] for x in (a, b) if x['within1'] is not None]
                        if not xs:
                            return '-'
                        return f'{np.mean(xs):.2f} ({np.mean(x1):.2f}), n={a["n"]}+{b["n"]}'
                    base = r['11_in_12']
                    lines.append(f'| {case} | {rn} | {base["base_rate_pixel_is_dot_in_b"]:.3f} / {base["base_rate_within1"]:.3f} | '
                                 f'{sh("diffuse spike")} | {sh("no diffuse spike")} | {sh("no diffuse spike, shine spike")} | '
                                 f'{sh("no diffuse spike, no shine spike")} | '
                                 f'{sh("no diffuse spike within 3x3, no shine spike within 3x3")} |')
            lines.append('')
    lines += ['## LuxCore property check', '']
    for case, cr in res['cases'].items():
        for k, e in cr['renders'].items():
            c = e.get('checks')
            if c:
                sp = c.get('sharpness_proof')
                lines.append(f'- {case} {k}: props {c.get("properties")}, missing {c.get("missing_properties")}, '
                             f'output errors {c.get("output_errors")}, sharpness proof {sp}')
    rs = sum(e['render_s'] for cr in res['cases'].values() for e in cr['renders'].values())
    try:
        wall = sum(float(x) for x in (RENDERS / 'wall_seconds.txt').read_text().split()) / 60
    except OSError:
        wall = None
    lines += ['', '## Notes', '',
              f'- GPU time: sum of render_s over the {sum(len(cr["renders"]) for cr in res["cases"].values())} renders = {rs / 60:.1f} min; '
              f'wall time of the worker runs (load, render, denoise, write, one failed first attempt of 28 s) = '
              f'{"-" if wall is None else f"{wall:.1f}"} min.',
              '- Samples: the samples column is what done.json reports (the halt is haltspp, polled; the GPU overshoots it by a few '
              'passes); the mean SAMPLECOUNT per pixel is in the samples-per-pixel table.',
              '- Region masks come from the A seed-11 render of each case (albedo), so every variant is counted on the same pixels; '
              'the window ring of example7-night uses example7\'s sky_mask. modern-flat has no sky_mask, so no ring.',
              '- Property check: every added property was read back from the session config (checks.json), the log has no '
              'rejection, and its effect is measurable: with sharpness 0.1 (A) no pixel of the denoised output is below 0.1 x the raw '
              'pixel (out >= s x raw), with sharpness 0 (B, C, R) hundreds to thousands are. C\'s noise estimation ran '
              '(SAMPLECOUNT is non-uniform from the first passes, see the samples-per-pixel table).']
    (TRIAL / 'results.md').write_text('\n'.join(lines) + '\n')


if __name__ == '__main__':
    main()
