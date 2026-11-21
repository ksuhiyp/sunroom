# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Test utility, not product code: writes a tiny scene-contract package (.glb + SH3D_render JSON).

The room is 4 x 4 x 2.5 m with its floor corner at the origin, walls facing inward, a window
opening in the south wall (y = 0) covered by a glass quad, one point light, and a ground plane
1 mm under the floor. Vertex data is in contract frame C under one SH3D_world root. `make_package(unlit_panel=True)`
adds an unlit panel (SH3D's "lighting disabled", contract section 5) between the camera and the window wall;
`make_package(sky_texture=png)` puts a sky picture (contract section 7, G11) in place of the physical sky;
`glass_colour` gives the glass a colour (SH3D's real window glass passes about 0.6), `mullions` a grid of bars in front of
it.
"""
import hashlib
import io
import json
import math
import struct
from pathlib import Path

import numpy as np
from PIL import Image

from sunroom_render.config import load_config
from sunroom_render.glb import split_chunks

ROOM = (4.0, 4.0, 2.5)  # X, Y, Z extents in metres
WINDOW = (1.0, 3.0, 0.9, 2.0)  # opening in the south wall: x0, x1, z0, z1
LAMP = (2.0, 2.0, 2.3)
LAMP_RADIUS_M = 0.0325  # SH3D's default light radius (docs/scene-contract.md section 8)
SH3D_POWER = 0.5  # SH3D's default light power
CAMERA = (2.0, 3.5, 1.5)  # looks south, along -Y, at the window wall
HORIZONTAL_FOV_DEG = 63.0
WIDTH, HEIGHT = 64, 48
GROUND_SIDE_M, GROUND_TOP_M = 1e5, -0.001  # G3
PANEL = (1.2, 2.8, 0.8, 1.6)  # the unlit panel, facing the camera at y = PANEL_Y: x0, x1, z0, z1
PANEL_Y = 1.0
PANEL_COLOUR = [0.9, 0.3, 0.1]  # linear
MULLION_M = 0.07  # the width of a mullion bar (`make_package(mullions=...)`)
MULLION_Y = 0.01  # the bars stand this far in front of the glass, in the room
MULLION_COLOUR = [0.15, 0.08, 0.04]  # linear, a dark frame
GROUND_COLOR = [0.3916, 0.0908, 0.0497]
ROOT_ROTATION = [-0.70710678, 0, 0, 0.70710678]  # -90 deg about X: maps C to glTF's Y-up
CAMERA_ROTATION = [0, 0.70710678, 0.70710678, 0]  # 180 deg about (0,1,1): looks along -Y, +Z up

_FLOAT, _UINT, _ARRAY_BUFFER, _ELEMENT_BUFFER = 5126, 5125, 34962, 34963


def _wall(a, b, z0, z1):
    """Quad above the segment a -> b, a and b being (x, y). The room is on the right of a -> b, so it faces in."""
    return [(*a, z0), (*b, z0), (*b, z1), (*a, z1)]


_W, _D, _H = ROOM
_X0, _X1, _Z0, _Z1 = WINDOW
_G = GROUND_SIDE_M / 2
# Each part is one node: a list of quads, corners counter-clockwise seen from the side they face.
_PARTS = {
    "floor": [[(0, 0, 0), (_W, 0, 0), (_W, _D, 0), (0, _D, 0)]],
    "ceiling": [[(0, 0, _H), (0, _D, _H), (_W, _D, _H), (_W, 0, _H)]],
    "walls": [
        _wall((0, 0), (0, _D), 0, _H), _wall((0, _D), (_W, _D), 0, _H), _wall((_W, _D), (_W, 0), 0, _H),
        # the south wall around the window opening
        _wall((_X0, 0), (0, 0), 0, _H), _wall((_W, 0), (_X1, 0), 0, _H),
        _wall((_X1, 0), (_X0, 0), 0, _Z0), _wall((_X1, 0), (_X0, 0), _Z1, _H),
    ],
    "glass": [_wall((_X1, 0), (_X0, 0), _Z0, _Z1)],
    "ground": [[(-_G, -_G, GROUND_TOP_M), (_G, -_G, GROUND_TOP_M), (_G, _G, GROUND_TOP_M), (-_G, _G, GROUND_TOP_M)]],
}
TRIANGLES = 2 * sum(len(quads) for quads in _PARTS.values())  # of a default package (glass included)


def pack_glb(document: dict, binary: bytes) -> bytes:
    """GLB container: 12-byte header, JSON chunk (space padded), BIN chunk (zero padded)."""
    text = json.dumps(document, separators=(",", ":")).encode("utf-8")
    text += b" " * (-len(text) % 4)
    binary += bytes(-len(binary) % 4)
    chunks = struct.pack("<II", len(text), 0x4E4F534A) + text + struct.pack("<II", len(binary), 0x004E4942) + binary
    return struct.pack("<III", 0x46546C67, 2, 12 + len(chunks)) + chunks


FLOOR_DAMAGES = ("normals", "uvs", "indices")  # what damage_floor can do


def damage_floor(glb: bytes, damage: str) -> bytes:
    """A package's `.glb` with the floor's arrays made to disagree, as a damaged file whose hash was updated can (R8):
    "normals" and "uvs" give NORMAL and TEXCOORD_0 one entry fewer than POSITION; "indices" makes the floor's first
    index point one past its last vertex."""
    document, binary = split_chunks(glb)
    binary = bytearray(binary)
    (floor,) = [node for node in document["nodes"] if node.get("name") == "floor"]
    (prim,) = document["meshes"][floor["mesh"]]["primitives"]
    accessors = document["accessors"]
    if damage in ("normals", "uvs"):
        accessors[prim["attributes"]["NORMAL" if damage == "normals" else "TEXCOORD_0"]]["count"] -= 1
    elif damage == "indices":
        indices = accessors[prim["indices"]]
        offset = document["bufferViews"][indices["bufferView"]]["byteOffset"] + indices.get("byteOffset", 0)
        struct.pack_into("<I", binary, offset, accessors[prim["attributes"]["POSITION"]]["count"])  # _UINT indices
    else:
        raise ValueError(f"unknown damage {damage!r}, not one of {FLOOR_DAMAGES}")
    return pack_glb(document, bytes(binary))


class _Gltf:
    """The glTF document and its binary chunk, built one piece at a time."""

    def __init__(self):
        self.doc = {"asset": {"version": "2.0", "generator": "sunroom fixturegen"}, "scene": 0, "scenes": [{"nodes": [0]}]}
        self.data = bytearray()
        self.add("nodes", {"name": "SH3D_world", "rotation": ROOT_ROTATION, "children": []})

    def add(self, key: str, item: dict) -> int:
        self.doc.setdefault(key, []).append(item)
        return len(self.doc[key]) - 1

    def node(self, **fields) -> int:
        index = self.add("nodes", fields)
        self.doc["nodes"][0]["children"].append(index)
        return index

    def view(self, payload: bytes, **fields) -> int:
        self.data += bytes(-len(self.data) % 4)
        index = self.add("bufferViews", {"buffer": 0, "byteOffset": len(self.data), "byteLength": len(payload), **fields})
        self.data += payload
        return index

    def accessor(self, view: int, component_type: int, kind: str, count: int, **fields) -> int:
        return self.add("accessors", {"bufferView": view, "componentType": component_type, "type": kind,
                                      "count": count, **fields})

    def part(self, name: str, quads: list, material: int, uvs: bool = False) -> int:
        """A node with one mesh of these quads. Positions and normals are interleaved (byteStride 24)."""
        corners = np.array(quads, dtype=np.float32).reshape(-1, 4, 3)
        edges = np.cross((corners[:, 1] - corners[:, 0]).astype(np.float64), (corners[:, 2] - corners[:, 0]).astype(np.float64))
        normals = np.repeat(edges / np.linalg.norm(edges, axis=1, keepdims=True), 4, axis=0).astype(np.float32)
        positions = corners.reshape(-1, 3)
        vertices = self.view(np.hstack([positions, normals]).tobytes(), byteStride=24, target=_ARRAY_BUFFER)
        attributes = {
            "POSITION": self.accessor(vertices, _FLOAT, "VEC3", len(positions),
                                      min=positions.min(axis=0).tolist(), max=positions.max(axis=0).tolist()),
            "NORMAL": self.accessor(vertices, _FLOAT, "VEC3", len(positions), byteOffset=12),
        }
        if uvs:  # the floor maps 0..1 across the room
            uv = (positions[:, :2] / np.array(ROOM[:2], dtype=np.float32)).astype("<f4")
            attributes["TEXCOORD_0"] = self.accessor(self.view(uv.tobytes(), target=_ARRAY_BUFFER), _FLOAT, "VEC2", len(uv))
        indices = (np.arange(len(corners), dtype="<u4")[:, None] * 4 + np.array([0, 1, 2, 0, 2, 3], dtype="<u4")).ravel()
        accessor = self.accessor(self.view(indices.tobytes(), target=_ELEMENT_BUFFER), _UINT, "SCALAR", len(indices))
        mesh = self.add("meshes", {"primitives": [{"attributes": attributes, "indices": accessor, "material": material}]})
        return self.node(name=name, mesh=mesh)


def _png() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (2, 2), (200, 60, 40)).save(out, format="PNG")
    return out.getvalue()


def _material(name: str, colour: list, **pbr) -> dict:
    return {"name": name, "pbrMetallicRoughness": {"baseColorFactor": colour, "metallicFactor": 0, "roughnessFactor": 1, **pbr}}


def _mullion_quads(columns: int, rows: int) -> list:
    """Bars MULLION_M wide on the lines that cut the window into `columns` x `rows` equal panes, facing the room."""
    quads = []
    for k in range(1, columns):
        x = _X0 + k * (_X1 - _X0) / columns
        quads.append(_wall((x + MULLION_M / 2, MULLION_Y), (x - MULLION_M / 2, MULLION_Y), _Z0, _Z1))
    for k in range(1, rows):
        z = _Z0 + k * (_Z1 - _Z0) / rows
        quads.append(_wall((_X1, MULLION_Y), (_X0, MULLION_Y), z - MULLION_M / 2, z + MULLION_M / 2))
    return quads


def make_package(folder: Path, *, glass=True, point_light=True, sun=True, texture=None,
                 width=WIDTH, height=HEIGHT, unlit_panel=False, sky_texture=None, glass_colour=(1, 1, 1),
                 mullions=None) -> Path:
    """Write room.glb and room.sh3d_render.json into `folder` (created if missing); return the JSON path.

    `texture` is None (untextured floor), b"png" (a real 2 x 2 PNG) or any other bytes, e.g.
    b"corrupt", embedded as they are. The glass quad is transmissive with the default IOR (TH-12).
    `unlit_panel` adds a quad of colour PANEL_COLOUR with `KHR_materials_unlit` (as the exporter writes it), 1 m in front
    of the window wall and facing the camera; it is not part of TRIANGLES. `sky_texture` (PNG bytes, an equirectangular
    map) becomes glTF image of its own, used by no texture, and `sky.mode` "texture" at `sky.textureGain`, by day and at
    night, as the exporter writes it. `glass_colour` is the glass's base colour (linear: what it passes per channel).
    `mullions` (columns, rows) puts a grid of dark bars MULLION_M wide just in front of the glass, cutting the window
    into that many equal panes (the window is 2 m x 1.1 m; at 128 x 96 a metre is about 30 px there); not part of
    TRIANGLES.
    """
    config = load_config()
    units, draft = config.tunables["lightUnits"], config.tunables["presets"]["draft"]
    gltf, used = _Gltf(), []

    floor = _material("floor", [0.5, 0.5, 0.5, 1])
    if texture is not None:
        image = gltf.add("images", {"bufferView": gltf.view(_png() if texture == b"png" else texture), "mimeType": "image/png"})
        floor["pbrMetallicRoughness"]["baseColorTexture"] = {"index": gltf.add("textures", {"source": image})}
    materials = {
        "floor": gltf.add("materials", floor),
        "paint": gltf.add("materials", _material("paint", [0.8, 0.8, 0.8, 1])),
        "ground": gltf.add("materials", _material("ground", GROUND_COLOR + [1])),
    }
    if glass:
        used += ["KHR_materials_transmission", "KHR_materials_ior"]
        materials["glass"] = gltf.add("materials", {
            **_material("glass", [*map(float, glass_colour), 1], roughnessFactor=0),
            "extensions": {"KHR_materials_transmission": {"transmissionFactor": 1},
                           "KHR_materials_ior": {"ior": config.thresholds["TH-12"]["value"]}},
        })

    which = {"floor": "floor", "ceiling": "paint", "walls": "paint", "glass": "glass", "ground": "ground"}
    nodes = {name: gltf.part(name, quads, materials[which[name]], uvs=name == "floor")
             for name, quads in _PARTS.items() if name != "glass" or glass}
    if mullions:
        frame = gltf.add("materials", _material("frame", MULLION_COLOUR + [1]))
        nodes["mullions"] = gltf.part("mullions", _mullion_quads(*mullions), frame)
    if unlit_panel:
        used.append("KHR_materials_unlit")
        screen = {**_material("screen", PANEL_COLOUR + [1]), "extensions": {"KHR_materials_unlit": {}},
                  "extras": {"sh3d": {"kind": "unlit"}}}
        x0, x1, z0, z1 = PANEL
        nodes["panel"] = gltf.part("panel", [_wall((x1, PANEL_Y), (x0, PANEL_Y), z0, z1)], gltf.add("materials", screen))

    power_W = units["kPoint_W"] * SH3D_POWER ** 2
    if point_light:
        used.append("KHR_lights_punctual")
        candela = power_W * units["luminousEfficacy_lm_per_W"] / (4 * math.pi)
        light = {"type": "point", "color": [1, 1, 1], "intensity": candela}
        gltf.doc["extensions"] = {"KHR_lights_punctual": {"lights": [light]}}
        nodes["lamp"] = gltf.node(name="lamp", translation=list(LAMP), extensions={"KHR_lights_punctual": {"light": 0}})

    yfov = 2 * math.atan(math.tan(math.radians(HORIZONTAL_FOV_DEG) / 2) * height / width)
    perspective = {"yfov": yfov, "aspectRatio": width / height, "znear": 0.01}
    camera = gltf.add("cameras", {"type": "perspective", "perspective": perspective})
    nodes["camera"] = gltf.node(name="camera", camera=camera, translation=list(CAMERA), rotation=CAMERA_ROTATION)

    sky = None
    if sky_texture is not None:
        image = gltf.add("images", {"bufferView": gltf.view(sky_texture), "mimeType": "image/png"})
        sky = {"mode": "texture", "texture": {"image": image, "xOffset": 0.0, "mirroredBelowHorizon": True,
                                              "gain": config.tunables["sky"]["textureGain"]}}

    if used:
        gltf.doc["extensionsUsed"] = sorted(used)
    gltf.doc["buffers"] = [{"byteLength": len(gltf.data)}]
    glb = pack_glb(gltf.doc, bytes(gltf.data))

    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "room.glb").write_bytes(glb)
    render = _render_json(units, draft, nodes, hashlib.sha256(glb).hexdigest(), power_W, width, height, sun, point_light,
                          sky)
    path = folder / "room.sh3d_render.json"
    path.write_text(json.dumps(render, indent=2), encoding="utf-8")
    return path


def _render_json(units, draft, nodes, sha256, power_W, width, height, sun, point_light, sky=None) -> dict:
    elevation = 60.0 if sun else -30.0  # degrees; the sun shines in through the south window
    objects = [("sh3d:ground", "ground", ["ground"]), ("room-1", "room", ["floor", "ceiling"]), ("wall-1", "wall", ["walls"]),
               ("window-1", "furniture", ["glass"]), ("window-2", "furniture", ["mullions"]),
               ("pieceOfFurniture-lamp-1", "light", ["lamp"]),
               ("pieceOfFurniture-panel-1", "furniture", ["panel"])]
    return {
        "contractVersion": "0.1.0",
        "units": {"length": "m", "up": "+Z", "handedness": "right"},
        "gltf": {"uri": "room.glb", "sha256": sha256, "rootNode": 0},
        "source": {"application": "Sweet Home 3D", "applicationVersion": "7.6.1", "homeVersion": 7400,
                   "plugin": {"name": "fixturegen", "version": "0.1.0"}, "exportedAt": "2026-11-17T00:00:00Z",
                   "homeName": "fixture"},
        "image": {"width": width, "height": height},
        "camera": {
            "kind": "observer", "lens": "pinhole", "node": nodes["camera"],
            "position": list(CAMERA), "forward": [0, -1, 0], "up": [0, 0, 1], "horizontalFov_deg": HORIZONTAL_FOV_DEG,
            "sh3d": {"x_cm": CAMERA[0] * 100, "y_cm": -CAMERA[1] * 100, "z_cm": CAMERA[2] * 100, "yaw_rad": 0, "pitch_rad": 0,
                     "fieldOfView_rad": math.radians(HORIZONTAL_FOV_DEG)},
        },
        "environment": {
            "compass": {"latitude_deg": 31.95, "longitude_deg": 35.93, "northDirection_deg": 0, "timeZone": "Asia/Amman",
                        "localDateTime": "2026-06-21T14:00:00" if sun else "2026-06-21T23:00:00"},
            "sun": {"enabled": sun, "direction": [0, -math.cos(math.radians(elevation)), math.sin(math.radians(elevation))],
                    "elevation_deg": elevation, "azimuth_deg": 180, "turbidity": 6, "gain": 1, "tint": [1, 1, 1]},
            "sky": sky or ({"mode": "physical", "groundAlbedo": [0.2, 0.2, 0.2]} if sun else {"mode": "none"}),
            "ground": {"node": nodes["ground"], "color": GROUND_COLOR, "textured": False, "topElevation_m": GROUND_TOP_M},
            "homeLightColor": [1, 1, 1],
        },
        "lights": {
            "calibration": {"model": "sunflow-parity-v1", "kPoint_W": units["kPoint_W"], "aRef_m2": units["aRef_m2"],
                            "kCeiling_W_per_m": units["kPoint_W"] * units["kCeilingFactor"],
                            "luminousEfficacy_lm_per_W": units["luminousEfficacy_lm_per_W"]},
            "point": [{"objectId": "pieceOfFurniture-lamp-1", "sourceIndex": 0, "node": nodes["lamp"], "position": list(LAMP),
                       "radius_m": LAMP_RADIUS_M, "power_W": power_W, "color": [1, 1, 1], "sh3dPower": SH3D_POWER}]
            if point_light else [],
            "mesh": [],
            "area": [],
        },
        "objects": [{"id": id_, "type": kind, "nodes": [nodes[n] for n in parts], "levelId": None, "name": None}
                    for id_, kind, parts in objects if all(n in nodes for n in parts)],
        "quality": {"preset": "draft", **draft, "denoise": True, "device": "auto"},
        "imagePipeline": {"tonemap": "auto", "exposure_EV": 0, "output": "sRGB"},
    }
