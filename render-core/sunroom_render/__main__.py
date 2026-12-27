# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Entry point of the renderer.

`python -m sunroom_render` without arguments serves protocol v1 on stdin and stdout (sunroom_render.protocol): the
mode the SH3D plugin starts.

`python -m sunroom_render render JSON [--device auto|gpu|cpu] [--preset NAME] [--denoise | --no-denoise] [--measure] [--no-glow]
[--tunables FILE] [--seed N] [--light-groups] [--sky-light picture|physical]`
renders one scene-contract package into its folder and prints each event as one JSON line on stdout, in the protocol's
shapes, ending with `done` (exit code 0) or `error` (exit code 1). Ctrl+C stops the render early. The device and
denoising come from the JSON's quality block unless an option overrides them (ruling R19). `--measure` also writes measure.npz,
the raw light layers (DIRECT_DIFFUSE, ALBEDO, EMISSION, INDIRECT_DIFFUSE) the white point is measured on, for tools; the protocol never
writes it. `--no-glow` renders this run's lamps as renderer 0.4.0 did (`lamps.glow` 0, AC-11-4), for the tools' baseline;
the protocol has no such option. `--tunables FILE` (renderer 0.8.2, BL-135) reads a JSON object of dotted keys, such as
{"whitePoint.covered": 0.4}, and sets those keys of config/tunables.json for this run (config.merge_overrides: a key must
exist and keep its type, else exit code 2 naming it); `--seed N` sets LuxCore's `renderengine.seed` (0 <= N < 2**32). Both are
for the tools' one-setting renders (the settings review): this process only, the protocol cannot ask for them, and `render`
builds one job per process, so the scene cache never holds scenes of two sets of tunables. renderer.log records them.
`--light-groups` (renderer 0.10.1, BL-115; needs `--measure`, else exit code 2) puts each kind of light in a light group of its own
(scene_loader.LIGHT_GROUPS) and writes each kind's radiance into measure.npz as `group_room`, `group_glow`, `group_sun`,
`group_sky`, `group_lamps` and `group_ceiling`, which add up to the film's raw RGB: for the tools that ask what lights a
surface. The protocol cannot ask for it; it changes no image.
`--sky-light picture|physical` (renderer 0.10.4, BL-165; tools only) says what lights a day home whose sky is a picture: its
own light (`picture`, the default) or LuxCore's sun and sky2 behind the picture's marker, the painted view kept (`physical`).

`python -m sunroom_render fingerprint JSON` prints one JSON line, `{"fingerprint": ..., "parts": {...}}`: the scene
fingerprint of the package (scene_cache) and the digests it is made of, to check whether two exports of one home match
(the renderer reuses a loaded scene only for an equal fingerprint). A package that cannot be read prints an `error`
line, as a job would end, and exits with code 1. It needs no GPU and never initialises LuxCore.

`python -m sunroom_render prewarm` (renderer 0.14.0) fills LuxCore's GPU kernel cache, as the install does, and says
what it does as JSON lines (sunroom_render.prewarm): exit code 0, also without a CUDA GPU, or 1.

