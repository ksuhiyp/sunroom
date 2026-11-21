# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Maps a glTF material to LuxCore material properties (docs/scene-contract.md section 5, Phase 1 rules).

Pure: returns a flat dict of LuxCore property names to plain values, `scene.textures.*` included. The
caller (the scene loader) sets them on a pyluxcore scene. Cases are checked in the contract's order:

1. mirror (`extras.sh3d.kind == "mirror"`)                      -> `mirror`
2. textured (a readable image for `baseColorTexture`)           -> `matte` or `glossy2`, `kd` = image x base colour
3. untextured with `KHR_materials_transmission`                 -> `archglass`; with `KHR_materials_volume`, `glass`
4. lit (roughness, `KHR_materials_specular`)                    -> `matte` (roughness 1) or `glossy2`
5. unlit (`KHR_materials_unlit`, T11)                           -> `matte`, `kd` 0, the colour as a faint `emission`

An emissive material (a light-source shape, `emissiveFactor`) is mapped by the same cases: the factor is visual only and
changes nothing. The light of a light-source shape comes from its `lights.mesh[]` entry, as `emission_props` (the scene
loader adds it to the material of each primitive the entry covers).

glTF defaults apply to absent fields. `metallicFactor` is not read: the contract writes metallic 1 only
for mirrors, which are recognised by `extras.sh3d.kind`. Colours are linear already; images are sRGB.

Shiny (T8, docs/scene-contract.md section 5): SunFlow's `uber` shader for observer views at best quality is the diffuse colour
(or texture) plus a glossy layer of colour `sqrt(specular) / 2` per channel (PR:1323-1325, 1375-1377), and the exporter writes that
specular colour, linearised like every contract colour, as `KHR_materials_specular`'s `specularColorFactor`. A lit or
textured material with the extension is `glossy2` whatever its roughness, `ks` = `sqrt(factor) / 2` per channel
(`SPECULAR_EXPONENT`, `SPECULAR_DIVISOR`) on that linear value, not on SunFlow's raw one, and `kd` the base colour (or
texture) / (1 - ks) per channel, capped at 1 (`_under_the_coat`, ruling R21): glossy2 dims its base by about 1 - ks under
the coat, where SunFlow's uber adds its layer over an unchanged diffuse, so off the highlight the material shows its matte
colour again (within 5 %). Our diffuse is linear too, so with the layers adding up as SunFlow's the specular-to-diffuse
ratio stays nearer SunFlow's (for a grey Ks and a grey diffuse of 0.5 as stored, ks / kd is 1.08 here, 0.71 in SunFlow
and 1.65 with the raw Ks over the linear diffuse; without the compensation the diffuse was halved and the ratio about
twice that). `specularFactor` is not read (the exporter never writes it). A material without the extension is mapped as
Plan 2's renderer did: `glossy2` at `DIELECTRIC_F0` below roughness 1, else `matte`, its `kd` as given.

