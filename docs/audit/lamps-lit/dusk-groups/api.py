# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
import pyluxcore
p = pyluxcore.Properties()
p.Set(pyluxcore.Property("scene.lights.p0.type", "sphere"))
p.Set(pyluxcore.Property("scene.lights.p0.id", 2))
p.Set(pyluxcore.Property("scene.lights.sun.type", "sun"))
p.Set(pyluxcore.Property("scene.materials.m1.emission", [1.0,1.0,1.0]))
print(p.GetAllUniqueSubNames("scene.lights"), p.GetAllUniqueSubNames("scene.materials"))
print(p.IsDefined("scene.materials.m1.emission"), p.Get("scene.lights.p0.id").GetInt(), p.Get("scene.lights.p0.type").GetString())
print(p.GetAllNames("scene.lights.sun."))
p.Delete("scene.lights.sun.type"); print(p.GetAllUniqueSubNames("scene.lights"))
print([m for m in dir(p) if not m.startswith('_')][:60])
