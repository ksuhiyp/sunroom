# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The ground drawn `geometry.groundGap_m` under the floor (renderer 0.10.2, BL-115).

The scene contract's ground (G3) is a square of 1E5 m whose top is 1 mm below the floor. On the GPU a ray at the floor
sometimes hits the ground instead (float32 over a 1E5 m triangle), so the floor's `ALBEDO` and bounced light were wrong
(Plan 9 Task 4); renderer 0.10.2 drew the ground `groundGap_m` lower (3 cm), whatever the package says. Since 0.10.3 the
default gap is the contract's 1 mm again and the ground is tiled instead (`test_ground_tiles.py`), but the key and its code
stay as a fallback: these tests run with a gap of 3 cm and the tiling off (`GAP_CONFIG`), so they check the gap alone. They
read the meshes back from the built LuxCore scene (`Scene.SaveMesh`), so they check what the engine is given."""
import dataclasses
from pathlib import Path

import numpy as np
import pytest

import fixturegen
from sunroom_render.config import load_config
from sunroom_render.contract import load_package
from sunroom_render.scene_loader import build_scene

CONFIG = load_config()
GAP = 0.03  # a gap of 3 cm, the value 0.10.2 shipped; the default is 1 mm now
GAP_CONFIG = type(CONFIG)(CONFIG.thresholds, {**CONFIG.tunables, "geometry": {**CONFIG.tunables["geometry"],
                                                                          "groundGap_m": GAP, "groundTile_m": 0}})
TOLERANCE = 1e-6


def read_ply_vertices(path: Path) -> np.ndarray:
    """The (N, 3) positions of a binary little-endian PLY as LuxCore's `SaveMesh` writes it: float properties, `x y z` first
    (normals and UVs may follow), then the faces."""
    data = path.read_bytes()
    header, _, body = data.partition(b"end_header\n")
    lines = header.decode("ascii").splitlines()
    assert "format binary_little_endian 1.0" in lines
    count = int(next(line.split()[2] for line in lines if line.startswith("element vertex")))
    vertex_lines = lines[lines.index(f"element vertex {count}") + 1:]
    properties = [line.split()[2] for line in vertex_lines[:next(i for i, line in enumerate(vertex_lines)
                                                                 if line.startswith("element face"))]]
    assert properties[:3] == ["x", "y", "z"]
    table = np.frombuffer(body, dtype="<f4", count=count * len(properties)).reshape(count, len(properties))
    return table[:, :3].astype(np.float64)


def ground_index(package) -> int:
    """The index of the primitive of the fixture's ground node."""
    node = package.render["environment"]["ground"]["node"]
    return next(i for i, prim in enumerate(package.gltf.primitives) if prim.node == node)


def drawn(scene, index: int, folder: Path) -> np.ndarray:
    """The vertices LuxCore holds for primitive `index` (mesh `s<index>`)."""
    path = folder / f"s{index}.ply"
    scene.SaveMesh(f"s{index}", str(path))
    return read_ply_vertices(path)


def build(tmp_path, edit=None, config=GAP_CONFIG):
    """The fixture package, `edit(package)` applied to the loaded package, built into a scene."""
    package = load_package(fixturegen.make_package(tmp_path / "package"))
    if edit is not None:
        edit(package)
    scene, stats = build_scene(package, tmp_path / "work", config)
    return package, scene, stats


def lower_ground(package, top: float) -> None:
    """Moves the fixture's ground so that its top is at `top` metres."""
    index = ground_index(package)
    prim = package.gltf.primitives[index]
    positions = prim.positions.copy()
    positions[:, 2] = top
    package.gltf.primitives[index] = dataclasses.replace(prim, positions=positions)


def test_the_ground_top_is_at_the_gap(tmp_path):
    """The fixture's ground is the contract's (top at -0.001 m): drawn, its highest vertex is at -groundGap_m; the floor is
    where the package has it (z 0), and the ground's corners keep their x and y."""
    package, scene, _ = build(tmp_path)
    ground = drawn(scene, ground_index(package), tmp_path)
    assert ground[:, 2].max() == pytest.approx(-GAP, abs=TOLERANCE)
    assert ground[:, 2].min() == pytest.approx(-GAP, abs=TOLERANCE)  # a flat square: every corner moved alike
    assert GAP > 0.001  # the point of the setting: lower than the contract's 1 mm
    own = package.gltf.primitives[ground_index(package)].positions
    assert np.array_equal(ground[:, :2], own[:, :2].astype(np.float64))
    floor = next(i for i, prim in enumerate(package.gltf.primitives)
                 if package.gltf.json["materials"][prim.material]["name"] == "floor")
    assert drawn(scene, floor, tmp_path)[:, 2].max() == 0.0


def test_the_gap_is_the_tunable(tmp_path):
    """The distance is `geometry.groundGap_m`, not a number of the code: 0.5 m asked for is 0.5 m drawn."""
    config = type(CONFIG)(CONFIG.thresholds, {**CONFIG.tunables, "geometry": {**GAP_CONFIG.tunables["geometry"], "groundGap_m": 0.5}})
    package, scene, _ = build(tmp_path, config=config)
    assert drawn(scene, ground_index(package), tmp_path)[:, 2].max() == pytest.approx(-0.5, abs=TOLERANCE)


def test_the_ground_is_found_by_its_extras(tmp_path):
    """The exporter marks the ground node `extras.sh3d.type = "ground"` (G3): with that mark and no `environment.ground.node`
    the ground is still the one that is lowered."""
    index = None

    def mark(package):
        nonlocal index
        index = ground_index(package)
        node = package.render["environment"]["ground"].pop("node")
        package.gltf.json["nodes"][node]["extras"] = {"sh3d": {"id": "sh3d:ground", "type": "ground"}}

    package, scene, _ = build(tmp_path, mark)
    assert drawn(scene, index, tmp_path)[:, 2].max() == pytest.approx(-GAP, abs=TOLERANCE)


def test_a_ground_already_lower_stays(tmp_path):
    """A package whose ground top is already under -groundGap_m (here 1 m down) is drawn as it is."""
    package, scene, _ = build(tmp_path, lambda p: lower_ground(p, -1.0))
    ground = drawn(scene, ground_index(package), tmp_path)
    assert ground[:, 2].max() == -1.0
    assert ground[:, 2].min() == -1.0


def test_a_package_with_no_ground_renders(tmp_path):
    """A package with no ground node is built as it is: no error, no note."""
    def drop(package):
        index = ground_index(package)
        del package.gltf.primitives[index]
        del package.render["environment"]["ground"]["node"]

    package, scene, stats = build(tmp_path, drop)
    assert stats.notes == ()
    assert scene.GetObjectCount() == len(package.gltf.primitives)


def test_the_room_renders_as_before_above_the_floor(tmp_path):
    """Every vertex of every primitive but the ground's is the package's, unchanged."""
    package, scene, _ = build(tmp_path)
    ground = ground_index(package)
    checked = 0
    for index, prim in enumerate(package.gltf.primitives):
        if index == ground or len(prim.indices) == 0:
            continue
        assert np.array_equal(drawn(scene, index, tmp_path), prim.positions.astype(np.float64)), f"primitive {index} moved"
        checked += 1
    assert checked >= 3  # the floor, the ceiling, the walls, the window glass
