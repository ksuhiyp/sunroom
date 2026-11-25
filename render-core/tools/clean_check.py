# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""How clean a render is (UC-20): speckles, grain, the grid pattern, the brightest highlights and the light a clamp
takes out, per package and setting.

    render-core/.venv/bin/python render-core/tools/clean_check.py [NAME=]PACKAGE... [--preset NAME] [--clamp V ...]
        [--sampler SPEC ...] [--denoise | --no-denoise] [--wsl] [--region X0,Y0,X1,Y1] [--tag WORD]

Renders each package (its `.sh3d_render.json`; the `.glb` it names sits beside it) with each setting, one render at a
time, on the installed Windows renderer (`%LOCALAPPDATA%\\Sunroom\\renderer`, its `python.exe` and `sunroom_render`, on
the GPU), or with `--wsl` in WSL with `render-core/.venv` (on the CPU). Each package is copied once into the run
folder, `%LOCALAPPDATA%\\Sunroom\\compare\\clean-<yyyyMMdd-HHmmss>\\<package>\\package\\` (`clean-<WORD>-<...>` with
`--tag WORD`, such as `clean-night-...`; never into `...\\Sunroom\\jobs`, never rendered in place); each render runs
there, and its images (`final.png`, `final.npz`, `final.exr`, `preview.png`, the OIDN guides) and `renderer.log` are
then moved into `<package>\\<setting>\\`, beside `setting.json` and the worker's stderr. A setting is one clamp value
and one sampler spec (every combination of the two lists):

- `--clamp V`: the firefly clamp, LuxCore's `path.clamping.variance.maxvalue`, in its radiance units; 0 is off. It
  replaces both `render.radianceClamp` (packages with the sun on) and `render.radianceClampNight` (sun off), so the
  job uses it whichever its package is. `Nx` is N times the renderer's own `tone.referenceLuminance` (208.13 since the
  look fixes' fix wave, so `100x` is 20813; the configured day clamp, `render.radianceClamp`, is 90000, chosen by
  its light loss and no multiple of it): to compare with the configured clamps, give absolute values. Without
  `--clamp`, the renderer's own value for the package (`engine.radiance_clamp`). Put the packages before `--clamp`,
  which takes every value after it.
- `--sampler SPEC`: LuxCore properties set over the job's own, `NAME=VALUE[,NAME=VALUE...]` (the sampler's, such as
  `sampler.type=RANDOM` or `sampler.sobol.adaptive.strength=0`, or any other: `batch.haltspp=64`,
  `film.imagepipelines.1.0.prefilter.enable=1`), or `default` for none.

Prints one JSON line per render: the package, the setting, the renderer's device, samples and render time, and

- `speckles`: isolated bright pixels of final.png (more than 96 of 255 above the brightest of their 8 neighbours), as
  `ImageMetrics.isolatedBrightPixels` counts them in the plugin (`speckles` below);
- `grain`: the share of the pixels in the flat areas of final.png that are bright dots, at least 32 levels above the
  mean of their 3 x 3 box (`grain` below, as `ImageMetrics.grain` counts it in the plugin; the fine grain that
  `speckles` misses, and the figure `compare.py --summary` reports per case);
- `gridPeak`: the largest peak of the 2-D FFT of the luma of a flat region of final.png, other than the mean and the
  shading (`grid_peak` below), relative to the mean, and the region (`--region`, or the flattest one found); null, with
  a note, when no region is flat and mid-grey (a dark night render can have none: give `--region` then);
- `brightest1pct`: the mean Rec. 709 luminance of the brightest 1 % of final.npz's linear pixels, to see a clamp
  darken the highlights;
- `paneNoise`: the grain inside the windows where the camera sees the sky picture (AC-12-3; the look fixes' final
  review C1): the mean difference, in levels, of a pixel's luma from the mean of its 8 neighbours' in final.png, over
  the pixels whose 5 x 5 neighbourhood lies wholly at final.npz's `sky_mask` 0.5 or more (`pane_noise` below; the
  window's own edges left out); null for a render without a sky layer (a physical sky, a night). The proposed bar is
  `checks.paneNoiseMax`;
- `lightLoss`: the share of the image's light the setting's clamp takes out, against the unclamped render of the same
  package and sampler spec in this run (`--clamp 0`, which then renders first): 1 - mean(Y) / mean(Y unclamped) of
  final.npz's linear pixels, the pixels where the camera sees the sky picture (`sky_mask` 0.5 or more in either
  render) left out (`light_loss` below; look fixes design §6.2, the bar `checks.dayClampLightLossMax`). Only on the
  lines of a run with `--clamp 0`, and not on the unclamped render's own line.

