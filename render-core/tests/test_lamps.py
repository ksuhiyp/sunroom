# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""AC-11-4: `lamps.plan_lamps` casts fixed rays from each point light against its own lamp body and decides what the
lamp becomes: an invisible sphere light (no body), a glowing glass cover, or a bulb. No rendering here: the planner is
pure geometry. Every bar is read from config/tunables.json, none is typed in."""
import copy
import dataclasses
import io
import time

import numpy as np
import pytest
from PIL import Image

import fixturegen
from sunroom_render import lamps, materials
from sunroom_render.config import load_config
from sunroom_render.contract import load_package
from sunroom_render.glb import Primitive

SHIPPED = load_config().tunables
# The reviewed defaults (BL-135) switch off the lamp planner's fitted rules, which stay in the code: the bulb sizing
# (`bulbMeshRadiusFactor`, `bulbFraction`), the sitting-on rule (`sitsOnGlows`), the cover's primitive share and the kind
# bars (`bareMissMin`, `coverGlassMin`). The planner tests below read `FITTED`, the shipped tunables with the values the
# rules were fitted to (the file's defaults before the review), so each rule stays covered; the tests of what ships use
# `SHIPPED` and say so. `fixturegen.FITTED_LAMPS` holds the fitted values (one copy for both lamp test files).
FITTED = {**SHIPPED, "lamps": {**SHIPPED["lamps"], **fixturegen.FITTED_LAMPS}}
SETTINGS = FITTED["lamps"]
LAMP_OBJECT = "pieceOfFurniture-lamp-1"
KT = (0.9, 0.8, 0.7)  # a glass that passes this per channel
POWER_W = 40.0


def load(tmp_path, body, **options):
    """The fixture package with `body` round its light, as a night scene, loaded; and the primitives of its lamp body."""
    pkg = load_package(fixturegen.make_package(tmp_path, sun=False, lamp_body=body, **options))
    return pkg


def lamp_primitives(pkg):
    """Indices of the primitives of the lamp object's own nodes, in the order of the lamp body's parts."""
    (obj,) = [o for o in pkg.render["objects"] if o["id"] == LAMP_OBJECT]
    return [i for i, p in enumerate(pkg.gltf.primitives) if p.node in obj["nodes"]]


def plan(pkg, tunables=FITTED):
    return lamps.plan_lamps(pkg, tunables)


def tunables_with(**changes):
    copied = copy.deepcopy(FITTED)
    copied["lamps"].update(changes)
    return copied


def material_named(pkg, name):
    (index,) = [i for i, m in enumerate(pkg.gltf.json["materials"]) if m["name"] == name]
    return index


def add_body_primitive(pkg, positions, indices, material):
    """Adds a primitive to the lamp object's own mesh node, in memory: a part the fixture has no body for."""
    node = pkg.gltf.primitives[lamp_primitives(pkg)[0]].node
    pkg.gltf.primitives.append(Primitive(np.asarray(positions, dtype=np.float32), None, None,
                                         np.asarray(indices, dtype=np.uint32), material, node))
    return len(pkg.gltf.primitives) - 1


def sphere(centre, radius, subdivisions=2):
    positions, indices, _ = fixturegen._icosphere(centre, radius, subdivisions)
    return positions, indices


def winding_normals(pkg, primitive_index, rewound):
    """Per triangle of a primitive wound as `rewound` says: the normal the winding gives it (not unit length) and its
    centroid."""
    positions = pkg.gltf.primitives[primitive_index].positions.astype(np.float64)
    triangle = positions[rewound]
    return np.cross(triangle[:, 1] - triangle[:, 0], triangle[:, 2] - triangle[:, 0]), triangle.mean(axis=1)


# -- which kind a lamp becomes ------------------------------------------------------------------------------------------

def _glass(p):
    assert p.kind == lamps.COVER and p.glass >= 0.95


def _glass_opaque(p):
    assert p.kind == lamps.COVER and 0.3 <= p.glass <= 0.7 and p.miss > 0.1


def _shade(p):
    assert p.kind == lamps.BULB and 0.3 <= p.miss <= 0.7


def _bare(p):
    assert p.kind == lamps.BULB and p.miss >= SETTINGS["bareMissMin"]


def _none(p):
    assert p.kind == lamps.NONE and not p.off


@pytest.mark.parametrize("body, check", [("glass", _glass), ("glass-opaque", _glass_opaque), ("shade", _shade),
                                         ("bare", _bare), (None, _none)])
def test_AC_11_4_each_fixture_body_gets_its_kind(tmp_path, body, check):
    plans, covers = plan(load(tmp_path, body))
    (p,) = plans
    check(p)
    assert abs(p.miss + p.glass + p.opaque - 1) < 1e-9
    assert (len(covers) == 1) == (p.kind == lamps.COVER)


def test_AC_11_4_a_cover_holds_the_glass_primitives_the_rays_hit_first_and_not_the_opaque_ones(tmp_path):
    pkg = load(tmp_path, "glass-opaque")
    (p,), (cover,) = plan(pkg)
    glass_band, opaque_cap = lamp_primitives(pkg)
    assert p.cover == (glass_band,) and cover.primitives == (glass_band,) and opaque_cap not in cover.primitives
    assert cover.object_id == LAMP_OBJECT and cover.sources == (0,)


