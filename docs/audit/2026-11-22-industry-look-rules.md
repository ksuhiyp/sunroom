# Photoreal interior renders: a rulebook for judging by eye

Target look: what an eye standing in the room sees, shown like a good photograph: ONE global exposure and ONE global tone curve (no local/HDR tone mapping, no per-region white balance).
Owners: TONE = exposure/curve/white balance; MATERIAL = how surfaces and lamps are described; SAMPLING = noise/denoiser; SCENE = geometry/placement/leaks.
Check: AUTO = a script can measure it (linear or display image); EYE = human judgement. Sources are keys [..] resolved in "Sources" at the end.
"(calc)" = my own arithmetic from the cited formula/source; "(unverified)" = not confirmed from a source I could read; "(suggested)" = my proposed threshold, not an industry standard.
Code values are 8-bit sRGB (0-255). "lin" = linear scene value (0.18 = middle grey).

## A. Colour and white balance

### CW1 One white balance for the whole frame; lamps stay warm. Owner TONE+MATERIAL. Check AUTO/EYE
- See: daylit white walls look white/neutral; lamp-lit patches are visibly warmer (cream to amber); the view through a window is bluer than the room. Not: lamp-lit walls neutralised to grey-white while daylight areas go blue, or one big orange or blue cast over everything.
- Why: a photo has one white balance; photographers only balance regions separately as a retouching step (per-bracket WB) [HDRSOFT][DPS-MIX]. The eye also keeps lamps warm because adaptation is incomplete (CW2).
- Anchor: day scenes balanced to ~5500-6500 K (sRGB white = D65 = 6500 K) [CT]. Night scenes balanced to ~3000-3500 K (unverified as a standard; it is consistent with CW2/CW4 numbers).
- Check AUTO: put a neutral-albedo patch in a daylit area: after the pipeline its CIELAB chroma C*ab <= ~10 (suggested). Same patch in a lamp-lit area must be warm (hue in the orange-yellow range, R > G > B).

### CW2 The eye adapts only partly (degree of adaptation D). Owner TONE. Check EYE
- See: a white wall under 2700 K lamps looks creamy-warm, neither orange (what a daylight-balanced camera shows) nor perfectly white. Not: either extreme.
- Why: chromatic adaptation scales the cone responses (von Kries); CAM02/CAM16 blend it: D = F*(1 - (1/3.6)*exp(-(L_A+42)/92)), clipped to [0,1]; F = 1.0 average, 0.9 dim, 0.8 dark surround; L_A = adapting luminance in cd/m2 (about white luminance/5) [CAM02][CAM16-SRC]. CAT16 matrix (rows): [0.401288 0.650173 -0.051461; -0.250268 1.204414 0.045854; -0.002079 0.048952 0.953127] [CAT-DS]; Bradford: [0.8951 0.2664 -0.1614; -0.7502 1.7135 0.0367; 0.0389 -0.0685 1.0296] [CAT-DS].
- Anchor: D (calc): L_A=4 -> 0.83 (F=1), 0.75 (F=0.9); L_A=40 -> 0.89 / 0.80; L_A>=300 -> ~1.0*F. Rooms (wall about 12-50 cd/m2, L_A about 2-10) give D of roughly 0.75-0.85 (calc). Wikipedia says practical D is 0.65-1.0 [CAM02].
- Check EYE (or AUTO via the CW4 numbers).

### CW3 Lamp colours: what each Kelvin value should look like. Owner MATERIAL. Check AUTO
- See: light colour from the lamp spec: candle/sunset ~1850 K deep orange; incandescent 2400-2700 K orange-yellow; warm LED/CFL 2700-3000 K; studio 3200 K; "cool white" 5000 K; daylight 5500-6500 K; overcast sky 6500+ K; clear blue sky 15000-27000 K [CT]. Not: all lamps the same white, or a 2700 K lamp rendered yellow-green or pink.
- Why: lamp light is near-Planckian; its chromaticity moves along the Planckian locus (Krystek formula [FIL]).
- Anchor (calc, linear sRGB, max channel = 1, before any white balance): 2700 K (1, 0.42, 0.10); 3000 K (1, 0.48, 0.15); 3500 K (1, 0.57, 0.26); 4000 K (1, 0.65, 0.38); 5000 K (1, 0.79, 0.63); 5500 K (1, 0.85, 0.75); 6500 K (1, 0.94, 0.99); 10000 K (0.61, 0.70, 1). 1850 K is outside sRGB (blue < 0).
- Check AUTO: render a white diffuse patch lit only by the lamp; its linear R:G:B must match the row above within ~5 % after the tone curve is removed.

### CW4 Night interior with lamps only. Owner TONE+MATERIAL. Check AUTO (colour band) / EYE
- See: white walls near 2700-3000 K lamps = warm cream/butter; wood = rich warm brown; shadows a deeper, slightly less saturated warm. Not: neon orange walls, or neutral-white walls that make the lamp irrelevant.
- Why: partial adaptation (CW2). Simple per-channel von Kries to a 3500 K balance leaves a 3000 K lamp wall at R/B = 6.54/3.86 = 1.7 (calc); a CAT16-gain model with D 0.8-0.9 gives R/B 1.4-1.2 for 2700 K (calc, my simplified CIECAM02-style blend, indicative only).
- Anchor (calc): white wall under 2700 K: no adaptation (255,173,88); D=0.8 (255,232,219); D=0.9 (255,243,236); full (255,255,255). Target band is D 0.8-0.9 or a 3000-3500 K balance: clearly warm but not saturated.
- Check AUTO: mean of the wall patch has 1.2 <= R/B <= 2.0 on display-linear values (suggested band).

### CW5 Sun colour depends on elevation. Owner MATERIAL (sky/sun setup). Check EYE/AUTO
- See: high sun (midday) near-white, very slightly warm; low sun (golden hour) yellow-orange; just after sunrise/before sunset deep orange; sun patches on the floor carry that colour. Not: a midday sun that is orange, or an evening sun that is white.
- Why: Rayleigh scattering removes blue over the longer low-sun path [CT].
- Anchor: ~2000 K just after sunrise/before sunset; ~3500 K golden hour; ~5500 K midday [GOLD][CT]. Sun illuminance ~100-105 klx at 10am-noon, ~81 klx at 5:30pm (clear day, California, March) [FIL].
- Check AUTO: sample the sun-patch colour on a neutral floor and convert to CCT: must fall in the range for the stated sun elevation.

