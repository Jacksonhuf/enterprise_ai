#!/usr/bin/env python3
"""F/G abc catalog + live fg_api smoke (mock BE-09 A4 + cognara-dev).

  FG_PORT / DE_PORT — same as fg_de_smoke.py
  A4_PORT — mock A4 listener (auto)
"""
from __future__ import annotations

import json
import os
import secrets
import signal
import socket
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
ONTOEXEC = ROOT / "ontoexec"
PLATFORM = ROOT / "backend" / "platform"
DEVDATA = PLATFORM / ".devdata"
BINARY = Path(os.environ.get("COGNARA_RUNTIME_BINARY", str(DEVDATA / "cognara-dev")))


class MockA4(BaseHTTPRequestHandler):
    def log_message(self, *_):
        return

    def do_GET(self):
        if self.path.startswith("/api/a4/assets") and "/context" not in self.path:
            body = {
                "items": [
                    {
                        "asset_id": "smoke-abc-asset",
                        "kind": "B1_MODEL",
                        "name": "烟测ABC资产",
                        "status": "EFFECTIVE",
                        "lifecycle_revision": 1,
                    }
                ],
                "next_after": None,
            }
        elif self.path.startswith("/api/a4/assets/smoke-abc-asset/context"):
            body = {
                "level": "EXECUTION_CONTEXT",
                "asset": {"asset_id": "smoke-abc-asset"},
                "execution": {"status": "NOT_READY", "references": None},
            }
        else:
            self.send_response(404)
            self.end_headers()
            return
        raw = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main() -> int:
    token = secrets.token_hex(16)
    fg_port = int(os.getenv("FG_PORT", "18082"))
    de_port = int(os.getenv("DE_PORT", "18035"))
    a4_port = _free_port()
    env = os.environ.copy()
    env["COGNARA_SERVICE_TOKEN"] = token
    env["DE_FG_URL"] = f"http://127.0.0.1:{fg_port}"
    env["FG_CATALOG_MODE"] = "abc"
    env["ABC_BASE_URL"] = f"http://127.0.0.1:{a4_port}"
    # cognara-dev reads catalog intent at process start via env + cognitive-url.
    env.setdefault("DE_FG_DOWNSTREAM", "rules")
    env["DE_DATA_DIR"] = str(ONTOEXEC / ".fg_smoke_abc_data")

    a4 = HTTPServer(("127.0.0.1", a4_port), MockA4)
    threading.Thread(target=a4.serve_forever, daemon=True).start()

    DEVDATA.mkdir(parents=True, exist_ok=True)
    if os.environ.get("COGNARA_RUNTIME_BINARY"):
        if not BINARY.exists():
            print(f"missing COGNARA_RUNTIME_BINARY={BINARY}", file=sys.stderr)
            return 1
    else:
        subprocess.run(
            ["go", "build", "-tags=nomsgpack", "-o", str(BINARY), "./cmd/cognara-dev"],
            cwd=PLATFORM,
            check=True,
        )

    fg = subprocess.Popen(
        [str(BINARY), "--demo", f"--port={fg_port}", f"--cognitive-url=http://127.0.0.1:{de_port}"],
        cwd=PLATFORM,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    de = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.fg_api:app", "--host", "127.0.0.1", f"--port={de_port}"],
        cwd=ONTOEXEC,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    procs = [fg, de]

    def _stop(*_):
        for p in procs:
            if p.poll() is None:
                p.kill()
        a4.shutdown()

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)

    try:
        for _ in range(80):
            try:
                if (
                    httpx.get(f"http://127.0.0.1:{fg_port}/health", timeout=1).status_code == 200
                    and httpx.get(f"http://127.0.0.1:{de_port}/healthz", timeout=1).status_code == 200
                ):
                    break
            except httpx.HTTPError:
                pass
        else:
            print("health timeout")
            return 1

        h = {"Authorization": "Bearer demo-engineer"}
        rt = httpx.get(f"http://127.0.0.1:{fg_port}/api/v1/cognitive/runtime-status", headers=h, timeout=10)
        rt.raise_for_status()
        if rt.json().get("catalog_source") != "ABC_A4":
            print("unexpected catalog_source", rt.json())
            return 1

        assets = httpx.get(
            f"http://127.0.0.1:{fg_port}/api/v1/cognitive/selectors/assets",
            headers=h,
            timeout=10,
        ).json()
        if assets.get("catalog_source") != "ABC_A4" or not assets.get("items"):
            print("ABC discover failed", assets)
            return 1

        ctx = httpx.get(
            f"http://127.0.0.1:{fg_port}/api/v1/cognitive/selectors/assets/smoke-abc-asset/context",
            params={"level": "EXECUTION_CONTEXT"},
            headers=h,
            timeout=10,
        ).json()
        if ctx.get("execution_readiness") != "NOT_READY":
            print("context mapping failed", ctx)
            return 1

        svcs = httpx.get(
            f"http://127.0.0.1:{fg_port}/api/v1/cognitive/selectors/services?query=补货&limit=1",
            headers=h,
            timeout=10,
        )
        if svcs.status_code != 200 or not svcs.json().get("items"):
            print("D/E services discover failed", svcs.status_code, svcs.text)
            return 1

        print("ABC_A4 + D/E smoke OK", {"catalog": assets["items"][0]["asset_id"], "services": len(svcs.json()["items"])})
        return 0
    finally:
        _stop()


if __name__ == "__main__":
    raise SystemExit(main())