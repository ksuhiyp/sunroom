# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Will a GPU job fit (AC-09-2, AC-09-3, AC-22-1; design 2026-12-23-phase3-plan3-crash-vram, section 5.4).

The memory model (`memory` of config/tunables.json, fitted by the P3-3 spike), the pre-scan of a package, the texture plan
(halve the biggest first, never below `textureFloorPx`) and the largest size of the same proportions that would fit. Pure:
no LuxCore, and no figure of its own. "MB" is MiB (2^20 bytes) throughout.

The pre-scan reads the package alone, so a home's first render and its reuse are checked alike. It errs toward counting an
output the build then leaves out; what only the build knows is whether a lamp's glow puts stop-glass before the sky
(`behindGlass`), whether a glass primitive is drawn wholly as a lamp's glow (`glass`), and whether an unlit one is.
"""
import io
import math
from dataclasses import dataclass

from PIL import Image

from sunroom_render.contract import RawPackage
from sunroom_render.glb import _image, _walk, split_chunks
from sunroom_render.materials import _is_mirror, drawn_as_glass

OUTPUT_KINDS = ("plain", "denoise", "unlit", "sky", "behindGlass", "glass")  # the keys of `memory.filmBytesPerPixel`
MIB = 1 << 20
_UNKNOWN_MODE_BYTES = 4  # a Pillow mode `memory.textureBytesPerTexel` does not hold: as the widest that it does
_ALPHA_MODE = "L"  # the alpha plane of a blended or masked texture, loaded again as a map of its own
_WIDE_MODE = "I;16"  # its figure is a 16-bit channel's: a 16-bit PNG counts it per channel (ruling R14)
_TRANSPARENT_MODE = "RGBA"  # a PNG with tRNS: OIIO expands it to an alpha channel (ruling R15)
_PNG_CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}  # channels by the IHDR's colour type (the PNG specification, 11.2.2)


@dataclass(frozen=True)
class MemoryModel:
    base_mb: float
    film_bpp: dict[str, float]  # bytes per pixel by output kind
    bytes_per_triangle: float
    build_triangle_factor: float  # LuxCore's triangles per glTF triangle
    reserve_mb: float
    reserve_share: float  # of the GPU's total
    texture_floor_px: int
    assumed_in_use_mb: int  # when nvidia-smi says nothing
    free_round_mb: int
    texture_bytes_per_texel: dict[str, float]  # by Pillow mode

    @classmethod
    def of(cls, tunables: dict) -> "MemoryModel":
        memory = tunables["memory"]
        return cls(base_mb=memory["baseMB"], film_bpp=dict(memory["filmBytesPerPixel"]),
                   bytes_per_triangle=memory["bytesPerTriangle"], build_triangle_factor=memory["buildTriangleFactor"],
                   reserve_mb=memory["reserveMB"], reserve_share=memory["reserveShare"],
                   texture_floor_px=memory["textureFloorPx"], assumed_in_use_mb=memory["assumedInUseMB"],
                   free_round_mb=memory["freeRoundMB"],
                   texture_bytes_per_texel=dict(memory["textureBytesPerTexel"]))

    def reserve(self, total_mb: float) -> float:
        return self.reserve_mb + self.reserve_share * total_mb


@dataclass(frozen=True)
class TextureInfo:
    index: int  # the glTF texture's
    width: int
    height: int
    bytes_per_texel: float

    def size_at(self, halvings: int) -> tuple[int, int]:
        """Each side over 2 ** `halvings`, rounded up: as `Image.reduce` writes the shrunk file (ruling R19)."""
        up = (1 << halvings) - 1
        return max(1, (self.width + up) >> halvings), max(1, (self.height + up) >> halvings)

    def bytes_at(self, halvings: int) -> int:
        width, height = self.size_at(halvings)
        return int(width * height * self.bytes_per_texel)


@dataclass(frozen=True)
class PackageScan:
    outputs: frozenset[str]  # of OUTPUT_KINDS
    triangles: int  # glTF's
    textures: tuple[TextureInfo, ...]  # the ones a plan may halve
    sky_bytes: int  # the sky picture: in memory, never halved


@dataclass(frozen=True)
class TexturePlan:
    halvings: tuple[tuple[int, int], ...]  # (texture index, times halved), sorted by index

    def halved(self, index: int) -> int:
        return dict(self.halvings).get(index, 0)

    def reduced(self, scan: PackageScan) -> dict | None:
        """`done.texturesReduced`: how many of the scan's textures this plan halves, the longer side of the largest of
        them before and after, and the memory saved; None when nothing is shrunk."""
        if not self.halvings:
            return None
        textures = {texture.index: texture for texture in scan.textures}
        planned = [(textures[index], times) for index, times in self.halvings]
        largest, times = max(planned, key=lambda entry: max(entry[0].width, entry[0].height))
        saved = sum(texture.bytes_at(0) - texture.bytes_at(n) for texture, n in planned)
        return {"count": len(planned), "of": len(scan.textures), "largestFrom": max(largest.width, largest.height),
                "largestTo": max(largest.size_at(times)), "savedMB": round(saved / MIB)}


NOTHING_SHRUNK = TexturePlan(())


@dataclass(frozen=True)
class Check:
    plan: TexturePlan | None  # None: the job does not fit
    need_mb: float  # the prediction plus the reserve
    predicted_mb: float  # textures as planned, or at their floor when refused
    free_mb: float  # rounded down to `freeRoundMB`
    others_mb: float  # in use by other programs
    fits: tuple[int, int] | None  # when refused: the largest size that would fit, None when none would

    @property
    def refused(self) -> bool:
        return self.plan is None


def scan_package(raw: RawPackage, denoise: bool, bytes_per_texel: dict[str, float]) -> PackageScan:
    """What a job of `raw` puts in GPU memory, read from the `.glb`'s JSON, its accessor counts and its image headers (no
    pixel is decoded). The rules are the scene loader's, erring toward counting: a drawn primitive that is not a mesh
    light's is unlit or glass as `materials.material_props` draws it untextured, whatever its texture (the build draws it
    textured only when the image decodes in full, which a header cannot tell: P3-3 final review, M2; SH3D's exporter
    textures neither); a day sky picture has the sky layers, and with a lamp that is on those behind glowing glass too.
    Textures are those a material's `baseColorTexture` names, each once, plus 1 byte a texel where a material blends or
    masks it (its alpha plane, ruling R12); one whose header cannot be read is left out. A texel counts `bytes_per_texel`
    (`memory.textureBytesPerTexel`) of its image's mode, as `texel_bytes` reads it."""
    document, binary = split_chunks(raw.glb)
    materials = document.get("materials", [])
    headers: dict[int, tuple[int, int, float] | None] = {}  # by image index: width, height, bytes a texel

    def header(image) -> tuple[int, int, float] | None:
        if not isinstance(image, int) or not 0 <= image < len(document.get("images", [])):
            return None
        if image not in headers:
            try:
                data = _image(document, binary, image)
                with Image.open(io.BytesIO(data)) as opened:
                    headers[image] = (opened.width, opened.height, texel_bytes(opened, data, bytes_per_texel))
            except MemoryError:
                raise  # the host's memory: counting the texture as none would mis-count the check
            except Exception:  # whatever the reader raises means unreadable, as `materials.decode_image` has it
                headers[image] = None
        return headers[image]

    def texture_header(index) -> tuple[int, int, float] | None:
        textures = document.get("textures", [])
        if not isinstance(index, int) or not 0 <= index < len(textures):
            return None
        return header(textures[index].get("source"))

    def base_texture(material: dict):
        return material.get("pbrMetallicRoughness", {}).get("baseColorTexture", {}).get("index")

    lights = raw.render["lights"]
    emitters = {(light["node"], light["material"]) for light in lights.get("mesh", []) if max(light["color"]) > 0}
    outputs = {"plain"} | ({"denoise"} if denoise else set())
    triangles = 0
    for node, _ in _walk(document, raw.render["gltf"]["rootNode"]):
        mesh = document["nodes"][node].get("mesh")
        for primitive in [] if mesh is None else document["meshes"][mesh]["primitives"]:
            accessor = primitive.get("indices", primitive["attributes"]["POSITION"])
            count = document["accessors"][accessor]["count"] // 3
            triangles += count
            number = primitive.get("material")
            if not count or number is None or (node, number) in emitters:
                continue
            material = materials[number]
            if drawn_as_glass(material, textured=False):
                outputs.add("glass")
            elif "KHR_materials_unlit" in material.get("extensions", {}) and not _is_mirror(material):
                outputs.add("unlit")

    environment = raw.render["environment"]
    sky = environment["sky"]
    picture = header(sky["texture"]["image"]) if sky["mode"] == "texture" else None
    if picture is not None and environment["sun"]["enabled"]:
        outputs.add("sky")
        if any(max(light["color"]) > 0 for light in lights["point"]):
            outputs.add("behindGlass")

    named: set[int] = set()
    with_alpha: set[int] = set()
    for material in materials:
        index = base_texture(material)
        if index is not None:
            named.add(index)
            if material.get("alphaMode", "OPAQUE") in ("BLEND", "MASK"):
                with_alpha.add(index)
    textures = []
    for index in sorted(named):
        found = texture_header(index)
        if found is not None:
            width, height, per_texel = found
            if index in with_alpha:
                per_texel += bytes_per_texel.get(_ALPHA_MODE, _UNKNOWN_MODE_BYTES)
            textures.append(TextureInfo(index, width, height, per_texel))
    sky_bytes = 0
    if picture is not None:
        width, height, per_texel = picture
        sky_bytes = int(width * height * per_texel)
    return PackageScan(frozenset(outputs), triangles, tuple(textures), sky_bytes)


