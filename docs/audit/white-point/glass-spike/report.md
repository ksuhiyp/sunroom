# Glass-mask spike (P2-9, white point plan Task 1, BL-157), 8 Dec 2026

How LuxCore can mark the pixels seen through window glass, so the white point leaves them out. Script: `spike.py` in
this folder (`scene` and `pendant`). Run folder: `%LOCALAPPDATA%\Sunroom\compare\glass-spike-20261208-232551\` (GPU:
`scene-gpu-box.json`, `scene-gpu-inward.json`, `spp64\`, `pendant-b-gpu.json` and `pendant-b-gpu\`; CPU: `cpu\`).
LuxCore 2.10.1, RTX 3070 Ti with OptiX (the installed renderer 0.9.0's Python 3.13.17), and WSL's `render-core/.venv` on the
CPU.

## The scene

A 6 × 6 × 3 m room, camera inside looking at a 3 × 2.2 m window (clear `archglass`, kt 0.82, as `materials.material_props`
draws an untextured glTF glass) over a sunlit lawn of Tiny Flat's grass mean (linear 0.078, 0.135, 0.011), sun and `sky2`;
an unlit panel (`UNLIT_ID` 4242, the engine's unlit film outputs), a stop-glass pane (`STOP_GLASS_ID` 4243, its
OBJECT_ID_MASK), a mirror and a warm lamp. The window pane is two faces 1 cm apart with outward normals, as an exported thin
box (`--pane box`); `single` (front face only) and `inward` (both faces turned round) were tried too. The truth (which
pixels are glass, stop-glass, mirror, unlit) is a 4-sample render with that one object opaque and read alone by an
OBJECT_ID_MASK; edge pixels (truth between 0.01 and 0.99) are left out of both sides. 256 × 192.

## Results (the glass mask over the glass's pixels / over the rest)

| Option | GPU 16 spp | GPU 64 spp | CPU 16 spp | CPU 64 spp |
| --- | --- | --- | --- | --- |
| (a) 2nd OBJECT_ID_MASK 4244 beside the stop-glass's | **refused**: “PathOCL supports only 1 OBJECT_ID_MASK” | refused | 0.246 / 0.0001 | 0.247 / 0.0001 |
| (a0) OBJECT_ID_MASK 4244, no stop-glass mask | 0.226 / 0.00001 | 0.248 / 0.00001 | 0.246 / 0.0001 | 0.247 / 0.0001 |
| (b) MATERIAL_ID (UINT), glass material id 4244 | 0.885 / 0.0001 | **1.000 / 0.0018** | 0.828 / 0.0011 | **0.994 / 0.0040** |
| (b2) OBJECT_ID (UINT), glass object id 4244 | 0.885 / 0.0001 | 1.000 / 0.0017 | 0.830 / 0.0011 | 0.992 / 0.0040 |
| (c) glass under STOP_GLASS_ID, the one OBJECT_ID_MASK | 0.226 / 0.0001 | 0.248 / 0.0001 | 0.246 / 0.0002 | 0.247 / 0.0003 |

With every option the stop-glass mask still read 0.998 on its pane and the unlit mask 0.995 (CPU) to 0.9999 (GPU) on the
panel: none disturbs the existing layers. `inward` panes: (b) 0.9996 at 16 spp on the GPU, 0.997 on the CPU; the masks
(a0, c) 0.22 to 0.25 whatever the faces.

**Why the masks read a quarter.** `archglass` is pass-through: a camera ray crosses it without a path vertex part of the
time (`ArchGlassMaterial_GetPassThroughTransparency`), and OBJECT_ID_MASK counts only the samples whose first vertex is
the object. About a quarter stop on the glass, whatever the sample count, so a mask cannot give the glass's coverage
without dividing by a share that belongs to LuxCore's material code and would differ for `glass` (a volume, not
pass-through). The UINT id outputs behave as if they kept, per pixel, the id of the nearest hit over the pixel's samples (LuxCore writes
them with the depth; inferred from the readings, not from its source): a pixel is glass as soon as one of its samples stopped on the glass, so the reading rises with the
samples (CPU, (b): 0.58 at 4 spp, 0.83 at 16, 0.994 at 64) and an edge pixel any sample of which met the glass reads as
glass. The few pixels outside (0.2 % to 0.4 %) are such edge neighbours.

## D1: (b), MATERIAL_ID with one glass material id

The first option the GPU accepts that reads at least 0.95 on the glass and at most 0.05 elsewhere on both devices is (b):
1.000 / 0.0018 on the GPU and 0.994 / 0.004 on the CPU at 64 spp, Standard's sample count (High: 128). (a) is refused on
PATHOCL; (a0) and (c) read a quarter (above). (b2) reads the same as (b); (b) is chosen because the id goes on the
material, where `materials.material_props` already decides what is glass (`drawn_as_glass`), with no loop over objects.

- Film: `film.outputs.<n>.type` `MATERIAL_ID`, its `filename` a **non-HDR** file name (`.png`: LuxCore refuses `.exr`,
  “Material ID image can be saved only in non HDR formats”); read with `film.GetOutputUInt(FilmOutputType.MATERIAL_ID,
  buffer)` into a (height, width) `uint32` buffer, rows bottom-up like the others.
- Material: `scene.materials.<name>.id` = a new `GLASS_ID` 4244 on every material drawn as glass. The mask is
  `ids == GLASS_ID`, a 0/1 layer; `whitePoint.covered` (0.5) applies to it as to the sky and unlit coverage.
- **Limit:** at Draft (16 spp) the mask covers 0.83 (CPU) to 0.89 (GPU) of the glass's pixels, so a Draft image keeps
  about a tenth of the glass in the white point; previews early in a render likewise. Standard and High read 0.99 to 1.
  Reported, not fixed here (Task 7 measures Draft against High).
- (c) would have changed `sky_layers.stop_glass_mark` (the mask would no longer tell stop-glass from window glass); not
  chosen, so nothing there changes.

## D2: the mask covers where ALBEDO blends (the pendant)

Example7's pendant view by day (`settings-20261206-211743\packages\example7-pendant-day`, Standard, 64 spp, on the GPU,
with the stop-glass mask in the film too: the job's own outputs plus MATERIAL_ID; 122 glass objects; rendered in 20 s):

- the 8 Dec green pixels (DIRECT/ALBEDO's green chromaticity above 0.40): 27,955; **96.4 %** of them have the glass mask
  at ≥ 0.5. The glass covers 15.4 % of the frame; 22 % of its pixels are green.
- W_d (`white_point.light_mask` and `estimate_white`, as the renderer measures): 5,497 K, Duv **+0.0098** with every
  pixel (8 Dec: 5,523 K, +0.0099); with the glass left out 6,212 K, Duv **+0.0063** (8 Dec, the door left out by hand:
  +0.0057). W_t: 5,581 K, +0.0020 with the glass; 5,358 K, +0.0012 without.

So the mask's “first hit” is where ALBEDO blends: the glass that spoils W_d is the glass the mask finds.

## D3: a mirror does not blend

In the spike scene a mirror pixel's ALBEDO is the reflected wall's albedo times the mirror's `kr` (0.72 = 0.9 × 0.8: ALBEDO
follows the specular bounce), and DIRECT_DIFFUSE there is about 0 (mean 0.009, 0.006, 0.004 against the wall's light of
hundreds): a mirror carries no direct light, so it is not lit for W_d and adds nothing to it. The few mirror pixels that
do have direct light (7 of 977, edges) read Duv +0.0019, the room's light. Mirrors are not masked.

## What the plan's later tasks take from this

Task 4 builds (b): `materials.GLASS_ID` 4244 set on every `drawn_as_glass` material (a `code:` ledger record), a
MATERIAL_ID film output when the scene has glass (`SceneStats`), read as `ids == GLASS_ID`. Task 7's Draft-against-High
run reports what the Draft limit does to W.