Unlit (docs/scene-contract.md section 5): the surface must show its colour whatever the light, and light nothing. LuxCore
2.10.1 cannot hide a surface's light from other surfaces (`visibility.indirect.*.enable = false` did not stop a matte panel
lighting the floor beside it), so the surface is black (`kd` 0) and emits its colour at `UNLIT_GAIN`, 1e-4 of itself: it
lights the floor as a black panel does (22.972 against 22.971, measured). The pixels it covers then carry its colour x
1e-4, which the renderer reads back from the film by material id and divides by `UNLIT_GAIN`, so the image shows the
colour exactly (engine.py `read_unlit_layers`, tone.py `display`). Every unlit material has the one id `UNLIT_ID`, so one
pair of film outputs finds them all. A textured material that also says unlit stays textured (the contract's order).
"""
from pathlib import Path

SRGB_GAMMA = 2.2  # imagemap gamma for colour images (glTF: textures are sRGB)
DIELECTRIC_F0 = 0.04  # reflectance at normal incidence of a dielectric (IOR 1.5): glossy2's `ks`
SPECULAR_EXPONENT = 0.5  # `ks` = specularColorFactor ** this / SPECULAR_DIVISOR: SunFlow's uber, sqrt(Ks) / 2 (PR:1323-1325, 1375-1377)
SPECULAR_DIVISOR = 2.0
MAX_KS = 0.999  # the base's compensation, 1 / (1 - ks), is taken at most at this ks (ks 1: a mirror coat, no base left)
DEFAULT_IOR = 1.5  # KHR_materials_ior default
UNLIT_ID = 4242  # the material id of every unlit material (`id`); the film's unlit outputs are for it
UNLIT_GAIN = 1e-4  # an unlit material emits its colour times this, per channel: too faint to light anything (measured)
_OPACITY_MODES = ("BLEND", "MASK")  # contract section 2: alpha is cut-out opacity, never transmission


def material_props(name: str, mat: dict, texture_files: dict[int, Path], tunables: dict) -> dict[str, object]:
    """LuxCore properties for glTF material `mat`, as material `name`.

    `name` becomes the LuxCore material name, so it must be LuxCore-safe (letters, digits, underscore: no dots
    or spaces) and unique per material; textures derive their names from it (`<name>_tex`, `_alpha`, `_opacity`,
    `_kd`). `texture_files` maps glTF texture indices to image files on disk. A material whose texture index is
    missing from it (an unreadable image) is mapped by the untextured rules.
    """
    pbr = mat.get("pbrMetallicRoughness", {})
    extensions = mat.get("extensions", {})
    red, green, blue, alpha = pbr.get("baseColorFactor", [1, 1, 1, 1])
    colour = [float(red), float(green), float(blue)]
    material = f"scene.materials.{name}"

    if mat.get("extras", {}).get("sh3d", {}).get("kind") == "mirror":
        return {f"{material}.type": "mirror", f"{material}.kr": colour}

    image = texture_files.get(pbr.get("baseColorTexture", {}).get("index"))
    transmission = extensions.get("KHR_materials_transmission", {}).get("transmissionFactor", 0)
    if image is None and transmission > 0:
        return {
            f"{material}.type": "glass" if "KHR_materials_volume" in extensions else "archglass",
            f"{material}.kt": colour,
            f"{material}.kr": [1.0, 1.0, 1.0],
            f"{material}.interiorior": float(extensions.get("KHR_materials_ior", {}).get("ior", DEFAULT_IOR)),
        }

    props: dict[str, object] = {}
    if image is None and "KHR_materials_unlit" in extensions:
        props[f"{material}.kd"] = [0.0, 0.0, 0.0]
        props[f"{material}.emission"] = colour
        props[f"{material}.emission.gain"] = [UNLIT_GAIN] * 3  # LuxCore's gain is a colour: one value per channel
        props[f"{material}.id"] = UNLIT_ID
    elif image is None:
        props[f"{material}.kd"] = colour
    else:
        # glTF core: base colour = baseColorFactor x baseColorTexture. A white factor leaves the bare image.
        props.update(_imagemap(f"{name}_tex", image, SRGB_GAMMA))
        if colour == [1.0, 1.0, 1.0]:
            props[f"{material}.kd"] = f"{name}_tex"
        else:
            props.update(_scale(f"{name}_kd", f"{name}_tex", colour))
            props[f"{material}.kd"] = f"{name}_kd"

    roughness = 1.0  # unlit materials stay matte
    unlit = "KHR_materials_unlit" in extensions
    if not unlit:
        roughness = min(1.0, max(tunables["roughnessFloor"], float(pbr.get("roughnessFactor", 1))))
    layer = extensions.get("KHR_materials_specular")
    if layer is not None and not unlit:  # SunFlow's uber: the diffuse colour plus a glossy layer of the specular colour
        props[f"{material}.type"] = "glossy2"
        factor = layer.get("specularColorFactor", [1.0, 1.0, 1.0])  # glTF's default
        ks = [max(0.0, float(c)) ** SPECULAR_EXPONENT / SPECULAR_DIVISOR for c in factor]
        props[f"{material}.ks"] = ks
        props[f"{material}.uroughness"] = props[f"{material}.vroughness"] = roughness ** 2
        props.update(_under_the_coat(name, props[f"{material}.kd"], ks))
    elif roughness < 1:
        props[f"{material}.type"] = "glossy2"
        props[f"{material}.ks"] = [DIELECTRIC_F0] * 3
        props[f"{material}.uroughness"] = props[f"{material}.vroughness"] = roughness ** 2
    else:
        props[f"{material}.type"] = "matte"

    if mat.get("alphaMode", "OPAQUE") in _OPACITY_MODES:
        if image is not None:  # opacity = the image's alpha plane times baseColorFactor.a
            props.update(_imagemap(f"{name}_alpha", image, 1.0, channel="alpha"))
            props.update(_scale(f"{name}_opacity", f"{name}_alpha", float(alpha)))
            props[f"{material}.transparency"] = f"{name}_opacity"
        elif alpha < 1:
            props[f"{material}.transparency"] = float(alpha)
    return props


def _under_the_coat(name: str, kd, ks: list[float]) -> dict[str, object]:
    """The `kd` of a material with the specular layer, compensated for glossy2's coat (ruling R21): LuxCore 2.10.1's
    glossy2 multiplies its diffuse base by 1 - Schlick(ks), about 1 - ks off the highlight (red 0.5 under a white Ks:
    0.54 of the matte colour, measured), where SunFlow's uber adds its glossy layer over an unchanged diffuse. So the base
    is `kd` / (1 - ks) per channel, capped at 1 (glossy2 caps kd at 1 itself, so a texture is only scaled): off the
    highlight the material shows its matte colour again (within 5 %, test_scene_loader), up to that cap, which a light
    colour under a white coat reaches (0.5 and above). `kd` is a colour or the name of the texture that gives it."""
    gain = [1.0 / (1.0 - min(c, MAX_KS)) for c in ks]
    if isinstance(kd, str):
        return {**_scale(f"{name}_coat", kd, gain), f"scene.materials.{name}.kd": f"{name}_coat"}
    return {f"scene.materials.{name}.kd": [min(1.0, float(c) * g) for c, g in zip(kd, gain)]}


def emission_props(name: str, colour: list[float], power_W: float, efficacy: float) -> dict[str, object]:
    """LuxCore properties that make material `name` emit `power_W` watts in `colour` (contract section 8), for a
    mesh light: LuxCore spreads the power over the mesh of the one object that carries the material, so `power_W` is the
    share of the primitive that carries it. The colour is the entry's as given: `normalizebycolor` false stops LuxCore
    dividing it by its luminance, which would brighten a dim or tinted lamp (as for point lights). `efficacy` is
    lm/W (`lightUnits.luminousEfficacy_lm_per_W`), in LuxCore's spelling `efficency`. LuxCore emits from the front side of
    a surface only, which is how the exporter counted the area."""
    material = f"scene.materials.{name}"
    return {
        f"{material}.emission": [float(c) for c in colour],
        f"{material}.emission.power": float(power_W),
        f"{material}.emission.efficency": float(efficacy),
        f"{material}.emission.normalizebycolor": False,
    }


def _scale(texture: str, source: str, factor: float | list[float]) -> dict[str, object]:
    """`texture` = the texture named `source` times a constant."""
    prefix = f"scene.textures.{texture}"
    return {f"{prefix}.type": "scale", f"{prefix}.texture1": source, f"{prefix}.texture2": factor}


def _imagemap(texture: str, image: Path, gamma: float, channel: str | None = None) -> dict[str, object]:
    prefix = f"scene.textures.{texture}"
    props: dict[str, object] = {f"{prefix}.type": "imagemap", f"{prefix}.file": str(image), f"{prefix}.gamma": gamma}
    if channel is not None:
        props[f"{prefix}.channel"] = channel
    return props
