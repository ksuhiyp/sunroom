# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Scene builder: contract package -> LuxCore scene. Building needs no GPU; tests read the scene back with ToProperties()."""
import dataclasses
import io
import math
import time

import numpy as np
import pyluxcore
import pytest
from PIL import Image

import fixturegen
from sunroom_render.config import load_config
from sunroom_render.contract import Package, load_package
from sunroom_render.glb import Gltf, Primitive
from sunroom_render.scene_loader import LoadStopped, SceneStats, apply_camera, build_scene, camera_fov_deg

CONFIG = load_config()
TOLERANCE = 1e-6
FLOAT32_TOLERANCE = 1e-4  # LuxCore keeps the field of view as a float32


def build(tmp_path, edit=None, **fixture):
    """Build the fixture package; `edit(render)` may change the loaded JSON before the build."""
    package = load_package(fixturegen.make_package(tmp_path / "package", **fixture))
    if edit is not None:
        edit(package.render)
    scene, stats = build_scene(package, tmp_path / "work", CONFIG)
    return package, scene, stats


def lights_of_type(scene, kind):
    """(name prefix, Properties) of every light of this LuxCore type."""
    props = scene.ToProperties()
    return [(name, props) for name in props.GetAllUniqueSubNames("scene.lights")
            if props.Get(f"{name}.type").GetString() == kind]


def test_fov_landscape_and_square():
    """LuxCore applies `fieldofview` to the longer image side: for these, the horizontal one."""
    assert camera_fov_deg(63.0, 1024, 768) == 63.0
    assert camera_fov_deg(63.0, 512, 512) == 63.0


def test_fov_portrait():
    expected = 2 * math.degrees(math.atan(math.tan(math.radians(31.5)) * 1024 / 768))
    assert camera_fov_deg(63.0, 768, 1024) == pytest.approx(expected, abs=TOLERANCE)


def test_scene_counts(tmp_path):
    package, scene, stats = build(tmp_path)
    assert isinstance(stats, SceneStats)
    assert stats.triangles == fixturegen.TRIANGLES
    assert stats.point_lights == 1
    assert stats.sun is True
    assert stats.notes == ()
    assert scene.GetObjectCount() == len(package.gltf.primitives)


def test_point_light_power(tmp_path):
    package, scene, stats = build(tmp_path)
    lamp = package.render["lights"]["point"][0]
    [(name, props)] = lights_of_type(scene, "sphere")  # R4: LuxCore 2.10.1 accepts the sphere light
    assert props.Get(f"{name}.power").GetFloat() == pytest.approx(lamp["power_W"], abs=TOLERANCE)
    # LuxCore's own spelling is "efficency"; it reads it back as "efficiency"
    efficacy = CONFIG.tunables["lightUnits"]["luminousEfficacy_lm_per_W"]
    assert props.Get(f"{name}.efficiency").GetFloat() == pytest.approx(efficacy, abs=TOLERANCE)
    assert props.Get(f"{name}.radius").GetFloat() == pytest.approx(lamp["radius_m"], abs=TOLERANCE)
    assert props.Get(f"{name}.position").GetFloats() == pytest.approx(lamp["position"], abs=TOLERANCE)
    assert props.Get(f"{name}.color").GetFloats() == pytest.approx(lamp["color"], abs=TOLERANCE)


def test_point_light_colour_is_passed_through_unnormalised(tmp_path):
    """Contract section 8: emission = colour x power, per channel, colour possibly below 1. LuxCore would divide a
    light's colour by its luminance unless `normalizebycolor` is off; the radiance is checked by a render below."""
    def dim_red(render):
        render["lights"]["point"][0]["color"] = [0.5, 0.25, 0.125]

    package, scene, stats = build(tmp_path, dim_red)
    [(name, props)] = lights_of_type(scene, "sphere")
    assert props.Get(f"{name}.color").GetFloats() == pytest.approx([0.5, 0.25, 0.125], abs=TOLERANCE)
    assert props.Get(f"{name}.power").GetFloat() == pytest.approx(package.render["lights"]["point"][0]["power_W"],
                                                                  abs=TOLERANCE)
    assert props.Get(f"{name}.normalizebycolor").GetBool() is False


def test_black_point_light_is_dropped(tmp_path):
    def black(render):
        render["lights"]["point"][0]["color"] = [0.0, 0.0, 0.0]

    _, scene, stats = build(tmp_path, black)
    assert stats.point_lights == 0
    assert lights_of_type(scene, "sphere") == []


