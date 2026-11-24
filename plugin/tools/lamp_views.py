# SPDX-License-Identifier: GPL-2.0-or-later
"""Which lamps a camera shows, and how large (UC-41, AC-11-4; spec section 5.7): the tool the lamp comparison cases' cameras
are chosen with.

    render-core/.venv/bin/python plugin/tools/lamp_views.py PACKAGE [--view X_CM,Y_CM,Z_CM,YAW,PITCH,FOV]...

`PACKAGE` is a scene-contract package: its `.sh3d_render.json`, or the folder that holds one. Each `--view` is an SH3D camera as
the home stores it: x, y, z in centimetres (y positive to the south, as SH3D has it), yaw and pitch and the horizontal field of
view in radians (the units of `Camera.setYaw`, `setPitch` and `setFieldOfView`, and of the `camera.sh3d` block of the package;
`ComparisonCases.View` takes the same numbers). Without `--view` the package's own camera is reported. Prints one JSON object
on stdout: the image size, per view its camera and `lamp_report`, and `coverage` of all the views.

The lamps are the objects of `lights.point[]`; what each source is (`lamps.detail_class`) comes from `sunroom_render.lamps.plan_lamps`,
so a report says what the renderer will do with the lamp. Needs NumPy and `sunroom_render`, both in `render-core/.venv`.
"""
import argparse
import json
import math
import sys
from functools import cache
from pathlib import Path

import numpy as np

from sunroom_render import lamps
from sunroom_render.config import load_config
from sunroom_render.contract import Package, load_package

LAMP_MIN_PX = 40  # spec 5.7: a lamp is close enough to judge when its body is at least this tall at 1024 x 768
LAMP_VISIBLE_MIN = 0.5  # and when at least this share of its body's sample points is seen
VISIBLE_SAMPLES = 24  # points taken on a lamp's body, by area (the lamp recon's `lamp_body_visibility`)
SAMPLE_SEED = 1  # the sample points of a lamp are the same in every view
BLOCK_END_M = 0.003  # a surface this close to either end of the line of sight does not block it (the recon's `eps`)
NEAR_M = 0.01  # a point nearer the camera than this, or behind it, is placed at this depth when a box is projected
CLASSES = (lamps.INSIDE_GLASS, lamps.GLASS_PLUS_OPAQUE, lamps.BARE, lamps.OPEN_SHADE, lamps.NEARLY_CLOSED)  # what glows
_BARYCENTRIC_SLACK = 1e-7  # the recon's tolerance on a hit's barycentric coordinates
_PARALLEL_DET = 1e-14  # a line this parallel to a triangle's plane misses it
_Z = np.array([0.0, 0.0, 1.0])


def sh3d_view_to_camera(x_cm: float, y_cm: float, z_cm: float, yaw: float, pitch: float, fov: float) -> dict:
    """The package's `camera` pose (docs/scene-contract.md section 6; `CameraExporter.compute`) of an SH3D camera: x, y, z in
    centimetres, yaw and pitch and the horizontal field of view `fov` in radians. `position` is (x / 100, -y / 100, z / 100),
    `forward` (-sin yaw cos pitch, -cos yaw cos pitch, -sin pitch), `up` +Z made square to `forward`, `horizontalFov_deg`.
    @raises ValueError for a camera that looks straight up or down, whose up is not defined by +Z"""
    forward = np.array([-math.sin(yaw) * math.cos(pitch), -math.cos(yaw) * math.cos(pitch), -math.sin(pitch)])
    up = _Z - forward[2] * forward
    if np.linalg.norm(up) < 1e-9:
        raise ValueError("a camera cannot look straight up or down")
    return {"position": [x_cm / 100, -y_cm / 100, z_cm / 100], "forward": forward.tolist(),
            "up": (up / np.linalg.norm(up)).tolist(), "horizontalFov_deg": math.degrees(fov)}


def parse_view(text: str) -> tuple[float, float, float, float, float, float]:
    """`X_CM,Y_CM,Z_CM,YAW,PITCH,FOV` as six floats (angles in radians)."""
    try:
        numbers = tuple(float(part) for part in text.split(","))
    except ValueError:
        numbers = ()
    if len(numbers) != 6:
        raise ValueError(f"a view is six numbers, X_CM,Y_CM,Z_CM,YAW,PITCH,FOV (radians): {text!r}")
    return numbers


