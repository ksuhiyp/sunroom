# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Writes the out-of-memory test package of AC-09-2: a scene whose textures need more VRAM than the GPU has.

    render-core/.venv/bin/python render-core/tools/make_vram_hog.py OUT_DIR

The package (`scene.glb` and `scene.sh3d_render.json` in OUT_DIR, created if missing) is the fixture room of
tests/fixturegen.py without its window glass, its floor cut into tiles. Each tile has a material of its own with a
texture of its own: a flat-colour PNG of TEXTURE_SIDE x TEXTURE_SIDE texels, each a different colour, so no two
can be shared. Counted at BYTES_PER_TEXEL, the textures need VRAM_FACTOR times TH-24 (the minimum supported VRAM,
config/thresholds.json, in GiB): 48 textures for TH-24 = 8. The PNGs are small on disk (about 200 kB each); the
renderer decodes them to full size in memory, which is the point. The package is schema-valid and its hash matches,
so the renderer gets as far as loading the textures onto the GPU.

Prints one JSON line: the JSON's path, the texture count and side, the VRAM they need and the bytes on disk.
"""
import argparse
import hashlib
import json
import math
import struct
import sys
import zlib
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))  # fixturegen: the fixture room it builds on
import fixturegen  # noqa: E402
from sunroom_render.config import load_config  # noqa: E402

TEXTURE_SIDE = 8192  # texels; 8192 x 8192 is the usual maximum texture size of a GPU
BYTES_PER_TEXEL = 4  # how the need is counted (RGBA8, the plan's rule); LuxCore keeps these RGB PNGs at 3
VRAM_FACTOR = 1.5  # the textures need this many times TH-24, so they exceed the VRAM of any supported GPU
GIB = 2 ** 30
JSON_NAME = "scene.sh3d_render.json"
GLB_NAME = "scene.glb"
WIDTH, HEIGHT = 1024, 768
_ROWS_PER_CHUNK = 256  # PNG rows compressed at a time, to keep memory small


def min_vram_gb(config) -> float:
    """TH-24, the minimum supported VRAM, in GB (read as GiB)."""
    th24 = config.thresholds["TH-24"]
    if th24["unit"] != "GB":
        raise ValueError(f"TH-24 is in {th24['unit']!r}, not GB")
    return th24["value"]


def texture_count(min_vram: float, side: int = TEXTURE_SIDE) -> int:
    """The fewest textures of `side` x `side` that need VRAM_FACTOR x `min_vram` GiB at BYTES_PER_TEXEL."""
    return math.ceil(VRAM_FACTOR * min_vram * GIB / (side * side * BYTES_PER_TEXEL))


def vram_need_bytes(count: int, side: int) -> int:
    return count * side * side * BYTES_PER_TEXEL


def colours(count: int) -> list[tuple[int, int, int]]:
    """`count` distinct RGB colours (up to 2 ** 24), spread so that neighbours differ."""
    return [((i * 67) % 256, (i * 151 + 40) % 256, (i // 256 * 97 + 200) % 256) for i in range(count)]


def flat_png(side: int, colour: tuple[int, int, int]) -> bytes:
    """An 8-bit RGB PNG of `side` x `side` texels, all `colour`; compressed row by row (no full-size buffer)."""
    row = b"\x00" + bytes(colour) * side  # filter byte 0 (None), then the texels
    deflate = zlib.compressobj(9)
    idat = []
    for start in range(0, side, _ROWS_PER_CHUNK):
        idat.append(deflate.compress(row * min(_ROWS_PER_CHUNK, side - start)))
    idat.append(deflate.flush())
    header = struct.pack(">IIBBBBB", side, side, 8, 2, 0, 0, 0)  # 8 bits, colour type 2 (RGB), no interlace
    return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", header) + _chunk(b"IDAT", b"".join(idat)) + _chunk(b"IEND", b"")


def _chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def _tiles(count: int) -> list[list[tuple[float, float, float]]]:
    """The floor of the fixture room cut into `count` quads on a grid, counter-clockwise seen from above."""
    width, depth, _ = fixturegen.ROOM
    columns = math.ceil(math.sqrt(count))
    rows = math.ceil(count / columns)
    quads = []
    for i in range(count):
        x0, x1 = width * (i % columns) / columns, width * (i % columns + 1) / columns
        y0, y1 = depth * (i // columns) / rows, depth * (i // columns + 1) / rows
        quads.append([(x0, y0, 0.0), (x1, y0, 0.0), (x1, y1, 0.0), (x0, y1, 0.0)])
    return quads


def make_package(folder: Path, *, count: int | None = None, side: int | None = None,
                 width: int = WIDTH, height: int = HEIGHT,
                 encode: Callable[[int, tuple[int, int, int]], tuple[bytes, str]] | None = None) -> Path:
    """Writes scene.glb, then scene.sh3d_render.json, into `folder`; returns the JSON's path. Without `count` and
    `side`, the full package: TEXTURE_SIDE and the count TH-24 asks for. `encode(side, colour)` gives each texture's
    bytes and MIME type (None: `flat_png`, "image/png"); tools/vram_spike.py passes other Pillow modes (P3-3, D2)."""
    config = load_config()
    side = TEXTURE_SIDE if side is None else side
    count = texture_count(min_vram_gb(config), side) if count is None else count
    units, draft = config.tunables["lightUnits"], config.tunables["presets"]["draft"]
    # The fixture room's glTF builder and render JSON (tests/fixturegen.py): its floor replaced by the tiles
    gltf = fixturegen._Gltf()
    paint = gltf.add("materials", fixturegen._material("paint", [0.8, 0.8, 0.8, 1]))
    ground = gltf.add("materials", fixturegen._material("ground", fixturegen.GROUND_COLOR + [1]))
    tiles = []
    for i, (quad, colour) in enumerate(zip(_tiles(count), colours(count))):
        data, mime = (flat_png(side, colour), "image/png") if encode is None else encode(side, colour)
        image = gltf.add("images", {"bufferView": gltf.view(data), "mimeType": mime})
        texture = gltf.add("textures", {"source": image})
        material = gltf.add("materials", fixturegen._material(f"tile-{i}", [1, 1, 1, 1],
                                                              baseColorTexture={"index": texture}))
        tiles.append(gltf.part(f"tile-{i}", [quad], material, uvs=True))
    nodes = {"ceiling": gltf.part("ceiling", fixturegen._PARTS["ceiling"], paint),
             "walls": gltf.part("walls", fixturegen._PARTS["walls"], paint),
             "ground": gltf.part("ground", fixturegen._PARTS["ground"], ground)}

    power_W = units["kPoint_W"] * fixturegen.SH3D_POWER ** 2
    candela = power_W * units["luminousEfficacy_lm_per_W"] / (4 * math.pi)
    gltf.doc["extensions"] = {"KHR_lights_punctual": {"lights": [{"type": "point", "color": [1, 1, 1],
                                                                  "intensity": candela}]}}
    nodes["lamp"] = gltf.node(name="lamp", translation=list(fixturegen.LAMP),
                              extensions={"KHR_lights_punctual": {"light": 0}})
    yfov = 2 * math.atan(math.tan(math.radians(fixturegen.HORIZONTAL_FOV_DEG) / 2) * height / width)
    camera = gltf.add("cameras", {"type": "perspective",
                                  "perspective": {"yfov": yfov, "aspectRatio": width / height, "znear": 0.01}})
    nodes["camera"] = gltf.node(name="camera", camera=camera, translation=list(fixturegen.CAMERA),
                                rotation=fixturegen.CAMERA_ROTATION)
    gltf.doc["extensionsUsed"] = ["KHR_lights_punctual"]
    gltf.doc["buffers"] = [{"byteLength": len(gltf.data)}]
    glb = fixturegen.pack_glb(gltf.doc, bytes(gltf.data))

    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / GLB_NAME).write_bytes(glb)
    render = fixturegen._render_json(units, draft, nodes, hashlib.sha256(glb).hexdigest(), power_W, width, height,
                                     True, True)
    render["gltf"]["uri"] = GLB_NAME
    render["source"]["homeName"] = "ac-09-2 VRAM hog"
    render["source"]["plugin"] = {"name": "make_vram_hog", "version": "0.1.0"}
    render["objects"].append({"id": "room-1", "type": "room", "nodes": tiles + [nodes["ceiling"]], "levelId": None,
                              "name": None})
    path = folder / JSON_NAME
    path.write_text(json.dumps(render, indent=2), encoding="utf-8")  # last: a package with its JSON is complete
    return path


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("out_dir", type=Path, help="the folder to write the package into (created if missing)")
    args = parser.parse_args(argv)
    side = TEXTURE_SIDE
    count = texture_count(min_vram_gb(load_config()), side)
    path = make_package(args.out_dir, count=count, side=side)
    need = vram_need_bytes(count, side)
    print(json.dumps({"json": str(path), "textures": count, "textureSide": side, "bytesPerTexel": BYTES_PER_TEXEL,
                      "vramNeed_GiB": round(need / GIB, 2), "rgbInMemory_GiB": round(count * side * side * 3 / GIB, 2),
                      "bytesOnDisk": sum(p.stat().st_size for p in path.parent.iterdir() if p.is_file())}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