def texel_bytes(image: Image.Image, data: bytes, bytes_per_texel: dict[str, float]) -> float:
    """The bytes a texel of `image` (opened from `data`, its file; not decoded) takes in GPU memory. By its Pillow mode's
    figure in `bytes_per_texel` (a mode not there counts 4), except two PNGs Pillow opens as a narrower mode than LuxCore
    holds: a 16-bit one (IHDR bit depth 16), whose every channel counts the `I;16` figure (ruling R14: Pillow opens 16-bit
    RGB as `RGB` and 16-bit grey-alpha and RGBA as `RGBA`), and one with a tRNS chunk, which counts `RGBA`'s (ruling R15).
    A 16-bit PNG with tRNS counts its alpha as one more channel."""
    def figure(mode: str) -> float:
        return bytes_per_texel.get(mode, _UNKNOWN_MODE_BYTES)

    transparent = "transparency" in image.info
    if image.format == "PNG" and data[12:16] == b"IHDR":
        depth, colour = data[24], data[25]  # after the signature (8), the chunk's length (4), "IHDR", width and height
        if depth == 16:
            return (_PNG_CHANNELS.get(colour, max(_PNG_CHANNELS.values())) + int(transparent)) * figure(_WIDE_MODE)
    return figure(_TRANSPARENT_MODE) if transparent else figure(image.mode)


