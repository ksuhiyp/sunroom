"""Builds the markdown tables of dot-diagnosis.md from ../out/*.json. Writes ../out/tables.md (sections keyed '## T<n>')."""
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / 'out'
CASES = ['example7-night', 'modern-flat-night', 'example7', 'modern-flat', 'example7-low-sun']
R = {c: json.loads((OUT / f'{c}.json').read_text()) for c in CASES}
DET = json.loads((OUT / 'details.json').read_text())
HEAD = json.loads((OUT / 'headroom.json').read_text())
WB = json.loads((OUT / 'wallbox_fireflies.json').read_text())
MPX = 768 * 1024 / 1e6
CATN = ['direct only', 'indirect only', 'both', 'neither']
pc = lambda x, n=1: f'{100 * x:.{n}f}%'
tab = []


def T(title, header, rows):
    tab.append(f'### {title}\n')
    tab.append('| ' + ' | '.join(header) + ' |')
    tab.append('|' + '|'.join(['---'] * len(header)) + '|')
    for r in rows:
        tab.append('| ' + ' | '.join(str(x) for x in r) + ' |')
    tab.append('')


# T1 counts and clusters
rows = []
for c in CASES:
    r = R[c]
    k16, k32 = r['clusters']['16'], r['clusters']['32']
    rows.append([c, f"{r['dots']['16']:,}", f"{r['dots_per_mpx']['16']:,.0f}", f"{r['dots']['32']:,}", f"{r['dots_per_mpx']['32']:,.0f}",
                 f"{k16['n']:,}", pc(k16['share_pixels_in_singletons'], 0), pc(k16['share_pixels_in_clusters_ge5'], 0), k16['max'],
                 pc(k32['share_pixels_in_singletons'], 0), pc(k32['share_pixels_in_clusters_ge5'], 0)])
T('T1. Dot counts and shape', ['case', 'dots >16', 'per Mpx', 'dots >32', 'per Mpx', 'components (>16)', 'dot px that are single (>16)',
                               'dot px in clusters of 5+ (>16)', 'largest cluster px', 'single (>32)', 'in 5+ clusters (>32)'], rows)


# T1b component sizes
rows = []
for c in CASES:
    for t in ('16', '32'):
        k = R[c]['clusters'][t]
        rows.append([c, f'>{t}', f"{k['n']:,}", k['1'], k['2'], k['3-4'], k['5-9'], k['>=10'], k['max'],
                     ' / '.join(f"{R[c]['cluster_by_attr16'][a]['share_singleton'] * 100:.0f}%" if (t == '16' and R[c]['cluster_by_attr16'][a]['share_singleton'] is not None) else '-' for a in CATN)])
T('T1b. Connected components of the dot mask (8-connected): counts by size in pixels, and for >16 the share of dot pixels that are single, by attribution (direct / indirect / both / neither)',
  ['case', 'dots', 'components', '1 px', '2 px', '3-4 px', '5-9 px', '10+ px', 'largest', 'single px share: direct / indirect / both / neither'], rows)

# T2 attribution
rows = []
for c in CASES:
    r = R[c]
    for t in ('16', '32'):
        a = r['attribution'][f'floor0.25_t{t}']
        ct = a['control_shares_nondot_pixels']
        rows.append([c, f'>{t}', f"{a['n']:,}"] + [f"{a['counts'][k]:,} ({pc(a['shares'][k])})" for k in CATN] +
                    [pc(ct[k]) for k in ('direct only', 'indirect only', 'both')])
T('T2. Which raw layer is an outlier at the dot pixel (4x the 5x5 median, above 0.25 x local denoised luminance)',
  ['case', 'dots', 'n', 'direct only', 'indirect only', 'both', 'neither', 'control: non-dot pixels direct only', 'indirect only', 'both'], rows)

# T2b floor sensitivity
rows = []
for c in CASES:
    r = R[c]
    for t in ('16', '32'):
        cells = []
        for fl in ('0.0', '0.05', '0.25', '1.0'):
            s = r['attribution'][f'floor{fl}_t{t}']['shares']
            cells.append(f"{pc(s['direct only'] + s['both'], 0)} / {pc(s['indirect only'] + s['both'], 0)} / {pc(s['neither'], 0)}")
        s3 = r['attribution_3x3'][t]
        cells.append(f"{pc(s3['direct only'] + s3['both'], 0)} / {pc(s3['indirect only'] + s3['both'], 0)} / {pc(s3['neither'], 0)}")
        rows.append([c, f'>{t}'] + cells)