### CW6 Sky, shadow and window-view colour. Owner MATERIAL. Check EYE
- See: sky blue, paler near the horizon; shadows in sunlit scenes (lit only by sky) bluish and about 2 stops darker than the sunlit areas; through the window at dusk a deep blue exterior against warm lamps (blue hour), at deep night a dark navy, not pure black. Not: grey shadows in a sunny scene, an orange night sky, black rectangles for windows at dusk.
- Why: sun about 100k lx vs sky about 20-25k lx on the same surface (a 4-5:1 ratio, 2.1 stops (calc)) [FIL]; the sky is a 10000-25000 K light [CT]; the blue hour sky is deep blue because of ozone absorption [BLUE].
- Anchor: sun:sky about 4-5:1 on surfaces facing the sun (less on a floor under a low sun, because the sun on a horizontal surface scales with sin(elevation)); sky-lit shadow colour 10000+ K (see CW3 row: (0.61, 0.70, 1)).
- Check EYE; AUTO possible: sunlit vs shadowed patch on the same neutral surface should have a luminance ratio ~2.5-6 and the shadow's B/R higher than the lit patch's.

### CW7 The colour of an object must look like the object. Owner MATERIAL+TONE. Check AUTO (with a chart) / EYE
- See: white paint reads white, wood reads wood-brown, a green plant green, a blue sofa blue, under neutral daylight. Not: a hue that shifts with brightness (brick going orange-yellow in the sun, blue going purple) or whole-image tints.
- Why: a PBR base colour is meant to show through under white light; tone mappers that rotate hues break this [KH-MV][KH-README].
- Anchor: PBR Neutral reproduces the base colour exactly for channels in 0.08-0.8 lin [KH-README]; AgX/ACES do not (they desaturate; see "Tone mapper comparison").
- Check AUTO: render a colour chart (e.g. 24 patches) under neutral white light; after the pipeline compare patch means with the expected colours: CIEDE2000 <= ~5 for mid-tones (suggested; AgX will measure worse than Neutral by design).

### CW8 Brightness changes colour in a predictable direction. Owner TONE. Check EYE
- See: the brighter a coloured surface/light gets, the paler it gets, ending white (orange light: deep orange, then yellow, then pale cream, then white); dim areas look duller and darker, not neon. Not: a bright orange wall turning pure yellow (channel clipping) or green/pink.
- Why: real cameras and eyes saturate toward white [KH-MV][BL-40]; colourfulness increases with luminance (Hunt effect) [HUNT]; in dim light the eye is relatively more sensitive to blue (Purkinje shift) [PURK].
- Anchor (calc): orange (1.0, 0.35, 0.05) x exposure, AgX codes from -3 to +4 stops: (46,21,5), (100,57,19), (132,83,34), (165,113,55), (195,146,82), (221,177,113), (239,205,146): hue stays orange and goes pale. Plain clipping at +4 gives (255,255,106), a flat yellow: that is the failure.
- Check AUTO: sweep exposure on a saturated patch; hue angle (Oklab/CIELAB) drift <= ~15-20 degrees while chroma falls (suggested).

## B. Tone mapping

### TM1 One global curve, no local tone mapping. Owner TONE. Check AUTO
- See: equal scene values give equal display values everywhere; bright windows are bright, dark corners are dark. Not: glowing halos around windows/lamps, a flat "HDR look" where window view and room have the same brightness and detail, local contrast crunch.
- Why: the stated goal is one exposure plus one curve (a photograph, not HDR-merged real-estate tone mapping).
- Anchor: display = f(lin) must be a single monotonic function per channel set.
- Check AUTO: put identical-albedo patches in bright and dark parts of the scene; their display values must agree with f(lin). Pipeline audit: no CLAHE, exposure fusion, unsharp-mask or shadows/highlights sliders.

### TM2 Greys stay grey through the curve. Owner TONE. Check AUTO
- See: a grey ramp (black to white) stays neutral from shadows to highlights. Not: blue shadows/orange highlights introduced by the curve.
- Why: a display transform must not tint neutrals (AgX/Filmic/Neutral are designed to keep R=G=B neutral).
- Anchor: for neutral inputs max(|R-G|,|G-B|) <= 1-2 codes (suggested).
- Check AUTO: render or synthesise a grey ramp through the same transform.

### TM3 Path to white. Owner TONE. Check EYE/AUTO
- See: very bright saturated things (lamp bulbs, sun patch, bright reflections, LED strips) end in white with a coloured halo/fringe, not in a saturated flat blob. Not: flat saturated yellow/cyan/magenta clipped areas.
- Why: per-channel clipping drives bright colours to the six corners of the RGB cube; a "path to white" mixes toward white as intensity rises [KH-MV][DT-AGX][N6].
- Anchor: AgX "unsaturates highly exposed colours", 16.5 stops [BL-DOC]; PBR Neutral: desaturation rate K_d = 0.15 starts above K_s = 0.76 [KH-README].
- Check AUTO: fraction of bright pixels (>=250 in any channel) whose chroma stays > ~40 in CIELAB should be near 0 (suggested).

### TM4 No hue skews (the "notorious six"). Owner TONE. Check AUTO
- See: pure blue light stays blue as it brightens; red stays red-orange, not yellow or pink; green does not go cyan-yellow. Not: bright blue going purple/magenta (e.g. blue LED, blue sky glints), red going orange/yellow.
- Why: any curve applied independently to R,G,B that asymptotes at display white skews mixtures toward the six primaries/secondaries as exposure changes [N6]. AgX counters this by rotating/insetting primaries before the curve [DT-AGX][AGX-E]; ACES 2.0 is designed to minimise hue shift across exposure [ACES-R].
- Anchor: the six = R, G, B and C, M, Y [N6].
- Check AUTO: hue drift test as in CW8 on R,G,B,C,M,Y patches over -3...+5 stops (suggested <= ~15-20 degrees).

