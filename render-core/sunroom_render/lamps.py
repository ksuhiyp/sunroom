# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Plans what each point light becomes, from the lamp's own body (AC-11-4; docs/superpowers/specs/2026-11-24-phase2-plan4-
lamps-white-design.md section 5.1).

Pure geometry, no LuxCore: for each `lights.point[]` entry that emits, `lamps.rays` fixed directions (a Fibonacci sphere:
the lamp recon's, docs/audit/lamp-recon/recon.py) are cast from the source against the primitives of the light's own
object (`objects[].nodes`), and the first hit of each ray says what surrounds the light:

- `miss`, `glass`, `opaque`: the shares of rays that leave the body, hit glass first, or hit anything else first. A
  primitive the source sits on (its nearest triangle closer than `lamps.sitsOnMax_m`: a bulb or socket) is left out of the
  casting and of the distance `d` to the body, as the recon did.
- **Glass** is what the renderer draws as glass (materials.material_props): `KHR_materials_transmission` above 0, no readable
  base-colour texture, not a mirror. A ray that hits glass first goes on through every further surface of the body (hits
  closer than `STEP_M` are one surface); it passes what the glass lets through, the product of the glass's base colour `kt`
  per channel, until it leaves the body, and passes nothing when it meets an opaque part. `passed` is the mean of that over
  all rays.
- **Kind** (the Choices table of the Plan 4 plan): `miss` >= `lamps.bareMissMin` is a bulb; else `glass` >= `lamps.coverGlassMin`
  a cover; else a body is a bulb; no body at all (no object, no triangles) is none, an invisible sphere light as before. A
  source at 0 W or black is `off`: nothing at all.
- **Cover**: the glass primitives that at least `lamps.coverPrimitiveShareMin` of the rays hit first, and any glass primitive the
  source sits on. A lamp object has one cover, of all its covered sources, and a glass primitive belongs to one cover. Its
  colour is the sources' watts in their colours times what gets out today: `passed` plus the rays that miss. These are
  the first hits, for tools: what glows is planned by `plan_glows`, below.
- **Bulb**: a mesh the source sits on, glass or opaque, is the bulb when `lamps.sitsOnGlows` and the mesh is bulb-sized: the
  half diagonal of its bounding box (`_bounding_radius`) at most `lamps.bulbMeshRadiusFactor` x the light's `radius_m` (it
  emits the source's watts, and no sphere is added; a light of radius 0 has no such mesh). A mesh the source sits on that is
  not the bulb (with `sitsOnGlows` 0, or a shade or globe larger than a bulb) stays as drawn. When none of the meshes it sits
  on is the bulb, the sphere bulb has the radius `lamps.bulbMinRadius_m` only, so it reaches out of them by no more than the
  floor; when one is, no sphere is added, and a larger mesh it also sits on stays as drawn. Without a mesh it sits on, the
  bulb is a sphere of radius max(`lamps.bulbMinRadius_m`, min(`radius_m`, `lamps.bulbFraction` x d)), so it stays inside its body.

The plan never changes the package.

**The glow** (`plan_glows`; Plan 4 spec section 12, "keep-archglow", Suhayb's pick of 24 Nov 2026): every source keeps its
sphere light, so the room is lit as before; the lamp's own glass is drawn as before and also glows, for the camera only.
A cover glows on the glass its light *leaves* through, not the glass it meets first: its sources cast the same rays
through the body, a ray that crosses only glass gives the primitive it leaves by its watts times what the glass passes, a
ray that meets an opaque part first bounces off it (`lamps.coverBounceRays` rays), and a glass primitive that at least
`lamps.coverPrimitiveShareMin` of the watts leave through glows on its exit triangles (`Glow`). A bulb-sized mesh a bulb-kind
source sits on (`SourcePlan.bulb_mesh`: its bounding radius at most `lamps.bulbMeshRadiusFactor` x `radius_m`) glows, all of it,
with the source's watts; a primitive glows once. Nothing is re-wound: the scene loader keeps
the glowing triangles' winding, normals and UVs as the package has them, and takes the sphere bulb's radius (`bulb_radius_m`,
drawn with `icosphere`).

**Stop-glass** (Plan 6 spec section 6.1): a glowing cover's glass is drawn as `materials.stop_glass_props`, glass at an index of 1
that stops every camera ray, so it shows its glow at the full `planned_radiance`; a shadow ray meets it as it met the
archglass it replaces, passing `shadow_factor` of its `kt` (`Glow.shadow_factor`, worked out here in planning for each
glow: `archglass_shadow_transmission` of each glowing triangle, weighted by the solid angle it subtends at the cover's
source), so the room is lit as before.

**Inner glows** (Plan 6 spec section 6.3, `_inner_glows`): a glow is hidden from every bounced ray, and a camera ray that has
crossed a glowing glass is one, so a glow seen only through another glowing glass of its lamp (a bulb inside a glowing shade)
would show dark. For each source of a cover, the glows its planning rays leave through: where a source has two or more, every
one but the largest by glowing area is `Glow.inner`, and the scene loader lets an inner glow be seen after a specular
bounce. A bulb mesh is never inner.
"""
from collections.abc import Sequence
from dataclasses import dataclass, replace

import numpy as np

from sunroom_render.config import load_config
from sunroom_render.contract import Package
from sunroom_render.glb import Gltf, area
from sunroom_render.materials import DEFAULT_IOR, capped_base_colour, decode_image, drawn_as_glass

NONE, COVER, BULB = "none", "cover", "bulb"  # what a source becomes: an invisible sphere light, glowing glass, a bulb

# `detail_class`, for tools only: the recon's classes; their boundaries are `lamps.insideGlassMin` (a cover whose glass share
# is at least this is inside glass, else glass plus opaque), `lamps.bareMissMin` and `lamps.openShadeMissMin` (a bulb whose
# miss share is at least this is an open shade or hood, else nearly closed) of config/tunables.json
INSIDE_GLASS, GLASS_PLUS_OPAQUE, BARE, OPEN_SHADE, NEARLY_CLOSED = (
    "inside glass", "glass plus opaque", "bare", "open shade or hood", "nearly closed")

STEP_M = 1e-6  # a ray goes on 1 micron past a glass hit: hits closer together than this are one surface (a shared edge)
_T_MIN = 1e-6  # a surface this close to the source along a ray is not hit (the recon's `tmin`)
_BARYCENTRIC_SLACK = 1e-7  # the recon's tolerance on a hit's barycentric coordinates
_PARALLEL_DET = 1e-14  # a ray this parallel to a triangle's plane misses it
_CONE_SLACK = 1e-5  # the cone a triangle spans round its axis is widened by this much of cosine: never miss a ray (float32)
_CONE_WIDE = 0.05  # a triangle whose cone is wider than acos of this (about 87 degrees) is tested against every ray
_CHUNK = 4000  # triangles per block of the ray-triangle test
BOUNCE_OFFSET_M = 1e-5  # a reflector's bounce rays start this far off the opaque part, on the source's side (the spike's)
_CLUSTER = 32  # triangles per box of the many-origin ray test (`_hits_from`)
_BOX_PAD = 1e-6  # each box is this much larger all round, so a ray along a face never slips between two
_PAIRS = 1_000_000  # ray-box pairs per block of `_hits_from`
_BIN_SLACK = 1e-6  # radians added to each cone's angle when it is binned (`_hits_binned`)


@dataclass(frozen=True)
class SourcePlan:
    index: int  # into lights.point
    kind: str  # NONE, COVER or BULB
    off: bool  # 0 W or black: nothing at all, as today
    miss: float  # first-hit shares of the rays, sits-on primitives skipped: they leave the body ...
    glass: float  # ... hit glass first ...
    opaque: float  # ... or anything else
    passed: tuple[float, float, float]  # per channel, the mean over all rays of the product of kt for glass-first rays
    cover: tuple[int, ...]  # primitive indices of the glass this source covers (kind COVER)
    sits_on: tuple[int, ...]  # primitives the source sits on
    bulb_mesh: tuple[int, ...]  # the sits-on primitives, glass or opaque, that emit as the bulb: bulb-sized (kind BULB, `sitsOnGlows`)
    bulb_radius_m: float | None  # the sphere bulb's radius (kind BULB without `bulb_mesh`)
    nearest_m: float | None  # d: the distance to the nearest triangle of the body, sits-on primitives left out


@dataclass(frozen=True)
class Cover:
    object_id: str
    primitives: tuple[int, ...]  # the glass that glows, ascending
    sources: tuple[int, ...]  # indices into lights.point, ascending
    power_W: float  # the sum of its sources'
    colour: tuple[float, float, float]  # sum(power_W x color x (passed + miss)) / power_W
    centre: tuple[float, float, float]  # the power-weighted source position


@dataclass(frozen=True, eq=False)
class Glow:
    """What of one primitive of a lamp that is on glows (Plan 4 spec section 12, "keep-archglow"): its triangles
    `triangles` (local indices into its `indices`, ascending), glowing `power_W` watts in `colour` (not normalised), the
    light that leaves through them today. The scene loader keeps the package's winding, vertex normals and UVs on them
    (`shadow_factor` is worked out on the winding and normals) and adds that emission, for the camera only and from both
    sides; glass that `material_props` draws as glass becomes stop-glass (`materials.stop_glass_props`), and anything else is
    drawn with its own material. The glow lights nothing, and the sources' sphere lights still light the room."""
    primitive: int
    triangles: np.ndarray
    power_W: float
    colour: tuple[float, float, float]
    sources: tuple[int, ...]  # indices into lights.point of the sources whose light it shows, ascending
    bulb: bool  # a mesh bulb-kind sources sit on (`SourcePlan.bulb_mesh`), else the glass of a cover
    # The share of what its kt a shadow ray from the room towards the sources passes through the archglass it replaces
    # (`shadow_factor`, at the cover's centre, with the glass's IOR); 1 for a bulb mesh, which has no side to weigh
    shadow_factor: float = 1.0
    # The camera sees it only through another glowing glass of its lamp (Plan 6 spec section 6.3, `_inner_glows`): the scene
    # loader lets a camera ray that has crossed that glass see it. Never a bulb mesh.
    inner: bool = False

    def __eq__(self, other):
        return (isinstance(other, Glow)
                and (self.primitive, self.power_W, self.colour, self.sources, self.bulb, self.shadow_factor, self.inner)
                == (other.primitive, other.power_W, other.colour, other.sources, other.bulb, other.shadow_factor, other.inner)
                and np.array_equal(self.triangles, other.triangles))


def fib_sphere(n: int) -> np.ndarray:
    """`n` unit directions spread evenly over the sphere (a Fibonacci spiral, from the top pole down): the recon's."""
    i = np.arange(n) + 0.5
    z = 1 - 2 * i / n
    phi = np.pi * (1 + 5 ** 0.5) * i
    r = np.sqrt(1 - z * z)
    return np.stack([r * np.cos(phi), r * np.sin(phi), z], 1)


def plan_lamps(pkg: Package, tunables: dict) -> tuple[list[SourcePlan], list[Cover]]:
    """One `SourcePlan` per `lights.point[]` entry, in order, and one `Cover` per lamp object that has covered sources, in the
    order of their first source. `tunables` is the config's tunables (its `lamps` block); `pkg` is read only."""
    settings = tunables["lamps"]
    lights = pkg.render["lights"].get("point", [])
    world = _World(pkg, tunables)
    plans = [_plan_source(i, light, world, settings) for i, light in enumerate(lights)]
    return _covers(plans, lights)


def detail_class(plan: SourcePlan, tunables: dict | None = None) -> str:
    """The finer class of a source, for tools (reports and the lamp cases; the scene is built from `kind` alone): `INSIDE_GLASS`
    (a cover with glass >= `lamps.insideGlassMin`), `GLASS_PLUS_OPAQUE` (a cover with less), `BARE` (a bulb with miss >=
    `lamps.bareMissMin`), `OPEN_SHADE` (a bulb with miss >= `lamps.openShadeMissMin`), `NEARLY_CLOSED` (a bulb with less) or
    `NONE`. `tunables` defaults to the config's."""
    settings = (tunables or load_config().tunables)["lamps"]
    if plan.kind == COVER:
        return INSIDE_GLASS if plan.glass >= settings["insideGlassMin"] else GLASS_PLUS_OPAQUE
    if plan.kind != BULB:
        return NONE
    if plan.miss >= settings["bareMissMin"]:
        return BARE
    return OPEN_SHADE if plan.miss >= settings["openShadeMissMin"] else NEARLY_CLOSED


def plan_glows(pkg: Package, plans: list[SourcePlan], covers: list[Cover], tunables: dict) -> list[Glow]:
    """The glows of what `plan_lamps` planned (`pkg` is read only), one per primitive at most: first the meshes bulb-kind
    sources sit on (`SourcePlan.bulb_mesh`: each source's watts in its colour, split over its meshes by area, summed where
    two sources sit on one mesh), then, cover by cover, the glass its sources' light leaves through (`_cover_glows`), less
    any primitive that glows already (a bulb mesh, or glass an earlier cover claimed). A sphere bulb (`bulb_radius_m`) is
    no glow: the scene loader draws it with `icosphere`."""
    settings = tunables["lamps"]
    lights = pkg.render["lights"].get("point", [])
    world = _World(pkg, tunables)
    glows = _bulb_glows(plans, lights, world)
    taken = {glow.primitive for glow in glows}
    for cover in covers:
        for glow in _cover_glows(cover, plans, lights, world, settings):
            if glow.primitive not in taken:
                glows.append(glow)
                taken.add(glow.primitive)
    return glows


def icosphere(centre, radius: float, subdivisions: int) -> tuple[np.ndarray, np.ndarray]:
    """(positions (N, 3) float32, indices (M, 3) uint32) of a closed sphere of `radius` round `centre`, an icosahedron
    subdivided `subdivisions` times (20 x 4^n triangles), wound to face outward; every vertex lies on the sphere."""
    t = (1 + 5 ** 0.5) / 2
    vertices = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t),
                (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
    faces = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6),
             (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10),
             (8, 6, 7), (9, 8, 1)]
    points = [np.array(v, dtype=np.float64) / np.linalg.norm(v) for v in vertices]
    for _ in range(int(subdivisions)):
        middles: dict[tuple[int, int], int] = {}

        def middle(a: int, b: int) -> int:
            key = (min(a, b), max(a, b))
            if key not in middles:
                point = points[a] + points[b]
                points.append(point / np.linalg.norm(point))
                middles[key] = len(points) - 1
            return middles[key]

        finer = []
        for a, b, c in faces:
            ab, bc, ca = middle(a, b), middle(b, c), middle(c, a)
            finer += [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]
        faces = finer
    positions = np.asarray(centre, dtype=np.float64) + float(radius) * np.array(points)
    return positions.astype(np.float32), np.array(faces, dtype=np.uint32)