def test_sun_and_sky_follow_the_environment(tmp_path):
    package, scene, stats = build(tmp_path)
    sun = package.render["environment"]["sun"]
    for kind in ("sun", "sky2"):
        [(name, props)] = lights_of_type(scene, kind)
        assert props.Get(f"{name}.dir").GetFloats() == pytest.approx(sun["direction"], abs=TOLERANCE)
        assert props.Get(f"{name}.turbidity").GetFloat() == pytest.approx(sun["turbidity"], abs=TOLERANCE)
    assert stats.sun is True


def test_night_scene_has_no_lights(tmp_path):
    _, scene, stats = build(tmp_path, sun=False, point_light=False)
    assert scene.GetLightCount() == 0
    assert (stats.sun, stats.point_lights, stats.notes) == (False, 0, ())
    assert stats.triangles == fixturegen.TRIANGLES  # the room is still there


def test_sky_mode_none_keeps_the_sun_only(tmp_path):
    def no_sky(render):
        render["environment"]["sky"] = {"mode": "none"}

    _, scene, stats = build(tmp_path, no_sky)
    assert len(lights_of_type(scene, "sun")) == 1
    assert lights_of_type(scene, "sky2") == []
    assert stats.sun is True


def test_sky_texture_is_rendered_as_a_physical_sky_with_a_note(tmp_path):
    def textured_sky(render):
        render["environment"]["sky"]["mode"] = "texture"

    _, scene, stats = build(tmp_path, textured_sky)
    assert len(lights_of_type(scene, "sky2")) == 1
    assert len(stats.notes) == 1 and "sky texture" in stats.notes[0]


def test_camera(tmp_path):
    package, scene, _ = build(tmp_path)
    camera = package.render["camera"]
    props = scene.ToProperties()
    assert props.Get("scene.camera.type").GetString() == "perspective"
    assert props.Get("scene.camera.lookat.orig").GetFloats() == pytest.approx(camera["position"], abs=TOLERANCE)
    target = np.add(camera["position"], camera["forward"])
    assert props.Get("scene.camera.lookat.target").GetFloats() == pytest.approx(target, abs=TOLERANCE)
    assert props.Get("scene.camera.up").GetFloats() == pytest.approx(camera["up"], abs=TOLERANCE)
    image = package.render["image"]
    expected = camera_fov_deg(camera["horizontalFov_deg"], image["width"], image["height"])
    assert props.Get("scene.camera.fieldofview").GetFloat() == pytest.approx(expected, abs=FLOAT32_TOLERANCE)


def test_landscape_camera_keeps_the_horizontal_fov(tmp_path):
    _, scene, _ = build(tmp_path, width=64, height=48)
    assert scene.ToProperties().Get("scene.camera.fieldofview").GetFloat() == pytest.approx(
        fixturegen.HORIZONTAL_FOV_DEG, abs=FLOAT32_TOLERANCE)


def test_texture_is_written_and_used(tmp_path):
    package, scene, stats = build(tmp_path, texture=b"png")
    props = scene.ToProperties()
    floor = next(i for i, m in enumerate(package.gltf.json["materials"]) if m["name"] == "floor")
    image = tmp_path / "work" / "lux"
    file = props.Get(f"scene.textures.m{floor}_tex.file").GetString()
    assert file.startswith(str(image)) and (image / file.removeprefix(str(image) + "/")).is_file()
    assert stats.notes == ()


def test_scene_stats_cannot_be_changed(tmp_path):
    """The SceneCache keeps a scene's stats for every job that reuses it, so no job may change them."""
    _, _, stats = build(tmp_path, texture=b"corrupt")
    assert stats.notes == ("texture 0 unreadable",)
    with pytest.raises(dataclasses.FrozenInstanceError):
        stats.notes = ()
    with pytest.raises(AttributeError):
        stats.notes.append("another note")


def test_corrupt_texture_is_a_note(tmp_path):
    package, scene, stats = build(tmp_path, texture=b"corrupt")
    assert "texture 0 unreadable" in stats.notes
    floor = next(i for i, m in enumerate(package.gltf.json["materials"]) if m["name"] == "floor")
    assert not scene.IsTextureDefined(f"m{floor}_tex")
    # the material falls back on its base colour
    colour = package.gltf.json["materials"][floor]["pbrMetallicRoughness"]["baseColorFactor"][:3]
    kd = scene.ToProperties().Get(f"scene.materials.m{floor}.kd").GetString()
    assert [float(x) for x in kd.split()] == pytest.approx(colour, abs=TOLERANCE)
    assert stats.triangles == fixturegen.TRIANGLES


