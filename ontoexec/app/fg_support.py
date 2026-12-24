"""F/G integration helpers: catalog, capabilities, paging, evidence projection."""
from __future__ import annotations

import math
import os
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from jsonschema import Draft7Validator

from . import e, store
from .errors import DeError
from .fg_json_store import loads_json, read_json, write_json
from .replenishment_service import (
    GOVERNED_RULE_REF, LABELS, NETTED_RULE_REF, ORDER_ID_PATTERN, REPLENISHMENT_RULE_REFS,
)

RULE_INPUTS = {
    "rule.moq.min_batch": {"qty", "min_batch"},
    "rule.capacity.overload": {"load", "capacity"},
    "rule.atp.can_commit": {"qty", "available", "earliest", "requested_date"},
    "rule.fg.so1002_replenishment": {"order_id", "target_quantity"},
}
RULE_STRING_FIELDS = {
    "rule.fg.so1002_replenishment": {"order_id"},
}
REAL_SHORTAGE_METRIC_ASSET_ID = "6e06968946e1884650d4a753851ec88d"
VALIDATION_RULE_ASSET_ID = "b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2"

# D/E-only local validation data. This file is never exposed as an asset
# catalog and is not an A/B/C compatibility path.
DE_VALIDATION_ASSETS: dict[str, dict[str, Any]] = {
    "inventory-policy": {
        "id": "inventory-policy",
        "kind": "KNOWLEDGE",
        "version": "v1",
        "status": "EFFECTIVE",
        "label": "渠道库存管理制度",
        "mapping_version": "d-e-validation-v1",
        "runtime_config_version": "d-e-validation-v1",
        "data_source": "D_E_VALIDATION_FIXTURE",
    },
    "chip-gap-metric": {
        "id": "chip-gap-metric",
        "kind": "METRIC",
        "version": "v1",
        "status": "EFFECTIVE",
        "label": "物料原始缺口",
        "mapping_version": "d-e-validation-v1",
        "runtime_config_version": "d-e-validation-v1",
        "data_source": "D_E_VALIDATION_FIXTURE",
    },
    VALIDATION_RULE_ASSET_ID: {
        "id": VALIDATION_RULE_ASSET_ID,
        "kind": "B2_RULE",
        "version": "v1",
        "status": "EFFECTIVE",
        "label": "SO1002 补货缺口规则",
        "b2_object_id": "rule.fg.so1002_replenishment",
        "handler_ref": "rule.fg.so1002_replenishment",
        "digest": "a" * 64,
        "mapping_version": "d-e-validation-v1",
        "runtime_config_version": "d-e-validation-v1",
        "data_source": "D_E_VALIDATION_FIXTURE",
    },
}

DISCOVER_SERVICES_REQUEST = Draft7Validator({
    "type": "object",
    "properties": {
        "query": {"type": "string", "maxLength": 256},
        "channel": {"type": "string", "const": "INTERNAL_APPLICATION"},
        "limit": {"type": "integer", "minimum": 1, "maximum": 100},
        "cursor": {
            "anyOf": [
                {"type": "string", "minLength": 1, "maxLength": 2048},
                {"type": "null"},
            ]
        },
    },
    "required": ["channel"],
    "additionalProperties": False,
})

SERVICE_EXECUTION_REQUEST = Draft7Validator({
    "type": "object",
    "properties": {
        "service_ref": {
            "type": "object",
            "properties": {
                "service_id": {"type": "string", "minLength": 1, "maxLength": 128},
                "version": {"type": "string", "minLength": 1, "maxLength": 128},
            },
            "required": ["service_id", "version"],
            "additionalProperties": False,
        },
        "channel": {"type": "string", "const": "INTERNAL_APPLICATION"},
        "arguments": {"type": "object"},
        "execution_options": {
            "type": "object",
            "properties": {
                "max_rows": {"type": "integer", "minimum": 1, "maximum": 1000},
                "limit": {"type": "integer", "minimum": 1, "maximum": 1000},
                "timeout_ms": {"type": "integer", "minimum": 100},
            },
            "additionalProperties": False,
        },
        "plan": {
            "type": "object",
            "properties": {
                "plan_id": {"type": "string", "minLength": 1, "maxLength": 128},
                "revision": {"type": "integer", "minimum": 1},
            },
            "required": ["plan_id"],
            "additionalProperties": False,
        },
        "step": {
            "type": "object",
            "properties": {
                "step_id": {"type": "string", "minLength": 1, "maxLength": 128},
                "index": {"type": "integer", "minimum": 1},
            },
            "required": ["step_id"],
            "additionalProperties": False,
        },
        "correlation_context": {
            "type": "object",
            "properties": {
                "turn_id": {"type": "string", "minLength": 1, "maxLength": 128},
                "application_release_id": {
                    "type": "string",
                    "minLength": 1,
                    "maxLength": 128,
                },
                "assistant_message_id": {
                    "type": "string",
                    "minLength": 1,
                    "maxLength": 128,
                },
                "tool_call_id": {"type": "string", "minLength": 1, "maxLength": 128},
                "plan_step_key": {
                    "type": "string",
                    "minLength": 1,
                    "maxLength": 128,
                    "pattern": "^[A-Za-z0-9._:-]+$",
                },
            },
            "required": [
                "turn_id",
                "application_release_id",
                "assistant_message_id",
                "tool_call_id",
            ],
            "additionalProperties": False,
        },
        "principal_context": {
            "type": "object",
            "properties": {
                "tenant_id": {"type": "string", "pattern": "^[1-9][0-9]{0,19}$"},
                "actor_user_id": {"type": "string", "minLength": 1, "maxLength": 128},
                "application_id": {"type": "string", "minLength": 1, "maxLength": 128},
                "application_release_id": {"type": "string", "minLength": 1, "maxLength": 128},
                "turn_id": {"type": "string", "minLength": 1, "maxLength": 128},
                "purpose": {"type": "string", "minLength": 1, "maxLength": 128},
            },
            "required": ["tenant_id", "actor_user_id", "application_id"],
            "additionalProperties": False,
        },
    },
    "required": ["service_ref", "channel", "arguments", "correlation_context"],
    "additionalProperties": False,
})

