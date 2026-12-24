# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Loads a scene-contract package (docs/scene-contract.md section 1): the `SH3D_render` JSON and its `.glb`.

`read_package` checks the JSON against the bundled schema and reads the `.glb` it names once, as bytes, against the
SHA-256 it states; `parse_package` then reads those bytes into geometry. The split lets the renderer fingerprint a
package (scene_cache) before it decides whether to parse it. Every failure on the way is a `ContractError` with
code "bad-scene", the code the protocol reports to the plugin.
"""
import errno
import hashlib
import json
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from jsonschema import Draft202012Validator
from jsonschema.exceptions import best_match

from sunroom_render.glb import Gltf, parse_glb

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


@dataclass
class RawPackage:
    render: dict  # the SH3D_render document, schema-valid
    glb: bytes  # the whole `.glb` file, its SHA-256 checked against `render`
    folder: Path  # the folder holding both files


@cache
def _validator() -> Draft202012Validator:
    return Draft202012Validator(json.loads(_SCHEMA.read_text(encoding="utf-8")))


def exposure_range() -> tuple[float, float]:
    """The least and the greatest `imagePipeline.exposure_EV` the schema allows: also the range of a `tone` message."""
    exposure = _validator().schema["properties"]["imagePipeline"]["properties"]["exposure_EV"]
    return exposure["minimum"], exposure["maximum"]


def load_package(json_path: Path) -> Package:
    return parse_package(read_package(json_path))


def _raise_out_of_memory(error: Exception) -> None:
    """An `ENOMEM` from a read is the host's memory, not the package: raised again for the engine to say so."""
    if isinstance(error, OSError) and error.errno == errno.ENOMEM:
        raise error


def read_package(json_path: Path) -> RawPackage:
    json_path = Path(json_path)
    folder = json_path.parent
    try:
        render = json.loads(json_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:  # ValueError: bad JSON or bad UTF-8
        _raise_out_of_memory(error)
        raise ContractError(BAD_SCENE, f"cannot read {json_path.name}: {error}") from error

    error = best_match(_validator().iter_errors(render))
    if error is not None:
        where = "/".join(str(part) for part in error.absolute_path) or "(document)"
        raise ContractError(BAD_SCENE, f"{json_path.name} breaks the SH3D_render schema at {where}: {error.message}")

    glb_path = folder / render["gltf"]["uri"]  # the schema allows a bare file name only
    try:
        glb = glb_path.read_bytes()
    except MemoryError:
        raise  # the host's memory, not the package: the engine says `out-of-memory`
    except Exception as error:  # OSError, but also ValueError for a name the schema allows, e.g. "a\0.glb"
        _raise_out_of_memory(error)
        raise ContractError(BAD_SCENE, f"cannot read {glb_path.name!r}: {error}") from error
    if hashlib.sha256(glb).hexdigest() != render["gltf"]["sha256"]:
        raise ContractError(BAD_SCENE, f"{glb_path.name} does not match the sha256 in {json_path.name}")
    return RawPackage(render, glb, folder)


def parse_package(raw: RawPackage) -> Package:
    try:
        gltf = parse_glb(raw.glb, raw.render["gltf"]["rootNode"])
    except MemoryError:
        raise  # as in read_package
    except Exception as error:
        # R8: whatever parse_glb raises (GlbError, KeyError, IndexError, ValueError with JSONDecodeError and
        # numpy's LinAlgError, TypeError and AttributeError from odd glTF JSON, ...) is damage in a file
        # whose hash matched, so the scene is bad, not the renderer.
        name = raw.render["gltf"]["uri"]
        raise ContractError(BAD_SCENE, f"{name} cannot be read: {type(error).__name__}: {error}") from error
    return Package(raw.render, gltf, raw.folder)
