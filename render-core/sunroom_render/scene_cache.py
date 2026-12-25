# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Fingerprint of a package's scene, and the cache that keeps the last scene built.

Two packages with the same fingerprint build the same scene, so the second can reuse the first's. What counts is the
geometry and materials (the `.glb` without its cameras, and its BIN chunk), and the environment, lights, objects and
root node of the `SH3D_render` JSON (the objects say which nodes are a lamp's body, which the lamps' glow is built from,
Plan 4). The camera, image size, quality, image pipeline, source and export report do not: they are applied to a kept
scene, or only describe the export.

`SceneCache` holds one built `pyluxcore.Scene` (host memory only: a Scene kept without its RenderSession and
RenderConfig holds no VRAM) under the fingerprint it was built for and the texture plan it was built with (P3-3: the
textures the renderer halved in its own copy so that a GPU job fits, `vram_check.TexturePlan`), and serves it only to a
job of the same fingerprint and an equal plan. A home whose textures fit always has the plan "nothing shrunk", so it is
reused as before; a bigger image or a fuller GPU can change a shrunk home's plan, and that job builds the home again.
Jobs run one at a time, each on its own thread but one after the other, so it takes no lock.
"""
import hashlib
import json

import pyluxcore

from sunroom_render.contract import RawPackage
from sunroom_render.glb import split_chunks
from sunroom_render.scene_loader import SceneStats
from sunroom_render.vram_check import TexturePlan

_RENDER_KEYS = ("environment", "lights", "objects")  # of the SH3D_render JSON; the root node from its `gltf` block


class SceneCache:
    """The last scene a job built, with its stats, under the fingerprint of the package it came from and the texture
    plan it was built with."""

    def __init__(self):
        self._kept: tuple[str, TexturePlan, pyluxcore.Scene, SceneStats] | None = None

    @property
    def fingerprint(self) -> str | None:
        """The fingerprint of the scene kept, or None when the cache is empty."""
        return None if self._kept is None else self._kept[0]

    def get(self, fingerprint: str, plan: TexturePlan) -> tuple[pyluxcore.Scene, SceneStats] | None:
        """The kept scene and its stats when they were built for `fingerprint` with a plan equal to `plan`, else None;
        the cache is unchanged."""
        if self._kept is None or self._kept[0] != fingerprint or self._kept[1] != plan:
            return None
        return self._kept[2], self._kept[3]

    def keep(self, fingerprint: str, plan: TexturePlan, scene: pyluxcore.Scene, stats: SceneStats) -> None:
        """Keeps `scene`, built with `plan`, dropping what was kept before."""
        self._kept = (fingerprint, plan, scene, stats)

    def clear(self) -> None:
        self._kept = None


def fingerprint_parts(raw: RawPackage) -> dict[str, str]:
    """SHA-256 hex digests of the three parts of the scene, by name: "gltf", "bin" and "render"."""
    document, binary = split_chunks(raw.glb)
    return {
        "gltf": _digest(_canonical(_without_cameras(document))),
        "bin": _digest(binary),
        "render": _digest(_canonical(_render_part(raw.render))),
    }


def scene_fingerprint(raw: RawPackage) -> str:
    """One SHA-256 hex digest of the three parts of `fingerprint_parts`."""
    parts = fingerprint_parts(raw)
    return _digest(f"gltf:{parts['gltf']}\nbin:{parts['bin']}\nrender:{parts['render']}".encode())


def _without_cameras(document: dict) -> dict:
    """The glTF JSON without `cameras`, each camera node an empty node, so node indices stay valid."""
    scene = {key: value for key, value in document.items() if key != "cameras"}
    if "nodes" in scene:
        scene["nodes"] = [{} if isinstance(node, dict) and "camera" in node else node for node in scene["nodes"]]
    return scene


def _render_part(render: dict) -> dict:
    scene = {key: render.get(key) for key in _RENDER_KEYS}  # a hand-made package may have no `objects`
    scene["rootNode"] = render["gltf"]["rootNode"]
    return scene


def _canonical(value) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
