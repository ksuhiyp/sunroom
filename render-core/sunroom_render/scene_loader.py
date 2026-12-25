# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Builds a LuxCore scene from a scene-contract package (docs/scene-contract.md sections 5 to 8).

Geometry comes from the `.glb`, handed to LuxCore in memory (`Scene.DefineMesh`, one mesh per primitive: no mesh files;
LuxCore reading a PLY file per primitive took 45 s for a large hotel, `DefineMesh` 3 s). Materials come from
`materials.material_props`, and camera, sun, sky, point lights, mesh lights and ceiling lights from the `SH3D_render`
JSON (a mesh light is the material of the primitives it covers made to emit; a ceiling light is a sphere light as SunFlow's
is, `lights.ceiling`, or, in a package of renderer 0.2.0, a mesh of its own built from its polygon, `lights.area`). A lamp
that is on also glows, for the camera only (`_add_lamps`, `lamps.glow`), its point light lighting the room as before. The
`.glb`'s own lights and camera are ignored. Textures and the sky texture's map (`sky.<ext>`) are
the only files written, under `<work>/lux/`, and LuxCore opens them by absolute path through OpenImageIO, which reads
non-ASCII paths on Windows (ruling R13's working-directory switch, needed only for LuxCore's narrow `fopen` of PLY
files, is gone). Building needs no GPU and no `pyluxcore.Init`.
"""
import io
import math
import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace
from typing import NamedTuple
from pathlib import Path

import numpy as np
import pyluxcore
from PIL import Image

from sunroom_render import ground_tiles, lamps, lenses, mirror_view, polygons, sky_factors, vram_check
from sunroom_render.config import Config
from sunroom_render.contract import Package
from sunroom_render.glb import Gltf, Primitive, area
from sunroom_render.materials import (GLASS_IDS, ONE_SIDED_COAT_TYPES, STOP_GLASS_ID, UNLIT_ID, WINDOW_GLASS_ID, bulb_props,
                                      camera_glow_props, decode_image, emission_props, material_props, stop_glass_props)

_DEFAULT_MATERIAL = "m_default"  # glTF default material (base colour white), for primitives without one
# How far behind its face the reversed copy of a double-sided unlit or coated primitive sits (`_add_reversed_copy`):
# `sceneLoader.reversedCopyOffset_m` of config/tunables.json, 1e-4. A tie-break, not a look: 0.1 mm is 26 float32 steps at
# 50 m from the origin and invisible in a photo of a home. Measured on the CPU, from 2 to 3 m: at 1 micron every pixel came
# out right; a coplanar copy was wrong for half the pixels in one scene and for the whole back face in another (the first
# object in the scene wins every tie).
# The uniform emission map that makes a lamp's glow two-sided (`materials.camera_glow_props`): a white image, written under
# `<work>/lux/` when a scene has lamps that glow (any size gives the same radiance, measured)
GLOW_MAP_FILE = "glow-both-sides.png"
GLOW_MAP_SIZE = (4, 2)
# The note when lamp planning raises (`_add_lamps`): the scene is built as `lamps.glow` 0 builds it, and says so
LAMP_PLANNING_FAILED = "lamps: planning failed ({error}); the lamps are drawn without their glow"
GROUND_COARSE_NOTE = ("ground: the scene is {width:.0f} x {depth:.0f} m, so the ground near it is cut in cells of {cell:g} m, "
                      "coarser than the {asked:g} m that geometry.groundTile_m asks (at most {cap} cells, to keep the load short)")


class LoadStopped(Exception):
    """`build_scene`'s `should_stop` answered yes: loading ends here, the partly built scene is dropped."""


@dataclass(frozen=True)
class SceneStats:
    """Frozen, notes a tuple: the SceneCache keeps them for every job that reuses the scene."""
    triangles: int
    point_lights: int
    sun: bool
    notes: tuple[str, ...]  # things the renderer could not honour; the engine reports them in `done.notes`
    unlit: bool = False  # a drawn primitive has an unlit material: the job reads the unlit layers from the film
    mesh_lights: int = 0  # `lights.mesh[]` entries that emit: they match geometry and are not black
    area_lights: int = 0  # `lights.area[]` entries that emit: the ceiling lights with an area that are not black
    # The sky picture (its encoded bytes) when the scene draws it by day, with the sky marker: the job reads the sky
    # layers from the film and paints the picture's own colour where the camera sees the sky (AC-12-3); else None
    sky_picture: bytes | None = None
    ceiling_lights: int = 0  # `lights.ceiling[]` entries that emit: SunFlow's ceiling spheres that are not black
    lamp_covers: int = 0  # lamp covers that glow for the camera (`_add_lamps`): their glass shows a glow
    lamp_bulbs: int = 0  # bulb-kind sources the camera sees as a bulb: a small glowing sphere or the mesh they sit on
    # The scene draws a sky picture by day and has glowing stop-glass: it carries the second sky marker, the stop-glass id
    # and the glow's light group (`_add_sky_behind_glass`), and the job reads their film outputs (BL-001)
    sky_behind_glass: bool = False
    # A drawn primitive's material is glass (`materials.GLASS_ID` or `WINDOW_GLASS_ID`): the job reads the glass layer from
    # the film (BL-157)
    glass: bool = False
    # A drawn primitive's material is a door's or window's glass (`materials.WINDOW_GLASS_ID`, Plan 9 spec section 3.2): the
    # images carry the window layer (engine.window_coverage). Implies `glass`
    window_glass: bool = False
    # Lines for renderer.log only, which `notes` would show the user in `done.notes` (GPU Photo's dialog): the sky's turbidity
    # note for the cited sun (`SKY_TURBIDITY_NOTE`, `_add_sky`). The engine writes them to each job's log, a reused scene's too
    log_notes: tuple[str, ...] = ()
    # An object is drawn with a mirror (`mirror_view.mirror_objects`): by day, with window glass, the job looks for the window
    # in the mirrors (`mirror_view.window_layer`; MT8, P2-10 Task 6c)
    mirror: bool = False


