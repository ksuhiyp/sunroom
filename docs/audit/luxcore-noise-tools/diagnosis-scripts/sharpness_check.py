"""Throwaway check: does LuxCore 2.10.1's INTEL_OIDN blend `sharpness` (default 0.1) of the raw pixel back?
One film, three pipelines: 0 identity (raw), 1 OIDN default, 2 OIDN sharpness 0. Expect p1 = p2 + s*(p0 - p2)."""
import sys, time
from pathlib import Path
import numpy as np
sys.path.insert(0, "render-core/tests")
import fixturegen
import pyluxcore
from sunroom_render.config import load_config
from sunroom_render.contract import load_package
from sunroom_render.scene_loader import build_scene

out = Path(sys.argv[1])
pyluxcore.Init(lambda msg: None)
pkg = load_package(fixturegen.make_package(out / "pkg", sun=False, width=128, height=96))
scene, _ = build_scene(pkg, out / "work", load_config())
W, H = 128, 96
p = {"renderengine.type": "PATHCPU", "sampler.type": "SOBOL", "batch.haltspp": 32,
     "path.pathdepth.total": 8, "film.width": W, "film.height": H,
     "film.outputs.1.type": "ALBEDO", "film.outputs.1.filename": "a.exr",
     "film.outputs.2.type": "AVG_SHADING_NORMAL", "film.outputs.2.filename": "n.exr",
     "film.imagepipelines.0.0.type": "TONEMAP_LINEAR", "film.imagepipelines.0.0.scale": 1.0,
     "film.imagepipelines.1.0.type": "INTEL_OIDN",
     "film.imagepipelines.2.0.type": "INTEL_OIDN", "film.imagepipelines.2.0.sharpness": 0.0,
     "film.outputs.3.type": "RGB_IMAGEPIPELINE", "film.outputs.3.index": 0, "film.outputs.3.filename": "p0.exr",
     "film.outputs.4.type": "RGB_IMAGEPIPELINE", "film.outputs.4.index": 1, "film.outputs.4.filename": "p1.exr",
     "film.outputs.5.type": "RGB_IMAGEPIPELINE", "film.outputs.5.index": 2, "film.outputs.5.filename": "p2.exr"}
props = pyluxcore.Properties()
for k, v in p.items():
    props.Set(pyluxcore.Property(k, v))
session = pyluxcore.RenderSession(pyluxcore.RenderConfig(props, scene))
session.Start()
while not session.HasDone():
    time.sleep(0.2); session.UpdateStats()
session.Stop()
film = session.GetFilm()
imgs = []
for i in range(3):
    buf = np.zeros((H, W, 3), dtype=np.float32)
    film.GetOutputFloat(pyluxcore.FilmOutputType.RGB_IMAGEPIPELINE, buf, i)
    imgs.append(buf.astype(np.float64))
raw, dflt, s0 = imgs
pred = s0 + 0.1 * (raw - s0)
den = np.abs(dflt - s0).mean()
print("mean |default - sharp0| =", den, " mean raw", raw.mean())
print("max |default - (s0 + 0.1 (raw - s0))| =", np.abs(dflt - pred).max(), " relative to |default - s0| mean:", np.abs(dflt - pred).mean() / max(den, 1e-12))
fit = ((dflt - s0) * (raw - s0)).sum() / ((raw - s0) ** 2).sum()
print("least-squares s in default = s0 + s (raw - s0):", fit)
