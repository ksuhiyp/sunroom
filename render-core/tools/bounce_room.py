# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Test utility, not product code: the test room of the bounced-light checks (BL-115), a scene-contract package.

    from bounce_room import make_room, probe_boxes
    path = make_room(folder, "bounce")          # folder/bounce.sh3d_render.json and folder/bounce.glb
    boxes = probe_boxes(path)                   # {"under": (x0, y0, x1, y1), "open": (...)} in pixels

A box room (4 x 4 x 2.6 m, contract frame: metres, Z up, the floor at z 0, `fixturegen`'s writer under one Y-up SH3D_world
root) with a table in its middle, a 3 cm top at 0.75 m on no legs, and two floor probes: one under the table, one in the
open beside it. The camera stands low (0.35 m) at the west wall and looks along +X at the floor between the probes, so both
probes are seen under the table top. It is a measuring fixture: the question it serves is whether LuxCore's bounced light
shades the floor under the table, which a later task measures on the layers of `render --measure`.

Two lightings, the same flux (`LIGHT_POWER_W`) and the same geometry but for the light:
- `ceiling`: the whole ceiling is one mesh light facing down; the walls and the table are black (base colour 0), so only
  direct light reaches the floor and the table's shadow under it is the whole answer. The floor is `CEILING_FLOOR_ALBEDO`
  (a black floor would make the direct light over the albedo, which the measurement divides by, undefined).
- `bounce`: the ceiling is a plain surface, and the light is a strip of `Room.cove` facing up, with a `Room.ledge` box under
  it: its light reaches the room only after the ceiling (and the walls) have bounced it. Every surface, the floor too, is
  `Room.reflectance`.
Sun off, sky none, no point light, in both. The mesh lights are not seen by the camera (`visibleToCamera` false).

A probe is a square of the floor, not a thing: `probe_boxes` says which pixels of the render show it, by projecting its
corners through the package's camera (the pinhole LuxCore draws, `scene_loader.apply_camera`); the pixels returned lie wholly
inside the square's image.
"""
import hashlib
import json
import math
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))  # fixturegen: the fixture room it builds on
import fixturegen  # noqa: E402
from sunroom_render.config import load_config  # noqa: E402

LIGHTINGS = ("ceiling", "bounce")
CEILING_FLOOR_ALBEDO = 0.5  # the floor's linear albedo under the ceiling light, whose other surfaces are black
# Both lightings emit this many watts (a mesh light's `power_W`; lm = W x `lightUnits.luminousEfficacy_lm_per_W`, 13.3):
# 400 W is 5320 lm, about 330 lm/m2 spread over the 16 m2 floor, a lit room. Only the ratio of two layers of one render
# is measured on it, so the value sets the noise, not the answer.
LIGHT_POWER_W = 400.0
TABLE_THICKNESS_M = 0.03  # the table top's thickness; its `top` height is the upper face
CAMERA_POSITION = (0.6, 2.0, 0.35)  # metres; the camera looks along +X, pitched down at the floor between the probes
# 14 degrees horizontal: at the camera's height the probes are seen at 7 to 15 degrees below the horizontal, and the open
# one, 2.6 m away, spans 0.3 degrees of it, which wants 20 px per degree (6 px) for a box of a few pixels; a wider view
# makes it a line
CAMERA_FOV_DEG = 14.0


@dataclass(frozen=True)
class Room:
    """The room's geometry, all lengths in metres, contract frame (Z up, the floor at z 0)."""
    size: tuple = (4.0, 4.0, 2.6)  # x, y, z extents; the floor's corner at the origin
    top: tuple = ((1.5, 1.5), (2.5, 2.5), 0.75)  # the table top: x0 y0, x1 y1, height of its upper face
    cove: tuple = ((0.2, 0.1), (3.8, 0.3), 2.3)  # the emitting strip, facing +Z, along the south wall: x0 y0, x1 y1, height
    ledge: tuple = ((0.0, 0.0), (4.0, 0.4), 2.25, 2.28)  # a box under the strip that hides it from the floor: x0 y0, x1 y1, z0, z1
    reflectance: float = 0.85  # linear albedo of every surface of the bounce room
    under: tuple = (2.0, 2.0)  # a probe's centre on the floor, under the table
    open: tuple = (3.2, 2.0)  # a probe's centre on the floor, in the open
    probe: float = 0.1  # a probe square's side