def build_scene(pkg: Package, work: Path, config: Config, should_stop: Callable[[], bool] = lambda: False,
                light_groups: bool = False, sky_light: str = "picture",
                texture_plan: vram_check.TexturePlan = vram_check.NOTHING_SHRUNK) -> tuple[pyluxcore.Scene, SceneStats]:
    """The LuxCore scene of `pkg`; its textures go under `<work>/lux/`. Raises nothing for a broken texture: the
    material keeps its base colour and a note says so.

    `light_groups` (tools only: `render --light-groups`, renderer 0.10.1, BL-115) gives each light its kind's light group
    (`_add_light_groups`), so that the film's RADIANCE_GROUP outputs read each kind's light apart. It only adds `id`
    properties: the scene is otherwise the one built without it, and without it no light and no material gets an id that
    renderer 0.10.0 did not give it.

    `sky_light` (tools only: `render --sky-light`, renderer 0.10.4, BL-165) is one of `SKY_LIGHTS`. "picture" is the
    contract's: a home whose sky is a picture is lit by the picture's `infinite` light. "physical" lights such a home by
    day with LuxCore's `sun` and `sky2`, as a home with a physical sky is (`_add_sky`), while the sky marker and the
    picture's bytes (`SceneStats.sky_picture`) stay, so the window view, the painted sky layers, is the picture's; at night,
    or when the picture cannot be read, it changes nothing. Like `light_groups`, the protocol cannot ask for it and the
    scene cache does not key on it: a CLI render builds one scene in one process. Another value raises ValueError.

    `texture_plan` (AC-22-1; `vram_check.texture_plan`) names the textures the renderer halves in its own copy under
    `lux/`, so that the job fits in GPU memory; each gets a line in `SceneStats.log_notes`. The package is not changed,
    the sky picture is never halved, and a texture the plan does not name is written byte for byte (AC-22-2).

    `should_stop()` is asked before each texture, between the steps of the lamps' planning and before each glow and bulb
    they define (`_add_lamps`), before each primitive and before the scene is parsed; when it answers yes the build ends
    with `LoadStopped` (a stop asked while a big home loads is then seen within one texture or one primitive, not at the
    end). LuxCore's `Parse` of the whole scene cannot be interrupted, nor can one step of the lamps' planning.
    """
    if sky_light not in SKY_LIGHTS:
        raise ValueError(f"sky_light must be one of {', '.join(SKY_LIGHTS)}, not {sky_light!r}")
    lux = Path(work).absolute() / "lux"
    lux.mkdir(parents=True, exist_ok=True)
    notes: list[str] = []
    log_notes: list[str] = []
    props = pyluxcore.Properties()
    scene = pyluxcore.Scene()

    texture_files, texture_peaks = _write_textures(pkg.gltf, lux, notes, should_stop, texture_plan,
                                                   config.tunables["memory"]["textureBytesPerTexel"], log_notes)
    mesh_lights, emitters = _add_mesh_lights(props, pkg.gltf, pkg.render["lights"]["mesh"], texture_files, texture_peaks,
                                             config.tunables, notes)
    drawn = _add_lamps(scene, props, pkg, lux, texture_files, texture_peaks, config.tunables, emitters, notes, should_stop)
    triangles, unlit, glass, window_glass = _add_geometry(scene, props, pkg.gltf, texture_files, texture_peaks,
                                                          config.tunables, should_stop, emitters, drawn.remainders,
                                                          _ground_nodes(pkg), notes)
    sun, sky_picture = _add_sky(props, pkg.render["environment"], pkg.gltf, lux, config.tunables, notes, sky_light,
                                log_notes)
    sky_behind_glass = sky_picture is not None and bool(drawn.stop_glass)
    if sky_behind_glass:
        _add_sky_behind_glass(props, drawn.stop_glass, drawn.glows)
    point_lights = _add_point_lights(props, pkg.render["lights"]["point"], config.tunables)
    ceiling_lights = _add_ceiling_lights(props, pkg.render["lights"].get("ceiling", []), config.tunables, notes)
    area_lights = _add_area_lights(scene, props, pkg.render["lights"]["area"], config.tunables, notes)
    if light_groups:
        _add_light_groups(props, emitters.values(), drawn.glows)

    if should_stop():
        raise LoadStopped
    mirror = mirror_view.mirror_objects(props)
    scene.Parse(props)
    apply_camera(scene, pkg.render)
    return scene, SceneStats(triangles, point_lights, sun, tuple(notes), unlit, mesh_lights, area_lights, sky_picture,
                             ceiling_lights, drawn.covers, drawn.bulbs, sky_behind_glass, glass, window_glass,
                             tuple(log_notes), mirror)


def _set(props: pyluxcore.Properties, values: dict[str, object]) -> None:
    for name, value in values.items():
        props.Set(pyluxcore.Property(name, value))


def _write_textures(gltf: Gltf, lux: Path, notes: list[str], should_stop: Callable[[], bool],
                    plan: vram_check.TexturePlan, bytes_per_texel: dict[str, float], log_notes: list[str]
                    ) -> tuple[dict[int, Path], dict[int, tuple[float, float, float]]]:
    """Image files by glTF *texture* index (R9), and each one's brightest texel per channel (`materials.texel_peak`,
    for a shiny material's compensation, R22: taken while the full image is decoded here anyway). A texture whose image
    cannot be decoded in full (`materials.decode_image`) is left out. One `plan` names is written halved, as a PNG, with a
    line in `log_notes`; any other as the package holds it. `should_stop()` is asked before each texture
    (`LoadStopped`)."""
    files: dict[int, Path] = {}
    peaks: dict[int, tuple[float, float, float]] = {}
    for index, texture in enumerate(gltf.json.get("textures", [])):
        if should_stop():
            raise LoadStopped
        source = texture.get("source")
        data = gltf.images[source] if isinstance(source, int) and 0 <= source < len(gltf.images) else b""
        decoded = decode_image(data)
        if decoded is None:
            notes.append(f"texture {index} unreadable")
            continue
        halvings = plan.halved(index)
        if halvings:
            described = gltf.json.get("images", [])
            name = (described[source].get("name") if source < len(described) else None) or f"image {source}"
            files[index] = lux / f"texture_{index}.png"
            (width, height), (new_width, new_height), per_texel = _write_halved(data, files[index], halvings,
                                                                                bytes_per_texel)
            saved = (width * height - new_width * new_height) * per_texel / vram_check.MIB
            log_notes.append(f"texture {index} ({name}): {width}x{height} -> {new_width}x{new_height}, {saved:.1f} MB saved")
        else:
            files[index] = lux / f"texture_{index}{decoded[0]}"
            files[index].write_bytes(data)
        peaks[index] = decoded[1]
    return files, peaks


def _write_halved(data: bytes, file: Path, halvings: int, bytes_per_texel: dict[str, float]
                  ) -> tuple[tuple[int, int], tuple[int, int], float]:
    """Write the image `data` to `file` as a PNG, each side divided by 2 ** `halvings` (area average, rounded up); return
    its size before and after, and the bytes a texel the memory check counts for it. A 16-bit grey image stays 16-bit; a
    16-bit colour one is 8-bit, as Pillow decodes it."""
    with Image.open(io.BytesIO(data)) as image:
        per_texel = vram_check.texel_bytes(image, data, bytes_per_texel)
        image.load()
        factor = 2 ** halvings
        if image.mode.startswith("I"):  # `reduce` takes `I`, not `I;16`
            smaller = image.convert("I").reduce(factor).convert("I;16")
        else:
            mode = _averaging_mode(image)
            averaged = image if mode == image.mode else image.convert(mode)
            # each band by itself: `reduce` on RGBA or LA premultiplies, which loses the colour under a low alpha, and an
            # opaque material (G4: a wall, a floor) shows that colour
            smaller = Image.merge(mode, [band.reduce(factor) for band in averaged.split()])
            # a tRNS key is in the alpha channel now; a CMYK profile is invalid in the RGB copy (ruling R20)
            dropped = ("transparency", "icc_profile") if image.mode == "CMYK" else ("transparency",)
            smaller.info = {key: value for key, value in image.info.items() if key not in dropped}
        smaller.save(file, "PNG")
        return image.size, smaller.size, per_texel


def _averaging_mode(image: Image.Image) -> str:
    """The mode `image`'s texels can be averaged in and saved as PNG from: a palette's indices and a bit image cannot be
    averaged, a tRNS key would not survive it (it becomes an alpha channel), and PNG holds no CMYK."""
    grey = image.mode in ("1", "L", "LA")
    if image.mode in ("LA", "RGBA") or "transparency" in image.info:
        return "LA" if grey else "RGBA"
    return "L" if grey else "RGB"


def _image_suffix(data: bytes) -> str | None:
    """File suffix for an image Pillow decodes in full, else None."""
    try:
        with Image.open(io.BytesIO(data)) as image:
            image.load()  # opening reads the header only; a truncated image fails here
            return ".jpg" if image.format == "JPEG" else f".{image.format.lower()}"
    except MemoryError:
        raise  # the host's memory, not an unreadable image: the job ends `out-of-memory`
    except Exception:  # whatever the decoder raises (OSError, SyntaxError, ValueError, ...) means unreadable
        return None