Two more definitions live here, as functions, for `compare.py --summary` to report per case (Plan 5, UC-41; they are
not part of a render's JSON line): `dot_mask(rgb8, step)`, the pixels whose luma is more than `step` codes above the
median of their 5 x 5 neighbourhood, and `light_flat_mask(albedo)`, the light flat surfaces of an albedo layer (luma above
0.5 and an even 5 x 5 window): the summary's `dots` counts the first at 16 and 32 codes over the whole frame and at 16
inside the second.

A number that cannot be measured (no flat region, an unreadable `final.png` or `final.npz`) is null or left out, and
`measureNotes` says why: the run goes on. Progress goes to stderr. Exit code 1 when a render did not end `done`. The
worker side (`--worker`) is what runs a render, in the renderer's own Python: it is not for people.
"""
import argparse
import json
import math
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

REPO = Path(__file__).resolve().parents[2]
VENV_PYTHON = REPO / "render-core" / ".venv" / "bin" / "python"
SPECKLE_STEP = 96  # of 255: the speckle metric's definition (ImageMetrics.isolatedBrightPixels), not a threshold
GRAIN_TILE = 16  # grain: the side of the square tiles the image is cut into, from (0, 0); partial tiles are dropped
GRAIN_BLOCK = 4  # grain: a tile is judged flat on the means of its GRAIN_BLOCK x GRAIN_BLOCK blocks
GRAIN_FLAT = 2  # grain: a tile is flat when its block means have a standard deviation below this, in luma levels
GRAIN_DOT = 32  # grain: a pixel is a dot when its luma is at least this many levels above its 3 x 3 box mean
BRIGHTEST_SHARE = 0.01  # brightest1pct: the brightest 1 % of the pixels
REGION_SIDE = 64  # gridPeak: the side of the square region the flattest one is looked for at
REGION_STEP = 16  # gridPeak: where the candidate regions start, every REGION_STEP pixels
CELL = 8  # gridPeak: flatness is judged on the means of CELL x CELL cells, which average out any fine pattern
REGION_LUMA = (32, 224)  # gridPeak: a candidate region's luma stays within these: noise neither crushed nor clipped
SHADING_CUTOFF = 2  # gridPeak: frequencies of at most this many cycles per region (in x and y) are shading, not a grid
PANE_REACH = 2  # paneNoise: a pixel counts when every pixel within this many of it is at sky_mask 0.5 or more
DOT_WINDOW = 5  # dot_mask: the side of the neighbourhood whose median a dot is measured against
LIGHT_FLAT_ALBEDO = 0.5  # light_flat_mask: a surface is light when its albedo's luma is above this
LIGHT_FLAT_RANGE = 0.1  # light_flat_mask: and flat when its 5 x 5 window's range is under this share of the window's mean
LIGHT_FLAT_FLOOR = 0.02  # ... or under this absolute range, whichever is larger
MOVED = ("final.png", "final.npz", "final.exr", "preview.png", "renderer.log", "albedo.exr", "normal.exr")
_REC709 = np.array([0.2126, 0.7152, 0.0722])
_REC709_10K = np.array([2126, 7152, 722], dtype=np.int64)  # the same weights times 10000, for exact integer luma


def log(message: str) -> None:
    print("clean_check: " + message, file=sys.stderr, flush=True)


# ---- the numbers ----

def luma(rgb8) -> np.ndarray:
    """Rec. 709 luma of 8-bit sRGB values (the encoded values, weighted as they are), float64, 0..255."""
    return np.asarray(rgb8, dtype=np.float64)[..., :3] @ _REC709


def speckles(rgb8) -> int:
    """Isolated bright pixels: those whose luma exceeds the brightest of their 3 x 3 neighbours (the 8 around them) by
    more than SPECKLE_STEP (of 255), so two adjacent fireflies are not counted. The border rows and columns, with no
    full neighbourhood, are never counted. The same count as the plugin's ImageMetrics.isolatedBrightPixels, in the
    same exact integers (the luma times 10000)."""
    y = np.asarray(rgb8, dtype=np.int64)[..., :3] @ _REC709_10K
    height, width = y.shape
    if height < 3 or width < 3:
        return 0
    windows = np.lib.stride_tricks.sliding_window_view(y, (3, 3)).reshape(height - 2, width - 2, 9)
    brightest = np.delete(windows, 4, axis=-1).max(axis=-1)  # of the 8 around the pixel
    return int(np.count_nonzero(y[1:-1, 1:-1] - brightest > SPECKLE_STEP * 10000))


def grain(rgb8) -> float:
    """The fine grain of the flat areas of an 8-bit sRGB image (height, width, 3 or more): the share of the pixels in
    flat areas that are bright dots. It counts what the eye sees as white dots on a wall or a ceiling, which `speckles`
    (isolated pixels more than 96 levels above their neighbours) is too coarse for and the deviation of the luma
    noise averages away. The same number as the plugin's `ImageMetrics.grain`, exactly: it is worked out in integers
    (the luma times 10000), so no pixel can fall on either side of a limit by rounding. The definition:

    1. luma Y = 0.2126 R + 0.7152 G + 0.0722 B of the encoded values (Rec. 709, 0..255);
    2. the image is cut into GRAIN_TILE x GRAIN_TILE tiles from (0, 0); partial tiles at the right and bottom edges
       are dropped (an image smaller than a tile has none);
    3. a tile is flat when the population standard deviation (ddof 0) of the means of its 16 non-overlapping
       GRAIN_BLOCK x GRAIN_BLOCK blocks is below GRAIN_FLAT levels; edges and gradients are not flat, so no edge is
       counted;
    4. in a flat tile, a pixel of the tile's 14 x 14 interior is a dot when its Y minus the mean of the 3 x 3 box around
       it (the pixel included) is at least GRAIN_DOT levels; the box of an interior pixel lies inside the tile, so an
       edge in the next tile never makes a dot;
    5. grain = the dots over the interior pixels of all flat tiles, a share between 0 and 1, and 0.0 when no tile is
       flat.

    The constants are this measure's definition, not pass bars (the bar is `checks.nightGrainOverDayMax`, on the
    figure `compare.look_summary` reports). A tile with more than a few very bright dots stops being flat (two white
    dots on grey already make the block means vary by 2.6 levels), so a tile that is all dots is left out."""
    y = np.asarray(rgb8, dtype=np.int64)[..., :3] @ _REC709_10K  # exact: the luma times 10000
    height, width = y.shape
    rows, columns = height // GRAIN_TILE, width // GRAIN_TILE
    if rows == 0 or columns == 0:
        return 0.0
    padded = np.pad(y, 1, mode="edge")  # the outer ring of a tile is not counted: only its interior pixels
    around = sum(padded[dy:dy + height, dx:dx + width] for dy in range(3) for dx in range(3))  # box sums, centre in
    cut = rows * GRAIN_TILE, columns * GRAIN_TILE

    def tiles(plane):  # (rows, GRAIN_TILE, columns, GRAIN_TILE)
        return plane[:cut[0], :cut[1]].reshape(rows, GRAIN_TILE, columns, GRAIN_TILE)

    per_block = GRAIN_TILE // GRAIN_BLOCK
    blocks = per_block * per_block
    sums = tiles(y).reshape(rows, per_block, GRAIN_BLOCK, columns, per_block, GRAIN_BLOCK).sum(axis=(2, 5))
    # blocks x sum(s^2) - sum(s)^2 is (blocks x one block's pixels x 10000)^2 times the variance of the block means
    spread = blocks * (sums ** 2).sum(axis=(1, 3)) - sums.sum(axis=(1, 3)) ** 2
    flat = spread < GRAIN_FLAT ** 2 * (blocks * GRAIN_BLOCK ** 2 * 10000) ** 2
    if not flat.any():
        return 0.0
    dots = tiles(9 * y - around >= 9 * GRAIN_DOT * 10000)[:, 1:-1, :, 1:-1]  # 9 (Y - box mean) >= 9 GRAIN_DOT
    counted = int(flat.sum()) * (GRAIN_TILE - 2) ** 2
    return int(dots.sum(axis=(1, 3))[flat].sum()) / counted


def dot_excess(rgb8) -> np.ndarray:
    """For each pixel of an 8-bit sRGB image (height, width, 3 or more) its luma minus the median luma of its 5 x 5
    neighbourhood (the pixel included, reflect padding at the borders), times 10000, as exact integers: the luma is
    `luma` (Rec. 709 of the encoded values) times 10000, and the median of 25 integers is one of them. Integers because
    a dot is *more than* a step: in floats the luma of grey 144 is 144.00000000000003, so 16 codes over grey 128 would
    count as more than 16."""
    y = (np.asarray(rgb8, dtype=np.int64)[..., :3] @ _REC709_10K).astype(np.int32)  # 255 x 10000 fits
    reach, size = DOT_WINDOW // 2, DOT_WINDOW ** 2
    windows = np.lib.stride_tricks.sliding_window_view(np.pad(y, reach, mode="reflect"), (DOT_WINDOW, DOT_WINDOW))
    median = np.partition(windows.reshape(*y.shape, size), size // 2, axis=-1)[..., size // 2]
    return y - median


def dot_mask(rgb8, step: int) -> np.ndarray:
    """The dots of an 8-bit sRGB image (height, width, 3 or more): a (height, width) boolean array, True where the
    Rec. 709 luma of the pixel's codes (`luma`) minus the median of its 5 x 5 neighbourhood (reflect padding, the
    pixel included) is greater than `step` codes. The brainstorm's dots (`dotlib.py` of the Plan 5 trial's diagnosis
    scripts), at 16 or 32 codes; `compare.py --summary` counts them per case (`dots`). Exact: see `dot_excess`."""
    return dot_excess(rgb8) > step * 10000


def light_flat_mask(albedo) -> np.ndarray:
    """The light, flat surfaces of a linear albedo image (height, width, 3), such as the `albedo` layer of
    measure.npz: a (height, width) boolean array. With `a` the Rec. 709 luma of the albedo, a pixel is light and flat
    when `a` is above 0.5 and the range of its 5 x 5 window of `a` (reflect padding, the pixel included), max minus
    min, is under the larger of 10 % of the window's mean and 0.02. Walls, ceilings and light floors: not texture, an
    edge or a dark surface, where a bright dot is the picture's own."""
    a = np.asarray(albedo, dtype=np.float64)[..., :3] @ _REC709
    reach = DOT_WINDOW // 2
    windows = np.lib.stride_tricks.sliding_window_view(np.pad(a, reach, mode="reflect"), (DOT_WINDOW, DOT_WINDOW))
    spread = windows.max(axis=(-2, -1)) - windows.min(axis=(-2, -1))
    limit = np.maximum(LIGHT_FLAT_RANGE * windows.mean(axis=(-2, -1)), LIGHT_FLAT_FLOOR)
    return (a > LIGHT_FLAT_ALBEDO) & (spread < limit)