def _walls(width: float, depth: float, height: float) -> list:
    """The four walls, facing in."""
    return [fixturegen._wall(a, b, 0, height)
            for a, b in (((0, 0), (0, depth)), ((0, depth), (width, depth)), ((width, depth), (width, 0)),
                         ((width, 0), (0, 0)))]


def _quad_up(lo, hi, z: float) -> list:
    """A horizontal quad over (x0, y0) to (x1, y1) at height z, facing up (+Z)."""
    (x0, y0), (x1, y1) = lo, hi
    return [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)]


def _view(room: Room) -> dict:
    """The camera: `CAMERA_POSITION`, looking at the floor midway between the probes (the pitch that keeps both in a narrow
    view), the field of view `CAMERA_FOV_DEG`."""
    aim = ((room.under[0] + room.open[0]) / 2, (room.under[1] + room.open[1]) / 2, 0.0)
    forward = np.asarray(aim) - np.asarray(CAMERA_POSITION)
    return fixturegen._view({"position": CAMERA_POSITION, "forward": forward, "fov_deg": CAMERA_FOV_DEG})


def make_room(folder: Path, lighting: str, room: Room = Room(), width: int = 320, height: int = 240, *,
              floor_albedo: float | None = None) -> Path:
    """Writes `<lighting>.glb` and `<lighting>.sh3d_render.json` into `folder` (created if missing); returns the JSON's path.

    `lighting` is "ceiling" or "bounce" (the module's docstring). `floor_albedo` (linear, None: the lighting's own,
    `CEILING_FLOOR_ALBEDO` under the ceiling light, `room.reflectance` in the bounce room) overrides the floor's."""
    if lighting not in LIGHTINGS:
        raise ValueError(f"unknown lighting {lighting!r}, not one of {LIGHTINGS}")
    config = load_config()
    units, draft = config.tunables["lightUnits"], config.tunables["presets"]["draft"]
    width_m, depth_m, height_m = room.size
    ceiling_light = lighting == "ceiling"
    if floor_albedo is None:
        floor_albedo = CEILING_FLOOR_ALBEDO if ceiling_light else room.reflectance
    surface = 0.0 if ceiling_light else room.reflectance  # the walls, the table and the ceiling (an emitter, under the light)

    gltf = fixturegen._Gltf()
    material = {name: gltf.add("materials", fixturegen._material(name, [colour] * 3 + [1])) for name, colour in
                (("floor", floor_albedo), ("paint", surface), ("table", surface), ("ledge", surface), ("cove", surface))}
    material["ground"] = gltf.add("materials", fixturegen._material("ground", fixturegen.GROUND_COLOR + [1]))

    nodes = {
        "ground": gltf.part("ground", fixturegen._PARTS["ground"], material["ground"]),
        "floor": gltf.part("floor", [_quad_up((0, 0), (width_m, depth_m), 0.0)], material["floor"]),
        "ceiling": gltf.part("ceiling", [[(0, 0, height_m), (0, depth_m, height_m), (width_m, depth_m, height_m),
                                          (width_m, 0, height_m)]], material["paint"]),
        "walls": gltf.part("walls", _walls(width_m, depth_m, height_m), material["paint"]),
    }
    (x0, y0), (x1, y1), top = room.top
    nodes["table"] = gltf.triangles("table", [(*fixturegen._soup(fixturegen._box((x0, y0, top - TABLE_THICKNESS_M),
                                                                              (x1, y1, top))), material["table"])])
    if ceiling_light:
        emitter, area_m2 = "ceiling", width_m * depth_m
    else:
        (lx0, ly0), (lx1, ly1), cove_z = room.cove
        (bx0, by0), (bx1, by1), bz0, bz1 = room.ledge
        nodes["ledge"] = gltf.triangles("ledge", [(*fixturegen._soup(fixturegen._box((bx0, by0, bz0), (bx1, by1, bz1))),
                                                    material["ledge"])])
        nodes["cove"] = gltf.part("cove", [_quad_up((lx0, ly0), (lx1, ly1), cove_z)], material["cove"])
        emitter, area_m2 = "cove", (lx1 - lx0) * (ly1 - ly0)
    mesh_light = {"objectId": f"{emitter}-light-1", "node": nodes[emitter],
                  "material": material["paint" if ceiling_light else "cove"], "area_m2": area_m2,
                  "power_W": LIGHT_POWER_W, "color": [1.0, 1.0, 1.0], "visibleToCamera": False,
                  "sh3dPower": fixturegen.SH3D_POWER}

    view = _view(room)
    yfov = 2 * math.atan(math.tan(math.radians(view["fov"]) / 2) * height / width)
    camera = gltf.add("cameras", {"type": "perspective",
                                  "perspective": {"yfov": yfov, "aspectRatio": width / height, "znear": 0.01}})
    nodes["camera"] = gltf.node(name="camera", camera=camera, translation=view["position"], rotation=view["rotation"])
    gltf.doc["buffers"] = [{"byteLength": len(gltf.data)}]
    glb = fixturegen.pack_glb(gltf.doc, bytes(gltf.data))

    render = fixturegen._render_json(units, draft, nodes, hashlib.sha256(glb).hexdigest(), LIGHT_POWER_W, width, height,
                                     False, False, sources=[], view=view)
    render["gltf"]["uri"] = f"{lighting}.glb"
    render["source"]["homeName"] = f"bounce room ({lighting})"
    render["source"]["plugin"] = {"name": "bounce_room", "version": "0.1.0"}
    render["lights"]["mesh"] = [mesh_light]
    lit = ["ceiling"] if ceiling_light else ["cove"]
    objects = [("sh3d:ground", "ground", ["ground"]), ("room-1", "room", ["floor"] + ([] if ceiling_light else ["ceiling"])),
               ("wall-1", "wall", ["walls"]), ("table-1", "furniture", ["table"]),
               (mesh_light["objectId"], "light", lit)]
    if not ceiling_light:
        objects.insert(4, ("ledge-1", "furniture", ["ledge"]))
    render["objects"] = [{"id": id_, "type": kind, "nodes": [nodes[n] for n in parts], "levelId": None, "name": None}
                         for id_, kind, parts in objects]

    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{lighting}.glb").write_bytes(glb)
    path = folder / f"{lighting}.sh3d_render.json"
    path.write_text(json.dumps(render, indent=2), encoding="utf-8")  # last: a package with its JSON is complete
    return path