def planned_radiance(colour: Sequence[float], power_W: float, area_m2: float, efficacy: float) -> np.ndarray:
    """The radiance per channel a glow of `power_W` watts in `colour` (not normalised) over `area_m2` shows when it is drawn as
    it is planned, LuxCore's for an emission of that power (`materials.emission_props`; the camera-only glow's two-sided map
    is at `GLOW_MAP_GAIN`, which gives the one-sided radiance back): colour x power_W x `efficacy` / (pi x area). `efficacy` is
    lm/W, `lightUnits.luminousEfficacy_lm_per_W`. A sphere bulb's area is 4 pi r^2. [TH-54] is measured against it."""
    return np.asarray(colour, dtype=np.float64) * float(power_W) * float(efficacy) / (np.pi * float(area_m2))


def _dielectric_fresnel(ior: float, cos_i: np.ndarray) -> np.ndarray:
    """The unpolarised Fresnel reflectance of a ray arriving at `cos_i` (>= 0) from outside (index 1) on a surface of index `ior`;
    1 where it would be total reflection (only `ior` below 1)."""
    sin_t2 = (1.0 - cos_i * cos_i) / (ior * ior)
    reflectance = np.ones_like(cos_i)
    through = sin_t2 < 1.0
    c = cos_i[through]
    cos_t = np.sqrt(1.0 - sin_t2[through])
    parallel = (cos_t - ior * c) / (cos_t + ior * c)
    perpendicular = (c - ior * cos_t) / (c + ior * cos_t)
    reflectance[through] = (parallel * parallel + perpendicular * perpendicular) / 2.0
    return reflectance