Every other way of starting (renderer 0.14.0) first places LuxCore's kernel cache (kernel_cache.place) and writes one
line to stderr naming the folder.
"""
import argparse
import json
import os
import signal
import sys
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import TextIO

from sunroom_render import __version__, kernel_cache

# Before any import below loads pyluxcore: on Windows LuxCore's kernel cache goes where TMP and TEMP say (P3-4 §5.4)
if __name__ == "__main__" and kernel_cache.wanted(sys.argv[1:]):
    print(kernel_cache.startup_line(kernel_cache.place(), __version__), file=sys.stderr, flush=True)

from sunroom_render import devices, prewarm, protocol
from sunroom_render.config import load_config, load_overrides, merge_overrides
from sunroom_render.contract import BAD_SCENE, ContractError, read_package
from sunroom_render.engine import DEVICES, RenderJob, RenderRequest
from sunroom_render.scene_cache import fingerprint_parts, scene_fingerprint
from sunroom_render.scene_loader import SKY_LIGHTS


def protocol_stdout() -> TextIO:
    """A UTF-8 stream on the process's real stdout, for protocol lines only. File descriptor 1 itself is pointed at
    stderr, so native code that prints (OIDN's banner, when OIDN_VERBOSE is set) cannot corrupt the stream."""
    sys.stdout.flush()
    stream = open(os.dup(1), "w", encoding="utf-8", newline="\n")
    os.dup2(2, 1)
    return stream


def _emitter(out: TextIO) -> Callable[[dict], None]:
    """Writes each event as one JSON line on `out`."""
    def emit(event: dict) -> None:
        out.write(json.dumps(event) + "\n")
        out.flush()

    return emit


def _seed(text: str) -> int:
    """`--seed`: a 32-bit unsigned integer (LuxCore's seed type)."""
    try:
        seed = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not an integer") from None
    if not 0 <= seed < 2 ** 32:
        raise argparse.ArgumentTypeError(f"{seed} is not from 0 to {2 ** 32 - 1}")
    return seed


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        # The plugin writes UTF-8 whatever the console code page is (job folders can hold any character)
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
        return protocol.serve(sys.stdin, protocol_stdout(), exit_process=True)
    config = load_config()
    parser = argparse.ArgumentParser(prog="python -m sunroom_render")
    commands = parser.add_subparsers(dest="command", required=True)
    render = commands.add_parser("render", help="render one scene-contract package, printing events as JSON lines")
    render.add_argument("json", type=Path, help="the SH3D_render JSON; its folder receives the images and the log")
    render.add_argument("--device", choices=DEVICES, help="override the JSON's quality.device")
    render.add_argument("--preset", choices=sorted(config.tunables["presets"]), help="override the JSON's halts")
    render.add_argument("--denoise", dest="denoise", action="store_true", default=None,
                        help="override the JSON's quality.denoise")
    render.add_argument("--no-denoise", dest="denoise", action="store_false", default=None,
                        help="override it the other way")
    glow = render.add_mutually_exclusive_group()
    glow.add_argument("--no-glow", action="store_true",
                      help="render the lamps as renderer 0.4.0 did (lamps.glow 0), for this run only")
    glow.add_argument("--dark-glow", action="store_true",
                      help="renders the lamps' glass and bulbs as with the glow, the glow's emission at 0, for this run "
                           "only (BL-089)")
    render.add_argument("--tunables", type=Path, metavar="FILE",
                        help="a JSON object of dotted keys of tunables.json to set for this run (tools only)")
    render.add_argument("--seed", type=_seed, metavar="N",
                        help="LuxCore's renderengine.seed, 0 to 2**32 - 1 (tools only; default: LuxCore's own)")
    fingerprint = commands.add_parser("fingerprint", help="print the scene fingerprint of a package, as a JSON line")
    render.add_argument("--measure", action="store_true",
                        help="also write measure.npz, the raw light layers, beside final.npz (for tools)")
    render.add_argument("--light-groups", action="store_true",
                        help="also write each kind of light's radiance into measure.npz as group_<kind> (tools only; "
                             "needs --measure)")
    render.add_argument("--sky-light", choices=SKY_LIGHTS, default="picture",
                        help="what lights a day home whose sky is a picture: its own light (picture, the default) or "
                             "LuxCore's sun and sky2 behind the picture's marker, the painted view kept (physical) "
                             "(tools only; BL-165)")
    fingerprint.add_argument("json", type=Path, help="the SH3D_render JSON")
    commands.add_parser("prewarm", help="compile and cache the GPU kernels, printing what it does as JSON lines")
    args = parser.parse_args(argv)
    if args.command == "fingerprint":
        return _fingerprint(args.json)
    if args.command == "prewarm":
        return prewarm.run(_emitter(protocol_stdout()))
    if args.light_groups and not args.measure:  # the groups go into measure.npz: with no --measure they would go nowhere
        render.error("--light-groups needs --measure: the light groups are written into measure.npz")
    if args.tunables is not None:
        try:
            overrides = load_overrides(args.tunables)
            config = replace(config, tunables=merge_overrides(config.tunables, overrides), overrides=overrides)
        except ValueError as error:
            render.error(str(error))
    if args.no_glow:  # this process only: the scene cache does not key on lamps.glow, so it must not share a process
        config = replace(config, tunables={**config.tunables, "lamps": {**config.tunables["lamps"], "glow": 0}})
    if args.dark_glow:  # likewise: lamps.glowEmission is not in the scene cache's key either
        config = replace(config, tunables={**config.tunables,
                                           "lamps": {**config.tunables["lamps"], "glowEmission": 0}})

    emit = _emitter(protocol_stdout())
    job = RenderJob(RenderRequest(args.json, args.device, args.preset, args.denoise, args.measure, args.seed,
                                    args.light_groups, args.sky_light), emit, config, devices.probe())
    signal.signal(signal.SIGINT, lambda signum, frame: job.stop())
    result = job.run()
    emit(result)
    return 0 if result["type"] == "done" else 1


def _fingerprint(json_path: Path) -> int:
    """Prints the fingerprint line (exit code 0), or an `error` line for a package that cannot be read (exit code 1)."""
    try:
        raw = read_package(json_path)
        line = {"fingerprint": scene_fingerprint(raw), "parts": fingerprint_parts(raw)}
    except Exception as error:  # a damaged package, as a job would see it (engine._load_scene)
        message = error.message if isinstance(error, ContractError) else f"{type(error).__name__}: {error}"
        line = {"type": "error", "code": BAD_SCENE, "message": message}
    print(json.dumps(line))
    return 1 if "type" in line else 0


if __name__ == "__main__":
    sys.exit(main())
