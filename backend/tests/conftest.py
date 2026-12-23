from __future__ import annotations

import os
from pathlib import Path

import pytest

from framepilot.core.settings import Preferences, save_preferences
from framepilot.storage.db import close_db, reset_db_for_tests


@pytest.fixture(autouse=True)
def isolated_data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("FRAMEPILOT_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("FRAMEPILOT_FAKE", "1")
    close_db()
    reset_db_for_tests(tmp_path / "data" / "framepilot.db")
    save_preferences(Preferences(screenshot_delay_ms=0))
    yield
    close_db()