def lamp_report(package: Path, camera: dict | None, tunables: dict) -> list[dict]:
    """One row per lamp object of `package` that has a source that emits (0 W and black sources are left out), in the order
    of `lights.point[]`, for `camera` (the pose `sh3d_view_to_camera` gives; None: the package's own):
    - `objectId`, `name`;
    - `detail`: `lamps.detail_class` of its first source, `kinds`: `lamps` kind (cover, bulb or none) of each source;
    - `heightPx`: the height of its body's bounding box projected at the package's image size (a corner nearer the camera
      than `NEAR_M` is projected at that depth); 0 for a lamp without a body;
    - `inView`: that box overlaps the image (a lamp without a body: its first source is in the frustum);
    - `visible`: the share of `VISIBLE_SAMPLES` points on its body, sampled by area, that are in the frustum with no triangle
      of another object, glass and alpha-blended materials apart, between them and the camera: as the lamp recon's
      `lamp_body_visibility`. Its own parts never hide it from itself, so a lamp seen from one side counts its far side."""
    scene = _scene(str(Path(package)))
    pose = _Pose(scene.pkg.render["camera"] if camera is None else camera, scene.width, scene.height)
    rows = []
    for object_id, plans in scene.plans(tunables).items():
        body = scene.body(object_id)
        if body is None:
            first = scene.pkg.render["lights"]["point"][plans[0].index]["position"]
            in_view, height, visible = pose.in_frustum(np.asarray(first, dtype=float)[None])[0], 0.0, 0.0
        else:
            height, in_view = pose.box(body.lo, body.hi)
            visible = scene.visible_share(object_id, body, pose)
        rows.append({"objectId": object_id, "name": scene.objects.get(object_id, {}).get("name"),
                     "detail": lamps.detail_class(plans[0], tunables), "kinds": [plan.kind for plan in plans],
                     "heightPx": round(height, 2), "inView": bool(in_view), "visible": round(visible, 4)})
    return rows


def coverage(reports: list[list[dict]]) -> dict:
    """Per class that glows (`CLASSES`), the objectIds of the lamps that some view shows well enough to judge: a row with
    `heightPx` at least `LAMP_MIN_PX` and `visible` at least `LAMP_VISIBLE_MIN`, both in the same view. `reports` has one
    `lamp_report` per view (of one package or of several); a lamp counts once, however many views show it."""
    shown = {detail: set() for detail in CLASSES}
    for report in reports:
        for lamp in report:
            if lamp["detail"] in shown and lamp["heightPx"] >= LAMP_MIN_PX and lamp["visible"] >= LAMP_VISIBLE_MIN:
                shown[lamp["detail"]].add(lamp["objectId"])
    return {detail: sorted(ids) for detail, ids in shown.items()}


# -- the package read once -----------------------------------------------------------------------------------------------

class _Body:
    def __init__(self, triangles: np.ndarray):
        self.triangles = triangles  # (T, 3, 3) float64
        flat = triangles.reshape(-1, 3)
        self.lo, self.hi = flat.min(axis=0), flat.max(axis=0)
        edges = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
        self.area = np.linalg.norm(edges, axis=1) / 2


@cache
def _scene(path: str) -> "_Scene":
    """The package at `path` (a folder holding one, or the `.sh3d_render.json`), read once."""
    target = Path(path)
    if target.is_dir():
        found = sorted(target.glob("*.sh3d_render.json"))
        if len(found) != 1:
            raise ValueError(f"{target} holds {len(found)} .sh3d_render.json files, not one")
        target = found[0]
    return _Scene(load_package(target))