### TM5 Contrast: not milky, not crushed. Owner TONE. Check AUTO/EYE
- See: blacks reach deep (code roughly 5-25) with detail in the darks; mid-greys have a gentle S-curve punch; the shoulder is smooth. Not: lifted grey blacks (fog), crushed black blobs with no detail, or a flat low-contrast haze.
- Why: Filmic/AgX/ACES use a log-encoded sigmoid; softer ACES 2.0 has "reduced mid-tone contrast and gentler highlight roll-off" than ACES 1 [ACES2].
- Anchor (calc, AgX approx, grey ramp, stops about 18 %): -8: 3, -6: 9, -4: 27, -2: 68, 0: 127, +2: 188, +4: 232, +6: 251. Plain sRGB at -8, -6, -4, -2, 0, +2, +4: 2, 9, 27, 60, 118, 221, 255.
- Check AUTO: 1st percentile of luminance in the final image is within 2-25; blacks are not exactly (0,0,0) over large areas.

### TM6 Highlight roll-off and headroom. Owner TONE. Check AUTO
- See: lit white paint is a light grey-white with shading (about 215-240), the sunlit window or bare bulb clips to white with a short soft edge. Not: large flat 255 areas on ordinary walls, or a hard-edged white plateau.
- Why: if a 0.8-albedo wall under the key light already hits 255 there is no headroom for specular highlights; "paper white must be dimmer than 255" [KH-MV].
- Anchor: Neutral knee at 0.8 lin = sRGB 231 [KH-MV]; clean albedo 0.8 -> 231 (calc).
- Check AUTO: percent of pixels with all channels >= 254 excluding lamp/sun/window masks <= ~0.1 % (suggested).

### TM7 Encode to display exactly once. Owner TONE. Check AUTO
- See: a mid-grey card (18 %) reads about 118 under plain sRGB, about 127 under AgX, about 105 under PBR Neutral (calc). Not: everything too dark and contrasty (no encoding applied) or washed out and bright (encoded twice).
- Why: the display EOTF is roughly gamma 2.2 (sRGB piecewise); scene-linear values must be encoded once after the tone curve [SRGB].
- Anchor: sRGB OETF: 0.18 -> 118, 0.5 -> 188, 0.2 -> 124 (calc). Unity's guide quotes 18 % grey as sRGB 124, which actually corresponds to 0.20 lin (calc) [UNITY-BP].
- Check AUTO: a neutral grey patch of known linear reflectance lit by known light.

## C. Exposure

### EX1 Middle grey and key. Owner TONE. Check AUTO
- See: a typical day interior has its main mid-tone surfaces (about 18 % reflectance) near mid grey; a night interior is deliberately darker (low-key) with bright pools. Not: an entire image that is a uniform muddy grey or one blown out to white.
- Why: exposure is anchored to 18 % grey; meters/cameras assume the scene averages ~18 % [MG][FIL]. CIELAB L* 50 corresponds to Y = 18.4 % [MG].
- Anchor: day interior mean luminance about 0.1-0.3 lin before curve for the lit room area (suggested); night interior mean much lower (suggested).
- Check AUTO: log-average luminance of room pixels vs 0.18.

### EX2 A sunlit window vs the interior (blown-out windows are correct). Owner TONE. Check EYE
- See: with the room properly exposed, the sunlit outside view is at or near white (maybe faint detail in clouds/foliage), the window frame silhouetted against it; a night window is dark. Not: a window view with full detail and full colour at the same brightness as the room (that is local tone mapping/HDR fusion), or a room exposed for the outside (too dark).
- Why: typical full-sun scenes are EV100 15; home interiors are EV100 5-7 [EV]; difference 8-10 stops = 256-1024x. Sunlit white wall luminance 0.8*100000/pi = 25000 cd/m2 vs interior 200 lx wall 51 cd/m2: ratio 500 = 9.0 stops (calc). AgX only holds ~6.5 stops above middle grey.
- Anchor: exterior-to-interior 8-10 stops; a global curve cannot hold both. Interior mid-tones come first; forums report "overexposed exterior is normal" (unverified, forum).
- Check EYE (AUTO: window mask pixels are >= 240 in daytime sunny scenes).

### EX3 Typical illuminance anchors. Owner MATERIAL (lights)/SCENE. Check AUTO
- See: lamp, window and sun strengths in believable units. Not: a 40 W bulb that outshines the sun, or a sun that is dimmer than a table lamp in the render.
- Why: physical units make exposure consistent; Filament uses lux/lumens/candela [FIL].
- Anchor: lux: living-room lights 50; hallway 80; very dark overcast day 100; office 320-500; overcast day 1000; daylight (no direct sun) 10000-25000; direct sun 32000-100000 [LUX]. Sun 100-105 klx, sky 20-25 klx at noon [FIL]. Camera EV100 (ISO 100): sunlit scene 15-16; offices 7-8; home interiors 5-7; night street 7-8; [EV]. Sunny-16: f/16, 1/ISO s [S16]. Lamp efficacy lm/W: incandescent 14-35, LED 28-100, fluorescent 60-100 [FIL].
- Check AUTO: integrate illuminance on a floor patch from the linear render: night room 30-200 lx; day room near window 300-1500 lx; sun on floor ~50-100 klx before shading (suggested).

### EX4 Day interior: window-light gradient. Owner SCENE/MATERIAL. Check EYE
- See: brightest near the window, falling off steadily to a noticeably darker back wall (several stops), ceiling lit by bounce. Not: an evenly lit room with no direction.
- Why: daylight factor DF = E_inside / E_outside on a horizontal plane under overcast sky; room depth dominates falloff [DF]. DF about 2-5 % in ordinary rooms (unverified in the page I read).
- Anchor: overcast 10 klx outside, DF 2 % -> 200 lx inside (calc).
- Check EYE.

### EX5 Night interior: pools of light and dark falloff. Owner MATERIAL/SCENE. Check EYE
- See: bright, warm pools around lamps; walls near a lamp brighter; far corners and ceiling darker; bright light sources clip white at their cores. Not: a uniform wash like daytime, or complete darkness away from lamps.
- Why: light falls with the square of distance (see LT6); few small sources dominate.
- Anchor: 1 m -> 3 m distance means 9x less light, 3.2 stops (calc).
- Check EYE.

