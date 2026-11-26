# LuxCore 2.10.1 tools for lamps that read as lit (Phase 2 Plan 6 research, 26 Nov 2026)

Research done at the start of the Plan 6 design (`docs/superpowers/specs/2026-11-26-phase2-plan6-lamps-lit-design.md`), as
Suhayb asked on 25 Nov: look again at what LuxCore offers before tuning what is in use. Every property name below was checked
in the installed binary (`grep -a -c NAME` on `render-core/.venv/.../pyluxcore.cpython-313-x86_64-linux-gnu.so`) and, where
the behaviour matters, read in the OpenCL kernel source the binary carries (`strings -n 4` of it).

## The problem in LuxCore's terms

A lamp's glow is emission on its glass, hidden from bounced rays (`visibility.indirect.*.enable` false) and from direct-light
sampling (`emission.directlightsampling.type` DISABLED), so only the camera sees it (Plan 4, "keep-archglow"). The glass is
`archglass`, a pass-through material: `ArchGlassMaterial_GetPassThroughTransparency` picks transmit or reflect per ray with
`threshold = clamp(trans / (refl + trans), 0.25, 0.75)`; clear glass transmits on 75 % of rays and a ray that passes through
never "hits" the glass, so its emission is added on about 25 % of camera samples. Measured: the glow shows at 0.22-0.25 of
its planned radiance, flickers sample to sample, and the variance clamp (`path.clamping.variance.maxvalue`) drags such on/off
pixels down at night (bulbs at 7-9 % of plan).

## Tools, what each does here, and what was done with it

| Tool (property) | In 2.10.1 | What it offers | Taken? |
| --- | --- | --- | --- |
| `scene.materials.<m>.transparency.shadow` (colour) | yes | A hit that is not pass-through, on a **shadow ray**, continues with throughput × this colour and turns MIS off for that connection (`Scene_Intersect`, `throughShadowTransparency`); camera and bounced rays see the material as normal | **Yes**: with `glass` at IOR 1 ("stop-glass"), the camera stops at every sample while the lamp's light leaves as today. Plan 4 had used it with translucent glass (light counted twice, 1.2-1.75 ×) and black shells (bounced light blocked, 0.88) |
| `glass` with `interiorior` = `exteriorior` = 1, `kr` 0 | yes | A straight-through transmitter that is a real hit (a specular event), so emission is added on every camera sample | **Yes** (with the above). Costs: no Fresnel reflection on glowing glass; a glow behind another glowing glass is hidden (the ray has bounced) |
| `<m>.visibility.indirect.specular.enable` on an emission | yes (used since Plan 4) | Shows an emission after a specular bounce | **Yes, for inner glows only** (a glow behind another glowing glass): +0.3-1.4 % room light; on every glow +1-4 % |
| Light groups: `<light>.id`, `<m>.emission.id`, film output `RADIANCE_GROUP`, `film.imagepipelines.<n>.radiancescales.<g>.globalscale / rgbscale` | yes (one group, the sky marker, used since the look fixes) | The film keeps each group's light apart; the pipeline can rescale groups without re-rendering | **As a measuring tool** (the dusk wall's light by source, `lamps-lit/dusk-groups-report.md`). Not as a product control: rescaling lamps after the render would be a user setting, not asked for |
| `scene.objects.<o>.camerainvisible` | yes | Object invisible to camera rays only | Tried in Plan 4 (keep-glow); not needed now |
| A second, camera-only render pass composited over the image (coverage from `OBJECT_ID_MASK` / `MATERIAL_ID_MASK`) | yes (outputs exist) | A true frosted glow, inside hidden, room light exact | **No**: Suhayb found stop-glass reads as lit (26 Nov); it would cost a second render per job, compositing, re-tone storage |
| `BLOOM` image pipeline plugin | yes | Halo round bright pixels | No: ruled out by Plan 3's D2 (one global curve, no halo) |
| `<m>.holdout.enable`, `<m>.shadowcatcher.*` | yes | Alpha cut-outs, shadow catching for compositing | Not relevant |
| `path.hybridbackforward.*` (light tracing) | yes | Helps light reaching the room through translucent shades | Not needed (no physically frosted shell); research for Plan 5 lists its cost |
| `sky2` below the horizon | measured | LuxCore's sky stays at its sunset brightness (0.083 of the 45° sky) at every elevation below 0°: 0.0835 at 0°, 0.0824 at −6° | Plan 6 fades it on a twilight curve (design §6.5) |
| Glare plugin, a camera-only surface flag | **absent** | — | The gap Plan 4 hit; stop-glass works round it |

## LuxCore's sky by sun elevation (`lamps-lit/sky-by-elevation/sky2_elev.py`)

A white matte plane under `sky2` alone (turbidity 6, no sun), PATHCPU, 512 samples, Rec. 709 luminance relative to 45°:
90° not measured; 45° 1.000; 42.85° 0.987; 30° 0.860; 15° 0.605; 10° 0.483; 5° 0.318; 3.87° 0.271; 2° 0.179; 0.5° 0.103;
0° 0.0835; −1° 0.0833; −2° 0.0831; −4° 0.0827; −6° 0.0824. The renderer's sky picture is calibrated to `sky2` at 45°
(`sky.textureGain` 24281, contract §6) but keeps that gain at every elevation down to TH-11 (sin e > −0.075, about −4.3°), then
drops to `sky.textureNightFactor` 1e-4.

## Evidence

- `lamps-lit/stop-glass-report.md` and `lamps-lit/stop-glass/` (the spike's brief, worker and measuring scripts; run
  `%LOCALAPPDATA%\Sunroom\compare\plan6-stopglass-20261126-173947`, not in git).
- `lamps-lit/dusk-groups-report.md` and `lamps-lit/dusk-groups/` (run `%LOCALAPPDATA%\Sunroom\compare\plan6-dusk-groups-20261126-173417`).
- `lamps-lit/sky-by-elevation/sky2_elev.py`.