class _Scene:
    def __init__(self, pkg: Package):
        self.pkg = pkg
        self.width, self.height = pkg.render["image"]["width"], pkg.render["image"]["height"]
        self.objects = {}
        node_object = {}
        for obj in pkg.render.get("objects", []):
            self.objects.setdefault(obj["id"], obj)
            for node in obj["nodes"]:
                node_object.setdefault(node, obj["id"])
        self.by_object: dict[str, list[int]] = {}
        blocking = []  # the primitives that stand between a camera and a lamp: not glass, not alpha-blended
        materials = pkg.gltf.json.get("materials", [])
        for i, primitive in enumerate(pkg.gltf.primitives):
            if len(primitive.indices) == 0:
                continue
            owner = node_object.get(primitive.node)
            self.by_object.setdefault(owner, []).append(i)
            if _blocks(materials[primitive.material] if primitive.material is not None else {}):
                blocking.append(i)
        self.blocking = np.array(blocking, dtype=int)
        self.owner = np.array([node_object.get(pkg.gltf.primitives[i].node) for i in blocking], dtype=object)
        corners = [pkg.gltf.primitives[i].positions[pkg.gltf.primitives[i].indices.reshape(-1)] for i in blocking]
        self.lo = np.array([c.min(axis=0) for c in corners], dtype=float).reshape(-1, 3)
        self.hi = np.array([c.max(axis=0) for c in corners], dtype=float).reshape(-1, 3)
        self._triangles: dict[int, np.ndarray] = {}
        self._bodies: dict[str, _Body | None] = {}
        self._plans: dict[str, dict] = {}

    def triangles(self, primitive: int) -> np.ndarray:
        if primitive not in self._triangles:
            p = self.pkg.gltf.primitives[primitive]
            self._triangles[primitive] = p.positions[p.indices].astype(np.float64)
        return self._triangles[primitive]

    def body(self, object_id: str) -> "_Body | None":
        """All triangles of the lamp object's own primitives, or None without any."""
        if object_id not in self._bodies:
            parts = [self.triangles(i) for i in self.by_object.get(object_id, [])]
            self._bodies[object_id] = _Body(np.concatenate(parts)) if parts else None
        return self._bodies[object_id]

    def plans(self, tunables: dict) -> dict[str, list]:
        """`lamps.plan_lamps` per lamp object that has a source that emits, sources in order, for these tunables."""
        key = json.dumps(tunables["lamps"], sort_keys=True)
        if key not in self._plans:
            grouped: dict[str, list] = {}
            for plan, light in zip(lamps.plan_lamps(self.pkg, tunables)[0], self.pkg.render["lights"].get("point", [])):
                if not plan.off:
                    grouped.setdefault(light["objectId"], []).append(plan)
            self._plans[key] = grouped
        return self._plans[key]

    def visible_share(self, object_id: str, body: _Body, pose: "_Pose") -> float:
        """The share of `VISIBLE_SAMPLES` points on `body`, by area, that are in `pose`'s frustum with nothing in the way."""
        if not body.area.sum() > 0:
            return 0.0
        rng = np.random.default_rng(SAMPLE_SEED)
        chosen = rng.choice(len(body.triangles), size=VISIBLE_SAMPLES, p=body.area / body.area.sum())
        u, v = rng.random(VISIBLE_SAMPLES), rng.random(VISIBLE_SAMPLES)
        fold = u + v > 1  # a point of the triangle, uniformly: reflect the other half of the parallelogram
        u, v = np.where(fold, 1 - u, u), np.where(fold, 1 - v, v)
        t = body.triangles[chosen]
        points = t[:, 0] + u[:, None] * (t[:, 1] - t[:, 0]) + v[:, None] * (t[:, 2] - t[:, 0])
        in_frustum = pose.in_frustum(points)
        seen = sum(1 for point, inside in zip(points, in_frustum) if inside and not self._blocked(pose.position, point, object_id))
        return seen / VISIBLE_SAMPLES

    def _blocked(self, origin: np.ndarray, target: np.ndarray, own: str) -> bool:
        """Does a triangle of a blocking primitive of another object cross the segment, `BLOCK_END_M` from its ends excepted?"""
        along = target - origin
        length = float(np.linalg.norm(along))
        if length <= 2 * BLOCK_END_M or not len(self.blocking):
            return False
        direction = along / length
        parallel = np.abs(direction) <= 1e-12
        with np.errstate(divide="ignore", invalid="ignore"):
            inverse = np.where(parallel, np.inf, 1.0 / np.where(parallel, 1.0, direction))
            t1, t2 = (self.lo - origin) * inverse, (self.hi - origin) * inverse
        inside = (origin >= self.lo) & (origin <= self.hi)
        enter = np.where(parallel, np.where(inside, -np.inf, np.inf), np.minimum(t1, t2))
        leave = np.where(parallel, np.where(inside, np.inf, -np.inf), np.maximum(t1, t2))
        candidates = np.flatnonzero(np.maximum(enter.max(axis=1), 0) <= np.minimum(leave.min(axis=1), length))
        for k in candidates:
            if self.owner[k] != own and _segment_crosses(origin, direction, length, self.triangles(int(self.blocking[k]))):
                return True
        return False


def _blocks(material: dict) -> bool:
    """Does a surface of this glTF material hide what is behind it? Not glass, and not alpha-blended or alpha under 1: the
    recon's `transparent` and `blend`."""
    transmission = material.get("extensions", {}).get("KHR_materials_transmission")
    if transmission is not None and transmission.get("transmissionFactor", 1) > 0:
        return False
    if material.get("alphaMode", "OPAQUE") in ("BLEND", "MASK"):
        return False
    return material.get("pbrMetallicRoughness", {}).get("baseColorFactor", [1, 1, 1, 1])[3] >= 1