def flattest_region(rgb8, side=REGION_SIDE) -> tuple[int, int, int, int]:
    """(x0, y0, x1, y1) of the side x side square, starting every REGION_STEP pixels, whose CELL x CELL cell means vary
    least relative to their mean, among those whose cell means all lie within REGION_LUMA. ValueError if none does."""
    y = luma(rgb8)
    height, width = y.shape
    best, best_spread = None, math.inf
    for y0 in range(0, height - side + 1, REGION_STEP):
        for x0 in range(0, width - side + 1, REGION_STEP):
            block = y[y0:y0 + side, x0:x0 + side]
            cells = block.reshape(side // CELL, CELL, side // CELL, CELL).mean(axis=(1, 3))
            if cells.min() < REGION_LUMA[0] or cells.max() > REGION_LUMA[1]:
                continue
            spread = cells.std() / cells.mean()
            if spread < best_spread:
                best, best_spread = (x0, y0, x0 + side, y0 + side), spread
    if best is None:
        raise ValueError(f"no {side} x {side} region of the image has its luma within {REGION_LUMA}")
    return best


def grid_peak(rgb8, region: tuple[int, int, int, int]) -> float:
    """The grid pattern's strength in `region` (x0, y0, x1, y1) of the image: the largest magnitude of the 2-D FFT of
    the region's luma at a frequency above SHADING_CUTOFF cycles per region in x or y, over the magnitude at 0 (the
    sum, so the result is relative to the mean). A best-fit plane is taken off the luma first, so a light gradient
    across the region does not leak into the spectrum; the lowest frequencies, which a curved gradient still fills,
    are left out. A pattern of amplitude a on a mean m gives a / (2 m); white noise of deviation s gives about
    s / (m sqrt(pixels))."""
    x0, y0, x1, y1 = region
    y = luma(rgb8)[y0:y1, x0:x1]
    height, width = y.shape
    rows, columns = np.mgrid[0:height, 0:width]
    plane = np.column_stack([np.ones(y.size), columns.ravel(), rows.ravel()])
    fit, *_ = np.linalg.lstsq(plane, y.ravel(), rcond=None)
    spectrum = np.abs(np.fft.fft2(y - (plane @ fit).reshape(height, width)))
    fy = np.abs(np.fft.fftfreq(height) * height)[:, None]
    fx = np.abs(np.fft.fftfreq(width) * width)[None, :]
    spectrum[(fy <= SHADING_CUTOFF) & (fx <= SHADING_CUTOFF)] = 0
    return float(spectrum.max() / (y.sum()))


def pane_region(sky_mask) -> np.ndarray:
    """The pixels `pane_noise` measures: those whose PANE_REACH-pixel neighbourhood ((2 PANE_REACH + 1)^2 pixels, the
    image's edge pixels standing for those beyond it) lies wholly at `sky_mask` 0.5 or more: inside the windows where
    the camera sees the sky picture, the window's own edges (the frame beside a pane, which the pixel filter spreads over
    two pixels) left out. Booleans, (height, width)."""
    inside = np.asarray(sky_mask) >= 0.5  # a NaN is not inside
    height, width = inside.shape
    padded = np.pad(inside, PANE_REACH, mode="edge")
    side = 2 * PANE_REACH + 1
    return np.logical_and.reduce([padded[row:row + height, column:column + width]
                                  for row in range(side) for column in range(side)])


def pane_noise(rgb8, sky_mask) -> float | None:
    """The grain of the panes of an 8-bit sRGB image (height, width, 3 or more) whose `sky_mask` (its final.npz's,
    height x width) says where the camera sees the sky picture: the mean over `pane_region` of |Y - the mean of the 8
    pixels around it|, Y the luma (Rec. 709, 0..255; the image's edge pixels stand for those beyond it), in levels. A
    flat pane measures 0; seeded Gaussian noise of sigma levels, about 0.85 sigma. None when `sky_mask` is None or no
    pixel is in the region. (The final review's measure of the speckled panes: Example7 18.5, Tiny Flat 8.2 before its
    fix, against about 0.3 in Plan 2's and SunFlow's images.)"""
    if sky_mask is None:
        return None
    region = pane_region(sky_mask)
    if not region.any():
        return None
    y = luma(rgb8)
    height, width = y.shape
    padded = np.pad(y, 1, mode="edge")
    around = sum(padded[row:row + height, column:column + width] for row in range(3) for column in range(3)) - y
    return float(np.abs(y - around / 8)[region].mean())


def sky_exclude(*images) -> np.ndarray | None:
    """The pixels `light_loss` leaves out: where the camera sees the sky picture, `sky_mask` 0.5 or more (the half
    coverage the automatic exposure leaves out too, `tone.left_out`) in any of `images` (`LinearImage`s of one view:
    two renders' masks can differ by noise at a window's edge). None when none of them has a sky layer (a physical
    sky, or a night)."""
    masks = [np.asarray(image.sky_mask) >= 0.5 for image in images if image.sky_mask is not None]
    return np.logical_or.reduce(masks) if masks else None


def light_loss(clamped, unclamped, exclude: np.ndarray | None) -> float:
    """The share of the light a clamp takes out of an image: 1 - mean(Y of `clamped`) / mean(Y of `unclamped`), Y the
    Rec. 709 luminance of the `LinearImage`s' linear radiance, over the pixels that `exclude` (booleans, height x width,
    True = left out; None leaves none out) does not leave out and that are finite in both. The sky seen directly is
    left out (`sky_exclude`): those pixels show the sky picture's own colour, not the clamped light, and its radiance,
    10^4 and more, would swamp the room's (look fixes design §6.2). NaN when no pixel is left or the unclamped mean is
    not above 0."""
    before = np.asarray(unclamped.radiance, dtype=np.float64) @ _REC709
    after = np.asarray(clamped.radiance, dtype=np.float64) @ _REC709
    if before.shape != after.shape:
        raise ValueError(f"image shapes {after.shape} (clamped) and {before.shape} (unclamped) differ")
    keep = np.isfinite(before) & np.isfinite(after)
    if exclude is not None:
        keep &= ~np.asarray(exclude, dtype=bool)
    if not keep.any() or not before[keep].mean() > 0:
        return math.nan
    return float(1 - after[keep].mean() / before[keep].mean())


def brightest_mean(radiance, share=BRIGHTEST_SHARE) -> float:
    """The mean Rec. 709 luminance of the brightest `share` of the pixels of a linear image (height, width, 3); the
    pixels that are not finite are left out."""
    y = np.asarray(radiance, dtype=np.float64) @ _REC709
    y = y[np.isfinite(y)]
    count = max(1, int(math.ceil(share * y.size)))
    return float(np.partition(y, y.size - count)[y.size - count:].mean())


# ---- settings ----

def parse_spec(spec: str) -> dict[str, object]:
    """`default` -> {}; `NAME=VALUE,...` -> {NAME: VALUE}, a VALUE read as an int, a float, true/false or a string."""
    if spec == "default":
        return {}
    properties = {}
    for item in spec.split(","):
        name, sep, text = item.partition("=")
        if not sep or not name.strip():
            raise argparse.ArgumentTypeError(f"{item!r} is not NAME=VALUE")
        properties[name.strip()] = _value(text.strip())
    return properties


def _value(text: str):
    for kind in (int, float):
        try:
            return kind(text)
        except ValueError:
            pass
    return {"true": True, "false": False}.get(text.lower(), text)


def parse_clamp(text: str) -> str:
    """`V` (absolute) or `Nx` (N times tone.referenceLuminance), checked; the worker reads it (`work`)."""
    try:
        float(text[:-1] if text.endswith("x") else text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is neither a number nor N followed by x") from None
    return text


def parse_tag(text: str) -> str:
    """A word for the run folder's name: letters, digits, `-` and `_` only (no path)."""
    if not text or not all(c.isascii() and (c.isalnum() or c in "-_") for c in text):
        raise argparse.ArgumentTypeError(f"{text!r} is not a word of letters, digits, - and _")
    return text


def is_off(clamp: str) -> bool:
    """Whether a clamp as given (`V` or `Nx`) is 0: no clamp."""
    return float(clamp[:-1] if clamp.endswith("x") else clamp) == 0


def clamps_in_order(clamps: list[str] | None) -> list[str | None]:
    """The clamps to render, the unclamped ones first (in their order, then the others in theirs), so that every
    clamped render's `lightLoss` can be measured against the unclamped one; [None] (the renderer's own) for none."""
    if not clamps:
        return [None]
    return [clamp for clamp in clamps if is_off(clamp)] + [clamp for clamp in clamps if not is_off(clamp)]


def label(clamp: str | None, spec: str) -> str:
    parts = ([] if clamp is None else [f"clamp-{clamp}"]) + ([] if spec == "default" else [spec])
    name = "_".join(parts) or "default"
    return "".join(c if c.isalnum() or c in "-_.=" else "-" for c in name)


# ---- the worker: one render in the renderer's own Python ----

def work(json_path: Path, setting_path: Path) -> int:
    """Runs one job with the setting in `setting_path` ({"clamp", "luxcore", "device", "preset", "denoise"}) and prints
    its last event, plus the clamp the job had, as one JSON line. Imports the `sunroom_render` of the Python it runs
    in: the installed renderer's on Windows."""
    import pyluxcore
    from sunroom_render import devices
    from sunroom_render.config import Config, load_config
    from sunroom_render.engine import RenderJob, RenderRequest

    setting = json.loads(setting_path.read_text(encoding="utf-8"))
    config = load_config()
    tunables = json.loads(json.dumps(config.tunables))
    clamp = setting["clamp"]
    if clamp is not None:  # both clamps: the job takes the one its package's sun calls for
        value = float(clamp[:-1]) * tunables["tone"]["referenceLuminance"] if clamp.endswith("x") else float(clamp)
        tunables.setdefault("render", {}).update(radianceClamp=value, radianceClampNight=value)
    config = Config(config.thresholds, tunables)
    render = json.loads(json_path.read_text(encoding="utf-8"))
    sun = render["environment"]["sun"]["enabled"]
    used = tunables.get("render", {}).get("radianceClamp" if sun else "radianceClampNight")
    if used is None:  # an installed renderer older than the night clamp: one clamp for every package
        used = tunables.get("render", {}).get("radianceClamp")
    own_settings = RenderJob._settings

    def settings(self, *args, **kwargs):
        properties = own_settings(self, *args, **kwargs)
        for name, value in setting["luxcore"].items():
            properties.Set(pyluxcore.Property(name, value))
        return properties

    RenderJob._settings = settings

    def emit(event: dict) -> None:
        if event["type"] == "status":
            print(f"clean_check worker: {event['phase']}", file=sys.stderr, flush=True)

    request = RenderRequest(json_path, setting["device"], setting["preset"], setting["denoise"])
    done = RenderJob(request, emit, config, devices.probe()).run()
    done["radianceClamp"], done["sun"] = used, sun
    print(json.dumps(done), flush=True)
    return 0 if done["type"] == "done" else 1


# ---- the WSL side ----

def powershell(command: str) -> str:
    run = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
         "[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false; " + command],
        capture_output=True, check=True, stdin=subprocess.DEVNULL, cwd="/mnt/c")
    return run.stdout.decode("utf-8").strip("\r\n")


