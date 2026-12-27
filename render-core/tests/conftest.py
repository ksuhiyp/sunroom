# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""A GPU job and `prewarm` write the driver record (sunroom_render.driver_record) where SUNROOM_KERNEL_CACHE says: every
test gets a folder of its own, so no test writes into the user's. It changes nothing else on Linux (kernel_cache)."""
import pytest

from sunroom_render import kernel_cache


@pytest.fixture(autouse=True, scope="session")
def _session_driver_record(tmp_path_factory):
    """For what runs before a test's own folder is set: session and module fixtures."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv(kernel_cache.ENV, str(tmp_path_factory.mktemp("driver-record")))
        yield


@pytest.fixture(autouse=True)
def _driver_record(monkeypatch, tmp_path_factory):
    monkeypatch.setenv(kernel_cache.ENV, str(tmp_path_factory.mktemp("driver-record")))
