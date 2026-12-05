"""Run the async suite against a fake developer directory and prove it is untouched."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys

import pytest


@pytest.mark.parametrize("existing_cache", [False, True])
def test_async_suite_preserves_developer_cache(tmp_path, existing_cache):
    developer_data = tmp_path / "developer-data"
    developer_data.mkdir()
    cache = developer_data / "fg_idempotency.json"
    # Include formatting in the assertion: even a rewrite of equivalent JSON is a mutation.
    sentinel = b'{\n  "developer-entry": {"result": "preserve-me"}\n}\n'
    if existing_cache:
        cache.write_bytes(sentinel)
    root = Path(__file__).resolve().parents[1]
    env = {
        **os.environ,
        "DE_DATA_DIR": str(developer_data),
        "DE_SKIP_TEST_BOOTSTRAP": "1",
    }
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", str(root / "tests/test_fg_async_task_security.py")],
        cwd=root.parent, env=env, capture_output=True, text=True, timeout=30, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    if existing_cache:
        assert cache.read_bytes() == sentinel, "async tests modified the developer execution cache"
        assert set(developer_data.iterdir()) == {cache}
    else:
        assert not list(developer_data.iterdir()), "async tests created files in the developer data directory"
