# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""glTF material -> LuxCore properties, one test per row of docs/scene-contract.md section 5."""
import json
from pathlib import Path

import pytest

import fixturegen
from sunroom_render.config import load_config
from sunroom_render.contract import load_package
from sunroom_render.materials import UNLIT_GAIN, UNLIT_ID, emission_props, material_props, stop_glass_props

TOLERANCE = 1e-6
TUNABLES = load_config().tunables
IMAGE = Path("textures") / "floor.png"
NAME = "m"
PREFIX = f"scene.materials.{NAME}."
COLOUR = [0.2, 0.4, 0.6, 1.0]
WHITE = [1.0, 1.0, 1.0, 1.0]  # a white base colour leaves a texture bare


def material(*, colour=COLOUR, roughness=None, texture=None, extensions=None, **fields):
    """A glTF material dict; absent arguments stay absent so that glTF defaults apply."""
    pbr = {"baseColorFactor": colour}
    if roughness is not None:
        pbr["roughnessFactor"] = roughness
    if texture is not None:
        pbr["baseColorTexture"] = {"index": texture}
    result = {"name": NAME, "pbrMetallicRoughness": pbr, **fields}
    if extensions is not None:
        result["extensions"] = extensions
    return result


def props_of(mat, texture_files=None):
    return material_props(NAME, mat, {} if texture_files is None else texture_files, TUNABLES)


def own(props, key):
    return props[PREFIX + key]


def texture(props, name):
    """The `scene.textures.<name>.*` properties of one texture, keys shortened."""
    prefix = f"scene.textures.{name}."
    return {key[len(prefix):]: value for key, value in props.items() if key.startswith(prefix)}


WATER_IOR = 1.33  # neither the glTF default nor TH-12, so the tests prove the material's own value is read
TRANSMISSIVE = {"KHR_materials_transmission": {"transmissionFactor": 1}, "KHR_materials_ior": {"ior": WATER_IOR}}


def test_mirror():
    props = props_of(material(roughness=0, extras={"sh3d": {"kind": "mirror"}}))
    assert own(props, "type") == "mirror"
    assert own(props, "kr") == COLOUR[:3]


def test_transmission_without_volume_is_archglass():
    props = props_of(material(roughness=0, extensions=TRANSMISSIVE))
    assert own(props, "type") == "archglass"
    assert own(props, "kt") == COLOUR[:3]
    assert own(props, "kr") == [1.0, 1.0, 1.0]
    assert own(props, "interiorior") == TRANSMISSIVE["KHR_materials_ior"]["ior"]


def test_glass_ior_defaults_to_the_gltf_value():
    props = props_of(material(extensions={"KHR_materials_transmission": {"transmissionFactor": 1}}))
    assert own(props, "interiorior") == 1.5


def test_AC_11_4_stop_glass_is_glass_at_ior_1_that_reflects_nothing():
    """A glowing lamp's glass (Plan 6 spec section 6.1): `glass` at IOR 1 on both sides with `kr` black, so LuxCore stops
    every camera ray at it, bends nothing and reflects nothing; `shadow` is what a shadow ray passes, given as it is
    (black blocks)."""
    props = stop_glass_props(NAME, (0.9, 0.8, 0.7), (0.5, 0.4, 0.3))
    assert props == {PREFIX + "type": "glass", PREFIX + "kt": [0.9, 0.8, 0.7], PREFIX + "kr": [0.0, 0.0, 0.0],
                     PREFIX + "interiorior": 1.0, PREFIX + "exteriorior": 1.0, PREFIX + "transparency.shadow": [0.5, 0.4, 0.3]}
    assert own(stop_glass_props(NAME, [1, 1, 1], [0, 0, 0]), "transparency.shadow") == [0.0, 0.0, 0.0]  # always set


def test_transmission_with_volume_is_solid_glass():
    """Phase 2 glass (closed meshes): the volume extension takes it out of archglass."""
    props = props_of(material(extensions={**TRANSMISSIVE, "KHR_materials_volume": {"thicknessFactor": 0}}))
    assert own(props, "type") == "glass"
    assert own(props, "interiorior") == TRANSMISSIVE["KHR_materials_ior"]["ior"]