def test_BL_135_the_shipped_defaults_plan_the_plainest_lamps(tmp_path):
    """The settings review's lamp defaults (BL-135): a cover needs half of the rays on glass (`coverGlassMin` 0.5, the
    glass-and-opaque lamp, 0.45 glass, is a bulb behind its shade), every glass primitive a ray leaves through glows
    (`coverPrimitiveShareMin` 0), a bulb is the sphere at SH3D's own light radius (`bulbFraction` off: it is not cut to
    fit the nearest triangle), and a mesh a source sits on stays as drawn (`sitsOnGlows` 0, `bulbMeshRadiusFactor` off)."""
    lamps_ = SHIPPED["lamps"]
    assert (lamps_["bareMissMin"], lamps_["coverGlassMin"], lamps_["coverPrimitiveShareMin"], lamps_["sitsOnGlows"]) == (
        0.5, 0.5, 0, 0)
    assert lamps_["bulbMeshRadiusFactor"] >= 1e9 and lamps_["bulbFraction"] >= 1e9
    (glass_p,), (cover,) = plan(load(tmp_path / "glass", "glass"), SHIPPED)
    assert glass_p.kind == lamps.COVER and cover.primitives == glass_p.cover
    (half_glass,), covers = plan(load(tmp_path / "half", "glass-opaque"), SHIPPED)
    assert half_glass.glass < lamps_["coverGlassMin"] and half_glass.kind == lamps.BULB and not covers
    pkg = load(tmp_path / "bare", "bare")
    (bare,), _ = plan(pkg, SHIPPED)
    (light,) = pkg.render["lights"]["point"]
    assert bare.kind == lamps.BULB and bare.bulb_radius_m == pytest.approx(light["radius_m"])
    # Known gap, Suhayb's BL-135 verdict (7 Dec 2026): AC-11-4's "a bulb fits inside its body" holds only with
    # lamps.bulbFraction set (the fitted 0.5, see test_AC_11_4_a_bulb_fits_inside_its_body); at the shipped default the
    # sphere at the light's radius reaches past the nearest triangle of a bare lamp's stick. In the backlog.
    assert bare.bulb_radius_m > bare.nearest_m
    pkg = load(tmp_path / "sits", "sits-on")
    (ball,) = lamp_primitives(pkg)
    (sits,), _ = plan(pkg, SHIPPED)
    assert sits.sits_on == (ball,) and sits.bulb_mesh == () and sits.bulb_radius_m == lamps_["bulbMinRadius_m"]


@pytest.mark.parametrize("body, detail", [("glass", lamps.INSIDE_GLASS), ("glass-opaque", lamps.GLASS_PLUS_OPAQUE),
                                          ("shade", lamps.OPEN_SHADE), ("bare", lamps.BARE), ("sits-on", lamps.BARE),
                                          (None, lamps.NONE)])
def test_AC_11_4_the_detail_class_names_each_fixture_body(tmp_path, body, detail):
    (p,), _ = plan(load(tmp_path, body))
    assert lamps.detail_class(p) == detail


def test_AC_11_4_a_nearly_closed_shade_is_its_own_detail_class(tmp_path):
    (p,), _ = plan(load(tmp_path, "shade"))
    assert lamps.detail_class(dataclasses.replace(p, miss=FITTED["lamps"]["openShadeMissMin"] / 2)) == lamps.NEARLY_CLOSED


# -- what a cover lets out ----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("body, power", [("glass", 1), ("double-glass", 2)])
def test_AC_11_4_what_passes_a_glass_shell_is_its_transmission(tmp_path, body, power):
    (p,), _ = plan(load(tmp_path, body, lamp_glass_colour=KT))
    assert p.kind == lamps.COVER
    assert p.passed == pytest.approx([k ** power for k in KT], abs=0.02)


def test_AC_11_4_rays_that_hit_an_opaque_part_first_pass_nothing(tmp_path):
    pkg = load(tmp_path, "glass-opaque", lamp_glass_colour=KT)
    (p,), _ = plan(pkg)
    assert p.opaque > 0.2  # the cap
    assert p.passed == pytest.approx([k * p.glass for k in KT], abs=1e-9)  # only the rays through the glass band count
    (p,), _ = plan(load(tmp_path / "shade", "shade", lamp_glass_colour=KT))
    assert p.passed == (0.0, 0.0, 0.0)


def test_AC_11_4_a_ray_that_crosses_glass_and_then_meets_an_opaque_part_passes_nothing(tmp_path):
    pkg = load(tmp_path, "glass", lamp_glass_colour=KT)
    positions, indices = sphere(fixturegen.LAMP, 0.12)  # an opaque shell round the glass globe
    add_body_primitive(pkg, positions, indices, material_named(pkg, "lampshade"))
    (p,), _ = plan(pkg)
    assert p.glass >= 0.95 and p.passed == (0.0, 0.0, 0.0)


def test_AC_11_4_a_cover_emits_what_its_sources_let_out_in_their_colours(tmp_path):
    pkg = load(tmp_path, "glass-opaque", lamp_glass_colour=KT, lamp_power_W=POWER_W)
    pkg.render["lights"]["point"][0]["color"] = tint = [1.0, 0.5, 0.25]
    (p,), (cover,) = plan(pkg)
    # no sphere kept: the source's colour times what the glass band passes plus what misses everything, per channel
    assert cover.colour == pytest.approx([c * (k * p.glass + p.miss) for c, k in zip(tint, KT)], abs=1e-9)
    assert cover.power_W == pytest.approx(POWER_W)


def test_AC_11_4_two_sources_in_one_lamp_share_one_cover_and_sum_their_watts(tmp_path):
    pkg = load(tmp_path, "glass", lamp_sources=2, lamp_power_W=POWER_W, lamp_glass_colour=KT)
    plans, covers = plan(pkg)
    (cover,) = covers
    assert [p.kind for p in plans] == [lamps.COVER, lamps.COVER] and cover.sources == (0, 1)
    assert cover.power_W == pytest.approx(2 * POWER_W)
    (globe,) = lamp_primitives(pkg)
    assert cover.primitives == (globe,)  # a glass primitive belongs to one cover, hit by both sources or not
    assert cover.centre == pytest.approx(fixturegen.LAMP, abs=1e-9)  # the power-weighted mean of two sources 2 cm apart
    assert cover.colour == pytest.approx(KT, abs=0.02)


