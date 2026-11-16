# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""glTF material -> LuxCore properties, one test per row of docs/scene-contract.md section 5."""
import json
from pathlib import Path

import pytest

import fixturegen
from sunroom_render.config import load_config
from sunroom_render.contract import load_package
from sunroom_render.materials import material_props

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


def test_unlit_is_matte_in_phase_1():
    props = props_of(material(roughness=0.29, extensions={"KHR_materials_unlit": {}}))
    assert own(props, "type") == "matte"
    assert own(props, "kd") == COLOUR[:3]


def test_emissive_is_matte_in_phase_1():
    props = props_of(material(roughness=0.29, emissiveFactor=[1, 1, 1],
                              extensions={"KHR_materials_emissive_strength": {"emissiveStrength": 5}}))
    assert own(props, "type") == "matte"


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
