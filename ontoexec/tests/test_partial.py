"""四种结果状态验收：SUCCESS / EMPTY / PARTIAL / FAILED。

PARTIAL 的两个真实来源：
  1. D：结果被 limit 截断（有数据但不完整）
  2. E：fail_policy=CONTINUE_WITH_PARTIAL，部分步骤失败但仍有可用输出

python tests/test_partial.py
"""
from __future__ import annotations

import os
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("DE_ADMIN", "1")

from fastapi.testclient import TestClient  # noqa: E402

from app import bootstrap  # noqa: E402
from app.api import app  # noqa: E402

client = TestClient(app)
PASS = 0
FAILS: list[str] = []


def chk(cond: bool, msg: str) -> None:
    global PASS
    if cond:
        PASS += 1
    else:
        FAILS.append(msg)


def env(cap: str, asset: str, payload: dict, limit: int = 50) -> dict:
    return {
        "task_id": f"tsk_{uuid.uuid4().hex[:10]}",
        "capability_type": cap,
        "target": {"asset_id": asset},
        "payload": payload,
        "execution_options": {"limit": limit, "timeout_ms": 5000},
        "correlation_context": {"request_id": "r"},
        "principal_context": {"user_id": "u_manager", "roles": ["manager"]},
    }


def t_success() -> None:
    r = client.post("/d/v1/tasks", json=env(
        "RELATIONAL_SEMANTIC_QUERY", "asset:supplychain.customer_order",
        {"entity_type": "CustomerOrder", "filters": []}, limit=50)).json()
    chk(r["status"] == "SUCCESS", f"应 SUCCESS，实际 {r['status']}")
    chk(r["meta"]["degraded"] is False, "SUCCESS 不应标记降级")


def t_empty() -> None:
    r = client.post("/d/v1/tasks", json=env(
        "RELATIONAL_SEMANTIC_QUERY", "asset:supplychain.customer_order",
        {"entity_type": "CustomerOrder",
         "filters": [{"property": "orderId", "operator": "eq", "value": "SO9999"}]})).json()
    chk(r["status"] == "EMPTY", f"应 EMPTY，实际 {r['status']}")
    chk(r["error"] is None, "EMPTY 不应带 error")


def t_partial_truncated() -> None:
    """4 条订单，limit=2 → 被截断，应 PARTIAL。"""
    r = client.post("/d/v1/tasks", json=env(
        "RELATIONAL_SEMANTIC_QUERY", "asset:supplychain.customer_order",
        {"entity_type": "CustomerOrder", "filters": []}, limit=2)).json()
    chk(r["status"] == "PARTIAL", f"截断应 PARTIAL，实际 {r['status']}")
    chk(r["data"]["row_count"] == 2, "截断后应为 2 行")
    chk(r["data"].get("truncated") is True, "应标记 truncated")
    chk(r["meta"]["degraded"] is True, "截断应标记 degraded")


def t_partial_service() -> None:
    """第二步故意失败，fail_policy=CONTINUE_WITH_PARTIAL → PARTIAL 且保留第一步结果。"""
    sid = f"svc.test.partial-{uuid.uuid4().hex[:4]}"
    defn = {
        "service_id": sid, "version": "1.0.0", "kind": "SCENARIO",
        "purpose": "部分失败仍返回可用结果",
        "input_schema": {"type": "object", "required": ["order_id"]},
        "output_schema": {"type": "object", "properties": {"qty": {"type": "string"}}},
        "dependencies": {"assets": ["asset:supplychain.customer_order",
                                    "asset:supplychain.inventory"],
                         "capabilities": ["RELATIONAL_SEMANTIC_QUERY", "BASIC_METRIC"]},
        "steps": [
            {"id": "s1", "type": "D_CALL", "capability_type": "RELATIONAL_SEMANTIC_QUERY",
             "payload": {"entity_type": "CustomerOrder",
                         "filters": [{"property": "orderId", "operator": "eq",
                                      "value": "$input.order_id"}]},
             "output_as": "order"},
            {"id": "s2", "type": "D_CALL", "capability_type": "BASIC_METRIC",
             "metric_ref": "metric.not.exist", "payload": {}, "output_as": "bad"},
        ],
        "output_mapping": {"qty": "$order.quantity", "bad": "$bad"},
        "constraints": {"max_steps": 4, "timeout_ms": 5000,
                        "fail_policy": "CONTINUE_WITH_PARTIAL"},
        "tests": [{"name": "t", "given": {"order_id": "SO1001"}, "expect": {"qty": "180.0"}}],
    }
    chk(client.post("/e/v1/services", json=defn).status_code == 200, "服务注册失败")
    r = client.post(f"/e/v1/services/{sid}/versions/1.0.0/invoke",
                    json={"input": {"order_id": "SO1001"},
                          "principal_context": {"user_id": "u_manager", "roles": ["manager"]}})
    chk(r.status_code == 200, f"PARTIAL 应返回 200，实际 {r.status_code}")
    b = r.json()
    chk(b["status"] == "PARTIAL", f"应 PARTIAL，实际 {b['status']}")
    chk(float(b["data"]["qty"]) == 180.0, "应保留第一步结果")
    chk(b["error"] is not None, "PARTIAL 应带 error 说明")
    chk(any(s["status"] == "FAILED" for s in b["steps"]), "步骤里应有失败记录")


def t_fail_fast() -> None:
    """同样的服务，fail_policy=FAIL_FAST → 直接 FAILED。"""
    sid = f"svc.test.failfast-{uuid.uuid4().hex[:4]}"
    defn = {
        "service_id": sid, "version": "1.0.0", "kind": "SCENARIO",
        "purpose": "失败即中断",
        "input_schema": {"type": "object", "required": ["order_id"]},
        "output_schema": {"type": "object"},
        "dependencies": {"assets": ["asset:supplychain.customer_order"],
                         "capabilities": ["BASIC_METRIC"]},
        "steps": [{"id": "s1", "type": "D_CALL", "capability_type": "BASIC_METRIC",
                   "metric_ref": "metric.not.exist", "payload": {}, "output_as": "bad"}],
        "output_mapping": {"bad": "$bad"},
        "constraints": {"max_steps": 4, "timeout_ms": 5000, "fail_policy": "FAIL_FAST"},
        "tests": [{"name": "t", "given": {}, "expect": {}}],
    }
    client.post("/e/v1/services", json=defn)
    r = client.post(f"/e/v1/services/{sid}/versions/1.0.0/invoke",
                    json={"input": {"order_id": "SO1001"},
                          "principal_context": {"user_id": "u_manager", "roles": ["manager"]}})
    chk(r.status_code == 422, f"FAIL_FAST 应 422，实际 {r.status_code}")
    chk(r.json()["status"] == "FAILED", "应 FAILED")


def main() -> int:
    bootstrap.ensure()
    for fn in (t_success, t_empty, t_partial_truncated, t_partial_service, t_fail_fast):
        try:
            fn()
        except Exception as e:  # noqa: BLE001
            FAILS.append(f"{fn.__name__} 抛异常: {e}")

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
