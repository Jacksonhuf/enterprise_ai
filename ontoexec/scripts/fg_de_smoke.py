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
  FG_DE_SMOKE_CHAIN=1        with integrated: SO1002 chat + usage/outbox probes (v1.127)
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
from jsonschema import Draft7Validator

ROOT = Path(__file__).resolve().parents[2]
ONTOEXEC = ROOT / "ontoexec"
PLATFORM = ROOT / "backend" / "platform"
CONTRACT = ROOT / "contracts" / "api" / "fg-ae-v0.3.json"
DEVDATA = PLATFORM / ".devdata"
BINARY = DEVDATA / "cognara-dev"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _assert_outbox_drained(health: dict) -> None:
    counts = ("outbox_total", "outbox_pending", "outbox_retry_ready", "outbox_retry_waiting", "outbox_exhausted")
    if (not isinstance(health, dict) or health.get("outbox_delivery_status") != "CLEAR"
            or any(type(health.get(key)) is not int or health[key] != 0 for key in counts)):
        raise RuntimeError("D/E event outbox is not confirmed clear")
    if health.get("status") != "UP":
        raise RuntimeError("D/E health is not UP")
    if health.get("async_task_store_status") not in ("DISABLED", "AVAILABLE"):
        raise RuntimeError("D/E async task store is unavailable")
    if health.get("abort_signal_store_status") not in ("DISABLED", "AVAILABLE"):
        raise RuntimeError("D/E cooperative abort store is unavailable")
    if (
        type(health.get("completion_event_recovery_pending")) is not int
        or health["completion_event_recovery_pending"] != 0
    ):
        raise RuntimeError("D/E completion event recovery remains pending")
    for field in (
        "completion_cache_status",
        "sync_journal_store_status",
        "cancel_request_store_status",
        "cancel_intent_store_status",
        "context_receipt_store_status",
        "platform_database_status",
    ):
        if health.get(field) != "AVAILABLE":
            raise RuntimeError(f"D/E critical store is unavailable: {field}")
    scenario_status = health.get("scenario_database_status")
    if health.get("fg_downstream") == "integrated":
        if scenario_status != "AVAILABLE":
            raise RuntimeError("D/E business database is unavailable")
    elif scenario_status not in ("NOT_REQUIRED", "AVAILABLE"):
        raise RuntimeError("D/E business database status is invalid")


def _probe_integrated_so1002_usage(fg_port: int, de_port: int) -> None:
    """R12/R13: release-check → chat → F/G usage growth; D/E event outbox drained."""
    base = f"http://127.0.0.1:{fg_port}"
    admin_h = {"Authorization": "Bearer demo-admin"}
    user_h = {"Authorization": "Bearer demo-user", "Content-Type": "application/json"}
    engineer_h = {"Authorization": "Bearer demo-engineer", "Content-Type": "application/json"}

    usage0 = httpx.get(f"{base}/api/v1/cognitive/governance/usage", headers=admin_h, timeout=30).json()
    before = len(usage0.get("items") or [])

    app = httpx.get(
        f"{base}/api/v1/cognitive/apps/channel-replenishment",
        headers=engineer_h,
        timeout=30,
    ).json()
    revision = app.get("draft_revision") or app.get("revision")
    if not revision:
        raise RuntimeError(f"missing app draft_revision: {app}")
    rc = httpx.post(
        f"{base}/api/v1/cognitive/apps/channel-replenishment/release-checks",
        json={"expected_draft_revision": revision},
        headers=engineer_h,
        timeout=90,
    )
    rc.raise_for_status()
    body = rc.json()
    if body.get("status") != "PASS":
        raise RuntimeError(f"release-check failed: {body}")

    sid = httpx.post(
        f"{base}/api/v1/cognitive/apps/channel-replenishment/sessions",
        headers=user_h,
        json={},
        timeout=30,
    ).json()["session_id"]

    with httpx.stream(
        "POST",
        f"{base}/api/v1/agent-chat/{sid}",
        json={"query": "SO1002需求增加到350后，有多少物料缺口？"},
        headers=user_h,
        timeout=120,
    ) as stream:
        chat = stream.read().decode()
    if "276.6" not in chat or "event: done" not in chat:
        raise RuntimeError("SO1002 integrated chat did not return expected business SSE")

    messages = httpx.get(
        f"{base}/api/v1/messages/{sid}/load",
        params={"limit": "200"},
        headers=user_h,
        timeout=30,
    )
    messages.raise_for_status()
    rows = messages.json().get("data") or []
    answer = next(
        (
            row
            for row in reversed(rows)
            if row.get("role") == "assistant" and row.get("execution_id")
        ),
        None,
    )
    if not answer:
        raise RuntimeError("SO1002 integrated chat has no assistant execution")
    evidence_response = httpx.get(
        f"{base}/api/v1/cognitive/evidence/{answer['execution_id']}",
        params={"session_id": sid, "message_id": answer["id"]},
        headers=user_h,
        timeout=30,
    )
    evidence_response.raise_for_status()
    evidence = evidence_response.json()
    spec = json.loads(CONTRACT.read_text(encoding="utf-8"))
    Draft7Validator(
        {
            "$ref": "#/components/schemas/EvidenceResponse",
            "components": spec["components"],
        }
    ).validate(evidence)
    if (
        evidence.get("execution_id") != answer["execution_id"]
        or evidence.get("status") != "SUCCESS"
        or not evidence.get("actual_dependencies")
    ):
        raise RuntimeError(f"SO1002 evidence is incomplete: {evidence}")

    usage1 = httpx.get(f"{base}/api/v1/cognitive/governance/usage", headers=admin_h, timeout=30).json()
    after = len(usage1.get("items") or [])
    if after <= before:
        raise RuntimeError(f"usage not recorded after service chain before={before} after={after}")

    de_health = httpx.get(f"http://127.0.0.1:{de_port}/healthz", timeout=10).json()
    _assert_outbox_drained(de_health)


