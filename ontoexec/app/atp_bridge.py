"""Bridge the ATP scenario services to the reference ATP implementation.

The 27_测试总纲 uses the Onto-SupplyChain reference engine as the standard
answer.  D/E exposes the same calculation through the existing scenario
services; this module only loads the reference database and maps inputs so the
two entrypoints cannot drift.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from .atp_reference import ATPService

REFERENCE_DB = Path(__file__).resolve().parent.parent / "fixtures" / "atp_demo.sqlite3"

SCENARIO_CODES = {
    "svc.scenario.rush-insert": "urgent_insert_order",
    "svc.scenario.qty-increase": "demand_increase",
    "svc.scenario.material-delay": "material_delay",
    "svc.scenario.capacity-bottleneck": "capacity_bottleneck",
}

TYPE_NAMES = {
    "Standard": "标准",
    "Overtime": "加班",
    "AlternativeRouting": "替代路线",
}


def _number(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _payload(service_id: str, inputs: dict[str, Any], scenario: dict[str, Any]) -> tuple[str, str, dict[str, Any]]:
    code = SCENARIO_CODES[service_id]
    payload = dict(scenario.get("payload") or {})
    order_id = str(inputs.get("order_id") or scenario.get("target_order_id") or "")
    insert_quantity = _number(inputs.get("insert_quantity"))
    new_quantity = _number(inputs.get("new_qty") if inputs.get("new_qty") is not None else inputs.get("new_quantity"))
    if insert_quantity is not None:
        payload["insert_quantity"] = insert_quantity
    if new_quantity is not None:
        payload["new_quantity"] = new_quantity
    if service_id == "svc.scenario.material-delay":
        if inputs.get("item_id"):
            payload["delay_item_id"] = inputs["item_id"]
        delay_days = _number(inputs.get("delay_days"))
        if delay_days is not None:
            payload["delay_days"] = delay_days
    if service_id == "svc.scenario.capacity-bottleneck":
        if inputs.get("work_center"):
            payload["bottleneck_wc_id"] = inputs["work_center"]
    return order_id, code, payload


def run(service_id: str, inputs: dict[str, Any]) -> dict[str, Any]:
    """Return the reference engine result for a scenario service input."""
    if service_id not in SCENARIO_CODES or not REFERENCE_DB.exists():
        raise FileNotFoundError(f"reference ATP database unavailable: {REFERENCE_DB}")
    connection = sqlite3.connect(f"file:{REFERENCE_DB}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    try:
        service = ATPService(connection)
        scenario = service.get_scenario(SCENARIO_CODES[service_id])
        order_id, event_type, event_payload = _payload(service_id, inputs, scenario)
        return service.analyze_order(
            order_id=order_id,
            scenario=scenario,
            event_type=event_type,
            event_payload=event_payload,
            user_message=scenario.get("user_prompt"),
        )
    finally:
        connection.close()


def apply(service_id: str, inputs: dict[str, Any], output: dict[str, Any]) -> None:
    """Merge the reference answer into an existing scenario service output."""
    result = run(service_id, inputs)
    summary = result.get("atp_summary") or {}
    recommended = summary.get("recommended") or {}
    alternatives = summary.get("alternatives") or []
    shortages = summary.get("shortages") or []
    output["atp_summary"] = summary
    output["reasoning_trace"] = result.get("reasoning_trace") or []
    output["recommended"] = recommended
    output["alternatives"] = alternatives
    output["shortages"] = shortages
    output["supplier_risks"] = summary.get("supplier_risks") or []
    output["target_quantity"] = summary.get("target_quantity")
    output["available_finished_qty"] = summary.get("available_finished_qty")
    output["required_production_qty"] = summary.get("required_production_qty")
    output["material_ready_date"] = summary.get("material_ready_date")
    requested = summary.get("requested_date") or ""
    committed = recommended.get("committed_date") or ""
    output["can_commit"] = bool(committed and requested and committed <= requested)
    output["gap"] = float(shortages[0]["gap_qty"]) if shortages else 0.0
    output["earliest"] = committed or None
    output["confidence"] = recommended.get("confidence_score")
    output["risk_level"] = recommended.get("risk_level")
    output["reason_chain"] = recommended.get("reason_chain") or []

    type_map = TYPE_NAMES
    output["commitment"] = {
        "date": committed,
        "type": type_map.get(recommended.get("commitment_type"), recommended.get("commitment_type")),
        "commitment_type": recommended.get("commitment_type"),
        "confidence": recommended.get("confidence_score"),
        "risk": recommended.get("risk_level"),
        "cost": recommended.get("cost_impact"),
        "summary": recommended.get("summary"),
    }
    output["options"] = [
        {
            "name": type_map.get(item.get("commitment_type"), item.get("commitment_type")),
            "type": item.get("commitment_type"),
            "date": item.get("committed_date"),
            "confidence": item.get("confidence_score"),
            "cost": item.get("cost_impact"),
            "risk": item.get("risk_level"),
            "recommended": item.get("commitment_type") == recommended.get("commitment_type")
            and item.get("committed_date") == recommended.get("committed_date"),
        }
        for item in alternatives
    ]
    output["gaps"] = [
        {
            "item": item.get("item_id"),
            "required": item.get("needed_qty"),
            "available": item.get("available_qty"),
            "gap": item.get("gap_qty"),
            "material_ready_date": item.get("material_ready_date"),
        }
        for item in shortages
    ]
    output["gaps_basis"] = {
        "base_qty": summary.get("target_quantity"),
        "fg_available": summary.get("available_finished_qty"),
        "produce_qty": summary.get("required_production_qty"),
        "total_gap": round(sum(float(item.get("gap_qty") or 0) for item in shortages), 1),
        "earliest_arrival": summary.get("material_ready_date"),
    }
    if "overtime_cost" in output:
        overtime = next((item for item in alternatives if item.get("commitment_type") == "Overtime"), None)
        output["overtime_cost"] = overtime.get("cost_impact") if overtime else output.get("overtime_cost")
