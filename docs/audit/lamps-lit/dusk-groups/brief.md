# Brief: how much of Example7's dusk wall light comes from the lamps (Phase 2 Plan 6 design recon)

You are doing a measurement for a design discussion. Nothing goes into git and no file under the repo changes.
Repo: `/home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu` (read `CLAUDE.md` rows "Clean check" and "Render a scene (CLI)").
LuxCore Java/vendor sources are ISO-8859-1: use `grep -a` on them.

## The question

In the comparison run `20261126-005636` the owner judged Example7 at dusk: "lamps are not lit in Example7 at dusk: the
lamp-lit right wall and doorway". The crop is `dk-lampwall` in `plugin/tools/look_crops.json`: box x 760-1020, y 100-400 of
the 1024x768 frame. In the GPU render that wall is a flat grey-white wash; SunFlow and YafaRay show a bright gradient there.
We need numbers, not guesses: **what share of that wall's light (and the doorway's, and the whole frame's) comes from the
lamps, against the sky, at dusk** — and what the automatic exposure does to it.

## Inputs

- Package: `/mnt/c/Users/Suhayb/AppData/Local/Sunroom/compare/20261126-005636/example7-dusk/gpu/scene.sh3d_render.json`
  (+ `scene.glb`). Copy it to a fresh run folder first, never render in place:
  `/mnt/c/Users/Suhayb/AppData/Local/Sunroom/compare/plan6-dusk-groups-<yyyyMMdd-HHmmss>/`.
- That folder's `final.npz` and `final.png`/`gpu-auto.png`/`gpu-fixed.png` (one level up) are what the owner saw.
- The installed Windows renderer (0.6.0, same as repo main) and its Python: see how `render-core/tools/clean_check.py`
  finds and runs them (`work()`, `render()`, `powershell()`), and how `work()` patches `RenderJob._settings` at runtime.
  Use the same technique: a worker script you write (in the run folder or the scratchpad) that imports the installed
  `sunroom_render`, patches what it needs at runtime, and runs one `RenderJob`.

## What to do

1. Read the package JSON: list every light that is on (point lights with `power_W`, their `objectId`, position, colour;
   ceiling lights; mesh lights; area lights; sun enabled or not; sky mode). Note which lamps sit near the right wall /
   doorway of the crop (use the camera in the JSON to reason, or project positions with the camera).
2. Render the dusk package on the GPU, same preset and size as the comparison run (see the job's `renderer.log` for the
   preset, samples and clamp), with each light family in its own LuxCore light group, and a `RADIANCE_GROUP` film output
   per group. Light names in the scene (`render-core/sunroom_render/scene_loader.py`): sun `sun`, sky `sky2` or `skytex`,
   sky marker `skymark` (already group 1 — keep it), point lights `p<i>`, ceiling lights `c<i>`; mesh lights and area
   lights are emissive materials (`scene.materials.<m>.emission.id`). Suggested groups: 0 = sun + sky, 1 = sky marker
   (unchanged), 2 = point lamps, 3 = ceiling lights, 4 = mesh + area lights. Patch the loader functions at runtime (for
   example wrap `_add_sphere_lights`, `_add_sky`, `_add_mesh_lights`, `_add_area_lights`, or post-edit `props` before
   `scene.Parse`) and add the film outputs (see `engine.film_outputs`, which numbers the outputs; append yours after its
   last one so the renderer's own reads still work). Check in the log/outputs that each group is non-empty where expected
   and that the groups sum to the RGB output (within noise) — that is your proof the split is right.
   Use a GPU lock so another agent's renders don't overlap yours: wrap each render command in
   `flock /tmp/claude-1000/-home-suhayb-repos-sh3d/c4c6a455-d906-4299-a38e-9542d0570294/scratchpad/gpu.lock <command>`.
3. Measure, in linear radiance (Rec.709 Y) per group: the crop box; inside it, the plain wall (exclude the doorway opening
   and the picture frame — pick boxes by looking at the image) and the doorway opening separately; the whole frame
   excluding the window/sky pixels. Report each group's share of the total.
4. Exposure: from the job's `final.npz` (see `render-core/sunroom_render/tone.py`, `linear_image.py`, `engine.py` for what
   it records) report the exposure the automatic meter chose and what the incident meter read; also compare with the
   `example7-night` and `example7` (day) jobs of the same run if their `final.npz` hold the same fields, so we can see how
   far dusk is pushed up compared with night.
5. Images for the owner and the coordinator to look at (PNG, in the run folder): the lamps-only group and the sun+sky-only
   group, each toned with the **final image's own exposure and tone** (so they add up visually to the final), plus the
   crop of each at full size, side by side with the final's crop. If re-toning with the renderer's tone stage is too
   involved, a plain scale by the same exposure plus the renderer's display curve (`tone.py`) is fine — say which you did.
6. Optional, only if cheap (one extra render): the same frame with the sky off (lamps only) at the night case's exposure,
   to show what the wall looks like lit by lamps alone.

## Report

Write `/tmp/claude-1000/-home-suhayb-repos-sh3d/c4c6a455-d906-4299-a38e-9542d0570294/scratchpad/plan6-dusk-report.md`:
the lights that are on, the method (how groups were set, the sum check), a table of shares per region, the exposure
figures, the image paths, render time, and anything surprising. Plain sentences, figures with their units. Your final
message to the coordinator: at most 10 lines with the headline numbers and the report path.
Keep your own context lean: redirect long command output to files and read only what you need.