def wsl_path(windows_path: str) -> Path:
    run = subprocess.run(["wslpath", "-u", windows_path], capture_output=True, check=True, text=True)
    return Path(run.stdout.strip())


def windows_path(path: Path) -> str:
    return subprocess.run(["wslpath", "-w", str(path)], capture_output=True, check=True, text=True).stdout.strip()


def copy_package(json_path: Path, folder: Path) -> Path:
    """The package's JSON and the `.glb` it names, copied into `folder`; returns the copy's JSON path."""
    render = json.loads(json_path.read_text(encoding="utf-8"))
    folder.mkdir(parents=True, exist_ok=True)
    for name in (json_path.name, render["gltf"]["uri"]):
        shutil.copyfile(json_path.parent / name, folder / name)
    return folder / json_path.name


def render(json_path: Path, out: Path, setting: dict, python: list[str], convert) -> dict:
    """One render of the package at `json_path` with `setting`, by the worker in `python`; its images moved into
    `out`. `convert` turns a WSL path into one `python` opens. Returns the worker's JSON line."""
    out.mkdir(parents=True, exist_ok=True)
    setting_path = out / "setting.json"
    setting_path.write_text(json.dumps(setting), encoding="utf-8")
    command = python + [convert(Path(__file__).resolve()), "--worker", convert(json_path), convert(setting_path)]
    with (out / "worker-stderr.log").open("wb") as stderr:
        run = subprocess.run(command, cwd="/mnt/c" if python[0].endswith(".exe") else None,
                             stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=stderr)
    lines = [line for line in run.stdout.decode("utf-8", "replace").splitlines() if line.startswith("{")]
    done = json.loads(lines[-1]) if lines else {"type": "error", "message": f"no output (exit {run.returncode})"}
    for name in MOVED:
        if (json_path.parent / name).exists():
            shutil.move(json_path.parent / name, out / name)
    return done