def test_texture_without_a_source_is_unreadable(tmp_path):
    def no_source(package):
        package.gltf.json["textures"][0].pop("source")

    package = load_package(fixturegen.make_package(tmp_path / "package", texture=b"png"))
    no_source(package)
    _, stats = build_scene(package, tmp_path / "work", CONFIG)
    assert "texture 0 unreadable" in stats.notes


def test_paths_with_spaces_and_non_ascii(tmp_path):
    folder = tmp_path / "jöb Ω 1"
    package = load_package(fixturegen.make_package(folder / "package", texture=b"png"))
    scene, stats = build_scene(package, folder / "work", CONFIG)
    assert stats.triangles == fixturegen.TRIANGLES and stats.notes == ()
    assert scene.GetObjectCount() == len(package.gltf.primitives)


def test_primitive_without_material_gets_a_default(tmp_path):
    package = load_package(fixturegen.make_package(tmp_path / "package"))
    package.gltf.primitives[0].material = None
    scene, stats = build_scene(package, tmp_path / "work", CONFIG)
    assert stats.triangles == fixturegen.TRIANGLES
    assert scene.GetObjectCount() == len(package.gltf.primitives)


def test_no_ply_files_are_written(tmp_path):
    """AC-40-1: meshes go to LuxCore in memory; LuxCore reading a PLY file per primitive took 45 s for a hotel."""
    package, scene, _ = build(tmp_path)
    assert list((tmp_path / "work").rglob("*.ply")) == []
    assert scene.GetObjectCount() == len(package.gltf.primitives)


def test_primitives_without_normals_or_uvs_build(tmp_path):
    package = load_package(fixturegen.make_package(tmp_path / "package"))
    package.gltf.primitives[0].normals = None
    package.gltf.primitives[1].uvs = None
    scene, stats = build_scene(package, tmp_path / "work", CONFIG)
    assert stats.triangles == fixturegen.TRIANGLES
    assert scene.GetObjectCount() == len(package.gltf.primitives)


def test_should_stop_between_primitives_raises(tmp_path):
    """AC-07-1: a stop asked while the scene loads is seen between primitives, not after the whole scene."""
    package = load_package(fixturegen.make_package(tmp_path / "package"))
    calls = []

    def stop_on_the_third_call():
        calls.append(None)
        return len(calls) == 3

    with pytest.raises(LoadStopped):
        build_scene(package, tmp_path / "work", CONFIG, stop_on_the_third_call)
    assert len(calls) == 3


def test_should_stop_is_checked_before_each_texture(tmp_path):
    """AC-07-1: a stop asked while the textures are written is seen before the next texture, not after them all."""
    package = load_package(fixturegen.make_package(tmp_path / "package", texture=b"png"))
    package.gltf.json["textures"] *= 3  # three textures of the one image
    calls = []

    def stop_on_the_second_call():
        calls.append(None)
        return len(calls) == 2

    with pytest.raises(LoadStopped):
        build_scene(package, tmp_path / "work", CONFIG, stop_on_the_second_call)
    assert len(calls) == 2
    assert [file.name for file in (tmp_path / "work" / "lux").iterdir()] == ["texture_0.png"]


def test_should_stop_is_checked_before_the_scene_is_parsed(tmp_path, monkeypatch):
    package = load_package(fixturegen.make_package(tmp_path / "package"))
    primitives = len(package.gltf.primitives)
    calls = []

    def stop_after_the_primitives():
        calls.append(None)
        return len(calls) > primitives

    parsed = []

    class RecordingScene(pyluxcore.Scene):
        def Parse(self, props):
            parsed.append(props)
            super().Parse(props)

    monkeypatch.setattr(pyluxcore, "Scene", RecordingScene)
    with pytest.raises(LoadStopped):
        build_scene(package, tmp_path / "work", CONFIG, stop_after_the_primitives)
    assert len(calls) == primitives + 1 and parsed == []


# Real renders (PATHCPU, a few milliseconds): what LuxCore does with the camera and the UVs, not what we assume.
DISTANCE_M = 2.0  # the camera looks at a wall this far away
SAMPLES = 16


