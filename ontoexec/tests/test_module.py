"""模块能力验收：E2 依赖图/影响分析/版本/退役 + 证据脱敏与留存。

python tests/test_module.py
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


def svc_def(sid: str, *, asset: str = "asset:supplychain.customer_order") -> dict:
    return {
        "service_id": sid, "version": "1.0.0", "kind": "BASIC",
        "purpose": "模块能力测试服务",
        "input_schema": {"type": "object", "required": ["order_id"]},
        "output_schema": {"type": "object", "properties": {"q": {"type": "string"}}},
        "dependencies": {"assets": [asset], "capabilities": ["RELATIONAL_SEMANTIC_QUERY"]},
        "steps": [{"id": "s1", "type": "D_CALL",
                   "capability_type": "RELATIONAL_SEMANTIC_QUERY",
                   "payload": {"entity_type": "CustomerOrder",
                               "filters": [{"property": "orderId", "operator": "eq",
                                            "value": "$input.order_id"}]},
                   "output_as": "order"}],
        "output_mapping": {"q": "$order.quantity"},
        "constraints": {"max_steps": 4, "timeout_ms": 5000, "fail_policy": "FAIL_FAST"},
        "tests": [{"name": "t", "given": {"order_id": "SO1001"}, "expect": {"q": "180.0"}}],
    }


def t_service_graph() -> None:
    sid = f"svc.test.graph-{uuid.uuid4().hex[:4]}"
    chk(client.post("/e/v1/services", json=svc_def(sid)).status_code == 200, "服务注册失败")
    g = client.get(f"/e/v1/services/{sid}/versions/1.0.0/graph").json()
    kinds = {n["type"] for n in g["nodes"]}
    chk("SERVICE" in kinds and "ASSET" in kinds and "CAPABILITY" in kinds,
        f"依赖图节点类型不全：{kinds}")
    chk(any(e["label"] == "uses_asset" for e in g["edges"]), "缺 uses_asset 边")
    chk(any(e["label"] == "uses_capability" for e in g["edges"]), "缺 uses_capability 边")


def t_impact() -> None:
    r = client.get("/e/v1/impact", params={"asset_id": "asset:supplychain.customer_order"}).json()
    chk(r["count"] >= 1, "影响分析应至少命中一个服务")
    chk(r["risk"] in ("HIGH", "LOW"), "风险等级取值不对")
    ids = [x["service_id"] for x in r["affected"]]
    chk("svc.delivery.commit-check" in ids, "交期服务应出现在影响列表")


def t_versions() -> None:
    v = client.get("/e/v1/services/svc.delivery.commit-check/versions").json()
    chk(len(v["versions"]) >= 1, "版本列表为空")
    chk(v["versions"][0]["version"] == "1.0.0", "版本号不对")


def t_publish_retire() -> None:
    sid = f"svc.test.retire-{uuid.uuid4().hex[:4]}"
    client.post("/e/v1/services", json=svc_def(sid))
    client.post(f"/e/v1/services/{sid}/versions/1.0.0/publish", json={"channel": "c1"})
    r = client.post(f"/e/v1/services/{sid}/versions/1.0.0/retire", json={})
    chk(r.status_code == 400, "有发布渠道时退役应被拒")
    r2 = client.post(f"/e/v1/services/{sid}/versions/1.0.0/retire", json={"force": True})
    chk(r2.status_code == 200 and r2.json()["status"] == "RETIRED", "强制退役失败")


def t_deprecate() -> None:
    sid = f"svc.test.dep-{uuid.uuid4().hex[:4]}"
    client.post("/e/v1/services", json=svc_def(sid))
    r = client.post(f"/e/v1/services/{sid}/versions/1.0.0/deprecate").json()
    chk(r["status"] == "DEPRECATED", "弃用失败")


def t_evidence_mask() -> None:
    env = {
        "task_id": f"tsk_mask_{uuid.uuid4().hex[:6]}",
        "capability_type": "BASIC_RULE",
        "target": {"asset_id": "asset:supplychain.customer_order"},
        "payload": {"rule_ref": "rule.atp.can_commit",
                    "inputs": {"qty": 10, "available": 5, "earliest": "2026-04-10",
                               "requested_date": "2026-04-10", "customerName": "上海联华"}},
        "execution_options": {"limit": 10},
        "correlation_context": {"request_id": "r"},
        "principal_context": {"user_id": "u_planner", "roles": ["planner"]},
    }
    body = client.post("/d/v1/tasks", json=env).json()
    chk(body["status"] == "SUCCESS", f"脱敏用例本身应成功：{body.get('error')}")
    ev = client.get(f"/d/v1/evidence/{body['evidence_ref']}").json()
    chk(ev["principal"]["user_id"].endswith("***"), "主体未脱敏")
    raw = str(ev["rules_applied"])
    chk(bool(ev["rules_applied"]), "规则证据为空")
    chk("上海联华" not in raw, "规则入参里的客户名未脱敏")
    chk("*" in raw, "脱敏后应保留掩码")


def t_purge() -> None:
    r = client.post("/admin/evidence/purge", params={"days": 0}).json()
    chk("removed" in r and r["retain_days"] == 0, "留存清理返回不对")
    chk(r["removed"] >= 0, "删除条数异常")


def t_health_catalog() -> None:
    h = client.get("/healthz").json()
    chk("adapters" in h, "healthz 缺 adapters")
    chk(len(h["entities"]) >= 6, f"实体数不足：{h['entities']}")
    m = client.get("/d/v1/metrics").json()
    chk(len(m["enabled"]) >= 3, f"指标目录不全：{len(m['enabled'])}")
    r = client.get("/d/v1/rules").json()
    chk(len(r["enabled"]) >= 3, f"规则目录不全：{len(r['enabled'])}")
    e = client.get("/d/v1/errors").json()
    chk(len(e["errors"]) == 8, "错误码不是 8 类")


if __name__ == "__main__":
    bootstrap.ensure()
    for fn in (t_service_graph, t_impact, t_versions, t_publish_retire,
               t_deprecate, t_evidence_mask, t_purge, t_health_catalog):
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

