# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The sky arms' figures (CW6, BL-165; Phase 2 Plan 9 spec §4.1, §4.2): CW6's relative colour, its ΔE00 less the seed noise,
the box placement and the decision table. Synthetic PNGs and arrays; the Windows renders are `sky_arms.py run`'s."""
import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

import sky_arms
from sunroom_render import colorimetry

SHADE = [0, 0, 16, 16]
SUN = [16, 0, 32, 16]
BOXES = {"shade": SHADE, "sun": SUN}
SUN_RGB = np.array([0.8, 0.6, 0.4])


def write_png(path: Path, shade_rgb, sun_rgb=SUN_RGB, seed: int = 0) -> Path:
    """A 32 x 16 sRGB PNG: the shade box's linear colour on the left half, the sun box's on the right, each dithered by
    half a code before rounding so that a box's mean decodes to its colour, not to the nearest 8-bit step."""
    linear = np.empty((16, 32, 3))
    linear[:, :16] = shade_rgb
    linear[:, 16:] = sun_rgb
    encoded = np.where(linear <= 0.0031308, 12.92 * linear, 1.055 * np.power(linear, 1 / 2.4) - 0.055) * 255
    noise = np.random.default_rng(seed).uniform(-0.5, 0.5, encoded.shape)
    Image.fromarray(np.clip(np.round(encoded + noise), 0, 255).astype(np.uint8)).save(path)
    return path


def no_mask() -> np.ndarray:
    return np.zeros((16, 32), dtype=bool)


def test_arm_T_changes_only_the_turbidity(tmp_path):
    source_folder = tmp_path / "case" / "gpu"
    source_folder.mkdir(parents=True)
    glb = bytes(range(256)) * 4
    (source_folder / "scene.glb").write_bytes(glb)
    package = {"gltf": {"uri": "scene.glb", "sha256": "x", "rootNode": 0},
               "environment": {"sun": {"enabled": True, "turbidity": 6, "elevation_deg": 15.0}, "sky": {"mode": "texture"}},
               "quality": {"preset": "standard"}}
    source = source_folder / "scene.sh3d_render.json"
    source.write_text(json.dumps(package), encoding="utf-8")
    (source_folder / "final.png").write_bytes(b"not part of the package")

    copy = sky_arms.arm_package(source, tmp_path / "out", "T", 2.8)

    copied = json.loads(copy.read_text(encoding="utf-8"))
    assert copied["environment"]["sun"]["turbidity"] == 2.8
    copied["environment"]["sun"]["turbidity"] = 6
    assert copied == package
    assert (copy.parent / "scene.glb").read_bytes() == glb
    assert not (copy.parent / "final.png").exists()
    base = sky_arms.arm_package(source, tmp_path / "out-base", "base", None)
    assert json.loads(base.read_text(encoding="utf-8")) == package


def test_relative_colour_cancels_brightness(tmp_path):
    r_03 = sky_arms.relative_colour(write_png(tmp_path / "a.png", SUN_RGB * 0.3), BOXES, no_mask())
    r_05 = sky_arms.relative_colour(write_png(tmp_path / "b.png", SUN_RGB * 0.5, seed=1), BOXES, no_mask())
    assert r_03 @ sky_arms.REC709 == pytest.approx(0.18)
    assert r_03 == pytest.approx(np.full(3, 0.18), abs=0.002)  # grey: the shade is the sun's own colour
    assert sky_arms.figure([r_03], [r_05])["dE"] < 0.1


def test_relative_colour_sees_a_hue_shift(tmp_path):
    grey = sky_arms.relative_colour(write_png(tmp_path / "a.png", SUN_RGB * 0.3), BOXES, no_mask())
    bluer = sky_arms.relative_colour(write_png(tmp_path / "b.png", SUN_RGB * np.array([0.3, 0.3, 0.36]), seed=1), BOXES,
                                     no_mask())
    assert sky_arms.figure([grey], [bluer])["dE"] > 3


def test_relative_colour_leaves_out_the_masked_pixels(tmp_path):
    png = write_png(tmp_path / "a.png", SUN_RGB * 0.3)
    with Image.open(png) as image:
        pixels = np.asarray(image).copy()
    pixels[:4, :] = (0, 0, 255)  # the top rows are a blue window in both boxes
    Image.fromarray(pixels).save(png)
    mask = no_mask()
    mask[:4, :] = True
    assert sky_arms.relative_colour(png, BOXES, mask) == pytest.approx(np.full(3, 0.18), abs=0.002)


def _solve(function, target: float, low: float = 0.0, high: float = 1.0) -> float:
    """The t in [low, high] at which the increasing `function(t)` is `target` (bisection)."""
    for _ in range(80):
        middle = (low + high) / 2
        low, high = (middle, high) if function(middle) < target else (low, middle)
    return (low + high) / 2


