"""P3-4 spike S1: does LuxCore's kernel cache follow TMP/TEMP set inside the renderer's process before pyluxcore is
imported? Runs in the installed Windows renderer's Python (see README.md):

    python.exe -X utf8 s1_cache_place.py CACHE_DIR JOB_DIR

Sets TMP and TEMP to CACHE_DIR, writes the test fixture package into JOB_DIR, renders it on the GPU at Draft and prints
one JSON line: phases, device, samples, cacheWritten (CACHE_DIR\\luxcorerender.org exists) and the cache's files.
Progress on stderr. Exit 1 when the render did not end `done`.
"""
import json
import os
import sys
import time
from pathlib import Path


def main() -> int:
    cache, job = Path(sys.argv[1]), Path(sys.argv[2])
    inherited = {name: os.environ.get(name) for name in ("TMP", "TEMP")}
    cache.mkdir(parents=True, exist_ok=True)
    os.environ["TMP"] = os.environ["TEMP"] = str(cache)  # before anything imports pyluxcore

    assert "pyluxcore" not in sys.modules
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "render-core" / "tests"))
    import fixturegen
    import sunroom_render
    from sunroom_render import devices
    from sunroom_render.config import load_config
    from sunroom_render.engine import RenderJob, RenderRequest

    config = load_config()
    probe = devices.probe()
    json_path = fixturegen.make_package(job)
    phases = []

    def emit(event):
        if event["type"] == "status":
            phases.append(event["phase"])
            print("s1: " + event["phase"], file=sys.stderr, flush=True)

    began = time.monotonic()
    result = RenderJob(RenderRequest(json_path, "gpu", "draft", True), emit, config, probe).run()
    root = cache / "luxcorerender.org"
    report = {"renderer": sunroom_render.__version__, "inherited": inherited, "cache": str(cache), "phases": phases,
              "result": result["type"], "device": result.get("device"), "samples": result.get("samples"),
              "times": result.get("times"), "wall_s": round(time.monotonic() - began, 2),
              "cacheWritten": root.is_dir(),
              "cacheFiles": {str(p.relative_to(cache)): p.stat().st_size for p in sorted(cache.rglob("*")) if p.is_file()}}
    if result["type"] != "done":
        report["error"] = result
    print(json.dumps(report), flush=True)
    return 0 if result["type"] == "done" else 1


if __name__ == "__main__":
    sys.exit(main())
