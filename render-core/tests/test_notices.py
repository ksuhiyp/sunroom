# SPDX-License-Identifier: Apache-2.0
# Copyright (C) 2026 Suhayb.
"""tools/notices.py (UC-23, BL-237, design P3-6 section 5.3): the renderer zips' THIRD-PARTY-NOTICES.txt names every
wheel, every native library and every library compiled into pyluxcore, carries the Terms for NVRTC verbatim, and an
unknown library or a wheel without a licence fails the build. Small fake renderer trees under tmp_path."""
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
import build_zips  # noqa: E402
import notices  # noqa: E402

REPO_NOTICES = Path(__file__).resolve().parents[1] / "notices"
DIST = Path(__file__).resolve().parents[1] / "dist"
SITE = {"windows-x64": "python/Lib/site-packages", "linux-x86_64": "python/lib/python3.13/site-packages"}
TERMS = b"Terms for NVRTC\n\nUse NVRTC only as part of this renderer.\n- \"as is\".\n"


def put(root: Path, name: str, data: bytes = b"x") -> Path:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def wheel(site: Path, name: str, version: str, licence_files: dict, header: str = "") -> None:
    info = f"{name}-{version}.dist-info"
    put(site, f"{info}/METADATA", f"Metadata-Version: 2.4\nName: {name}\nVersion: {version}\n{header}\nbody\n".encode())
    put(site, f"{info}/RECORD", b"")
    for path, data in licence_files.items():
        put(site, f"{info}/{path}", data)


def make_tree(root: Path, platform: str = "linux-x86_64") -> Path:
    """A renderer folder with three wheels, NVRTC, two bundled libraries and an extension module."""
    renderer = root / "renderer"
    site = renderer / SITE[platform]
    put(renderer, "LICENSE", b"Apache License 2.0\n")
    put(renderer, "python/lib/python3.13/LICENSE.txt" if platform.startswith("linux") else "python/LICENSE.txt",
        b"PSF\n")
    wheel(site, "numpy", "2.5.5", {"licenses/LICENSE.txt": b"numpy licence\n"},
          "License-Expression: BSD-3-Clause AND MIT\nLicense-File: LICENSE.txt")
    wheel(site, "pyluxcore", "2.10.1", {"licenses/COPYING.txt": b"apache\n", "licenses/AUTHORS.txt": b"a\n"},
          "Classifier: License :: OSI Approved :: Apache Software License")
    wheel(site, "nvidia_cuda_nvrtc_cu12", "12.8.93", {"License.txt": b"NVIDIA EULA\n"},
          "License: NVIDIA Proprietary Software")
    if platform.startswith("linux"):
        put(site, "pyluxcore.libs/libtbb-05b63064.so.12.12")
        put(site, "numpy.libs/libscipy_openblas64_-4b78795a.so")
        put(site, "nvidia/cuda_nvrtc/lib/libnvrtc.so.12")
        put(site, "pyluxcore/pyluxcore.cpython-313-x86_64-linux-gnu.so")
        put(site, "pyluxcore.oidn/oidnDenoise", b"\x7fELF\x02\x01rest")
        put(site, "numpy/_core/data.txt", b"not a library")
    else:
        put(site, "pyluxcore.libs/tbb12-7068ce00f0c1630d4624a94b3ebf9508.dll")
        put(site, "numpy.libs/libscipy_openblas64_-4e39871015dc1470c682dc512497ee22.dll")
        put(site, "nvidia/cuda_nvrtc/bin/nvrtc64_120_0.dll")
        put(site, "pyluxcore/pyluxcore.pyd")
        put(site, "pyluxcore.libs/oidnDenoise.exe", b"MZ")
    return renderer


