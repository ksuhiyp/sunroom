# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The linear image of a job, `final.npz`: the pixels of `final.exr` with what is needed to tone them again.

`radiance` is scene-referred and linear, (height, width, 3) float32 with the top row first (LuxCore's own buffers are
bottom-up). `unlit_mask` (height, width) and `unlit_colour` (height, width, 3) are the layers of the unlit materials,
which do not take part in the tone; both are None for a job without any. `tonemap` is the package's
`imagePipeline.tonemap` (`auto`, `linear` or `filmic`).

The file is a plain NumPy archive, uncompressed (reading it back at 1024 x 768 takes 4 ms, compressing would cost far
more than it saves) and without pickled objects. A layer that is None is left out of it, and loads as None.
"""
import os
from dataclasses import dataclass
from pathlib import Path

import numpy as np


@dataclass
class LinearImage:
    radiance: np.ndarray
    unlit_mask: np.ndarray | None
    unlit_colour: np.ndarray | None
    tonemap: str

    def save(self, path: Path) -> None:
        """Writes the archive next to `path` and moves it over `path` in one step, so a reader sees the old file or the
        new one, never half of one. Raises PermissionError when a reader holds `path` open (Windows refuses the move);
        the temporary file is gone either way."""
        path = Path(path)
        temporary = path.with_name(path.name + ".tmp")
        layers = {"radiance": self.radiance, "tonemap": np.array(self.tonemap)}
        for name in ("unlit_mask", "unlit_colour"):
            if getattr(self, name) is not None:
                layers[name] = getattr(self, name)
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
        return cls(layers["radiance"], layers.get("unlit_mask"), layers.get("unlit_colour"),
                   layers["tonemap"].item())
