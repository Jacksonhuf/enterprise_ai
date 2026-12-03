#!/usr/bin/env python3
"""F/G abc catalog + real INT-02 build_abc_providers() A4 router + live D/E fg_api smoke.

Mounts the real modules/ontologymodel FastAPI A4 router backed by OfflineScene
(zero MySQL required), starts cognara-dev with FG_CATALOG_MODE=abc and live
D/E fg_api, and verifies discovery, SUMMARY/STANDARD/EXECUTION_CONTEXT mapping,
unknown-asset fail-closed behavior, and D/E service discovery together.
"""
from __future__ import annotations

import os
import secrets
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import httpx
import uvicorn
from fastapi import FastAPI, Request

ROOT = Path(__file__).resolve().parents[2]
ONTOEXEC = ROOT / "ontoexec"
PLATFORM = ROOT / "backend" / "platform"
DEVDATA = PLATFORM / ".devdata"
BINARY = Path(os.environ.get("COGNARA_RUNTIME_BINARY", str(DEVDATA / "cognara-dev")))
ONTOLOGY_ROOT = ROOT / "modules" / "ontologymodel"
ONTOLOGY_SRC = ONTOLOGY_ROOT / "backend" / "src"

for p in (str(ONTOLOGY_SRC), str(ONTOLOGY_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from backend.tests.fixtures.int02_provider import KEY, OfflineScene  # noqa: E402
from cognitive_platform.domains.a_assets.a4_rest import A4Request, a4_request, router  # noqa: E402


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _start_real_a4_server(port: int) -> tuple[uvicorn.Server, threading.Thread, OfflineScene]:
    scene = OfflineScene()
    providers = scene.build()
    app = FastAPI(title="INT-02 Offline A4 Router")
    app.include_router(router)

    def trusted_request(request: Request) -> A4Request | None:
        evidence = {
            "Bearer demo-engineer": scene.security.first,
            "Bearer demo-admin": scene.security.hidden,
        }.get(request.headers.get("Authorization"))
        return A4Request(providers.a4, evidence) if evidence is not None else None

    app.dependency_overrides[a4_request] = trusted_request

    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    return server, thread, scene


def main() -> int:
    token = secrets.token_hex(16)
    fg_port = int(os.getenv("FG_PORT", str(_free_port())))
    de_port = int(os.getenv("DE_PORT", str(_free_port())))
    a4_port = int(os.getenv("A4_PORT", str(_free_port())))

    a4_server, a4_thread, scene = _start_real_a4_server(a4_port)
    tmp_dir = tempfile.TemporaryDirectory(prefix="fg_smoke_int02_")
    env = os.environ.copy()
    env["COGNARA_SERVICE_TOKEN"] = token
    env["DE_FG_URL"] = f"http://127.0.0.1:{fg_port}"
    env["FG_CATALOG_MODE"] = "abc"
    env["ABC_BASE_URL"] = f"http://127.0.0.1:{a4_port}"
    env.setdefault("DE_FG_DOWNSTREAM", "rules")
    env["DE_DATA_DIR"] = tmp_dir.name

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
        a4_server.should_exit = True
        a4_thread.join(timeout=3)

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)

    try:
        for _ in range(80):
            if fg.poll() is not None or de.poll() is not None:
                print("process exited early", file=sys.stderr)
                return 1
            try:
                if (
                    httpx.get(f"http://127.0.0.1:{fg_port}/health", timeout=1).status_code == 200
                    and httpx.get(f"http://127.0.0.1:{de_port}/healthz", timeout=1).status_code == 200
                    and httpx.get(f"http://127.0.0.1:{a4_port}/api/a4/assets", headers={"Authorization": "Bearer demo-engineer"}, timeout=1).status_code == 200
                ):
                    break
            except httpx.HTTPError:
                pass
            time.sleep(0.25)
        else:
            print("health timeout", file=sys.stderr)
            return 1

        headers = {"Authorization": "Bearer demo-engineer"}
        rt = httpx.get(f"http://127.0.0.1:{fg_port}/api/v1/cognitive/runtime-status", headers=headers, timeout=10)
        rt.raise_for_status()
        if rt.json().get("catalog_source") != "ABC_A4":
            print("unexpected catalog_source", rt.json(), file=sys.stderr)
            return 1

        assets = httpx.get(
            f"http://127.0.0.1:{fg_port}/api/v1/cognitive/selectors/assets",
            headers=headers,
            timeout=10,
        )
        assets.raise_for_status()
        assets_json = assets.json()
        items = assets_json.get("items") or []
        if assets_json.get("catalog_source") != "ABC_A4" or [row["asset_id"] for row in items] != [KEY.asset_id]:
            print("real A4 discover mismatch", assets_json, file=sys.stderr)
            return 1

        std_ctx = httpx.get(
            f"http://127.0.0.1:{fg_port}/api/v1/cognitive/selectors/assets/{KEY.asset_id}/context",
            params={"level": "STANDARD"},
            headers=headers,
            timeout=10,
        )
        std_ctx.raise_for_status()
        std_json = std_ctx.json()
        if (
            std_json.get("data_source") != "ABC_A4"
            or std_json.get("resolved_version") != scene.exact.version
            or std_json.get("activation_revision") != scene.exact.activation_revision
            or std_json.get("mapping_version") != "Offline orders"
            or std_json.get("package_digest") != scene.exact.digest
        ):
            print("real A4 STANDARD context mapping mismatch", std_json, file=sys.stderr)
            return 1

        exec_ctx = httpx.get(
            f"http://127.0.0.1:{fg_port}/api/v1/cognitive/selectors/assets/{KEY.asset_id}/context",
            params={"level": "EXECUTION_CONTEXT"},
            headers=headers,
            timeout=10,
        )
        exec_ctx.raise_for_status()
        exec_json = exec_ctx.json()
        if exec_json.get("data_source") != "ABC_A4" or exec_json.get("execution_readiness") != "NOT_READY":
            print("real A4 EXECUTION_CONTEXT mapping mismatch", exec_json, file=sys.stderr)
            return 1

        direct_missing = httpx.get(
            f"http://127.0.0.1:{a4_port}/api/a4/assets/nonexistent-asset/context",
            headers=headers,
            params={"level": "SUMMARY"},
            timeout=10,
        )
        if direct_missing.status_code != 404:
            print("expected real A4 404 for unknown asset", direct_missing.status_code, direct_missing.text, file=sys.stderr)
            return 1

        missing = httpx.get(
            f"http://127.0.0.1:{fg_port}/api/v1/cognitive/selectors/assets/nonexistent-asset/context",
            params={"level": "SUMMARY"},
            headers=headers,
            timeout=10,
        )
        if missing.status_code not in (403, 404):
            print("expected fail-closed 403/404 for unknown asset", missing.status_code, missing.text, file=sys.stderr)
            return 1

        denied_headers = {"Authorization": "Bearer demo-admin"}
        selector_url = f"http://127.0.0.1:{fg_port}/api/v1/cognitive/selectors/assets"
        hidden = httpx.get(selector_url, headers=denied_headers, timeout=10)
        hidden.raise_for_status()
        if hidden.json().get("catalog_source") != "ABC_A4" or hidden.json().get("items") != []:
            raise ValueError("A4 must hide unauthorized assets from the other verified caller")
        private_context = httpx.get(f"{selector_url}/{KEY.asset_id}/context", headers=denied_headers, timeout=10)
        if private_context.status_code != 404:
            raise ValueError("A4 must hide unauthorized context")
        scene.security.denied.add(("first", "a4.discover"))
        try:
            revoked = httpx.get(selector_url, headers=headers, timeout=10)
            if revoked.status_code != 404:
                raise ValueError("revoked A4 discovery must fail closed")
        finally:
            scene.security.denied.discard(("first", "a4.discover"))

        svcs = httpx.get(
            f"http://127.0.0.1:{fg_port}/api/v1/cognitive/selectors/services?query=补货&limit=1",
            headers=headers,
            timeout=10,
        )
        if svcs.status_code != 200 or not svcs.json().get("items"):
            print("D/E services discover failed", svcs.status_code, svcs.text, file=sys.stderr)
            return 1

        print(
            "INT-02 real A4 + F/G + D/E smoke OK",
            {
                "asset_id": KEY.asset_id,
                "resolved_version": std_json["resolved_version"],
                "activation_revision": std_json["activation_revision"],
                "mapping_version": std_json["mapping_version"],
                "package_digest_prefix": std_json["package_digest"][:12],
                "execution_readiness": exec_json["execution_readiness"],
                "services": len(svcs.json()["items"]),
            },
        )
        return 0
    finally:
        _stop()
        tmp_dir.cleanup()


if __name__ == "__main__":
    raise SystemExit(main())
