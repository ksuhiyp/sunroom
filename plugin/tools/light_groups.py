# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Light groups on the real homes (BL-115, Plan 9 Task 5): which kind of light reaches the floor under the furniture, and how
much less of it than reaches the open floor nearby. A measuring tool, not product code.

    light_groups.py render --cases-root DIR --cases A,B --out FOLDER [--preset standard] [--denoise]
    light_groups.py report FOLDER --boxes contact_boxes.json
    light_groups.py check FOLDER CASE...

`render` renders each case's package (`DIR/<case>/scene.sh3d_render.json` and its `.glb`, a settings-review or comparison
export) one at a time on the installed Windows renderer, on the GPU, with `--measure --light-groups` (renderer 0.10.1; the
groups go into `measure.npz` as `group_<kind>`, one radiance array of each kind in `scene_loader.LIGHT_GROUPS`: room, glow,
sun, sky, lamps, ceiling), into `FOLDER/<case>/` (a folder on a Windows drive, under `%LOCALAPPDATA%\\Sunroom\\compare\\`, never
`jobs\\`), keeps the `done` event as `done.json` and slims the folder: the scene copy, the EXRs, `preview.png` and `lux\\` go,
`measure.npz` and `final.npz` stay. Without `--denoise` the job does not denoise (`--no-denoise`), so that its `final.npz` is the
raw film the groups add up to (`sum_check`); with it the job is the plugin's, denoised, and the sum is not checked.
Before each render it waits for the GPU to be under `GPU_IDLE_PERCENT` % busy (`nvidia-smi.exe`), checking every
`GPU_POLL_S` s for up to `GPU_WAIT_LIMIT_S`, then raises.