def test_figure_subtracts_the_seed_noise():
    grey = np.full(3, 0.18)
    red, blue = np.array([1.0, -0.5, -0.5]), np.array([-0.5, -0.5, 1.0])

    def de(a, b):
        return colorimetry.delta_e2000(colorimetry.lab_from_rgb(a), colorimetry.lab_from_rgb(b))

    t = _solve(lambda t: de(grey + t * red * 0.1, grey - t * red * 0.1), 1.0)
    u = _solve(lambda u: de(grey, grey + u * blue * 0.1), 3.5)
    base = [grey + t * red * 0.1, grey - t * red * 0.1]  # their mean is grey; their ΔE00 is 1.0
    result = sky_arms.figure(base, [grey + u * blue * 0.1])
    assert result["noise"] == pytest.approx(1.0, abs=1e-6)
    assert result["dE"] == pytest.approx(3.5, abs=1e-6)
    assert result["net"] == pytest.approx(2.5, abs=1e-6)
    assert result["visible"] is False
    assert sky_arms.figure(base, [grey])["net"] == 0.0  # never below 0


def _measure(path: Path, groups: dict, albedo, direct=None, indirect=None, **extra) -> Path:
    np.savez(path, albedo=albedo, direct=np.zeros_like(albedo) if direct is None else direct,
             indirect=np.zeros_like(albedo) if indirect is None else indirect,
             **{f"group_{kind}": value for kind, value in groups.items()}, **extra)
    return path


def test_place_boxes_needs_both_light_kinds(tmp_path):
    shape = (60, 120, 3)
    albedo = np.full(shape, 0.5, dtype=np.float32)
    measure = _measure(tmp_path / "measure.npz", {"room": np.ones(shape, np.float32), "sky": np.ones(shape, np.float32)},
                       albedo)
    write_png(tmp_path / "final.png", SUN_RGB * 0.3)
    with pytest.raises(ValueError, match="sun"):
        sky_arms.place_boxes(measure, tmp_path / "final.png", size=8)


def test_place_boxes_puts_the_shade_on_the_same_floor_nearest_the_sun(tmp_path):
    shape = (60, 120, 3)
    albedo = np.full(shape, 0.5, dtype=np.float32)
    albedo[:, 100:] = 0.2  # another material on the right: no shade box there
    sun = np.zeros(shape, np.float32)
    sun[20:40, 40:70] = 5.0  # the sun patch
    sky = np.full(shape, 0.1, dtype=np.float32)
    glass = np.zeros(shape[:2], np.float32)
    glass[:, :10] = 1.0  # a window on the left
    measure = _measure(tmp_path / "measure.npz", {"sun": sun, "sky": sky}, albedo, direct=sun, indirect=sky, glass=glass)
    np.savez(tmp_path / "final.npz", radiance=np.zeros(shape, np.float32), sky_mask=np.zeros(shape[:2], np.float32))
    boxes = sky_arms.place_boxes(measure, tmp_path / "final.png", size=8)
    x0, y0, x1, y1 = boxes["sun"]
    assert (x1 - x0, y1 - y0) == (8, 8) and 40 <= x0 and x1 <= 70 and 20 <= y0 and y1 <= 40
    sx0, sy0, sx1, sy1 = boxes["shade"]
    assert (sx1 - sx0, sy1 - sy0) == (8, 8)
    shade_share = sun[sy0:sy1, sx0:sx1].sum()
    assert shade_share == 0 and sx0 >= 10 and sx1 <= 100
    # nearest: the shade box touches the patch's edge (no box nearer than one that abuts it)
    assert sx1 == 40 or sx0 == 70 or sy1 == 20 or sy0 == 40


def test_place_boxes_finds_a_shade_lit_by_the_suns_bounce(tmp_path):
    """The sun group counts bounced sun: a shaded floor gets half its light from it, but none of it direct."""
    shape = (40, 80, 3)
    albedo = np.full(shape, 0.5, dtype=np.float32)
    sun = np.full(shape, 1.0, dtype=np.float32)  # the sun's bounce everywhere: half the shade's light
    sky = np.full(shape, 1.0, dtype=np.float32)
    sun[10:30, 50:75] = 9.0  # the sun patch
    direct = np.zeros(shape, np.float32)
    direct[10:30, 50:75] = 8.0
    indirect = np.full(shape, 2.0, dtype=np.float32)
    measure = _measure(tmp_path / "measure.npz", {"sun": sun, "sky": sky}, albedo, direct=direct, indirect=indirect)
    boxes = sky_arms.place_boxes(measure, tmp_path / "final.png", size=8)
    sx0, sy0, sx1, sy1 = boxes["shade"]
    assert direct[sy0:sy1, sx0:sx1].sum() == 0
    assert sun[sy0:sy1, sx0:sx1].sum() / (sun + sky)[sy0:sy1, sx0:sx1].sum() == pytest.approx(0.5)
    x0, y0, x1, y1 = boxes["sun"]
    assert 50 <= x0 and x1 <= 75 and 10 <= y0 and y1 <= 30


