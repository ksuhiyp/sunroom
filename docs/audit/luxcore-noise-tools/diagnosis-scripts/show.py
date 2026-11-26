import json,sys
from pathlib import Path
O=Path(__file__).resolve().parent.parent/'out'
for c in ['example7-night','modern-flat-night','example7','modern-flat','example7-low-sun']:
    r=json.load(open(O/f'{c}.json'))
    print('=====',c)
    for fl in ['0.0','0.05','0.25','1.0']:
        for t in ('16','32'):
            a=r['attribution'][f'floor{fl}_t{t}']
            print(f'floor {fl} t{t} n={a["n"]}', {k:f'{v:.3f}' for k,v in a['shares'].items()}, 'ctrl',{k:f'{v:.3f}' for k,v in a['control_shares_nondot_pixels'].items()})
    print('3x3',{t:{k:round(v,3) for k,v in x.items()} for t,x in r['attribution_3x3'].items()})
    print('ratio',json.dumps(r['raw_ratio_at_pixel']))
    print('diffuse/final dot %.3f nondot %.3f; final lin excess at dot median %.3f'%(r['diffuse_over_final_at_dot_median'],r['diffuse_over_final_nondot_median'],r['final_linear_excess_at_dot_median']))
    print('emis near dot',r['emission_near_dot_3x3_share'],'nondot',r['emission_near_nondot_3x3_share'])
    print('albedo band',r['albedo_band'],'all',r['albedo_band_allpixels'])
    print('alb flat',r['albedo_flat_5x5'])
    print('sky src',r['sky_mask_source'], r.get('sky_partial_edge'), r.get('window_crop_box'))
    for n,e in r['regions'].items():
        print(f'  region {n:13s} px {e["pixels"]:7d} dots16 {e["dots16"]:6d} ({e["share16"]*100:5.1f}%, {e["per_kpx16"]:.1f}/kpx) dots32 {e["dots32"]:5d} ({e["share32"]*100:5.1f}%, {e["per_kpx32"]:.1f}/kpx)', e.get('attr16'), e.get('albedo16'))
    print('fireflies',json.dumps(r['fireflies']))
    print('survival',json.dumps(r['fireflies_survival']))
    print('dots w/ firefly',json.dumps(r['dots_with_firefly_nearby']))