def test_transmission_factor_zero_is_not_glass():
    props = props_of(material(roughness=1, extensions={"KHR_materials_transmission": {"transmissionFactor": 0}}))
    assert own(props, "type") == "matte"


def test_rough_untextured_is_matte():
    props = props_of(material(roughness=1))
    assert own(props, "type") == "matte"
    assert own(props, "kd") == COLOUR[:3]
    assert PREFIX + "transparency" not in props


def test_gltf_defaults_apply_to_an_empty_material():
    """No baseColorFactor, roughnessFactor or alphaMode: white, fully rough, opaque."""
    props = props_of({})
    assert own(props, "type") == "matte"
    assert own(props, "kd") == [1.0, 1.0, 1.0]
    assert PREFIX + "transparency" not in props


def test_shiny_is_glossy2_with_squared_roughness():
    props = props_of(material(roughness=0.29))
    assert own(props, "type") == "glossy2"
    assert own(props, "kd") == COLOUR[:3]
    assert own(props, "ks") == [0.04, 0.04, 0.04]
    assert own(props, "uroughness") == pytest.approx(0.29 ** 2, abs=TOLERANCE)
    assert own(props, "vroughness") == own(props, "uroughness")


def specular(colour, **fields):
    """The `KHR_materials_specular` extension as the exporter writes it: `specularColorFactor`, linear."""
    return {"KHR_materials_specular": {"specularColorFactor": list(colour), **fields}}


def test_T8_specular_colour_sets_glossy2_ks():
    """T8, SunFlow's `uber` (PR:1323-1325): the glossy layer's colour is the square root of the specular colour, halved,
    per channel (`ks`); `kd` is the base colour compensated for the coat (ruling R21, next test); the roughness is the
    package's, squared."""
    colour = [0.25, 0.04, 1.0]
    props = props_of(material(roughness=0.3, extensions=specular(colour)))
    assert own(props, "type") == "glossy2"
    assert own(props, "ks") == pytest.approx([0.25, 0.1, 0.5], abs=TOLERANCE)  # sqrt(c) / 2
    assert own(props, "ks") != [0.04] * 3
    assert own(props, "uroughness") == pytest.approx(0.3 ** 2, abs=TOLERANCE)
    assert own(props, "vroughness") == own(props, "uroughness")
    json.dumps(props)
    grey = props_of(material(roughness=0.3, extensions=specular([0.0508] * 3)))  # sRGB 0.25, linearised
    assert own(grey, "ks") == pytest.approx([0.1127] * 3, abs=1e-4)  # R9: the linear colour's root, not SunFlow's raw 0.25


def test_T8_a_shiny_materials_base_colour_is_compensated_for_the_coat():
    """Ruling R21 (final review I3): LuxCore 2.10.1's glossy2 multiplies its diffuse base by 1 - Schlick(ks), about
    1 - ks off the highlight, where SunFlow's uber adds its glossy layer over an unchanged diffuse; so a shiny material's
    kd is the base colour / (1 - ks) per channel: its colour off the highlight is its matte colour again. Ruling R22 (the
    fix wave's re-review N1): where that would pass 1 in some channel, all three channels are scaled down by the same
    factor, so nothing clips and the hue the coat leaves, kd x (1 - ks), is the base colour's exactly (a per-channel cap
    turned beige grey). White Ks (ks 0.5): kd x 2, then x 1 / 1.2 here; a tinted Ks, per channel, then the same."""
    white = props_of(material(colour=[0.2, 0.4, 0.6, 1.0], roughness=0.3, extensions=specular([1.0, 1.0, 1.0])))
    assert own(white, "kd") == pytest.approx([0.4 / 1.2, 0.8 / 1.2, 1.0], abs=TOLERANCE)
    tinted = props_of(material(colour=[0.2, 0.4, 0.6, 1.0], roughness=0.3, extensions=specular([0.25, 0.04, 1.0])))
    gained = [0.2 / 0.75, 0.4 / 0.9, 0.6 / 0.5]  # ks 0.25, 0.1, 0.5
    assert own(tinted, "kd") == pytest.approx([c / 1.2 for c in gained], abs=TOLERANCE)
    seen = [k * (1 - ks) for k, ks in zip(own(tinted, "kd"), own(tinted, "ks"))]
    assert [c / max(seen) for c in seen] == pytest.approx([0.2 / 0.6, 0.4 / 0.6, 1.0], abs=TOLERANCE)  # the hue kept
    red = props_of(material(colour=[0.5, 0.1, 0.1, 1.0], roughness=0.3, extensions=specular([1.0, 1.0, 1.0])))
    assert own(red, "kd") == pytest.approx([1.0, 0.2, 0.2], abs=TOLERANCE)  # exactly at the cap: as R21 had it


