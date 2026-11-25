# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Reads the `.glb` of a scene-contract package (docs/scene-contract.md section 2 to 4).

Vertex data under the root node is already in the contract frame C (metres, Z-up); the root's own
transform only turns C into glTF's Y-up for viewers, so it is dropped here, never applied.
"""
import json
import struct
from dataclasses import dataclass
from pathlib import Path

import numpy as np

_MAGIC = 0x46546C67  # "glTF"
_JSON_CHUNK = 0x4E4F534A
_BIN_CHUNK = 0x004E4942
_TRIANGLES = 4  # glTF primitive mode; absent means 4 too

_FLOAT = 5126
_COMPONENT_TYPES = {5120: "i1", 5121: "u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", _FLOAT: "<f4"}
_COMPONENTS = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


class GlbError(ValueError):
    """The file is not a `.glb` this reader understands."""


@dataclass
class Primitive:
    positions: np.ndarray  # (N, 3) float32, frame C
    normals: np.ndarray | None  # (N, 3) float32, unit length, frame C
    uvs: np.ndarray | None  # (N, 2) float32, glTF convention (v down)
    indices: np.ndarray  # (M, 3) uint32
    material: int | None
    node: int  # index of the glTF node that carries the mesh


def area(prim: Primitive) -> float:
    """The total area, in m2, of the triangles of `prim` (frame C); each triangle counts once, as the exporter's does."""
    corners = prim.positions[prim.indices].astype(np.float64)  # (faces, 3 corners, 3 coordinates)
    faces = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    return 0.5 * float(np.linalg.norm(faces, axis=1).sum())


@dataclass
class Gltf:
    json: dict
    primitives: list[Primitive]
    images: list[bytes]  # encoded image files (PNG, JPEG), by glTF image index


def read_glb(path: Path, root_node: int) -> Gltf:
    """`parse_glb` of the file at `path`."""
    return parse_glb(Path(path).read_bytes(), root_node)


def parse_glb(data: bytes, root_node: int) -> Gltf:
    """Primitives of every node below `root_node` of a `.glb` held in memory, node transforms composed into the vertices."""
    document, binary = split_chunks(data)
    primitives = []
    for index, world in _walk(document, root_node):
        mesh = document["nodes"][index].get("mesh")
        if mesh is not None:
            primitives += [_primitive(document, binary, p, index, world) for p in document["meshes"][mesh]["primitives"]]
    return Gltf(document, primitives, [_image(document, binary, i) for i in range(len(document.get("images", [])))])


def split_chunks(data: bytes) -> tuple[dict, bytes]:
    """The glTF JSON and the BIN chunk (empty when there is none) of a `.glb`."""
    if len(data) < 12:
        raise GlbError("file is shorter than a GLB header")
    magic, version, length = struct.unpack_from("<III", data)
    if magic != _MAGIC or version != 2 or length > len(data):
        raise GlbError("not a glTF 2.0 binary (bad magic, version or length)")
    document, binary, offset = None, b"", 12
    while offset + 8 <= length:
        size, kind = struct.unpack_from("<II", data, offset)
        chunk = data[offset + 8:offset + 8 + size]
        if len(chunk) != size:
            raise GlbError("truncated chunk")
        if kind == _JSON_CHUNK:
            document = json.loads(chunk.decode("utf-8"))
        elif kind == _BIN_CHUNK:
            binary = chunk
        offset += 8 + size
    if document is None:
        raise GlbError("no JSON chunk")
    return document, binary


def _walk(document: dict, root_node: int):
    """Yield (node index, 4x4 matrix from node space to frame C) below the root; the root is identity."""
    stack = [(child, np.eye(4)) for child in reversed(document["nodes"][root_node].get("children", []))]
    while stack:
        index, parent = stack.pop()
        world = parent @ _local_matrix(document["nodes"][index])
        yield index, world
        stack += [(child, world) for child in reversed(document["nodes"][index].get("children", []))]


def _local_matrix(node: dict) -> np.ndarray:
    if "matrix" in node:
        return np.array(node["matrix"], dtype=np.float64).reshape(4, 4, order="F")  # glTF is column-major
    x, y, z, w = node.get("rotation", [0, 0, 0, 1])
    rotation = np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ])
    matrix = np.eye(4)
    matrix[:3, :3] = rotation * node.get("scale", [1, 1, 1])  # R @ diag(S): scales the columns
    matrix[:3, 3] = node.get("translation", [0, 0, 0])
    return matrix