def _archglass_shadow_transmission(ior: float, cos_theta: np.ndarray) -> np.ndarray:
    """`archglass_shadow_transmission` for an array of cosines."""
    back = np.clip(cos_theta, -1.0, 0.0)  # the Fresnel term is only worked out for the back side (cos_theta <= 0)
    c_e = _dielectric_fresnel(ior, -back)
    return np.where(cos_theta > 0.0, 1.0, 1.0 - (1.0 + (1.0 - c_e) ** 2) * c_e)


def archglass_shadow_transmission(ior: float, cos_theta: float) -> float:
    """The share of its `kt` that LuxCore's archglass passes of a shadow ray (`ArchGlassMaterial_EvalSpecularTransmission`, on
    average over the samples; the spike's `arch_trans_factor`, docs/audit/lamps-lit/stop-glass/analyse_glows.py): 1 when the
    ray arrives on the side the shading normal faces (`cos_theta` above 0, the cosine between that normal and the direction
    from the surface to where the ray comes from), else 1 - (1 + (1 - c_e)^2) c_e, c_e the dielectric Fresnel term at `ior`
    for -`cos_theta` (0.911 at normal incidence for IOR 1.55)."""
    return float(_archglass_shadow_transmission(float(ior), np.asarray([cos_theta], dtype=np.float64))[0])


def shadow_factor(tris: np.ndarray, normals: np.ndarray | None, source: np.ndarray, ior: float) -> float:
    """f of a glow: the share of its `kt` a shadow ray from the room towards `source` passes through the archglass of index `ior`
    that drew these triangles (`tris` (T, 3, 3), in the order of their corners; `normals` the (T, 3, 3) vertex normals of those
    corners, or None when the glass has none and its winding gives the side). Per triangle, `archglass_shadow_transmission` of
    the cosine between its shading normal (the sum of its corners' normals, or the winding's) and (centroid - source) / the
    distance, which is the direction the shadow ray comes from; the mean over the triangles weighted by the solid angle each
    subtends at `source`, area x |cos of the winding's normal with that direction| / distance^2. A triangle with no area, or
    whose centroid is the source, has no weight, and when none has any (nothing subtends a solid angle) f is 1: nothing is
    divided by zero. Almost all lamp glass faces away from its light, so f is mostly 1 (the spike's: 1.000 on all but three of
    Example7's glows, 0.9865 on two and 0.9948 on one); a glass modelled inside out has f about 0.911."""
    tris = np.asarray(tris, dtype=np.float64)
    source = np.asarray(source, dtype=np.float64)
    if not len(tris):
        return 1.0
    cross = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    twice_area = np.linalg.norm(cross, axis=1)
    away = tris.mean(axis=1) - source
    distance = np.linalg.norm(away, axis=1)
    kept = (twice_area > 0) & (distance > 0)
    if not kept.any():
        return 1.0
    geometric = cross[kept] / twice_area[kept, None]
    direction = away[kept] / distance[kept, None]
    shading = geometric
    if normals is not None:
        summed = np.asarray(normals, dtype=np.float64)[kept].sum(axis=1)
        length = np.linalg.norm(summed, axis=1)
        has_normal = length > 0
        shading = geometric.copy()
        shading[has_normal] = summed[has_normal] / length[has_normal, None]  # a triangle whose normals cancel keeps its winding's
    weight = 0.5 * twice_area[kept] * np.abs((geometric * direction).sum(axis=1)) / (distance[kept] ** 2)
    total = weight.sum()
    if not total > 0:
        return 1.0
    factor = _archglass_shadow_transmission(float(ior), (shading * direction).sum(axis=1))
    return float((factor * weight).sum() / total)


# -- the world: primitives, materials, objects ---------------------------------------------------------------------------

class _World:
    """The package read once for all its lamps: primitives by node, which materials are glass, each lamp object's body.
    `tunables` is the config's (`materials.albedoCap`, for `albedo`)."""

    def __init__(self, pkg: Package, tunables: dict):
        self.tunables = tunables
        self.gltf: Gltf = pkg.gltf
        self.materials = self.gltf.json.get("materials", [])
        self.objects: dict[str, dict] = {}
        for obj in pkg.render.get("objects", []):
            self.objects.setdefault(obj["id"], obj)
        self.by_node: dict[int, list[int]] = {}
        for i, prim in enumerate(self.gltf.primitives):
            self.by_node.setdefault(prim.node, []).append(i)
        self._glass: dict[int | None, tuple[float, float, float] | None] = {}
        self._peaks: dict[int | None, tuple[float, float, float] | None] = {}
        self._bodies: dict[str, "_Body | None"] = {}

    def kt(self, material: int | None) -> tuple[float, float, float] | None:
        """What a material the renderer draws as glass lets through per channel (`kt`, the base colour), or None when the
        renderer draws it as anything else (`materials.drawn_as_glass`, the rule `material_props` follows)."""
        if material not in self._glass:
            kt = None
            if material is not None and 0 <= material < len(self.materials):
                mat = self.materials[material]
                pbr = mat.get("pbrMetallicRoughness", {})
                if drawn_as_glass(mat, textured=self._texture_readable(pbr.get("baseColorTexture", {}).get("index"))):
                    colour = pbr.get("baseColorFactor", [1, 1, 1, 1])
                    kt = (float(colour[0]), float(colour[1]), float(colour[2]))
            self._glass[material] = kt
        return self._glass[material]

    def ior(self, material: int | None) -> float:
        """The index of refraction a material's glass is drawn with: its `KHR_materials_ior`, `materials.DEFAULT_IOR` when it
        names none (`material_props` reads it the same way)."""
        mat = self.materials[material] if material is not None and 0 <= material < len(self.materials) else {}
        return float(mat.get("extensions", {}).get("KHR_materials_ior", {}).get("ior", DEFAULT_IOR))

    def albedo(self, material: int | None) -> np.ndarray:
        """The base colour of a material (RGB, linear; glTF's default white for none) as the renderer draws it, the albedo
        cap included (`materials.capped_base_colour`, the function `material_props` reads it through; a texture counts by its
        brightest texel, as there): what an opaque part of a lamp sends back of the light that falls on it, for the glow's
        reflector share. The cap off (1.0) leaves the colour factor as it is."""
        mat = self.materials[material] if material is not None and 0 <= material < len(self.materials) else {}
        index = mat.get("pbrMetallicRoughness", {}).get("baseColorTexture", {}).get("index")
        return np.asarray(capped_base_colour(mat, self._texture_peak(index), self.tunables), dtype=np.float64)

    def _texture_peak(self, index) -> tuple[float, float, float] | None:
        """The brightest texel per channel of a texture's image (`materials.decode_image`), None when the scene loader
        cannot use the image (it does not decode in full) or there is no such texture."""
        if index not in self._peaks:
            peak = None
            textures = self.gltf.json.get("textures", [])
            if isinstance(index, int) and 0 <= index < len(textures):
                source = textures[index].get("source")
                if isinstance(source, int) and 0 <= source < len(self.gltf.images):
                    decoded = decode_image(self.gltf.images[source])
                    peak = None if decoded is None else decoded[1]
            self._peaks[index] = peak
        return self._peaks[index]

    def _texture_readable(self, index) -> bool:
        """The scene loader's test for a texture it can use: its image decodes in full (`materials.decode_image`)."""
        return self._texture_peak(index) is not None

    def body(self, object_id: str) -> "_Body | None":
        """The triangles of the primitives of the lamp object's own nodes, or None when it has none (no such object, no
        mesh nodes, or only empty primitives)."""
        if object_id not in self._bodies:
            self._bodies[object_id] = self._build_body(object_id)
        return self._bodies[object_id]

    def _build_body(self, object_id: str) -> "_Body | None":
        obj = self.objects.get(object_id)
        if obj is None:
            return None
        primitives = sorted({i for node in obj["nodes"] for i in self.by_node.get(node, [])
                             if len(self.gltf.primitives[i].indices) > 0})
        if not primitives:
            return None
        parts = [self.gltf.primitives[i].positions[self.gltf.primitives[i].indices].astype(np.float64) for i in primitives]
        counts = np.array([len(part) for part in parts])
        return _Body(primitives=tuple(primitives), tris=np.concatenate(parts),
                     start=np.concatenate([[0], np.cumsum(counts)[:-1]]), owner=np.repeat(np.arange(len(parts)), counts),
                     kt=[self.kt(self.gltf.primitives[i].material) for i in primitives])