def test_place_boxes_judges_noisy_pixels_by_their_means(tmp_path):
    """At 64 samples a pixel's share is noise: no square passes on every pixel; the means place both boxes, seeds averaged."""
    shape = (40, 80, 3)
    rng = np.random.default_rng(3)
    albedo = np.full(shape, 0.5, dtype=np.float32)
    sun_patch = np.zeros(shape, bool)
    sun_patch[10:30, 50:75] = True
    paths = []
    for seed in range(2):
        dark = rng.random(shape[:2]) < 0.2  # a fifth of the sun patch's pixels get no sun ray this seed
        direct = np.where(sun_patch & ~dark[..., None], 8.0, 0.0).astype(np.float32)
        bounce = rng.uniform(0.0, 9.0, shape).astype(np.float32)  # the sun's bounce: a pixel's share 0 to 0.9
        sun = (direct + bounce).astype(np.float32)
        sky = np.full(shape, 1.0, dtype=np.float32)
        indirect = (bounce + sky).astype(np.float32)
        assert (np.where(sun_patch, sun / (sun + sky), 1.0) < sky_arms.SUN_SHARE_MIN).any()  # no all-pixel sun square
        paths.append(_measure(tmp_path / f"measure-{seed}.npz", {"sun": sun, "sky": sky}, albedo, direct=direct,
                              indirect=indirect))
    boxes = sky_arms.place_boxes(paths, tmp_path / "final.png", size=8)
    x0, y0, x1, y1 = boxes["sun"]
    assert 50 <= x0 and x1 <= 75 and 10 <= y0 and y1 <= 30
    sx0, sy0, sx1, sy1 = boxes["shade"]
    assert not sun_patch[sy0:sy1, sx0:sx1].any()
    # nearest: no 8 px box on the 4 px grid that misses the patch is nearer the sun box (centre to centre)
    def distance(box):
        return np.hypot(box[0] - x0, box[1] - y0)
    candidates = [(x, y) for y in range(0, 33, 4) for x in range(0, 73, 4) if not sun_patch[y:y + 8, x:x + 8].any()]
    assert distance((sx0, sy0)) == pytest.approx(min(distance(c) for c in candidates))


def figures(**arms) -> dict:
    """A report's cases: `arms` maps `case_arm` (`lowsun`, `noon`, `dof`, `flat` for the real case ids) to whether that
    arm's figure is visible; every case's base has its figure and a sun box that passes the sun-patch check."""
    ids = {"lowsun": "example7-low-sun", "noon": "example7", "dof": "example7-dof", "flat": "modern-flat"}
    cases: dict = {}
    for key, visible in arms.items():
        case, arm = key.rsplit("_", 1)
        entry = cases.setdefault(ids[case], {"arms": {"base": {"figure": {"visible": False},
                                                               "sunPatch": {"share": 0.9, "shareMin": 0.5, "ok": True}}}})
        entry["arms"][arm] = {"figure": {"visible": visible}}
    return cases


@pytest.mark.parametrize("arms, expected", [
    ({"lowsun_S": True, "lowsun_T": False}, "L2"),
    ({"lowsun_S": True, "lowsun_T": True}, "L2+T"),
    ({"lowsun_S": False, "lowsun_T": True}, "L2prime"),
    ({"lowsun_S": False, "lowsun_T": False}, "none"),
    ({"lowsun_S": False, "lowsun_T": False, "noon_S": True}, "L2"),
    ({"lowsun_S": False, "lowsun_T": False, "dof_T": True}, "L2prime"),
    ({"lowsun_S": False, "lowsun_T": False, "flat_T": True}, "none"),  # Modern Flat is the IQ6 case: reported, not read
])
def test_decision_table(arms, expected):
    assert sky_arms.decision(figures(**arms), band_misses=[]) == expected
    assert sky_arms.decision(figures(**arms), band_misses=[{"elevation": 15, "missed": ["diffuseShare"]}]) == "stop"


def _broken(change) -> dict:
    cases = figures(lowsun_S=True, lowsun_T=False)
    change(cases["example7-low-sun"])
    return cases