def test_AC_11_4_a_glass_primitive_belongs_to_one_cover_even_when_two_objects_list_its_node(tmp_path):
    pkg = load(tmp_path, "glass", lamp_power_W=POWER_W)
    (globe,) = lamp_primitives(pkg)
    (obj,) = [o for o in pkg.render["objects"] if o["id"] == LAMP_OBJECT]
    twin = copy.deepcopy(pkg.render["lights"]["point"][0])
    twin["objectId"] = "pieceOfFurniture-lamp-2"
    pkg.render["lights"]["point"].append(twin)
    pkg.render["objects"].append({"id": twin["objectId"], "type": "light", "nodes": list(obj["nodes"]), "levelId": None})
    plans, covers = plan(pkg)
    assert [c.object_id for c in covers] == [LAMP_OBJECT] and covers[0].primitives == (globe,)  # the first claims it
    assert [p.kind for p in plans] == [lamps.COVER, lamps.NONE]  # the second keeps its invisible sphere light
    assert not plans[1].off and plans[1].cover == ()


def test_AC_11_4_two_lamps_of_one_home_have_one_cover_each(tmp_path):
    pkg = load(tmp_path, "glass", lamp_power_W=POWER_W)
    second = copy.deepcopy(pkg.render["lights"]["point"][0])
    second["objectId"] = "pieceOfFurniture-lamp-2"
    second["sourceIndex"] = 0
    pkg.render["lights"]["point"].append(second)
    pkg.render["objects"].append({"id": "pieceOfFurniture-lamp-2", "type": "light", "nodes": [], "levelId": None})
    plans, covers = plan(pkg)
    assert [p.kind for p in plans] == [lamps.COVER, lamps.NONE]  # the second has no body
    assert [c.object_id for c in covers] == [LAMP_OBJECT]


# -- the bulb ------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("body, nearest", [("shade", 0.04), ("bare", 0.015)])
def test_AC_11_4_a_bulb_fits_inside_its_body(tmp_path, body, nearest):
    pkg = load(tmp_path, body)
    (p,), covers = plan(pkg)
    (light,) = pkg.render["lights"]["point"]
    f, floor = SETTINGS["bulbFraction"], SETTINGS["bulbMinRadius_m"]
    assert p.kind == lamps.BULB and not covers and p.bulb_mesh == ()
    assert p.nearest_m == pytest.approx(nearest, abs=1e-4)  # the fixture's own geometry
    assert p.bulb_radius_m == pytest.approx(max(floor, min(light["radius_m"], f * p.nearest_m)))
    if f * p.nearest_m >= floor:
        assert p.bulb_radius_m < p.nearest_m
    assert p.bulb_radius_m <= light["radius_m"]


def test_AC_11_4_a_bulb_never_gets_smaller_than_its_floor(tmp_path):
    (p,), _ = plan(load(tmp_path, "bare"), tunables_with(bulbFraction=1e-6))
    assert p.bulb_radius_m == SETTINGS["bulbMinRadius_m"]


def test_AC_11_4_a_source_sitting_on_a_mesh_skips_it_for_the_class_and_makes_it_the_bulb(tmp_path):
    pkg = load(tmp_path, "sits-on")
    (ball,) = lamp_primitives(pkg)
    (p,), covers = plan(pkg)
    assert p.sits_on == p.bulb_mesh == (ball,) and p.kind == lamps.BULB and not covers
    assert (p.miss, p.glass, p.opaque) == (1.0, 0.0, 0.0)  # nothing is left of the body once the ball is skipped
    assert p.nearest_m is None and p.bulb_radius_m is None  # the ball is the bulb: no sphere is added


def shade_sized_sphere(pkg):
    """A sphere a source stands on the bottom of: its surface passes through the lamp's source, and it is larger than a bulb
    by more than `lamps.bulbMeshRadiusFactor` times the light's `radius_m`. Added to the lamp's own body, in memory."""
    radius = (SETTINGS["bulbMeshRadiusFactor"] + 1) * fixturegen.LAMP_RADIUS_M
    positions, indices = sphere(np.array(fixturegen.LAMP) + (0, 0, radius), radius)
    return add_body_primitive(pkg, positions, indices, material_named(pkg, "lampshade"))


def test_AC_11_4_a_shade_sized_mesh_the_source_sits_on_stays_as_drawn_and_gets_the_floor_sphere(tmp_path):
    pkg = load(tmp_path, "bare")
    (before,), _ = plan(pkg)
    assert before.sits_on == ()  # the stick's top is 1.5 cm under the source: nothing to sit on yet
    big = shade_sized_sphere(pkg)
    (p,), covers = plan(pkg)
    assert p.kind == lamps.BULB and not covers
    assert p.sits_on == (big,) and p.bulb_mesh == ()  # it stays as drawn: it is a shade, not a bulb
    assert p.bulb_radius_m == SETTINGS["bulbMinRadius_m"]  # a sphere on its surface reaches out of it by the floor only


def test_AC_11_4_of_two_meshes_a_source_sits_on_only_the_bulb_sized_one_glows(tmp_path):
    pkg = load(tmp_path, "sits-on")
    (ball,) = lamp_primitives(pkg)
    big = shade_sized_sphere(pkg)
    (p,), _ = plan(pkg)
    assert p.sits_on == (ball, big)  # the source stands on both
    assert p.bulb_mesh == (ball,)  # the ball's bounding radius, 0.0416 m (1.28 radius_m), is under factor x radius_m: it is the bulb, the big one stays as drawn
    assert p.bulb_radius_m is None  # the bulb mesh is the bulb: no sphere is added


