# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""Scene builder: contract package -> LuxCore scene. Building needs no GPU; tests read the scene back with ToProperties()."""
import dataclasses
import io
import math
import sys
import time
from pathlib import Path

import numpy as np
import pyluxcore
import pytest
from PIL import Image

import fixturegen
from sunroom_render import engine, lenses, scene_loader, sky_factors, sky_layers, tone, vram_check
from sunroom_render.config import load_config
from sunroom_render.contract import Package, load_package
from sunroom_render.glb import Gltf, Primitive
from sunroom_render.lenses import camera_fov_deg
from sunroom_render.linear_image import LinearImage
from sunroom_render.materials import UNLIT_ID
from sunroom_render.scene_loader import (SKY_MARKER_GROUP, SKY_MARKER_LIGHT, SKY_MARKER_RADIANCE, LoadStopped, SceneStats,
                                         apply_camera, build_scene)
from sunroom_render.sky_colour import camera_rays, sky_colour_image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import lens_check  # noqa: E402  (its horizon scene: the Spherical lens's known picture)

CONFIG = load_config()
# The shipped albedo cap is 0.85 (BL-135, BL-130), which dims a white texel; a test of where a texel lands reads it at its
# own colour, with the cap off.
UNCAPPED = type(CONFIG)(CONFIG.thresholds, {**CONFIG.tunables, "materials": {**CONFIG.tunables["materials"], "albedoCap": 1.0}})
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
    assert stats.unlit is False  # the fixture room has no unlit material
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


def encoded(image, format="PNG", **options):
    buffer = io.BytesIO()
    image.save(buffer, format, **options)
    return buffer.getvalue()


def palette(colour):
    """A 64 x 32 palette image of one colour."""
    image = Image.new("P", (64, 32), 0)
    image.putpalette(colour)
    return image


CMYK_PROFILE = b"a CMYK profile"  # its bytes are never read here: only whether the shrunk copy keeps them


def build_planned(tmp_path, texture, plan, name=None):
    """The fixture package with `texture` (encoded bytes) on its floor, built under `plan`; `name` is the image's."""
    package = load_package(fixturegen.make_package(tmp_path / "package", texture=texture))
    if name is not None:
        package.gltf.json["images"][0]["name"] = name
    scene, stats = build_scene(package, tmp_path / "work", CONFIG, texture_plan=plan)
    return package, scene, stats


@pytest.mark.parametrize("plan", [vram_check.NOTHING_SHRUNK, vram_check.TexturePlan(((1, 2),))],
                         ids=["no-plan", "another-index"])
def test_AC_22_2_an_unplanned_texture_is_written_byte_for_byte(tmp_path, plan):
    data = encoded(Image.new("RGB", (64, 32), (200, 100, 50)), "JPEG")
    _, _, stats = build_planned(tmp_path, data, plan)
    assert (tmp_path / "work" / "lux" / "texture_0.jpg").read_bytes() == data
    assert not [note for note in stats.log_notes if note.startswith("texture ")]


@pytest.mark.parametrize("name, shown", [("oak", "oak"), (None, "image 0")])
def test_AC_22_1_a_planned_texture_is_halved_and_logged(tmp_path, name, shown):
    data = encoded(Image.new("RGB", (2048, 2048), (200, 100, 50)), "JPEG")
    package, scene, stats = build_planned(tmp_path, data, vram_check.TexturePlan(((0, 2),)), name)
    file = tmp_path / "work" / "lux" / "texture_0.png"
    assert [f.name for f in file.parent.glob("texture_*")] == ["texture_0.png"]
    with Image.open(file) as written:
        assert (written.format, written.mode, written.size) == ("PNG", "RGB", (512, 512))
    floor = next(i for i, m in enumerate(package.gltf.json["materials"]) if m["name"] == "floor")
    assert scene.ToProperties().Get(f"scene.textures.m{floor}_tex.file").GetString() == str(file)
    per_texel = CONFIG.tunables["memory"]["textureBytesPerTexel"]["RGB"]
    saved = (2048 * 2048 - 512 * 512) * per_texel / vram_check.MIB
    assert f"texture 0 ({shown}): 2048x2048 -> 512x512, {saved:.1f} MB saved" in stats.log_notes
    assert stats.notes == ()
    assert package.gltf.images[0] == data  # only the renderer's own copy shrinks


@pytest.mark.parametrize("halvings", [1, 3])
def test_AC_22_1_a_halved_odd_size_is_the_size_the_model_counts(tmp_path, halvings):
    data = encoded(Image.new("RGB", (1025, 750), (200, 100, 50)))
    build_planned(tmp_path, data, vram_check.TexturePlan(((0, halvings),)))
    with Image.open(tmp_path / "work" / "lux" / "texture_0.png") as written:
        assert written.size == vram_check.TextureInfo(0, 1025, 750, 3).size_at(halvings)


@pytest.mark.parametrize("mode", ["BLEND", "MASK"])
def test_AC_22_1_the_alpha_map_is_cut_from_the_shrunk_file(tmp_path, mode):
    package = load_package(fixturegen.make_package(tmp_path / "package",
                                                   texture=encoded(Image.new("RGBA", (64, 64), (200, 100, 50, 128)))))
    floor = next(i for i, m in enumerate(package.gltf.json["materials"]) if m["name"] == "floor")
    package.gltf.json["materials"][floor]["alphaMode"] = mode
    scene, _ = build_scene(package, tmp_path / "work", CONFIG, texture_plan=vram_check.TexturePlan(((0, 1),)))
    file = scene.ToProperties().Get(f"scene.textures.m{floor}_alpha.file").GetString()
    with Image.open(file) as written:
        assert written.size == (32, 32) and written.getpixel((0, 0))[3] == 128


@pytest.mark.parametrize("data, mode, pixel", [
    (encoded(Image.new("L", (64, 32), 90)), "L", 90),
    (encoded(Image.new("LA", (64, 32), (90, 128))), "LA", (90, 128)),
    (encoded(Image.new("RGBA", (64, 32), (200, 100, 50, 128))), "RGBA", None),
    (encoded(Image.new("I;16", (64, 32), 40000)), "I;16", 40000),
    (encoded(Image.new("CMYK", (64, 32), (0, 0, 0, 0)), "JPEG", icc_profile=CMYK_PROFILE), "RGB", (255, 255, 255)),
    # modes `Image.reduce` refuses, or whose transparency key an average would break
    (encoded(Image.new("P", (64, 32), 0)), "RGB", (0, 0, 0)),
    (encoded(palette((200, 100, 50)), transparency=0), "RGBA", (200, 100, 50, 0)),
    (encoded(Image.new("1", (64, 32), 1)), "L", 255),
    (encoded(Image.new("L", (64, 32), 90), transparency=90), "LA", (90, 0)),
    (encoded(Image.new("RGB", (64, 32), (1, 2, 3)), transparency=(1, 2, 3)), "RGBA", (1, 2, 3, 0)),
    # a wall or floor is OPAQUE (G4) even where its texture's alpha is not 255: the colour under it stays
    (encoded(Image.new("RGBA", (64, 32), (200, 100, 50, 0))), "RGBA", (200, 100, 50, 0)),
    (encoded(Image.new("RGBA", (64, 32), (200, 100, 50, 3))), "RGBA", (200, 100, 50, 3)),
    (encoded(Image.new("LA", (64, 32), (90, 0))), "LA", (90, 0)),
], ids=["L", "LA", "RGBA", "I16", "CMYK", "P", "P-tRNS", "1", "L-tRNS", "RGB-tRNS", "RGBA-alpha0", "RGBA-alpha3",
        "LA-alpha0"])
def test_AC_22_1_each_image_mode_shrinks_readably(tmp_path, data, mode, pixel):
    build_planned(tmp_path, data, vram_check.TexturePlan(((0, 1),)))
    with Image.open(tmp_path / "work" / "lux" / "texture_0.png") as written:
        written.load()
        assert "icc_profile" not in written.info
        assert (written.mode, written.size) == (mode, (32, 16))
        if pixel is not None:
            assert written.getpixel((0, 0)) == pixel


@pytest.mark.parametrize("data", [
    encoded(Image.new("I;16", (64, 32), 40000)),
    encoded(Image.new("CMYK", (64, 32), (0, 200, 200, 0)), "JPEG", icc_profile=CMYK_PROFILE),
    encoded(palette((200, 100, 50)), transparency=0),
    encoded(Image.new("RGBA", (64, 32), (200, 100, 50, 0))),
    encoded(Image.new("LA", (64, 32), (90, 128))),
], ids=["I16", "CMYK", "P-tRNS", "RGBA", "LA"])
def test_AC_22_1_luxcore_reads_a_shrunk_texture_as_it_reads_the_full_one(tmp_path, data):
    """A wall of one flat texture, rendered from the package's file and from its halved copy: the same colour."""
    reach = DISTANCE_M * math.tan(math.radians(fixturegen.HORIZONTAL_FOV_DEG) / 2)
    package = wall_package(1.3 * reach, 1.3 * reach, 64, 64, data)
    means = []
    for name, plan in (("full", vram_check.NOTHING_SHRUNK), ("halved", vram_check.TexturePlan(((0, 1),)))):
        work = tmp_path / name
        scene, stats = build_scene(package, work, UNCAPPED, texture_plan=plan)
        assert stats.notes == ()
        file = Path(scene.ToProperties().Get("scene.textures.m0_tex.file").GetString())
        assert file.parent == work / "lux" and (name == "full" or file.name == "texture_0.png")
        means.append(render_rgb(package, work, scene=scene)[16:48, 16:48].mean(axis=(0, 1)))
    assert means[0].max() > 0.05  # the texture is seen
    assert means[1] == pytest.approx(means[0], abs=0.03)


def test_the_texel_peak_is_measured_on_the_full_image(tmp_path):
    """A shiny material's compensation (R22) reads the brightest texel: halving must not average it away."""
    image = Image.new("RGB", (64, 64), (10, 10, 10))
    image.putpixel((5, 7), (255, 255, 255))
    package = load_package(fixturegen.make_package(tmp_path / "package", texture=encoded(image)))
    lux = tmp_path / "lux"
    lux.mkdir()
    files, peaks = scene_loader._write_textures(package.gltf, lux, [], lambda: False, vram_check.TexturePlan(((0, 2),)),
                                                CONFIG.tunables["memory"]["textureBytesPerTexel"], [])
    with Image.open(files[0]) as written:
        assert written.getextrema()[0][1] < 255
    assert peaks[0] == pytest.approx((1.0, 1.0, 1.0))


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
        "lights": {"point": list(point_lights), "mesh": [], "area": []},
    }
    return Package(render, Gltf(document, [wall], [texture] if texture else []), None)


def render_rgb(package, work, white_sky=True, scene=None, samples=SAMPLES, config=CONFIG):
    """Linear RGB, shape (height, width, 3), top row first, of `package`, under a white constant sky unless
    `white_sky` is off. `scene` is a ready scene of `package` (say, after `apply_camera`) to render instead of
    building one. LuxCore's float buffers are bottom-up (checked against its own saved PNG), so rows are flipped."""
    if scene is None:
        scene, _ = build_scene(package, work, config)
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


# --- The thin lens and the lens change on a kept scene (AC-16-1, AC-16-2, TH-57; docs/audit/lenses/environment-camera/exp5.py
# and the GPU spike's `cmd_dof`: a planar edge, its profile along a 256 x 16 image, the blur radius fitted to it)
EDGE_WIDTH, EDGE_HEIGHT, EDGE_FOV_DEG, EDGE_SAMPLES = 256, 16, 100.0, 128
EDGE_HALF_HEIGHT_M = 1.0  # the edge's quads reach this far above and below the camera: well past the 16-row view
PANORAMA_WIDTH = 64  # the kept scene's panorama stage: 64 x 32


def lens_render(lens, width=EDGE_WIDTH, height=EDGE_HEIGHT, lens_radius_m=0.0, focus_distance_m=1.0):
    """The camera and image of a package, as `apply_camera` takes them: at the origin looking along +Y, Z up."""
    camera = {"lens": lens, "position": [0.0, 0.0, 0.0], "forward": [0.0, 1.0, 0.0], "up": [0.0, 0.0, 1.0],
              "horizontalFov_deg": EDGE_FOV_DEG}
    if lens == "normal":
        camera["dof"] = {"focusDistance_m": focus_distance_m, "lensRadius_m": lens_radius_m}
    return {"camera": camera, "image": {"width": width, "height": height}}


def edge_scene(depth, with_horizon=False, first_render=None):
    """A vertical edge at x = 0 on the plane y = `depth`, white (an emitter, so the profile has no lighting noise) to its
    right and black to its left, seen from the origin; `with_horizon` puts `lens_check`'s horizon sphere round it too (the
    Spherical lens's known picture), the plane inside it. The scene has no camera but `first_render`'s (a package's
    `camera` and `image`, as `apply_camera` takes them; with the horizon and none given, the Spherical lens's), set before
    anything else: the caller's `apply_camera` changes it."""
    scene = lens_check.horizon_scene(PANORAMA_WIDTH, first_render) if with_horizon else pyluxcore.Scene()
    if first_render is not None and not with_horizon:
        apply_camera(scene, first_render)
    values = {"scene.materials.edge_white.type": "matte", "scene.materials.edge_white.kd": [0.0] * 3,
              "scene.materials.edge_white.emission": [1.0] * 3, "scene.materials.edge_white.emission.normalizebycolor": False,
              "scene.materials.edge_black.type": "matte", "scene.materials.edge_black.kd": [0.0] * 3}
    for name, (x0, x1) in {"edge_white": (0.0, 10.0), "edge_black": (-10.0, 0.0)}.items():
        z = EDGE_HALF_HEIGHT_M  # wound so that the quad faces the camera: an emitter shines from its front only
        scene.DefineMesh(name, [(x0, depth, -z), (x1, depth, -z), (x1, depth, z), (x0, depth, z)], [(0, 1, 2), (0, 2, 3)],
                         None, None, None, None)
        values |= {f"scene.objects.{name}.shape": name, f"scene.objects.{name}.material": name}
    props = pyluxcore.Properties()
    scene_loader._set(props, values)
    scene.Parse(props)
    return scene


def render_film(scene, width, height, samples, **settings):
    """The film's RGB of `scene` on the CPU, (height, width, 3), top row first; `settings` are LuxCore properties
    (`film__filter__type` for `film.filter.type`) over lens_check's own."""
    session_settings = lens_check.settings("cpu", width, height)
    session_settings.Set(pyluxcore.Property("batch.haltspp", samples))
    for name, value in settings.items():
        session_settings.Set(pyluxcore.Property(name.replace("__", "."), value))
    session = pyluxcore.RenderSession(pyluxcore.RenderConfig(session_settings, scene))
    session.Start()
    while True:
        time.sleep(0.01)
        session.UpdateStats()
        if session.HasDone():
            break
    session.Stop()
    image = np.zeros((height, width, 3), dtype=np.float32)
    session.GetFilm().GetOutputFloat(pyluxcore.FilmOutputType.RGB, image)
    return image[::-1]


def current_edge_profile(scene):
    """The edge's profile along the image through the camera `scene` has now: the red channel's mean over the rows. The
    film's filter is a box of width 1, as the spike's and the audit's were."""
    image = render_film(scene, EDGE_WIDTH, EDGE_HEIGHT, EDGE_SAMPLES, film__filter__type="BOX", film__filter__width=1.0)
    return image[..., 0].mean(axis=0)


def edge_profile(scene, render):
    """The edge's profile after `apply_camera(scene, render)`."""
    apply_camera(scene, render)
    return current_edge_profile(scene)


def camera_dump(scene):
    """Every `scene.camera.*` property LuxCore holds for `scene`, as strings: what the camera is, whatever built it."""
    props = scene.ToProperties()
    return {name: props.Get(name).GetValuesString() for name in props.GetAllNames("scene.camera")}


def disc_edge(x, radius):
    """The edge response of a step blurred by a uniform disc of `radius` pixels at offset `x` from the step."""
    x = np.asarray(x, dtype=float)
    if radius < 1e-6:
        return (x > 0).astype(float)
    return 0.5 + (x * np.sqrt(np.clip(radius ** 2 - x ** 2, 0, None)) +
                  radius ** 2 * np.arcsin(np.clip(x / radius, -1, 1))) / (np.pi * radius ** 2)


def fit_blur(profile):
    """(blur radius, edge position), in pixels, of the disc-blurred step (seen through a 1 px box) that fits `profile`
    best over 80 pixels round the edge: a coarse grid, then a fine one. The film filter's own width fits as 1.2 px on a
    pinhole's edge, whatever its distance (spike section 4)."""
    centres = np.arange(len(profile)) + 0.5
    peak = profile.max()
    middle = int(np.argmin(np.abs(profile - 0.5 * peak)))
    window = slice(max(0, middle - 40), min(len(profile), middle + 40))

    def best(radii, positions):
        errors = [(((np.mean([disc_edge(centres[window] - x0 + t, radius) for t in np.linspace(-0.5, 0.5, 21)], axis=0)
                     * peak - profile[window]) ** 2).sum(), radius, x0) for radius in radii for x0 in positions]
        return min(errors)

    _, radius, x0 = best(np.arange(0, 30.01, 0.5), np.arange(centres[middle] - 3, centres[middle] + 3, 0.25))
    _, radius, x0 = best(np.arange(max(0, radius - 0.5), radius + 0.51, 0.05), np.arange(x0 - 0.25, x0 + 0.26, 0.05))
    return float(radius), float(x0)


def footprint_px(depth):
    """How many metres of a plane `depth` away one pixel of the edge image covers."""
    return 2 * depth * math.tan(math.radians(EDGE_FOV_DEG / 2)) / EDGE_WIDTH


def predicted_blur_px(depth, lens_radius_m, focus_distance_m, pinhole_blur_px):
    """The thin lens's blur of a plane at `depth`, r |d - f| / f in metres over a pixel's footprint there, with the
    pinhole's own width (the box filter's, fitted on the same plane through the pinhole) added in quadrature."""
    lens_blur = lens_radius_m * abs(depth - focus_distance_m) / focus_distance_m / footprint_px(depth)
    return math.hypot(lens_blur, pinhole_blur_px)


def test_AC_16_1_TH_57_a_planar_edge_blurs_by_the_thin_lens_and_the_focal_plane_stays_sharp():
    """A Depth of field camera blurs an edge at distance d by r |d - f| / f in pixels' worth of metres and keeps an edge at
    the focus as sharp as the pinhole's. Edges at 1 m and 3 m with a 0.1 m lens focused at 2 m (5.4 and 1.8 px beyond the
    pinhole's own 1.2): each fitted blur is within `checks.dofBlurErrorMax_px` of the prediction, the edge at 2 m within it of
    the pinhole's, and no edge moves."""
    bar = CONFIG.tunables["checks"]["dofBlurErrorMax_px"]
    lens_radius_m, focus_m = 0.1, 2.0
    blurs = {}
    for depth in (1.0, 2.0, 3.0):
        scene = edge_scene(depth)
        blur, edge = fit_blur(edge_profile(scene, lens_render("normal", lens_radius_m=lens_radius_m, focus_distance_m=focus_m)))
        pinhole_blur, pinhole_edge = fit_blur(edge_profile(scene, lens_render("pinhole")))  # the same scene, the camera again
        blurs[depth] = (blur, pinhole_blur)
        assert edge == pytest.approx(EDGE_WIDTH / 2, abs=bar) and pinhole_edge == pytest.approx(EDGE_WIDTH / 2, abs=bar)
        if depth == focus_m:
            assert blur == pytest.approx(pinhole_blur, abs=bar)  # in focus: as sharp as the pinhole
        else:
            assert blur == pytest.approx(predicted_blur_px(depth, lens_radius_m, focus_m, pinhole_blur), abs=bar)
    assert blurs[1.0][0] > 4 * blurs[2.0][0]  # the near edge is plainly blurred beside the one in focus