## D. Materials

### MT1 Albedo ranges. Owner MATERIAL. Check AUTO
- See: nothing is pure black or pure white; white paint is light grey-white after shading, charcoal/black paint is dark grey. Not: albedo 1.0 whites (glowing walls, no shading), albedo 0.0 blacks (holes that eat light).
- Why: real surfaces absorb some light; "coal is dark, but not 0.0 black" [SUBST]; very dark or very bright albedo gives an unrealistic indirect response [UNITY-BP].
- Anchor: dielectric base colour: sRGB 50-240 strict, 30-240 tolerant [FIL][SUBST]; in linear 0.013/0.032 to 0.87 (calc). Unity: for painted non-metals below 0.2 is too dark, above 0.8 too bright (colour space not stated) [UNITY-BP]. Measured (linear intensity): charcoal 0.02, fresh asphalt 0.02, worn asphalt 0.08, bare soil 0.13, grass 0.21, sand 0.36, fresh concrete 0.51, ocean ice 0.56, fresh snow 0.81 [UE-PBM]. White matt paint ~0.7-0.85, plaster 0.6-0.8, fabric 0.2-0.5, wood 0.1-0.5 (unverified, common practice).
- Check AUTO: audit every material's base colour/texture: 99th percentile <= 0.87 lin, 1st percentile >= 0.013 lin (non-metals).

### MT2 Energy conservation. Owner MATERIAL. Check AUTO
- See: surfaces never reflect more light than they receive; rooms do not glow by themselves; bounced light dies off. Not: a room that gets brighter and brighter with more bounces, a surface whose diffuse + specular > 1.
- Why: an energy-conserving BRDF makes total reflected energy <= incident [FIL].
- Anchor: "white furnace" test: a diffuse albedo-a object in a uniform white environment of radiance 1 must render as exactly a (within noise); any > 1 is a bug.
- Check AUTO: furnace test on each material class.

### MT3 Fresnel on dielectrics: reflections rise at grazing angles. Owner MATERIAL. Check EYE/AUTO
- See: a varnished floor/glossy table/glass shows faint reflections straight down and strong mirror-like reflections far away (grazing); reflections are white/colour of the light, not the surface. Not: a floor that is equally shiny everywhere, or reflections that stay faint at the far end of a room.
- Why: Fresnel: reflectance F0 at normal incidence, rising to 100 % at 90 degrees; Schlick F = F0 + (1-F0)*(1-cos)^5 [FRES][FIL].
- Anchor: F0 typical 4 % (2-5 %); water 2 %; plastic/glass 4-5 %; fabric 4-5.6 %; gemstones 5-16 %; nothing below 2 % [FIL][SUBST]. Unreal default specular 0.5 = ~4 % [UE-PBM]. (calc) at 60 degrees 7 %, 80 degrees 41 %, 85 degrees 65 %; a floor point 4 m away seen from 1.6 m eye height reflects ~13 %, at 8 m ~36 %.
- Check EYE (AUTO: sample a floor reflection of a known bright source at two distances).

### MT4 Metals: tinted reflections, no diffuse. Owner MATERIAL. Check EYE/AUTO
- See: gold yellow, copper orange-pink, steel/aluminium/chrome neutral grey-silver, all showing the room reflected; a metal in a dark/empty environment looks dark. Not: matte-grey "metal" or a plastic look; gold reflecting white; coloured diffuse on metals.
- Why: free electrons reflect and tint light; metals have no diffuse term [UNITY-BP][SUBST]; base colour = reflectance colour [FIL].
- Anchor (linear reflectance): iron (0.560, 0.570, 0.580); silver (0.972, 0.960, 0.915); aluminium (0.913, 0.921, 0.925); gold (1.000, 0.766, 0.336); copper (0.955, 0.637, 0.538); chromium 0.55; nickel (0.660, 0.609, 0.526); titanium (0.542, 0.497, 0.449) [UE-PBM]. Metal base colour luminosity 67-100 % (sRGB 170-255) [FIL][SUBST]. Metallic should be 0 or 1, not in between except at transitions [UE-PBM].
- Check EYE; AUTO: material audit (metallic in {0,1}, base colour in the range).

### MT5 Roughness controls highlight size and reflection sharpness. Owner MATERIAL. Check EYE
- See: smooth (low roughness) = small bright highlight and sharp reflections; rough = wide dim highlight, blurred reflection; matte walls have no mirror reflections but a faint grazing sheen. Not: perfectly sharp reflections on everything or no highlight on a glossy table.
- Why: microfacet roughness spreads the specular lobe [FIL][UE-PBM]. Roughness 0 = mirror, 1 = matte [UE-PBM].
- Anchor: wall paint ~0.5-0.9, varnished floor ~0.2-0.4, polished stone/glass 0.0-0.1 (unverified, typical practice).
- Check EYE.

### MT6 Glass: some reflection, mostly transmission, faint green with thickness. Owner MATERIAL/SCENE. Check EYE
- See: window glass is nearly invisible straight on, with slightly dim, faintly greenish view; reflections of bright objects visible; thicker glass (edges, glass shelves, aquariums) greener. Not: opaque grey glass, perfectly invisible glass with no reflection, or glass that tints the view orange.
- Why: each surface reflects ~4 % (F0 of IOR 1.5) so a pane reflects ~8 % (calc) and transmits the rest minus absorption; ferrous impurities make float glass green in thick sheets [FLOAT][FIL].
- Anchor: 3 mm clear float glass visible transmittance ~90-91 % [GLASS-G]; 6 mm 89 % (vendor datasheet); double glazing with low-e ~ 70-80 % (unverified); IOR 1.5 [FIL].
- Check EYE (AUTO: window pixel value = outside radiance x 0.9 +/- 5 % for a thin pane).

### MT7 Window reflection vs view: depends on the brightness ratio. Owner SCENE/TONE. Check EYE
- See: by day the outside is brighter than the room, so reflections on the glass are weak; at night the outside is dark and the room's lamps and furniture reflect clearly in the glass (like a dark mirror), with a bluish dark exterior behind. Not: a bright mirror image at midday, or no reflection at night.
- Why: the eye/camera sees the sum of the reflected (about 4-8 %) and transmitted light (about 90 %): whichever side is brighter dominates.
- Anchor: with lamps ~50-200 lx indoors vs sky at night ~0.1-3 lx outside, reflection (about 5 %) of a bright interior beats transmission of a dark exterior (calc/unverified).
- Check EYE.

