# Look rules

This is the rulebook for judging how a GPU Photo render looks. The reference is the human eye (decision D1, 22 Nov
2026): a render passes when it looks like what you would see standing in the room, shown as a good photograph, with
one exposure and one tone curve for the whole picture (D2). Each rule says what you should see, what you should not
see and why, then the numbers where there are any. The rules come from industry practice
(`docs/audit/2026-11-22-industry-look-rules.md`), adapted to this project; every change is listed at the end.

## How to judge a render

### Viewing conditions (every verdict needs these)

1. **Night light off.** Windows Settings → System → Display → Night light: Off. It warms the whole screen, so every
   render would look too yellow.
2. **HDR off.** Windows Settings → System → Display → Use HDR: Off. In HDR mode Windows shows ordinary pictures
   washed out or with shifted colours.
3. **The monitor in its sRGB mode.** Use the buttons on the monitor itself: its menu → picture (or colour) mode →
   sRGB. If there is no sRGB mode, pick Standard and say so with your verdicts. A wide-colour mode makes every colour
   look more saturated than it is.
4. **Pages in Edge or Chrome, at 100 % zoom** (Ctrl+0). Both browsers manage colour, so they show the pictures as
   they were written.

Also: a moderately lit room with no sun on the screen, and a few seconds on each crop before you decide.

### The order a photographer looks in

1. **Overall exposure.** Is the picture as bright as the room would look? A day room bright and airy, a night room
   darker with pools of light. (EX1, TM5, TM6)
2. **White balance.** Are daylit white walls white, lamp-lit ones warmer, with no cast over everything? (CW1, CW2, CW4)
3. **Colour of known objects.** Does white paint look white, wood like wood, brick like brick, a plant green? Do
   colours keep their hue in bright light? (CW7, CW8, TM4, MT1)
4. **Highlights and windows.** Do bright things fade smoothly to white? Does the window show the view, brighter than
   the room, with clean frames? (TM3, EX2, MT7)
5. **Shadows and contact.** Do objects sit on the floor? Are shadows as sharp or soft as their light, and never
   black? (LT1, LT4, LT7)
6. **Materials.** Does each surface look like what it is: matt, shiny, glass, metal, fabric? (MT1–MT11)
7. **Noise.** At full size, are walls smooth, with no dots, blotches or steps? (IQ1–IQ8)

### Reading a rule