def make_catalogue(root: Path, terms: bytes = TERMS) -> Path:
    folder = root / "notices"
    texts = {"tbb.txt": b"oneTBB Apache licence\n", "lux.txt": b"Boost Software License\n", "pd.txt": b"PSF notes\n",
             "oidn.txt": b"OIDN licence\n", "khronos.txt": b"Khronos Apache\n"}
    for name, data in texts.items():
        put(folder, f"texts/{name}", data)
    put(folder, "nvrtc-terms.txt", terms)

    def text(name: str) -> dict:
        return {"text": name, "sha256": hashlib.sha256(texts[name]).hexdigest(), "source": "https://example.invalid"}

    native = [
        {"pattern": "libtbb*.so*", "project": "oneTBB", "version": "2021.12.0", "licence": "Apache-2.0",
         "url": "https://tbb.example.invalid", **text("tbb.txt")},
        {"pattern": "tbb12.dll", "project": "oneTBB", "version": "2021.12.0", "licence": "Apache-2.0",
         "url": "https://tbb.example.invalid", **text("tbb.txt")},
        {"pattern": "libscipy_openblas64_.*", "project": "OpenBLAS", "version": "numpy's", "licence": "BSD-3-Clause",
         "url": "https://openblas.example.invalid", "file": "numpy-2.5.5.dist-info/licenses/LICENSE.txt"},
        {"pattern": "oidndenoise*", "project": "Open Image Denoise", "version": "2.3.1", "licence": "Apache-2.0",
         "url": "https://oidn.example.invalid", **text("oidn.txt")},
        {"pattern": "*nvrtc*", "project": "NVRTC", "version": "12.8.93", "licence": "LicenseRef-NVIDIA",
         "url": "https://nvidia.example.invalid", "file": "nvidia_cuda_nvrtc_cu12-12.8.93.dist-info/License.txt"},
    ]
    catalogue = {
        "catalogue": 1,
        "renderer": {"licence": "Apache-2.0", "file": "LICENSE",
                     "parts": [{"project": "PBR Neutral", "version": "2024", "licence": "Apache-2.0",
                                "copyright": "Copyright 2024 The Khronos Group Inc.",
                                "url": "https://khronos.example.invalid", **text("khronos.txt")}]},
        "python": [
            {"platform": "linux-x86_64", "project": "Python", "version": "3.13.17", "licence": "PSF-2.0",
             "url": "https://python.example.invalid", "file": "python/lib/python3.13/LICENSE.txt"},
            {"platform": "linux-x86_64", "project": "python-build-standalone notes", "version": "20261021",
             "licence": "PSF-2.0", "url": "https://pbs.example.invalid", **text("pd.txt")},
            {"platform": "windows-x64", "project": "Python", "version": "3.13.17", "licence": "PSF-2.0",
             "url": "https://python.example.invalid", "file": "python/LICENSE.txt"},
        ],
        "native": native,
        "linkedSource": "LuxCore wheels-v2.10.1 and LuxCoreDeps v1.0.0 (the recipe).",
        "linked": [{"project": "Boost", "version": "1.84.0", "licence": "BSL-1.0", "url": "https://boost.example.invalid",
                    "platforms": ["linux-x86_64", "windows-x64"], "evidence": "LuxCoreDeps v1.0.0: boost/1.84.0",
                    **text("lux.txt")},
                   {"project": "GNU libiconv", "version": "1.17", "licence": "LGPL-2.1-or-later",
                    "url": "https://iconv.example.invalid", "platforms": ["linux-x86_64"],
                    "evidence": "strings: libiconv", **text("lux.txt")}],
        "nvrtc": {"licence": "nvidia_cuda_nvrtc_cu12-12.8.93.dist-info/License.txt", "terms": "nvrtc-terms.txt",
                  "termsSha256": hashlib.sha256(terms).hexdigest()},
    }
    path = folder / "catalogue.json"
    path.write_text(json.dumps(catalogue, indent=1), encoding="utf-8")
    return path