T('T2b. Sensitivity of the attribution (direct any / indirect any / neither) to the floor and to the neighbourhood',
  ['case', 'dots', 'no floor', 'floor 0.05', 'floor 0.25 (primary)', 'floor 1.0', 'floor 0.25, any outlier in 3x3'], rows)

# T3 flat vs structure
rows = []
for c in CASES:
    r = R[c]
    for t in ('16', '32'):
        e = r['attr_by_albedo_structure'][t]
        for key in ('flat albedo', 'albedo structure'):
            v = e[key]; n = sum(v.values())
            rows.append([c, f'>{t}', key, f'{n:,}'] + [pc(v[k] / max(n, 1), 0) for k in CATN])
T('T3. Attribution split by whether the albedo is flat in 5x5 (range < 10 % of the mean or < 0.02) or has structure (texture, edge)',
  ['case', 'dots', 'albedo', 'n', 'direct only', 'indirect only', 'both', 'neither'], rows)

# T4 neither tree
rows = []
for c in CASES:
    r = R[c]
    nt = r['neither_tree16']; n = sum(nt.values())
    d = r['neither_by_diffuse_share']['16']
    rows.append([c, f'{n:,}'] + [pc(v / n, 0) for v in nt.values()] +
                [pc(d['diffuse <10% of final'] / d['n'], 0), pc(d['diffuse 10-50%'] / d['n'], 0), pc(d['diffuse >=50%'] / d['n'], 0),
                 pc(r['nondot_by_diffuse_share']['diffuse <10% of final'], 0)])
T("T4. The 'neither' dots (>16): what else they sit on (exclusive tree, in this order), and how much of the denoised luminance the three raw layers explain (outside the sky picture)",
  ['case', "'neither' dots", 'weak diffuse spike 2-4x', 'emissive pixel within 1 px', 'albedo structure', 'dark flat albedo', 'rest',
   'diffuse <10 % of final', '10-50 %', '>=50 %', 'for reference: all non-dot pixels with diffuse <10 %'], rows)

# T5 albedo band
rows = []
for c in CASES:
    r = R[c]
    for t in ('16', '32'):
        b = r['albedo_band'][t]; n = sum(b.values())
        al = r['albedo_band_allpixels']
        rate = {k: b[k] / (al[k] * 768 * 1024) * 1000 for k in b}
        rows.append([c, f'>{t}'] + [f"{b[k]:,} ({pc(b[k] / n, 0)}; {rate[k]:.1f}/kpx)" for k in b])
T('T5. Albedo luminance band at the dot pixel (share of the dots; dots per 1000 pixels of that band)',
  ['case', 'dots', 'dark < 0.1', 'mid 0.1-0.5', 'light > 0.5'], rows)
rows = [[c] + [pc(R[c]['albedo_band_allpixels'][k], 0) for k in R[c]['albedo_band_allpixels']] for c in CASES]
T('T5b. Share of all pixels in each albedo band (for reference)', ['case', 'dark < 0.1', 'mid 0.1-0.5', 'light > 0.5'], rows)

# T6 regions
for c in CASES:
    r = R[c]
    rows = []
    for name, e in r['regions'].items():
        a = e.get('attr16')
        ab = e.get('albedo16')
        rows.append([name, f"{e['pixels']:,}", f"{e['dots16']:,}", pc(e['share16']), f"{e['per_kpx16']:.1f}", f"{e['dots32']:,}", pc(e['share32']), f"{e['per_kpx32']:.1f}",
                     ' / '.join(str(a[k]) for k in CATN) if a else '-', ' / '.join(str(v) for v in ab.values()) if ab else '-'])
    T(f'T6. Regions: {c}', ['region', 'pixels', 'dots >16', 'share', 'per kpx', 'dots >32', 'share', 'per kpx', 'attribution >16 (direct / indirect / both / neither)',
                           'albedo >16 (dark / mid / light)'], rows)

# T6b light flat surfaces
rows = []
for c in CASES:
    r = R[c]; lf = r['light_flat_surfaces']; nl = r['not_light_flat']
    a = lf['attr16']; n = sum(a.values())
    rows.append([c, f"{lf['pixels']:,}", f"{lf['dots16']:,}", f"{lf['per_kpx16']:.1f}", f"{nl['per_kpx16']:.1f}", f"{lf['dots32']:,}", f"{lf['per_kpx32']:.2f}"] +
                [pc(a[k] / n, 0) for k in CATN] + [pc(lf['singleton_share16'], 0)])