### MT8 Mirrors. Owner MATERIAL. Check EYE
- See: a sharp reflected room, slightly darker than the real room (about 5-10 % less), with correct perspective and no extra glow. Not: a black mirror, or a mirrored lamp brighter than the real lamp.
- Why: silvered mirrors reflect well but not 100 % (silver base reflectance 0.97 [UE-PBM]; first-surface aluminium 85 %, enhanced silver 99.9 % [MIRROR]); household back-silvered glass adds a faint green tint (about 90-95 %, unverified).
- Anchor: ~0.9-0.97 reflectance.
- Check EYE.

### MT9 Sheer curtains and fabrics. Owner MATERIAL. Check EYE
- See: a backlit sheer curtain glows bright with the weave visible and some see-through; lit from the front it looks like a pale diffuse surface; cloth shows soft rim/sheen, not a plastic highlight; the shadow of a sheer is soft and light. Not: an opaque black curtain at the window, glossy plastic cloth, or fully invisible fabric.
- Why: thin fabric transmits diffusely (translucent) [BL-TRANSL]; cloth fibres scatter light with soft sheen, a hard-surface BRDF makes cloth look rigid [FIL].
- Anchor: sheer transmittance ~0.2-0.6 (unverified); cloth F0 4-5.6 % [FIL].
- Check EYE.

### MT10 Lamps and lampshades. Owner MATERIAL. Check EYE/AUTO
- See: the shade glows with the lamp's colour (warm), brightest near the bulb and where thin, bulb core clips to white with a warm halo, light spills up/down through shade openings as soft cones on the wall. Not: a flat orange disc, a bare white disc with no colour, or a shade that is dark while the lamp lights the room.
- Why: a lamp is an emitter with physical output; its visible face is far brighter than the lit room (EX2-like range); path to white (TM3) turns the core white.
- Anchor: an 800 lm LED is about a 60 W incandescent equivalent (unverified); efficacy 28-100 lm/W for LED, 14-35 incandescent [FIL]; lamp light colour per CW3.
- Check AUTO: lamp emission luminance should be about 10^2-10^3 cd/m2 for a diffuse shade (suggested, unverified).

### MT11 Textures carry no baked light and have a sensible scale. Owner MATERIAL/SCENE. Check EYE
- See: wood grain, tiles and wallpaper at a believable size, no visible repeating tile, no shadows painted in the texture. Not: gigantic or tiny grain, obvious tiling, stretched textures, a texture that already contains dark and light blotches that fight the rendered lighting.
- Why: base colour should be devoid of lighting except micro-occlusion [FIL].
- Anchor: wood plank width ~7-20 cm, tile 30-60 cm (unverified).
- Check EYE.

## E. Light behaviour

### LT1 Shadow softness follows the light's apparent size. Owner SCENE/MATERIAL. Check EYE
- See: sun shadows are crisp at the contact point and get softer with distance from the object; window-light and area-lamp shadows are broad and soft; tiny bulbs near an object give sharper shadows. Not: razor-sharp shadows everywhere, or smudged shadows at contact.
- Why: the penumbra is the zone where only part of the light source is visible [PEN]; width ~ distance between occluder and receiver x light size angle.
- Anchor: the Sun is 0.527-0.545 degrees across [SUN]; penumbra = d x tan(0.53 degrees) = 9.3 mm per metre (calc): 0.5 mm at 5 cm, 2.8 mm at 30 cm, 9.3 mm at 1 m, 18.5 mm at 2 m.
- Check EYE (AUTO: edge-width of a shadow vs distance).

### LT2 Sun patch on the floor. Owner SCENE/MATERIAL. Check EYE/AUTO
- See: a bright, warm, sharp-edged shape of the window (frames and mullions as dark bars) on the floor/wall, about 2.5-6x (1.3-2.6 stops) brighter than the sky-lit floor around it, with warm bounce on nearby surfaces; the shape moves and stretches with sun elevation. Not: a faint pale blob, a patch the same brightness as the shade, or one that is not the window's shape.
- Why: sun about 100 klx vs sky 20-25 klx [FIL]; the patch is sun x sin(elevation) + sky + bounce.
- Anchor: (sun+sky)/sky = 120/20 = 6 at 10 am on a surface facing the sun (calc from [FIL]); lower for a floor under a low sun. Patch edge penumbra per LT1.
- Check AUTO: ratio of lit to shaded floor 2.5-6x, lit patch warmer than the shaded one.

### LT3 Skylight through windows. Owner SCENE/MATERIAL. Check EYE
- See: on overcast days, soft shapeless light from the window with a smooth gradient and almost no shadows; on clear days the sun patch plus a soft bluish fill from the sky. Not: hard shadows from an overcast sky.
- Why: an overcast sky is a huge, soft source; clear sky is a huge fill plus a small sun.
- Anchor: overcast about 1000 lx (outside), daylight shade 10-25 klx [LUX].
- Check EYE.

### LT4 Contact shadows and ambient occlusion. Owner SCENE/SAMPLING. Check EYE
- See: a thin dark line/gradient where furniture meets the floor, in corners, behind books, under sofas; objects are visually "planted". Not: objects that float over the floor, bright gaps under furniture, or flat unshadowed corners.
- Why: indirect light cannot reach crevices, so they darken (accessibility/occlusion) [AO].
- Anchor: corner darkening of a few tenths of a stop to 1-2 stops (unverified).
- Check EYE.

### LT5 Colour bleeding. Owner SCENE/MATERIAL. Check EYE
- See: a subtle coloured tint on neighbouring white surfaces near strongly coloured ones (a red sofa gives a pink glow on the nearby white wall, a green carpet gives the ceiling underside a faint green), stronger close up. Not: no bleeding at all (a "clay-render" feel) or strong rainbow bleeding.
- Why: diffuse interreflection transfers the surface colour to light that bounces on [BLEED].
- Anchor: tint is a few percent of the wall colour near saturated objects (unverified).
- Check EYE.

