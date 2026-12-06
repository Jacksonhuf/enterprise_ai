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
           principal: dict[str, Any] | None = None) -> dict[str, Any] | None:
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
    }
    store.save_decision(record)
    return record


def list_decisions(limit: int = 20) -> list[dict[str, Any]]:
    rows = store.list_decisions(limit)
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
    }
