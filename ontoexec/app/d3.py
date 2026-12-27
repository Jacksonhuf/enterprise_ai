"""D3 证据与结果。结果给调用方，证据独立落库。"""
from __future__ import annotations

import hashlib
import json
import os
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from . import store
from .config import DATA_DIR
from .fg_json_store import loads_json

# 证据里默认要脱敏的字段（按 key 名匹配，递归）
SECRET_FIELDS = {
    "password", "passwd", "token", "access_token", "refresh_token",
    "authorization", "secret", "client_secret", "credential", "credentials",
    "api_key", "apikey", "private_key", "privatekey", "secret_key",
    "dsn", "database_url", "connection_string", "cookie", "set_cookie",
    "session_token",
}
SECRET_CANONICAL_FIELDS = {field.replace("_", "") for field in SECRET_FIELDS}
MASK_FIELDS = {f.strip().lower() for f in os.getenv(
    "DE_MASK_FIELDS",
    "customer,customerName,phone,email,idCard,address",
).split(",") if f.strip()}


def evidence_retain_days() -> int:
    raw = os.getenv("DE_EVIDENCE_RETAIN_DAYS", "30").strip()
    try:
        days = int(raw)
    except ValueError as exc:
        raise ValueError(
            "DE_EVIDENCE_RETAIN_DAYS must be an integer from 0 to 3650"
        ) from exc
    if not 0 <= days <= 3650:
        raise ValueError(
            "DE_EVIDENCE_RETAIN_DAYS must be an integer from 0 to 3650"
        )
    return days


def _mask(value: Any, key: str = "") -> Any:
    """递归脱敏：命中字段名的字符串只保留首尾。"""
    if isinstance(value, dict):
        return {k: _mask(v, k) for k, v in value.items()}
    if isinstance(value, list):
        return [_mask(v, key) for v in value]
    normalized = key.lower() if key else ""
    canonical = normalized.replace("_", "").replace("-", "")
    if isinstance(value, str) and (
        normalized in SECRET_FIELDS or canonical in SECRET_CANONICAL_FIELDS
    ):
        return "*" * len(value)
    if isinstance(value, str) and normalized in MASK_FIELDS:
        if len(value) <= 2:
            return "*" * len(value)
        return value[0] + "*" * (len(value) - 2) + value[-1]
    return value


def _mask_principal(p: dict[str, Any] | None) -> dict[str, Any] | None:
    """主体只留前 6 位，避免证据里出现完整账号。"""
    if not p:
        return p
    out = dict(p)
    uid = str(out.get("user_id") or "")
    if len(uid) > 6:
        out["user_id"] = uid[:6] + "***"
    return out


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _digest(obj: Any) -> str:
    raw = json.dumps(
        obj,
        ensure_ascii=False,
        sort_keys=True,
        allow_nan=False,
    ).encode("utf-8")
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def _snapshot(asset: dict[str, Any]) -> dict[str, Any]:
    """数据时点：资产自己的 data_as_of 优先，缺失时回落到全局快照时间。"""
    if asset.get("reviewed_task"):
        return {"as_of": None, "source": "B2_REVIEWED"}
    if asset.get("config_ref"):
        return {"as_of": None, "source": "C2"}
    as_of = asset.get("data_as_of")
    source = asset.get("data_source")
    if not as_of:
        # 资产自己的时点缺失时，用同批数据里任意一个资产的时点（同一份快照）
        try:
            meta = loads_json((DATA_DIR / "assets.json").read_text(encoding="utf-8"))
            for v in meta.values():
                if isinstance(v, dict) and v.get("data_as_of"):
                    as_of = v["data_as_of"]
                    source = source or v.get("data_source")
                    break
        except Exception:  # noqa: BLE001
            pass
    return {"as_of": as_of, "source": source}


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex}"


def _c2_receipts(outcome: dict[str, Any]) -> list[dict[str, Any]]:
    data = outcome.get("data") if isinstance(outcome, dict) else None
    detail = data.get("detail") if isinstance(data, dict) else None
    receipts = detail.get("c2_receipts") if isinstance(detail, dict) else None
    if isinstance(receipts, list):
        return [item for item in receipts if isinstance(item, dict)]
    c2 = outcome.get("c2") if isinstance(outcome, dict) else None
    return [c2] if isinstance(c2, dict) else []


def _unique_receipt_value(receipts: list[dict[str, Any]], key: str, kind: type):
    values = {
        item.get(key)
        for item in receipts
        if type(item.get(key)) is kind
        and (not isinstance(item.get(key), str) or item.get(key))
    }
    return next(iter(values)) if len(values) == 1 else None


