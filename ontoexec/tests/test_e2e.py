"""端到端验收：python tests/test_e2e.py

覆盖：契约红线、八类错误（含 6 类）、四类能力、obligations 下推、幂等、证据、E 定义/发布/调用。
零第三方测试框架依赖。
"""
from __future__ import annotations

import os
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("DE_ADMIN", "1")
if __name__ == "__main__":
    os.environ.setdefault("DE_GRAPH_MODE", "mock")

from fastapi.testclient import TestClient  # noqa: E402

from app.api import app  # noqa: E402
from app.config import DATA_DIR  # noqa: E402

client = TestClient(app)
PASS = 0
FAILS: list[str] = []


def chk(cond: bool, msg: str) -> None:
    global PASS
    if cond:
        PASS += 1
    else:
        FAILS.append(msg)


def env(cap: str, asset: str, payload: dict, *, user: str = "u_manager",
        limit: int = 100, version: str | None = None, tid: str | None = None) -> dict:
    e = {
        "task_id": tid or f"tsk_{uuid.uuid4().hex[:10]}",
        "capability_type": cap,
        "target": {"asset_id": asset},
        "payload": payload,
        "execution_options": {"limit": limit, "timeout_ms": 5000},
        "correlation_context": {"request_id": f"req_{uuid.uuid4().hex[:8]}"},
        "principal_context": {"user_id": user, "roles": ["planner" if user == "u_planner" else "manager"],
                              "application_id": "test"},
    }
    if version:
        e["target"]["asset_version"] = version
    return e


def post(envelope: dict):
    return client.post("/d/v1/tasks", json=envelope)


# ---------------------------------------------------------------- 1. 基础
def t_health() -> None:
    r = client.get("/healthz").json()
    chk(r["ok"] is True, "healthz 不可用")
    chk(len(r["entities"]) >= 6, f"实体数量不对：{r['entities']}")
    chk("BASIC_RULE" in r["capabilities"], "五类能力缺失")


def t_relational() -> None:
    r = post(env("RELATIONAL_SEMANTIC_QUERY", "asset:supplychain.customer_order",
                 {"entity_type": "CustomerOrder",
                  "filters": [{"property": "orderId", "operator": "eq", "value": "SO1001"}]}))
    body = r.json()
    chk(r.status_code == 200, f"关系查询 HTTP {r.status_code}")
    chk(body["status"] == "SUCCESS", "关系查询应 SUCCESS")
    chk(body["data"]["row_count"] == 1, "应查到 1 条订单")
    chk(float(body["data"]["rows"][0]["quantity"]) == 180.0, "数量字段错误")
    chk(bool(body["evidence_ref"]), "缺少 evidence_ref")


def t_empty() -> None:
    r = post(env("RELATIONAL_SEMANTIC_QUERY", "asset:supplychain.customer_order",
                 {"entity_type": "CustomerOrder",
                  "filters": [{"property": "orderId", "operator": "eq", "value": "SO9999"}]}))
    body = r.json()
    chk(body["status"] == "EMPTY", "查不到应为 EMPTY 而不是 FAILED")
    chk(body["error"] is None, "EMPTY 不应带 error")


def t_metric() -> None:
    r = post(env("BASIC_METRIC", "asset:supplychain.inventory",
                 {"metric_ref": "metric.inventory.available", "item": "FG_A100", "plant": "PLANT1"}))
    body = r.json()
    chk(body["status"] == "SUCCESS", "指标应成功")
    chk(body["data"]["value"] == 20, f"可用量应为 20，实际 {body['data']['value']}")


def t_rule() -> None:
    r = post(env("BASIC_RULE", "asset:supplychain.customer_order",
                 {"rule_ref": "rule.atp.can_commit",
                  "inputs": {"qty": 180, "available": 20, "earliest": "2026-04-12",
                             "requested_date": "2026-04-10"}}))
    body = r.json()
    chk(body["data"]["value"] is False, "缺口 160 应判不可承诺")
    chk(body["data"]["detail"]["gap"] == 160, "缺口计算错误")


def t_graph() -> None:
    r = post(env("GRAPH_QUERY", "asset:supplychain.customer_order",
                 {"start": {"entity": "CustomerOrder", "id": "SO1001"},
                  "relations": ["triggers", "contains", "executed_at"], "depth": 3}))
    body = r.json()
    chk(body["status"] == "SUCCESS", f"图查询应成功：{body.get('error')}")
    chk(body["data"]["row_count"] > 0, "应能走到工作中心")


# ---------------------------------------------------------------- 2. 错误
def t_invalid_sql() -> None:
    e = env("RELATIONAL_SEMANTIC_QUERY", "asset:supplychain.customer_order",
            {"entity_type": "CustomerOrder", "sql": "select * from customer_order"})
    r = post(e)
    chk(r.status_code == 400, f"塞 sql 应 400，实际 {r.status_code}")
    chk(r.json()["error"]["code"] == "INVALID_REQUEST", "应为 INVALID_REQUEST")


