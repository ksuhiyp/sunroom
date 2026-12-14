# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The window seen in a mirror (MT8, P2-10 Task 6c): which pixels show a door's or window's glass through one or more mirrors.

The window layer (engine.window_coverage, Plan 9 spec section 3.2) is read from the film's MATERIAL_ID, which LuxCore fills
from each camera path's first hit only: a pixel of a mirror reads the mirror's id whatever the mirror shows, so the garden
seen in a mirror was toned at the room's exposure instead of the window view's (about 4.3 stops too bright on Tiny Flat).
No LuxCore output follows a camera path through a mirror and names what it reaches: MATERIAL_ID, OBJECT_ID, their masks and
BY_MATERIAL_ID / BY_OBJECT_ID are first-hit outputs. ALBEDO is the one that follows it: LuxCore takes a path's albedo at its
first vertex that is an albedo end point, and with `path.albedospecular.type` REFLECT_TRANSMIT a mirror (a delta reflection)
is not one, so the albedo is the one of what the mirror shows (BSDF::IsAlbedoEndPoint, LuxCore 2.10).

So `window_layer` renders the job's own scene once more, on the CPU, before the job's render, with its materials swapped for
three of its own (`Scene.UpdateObjectMaterial`, object by object): every mirror a mirror of reflectance 1 with the material id
`MIRROR_VIEW_ID`, every door's or window's glass (materials.WINDOW_GLASS_ID) matte white, everything else matte black. Its
ALBEDO is then 1 where a camera path meets window glass after nothing but mirrors and 0 elsewhere, and its MATERIAL_ID says
which pixels are mirrors; the layer is their product, 1 where a mirror shows window glass. Window glass seen directly is the
job's own MATERIAL_ID's, as before: the layer adds the mirrors' pixels only. The swap is undone before the job's render
(every object back on its own material, the three removed), so the kept scene is the one the loader built.

One sample a pixel, no pixel filter (TILEPATHCPU, `tilepath.sampling.aa.size` 1, one pass; `film.filter.type` NONE): each
pixel reads the one hit of its one camera ray, as MATERIAL_ID reads one hit per pixel; the samples' AA spread is
engine.window_coverage's to smooth, as it smooths MATERIAL_ID's. The path depths are the job's. Glossy reflections (a
polished floor that shows the window) are not followed: only mirrors, `materials` kind "mirror". On the CPU, so the swapped
scene never asks the GPU for kernels of its own; measured on Tiny Flat at 1024 x 768, Standard: 0.29 s, swap and restore
included, against a 14.3 s render (WSL, RTX 3070 Ti job, 14 Dec 2026).
"""
import time
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pyluxcore

from sunroom_render.materials import WINDOW_GLASS_ID

# The material id of the coverage pass's mirror (its MATERIAL_ID output marks the pixels whose first hit is a mirror): the
# next free id after materials.WINDOW_GLASS_ID. Only the coverage pass's scene carries it, and only while the pass runs
MIRROR_VIEW_ID = 4246
# Camera rays a pixel in the pass (`tilepath.sampling.aa.size`, one pass): each pixel reads the one hit of its one ray, as the
# film's MATERIAL_ID reads one hit a pixel; the layer is 0 or 1 with no noise to average (white or black albedo), so more rays
# would buy only the pane's edge, which engine.window_coverage smooths as it smooths MATERIAL_ID's. A cost, not a look
SAMPLES_A_PIXEL = 1
_POLL_S = 0.01  # how often the pass is asked whether it is done: operational, not the image
_BLACK, _WINDOW, _MIRROR = "sunroom_mirrorview_black", "sunroom_mirrorview_window", "sunroom_mirrorview_mirror"


class RestoreError(Exception):
    """`window_layer` could not put the scene's own materials back: the scene is not the loader's any more."""


def mirror_objects(props: pyluxcore.Properties) -> bool:
    """Whether a scene's properties (as the loader declares them, before `Parse`) have an object drawn with a mirror
    (LuxCore type `mirror`, materials.material_props for `extras.sh3d.kind` "mirror")."""
    mirrors = {name.rsplit(".", 1)[1] for name in props.GetAllUniqueSubNames("scene.materials")
               if props.IsDefined(f"{name}.type") and props.Get(f"{name}.type").GetString() == "mirror"}
    return any(props.IsDefined(f"{obj}.material") and props.Get(f"{obj}.material").GetString() in mirrors
               for obj in props.GetAllUniqueSubNames("scene.objects"))


def window_layer(scene: pyluxcore.Scene, width: int, height: int, depth: int, folder: Path,
                 should_stop: Callable[[], bool] = lambda: False) -> np.ndarray | None:
    """(height, width) float32, 1 where the camera of `scene` sees a door's or window's glass in a mirror (through any
    number of mirrors, up to `depth` bounces) and 0 elsewhere, top row first. `scene` is changed while the pass runs and
    restored before this returns, also when the pass fails (the exception is raised after the restore); RestoreError
    when the restore itself fails. `folder` names the outputs' files, which LuxCore never writes. `should_stop()` (the
