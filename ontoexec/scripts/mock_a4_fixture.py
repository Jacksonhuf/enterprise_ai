#!/usr/bin/env python3
"""Minimal BE-09-shaped A4 HTTP fixture for F/G local/CI smoke.

Does not require cognitive_platform MySQL or trusted a4_request wiring.

  python3 ontoexec/scripts/mock_a4_fixture.py --port 8050
"""
from __future__ import annotations

import argparse
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any
from urllib.parse import urlparse


FIXTURE_ITEMS: list[dict[str, Any]] = [
    {
        "asset_id": "smoke-abc-asset",
        "kind": "B1_MODEL",
        "name": "烟测ABC资产",
        "status": "EFFECTIVE",
        "domains": ["supply"],
        "lifecycle_revision": 1,
    },
    {
        "asset_id": "smoke-abc-metric",
        "kind": "METRIC",
        "name": "烟测ABC指标",
        "status": "EFFECTIVE",
        "domains": ["supply"],
        "lifecycle_revision": 2,
    },
    {
        "asset_id": "inventory-policy",
        "kind": "B3_METHOD",
        "name": "渠道库存管理制度",
        "status": "EFFECTIVE",
        "domains": ["supply"],
        "lifecycle_revision": 1,
    },
    {
        "asset_id": "chip-gap-metric",
        "kind": "B2_METRIC",
        "name": "物料原始缺口",
        "status": "EFFECTIVE",
        "domains": ["supply"],
        "lifecycle_revision": 1,
    },
]


class MockA4Handler(BaseHTTPRequestHandler):
    def log_message(self, *_args) -> None:
        return

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path == "/api/a4/assets":
            body = {"items": FIXTURE_ITEMS, "next_after": None}
        elif path.startswith("/api/a4/assets/") and path.endswith("/context"):
            asset_id = path[len("/api/a4/assets/") : -len("/context")]
            item = next((row for row in FIXTURE_ITEMS if row["asset_id"] == asset_id), None)
            if item is None:
                self._json({"error": {"code": "NOT_FOUND"}}, 404)
                return
            body = {
                "level": "EXECUTION_CONTEXT",
                "asset": {
                    "asset_id": asset_id,
                    "kind": item["kind"],
                    "name": item["name"],
                    "status": item["status"],
                    "lifecycle_revision": item["lifecycle_revision"],
                    "version": {"package_version": f"r{item['lifecycle_revision']}"},
                },
                "execution": {
                    "status": "COMPATIBLE" if asset_id.endswith("metric") else "NOT_READY",
                    "references": (
                        [{"dependency": "be08.query", "evidence_id": "ev-smoke-abc"}]
                        if asset_id.endswith("metric")
                        else None
                    ),
                },
            }
        elif path in ("/health", "/healthz"):
            body = {"status": "UP", "fixture": "mock-a4"}
        else:
            self._json({"error": {"code": "NOT_FOUND"}}, 404)
            return
        self._json(body, 200)

    def _json(self, body: dict[str, Any], status: int) -> None:
        raw = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)


def serve(host: str = "127.0.0.1", port: int = 8050) -> HTTPServer:
    server = HTTPServer((host, port), MockA4Handler)
    return server


def serve_in_thread(host: str = "127.0.0.1", port: int = 0) -> tuple[HTTPServer, int, threading.Thread]:
    server = HTTPServer((host, port), MockA4Handler)
    bound = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, bound, thread


def main() -> int:
    parser = argparse.ArgumentParser(description="Mock BE-09 A4 fixture for F/G")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8050)
    args = parser.parse_args()
    server = serve(args.host, args.port)
    print(f"mock A4 listening on http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
