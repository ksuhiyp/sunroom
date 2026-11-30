# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""How much of a view is near and how much is far, for choosing the Depth of field comparison case's camera (UC-41, AC-16-1;
Plan 7 Task 10, spec section 6.6): a lens needs something close to blur and something far to blur it against.

    render-core/.venv/bin/python docs/audit/lenses/dof_view.py PACKAGE [--view X_CM,Y_CM,Z_CM,YAW,PITCH,FOV]...

`PACKAGE` is a scene-contract package (its `.sh3d_render.json`, or the folder that holds one); it is only read: the scene's
textures go to a temporary folder. Each `--view` is an SH3D camera as the home stores it, the six numbers
`plugin/tools/lamp_views.py --view` takes (centimetres, y to the south, angles in radians; `ComparisonCases.View` takes them
too). Without `--view` the package's own camera is used.

Each view is rendered with the Default lens on the CPU (PATHCPU) at 128 x 96 and 4 samples, and read from LuxCore's DEPTH
output: the distance along the camera ray to its first hit, in metres; infinite where the ray hits nothing (open sky). Prints one
JSON object on stdout with, per view, its camera and `nearShare` (the share of pixels nearer than 1 m), `farShare` (the share
beyond 5 m, open sky included) and `median_m`. The Depth of field case wants at least 1 % near and 10 % far (spec 6.6).

Needs the renderer's Python (NumPy, pyluxcore, `sunroom_render`): `render-core/.venv` in WSL.
"""
import argparse
import json
import math
import os
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import pyluxcore

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "plugin" / "tools"))
import lamp_views  # noqa: E402  (plugin/tools is not a package)
from sunroom_render import devices, scene_loader  # noqa: E402
from sunroom_render.config import load_config  # noqa: E402
from sunroom_render.contract import load_package  # noqa: E402

WIDTH, HEIGHT = 128, 96
SAMPLES = 4
NEAR_M = 1.0  # spec 6.6: nearer than this is something to blur
FAR_M = 5.0  # and beyond this is what it is blurred against
NEAR_SHARE_MIN = 0.01  # the case's view has at least this share near ...
FAR_SHARE_MIN = 0.10  # ... and at least this share far
WAIT_S = 600
PATH_DEPTH = 4


def settings() -> pyluxcore.Properties:
    """LuxCore's settings for a short CPU render of the DEPTH output, one pixel per Sobol bucket as the engine sets it."""
    values: dict[str, object] = {
        "renderengine.type": "PATHCPU", "sampler.type": "SOBOL", "sampler.sobol.bucketsize": 1,
        "path.pathdepth.total": PATH_DEPTH, "batch.haltspp": SAMPLES, "film.width": WIDTH, "film.height": HEIGHT,
        "film.opencl.enable": False, "film.outputs.0.type": "DEPTH", "film.outputs.0.filename": "dof-view.exr"}  # never written
    props = pyluxcore.Properties()
    for name, value in values.items():
        props.Set(pyluxcore.Property(name, value))
    return props


def depth_image(scene: pyluxcore.Scene) -> np.ndarray:
    """LuxCore's DEPTH of `scene` as it is now (its camera set), (HEIGHT, WIDTH) float32 in metres, infinite for open sky."""
    session = pyluxcore.RenderSession(pyluxcore.RenderConfig(settings(), scene))
    session.Start()
    began = time.monotonic()
    while True:
        time.sleep(0.02)
        session.UpdateStats()
        if session.HasDone() or time.monotonic() - began > WAIT_S:
            break
    session.Stop()
    depth = np.zeros((HEIGHT, WIDTH, 1), dtype=np.float32)
    session.GetFilm().GetOutputFloat(pyluxcore.FilmOutputType.DEPTH, depth)
    return depth[..., 0]


def shares(depth: np.ndarray) -> dict[str, float]:
    """The share of pixels nearer than `NEAR_M` and beyond `FAR_M`, and the median depth (NaN where nothing is hit counts as
    far: open sky is beyond 5 m)."""
    depth = np.where(np.isfinite(depth), depth, np.inf)
    return {"nearShare": float((depth < NEAR_M).mean()), "farShare": float((depth > FAR_M).mean()),
            "median_m": None if not np.isfinite(np.median(depth)) else float(np.median(depth))}


def view_camera(base: dict, view: tuple[float, ...] | None) -> dict:
    """The package's `camera` block as the Default lens, moved to `view` (six SH3D numbers) when there is one."""
    camera = dict(base, lens="pinhole")
    camera.pop("dof", None)
    if view is not None:
        camera |= lamp_views.sh3d_view_to_camera(*view)
    return camera


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="The shares of a view nearer than 1 m and beyond 5 m (UC-41, AC-16-1).")
    parser.add_argument("package", type=Path, help="a scene-contract package: its .sh3d_render.json or its folder")
    parser.add_argument("--view", action="append", default=[], metavar="X_CM,Y_CM,Z_CM,YAW,PITCH,FOV",
                        help="an SH3D camera, as lamp_views.py takes it; may be given more than once")
    args = parser.parse_args(argv)
    try:
        views = [lamp_views.parse_view(text) for text in args.view] or [None]
    except ValueError as error:
        parser.error(str(error))
    target = args.package
    if target.is_dir():
        found = sorted(target.glob("*.sh3d_render.json"))
        if len(found) != 1:
            parser.error(f"{target} holds {len(found)} .sh3d_render.json files, not one")
        target = found[0]
    package = load_package(target)
    devices.init_luxcore()
    with tempfile.TemporaryDirectory() as work:  # the loader writes its texture files here, never next to the package
        scene, _ = scene_loader.build_scene(package, Path(work), load_config())
        report = []
        for view in views:
            camera = view_camera(package.render["camera"], view)
            scene_loader.apply_camera(scene, {"camera": camera, "image": {"width": WIDTH, "height": HEIGHT}})
            row = shares(depth_image(scene))
            row["pass"] = bool(row["nearShare"] >= NEAR_SHARE_MIN and row["farShare"] >= FAR_SHARE_MIN)
            report.append({"view": None if view is None else list(view), "position": camera["position"],
                           "forward": camera["forward"], **row})
    print(json.dumps({"image": [WIDTH, HEIGHT], "samples": SAMPLES, "nearM": NEAR_M, "farM": FAR_M,
                      "nearShareMin": NEAR_SHARE_MIN, "farShareMin": FAR_SHARE_MIN, "views": report}, indent=1))
    return 0


if __name__ == "__main__":
    code = main()
    # pyluxcore 2.10.1 can segfault when Python shuts down after `Init`: end the process here, as the renderer's own
    # `exit_process` does (protocol.py).
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)
