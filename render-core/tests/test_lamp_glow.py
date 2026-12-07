# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""AC-11-4, TH-50: lamps that are on glow for the camera only ("keep-archglow", Plan 4 spec section 12). Every
`lights.point[]` entry stays the sphere light renderer 0.4.0 made of it; a cover's glass is drawn as before and the glass
the light leaves through also glows, for the camera only; a bulb-kind source shows a small bulb that every other ray goes
through (or the mesh it sits on, glowing). The glow lights nothing, blocks nothing and shows in no mirror.

Renders are CPU (PATHCPU) night fixtures seen from a camera that sees the lamp (pre-flight F8), through this module's own
`render_layers` (F9: a fixed seed, no white sky, the light layers the meter reads, the product's night clamp).
`test_scene_loader.render_rgb` stays as it is. Every bar is read from config/tunables.json (F18)."""
import copy
import dataclasses
import io
import math
import time
from pathlib import Path

import numpy as np
import pyluxcore
import pytest
from PIL import Image

import fixturegen
from fixturegen import turned
from sunroom_render import devices, engine, lamps, materials, scene_loader, white_point
from sunroom_render.colorimetry import REC709_Y, delta_uv
from sunroom_render.config import load_config
from sunroom_render.contract import Package, load_package
from sunroom_render.glb import Gltf, Primitive
from sunroom_render.materials import STOP_GLASS_ID, decode_image, material_props
from sunroom_render.scene_loader import (GLOW_GROUP, SKY_MARKER2_GROUP, SKY_MARKER2_LIGHT, SKY_MARKER_GROUP,
                                         SKY_MARKER_LIGHT, SKY_MARKER_RADIANCE, build_scene)

SHIPPED_CONFIG = load_config()
SHIPPED = SHIPPED_CONFIG.tunables
# The reviewed defaults (BL-135) switch off the rules the lamp glow was fitted with, which stay in the code: the lamp
# planner's bars and bulb sizing (`lamps.*` below) and the night firefly clamp (`render.radianceClampNight` 1600, the day
# clamp since). The tests below read `FITTED`, the shipped tunables with the values the rules were fitted to, so each rule
# stays covered (the night clamp is what [TH-54] and `INNER_POWER_W` are about); a test of what ships names `SHIPPED`.
FITTED = {**SHIPPED, "lamps": {**SHIPPED["lamps"], **fixturegen.FITTED_LAMPS},
          "render": {**SHIPPED["render"], "radianceClampNight": 1600}}
CONFIG = dataclasses.replace(SHIPPED_CONFIG, tunables=FITTED)
SETTLE_FLOOR = FITTED["skyLayers"]["settleFloor"]  # BL-135: was sky_layers.SETTLE_FLOOR
CHANGE_MAX = FITTED["checks"]["lampLightChangeFixtureMax"]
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
# A camera 0.5 m from the "bulb-in-band" lamp and a little above its band, looking at the bulb's upper half through the band
# (a ray to the aim point crosses the band's wall at 2.333 m, under its top at 2.34 m)
INNER_CAMERA = {"position": (2.0, 2.5, 2.4), "forward": (0.0, -0.5, -0.08), "fov_deg": 20.0}
# The lamp's power there: at the default 60 W the bulb's glow (planned 22,000 in luminance) is cut by the night clamp, which
# caps any emitter pixel at about `radianceClampNight` x (1 + ln n) (8,250 at 64 samples), and the view crosses two of its caps,
# so the ratio would be clamp-limited. At 8 W the bulb's planned luminance is 3,000 and the two caps plus the band's 380 stay
# under that cap: the figures are the glows', not the clamp's
INNER_POWER_W = 8.0
# A camera under the shade, looking up at the source through the open bottom: the source is the middle pixel
UP_CAMERA = {"position": (2.0, 2.6, 1.6), "forward": (0.0, -0.6, 0.7), "fov_deg": 40.0}
RED_GLASS = (0.9, 0.2, 0.1)  # Review Focus 5: a glass that passes this per channel
CHECKS = FITTED["checks"]
SAME_RADIANCE_REL = 0.03  # a ball's radiance seen two ways (measured within 1.6 %: its flat triangles)


def with_glow(glow: int, **lamps_changes):
    tunables = copy.deepcopy(FITTED)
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


def material_floats(pkg, work, config, material, name):
    """Property `name` of material `material` in the built scene, its three channels: LuxCore keeps `transparency.shadow` as
    three floats, which `GetString` shows only the first of, and a texture constant such as `kt` as a string of three, which
    `GetFloats` reads only the first of."""
    scene, _ = build_scene(pkg, work, config)
    prop = scene.ToProperties().Get(f"scene.materials.{material}.{name}")
    return max((list(prop.GetFloats()), floats(prop.GetString())), key=len)


def shadow_transparency(pkg, work, config, material):
    """`transparency.shadow` of material `material` in the built scene (`material_floats`)."""
    return material_floats(pkg, work, config, material, "transparency.shadow")


def path_depth(pkg, config):
    """The maximum path depth the engine itself renders `pkg` at: `RenderJob._halts` of the package's own `quality` (no preset
    asked for), which for the fixtures is the Draft preset's `maxPathDepth` in `config`. Under LuxCore's default depths a
    stop-glass crossing spends a specular vertex that archglass's pass-through did not, and the room's light would be measured
    as no render of the product has it (spec section 4 goal 2)."""
    probe = devices.Probe(luxcore=pyluxcore.Version(), devices=[], optix=False, notes=[])
    job = engine.RenderJob(engine.RenderRequest(Path("job") / "room.sh3d_render.json"), lambda event: None, config, probe)
    return job._halts(pkg.render["quality"]).depth


# More film outputs `render_layers` reads when asked (`extra`, BL-001): name -> (film output type, the id it is for, channels).
# `mark1` and `mark2` are the sky markers' light groups (their radiance over SKY_MARKER_RADIANCE is the share of the pixel's
# camera paths that reach the marker), `stop` the share of each pixel the stop-glass objects cover.
EXTRA_OUTPUTS = {"mark1": ("RADIANCE_GROUP", SKY_MARKER_GROUP, 3), "mark2": ("RADIANCE_GROUP", SKY_MARKER2_GROUP, 3),
                 "stop": ("OBJECT_ID_MASK", STOP_GLASS_ID, 1)}


def render_layers(pkg, work, config, samples, seed=SEED, extra=()):
    """RGB, EMISSION, ALBEDO and DIRECT_DIFFUSE of `pkg` (top row first), PATHCPU, at `samples` per pixel, LuxCore seed
    `seed`, with the product's firefly clamp for the package's sun (`engine.radiance_clamp`) and its path depth
    (`path_depth`), no sky added. `extra` names more outputs to read, of `EXTRA_OUTPUTS`, under their own names."""
    scene, _ = build_scene(pkg, work, config)
    width, height = pkg.render["image"]["width"], pkg.render["image"]["height"]
    kinds = ("RGB", "EMISSION", "ALBEDO", "DIRECT_DIFFUSE")
    depth = path_depth(pkg, config)
    values = {"renderengine.type": "PATHCPU", "sampler.type": "SOBOL", "batch.haltspp": samples, "renderengine.seed": seed,
              "film.width": width, "film.height": height,
              **{f"path.pathdepth.{kind}": depth for kind in ("total", "diffuse", "glossy", "specular")},
              "path.clamping.variance.maxvalue": engine.radiance_clamp(config.tunables,
                                                                      pkg.render["environment"]["sun"]["enabled"])}
    for number, kind in enumerate(kinds):
        values |= {f"film.outputs.{number}.type": kind, f"film.outputs.{number}.filename": str(work / f"{kind}.exr")}
    for number, name in enumerate(extra, len(kinds)):
        kind, ident, _ = EXTRA_OUTPUTS[name]
        values |= {f"film.outputs.{number}.type": kind, f"film.outputs.{number}.id": ident,
                   f"film.outputs.{number}.filename": str(work / f"{name}.exr")}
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
    for name in extra:
        kind, ident, channels = EXTRA_OUTPUTS[name]
        layer = np.zeros((height, width, channels) if channels > 1 else (height, width), dtype=np.float32)
        film.GetOutputFloat(getattr(pyluxcore.FilmOutputType, kind), layer, ident if kind == "RADIANCE_GROUP" else 0)
        layers[name] = layer[::-1]
    return layers


def luminance(rgb):
    return rgb @ REC709_Y


def room_ratios(tmp_path, pkg):
    """Y of each [TH-50] patch, glow on over glow off."""
    on = luminance(render_layers(pkg, tmp_path, GLOW_ON, ROOM_SAMPLES)["RGB"])
    off = luminance(render_layers(pkg, tmp_path, GLOW_OFF, ROOM_SAMPLES, seed=SEED + 1)["RGB"])
    return {"floor": on[FLOOR_PATCH].mean() / off[FLOOR_PATCH].mean(), "wall": on[WALL_PATCH].mean() / off[WALL_PATCH].mean()}


def glows_of(pkg, tunables=FITTED):
    plans, covers = lamps.plan_lamps(pkg, tunables)
    return plans, covers, lamps.plan_glows(pkg, plans, covers, tunables)


def floats(text):
    return [float(x) for x in text.split()]


MODELLED = {"as made": None, "inside out": 1, "mixed": 40}  # how the glass is wound: None, or every n-th triangle turned


def glow_objects(props):
    """The objects `_add_lamps` added (glowing triangles `g...`, sphere bulbs `b...`), by name, sorted."""
    return sorted(name.split(".")[2] for name in props
                  if name.startswith(("scene.objects.g", "scene.objects.b")) and name.endswith(".material"))


# -- a cover: its glass drawn as before, glowing for the camera where the light leaves it, the sphere light kept ------------

def test_AC_11_4_a_lamp_inside_glass_glows_for_the_camera_and_keeps_its_sphere_light(tmp_path):
    pkg = lamp_package(tmp_path, "glass", camera=GLOW_CAMERA, lamp_glass_colour=(0.9, 0.8, 0.7))
    (globe,) = lamp_primitives(pkg)
    light = pkg.render["lights"]["point"][0]
    props, stats = properties(pkg, tmp_path, GLOW_ON)
    off, _ = properties(pkg, tmp_path, GLOW_OFF)
    assert props["scene.lights.p0.type"] == "sphere"  # the room's light: the sphere as renderer 0.4.0 makes it
    assert float(props["scene.lights.p0.power"]) == pytest.approx(light["power_W"])
    _, _, (planned,) = glows_of(pkg)
    glow = f"scene.materials.g{globe}"  # every triangle glows: every ray leaves the closed globe through it
    assert props[f"scene.objects.g{globe}.material"] == f"g{globe}" and f"scene.objects.o{globe}.material" not in props
    # stop-glass (Plan 6 spec section 6.1): glass at IOR 1 that reflects nothing and stops every camera ray, passing a
    # shadow ray as the archglass it replaces did (kt x f)
    assert props[f"{glow}.type"] == "glass" and floats(props[f"{glow}.kt"]) == pytest.approx([0.9, 0.8, 0.7])
    assert floats(props[f"{glow}.kr"]) == [0.0, 0.0, 0.0]
    assert float(props[f"{glow}.interiorior"]) == 1.0 and float(props[f"{glow}.exteriorior"]) == 1.0
    assert shadow_transparency(pkg, tmp_path, GLOW_ON, f"g{globe}") == pytest.approx([c * planned.shadow_factor for c in (0.9, 0.8, 0.7)])
    assert off[f"scene.materials.{off[f'scene.objects.o{globe}.material']}.type"] == "archglass"  # as the glow-off scene draws it
    assert not any(name.endswith("camerainvisible") and value == "1" for name, value in props.items())  # nothing hidden
    assert floats(props[f"{glow}.emission"]) == pytest.approx([0.9, 0.8, 0.7])  # color (white) x kt
    assert float(props[f"{glow}.emission.power"]) == pytest.approx(light["power_W"])
    assert props[f"{glow}.emission.directlightsampling.type"] == "DISABLED"  # never sampled as a light
    assert all(props[f"{glow}.visibility.indirect.{kind}.enable"] == "0" for kind in ("diffuse", "glossy", "specular"))
    assert (stats.lamp_covers, stats.lamp_bulbs, stats.point_lights) == (1, 0, 1)
    emission = luminance(render_layers(pkg, tmp_path, GLOW_ON, GLOW_SAMPLES)["EMISSION"])
    assert emission[22:26, 30:34].min() > 0  # the middle of the globe glows


@pytest.mark.parametrize("modelled", MODELLED, ids=list(MODELLED))
def test_AC_11_4_glass_glows_keep_the_glass_side_of_renderer_0_4_0(tmp_path, modelled):
    """Ruling of Task 7's fix round: LuxCore takes archglass's side (what it reflects and lets through) from the shading
    normal, so every glowing triangle goes to LuxCore exactly as the package has it, winding, vertex normals and UVs, in
    any lamp: as made, inside out, or with a few triangles wound the wrong way. The glow is emitted from both sides, so it
    needs no turning (`materials.GLOW_MAP_GAIN`)."""
    pkg = lamp_package(tmp_path, "glass", camera=GLOW_CAMERA)
    (globe,) = lamp_primitives(pkg)
    if MODELLED[modelled]:
        turned(pkg, globe, MODELLED[modelled])
    prim = pkg.gltf.primitives[globe]
    _, _, (glow,) = glows_of(pkg)
    positions, indices, normals, uvs = scene_loader._glow_mesh(prim, glow.triangles)
    assert positions is prim.positions and normals is prim.normals and uvs is prim.uvs
    assert np.array_equal(indices, prim.indices[glow.triangles])  # the package's corners in the package's order
    props, _ = properties(pkg, tmp_path, GLOW_ON)
    assert props[f"scene.materials.g{globe}.emission.mapfile"].endswith(scene_loader.GLOW_MAP_FILE)  # both sides
    assert luminance(render_layers(pkg, tmp_path, GLOW_ON, GLOW_SAMPLES)["EMISSION"])[22:26, 30:34].min() > 0


def test_AC_11_4_a_glow_shows_its_planned_radiance_from_either_side(tmp_path, monkeypatch):
    """The two-sided glow (a white emission map, `materials.GLOW_MAP_GAIN`) shows the radiance LuxCore gives the same
    watts one-sided, seen from its front, and the same from its back: an opaque ball glowing, without the firefly clamp
    (which caps radiance a sample at a time), modelled as made and inside out."""
    tunables = copy.deepcopy(FITTED)
    tunables["render"]["radianceClampNight"] = 0
    unclamped = dataclasses.replace(GLOW_ON, tunables=tunables)
    seen = {}
    for modelled in ("as made", "inside out"):
        pkg = lamp_package(tmp_path / modelled, "sits-on", camera=GLOW_CAMERA)
        if MODELLED[modelled]:
            turned(pkg, lamp_primitives(pkg)[0], MODELLED[modelled])
        seen[modelled] = luminance(render_layers(pkg, tmp_path / modelled, unclamped, 16)["EMISSION"])[22:26, 30:34].mean()
    one_sided = lambda name, colour, power_W, efficacy, both_sides, emission_scale=1.0: {  # noqa: E731 - the plain front-only emission
        **materials.emission_props(name, colour, power_W, efficacy), f"scene.materials.{name}.emission.directlightsampling.type": "DISABLED"}
    monkeypatch.setattr(scene_loader, "camera_glow_props", one_sided)
    pkg = lamp_package(tmp_path / "one-sided", "sits-on", camera=GLOW_CAMERA)
    front = luminance(render_layers(pkg, tmp_path / "one-sided", unclamped, 16)["EMISSION"])[22:26, 30:34].mean()
    print(f"glow radiance: front only {front:.0f}, both sides as made {seen['as made']:.0f}, inside out {seen['inside out']:.0f}")
    assert seen["as made"] == pytest.approx(front, rel=SAME_RADIANCE_REL)
    assert seen["inside out"] == pytest.approx(front, rel=SAME_RADIANCE_REL)


def test_AC_11_4_nested_glass_glows_on_the_glass_the_light_leaves(tmp_path):
    """Two shells of glass round one light: the outer one, which the light leaves through, glows; the inner one is drawn
    as before and is seen through the clear outer glass, as is anything inside (spec section 12: not frosted)."""
    pkg = lamp_package(tmp_path, "double-glass", camera=GLOW_CAMERA)
    inner, outer = lamp_primitives(pkg)
    _, _, glows = glows_of(pkg)
    assert [(g.primitive, g.power_W) for g in glows] == [(outer, pytest.approx(pkg.render["lights"]["point"][0]["power_W"]))]
    props, _ = properties(pkg, tmp_path, GLOW_ON)
    off, _ = properties(pkg, tmp_path, GLOW_OFF)
    assert glow_objects(props) == [f"g{outer}"] and props[f"scene.objects.o{inner}.material"] == off[f"scene.objects.o{inner}.material"]
    assert luminance(render_layers(pkg, tmp_path, GLOW_ON, GLOW_SAMPLES)["EMISSION"])[22:26, 30:34].min() > 0


def test_AC_11_4_glowing_volume_glass_is_stop_glass_that_still_blocks_shadow_rays(tmp_path):
    """Glass drawn as `glass` (it has `KHR_materials_volume`) passes no shadow ray today, so its glow's stop-glass passes none
    either (Plan 6 spec section 6.1: its room light is unchanged), and its `kt` is its base colour."""
    pkg = lamp_package(tmp_path, "glass", camera=GLOW_CAMERA, lamp_glass_colour=(0.9, 0.8, 0.7))
    (globe,) = lamp_primitives(pkg)
    (lamp_glass,) = [m for m in pkg.gltf.json["materials"] if m["name"] == "lampglass"]
    lamp_glass["extensions"]["KHR_materials_volume"] = {}
    off, _ = properties(pkg, tmp_path, GLOW_OFF)
    assert off[f"scene.materials.{off[f'scene.objects.o{globe}.material']}.type"] == "glass"  # drawn as glass without the glow
    props, _ = properties(pkg, tmp_path, GLOW_ON)
    glow = f"scene.materials.g{globe}"
    assert props[f"{glow}.type"] == "glass" and floats(props[f"{glow}.kt"]) == pytest.approx([0.9, 0.8, 0.7])
    assert floats(props[f"{glow}.kr"]) == [0.0, 0.0, 0.0]
    assert float(props[f"{glow}.interiorior"]) == 1.0 and float(props[f"{glow}.exteriorior"]) == 1.0
    assert shadow_transparency(pkg, tmp_path, GLOW_ON, f"g{globe}") == [0.0, 0.0, 0.0]


def test_AC_11_4_an_inside_out_globe_s_glow_passes_kt_times_0_911_of_a_shadow_ray(tmp_path):
    """f reaches the scene away from 1 too (Review Focus 3, the final review's M3): a globe wound inside out, which archglass
    lets 0.911 of a shadow ray through from the room, gets `transparency.shadow` = kt x f with f the plan's, 0.911 at the
    glass's IOR of 1.55 (1 - (1 + (1 - r)^2) r, r = (0.55 / 2.55)^2), where a globe as made gets kt itself."""
    colour = (0.9, 0.8, 0.7)
    r = (0.55 / 2.55) ** 2
    back_f = 1 - (1 + (1 - r) ** 2) * r
    shadow = {}
    for modelled in ("as made", "inside out"):
        pkg = lamp_package(tmp_path / modelled, "glass", camera=GLOW_CAMERA, lamp_glass_colour=colour)
        (globe,) = lamp_primitives(pkg)
        if MODELLED[modelled]:
            turned(pkg, globe, MODELLED[modelled])
        _, _, (glow,) = glows_of(pkg)
        shadow[modelled] = shadow_transparency(pkg, tmp_path / modelled, GLOW_ON, f"g{globe}")
        assert shadow[modelled] == pytest.approx([c * glow.shadow_factor for c in colour])  # exactly kt x the plan's f
    assert shadow["as made"] == pytest.approx(list(colour), abs=0.005)
    assert shadow["inside out"] == pytest.approx([c * back_f for c in colour], abs=0.005)
    assert shadow["inside out"][0] < shadow["as made"][0]


# the middle of the glow in GLOW_CAMERA's 64 x 48 view, wholly inside it (the first is the globe's `[22:26, 30:34]`); the
# band of the glass-opaque lamp is read off its EMISSION image
TH_54_BOXES = {"glass": (slice(22, 26), slice(30, 34)), "glass-opaque": (slice(21, 25), slice(29, 35))}


@pytest.mark.parametrize("body", TH_54_BOXES)
def test_AC_11_4_TH_54_glowing_glass_shows_its_planned_radiance_with_the_night_clamp(tmp_path, body):
    """[TH-54]: the mean EMISSION luminance over pixels wholly inside a glow, over its planned radiance (its watts in its
    colour over pi x its area, `lamps.planned_radiance`), is within `checks.glowPlannedMin` and `glowPlannedMax`, with the
    night clamp on (a fixture is a night package): stop-glass stops every camera ray, so the clamp no longer cuts the glow."""
    pkg = lamp_package(tmp_path, body, camera=GLOW_CAMERA)
    _, _, (glow,) = glows_of(pkg)
    prim = pkg.gltf.primitives[glow.primitive]
    corners = prim.positions[prim.indices[glow.triangles]].astype(np.float64)
    glow_area = 0.5 * np.linalg.norm(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), axis=1).sum()
    efficacy = float(FITTED["lightUnits"]["luminousEfficacy_lm_per_W"])
    planned = luminance(lamps.planned_radiance(glow.colour, glow.power_W, glow_area, efficacy))
    assert engine.radiance_clamp(FITTED, False) > 0  # the night clamp is on
    emission = luminance(render_layers(pkg, tmp_path, GLOW_ON, GLOW_SAMPLES)["EMISSION"])
    box = TH_54_BOXES[body]
    assert emission[box].min() > 0  # the box is inside the glow
    ratio = emission[box].mean() / planned
    print(f"TH-54 {body}: glow radiance {emission[box].mean():.1f} over planned {planned:.1f} = {ratio:.4f}")
    assert CHECKS["glowPlannedMin"] <= ratio <= CHECKS["glowPlannedMax"]