job's stop flag) is asked every `_POLL_S` while the pass renders: when it answers yes the pass ends there, the scene is
put back and None is returned (no layer).

    Every object that is not a mirror or window glass is opaque black in the pass, glass and cut-out (alpha) materials
    too: a window seen in a mirror through other glass or through a cut-out's holes is not found, and stays at the room's
    exposure, as every mirror was before."""
    props = scene.ToProperties()
    owners = {obj.rsplit(".", 1)[1]: props.Get(f"{obj}.material").GetString()
              for obj in props.GetAllUniqueSubNames("scene.objects")}
    materials = {name.rsplit(".", 1)[1] for name in props.GetAllUniqueSubNames("scene.materials")}
    swap = {material: _swapped(props, material) for material in set(owners.values())}
    definitions = pyluxcore.Properties()
    for name, value in _definitions().items():
        definitions.Set(pyluxcore.Property(name, value))
    try:  # a definition LuxCore rejects part way leaves the restore's RemoveUnusedMaterials to clean up
        scene.Parse(definitions)
        for obj, material in owners.items():
            scene.UpdateObjectMaterial(obj, swap[material])
        return _render(scene, width, height, depth, Path(folder), should_stop)
    finally:
        try:
            for obj, material in owners.items():
                scene.UpdateObjectMaterial(obj, material)
            scene.RemoveUnusedMaterials()
            _restore_unused(scene, props, materials)
        except Exception as error:
            raise RestoreError(f"the scene could not be put back after the mirror view: {type(error).__name__}: "
                               f"{error}") from error


def _definitions() -> dict[str, object]:
    """The pass's three materials, as LuxCore properties."""
    return {f"scene.materials.{_BLACK}.type": "matte", f"scene.materials.{_BLACK}.kd": [0.0, 0.0, 0.0],
            f"scene.materials.{_WINDOW}.type": "matte", f"scene.materials.{_WINDOW}.kd": [1.0, 1.0, 1.0],
            f"scene.materials.{_MIRROR}.type": "mirror", f"scene.materials.{_MIRROR}.kr": [1.0, 1.0, 1.0],
            f"scene.materials.{_MIRROR}.id": MIRROR_VIEW_ID}


def _swapped(props: pyluxcore.Properties, material: str) -> str:
    """The coverage pass's material for objects drawn with `material`."""
    base = f"scene.materials.{material}"
    if props.IsDefined(f"{base}.type") and props.Get(f"{base}.type").GetString() == "mirror":
        return _MIRROR
    if props.IsDefined(f"{base}.id") and props.Get(f"{base}.id").GetInt() == WINDOW_GLASS_ID:
        return _WINDOW
    return _BLACK


def _restore_unused(scene: pyluxcore.Scene, props: pyluxcore.Properties, materials: set[str]) -> None:
    """Defines again each material of `materials` (the scene's before the pass) that RemoveUnusedMaterials took out
    because no object used it, from its properties in `props`."""
    missing = [name for name in materials if not scene.IsMaterialDefined(name)]
    if missing:
        again = pyluxcore.Properties()
        for name in missing:
            again.Set(props.GetAllProperties(f"scene.materials.{name}."))
        scene.Parse(again)


def _render(scene: pyluxcore.Scene, width: int, height: int, depth: int, folder: Path,
            should_stop: Callable[[], bool]) -> np.ndarray | None:
    """The coverage pass on the swapped scene: one TILEPATHCPU pass, one sample a pixel, no filter; ALBEDO and
    MATERIAL_ID read, rows flipped (LuxCore's run bottom-up). None when `should_stop()` answered yes first."""
    settings = pyluxcore.Properties()
    for name, value in {
        "renderengine.type": "TILEPATHCPU", "sampler.type": "TILEPATHSAMPLER",
        "tile.multipass.enable": False,
        "tilepath.sampling.aa.size": SAMPLES_A_PIXEL,
        "path.pathdepth.total": depth, "path.pathdepth.diffuse": depth,
        "path.pathdepth.glossy": depth, "path.pathdepth.specular": depth,
        "path.albedospecular.type": "REFLECT_TRANSMIT",
        "film.width": width, "film.height": height,
        "film.filter.type": "NONE",
        "film.opencl.enable": False,
        "film.outputs.0.type": "ALBEDO", "film.outputs.0.filename": str(folder / "mirror-view-albedo.exr"),
        "film.outputs.1.type": "MATERIAL_ID", "film.outputs.1.filename": str(folder / "mirror-view-id.png"),
    }.items():
        settings.Set(pyluxcore.Property(name, value))
    session = pyluxcore.RenderSession(pyluxcore.RenderConfig(settings, scene))
    session.Start()
    try:
        while True:
            if should_stop():
                return None
            session.UpdateStats()
            if session.HasDone():
                break
            time.sleep(_POLL_S)
    finally:
        session.Stop()
    film = session.GetFilm()
    albedo = np.empty((height, width, 3), dtype=np.float32)
    film.GetOutputFloat(pyluxcore.FilmOutputType.ALBEDO, albedo)
    ids = np.empty((height, width), dtype=np.uint32)
    film.GetOutputUInt(pyluxcore.FilmOutputType.MATERIAL_ID, ids)
    seen = (ids == MIRROR_VIEW_ID) & (albedo.max(axis=2) > 0)
    return np.ascontiguousarray(seen[::-1], dtype=np.float32)