@pytest.mark.parametrize("colour, kd", [([0.8, 0.7, 0.55], [1.0, 0.875, 0.6875]),
                                        ([0.7, 0.45, 0.25], [1.0, 0.45 / 0.7, 0.25 / 0.7])],
                         ids=["beige", "light wood"])
def test_T8_R22_a_light_shiny_colour_keeps_its_hue(colour, kd):
    """The re-review's N1 cases under a white Ks (ks 0.5): beige (0.8, 0.7, 0.55) was (1, 1, 1), a neutral grey, under
    R21's per-channel cap, and light wood (0.7, 0.45, 0.25) (1, 0.9, 0.5); now they keep their hue, the brightest channel
    at 1 and the others in proportion (dimmer than matte off the highlight, by 1 / (2 x 0.8) for beige)."""
    props = props_of(material(colour=[*colour, 1.0], roughness=0.3, extensions=specular([1.0, 1.0, 1.0])))
    assert own(props, "kd") == pytest.approx(kd, abs=TOLERANCE)


def png_file(folder: Path, texels) -> Path:
    """A PNG of these 8-bit texels, one row, written in `folder`."""
    from PIL import Image
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "texels.png"
    Image.frombytes("RGB", (len(texels), 1), bytes(value for texel in texels for value in texel)).save(path)
    return path


def test_T8_a_textured_shiny_material_keeps_its_texture_under_the_specular_layer(tmp_path):
    """The texture stays the base colour, scaled by 1 / (1 - ks) per channel (ruling R21); and by ruling R22 the whole
    texture by one more factor, so that its brightest texel per channel (Pillow's extrema, decoded with the imagemap's
    gamma 2.2) times the base colour factor reaches at most 1: every texel keeps its hue. A dark texture is not scaled
    down (its brightest texel stays under 1)."""
    dark = png_file(tmp_path / "dark", [(200, 150, 100), (100, 200, 50)])
    props = props_of(material(colour=WHITE, roughness=0.3, texture=3, extensions=specular([0.25, 0.25, 0.25])), {3: dark})
    assert own(props, "type") == "glossy2"
    assert own(props, "ks") == pytest.approx([0.25] * 3, abs=TOLERANCE)
    scaled = texture(props, own(props, "kd"))
    assert scaled["type"] == "scale"
    assert scaled["texture2"] == pytest.approx([1 / 0.75] * 3, abs=TOLERANCE)  # 200 / 255 decoded, x 4 / 3: under 1
    assert texture(props, scaled["texture1"])["type"] == "imagemap"
    light = png_file(tmp_path / "light", [(250, 230, 200), (240, 250, 180)])
    brightest = (250 / 255) ** 2.2  # red and green; blue's 200 is darker
    tinted = props_of(material(colour=[0.5, 1.0, 1.0, 1.0], roughness=0.3, texture=3, extensions=specular([1.0] * 3)),
                      {3: light})
    factor = texture(tinted, own(tinted, "kd"))
    uniform = 1 / brightest  # 2 x brightest (green's, the factor 1) would pass 1: 2 x 1 / (2 x brightest)
    assert factor["type"] == "scale" and factor["texture2"] == pytest.approx([uniform] * 3, abs=TOLERANCE)
    assert texture(tinted, factor["texture1"])["type"] == "scale"  # the base colour factor x the image, as before


