"""The glass layer (BL-157; plan 2026-12-08 Task 4, spike D1 in docs/audit/white-point/glass-spike/report.md): every
material drawn as glass carries `materials.GLASS_ID`, the film's MATERIAL_ID output marks the pixels whose nearest hit is
glass, and the white point leaves them out. A real LuxCore scene on the CPU: a window over a sunlit saturated-green lawn,
with an unlit panel and a stop-glass pane, so the glass layer is read beside both existing masks."""
import time
from pathlib import Path

import numpy as np
import pyluxcore
import pytest

from sunroom_render import colorimetry, devices, engine, materials, white_point
from sunroom_render.config import load_config
from sunroom_render.devices import DeviceInfo, Probe
from sunroom_render.engine import RenderJob, RenderRequest, _Halts

TUNABLES = load_config().tunables
WIDTH, HEIGHT = 128, 96
SAMPLES = 64  # Standard's samples: the MATERIAL_ID layer reads about 0.83 of the glass at 16 and 0.99 at 64 (spike D1)
TRUTH_ID = 4250  # the object id of the one opaque object a truth render reads
# A light green lawn: the real grass mean (0.078, 0.135, 0.011) blends through the glass to an ALBEDO whose blue is under
# `tone.albedoFloor`, so 9 of 10 glass pixels leave W_d by the floor alone; this one keeps most of them in, as the pendant's
# door does (15,117 of its 27,955 green pixels pass the floor, spike D2)
GREEN = (0.25, 0.45, 0.12)
GLASS = {"pbrMetallicRoughness": {"baseColorFactor": [0.82, 0.82, 0.82, 1.0]},
         "extensions": {"KHR_materials_transmission": {"transmissionFactor": 1.0}}}


def quad(scene, values, name, corners, material, object_id=None):
    scene.DefineMesh(name, corners, [(0, 1, 2), (0, 2, 3)], None, None, None, None)
    values |= {f"scene.objects.{name}.shape": name, f"scene.objects.{name}.material": material}
    if object_id is not None:
        values[f"scene.objects.{name}.id"] = object_id


def pane(scene, values, name, x0, x1, z0, z1, y, material, object_id=None):
    """A thin box's two big faces, outward normals, as SH3D exports a pane."""
    quad(scene, values, f"{name}f", [(x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1)], material, object_id)
    quad(scene, values, f"{name}b", [(x0, y + 0.01, z0), (x0, y + 0.01, z1), (x1, y + 0.01, z1), (x1, y + 0.01, z0)],
         material, object_id)


def glazed_scene(truth: bool = False) -> pyluxcore.Scene:
    """A 6 x 6 x 3 m room, the camera looking at a 3 x 2.2 m window over the lawn, sun and sky2; an unlit panel and a
    stop-glass pane on the far wall. `truth` draws the window opaque with TRUTH_ID instead of glass."""
    scene, values = pyluxcore.Scene(), {}
    values |= {"scene.materials.wall.type": "matte", "scene.materials.wall.kd": [0.8, 0.8, 0.8],
               "scene.materials.grass.type": "matte", "scene.materials.grass.kd": list(GREEN),
               "scene.materials.truth.type": "matte", "scene.materials.truth.kd": [0.5, 0.5, 0.5],
               "scene.materials.unlit.type": "matte", "scene.materials.unlit.kd": [0.0] * 3,
               "scene.materials.unlit.emission": [0.2, 0.4, 0.9],
               "scene.materials.unlit.emission.gain": [materials.UNLIT_GAIN] * 3,
               "scene.materials.unlit.id": materials.UNLIT_ID}
    values |= materials.material_props("glass", GLASS, {}, TUNABLES)  # the renderer's own glass, its id included
    values |= materials.stop_glass_props("stopglass", [0.9] * 3, [0.9] * 3)
    for name, corners in {"floor": [(-3, -3, 0), (3, -3, 0), (3, 3, 0), (-3, 3, 0)],
                          "ceil": [(-3, -3, 3), (-3, 3, 3), (3, 3, 3), (3, -3, 3)],
                          "back": [(-3, -3, 0), (-3, -3, 3), (3, -3, 3), (3, -3, 0)],
                          "left": [(-3, -3, 0), (-3, 3, 0), (-3, 3, 3), (-3, -3, 3)],
                          "right": [(3, -3, 0), (3, -3, 3), (3, 3, 3), (3, 3, 0)]}.items():
        quad(scene, values, name, corners, "wall")
    for name, (x0, x1, z0, z1) in {"fl": (-3, -1.5, 0, 3), "fr": (1.5, 3, 0, 3), "fb": (-1.5, 1.5, 0, 0.3),
                                    "ft": (-1.5, 1.5, 2.5, 3)}.items():
        quad(scene, values, name, [(x0, 3, z0), (x1, 3, z0), (x1, 3, z1), (x0, 3, z1)], "wall")
    pane(scene, values, "win", -1.5, 1.5, 0.3, 2.5, 2.995, "truth" if truth else "glass", TRUTH_ID if truth else None)
    quad(scene, values, "lawn", [(-60, 3.02, 0), (60, 3.02, 0), (60, 80, 0), (-60, 80, 0)], "grass")
    quad(scene, values, "panel", [(1.7, 2.98, 0.6), (2.6, 2.98, 0.6), (2.6, 2.98, 1.5), (1.7, 2.98, 1.5)], "unlit")
    pane(scene, values, "stop", -2.6, -1.7, 1.4, 2.3, 2.7, "stopglass", materials.STOP_GLASS_ID)
    values |= {"scene.camera.type": "perspective", "scene.camera.lookat.orig": [0.0, -2.0, 1.4],
               "scene.camera.lookat.target": [0.0, 3.0, 1.2], "scene.camera.up": [0.0, 0.0, 1.0],
               "scene.camera.fieldofview": 70.0,
               "scene.lights.sun.type": "sun", "scene.lights.sun.dir": [0.3, 1.0, 1.2], "scene.lights.sun.turbidity": 2.2,
               "scene.lights.sky.type": "sky2", "scene.lights.sky.dir": [0.3, 1.0, 1.2], "scene.lights.sky.turbidity": 2.2}
    props = pyluxcore.Properties()
    for name, value in values.items():
        props.Set(pyluxcore.Property(name, value))
    scene.Parse(props)
    return scene


