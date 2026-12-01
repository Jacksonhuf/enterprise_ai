#!/usr/bin/env python3
"""F/G abc catalog + live fg_api smoke (mock BE-09 A4 + cognara-dev).

  FG_PORT / DE_PORT — same as fg_de_smoke.py
  Uses ontoexec/scripts/mock_a4_fixture.py (no MySQL / trusted A4 wiring required).
"""
from __future__ import annotations

import os
import secrets
import signal
import subprocess
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
ONTOEXEC = ROOT / "ontoexec"
PLATFORM = ROOT / "backend" / "platform"
DEVDATA = PLATFORM / ".devdata"
BINARY = Path(os.environ.get("COGNARA_RUNTIME_BINARY", str(DEVDATA / "cognara-dev")))

sys.path.insert(0, str(ONTOEXEC / "scripts"))
from mock_a4_fixture import serve_in_thread  # noqa: E402


def main() -> int:
    token = secrets.token_hex(16)
    fg_port = int(os.getenv("FG_PORT", "18082"))
    de_port = int(os.getenv("DE_PORT", "18035"))
    a4, a4_port, _ = serve_in_thread("127.0.0.1", 0)
    env = os.environ.copy()
    env["COGNARA_SERVICE_TOKEN"] = token
    env["DE_FG_URL"] = f"http://127.0.0.1:{fg_port}"
    env["FG_CATALOG_MODE"] = "abc"
    env["ABC_BASE_URL"] = f"http://127.0.0.1:{a4_port}"
    env.setdefault("DE_FG_DOWNSTREAM", "rules")
    env["DE_DATA_DIR"] = str(ONTOEXEC / ".fg_smoke_abc_data")

    subprocess.run(
        [sys.executable, "-m", "app.init_db"],
        cwd=ONTOEXEC,
        env=env,
        check=True,
    )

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
        [sys.executable, "-m", "uvicorn", "app.compat_api:app", "--host", "127.0.0.1", f"--port={de_port}"],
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
            if fg.poll() is not None or de.poll() is not None:
                print("process exited early")
                return 1
            try:
                if (
                    httpx.get(f"http://127.0.0.1:{fg_port}/health", timeout=1).status_code == 200
                    and httpx.get(f"http://127.0.0.1:{de_port}/healthz", timeout=1).status_code == 200
                ):
                    break
            except httpx.HTTPError:
                pass
            time.sleep(0.25)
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
        if assets.get("catalog_source") != "ABC_A4" or len(assets.get("items") or []) < 1:
            print("ABC discover failed", assets)
            return 1

        metric = next((row for row in assets["items"] if row["asset_id"] == "smoke-abc-metric"), None)
        target = metric or assets["items"][0]
        ctx = httpx.get(
            f"http://127.0.0.1:{fg_port}/api/v1/cognitive/selectors/assets/{target['asset_id']}/context",
            params={"level": "EXECUTION_CONTEXT"},
            headers=h,
            timeout=10,
        ).json()
        readiness = ctx.get("execution_readiness")
        if readiness not in ("READY", "NOT_READY"):
            print("context mapping failed", ctx)
            return 1
        if target["asset_id"] == "smoke-abc-metric" and readiness != "READY":
            print("expected READY for smoke-abc-metric", ctx)
            return 1

        svcs = httpx.get(
            f"http://127.0.0.1:{fg_port}/api/v1/cognitive/selectors/services?query=补货&limit=1",
            headers=h,
            timeout=10,
        )
        if svcs.status_code != 200 or not svcs.json().get("items"):
            print("D/E services discover failed", svcs.status_code, svcs.text)
            return 1

        print(
            "ABC_A4 + D/E smoke OK",
            {
                "catalog_count": len(assets["items"]),
                "context_asset": target["asset_id"],
                "execution_readiness": readiness,
                "services": len(svcs.json()["items"]),
            },
        )
        return 0
    finally:
        _stop()


if __name__ == "__main__":
    raise SystemExit(main())