def wall_package(half_width, half_height, width, height, texture=None, colour=(1, 0, 0), point_lights=()):
    """A wall in the plane y = 0 seen from (0, -2, 0) with a 63 degree horizontal field of view, one material.
    Corners are numbered as glTF does: v = 0 at the top. `texture` is encoded image bytes, else the wall has
    base colour `colour`. `point_lights` are `lights.point[]` entries."""
    corners = np.array([[-half_width, 0, half_height], [half_width, 0, half_height],
                        [half_width, 0, -half_height], [-half_width, 0, -half_height]], dtype=np.float32)
    wall = Primitive(corners, np.tile(np.array([0, -1, 0], dtype=np.float32), (4, 1)),
                     np.array([[0, 0], [1, 0], [1, 1], [0, 1]], dtype=np.float32),
                     np.array([[0, 1, 2], [0, 2, 3]], dtype=np.uint32), 0, 0)
    pbr = {"baseColorFactor": [1, 1, 1, 1] if texture else [*colour, 1]}
    document = {"materials": [{"pbrMetallicRoughness": pbr}]}
    if texture:
        pbr["baseColorTexture"] = {"index": 0}
        document |= {"textures": [{"source": 0}], "images": [{}]}
    render = {
        "image": {"width": width, "height": height},
        "camera": {"position": [0, -DISTANCE_M, 0], "forward": [0, 1, 0], "up": [0, 0, 1],
                   "horizontalFov_deg": fixturegen.HORIZONTAL_FOV_DEG},
        "environment": {"sun": {"enabled": False}, "sky": {"mode": "none"}},
        "lights": {"point": list(point_lights)},
    }
    return Package(render, Gltf(document, [wall], [texture] if texture else []), None)


def render_rgb(package, work, white_sky=True, scene=None, samples=SAMPLES):
    """Linear RGB, shape (height, width, 3), top row first, of `package`, under a white constant sky unless
    `white_sky` is off. `scene` is a ready scene of `package` (say, after `apply_camera`) to render instead of
    building one. LuxCore's float buffers are bottom-up (checked against its own saved PNG), so rows are flipped."""
    if scene is None:
        scene, _ = build_scene(package, work, CONFIG)
    if white_sky:
        sky = pyluxcore.Properties()
        sky.Set(pyluxcore.Property("scene.lights.sky.type", "constantinfinite"))
        sky.Set(pyluxcore.Property("scene.lights.sky.color", [1.0, 1.0, 1.0]))
        scene.Parse(sky)
    width, height = package.render["image"]["width"], package.render["image"]["height"]
    settings = pyluxcore.Properties()
    for name, value in {"renderengine.type": "PATHCPU", "sampler.type": "SOBOL", "batch.haltspp": samples,
                        "film.width": width, "film.height": height,
                        "film.outputs.0.type": "RGB", "film.outputs.0.filename": str(work / "unused.exr")}.items():
        settings.Set(pyluxcore.Property(name, value))
    session = pyluxcore.RenderSession(pyluxcore.RenderConfig(settings, scene))
    session.Start()
    while not session.HasDone():
        time.sleep(0.01)
        session.UpdateStats()
    session.Stop()
    image = np.zeros((height, width, 3), dtype=np.float32)
    session.GetFilm().GetOutputFloat(pyluxcore.FilmOutputType.RGB, image)
    return image[::-1]