T('T6b. Light, flat-albedo surfaces (albedo > 0.5 and flat 5x5: walls, ceilings, light floors) against the rest',
  ['case', 'pixels', 'dots >16', 'per kpx', 'per kpx on the rest', 'dots >32', 'per kpx', 'direct only', 'indirect only', 'both', 'neither', 'single px'], rows)

# T6c sofa / wall / table split by diffuse presence
rows = []
for c in CASES:
    for name in ('sofa', 'table', 'wall'):
        e = DET[c].get(name)
        if not e:
            continue
        a, b = e['diffuse<10% of final'], e['diffuse>=10% of final']
        ba = b['attr16']
        rows.append([c, name, f"{e['dots16']:,}", f"{a['pixels']:,} px: {a['dots16']:,} dots ({a['per_kpx16']:.1f}/kpx)",
                     f"{b['pixels']:,} px: {b['dots16']:,} dots ({b['per_kpx16']:.1f}/kpx)",
                     ' / '.join(str(ba[k]) for k in CATN), HEAD[c][name]['mean_luma'], pc(HEAD[c][name]['share_ge239'], 0)])
T('T6c. Sofa, table and wall boxes split by whether the diffuse layers carry the pixel (diffuse < 10 % of the denoised luminance = glossy or specular surface)',
  ['case', 'box', 'dots >16', 'diffuse < 10 %', 'diffuse >= 10 %', 'attribution of the diffuse>=10 % dots (direct / indirect / both / neither)',
   'mean luma in box', 'pixels with luma >= 239'], rows)

# T6d window frame
rows = []
for c in ('example7-night', 'example7', 'example7-low-sun'):
    w = DET[c]['window_frame']; ring = w['per_kpx16_by_distance_to_sky_edge']
    rows.append([c, w['source_of_sky_mask'], f"{w['dots16']:,}", f"{w['dots32']:,}", w['dots16_in_partial_mask_pixels'], w['dots16_albedo_structure'],
                 w['dots16_diffuse_blind(<10%)'], ' / '.join(str(w['attr16'][k]) for k in CATN),
                 ' / '.join(f"{ring[str(i)]['per_kpx16']:.0f}" for i in range(1, 7)), f"{w['neighbour_rate_per_kpx16_elsewhere_outside_sky']:.1f}"])
T('T6d. Near the window frame (within 6 px of the sky_mask >= 0.5 edge, not in the sky)',
  ['case', 'sky_mask', 'dots >16', 'dots >32', 'in partially covered mask pixels', 'on albedo structure', 'diffuse < 10 %', 'attribution (direct / indirect / both / neither)',
   'dots per kpx by distance 1..6 px', 'per kpx elsewhere outside the sky'], rows)

# T6e sky picture
rows = []
for c in ('example7-night', 'example7', 'example7-low-sun'):
    r = R[c]
    rows.append([c, f"{r['regions']['sky']['dots16']:,}", f"{r['regions']['sky']['dots32']:,}", r['attr16_outside_sky_picture'] and
                 ' / '.join(f"{v:,}" for v in r['attr16_outside_sky_picture'].values())])
T('T6e. Dots inside the sky picture (sky_mask >= 0.5; example7-night uses example7 mask) and the attribution of the dots outside it',
  ['case', 'dots >16 in sky', 'dots >32 in sky', 'attribution >16 outside the sky picture (direct / indirect / both / neither)'], rows)

# T7 fireflies
rows = []
for c in CASES:
    r = R[c]; f = r['fireflies']; s = r['fireflies_survival']; fo = r['final_linear_outliers']; rs = r['raw_sum_outliers']
    rows.append([c, f"{f['indirect_floor0.0']['per_mpx']:,.0f}", f"{f['indirect_floor0.25']['per_mpx']:,.0f}", f"{f['direct_floor0.0']['per_mpx']:,.0f}",
                 f"{f['direct_floor0.25']['per_mpx']:,.0f}", f"{f['either_floor0.25']['per_mpx']:,.0f}", f"{r['dots_per_mpx']['16']:,.0f}", f"{r['dots_per_mpx']['32']:,.0f}"])
