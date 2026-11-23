#!/usr/bin/env python3
"""本地 F/G ↔ fg_api 联调烟测：起 cognara-dev + uvicorn，打一组 internal 探针。

依赖：
  - 仓库内 `backend/platform` 可 `go build` cognara-dev
  - ontoexec 已 `pip install -r requirements.txt`

用法（仓库根目录）：
  python3 ontoexec/scripts/fg_de_smoke.py

环境变量（可选）：
  FG_PORT=8080          F/G 监听端口
  DE_PORT=8033          D/E fg_api 端口
  DE_FG_DOWNSTREAM=rules|integrated
  FG_DE_SMOKE_INTEGRATED=1   run smoke with DE_FG_DOWNSTREAM=integrated
"""
from __future__ import annotations

import json
import os
import secrets
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
ONTOEXEC = ROOT / "ontoexec"
PLATFORM = ROOT / "backend" / "platform"
DEVDATA = PLATFORM / ".devdata"
BINARY = DEVDATA / "cognara-dev"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main() -> int:
    token = secrets.token_hex(16)
    fg_port = int(os.getenv("FG_PORT", "8080"))
    de_port = int(os.getenv("DE_PORT", "8033"))
    env = os.environ.copy()
    env["COGNARA_SERVICE_TOKEN"] = token
    env["DE_FG_URL"] = f"http://127.0.0.1:{fg_port}"
    if os.getenv("FG_DE_SMOKE_INTEGRATED") == "1":
        env["DE_FG_DOWNSTREAM"] = "integrated"
    else:
        env.setdefault("DE_FG_DOWNSTREAM", "rules")
    env["DE_DATA_DIR"] = str(ONTOEXEC / ".fg_smoke_data")

    DEVDATA.mkdir(parents=True, exist_ok=True)
    if not BINARY.exists():
        print("Building cognara-dev … (runs `make bootstrap` once if vendor tree is missing)")
        if not (PLATFORM / "third_party" / "anydoc-go" / "go.mod").exists():
            subprocess.run(["make", "bootstrap"], cwd=ROOT, check=True)
        subprocess.run(
            ["go", "build", "-tags=nomsgpack", "-o", str(BINARY), "./cmd/cognara-dev"],
            cwd=PLATFORM,
            check=True,
        )

    fg = subprocess.Popen(
        [
            str(BINARY),
            "--demo",
            f"--port={fg_port}",
            f"--cognitive-url=http://127.0.0.1:{de_port}",
        ],
        cwd=PLATFORM,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    de = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.fg_api:app",
            "--host",
            "127.0.0.1",
            f"--port={de_port}",
        ],
        cwd=ONTOEXEC,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    procs = [fg, de]

    def _stop(*_):
        for p in procs:
            if p.poll() is None:
                p.send_signal(signal.SIGTERM)
        for p in procs:
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                p.kill()

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)

    try:
        for _ in range(60):
            if fg.poll() is not None or de.poll() is not None:
                print("process exited early", fg.stdout.read() if fg.stdout else "", de.stdout.read() if de.stdout else "")
                return 1
            try:
                h1 = httpx.get(f"http://127.0.0.1:{fg_port}/health", timeout=1)
                h2 = httpx.get(f"http://127.0.0.1:{de_port}/healthz", timeout=1)
                if h1.status_code == 200 and h2.status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            time.sleep(0.25)
        else:
            print("health check timeout")
            return 1

        print("F/G health:", httpx.get(f"http://127.0.0.1:{fg_port}/health").json())
        print("D/E health:", httpx.get(f"http://127.0.0.1:{de_port}/healthz").json())

        # Unsigned call must fail closed on D/E
        r = httpx.post(f"http://127.0.0.1:{de_port}/internal/v1/assets/discover", json={})
        print("unsigned assets/discover status:", r.status_code)
        if r.status_code < 400:
            print("expected denial for unsigned request")
            return 1

        downstream = env.get("DE_FG_DOWNSTREAM", "rules")
        print(f"Smoke OK — F/G and fg_api are up (downstream={downstream}); unsigned probes denied.")
        print("For full delegation flow, exercise via cognara UI or release-check with demo identity.")
        return 0
    finally:
        _stop()


if __name__ == "__main__":
    raise SystemExit(main())