REFERENCE_VALIDATION_REQUEST = Draft7Validator({
    "type": "object",
    "properties": {
        "references": {
            "type": "array",
            "minItems": 1,
            "maxItems": 100,
            "items": {
                "type": "object",
                "properties": {
                    "kind": {"type": "string", "enum": ["ASSET", "SERVICE"]},
                    "id": {"type": "string", "minLength": 1, "maxLength": 128},
                    "version": {"type": "string", "minLength": 1, "maxLength": 128},
                    "contract_revision": {
                        "type": "string",
                        "minLength": 1,
                        "maxLength": 128,
                    },
                },
                "required": ["kind", "id", "version"],
                "additionalProperties": False,
            },
        },
        "draft_revision": {"type": "string", "minLength": 1, "maxLength": 128},
        "purpose": {"type": "string", "const": "APPLICATION_RELEASE"},
    },
    "required": ["references", "draft_revision", "purpose"],
    "additionalProperties": False,
})

CANCEL_REQUEST = Draft7Validator({
    "type": "object",
    "properties": {
        "reason": {"type": "string", "minLength": 1, "maxLength": 256},
        # Current Go stop sends these two trace fields. The frozen v0.3 schema
        # only declares reason; accepting the existing pair avoids breaking that
        # caller while still rejecting arbitrary extension fields.
        "session_id": {"type": "string", "minLength": 1, "maxLength": 128},
        "message_id": {"type": "string", "minLength": 1, "maxLength": 128},
    },
    "required": ["reason"],
    "additionalProperties": False,
    "dependencies": {
        "session_id": ["message_id"],
        "message_id": ["session_id"],
    },
})

EXECUTION_LOOKUP_REQUEST = Draft7Validator({
    "type": "object",
    "properties": {
        "operation": {
            "type": "string",
            "enum": ["DIRECT_EXECUTION", "SERVICE_EXECUTION"],
        },
        "idempotency_key": {
            "type": "string",
            "minLength": 1,
            "maxLength": 256,
        },
        "request_digest": {
            "type": "string",
            "pattern": "^sha256:[0-9a-f]{64}$",
        },
        "async_task_id": {
            "type": "string",
            "pattern": "^atask_[0-9a-f]{24}$",
        },
        # Documented compatibility hints are accepted and validated but are not
        # used for ordinary lookup authorization or result selection.
        "execution_id": {
            "type": "string",
            "minLength": 1,
            "maxLength": 128,
        },
        "service_execution_id": {
            "type": "string",
            "minLength": 1,
            "maxLength": 128,
        },
    },
    "required": ["operation", "idempotency_key", "request_digest"],
    "additionalProperties": False,
})

EXECUTION_REQUEST = Draft7Validator({
    "type": "object",
    "properties": {
        "capability_type": {
            "type": "string",
            "enum": ["RELATIONAL_SEMANTIC_QUERY", "BASIC_METRIC", "BASIC_RULE", "GRAPH_QUERY"],
        },
        "target": {
            "type": "object",
            "properties": {
                "asset_id": {"type": "string", "minLength": 1, "maxLength": 128},
            },
            "required": ["asset_id"],
            "additionalProperties": False,
        },
        "payload": {"type": "object"},
        "execution_options": {
            "type": "object",
            "properties": {
                "max_rows": {"type": "integer", "minimum": 1, "maximum": 1000},
                "limit": {"type": "integer", "minimum": 1, "maximum": 1000},
                "timeout_ms": {"type": "integer", "minimum": 100},
            },
            "additionalProperties": False,
        },
        "correlation_context": {
            "type": "object",
            "properties": {
                "request_id": {"type": "string", "minLength": 1, "maxLength": 128},
                "turn_id": {"type": "string", "minLength": 1, "maxLength": 128},
                "application_release_id": {
                    "type": "string",
                    "minLength": 1,
                    "maxLength": 128,
                },
                "assistant_message_id": {
                    "type": "string",
                    "minLength": 1,
                    "maxLength": 128,
                },
                "tool_call_id": {"type": "string", "minLength": 1, "maxLength": 128},
            },
            "additionalProperties": False,
        },
        "principal_context": {
            "type": "object",
            "properties": {
                "tenant_id": {"type": "string", "pattern": "^[1-9][0-9]{0,19}$"},
                "actor_user_id": {"type": "string", "minLength": 1, "maxLength": 128},
                "application_id": {"type": "string", "minLength": 1, "maxLength": 128},
                "application_release_id": {"type": "string", "minLength": 1, "maxLength": 128},
                "turn_id": {"type": "string", "minLength": 1, "maxLength": 128},
                "purpose": {"type": "string", "minLength": 1, "maxLength": 128},
            },
            "required": ["tenant_id", "actor_user_id", "application_id"],
            "additionalProperties": False,
        },
    },
    "required": [
        "capability_type",
        "target",
        "payload",
        "correlation_context",
        "principal_context",
    ],
    "additionalProperties": False,
    "allOf": [
        {
            "if": {
                "properties": {
                    "capability_type": {"const": "BASIC_METRIC"}
                }
            },
            "then": {
                "properties": {
                    "payload": {
                        "type": "object",
                        "properties": {
                            "parameters": {
                                "type": "object",
                                "maxProperties": 64,
                                "additionalProperties": {
                                    "type": [
                                        "string",
                                        "number",
                                        "integer",
                                        "boolean",
                                        "null",
                                    ]
                                },
                            },
                            "dimensions": {
                                "type": "array",
                                "items": {
                                    "type": "string",
                                    "minLength": 1,
                                    "maxLength": 128,
                                },
                            },
                            "filters": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "property": {
                                            "type": "string",
                                            "minLength": 1,
                                            "maxLength": 128,
                                        },
                                        "operator": {
                                            "type": "string",
                                            "enum": ["eq", "in"],
                                        },
                                        "value": {
                                            "anyOf": [
                                                {
                                                    "type": [
                                                        "string",
                                                        "number",
                                                        "integer",
                                                        "boolean",
                                                        "null",
                                                    ]
                                                },
                                                {
                                                    "type": "array",
                                                    "items": {
                                                        "type": [
                                                            "string",
                                                            "number",
                                                            "integer",
                                                            "boolean",
                                                            "null",
                                                        ]
                                                    },
                                                },
                                            ]
                                        },
                                    },
                                    "required": ["property", "operator", "value"],
                                    "additionalProperties": False,
                                    "allOf": [
                                        {
                                            "if": {
                                                "properties": {
                                                    "operator": {"const": "in"}
                                                }
                                            },
                                            "then": {
                                                "properties": {
                                                    "value": {
                                                        "type": "array",
                                                        "items": {
                                                            "type": [
                                                                "string",
                                                                "number",
                                                                "integer",
                                                                "boolean",
                                                                "null",
                                                            ]
                                                        },
                                                    }
                                                }
                                            },
                                        },
                                        {
                                            "if": {
                                                "properties": {
                                                    "operator": {"const": "eq"}
                                                }
                                            },
                                            "then": {
                                                "properties": {
                                                    "value": {
                                                        "type": [
                                                            "string",
                                                            "number",
                                                            "integer",
                                                            "boolean",
                                                            "null",
                                                        ]
                                                    }
                                                }
                                            },
                                        },
                                    ],
                                },
                            },
                        },
                        "required": ["parameters"],
                        "additionalProperties": False,
                    }
                }
            },
        },
        {
            "if": {
                "properties": {
                    "capability_type": {"const": "BASIC_RULE"}
                }
            },
            "then": {
                "properties": {
                    "payload": {
                        "type": "object",
                        "properties": {
                            "rule_ref": {
                                "type": "string",
                                "minLength": 6,
                                "maxLength": 128,
                                "pattern": "^rule\\.",
                            },
                            "inputs": {
                                "type": "object",
                                "maxProperties": 64,
                                "additionalProperties": {
                                    "type": [
                                        "string",
                                        "number",
                                        "integer",
                                        "boolean",
                                        "null",
                                    ]
                                },
                            },
                        },
                        "required": ["inputs"],
                        "additionalProperties": False,
                    }
                }
            },
        },
    ],
})


