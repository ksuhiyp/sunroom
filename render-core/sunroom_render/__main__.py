# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Entry point of the renderer.

`python -m sunroom_render` without arguments serves protocol v1 on stdin and stdout (sunroom_render.protocol): the
mode the SH3D plugin starts.

`python -m sunroom_render render JSON [--device auto|gpu|cpu] [--preset NAME] [--denoise | --no-denoise]` renders one
scene-contract package into its folder and prints each event as one JSON line on stdout, in the protocol's shapes,
ending with `done` (exit code 0) or `error` (exit code 1). Ctrl+C stops the render early. The device and denoising
come from the JSON's quality block unless an option overrides them (ruling R19).
"""
import argparse
import json
import os
import signal
import sys
from pathlib import Path
from typing import TextIO

from sunroom_render import devices, protocol
from sunroom_render.config import load_config
from sunroom_render.engine import DEVICES, RenderJob, RenderRequest


def protocol_stdout() -> TextIO:
    """A UTF-8 stream on the process's real stdout, for protocol lines only. File descriptor 1 itself is pointed at
    stderr, so native code that prints (OIDN's banner, when OIDN_VERBOSE is set) cannot corrupt the stream."""
    sys.stdout.flush()
    stream = open(os.dup(1), "w", encoding="utf-8", newline="\n")
    os.dup2(2, 1)
    return stream


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        # The plugin writes UTF-8 whatever the console code page is (job folders can hold any character)
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
        return protocol.serve(sys.stdin, protocol_stdout())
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
    args = parser.parse_args(argv)

    out = protocol_stdout()

    def emit(event: dict) -> None:
        out.write(json.dumps(event) + "\n")
        out.flush()

    job = RenderJob(RenderRequest(args.json, args.device, args.preset, args.denoise), emit, config, devices.probe())
    signal.signal(signal.SIGINT, lambda signum, frame: job.stop())
    result = job.run()
    emit(result)
    return 0 if result["type"] == "done" else 1


if __name__ == "__main__":
    sys.exit(main())
