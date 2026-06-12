from __future__ import annotations

import pytest

from shadowtwin_worker.config import get_settings


@pytest.fixture(autouse=True)
def isolated_data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("SHADOWTWIN_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("SHADOWTWIN_MOCK_LLM", "true")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()

