"""Regression tests for platform SQLite directory creation during init."""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

ONTOEXEC = Path(__file__).resolve().parents[1]
if str(ONTOEXEC) not in sys.path:
    sys.path.insert(0, str(ONTOEXEC))


def test_store_init_creates_missing_data_dir(tmp_path, monkeypatch):
    missing_dir = tmp_path / "nested" / "fresh_de_data"
    monkeypatch.setenv("DE_DATA_DIR", str(missing_dir))

    import app.config as config
    import app.store as store

    importlib.reload(config)
    importlib.reload(store)

    assert store.database_status() == "UNAVAILABLE"
    assert not missing_dir.exists()

    store.init()

    assert (missing_dir / "platform.db").is_file()
    assert store.database_status() == "AVAILABLE"
