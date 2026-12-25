# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""vram_check (P3-3 Task 3, AC-09-2, AC-09-3, AC-22-1): the memory model, the package's pre-scan, the texture plan and the
size that fits. Pure: no LuxCore, no GPU."""
import io
import struct
import zlib

import pytest
from PIL import Image

import fixturegen
from sunroom_render import materials, vram_check
from sunroom_render.config import load_config
from sunroom_render.contract import RawPackage, read_package

MIB = vram_check.MIB
M = vram_check.MemoryModel(
    base_mb=600, film_bpp={"plain": 64, "denoise": 16, "unlit": 8, "sky": 8, "behindGlass": 8, "glass": 8},
    bytes_per_triangle=100, build_triangle_factor=1.5, reserve_mb=256, reserve_share=0.05, texture_floor_px=512,
    assumed_in_use_mb=1500, free_round_mb=256,
    texture_bytes_per_texel={"L": 1, "LA": 2, "RGB": 3, "RGBA": 4, "P": 3, "CMYK": 3, "I;16": 4})


TABLE = M.texture_bytes_per_texel


def tex(index, width, height, bytes_per_texel):
    return vram_check.TextureInfo(index, width, height, bytes_per_texel=bytes_per_texel)


def scan_of(outputs=("plain", "denoise"), triangles=0, textures=(), sky_bytes=0):
    return vram_check.PackageScan(frozenset(outputs), triangles, tuple(textures), sky_bytes)


@pytest.mark.parametrize("size, expected", [
    ((8192, 6144), (7280, 5460)), ((16384, 8192), (8912, 4456)), ((10230, 7670), (7280, 5458)),
    ((16384, 16384), (6304, 6304)), ((4096, 3072), (4096, 3072)), ((16000, 40), (16000, 40))])
def test_largest_fitting_vectors(size, expected):  # the same vectors as Task 11's Java test
    assert vram_check.largest_fitting(*size, fixed_mb=600, bytes_per_pixel=80, budget_mb=3635.2) == expected


def test_nothing_fits_when_the_fixed_part_fills_the_budget():
    assert vram_check.largest_fitting(1024, 768, fixed_mb=600, bytes_per_pixel=80, budget_mb=600) is None


def test_the_model_reads_the_tunables():
    tunables = load_config().tunables
    model = vram_check.MemoryModel.of(tunables)
    assert model.base_mb == tunables["memory"]["baseMB"]
    assert model.film_bpp == tunables["memory"]["filmBytesPerPixel"]
    assert set(model.film_bpp) == set(vram_check.OUTPUT_KINDS)
    assert model.reserve(8192) == tunables["memory"]["reserveMB"] + tunables["memory"]["reserveShare"] * 8192


def test_a_texture_halves_to_no_less_than_one_texel():
    texture = tex(0, 1024, 1, 3)
    assert texture.size_at(2) == (256, 1)
    assert texture.bytes_at(2) == 768


def test_size_at_rounds_up_as_the_shrunk_file_is_written():
    texture = tex(0, 1025, 750, 3)
    assert texture.size_at(1) == (513, 375)
    assert texture.size_at(3) == (129, 94)


def test_the_plan_halves_the_biggest_first():
    a, b, c = tex(0, 8192, 8192, 3), tex(1, 4096, 4096, 4), tex(2, 2048, 2048, 3)  # 192, 64 and 12 MiB
    assert vram_check.texture_plan((a, b, c), 100 * MIB, 512).halvings == ((0, 1), (1, 1))


def test_ties_go_by_index_and_the_floor_holds():
    two = (tex(0, 1024, 1024, 3), tex(1, 1024, 1024, 3))
    assert vram_check.texture_plan(two, 4 * MIB, 512).halvings == ((0, 1),)
    assert vram_check.texture_plan(two, 1 * MIB, 512) is None  # 512 px each is 1.5 MiB: below the floor no more


def test_nothing_is_shrunk_when_everything_fits():
    plan = vram_check.texture_plan((tex(0, 1024, 1024, 3),), 3 * MIB, 512)
    assert plan == vram_check.NOTHING_SHRUNK
    assert plan.halved(0) == 0
    assert plan.reduced(scan_of()) is None


def test_the_reduction_names_the_largest_planned_texture():
    textures = (tex(0, 8192, 2048, 3), tex(1, 4096, 4096, 4), tex(2, 16, 16, 3))  # 48, 64 MiB and nothing much
    plan = vram_check.TexturePlan(((0, 2), (1, 1)))
    assert plan.halved(0) == 2
    assert plan.halved(2) == 0
    assert plan.reduced(scan_of(textures=textures)) == {
        "count": 2, "of": 3, "largestFrom": 8192, "largestTo": 2048, "savedMB": 93}  # 45 + 48


def test_a_plan_is_the_same_for_the_same_inputs():
    textures = (tex(0, 4096, 4096, 3), tex(1, 4096, 4096, 3), tex(2, 2048, 4096, 4))
    first, second = (vram_check.texture_plan(textures, 40 * MIB, 512) for _ in range(2))
    assert first == second
    assert hash(first) == hash(second)
    assert first == vram_check.texture_plan(tuple(reversed(textures)), 40 * MIB, 512)


def test_free_memory_is_nvidia_smis_free_when_given():
    result = vram_check.check(M, scan_of(), 1024, 768, total_mb=8192, used_mb=100, own_mb=0, free_mb=3000)
    assert result.free_mb == 2816
    assert result.others_mb == 100


def test_the_check_adds_up_the_model():
    scan = scan_of(triangles=MIB, textures=(tex(0, 1024, 1024, 4),), sky_bytes=2 * MIB)
    result = vram_check.check(M, scan, 1024, 1024, total_mb=8192, used_mb=1000, own_mb=300)
    predicted = 600 + 80 + 150 + 2 + 4  # base, film at 80 B/px, 1.5 x 100 B a triangle, sky, texture
    assert result.predicted_mb == pytest.approx(predicted)
    assert result.need_mb == pytest.approx(predicted + 256 + 0.05 * 8192)
    assert (result.plan, result.fits, result.refused) == (vram_check.NOTHING_SHRUNK, None, False)
    assert result.others_mb == 700


def test_AC_22_1_textures_that_do_not_fit_are_planned():
    scan = scan_of(textures=(tex(0, 8192, 8192, 4),))  # 256 MiB, 64 MiB halved once
    result = vram_check.check(M, scan, 1024, 1024, total_mb=2048, used_mb=None, own_mb=0, free_mb=1280)
    assert result.plan.halvings == ((0, 1),)  # 1280 - 358.4 - 600 - 80 leaves 241.6 MiB
    assert result.predicted_mb == pytest.approx(600 + 80 + 64)


def test_free_memory_without_nvidia_smi_uses_the_assumed_figure():
    result = vram_check.check(M, scan_of(textures=()), 1024, 768, total_mb=8192, used_mb=None, own_mb=0)
    assert result.free_mb == (8192 - 1500) // 256 * 256
    assert result.others_mb == 1500


def test_a_card_smaller_than_the_assumed_figure_has_nothing_free():
    result = vram_check.check(M, scan_of(), 1024, 768, total_mb=1024, used_mb=None, own_mb=0)
    assert (result.free_mb, result.others_mb) == (0, 1024)
    assert result.refused and result.fits is None
    assert min(result.need_mb, result.predicted_mb, result.free_mb, result.others_mb) >= 0


def test_AC_09_2_a_job_that_cannot_fit_is_refused_with_a_size_that_would():
    result = vram_check.check(M, scan_of(textures=()), 8192, 6144, total_mb=4096, used_mb=0, own_mb=0)
    assert result.refused and result.fits == (7280, 5460) and result.need_mb > result.free_mb


def test_a_refusal_counts_every_texture_at_its_floor():
    scan = scan_of(textures=(tex(0, 2048, 2048, 4),))  # 1 MiB at its 512 px floor
    result = vram_check.check(M, scan, 8192, 6144, total_mb=4096, used_mb=0, own_mb=50)
    assert result.refused
    assert result.predicted_mb == pytest.approx(600 + 1 + 80 * 8192 * 6144 / MIB)
    assert result.fits == vram_check.largest_fitting(8192, 6144, fixed_mb=601, bytes_per_pixel=80, budget_mb=3635.2)
    assert result.others_mb == 0


def test_stop_within_adds_each_term():
    client = {"startStopBase_s": 1.0, "startStopPerMB_s": 0.01, "startStopPerMP_s": 0.5, "startStopPerTextureGB_s": 3.0}
    within = vram_check.stop_within_s({"client": client}, 200, 2000, 1000, 2 * 2 ** 30)
    assert within == pytest.approx(1.0 + 2.0 + 1.0 + 6.0)


# ---------------------------------------------------------------------------------------------------------- the pre-scan

def image_bytes(mode, size=(2, 2), kind="PNG", **save):
    out = io.BytesIO()
    Image.new(mode, size).save(out, format=kind, **save)
    return out.getvalue()


def png16(colour_type, size=(2, 2)):
    """A 16-bit PNG of IHDR colour type `colour_type` (0 grey, 2 RGB, 4 grey-alpha, 6 RGBA), written by hand: Pillow
    writes 16-bit grey only."""
    channels = {0: 1, 2: 3, 4: 2, 6: 4}[colour_type]
    width, height = size
    rows = b"".join(b"\0" + bytes(2 * channels * width) for _ in range(height))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 16, colour_type, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


GLASS = {"extensions": {"KHR_materials_transmission": {"transmissionFactor": 1}}}
WINDOW = {**GLASS, "extras": {"sh3d": {"kind": "glass", "windowGlass": True}}}
UNLIT = {"extensions": {"KHR_materials_unlit": {}}}


def package(tmp_path, *, images=(), materials=(), drawn=None, sun=False, sky=None, point_colour=None, mesh=False):
    """A RawPackage of one quad per material of `drawn` (indices; None: every material, or one plain quad when there is
    none). `images` are encoded files, image and texture i each; `materials` are glTF materials, a "texture" key naming
    one of them. `sky` is a sky picture's bytes, `point_colour` one point light's, `mesh` makes the first quad a light."""
    gltf = fixturegen._Gltf()
    for data in images:
        image = gltf.add("images", {"bufferView": gltf.view(data), "mimeType": "image/png"})
        gltf.add("textures", {"source": image})
    for number, given in enumerate(materials or [{}]):
        material = {k: v for k, v in given.items() if k != "texture"}
        material.setdefault("pbrMetallicRoughness", {})
        if "texture" in given:
            material["pbrMetallicRoughness"] = {"baseColorTexture": {"index": given["texture"]}}
        gltf.add("materials", material)
    quad = [[(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)]]
    nodes = [gltf.part(f"q{i}", quad, i) for i in (range(len(materials or [{}])) if drawn is None else drawn)]
    environment = {"sun": {"enabled": sun}, "sky": {"mode": "physical" if sun else "none"}}
    if sky is not None:
        image = gltf.add("images", {"bufferView": gltf.view(sky), "mimeType": "image/png"})
        environment["sky"] = {"mode": "texture", "texture": {"image": image}}
    gltf.doc["buffers"] = [{"byteLength": len(gltf.data)}]
    lights = {"point": [] if point_colour is None else [{"color": point_colour}], "mesh": [], "area": []}
    if mesh:
        lights["mesh"] = [{"node": nodes[0], "material": 0, "color": [1, 1, 1]}]
    render = {"gltf": {"rootNode": 0}, "environment": environment, "lights": lights}
    return RawPackage(render, fixturegen.pack_glb(gltf.doc, bytes(gltf.data)), tmp_path)


def test_the_prescan_counts_each_image_mode(tmp_path):
    images = [image_bytes("L", (1, 1)), image_bytes("LA", (2, 1)), image_bytes("RGB", (3, 1)),
              image_bytes("RGBA", (4, 1)), image_bytes("I;16", (1, 2)), image_bytes("CMYK", (8, 8), "JPEG"),
              image_bytes("1", (2, 2))]  # a mode the table does not hold
    raw = package(tmp_path, images=images, materials=[{"texture": i} for i in range(len(images))])
    scan = vram_check.scan_package(raw, denoise=False, bytes_per_texel=TABLE)
    assert [(t.index, t.width, t.height, t.bytes_per_texel) for t in scan.textures] == [
        (0, 1, 1, 1), (1, 2, 1, 2), (2, 3, 1, 3), (3, 4, 1, 4), (4, 1, 2, 4), (5, 8, 8, 3), (6, 2, 2, 4)]


def test_the_prescan_counts_16_bit_and_trns_pngs_by_channel(tmp_path):
    """Rulings R14 and R15: Pillow opens these as narrower modes than LuxCore holds."""
    images = [png16(0), png16(2), png16(4), png16(6),
              image_bytes("RGB", transparency=(0, 0, 0)), image_bytes("L", transparency=0),
              image_bytes("P", transparency=0), image_bytes("P"), png16(2)]
    materials = [{"texture": i} for i in range(len(images) - 1)] + [{"texture": 8, "alphaMode": "BLEND"}]
    scan = vram_check.scan_package(package(tmp_path, images=images, materials=materials), False, TABLE)
    assert [t.bytes_per_texel for t in scan.textures] == [4, 12, 8, 16, 4, 4, 4, 3, 13]  # the last: + its alpha plane


def test_a_16_bit_sky_picture_counts_by_channel(tmp_path):
    scan = vram_check.scan_package(package(tmp_path, sun=True, sky=png16(2, (16, 8))), False, TABLE)
    assert scan.sky_bytes == 16 * 8 * 12


def test_the_prescan_counts_a_named_texture_once_and_its_alpha_plane(tmp_path):
    images = [image_bytes("RGB"), image_bytes("RGBA"), image_bytes("RGB"), image_bytes("RGBA")]
    materials = [{"texture": 0}, {"texture": 0}, {"texture": 1, "alphaMode": "BLEND"}, {"texture": 1},
                 {"texture": 3, "alphaMode": "MASK"}]  # texture 2 is named by no material
    scan = vram_check.scan_package(package(tmp_path, images=images, materials=materials, drawn=[0]), False, TABLE)
    assert [(t.index, t.bytes_per_texel) for t in scan.textures] == [(0, 3), (1, 5), (3, 5)]


def test_the_prescan_counts_the_triangles_of_every_drawn_node(tmp_path):
    raw = package(tmp_path, drawn=[0, 0, 0])
    assert vram_check.scan_package(raw, denoise=False, bytes_per_texel=TABLE).triangles == 6


@pytest.mark.parametrize("fixture, expected", [
    (dict(), {"plain"}),
    (dict(materials=[UNLIT]), {"plain", "unlit"}),
    (dict(materials=[{**UNLIT, "extras": None}]), {"plain", "unlit"}),  # the loader takes any JSON there
    (dict(materials=[{**UNLIT, "extras": {"sh3d": "x"}}]), {"plain", "unlit"}),
    (dict(materials=[GLASS]), {"plain", "glass"}),
    (dict(materials=[WINDOW]), {"plain", "glass"}),
    (dict(sun=True, sky=image_bytes("RGB")), {"plain", "sky"}),
    (dict(sun=False, sky=image_bytes("RGB")), {"plain"}),  # a night sky picture has no sky layers
    (dict(sun=True, sky=b"broken"), {"plain"}),
    (dict(sun=True, sky=image_bytes("RGB"), point_colour=[1, 1, 1]), {"plain", "sky", "behindGlass"}),
    (dict(sun=True, sky=image_bytes("RGB"), point_colour=[0, 0, 0]), {"plain", "sky"}),  # the lamp is off
    (dict(sun=True, point_colour=[1, 1, 1]), {"plain"}),
    # what the renderer does not draw as unlit or glass
    (dict(materials=[UNLIT], mesh=True), {"plain"}),
    (dict(materials=[GLASS, UNLIT], drawn=[]), {"plain"}),
    (dict(materials=[{**GLASS, "extras": {"sh3d": {"kind": "mirror"}}}]), {"plain"}),
    (dict(images=[b"broken"], materials=[{**GLASS, "texture": 0}]), {"plain", "glass"}),
    # a textured glass or unlit material is counted too (P3-3 final review, M2): the build draws it untextured, so with
    # its output, when its image does not decode in full, which a header alone cannot tell; so the scan errs toward
    # counting (an output too many, never one too few). SH3D's exporter textures neither.
    (dict(images=[image_bytes("RGB")], materials=[{**GLASS, "texture": 0}, {**UNLIT, "texture": 0}]),
     {"plain", "glass", "unlit"}),
])
def test_the_prescan_reads_every_output_a_job_can_read(tmp_path, fixture, expected):
    raw = package(tmp_path, **fixture)
    assert vram_check.scan_package(raw, denoise=False, bytes_per_texel=TABLE).outputs == expected
    assert vram_check.scan_package(raw, denoise=True, bytes_per_texel=TABLE).outputs == expected | {"denoise"}


def truncated_png(size=(4, 4)):
    """A PNG whose header reads (Pillow opens it: width, height, mode) and whose pixels do not decode (its IDAT is cut)."""
    whole = image_bytes("RGB", size)
    start = whole.index(b"IDAT") - 4
    length = struct.unpack(">I", whole[start:start + 4])[0]
    data = whole[start + 8:start + 8 + length][:length // 2]
    chunk = struct.pack(">I", len(data)) + b"IDAT" + data + struct.pack(">I", zlib.crc32(b"IDAT" + data))
    return whole[:start] + chunk + whole[start + 12 + length:]


def test_M2_a_texture_whose_header_reads_and_whose_pixels_do_not_decode_counts_the_build_s_outputs(tmp_path):
    """P3-3 final review, M2: the build draws a material as textured only when its image decodes in full
    (`materials.decode_image`), so a glass or unlit material whose texture's header reads and whose pixels do not is
    drawn as glass or unlit, with that output; the scan, which reads headers only, must count the output then too, so
    the check's figure is never below what the build allocates."""
    data = truncated_png()
    with Image.open(io.BytesIO(data)) as opened:
        assert opened.size == (4, 4)  # the header reads ...
    assert materials.decode_image(data) is None  # ... and the build cannot use the image
    raw = package(tmp_path, images=[data], materials=[{**GLASS, "texture": 0}, {**UNLIT, "texture": 0}])
    built = {"glass" if materials.drawn_as_glass(GLASS, textured=False) else None, "unlit"}  # what the build draws
    assert built <= vram_check.scan_package(raw, denoise=False, bytes_per_texel=TABLE).outputs