def _can_halve(texture: TextureInfo, halvings: int, floor_px: int) -> bool:
    smaller = texture.size_at(halvings + 1)
    return max(smaller) >= floor_px and smaller != texture.size_at(halvings)


def texture_plan(textures: tuple[TextureInfo, ...], budget_bytes: float, floor_px: int) -> TexturePlan | None:
    """The textures to halve so that they take at most `budget_bytes`: the one that takes the most memory, ties by index,
    again and again; none below a longer side of `floor_px`. None when they do not fit even so."""
    by_index = {texture.index: texture for texture in textures}
    halvings = dict.fromkeys(by_index, 0)
    total = sum(texture.bytes_at(0) for texture in textures)
    while total > budget_bytes:
        candidates = [index for index, texture in by_index.items() if _can_halve(texture, halvings[index], floor_px)]
        if not candidates:
            return None
        index = min(candidates, key=lambda i: (-by_index[i].bytes_at(halvings[i]), i))
        total -= by_index[index].bytes_at(halvings[index]) - by_index[index].bytes_at(halvings[index] + 1)
        halvings[index] += 1
    return TexturePlan(tuple(sorted((index, times) for index, times in halvings.items() if times)))


def _floor_bytes(textures: tuple[TextureInfo, ...], floor_px: int) -> int:
    total = 0
    for texture in textures:
        times = 0
        while _can_halve(texture, times, floor_px):
            times += 1
        total += texture.bytes_at(times)
    return total