@pytest.mark.parametrize("radius_m", [0.0, 1e-9])
def test_AC_11_4_a_light_of_radius_0_glows_no_mesh_and_draws_the_floor_sphere(tmp_path, radius_m):
    pkg = load(tmp_path, "sits-on")
    (ball,) = lamp_primitives(pkg)
    pkg.render["lights"]["point"][0]["radius_m"] = radius_m  # in memory: no mesh is as small as this light
    (p,), _ = plan(pkg)  # nothing raises
    assert p.kind == lamps.BULB and p.sits_on == (ball,) and p.bulb_mesh == ()
    assert p.bulb_radius_m == SETTINGS["bulbMinRadius_m"]


def test_AC_11_4_with_sits_on_glows_off_the_mesh_stays_as_drawn_and_the_sphere_bulb_is_only_the_floor(tmp_path):
    pkg = load(tmp_path, "sits-on")
    (ball,) = lamp_primitives(pkg)
    (p,), _ = plan(pkg, tunables_with(sitsOnGlows=0))
    assert p.kind == lamps.BULB and p.sits_on == (ball,) and p.bulb_mesh == ()
    assert p.nearest_m is None
    assert p.bulb_radius_m == SETTINGS["bulbMinRadius_m"]  # not radius_m: that would poke out of the ball it sits on


@pytest.mark.parametrize("glows", [1, 0])
def test_AC_11_4_a_glass_mesh_a_bulb_source_sits_on_is_its_bulb_like_an_opaque_one(tmp_path, glows):
    pkg = load(tmp_path, "sits-on")
    (ball,) = lamp_primitives(pkg)
    pkg.gltf.primitives[ball].material = material_named(pkg, "lampglass")  # the same ball, now glass
    (p,), covers = plan(pkg, tunables_with(sitsOnGlows=glows))
    assert p.kind == lamps.BULB and not covers and p.cover == () and p.sits_on == (ball,)
    if glows:  # it emits the source's watts, and no sphere is added
        assert p.bulb_mesh == (ball,) and p.bulb_radius_m is None
    else:  # it stays plain glass, with the floor's sphere on it
        assert p.bulb_mesh == () and p.bulb_radius_m == SETTINGS["bulbMinRadius_m"]


@pytest.mark.parametrize("glass", [False, True])
@pytest.mark.parametrize("glows", [1, 0])
def test_AC_11_4_no_sphere_bulb_reaches_outside_a_mesh_the_source_sits_on(tmp_path, glass, glows):
    """The anti-goal "a bulb poking through glass or a shade": the source stands on the ball's surface, so a sphere bulb of
    radius r reaches out of the ball by about r. It must be none (the ball is the bulb), or the floor's."""
    pkg = load(tmp_path, "sits-on")
    (ball,) = lamp_primitives(pkg)
    if glass:
        pkg.gltf.primitives[ball].material = material_named(pkg, "lampglass")
    (p,), _ = plan(pkg, tunables_with(sitsOnGlows=glows))
    assert p.sits_on == (ball,)
    (light,) = pkg.render["lights"]["point"]
    assert p.bulb_radius_m is None or p.bulb_radius_m <= SETTINGS["bulbMinRadius_m"] < light["radius_m"]
    assert (p.bulb_radius_m is None) == bool(glows)


def test_AC_11_4_the_bounding_radius_is_half_the_diagonal_of_the_axis_aligned_box():
    tris = np.array([[[0, 0, 0], [0.3, 0, 0], [0, 0.4, 0]], [[0.1, 0.1, 0.1], [0, 0, 1.2], [0.3, 0.4, 0.5]]])
    assert lamps._bounding_radius(tris) == pytest.approx(0.5 * np.linalg.norm([0.3, 0.4, 1.2]))  # 0.65: a 0.3 x 0.4 x 1.2 box
    assert lamps._bounding_radius(np.zeros((0, 3, 3))) == 0.0  # no triangles, no size


def test_AC_11_4_a_glass_mesh_a_covered_source_sits_on_joins_its_cover(tmp_path):
    pkg = load(tmp_path, "glass")
    (globe,) = lamp_primitives(pkg)
    positions, indices = sphere(np.array(fixturegen.LAMP) + (0, 0, 0.01), 0.01)  # a glass ball whose surface passes through it
    socket = add_body_primitive(pkg, positions, indices, material_named(pkg, "lampglass"))
    (p,), (cover,) = plan(pkg)
    assert p.kind == lamps.COVER and p.sits_on == (socket,) and p.bulb_mesh == ()
    assert p.glass >= 0.95  # the globe: the ball the source sits on is left out of the shares
    assert set(cover.primitives) == {globe, socket}


# -- a part hit by few rays ---------------------------------------------------------------------------------------------

def test_AC_11_4_a_glass_part_hit_by_few_rays_is_not_in_the_cover(tmp_path):
    rays = SETTINGS["rays"]
    assert 1 / rays < SETTINGS["coverPrimitiveShareMin"]  # one ray is less than a primitive needs to join a cover
    pkg = load(tmp_path / "shade", "shade-bead")
    (p,), covers = plan(pkg)
    assert p.glass == pytest.approx(1 / rays)  # exactly the one ray that hits the bead first
    assert p.kind == lamps.BULB and p.cover == () and not covers  # one bead is no glass cover
    pkg = load(tmp_path / "band", "glass-opaque-bead")
    band, cap, bead = lamp_primitives(pkg)
    (p,), (cover,) = plan(pkg)
    assert p.kind == lamps.COVER and cover.primitives == (band,) and p.cover == (band,)  # the bead stays plain glass


