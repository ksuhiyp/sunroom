# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Scene fingerprint (AC-40-2): what a kept scene depends on counts, camera, image, quality and pipeline do not."""
import copy
import hashlib
import json
import struct
import subprocess
import sys

import pyluxcore
import pytest

import fixturegen
from sunroom_render.config import load_config
from sunroom_render.contract import ContractError, RawPackage, load_package, parse_package, read_package
from sunroom_render.glb import split_chunks
from sunroom_render.scene_cache import SceneCache, fingerprint_parts, scene_fingerprint
from sunroom_render.scene_loader import SceneStats, build_scene
from sunroom_render.vram_check import NOTHING_SHRUNK, TexturePlan

PARTS = {"gltf", "bin", "render"}


def make_variant(folder, edit):
    """A fixture package in `folder`, read back after `edit(render, document, binary)` changed it in place.

    `render` is the SH3D_render JSON, `document` the glTF JSON, `binary` the BIN chunk as a bytearray. The JSON's
    `gltf.sha256` follows the edited `.glb`, so the package stays valid.
    """
    path = fixturegen.make_package(folder)
    render = json.loads(path.read_text(encoding="utf-8"))
    glb_path = folder / render["gltf"]["uri"]
    document, binary = split_chunks(glb_path.read_bytes())
    binary = bytearray(binary)
    edit(render, document, binary)
    glb = fixturegen.pack_glb(document, bytes(binary))
    glb_path.write_bytes(glb)
    render["gltf"]["sha256"] = hashlib.sha256(glb).hexdigest()
    path.write_text(json.dumps(render), encoding="utf-8")
    return read_package(path)


def edit_camera_and_pipeline(render, document, binary):
    """Everything the fingerprint leaves out: the camera node and camera in the .glb, four blocks of the JSON."""
    document["nodes"][render["camera"]["node"]]["translation"] = [1.0, 1.0, 1.0]
    document["cameras"][0]["perspective"]["yfov"] *= 0.5
    render["camera"]["position"] = [1.0, 1.0, 1.0]
    render["image"].update(width=render["image"]["width"] * 2, height=render["image"]["height"] * 2)
    render["quality"]["haltSamples"] += 1
    render["imagePipeline"]["exposure_EV"] += 1


def edit_a_position(render, document, binary):
    """One float of the first POSITION accessor, in the BIN chunk."""
    accessor = document["accessors"][document["meshes"][0]["primitives"][0]["attributes"]["POSITION"]]
    offset = document["bufferViews"][accessor["bufferView"]]["byteOffset"] + accessor.get("byteOffset", 0)
    (value,) = struct.unpack_from("<f", binary, offset)
    struct.pack_into("<f", binary, offset, value + 0.25)


def edit_a_base_colour(render, document, binary):
    document["materials"][0]["pbrMetallicRoughness"]["baseColorFactor"] = [0.1, 0.2, 0.3, 1]


def edit_a_light_power(render, document, binary):
    render["lights"]["point"][0]["power_W"] *= 2


def edit_the_sun_direction(render, document, binary):
    render["environment"]["sun"]["direction"] = [0, -1, 0]


def edit_a_mesh_light(render, document, binary):
    render["lights"]["mesh"].append({"objectId": "lamp-2", "node": 1, "material": 0, "area_m2": 0.05, "power_W": 60.0,
                                     "color": [1, 1, 1], "visibleToCamera": True, "sh3dPower": 0.5})


def edit_the_ceiling_lights(render, document, binary):
    """GPU Photo's Ceiling lights box turned on: the scene reloads (design section 9, call 2). Since 0.3.0 the lights
    are `lights.ceiling` spheres."""
    render["lights"]["ceiling"] = [{"kind": "ceilingLight", "roomId": "room-1", "position": [2, -2, 2.25],
                                    "radius_m": 0.2, "power_W": 27.0, "color": [1, 1, 1], "visibleToCamera": False}]


def edit_a_plan2_area_light(render, document, binary):
    """A package of renderer 0.2.0 with its polygon ceiling light: still part of the scene."""
    render["lights"]["area"].append({"kind": "ceilingLight", "roomId": "room-1", "normal": [0, 0, -1],
                                     "polygon": [[0, 0, 2.49], [0, 4, 2.49], [4, 4, 2.49], [4, 0, 2.49]],
                                     "power_W": 39.4, "color": [1, 1, 1], "oneSided": True, "visibleToCamera": False})


def test_fingerprint_ignores_camera_image_quality_and_pipeline(tmp_path):
    """AC-40-2: camera, size and quality may differ for a home that is not changed."""
    original = read_package(fixturegen.make_package(tmp_path / "original"))
    other = make_variant(tmp_path / "other", edit_camera_and_pipeline)
    assert other.render["image"] != original.render["image"]  # the edit did reach the package
    assert fingerprint_parts(other) == fingerprint_parts(original)
    assert scene_fingerprint(other) == scene_fingerprint(original)


