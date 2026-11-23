"""F/G integration helpers: catalog, capabilities, paging, evidence projection."""
from __future__ import annotations

import json
import math
import os
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from . import e, store
from .errors import DeError

RULE_INPUTS = {
    "rule.moq.min_batch": {"qty", "min_batch"},
    "rule.capacity.overload": {"load", "capacity"},
    "rule.atp.can_commit": {"qty", "available", "earliest", "requested_date"},
}

# F/G 验证集资产摘要（与 mockae 对齐，供 discover/context/validate 使用）
FG_ASSET_CATALOG: list[dict[str, Any]] = [
    {
        "asset_id": "inventory-policy",
        "asset_type": "KNOWLEDGE",
        "name": "渠道库存管理制度",
        "summary": "库存口径、来源与业务边界",
        "effective_version": "v1",
    },
    {
        "asset_id": "chip-gap-metric",
        "asset_type": "METRIC",
        "name": "物料原始缺口",
        "summary": "需求减去当前可用量，不纳入替代料及后续到货",
        "effective_version": "v1",
    },
]

FG_BRIDGE_ASSETS: dict[str, dict[str, Any]] = {
    "inventory-policy": {
        "id": "inventory-policy",
        "kind": "KNOWLEDGE",
        "version": "v1",
        "status": "EFFECTIVE",
        "label": "渠道库存管理制度",
        "mapping_version": "fg-bridge-v1",
        "runtime_config_version": "fg-v1",
        "data_as_of": "2026-04-02T08:00:00+08:00",
        "data_source": "FG_VALIDATION",
    },
    "chip-gap-metric": {
        "id": "chip-gap-metric",
        "kind": "METRIC",
        "version": "v1",
        "status": "EFFECTIVE",
        "label": "物料原始缺口",
        "mapping_version": "fg-bridge-v1",
        "runtime_config_version": "fg-v1",
        "data_as_of": "2026-04-02T08:00:00+08:00",
        "data_source": "FG_VALIDATION",
    },
}

_CONTEXT_RECEIPTS: dict[str, dict[str, Any]] = {}


def downstream_mode() -> str:
    return os.getenv("DE_FG_DOWNSTREAM", "rules").strip().lower()


def downstream_integrated() -> bool:
    return downstream_mode() == "integrated"


def ensure_data_plane() -> None:
    from .config import DATA_DIR

    if downstream_integrated():
        from . import bootstrap

        bootstrap.ensure()
        return
    assets_file = DATA_DIR / "assets.json"
    existing: dict[str, Any] = {}
    if assets_file.exists():
        existing = json.loads(assets_file.read_text(encoding="utf-8"))
    merged = {**FG_BRIDGE_ASSETS, **existing}
    assets_file.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")


def invocation_purpose(path: str, header: str) -> str:
    if path.endswith("/evidence"):
        return "evidence_read"
    if path.endswith("/references/validate") or path.endswith("/services/discover"):
        return "application_configuration"
    if "/assets/" in path:
        if header in ("application_configuration", "application_turn"):
            return header
        return "application_configuration"
    if "service-executions" in path or path.endswith("/executions"):
        return "application_turn"
    return header or "application_configuration"


def paginate(rows: list[Any], body: dict[str, Any]) -> dict[str, Any]:
    limit = int(body.get("limit") or 20)
    if limit < 1 or limit > 100:
        raise DeError("INVALID_REQUEST", "limit must be between 1 and 100")
    start = 0
    cursor = body.get("cursor")
    if cursor is not None and cursor != "":
        try:
            start = int(cursor)
        except (TypeError, ValueError) as exc:
            raise DeError("INVALID_REQUEST", "Invalid pagination cursor") from exc
        if start < 0:
            raise DeError("INVALID_REQUEST", "Invalid pagination cursor")
    if start > len(rows):
        start = len(rows)
    end = min(start + limit, len(rows))
    next_cursor = str(end) if end < len(rows) else None
    return {"items": rows[start:end], "next_cursor": next_cursor}


def rule_only(capability: str, payload: dict[str, Any]) -> None:
    fields = RULE_INPUTS.get(payload.get("rule_ref"))
    if capability != "BASIC_RULE" or fields is None:
        raise DeError(
            "CAPABILITY_UNAVAILABLE",
            "Downstream data integration is disabled; no Mock fallback",
        )
    inputs = payload.get("inputs")
    if not isinstance(inputs, dict) or any(inputs.get(k) is None for k in fields):
        raise DeError("INVALID_REQUEST", "Explicit rule inputs are required")
    for field in fields - {"earliest", "requested_date"}:
        value = inputs[field]
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            or value < 0
        ):
            raise DeError("INVALID_REQUEST", "Rule numeric inputs must be finite and non-negative")


def guard_capability(capability: str, payload: dict[str, Any]) -> None:
    if downstream_integrated():
        return
    rule_only(capability, payload)


def service_steps_allowed(definition: dict[str, Any]) -> None:
    if downstream_integrated():
        return
    for step in definition.get("steps", []):
        if step.get("type") == "TRANSFORM":
            continue
        cap = "BASIC_RULE" if step.get("type") == "RULE" else step.get("capability_type")
        ref_rule = step.get("rule_ref") or (step.get("payload") or {}).get("rule_ref")
        if cap != "BASIC_RULE" or ref_rule not in RULE_INPUTS:
            raise DeError(
                "CAPABILITY_UNAVAILABLE",
                "Service requires downstream modules outside this integration",
            )