def test_AC_11_4_a_glass_part_hit_by_enough_rays_is_in_the_cover(tmp_path):
    pkg = load(tmp_path, "glass-opaque-bead")
    band, cap, bead = lamp_primitives(pkg)
    (_,), (cover,) = plan(pkg, tunables_with(coverPrimitiveShareMin=1 / SETTINGS["rays"]))
    assert cover.primitives == (band, bead)  # the share bar is "at least"


# -- what the renderer draws as glass -----------------------------------------------------------------------------------

def _readable_texture(pkg):
    out = io.BytesIO()
    Image.new("RGB", (2, 2), (200, 60, 40)).save(out, format="PNG")
    pkg.gltf.images = [out.getvalue()]


def _corrupt_texture(pkg):
    pkg.gltf.images = [b"corrupt"]


@pytest.mark.parametrize("texture, drawn_as_glass", [(_readable_texture, False), (_corrupt_texture, True)])
def test_AC_11_4_glass_means_what_the_renderer_draws_as_glass(tmp_path, texture, drawn_as_glass):
    """materials.material_props draws a transmissive material with a readable base-colour texture opaque (matte), and one
    whose texture cannot be read by the untextured rules, as glass."""
    pkg = load(tmp_path, "glass")
    texture(pkg)
    pkg.gltf.json["textures"] = [{"source": 0}]
    pkg.gltf.json["materials"][material_named(pkg, "lampglass")]["pbrMetallicRoughness"]["baseColorTexture"] = {"index": 0}
    (p,), _ = plan(pkg)
    assert (p.kind == lamps.COVER) == drawn_as_glass
    assert (p.glass >= 0.95) == drawn_as_glass and (p.opaque >= 0.95) == (not drawn_as_glass)


def test_AC_11_4_a_mirror_is_not_glass_and_a_material_without_transmission_is_not_either(tmp_path):
    pkg = load(tmp_path, "glass")
    material = pkg.gltf.json["materials"][material_named(pkg, "lampglass")]
    material["extras"] = {"sh3d": {"kind": "mirror"}}
    (p,), _ = plan(pkg)
    assert p.kind == lamps.BULB and p.opaque >= 0.95
    del material["extras"]
    material["extensions"]["KHR_materials_transmission"]["transmissionFactor"] = 0
    (p,), _ = plan(pkg)
    assert p.kind == lamps.BULB and p.opaque >= 0.95


# -- odd lights ---------------------------------------------------------------------------------------------------------

def _no_object(pkg):
    pkg.render["lights"]["point"][0]["objectId"] = "pieceOfFurniture-nobody"


def _no_nodes(pkg):
    (obj,) = [o for o in pkg.render["objects"] if o["id"] == LAMP_OBJECT]
    obj["nodes"] = [n for n in obj["nodes"] if pkg.gltf.json["nodes"][n].get("mesh") is None]  # the light's node only


def _no_triangles(pkg):
    for i in lamp_primitives(pkg):
        pkg.gltf.primitives[i].indices = np.zeros((0, 3), dtype=np.uint32)


def _zero_watts(pkg):
    pkg.render["lights"]["point"][0]["power_W"] = 0


def _black(pkg):
    pkg.render["lights"]["point"][0]["color"] = [0, 0, 0]


@pytest.mark.parametrize("odd, off", [(_no_object, False), (_no_nodes, False), (_no_triangles, False),
                                      (_zero_watts, True), (_black, True)])
@pytest.mark.parametrize("body", ["glass", "shade"])
def test_AC_11_4_odd_sources_are_planned_as_today_without_an_error(tmp_path, body, odd, off):
    pkg = load(tmp_path, body)
    odd(pkg)
    plans, covers = plan(pkg)
    (p,) = plans
    assert p.kind == lamps.NONE and p.off == off and not covers
    assert p.cover == () and p.bulb_mesh == () and p.bulb_radius_m is None


def test_AC_11_4_a_default_light_has_no_body_and_stays_an_invisible_sphere(tmp_path):
    pkg = load_package(fixturegen.make_package(tmp_path, sun=False))
    (p,), covers = plan(pkg)
    assert p.kind == lamps.NONE and not p.off and not covers and p.nearest_m is None


def test_AC_11_4_a_package_without_point_lights_plans_nothing(tmp_path):
    pkg = load_package(fixturegen.make_package(tmp_path, point_light=False, sun=False))
    assert plan(pkg) == ([], [])


# -- the glow's triangles (what Task 7 hands to LuxCore) ------------------------------------------------------------------

def glows(pkg):
    plans, covers = plan(pkg)
    return plans, covers, lamps.plan_glows(pkg, plans, covers, FITTED)


@pytest.mark.parametrize("body", ["glass", "glass-opaque", "two-globes"])
def test_AC_11_4_a_cover_glows_on_its_own_triangles_as_modelled(tmp_path, body):
    """Nothing is re-wound: a glow names triangles of the primitive, ascending, which the scene loader draws as the package
    does (spec section 12: every ray but the camera's meets the glass of renderer 0.4.0)."""
    pkg = load(tmp_path, body, lamp_sources=2 if body == "two-globes" else 1)
    _, (cover,), found = glows(pkg)
    assert found and all(not g.bulb and g.sources == cover.sources for g in found)
    for glow in found:
        count = len(pkg.gltf.primitives[glow.primitive].indices)
        assert np.array_equal(glow.triangles, np.unique(glow.triangles)) and 0 <= glow.triangles.min()
        assert glow.triangles.max() < count


