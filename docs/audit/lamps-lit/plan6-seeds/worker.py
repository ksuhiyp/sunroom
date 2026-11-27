# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Plan 6 Task 11 worker (adapted from docs/audit/lamps-lit/stop-glass/worker.py, whose stop-glass variants renderer 0.7.0
ships). Runs in the installed Windows renderer's Python, imports its sunroom_render, patches it at runtime, renders one job with
measure.npz and prints the done event as one JSON line.

    python.exe -X utf8 worker.py <package.json> <setting.json>      (driver.py runs it; its docstring has the commands)

setting: {"variant": "V0"|"V1"|"VP", "seed": null|int, "clamp": null|number, "preset": null, "denoise": null}
V0 glow off (lamps.glow 0, the `--no-glow` build); V1 the shipped glow (nothing patched on 0.7.0); VP Plan 4's reference:
every glow and bulb drawn matte black, still glowing, clamp off (set "clamp": 0): its pixels are the plan through the filter.
"""
import json
import sys
from pathlib import Path


def main(json_path: Path, setting_path: Path) -> int:
    from sunroom_render import devices, materials, scene_loader
    from sunroom_render.config import Config, load_config
    from sunroom_render.engine import RenderJob, RenderRequest

    setting = json.loads(setting_path.read_text(encoding="utf-8"))
    variant = setting["variant"]
    config = load_config()
    tunables = json.loads(json.dumps(config.tunables))
    if variant == "V0":
        tunables["lamps"]["glow"] = 0
    if setting.get("clamp") is not None:  # both firefly clamps (0 = off)
        tunables.setdefault("render", {}).update(radianceClamp=float(setting["clamp"]),
                                                 radianceClampNight=float(setting["clamp"]))
    config = Config(config.thresholds, tunables)
    patched = {"glows": [], "bulbs": []}

    if variant == "VP":
        own_glow = scene_loader.camera_glow_props

        def matte_glow(name, colour, power_W, efficacy, both_sides):
            props = own_glow(name, colour, power_W, efficacy, both_sides)
            m = f"scene.materials.{name}"
            props |= {f"{m}.type": "matte", f"{m}.kd": [0.0, 0.0, 0.0]}
            patched["glows"].append(name)
            return props

        def matte_bulb(name, colour, power_W, efficacy, both_sides):
            m = f"scene.materials.{name}"
            patched["bulbs"].append(name)
            return {f"{m}.type": "matte", f"{m}.kd": [0.0, 0.0, 0.0],
                    **materials.camera_glow_props(name, colour, power_W, efficacy, both_sides)}

        scene_loader.camera_glow_props = matte_glow
        scene_loader.bulb_props = matte_bulb

    if setting.get("seed") is not None:  # another sampler seed
        import pyluxcore
        own_settings = RenderJob._settings

        def settings(self, *args, **kwargs):
            properties = own_settings(self, *args, **kwargs)
            properties.Set(pyluxcore.Property("renderengine.seed", int(setting["seed"])))
            return properties

        RenderJob._settings = settings

    def emit(event: dict) -> None:
        if event["type"] == "status":
            print(f"worker: {event['phase']}", file=sys.stderr, flush=True)

    request = RenderRequest(json_path, "gpu", setting.get("preset"), setting.get("denoise"), measure=True)
    done = RenderJob(request, emit, config, devices.probe()).run()
    done["variant"], done["patched"] = variant, patched
    print(json.dumps(done), flush=True)
    return 0 if done["type"] == "done" else 1


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), Path(sys.argv[2])))
