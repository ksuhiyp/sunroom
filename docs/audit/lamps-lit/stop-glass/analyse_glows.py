# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Per glow primitive: material, kt, IOR, area, orientation of normals relative to the light, and the archglass
shadow transmission factor (light-weighted from the source centre), plus the planned radiance."""
import json, math, sys
from pathlib import Path
import numpy as np
from sunroom_render import lamps
from sunroom_render.config import load_config
from sunroom_render.contract import load_package
from sunroom_render.materials import material_props, drawn_as_glass

def fresnel(eta, cosi):
    entering = cosi > 0
    sint2 = (1/eta**2 if entering else eta**2) * max(0.0, 1 - cosi*cosi)
    if sint2 >= 1: return 1.0
    cost = math.sqrt(max(0.0, 1 - sint2)); e = eta if entering else 1/eta; c = abs(cosi)
    rpar = (cost - e*c)/(cost + e*c); rperp = (c - e*cost)/(c + e*cost)
    return (rpar*rpar + rperp*rperp)/2

def arch_trans_factor(ntc, costheta):  # costheta of fixedDir (towards the ray origin) with the shading normal
    if costheta > 0: return 1.0
    ce = fresnel(ntc, -costheta)
    f = 1 - ce
    return 1 - (1 + f*f)*ce

cfg = load_config(); tun = cfg.tunables
out = {}
for path in sys.argv[1:]:
    pkg = load_package(Path(path))
    plans, covers = lamps.plan_lamps(pkg, tun)
    glows = lamps.plan_glows(pkg, plans, covers, tun)
    lights = pkg.render["lights"].get("point", [])
    eff = float(tun["lightUnits"]["luminousEfficacy_lm_per_W"])
    mats = pkg.gltf.json.get("materials", [])
    res = []
    for g in glows:
        prim = pkg.gltf.primitives[g.primitive]
        mat = {} if prim.material is None else mats[prim.material]
        props = material_props(f"g{g.primitive}", mat, {}, tun)
        typ = props.get(f"scene.materials.g{g.primitive}.type")
        kt = props.get(f"scene.materials.g{g.primitive}.kt")
        ior = props.get(f"scene.materials.g{g.primitive}.interiorior")
        tris = prim.positions[prim.indices[g.triangles]].astype(np.float64)
        cross = np.cross(tris[:,1]-tris[:,0], tris[:,2]-tris[:,0])
        area = 0.5*np.linalg.norm(cross, axis=1)
        if prim.normals is not None:
            n = prim.normals[prim.indices[g.triangles]].astype(np.float64).sum(axis=1)
        else:
            n = cross
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
        centroid = tris.mean(axis=1)
        src = np.mean([lights[i]["position"] for i in g.sources], axis=0)
        d = centroid - src; dist = np.linalg.norm(d, axis=1); dh = d/dist[:,None]
        # shadow ray from outside towards the source: fixedDir points away from source = +dh. cos = dot(n, dh)
        cos = (n*dh).sum(axis=1)
        geo_cos = np.abs((cross/np.maximum(np.linalg.norm(cross,axis=1,keepdims=True),1e-12)*dh).sum(axis=1))
        solid = area*geo_cos/np.maximum(dist**2,1e-12)
        fac = np.array([arch_trans_factor(ior or 1.5, c) for c in cos]) if typ == "archglass" else np.ones(len(cos))
        mean_fac = float((fac*solid).sum()/solid.sum())
        A = float(area.sum())
        planned = [c*g.power_W*eff/(math.pi*A) for c in g.colour]
        res.append({"glow": f"g{g.primitive}", "material": prim.material, "type": typ, "kt": kt, "ior": ior,
                    "triangles": int(len(g.triangles)), "area_m2": A, "power_W": g.power_W, "colour": list(g.colour),
                    "sources": list(g.sources), "bulb": g.bulb,
                    "share_normal_away_from_light(solid)": float(solid[cos>0].sum()/solid.sum()),
                    "arch_shadow_factor_lightweighted": mean_fac,
                    "plannedRadiance_formula": planned})
    spheres = [ {"bulb": f"b{p.index}", "radius_m": p.bulb_radius_m, "power_W": lights[p.index]["power_W"],
                 "colour": lights[p.index]["color"],
                 "plannedRadiance_formula": [c*lights[p.index]["power_W"]*eff/(math.pi*4*math.pi*p.bulb_radius_m**2) for c in lights[p.index]["color"]]}
               for p in plans if p.kind == lamps.BULB and not p.off and p.bulb_radius_m is not None]
    kinds = [(p.index, p.kind, p.off, p.bulb_mesh, p.bulb_radius_m, p.cover) for p in plans]
    out[path] = {"glows": res, "spheres": spheres, "plans": [list(map(str, k)) for k in kinds]}
print(json.dumps(out, indent=1))