def downstream_mode() -> str:
    return os.getenv("DE_FG_DOWNSTREAM", "rules").strip().lower()


def downstream_integrated() -> bool:
    return downstream_mode() == "integrated"


def service_correlation_request_id(idempotency_key: str) -> str:
    """Align D correlation.request_id with the HTTP Idempotency-Key for replay tracing."""
    key = (idempotency_key or "").strip()
    if not key:
        raise DeError("INVALID_REQUEST", "Idempotency-Key is required")
    if len(key) > 256:
        raise DeError("INVALID_REQUEST", "Idempotency-Key too long")
    return key


def validate_correlation_binding(
    principal: dict[str, Any],
    correlation: dict[str, Any] | None,
) -> None:
    """Reject caller correlation values that contradict trusted delegation."""
    if not isinstance(correlation, dict):
        return
    for field in ("turn_id", "application_release_id"):
        trusted = principal.get(field)
        supplied = correlation.get(field)
        if trusted and supplied != trusted:
            raise DeError(
                "AUTHORIZATION_DENIED",
                f"correlation_context.{field} does not match the delegate",
            )


def validate_principal_binding(
    principal: dict[str, Any],
    supplied: dict[str, Any] | None,
) -> None:
    """Reject a request body that changes the trusted delegated identity."""
    if supplied is None:
        return
    validate_principal_context(supplied)
    for field in (
        "tenant_id",
        "actor_user_id",
        "application_id",
        "application_release_id",
        "turn_id",
    ):
        trusted = principal.get(field)
        if trusted and supplied.get(field) != trusted:
            raise DeError(
                "AUTHORIZATION_DENIED",
                f"principal_context.{field} does not match the delegate",
            )


_TENANT_ID_PATTERN = re.compile(r"^[1-9][0-9]{0,19}$")
_MAX_TENANT_ID = 18446744073709551615


def validate_principal_context(principal: dict[str, Any]) -> None:
    """Validate the trusted identity fields used for owner isolation."""
    if not isinstance(principal, dict):
        raise DeError("AUTHENTICATION_REQUIRED", "Invalid principal context")
    tenant = principal.get("tenant_id")
    if (
        not isinstance(tenant, str)
        or not _TENANT_ID_PATTERN.fullmatch(tenant)
        or int(tenant) > _MAX_TENANT_ID
    ):
        raise DeError("AUTHENTICATION_REQUIRED", "Invalid tenant identity")
    actor = principal.get("actor_user_id")
    if not isinstance(actor, str) or not 1 <= len(actor) <= 128:
        raise DeError("AUTHENTICATION_REQUIRED", "Invalid actor identity")
    for field in (
        "application_id",
        "application_release_id",
        "turn_id",
    ):
        value = principal.get(field)
        if value is not None and (
            not isinstance(value, str) or not 1 <= len(value) <= 128
        ):
            raise DeError("AUTHENTICATION_REQUIRED", f"Invalid {field}")


def require_application_principal(principal: dict[str, Any]) -> None:
    validate_principal_context(principal)
    application_id = principal.get("application_id")
    if not isinstance(application_id, str) or not application_id:
        raise DeError(
            "AUTHORIZATION_DENIED",
            "Application identity is required for execution",
        )


