# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The linear image of a job, `final.npz`: the pixels of `final.exr` (a denoised Spherical job's are its wrapped denoise,
which `final.exr` cannot hold: engine.wrapped_denoise) with what is needed to tone them again.

`radiance` is scene-referred and linear, (height, width, 3) float32 with the top row first (LuxCore's own buffers are
bottom-up). `unlit_mask` (height, width) and `unlit_colour` (height, width, 3) are the layers of the unlit materials,
which do not take part in the tone; both are None for a job without any. `tonemap` is the package's
`imagePipeline.tonemap` (`auto`, `linear` or `filmic`). The sky layers (AC-12-3) are those of a day job with a sky
picture, and None for any other (and in a file of renderer 0.2.0): `sky_mask` (height, width), how much of each pixel the
sky covers where the camera sees it directly or through architectural glass, whatever the glass passes; `sky_colour`
(height, width, 3), the picture's own colour along the pixel's ray (sRGB, 0 to 1, through glass with the glass's hue,
undimmed); `sky_radiance` (height, width, 3), the radiance the sky puts in the pixel, so that `radiance - sky_radiance`
is the rest of it (tone.py); `sky_transmission` (height, width), what the glass the sky is seen through passes in its
clearest channel (1 for an open window, 0 where there is no sky), which only the physical variant of the composite
reads (tone.GLASS_DIMS_THE_SKY). A file of the look fixes before their final review's fix wave has the first three sky
layers and not `sky_transmission`, which then loads as None.

Since renderer 0.4.0 (Plan 3) the file also records how the job was toned, as optional entries: `white_point`, the
measured, unadapted white point W ((3,) float32, luminance 1; white_point.py); `metered_luminance`, the incident meter
reading (a 0-d float64, grey-card units); `tone_record`, tone.record's dict as JSON in a 0-d unicode array. Files of
0.2.0 and 0.3.0 have none of them: they load as None, and such an image is toned without white balance, by the
reflected meter.

Since renderer 0.7.0 (Plan 6) a job with sky layers also records `sky_paint_factor` (a 0-d float64, optional): the
factor the painted sky is dimmed by in linear light where the windows show it, t(e) of the sun's elevation below the
horizon (sky_factors.paint_factor), 1 above it; tone.py applies it, so a re-tone (Brightness moved after the job) shows
the windows as the job did. It is None, and left out of the file, for an image without sky layers and in every file of
0.6.0 and before, which load it as None and tone as they did (the picture as it is).

Since renderer 0.8.0 (Plan 7, BL-001) a job whose scene draws its sky picture by day and has a lamp's glowing glass records
`sky_glow` (height, width, 3) float32, optional: the glow G of that glass (and of any glow seen through it) where the sky is
seen behind it, 0 elsewhere (sky_layers.read_sky_layers). tone.display takes it out of the radiance there and adds it back
over the painted sky, so a re-tone shows the glow as the job did. It is None, and left out of the file, for every other
image and in every file of 0.7.0 and before, which load it as None and tone as they did.

Since Plan 9 (window and sky, spec section 3.2; after renderer 0.10.4) a job whose scene draws the glass of a door or window
(`extras.sh3d.windowGlass`, materials.WINDOW_GLASS_ID) records `window_mask` (height, width) float32, optional: how much of
each pixel that glass covers, 0 to 1 (engine.window_coverage: the closed window layer through a 3 x 3 box mean). It is
None, and left out of the file, for a scene without window glass, for a job whose tonemap is not `auto`, for a job whose
sun is off (engine.window_mask_of: the window view's exposure is the daytime view's), and in every file
of 0.10.x and before, which load it as None and tone as they did.

Since Plan 9 (window and sky, spec section 3.1, look rule MT7) a job with sky layers records `sky_reflection` (height,
width, 3) float32, optional: R, what the glass reflects where the camera sees the sky picture through it, the raw film's
radiance less the sky's at the pixels the sky covers fully, smoothed by a guided filter, 0 elsewhere
(sky_layers.sky_reflection, sky_layers.smooth_reflection). tone.display adds it over the painted sky, so a re-tone shows
the reflection as the job did. It is None, and left out of the file, for an image
without sky layers and in every file of 0.10.x and before, which load it as None and tone as they did.

The file is a plain NumPy archive, uncompressed (reading it back at 1024 x 768 takes 4 ms, compressing would cost far
more than it saves) and without pickled objects. A layer that is None is left out of it, and loads as None.
"""
import json
import os
from dataclasses import dataclass
from pathlib import Path

import numpy as np

_LAYERS = ("unlit_mask", "unlit_colour", "sky_mask", "sky_colour", "sky_radiance", "sky_transmission",
           "sky_glow", "window_mask", "sky_reflection")  # optional


@dataclass
class LinearImage:
    radiance: np.ndarray
    unlit_mask: np.ndarray | None
    unlit_colour: np.ndarray | None
    tonemap: str
    sky_mask: np.ndarray | None = None
    sky_colour: np.ndarray | None = None
    sky_radiance: np.ndarray | None = None
    sky_transmission: np.ndarray | None = None
    white_point: np.ndarray | None = None
    metered_luminance: float | None = None
    tone_record: dict | None = None
    sky_paint_factor: float | None = None  # after the others, so callers that pass the fields in order keep working
    sky_glow: np.ndarray | None = None  # since 0.8.0, after sky_paint_factor for the same reason
    window_mask: np.ndarray | None = None  # since Plan 9 (window and sky), after sky_glow for the same reason
    sky_reflection: np.ndarray | None = None  # since Plan 9 (window and sky, MT7), after window_mask for the same reason

    def save(self, path: Path) -> None:
        """Writes the archive next to `path` and moves it over `path` in one step, so a reader sees the old file or the
        new one, never half of one. Raises PermissionError when a reader holds `path` open (Windows refuses the move);
        the temporary file is gone either way."""
        path = Path(path)
        temporary = path.with_name(path.name + ".tmp")
        layers = {"radiance": self.radiance, "tonemap": np.array(self.tonemap)}
        for name in _LAYERS:
            if getattr(self, name) is not None:
                layers[name] = getattr(self, name)
        if self.white_point is not None:
            layers["white_point"] = np.asarray(self.white_point, dtype=np.float32)
        if self.metered_luminance is not None:
            layers["metered_luminance"] = np.array(float(self.metered_luminance), dtype=np.float64)
        if self.tone_record is not None:
            layers["tone_record"] = np.array(json.dumps(self.tone_record))
        if self.sky_paint_factor is not None:
            layers["sky_paint_factor"] = np.array(float(self.sky_paint_factor), dtype=np.float64)
        try:
            with open(temporary, "wb") as file:  # a file object: np.savez would append ".npz" to a name
                np.savez(file, **layers)
            os.replace(temporary, path)
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise

    @classmethod
    def load(cls, path: Path) -> "LinearImage":
        with np.load(Path(path), allow_pickle=False) as archive:
            layers = {name: archive[name] for name in archive.files}
        metered = layers.get("metered_luminance")
        record = layers.get("tone_record")
        paint = layers.get("sky_paint_factor")
        return cls(layers["radiance"], layers.get("unlit_mask"), layers.get("unlit_colour"), layers["tonemap"].item(),
                   **{name: layers.get(name) for name in _LAYERS[2:]}, white_point=layers.get("white_point"),
                   metered_luminance=None if metered is None else float(metered),
                   tone_record=None if record is None else json.loads(record.item()),
                   sky_paint_factor=None if paint is None else float(paint))