@pytest.mark.parametrize("edit, part", [
    (edit_a_position, "bin"),
    (edit_a_base_colour, "gltf"),
    (edit_a_light_power, "render"),
    (edit_the_sun_direction, "render"),
    (edit_a_mesh_light, "render"),
    (edit_the_ceiling_lights, "render"),
    (edit_a_plan2_area_light, "render"),
], ids=["a-position", "a-base-colour", "a-light-power", "the-sun-direction", "a-mesh-light", "the-ceiling-lights",
        "a-plan2-area-light"])
def test_fingerprint_changes_with_the_scene(tmp_path, edit, part):
    """AC-40-2: a change of the scene is seen, in the part that holds it and in no other."""
    original = read_package(fixturegen.make_package(tmp_path / "original"))
    other = make_variant(tmp_path / "other", edit)
    before, after = fingerprint_parts(original), fingerprint_parts(other)
    assert set(before) == set(after) == PARTS
    assert {name for name in PARTS if before[name] != after[name]} == {part}
    assert scene_fingerprint(other) != scene_fingerprint(original)


class Recording(dict):
    """A dict that notes the keys read through it with `[]` or `get`, and through the dicts inside it, as a path from
    the top, e.g. `("lights", "mesh")`; a `get` of a key that is absent is a read too. It does not see `in`, `keys()`,
    `items()`, `values()` or iteration, so a key only tested for or walked over goes unnoticed."""

    def __init__(self, data, reads, path=()):
        super().__init__(data)
        self._reads, self._path = reads, path

    def _read(self, key, value):
        self._reads.add(self._path + (key,))
        return Recording(value, self._reads, self._path + (key,)) if isinstance(value, dict) else value

    def __getitem__(self, key):
        return self._read(key, super().__getitem__(key))

    def get(self, key, default=None):
        return self[key] if key in self else self._read(key, default)


APPLIED_TO_A_KEPT_SCENE = {"camera", "image"}  # read by `apply_camera`, which the engine runs on a reused scene too


def test_every_render_key_build_scene_reads_is_fingerprinted(tmp_path):
    """AC-40-2: a kept scene is reused for an equal fingerprint, so everything of the `SH3D_render` JSON that
    `build_scene` bakes into the scene (the sun and sky of `environment`, the point and mesh lights of `lights`, the lamp
    bodies of `objects`) must be in the fingerprint's `render` part, or a home edited there would render with the old
    scene. Each key it reads with
    `[]` or `get` is changed in turn: the part must change. (`camera` and `image` are applied to a kept scene by
    `apply_camera`.) A guard, not a proof: keys `build_scene` only tests with `in` or walks with `items()` are not
    recorded (Recording); they are covered as far as they sit under a key that is."""
    raw = read_package(fixturegen.make_package(tmp_path / "package"))
    reads: set[tuple[str, ...]] = set()
    package = parse_package(raw)
    package.render = Recording(package.render, reads)
    build_scene(package, tmp_path / "work", load_config())

    scene_reads = {path for path in reads if path[0] not in APPLIED_TO_A_KEPT_SCENE}
    assert {path[0] for path in scene_reads} == {"environment", "lights", "objects"}  # objects: a lamp's body (Plan 4)
    assert {("lights", "point"), ("lights", "mesh"), ("lights", "area"), ("lights", "ceiling"), ("environment", "sun"),
            ("environment", "sky")} <= scene_reads
    assert {path[0] for path in reads} - {path[0] for path in scene_reads} == APPLIED_TO_A_KEPT_SCENE
    before = fingerprint_parts(raw)["render"]
    for path in sorted(scene_reads):
        changed = copy.deepcopy(raw.render)
        holder = changed
        for key in path[:-1]:
            holder = holder[key]
        holder[path[-1]] = "changed by the test"
        after = fingerprint_parts(RawPackage(changed, raw.glb, raw.folder))["render"]
        assert after != before, f"{'.'.join(path)} is read by build_scene but is not in the fingerprint"


def test_scene_fingerprint_is_the_digest_of_the_parts(tmp_path):
    raw = read_package(fixturegen.make_package(tmp_path))
    parts = fingerprint_parts(raw)
    assert all(len(digest) == hashlib.sha256().digest_size * 2 for digest in parts.values())
    text = f"gltf:{parts['gltf']}\nbin:{parts['bin']}\nrender:{parts['render']}"
    assert scene_fingerprint(raw) == hashlib.sha256(text.encode()).hexdigest()