INNER_BOX = (slice(22, 27), slice(28, 36))  # in INNER_CAMERA's 64 x 48 view: the bulb's top cap, seen through the band


def test_AC_11_4_an_inner_glow_is_seen_through_its_outer_glass(tmp_path, monkeypatch):
    """Plan 6 spec section 6.3: the bulb inside a glowing band is stop-glass inside stop-glass, and a glow is hidden from a
    ray that has bounced, a camera ray that has crossed the band included, so it would show dark. An inner glow keeps
    `visibility.indirect.specular.enable` true (diffuse and glossy stay false) and shows through the band: the same view
    with every glow's `inner` forced False is dimmer where the bulb shows through the band."""
    pkg = lamp_package(tmp_path, "bulb-in-band", camera=INNER_CAMERA, lamp_power_W=INNER_POWER_W)
    band, bulb = lamp_primitives(pkg)
    props, _ = properties(pkg, tmp_path, GLOW_ON)
    visible = lambda p, kind: props[f"scene.materials.g{p}.visibility.indirect.{kind}.enable"]  # noqa: E731
    assert [visible(bulb, kind) for kind in ("specular", "diffuse", "glossy")] == ["1", "0", "0"]
    assert [visible(band, kind) for kind in ("specular", "diffuse", "glossy")] == ["0", "0", "0"]
    seen = render_layers(pkg, tmp_path, GLOW_ON, GLOW_SAMPLES)
    planned = lamps.plan_glows
    monkeypatch.setattr(scene_loader.lamps, "plan_glows",
                        lambda *args, **kwargs: [dataclasses.replace(g, inner=False) for g in planned(*args, **kwargs)])
    hidden = render_layers(pkg, tmp_path, GLOW_ON, GLOW_SAMPLES)
    assert luminance(hidden["EMISSION"])[INNER_BOX].min() > 0  # the band glows over the whole box
    ratio = luminance(seen["RGB"])[INNER_BOX].mean() / luminance(hidden["RGB"])[INNER_BOX].mean()
    print(f"inner glow: box luminance with / without {ratio:.3f}")
    assert ratio >= 1.5


