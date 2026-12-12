# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The window view's figures (look rules EX2 and MT7; Phase 2 Plan 9 spec sections 3.1 and 3.2) of a comparison run against
an older one. A measuring tool, not product code; Task 13 reads the GPU comparison runs with it.

    window_figures.py --new RUN --old RUN --cases ID,...

`RUN` is a comparison run folder (WSL or Windows path) and a case's job is `RUN/<case>/gpu/` (`final.png`, `final.npz`), as
`compare.py` writes it. One JSON line per case, `{"case": ID, "new": figures, "old": figures, "notes": [...]}`, goes to
stdout. Both runs are measured over the pixels of the **new** run's `window_mask` (w >= 0.5), since an old run has none
(the mask is the glass of the doors and windows the camera sees, `extras.sh3d.windowGlass`, written to `final.npz` only when
the scene has window glass). `figures` is `None` for a run that cannot be measured, and `notes` says why: no `window_mask` in
the new run (the case is listed with the note and no figures), an empty mask, a missing job in either run, an old image of
another size than the new mask (nothing is resampled). The exit code is 0 whatever the notes say.

The figures (`figures`), over the mask:
- `viewPixels`: the pixels of the mask;
- `share250` (EX2): the share of them at code 250 or above in every channel of `final.png` (a clipped view has no sky in
  it);
- `contrast` (EX2): the standard deviation of the luma of `final.png` over them, in 8-bit levels (0 to 255). The luma is
  `clean_check.luma`'s, Rec. 709 weights (0.2126, 0.7152, 0.0722) on the encoded sRGB codes as they are, the weights the
  repo's other image figures (grain, speckles, dots) use;
- `reflectionShare` (MT7): the sum of Y(R) over them divided by the sum of Y(radiance), R the `sky_reflection` layer of
  `final.npz` (what the glass reflects over the painted sky) and Y the Rec. 709 luminance of linear RGB
  (`colorimetry.REC709_Y`, tone.py's), both of linear light; 0 for a file without `sky_reflection`, None when the view has
  no light at all.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from sunroom_render import colorimetry
from sunroom_render.linear_image import LinearImage

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "render-core" / "tools"))
import clean_check  # noqa: E402  (luma: one definition with the other image figures)

MASK_MIN = 0.5  # a pixel is in the view when the window coverage w is at least this
CLIPPED_CODE = 250  # EX2: a pixel is clipped when every channel is at this code or above


def window_mask(npz: Path) -> np.ndarray | None:
    """The boolean (w >= 0.5) of `npz`'s `window_mask`, or None when the file has none."""
    mask = LinearImage.load(npz).window_mask
    return None if mask is None else np.nan_to_num(mask, nan=0.0) >= MASK_MIN


def figures(final_png: Path, npz: Path, mask: np.ndarray) -> dict:
    """The view's figures (module docstring) of `final_png` and `npz` over the boolean `mask`. ValueError when the image is
    not the mask's size."""
    codes = np.asarray(Image.open(final_png).convert("RGB"))
    image = LinearImage.load(npz)
    for name, shape in (("final.png", codes.shape[:2]), ("final.npz", image.radiance.shape[:2])):
        if shape != mask.shape:
            raise ValueError(f"{name} has size {shape[1]} x {shape[0]}, the mask {mask.shape[1]} x {mask.shape[0]}")
    view = codes[mask]
    pixels = int(mask.sum())
    if pixels == 0:
        return {"viewPixels": 0, "share250": None, "contrast": None, "reflectionShare": None}
    light = float((image.radiance[mask].astype(np.float64) @ colorimetry.REC709_Y).sum())
    if image.sky_reflection is None:
        reflection = 0.0
    elif light > 0:
        reflection = float((image.sky_reflection[mask].astype(np.float64) @ colorimetry.REC709_Y).sum()) / light
    else:
        reflection = None
    return {"viewPixels": pixels,
            "share250": float((view >= CLIPPED_CODE).all(axis=1).mean()),
            "contrast": float(clean_check.luma(view).std()),
            "reflectionShare": reflection}


def _job(run: Path, case: str) -> tuple[Path, Path]:
    """`RUN/<case>/gpu/final.png` and `final.npz`."""
    folder = Path(run) / case / "gpu"
    return folder / "final.png", folder / "final.npz"


def _missing(run: Path, case: str, label: str) -> str | None:
    """A note when the job of `case` in `run` lacks `final.png` or `final.npz`, else None."""
    png, npz = _job(run, case)
    gone = [path.name for path in (png, npz) if not path.is_file()]
    return f"the {label} run has no {' or '.join(gone)} in {png.parent}" if gone else None


def measure_case(new: Path, old: Path, case: str) -> dict:
    """`{"new": figures, "old": figures, "notes": [...]}` of one case, both over the new run's `window_mask`."""
    notes: list[str] = []
    result = {"new": None, "old": None, "notes": notes}
    problem = _missing(new, case, "new")
    if problem:
        notes.append(problem)
        return result
    mask = window_mask(_job(new, case)[1])
    if mask is None:
        notes.append("the new run's final.npz has no window_mask (a scene without window glass, or a render from before "
                     "the window view): nothing to measure")
        return result
    if not mask.any():
        notes.append("the new run's window_mask is below 0.5 everywhere: the camera sees no window glass")
        return result
    for label, run in (("new", new), ("old", old)):
        problem = _missing(run, case, label)
        if problem:
            notes.append(problem)
            continue
        try:
            result[label] = figures(*_job(run, case), mask)
        except ValueError as error:
            notes.append(f"the {label} run's {error}: not measured")
    return result


def measure_runs(new: Path, old: Path, cases: list[str]) -> dict:
    """`measure_case` for each case id, keyed by id."""
    return {case: measure_case(Path(new), Path(old), case) for case in cases}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--new", required=True, help="the new comparison run folder (the mask is read from it)")
    parser.add_argument("--old", required=True, help="the older comparison run folder")
    parser.add_argument("--cases", required=True, help="case ids, comma-separated")
    args = parser.parse_args(argv)
    import bounce_room  # lazy: fixturegen and the renderer's config come with it
    new, old = bounce_room.local_path(args.new), bounce_room.local_path(args.old)
    for case in (c for c in args.cases.split(",") if c):
        print(json.dumps({"case": case, **measure_case(new, old, case)}, allow_nan=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