@pytest.mark.parametrize("platform", ["linux-x86_64", "windows-x64"])
def test_every_bundled_library_and_wheel_is_in_the_notices(tmp_path, platform):
    renderer = make_tree(tmp_path, platform)
    text = notices.render(renderer, platform, make_catalogue(tmp_path)).decode("utf-8")
    site = SITE[platform]
    for name, version, licence, path in [
            ("numpy", "2.5.5", "BSD-3-Clause AND MIT", "numpy-2.5.5.dist-info/licenses/LICENSE.txt"),
            ("pyluxcore", "2.10.1", "Apache Software License", "pyluxcore-2.10.1.dist-info/licenses/COPYING.txt"),
            ("nvidia_cuda_nvrtc_cu12", "12.8.93", "NVIDIA Proprietary Software",
             "nvidia_cuda_nvrtc_cu12-12.8.93.dist-info/License.txt")]:
        assert f"{name} {version}" in text
        assert licence in text
        assert f"{site}/{path}" in text
    for library in notices.native_libraries(renderer, platform):
        assert library in text
    assert "oneTBB" in text and "Apache-2.0" in text and "oneTBB Apache licence" in text
    assert "OpenBLAS" in text and "Open Image Denoise" in text and "OIDN licence" in text
    assert "Boost" in text and "BSL-1.0" in text and "LuxCoreDeps v1.0.0: boost/1.84.0" in text
    assert "Boost Software License" in text and "LuxCore wheels-v2.10.1 and LuxCoreDeps v1.0.0" in text
    assert ("GNU libiconv" in text) == platform.startswith("linux")
    assert ("python-build-standalone notes" in text) == platform.startswith("linux")
    assert "PBR Neutral" in text and "Copyright 2024 The Khronos Group Inc." in text and "Khronos Apache" in text
    # the sections in the design's order
    heads = [text.index(head) for head in ("1. The renderer", "2. Python", "3. Python packages",
                                           "4. Native libraries", "5. Libraries compiled into pyluxcore",
                                           "6. NVIDIA CUDA runtime compiler")]
    assert heads == sorted(heads)


def test_native_libraries_are_the_bundled_files_not_the_extensions(tmp_path):
    linux = make_tree(tmp_path / "l", "linux-x86_64")
    site = SITE["linux-x86_64"]
    assert notices.native_libraries(linux, "linux-x86_64") == [
        f"{site}/numpy.libs/libscipy_openblas64_-4b78795a.so", f"{site}/nvidia/cuda_nvrtc/lib/libnvrtc.so.12",
        f"{site}/pyluxcore.libs/libtbb-05b63064.so.12.12", f"{site}/pyluxcore.oidn/oidnDenoise"]
    windows = make_tree(tmp_path / "w", "windows-x64")
    site = SITE["windows-x64"]
    assert notices.native_libraries(windows, "windows-x64") == [
        f"{site}/numpy.libs/libscipy_openblas64_-4e39871015dc1470c682dc512497ee22.dll",
        f"{site}/nvidia/cuda_nvrtc/bin/nvrtc64_120_0.dll", f"{site}/pyluxcore.libs/oidnDenoise.exe",
        f"{site}/pyluxcore.libs/tbb12-7068ce00f0c1630d4624a94b3ebf9508.dll"]


def test_an_unknown_native_library_fails_the_build(tmp_path):
    renderer = make_tree(tmp_path)
    put(renderer, f"{SITE['linux-x86_64']}/pillow.libs/libnew-0123abcd.so.1.0")
    put(renderer, f"{SITE['linux-x86_64']}/pillow.libs/libother.so")
    with pytest.raises(build_zips.BuildError) as raised:
        notices.render(renderer, "linux-x86_64", make_catalogue(tmp_path))
    assert "pillow.libs/libnew-0123abcd.so.1.0" in str(raised.value)
    assert "pillow.libs/libother.so" in str(raised.value), "every problem at once"


def test_a_wheel_without_a_licence_file_fails_the_build(tmp_path):
    renderer = make_tree(tmp_path)
    wheel(renderer / SITE["linux-x86_64"], "bare", "1.0", {}, "License-Expression: MIT")
    put(renderer, f"{SITE['linux-x86_64']}/pyluxcore.libs/libunknown.so")
    with pytest.raises(build_zips.BuildError) as raised:
        notices.render(renderer, "linux-x86_64", make_catalogue(tmp_path))
    assert "bare 1.0" in str(raised.value) and "libunknown.so" in str(raised.value)


@pytest.mark.parametrize("layout", ["licenses/LICENSE", "LICENSE.txt", "COPYING", "License.txt", "licenses/a/b/LICENSE.md",
                                    "AUTHORS"])