def _decimal_hundredths(v: int) -> str:
    if v % 100 == 0:
        return str(v // 100)
    whole, frac = divmod(v, 100)
    s = f"{whole}.{frac:02d}".rstrip("0").rstrip(".")
    return s


def calculate_so1002_table(target_quantity: int) -> dict[str, Any]:
    """与 F/G mockae 验证集对齐的合成缺口表（非生产数据）。"""
    if type(target_quantity) is not int or target_quantity < 1 or target_quantity > 100_000:
        raise DeError("INVALID_REQUEST", "数量必须为1至100000的正整数")
    finished_available = 20
    production = max(target_quantity - finished_available, 0)
    rows: list[list[Any]] = []
    material_factors: dict[str, str] = {}
    for name, factor, available in (
        ("芯片", 102, 60),
        ("电路板", 101, 320),
        ("外壳", 100, 260),
        ("测试套件", 100, 220),
    ):
        material_factors[name] = _decimal_hundredths(factor)
        required = production * factor
        gap = max(required - available * 100, 0)
        rows.append(
            [name, _decimal_hundredths(required), str(available), _decimal_hundredths(gap)]
        )
    chip_required = production * 102
    chip_gap = max(chip_required - 6000, 0)
    summary = (
        f"SO1002目标数量{target_quantity}，成品可用{finished_available}，待产{production}。"
        f"芯片需求{_decimal_hundredths(chip_required)}，当前可用60，"
        f"原始缺口{_decimal_hundredths(chip_gap)}。"
    )
    return {
        "type": "TABLE",
        "columns": [
            {"name": "物料", "data_type": "STRING"},
            {"name": "需求量", "data_type": "DECIMAL"},
            {"name": "当前可用", "data_type": "DECIMAL"},
            {"name": "原始缺口", "data_type": "DECIMAL"},
        ],
        "rows": rows,
        "summary": summary,
        "calculation_inputs": {
            "target_quantity": target_quantity,
            "finished_available": finished_available,
            "production_quantity": production,
            "material_factors": material_factors,
        },
    }


def validate_service_arguments(defn: dict[str, Any], arguments: dict[str, Any]) -> None:
    """对 service-executions 入参做 input_schema 校验（与 FGX 契约一致）。"""
    schema = defn.get("input_schema") or {"type": "object"}
    args = arguments if isinstance(arguments, dict) else {}
    errs = sorted(Draft7Validator(schema).iter_errors(args), key=lambda e: list(e.path))
    if not errs:
        return
    first = errs[0]
    where = "/".join(str(p) for p in first.path) or "(root)"
    raise DeError(
        "INVALID_REQUEST",
        f"服务入参不符合契约 @ {where}: {first.message[:160]}",
        detail={"path": where},
    )


def evaluate_so1002_rule(inputs: dict[str, Any], ctx: dict[str, Any] | None = None) -> dict[str, Any]:
    order = inputs.get("order_id")
    qty = inputs.get("target_quantity")
    if order != "SO1002":
        raise DeError("INVALID_REQUEST", "验证集未包含该订单")
    if type(qty) is not int:
        raise DeError("INVALID_REQUEST", "数量必须为整数")
    if ((ctx or {}).get("asset", {}).get("config_ref", {}).get("key", {})
            .get("mapping_id") == "abc-val-replenishment"):
        from .replenishment_service import run

        return run(order, qty, ctx)
    table = calculate_so1002_table(qty)
    return {"value": True, "detail": table}


def _replenishment_asset() -> str:
    import os

    return os.getenv("DE_REPLENISHMENT_ASSET", VALIDATION_RULE_ASSET_ID)


FG_REPLENISHMENT_GAP_V11: dict[str, Any] = {
    "service_id": "replenishment-gap",
    "version": "v1.1",
    "kind": "SCENARIO",
    "purpose": "补货缺口分析",
    "input_schema": {
        "type": "object",
        "required": ["order_id", "target_quantity"],
        "additionalProperties": False,
        "properties": {
            "order_id": {"type": "string", "enum": ["SO1002"]},
            "target_quantity": {"type": "integer", "minimum": 1, "maximum": 100000},
        },
    },
    "output_schema": {"type": "object"},
    "dependencies": {
		"assets": [VALIDATION_RULE_ASSET_ID],
        "capabilities": ["BASIC_RULE"],
    },
    "constraints": {"max_steps": 4, "fail_policy": "FAIL_FAST"},
    "steps": [
        {
            "id": "gap-calculation",
            "type": "RULE",
            "rule_ref": "rule.fg.so1002_replenishment",
            "target_asset": _replenishment_asset(),
            "inputs": {
                "order_id": "$input.order_id",
                "target_quantity": "$input.target_quantity",
            },
            "output_as": "gap-calculation",
        }
    ],
    "output_mapping": {
        "summary": "$gap-calculation.detail.summary",
        "type": "$gap-calculation.detail.type",
        "columns": "$gap-calculation.detail.columns",
        "rows": "$gap-calculation.detail.rows",
    },
}


def governed_replenishment_definition(asset_id: str) -> dict[str, Any]:
    """Versioned, governed-only variant of the single-order shortage service."""
    from copy import deepcopy

    legacy = deepcopy(FG_REPLENISHMENT_GAP_V11)
    return {
        **legacy,
        "version": "v1.2",
        "input_schema": {
            **legacy["input_schema"],
            "properties": {
                **legacy["input_schema"]["properties"],
                "order_id": {"type": "string", "minLength": 1, "maxLength": 50,
                             "pattern": ORDER_ID_PATTERN},
            },
        },
        "dependencies": {"assets": [asset_id], "capabilities": ["BASIC_RULE"]},
        "steps": [{**legacy["steps"][0], "rule_ref": GOVERNED_RULE_REF,
                   "target_asset": asset_id}],
    }


def service_discovery_rows(auth, channel: str, query: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    q = (query or "").strip()
    effective_channel = channel or "INTERNAL_APPLICATION"
    for service in e.catalog():
        if service.get("status") != "PUBLISHED":
            continue
        sid = service["service_id"]
        version = service["version"]
        try:
            auth.check("SERVICE", sid, "service.discover")
        except DeError:
            continue
        if not store.released_on(sid, version, effective_channel):
            continue
        defn = store.get_service(sid, version) or {}
        purpose = defn.get("purpose") or service.get("purpose") or sid
        if q and q not in purpose and q not in sid and q not in "补货缺口":
            continue
        contract = "fg-bridge-v1"
        if sid == "replenishment-gap":
            contract = "gap-contract-v1.2" if version == "v1.2" else "gap-contract-v1"
        rows.append(
            {
                "service_id": sid,
                "service_version": version,
                "name": purpose,
                "service_kind": defn.get("kind", "SCENARIO"),
                "channel": effective_channel,
                "input_schema": defn.get("input_schema") or {"type": "object"},
                "output_schema": defn.get("output_schema") or {"type": "object"},
                "contract_revision": contract,
            }
        )
    return rows


def ensure_fg_validation_services() -> None:
    """注册 F/G 契约里的 replenishment-gap；ID 与 OntoExec svc.* 命名空间不同，不经 e.define 冻结。"""
    sid, ver, channel = "replenishment-gap", "v1.1", "INTERNAL_APPLICATION"
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if not store.get_service(sid, ver):
        store.save_service(FG_REPLENISHMENT_GAP_V11, now)
        store.set_service_status(sid, ver, "PUBLISHED")
    if not store.released_on(sid, ver, channel):
        store.save_release(sid, ver, channel, {"allow_roles": ["planner", "manager"]}, now)

    # Default/rules-only deployments retain the original fixture. A coordinated
    # integrated startup must explicitly opt into the new governed version.
    asset_id = os.getenv("DE_REPLENISHMENT_V12_ASSET", "").strip()
    if not asset_id or not downstream_integrated():
        return
    if not re.fullmatch(r"[0-9a-f]{32}", asset_id) or asset_id == VALIDATION_RULE_ASSET_ID:
        raise ValueError("DE_REPLENISHMENT_V12_ASSET must be a governed A4 asset ID")
    definition = governed_replenishment_definition(asset_id)
    version = definition["version"]
    existing = store.get_service_record(sid, version)
    if existing is None:
        store.save_service(definition, now)
    elif existing[0] != definition:
        raise ValueError("Existing replenishment-gap@v1.2 definition does not match configured asset")
    elif existing[1] == "RETIRED":
        return
    if not store.released_on(sid, version, channel):
        store.save_release(sid, version, channel, {"allow_roles": ["planner", "manager"]}, now)
    if existing is None or existing[1] != "PUBLISHED":
        store.set_service_status(sid, version, "PUBLISHED")


def ensure_data_plane() -> None:
    from .config import DATA_DIR

    if downstream_integrated():
        from . import bootstrap

        bootstrap.ensure()
    assets_file = DATA_DIR / "assets.json"
    existing: dict[str, Any] = read_json(assets_file) if assets_file.exists() else {}
    write_json(assets_file, {**DE_VALIDATION_ASSETS, **existing})
    ensure_fg_validation_services()


def invocation_purpose(path: str, header: str) -> str:
    if path.endswith("/evidence") or path.endswith("/evidence/graph"):
        return "evidence_read"
    if path.endswith("/services/discover") and header == "application_turn":
        return "application_turn"
    if path.endswith("/references/validate") or path.endswith("/services/discover"):
        return "application_configuration"
    if "/assets/" in path:
        if header in ("application_configuration", "application_turn"):
            return header
        return "application_configuration"
    if path.endswith("/cancel"):
        return "execution_cancel"
    if "execution-requests/lookup" in path:
        return "execution_recovery"
    if "/async-tasks/" in path:
        return "execution_recovery"
    if path.endswith("/async-tasks"):
        return "application_turn"
    if re.fullmatch(r"/internal/v1/service-executions/[^/]+", path):
        return (
            header
            if header in ("application_turn", "execution_recovery")
            else "execution_recovery"
        )
    if "service-executions" in path or path.endswith("/executions"):
        return "application_turn"
    return header or "application_configuration"


def paginate(rows: list[Any], body: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(body, dict):
        raise DeError("INVALID_REQUEST", "Pagination parameters must be an object")
    limit = body.get("limit", 20)
    if type(limit) is not int:
        raise DeError("INVALID_REQUEST", "limit must be an integer between 1 and 100")
    if limit < 1 or limit > 100:
        raise DeError("INVALID_REQUEST", "limit must be between 1 and 100")
    start = 0
    cursor = body.get("cursor")
    if cursor is not None:
        if not isinstance(cursor, str) or not 1 <= len(cursor) <= 2048:
            raise DeError("INVALID_REQUEST", "Invalid pagination cursor")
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


def validate_request_body(
    validator: Draft7Validator,
    body: Any,
    contract_name: str,
) -> None:
    """Reject a discovery request outside the frozen v0.3 request schema."""
    validate_finite_json_numbers(body)
    errs = sorted(validator.iter_errors(body), key=lambda e: list(e.path))
    if not errs:
        return
    first = errs[0]
    where = "/".join(str(p) for p in first.path) or "(root)"
    raise DeError(
        "INVALID_REQUEST",
        f"Request does not match {contract_name} @ {where}: {first.message[:160]}",
        detail={"path": where},
    )


def validate_finite_json_numbers(
    value: Any,
    path: str = "",
    depth: int = 0,
) -> None:
    if depth > 64:
        raise DeError(
            "INVALID_REQUEST",
            "JSON nesting exceeds 64 levels",
            detail={"path": (path or "(root)")[:256]},
        )
    if isinstance(value, float) and not math.isfinite(value):
        raise DeError(
            "INVALID_REQUEST",
            "JSON numbers must be finite",
            detail={"path": path or "(root)"},
        )
    if isinstance(value, dict):
        for key, item in value.items():
            validate_finite_json_numbers(
                item,
                f"{path}/{key}".lstrip("/"),
                depth + 1,
            )
    elif isinstance(value, list):
        for index, item in enumerate(value):
            validate_finite_json_numbers(
                item,
                f"{path}/{index}".lstrip("/"),
                depth + 1,
            )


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
    rule_ref = payload.get("rule_ref")
    strings = RULE_STRING_FIELDS.get(rule_ref, set())
    for field in fields - {"earliest", "requested_date"}:
        value = inputs[field]
        if field in strings:
            if not isinstance(value, str) or not value.strip():
                raise DeError("INVALID_REQUEST", "Explicit rule inputs are required")
            continue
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




def validate_references(
    auth,
    refs: list[dict[str, Any]],
    revision: str,
    purpose: str,
    resolver=None,
) -> dict[str, Any]:
    request = {
        "references": refs,
        "draft_revision": revision,
        "purpose": purpose,
    }
    validate_request_body(
        REFERENCE_VALIDATION_REQUEST,
        request,
        "ReferenceValidationRequest",
    )
    status = "PASS"
    items: list[dict[str, Any]] = []
    published = (
        {
            (s["service_id"], s["version"])
            for s in e.catalog()
            if s.get("status") == "PUBLISHED"
        }
        if any(ref.get("kind") == "SERVICE" for ref in refs)
        else set()
    )
    for ref in refs:
        kind = ref.get("kind")
        rid = ref.get("id")
        version = ref.get("version")
        if (
            kind == "ASSET"
            and resolver is not None
            and isinstance(rid, str)
            and len(rid) == 32
        ):
            st = resolver.validate_asset_reference(auth, ref)
        elif kind == "SERVICE" and (rid, version) in published:
            st = "VALID"
        else:
            st = "VERSION_INCOMPATIBLE"
        if st != "VALID":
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
        "validation_id": uuid.uuid4().hex,
        "draft_revision": revision,
        "valid_until": (datetime.now(timezone.utc) + timedelta(minutes=5)).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        ),
        "status": status,
        "items": items,
    }


def _principal_matches(task_envelope: dict[str, Any], auth_principal: dict[str, Any]) -> bool:
    pc = task_envelope.get("principal_context") or {}
    tenant = str(auth_principal.get("tenant_id") or "")
    task_tenant = str(pc.get("tenant_id") or "")
    # 正式 F/G 证据必须带租户；任一侧缺失都 fail closed，不能靠“没有租户”绕过。
    if not tenant or not task_tenant or tenant != task_tenant:
        return False
    app_id = auth_principal.get("application_id") or ""
    if app_id and pc.get("application_id") not in ("", app_id):
        if pc.get("application_id") != app_id:
            return False
    if str(pc.get("user_id", "")) and str(auth_principal.get("actor_user_id", "")):
        if pc["user_id"] != auth_principal["actor_user_id"]:
            return False
    return True


def _project_netted_detail(task, evidence, execution_id, result_digest, upstream):
    """Project the reviewed raw and additive net tables, never arbitrary detail."""
    from .d3 import _digest

    try:
        task_result = loads_json(task["result"]) if task and task.get("result") else {}
    except ValueError:
        return None, None
    if not (isinstance(task_result, dict) and task_result.get("execution_id") == execution_id
            and task_result.get("task_id") == evidence.get("task_id")
            and task_result.get("status") == "SUCCESS"):
        return None, None
    data = task_result.get("data")
    if not isinstance(data, dict) or _digest(data) != result_digest:
        return None, None
    detail = data.get("detail")
    raw_names = ("物料", "需求量", "当前可用", "原始缺口")
    net_names = ("物料", "需求量", "当前可用", "原始缺口", "替代抵扣", "净缺口")
    if (not isinstance(detail, dict) or detail.get("provenance") != "SYNTHETIC_LOCAL_TEST_ONLY"
            or not isinstance(detail.get("c2_receipts"), list) or not detail["c2_receipts"]
            or upstream.get("source") != "GOVERNED_SYNTHETIC_C2"):
        return None, None
    columns, rows = detail.get("columns"), detail.get("rows")
    net_columns, net_rows = detail.get("net_columns"), detail.get("net_rows")
    if (not isinstance(columns, list) or len(columns) != 4
            or [c.get("name") for c in columns if isinstance(c, dict)] != list(raw_names)
            or not isinstance(rows, list) or not 0 < len(rows) <= 100
            or not isinstance(net_columns, list) or len(net_columns) != 6
            or [c.get("name") for c in net_columns if isinstance(c, dict)] != list(net_names)
            or not isinstance(net_rows, list) or not 0 < len(net_rows) <= 100):
        return None, None
    number = r"(?:[0-9]{1,41}(?:\.[0-9]{1,18})?|[0-9]{1,41}/[1-9][0-9]{0,41}|未知)"
    if any(not isinstance(row, list) or len(row) != 4 or not isinstance(row[0], str)
           or not 1 <= len(row[0]) <= 64 or any(not isinstance(v, str) or not re.fullmatch(number, v) for v in row[1:])
           for row in rows):
        return None, None
    if any(not isinstance(row, list) or len(row) != 6 or not isinstance(row[0], str)
           or not 1 <= len(row[0]) <= 64 or any(not isinstance(v, str) or not re.fullmatch(number, v) for v in row[1:])
           for row in net_rows):
        return None, None
    projected = {
        "columns": [{"name": name} for name in raw_names], "rows": rows,
        "summary": detail.get("summary") if isinstance(detail.get("summary"), str) else "",
        "net_type": "table", "net_columns": [{"name": name} for name in net_names], "net_rows": net_rows,
        "net_summary": detail.get("net_summary") if isinstance(detail.get("net_summary"), str) else "",
        "net_status": detail.get("net_status") if detail.get("net_status") in ("COMPLETE", "INCOMPLETE") else None,
        "provenance": "SYNTHETIC_LOCAL_TEST_ONLY",
    }
    load_columns, load_rows = detail.get("load_columns"), detail.get("load_rows")
    load_names = ("日期", "可用工时", "计划工时", "实际工时", "计划负荷比", "实际负荷比")
    if load_columns is not None or load_rows is not None:
        if (not isinstance(load_columns, list) or len(load_columns) != 6
                or [c.get("name") for c in load_columns if isinstance(c, dict)] != list(load_names)
                or not isinstance(load_rows, list) or not 0 < len(load_rows) <= 31
                or any(not isinstance(row, list) or len(row) != 6
                       or not isinstance(row[0], str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", row[0])
                       or any(not isinstance(v, str) or not re.fullmatch(number, v) for v in row[1:])
                       for row in load_rows)):
            return None, None
        projected["load_columns"] = [{"name": name} for name in load_names]
        projected["load_rows"] = load_rows
        projected["load_summary"] = detail.get("load_summary") if isinstance(detail.get("load_summary"), str) else ""
        projected["load_status"] = detail.get("load_status") if detail.get("load_status") in ("COMPLETE", "INCOMPLETE") else None
        projected["work_center_id"] = detail.get("work_center_id") if isinstance(detail.get("work_center_id"), str) else None
        projected["load_plant_id"] = detail.get("load_plant_id") if isinstance(detail.get("load_plant_id"), str) else None
        projected["load_start_date"] = detail.get("load_start_date") if isinstance(detail.get("load_start_date"), str) else None
        projected["load_end_date"] = detail.get("load_end_date") if isinstance(detail.get("load_end_date"), str) else None
        projected["load_snapshot_utc"] = detail.get("load_snapshot_utc") if isinstance(detail.get("load_snapshot_utc"), str) else None
        projected["load_policy"] = detail.get("load_policy") if isinstance(detail.get("load_policy"), str) else None
        projected["work_center_provenance"] = detail.get("work_center_provenance") if isinstance(detail.get("work_center_provenance"), str) else None
    atp_status = detail.get("atp_status")
    if atp_status in ("EVALUATED", "NOT_APPLICABLE"):
        atp_columns, atp_rows = detail.get("atp_columns"), detail.get("atp_rows")
        atp_names = ("方案", "排名", "全量可用日", "满足要求日", "增量成本", "币种", "证据引用")
        if (not isinstance(atp_columns, list) or not isinstance(atp_rows, list) or len(atp_rows) > 32
                or (atp_status == "EVALUATED" and (
                    len(atp_columns) != 7 or [c.get("name") for c in atp_columns if isinstance(c, dict)] != list(atp_names)
                    or not 0 < len(atp_rows) <= 32))
                or (atp_status == "NOT_APPLICABLE" and (atp_columns or atp_rows))
                or any(not isinstance(row, list) or len(row) != 7
                       or any(not isinstance(v, str) or len(v) > 256 for v in row) for row in atp_rows)):
            return None, None
        projected["atp_status"] = atp_status
        projected["atp_columns"] = [{"name": n} for n in atp_names] if atp_status == "EVALUATED" else []
        projected["atp_rows"] = atp_rows
        for key in ("atp_summary", "atp_provenance", "atp_currency", "atp_as_of", "atp_requested_on", "atp_quantity"):
            if isinstance(detail.get(key), str) and len(detail[key]) <= 500:
                projected[key] = detail[key]
        if detail.get("atp_confidence_score") is not None:
            return None, None
        projected["atp_confidence_score"] = None
        for key in ("atp_plan_ids", "atp_ranked_plan_ids"):
            ids = detail.get(key)
            if not isinstance(ids, list) or any(not isinstance(x, str) or len(x) > 64 for x in ids):
                return None, None
            projected[key] = ids
    inputs = detail.get("calculation_inputs")
    if isinstance(inputs, dict):
        quantities = {key: str(inputs[key]) for key in ("target_quantity", "finished_available", "production_quantity")
                      if type(inputs.get(key)) in (int, str)
                      and re.fullmatch(r"[0-9]{1,36}(?:\.[0-9]{1,18})?", str(inputs[key]))}
        fields = {key: inputs[key] for key in ("required_date", "snapshot_date", "plant_id")
                  if isinstance(inputs.get(key), str) and re.fullmatch(r"[A-Za-z0-9_:-]{1,50}", inputs[key])}
        projected["calculation_inputs"] = {**quantities, **fields}
    projected["c2_query_count"] = len(detail["c2_receipts"])
    snapshot = detail.get("snapshot_date")
    if isinstance(snapshot, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", snapshot):
        projected["snapshot_date"] = snapshot
    source_reference = {"source": "GOVERNED_SYNTHETIC_C2",
                        "package": "受权订单、物料清单、库存及合成替代资格（仅验收）",
                        "as_of": snapshot}
    return projected, source_reference


def evidence_response(execution_id: str, auth_principal: dict[str, Any]) -> dict[str, Any]:
    auth_id = auth_principal.get("actor_user_id", "")
    evidence = store.get_evidence_by_execution(execution_id)
    if not evidence:
        raise DeError("ASSET_UNAVAILABLE", "Evidence not available")
    task = store.get_task_by_execution(execution_id)
    if task:
        env = loads_json(task["envelope"])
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
    governed_source = None
    result_digest = evidence.get("result_digest", "")
    rules = [dict(rule) if isinstance(rule, dict) else rule
             for rule in (evidence.get("rules_applied") or [])]
    # Publish only a known shortage table, from the authorized task and
    # the exact result covered by this evidence. Never project arbitrary detail.
    for rule in rules:
        if isinstance(rule, dict):
            rule.pop("detail", None)
    if (task and len(rules) == 1 and isinstance(rules[0], dict)
            and rules[0].get("id") in REPLENISHMENT_RULE_REFS):
        from .d3 import _digest

        governed_only = rules[0]["id"] == GOVERNED_RULE_REF
        try:
            task_result = loads_json(task["result"]) if task.get("result") else {}
        except ValueError:
            task_result = {}
        if (isinstance(task_result, dict) and task_result.get("execution_id") == execution_id
                and task_result.get("task_id") == evidence.get("task_id")
                and task_result.get("status") == "SUCCESS"):
            data = task_result.get("data")
            detail = data.get("detail") if isinstance(data, dict) and _digest(data) == result_digest else None
            if governed_only and (upstream.get("source") != "GOVERNED_C2"
                                  or not isinstance(detail, dict) or not detail.get("c2_receipts")):
                detail = None
            if isinstance(detail, dict) and detail.get("type") == "TABLE":
                columns, rows = detail.get("columns"), detail.get("rows")
                names = ["物料", "需求量", "当前可用", "原始缺口"]
                qty_pattern = r"[0-9]{1,41}(?:\.[0-9]{1,18})?" if governed_only else r"[0-9]{1,9}(?:\.[0-9]{1,4})?"
                if (isinstance(columns, list) and all(isinstance(col, dict) for col in columns)
                        and [col.get("name") for col in columns] == names
                        and isinstance(rows, list) and 0 < len(rows) <= (100 if governed_only else 4)
                        and all(isinstance(row, list) and len(row) == 4
                                and (row[0] in LABELS.values()
                                     or (governed_only and isinstance(row[0], str)
                                         and re.fullmatch(ORDER_ID_PATTERN, row[0])))
                                and all(re.fullmatch(qty_pattern, str(q)) for q in row[1:])
                                for row in rows)):
                    projected = {"columns": [{"name": name} for name in names], "rows": rows}
                    inputs = detail.get("calculation_inputs")
                    if isinstance(inputs, dict):
                        factors = inputs.get("material_factors")
                        quantity_fields = ("target_quantity", "finished_available", "production_quantity")
                        factor_pattern = r"[0-9]{1,36}(?:\.[0-9]{1,12})?" if governed_only else r"[0-9]{1,3}(?:\.[0-9]{1,4})?"
                        if (all(type(inputs.get(key)) in (int, str)
                                and re.fullmatch(r"[0-9]{1,18}(?:\.[0-9]{1,6})?", str(inputs[key]))
                                for key in quantity_fields)
                                and isinstance(factors, dict)
                                and all(isinstance(factors.get(row[0]), str)
                                        and re.fullmatch(factor_pattern, factors[row[0]])
                                        for row in rows)):
                            projected["calculation_inputs"] = {
                                **{key: inputs[key] for key in quantity_fields},
                                "material_factors": {row[0]: factors[row[0]] for row in rows},
                            }
                    receipts = detail.get("c2_receipts")
                    if (isinstance(receipts, list) and receipts and upstream.get("source") == "GOVERNED_C2"):
                        governed_source = {"source": "GOVERNED_C2", "package": "订单、物料清单及可用库存",
                                           "as_of": detail.get("snapshot_date")}
                        projected["c2_query_count"] = len(receipts)
                        finished_item = detail.get("finished_item_id")
                        item_pattern = ORDER_ID_PATTERN if governed_only else r"[A-Z0-9_-]{1,48}"
                        if isinstance(finished_item, str) and re.fullmatch(item_pattern, finished_item):
                            projected["finished_item_id"] = finished_item
                    as_of = (governed_source or {}).get("as_of") or (evidence.get("data_snapshot") or {}).get("as_of")
                    if isinstance(as_of, str) and re.match(r"^\d{4}-\d{2}-\d{2}(T|$)", as_of):
                        projected["snapshot_date"] = as_of[:10]
                    rules[0]["detail"] = projected
    if (task and len(rules) == 1 and isinstance(rules[0], dict)
            and rules[0].get("id") == NETTED_RULE_REF):
        projected, governed_source = _project_netted_detail(
            task, evidence, execution_id, result_digest, upstream)
        if projected is not None:
            rules[0]["detail"] = projected
    effective_status = status if status in ("SUCCESS", "EMPTY", "PARTIAL", "FAILED") else "SUCCESS"
    source_reference = governed_source or {
        "source": upstream.get("source", "ontoexec"),
        "package": upstream.get("package", "D/E execution evidence"),
        "as_of": upstream.get("b1_class") or evidence.get("executed_at"),
    }
    from .business_evidence_contract import business_evidence as build_business_evidence

    business = build_business_evidence(
        execution_id=execution_id, status=effective_status, rules=rules,
        source_reference=source_reference, result_digest=result_digest,
    )
    return {
        "execution_id": execution_id,
        "status": effective_status,
        "actual_dependencies": deps,
        "source_references": [source_reference],
        "calculation_basis": {
            "steps": evidence.get("steps") or evidence.get("plan") or [],
            "rules_applied": rules,
            "result_digest": result_digest,
            "limitations": [
                "此处仅展示本次处理记录，不代表已完成独立审计。",
            ],
        },
        "redactions": list(evidence.get("redactions") or []),
        "business_evidence": business,
    }


def optional_validate_delay(target_id: str = "") -> None:
    """Optional sleep for R14 in-flight cancel window tests (DE_FG_VALIDATE_DELAY_MS)."""
    import os
    import time

    from .errors import DeError
    from .fg_abort_signal import abort_requested, async_abort_enabled

    try:
        ms = int(os.getenv("DE_FG_VALIDATE_DELAY_MS", "0") or 0)
    except ValueError:
        return
    if ms <= 0:
        return
    if async_abort_enabled() and target_id:
        step = 50
        left = ms
        while left > 0:
            if abort_requested(target_id):
                raise DeError(
                    "EXECUTION_ERROR",
                    "下游执行收到取消信号并已中止",
                    detail={"abort_reason": "cancel_signal", "target_id": target_id},
                )
            chunk = min(step, left)
            time.sleep(chunk / 1000.0)
            left -= chunk
        return
    time.sleep(ms / 1000.0)
