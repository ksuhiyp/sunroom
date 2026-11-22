"""Pins LuxCore's ALBEDO, DIRECT_DIFFUSE and EMISSION film outputs, on which the white point (spec §5.2) stands: at a
lit, non-dark pixel DIRECT_DIFFUSE / ALBEDO is the colour of the light that reached it straight from a source (the
surface's own colour divided out), DIRECT_DIFFUSE is part of the radiance, and EMISSION is 0 where no source is seen.
No product code: this checks pyluxcore 2.10.1 itself, on the CPU (Plan 3 Task 1)."""
import json
import time

import numpy as np
import pyluxcore

import fixturegen
from sunroom_render import engine
from sunroom_render.config import load_config

CONFIG = load_config()
LAMP_COLOUR = np.array([1.0, 0.5, 0.25])  # a warm lamp, far from white, so a wrong ratio cannot pass by luck
REC709_Y = np.array([0.2126, 0.7152, 0.0722])  # IEC 61966-2-1 luminance weights of linear Rec. 709
SPP = 64
WIDTH, HEIGHT = 128, 96
ALBEDO_FLOOR = 0.05  # the white point's floor on the albedo's lowest channel (plan: tone.albedoFloor)
LIT_SHARE = 0.01  # a pixel counts when Y(S) is above this share of its 99th percentile
CHROMA_TOLERANCE = 0.03  # relative, per channel


def _render(path):
    pkg = engine.parse_package(engine.read_package(path))
    scene, _ = engine.build_scene(pkg, path.parent, CONFIG)
    values = {"renderengine.type": "PATHCPU", "sampler.type": "SOBOL", "batch.haltspp": SPP,
              "film.width": WIDTH, "film.height": HEIGHT}
    for index, kind in enumerate(("RGB", "ALBEDO", "DIRECT_DIFFUSE", "EMISSION")):
        values |= {f"film.outputs.{index}.type": kind,
                   f"film.outputs.{index}.filename": str(path.parent / f"{kind.lower()}.exr")}
    settings = pyluxcore.Properties()
    for name, value in values.items():
        settings.Set(pyluxcore.Property(name, value))
    session = pyluxcore.RenderSession(pyluxcore.RenderConfig(settings, scene))
    session.Start()
    while not session.HasDone():
        time.sleep(0.05)
        session.UpdateStats()
    session.Stop()
    film = session.GetFilm()
    layers = {}
    for kind in ("RGB", "ALBEDO", "DIRECT_DIFFUSE", "EMISSION"):
        layer = np.empty((HEIGHT, WIDTH, 3), dtype=np.float32)
        film.GetOutputFloat(getattr(pyluxcore.FilmOutputType, kind), layer)
        layers[kind] = layer
    return layers


def test_AC_31_3_direct_diffuse_over_albedo_is_the_lamps_colour(tmp_path):
    path = fixturegen.make_package(tmp_path / "job", sun=False, width=WIDTH, height=HEIGHT)
    render = json.loads(path.read_text(encoding="utf-8"))
    render["lights"]["point"][0]["color"] = LAMP_COLOUR.tolist()
    path.write_text(json.dumps(render), encoding="utf-8")

    layers = _render(path)
    rgb, albedo, direct, emission = (layers[k] for k in ("RGB", "ALBEDO", "DIRECT_DIFFUSE", "EMISSION"))
    y_direct = direct @ REC709_Y
    used = (albedo.min(axis=-1) > ALBEDO_FLOOR) & (y_direct > LIT_SHARE * np.percentile(y_direct, 99))
    assert used.sum() > 100, used.sum()

    light = direct[used] / albedo[used]
    chroma = light / (light @ REC709_Y)[:, None]
    expected = LAMP_COLOUR / (LAMP_COLOUR @ REC709_Y)
    median = np.median(chroma, axis=0)
    print(f"median (S/A)/Y {median} against {expected} over {used.sum()} pixels")
    assert np.all(np.abs(median / expected - 1) <= CHROMA_TOLERANCE), (median, expected)
    assert y_direct.mean() <= (rgb @ REC709_Y).mean()
    assert np.all(emission[used] == 0)
