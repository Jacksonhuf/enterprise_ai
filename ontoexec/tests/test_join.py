"""联调验收：验证 HTTP 适配器与本进程 Mock 行为一致。

做法：在后台线程起一个真的 Mock C2（uvicorn），把 DE_C2_MODE 切到 http，
跑同一批任务，比对结果与 mock 模式一致。

python tests/test_join.py
"""
from __future__ import annotations

import socket
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import uvicorn  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import bootstrap, resolver  # noqa: E402
from app.api import app  # noqa: E402

PASS = 0
FAILS: list[str] = []


def chk(cond: bool, msg: str) -> None:
    global PASS
    if cond:
        PASS += 1
    else:
        FAILS.append(msg)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def serve(app_obj, port: int) -> uvicorn.Server:
    config = uvicorn.Config(app_obj, host="127.0.0.1", port=port, log_level="error")
    server = uvicorn.Server(config)
    threading.Thread(target=server.run, daemon=True).start()
    return server


def wait_up(port: int, timeout: float = 10.0) -> bool:
    import httpx
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            if httpx.get(f"http://127.0.0.1:{port}/healthz", timeout=1).status_code == 200:
                return True
        except Exception:  # noqa: BLE001
            time.sleep(0.15)
    return False


def task(tid: str, payload: dict, cap: str = "RELATIONAL_SEMANTIC_QUERY") -> dict:
    env = {
        "task_id": tid, "capability_type": cap,
        "target": {"asset_id": "asset:supplychain.customer_order"},
        "payload": payload,
        "execution_options": {"limit": 50, "timeout_ms": 5000},
        "correlation_context": {"request_id": "req_join"},
        "principal_context": {"user_id": "u_manager", "roles": ["manager"]},
    }
    return TestClient(app).post("/d/v1/tasks", json=env).json()


def main() -> int:
    bootstrap.ensure()

    from join.mock_c2.app import app as c2_app
    from join.mock_g1.app import app as g1_app

    c2_port, g1_port = free_port(), free_port()

    # 两者都要在 sys.path 里能 import join.*
    s1 = serve(c2_app, c2_port)
    s2 = serve(g1_app, g1_port)
    chk(wait_up(c2_port), "Mock C2 未就绪")
    chk(wait_up(g1_port), "Mock G1 未就绪")

    payload = {"entity_type": "CustomerOrder",
               "filters": [{"property": "orderId", "operator": "eq", "value": "SO1001"}]}

    # ---- mock 模式
    resolver.reset()
    a = task("tsk_join_mock", payload)
    chk(a["status"] == "SUCCESS", f"mock 模式应成功：{a.get('error')}")

    # ---- http 模式
    import os
    os.environ["DE_C2_MODE"] = "http"
    os.environ["DE_C2_URL"] = f"http://127.0.0.1:{c2_port}"
    os.environ["DE_G1_MODE"] = "http"
    os.environ["DE_G1_URL"] = f"http://127.0.0.1:{g1_port}"
    resolver.reset()

    b = task("tsk_join_http", payload)
    chk(b["status"] == "SUCCESS", f"http 模式应成功：{b.get('error')}")
    chk(a["data"]["row_count"] == b["data"]["row_count"], "两种模式行数不一致")
    chk(a["data"]["rows"] == b["data"]["rows"], "两种模式数据不一致")
    chk(b["meta"]["capability_version"] == "1.0.0", "http 模式元数据缺失")

    # ---- http 模式下的错误透传
    bad = task("tsk_join_http_bad", {"entity_type": "NoSuchEntity", "filters": []})
    chk(bad["status"] == "FAILED", "未知实体应失败")
    chk(bad["error"]["code"] == "INVALID_REQUEST", "错误码应为 INVALID_REQUEST")

    # ---- http G1：无角色用户应被拒
    env = {
        "task_id": "tsk_join_denied", "capability_type": "RELATIONAL_SEMANTIC_QUERY",
        "target": {"asset_id": "asset:supplychain.customer_order"},
        "payload": payload, "execution_options": {"limit": 10},
        "correlation_context": {"request_id": "r"}, 
        "principal_context": {"user_id": "u_unknown", "roles": ["x"]},
    }
    d = TestClient(app).post("/d/v1/tasks", json=env).json()
    chk(d["status"] == "FAILED" and d["error"]["code"] == "AUTHORIZATION_DENIED",
        "http G1 应拒绝未知用户")

    # ---- 恢复
    for k in ("DE_C2_MODE", "DE_C2_URL", "DE_G1_MODE", "DE_G1_URL"):
        os.environ.pop(k, None)
    resolver.reset()
    s1.should_exit = True
    s2.should_exit = True

    print(f"PASS {PASS} 项")
    if FAILS:
        print(f"FAIL {len(FAILS)} 项：")
        for f in FAILS:
            print("  -", f)
        return 1
    print("ALL GREEN")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