def test_an_unreadable_texture_is_left_out(tmp_path):
    raw = package(tmp_path, images=[b"broken", image_bytes("RGB")], materials=[{"texture": 0}, {"texture": 1}])
    assert [t.index for t in vram_check.scan_package(raw, denoise=False, bytes_per_texel=TABLE).textures] == [1]


def test_the_sky_picture_is_never_in_the_plan_even_when_a_material_shares_its_image(tmp_path):
    raw = package(tmp_path, images=[image_bytes("RGB", (16, 8))], materials=[{"texture": 0}])
    raw.render["environment"]["sky"] = {"mode": "texture", "texture": {"image": 0}}
    scan = vram_check.scan_package(raw, denoise=False, bytes_per_texel=TABLE)
    assert scan.sky_bytes == 16 * 8 * 3
    assert [t.index for t in scan.textures] == [0]  # the material's copy only
    alone = package(tmp_path, sky=image_bytes("RGB", (16, 8)))
    scan = vram_check.scan_package(alone, denoise=False, bytes_per_texel=TABLE)
    assert (scan.textures, scan.sky_bytes) == ((), 16 * 8 * 3)


def test_the_prescan_reads_a_contract_package(tmp_path):
    raw = read_package(fixturegen.make_package(tmp_path, texture=b"png"))
    scan = vram_check.scan_package(raw, denoise=True, bytes_per_texel=TABLE)
    assert scan.outputs == {"plain", "denoise", "glass"}
    assert scan.triangles == fixturegen.TRIANGLES
    assert [(t.width, t.height, t.bytes_per_texel) for t in scan.textures] == [(2, 2, 3)]
    assert scan.sky_bytes == 0