def _add_geometry(scene: pyluxcore.Scene, props: pyluxcore.Properties, gltf: Gltf, texture_files: dict[int, Path],
                  texture_peaks: dict[int, tuple[float, float, float]], tunables: dict, should_stop: Callable[[], bool],
                  emitters: dict[int, str], remainders: dict[int, np.ndarray],
                  ground_nodes: frozenset[int] = frozenset(), notes: list[str] | None = None) -> tuple[int, bool, bool, bool]:
    """Meshes `s<i>` (defined on `scene` now), objects `o<i>` for primitive i and materials `m<j>` for glTF material j
    (declared in `props`, for the caller to parse); returns (triangles, whether a drawn primitive is unlit, whether one
    is glass, whether one is a door's or window's glass). A primitive in `emitters` (primitive index -> material name, declared by `_add_mesh_lights`) uses that material, its
    own, instead of `m<j>`. A primitive in `remainders` (primitive index -> triangles, from `_add_lamps`) is drawn with
    those triangles only, none when there are none: `_add_lamps` drew the rest, the ones that glow. A double-sided unlit
    primitive, or one of a material LuxCore shades on its front face only (`materials.ONE_SIDED_COAT_TYPES`: glossy2, a
    coat, unless it has transparency), also gets a reversed copy, `s<i>r` and `o<i>r` (`_add_reversed_copy`), an emitter never does; the triangles
    counted are the package's, copies left out. A primitive of a node in `ground_nodes` is drawn cut into tiles near the
    scene (`_tile_ground`, renderer 0.10.3) and lowered by `_lower_ground` (renderer 0.10.2): the only primitives whose
    geometry is not the package's; a note goes in `notes` when a scene so big that the tiling would cost too much
    has its ground cut coarser than `geometry.groundTile_m` asks (`_tile_ground`).

    UVs go in as glTF has them, v unflipped: LuxCore's image maps put t = 0 at the top row of the image file, as glTF's
    v = 0 is (measured: the quadrant texture of test_texture_is_upright lands upright only this way; a `1 - v` turned
    it upside down). `DefineMesh` takes lists of tuples only: a NumPy array raises "Wrong data type".
    """
    materials = gltf.json.get("materials", [])
    defined: set[str] = set()
    unlit_materials: set[str] = set()
    coated_materials: set[str] = set()  # materials whose LuxCore type shades its coat on the front face only
    glass_materials: set[str] = set()
    window_materials: set[str] = set()
    triangles = 0
    unlit = glass = window_glass = False
    tiles = _tile_ground(gltf, ground_nodes, tunables["geometry"]["groundTile_m"], should_stop,
                         [] if notes is None else notes)
    for index, prim in enumerate(gltf.primitives):
        if should_stop():
            raise LoadStopped
        if len(prim.indices) == 0:
            continue
        triangles += len(prim.indices)
        if prim.node in ground_nodes:
            prim = _lower_ground(tiles.get(index, prim), tunables["geometry"]["groundGap_m"])
        if index in remainders:  # a lamp's glowing triangles are drawn apart (`_add_lamps`); the package is not changed
            prim = replace(prim, indices=remainders[index])
            if len(prim.indices) == 0:
                continue
        material = emitters.get(index)
        if material is None:
            material = _DEFAULT_MATERIAL if prim.material is None else f"m{prim.material}"
            if material not in defined:
                mat = {} if prim.material is None else materials[prim.material]
                values = material_props(material, mat, texture_files, tunables, texture_peaks)
                _set(props, values)
                defined.add(material)
                if values.get(f"scene.materials.{material}.id") == UNLIT_ID:
                    unlit_materials.add(material)
                elif (values.get(f"scene.materials.{material}.type") in ONE_SIDED_COAT_TYPES
                      and f"scene.materials.{material}.transparency" not in values):
                    coated_materials.add(material)  # not one with transparency: its copy would be a second layer (below)
                elif values.get(f"scene.materials.{material}.id") in GLASS_IDS:
                    glass_materials.add(material)
                    if values[f"scene.materials.{material}.id"] == WINDOW_GLASS_ID:
                        window_materials.add(material)
        scene.DefineMesh(f"s{index}", _rows(prim.positions), _rows(prim.indices),
                         None if prim.normals is None else _rows(prim.normals),
                         None if prim.uvs is None else _rows(prim.uvs), None, None)
        _set(props, {f"scene.objects.o{index}.shape": f"s{index}", f"scene.objects.o{index}.material": material})
        glass |= material in glass_materials
        window_glass |= material in window_materials
        unlit |= material in unlit_materials
        two_faced = material in unlit_materials or material in coated_materials
        if two_faced and materials[prim.material].get("doubleSided", False):
            _add_reversed_copy(scene, props, index, prim, material, tunables)
    return triangles, unlit, glass, window_glass


def _ground_nodes(pkg: Package) -> frozenset[int]:
    """The glTF nodes that are the ground (contract G3): every node marked `extras.sh3d.type = "ground"`, as the exporter
    marks it, and the node `environment.ground.node` names (a package that has either one)."""
    nodes = {index for index, node in enumerate(pkg.gltf.json.get("nodes", []))
             if node.get("extras", {}).get("sh3d", {}).get("type") == "ground"}
    named = pkg.render.get("environment", {}).get("ground", {}).get("node")
    if isinstance(named, int):
        nodes.add(named)
    return frozenset(nodes)


def _tile_ground(gltf: Gltf, ground_nodes: frozenset[int], tile_m: float, should_stop: Callable[[], bool],
                 notes: list[str]) -> dict[int, Primitive]:
    """The ground's primitives (primitive index -> primitive) cut into tiles by `ground_tiles.tile_ground`, the cell
    `tile_m` / 2, over the box of everything that is not the ground: no edge of a ground triangle within the scene is longer
    than `tile_m`. Empty when `tile_m` is 0 or less (the setting is off: the ground as the package has it), when there is no
    ground, or when nothing else is in the scene.

    The contract's ground is a square of 1E5 m, and the GPU's float32 triangle test on one that size is coarse by about 12 mm
    (a hit's error is about the operand's size, the edge plus the ray's length, times 2^-23), more than the 1 mm it lies
    under the floor (G3): a ray at the floor can hit it, and the floor's `ALBEDO` and bounced light came out wrong (BL-115,
    Plan 9 Task 4). Small triangles there keep the error far under that millimetre (`geometry.groundTile_m`,
    `docs/decisions.md`, 9 Dec 2026); the ground's top and outline are the package's.

    A scene so big that the grid would pass `ground_tiles.MAX_NEAR_CELLS` cells gets bigger cells (the cost of the
    tiling is quadratic in the box), and a note says so. `should_stop()` is asked for every face; yes ends the load with
    `LoadStopped`."""
    if tile_m <= 0 or not ground_nodes:
        return {}
    ground = {index: prim for index, prim in enumerate(gltf.primitives) if prim.node in ground_nodes and len(prim.indices)}
    box = ground_tiles.scene_box(gltf.primitives, ground_nodes)
    if not ground or box is None:
        return {}

    def check() -> None:
        if should_stop():
            raise LoadStopped

    tiles, cell = ground_tiles.tile_ground(ground, box, tile_m, check)
    if cell > tile_m / 2:
        width, depth = box[1] - box[0]
        notes.append(GROUND_COARSE_NOTE.format(width=width, depth=depth, cell=cell, asked=tile_m / 2,
                                               cap=ground_tiles.MAX_NEAR_CELLS))
    return tiles


