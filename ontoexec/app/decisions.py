"""决策与证据快照：执行成功后落一条决策，支持历史回放。

P2：每次 E 场景服务（带 commitment）成功时自动记录；只读接口供 console/审计使用。
"""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
from typing import Any

from . import graph_export, store
from .fg_json_store import loads_json


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def record(service_id: str, version: str, output: dict[str, Any],
           evidence_refs: list[str], execution_ids: list[str],
           principal: dict[str, Any] | None = None,
           plan_step_key: str | None = None,
           tenant: str | None = None) -> dict[str, Any] | None:
    """场景服务成功后记录决策；无 commitment 时跳过。"""
    commitment = (output or {}).get("commitment")
    if not commitment or not commitment.get("date"):
        return None
    if str(commitment.get("date")) in ("待定", "None", ""):
        return None
    refs = [r for r in evidence_refs if r]
    graph = graph_export.export(refs, data=output, title=service_id)
    decision_id = "dec_" + sha256(
        ("|".join([service_id, version, commitment.get("date", ""), refs[0] if refs else ""]))
        .encode("utf-8")
    ).hexdigest()[:16]
    record = {
        "decision_id": decision_id,
        "service": {"service_id": service_id, "version": version},
        "category": "交付承诺",
        "scenario": service_id,
        "reasoning": f"缺口合计 {(output.get('gaps_basis') or {}).get('total_gap')}；"
                     f"最早到料 {(output.get('gaps_basis') or {}).get('earliest_arrival')}；按 ATP 规则判定",
        "outcome": f"{commitment.get('date')} {commitment.get('type')}，把握 {commitment.get('confidence')}%",
        "confidence": commitment.get("confidence"),
        "risk": commitment.get("risk"),
        "principal": (principal or {}).get("user_id"),
        "evidence_refs": refs,
        "execution_ids": [x for x in execution_ids if x],
        "graph": graph,
        "created_at": _now(),
        "plan_step_key": plan_step_key,
        "tenant": tenant,
    }
    previous = store.list_decisions(1)
    prev_digest = previous[0]["chain_digest"] if previous and previous[0].get("chain_digest") else ""
    record["prev_digest"] = prev_digest
    record["chain_digest"] = "sha256:" + sha256(
        f"{prev_digest}|{decision_id}|{record['outcome']}|{record['created_at']}".encode("utf-8")
    ).hexdigest()
    store.save_decision(record)
    return record


def list_decisions(limit: int = 20, plan_step_key: str | None = None,
                   tenant: str | None = None) -> list[dict[str, Any]]:
    rows = store.list_decisions(limit, plan_step_key=plan_step_key, tenant=tenant)
    out = []
    for row in rows:
        out.append({
            "decision_id": row["decision_id"],
            "service": loads_json(row["service"]),
            "category": row["category"],
            "outcome": row["outcome"],
            "confidence": row["confidence"],
            "risk": row["risk"],
            "created_at": row["created_at"],
            "evidence_count": len(loads_json(row["evidence_refs"]) or []),
            "plan_step_key": row.get("plan_step_key"),
            "tenant": row.get("tenant"),
            "chain_digest": row.get("chain_digest"),
        })
    return out


def get_decision(decision_id: str) -> dict[str, Any] | None:
    row = store.get_decision(decision_id)
    if not row:
        return None
    return {
        "decision_id": row["decision_id"],
        "service": loads_json(row["service"]),
        "category": row["category"],
        "scenario": row["scenario"],
        "reasoning": row["reasoning"],
        "outcome": row["outcome"],
        "confidence": row["confidence"],
        "risk": row["risk"],
        "principal": row["principal"],
        "evidence_refs": loads_json(row["evidence_refs"]),
        "execution_ids": loads_json(row["execution_ids"]),
        "graph": loads_json(row["graph"]),
        "created_at": row["created_at"],
        "plan_step_key": row.get("plan_step_key"),
        "tenant": row.get("tenant"),
        "chain_digest": row.get("chain_digest"),
        "prev_digest": row.get("prev_digest"),
    }


def verify_chain(limit: int = 200) -> dict[str, Any]:
    """按时间顺序重算决策链摘要，返回第一处断点。"""
    rows = [row for row in reversed(store.list_decisions(limit)) if row.get("chain_digest")]
    prev = (rows[0].get("prev_digest") or "") if rows else ""
    for row in rows:
        expected = "sha256:" + sha256(
            f"{prev}|{row['decision_id']}|{row['outcome']}|{row['created_at']}".encode("utf-8")
        ).hexdigest()
        if row.get("chain_digest") != expected or (row.get("prev_digest") or "") != prev:
            return {"ok": False, "broken_at": row["decision_id"], "count": len(rows)}
        prev = expected
    return {"ok": True, "count": len(rows), "head": prev}


def compare_decisions(a_id: str, b_id: str) -> dict[str, Any] | None:
    a, b = get_decision(a_id), get_decision(b_id)
    if a is None or b is None:
        return None
    fields = ("outcome", "confidence", "risk", "plan_step_key", "tenant")
    diffs = [{"field": key, "a": a.get(key), "b": b.get(key)}
             for key in fields if a.get(key) != b.get(key)]
    return {"matches": not diffs, "differences": diffs, "a": a_id, "b": b_id}
