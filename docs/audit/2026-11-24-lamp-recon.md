# What surrounds each lamp's light (24 Nov 2026)

Evidence for the Phase 2 Plan 4 design (`docs/superpowers/specs/2026-11-24-phase2-plan4-lamps-white-design.md`). Read-only
analysis of the comparison packages of the run of 23 Nov (`plugin/build/windows-out/compare/<case>/scene.sh3d_render.json`
and `scene.glb`, exporter 0.3.0). Scripts: `docs/audit/lamp-recon/recon.py` (per case: `python -I recon.py <case> <out>`,
with `render-core/.venv/bin/python`) and `analyze.py` (classes and totals). Suhayb's own home was analysed too; its numbers
stay off git (it has 26 sources of the same kinds; they are counted in the conversation of 24 Nov, not here).

## Method

For each `lights.point[]` entry (a SH3D light source exported as an invisible LuxCore sphere light), the primitives of the
light's own nodes (`objects[].nodes` of its `objectId`) are its lamp body. 200 rays on a Fibonacci sphere from the source
centre are cast against the lamp body's own triangles (two-sided); each ray records what it hits first: nothing, glass
(`KHR_materials_transmission`) or alpha below 1, or opaque. A bulb or socket mesh within 5 mm of the source (the source
sits on it) is skipped for the classes. Also: the nearest own triangle against `radius_m` (would a visible sphere of that
radius poke through?), and from the package camera whether the source is in view and whether the segment to it is blocked.
No transform was needed: 113 of 115 sources with a body (all five homes) lie inside their lamp's bounding box; the other
two are candle flames 1.1 and 1.7 cm above the candle.

## Classes (the four golden homes: 104 sources, 91 with a body)

| Class | Rule (share of 200 rays) | Sources | Radius pokes through |
| --- | --- | --- | --- |
| No body | the light has no triangles (invisible "light source" pieces) | 13 | (7 of all 15 with no body would poke into other furniture: a Christmas tree, cabinets) |
| Bare | miss ≥ 0.80 (candles) | 3 | 0 |
| Hood | miss 0.50–0.64, opaque 0.37–0.39 | 6 | 0 |
| Open opaque shade | opaque 0.46–0.83, miss 0.17–0.54; open at the bottom (mean miss up / side / down 0.12 / 0.14 / 0.79) | 14 | 3 |
| Nearly closed opaque | opaque 0.915, miss 0.085 (top only); all Alps Hotel's "Lamp" | 17 | 17 |
| Inside glass | glass ≥ 0.50, miss ≤ 0.05 (median hit 2.0–9.4 cm) | 23 | 18 |
| Glass plus opaque | glass 0.43–0.55, opaque 0.40–0.43, miss 0.15–0.17 (wall uplights) | 28 | 12 |

The thresholds are the analysis's own; few sources sit near a boundary. Per home: Example7 (26) 3 none, 6 hood, 8 glass plus
opaque (wall uplights), 9 glass (hanging light 0.97 glass, fluorescent strip 0.99, porch light 0.55); Modern Flat (11) 4
none, 4 glass plus opaque, 2 glass, 1 desk-lamp shade; Tiny Flat (3) one pendant of 33,740 triangles whose sources sit
0.0–0.1 mm from a 4.8 cm bulb mesh (skipping it: opaque 0.80, miss 0.20 downward); Alps Hotel (64) 6 none, 3 bare, 12
glass, 16 glass plus opaque, 10 open shades (6 white pendants, radius 0.1 m), 17 nearly closed.

## Materials

71 distinct lamp-body materials in the five homes: 56 lit opaque, 13 glass, 2 textured. None has a glTF material name, an
emissive factor, alpha below 1, `BLEND`, the mirror or the unlit kind. Glass: transmission 1, grey base colours 0.55–1.0
(linear). The first-hit materials of the 40 shade, hood and nearly closed sources (all five homes): all lit opaque,
untextured, alpha 1: 29 light (white 1.0, greys 0.646 and 0.716, cream, yellow-green), 5 mid (dark reds), 6 black 0.004.
**Names cannot tell a bulb from a shade; only geometry can.** In 3 sources the source sits on a bulb surface rather than at
its centre.

## What the cameras see

Of the golden homes' 104 sources, 75 lie in the camera's view; the camera sees the source centre directly for 5 (Example7
1, Modern Flat 4: 2 bare, 2 glass-fronted uplights), and at least one of 24 points on the lamp body for 19 (Alps Hotel 16,
Modern Flat 2, Example7 1). Most in-view sources are hidden by walls, windows and furniture (Alps Hotel's camera is an aerial
view from outside). So the golden cameras show few lamps: judging lamps needs cameras aimed at them.

## Also seen (SH3D 7.6.1 source)

SunFlow draws these lamps with invisible sphere lights too (`SphereLightWithNoRepresentation`,
`vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/j3d/PhotoRenderer.java:1533-1539`; power `5 P² / r²`, PR:1423); its
lamps look lit because the wall next to each one burns out to white. Lamps with light-source material names emit from
those shapes and are drawn (PR:1216-1223, PR:788-790); our exporter writes them as `lights.mesh[]` (Modern Flat 11, Tiny
Flat 15 entries). SH3D has no colour-temperature field; the catalog's lamps are tinted: "White light source" `#BBBBBB`,
"Halogen" `#BBAF96`, "Incandescent" `#BB9854`, "Pendant lamp" `#AA9770` (`io/DefaultFurnitureCatalog.properties:955, 981,
1007, 1202`).
