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
loader adds it to the material of each primitive the entry covers). A lamp's glow, which only the camera sees and which
lights nothing, is `camera_glow_props` added to its glass, which is drawn as `stop_glass_props` (Plan 6), and its bulb
`bulb_props` (Plan 4, stop-glass since Plan 6; AC-11-4).

glTF defaults apply to absent fields. `metallicFactor` is not read: the contract writes metallic 1 only
for mirrors, which are recognised by `extras.sh3d.kind`. Colours are linear already; images are sRGB.

Shiny (T8, docs/scene-contract.md section 5): SunFlow's `uber` shader for observer views at best quality is the diffuse colour
(or texture) plus a glossy layer of colour `sqrt(specular) / 2` per channel (PR:1323-1325, 1375-1377), and the exporter writes that
specular colour, linearised like every contract colour, as `KHR_materials_specular`'s `specularColorFactor`. A lit or
textured material with the extension is `glossy2` whatever its roughness, `ks` = `sqrt(factor) / 2` per channel
(`materials.specularExponent`, `materials.specularDivisor`) on that linear value, not on SunFlow's raw one, and `kd` the
base colour (or texture) / (1 - ks) per channel (`_under_the_coat`, ruling R21): glossy2 dims its base by about 1 - ks under the coat,
where SunFlow's uber adds its layer over an unchanged diffuse, so off the highlight the material shows its matte colour
again (within 5 %); where that would pass 1 in a channel, all three channels are scaled down together (ruling R22), so the
hue is kept and nothing clips (for a texture, from its brightest texel). Our diffuse is linear too, so with the layers adding up as SunFlow's the specular-to-diffuse
ratio stays nearer SunFlow's (for a grey Ks and a grey diffuse of 0.5 as stored, ks / kd is 1.08 here, 0.71 in SunFlow
and 1.65 with the raw Ks over the linear diffuse; without the compensation the diffuse was halved and the ratio about
twice that). `specularFactor` is not read (the exporter never writes it). A material without the extension is mapped as
Plan 2's renderer did: `glossy2` at `materials.dielectricF0` below roughness 1, else `matte`, its `kd` as given.

The albedo cap (BL-130, BL-135; docs/superpowers/specs/2026-12-06-phase2-plan9-settings-review-design.md section 6): SH3D's
white (1, 1, 1) loses no light per bounce, where white interior paint reflects 0.8 to 0.9 (its light reflectance value). An
opaque material's colour is scaled by `min(1, materials.albedoCap / m)`, `m` the brightest channel of its base colour (of a
texture's brightest texel times the colour factor, `texel_peak`): a colour brighter than the cap comes down with its hue
kept, a darker one is untouched, and a texture takes the factor through its `scale` texture. It is worked out before the
coat's compensation. Glass, mirrors and unlit materials (a textured one too: the module draws it with no specular layer)
are left as they are. `capped_base_colour` does it, and the lamp planner reads a lamp's reflector colour through it too.
The cap is 0.85 since renderer 0.9.0 (1.0, off, in 0.8.2 and before; a cap of 1 or more changes nothing).

