# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Maps a glTF material to LuxCore material properties (docs/scene-contract.md section 5, Phase 1 rules).

Pure: returns a flat dict of LuxCore property names to plain values, `scene.textures.*` included. The
caller (the scene loader) sets them on a pyluxcore scene. Cases are checked in the contract's order:

1. mirror (`extras.sh3d.kind == "mirror"`)                      -> `mirror`
2. textured (a readable image for `baseColorTexture`)           -> `matte` or `glossy2`, `kd` = image x base colour
3. untextured with `KHR_materials_transmission`                 -> `archglass`; with `KHR_materials_volume`, `glass`
4. lit (roughness)                                              -> `matte` (roughness 1) or `glossy2`
5. unlit, and emissive (light-source shapes)                    -> `matte`, until Phase 2

glTF defaults apply to absent fields. `metallicFactor` is not read: the contract writes metallic 1 only
for mirrors, which are recognised by `extras.sh3d.kind`. Colours are linear already; images are sRGB.
"""
from pathlib import Path

SRGB_GAMMA = 2.2  # imagemap gamma for colour images (glTF: textures are sRGB)
DIELECTRIC_F0 = 0.04  # reflectance at normal incidence of a dielectric (IOR 1.5): glossy2's `ks`
DEFAULT_IOR = 1.5  # KHR_materials_ior default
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
    if image is None:
        props[f"{material}.kd"] = colour
    else:
        # glTF core: base colour = baseColorFactor x baseColorTexture. A white factor leaves the bare image.
        props.update(_imagemap(f"{name}_tex", image, SRGB_GAMMA))
        if colour == [1.0, 1.0, 1.0]:
            props[f"{material}.kd"] = f"{name}_tex"
        else:
            props.update(_scale(f"{name}_kd", f"{name}_tex", colour))
            props[f"{material}.kd"] = f"{name}_kd"

    roughness = 1.0  # unlit and emissive materials stay matte (Phase 1)
    if "KHR_materials_unlit" not in extensions and not any(mat.get("emissiveFactor", [0, 0, 0])):
        roughness = min(1.0, max(tunables["roughnessFloor"], float(pbr.get("roughnessFactor", 1))))
    if roughness < 1:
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
