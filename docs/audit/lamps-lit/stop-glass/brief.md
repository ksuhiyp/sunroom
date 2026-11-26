# Brief: can lamp glass stop every camera ray and still let the lamp's light out? (Phase 2 Plan 6 design spike)

A throwaway spike for a design discussion. Nothing goes into git and no file under the repo changes; patch at runtime.
Repo: `/home/suhayb/repos/sh3d/sh3d-gpu-starter/sh3d-gpu`. Read first: `CLAUDE.md` ("Clean check", "Render a scene"),
`render-core/sunroom_render/materials.py` (`camera_glow_props`, `bulb_props`, the module notes on archglass and
`GLOW_MAP_GAIN`), `render-core/sunroom_render/scene_loader.py` (`_add_lamps`), `docs/phase2-log.md` lines 2477-2543
(Plan 4's glow spikes: what was tried and why each failed), and the backlog item "A frosted glow, and a glow at full
planned brightness" in `docs/superpowers/plans/2026-11-22-phase2-plan3-backlog.md`.

## Background

Lamps glow for the camera only ("keep-archglow"): the lamp's glass keeps its `archglass` material and gets an emission that
is hidden from bounced rays and from direct-light sampling, while the lamp's invisible `sphere` light keeps lighting the
room. The glow shows at about a quarter of its planned brightness because LuxCore's archglass is a *pass-through*
material: per camera ray it picks transmit or reflect with a threshold clamped to [0.25, 0.75] (for clear glass 0.75
transmit), and emission is only added on the 25 % of samples where the ray stops. It is also speckled before the denoiser,
and at night the variance clamp (`render.radianceClampNight` 1,600) drags such on/off pixels down (bulbs show at 6-9 %).

LuxCore 2.10.1 has a material property `transparency.shadow` (colour). In the path kernel (`Scene_Intersect`), a hit that
is not pass-through, on a **shadow ray**, continues with `throughput *= shadowTransparency` when that colour is non-black,
and sets `throughShadowTransparency`, which turns MIS off for that direct-light connection (weight 1). Camera and bounced
rays see the material as normal. The kernel source is in
`/tmp/claude-1000/-home-suhayb-repos-sh3d/c4c6a455-d906-4299-a38e-9542d0570294/scratchpad/so_strings.txt` (strings of the
pyluxcore `.so`; grep it, don't read it whole).

Plan 4 used shadow transparency twice and failed: translucent glass passing shadow rays counted the light twice (room
1.2-1.75x: the glass is lit by direct light sampling and bounced rays then see that), and black camera-only shells
absorbed bounced light (0.88 on a glass-plus-opaque fixture's floor).

## Hypothesis to test ("stop-glass")

Draw each glowing lamp-glass primitive as LuxCore `glass` (not archglass) with interior IOR equal to exterior (1.0; try
1.0001 if 1.0 misbehaves), `kr` black, `kt` the colour archglass uses today, plus `transparency.shadow` equal to what
archglass passes on a shadow ray today (derive it from `ArchGlassMaterial_EvalSpecularTransmission` in the kernel strings at
normal incidence; start from `kt` if that is unclear and say so), plus today's `camera_glow_props`. Expected: every camera
ray stops at the glass (a specular straight-through event, not pass-through), so the glow shows on every sample (about 4x
today's mean, at its planned radiance), with no on/off speckle and no clamp drag; the inside stays visible through the glass;
bounced rays go straight through (weight kt, as today on average); shadow rays to the sphere light pass via
`transparency.shadow`, so the room's light stays today's. Bulbs the same way: `glass` kt 1, kr 0, IOR 1,
`transparency.shadow` 1, plus the glow (instead of `bulb_props`'s archglass trick).
Known risks to look for: (a) a glow seen through another glowing glass is now hidden (the camera ray has bounced once, and
the glow is hidden from bounced specular rays) — e.g. a glass bulb inside the hanging light's glass shade; (b) light from
the sky or mesh lights seen *through* lamp glass may be counted twice (shadow ray at MIS weight 1 plus the BSDF path after a
specular event at weight 1) — small solid angles, but measure the room; (c) path depth: each glass surface is now a bounce.

## Variants and cases

Variants: V0 glow off (`lamps.glow` 0), V1 today (keep-archglow), V2 stop-glass. Optional V2b: V2 with the glow's
`visibility.indirect.specular.enable` true (so risk (a) shows the inner glow), and note what a mirror would show.
Cases (copy packages into a fresh run folder `/mnt/c/Users/Suhayb/AppData/Local/Sunroom/compare/plan6-stopglass-<yyyyMMdd-HHmmss>/`,
never render in place):
- `example7-lamps-day` and `example7-lamps-night` from `/mnt/c/Users/Suhayb/AppData/Local/Sunroom/compare/20261126-005636/<case>/gpu/`
  (the hanging light, inside glass, and the right-wall uplight, glass plus opaque).
- If cheap to find: the close-up lamp views of Plan 4's spikes (`.../compare/plan4-glow2-20261124-160734/`) and the lamp
  calibration homes Plan 4 built for [TH-50] (`calib-lamp-*`; see `plugin/tools/compare.py` for its glow-off TH-50 rows and
  `docs/superpowers/plans/2026-11-24-phase2-plan4-lamps-white.md` for where they live). One case with a seen-directly bulb at
  night (`calib-lamp-bare` or a candle/open shade) for the bulb test.
Render on the Windows GPU with the installed renderer's Python, the comparison run's preset and size, using
`render-core/tools/clean_check.py`'s technique (a worker that imports the installed `sunroom_render` and patches at runtime;
see `work()`). Wrap each render in the GPU lock, another agent shares the GPU:
`flock /tmp/claude-1000/-home-suhayb-repos-sh3d/c4c6a455-d906-4299-a38e-9542d0570294/scratchpad/gpu.lock <command>`.

## Measure

1. Glow: the glowing glass pixels (mask: the `EMISSION` film output above 0, or the glow primitives' material ids) — mean
   linear radiance V2/V1 (expect about 4) and V2 against the planned radiance `camera_glow_props` sets; the same for bulbs.
2. Room light: the mean luminance of everything that is not glow, not sky, V1/V0 and V2/V0, whole frame and the walls and
   floor near each lamp; the TH-50 patches if you found the calibration homes. Bar: within ±5 % of V0
   (`checks.lampLightChangeMax`).
3. Noise: `clean_check.py`'s `speckles` and `grain` (import its functions) V2 against V1.
4. Time per render.
5. Images: crops of each lamp in V0, V1, V2 (and V2b) side by side, final tone, full size and a 2x zoom, plus whole frames,
   saved as PNGs in the run folder, so the coordinator can look.

## Report

Write `/tmp/claude-1000/-home-suhayb-repos-sh3d/c4c6a455-d906-4299-a38e-9542d0570294/scratchpad/plan6-stopglass-report.md`:
exactly what was patched (property names and values), the tables, the image paths, what each risk (a)-(c) showed, and
your verdict: does stop-glass meet the bars, and what does it look like. If it fails, say why and whether a variant would
fix it (try at most two variants yourself). Final message to the coordinator: at most 12 lines with the headline figures
and the report path. Keep your own context lean: redirect long output to files, read only what you need.