### LT6 Inverse-square falloff. Owner MATERIAL/SCENE. Check EYE/AUTO
- See: the brightness of a lamp's pool falls off quickly: double the distance, a quarter of the light (2 stops); a wall near a downlight has a bright scallop fading rapidly. Not: lamps that light everything evenly regardless of distance.
- Why: light spreading over a growing area [INV].
- Anchor: 2x distance = 1/4 = -2 stops; 3x = 1/9 = -3.2 stops (calc); cosine law multiplies by cos(incidence).
- Check AUTO: sample a wall along a line away from a point lamp: log-brightness slope ~ -2 per doubling of distance.

### LT7 Fill light: shadows in rooms are never black. Owner SCENE/SAMPLING. Check AUTO/EYE
- See: shadowed areas of a room are dark but coloured by the bounce from walls, floors, sky; faces of objects away from the light are still readable. Not: pitch-black shadow sides, or noise-filled deep shadow with no bounce.
- Why: indoors, most illumination in shadows is interreflection.
- Anchor: shadow side typically 2-5 stops below the lit side in a lit room (unverified).
- Check AUTO: min luminance in room shadows > about 3 % of mid-grey.

## F. Image quality

### IQ1 Noise. Owner SAMPLING. Check AUTO
- See: smooth walls and ceilings with at most very fine, even, colourless grain; Not: coarse salt-and-pepper, coloured speckle, noise worse in the shadows/lamp-lit pools that survives the denoiser.
- Why: a path tracer estimates light by random sampling; hot spots and glossy lobes (small light sources, caustic-like paths) are hard to hit [BL-NOISE]. More samples lower noise; adaptive sampling stops per-pixel at a noise threshold [BL-SAMP].
- Anchor: std dev of a flat wall patch after tone mapping <= ~1.5-2 codes (suggested).
- Check AUTO: patch std dev, plus chroma noise < luminance noise.

### IQ2 Fireflies. Owner SAMPLING. Check AUTO
- See: nothing; a clean image. Not: isolated single bright (often coloured/white) dots in dark areas, on glossy surfaces or beside lamps.
- Why: rare high-energy paths (glossy-after-diffuse, small bright lights) [BL-NOISE]. Clamping removes them but loses energy (accuracy) [BL-LP]; blurring bright highlights (glossy filter) trades accuracy for noise [BL-NOISE].
- Anchor: pixel > 8x median of its 5x5 neighbours is a firefly candidate (suggested).
- Check AUTO: count such pixels, expect 0 per megapixel; avoid fixing with a low clamp (check the total energy: global mean should not drop > ~1 %, suggested).

### IQ3 Denoiser blotches and smeared detail. Owner SAMPLING. Check AUTO/EYE
- See: wood grain, fabric weave, edges and text stay sharp; shadows are smooth. Not: waxy/plastic-looking textures, low-frequency blotches or "clouds" in shadows/ceilings, smeared fine detail, bleeding of dark/bright across edges, splotchy colour tint.
- Why: denoisers average neighbours; without clean albedo/normal guide images they blur real detail; guide images can be prefiltered [OIDN].
- Anchor: compare to a high-sample reference: Laplacian/high-pass energy on textured patches >= ~80 % of the reference (suggested); blotch measure = variance of the 16-64 px low-pass of a flat region vs reference.
- Check AUTO + EYE at 100 %.

### IQ4 Light leaks at wall/ceiling/floor joins. Owner SCENE. Check EYE/AUTO
- See: crisp, dark corners; the line where wall meets ceiling is a clean dark crease. Not: thin bright lines or glow along wall-ceiling joins, bright spots in corners, sun appearing through walls.
- Why: gaps, zero-thickness or non-overlapping walls let light slip through [LEAK]; bias settings can hide one leak and create detached shadows elsewhere [LEAK].
- Anchor: walls with real thickness, closed meshes, overlapping joins, metric scale [LEAK].
- Check AUTO: 1-3 px band along known joins vs 5 px away; ratio > 1.5 on the unlit side = leak.

### IQ5 Shadow acne and self-shadowing. Owner SCENE/SAMPLING. Check EYE
- See: smooth, evenly lit surfaces facing the light. Not: dotted/striped/moire patterns on lit surfaces, patchy dark streaks on flat floors/walls, flicker where two faces coincide (rugs/pictures with zero offset).
- Why: a surface shadowing itself because of depth precision (shadow maps) or coplanar faces [LOGL].
- Anchor: shadow bias tuned per scene; separate coplanar faces by ~1 mm (unverified).
- Check EYE.

### IQ6 Peter-panning (floating shadows). Owner SCENE. Check EYE
- See: shadow starts exactly where the object touches the floor. Not: a visible gap between the object and its shadow, objects floating.
- Why: excess shadow bias detaches shadows from casters [LOGL].
- Anchor: shadow gap < 1 px at final resolution.
- Check EYE (AUTO: dark pixel run starts at the contact line).

### IQ7 Banding. Owner TONE. Check AUTO
- See: smooth gradients (lamp glow on a wall, sky through a window, vignette) with no visible steps. Not: stripe-like contours in dark gradients or near lamps.
- Why: 8-bit rounding creates steps (Mach bands exaggerate them); dithering and more bits cure it, blurring does not [BAND].
- Anchor: render and tone-map in float, quantise once to 8 bits with dither (+/- 0.5 code noise).
- Check AUTO: across a smooth gradient, no run of identical codes longer than ~1/N of the width where N is the number of steps expected from the gradient.

### IQ8 Aliasing and moire. Owner SAMPLING. Check EYE
- See: smooth edges on window frames, chair legs, furniture outlines; fine patterns (shirts, grids, grilles) that do not shimmer or form moire. Not: stair-stepped diagonal edges, crawling dots/lines.
- Why: too few samples per pixel along high-contrast edges and high-frequency textures [BL-SAMP].
- Anchor: >= 4-16 samples at edges; texture filtering (mip-mapping) on (unverified).
- Check AUTO: edge profile spread across 2-3 px, not 1 px.

## Tone mapper comparison