def _lower_ground(prim: Primitive, gap_m: float) -> Primitive:
    """`prim` (the ground) moved down along Z of frame C so that its highest vertex is at -`gap_m`, nothing else changed.
    One already at or below that is returned as it is, as is one with no vertex.

    `geometry.groundGap_m` is where the ground's top goes: 1 mm, the contract's (G3), so that this changes nothing, since
    renderer 0.10.3 (the ground is tiled, `_tile_ground`). Renderer 0.10.2 drew it 3 cm down, because the float32 triangle
    test on a ground of 1E5 m cannot tell a hit on the floor from one on a ground 1 mm under it; that moved the seal under
    some homes' floors away (the bedroom came out 1.7 stops brighter by day, `docs/phase2-log.md`, Plan 9 Task 4a). The key
    and this code stay for a fallback; the package, which the exporter writes, is not changed."""
    if len(prim.positions) == 0:
        return prim
    top = float(prim.positions[:, 2].max())
    if top <= -gap_m:
        return prim
    positions = prim.positions.copy()
    positions[:, 2] = (prim.positions[:, 2].astype(np.float64) - (top + gap_m)).astype(np.float32)
    return replace(prim, positions=positions)


def _add_mesh_lights(props: pyluxcore.Properties, gltf: Gltf, lights: list[dict], texture_files: dict[int, Path],
                     texture_peaks: dict[int, tuple[float, float, float]], tunables: dict,
                     notes: list[str]) -> tuple[int, dict[int, str]]:
    """Makes the primitives of each `lights.mesh[]` entry emit (contract section 8); returns (the entries that emit,
    primitive index -> the material name `e<entry>_<primitive>` that `_add_geometry` must give it).

    An entry covers the primitives with its glTF `node` and `material` together. Each gets its own material: the entry's
    glTF material mapped as usual, plus `emission_props` with the entry's colour and `power_W` x the primitive's area /
    the area of all of them. One material per primitive because LuxCore spreads `emission.power` over the one mesh an
    object is, so a lamp of several primitives would otherwise emit that power once for each. The areas are summed here,
    from the geometry, so the watts of the primitives add up to the entry's whatever the float rounding of the export.
    A primitive of no area is no emitter. An entry that matches no geometry adds a note, and a black one is skipped, as a
    black point light is. `visibleToCamera` false makes the objects `camerainvisible`: seen by no camera ray, lit and
    lighting as ever.

    LuxCore emits from the front side of a surface only, as the exporter counted the area (one-sided, as SunFlow does), and
    a reversed copy is made for unlit and coated materials, never for an emitter: so a light-source material that is
    `doubleSided` emits from its front face alone, and the watts are not doubled. An unlit material that is also a light
    is an emitter only: the unlit id and gain would dim it to 1e-4 and hand its pixels to the film's unlit layers.
    """
    efficacy = float(tunables["lightUnits"]["luminousEfficacy_lm_per_W"])
    materials = gltf.json.get("materials", [])
    covered: dict[tuple[int, int | None], list[int]] = {}
    for index, prim in enumerate(gltf.primitives):
        if len(prim.indices):  # one without triangles is not drawn (`_add_geometry`)
            covered.setdefault((prim.node, prim.material), []).append(index)
    emitters: dict[int, str] = {}
    count = 0
    for number, light in enumerate(lights):
        members = covered.get((light["node"], light["material"]), [])
        areas = {index: area(gltf.primitives[index]) for index in members}
        total = sum(areas.values())
        if total <= 0:
            notes.append(f"mesh light {light['objectId']} has no geometry")
            continue
        if max(light["color"]) <= 0:
            continue
        for index, size in areas.items():
            if size <= 0:
                continue
            name = emitters[index] = f"e{number}_{index}"
            values = material_props(name, materials[light["material"]], texture_files, tunables, texture_peaks)
            for key in ("id", "emission.gain"):
                values.pop(f"scene.materials.{name}.{key}", None)
            values |= emission_props(name, light["color"], float(light["power_W"]) * size / total, efficacy)
            _set(props, values)
            if not light["visibleToCamera"]:
                _set(props, {f"scene.objects.o{index}.camerainvisible": True})
        count += 1
    return count, emitters


class _Lamps(NamedTuple):
    covers: int  # the covers that glow
    bulbs: int  # the bulb-kind sources shown as a bulb
    remainders: dict[int, np.ndarray]  # primitive -> the triangles `_add_geometry` still draws of it: the rest glow
    # The materials drawn as stop-glass (a cover's glass, a glass bulb mesh, a sphere bulb `b<k>`) and the materials that
    # glow (those and an opaque bulb mesh's): what `_add_sky_behind_glass` marks when the scene draws a sky picture by day
    stop_glass: tuple[str, ...] = ()
    glows: tuple[str, ...] = ()