def _primitive(document: dict, binary: bytes, prim: dict, node: int, world: np.ndarray) -> Primitive:
    if prim.get("mode", _TRIANGLES) != _TRIANGLES:
        raise GlbError("only TRIANGLES primitives are part of the contract")
    if "indices" not in prim:
        raise GlbError("primitive without indices")
    attributes = prim["attributes"]
    linear = world[:3, :3]
    positions = _accessor(document, binary, attributes["POSITION"], floats=True).astype(np.float64) @ linear.T + world[:3, 3]
    normals = None
    if "NORMAL" in attributes:
        # Row vectors: n @ inv(L) is (inv(L).T @ n) as a row, the inverse transpose that keeps normals normal.
        normals = _accessor(document, binary, attributes["NORMAL"], floats=True).astype(np.float64) @ np.linalg.inv(linear)
        length = np.linalg.norm(normals, axis=1, keepdims=True)
        normals = np.divide(normals, length, out=np.zeros_like(normals), where=length > 0)
    uvs = _accessor(document, binary, attributes["TEXCOORD_0"], floats=True) if "TEXCOORD_0" in attributes else None
    indices = _accessor(document, binary, prim["indices"]).astype(np.uint32).reshape(-1, 3)
    # LuxCore's DefineMesh trusts these arrays: it would read past one that is too short (R8)
    vertices = len(positions)
    for name, values in (("NORMAL", normals), ("TEXCOORD_0", uvs)):
        if values is not None and len(values) != vertices:
            raise GlbError(f"{name} has {len(values)} entries, POSITION {vertices}")
    if indices.size and int(indices.max()) >= vertices:
        raise GlbError(f"an index ({int(indices.max())}) points past the last of {vertices} vertices")
    if np.linalg.det(linear) < 0:  # a mirroring node reverses front faces (glTF 2.0 spec); keep them
        indices = indices[:, [0, 2, 1]]
    return Primitive(
        positions=positions.astype(np.float32),
        normals=None if normals is None else normals.astype(np.float32),
        uvs=None if uvs is None else uvs.astype(np.float32),
        indices=np.ascontiguousarray(indices),
        material=prim.get("material"),
        node=node,
    )


def _accessor(document: dict, binary: bytes, index: int, floats: bool = False) -> np.ndarray:
    """(count, components) array, honouring `byteStride`; sparse accessors are not in the contract.

    `floats` is for vertex attributes (POSITION, NORMAL, TEXCOORD_0), which the contract writes as FLOAT;
    index accessors stay integer. Normalized accessors would need rescaling, so none is accepted.
    """
    accessor = document["accessors"][index]
    if "bufferView" not in accessor or "sparse" in accessor:
        raise GlbError(f"accessor {index}: sparse or empty accessors are not supported")
    if accessor.get("normalized"):
        raise GlbError(f"accessor {index}: normalized accessors are not supported")
    if floats and accessor["componentType"] != _FLOAT:
        raise GlbError(f"accessor {index}: vertex attributes must be FLOAT (componentType 5126)")
    view = document["bufferViews"][accessor["bufferView"]]
    dtype = np.dtype(_COMPONENT_TYPES[accessor["componentType"]])
    width = _COMPONENTS[accessor["type"]]
    stride = view.get("byteStride", dtype.itemsize * width)
    offset = view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
    try:
        values = np.ndarray((accessor["count"], width), dtype, binary, offset, (stride, dtype.itemsize))
    except TypeError as error:  # numpy: buffer too small for the requested array
        raise GlbError(f"accessor {index} reads outside the binary chunk") from error
    return values.astype(dtype.newbyteorder("="))  # copy; native byte order


def _image(document: dict, binary: bytes, index: int) -> bytes:
    image = document["images"][index]
    if "bufferView" not in image:
        raise GlbError(f"image {index} is not embedded in the binary chunk")
    view = document["bufferViews"][image["bufferView"]]
    start = view.get("byteOffset", 0)
    return bytes(binary[start:start + view["byteLength"]])
