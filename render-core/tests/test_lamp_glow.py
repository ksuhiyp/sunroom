# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""AC-11-4, TH-50: lamps that are on glow for the camera only ("keep-glow", Plan 4 spec section 12). Every
`lights.point[]` entry stays the sphere light renderer 0.4.0 made of it; a cover's glass is hidden from the camera, which
sees a glow on the glass the light leaves through, and a bulb-kind source shows a small bulb (or the mesh it sits on)
glowing for the camera. The glow lights nothing.

Renders are CPU (PATHCPU) night fixtures seen from a camera that sees the lamp (pre-flight F8), through this module's own
`render_layers` (F9: a fixed seed, no white sky, the light layers the meter reads, the product's night clamp).
`test_scene_loader.render_rgb` stays as it is. Every bar is read from config/tunables.json (F18)."""
import copy
import dataclasses
import io
import time
from pathlib import Path

import numpy as np
import pyluxcore
import pytest
from PIL import Image

import fixturegen
from sunroom_render import engine, lamps, scene_loader, white_point
from sunroom_render.colorimetry import REC709_Y, delta_uv
from sunroom_render.config import load_config
from sunroom_render.contract import Package, load_package
from sunroom_render.glb import Gltf, Primitive
from sunroom_render.materials import decode_image, material_props
from sunroom_render.scene_loader import GLOW_OFFSET_M, build_scene

CONFIG = load_config()
TUNABLES = CONFIG.tunables
CHANGE_MAX = TUNABLES["checks"]["lampLightChangeFixtureMax"]
LAMP_OBJECT = "pieceOfFurniture-lamp-1"
GLOW_SAMPLES = 64  # what the camera sees of a glow: EMISSION is exact, it needs few samples
ROOM_SAMPLES = 1024  # the room's light at 64 x 48 (Task 7 Step 1: `checks.lampLightChangeFixtureMax` holds at this)
MIRROR_SIZE = (160, 120)  # the mirror test's image: the lamp in the mirror is a few pixels across
MIRROR_SAMPLES = 256
SEED = 7  # LuxCore's `renderengine.seed` for every render (PATHCPU is not repeatable across runs even so)
# The patches of [TH-50] in LAMP_CAMERA's 64 x 48 view (Task 7 Step 1): the floor under the lamp, right across the image,
# and the far (south) wall either side of the window
FLOOR_PATCH = (slice(38, 48), slice(8, 56))
WALL_PATCH = np.zeros((fixturegen.HEIGHT, fixturegen.WIDTH), dtype=bool)
WALL_PATCH[10:32, 2:22] = WALL_PATCH[10:32, 42:62] = True
# A camera 0.73 m from the lamp, looking at it: the 16 cm globe is about 20 pixels across, so its middle pixels are
# all glow
GLOW_CAMERA = {"position": (2.0, 2.7, 2.1), "forward": (0.0, -0.7, 0.2), "fov_deg": 40.0}
# A camera under the shade, looking up at the source through the open bottom: the source is the middle pixel
UP_CAMERA = {"position": (2.0, 2.6, 1.6), "forward": (0.0, -0.6, 0.7), "fov_deg": 40.0}
RED_GLASS = (0.9, 0.2, 0.1)  # Review Focus 5: a glass that passes this per channel
GLOBE_RADIUS_M = 0.08  # fixturegen's glass globes
SAME_GLOW_REL = 0.01  # two renders of one glow agree to this in EMISSION (measured within 0.16 %)


def with_glow(glow: int, **lamps_changes):
    tunables = copy.deepcopy(TUNABLES)
    tunables["lamps"].update(glow=glow, **lamps_changes)
    return dataclasses.replace(CONFIG, tunables=tunables)


GLOW_ON, GLOW_OFF = with_glow(1), with_glow(0)


def lamp_package(tmp_path, body, camera=fixturegen.LAMP_CAMERA, **options) -> Package:
    """The night fixture with `body` round its light, seen from `camera`, loaded."""
    return load_package(fixturegen.make_package(tmp_path / "package", sun=False, lamp_body=body, camera=camera, **options))


def lamp_primitives(pkg):
    (obj,) = [o for o in pkg.render["objects"] if o["id"] == LAMP_OBJECT]
    return [i for i, p in enumerate(pkg.gltf.primitives) if p.node in obj["nodes"]]


def properties(pkg, work, config):
    """name -> value of every property of the built scene, the ids LuxCore hands out left out."""
    scene, stats = build_scene(pkg, work, config)
    props = scene.ToProperties()
    return {name: props.Get(name).GetString() for name in props.GetAllNames() if not name.endswith(".id")}, stats


def render_layers(pkg, work, config, samples, seed=SEED):
    """RGB, EMISSION, ALBEDO and DIRECT_DIFFUSE of `pkg` (top row first), PATHCPU, at `samples` per pixel, LuxCore seed
    `seed`, with the product's firefly clamp for the package's sun (`engine.radiance_clamp`), no sky added."""
    scene, _ = build_scene(pkg, work, config)
    width, height = pkg.render["image"]["width"], pkg.render["image"]["height"]
    kinds = ("RGB", "EMISSION", "ALBEDO", "DIRECT_DIFFUSE")
    values = {"renderengine.type": "PATHCPU", "sampler.type": "SOBOL", "batch.haltspp": samples, "renderengine.seed": seed,
              "film.width": width, "film.height": height,
              "path.clamping.variance.maxvalue": engine.radiance_clamp(config.tunables,
                                                                      pkg.render["environment"]["sun"]["enabled"])}
    for number, kind in enumerate(kinds):
        values |= {f"film.outputs.{number}.type": kind, f"film.outputs.{number}.filename": str(work / f"{kind}.exr")}
    settings = pyluxcore.Properties()
    for name, value in values.items():
        settings.Set(pyluxcore.Property(name, value))
    session = pyluxcore.RenderSession(pyluxcore.RenderConfig(settings, scene))
    session.Start()
    while not session.HasDone():
        time.sleep(0.01)
        session.UpdateStats()
    session.Stop()
    film, layers = session.GetFilm(), {}
    for kind in kinds:
        layer = np.zeros((height, width, 3), dtype=np.float32)
        film.GetOutputFloat(getattr(pyluxcore.FilmOutputType, kind), layer)
        layers[kind] = layer[::-1]  # LuxCore's rows run bottom-up
    return layers


def luminance(rgb):
    return rgb @ REC709_Y


def room_ratios(tmp_path, pkg):
    """Y of each [TH-50] patch, glow on over glow off."""
    on = luminance(render_layers(pkg, tmp_path, GLOW_ON, ROOM_SAMPLES)["RGB"])
    off = luminance(render_layers(pkg, tmp_path, GLOW_OFF, ROOM_SAMPLES, seed=SEED + 1)["RGB"])
    return {"floor": on[FLOOR_PATCH].mean() / off[FLOOR_PATCH].mean(), "wall": on[WALL_PATCH].mean() / off[WALL_PATCH].mean()}


def glows_of(pkg, tunables=TUNABLES):
    plans, covers = lamps.plan_lamps(pkg, tunables)
    return plans, covers, lamps.plan_glows(pkg, plans, covers, tunables)


def floats(text):
    return [float(x) for x in text.split()]


def glow_objects(props):
    """The objects `_add_lamps` added (glow shells `g...`, sphere bulbs `b...`), by name, sorted."""
    return sorted(name.split(".")[2] for name in props
                  if name.startswith(("scene.objects.g", "scene.objects.b")) and name.endswith(".material"))


# -- a cover: its glass hidden from the camera, a glow in its place, the sphere light kept -------------------------------

def test_AC_11_4_a_lamp_inside_glass_glows_for_the_camera_and_keeps_its_sphere_light(tmp_path):
    pkg = lamp_package(tmp_path, "glass", camera=GLOW_CAMERA, lamp_glass_colour=(0.9, 0.8, 0.7))
    (globe,) = lamp_primitives(pkg)
    light = pkg.render["lights"]["point"][0]
    props, stats = properties(pkg, tmp_path, GLOW_ON)
    assert props["scene.lights.p0.type"] == "sphere"  # the room's light: the sphere as renderer 0.4.0 makes it
    assert float(props["scene.lights.p0.power"]) == pytest.approx(light["power_W"])
    assert props[f"scene.objects.o{globe}.camerainvisible"] == "1"  # the glass stays for every other ray
    assert props[f"scene.materials.{props[f'scene.objects.o{globe}.material']}.type"] == "archglass"  # drawn as before
    for side in "fb":  # the glow, outside and inside the glass: every ray leaves the closed globe, through its glass
        material = f"scene.materials.g{globe}{side}"
        assert floats(props[f"{material}.emission"]) == pytest.approx([0.9, 0.8, 0.7])  # color (white) x kt
        assert float(props[f"{material}.emission.power"]) == pytest.approx(light["power_W"])
        assert props[f"{material}.emission.directlightsampling.type"] == "DISABLED"  # never sampled as a light
        assert all(props[f"{material}.visibility.indirect.{kind}.enable"] == "0" for kind in ("diffuse", "glossy", "specular"))
        assert props[f"{material}.transparency.shadow"] == "1" and floats(props[f"{material}.kd"]) == [0, 0, 0]
    assert (stats.lamp_covers, stats.lamp_bulbs, stats.point_lights) == (1, 0, 1)
    emission = luminance(render_layers(pkg, tmp_path, GLOW_ON, GLOW_SAMPLES)["EMISSION"])
    assert emission[22:26, 30:34].min() > 0  # the middle of the globe glows


def test_AC_11_4_cover_triangles_face_away_from_the_source(tmp_path):
    """The glow's triangles are wound away from their nearest source (F25: two separate globes each from its own), and
    its two shells sit GLOW_OFFSET_M out from the glass facing out and in from it facing in."""
    pkg = lamp_package(tmp_path, "two-globes", lamp_sources=2)
    sources = np.array([light["position"] for light in pkg.render["lights"]["point"]])
    _, _, glows = glows_of(pkg)
    assert [g.primitive for g in glows] == lamp_primitives(pkg) and all(not g.bulb for g in glows)
    for glow in glows:
        positions = pkg.gltf.primitives[glow.primitive].positions.astype(np.float64)
        corners = positions[glow.indices]
        normals = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
        centres = corners.mean(axis=1)
        nearest = sources[((centres[:, None] - sources[None]) ** 2).sum(axis=2).argmin(axis=1)]
        assert np.all(np.einsum("ij,ij->i", normals, centres - nearest) > 0)
        (front, front_faces), (back, back_faces) = scene_loader._glow_shells(pkg.gltf.primitives[glow.primitive].positions,
                                                                            glow.indices)
        for shell, faces, outward in ((front, front_faces, 1), (back, back_faces, -1)):
            shell = shell.astype(np.float64)
            tri = shell[faces]
            facing = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
            middle = tri.mean(axis=1)
            source = sources[((middle[:, None] - sources[None]) ** 2).sum(axis=2).argmin(axis=1)]
            assert np.all(outward * np.einsum("ij,ij->i", facing, middle - source) > 0)
            own = sources[((shell[:, None] - sources[None]) ** 2).sum(axis=2).argmin(axis=1)]  # each globe's source
            radius = np.linalg.norm(shell - own, axis=1)
            assert radius == pytest.approx(GLOBE_RADIUS_M + outward * GLOW_OFFSET_M, abs=2e-5)


def test_AC_11_4_nested_glass_glows_once_on_the_glass_the_light_leaves(tmp_path):
    """Two shells of glass round one light: only the outer one, which the light leaves through, glows; the inner one stays
    as drawn (the camera meets the outer glow first, which stops it), so the camera sees one glow, as bright as one globe's,
    neither hidden by the outer glass nor added to it."""
    double = lamp_package(tmp_path / "double", "double-glass", camera=GLOW_CAMERA)
    inner, outer = lamp_primitives(double)
    _, _, glows = glows_of(double)
    assert [(g.primitive, g.power_W) for g in glows] == [(outer, pytest.approx(double.render["lights"]["point"][0]["power_W"]))]
    props, _ = properties(double, tmp_path / "double", GLOW_ON)
    assert props[f"scene.objects.o{outer}.camerainvisible"] == "1" and props[f"scene.objects.o{inner}.camerainvisible"] == "0"
    single = lamp_package(tmp_path / "single", "glass", camera=GLOW_CAMERA)
    seen = [luminance(render_layers(pkg, tmp_path / name, GLOW_ON, GLOW_SAMPLES)["EMISSION"])[22:26, 30:34]
            for name, pkg in (("double", double), ("single", single))]
    # one glow as bright as one globe's: a doubled glow would be twice it, a hidden one 0 (the night clamp moves a pixel's
    # EMISSION by a few tenths of a percent from render to render)
    assert seen[0].min() > 0 and seen[0] == pytest.approx(seen[1], rel=SAME_GLOW_REL)


# -- bulbs ---------------------------------------------------------------------------------------------------------------

def test_AC_11_4_a_bulb_glows_inside_its_shade_and_never_touches_it(tmp_path):
    pkg = lamp_package(tmp_path, "shade", camera=UP_CAMERA)
    (plan,), _, glows = glows_of(pkg)
    assert plan.kind == lamps.BULB and not plan.bulb_mesh and not glows
    assert plan.bulb_radius_m < plan.nearest_m  # r < d: it fits inside its body
    light = pkg.render["lights"]["point"][0]
    positions, indices = lamps.icosphere(light["position"], plan.bulb_radius_m, TUNABLES["lamps"]["bulbSubdivisions"])
    assert len(indices) == 20 * 4 ** TUNABLES["lamps"]["bulbSubdivisions"]
    assert np.linalg.norm(positions - np.asarray(light["position"]), axis=1) == pytest.approx(plan.bulb_radius_m, rel=1e-5)
    props, stats = properties(pkg, tmp_path, GLOW_ON)
    assert props["scene.objects.b0.material"] == "b0" and props["scene.lights.p0.type"] == "sphere"
    assert float(props["scene.materials.b0.emission.power"]) == pytest.approx(light["power_W"])
    assert floats(props["scene.materials.b0.emission"]) == pytest.approx(light["color"])
    assert (stats.lamp_covers, stats.lamp_bulbs) == (0, 1)
    emission = luminance(render_layers(pkg, tmp_path, GLOW_ON, GLOW_SAMPLES)["EMISSION"])
    height, width = emission.shape
    assert emission[height // 2 - 1:height // 2 + 1, width // 2 - 1:width // 2 + 1].min() > 0  # the source's pixel


def test_AC_11_4_a_source_sitting_on_its_bulb_mesh_makes_that_mesh_glow(tmp_path):
    pkg = lamp_package(tmp_path, "sits-on", camera=GLOW_CAMERA)
    (ball,) = lamp_primitives(pkg)
    light = pkg.render["lights"]["point"][0]
    (plan,), _, (glow,) = glows_of(pkg)
    assert plan.bulb_mesh == (ball,) and plan.bulb_radius_m is None
    assert (glow.primitive, glow.bulb, glow.sources) == (ball, True, (0,))
    assert len(glow.indices) == len(pkg.gltf.primitives[ball].indices)  # the whole mesh glows
    props, stats = properties(pkg, tmp_path, GLOW_ON)
    assert props[f"scene.objects.o{ball}.camerainvisible"] == "1" and "scene.objects.b0.material" not in props  # no sphere
    assert float(props[f"scene.materials.g{ball}f.emission.power"]) == pytest.approx(light["power_W"])
    assert (stats.lamp_covers, stats.lamp_bulbs) == (0, 1)
    emission = luminance(render_layers(pkg, tmp_path, GLOW_ON, GLOW_SAMPLES)["EMISSION"])
    assert np.count_nonzero(emission > 0) >= 9


def test_AC_11_4_two_sources_on_one_bulb_mesh_give_it_one_glow(tmp_path):
    pkg = lamp_package(tmp_path, "sits-on", lamp_sources=2)
    (ball,) = lamp_primitives(pkg)
    plans, _, glows = glows_of(pkg)
    assert [p.bulb_mesh for p in plans] == [(ball,), (ball,)]
    (glow,) = glows
    assert glow.sources == (0, 1) and glow.power_W == pytest.approx(sum(l["power_W"] for l in pkg.render["lights"]["point"]))
    props, stats = properties(pkg, tmp_path, GLOW_ON)
    assert glow_objects(props) == [f"g{ball}b", f"g{ball}f"]  # one glow: its two shells
    assert stats.lamp_bulbs == 2


def test_AC_11_4_glass_that_is_one_sources_bulb_and_anothers_cover_glows_once_as_the_bulb(tmp_path):
    """Mixed sources in one lamp: source 0 sits on a glass ball (its bulb), source 1 stands in its middle (a cover of that
    same glass). One rule: a mesh a source sits on is that source's bulb first, so the ball glows once, as source 0's
    bulb, wound away from its own centre; the cover leaves it out."""
    pkg = lamp_package(tmp_path, "sits-on", lamp_sources=2)
    (ball,) = lamp_primitives(pkg)
    pkg.gltf.primitives[ball].material = [m["name"] for m in pkg.gltf.json["materials"]].index("lampglass")
    lights = pkg.render["lights"]["point"]
    lights[0]["position"] = list(fixturegen.LAMP)  # on the ball's top
    lights[1]["position"] = [fixturegen.LAMP[0], fixturegen.LAMP[1], fixturegen.LAMP[2] - 0.024]  # in its middle
    plans, covers, glows = glows_of(pkg)
    assert (plans[0].kind, plans[0].bulb_mesh) == (lamps.BULB, (ball,))
    assert plans[1].kind == lamps.COVER and [c.primitives for c in covers] == [(ball,)]
    (glow,) = glows
    assert (glow.primitive, glow.bulb, glow.sources) == (ball, True, (0,))
    assert np.array_equal(glow.indices, plans[0].bulb_rewound[0].indices)
    _, stats = properties(pkg, tmp_path, GLOW_ON)
    assert (stats.lamp_covers, stats.lamp_bulbs) == (0, 1)


# -- what does not glow ----------------------------------------------------------------------------------------------------

def test_AC_11_4_a_light_without_a_body_stays_an_invisible_sphere(tmp_path):
    pkg = load_package(fixturegen.make_package(tmp_path / "package"))  # the default fixture: a light with no body
    on, stats = properties(pkg, tmp_path, GLOW_ON)
    off, _ = properties(pkg, tmp_path, GLOW_OFF)
    assert on == off and (stats.lamp_covers, stats.lamp_bulbs) == (0, 0)


@pytest.mark.parametrize("change", [{"power_W": 0.0}, {"color": [0.0, 0.0, 0.0]}], ids=["0 W", "black"])
def test_AC_11_4_a_lamp_at_0_w_or_black_glows_nothing(tmp_path, change):
    pkg = lamp_package(tmp_path, "glass", camera=GLOW_CAMERA)
    pkg.render["lights"]["point"][0].update(change)
    props, stats = properties(pkg, tmp_path, GLOW_ON)
    assert not glow_objects(props)
    assert (stats.lamp_covers, stats.lamp_bulbs) == (0, 0)
    assert np.all(render_layers(pkg, tmp_path, GLOW_ON, GLOW_SAMPLES)["EMISSION"] == 0)


def test_AC_11_4_a_light_entry_without_an_object_id_has_no_body(tmp_path):
    """A hand-made package (the scene loader's own tests write them) may name no object for a light: it has no body, and
    stays an invisible sphere light."""
    pkg = lamp_package(tmp_path, "glass")
    del pkg.render["lights"]["point"][0]["objectId"]
    (plan,), covers, glows = glows_of(pkg)
    assert (plan.kind, covers, glows) == (lamps.NONE, [], [])
    props, stats = properties(pkg, tmp_path, GLOW_ON)
    assert not glow_objects(props) and props["scene.lights.p0.type"] == "sphere" and stats.lamp_covers == 0


def test_AC_11_4_a_lamp_body_without_its_light_entry_does_not_glow(tmp_path):
    """The exporter writes no `lights.point[]` entry for a light on a hidden level or at power 0: its body is plain
    geometry, drawn as renderer 0.4.0 draws it."""
    pkg = lamp_package(tmp_path, "glass")
    pkg.render["lights"]["point"] = []
    on, stats = properties(pkg, tmp_path, GLOW_ON)
    off, _ = properties(pkg, tmp_path, GLOW_OFF)
    assert on == off and (stats.lamp_covers, stats.lamp_bulbs) == (0, 0)


def test_AC_11_4_a_lamp_glass_that_is_a_mesh_light_is_left_to_the_mesh_light(tmp_path):
    pkg = lamp_package(tmp_path, "glass")
    (globe,) = lamp_primitives(pkg)
    prim = pkg.gltf.primitives[globe]
    pkg.render["lights"]["mesh"] = [{"objectId": LAMP_OBJECT, "node": prim.node, "material": prim.material,
                                     "power_W": 10.0, "color": [1.0, 1.0, 1.0], "visibleToCamera": True}]
    props, stats = properties(pkg, tmp_path, GLOW_ON)
    assert f"scene.objects.g{globe}f.material" not in props and props[f"scene.objects.o{globe}.material"] == f"e0_{globe}"
    assert any("mesh light" in note for note in stats.notes) and stats.lamp_covers == 0


# -- the switch ----------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("body", ["glass", "glass-opaque", "shade", "sits-on"])
def test_AC_11_4_glow_off_builds_the_scene_of_renderer_0_4_0(tmp_path, body, monkeypatch):
    """`lamps.glow` 0 adds nothing and plans nothing: every property of the scene is that of a build in which every
    source was planned as no lamp at all (renderer 0.4.0's lamps); and the glow, when on, leaves every light and every
    drawn material as they are."""
    pkg = lamp_package(tmp_path, body)
    off, off_stats = properties(pkg, tmp_path, GLOW_OFF)
    on, _ = properties(pkg, tmp_path, GLOW_ON)
    for prefix in ("scene.lights.", "scene.materials.m"):
        assert {k: v for k, v in on.items() if k.startswith(prefix)} == {k: v for k, v in off.items() if k.startswith(prefix)}
    unplanned = lambda pkg, tunables: ([lamps._unplanned(i, off=False)  # noqa: E731
                                        for i, _ in enumerate(pkg.render["lights"]["point"])], [])
    monkeypatch.setattr(lamps, "plan_lamps", unplanned)
    none, _ = properties(pkg, tmp_path, GLOW_ON)
    assert off == none and (off_stats.lamp_covers, off_stats.lamp_bulbs) == (0, 0)


# -- the room's light ------------------------------------------------------------------------------------------------------

GLASS_PLUS_OPAQUE_MISS = pytest.mark.xfail(strict=True, reason=(
    "LuxCore 2.10.1 has no surface that stops camera rays and lets bounced rays through (material visibility flags hide a "
    "light's emission only: the OpenCL Scene_Intersect passes a ray by volume priority, camerainvisible, alpha or shadow "
    "transparency alone), so the glow's black shells absorb the light the cap sends out through the band: floor 0.89, "
    "wall 0.95 at the night clamp. Example7's lamps keep the room within 0.4 %. Suhayb's call (Task 7 report)"))


@pytest.mark.parametrize("body", ["glass", pytest.param("glass-opaque", marks=GLASS_PLUS_OPAQUE_MISS), "shade", "bare"])
def test_AC_11_4_TH_50_each_lamp_lights_the_room_as_with_the_glow_off(tmp_path, body):
    ratios = room_ratios(tmp_path, lamp_package(tmp_path, body))
    print(f"TH-50 {body}: glow on / off {ratios}")
    assert all(abs(ratio - 1) <= CHANGE_MAX for ratio in ratios.values()), ratios


def test_AC_11_4_TH_50_two_sources_in_one_glass_globe_light_the_room_as_the_two_did(tmp_path):
    ratios = room_ratios(tmp_path, lamp_package(tmp_path, "glass", lamp_sources=2))
    print(f"TH-50 two sources: glow on / off {ratios}")
    assert all(abs(ratio - 1) <= CHANGE_MAX for ratio in ratios.values()), ratios


def test_AC_11_4_a_red_glass_globe_glows_red_and_lights_the_room_as_before(tmp_path):
    """Review Focus 5: the glow's colour is the source's colour times the glass's transmission per channel, and the wall
    keeps today's colour, glow on against glow off."""
    pkg = lamp_package(tmp_path, "glass", lamp_glass_colour=RED_GLASS)
    (globe,) = lamp_primitives(pkg)
    props, _ = properties(pkg, tmp_path, GLOW_ON)
    assert floats(props[f"scene.materials.g{globe}f.emission"]) == pytest.approx(RED_GLASS)
    on = render_layers(pkg, tmp_path, GLOW_ON, ROOM_SAMPLES)["RGB"][WALL_PATCH].mean(axis=0)
    off = render_layers(pkg, tmp_path, GLOW_OFF, ROOM_SAMPLES, seed=SEED + 1)["RGB"][WALL_PATCH].mean(axis=0)
    print(f"red glass: wall {on} glow on, {off} off, delta uv {delta_uv(on, off):.5f}")
    assert on[0] > 2 * on[1] and delta_uv(on, off) <= TUNABLES["checks"]["neutralWhiteDeltaUvMax"]


# -- the meter -------------------------------------------------------------------------------------------------------------

def metering(layers):
    return white_point.meter(layers["DIRECT_DIFFUSE"], layers["ALBEDO"], layers["EMISSION"], layers["RGB"], None, None,
                             TUNABLES)


def test_AC_11_4_a_glow_moves_neither_the_white_point_nor_the_exposure(tmp_path):
    """The glow is in LuxCore's EMISSION layer, so `white_point.light_mask` leaves its pixels out (spec section 5.4): the
    incident reading moves no more than the room's light may, and W not at all beyond [TH-49]'s bar."""
    pkg = lamp_package(tmp_path, "glass", lamp_glass_colour=(1.0, 0.8, 0.6))
    on = render_layers(pkg, tmp_path, GLOW_ON, ROOM_SAMPLES)
    off = render_layers(pkg, tmp_path, GLOW_OFF, ROOM_SAMPLES, seed=SEED + 1)
    glowing = luminance(on["EMISSION"]) > 0
    assert glowing.any() and not np.any(white_point.light_mask(on["DIRECT_DIFFUSE"], on["ALBEDO"], on["EMISSION"], None,
                                                               None, TUNABLES)[glowing])
    lit, dark = metering(on), metering(off)
    print(f"glow: reading on / off {lit.luminance / dark.luminance:.4f}, W delta uv {delta_uv(lit.white, dark.white):.5f}")
    assert abs(lit.luminance / dark.luminance - 1) <= CHANGE_MAX
    assert delta_uv(lit.white, dark.white) <= TUNABLES["checks"]["neutralWhiteDeltaUvMax"]


def test_AC_11_4_glowing_glass_seen_in_a_mirror_moves_neither_the_meter_nor_w(tmp_path):
    """Review Focus 1. The camera sees the lamp only in a mirror. The glow shows in no mirror: LuxCore can show an
    emission to mirror rays only by showing it to every path whose last bounce was a mirror, and diffuse -> mirror ->
    glow paths then lit the room with speckles (Task 7, measured), so the glow is invisible to every bounced ray and the
    mirror shows its shell black where renderer 0.4.0 showed clear glass. The incident reading moves no more than the
    room's light may and W not at all beyond [TH-49]'s bar."""
    width, height = MIRROR_SIZE
    pkg = lamp_package(tmp_path, "glass", camera=fixturegen.MIRROR_CAMERA, mirror=True, width=width, height=height,
                       lamp_glass_colour=(1.0, 0.8, 0.6))
    on = render_layers(pkg, tmp_path, GLOW_ON, MIRROR_SAMPLES)
    off = render_layers(pkg, tmp_path, GLOW_OFF, MIRROR_SAMPLES, seed=SEED + 1)
    assert np.all(on["EMISSION"] == 0)  # the camera does not see the lamp itself
    lit, dark = metering(on), metering(off)
    print(f"mirror: reading on / off {lit.luminance / dark.luminance:.4f}, W delta uv {delta_uv(lit.white, dark.white):.5f}")
    assert abs(lit.luminance / dark.luminance - 1) <= CHANGE_MAX
    assert delta_uv(lit.white, dark.white) <= TUNABLES["checks"]["neutralWhiteDeltaUvMax"]


# -- counts, glass, speed --------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("body, options, counts", [
    (None, {}, (0, 0)), ("glass", {}, (1, 0)), ("glass", {"lamp_sources": 2}, (1, 0)),
    ("two-globes", {"lamp_sources": 2}, (1, 0)),
    ("shade", {}, (0, 1)), ("bare", {}, (0, 1)), ("sits-on", {}, (0, 1)), ("glass-opaque", {}, (1, 0))])
def test_AC_11_4_scene_counts_know_the_covers_and_bulbs(tmp_path, body, options, counts):
    pkg = lamp_package(tmp_path, body, **options)
    for config, expected in ((GLOW_ON, counts), (GLOW_OFF, (0, 0))):
        _, stats = build_scene(pkg, tmp_path, config)
        assert (stats.lamp_covers, stats.lamp_bulbs) == expected
        assert stats.point_lights == len(pkg.render["lights"]["point"])  # every sphere light stays


def _png(mode="RGB") -> bytes:
    out = io.BytesIO()
    Image.new(mode, (2, 2), (200, 60, 40) if mode == "RGB" else 128).save(out, format="PNG")
    return out.getvalue()


GLASS_TABLE = [  # (name, material, texture image bytes or None)
    ("plain transmission", {"extensions": {"KHR_materials_transmission": {"transmissionFactor": 1}}}, None),
    ("half transmission", {"extensions": {"KHR_materials_transmission": {"transmissionFactor": 0.5}}}, None),
    ("with a volume", {"extensions": {"KHR_materials_transmission": {"transmissionFactor": 1}, "KHR_materials_volume": {}}},
     None),
    ("no transmission", {"extensions": {"KHR_materials_transmission": {"transmissionFactor": 0}}}, None),
    ("opaque", {}, None),
    ("a readable texture", {"extensions": {"KHR_materials_transmission": {"transmissionFactor": 1}}}, _png()),
    ("an unreadable texture", {"extensions": {"KHR_materials_transmission": {"transmissionFactor": 1}}}, b"corrupt"),
    ("a truncated texture", {"extensions": {"KHR_materials_transmission": {"transmissionFactor": 1}}}, _png()[:40]),
    ("a mirror", {"extensions": {"KHR_materials_transmission": {"transmissionFactor": 1}},
                  "extras": {"sh3d": {"kind": "mirror"}}}, None),
    ("unlit", {"extensions": {"KHR_materials_transmission": {"transmissionFactor": 1}, "KHR_materials_unlit": {}}}, None),
]


@pytest.mark.parametrize("name, mat, image", GLASS_TABLE, ids=[row[0] for row in GLASS_TABLE])
def test_AC_11_4_lamp_glass_is_what_the_renderer_draws_as_glass(tmp_path, name, mat, image):
    """Pre-flight F23: the planner's glass (`lamps._World.kt`) is exactly what `materials.material_props` draws as glass,
    the texture read as the scene loader reads it (`materials.decode_image`, the one shared test)."""
    mat = copy.deepcopy(mat)
    mat["pbrMetallicRoughness"] = {"baseColorFactor": [0.9, 0.8, 0.7, 1]}
    document = {"materials": [mat]}
    if image is not None:
        mat["pbrMetallicRoughness"]["baseColorTexture"] = {"index": 0}
        document |= {"textures": [{"source": 0}], "images": [{}]}
    gltf = Gltf(document, [], [image] if image is not None else [])
    pkg = Package({"lights": {"point": []}, "objects": []}, gltf, None)
    files = {0: tmp_path / "texture.png"} if image is not None and decode_image(image) is not None else {}
    drawn = material_props("m0", mat, files, TUNABLES)["scene.materials.m0.type"] in ("archglass", "glass")
    assert (lamps._World(pkg).kt(0) is not None) == drawn
    assert drawn == (name in ("plain transmission", "half transmission", "with a volume", "an unreadable texture",
                              "a truncated texture", "unlit"))


def test_AC_11_4_the_fast_ray_tests_find_what_the_plain_one_finds(tmp_path):
    """The glow's ray tests that skip most pairs (`_hits_from`, many origins; `_hits_binned`, many rays from one point)
    find exactly the hits of the cone-culled one, on a lamp body of glass and opaque parts."""
    pkg = lamp_package(tmp_path, "glass-opaque-bead")
    body = lamps._World(pkg).body(LAMP_OBJECT)
    rng = np.random.default_rng(4)
    source = np.asarray(fixturegen.LAMP) + rng.normal(0, 0.01, 3)
    dirs = rng.normal(size=(3000, 3))
    dirs /= np.linalg.norm(dirs, axis=1, keepdims=True)
    plain = lamps._hits(source, dirs, body.tris)
    for found in (lamps._hits_binned(source, dirs, body.tris),
                  lamps._hits_from(np.repeat(source[None], len(dirs), axis=0), dirs, body.tris)):
        assert all(np.array_equal(a, b) for a, b in zip(found[0::2], plain[0::2]))
        assert found[1] == pytest.approx(plain[1])
    origins = np.asarray(fixturegen.LAMP) + rng.normal(0, 0.03, (3000, 3))  # many points, inside and outside the body
    expected = [lamps._hits(o, d[None], body.tris) for o, d in zip(origins, dirs)]
    ray, t, tri = lamps._hits_from(origins, dirs, body.tris)
    assert np.array_equal(tri, np.concatenate([e[2] for e in expected]))
    assert np.array_equal(ray, np.concatenate([np.full(len(e[0]), k) for k, e in enumerate(expected)]))
    assert t == pytest.approx(np.concatenate([e[1] for e in expected]))


def test_AC_11_4_planning_the_glow_of_a_large_lamp_takes_a_small_share_of_the_load_bar(tmp_path):
    """Review Focus 4 for the glow: a 40,000-triangle glass globe with 3 sources, planned and its glow worked out, best of
    3, in CPU seconds (as Task 6's test counts), at most a tenth of `checks.sceneLoadMax_s`."""
    pkg = lamp_package(tmp_path, "glass", lamp_sources=3)
    (globe,) = lamp_primitives(pkg)
    rings, segments = 100, 201
    theta = np.linspace(0, np.pi, rings + 1)[1:-1]
    phi = np.linspace(0, 2 * np.pi, segments, endpoint=False)
    ring = np.stack([np.outer(np.sin(theta), np.cos(phi)), np.outer(np.sin(theta), np.sin(phi)),
                     np.repeat(np.cos(theta)[:, None], segments, axis=1)], axis=2).reshape(-1, 3)
    positions = np.concatenate([[[0, 0, 1]], ring, [[0, 0, -1]]]) * 0.1 + np.asarray(fixturegen.LAMP)
    faces = []
    for r in range(rings - 2):
        for s in range(segments):
            a, b = 1 + r * segments + s, 1 + r * segments + (s + 1) % segments
            faces += [(a, a + segments, b), (b, a + segments, b + segments)]
    for s in range(segments):
        faces += [(0, 1 + s, 1 + (s + 1) % segments)]
        last = 1 + (rings - 2) * segments
        faces += [(len(positions) - 1, last + (s + 1) % segments, last + s)]
    pkg.gltf.primitives[globe] = Primitive(positions.astype(np.float32), None, None, np.array(faces, dtype=np.uint32),
                                           pkg.gltf.primitives[globe].material, pkg.gltf.primitives[globe].node)
    assert 39_000 <= len(faces) <= 41_000
    best = float("inf")
    for _ in range(3):
        start = time.process_time()
        _, _, glows = glows_of(pkg)
        best = min(best, time.process_time() - start)
    assert [g.primitive for g in glows] == [globe] and len(glows[0].indices) == len(faces)
    assert best <= TUNABLES["checks"]["sceneLoadMax_s"] / 10