@dataclass
class _Body:
    primitives: tuple[int, ...]  # global primitive indices, ascending, each with at least one triangle
    tris: np.ndarray  # (T, 3, 3) the triangles of all of them, one primitive after the other
    start: np.ndarray  # (len(primitives),) where each primitive's triangles begin in `tris`
    owner: np.ndarray  # (T,) the position in `primitives` of each triangle's primitive
    kt: list  # per primitive: what its glass lets through per channel, or None when it is not glass


def _bounding_radius(tris: np.ndarray) -> float:
    """Half the diagonal of the axis-aligned bounding box of `tris` (T, 3, 3), in the units they are in (metres, world space,
    as `_Body.tris` holds them): the size of a mesh for the bulb-size check. 0 for no triangles."""
    if not len(tris):
        return 0.0
    points = tris.reshape(-1, 3)
    return float(0.5 * np.linalg.norm(points.max(axis=0) - points.min(axis=0)))


# -- planning one source -------------------------------------------------------------------------------------------------

def _unplanned(index: int, off: bool) -> SourcePlan:
    """A source that stays an invisible sphere light, or is off: nothing of a body is in its way."""
    return SourcePlan(index, NONE, off, 1.0, 0.0, 0.0, (0.0, 0.0, 0.0), (), (), (), None, None)


def _plan_source(index: int, light: dict, world: _World, settings: dict) -> SourcePlan:
    if not float(light["power_W"]) > 0 or not max(light["color"]) > 0:
        return _unplanned(index, off=True)
    body = world.body(light.get("objectId"))  # a light of no object (a hand-made package) has no body either
    if body is None:
        return _unplanned(index, off=False)

    source = np.asarray(light["position"], dtype=np.float64)
    nearest_per_triangle = _point_tri_dist(source, body.tris)
    nearest_per_primitive = np.minimum.reduceat(nearest_per_triangle, body.start)
    sits_on = nearest_per_primitive < settings["sitsOnMax_m"]
    others = ~sits_on[body.owner]  # the triangles that count: those of primitives the source does not sit on
    nearest = float(nearest_per_triangle[others].min()) if others.any() else None
    if nearest is not None and not np.isfinite(nearest):
        nearest = None

    rays = int(settings["rays"])
    miss, glass, opaque, passed, first_hits = _cast(source, fib_sphere(rays), body, others)
    cover = {body.primitives[k] for k, count in first_hits.items() if count / rays >= settings["coverPrimitiveShareMin"]}
    sits_on_glass = {body.primitives[k] for k in np.flatnonzero(sits_on) if body.kt[k] is not None}
    sits_on_meshes = tuple(body.primitives[k] for k in np.flatnonzero(sits_on))

    kind = BULB
    if miss < settings["bareMissMin"] and glass >= settings["coverGlassMin"] and cover:
        kind = COVER
        cover |= sits_on_glass  # a glass mesh the source sits on joins its cover
    else:
        cover = set()  # a bulb has no cover: the glass of its body stays plain glass
    bulb_mesh = ()  # an opaque cover's socket stays as drawn, and so does a mesh larger than a bulb
    if kind == BULB and settings["sitsOnGlows"]:
        largest_m = settings["bulbMeshRadiusFactor"] * float(light["radius_m"])  # a light of radius 0: no mesh is that small
        if largest_m > 0:
            bulb_mesh = tuple(body.primitives[k] for k in np.flatnonzero(sits_on)
                              if _bounding_radius(body.tris[body.owner == k]) <= largest_m)
    radius = None
    if kind == BULB and not bulb_mesh:
        if sits_on_meshes:  # it stays as drawn: a sphere on its surface may reach out of it by the floor only
            radius = float(settings["bulbMinRadius_m"])
        else:
            radius = float(light["radius_m"])
            if nearest is not None:
                radius = min(radius, settings["bulbFraction"] * nearest)
            radius = max(settings["bulbMinRadius_m"], radius)
    return SourcePlan(index, kind, False, miss, glass, opaque, passed, tuple(sorted(cover)),
                      sits_on_meshes, bulb_mesh, radius, nearest)


def _cast(source: np.ndarray, dirs: np.ndarray, body: _Body, others: np.ndarray):
    """Casts `dirs` from `source` against the triangles of `body` selected by `others`: (miss, glass, opaque, passed,
    first_hits), the shares of rays by what they hit first, the per-channel mean pass of glass-first rays, and for each
    glass primitive (as a position in `body.primitives`) how many rays hit it first."""
    n = len(dirs)
    tris, owner = body.tris[others], body.owner[others]
    ray, t, tri = _hits(source, dirs, tris) if len(tris) else (np.zeros(0, int), np.zeros(0), np.zeros(0, int))
    bounds = np.searchsorted(ray, np.arange(n + 1))
    misses = glass = opaque = 0
    passed = np.zeros(3)
    first_hits: dict[int, int] = {}
    for r in range(n):
        surfaces, last = [], -np.inf
        for k in range(bounds[r], bounds[r + 1]):
            if t[k] > last + STEP_M:  # hits within a micron of the last one are the same surface
                surfaces.append(owner[tri[k]])
                last = t[k]
        if not surfaces:
            misses += 1
        elif body.kt[surfaces[0]] is None:
            opaque += 1
        else:
            glass += 1
            first_hits[int(surfaces[0])] = first_hits.get(int(surfaces[0]), 0) + 1
            through = np.ones(3)
            for surface in surfaces:
                if body.kt[surface] is None:  # an opaque part in the way: nothing gets out
                    through = np.zeros(3)
                    break
                through = through * body.kt[surface]
            passed += through
    return misses / n, glass / n, opaque / n, tuple(float(c) for c in passed / n), first_hits