def _add_lamps(scene: pyluxcore.Scene, props: pyluxcore.Properties, pkg: Package, lux: Path,
               texture_files: dict[int, Path], texture_peaks: dict[int, tuple[float, float, float]], tunables: dict,
               mesh_lights: dict[int, str], notes: list[str], should_stop: Callable[[], bool]) -> _Lamps:
    """Lamps that are on glow for the camera (AC-11-4; Plan 4 spec section 12, "keep-archglow"). Every `lights.point[]`
    entry stays the sphere light it was (`_add_point_lights`), so the room's light, shadows and reflections are renderer
    0.4.0's; what is added here lights nothing and is seen by the camera only.

    From `lamps.plan_lamps` and `lamps.plan_glows`: the glowing triangles of each glowing primitive (the glass a cover's
    light leaves through, or a mesh a bulb-kind source sits on) become mesh, object and material `g<primitive>`, plus
    `camera_glow_props`: the glow's watts and colour, hidden from every bounced ray, never sampled as a light, and emitted
    from both sides (through the white emission map `lux/GLOW_MAP_FILE`, written here). A glowing mesh drawn as glass by
    `material_props`, a cover's glass or a glass bulb mesh a bulb-kind source sits on, becomes **stop-glass**
    (`materials.stop_glass_props`, Plan 6 spec section 6.1): glass at IOR 1 that stops every camera ray on either side, so the
    glow shows at its planned radiance on every sample (the side only matters for f), with the material's `kt` and
    `transparency.shadow` what a shadow ray passed before: `kt` x `Glow.shadow_factor` for archglass (f, from
    `lamps.shadow_factor`: LuxCore takes archglass's side, and so what it lets through, from the shading normal; 1 for a bulb
    mesh, the source sitting on the glass), black for `glass` (a volume glass blocks a shadow ray, so it still does). The
    triangles keep the package's winding, vertex normals and UVs (`_glow_mesh`), which f is worked out on, so a shadow ray
    meets the glass as renderer 0.6.0's did. A ray that is neither the camera's nor a shadow ray does not: stop-glass has
    no reflection, and each crossing spends two specular path vertices that archglass's pass-through did not (contract
    section 8, "Mirrors and the glass's own reflection"). An opaque mesh a bulb-kind source sits on is drawn with the
    primitive's own material (`material_props`, as `_add_geometry` draws it) plus the glow, as in 0.6.0: it keeps what it
    lets through (Plan 6 Task 2). A glow that is `inner` (`lamps._inner_glows`: the camera sees it only through another
    glowing glass of its lamp) is let be seen after a specular bounce, `visibility.indirect.specular.enable` true after
    `camera_glow_props` set it false (diffuse and glossy stay false: Plan 6 spec section 6.3). The rest of the primitive is
    drawn as before (`remainders`). A bulb-kind source with a sphere bulb (`bulb_radius_m`) gets mesh, object and material
    `b<k>` (k its index in `lights.point`): a `lamps.icosphere` of that radius at its position, of `materials.bulb_props`
    (stop-glass that passes every ray but the camera's). A primitive that is a mesh light (`mesh_lights`) is left to it,
    with a note. `lamps.glow` 0 adds nothing and plans nothing: renderer 0.4.0's lamps. Returns the covers that glow, the
    bulb-kind sources shown as a bulb, the remainders, and the names of the materials drawn as stop-glass and of those that
    glow. Nothing is added here for the sky behind glowing glass: `build_scene` hands those names to
    `_add_sky_behind_glass` only when the scene draws a sky picture by day (BL-001), so the scene is renderer 0.7.0's
    otherwise.

    `should_stop()` is asked before `plan_lamps`, after it, after `plan_glows` and before each glow and each sphere bulb
    defined; on yes this raises `LoadStopped` (AC-07-1: one planning step cannot be interrupted, so a stop that comes
    during it is seen when it returns, and nothing glowing is written before then). A planning step that raises anything
    else costs the lamps their glow, not the render (AC-11-4): `LAMP_PLANNING_FAILED` goes in `notes` and the result is
    that of `lamps.glow` 0, `_Lamps(0, 0, {})`, returned before the glow map is written. Only the planning is
    guarded (the two calls and the stop check between them): an error while the glows are defined is a bug that must be
    seen, and a `LoadStopped` or a `MemoryError` is never a planning error."""
    settings = tunables["lamps"]
    if not settings["glow"]:
        return _Lamps(0, 0, {})
    lights = pkg.render["lights"].get("point", [])
    materials = pkg.gltf.json.get("materials", [])
    if should_stop():
        raise LoadStopped
    try:
        plans, covers = lamps.plan_lamps(pkg, tunables)
        if should_stop():
            raise LoadStopped
        planned = lamps.plan_glows(pkg, plans, covers, tunables)
    except (LoadStopped, MemoryError):  # a host out of memory ends the job, it does not cost the glow
        raise
    except Exception as error:
        notes.append(LAMP_PLANNING_FAILED.format(error=f"{type(error).__name__}: {error}"))
        return _Lamps(0, 0, {})
    if should_stop():
        raise LoadStopped
    efficacy = float(tunables["lightUnits"]["luminousEfficacy_lm_per_W"])
    glows = []
    for glow in planned:
        if glow.primitive in mesh_lights:
            notes.append(f"lamp primitive {glow.primitive} is a mesh light: it glows as the mesh light only")
        else:
            glows.append(glow)
    spheres = [plan for plan in plans if plan.kind == lamps.BULB and not plan.off and plan.bulb_radius_m is not None]
    both_sides = lux / GLOW_MAP_FILE
    if glows or spheres:
        Image.new("RGB", GLOW_MAP_SIZE, (255, 255, 255)).save(both_sides)
    covers_shown: set[tuple[int, ...]] = set()
    bulbs_shown: set[int] = set()
    remainders: dict[int, np.ndarray] = {}
    stop_glass: list[str] = []
    glowing: list[str] = []
    for glow in glows:
        if should_stop():
            raise LoadStopped
        prim = pkg.gltf.primitives[glow.primitive]
        name = f"g{glow.primitive}"
        values = material_props(name, {} if prim.material is None else materials[prim.material], texture_files, tunables,
                                texture_peaks)
        for key in ("id", "emission.gain"):  # an unlit material that glows is an emitter only, as a mesh light is
            values.pop(f"scene.materials.{name}.{key}", None)
        glass = values.get(f"scene.materials.{name}.type")
        # Glass becomes stop-glass: stops the camera, passes shadow rays as before (an opaque bulb mesh keeps its material).
        if glass in ("archglass", "glass"):
            kt = values[f"scene.materials.{name}.kt"]
            shadow = [c * glow.shadow_factor for c in kt] if glass == "archglass" else [0.0, 0.0, 0.0]
            values |= stop_glass_props(name, kt, shadow)
            stop_glass.append(name)
        glowing.append(name)
        positions, indices, normals, uvs = _glow_mesh(prim, glow.triangles)
        scene.DefineMesh(name, _rows(positions), _rows(indices), None if normals is None else _rows(normals),
                         None if uvs is None else _rows(uvs), None, None)
        values |= camera_glow_props(name, list(glow.colour), glow.power_W, efficacy, both_sides, settings["glowEmission"])
        if glow.inner:  # seen through another glow of its lamp: a camera ray that has crossed that glass may see it
            values[f"scene.materials.{name}.visibility.indirect.specular.enable"] = True
        _set(props, values | {f"scene.objects.{name}.shape": name, f"scene.objects.{name}.material": name})
        remainders[glow.primitive] = np.delete(prim.indices, glow.triangles, axis=0)
        if glow.bulb:
            bulbs_shown.update(glow.sources)
        else:
            covers_shown.add(glow.sources)
    for plan in spheres:
        if should_stop():
            raise LoadStopped
        light = lights[plan.index]
        positions, indices = lamps.icosphere(light["position"], plan.bulb_radius_m, settings["bulbSubdivisions"])
        name = f"b{plan.index}"
        scene.DefineMesh(name, _rows(positions), _rows(indices), None, None, None, None)
        _set(props, bulb_props(name, light["color"], float(light["power_W"]), efficacy, both_sides,
                               settings["glowEmission"])
             | {f"scene.objects.{name}.shape": name, f"scene.objects.{name}.material": name})
        bulbs_shown.add(plan.index)
        stop_glass.append(name)
        glowing.append(name)
    return _Lamps(len(covers_shown), len(bulbs_shown), remainders, tuple(stop_glass), tuple(glowing))


def _glow_mesh(prim: Primitive, triangles: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray | None, np.ndarray | None]:
    """(positions, indices, normals, uvs) of the glowing triangles `triangles` of `prim`: the package's own, winding,
    vertex normals and UVs unchanged (the vertex arrays whole, the triangles picked out), so archglass's side, which
    LuxCore takes from the shading normal, is renderer 0.4.0's for every one of them."""
    return prim.positions, prim.indices[triangles], prim.normals, prim.uvs


def _add_reversed_copy(scene: pyluxcore.Scene, props: pyluxcore.Properties, index: int, prim: Primitive,
                       material: str, tunables: dict) -> None:
    """Mesh `s<index>r` and object `o<index>r`: primitive `index` turned inside out (winding and normals reversed), with
    the same material, for a double-sided primitive of an unlit material or of one LuxCore shades on its front face only
    (`materials.ONE_SIDED_COAT_TYPES`). glTF 2.0's `doubleSided` says both faces are rendered, and the exporter writes it
    for a duplicate it removed (docs/scene-contract.md G6, :94; "Both faces", :217).

    LuxCore emits light from the front side of a surface only (measured: an unlit panel is black seen from behind), and
    its glossy2 puts the coat on the front side only: from behind it is the diffuse base alone, black for a base of 0
    (measured: a panel of base 0 and roughness 0.3 reads 0.45 from the front and 0 from the back under a white sky; MT1,
    P2-10 Task 6b, renderer 0.12.0). So one face would show its colour or its coat and the other would not; the copy shows
    the other face.

    Not copied: a matte material, which LuxCore lights alike on both faces (0.402 from the front, 0.405 from the back, base
    0.5, same sky), and a mirror, which reflects alike too; glass, a thin pane (archglass) or a closed solid (glass) whose
    two sides LuxCore treats as the faces of one body, so a second surface would be a second pane; and a coated material
    with `transparency` (an alpha-blended one): LuxCore applies transparency at each surface a ray meets, so the copy would
    be a second layer in front of the front face, (1 - a)^2 of what is behind it instead of 1 - a (measured at alpha 0.5:
    0.447 against 0.659). Such a material keeps the front it had, and its back face stays without the coat.

    The copy sits `sceneLoader.reversedCopyOffset_m` behind the face, on the far side from the camera that sees the face: two
    coplanar faces tie in the ray tracer, and the wrong one can win every pixel (the comment above has the measurements).
    The copy is moved along its own normal (the face's reversed), so from the face's side the face is hit first and from the
    other side the copy is. Vertex normals are the primitive's, or the area-weighted face normals when it has none."""
    normals = _vertex_normals(prim) if prim.normals is None else prim.normals
    offset_m = tunables["sceneLoader"]["reversedCopyOffset_m"]
    positions = prim.positions - np.float32(offset_m) * normals  # along the copy's own normal, -normals
    scene.DefineMesh(f"s{index}r", _rows(positions), _rows(prim.indices[:, [0, 2, 1]]),
                     None if prim.normals is None else _rows(-prim.normals),
                     None if prim.uvs is None else _rows(prim.uvs), None, None)
    _set(props, {f"scene.objects.o{index}r.shape": f"s{index}r", f"scene.objects.o{index}r.material": material})


