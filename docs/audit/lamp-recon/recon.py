"""Lamp reconnaissance: geometry around each LuxCore point light source. Read-only on the repo.

usage: python -I recon.py <case> <out_dir>
"""
import csv
import json
import sys
from pathlib import Path

import numpy as np

REPO = Path("/home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu")
sys.path.insert(0, str(REPO / "render-core"))
from sunroom_render.glb import read_glb  # noqa: E402

CASE = sys.argv[1]
OUT = Path(sys.argv[2])
BASE = REPO / "plugin/build/windows-out/compare" / CASE
N_RAYS = 200
EMB = 0.005  # a primitive whose nearest triangle is closer than this (m) is treated as the surface the source sits on


def fib_sphere(n):
    i = np.arange(n) + 0.5
    z = 1 - 2 * i / n
    phi = np.pi * (1 + 5 ** 0.5) * i
    r = np.sqrt(1 - z * z)
    return np.stack([r * np.cos(phi), r * np.sin(phi), z], 1)


def material_info(m):
    """kind flags and colour for one glTF material dict (None = default material)."""
    m = m or {}
    ext = m.get("extensions", {})
    pbr = m.get("pbrMetallicRoughness", {})
    bc = pbr.get("baseColorFactor", [1, 1, 1, 1])
    alpha = bc[3]
    shkind = m.get("extras", {}).get("sh3d", {}).get("kind")
    flags = []
    mirror = shkind == "mirror"
    glass = "KHR_materials_transmission" in ext and ext["KHR_materials_transmission"].get("transmissionFactor", 1) > 0
    unlit = "KHR_materials_unlit" in ext or shkind == "unlit"
    tex = "baseColorTexture" in pbr
    blend = m.get("alphaMode", "OPAQUE") in ("BLEND", "MASK")
    emis = bool(m.get("emissiveFactor")) and any(m["emissiveFactor"])
    if mirror:
        flags.append("mirror")
    if glass:
        flags.append("glass")
    if unlit:
        flags.append("unlit")
    if tex:
        flags.append("textured")
    if blend or alpha < 1:
        flags.append("alpha-blended")
    if emis:
        flags.append("emissive")
    if not (mirror or glass or unlit or tex or blend or alpha < 1):
        flags.append("lit-opaque")
    return dict(kind="+".join(flags), color=[round(float(x), 4) for x in bc[:3]], alpha=round(float(alpha), 4),
                name=m.get("name", ""), glass=glass, mirror=mirror, unlit=unlit, tex=tex,
                blend=bool(blend), alpha_lt1=alpha < 1, emis=emis,
                alphamode=m.get("alphaMode", "OPAQUE"), transparent=bool(glass or alpha < 1),
                double=bool(m.get("doubleSided")))


def dominant(mat_idx_list, mats, default_mat, n_rays):
    """most common first-hit material among rays: 'kind|rgb r,g,b|a alpha|name|fraction of all rays'"""
    if not mat_idx_list:
        return ""
    cnt = {}
    for mi in mat_idx_list:
        cnt[mi] = cnt.get(mi, 0) + 1
    mi, n = max(cnt.items(), key=lambda kv: kv[1])
    info = mats[mi] if mi is not None else default_mat
    return (f"{info['kind']}|rgb {' '.join(f'{x:.3f}' for x in info['color'])}|a {info['alpha']:g}|"
            f"{info['name'] or 'unnamed'}|{n / n_rays:.2f}")


def tri_hits(origin, dirs, tris, tmin=1e-6, chunk=4000):
    """Nearest hit along each ray from one origin against tris (T,3,3), two-sided.

    Returns (t (R,), tri index (R,)); t = inf for a miss."""
    R = len(dirs)
    best_t = np.full(R, np.inf)
    best_i = np.full(R, -1, dtype=np.int64)
    for s in range(0, len(tris), chunk):
        tr = tris[s:s + chunk].astype(np.float64)
        v0 = tr[:, 0]
        e1 = tr[:, 1] - v0
        e2 = tr[:, 2] - v0
        p = np.cross(dirs[:, None, :], e2[None, :, :])  # (R,T,3)
        det = np.einsum("tk,rtk->rt", e1, p)
        ok = np.abs(det) > 1e-14
        inv = np.where(ok, 1.0 / np.where(ok, det, 1.0), 0.0)
        tv = origin[None, :] - v0  # (T,3)
        u = np.einsum("tk,rtk->rt", tv, p) * inv
        q = np.cross(tv, e1)  # (T,3)
        v = np.einsum("rk,tk->rt", dirs, q) * inv
        t = np.einsum("tk,tk->t", e2, q)[None, :] * inv
        good = ok & (u >= -1e-7) & (v >= -1e-7) & (u + v <= 1 + 1e-7) & (t > tmin)
        t = np.where(good, t, np.inf)
        ci = t.argmin(1)
        ct = t[np.arange(R), ci]
        upd = ct < best_t
        best_t[upd] = ct[upd]
        best_i[upd] = ci[upd] + s
    return best_t, best_i


