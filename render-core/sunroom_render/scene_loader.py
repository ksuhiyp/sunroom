# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Builds a LuxCore scene from a scene-contract package (docs/scene-contract.md sections 5 to 8).

Geometry comes from the `.glb`, handed to LuxCore in memory (`Scene.DefineMesh`, one mesh per primitive: no mesh files;
LuxCore reading a PLY file per primitive took 45 s for a large hotel, `DefineMesh` 3 s). Materials come from
`materials.material_props`, and camera, sun, sky and point lights from the `SH3D_render` JSON. The `.glb`'s own lights and
camera are ignored. Textures are the only files written, under `<work>/lux/`, and LuxCore opens them by absolute path
through OpenImageIO, which reads non-ASCII paths on Windows (ruling R13's working-directory switch, needed only for
LuxCore's narrow `fopen` of PLY files, is gone). Building needs no GPU and no `pyluxcore.Init`.
"""
import io
import math
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pyluxcore
from PIL import Image

from sunroom_render.config import Config
from sunroom_render.contract import Package
from sunroom_render.glb import Gltf
from sunroom_render.materials import material_props

_DEFAULT_MATERIAL = "m_default"  # glTF default material (base colour white), for primitives without one


class LoadStopped(Exception):
    """`build_scene`'s `should_stop` answered yes: loading ends here, the partly built scene is dropped."""


@dataclass(frozen=True)
class SceneStats:
    """Frozen, notes a tuple: the SceneCache keeps them for every job that reuses the scene."""
    triangles: int
    point_lights: int
    sun: bool
    notes: tuple[str, ...]  # things the renderer could not honour; the engine reports them in `done.notes`


def camera_fov_deg(horizontal_fov_deg: float, width: int, height: int) -> float:
    """The `fieldofview` LuxCore expects for an image of this shape; the contract's field of view is horizontal.

    LuxCore 2.10.1 applies `fieldofview` to the *longer* image side (measured with renders, see
    test_framing_follows_the_horizontal_fov), so a portrait image needs its vertical field of view; landscape
    and square images keep the horizontal one. (glTF's `yfov` is the other convention: always vertical.)
    """
    if width >= height:
        return horizontal_fov_deg
    return math.degrees(2 * math.atan(math.tan(math.radians(horizontal_fov_deg) / 2) * height / width))


def build_scene(pkg: Package, work: Path, config: Config,
                should_stop: Callable[[], bool] = lambda: False) -> tuple[pyluxcore.Scene, SceneStats]:
    """The LuxCore scene of `pkg`; its textures go under `<work>/lux/`. Raises nothing for a broken texture: the
    material keeps its base colour and a note says so.

    `should_stop()` is asked before each texture, before each primitive and before the scene is parsed; when it answers
    yes the build ends with `LoadStopped` (a stop asked while a big home loads is then seen within one texture or one
    primitive, not at the end). LuxCore's `Parse` of the whole scene cannot be interrupted.
    """
    lux = Path(work).absolute() / "lux"
    lux.mkdir(parents=True, exist_ok=True)
    notes: list[str] = []
    props = pyluxcore.Properties()
    scene = pyluxcore.Scene()

    texture_files = _write_textures(pkg.gltf, lux, notes, should_stop)
    triangles = _add_geometry(scene, props, pkg.gltf, texture_files, config.tunables, should_stop)
    sun = _add_sky(props, pkg.render["environment"], notes)
    point_lights = _add_point_lights(props, pkg.render["lights"]["point"], config.tunables)

    if should_stop():
        raise LoadStopped
    scene.Parse(props)
    apply_camera(scene, pkg.render)
    return scene, SceneStats(triangles, point_lights, sun, tuple(notes))


def _set(props: pyluxcore.Properties, values: dict[str, object]) -> None:
    for name, value in values.items():
        props.Set(pyluxcore.Property(name, value))


def _write_textures(gltf: Gltf, lux: Path, notes: list[str], should_stop: Callable[[], bool]) -> dict[int, Path]:
    """Image files by glTF *texture* index (R9). A texture whose image cannot be decoded is left out. `should_stop()`
    is asked before each texture (`LoadStopped`)."""
    files: dict[int, Path] = {}
    for index, texture in enumerate(gltf.json.get("textures", [])):
        if should_stop():
            raise LoadStopped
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


def _add_geometry(scene: pyluxcore.Scene, props: pyluxcore.Properties, gltf: Gltf, texture_files: dict[int, Path],
                  tunables: dict, should_stop: Callable[[], bool]) -> int:
    """Meshes `s<i>` (defined on `scene` now), objects `o<i>` for primitive i and materials `m<j>` for glTF material j
    (declared in `props`, for the caller to parse); returns triangles.

    UVs go in as glTF has them, v unflipped: LuxCore's image maps put t = 0 at the top row of the image file, as glTF's
    v = 0 is (measured: the quadrant texture of test_texture_is_upright lands upright only this way; a `1 - v` turned
    it upside down). `DefineMesh` takes lists of tuples only: a NumPy array raises "Wrong data type".
    """
    materials = gltf.json.get("materials", [])
    defined: set[str] = set()
    triangles = 0
    for index, prim in enumerate(gltf.primitives):
        if should_stop():
            raise LoadStopped
        if len(prim.indices) == 0:
            continue
        material = _DEFAULT_MATERIAL if prim.material is None else f"m{prim.material}"
        if material not in defined:
            mat = {} if prim.material is None else materials[prim.material]
            _set(props, material_props(material, mat, texture_files, tunables))
            defined.add(material)
        scene.DefineMesh(f"s{index}", _rows(prim.positions), _rows(prim.indices),
                         None if prim.normals is None else _rows(prim.normals),
                         None if prim.uvs is None else _rows(prim.uvs), None, None)
        _set(props, {f"scene.objects.o{index}.shape": f"s{index}", f"scene.objects.o{index}.material": material})
        triangles += len(prim.indices)
    return triangles


def _rows(array) -> list[tuple]:
    """The rows of a 2-D array as a list of tuples of Python numbers, the only form `DefineMesh` accepts."""
    return list(map(tuple, array.tolist()))


def apply_camera(scene: pyluxcore.Scene, render: dict) -> None:
    """Sets the perspective camera of `scene` from `render["camera"]` and `render["image"]`, replacing the one it
    has: a scene built before can be shown from another view without being built again."""
    camera, image = render["camera"], render["image"]
    position = [float(x) for x in camera["position"]]
    target = [float(p + f) for p, f in zip(position, camera["forward"])]
    props = pyluxcore.Properties()
    _set(props, {
        "scene.camera.type": "perspective",
        "scene.camera.lookat.orig": position,
        "scene.camera.lookat.target": target,
        "scene.camera.up": [float(x) for x in camera["up"]],
        "scene.camera.fieldofview": camera_fov_deg(camera["horizontalFov_deg"], image["width"], image["height"]),
        "scene.camera.screenwindow": _screen_window(image["width"], image["height"]),
    })
    scene.Parse(props)


def _screen_window(width: int, height: int) -> list[float]:
    """LuxCore's default screen window `[x0, x1, y0, y1]` for this image size, moved down by one pixel.

    LuxCore 2.10.1 draws the image one row below the camera's pinhole projection (R-T8b), horizontal edges 1.0 px
    low and vertical ones within 0.05 px (measured on 19 Nov, test_edges_land_on_the_pinhole_projection). Moving
    the window `y0` and `y1` by minus one pixel, in window units, puts the image back (plus one makes it 2 px low).
    The window is set with the field of view, on every job, because the pixel follows the image size.
    """
    if width >= height:  # `fieldofview` is on the longer side: the window is 2 wide, or 2 high
        x0, x1, y0, y1 = -1.0, 1.0, -height / width, height / width
    else:
        x0, x1, y0, y1 = -width / height, width / height, -1.0, 1.0
    pixel = (y1 - y0) / height
    return [x0, x1, y0 - pixel, y1 - pixel]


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