def _vertex_normals(prim: Primitive) -> np.ndarray:
    """Unit vertex normals (float32) for a primitive that has none: the normals of the faces around each vertex, summed
    with each weighted by its area (the cross product's length)."""
    corners = prim.positions[prim.indices].astype(np.float64)  # (faces, 3 corners, 3 coordinates)
    faces = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    sums = np.zeros((len(prim.positions), 3))
    for corner in range(3):
        np.add.at(sums, prim.indices[:, corner], faces)
    length = np.linalg.norm(sums, axis=1, keepdims=True)
    return np.divide(sums, length, out=np.zeros_like(sums), where=length > 0).astype(np.float32)


def _rows(array) -> list[tuple]:
    """The rows of a 2-D array as a list of tuples of Python numbers, the only form `DefineMesh` accepts."""
    return list(map(tuple, array.tolist()))


def apply_camera(scene: pyluxcore.Scene, render: dict) -> None:
    """Sets the camera of `scene` from `render["camera"]` and `render["image"]`, replacing the one it has: a scene built
    before can be shown from another view, or through another lens, without being built again.

    The camera is the package's lens as LuxCore draws it (`lenses.camera_props`): the perspective camera for the Default
    lens, the Fisheye (drawn as the Default lens) and Depth of field (a thin lens), the environment camera for Spherical.
    A kept scene takes each job's lens whole: LuxCore builds the camera anew from the properties of each `Parse`, and
    every lens setting is in them (the lens radius is set, to 0 when the lens has none), so nothing of the previous
    job's blur or projection is left behind (Plan 7 review focus 1, tested in test_scene_loader.py)."""
    props = pyluxcore.Properties()
    _set(props, {f"scene.camera.{name}": value
                 for name, value in lenses.camera_props(render["camera"], render["image"]).items()})
    scene.Parse(props)


def _add_sky(props: pyluxcore.Properties, environment: dict, gltf: Gltf, lux: Path, tunables: dict,
             notes: list[str], sky_light: str = "picture",
             log_notes: list[str] | None = None) -> tuple[bool, bytes | None]:
    """LuxCore `sun` and `sky2`, or the sky texture, from `environment`; returns whether the sun is on, and the sky
    picture's bytes when the scene draws it by day (SceneStats.sky_picture), else None.

    The physical sky needs the sun's direction to orient it, so a scene without sun has no `sky2` (the contract has
    `sky.mode` "none" at night). The sky texture (G11) is an `infinite` light (`_add_sky_texture`) by day and at night,
    the sun kept with it when on; one that cannot be read is a note, and the physical sky is rendered instead.

    The sun flag, not its elevation, decides day or night (AC-12-3, TH-11: the exporter turns the sun off below TH-11). By
    day the sun's elevation, from its direction (`sky_factors.sun_elevation_deg`), sets the sky's light (design section
    6.5): the sky picture dims by k(e) x t(e) (`_add_sky_texture`), and `sky2` is left as the model it is above the horizon
    and fades below it by t(e), through LuxCore's `gain` property of the light, the one every light has, set only then.
    A picture or `sky2` whose sun is off has neither factor.

    With `sky_light` "physical" (tools only, `build_scene`) a sky picture's home is lit by day by the sun and `sky2`, as a
    physical home is, `sky2` fading by t(e) below the horizon; the picture's light is left out (`_add_sky_texture`), its
    marker and its bytes stay, and there is no turbidity note, as the elevation factors k(e) are not used. At night the
    picture's light is as it is without the flag.

    A day sky picture's elevation factors are for one turbidity (`SKY_TURBIDITY_NOTE`). When the package's is not the
    factors' and not the cited sun's either (`sky.sunTurbidity`, what the exporter writes since plugin 0.4.3) the note goes
    in `notes`; when it is the cited one, which every package of the plugin has, it goes in `log_notes` only: renderer.log
    keeps it, GPU Photo's dialog does not show it (Suhayb, 13 Dec 2026; renderer 0.11.1). `log_notes` None: dropped."""
    sun, sky = environment["sun"], environment["sky"]
    day = bool(sun["enabled"])
    by_physical_sky = day and sky_light == "physical"
    elevation = sky_factors.sun_elevation_deg(sun) if day else None
    if day:  # a table broken in config fails here, at load, not only when a sun below the horizon is evaluated
        for evaluate in (sky_factors.elevation_factor, sky_factors.twilight_factor):
            evaluate(-1.0, tunables)
    textured = sky["mode"] == "texture" and _add_sky_texture(props, sky["texture"], elevation, gltf, lux, tunables, notes,
                                                             picture_light=not by_physical_sky)
    if not day:
        return False, None
    picture_lit = textured and not by_physical_sky  # the picture's own light is the sky's light
    lights = {"sun": "sun"} if sky["mode"] == "none" or picture_lit else {"sun": "sun", "sky": "sky2"}
    for name, kind in lights.items():
        _set(props, {f"scene.lights.{name}.type": kind,
                     f"scene.lights.{name}.dir": [float(x) for x in sun["direction"]],
                     f"scene.lights.{name}.turbidity": float(sun["turbidity"])})
    if "sky" in lights and elevation < 0:  # the physical sky, a picture that could not be read included
        _set(props, {"scene.lights.sky.gain": [sky_factors.twilight_factor(elevation, tunables)] * 3})
    table_turbidity = tunables["sky"]["elevationFactorsTurbidity"]
    turbidity = float(sun["turbidity"])
    if picture_lit and turbidity != float(table_turbidity):  # k is for one turbidity; it still applies
        note = SKY_TURBIDITY_NOTE.format(table=table_turbidity, turbidity=turbidity)
        if not math.isclose(turbidity, float(tunables["sky"]["sunTurbidity"])):  # not the exporter's own value, read back
            notes.append(note)
        elif log_notes is not None:
            log_notes.append(note)
    return True, (gltf.images[sky["texture"]["image"]] if textured else None)


# What lights a day home whose sky is a picture (`build_scene(sky_light=)`, `render --sky-light`; tools only, BL-165): the
# picture's own `infinite` light, as the contract says, or LuxCore's `sun` and `sky2` behind the picture's marker
SKY_LIGHTS = ("picture", "physical")

# The note when a day package's sun turbidity is not the one the sky factors were measured at
# (`sky.elevationFactorsTurbidity`, the exporter's constant); the factors still apply. Only a sky picture takes k(e): the
# physical sky is the model itself.
SKY_TURBIDITY_NOTE = "sky: the elevation factors are for turbidity {table:g}; the package's is {turbidity:g}"


# LuxCore's `infinite` light reads the direction d of its own frame at u = atan2(d.y, d.x) / 2 pi (u 0 at +X, a quarter
# at +Y) and v = acos(d.z) / pi (the top row at +Z): measured on 2.10.1 with an image marked at its centre, its quarters
# and its top. SunFlow's `ibl` (PR:294-295: center -X, up +Y of Java 3D, which is +Z of C) shows the centre along -X and
# a quarter of the width along -Y, three quarters along +Y, the top row along +Z: the same image turned the other way
# round. The light-to-world matrix that mirrors Y, (x, y, z) -> (x, -y, z), maps one onto the other: -X stays at the
# centre, +Z at the top, and C's -Y becomes the light's +Y, a quarter of the width. It has to be a mirror: a rotation
# about Z keeps LuxCore's turn, and the image would read back to front (a quarter of its width along +Y). The matrix is
# symmetric, so the order LuxCore reads its 16 numbers in does not matter. test_AC_12_3_the_sky_image_faces_where_
# sunflow_puts_it pins it (the identity fails it).
SKY_TEXTURE_TRANSFORMATION = [1.0, 0.0, 0.0, 0.0,
                              0.0, -1.0, 0.0, 0.0,
                              0.0, 0.0, 1.0, 0.0,
                              0.0, 0.0, 0.0, 1.0]