def _hits(origin: np.ndarray, dirs: np.ndarray, tris: np.ndarray):
    """Every hit of the rays from `origin` along `dirs` (R, 3) with `tris` (T, 3, 3), two-sided, nearer than `_T_MIN`
    dropped: arrays (ray, t, triangle) sorted by ray, then t, then triangle. The recon's Moeller-Trumbore test (`tri_hits`),
    run only on the pairs that can touch: a ray hits a triangle only if it lies in the cone the triangle spans from `origin`,
    which a cap round the cone's axis contains, so a ray is tested against the few triangles whose cap holds it (and against
    those that span too wide a cone for that), not against all, and rays that miss the body's bounding box are not cast."""
    lo, hi = tris.reshape(-1, 3).min(axis=0), tris.reshape(-1, 3).max(axis=0)
    candidates = np.flatnonzero(_in_box(origin, dirs, lo, hi))
    if not len(candidates):
        return _sorted_hits([], [], [])
    dirs = dirs[candidates]
    axis, cosine = _cones(origin, tris)
    axis, cosine = axis.astype(np.float32), cosine.astype(np.float32)
    x, y, z = (dirs[:, k:k + 1].astype(np.float32) for k in range(3))  # no matrix product: BLAS threads stall on a busy machine
    found_ray, found_t, found_tri = [], [], []
    for s in range(0, len(tris), _CHUNK):
        block = slice(s, s + _CHUNK)
        ray, tri = np.nonzero(x * axis[block, 0] + y * axis[block, 1] + z * axis[block, 2] >= cosine[block])
        if not len(ray):
            continue
        tri = tri + s
        along, good = _moller_trumbore(origin, dirs[ray], tris[tri])
        found_ray.append(candidates[ray[good]])
        found_t.append(along[good])
        found_tri.append(tri[good])
    return _sorted_hits(found_ray, found_t, found_tri)