def t_asset_revoked() -> None:
    r = post(env("RELATIONAL_SEMANTIC_QUERY", "asset:supplychain.revoked_example",
                 {"entity_type": "CustomerOrder", "filters": []}))
    chk(r.status_code == 404, "撤销资产应 404")
    chk(r.json()["error"]["code"] == "ASSET_UNAVAILABLE", "应为 ASSET_UNAVAILABLE")


def t_version() -> None:
    r = post(env("RELATIONAL_SEMANTIC_QUERY", "asset:supplychain.customer_order",
                 {"entity_type": "CustomerOrder", "filters": []}, version="0.9.0"))
    chk(r.status_code == 409, "版本不符应 409")
    chk(r.json()["error"]["code"] == "VERSION_INCOMPATIBLE", "应为 VERSION_INCOMPATIBLE")


def t_auth() -> None:
    e = env("RELATIONAL_SEMANTIC_QUERY", "asset:supplychain.customer_order",
            {"entity_type": "CustomerOrder", "filters": []}, user="u_nobody")
    r = post(e)
    chk(r.status_code == 403, "未知用户应 403")
    chk(r.json()["error"]["code"] == "AUTHORIZATION_DENIED", "应为 AUTHORIZATION_DENIED")


def t_limit() -> None:
    r = post(env("RELATIONAL_SEMANTIC_QUERY", "asset:supplychain.customer_order",
                 {"entity_type": "CustomerOrder", "filters": []}, limit=5000))
    chk(r.status_code == 429, "超 limit 应 429")
    chk(r.json()["error"]["code"] == "RESOURCE_LIMIT_EXCEEDED", "应为 RESOURCE_LIMIT_EXCEEDED")


def t_unknown_metric() -> None:
    r = post(env("BASIC_METRIC", "asset:supplychain.inventory",
                 {"metric_ref": "metric.not.exist"}))
    chk(r.json()["error"]["code"] == "CAPABILITY_UNAVAILABLE", "未知指标应为 CAPABILITY_UNAVAILABLE")


# ---------------------------------------------------------------- 3. 权限下推
def t_obligation_pushdown() -> None:
    """u_warehouse 带 ROW_FILTER plantId=PLANT1，查全量库存应只回 PLANT1。"""
    e = env("RELATIONAL_SEMANTIC_QUERY", "asset:supplychain.inventory",
            {"entity_type": "Inventory", "filters": []}, user="u_warehouse")
    e["principal_context"]["roles"] = ["warehouse"]
    r = post(e)
    body = r.json()
    chk(body["status"] == "SUCCESS", "带 obligations 的查询应成功")
    plants = {row.get("plantId") for row in body["data"]["rows"]}
    chk(plants == {"PLANT1"}, f"行级过滤未生效，返回了 {plants}")


def t_obligation_conflict() -> None:
    """显式查询范围与行级约束不相交时，拒绝而非改写查询。"""
    e = env("RELATIONAL_SEMANTIC_QUERY", "asset:supplychain.inventory",
            {"entity_type": "Inventory",
             "filters": [{"property": "plantId", "operator": "eq", "value": "PLANT2"}]},
            user="u_warehouse")
    e["principal_context"]["roles"] = ["warehouse"]
    r = post(e)
    body = r.json()
    chk(r.status_code == 403, "行级过滤交集为空应拒绝")
    chk((body.get("error") or {}).get("detail", {}).get("reason") == "empty_filter_intersection",
        "拒绝原因应为 empty_filter_intersection")
    chk(body["data"] is None, "越权条件不得返回查询数据")


def t_unsupported_obligation() -> None:
    """无法下推 plantId 的关系/图查询必须拒绝。"""
    for cap, payload in (
        ("RELATIONAL_SEMANTIC_QUERY", {"entity_type": "CustomerOrder", "filters": []}),
        ("GRAPH_QUERY", {"start": {"entity": "CustomerOrder", "id": "SO1001"},
                         "relations": ["triggers"], "depth": 1}),
    ):
        r = post(env(cap, "asset:supplychain.customer_order", payload, user="u_planner"))
        body = r.json()
        chk(r.status_code == 403, f"{cap} 无法应用行级过滤时应拒绝")
        chk((body.get("error") or {}).get("detail", {}).get("reason") == "unsupported_property",
            f"{cap} 拒绝原因应为 unsupported_property")
        chk(body["data"] is None, f"{cap} 不得返回未受行级过滤的数据")


# ---------------------------------------------------------------- 4. 幂等与证据
def t_idempotent() -> None:
    e = env("RELATIONAL_SEMANTIC_QUERY", "asset:supplychain.customer_order",
            {"entity_type": "CustomerOrder", "filters": []}, tid=f"tsk_fixed_{uuid.uuid4().hex[:6]}")
    a = post(e).json()
    b = post(e).json()
    chk(a["execution_id"] == b["execution_id"], "同 task_id 应返回同一 execution_id")
    chk(a["evidence_ref"] == b["evidence_ref"], "同 task_id 应返回同一 evidence")


