# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The camera lenses (AC-16-1, AC-16-2, AC-05-1): which of SH3D's lenses LuxCore draws, with which camera properties.

The contract's `camera.lens` is one of four names. LuxCore's own cameras draw three of them:

- `pinhole` (SH3D's Default): LuxCore's `perspective` camera with no lens, its field of view on the image's longer side and
  a screen window one pixel up (`camera_fov_deg`, `screen_window`);
- `normal` (SH3D's Depth of field): the same camera with a thin lens, `lensradius` and `focaldistance` the package's
  `camera.dof` (SunFlow's quantities, audit 2026-11-28-luxcore-lens-tools section 3), autofocus off, no bokeh setting (a
  round aperture); a lens radius of 0 is the pinhole;
- `spherical`: LuxCore's `environment` camera at 360 degrees (an equirectangular panorama), centre column forward, x to the
  right, rows from up to down; no field of view and no screen window. On the GPU its horizon lies on the image's middle
  row, on the CPU one row lower (spike D5, `docs/audit/lenses/gpu-spike/report.md` section 3).

`fisheye` is not drawn: it renders as the Default lens at the square image (TH-25), and `lens_notes` says so.

`camera_props` returns the camera's properties relative to `scene.camera.` and sets every key a lens can set, to the lens's
own value or (for the lens radius) to 0, so a scene kept from an earlier job takes each job's lens whole: nothing of the
previous job's blur or projection is left behind (Plan 7 review focus 1). Everything about the lens that the sky code and the
engine ask (the lens drawn, a pixel's angle, the blur at infinity, the notes) is here too.
"""
import math

PINHOLE, NORMAL, FISHEYE, SPHERICAL = "pinhole", "normal", "fisheye", "spherical"
FISHEYE_NOTE = "fisheye lens rendered as pinhole"


def rendered_lens(camera: dict) -> str:
    """The lens the camera is drawn with: the package's `camera.lens`, the Fisheye as the Default lens. A camera with no lens
    is the Default lens (the schema requires one, so only a hand-built package, in a test, leaves it out)."""
    lens = camera.get("lens", PINHOLE)
    return PINHOLE if lens == FISHEYE else lens


def lens_notes(render: dict) -> list[str]:
    """The notes for what the package asks of the lens and the renderer does not draw: the Fisheye."""
    return [FISHEYE_NOTE] if render["camera"].get("lens") == FISHEYE else []


def camera_fov_deg(horizontal_fov_deg: float, width: int, height: int) -> float:
    """The `fieldofview` LuxCore expects for an image of this shape; the contract's field of view is horizontal.

    LuxCore 2.10.1 applies `fieldofview` to the *longer* image side (measured with renders, see
    test_framing_follows_the_horizontal_fov), so a portrait image needs its vertical field of view; landscape
    and square images keep the horizontal one. (glTF's `yfov` is the other convention: always vertical.)
    """
    if width >= height:
        return horizontal_fov_deg
    return math.degrees(2 * math.atan(math.tan(math.radians(horizontal_fov_deg) / 2) * height / width))


def screen_window(width: int, height: int) -> list[float]:
    """LuxCore's default screen window `[x0, x1, y0, y1]` for this image size, moved down by one pixel.

    LuxCore 2.10.1 draws the image one row below the camera's pinhole projection (R-T8b), horizontal edges 1.0 px
    low and vertical ones within 0.05 px (measured on 19 Nov, test_edges_land_on_the_pinhole_projection). Moving
    the window `y0` and `y1` by minus one pixel, in window units, puts the image back (plus one makes it 2 px low).
    The window is set with the field of view, on every job, because the pixel follows the image size.
    """
    if width >= height:  # `fieldofview` is on the longer side: the window is 2 wide, or 2 high
        x0, x1, y0, y1 = -1.0, 1.0, -height / width, height / width
    else:
        x0, x1, y0, y1 = -width / height, width / height, -1.0, 1.0
    pixel = (y1 - y0) / height
    return [x0, x1, y0 - pixel, y1 - pixel]


def camera_props(camera: dict, image: dict) -> dict[str, object]:
    """LuxCore's camera properties for the package's camera, relative to `scene.camera.` (`type`, `lookat.orig`, ...):
    the perspective camera for the pinhole, the Fisheye (drawn as the pinhole) and the normal lens, the environment camera
    for the spherical one. `camera` is the package's `camera` block, `image` its `image` block."""
    position = [float(x) for x in camera["position"]]
    target = [float(p + f) for p, f in zip(position, camera["forward"])]
    pose = {"lookat.orig": position, "lookat.target": target, "up": [float(x) for x in camera["up"]]}
    lens = rendered_lens(camera)
    if lens == SPHERICAL:
        return {"type": "environment", "environment.degrees": 360.0, **pose}
    width, height = image["width"], image["height"]
    props = {"type": "perspective", **pose,
             "fieldofview": camera_fov_deg(camera["horizontalFov_deg"], width, height),
             "screenwindow": screen_window(width, height),
             "lensradius": 0.0}  # always set: a kept scene's earlier lens is not left behind
    if lens == NORMAL and _lens_radius_m(camera) > 0:  # a lens of radius 0 is the pinhole
        dof = camera["dof"]
        props |= {"lensradius": float(dof["lensRadius_m"]), "focaldistance": float(dof["focusDistance_m"]),
                  "autofocus.enable": False}
    return props


def pixel_angle_rad(camera: dict, image: dict) -> float:
    """The mean angle one pixel spans across the width: the horizontal field of view over the width, 2 pi over the width
    for the panorama. A perspective image's pixels span less towards its edges and more at its centre than this."""
    if rendered_lens(camera) == SPHERICAL:
        return 2 * math.pi / image["width"]
    return math.radians(camera["horizontalFov_deg"]) / image["width"]


def blur_at_infinity_px(camera: dict, image: dict) -> int:
    """How far the thin lens blurs what lies at infinity, in whole pixels: the lens radius over the focus distance (the
    angle of the blur's radius) over a pixel's angle, rounded up; 0 for every other lens and for a lens radius of 0."""
    radius = _lens_radius_m(camera) if rendered_lens(camera) == NORMAL else 0.0
    if radius <= 0:
        return 0
    return math.ceil(radius / camera["dof"]["focusDistance_m"] / pixel_angle_rad(camera, image))


def _lens_radius_m(camera: dict) -> float:
    """The thin lens's radius in metres: `camera.dof.lensRadius_m` of a normal lens, 0 where there is none."""
    return float(camera.get("dof", {}).get("lensRadius_m", 0.0)) if camera.get("lens") == NORMAL else 0.0