def _hits_binned(origin: np.ndarray, dirs: np.ndarray, tris: np.ndarray):
    """`_hits` for many rays from one point (a ray to each triangle of a glass, `_exit_triangles`), without testing each
    ray against every triangle's cone: directions from `origin` are binned by polar angle and azimuth, each triangle goes
    into every bin its cone may reach (its polar angle +- the cone's angle, its azimuth +- asin(sin(angle) / sin(polar))),
    or all of a row's bins when the cone holds a pole, and each ray meets the triangles of its own bin only; a triangle
    whose cone is too wide to bin (`_cones`' -2) meets every ray. The bins are about two triangles each."""
    axis, cosine = _cones(origin, tris)
    wide = cosine < -1
    rows = max(4, int(np.sqrt(len(tris) / 4)))
    cols = 2 * rows
    polar = lambda z: np.arccos(np.clip(z, -1.0, 1.0))  # noqa: E731
    azimuth = lambda d: np.mod(np.arctan2(d[:, 1], d[:, 0]), 2 * np.pi)  # noqa: E731
    ray_cell = (np.minimum((polar(dirs[:, 2]) / np.pi * rows).astype(np.int64), rows - 1) * cols
                + np.minimum((azimuth(dirs) / (2 * np.pi) * cols).astype(np.int64), cols - 1))
    narrow = np.flatnonzero(~wide)
    angle = np.arccos(np.clip(cosine[narrow], -1.0, 1.0)) + _BIN_SLACK
    centre = polar(axis[narrow, 2])
    first_row = np.clip(((centre - angle) / np.pi * rows).astype(np.int64), 0, rows - 1)
    last_row = np.clip(((centre + angle) / np.pi * rows).astype(np.int64), 0, rows - 1)
    with np.errstate(divide="ignore", invalid="ignore"):
        spread = np.sin(angle) / np.sin(centre)
    pole = (centre - angle <= 0) | (centre + angle >= np.pi) | ~(spread < 1)
    half = np.where(pole, np.pi, np.arcsin(np.clip(spread, 0.0, 1.0)))
    first_col = np.floor((azimuth(axis[narrow]) - half) / (2 * np.pi) * cols).astype(np.int64)
    width = np.where(pole, cols, np.minimum(np.floor((azimuth(axis[narrow]) + half) / (2 * np.pi) * cols).astype(np.int64)
                                            - first_col + 1, cols))
    height = last_row - first_row + 1
    # every (triangle, bin) its cone reaches
    count = height * width
    tri = np.repeat(narrow, count)
    step = np.arange(count.sum()) - np.repeat(np.cumsum(count) - count, count)
    k = np.repeat(np.arange(len(narrow)), count)
    cell = (first_row[k] + step // width[k]) * cols + np.mod(first_col[k] + step % width[k], cols)
    # joined with the rays of that bin
    order = np.argsort(ray_cell, kind="stable")
    starts = np.searchsorted(ray_cell[order], np.arange(rows * cols + 1))
    per = starts[cell + 1] - starts[cell]
    pair_tri = np.repeat(tri, per)
    pair_ray = order[np.repeat(starts[cell], per) + np.arange(per.sum()) - np.repeat(np.cumsum(per) - per, per)]
    spread_tri = np.flatnonzero(wide)
    pair_ray = np.concatenate([pair_ray, np.tile(np.arange(len(dirs)), len(spread_tri))])
    pair_tri = np.concatenate([pair_tri, np.repeat(spread_tri, len(dirs))])
    inside = np.einsum("pk,pk->p", dirs[pair_ray], axis[pair_tri]) >= cosine[pair_tri]  # the cone test proper
    pair_ray, pair_tri = pair_ray[inside], pair_tri[inside]
    along, good = _moller_trumbore(origin, dirs[pair_ray], tris[pair_tri])
    return _sorted_hits([pair_ray[good]], [along[good]], [pair_tri[good]])


def _moller_trumbore(origin: np.ndarray, d: np.ndarray, tris: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The recon's two-sided ray-triangle test on pairs: ray k from `origin` ((3,), or (P, 3) one per pair) along `d[k]`
    against triangle `tris[k]` (P, 3, 3). Returns (the distance along the ray, whether it hits nearer than `_T_MIN` not).
    Worked per coordinate, without cross or matrix products: the same sums, a few times faster on many pairs."""
    v0 = tris[:, 0]
    e1, e2 = tris[:, 1] - v0, tris[:, 2] - v0
    tv = origin - v0
    dx, dy, dz = d[:, 0], d[:, 1], d[:, 2]
    ax, ay, az = e1[:, 0], e1[:, 1], e1[:, 2]
    bx, by, bz = e2[:, 0], e2[:, 1], e2[:, 2]
    tx, ty, tz = tv[:, 0], tv[:, 1], tv[:, 2]
    px, py, pz = dy * bz - dz * by, dz * bx - dx * bz, dx * by - dy * bx  # d x e2
    det = ax * px + ay * py + az * pz
    ok = np.abs(det) > _PARALLEL_DET
    inverse = np.where(ok, 1.0 / np.where(ok, det, 1.0), 0.0)
    u = (tx * px + ty * py + tz * pz) * inverse
    qx, qy, qz = ty * az - tz * ay, tz * ax - tx * az, tx * ay - ty * ax  # tv x e1
    v = (dx * qx + dy * qy + dz * qz) * inverse
    along = (bx * qx + by * qy + bz * qz) * inverse
    good = (ok & (u >= -_BARYCENTRIC_SLACK) & (v >= -_BARYCENTRIC_SLACK) & (u + v <= 1 + _BARYCENTRIC_SLACK)
            & (along > _T_MIN))
    return along, good


def _sorted_hits(found_ray: list, found_t: list, found_tri: list):
    empty = np.zeros(0, dtype=np.int64)
    if not found_ray:
        return empty, np.zeros(0), empty
    ray, t, tri = np.concatenate(found_ray), np.concatenate(found_t), np.concatenate(found_tri)
    order = np.lexsort((tri, t, ray))
    return ray[order], t[order], tri[order]


def _hits_from(origins: np.ndarray, dirs: np.ndarray, tris: np.ndarray):
    """`_hits` for rays from many points, one origin per ray (`origins`, `dirs` (R, 3)): the reflector's bounce rays. The
    triangles go into boxes of `_CLUSTER` each, in the order of a Morton curve through their centroids, so each box holds
    triangles close together; a ray is tested against the triangles of the boxes it crosses only."""
    centres = tris.mean(axis=1)
    reach = np.sqrt(((tris - centres[:, None, :]) ** 2).sum(axis=2).max(axis=1)) + _BOX_PAD  # each triangle's ball
    low, high = centres.min(axis=0), centres.max(axis=0)
    cells = ((centres - low) / np.maximum(high - low, 1e-12) * 1023).astype(np.uint64)
    order = np.argsort(_spread(cells[:, 0]) | (_spread(cells[:, 1]) << 1) | (_spread(cells[:, 2]) << 2), kind="stable")
    members = np.full(-(-len(order) // _CLUSTER) * _CLUSTER, -1, dtype=np.int64)
    members[:len(order)] = order
    members = members.reshape(-1, _CLUSTER)  # (boxes, _CLUSTER), -1 where a box is short
    corners = tris[np.where(members < 0, members[:, :1], members)].reshape(len(members), -1, 3)
    box_low, box_high = corners.min(axis=1) - _BOX_PAD, corners.max(axis=1) + _BOX_PAD
    parallel = np.abs(dirs) <= 1e-12
    inverse = 1.0 / np.where(parallel, 1.0, dirs)
    found_ray, found_t, found_tri = [], [], []
    step = max(1, _PAIRS // len(members))
    for start in range(0, len(dirs), step):
        block = slice(start, start + step)
        o, inv, flat = origins[block, None, :], inverse[block, None, :], parallel[block, None, :]
        t1, t2 = (box_low[None] - o) * inv, (box_high[None] - o) * inv
        inside = (o >= box_low[None]) & (o <= box_high[None])
        near = np.where(flat, np.where(inside, -np.inf, np.inf), np.minimum(t1, t2)).max(axis=2)
        far = np.where(flat, np.where(inside, np.inf, -np.inf), np.maximum(t1, t2)).min(axis=2)
        ray, box = np.nonzero(np.maximum(near, 0) <= far)
        ray = np.repeat(ray + start, _CLUSTER)
        tri = members[box].ravel()
        ray, tri = ray[tri >= 0], tri[tri >= 0]
        # a ray that passes outside a triangle's ball, or whose origin is past it, cannot hit it
        w = centres[tri] - origins[ray]
        along = np.einsum("pk,pk->p", w, dirs[ray])
        near = (along >= -reach[tri]) & (np.einsum("pk,pk->p", w, w) - along * along <= reach[tri] ** 2)
        ray, tri = ray[near], tri[near]
        if not len(ray):
            continue
        along, good = _moller_trumbore(origins[ray], dirs[ray], tris[tri])
        found_ray.append(ray[good])
        found_t.append(along[good])
        found_tri.append(tri[good])
    return _sorted_hits(found_ray, found_t, found_tri)


def _spread(v: np.ndarray) -> np.ndarray:
    """The 10 low bits of each uint64 spread to every third bit, for a Morton code."""
    v = v & np.uint64(0x3FF)
    for shift, mask in ((16, 0x30000FF), (8, 0x300F00F), (4, 0x30C30C3), (2, 0x9249249)):
        v = (v | (v << np.uint64(shift))) & np.uint64(mask)
    return v


def _in_box(origin: np.ndarray, dirs: np.ndarray, lo: np.ndarray, hi: np.ndarray) -> np.ndarray:
    """Which rays from `origin` along `dirs` cross the box (slab test, a little padded)."""
    pad = 1e-9
    lo, hi = lo - pad, hi + pad
    parallel = np.abs(dirs) <= 1e-12
    inverse = 1.0 / np.where(parallel, 1.0, dirs)
    t1, t2 = (lo - origin) * inverse, (hi - origin) * inverse
    inside = (origin >= lo) & (origin <= hi)
    near = np.where(parallel, np.where(inside, -np.inf, np.inf), np.minimum(t1, t2))
    far = np.where(parallel, np.where(inside, np.inf, -np.inf), np.maximum(t1, t2))
    return np.maximum(near.max(axis=1), 0) <= far.min(axis=1)


def _cones(origin: np.ndarray, tris: np.ndarray):
    """For each triangle the axis (unit, towards its middle as seen from `origin`) and the cosine of the cone it spans, less a
    slack: a ray whose direction has at least that cosine with the axis may hit the triangle. A triangle that spans a very wide
    cone, or touches the origin, gets the cosine -2: every ray may hit it."""
    relative = tris - origin
    length = np.linalg.norm(relative, axis=2)
    with np.errstate(divide="ignore", invalid="ignore"):
        unit = relative / length[..., None]
        axis = unit.sum(axis=1)
        reach = np.linalg.norm(axis, axis=1)
        axis = axis / reach[:, None]
        cosine = np.einsum("tvk,tk->tv", unit, axis).min(axis=1)
        wide = ~np.isfinite(cosine) | (length.min(axis=1) < 1e-9) | (reach < 1e-9) | (cosine < _CONE_WIDE)
    return np.where(wide[:, None], 0.0, axis), np.where(wide, -2.0, cosine - _CONE_SLACK)


def _point_tri_dist(p: np.ndarray, tris: np.ndarray) -> np.ndarray:
    """Distance from point `p` to each triangle (T, 3, 3): Ericson's closest point on a triangle, the recon's; a triangle
    with no area gives inf."""
    a, b, c = tris[:, 0], tris[:, 1], tris[:, 2]
    ab, ac, ap = b - a, c - a, p - a
    d1 = (ab * ap).sum(1)
    d2 = (ac * ap).sum(1)
    bp = p - b
    d3 = (ab * bp).sum(1)
    d4 = (ac * bp).sum(1)
    cp = p - c
    d5 = (ab * cp).sum(1)
    d6 = (ac * cp).sum(1)
    vc = d1 * d4 - d3 * d2
    vb = d5 * d2 - d1 * d6
    va = d3 * d6 - d5 * d4
    count = len(tris)
    out = np.zeros((count, 3))
    done = np.zeros(count, bool)

    def settle(mask, value):
        m = mask & ~done
        out[m] = value[m]
        done[m] = True

    settle((d1 <= 0) & (d2 <= 0), a)
    settle((d3 >= 0) & (d4 <= d3), b)
    settle((d6 >= 0) & (d5 <= d6), c)
    with np.errstate(divide="ignore", invalid="ignore"):
        v = d1 / (d1 - d3)
        settle((vc <= 0) & (d1 >= 0) & (d3 <= 0), a + v[:, None] * ab)
        w = d2 / (d2 - d6)
        settle((vb <= 0) & (d2 >= 0) & (d6 <= 0), a + w[:, None] * ac)
        w2 = (d4 - d3) / ((d4 - d3) + (d5 - d6))
        settle((va <= 0) & ((d4 - d3) >= 0) & ((d5 - d6) >= 0), b + w2[:, None] * (c - b))
        denominator = 1.0 / (va + vb + vc)
        settle(np.ones(count, bool), a + ab * (vb * denominator)[:, None] + ac * (vc * denominator)[:, None])
    distance = np.linalg.norm(out - p, axis=1)
    return np.where(np.isnan(distance), np.inf, distance)


# -- covers --------------------------------------------------------------------------------------------------------------

def _covers(plans: list[SourcePlan], lights: list[dict]) -> tuple[list[SourcePlan], list[Cover]]:
    """One cover per lamp object with covered sources; a glass primitive goes to the first cover that claims it, and a source
    whose cover is left with nothing stays an invisible sphere light."""
    groups: dict[str, list[int]] = {}
    for i, plan in enumerate(plans):
        if plan.kind == COVER:
            groups.setdefault(lights[i]["objectId"], []).append(i)
    claimed: set[int] = set()
    covers = []
    for object_id, members in groups.items():
        primitives = sorted({p for i in members for p in plans[i].cover} - claimed)
        if not primitives:
            for i in members:
                plans[i] = _unplanned(i, off=False)
            continue
        claimed.update(primitives)
        power = np.array([float(lights[i]["power_W"]) for i in members])
        position = np.array([lights[i]["position"] for i in members], dtype=np.float64)
        colour = sum(w * np.asarray(lights[i]["color"], dtype=np.float64) * (np.asarray(plans[i].passed) + plans[i].miss)
                     for w, i in zip(power, members)) / power.sum()
        covers.append(Cover(object_id, tuple(primitives), tuple(members), float(power.sum()),
                            tuple(float(c) for c in colour),
                            tuple(float(c) for c in (power[:, None] * position).sum(axis=0) / power.sum())))
    return plans, covers


# -- glows ---------------------------------------------------------------------------------------------------------------

def _bulb_glows(plans: list[SourcePlan], lights: list[dict], world: _World) -> list[Glow]:
    """One glow per mesh that bulb-kind sources sit on (`bulb_mesh`), all its triangles: each source's watts in its colour,
    split over its meshes by area; two sources on one mesh make one glow of their summed watts."""
    watts: dict[int, float] = {}
    light_rgb: dict[int, np.ndarray] = {}
    sources: dict[int, list[int]] = {}
    for plan in plans:
        if plan.kind != BULB or plan.off or not plan.bulb_mesh:
            continue
        light = lights[plan.index]
        areas = {p: area(world.gltf.primitives[p]) for p in plan.bulb_mesh}
        total = sum(areas.values())
        for p in plan.bulb_mesh:
            power = float(light["power_W"]) * areas[p] / total if total > 0 else 0.0
            if not power > 0:
                continue
            watts[p] = watts.get(p, 0.0) + power
            light_rgb[p] = light_rgb.get(p, np.zeros(3)) + power * np.asarray(light["color"], dtype=np.float64)
            sources.setdefault(p, []).append(plan.index)
    return [Glow(p, np.arange(len(world.gltf.primitives[p].indices)), watts[p],
                 tuple(float(c) for c in light_rgb[p] / watts[p]), tuple(sources[p]), True) for p in sorted(watts)]


def _cover_glows(cover: Cover, plans: list[SourcePlan], lights: list[dict], world: _World,
                 settings: dict) -> list[Glow]:
    """The glass of a cover that glows, and how (Task 1c's sharing rules, run plan4-glow2-20261124-160734, `report.json`
    `best`, which keep-archglow keeps): each of the cover's sources casts the plan's `lamps.rays` rays against its lamp body, the meshes it sits on
    left out. A ray that crosses only glass and leaves the body gives the primitive it leaves through (the last surface it
    crosses) power_W / rays watts in `color` x the product of the glass's `kt`; a ray that meets an opaque part first
    bounces off it once (`_bounce`: the reflector); one that meets an opaque part after glass gives nothing, and the rays
    that miss the body are the sphere light's, seen through no glass. So each glass is shared what leaves through it, not
    an area's share. A glass primitive glows when at least `lamps.coverPrimitiveShareMin` of the cover's watts leave
    through it, on its exit triangles only (`_exit_triangles`): an inner shell, or the inner face of thick glass, that no
    light leaves through stays as it is drawn, seen through the clear glass round it. A glow the camera sees only through
    another glow of its lamp is marked `inner` (`_inner_glows`); the scene loader lets that one be seen after a specular
    bounce."""
    body = world.body(cover.object_id)
    if body is None:
        return []
    rays = int(settings["rays"])
    dirs = fib_sphere(rays)
    watts = np.zeros(len(body.primitives))
    light_rgb = np.zeros((len(body.primitives), 3))
    left_through: set[int] = set()  # rows of `body.tris` a planning ray left the body through
    sent: list[np.ndarray] = []  # per source of the cover, the watts it sends out through each primitive of the body
    normals = np.cross(body.tris[:, 1] - body.tris[:, 0], body.tris[:, 2] - body.tris[:, 0])
    for i in cover.sources:
        before = watts.copy()
        light = lights[i]
        source = np.asarray(light["position"], dtype=np.float64)
        share = float(light["power_W"]) / rays
        colour = np.asarray(light["color"], dtype=np.float64)
        rows = _rows_counted(body, plans[i].sits_on)
        bounces = []  # (where, normal towards the source, share x colour x albedo) of each ray that met an opaque part first
        for r, surfaces in enumerate(_walks(source, dirs, body, rows)):
            if not surfaces:
                continue
            t, first = surfaces[0]
            if body.kt[body.owner[first]] is None:  # the reflector: what it sends on through glass
                hit = source + t * dirs[r]
                normal = normals[first] if normals[first] @ (source - hit) > 0 else -normals[first]
                albedo = world.albedo(world.gltf.primitives[body.primitives[body.owner[first]]].material)
                bounces.append((hit, normal, share * colour * albedo))
                continue
            through = _through(body, surfaces)
            if through is not None:
                k = body.owner[surfaces[-1][1]]
                watts[k] += share
                light_rgb[k] += share * colour * through
                left_through.add(int(surfaces[-1][1]))
        _bounce(bounces, body, rows, share, watts, light_rgb, int(settings["coverBounceRays"]))
        sent.append(watts - before)
    sources = np.array([lights[i]["position"] for i in cover.sources], dtype=np.float64)
    glows, areas, kept = [], [], []  # the glows, each one's glowing area, and its position in `body.primitives`
    for k, primitive in enumerate(body.primitives):
        if body.kt[k] is None or not watts[k] >= settings["coverPrimitiveShareMin"] * cover.power_W or not watts[k] > 0:
            continue
        colour = light_rgb[k] / watts[k]
        triangles = _exit_triangles(body, k, cover, plans, sources, left_through)
        if not len(triangles) or not colour.max() > 0:
            continue
        prim = world.gltf.primitives[primitive]
        corners = prim.indices[triangles]
        corner_points = prim.positions[corners].astype(np.float64)
        f = shadow_factor(corner_points, None if prim.normals is None else prim.normals[corners].astype(np.float64),
                          np.asarray(cover.centre, dtype=np.float64), world.ior(prim.material))
        glows.append(Glow(primitive, triangles, float(watts[k]), tuple(float(c) for c in colour), cover.sources, False, f))
        areas.append(0.5 * float(np.linalg.norm(np.cross(corner_points[:, 1] - corner_points[:, 0],
                                                         corner_points[:, 2] - corner_points[:, 0]), axis=1).sum()))
        kept.append(k)
    inner = _inner_glows(sent, kept, areas, settings["coverPrimitiveShareMin"] * cover.power_W)
    return [replace(glow, inner=True) if n in inner else glow for n, glow in enumerate(glows)]


def _inner_glows(sent: list[np.ndarray], kept: list[int], areas: list[float], least_W: float) -> set[int]:
    """Which of a cover's glows are inner (Plan 6 spec section 6.3, Task 3's rule): the camera sees an inner glow only through
    another glowing glass of its lamp, so a camera ray has crossed that glass first, and a glow is hidden from such a ray
    unless it is let through. For each source, the glows its planning rays leave through (`sent[s][k]` watts through the
    body's primitive `k`, `kept[n]` the primitive of glow `n`): those that take at least `least_W` of it (the share of the
    cover's watts that makes a glass glow at all, so the few rays one globe of two sends through the other do not count).
    Where a source has two or more, every one but the largest by glowing area (`areas[n]`) is inner; a glow that is inner
    for any source is inner. Returns the numbers `n` of the inner glows."""
    inner: set[int] = set()
    for through in sent:
        mine = [n for n, k in enumerate(kept) if through[k] > 0 and through[k] >= least_W]
        if len(mine) >= 2:
            inner.update(set(mine) - {max(mine, key=lambda n: areas[n])})
    return inner


def _rows_counted(body: _Body, sits_on: tuple[int, ...]) -> np.ndarray:
    """The rows of `body.tris` a source's rays meet: those of the primitives it does not sit on."""
    return np.flatnonzero(~np.isin(np.asarray(body.primitives)[body.owner], list(sits_on)))


def _walks(origins: np.ndarray, dirs: np.ndarray, body: _Body, rows: np.ndarray) -> list[list[tuple[float, int]]]:
    """For each ray from `origins` ((3,): one point, or (R, 3): one per ray) along `dirs` (R, 3), the surfaces of `body`
    (its triangles `rows` only) it crosses, nearest first: (distance, row of `body.tris`), hits within `STEP_M` of the
    last one kept being the same surface."""
    if not len(rows) or not len(dirs):
        return [[] for _ in range(len(dirs))]
    many = np.ndim(origins) == 2
    ray, t, tri = (_hits_from if many else _hits)(origins, dirs, body.tris[rows])
    bounds = np.searchsorted(ray, np.arange(len(dirs) + 1))
    walks = []
    for r in range(len(dirs)):
        surfaces, last = [], -np.inf
        for k in range(bounds[r], bounds[r + 1]):
            if t[k] > last + STEP_M:
                surfaces.append((float(t[k]), int(rows[tri[k]])))
                last = t[k]
        walks.append(surfaces)
    return walks


def _through(body: _Body, surfaces: list[tuple[float, int]]) -> np.ndarray | None:
    """What a ray passes per channel across these surfaces, the product of the glass's kt; None when one is opaque."""
    through = np.ones(3)
    for _, row in surfaces:
        kt = body.kt[body.owner[row]]
        if kt is None:
            return None
        through = through * kt
    return through


def _bounce(bounces: list[tuple[np.ndarray, np.ndarray, np.ndarray]], body: _Body, rows: np.ndarray, share: float,
            watts: np.ndarray, light_rgb: np.ndarray, count: int) -> None:
    """The reflector (the spike's rule): each ray that met an opaque part first goes on as `count` cosine-weighted rays
    from where it hit, on the source's side of the part (`normal`); one that then crosses only glass and leaves adds
    share / count watts, and `reflected` (share x colour x the part's base colour) / count x the glass's kt, to the
    primitive it leaves through. Every bounce ray of a source is cast at once (`_hits_from`)."""
    kept = [(hit, normal / np.linalg.norm(normal), reflected) for hit, normal, reflected in bounces
            if np.linalg.norm(normal) > 0]
    if not kept:
        return
    origins = np.concatenate([np.repeat((hit + BOUNCE_OFFSET_M * normal)[None], count, axis=0) for hit, normal, _ in kept])
    dirs = np.concatenate([_cosine_dirs(normal, count) for _, normal, _ in kept])
    for b, surfaces in enumerate(_walks(origins, dirs, body, rows)):
        if not surfaces or body.kt[body.owner[surfaces[0][1]]] is None:
            continue
        through = _through(body, surfaces)
        if through is not None:
            k = body.owner[surfaces[-1][1]]
            watts[k] += share / count
            light_rgb[k] += kept[b // count][2] / count * through


def _cosine_dirs(normal: np.ndarray, n: int) -> np.ndarray:
    """`n` fixed cosine-weighted unit directions about the unit `normal`: a Fibonacci spiral on the disc, lifted to the
    hemisphere (the spike's)."""
    i = np.arange(n) + 0.5
    r = np.sqrt(i / n)
    phi = np.pi * (1 + 5 ** 0.5) * i
    local = np.stack([r * np.cos(phi), r * np.sin(phi), np.sqrt(1 - r * r)], 1)
    helper = np.array([1.0, 0.0, 0.0]) if abs(normal[0]) < 0.9 else np.array([0.0, 1.0, 0.0])
    u = np.cross(normal, helper)
    u /= np.linalg.norm(u)
    v = np.cross(normal, u)
    return local[:, :1] * u + local[:, 1:2] * v + local[:, 2:] * normal


def _exit_triangles(body: _Body, k: int, cover: Cover, plans: list[SourcePlan], sources: np.ndarray,
                    left_through: set[int]) -> np.ndarray:
    """The local indices, ascending, of the triangles of the body's primitive `k` that light leaves the body through (the
    spike's `exitTriangles`): a triangle the ray from its nearest source of the cover through its centroid reaches across
    glass only and leaves the body by (no surface after it), and every triangle a planning ray left through."""
    begin = int(body.start[k])
    own = np.flatnonzero(body.owner == k)
    exits = {row - begin for row in left_through if body.owner[row] == k}
    centroids = body.tris[own].mean(axis=1)
    nearest = ((centroids[:, None, :] - sources[None, :, :]) ** 2).sum(axis=2).argmin(axis=1)
    glass = np.array([kt is not None for kt in body.kt])[body.owner]  # per row of `body.tris`
    for s, i in enumerate(cover.sources):
        mine = own[nearest == s]
        span = centroids[nearest == s] - sources[s]
        length = np.linalg.norm(span, axis=1)
        mine, span, length = mine[length > 0], span[length > 0], length[length > 0]
        if not len(mine):
            continue
        rows = _rows_counted(body, plans[i].sits_on)
        ray, t, tri = _hits_binned(sources[s], span / length[:, None], body.tris[rows])
        met = rows[tri]
        # where each ray meets its own triangle (the nearest such hit), inf where it does not
        at = np.full(len(mine), np.inf)
        own_hit = met == mine[ray]
        np.minimum.at(at, ray[own_hit], t[own_hit])
        after = t > at[ray] + STEP_M  # a surface after its own triangle: the light goes on through the body
        opaque_before = (t < at[ray] - STEP_M) & ~glass[met]  # an opaque part before it: no light reaches it
        spoilt = np.zeros(len(mine), dtype=bool)
        np.logical_or.at(spoilt, ray, after | opaque_before)
        exits.update(int(row) - begin for row in mine[np.isfinite(at) & ~spoilt])
    return np.array(sorted(exits), dtype=np.int64)
