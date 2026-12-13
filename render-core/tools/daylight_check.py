# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The daylight check (BL-165, Phase 2 Plan 9 step L1, spec `docs/superpowers/specs/2026-12-12-phase2-plan9-window-sky-
design.md` section 4.1): LuxCore's `sun` and `sky2` on an open white patch, by sun elevation and turbidity, against the
cited clear-sky source `render-core/tools/daylight_source.json`, colour included; beside them the sky picture's light of
each day package that draws one.

    render-core/.venv/bin/python render-core/tools/daylight_check.py --packages DIR [--packages DIR2 ...]
        [--turbidities 6,2.8,3.5] [--extra 10,30,45,60] [--samples 512] [--seed 1] --out FILE

Every light is measured alone on a horizontal white matte patch (kd 1, 2 km square) seen from 1 m above, rendered by
PATHCPU at path depth 2 (the light's direct light on the patch; WSL CPU, no GPU needed), as `sky_by_elevation.py` does:
the irradiance is pi x the mean linear RGB radiance of the film (a kd-1 Lambertian patch reflects E / pi). E is the Rec.
709 luminance of it; E_dir the sun's, E_diff the sky's, the diffuse share E_diff / (E_dir + E_diff); the colours are CIE
xy (`colorimetry.REC709_TO_XYZ`), CCT and Duv (`colorimetry.cct_duv`) of the direct (sun), diffuse (sky) and global (sum)
light. `sky2` below the horizon takes the renderer's gain t(e) (`sky_factors.twilight_factor`, as `scene_loader._add_sky`
sets it); the sky picture takes `texture.gain` x k(e) x t(e) (`sky_factors.sky_factor`, as `_add_sky_texture` does),
with `scene_loader.SKY_TEXTURE_TRANSFORMATION` and `SKY_TEXTURE_GAMMA`.

`DIR` is a comparison run's case root (or the settings review's `packages` folder): every `*.sh3d_render.json` one or two
levels down whose sun is on is a day package. Its elevation is its sun direction's (`sky_factors.sun_elevation_deg`),
its turbidity `sun.turbidity`. The rows are every package elevation and every `--extra` elevation, each at every
`--turbidities` value and the packages' own. The source's row at an elevation between its rows is interpolated linearly
in elevation (`"interpolated": true`); outside its rows the source is null, and so is every verdict. A row below 10 degrees
has `"sourceTested": false`: the source's model is checked to zenith 80 degrees only (the JSON's `note`). A package whose
sky is a picture gets a picture row when its `.glb` is in its folder (a slimmed run folder has none: a note says so).

The verdicts (`agree`) use the source's band: |share / source share - 1| <= `diffuseShareRel`, and the CIE 1960 uv
distance to the source's xy <= `duv`, for each of direct, diffuse and global. Writes one JSON report to FILE: the rows,
the picture rows, `bandMisses` (the rows with a false verdict) and the run's settings and times. The exit code is 0 even
with misses: a miss is a finding, not an error. Turbidity is reported, never selected.
"""
import argparse
import datetime
import hashlib
import json
import math
import os
import pathlib
import sys
import tempfile
import time

import numpy as np

from sunroom_render import colorimetry, sky_factors
from sunroom_render.config import load_config
from sunroom_render.scene_loader import SKY_TEXTURE_GAMMA, SKY_TEXTURE_TRANSFORMATION

SOURCE_PATH = pathlib.Path(__file__).resolve().parent / "daylight_source.json"
DEFAULT_TURBIDITIES = (6.0,)
DEFAULT_EXTRA = (10.0, 30.0, 45.0, 60.0)
DEFAULT_SAMPLES = 512
DEFAULT_SEED = 1
SOURCE_TESTED_MIN_DEG = 10.0  # the source's model is checked to zenith 80 degrees (daylight_source.json `note`)
PLANE_HALF_SIDE_M = 1000.0
FILM_SIDE = 16
LIGHTS = ("sun", "sky2", "picture")
PARTS = ("direct", "diffuse", "global")

_tunables = None


def tunables() -> dict:
    global _tunables
    if _tunables is None:
        _tunables = load_config().tunables
    return _tunables


def twilight(elevation_deg: float) -> float:
    """t(e), the gain the renderer gives `sky2` below the horizon (1 above it)."""
    return sky_factors.twilight_factor(elevation_deg, tunables())


def luminance(rgb) -> float:
    return float(np.dot(colorimetry.REC709_Y, np.asarray(rgb, dtype=np.float64)))


def xy(rgb) -> tuple[float, float] | None:
    xyz = colorimetry.REC709_TO_XYZ @ np.asarray(rgb, dtype=np.float64)
    total = xyz.sum()
    return None if not total > 0 else (float(xyz[0] / total), float(xyz[1] / total))


def uv_of_xy(x: float, y: float) -> np.ndarray:
    """CIE 1960 uv of CIE xy."""
    d = -2 * x + 12 * y + 3
    return np.array([4 * x / d, 6 * y / d])


def colour(rgb) -> dict | None:
    """x, y, CCT (kelvin, `cct_duv`'s) and Duv of a linear Rec. 709 colour; None for black."""
    point = xy(rgb)
    if point is None:
        return None
    temperature, duv = colorimetry.cct_duv(np.asarray(rgb, dtype=np.float64))
    return {"x": round(point[0], 5), "y": round(point[1], 5), "cct": round(temperature, 1), "duv": round(duv, 5)}


def colour_of_xy(point: dict | None) -> dict | None:
    """CCT and Duv (`cct_duv`) of a CIE xy chromaticity, for the source's colours."""
    if point is None:
        return None
    x, y = point["x"], point["y"]
    rgb = colorimetry.XYZ_TO_REC709 @ np.array([x / y, 1.0, (1 - x - y) / y])
    temperature, duv = colorimetry.cct_duv(rgb)
    return {"cct": round(temperature, 1), "duv": round(duv, 5)}


def _render(properties: dict, samples: int, seed: int) -> np.ndarray:
    """The film's mean linear RGB of the patch under the lights in `properties`, PATHCPU, path depth 2."""
    import pyluxcore
    from sunroom_render.devices import init_luxcore
    init_luxcore()
    s = PLANE_HALF_SIDE_M
    scene = pyluxcore.Scene()
    scene.DefineMesh("plane", [(-s, -s, 0), (s, -s, 0), (s, s, 0), (-s, s, 0)], [(0, 1, 2), (0, 2, 3)],
                     None, None, None, None)
    p = pyluxcore.Properties()
    for name, value in {
        "scene.camera.type": "perspective", "scene.camera.lookat.orig": [0.0, 0.0, 1.0],
        "scene.camera.lookat.target": [0.0, 0.0, 0.0], "scene.camera.up": [0.0, 1.0, 0.0],
        "scene.camera.fieldofview": 10.0, "scene.materials.white.type": "matte",
        "scene.materials.white.kd": [1.0, 1.0, 1.0],
        "scene.objects.plane.shape": "plane", "scene.objects.plane.material": "white", **properties,
    }.items():
        p.Set(pyluxcore.Property(name, value))
    scene.Parse(p)
    c = pyluxcore.Properties()
    for name, value in {"renderengine.type": "PATHCPU", "renderengine.seed": seed, "sampler.type": "SOBOL",
                        "film.width": FILM_SIDE, "film.height": FILM_SIDE, "film.outputs.0.type": "RGB",
                        "film.outputs.0.filename": "daylight_check.exr", "batch.haltspp": samples,
                        "path.pathdepth.total": 2}.items():
        c.Set(pyluxcore.Property(name, value))
    session = pyluxcore.RenderSession(pyluxcore.RenderConfig(c, scene))
    session.Start()
    while not session.HasDone():
        time.sleep(0.02)
        session.UpdateStats()
    session.Stop()
    buffer = np.zeros((FILM_SIDE, FILM_SIDE, 3), dtype=np.float32)
    session.GetFilm().GetOutputFloat(pyluxcore.FilmOutputType.RGB, buffer)
    return buffer.reshape(-1, 3).astype(np.float64).mean(axis=0)


def _suffix(picture: bytes) -> str:
    if picture.startswith(b"\x89PNG"):
        return ".png"
    if picture.startswith(b"\xff\xd8"):
        return ".jpg"
    raise ValueError("the sky picture is neither PNG nor JPEG")


def irradiance(light: str, elevation: float, turbidity: float, *, picture: bytes | None = None, gain: float = 1.0,
               samples: int, seed: int) -> np.ndarray:
    """The horizontal irradiance's linear RGB from `light` alone: pi x the mean film radiance of the white patch.
    `"sun"`: LuxCore `sun` at `elevation` and `turbidity`; `"sky2"`: `sky2` alone, its gain `gain` x t(e); `"picture"`:
    the `infinite` light of `picture` (PNG or JPEG bytes) at `gain`, facing and decoded as the renderer's sky picture."""
    if light not in LIGHTS:
        raise ValueError(f"light is one of {LIGHTS}, not {light!r}")
    e = math.radians(elevation)
    direction = [math.cos(e), 0.0, math.sin(e)]
    if light == "sun":
        props = {"scene.lights.sun.type": "sun", "scene.lights.sun.dir": direction,
                 "scene.lights.sun.turbidity": float(turbidity), "scene.lights.sun.gain": [float(gain)] * 3}
        return math.pi * _render(props, samples, seed)
    if light == "sky2":
        sky_gain = float(gain) * twilight(elevation)
        props = {"scene.lights.sky.type": "sky2", "scene.lights.sky.dir": direction,
                 "scene.lights.sky.turbidity": float(turbidity), "scene.lights.sky.gain": [sky_gain] * 3}
        return math.pi * _render(props, samples, seed)
    if picture is None:
        raise ValueError("light 'picture' needs the picture's bytes")
    with tempfile.TemporaryDirectory(prefix="daylight_check-") as folder:
        path = pathlib.Path(folder) / f"sky{_suffix(picture)}"
        path.write_bytes(picture)
        props = {"scene.lights.skytex.type": "infinite", "scene.lights.skytex.file": str(path),
                 "scene.lights.skytex.gamma": SKY_TEXTURE_GAMMA, "scene.lights.skytex.gain": [float(gain)] * 3,
                 "scene.lights.skytex.transformation": SKY_TEXTURE_TRANSFORMATION}
        return math.pi * _render(props, samples, seed)


def source_row(elevation: float, rows: list[dict]) -> dict | None:
    """The source's row at `elevation`: its own row (`interpolated` false), linear in elevation between two rows
    (`interpolated` true), None outside its rows."""
    elevations = [float(r["elevation"]) for r in rows]
    if not elevations[0] <= elevation <= elevations[-1]:
        return None
    for r in rows:
        if float(r["elevation"]) == elevation:
            return {**r, "interpolated": False}
    upper = next(i for i, value in enumerate(elevations) if value > elevation)
    a, b = rows[upper - 1], rows[upper]
    w = (elevation - elevations[upper - 1]) / (elevations[upper] - elevations[upper - 1])
    mix = lambda p, q: round(p + w * (q - p), 5)
    result = {"elevation": elevation, "diffuseShare": mix(a["diffuseShare"], b["diffuseShare"])}
    for part in PARTS:
        result[part] = {k: mix(a[part][k], b[part][k]) for k in ("x", "y")}
    return {**result, "interpolated": True, "between": [a["elevation"], b["elevation"]]}


def row(elevation: float, turbidity: float, source: dict | None, *, band: dict, sun_rgb=None, sky_rgb=None,
        samples: int = DEFAULT_SAMPLES, seed: int = DEFAULT_SEED) -> dict:
    """One row of the check: E_dir, E_diff, the diffuse share and the three colours, measured (`sun_rgb`, `sky_rgb`:
    rendered when not given), the source's row and the verdicts against `band`."""
    if sun_rgb is None:
        sun_rgb = irradiance("sun", elevation, turbidity, samples=samples, seed=seed)
    if sky_rgb is None:
        sky_rgb = irradiance("sky2", elevation, turbidity, samples=samples, seed=seed)
    sun_rgb, sky_rgb = np.asarray(sun_rgb, dtype=np.float64), np.asarray(sky_rgb, dtype=np.float64)
    rgb = {"direct": sun_rgb, "diffuse": sky_rgb, "global": sun_rgb + sky_rgb}
    e_dir, e_diff = luminance(sun_rgb), luminance(sky_rgb)
    share = e_diff / (e_dir + e_diff) if e_dir + e_diff > 0 else None
    result = {"elevation": round(float(elevation), 4), "turbidity": float(turbidity), "Edir": round(e_dir, 4),
              "Ediff": round(e_diff, 4), "diffuseShare": None if share is None else round(share, 5)}
    for part in PARTS:
        result[part] = colour(rgb[part])
    result["source"] = source
    result["sourceColour"] = None if source is None else {part: colour_of_xy(source[part]) for part in PARTS}
    result["sourceTested"] = None if source is None else bool(elevation >= SOURCE_TESTED_MIN_DEG)
    agree, offsets = {}, {}
    if source is None or share is None:
        agree["diffuseShare"] = None
        offsets["diffuseShare"] = None
    else:
        offsets["diffuseShare"] = round(share / source["diffuseShare"] - 1, 5)
        agree["diffuseShare"] = bool(abs(offsets["diffuseShare"]) <= band["diffuseShareRel"])
    for part in PARTS:
        measured, cited = result[part], (source or {}).get(part)
        if measured is None or cited is None:
            agree[part], offsets[part] = None, None
            continue
        distance = float(np.hypot(*(uv_of_xy(measured["x"], measured["y"]) - uv_of_xy(cited["x"], cited["y"]))))
        offsets[part] = round(distance, 5)
        agree[part] = bool(distance <= band["duv"])
    result["offset"] = offsets  # diffuseShare: share / source - 1; a colour: its uv distance to the source's xy
    result["agree"] = agree
    return result


def find_packages(root: pathlib.Path) -> list[pathlib.Path]:
    return sorted(set(root.glob("*/*.sh3d_render.json")) | set(root.glob("*/*/*.sh3d_render.json")))


def day_packages(roots: list[pathlib.Path]) -> list[dict]:
    """Every day package under the roots: where it is, its case, elevation, turbidity and sky."""
    packages = []
    for root in roots:
        for path in find_packages(root):
            render = json.loads(path.read_text(encoding="utf-8"))
            sun, sky = render["environment"]["sun"], render["environment"]["sky"]
            if not sun["enabled"]:
                continue
            case = path.relative_to(root).parts[0]
            packages.append({"root": str(root), "case": case, "path": str(path),
                             "elevation": sky_factors.sun_elevation_deg(sun), "turbidity": float(sun["turbidity"]),
                             "sky": sky["mode"], "textureGain": float(sky["texture"]["gain"]) if sky["mode"] == "texture" else None})
    return packages


def picture_of(path: pathlib.Path) -> tuple[bytes | None, str | None]:
    """The sky picture's bytes of a `texture` package, or None and why."""
    from sunroom_render import contract
    render = json.loads(path.read_text(encoding="utf-8"))
    if not (path.parent / render["gltf"]["uri"]).is_file():
        return None, f"no {render['gltf']['uri']} in the folder (a slimmed run): no picture row"
    package = contract.load_package(path)
    index = render["environment"]["sky"]["texture"]["image"]
    if not 0 <= index < len(package.gltf.images):
        return None, f"glTF image {index} missing"
    return package.gltf.images[index], None


def picture_row(package: dict, picture: bytes, sky_rows: dict, *, samples: int, seed: int) -> dict:
    """The sky picture's light on the patch: `texture.gain` x k(e) x t(e), beside sky2's at the package's turbidity."""
    e = package["elevation"]
    factor = sky_factors.sky_factor(e, tunables())
    gain = package["textureGain"] * factor
    rgb = irradiance("picture", e, package["turbidity"], picture=picture, gain=gain, samples=samples, seed=seed)
    e_diff = luminance(rgb)
    sky2 = sky_rows.get((round(e, 4), package["turbidity"]))
    return {"case": package["case"], "root": package["root"], "elevation": round(e, 4), "turbidity": package["turbidity"],
            "textureGain": package["textureGain"], "skyFactor": round(factor, 5), "gain": round(gain, 3),
            "pictureSha256": hashlib.sha256(picture).hexdigest(), "Ediff": round(e_diff, 4), "diffuse": colour(rgb),
            "sky2Ediff": None if sky2 is None else sky2["Ediff"],
            "overSky2": None if not sky2 or not sky2["Ediff"] else round(e_diff / sky2["Ediff"], 4),
            "duvToSky2": None if not sky2 or sky2["diffuse"] is None or colour(rgb) is None else round(float(np.hypot(
                *(uv_of_xy(colour(rgb)["x"], colour(rgb)["y"]) - uv_of_xy(sky2["diffuse"]["x"], sky2["diffuse"]["y"])))), 5)}


def numbers(spec: str) -> list[float]:
    return [float(part) for part in spec.split(",") if part.strip()]


def run(roots: list[pathlib.Path], turbidities: list[float], extra: list[float], samples: int, seed: int) -> dict:
    source = json.loads(SOURCE_PATH.read_text(encoding="utf-8"))
    started = time.monotonic()
    packages = day_packages(roots)
    elevations = sorted({round(p["elevation"], 4) for p in packages} | {round(e, 4) for e in extra})
    all_turbidities = sorted(set(turbidities) | {p["turbidity"] for p in packages})
    rows, by_key = [], {}
    for elevation in elevations:
        cited = source_row(elevation, source["rows"])
        for turbidity in all_turbidities:
            r = row(elevation, turbidity, cited, band=source["band"], samples=samples, seed=seed)
            rows.append(r)
            by_key[(elevation, turbidity)] = r
            print(f"daylight_check: {elevation:g} deg T {turbidity:g}: share {r['diffuseShare']} agree {r['agree']}",
                  file=sys.stderr, flush=True)
    pictures, listed = [], []
    for package in packages:
        entry = {k: package[k] for k in ("root", "case", "elevation", "turbidity", "sky", "textureGain")}
        if package["sky"] == "texture":
            picture, note = picture_of(pathlib.Path(package["path"]))
            if picture is None:
                entry["note"] = note
            else:
                pictures.append(picture_row(package, picture, by_key, samples=samples, seed=seed))
        listed.append(entry)
    misses = [{"elevation": r["elevation"], "turbidity": r["turbidity"], "sourceTested": r["sourceTested"],
               "missed": [k for k, v in r["agree"].items() if v is False], "offset": r["offset"]}
              for r in rows if False in r["agree"].values()]
    return {"tool": "render-core/tools/daylight_check.py", "bl": "BL-165",
            "created": datetime.datetime.now().isoformat(timespec="seconds"),
            "source": {k: source[k] for k in ("citation", "url", "turbidity", "band")},
            "samples": samples, "seed": seed, "turbidities": all_turbidities, "extra": extra,
            "roots": [str(r) for r in roots], "packages": listed, "rows": rows, "pictureRows": pictures,
            "bandMisses": misses, "seconds": round(time.monotonic() - started, 1)}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="LuxCore's sun and sky2 against the cited clear sky (BL-165).")
    parser.add_argument("--packages", action="append", required=True, type=pathlib.Path,
                        help="a comparison run's case root (repeatable)")
    parser.add_argument("--turbidities", default=",".join(f"{t:g}" for t in DEFAULT_TURBIDITIES))
    parser.add_argument("--extra", default=",".join(f"{e:g}" for e in DEFAULT_EXTRA))
    parser.add_argument("--samples", type=int, default=DEFAULT_SAMPLES)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--out", type=pathlib.Path, required=True)
    args = parser.parse_args(argv)
    for root in args.packages:
        if not root.is_dir():
            parser.error(f"--packages {root} is not a folder")
    report = run(args.packages, numbers(args.turbidities), numbers(args.extra), args.samples, args.seed)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps({"out": str(args.out), "rows": len(report["rows"]), "pictureRows": len(report["pictureRows"]),
                      "bandMisses": len(report["bandMisses"]), "seconds": report["seconds"]}))
    return 0


if __name__ == "__main__":
    code = main()
    # pyluxcore 2.10.1 segfaults when Python shuts down after `Init`: end the process here (sky_by_elevation.py)
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)
