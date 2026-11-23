"""Offline BE-09-shaped A4 fixture used by F/G abc smoke."""

from __future__ import annotations

import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from mock_a4_fixture import serve_in_thread  # noqa: E402


def test_mock_a4_discover_and_context():
    server, port, _ = serve_in_thread("127.0.0.1", 0)
    try:
        base = f"http://127.0.0.1:{port}"
        discover = httpx.get(f"{base}/api/a4/assets", timeout=5).json()
        assert len(discover["items"]) >= 2
        metric = next(row for row in discover["items"] if row["asset_id"] == "smoke-abc-metric")
        ctx = httpx.get(f"{base}/api/a4/assets/{metric['asset_id']}/context", timeout=5).json()
        assert ctx["execution"]["status"] == "COMPATIBLE"
        assert ctx["execution"]["references"][0]["evidence_id"] == "ev-smoke-abc"
    finally:
        server.shutdown()