def t_evidence() -> None:
    r = post(env("BASIC_RULE", "asset:supplychain.customer_order",
                 {"rule_ref": "rule.moq.min_batch", "inputs": {"qty": 10, "min_batch": 50}})).json()
    ev = client.get(f"/d/v1/evidence/{r['evidence_ref']}").json()
    chk(ev["evidence_id"] == r["evidence_ref"], "证据取不到")
    chk(bool(ev["steps"]), "证据缺 steps")
    chk(bool(ev["rules_applied"]), "证据缺 rules_applied")
    chk(ev["result_digest"].startswith("sha256:"), "缺 result_digest")
    chk("mapping_version" in ev and "runtime_config_version" in ev, "证据缺版本三元组")


# ---------------------------------------------------------------- 5. E
def t_e_flow() -> None:
    svc = {"service_id": f"svc.test.order-lookup-{uuid.uuid4().hex[:4]}", "version": "1.0.0",
           "kind": "BASIC", "purpose": "按订单号取订单（测试用）",
           "input_schema": {"type": "object", "required": ["order_id"]},
           "output_schema": {"type": "object", "properties": {"customerId": {"type": "string"}}},
           "dependencies": {"assets": ["asset:supplychain.customer_order"],
                            "capabilities": ["RELATIONAL_SEMANTIC_QUERY"]},
           "steps": [{"id": "s1", "type": "D_CALL", "capability_type": "RELATIONAL_SEMANTIC_QUERY",
                      "payload": {"entity_type": "CustomerOrder",
                                  "filters": [{"property": "orderId", "operator": "eq",
                                               "value": "$input.order_id"}]},
                      "output_as": "order"}],
           "output_mapping": {"customerId": "$order.customerId", "qty": "$order.quantity"},
           "constraints": {"max_steps": 4, "timeout_ms": 5000, "fail_policy": "FAIL_FAST"},
           "tests": [{"name": "取 SO1001", "given": {"order_id": "SO1001"},
                      "expect": {"customerId": "CUST_VIP_01"}}]}

    r = client.post("/e/v1/services", json=svc)
    chk(r.status_code == 200, f"服务注册失败 {r.text[:120]}")

    pub = client.post(f"/e/v1/services/{svc['service_id']}/versions/1.0.0/publish",
                      json={"channel": "copilot"}).json()
    chk(pub["status"] == "PUBLISHED", "发布失败")

    inv = client.post(f"/e/v1/services/{svc['service_id']}/versions/1.0.0/invoke",
                      json={"input": {"order_id": "SO1001"}, "channel": "copilot",
                             "principal_context": {"user_id": "u_manager", "roles": ["manager"]}})
    body = inv.json()
    chk(inv.status_code == 200, f"服务调用失败 {inv.text[:160]}")
    chk(body["data"]["customerId"] == "CUST_VIP_01", "输出映射错误")
    chk(len(body["execution_ids"]) == 1, "应产生 1 个 D 执行")
    chk(body["service"]["dep_snapshot"] is not None, "缺依赖快照")

    # 未发布渠道
    bad = client.post(f"/e/v1/services/{svc['service_id']}/versions/1.0.0/invoke",
                      json={"input": {"order_id": "SO1001"}, "channel": "other",
                             "principal_context": {"user_id": "u_manager", "roles": ["manager"]}})
    chk(bad.status_code == 422, "未发布渠道应被拒")

    # 服务定义禁止 loop
    bad_svc = dict(svc)
    bad_svc["service_id"] = f"svc.test.loop-{uuid.uuid4().hex[:4]}"
    bad_svc["loop"] = {"times": 3}
    r2 = client.post("/e/v1/services", json=bad_svc)
    chk(r2.status_code == 400, "带 loop 的服务定义应被拒")


def t_delivery_service() -> None:
    inv = client.post("/e/v1/services/svc.delivery.commit-check/versions/1.0.0/invoke",
                      json={"input": {"order_id": "SO1001", "plant_id": "PLANT1"},
                            "principal_context": {"user_id": "u_manager", "roles": ["manager"]}})
    body = inv.json()
    chk(inv.status_code == 200, f"交期服务调用失败 {inv.text[:200]}")
    chk(body["data"]["can_commit"] is False, "SO1001 库存不足，应判不可承诺")
    chk(body["data"]["gap"] == 160, f"缺口应为 160，实际 {body['data'].get('gap')}")
    chk(len(body["execution_ids"]) == 4, "应有 4 次 D 执行")
    chk(isinstance(body["data"]["reason_chain"], list), "缺原因链")


if __name__ == "__main__":
    from app import bootstrap
    bootstrap.ensure()
    for fn in (t_health, t_relational, t_empty, t_metric, t_rule, t_graph,
               t_invalid_sql, t_asset_revoked, t_version, t_auth, t_limit,
               t_unknown_metric, t_obligation_pushdown, t_obligation_conflict, t_unsupported_obligation,
               t_idempotent, t_evidence, t_e_flow, t_delivery_service):
        try:
            fn()
        except Exception as e:  # noqa: BLE001
            FAILS.append(f"{fn.__name__} 抛异常: {e}")

    print(f"PASS {PASS} 项")
    if FAILS:
        print(f"FAIL {len(FAILS)} 项：")
        for f in FAILS:
            print("  -", f)
        sys.exit(1)
    print("ALL GREEN")
