"""Explicit A4 fixture for runtime smokes that exercise the service path."""
from __future__ import annotations

import json
import urllib.parse
from http.server import BaseHTTPRequestHandler


class A4NotReadyFixture(BaseHTTPRequestHandler):
    """Provide A4 identity/version while keeping asset execution explicitly not ready."""

    def do_GET(self):
        path = urllib.parse.urlsplit(self.path)
        prefix = "/api/a4/assets/"
        suffix = "/context"
        if not path.path.startswith(prefix) or not path.path.endswith(suffix):
            self.send_error(404)
            return
        asset_id = urllib.parse.unquote(path.path[len(prefix) : -len(suffix)])
        level = urllib.parse.parse_qs(path.query).get("level", ["STANDARD"])[0]
        body = json.dumps(
            {
                "level": level,
                "asset": {
                    "asset_id": asset_id,
                    "kind": "B2_METRIC",
                    "name": "runtime smoke metric",
                    "status": "EFFECTIVE",
                    "version": {
                        "package_version": "v1",
                        "activation_revision": 1,
                    },
                },
                "professional": {
                    "object_id": "metric-shortage-qty",
                    "definition": "runtime smoke fixture",
                    "definition_digest": "a" * 64,
                },
            }
        ).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        return
