import csv, collections, statistics, sys
cases=["example7","modern-flat","tiny-flat-35m2","alps-hotel","rent-A9"]
rows=[];mrows=[]
for c in cases:
    rows+=list(csv.DictReader(open(f"out/lamps-{c}.csv")))
    mrows+=list(csv.DictReader(open(f"out/lamp-materials-{c}.csv")))
f=lambda x: float(x) if x not in ("",None) else None
b=lambda x: x=="True"
# dominant first-hit material per source
dom={}
for m in mrows:
    k=(m["case"],m["object_id"],m["source_index"])
    if k not in dom or float(m["ray_first_hit_frac"])>float(dom[k]["ray_first_hit_frac"]): dom[k]=m
def lum(rgb):
    r,g,bb=[float(x) for x in rgb.split()]; return 0.2126*r+0.7152*g+0.0722*bb
def classify(r):
    if r["n_triangles"]=="0": return "no_geometry"
    miss,tr,op=f(r["miss_frac"]),f(r["transparent_frac"]),f(r["opaque_frac"])
    if r.get("n_prims_within_5mm") not in ("","0",None) and r.get("excl_miss_frac") not in ("",None):
        miss,tr,op=f(r["excl_miss_frac"]),f(r["excl_transparent_frac"]),f(r["excl_opaque_frac"])  # skip the bulb/socket the source sits on
    if miss>=0.80: return "bare_open"
    if tr>=0.50: return "glass"
    if tr>=0.20: return "glass+opaque"
    if miss>=0.10:
        return "open_shade_40-80" if 0.40<=op<=0.80 else ("open_hood_<40" if op<0.40 else "open_shade_>80")
    return "enclosed_opaque"
for r in rows:
    r["enclosure_class"]=classify(r)
    d=r.get("dominant_excl") or r.get("dominant_raw") or ""
    r["dominant_first_hit_material"]=d
    if d:
        kind,rgb,al,nm,fr=d.split("|"); rgb=rgb.replace("rgb ","")
        r["dominant_first_hit_kind"]=kind; r["dominant_first_hit_lum"]=round(lum(rgb),4)
    else:
        r["dominant_first_hit_kind"]=""; r["dominant_first_hit_lum"]=""
keys=[]
for r in rows:
    for k in r:
        if k not in keys: keys.append(k)
with open("lamps.csv","w",newline="") as fh:
    w=csv.DictWriter(fh,keys); w.writeheader(); w.writerows(rows)
mk=[]
for r in mrows:
    for k in r:
        if k not in mk: mk.append(k)
with open("lamp-materials.csv","w",newline="") as fh:
    w=csv.DictWriter(fh,mk); w.writeheader(); w.writerows(mrows)
print("rows",len(rows),"material rows",len(mrows))
tot=collections.Counter(r["enclosure_class"] for r in rows)
print("ALL",dict(tot))
for c in cases:
    R=[r for r in rows if r["case"]==c]
    print(c,len(R),dict(collections.Counter(r["enclosure_class"] for r in R)))
print()
# per distinct (case,lamp_name) summary
for c in cases:
    g=collections.defaultdict(list)
    for r in rows:
        if r["case"]==c: g[r["lamp_name"]].append(r)
    print("==",c)
    for n,R in g.items():
        r=R[0]
        print(f"  {n[:24]:24} n{len(R):>2} class {collections.Counter(x['enclosure_class'] for x in R).most_common(1)[0][0]:17} rad {r['radius_m']} mind {r['min_tri_dist_m']} poke {sum(b(x['sphere_pokes_through']) for x in R)}/{len(R)} emb5mm {r.get('n_prims_within_5mm')} miss/tr/op {r['miss_frac']}/{r['transparent_frac']}/{r['opaque_frac']} xcl {r.get('excl_miss_frac')}/{r.get('excl_transparent_frac')}/{r.get('excl_opaque_frac')} dom {r['dominant_first_hit_material']} med {r['median_hit_dist_m']}")