AgX engineer's recipe (Troy's original, Rec.709 in/out, same as the Blender OCIO "AgX Log" inset): INSET (row-major) = [[0.842479062253094, 0.0784336, 0.0792237451477643], [0.0423282422610123, 0.878468636469772, 0.0791661274605434], [0.0423756549057051, 0.0784336, 0.879142973793104]]; OUTSET = inv(INSET) = [[1.19687900512017, -0.0980208811401368, -0.0990297440797205], [-0.0528968517574562, 1.15190312990417, -0.0989611768448433], [-0.0529716355144438, -0.0980434501171241, 1.15107367264116]]. Steps: v = INSET @ rgb_lin; v = clip(log2(max(v,1e-10)), -12.47393, 4.026069); v = (v + 12.47393)/16.5 (the log range is exactly 16.5 stops, -10 to +6.5 stops about 0.18); v = poly(v), poly(x) = 15.5x^6 - 40.14x^5 + 31.96x^4 - 6.868x^3 + 0.4298x^2 + 0.1191x - 0.00232 (mean sq. error 3.7e-6 vs the LUT curve [WRENSCH]); out = OUTSET @ v; the output is already display-encoded (about gamma 2.2); linearise with ** 2.2 only if you need linear. [WRENSCH][AGX]
Check: 18 % grey -> 127 (calc, this recipe); lin 16.3 (+6.5 stops) -> 255.
Warning: this approximates the ORIGINAL AgX. Blender 4.x/5.x ships Eary Chow's version: rotate+inset primaries on E-Gamut/Rec.2020, a sigmoid with pivot 0.18, slope 2.4, toe/shoulder exponents 1.5, hue-angle restoration, baked into 57^3 .cube LUTs (AgX_Base_sRGB.cube, tetrahedral interpolation, then power 2.4 encode) [BL-CFG42][BL-LUT][AGX-GEN]. For an exact match use PyOpenColorIO with Blender's config.ocio, or run the numpy generator AgX_LUT_Gen (needs colour-science). Filament/three.js give a Rec.2020-based analytic approximation of this (inset 0.8566/0.1373/0.1119..., same -12.47393..4.026069 range) [THREE][FILAMENT-C]. How closely any approximation matches Blender's cube is unverified.
Khronos PBR Neutral (numpy-ready from the GLSL [KH-GLSL]): x = min(rgb); offset = x - 6.25x^2 if x < 0.08 else 0.04; c = rgb - offset; peak = max(c); if peak < 0.76 return c; d = 0.24; newPeak = 1 - d*d/(peak + d - 0.76); c *= newPeak/peak; g = 1 - 1/(0.15*(peak - newPeak) + 1); return mix(c, newPeak, g). Input linear Rec.709, output linear Rec.709 in [0,1], then apply sRGB OETF. Exactly invertible, 1:1, no hue shift (works in the plane of colour and white axis); per-channel guarantee 0.08-0.8 [KH-README].

- AgX (Blender default since 4.0 [BL-40]). Preserves: smooth highlight roll-off over 16.5 stops, no hue skews, highlights go to white like film/camera [BL-DOC][BL-40][DT-AGX]. Weakness for interiors: desaturates, even mid-tones (calc: green (0.1,0.3,0.1) gives (103,152,103) vs plain sRGB (89,149,89)), so painted walls look slightly muted; sunlit exteriors at +8-10 stops still clip. Verdict: best all-round default for a photographic interior with windows and lamps; accept the muted base colours or grade them.
- Khronos PBR Neutral. Preserves: base colours exactly in the 0.08-0.8 range under white light (strictly assuming the renderer adds 4 % specular; hence 18 % grey maps to 105, not 118 (calc)); no hue shift; saturated colours remain reachable [KH-README][KH-MV]. Weakness: designed for well-exposed product shots where HDR is limited to small speculars [BL-DOC]; compresses from 0.8 lin and reaches white by about +3 stops (1.44 lin -> 248), so bright windows and lamp pools blow out quickly and the roll-off has little room; shadows darken (calc: 0.0112 lin -> 3 vs 27 plain). Verdict: use for colour-faithful swatches/product views, not as the main look for a daylit interior.
- ACES 2.0 (Blender 5.0 view [BL-50]). Preserves: hue across exposure, gentler roll-off, lower mid-tone contrast than ACES 1, robust gamut mapping that reduces clipping artefacts [ACES2][ACES-R]. Weakness: chroma compression can look strongly desaturating to some practitioners (community threads, unverified) and it is tuned for cinema-style viewing (unverified); ACES 1.x lost saturation [KH-MV] and ACES 2 is explicitly meant to fix its hue/clipping behaviour [ACES2][ACES-R]. Verdict: valid alternative if an ACES pipeline is required; not clearly better than AgX for a single still.
- Filmic (Blender <= 3.x default; "deprecated, superseded by AgX which improves handling of saturated colors" [BL-DOC]). Preserves: wide dynamic range, pleasant contrast. Weakness: Blender says AgX gives "better color handling in over-exposed areas compared to Filmic. In particular bright colors go towards white, similar to real cameras" [BL-40]; Filmic is a per-channel sigmoid, the class of mapping that produces notorious-six skews [N6] (my inference, not a Blender statement). Verdict: legacy; only for comparison.
- "Which keeps base colours closest": PBR Neutral (by design, 0.08-0.8). "Which handles high-DR interiors with windows best": AgX (longest roll-off, no hue skew), with ACES 2.0 next. None can show a sunlit exterior and a lit interior at their true ratio (see EX2).