def _execution_snapshot(env: dict, asset: dict, outcome: dict) -> dict:
    from .replenishment_service import GOVERNED_RULE_REF, NETTED_RULE_REF

    if (env.get("payload") or {}).get("rule_ref") == GOVERNED_RULE_REF:
        detail = (outcome.get("data") or {}).get("detail") or {}
        return {"as_of": detail.get("snapshot_as_of"),
                "source": "GOVERNED_C2" if detail.get("c2_receipts") else None}
    if (env.get("payload") or {}).get("rule_ref") == NETTED_RULE_REF:
        detail = (outcome.get("data") or {}).get("detail") or {}
        return {"as_of": detail.get("snapshot_as_of"),
                "source": "GOVERNED_C2" if detail.get("c2_receipts") else None,
                "provenance": detail.get("provenance")}
    return _snapshot(asset)


def _correlation(env: dict[str, Any]) -> dict[str, str]:
    correlation = env.get("correlation_context")
    if not isinstance(correlation, dict):
        return {}
    fields = (
        "request_id",
        "application_id",
        "execution_namespace",
        "application_release_id",
        "turn_id",
        "assistant_message_id",
        "tool_call_id",
        "plan_step_key",
    )
    return {
        field: value
        for field in fields
        if isinstance((value := correlation.get(field)), str) and value
    }


def record(resolved: dict[str, Any], outcome: dict[str, Any], task_id: str) -> dict[str, Any]:
    env = resolved["envelope"]
    asset = resolved["asset"]
    execution_id = outcome.get("execution_id") or new_id("exe")
    evidence_id = new_id("evd")
    c2_receipts = _c2_receipts(outcome)
    mapping_revision = _unique_receipt_value(c2_receipts, "mapping_revision", int)
    scope_ref = _unique_receipt_value(c2_receipts, "scope_ref", str)
    c2_value = outcome.get("c2") or None
    if len(c2_receipts) == 1:
        c2_value = c2_receipts[0]
    elif c2_receipts:
        c2_value = c2_receipts

    evidence = {
        "evidence_id": evidence_id,
        "execution_id": execution_id,
        "task_id": task_id,
        "executed_at": _now(),
        "capability": {"type": env.get("capability_type") or "UNKNOWN",
                       "version": outcome.get("capability_version", "1.0.0")},
        "asset": {"id": asset["id"], "version": asset["version"],
                      "kind": resolved["asset_kind"], "digest": asset.get("digest"),
                      "mapping_id": asset.get("mapping_id"),
                      "b2_object_id": asset.get("b2_object_id"),
                      "handler_ref": asset.get("handler_ref"),
                      "professional_ref": asset.get("professional_ref"),
                      "activation_revision": asset.get("activation_revision")},
        "provider": (outcome.get("steps") or [{}])[0].get("adapter") if outcome.get("steps") else None,
        "config_ref": asset.get("runtime_config_version"),
        "mapping_id": asset.get("mapping_id"),
        "compatibility_proof": asset.get("compatibility_proof"),
        "scope_ref": (scope_ref or asset.get("scope_ref")
                      or (outcome.get("c2") or {}).get("scope_ref")),
        "query_digest": _digest(env.get("payload")),
        "plan_ref": env.get("plan"),
        "plan_step_key": (env.get("correlation_context") or {}).get("plan_step_key")
        if isinstance(env.get("correlation_context"), dict) else None,
        "correlation": _correlation(env),
        "step_ref": env.get("step"),
        "mapping_version": (str(mapping_revision)
                            if mapping_revision is not None
                            else asset.get("mapping_version")),
        "mapping_revision": mapping_revision,
        "runtime_config_version": asset.get("runtime_config_version"),
        "principal": _mask_principal(env.get("principal_context")),
        "plan": _mask(outcome.get("plan") or outcome.get("steps") or []),
        "steps": _mask(outcome.get("steps") or []),
        "rules_applied": _mask(outcome.get("rules_applied") or []),
        "data_snapshot": _execution_snapshot(env, asset, outcome),
        "result_digest": _digest(outcome.get("data")),
        "obligations_applied": resolved.get("obligations") or [],
        "scope": {"policy_id": resolved.get("policy_id"),
                  "digest": _digest({
                      "principal": env.get("principal_context") or {},
                      "obligations": resolved.get("obligations") or [],
                  })},
        "c2": c2_value,
        "upstream": _upstream_block(env, outcome, asset),
    }
    store.save_evidence(evidence_id, execution_id, evidence, evidence["executed_at"])
    return {"evidence_id": evidence_id, "execution_id": execution_id}


