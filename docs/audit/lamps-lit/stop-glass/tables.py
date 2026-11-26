# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Markdown tables for the stop-glass report from <run>/measures.json."""
import json
import sys
from pathlib import Path

run = Path(sys.argv[1])
d = json.loads((run / "measures.json").read_text())
ORDER = ["calib-lamp-glass", "calib-lamp-glass-opaque", "calib-lamp-bare", "calib-lamp-shade", "hanging", "uplight",
         "e7-night", "e7-day"]


def f(x, n=3):
    return "" if x is None else (f"{x:.{n}f}" if isinstance(x, float) else str(x))


out = []
out.append("### Glow (per lamp in view)\n")
out.append("EMISSION = the raw film's first-hit emission over the lamp's glow pixels (mean); added = final.npz radiance "
           "minus V0's over the same pixels (what the eye gets on top of the glass as it is without a glow); planned = "
           "Plan 4's reference (VP-nc: every glow drawn matte black, no clamp), median over the core pixels; CV = "
           "pixel-to-pixel coefficient of variation of the raw EMISSION over the core (the speckle before the denoiser).\n")
out.append("| Case | Lamp (glows) | Glow px | EMISSION V1 | EMISSION V2 | V2/V1 EMISSION | V2/V1 added | V2b/V1 added | "
           "V2i/V1 added | Planned | V1/planned | V2/planned | V2 no clamp/planned | CV V1 | CV V2 |")
out.append("|" + " --- |" * 15)
for case in ORDER:
    r = d.get(case)
    if not r or "error" in r:
        continue
    for lamp in r["lamps"]:
        v = lamp["variants"]
        g = lambda var, key: v.get(var, {}).get(key)  # noqa: E731
        out.append("| " + " | ".join([
            case, f"{lamp['lamp']} ({', '.join(lamp['members'])})", str(lamp["glowPixels"]),
            f(g("V1", "emissionMeanY"), 1), f(g("V2", "emissionMeanY"), 1), f(g("V2", "emissionOverV1"), 2),
            f(g("V2", "glowAddedOverV1"), 2), f(g("V2b", "glowAddedOverV1"), 2), f(g("V2i", "glowAddedOverV1"), 2),
            f(lamp.get("plannedY_VP"), 1), f(g("V1", "emissionCoreOverVP"), 3), f(g("V2", "emissionCoreOverVP"), 3),
            f(g("V2-nc", "emissionCoreOverVP"), 3), f(g("V1", "emissionCoreCV"), 3), f(g("V2", "emissionCoreCV"), 3)]) + " |")

out.append("\n### Room light against V0 (glow off)\n")
out.append("Mean luminance of final.npz (denoised, linear) over everything but the glow pixels, the sky and a box round each "
           "lamp body; `near` = a box of about 12 lamp radii round each lamp, the lamp body left out. V0-s2 and V2-s2 are "
           "second renders with another sampler seed: V0-s2/V0 is the noise floor.\n")
out.append("| Case | Region | V1/V0 | V2/V0 | V2b/V0 | V2i/V0 | V0-s2/V0 (noise) | V2-s2/V0 |")
out.append("|" + " --- |" * 8)
for case in ORDER:
    r = d.get(case)
    if not r or "error" in r:
        continue
    var = r["variants"]
    row = lambda key, src: [f(src.get(x, {}).get(key), 4) for x in ("V1", "V2", "V2b", "V2i", "V0-s2", "V2-s2")]  # noqa: E731
    out.append("| " + " | ".join([case, "whole frame"] + row("roomOverV0", var)) + " |")
    for lamp in r["lamps"]:
        out.append("| " + " | ".join([case, f"near lamp {lamp['lamp']}"] + row("ringOverV0", lamp["variants"])) + " |")
    for p in r["patches"]:
        out.append("| " + " | ".join([case, f"[TH-50] patch {p['patch']}"] +
                                     [f(p.get(x + "/V0"), 4) for x in ("V1", "V2", "V2b", "V2i", "V0-s2", "V2-s2")]) + " |")

out.append("\n### Noise (final.png, whole frame) and time\n")
out.append("| Case | speckles V1 / V2 / V2b | grain V1 / V2 / V2b | render s V0 / V1 / V2 / V2b | samples V1 / V2 |")
out.append("|" + " --- |" * 5)
for case in ORDER:
    r = d.get(case)
    if not r or "error" in r:
        continue
    var = r["variants"]
    out.append("| " + " | ".join([
        case, " / ".join(str(var.get(x, {}).get("speckles")) for x in ("V1", "V2", "V2b")),
        " / ".join(f(var.get(x, {}).get("grain"), 5) for x in ("V1", "V2", "V2b")),
        " / ".join(f(var.get(x, {}).get("render_s"), 1) for x in ("V0", "V1", "V2", "V2b")),
        " / ".join(str(var.get(x, {}).get("samples")) for x in ("V1", "V2"))]) + " |")
print("\n".join(out))