# -- bulbs ---------------------------------------------------------------------------------------------------------------

def test_AC_11_4_a_bulb_glows_inside_its_shade_and_never_touches_it(tmp_path):
    pkg = lamp_package(tmp_path, "shade", camera=UP_CAMERA)
    (plan,), _, glows = glows_of(pkg)
    assert plan.kind == lamps.BULB and not plan.bulb_mesh and not glows
    assert plan.bulb_radius_m < plan.nearest_m  # r < d: it fits inside its body
    light = pkg.render["lights"]["point"][0]
    positions, indices = lamps.icosphere(light["position"], plan.bulb_radius_m, FITTED["lamps"]["bulbSubdivisions"])
    assert len(indices) == 20 * 4 ** FITTED["lamps"]["bulbSubdivisions"]
    assert np.linalg.norm(positions - np.asarray(light["position"]), axis=1) == pytest.approx(plan.bulb_radius_m, rel=1e-5)
    props, stats = properties(pkg, tmp_path, GLOW_ON)
    bulb = "scene.materials.b0"
    assert props["scene.objects.b0.material"] == "b0" and props["scene.lights.p0.type"] == "sphere"
    # stop-glass (Plan 6 spec section 6.2): glass at an index of 1 that stops every camera ray and passes all the others
    assert props[f"{bulb}.type"] == "glass"
    assert material_floats(pkg, tmp_path, GLOW_ON, "b0", "kt") == [1.0] * 3
    assert material_floats(pkg, tmp_path, GLOW_ON, "b0", "kr") == [0.0] * 3
    assert float(props[f"{bulb}.interiorior"]) == 1.0 and float(props[f"{bulb}.exteriorior"]) == 1.0
    assert shadow_transparency(pkg, tmp_path, GLOW_ON, "b0") == [1.0] * 3
    assert float(props[f"{bulb}.emission.power"]) == pytest.approx(light["power_W"])
    assert floats(props[f"{bulb}.emission"]) == pytest.approx(light["color"])
    assert props[f"{bulb}.emission.directlightsampling.type"] == "DISABLED"
    assert all(props[f"{bulb}.visibility.indirect.{kind}.enable"] == "0" for kind in ("diffuse", "glossy", "specular"))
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
    assert np.array_equal(glow.triangles, np.arange(len(pkg.gltf.primitives[ball].indices)))  # the whole mesh glows
    props, stats = properties(pkg, tmp_path, GLOW_ON)
    off, _ = properties(pkg, tmp_path, GLOW_OFF)
    shade = f"scene.materials.{off[f'scene.objects.o{ball}.material']}"
    assert glow_objects(props) == [f"g{ball}"]  # no sphere bulb
    assert props[f"scene.materials.g{ball}.type"] == off[f"{shade}.type"] and props[f"scene.materials.g{ball}.kd"] == off[f"{shade}.kd"]
    assert float(props[f"scene.materials.g{ball}.emission.power"]) == pytest.approx(light["power_W"])
    assert (stats.lamp_covers, stats.lamp_bulbs) == (0, 1)
    emission = luminance(render_layers(pkg, tmp_path, GLOW_ON, GLOW_SAMPLES)["EMISSION"])
    assert np.count_nonzero(emission > 0) >= 9


def test_AC_11_4_an_opaque_bulb_mesh_is_drawn_as_before_and_still_blocks_its_light(tmp_path):
    """An opaque bulb mesh keeps renderer 0.6.0's drawing, its own material plus the glow (Plan 6 Task 2 Step 1: black
    stop-glass read the same glow over plan as the own material, 0.235 against 0.243, so it gains nothing, and it would block
    rays a cut-out mesh passes today; spec section 6.2: it keeps what it lets through). So the glow's material has the
    properties of the material the glow-off build draws the mesh with, bar the glow's own, passes no shadow ray, and the room
    is lit as with the glow off."""
    pkg = lamp_package(tmp_path, "sits-on", camera=GLOW_CAMERA)
    (ball,) = lamp_primitives(pkg)
    props, _ = properties(pkg, tmp_path, GLOW_ON)
    off, _ = properties(pkg, tmp_path, GLOW_OFF)

    def material(everything, name):  # `camera_glow_props`' keys (its emission, the white map's colour space and storage, the
        # visibility) left out; LuxCore lists a material's defaults too, so both sides name the same keys
        return {key.split(".", 3)[3]: value for key, value in everything.items()
                if key.startswith(f"scene.materials.{name}.") and not key.split(".", 3)[3].startswith(
                    ("emission", "visibility", "colorspace", "storage"))}

    own, glowing = material(off, off[f"scene.objects.o{ball}.material"]), material(props, f"g{ball}")
    assert own["type"] == "matte" and glowing == own
    assert shadow_transparency(pkg, tmp_path, GLOW_ON, f"g{ball}") == [0.0] * 3  # a shadow ray stops at it: it is opaque
    ratios = room_ratios(tmp_path, pkg)
    print(f"opaque bulb mesh: glow on / off {ratios}")
    assert all(abs(ratio - 1) <= CHANGE_MAX for ratio in ratios.values()), ratios