def _segment_crosses(origin: np.ndarray, direction: np.ndarray, length: float, triangles: np.ndarray) -> bool:
    """Does a segment of `length` from `origin` along `direction` cross any of `triangles` (T, 3, 3), two-sided, further than
    `BLOCK_END_M` from both ends? (Moeller-Trumbore, as the recon's `seg_hits`.)"""
    v0 = triangles[:, 0]
    e1, e2 = triangles[:, 1] - v0, triangles[:, 2] - v0
    p = np.cross(direction, e2)
    det = np.einsum("tk,tk->t", e1, p)
    ok = np.abs(det) > _PARALLEL_DET
    inverse = np.where(ok, 1.0 / np.where(ok, det, 1.0), 0.0)
    to_origin = origin - v0
    u = np.einsum("tk,tk->t", to_origin, p) * inverse
    q = np.cross(to_origin, e1)
    v = (q @ direction) * inverse
    t = np.einsum("tk,tk->t", e2, q) * inverse
    hit = (ok & (u >= -_BARYCENTRIC_SLACK) & (v >= -_BARYCENTRIC_SLACK) & (u + v <= 1 + _BARYCENTRIC_SLACK)
           & (t > BLOCK_END_M) & (t < length - BLOCK_END_M))
    return bool(hit.any())


class _Pose:
    """A pinhole camera at an image size: what is in its frustum, and where a box lands in pixels."""

    def __init__(self, camera: dict, width: int, height: int):
        self.position = np.asarray(camera["position"], dtype=float)
        self.forward = np.asarray(camera["forward"], dtype=float)
        self.forward /= np.linalg.norm(self.forward)
        right = np.cross(self.forward, np.asarray(camera["up"], dtype=float))
        self.right = right / np.linalg.norm(right)
        self.up = np.cross(self.right, self.forward)
        self.tan_h = math.tan(math.radians(camera["horizontalFov_deg"]) / 2)
        self.tan_v = self.tan_h * height / width
        self.focal_px = (width / 2) / self.tan_h
        self.width, self.height = width, height

    def _camera_space(self, points: np.ndarray):
        d = points - self.position
        return d @ self.right, d @ self.up, d @ self.forward

    def in_frustum(self, points: np.ndarray) -> np.ndarray:
        """Per point (N, 3): in front of the camera and inside its field of view."""
        x, y, depth = self._camera_space(points)
        in_front = depth > 0
        safe = np.where(in_front, depth, 1.0)
        return in_front & (np.abs(x / safe) <= self.tan_h) & (np.abs(y / safe) <= self.tan_v)

    def box(self, lo: np.ndarray, hi: np.ndarray) -> tuple[float, bool]:
        """(the projected height in pixels of the box `lo`..`hi`, whether it overlaps the image)."""
        corners = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
        x, y, depth = self._camera_space(corners)
        if not (depth > 0).any():
            return 0.0, False
        depth = np.maximum(depth, NEAR_M)
        px = self.width / 2 + self.focal_px * x / depth
        py = self.height / 2 - self.focal_px * y / depth
        overlaps = px.max() >= 0 and px.min() <= self.width and py.max() >= 0 and py.min() <= self.height
        return float(py.max() - py.min()), bool(overlaps)


# -- the command line ----------------------------------------------------------------------------------------------------

def _view_json(view: tuple) -> dict:
    return dict(zip(("x_cm", "y_cm", "z_cm", "yaw", "pitch", "fov"), view))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Which lamps a camera shows, and how large.")
    parser.add_argument("package", help="a scene-contract package: its .sh3d_render.json, or the folder that holds one")
    parser.add_argument("--view", action="append", type=parse_view, metavar="X_CM,Y_CM,Z_CM,YAW,PITCH,FOV",
                        help="an SH3D camera: X_CM,Y_CM,Z_CM in centimetres (y positive to the south), YAW,PITCH,FOV in "
                             "RADIANS (FOV is the horizontal one; a negative pitch looks up), as ComparisonCases.View "
                             "takes them; repeat for several; default: the package's own camera")
    args = parser.parse_args(argv)
    tunables = load_config().tunables
    scene = _scene(str(Path(args.package)))
    views = []
    for view in args.view or [None]:
        camera = None if view is None else sh3d_view_to_camera(*view)
        views.append({"view": "package" if view is None else _view_json(view),
                      "camera": scene.pkg.render["camera"] if camera is None else camera,
                      "lamps": lamp_report(Path(args.package), camera, tunables)})
    print(json.dumps({"package": args.package, "image": {"width": scene.width, "height": scene.height}, "views": views,
                      "coverage": coverage([v["lamps"] for v in views])}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