def point_tri_dist(p, tris):
    """Distance from point p to each triangle (T,3,3) (Ericson, closest point on triangle)."""
    tr = tris.astype(np.float64)
    a, b, c = tr[:, 0], tr[:, 1], tr[:, 2]
    ab, ac, ap = b - a, c - a, p - a
    d1 = (ab * ap).sum(1)
    d2 = (ac * ap).sum(1)
    bp = p - b
    d3 = (ab * bp).sum(1)
    d4 = (ac * bp).sum(1)
    cp = p - c
    d5 = (ab * cp).sum(1)
    d6 = (ac * cp).sum(1)
    vc = d1 * d4 - d3 * d2
    vb = d5 * d2 - d1 * d6
    va = d3 * d6 - d5 * d4
    T = len(tr)
    out = np.zeros((T, 3))
    done = np.zeros(T, bool)

    def setv(mask, val):
        m = mask & ~done
        out[m] = val[m]
        done[m] = True

    setv((d1 <= 0) & (d2 <= 0), a)
    setv((d3 >= 0) & (d4 <= d3), b)
    setv((d6 >= 0) & (d5 <= d6), c)
    with np.errstate(divide="ignore", invalid="ignore"):
        v = d1 / (d1 - d3)
        setv((vc <= 0) & (d1 >= 0) & (d3 <= 0), a + v[:, None] * ab)
        w = d2 / (d2 - d6)
        setv((vb <= 0) & (d2 >= 0) & (d6 <= 0), a + w[:, None] * ac)
        w2 = (d4 - d3) / ((d4 - d3) + (d5 - d6))
        setv((va <= 0) & ((d4 - d3) >= 0) & ((d5 - d6) >= 0), b + w2[:, None] * (c - b))
        denom = 1.0 / (va + vb + vc)
        vv = vb * denom
        ww = vc * denom
        setv(np.ones(T, bool), a + ab * vv[:, None] + ac * ww[:, None])
    d = np.linalg.norm(out - p, axis=1)
    return np.where(np.isnan(d), np.inf, d)  # degenerate (zero-area) triangles give NaN: ignore them