def test_AC_11_4_two_separate_globes_glow_each_round_its_own_source(tmp_path):
    """Exit triangles are found from the source nearest each triangle (F25), so each globe glows round its own source, the
    second, modelled inside out (its winding faces in), as well: all of each but the few triangles that face the other
    globe, through which a ray from their own source goes on into the other globe (it leaves the body there)."""
    pkg = load(tmp_path, "two-globes", lamp_sources=2)
    _, (cover,), found = glows(pkg)
    assert cover.sources == (0, 1) and [g.primitive for g in found] == list(cover.primitives)
    for glow, side in zip(found, (1, -1)):  # the first globe is on the -X side: the other is towards +X
        prim = pkg.gltf.primitives[glow.primitive]
        left_out = np.setdiff1d(np.arange(len(prim.indices)), glow.triangles)
        assert len(left_out) <= 0.02 * len(prim.indices)
        centroids = prim.positions[prim.indices[left_out]].astype(np.float64).mean(axis=1)
        own = prim.positions.astype(np.float64).mean(axis=0)
        assert np.all(side * (centroids[:, 0] - own[0]) > 0)  # they face the other globe
    assert sum(g.power_W for g in found) == pytest.approx(cover.power_W)
    second = cover.primitives[1]  # modelled inside out: its own winding faces in
    normals, centroids = winding_normals(pkg, second, pkg.gltf.primitives[second].indices)
    centre = np.array(fixturegen.LAMP) + (fixturegen.TWO_GLOBES_HALF_GAP_M, 0, 0)
    assert (np.einsum("ij,ij->i", normals, centroids - centre) < 0).all()


# -- inner glows: a glow the camera sees only through another glowing glass of its lamp (Plan 6 spec section 6.3) ---------

def test_AC_11_4_a_glass_bulb_inside_a_glowing_band_is_an_inner_glow(tmp_path):
    """The source's light leaves through the band (about 45 % of its rays) and, at the two open ends, through the bulb alone:
    both glow, and the bulb, the smaller by glowing area, is seen through the band, so it is the inner glow."""
    pkg = load(tmp_path, "bulb-in-band")
    band, bulb = lamp_primitives(pkg)
    _, _, found = glows(pkg)
    by_primitive = {g.primitive: g for g in found}
    assert set(by_primitive) == {band, bulb}
    assert by_primitive[bulb].inner and not by_primitive[band].inner
    assert not any(g.bulb for g in found)
    assert dataclasses.replace(by_primitive[bulb], inner=False) != by_primitive[bulb]  # `inner` is part of what a Glow is


def test_AC_11_4_two_globes_with_a_source_each_have_no_inner_glow(tmp_path):
    """Each globe is lit by its own source and seen directly: the few rays of one source that leave its globe towards the
    other globe and through it are no share of that source's light worth a glow, so neither globe is inner."""
    pkg = load(tmp_path, "two-globes", lamp_sources=2)
    _, _, found = glows(pkg)
    assert len(found) == 2 and not any(g.inner for g in found)


def test_AC_11_4_double_glass_has_no_inner_glow(tmp_path):
    """The inner shell of two concentric shells does not glow (no light leaves through it), so there is no inner glow, as
    before: it is seen through the clear outer glass, drawn as it is."""
    pkg = load(tmp_path, "double-glass")
    _, _, found = glows(pkg)
    assert len(found) == 1 and not found[0].inner


@pytest.mark.parametrize("body", ["glass", "glass-opaque", "sits-on"])
def test_AC_11_4_a_lamp_with_one_glow_has_no_inner_glow_and_a_bulb_mesh_never_has(tmp_path, body):
    pkg = load(tmp_path, body)
    _, _, found = glows(pkg)
    assert len(found) == 1 and not any(g.inner for g in found)  # exactly one glow, so there is nothing for it to be inner to


def test_AC_11_4_the_inner_glow_rule_by_its_branches():
    """`lamps._inner_glows` is a pure rule on what each source sends through each glow's primitive: with two or more glows
    that a source sends at least `least_W` through (zero never counts), all but the largest by area are inner (the first
    of an area tie is the outer), a glow that is inner for any source is inner, and one glow alone is never inner."""
    inner = lamps._inner_glows
    three = [np.array([0.0, 30.0, 20.0, 10.0])]  # one source: watts through primitives 0..3; glows 0, 1, 2 are primitives 1, 2, 3
    assert inner(three, [1, 2, 3], [0.1, 0.5, 0.3], 1.0) == {0, 2}  # three glows: all but the largest (glow 1)
    assert inner(three, [1, 2, 3], [0.4, 0.4, 0.4], 1.0) == {1, 2}  # an area tie: the first named is the outer
    assert inner(three, [1, 2, 3], [0.1, 0.5, 0.3], 15.0) == {0}  # only glows 0 and 1 (30 and 20 W) reach 15 W: 0 is the smaller
    assert inner(three, [1, 2, 3], [0.1, 0.5, 0.3], 25.0) == set()  # only glow 0 reaches 25 W: nothing is inner to it
    pair = [np.array([5.0, 2.0])]
    assert inner(pair, [0, 1], [1.0, 0.1], 2.0) == {1}  # a share exactly at `least_W` counts
    assert inner(pair, [0, 1], [1.0, 0.1], np.nextafter(2.0, 3.0)) == set()  # a hair under it does not
    assert inner([np.array([5.0, 0.0])], [0, 1], [1.0, 0.1], 0.0) == set()  # no light through a glow never counts
    # two sources, the first sending through glows 0 and 1, the second through glow 1 only: glow 1 is inner for the first
    sources = [np.array([5.0, 3.0]), np.array([0.0, 4.0])]
    assert inner(sources, [0, 1], [1.0, 0.1], 1.0) == {1}
    assert inner(sources, [0, 1], [0.1, 1.0], 1.0) == {0}  # the other way round by area: glow 0 is inner for the first
    assert inner([], [0, 1], [1.0, 0.1], 1.0) == set()