Unlit (docs/scene-contract.md section 5): the surface must show its colour whatever the light, and light nothing. LuxCore
2.10.1 cannot hide a surface's light from other surfaces (`visibility.indirect.*.enable = false` did not stop a matte panel
lighting the floor beside it), so the surface is black (`kd` 0) and emits its colour at `UNLIT_GAIN`, 1e-4 of itself: it
lights the floor as a black panel does (22.972 against 22.971, measured). The pixels it covers then carry its colour x
1e-4, which the renderer reads back from the film by material id and divides by `UNLIT_GAIN`, so the image shows the
colour exactly (engine.py `read_unlit_layers`, tone.py `display`). Every unlit material has the one id `UNLIT_ID`, so one
pair of film outputs finds them all. A textured material that also says unlit stays textured (the contract's order).
"""
import io
import math
from collections.abc import Sequence
from pathlib import Path

from PIL import Image

SRGB_GAMMA = 2.2  # imagemap gamma for colour images (glTF: textures are sRGB)
# `materials` of config/tunables.json: `dielectricF0` (0.04), the reflectance at normal incidence of a dielectric (IOR 1.5),
# glossy2's `ks` for a material without the specular extension; `specularExponent` (0.5) and `specularDivisor` (2.0), `ks` =
# specularColorFactor ** exponent / divisor: SunFlow's uber, sqrt(Ks) / 2 (PR:1323-1325, 1375-1377); `albedoCap` (0.85; 1.0 is off),
# the brightest an opaque material's colour may be (see the albedo cap above)
MAX_KS = 0.999  # the base's compensation, 1 / (1 - ks), is taken at most at this ks (ks 1: a mirror coat, no base left)
DEFAULT_IOR = 1.5  # KHR_materials_ior default
UNLIT_ID = 4242  # the material id of every unlit material (`id`); the film's unlit outputs are for it
# The object id of every stop-glass object, set by day with a sky picture only (`scene_loader._add_sky_behind_glass`; BL-001).
# An object id, not a material id: PATHOCL takes one MATERIAL_ID_MASK per film and the unlit layers' is that one (measured,
# docs/audit/lenses/gpu-spike/report.md, D3); the film's OBJECT_ID_MASK output for it reads the glass's share of each pixel.
STOP_GLASS_ID = 4243
# The material id of every material drawn as glass (`drawn_as_glass`; BL-157). The film's MATERIAL_ID output (a UINT id image,
# engine.glass_film_outputs) marks a pixel as glass once one of its samples' nearest hit is glass: the white point leaves those
# pixels out, because LuxCore's ALBEDO there blends what is behind the glass with the room reflected in it. A material id, not
# an object id: PATHOCL takes one OBJECT_ID_MASK per film and the stop-glass's is that one, and a mask would read only the
# quarter of the samples that stop on pass-through archglass (docs/audit/white-point/glass-spike/report.md, D1).
GLASS_ID = 4244
# The material id of every material drawn as glass that is the glass of a door or window (`extras.sh3d.windowGlass`, plugin
# 0.4.2, EX2; Plan 9 spec section 3.2): the film's MATERIAL_ID marks its pixels as GLASS_ID's, and the job reads them apart as
# the window layer (engine.window_coverage). Every reader of GLASS_ID counts both ids (GLASS_IDS), so a scene whose only
# glass is window glass is masked out of the white point as before. Open doorways with no glass are not in it.
WINDOW_GLASS_ID = 4245
GLASS_IDS = frozenset({GLASS_ID, WINDOW_GLASS_ID})  # every material drawn as glass carries one of them
# The LuxCore material types that shade their coat on the front face only: seen from behind they are the diffuse base alone, so a
# double-sided primitive of one gets a reversed copy (`scene_loader._add_reversed_copy`). `material_props` emits glossy2 (the
# specular layer and the dielectric coat of a roughness below 1); matte and mirror are shaded alike from both sides, and glass
# is not copied, nor is one with `transparency` (see `_add_reversed_copy`).
ONE_SIDED_COAT_TYPES = frozenset({"glossy2"})
UNLIT_GAIN = 1e-4  # an unlit material emits its colour times this, per channel: too faint to light anything (measured)
# A camera-only glow is emitted from both sides of its triangles (`camera_glow_props`) through a uniform emission map: LuxCore
# 2.10.1 emits from the front only otherwise (its `emission.theta` stops at 90 degrees), and with a map it skips that test
# (`TriangleLight_GetRadiance`). A mapped emitter's watts are spread over the whole sphere: measured, without the clamp,
# the same watts gave 1/12.6 of the one-sided radiance, 4 pi. This gain gives the glow the one-sided radiance back
GLOW_MAP_GAIN = 4 * math.pi
_OPACITY_MODES = ("BLEND", "MASK")  # contract section 2: alpha is cut-out opacity, never transmission


def material_props(name: str, mat: dict, texture_files: dict[int, Path], tunables: dict,
                   texture_peaks: dict[int, tuple[float, float, float]] | None = None) -> dict[str, object]:
    """LuxCore properties for glTF material `mat`, as material `name`.

    `name` becomes the LuxCore material name, so it must be LuxCore-safe (letters, digits, underscore: no dots
    or spaces) and unique per material; textures derive their names from it (`<name>_tex`, `_alpha`, `_opacity`,
    `_kd`). `texture_files` maps glTF texture indices to image files on disk. A material whose texture index is
    missing from it (an unreadable image) is mapped by the untextured rules. `texture_peaks` maps the same indices to
    each image's brightest texel per channel (`texel_peak`, worked out where the image was decoded); for an index
    without one the file is read here.
    """
    pbr = mat.get("pbrMetallicRoughness", {})
    extensions = mat.get("extensions", {})
    red, green, blue, alpha = pbr.get("baseColorFactor", [1, 1, 1, 1])
    colour = [float(red), float(green), float(blue)]
    material = f"scene.materials.{name}"

    if _is_mirror(mat):
        return {f"{material}.type": "mirror", f"{material}.kr": colour}

    index = pbr.get("baseColorTexture", {}).get("index")
    image = texture_files.get(index)
    if drawn_as_glass(mat, textured=image is not None):
        return {
            f"{material}.type": "glass" if "KHR_materials_volume" in extensions else "archglass",
            f"{material}.kt": colour,
            f"{material}.kr": [1.0, 1.0, 1.0],
            f"{material}.interiorior": float(extensions.get("KHR_materials_ior", {}).get("ior", DEFAULT_IOR)),
            f"{material}.id": WINDOW_GLASS_ID if is_window_glass(mat) else GLASS_ID,
        }

    unlit = "KHR_materials_unlit" in extensions
    layer = extensions.get("KHR_materials_specular")
    texels = None
    if image is not None and not unlit and (layer is not None or tunables["materials"]["albedoCap"] < 1):
        texels = (texture_peaks or {}).get(index) or _peak_of_file(image)  # read only where the cap or the coat needs it
    colour = capped_base_colour(mat, texels, tunables)  # opaque only (glass returned above), before the coat's compensation

    props: dict[str, object] = {}
    if image is None and unlit:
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
    if not unlit:
        roughness = min(1.0, max(tunables["roughnessFloor"], float(pbr.get("roughnessFactor", 1))))
    if layer is not None and not unlit:  # SunFlow's uber: the diffuse colour plus a glossy layer of the specular colour
        props[f"{material}.type"] = "glossy2"
        factor = layer.get("specularColorFactor", [1.0, 1.0, 1.0])  # glTF's default
        settings = tunables["materials"]
        ks = [max(0.0, float(c)) ** settings["specularExponent"] / settings["specularDivisor"] for c in factor]
        props[f"{material}.ks"] = ks
        props[f"{material}.uroughness"] = props[f"{material}.vroughness"] = roughness ** 2
        if texels is None:
            peak = colour
        else:  # the texture's brightest texel per channel times the (capped) base colour factor
            peak = [t * c for t, c in zip(texels, colour)]
        props.update(_under_the_coat(name, props[f"{material}.kd"], ks, peak))
    elif roughness < 1:
        props[f"{material}.type"] = "glossy2"
        props[f"{material}.ks"] = [tunables["materials"]["dielectricF0"]] * 3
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


def capped_base_colour(mat: dict, texels: Sequence[float] | None, tunables: dict) -> list[float]:
    """The base colour factor of material `mat`, drawn as an opaque surface, as the renderer draws it: scaled by min(1,
    `materials.albedoCap` / m), `m` its brightest channel, or for a texture (`texels`: its brightest texel per channel,
    `texel_peak`; None for no usable texture) the brightest channel of texel x factor. So a colour at or under the cap is
    returned as it is, and at a cap of 1 or more (off) every colour is, whatever its factor. A mirror and an unlit material
    are returned as they are, the cap being for what paint reflects. The caller has set glass aside (`drawn_as_glass`).
    `material_props` and the lamp planner (`lamps._World.albedo`) both read the colour through this one function."""
    pbr = mat.get("pbrMetallicRoughness", {})
    colour = [float(c) for c in pbr.get("baseColorFactor", [1, 1, 1, 1])[:3]]
    cap = tunables["materials"]["albedoCap"]
    if cap >= 1 or _is_mirror(mat) or "KHR_materials_unlit" in mat.get("extensions", {}):
        return colour
    peaks = (1.0, 1.0, 1.0) if texels is None else texels
    brightest = max(c * float(t) for c, t in zip(colour, peaks))
    if brightest <= cap:
        return colour
    factor = cap / brightest
    return [c * factor for c in colour]


def drawn_as_glass(mat: dict, textured: bool) -> bool:
    """Whether `material_props` draws glTF material `mat` as glass (`archglass`, or `glass` with a volume): it is not a
    mirror, its base colour has no texture the renderer can use (`textured`: the texture's image decodes in full,
    `decode_image`) and its `KHR_materials_transmission` factor is above 0. Then it lets its base colour through per
    channel (`kt`). The lamp planner asks the same (lamps.py), so the glass that glows is the glass that is drawn."""
    transmission = mat.get("extensions", {}).get("KHR_materials_transmission", {}).get("transmissionFactor", 0)
    return not _is_mirror(mat) and not textured and transmission > 0


def is_window_glass(mat: dict) -> bool:
    """Whether glTF material `mat` is flagged as the glass of a door or window (`extras.sh3d.windowGlass` true, which the
    exporter writes on glass materials only; older packages lack it). `material_props` gives such a material, when it draws
    it as glass, WINDOW_GLASS_ID."""
    return _sh3d_extras(mat).get("windowGlass") is True


def _is_mirror(mat: dict) -> bool:
    return _sh3d_extras(mat).get("kind") == "mirror"


def _sh3d_extras(mat: dict) -> dict:
    """`mat`'s `extras.sh3d` object; {} where it, or the `extras` holding it, is absent or not an object (a package
    from elsewhere may hold any JSON there: such a material carries no flag)."""
    extras = mat.get("extras")
    sh3d = extras.get("sh3d") if isinstance(extras, dict) else None
    return sh3d if isinstance(sh3d, dict) else {}


def decode_image(data: bytes) -> tuple[str, tuple[float, float, float]] | None:
    """(file suffix, brightest texel per channel, `texel_peak`) for an image Pillow decodes in full, else None: the one
    test of whether the renderer can use a texture (the scene loader writes only these; the lamp planner reads glass by
    it)."""
    try:
        with Image.open(io.BytesIO(data)) as image:
            image.load()  # opening reads the header only; a truncated image fails here
            suffix = ".jpg" if image.format == "JPEG" else f".{image.format.lower()}"
            return suffix, texel_peak(image)
    except MemoryError:
        raise  # the host's memory, not an unreadable image: the job ends `out-of-memory`
    except Exception:  # whatever the decoder raises (OSError, SyntaxError, ValueError, ...) means unreadable
        return None


def _under_the_coat(name: str, kd, ks: list[float], peak: list[float]) -> dict[str, object]:
    """The `kd` of a material with the specular layer, compensated for glossy2's coat (rulings R21 and R22): LuxCore
    2.10.1's glossy2 multiplies its diffuse base by 1 - Schlick(ks), about 1 - ks off the highlight (red 0.5 under a white
    Ks: 0.54 of the matte colour, measured), where SunFlow's uber adds its glossy layer over an unchanged diffuse. So the
    base is `kd` x g, g = 1 / (1 - ks) per channel; and where `peak` x g (`peak` the base's brightest value per channel:
    the colour, or a texture's brightest texel times its colour factor) would pass 1 in some channel, all three channels
    are scaled by one factor s = 1 / max(peak x g), so nothing clips (glossy2 caps kd at 1 per channel, which turned a
    beige grey) and what the coat leaves, kd x g x s x (1 - ks), is the base colour x s: its hue exactly, and off the
    highlight its matte colour when s is 1 (within 5 %, test_scene_loader), a little dimmer when not (a light colour
    under a white coat: beige (0.8, 0.7, 0.55) at 0.625 of its matte brightness). `kd` is a colour or the name of the
    texture that gives it; the texture is scaled by g x s, one factor per channel for every texel."""
    gain = [1.0 / (1.0 - min(c, MAX_KS)) for c in ks]
    brightest = max(float(p) * g for p, g in zip(peak, gain))
    factor = [g * (min(1.0, 1.0 / brightest) if brightest > 0 else 1.0) for g in gain]
    if isinstance(kd, str):
        return {**_scale(f"{name}_coat", kd, factor), f"scene.materials.{name}.kd": f"{name}_coat"}
    return {f"scene.materials.{name}.kd": [min(1.0, float(c) * f) for c, f in zip(kd, factor)]}


def texel_peak(image: Image.Image) -> tuple[float, float, float]:
    """The brightest texel per channel of a decoded image, as the renderer's imagemap reads it: Pillow's extrema of the 8-bit
    values / 255, decoded with SRGB_GAMMA (a grey image's for all three channels; another mode is converted to RGB first;
    alpha is not colour)."""
    if image.mode not in ("RGB", "RGBA", "L", "LA"):
        image = image.convert("RGB")
    extrema = image.getextrema()
    if image.mode == "L":
        tops = [extrema[1]] * 3
    elif image.mode == "LA":
        tops = [extrema[0][1]] * 3
    else:
        tops = [extrema[channel][1] for channel in range(3)]
    return tuple((top / 255) ** SRGB_GAMMA for top in tops)


def _peak_of_file(image: Path) -> tuple[float, float, float]:
    """`texel_peak` of the image file `image`; (1, 1, 1) when it cannot be read (nothing can clip then)."""
    try:
        with Image.open(image) as decoded:
            return texel_peak(decoded)
    except MemoryError:
        raise  # the host's memory, not an unreadable image: the job ends `out-of-memory`
    except Exception:  # a file that is gone or that Pillow cannot decode
        return (1.0, 1.0, 1.0)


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


def camera_glow_props(name: str, colour: list[float], power_W: float, efficacy: float, both_sides: Path,
                      emission_scale: float = 1.0) -> dict[str, object]:
    """Emission of `power_W` watts in `colour` (`emission_props`) that only the camera sees, to add to material `name`: never
    picked by direct-light sampling and hidden from every bounced ray (`visibility.indirect.*`, which in LuxCore 2.10.1
    hides an emission only, never the surface), so it lights nothing and shows in no mirror; the material is otherwise
    unchanged for every ray (Plan 4 spec section 12, "keep-archglow"). It is emitted from both sides, through the uniform
    emission map `both_sides` (a white image) at GLOW_MAP_GAIN: LuxCore takes a triangle light's side from the same shading
    normal as archglass's side, so a one-sided glow could face away from the light only by turning the glass, which would
    change what the glass lets through. LuxCore adds a surface's emission only where a ray stops at it: an opaque surface
    stops the camera's rays on both sides; `archglass` stops them only on its front, the side its shading normal faces,
    where it reflects, at least a quarter of the samples (it passes the others through,
    `ArchGlassMaterial_GetPassThroughTransparency`), so archglass shows its glow at that share, on that side. Lamp glass is
    not drawn as archglass with this any more but as `stop_glass_props` (Plan 6): glass at IOR 1 stops every camera ray, on
    either side, so the glow shows at its full planned radiance on every sample; the side the shading normal faces matters
    only for what a shadow ray passes (`lamps.shadow_factor`). `emission_scale` (`lamps.glowEmission`; 0 for `render
    --dark-glow`, BL-089) multiplies the gain only: the glass, its planning and every id stay as with the glow, so a
    render with the glow dark differs from the glow-on render by the glow alone. The gain, not the colour: LuxCore
    normalises a power-given emission by its colour's luminance, which a black colour would divide by zero; the gain
    multiplies after that."""
    material = f"scene.materials.{name}"
    return {
        **emission_props(name, colour, power_W, efficacy),
        f"{material}.emission.mapfile": str(both_sides),
        f"{material}.emission.gain": [GLOW_MAP_GAIN * float(emission_scale)] * 3,
        **{f"{material}.visibility.indirect.{kind}.enable": False for kind in ("diffuse", "glossy", "specular")},
        f"{material}.emission.directlightsampling.type": "DISABLED",
    }


def stop_glass_props(name: str, kt: Sequence[float], shadow: Sequence[float]) -> dict[str, object]:
    """Material `name` as stop-glass (Plan 6 spec section 6.1), the glass of a lamp that glows for the camera: LuxCore `glass`
    at an index of 1 on both sides, `kr` black. With no change of index it bends nothing and (Fresnel 0) reflects nothing,
    and `glass` is not pass-through, so every camera ray stops at it, on either side, and picks up the glow's emission
    (`camera_glow_props`, added by the caller) at its full radiance; the ray then goes on through, `kt` per channel, as
    through clear glass. `shadow` is `transparency.shadow`, what a shadow ray passes, always set (black blocks it):
    the caller gives the share the glass it replaces passed (`lamps.shadow_factor`), so the room is lit as before. A ray
    that is not the camera's and not a shadow ray meets the glass as clear glass of `kt` and the glow is hidden from it
    (`camera_glow_props`); the crossing spends two specular path vertices, so a path of the engine's depth has two bounces
    fewer behind the glass, and a camera ray that has crossed it counts as a bounced ray (what lies behind glowing glass
    is not shown as through clear glass: contract section 8, "Behind glowing glass").

    The material is only the glass. Its objects get `STOP_GLASS_ID` as their `id`, and its glow (`camera_glow_props`) the
    light group `scene_loader.GLOW_GROUP`, from `scene_loader._add_sky_behind_glass` and only in a scene that draws a sky
    picture by day, beside the second sky marker (BL-001): a night scene, or one under the physical sky, builds as before."""
    material = f"scene.materials.{name}"
    return {f"{material}.type": "glass", f"{material}.kt": [float(c) for c in kt], f"{material}.kr": [0.0, 0.0, 0.0],
            f"{material}.interiorior": 1.0, f"{material}.exteriorior": 1.0,
            f"{material}.transparency.shadow": [float(c) for c in shadow]}


def bulb_props(name: str, colour: list[float], power_W: float, efficacy: float, both_sides: Path,
               emission_scale: float = 1.0) -> dict[str, object]:
    """Material `name` as a sphere bulb only the camera sees (Plan 4; stop-glass since Plan 6 spec section 6.2):
    `stop_glass_props` passing everything (`kt` 1, `transparency.shadow` 1) plus `camera_glow_props`. Every camera ray stops at
    it and picks up the bulb's emission, so it shows its planned radiance on every sample, then goes on through, as through
    clear glass, to what is behind it. A shadow ray passes at its full weight, and a bounced ray meets the glass as `kt` 1
    (the glow is hidden from it), so the sphere light still lights the room and a mirror shows what is behind the bulb. (The
    archglass it replaces, at an interior IOR of 1.001, passed a ray three times in four and showed the bulb on the
    fourth, so at a quarter of its radiance.)"""
    return stop_glass_props(name, [1.0, 1.0, 1.0], [1.0, 1.0, 1.0]) | camera_glow_props(name, colour, power_W, efficacy,
                                                                                        both_sides, emission_scale)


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
