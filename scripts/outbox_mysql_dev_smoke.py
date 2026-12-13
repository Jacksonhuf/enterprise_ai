#!/usr/bin/env python3
"""v1.126: cognara-dev on MySQL schema9 — chat turn → outbox pending → worker → /ready pending=0.

Requires:
  COGNARA_MYSQL_DSN (upgraded via cognara-prepare-schema9 or CI migrations)
  COGNARA_SERVICE_TOKEN (optional; generated if unset for mock cognitive)

Usage (repo root):
  python3 scripts/outbox_mysql_dev_smoke.py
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
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLATFORM = ROOT / "backend" / "platform"
DEVDATA = PLATFORM / ".devdata"
BINARY = Path(os.environ.get("COGNARA_RUNTIME_BINARY", str(DEVDATA / "cognara-dev")))
PREPARE = Path(os.environ.get("COGNARA_PREPARE_SCHEMA9_BINARY", str(DEVDATA / "cognara-prepare-schema9")))


class A4NotReadyFixture(BaseHTTPRequestHandler):
    """Provide A4 identity/version while keeping asset execution explicitly not ready."""

    def do_GET(self):
        path = urllib.parse.urlsplit(self.path)
        prefix = "/api/a4/assets/"
        suffix = "/context"
        if not path.path.startswith(prefix) or not path.path.endswith(suffix):
            self.send_error(404)
            return
        asset_id = urllib.parse.unquote(
            path.path[len(prefix) : -len(suffix)]
        )
        level = urllib.parse.parse_qs(path.query).get("level", ["STANDARD"])[0]
        body = json.dumps(
            {
                "level": level,
                "asset": {
                    "asset_id": asset_id,
                    "kind": "B2_METRIC",
                    "name": "outbox smoke metric",
                    "status": "EFFECTIVE",
                    "version": {
                        "package_version": "v1",
                        "activation_revision": 1,
                    },
                },
                "professional": {
                    "object_id": "metric-shortage-qty",
                    "definition": "outbox smoke fixture",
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


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def http_json(base: str, path: str, body: dict | None = None, bearer: str = "demo-user") -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        base + path,
        data=data,
        method="POST" if body is not None else "GET",
        headers={"Authorization": f"Bearer {bearer}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read())


def main() -> int:
    if not os.environ.get("COGNARA_MYSQL_DSN"):
        print("COGNARA_MYSQL_DSN required", file=sys.stderr)
        return 2
    DEVDATA.mkdir(parents=True, exist_ok=True)
    if not BINARY.exists():
        subprocess.run(
            ["go", "build", "-tags=nomsgpack", "-o", str(BINARY), "./cmd/cognara-dev"],
            cwd=PLATFORM,
            check=True,
        )
    if not PREPARE.exists():
        subprocess.run(
            ["go", "build", "-tags=nomsgpack", "-o", str(PREPARE), "./cmd/cognara-prepare-schema9"],
            cwd=PLATFORM,
            check=True,
        )
    # Shared CI DSN retains PENDING rows from prior -race MySQL package tests;
    # /ready counts the whole cognara_fg_outbox table, so clear before this smoke.
    subprocess.run(
        [str(PREPARE), "--demo", "--clear-pending-outbox"],
        check=True,
        env=os.environ,
    )

    token = os.environ.get("COGNARA_SERVICE_TOKEN") or secrets.token_hex(16)
    a4 = ThreadingHTTPServer(("127.0.0.1", 0), A4NotReadyFixture)
    a4_thread = threading.Thread(target=a4.serve_forever, daemon=True)
    a4_thread.start()
    a4_url = f"http://127.0.0.1:{a4.server_port}"
    peer_port = free_port()
    peer_mock_port = free_port()
    fg_port = free_port()
    fg_mock_port = free_port()
    peer_env = os.environ.copy()
    peer_env["COGNARA_SERVICE_TOKEN"] = token
    peer_data = DEVDATA / f"outbox-smoke-peer-{os.getpid()}.json"
    if peer_data.exists():
        peer_data.unlink()
    peer = subprocess.Popen(
        [
            str(BINARY),
            "--demo",
            "--validation-only-model",
            f"--port={peer_port}",
            f"--mock-port={peer_mock_port}",
            "--data",
            str(peer_data),
        ],
        cwd=PLATFORM,
        env=peer_env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    fg_env = peer_env.copy()
    fg_env.update(
        {
            "COGNARA_PLATFORM_URL": f"http://127.0.0.1:{peer_port}",
            "COGNARA_PEER_DELIVERY_URL": f"http://127.0.0.1:{peer_port}",
            "COGNARA_OUTBOX_FLUSH_INTERVAL_SEC": "1",
            "ABC_BASE_URL": a4_url,
        }
    )
    fg = subprocess.Popen(
        [
            str(BINARY),
            "--demo",
            "--validation-only-model",
            "--storage",
            "mysql",
            f"--port={fg_port}",
            f"--mock-port={fg_mock_port}",
        ],
        cwd=PLATFORM,
        env=fg_env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    procs = [peer, fg]
    base = f"http://127.0.0.1:{fg_port}"
    peer_base = f"http://127.0.0.1:{peer_port}"

    def stop(*_):
        for p in procs:
            p.send_signal(signal.SIGTERM)
        for p in procs:
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                p.kill()

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)

    try:
        deadline = time.monotonic() + 30
        readiness: dict[str, str] = {}
        while time.monotonic() < deadline:
            if fg.poll() is not None or peer.poll() is not None:
                fg_out = fg.stdout.read() if fg.stdout and fg.poll() is not None else ""
                peer_out = peer.stdout.read() if peer.stdout and peer.poll() is not None else ""
                raise RuntimeError(
                    f"cognara-dev exited early (fg={fg.poll()}, peer={peer.poll()})\n"
                    f"fg output:\n{fg_out}\npeer output:\n{peer_out}"
                )
            for name, address in (("producer", base), ("peer", peer_base)):
                try:
                    readiness[name] = str(
                        http_json(address, "/ready", bearer="demo-admin").get(
                            "status", "UNKNOWN"
                        )
                    )
                except (
                    urllib.error.URLError,
                    TimeoutError,
                    json.JSONDecodeError,
                ):
                    readiness[name] = "UNREACHABLE"
            if readiness == {"producer": "UP", "peer": "UP"}:
                break
            time.sleep(0.15)
        else:
            raise RuntimeError(f"cognara-dev instances not ready: {readiness}")

        sid = http_json(
            base,
            "/api/v1/cognitive/apps/channel-replenishment/sessions",
            {},
        )["session_id"]
        req = urllib.request.Request(
            base + f"/api/v1/agent-chat/{sid}",
            data=json.dumps({"query": "SO1002需求增加到350"}).encode(),
            method="POST",
            headers={"Authorization": "Bearer demo-user", "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=120) as resp:
            body = resp.read().decode()
        if "event: done" not in body:
            raise RuntimeError("chat turn did not complete")

        timeout_sec = int(os.environ.get("COGNARA_OUTBOX_SMOKE_TIMEOUT_SEC", "120"))
        deadline = time.monotonic() + timeout_sec
        last_ready: dict = {}
        while time.monotonic() < deadline:
            last_ready = http_json(base, "/ready", bearer="demo-admin")
            pending = last_ready.get("outbox_pending", 0)
            if isinstance(pending, (int, float)) and pending == 0:
                print("PASS outbox_mysql_dev_smoke: outbox_pending=0 after worker")
                return 0
            time.sleep(0.5)
        raise RuntimeError(f"outbox still pending: {last_ready}")
    finally:
        stop()
        a4.shutdown()
        a4.server_close()
        if peer_data.exists():
            peer_data.unlink()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