`report` reads `FOLDER/<case>/` for each case of the boxes file and prints one JSON object. The boxes file is
`contact_boxes.json`: per case `under` and `open`, pixel boxes `[x0, y0, x1, y1]` of the case's frame, floor in the shade of a
piece of furniture and open floor of the same material nearby, chosen by looking at the frame, and `seen`, the day Claude looked.
Per case (`report`): for each group the irradiance on each box, `shareOpen` and `shareUnder` (the group's share of the total
irradiance there) and `dip` (the group's irradiance under over its irradiance in the open: 1 is no shadow, 0 is none of that
light under the furniture); `total` the same for all the groups together; `layers` the same for DIRECT_DIFFUSE and
INDIRECT_DIFFUSE of `measure.npz`, which split the total by how the light came (the groups cannot be split that way: each
RADIANCE_GROUP holds a kind's direct and bounced light together); `check` (`check_groups`) and `sum` (`sum_check`). `check` prints
those two alone, for renders that have no boxes (the 8-group render).

The irradiance is the radiance over the albedo, per pixel, as `bounce_room.probe_ratios` does it, with one difference: the
albedo is pooled over the three channels (E = (L_r + L_g + L_b) / (a_r + a_g + a_b)), not divided channel by channel. A floor with
a blue albedo of 0.01 would otherwise read a blue irradiance 60 times its red one from the same light. A pixel whose pooled
albedo is at most `ALBEDO_EPSILON` is not a surface (the sky, an emitter, a hole): it is left out and counted in `dropped`, and a
box that is more than `MAX_DROPPED_SHARE` of such pixels is refused as not floor.
"""
import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

from sunroom_render.scene_loader import LIGHT_GROUPS

REPO = Path(__file__).resolve().parents[2]
GROUP_KINDS = tuple(LIGHT_GROUPS)  # room, glow, sun, sky, lamps, ceiling: `group_<kind>` in measure.npz
BOX_NAMES = ("under", "open")
ALBEDO_EPSILON = 1e-4  # pooled albedo (3 channels) at or below this is no surface: float noise, not a floor
MAX_DROPPED_SHARE = 0.5  # a box with more pixels than this that are no surface is not the floor
GPU_IDLE_PERCENT = 20  # the GPU runs a render only while nvidia-smi says it is busy for less than this
GPU_WAIT_LIMIT_S = 1800
GPU_POLL_S = 60
PACKAGE = "scene.sh3d_render.json"  # the package's name in a settings-review or comparison case folder
DONE_FIELDS = ("type", "device", "deviceName", "samples", "times", "vramPeakMB", "notes", "stopped")
SLIM_GLOBS = ("*.glb", "*.exr", "preview.png")  # what a render folder does not keep: the scene copy and the big images
SLIM_FOLDERS = ("lux",)


# ---- the arithmetic ----

def _check_box(name: str, box, height: int, width: int) -> tuple[int, int, int, int]:
    x0, y0, x1, y1 = (int(value) for value in box)
    if not (0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height):
        raise ValueError(f"the {name} box {[x0, y0, x1, y1]} is empty or outside the {width} x {height} image")
    return x0, y0, x1, y1


def report(groups: dict[str, np.ndarray], albedo: np.ndarray, boxes: dict) -> dict:
    """What the radiance arrays `groups` (each (height, width, 3), by name: the light groups, or any layers) say of the floor in
    the boxes `boxes["under"]` and `boxes["open"]` (pixels `[x0, y0, x1, y1]`; other keys, `seen`, are ignored): per name
    `irradianceUnder` and `irradianceOpen` (the mean over the box of the pixel's radiance over its albedo, `albedo` being the
    film's ALBEDO output), `shareOpen` and `shareUnder` (that irradiance over the sum of all the names', None when the sum is 0)
    and `dip` (under over open; None when the open irradiance is 0, which covers the group that is 0 in both) with `dipSE`, its
    standard error from the pixels' spread, which counts noise and the floor's own gradient across a box but not that the
    two boxes lie in different places. `total` is the sum of the names, with its `dip` and `dipSE`. Also `boxes`, `pixels` (those used) and `dropped` (the no-surface pixels left out) per box,
    and `albedo`, each box's mean. ValueError for a box outside the image or one that is mostly no surface."""
    albedo = np.asarray(albedo, dtype=np.float64)
    height, width = albedo.shape[:2]
    pooled = albedo.sum(axis=2)
    irradiance: dict[str, dict[str, float]] = {name: {} for name in groups}
    spread: dict[str, dict[str, float]] = {name: {} for name in groups}  # standard error of each mean, pixels as independent
    totals = {box_name: None for box_name in BOX_NAMES}  # each box's per-pixel total irradiance
    used, dropped, mean_albedo, checked = {}, {}, {}, {}
    for box_name in BOX_NAMES:
        x0, y0, x1, y1 = checked[box_name] = _check_box(box_name, boxes[box_name], height, width)
        surface = pooled[y0:y1, x0:x1]
        valid = surface > ALBEDO_EPSILON
        used[box_name], dropped[box_name] = int(valid.sum()), int(valid.size - valid.sum())
        if dropped[box_name] > MAX_DROPPED_SHARE * valid.size:
            raise ValueError(f"the {box_name} box {[x0, y0, x1, y1]} is {dropped[box_name]} of {valid.size} pixels with no albedo: "
                             "it is not the floor")
        mean_albedo[box_name] = float(surface[valid].mean() / 3)
        for name, array in groups.items():
            light = np.asarray(array, dtype=np.float64)[y0:y1, x0:x1].sum(axis=2)
            pixels = light[valid] / surface[valid]
            irradiance[name][box_name] = float(pixels.mean())
            spread[name][box_name] = float(pixels.std() / np.sqrt(pixels.size))
            totals[box_name] = pixels if totals[box_name] is None else totals[box_name] + pixels
    total = {box_name: sum(irradiance[name][box_name] for name in groups) for box_name in BOX_NAMES}
    total_se = {box_name: float(totals[box_name].std() / np.sqrt(totals[box_name].size)) if totals[box_name] is not None else 0.0
                for box_name in BOX_NAMES}

    def share(value: float, box_name: str) -> float | None:
        return value / total[box_name] if total[box_name] != 0 else None

    def dip(under: float, open_: float) -> float | None:
        return under / open_ if open_ != 0 else None

    def dip_se(under: float, open_: float, under_se: float, open_se: float) -> float | None:
        """The dip's standard error by first-order propagation of the two means' (independent); None when the dip is."""
        if open_ == 0:
            return None
        if under == 0:  # a dip of 0: the open mean's error multiplies 0
            return under_se / abs(open_)
        return abs(under / open_) * float(np.hypot(under_se / under, open_se / open_))

    return {
        "boxes": {box_name: list(checked[box_name]) for box_name in BOX_NAMES},
        "pixels": used, "dropped": dropped, "albedo": mean_albedo,
        "groups": {name: {"irradianceUnder": values["under"], "irradianceOpen": values["open"],
                          "shareUnder": share(values["under"], "under"), "shareOpen": share(values["open"], "open"),
                          "dip": dip(values["under"], values["open"]),
                          "dipSE": dip_se(values["under"], values["open"], spread[name]["under"], spread[name]["open"])}
                   for name, values in irradiance.items()},
        "total": {"irradianceUnder": total["under"], "irradianceOpen": total["open"],
                  "dip": dip(total["under"], total["open"]),
                  "dipSE": dip_se(total["under"], total["open"], total_se["under"], total_se["open"])},
    }


def check_groups(groups: dict[str, np.ndarray]) -> dict:
    """The GPU check of Task 3's light groups: every kind of `GROUP_KINDS` is in `groups`, and every array is finite and not
    negative. `missing` the kinds that are not, `negativePixels` and `nonFinitePixels` the pixels (any channel) that are, `minimum`
    the smallest finite value, `empty` the kinds whose array is 0 everywhere (a light the scene lacks), `means` each kind's mean
    over the frame (the share of the film's light that falls in `room`, LuxCore's default group, is the light no kind claimed),
    `ok` all of it."""
    missing = [kind for kind in GROUP_KINDS if kind not in groups]
    negative = non_finite = 0
    minimum = None
    empty, means = [], {}
    for kind, array in groups.items():
        array = np.asarray(array)
        finite = np.isfinite(array)
        means[kind] = float(array[finite].mean()) if finite.any() else None
        non_finite += int((~finite).any(axis=2).sum())
        negative += int((array < 0).any(axis=2).sum())
        if finite.any():
            low = float(array[finite].min())
            minimum = low if minimum is None else min(minimum, low)
        if not (array != 0).any():
            empty.append(kind)
    return {"ok": not missing and negative == 0 and non_finite == 0, "missing": missing, "negativePixels": negative,
            "nonFinitePixels": non_finite, "minimum": minimum, "empty": empty, "means": means}


def sum_check(groups: dict[str, np.ndarray], film: np.ndarray) -> dict:
    """How far the groups' sum is from the film's RGB (`film`, (height, width, 3), the raw film: a job that did not denoise has
    it in `final.npz`): `maxAbs` the largest difference of any value, `p99Abs` its 99th percentile, `meanRelative` the mean
    absolute difference over the film's mean, `meanSigned` the signed mean difference over the film's mean (groups less film: a
    light no group claims is negative) and `film` the film's mean. The sky markers' 1e-4 where they are seen is in the film and
    in no output."""
    film = np.asarray(film, dtype=np.float64)
    total = sum(np.asarray(array, dtype=np.float64) for array in groups.values())
    difference = total - film
    mean = float(film.mean())
    return {"maxAbs": float(np.abs(difference).max()), "p99Abs": float(np.percentile(np.abs(difference), 99)),
            "meanRelative": float(np.abs(difference).mean() / mean) if mean > 0 else None,
            "meanSigned": float(difference.mean() / mean) if mean > 0 else None, "film": mean}


# ---- the report over a folder ----

def _layers(measure) -> dict[str, np.ndarray]:
    return {"direct": measure["direct"], "indirect": measure["indirect"]}


def _read_case(where: Path) -> tuple[dict, dict, np.ndarray, dict]:
    """`(groups, layers, albedo, done)` of the case folder `where`: its `measure.npz` and `done.json` (`{}` without one)."""
    with np.load(where / "measure.npz") as measure:
        groups = {kind: measure[f"group_{kind}"] for kind in GROUP_KINDS if f"group_{kind}" in measure.files}
        layers, albedo = _layers(measure), measure["albedo"]
    done = json.loads((where / "done.json").read_text(encoding="utf-8")) if (where / "done.json").is_file() else {}
    return groups, layers, albedo, done


def _checks(where: Path, groups: dict, done: dict) -> dict:
    """`check`, `sum` (None, with `sumNote`, when the job denoised: its `final.npz` is not the film the groups add up to) and the
    case's `done` event, cut to `DONE_FIELDS`."""
    result = {"check": check_groups(groups), "done": {key: done[key] for key in DONE_FIELDS if key in done},
              "sum": None, "sumNote": None}
    if (done.get("times") or {}).get("denoise_s", 0.0) > 0:
        result["sumNote"] = "the job was denoised: final.npz is the denoised film, not the raw one the groups add up to"
    elif not (where / "final.npz").is_file():
        result["sumNote"] = "no final.npz"
    else:
        with np.load(where / "final.npz") as final:
            result["sum"] = sum_check(groups, final["radiance"])
    return result


def report_folder(folder: Path, boxes_path: Path) -> dict:
    """`{"cases": {case: ...}}`: for each case of the boxes file, `report` of its groups in `folder/<case>/measure.npz`, plus
    `layers` (`report` of the direct and indirect layers; `directPlusIndirect` their total, which leaves out light that left the
    surface glossy or specular and any emission), `check`, `sum`, `sumNote` and `done` (`_checks`). A case with no
    `measure.npz` is `{"error": ...}`."""
    folder = Path(folder)
    boxes = json.loads(Path(boxes_path).read_text(encoding="utf-8"))
    cases = {}
    for case, entry in boxes.items():
        where = folder / case
        if not (where / "measure.npz").is_file():
            cases[case] = {"error": f"not rendered: no measure.npz in {where}"}
            continue
        groups, layers, albedo, done = _read_case(where)
        result = report(groups, albedo, entry)
        split = report(layers, albedo, entry)
        result["layers"] = split["groups"] | {"directPlusIndirect": split["total"]}
        cases[case] = result | _checks(where, groups, done)
    return {"cases": cases}


def check_folder(folder: Path, cases: list[str]) -> dict:
    """`{"cases": {case: {"check", "sum", "sumNote", "done"}}}` for `cases` of `folder`, with no boxes: the GPU check of the light
    groups (all present, finite, not negative; their sum against the film) on a render that needs no contact boxes."""
    folder = Path(folder)
    result = {}
    for case in cases:
        where = folder / case
        if not (where / "measure.npz").is_file():
            result[case] = {"error": f"not rendered: no measure.npz in {where}"}
            continue
        groups, _, _, done = _read_case(where)
        result[case] = _checks(where, groups, done)
    return {"cases": result}


# ---- the renders (Windows GPU) ----

def log(message: str) -> None:
    print(f"light_groups: {message}", file=sys.stderr, flush=True)


def render_command(renderer: str, scene: str, preset: str, *, denoise: bool = False) -> list[str]:
    """The command of one render, on the GPU, asking for `measure.npz` and the light groups. `denoise` False adds
    `--no-denoise`; True leaves the package's own setting (denoised: its `quality.denoise`)."""
    command = ["cmd.exe", "/c", "call", renderer, "render", scene, "--device", "gpu", "--preset", preset, "--measure",
               "--light-groups"]
    if not denoise:
        command.append("--no-denoise")
    return command


def wait_for_idle_gpu(poll_s: float = GPU_POLL_S, limit_s: float = GPU_WAIT_LIMIT_S) -> int:
    """Returns the GPU's busy percentage once `nvidia-smi.exe` says it is under `GPU_IDLE_PERCENT`; checks every `poll_s`
    seconds for up to `limit_s` and then raises RuntimeError."""
    waited = 0.0
    while True:
        busy = int(subprocess.run(["nvidia-smi.exe", "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"],
                                  capture_output=True, check=True, text=True, stdin=subprocess.DEVNULL,
                                  cwd="/mnt/c").stdout.split()[0])
        if busy < GPU_IDLE_PERCENT:
            return busy
        if waited >= limit_s:
            raise RuntimeError(f"the GPU stayed busy ({busy} %) for {limit_s:.0f} s")
        log(f"the GPU is {busy} % busy: waiting")
        time.sleep(poll_s)
        waited += poll_s


def slim(folder: Path) -> None:
    """Deletes what a case folder does not keep: the package's scene copy, the EXRs and preview, LuxCore's `lux` folder."""
    for pattern in SLIM_GLOBS:
        for item in folder.glob(pattern):
            item.unlink()
    for name in SLIM_FOLDERS:
        shutil.rmtree(folder / name, ignore_errors=True)


def render_case(source: Path, folder: Path, renderer: str, preset: str, denoise: bool) -> dict:
    """Copies the package of `source` (every file of its folder but case.json) into `folder`, renders it there on the GPU with
    the light groups, writes the `done` event as `folder/done.json` and slims the folder; returns the event. RuntimeError when the
    render ends in anything but `done` on the GPU. The renderer's stderr goes to `folder/renderer-stderr.log`."""
    import compare  # lazy: the report needs none of the Windows helpers
    folder.mkdir(parents=True, exist_ok=True)
    for item in source.parent.iterdir():
        if item.is_file() and item.name != "case.json":
            shutil.copy2(item, folder / item.name)
    scene = compare.windows_path(folder / source.name)
    last, started = None, time.monotonic()
    with (folder / "renderer-stderr.log").open("wb") as stderr:
        process = subprocess.Popen(render_command(renderer, scene, preset, denoise=denoise), cwd="/mnt/c",
                                   stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=stderr)
        try:
            for raw in process.stdout:
                try:
                    event = json.loads(raw.decode("utf-8"))
                except ValueError:
                    continue
                last = event
                if event.get("type") == "status":
                    log(f"  {event.get('phase')} ({time.monotonic() - started:.0f} s)")
            process.wait()
        except BaseException:
            compare.kill_windows_processes(scene)
            process.kill()
            raise
    (folder / "done.json").write_text(json.dumps(last), encoding="utf-8")
    if last is None or last.get("type") != "done":
        raise RuntimeError(f"{folder.name}: the renderer ended with {last or 'no output'} (exit {process.returncode}); "
                           f"stderr in {folder / 'renderer-stderr.log'}")
    if last.get("device") != "gpu":
        raise RuntimeError(f"{folder.name}: rendered on {last.get('device')}, not the GPU: {last.get('notes')}")
    slim(folder)
    return last


def render_cases(cases_root: Path, cases: list[str], out: Path, preset: str = "standard", denoise: bool = False) -> int:
    """Renders `cases` of `cases_root` one at a time into `out/<case>/` (`render_case`); 1 when a render failed, else 0."""
    import bounce_room  # lazy, as compare is: the Windows helpers
    bounce_room.require_windows_drive(out)
    renderer = bounce_room.installed_renderer()
    failed = 0
    for case in cases:
        package = cases_root / case / PACKAGE
        if not package.is_file():
            log(f"{case}: no {package}")
            failed += 1
            continue
        busy = wait_for_idle_gpu()
        log(f"{case}: rendering (GPU {busy} % busy)")
        try:
            done = render_case(package, out / case, renderer, preset, denoise)
        except (RuntimeError, OSError) as error:
            log(f"{case}: {error}")
            failed += 1
            continue
        log(f"{case}: done, {done.get('samples')} samples on {done.get('deviceName')}, {done.get('times')}")
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    sys.path.insert(0, str(REPO / "plugin" / "tools"))
    sys.path.insert(0, str(REPO / "render-core" / "tools"))
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    render = commands.add_parser("render", help="render cases with --measure --light-groups on the Windows GPU")
    render.add_argument("--cases-root", type=Path, required=True,
                        help="folder of case folders (settings-review packages or a comparison export), WSL or Windows path")
    render.add_argument("--cases", required=True, help="case ids, comma-separated")
    render.add_argument("--out", type=Path, required=True, help="the folder to render into, on a Windows drive")
    render.add_argument("--preset", default="standard")
    render.add_argument("--denoise", action="store_true", help="denoise as the package says (default: no denoise)")
    summary = commands.add_parser("report", help="print the report of a folder of renders")
    summary.add_argument("folder", type=Path)
    summary.add_argument("--boxes", type=Path, required=True)
    checks = commands.add_parser("check", help="print the light-group check and the sum of renders that have no boxes")
    checks.add_argument("folder", type=Path)
    checks.add_argument("cases", nargs="+")
    args = parser.parse_args(argv)
    if args.command == "check":
        print(json.dumps(check_folder(args.folder, args.cases), indent=1, allow_nan=False))
        return 0
    if args.command == "report":
        print(json.dumps(report_folder(args.folder, args.boxes), indent=1, allow_nan=False))
        return 0
    import bounce_room
    root, out = bounce_room.local_path(str(args.cases_root)), bounce_room.local_path(str(args.out))
    return render_cases(root, [c for c in args.cases.split(",") if c], out, args.preset, args.denoise)


if __name__ == "__main__":
    sys.exit(main())