def test_AC_11_4_planning_never_changes_the_package(tmp_path):
    pkg = load(tmp_path, "two-globes", lamp_sources=2)
    before = [(p.positions.copy(), None if p.normals is None else p.normals.copy(), p.indices.copy())
              for p in pkg.gltf.primitives]
    render_before = copy.deepcopy(pkg.render)
    glows(pkg)
    for (positions, normals, indices), p in zip(before, pkg.gltf.primitives):
        assert (p.positions == positions).all() and (p.indices == indices).all()
        assert (p.normals is None) == (normals is None) and (normals is None or (p.normals == normals).all())
    assert pkg.render == render_before


# -- determinism and cost -----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("body", ["glass", "glass-opaque-bead", "shade", "two-globes", "sits-on"])
def test_AC_11_4_the_plan_is_the_same_every_time(tmp_path, body):
    sources = 2 if body == "two-globes" else 1
    first = plan(load(tmp_path / "a", body, lamp_sources=sources, lamp_glass_colour=KT))
    again = plan(load(tmp_path / "a", body, lamp_sources=sources, lamp_glass_colour=KT))  # a package read afresh
    assert first == again


def uv_sphere(centre, radius, rings, segments):
    """A closed UV sphere of 2 x segments x (rings - 1) triangles: (positions, indices)."""
    phi = np.linspace(0, 2 * np.pi, segments, endpoint=False)
    bands = [np.stack([np.sin(t) * np.cos(phi), np.sin(t) * np.sin(phi), np.full(segments, np.cos(t))], axis=1)
             for t in np.linspace(0, np.pi, rings + 1)[1:-1]]
    unit = np.concatenate([[[0, 0, 1]], *bands, [[0, 0, -1]]])
    faces = [(0, 1 + (k + 1) % segments, 1 + k) for k in range(segments)]
    for band in range(rings - 2):
        a, b = 1 + band * segments, 1 + (band + 1) * segments
        for k in range(segments):
            n = (k + 1) % segments
            faces += [(a + k, a + n, b + k), (a + n, b + n, b + k)]
    last = 1 + (rings - 2) * segments
    faces += [(len(unit) - 1, last + k, last + (k + 1) % segments) for k in range(segments)]
    return np.asarray(centre) + radius * unit, np.array(faces, dtype=np.uint32)


def test_AC_11_4_planning_a_large_lamp_takes_a_small_share_of_the_load_bar(tmp_path):
    """Review Focus 4: a 40,000-triangle body with 3 sources, best of 3, at most a tenth of `checks.sceneLoadMax_s`. It is
    measured in CPU seconds (about 0.2 s here, the same as the wall time on a quiet machine): the suite runs beside other
    work, and a busy machine stretches the wall time of a run six-fold or more without the planner costing more."""
    pkg = load(tmp_path, "glass", lamp_sources=3)
    (globe,) = lamp_primitives(pkg)
    positions, indices = uv_sphere(fixturegen.LAMP, 0.1, 100, 201)  # 2 x 201 x 99 = 39,798 triangles
    pkg.gltf.primitives[globe] = Primitive(positions.astype(np.float32), None, None, indices, material_named(pkg, "lampglass"),
                                           pkg.gltf.primitives[globe].node)
    assert 39_000 <= len(indices) <= 41_000
    best = float("inf")
    for _ in range(3):
        start = time.process_time()
        plans, covers = plan(pkg)
        best = min(best, time.process_time() - start)
    assert [p.kind for p in plans] == [lamps.COVER] * 3 and covers[0].sources == (0, 1, 2)
    assert plans[0].glass >= 0.95
    assert best <= FITTED["checks"]["sceneLoadMax_s"] / 10


def test_AC_11_4_the_rays_are_the_recons_fibonacci_sphere():
    dirs = lamps.fib_sphere(SETTINGS["rays"])
    assert dirs.shape == (SETTINGS["rays"], 3) and np.allclose(np.linalg.norm(dirs, axis=1), 1)
    assert abs(dirs.sum(axis=0)).max() < 0.1  # evenly spread: they sum to about nothing
    assert (np.diff(dirs[:, 2]) < 0).all()  # from the top pole down


# -- stop-glass: what a glowing glass passes of a shadow ray (Plan 6 Task 1) ----------------------------------------------

GLASS_IOR = 1.55  # TH-12, the fixture lamp glass's
AS_MADE_F = 1.0  # a globe wound outward round its source: every ray leaves it on the shading normal's side
BACK_F = 0.9112  # 1 - (1 + (1 - r)^2) r, r = (0.55 / 2.55)^2: what archglass passes entering from its back at normal incidence
F_TOLERANCE = 0.005


def test_AC_11_4_archglass_passes_all_from_the_front_and_0_911_from_the_back():
    assert lamps.archglass_shadow_transmission(GLASS_IOR, 0.5) == 1.0
    r = (0.55 / 2.55) ** 2
    assert lamps.archglass_shadow_transmission(GLASS_IOR, -1.0) == pytest.approx(1 - (1 + (1 - r) ** 2) * r, abs=1e-6)
    assert lamps.archglass_shadow_transmission(GLASS_IOR, -1.0) == pytest.approx(BACK_F, abs=F_TOLERANCE)


def glow_f(pkg):
    """The shadow factor of the one glow the fixture's glass globe gives (`Glow.shadow_factor`)."""
    plans, covers = plan(pkg)
    (glow,) = lamps.plan_glows(pkg, plans, covers, FITTED)
    return glow.shadow_factor