def seg_hits(o, e, tris, eps_abs):
    """Hits of segment o->e against tris: list of t (metres from o) for t in (eps, L-eps); two-sided."""
    d = e - o
    L = np.linalg.norm(d)
    dirn = d / L
    tr = tris.astype(np.float64)
    v0 = tr[:, 0]
    e1 = tr[:, 1] - v0
    e2 = tr[:, 2] - v0
    p = np.cross(dirn, e2)
    det = np.einsum("tk,tk->t", e1, p)
    ok = np.abs(det) > 1e-14
    inv = np.where(ok, 1.0 / np.where(ok, det, 1.0), 0.0)
    tv = o - v0
    u = np.einsum("tk,tk->t", tv, p) * inv
    q = np.cross(tv, e1)
    v = (q @ dirn) * inv
    t = np.einsum("tk,tk->t", e2, q) * inv
    good = ok & (u >= -1e-7) & (v >= -1e-7) & (u + v <= 1 + 1e-7) & (t > eps_abs) & (t < L - eps_abs)
    return good, t


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    j = json.load(open(BASE / "scene.sh3d_render.json"))
    g = read_glb(BASE / "scene.glb", j["gltf"]["rootNode"])
    doc = g.json
    mats = [material_info(m) for m in doc["materials"]]
    default_mat = material_info(None)
    objs = {o["id"]: o for o in j["objects"]}
    node_obj = {}
    for o in j["objects"]:
        for n in o["nodes"]:
            node_obj[n] = o["id"]
    # primitives
    prims = []
    for p in g.primitives:
        tri = p.positions[p.indices]  # (M,3,3)
        prims.append(dict(node=p.node, mat=p.material, tri=tri,
                          lo=tri.reshape(-1, 3).min(0).astype(np.float64), hi=tri.reshape(-1, 3).max(0).astype(np.float64)))
    by_node = {}
    for i, p in enumerate(prims):
        by_node.setdefault(p["node"], []).append(i)

    # camera
    cam = j["camera"]
    cpos = np.array(cam["position"], float)
    fwd = np.array(cam["forward"], float)
    fwd /= np.linalg.norm(fwd)
    up = np.array(cam["up"], float)
    right = np.cross(fwd, up)
    right /= np.linalg.norm(right)
    up2 = np.cross(right, fwd)
    tan_h = np.tan(np.radians(cam["horizontalFov_deg"]) / 2)
    tan_v = tan_h * j["image"]["height"] / j["image"]["width"]

    PLO = np.array([p["lo"] for p in prims])
    PHI = np.array([p["hi"] for p in prims])

    def seg_blockers(o, e, eps, exclude_obj=None):
        """[(t, node, material info)] nearest hit per primitive of segment o->e, in primitives whose bbox the segment crosses."""
        d = e - o
        Lseg = float(np.linalg.norm(d))
        dn = d / Lseg
        par = np.abs(dn) <= 1e-12
        inv = np.where(par, np.inf, 1.0 / np.where(par, 1.0, dn))
        t1 = (PLO - o) * inv
        t2 = (PHI - o) * inv
        inside = (o >= PLO) & (o <= PHI)
        tlo = np.where(par, np.where(inside, -np.inf, np.inf), np.minimum(t1, t2))
        thi = np.where(par, np.where(inside, np.inf, -np.inf), np.maximum(t1, t2))
        cand = np.where(np.maximum(tlo.max(1), 0) <= np.minimum(thi.min(1), Lseg))[0]
        out = []
        for i in cand:
            p = prims[i]
            if exclude_obj is not None and node_obj.get(p["node"]) == exclude_obj:
                continue
            good, tt = seg_hits(o, e, p["tri"], eps)
            if good.any():
                info = mats[p["mat"]] if p["mat"] is not None else default_mat
                out.append((float(tt[good].min()), p["node"], info))
        return out

    rng = np.random.default_rng(1)
    lamp_vis_cache = {}

    def lamp_body_visibility(oid, pidx, n_samples=24):
        """fraction of random points on the lamp's own triangles that are in the camera frustum with no OTHER object's opaque triangle between."""
        if oid in lamp_vis_cache:
            return lamp_vis_cache[oid]
        tris = np.concatenate([prims[i]["tri"] for i in pidx])
        area = np.linalg.norm(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]), axis=1)
        if area.sum() <= 0:
            lamp_vis_cache[oid] = (float("nan"), 0)
            return lamp_vis_cache[oid]
        sel = rng.choice(len(tris), size=n_samples, p=area / area.sum())
        pts = tris[sel].astype(np.float64).mean(1)
        ok = 0
        for pt in pts:
            dd = pt - cpos
            zf_ = float(dd @ fwd)
            if not (zf_ > 0 and abs(float(dd @ right) / zf_) <= tan_h and abs(float(dd @ up2) / zf_) <= tan_v):
                continue
            bl = [x for x in seg_blockers(cpos, pt, 0.003, exclude_obj=oid) if not x[2]["transparent"] and not x[2]["blend"]]
            if not bl:
                ok += 1
        lamp_vis_cache[oid] = (ok / n_samples, ok)
        return lamp_vis_cache[oid]

    dirs = fib_sphere(N_RAYS)
    rows, mrows = [], []
    for L in j["lights"]["point"]:
        oid = L["objectId"]
        o = objs[oid]
        src = np.array(L["position"], float)
        pidx = [i for n in o["nodes"] for i in by_node.get(n, [])]
        row = dict(case=CASE, source_index=L["sourceIndex"], object_id=oid, lamp_name=o["name"], level=o.get("levelId"),
                   radius_m=round(L["radius_m"], 4), power_W=round(L["power_W"], 3),
                   color=" ".join(f"{x:.3f}" for x in L["color"]),
                   src_x=round(src[0], 3), src_y=round(src[1], 3), src_z=round(src[2], 3),
                   n_primitives=len(pidx), n_triangles=int(sum(len(prims[i]["tri"]) for i in pidx)))
        if pidx:
            lamp_tris = np.concatenate([prims[i]["tri"] for i in pidx])
            tri_prim = np.concatenate([np.full(len(prims[i]["tri"]), k) for k, i in enumerate(pidx)])
            lo = np.min([prims[i]["lo"] for i in pidx], 0)
            hi = np.max([prims[i]["hi"] for i in pidx], 0)
            inside = bool(np.all(src >= lo) and np.all(src <= hi))
            gap = float(np.linalg.norm(np.maximum(0, np.maximum(lo - src, src - hi))))
            row.update(bbox_lo=" ".join(f"{x:.3f}" for x in lo), bbox_hi=" ".join(f"{x:.3f}" for x in hi),
                       src_in_bbox=inside, src_bbox_gap_m=round(gap, 4))
            # ray enclosure
            t, hi_i = tri_hits(src, dirs, lamp_tris)
            hit = np.isfinite(t)
            hit_prim_k = np.where(hit, tri_prim[np.where(hit, hi_i, 0)], -1)
            transp = np.zeros(N_RAYS, bool)
            blend = np.zeros(N_RAYS, bool)
            opaque = np.zeros(N_RAYS, bool)
            for r in np.where(hit)[0]:
                mi = prims[pidx[tri_prim[hi_i[r]]]]["mat"]
                mm = mats[mi] if mi is not None else default_mat
                if mm["transparent"]:
                    transp[r] = True
                elif mm["blend"]:
                    blend[r] = True
                else:
                    opaque[r] = True
            row["dominant_raw"] = dominant([prims[pidx[tri_prim[hi_i[r]]]]["mat"] for r in np.where(hit)[0]], mats, default_mat, N_RAYS)
            row["miss_frac"] = round(float((~hit).mean()), 3)
            row["transparent_frac"] = round(float(transp.mean()), 3)
            row["blendtex_frac"] = round(float(blend.mean()), 3)
            row["opaque_frac"] = round(float(opaque.mean()), 3)
            row["median_hit_dist_m"] = round(float(np.median(t[hit])), 4) if hit.any() else ""
            row["median_opaque_hit_dist_m"] = round(float(np.median(t[opaque])), 4) if opaque.any() else ""
            row["median_transparent_hit_dist_m"] = round(float(np.median(t[transp])), 4) if transp.any() else ""
            up_b, dn_b, side_b = dirs[:, 2] > 0.5, dirs[:, 2] < -0.5, np.abs(dirs[:, 2]) <= 0.5
            row["miss_up_frac"] = round(float((~hit)[up_b].mean()), 3)
            row["miss_side_frac"] = round(float((~hit)[side_b].mean()), 3)
            row["miss_down_frac"] = round(float((~hit)[dn_b].mean()), 3)
            row["opaque_up_frac"] = round(float(opaque[up_b].mean()), 3)
            row["opaque_side_frac"] = round(float(opaque[side_b].mean()), 3)
            row["opaque_down_frac"] = round(float(opaque[dn_b].mean()), 3)

            # per-material info
            dist = point_tri_dist(src, lamp_tris)
            prim_mat = [prims[i]["mat"] for i in pidx]
            groups = {}
            for k, mi in enumerate(prim_mat):
                groups.setdefault(mi, []).append(k)
            mdesc = []
            for mi, ks in groups.items():
                info = mats[mi] if mi is not None else default_mat
                sel = np.isin(tri_prim, ks)
                n = int(sel.sum())
                md = float(dist[sel].min()) if n else float("nan")
                mrows.append(dict(case=CASE, object_id=oid, lamp_name=o["name"], source_index=L["sourceIndex"],
                                  material_index=mi, material_name=info["name"], kind=info["kind"],
                                  base_color=" ".join(f"{x:.3f}" for x in info["color"]), alpha=info["alpha"],
                                  alphamode=info["alphamode"], double_sided=info["double"], n_primitives=len(ks),
                                  n_triangles=n, min_dist_m=round(md, 4),
                                  ray_first_hit_frac=round(float(np.isin(hit_prim_k, ks).sum()) / N_RAYS, 3),
                                  ray_median_dist_m=(round(float(np.median(t[np.isin(hit_prim_k, ks) & hit])), 4)
                                                     if (np.isin(hit_prim_k, ks) & hit).any() else "")))
                mdesc.append(f"[{info['kind']}|rgb {','.join(f'{x:.2f}' for x in info['color'])}|a {info['alpha']:g}|"
                             f"{info['name'] or 'unnamed'}|tris {n}|mind {md:.3f}]")
            row["materials"] = " ".join(mdesc)
            row["min_tri_dist_m"] = round(float(dist.min()), 4)
            row["sphere_pokes_through"] = bool(dist.min() < L["radius_m"])
            # primitives the source is embedded in (nearest triangle < 5 mm): excluded in a second ray pass
            pd = np.array([dist[tri_prim == k].min() for k in range(len(pidx))])
            emb = pd < EMB
            row["n_prims_within_5mm"] = int(emb.sum())
            row["prims_within_5mm_kinds"] = " ".join(sorted({(mats[prims[pidx[k]]["mat"]] if prims[pidx[k]]["mat"] is not None else default_mat)["kind"] +
                                                        f"(rgb {','.join(f'{x:.2f}' for x in (mats[prims[pidx[k]]['mat']] if prims[pidx[k]]['mat'] is not None else default_mat)['color'])}, {len(prims[pidx[k]]['tri'])} tris, bbox {np.round(prims[pidx[k]]['hi'] - prims[pidx[k]]['lo'], 3).tolist()})"
                                                        for k in np.where(emb)[0]}))
            keep = ~np.isin(tri_prim, np.where(emb)[0])
            if emb.any() and keep.any():
                t2, hi2 = tri_hits(src, dirs, lamp_tris[keep])
                h2 = np.isfinite(t2)
                kp = tri_prim[keep]
                tp2 = np.zeros(N_RAYS, bool)
                op2 = np.zeros(N_RAYS, bool)
                for r in np.where(h2)[0]:
                    mi = prims[pidx[kp[hi2[r]]]]["mat"]
                    mm = mats[mi] if mi is not None else default_mat
                    if mm["transparent"]:
                        tp2[r] = True
                    else:
                        op2[r] = True
                row["dominant_excl"] = dominant([prims[pidx[kp[hi2[r]]]]["mat"] for r in np.where(h2)[0]], mats, default_mat, N_RAYS)
                row["excl_miss_frac"] = round(float((~h2).mean()), 3)
                row["excl_transparent_frac"] = round(float(tp2.mean()), 3)
                row["excl_opaque_frac"] = round(float(op2.mean()), 3)
                row["excl_median_hit_dist_m"] = round(float(np.median(t2[h2])), 4) if h2.any() else ""
                row["excl_min_tri_dist_m"] = round(float(dist[keep].min()), 4)
            else:
                row["excl_miss_frac"] = row["excl_transparent_frac"] = row["excl_opaque_frac"] = ""
                row["excl_median_hit_dist_m"] = row["excl_min_tri_dist_m"] = ""
        else:
            row.update(bbox_lo="", bbox_hi="", src_in_bbox="", src_bbox_gap_m="", materials="(no mesh nodes)",
                       min_tri_dist_m="", sphere_pokes_through="", miss_frac=1.0, transparent_frac=0.0, blendtex_frac=0.0,
                       opaque_frac=0.0)
        # camera visibility
        d = src - cpos
        zf = float(d @ fwd)
        xr = float(d @ right)
        yu = float(d @ up2)
        in_view = zf > 0 and abs(xr / zf) <= tan_h and abs(yu / zf) <= tan_v
        row["cam_dist_m"] = round(float(np.linalg.norm(d)), 3)
        row["in_view"] = bool(in_view)
        row["cam_h_deg"] = round(float(np.degrees(np.arctan2(xr, zf))), 1) if zf > 0 else ""
        row["cam_v_deg"] = round(float(np.degrees(np.arctan2(yu, zf))), 1) if zf > 0 else ""
        # occlusion: segment camera -> source, all primitives
        Lseg = float(np.linalg.norm(d))
        dn = d / Lseg
        eps = 0.001
        par = np.abs(dn) <= 1e-12
        inv = np.where(par, np.inf, 1.0 / np.where(par, 1.0, dn))
        blockers = seg_blockers(cpos, src, eps)
        blockers.sort(key=lambda b: b[0])

        def desc(b):
            oidb = node_obj.get(b[1], f"node{b[1]}")
            ob = objs.get(oidb, {})
            return oidb, ob.get("name"), ob.get("type"), b[2]["kind"], b[0]

        own = [b for b in blockers if node_obj.get(b[1]) == oid]
        other = [b for b in blockers if node_obj.get(b[1]) != oid]
        other_opaque = [b for b in other if not b[2]["transparent"] and not b[2]["blend"]]
        other_transp = [b for b in other if b[2]["transparent"] or b[2]["blend"]]
        row["blocked_by_own_lamp"] = bool(own)
        row["blocked_by_own_opaque"] = any(not b[2]["transparent"] and not b[2]["blend"] for b in own)
        row["n_other_blockers"] = len(other)
        row["blocked_by_other_opaque"] = bool(other_opaque)
        row["blocked_other_transparent_only"] = bool(other and not other_opaque)
        fb = other_opaque[0] if other_opaque else None
        if fb:
            oidb, nm, ty, kd, tt = desc(fb)
            row["first_opaque_blocker"] = f"{oidb}|{nm or ''}|{ty}|{kd}|at {tt:.2f} m of {Lseg:.2f}"
        else:
            row["first_opaque_blocker"] = ""
        row["other_transparent_blockers"] = "; ".join(
            f"{desc(b)[0]}|{desc(b)[1] or ''}|{desc(b)[2]}|{desc(b)[3]}" for b in other_transp[:4])
        row["visible_direct"] = bool(in_view and not other_opaque and not row["blocked_by_own_opaque"])
        row["visible_if_own_geometry_ignored"] = bool(in_view and not other_opaque)
        if pidx:
            vf, vn = lamp_body_visibility(oid, pidx)
            row["lamp_body_points_visible_frac"] = round(vf, 3)
        else:
            row["lamp_body_points_visible_frac"] = ""
        # nearest triangle of any OTHER object (ordered by bbox lower bound)
        best = (np.inf, None)
        order = []
        for i, p in enumerate(prims):
            if node_obj.get(p["node"]) == oid:
                continue
            lb = float(np.linalg.norm(np.maximum(0, np.maximum(p["lo"] - src, src - p["hi"]))))
            order.append((lb, i))
        order.sort()
        for lb, i in order:
            if lb >= best[0]:
                break
            dd = point_tri_dist(src, prims[i]["tri"])
            if dd.min() < best[0]:
                best = (float(dd.min()), i)
        if best[1] is not None:
            nb = node_obj.get(prims[best[1]]["node"], "")
            ob = objs.get(nb, {})
            row["nearest_other_dist_m"] = round(best[0], 4)
            row["nearest_other_obj"] = f"{nb}|{ob.get('name') or ''}|{ob.get('type')}"
            row["other_within_radius"] = bool(best[0] < L["radius_m"])
        rows.append(row)
        print(CASE, o["name"], L["sourceIndex"], "tris", row["n_triangles"], "miss", row.get("miss_frac"),
              "in_view", in_view, "blk", len(other), flush=True)

    keys = []
    for r in rows:
        for k in r:
            if k not in keys:
                keys.append(k)
    with open(OUT / f"lamps-{CASE}.csv", "w", newline="") as f:
        w = csv.DictWriter(f, keys)
        w.writeheader()
        w.writerows(rows)
    mk = []
    for r in mrows:
        for k in r:
            if k not in mk:
                mk.append(k)
    with open(OUT / f"lamp-materials-{CASE}.csv", "w", newline="") as f:
        w = csv.DictWriter(f, mk)
        w.writeheader()
        w.writerows(mrows)
    with open(OUT / f"meshlights-{CASE}.json", "w") as f:
        json.dump(dict(camera_kind=cam["kind"], mesh=[dict(objectId=m["objectId"], name=objs[m["objectId"]]["name"],
                                                            power_W=m["power_W"], visibleToCamera=m["visibleToCamera"])
                                                       for m in j["lights"]["mesh"]],
                       n_ceiling=len(j["lights"]["ceiling"])), f, indent=1)


main()
