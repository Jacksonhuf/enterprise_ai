"""D/E 侧 4 步计划演练（#392 联调预备）。

F/G 负责编排；这里只验证 D/E 能否按 `plan_step_key` 逐步执行、逐步出证据，
并检查证据能否按步骤聚合。数据全部来自演示库（mock C2），不编数据。

用法（D/E 已启动，默认 8033）：
    python plan4_steps.py [base_url]
"""
from __future__ import annotations

import json
import sys
import uuid

import httpx

_args = [a for a in sys.argv[1:] if not a.startswith("--")]
BASE = _args[0] if _args else "http://127.0.0.1:8033"
VERIFY = "--verify" in sys.argv
PLAN = f"plan_{uuid.uuid4().hex[:8]}"
PRINCIPAL = {"user_id": "u_manager", "roles": ["manager"]}

STEPS = [
    {
        "step": "query_orders",
        "title": "查订单",
        "capability_type": "RELATIONAL_SEMANTIC_QUERY",
        "asset_id": "asset:supplychain.customer_order",
        "payload": {"entity_type": "CustomerOrder", "filters": []},
        "execution_options": {"limit": 10},
    },
    {
        "step": "otd",
        "title": "准时交付率",
        "capability_type": "BASIC_METRIC",
        "asset_id": "asset:supplychain.finished_item",
        "payload": {"metric_ref": "metric.order.projected_otd_rate", "inputs": {}},
    },
    {
        "step": "order_chain",
        "title": "订单→工单→工序→工作中心",
        "capability_type": "GRAPH_QUERY",
        "asset_id": "asset:supplychain.customer_order",
        "payload": {"start": {"entity": "CustomerOrder", "id": "SO1001"},
                    "relations": ["triggers", "contains", "executed_at"],
                    "depth": 3},
    },
    {
        "step": "risk_rule",
        "title": "能否按期承诺",
        "capability_type": "BASIC_RULE",
        "asset_id": "asset:supplychain.finished_item",
        "payload": {"rule_ref": "rule.atp.can_commit",
                    "inputs": {"qty": 330, "available": 20,
                               "earliest": "2026-04-07", "requested_date": "2026-04-12"}},
    },
]


def run_step(index: int, step: dict) -> dict:
    env = {
        "task_id": f"tsk_{PLAN}_{step['step']}_{index}",
        "capability_type": step["capability_type"],
        "target": {"asset_id": step["asset_id"]},
        "payload": step["payload"],
        "execution_options": step.get("execution_options", {}),
        "correlation_context": {"request_id": PLAN, "plan_step_key": step["step"]},
        "principal_context": PRINCIPAL,
    }
    resp = httpx.post(f"{BASE}/d/v1/tasks", json=env, timeout=60)
    body = resp.json()
    evidence = None
    if body.get("evidence_ref"):
        ev = httpx.get(f"{BASE}/d/v1/evidence/{body['evidence_ref']}", timeout=30).json()
        evidence = {
            "plan_step_key": ev.get("plan_step_key"),
            "provider": ev.get("provider"),
            "asset": ev.get("asset"),
            "result_digest": (ev.get("result_digest") or "")[:18] + "…",
        }
    integrity = None
    if VERIFY and body.get("evidence_ref"):
        check = httpx.get(f"{BASE}/d/v1/evidence/{body['evidence_ref']}/verify", timeout=20).json()
        integrity = check.get("matches")
    data = body.get("data") or {}
    return {
        "step": step["step"],
        "title": step["title"],
        "capability": step["capability_type"],
        "status": body.get("status"),
        "summary": _summary(step["capability_type"], data),
        "execution_id": body.get("execution_id"),
        "evidence_ref": body.get("evidence_ref"),
        "evidence": evidence,
        "integrity": integrity,
        "error": (body.get("error") or {}).get("code"),
    }


def _summary(cap: str, data: dict) -> str:
    if cap == "RELATIONAL_SEMANTIC_QUERY":
        return f"{data.get('row_count')} 行"
    if cap == "BASIC_METRIC":
        return f"值={data.get('value')}"
    if cap == "BASIC_RULE":
        return f"结论={data.get('value')}"
    if cap == "GRAPH_QUERY":
        rows = data.get("rows") or []
        ids = [r.get("workCenterId") or r.get("woId") or r.get("opId") for r in rows][:3]
        return f"{data.get('row_count')} 个节点：{', '.join(x for x in ids if x)}"
    return ""


def main() -> int:
    results = []
    for i, step in enumerate(STEPS, 1):
        results.append(run_step(i, step))

    print(f"plan_step_key 前缀: {PLAN}\n")
    print(f"{'#':<2}{'步骤':<8}{'能力':<26}{'状态':<9}{'摘要':<28}{'证据':<40}")
    for i, r in enumerate(results, 1):
        print(f"{i:<2}{r['step']:<8}{r['capability']:<26}{str(r['status']):<9}"
              f"{r['summary'][:26]:<28}{r['evidence_ref'] or '-':<40}")

    ok = all(r["status"] == "SUCCESS" for r in results)
    keys = [r["evidence"]["plan_step_key"] for r in results if r["evidence"]]
    print(f"\n全部 SUCCESS: {ok}")
    print(f"证据回显步骤: {keys}")
    print(f"步骤数: {len(keys)}，与执行数一致: {len(keys) == len(results)}")
    if VERIFY:
        checks = [r["integrity"] for r in results]
        print(f"证据摘要校验: {checks}（全部 True: {all(x is True for x in checks)}）")

    out = {"plan": PLAN, "ok": ok, "steps": results}
    path = "plan4_steps_result.json"
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=2)
    print(f"已写 {path}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
