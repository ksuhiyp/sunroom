# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The VRAM and timing spike of P3-3 (Task 1; AC-09-2, AC-07-1, BL-024): the GPU memory a job needs, fitted on a grid of
measured jobs, and the timings Stop and finish are built on (spec docs/superpowers/specs/2026-12-23-phase3-plan3-crash-vram-design.md
sections 5.2 and 5.6).

    render-core/.venv/bin/python render-core/tools/vram_spike.py prepare --out FOLDER (--golden DIR | --textures CxS,...)
    python.exe render-core/tools/vram_spike.py measure --packages DIR... --out FOLDER [--sizes ...] [--tasks auto,double]
                                                       [--sets SPEC] [--no-grid] [--timings d3,d4,d5]
    render-core/.venv/bin/python render-core/tools/vram_spike.py fit RUN/rows.json --out FILE [--total-mb MIB]

`prepare` (WSL) writes the packages of the grid into FOLDER/packages/: the fixture room of tests/fixturegen.py in three
variants (no sky picture; a sky picture; a sky picture with a lamp's glowing glass before it), the golden homes copied from
DIR (an export of GoldenExportWinTest, `plugin/build/windows-out/golden`), and texture packages of make_vram_hog.py (4, 8
and 16 RGB textures of 4096 x 4096, and 4 of each other Pillow mode of D2).

`measure` runs in the installed renderer's Python on Windows (it imports the installed `sunroom_render`), one GPU job at a
time. For each package it builds the scene once (`scene_loader.build_scene`) and, per output set, size and task count, sets
the job's LuxCore settings as the engine does (`RenderJob._settings`, so `engine.film_outputs` and the flags of the set),
reads the GPU memory in use just before the session is created, renders GRID_SAMPLES samples while it samples the memory in
use every SAMPLE_S (NVML through ctypes, nvidia-smi when NVML cannot be loaded), runs the image pipelines and the output
reads a final image makes, closes the session, waits for the memory to come back, and appends one row to FOLDER/rows.json:
`job`, `package`, `outputs`, `width`, `height`, `triangles` (LuxCore's logged count) and `gltfTriangles`, `textureTexels`
by Pillow mode and `textureBytesLogged` (LuxCore's "ImageMaps buffer size"), `beforeMB` (nvidia-smi), `peakMB`,
`measuredMB` = peak - before, LuxCore's logged buffers, `taskCount`, `idleMB`. `--tasks double` sets `opencl.task.count` to
twice LuxCore's logged automatic count. `--timings` measures, at the sizes named, D3 (whether `RenderSession.Stop()` alone
gives the memory back), D4 (each step of the preview, stopped and finished writes, and `Stop()`), D5 (the stretches a stop
cannot interrupt before rendering, and the stopped write) into FOLDER/timings.json; D6 (the renderer's own GPU memory
between jobs) is recorded on every run. Packages and outputs stay on a Windows drive under
%LOCALAPPDATA%\\Sunroom\\compare\\, never in jobs\\.

`fit` (pure, WSL) fits the model need = base + film x pixels + geometry x triangles + textures (D1, least squares with
non-negative terms), takes D2 from the texture packages, the reserve that leaves no job of the grid under-predicted, the
reserve share from the `double` rows, the deadline fits of D5, and writes {"grid", "fit", "misses", "timings"}; it prints
the proposed `memory` and `client` blocks. Exit 3 when a job misses the stop criterion (under-predicted, or over-predicted
by more than max(MISS_OVER_MB, MISS_OVER_SHARE of its need)).
"""
import argparse
import itertools
import json
import math
import os
import re
import shutil
import statistics
import sys
import threading
import time
from pathlib import Path

import numpy as np

MIB = 1 << 20
# The output sets of the model (D1): `plain` is the six outputs every job reads and the PREVIEW pipeline
# (engine.film_outputs), `denoise` AVG_SHADING_NORMAL and the LINEAR pipeline, `unlit` the unlit pair, `sky` the sky's
# RADIANCE_GROUP and the scene's sky markers, `behindGlass` the stop-glass outputs and their groups, `glass` MATERIAL_ID
SETS = ("plain", "denoise", "unlit", "sky", "behindGlass", "glass")
FORCED = ("sky", "behindGlass")  # sets that follow the scene (its light groups), never toggled by `--sets`
RESERVE_STEP_MB = 64  # reserveMB is a multiple of this
SHARE_STEP = 0.01  # reserveShare is rounded up to this
MISS_OVER_MB = 512  # the stop criterion (spec 5.2): over-predicting by more than the larger of these is a miss
MISS_OVER_SHARE = 0.10
SIZE_STEP = 16  # largest_size: a 4:3 size is (4k x SIZE_STEP, 3k x SIZE_STEP), 4096 x 3072 among them
GRID_SAMPLES = 16  # samples a pixel of a grid job: the memory is all allocated at Start, the samples only prove it runs
SAMPLE_S = 0.02  # how often the GPU memory in use is sampled
RETURN_TOLERANCE_MB = 100  # memory "back" when within this of the reading before the job (checks.vramReturnToleranceMB)
RETURN_TIMEOUT_S = 15.0
HALT_TIMEOUT_S = 900.0  # a grid job that has not reached its samples by then is a failure (the first compile included)
FIXTURE_SKY_SIZE = (512, 256)  # the fixture's sky picture, an equirectangular map
HOG_SIDE = 4096  # D2's texture packages: textures of this side
HOG_COUNTS = (4, 8, 16)  # RGB packages of this many textures
MODE_COUNT = 4  # textures of each other mode
D2_MODES = ("L", "LA", "RGB", "RGBA", "I;16", "CMYK", "P")  # Pillow modes measured (P: the golden homes' palette PNGs)
LOG_BUFFER = re.compile(r"Intersect\] (.+?) buffer size: (\d+)\s*(K?)bytes")  # "[Device <GPU> CUDAIntersect] <name> ..."
LOG_NUMBER = {"triangles": re.compile(r"Total triangle count: (\d+)"),
              "taskCount": re.compile(r"OpenCL task count: (\d+)"),
              "optixKB": re.compile(r"Total Optix memory usage: (\d+)\s*Kbytes"),
              "pipelineKB": re.compile(r"Memory used for hardware image pipeline: (\d+)\s*Kbytes")}


# ------------------------------------------------------------------------------------------------------------- the fit

def nnls(a: np.ndarray, b: np.ndarray, tol: float = 1e-10) -> np.ndarray:
    """min |a x - b| with x >= 0 (Lawson and Hanson's active set method)."""
    m, n = a.shape
    x = np.zeros(n)
    passive = np.zeros(n, dtype=bool)
    w = a.T @ (b - a @ x)
    for _ in range(30 * n + 30):
        if passive.all() or not (w[~passive] > tol).any():
            break
        passive[int(np.argmax(np.where(passive, -np.inf, w)))] = True
        while True:
            z = np.zeros(n)
            z[passive] = np.linalg.lstsq(a[:, passive], b, rcond=None)[0]
            if (z[passive] > tol).all():
                x = z
                break
            blocking = passive & (z <= tol)
            step = np.min(x[blocking] / (x[blocking] - z[blocking]))
            x = x + step * (z - x)
            passive &= x > tol
            x[~passive] = 0.0
        w = a.T @ (b - a @ x)
    return x


def bytes_per_texel(rows: list[dict]) -> dict[str, float]:
    """D2: each Pillow mode's bytes per texel as LuxCore stores it, from the logged ImageMaps buffer of the rows whose
    textures are all of that one mode: the slope over their texel counts when they have two or more counts, else their
    buffer less the buffer of a row with no textures (LuxCore allocates one even then) over their texels; to 0.001."""
    empty = [row["textureBytesLogged"] for row in rows
             if not any((row.get("textureTexels") or {}).values()) and row.get("textureBytesLogged") is not None]
    baseline = min(empty) if empty else 0
    points: dict[str, list[tuple[int, int]]] = {}
    for row in rows:
        texels = {mode: count for mode, count in (row.get("textureTexels") or {}).items() if count}
        logged = row.get("textureBytesLogged")
        if len(texels) == 1 and logged:
            (mode, count), = texels.items()
            points.setdefault(mode, []).append((count, logged))
    table = {}
    for mode, pairs in sorted(points.items()):
        counts = sorted({count for count, _ in pairs})
        if len(counts) > 1:
            x = np.array([count for count, _ in pairs], dtype=float)
            y = np.array([logged for _, logged in pairs], dtype=float)
            table[mode] = round(float(np.polyfit(x, y, 1)[0]), 3)
        else:
            table[mode] = round(max((logged - baseline) / count for count, logged in pairs), 3)
    return table


def texture_bytes(texels: dict[str, int], table: dict[str, float]) -> float:
    """The model's texture bytes: texels by mode times `table` (bytes_per_texel); a mode the table lacks counts at the
    table's largest figure."""
    fallback = max(table.values()) if table else 4.0
    return sum(count * table.get(mode, fallback) for mode, count in texels.items())


def predict(fit: dict, outputs, pixels: int, triangles: float, texture_bytes_: float) -> float:
    """MiB the model gives a job, reserve not included."""
    film = fit["filmBytesPerPixel"]
    return (fit["baseMB"] + sum(film.get(name) or 0.0 for name in outputs) * pixels / MIB
            + fit["bytesPerTriangle"] * triangles / MIB + texture_bytes_ / MIB)


def _row_texture_bytes(row: dict, table: dict[str, float], logged_first: bool) -> float:
    if logged_first and row.get("textureBytesLogged") is not None:
        return float(row["textureBytesLogged"])
    if row.get("textureTexels"):
        return texture_bytes(row["textureTexels"], table)
    if row.get("textureBytes") is not None:
        return float(row["textureBytes"])
    return float(row.get("textureBytesLogged") or 0.0)


def misses(rows: list[dict]) -> list[dict]:
    """The rows that trip the stop criterion (spec 5.2): predicted under measured, or over it by more than
    max(MISS_OVER_MB, MISS_OVER_SHARE of the measured need)."""
    found = []
    for row in rows:
        over = row["predictedMB"] - row["measuredMB"]
        if over < 0 or over > max(MISS_OVER_MB, MISS_OVER_SHARE * row["measuredMB"]):
            found.append({"job": row["job"], "predictedMB": round(row["predictedMB"], 1),
                          "measuredMB": round(row["measuredMB"], 1), "kind": "under" if over < 0 else "over",
                          "byMB": round(abs(over), 1)})
    return found


def fit(rows: list[dict], total_mb: float) -> dict:
    """D1 from the grid's rows (vram_spike measure's, or any with `outputs`, `width`, `height`, `triangles`, `measuredMB`
    and `tasks`). The regression subtracts each row's logged texture bytes (else its texels at D2's figures) and fits
    base + film per set x pixels + bytes per triangle x triangles + the `double` rows' extra base, every term non-negative.
    The prediction is the product's: glTF triangles x `buildTriangleFactor` when the row has them, texels at D2's figures,
    plus `reserveMB` + `reserveShare` x `total_mb`."""
    table = bytes_per_texel(rows)
    seen = [name for name in SETS if any(name in row["outputs"] for row in rows)]
    double = any(row.get("tasks") == "double" for row in rows)
    columns = ["base", *seen, "triangles"] + (["double"] if double else [])
    a = np.array([[1.0, *[(row["width"] * row["height"] / MIB) * (name in row["outputs"]) for name in seen],
                   row["triangles"] / MIB] + ([1.0 * (row.get("tasks") == "double")] if double else [])
                  for row in rows])
    b = np.array([row["measuredMB"] - _row_texture_bytes(row, table, True) / MIB for row in rows])
    x = dict(zip(columns, nnls(a, b)))
    double_extra = x.get("double", 0.0)
    share = math.ceil(double_extra / total_mb / SHARE_STEP - 1e-9) * SHARE_STEP if double_extra > 0 else 0.0
    homes = [row["triangles"] / row["gltfTriangles"] for row in rows if row.get("home") and row.get("gltfTriangles")]
    model = {"baseMB": x["base"], "filmBytesPerPixel": {name: (x[name] if name in seen else None) for name in SETS},
             "bytesPerTriangle": x["triangles"], "buildTriangleFactor": max(homes) if homes else None}

    def model_mb(row):
        triangles = row["triangles"]
        if model["buildTriangleFactor"] and row.get("gltfTriangles"):
            triangles = row["gltfTriangles"] * model["buildTriangleFactor"]
        return predict(model, row["outputs"], row["width"] * row["height"], triangles,
                       _row_texture_bytes(row, table, False))

    shortfall = max(row["measuredMB"] - model_mb(row) - share * total_mb for row in rows)
    reserve = max(0, math.ceil(shortfall / RESERVE_STEP_MB - 1e-9)) * RESERVE_STEP_MB
    out_rows = []
    for row in rows:
        bare = model_mb(row)
        predicted = bare + reserve + share * total_mb
        out_rows.append({"job": row["job"], "outputs": row["outputs"], "width": row["width"], "height": row["height"],
                         "tasks": row.get("tasks", "auto"), "measuredMB": row["measuredMB"], "modelMB": bare,
                         "predictedMB": predicted, "overMB": predicted - row["measuredMB"]})
    # measured - model (the reserve left out), by task count: how far the bare model is from each kind of row
    residuals = {}
    for tasks in sorted({row["tasks"] for row in out_rows}):
        values = [row["measuredMB"] - row["modelMB"] for row in out_rows if row["tasks"] == tasks]
        residuals[tasks] = {"min": min(values), "max": max(values)}
    idle = [row["idleMB"] for row in rows if row.get("idleMB") is not None]
    return {**model, "doubleExtraMB": double_extra, "reserveMB": reserve, "reserveShare": round(share, 2),
            "assumedInUseMB": max(idle) if idle else None, "textureBytesPerTexel": table, "totalMB": total_mb,
            "largestOverMB": max(row["overMB"] for row in out_rows), "residualsMB": residuals, "rows": out_rows,
            "misses": misses(out_rows)}


def largest_size(fit_: dict, outputs, triangles: float, texture_bytes: float, in_use_mb: float, total_mb: float,
                 aspect: tuple[int, int] = (4, 3)) -> tuple[int, int] | None:
    """The largest (aspect[0] k SIZE_STEP, aspect[1] k SIZE_STEP) the model lets a job have: in use + its need + the
    reserve within the GPU's total; None when not even k = 1 fits."""
    def fits(k):
        w, h = aspect[0] * k * SIZE_STEP, aspect[1] * k * SIZE_STEP
        need = predict(fit_, outputs, w * h, triangles, texture_bytes) + fit_["reserveMB"] + fit_["reserveShare"] * total_mb
        return in_use_mb + need <= total_mb

    if not fits(1):
        return None
    low, high = 1, 2
    while fits(high):
        low, high = high, high * 2
    while high - low > 1:
        middle = (low + high) // 2
        low, high = (middle, high) if fits(middle) else (low, middle)
    return aspect[0] * low * SIZE_STEP, aspect[1] * low * SIZE_STEP


def fit_deadline(rows: list[dict], keys) -> dict:
    """seconds = base + sum(coefficient x row[key]), non-negative least squares on the slowest row of each point (rows
    with the same `keys` values), then the base raised by the largest shortfall so no row's seconds lie above it (D5:
    fitted on the slowest figures, before the client's margin)."""
    keys = tuple(keys)
    slowest: dict[tuple, float] = {}
    for row in rows:
        point = tuple(round(float(row[k]), 3) for k in keys)
        slowest[point] = max(slowest.get(point, 0.0), float(row["seconds"]))
    a = np.array([[1.0, *point] for point in slowest])
    b = np.array(list(slowest.values()))
    x = nnls(a, b)
    raised = max(0.0, float(np.max(b - a @ x)))
    return {"base": float(x[0]) + raised, "coefficients": dict(zip(keys, map(float, x[1:]))), "raisedBy": raised,
            "rows": len(rows), "points": len(slowest)}


def fit_start_stop(d5_rows: list[dict], grid_rows: list[dict], table: dict[str, float]) -> dict:
    """D5's start-stop fit: the slowest stretch plus the blank write, by package MB, megapixels and the GiB of decoded
    textures (bytes_per_texel's figures). A D5 row without `textureTexels` takes its package's from the grid rows."""
    texels = {row["package"]: row["textureTexels"] for row in grid_rows
              if row.get("package") and row.get("textureTexels") is not None}
    rows = []
    for row in d5_rows:
        own = row.get("textureTexels")
        own = texels[row["package"]] if own is None else own
        rows.append(dict(row, seconds=row["startStop_s"], textureGiB=texture_bytes(own, table) / (1 << 30)))
    return fit_deadline(rows, ("packageMB", "megapixels", "textureGiB"))


def stop_halt_rows(timings: dict) -> list[dict]:
    """The stretch from a stop to LuxCore's halt at each size D3 and D4 measured (ruling R34, P3-3 final review: the
    client's kill deadline after `rendering`): the render loop first finishes the step it is in, which a stop cannot
    interrupt, then calls `Stop()`. That step is the longer of one film output read (D4's `read <output>` steps of the
    job's own session; not the mirror pass's, another session, and not a composite reader such as `read_sky_layers`) and
    one poll (D4's `stop` -> `sessionStop` marks: renderer 0.12.0 ran `_poll` alone between them; a `sessionStop` before
    the `stop` is the mirror pass's `Stop()` and tells nothing). One row per size, `megapixels` and `seconds`: the
    slowest such step plus the slowest `Stop()` (D3's three orders, D4's stopped and finished runs) at that size.

    Then one row per stop of `timings["R38"]["rows"]` (P3-3 Task 6 fix, ruling R38): a stop's whole path as the client
    measured it, `stop` to `stopping` (`stopToStopping_s`), which holds the LuxCore call the stop waited for and `Stop()`
    together; fit_deadline keeps the slowest row of each size. Then the same for `timings["R43"]["rows"]` (BL-230,
    ruling R44): the stops measured on renderer 0.13.0 by the re-runs of 25 Dec."""
    steps: dict[float, float] = {}
    stops: dict[float, float] = {}

    def at(width: int, height: int) -> float:
        return round(width * height / 1e6, 6)

    for row in (timings.get("D3") or {}).get("rows", []):
        size = at(row["width"], row["height"])
        for order in ("stopOnly", "A", "B"):
            if (row.get(order) or {}).get("stop_s") is not None:
                stops[size] = max(stops.get(size, 0.0), row[order]["stop_s"])
    for row in (timings.get("D4") or {}).get("rows", []):
        size = at(row["width"], row["height"])
        for run in (row["stopped"], row["finished"]):
            stop = run["phases"].get("render", {}).get("Stop", {}).get("max_s")
            if stop is not None:
                stops[size] = max(stops.get(size, 0.0), stop)
            reads = [step["max_s"] for phase, named in run["phases"].items() if phase != "mirror"
                     for name, step in named.items() if name.startswith("read ")]
            marks = run.get("figures", {}).get("marks", {})
            if marks.get("sessionStop") is not None and marks.get("stop") is not None \
                    and marks["sessionStop"] > marks["stop"]:
                reads.append(marks["sessionStop"] - marks["stop"])
            steps[size] = max([steps.get(size, 0.0), *reads])
    rows = [{"megapixels": size, "seconds": steps[size] + stops[size]} for size in sorted(stops) if size in steps]
    return rows + [{"megapixels": at(row["width"], row["height"]), "seconds": float(row["stopToStopping_s"])}
                   for key in ("R38", "R43") for row in (timings.get(key) or {}).get("rows", [])]


def run_halt(args) -> int:
    """Refits the client's halt deadline in a model record (ruling R41, P3-3 Task 6 fix round 1): stop_halt_rows of
    its timings (D3, D4, R38's and R43's measured stops) by fit_deadline, written to `timings.D5.fits.stopHalt` and
    `fit.proposed.client` (rounded as proposed_blocks rounds, the base raised to the next 0.001 s should the rounding put
    a row above the line); the rest of the record is kept. Prints the client's figures and the line over the seconds of
    the row it comes nearest (`lowestLineOverRow`, at least 1)."""
    path = Path(args.record)
    record = json.loads(path.read_text(encoding="utf-8"))
    timings = record["timings"]
    rows = stop_halt_rows(timings)
    fitted = fit_deadline(rows, ("megapixels",))
    timings.setdefault("D5", {}).setdefault("fits", {})["stopHalt"] = fitted
    client = record["fit"]["proposed"]["client"]
    per = round(fitted["coefficients"]["megapixels"], 4)
    base = round(fitted["base"], 3)
    need = max(row["seconds"] - per * row["megapixels"] for row in rows)
    client["stopHaltBase_s"] = base if base >= need else math.ceil(need * 1000) / 1000  # rounding puts no row above
    client["stopHaltPerMP_s"] = per
    path.write_text(_dump(record), encoding="utf-8")
    line = lambda mp: client["stopHaltBase_s"] + client["stopHaltPerMP_s"] * mp  # noqa: E731
    print(json.dumps({"stopHaltBase_s": client["stopHaltBase_s"], "stopHaltPerMP_s": client["stopHaltPerMP_s"],
                      "raisedBy": round(fitted["raisedBy"], 3), "rows": fitted["rows"], "points": fitted["points"],
                      "lowestLineOverRow": round(min(line(r["megapixels"]) / r["seconds"] for r in rows), 4)}))
    return 0


def proposed_blocks(fit_: dict, timings: dict) -> dict:
    """The `memory` block of config/tunables.json (spec 5.2) and the client's deadlines (spec 5.6, before the margin)."""
    memory = {"baseMB": round(fit_["baseMB"], 1),
              "filmBytesPerPixel": {k: (None if v is None else round(v, 2)) for k, v in fit_["filmBytesPerPixel"].items()},
              "bytesPerTriangle": round(fit_["bytesPerTriangle"], 1),
              "buildTriangleFactor": None if fit_["buildTriangleFactor"] is None else round(fit_["buildTriangleFactor"], 3),
              "textureBytesPerTexel": fit_["textureBytesPerTexel"], "reserveMB": fit_["reserveMB"],
              "reserveShare": fit_["reserveShare"], "textureFloorPx": 512, "assumedInUseMB": fit_["assumedInUseMB"]}
    client = {}
    per = {"packageMB": "MB", "megapixels": "MP", "textureGiB": "TextureGB"}  # "GB" read as GiB, like TH-24
    for name, keys in (("startStop", ("packageMB", "megapixels", "textureGiB")), ("stopHalt", ("megapixels",)),
                       ("finish", ("megapixels",))):
        fitted = (timings.get("D5") or {}).get("fits", {}).get(name)
        if fitted:
            client[f"{name}Base_s"] = round(fitted["base"], 3)
            for key in keys:
                client[f"{name}Per{per[key]}_s"] = round(fitted["coefficients"][key], 4)
    return {"memory": memory, "client": client}


# the fields of a grid row the model's record keeps (rows.json keeps every logged buffer as well)
GRID_KEYS = ("job", "package", "home", "outputs", "width", "height", "tasks", "triangles", "gltfTriangles",
             "textureTexels", "textureBytesLogged", "packageMB", "beforeMB", "beforeNvmlMB", "peakMB", "measuredMB",
             "idleMB", "idleNvmlMB", "returned_s", "taskCount", "optixKB", "pipelineKB", "bufferBytes", "kernelsCached",
             "start_s", "render_s")
# Suhayb's rulings at the stop point (57 of 84 jobs over-predicted, so `fit` still exits 3)
RULINGS = {"date": "2026-12-24", "by": "Suhayb",
           "memoryMargin": "kept: reserveMB 128, reserveShare 0.06; over-asks of 565 to 665 MiB accepted",
           "startStopDeadline": "the renderer announces stopWithin_s in the job's first status"}
STOP_MARGIN_S = 0.2  # the stop point: Stop() at the largest size within TH-05 less this (Task 1, step 6)


def _rounded(value):
    return round(value, 3) if isinstance(value, float) else value


def _dump(document: dict) -> str:
    """The record as JSON, indented, each grid row on one line."""
    rows = document["grid"]
    text = json.dumps({**document, "grid": "\0"}, indent=1)
    lines = ",\n".join("  " + json.dumps(row) for row in rows)
    return text.replace('"\\u0000"', "[\n" + lines + "\n ]") + "\n"


def stop_checks(timings: dict) -> dict:
    """Step 6's other two conditions: the mirror pass's GPU peak above its main job's (D5), and Stop() at the largest
    size measured (D4) over TH-05 - STOP_MARGIN_S."""
    try:
        from sunroom_render.config import load_config
        th05 = float(load_config().thresholds["TH-05"]["value"])
    except Exception:  # the record still gets the figures
        th05 = None
    d4 = (timings.get("D4") or {}).get("rows", [])
    stops = [(row["width"] * row["height"], run["phases"].get("render", {}).get("Stop", {}).get("max_s"))
             for row in d4 for run in (row["stopped"], row["finished"])]
    stops = [(pixels, s) for pixels, s in stops if s is not None]
    largest = max((pixels for pixels, _ in stops), default=None)
    stop_max = max((s for pixels, s in stops if pixels == largest), default=None)
    mirror = [{"package": row["package"], "width": row["width"], "height": row["height"],
               "mirrorPeakMB": row["mirrorPeakMB"], "jobPeakMB": row["jobPeakMB"]}
              for row in (timings.get("D5") or {}).get("rows", []) if row.get("mirrorPeakMB") is not None]
    return {"TH-05_s": th05, "stopBar_s": None if th05 is None else th05 - STOP_MARGIN_S,
            "stopAtLargest_s": stop_max, "largestMeasuredPixels": largest,
            "stopOverBar": None if th05 is None or stop_max is None else stop_max > th05 - STOP_MARGIN_S,
            "stopMax_s": max((s for _, s in stops), default=None),
            "mirror": mirror, "mirrorAboveJob": any(m["mirrorPeakMB"] > (m["jobPeakMB"] or 0) for m in mirror)}


def run_fit(args) -> int:
    rows_path = Path(args.rows)
    rows = [row for row in json.loads(rows_path.read_text(encoding="utf-8")) if row.get("measuredMB") is not None]
    timings_path = rows_path.with_name("timings.json")
    timings = json.loads(timings_path.read_text(encoding="utf-8")) if timings_path.exists() else {}
    total = args.total_mb or max((row.get("totalMB") or 0 for row in rows), default=0) or 8192
    fitted = fit(rows, total)
    d5 = timings.get("D5") or {}
    if d5.get("rows"):
        d5["fits"] = {"startStop": fit_start_stop(d5["rows"], rows, fitted["textureBytesPerTexel"])}
    d4 = timings.get("D4") or {}
    finish_rows = [dict(r, seconds=r["stoppedWrite_s"]) for r in d5.get("rows", []) if r.get("stoppedWrite_s") is not None]
    # spec 5.6: fitted on the golden homes and the hog (the fixture room's D4 run is a figure of D4 only)
    finish_rows += [{"megapixels": r["megapixels"], "seconds": r["stopped"]["figures"]["stopToDone_s"]}
                    for r in d4.get("rows", []) if r["stopped"]["figures"].get("stopToDone_s") is not None
                    and not r["package"].startswith("fixture")]
    if finish_rows:
        d5.setdefault("fits", {})["finish"] = fit_deadline(finish_rows, ("megapixels",))
    halt_rows = stop_halt_rows(timings)  # ruling R34: the client's kill deadline after `rendering`
    if halt_rows:
        d5.setdefault("fits", {})["stopHalt"] = fit_deadline(halt_rows, ("megapixels",))
    # the largest 4:3 size the model allows each package with its own outputs, the GPU as busy as its highest idle
    # reading (NVML's: nvidia-smi's memory.used leaves out the driver's reserved memory)
    in_use = max((row.get("idleNvmlMB") or row.get("idleMB") or 0) for row in rows)
    table = fitted["textureBytesPerTexel"]
    largest = {}
    for package in sorted({row["package"] for row in rows if row.get("package")}):
        own = max((row for row in rows if row.get("package") == package and row.get("tasks", "auto") == "auto"),
                  key=lambda row: len(row["outputs"]))
        triangles = own["triangles"]
        if fitted["buildTriangleFactor"] and own.get("gltfTriangles"):
            triangles = own["gltfTriangles"] * fitted["buildTriangleFactor"]
        size = largest_size(fitted, own["outputs"], triangles, _row_texture_bytes(own, table, False), in_use, total)
        largest[package] = {"outputs": own["outputs"], "size": size, "inUseMB": in_use}
    fitted["largestSizes"] = largest
    reserved = [row["idleNvmlMB"] - row["idleMB"] for row in rows
                if row.get("idleNvmlMB") is not None and row.get("idleMB") is not None]
    fitted["smiLeavesOutMB"] = max(reserved) if reserved else None
    blocks = proposed_blocks(fitted, timings)
    found = fitted.pop("misses")
    grid_rows = fitted.pop("rows")
    grid = [{**{k: _rounded(v) for k, v in row.items() if k in GRID_KEYS}, "modelMB": round(p["modelMB"], 1),
             "predictedMB": round(p["predictedMB"], 1)} for row, p in zip(rows, grid_rows)]
    document = {"source": str(rows_path), "rulings": RULINGS, "grid": grid, "fit": {**fitted, "proposed": blocks},
                "misses": found,
                "stopChecks": stop_checks(timings), "timings": timings}
    Path(args.out).write_text(_dump(document), encoding="utf-8")
    print(json.dumps(blocks, indent=1))
    print(json.dumps({"rows": len(rows), "reserveMB": fitted["reserveMB"], "reserveShare": fitted["reserveShare"],
                      "largestOverMB": round(fitted["largestOverMB"], 1), "misses": len(found),
                      "largestSizes": {k: v["size"] for k, v in largest.items()},
                      "stopChecks": {k: v for k, v in document["stopChecks"].items() if k != "mirror"}}))
    return 3 if found else 0


# ------------------------------------------------------------------------------------------------------- prepare (WSL)

def _encode(mode: str):
    """`make_vram_hog.make_package`'s `encode` for textures of Pillow mode `mode` (flat, so small on disk)."""
    import io
    from PIL import Image

    def encode(side, colour):
        r, g, b = colour
        value = {"L": r, "LA": (r, 255), "RGB": colour, "RGBA": (r, g, b, 255), "I;16": r * 257,
                 "CMYK": (r, g, b, 0), "P": 0}[mode]
        image = Image.new(mode, (side, side), value)
        if mode == "P":
            image.putpalette(list(colour) * 256)
        out = io.BytesIO()
        image.save(out, format="JPEG" if mode == "CMYK" else "PNG", **({"quality": 90} if mode == "CMYK" else {}))
        return out.getvalue(), "image/jpeg" if mode == "CMYK" else "image/png"
    return encode


def _sky_picture() -> bytes:
    import io
    from PIL import Image
    width, height = FIXTURE_SKY_SIZE
    pixels = np.empty((height, width, 3), dtype=np.uint8)
    pixels[:height // 2], pixels[height // 2:] = (90, 140, 230), (60, 110, 50)
    out = io.BytesIO()
    Image.fromarray(pixels).save(out, format="PNG")
    return out.getvalue()


def run_prepare(args) -> int:
    """With --textures, only those packages (D5's texture totals, COUNTxSIDE of RGB textures)."""
    here = Path(__file__).resolve()
    sys.path.insert(0, str(here.parents[1] / "tests"))
    sys.path.insert(0, str(here.parent))
    import fixturegen
    import make_vram_hog

    packages = Path(args.out) / "packages"
    packages.mkdir(parents=True, exist_ok=True)
    made = {}
    if args.textures:
        for count, side in _sizes(args.textures):
            name = f"hog-RGB-{count}x{side}"
            made[name] = make_vram_hog.make_package(packages / name, count=count, side=side, encode=_encode("RGB"))
        print(json.dumps({name: str(path) for name, path in made.items()}, indent=1))
        return 0
    made["fixture-plain"] = fixturegen.make_package(packages / "fixture-plain", window_glass=True, unlit_panel=True)
    made["fixture-sky"] = fixturegen.make_package(packages / "fixture-sky", window_glass=True, sky_texture=_sky_picture())
    made["fixture-glow"] = fixturegen.make_package(packages / "fixture-glow", window_glass=True,
                                                   sky_texture=_sky_picture(), lamp_body="glass", lamp_at=(2.0, 1.0, 1.5))
    for count in HOG_COUNTS:
        made[f"hog-RGB-{count}"] = make_vram_hog.make_package(packages / f"hog-RGB-{count}", count=count, side=HOG_SIDE,
                                                              encode=_encode("RGB"))
    for mode in D2_MODES:
        if mode != "RGB":
            name = f"hog-{mode.replace(';', '')}-{MODE_COUNT}"
            made[name] = make_vram_hog.make_package(packages / name, count=MODE_COUNT, side=HOG_SIDE, encode=_encode(mode))
    for home in sorted(Path(args.golden).iterdir()) if args.golden else []:
        if (home / "scene.sh3d_render.json").exists():
            target = packages / home.name
            target.mkdir(exist_ok=True)
            for name in ("scene.glb", "scene.sh3d_render.json"):
                shutil.copyfile(home / name, target / name)
            made[home.name] = target / "scene.sh3d_render.json"
    print(json.dumps({name: str(path) for name, path in made.items()}, indent=1))
    return 0


# ------------------------------------------------------------------------------------------------- measure (Windows)

class Nvml:
    """The GPU memory in use (whole GPU, MiB) through NVML by ctypes: fast enough to sample every SAMPLE_S."""

    def __init__(self):
        import ctypes
        self._ct = ctypes
        lib = ctypes.WinDLL("nvml.dll") if sys.platform == "win32" else ctypes.CDLL("libnvidia-ml.so.1")
        if lib.nvmlInit_v2() != 0:
            raise OSError("nvmlInit_v2 failed")
        self._handle = ctypes.c_void_p()
        if lib.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(self._handle)) != 0:
            raise OSError("nvmlDeviceGetHandleByIndex_v2 failed")
        self._lib = lib

        class Memory(ctypes.Structure):
            _fields_ = [("total", ctypes.c_ulonglong), ("free", ctypes.c_ulonglong), ("used", ctypes.c_ulonglong)]
        self._memory = Memory

    def read(self) -> tuple[float, float]:
        memory = self._memory()
        if self._lib.nvmlDeviceGetMemoryInfo(self._handle, self._ct.byref(memory)) != 0:
            raise OSError("nvmlDeviceGetMemoryInfo failed")
        return memory.used / MIB, memory.total / MIB


class Meter:
    """Samples the GPU memory in use on a thread; keeps the timeline (monotonic seconds, MiB) while it runs."""

    def __init__(self, used):
        self._used = used
        self.timeline: list[tuple[float, float]] = []
        self._done = threading.Event()
        self._thread = None

    def start(self):
        self.timeline = []
        self._done.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return self

    def _run(self):
        while True:
            self.timeline.append((time.monotonic(), self._used()))
            if self._done.wait(SAMPLE_S):
                return

    def stop(self) -> float:
        self._done.set()
        self._thread.join()
        self.timeline.append((time.monotonic(), self._used()))
        return max(value for _, value in self.timeline)

    def peak_between(self, start: float, end: float) -> float | None:
        values = [value for t, value in self.timeline if start <= t <= end]
        return max(values) if values else None

    def back_at(self, since: float, before: float) -> float | None:
        """Seconds after `since` at which the memory in use first came within RETURN_TOLERANCE_MB of `before`."""
        for t, value in self.timeline:
            if t >= since and value <= before + RETURN_TOLERANCE_MB:
                return t - since
        return None


def wait_return(used, before: float, timeout: float = RETURN_TIMEOUT_S) -> tuple[float | None, float]:
    began = time.monotonic()
    while True:
        value = used()
        if value <= before + RETURN_TOLERANCE_MB:
            return time.monotonic() - began, value
        if time.monotonic() - began > timeout:
            return None, value
        time.sleep(SAMPLE_S)


def parse_log(lines: list[str]) -> dict:
    """LuxCore's logged figures: the triangle and task counts, OptiX's and the hardware pipeline's memory, and every
    "<name> buffer size" (bytes, summed by name), with the ImageMaps buffer apart."""
    text = "".join(line if line.endswith("\n") else line + "\n" for line in lines)
    found = {}
    for key, pattern in LOG_NUMBER.items():
        values = [int(v) for v in pattern.findall(text)]
        found[key] = max(values) if values else None
    buffers: dict[str, int] = {}
    for name, value, kilo in LOG_BUFFER.findall(text):
        buffers[name.strip()] = buffers.get(name.strip(), 0) + int(value) * (1024 if kilo else 1)
    found["buffers"] = buffers
    found["textureBytesLogged"] = sum(v for k, v in buffers.items() if k == "ImageMaps")
    found["bufferBytes"] = sum(buffers.values())
    return found


def texture_texels(glb: Path, render: dict | None = None) -> dict:
    """Texels by Pillow mode of the image maps the scene loader gives LuxCore (the product's count, Task 3): each glTF
    texture a drawn material's baseColorTexture names (one file each), once; its alpha plane again as an `L` map when the
    material blends or masks; the sky picture (`environment.sky.texture.image`) by its own mode."""
    import io
    from PIL import Image
    from sunroom_render.glb import split_chunks, _image

    doc, binary = split_chunks(Path(glb).read_bytes())
    texels: dict[str, int] = {}

    def add(image_index, mode=None):
        with Image.open(io.BytesIO(_image(doc, binary, image_index))) as image:
            texels[mode or image.mode] = texels.get(mode or image.mode, 0) + image.width * image.height

    colour, alpha = set(), set()
    for material in doc.get("materials", []):
        index = material.get("pbrMetallicRoughness", {}).get("baseColorTexture", {}).get("index")
        if index is not None:
            colour.add(index)
            if material.get("alphaMode", "OPAQUE") in ("BLEND", "MASK"):
                alpha.add(index)
    for index in sorted(colour):
        add(doc["textures"][index]["source"])
    for index in sorted(alpha):
        add(doc["textures"][index]["source"], "L")
    sky = ((render or {}).get("environment") or {}).get("sky") or {}
    if sky.get("mode") == "texture" and isinstance((sky.get("texture") or {}).get("image"), int):
        add(sky["texture"]["image"])
    return texels


def _lux():
    """The installed renderer's modules (imported only by `measure`: `fit` and the tests need no LuxCore)."""
    import pyluxcore
    from sunroom_render import devices, engine, mirror_view, scene_loader, tone
    from sunroom_render.config import load_config
    from sunroom_render.contract import parse_package, read_package
    return pyluxcore, devices, engine, mirror_view, scene_loader, tone, load_config, parse_package, read_package


def _package_json(folder: Path) -> Path:
    found = sorted(Path(folder).glob("*.sh3d_render.json"))
    if len(found) != 1:
        raise SystemExit(f"{folder}: expected one *.sh3d_render.json, found {len(found)}")
    return found[0]


def _package_mb(json_path: Path) -> float:
    render = json.loads(json_path.read_text(encoding="utf-8"))
    return (json_path.stat().st_size + (json_path.parent / render["gltf"]["uri"]).stat().st_size) / MIB


def _expand_sets(spec: str, stats, denoise_default: bool) -> list[tuple[str, ...]]:
    """`--sets` (comma-separated, each '+'-joined set names or `own`) for one scene: `own` is the engine's choice for it;
    `sky` and `behindGlass` follow the scene whatever the spec says (its light groups are there either way)."""
    forced = {"sky": stats.sky_picture is not None, "behindGlass": bool(stats.sky_behind_glass)}
    result = []
    for item in spec.split(","):
        names = set(item.split("+"))
        if "own" in names:
            names = {"plain", "unlit" if stats.unlit else "plain", "glass" if stats.glass else "plain"}
            if denoise_default:
                names.add("denoise")
        names = (names - set(FORCED)) | {name for name, on in forced.items() if on}
        chosen = tuple(name for name in SETS if name in names)
        if chosen not in result:
            result.append(chosen)
    return result


class Spike:
    """One `measure` run: the installed renderer's modules, the GPU, the meters, rows.json and timings.json."""

    def __init__(self, out: Path):
        self.out = out
        out.mkdir(parents=True, exist_ok=True)
        self.rows_path, self.timings_path = out / "rows.json", out / "timings.json"
        self.rows = json.loads(self.rows_path.read_text(encoding="utf-8")) if self.rows_path.exists() else []
        self.timings = json.loads(self.timings_path.read_text(encoding="utf-8")) if self.timings_path.exists() else {}
        try:
            nvml = Nvml()
            self.used = lambda: nvml.read()[0]
            self.total = nvml.read()[1]
            self.source = "nvml"
        except OSError:
            nvml = None
        before_luxcore = self.used() if nvml else None
        (self.pyluxcore, self.devices, self.engine, self.mirror_view, self.scene_loader, self.tone, load_config,
         self.parse_package, self.read_package) = _lux()
        if nvml is None:
            self.used = lambda: float(self.devices.vram_used_mb())
            self.total = float(self.devices.nvidia_smi("memory.total")[0])
            self.source = "nvidia-smi"
            before_luxcore = self.used()
        smi_before = self.devices.vram_used_mb()
        self.devices.init_luxcore()
        self.probe = self.devices.probe()
        time.sleep(1.0)
        self.config = load_config()
        self.gpu = self.devices.cuda_selection(self.pyluxcore.GetOpenCLDeviceList())
        if self.gpu is None:
            raise SystemExit("no CUDA GPU")
        hello = self.used()
        d6 = self.timings.setdefault("D6", {"runs": []})
        self.d6 = {"source": self.source, "beforeLuxCoreMB": before_luxcore, "smiBeforeLuxCoreMB": smi_before,
                   "helloMB": hello, "smiHelloMB": self.devices.vram_used_mb(), "helloOwnMB": hello - before_luxcore,
                   "afterJobsOwnMB": []}
        d6["runs"].append(self.d6)
        self.before_luxcore = before_luxcore
        self.meter = Meter(self.used)
        self.renderer = getattr(sys.modules.get("sunroom_render"), "__version__", None)
        self._save()

    def _save(self):
        self.rows_path.write_text(json.dumps(self.rows, indent=1) + "\n", encoding="utf-8")
        self.timings_path.write_text(json.dumps(self.timings, indent=1) + "\n", encoding="utf-8")

    def note_idle(self):
        value = self.used()
        self.d6["afterJobsOwnMB"].append(value - self.before_luxcore)
        return value

    # ---------------------------------------------------------------------------------------------------- the grid

    def load(self, folder: Path):
        json_path = _package_json(folder)
        raw = self.read_package(json_path)
        pkg = self.parse_package(raw)
        began = time.monotonic()
        scene, stats = self.scene_loader.build_scene(pkg, json_path.parent, self.config)
        build_s = time.monotonic() - began
        info = {"package": folder.name, "packageMB": _package_mb(json_path), "gltfTriangles": stats.triangles,
                "textureTexels": texture_texels(json_path.parent / raw.render["gltf"]["uri"], raw.render),
                "home": not folder.name.startswith(("fixture", "hog")),
                "stats": {"unlit": stats.unlit, "glass": stats.glass, "windowGlass": stats.window_glass,
                          "sky": stats.sky_picture is not None, "behindGlass": stats.sky_behind_glass,
                          "mirror": stats.mirror, "lampCovers": stats.lamp_covers, "lampBulbs": stats.lamp_bulbs},
                "build_s": build_s}
        return json_path, raw.render, scene, stats, info

    def grid(self, folder: Path, sizes, tasks_list, sets_spec: str):
        json_path, render, scene, stats, info = self.load(folder)
        quality = render["quality"]
        for outputs in _expand_sets(sets_spec, stats, bool(quality["denoise"])):
            for (width, height), tasks in itertools.product(sizes, tasks_list):
                job = f"{folder.name}/{'+'.join(outputs)}/{width}x{height}/{tasks}"
                print(f"vram_spike: {job}", file=sys.stderr, flush=True)
                row = self.grid_job(json_path, render, scene, outputs, width, height, tasks)
                self.rows.append({"job": job, **{k: v for k, v in info.items() if k != "stats"}, **row,
                                  "stats": info["stats"]})
                self._save()
        del scene

    def _auto_tasks(self) -> int | None:
        counts = [row.get("taskCount") for row in self.rows if row.get("tasks") == "auto" and row.get("taskCount")]
        return counts[-1] if counts else None

    def grid_job(self, json_path, render, scene, outputs, width, height, tasks) -> dict:
        lx, engine = self.pyluxcore, self.engine
        job = engine.RenderJob(engine.RenderRequest(package=json_path), lambda event: None, self.config, self.probe)
        halts = engine._Halts(samples=GRID_SAMPLES, time_s=None, depth=int(render["quality"]["maxPathDepth"]))
        sun = bool(render["environment"]["sun"]["enabled"])
        settings = job._settings(json_path.parent, width, height, halts, self.gpu, "denoise" in outputs,
                                 "unlit" in outputs, sun, "sky" in outputs, "behindGlass" in outputs,
                                 glass="glass" in outputs)
        if tasks == "double":
            auto = self._auto_tasks()
            if auto is None:
                raise SystemExit("--tasks double needs an auto row first (the logged task count)")
            settings.Set(lx.Property("opencl.task.count", 2 * auto))
        lines: list[str] = []
        row = {"outputs": list(outputs), "width": width, "height": height, "tasks": tasks, "totalMB": self.total,
               "renderer": self.renderer, "meterSource": self.source}
        with self.devices.log_sink(lines.append):
            row["beforeMB"] = self.devices.vram_used_mb()
            before = self.used()
            self.meter.start()
            began = time.monotonic()
            config = lx.RenderConfig(settings, scene)
            row["kernelsCached"] = bool(config.HasCachedKernels())
            session = lx.RenderSession(config)
            session.Start()
            row["start_s"] = time.monotonic() - began
            last_preview = 0.0
            buffer = np.empty((height, width, 3), dtype=np.float32)
            while True:
                session.UpdateStats()
                if session.HasDone():
                    break
                if time.monotonic() - began > HALT_TIMEOUT_S:
                    raise SystemExit(f"{json_path}: no {GRID_SAMPLES} samples in {HALT_TIMEOUT_S} s")
                if time.monotonic() - last_preview > 1.0:  # a preview as the render loop makes one (pipeline 0)
                    session.GetFilm().GetOutputFloat(lx.FilmOutputType.RGB_IMAGEPIPELINE, buffer, engine.PREVIEW)
                    last_preview = time.monotonic()
                time.sleep(0.05)
            row["render_s"] = time.monotonic() - began
            film = session.GetFilm()
            film.GetOutputFloat(lx.FilmOutputType.RGB_IMAGEPIPELINE, buffer, engine.PREVIEW)
            film.GetOutputFloat(lx.FilmOutputType.RGB, buffer)
            engine.read_light_layers(film, glass="glass" in outputs)
            if "unlit" in outputs:
                engine.read_unlit_layers(film)
            if "denoise" in outputs:
                film.GetOutputFloat(lx.FilmOutputType.RGB_IMAGEPIPELINE, buffer, engine.LINEAR)
            del film
            time.sleep(0.3)
            peak = self.meter.stop()
            session.Stop()
            del session, config
        returned_s, idle_nvml = wait_return(self.used, before)
        time.sleep(0.5)
        row.update({"beforeNvmlMB": before, "peakMB": peak, "measuredMB": peak - before, "returned_s": returned_s,
                    "idleMB": self.devices.vram_used_mb(), "idleNvmlMB": self.note_idle()})
        row.update(parse_log(lines))
        del buffer
        return row

    # ------------------------------------------------------------------------------------------------- the timings

    def job_copy(self, folder: Path, name: str, width: int, height: int, quality: dict | None = None) -> Path:
        """A job folder of its own under OUT/jobs/: the package's JSON at `width` x `height` (and `quality`), its .glb
        linked (copied when a link cannot be made)."""
        source = _package_json(folder)
        render = json.loads(source.read_text(encoding="utf-8"))
        target = self.out / "jobs" / name
        if target.exists():
            shutil.rmtree(target)
        target.mkdir(parents=True)
        glb = render["gltf"]["uri"]
        try:
            os.link(source.parent / glb, target / glb)
        except OSError:
            shutil.copyfile(source.parent / glb, target / glb)
        render["image"]["width"], render["image"]["height"] = width, height
        render["quality"].update(quality or {})
        path = target / source.name
        path.write_text(json.dumps(render), encoding="utf-8")
        return path

    def timed_job(self, json_path: Path, *, stop_after_frames: int | None, stop_after_s: float | None = None) -> dict:
        """Runs engine.RenderJob on `json_path` with timers round each step (spec 5.6: the reads, the tone, the PNG, the
        EXR, Stop(), the stretches before rendering) and the memory sampled throughout; stop() comes after
        `stop_after_frames` frames, or `stop_after_s` seconds of rendering. Returns the steps, the events and the
        memory figures."""
        lx, engine = self.pyluxcore, self.engine
        steps: list[dict] = []
        phase = ["load"]
        marks: dict[str, float] = {}

        def timed(label, function):
            def wrapper(*args, **kwargs):
                began = time.monotonic()
                try:
                    return function(*args, **kwargs)
                finally:
                    steps.append({"phase": phase[0], "step": label, "at": began, "s": time.monotonic() - began})
            return wrapper

        class FilmProxy:
            def __init__(self, film):
                self._film = film

            def GetOutputFloat(self, kind, *args):
                index = f"[{args[1]}]" if len(args) > 1 else ""
                return timed(f"read {kind.name}{index}", self._film.GetOutputFloat)(kind, *args)

            def GetOutputUInt(self, kind, *args):
                index = f"[{args[1]}]" if len(args) > 1 else ""
                return timed(f"read {kind.name}{index}", self._film.GetOutputUInt)(kind, *args)

            def SaveOutput(self, *args):
                return timed("save final.exr", self._film.SaveOutput)(*args)

            def __getattr__(self, name):
                return getattr(self._film, name)

        real = {"Scene": lx.Scene, "RenderSession": lx.RenderSession, "RenderConfig": lx.RenderConfig}

        class TimedScene(real["Scene"]):
            def Parse(self, props):
                return timed("LuxCore Parse", super().Parse)(props)

        class TimedConfig(real["RenderConfig"]):
            def __init__(self, *args):
                timed("RenderConfig", super().__init__)(*args)

        class TimedSession(real["RenderSession"]):
            def __init__(self, *args):
                timed("RenderSession", super().__init__)(*args)

            def Start(self):
                marks.setdefault("start", time.monotonic())
                return timed("Start", super().Start)()

            def Stop(self):
                marks.setdefault("sessionStop", time.monotonic())
                return timed("Stop", super().Stop)()

            def GetFilm(self):
                return FilmProxy(super().GetFilm())

        originals = {"_write_preview": engine.RenderJob._write_preview, "_write_final": engine.RenderJob._write_final,
                     "close": engine._Lux.close, "window_layer": self.mirror_view.window_layer}
        patches = [(lx, "Scene", TimedScene), (lx, "RenderConfig", TimedConfig), (lx, "RenderSession", TimedSession)]
        for name in ("read_package", "scene_fingerprint", "parse_package", "build_scene", "sky_view",
                     "read_light_layers", "read_unlit_layers", "read_sky_layers", "smooth_reflection",
                     "rebase_on_denoised", "_save_png"):
            patches.append((engine, name, timed(name, getattr(engine, name))))

        def mirror(*args, **kwargs):
            # the pass's own Parse, session and Stop are its own (phase "mirror"), not the job's load stretches
            previous, phase[0] = phase[0], "mirror"
            began = time.monotonic()
            try:
                return originals["window_layer"](*args, **kwargs)
            finally:
                phase[0] = previous
                steps.append({"phase": previous, "step": "mirror view", "at": began, "s": time.monotonic() - began})

        patches += [(self.mirror_view, "window_layer", mirror),
                    (self.tone, "display", timed("tone.display", self.tone.display)),
                    (engine.white_point, "meter", timed("white_point.meter", engine.white_point.meter)),
                    (engine.LinearImage, "save", timed("save final.npz", engine.LinearImage.save))]

        def in_phase(name, function):
            def wrapper(*args, **kwargs):
                previous, phase[0] = phase[0], name
                began = time.monotonic()
                try:
                    return function(*args, **kwargs)
                finally:
                    steps.append({"phase": name, "step": "total", "at": began, "s": time.monotonic() - began})
                    phase[0] = previous
            return wrapper

        def close(lux_self):
            marks["closeBegan"] = time.monotonic()
            originals["close"](lux_self)
            marks["closed"] = time.monotonic()

        patches += [(engine.RenderJob, "_write_preview", in_phase("preview", originals["_write_preview"])),
                    (engine.RenderJob, "_write_final", in_phase("final", originals["_write_final"])),
                    (engine._Lux, "close", close)]
        saved = [(owner, name, getattr(owner, name)) for owner, name, _ in patches]
        events: list[dict] = []
        job = None
        frames = [0]

        def emit(event):
            events.append({**event, "t": time.monotonic()})
            if event.get("type") == "status" and event.get("phase") == "rendering":
                phase[0] = "render"
                marks.setdefault("rendering", time.monotonic())
            if event.get("type") == "frame":
                frames[0] += 1
                if stop_after_frames is not None and frames[0] >= stop_after_frames and "stop" not in marks:
                    marks["stop"] = time.monotonic()
                    job.stop()

        watcher_done = threading.Event()

        def watcher():
            while not watcher_done.wait(0.05):
                if stop_after_s is not None and "rendering" in marks and "stop" not in marks \
                        and time.monotonic() - marks["rendering"] >= stop_after_s:
                    marks["stop"] = time.monotonic()
                    job.stop()

        for owner, name, value in patches:
            setattr(owner, name, value)
        try:
            job = engine.RenderJob(engine.RenderRequest(package=json_path), emit, self.config, self.probe)
            before = self.used()
            smi_before = self.devices.vram_used_mb()
            self.meter.start()
            began = time.monotonic()
            thread = threading.Thread(target=watcher, daemon=True)
            thread.start()
            result = job.run()
            ended = time.monotonic()
            watcher_done.set()
            returned_s, _ = wait_return(self.used, before)
            self.meter.stop()
        finally:
            for owner, name, value in saved:
                setattr(owner, name, value)
        timeline = self.meter.timeline
        mirror = [s for s in steps if s["step"] == "mirror view"]
        session_at = next((s["at"] for s in steps if s["step"] == "RenderSession" and s["phase"] != "mirror"), None)
        figures = {"result": {k: result.get(k) for k in ("type", "stopped", "samples", "times", "vramPeakMB", "code",
                                                       "message")},
                   "beforeMB": before, "smiBeforeMB": smi_before, "began": began, "ended": ended,
                   "peakMB": max(v for _, v in timeline) - before, "returnedAfterEnd_s": returned_s,
                   "mirrorPeakMB": (self.meter.peak_between(mirror[0]["at"], mirror[0]["at"] + mirror[0]["s"]) - before)
                   if mirror else None,
                   "jobPeakMB": (self.meter.peak_between(session_at, ended) - before) if session_at else None,
                   "marks": {k: v - began for k, v in marks.items()}}
        if "stop" in marks:
            figures["stopToDone_s"] = ended - marks["stop"]
            back = self.meter.back_at(marks["stop"], before)
            figures["stopToMemoryBack_s"] = back
        self.note_idle()
        return {"steps": [dict(s, at=s["at"] - began) for s in steps], "figures": figures,
                "frames": frames[0]}

    def d4(self, folder: Path, width: int, height: int) -> dict:
        """D4: the preview writes and the stopped write of one job (stop() after three frames), the finished write of
        another (GRID_SAMPLES samples), at `width` x `height`."""
        stopped = self.timed_job(self.job_copy(folder, f"d4-{folder.name}-{width}x{height}-stopped", width, height,
                                               {"haltSamples": 100000, "haltTime_s": 600.0}), stop_after_frames=3)
        finished = self.timed_job(self.job_copy(folder, f"d4-{folder.name}-{width}x{height}-finished", width, height,
                                                {"haltSamples": GRID_SAMPLES}), stop_after_frames=None)
        return {"package": folder.name, "width": width, "height": height, "megapixels": width * height / 1e6,
                "stopped": _summarise(stopped), "finished": _summarise(finished)}

    def d5(self, folder: Path, width: int, height: int) -> dict:
        """D5: the stretches a stop cannot interrupt before rendering (a fresh build, stop() after the first frame) and
        the stopped write; and the blank write of a job stopped before it rendered, at `width` x `height`."""
        path = self.job_copy(folder, f"d5-{folder.name}-{width}x{height}", width, height,
                             {"haltSamples": 100000, "haltTime_s": 600.0})
        run = self.timed_job(path, stop_after_frames=1)
        stretches = {}
        for step in run["steps"]:
            if step["phase"] == "load" and step["step"] in UNINTERRUPTIBLE:
                key = UNINTERRUPTIBLE[step["step"]]
                stretches[key] = stretches.get(key, 0.0) + step["s"]
        # one stretch: the session's config and creation run between two stop checks (engine._run)
        blank = self._blank_write(path, width, height)
        longest = max(stretches, key=stretches.get) if stretches else None
        figures = run["figures"]
        render = json.loads(path.read_text(encoding="utf-8"))
        return {"package": folder.name, "packageMB": _package_mb(path), "width": width, "height": height,
                "textureTexels": texture_texels(path.parent / render["gltf"]["uri"], render),
                "megapixels": width * height / 1e6, "stretches": stretches, "longest": longest,
                "longest_s": stretches.get(longest), "blankWrite_s": blank,
                "startStop_s": (stretches.get(longest) or 0.0) + blank,
                "stoppedWrite_s": figures.get("stopToDone_s"), "stopToMemoryBack_s": figures.get("stopToMemoryBack_s"),
                "mirrorPeakMB": figures.get("mirrorPeakMB"), "jobPeakMB": figures.get("jobPeakMB"),
                "result": figures["result"], "steps": _summarise(run)}

    def _blank_write(self, json_path: Path, width: int, height: int) -> float:
        engine = self.engine
        job = engine.RenderJob(engine.RenderRequest(package=json_path), lambda event: None, self.config, self.probe)
        job.set_exposure(0.0)
        tonemap = json.loads(json_path.read_text(encoding="utf-8"))["imagePipeline"]["tonemap"]
        began = time.monotonic()
        job._write_blank(json_path.parent, width, height, tonemap)
        return time.monotonic() - began

    def d3(self, folder: Path, width: int, height: int) -> dict:
        """D3: does Stop() alone give the GPU memory back? Three sessions of the package's own outputs at `width` x
        `height`, each stopped after RENDER_BEFORE_STOP_S: `stopOnly` waits STOP_WAIT_S after Stop() before it closes;
        `A` writes as the engine does today after Stop() (every output read, final.exr), then closes; `B` copies the
        outputs and saves final.exr, closes, then tones and writes the PNG. Each gives the seconds from Stop() to the
        memory back."""
        lx, engine = self.pyluxcore, self.engine
        json_path, render, scene, stats, info = self.load(folder)
        outputs = _expand_sets("own", stats, bool(render["quality"]["denoise"]))[0]
        job = engine.RenderJob(engine.RenderRequest(package=json_path), lambda event: None, self.config, self.probe)
        halts = engine._Halts(samples=None, time_s=None, depth=int(render["quality"]["maxPathDepth"]))
        sun = bool(render["environment"]["sun"]["enabled"])
        folder_out = self.out / "jobs" / f"d3-{folder.name}-{width}x{height}"
        folder_out.mkdir(parents=True, exist_ok=True)
        results = {}
        for order in ("stopOnly", "A", "B"):
            settings = job._settings(folder_out, width, height, halts, self.gpu, "denoise" in outputs,
                                     "unlit" in outputs, sun, "sky" in outputs, "behindGlass" in outputs,
                                     glass="glass" in outputs)
            before = self.used()
            self.meter.start()
            config = lx.RenderConfig(settings, scene)
            session = lx.RenderSession(config)
            session.Start()
            time.sleep(RENDER_BEFORE_STOP_S)
            session.UpdateStats()
            in_use = self.used()
            stop_at = time.monotonic()
            session.Stop()
            stop_s = time.monotonic() - stop_at
            figures = {"stop_s": stop_s, "inUseBeforeStopMB": in_use - before}
            film = session.GetFilm()
            buffer = np.empty((height, width, 3), dtype=np.float32)
            if order == "stopOnly":
                time.sleep(STOP_WAIT_S)
                figures["inUseStopWaitMB"] = self.used() - before
                del film
            elif order == "A":
                began = time.monotonic()
                film.GetOutputFloat(lx.FilmOutputType.RGB, buffer)
                light = engine.read_light_layers(film, glass="glass" in outputs)
                film.SaveOutput(str(folder_out / "final.exr"), lx.FilmOutputType.RGB, lx.Properties())
                figures["write_s"] = time.monotonic() - began
                del film, light
            else:
                began = time.monotonic()
                film.GetOutputFloat(lx.FilmOutputType.RGB, buffer)
                light = engine.read_light_layers(film, glass="glass" in outputs)
                film.SaveOutput(str(folder_out / "final.exr"), lx.FilmOutputType.RGB, lx.Properties())
                figures["copy_s"] = time.monotonic() - began
                del film
            close_at = time.monotonic()
            del session, config
            figures["close_s"] = time.monotonic() - close_at
            if order == "B":
                began = time.monotonic()
                from sunroom_render.linear_image import LinearImage
                image = LinearImage(np.ascontiguousarray(buffer[::-1]), None, None, render["imagePipeline"]["tonemap"])
                rgb, _ = self.tone.display(image, 0.0, self.config.tunables)
                engine._save_png(rgb, folder_out / "final.png")
                figures["writeAfterClose_s"] = time.monotonic() - began
                del light, image, rgb
            returned_s, _ = wait_return(self.used, before)
            self.meter.stop()
            figures["stopToMemoryBack_s"] = self.meter.back_at(stop_at, before)
            figures["closeToMemoryBack_s"] = self.meter.back_at(close_at, before)
            figures["returned"] = returned_s is not None
            results[order] = figures
            del buffer
            self.note_idle()
        del scene
        return {"package": folder.name, "width": width, "height": height, "outputs": list(outputs), **results,
                "stopAloneFrees": results["stopOnly"]["inUseStopWaitMB"] <= RETURN_TOLERANCE_MB}


RENDER_BEFORE_STOP_S = 4.0  # D3: seconds a session renders before Stop()
STOP_WAIT_S = 3.0  # D3: seconds after Stop() before the session is closed (checks.vramReturnAfter_s)
# D5: the steps a stop cannot interrupt before rendering, by the stretch they belong to (engine._run's stop checks fall
# between these stretches)
UNINTERRUPTIBLE = {"read_package": "read and fingerprint", "scene_fingerprint": "read and fingerprint",
                   "parse_package": "parse_package", "LuxCore Parse": "LuxCore Parse", "sky_view": "sky view",
                   "mirror view": "mirror view", "RenderConfig": "session", "RenderSession": "session",
                   "Start": "Start"}


def _summarise(run: dict) -> dict:
    """A timed job's steps by phase: each step's count, total and largest seconds."""
    phases: dict[str, dict] = {}
    for step in run["steps"]:
        entry = phases.setdefault(step["phase"], {}).setdefault(step["step"], {"n": 0, "total_s": 0.0, "max_s": 0.0})
        entry["n"] += 1
        entry["total_s"] += step["s"]
        entry["max_s"] = max(entry["max_s"], step["s"])
    return {"phases": phases, "figures": run["figures"], "frames": run["frames"]}


def _sizes(text: str) -> list[tuple[int, int]]:
    return [tuple(int(v) for v in item.lower().split("x")) for item in text.split(",") if item]


def run_measure(args) -> int:
    spike = Spike(Path(args.out))
    sizes = _sizes(args.sizes)
    tasks = [t for t in args.tasks.split(",") if t]
    folders = [Path(p) for p in args.packages]
    if not args.no_grid:
        for folder in folders:
            spike.grid(folder, sizes, tasks, args.sets)
    kinds = [k for k in (args.timings or "").split(",") if k]
    for folder in folders:
        for width, height in sizes:
            for kind in kinds:
                print(f"vram_spike: {kind} {folder.name} {width}x{height}", file=sys.stderr, flush=True)
                result = getattr(spike, kind)(folder, width, height)
                section = spike.timings.setdefault(kind.upper(), {"rows": []})
                section["rows"].append(result)
                spike._save()
    spike._save()
    return 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("prepare", help="write the grid's packages (WSL)")
    prepare.add_argument("--out", required=True, help="the spike folder, on a Windows drive; packages/ goes in it")
    prepare.add_argument("--golden", help="a folder of golden packages, one folder each (GoldenExportWinTest's)")
    measure = commands.add_parser("measure", help="measure on the GPU, in the installed renderer's Python (Windows)")
    measure.add_argument("--packages", nargs="+", required=True, help="package folders (one *.sh3d_render.json each)")
    measure.add_argument("--out", required=True, help="the run folder: rows.json, timings.json, jobs/")
    measure.add_argument("--sizes", default="1024x768,2048x1536,4096x3072", help="WxH,... (default: %(default)s)")
    measure.add_argument("--tasks", default="auto", help="auto, double or both, comma-separated (default: %(default)s)")
    measure.add_argument("--sets", default="own",
                         help="output sets, comma-separated, each '+'-joined names of "
                              f"{', '.join(SETS)}, or own (default: %(default)s); sky and behindGlass follow the scene")
    measure.add_argument("--no-grid", action="store_true", help="skip the grid jobs")
    measure.add_argument("--timings", default="", help="d3, d4, d5, comma-separated: measured at every size named")
    fitting = commands.add_parser("fit", help="fit the model on a run's rows (pure)")
    fitting.add_argument("rows", help="the run's rows.json (timings.json beside it is read too)")
    fitting.add_argument("--out", required=True, help="the JSON to write: grid, fit, misses, timings")
    fitting.add_argument("--total-mb", type=float, help="the reference GPU's total MiB (default: the rows')")
    prepare.add_argument("--textures", help="COUNTxSIDE,...: write only these RGB texture packages (D5)")
    halting = commands.add_parser("halt", help="refit the halt deadline in a model record (pure; ruling R41)")
    halting.add_argument("record", help="the model record, docs/audit/p3-3-vram-model.json: rewritten in place")
    args = parser.parse_args(argv)
    return {"prepare": run_prepare, "measure": run_measure, "fit": run_fit, "halt": run_halt}[args.command](args)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