print()
print("=== AGGREGATES ===")
N=len(rows)
mesh=[r for r in rows if r["n_triangles"]!="0"]
print("sources",N,"with own mesh",len(mesh),"no mesh",N-len(mesh))
print("src in lamp bbox (mesh lamps)",sum(b(r["src_in_bbox"]) for r in mesh),"/",len(mesh),"; outside:",[(r['case'],r['lamp_name'],r['src_bbox_gap_m']) for r in mesh if not b(r["src_in_bbox"])])
print("poke own geometry",sum(b(r["sphere_pokes_through"]) for r in mesh),"/",len(mesh))
poke_by=collections.Counter((r["case"],r["lamp_name"]) for r in mesh if b(r["sphere_pokes_through"]))
print("  by lamp",dict(poke_by))
print("radius range",min(f(r["radius_m"]) for r in rows),max(f(r["radius_m"]) for r in rows))
print("min tri dist stats (mesh)",statistics.median(f(r["min_tri_dist_m"]) for r in mesh),min(f(r["min_tri_dist_m"]) for r in mesh))
ow=[r for r in rows if b(r["other_within_radius"])]
print("radius would poke into OTHER objects",len(ow),[(r["case"],r["lamp_name"],r["radius_m"],r["nearest_other_dist_m"],r["nearest_other_obj"]) for r in ow])
print("nearest_other < 5 cm:",sum(f(r["nearest_other_dist_m"])<0.05 for r in rows))
print("blendtex>0 sources",sum(f(r["blendtex_frac"] or 0)>0 for r in mesh))
# camera
print("in_view",sum(b(r["in_view"]) for r in rows),"visible_direct",sum(b(r["visible_direct"]) for r in rows),"visible_if_own_ignored",sum(b(r["visible_if_own_geometry_ignored"]) for r in rows))
print("blocked_by_other_opaque",sum(b(r["blocked_by_other_opaque"]) for r in rows),"other transparent-only blockers",sum(b(r["blocked_other_transparent_only"]) for r in rows),"own opaque",sum(b(r["blocked_by_own_opaque"]) for r in rows))
for c in cases:
    R=[r for r in rows if r["case"]==c]
    print(" ",c,"n",len(R),"in_view",sum(b(r["in_view"]) for r in R),"vis_direct",sum(b(r["visible_direct"]) for r in R),"vis_if_own_ignored",sum(b(r["visible_if_own_geometry_ignored"]) for r in R),
          "blk_other_opq",sum(b(r["blocked_by_other_opaque"]) for r in R),"in_view&blk_other",sum(b(r["in_view"]) and b(r["blocked_by_other_opaque"]) for r in R),"in_view&own_opq",sum(b(r["in_view"]) and b(r["blocked_by_own_opaque"]) for r in R))
bl=collections.Counter()
for r in rows:
    if b(r["in_view"]) and r["first_opaque_blocker"]:
        oid,nm,ty,kd,_=r["first_opaque_blocker"].split("|")
        bl[(ty,nm or "-")]+=1
print("first opaque blocker (in-view only), by type/name",bl.most_common())
# visible_direct by class
for cl in sorted(set(r["enclosure_class"] for r in rows)):
    R=[r for r in rows if r["enclosure_class"]==cl]
    print(" class",cl,len(R),"in_view",sum(b(r["in_view"]) for r in R),"vis_direct",sum(b(r["visible_direct"]) for r in R),"vis_if_own_ignored",sum(b(r["visible_if_own_geometry_ignored"]) for r in R),"poke",sum(b(r["sphere_pokes_through"]) for r in R))
# materials across lamp pieces
um={}
for m in mrows:
    um[(m["case"],m["material_index"])]=m
print("distinct materials in lamp pieces",len(um),dict(collections.Counter(m["kind"] for m in um.values())), "named",sum(1 for m in um.values() if m["material_name"]), "alpha<1",sum(1 for m in um.values() if float(m["alpha"])<1), "BLEND",sum(1 for m in um.values() if m["alphamode"]!="OPAQUE"))
print("glass base colours",sorted(set(m["base_color"] for m in um.values() if m["kind"]=="glass")))
# shade materials: dominant first-hit material for non-glass classes
print("dominant first-hit kind by class:")
for cl in sorted(set(r["enclosure_class"] for r in rows)):
    R=[r for r in rows if r["enclosure_class"]==cl and r["dominant_first_hit_kind"]]
    print("  ",cl,dict(collections.Counter(r["dominant_first_hit_kind"] for r in R)))
