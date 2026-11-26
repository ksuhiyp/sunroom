import json
from pathlib import Path
O=Path(__file__).resolve().parent.parent/'out'
for c in ['example7-night','modern-flat-night','example7','modern-flat','example7-low-sun']:
    r=json.load(open(O/f'{c}.json'))
    print('=====',c, 'dots',r['dots'])
    a=r['attribution']['floor0.25_t16']; print('attr16',a['counts'],{k:round(v,3) for k,v in a['shares'].items()},'ctrl',{k:round(v,3) for k,v in a['control_shares_nondot_pixels'].items()})
    a=r['attribution']['floor0.25_t32']; print('attr32',a['counts'],{k:round(v,3) for k,v in a['shares'].items()})
    print('by flat',json.dumps(r['attr_by_albedo_structure']['16']))
    print('neither16',json.dumps(r['neither_tree16']))
    print('neither32',json.dumps(r['neither_tree32']))
    print('cluster by attr',json.dumps(r['cluster_by_attr16']))
    print('cluster flat',r['cluster_flat_albedo16'])
    print('final lin outliers',r['final_linear_outliers'],'raw sum',r['raw_sum_outliers'])
    for k,e in r['fireflies_survival'].items():
        print(' surv',k,{kk:(round(v,3) if isinstance(v,float) else v) for kk,v in e.items() if kk in('n','dot16_within0','base16_within0','dot16_within1','dot32_within0','median_final_linear_ratio','median_final_code_excess','share_zero_median_background','median_raw_ratio_pos_background')})
    print('fireflies',{k:(v['count'],round(v['per_mpx']),round(v.get('per_mpx_nonsky',0))) for k,v in r['fireflies'].items()})
    print('dots w/ firefly',{t:{k:round(v,3) for k,v in x.items()} for t,x in r['dots_with_firefly_nearby'].items()})