def test_load_package_is_read_then_parsed(tmp_path):
    """AC-40-2: the package is read once (read_package), then parsed (parse_package); load_package is both."""
    path = fixturegen.make_package(tmp_path)
    whole = load_package(path)
    raw = read_package(path)
    assert raw.folder == tmp_path and raw.glb == (tmp_path / "room.glb").read_bytes()
    parsed = parse_package(raw)
    assert sum(len(p.indices) for p in parsed.gltf.primitives) == sum(len(p.indices) for p in whole.gltf.primitives)
    assert parsed.gltf.json["materials"] == whole.gltf.json["materials"]
    assert parsed.render == whole.render and parsed.folder == whole.folder

    wrong = hashlib.sha256(b"not the scene").hexdigest()
    path.write_text(json.dumps({**raw.render, "gltf": {**raw.render["gltf"], "sha256": wrong}}), encoding="utf-8")
    with pytest.raises(ContractError) as caught:
        read_package(path)
    assert caught.value.code == "bad-scene" and "sha256" in str(caught.value)


def entry(triangles=1):
    """A scene and stats to keep: the scene is empty, the cache only holds it."""
    return pyluxcore.Scene(), SceneStats(triangles, 0, False, ())


A, B = "a" * 64, "b" * 64
HALVED = TexturePlan(((0, 1),))  # texture 0 halved once


def test_the_cache_starts_empty_and_knows_no_other_fingerprint():
    cache = SceneCache()
    assert cache.fingerprint is None
    assert cache.get(A, NOTHING_SHRUNK) is None
    scene, stats = entry()
    cache.keep(A, NOTHING_SHRUNK, scene, stats)
    assert cache.get(B, NOTHING_SHRUNK) is None
    assert cache.fingerprint == A  # a miss does not drop what is kept


def test_a_kept_scene_comes_back_as_the_same_objects():
    """AC-40-2."""
    cache, (scene, stats) = SceneCache(), entry()
    cache.keep(A, NOTHING_SHRUNK, scene, stats)
    kept_scene, kept_stats = cache.get(A, NOTHING_SHRUNK)
    assert kept_scene is scene and kept_stats is stats


def test_a_changed_plan_loads_the_home_again():
    """P3-3 (AC-22-1, AC-40-1): a kept scene is reused only for its fingerprint and its texture plan, so the same home
    with other textures halved (a bigger image, a fuller GPU, a CPU job after a shrunk GPU one) is built again; an equal
    plan, a new but equal object included, is a hit."""
    cache, (scene, stats) = SceneCache(), entry()
    cache.keep(A, NOTHING_SHRUNK, scene, stats)
    assert cache.get(A, HALVED) is None
    assert cache.get(A, TexturePlan(())) == (scene, stats)
    cache.keep(A, HALVED, scene, stats)
    assert cache.get(A, NOTHING_SHRUNK) is None and cache.get(A, TexturePlan(((0, 2),))) is None
    assert cache.get(A, TexturePlan(((0, 1),))) == (scene, stats)
    assert cache.fingerprint == A  # a miss does not drop what is kept


def test_keeping_a_second_scene_replaces_the_first():
    cache = SceneCache()
    cache.keep(A, NOTHING_SHRUNK, *entry())
    scene, stats = entry(2)
    cache.keep(B, HALVED, scene, stats)
    assert cache.get(A, NOTHING_SHRUNK) is None
    assert cache.get(B, HALVED) == (scene, stats)
    assert cache.fingerprint == B


def test_clear_empties_the_cache():
    cache = SceneCache()
    cache.keep(A, NOTHING_SHRUNK, *entry())
    cache.clear()
    assert cache.fingerprint is None and cache.get(A, NOTHING_SHRUNK) is None
    cache.clear()  # clearing an empty cache is fine


def run_fingerprint(*args):
    return subprocess.run([sys.executable, "-m", "sunroom_render", "fingerprint", *args],
                          capture_output=True, text=True, encoding="utf-8", timeout=60)


def test_cli_fingerprint_prints_the_fingerprint_and_its_parts(tmp_path):
    """AC-40-2: `fingerprint JSON` is how two exports of one home are compared (a different camera and size match);
    stdout is one JSON line."""
    original = fixturegen.make_package(tmp_path / "original")
    other = fixturegen.make_package(tmp_path / "other", width=96, height=64)
    ran = run_fingerprint(str(original))
    assert ran.returncode == 0, ran.stderr
    raw = read_package(original)
    assert json.loads(ran.stdout) == {"fingerprint": scene_fingerprint(raw), "parts": fingerprint_parts(raw)}
    assert len(ran.stdout.splitlines()) == 1
    assert json.loads(run_fingerprint(str(other)).stdout) == json.loads(ran.stdout)


def test_cli_fingerprint_of_a_broken_package_is_an_error_line_and_exit_1(tmp_path):
    """The same code as a job's: a missing package is `bad-scene`."""
    ran = run_fingerprint(str(tmp_path / "missing.sh3d_render.json"))
    assert ran.returncode == 1
    error = json.loads(ran.stdout)
    assert (error["type"], error["code"]) == ("error", "bad-scene") and isinstance(error["message"], str)