## Surprises worth knowing
- Blender's AgX is not Troy's original any more (it is Eary Chow's LUT-based re-design); popular numpy/GLSL "AgX" snippets are approximations.
- PBR Neutral subtracts 0.04: plain matte walls with no specular layer come out about 4 % darker and slightly more saturated than their base colour.
- Home interiors are EV 5-7 vs sunlit exteriors EV 15: 8-10 stops. With one global curve the window will be white; that is correct, not a bug.
- Even with only lamps on, D is about 0.8, so rooms should look warm, not orange.

## Sources (deduplicated)
[KH-README] https://github.com/KhronosGroup/ToneMapping/blob/main/PBR_Neutral/README.md
[KH-GLSL] https://raw.githubusercontent.com/KhronosGroup/ToneMapping/main/PBR_Neutral/pbrNeutral.glsl
[KH-MV] https://modelviewer.dev/examples/tone-mapping (Khronos PBR Neutral write-up by its author)
[AGX] https://github.com/sobotka/AgX (config.ocio, LUTs); explanations: https://github.com/sobotka/AgX-S2O3
[AGX-E] https://github.com/EaryChow/AgX ; [AGX-GEN] https://github.com/EaryChow/AgX_LUT_Gen/blob/main/AgXBaseRec2020.py
[BL-CFG42] https://projects.blender.org/blender/blender/src/branch/blender-v4.2-release/release/datafiles/colormanagement/config.ocio ; main: https://projects.blender.org/blender/blender/src/branch/main/release/datafiles/colormanagement/config.ocio
[BL-LUT] https://projects.blender.org/blender/blender/src/branch/blender-v4.2-release/release/datafiles/colormanagement/luts/AgX_Base_sRGB.cube
[BL-DOC] https://docs.blender.org/manual/en/4.5/render/color_management.html
[BL-40] https://developer.blender.org/docs/release_notes/4.0/color_management/ ; [BL-50] https://developer.blender.org/docs/release_notes/5.0/color_management/ ; AgX PR https://projects.blender.org/blender/blender/pulls/106355
[WRENSCH] https://iolite-engine.com/blog_posts/minimal_agx_implementation (MIT licence, polynomial AgX)
[THREE] https://github.com/mrdoob/three.js/blob/dev/src/renderers/shaders/ShaderChunk/tonemapping_pars_fragment.glsl.js ; [FILAMENT-C] https://github.com/google/filament/blob/main/filament/src/ToneMapper.cpp
[N6] https://community.acescentral.com/t/about-issues-and-terminology/3501/8 (definition of the notorious six); [DT-AGX] https://docs.darktable.org/usermanual/5.6/en/module-reference/processing-modules/agx/
[ACES2] https://docs.acescentral.com/background/about-aces-2/ ; [ACES-R] https://docs.acescentral.com/background/about-rendering/
[CAM02] https://en.wikipedia.org/wiki/CIECAM02 ; [CAM16-SRC] https://github.com/colour-science/colour/blob/develop/colour/appearance/cam16.py (line "D = F*(1-(1/3.6)*exp((-L_A-42)/92))") ; [CAT-DS] https://github.com/colour-science/colour/blob/develop/colour/adaptation/datasets/cat.py ; CAM16 paper: Li et al. 2017, doi:10.1002/col.22131 ; chromatic adaptation overview https://en.wikipedia.org/wiki/Chromatic_adaptation
[FIL] https://google.github.io/filament/Filament.html (F0 table, albedo ranges, light units, sun/sky illuminance, colour temperature, EV)
[UE-PBM] https://dev.epicgames.com/documentation/en-us/unreal-engine/physically-based-materials-in-unreal-engine
[UNITY-BP] https://docs.unity3d.com/Manual/BestPracticeMakingBelievableVisuals5.html
[SUBST] https://www.adobe.com/learn/substance-3d-designer/web/the-pbr-guide-part-2 (Substance PBR guide part 2; read via fetch tool)
[LUX] https://en.wikipedia.org/wiki/Lux ; [CT] https://en.wikipedia.org/wiki/Color_temperature ; [GOLD] https://en.wikipedia.org/wiki/Golden_hour_(photography) ; [BLUE] https://en.wikipedia.org/wiki/Blue_hour
[EV] https://en.wikipedia.org/wiki/Exposure_value ; [S16] https://en.wikipedia.org/wiki/Sunny_16_rule ; [MG] https://en.wikipedia.org/wiki/Middle_gray ; [DF] https://en.wikipedia.org/wiki/Daylight_factor
[PEN] https://en.wikipedia.org/wiki/Umbra,_penumbra_and_antumbra ; [SUN] https://en.wikipedia.org/wiki/Sun ; [AO] https://en.wikipedia.org/wiki/Ambient_occlusion ; [FRES] https://en.wikipedia.org/wiki/Fresnel_equations ; [INV] https://en.wikipedia.org/wiki/Inverse-square_law ; [BLEED] https://en.wikipedia.org/wiki/Color_bleeding_(computer_graphics) ; [SRGB] https://en.wikipedia.org/wiki/SRGB
[HUNT] https://en.wikipedia.org/wiki/Hunt_effect ; [PURK] https://en.wikipedia.org/wiki/Purkinje_effect
[FLOAT] https://en.wikipedia.org/wiki/Float_glass ; [MIRROR] https://en.wikipedia.org/wiki/Mirror ; [GLASS-G] https://www.guardianglass.com/ap/en/our-glass/guardian-clear/clear (3 mm clear VT 90 %; Vitro 90 % at 3 mm, 89 % at 6 mm: https://www.vitroglazings.com/media/rnff0xlj/vitro-clear-technical-pds.pdf, found via search, not opened)
[BL-TRANSL] https://docs.blender.org/manual/en/4.5/render/shader_nodes/shader/translucent.html
[BL-NOISE] https://docs.blender.org/manual/en/4.5/render/cycles/optimizations/reducing_noise.html ; [BL-LP] https://docs.blender.org/manual/en/4.5/render/cycles/render_settings/light_paths.html (Clamping) ; [BL-SAMP] https://docs.blender.org/manual/en/4.5/render/cycles/render_settings/sampling.html
[OIDN] https://www.openimagedenoise.org/documentation.html (albedo/normal guide images, prefiltering)
[LOGL] https://learnopengl.com/Advanced-Lighting/Shadows/Shadow-Mapping (shadow acne, peter panning)
[BAND] https://en.wikipedia.org/wiki/Colour_banding
[LEAK] https://novedge.com/blogs/design-news/v-ray-tip-diagnosing-and-eliminating-light-leaks-in-v-ray-renders (vendor blog; community-level source)
[HDRSOFT] https://www.hdrsoft.com/real-estate/photographing-interiors-in-mixed-lighting.html ; [DPS-MIX] https://digital-photography-school.com/photographing-mixed-lighting-interiors/ (photography practice, not standards)