def main() -> int:
    token = secrets.token_hex(16)
    fg_port = int(os.getenv("FG_PORT", "8080"))
    de_port = int(os.getenv("DE_PORT", "8033"))
    env = os.environ.copy()
    env["COGNARA_SERVICE_TOKEN"] = token
    env["DE_FG_URL"] = f"http://127.0.0.1:{fg_port}"
    # This smoke exercises the legacy D/E context bridge explicitly. A4 direct
    # catalog behavior is covered by fg_abc_a4_de_smoke.py and the API tests.
    env["FG_CATALOG_MODE"] = "bridge"
    env["ABC_BASE_URL"] = ""
    if os.getenv("FG_DE_SMOKE_INTEGRATED") == "1":
        env["DE_FG_DOWNSTREAM"] = "integrated"
    else:
        env.setdefault("DE_FG_DOWNSTREAM", "rules")
    env["DE_DATA_DIR"] = str(ONTOEXEC / ".fg_smoke_data")

    subprocess.run(
        [sys.executable, "-m", "app.init_db"],
        cwd=ONTOEXEC,
        env=env,
        check=True,
    )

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
            "--validation-only-model",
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
            "app.compat_api:app",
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
        de_health = httpx.get(f"http://127.0.0.1:{de_port}/healthz", timeout=10)
        print("D/E health:", de_health.json())
        try:
            _assert_outbox_drained(de_health.json())
        except RuntimeError as exc:
            print(str(exc))
            return 1

        # Unsigned call must fail closed on D/E
        r = httpx.post(f"http://127.0.0.1:{de_port}/internal/v1/assets/discover", json={})
        print("unsigned assets/discover status:", r.status_code)
        if r.status_code < 400:
            print("expected denial for unsigned request")
            return 1

        eng = {"Authorization": "Bearer demo-engineer"}
        rt = httpx.get(
            f"http://127.0.0.1:{fg_port}/api/v1/cognitive/runtime-status",
            headers=eng,
            timeout=10,
        )
        rt.raise_for_status()
        catalog = rt.json().get("catalog_source")
        if catalog != "DE_BRIDGE":
            print("unexpected catalog_source", rt.json())
            return 1
        print("runtime-status catalog_source:", catalog)

        assets = httpx.get(
            f"http://127.0.0.1:{fg_port}/api/v1/cognitive/selectors/assets?limit=5",
            headers=eng,
            timeout=10,
        )
        assets.raise_for_status()
        asset_body = assets.json()
        if not asset_body.get("items"):
            print("asset selector empty", asset_body)
            return 1
        first_id = asset_body["items"][0]["asset_id"]
        ctx = httpx.get(
            f"http://127.0.0.1:{fg_port}/api/v1/cognitive/selectors/assets/{first_id}/context",
            params={"level": "STANDARD"},
            headers=eng,
            timeout=10,
        )
        ctx.raise_for_status()
        if not ctx.json().get("items"):
            print("asset context empty", ctx.text)
            return 1
        print("asset selector+context OK:", first_id)

        downstream = env.get("DE_FG_DOWNSTREAM", "rules")
        run_chain = (
            downstream == "integrated"
            and (os.getenv("FG_DE_SMOKE_CHAIN", "").strip() == "1" or os.getenv("FG_DE_SMOKE_INTEGRATED") == "1")
        )
        if run_chain:
            print("Running integrated SO1002 usage/outbox chain …")
            _probe_integrated_so1002_usage(fg_port, de_port)
            print(
                "Integrated chain OK — assist result, EvidenceResponse, usage recorded; "
                "D/E outbox_total=0 (pending=0, exhausted=0)"
            )

        print(f"Smoke OK — F/G and fg_api are up (downstream={downstream}); unsigned probes denied.")
        if not run_chain:
            print("For full delegation flow, exercise via cognara UI or release-check with demo identity.")
        return 0
    finally:
        _stop()


if __name__ == "__main__":
    raise SystemExit(main())
