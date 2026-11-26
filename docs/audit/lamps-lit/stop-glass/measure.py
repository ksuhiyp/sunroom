# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Stop-glass spike measures (WSL; render-core/.venv/bin/python). For each case folder of the run: the glow mask, glow
radiance per lamp (EMISSION layer and final radiance) against V1 and the planned radiance, room light against V0 (whole
frame, near each lamp, the calibration patches), speckles and grain, times; crops and whole-frame strips as PNGs.

    measure.py RUN [--cases a,b] [--variants V0,V1,V2,V2b]
"""
import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image

REPO = Path("/home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu")
sys.path.insert(0, str(REPO / "render-core" / "tools"))
from clean_check import grain, speckles  # noqa: E402
from sunroom_render import tone  # noqa: E402
from sunroom_render.config import load_config  # noqa: E402
from sunroom_render.linear_image import LinearImage  # noqa: E402

REC709 = np.array([0.2126, 0.7152, 0.0722])
TUNABLES = load_config().tunables


def Y(rgb):
    return np.asarray(rgb, dtype=np.float64)[..., :3] @ REC709


def dilate(mask, r):
    out = mask.copy()
    h, w = mask.shape
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            src = mask[max(0, -dy):h - max(0, dy), max(0, -dx):w - max(0, dx)]
            out[max(0, dy):h - max(0, -dy), max(0, dx):w - max(0, -dx)] |= src
    return out


def erode(mask, r):
    return ~dilate(~mask, r)


def project(camera, image, point):
    """Pixel (x, y) and depth of a world point through the package's pinhole camera (horizontal fov on the width)."""
    pos, fwd, up = (np.asarray(camera[k], dtype=np.float64) for k in ("position", "forward", "up"))
    fwd = fwd / np.linalg.norm(fwd)
    right = np.cross(fwd, up)
    right /= np.linalg.norm(right)
    true_up = np.cross(right, fwd)
    v = np.asarray(point, dtype=np.float64) - pos
    depth = v @ fwd
    w, h = image["width"], image["height"]
    f = (w / 2) / math.tan(math.radians(camera["horizontalFov_deg"]) / 2)
    if depth <= 0:
        return None, None, depth, f
    return w / 2 + f * (v @ right) / depth, h / 2 - f * (v @ true_up) / depth, depth, f


def load(folder: Path):
    lin = LinearImage.load(folder / "final.npz")
    with np.load(folder / "measure.npz") as m:
        emission = m["emission"]
        raw = m["direct"] + m["indirect"]  # raw film (never denoised): DIRECT_DIFFUSE + INDIRECT_DIFFUSE
    with Image.open(folder / "final.png") as im:
        png = np.asarray(im.convert("RGB"))
    done = json.loads((folder / "done.json").read_text())
    return {"lin": lin, "emission": emission, "raw": raw, "png": png, "done": done}


def retone(lin: LinearImage, like: LinearImage):
    """`lin` toned with `like`'s white point, meter and exposure (its tone_record)."""
    import dataclasses
    rec = like.tone_record
    if isinstance(rec, np.ndarray):
        rec = json.loads(rec.item())
    other = dataclasses.replace(lin, white_point=like.white_point, metered_luminance=like.metered_luminance)
    rgb, _ = tone.display(other, float(rec.get("exposureEV", 0.0)) if rec else 0.0, TUNABLES)
    return rgb


def save_strip(images, path: Path, zoom=1, gap=4):
    h, w = images[0].shape[:2]
    canvas = np.full((h * zoom, (w * zoom + gap) * len(images) - gap, 3), 255, np.uint8)
    for i, im in enumerate(images):
        big = im.repeat(zoom, 0).repeat(zoom, 1) if zoom > 1 else im
        canvas[:, i * (w * zoom + gap):i * (w * zoom + gap) + w * zoom] = big
    Image.fromarray(canvas).save(path)


