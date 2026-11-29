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

# 证据里默认要脱敏的字段（按 key 名匹配，递归）
MASK_FIELDS = {f.strip().lower() for f in os.getenv(
    "DE_MASK_FIELDS", "customer,customerName,phone,email,idCard,address"
).split(",") if f.strip()}
RETAIN_DAYS = int(os.getenv("DE_EVIDENCE_RETAIN_DAYS", "30"))


def _mask(value: Any, key: str = "") -> Any:
    """递归脱敏：命中字段名的字符串只保留首尾。"""
    if isinstance(value, dict):
        return {k: _mask(v, k) for k, v in value.items()}
    if isinstance(value, list):
        return [_mask(v, key) for v in value]
    if isinstance(value, str) and key and key.lower() in MASK_FIELDS:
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
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _digest(obj: Any) -> str:
    """完整 sha256（64 hex）。此前截断成 32 hex，与字段名承诺不符。"""
    raw = json.dumps(obj, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def _snapshot(asset: dict[str, Any]) -> dict[str, Any]:
    """数据时点：资产自己的 data_as_of 优先，缺失时回落到全局快照时间。"""
    as_of = asset.get("data_as_of")
    source = asset.get("data_source")
    if not as_of:
        # 资产自己的时点缺失时，用同批数据里任意一个资产的时点（同一份快照）
        try:
            meta = json.loads((DATA_DIR / "assets.json").read_text(encoding="utf-8"))
            for v in meta.values():
                if isinstance(v, dict) and v.get("data_as_of"):
                    as_of = v["data_as_of"]
                    source = source or v.get("data_source")
                    break
        except Exception:  # noqa: BLE001
            pass
    return {"as_of": as_of, "source": source}


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def record(resolved: dict[str, Any], outcome: dict[str, Any], task_id: str) -> dict[str, Any]:
    env = resolved["envelope"]
    asset = resolved["asset"]
    execution_id = outcome.get("execution_id") or new_id("exe")
    evidence_id = new_id("evd")

    evidence = {
        "evidence_id": evidence_id,
        "execution_id": execution_id,
        "task_id": task_id,
        "executed_at": _now(),
        "capability": {"type": env.get("capability_type") or "UNKNOWN",
                       "version": outcome.get("capability_version", "1.0.0")},
        "asset": {"id": asset["id"], "version": asset["version"], "kind": resolved["asset_kind"]},
        "mapping_version": asset.get("mapping_version"),
        "runtime_config_version": asset.get("runtime_config_version"),
        "principal": _mask_principal(env.get("principal_context")),
        "plan": outcome.get("plan") or outcome.get("steps") or [],
        "steps": _mask(outcome.get("steps") or []),
        "rules_applied": _mask(outcome.get("rules_applied") or []),
        "data_snapshot": _snapshot(asset),
        "result_digest": _digest(outcome.get("data")),
        "obligations_applied": resolved.get("obligations") or [],
        "upstream": _upstream_block(env, outcome),
    }
    store.save_evidence(evidence_id, execution_id, evidence, evidence["executed_at"])
    return {"evidence_id": evidence_id, "execution_id": execution_id}


def _upstream_block(env: dict[str, Any], outcome: dict[str, Any]) -> dict[str, Any]:
    """记录这次执行引用了上游 A/B/C 的什么——联调时用来对账。"""
    from .fg_context import authorization
    from .fg_support import downstream_integrated
    if authorization.get() is not None and not downstream_integrated():
        return {
            "source": "EXPLICIT_REQUEST_INPUT",
            "c1_tables": [],
            "note": "No A/B/C integration in F/G rules-only mode",
        }
    from . import scenario as scn
    from . import upstream

    steps = outcome.get("steps") or []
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
    rule_ref = (env.get("payload") or {}).get("rule_ref")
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
    days = days if days is not None else RETAIN_DAYS
    cutoff = (datetime.now(timezone.utc).astimezone()
              - timedelta(days=days)).isoformat(timespec="seconds")
    removed = store.purge_evidence_before(cutoff)
    audit({"event": "evidence.purged", "days": days, "cutoff": cutoff, "removed": removed,
           "at": _now()})
    return {"retain_days": days, "cutoff": cutoff, "removed": removed}