def test_licence_files_are_found_in_any_dist_info_layout(tmp_path, layout):
    renderer = make_tree(tmp_path)
    wheel(renderer / SITE["linux-x86_64"], "odd", "2.0", {layout: b"licence\n", "WHEEL": b"w\n"})
    text = notices.render(renderer, "linux-x86_64", make_catalogue(tmp_path)).decode("utf-8")
    assert f"{SITE['linux-x86_64']}/odd-2.0.dist-info/{layout}" in text
    assert "odd-2.0.dist-info/WHEEL" not in text and "odd-2.0.dist-info/RECORD" not in text


def test_the_nvrtc_section_carries_the_approved_terms_verbatim(tmp_path):
    renderer = make_tree(tmp_path)
    data = notices.render(renderer, "linux-x86_64", make_catalogue(tmp_path))
    assert data.endswith(TERMS), "the terms come last, unchanged"
    section = data[data.index(b"6. NVIDIA CUDA runtime compiler"):]
    assert b"nvidia_cuda_nvrtc_cu12-12.8.93.dist-info/License.txt" in section
    assert b"not under the Apache License 2.0" in section


def test_the_repos_terms_are_the_approved_clause():
    terms = (REPO_NOTICES / "nvrtc-terms.txt").read_bytes()
    assert terms.startswith(b"Terms for NVRTC\n\nThis renderer includes NVIDIA's CUDA runtime compiler (NVRTC), "
                            b"version 12.8, unmodified.")
    assert terms.endswith(b"NVIDIA does not sponsor or endorse this project.\n") and b"\r" not in terms
    catalogue = json.loads((REPO_NOTICES / "catalogue.json").read_text(encoding="utf-8"))
    assert catalogue["nvrtc"]["termsSha256"] == hashlib.sha256(terms).hexdigest()


def test_the_terms_are_the_approved_text():
    """Suhayb approved these bytes (29 Dec 2026). A change needs his OK, and then this hash by hand."""
    terms = (REPO_NOTICES / "nvrtc-terms.txt").read_bytes()
    assert hashlib.sha256(terms).hexdigest() == (
        "547a1695803c9343c76e88c40647a7693498262ff38d201a0e79d863245ce2f8")


@pytest.mark.parametrize("platform", ["linux-x86_64", "windows-x64"])
def test_the_notices_carry_the_source_offer(tmp_path, platform):
    data = notices.render(make_tree(tmp_path, platform), platform, make_catalogue(tmp_path)).decode("utf-8")
    start = data.index("\nSource code offer\n")
    assert data.index("5. Libraries compiled into pyluxcore") < start < data.index("6. NVIDIA CUDA runtime compiler")
    assert data.index("Boost Software License") < start, "after the linked rows and their texts"
    offer = " ".join(data[start:data.index("6. NVIDIA CUDA runtime compiler")].split())
    for part in ("suhaybapps@gmail.com", "three years", "wheels-v2.10.1", "v1.0.0", "JBIG-KIT 1.6", "Blender 4.2.3",
                 "https://github.com/LuxCoreRender/LuxCore/tree/wheels-v2.10.1",
                 "https://github.com/LuxCoreRender/LuxCoreDeps/tree/v1.0.0"):
        assert part in offer, part
    assert ("GNU libiconv 1.17" in offer) == platform.startswith("linux")
    assert ("Lesser" in offer) == platform.startswith("linux")


@pytest.mark.parametrize("what", ["text", "terms", "missing"])
def test_a_catalogue_text_whose_hash_differs_fails(tmp_path, what):
    renderer = make_tree(tmp_path)
    catalogue = make_catalogue(tmp_path)
    if what == "text":
        (catalogue.parent / "texts" / "tbb.txt").write_bytes(b"changed\n")
        name = "tbb.txt"
    elif what == "terms":
        (catalogue.parent / "nvrtc-terms.txt").write_bytes(TERMS + b"more\n")
        name = "nvrtc-terms.txt"
    else:
        (catalogue.parent / "texts" / "lux.txt").unlink()
        name = "lux.txt"
    with pytest.raises(build_zips.BuildError, match=name.replace(".", r"\.")):
        notices.render(renderer, "linux-x86_64", catalogue)