def measure(out: Path, region: tuple[int, int, int, int] | None, unclamped: Path | None = None) -> dict:
    """speckles, grain, gridPeak (and its region), brightest1pct and paneNoise (3 decimals; null for a render without a
    sky layer) of the render in `out`, and with `unclamped` (the folder of the same package's unclamped render) its
    lightLoss against that one (`light_loss`, the sky left out, 6 decimals). Never raises: what cannot be measured is
    null or left out, and `measureNotes` says why (a dark render with no flat mid-grey region has no gridPeak; a missing
    or broken `final.png` or `final.npz` loses what it gives)."""
    from sunroom_render.linear_image import LinearImage

    result, notes = {}, []
    try:
        with Image.open(out / "final.png") as image:
            rgb8 = np.asarray(image.convert("RGB"))
    except Exception as error:
        rgb8 = None
        notes.append(f"final.png: {type(error).__name__}: {error}")
    if rgb8 is not None:
        result["speckles"] = speckles(rgb8)
        result["grain"] = round(grain(rgb8), 6)
        result |= {"gridPeak": None, "gridRegion": None}
        try:
            found = region or flattest_region(rgb8)
            result |= {"gridPeak": round(grid_peak(rgb8, found), 5), "gridRegion": list(found)}
        except Exception as error:  # ValueError: no flat mid-grey region (a dark render); give --region
            notes.append(f"gridPeak: {type(error).__name__}: {error}")
    linear = None
    try:
        linear = LinearImage.load(out / "final.npz")
        result["brightest1pct"] = round(brightest_mean(linear.radiance), 4)
    except Exception as error:
        notes.append(f"brightest1pct: final.npz: {type(error).__name__}: {error}")
    if rgb8 is not None and linear is not None:
        try:
            noise = pane_noise(rgb8, linear.sky_mask)
            result["paneNoise"] = None if noise is None else round(noise, 3)
        except Exception as error:  # a final.npz whose size is not final.png's
            notes.append(f"paneNoise: {type(error).__name__}: {error}")
    if unclamped is not None:
        try:
            clamped, reference = LinearImage.load(out / "final.npz"), LinearImage.load(unclamped / "final.npz")
            result["lightLoss"] = round(light_loss(clamped, reference, sky_exclude(clamped, reference)), 6)
        except Exception as error:
            notes.append(f"lightLoss: against {unclamped.name}: {type(error).__name__}: {error}")
    if notes:
        result["measureNotes"] = notes
    return result


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["--worker"]:
        return work(Path(argv[1]), Path(argv[2]))
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("packages", nargs="+", metavar="[NAME=]PACKAGE", help="the .sh3d_render.json of each "
                        "package; NAME names its folder in the run (default: the package's folder name)")
    parser.add_argument("--preset", help="the renderer preset (default: each package's own halts)")
    parser.add_argument("--clamp", nargs="+", type=parse_clamp, help="radiance clamp values: V, or N times "
                        "tone.referenceLuminance as Nx; 0 is off (default: the renderer's own)")
    parser.add_argument("--sampler", nargs="+", default=["default"], help="LuxCore property sets, NAME=VALUE[,...], "
                        "or default")
    parser.add_argument("--denoise", dest="denoise", action="store_true", default=None)
    parser.add_argument("--no-denoise", dest="denoise", action="store_false", default=None)
    parser.add_argument("--wsl", action="store_true", help="render in WSL on the CPU, not on the Windows GPU")
    parser.add_argument("--region", help="gridPeak's region X0,Y0,X1,Y1 (default: the flattest one found)")
    parser.add_argument("--tag", type=parse_tag, help="a word in the run folder's name: clean-WORD-<time>")
    args = parser.parse_args(argv)
    for spec in args.sampler:
        parse_spec(spec)  # fails early on a bad spec
    region = tuple(int(v) for v in args.region.split(",")) if args.region else None

    local = powershell("[Console]::Out.Write($env:LOCALAPPDATA)")
    if args.wsl:
        python, convert, device = [str(VENV_PYTHON)], str, "cpu"
    else:
        exe = wsl_path(local + r"\Sunroom\renderer\python\python.exe")
        if not exe.is_file():
            sys.exit(f"clean_check: {exe} not found: run render-core/tools/install_windows.sh")
        python, convert, device = [str(exe), "-X", "utf8"], windows_path, "gpu"
    run = wsl_path(local) / "Sunroom" / "compare" / ("-".join(["clean", *filter(None, [args.tag]),
                                                               time.strftime("%Y%m%d-%H%M%S")]))
    run.mkdir(parents=True)
    log(f"run folder {windows_path(run)}")

    failed = False
    for package in args.packages:
        name, _, path = package.rpartition("=")
        path = Path(path).resolve()
        name = name or path.parent.name
        copy = copy_package(path, run / name / "package")
        unclamped = {}  # sampler spec -> the folder of this package's unclamped render with it
        for clamp in clamps_in_order(args.clamp):
            for spec in args.sampler:
                setting = {"clamp": clamp, "luxcore": parse_spec(spec), "device": device, "preset": args.preset,
                           "denoise": args.denoise}
                out = run / name / label(clamp, spec)
                log(f"{name}: {out.name}")
                done = render(copy, out, setting, python, convert)
                line = {"package": name, "setting": out.name, "clamp": clamp, "sun": done.get("sun"),
                        "radianceClamp": done.get("radianceClamp"), "luxcore": setting["luxcore"],
                        "denoise": args.denoise, "preset": args.preset, "type": done["type"]}
                if done["type"] == "done":
                    off = clamp is not None and is_off(clamp)
                    line |= {"device": done["device"], "samples": done["samples"],
                             "render_s": done["times"]["render_s"], "denoise_s": done["times"]["denoise_s"],
                             "notes": done["notes"], **measure(out, region, None if off else unclamped.get(spec)),
                             "folder": windows_path(out)}
                    if off:
                        unclamped.setdefault(spec, out)
                else:
                    line["message"] = done.get("message")
                    failed = True
                print(json.dumps(line), flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