- **You should see / You should not see:** what a pass and a fail look like.
- **Why:** the physics or the practice behind it.
- **Numbers:** figures from the research or from this project. Plain language comes first: you can judge without them.
- **Owner:** the part of the renderer responsible. TONE: white balance, exposure and the tone curve. MATERIAL: how
  surfaces and lamps are described. SAMPLING: noise and the denoiser. SCENE: geometry, placement, leaks. A rule with
  two owners names which part is whose. A fail is fixed in a plan's fix round only when that plan's settings reach it
  (Plan 4: the lamps' glow and the white balance); other fails are recorded with their crop for later plans.
- **Check:** AUTO and the name of the script check that measures it (a figure of `compare.py --summary`, or a unit
  test), EYE where your verdict decides it. Many rules have both.
- **Source:** the research's source keys; their links are in `docs/audit/2026-11-22-industry-look-rules.md`
  ("Sources").
- Marks kept from the research: "(suggested)" is a limit the research proposed, not an industry standard;
  "(unverified)" was not confirmed from a source the research could read; "(calc)" was worked out from a cited formula.

### Words used

- **Stop:** a doubling or halving of light. +1 stop is twice as bright; 3 stops is 8 times.
- **Code:** a value from 0 to 255 in an 8-bit picture (0 black, 255 full white).
- **Linear (lin):** a value proportional to the amount of light; 0.18 is middle grey (an 18 % grey card).
- **Albedo:** how much light a surface reflects, from 0 to 1 (white paint about 0.8, dark wood about 0.1).
- **Hue and chroma:** hue is which colour (red, orange, yellow…); chroma is how colourful it is, apart from how bright.
- **Kelvin (K):** the colour of a light. Low numbers are warm (a candle 1850 K, a household bulb 2700 K), 6500 K is
  neutral daylight, higher is bluer.
- **White balance:** shifting the whole picture's colours so that a white surface under the scene's light looks white,
  or nearly.
- **Tone curve:** the step that turns the render's unlimited light values into the screen's 0–255. PBR Neutral is the
  curve GPU Photo uses since 23 Nov (AgX was the other candidate); "filmic" is the one GPU Photo 0.3.0 used.
- **Key:** the grey the exposure aims for: 0.18, middle grey.

### What the tone stage does now (Plan 4)

1. **White balance from the scene's own light** (D4): it measures the colour of the light the sun, sky and lamps send
   straight onto the visible surfaces, never the surfaces' colours. By day (renderer 0.10.0) it is balanced to all the
   light on the visible surfaces, direct and bounced round the room, as a camera's auto white balance or the eye
   adapts to a room: walls lit by bounced skylight look white, and a strongly coloured room's own bounce is balanced
   partly away (Suhayb's blind picks, 9 Dec 2026; until then only a bounce toward the sky's colour counted, at most
   Δuv 0.010). What is seen through window glass is left out. At night only the direct light counts. It adapts 85 % of the way (D = 0.85, the eye's figure);
   the other 15 % of the light's tint is kept on purpose. Lamps keep the colour their author picked: no Kelvin value,
   no warm default.
2. **Exposure by an incident meter** (D6): it measures the light falling on the surfaces, like a hand-held meter or a
   grey card, with key 0.18. So white paint reads light and dark wood reads dark. Glowing lamps are left out of this
   reading and the white balance's, so a lamp that glows moves neither.
3. **The PBR Neutral curve** (Suhayb's pick in the curve round, 23 Nov): colours between dark and bright come out as
   they are; only bright ones fade toward white (TM3). 18 % grey becomes code 105. The picture is encoded for the
   screen once, after the curve (TM7).
4. **The sky picture through windows** is put back at its own colours, as a backdrop (D5, EX2).
5. **A dither**, a faint fixed noise added before rounding to 8 bits, against banding.

## Comparison only

SunFlow (Sweet Home 3D's own photo renderer) and YafaRay (the other renderer bundled with it) are shown on every
comparison page next to the GPU images. They are for comparison only: **a difference from them is never a fault by
itself.** The rules decide. If the GPU image passes a rule and SunFlow looks different, the GPU image is right.

- YafaRay shares SunFlow's sun model (`homeLightColor × √sunColour`, turbidity 6) and renders direct light plus
  ambient occlusion with no indirect (bounced) light. So when SunFlow and YafaRay agree on a light colour, that is one
  data point, not two.
- Neither shows bounced colour: SunFlow's daylight bounce is a white ambient-occlusion shortcut and it has no bounced
  light at night; YafaRay has none at all. Faint colour bleeding in the GPU image (LT5) is not wrong because they
  lack it.
- SunFlow uses SH3D's plain colours raw, not converted to linear light, so its mid-greys and pastels look paler than
  such paint really is (MT1).
- The other columns: **GPU new** is what this plan ships. **GPU before** is the last image you judged: the previous
  run's render, toned with today's curve (PBR Neutral) so that only the render differs; for a lamp case with no render in the previous
  run, the same render with the lamps not glowing. **AgX** (on CW7, CW8, TM3, EX2) is the other candidate curve, the
  one that does not ship. **GPU new at D = 0** (on CW5) is GPU new without white balance, showing the light's own
  colour. **GPU today**, GPU Photo 0.3.0's look (filmic curve, the old averaging meter, no white balance) re-toned from
  the same render, is on the teaching page only. The page toggle "matched to SunFlow's brightness" is for comparison
  only too.

## A. Colour and white balance

### CW1 One white balance for the whole frame; warm lamps stay warm
- **You should see:** by day, white walls look white or nearly so (a faint trace of the daylight's tint is kept on purpose), also where the sun does not reach them and only skylight bounced round the room lights them, at a low sun and at dusk too; patches lit by a warm lamp look visibly warmer, cream to amber; the window shows the sky picture at its own colours, usually bluer than the room.
- **You should not see:** one orange or blue cast over the whole picture; white walls in bounced light turned bluish (Example7 at a low sun and at dusk failed this on 23 Nov); lamp-lit walls turned grey-white while the daylit parts go blue; a green or magenta tint that follows the colour of the walls or floor.
- **Why:** a photograph has one white balance, and the eye keeps lamps warm because it adapts only part of the way (CW2). TONE's part: one white balance, adapting 85 % of the way. By day it is taken from all the light on the visible surfaces, the light the sun and sky send straight onto them and the light bounced round the room, as the eye adapts to the room it stands in; what is seen through window glass (the garden, the street) is left out. Skylight bounced round a room is bluer than the sun, and the eye sees a wall lit by it as white. A strongly coloured room (a green, red or blue one) moves the balance toward its own colour, so part of its tint is balanced away, as in a photograph with auto white balance; Suhayb preferred this in blind pairs (9 Dec 2026), so a coloured room looking a little less coloured than 0.9.0's is not a fail. At night (no sky) only the direct light counts (decided with Suhayb, 24 Nov). MATERIAL's part: the lamps' own colour. SH3D has no colour-temperature (Kelvin) field, and a lamp keeps the colour the home's author picked, white unless one was chosen, with no warm default (decided with Suhayb, 24 Nov); so most lamps render white. Some homes do have coloured lamps: Example7's are warm.
- **Numbers:** D = 0.85, so a daylit neutral surface keeps 15 % of the light's tint by design; `cw1` passes when it keeps at most 25 % of the tint it has without white balance (15 % plus a slack of 10 %, `checks.neutralChromaSlack`), measured on white and grey surfaces under all their light, direct and bounced (the light the white balance is now taken from, so by day `cw1` mostly measures how far D = 0.85 leaves the tint, and is reported but not evidence of the balance); `wallB`: Example7's white wall (the box x 380–560, y 10–150) by day, at a low sun and at dusk has CIELAB b* of at least −8 (below 0 is bluish; [TH-51] proposed, `checks.wallBoxBStarMin`; −7, −10 and −13 on 23 Nov; −4.7, −2.6 and −6.5 replayed with the bounce on 24 Nov). The research suggested a daylit neutral patch at CIELAB chroma ≤ ~10 (suggested) and a night balance of about 3000–3500 K (unverified); sRGB white is D65, 6500 K.
- **Owner:** TONE+MATERIAL
- **Check:** AUTO `cw1`, `wallB` / EYE
- **Source:** [HDRSOFT] [DPS-MIX] [CT]; this project: decision D4 and Suhayb's decisions of 24 Nov

### CW2 The eye adapts only part of the way
- **You should see:** a white wall under a warm lamp looks creamy-warm, neither orange (what a camera set for daylight shows) nor perfectly white (Example7's warm lamps show it; most homes' lamps are white today, see CW3); by day a trace of the sun's warmth remains, more with a low sun.
- **You should not see:** either extreme: a wall under a warm lamp turned orange, or turned pure white as if the lamp had no colour; a low evening sun made as neutral as midday.
- **Why:** the eye re-tunes its colour sense to the light around it, but not completely; colour science calls the share it re-tunes the degree of adaptation D, from 0 (none) to 1 (full). The tone stage uses D = 0.85.
- **Numbers:** D = F·(1 − (1/3.6)·e^(−(L_A + 42)/92)), with F = 1.0 for an average surround and L_A the adapting luminance in cd/m² (about a fifth of a white wall's) [CAM16-SRC]; rooms give D of roughly 0.75–0.85 (calc); practical D is 0.65–1.0 [CAM02]; this project: `tone.whiteBalanceDegree` 0.85.
- **Owner:** TONE
- **Check:** EYE
- **Source:** [CAM02] [CAM16-SRC] [CAT-DS]

### CW3 Lamp colours: what each Kelvin value should look like
- **You should see:** each lamp's light has the colour its author picked; a lamp picked warm looks like its kind of bulb: a candle deep orange, an ordinary bulb orange-yellow, a warm LED a soft warm white, a "cool white" lamp near neutral; different lamps can differ.
- **You should not see:** a lamp picked warm rendered plain white; a warm lamp rendered yellow-green or pink.
- **Why:** lamp light is close to the glow of a hot body, so its colour follows its temperature in Kelvin. SH3D has no colour-temperature field: a lamp keeps the colour the home's author picked for it, white unless one was chosen, and GPU Photo adds no Kelvin value and no warm default (decided with Suhayb, 24 Nov). So most lamps render white by their author's choice, which is not a fail; the rule is judged on lamps with a picked colour, such as Example7's warm ones.
- **Numbers:** candle or sunset ~1850 K; incandescent 2400–2700 K; warm LED or CFL 2700–3000 K; studio 3200 K; cool white 5000 K; daylight 5500–6500 K [CT]. In linear sRGB with the largest channel at 1, before white balance (calc): 2700 K (1, 0.42, 0.10); 3000 K (1, 0.48, 0.15); 3500 K (1, 0.57, 0.26); 4000 K (1, 0.65, 0.38); 5000 K (1, 0.79, 0.63); 6500 K (1, 0.94, 0.99).
- **Owner:** MATERIAL
- **Check:** EYE
- **Source:** [CT] [FIL]

### CW4 Night interior with lamps only
- **You should see:** under warm lamps, white walls look warm cream or butter, wood a rich warm brown, shadows a deeper and slightly less colourful warm; the room is clearly warm but not saturated. Under white lamps (the author's choice, CW3), white walls look near-white: not a fail.
- **You should not see:** neon-orange walls; under warm lamps, neutral-white walls that make the lamps' colour irrelevant.
- **Why:** partial adaptation (CW2) keeps lamp light warm. TONE's part: the white balance adapts 85 % toward the lamps' light, and the exposure keeps night darker than day. MATERIAL's part: the lamps' colour; SH3D has no Kelvin field and a lamp keeps the colour its author picked, white unless one was chosen, with no warm default (decided with Suhayb, 24 Nov), so in most homes a white wall at night looks neutral by the author's choice; Example7's lamps are warm and show the rule.
- **Numbers:** a white wall under a 2700 K lamp (calc): no adaptation (255, 173, 88); D 0.8 (255, 232, 219); D 0.9 (255, 243, 236); full adaptation (255, 255, 255); the target lies between D 0.8 and 0.9. The research's check: the wall's red over blue between 1.2 and 2.0 in linear display values (suggested). For later: under warm lamps, one fixed D may not suit night; CAM16 lowers D in dim light (about 0.84 at 10 cd/m², 0.89 at 40), so a dim night would keep more warmth.
- **Owner:** TONE+MATERIAL
- **Check:** EYE
- **Source:** [CAM02] [CAM16-SRC]

### CW5 Sun colour depends on how high the sun is
- **You should see:** a high midday sun near white, very slightly warm; a low sun (golden hour) yellow-orange; just after sunrise or before sunset deep orange; sun patches on the floor carry that colour.
- **You should not see:** an orange midday sun, or a white evening sun.
- **Why:** low sunlight crosses more air, which scatters its blue away. White balance removes most of the sun's colour, so judge this rule on the "GPU new at D = 0" column, which shows the light's own colour and names the measured white point and its colour temperature. The sun and sky set-up (turbidity 6, SunFlow's value) is a MATERIAL item for the next plan.
- **Numbers:** ~2000 K just after sunrise or before sunset; ~3500 K at golden hour; ~5500 K at midday [GOLD][CT]. LuxCore's sun at turbidity 6 gives a white plane red over green 1.34 at 43° elevation and 1.86 at 15° (look diagnosis, 21 Nov): a warm sun, about 4500 K, even when high.
- **Owner:** MATERIAL
- **Check:** EYE
- **Source:** [CT] [GOLD]; this project: `docs/audit/2026-11-21-look-diagnosis.md`

### CW6 Sky, shadow and window-view colour
- **You should see:** in a sunny room, shadows lit only by the sky are slightly bluish and about two stops darker than the sunlit floor; by day the window shows the sky picture at its own colours; at dusk a deep blue outside against warm lamps; at deep night a dark navy, not pure black.
- **You should not see:** grey shadows in a sunny scene, an orange night sky, windows as black rectangles at dusk.
- **Why:** on the same surface the sun gives about 100 000 lux and the sky about 20 000–25 000, and skylight is bluish; the blue-hour sky is deep blue because ozone absorbs the other colours. In this project the daytime view through windows is the home's sky picture, drawn at its own colours (EX2).
- **Numbers:** sun to sky about 4–5 : 1 on surfaces facing the sun, about 2.1 stops (calc), less on a floor under a low sun; skylight is 10 000 K or bluer, (0.61, 0.70, 1) in linear sRGB (calc). The research's possible check: a sunlit and a shadowed patch of the same neutral surface differ 2.5–6 times in brightness, the shadow bluer.
- **Owner:** MATERIAL
- **Check:** EYE
- **Source:** [FIL] [CT] [BLUE]

### CW7 The colour of an object must look like the object
- **You should see:** under daylight, white paint reads white, wood wood-brown, a plant green, a blue sofa blue, brick brick-red; dark things look dark and light things light.
- **You should not see:** a hue that changes with brightness (brick going orange-yellow in the sun, blue going purple); a tint over the whole image; every room brought to the same middle brightness, so dark wood looks grey and white walls look dim.
- **Why:** a material's base colour is meant to show through under white light. TONE's part: the white balance, the exposure (the meter measures the light, so white paint reads light and dark wood dark) and the curve (AgX mutes mid-tone colours slightly). MATERIAL's part: the colours and textures as the home describes them, converted from SH3D's colours to linear light.
- **Numbers:** PBR Neutral reproduces base colours exactly for channels between 0.08 and 0.8 linear [KH-README]; AgX does not: a green (0.1, 0.3, 0.1) shows as (103, 152, 103) against (89, 149, 89) under plain sRGB (calc). The colour chart (the 24 ColorChecker patches through the tone stage) reports its CIEDE2000 colour differences without a pass mark, because AgX desaturates by design; the research suggested ≤ ~5 for mid-tones (suggested; 1 is about the smallest difference the eye sees). The pages show a PBR Neutral column on this rule, and you pick AgX or Neutral once, before the rule verdicts.
- **Owner:** MATERIAL+TONE
- **Check:** AUTO `colourChart` (reported) / EYE
- **Source:** [KH-MV] [KH-README]

### CW8 Brightness changes colour in a predictable direction
- **You should see:** the brighter a coloured surface or light gets, the paler it gets, ending in white (orange light: deep orange, then light orange, then pale cream, then white); dim areas look duller and darker, not neon.
- **You should not see:** a bright orange wall turning flat pure yellow, or turning green or pink.
- **Why:** cameras and eyes both saturate toward white; colours look more colourful in brighter light (the Hunt effect), and in dim light the eye is relatively more sensitive to blue (the Purkinje shift).
- **Numbers:** orange (1.0, 0.35, 0.05) at mid-grey brightness through this project's AgX, from −3 to +3 stops: (73, 38, 10), (103, 59, 20), (135, 86, 36), (168, 117, 58), (198, 149, 85), (223, 180, 116), (240, 207, 149): it stays orange and goes pale. Plain clipping at +4 stops gives (255, 255, 106), a flat yellow: that is the failure. Watch for AgX's known weakness: orange turns about 35° toward yellow-cream as it brightens (TM4).
- **Owner:** TONE
- **Check:** AUTO unit test (TM4) / EYE
- **Source:** [KH-MV] [BL-40] [HUNT] [PURK]

## B. Tone mapping

### TM1 One global curve, no local tone mapping
- **You should see:** the same light gives the same brightness everywhere in the picture; bright areas are bright and dark corners dark.
- **You should not see:** glowing halos round windows or lamps; a flat "HDR look" where everything has the same brightness and detail; crunchy local contrast.
- **Why:** the target is a photograph with one exposure and one curve (decision D2), not a merged and tone-mapped HDR picture. The deliberate exceptions are the sky picture seen through windows by day, drawn as a backdrop at its own colours (EX2), and SH3D's unlit pieces (lighting turned off), drawn at their own colour.
- **Owner:** TONE
- **Check:** EYE
- **Source:** no source key in the research; this project: decision D2

### TM2 Greys stay grey through the curve
- **You should see:** a grey ramp from black to white stays neutral from the shadows to the highlights.
- **You should not see:** bluish shadows or orange highlights added by the curve.
- **Why:** a display curve must not tint neutrals; AgX, Filmic and PBR Neutral are built to keep equal red, green and blue equal. Greys in a render still carry the light's kept tint (CW1); this rule is about the curve alone, so a script checks it.
- **Numbers:** for neutral input, red, green and blue differ by at most 1–2 codes (suggested); the unit test sends 256 greys through AgX and the dither and allows 2.
- **Owner:** TONE
- **Check:** AUTO unit test (TM2)
- **Source:** no source key in the research (a design aim of AgX, Filmic and PBR Neutral)

### TM3 Path to white
- **You should see:** very bright coloured things (a lamp bulb, a sun patch, a bright reflection, an LED strip) end in white at their brightest, with colour round the edge.
- **You should not see:** flat, saturated yellow, cyan or magenta blobs where bright light has clipped.
- **Why:** clipping red, green and blue separately pushes bright colours into the six corners of the colour cube; a "path to white" blends toward white as the light rises, as film and cameras do.
- **Numbers:** AgX "unsaturates highly exposed colours" over a 16.5-stop range [BL-DOC]; PBR Neutral starts fading above 0.76 linear, at a rate of 0.15 [KH-README]. The research's possible check: almost no pixels at 250 or above in any channel with CIELAB chroma above ~40 (suggested).
- **Owner:** TONE
- **Check:** EYE
- **Source:** [KH-MV] [DT-AGX] [N6] [BL-DOC] [KH-README]

### TM4 No hue skews (the "notorious six")
- **You should see:** blue light stays blue as it brightens; red stays red and green stays green; brick and terracotta stay brick and terracotta in the sun.
- **You should not see:** bright blue going purple, red going orange or yellow, green going cyan or yellow; bricks turning yellow in sunlight (the "GPU today" filmic curve does this to Example7's bricks).
- **Why:** a curve applied to red, green and blue separately pushes mixed colours toward the six primaries and secondaries (red, green, blue, cyan, magenta, yellow) as they brighten; AgX counters this by blending the primaries slightly before its curve.
- **Numbers:** hue drift of this project's AgX over −3…+5 stops, measured in Oklab (a colour space where equal steps look equal) while the colour is still colourful: red 10°, green 2°, blue 14°, cyan 1°, magenta 2°, yellow 2°, orange 35°. The limit is 40° (`checks.hueDriftMax_deg`), looser than the research's ~15–20° (suggested) because this AgX has no hue restoration such as Blender's. Known weakness: orange drifts about 35° toward yellow-cream as it brightens; look at warm wood, terracotta and orange fabrics in sun patches (CW8).
- **Owner:** TONE
- **Check:** AUTO unit test (TM4) / EYE
- **Source:** [N6] [DT-AGX] [AGX-E] [ACES-R]

### TM5 Contrast: not milky, not crushed
- **You should see:** the darkest parts reach a deep near-black with detail still visible; mid-tones have a gentle punch; the brightest parts roll off smoothly.
- **You should not see:** lifted grey blacks (a fog over the image), crushed black blobs with no detail, or a flat low-contrast haze.
- **Why:** AgX, Filmic and ACES are S-shaped curves on a log scale: they keep detail in the darks and roll off the brights.
- **Numbers:** the darkest 1 % of the picture (the 1st percentile of display brightness) lies between codes 2 and 25 (`checks.blackPercentileMin`, `checks.blackPercentileMax`); large areas at exactly 0 are a fail. AgX on a grey ramp, in stops from 18 % grey: −8: 3, −6: 9, −4: 27, −2: 68, 0: 127, +2: 188, +4: 232, +6: 251.
- **Owner:** TONE
- **Check:** AUTO `tm5` / EYE
- **Source:** [ACES2]

### TM6 Highlight roll-off and headroom
- **You should see:** lit white paint is a light grey-white with visible shading; a bare bulb or the brightest part of a sun patch clips to white with a short, soft edge.
- **You should not see:** large flat 255 areas on ordinary walls, or a hard-edged white plateau.
- **Why:** if a white wall already reaches full white, nothing brighter (a reflection, a bulb) can stand out from it: "paper white must be dimmer than 255".
- **Numbers:** lit white paint about 215–240 (`whiteWall`: the mean of a neutral wall of albedo 0.6 or more; its bars come from the day cases after the first measurement); flat white (every channel at 254 or more) outside lamps, sun patches and windows on at most 0.1 % of the picture (suggested; `checks.flatWhiteMax` 0.001); PBR Neutral's knee, 0.8 linear, is code 231 [KH-MV].
- **Owner:** TONE
- **Check:** AUTO `tm6`, `whiteWall` / EYE
- **Source:** [KH-MV]

### TM7 Encode for the screen exactly once
- **You should see:** an 18 % grey card reads about code 127; the picture looks neither too dark and contrasty nor washed out.
- **You should not see:** everything too dark and contrasty (no screen encoding) or washed out and too bright (encoded twice).
- **Why:** screens expect values encoded for their brightness response (about gamma 2.2), so render values are encoded once, after the curve. AgX's output is already encoded (about gamma 2.2) and must not be sRGB-encoded again.
- **Numbers:** 18 % grey reads about 127 under AgX, 118 under plain sRGB and 105 under PBR Neutral (calc); encoded twice it would read 180 or more (the unit test checks both); `final.png` carries an sRGB tag so viewers show it correctly.
- **Owner:** TONE
- **Check:** AUTO unit test (TM7)
- **Source:** [SRGB]

## C. Exposure

### EX1 Middle grey and key
- **You should see:** by day, a surface of average reflectance (an 18 % grey card) in the room's light looks mid-grey, so white walls look light, dark wood dark, and a white room brighter than a wood-panelled one; at night the picture is deliberately darker, with bright pools round the lamps, yet still readable.
- **You should not see:** a uniform muddy-grey image, one blown out to white, a night as bright as day, or every room brought to the same middle brightness.
- **Why:** exposure is anchored to 18 % grey. The tone stage meters the light falling on the surfaces, like a hand-held meter or a grey card (decision D6), not the average of what they reflect, so a room's own colours stay light or dark; it keeps part of the difference between bright and dim rooms, so night stays night.
- **Numbers:** key 0.18 (`tone.key`); CIELAB L* 50 is Y = 18.4 % [MG]. `ex1`: the grey card after exposure, in stops from 0.18 (its bar `checks.dayCardStopsMax` comes from the day cases after the first measurement; night cases are darker by design and have none). `b`: each night case's mean display brightness is 35–70 % of its day twin's (`checks.nightOverDayMin`, `checks.nightOverDayMax`; Suhayb, 19 Nov: "night still looks like night").
- **Owner:** TONE
- **Check:** AUTO `ex1`, `b` / EYE
- **Source:** [MG] [FIL]; this project: decision D6

### EX2 A daytime window shows the view, brighter than the room
- **You should see:** by day, with the room properly exposed, the window shows the view (the home's sky picture at its own colours, and the ground outside) clearly brighter than the room, like a separately exposed backdrop; frames and glazing bars are crisp against it; at night the window is dark.
- **You should not see:** a glow or halo round the window frames; a seam in the view, at the horizon or where the picture meets the frame; a view clipped to flat white; a room darkened to hold the view; a view no brighter than the room (the HDR look of TM1).
- **Why:** architectural photographers expose the room and the view separately and combine them, so the view stays visible; Suhayb chose this (decision D5; AC-12-3: the sky as the background with no seam). Background: a pure single photograph would blow the view out to near-white, because a sunlit outside is 8–10 stops brighter than a room and one curve cannot hold both.
- **Numbers:** full sun EV100 15 against home interiors EV100 5–7: 8–10 stops, 256–1024 times [EV]; a sunlit white wall outside about 25 000 cd/m² against an indoor wall under 200 lux about 51 cd/m²: 9 stops (calc); AgX holds about 6.5 stops above mid-grey. `c`: at most 1 % of the pixels inside the window boxes have any channel at 255 (`checks.windowClipMax` 0.01).
- **Owner:** TONE
- **Check:** AUTO `c` / EYE
- **Source:** [EV]; this project: decision D5, AC-12-3 (the research's rule was the pure-photograph version)

### EX3 Typical light strengths
- **You should see:** lamps, windows and sun at believable strengths against each other: by day the sun patch is by far the brightest lit surface and a table lamp makes only a small local pool; at night the lamps light the room.
- **You should not see:** a small bulb that outshines the sun, or a sun dimmer than a table lamp.
- **Why:** physical units make exposure consistent. SH3D's lamp power has no unit; the exporter converts it in one place with SunFlow's formula (a MATERIAL item for the next plan), while the sun and sky are physical.
- **Numbers:** lux: living-room lights 50; hallway 80; very dark overcast day 100; office 320–500; overcast day 1000; daylight without direct sun 10 000–25 000; direct sun 32 000–100 000 [LUX]; at noon the sun gives 100 000–105 000 and the sky 20 000–25 000 [FIL]. Camera EV100: sunlit scene 15–16, offices 7–8, home interiors 5–7 [EV]. Lumens per watt: incandescent 14–35, LED 28–100, fluorescent 60–100 [FIL]. The research's possible check: night room 30–200 lux on the floor, day room near a window 300–1500 lux, sun on the floor ~50 000–100 000 lux before shading (suggested).
- **Owner:** MATERIAL/SCENE
- **Check:** EYE
- **Source:** [FIL] [LUX] [EV]

### EX4 Day interior: light falls off from the window
- **You should see:** the room is brightest near the window and steadily darker toward the back wall (several stops), with the ceiling lit by bounced light.
- **You should not see:** an evenly lit room with no direction to the light.
- **Why:** daylight inside falls off with distance from the window, and the room's depth decides most of it (the daylight factor: light inside over light outside).
- **Numbers:** daylight factor about 2–5 % in ordinary rooms (unverified in the page the research read); 10 000 lux outside under overcast sky at 2 % gives 200 lux inside (calc).
- **Owner:** SCENE/MATERIAL
- **Check:** EYE
- **Source:** [DF]

### EX5 Night interior: pools of light and dark falloff
- **You should see:** bright pools round the lamps (warm where the lamps are warm, CW4); walls near a lamp brighter; far corners and the ceiling darker; a bare bulb clipped to white, and a lamp's glass glowing (white at its brightest or not, MT10).
- **You should not see:** a uniform wash like daytime, or complete darkness away from the lamps.
- **Why:** light falls off with the square of distance (LT6), and a few small sources dominate a room at night.
- **Numbers:** from 1 m to 3 m from a lamp the light drops 9 times, 3.2 stops (calc).
- **Owner:** MATERIAL/SCENE
- **Check:** EYE
- **Source:** [INV] (through LT6)

## D. Materials

### MT1 Albedo: nothing pure black or pure white
- **You should see:** white paint is a light grey-white after shading; charcoal or black paint is a dark grey with some detail; mid-grey paint looks mid-grey.
- **You should not see:** walls glowing white with no shading (albedo 1.0); black holes that swallow light (albedo 0.0); pale, washed-out mid-greys and pastels (SunFlow's look: it uses SH3D's colours raw).
- **Why:** real surfaces absorb some light: "coal is dark, but not 0.0 black". This project converts SH3D's colours to linear light (Suhayb's pick, 22 Nov: "Linear"); used raw, a mid-grey paint would reflect about 50 % of the light instead of about 22 %.
- **Numbers:** non-metal base colours sRGB 50–240 strict, 30–240 tolerant [FIL][SUBST], in linear 0.013 (0.032) to 0.87 (calc); Unity calls painted non-metals below 0.2 too dark and above 0.8 too bright (colour space not stated) [UNITY-BP]; measured albedo: charcoal 0.02, fresh asphalt 0.02, worn asphalt 0.08, bare soil 0.13, grass 0.21, sand 0.36, fresh concrete 0.51, fresh snow 0.81 [UE-PBM]; white matt paint ~0.7–0.85, plaster 0.6–0.8, fabric 0.2–0.5, wood 0.1–0.5 (unverified, common practice).
- **Owner:** MATERIAL
- **Check:** EYE
- **Source:** [SUBST] [UNITY-BP] [FIL] [UE-PBM]

### MT2 Energy conservation
- **You should see:** surfaces never send back more light than they receive; rooms do not glow by themselves; bounced light dies away with each bounce.
- **You should not see:** a room that seems lit from nowhere, or a surface brighter than its light allows (its colour and its shine adding up to more than 100 %).
- **Why:** a physically based material reflects at most the light it receives; shine added on top of a colour must take its share from the colour.
- **Numbers:** the "white furnace" test: an object of albedo a, inside an even white surrounding of brightness 1, must render as exactly a (within noise); anything above 1 is a bug.
- **Owner:** MATERIAL
- **Check:** EYE
- **Source:** [FIL]

### MT3 Reflections grow at grazing angles (Fresnel)
- **You should see:** a varnished floor, glossy table or glass shows faint reflections where you look straight down at it and strong, mirror-like reflections far away where you look along it; reflections take the colour of the light, not of the surface.
- **You should not see:** a floor equally shiny everywhere, or reflections that stay faint at the far end of a room.
- **Why:** every non-metal reflects a few per cent of the light head-on, rising to 100 % at a grazing angle (the Fresnel effect). Today's shine (SunFlow-like, from SH3D's shininess) stays in this plan; if it fails, the next plan changes it.
- **Numbers:** head-on reflectance typically 4 % (2–5 %): water 2 %, plastic and glass 4–5 %, fabric 4–5.6 %, gemstones 5–16 %, nothing below 2 % [FIL][SUBST]; (calc) 7 % at 60°, 41 % at 80°, 65 % at 85°; seen from 1.6 m eye height, a floor point 4 m away reflects ~13 %, one 8 m away ~36 %.
- **Owner:** MATERIAL
- **Check:** EYE
- **Source:** [FRES] [FIL] [SUBST] [UE-PBM]

### MT4 Metals: tinted reflections, no matt colour
- **You should see:** gold yellow, copper orange-pink, steel, aluminium and chrome neutral grey-silver, all showing the room reflected in them; a metal facing something dark looks dark.
- **You should not see:** matt-grey "metal" or a plastic look; gold reflecting white; metal with a coloured matt layer.
- **Why:** metals reflect and tint light and have no matt (diffuse) colour. SH3D has no metal setting, so today only mirrors are treated as metal and other metal pieces render as shiny non-metals: expect fails, recorded for the next plan.
- **Numbers:** linear reflectance: iron (0.56, 0.57, 0.58); silver (0.97, 0.96, 0.92); aluminium (0.91, 0.92, 0.93); gold (1.00, 0.77, 0.34); copper (0.96, 0.64, 0.54); chromium 0.55; nickel (0.66, 0.61, 0.53); titanium (0.54, 0.50, 0.45) [UE-PBM]; metal base colours 67–100 % bright, sRGB 170–255 [FIL][SUBST]; "metallic" is 0 or 1, in between only at transitions [UE-PBM].
- **Owner:** MATERIAL
- **Check:** EYE
- **Source:** [UNITY-BP] [SUBST] [FIL] [UE-PBM]

### MT5 Roughness: highlight size and reflection sharpness
- **You should see:** smooth surfaces show a small bright highlight and sharp reflections; rough ones a wide dim highlight and a blurred reflection; matt walls no mirror reflections but a faint sheen at grazing angles.
- **You should not see:** perfectly sharp reflections on everything, or no highlight on a glossy table.
- **Why:** microscopic roughness spreads the reflected light (0 = mirror, 1 = matt). SH3D has only a shininess setting, turned into roughness with SunFlow's formula, a MATERIAL item for the next plan.
- **Numbers:** wall paint ~0.5–0.9, varnished floor ~0.2–0.4, polished stone and glass 0.0–0.1 (unverified, typical practice).
- **Owner:** MATERIAL
- **Check:** EYE
- **Source:** [FIL] [UE-PBM]

### MT6 Glass: a little reflection, mostly see-through, faint green with thickness
- **You should see:** window glass nearly invisible straight on, the view behind it slightly dimmed and faintly greenish, reflections of bright objects visible; thicker glass (edges, glass shelves, aquariums) greener.
- **You should not see:** opaque grey glass, glass so perfect it reflects nothing, or glass that tints the view orange.
- **Why:** each surface of a pane reflects about 4 %, so a pane reflects about 8 % and lets most of the rest through; iron in float glass turns thick sheets green. Today SH3D's see-through materials render as thin clear glass tinted by their colour, so thick green glass is for the next plan; the sky picture behind a pane takes the glass's hue but is not dimmed (EX2).
- **Numbers:** 3 mm clear float glass passes ~90–91 % of visible light [GLASS-G]; 6 mm 89 % (vendor datasheet); double glazing with a low-e coating ~70–80 % (unverified); refractive index 1.5 [FIL].
- **Owner:** MATERIAL/SCENE
- **Check:** EYE
- **Source:** [FLOAT] [FIL] [GLASS-G]

### MT7 Window reflection against the view: the brighter side wins
- **You should see:** by day, only faint reflections on the glass, since the outside is brighter than the room; at night, the room's lamps and furniture reflected clearly in the glass, like a dark mirror, with a dark bluish outside behind.
- **You should not see:** a bright mirror image at midday, or no reflection at all at night.
- **Why:** the eye sees the sum of what the glass reflects (about 4–8 %) and what comes through it (about 90 %), so the brighter side dominates. TONE's part: the exposure, and putting the sky picture back over the panes by day without wiping out what the glass reflects. SCENE's part: the glass and the room in front of it, which make the reflection.
- **Numbers:** lamps light a room to ~50–200 lux while a night sky gives ~0.1–3 lux outside, so a 5 % reflection of the room beats the view of the dark outside (calc/unverified).
- **Owner:** SCENE/TONE
- **Check:** EYE
- **Source:** no source key in the research (follows from MT6's figures)

### MT8 Mirrors
- **You should see:** a sharp reflection of the room, slightly darker than the room itself (about 5–10 % less), in correct perspective, with no extra glow.
- **You should not see:** a black mirror, or a lamp in the mirror brighter than the real lamp.
- **Why:** silvered mirrors reflect well but not 100 %; household mirrors, silvered behind glass, add a faint green tint (about 90–95 %, unverified).
- **Numbers:** reflectance ~0.9–0.97: silver 0.97 [UE-PBM]; first-surface aluminium 85 %, enhanced silver 99.9 % [MIRROR].
- **Owner:** MATERIAL
- **Check:** EYE
- **Source:** [UE-PBM] [MIRROR]

### MT9 Sheer curtains and fabrics
- **You should see:** a sheer curtain with light behind it glows, its weave visible and partly see-through; lit from the front it looks like a pale matt surface; cloth has a soft sheen at its edges, not a plastic highlight; a sheer's shadow is soft and light.
- **You should not see:** an opaque black curtain at the window, glossy plastic-looking cloth, or fabric that disappears.
- **Why:** thin fabric lets light through and scatters it, and fibres give a soft sheen. Today an untextured see-through SH3D material renders as thin clear glass tinted by its colour, and a textured one as an ordinary surface, see-through only where its texture's alpha cuts it out; never as translucent cloth: a MATERIAL item for the next plan.
- **Numbers:** sheer transmittance ~0.2–0.6 (unverified); cloth head-on reflectance 4–5.6 % [FIL].
- **Owner:** MATERIAL
- **Check:** EYE
- **Source:** [BL-TRANSL] [FIL]

### MT10 Lamps and lampshades
- **You should see:** each lamp that is on reads as lit, in its own colour, by day and at night: its glass glows at its planned brightness, as evenly lit, milky glass with no reflections on it, and the bulb and fitting still show through it; its rim may glow brighter than its middle; where the light is seen with no glass in the way (a candle, an open shade from below), a small bulb glows. The glow need not clip to white. An opaque shade (fabric, paper or metal alike) stays dark outside and lit inside, and a mirror shows the lamp unlit: neither is a fail.
- **You should not see:** a lamp that is on drawn dark; a glow on a lamp that is off, or where no lamp is; a glowing ball sticking out of a lamp's glass or shade (cut by its surface); a halo or bloom round a lamp; the room, its shadows or its reflections brighter or darker than with the lamps not glowing (GPU before, on the lamp cases).
- **Why:** a lit lamp's visible face is brighter than the room it lights. Decided with Suhayb (24 Nov, after the glow tests): the glow is for the camera only. Every way of letting the glowing glass carry the lamp's light made a room darker or grainier, so the light, the shadows and the reflections stay exactly as before; the glow lights nothing, mirrors show the lamp unlit (its outer glass; a bulb inside it still shows), and, since Plan 6 (27 Nov), the glass is stop-glass: every camera ray stops at it, picks up the glow and goes on through at the glass's own transmission, so the glow shows at its plan on every sample, the glass reads as evenly lit, milky glass with no reflections of its own, and the bulb and fitting still show through it; a true frosted look (the inside hidden behind a texture, a separate camera pass) is not built (Suhayb, 26 Nov: this look reads as lit). A light placed with no lamp body stays invisible, as its author placed it. A lamp's colour is the one the home's author picked, white unless one was chosen (CW3).
- **Numbers:** the glass's glow shows at its planned brightness: the mean over its pixels is 0.95–1.05 of plan ([TH-54] proposed, `checks.glowPlannedMin` and `glowPlannedMax`; measured 0.993–1.013 on renderer 0.7.0; renderers 0.5.0 and 0.6.0 showed about 0.22–0.25 of plan, the camera seeing the glass on about a quarter of its samples); with the glow on, the light on each patch of a lamp calibration home stays within 5 % of the light with the glow off ([TH-50] proposed, `checks.lampLightChangeMax`, `compare.py --calibration`); an 800 lm LED is about a 60 W incandescent (unverified); efficacy 28–100 lm/W for LED, 14–35 for incandescent [FIL]; a diffuse shade about 100–1000 cd/m² (suggested, unverified).
- **Owner:** MATERIAL
- **Check:** EYE
- **Source:** [FIL]; this project: Suhayb's decisions of 24 Nov (the lamp's glass and a bulb glow for the camera only) and 26 Nov (the stop-glass look, no second camera pass)

### MT11 Textures: no painted-in light, believable scale
- **You should see:** wood grain, tiles and wallpaper at a believable size, no visible repeat, no shadows painted into the texture.
- **You should not see:** gigantic or tiny grain, obvious tiling, stretched textures, or light and dark blotches in a texture that fight the rendered lighting.
- **Why:** a base colour should hold no lighting except the tiniest crevices; light is the renderer's job.
- **Numbers:** wood plank width ~7–20 cm, tiles 30–60 cm (unverified).
- **Owner:** MATERIAL/SCENE
- **Check:** EYE
- **Source:** [FIL]

## E. Light

### LT1 Shadow softness follows the light's size
- **You should see:** sun shadows crisp under furniture, softening visibly only over metres (a window frame's shadow on a far wall); window light and large lamps give broad, soft shadows; a small bulb close to an object gives sharper ones.
- **You should not see:** razor-sharp shadows everywhere, or smudged shadows at the point of contact.
- **Why:** the soft edge of a shadow (the penumbra) is where only part of the light source can be seen; it widens with the gap between object and shadow and with the light's apparent size. GPU Photo's ceiling light is a 20 cm ball 25 cm below the ceiling, as SunFlow draws it, so its shadows are soft but present. The sun's disc is about 0.53° across (NASA's Sun fact sheet, https://nssdc.gsfc.nasa.gov/planetary/factsheet/sunfact.html: apparent diameter from Earth 1919 arcseconds at 1 A.U., 1887 at the smallest and 1952 at the largest, that is 32 arcminutes, 0.533°), so a sun shadow's soft edge widens by only about 9 mm per metre between object and shadow: a few millimetres under furniture, a few centimetres from a window frame metres away. At 1024 × 768 a pixel spans a few millimetres at a few metres from the camera, so a furniture shadow looks sharp all along; only over metres does the softening show.
- **Numbers:** the sun is 0.53° across [SUN], so its shadow edge softens 9.3 mm per metre of gap (calc: tan(0.533°) × 1000 mm = 9.30 mm, 0.533° being NASA's 1919 arcseconds; its smallest and largest, 1887 and 1952, give 9.15 and 9.46 mm): 0.5 mm at 5 cm, 2.8 mm at 30 cm, 9.3 mm at 1 m, 18.5 mm at 2 m. A 45 cm chair's shadow edge is 4 mm wide; a pixel at 3 m from the camera is 3.6 mm across (1024 px across the 63° field of view of SH3D's default cameras, `vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/model/Home.java:413`; calc: 2 × 3 m × tan 31.5° / 1024).
- **Owner:** SCENE/MATERIAL
- **Check:** EYE
- **Source:** [PEN] [SUN]

### LT2 Sun patch on the floor
- **You should see:** a bright, warm, sharp-edged shape of the window on the floor or wall, frames and glazing bars as dark bars, clearly brighter than the sky-lit floor round it, with warm bounce on nearby surfaces; the shape stretches as the sun gets lower.
- **You should not see:** a faint pale blob, a patch as dim as the shade, or a patch that is not the window's shape.
- **Why:** the patch gets sun plus sky plus bounce, the floor round it only sky plus bounce. White balance shifts the whole picture by the same amount, so the patch stays warmer than the shade beside it.
- **Numbers:** 2.5–6 times (1.3–2.6 stops) brighter than the sky-lit floor: (sun + sky) / sky = 120/20 = 6 at 10 am on a surface facing the sun (calc), less on a floor under a low sun; edge softness as in LT1.
- **Owner:** SCENE/MATERIAL
- **Check:** EYE
- **Source:** [FIL]

### LT3 Skylight through windows
- **You should see:** on a clear day, the sun patch plus a soft, slightly bluish fill from the sky in the shade; on an overcast day, soft shapeless light with a smooth gradient and almost no shadows.
- **You should not see:** hard shadows from an overcast sky; shade on a clear day that gets no fill from the sky.
- **Why:** an overcast sky is one huge soft light; a clear sky is a huge soft fill plus a small sun. SH3D has no weather setting: every day case is a sun plus the sky (the home's sky picture or a physical sky), so the clear-day half is what you can judge.
- **Numbers:** overcast about 1000 lux outside; daylight in the shade 10 000–25 000 lux [LUX].
- **Owner:** SCENE/MATERIAL
- **Check:** EYE
- **Source:** [LUX]

### LT4 Contact shadows and ambient occlusion
- **You should see:** a thin dark line or gradient where furniture meets the floor, in corners, behind books and under sofas; objects look planted.
- **You should not see:** objects floating above the floor, bright gaps under furniture, or flat unshadowed corners.
- **Why:** bounced light cannot get into crevices, so they darken (ambient occlusion). SunFlow's daylight and YafaRay add ambient occlusion as a shortcut, so their contact shadows are not a reference.
- **Numbers:** corner darkening from a few tenths of a stop to 1–2 stops (unverified).
- **Owner:** SCENE/SAMPLING
- **Check:** EYE
- **Source:** [AO]

### LT5 Colour bleeding
- **You should see:** a faint tint on white surfaces next to strongly coloured ones (a red sofa gives the nearby white wall a pink glow, a green carpet tints the ceiling above it faintly green), stronger close up.
- **You should not see:** no bleeding at all (a "clay render" feel), or strong rainbow bleeding.
- **Why:** light that bounces off a coloured surface carries its colour on. By day the white balance follows all the light in the room, bounce included (CW1), so a room whose bounce is mostly one colour has part of that colour balanced away; the local tint next to a coloured surface still shows against the rest of the room, so bleeding stays; SunFlow and YafaRay show none (see Comparison only).
- **Numbers:** a few per cent of the wall colour near saturated objects (unverified).
- **Owner:** SCENE/MATERIAL
- **Check:** EYE
- **Source:** [BLEED]

### LT6 Light falls off with the square of distance
- **You should see:** a lamp's pool fades quickly: at twice the distance a quarter of the light; a wall near a downlight shows a bright scallop that fades fast.
- **You should not see:** lamps that light everything evenly whatever the distance.
- **Why:** light from a small source spreads over an area that grows with the square of the distance.
- **Numbers:** twice the distance = 1/4 = −2 stops; three times = 1/9 = −3.2 stops (calc); light striking a surface at a slant is further reduced by the cosine of the angle.
- **Owner:** MATERIAL/SCENE
- **Check:** EYE
- **Source:** [INV]

### LT7 Fill light: shadows in a room are never black
- **You should see:** the shadowed parts of a room are dark but tinted by light bouncing off walls, floor and sky; the sides of objects facing away from the light can still be read.
- **You should not see:** pitch-black shadow sides, or deep shadows full of noise with no bounced light.
- **Why:** indoors, most of the light in the shadows has bounced off other surfaces. YafaRay has no bounced light, so its shadows are not a reference.
- **Numbers:** a shadow side is typically 2–5 stops below the lit side in a lit room (unverified); the research's possible check: the darkest room shadows above ~3 % of mid-grey.
- **Owner:** SCENE/SAMPLING
- **Check:** EYE
- **Source:** no source key in the research

## F. Image quality

### IQ1 Noise
- **You should see:** smooth walls and ceilings, at most a very fine, even, colourless grain at full size (the dither, IQ7, adds such a grain on purpose).
- **You should not see:** coarse salt-and-pepper (scattered light and dark pixels), coloured speckle, or noise that survives the denoiser in the shadows and lamp-lit pools.
- **Why:** a path tracer estimates light by random samples; small bright sources and glossy reflections are hard to hit, so they stay noisy longest.
- **Numbers:** a flat wall patch varies by at most ~1.5–2 codes after the curve (suggested), with colour noise below brightness noise. `paneNoise` measures the grain inside the windows where the sky picture shows (bar `checks.paneNoiseMax` 1.0, TH-39); the dither raises it a little by design.
- **Owner:** SAMPLING
- **Check:** AUTO `paneNoise` (window panes only) / EYE
- **Source:** [BL-NOISE] [BL-SAMP]

### IQ2 Fireflies (bright dots)
- **You should see:** nothing: a clean picture.
- **You should not see:** isolated single bright dots, often white or coloured, in dark areas, on glossy surfaces or beside lamps.
- **Why:** rare, very bright light paths (shine seen after a bounce, small bright lights) make single pixels flare. A clamp removes them but also removes light, so it is kept high and the light it costs is measured.
- **Numbers:** `grain`: the share of pixels in flat areas that are bright dots; the largest night grain may not exceed the largest day grain (`checks.nightGrainOverDayMax` 1.0). The day clamp may take at most 2 % of a case's light (`checks.dayClampLightLossMax`; the research suggested ~1 %, suggested). The research's dot test: a pixel above 8 times the median of its 5 × 5 neighbours (suggested), expecting none per megapixel.
- **Owner:** SAMPLING
- **Check:** AUTO `grain` / EYE
- **Source:** [BL-NOISE] [BL-LP]

### IQ3 Denoiser blotches and smeared detail
- **You should see:** wood grain, fabric weave, edges and text stay sharp; shadows are smooth.
- **You should not see:** waxy, plastic-looking textures; soft blotches or "clouds" in shadows and on ceilings; smeared fine detail; dark or bright bleeding across edges; patchy colour tints.
- **Why:** a denoiser averages neighbouring pixels; guided by clean colour (albedo) and surface-direction images, as this project's Open Image Denoise is, it keeps more real detail.
- **Numbers:** against a high-sample reference, textured patches keep at least ~80 % of their fine detail (suggested); blotchiness: how much a 16–64 px blur of a flat region varies, against the reference.
- **Owner:** SAMPLING
- **Check:** EYE (at 100 % size)
- **Source:** [OIDN]

### IQ4 Light leaks at wall, ceiling and floor joins
- **You should see:** a clean, unbroken join where wall meets ceiling or floor: the tone changes from one surface to the other, at most with a soft shading into the corner over tens of centimetres.
- **You should not see:** thin bright lines or glow along wall–ceiling joins, a coloured line along a join, bright spots in corners, sunlight coming through walls.
- **Why:** gaps, walls with no thickness or joins that do not overlap let light slip through. The exporter takes SH3D's own 3D geometry, whose walls have thickness, so a leak points to a gap in the home or an export fault. An inside corner in real light shows no dark crease, only a soft shading: a patch 1 cm from the join gets about nine tenths of the light of one 30 cm away, mostly through the lamp's own falloff, not through the bounce (measured on 13 Dec 2026 in a closed box and in Example7's lamp view, figures under Numbers; `docs/phase2-log.md`, section “Small items (LT1, IQ4, IQ8, TH-50)”).
- **Numbers:** walls with real thickness, closed shapes, overlapping joins, real-world scale; the research's possible check: on the unlit side, a 1–3 px band along a join more than 1.5 times as bright as the wall 5 px away is a leak. The soft shading, measured (13 Dec 2026): in a closed 4 × 4 × 2.6 m box (reflectance 0.85, one point lamp) the patch 1 cm from the wall–ceiling join gets 0.90 of the light the patch 30 cm from it gets (0.92 for the patch 3 cm from the join), the loss being mostly the lamp's direct falloff; the corner's own darkening is 2.6 to 3.7 % of the bounced light over the last 10 cm. The renderer and an independent path tracer (`render-core/tools/bounce_estimate.py`) agree within noise (0.892 and 0.892 at 1 cm at a bounce depth of 12). In Example7's lamp view (`example7-lamps-night`) the true join is a plain step of about 2 px; High, bounce depth 32 and the raw film show the same, so the renderer loses no dip.
- **Owner:** SCENE
- **Check:** EYE
- **Source:** [LEAK]

### IQ5 Shadow acne and overlapping surfaces
- **You should see:** smooth, evenly lit surfaces facing the light.
- **You should not see:** dotted, striped or moiré patterns on lit surfaces; patchy dark streaks on flat floors or walls; a speckled mix of two surfaces where they lie in the same plane (a rug on a floor, a picture on a wall).
- **Why:** "shadow acne" is a surface shadowing itself through limited precision; it belongs to games' shadow maps, which a path tracer such as LuxCore does not use, so here the real risk is two faces in the same place.
- **Numbers:** keep faces in the same plane ~1 mm apart (unverified).
- **Owner:** SCENE/SAMPLING
- **Check:** EYE
- **Source:** [LOGL]

### IQ6 Floating shadows (peter-panning)
- **You should see:** each shadow starts exactly where the object touches the floor.
- **You should not see:** a gap between an object and its shadow; objects that float.
- **Why:** in games, too much shadow offset (bias) detaches shadows from their objects. LuxCore traces real rays, so here a gap means the object really floats (its elevation or its model), a SCENE matter.
- **Numbers:** a gap under 1 pixel at final size.
- **Owner:** SCENE
- **Check:** EYE
- **Source:** [LOGL]

### IQ7 Banding
- **You should see:** smooth gradients (lamp glow on a wall, the sky, a soft shadow) with no visible steps.
- **You should not see:** stripe-like contours in dark gradients or round lamps.
- **Why:** rounding to 8 bits makes steps, and the eye exaggerates their edges; a little noise added before rounding (a dither) cures it, blurring does not. The tone stage works in floating point and rounds once, with a dither.
- **Numbers:** a dither of up to ±1 code (triangular), the same for red, green and blue so it adds no colour, fixed by pixel position so the same render always gives the same file; none on pure black, clipped white or the sky picture. The research suggested ±0.5 code. The research's possible check: no run of identical codes longer than about 1/N of a gradient's width, N being the number of steps the gradient should have.
- **Owner:** TONE
- **Check:** AUTO unit test (IQ7) / EYE
- **Source:** [BAND]

### IQ8 Jagged edges and moiré
- **You should see:** smooth edges on window frames, chair legs and furniture outlines; fine patterns (grilles, striped fabrics) without false wavy patterns.
- **You should not see:** stair-stepped diagonal edges, or moiré (false wavy patterns) in fine detail.
- **Why:** too few samples per pixel along high-contrast edges and in fine textures.
- **Numbers:** ≥ 4–16 samples at edges; texture filtering (mip-mapping) on (unverified); the research's possible check: an edge spreads over 2–3 px, not 1 px.
- **Owner:** SAMPLING
- **Check:** EYE
- **Source:** [BL-SAMP]

## Changes from the research

Every adaptation of the seed (`docs/audit/2026-11-22-industry-look-rules.md`), one per line. IDs and order are kept.

- **EX2 rewritten to architectural practice (decision D5):** the daytime view is a separately exposed backdrop, visible at its own colours, brighter than the room, with no glow or halo round the frames and no seam (AC-12-3). The research's pure-photograph rule (the view at or near white) stays only as background, and its check (window pixels ≥ 240) is replaced by band `c` (at most 1 % clipped in the window boxes). New title.
- **The research's "Surprises" line** "with one global curve the window will be white; that is correct, not a bug" no longer holds here (D5); TM1 names the sky picture as its deliberate exception.
- **CW1, CW3, CW4:** SH3D has no colour-temperature field; a lamp exports with the colour its author picked, white unless one was chosen, so most lamps render white and warm lamps wait for the next plan (lamp colour temperature); Example7's warm lamps noted.
- **CW1, CW4, CW7, MT7:** each says in plain words which part is TONE's and which the other owner's.
- **CW1:** the fixed Kelvin targets (day 5500–6500 K, night 3000–3500 K) give way to the scene's measured light adapted 85 % (D4), kept as context; the chroma ≤ 10 check is replaced by `cw1` (at most (1 − D) + 0.10 of the light's tint); the window view is the sky picture at its own colours.
- **CW1 (Plan 4, 24 Nov):** titled "warm lamps stay warm"; the white balance also counts the sky's light bounced onto white and grey surfaces, by day and only toward the sky's colour (Suhayb's decision); walls lit by bounced skylight added to what you should see, and their bluish look of 23 Nov to what you should not see; Example7's wall b* ([TH-51], `wallB`) added; lamps keep the colour their author picked, with no warm default, in place of "warm lamps wait for the next plan"; a blue room's bounce, capped at Δuv 0.010 (`tone.skyBounceMoveMax`), named as kept.
- **CW2:** this project's D = 0.85 added; the CAT16 and Bradford matrices dropped (implementation detail, kept in the research and the code); a low sun keeping more warmth added to what you should see.
- **CW3, CW4 (Plan 4, 24 Nov):** lamps keep the colour their author picked, with no Kelvin value and no warm default (Suhayb's decision), in place of "warm lamps wait for the next plan"; CW3 is judged on lamps with a picked colour; CW4's walls under white lamps look near-white, not a fail.
- **CW5:** judged on the "GPU new at D = 0" column; LuxCore's turbidity-6 sun figures added from the 21 Nov look diagnosis; the sun-patch colour-temperature check dropped (not built); sun illuminance moved out (it is in EX3); owner's "(sky/sun setup)" moved into the text.
- **CW6:** the daytime window view is the sky picture at its own colours (D5).
- **CW7:** the colour chart is reported without a pass mark (AgX desaturates by design); the research's ≤ 5 ΔE kept as its suggestion; the incident meter's effect on light and dark rooms added; the AgX-or-Neutral pick noted.
- **CW8:** the orange sweep recomputed with this project's AgX at mid-grey brightness from −3 to +3 stops (the research's figures differed, most at −3); the 35° orange drift added; checked by the TM4 unit test.
- **TM1:** the research's pipeline-audit check is not a script here, so the check is EYE; the sky picture and SH3D's unlit pieces named as deliberate exceptions.
- **TM2 and TM7:** automatic only (a synthetic unit test fully covers the curve); TM7 gains the double-encode figure and the sRGB tag of `final.png`; Unity's "18 % grey is 124" note dropped.
- **TM4:** the measured hue drift of this AgX added, with its 40° limit in place of the suggested 15–20°, and orange's 35° drift as a known weakness; "GPU today" turning Example7's bricks yellow given as the fail.
- **TM5:** the plain sRGB ramp dropped; the check is `tm5` (1st percentile 2–25).
- **TM6:** the clipping example moved from the sunlit window (now visible, D5) to the bare bulb and the sun patch; checks `tm6` and `whiteWall`.
- **EX1:** the premise "meters assume the scene averages 18 %" replaced by the incident meter (D6), key 0.18; the suggested mean luminance 0.1–0.3 replaced by `ex1` (grey card after exposure) and band `b` (night 35–70 % of day).
- **EYE added** to TONE rules whose research check was automatic only (TM4, TM6, EX1, IQ7), since a script cannot see everything they cover.
- **Automatic checks the research proposed but no script runs here** became EYE, their figures kept under Numbers as "the research's possible check": CW3, CW4, CW5, TM1, TM3, EX3, MT1, MT2, MT3, MT4, MT10, LT2, LT6, LT7, IQ3, IQ4, IQ8.
- **EX3:** SH3D's unit-less lamp power and SunFlow's conversion formula noted; the Sunny-16 rule dropped (a camera rule of thumb, no use here); owner's "(lights)" moved into the text.
- **EX5:** "warm pools" qualified (warm only where the lamps are warm).
- **EX5 (Plan 4, 24 Nov):** "the core of each light source clipped to white" gives way to a bare bulb clipped to white and a lamp's glass glowing, white at its brightest or not (MT10).
- **MT1:** this project's linear colours (22 Nov pick) and SunFlow's raw colours as the fail added; the research's audit check not built.
- **MT3, MT5:** today's shine and roughness come from SunFlow's formula and are judged here, changed in the next plan.
- **MT4:** SH3D has no metal setting; only mirrors are metal today.
- **MT6:** see-through materials are thin clear glass tinted by their colour; the sky picture takes the glass's hue only; the research's check (window = outside × 0.9) dropped.
- **MT9:** how see-through materials render today (thin glass or cut-out, not translucent cloth) added.
- **MT10 (Plan 4, 24 Nov):** the glowing shade, the halo and the core clipping to white dropped. The lamp's own glass glows for the camera only and stays clear, so its inside shows; a small bulb glows where the light is seen directly; the room's light, shadows and reflections stay as before, held to [TH-50] (Suhayb's decisions); an opaque shade stays dark outside, since SH3D cannot tell fabric or paper from metal; no halo, one global curve (D2).
- **MT10 (Plan 6, 27 Nov):** the glow's numbers and the glass brought to renderer 0.7.0: shown at its planned brightness (not 25–75 % of it), as evenly lit, milky glass with no reflections (only the old “stays clear” was stale: the bulb and fitting still show through it); what passes and what fails is unchanged. EX5's text excludes no lamp-lit twilight room and is unchanged (Suhayb passed it on `example7-twilight`).
- **LT1:** GPU Photo's ceiling light (a 20 cm ball, as SunFlow's) noted.
- **LT1 (P2-9, 13 Dec 2026, BL-142):** the sun's real softening put into Why and Numbers with its source: the disc is 0.53° across (NASA's Sun fact sheet, 1919 arcseconds at 1 A.U.), so the soft edge grows by 9.3 mm per metre, 4 mm under a 45 cm chair, about a pixel at 1024 × 768. A sun shadow that is crisp under furniture is therefore correct, and “starts sharp and ends sharp” on the coffee table (6 Dec) is no fail of the render; “You should see” no longer asks for softening under furniture, only over metres. The figures already in Numbers are unchanged.
- **IQ4 (P2-9, 13 Dec 2026, Suhayb's decision):** reworded from “a clean dark crease where wall meets ceiling” to a clean, unbroken join with at most a soft shading into the corner over tens of centimetres, and “a coloured line along a join” added to what must not show. An inside corner in real light shows no dark crease: in a closed 4 × 4 × 2.6 m box the patch 1 cm from the join gets 0.90 of the light 30 cm away (0.92 at 3 cm), the corner's own darkening being 2.6 to 3.7 % of the bounced light over the last 10 cm, and LuxCore and an independent path tracer agree (0.892 and 0.892 at 1 cm, depth 12); in `example7-lamps-night` the true join shows a plain 2 px step, with no dip lost by the renderer (High, depth 32, raw film). The leak sentence and the 1.5 times check are unchanged; `l7n-join` asks it plainly (box and subject unchanged).
- **LT3:** SH3D has no weather setting, so only the clear-day half can be judged; a clear-day fail (shade with no sky fill) added.
- **LT4, LT5, LT7:** notes that SunFlow's and YafaRay's ambient occlusion and missing bounce light are not a reference; LT5 notes that white balance ignores bounced light, with Tiny Flat's green from sunlit grass as an example.
- **LT5 (Plan 4, 24 Nov):** the white balance now counts bounced light on white and grey surfaces, by day and only toward the sky's colour, so bleeding still stays (a blue surface's is balanced a little, CW1).
- **CW1, LT5 (Plan 9, 9 Dec 2026, renderer 0.10.0, BL-157, BL-158):** by day the white balance follows all the light on the visible surfaces, direct and bounced, with no cap and no sky-only rule (Suhayb's blind picks: the new balance on 5 of 9 pairs, 0.9.0's on 1); pixels seen through window glass are left out; a coloured room's bounce is balanced partly away, named as expected; `cw1` reported, not evidence, by day; `tone.skyBounceMoveMax` dropped.
- **IQ1:** the dither's fine colourless grain named as expected; `paneNoise` as the check, for window panes only.
- **IQ2:** `grain` as the check; the research's ~1 % light-loss limit for a clamp replaced by the project's 2 % (`checks.dayClampLightLossMax`).
- **IQ5, IQ6:** shadow acne and peter-panning are shadow-map faults that a path tracer does not have; reframed as faces in the same plane (IQ5) and objects that really float (IQ6); "shadow bias tuned per scene" dropped.
- **IQ5, IQ8 (stills only):** flicker, shimmer and crawling dropped; they only show in motion.
- **IQ7:** this project's dither (±1 code triangular, one value for red, green and blue, fixed by position) in place of the research's ±0.5 code; checked by a unit test instead of the run-length check.
- **Titles and wording:** titles reworded in plain language; the research's "E. Light behaviour" is "E. Light"; plain-language glosses and British spelling throughout; owner fields use the owner words only; "(calc)" kept and explained.
- **Left in the research file:** the AgX recipe, the PBR Neutral formula, the tone mapper comparison and the "Surprises" list; the rulebook keeps only what judging needs.