def test_a_licence_file_the_catalogue_names_must_be_in_the_tree(tmp_path):
    renderer = make_tree(tmp_path)
    (renderer / SITE["linux-x86_64"] / "numpy-2.5.5.dist-info" / "licenses" / "LICENSE.txt").unlink()
    (renderer / SITE["linux-x86_64"] / "numpy-2.5.5.dist-info" / "COPYING").write_bytes(b"c\n")
    with pytest.raises(build_zips.BuildError, match="numpy-2.5.5.dist-info/licenses/LICENSE.txt"):
        notices.render(renderer, "linux-x86_64", make_catalogue(tmp_path))


def test_the_notices_are_byte_identical_for_the_same_tree(tmp_path):
    one = notices.render(make_tree(tmp_path / "a"), "linux-x86_64", make_catalogue(tmp_path / "c"))
    two = notices.render(make_tree(tmp_path / "b"), "linux-x86_64", make_catalogue(tmp_path / "c"))
    assert one == two
    assert b"\r" not in one and one.decode("utf-8")
    assert str(tmp_path).encode() not in one, "no build path in the notices"


def test_the_repo_catalogue_is_whole():
    """Every text the catalogue names is in texts/ with its hash, and every file in texts/ is named."""
    catalogue = json.loads((REPO_NOTICES / "catalogue.json").read_text(encoding="utf-8"))
    named = set()
    for entry in notices.catalogue_texts(catalogue):
        data = (REPO_NOTICES / "texts" / entry["text"]).read_bytes()
        assert hashlib.sha256(data).hexdigest() == entry["sha256"], entry["text"]
        assert entry.get("source"), entry["text"]
        named.add(entry["text"])
    assert named == {path.name for path in (REPO_NOTICES / "texts").iterdir()}
    for row in catalogue["native"] + catalogue["linked"]:
        assert row["project"] and row["version"] and row["licence"] and row["url"], row
    assert all(row["evidence"] for row in catalogue["linked"])
    # Apache-2.0 section 4(d): a NOTICE the work ships goes with it (OpenSubdiv's is the only one at the pinned tags)
    opensubdiv = [row for row in catalogue["linked"] if row["project"] == "OpenSubdiv"]
    assert [extra["text"] for extra in opensubdiv[0]["extraTexts"]] == ["opensubdiv-3.6.0-NOTICE.txt"]


def unpack_for_notices(archive: zipfile.ZipFile, folder: Path) -> None:
    """What render() reads of a renderer zip, unpacked under folder: the licences, every .dist-info and the files
    with no suffix (render() reads their first bytes, to tell a program from a data file) in full, and every other
    library as an empty file of its name (render() goes by the name). A few MB where the whole zip is 360 to 560."""
    for member in archive.infolist():
        name = member.filename
        if member.is_dir() or not name.startswith("renderer/"):
            continue
        base = name.rsplit("/", 1)[1]
        if "/site-packages/" not in name:
            if base not in ("LICENSE", "LICENSE.txt", "THIRD-PARTY-NOTICES.txt"):
                continue
            archive.extract(member, folder)
        elif ".dist-info/" in name or "." not in base:
            archive.extract(member, folder)
        elif re.search(r"\.(dll|exe)$", base, re.IGNORECASE) or re.search(r"\.so(\.|$)", base):
            put(folder, name, b"")


def test_UC_23_the_built_zips_are_fully_covered(tmp_path):
    """Each zip in render-core/dist that carries notices (0.15.1 and later; the zips of before Task 6 carry none and
    are left out) holds exactly what render() makes of its own tree today, byte for byte."""
    checked = 0
    for one in sorted(DIST.glob("*/sunroom-renderer-*.zip")):
        platform = "windows-x64" if "windows-x64" in one.name else "linux-x86_64"
        with zipfile.ZipFile(one) as archive:
            if "renderer/THIRD-PARTY-NOTICES.txt" not in archive.namelist():
                continue
            shipped = archive.read("renderer/THIRD-PARTY-NOTICES.txt")
            unpack_for_notices(archive, tmp_path / one.stem)
        made = notices.render(tmp_path / one.stem / "renderer", platform, REPO_NOTICES / "catalogue.json")
        assert made == shipped, f"{one.name}: its THIRD-PARTY-NOTICES.txt is not what the catalogue makes of it"
        checked += 1
    if not checked:
        pytest.skip(f"no zip in {DIST} carries renderer/THIRD-PARTY-NOTICES.txt")
