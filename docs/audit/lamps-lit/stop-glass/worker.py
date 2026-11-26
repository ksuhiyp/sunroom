# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Stop-glass spike worker (Plan 6 design, throwaway). Runs in the installed Windows renderer's Python, like
render-core/tools/clean_check.py's work(): imports the installed sunroom_render, patches it at runtime, renders one job
with measure.npz, prints the done event as one JSON line.

    python.exe -X utf8 worker.py <package.json> <setting.json>

setting: {"variant": "V0"|"V1"|"V2"|"V2b", "ior": 1.0, "factors": {"g<prim>": f}, "preset": null, "denoise": null}
V0 glow off (lamps.glow 0); V1 today (keep-archglow); V2 stop-glass; V2b stop-glass + glow visible to indirect specular.
"""
import json
import re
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
    if setting.get("clamp") is not None:  # both firefly clamps, as clean_check's --clamp (0 = off)
        tunables.setdefault("render", {}).update(radianceClamp=float(setting["clamp"]),
                                                 radianceClampNight=float(setting["clamp"]))
    config = Config(config.thresholds, tunables)
    patched = {"glows": [], "bulbs": [], "skipped": []}

    if variant == "VP":  # Plan 4's planned-radiance reference: every glow and bulb drawn matte black, glowing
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

    if variant in ("V2", "V2b", "V2i"):
        ior = float(setting.get("ior", 1.0))
        factors = setting.get("factors", {})
        specular = variant == "V2b"
        inner = set(setting.get("inner", [])) if variant == "V2i" else set()  # V2i: only these glows seen after a specular bounce
        own_material_props = scene_loader.material_props
        own_glow = scene_loader.camera_glow_props
        seen = {}

        def material_props(name, mat, *args, **kwargs):
            props = own_material_props(name, mat, *args, **kwargs)
            if re.fullmatch(r"g\d+", name):
                seen[name] = props
            return props

        def stop_glass(name, kt, shadow):
            m = f"scene.materials.{name}"
            return {f"{m}.type": "glass", f"{m}.kt": kt, f"{m}.kr": [0.0, 0.0, 0.0], f"{m}.interiorior": ior,
                    f"{m}.exteriorior": 1.0, f"{m}.transparency.shadow": shadow}

        def camera_glow_props(name, colour, power_W, efficacy, both_sides):
            props = own_glow(name, colour, power_W, efficacy, both_sides)
            m = f"scene.materials.{name}"
            base = seen.get(name, {})
            if base.get(f"{m}.type") in ("archglass", "glass"):
                kt = [float(c) for c in base[f"{m}.kt"]]
                f = float(factors.get(name, 1.0))
                props |= stop_glass(name, kt, [c * f for c in kt])
                patched["glows"].append({"name": name, "kt": kt, "shadow": [c * f for c in kt],
                                         "wasType": base.get(f"{m}.type"), "wasIor": base.get(f"{m}.interiorior")})
            else:
                patched["skipped"].append({"name": name, "type": base.get(f"{m}.type")})
            if specular or name in inner:
                props[f"{m}.visibility.indirect.specular.enable"] = True
                patched.setdefault("specularVisible", []).append(name)
            return props

        def bulb_props(name, colour, power_W, efficacy, both_sides):
            m = f"scene.materials.{name}"
            props = {**stop_glass(name, [1.0, 1.0, 1.0], [1.0, 1.0, 1.0]),
                     **materials.camera_glow_props(name, colour, power_W, efficacy, both_sides)}
            if specular:
                props[f"{m}.visibility.indirect.specular.enable"] = True
            patched["bulbs"].append(name)
            return props

        scene_loader.material_props = material_props
        scene_loader.camera_glow_props = camera_glow_props
        scene_loader.bulb_props = bulb_props

    if setting.get("seed") is not None:  # another sampler seed: a second render of the same setting (noise floor)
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