@pytest.mark.parametrize("volume", [False, True], ids=["archglass", "volume-glass"])
def test_AC_11_4_a_glass_bulb_mesh_passes_what_it_passed(tmp_path, volume):
    """A bulb mesh drawn as glass becomes stop-glass with the `kt` it has and passes a shadow ray as it did (f is 1: the source
    sits on the glass, which has no side to weigh): archglass passes `kt`, volume `glass` (`KHR_materials_volume`) passes
    none. The camera sees its glow."""
    pkg = lamp_package(tmp_path, "sits-on", camera=GLOW_CAMERA, lamp_glass_colour=(0.9, 0.8, 0.7))
    (ball,) = lamp_primitives(pkg)
    (lamp_glass,) = [i for i, m in enumerate(pkg.gltf.json["materials"]) if m["name"] == "lampglass"]
    prim = pkg.gltf.primitives[ball]
    pkg.gltf.primitives[ball] = Primitive(prim.positions, prim.normals, prim.uvs, prim.indices, lamp_glass, prim.node)
    if volume:
        pkg.gltf.json["materials"][lamp_glass]["extensions"]["KHR_materials_volume"] = {}
    (plan,), _, (glow,) = glows_of(pkg)
    assert plan.bulb_mesh == (ball,) and glow.bulb and glow.shadow_factor == 1.0
    off, _ = properties(pkg, tmp_path, GLOW_OFF)
    assert off[f"scene.materials.{off[f'scene.objects.o{ball}.material']}.type"] == ("glass" if volume else "archglass")
    props, _ = properties(pkg, tmp_path, GLOW_ON)
    name = f"g{ball}"
    assert props[f"scene.materials.{name}.type"] == "glass"
    assert material_floats(pkg, tmp_path, GLOW_ON, name, "kt") == pytest.approx([0.9, 0.8, 0.7])
    assert material_floats(pkg, tmp_path, GLOW_ON, name, "kr") == [0.0] * 3
    assert float(props[f"scene.materials.{name}.interiorior"]) == 1.0 and float(props[f"scene.materials.{name}.exteriorior"]) == 1.0
    assert shadow_transparency(pkg, tmp_path, GLOW_ON, name) == ([0.0] * 3 if volume else pytest.approx([0.9, 0.8, 0.7]))
    emission = luminance(render_layers(pkg, tmp_path, GLOW_ON, GLOW_SAMPLES)["EMISSION"])
    assert np.count_nonzero(emission > 0) >= 9
    ratios = room_ratios(tmp_path, pkg)
    print(f"glass bulb mesh, {'volume glass' if volume else 'archglass'}: glow on / off {ratios}")
    assert all(abs(ratio - 1) <= CHANGE_MAX for ratio in ratios.values()), ratios


# A camera 0.3 m from the bulb, aimed at its middle, so the bulb is the image's middle: the sphere bulb (r about 7.5 mm) is
# 12 pixels across at 20 degrees, the 4.8 cm ball 17 at 40
BULB_CAMERA = {"bare": {"position": (2.0, 2.3, 2.3), "forward": (0.0, -1.0, 0.0), "fov_deg": 20.0},
               "sits-on": {"position": (2.0, 2.3, 2.276), "forward": (0.0, -1.0, 0.0), "fov_deg": 40.0}}
BULB_SPAN_PX = 8  # a bulb is judged where it spans at least this many pixels


def planned_luminance_and_power(pkg):
    """(the planned luminance of the glow or sphere bulb of `pkg`'s one source, that source's watts): `lamps.planned_radiance`
    over its glowing mesh's area, or a sphere of the bulb's radius (4 pi r^2)."""
    plans, _, glows = glows_of(pkg)
    efficacy = float(FITTED["lightUnits"]["luminousEfficacy_lm_per_W"])
    if glows:
        (glow,) = glows
        prim = pkg.gltf.primitives[glow.primitive]
        corners = prim.positions[prim.indices[glow.triangles]].astype(np.float64)
        area = 0.5 * np.linalg.norm(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), axis=1).sum()
        colour, power_W = glow.colour, glow.power_W
    else:
        (plan,) = plans
        area = 4 * np.pi * plan.bulb_radius_m ** 2
        light = pkg.render["lights"]["point"][0]
        colour, power_W = light["color"], float(light["power_W"])
    return luminance(lamps.planned_radiance(colour, power_W, area, efficacy)), power_W