def test_T8_R22_an_image_pillow_cannot_read_counts_as_white_at_its_brightest(tmp_path):
    """Without the image's extrema (a file that is gone or that Pillow cannot read; the scene loader only passes images
    it decoded) the brightest texel is taken as 1 in every channel: nothing can clip, at the price of a dimmer base."""
    props = props_of(material(colour=WHITE, roughness=0.3, texture=3, extensions=specular([1.0] * 3)),
                     {3: tmp_path / "missing.png"})
    assert texture(props, own(props, "kd"))["texture2"] == pytest.approx([1.0] * 3, abs=TOLERANCE)


def test_T8_the_specular_layer_follows_the_roughness_floor_and_a_missing_colour_is_white():
    floor = props_of(material(roughness=0.001, extensions=specular([1.0, 1.0, 1.0])))
    assert own(floor, "uroughness") == pytest.approx(TUNABLES["roughnessFloor"] ** 2, abs=TOLERANCE)
    default = props_of(material(roughness=0.3, extensions={"KHR_materials_specular": {}}))  # glTF: specularColorFactor 1
    assert own(default, "ks") == pytest.approx([0.5] * 3, abs=TOLERANCE)
    rough = props_of(material(roughness=1, extensions=specular([1.0, 1.0, 1.0])))
    assert own(rough, "type") == "glossy2" and own(rough, "uroughness") == pytest.approx(1.0, abs=TOLERANCE)


def test_T8_without_the_extension_plan2_mapping_stays():
    """Review Focus 5: a lit material with no specular layer (black specular colour or shininess of 1 or less: the
    exporter writes no extension) is glossy2 at the dielectric 0.04 when its roughness is below 1, and matte at 1: the
    renderer's mapping as Plan 2 had it (the roughness itself comes from the package)."""
    shiny = props_of(material(roughness=0.29))
    assert own(shiny, "type") == "glossy2"
    assert own(shiny, "ks") == [0.04, 0.04, 0.04]
    assert own(shiny, "kd") == COLOUR[:3]  # no compensation for the dielectric glint (ruling R21: the layer only)
    assert own(shiny, "uroughness") == pytest.approx(0.29 ** 2, abs=TOLERANCE)
    assert own(props_of(material(roughness=1)), "type") == "matte"
    other = props_of(material(roughness=0.29, extensions={"KHR_materials_emissive_strength": {"emissiveStrength": 5}}))
    assert own(other, "ks") == [0.04, 0.04, 0.04]


def test_T8_the_specular_layer_never_reaches_glass_mirror_or_unlit():
    """Section 5's order: a mirror, glass or an unlit material that also says specular stays what it is."""
    layer = specular([1.0, 1.0, 1.0])
    mirror = props_of(material(extensions=layer, extras={"sh3d": {"kind": "mirror"}}))
    assert own(mirror, "type") == "mirror" and PREFIX + "ks" not in mirror
    glass = props_of(material(extensions={**layer, **TRANSMISSIVE}))
    assert own(glass, "type") == "archglass" and PREFIX + "ks" not in glass
    unlit = props_of(material(roughness=0.3, extensions={**layer, **UNLIT}))
    assert own(unlit, "type") == "matte" and PREFIX + "ks" not in unlit and own(unlit, "id") == UNLIT_ID


def test_roughness_floor():
    props = props_of(material(roughness=0.01))
    assert own(props, "type") == "glossy2"
    assert own(props, "uroughness") == pytest.approx(TUNABLES["roughnessFloor"] ** 2, abs=TOLERANCE)
    assert own(props, "vroughness") == own(props, "uroughness")


def test_textured_blend_has_alpha_texture_times_factor():
    files = {3: IMAGE}
    props = props_of(material(colour=[1, 1, 1, 0.6], roughness=1, texture=3, alphaMode="BLEND"), files)
    assert own(props, "type") == "matte"
    colour = texture(props, own(props, "kd"))
    assert colour["type"] == "imagemap"
    assert colour["file"] == str(IMAGE)
    assert colour["gamma"] == 2.2
    scale = texture(props, own(props, "transparency"))
    assert scale["type"] == "scale"
    assert scale["texture2"] == pytest.approx(0.6, abs=TOLERANCE)
    alpha = texture(props, scale["texture1"])
    assert alpha["type"] == "imagemap" and alpha["channel"] == "alpha"
    assert alpha["file"] == str(IMAGE)


