# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""`render --sky-light physical` (renderer 0.10.4, BL-165, arm S; tools only): by day a home whose sky is a picture is lit by
LuxCore's `sun` + `sky2`, as a home with a physical sky is, while the sky marker and the picture's bytes stay, so the
window view (the painted sky layers) is the picture's. At night, or with a picture that cannot be read, the flag changes
nothing; without it every property is today's. CPU builds and Draft renders of the tiny fixture room."""
import io
import re
import subprocess
import sys

import numpy as np
import pytest
from PIL import Image

import fixturegen
from sunroom_render import protocol, sky_factors
from sunroom_render.config import load_config
from sunroom_render.contract import load_package
from sunroom_render.engine import RenderRequest
from sunroom_render.linear_image import LinearImage
from sunroom_render.scene_loader import SKY_LIGHTS, SKY_MARKER_LIGHT, SKY_TEXTURE_LIGHT, build_scene

CONFIG = load_config()


def sky_picture(width=64, height=32):
    """An equirectangular map, blue above the horizon and green below, as PNG bytes."""
    pixels = np.empty((height, width, 3), dtype=np.uint8)
    pixels[:height // 2], pixels[height // 2:] = (90, 140, 230), (60, 110, 50)
    out = io.BytesIO()
    Image.fromarray(pixels).save(out, format="PNG")
    return out.getvalue()


def package_with_picture(folder, *, sun=True, elevation=None, picture=None):
    """The fixture room with a sky picture, by day or (sun off) at night; the sun at `elevation` degrees when given."""
    package = load_package(fixturegen.make_package(folder, sun=sun, sky_texture=sky_picture() if picture is None else picture))
    if elevation is not None:
        fixturegen.sun_at(package.render, elevation)
    return package


def properties(scene):
    """Every property of `scene` as a string of all its values (a gain's three, not only its first), but the ids LuxCore
    draws at random for each object and material."""
    props = scene.ToProperties()
    return {name: " ".join(props.Get(name).GetStrings()) for name in props.GetAllNames()
            if not re.fullmatch(r"scene\.(objects|materials)\.\w+\.id", name)}


def light_names(scene):
    return sorted(name.split(".")[2] for name in properties(scene) if name.endswith(".type") and name.startswith("scene.lights."))


def light_properties(scene, name):
    return {key: value for key, value in properties(scene).items() if key.startswith(f"scene.lights.{name}.")}


def run_cli(json_path, *extra):
    return subprocess.run([sys.executable, "-m", "sunroom_render", "render", str(json_path), "--device", "cpu", *extra],
                          capture_output=True, text=True, timeout=600)


def test_physical_sky_light_keeps_the_marker_and_the_view(tmp_path):
    """By day with `sky_light="physical"` the scene holds `sky2` and the sky marker and no sky picture light; the stats keep
    the picture's bytes; a CPU render writes the sky layers (`sky_mask`, `sky_colour`) and logs `sky light: physical`."""
    package = package_with_picture(tmp_path / "package")
    scene, stats = build_scene(package, tmp_path / "work", CONFIG, sky_light="physical")
    props = properties(scene)
    assert props["scene.lights.sky.type"] == "sky2" and props["scene.lights.sun.type"] == "sun"
    assert props[f"scene.lights.{SKY_MARKER_LIGHT}.type"] == "constantinfinite"
    assert f"scene.lights.{SKY_TEXTURE_LIGHT}.type" not in props
    assert {"sun", "sky", SKY_MARKER_LIGHT} <= set(light_names(scene))
    assert stats.sky_picture == package.gltf.images[0] == sky_picture()
    assert stats.notes == ()

    path = fixturegen.make_package(tmp_path / "job", sky_texture=sky_picture())
    run = run_cli(path, "--sky-light", "physical")
    assert run.returncode == 0, run.stdout[-500:] + run.stderr[-500:]
    image = LinearImage.load(tmp_path / "job" / "final.npz")
    assert image.sky_mask is not None and image.sky_colour is not None
    assert image.sky_mask.max() > 0.5, image.sky_mask.max()  # the window shows the picture's sky
    assert "sky light: physical" in (tmp_path / "job" / "renderer.log").read_text(encoding="utf-8")


def test_physical_sky_light_lights_as_a_physical_home_does(tmp_path):
    """`sun` and `sky2` of a picture home with the flag are the properties the same home with `sky.mode` "physical" has,
    whatever the sun's height: no gain above the horizon, the twilight factor below it; and no turbidity note (the
    elevation factors are the picture's alone)."""
    other_turbidity = CONFIG.tunables["sky"]["elevationFactorsTurbidity"] + 2
    for elevation in (60, 15, -2):
        package = package_with_picture(tmp_path / f"package{elevation}", elevation=elevation)
        package.render["environment"]["sun"]["turbidity"] = other_turbidity
        picture, stats = build_scene(package, tmp_path / f"work{elevation}", CONFIG, sky_light="physical")
        assert stats.notes == (), elevation
        physical_home = load_package(fixturegen.make_package(tmp_path / f"home{elevation}", sun=True))
        fixturegen.sun_at(physical_home.render, elevation)
        physical_home.render["environment"]["sun"]["turbidity"] = other_turbidity
        assert physical_home.render["environment"]["sky"]["mode"] == "physical"
        home, _ = build_scene(physical_home, tmp_path / f"homework{elevation}", CONFIG)
        for light in ("sun", "sky"):
            assert light_properties(picture, light), (elevation, light)  # the lights are there to be compared
            assert light_properties(picture, light) == light_properties(home, light), (elevation, light)
        gain = light_properties(picture, "sky").get("scene.lights.sky.gain")
        if elevation < 0:
            expected = sky_factors.twilight_factor(elevation, CONFIG.tunables)
            assert [float(x) for x in gain.split()] == pytest.approx([expected] * 3, rel=1e-6)
            assert expected < 1
        else:
            assert [float(x) for x in gain.split()] == pytest.approx([1.0] * 3)  # LuxCore's default, none set


def test_physical_sky_light_at_night_is_today(tmp_path):
    """A night package (sun off): the picture's `infinite` light at its night gain, no sun, no sky2, no marker; the scene's
    properties with the flag are those without it."""
    package = package_with_picture(tmp_path / "package", sun=False)
    plain, plain_stats = build_scene(package, tmp_path / "work", CONFIG)
    physical, physical_stats = build_scene(package, tmp_path / "work", CONFIG, sky_light="physical")
    assert properties(physical) == properties(plain)
    props = properties(physical)
    assert props[f"scene.lights.{SKY_TEXTURE_LIGHT}.type"] == "infinite"
    expected = float(package.render["environment"]["sky"]["texture"]["gain"]) * float(CONFIG.tunables["sky"]["textureNightFactor"])
    assert [float(x) for x in props[f"scene.lights.{SKY_TEXTURE_LIGHT}.gain"].split()] == pytest.approx([expected] * 3, rel=1e-6)
    assert "sky" not in light_names(physical) and "sun" not in light_names(physical)
    assert (physical_stats.sun, physical_stats.sky_picture, physical_stats.notes) == \
           (plain_stats.sun, plain_stats.sky_picture, plain_stats.notes) == (False, None, ())


def test_an_unreadable_picture_is_today_with_the_flag(tmp_path):
    """A picture that cannot be decoded: the note of today and the physical sky, with or without the flag, and no picture."""
    package = package_with_picture(tmp_path / "package", picture=b"corrupt", elevation=-2)
    plain, plain_stats = build_scene(package, tmp_path / "work", CONFIG)
    physical, physical_stats = build_scene(package, tmp_path / "work", CONFIG, sky_light="physical")
    assert properties(physical) == properties(plain)
    assert physical_stats.notes == plain_stats.notes == ("sky texture unreadable: a physical sky is rendered",)
    assert physical_stats.sky_picture is None
    assert f"scene.lights.{SKY_TEXTURE_LIGHT}.type" not in properties(physical) and "sky" in light_names(physical)


@pytest.mark.parametrize("elevation, sun", [(60, True), (-2, True), (None, False)])
def test_default_is_unchanged(tmp_path, elevation, sun):
    """Without the flag, or with `sky_light="picture"`, the scene is today's: the picture's light `skytex` (at k(e) x t(e)
    of the sun's height) and the marker by day, no `sky2`, the turbidity note where it applied; the same properties."""
    package = package_with_picture(tmp_path / "package", sun=sun, elevation=elevation)
    plain, plain_stats = build_scene(package, tmp_path / "work", CONFIG)
    picture, picture_stats = build_scene(package, tmp_path / "work", CONFIG, sky_light="picture")
    assert properties(picture) == properties(plain)
    assert picture_stats == plain_stats
    names = light_names(plain)
    assert SKY_TEXTURE_LIGHT in names and "sky" not in names
    assert (SKY_MARKER_LIGHT in names) is sun
    assert ("sun" in names) is sun
    if sun:
        expected = float(package.render["environment"]["sky"]["texture"]["gain"]) * sky_factors.sky_factor(elevation, CONFIG.tunables)
        gain = light_properties(plain, SKY_TEXTURE_LIGHT)[f"scene.lights.{SKY_TEXTURE_LIGHT}.gain"]
        assert [float(x) for x in gain.split()] == pytest.approx([expected] * 3, rel=1e-6)


def test_the_default_is_picture_and_the_protocol_cannot_ask_for_the_flag(tmp_path):
    """`RenderRequest.sky_light` is "picture" unless a tool asks, `SKY_LIGHTS` names the two, and a `render` message of the
    protocol, whatever it carries, builds a request with the default."""
    assert SKY_LIGHTS == ("picture", "physical")
    assert RenderRequest(tmp_path / "room.sh3d_render.json").sky_light == "picture"
    message = {"type": "render", "job": str(tmp_path), "scene": "room.sh3d_render.json", "sky_light": "physical"}
    assert protocol._request(message, CONFIG).sky_light == "picture"


def test_an_unknown_sky_light_is_an_error(tmp_path):
    """The CLI takes `picture` or `physical`; another value is an argparse error (exit 2) before anything renders, and
    `build_scene` refuses it too."""
    path = fixturegen.make_package(tmp_path / "job", sky_texture=sky_picture())
    run = run_cli(path, "--sky-light", "daylight")
    assert run.returncode == 2 and "--sky-light" in run.stderr, run.stderr[-500:]
    assert not (tmp_path / "job" / "final.png").exists()
    with pytest.raises(ValueError, match="sky_light"):
        build_scene(load_package(path), tmp_path / "work", CONFIG, sky_light="daylight")