@pytest.mark.parametrize("body", BULB_CAMERA)
def test_AC_11_4_TH_54_bulbs_show_their_planned_radiance_with_the_night_clamp(tmp_path, body):
    """[TH-54] on a bulb: the mean EMISSION luminance over its central 4 x 4 pixels, over its planned luminance, is within
    `checks.glowPlannedMin` and `glowPlannedMax`, with the night clamp on. The fixture's default lamp (798 lm) plans a bulb at
    36,000 (mesh) to 360,000 (sphere), far above what the clamp lets a pixel show: variance clamping lets a constant emitter
    reach only about `render.radianceClampNight` x (1 + ln n) at n samples (5409 at 16 and 8480 at 64 for 1600) whatever its
    material (Plan 6 Task 2 Step 1, decisions.md), so the lamp's watts are set for a planned luminance of 2 x the night
    clamp, under that reach, and the test judges the drawing, not the clamp."""
    clamp = engine.radiance_clamp(FITTED, False)
    assert clamp > 0  # the night clamp is on
    pkg = lamp_package(tmp_path / "default", body, camera=BULB_CAMERA[body])
    planned, power_W = planned_luminance_and_power(pkg)
    target = 2 * clamp
    pkg = lamp_package(tmp_path / body, body, camera=BULB_CAMERA[body], lamp_power_W=power_W * target / planned)
    planned, _ = planned_luminance_and_power(pkg)
    assert planned == pytest.approx(target, rel=1e-3)
    emission = luminance(render_layers(pkg, tmp_path / body, GLOW_ON, GLOW_SAMPLES)["EMISSION"])
    height, width = emission.shape
    assert np.count_nonzero(emission[height // 2] > 0) >= BULB_SPAN_PX  # the bulb is wide enough to judge
    box = emission[height // 2 - 2:height // 2 + 2, width // 2 - 2:width // 2 + 2]
    assert box.min() > 0  # the box is inside the bulb
    ratio = box.mean() / planned
    print(f"TH-54 bulb {body}: radiance {box.mean():.1f} over planned {planned:.1f} = {ratio:.4f}")
    assert CHECKS["glowPlannedMin"] <= ratio <= CHECKS["glowPlannedMax"]


@pytest.mark.parametrize("body, bulb_meshes", [("bare", 0), ("sits-on", 1)])
def test_AC_11_4_a_shade_sized_mesh_a_source_sits_on_does_not_glow(tmp_path, body, bulb_meshes):
    """A source on the bottom of a mesh far larger than its bulb (a shade or a globe it stands on): the mesh keeps its look and
    only a mesh of the bulb's size glows."""
    pkg = lamp_package(tmp_path, body, camera=GLOW_CAMERA)
    radius = (FITTED["lamps"]["bulbMeshRadiusFactor"] + 1) * fixturegen.LAMP_RADIUS_M
    positions, indices, _ = fixturegen._icosphere(np.array(fixturegen.LAMP) + (0, 0, radius), radius, 2)
    node = pkg.gltf.primitives[lamp_primitives(pkg)[0]].node
    pkg.gltf.primitives.append(Primitive(np.asarray(positions, dtype=np.float32), None, None,
                                         np.asarray(indices, dtype=np.uint32), None, node))
    big = len(pkg.gltf.primitives) - 1
    plans, _, glows = glows_of(pkg)
    assert big in plans[0].sits_on and big not in plans[0].bulb_mesh
    assert big not in {glow.primitive for glow in glows}
    assert len([glow for glow in glows if glow.bulb]) == bulb_meshes  # the ball, when there is one


def test_AC_11_4_a_bulb_mesh_modelled_inside_out_glows_from_outside(tmp_path):
    """An opaque mesh stops a camera ray on either side and the glow is emitted from both, so a bulb mesh glows seen from
    outside however it is wound (17 of Alps Hotel's sits-on meshes face in, mostly)."""
    pkg = lamp_package(tmp_path, "sits-on", camera=GLOW_CAMERA)
    (ball,) = lamp_primitives(pkg)
    turned(pkg, ball)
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
    assert glow_objects(props) == [f"g{ball}"]  # one glow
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
    assert np.array_equal(glow.triangles, np.arange(len(pkg.gltf.primitives[ball].indices)))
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
    off, _ = properties(pkg, tmp_path, GLOW_OFF)
    assert not glow_objects(props)
    assert props == off  # an off lamp's glass is drawn as today: the glow-off build's properties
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
    assert not glow_objects(props) and props[f"scene.objects.o{globe}.material"] == f"e0_{globe}"
    assert any("mesh light" in note for note in stats.notes) and stats.lamp_covers == 0


# -- planning that goes wrong ----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("step", ["plan_lamps", "plan_glows"])
def test_AC_11_4_a_lamp_planning_error_builds_the_glow_off_scene_and_says_so(tmp_path, monkeypatch, step):
    """A planning step that raises costs the lamps their glow, not the render: the scene is built as `lamps.glow` 0 builds
    it (every light as it was, nothing glowing written), and a note says what went wrong."""
    pkg = lamp_package(tmp_path, "glass", camera=GLOW_CAMERA)
    off, _ = properties(pkg, tmp_path, GLOW_OFF)

    def boom(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(lamps, step, boom)
    props, stats = properties(pkg, tmp_path, GLOW_ON)
    assert props == off
    assert (stats.lamp_covers, stats.lamp_bulbs) == (0, 0)
    assert scene_loader.LAMP_PLANNING_FAILED.format(error="RuntimeError: boom") in stats.notes


def test_AC_11_4_a_stop_inside_lamp_planning_is_not_a_planning_error(tmp_path, monkeypatch):
    """The planning guard passes a `LoadStopped` on: a Stop that surfaces from planning ends the load; it is not a
    "planning failed" note on a scene that goes on being built."""
    pkg = lamp_package(tmp_path, "glass", camera=GLOW_CAMERA)

    def stopped(*args, **kwargs):
        raise scene_loader.LoadStopped

    monkeypatch.setattr(lamps, "plan_lamps", stopped)
    with pytest.raises(scene_loader.LoadStopped):
        build_scene(pkg, tmp_path, GLOW_ON)


# -- the switch ----------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("body", ["glass", "glass-opaque", "shade", "sits-on"])
def test_AC_11_4_glow_off_builds_the_scene_of_renderer_0_4_0(tmp_path, body, monkeypatch):
    """`lamps.glow` 0 adds nothing and plans nothing: every property of the scene is that of a build in which every
    source was planned as no lamp at all (renderer 0.4.0's lamps); and the glow, when on, leaves every light as it is
    and every material it still draws with (a primitive whose every triangle glows is drawn by its glow's material, which
    is the same glass plus the emission: `test_AC_11_4_a_lamp_inside_glass_glows_for_the_camera_and_keeps_its_sphere_light`)."""
    pkg = lamp_package(tmp_path, body)
    off, off_stats = properties(pkg, tmp_path, GLOW_OFF)
    on, _ = properties(pkg, tmp_path, GLOW_ON)
    lights = lambda props: {k: v for k, v in props.items() if k.startswith("scene.lights.")}  # noqa: E731
    assert lights(on) == lights(off)
    assert all(off[k] == v for k, v in on.items() if k.startswith("scene.materials.m"))
    unplanned = lambda pkg, tunables: ([lamps._unplanned(i, off=False)  # noqa: E731
                                        for i, _ in enumerate(pkg.render["lights"]["point"])], [])
    monkeypatch.setattr(lamps, "plan_lamps", unplanned)
    none, _ = properties(pkg, tmp_path, GLOW_ON)
    assert off == none and (off_stats.lamp_covers, off_stats.lamp_bulbs) == (0, 0)


# -- the room's light ------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("body, modelled", [("glass", "as made"), ("glass", "inside out"), ("glass", "mixed"),
                                             ("glass-opaque", "as made"), ("bulb-in-band", "as made"), ("shade", "as made"),
                                             ("bare", "as made")])
def test_AC_11_4_TH_50_each_lamp_lights_the_room_as_with_the_glow_off(tmp_path, body, modelled):
    pkg = lamp_package(tmp_path, body)
    if MODELLED[modelled]:  # a glass globe modelled inside out, or with a few triangles turned (the fix round's finding)
        turned(pkg, lamp_primitives(pkg)[0], MODELLED[modelled])
    ratios = room_ratios(tmp_path, pkg)
    print(f"TH-50 {body}, {modelled}: glow on / off {ratios}")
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
    assert floats(props[f"scene.materials.g{globe}.emission"]) == pytest.approx(RED_GLASS)
    on = render_layers(pkg, tmp_path, GLOW_ON, ROOM_SAMPLES)["RGB"][WALL_PATCH].mean(axis=0)
    off = render_layers(pkg, tmp_path, GLOW_OFF, ROOM_SAMPLES, seed=SEED + 1)["RGB"][WALL_PATCH].mean(axis=0)
    print(f"red glass: wall {on} glow on, {off} off, delta uv {delta_uv(on, off):.5f}")
    assert on[0] > 2 * on[1] and delta_uv(on, off) <= FITTED["checks"]["neutralWhiteDeltaUvMax"]


# -- the meter -------------------------------------------------------------------------------------------------------------

def metering(layers):
    return white_point.meter(layers["DIRECT_DIFFUSE"], layers["ALBEDO"], layers["EMISSION"], layers["RGB"], None, None,
                             FITTED)


def test_AC_11_4_a_glow_moves_neither_the_white_point_nor_the_exposure(tmp_path):
    """The glow is in LuxCore's EMISSION layer, so `white_point.light_mask` leaves its pixels out (spec section 5.4): the
    incident reading moves no more than the room's light may, and W not at all beyond [TH-49]'s bar."""
    pkg = lamp_package(tmp_path, "glass", lamp_glass_colour=(1.0, 0.8, 0.6))
    on = render_layers(pkg, tmp_path, GLOW_ON, ROOM_SAMPLES)
    off = render_layers(pkg, tmp_path, GLOW_OFF, ROOM_SAMPLES, seed=SEED + 1)
    glowing = luminance(on["EMISSION"]) > 0
    assert glowing.any() and not np.any(white_point.light_mask(on["DIRECT_DIFFUSE"], on["ALBEDO"], on["EMISSION"], None,
                                                               None, FITTED)[glowing])
    lit, dark = metering(on), metering(off)
    print(f"glow: reading on / off {lit.luminance / dark.luminance:.4f}, W delta uv {delta_uv(lit.white, dark.white):.5f}")
    assert abs(lit.luminance / dark.luminance - 1) <= CHANGE_MAX
    assert delta_uv(lit.white, dark.white) <= FITTED["checks"]["neutralWhiteDeltaUvMax"]


def test_AC_11_4_glowing_glass_seen_in_a_mirror_moves_neither_the_meter_nor_w(tmp_path):
    """Review Focus 1. The camera sees the lamp only in a mirror. The glow shows in no mirror: LuxCore can show an
    emission to mirror rays only by showing it to every path whose last bounce was a mirror, and diffuse -> mirror ->
    glow paths then lit the room with speckles (Task 7, measured), so the glow is hidden from every bounced ray and the
    mirror shows the lamp as renderer 0.4.0 did. The incident reading moves no more than the room's light may and W not
    at all beyond [TH-49]'s bar."""
    width, height = MIRROR_SIZE
    pkg = lamp_package(tmp_path, "glass", camera=fixturegen.MIRROR_CAMERA, mirror=True, width=width, height=height,
                       lamp_glass_colour=(1.0, 0.8, 0.6))
    on = render_layers(pkg, tmp_path, GLOW_ON, MIRROR_SAMPLES)
    off = render_layers(pkg, tmp_path, GLOW_OFF, MIRROR_SAMPLES, seed=SEED + 1)
    assert np.all(on["EMISSION"] == 0)  # the camera does not see the lamp itself
    lit, dark = metering(on), metering(off)
    print(f"mirror: reading on / off {lit.luminance / dark.luminance:.4f}, W delta uv {delta_uv(lit.white, dark.white):.5f}")
    assert abs(lit.luminance / dark.luminance - 1) <= CHANGE_MAX
    assert delta_uv(lit.white, dark.white) <= FITTED["checks"]["neutralWhiteDeltaUvMax"]


def _mirror_view(fov_deg):
    """From MIRROR_CAMERA's place, a camera looking at the lamp's image in the mirror, `fov_deg` wide."""
    position = np.asarray(fixturegen.MIRROR_CAMERA["position"], dtype=np.float64)
    image = np.asarray(fixturegen.LAMP) * (1, -1, 1) + (0, 2 * fixturegen.MIRROR_Y, 0)  # the lamp mirrored in y = MIRROR_Y
    return {"position": tuple(position), "forward": tuple(image - position), "fov_deg": fov_deg}


# (body, field of view, the box round the lamp's image, whether its material is the one the glow-off build draws): the globe
# 12 px across at 12 degrees; the bare stick's sphere bulb (7.5 mm) about 5 px at 3 degrees, so a bulb that blocked light
# would darken the box to about 0.7 (measured). A cover's glass is stop-glass, which has no reflection (spec section 2.2)
MIRROR_VIEWS = [("glass", 12.0, (slice(18, 30), slice(26, 38)), False), ("bare", 3.0, (slice(21, 28), slice(29, 36)), True)]


def without_camera_emission(monkeypatch):
    """From here on the scene loader builds every glow and sphere bulb without its emission (`camera_glow_props`, where
    `scene_loader` and `materials.bulb_props` use it), their materials otherwise as they are."""
    emitting = materials.camera_glow_props

    def silent(name, colour, power_W, efficacy, both_sides, emission_scale=1.0):
        return {key: value for key, value in emitting(name, colour, power_W, efficacy, both_sides, emission_scale).items()
                if ".emission" not in key}

    monkeypatch.setattr(materials, "camera_glow_props", silent)
    monkeypatch.setattr(scene_loader, "camera_glow_props", silent)


@pytest.mark.parametrize("body, fov_deg, box, same_material", MIRROR_VIEWS, ids=["cover", "bulb"])
def test_AC_11_4_a_mirror_shows_a_glowing_lamp_without_its_glow(tmp_path, monkeypatch, body, fov_deg, box, same_material):
    """Review Focus 1, spec section 6.3: the glow is hidden from mirror rays, so a mirror shows a lamp's glass without its
    glow: its image is that of the same build with the glow's emission left out (a cover's stop-glass stays: it loses the
    reflections of the archglass it replaces, accepted in spec sections 2.2 and 12, so against the glow-off build the image
    legitimately differs and that ratio is only printed). A sphere bulb is stop-glass that passes every ray but the camera's,
    glow on or off, so a mirror shows what is behind it (no black ball where the lamp is mirrored) and its image is also the
    glow-off build's, within the bar (0.9616 with stop-glass, 1.0009 with the archglass bulb it replaces: the glass crossing
    spends two specular vertices of the path). Neither lamp has an inner glow (spec section 6.3: a mirror shows those, and
    only those, glows of a lamp), so both mirror images stay as they are."""
    pkg = lamp_package(tmp_path, body, camera=_mirror_view(fov_deg), mirror=True)
    on = render_layers(pkg, tmp_path, GLOW_ON, ROOM_SAMPLES)
    off = render_layers(pkg, tmp_path, GLOW_OFF, ROOM_SAMPLES, seed=SEED + 1)
    assert np.all(on["EMISSION"] == 0)  # only the mirror shows the lamp
    emitters = lambda props: [name for name in props  # noqa: E731 - the glow's own materials that have an emission colour
                              if name.startswith(("scene.materials.g", "scene.materials.b")) and name.endswith(".emission")]
    assert emitters(properties(pkg, tmp_path, GLOW_ON)[0])
    without_camera_emission(monkeypatch)
    props, _ = properties(pkg, tmp_path, GLOW_ON)
    assert glow_objects(props) and not emitters(props)  # the same glows and bulbs, none of them emitting
    silent = render_layers(pkg, tmp_path, GLOW_ON, ROOM_SAMPLES, seed=SEED + 2)
    image = lambda layers: luminance(layers["RGB"])[box].mean()  # noqa: E731
    print(f"mirror, {body}: the lamp's image glow on / without its glow {image(on) / image(silent):.4f}, "
          f"glow on / glow off build {image(on) / image(off):.4f}")
    assert abs(image(on) / image(silent) - 1) <= CHANGE_MAX
    if same_material:
        assert abs(image(on) / image(off) - 1) <= CHANGE_MAX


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
    drawn = material_props("m0", mat, files, FITTED)["scene.materials.m0.type"] in ("archglass", "glass")
    assert (lamps._World(pkg, FITTED).kt(0) is not None) == drawn
    assert drawn == (name in ("plain transmission", "half transmission", "with a volume", "an unreadable texture",
                              "a truncated texture", "unlit"))


def with_cap(cap):
    """The tunables with `materials.albedoCap` set to `cap`."""
    return {**FITTED, "materials": {**FITTED["materials"], "albedoCap": cap}}


def grey_png(grey: int) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (2, 2), (grey,) * 3).save(out, format="PNG")
    return out.getvalue()


def albedo_world(tunables):
    """A world of base colours for `albedo`: 0 white, 1 cream, 2 dark, 3 a white mirror, 4 a white unlit one, 5 white under a
    white texture (peak 1), 6 white under a dark one (peak 0.585), 7 white under an image that does not decode, 8 a factor of
    1.2 (not a glTF colour, but a file may hold it)."""
    def mat(colour, texture=None, **fields):
        pbr = {"baseColorFactor": [*colour, 1.0]} | ({} if texture is None else {"baseColorTexture": {"index": texture}})
        return {"pbrMetallicRoughness": pbr, **fields}
    white = (1.0, 1.0, 1.0)
    materials = [mat(white), mat((1.0, 1.0, 0.855)), mat((0.2, 0.4, 0.6)),
                 mat(white, extras={"sh3d": {"kind": "mirror"}}), mat(white, extensions={"KHR_materials_unlit": {}}),
                 mat(white, 0), mat(white, 1), mat(white, 2), mat((1.2, 1.0, 0.5))]
    images = [grey_png(255), grey_png(200), b"corrupt"]
    document = {"materials": materials, "textures": [{"source": i} for i in range(3)], "images": [{}] * 3}
    pkg = Package({"lights": {"point": []}, "objects": []}, Gltf(document, [], images), None)
    return lamps._World(pkg, tunables), materials


def test_BL_135_the_planner_sees_the_capped_colour():
    """The reflector's albedo is the colour the renderer draws (`materials.capped_base_colour`, the one function): a colour
    over the cap is scaled with its hue kept, a texture by its brightest texel, a mirror and an unlit material are not
    scaled, an image that does not decode counts as no texture (as the scene loader drops it), and no material at all is
    glTF's white. An untextured matte one is exactly the `kd` `material_props` writes."""
    world, materials = albedo_world(with_cap(0.85))
    assert world.albedo(0) == pytest.approx([0.85] * 3, abs=1e-12)
    assert world.albedo(1) == pytest.approx([0.85, 0.85, 0.72675], abs=1e-12)
    assert list(world.albedo(2)) == [0.2, 0.4, 0.6]
    assert list(world.albedo(3)) == [1.0] * 3 and list(world.albedo(4)) == [1.0] * 3
    assert world.albedo(5) == pytest.approx([0.85] * 3, abs=1e-12)
    assert list(world.albedo(6)) == [1.0] * 3  # peak (200 / 255) ** 2.2 = 0.585, under the cap
    assert world.albedo(7) == pytest.approx([0.85] * 3, abs=1e-12)
    assert world.albedo(8) == pytest.approx([0.85, 0.85 / 1.2, 0.85 * 0.5 / 1.2], abs=1e-12)
    assert world.albedo(None) == pytest.approx([0.85] * 3, abs=1e-12)
    for k in (0, 1, 2):  # what is drawn
        drawn = material_props("m", materials[k], {}, with_cap(0.85))["scene.materials.m.kd"]
        assert list(world.albedo(k)) == drawn


def test_BL_135_the_planner_cap_one_is_identity():
    """At cap 1.0 (off: the value before the settings review turned it on, BL-135) the albedo is the colour factor as the planner read it before the cap, to the bit (so the
    lamps are planned as in 0.8.1), a factor over 1 and textures included."""
    world, materials = albedo_world(with_cap(1.0))
    for k, mat in enumerate(materials):
        raw = np.asarray(mat["pbrMetallicRoughness"]["baseColorFactor"][:3], dtype=np.float64)
        assert np.array_equal(world.albedo(k), raw), k
        assert world.albedo(k).dtype == raw.dtype
    assert np.array_equal(world.albedo(None), np.ones(3))


def test_BL_135_a_white_reflector_glows_dimmer_under_the_cap(tmp_path):
    """End to end: a lamp whose opaque cap is white sends back 0.85 of the light it gets under the cap, so the glass it
    sends it through glows a little dimmer, by the planner's own bounce; the watts are the same."""
    pkg = lamp_package(tmp_path, "glass-opaque")
    (shade,) = [m for m in pkg.gltf.json["materials"] if m["name"] == "lampshade"]
    shade["pbrMetallicRoughness"]["baseColorFactor"] = [1.0, 1.0, 1.0, 1.0]
    (off,) = glows_of(pkg, with_cap(1.0))[2]
    (on,) = glows_of(pkg, with_cap(0.85))[2]
    assert on.power_W == pytest.approx(off.power_W, abs=1e-9)
    assert max(on.colour) < max(off.colour) - 0.01


def test_BL_135_the_shipped_defaults_glow_the_plainest_lamps_under_one_clamp(tmp_path):
    """What ships (BL-135): a lamp whose glass takes under half of the rays (the glass-and-opaque one, 0.45) is a bulb behind
    its shade and glows no glass; a mesh a source sits on stays as drawn and glows nothing; and the night clamp is the day
    clamp, so a night render is clamped as a day one is."""
    # Known gap, Suhayb's BL-135 verdict (7 Dec 2026): at coverGlassMin 0.5 the 0.45-glass lamp plans as a bulb behind its
    # shade, with no glowing cover, so the rule that the glass the light leaves through glows no longer holds for it at the
    # shipped defaults; the fitted 0.2 made it a cover (the glow tests above run on FITTED). Backlog: BL-148.
    _, covers, glows = glows_of(lamp_package(tmp_path / "half", "glass-opaque"), SHIPPED)
    assert covers == [] and glows == []
    plans, covers, glows = glows_of(lamp_package(tmp_path / "sits", "sits-on"), SHIPPED)
    assert [p.bulb_mesh for p in plans] == [()] and covers == [] and glows == []
    assert engine.radiance_clamp(SHIPPED, False) == engine.radiance_clamp(SHIPPED, True) > 0


def test_AC_11_4_the_fast_ray_tests_find_what_the_plain_one_finds(tmp_path):
    """The glow's ray tests that skip most pairs (`_hits_from`, many origins; `_hits_binned`, many rays from one point)
    find exactly the hits of the cone-culled one, on a lamp body of glass and opaque parts."""
    pkg = lamp_package(tmp_path, "glass-opaque-bead")
    body = lamps._World(pkg, FITTED).body(LAMP_OBJECT)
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
    assert [g.primitive for g in glows] == [globe] and len(glows[0].triangles) == len(faces)
    assert best <= FITTED["checks"]["sceneLoadMax_s"] / 10


# -- the sky behind glowing glass (BL-001): by day, with a sky picture ------------------------------------------------------
# The plan's second marker, the stop-glass object id and the glow's light group are added only by day with a sky picture and
# glowing stop-glass; Task 3 reads them in the film. The fixture's window is an open hole (`glass=False`) and the lamp stands
# 1 m in front of it; from the default CAMERA the globe is seen against the ground outside (see `SKY_VIEW`).

DAY_LAMP_AT = (2.0, 1.0, 1.2)
# The render test's view. From the default CAMERA (1.5 m up) the globe is seen against the window with the ground outside
# behind it (the fixture's ground plane is infinite), where no marker is seen; from 1.1 m up its sight line rises, so the
# window shows the sky behind it, still under the mirror (z 1.4 to 2.4) and above the floor
SKY_VIEW = {"position": (2.0, 3.5, 1.1), "forward": (0.0, -1.0, 0.0), "fov_deg": fixturegen.HORIZONTAL_FOV_DEG}
DAY_SIZE = (192, 144)  # the globe is about 10 px across, the mask is 1 over about 40 of them
DAY_SAMPLES = 64


def _sky_map() -> bytes:
    out = io.BytesIO()
    pixels = np.full((32, 64, 3), (150, 170, 200), dtype=np.uint8)
    pixels[:8] = (60, 90, 200)  # a bluer zenith
    Image.fromarray(pixels).save(out, format="PNG")
    return out.getvalue()


SKY_MAP = _sky_map()


def day_lamp_package(tmp_path, body, **options) -> Package:
    """The day fixture with `body` round its light, loaded (`lamp_package` forces `sun=False`): the sun on, a sky picture, the
    window an open hole, the lamp 1 m in front of it: from the default CAMERA the globe is seen against the ground outside
    the window, from `SKY_VIEW` against the sky. `options` go to `make_package` and replace these."""
    options = {"sun": True, "sky_texture": SKY_MAP, "glass": False, "lamp_at": DAY_LAMP_AT, "camera": None} | options
    return load_package(fixturegen.make_package(tmp_path / "package", lamp_body=body, **options))


def ids_of(pkg, work, config) -> dict[str, str]:
    """name -> value of the `.id` properties of the built scene that the loader sets or leaves at their default, which
    `properties()` leaves out: every light's light group (`scene.lights.<name>.id`), every material's `emission.id`, and the
    materials' and objects' `id` that is `UNLIT_ID` or `STOP_GLASS_ID`. A material or object that has no `id` gets a random
    one from LuxCore, different on every build, so those are not in the result."""
    scene, _ = build_scene(pkg, work, config)
    props = scene.ToProperties()
    ours = {str(materials.UNLIT_ID), str(STOP_GLASS_ID)}
    ids = {name: props.Get(name).GetString() for name in props.GetAllNames() if name.endswith(".id")}
    return {name: value for name, value in ids.items()
            if name.startswith("scene.lights.") or name.endswith(".emission.id") or value in ours}


def material_of_objects(scene) -> dict[str, str]:
    """object name -> the name of its material, every object of the built scene."""
    props = scene.ToProperties()
    return {obj.split(".")[2]: props.Get(f"{obj}.material").GetString() for obj in props.GetAllUniqueSubNames("scene.objects")}


def _glass_and_sits_on():
    """A glass globe with a source in it, and beside it an opaque ball a second source sits on (`lamp_sources` 2): the
    scene has stop-glass and a glowing opaque bulb mesh."""
    left = np.array(fixturegen.LAMP) - (fixturegen.TWO_GLOBES_HALF_GAP_M, 0, 0)
    right = np.array(fixturegen.LAMP) + (fixturegen.TWO_GLOBES_HALF_GAP_M, 0, 0)
    ball = fixturegen._icosphere(right - (0, 0, 0.024), 0.024)
    return [("glass", *fixturegen._icosphere(left, 0.08)), ("opaque", *ball)], [tuple(left), tuple(right)]


def test_BL_001_a_glowing_lamp_before_a_sky_picture_by_day_gets_the_second_marker(tmp_path, monkeypatch):
    """The second marker is the first's twin in light group 2, seen after a specular bounce; the globe's object has the
    stop-glass id and its glow the glow's light group. A sphere bulb is stop-glass as well. A glowing opaque bulb mesh is
    not stop-glass and keeps its object id, but its glow joins the group when the scene has stop-glass: the glow behind a
    glass cover must not count as sky."""
    marker = f"scene.lights.{SKY_MARKER2_LIGHT}"
    loaded = {}
    real = scene_loader._add_sky_behind_glass

    def spy(props, stop_glass, glows):
        real(props, stop_glass, glows)
        loaded["props"] = props  # the loader's own properties: LuxCore does not report a light's `importance`

    monkeypatch.setattr(scene_loader, "_add_sky_behind_glass", spy)
    pkg = day_lamp_package(tmp_path, "glass")
    (globe,) = lamp_primitives(pkg)
    props, stats = properties(pkg, tmp_path, GLOW_ON)
    ids = ids_of(pkg, tmp_path, GLOW_ON)
    scene, _ = build_scene(pkg, tmp_path, GLOW_ON)
    built = scene.ToProperties()
    assert stats.sky_behind_glass is True and stats.sky_picture is not None
    assert props[f"{marker}.type"] == "constantinfinite"
    assert built.Get(f"{marker}.color").GetFloats() == pytest.approx([SKY_MARKER_RADIANCE] * 3)
    assert loaded["props"].Get(f"{marker}.importance").GetFloat() == 0.0
    assert [props[f"{marker}.visibility.indirect.{kind}.enable"] for kind in ("diffuse", "glossy", "specular")] == ["0", "0", "1"]
    assert ids[f"{marker}.id"] == str(SKY_MARKER2_GROUP) == "2"
    assert ids[f"scene.lights.{SKY_MARKER_LIGHT}.id"] == str(SKY_MARKER_GROUP)  # the first marker as it was
    assert props[f"scene.lights.{SKY_MARKER_LIGHT}.visibility.indirect.specular.enable"] == "0"
    assert ids[f"scene.objects.g{globe}.id"] == str(STOP_GLASS_ID) == "4243"
    assert ids[f"scene.materials.g{globe}.emission.id"] == str(GLOW_GROUP) == "3"
    assert f"scene.objects.o{globe}.material" not in props  # the globe is drawn by its glow's object, not its own
    assert ids["scene.lights.p0.id"] == "0"  # the room's light stays in the default group

    bare = day_lamp_package(tmp_path / "bare", "bare")
    (stick,) = lamp_primitives(bare)
    ids = ids_of(bare, tmp_path / "bare", GLOW_ON)
    assert properties(bare, tmp_path / "bare", GLOW_ON)[1].sky_behind_glass is True
    assert ids["scene.objects.b0.id"] == "4243" and ids["scene.materials.b0.emission.id"] == "3"
    assert ids.get(f"scene.objects.o{stick}.id") != "4243"

    monkeypatch.setitem(fixturegen.LAMP_BODIES, "glass-and-sits-on", _glass_and_sits_on)
    mixed = day_lamp_package(tmp_path / "mixed", "glass-and-sits-on", lamp_sources=2)
    globe, ball = lamp_primitives(mixed)
    ids = ids_of(mixed, tmp_path / "mixed", GLOW_ON)
    assert properties(mixed, tmp_path / "mixed", GLOW_ON)[1].sky_behind_glass is True
    assert ids[f"scene.objects.g{globe}.id"] == "4243" and ids[f"scene.materials.g{globe}.emission.id"] == "3"
    assert ids[f"scene.materials.g{ball}.emission.id"] == "3"  # the opaque bulb mesh glows too ...
    assert ids.get(f"scene.objects.g{ball}.id") != "4243"  # ... and is no stop-glass


def test_BL_001_an_object_without_a_material_is_left_alone(monkeypatch):
    """`_add_sky_behind_glass` reads each object's material in the loader's own properties; an object that has none yet
    (nothing in the loader declares one, but the properties are LuxCore's to read) gets no id and raises nothing."""
    props = pyluxcore.Properties()
    for name, value in {"scene.objects.bare.shape": "s0", "scene.objects.glass.shape": "s1",
                        "scene.objects.glass.material": "g1", "scene.objects.other.material": "m0"}.items():
        props.Set(pyluxcore.Property(name, value))
    scene_loader._add_sky_behind_glass(props, ("g1",), ("g1",))
    assert props.Get("scene.objects.glass.id").GetInt() == STOP_GLASS_ID
    assert not props.IsDefined("scene.objects.bare.id") and not props.IsDefined("scene.objects.other.id")


NOTHING_ADDED = {
    "the same lamp at night": (dict(sun=False), "glass", GLOW_ON),
    "by day under a physical sky": (dict(sky_texture=None), "glass", GLOW_ON),
    "a sky picture by day with no lamp": ({}, None, GLOW_ON),
    "glow off": ({}, "glass", GLOW_OFF),
    "an opaque bulb mesh and no stop-glass": ({}, "sits-on", GLOW_ON),
}


@pytest.mark.parametrize("case", NOTHING_ADDED)
def test_BL_001_without_a_sky_picture_by_day_or_without_stop_glass_the_scene_is_0_7_0s(tmp_path, monkeypatch, case):
    """No second marker, no stop-glass id, no glow group and no film outputs for them: the scene's properties, ids included,
    are those of a build in which `_add_sky_behind_glass` does nothing at all."""
    options, body, config = NOTHING_ADDED[case]
    pkg = day_lamp_package(tmp_path, body, **options)
    props, stats = properties(pkg, tmp_path, config)
    ids = ids_of(pkg, tmp_path, config)
    monkeypatch.setattr(scene_loader, "_add_sky_behind_glass", lambda *args: None)
    assert (props, ids) == (properties(pkg, tmp_path, config)[0], ids_of(pkg, tmp_path, config))
    assert stats.sky_behind_glass is False
    assert f"scene.lights.{SKY_MARKER2_LIGHT}.type" not in props and f"scene.lights.{SKY_MARKER2_LIGHT}.id" not in ids
    assert str(STOP_GLASS_ID) not in ids.values()
    assert all(value == "0" for name, value in ids.items() if name.endswith(".emission.id"))


class _Recorded:
    """The names of the materials `materials.stop_glass_props` and `materials.camera_glow_props` were asked for: the
    independent record of what the loader drew as stop-glass and as a glow, kept by spying where `scene_loader` and
    `materials.bulb_props` call them."""

    def __init__(self, monkeypatch):
        self.stop, self.glow = [], []
        stop, glow = materials.stop_glass_props, materials.camera_glow_props

        def spy_stop(name, *args):
            self.stop.append(name)
            return stop(name, *args)

        def spy_glow(name, *args):
            self.glow.append(name)
            return glow(name, *args)

        for module in (materials, scene_loader):
            monkeypatch.setattr(module, "stop_glass_props", spy_stop)
            monkeypatch.setattr(module, "camera_glow_props", spy_glow)


@pytest.mark.parametrize("body, options", [
    ("glass", {}), ("double-glass", {}), ("glass-opaque", {}), ("bulb-in-band", {}), ("bare", {}), ("shade", {}),
    ("two-globes", {"lamp_sources": 2}), ("glass-and-sits-on", {"lamp_sources": 2})])
def test_BL_001_every_object_drawn_as_stop_glass_has_the_id_and_no_other_does(tmp_path, monkeypatch, body, options):
    """Objects are made in several places (a cover's `g<p>`, a glass bulb mesh's, a sphere bulb's `b<k>`, the rest of a
    glowing primitive `o<p>`, a mirrored copy `o<p>r`): the record of what `stop_glass_props` and `camera_glow_props` were asked
    for says which materials are stop-glass and which glow, whichever step drew the object, and the built scene must agree:
    every object of a stop-glass material has `STOP_GLASS_ID` and no other object has, every glowing material has
    `GLOW_GROUP` and no other material has."""
    monkeypatch.setitem(fixturegen.LAMP_BODIES, "glass-and-sits-on", _glass_and_sits_on)
    seen = _Recorded(monkeypatch)
    pkg = day_lamp_package(tmp_path, body, **options)
    scene, stats = build_scene(pkg, tmp_path, GLOW_ON)
    built = scene.ToProperties()
    assert seen.stop and set(seen.stop) <= set(seen.glow) and stats.sky_behind_glass is True
    objects = material_of_objects(scene)
    stop_glass = {obj for obj, material in objects.items() if material in set(seen.stop)}
    assert stop_glass  # at least one object is drawn as stop-glass
    for obj, material in objects.items():
        assert (built.Get(f"scene.objects.{obj}.id").GetInt() == STOP_GLASS_ID) == (obj in stop_glass), obj
    for material in built.GetAllUniqueSubNames("scene.materials"):
        name = material.split(".")[2]
        assert (built.Get(f"{material}.emission.id").GetInt() == GLOW_GROUP) == (name in set(seen.glow)), name


def _project(render, point, width, height):
    """(column, row) of the point, in pixels, seen from the package's camera (rows run down)."""
    camera = render["camera"]
    forward, up = np.array(camera["forward"]), np.array(camera["up"])
    right = np.cross(forward, up)
    d = np.array(point, dtype=np.float64) - camera["position"]
    half = math.tan(math.radians(camera["horizontalFov_deg"]) / 2)
    return (width / 2 * (1 + d @ right / (d @ forward) / half), height / 2 * (1 - d @ up / (d @ forward) / (half * height / width)))


def _box(render, x0, x1, z0, z1, y, width, height, grow=0.0):
    """The (rows, columns) slices of the image of the rectangle x0..x1, z0..z1 at depth y, `grow` pixels larger on each side."""
    corners = np.array([_project(render, (x, y, z), width, height) for x in (x0, x1) for z in (z0, z1)])
    (left, top), (right, bottom) = corners.min(axis=0), corners.max(axis=0)  # the camera looks south: +X is on its left
    return (slice(max(int(top - grow), 0), min(int(bottom + grow) + 1, height)),
            slice(max(int(left - grow), 0), min(int(right + grow) + 1, width)))


def test_BL_001_the_second_marker_reads_the_sky_past_glowing_glass_only(tmp_path):
    """CPU, 64 samples, from `SKY_VIEW`. Where the stop-glass mask is 1 and the glow-off build (the globe as archglass, a window
    to the sky) has its mark at least 0.5, the second marker less the first's is that mark (within 10 %: the sky past the stop-glass,
    kt 1, as the glow-off build shows it). On open sky the two marks are the same sky, the difference under `skyLayers.settleFloor`.
    The stop-glass mask is 0 on the mirror and on the floor."""
    width, height = DAY_SIZE
    pkg = day_lamp_package(tmp_path, "glass", mirror=True, width=width, height=height, camera=SKY_VIEW)
    on = render_layers(pkg, tmp_path / "on", GLOW_ON, DAY_SAMPLES, extra=("mark1", "mark2", "stop"))
    off = render_layers(pkg, tmp_path / "off", GLOW_OFF, DAY_SAMPLES, seed=SEED + 1, extra=("mark1",))
    mark = lambda layer: layer.mean(axis=2) / SKY_MARKER_RADIANCE  # noqa: E731 - the share of camera paths, over the channels
    first, second, stop, before = mark(on["mark1"]), mark(on["mark2"]), on["stop"], mark(off["mark1"])
    past = (stop == 1) & (before >= 0.5)
    assert past.sum() >= 20, past.sum()
    ratio = (second - first)[past].mean() / before[past].mean()
    print(f"stop-glass pixels {past.sum()}: (m2 - m1) / glow-off mark {ratio:.3f}")
    assert ratio == pytest.approx(1.0, abs=0.1)
    assert first[past].max() <= SETTLE_FLOOR  # the first marker is blind past the stop-glass

    render = pkg.render
    globe = _box(render, 2 - 0.12, 2 + 0.12, 1.2 - 0.12, 1.2 + 0.12, 1.0, width, height, grow=3)
    window = np.zeros((height, width), dtype=bool)
    window[_box(render, 1.0, 3.0, 0.9, 2.0, 0.0, width, height, grow=-4)] = True
    window[int(0.45 * height):] = False  # the rows above the horizon: lower ones see the ground outside
    window[_box(render, *fixturegen.MIRROR[:2], *fixturegen.MIRROR[2:], fixturegen.MIRROR_Y, width, height, grow=4)] = False
    window[globe] = False
    assert window.sum() >= 100
    difference = second - first
    print(f"open sky {window.sum()} pixels: m2 - m1 in [{difference[window].min():.4f}, {difference[window].max():.4f}]")
    assert np.abs(difference[window]).max() < SETTLE_FLOOR
    assert first[window].min() > 0.5  # it is the sky: the marks are not both 0

    mirror = _box(render, *fixturegen.MIRROR[:2], *fixturegen.MIRROR[2:], fixturegen.MIRROR_Y, width, height, grow=-2)
    floor = slice(int(_project(render, (2.0, 0.0, 0.0), width, height)[1]) + 2, height)
    assert stop[mirror].size and stop[floor].size and stop[mirror].max() == 0 and stop[floor].max() == 0


# ---- BL-089: the glow dark, the glass and its planning unchanged (renderer 0.8.1, `render --dark-glow`) ----

def with_dark_glow(**lamps_changes):
    """The lamps planned and drawn as with the glow, its emission at 0 (`lamps.glowEmission` 0, as `--dark-glow` sets it)."""
    return with_glow(1, glowEmission=0, **lamps_changes)


def test_BL_089_dark_glow_changes_only_the_glow_gain(tmp_path):
    """TH-56's baseline must differ from the glow-on render by the glow alone: every property of the built scene is the
    same, but each glowing material's `emission.gain`, which is 0 (the gain, not the colour: LuxCore normalises a
    power-given emission by its colour, the gain multiplies after). Stop-glass, its id, the glow's light group and the
    second sky marker are there in both."""
    assert FITTED["lamps"]["glowEmission"] == 1
    pkg = day_lamp_package(tmp_path, "glass")
    work = tmp_path / "work"
    on, _ = properties(pkg, work, GLOW_ON)
    on_ids = ids_of(pkg, work, GLOW_ON)
    dark, _ = properties(pkg, work, with_dark_glow())
    dark_ids = ids_of(pkg, work, with_dark_glow())
    assert set(on) == set(dark)
    differs = {name for name in on if on[name] != dark[name]}
    assert differs, "the scene has glowing materials"
    assert all(name.endswith(".emission.gain") for name in differs), differs
    for name in differs:  # all three channels (GetString shows the first only)
        material = name.split(".")[2]
        assert material_floats(pkg, work, with_dark_glow(), material, "emission.gain") == [0.0, 0.0, 0.0]
        assert material_floats(pkg, work, GLOW_ON, material, "emission.gain") == pytest.approx(
            [materials.GLOW_MAP_GAIN] * 3)
    assert on_ids == dark_ids
    assert str(STOP_GLASS_ID) in on_ids.values()
    assert any(name.startswith(f"scene.lights.{SKY_MARKER2_LIGHT}.") for name in dark)
    assert any(value == str(GLOW_GROUP) for name, value in dark_ids.items() if name.endswith(".emission.id"))