def asset_context_items(asset_id: str, level: str) -> dict[str, Any]:
    if asset_id == "inventory-policy":
        readiness = "NOT_APPLICABLE"
        definition = "库存可用量口径需核对在途与占用；分析不等于交期承诺。"
    elif asset_id == "chip-gap-metric":
        readiness = "READY"
        definition = "原始缺口=max(生产需求×单位用量×损耗系数−当前可用量,0)"
    else:
        raise DeError("ASSET_UNAVAILABLE", "Asset not in F/G catalog")
    return {
        "asset_id": asset_id,
        "resolved_version": "v1",
        "professional_content": {
            "definition": definition,
            "as_of": "2026-04-02",
        },
        "execution_readiness": readiness,
        "usage_constraints": ["不承诺交期；不纳入替代料与后续到货"],
        "related_refs": [],
        "level": level,
    }


def issue_context_receipt(auth_principal: dict[str, Any], versions: dict[str, str], level: str) -> str:
    receipt = "ctx_" + uuid.uuid4().hex[:16]
    _CONTEXT_RECEIPTS[receipt] = {
        "principal": auth_principal,
        "versions": versions,
        "level": level,
        "expires": datetime.now(timezone.utc) + timedelta(minutes=5),
    }
    return receipt


def validate_references(auth, refs: list[dict[str, Any]], revision: str, purpose: str) -> dict[str, Any]:
    if not refs or purpose != "APPLICATION_RELEASE" or not revision:
        raise DeError("INVALID_REQUEST", "Invalid reference validation request")
    status = "PASS"
    items: list[dict[str, Any]] = []
    fg_assets = {a["asset_id"]: a["effective_version"] for a in FG_ASSET_CATALOG}
    published = {
        (s["service_id"], s["version"])
        for s in e.catalog()
        if s.get("status") == "PUBLISHED"
    }
    for ref in refs:
        kind = ref.get("kind")
        rid = ref.get("id")
        version = ref.get("version")
        valid = False
        if kind == "ASSET" and rid in fg_assets and version == fg_assets[rid]:
            valid = True
        if kind == "SERVICE" and (rid, version) in published:
            valid = True
        st = "VALID" if valid else "VERSION_INCOMPATIBLE"
        if not valid:
            status = "BLOCKED"
        try:
            auth.check(kind or "ASSET", rid or "", "reference.validate")
        except DeError:
            st = "DENIED"
            status = "BLOCKED"
        row = {"kind": kind, "id": rid, "version": version}
        if ref.get("contract_revision"):
            row["contract_revision"] = ref["contract_revision"]
        items.append({"reference": row, "status": st})
    return {
        "validation_id": uuid.uuid4().hex[:24],
        "draft_revision": revision,
        "valid_until": (datetime.now(timezone.utc) + timedelta(minutes=5)).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        ),
        "status": status,
        "items": items,
    }


def _principal_matches(task_envelope: dict[str, Any], auth_principal: dict[str, Any]) -> bool:
    pc = task_envelope.get("principal_context") or {}
    app_id = auth_principal.get("application_id") or ""
    if app_id and pc.get("application_id") not in ("", app_id):
        if pc.get("application_id") != app_id:
            return False
    if str(pc.get("user_id", "")) and str(auth_principal.get("actor_user_id", "")):
        if pc["user_id"] != auth_principal["actor_user_id"]:
            return False
    return True


def evidence_response(execution_id: str, auth_principal: dict[str, Any]) -> dict[str, Any]:
    auth_id = auth_principal.get("actor_user_id", "")
    evidence = store.get_evidence_by_execution(execution_id)
    if not evidence:
        raise DeError("ASSET_UNAVAILABLE", "Evidence not available")
    task = store.get_task_by_execution(execution_id)
    if task:
        env = json.loads(task["envelope"])
        if not _principal_matches(env, auth_principal):
            raise DeError("AUTHORIZATION_DENIED", "Execution not owned by delegate")
    execution = store.get_execution(execution_id)
    status = (execution or {}).get("status") or evidence.get("status") or "SUCCESS"
    if isinstance(status, str):
        status = status.upper()
    deps: list[dict[str, Any]] = []
    asset = evidence.get("asset") or {}
    if asset.get("id"):
        deps.append(
            {
                "type": "ASSET",
                "id": asset["id"],
                "version": asset.get("version", "v1"),
            }
        )
    upstream = evidence.get("upstream") or {}
    result_digest = evidence.get("result_digest", "")
    return {
        "execution_id": execution_id,
        "status": status if status in ("SUCCESS", "EMPTY", "PARTIAL", "FAILED") else "SUCCESS",
        "actual_dependencies": deps,
        "source_references": [
            {
                "source": upstream.get("source", "ontoexec"),
                "package": upstream.get("package", "D/E execution evidence"),
                "as_of": upstream.get("b1_class") or evidence.get("executed_at"),
            }
        ],
        "calculation_basis": {
            "steps": evidence.get("steps") or evidence.get("plan") or [],
            "rules_applied": evidence.get("rules_applied") or [],
            "result_digest": result_digest,
            "limitations": [
                "证据来自 D/E 平台库；不等同于 G2 审计回传",
            ],
        },
        "redactions": list(evidence.get("redactions") or []),
    }