def test_AC_11_4_f_weighs_the_glass_by_the_solid_angle_it_shows_its_source(tmp_path):
    """f of a glow is archglass's shadow factor per glowing triangle, weighted by the solid angle the triangle subtends at
    the cover's source: 1 for a globe as made, 0.911 for one inside out (shading normals turned too), and unchanged by
    triangles wound the wrong way while the vertex normals, which LuxCore shades by, stay."""
    as_made = glow_f(load(tmp_path / "made", "glass"))
    assert as_made == pytest.approx(AS_MADE_F)
    pkg = load(tmp_path / "out", "glass")
    inside_out = glow_f(fixturegen.turned(pkg, lamp_primitives(pkg)[0], 1))
    assert inside_out == pytest.approx(BACK_F, abs=F_TOLERANCE)
    pkg = load(tmp_path / "mixed", "glass")
    mixed = glow_f(fixturegen.turned(pkg, lamp_primitives(pkg)[0], 40))
    assert mixed == pytest.approx(as_made, abs=F_TOLERANCE)


def test_AC_11_4_a_glow_that_is_not_a_cover_glow_has_f_1(tmp_path):
    """A mesh a bulb-kind source sits on (a bulb) has no side to weigh: f stays its default, 1."""
    pkg = load(tmp_path, "sits-on")
    plans, covers = plan(pkg)
    (glow,) = lamps.plan_glows(pkg, plans, covers, FITTED)
    assert glow.bulb and glow.shadow_factor == 1.0


def test_AC_11_4_f_reads_the_glass_s_own_ior(tmp_path):
    """The IOR is the glass's `KHR_materials_ior`, the default 1.5 (`materials.DEFAULT_IOR`) when it names none: an inside-out
    globe at IOR 1.2 passes more than at 1.55 (r = (0.2 / 2.2)^2 against (0.55 / 2.55)^2)."""
    def inside_out_f(ior):
        pkg = load(tmp_path / str(ior), "glass")
        (globe,) = lamp_primitives(pkg)
        mat = pkg.gltf.json["materials"][pkg.gltf.primitives[globe].material]
        if ior is None:
            del mat["extensions"]["KHR_materials_ior"]
        else:
            mat["extensions"]["KHR_materials_ior"]["ior"] = ior
        return glow_f(fixturegen.turned(pkg, globe, 1))
    expected = lambda ior: lamps.archglass_shadow_transmission(ior, -1.0)  # noqa: E731
    assert inside_out_f(1.2) == pytest.approx(expected(1.2), abs=F_TOLERANCE) and inside_out_f(1.2) > inside_out_f(1.55)
    assert inside_out_f(None) == pytest.approx(expected(materials.DEFAULT_IOR), abs=F_TOLERANCE)


def test_AC_11_4_f_uses_the_winding_without_normals_and_is_1_with_no_solid_angle(tmp_path):
    """Review Focus 3: a glass with no vertex normals is weighed by its winding; triangles that subtend no solid angle (no
    area, or the source on them) have no weight, and when none has any f is 1, never a division by zero."""
    pkg = load(tmp_path, "glass")
    (globe,) = lamp_primitives(pkg)
    prim = pkg.gltf.primitives[globe]
    tris = prim.positions[prim.indices].astype(np.float64)
    source = np.array(fixturegen.LAMP)
    with np.errstate(all="raise"):
        assert lamps.shadow_factor(tris, None, source, GLASS_IOR) == pytest.approx(AS_MADE_F, abs=F_TOLERANCE)
        # the winding is what gives the side: the same triangles wound the other way (corners 1 and 2 swapped, no normals)
        # face the source, and f is then what archglass passes from its back
        assert lamps.shadow_factor(tris[:, [0, 2, 1]], None, source, GLASS_IOR) == pytest.approx(BACK_F, abs=F_TOLERANCE)
        assert lamps.shadow_factor(tris, prim.normals[prim.indices].astype(np.float64), source, GLASS_IOR) \
            == pytest.approx(AS_MADE_F, abs=F_TOLERANCE)
        a = source + (0.0, 0.0, 0.1)
        flat = np.array([[a, a, a],  # one point
                         [a, a + (0.05, 0.0, 0.0), a + (0.1, 0.0, 0.0)],  # collinear corners
                         [a + (0.0, 0.1, 0.0), a + (0.0, 0.1, 0.0), a + (0.1, 0.0, 0.0)]])  # a repeated corner
        assert lamps.shadow_factor(flat, None, source, GLASS_IOR) == 1.0
        assert lamps.shadow_factor(flat, np.zeros_like(flat), source, GLASS_IOR) == 1.0
        assert lamps.shadow_factor(np.zeros((0, 3, 3)), None, source, GLASS_IOR) == 1.0
        exact = np.array([2.0, 2.0, 2.5])  # every sum below is exact in floats: the triangle's centroid is the source itself
        through = np.array([[exact + (-0.125, -0.125, 0.0), exact + (0.25, -0.125, 0.0), exact + (-0.125, 0.25, 0.0)]])
        assert np.array_equal(through.mean(axis=1)[0], exact)
        assert lamps.shadow_factor(through, None, exact, GLASS_IOR) == 1.0  # no direction from the source: no weight


def test_AC_11_4_the_planned_radiance_of_a_glow_is_its_colour_times_watts_times_efficacy_over_pi_area():
    efficacy = FITTED["lightUnits"]["luminousEfficacy_lm_per_W"]
    got = lamps.planned_radiance((1.0, 0.5, 0.25), 40.0, 0.2, efficacy)
    assert isinstance(got, np.ndarray)
    assert got == pytest.approx(np.array([1.0, 0.5, 0.25]) * 40.0 * efficacy / (np.pi * 0.2))
