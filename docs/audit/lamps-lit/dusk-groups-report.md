# Plan 6 design recon: how much of Example7's dusk wall light comes from the lamps

Measured on 26 Nov 2026 on the installed Windows renderer (0.6.0, LuxCore 2.10.1, RTX 3070 Ti). Nothing in the repo or in the
installed renderer was changed or committed. The package is the one the owner judged, `20261126-005636\example7-dusk\gpu`.

Run folder (WSL): `/mnt/c/Users/Suhayb/AppData/Local/Sunroom/compare/plan6-dusk-groups-20261126-173417/`
Run folder (Windows): `C:\Users\Suhayb\AppData\Local\Sunroom\compare\plan6-dusk-groups-20261126-173417\`

## Answer in four sentences

1. On the plain part of the lamp-lit right wall (crop `dk-lampwall`) the lamps give 5.6 % of the light (ceiling lights 4.4 %,
   point lamps 1.2 %), the sky 94.4 % and the sun 0.004 %; in the doorway opening the lamps give 5.8 %, in the whole crop 5.7 %,
   and in the whole frame without the window pixels 1.1 %.
2. The lamps are about 4.1 EV (a factor of 17 in radiance) below the sky on that wall, so they lift the wall by only 0.08 EV,
   which is 4 display codes of 255 (143.0 with them, 138.9 with sun and sky alone, on average over the plain wall).
3. The automatic exposure is set by an incident meter that reads 85.2 (grey-card units) at dusk, almost all of it sky; it chose
   -9.05 EV, which is 7.2 EV below the night case's -1.85 EV and only 1.4 EV above the day case's -10.44 EV; at that exposure the
   lamps alone show at display code 18 on the wall, which is nearly black.
4. So "the lamps are not lit" is what the numbers say: the wall is a sky-lit wall with a 5.6 % lamp contribution; for the lamps to
   show as a gradient the sky would have to fall by about 4 EV on that wall (or the lamps rise by that much), and then the
   exposure would follow.

## 1. The lights that are on in the package

`scene.sh3d_render.json` of `example7-dusk` (camera at x 0.862, y -6.310, z 1.640 m, looking along 0.670, 0.715, -0.198, 63 degrees
horizontal, 1024 x 768; the frame is metres, z up):

- Sun: enabled, elevation 3.87 degrees, azimuth 270.5 degrees (west), turbidity 6, tint 1.146 (local time 18:44, 28 Mar 2013, Paris).
- Sky: mode `texture`, sky picture image 46 at gain 24281, ground colour (0.026, 0.084, 0.015). The renderer draws it as the
  LuxCore `infinite` light `skytex`, plus the sun `sun`, plus the sky marker `skymark` (importance 0, 1e-4, group 1).
- 26 point lights `p0`..`p25`, 1171.9 W together (table below). The log says "lamps: 15 glowing covers, 6 bulbs, 26 sphere
  lights": the glow is camera-only emission on the lamp bodies and lights nothing.
- 5 ceiling lights `c0`..`c4` (spheres of radius 0.2 m, white 1.146, `visibleToCamera` false), 263.1 W together. The ceiling
  light is on in the dusk case.
- Mesh lights 0, area lights 0, calibration model `sunflow-parity-v1` (luminous efficacy 13.3 lm/W).

Every light in the package is on (no black colours, no zero powers). The wall of the crop is the plane y = -3.85 m (the median world
position of the wall pixels, from a POSITION film output; x from 5.0 to 8.6 m, z from 0.2 to 2.2 m); the doorway opens onto the
kitchen side, y > -3.85. "Side" below is relative to that plane and only means something for lamps with x between about 5 and 9 m.
"Distance" is to the point (7.61, -3.85, 0.71) of wall box B.

| light | id (first 8 hex) | x, y, z (m) | power W | colour (linear RGB) | radius m | side | in the picture at px | distance m |
|---|---|---|---|---|---|---|---|---|
| p0 | 8be5358f | 0.53, -6.14, 4.43 | 21.6 | 0.57, 0.49, 0.35 | 0.02 | camera | behind camera | 8.3 |
| p1 | d7be9514 | 5.14, -0.78, 3.28 | 29.4 | 0.37, 0.28, 0.15 | 0.035 | far | off-frame | 4.7 |
| p2 | be707f68 | 0.22, -0.78, 3.28 | 38.4 | 0.37, 0.28, 0.15 | 0.035 | far | off-frame | 8.4 |
| p3 | ad911459 | 0.22, -3.00, 3.28 | 38.4 | 0.37, 0.28, 0.15 | 0.035 | far | off-frame | 7.9 |
| p4 | e04a9496 | 7.40, -3.89, 4.46 | 60.0 | 0.37, 0.28, 0.15 | 0.035 | camera (upper level) | off-frame | 3.8 |
| p5 | c5933bed | 4.53, -6.41, 1.84 | 38.4 | 0.37, 0.28, 0.15 | 0.035 | camera | off-frame (right) | 4.2 |
| p6 | b44f9b45 | 8.08, -5.53, 1.93 | 38.4 | 0.28, 0.28, 0.28 | 0.0325 | camera | off-frame (right) | 2.1 |
| p7 | 93502df2 | 6.87, -2.08, 1.93 | 29.4 | 0.28, 0.28, 0.28 | 0.0325 | far | (691, 180) | 2.3 |
| p8 | e9e9adf2 | 12.68, -3.05, 1.93 | 60.0 | 0.28, 0.28, 0.28 | 0.0325 | far | off-frame | 5.3 |
| p9 | 53b8eeb7 | 9.43, -7.93, 1.91 | 60.0 | 0.28, 0.28, 0.28 | 0.025 | camera | off-frame | 4.6 |
| p10 | 68ea0eeb | 6.42, -0.59, 3.67 | 60.0 | 0.07, 0.06, 0.03 | 0.025 | far | off-frame | 4.6 |
| p11 | e0acb935 | 12.53, -6.08, 3.67 | 60.0 | 0.07, 0.06, 0.03 | 0.025 | camera | off-frame | 6.2 |
| p12 | 9a00d30f | 13.72, -2.99, 4.46 | 60.0 | 0.37, 0.28, 0.15 | 0.035 | far | off-frame | 7.2 |
| p13 | 7f3aab98 | 11.06, -0.41, 4.43 | 60.0 | 0.57, 0.49, 0.35 | 0.02 | far | off-frame | 6.1 |
| p14 | fbdfb3d0 | 10.68, -0.92, 4.51 | 60.0 | 0.28, 0.28, 0.28 | 0.025 | far | off-frame | 5.7 |
| p15 | fbdfb3d0 (source 1) | 10.68, -1.10, 4.51 | 60.0 | 0.28, 0.28, 0.28 | 0.025 | far | off-frame | 5.6 |
| p16 | 4af35c45 | 10.68, -1.61, 4.51 | 60.0 | 0.28, 0.28, 0.28 | 0.025 | far | off-frame | 5.4 |
| p17 | 4af35c45 (source 1) | 10.68, -1.79, 4.51 | 60.0 | 0.28, 0.28, 0.28 | 0.025 | far | off-frame | 5.3 |
| p18 | de90409c | 14.07, -2.61, 3.40 | 60.0 | 0.07, 0.06, 0.03 | 0.025 | far | off-frame | 7.1 |
| p19 | d5ec63f1 | 12.40, -2.59, 3.40 | 60.0 | 0.07, 0.06, 0.03 | 0.025 | far | (1001, 66) | 5.6 |
| p20 | 52ea4fb2 | 10.32, -5.06, 4.46 | 60.0 | 0.37, 0.28, 0.15 | 0.035 | camera | off-frame | 4.8 |
| p21 | f5639507 | 5.42, -1.97, 4.46 | 60.0 | 0.37, 0.28, 0.15 | 0.035 | far | off-frame | 4.7 |
| p22 | 8206ef4f | 5.83, 0.16, 1.91 | 23.1 | 0.28, 0.28, 0.28 | 0.025 | far | (427, 186) | 4.5 |
| p23 | 7b76f1bc | 8.18, -2.58, 1.77 | 4.1 | 0.57, 0.36, 0.10 | 0.125 | far | (821, 200) | 1.8 |
| p24 | 052e178d | 9.23, -1.90, 1.52 | 5.4 | 0.57, 0.36, 0.10 | 0.125 | far | (806, 226) | 2.7 |
| p25 | eb81e48a | 9.31, -0.63, 1.52 | 5.4 | 0.57, 0.36, 0.10 | 0.125 | far | (707, 225) | 3.7 |
| c0 | room 823214c1 | 7.45, -1.99, 2.25 | 36.0 | 1.15, 1.15, 1.15 | 0.2 | far | (722, 145) | 2.4 |
| c1 | room aae97a70 | 9.04, -3.69, 2.25 | 13.1 | 1.15, 1.15, 1.15 | 0.2 | far (16 cm past the plane) | (994, 143) | 2.1 |
| c2 | room f6d70e70 | 12.51, -3.39, 2.25 | 60.0 | 1.15, 1.15, 1.15 | 0.2 | far | off-frame | 5.2 |
| c3 | room 1bfac4e3 | 4.87, -5.68, 2.25 | 50.0 | 1.15, 1.15, 1.15 | 0.2 | camera | off-frame (right) | 3.6 |
| c4 | room 6641f817 | 7.81, -3.88, 5.08 | 104.0 | 1.15, 1.15, 1.15 | 0.2 | camera (upper level) | off-frame | 4.4 |

(The full object ids are in the JSON; p14/p15 and p16/p17 are two sources of one object each.)

Lamps near the right wall and the doorway: on the camera side, p6 (38 W, 2.1 m from the wall, to the right of the frame) and c3
(50 W, 3.6 m, also to the right of the frame) light the wall at a slant and the camera cannot see them; on the far side, seen
through or at the top of the doorway, are p23 and p24 (4 to 5 W orange bulbs of 12.5 cm radius, 1.8 and 2.7 m), c0 (36 W), c1
(13 W) and p7 (29 W). No lamp body is seen inside the crop (the glow group has no pixel in it); the glow's 125 pixels are at the top edge
of the frame (x 418 to 437, y 0 to 7).

## 2. Method

Preset and size as in the comparison run: 1024 x 768, `--preset standard`, with `--measure` (log: PATHOCL on the RTX 3070 Ti with
OptiX, 64 samples per pixel halt, path depth 12, firefly clamp 90000, OIDN with sharpness 0; the day clamp and the 64-sample halt
because the sun is on). The renderer reports 72 samples at its halt, as its polling allows.

A worker script, `dusk_groups_worker.py` in the run folder, imports the installed `sunroom_render`, patches it at runtime only,
and runs one `RenderJob` (the technique of `clean_check.py`'s `work()`). It wraps the loader functions so that each light family
gets a LuxCore light group, and adds film outputs and image pipelines through the `_settings` wrapper:

| group | what | lights in it |
|---|---|---|
| 0 | sky | `skytex` |
| 1 | sky marker | `skymark` (unchanged, 1e-4 radiance) |
| 2 | point lamps | `p0`..`p25` |
| 3 | ceiling lights | `c0`..`c4` (the spheres) |
| 4 | mesh and area lights | none in this package |
| 5 | the lamps' camera-only glow | 27 emissive materials `g<prim>` and `b<k>` |
| 6 | sun | `sun` |
| 7 | unlit materials' 1e-4 emission | none in this package |

The finished scene's `ToProperties()` was dumped to `dusk/groups-map.json`: every light and every emitting material with its group.
Nothing emits in group 0 except the sky (no emitting material has the default id 0). Each group has a `RADIANCE_GROUP` film output,
numbered after the renderer's own (8 and up; the renderer's output 7 for group 1 is untouched), and a read of each after the job's
own `_write_final`. Because the OIDN pass of the final image runs on the sum, I also added one extra OIDN image pipeline per group
(`radiancescales` switching the other groups off, indices 2 to 6, after the renderer's PREVIEW 0 and LINEAR 1), which cost 4.9 s
after the render. Those denoised group images are for looking at; the shares are measured on the raw group outputs.

Checks that the split is right:

- The groups add up to the film's RGB output: max relative difference 1.7e-07 (max absolute 1.2e-3 at pixels of thousands), mean
  Y 541.8983 against 541.8983. The same for the replicate (1.7e-07) and the lamps-only render (1.1e-07). This is float rounding.
- The film's RGB (541.90 mean Y) agrees with the comparison run's `final.npz` (542.23) to 0.06 %, and the job's tone came out at
  -9.0522 EV against -9.0532 EV there, so the groups did not change the render.
- The groups are where they should be (`images/groups-contact-sheet.png`): sky light through the windows, point lamps and ceiling
  lights lighting the walls and ceiling, the sun lighting the garden (a warm patch) and almost nothing indoors.
- A second render of the same package with the sky and sun taken out (`dusk-lamps-only`, 70 samples) gives the same lamp groups as
  the main render: in the crop, point lamps 1.763 against 1.762 and ceiling lights 6.322 against 6.324 (mean Y); whole frame
  without windows 0.786 against 0.787 and 1.927 against 1.924. This shows the lamps' light does not depend on whether the sky is
  there (the groups are additive) and that the family attribution is right.
- A seed replicate (`dusk-seed2`, `renderengine.seed` 2): plain wall lamp share 5.48 % against 5.58 %, crop 5.68 % against 5.74 %,
  so the noise in the shares is about 0.1 percentage point.
- The 26 point lamps alone (group 2 of the sky-off render) toned at the night case's exposure look like the night case's own
  render (`images/crops-night-vs-pointlamps.png`; plain wall display code 175 against 164), so these are the night case's lamps.

Regions (pixels of the 1024 x 768 frame, x0-x1 by y0-y1, picked from the image with a grid):

- crop `dk-lampwall`: 760-1020 by 100-400 (78,000 px), everything in it.
- plain wall: A door-to-picture 885-908 by 150-380, B below the picture 885-980 by 285-390, C right of the picture 960-995 by
  150-280, D left of the doorway 765-795 by 110-380 (25,730 px together); the door frames, the picture frame (905-960 by 135-275)
  and the doorway are outside them.
- doorway opening: 822-848 by 165-380 (5,590 px), the kitchen seen through it.
- whole frame: either all 786,432 px, or the 747,835 px with `sky_mask` below 0.5 (the window pixels where the camera sees the sky
  picture left out, the exclusion the renderer's own meter and `light_loss` use).

Y is Rec. 709 luminance of the linear radiance, averaged over the region, in LuxCore's radiance units (the units of
`final.npz`). A share is a group's mean Y over the sum of the groups' mean Y.

## 3. Shares of the light

Main render (`dusk`); the last two columns are checks, not extra answers.

| region | total mean Y | sky % | sun % | point lamps % | ceiling lights % | all lamps % | seed 2: lamps % | low-noise lamps % (lamps-only render over its own lamps plus the main sky and sun) |
|---|---|---|---|---|---|---|---|---|
| crop dk-lampwall | 140.8 | 94.25 | 0.005 | 1.25 | 4.49 | 5.74 | 5.68 | 5.74 |
| plain wall (A+B+C+D) | 173.4 | 94.41 | 0.004 | 1.16 | 4.43 | 5.58 | 5.48 | 5.70 |
| A door to picture | 181.8 | 95.55 | 0.003 | 0.87 | 3.57 | 4.45 | 4.61 | 4.68 |
| B below picture | 135.0 | 95.09 | 0.003 | 1.30 | 3.60 | 4.90 | 4.84 | 4.99 |
| C right of picture | 107.0 | 93.51 | 0.003 | 2.22 | 4.26 | 6.48 | 5.91 | 5.94 |
| D left of doorway | 253.1 | 93.85 | 0.005 | 0.94 | 5.20 | 6.14 | 5.99 | 6.37 |
| doorway opening | 96.1 | 94.18 | 0.015 | 2.01 | 3.79 | 5.81 | 5.62 | 5.81 |
| whole frame, window pixels left out | 256.9 | 98.93 | 0.010 | 0.31 | 0.75 | 1.06 | 1.06 | 1.06 |
| whole frame, all pixels | 541.9 | 99.52 | 0.005 | 0.14 | 0.34 | 0.48 | 0.48 | 0.48 |

The camera-only glow (group 5) is 0.000 % in the crop and the wall, 0.005 % of the frame without windows. The sky marker is 6e-6 % of
anything. "All lamps" is point lamps plus ceiling lights plus glow.

On the plain wall the sun and sky give mean Y 163.7 and the lamps 9.68: a ratio of 16.9, 4.08 EV. On that wall the sky's light
falls off from left to right (mean Y D 237, A 174, B 128, C 100 in the sky group, D over C 2.4) and the lamps' declines in
much the same way (D 15.5, A 8.1, B 6.6, C 6.9, D over C 2.2), so the lamps add no gradient of their own that the sky does
not already have.

Whole-frame numbers are dominated by the sky seen through the windows (group 0 reaches 10,800), which is why the frame including
windows says 99.5 % sky.

## 4. Exposure

From the `tone_record` of each job's `final.npz` (all `auto` tonemap, PBR Neutral curve, key 0.18, adaptation a = 0.816,
reference luminance 159.71, white-balance degree 0.85, incident meter):

| job | incident meter L (grey-card units) | auto EV | exposure scale 2^EV | white point W (R, G, B) |
|---|---|---|---|---|
| example7 (day), comparison run | 276.65 | -10.440 | 0.000720 | 1.218, 0.964, 0.717 |
| example7-dusk, comparison run (what the owner saw) | 85.18 | -9.053 | 0.001882 | 0.876, 1.014, 1.223 |
| example7-dusk, this study, main render | 85.11 | -9.052 | 0.001884 | 0.876, 1.014, 1.224 |
| example7-night, comparison run | 0.1879 | -1.853 | 0.2769 | 1.184, 0.980, 0.655 |
| dusk with the sky and sun taken out (lamps only), this study | 0.7051 | -3.409 | 0.0941 | 1.071, 0.992, 0.871 |

The formula is `auto_EV = log2(key) - a log2(L) - (1 - a) log2(L_ref)`, so an EV change of the exposure is 0.816 times the EV
change of the meter reading. Dusk against night: the meter reads 453 times more (8.82 EV), the exposure is 7.20 EV lower
(a factor of 147). Dusk against day: the meter reads 0.31 of day's (-1.70 EV) and the exposure is 1.39 EV higher. So dusk is
treated as a slightly dim day, not as a night: the exposure moves only 1.4 EV from the day's while the night's moves 8.6 EV.

What the lamps are in that reading: the lamps alone (sky and sun out) read 0.705 on the same meter, 0.83 % of the dusk's 85.1
(6.9 EV below it), while on the wall they are 5.6 % (4.1 EV below): the meter averages over lit surfaces nearer the windows too.
Exposed on their own the same lamps would get -3.41 EV, 5.64 EV higher than the dusk exposure.

In display terms, on the plain wall at the final's exposure and tone: the final is at mean display code 143.0 (luma of the 8-bit
sRGB values), sun and sky alone 138.9, lamps alone 18.0; in the crop 125.0, 121.1 and 15.8. The lamps' effect on the final is
therefore +4 codes, a lift of 0.08 EV. To show the lamps alone on that wall at the code the final has (about 143) the exposure
would have to rise by about 4.2 EV (measured: code 130 at +4 EV, 156 at +4.5 EV), and the sky-lit part, 17 times brighter than
the lamps' light on that wall, would then be far past white.

One caution on the night comparison: the `example7-night` package of this run has no ceiling lights (its `lights.ceiling` is
empty; sum of point lamps 1171.9 W, as in dusk), while `example7-dusk` has the five (263.1 W more). That is why the dusk's lamps
alone read 0.705 against the night's 0.188 (3.75 times): the ceiling lights give 2.4 times the point lamps' light on the frame.
The night's -1.85 EV applied to the dusk's lamps (point plus ceiling) overexposes them (wall code 240).

For context only, the references' plain wall (same boxes, mean display code): SunFlow 229, YafaRay 226 (the box left of the doorway
is at 0.999 linear in both, clipped), GPU final 141 (141.5 over the four boxes; 143.0 pixel-weighted). The comparison run's
fixed-exposure GPU image, matched to SunFlow's mean at -11.56 EV, has the wall at code 66. I did not try to explain the references.

## 5. Images (PNG, in `images/` of the run folder)

All toned with the renderer's own `tone.display` and `tunables.json` (the installed copy, identical to the repo's). The re-tone of
the main job's `final.npz` reproduces its `final.png` with a maximum code difference of 0 (checked), so the tone is the real one.
For a group image the radiance is the denoised group (the extra OIDN pipelines) with the final's own white point and incident
meter reading, so its exposure is the final's exactly (2^-9.052) and its curve is PBR Neutral then sRGB with the same dither.

- `lamps-at-dusk-exposure.png` and `-crop.png`: point lamps + ceiling lights + glow, at the final's exposure and white balance; no
  sky picture is put in the windows (they are black). Nearly black, with the kitchen's lamp glow in the doorway.
- `skysun-at-dusk-exposure.png` and `-crop.png`: sky + sun at the final's exposure, with the final's sky picture composited into the
  windows as in the final.
- `groups-summed-at-dusk-exposure.png`: the five denoised groups added and toned with the final's layers: it differs from the
  job's `final.png` by 0.16 codes on average (the group pipelines are separate OIDN runs on the parts, not on the sum, so the
  point lamps' denoised mean is 18 % below its raw mean: 0.617 against 0.756 in frame mean Y; the sky's is +0.04 %).
- `crops-final-skysun-lamps.png` (and `-2x.png`): the three crops at full size (260 x 300) side by side: final, sun and sky only,
  lamps only, all at the dusk exposure.
- `crops-lamps-only-render.png`: the final, then the lamps-only render (sky and sun out, same package) toned at the night case's
  exposure and white point (wall code 240, near white, because dusk has the ceiling lights), then toned at its own automatic
  exposure (wall code 216), then SunFlow's and YafaRay's dusk crops.
- `crops-night-vs-pointlamps.png`: the night case's own render, and the 26 point lamps alone from the sky-off render at the night
  exposure, to show the two agree.
- Full frames of each of these, `final-crop.png`, and `groups-contact-sheet.png` (each group alone, scaled to its own 99.5th
  percentile, a check of where each group sits, not toned like the final).

This is the optional step 6: the lamps-only render took 12.0 s of rendering (70 samples) and the same two toning choices are in the
images. The honest reading of `crops-lamps-only-render.png`: lit by the lamps alone, the doorway and wall show warm light with a
soft falloff, a "lamp-lit wall" look; at the dusk exposure the same light is at about code 18 on the wall, close to black.

## 6. Render times

| render | samples | load | start | first sample | render | OIDN of final | extra (groups, 5 more OIDN runs) | VRAM peak | wall clock incl. Python start |
|---|---|---|---|---|---|---|---|---|---|
| main (`dusk`) | 72 | 6.8 s | 1.9 s | 5.2 s | 12.9 s | 1.7 s | 4.9 s | 3060 MB | 29.1 s |
| lamps only (`dusk-lamps-only`) | 70 | 6.4 s | 1.5 s | 3.2 s | 12.0 s | 1.5 s | 3.9 s | 3016 MB | 25.4 s |
| seed 2 (`dusk-seed2`) | 71 | 6.4 s | 1.6 s | 4.9 s | 12.5 s | 1.6 s | 5.2 s | 3148 MB | 27.3 s |

The comparison run's own job took 11.75 s of rendering. Every render ran under the shared GPU lock
(`flock .../scratchpad/gpu.lock`). The three renders took 82 s of wall clock together.

## 7. Surprising or worth knowing

- The lamps are not close to zero (5.6 %), and not close to half either. At the exposure the renderer picks the lamps contribute
  4 display codes.
- The ceiling lights (5 spheres, 263 W) light this wall 3.8 times more than the 26 point lamps (1172 W): the lamps the owner
  would call "lamps" are the minor part; the wall at the doorway is lit mostly by the ceiling lights of this scene.
- The sun does nothing indoors at dusk (0.004 % on the wall): its warm patch is in the garden.
- The dusk package's sky is the day's sky. Its `lux/sky.png` is byte-identical to the day package's and the night package's
  (the same MD5, b52c217f...), at the same gain 24281 (the night's is that times 1e-4); only the sun differs (3.87 degrees
  elevation at 18:44 against the sun of noon, and the ceiling lights on). So the sky lights the dusk room at full day strength
  (the meter reads 85 at dusk against 277 by day, 1.7 EV less; with the sky identical that difference can only be the day's direct sun and its bounce), which is why the sky is 94 %
  of the wall's light and the exposure stays near the day's. Whether the gain should follow the time of day is a design question
  this measurement raises and does not answer.
- The night case has no ceiling lights in this run, the dusk case has; comparing their exposures compares different lamp sets.
- OIDN on the sum keeps the total but denoising the sparse point-lamp group alone removes 18 % of its energy; the final image's
  lamp share after denoising is therefore not measurable from the final alone, and the shares here are from the raw film.
- The noise on the shares is about 0.1 percentage point (replicate between two seeds). The standard error of a region's lamp mean
  from its pixel spread (which includes the picture's own structure, so it is generous) is 3 to 5 % of the point-lamp mean and
  0.6 to 2.7 % of the ceiling-light mean.
- No repo file, config or installed renderer file was changed; the only files written are in the run folder (worker script,
  three job folders with their images, `groups.npz`, `groups-map.json`, `images/`). I deleted the extra `scene.glb` copies in the
  two secondary job folders to save 360 MB; `dusk/` still holds the package and its glb. The run folder is 747 MB; delete it when
  the discussion is done.
- Scripts used for the analysis are in the scratchpad (`an1.py` to `an8.py`); the numbers in this report are from them.

## Reproduce

```
flock gpu.lock <Windows python>\python.exe -X utf8 dusk_groups_worker.py <package>\scene.sh3d_render.json x [sky-off] [seed]
```
run from `/mnt/c`, with `<Windows python>` = `%LOCALAPPDATA%\Sunroom\renderer\python`. It writes `final.*`, `measure.npz`,
`groups.npz` (`rgb_raw`, `g<k>` raw groups, `d<k>` denoised groups, `position`), `groups-map.json` and `renderer.log` beside the package.