SKY_TEXTURE_GAMMA = 2.2  # the map is an sRGB-encoded PNG
SKY_TEXTURE_LIGHT = "skytex"
# The sky marker (AC-12-3, design section 6.3): by day, beside the sky picture, a `constantinfinite` light that only camera
# rays see, in a light group of its own, so the film's RADIANCE_GROUP output for that group, divided by its radiance, is
# the share of each pixel's camera paths that reach the environment directly or through architectural glass (LuxCore
# passes a camera ray through `archglass`, three times in four, weighting it up), times the glass's transmission. Its
# `importance` 0 keeps direct-light sampling from ever picking it, and bounced paths are blind to it, so it lights nothing
# and shows in no mirror (measured, Task 3: an importance of 1 lit a wall to 0.71 of the mark, bounced paths seeing it
# lit the wall to 0.80 and the mirror to 0.90). Every other light stays in group 0, but the second marker (below). Its
# radiance, 1e-4, adds at most that to a sky pixel whose radiance is about 10^4: nothing an image can show (the unlit
# materials' gain is the same).
SKY_MARKER_LIGHT = "skymark"
SKY_MARKER_GROUP = 1
SKY_MARKER_RADIANCE = 1e-4
# The second sky marker, the glow's light group (`_add_sky_behind_glass`, BL-001): next to the first marker's group, in
# light groups of their own so that the film's RADIANCE_GROUP outputs for them read apart from the room's light
SKY_MARKER2_LIGHT = "skymark2"
SKY_MARKER2_GROUP = 2
GLOW_GROUP = 3
# The light groups of `render --light-groups` (`_add_light_groups`, BL-115; tools only), after the three above: the film's
# RADIANCE_GROUP output of each is that kind's light alone, so the six outputs (`LIGHT_GROUPS`) add up to the film's RGB, less
# the two sky markers' 1e-4 where they are. 0, LuxCore's default group, keeps what no kind claims (an unlit panel's faint
# emission). Eight groups in all, LuxCore's most (FILM_MAX_RADIANCE_GROUP_COUNT, 2.10).
SUN_GROUP = 4
SKY_GROUP = 5
LAMP_GROUP = 6
CEILING_GROUP = 7
LIGHT_GROUPS = {"room": 0, "glow": GLOW_GROUP, "sun": SUN_GROUP, "sky": SKY_GROUP, "lamps": LAMP_GROUP,
                "ceiling": CEILING_GROUP}


def _add_sky_texture(props: pyluxcore.Properties, texture: dict, elevation: float | None, gltf: Gltf, lux: Path,
                     tunables: dict, notes: list[str], picture_light: bool = True) -> bool:
    """The sky map (glTF image `texture.image`, written to `<lux>/sky.<ext>`) as an `infinite` light facing as SunFlow's
    does, at gain `texture.gain` times k(e) x t(e) of the sun's `elevation` in degrees by day (`sky_factors.sky_factor`:
    the picture dims as LuxCore's physical sky does as the sun gets low, then fades through twilight, design section 6.5),
    and times `sky.textureNightFactor` at night (`elevation` None: the sun is off), as LuxCore's three-component gain (R4);
    by day the sky marker joins it. The map already holds SH3D's X offset and its mirror below the horizon. Returns False,
    with a note, when the image is missing or cannot be decoded. With `picture_light` False (`render --sky-light physical`
    by day) the picture is still checked and the marker still added, but the `infinite` light is not."""
    day = elevation is not None
    index = texture["image"]
    data = gltf.images[index] if 0 <= index < len(gltf.images) else b""
    suffix = _image_suffix(data)
    if suffix is None:
        notes.append("sky texture unreadable: " + ("a physical sky is rendered" if day else "no sky is rendered"))
        return False
    if picture_light:
        path = lux / f"sky{suffix}"
        path.write_bytes(data)
        gain = float(texture["gain"]) * (sky_factors.sky_factor(elevation, tunables) if day
                                         else float(tunables["sky"]["textureNightFactor"]))
        light = f"scene.lights.{SKY_TEXTURE_LIGHT}"
        _set(props, {f"{light}.type": "infinite",
                     f"{light}.file": str(path),
                     f"{light}.gamma": SKY_TEXTURE_GAMMA,
                     f"{light}.gain": [gain] * 3,
                     f"{light}.transformation": SKY_TEXTURE_TRANSFORMATION})
    if day:
        marker = f"scene.lights.{SKY_MARKER_LIGHT}"
        _set(props, {f"{marker}.type": "constantinfinite",
                     f"{marker}.color": [SKY_MARKER_RADIANCE] * 3,
                     f"{marker}.id": SKY_MARKER_GROUP,
                     f"{marker}.importance": 0.0,
                     **{f"{marker}.visibility.indirect.{kind}.enable": False for kind in ("diffuse", "glossy", "specular")}})
    return True


def _add_sky_behind_glass(props: pyluxcore.Properties, stop_glass: Sequence[str], glows: Sequence[str]) -> None:
    """What the film needs to show the sky behind glowing glass (BL-001; Plan 7 spec section 6.1), added to `props` only
    for a scene that draws a sky picture by day (the sky marker beside it, `_add_sky_texture`) and has glowing stop-glass
    (`_Lamps`): `build_scene` calls this in no other scene, so every other scene is renderer 0.7.0's.

    A second marker, `SKY_MARKER2_LIGHT`: a `constantinfinite` light of `SKY_MARKER_RADIANCE` and `importance` 0 as the first
    is, in `SKY_MARKER2_GROUP`, but seen by a camera ray after a specular bounce as well (`visibility.indirect.specular`;
    diffuse and glossy stay off, so no bounced light path sees it and it lights and mirrors nothing). The first marker is
    blind to a ray that has crossed stop-glass; the second reads the sky there, and is seen by every ray that never bounced
    too, which is why the job reads the stop-glass part as the second marker's group less the first's, where the glass is.
    `STOP_GLASS_ID` is the `id` of every object drawn with a material of `stop_glass` (the film's OBJECT_ID_MASK for it is
    the glass's share of each pixel: an object id because PATHOCL takes one MATERIAL_ID_MASK and the unlit layers have it),
    found in `props` whichever step of the loader declared the object; `GLOW_GROUP` is the `emission.id` of each material of
    `glows` (the stop-glass's, and an opaque bulb mesh's), so the film's RADIANCE_GROUP for it is the glow alone."""
    marker = f"scene.lights.{SKY_MARKER2_LIGHT}"
    _set(props, {f"{marker}.type": "constantinfinite",
                 f"{marker}.color": [SKY_MARKER_RADIANCE] * 3,
                 f"{marker}.id": SKY_MARKER2_GROUP,
                 f"{marker}.importance": 0.0,
                 f"{marker}.visibility.indirect.diffuse.enable": False,
                 f"{marker}.visibility.indirect.glossy.enable": False,
                 f"{marker}.visibility.indirect.specular.enable": True})
    glass = set(stop_glass)
    for obj in props.GetAllUniqueSubNames("scene.objects"):
        if props.IsDefined(f"{obj}.material") and props.Get(f"{obj}.material").GetString() in glass:
            _set(props, {f"{obj}.id": STOP_GLASS_ID})
    _set(props, {f"scene.materials.{name}.emission.id": GLOW_GROUP for name in glows})