def test_AC_16_1_AC_16_2_a_lens_change_on_a_kept_scene_leaves_nothing_behind():
    """Review focus 1. One built scene shown through Depth of field, the Default lens, Spherical and the Default lens again:
    the Default lens's edge profiles (second and fourth) fit as a fresh build's within `checks.dofBlurErrorMax_px`, with no
    lens radius left from the first, and the scene's camera properties are the fresh build's, key for key; the Spherical
    film is the environment camera's (the horizon on `lens_check`'s row, within `checks.horizonErrorMax_rows`). The fresh
    build is the same scene whose first camera is the Default lens."""
    bar = CONFIG.tunables["checks"]["dofBlurErrorMax_px"]
    horizon_bar = CONFIG.tunables["checks"]["horizonErrorMax_rows"]
    depth, lens_radius_m, focus_m = 2.0, 0.1, 1.0
    fresh = edge_scene(depth, with_horizon=True, first_render=lens_render("pinhole"))
    fresh_blur, fresh_edge = fit_blur(current_edge_profile(fresh))
    fresh_camera = camera_dump(fresh)
    assert fresh_blur < 2  # the pinhole's own width: 1.2 px
    assert fresh_camera["scene.camera.lensradius"] == "0"

    kept = edge_scene(depth, with_horizon=True)  # its first camera is the Spherical lens's
    blur, _ = fit_blur(edge_profile(kept, lens_render("normal", lens_radius_m=lens_radius_m, focus_distance_m=focus_m)))
    assert blur > 4 * fresh_blur  # the lens blurs this scene: 5.4 px
    assert camera_dump(kept)["scene.camera.lensradius"] == "0.1"

    blur, edge = fit_blur(edge_profile(kept, lens_render("pinhole")))
    assert blur == pytest.approx(fresh_blur, abs=bar) and edge == pytest.approx(fresh_edge, abs=bar)
    assert camera_dump(kept) == fresh_camera

    panorama = lens_render("spherical", PANORAMA_WIDTH, PANORAMA_WIDTH // 2)
    apply_camera(kept, panorama)
    film = render_film(kept, PANORAMA_WIDTH, PANORAMA_WIDTH // 2, lens_check.SAMPLES)
    rows = lens_check.horizon_rows(film)
    behind = np.r_[rows[:PANORAMA_WIDTH // 4], rows[-PANORAMA_WIDTH // 4:]]  # the half behind the camera: the edge's quads are ahead
    assert np.isfinite(behind).all()
    assert np.median(behind) == pytest.approx(lens_check.expected_row("cpu", PANORAMA_WIDTH), abs=horizon_bar)

    blur, edge = fit_blur(edge_profile(kept, lens_render("pinhole")))
    assert blur == pytest.approx(fresh_blur, abs=bar) and edge == pytest.approx(fresh_edge, abs=bar)
    assert camera_dump(kept) == fresh_camera


def test_texture_is_upright(tmp_path):
    """glTF's v = 0 is the top of the image; the file's quadrants must land in the same corners of the render."""
    quadrants = np.zeros((8, 8, 3), dtype=np.uint8)
    quadrants[:4, :4], quadrants[:4, 4:], quadrants[4:, :4], quadrants[4:, 4:] = (
        (255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 255))
    encoded = io.BytesIO()
    Image.fromarray(quadrants).save(encoded, format="PNG")
    reach = DISTANCE_M * math.tan(math.radians(fixturegen.HORIZONTAL_FOV_DEG) / 2)
    image = render_rgb(wall_package(1.3 * reach, 1.3 * reach, 64, 64, encoded.getvalue()), tmp_path, config=UNCAPPED)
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


# Unlit materials (T11, AC-15-3): real renders (PATHCPU) of a panel under different lights, read the way the engine reads
# them (its film outputs and `read_unlit_layers`) and toned by `tone.display`.
UNLIT_COLOUR = (0.9, 0.3, 0.1)  # linear; the brief's panel
UNLIT_SAMPLES = 32
UNLIT_SIZE = (96, 72)  # width, height
EXPOSURE_OFFSETS = (-1.0, 0.0, 1.0)  # EV
LAMP_POSITION = [0.8, -1.2, 1.6]
SUN_DIRECTION = [0.3, -0.4, 0.866]  # towards the sun: from the camera's side, high; the panel's front is lit
SUN_ELEVATION_DEG = math.degrees(math.asin(SUN_DIRECTION[2] / np.linalg.norm(SUN_DIRECTION)))  # 60 degrees, to 0.005


def unlit_package(*, lamp_W=None, sun=False, panel="unlit", double_sided=False, camera_y=-3.0):
    """A grey floor (lit, matte) with a 1 m square panel standing on it in the plane y = 0, its front side towards -y.
    The camera is at y = `camera_y` (behind the panel when positive) and looks at it. `panel` is "unlit" (colour
    UNLIT_COLOUR), "black" (a black lit material: what an unlit panel would be if it lit nothing and showed nothing)
    or "lit" (the same colour as an ordinary matte material). One point light of `lamp_W` watts, and the sun with its
    sky, are optional."""
    width, height = UNLIT_SIZE
    floor = Primitive(np.array([[-3, -4, 0], [3, -4, 0], [3, 3, 0], [-3, 3, 0]], dtype=np.float32),
                      np.tile(np.array([0, 0, 1], dtype=np.float32), (4, 1)), None,
                      np.array([[0, 1, 2], [0, 2, 3]], dtype=np.uint32), 0, 0)
    # counter-clockwise seen from -y: the front side faces the camera at y < 0
    corners = np.array([[-0.5, 0, 0], [0.5, 0, 0], [0.5, 0, 1], [-0.5, 0, 1]], dtype=np.float32)
    front = Primitive(corners, np.tile(np.array([0, -1, 0], dtype=np.float32), (4, 1)), None,
                      np.array([[0, 1, 2], [0, 2, 3]], dtype=np.uint32), 1, 1)
    colours = {"unlit": UNLIT_COLOUR, "black": (0, 0, 0), "lit": UNLIT_COLOUR}
    material = {"pbrMetallicRoughness": {"baseColorFactor": [*colours[panel], 1], "roughnessFactor": 1}}
    if panel == "unlit":
        material["extensions"] = {"KHR_materials_unlit": {}}
    if double_sided:
        material["doubleSided"] = True
    document = {"materials": [{"pbrMetallicRoughness": {"baseColorFactor": [0.5, 0.5, 0.5, 1], "roughnessFactor": 1}},
                              material]}
    lamps = [] if lamp_W is None else [{"position": LAMP_POSITION, "radius_m": fixturegen.LAMP_RADIUS_M,
                                       "color": [1, 1, 1], "power_W": lamp_W}]
    direction = 1 if camera_y < 0 else -1
    render = {
        "image": {"width": width, "height": height},
        "camera": {"position": [0, camera_y, 0.8], "forward": [0, direction, 0], "up": [0, 0, 1],
                   "horizontalFov_deg": fixturegen.HORIZONTAL_FOV_DEG},
        "environment": {"sun": {"enabled": sun, "direction": SUN_DIRECTION, "turbidity": 6},
                        "sky": {"mode": "physical"} if sun else {"mode": "none"}},
        "lights": {"point": lamps, "mesh": [], "area": []},
    }
    return Package(render, Gltf(document, [floor, front], []), None)


def render_unlit_image(package, work, samples=UNLIT_SAMPLES, white_sky=False):
    """The package rendered on the CPU and read as the engine does: a `LinearImage` (radiance, the unlit layers), under a
    white constant sky when `white_sky` is on."""
    scene, stats = build_scene(package, work, CONFIG)
    if white_sky:
        sky = pyluxcore.Properties()
        sky.Set(pyluxcore.Property("scene.lights.sky.type", "constantinfinite"))
        sky.Set(pyluxcore.Property("scene.lights.sky.color", [1.0, 1.0, 1.0]))
        scene.Parse(sky)
    width, height = package.render["image"]["width"], package.render["image"]["height"]
    values = {"renderengine.type": "PATHCPU", "sampler.type": "SOBOL", "batch.haltspp": samples,
              "film.width": width, "film.height": height,
              "film.outputs.0.type": "RGB", "film.outputs.0.filename": str(work / "unused.exr")}
    if stats.unlit:
        values |= engine.unlit_film_outputs(1, work)
    settings = pyluxcore.Properties()
    for name, value in values.items():
        settings.Set(pyluxcore.Property(name, value))
    session = pyluxcore.RenderSession(pyluxcore.RenderConfig(settings, scene))
    session.Start()
    while not session.HasDone():
        time.sleep(0.01)
        session.UpdateStats()
    session.Stop()
    film = session.GetFilm()
    radiance = np.zeros((height, width, 3), dtype=np.float32)
    film.GetOutputFloat(pyluxcore.FilmOutputType.RGB, radiance)
    mask, colour = engine.read_unlit_layers(film) if stats.unlit else (None, None)
    return LinearImage(radiance[::-1], mask, colour, "auto")


def solid_pixels(mask, margin=2):
    """The pixels at least `margin` pixels inside the unlit surface (coverage 1 all round), as a boolean image."""
    inside = mask >= 0.999
    for _ in range(margin):
        eroded = inside.copy()
        eroded[1:] &= inside[:-1]
        eroded[:-1] &= inside[1:]
        eroded[:, 1:] &= inside[:, :-1]
        eroded[:, :-1] &= inside[:, 1:]
        inside = eroded
    return inside


def srgb_8_bit(colour):
    return np.rint(tone.srgb_encode(np.array(colour, dtype=np.float32)) * 255)


@pytest.mark.parametrize("light", ["lamp 30 W", "lamp 240 W", "sun"])
def test_AC_15_3_unlit_shows_its_colour_whatever_the_light(tmp_path, light):
    """T11: an unlit panel of colour (0.9, 0.3, 0.1) is srgb_encode(colour) x 255 (within 2) under a dim lamp, a strong
    lamp and the sun, at the automatic exposure and one stop either side of it."""
    lamp_W = {"lamp 30 W": 30, "lamp 240 W": 240}.get(light)
    image = render_unlit_image(unlit_package(lamp_W=lamp_W, sun=light == "sun"), tmp_path)
    solid = solid_pixels(image.unlit_mask)
    assert solid.sum() > 100  # the panel is there to be measured
    assert image.radiance[~solid].max() > 0.01  # and something else is lit, so the exposure has a scene to follow
    for offset in EXPOSURE_OFFSETS:
        rgb, _ = tone.display(image, offset, CONFIG.tunables)
        assert np.abs(rgb[solid].astype(float) - srgb_8_bit(UNLIT_COLOUR)).max() <= 2, (light, offset)


def test_AC_15_3_unlit_lights_nothing(tmp_path):
    """T11: the floor beside an unlit panel is as bright as the floor beside a black panel, within 1 % (the planning
    measurement: 22.972 against 22.971), where a lit panel of the same colour would add several per cent."""
    unlit = render_unlit_image(unlit_package(lamp_W=240), tmp_path / "unlit")
    black = render_unlit_image(unlit_package(lamp_W=240, panel="black"), tmp_path / "black")
    lit = render_unlit_image(unlit_package(lamp_W=240, panel="lit"), tmp_path / "lit")
    floor = unlit.unlit_mask == 0  # everything but the panel (the room has no walls: only the floor is lit)
    light = {name: image.radiance[floor].mean(axis=0) for name, image in (("unlit", unlit), ("black", black), ("lit", lit))}
    assert light["black"].min() > 0
    assert light["unlit"] / light["black"] == pytest.approx([1, 1, 1], abs=0.01)
    assert (light["lit"] / light["black"]).max() > 1.03  # the test can tell: an ordinary panel lights the floor


def test_AC_15_3_unlit_edge_pixels_keep_the_colour_with_the_sky_behind(tmp_path):
    """A pixel the panel covers in part holds the panel's colour, with the mask saying how much of the pixel it is: not
    the colour times the coverage, and not the sky behind it added, which LuxCore's EMISSION output does (10^5 times
    the colour at such a pixel). The panel's top edge borders the sky here."""
    image = render_unlit_image(unlit_package(lamp_W=240, sun=True), tmp_path)
    edge = (image.unlit_mask > 0.05) & (image.unlit_mask < 0.95)
    assert edge.sum() > 20
    assert image.unlit_colour[edge] / np.array(UNLIT_COLOUR) == pytest.approx(1.0, abs=0.05)
    assert image.radiance[edge].max() > 0  # something is there to be mixed with


def test_AC_15_3_unlit_edges_blend_the_colour_with_the_background_beside_them(tmp_path):
    """R21 on real LuxCore data: under a uniform white sky the background beside the panel's top edge is the same toned
    value as the background two rows above it, so an edge pixel of coverage m shows (1 - m) of that and m of the panel's
    colour, within 3 levels (weighted twice it is 8 to 10 levels too dark at m = 0.5)."""
    image = render_unlit_image(unlit_package(), tmp_path, samples=64, white_sky=True)
    rgb, _ = tone.display(image, 0.0, CONFIG.tunables)
    mask, own = image.unlit_mask, srgb_8_bit(UNLIT_COLOUR)
    solid = solid_pixels(mask)
    columns = np.nonzero(solid.any(axis=0))[0][3:-3]  # away from the side edges
    checked = 0
    for column in columns:
        first = np.nonzero(mask[:, column] > 0)[0].min()  # the top edge of the panel in this column
        beside = rgb[first - 3, column].astype(float)
        for row in range(first, first + 3):
            if 0.2 < mask[row, column] < 0.8:
                expected = (1 - mask[row, column]) * beside + mask[row, column] * own
                assert np.abs(rgb[row, column] - expected).max() <= 3, (row, column, mask[row, column])
                checked += 1
    assert checked > 10


@pytest.mark.parametrize("camera_y", [-3.0, 3.0], ids=["from the front", "from behind"])
def test_a_double_sided_unlit_panel_shows_its_colour_from_behind(tmp_path, camera_y):
    """T11, G6: emission is one-sided, so a double-sided unlit panel gets a reversed copy; both its faces show its
    colour, every pixel of the face right (the copy sits a hair behind the face: with two coplanar faces the same one
    won every tie, and the back showed black)."""
    image = render_unlit_image(unlit_package(lamp_W=240, double_sided=True, camera_y=camera_y), tmp_path)
    solid = solid_pixels(image.unlit_mask)
    assert solid.sum() > 100
    rgb, _ = tone.display(image, 0.0, CONFIG.tunables)
    assert np.abs(rgb[solid].astype(float) - srgb_8_bit(UNLIT_COLOUR)).max() <= 2


def test_a_single_sided_unlit_panel_is_black_from_behind(tmp_path):
    """Without `doubleSided` no copy is made: the panel's back side emits nothing (what the reversed copy is for)."""
    image = render_unlit_image(unlit_package(lamp_W=240, camera_y=3.0), tmp_path)
    solid = solid_pixels(image.unlit_mask)
    assert solid.sum() > 100
    rgb, _ = tone.display(image, 0.0, CONFIG.tunables)
    assert rgb[solid].max() == 0


def test_the_reversed_copy_is_not_counted_and_lights_the_same(tmp_path):
    """The stats describe the package: a copy adds an object to the scene, not triangles; a scene without unlit
    materials says so."""
    _, _, plain_stats = build(tmp_path / "plain")
    assert plain_stats.unlit is False
    single = unlit_package()
    one_sided_scene, one_sided = build_scene(single, tmp_path / "single", CONFIG)
    double_scene, double = build_scene(unlit_package(double_sided=True), tmp_path / "double", CONFIG)
    assert one_sided.unlit and double.unlit
    assert one_sided.triangles == double.triangles == 4
    assert double_scene.GetObjectCount() == one_sided_scene.GetObjectCount() + 1


# A double-sided coated material (MT1, P2-10 Task 6b): LuxCore's glossy2 shades its coat on the front face only (seen from
# behind it is its diffuse base alone, black for a base of 0), so the back face of a double-sided one needs the reversed
# copy that an unlit panel gets. Real renders (PATHCPU) under a white constant sky, read at the centre of the panel.
COATED_MATERIALS = {  # name -> the glTF material of the panel; both of the loader's glossy2 paths, the base colour 0
    "specular layer": {"pbrMetallicRoughness": {"baseColorFactor": [0, 0, 0, 1], "roughnessFactor": 0.3},
                       "extensions": {"KHR_materials_specular": {"specularColorFactor": [1, 1, 1]}}},
    "roughness below 1": {"pbrMetallicRoughness": {"baseColorFactor": [0, 0, 0, 1], "roughnessFactor": 0.3}},
}
ALIKE_MATERIALS = {  # shaded alike from both sides by LuxCore: a double-sided one needs no copy
    "matte": {"pbrMetallicRoughness": {"baseColorFactor": [0.5, 0.5, 0.5, 1], "roughnessFactor": 1}},
    "mirror": {"pbrMetallicRoughness": {"baseColorFactor": [0.5, 0.5, 0.5, 1], "roughnessFactor": 0},
               "extras": {"sh3d": {"kind": "mirror"}}},
    "archglass": {"pbrMetallicRoughness": {"baseColorFactor": [0.9, 0.9, 0.9, 1], "roughnessFactor": 0},
                  "extensions": {"KHR_materials_transmission": {"transmissionFactor": 1}}},
    "glass": {"pbrMetallicRoughness": {"baseColorFactor": [0.9, 0.9, 0.9, 1], "roughnessFactor": 0},
              "extensions": {"KHR_materials_transmission": {"transmissionFactor": 1}, "KHR_materials_volume": {}}},
}


def panel_package(material, *, double_sided, camera_y):
    """`unlit_package`'s floor and 1 m panel, the panel of glTF `material` (`doubleSided` set when asked)."""
    package = unlit_package(camera_y=camera_y)
    package.gltf.json["materials"][1] = {**material, **({"doubleSided": True} if double_sided else {})}
    return package


def panel_centre(image):
    """The mean radiance of the panel's middle (the panel covers a box of this size round the image's centre)."""
    height, width = image.radiance.shape[:2]
    return image.radiance[height // 2 - 2:height // 2 + 3, width // 2 - 3:width // 2 + 4].mean(axis=(0, 1))


@pytest.mark.parametrize("coat", list(COATED_MATERIALS))
def test_a_double_sided_coated_panel_is_coated_from_behind(tmp_path, coat):
    """MT1, G6: glossy2's coat is on its front face only, so a double-sided coated panel gets a reversed copy and shows
    the coat (the sky in it) from behind as from the front. Without it, the back is its base alone: black here."""
    material = COATED_MATERIALS[coat]
    front, back = (panel_centre(render_unlit_image(panel_package(material, double_sided=True, camera_y=camera_y),
                                                   tmp_path / f"double{camera_y}", white_sky=True))
                   for camera_y in (-3.0, 3.0))
    assert front.min() > 0.02  # the coat is there to be seen (the dielectric one reflects about 0.04 of the white sky)
    assert back == pytest.approx(front, rel=0.05)


@pytest.mark.parametrize("coat", list(COATED_MATERIALS))
def test_a_single_sided_coated_panel_is_black_from_behind(tmp_path, coat):
    """Without `doubleSided` no copy is made: the back of a coated panel of base 0 is black (what the copy is for), and
    its front is coated, so the test can tell."""
    material = COATED_MATERIALS[coat]
    front = panel_centre(render_unlit_image(panel_package(material, double_sided=False, camera_y=-3.0),
                                            tmp_path / "front", white_sky=True))
    back = panel_centre(render_unlit_image(panel_package(material, double_sided=False, camera_y=3.0),
                                           tmp_path / "back", white_sky=True))
    assert front.min() > 0.02
    assert back.max() == 0


@pytest.mark.parametrize("coat", list(COATED_MATERIALS))
def test_the_coated_copy_is_an_object_the_stats_do_not_count_and_is_not_unlit(tmp_path, coat):
    """The copy is a full second mesh in the LuxCore scene, one more object; the loader's stats describe the package, so
    its triangles are not counted, and a coated material is not unlit."""
    one_sided_scene, one_sided = build_scene(panel_package(COATED_MATERIALS[coat], double_sided=False, camera_y=-3.0),
                                             tmp_path / "single", CONFIG)
    double_scene, double = build_scene(panel_package(COATED_MATERIALS[coat], double_sided=True, camera_y=-3.0),
                                       tmp_path / "double", CONFIG)
    assert one_sided.triangles == double.triangles == 4
    assert one_sided.unlit is double.unlit is False
    assert double_scene.GetObjectCount() == one_sided_scene.GetObjectCount() + 1


ALPHA_COATED = {"pbrMetallicRoughness": {"baseColorFactor": [0.3, 0.3, 0.3, 0.5], "roughnessFactor": 0.3},
                "alphaMode": "BLEND"}  # a coated panel that lets half of what is behind it through


def test_a_double_sided_alpha_coated_panel_gets_no_copy_and_keeps_its_front(tmp_path):
    """LuxCore applies `transparency` at each surface a ray meets, so a reversed copy carrying the same transparency would
    put a second layer in front of the panel's front: (1 - a)^2 of the sky behind it instead of 1 - a (measured on the
    review: 0.659 single-sided, 0.447 with the copy). A coated material with transparency is not copied, the front stays
    as it was, and so does the object count."""
    one_sided_scene, _ = build_scene(panel_package(ALPHA_COATED, double_sided=False, camera_y=-3.0), tmp_path / "single",
                                     CONFIG)
    double_scene, _ = build_scene(panel_package(ALPHA_COATED, double_sided=True, camera_y=-3.0), tmp_path / "double", CONFIG)
    assert double_scene.GetObjectCount() == one_sided_scene.GetObjectCount()
    single, double = (panel_centre(render_unlit_image(panel_package(ALPHA_COATED, double_sided=sided, camera_y=-3.0),
                                                      tmp_path / f"alpha{sided}", samples=128, white_sky=True))
                      for sided in (False, True))
    assert single.min() > 0.2  # the sky shows through the panel, so the test can tell a second layer
    assert double == pytest.approx(single, rel=0.05)


@pytest.mark.parametrize("kind", list(ALIKE_MATERIALS))
def test_a_double_sided_material_shaded_alike_from_both_sides_gets_no_copy(tmp_path, kind):
    """Matte and mirror are two-sided in LuxCore, and glass is a pane or a closed solid whose own two sides the copy would
    double: a double-sided primitive of them is drawn as the package has it, one object."""
    material = ALIKE_MATERIALS[kind]
    one_sided_scene, _ = build_scene(panel_package(material, double_sided=False, camera_y=-3.0), tmp_path / "single", CONFIG)
    double_scene, _ = build_scene(panel_package(material, double_sided=True, camera_y=-3.0), tmp_path / "double", CONFIG)
    assert double_scene.GetObjectCount() == one_sided_scene.GetObjectCount()


def test_a_double_sided_matte_panel_is_as_bright_from_both_sides(tmp_path):
    """Why matte gets no copy: LuxCore's matte is lit alike on both faces (measured: 0.402 and 0.405 at a base of 0.5
    under a white sky)."""
    material = ALIKE_MATERIALS["matte"]
    front, back = (panel_centre(render_unlit_image(panel_package(material, double_sided=True, camera_y=camera_y),
                                                   tmp_path / f"matte{camera_y}", white_sky=True))
                   for camera_y in (-3.0, 3.0))
    assert front.min() > 0.2
    assert back == pytest.approx(front, rel=0.05)


def test_unlit_is_found_on_a_primitive_that_is_drawn(tmp_path):
    """`unlit` is about what the camera can see in the scene: a primitive without triangles does not count."""
    package = unlit_package()
    package.gltf.primitives[1].indices = package.gltf.primitives[1].indices[:0]
    _, stats = build_scene(package, tmp_path, CONFIG)
    assert stats.unlit is False


# Mesh lights (G10, T2; AC-11-2, AC-11-3): a lamp's light-source shapes, as `lights.mesh[]` entries, are emitters at the
# entry's watts. Real renders (PATHCPU) of a grey floor under one lamp 2 m above its centre, read at the floor right below.
FLOOR_SIDE_M = 8.0
LAMP_HEIGHT_M = 2.0
A_REF_M2 = CONFIG.tunables["lightUnits"]["aRef_m2"]
LAMP_SAMPLES = 128
EMITTER_NODE, EMITTER_MATERIAL = 1, 1  # the floor is node 0, material 0


def rectangle(x0, x1, y0, y1, z, facing, material, node):
    """A horizontal rectangle (two triangles) at height z, its front side up or down."""
    corners = [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)]  # counter-clockwise seen from above
    if facing == "down":
        corners.reverse()
    normal = np.array([0, 0, 1 if facing == "up" else -1], dtype=np.float32)
    return Primitive(np.array(corners, dtype=np.float32), np.tile(normal, (4, 1)), None,
                     np.array([[0, 1, 2], [0, 2, 3]], dtype=np.uint32), material, node)


def lamp_watts(area_m2):
    """`power_W` of a mesh light of this area at SH3D power 0.5: K_POINT x P^2 x area / A_REF (contract section 8)."""
    return CONFIG.tunables["lightUnits"]["kPoint_W"] * fixturegen.SH3D_POWER ** 2 * area_m2 / A_REF_M2


def mesh_entry(area_m2, *, power_W=None, visible=True, colour=(1, 1, 1), node=EMITTER_NODE, material=EMITTER_MATERIAL):
    return {"objectId": "lamp-1", "node": node, "material": material, "area_m2": area_m2,
            "power_W": lamp_watts(area_m2) if power_W is None else power_W, "color": list(colour),
            "visibleToCamera": visible, "sh3dPower": fixturegen.SH3D_POWER}


def emitter_package(*, light="mesh", shares=(1.0,), area_m2=A_REF_M2, visible=True, double_sided=False, facing="down",
                    power_W=None, colour=(1, 1, 1), emitter_material=None):
    """A grey floor (8 m square, z = 0) and one lamp over its centre at 2 m, seen from (0, -3, 1) looking along +y at both
    the floor right below the lamp (lower middle of the 64 x 64 image) and the lamp (upper middle), with no sun and no sky.

    `light` "mesh": a square of `area_m2` facing `facing`, black matte (so it reflects nothing back), made of
    `len(shares)` strips of those fractions of its width, one primitive each, and one entry of `lights.mesh` for all of
    them; "point": a sphere light of the same watts at the square's centre and no geometry. `emitter_material` is a glTF
    material to use for the emitter instead of the black matte one (`double_sided` then has no effect)."""
    side = math.sqrt(area_m2)
    watts = lamp_watts(area_m2) if power_W is None else power_W
    primitives = [rectangle(-FLOOR_SIDE_M / 2, FLOOR_SIDE_M / 2, -FLOOR_SIDE_M / 2, FLOOR_SIDE_M / 2, 0, "up", 0, 0)]
    mesh, point = [], []
    if light == "mesh":
        edges = np.concatenate([[0.0], np.cumsum(shares)]) * side - side / 2
        primitives += [rectangle(x0, x1, -side / 2, side / 2, LAMP_HEIGHT_M, facing, EMITTER_MATERIAL, EMITTER_NODE)
                       for x0, x1 in zip(edges[:-1], edges[1:])]
        mesh = [mesh_entry(area_m2, power_W=watts, visible=visible, colour=colour)]
    else:
        point = [{"position": [0, 0, LAMP_HEIGHT_M], "radius_m": fixturegen.LAMP_RADIUS_M, "color": list(colour),
                  "power_W": watts}]
    black = {"pbrMetallicRoughness": {"baseColorFactor": [0, 0, 0, 1], "roughnessFactor": 1}, "doubleSided": double_sided}
    floor = {"pbrMetallicRoughness": {"baseColorFactor": [0.5, 0.5, 0.5, 1], "roughnessFactor": 1}}
    document = {"materials": [floor, black if emitter_material is None else emitter_material]}
    render = {
        "image": {"width": 64, "height": 64},
        "camera": {"position": [0, -3, 1], "forward": [0, 1, 0], "up": [0, 0, 1],
                   "horizontalFov_deg": fixturegen.HORIZONTAL_FOV_DEG},
        "environment": {"sun": {"enabled": False}, "sky": {"mode": "none"}},
        "lights": {"point": point, "mesh": mesh, "area": []},
    }
    return Package(render, Gltf(document, primitives, []), None)


def floor_below_lamp(package, work):
    """Mean linear radiance of the 2 x 2 pixels of floor right below the lamp (about 0.2 m across), no sky: a matte floor's
    radiance follows its irradiance, so ratios of these are ratios of the light that reaches it. The patch is small because
    a one-sided square lights the floor off its axis less than a sphere does (by the cosine at the emitter, 0.995 at
    the 4 x 4 pixels around, which read 3.95 where these read 3.97)."""
    image = render_rgb(package, work, white_sky=False, samples=LAMP_SAMPLES)
    return float(image[48:50, 31:33].mean())


def test_AC_11_3_a_mesh_light_and_a_point_light_of_equal_watts_give_equal_flux(tmp_path):
    """Contract section 8: a mesh light of area A_REF at the watts of a point light lights the floor the way that point
    light does, as SunFlow's do. LuxCore's emission is one-sided: a square facing the floor puts all its watts into the
    half space below (irradiance P / (pi d^2) right below) where a sphere light spreads them over the whole sphere
    (P / (4 pi d^2)): 4.0 right below at 2 m, the planning measurement."""
    mesh = floor_below_lamp(emitter_package(), tmp_path / "mesh")
    point = floor_below_lamp(emitter_package(light="point"), tmp_path / "point")
    assert point > 0 and mesh > 0
    assert mesh / point == pytest.approx(4.0, abs=0.2)


@pytest.mark.parametrize("shares", [(0.5, 0.5), (0.25, 0.75), (0.1, 0.2, 0.7)])
def test_a_lamp_split_into_two_primitives_emits_the_same_as_one(tmp_path, shares):
    """AC-11-3: the entry's watts are the lamp's, whatever the number of primitives it is made of: each primitive gets
    its share by area (LuxCore spreads `emission.power` over one mesh), so the floor is lit as by the lamp in one piece."""
    whole = floor_below_lamp(emitter_package(), tmp_path / "whole")
    split = floor_below_lamp(emitter_package(shares=shares), tmp_path / "split")
    assert whole > 0
    assert split / whole == pytest.approx(1.0, abs=0.03)


def test_an_invisible_emitter_lights_the_floor_but_is_not_seen(tmp_path):
    """`visibleToCamera` false (a light-source shape at transparency 1): the camera sees the sky where the lamp is, and
    the floor is lit as with the visible lamp."""
    seen, unseen = emitter_package(visible=True), emitter_package(visible=False)
    sky_seen = render_rgb(seen, tmp_path / "seen sky", samples=LAMP_SAMPLES)  # a white sky of radiance 1
    sky_unseen = render_rgb(unseen, tmp_path / "unseen sky", samples=LAMP_SAMPLES)
    sky_seen, sky_unseen = sky_seen[:32], sky_unseen[:32]  # above the horizon: sky and lamp only (the floor lies below)
    lamp = sky_seen.mean(axis=2) > 2.0  # the visible lamp is far brighter than the sky
    assert lamp.sum() >= 20
    assert sky_unseen[lamp] == pytest.approx(1.0, abs=0.02)  # where the invisible one is, there is only sky
    lit_seen, lit_unseen = floor_below_lamp(seen, tmp_path / "seen"), floor_below_lamp(unseen, tmp_path / "unseen")
    assert lit_seen > 0
    assert lit_unseen / lit_seen == pytest.approx(1.0, abs=0.03)


def test_AC_11_3_a_double_sided_emitter_emits_from_its_front_face_only(tmp_path):
    """The exporter counts an emitter's area one-sided, as SunFlow does, so its watts are for one face. LuxCore emits
    from the front face only, and `doubleSided` adds no emission and no copy of the geometry (the reversed copy is for
    unlit panels): facing the floor, the lamp lights it exactly as the single-sided one; turned to face away, it
    lights nothing, doubled up or not."""
    single, double = emitter_package(), emitter_package(double_sided=True)
    scene, _ = build_scene(double, tmp_path / "build", CONFIG)
    assert scene.GetObjectCount() == len(double.gltf.primitives)
    reference = floor_below_lamp(single, tmp_path / "single")
    assert reference > 0
    assert floor_below_lamp(double, tmp_path / "double") / reference == pytest.approx(1.0, abs=0.03)
    away = floor_below_lamp(emitter_package(double_sided=True, facing="up"), tmp_path / "away")
    assert away == 0.0


def objects_materials(scene):
    """The material name of every object, by object name (`o<i>` is primitive i)."""
    props = scene.ToProperties()
    return {name.rsplit(".", 1)[1]: props.Get(f"{name}.material").GetString()
            for name in props.GetAllUniqueSubNames("scene.objects")}


def colour_of(props, key):
    """A colour property read back: LuxCore keeps it as the string "r g b"."""
    return [float(x) for x in props.Get(key).GetString().split()]


def test_scene_counts_know_the_mesh_lights(tmp_path):
    _, _, plain = build(tmp_path / "plain")
    assert plain.mesh_lights == 0
    _, lamp = build_scene(emitter_package(), tmp_path / "lamp", CONFIG)
    assert (lamp.mesh_lights, lamp.point_lights, lamp.notes, lamp.triangles) == (1, 0, (), 4)


def test_AC_11_3_each_primitive_of_a_mesh_light_has_its_own_emitter_material_with_its_share_of_the_watts(tmp_path):
    """The entry's primitives (`node` and `material`) each get a material `e<entry>_<primitive>` carrying
    `power_W x primitive area / entry area`: LuxCore spreads `emission.power` over the one mesh an object is. The other
    primitives keep their ordinary material."""
    package = emitter_package(shares=(0.25, 0.75), colour=(0.5, 0.25, 0.125))
    scene, stats = build_scene(package, tmp_path, CONFIG)
    watts = package.render["lights"]["mesh"][0]["power_W"]
    assert objects_materials(scene) == {"o0": "m0", "o1": "e0_1", "o2": "e0_2"}
    props = scene.ToProperties()
    shares = {name: props.Get(f"scene.materials.{name}.emission.power").GetFloat() for name in ("e0_1", "e0_2")}
    assert shares == pytest.approx({"e0_1": 0.25 * watts, "e0_2": 0.75 * watts}, rel=1e-4)
    assert sum(shares.values()) == pytest.approx(watts, rel=1e-4)
    efficacy = CONFIG.tunables["lightUnits"]["luminousEfficacy_lm_per_W"]
    for name in ("e0_1", "e0_2"):
        assert colour_of(props, f"scene.materials.{name}.emission") == pytest.approx([0.5, 0.25, 0.125], abs=TOLERANCE)
        assert props.Get(f"scene.materials.{name}.emission.efficiency").GetFloat() == pytest.approx(efficacy, abs=TOLERANCE)
        assert props.Get(f"scene.materials.{name}.emission.normalizebycolor").GetBool() is False
        assert props.Get(f"scene.materials.{name}.type").GetString() == "matte"  # the glTF material, mapped as usual
    assert props.Get("scene.materials.m0.emission.power").GetFloat() == 0  # the floor emits nothing
    assert (stats.mesh_lights, stats.notes, stats.triangles) == (1, (), 6)
    assert scene.GetLightCount() == 4  # a LuxCore triangle light per triangle of the emitters


def test_a_mesh_lights_material_is_mapped_as_usual_plus_emission(tmp_path):
    """Roughness 0.3 makes the emitter's surface `glossy2`, as it would be without the light."""
    shiny = {"pbrMetallicRoughness": {"baseColorFactor": [0.2, 0.4, 0.6, 1], "roughnessFactor": 0.3},
             "emissiveFactor": [1, 1, 1]}
    scene, _ = build_scene(emitter_package(emitter_material=shiny), tmp_path, CONFIG)
    props = scene.ToProperties()
    assert props.Get("scene.materials.e0_1.type").GetString() == "glossy2"
    assert props.Get("scene.materials.e0_1.kd").GetString() == "0.2 0.4 0.6"
    assert props.Get("scene.materials.e0_1.emission.power").GetFloat() > 0


@pytest.mark.parametrize("node, material", [(5, EMITTER_MATERIAL), (0, EMITTER_MATERIAL), (EMITTER_NODE, 0),
                                            (EMITTER_NODE, 7)],
                         ids=["other-node", "floor-node", "floor-material", "no-material"])
def test_a_mesh_light_matches_primitives_by_node_and_material_together(tmp_path, node, material):
    """An entry whose (node, material) is carried by no primitive lights nothing and says so; a primitive that has only
    one of the two is not the lamp's."""
    package = emitter_package()
    package.render["lights"]["mesh"][0].update(node=node, material=material)
    scene, stats = build_scene(package, tmp_path, CONFIG)
    assert stats.notes == ("mesh light lamp-1 has no geometry",)
    assert stats.mesh_lights == 0
    assert objects_materials(scene) == {"o0": "m0", "o1": "m1"}
    assert scene.GetLightCount() == 0


def test_a_mesh_light_of_the_floor_makes_the_floor_the_emitter(tmp_path):
    package = emitter_package()
    package.render["lights"]["mesh"][0].update(node=0, material=0)
    scene, stats = build_scene(package, tmp_path, CONFIG)
    assert objects_materials(scene) == {"o0": "e0_0", "o1": "m1"}
    assert stats.mesh_lights == 1


def test_a_black_mesh_light_adds_nothing(tmp_path):
    """As a black point light is skipped: no emitter material, no light, no note."""
    scene, stats = build_scene(emitter_package(colour=(0, 0, 0)), tmp_path, CONFIG)
    assert objects_materials(scene) == {"o0": "m0", "o1": "m1"}
    assert (stats.mesh_lights, stats.notes) == (0, ()) and scene.GetLightCount() == 0


def test_a_primitive_without_area_is_no_emitter_and_the_rest_carries_all_the_watts(tmp_path):
    package = emitter_package(shares=(0.0, 1.0))  # the first strip is a line
    scene, stats = build_scene(package, tmp_path, CONFIG)
    assert objects_materials(scene) == {"o0": "m0", "o1": "m1", "o2": "e0_2"}
    power = scene.ToProperties().Get("scene.materials.e0_2.emission.power").GetFloat()
    assert power == pytest.approx(package.render["lights"]["mesh"][0]["power_W"], rel=1e-4)
    assert (stats.mesh_lights, stats.notes) == (1, ())


@pytest.mark.parametrize("visible", [True, False])
def test_the_camera_cannot_see_an_invisible_emitters_primitives(tmp_path, visible):
    scene, _ = build_scene(emitter_package(shares=(0.5, 0.5), visible=visible), tmp_path, CONFIG)
    props = scene.ToProperties()
    hidden = {name: props.Get(f"scene.objects.{name}.camerainvisible").GetBool() for name in ("o0", "o1", "o2")}
    assert hidden == {"o0": False, "o1": not visible, "o2": not visible}


def test_an_unlit_material_that_emits_is_an_emitter_not_an_unlit_surface(tmp_path):
    """A light-source shape whose material is also unlit stays a light: the unlit id and gain (which would dim it to 1e-4
    and hand its pixels to the film's unlit layers) are not set on it."""
    unlit = {"pbrMetallicRoughness": {"baseColorFactor": [0.9, 0.3, 0.1, 1], "roughnessFactor": 1},
             "extensions": {"KHR_materials_unlit": {}}}
    scene, stats = build_scene(emitter_package(emitter_material=unlit), tmp_path, CONFIG)
    props = scene.ToProperties()
    assert stats.unlit is False and stats.mesh_lights == 1
    assert props.Get("scene.materials.e0_1.id").GetInt() != UNLIT_ID
    assert props.Get("scene.materials.e0_1.emission.gain").GetFloats() == [1.0, 1.0, 1.0]
    assert colour_of(props, "scene.materials.e0_1.emission") == [1.0, 1.0, 1.0]  # the entry's colour, not the panel's


# Ceiling lights of a package of renderer 0.2.0 (T3, AC-19-1), which renderer 0.3.0 still renders (the exporter now writes
# `lights.ceiling` spheres, tested below): each `lights.area[]` entry is a soft light over a room's outline 1 cm under its ceiling,
# emitting its watts downwards, seen by no camera ray and stopping no ray. Real renders (PATHCPU) of a grey floor (z = 0)
# and, when asked, a white ceiling at 2.5 m, read through a narrow camera 1 m above the floor's centre, looking straight
# down at it or straight up.
CEILING_M = 2.5
CEILING_LIGHT_M = CEILING_M - 0.01
K_CEILING_W_PER_M = CONFIG.tunables["lightUnits"]["kCeilingFactor"] * CONFIG.tunables["lightUnits"]["kPoint_W"]
CEILING_SAMPLES = 256


def outline(side, z=CEILING_LIGHT_M):
    """A square room's outline of `side` metres around the origin at height z, counter-clockwise seen from below."""
    h = side / 2
    return [[-h, -h, z], [-h, h, z], [h, h, z], [h, -h, z]]


def area_entry(polygon, *, power_W, colour=(1, 1, 1), visible=False, one_sided=True, room="room-1"):
    return {"kind": "ceilingLight", "roomId": room, "polygon": polygon, "normal": [0, 0, -1], "power_W": power_W,
            "color": list(colour), "oneSided": one_sided, "visibleToCamera": visible}


def ceiling_package(side, *, ceiling=True, look="down", entries=None, visible=False):
    """A square room of `side` metres: its grey floor (8 m square, wider than any room here), its white ceiling facing
    down when `ceiling`, and its ceiling light at K_CEILING x sqrt(side^2) watts (contract section 8), or `entries`
    instead; no sun, no sky, no point light. The 32 x 32 camera, 10 degrees wide, is 1 m above the floor's centre and
    looks `look`: "down" at the floor, "up" at the ceiling."""
    primitives = [rectangle(-FLOOR_SIDE_M / 2, FLOOR_SIDE_M / 2, -FLOOR_SIDE_M / 2, FLOOR_SIDE_M / 2, 0, "up", 0, 0)]
    if ceiling:
        primitives.append(rectangle(-side / 2, side / 2, -side / 2, side / 2, CEILING_M, "down", 1, 1))
    if entries is None:
        entries = [area_entry(outline(side), power_W=K_CEILING_W_PER_M * side, visible=visible)]
    floor = {"pbrMetallicRoughness": {"baseColorFactor": [0.5, 0.5, 0.5, 1], "roughnessFactor": 1}}
    white = {"pbrMetallicRoughness": {"baseColorFactor": [0.8, 0.8, 0.8, 1], "roughnessFactor": 1}}
    render = {
        "image": {"width": 32, "height": 32},
        "camera": {"position": [0, 0, 1], "forward": [0, 0, -1 if look == "down" else 1], "up": [0, 1, 0],
                   "horizontalFov_deg": 10.0},
        "environment": {"sun": {"enabled": False}, "sky": {"mode": "none"}},
        "lights": {"point": [], "mesh": [], "area": entries},
    }
    return Package(render, Gltf({"materials": [floor, white]}, primitives, []), None)


def seen(package, work, samples=CEILING_SAMPLES):
    """Mean linear radiance of what the narrow camera sees, no sky: the floor's centre (whose radiance follows the light
    that reaches it) or the ceiling's."""
    return float(render_rgb(package, work, white_sky=False, samples=samples).mean())


def view_factor_to_a_square_above(side, height):
    """The view factor from a small floor patch to a parallel square of `side` centred `height` above it: four times
    that to a rectangle with a corner above the patch (Howell's catalogue, B-2)."""
    x = y = side / 2 / height
    corner = (x / math.sqrt(1 + x * x) * math.atan(y / math.sqrt(1 + x * x))
              + y / math.sqrt(1 + y * y) * math.atan(x / math.sqrt(1 + y * y))) / (2 * math.pi)
    return 4 * corner


def test_AC_19_1_a_ceiling_light_lights_the_floor_and_is_not_seen(tmp_path):
    """A 4 x 4 m room with its ceiling light on: its floor is lit; looking up, the camera sees the ceiling, lit by the
    floor's light, and not the light 1 cm in front of it, which a camera that may see it shows as a glowing panel many
    times brighter. And the light gives all its watts, though it stops no ray: under a 3 x 3 m light (open above, so
    the light is direct only) the floor's centre has the radiance of a matte floor of albedo 0.5 under a Lambertian
    square of exitance P x efficacy / area seen under its view factor, (0.5 / pi) x (P x efficacy / 9) x F(3 m)."""
    floor = seen(ceiling_package(4), tmp_path / "floor")
    ceiling = seen(ceiling_package(4, look="up"), tmp_path / "ceiling")
    glowing = seen(ceiling_package(4, look="up", visible=True), tmp_path / "glowing")
    direct = seen(ceiling_package(3, ceiling=False), tmp_path / "direct")
    efficacy = CONFIG.tunables["lightUnits"]["luminousEfficacy_lm_per_W"]
    expected = 0.5 / math.pi * (K_CEILING_W_PER_M * 3 * efficacy / 9) * view_factor_to_a_square_above(3, CEILING_LIGHT_M)
    print(f"AC-19-1 4 x 4 m room: floor {floor:.4f}, ceiling seen {ceiling:.4f}, the light seen {glowing:.4f}; "
          f"3 x 3 m, direct only: floor {direct:.4f}, expected {expected:.4f}")
    assert floor > 0.1
    assert ceiling > 0.01 * floor  # the ceiling is there, lit by the room
    assert ceiling < glowing / 5  # and it is not the light
    assert direct == pytest.approx(expected, rel=0.03)  # the transparent emitter loses no energy


def test_the_ceiling_behind_a_ceiling_light_still_reflects_into_the_room(tmp_path):
    """The light stops no ray: the room's light still reaches the ceiling and comes back off it, so a room with its
    white ceiling has a brighter floor than one without, as under any lamp. (A light that stopped rays would hide the
    ceiling from the room: the two floors would be equal, and the ceiling black.)"""
    open_top = seen(ceiling_package(4, ceiling=False), tmp_path / "open")
    closed = seen(ceiling_package(4), tmp_path / "closed")
    print(f"floor under a 4 x 4 m ceiling light: {open_top:.4f} without the ceiling, {closed:.4f} with it")
    assert closed > 1.02 * open_top


def test_a_ceiling_light_hides_no_lamp_from_the_ceiling(tmp_path):
    """A lamp hanging under the ceiling lights it through the ceiling light, shadow rays included: the ceiling seen from
    below is as bright as without the ceiling light (here a dim one, 1 mW, so that the lamp's light is all there is)."""
    lamp = {"position": [0.5, 0, 2.0], "radius_m": fixturegen.LAMP_RADIUS_M, "color": [1, 1, 1], "power_W": 60.0}
    alone = ceiling_package(4, look="up", entries=[])
    under = ceiling_package(4, look="up", entries=[area_entry(outline(4), power_W=1e-3)])
    for package in (alone, under):
        package.render["lights"]["point"] = [lamp]
    without, with_light = seen(alone, tmp_path / "alone", samples=128), seen(under, tmp_path / "under", samples=128)
    assert without > 1
    assert with_light / without == pytest.approx(1.0, abs=0.01)


def test_AC_19_1_power_follows_root_area(tmp_path):
    """Rooms of 9 and 36 m2 at K_CEILING x sqrt(area) watts (contract section 8): the light at the floor's centre is in
    the ratio the sqrt(area) law and the distance give. Each light spreads its watts over its area, and the centre sees
    it under the view factor of a square 2.49 m above: (6 / 36 x F(6 m)) / (3 / 9 x F(3 m)) = 1.026. (Watts in
    proportion to the area would give 2.05; the same watts for both, 0.51.)"""
    small = seen(ceiling_package(3, ceiling=False), tmp_path / "9 m2")
    large = seen(ceiling_package(6, ceiling=False), tmp_path / "36 m2")
    expected = ((math.sqrt(36) / 36 * view_factor_to_a_square_above(6, CEILING_LIGHT_M))
                / (math.sqrt(9) / 9 * view_factor_to_a_square_above(3, CEILING_LIGHT_M)))
    print(f"AC-19-1 floor centre: 9 m2 {small:.4f}, 36 m2 {large:.4f}, ratio {large / small:.4f}, expected {expected:.4f}")
    assert small > 0
    assert large / small == pytest.approx(expected, rel=0.05)


def test_a_ceiling_light_wound_the_other_way_still_faces_its_normal(tmp_path):
    """The renderer turns the triangles to face the entry's `normal`, whatever the polygon's winding."""
    reference = seen(ceiling_package(4, ceiling=False), tmp_path / "wound", samples=64)
    turned = [area_entry(outline(4)[::-1], power_W=K_CEILING_W_PER_M * 4)]
    other = seen(ceiling_package(4, ceiling=False, entries=turned), tmp_path / "turned", samples=64)
    assert reference > 0
    assert other / reference == pytest.approx(1.0, abs=0.03)


def test_each_ceiling_light_is_one_emitting_object_that_stops_no_ray(tmp_path):
    """One mesh, object and material per entry, of its watts and colour (contract section 8, as a mesh light's emission):
    LuxCore spreads `emission.power` over the one object. The object is invisible to the camera and its material fully
    transparent, so no ray stops at it: the ceiling behind is seen and lit (the tests above)."""
    l_shape = [[0, 0, 2.49], [6, 0, 2.49], [6, -3, 2.49], [3, -3, 2.49], [3, -6, 2.49], [0, -6, 2.49]]
    entries = [area_entry(outline(3), power_W=29.5, colour=(1.0, 0.8, 0.6)),
               area_entry(l_shape, power_W=51.1, room="room-2")]
    scene, stats = build_scene(ceiling_package(3, entries=entries), tmp_path, CONFIG)
    props = scene.ToProperties()
    efficacy = CONFIG.tunables["lightUnits"]["luminousEfficacy_lm_per_W"]
    assert stats.area_lights == 2 and stats.notes == ()
    assert stats.triangles == 4  # the package's, floor and ceiling: the lights are not in the .glb
    for number, entry in enumerate(entries):
        material, obj = f"scene.materials.c{number}", f"scene.objects.c{number}"
        assert props.Get(f"{obj}.material").GetString() == f"c{number}"
        assert props.Get(f"{obj}.camerainvisible").GetBool() is True
        assert props.Get(f"{material}.emission.power").GetFloat() == pytest.approx(entry["power_W"], rel=1e-6)
        assert colour_of(props, f"{material}.emission") == pytest.approx(entry["color"], abs=TOLERANCE)
        assert props.Get(f"{material}.emission.efficiency").GetFloat() == pytest.approx(efficacy, abs=TOLERANCE)
        assert props.Get(f"{material}.emission.normalizebycolor").GetBool() is False
        for side in ("front", "back"):  # LuxCore: transparency 0 lets every ray through, from either side
            assert props.Get(f"{material}.transparency.{side}").GetString() == "0"
        assert props.Get(f"{material}.kd").GetString() == "0 0 0"
    assert scene.GetLightCount() == 2 + 4  # a LuxCore triangle light per triangle: the square's 2, the L's 4


def test_a_black_ceiling_light_adds_nothing(tmp_path):
    entries = [area_entry(outline(3), power_W=29.5, colour=(0, 0, 0))]
    scene, stats = build_scene(ceiling_package(3, entries=entries), tmp_path, CONFIG)
    assert (stats.area_lights, stats.notes, scene.GetLightCount()) == (0, (), 0)


def test_a_ceiling_light_without_area_adds_nothing_and_says_so(tmp_path):
    entries = [area_entry([[0, 0, 2.49], [1, 0, 2.49], [3, 0, 2.49]], power_W=10.0)]
    scene, stats = build_scene(ceiling_package(3, entries=entries), tmp_path, CONFIG)
    assert (stats.area_lights, stats.notes, scene.GetLightCount()) == (0, ("ceiling light room-1 has no area",), 0)


def test_a_two_sided_area_light_is_rendered_one_sided_and_says_so(tmp_path):
    """The exporter writes `oneSided` true; LuxCore emits from the front face only."""
    entries = [area_entry(outline(3), power_W=29.5, one_sided=False)]
    _, stats = build_scene(ceiling_package(3, entries=entries), tmp_path, CONFIG)
    assert stats.area_lights == 1
    assert stats.notes == ("ceiling light room-1 is two-sided: rendered one-sided",)


# Ceiling lights as SunFlow's sphere (AC-19-1, design section 6.4): each `lights.ceiling[]` entry is a LuxCore `sphere`
# light, as a point light is, in the default light group, that no camera ray sees and that casts the soft shadow of its
# radius. Renders (PATHCPU) from the camera of `emitter_package`, 3 m back and 1 m up, looking along +y at the floor
# below the light (rows 48 to 50, columns 31 to 33 of its 64 x 64 image) and at the sky above the horizon.
SPHERE_RADIUS_M = CONFIG.tunables["ceilingLight"]["radius_m"]
SPHERE_HEIGHT_M = 2.25
SPHERE_WATTS = 60.0


def sphere_entry(*, position=(0, 0, SPHERE_HEIGHT_M), power_W=SPHERE_WATTS, radius_m=SPHERE_RADIUS_M, colour=(1, 1, 1),
                 room="room-1", visible=False):
    return {"kind": "ceilingLight", "roomId": room, "position": list(position), "radius_m": radius_m, "power_W": power_W,
            "color": list(colour), "visibleToCamera": visible}


def box(x0, x1, y0, y1, z0, z1, material=0, node=7):
    """A closed box as one primitive: six quads of four vertices, their normals pointing out."""
    faces = [((0, 0, 1), [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]),
             ((0, 0, -1), [(x0, y0, z0), (x0, y1, z0), (x1, y1, z0), (x1, y0, z0)]),
             ((0, -1, 0), [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)]),
             ((0, 1, 0), [(x1, y1, z0), (x0, y1, z0), (x0, y1, z1), (x1, y1, z1)]),
             ((-1, 0, 0), [(x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1)]),
             ((1, 0, 0), [(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)])]
    corners = np.array([corner for _, quad in faces for corner in quad], dtype=np.float32)
    normals = np.array([normal for normal, _ in faces for _ in range(4)], dtype=np.float32)
    indices = np.array([[4 * face, 4 * face + 1, 4 * face + 2, 4 * face, 4 * face + 2, 4 * face + 3]
                        for face in range(len(faces))], dtype=np.uint32).reshape(-1, 3)
    return Primitive(corners, normals, None, indices, material, node)


def sphere_package(*entries, plate=False):
    """`emitter_package`'s grey floor and camera, no lamp, the ceiling spheres `entries` (one over the floor's centre when
    none is given); with `plate` a 0.8 m square slab, 5 cm thick, hovering 1.2 m above the floor under the sphere."""
    package = emitter_package(light="point")
    package.render["lights"]["point"] = []
    package.render["lights"]["ceiling"] = list(entries) or [sphere_entry()]
    if plate:
        package.gltf.primitives.append(box(-0.4, 0.4, -0.4, 0.4, 1.2, 1.25))
    return package


def floor_patches(package, work):
    """Mean linear radiance of the floor right below the light (2 x 2 pixels, as `floor_below_lamp`) and of two patches of
    floor 1.5 m to either side of it (4 x 3 pixels: left and right agree, whichever way the camera's X runs)."""
    image = render_rgb(package, work, white_sky=False, samples=LAMP_SAMPLES)
    beside = (image[48:51, 5:9].mean() + image[48:51, 55:59].mean()) / 2
    return float(image[48:50, 31:33].mean()), float(beside)


def test_AC_19_1_a_ceiling_sphere_casts_a_shadow(tmp_path):
    """A slab hovering under the sphere shades the floor below it: there the floor reads less than half what it reads
    1.5 m to the side (where the sphere's light arrives at 0.83 of the angle and 0.4 of the distance squared, so 0.57 of
    the floor-centre's), and less than half what the same spot reads without the slab. The sphere is a light of the
    room, not a glow: objects in the room shade it."""
    open_below, open_beside = floor_patches(sphere_package(), tmp_path / "open")
    shaded_below, shaded_beside = floor_patches(sphere_package(plate=True), tmp_path / "shaded")
    print(f"AC-19-1 floor below / beside the light: open {open_below:.4f} / {open_beside:.4f}, "
          f"under a slab {shaded_below:.4f} / {shaded_beside:.4f}")
    assert open_below > 0.05 and open_beside > 0.03  # the sphere lights the floor
    assert shaded_below < 0.5 * shaded_beside
    assert shaded_below < 0.5 * open_below
    assert shaded_beside == pytest.approx(open_beside, rel=0.1)  # the slab shades its own shadow only


def test_AC_19_1_a_ceiling_sphere_casts_a_soft_shadow(tmp_path):
    """The sphere has its 20 cm radius: the edge of the slab's shadow on the floor is a penumbra 0.46 m wide (2 x 0.2 x
    1.2 / 1.05), 8 pixels of the camera's row of floor at 0.058 m a pixel, 6 of them between 10 and 90 % of the way from
    the shadow to the light; a point light's edge (radius 1 mm) is the film filter's 3."""
    def penumbra_pixels(package, work):
        row = render_rgb(package, work, white_sky=False, samples=LAMP_SAMPLES)[48:51].mean(axis=(0, 2))
        edge, dark = row[8:28], row[31:33].mean()  # the left edge of the shadow, from the light's side to the umbra
        edge = edge[edge.argmax():]  # the lit floor rises towards the shadow; the edge starts at its peak
        between = (edge > dark + 0.1 * (edge[0] - dark)) & (edge < dark + 0.9 * (edge[0] - dark))
        return int(between.sum())

    soft = penumbra_pixels(sphere_package(plate=True), tmp_path / "soft")
    sharp = penumbra_pixels(sphere_package(sphere_entry(radius_m=0.001), plate=True), tmp_path / "sharp")
    print(f"AC-19-1 shadow edge: {soft} pixels from the 20 cm sphere, {sharp} from a 1 mm one")
    assert soft >= 5
    assert soft >= sharp + 2


def test_AC_19_1_the_sphere_is_not_seen(tmp_path):
    """Over a white sky of radiance 1, the pixels where the sphere is (it is 22.6 degrees up, 20 cm across at 3.25 m: a
    disc of about 7 pixels at row 10) read 1.0 like the sky around them: no camera ray ends at a sphere light. It lights
    the floor all the same."""
    package = sphere_package(sphere_entry(power_W=SPHERE_WATTS * 100))  # 100 times the watts: seen, it would be far above 1
    sky = render_rgb(package, tmp_path / "sky", samples=LAMP_SAMPLES)[:32]
    assert sky[4:17, 24:41] == pytest.approx(1.0, abs=0.02)
    assert sky == pytest.approx(1.0, abs=0.02)
    assert floor_patches(sphere_package(), tmp_path / "floor")[0] > 0.05


def test_AC_19_1_a_ceiling_sphere_gives_its_watts(tmp_path):
    """Right below it, at 2.25 m, the floor gets what a point light of those watts gives (a sphere light spreads them as
    one does): irradiance P x efficacy / (4 pi d^2), a matte floor of albedo 0.5 reading 0.5 / pi of that."""
    below, _ = floor_patches(sphere_package(), tmp_path / "watts")
    efficacy = CONFIG.tunables["lightUnits"]["luminousEfficacy_lm_per_W"]
    expected = 0.5 / math.pi * SPHERE_WATTS * efficacy / (4 * math.pi * SPHERE_HEIGHT_M ** 2)
    print(f"AC-19-1 floor below the sphere: {below:.4f}, expected {expected:.4f}")
    assert below == pytest.approx(expected, rel=0.05)


def test_a_ceiling_sphere_is_a_sphere_light_of_the_entrys_values(tmp_path):
    """One LuxCore `sphere` light per entry, as a point light is (position, radius, colour as it is, watts, efficacy,
    `normalizebycolor` off), in LuxCore's default light group 0 and nothing else: no geometry, no object."""
    entries = [sphere_entry(position=(1.0, -2.0, 2.25), power_W=71.0, colour=(1.0, 0.5, 0.25)),
               sphere_entry(position=(5.0, 3.0, 2.75), power_W=33.0, radius_m=0.3, room="room-2")]
    package = sphere_package(*entries)
    scene, stats = build_scene(package, tmp_path, CONFIG)
    props = scene.ToProperties()
    efficacy = CONFIG.tunables["lightUnits"]["luminousEfficacy_lm_per_W"]
    spheres = lights_of_type(scene, "sphere")
    assert stats.ceiling_lights == 2 and stats.point_lights == 0 and stats.area_lights == 0 and stats.notes == ()
    assert len(spheres) == 2 and scene.GetLightCount() == 2
    assert stats.triangles == 2  # the floor: the spheres are not in the .glb
    for (name, _), entry in zip(sorted(spheres), entries):
        assert props.Get(f"{name}.position").GetFloats() == pytest.approx(entry["position"], abs=TOLERANCE)
        assert props.Get(f"{name}.radius").GetFloat() == pytest.approx(entry["radius_m"], abs=TOLERANCE)
        assert props.Get(f"{name}.power").GetFloat() == pytest.approx(entry["power_W"], abs=TOLERANCE)
        assert props.Get(f"{name}.efficiency").GetFloat() == pytest.approx(efficacy, abs=TOLERANCE)
        assert props.Get(f"{name}.color").GetFloats() == pytest.approx(entry["color"], abs=TOLERANCE)
        assert props.Get(f"{name}.normalizebycolor").GetBool() is False
        assert props.Get(f"{name}.id").GetInt() == 0  # the default light group, where the other lights are


def test_ceiling_spheres_and_point_lights_number_their_lights_apart(tmp_path):
    """A package with both keeps both: the point lights `p<i>` and the ceiling spheres, none replacing another."""
    package = sphere_package(sphere_entry(), sphere_entry(position=(3, 0, 2.25), room="room-2"))
    package.render["lights"]["point"] = [{"position": [0, 1, 1], "radius_m": 0.0325, "color": [1, 1, 1], "power_W": 10.0}]
    scene, stats = build_scene(package, tmp_path, CONFIG)
    names = [name for name, _ in lights_of_type(scene, "sphere")]
    assert (stats.point_lights, stats.ceiling_lights) == (1, 2)
    assert len(names) == len(set(names)) == 3


def test_a_ceiling_sphere_leaves_the_sky_markers_light_group_alone(tmp_path):
    """The sky marker owns light group 1 (Task 3): a package with a sky picture by day and a ceiling sphere keeps the
    marker there and the sphere in group 0, so the film's group-1 layer is still only the sky's."""
    package = sky_package(png_of(np.full((4, 8, 3), GREY, dtype=np.uint8)), sun=True)
    package.render["lights"]["ceiling"] = [sphere_entry()]
    scene, stats = build_scene(package, tmp_path, CONFIG)
    props = scene.ToProperties()
    assert stats.sky_picture is not None and stats.ceiling_lights == 1
    assert props.Get(f"scene.lights.{SKY_MARKER_LIGHT}.id").GetInt() == SKY_MARKER_GROUP
    [(name, _)] = lights_of_type(scene, "sphere")
    assert props.Get(f"{name}.id").GetInt() == 0 != SKY_MARKER_GROUP
    groups = {light: props.Get(f"{light}.id").GetInt() for light in props.GetAllUniqueSubNames("scene.lights")}
    assert [light for light, group in groups.items() if group == SKY_MARKER_GROUP] == [f"scene.lights.{SKY_MARKER_LIGHT}"]


def test_a_ceiling_sphere_that_asks_to_be_seen_is_not_and_says_so(tmp_path):
    """`visibleToCamera` is false in every package the exporter writes; a sphere light has no body for a camera ray to
    end at, so an entry that says true is rendered like the others, with a note."""
    package = sphere_package(sphere_entry(visible=True))
    scene, stats = build_scene(package, tmp_path / "scene", CONFIG)
    assert stats.ceiling_lights == 1
    assert stats.notes == ("ceiling light room-1 is visible to the camera: rendered invisible",)
    sky = render_rgb(package, tmp_path / "sky", samples=LAMP_SAMPLES)[:32]
    assert sky == pytest.approx(1.0, abs=0.02)


def test_a_black_ceiling_sphere_adds_nothing(tmp_path):
    package = sphere_package(sphere_entry(colour=(0, 0, 0)))
    scene, stats = build_scene(package, tmp_path, CONFIG)
    assert (stats.ceiling_lights, stats.notes, scene.GetLightCount()) == (0, (), 0)


def test_a_package_without_a_ceiling_array_has_no_sphere(tmp_path):
    """`lights.ceiling` is optional: a Plan 2 package has none."""
    package = emitter_package(light="point")
    assert "ceiling" not in package.render["lights"]
    scene, stats = build_scene(package, tmp_path, CONFIG)
    assert (stats.ceiling_lights, stats.point_lights) == (0, 1)


def test_AC_19_1_a_plan2_package_still_renders_its_area_lights(tmp_path):
    """Review Focus 4. A package of renderer 0.2.0 (`lights.area` polygons, no `lights.ceiling`) renders as before: its
    polygon is the emitting mesh it was, and its floor is lit as the polygon's watts give (the Plan 2 tests above)."""
    package = ceiling_package(4)
    assert "ceiling" not in package.render["lights"] and len(package.render["lights"]["area"]) == 1
    scene, stats = build_scene(package, tmp_path / "scene", CONFIG)
    assert (stats.area_lights, stats.ceiling_lights, stats.notes) == (1, 0, ())
    assert scene.GetLightCount() == 2 + 0  # the polygon's two triangles
    assert seen(package, tmp_path / "floor") > 0.1


# The sky texture (G11, AC-12-3): the equirectangular map the exporter builds (SH3D's sky in the top half, its mirror
# below) is a LuxCore `infinite` light that faces as SunFlow's `ibl` does, the sun kept. Real renders (PATHCPU) of the
# sky alone, or of a white floor under it.
SKY_GAIN = CONFIG.tunables["sky"]["textureGain"]  # what the exporter writes as `sky.texture.gain`
NIGHT_FACTOR = CONFIG.tunables["sky"]["textureNightFactor"]
SKY_SAMPLES = 16
RED, GREEN, BLUE, GREY = (255, 0, 0), (0, 255, 0), (0, 0, 255), (128, 128, 128)
GREY_LINEAR = (128 / 255) ** 2.2  # the map is decoded with gamma 2.2
LOOK_DOWN = {"forward": (0, 0, -1), "up": (0, 1, 0)}


def png_of(pixels):
    """PNG bytes of an (height, width, 3) uint8 array."""
    out = io.BytesIO()
    Image.fromarray(pixels).save(out, format="PNG")
    return out.getvalue()


def sky_map(width=64, height=32):
    """A mid-grey equirectangular map (PNG bytes) with a red block at its horizontal centre and a green one at a quarter
    of its width, both on the horizon (the middle row, 22.5 degrees up and down), and its top quarter blue (from 45
    degrees up to the zenith)."""
    pixels = np.full((height, width, 3), GREY, dtype=np.uint8)
    rows = slice(height // 2 - height // 8, height // 2 + height // 8)
    for column, colour in ((width // 2, RED), (width // 4, GREEN)):
        pixels[rows, column - width // 16:column + width // 16] = colour
    pixels[:height // 4] = BLUE
    return png_of(pixels)


def sky_package(image, *, sun=True, floor=False, forward=(-1, 0, 0), up=(0, 0, 1), fov_deg=10.0, size=8):
    """The sky texture `image` (glTF image 0) seen from 1.5 m above the origin along `forward`, with nothing else, or
    with a white matte floor (100 m square, z = 0) when `floor` is on. The sun, when on, is high in the south-east, out
    of every view here."""
    primitives = [rectangle(-50, 50, -50, 50, 0, "up", 0, 0)] if floor else []
    document = {"materials": [{"pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "roughnessFactor": 1}}]}
    texture = {"image": 0, "xOffset": 0.0, "mirroredBelowHorizon": True, "gain": SKY_GAIN}
    render = {
        "image": {"width": size, "height": size},
        "camera": {"position": [0, 0, 1.5], "forward": list(forward), "up": list(up), "horizontalFov_deg": fov_deg},
        "environment": {"sun": {"enabled": sun, "direction": SUN_DIRECTION, "turbidity": 6},
                        "sky": {"mode": "texture", "texture": texture}},
        "lights": {"point": [], "mesh": [], "area": []},
    }
    return Package(render, Gltf(document, primitives, [image]), None)


def centre_of(image):
    """Mean linear RGB of the 2 x 2 pixels at the centre of a rendered image."""
    middle = image.shape[0] // 2
    return image[middle - 1:middle + 1, middle - 1:middle + 1].mean(axis=(0, 1))


def test_AC_12_3_the_sky_image_faces_where_sunflow_puts_it(tmp_path):
    """SunFlow's `ibl` (PR:294-295: center -X, up +Y of Java 3D, +Z of C) shows, in frame C, the image's horizontal
    centre along -X, a quarter of its width along -Y, three quarters along +Y and its top rows towards +Z. Grey
    elsewhere: +X and +Y see neither block (+Y green would be the image mirrored), and the grey is decoded with gamma
    2.2. Up and down are looked at 63 degrees from the horizon, not at the poles, where LuxCore's lookup blends the top
    row with the bottom one."""
    image = sky_map()
    level = (0, 0, 1)
    views = {"-X": (-1, 0, 0), "-Y": (0, -1, 0), "+X": (1, 0, 0), "+Y": (0, 1, 0),
             "up": (-1, 0, 2), "down": (-1, 0, -2)}
    seen = {name: centre_of(render_rgb(sky_package(image, forward=forward, up=level), tmp_path / name, white_sky=False,
                                       samples=SKY_SAMPLES)) / SKY_GAIN
            for name, forward in views.items()}
    assert seen["-X"] == pytest.approx([1, 0, 0], abs=0.05), "the centre: red"
    assert seen["-Y"] == pytest.approx([0, 1, 0], abs=0.05), "a quarter of the width: green"
    assert seen["+X"] == pytest.approx([GREY_LINEAR] * 3, abs=0.01), "the image's edge: neither, grey"
    assert seen["+Y"] == pytest.approx([GREY_LINEAR] * 3, abs=0.01), "three quarters: neither, grey"
    assert seen["up"] == pytest.approx([0, 0, 1], abs=0.05), "the top rows: blue"
    assert seen["down"] == pytest.approx([GREY_LINEAR] * 3, abs=0.01), "the bottom rows: grey"


def test_AC_12_3_no_seam_at_the_horizon(tmp_path):
    """A sky brighter towards the horizon over its mirror (the map the exporter builds), seen level: the rows just above
    and just below the horizon differ less than two rows 10 px apart above it."""
    width, height = 64, 32
    top = np.repeat(np.linspace(40, 230, height // 2).astype(np.uint8)[:, None], width, axis=1)
    pixels = np.repeat(np.concatenate([top, top[::-1]])[:, :, None], 3, axis=2)
    image = render_rgb(sky_package(png_of(pixels), fov_deg=60.0, size=32), tmp_path, white_sky=False,
                       samples=SKY_SAMPLES)
    rows = image.mean(axis=(1, 2))
    above, below = rows[15], rows[16]
    assert abs(above - below) < abs(rows[5] - above), rows


def test_the_sun_stays_with_a_sky_texture(tmp_path):
    """By day: the sun and the texture as an `infinite` light at `sky.texture.gain` times the sun-height factor k(60
    degrees) (three components, R4); no physical sky, no note. (LuxCore reports the gamma of a loaded map as 1, the map
    being linear by then: the render of test_AC_12_3_the_sky_image_faces_where_sunflow_puts_it checks the 2.2.)"""
    package = sky_package(sky_map())
    scene, stats = build_scene(package, tmp_path, CONFIG)
    [(sun, props)] = lights_of_type(scene, "sun")
    toward_the_sun = np.array(SUN_DIRECTION) / np.linalg.norm(SUN_DIRECTION)  # LuxCore keeps the direction normalised
    assert props.Get(f"{sun}.dir").GetFloats() == pytest.approx(toward_the_sun, abs=FLOAT32_TOLERANCE)
    assert lights_of_type(scene, "sky2") == []
    [(sky, props)] = lights_of_type(scene, "infinite")
    # by day the picture dims as the physical sky does by the sun's height (k, AC-12-3); GetFloats() is float32
    gain = SKY_GAIN * sky_factors.sky_factor(SUN_ELEVATION_DEG, CONFIG.tunables)
    assert props.Get(f"{sky}.gain").GetFloats() == pytest.approx([gain] * 3, rel=1e-6)
    assert Path(props.Get(f"{sky}.file").GetString()).read_bytes() == package.gltf.images[0]
    assert (stats.sun, stats.notes) == (True, ())


NIGHT_DIM_SAMPLES = 64  # final review m5: at SKY_SAMPLES (16) the 2 x 2 centre's ratio varied by 1 % (sd), up to 6 %


def test_a_night_sky_texture_is_dim(tmp_path):
    """Sun off: the texture lights a white floor at `sky.textureNightFactor` x what it gives by day (the day scene
    rendered without its sun, its gain `sky.texture.gain` x k(60 degrees): the factor divides out), within 5 %, on the mean
    of the whole floor at NIGHT_DIM_SAMPLES (two renders of different
    scenes, so their noise is independent: over 60 runs the ratio varied by a standard deviation of 0.3 % per channel, the
    worst by 1.5 %; with the 2 x 2 centre at 16 samples, 1 % and 6 %: the flake)."""
    day = sky_package(sky_map(), floor=True, **LOOK_DOWN)
    day_scene, _ = build_scene(day, tmp_path / "day", CONFIG)
    day_scene.DeleteLight("sun")
    night = sky_package(sky_map(), sun=False, floor=True, **LOOK_DOWN)
    night_scene, stats = build_scene(night, tmp_path / "night", CONFIG)
    assert stats.sun is False and lights_of_type(night_scene, "sun") == []

    by_day = render_rgb(day, tmp_path / "day", white_sky=False, scene=day_scene,
                        samples=NIGHT_DIM_SAMPLES).mean(axis=(0, 1))
    at_night = render_rgb(night, tmp_path / "night", white_sky=False, scene=night_scene,
                          samples=NIGHT_DIM_SAMPLES).mean(axis=(0, 1))
    assert by_day.min() > 0
    day_factor = sky_factors.sky_factor(SUN_ELEVATION_DEG, CONFIG.tunables)  # the day picture's gain carries k(e)
    assert at_night / by_day == pytest.approx([NIGHT_FACTOR / day_factor] * 3, rel=0.05)


def test_an_unreadable_sky_texture_is_a_note_and_the_physical_sky_by_day(tmp_path):
    """A map that does not decode lights nothing: a note says so, and the physical sky is rendered by day instead."""
    for sun in (True, False):
        scene, stats = build_scene(sky_package(b"corrupt", sun=sun), tmp_path / str(sun), CONFIG)
        assert lights_of_type(scene, "infinite") == []
        assert len(lights_of_type(scene, "sky2")) == (1 if sun else 0)
        assert len(stats.notes) == 1 and "sky texture" in stats.notes[0]


# The sky by sun elevation (AC-12-3, TH-11; design section 6.5): by day a sky picture's gain is `sky.texture.gain` x k(e) x
# t(e) (it dims as LuxCore's physical sky does as the sun gets low, then fades through twilight); the physical sky's `gain`
# (LuxCore's light property of that name, set for every light) is t(e) below the horizon only. The sun flag, not the
# elevation, decides day or night. The factors are read from `sky_factors`, whose own tests pin their values.
TWILIGHT_SAMPLES = 128


def sky_factor(elevation_deg):
    return sky_factors.sky_factor(elevation_deg, CONFIG.tunables)


def twilight_factor(elevation_deg):
    return sky_factors.twilight_factor(elevation_deg, CONFIG.tunables)


def picture_gain(scene):
    """The gain of the scene's one `infinite` light (the sky picture), its three components."""
    [(name, props)] = lights_of_type(scene, "infinite")
    return props.Get(f"{name}.gain").GetFloats()


def sky2_gain(scene):
    """The gain of the scene's physical sky, its three components (LuxCore lists 1 1 1 for a light with none set)."""
    [(name, props)] = lights_of_type(scene, "sky2")
    return props.Get(f"{name}.gain").GetFloats()


def sky_properties_of(package, tmp_path):
    """What `_add_sky` alone writes for `package`'s environment, as (Properties, notes): bare, so that a property it does
    not set is not there (a built scene lists a default for every light property)."""
    (tmp_path / "lux").mkdir(parents=True)
    props, notes = pyluxcore.Properties(), []
    scene_loader._add_sky(props, package.render["environment"], package.gltf, tmp_path / "lux", CONFIG.tunables, notes)
    return props, notes


@pytest.mark.parametrize("elevation", [60, 42.85, 15, 3.87, 0.5, -2, -4.2])
def test_AC_12_3_the_sky_picture_follows_the_physical_sky_by_elevation(tmp_path, elevation):
    """By day the picture's gain is `sky.texture.gain` x k(e) x t(e) of the sun's elevation, up to the lowest elevation the
    sun is still on at (-4.2 degrees is above TH-11's -4.3: its sine is above -0.075)."""
    package = sky_package(sky_map())
    fixturegen.sun_at(package.render, elevation)
    assert package.render["environment"]["sun"]["enabled"] is True
    scene, stats = build_scene(package, tmp_path, CONFIG)
    assert picture_gain(scene) == pytest.approx([SKY_GAIN * sky_factor(elevation)] * 3, rel=1e-6)
    assert stats.sky_picture == package.gltf.images[0]


def test_AC_12_3_the_physical_sky_is_unchanged_above_the_horizon_and_fades_below(tmp_path):
    """`sky2` gets no `gain` at 10 degrees (the model as it is), and t(e) on all three components at -2 degrees."""
    above = load_package(fixturegen.make_package(tmp_path / "above package", sun=True))
    fixturegen.sun_at(above.render, 10)
    props, notes = sky_properties_of(above, tmp_path / "above")
    assert props.Get("scene.lights.sky.type").GetString() == "sky2"
    assert not props.IsDefined("scene.lights.sky.gain")
    assert notes == []
    assert sky2_gain(build_scene(above, tmp_path / "above built", CONFIG)[0]) == pytest.approx([1.0] * 3)

    below = load_package(fixturegen.make_package(tmp_path / "below package", sun=True))
    fixturegen.sun_at(below.render, -2)
    assert below.render["environment"]["sun"]["enabled"] is True
    props, notes = sky_properties_of(below, tmp_path / "below")
    assert props.Get("scene.lights.sky.gain").GetFloats() == pytest.approx([twilight_factor(-2)] * 3, rel=1e-6)
    assert twilight_factor(-2) < 1
    assert sky2_gain(build_scene(below, tmp_path / "below built", CONFIG)[0]) == pytest.approx([twilight_factor(-2)] * 3,
                                                                                               rel=1e-6)


def test_AC_12_3_luxcore_dims_sky2_by_its_gain(tmp_path, monkeypatch):
    """A white floor under `sky2` alone at -2 degrees (no sun light, no point light), built twice, the second time with
    t(e) patched to 1: the first's mean luminance over the second's is t(-2) within 5 %, so LuxCore honours the property
    the loader sets (the property tests above are not vacuous). Two renders of different scenes: independent noise."""
    def floor_under_sky2(folder):
        package = sky_package(sky_map(), floor=True, **LOOK_DOWN)
        package.render["environment"]["sky"] = {"mode": "physical"}
        fixturegen.sun_at(package.render, -2)
        scene, _ = build_scene(package, folder, CONFIG)
        scene.DeleteLight("sun")
        assert [name for name, _ in lights_of_type(scene, "sky2")] == ["scene.lights.sky"]
        assert lights_of_type(scene, "sun") == []
        return luminance(render_rgb(package, folder, white_sky=False, scene=scene, samples=TWILIGHT_SAMPLES))

    expected = twilight_factor(-2)  # before the patch
    assert expected < 1
    dimmed = floor_under_sky2(tmp_path / "dimmed")
    monkeypatch.setattr(sky_factors, "twilight_factor", lambda elevation_deg, tunables: 1.0)
    undimmed = floor_under_sky2(tmp_path / "undimmed")
    assert undimmed > 0
    assert dimmed / undimmed == pytest.approx(expected, rel=0.05)


def luminance(rgb):
    """Rec. 709 luminance of the mean linear colour of an image."""
    return float(rgb.mean(axis=(0, 1)) @ np.array([0.2126, 0.7152, 0.0722]))


def test_AC_12_3_the_sun_flag_decides_day_or_night(tmp_path):
    """Review Focus 1. A sun that is off keeps the night sky whatever its direction (+10 degrees here): the picture at
    `sky.textureNightFactor`, no `sky2`, no sun-height factor. A sun that is on at -4.2 degrees (above TH-11) gets
    k(0) x t(-4.2): the horizon's k, as `sky2` is flat below it, and the twilight factor."""
    off = sky_package(sky_map())
    fixturegen.sun_at(off.render, 10)
    off.render["environment"]["sun"]["enabled"] = False
    scene, stats = build_scene(off, tmp_path / "off", CONFIG)
    assert picture_gain(scene) == pytest.approx([SKY_GAIN * NIGHT_FACTOR] * 3, rel=1e-6)
    assert lights_of_type(scene, "sky2") == [] and lights_of_type(scene, "sun") == []
    assert (stats.sun, stats.sky_picture, stats.notes) == (False, None, ())

    on = sky_package(sky_map())
    fixturegen.sun_at(on.render, -4.2)
    assert on.render["environment"]["sun"]["enabled"] is True
    scene, stats = build_scene(on, tmp_path / "on", CONFIG)
    horizon = sky_factors.elevation_factor(0, CONFIG.tunables)
    assert picture_gain(scene) == pytest.approx([SKY_GAIN * horizon * twilight_factor(-4.2)] * 3, rel=1e-6)
    assert stats.sun is True and stats.notes == ()


def test_AC_12_3_an_unreadable_picture_below_the_horizon_falls_back_to_a_fading_physical_sky(tmp_path):
    """Review Focus 4. The note is the one of today, the physical sky is rendered instead, and below the horizon it fades
    by t(e) as a physical-sky package's does."""
    package = sky_package(b"corrupt")
    fixturegen.sun_at(package.render, -2)
    scene, stats = build_scene(package, tmp_path, CONFIG)
    assert stats.notes == ("sky texture unreadable: a physical sky is rendered",)
    assert lights_of_type(scene, "infinite") == [] and stats.sky_picture is None
    assert sky2_gain(scene) == pytest.approx([twilight_factor(-2)] * 3, rel=1e-6)


def test_AC_12_3_a_turbidity_other_than_the_tables_is_a_note(tmp_path):
    """The elevation factors are for one turbidity (`sky.elevationFactorsTurbidity`, the exporter's): a day package at
    another gets a note, and the factors still apply. At the table's turbidity, or at night, there is no note."""
    table = CONFIG.tunables["sky"]["elevationFactorsTurbidity"]
    other = table + 2
    package = sky_package(sky_map())
    fixturegen.sun_at(package.render, 15)
    package.render["environment"]["sun"]["turbidity"] = other
    scene, stats = build_scene(package, tmp_path / "other", CONFIG)
    assert stats.notes == (f"sky: the elevation factors are for turbidity {table:g}; the package's is {other:g}",)
    assert stats.notes == (scene_loader.SKY_TURBIDITY_NOTE.format(table=table, turbidity=other),)
    assert picture_gain(scene) == pytest.approx([SKY_GAIN * sky_factor(15)] * 3, rel=1e-6)

    assert stats.log_notes == ()  # a note for the user is not also a log line
    package.render["environment"]["sun"]["turbidity"] = table
    same = build_scene(package, tmp_path / "same", CONFIG)[1]
    assert same.notes == () and same.log_notes == ()
    package.render["environment"]["sun"].update(turbidity=other, enabled=False)
    night = build_scene(package, tmp_path / "night", CONFIG)[1]
    assert night.notes == () and night.log_notes == ()


@pytest.mark.parametrize("turbidity, shown", [
    (None, False),  # the cited value, `sky.sunTurbidity`: logged, not shown (Suhayb, 13 Dec 2026, renderer 0.11.1)
    (4.3, True),  # any other turbidity that is not the table's is still a note for the user
    (6, False),  # the table's own: nothing to say
])
def test_BL_165_the_cited_suns_turbidity_note_goes_to_the_log_only(tmp_path, turbidity, shown):
    """Plugin 0.4.3 exports `sky.sunTurbidity` (2.8), not the table's 6, so every day package with a sky picture would
    carry `SKY_TURBIDITY_NOTE` in `done.notes`, which GPU Photo shows. At the cited value the note is kept for
    renderer.log (`SceneStats.log_notes`) and left out of `notes`; at another turbidity that differs from the table's it
    stays in `notes`, as before; at the table's there is none. The images do not change: the picture's gain is the same."""
    cited = CONFIG.tunables["sky"]["sunTurbidity"]
    table = CONFIG.tunables["sky"]["elevationFactorsTurbidity"]
    assert cited != table  # else the cited value is the table's and this test says nothing
    turbidity = cited if turbidity is None else turbidity
    package = sky_package(sky_map())
    fixturegen.sun_at(package.render, 15)
    package.render["environment"]["sun"]["turbidity"] = turbidity
    scene, stats = build_scene(package, tmp_path / "work", CONFIG)
    note = scene_loader.SKY_TURBIDITY_NOTE.format(table=table, turbidity=float(turbidity))
    if turbidity == table:
        assert stats.notes == () and stats.log_notes == ()
    elif shown:
        assert stats.notes == (note,) and stats.log_notes == ()
    else:
        assert stats.notes == () and stats.log_notes == (note,)
    assert picture_gain(scene) == pytest.approx([SKY_GAIN * sky_factor(15)] * 3, rel=1e-6)


def test_BL_165_a_rounded_cited_turbidity_still_counts_as_cited(tmp_path):
    """The package's turbidity is read back from JSON: a last-digit difference from the tunable is not another turbidity."""
    cited = CONFIG.tunables["sky"]["sunTurbidity"]
    package = sky_package(sky_map())
    fixturegen.sun_at(package.render, 15)
    package.render["environment"]["sun"]["turbidity"] = cited * (1 + 1e-12)
    stats = build_scene(package, tmp_path / "work", CONFIG)[1]
    assert stats.notes == () and len(stats.log_notes) == 1


def test_AC_12_3_a_physical_sky_gets_no_turbidity_note_whatever_its_turbidity(tmp_path):
    """Only a sky picture takes k(e), which is measured at one turbidity; `sky2` uses the package's own turbidity, so a day
    package with a physical sky at another turbidity has no k to be wrong and gets no note."""
    other = CONFIG.tunables["sky"]["elevationFactorsTurbidity"] + 2
    package = load_package(fixturegen.make_package(tmp_path / "package", sun=True))
    fixturegen.sun_at(package.render, 15)
    package.render["environment"]["sun"]["turbidity"] = other
    assert package.render["environment"]["sky"]["mode"] == "physical"
    props, notes = sky_properties_of(package, tmp_path / "physical")
    assert props.Get("scene.lights.sky.type").GetString() == "sky2" and notes == []
    assert float(props.Get("scene.lights.sky.turbidity").GetString()) == other


@pytest.mark.parametrize("table, broken, match", [
    ("twilightFactors", {"0": 0.9, "-6": 0.01}, "'0'"),  # not 1 at 0 degrees: t would step at the horizon
    ("twilightFactors", {"0": 1, "x": 0.5}, "key 'x'"),  # a key that is not an elevation names itself
    ("elevationFactors", {"0": 0.1, "y": 1.0}, "key 'y'"),
])
def test_AC_12_3_a_broken_sky_table_fails_the_load_of_a_day_package_at_any_elevation(tmp_path, table, broken, match):
    """The load-time check of `_add_sky`: by day both tables are read at load (at -1 degree), so a table broken in config
    makes `build_scene` raise although the sun is high (15 degrees) and the failing row is never evaluated; a package
    whose sun is off reads neither table and loads."""
    sky = {**CONFIG.tunables["sky"], table: broken}
    config = dataclasses.replace(CONFIG, tunables={**CONFIG.tunables, "sky": sky})
    package = sky_package(sky_map())
    fixturegen.sun_at(package.render, 15)
    assert package.render["environment"]["sun"]["enabled"] is True
    with pytest.raises(ValueError, match=match):
        build_scene(package, tmp_path / "day", config)
    package.render["environment"]["sun"]["enabled"] = False
    build_scene(package, tmp_path / "night", config)  # nothing is read at night


# The sky at its own colour (AC-12-3, design section 6.3): by day, with a sky picture, the film marks the pixels where the
# camera sees the sky, directly or through architectural glass, and the tone step paints the picture's own colour there.
# The mark is the light group of `skymark`, a camera-only `constantinfinite` light the scene loader adds beside the sky
# picture (scene_loader.SKY_MARKER_*). The scene: a grey wall 3 m in front of the camera, with an open window (a dark
# mullion across it), a window of architectural glass, and below them a mirror tilted to reflect the sky above.
WINDOW_SIZE = (96, 72)  # width, height
WINDOW_SAMPLES = 64
WALL_X = -3.0
OPEN_WINDOW = (-1.5, -0.5, 1.2, 2.6)  # y0, y1, z0, z1 of the opening (the image's right is +Y)
GLAZED_WINDOW = (0.5, 1.5, 1.2, 2.6)
MULLION = (-1.1, -0.9)  # y0, y1 of a vertical bar across the open window, 5 px wide
MIRROR_Z = (0.3, 0.9)  # tilted 45 degrees, its normal (1, 0, 1): a level ray reflects up, to the sky
WALL, GLASS, MIRROR, FRAME = 0, 1, 2, 3  # glTF materials
# Pixel boxes (rows, columns) inside each part, 3 px from its edges (the pixel filter reaches 2), from the pinhole
# projection (78.3 px per unit of y / distance)
OPEN_PIXELS = [(slice(11, 41), slice(12, 17)), (slice(11, 41), slice(28, 32))]
GLAZED_PIXELS = [(slice(11, 41), slice(64, 85))]
WALL_PIXELS = [(slice(10, 42), slice(38, 59)), (slice(0, 5), slice(0, 96))]
MIRROR_PIXELS = [(slice(57, 72), slice(8, 88))]


def quad(corners, material, node):
    """A quad (two triangles) with these corners, counter-clockwise seen from the side it faces."""
    corners = np.array(corners, dtype=np.float32)
    normal = np.cross(corners[1] - corners[0], corners[2] - corners[0])
    normal /= np.linalg.norm(normal)
    return Primitive(corners, np.tile(normal, (4, 1)).astype(np.float32), None,
                     np.array([[0, 1, 2], [0, 2, 3]], dtype=np.uint32), material, node)


def facing_the_camera(y0, y1, z0, z1, x=WALL_X):
    """The corners of an upright rectangle at `x`, facing +X (towards the camera, whose right is +Y)."""
    return [(x, y0, z0), (x, y1, z0), (x, y1, z1), (x, y0, z1)]


def window_wall_package(image, *, sun=True, glass_colour=(1, 1, 1), mullion=True, fixed_exposure=False, room=False):
    """The window wall under the sky picture `image` (glTF image 0), seen from 1.5 m above the origin along -X, 63
    degrees wide, WINDOW_SIZE. The sun, when on, is high behind the camera, out of the view and of the mirror.
    `fixed_exposure` makes the tonemap `filmic`, so that toned images compare at one exposure. `room` puts a grey wall
    1 m behind the camera, facing the windows, as the room a window is seen from: the glass reflects it, not the sky."""
    y0, y1, z0, z1 = OPEN_WINDOW
    g0, g1 = GLAZED_WINDOW[:2]
    wall = [facing_the_camera(-3, 3, 0, z0), facing_the_camera(-3, 3, z1, 3),  # below and above the windows
            facing_the_camera(-3, y0, z0, z1), facing_the_camera(y1, g0, z0, z1), facing_the_camera(g1, 3, z0, z1)]
    primitives = [quad(corners, WALL, 0) for corners in wall]
    primitives.append(quad(facing_the_camera(g0, g1, z0, z1), GLASS, 1))
    if mullion:
        primitives.append(quad(facing_the_camera(*MULLION, z0, z1), FRAME, 2))
    bottom, top = MIRROR_Z
    middle = (bottom + top) / 2
    mirror = [(-2.5 - (z - middle), y, z) for y, z in ((-1.5, bottom), (1.5, bottom), (1.5, top), (-1.5, top))]
    primitives.append(quad(mirror, MIRROR, 3))
    if room:
        primitives.append(quad([(1, y, z) for y, z in ((4, 0), (-4, 0), (-4, 4), (4, 4))], WALL, 4))

    def matte(colour):
        return {"pbrMetallicRoughness": {"baseColorFactor": [*colour, 1], "roughnessFactor": 1}}

    glass = {"pbrMetallicRoughness": {"baseColorFactor": [*glass_colour, 1], "roughnessFactor": 0},
             "extensions": {"KHR_materials_transmission": {"transmissionFactor": 1}, "KHR_materials_ior": {"ior": 1.5}}}
    mirror_material = {"pbrMetallicRoughness": {"baseColorFactor": [0.9, 0.9, 0.9, 1], "metallicFactor": 1,
                                                "roughnessFactor": 0}, "extras": {"sh3d": {"kind": "mirror"}}}
    document = {"materials": [matte((0.5, 0.5, 0.5)), glass, mirror_material, matte((0.15, 0.08, 0.04))]}
    width, height = WINDOW_SIZE
    texture = {"image": 0, "xOffset": 0.0, "mirroredBelowHorizon": True, "gain": SKY_GAIN}
    render = {
        "image": {"width": width, "height": height},
        "camera": {"position": [0, 0, 1.5], "forward": [-1, 0, 0], "up": [0, 0, 1],
                   "horizontalFov_deg": fixturegen.HORIZONTAL_FOV_DEG, "lens": "pinhole"},
        "environment": {"sun": {"enabled": sun, "direction": [0.5, 0.3, 0.81], "turbidity": 6},
                        "sky": {"mode": "texture", "texture": texture}},
        "lights": {"point": [], "mesh": [], "area": []},
        "imagePipeline": {"tonemap": "filmic" if fixed_exposure else "auto", "exposure_EV": 0, "output": "sRGB"},
    }
    return Package(render, Gltf(document, primitives, [image]), None)


def lux_settings(width, height, work, samples, outputs, gpu=False):
    """CPU (PATHCPU) or CUDA (PATHOCL) render settings with the RGB film output and `outputs` (film output properties
    numbered from 1)."""
    values = {"renderengine.type": "PATHCPU", "sampler.type": "SOBOL", "batch.haltspp": samples,
              "film.width": width, "film.height": height,
              "film.outputs.0.type": "RGB", "film.outputs.0.filename": str(work / "unused.exr")} | outputs
    if gpu:
        values |= {"renderengine.type": "PATHOCL", "sampler.sobol.bucketsize": 1, "opencl.cpu.use": False,
                   "opencl.gpu.use": True, "opencl.native.threads.count": 0,
                   "opencl.devices.select": engine.devices.cuda_selection(pyluxcore.GetOpenCLDeviceList())[0]}
    settings = pyluxcore.Properties()
    for name, value in values.items():
        settings.Set(pyluxcore.Property(name, value))
    return settings


def run_session(settings, scene):
    """Renders to the halt; returns the film (the session is stopped, the film still readable)."""
    session = pyluxcore.RenderSession(pyluxcore.RenderConfig(settings, scene))
    session.Start()
    while not session.HasDone():
        time.sleep(0.01)
        session.UpdateStats()
    session.Stop()
    return session.GetFilm(), session


def marker_coverage(package, work, samples=WINDOW_SAMPLES, gpu=False):
    """The sky marker's light group divided by its radiance, per pixel and channel, top row first: the share of each
    pixel's camera paths that reach the environment directly or through architectural glass, times the glass's
    transmission."""
    scene, _ = build_scene(package, work, CONFIG)
    width, height = package.render["image"]["width"], package.render["image"]["height"]
    outputs = {"film.outputs.1.type": "RADIANCE_GROUP", "film.outputs.1.id": SKY_MARKER_GROUP,
               "film.outputs.1.filename": str(work / "marker.exr")}
    film, session = run_session(lux_settings(width, height, work, samples, outputs, gpu), scene)
    marked = np.zeros((height, width, 3), dtype=np.float32)
    film.GetOutputFloat(pyluxcore.FilmOutputType.RADIANCE_GROUP, marked, SKY_MARKER_GROUP)
    del film, session
    return marked[::-1] / np.float32(SKY_MARKER_RADIANCE)


def pixels_of(image, boxes):
    """The pixels of `image` in these (rows, columns) boxes, as one array of rows."""
    return np.concatenate([image[rows, columns].reshape(-1, *image.shape[2:]) for rows, columns in boxes])


def no_cuda_gpu():
    engine.devices.init_luxcore()  # LuxCore lists its devices only once it is initialised
    return engine.devices.cuda_selection(pyluxcore.GetOpenCLDeviceList()) is None


@pytest.mark.parametrize("device", ["cpu", pytest.param("gpu", marks=pytest.mark.gpu)])
def test_AC_12_3_the_sky_layer_marks_open_and_glazed_sky_only(tmp_path, device):
    """Task 3's experiment, pinned: the marker's light group is 1 where the camera sees the sky through an open window,
    the glass's transmission through architectural glass (a tinted pane gives its tint, per channel), and 0 on the wall
    and in the mirror, which shows the sky by reflection. Through glass each pixel's value is noisy (LuxCore passes a
    camera ray through archglass at random, three times in four, and weights it by 4/3: a standard deviation of 2 to 6 %
    at 64 to 512 samples, varying from run to run with the render threads), so the glass is held by its mean and
    median. (Measured on 2.10.1, CPU and CUDA: open 1.000, glass 1.000, tinted (0.5, 0.8, 0.5) 0.500/0.800/0.500, wall
    and mirror 0. ALPHA gives 0.750 through
    the glass; the sky picture's own light group carries its light on the wall too, 0.39 to 0.65 of the wall's; a
    marker that direct-light sampling can pick (importance 1) lights the wall to 0.71, one that bounced paths can see,
    the wall to 0.80 and the mirror to 0.90.)"""
    if device == "gpu" and no_cuda_gpu():
        pytest.skip("no CUDA GPU")
    picture = sky_map()
    samples = 256 if device == "gpu" else WINDOW_SAMPLES  # the GPU samples a small film unevenly at first
    clear = marker_coverage(window_wall_package(picture), tmp_path / "clear", samples, device == "gpu")
    # Every open pixel reads 1 (the ray reaches the sky or not), but LuxCore now and then puts one of them a little above
    # 1 on the CPU (1.006 to 1.035 in 5 of 150 runs, one pixel each, never below; final review m5: this bar, exact for
    # every pixel, was the flake, while the means below vary by a standard deviation of 0.0014 on the CPU and 0.0002 on
    # the GPU over 40 runs, ten to a hundred times inside their bars)
    opened = pixels_of(clear, OPEN_PIXELS)
    assert np.median(opened) == pytest.approx(1.0, abs=1e-4)
    assert (np.abs(opened - 1) <= 1e-4).mean() >= 0.99
    assert opened.min() >= 1 - 1e-4 and opened.max() <= 1.05
    glazed = pixels_of(clear, GLAZED_PIXELS)
    assert glazed.mean() == pytest.approx(1.0, abs=0.02) and np.median(glazed) >= 0.9
    assert pixels_of(clear, WALL_PIXELS).max() == 0
    assert pixels_of(clear, MIRROR_PIXELS).max() == 0
    tint = (0.5, 0.8, 0.5)
    tinted = marker_coverage(window_wall_package(picture, glass_colour=tint), tmp_path / "tinted", samples,
                             device == "gpu")
    assert pixels_of(tinted, GLAZED_PIXELS).mean(axis=0) == pytest.approx(tint, abs=0.01)


def picture_pixels(png):
    """The 8-bit pixels of a PNG."""
    with Image.open(io.BytesIO(png)) as image:
        return np.asarray(image.convert("RGB"))


def render_with_sky_layers(package, work, samples=WINDOW_SAMPLES, layers=True):
    """The package rendered on the CPU and read as the engine reads an image that is not denoised: a LinearImage with the
    sky layers (sky_layers.sky_film_outputs, sky_layers.sky_view, sky_layers.read_sky_layers) and the package's tonemap. `layers`
    False is Plan 2's render: the scene without the sky marker, the film without the sky outputs."""
    scene, stats = build_scene(package, work, CONFIG)
    if not layers:
        scene.DeleteLight(SKY_MARKER_LIGHT)
    width, height = package.render["image"]["width"], package.render["image"]["height"]
    # the sky's RADIANCE_GROUP and, since Plan 3 (where every job's film has it, engine.film_outputs), EMISSION
    outputs = ({**sky_layers.sky_film_outputs(1, work), "film.outputs.2.type": "EMISSION",
                "film.outputs.2.filename": str(work / "emission.exr")} if layers else {})
    film, session = run_session(lux_settings(width, height, work, samples, outputs), scene)
    radiance = np.zeros((height, width, 3), dtype=np.float32)
    film.GetOutputFloat(pyluxcore.FilmOutputType.RGB, radiance)
    sky = sky_layers.SkyLayers(None, None, None, None, None)
    if layers:
        sky = sky_layers.read_sky_layers(film, sky_layers.sky_view(stats.sky_picture, package.render, CONFIG.tunables),
                                         CONFIG.tunables)
    del film, session
    tonemap = package.render.get("imagePipeline", {}).get("tonemap", "auto")
    return LinearImage(np.ascontiguousarray(radiance[::-1]), None, None, tonemap, *sky[:4], sky_glow=sky.glow)


@pytest.mark.parametrize("width, height, forward, up", [
    (96, 64, (-1, -0.5, 0.3), (0, 0, 1)),  # landscape, turned and looking up a little
    (64, 96, (-1, -0.6, 0.1), (0, 0.4, 1)),  # portrait, rolled
])
def test_AC_12_3_sky_colour_image_matches_the_rendered_sky(tmp_path, width, height, forward, up):
    """The controller's check of the camera model: with no geometry, LuxCore's sky (the picture through the `infinite`
    light) and sky_colour_image name the same colour at every pixel inside a block of the test map, and the view holds
    all four colours (red, green, blue, grey). Linear radiance / gain against the picture's sRGB value decoded with gamma
    2.2, as the light decodes it: within 5 % of full scale (measured: under 1 %; a camera model that mirrors the picture
    or the image, or puts the field of view on the wrong side, misses by 100 %). A pixel is inside a block when
    sky_colour_image gives it and the 5 x 5 pixels round it one of the four colours exactly (LuxCore's pixel filter
    reaches two pixels, and it blends texels in linear light where sky_colour_image blends their sRGB values)."""
    png = sky_map()
    texture = {"image": 0, "xOffset": 0.0, "mirroredBelowHorizon": True, "gain": SKY_GAIN}
    render = {"image": {"width": width, "height": height},
              "camera": {"position": [0, 0, 1.5], "forward": list(forward), "up": list(up), "horizontalFov_deg": 100.0},
              "environment": {"sun": {"enabled": False}, "sky": {"mode": "texture", "texture": texture}},
              "lights": {"point": [], "mesh": [], "area": []}}
    package = Package(render, Gltf({"materials": []}, [], [png]), None)
    rendered = render_rgb(package, tmp_path, white_sky=False, samples=32) / (SKY_GAIN * NIGHT_FACTOR)
    expected = sky_colour_image(picture_pixels(png), render["camera"], width, height)
    colours = np.array([RED, GREEN, BLUE, GREY]) / 255
    classes = np.full((height, width), -1)
    for index, colour in enumerate(colours):
        classes[np.abs(expected - colour).max(axis=2) < 1e-3] = index
    padded = np.pad(classes, 2, mode="edge")
    neighbours = [padded[r:r + height, c:c + width] for r in range(5) for c in range(5)]
    inside = np.all([n == classes for n in neighbours], axis=0) & (classes >= 0)
    assert {int(c) for c in np.unique(classes[inside])} == {0, 1, 2, 3}, "the view holds red, green, blue and grey"
    assert np.abs(rendered[inside] - expected[inside] ** 2.2).max() <= 0.05


@pytest.mark.parametrize("width, height", [(64, 32), (48, 48)])
def test_BL_008_AC_12_3_the_equirect_sky_colour_matches_the_rendered_sky(tmp_path, width, height):
    """test_AC_12_3_sky_colour_image_matches_the_rendered_sky for the Spherical lens (the environment camera, 360 degrees):
    LuxCore's sky and sky_colour_image name the same colour at every pixel inside a block of the test map, and the panorama
    holds all four colours. A square panorama (48 x 48) maps both axes, the whole turn across and the half turn down. On the
    CPU the camera's rays are one row too high (spike D5), so only the pixels inside a block, 2 px from its edges, are
    compared: the offset leaves them inside. The bar is `checks.skyColourErrorMax`. The whole sphere is in view, so the
    world's zenith and nadir are too, where LuxCore's own lookup blends the picture's top row with its bottom one (the
    pinhole test looks away from them): the pixels within a texel and two pixels of either are left out. LuxCore's film now and then reads a single pixel at 1 + 1/32 of
    its colour (one sample more than the halt's average; up to 0.18 of full scale seen at 64 x 32): an error counts where the
    pixels beside it carry it too (`lens_check.shared_error`)."""
    png = sky_map()
    texture = {"image": 0, "xOffset": 0.0, "mirroredBelowHorizon": True, "gain": SKY_GAIN}
    render = {"image": {"width": width, "height": height},
              "camera": {"lens": "spherical", "position": [0, 0, 1.5], "forward": [-1, -0.5, 0.3], "up": [0, 0, 1],
                         "horizontalFov_deg": 100.0},
              "environment": {"sun": {"enabled": False}, "sky": {"mode": "texture", "texture": texture}},
              "lights": {"point": [], "mesh": [], "area": []}}
    package = Package(render, Gltf({"materials": []}, [], [png]), None)
    rendered = render_rgb(package, tmp_path, white_sky=False, samples=32) / (SKY_GAIN * NIGHT_FACTOR)
    expected = sky_colour_image(picture_pixels(png), render["camera"], width, height)
    colours = np.array([RED, GREEN, BLUE, GREY]) / 255
    classes = np.full((height, width), -1)
    for index, colour in enumerate(colours):
        classes[np.abs(expected - colour).max(axis=2) < 1e-3] = index
    padded = np.pad(classes, 2, mode="edge")
    neighbours = [padded[r:r + height, c:c + width] for r in range(5) for c in range(5)]
    inside = np.all([n == classes for n in neighbours], axis=0) & (classes >= 0)
    texel = 180 / 32 / 2  # half a row of the test map (sky_map's 32 rows), in degrees
    pole = texel + 2 * max(360 / width, 180 / height)
    inside &= np.abs(camera_rays(render["camera"], width, height)[..., 2]) < math.cos(math.radians(pole))
    assert {int(c) for c in np.unique(classes[inside])} == {0, 1, 2, 3}, "the panorama holds red, green, blue and grey"
    error = np.abs(rendered - expected ** 2.2).max(axis=2)
    assert lens_check.shared_error(error, inside) <= CONFIG.tunables["checks"]["skyColourErrorMax"]


def window_edges(package, window):
    """(depth inside, distance outside), both (height, width) in pixels, of each pixel centre against the window `window`
    (y0, y1, z0, z1 on the wall at WALL_X) as the pinhole camera projects it: the depth is positive inside and 0 outside,
    the distance positive outside and 0 inside."""
    y0, y1, z0, z1 = window
    camera = package.render["camera"]
    width, height = WINDOW_SIZE
    distance = camera["position"][0] - WALL_X
    scale = (width / 2) / math.tan(math.radians(camera["horizontalFov_deg"]) / 2) / distance  # pixels per metre on the wall
    x0, x1 = width / 2 + y0 * scale, width / 2 + y1 * scale
    top, bottom = height / 2 - (z1 - camera["position"][2]) * scale, height / 2 - (z0 - camera["position"][2]) * scale
    rows, columns = np.mgrid[:height, :width] + 0.5
    inside = np.minimum.reduce([columns - x0, x1 - columns, rows - top, bottom - rows])
    away = np.hypot(np.maximum.reduce([x0 - columns, columns - x1, np.zeros_like(columns)]),
                    np.maximum.reduce([top - rows, rows - bottom, np.zeros_like(rows)]))
    return np.maximum(inside, 0), away


@pytest.mark.parametrize("focus_m, radius_m, rim", [(1.0, 0.03, 3), (0.5, 0.03, 6)], ids=["3 px at infinity", "6 px at infinity"])
def test_AC_16_1_a_blurred_window_keeps_full_coverage_inside_and_paints_no_wall(tmp_path, focus_m, radius_m, rim):
    """The window wall seen through a thin lens (a lens radius of 3 cm focused at 1 m: the sky at infinity is blurred by 3
    pixels, `rim_px`, the wall's own edges by about 1.7; focused at 0.5 m: 6 and 4.4): a window's rim is wider, and the
    sky layers settle it as such. At every pixel more than `rim_px` + 2 inside a window's projected edge, open or glazed,
    the sky covers the pixel fully (sky_mask 1); at every pixel more than `rim_px` + 2 outside both the sky covers none of
    it, nor of the wall's top edge (sky_mask 0, so no wall is painted with the sky's colour). The open window passes all there (transmission 1: at 6 px
    the settle's reach of 4 left the blurred rim in the mean and took it down to 0.94). CPU, 128 samples."""
    package = window_wall_package(sky_map(), mullion=False, room=True)
    package.render["camera"].update(lens="normal", dof={"focusDistance_m": focus_m, "lensRadius_m": radius_m})
    assert lenses.blur_at_infinity_px(package.render["camera"], package.render["image"]) == rim
    image = render_with_sky_layers(package, tmp_path, samples=128)
    reach = rim + 2
    far_from_both = np.ones(image.sky_mask.shape, dtype=bool)
    for window in (OPEN_WINDOW, GLAZED_WINDOW):
        depth, away = window_edges(package, window)
        deep = depth > reach
        assert deep.sum() > 100, window
        assert image.sky_mask[deep].min() >= 0.999, (window, image.sky_mask[deep].min(), int((image.sky_mask[deep] < 0.999).sum()))
        far_from_both &= away > reach
        if window == OPEN_WINDOW:
            assert image.sky_transmission[deep].min() >= 0.999
    wall_depth, _ = window_edges(package, (-3.0, 3.0, 0.0, 3.0))  # the wall's own top edge, 3 px above the top row
    far_from_both &= wall_depth > reach  # sky shows over it too, and a thin lens blurs it into the rows below
    assert far_from_both.sum() > 1000
    assert image.sky_mask[far_from_both].max() == 0


def composite_expected(image, exposure_ev):
    """What the sky composite should show at each pixel, worked out here from the layers (design section 6.3, contract
    section 13), for an image without unlit layers: (1 - s) x the toned background + s x D x 255, the background being
    (radiance - the sky's radiance) / (1 - s) at the image's exposure, D the picture's colour the composite paints
    (through the glass's tint). Changed on purpose in Plan 3: `auto`'s curve is PBR Neutral then sRGB (Suhayb's pick of
    23 Nov over AgX), and the 8-bit result is dithered with the window's coverage, as display() does."""
    _, auto = tone.display(image, exposure_ev, CONFIG.tunables)  # the automatic EV only
    scale = np.float32(2.0 ** (auto + exposure_ev))
    s = np.clip(image.sky_mask, 0, 1)[..., None]
    rest = np.maximum(image.radiance - image.sky_radiance, 0) * scale
    background = np.where(s < 1, rest / np.maximum(1 - s, np.float32(1e-6)), 0)
    codes = (1 - s) * tone.srgb_encode(tone.pbr_neutral(background)) * 255 + s * image.sky_colour * 255
    return tone.dither_quantise(codes, s[..., 0]).astype(float)


@pytest.mark.parametrize("glass", ["open", "glazed"])
def test_AC_12_3_the_window_shows_the_pictures_colour(tmp_path, glass):
    """By day, seen from a room, at the automatic exposure and one stop either side (ruling R15): through an open window
    the toned image shows the sky picture's own colour (sky_colour_image x 255) within 2 levels. Through architectural
    glass every pixel is the composite's own blend within 2 levels, (1 - s) x the toned background (what the glass
    reflects) + s x the picture's colour through the glass, and where the glass passes 99 % or more (s >= 0.99) the
    picture's colour itself within 2 (LuxCore's archglass passes 98.8 to 100 % across this pane, less where the view is
    oblique). The wall beside the windows follows the exposure."""
    png = sky_map()
    package = window_wall_package(png, room=True)
    image = render_with_sky_layers(package, tmp_path)
    boxes = OPEN_PIXELS if glass == "open" else GLAZED_PIXELS
    width, height = WINDOW_SIZE
    picture = pixels_of(sky_colour_image(picture_pixels(png), package.render["camera"], width, height) * 255, boxes)
    clear = pixels_of(image.sky_mask, boxes) >= 0.99
    walls = []
    for offset in EXPOSURE_OFFSETS:
        rgb, _ = tone.display(image, offset, CONFIG.tunables)
        shown = pixels_of(rgb, boxes).astype(float)
        if glass == "open":
            assert np.abs(shown - picture).max() <= 2, offset
        else:
            assert np.abs(shown - pixels_of(composite_expected(image, offset), boxes)).max() <= 2, offset
            assert np.abs(shown[clear] - picture[clear]).max() <= 2, offset
        walls.append(pixels_of(rgb, WALL_PIXELS[:1]).mean())
    assert clear.mean() > 0.5
    assert walls[0] < walls[1] < walls[2]


def test_AC_12_3_the_rooms_light_is_unchanged(tmp_path):
    """R8: the sky marker and the sky layers' film outputs change no light. A white floor lit by the sky picture (and the
    sun), seen from above: its linear radiance with the layers is within 1 % of Plan 2's render (the scene without the
    marker, the film without the outputs), per channel."""
    package = sky_package(sky_map(), floor=True, size=32, **LOOK_DOWN)
    with_layers = render_with_sky_layers(package, tmp_path / "layers", samples=64)
    plan2 = render_with_sky_layers(package, tmp_path / "plan2", samples=64, layers=False)
    assert with_layers.sky_mask.max() == 0  # all floor: no sky seen
    assert plan2.radiance.mean() > 0
    assert with_layers.radiance.mean(axis=(0, 1)) / plan2.radiance.mean(axis=(0, 1)) == pytest.approx([1, 1, 1],
                                                                                                    abs=0.01)


def test_AC_12_3_window_frames_blend_without_a_halo(tmp_path):
    """Review focus 2, as the unlit edges are checked: beside the mullion across the open window, a pixel the sky covers
    in part (0.2 < s < 0.8) shows (1 - s) x the mullion's toned colour (its middle column, same row) + s x the picture's
    colour, within 3 levels; no such pixel is brighter than both (a halo would be white)."""
    png = sky_map()
    image = render_with_sky_layers(window_wall_package(png), tmp_path, samples=128)
    rgb, _ = tone.display(image, 0.0, CONFIG.tunables)
    width, height = WINDOW_SIZE
    picture = sky_colour_image(picture_pixels(png), window_wall_package(png).render["camera"], width, height) * 255
    mask = image.sky_mask
    middle = (19 + 25) // 2  # the mullion spans columns 19.3 to 24.5
    assert mask[11:41, middle].max() == 0
    checked = 0
    for row in range(11, 41):
        frame = rgb[row, middle].astype(float)
        for column in (*range(16, 21), *range(23, 28)):
            s = mask[row, column]
            if 0.2 < s < 0.8:
                expected = (1 - s) * frame + s * picture[row, column]
                assert np.abs(rgb[row, column] - expected).max() <= 3, (row, column, s)
                assert (rgb[row, column] <= np.maximum(frame, picture[row, column]) + 3).all()
                checked += 1
    assert checked > 20


def test_AC_12_3_a_mirror_shows_the_physical_sky(tmp_path):
    """Review focus 1: the sky the mirror reflects is not marked (its pixels have no sky coverage), so they keep the
    physical render, toned as without the layers; the open window beside it takes the picture's colour."""
    png = sky_map()
    package = window_wall_package(png, fixed_exposure=True)
    image = render_with_sky_layers(package, tmp_path)
    assert pixels_of(image.sky_mask, MIRROR_PIXELS).max() == 0
    assert pixels_of(image.sky_mask, OPEN_PIXELS).min() == pytest.approx(1.0, abs=1e-3)
    physical = LinearImage(image.radiance, None, None, image.tonemap)
    shown, _ = tone.display(image, 0.0, CONFIG.tunables)
    plain, _ = tone.display(physical, 0.0, CONFIG.tunables)
    assert np.array_equal(pixels_of(shown, MIRROR_PIXELS), pixels_of(plain, MIRROR_PIXELS))
    mirror = pixels_of(image.radiance, MIRROR_PIXELS).mean(axis=0)
    assert mirror[2] > 2 * mirror[0] and mirror[2] > 2 * mirror[1]  # it reflects the picture's blue zenith
    assert not np.array_equal(pixels_of(shown, OPEN_PIXELS), pixels_of(plain, OPEN_PIXELS))


def test_AC_12_3_no_sky_layer_at_night_or_without_a_picture(tmp_path):
    """The sky marker (and with it the sky layers, which the engine reads when the stats carry the picture) only by day
    with a sky picture: not at night (Plan 2's dim sky stays), not with the physical sky, not when the picture cannot be
    read. By day with a picture the stats carry it and the marker is the scene's one `constantinfinite`, in its own light
    group, blind to bounced paths, of radiance SKY_MARKER_RADIANCE. (LuxCore does not report a light's `importance`;
    test_AC_12_3_the_sky_layer_marks_open_and_glazed_sky_only shows that it lights nothing.)"""
    png = sky_map()

    def marker_and_picture(package, name):
        scene, stats = build_scene(package, tmp_path / name, CONFIG)
        return lights_of_type(scene, "constantinfinite"), stats.sky_picture

    [(marker, props)], picture = marker_and_picture(sky_package(png), "day")
    assert marker == f"scene.lights.{SKY_MARKER_LIGHT}" and picture == png
    assert props.Get(f"{marker}.id").GetInt() == SKY_MARKER_GROUP
    assert props.Get(f"{marker}.color").GetFloats() == pytest.approx([SKY_MARKER_RADIANCE] * 3)
    for kind in ("diffuse", "glossy", "specular"):
        assert props.Get(f"{marker}.visibility.indirect.{kind}.enable").GetBool() is False
    physical = sky_package(png)
    physical.render["environment"]["sky"] = {"mode": "physical"}
    for name, package in (("night", sky_package(png, sun=False)), ("physical", physical),
                          ("unreadable", sky_package(b"corrupt"))):
        assert marker_and_picture(package, name) == ([], None), name


def test_AC_12_3_the_sun_seen_directly_is_not_sky(tmp_path):
    """Design section 6.3, "not the sun": looking at the sun through the sky picture, the sun's disc (radiance far above
    the sky's) keeps LuxCore's render, sky coverage 0, and the sky around it is marked; only a ring of a few pixels round
    the disc is left out with it (the pixel filter spreads the disc)."""
    width = 64
    fov_deg = 6.0
    package = sky_package(sky_map(), forward=SUN_DIRECTION, up=(0, 0, 1), fov_deg=fov_deg, size=width)
    image = render_with_sky_layers(package, tmp_path, samples=16)
    luminance = tone.luminance(image.radiance)
    disc = luminance > 10 * np.median(luminance)
    assert 4 < disc.sum() < 200
    assert image.sky_mask[disc].max() == 0
    left_out = image.sky_mask < 0.5
    pixel_deg = fov_deg / width
    radius_px = (0.2664 + 3 * pixel_deg) / pixel_deg
    assert left_out.sum() <= math.pi * radius_px ** 2
    assert image.sky_mask[0:5].min() == pytest.approx(1.0)  # the sky away from the sun is marked


# Shiny materials as SunFlow's `uber` layer (T8, design section 6.5): real renders (PATHCPU) of a grey panel seen head-on from
# 2 m under a small light 40 cm to the camera's side, so that the mirror reflection of the light on the panel, the
# highlight, is a short way from the middle of the picture (x = 20 cm on the panel, about 8 pixels right of the centre).
SHINY_SIZE = (96, 64)  # width, height
SHINY_SAMPLES = 128
PANEL_GREY = (0.5, 0.5, 0.5)
LAMP_BESIDE_CAMERA_M = (0.4, -DISTANCE_M, 0.0)


def sunflow_roughness(shininess):
    """The exporter's roughnessFactor for a Java 3D shininess (docs/scene-contract.md section 5, SunFlow's glossiness)."""
    glossiness = 10 ** (-math.log(shininess) / math.log(5))
    return math.sqrt(math.sqrt(2 / (1 / glossiness + 2)))


def shiny_panel_package(*, specular, shininess=64, colour=PANEL_GREY, lamp_at=LAMP_BESIDE_CAMERA_M, texture=None,
                        half=3.0):
    """The panel of `wall_package` in `colour` (grey; or the encoded image `texture`), `half` metres either side of its
    middle, with `KHR_materials_specular` at `specular` (linear; None: no extension, as for a black specular colour) and
    the roughness of `shininess`, under one lamp beside the camera (or at `lamp_at`)."""
    power_W = CONFIG.tunables["lightUnits"]["kPoint_W"] * fixturegen.SH3D_POWER ** 2
    lamp = {"position": list(lamp_at), "radius_m": fixturegen.LAMP_RADIUS_M, "power_W": power_W,
            "color": [1.0, 1.0, 1.0]}
    package = wall_package(half, half, *SHINY_SIZE, texture=texture, colour=colour, point_lights=[lamp])
    material = package.gltf.json["materials"][0]
    material["pbrMetallicRoughness"]["roughnessFactor"] = sunflow_roughness(shininess)
    if specular is not None:
        material["extensions"] = {"KHR_materials_specular": {"specularColorFactor": list(specular)}}
    return package


def render_highlight(tmp_path, **shiny):
    """(image, luminance, peak row and column, highlight colour, panel colour): the highlight colour is the mean of the 3 x 3
    pixels round the brightest 3 x 3 box, the panel's the median of each channel over the whole picture (the panel is
    most of it)."""
    image = render_rgb(shiny_panel_package(**shiny), tmp_path, white_sky=False, samples=SHINY_SAMPLES)
    luminance = image.mean(axis=2)
    boxes = sum(np.roll(np.roll(luminance, dy, axis=0), dx, axis=1) for dy in (-1, 0, 1) for dx in (-1, 0, 1)) / 9
    boxes[:1], boxes[-1:], boxes[:, :1], boxes[:, -1:] = 0, 0, 0, 0  # np.roll wraps round the edges
    row, column = np.unravel_index(boxes.argmax(), boxes.shape)
    highlight = image[row - 1:row + 2, column - 1:column + 2].mean(axis=(0, 1))
    return image, luminance, (int(row), int(column)), highlight, np.median(image, axis=(0, 1))


def highlight_pixels(luminance, panel):
    """How many pixels read above halfway between the panel's own level and the brightest 3 x 3 box."""
    base = float(np.median(luminance))
    peak = float(luminance[1:-1, 1:-1].max())
    return int((luminance > base + 0.5 * (peak - base)).sum())


def test_T8_the_highlight_takes_the_specular_colour(tmp_path):
    """A red specular colour (linear 1, 0.05, 0.05) on a grey panel: the highlight is red (ks = sqrt(colour) / 2 = 0.5,
    0.11, 0.11), so its r/g is far above the panel's. The panel stays about grey: glossy2's coating takes its share of the
    diffuse light by channel (red 0.64 of green before ruling R21), which kd / (1 - ks) gives back; the coat's own faint
    red sheen off the highlight is what is left."""
    _, _, (row, column), highlight, panel = render_highlight(tmp_path, specular=(1.0, 0.05, 0.05))
    highlight_rg, panel_rg = highlight[0] / highlight[1], panel[0] / panel[1]
    print(f"T8 highlight at row {row}, column {column}: {np.round(highlight, 3)}, panel {np.round(panel, 3)}; "
          f"r/g {highlight_rg:.2f} against the panel's {panel_rg:.2f}")
    assert 0.9 < panel_rg < 1.2  # a grey panel: the red is the highlight's
    assert highlight_rg > 3.0 and highlight_rg > panel_rg + 2.0  # r/g far above the panel's (about 4.1 against 0.64)
    assert highlight[0] > 10.0 * panel[0]  # the highlight's red is far above the panel's red...
    assert highlight[1] > 5.0 * panel[1]  # ...and its green above the panel's green (the lamp's glint at ks 0.11)
    assert abs(column - SHINY_SIZE[0] / 2 - 8) <= 4 and abs(row - SHINY_SIZE[1] / 2) <= 3  # where the mirror image of the lamp is


@pytest.mark.parametrize("colour, specular", [((0.5, 0.1, 0.1), (1.0, 1.0, 1.0)), ((0.2, 0.5, 0.3), (0.25, 0.04, 1.0))],
                         ids=["red under a white coat", "green under a tinted coat"])
def test_T8_a_shiny_panel_keeps_its_matte_colour_under_the_coat(tmp_path, colour, specular):
    """Ruling R21 (final review I3): off the highlight, a shiny panel shows its matte colour, within 5 % per channel, as
    SunFlow's uber leaves it (its glossy layer adds over an unchanged diffuse). The lamp is far to the side and low, so
    the camera sees no highlight; what the coat adds there, its faint sheen, is in the 5 %. Without the compensation the
    panel was about 1 - ks of its matte colour and a little sheen: 0.54 and 0.58 for the red panel under a white Ks (the
    final review measured red 0.54 too), 0.76, 0.92 and 0.54 under the tinted one (ks 0.25, 0.1, 0.5). Measured with it:
    1.04, 1.04, 1.04 and 1.01, 1.02, 1.04."""
    side = dict(lamp_at=(-2.5, -0.8, 0.0))  # left, 0.8 m in front of the panel: its mirror image is out of the view

    def panel(name, **fields):
        image = render_rgb(shiny_panel_package(**side, **fields), tmp_path / name, white_sky=False, samples=SHINY_SAMPLES)
        return np.median(image, axis=(0, 1))

    matte = panel("matte", specular=None, shininess=1, colour=colour)
    shiny = panel("shiny", specular=specular, colour=colour)
    print(f"T8 R21 matte {np.round(matte, 4)}, shiny {np.round(shiny, 4)}, shiny / matte {np.round(shiny / matte, 3)}")
    assert shiny / matte == pytest.approx([1.0, 1.0, 1.0], abs=0.05)


def hue(rgb):
    """A colour's hue as rgb / its largest channel."""
    rgb = np.asarray(rgb, dtype=np.float64)
    return rgb / rgb.max()


def texels_png(texels):
    out = io.BytesIO()
    Image.frombytes("RGB", (len(texels), 1), bytes(v for texel in texels for v in texel)).save(out, format="PNG")
    return out.getvalue()


LIGHT_TEXELS = [(245, 225, 190), (235, 200, 120)]  # beige and pale wood, 8-bit sRGB


@pytest.mark.parametrize("case", ["beige", "light wood", "two-texel texture"])
def test_T8_R22_a_light_shiny_panel_keeps_its_hue_under_the_coat(tmp_path, case):
    """Ruling R22 (the fix wave's re-review N1): a light colour under a white Ks, whose compensated kd would pass 1 in
    some channel, is scaled down as a whole, so off the highlight the panel keeps its matte hue: rgb / max within 0.02 of
    the matte panel's in every channel (R21's per-channel cap made beige (0.8, 0.7, 0.55) a neutral grey, hue (1, 1, 1),
    and light wood (0.7, 0.45, 0.25) (1, 0.9, 0.52) against (1, 0.64, 0.36)). A texture is scaled by one factor for all
    its texels, from its brightest, so each texel keeps its hue: here a two-texel light texture across the view, its
    left and right quarters checked. The panel is dimmer than matte there (the price of not clipping: 0.66 for beige),
    and that is not checked. The lamp is above, 0.8 m in front of the panel: its mirror image is above the view and the
    two quarters see it alike (with the R21 test's lamp to the side, the quarter nearer it takes the coat's white sheen
    off the edge of the highlight: light wood 0.022 off there, 0.0002 in the far quarter). Measured: at most 0.003
    (beige, light wood) and 0.008 (the texture's quarters); 0.12 to 0.42 without R22."""
    side = dict(lamp_at=(0.0, -0.8, 2.5))
    fields = ({"colour": (0.8, 0.7, 0.55)} if case == "beige" else {"colour": (0.7, 0.45, 0.25)} if case == "light wood"
              else {"texture": texels_png(LIGHT_TEXELS), "half": 1.2})

    def panel(name, **more):
        image = render_rgb(shiny_panel_package(**side, **fields, **more), tmp_path / name, white_sky=False,
                           samples=SHINY_SAMPLES)
        width = image.shape[1]
        return [np.median(image[:, width // 8:3 * width // 8], axis=(0, 1)),
                np.median(image[:, 5 * width // 8:7 * width // 8], axis=(0, 1))]

    matte = panel("matte", specular=None, shininess=1)
    shiny = panel("shiny", specular=(1.0, 1.0, 1.0))
    for region, (m, g) in enumerate(zip(matte, shiny)):
        print(f"T8 R22 {case} region {region}: matte hue {np.round(hue(m), 3)}, shiny hue {np.round(hue(g), 3)}, "
              f"shiny / matte {np.round(g / m, 3)}")
        assert hue(g) == pytest.approx(hue(m), abs=0.02), region
    if case == "two-texel texture":
        assert abs(hue(matte[0])[2] - hue(matte[1])[2]) > 0.1  # the two quarters do show different texels


def test_T8_the_highlight_narrows_as_shininess_grows(tmp_path):
    """The glossiness is SunFlow's 10^(-ln s / ln 5): at s 64 the highlight covers fewer pixels than at s 8, and is
    brighter at its peak, for the same specular colour."""
    white = (1.0, 1.0, 1.0)
    _, soft, _, soft_highlight, soft_panel = render_highlight(tmp_path / "s8", specular=white, shininess=8)
    _, sharp, _, sharp_highlight, sharp_panel = render_highlight(tmp_path / "s64", specular=white, shininess=64)
    soft_area, sharp_area = highlight_pixels(soft, soft_panel), highlight_pixels(sharp, sharp_panel)
    print(f"T8 highlight pixels: s 8 {soft_area}, s 64 {sharp_area}; peak {soft_highlight.mean():.3f}, {sharp_highlight.mean():.3f}")
    assert sharp_area >= 1
    assert sharp_area < 0.5 * soft_area
    assert sharp_highlight.mean() > soft_highlight.mean()


def test_T8_without_the_extension_the_highlight_stays_grey(tmp_path):
    """Review Focus 5: a shiny material whose specular colour is black has no `KHR_materials_specular`: no specular
    layer, Plan 2's renderer mapping (glossy2 at the dielectric 0.04) with the roughness of its shininess, so a faint grey
    highlight at most, never a coloured one."""
    _, _, _, highlight, panel = render_highlight(tmp_path, specular=None)
    assert highlight[0] / highlight[1] == pytest.approx(1.0, abs=0.05)
    assert panel[0] / panel[1] == pytest.approx(1.0, abs=0.05)


# ---- Plan 7 Task 3: the sky behind a lamp's glowing glass before a window (BL-001, AC-12-3) ----
# Task 2's day fixture (test_lamp_glow.day_lamp_package: the sun on, a sky picture, the lamp 1 m before the window) seen
# from test_lamp_glow.SKY_VIEW, where the globe is against the sky, rendered as the engine's film has it (engine.film_outputs
# with the scene's own flags) and read as the engine reads it (sky_layers.read_sky_layers).
import test_lamp_glow as lamp_glow  # noqa: E402

BEHIND_SAMPLES = 64


@dataclasses.dataclass
class BehindGlass:
    """What `behind_glass_render` read of a film."""
    sky: sky_layers.SkyLayers
    unlit: tuple  # (mask, colour), or (None, None)
    share: np.ndarray  # the stop-glass's OBJECT_ID_MASK (zeros without it)
    image: LinearImage  # what the engine tones for a preview (not denoised)
    view: sky_layers.SkyView
    light: engine.LightLayers


def behind_glass_render(pkg, work, config, samples=BEHIND_SAMPLES, seed=lamp_glow.SEED, camera_view=None):
    """`pkg` rendered on the CPU with the product's clamp and path depth (as test_lamp_glow.render_layers) and the job's
    film outputs for the scene's flags (engine.film_outputs: unlit pair, sky, behind glass): (the sky layers, the unlit
    layers (mask, colour) or (None, None), the stop-glass share (OBJECT_ID_MASK, or zeros without it), the LinearImage the
    engine would tone (not denoised), the SkyView, the light layers), as a BehindGlass."""
    work.mkdir(parents=True, exist_ok=True)
    scene, stats = build_scene(pkg, work, config)
    width, height = pkg.render["image"]["width"], pkg.render["image"]["height"]
    depth = lamp_glow.path_depth(pkg, config)
    values = {"renderengine.type": "PATHCPU", "sampler.type": "SOBOL", "batch.haltspp": samples, "renderengine.seed": seed,
              "film.width": width, "film.height": height,
              **{f"path.pathdepth.{kind}": depth for kind in ("total", "diffuse", "glossy", "specular")},
              "path.clamping.variance.maxvalue": engine.radiance_clamp(config.tunables, True),
              **engine.film_outputs(work, False, stats.unlit, True, stats.sky_behind_glass)}
    settings = pyluxcore.Properties()
    for name, value in values.items():
        settings.Set(pyluxcore.Property(name, value))
    film, session = run_session(settings, scene)
    view = sky_layers.sky_view(stats.sky_picture, pkg.render, CONFIG.tunables)
    layers = sky_layers.read_sky_layers(film, view, CONFIG.tunables, behind_glass=stats.sky_behind_glass)
    unlit = engine.read_unlit_layers(film) if stats.unlit else (None, None)
    share = (sky_layers._read(film, pyluxcore.FilmOutputType.OBJECT_ID_MASK, 1) if stats.sky_behind_glass
             else np.zeros((height, width), dtype=np.float32))
    radiance = sky_layers._read(film, pyluxcore.FilmOutputType.RGB, 3)
    light = engine.read_light_layers(film)
    del film, session
    image = LinearImage(radiance, *unlit, "auto", *layers[:4], sky_glow=layers.glow)
    return BehindGlass(layers, unlit, share, image, view, light)


def no_sky_behind_glass(monkeypatch):
    """Renderer 0.7.0's scene: the loader adds nothing for the sky behind glowing glass, and the film reads no more."""
    monkeypatch.setattr(scene_loader, "_add_sky_behind_glass", lambda *args: None)
    built = scene_loader.build_scene

    def build(*args, **kwargs):
        scene, stats = built(*args, **kwargs)
        return scene, dataclasses.replace(stats, sky_behind_glass=False)

    monkeypatch.setattr(sys.modules[__name__], "build_scene", build)


def day_lamp(tmp_path, body="glass", **options):
    width, height = lamp_glow.DAY_SIZE
    return lamp_glow.day_lamp_package(tmp_path, body, **({"width": width, "height": height, "camera": lamp_glow.SKY_VIEW}
                                                         | options))


def test_BL_001_AC_12_3_the_sky_behind_glowing_glass_is_painted_as_behind_plain_glass(tmp_path, monkeypatch):
    """Over the globe's pixels (its stop-glass share at least 0.5) where the glow-off build (the globe as archglass: a
    window to the sky) has its sky mask at least 0.5, the glow-on mask is the glow-off one: mean |on - off| at most
    `checks.skyBehindGlowMaskMax` [TH-55]; with the loader's addition left out (0.7.0) it is above 0.9, the sky lost. With
    window glass (0.8, 0.9, 1.0) and a lamp glass of (0.9, 0.8, 0.7) the painted sky there carries both hues: the ray
    crosses the closed globe twice, so the tint, `sky_colour` over the picture's own in linear light over its largest
    channel, is kt^2 x T over its largest, within 0.02 per channel. The mirror's and the floor's sky mask are 0, as in the
    glow-off build."""
    pkg = day_lamp(tmp_path / "pkg", mirror=True)
    seen = behind_glass_render(pkg, tmp_path / "on", lamp_glow.GLOW_ON)
    on, share = seen.sky, seen.share
    off = behind_glass_render(pkg, tmp_path / "off", lamp_glow.GLOW_OFF, seed=lamp_glow.SEED + 1).sky
    globe = (share >= 0.5) & (off.mask >= 0.5)
    assert globe.sum() >= 20, globe.sum()
    difference = np.abs(on.mask - off.mask)[globe].mean()
    print(f"globe {globe.sum()} px: mean |sky_mask on - off| {difference:.4f}")
    assert difference <= CONFIG.tunables["checks"]["skyBehindGlowMaskMax"]
    assert (on.glow[globe].max(axis=-1) > 0).all() and on.glow[~(share > 0)].max() == 0

    render, (width, height) = pkg.render, lamp_glow.DAY_SIZE
    # 4 px inside the mirror's edge: a window's own mark leaks a sample or two onto the pixels at a frame's edge (a
    # coverage of 1/65 seen once in three renders), as in 0.7.0
    mirror = lamp_glow._box(render, *fixturegen.MIRROR[:2], *fixturegen.MIRROR[2:], fixturegen.MIRROR_Y, width, height,
                            grow=-4)
    floor = slice(int(lamp_glow._project(render, (2.0, 0.0, 0.0), width, height)[1]) + 2, height)
    for layers in (on, off):
        assert layers.mask[mirror].size and layers.mask[floor].size
        assert layers.mask[mirror].max() == 0 and layers.mask[floor].max() == 0

    tinted = day_lamp(tmp_path / "tinted", glass=True, glass_colour=(0.8, 0.9, 1.0), lamp_glass_colour=(0.9, 0.8, 0.7))
    seen = behind_glass_render(tinted, tmp_path / "tinted-on", lamp_glow.GLOW_ON)
    layers, share, view = seen.sky, seen.share, seen.view
    inside = (share >= 0.99) & (layers.mask >= 0.99)
    assert inside.sum() >= 20, inside.sum()
    tint = tone.srgb_decode(layers.colour[inside].astype(np.float64)) / tone.srgb_decode(view.colour[inside].astype(np.float64))
    tint = np.median(tint / tint.max(axis=1, keepdims=True), axis=0)
    expected = np.square([0.9, 0.8, 0.7]) * [0.8, 0.9, 1.0]
    print(f"tint behind the lamp's glass {np.round(tint, 3)}, kt^2 T {np.round(expected / expected.max(), 3)}")
    assert tint == pytest.approx(expected / expected.max(), abs=0.02)

    no_sky_behind_glass(monkeypatch)
    lost = behind_glass_render(pkg, tmp_path / "lost", lamp_glow.GLOW_ON).sky
    assert lost.glow is None
    assert np.abs(lost.mask - off.mask)[globe].mean() > 0.9


# A view across the room from the north, over the panel (z 0.8 to 1.6 at y = 1) and up through the window's upper part, with
# the lamp 0.6 m before the window: the globe is seen against the sky above the panel (its lowest sight line passes 7 cm over
# the panel's top), the panel below it
UNLIT_LAMP_AT = (2.0, 0.6, 1.766)
UNLIT_VIEW = {"position": (2.0, 3.5, 1.6), "forward": (0.0, -1.0, 0.06), "fov_deg": fixturegen.HORIZONTAL_FOV_DEG}


def test_BL_001_an_unlit_panel_and_a_glowing_lamp_before_a_window_keep_their_own_masks(tmp_path):
    """Review Focus 3: the unlit MATERIAL_ID_MASK and the stop-glass OBJECT_ID_MASK are outputs of their own kinds, each read
    at its own index: with an unlit panel and the glowing globe in one view, the unlit mask is the panel's alone (the same
    view without the lamp: equal where both cover the pixel, and within 0.01 in the mean over the pixels either covers, the
    edges' pixel filter sampled apart), the sky mask is 0 on the panel and above 0.5 on the globe."""
    options = {"unlit_panel": True, "lamp_at": UNLIT_LAMP_AT, "camera": UNLIT_VIEW}
    pkg = day_lamp(tmp_path / "pkg", **options)
    seen = behind_glass_render(pkg, tmp_path / "on", lamp_glow.GLOW_ON)
    layers, (unlit, _), share = seen.sky, seen.unlit, seen.share
    bare = day_lamp(tmp_path / "bare", None, **options)  # the lamp's light without a body: no glass, the panel alone
    alone, _ = behind_glass_render(bare, tmp_path / "alone", lamp_glow.GLOW_ON, seed=lamp_glow.SEED + 1).unlit
    panel = unlit >= 0.99
    globe = share >= 0.99
    assert panel.sum() >= 100 and globe.sum() >= 20, (panel.sum(), globe.sum())
    either = (unlit > 0) | (alone > 0)
    assert np.array_equal(unlit[panel & (alone >= 0.99)], alone[panel & (alone >= 0.99)])
    assert np.abs(unlit - alone)[either].mean() <= 0.01
    assert unlit[globe].max() == 0 and share[panel].max() == 0
    assert layers.mask[panel].max() == 0
    assert layers.mask[globe].min() > 0.5


def toned_luminance(image, exposure_ev=0.0):
    """The Rec. 709 luminance of `image` toned (tone.display), in display-linear light."""
    rgb, _ = tone.display(image, exposure_ev, CONFIG.tunables)
    return tone.luminance(tone.srgb_decode(rgb.astype(np.float32) / 255))


# "bulb-in-band" 1 m before the window from 0.8 m, a little below the band's middle: the bulb shows through the band's front
# wall, the sky behind both
BAND_VIEW = {"position": (2.0, 1.8, 1.17), "forward": (0.0, -1.0, 0.0375), "fov_deg": fixturegen.HORIZONTAL_FOV_DEG}
BAND_SIZE = (128, 96)


def test_BL_001_an_inner_glow_behind_glowing_glass_before_a_window_is_kept(tmp_path, monkeypatch):
    """The bulb's glow seen through the glowing band is part of G and is added back over the painted sky: the mean toned
    luminance of the box where the bulb shows through the band less that of a band box beside it is at least 0.9 x the
    same difference with the loader's addition left out (0.7.0: the band and the bulb toned as rendered, no sky)."""
    width, height = BAND_SIZE
    pkg = day_lamp(tmp_path / "pkg", "bulb-in-band", camera=BAND_VIEW, width=width, height=height,
                   lamp_power_W=lamp_glow.INNER_POWER_W)
    x, y, z = lamp_glow.DAY_LAMP_AT
    project = lambda point: lamp_glow._project(pkg.render, point, width, height)  # noqa: E731
    centre, beside = project((x, y + 0.08, z)), project((x + 0.05, y + 0.08, z))  # the bulb seen within 0.027 m
    span = abs(project((x + 0.01, y + 0.08, z))[0] - centre[0])  # pixels per centimetre at the band's front
    box = lambda at: (slice(int(at[1] - span), int(at[1] + span) + 1), slice(int(at[0] - span), int(at[0] + span) + 1))  # noqa: E731
    bulb, band = box(centre), box(beside)
    seen = behind_glass_render(pkg, tmp_path / "on", lamp_glow.GLOW_ON)
    share, image = seen.share, seen.image
    assert share[bulb].min() >= 0.95 and share[band].min() >= 0.95  # the boxes are the glass (a ray or two by the open end)
    assert image.sky_mask[bulb].min() > 0.5 and image.sky_mask[band].min() > 0.5  # the sky is painted behind both
    toned = toned_luminance(image)
    kept = toned[bulb].mean() - toned[band].mean()
    no_sky_behind_glass(monkeypatch)
    before = behind_glass_render(pkg, tmp_path / "before", lamp_glow.GLOW_ON).image
    assert before.sky_mask[bulb].max() == 0
    toned = toned_luminance(before)
    was = toned[bulb].mean() - toned[band].mean()
    print(f"bulb box less band box, toned: {kept:.4f} with the sky painted, {was:.4f} in 0.7.0")
    assert was > 0
    assert kept >= 0.9 * was