def render(folder: Path, scene, extra: list[tuple[str, int]], reader, glass: bool):
    """A CPU job's own settings (RenderJob._settings: unlit outputs, `glass`'s output) plus the `extra` outputs (type,
    id) numbered after them, rendered to its halt."""
    probe = Probe(luxcore=pyluxcore.Version(), devices=[DeviceInfo("cpu", "CPU", 0, None)], optix=False, notes=[])
    job = RenderJob(RenderRequest(folder / "room.sh3d_render.json"), lambda event: None, load_config(), probe)
    settings = job._settings(folder, WIDTH, HEIGHT, _Halts(SAMPLES, None, 8), None, False, True, True, glass=glass)
    first = len(settings.GetAllUniqueSubNames("film.outputs"))
    for number, (kind, ident) in enumerate(extra, first):
        for key, value in (("type", kind), ("id", ident), ("filename", str(folder / f"extra-{number}.exr"))):
            settings.Set(pyluxcore.Property(f"film.outputs.{number}.{key}", value))
    session = pyluxcore.RenderSession(pyluxcore.RenderConfig(settings, scene))
    session.Start()
    began = time.monotonic()
    while not session.HasDone() and time.monotonic() - began < 300:
        time.sleep(0.05)
        session.UpdateStats()
    session.Stop()
    return reader(session.GetFilm())


@pytest.fixture(scope="module")
def glazed(tmp_path_factory):
    devices.init_luxcore()
    folder = tmp_path_factory.mktemp("glazed")

    def read_truth(film):
        mask = np.empty((HEIGHT, WIDTH), dtype=np.float32)
        film.GetOutputFloat(pyluxcore.FilmOutputType.OBJECT_ID_MASK, mask, 0)
        return mask[::-1].copy()
    truth = render(folder, glazed_scene(truth=True), [("OBJECT_ID_MASK", TRUTH_ID)], read_truth, glass=False)

    def read_all(film):
        return engine.read_light_layers(film, glass=True), engine.read_unlit_layers(film)
    light, (unlit_mask, _) = render(folder, glazed_scene(), [("OBJECT_ID_MASK", materials.STOP_GLASS_ID)], read_all,
                                    glass=True)
    return truth, light, unlit_mask


def test_AC_13_1_the_glass_layer_reads_the_window(glazed):
    truth, light, unlit_mask = glazed
    window, elsewhere = truth >= 0.99, truth <= 0.01
    assert window.sum() > 1000 and elsewhere.sum() > 1000
    assert light.glass.shape == (HEIGHT, WIDTH) and light.glass.dtype == np.float32
    assert light.glass[window].mean() >= 0.95
    assert light.glass[elsewhere].mean() <= 0.05
    assert unlit_mask.max() > 0.99  # the unlit layers still read beside it


def test_AC_13_1_the_glass_layer_takes_the_lawns_green_out_of_w_d(glazed):
    """W_d with the glass left out is the sun's light through the window (Duv about +0.0013 here), and the lawn seen
    through the glass made it greener (measured on the CPU: +0.0037 with the glass, +0.0013 without)."""
    _, light, unlit_mask = glazed

    def direct_white(glass):
        return white_point.meter(light.direct, light.albedo, light.emission, light.direct + light.indirect, None,
                                 unlit_mask, TUNABLES, indirect=light.indirect, daylight=True,
                                 glass_mask=glass).white_direct
    masked, unmasked = colorimetry.cct_duv(direct_white(light.glass))[1], colorimetry.cct_duv(direct_white(None))[1]
    assert masked < 0.002
    assert unmasked > masked + 0.0015  # the blend: green through the glass


def test_AC_13_1_a_sample_starved_glass_layer_is_closed():
    """Final review, Important 1: at a few samples MATERIAL_ID misses 11 to 42 % of the glass pixels (spike D1), and a
    missed pixel would stay in W at full weight, so in a mostly-glass view the leaks decide W. The layer is closed with
    a 3 x 3 maximum: every glass pixel of a thinned region is masked again, and nothing beyond a one-pixel rim."""
    import numpy as np
    from sunroom_render.engine import close_glass_layer

    rng = np.random.default_rng(7)
    truth = np.zeros((48, 64), dtype=np.float32)
    truth[10:40, 8:56] = 1
    thinned = truth * (rng.random(truth.shape) > 0.15)
    closed = close_glass_layer(thinned)
    assert closed.dtype == np.float32 and closed.shape == truth.shape
    assert closed[truth == 1].min() == 1
    rim = np.zeros_like(truth, dtype=bool)
    rim[9:41, 7:57] = True
    assert not closed[~rim].any()
    np.testing.assert_array_equal(close_glass_layer(np.zeros((4, 5), np.float32)), np.zeros((4, 5), np.float32))
