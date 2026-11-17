# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""tools/make_vram_hog.py (AC-09-2): the package is a valid contract package whose textures need more VRAM than
TH-24. Checked on small instances (a few small textures), so the tests never write gigabytes; the full package's
arithmetic is checked against config/thresholds.json."""
import hashlib
import io
import json
import sys
from pathlib import Path

import jsonschema
import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import make_vram_hog  # noqa: E402
from sunroom_render.config import load_config  # noqa: E402
from sunroom_render.contract import load_package  # noqa: E402
from sunroom_render.scene_loader import build_scene  # noqa: E402

SCHEMA = json.loads(
    (Path(__file__).resolve().parents[2] / "schema" / "sh3d_render.schema.json").read_text(encoding="utf-8"))
GIB = 2 ** 30


def th24_gb():
    th24 = load_config().thresholds["TH-24"]
    assert th24["unit"] == "GB"
    return th24["value"]


def test_the_full_package_needs_one_and_a_half_times_th24():
    count = make_vram_hog.texture_count(th24_gb())
    side = make_vram_hog.TEXTURE_SIDE
    need = make_vram_hog.vram_need_bytes(count, side)
    assert side == 8192
    assert need >= 1.5 * th24_gb() * GIB
    assert make_vram_hog.vram_need_bytes(count - 1, side) < 1.5 * th24_gb() * GIB, "no more textures than needed"


def test_the_count_is_derived_from_th24():
    assert make_vram_hog.texture_count(8) == 48  # the plan's example: 1.5 x 8 GiB at 4 bytes per 8192 x 8192 texel
    assert make_vram_hog.texture_count(16) == 96
    assert make_vram_hog.min_vram_gb(load_config()) == th24_gb()


def test_a_flat_png_is_small_and_decodes_to_its_colour():
    data = make_vram_hog.flat_png(1024, (10, 200, 30))
    assert len(data) < 1024 * 1024 * 3 / 100, "flat colour compresses to under 1 % of the pixels"
    with Image.open(io.BytesIO(data)) as image:
        image.load()
        assert (image.format, image.mode, image.size) == ("PNG", "RGB", (1024, 1024))
        assert image.getextrema() == ((10, 10), (200, 200), (30, 30))


def test_colours_are_distinct():
    colours = make_vram_hog.colours(200)
    assert len(set(colours)) == 200
    assert all(0 <= c <= 255 for colour in colours for c in colour)


@pytest.fixture
def small(tmp_path):
    """A hog with 3 textures of 64 x 64 in a folder with a space and non-ASCII characters."""
    return make_vram_hog.make_package(tmp_path / "ac-09-2 Ω", count=3, side=64)


def test_a_small_package_is_contract_valid(small):
    assert small.name == "scene.sh3d_render.json"
    assert sorted(p.name for p in small.parent.iterdir()) == ["scene.glb", "scene.sh3d_render.json"]
    render = json.loads(small.read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator(SCHEMA).validate(render)
    assert render["gltf"]["uri"] == "scene.glb"
    assert render["gltf"]["sha256"] == hashlib.sha256((small.parent / "scene.glb").read_bytes()).hexdigest()
    load_package(small)  # the renderer's own check: schema, hash, .glb


def test_every_texture_is_distinct_and_on_a_primitive_of_its_own(small):
    gltf = load_package(small).gltf
    assert len(gltf.images) == len(gltf.json["textures"]) == 3
    colours = set()
    for data in gltf.images:
        with Image.open(io.BytesIO(data)) as image:
            image.load()
            assert (image.mode, image.size) == ("RGB", (64, 64))
            colours.add(image.getpixel((0, 0)))
    assert len(colours) == 3, "distinct textures, so none can be shared"
    textured = {}
    for primitive in gltf.primitives:
        material = gltf.json["materials"][primitive.material]
        texture = material["pbrMetallicRoughness"].get("baseColorTexture", {}).get("index")
        if texture is not None:
            assert primitive.uvs is not None
            textured.setdefault(texture, []).append(primitive.node)
    assert sorted(textured) == [0, 1, 2]
    assert all(len(nodes) == 1 for nodes in textured.values())
    render = json.loads(small.read_text(encoding="utf-8"))
    listed = {node for item in render["objects"] for node in item["nodes"]}
    assert {nodes[0] for nodes in textured.values()} <= listed, "every tile belongs to an object"


def test_the_renderer_builds_the_scene_with_every_texture(small, tmp_path):
    scene, stats = build_scene(load_package(small), tmp_path / "work", load_config())
    assert not [note for note in stats.notes if "unreadable" in note]
    assert len(list((tmp_path / "work" / "lux").glob("texture_*.png"))) == 3
    assert stats.point_lights == 1


def test_main_writes_the_package_and_reports_it(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(make_vram_hog, "TEXTURE_SIDE", 32)
    monkeypatch.setattr(make_vram_hog, "texture_count", lambda gb, side=32: 2)
    assert make_vram_hog.main([str(tmp_path / "out")]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["textures"] == 2 and report["textureSide"] == 32
    assert report["json"] == str(tmp_path / "out" / "scene.sh3d_render.json")
    load_package(Path(report["json"]))