def test_texture_is_multiplied_by_a_non_white_base_colour():
    """glTF core: base colour = baseColorFactor x baseColorTexture (the fixture's floor has a 0.5 grey factor)."""
    grey = [0.5, 0.5, 0.5, 1.0]
    props = props_of(material(colour=grey, roughness=1, texture=3), {3: IMAGE})
    tint = texture(props, own(props, "kd"))
    assert tint["type"] == "scale"
    assert tint["texture2"] == grey[:3]
    assert texture(props, tint["texture1"])["type"] == "imagemap"
    assert texture(props, tint["texture1"])["gamma"] == 2.2


def test_white_base_colour_leaves_the_texture_bare():
    props = props_of(material(colour=[1, 1, 1, 0.6], roughness=1, texture=3, alphaMode="BLEND"), {3: IMAGE})
    assert texture(props, own(props, "kd"))["type"] == "imagemap"


def test_textured_opaque_has_no_transparency():
    props = props_of(material(colour=[1, 1, 1, 1], roughness=1, texture=3), {3: IMAGE})
    assert texture(props, own(props, "kd"))["type"] == "imagemap"
    assert PREFIX + "transparency" not in props


def test_textured_shiny_keeps_the_texture_under_glossy2():
    props = props_of(material(colour=WHITE, roughness=0.29, texture=3), {3: IMAGE})
    assert own(props, "type") == "glossy2"
    assert texture(props, own(props, "kd"))["type"] == "imagemap"


def test_texture_missing_from_texture_files_falls_back_to_untextured():
    """R9: Task 4 leaves unreadable images out of `texture_files`; the base colour carries the material."""
    props = props_of(material(colour=[0.2, 0.4, 0.6, 0.6], roughness=1, texture=3, alphaMode="BLEND"), {7: IMAGE})
    assert own(props, "type") == "matte"
    assert own(props, "kd") == COLOUR[:3]
    assert own(props, "transparency") == pytest.approx(0.6, abs=TOLERANCE)
    assert not any(key.startswith("scene.textures.") for key in props)


def test_untextured_blend_is_constant_opacity():
    props = props_of(material(colour=[0.2, 0.4, 0.6, 0.6], roughness=1, alphaMode="BLEND"))
    assert own(props, "transparency") == pytest.approx(0.6, abs=TOLERANCE)


UNLIT = {"KHR_materials_unlit": {}}


def test_AC_15_3_unlit_is_a_faint_emitter_with_the_shared_id():
    """T11: an unlit material is a black matte surface that emits its own colour at a gain so small it lights nothing
    (measured: gain 1e-4 lit the floor as a black panel did), and every unlit material shares one material id, so that
    the renderer can find them all in the image. Whatever roughness the material carries, it stays matte."""
    props = props_of(material(roughness=0.29, extensions=UNLIT))
    assert own(props, "type") == "matte"
    assert own(props, "kd") == [0.0, 0.0, 0.0]
    assert own(props, "emission") == COLOUR[:3]
    assert own(props, "emission.gain") == [UNLIT_GAIN] * 3  # LuxCore's gain is a colour: one value per channel
    assert own(props, "id") == UNLIT_ID
    assert (UNLIT_ID, UNLIT_GAIN) == (4242, 1e-4)  # the planning measurement's values


def test_unlit_with_opacity_keeps_its_transparency():
    """A transparent shape with no Material is unlit and blended (R11): it still shows through."""
    props = props_of(material(colour=[0.2, 0.4, 0.6, 0.6], extensions=UNLIT, alphaMode="BLEND"))
    assert own(props, "emission") == COLOUR[:3]
    assert own(props, "transparency") == pytest.approx(0.6, abs=TOLERANCE)


def test_only_unlit_materials_carry_the_unlit_id():
    """The mask of the unlit materials must not catch a lit, glass or mirror material."""
    glass = props_of(material(extensions=TRANSMISSIVE))
    mirror = props_of(material(extras={"sh3d": {"kind": "mirror"}}))
    lit = props_of(material(roughness=0.29))
    for props in (glass, mirror, lit):
        assert PREFIX + "id" not in props and PREFIX + "emission" not in props