def largest_fitting(width: int, height: int, fixed_mb: float, bytes_per_pixel: float,
                    budget_mb: float) -> tuple[int, int] | None:
    """The largest size of `width` x `height`'s proportions, at most that size, with `fixed_mb + bytes_per_pixel x pixels`
    within `budget_mb`; its width is a multiple of 8 (of 1 below 64 pixels wide). None when none fits."""
    def fits(w: int, h: int) -> bool:
        return fixed_mb + bytes_per_pixel * w * h / MIB <= budget_mb

    if fits(width, height):
        return width, height
    if budget_mb <= fixed_mb:
        return None
    scale = math.sqrt((budget_mb - fixed_mb) * MIB / bytes_per_pixel / (width * height))
    step = 8 if width >= 64 else 1
    w = math.floor(width * scale / step) * step
    while w > 0:
        h = w * height // width
        if h >= 1 and fits(w, h):
            return w, h
        w -= step
    return None


def check(model: MemoryModel, scan: PackageScan, width: int, height: int, total_mb: float, used_mb: int | None,
          own_mb: int, free_mb: int | None = None) -> Check:
    """The job of `scan` at `width` x `height` against the GPU's memory. `free_mb` is nvidia-smi's `memory.free`, which
    already leaves out the driver's reserved memory (ruling R9); without it, free is the total less `used_mb` (or
    `assumedInUseMB`, at most the total), never below 0. `own_mb` is the renderer's own share of `used_mb`."""
    used = min(model.assumed_in_use_mb, total_mb) if used_mb is None else used_mb  # a card smaller than the figure
    free = max(0, (total_mb - used if free_mb is None else free_mb) // model.free_round_mb * model.free_round_mb)
    budget = free - model.reserve(total_mb)
    bytes_per_pixel = sum(model.film_bpp[kind] for kind in scan.outputs)
    film = bytes_per_pixel * width * height / MIB
    geometry = scan.triangles * model.build_triangle_factor * model.bytes_per_triangle / MIB
    fixed = model.base_mb + geometry + scan.sky_bytes / MIB
    plan = texture_plan(scan.textures, (budget - fixed - film) * MIB, model.texture_floor_px)
    floor = _floor_bytes(scan.textures, model.texture_floor_px)
    if plan is None:
        textures = floor
    else:
        textures = sum(texture.bytes_at(plan.halved(texture.index)) for texture in scan.textures)
    predicted = fixed + film + textures / MIB
    fits = None
    if plan is None:
        fits = largest_fitting(width, height, fixed + floor / MIB, bytes_per_pixel, budget)
    return Check(plan, predicted + model.reserve(total_mb), predicted, free, max(0, used - own_mb), fits)


def stop_within_s(tunables: dict, package_mb: float, width: int, height: int, texture_bytes: float) -> float:
    """How long a stop asked while this job loads and starts may take (design section 5.6); no margin: the client
    applies it."""
    client = tunables["client"]
    return (client["startStopBase_s"] + client["startStopPerMB_s"] * package_mb
            + client["startStopPerMP_s"] * width * height / 1e6
            + client["startStopPerTextureGB_s"] * texture_bytes / (1 << 30))