def _upstream_block(env: dict[str, Any], outcome: dict[str, Any], asset: dict | None = None) -> dict[str, Any]:
    """记录这次执行引用了上游 A/B/C 的什么——联调时用来对账。"""
    from .fg_context import authorization
    from .fg_support import downstream_integrated
    from .replenishment_service import GOVERNED_RULE_REF, NETTED_RULE_REF, REPLENISHMENT_RULE_REFS
    steps = outcome.get("steps") or []
    if steps and steps[0].get("reviewed"):
        return {"source": "B2_REVIEWED", "receipt": steps[0]["reviewed"]}
    if steps and steps[0].get("facts"):
        return {"source": "GOVERNED_C2_FACTS", "receipt": steps[0]["facts"]}
    if env.get("capability_type") == "GRAPH_QUERY":
        if steps and steps[0].get("c1_graph"):
            return {"source": "GOVERNED_C1_GRAPH", "receipt": steps[0]["c1_graph"]}
        if steps:
            return {"source": "DEMO_GRAPH"}
        return {"source": "GRAPH_NOT_READ"}
    detail = (outcome.get("data") or {}).get("detail")
    rule_ref = (env.get("payload") or {}).get("rule_ref")
    if (isinstance(detail, dict) and detail.get("c2_receipts")
            and rule_ref in REPLENISHMENT_RULE_REFS):
        return {"source": "GOVERNED_C2", "package": "订单、物料清单及可用库存"}
    if (isinstance(detail, dict) and detail.get("c2_receipts") and rule_ref == NETTED_RULE_REF):
        return {"source": "GOVERNED_SYNTHETIC_C2",
                "package": "受权订单、物料清单、可用库存及合成替代资格（仅验收）"}
    if rule_ref in (GOVERNED_RULE_REF, NETTED_RULE_REF):
        return {"source": "C2_FACTS_NOT_VERIFIED"}
    if env.get("capability_type") == "RELATIONAL_SEMANTIC_QUERY" and (asset or {}).get("from_a4"):
        ref = asset.get("config_ref")
        receipt = outcome.get("c2")
        if (ref and isinstance(receipt, dict) and receipt.get("config") == ref
                and receipt.get("scope_ref") and receipt.get("call_id")):
            return {"source": "GOVERNED_C2", "package": "受权语义关系查询"}
        return {"source": "C2_FACTS_NOT_VERIFIED"}
    if authorization.get() is not None and not downstream_integrated():
        return {
            "source": "EXPLICIT_REQUEST_INPUT",
            "c1_tables": [],
            "note": "No A/B/C integration in F/G rules-only mode",
        }
    from . import scenario as scn
    from . import upstream

    refs: list[str] = []
    for s in steps:
        refs.extend(upstream.b2_refs(s.get("ref")))
    tables = sorted({s["table"].split(":")[-1] for s in steps if s.get("table")})
    entity = (env.get("payload") or {}).get("entity_type") or \
             (env.get("payload") or {}).get("entity")
    ref = (env.get("payload") or {}).get("metric_ref")
    if not entity and ref in upstream.METRIC_SOURCE:
        entity, table = upstream.METRIC_SOURCE[ref]
        tables = sorted(set(tables) | {table})
    if not entity and rule_ref in upstream.RULE_SOURCE:
        entity, related = upstream.RULE_SOURCE[rule_ref]
        tables = sorted(set(tables) | set(related))
    return {
        "source": scn.source(),
        "b1_class": upstream.B1_CLASS.get(entity or ""),
        "c1_tables": tables,
        "b2_assets": sorted(set(refs)),
        "package": "B1 v1.1 / B2 / B3 / create-database.sql",
    }


def audit(event: dict[str, Any]) -> None:
    from .adapters import FileAuditAdapter
    FileAuditAdapter().emit(event)
    _ = DATA_DIR


def purge(days: int | None = None) -> dict[str, Any]:
    """按留存期清理证据。返回删除条数与阈值时间。"""
    days = evidence_retain_days() if days is None else days
    if type(days) is not int or not 0 <= days <= 3650:
        raise ValueError("retention days must be an integer from 0 to 3650")
    cutoff = (
        datetime.now(timezone.utc) - timedelta(days=days)
    ).isoformat(timespec="seconds")
    removed = store.purge_evidence_before(cutoff)
    audit({"event": "evidence.purged", "days": days, "cutoff": cutoff, "removed": removed,
           "at": _now()})
    return {"retain_days": days, "cutoff": cutoff, "removed": removed}