sh=[r for r in rows if r["enclosure_class"].startswith(("open_","enclosed")) ]
lums=[f(r["dominant_first_hit_lum"]) for r in sh]
print("shade/hood dominant material linear luminance: n",len(sh),"dark<0.05:",sum(l<0.05 for l in lums),"mid 0.05-0.5:",sum(0.05<=l<0.5 for l in lums),"light>=0.5:",sum(l>=0.5 for l in lums))
print("  distinct (case,rgb):",sorted(set((r["case"],r["dominant_first_hit_material"].split("|")[1]) for r in sh)))
for cl in ["open_shade_40-80","open_hood_<40","enclosed_opaque","bare_open","glass+opaque"]:
    R=[r for r in rows if r["enclosure_class"]==cl]
    print("  openness",cl,len(R),"miss up/side/down mean",[round(statistics.mean(f(r[k]) for r in R),2) for k in ("miss_up_frac","miss_side_frac","miss_down_frac")],"opaque range",min(f(r["opaque_frac"]) for r in R),max(f(r["opaque_frac"]) for r in R),"miss range",min(f(r["miss_frac"]) for r in R),max(f(r["miss_frac"]) for r in R))
print("miss<=0.10 among mesh sources:",sum(f(r["miss_frac"])<=0.10 for r in mesh),"miss<=0.05:",sum(f(r["miss_frac"])<=0.05 for r in mesh),"miss>=0.5:",sum(f(r["miss_frac"])>=0.5 for r in mesh),"miss>=0.8:",sum(f(r["miss_frac"])>=0.8 for r in mesh))
print("dominant (shade) materials by class/rgb:")
for cl in ["open_shade_40-80","open_hood_<40","enclosed_opaque","bare_open","glass+opaque"]:
    print("  ",cl,collections.Counter((r["case"],r["lamp_name"],r["dominant_first_hit_material"]) for r in rows if r["enclosure_class"]==cl).most_common())
print("shade textured?",sum("textured" in r["dominant_first_hit_kind"] for r in rows))
# double sided
print("double-sided lamp mats",sum(m["double_sided"]=="True" for m in um.values()),"/",len(um))
# median hit distances
mh=[f(r["median_hit_dist_m"]) for r in mesh if r["median_hit_dist_m"]!=""]
print("median hit dist overall median",statistics.median(mh),"min",min(mh),"max",max(mh))
for cl in sorted(set(r["enclosure_class"] for r in rows)):
    R=[f(r["median_hit_dist_m"]) for r in rows if r["enclosure_class"]==cl and r["median_hit_dist_m"]!=""]
    if R: print("  ",cl,"median hit dist range",min(R),max(R))
print()
print("=== LAMP BODY VISIBILITY ===")
for c in cases:
    R=[r for r in mesh if r["case"]==c]
    vis=[f(r["lamp_body_points_visible_frac"]) for r in R]
    print(c,"mesh sources",len(R),"any body point visible",sum(v>0 for v in vis),"mean frac",round(statistics.mean(vis),3) if vis else None,">=0.5:",sum(v>=0.5 for v in vis))
vis=[f(r["lamp_body_points_visible_frac"]) for r in mesh]
print("ALL mesh sources",len(mesh),"any body point visible",sum(v>0 for v in vis),">=0.5",sum(v>=0.5 for v in vis))
for cl in sorted(set(r["enclosure_class"] for r in mesh)):
    R=[f(r["lamp_body_points_visible_frac"]) for r in mesh if r["enclosure_class"]==cl]
    print("  ",cl,len(R),"any visible",sum(v>0 for v in R),">=0.5",sum(v>=0.5 for v in R))
# distinct lamp objects
objs=set((r["case"],r["object_id"]) for r in mesh)
print("distinct lamp objects with mesh",len(objs))
