"""Throwaway worker for the plan 5 trial (sharpness / early adaptive sampling / shine layers).

Run with the installed renderer's python.exe (from `cd /mnt/c`):
    python.exe -X utf8 trial_worker.py PACKAGE_JSON SEED VARIANT [SAMPLE_FACTOR]

It renders PACKAGE_JSON as the CLI does (RenderJob, measure=True), with these patches applied in this process only
(nothing in the repo or the installed renderer is edited):
  * renderengine.seed = SEED
  * VARIANT A: nothing else.  B: OIDN sharpness 0.  C: B + early adaptive sampling (noise estimation on its own
    TONEMAP_AUTOLINEAR + GAMMA_CORRECTION pipeline 2, warmup 8, step 8).  R: B with SAMPLE_FACTOR x the halts.
  * extra film outputs DIRECT_GLOSSY, INDIRECT_GLOSSY, INDIRECT_SPECULAR, SAMPLECOUNT, NOISE (numbered after the
    engine's own), read in a wrapper of RenderJob._write_final and saved as shine.npz and adapt.npz.
  * checks.json: the LuxCore properties as the config holds them, and the sharpness proof (out >= s * raw).
Prints done as one JSON line on stdout.
"""
import dataclasses
import json
import re
import sys
from pathlib import Path

import numpy as np

EXTRA = [("DIRECT_GLOSSY", "direct_glossy"), ("INDIRECT_GLOSSY", "indirect_glossy"),
         ("INDIRECT_SPECULAR", "indirect_specular"), ("SAMPLECOUNT", "samplecount"), ("NOISE", "noise")]

SHARP = {"film.imagepipelines.1.0.sharpness": 0.0}
EARLY = {
    "film.noiseestimation.warmup": 8,
    "film.noiseestimation.step": 8,
    "film.imagepipelines.2.0.type": "TONEMAP_AUTOLINEAR",
    "film.imagepipelines.2.1.type": "GAMMA_CORRECTION",
    "film.imagepipelines.2.1.value": 2.2,
    "film.noiseestimation.index": 2,
}
VARIANTS = {"A": {}, "B": SHARP, "C": {**SHARP, **EARLY}, "R": SHARP}


def main(json_path, seed, variant, factor="1"):
    import pyluxcore
    from sunroom_render import devices
    from sunroom_render.config import load_config
    from sunroom_render.engine import RenderJob, RenderRequest

    extra_props = VARIANTS[variant]
    factor = int(factor)
    FOT = pyluxcore.FilmOutputType
    first_extra = {}

    own_settings = RenderJob._settings

    def settings(self, *a, **k):
        p = own_settings(self, *a, **k)
        p.Set(pyluxcore.Property("renderengine.seed", int(seed)))
        top = max(int(re.search(r"(\d+)$", n).group(1)) for n in p.GetAllUniqueSubNames("film.outputs"))
        for i, (kind, _) in enumerate(EXTRA, start=top + 1):
            p.Set(pyluxcore.Property(f"film.outputs.{i}.type", kind))
            p.Set(pyluxcore.Property(f"film.outputs.{i}.filename", f"extra-{kind.lower()}.exr"))
        for name, value in extra_props.items():
            p.Set(pyluxcore.Property(name, value))
        first_extra["top"] = top
        return p

    RenderJob._settings = settings

    if factor != 1:
        own_halts = RenderJob._halts

        def halts(self, quality):
            h = own_halts(self, quality)
            return dataclasses.replace(h, samples=None if h.samples is None else h.samples * factor,
                                       time_s=None if h.time_s is None else h.time_s * factor)

        RenderJob._halts = halts

    own_write = RenderJob._write_final

    def write_final(self, session, folder, samples, stopped, denoise, notes, tonemap):
        film = session.GetFilm()
        h, w = film.GetHeight(), film.GetWidth()
        shine, adapt, errors = {}, {}, {}
        for kind, name in EXTRA:
            try:
                if name == "samplecount":  # Film::GetOutput<float> does not know SAMPLECOUNT: it is read as unsigned int
                    buf = np.zeros((h, w), dtype=np.uint32)
                    film.GetOutputUInt(getattr(FOT, kind), buf)
                    adapt[name] = np.ascontiguousarray(buf[::-1])
                elif name == "noise":
                    buf = np.zeros((h, w), dtype=np.float32)
                    film.GetOutputFloat(getattr(FOT, kind), buf)
                    adapt[name] = np.ascontiguousarray(buf[::-1])
                else:
                    buf = np.zeros((h, w, 3), dtype=np.float32)
                    film.GetOutputFloat(getattr(FOT, kind), buf)
                    shine[name] = np.ascontiguousarray(buf[::-1])
            except Exception as error:  # an extra output that cannot be read must not lose the render
                errors[name] = f"{type(error).__name__}: {error}"
        np.savez_compressed(Path(folder) / "shine.npz", **shine)
        np.savez_compressed(Path(folder) / "adapt.npz", **adapt)
        checks = {"output_errors": errors, "variant": variant, "seed": int(seed), "factor": factor, "samples": samples, "stopped": stopped}
        try:
            props = session.GetRenderConfig().GetProperties()
            names = ["renderengine.seed", "batch.haltspp", *extra_props, "sampler.sobol.adaptive.strength"]
            checks["properties"] = {n: props.Get(n).GetValuesString() for n in names if props.IsDefined(n)}
            checks["missing_properties"] = [n for n in ["renderengine.seed", *extra_props] if not props.IsDefined(n)]
        except Exception as error:
            checks["properties"] = f"failed: {type(error).__name__}: {error}"
        result = own_write(self, session, folder, samples, stopped, denoise, notes, tonemap)
        try:  # sharpness proof: with sharpness s, out = (1 - s) * oidn + s * raw >= s * raw wherever oidn >= 0
            raw = np.zeros((h, w, 3), dtype=np.float32)
            out = np.zeros((h, w, 3), dtype=np.float32)
            film.GetOutputFloat(FOT.RGB, raw)
            film.GetOutputFloat(FOT.RGB_IMAGEPIPELINE, out, 1, False)
            big = raw.max(-1) > 1e-3
            below = (out < 0.0999 * raw - 1e-6).any(-1) & big
            checks["sharpness_proof"] = {"pixels_raw_gt_1e-3": int(big.sum()), "pixels_out_below_0.1_raw": int(below.sum()),
                                         "share": float(below.sum() / max(1, big.sum()))}
        except Exception as error:  # a failed check must not lose the render
            checks["sharpness_proof"] = f"failed: {type(error).__name__}: {error}"
        (Path(folder) / "checks.json").write_text(json.dumps(checks, indent=1))
        return result

    RenderJob._write_final = write_final

    config = load_config()

    def emit(event):
        if event["type"] == "status":
            print(f"worker: {event['phase']}", file=sys.stderr, flush=True)

    done = RenderJob(RenderRequest(Path(json_path), None, None, None, True), emit, config, devices.probe()).run()
    print(json.dumps(done), flush=True)
    return 0 if done["type"] == "done" else 1


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:5]))
