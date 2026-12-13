# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Build `render-core/tools/daylight_source.json`, the cited clear-sky source of the daylight check (BL-165, Phase 2
Plan 9, step L1; spec `docs/superpowers/specs/2026-12-12-phase2-plan9-window-sky-design.md` §4.1).

The rows are computed with the Bird Simple Spectral Model SPCTRAL2 (Bird and Riordan, SERI/TR-215-2436, 1984) for
CIBSE's standard reference clear sky (Linke turbidity 3.5, realised in Spectrl2 as Angstrom beta 0.083 at 1000 nm with
2 cm of water), and weighted with the CIE 1931 2-degree colour-matching functions. The JSON's `citation` and `note`
say where every input comes from.

Tools only. Its two dependencies, pvlib 0.16.1 (`pvlib.spectrum.spectrl2`) and colour-science 0.4.7 (the CIE 1931
functions), are not in render-core's requirements; run it with them pinned, from the repository root:

    uv run --no-project --with pvlib==0.16.1 --with colour-science==0.4.7 \\
        python render-core/tools/daylight_source_build.py [--out FILE]

Without `--out` it rewrites `daylight_source.json` beside this file. The same versions write the same bytes.
"""
import argparse
import json
import pathlib
import warnings

OUT = pathlib.Path(__file__).resolve().parent / "daylight_source.json"

ELEVATIONS = (4, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 60, 70, 80, 90)
BETA_1000NM = 0.083       # CIBSE 2014, Fig. 1: Angstrom beta at 1000 nm, "to yield ... Linke turbidity factor of 3.5"
ALPHA = 1.14              # Bird and Riordan 1984, p. 4: the rural aerosol's single Angstrom exponent
TAU_500NM = BETA_1000NM * 0.5 ** (-ALPHA)
WATER_CM = 2.0            # CIBSE 2014, Fig. 1
OZONE_ATM_CM = 0.344      # Bird and Riordan 1984, the Fig. 4-1 case (CIBSE states none)
ALBEDO = 0.2              # CIBSE 2014 and Bird and Riordan 1984
PRESSURE_PA = 101325.0    # sea level (CIBSE's tables)
LINKE = 3.5               # CIBSE 2014, §3.1-3.2: the standard reference level
# Preetham, Shirley and Smits 1999, Appendix A.1: beta = 0.04608 T - 0.04586
PREETHAM_T = (BETA_1000NM + 0.04586) / 0.04608


def _xyz(lam, cmfs, wl, spectrum):
    import numpy as np
    e = np.interp(lam, wl, spectrum, left=0.0, right=0.0)
    return [float((e * cmfs[:, i]).sum()) for i in range(3)]


def row(elevation):
    """One row: the diffuse share of horizontal illuminance and the xy of the direct, diffuse and global light."""
    import numpy as np
    import colour
    from pvlib.atmosphere import get_relative_airmass
    from pvlib.spectrum import spectrl2

    zenith = 90.0 - float(elevation)
    airmass = float(get_relative_airmass(zenith, "kasten1966"))  # Bird and Riordan Eq. 2-5
    s = spectrl2(np.array([zenith]), np.array([zenith]), np.array([0.0]), ALBEDO, PRESSURE_PA, np.array([airmass]),
                 WATER_CM, OZONE_ATM_CM, TAU_500NM, dayofyear=np.array([1]), alpha=ALPHA)
    wl = s["wavelength"]
    direct = s["dni"][:, 0] * np.sin(np.radians(float(elevation)))
    diffuse = s["dhi"][:, 0]
    observer = colour.MSDS_CMFS["CIE 1931 2 Degree Standard Observer"]
    lam, cmfs = observer.wavelengths, observer.values
    parts = {name: _xyz(lam, cmfs, wl, spec)
             for name, spec in (("direct", direct), ("diffuse", diffuse), ("global", direct + diffuse))}
    out = {"elevation": elevation, "diffuseShare": round(parts["diffuse"][1] / parts["global"][1], 4)}
    for name, (X, Y, Z) in parts.items():
        out[name] = {"x": round(X / (X + Y + Z), 4), "y": round(Y / (X + Y + Z), 4)}
    return out


def build():
    warnings.filterwarnings("ignore")
    import colour
    import pvlib

    T = PREETHAM_T
    return {
        "citation": (
            "Computed with the Bird Simple Spectral Model SPCTRAL2: R. Bird and C. Riordan, 'Simple Solar Spectral Model "
            "for Direct and Diffuse Irradiance on Horizontal and Tilted Planes at the Earth's Surface for Cloudless "
            "Atmospheres', Solar Energy Research Institute, report SERI/TR-215-2436, December 1984, doi:10.2172/5986936 "
            "(published in short as J. Climate Appl. Meteor. 25 (1986) 87-97). The clear sky is CIBSE's standard "
            "reference clear sky: 'Solar radiation, long-wave radiation and daylight', annex to CIBSE Guide A chapter 2 "
            "(extracts from CIBSE Guide J, 2002), CIBSE 2014: section 1, the caption and text of Figure 1 (p. 4: "
            "Spectrl2 with Angstrom turbidity 0.083 at 1000 nm and 2 cm precipitable water, 'chosen to yield a "
            "calculated Linke turbidity factor of 3.5') and section 3.1-3.2 (p. 25-27: Linke turbidity 3.5 'adopted as "
            "the standard reference level'). Bird and Riordan give the light (spectral direct and diffuse); CIBSE gives "
            "the clear sky it is computed for. Colour: CIE 1931 2-degree colour-matching functions (CIE 015:2018)."),
        "url": "https://www.osti.gov/biblio/5986936",
        "turbidity": {
            "value": round(T, 2),
            "range": [round(T, 2), LINKE],
            "linke": LINKE,
            "note": (
                "Two kinds of turbidity. The source's clear sky is Linke turbidity factor TL(AM2) 3.5 (CIBSE p. 25-27, "
                "after Kasten), realised in Spectrl2 as Angstrom beta 0.083 at 1000 nm (CIBSE Fig. 1); with Bird and "
                "Riordan's rural exponent alpha 1.14 (report Eq. 2-7 and p. 4) that is an aerosol optical depth of "
                f"0.083 x 0.5^-1.14 = {TAU_500NM:.4f} at 500 nm, the input the rows were computed with. 'value' is the "
                "same sky as the turbidity T that LuxCore's sun (Preetham et al.) takes, by Preetham, Shirley and "
                "Smits, 'A Practical Analytic Model for Daylight', SIGGRAPH 99, pp. 91-100, doi:10.1145/311535.311545, "
                "Appendix A.1 (p. 98): beta = 0.04608 T - 0.04586, so T = (0.083 + 0.04586) / 0.04608 = "
                f"{T:.3f}; Preetham's beta has alpha 1.3 where Spectrl2's has 1.14, so the conversion is approximate. "
                "'range' holds the two readings of the source's clear sky as T: 2.8 through the Angstrom beta (preferred: "
                "Preetham's T counts haze only, as beta does, while Linke's TL also counts water-vapour absorption) and "
                "3.5 taking T = TL, both Linke-like ratios of the atmosphere's optical thickness to a clean one; no "
                "source states that T = TL. By the beta relation the package's T 6 is beta 0.2306 at 1000 nm, an optical "
                "depth of 0.508 at 500 nm with alpha 1.14 (Bird and Riordan's own turbid case is 0.51, report Fig. 4-2). "
                "The source does not support 6 as a clear sky on either reading. CIBSE also gives Linke ranges (Table 12, "
                "monthly means for temperate climates, 1.5 very clear to 5.8 industrial; Table 13, 2.0 deep blue to 5.8 "
                "milky blue to whitish), with no stated conversion to T.")},
        "band": {
            "diffuseShareRel": 0.25,
            "duv": 0.005,
            "source": ("defaults of spec §4.1: Bird and Riordan state no single spread for the diffuse share or the "
                       "chromaticity (their checks against the BRITE and Dave codes and Golden measurements are by "
                       "spectrum, report section 4)")},
        "rows": [row(e) for e in ELEVATIONS],
        "note": (
            "Built by render-core/tools/daylight_source_build.py (tools only; pvlib and colour-science pinned in its "
            "docstring). How the rows were computed: pvlib " + pvlib.__version__ + " pvlib.spectrum.spectrl2 (follows "
            "NREL's spectrl2_2.c, which differs from the report in a few constants, listed in pvlib's docstring) at sea "
            "level (101325 Pa), ground albedo 0.2 (CIBSE and the report), precipitable water 2 cm (CIBSE Fig. 1), ozone "
            "0.344 atm-cm (the report's Fig. 4-1 case; CIBSE states none), aerosol optical depth "
            f"{TAU_500NM:.4f} at 500 nm, alpha 1.14 and the report's rural defaults (single-scattering albedo 0.945 at "
            "400 nm, wavelength factor 0.095, asymmetry 0.65), relative air mass by Kasten 1966 (report Eq. 2-5). "
            "Direct = DNI x sin(elevation), diffuse = DHI, global = their sum, all on a horizontal plane; each spectrum "
            "interpolated linearly onto 360-830 nm at 1 nm and weighted by the CIE 1931 2-degree functions "
            "(colour-science " + colour.__version__ + "); diffuseShare = Y_diffuse / Y_global (illuminance), "
            "xy = X/(X+Y+Z), Y/(X+Y+Z). The sun-earth distance scales all parts alike and drops out. Validity: the "
            "report's checks reach zenith 80 degrees (elevation 10); the rows below 10 degrees are the model outside "
            "its tested range. Cross-check: CIBSE Fig. 1's caption (elevation 30, the same Spectrl2 inputs) gives "
            "global 476 and diffuse 144 W/m2 and efficacies 113 (global) and 104 (diffuse) lm/W, so a diffuse share of "
            "144 x 104 / (476 x 113) = 0.278 against 0.2977 here; the global irradiance agrees (474 W/m2 here at mean "
            "distance) but the diffuse irradiance does not (111 W/m2 here), unexplained: alpha 1.3 in place of 1.14 "
            "(the same beta) gives 114 W/m2, so the exponent does not explain it; the share differs by 7 %, inside "
            "the band.")}


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=pathlib.Path, default=OUT)
    args = parser.parse_args()
    text = json.dumps(build(), indent=2, ensure_ascii=False) + "\n"
    args.out.write_text(text, encoding="utf-8")
    print(args.out)


if __name__ == "__main__":
    main()
