#!/usr/bin/env python3
"""Compare two render_lux.py runs (UC-02, AC-02-2): speed-up and image agreement.

    .venv-lux/bin/python bench/lux/compare.py out/lux/example7/gpu_1024_256spp out/lux/example7/cpu_1024_256spp

Agreement is reported as an indicator (mean absolute difference, PSNR, SSIM on luminance with
an 8 px box window); AC-02-2's "agree visually" stays Suhayb's call on the PNGs.
"""
import json
import sys

import numpy as np


def box(img, k=8):
    c = np.cumsum(np.cumsum(np.pad(img, ((1, 0), (1, 0))), 0), 1)
    return (c[k:, k:] - c[:-k, k:] - c[k:, :-k] + c[:-k, :-k]) / (k * k)


def ssim(a, b):
    c1, c2 = 0.01 ** 2, 0.03 ** 2
    ma, mb = box(a), box(b)
    va, vb, cov = box(a * a) - ma ** 2, box(b * b) - mb ** 2, box(a * b) - ma * mb
    return float(np.mean(((2 * ma * mb + c1) * (2 * cov + c2)) / ((ma ** 2 + mb ** 2 + c1) * (va + vb + c2))))


def main():
    a_tag, b_tag = sys.argv[1], sys.argv[2]
    a, b = np.load(a_tag + ".npy"), np.load(b_tag + ".npy")
    ja, jb = json.load(open(a_tag + ".json")), json.load(open(b_tag + ".json"))
    la = np.clip(a @ [0.2126, 0.7152, 0.0722], 0, 1)
    lb = np.clip(b @ [0.2126, 0.7152, 0.0722], 0, 1)
    mse = float(np.mean((np.clip(a, 0, 1) - np.clip(b, 0, 1)) ** 2))
    print(json.dumps({
        "a": ja["tag"], "b": jb["tag"],
        "render_s": [ja["render_s"], jb["render_s"]],
        "speedup_b_over_a": round(jb["render_s"] / ja["render_s"], 2),
        "meanAbsDiff": round(float(np.mean(np.abs(np.clip(a, 0, 1) - np.clip(b, 0, 1)))), 4),
        "psnr_db": round(10 * np.log10(1 / mse), 2) if mse > 0 else None,
        "ssim_luma": round(ssim(la, lb), 4),
    }, indent=2))


if __name__ == "__main__":
    main()
