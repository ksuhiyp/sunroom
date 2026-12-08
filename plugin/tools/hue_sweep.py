# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The hue sweep (Phase 2 Plan 9, BL-158; plan 2026-12-08 Task 6): how far a coloured bounce moves the white point W.

A synthetic sunlit room, 64 x 64: near-neutral walls (albedo 0.8) lit by a light L as direct light (a shading ramp), and a
bounce off surfaces of a hue H added as indirect light, carrying `share` of the walls' light by luminance (the bounce is
share / (1 - share) times the direct light, in L x H's chromaticity). `white_point.meter` measures W by day with the given
tunables: with `whitePoint.dayFollowsTotal` true, W = W_t (renderer 0.10.0), false the 24 Nov rule. Per hue, share and
light it reports W's CCT and Duv (Krystek's locus, `colorimetry.cct_duv`) and `duv_moved`, W's CIE 1960 uv distance from
the light. The 24 Nov sweep (docs/phase2-log.md, Plan 4 Task 4) used the same hues by name; its colours were not kept, so
these are taken from the X-Rite ColorChecker (`colorimetry.COLORCHECKER_SRGB8`) and, where it has no such patch, the CSS
Color Module Level 4 named colours.

    hue_sweep.py [--tunables FILE]   # FILE: dotted overrides of config/tunables.json, as `render --tunables`

prints the rows as one JSON list."""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

from sunroom_render import colorimetry, white_point
from sunroom_render.config import load_config, load_overrides, merge_overrides

N = 64  # the room is N x N pixels
WALL_ALBEDO = 0.8  # near-neutral walls
# The 16 hues of 24 Nov, as sRGB 8-bit paint colours
HUES = {
    "blue": (56, 61, 150),  # ColorChecker 13, blue
    "navy": (0, 0, 128),  # CSS navy
    "pale blue": (98, 122, 157),  # ColorChecker 3, blue sky
    "cyan": (8, 133, 161),  # ColorChecker 18, cyan
    "teal": (0, 128, 128),  # CSS teal
    "mint": (127, 255, 212),  # CSS aquamarine
    "purple": (94, 60, 108),  # ColorChecker 10, purple
    "green": (70, 148, 73),  # ColorChecker 14, green
    "sage": (143, 188, 143),  # CSS darkseagreen
    "magenta": (187, 86, 149),  # ColorChecker 17, magenta
    "olive": (128, 128, 0),  # CSS olive
    "yellow-green": (157, 188, 64),  # ColorChecker 11, yellow green
    "pink": (255, 192, 203),  # CSS pink
    "red": (175, 54, 60),  # ColorChecker 15, red
    "wood": (115, 82, 68),  # ColorChecker 1, dark skin (a mid brown)
    "yellow": (231, 199, 31),  # ColorChecker 16, yellow
}
SHARES = (0.02, 0.1, 0.3, 0.6, 0.9)  # the bounce's share of the walls' light, 2 to 90 % as on 24 Nov
LIGHTS = {"4600K": colorimetry.white_at(4600, 0.0), "D65": np.ones(3), "6500K": colorimetry.white_at(6500, 0.0)}


def _linear(srgb8) -> np.ndarray:
    c = np.asarray(srgb8, dtype=np.float64) / 255
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def _unit_y(rgb) -> np.ndarray:
    rgb = np.asarray(rgb, dtype=np.float64)
    return rgb / (colorimetry.REC709_Y @ rgb)


def room(light, hue, share) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(direct, albedo, indirect) of the room: walls of WALL_ALBEDO under `light`, a bounce of `hue` carrying `share`."""
    ramp = np.linspace(0.05, 1.0, N * N, dtype=np.float32).reshape(N, N, 1)
    albedo = np.full((N, N, 3), WALL_ALBEDO, dtype=np.float32)
    light = _unit_y(light).astype(np.float32)
    direct = albedo * light * 3 * ramp
    bounced = _unit_y(light * _linear(hue)).astype(np.float32)
    indirect = albedo * bounced * 3 * ramp * np.float32(share / (1 - share))
    return direct, albedo, indirect


def sweep(tunables: dict) -> list[dict]:
    """One row per hue, share and light: {hue, share, light, duv_moved, cct, duv}."""
    rows = []
    for name, hue in HUES.items():
        for share in SHARES:
            for label, light in LIGHTS.items():
                direct, albedo, indirect = room(light, hue, share)
                metering = white_point.meter(direct, albedo, np.zeros_like(direct), direct + indirect, None, None,
                                             tunables, indirect=indirect, daylight=True)
                cct, duv = colorimetry.cct_duv(metering.white)
                rows.append({"hue": name, "share": share, "light": label,
                             "duv_moved": float(colorimetry.delta_uv(metering.white, _unit_y(light))),
                             "cct": float(cct), "duv": float(duv)})
    return rows


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--tunables", type=Path, help="dotted overrides of config/tunables.json (JSON object)")
    args = parser.parse_args(argv)
    tunables = load_config().tunables
    if args.tunables:
        tunables = merge_overrides(tunables, load_overrides(args.tunables))
    json.dump(sweep(tunables), sys.stdout)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