T('T7a. Raw fireflies (> 8x the 5x5 median) per megapixel, against the dots in final.png',
  ['case', 'indirect, no floor', 'indirect, floor 0.25', 'direct, no floor', 'direct, floor 0.25', 'either, floor 0.25', 'dots >16 in final.png per Mpx', 'dots >32 per Mpx'], rows)
rows = []
for c in CASES:
    r = R[c]; s = r['fireflies_survival']
    e = s['either']; i = s['indirect']; dd = s['direct']
    rows.append([c, f"{e['n']:,}", pc(e['dot16_within0'], 0), pc(e['base16_within0'], 1), pc(1 - e['dot16_within0'], 0), pc(e['dot32_within0'], 0), pc(1 - e['dot32_within0'], 0),
                 pc(i['dot16_within0'], 0), pc(dd['dot16_within0'], 0), f"{e['median_final_linear_ratio']:.2f}", f"{e['median_final_code_excess']:.0f}"])
T('T7b. What happens to the raw fireflies (> 8x median, floor 0.25, direct or indirect) in the denoised image (same pixel)',
  ['case', 'fireflies', 'still a dot >16 at the same pixel', 'chance rate (all pixels)', 'denoiser removed (no dot >16)', 'still a dot >32', 'removed (no dot >32)',
   'indirect fireflies: still a dot >16', 'direct fireflies: still a dot >16', 'median denoised luminance / its 5x5 median at those pixels', 'median code excess there'], rows)
rows = []
for c in CASES:
    r = R[c]; fo = r['final_linear_outliers']; rs = r['raw_sum_outliers']; dn = r['dots_with_firefly_nearby']
    rows.append([c, f"{rs['gt8x_per_mpx']:,.0f}", f"{fo['gt8x_per_mpx']:,.0f}", pc(1 - fo['gt8x_per_mpx'] / rs['gt8x_per_mpx'], 1), f"{rs['gt4x_per_mpx']:,.0f}", f"{fo['gt4x_per_mpx']:,.0f}",
                 pc(1 - fo['gt4x_per_mpx'] / rs['gt4x_per_mpx'], 1), pc(dn['16']['within0'], 0), pc(dn['32']['within0'], 0)])
T('T7c. The same ratio test on the raw direct+indirect+emission sum and on the denoised linear luminance (per Mpx), and the share of dots that sit on a raw firefly',
  ['case', 'raw sum > 8x', 'denoised > 8x', 'removed', 'raw sum > 4x', 'denoised > 4x', 'removed', 'dots >16 with a raw 8x firefly at the pixel', 'dots >32 with one'], rows)


rows = []
for c in CASES:
    r = R[c]; iso = r['fireflies_isolated']
    rows.append([c, f"{iso['indirect']['per_mpx']:,.0f}", f"{iso['direct']['per_mpx']:,.0f}", pc(iso['either']['dot16_same_pixel'], 0), pc(iso['either']['dot32_same_pixel'], 0),
                 pc(iso['either']['share_of_dots16_on_isolated_firefly'], 1), pc(iso['either']['share_of_dots32_on_isolated_firefly'], 1)])
T('T7d. Isolated fireflies only (layer > 8x the maximum of its 8 neighbours, floor 0.25 x local denoised luminance): per Mpx, how many are still a dot in final.png, and how much of the dots they explain',
  ['case', 'indirect per Mpx', 'direct per Mpx', 'still a dot >16 (same pixel)', 'still a dot >32', 'share of all dots >16 on one', 'share of dots >32 on one'], rows)

# T8 wall box headroom
rows = []
for c in CASES:
    w = WB[c]
    rows.append([c, HEAD[c]['wall']['mean_luma'], pc(HEAD[c]['wall']['share_ge239'], 0), w['dots16'], w['indirect_4x_per_kpx'], w['indirect_8x_per_kpx'], w['direct_4x_per_kpx'],
                 w['whole_frame_indirect_4x_per_kpx'], w['whole_frame_dots16_per_kpx']])
T('T8. Wall box: headroom and raw outliers (per 1000 px)', ['case', 'mean luma', 'luma >= 239', 'dots >16', 'indirect >4x per kpx', 'indirect >8x', 'direct >4x per kpx',
                                                        'whole frame: indirect >4x per kpx', 'whole frame: dots per kpx'], rows)

(OUT / 'tables.md').write_text('\n'.join(tab))
print('\n'.join(tab))
