# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""`render --light-groups` (renderer 0.10.1, BL-115; tools only): each light kind's radiance in measure.npz, as LuxCore's
RADIANCE_GROUP output of the kind's light group. CPU renders of the tiny fixture room (Draft); the GPU's verdict is Plan 9
Task 4's run."""
import io
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

import fixturegen
import test_scene_loader
from sunroom_render import scene_loader
from sunroom_render.config import load_config
from sunroom_render.contract import load_package
from sunroom_render.engine import RenderRequest, light_group_film_outputs
from sunroom_render.linear_image import LinearImage
from sunroom_render.materials import STOP_GLASS_ID
from sunroom_render.scene_loader import (CEILING_GROUP, GLOW_GROUP, LAMP_GROUP, LIGHT_GROUPS, SKY_GROUP, SUN_GROUP,
                                         build_scene)

CONFIG = load_config()
NAMES = ("room", "glow", "sun", "sky", "lamps", "ceiling")
SUM_TOLERANCE = 1e-3  # relative, on the mean: the groups add up to the film (the two sky markers' 1e-4 aside)
UNCLAMPED = {"render.radianceClamp": 0, "render.radianceClampNight": 0}  # a firefly clamp acts on the sum, not per group


def sky_picture(width=64, height=32):
    """An equirectangular map, blue above the horizon and green below, as PNG bytes."""
    pixels = np.empty((height, width, 3), dtype=np.uint8)
    pixels[:height // 2], pixels[height // 2:] = (90, 140, 230), (60, 110, 50)
    out = io.BytesIO()
    Image.fromarray(pixels).save(out, format="PNG")
    return out.getvalue()


def day_lamp(folder, **fixture):
    """A day room with a sky picture, window glass and a glass globe in front of the window: the lamp's glass glows, over the
    painted sky (`sky_behind_glass`: the second sky marker, the stop-glass id, the glow's group)."""
    return fixturegen.make_package(folder, sky_texture=sky_picture(), lamp_body="glass", lamp_at=(2.0, 1.0, 1.5),
                                   camera=None, **fixture)


def run_cli(json_path, *extra):
    return subprocess.run([sys.executable, "-m", "sunroom_render", "render", str(json_path), "--device", "cpu", *extra],
                          capture_output=True, text=True, timeout=600)


def tunables_file(folder, extra=None):
    path = folder.parent / (folder.name + "-tunables.json")
    path.write_text(json.dumps({**UNCLAMPED, **(extra or {})}), encoding="utf-8")
    return path


def raw_render(path, *flags, extra=None):
    """`render PATH --measure --no-denoise` unclamped, plus `flags`; returns (final radiance, the groups of measure.npz)."""
    run = run_cli(path, "--measure", "--no-denoise", "--tunables", str(tunables_file(path.parent, extra)), *flags)
    assert run.returncode == 0, run.stdout[-500:] + run.stderr[-500:]
    with np.load(path.parent / "measure.npz", allow_pickle=False) as layers:
        groups = {name[len("group_"):]: layers[name] for name in layers.files if name.startswith("group_")}
    return LinearImage.load(path.parent / "final.npz").radiance, groups


def assert_groups_sum_to_the_film(radiance, groups):
    assert set(groups) == set(NAMES), sorted(groups)
    for name, layer in groups.items():
        assert layer.shape == radiance.shape and layer.dtype == np.float32, (name, layer.shape, layer.dtype)
        assert np.isfinite(layer).all() and layer.min() >= 0, name
    total = sum(groups.values())
    shares = {name: round(float(layer.mean() / radiance.mean()), 4) for name, layer in groups.items()}
    assert total.mean() == pytest.approx(radiance.mean(), rel=SUM_TOLERANCE), (shares, total.mean(), radiance.mean())


def test_light_groups_sum_to_the_raw_film(tmp_path):
    """A day room lit by the sun, the physical sky and a point light: per pixel the six groups add up to the film's raw RGB
    (not denoised, not clamped), the sun's group is lit where the sun reaches the floor, and the kinds the room has not
    (ceiling lights, glows) are zero."""
    path = fixturegen.make_package(tmp_path / "job")
    radiance, groups = raw_render(path, "--light-groups")
    assert_groups_sum_to_the_film(radiance, groups)
    total = sum(groups.values())
    assert np.abs(total - radiance).max() <= 1e-3 * radiance.max(), np.abs(total - radiance).max()
    sunlit = groups["sun"].sum(axis=-1)
    assert sunlit.max() > 0 and (sunlit > 0).mean() > 0.01, (sunlit.max(), (sunlit > 0).mean())
    assert groups["lamps"].max() > 0 and groups["sky"].max() > 0
    assert groups["ceiling"].max() == 0 and groups["glow"].max() == 0
    log = (tmp_path / "job" / "renderer.log").read_text(encoding="utf-8")
    assert "light groups: on" in log


def test_a_missing_kind_is_zeros(tmp_path):
    """A night room (no sun, no sky, no ceiling light): the sun's, the sky's and the ceiling's groups are there, zero."""
    path = fixturegen.make_package(tmp_path / "job", sun=False)
    radiance, groups = raw_render(path, "--light-groups")
    assert_groups_sum_to_the_film(radiance, groups)
    for name in ("sun", "sky", "ceiling", "glow"):
        assert groups[name].shape == radiance.shape and not groups[name].any(), name
    assert groups["lamps"].max() > 0


def properties(scene):
    """Every property of `scene` as a string, but the ids LuxCore draws at random for each object and material (their own
    `.id`, not an `emission.id`)."""
    props = scene.ToProperties()
    return {name: props.Get(name).GetString() for name in props.GetAllNames()
            if not re.fullmatch(r"scene\.(objects|materials)\.\w+\.id", name)}


def test_without_the_flag_nothing_changes(tmp_path):
    """No light and no material gets an `id` the renderer 0.10.0 did not give it, whether the flag is left out or
    `light_groups=False` is asked; `render --measure` without the flag writes no `group_*`. With it, the scene differs from
    that one in light-group ids only."""
    package = load_package(day_lamp(tmp_path / "package"))
    plain, _ = build_scene(package, tmp_path / "work", CONFIG)
    off, _ = build_scene(package, tmp_path / "work", CONFIG, light_groups=False)
    on, _ = build_scene(package, tmp_path / "work", CONFIG, light_groups=True)
    before = properties(plain)
    assert properties(off) == before
    changed = {name for name, value in properties(on).items() if before.get(name) != value}
    assert changed and all(name.endswith(".id") for name in changed), sorted(changed)
    assert set(before) <= set(properties(on))
    for name, value in before.items():  # what 0.10.0 gave an id: the markers, the stop-glass objects, the glows
        if name.endswith(".id") and (name.startswith("scene.lights.skymark") or int(value) in (STOP_GLASS_ID, GLOW_GROUP)):
            assert properties(on)[name] == value, name

    path = day_lamp(tmp_path / "job")
    run = run_cli(path, "--measure")
    assert run.returncode == 0, run.stdout[-500:]
    with np.load(tmp_path / "job" / "measure.npz", allow_pickle=False) as layers:
        assert not [name for name in layers.files if name.startswith("group_")]
    assert "light groups" not in (tmp_path / "job" / "renderer.log").read_text(encoding="utf-8")


def ids(scene):
    """(light name or material name) -> its light group id, of every light and every emitting material of `scene`."""
    props = scene.ToProperties()
    found = {}
    for name in props.GetAllUniqueSubNames("scene.lights"):
        found[name.rsplit(".", 1)[1]] = props.Get(f"{name}.id").GetInt()
    for name in props.GetAllUniqueSubNames("scene.materials"):
        if props.IsDefined(f"{name}.emission.id"):
            found[name.rsplit(".", 1)[1]] = props.Get(f"{name}.emission.id").GetInt()
    return found


def test_each_light_kind_gets_its_group():
    """The groups are the constants of scene_loader, eight in all (LuxCore's most), the sky markers' 1 and 2 and the glows'
    3 among them."""
    assert (SUN_GROUP, SKY_GROUP, LAMP_GROUP, CEILING_GROUP) == (4, 5, 6, 7)
    assert LIGHT_GROUPS == {"room": 0, "glow": GLOW_GROUP, "sun": SUN_GROUP, "sky": SKY_GROUP, "lamps": LAMP_GROUP,
                            "ceiling": CEILING_GROUP}
    assert sorted(set(LIGHT_GROUPS.values()) | {scene_loader.SKY_MARKER_GROUP, scene_loader.SKY_MARKER2_GROUP}) == list(range(8))


def test_the_lights_carry_their_kinds_group(tmp_path):
    # the sun, the sky picture's light, the sky marker beside it, the point light, the glow of a lamp's glass
    package = load_package(day_lamp(tmp_path / "day"))
    package.render["lights"]["ceiling"] = [ceiling_sphere()]
    scene, _ = build_scene(package, tmp_path / "w1", CONFIG, light_groups=True)
    found = ids(scene)
    assert found["sun"] == SUN_GROUP and found[scene_loader.SKY_TEXTURE_LIGHT] == SKY_GROUP
    assert found["p0"] == LAMP_GROUP and found["c0"] == CEILING_GROUP
    assert found[scene_loader.SKY_MARKER_LIGHT] == scene_loader.SKY_MARKER_GROUP
    assert found[scene_loader.SKY_MARKER2_LIGHT] == scene_loader.SKY_MARKER2_GROUP
    assert [group for name, group in found.items() if name.startswith("g")] == [GLOW_GROUP]
    # the physical sky is `sky2`, in the sky's group too
    scene, _ = build_scene(load_package(fixturegen.make_package(tmp_path / "phys")), tmp_path / "w2", CONFIG,
                           light_groups=True)
    assert ids(scene)["sky"] == SKY_GROUP and ids(scene)["sun"] == SUN_GROUP


def test_a_glow_has_its_group_without_a_sky_picture(tmp_path):
    """The glow is group 3 in any scene with `--light-groups`, not only where the sky behind it is read (BL-001)."""
    package = load_package(fixturegen.make_package(tmp_path / "package", sun=False, lamp_body="glass",
                                                   camera=fixturegen.LAMP_CAMERA))
    plain, _ = build_scene(package, tmp_path / "w1", CONFIG)
    assert [group for name, group in ids(plain).items() if name.startswith("g")] == [0]
    on, _ = build_scene(package, tmp_path / "w2", CONFIG, light_groups=True)
    assert [group for name, group in ids(on).items() if name.startswith("g")] == [GLOW_GROUP]


def test_mesh_lights_are_lamps_and_area_lights_ceiling_lights(tmp_path):
    scene, _ = build_scene(test_scene_loader.emitter_package(shares=(0.25, 0.75)), tmp_path / "mesh", CONFIG,
                           light_groups=True)
    assert {name: group for name, group in ids(scene).items() if name.startswith("e")} == {"e0_1": LAMP_GROUP,
                                                                                           "e0_2": LAMP_GROUP}
    scene, _ = build_scene(test_scene_loader.ceiling_package(4), tmp_path / "area", CONFIG, light_groups=True)
    assert ids(scene)["c0"] == CEILING_GROUP  # a ceiling light of a package of renderer 0.2.0: a mesh light of its own
    scene, _ = build_scene(test_scene_loader.ceiling_package(4), tmp_path / "area-off", CONFIG)
    assert ids(scene)["c0"] == 0


def test_a_ceiling_light_lights_its_group(tmp_path):
    """A ceiling sphere light lights the room in group 7 and nothing else's: the groups still add up to the film."""
    path = fixturegen.make_package(tmp_path / "job", sun=False, point_light=False)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["lights"]["ceiling"] = [ceiling_sphere()]
    path.write_text(json.dumps(data), encoding="utf-8")
    radiance, groups = raw_render(path, "--light-groups")
    assert_groups_sum_to_the_film(radiance, groups)
    assert groups["ceiling"].max() > 0
    assert not groups["lamps"].any() and not groups["sun"].any() and not groups["sky"].any()


def test_light_groups_keep_the_sky_layers(tmp_path):
    """The groups change no sampling, so in a day scene with a sky picture, glowing lamp glass and window glass (all eight
    groups at once: the sky markers 1 and 2, the glows 3, the kinds 4 to 7) the job renders and its sky layers and glow
    are those of the job without the flag. CPU renders are not reproducible even at one seed and one thread (LuxCore's
    Sobol sampler: two plain renders differ in fireflies and in a sample or so per pixel), so the layers are compared by
    their means, against the spread between two plain renders."""
    def render(name, *flags):
        path = day_lamp(tmp_path / name)
        run = run_cli(path, "--measure", "--no-denoise", "--seed", "7", "--tunables",
                      str(tunables_file(path.parent)), *flags)
        assert run.returncode == 0, run.stdout[-500:] + run.stderr[-500:]
        image = LinearImage.load(path.parent / "final.npz")
        assert image.sky_mask is not None and image.sky_glow is not None, name  # the scene is the one with the glow
        return {"radiance": image.radiance.mean(), "sky_mask": image.sky_mask.mean(), "sky_glow": image.sky_glow.mean(),
                "glow pixels": float((image.sky_glow.max(axis=-1) > 0).sum())}

    first, second, grouped = render("a"), render("b"), render("c", "--light-groups")
    assert first["glow pixels"] > 0, first
    for name in ("radiance", "sky_mask", "sky_glow"):  # 16 renders: the spread of each is under 0.6 %, the bound is 3 %
        spread = abs(first[name] - second[name])
        assert abs(grouped[name] - first[name]) <= 3 * spread + 0.03 * abs(first[name]), (name, first, second, grouped)
    assert abs(grouped["glow pixels"] - first["glow pixels"]) <= 2, (first, second, grouped)  # where the glow is over the sky


@pytest.mark.parametrize("flags, extra", [(["--no-glow"], None), (["--dark-glow"], None), ([], {"tone.albedoFloor": 0.1}),
                                          (["--seed", "7"], None)], ids=["no-glow", "dark-glow", "tunables", "seed"])
def test_light_groups_with_the_tool_flags(tmp_path, flags, extra):
    """`--no-glow`, `--dark-glow`, `--tunables` and `--seed` each with `--light-groups`: exit 0, the groups add up."""
    path = day_lamp(tmp_path / "job")
    radiance, groups = raw_render(path, "--light-groups", *flags, extra=extra)
    assert_groups_sum_to_the_film(radiance, groups)
    if flags in (["--no-glow"], ["--dark-glow"]):
        assert not groups["glow"].any()  # no glow, or its emission at 0
    else:
        assert groups["glow"].max() > 0  # the globe's glow is in view
    assert groups["sun"].max() > 0 and groups["lamps"].max() > 0


def test_a_glow_is_its_own_group_at_night(tmp_path):
    """A lamp's glowing glass at night, no sky picture to read behind it: its glow is group 3, the lamp's light group 6."""
    path = fixturegen.make_package(tmp_path / "job", sun=False, lamp_body="glass", camera=fixturegen.LAMP_CAMERA)
    radiance, groups = raw_render(path, "--light-groups")
    assert_groups_sum_to_the_film(radiance, groups)
    assert groups["glow"].max() > 0 and groups["lamps"].max() > 0
    assert not groups["sun"].any() and not groups["sky"].any()


def test_light_groups_with_the_panorama_denoise(tmp_path):
    """A Spherical job's denoise wraps the film's edges through a stub session that stands in every radiance group of the
    film (`wrapped_denoise`): with the eight of `--light-groups` it still does, and ends with no note."""
    path = fixturegen.make_package(tmp_path / "job", lens="spherical", width=64, height=32, sky_texture=sky_picture(),
                                   lamp_body="glass", lamp_at=(2.0, 1.0, 1.5))
    run = run_cli(path, "--measure", "--light-groups")
    assert run.returncode == 0, run.stdout[-500:] + run.stderr[-500:]
    assert json.loads(run.stdout.splitlines()[-1])["notes"] == []
    with np.load(tmp_path / "job" / "measure.npz", allow_pickle=False) as layers:
        assert {name for name in layers.files if name.startswith("group_")} == {f"group_{name}" for name in NAMES}


def test_light_groups_need_measure(tmp_path):
    path = fixturegen.make_package(tmp_path / "job")
    run = run_cli(path, "--light-groups")
    assert run.returncode == 2, run.stdout[-300:] + run.stderr[-300:]
    assert "--measure" in run.stderr
    assert not (tmp_path / "job" / "renderer.log").exists()  # refused before any job


def test_the_protocol_cannot_ask_for_light_groups():
    """A request carries no such field unless a tool sets it: `RenderRequest.light_groups` is False."""
    assert RenderRequest(Path("job") / "room.sh3d_render.json").light_groups is False


def test_light_group_outputs_are_filed_by_group_id():
    values = light_group_film_outputs(10, Path("job"))
    assert [values[f"film.outputs.{10 + i}.type"] for i in range(len(NAMES))] == ["RADIANCE_GROUP"] * len(NAMES)
    assert [values[f"film.outputs.{10 + i}.id"] for i in range(len(NAMES))] == [LIGHT_GROUPS[name] for name in NAMES]
    assert len(values) == 3 * len(NAMES)


def ceiling_sphere():
    """A ceiling light of renderer 0.3.0's packages (`lights.ceiling`): a sphere light."""
    return {"kind": "ceilingLight", "roomId": "room-1", "position": [2, 2, 2.25], "radius_m": 0.2, "power_W": 27.0,
            "color": [1, 1, 1], "visibleToCamera": False}