def _add_light_groups(props: pyluxcore.Properties, mesh_lights: Iterable[str], glows: Iterable[str]) -> None:
    """The light group of each kind of light (`render --light-groups`; BL-115), added to `props` after the loader has
    declared every light, and only `id` properties of the lights and of the emitting materials:

    - the sun (`sun`): `SUN_GROUP`; the physical sky (`sky`, LuxCore's `sky2`) and the sky picture's light
      (`SKY_TEXTURE_LIGHT`): `SKY_GROUP`; the sky markers keep their own, `SKY_MARKER_GROUP` and `SKY_MARKER2_GROUP`;
    - the point lights `p<i>` and the materials of the mesh lights `e<n>_<i>` (`mesh_lights`, `emission.id`): `LAMP_GROUP`;
    - the ceiling lights, the spheres `c<i>` and, in a package of renderer 0.2.0, the polygons' materials `c<i>`:
      `CEILING_GROUP`;
    - the lamps' glows `g<p>` and `b<k>` (`glows`, `emission.id`): `GLOW_GROUP`, which `_add_sky_behind_glass` sets as well, to
      the same value, where the sky behind the glass is read."""
    for light in props.GetAllUniqueSubNames("scene.lights"):
        name = light.rsplit(".", 1)[1]
        if name == "sun":
            group = SUN_GROUP
        elif name in ("sky", SKY_TEXTURE_LIGHT):
            group = SKY_GROUP
        elif re.fullmatch(r"p\d+", name):
            group = LAMP_GROUP
        elif re.fullmatch(r"c\d+", name):
            group = CEILING_GROUP
        else:  # the sky markers
            continue
        _set(props, {f"{light}.id": group})
    emitting = {name: LAMP_GROUP for name in mesh_lights} | {name: GLOW_GROUP for name in glows}
    emitting |= {name.rsplit(".", 1)[1]: CEILING_GROUP for name in props.GetAllUniqueSubNames("scene.materials")
                 if re.fullmatch(r"c\d+", name.rsplit(".", 1)[1])}
    _set(props, {f"scene.materials.{name}.emission.id": group for name, group in emitting.items()})


def _add_point_lights(props: pyluxcore.Properties, lights: list[dict], tunables: dict) -> int:
    """Point lights as LuxCore `sphere` lights p<i> (R4), emitting colour x power per channel (contract section 8).

    Left alone, LuxCore divides a light's colour by its luminance (Rec.709 Y), which would brighten a dim or
    tinted lamp; `normalizebycolor = false` turns that off, so `color` stays the JSON's linear colour and
    `power` stays `power_W` (R12). A black light adds nothing and is skipped.
    """
    return _add_sphere_lights(props, "p", lights, tunables)


def _add_ceiling_lights(props: pyluxcore.Properties, lights: list[dict], tunables: dict, notes: list[str]) -> int:
    """Each `lights.ceiling[]` entry (SunFlow's ceiling light: a sphere of `radius_m` at `position` in the room, contract
    section 8, T3) as a LuxCore `sphere` light `c<i>`, exactly as a point light is (`_add_sphere_lights`): the entry's
    colour and watts, LuxCore's default light group, like every light but the sky markers (`SKY_MARKER_GROUP`,
    `SKY_MARKER2_GROUP`). Returns the entries that emit.

    A LuxCore light is not geometry, so no camera ray ends at it and no ray stops at it: the room's ceiling is seen and
    lit as it is without a light, and the sphere lights the ceiling above it, as SunFlow's does. Its radius gives the soft
    shadow of a 20 cm source. An entry with `visibleToCamera` true (the exporter writes false) is rendered the same, with
    a note: the sphere has no body to show. A black entry adds nothing, as a black point light does.
    """
    for light in lights:
        if light["visibleToCamera"] and max(light["color"]) > 0:
            notes.append(f"ceiling light {light['roomId']} is visible to the camera: rendered invisible")
    return _add_sphere_lights(props, "c", lights, tunables)


def _add_sphere_lights(props: pyluxcore.Properties, prefix: str, lights: list[dict], tunables: dict) -> int:
    """LuxCore `sphere` lights `<prefix><i>` (a point light with a radius), one per entry of `lights` that is not black,
    numbered from 0 among those that are; the entry's `position`, `radius_m`, `color` and `power_W` (with the contract's
    luminous efficacy), no light group set, so group 0. Returns how many."""
    efficacy = float(tunables["lightUnits"]["luminousEfficacy_lm_per_W"])
    count = 0
    for light in lights:
        if max(light["color"]) <= 0:
            continue
        _set(props, {
            f"scene.lights.{prefix}{count}.type": "sphere",
            f"scene.lights.{prefix}{count}.position": [float(x) for x in light["position"]],
            f"scene.lights.{prefix}{count}.radius": float(light["radius_m"]),
            f"scene.lights.{prefix}{count}.color": [float(c) for c in light["color"]],
            f"scene.lights.{prefix}{count}.normalizebycolor": False,
            f"scene.lights.{prefix}{count}.power": float(light["power_W"]),
            f"scene.lights.{prefix}{count}.efficency": efficacy,  # LuxCore's spelling
        })
        count += 1
    return count


def _add_area_lights(scene: pyluxcore.Scene, props: pyluxcore.Properties, lights: list[dict], tunables: dict,
                     notes: list[str]) -> int:
    """Each `lights.area[]` entry (a ceiling light, contract section 8, T3) as mesh, object and material `c<i>`: its
    polygon ear-clipped (`polygons.triangulate`) and turned to face the entry's `normal`, emitting `power_W` in its
    `color` as a mesh light does (`emission_props`; LuxCore spreads the power over the one object). Returns the entries
    that emit.

    The material reflects nothing (black) and, for a light the camera does not see, is fully transparent
    (`transparency` 0) and its object `camerainvisible`: no ray stops at it, so the ceiling 1 cm behind is seen and lit
    as if the light were not there, and the light comes back off that ceiling into the room. Measured with PATHCPU on a
    3 m square under a white ceiling: a light that stopped rays left the ceiling black and the floor 5 % darker; the
    transparent one lights the floor as an opaque one does, to 0.02 %, and keeps the ceiling's reflection. A light the
    camera sees (`visibleToCamera` true) is an opaque glowing panel. LuxCore emits from the front face only, which is
    `oneSided`; an entry that says otherwise is rendered one-sided too, with a note. A black entry is skipped, as a black
    point light is; one of no area adds a note.
    """
    efficacy = float(tunables["lightUnits"]["luminousEfficacy_lm_per_W"])
    count = 0
    for number, light in enumerate(lights):
        if max(light["color"]) <= 0:
            continue
        points = np.asarray(light["polygon"], dtype=np.float64)
        triangles = polygons.triangulate(points)
        if len(triangles) == 0:
            notes.append(f"ceiling light {light['roomId']} has no area")
            continue
        if polygons.normal(points) @ np.asarray(light["normal"], dtype=np.float64) < 0:
            triangles = triangles[:, [0, 2, 1]]  # wound the other way round: turned to face its normal
        name = f"c{number}"
        scene.DefineMesh(name, _rows(points), _rows(triangles), None, None, None, None)
        values: dict[str, object] = {f"scene.materials.{name}.type": "matte",
                                     f"scene.materials.{name}.kd": [0.0, 0.0, 0.0]}
        values |= emission_props(name, light["color"], float(light["power_W"]), efficacy)
        values |= {f"scene.objects.{name}.shape": name, f"scene.objects.{name}.material": name}
        if not light["visibleToCamera"]:
            values |= {f"scene.materials.{name}.transparency": 0.0, f"scene.objects.{name}.camerainvisible": True}
        _set(props, values)
        if not light["oneSided"]:
            notes.append(f"ceiling light {light['roomId']} is two-sided: rendered one-sided")
        count += 1
    return count
