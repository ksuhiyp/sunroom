# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Builds a LuxCore scene from a scene-contract package (docs/scene-contract.md sections 5 to 8).

Geometry comes from the `.glb` (one PLY file per primitive, under `<work>/lux/`, named relative to it: see
`_parse_in`), materials from
`materials.material_props`, and camera, sun, sky and point lights from the `SH3D_render` JSON. The `.glb`'s own
lights and camera are ignored. Building needs no GPU and no `pyluxcore.Init`.
"""
import io
import math
import os
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pyluxcore
from PIL import Image

from sunroom_render.config import Config
from sunroom_render.contract import Package
from sunroom_render.glb import Gltf, Primitive
from sunroom_render.materials import material_props

_DEFAULT_MATERIAL = "m_default"  # glTF default material (base colour white), for primitives without one
_PLY_FACE = np.dtype([("count", "u1"), ("vertex_indices", "<u4", (3,))])  # `uchar uint` list of a triangle


@dataclass
class SceneStats:
    triangles: int
    point_lights: int
    sun: bool
    notes: list[str]  # things the renderer could not honour; the engine reports them in `done.notes`


def camera_fov_deg(horizontal_fov_deg: float, width: int, height: int) -> float:
    """The `fieldofview` LuxCore expects for an image of this shape; the contract's field of view is horizontal.

    LuxCore 2.10.1 applies `fieldofview` to the *longer* image side (measured with renders, see
    test_framing_follows_the_horizontal_fov), so a portrait image needs its vertical field of view; landscape
    and square images keep the horizontal one. (glTF's `yfov` is the other convention: always vertical.)
    """
    if width >= height:
        return horizontal_fov_deg
    return math.degrees(2 * math.atan(math.tan(math.radians(horizontal_fov_deg) / 2) * height / width))


def write_ply(path: Path, prim: Primitive) -> None:
    """Binary little-endian PLY of one primitive: `x y z`, then `nx ny nz` and `s t` when present.

    UVs go in as glTF has them, v unflipped: LuxCore's image maps put t = 0 at the top row of the image file, as
    glTF's v = 0 is (measured: the quadrant texture of test_texture_is_upright lands upright only this way; a
    `1 - v` turned it upside down). LuxCore 2.10.1 reads UVs from the vertex properties `s` and `t` only: `u` and
    `v` are silently dropped.
    """
    columns, names = [prim.positions], ["x", "y", "z"]
    if prim.normals is not None:
        columns.append(prim.normals)
        names += ["nx", "ny", "nz"]
    if prim.uvs is not None:
        columns.append(prim.uvs)
        names += ["s", "t"]
    vertices = np.hstack(columns).astype("<f4")
    faces = np.empty(len(prim.indices), dtype=_PLY_FACE)
    faces["count"] = 3
    faces["vertex_indices"] = prim.indices
    header = ["ply", "format binary_little_endian 1.0", f"element vertex {len(vertices)}"]
    header += [f"property float {name}" for name in names]
    header += [f"element face {len(faces)}", "property list uchar uint vertex_indices", "end_header"]
    Path(path).write_bytes(("\n".join(header) + "\n").encode("ascii") + vertices.tobytes() + faces.tobytes())


def build_scene(pkg: Package, work: Path, config: Config) -> tuple[pyluxcore.Scene, SceneStats]:
    """The LuxCore scene of `pkg`; its files go under `<work>/lux/`. Raises nothing for a broken texture: the
    material keeps its base colour and a note says so."""
    lux = Path(work).absolute() / "lux"
    lux.mkdir(parents=True, exist_ok=True)
    notes: list[str] = []
    props = pyluxcore.Properties()

    texture_files = _write_textures(pkg.gltf, lux, notes)
    triangles = _add_geometry(props, pkg.gltf, lux, texture_files, config.tunables)
    _add_camera(props, pkg.render)
    sun = _add_sky(props, pkg.render["environment"], notes)
    point_lights = _add_point_lights(props, pkg.render["lights"]["point"], config.tunables)

    scene = pyluxcore.Scene()
    _parse_in(lux, scene, props)
    return scene, SceneStats(triangles, point_lights, sun, notes)


def _parse_in(folder: Path, scene: pyluxcore.Scene, props: pyluxcore.Properties) -> None:
    """`scene.Parse(props)` with `folder` as the working directory, restored afterwards (ruling R13).

    Shapes name their PLY files relative to it (ASCII names): LuxCore opens PLY files with a narrow fopen, which on
    Windows cannot open a non-ASCII path, while a relative name resolves against the working directory the OS keeps
    in UTF-16. LuxCore reads every PLY inside Parse (measured on Linux and Windows: files deleted right after Parse
    still render). The working directory is per process: nothing else may rely on it while a scene is built.
    Textures keep absolute paths: LuxCore reads those through OpenImageIO, which opens non-ASCII paths on Windows.
    """
    previous = os.getcwd()
    os.chdir(folder)
    try:
        scene.Parse(props)
    finally:
        os.chdir(previous)


def _set(props: pyluxcore.Properties, values: dict[str, object]) -> None:
    for name, value in values.items():
        props.Set(pyluxcore.Property(name, value))


def _write_textures(gltf: Gltf, lux: Path, notes: list[str]) -> dict[int, Path]:
    """Image files by glTF *texture* index (R9). A texture whose image cannot be decoded is left out."""
    files: dict[int, Path] = {}
    for index, texture in enumerate(gltf.json.get("textures", [])):
        source = texture.get("source")
        data = gltf.images[source] if isinstance(source, int) and 0 <= source < len(gltf.images) else b""
        suffix = _image_suffix(data)
        if suffix is None:
            notes.append(f"texture {index} unreadable")
            continue
        files[index] = lux / f"texture_{index}{suffix}"
        files[index].write_bytes(data)
    return files


def _image_suffix(data: bytes) -> str | None:
    """File suffix for an image Pillow decodes in full, else None."""
    try:
        with Image.open(io.BytesIO(data)) as image:
            image.load()  # opening reads the header only; a truncated image fails here
            return ".jpg" if image.format == "JPEG" else f".{image.format.lower()}"
    except Exception:  # whatever the decoder raises (OSError, SyntaxError, ValueError, ...) means unreadable
        return None


def _add_geometry(props: pyluxcore.Properties, gltf: Gltf, lux: Path, texture_files: dict[int, Path], tunables: dict) -> int:
    """Shapes `s<i>` and objects `o<i>` for primitive i, materials `m<j>` for glTF material j; returns triangles."""
    materials = gltf.json.get("materials", [])
    defined: set[str] = set()
    triangles = 0
    for index, prim in enumerate(gltf.primitives):
        if len(prim.indices) == 0:
            continue
        material = _DEFAULT_MATERIAL if prim.material is None else f"m{prim.material}"
        if material not in defined:
            mat = {} if prim.material is None else materials[prim.material]
            _set(props, material_props(material, mat, texture_files, tunables))
            defined.add(material)
        ply = lux / f"s{index}.ply"
        write_ply(ply, prim)
        _set(props, {f"scene.shapes.s{index}.type": "mesh", f"scene.shapes.s{index}.ply": ply.name,  # see _parse_in
                     f"scene.objects.o{index}.shape": f"s{index}", f"scene.objects.o{index}.material": material})
        triangles += len(prim.indices)
    return triangles


def _add_camera(props: pyluxcore.Properties, render: dict) -> None:
    camera, image = render["camera"], render["image"]
    position = [float(x) for x in camera["position"]]
    target = [float(p + f) for p, f in zip(position, camera["forward"])]
    _set(props, {
        "scene.camera.type": "perspective",
        "scene.camera.lookat.orig": position,
        "scene.camera.lookat.target": target,
        "scene.camera.up": [float(x) for x in camera["up"]],
        "scene.camera.fieldofview": camera_fov_deg(camera["horizontalFov_deg"], image["width"], image["height"]),
    })


def _add_sky(props: pyluxcore.Properties, environment: dict, notes: list[str]) -> bool:
    """LuxCore `sun` and `sky2` from `environment`; returns whether the sun is on. The sky needs the sun's
    direction to orient it, so a scene without sun has no sky (the contract has `sky.mode` "none" at night)."""
    sun, mode = environment["sun"], environment["sky"]["mode"]
    if mode == "texture":
        notes.append("sky texture is not supported in Phase 1: " +
                     ("a physical sky is rendered" if sun["enabled"] else "no sky is rendered, the sun is off"))
    if not sun["enabled"]:
        return False
    lights = {"sun": "sun"} if mode == "none" else {"sun": "sun", "sky": "sky2"}
    for name, kind in lights.items():
        _set(props, {f"scene.lights.{name}.type": kind,
                     f"scene.lights.{name}.dir": [float(x) for x in sun["direction"]],
                     f"scene.lights.{name}.turbidity": float(sun["turbidity"])})
    return True


def _add_point_lights(props: pyluxcore.Properties, lights: list[dict], tunables: dict) -> int:
    """Point lights as LuxCore `sphere` lights p<i> (R4), emitting colour x power per channel (contract section 8).

    Left alone, LuxCore divides a light's colour by its luminance (Rec.709 Y), which would brighten a dim or
    tinted lamp; `normalizebycolor = false` turns that off, so `color` stays the JSON's linear colour and
    `power` stays `power_W` (R12). A black light adds nothing and is skipped.
    """
    efficacy = float(tunables["lightUnits"]["luminousEfficacy_lm_per_W"])
    count = 0
    for light in lights:
        if max(light["color"]) <= 0:
            continue
        _set(props, {
            f"scene.lights.p{count}.type": "sphere",
            f"scene.lights.p{count}.position": [float(x) for x in light["position"]],
            f"scene.lights.p{count}.radius": float(light["radius_m"]),
            f"scene.lights.p{count}.color": [float(c) for c in light["color"]],
            f"scene.lights.p{count}.normalizebycolor": False,
            f"scene.lights.p{count}.power": float(light["power_W"]),
            f"scene.lights.p{count}.efficency": efficacy,  # LuxCore's spelling
        })
        count += 1
    return count
