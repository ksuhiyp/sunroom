"""Per-case dot diagnosis. Writes results JSON + a per-pixel npz (dots and their attributes) to ../out/.
Run: render-core/.venv/bin/python dots_analysis.py [case ...]
"""
import json
import sys
from pathlib import Path

import numpy as np

import dotlib as L

OUT = Path(__file__).resolve().parent.parent / 'out'
OUT.mkdir(exist_ok=True)

DOT_T = (16, 32)
RATIO_DOT = 4.0          # layer outlier: > 4x own 5x5 median ...
FLOOR_PRIMARY = 0.25     # ... and > 0.25 x local (5x5 median) denoised luminance
FLOORS = [0.0, 0.05, 0.25, 1.0]
RATIO_FIREFLY = 8.0


def size_bins(sizes):
    s = np.asarray(sizes)[1:]
    return {'1': int((s == 1).sum()), '2': int((s == 2).sum()), '3-4': int(((s >= 3) & (s <= 4)).sum()),
            '5-9': int(((s >= 5) & (s <= 9)).sum()), '>=10': int((s >= 10).sum()), 'n': int(len(s)),
            'max': int(s.max()) if len(s) else 0}


def analyse(c):
    d = L.load_case(c)
    ypng, yf = d['ypng'], d['yf']
    h, w = ypng.shape
    dev = ypng - L.med5(ypng, np.float64)
    res = {'case': c}
    masks = {t: dev > t for t in DOT_T}
    D = masks[16]
    res['dots'] = {str(t): int(masks[t].sum()) for t in DOT_T}
    res['dots_per_mpx'] = {str(t): masks[t].sum() / L.MPX for t in DOT_T}
    # clusters (8-connected, each threshold in its own mask)
    clus = {}
    for t in DOT_T:
        lab, sizes = L.components(masks[t])
        b = size_bins(sizes)
        npx = int(masks[t].sum())
        single_px = int((sizes[1:] == 1).sum())
        b['dot_pixels'] = npx
        b['share_pixels_in_singletons'] = single_px / max(npx, 1)
        b['share_pixels_in_clusters_ge2'] = 1 - single_px / max(npx, 1)
        b['share_pixels_in_clusters_ge5'] = float((sizes[lab[masks[t]]] >= 5).mean()) if npx else 0
        clus[str(t)] = b
        if t == 16:
            lab16, sizes16 = lab, sizes
    res['clusters'] = clus
    res['dot_excess_codes'] = {'median': float(np.median(dev[D])), 'p90': float(np.percentile(dev[D], 90)),
                               'max': float(dev[D].max())}

    # raw layers
    ymed = L.med5(yf)                    # local denoised brightness (linear)
    layers = {'direct': d['yd'], 'indirect': d['yi']}
    meds = {k: L.med5(v) for k, v in layers.items()}
    ssum = d['yd'] + d['yi'] + d['ye']
    meds['sum'] = L.med5(ssum)
    layers['sum'] = ssum
    yd_, yi_ = layers['direct'], layers['indirect']

    def outlier(k, ratio, floor):
        return (layers[k] > ratio * meds[k]) & (layers[k] > floor * ymed)

    # attribution at the pixel (primary floor), plus sensitivity over floors
    attr = {}
    for fl in FLOORS:
        od, oi = outlier('direct', RATIO_DOT, fl), outlier('indirect', RATIO_DOT, fl)
        for t in DOT_T:
            M = masks[t]
            n = int(M.sum())
            cats = {'direct only': int((M & od & ~oi).sum()), 'indirect only': int((M & ~od & oi).sum()),
                    'both': int((M & od & oi).sum()), 'neither': int((M & ~od & ~oi).sum())}
            ctrl = ~M
            # control: the same test on all pixels that are not dots
            cc = {'direct only': float((ctrl & od & ~oi).mean() * ctrl.size / ctrl.sum()),
                  'indirect only': float((ctrl & ~od & oi).mean() * ctrl.size / ctrl.sum()),
                  'both': float((ctrl & od & oi).mean() * ctrl.size / ctrl.sum()),
                  'neither': float((ctrl & ~od & ~oi).mean() * ctrl.size / ctrl.sum())}
            attr[f'floor{fl}_t{t}'] = {'n': n, 'counts': cats, 'shares': {k: v / max(n, 1) for k, v in cats.items()},
                                       'control_shares_nondot_pixels': cc}
    res['attribution'] = attr

    od, oi = outlier('direct', RATIO_DOT, FLOOR_PRIMARY), outlier('indirect', RATIO_DOT, FLOOR_PRIMARY)
    # neighbourhood sensitivity (3x3 any outlier) and component-level (any outlier in the component dilated by 1)
    od3, oi3 = L.box_dilate(od, 1), L.box_dilate(oi, 1)
    res['attribution_3x3'] = {}
    for t in DOT_T:
        M = masks[t]
        n = int(M.sum())
        res['attribution_3x3'][str(t)] = {
            'direct only': int((M & od3 & ~oi3).sum()) / n, 'indirect only': int((M & ~od3 & oi3).sum()) / n,
            'both': int((M & od3 & oi3).sum()) / n, 'neither': int((M & ~od3 & ~oi3).sum()) / n}
    # raw-ratio at the dot vs everywhere (medians)
    def ratio(k):
        return layers[k] / np.maximum(meds[k], 1e-12 * max(layers[k].max(), 1))  # median 0 gives a huge ratio: read medians with care
    rr = {}
    for k in ('direct', 'indirect', 'sum'):
        r = ratio(k)
        rr[k] = {'dot_median_ratio': float(np.median(r[D])), 'nondot_median_ratio': float(np.median(r[~D])),
                 'dot_p90_ratio': float(np.percentile(r[D], 90)), 'nondot_p90_ratio': float(np.percentile(r[~D], 90))}
    res['raw_ratio_at_pixel'] = rr
    # layer share of local final brightness at dots (how much of the dot pixel's linear radiance the diffuse layers explain)
    res['diffuse_over_final_at_dot_median'] = float(np.median((ssum[D]) / np.maximum(yf[D], 1e-12)))
    res['diffuse_over_final_nondot_median'] = float(np.median((ssum[~D]) / np.maximum(yf[~D], 1e-12)))
    res['final_linear_excess_at_dot_median'] = float(np.median(yf[D] / np.maximum(ymed[D], 1e-12)))
    # emission at / near the dot (emissive geometry)
    em3 = L.box_dilate(d['emis_any'], 1)
    res['emission_near_dot_3x3_share'] = {str(t): float((masks[t] & em3).sum() / masks[t].sum()) for t in DOT_T}
    res['emission_near_nondot_3x3_share'] = float((em3 & ~D).sum() / (~D).sum())

    # albedo band at the dot
    alb = d['alb']
    band = {'dark <0.1': alb < 0.1, 'mid 0.1-0.5': (alb >= 0.1) & (alb <= 0.5), 'light >0.5': alb > 0.5}
    res['albedo_band'] = {}
    for t in DOT_T:
        M = masks[t]
        res['albedo_band'][str(t)] = {k: int((M & v).sum()) for k, v in band.items()}
    res['albedo_band_allpixels'] = {k: float(v.mean()) for k, v in band.items()}
    # albedo-flat (texture/edge ruled out): 5x5 albedo range < 10 % of mean (or < 0.02 absolute)
    p = np.pad(alb.astype(np.float32), 2, mode='reflect')
    win = L.swv(p, (5, 5)).reshape(alb.shape + (25,))
    rng, mean = win.max(-1) - win.min(-1), win.mean(-1)
    flat = rng < np.maximum(0.1 * mean, 0.02)
    res['albedo_flat_5x5'] = {'share_of_dots16': float((D & flat).sum() / D.sum()),
                              'share_of_all_pixels': float(flat.mean())}


    reg, sky, near = L.region_map(c, d)
    sm, smsrc = L.sky_mask_for(c, d)
    # ---- finer reading of the primary attribution ----
    cat_id = np.full(D.shape, -1, np.int8)   # 0 direct only, 1 indirect only, 2 both, 3 neither
    cat_id[od & ~oi] = 0; cat_id[~od & oi] = 1; cat_id[od & oi] = 2; cat_id[~od & ~oi] = 3
    CATN = ['direct only', 'indirect only', 'both', 'neither']
    ymed_floor = FLOOR_PRIMARY * ymed
    weak = ((layers['direct'] > 2 * meds['direct']) & (layers['direct'] > ymed_floor)) | \
           ((layers['indirect'] > 2 * meds['indirect']) & (layers['indirect'] > ymed_floor))
    emis_near = em3
    structure = ~flat
    dark = alb < 0.1
    res['attr_by_albedo_structure'] = {}
    for t in DOT_T:
        M = masks[t]
        res['attr_by_albedo_structure'][str(t)] = {
            'flat albedo': {CATN[i]: int((M & flat & (cat_id == i)).sum()) for i in range(4)},
            'albedo structure': {CATN[i]: int((M & structure & (cat_id == i)).sum()) for i in range(4)}}
    # neither, exclusive tree (D16)
    N = D & (cat_id == 3)
    tree = {}
    rest = N.copy()
    for name, cond in [('weak diffuse spike (2-4x)', weak), ('emissive pixel within 1 px', emis_near),
                       ('albedo structure (texture/edge)', structure), ('dark albedo, flat (<0.1)', dark)]:
        tree[name] = int((rest & cond).sum()); rest = rest & ~cond
    tree['rest: light/mid flat albedo, no diffuse spike'] = int(rest.sum())
    res['neither_tree16'] = tree
    # same for D32
    N32 = masks[32] & (cat_id == 3); rest = N32.copy(); tree32 = {}
    for name, cond in [('weak diffuse spike (2-4x)', weak), ('emissive pixel within 1 px', emis_near),
                       ('albedo structure (texture/edge)', structure), ('dark albedo, flat (<0.1)', dark)]:
        tree32[name] = int((rest & cond).sum()); rest = rest & ~cond
    tree32['rest: light/mid flat albedo, no diffuse spike'] = int(rest.sum())
    res['neither_tree32'] = tree32
    # component size by attribution (D16 mask components)
    csz = sizes16[lab16]
    res['cluster_by_attr16'] = {CATN[i]: {'n': int((D & (cat_id == i)).sum()),
                                          'share_singleton': float((csz[D & (cat_id == i)] == 1).mean()) if (D & (cat_id == i)).any() else None,
                                          'median_component_px': float(np.median(csz[D & (cat_id == i)])) if (D & (cat_id == i)).any() else None}
                                for i in range(4)}
    # flat-albedo dots only: size
    res['cluster_flat_albedo16'] = {'share_singleton': float((csz[D & flat] == 1).mean()), 'n': int((D & flat).sum())}
    # linear 8x outliers in the denoised image itself, and the share of raw fireflies they coincide with
    yfo8 = (yf > 8 * ymed)
    yfo4 = (yf > 4 * ymed)
    res['final_linear_outliers'] = {'gt8x_count': int(yfo8.sum()), 'gt8x_per_mpx': float(yfo8.sum() / L.MPX),
                                    'gt4x_count': int(yfo4.sum()), 'gt4x_per_mpx': float(yfo4.sum() / L.MPX)}
    # raw total-ish (direct+indirect+emission) 8x and 4x with the same ratio test on the layers' sum
    sum8 = (ssum > 8 * meds['sum']) & (ssum > ymed_floor); sum4 = (ssum > 4 * meds['sum']) & (ssum > ymed_floor)
    res['raw_sum_outliers'] = {'gt8x_per_mpx': float(sum8.sum() / L.MPX), 'gt4x_per_mpx': float(sum4.sum() / L.MPX)}


    # diffuse-layer share of the denoised luminance at the dots, per category (low = glossy/specular dominated pixel)
    sfrac = ssum / np.maximum(yf, 1e-12)
    res['diffuse_share_of_final_by_cat16'] = {CATN[i]: float(np.median(sfrac[D & (cat_id == i)])) if (D & (cat_id == i)).any() else None
                                              for i in range(4)}
    res['diffuse_share_of_final_nondot_median'] = float(np.median(sfrac[~D]))

    # 'neither' dots outside the sky picture: how much of the denoised luminance the three raw layers explain
    nots = ~sky
    res['neither_by_diffuse_share'] = {}
    for t in DOT_T:
        N = masks[t] & nots & (cat_id == 3)
        n = int(N.sum())
        res['neither_by_diffuse_share'][str(t)] = {
            'n': n, 'diffuse <10% of final': int((N & (sfrac < 0.1)).sum()), 'diffuse 10-50%': int((N & (sfrac >= 0.1) & (sfrac < 0.5)).sum()),
            'diffuse >=50%': int((N & (sfrac >= 0.5)).sum()), 'median_share': float(np.median(sfrac[N])) if n else None}
    # the same for all dots (any category) outside the sky picture
    res['all_dots_by_diffuse_share'] = {}
    for t in DOT_T:
        N = masks[t] & nots
        res['all_dots_by_diffuse_share'][str(t)] = {'n': int(N.sum()), 'diffuse <10% of final': int((N & (sfrac < 0.1)).sum()),
                                                    'diffuse 10-50%': int((N & (sfrac >= 0.1) & (sfrac < 0.5)).sum()),
                                                    'diffuse >=50%': int((N & (sfrac >= 0.5)).sum())}
    res['nondot_by_diffuse_share'] = {'diffuse <10% of final': float(((sfrac < 0.1) & nots & ~D).sum() / (nots & ~D).sum()),
                                      'diffuse 10-50%': float(((sfrac >= 0.1) & (sfrac < 0.5) & nots & ~D).sum() / (nots & ~D).sum()),
                                      'diffuse >=50%': float(((sfrac >= 0.5) & nots & ~D).sum() / (nots & ~D).sum())}

    # light flat-albedo surfaces (walls, ceilings, light floors; albedo > 0.5 and flat 5x5): dots, rate, attribution
    lf = (alb > 0.5) & flat
    M = D & lf
    res['light_flat_surfaces'] = {'pixels': int(lf.sum()), 'dots16': int(M.sum()), 'per_kpx16': float(M.sum() / lf.sum() * 1000),
                                  'dots32': int((masks[32] & lf).sum()), 'per_kpx32': float((masks[32] & lf).sum() / lf.sum() * 1000),
                                  'attr16': {CATN[i]: int((M & (cat_id == i)).sum()) for i in range(4)},
                                  'attr32': {CATN[i]: int((masks[32] & lf & (cat_id == i)).sum()) for i in range(4)},
                                  'singleton_share16': float((csz[M] == 1).mean()) if M.any() else None}
    res['not_light_flat'] = {'pixels': int((~lf).sum()), 'dots16': int((D & ~lf).sum()), 'per_kpx16': float((D & ~lf).sum() / (~lf).sum() * 1000)}
    # dots outside the sky picture (sky_mask>=0.5), attribution
    if sm is not None:
        Mn = D & ~sky
        res['attr16_outside_sky_picture'] = {CATN[i]: int((Mn & (cat_id == i)).sum()) for i in range(4)}
        Mn32 = masks[32] & ~sky
        res['attr32_outside_sky_picture'] = {CATN[i]: int((Mn32 & (cat_id == i)).sum()) for i in range(4)}

    # regions
    res['sky_mask_source'] = smsrc
    res['regions'] = {}
    for i, name in enumerate(L.REGION_ORDER):
        R = reg == i
        if R.sum() == 0:
            continue
        e = {'pixels': int(R.sum())}
        for t in DOT_T:
            e[f'dots{t}'] = int((masks[t] & R).sum())
            e[f'share{t}'] = float((masks[t] & R).sum() / masks[t].sum())
            e[f'per_kpx{t}'] = float((masks[t] & R).sum() / R.sum() * 1000)
        # attribution by region (dots16)
        M = masks[16] & R
        n = int(M.sum())
        if n:
            e['attr16'] = {'direct only': int((M & od & ~oi).sum()), 'indirect only': int((M & ~od & oi).sum()),
                           'both': int((M & od & oi).sum()), 'neither': int((M & ~od & ~oi).sum())}
            e['albedo16'] = {k: int((M & v).sum()) for k, v in band.items()}
        res['regions'][name] = e
    if 'window_crop' in L.BOXES[c]:
        wm = L.box_mask(L.BOXES[c]['window_crop'])
        res['window_crop_box'] = {'pixels': int(wm.sum()), 'dots16': int((D & wm).sum()), 'dots32': int((masks[32] & wm).sum()),
                                  'per_kpx16': float((D & wm).sum() / wm.sum() * 1000)}
    # dots in partially covered sky_mask pixels (composite edge) for day cases with sky_mask
    if sm is not None:
        part = (sm > 0) & (sm < 1)
        res['sky_partial_edge'] = {'pixels': int(part.sum()), 'dots16': int((D & part).sum()),
                                   'dots16_in_sky_ge_0.5': int((D & sky).sum()),
                                   'dots16_in_pure_sky(mask==1)': int((D & (sm == 1)).sum())}

    # fireflies (8x), per Mpx, whole image and non-sky; floors: none and primary
    ff = {}
    nonsky = ~sky
    for fl in (0.0, FLOOR_PRIMARY):
        for k in ('direct', 'indirect'):
            F = outlier(k, RATIO_FIREFLY, fl)
            ff[f'{k}_floor{fl}'] = {'count': int(F.sum()), 'per_mpx': float(F.sum() / L.MPX),
                                    'per_mpx_nonsky': float((F & nonsky).sum() / (nonsky.sum() / 1e6))}
        Fu = outlier('direct', RATIO_FIREFLY, fl) | outlier('indirect', RATIO_FIREFLY, fl)
        ff[f'either_floor{fl}'] = {'count': int(Fu.sum()), 'per_mpx': float(Fu.sum() / L.MPX)}
    res['fireflies'] = ff
    # survival: firefly pixels (primary floor) that have a dot at the same pixel / within 1 / within 2 px; base rate of dots
    surv = {}
    for k in ('direct', 'indirect', 'either'):
        F = (outlier('direct', RATIO_FIREFLY, FLOOR_PRIMARY) | outlier('indirect', RATIO_FIREFLY, FLOOR_PRIMARY)) if k == 'either' \
            else outlier(k, RATIO_FIREFLY, FLOOR_PRIMARY)
        n = int(F.sum())
        e = {'n': n}
        for t in DOT_T:
            for r in (0, 1, 2):
                Dd = L.box_dilate(masks[t], r) if r else masks[t]
                e[f'dot{t}_within{r}'] = float((F & Dd).sum() / max(n, 1))
                e[f'base{t}_within{r}'] = float(Dd.mean())
        # amplitude left in the denoised image at those pixels
        if n:
            kk = 'direct' if k == 'direct' else 'indirect' if k == 'indirect' else 'sum'
            pos = F & (meds[kk] > 0)
            e['share_zero_median_background'] = float((F & (meds[kk] <= 0)).sum() / n)
            e['median_raw_ratio_pos_background'] = float(np.median((layers[kk] / np.where(meds[kk] > 0, meds[kk], 1))[pos])) if pos.any() else None
            e['median_final_linear_ratio'] = float(np.median((yf / np.maximum(ymed, 1e-12))[F]))
            e['median_final_code_excess'] = float(np.median(dev[F]))
        surv[k] = e
    res['fireflies_survival'] = surv

    # isolated fireflies: layer > 8x the MAX of its 8 neighbours (and above the local floor); a sun-patch or shadow edge is not one
    def nbr_max(a):
        p = np.pad(a.astype(np.float32), 1, mode='reflect')
        best = np.zeros(a.shape, np.float32)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dy or dx:
                    best = np.maximum(best, p[1 + dy:1 + dy + a.shape[0], 1 + dx:1 + dx + a.shape[1]])
        return best
    iso = {}
    for k in ('direct', 'indirect'):
        F = (layers[k] > 8 * nbr_max(layers[k])) & (layers[k] > FLOOR_PRIMARY * ymed)
        iso[k] = {'count': int(F.sum()), 'per_mpx': float(F.sum() / L.MPX),
                  'dot16_same_pixel': float((F & D).sum() / max(F.sum(), 1)), 'dot32_same_pixel': float((F & masks[32]).sum() / max(F.sum(), 1))}
    Fi2 = (layers['direct'] > 8 * nbr_max(layers['direct'])) & (layers['direct'] > FLOOR_PRIMARY * ymed)
    Fi3 = (layers['indirect'] > 8 * nbr_max(layers['indirect'])) & (layers['indirect'] > FLOOR_PRIMARY * ymed)
    iso['either'] = {'count': int((Fi2 | Fi3).sum()), 'per_mpx': float((Fi2 | Fi3).sum() / L.MPX),
                     'dot16_same_pixel': float(((Fi2 | Fi3) & D).sum() / max((Fi2 | Fi3).sum(), 1)),
                     'dot32_same_pixel': float(((Fi2 | Fi3) & masks[32]).sum() / max((Fi2 | Fi3).sum(), 1)),
                     'share_of_dots16_on_isolated_firefly': float((D & (Fi2 | Fi3)).sum() / D.sum()),
                     'share_of_dots32_on_isolated_firefly': float((masks[32] & (Fi2 | Fi3)).sum() / masks[32].sum())}
    res['fireflies_isolated'] = iso

    # dots with a firefly (8x) within r px  (does the dot have a spike near it?)
    Fd = outlier('direct', RATIO_FIREFLY, FLOOR_PRIMARY)
    Fi = outlier('indirect', RATIO_FIREFLY, FLOOR_PRIMARY)
    Fu = Fd | Fi
    res['dots_with_firefly_nearby'] = {}
    for t in DOT_T:
        M = masks[t]
        e = {}
        for r in (0, 1, 2):
            Fx = L.box_dilate(Fu, r) if r else Fu
            e[f'within{r}'] = float((M & Fx).sum() / M.sum())
            e[f'base_within{r}'] = float(Fx.mean())
        res['dots_with_firefly_nearby'][str(t)] = e

    # per-pixel dump for figures
    np.savez_compressed(OUT / f'{c}_dots.npz', dev=dev, od=od, oi=oi, reg=reg,
                        lab16=lab16.astype(np.int32), sizes16=sizes16)
    return res


if __name__ == '__main__':
    cases = sys.argv[1:] or L.CASES
    allres = {}
    for c in cases:
        print('==', c, flush=True)
        r = analyse(c)
        allres[c] = r
        (OUT / f'{c}.json').write_text(json.dumps(r, indent=1))
        print(json.dumps({k: r[k] for k in ('dots', 'clusters')}, indent=None)[:600])