@pytest.mark.parametrize("change, said", [
    (lambda e: e["arms"].__setitem__("T", {"error": "not rendered: no measure.npz"}), "example7-low-sun/T: no figure"),
    (lambda e: (e.clear(), e.update({"error": "no boxes for example7-low-sun"})), "no boxes"),
    (lambda e: e["arms"]["base"]["sunPatch"].update({"share": 0.2, "ok": False}), "not a sun patch"),
    (lambda e: e["arms"]["base"].pop("sunPatch"), "sun-patch check did not run"),
    (lambda e: e["arms"]["S"].update({"sharesError": "the boxes' mean albedos differ"}), "mean albedos differ"),
])
def test_a_cw6_case_that_cannot_be_read_makes_the_decision_incomplete(change, said):
    cases = _broken(change)
    assert sky_arms.decision(cases, band_misses=[]) == "incomplete"
    assert any(said in reason for reason in sky_arms.incomplete_reasons(cases))
    assert sky_arms.decision(cases, band_misses=[{"elevation": 4}]) == "stop"  # a band miss still stops


def test_an_iq6_case_that_cannot_be_read_leaves_the_decision_alone():
    cases = figures(lowsun_S=True, flat_T=False)
    cases["modern-flat"]["arms"]["T"] = {"error": "not rendered"}
    assert sky_arms.decision(cases, band_misses=[]) == "L2"


def test_decision_reads_the_daylight_reports_band_misses(tmp_path):
    report = tmp_path / "daylight.json"
    report.write_text(json.dumps({"rows": [], "bandMisses": [{"elevation": 4, "missed": ["xy"]}]}), encoding="utf-8")
    assert sky_arms.band_misses(report) == [{"elevation": 4, "missed": ["xy"]}]
    report.write_text(json.dumps({"rows": []}), encoding="utf-8")
    with pytest.raises(ValueError, match="bandMisses"):
        sky_arms.band_misses(report)



def _render(folder: Path, shade_rgb, seed: int) -> None:
    """One seed's render folder: `final.png` (shade box left, sun box right), `final.npz`, `measure.npz` and the package."""
    folder.mkdir(parents=True)
    write_png(folder / "final.png", shade_rgb, seed=seed)
    shape = (16, 32, 3)
    sun = np.zeros(shape, np.float32)
    sun[:, 16:] = 4.0
    sky = np.full(shape, 0.5, dtype=np.float32)
    albedo = np.full(shape, 0.5, dtype=np.float32)
    direct, indirect = sun + 0.2, np.full(shape, 0.3, dtype=np.float32)
    np.savez(folder / "measure.npz", albedo=albedo, direct=direct, indirect=indirect, emission=np.zeros(shape, np.float32),
             group_sun=sun, group_sky=sky)
    np.savez(folder / "final.npz", radiance=np.zeros(shape, np.float32))
    (folder / "scene.sh3d_render.json").write_text(json.dumps({"environment": {"sun": {"enabled": True}}}), encoding="utf-8")


def test_report_folder_gives_each_arm_its_figure_shares_and_bounce(tmp_path):
    case = tmp_path / "example7"
    (tmp_path / "modern-flat").mkdir()
    (tmp_path / "modern-flat" / "arms.json").write_text(json.dumps({"arms": ["base"]}), encoding="utf-8")
    case.mkdir()
    (case / "arms.json").write_text(json.dumps({"arms": ["base", "S"], "skipped": {"T": "the package's own"},
                                                "turbidity": 6, "packageTurbidity": 6}), encoding="utf-8")
    for seed in (1, 7):
        _render(case / "base" / f"seed-{seed}", SUN_RGB * 0.3, seed)
        _render(case / "S" / f"seed-{seed}", SUN_RGB * np.array([0.3, 0.3, 0.4]), seed + 10)
    boxes = tmp_path / "boxes.json"
    boxes.write_text(json.dumps({"example7": BOXES | {"placedBy": "rule", "seen": None}}), encoding="utf-8")
    result = sky_arms.report_folder(tmp_path, boxes)
    entry = result["cases"]["example7"]
    assert entry["skipped"] == {"T": "the package's own"}
    assert entry["arms"]["base"]["figure"]["dE"] == pytest.approx(0.0, abs=0.05)
    assert entry["arms"]["S"]["figure"]["visible"] is True
    assert entry["arms"]["S"]["shares"]["sun"]["shade"] == pytest.approx(0.0)
    assert entry["arms"]["S"]["shares"]["sun"]["sun"] == pytest.approx(4.0 / 4.5)
    assert entry["arms"]["base"]["bounceShareShade"] == pytest.approx(0.3 / 0.5)
    sun_patch = entry["arms"]["base"]["sunPatch"]  # half the frame sunlit: below 4 x the median direct light, so no patch
    assert sun_patch == {"share": 0.0, "shareMin": 0.5, "ok": False}
    assert result["decision"] == "incomplete"  # the synthetic sun box fails the sun-patch check
    assert result["incomplete"] == ["example7: the sun box is not a sun patch (share 0.0, under 0.5)"]
    assert result["unseen"] == ["example7"]
    assert entry["cw6"] is True and entry["iq6"] is False
    assert result["cases"]["modern-flat"]["iq6"] is True and "no boxes" in result["cases"]["modern-flat"]["error"]