def test_unlit_never_overrides_the_earlier_cases():
    """Section 5's order: a mirror or a textured material that also says unlit is still a mirror or textured."""
    mirror = props_of(material(extensions=UNLIT, extras={"sh3d": {"kind": "mirror"}}))
    assert own(mirror, "type") == "mirror" and PREFIX + "id" not in mirror
    textured = props_of(material(colour=WHITE, roughness=1, texture=3, extensions=UNLIT), {3: IMAGE})
    assert PREFIX + "id" not in textured
    assert texture(textured, own(textured, "kd"))["type"] == "imagemap"
    glass = props_of(material(extensions={**UNLIT, **TRANSMISSIVE}))
    assert own(glass, "type") == "archglass" and PREFIX + "id" not in glass


def test_AC_11_2_an_emissive_material_keeps_its_own_look():
    """A light-source shape (`emissiveFactor`, visual only) is mapped like any other material: its roughness still
    makes it glossy. The light itself comes from `emission_props` (`lights.mesh[]`), not from this factor."""
    props = props_of(material(roughness=0.3, emissiveFactor=[1, 1, 1],
                              extensions={"KHR_materials_emissive_strength": {"emissiveStrength": 5}}))
    assert own(props, "type") == "glossy2"
    assert own(props, "uroughness") == pytest.approx(0.3 ** 2, abs=TOLERANCE)
    assert PREFIX + "emission" not in props  # the factor adds no light: mesh lights do, at the lamp's watts


def test_AC_11_2_emission_props_are_the_lamps_watts_with_its_colour():
    """`emission_props`: colour as given (not divided by its luminance: `normalizebycolor` false), `power` in watts of the
    primitive's share and the efficacy of the tunables, in LuxCore's spelling."""
    props = emission_props(NAME, [0.5, 0.25, 0.125], 12.5, 13.3)
    assert props == {
        PREFIX + "emission": [0.5, 0.25, 0.125],
        PREFIX + "emission.power": 12.5,
        PREFIX + "emission.efficency": 13.3,
        PREFIX + "emission.normalizebycolor": False,
    }
    json.dumps(props)


def test_checks_run_in_contract_order():
    """Mirror beats texture and glass; texture beats glass (section 5: checked in this order)."""
    mirror = props_of(material(texture=3, extensions=TRANSMISSIVE, extras={"sh3d": {"kind": "mirror"}}), {3: IMAGE})
    assert own(mirror, "type") == "mirror"
    textured_glass = props_of(material(colour=WHITE, roughness=1, texture=3, extensions=TRANSMISSIVE), {3: IMAGE})
    assert own(textured_glass, "type") == "matte"
    assert texture(textured_glass, own(textured_glass, "kd"))["type"] == "imagemap"


def test_properties_are_plain_json_values():
    props = props_of(material(colour=[1, 1, 1, 0.6], roughness=0.29, texture=3, alphaMode="BLEND"), {3: IMAGE})
    assert all(key.startswith("scene.") for key in props)
    json.dumps(props)  # floats, lists of floats and strings only


def test_fixture_materials(tmp_path):
    """The package fixturegen writes: textured floor, matte paint, glass at the default IOR (TH-12)."""
    package = load_package(fixturegen.make_package(tmp_path, texture=b"png"))
    by_name = {m["name"]: m for m in package.gltf.json["materials"]}
    floor = material_props("floor", by_name["floor"], {0: tmp_path / "floor.png"}, TUNABLES)
    tint = texture(floor, floor["scene.materials.floor.kd"])  # the floor's 0.5 grey factor multiplies its texture
    assert tint["type"] == "scale" and texture(floor, tint["texture1"])["type"] == "imagemap"
    paint = material_props("paint", by_name["paint"], {}, TUNABLES)
    assert paint["scene.materials.paint.type"] == "matte"
    glass = material_props("glass", by_name["glass"], {}, TUNABLES)
    assert glass["scene.materials.glass.type"] == "archglass"
    assert glass["scene.materials.glass.interiorior"] == load_config().thresholds["TH-12"]["value"]