def project_points(package: Path, points) -> np.ndarray:
    """Where each point (x, y, z) of frame C, metres, lands in the image of the package at `package` (its JSON): an array
    of (column, row), fractional, the image's top-left corner (0, 0) and pixel k spanning [k, k + 1). The package's camera
    as LuxCore draws it (`scene_loader.apply_camera`): a pinhole at `camera.position`, looking along `forward` with `up`,
    its horizontal field of view across the image's width, square pixels."""
    render = json.loads(Path(package).read_text(encoding="utf-8"))
    camera, image = render["camera"], render["image"]
    forward = np.asarray(camera["forward"], dtype=np.float64)
    forward /= np.linalg.norm(forward)
    right = np.cross(forward, np.asarray(camera["up"], dtype=np.float64))
    right /= np.linalg.norm(right)
    up = np.cross(right, forward)
    offsets = np.asarray(points, dtype=np.float64).reshape(-1, 3) - np.asarray(camera["position"], dtype=np.float64)
    depth = offsets @ forward
    pixels_per_unit = (image["width"] / 2) / math.tan(math.radians(camera["horizontalFov_deg"]) / 2)
    columns = image["width"] / 2 + pixels_per_unit * (offsets @ right) / depth
    rows = image["height"] / 2 - pixels_per_unit * (offsets @ up) / depth
    return np.stack([columns, rows], axis=1)


def probe_boxes(package: Path, room: Room = Room()) -> dict[str, tuple[int, int, int, int]]:
    """Each probe's pixel box `(x0, y0, x1, y1)` in the render of the package at `package` (its JSON), keyed "under" and
    "open": the pixels `x0 <= column < x1` and `y0 <= row < y1` of the image, the top row first (an array's
    `image[y0:y1, x0:x1]`). The probe's corners are projected (`project_points`); the box is the largest one inside the
    square's image, its edges rounded inwards, so every pixel of it lies wholly on the probe: the square is seen with its
    edges parallel to the image's (the camera looks along +X with no roll), its far edge narrower than its near one, so the
    box is as wide as the far edge and as tall as the square's image. `room` is the room the package was made with."""
    half = room.probe / 2
    boxes = {}
    for name, (cx, cy) in (("under", room.under), ("open", room.open)):
        corners = project_points(package, [(cx + dx, cy + dy, 0.0) for dx in (-half, half) for dy in (-half, half)])
        columns, rows = np.sort(corners[:, 0]), np.sort(corners[:, 1])
        boxes[name] = (math.ceil(columns[1]), math.ceil(rows[1]), math.floor(columns[2]), math.floor(rows[2]))
    return boxes
