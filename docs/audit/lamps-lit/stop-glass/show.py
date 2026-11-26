# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
import json, sys
d = json.load(open(sys.argv[1]))
cases = sys.argv[2].split(",") if len(sys.argv) > 2 else list(d)
f = lambda x: (round(x, 3) if isinstance(x, float) else x)
for c in cases:
    r = d[c]
    if "error" in r:
        print(c, r["error"]); continue
    print("==", c, "thr", f(r["maskThreshold"]), "glowpx", r["glowPixels"], r["maskPixels"])
    for v, x in r["variants"].items():
        print("  ", v, "room/V0", f(x["roomOverV0"]), "raw", f(x.get("roomRawOverV0")), "glowY", f(x["glowMeanY"]), "glowEm", f(x["glowEmissionMeanY"]), "spk", x["speckles"], "grain", x["grain"], "spp", x["samples"], "render_s", x["render_s"], "EV", f(x["autoEV"]))
    for l in r["lamps"]:
        print("  lamp", l["lamp"], l["members"], "win", l["window"], "px", l["glowPixels"], "core", l["corePixels"], "ring", l["ringPixels"], "plannedVP", f(l.get("plannedY_VP")))
        for v, x in l["variants"].items():
            keys = ["emissionMeanY", "emissionCoreMedianY", "emissionCoreCV", "emissionOverV1", "glowAddedOverV1", "coreAddedOverV1", "emissionCoreOverVP", "ringOverV0", "ringRawOverV0", "speckles"]
            print("     ", v, " ".join(f"{k[:14]}={f(x.get(k))}" for k in keys))
    for p in r["patches"]:
        print("  patch", p["patch"], {k: f(v) for k, v in p.items() if "/" in k})
