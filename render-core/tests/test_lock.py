# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""BL-033 (UC-23): one lock with hashes for both platforms, from the same pins as pyproject.toml."""
import importlib.metadata
import re
import tomllib
from pathlib import Path

RENDER_CORE = Path(__file__).resolve().parents[1]

REGEN_COMMAND = ("uv pip compile --universal --generate-hashes --python-version 3.13 "
                 "render-core/requirements.txt -o render-core/requirements.lock")


def normalise(name: str) -> str:
    """PEP 503."""
    return re.sub(r"[-_.]+", "-", name).lower()


def exact(requirement: str) -> tuple[str, str]:
    name, separator, version = requirement.partition("==")
    assert separator, f"not an exact pin: {requirement}"
    return normalise(name.strip()), version.strip()


def pins(path: Path) -> dict[str, str]:
    lines = (line.partition("#")[0].strip() for line in path.read_text(encoding="utf-8").splitlines())
    return dict(exact(line) for line in lines if line)


def pins_from_pyproject(path: Path) -> dict[str, str]:
    project = tomllib.loads(path.read_text(encoding="utf-8"))["project"]
    return dict(exact(requirement) for requirement in project["dependencies"])


def locked(path: Path) -> dict[str, tuple[str, list[str], str | None]]:
    """{normalised name: (version, [sha256...], marker or None)} of a `uv pip compile --generate-hashes` file."""
    text = path.read_text(encoding="utf-8").replace("\\\n", " ")     # a requirement's hashes are continuation lines
    entries = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        hashes = re.findall(r"--hash=sha256:([0-9a-f]{64})", line)
        requirement, _, marker = line.split("--hash=")[0].partition(";")
        name, version = exact(requirement.strip())
        assert name not in entries, f"{name} is locked twice: these helpers hold one version for each name"
        entries[name] = (version, hashes, marker.strip() or None)
    return entries


def windows_only(marker: str | None) -> bool:
    """True when the marker restricts the entry to Windows."""
    return marker is not None and re.search(
        r"""(sys_platform\s*==\s*['"]win32['"]|platform_system\s*==\s*['"]Windows['"])""", marker) is not None


def test_UC_23_the_pins_are_pyprojects_dependencies():
    expected = {"pyluxcore": "2.10.1", "numpy": "2.5.5", "pillow": "13.0.0", "jsonschema": "4.26.0"}
    assert pins(RENDER_CORE / "requirements.txt") == pins_from_pyproject(RENDER_CORE / "pyproject.toml") == expected


def test_UC_23_the_lock_holds_every_pin_at_its_version_with_hashes():
    lock = locked(RENDER_CORE / "requirements.lock")
    for name, version in pins(RENDER_CORE / "requirements.txt").items():
        assert lock[name][0] == version
    assert all(entry[1] for entry in lock.values())
    assert {"rpds-py", "referencing", "attrs", "jsonschema-specifications", "nvidia-cuda-nvrtc-cu12"} <= lock.keys()


def test_UC_23_the_lock_names_its_regeneration_command():
    assert REGEN_COMMAND in (RENDER_CORE / "requirements.lock").read_text(encoding="utf-8")


def test_UC_23_the_test_venv_runs_the_locked_versions():
    for name, (version, _, marker) in locked(RENDER_CORE / "requirements.lock").items():
        if not windows_only(marker):
            assert importlib.metadata.version(name) == version, name