def measure_case(case_dir: Path, variants: list[str]) -> dict:
    render = json.loads(next((case_dir / "package").glob("*.sh3d_render.json")).read_text(encoding="utf-8"))
    camera, image = render["camera"], render["image"]
    lights = render["lights"].get("point", [])
    glows = json.loads((case_dir / "glows.json").read_text())["glows"]
    data = {v: load(case_dir / v) for v in variants if (case_dir / v / "final.npz").exists()}
    variants = [v for v in variants if v in data]
    h, w = data["V0"]["png"].shape[:2]
    sky = data["V0"]["lin"].sky_mask
    sky = np.zeros((h, w), bool) if sky is None else (np.asarray(sky) >= 0.5)
    e0 = Y(data["V0"]["emission"])
    planned_min = min(Y(np.asarray(g["plannedRadiance"])) for g in glows) if glows else 1.0
    threshold = 0.05 * planned_min
    masks = {v: (Y(data[v]["emission"]) - e0 > threshold) & ~dilate(sky, 2) for v in variants if v in ("V1", "V2", "V2b")}
    glow = np.zeros((h, w), bool)
    for m in masks.values():
        glow |= m
    # a glow the camera sees after a bounce (V2b: through other glass) is not in EMISSION: near the lamps, also leave out
    # the pixels where a glowing variant's final radiance passes V0's by much
    near = np.zeros((h, w), bool)
    for g in glows:
        x, y, depth, f = project(camera, image, g["centroid"])
        if x is None or not (-50 < x < w + 50 and -50 < y < h + 50):
            continue
        r = g.get("radius_m") or math.sqrt(g.get("area_m2", 0.0) / (4 * math.pi))
        half = int(max(32, 5 * r * f / depth))
        near[int(max(0, y - half)):int(min(h, y + half)), int(max(0, x - half)):int(min(w, x + half))] = True
    f0 = Y(data["V0"]["lin"].radiance)
    tf = max(0.5 * threshold, 3 * float(np.median(f0[near]))) if near.any() else 0.5 * threshold
    glow_final = np.zeros((h, w), bool)
    for v in ("V1", "V2", "V2b", "V2i"):
        if v in data:
            glow_final |= (Y(data[v]["lin"].radiance) - f0 > tf) & near
    excluded = dilate(glow | glow_final, 4) | sky | near  # the room: away from the lamp bodies
    out = {"case": case_dir.name, "maskThreshold": threshold, "finalThreshold": tf, "glowPixels": int(glow.sum()),
           "glowFinalPixels": int(glow_final.sum()), "excludedPixels": int(excluded.sum()),
           "maskPixels": {v: int(m.sum()) for v, m in masks.items()}, "variants": {}, "lamps": [], "patches": []}
    # whole frame
    for v in variants:
        d = data[v]
        rad = Y(d["lin"].radiance)
        times = d["done"].get("times") or {}
        out["variants"][v] = {
            "roomMeanY": float(rad[~excluded].mean()), "roomRawMeanY": float(Y(d["raw"])[~excluded].mean()),
            "glowMeanY": float(rad[glow].mean()) if glow.any() else None,
            "glowEmissionMeanY": float(Y(d["emission"])[glow].mean()) if glow.any() else None,
            "speckles": speckles(d["png"]), "grain": round(grain(d["png"]), 6), "samples": d["done"].get("samples"),
            "render_s": times.get("render_s"), "denoise_s": times.get("denoise_s"), "load_s": times.get("load_s"),
            "wall_s": d["done"].get("wall_s"), "autoEV": None}
        rec = d["lin"].tone_record
        if rec is not None:
            rec = json.loads(rec.item()) if isinstance(rec, np.ndarray) else rec
            out["variants"][v]["autoEV"] = rec.get("autoEV")
    for v in variants:
        out["variants"][v]["roomOverV0"] = out["variants"][v]["roomMeanY"] / out["variants"]["V0"]["roomMeanY"]
        out["variants"][v]["roomRawOverV0"] = out["variants"][v]["roomRawMeanY"] / out["variants"]["V0"]["roomRawMeanY"]
    # lamps: glows grouped by the light object of their sources; bulbs by their own light
    groups = {}
    for g in glows:
        if g["type"] == "bulb":
            key = lights[int(g["name"][1:])]["objectId"]
        else:
            key = lights[g["sources"][0]]["objectId"]
        groups.setdefault(key, []).append(g)
    crops = case_dir / "crops"
    crops.mkdir(exist_ok=True)
    yy, xx = np.mgrid[0:h, 0:w]
    lamp_no = 0
    for key, members in groups.items():
        points, sizes = [], []
        for g in members:
            x, y, depth, f = project(camera, image, g["centroid"])
            if x is None:
                continue
            r = g.get("radius_m") or math.sqrt(g.get("area_m2", 0.0) / (4 * math.pi))
            points.append((x, y))
            sizes.append(r * f / depth)
        if not points:
            continue
        cx, cy = np.mean(points, axis=0)
        size = max(sizes)
        half = int(max(24, 2.5 * size))
        x0, x1 = int(max(0, cx - half)), int(min(w, cx + half))
        y0, y1 = int(max(0, cy - half)), int(min(h, cy + half))
        if x1 - x0 < 8 or y1 - y0 < 8:
            continue
        window = np.zeros((h, w), bool)
        window[y0:y1, x0:x1] = True
        lamp_glow = glow & window
        if lamp_glow.sum() < 20:
            continue
        lamp_no += 1
        ring_half = int(max(96, 12 * size))
        ring = np.zeros((h, w), bool)
        ring[int(max(0, cy - ring_half)):int(min(h, cy + ring_half)), int(max(0, cx - ring_half)):int(min(w, cx + ring_half))] = True
        ring &= ~excluded
        core = erode(lamp_glow, 2) if erode(lamp_glow, 2).sum() >= 10 else lamp_glow
        outer = max((g for g in members), key=lambda g: g.get("area_m2", 0.0) or (4 * math.pi * (g.get("radius_m") or 0) ** 2))
        lamp = {"lamp": lamp_no, "objectId": key, "members": [g["name"] for g in members],
                "outer": outer["name"], "plannedY_outer": float(Y(np.asarray(outer["plannedRadiance"]))),
                "window": [x0, y0, x1, y1], "glowPixels": int(lamp_glow.sum()), "corePixels": int(core.sum()),
                "ringPixels": int(ring.sum()), "variants": {}}
        for v in variants:
            d = data[v]
            rad = Y(d["lin"].radiance)
            em = Y(d["emission"])
            core_em = em[core]
            row = {"emissionMeanY": float(em[lamp_glow].mean()), "emissionCoreMedianY": float(np.median(core_em)),
                   "emissionCoreCV": float(core_em.std() / core_em.mean()) if core_em.mean() > 0 else None,
                   "finalGlowMeanY": float(rad[lamp_glow].mean()), "finalCoreMeanY": float(rad[core].mean()),
                   "ringMeanY": float(rad[ring].mean()) if ring.any() else None,
                   "ringRawMeanY": float(Y(d["raw"])[ring].mean()) if ring.any() else None,
                   "speckles": speckles(d["png"][y0:y1, x0:x1])}
            lamp["variants"][v] = row
        base = lamp["variants"]["V0"]
        for v in variants:
            row = lamp["variants"][v]
            row["ringOverV0"] = row["ringMeanY"] / base["ringMeanY"] if row["ringMeanY"] and base["ringMeanY"] else None
            row["ringRawOverV0"] = row["ringRawMeanY"] / base["ringRawMeanY"] if row["ringRawMeanY"] and base["ringRawMeanY"] else None
            row["glowAddedY"] = row["finalGlowMeanY"] - base["finalGlowMeanY"]
            row["coreAddedY"] = row["finalCoreMeanY"] - base["finalCoreMeanY"]
            row["emissionCoreOverPlanned"] = row["emissionCoreMedianY"] / lamp["plannedY_outer"]
        if "V1" in lamp["variants"]:
            v1 = lamp["variants"]["V1"]
            for v in variants:
                row = lamp["variants"][v]
                row["emissionOverV1"] = row["emissionMeanY"] / v1["emissionMeanY"] if v1["emissionMeanY"] > 0 else None
                row["glowAddedOverV1"] = row["glowAddedY"] / v1["glowAddedY"] if v1["glowAddedY"] > 0 else None
                row["coreAddedOverV1"] = row["coreAddedY"] / v1["coreAddedY"] if v1["coreAddedY"] > 0 else None
        # planned radiance: Plan 4's matte-black reference without the clamp (VP-nc), median over the core
        if "VP-nc" in lamp["variants"]:
            ref = lamp["variants"]["VP-nc"]["emissionCoreMedianY"]
            lamp["plannedY_VP"] = ref
            for v in variants:
                row = lamp["variants"][v]
                row["emissionCoreOverVP"] = row["emissionCoreMedianY"] / ref if ref > 0 else None
                row["emissionMeanOverVP"] = row["emissionMeanY"] / lamp["variants"]["VP-nc"]["emissionMeanY"] \
                    if lamp["variants"]["VP-nc"]["emissionMeanY"] > 0 else None
        # crops: own tone (final.png) and V1's tone, 1x and 2x; a wider window than the measured one
        shown = [v for v in variants if v in ("V0", "V1", "V2", "V2b", "V2i")]
        ch = int(max(48, 4 * size))
        x0, x1 = int(max(0, cx - ch)), int(min(w, cx + ch))
        y0, y1 = int(max(0, cy - ch)), int(min(h, cy + ch))
        lamp["cropWindow"] = [x0, y0, x1, y1]
        own = [data[v]["png"][y0:y1, x0:x1] for v in shown]
        save_strip(own, crops / f"lamp{lamp_no}-own-tone-1x.png")
        save_strip(own, crops / f"lamp{lamp_no}-own-tone-2x.png", zoom=2)
        if "V1" in data:
            common = [retone(data[v]["lin"], data["V1"]["lin"])[y0:y1, x0:x1] for v in shown]
            save_strip(common, crops / f"lamp{lamp_no}-V1-tone-2x.png", zoom=2)
        lamp["crops"] = [str(p) for p in sorted(crops.glob(f"lamp{lamp_no}-*.png"))]
        out["lamps"].append(lamp)
    # whole frames, half size, own tone
    halves = [np.asarray(Image.fromarray(data[v]["png"]).resize((w // 2, h // 2), Image.LANCZOS))
              for v in variants if v in ("V0", "V1", "V2", "V2b", "V2i")]
    save_strip(halves, case_dir / "frames-own-tone-half.png")
    out["order"] = variants
    # calibration patches
    patches_file = case_dir / "patches.json"
    if patches_file.exists():
        patches = json.loads(patches_file.read_text(encoding="utf-8"))["patches"]
        for p in patches:
            x, y, pw, ph = p["box"]
            row = {"patch": p["name"]}
            for v in variants:
                row[v] = float(Y(data[v]["lin"].radiance[y:y + ph, x:x + pw].reshape(-1, 3).mean(axis=0)))
                row[v + ":raw"] = float(Y(data[v]["raw"][y:y + ph, x:x + pw].reshape(-1, 3).mean(axis=0)))
            for v in variants:
                row[v + "/V0"] = row[v] / row["V0"] if row["V0"] > 0 else None
                row[v + "/V0:raw"] = row[v + ":raw"] / row["V0:raw"] if row["V0:raw"] > 0 else None
            out["patches"].append(row)
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    parser.add_argument("--cases")
    parser.add_argument("--variants", default="V0,V1,V2,V2b,V2i,VP-nc,V2-nc,V0-s2,V2-s2")
    args = parser.parse_args()
    cases = args.cases.split(",") if args.cases else sorted(p.name for p in args.run.iterdir() if (p / "glows.json").exists())
    results = {}
    for case in cases:
        try:
            results[case] = measure_case(args.run / case, args.variants.split(","))
        except Exception as error:  # a case not rendered yet
            results[case] = {"error": f"{type(error).__name__}: {error}"}
        print(f"measured {case}", file=sys.stderr, flush=True)
    (args.run / "measures.json").write_text(json.dumps(results, indent=1))


if __name__ == "__main__":
    main()
