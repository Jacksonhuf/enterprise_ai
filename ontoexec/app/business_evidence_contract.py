"""Stable, business-readable execution evidence contract.

Business step descriptions are data, not renderer branches: modules publish a
descriptor keyed by business rule/service id. Updating a descriptor changes the
business flow without changing the contract or frontend code.
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any

from .fg_json_store import read_json

CONTRACT = "de.business-evidence/1.0"
DEFAULT_DESCRIPTOR_PATH = Path(__file__).resolve().parents[1] / "config" / "business_evidence_descriptors.json"
DEFAULT_LIMITS = ["此处仅展示本次处理记录，不代表已完成独立审计。"]


def business_evidence(
    *,
    execution_id: str,
    status: str,
    rules: list[dict[str, Any]],
    source_reference: dict[str, Any],
    result_digest: str,
) -> dict[str, Any]:
    """Build the common envelope; unknown business rules never invent a flow."""
    rule = rules[0] if len(rules) == 1 and isinstance(rules[0], dict) else {}
    rule_id = str(rule.get("id") or "")
    descriptor = _descriptor(rule_id)
    detail = rule.get("detail") if isinstance(rule.get("detail"), dict) else {}
    table = _table(detail)
    answer = None
    if status == "SUCCESS" and table and descriptor and descriptor.get("answer_type", "table") == "table":
        answer = {
            "type": "table",
            "columns": table["columns"],
            "rows": table["rows"],
            "summary": _summary(detail),
        }
    flow = _flow(rule, detail, descriptor, source_reference) if answer is not None else []
    limits = [item for item in descriptor.get("limits", []) if isinstance(item, str)] + DEFAULT_LIMITS
    evidence = {
        "contract": CONTRACT,
        "execution_id": execution_id,
        "status": status,
        "answer": answer,
        "flow": flow,
        "basis": {"limits": limits},
        "verification": {"result_digest": result_digest},
    }
    # v1.3 keeps the raw-gap answer untouched and supplies the additive net view.
    # Only a descriptor-backed rule may publish this second reviewed table.
    if descriptor and status == "SUCCESS":
        net = _table({"columns": detail.get("net_columns"), "rows": detail.get("net_rows")})
        if net is not None:
            evidence["net_gap"] = {
                "type": "table", "columns": net["columns"], "rows": net["rows"],
                "summary": _summary({"summary": detail.get("net_summary")}),
                "provenance": detail.get("provenance") if isinstance(detail.get("provenance"), str) else "",
            }
        load = _table({"columns": detail.get("load_columns"), "rows": detail.get("load_rows")})
        if load is not None:
            evidence["work_center_load"] = {
                "type": "table", "columns": load["columns"], "rows": load["rows"],
                "summary": _summary({"summary": detail.get("load_summary")}),
                "work_center_id": detail.get("work_center_id"),
                "plant_id": detail.get("load_plant_id"),
                "window": {"start": detail.get("load_start_date"), "end": detail.get("load_end_date")},
                "snapshot_utc": detail.get("load_snapshot_utc"),
                "policy": detail.get("load_policy"),
                "provenance": detail.get("work_center_provenance"),
            }
        if detail.get("atp_status") in ("EVALUATED", "NOT_APPLICABLE"):
            atp_table = _table({"columns": detail.get("atp_columns"), "rows": detail.get("atp_rows")})
            evidence["atp_plan_comparison"] = {
                "status": detail.get("atp_status"),
                "type": "table" if atp_table is not None else None,
                "columns": atp_table["columns"] if atp_table is not None else [],
                "rows": atp_table["rows"] if atp_table is not None else [],
                "summary": _summary({"summary": detail.get("atp_summary")}),
                "plan_ids": list(detail.get("atp_plan_ids") or []),
                "ranked_on_time_plan_ids": list(detail.get("atp_ranked_plan_ids") or []),
                "confidence_score": detail.get("atp_confidence_score"),
                "currency": detail.get("atp_currency"),
                "as_of": detail.get("atp_as_of"),
                "requested_on": detail.get("atp_requested_on"),
                "quantity": detail.get("atp_quantity"),
                "provenance": detail.get("atp_provenance"),
            }
    return evidence


def _flow(rule: dict[str, Any], detail: dict[str, Any], descriptor: dict[str, Any],
          source_reference: dict[str, Any]) -> list[dict[str, Any]]:
    steps = descriptor.get("steps")
    if not isinstance(steps, list):
        return []
    source = _source(source_reference)
    snapshot = _date(detail.get("snapshot_date"))
    inputs = detail.get("calculation_inputs") if isinstance(detail.get("calculation_inputs"), dict) else {}
    values = {
        "order": _order(rule) or "本次订单",
        "target": _text(inputs.get("target_quantity")) or "本次目标",
        "finished": _text(inputs.get("finished_available")) or "未提供",
        "production": _text(inputs.get("production_quantity")) or "未提供",
        "snapshot": snapshot or "业务时点未提供",
        "source_name": source["name"],
        "rule_summary": str(descriptor.get("rule_summary") or ""),
        "material_count": str(len(_table(detail)["rows"])) if _table(detail) else "0",
    }
    result = []
    for index, raw in enumerate(steps[:12], 1):
        if not isinstance(raw, dict):
            continue
        template = raw.get("result_template")
        if not isinstance(template, str):
            template = ""
        try:
            text = template.format(**values)
        except (KeyError, ValueError, IndexError):
            text = ""
        item: dict[str, Any] = {
            "order": index,
            "business_step": str(raw.get("business_step") or "业务处理"),
            "what": str(raw.get("what") or ""),
            "why": str(raw.get("why") or ""),
            "result": text.strip() or "本次记录未提供该步骤的结果说明。",
        }
        if raw.get("data_sources"):
            item["data_sources"] = [{"name": source["name"], **({"as_of": snapshot} if snapshot else {})}]
        result.append(item)
    return result


@lru_cache(maxsize=4)
def _load(path: str) -> dict[str, Any]:
    try:
        return read_json(Path(path))
    except (OSError, ValueError):
        return {}


def _descriptor(rule_id: str) -> dict[str, Any]:
    path = os.getenv("DE_BUSINESS_DESCRIPTORS", str(DEFAULT_DESCRIPTOR_PATH))
    descriptor = _load(path)
    rules = descriptor.get("rules")
    raw = rules.get(rule_id) if isinstance(rules, dict) else None
    aliases = descriptor.get("aliases")
    if raw is None and isinstance(rules, dict) and isinstance(aliases, dict):
        target = aliases.get(rule_id)
        raw = rules.get(target) if isinstance(target, str) else None
    return raw if isinstance(raw, dict) else {}


def _table(detail: dict[str, Any]) -> dict[str, Any] | None:
    columns = detail.get("columns")
    rows = detail.get("rows")
    if (not isinstance(columns, list) or not isinstance(rows, list) or not rows
            or not all(isinstance(column, dict) and isinstance(column.get("name"), str)
                       for column in columns)
            or not all(isinstance(row, list) and len(row) == len(columns) for row in rows)):
        return None
    return {"columns": [{"name": column["name"]} for column in columns], "rows": rows}


def _summary(detail: dict[str, Any]) -> str:
    value = detail.get("summary")
    return value.strip() if isinstance(value, str) and value.strip() else ""


def _order(rule: dict[str, Any]) -> str:
    inputs = rule.get("inputs") if isinstance(rule.get("inputs"), dict) else {}
    value = inputs.get("order_id")
    return value if isinstance(value, str) and value.replace("-", "").replace("_", "").isalnum() else ""


def _text(value: Any) -> str | None:
    if isinstance(value, bool) or value is None:
        return None
    text = str(value)
    return text if text and len(text) <= 32 else None


def _date(value: Any) -> str | None:
    return value[:10] if isinstance(value, str) and len(value) >= 10 and value[4] == "-" and value[7] == "-" else None


def _source(reference: dict[str, Any]) -> dict[str, Any]:
    name = {
        "GOVERNED_C2": "受权订单、物料清单及可用库存",
        "GOVERNED_SYNTHETIC_C2": "受权订单、物料清单、库存及合成替代资格（仅验收）",
        "EXPLICIT_REQUEST_INPUT": "本地验证数据",
    }.get(str(reference.get("source")), "来源未核实的数据")
    return {"name": name}
