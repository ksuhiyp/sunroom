# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Test utility, not product code: writes a tiny scene-contract package (.glb + SH3D_render JSON).

The room is 4 x 4 x 2.5 m with its floor corner at the origin, walls facing inward, a window
opening in the south wall (y = 0) covered by a glass quad, one point light, and a ground plane
1 mm under the floor. Vertex data is in contract frame C under one SH3D_world root. `make_package(unlit_panel=True)`
adds an unlit panel (SH3D's "lighting disabled", contract section 5) between the camera and the window wall;
`make_package(sky_texture=png)` puts a sky picture (contract section 7, G11) in place of the physical sky;
`glass_colour` gives the glass a colour (SH3D's real window glass passes about 0.6), `mullions` a grid of bars in front of
it. `lamp_body` (one of LAMP_BODIES) gives the lamp a body of its own, `lamp_sources` more light sources inside it, and
`camera` another point of view (Plan 4: the lamp tests need a camera that sees the lamp and the floor under it).
"""
import hashlib
import io
import json
import math
import struct
from pathlib import Path
from typing import Callable

import numpy as np
from PIL import Image

from sunroom_render.config import load_config
from sunroom_render.glb import Primitive, split_chunks

ROOM = (4.0, 4.0, 2.5)  # X, Y, Z extents in metres
WINDOW = (1.0, 3.0, 0.9, 2.0)  # opening in the south wall: x0, x1, z0, z1
LAMP = (2.0, 2.0, 2.3)
LAMP_RADIUS_M = 0.0325  # SH3D's default light radius (docs/scene-contract.md section 8)
# The lamp planner's rules as they were fitted, before the settings review (BL-135) put `lamps.*` back at their defaults: the
# kind bars, the cover's primitive share, the sitting-on rule and the bulb sizing stay in the code, and the lamp tests
# (test_lamps, test_lamp_glow) read the shipped tunables with these values laid over them, so each rule stays covered.
FITTED_LAMPS = {"bareMissMin": 0.8, "coverGlassMin": 0.2, "coverPrimitiveShareMin": 0.01, "sitsOnGlows": 1,
                "bulbMeshRadiusFactor": 3.5, "bulbFraction": 0.5}
SH3D_POWER = 0.5  # SH3D's default light power
CAMERA = (2.0, 3.5, 1.5)  # looks south, along -Y, at the window wall
HORIZONTAL_FOV_DEG = 63.0
# A point of view for `make_package(camera=...)` that sees the lamp (2.0, 2.0, 2.3) and the floor under it, from the room's
# north side: the default camera's 63 degrees cannot hold both at 64 x 48.
LAMP_CAMERA = {"position": (2.0, 3.8, 1.3), "forward": (0.0, -1.8, -0.15), "fov_deg": 90.0}
# `make_package(mirror=True)`: a mirror on the south wall, just in front of the window and above it, facing the room. Seen
# from MIRROR_CAMERA, which stands between it and the lamp and looks at it, the lamp is behind the camera and in the mirror
MIRROR = (1.4, 2.6, 1.4, 2.4)  # x0, x1, z0, z1
MIRROR_Y = 0.05
MIRROR_COLOUR = [0.9, 0.9, 0.9]  # linear: what the mirror reflects per channel
# `make_package(mirror=True, mirror_wall="north")`: the camera stands in the room and looks north at the mirror, its back to
# the window, so the window's glass is seen in the mirror only (MT8, P2-10 Task 6c)
NORTH_MIRROR = (1.4, 2.6, 0.5, 2.4)  # x0, x1, z0, z1: low enough that the whole window shows in it
NORTH_MIRROR_CAMERA = {"position": (2.0, 2.0, 1.2), "forward": (0.0, 1.0, 0.0), "fov_deg": 63.0}
MIRROR_CAMERA = {"position": (2.0, 1.9, 1.4), "forward": (0.0, -1.0, 0.1), "fov_deg": 63.0}
WIDTH, HEIGHT = 64, 48
GROUND_SIDE_M, GROUND_TOP_M = 1e5, -0.001  # G3
PANEL = (1.2, 2.8, 0.8, 1.6)  # the unlit panel, facing the camera at y = PANEL_Y: x0, x1, z0, z1
PANEL_Y = 1.0
PANEL_COLOUR = [0.9, 0.3, 0.1]  # linear
MULLION_M = 0.07  # the width of a mullion bar (`make_package(mullions=...)`)
MULLION_Y = 0.01  # the bars stand this far in front of the glass, in the room
MULLION_COLOUR = [0.15, 0.08, 0.04]  # linear, a dark frame
# `make_package(light_panel=...)`: a white light panel (a `lights.mesh[]` entry) behind the default camera, near the north
# wall, facing the window: the window's glass reflects it into the left part of the pane (Plan 9, MT7: the glass's
# reflection over the painted sky); the right part of the pane reflects only the room
LIGHT_PANEL = (0.3, 1.6, 1.7, 2.4)  # x0, x1, z0, z1
LIGHT_PANEL_Y = 3.9
GROUND_COLOR = [0.3916, 0.0908, 0.0497]
SKY_GROUND_ALBEDO = [0.2, 0.2, 0.2]  # a physical sky's `groundAlbedo`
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

    def triangles(self, name: str, parts: list) -> int:
        """A node with one mesh of several triangle primitives, `parts` being (positions (N, 3), indices (M, 3), normals
        (N, 3), material) tuples. Positions and normals are interleaved (byteStride 24)."""
        primitives = []
        for positions, indices, normals, material in parts:
            positions = np.asarray(positions, dtype=np.float32)
            vertices = self.view(np.hstack([positions, np.asarray(normals, dtype=np.float32)]).tobytes(), byteStride=24,
                                 target=_ARRAY_BUFFER)
            attributes = {
                "POSITION": self.accessor(vertices, _FLOAT, "VEC3", len(positions),
                                          min=positions.min(axis=0).tolist(), max=positions.max(axis=0).tolist()),
                "NORMAL": self.accessor(vertices, _FLOAT, "VEC3", len(positions), byteOffset=12),
            }
            flat = np.asarray(indices, dtype="<u4").ravel()
            accessor = self.accessor(self.view(flat.tobytes(), target=_ELEMENT_BUFFER), _UINT, "SCALAR", len(flat))
            primitives.append({"attributes": attributes, "indices": accessor, "material": material})
        return self.node(name=name, mesh=self.add("meshes", {"primitives": primitives}))


# --- the lamp bodies of `make_package(lamp_body=...)`: each is built round LAMP, in frame C -------------------------------
LAMP_SUBDIVISIONS = 2  # an icosphere of 320 triangles
BEAD_RADIUS_M = 0.005  # the glass bead of the "...-bead" bodies: 1 cm across
BEAD_DISTANCE_M = 0.06  # how far from the source it hangs, on one of the lamp planner's rays
SOURCE_SPACING_M = 0.02  # `lamp_sources` sources stand this far apart, along X, centred on the lamp
TWO_GLOBES_HALF_GAP_M = 0.2  # the globes of "two-globes" are centred this far either side of LAMP along X
BULB_IN_BAND_RADIUS_M = 0.03  # the glass bulb of "bulb-in-band": 6 cm across, wholly inside the 8 cm band


def _icosphere(centre, radius: float, subdivisions: int = LAMP_SUBDIVISIONS, inward: bool = False):
    """(positions, indices, normals) of a closed icosphere, wound to face outward (inward: reversed) while its normals
    always point outward."""
    t = (1 + 5 ** 0.5) / 2
    vertices = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t),
                (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
    faces = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6),
             (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10),
             (8, 6, 7), (9, 8, 1)]
    vertices = [np.array(v, dtype=np.float64) / np.linalg.norm(v) for v in vertices]
    for _ in range(subdivisions):
        middles, finer = {}, []

        def middle(a, b):
            key = (min(a, b), max(a, b))
            if key not in middles:
                point = vertices[a] + vertices[b]
                vertices.append(point / np.linalg.norm(point))
                middles[key] = len(vertices) - 1
            return middles[key]

        for a, b, c in faces:
            ab, bc, ca = middle(a, b), middle(b, c), middle(c, a)
            finer += [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]
        faces = finer
    unit = np.array(vertices)
    indices = np.array(faces, dtype=np.uint32)
    return np.asarray(centre) + radius * unit, (indices[:, [0, 2, 1]] if inward else indices), unit


def _soup(triangles):
    """(positions, indices, normals) of loose triangles (M, 3, 3), each with its own three vertices and its flat normal."""
    triangles = np.asarray(triangles, dtype=np.float64)
    edges = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
    normals = np.repeat(edges / np.linalg.norm(edges, axis=1, keepdims=True), 3, axis=0)
    return triangles.reshape(-1, 3), np.arange(3 * len(triangles), dtype=np.uint32).reshape(-1, 3), normals


def _ring(centre, radius: float, z: float, segments: int):
    angles = np.linspace(0, 2 * math.pi, segments, endpoint=False)
    return np.stack([centre[0] + radius * np.cos(angles), centre[1] + radius * np.sin(angles), np.full(segments, z)], axis=1)


def _cylinder(centre, radius: float, z0: float, z1: float, segments: int = 48):
    """The side of an upright cylinder from z0 to z1, facing outward (triangles, (M, 3, 3))."""
    below, above = _ring(centre, radius, z0, segments), _ring(centre, radius, z1, segments)
    nxt = np.roll(np.arange(segments), -1)
    return np.concatenate([np.stack([below, below[nxt], above[nxt]], axis=1), np.stack([below, above[nxt], above], axis=1)])


def _disc(centre, radius: float, z: float, up: bool, segments: int = 48):
    """A flat disc at height z, facing up or down (triangles, (M, 3, 3))."""
    rim = _ring(centre, radius, z, segments)
    hub = np.tile([centre[0], centre[1], z], (segments, 1))
    fan = np.stack([hub, rim, rim[np.roll(np.arange(segments), -1)]], axis=1)
    return fan if up else fan[:, [0, 2, 1]]


def _box(lo, hi):
    """The six faces of an axis-aligned box, facing outward (triangles, (12, 3, 3))."""
    lo, hi = np.asarray(lo, dtype=np.float64), np.asarray(hi, dtype=np.float64)
    centre = (lo + hi) / 2
    triangles = []
    for axis in range(3):
        a, b = (axis + 1) % 3, (axis + 2) % 3
        for side in (lo, hi):
            corners = []
            for u, v in ((lo, lo), (hi, lo), (hi, hi), (lo, hi)):
                corner = side.copy()
                corner[a], corner[b] = u[a], v[b]
                corners.append(corner)
            for tri in ((0, 1, 2), (0, 2, 3)):
                triangle = np.array([corners[i] for i in tri])
                outward = np.cross(triangle[1] - triangle[0], triangle[2] - triangle[0]) @ (triangle.mean(axis=0) - centre)
                triangles.append(triangle if outward > 0 else triangle[[0, 2, 1]])
    return np.array(triangles)


def _bead():
    """A 1 cm glass bead on the direction of the lamp planner's ray closest to the horizontal, so exactly one ray hits it."""
    from sunroom_render.lamps import fib_sphere  # the one place the fixture needs the planner: where its rays go

    rays = fib_sphere(int(load_config().tunables["lamps"]["rays"]))
    direction = rays[np.argmin(np.abs(rays[:, 2]))]
    return ("glass", *_icosphere(np.array(LAMP) + BEAD_DISTANCE_M * direction, BEAD_RADIUS_M, 1))


def _body_glass():
    return [("glass", *_icosphere(LAMP, 0.08))], None


def _body_double_glass():
    return [("glass", *_icosphere(LAMP, 0.07)), ("glass", *_icosphere(LAMP, 0.08))], None


def _glass_opaque_parts():
    z = LAMP[2]
    return [("glass", *_soup(_cylinder(LAMP[:2], 0.08, z - 0.04, z + 0.04))),  # the side band: open at the top
            ("opaque", *_soup(_disc(LAMP[:2], 0.08, z - 0.04, up=True)))]  # the cap under it


def _shade_parts():
    z = LAMP[2]
    return [("opaque", *_soup(np.concatenate([_cylinder(LAMP[:2], 0.12, z - 0.03, z + 0.04),  # open 3 cm under the source
                                              _disc(LAMP[:2], 0.12, z + 0.04, up=False)])))]  # closed 4 cm over it


def _body_bare():
    x, y, z = LAMP
    return [("opaque", *_soup(_box((x - 0.01, y - 0.01, z - 0.165), (x + 0.01, y + 0.01, z - 0.015))))], None


def _body_sits_on():
    return [("opaque", *_icosphere(np.array(LAMP) - (0, 0, 0.024), 0.024))], None


def _body_two_globes():
    """Two separate glass globes, a source in the middle of each; the first is wound outward, the second inward."""
    a, b = np.array(LAMP) - (TWO_GLOBES_HALF_GAP_M, 0, 0), np.array(LAMP) + (TWO_GLOBES_HALF_GAP_M, 0, 0)
    return [("glass", *_icosphere(a, 0.08)), ("glass", *_icosphere(b, 0.08, inward=True))], [tuple(a), tuple(b)]


def _body_bulb_in_band():
    """The glass side band of "glass-opaque" with no cap, open at both ends, and a glass icosphere round the source inside
    it: the source's light leaves through the band (about 45 % of the rays: those within 27 degrees of the horizontal) and
    through the bulb alone at its top and bottom, so the bulb's glow is seen through the band from the side and directly
    from above and below, as the hanging light's bulb (Example7) is seen through its shade."""
    return [_glass_opaque_parts()[0], ("glass", *_icosphere(LAMP, BULB_IN_BAND_RADIUS_M))], None


# name -> a function giving (the body's parts, where its sources stand or None for `lamp_sources` along X). A part is
# (material, positions, indices, normals), the material "glass" (as the window's, in `lamp_glass_colour`) or "opaque";
# the parts of a body become the primitives of one mesh, in this order.
LAMP_BODIES: dict[str, Callable[[], tuple[list, list | None]]] = {
    "glass": _body_glass,  # a closed glass icosphere, r 0.08 m, round LAMP
    "double-glass": _body_double_glass,  # two concentric shells, r 0.07 and 0.08
    "glass-opaque": lambda: (_glass_opaque_parts(), None),  # a glass side band plus an opaque bottom cap, open at the top
    "bulb-in-band": _body_bulb_in_band,  # the glass-opaque band with no cap, open at both ends, plus a glass icosphere, r 0.03, round LAMP
    "shade": lambda: (_shade_parts(), None),  # an opaque cylinder, r 0.12, open at the bottom, closed at the top
    "bare": _body_bare,  # an opaque 2 x 2 x 15 cm stick whose top is 1.5 cm under the source
    "sits-on": _body_sits_on,  # an opaque sphere, r 0.024, whose surface passes through the source
    "two-globes": _body_two_globes,  # two separate glass globes with a source in each (`lamp_sources` must be 2)
    "shade-bead": lambda: ([*_shade_parts(), _bead()], None),  # the shade with a glass bead hit by one ray in 200
    "glass-opaque-bead": lambda: ([*_glass_opaque_parts(), _bead()], None),  # likewise inside the glass-opaque lamp
}


def turned(pkg, primitive, every=1):
    """`pkg` with every `every`-th triangle of `primitive` turned inside out (winding reversed, and, for every=1, its
    vertex normals too): a lamp modelled inside out, or one with a few triangles wound the wrong way. In memory only."""
    prim = pkg.gltf.primitives[primitive]
    indices = np.array(prim.indices, copy=True)
    indices[::every] = indices[::every][:, [0, 2, 1]]
    normals = None if prim.normals is None else (-prim.normals if every == 1 else prim.normals)
    pkg.gltf.primitives[primitive] = Primitive(prim.positions, normals, prim.uvs, indices, prim.material, prim.node)
    return pkg


def lamp_sources_at(body: str | None, count: int = 1) -> list:
    """Where the sources of a lamp stand: `count` in a row along X, SOURCE_SPACING_M apart and centred on LAMP, or the
    places the body names for itself."""
    named = None if body is None else LAMP_BODIES[body]()[1]
    if named is not None:
        if count != len(named):
            raise ValueError(f"lamp body {body!r} has {len(named)} sources, not lamp_sources={count}")
        return [tuple(p) for p in named]
    return [(LAMP[0] + (k - (count - 1) / 2) * SOURCE_SPACING_M, LAMP[1], LAMP[2]) for k in range(count)]


def _add_lamp_body(gltf: "_Gltf", nodes: dict, body: str, glass_colour, config, shift=None) -> list:
    """Adds the body's materials and its mesh, node "lampbody", to `gltf`, every vertex moved by `shift` (None: where the
    body is built, round LAMP); returns the glTF extensions it uses."""
    parts, _ = LAMP_BODIES[body]()
    if shift is not None:
        parts = [(kind, np.asarray(positions) + shift, indices, normals) for kind, positions, indices, normals in parts]
    materials = {
        "glass": gltf.add("materials", {
            **_material("lampglass", [*map(float, glass_colour), 1], roughnessFactor=0),
            "extensions": {"KHR_materials_transmission": {"transmissionFactor": 1},
                           "KHR_materials_ior": {"ior": config.thresholds["TH-12"]["value"]}}}),
        "opaque": gltf.add("materials", _material("lampshade", [0.8, 0.8, 0.8, 1])),
    }
    nodes["lampbody"] = gltf.triangles("lampbody", [(pos, idx, nor, materials[kind]) for kind, pos, idx, nor in parts])
    return ["KHR_materials_transmission", "KHR_materials_ior"]


def _look_rotation(forward) -> list:
    """The quaternion (x, y, z, w) of a glTF camera node that looks along `forward` with +Z up (frame C)."""
    forward = np.asarray(forward, dtype=np.float64) / np.linalg.norm(forward)
    right = np.cross(forward, (0, 0, 1))
    if np.linalg.norm(right) < 1e-9:
        raise ValueError("a camera cannot look straight up or down")
    right /= np.linalg.norm(right)
    m = np.column_stack([right, np.cross(right, forward), -forward])  # the camera's x, y, z axes: right, up, back
    trace = m[0, 0] + m[1, 1] + m[2, 2]
    if trace > 0:  # Shepperd's method: the largest of w, x, y, z first, for accuracy
        s = 2 * math.sqrt(1 + trace)
        x, y, z, w = (m[2, 1] - m[1, 2]) / s, (m[0, 2] - m[2, 0]) / s, (m[1, 0] - m[0, 1]) / s, s / 4
    elif m[0, 0] > m[1, 1] and m[0, 0] > m[2, 2]:
        s = 2 * math.sqrt(1 + m[0, 0] - m[1, 1] - m[2, 2])
        x, y, z, w = s / 4, (m[0, 1] + m[1, 0]) / s, (m[0, 2] + m[2, 0]) / s, (m[2, 1] - m[1, 2]) / s
    elif m[1, 1] > m[2, 2]:
        s = 2 * math.sqrt(1 + m[1, 1] - m[0, 0] - m[2, 2])
        x, y, z, w = (m[0, 1] + m[1, 0]) / s, s / 4, (m[1, 2] + m[2, 1]) / s, (m[0, 2] - m[2, 0]) / s
    else:
        s = 2 * math.sqrt(1 + m[2, 2] - m[0, 0] - m[1, 1])
        x, y, z, w = (m[0, 2] + m[2, 0]) / s, (m[1, 2] + m[2, 1]) / s, s / 4, (m[1, 0] - m[0, 1]) / s
    return [float(x), float(y), float(z), float(w)]


def _view(camera: dict | None) -> dict:
    """The camera's pose as the package carries it: `camera` is None (CAMERA looking south, as always) or a dict with
    `position` (x, y, z), `forward` (a direction; +Z is up) and optionally `fov_deg` (horizontal)."""
    if camera is None:
        return {"position": list(CAMERA), "forward": [0, -1, 0], "up": [0, 0, 1], "yaw": 0, "pitch": 0,
                "fov": HORIZONTAL_FOV_DEG, "rotation": CAMERA_ROTATION}
    forward = np.asarray(camera["forward"], dtype=np.float64)
    forward /= np.linalg.norm(forward)
    rotation = _look_rotation(forward)
    right = np.cross(forward, (0, 0, 1))
    up = np.cross(right / np.linalg.norm(right), forward)
    return {"position": [float(c) for c in camera["position"]], "forward": forward.tolist(), "up": up.tolist(),
            "yaw": math.atan2(-forward[0], -forward[1]), "pitch": -math.asin(forward[2]),
            "fov": float(camera.get("fov_deg", HORIZONTAL_FOV_DEG)), "rotation": rotation}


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
                 mullions=None, lamp_body=None, lamp_glass_colour=(1, 1, 1), lamp_power_W=None, lamp_sources=1,
                 camera=None, mirror=False, lamp_at=None, lens="pinhole", lens_radius_m=0.01,
                 focus_distance_m=2.5, window_glass=False, light_panel=None, mirror_wall="south") -> Path:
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

    `lamp_body` (a key of LAMP_BODIES, None: the light has none) builds a body round the light, a glTF mesh of its own
    (node "lampbody"), and the lamp object's `nodes` become ["lamp", "lampbody"]. Its glass is the window's kind in
    `lamp_glass_colour` (what it passes per channel); its opaque parts are matte grey. `lamp_sources` light sources stand
    in it (`lamp_sources_at()` says where), each of `lamp_power_W` watts (None: the default light's), in white. `camera`
    (None: CAMERA looking south) is a dict `{"position": (x, y, z), "forward": (x, y, z), "fov_deg": horizontal}`, `fov_deg`
    optional: the lamp tests use it to see the lamp and the floor under it. Lamp fixtures are night fixtures (`sun=False`);
    the default package is the same with or without these options. `mirror` puts a mirror (`extras.sh3d.kind` "mirror",
    MIRROR_COLOUR) MIRROR_Y in front of the south wall over MIRROR, facing the room: from MIRROR_CAMERA it shows the lamp
    behind the camera; it is not part of TRIANGLES. `mirror_wall` "north" puts it MIRROR_Y in front of the north wall
    instead, over NORTH_MIRROR (a full-length mirror), facing the window across the room: from NORTH_MIRROR_CAMERA, which
    looks north, the window is seen in it only. `lamp_at` (None: LAMP) is where the lamp stands, (x, y, z): the light,
    its sources and its body move together by `lamp_at - LAMP`, and the package is otherwise the same; None writes the
    package as it always was. `lens` (the contract's `camera.lens`: "pinhole", "normal", "fisheye" or "spherical") is
    written as it is, and `camera.dof` with `lens_radius_m` and `focus_distance_m` for "normal" only (the schema's rule);
    the image shape is `width` x `height` whatever the lens: a Spherical package is 2:1 when the caller says so
    (`width=64, height=32`, TH-25). `window_glass` flags the window's glass as the exporter flags the glass of a door or
    window (`extras.sh3d` `kind` "glass", `windowGlass` true; plugin 0.4.2, EX2); False writes the package as it always was.
    `light_panel` (watts, None: none) adds a white light panel over LIGHT_PANEL at LIGHT_PANEL_Y facing the window, a mesh
    light of that power (`lights.mesh[]`), seen by the camera; it is not part of TRIANGLES.
    """
    if lamp_body is not None and lamp_body not in LAMP_BODIES:
        raise ValueError(f"unknown lamp body {lamp_body!r}, not one of {sorted(LAMP_BODIES)}")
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
            **({"extras": {"sh3d": {"kind": "glass", "windowGlass": True}}} if window_glass else {}),
        })

    which = {"floor": "floor", "ceiling": "paint", "walls": "paint", "glass": "glass", "ground": "ground"}
    nodes = {name: gltf.part(name, quads, materials[which[name]], uvs=name == "floor")
             for name, quads in _PARTS.items() if name != "glass" or glass}
    if mullions:
        frame = gltf.add("materials", _material("frame", MULLION_COLOUR + [1]))
        nodes["mullions"] = gltf.part("mullions", _mullion_quads(*mullions), frame)
    if mirror:
        glazing = gltf.add("materials", {**_material("mirror", MIRROR_COLOUR + [1], metallicFactor=1, roughnessFactor=0),
                                         "extras": {"sh3d": {"kind": "mirror"}}})
        x0, x1, z0, z1 = MIRROR
        if mirror_wall == "south":
            quad = _wall((x1, MIRROR_Y), (x0, MIRROR_Y), z0, z1)
        else:
            x0, x1, z0, z1 = NORTH_MIRROR
            quad = _wall((x0, _D - MIRROR_Y), (x1, _D - MIRROR_Y), z0, z1)
        nodes["mirror"] = gltf.part("mirror", [quad], glazing)
    if unlit_panel:
        used.append("KHR_materials_unlit")
        screen = {**_material("screen", PANEL_COLOUR + [1]), "extensions": {"KHR_materials_unlit": {}},
                  "extras": {"sh3d": {"kind": "unlit"}}}
        x0, x1, z0, z1 = PANEL
        nodes["panel"] = gltf.part("panel", [_wall((x1, PANEL_Y), (x0, PANEL_Y), z0, z1)], gltf.add("materials", screen))

    if light_panel is not None:
        x0, x1, z0, z1 = LIGHT_PANEL
        panel_material = gltf.add("materials", {**_material("lightpanel", [1, 1, 1, 1]), "emissiveFactor": [1, 1, 1]})
        nodes["lightpanel"] = gltf.part("lightpanel", [_wall((x0, LIGHT_PANEL_Y), (x1, LIGHT_PANEL_Y), z0, z1)],
                                        panel_material)

    power_W = units["kPoint_W"] * SH3D_POWER ** 2 if lamp_power_W is None else float(lamp_power_W)
    shift = None if lamp_at is None else np.asarray(lamp_at, dtype=np.float64) - np.asarray(LAMP, dtype=np.float64)
    sources = []  # (node name, position) of each light source of the lamp
    if point_light:
        used.append("KHR_lights_punctual")
        candela = power_W * units["luminousEfficacy_lm_per_W"] / (4 * math.pi)
        light = {"type": "point", "color": [1, 1, 1], "intensity": candela}
        gltf.doc["extensions"] = {"KHR_lights_punctual": {"lights": [light]}}
        if lamp_body is not None:
            used += _add_lamp_body(gltf, nodes, lamp_body, lamp_glass_colour, config, shift)
        for k, position in enumerate(lamp_sources_at(lamp_body, lamp_sources)):
            if shift is not None:
                position = tuple(float(c + d) for c, d in zip(position, shift))
            name = "lamp" if k == 0 else f"lamp{k}"
            nodes[name] = gltf.node(name=name, translation=list(position), extensions={"KHR_lights_punctual": {"light": 0}})
            sources.append((name, position))

    view = _view(camera)
    yfov = 2 * math.atan(math.tan(math.radians(view["fov"]) / 2) * height / width)
    perspective = {"yfov": yfov, "aspectRatio": width / height, "znear": 0.01}
    camera_index = gltf.add("cameras", {"type": "perspective", "perspective": perspective})
    nodes["camera"] = gltf.node(name="camera", camera=camera_index, translation=view["position"], rotation=view["rotation"])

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
    sh3d_power = SH3D_POWER if lamp_power_W is None else min(1.0, math.sqrt(power_W / units["kPoint_W"]))
    render = _render_json(units, draft, nodes, hashlib.sha256(glb).hexdigest(), power_W, width, height, sun, point_light,
                          sky, sources, sh3d_power, view, lens, lens_radius_m, focus_distance_m)
    if light_panel is not None:
        x0, x1, z0, z1 = LIGHT_PANEL
        render["lights"]["mesh"] = [{"objectId": "pieceOfFurniture-lightpanel-1", "node": nodes["lightpanel"],
                                     "material": panel_material, "area_m2": (x1 - x0) * (z1 - z0),
                                     "power_W": float(light_panel), "color": [1, 1, 1], "visibleToCamera": True,
                                     "sh3dPower": SH3D_POWER}]
        render["objects"].append({"id": "pieceOfFurniture-lightpanel-1", "type": "light", "nodes": [nodes["lightpanel"]],
                                  "levelId": None, "name": None})
    path = folder / "room.sh3d_render.json"
    path.write_text(json.dumps(render, indent=2), encoding="utf-8")
    return path


def sun_at(render: dict, elevation_deg: float) -> dict:
    """Puts the sun of a loaded `SH3D_render` document at `elevation_deg`, the way the exporter writes it (Plan 6:
    the sky tests need a package at any sun height); returns `render`. `environment.sun` gets `direction` [0, -cos e,
    sin e] (the sun shines in through the south window, as the default package's does), `elevation_deg` e and `enabled`
    = sin e above TH-11 (`SunSky.java:65` compares the sine, not the angle). A physical sky is the sky of a sun that is on,
    and no sky that of one that is off (`SunSky.java:82`), so `sky.mode` becomes "physical" (keeping a `groundAlbedo`
    it has, else SKY_GROUND_ALBEDO) or "none"; a sky picture ("texture") stays whatever the sun does."""
    e = math.radians(elevation_deg)
    environment = render["environment"]
    sun = environment["sun"]
    sun["direction"] = [0, -math.cos(e), math.sin(e)]
    sun["elevation_deg"] = float(elevation_deg)
    sun["enabled"] = math.sin(e) > load_config().thresholds["TH-11"]["value"]
    sky = environment["sky"]
    if sky["mode"] != "texture":
        albedo = sky.get("groundAlbedo", SKY_GROUND_ALBEDO)
        environment["sky"] = {"mode": "physical", "groundAlbedo": list(albedo)} if sun["enabled"] else {"mode": "none"}
    return render


def _render_json(units, draft, nodes, sha256, power_W, width, height, sun, point_light, sky=None, sources=None,
                 sh3d_power=SH3D_POWER, view=None, lens="pinhole", lens_radius_m=0.01, focus_distance_m=2.5) -> dict:
    """The `SH3D_render` document. `sources` is a list of (node name, position) of the point lights (None: the one at LAMP
    when `point_light`), `view` what `_view` returns (None: the default camera), `lens` the camera's lens (with a `dof` of
    `lens_radius_m` and `focus_distance_m` for "normal" only). `render-core/tools/make_vram_hog.py` calls this with the
    first nine arguments."""
    if sources is None:
        sources = [("lamp", LAMP)] if point_light else []
    view = _view(None) if view is None else view
    elevation = 60.0 if sun else -30.0  # degrees; the sun shines in through the south window
    objects = [("sh3d:ground", "ground", ["ground"]), ("room-1", "room", ["floor", "ceiling"]), ("wall-1", "wall", ["walls"]),
               ("window-1", "furniture", ["glass"]), ("window-2", "furniture", ["mullions"]),
               ("pieceOfFurniture-lamp-1", "light", ["lamp", "lampbody"] if "lampbody" in nodes else ["lamp"]),
               ("pieceOfFurniture-panel-1", "furniture", ["panel"]), ("pieceOfFurniture-mirror-1", "furniture", ["mirror"])]
    return {
        "contractVersion": "0.1.0",
        "units": {"length": "m", "up": "+Z", "handedness": "right"},
        "gltf": {"uri": "room.glb", "sha256": sha256, "rootNode": 0},
        "source": {"application": "Sweet Home 3D", "applicationVersion": "7.6.1", "homeVersion": 7400,
                   "plugin": {"name": "fixturegen", "version": "0.1.0"}, "exportedAt": "2026-11-17T00:00:00Z",
                   "homeName": "fixture"},
        "image": {"width": width, "height": height},
        "camera": {
            "kind": "observer", "lens": lens, "node": nodes["camera"],
            "position": view["position"], "forward": view["forward"], "up": view["up"], "horizontalFov_deg": view["fov"],
            **({"dof": {"focusDistance_m": focus_distance_m, "lensRadius_m": lens_radius_m}} if lens == "normal" else {}),
            "sh3d": {"x_cm": view["position"][0] * 100, "y_cm": -view["position"][1] * 100, "z_cm": view["position"][2] * 100,
                     "yaw_rad": view["yaw"], "pitch_rad": view["pitch"], "fieldOfView_rad": math.radians(view["fov"])},
        },
        "environment": {
            "compass": {"latitude_deg": 31.95, "longitude_deg": 35.93, "northDirection_deg": 0, "timeZone": "Asia/Amman",
                        "localDateTime": "2026-06-21T14:00:00" if sun else "2026-06-21T23:00:00"},
            "sun": {"enabled": sun, "direction": [0, -math.cos(math.radians(elevation)), math.sin(math.radians(elevation))],
                    "elevation_deg": elevation, "azimuth_deg": 180, "turbidity": 6, "gain": 1, "tint": [1, 1, 1]},
            "sky": sky or ({"mode": "physical", "groundAlbedo": list(SKY_GROUND_ALBEDO)} if sun else {"mode": "none"}),
            "ground": {"node": nodes["ground"], "color": GROUND_COLOR, "textured": False, "topElevation_m": GROUND_TOP_M},
            "homeLightColor": [1, 1, 1],
        },
        "lights": {
            "calibration": {"model": "sunflow-parity-v1", "kPoint_W": units["kPoint_W"], "aRef_m2": units["aRef_m2"],
                            "kCeiling_W_per_m": units["kPoint_W"] * units["kCeilingFactor"],
                            "luminousEfficacy_lm_per_W": units["luminousEfficacy_lm_per_W"]},
            "point": [{"objectId": "pieceOfFurniture-lamp-1", "sourceIndex": k, "node": nodes[name], "position": list(position),
                       "radius_m": LAMP_RADIUS_M, "power_W": power_W, "color": [1, 1, 1], "sh3dPower": sh3d_power}
                      for k, (name, position) in enumerate(sources)],
            "mesh": [],
            "area": [],
        },
        "objects": [{"id": id_, "type": kind, "nodes": [nodes[n] for n in parts], "levelId": None, "name": None}
                    for id_, kind, parts in objects if all(n in nodes for n in parts)],
        "quality": {"preset": "draft", **draft, "denoise": True, "device": "auto"},
        "imagePipeline": {"tonemap": "auto", "exposure_EV": 0, "output": "sRGB"},
    }