@pytest.mark.parametrize("width, height", [(96, 64), (64, 96), (64, 64)])
@pytest.mark.parametrize("axis", ["horizontal", "vertical"])
def test_framing_follows_the_horizontal_fov(tmp_path, width, height, axis):
    """Review focus 5. A red wall spanning 90 % of the field of view along one axis covers 90 % of the pixels
    along it, in landscape, portrait and square images alike (the contract's fov is horizontal)."""
    horizontal_reach = DISTANCE_M * math.tan(math.radians(fixturegen.HORIZONTAL_FOV_DEG) / 2)
    vertical_reach = horizontal_reach * height / width
    wall = (0.9 * horizontal_reach, 100.0) if axis == "horizontal" else (100.0, 0.9 * vertical_reach)
    image = render_rgb(wall_package(*wall, width, height), tmp_path)
    line = image[height // 2] if axis == "horizontal" else image[:, width // 2]
    covered = np.count_nonzero(line[:, 1] < 0.5) / len(line)  # the sky is white, the wall has no green
    assert covered == pytest.approx(0.9, abs=0.05)


@pytest.mark.parametrize("frac", [0.25, 0.5])
@pytest.mark.parametrize("width, height", [(256, 192), (192, 256), (192, 192)])
def test_edges_land_on_the_pinhole_projection(tmp_path, width, height, frac):
    """AC-05-2, R-T8b. An edge at `frac` of the half-extent from the centre of the view lands where the pinhole
    projection puts it: a horizontal edge above the centre, a vertical one to its right, each measured as the
    wall's coverage along the middle column or row (the sky is white, the wall has no green), so to a fraction of a
    pixel. Left alone, LuxCore puts the image one row too low."""
    reach_x = DISTANCE_M * math.tan(math.radians(fixturegen.HORIZONTAL_FOV_DEG) / 2)
    reach_y = reach_x * height / width
    below = wall_package(100.0, 100.0, width, height)  # a wall below the line z = frac * reach_y
    below.gltf.primitives[0].positions[:, 2] += frac * reach_y - 100.0
    beside = wall_package(100.0, 100.0, width, height)  # a wall right of the line x = frac * reach_x
    beside.gltf.primitives[0].positions[:, 0] += frac * reach_x + 100.0

    column = render_rgb(below, tmp_path / "below", samples=64)[:, width // 2]
    row = render_rgb(beside, tmp_path / "beside", samples=64)[height // 2]
    measured = (height - np.sum(1 - column[:, 1]), width - np.sum(1 - row[:, 1]))  # the edge's row and column
    expected = (height / 2 - frac * height / 2, width / 2 + frac * width / 2)
    assert measured == pytest.approx(expected, abs=0.1)


def test_apply_camera_moves_the_view(tmp_path):
    """The camera of a built scene can be replaced (a re-render of the same home from another view): a wall that
    covers the left half of the image covers less of it once the camera is 0.5 m to the right."""
    package = wall_package(100.0, 100.0, 64, 48)
    package.gltf.primitives[0].positions[:, 0] -= 100.0  # the wall spans x in [-200, 0]: the left half of the view
    scene, _ = build_scene(package, tmp_path / "work", CONFIG)

    def covered_fraction():
        row = render_rgb(package, tmp_path / "render", scene=scene)[24]
        return np.count_nonzero(row[:, 1] < 0.5) / len(row)  # the sky is white, the wall has no green

    assert covered_fraction() == pytest.approx(0.5, abs=0.05)
    package.render["camera"]["position"][0] += 0.5
    apply_camera(scene, package.render)
    reach = DISTANCE_M * math.tan(math.radians(fixturegen.HORIZONTAL_FOV_DEG) / 2)
    assert covered_fraction() == pytest.approx(0.5 - 0.5 / (2 * reach), abs=0.05)  # the edge moved 0.5 m left of centre


def test_texture_is_upright(tmp_path):
    """glTF's v = 0 is the top of the image; the file's quadrants must land in the same corners of the render."""
    quadrants = np.zeros((8, 8, 3), dtype=np.uint8)
    quadrants[:4, :4], quadrants[:4, 4:], quadrants[4:, :4], quadrants[4:, 4:] = (
        (255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 255))
    encoded = io.BytesIO()
    Image.fromarray(quadrants).save(encoded, format="PNG")
    reach = DISTANCE_M * math.tan(math.radians(fixturegen.HORIZONTAL_FOV_DEG) / 2)
    image = render_rgb(wall_package(1.3 * reach, 1.3 * reach, 64, 64, encoded.getvalue()), tmp_path)
    near, far = 10, 54  # pixels well inside the corners
    corners = {"top-left": image[near, near], "top-right": image[near, far],
               "bottom-left": image[far, near], "bottom-right": image[far, far]}
    expected = {"top-left": (1, 0, 0), "top-right": (0, 1, 0), "bottom-left": (0, 0, 1), "bottom-right": (1, 1, 1)}
    for corner, colour in expected.items():
        assert corners[corner] == pytest.approx(colour, abs=0.1), corner


def lit_wall_radiance(work, colour):
    """Mean linear RGB of a white wall lit only by one point light of this colour (power_W fixed), no sky."""
    power_W = CONFIG.tunables["lightUnits"]["kPoint_W"] * fixturegen.SH3D_POWER ** 2
    lamp = {"position": [1.5, -1.0, 0.0], "radius_m": fixturegen.LAMP_RADIUS_M, "power_W": power_W, "color": list(colour)}
    reach = DISTANCE_M * math.tan(math.radians(fixturegen.HORIZONTAL_FOV_DEG) / 2)
    package = wall_package(2 * reach, 2 * reach, 64, 64, colour=(1, 1, 1), point_lights=[lamp])  # lamp is out of view
    return render_rgb(package, work, white_sky=False).mean(axis=(0, 1))


@pytest.mark.parametrize("colour", [(0.5, 0.25, 0.125), (0.2, 0.9, 0.4)])
def test_point_light_radiance_follows_the_colour_per_channel(tmp_path, colour):
    """Contract section 8 (SunFlow: L proportional to c x h): a light of this colour lights a wall with exactly
    those fractions of what the white light of the same power_W does, channel by channel. Reading the
    properties back cannot show it: LuxCore's colour normalisation happens at render time."""
    white = lit_wall_radiance(tmp_path / "white", (1.0, 1.0, 1.0))
    tinted = lit_wall_radiance(tmp_path / "tinted", colour)
    assert white.min() > 0
    assert tinted / white == pytest.approx(colour, rel=0.03)
