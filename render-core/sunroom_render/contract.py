# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Loads a scene-contract package (docs/scene-contract.md section 1): the `SH3D_render` JSON and its `.glb`.

The JSON is checked against the bundled schema, the `.glb` it names against the SHA-256 it states, and
only then is the `.glb` read. Every failure on the way is a `ContractError` with code "bad-scene", the
code the protocol reports to the plugin.
"""
import hashlib
import json
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from jsonschema import Draft202012Validator
from jsonschema.exceptions import best_match

from sunroom_render.glb import Gltf, read_glb

BAD_SCENE = "bad-scene"
_SCHEMA = Path(__file__).resolve().parent / "data" / "sh3d_render.schema.json"


class ContractError(Exception):
    """The package is not a valid scene-contract package; `code` is the protocol error code."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class Package:
    render: dict  # the SH3D_render document, schema-valid
    gltf: Gltf
    folder: Path  # the folder holding both files


@cache
def _validator() -> Draft202012Validator:
    return Draft202012Validator(json.loads(_SCHEMA.read_text(encoding="utf-8")))


def load_package(json_path: Path) -> Package:
    json_path = Path(json_path)
    folder = json_path.parent
    try:
        render = json.loads(json_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:  # ValueError: bad JSON or bad UTF-8
        raise ContractError(BAD_SCENE, f"cannot read {json_path.name}: {error}") from error

    error = best_match(_validator().iter_errors(render))
    if error is not None:
        where = "/".join(str(part) for part in error.absolute_path) or "(document)"
        raise ContractError(BAD_SCENE, f"{json_path.name} breaks the SH3D_render schema at {where}: {error.message}")

    glb_path = folder / render["gltf"]["uri"]  # the schema allows a bare file name only
    try:
        with glb_path.open("rb") as file:
            actual = hashlib.file_digest(file, "sha256").hexdigest()
    except Exception as error:  # OSError, but also ValueError for a name the schema allows, e.g. "a\0.glb"
        raise ContractError(BAD_SCENE, f"cannot read {glb_path.name!r}: {error}") from error
    if actual != render["gltf"]["sha256"]:
        raise ContractError(BAD_SCENE, f"{glb_path.name} does not match the sha256 in {json_path.name}")

    try:
        gltf = read_glb(glb_path, render["gltf"]["rootNode"])
    except Exception as error:
        # R8: whatever read_glb raises (GlbError, KeyError, IndexError, ValueError with JSONDecodeError and
        # numpy's LinAlgError, TypeError and AttributeError from odd glTF JSON, ...) is damage in a file
        # whose hash matched, so the scene is bad, not the renderer.
        raise ContractError(BAD_SCENE, f"{glb_path.name} cannot be read: {type(error).__name__}: {error}") from error
    return Package(render, gltf, folder)
