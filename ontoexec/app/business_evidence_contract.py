"""Stable, business-readable execution evidence contract.

The contract is produced from projected evidence and the exact task result; it
never asks a model to reconstruct steps, sources, or numbers.
"""
from __future__ import annotations

from typing import Any

CONTRACT = "de.business-evidence/1.0"

REPLENISHMENT_RULE = "rule.fg.so1002_replenishment"
REPLENISHMENT_SUMMARY = (
    "先从目标订单数量中扣除可用成品，得到需要生产的数量；"
    "再按物料清单中的用量和损耗计算各物料需求，扣除该物料的可用库存，得到原始缺口。"
)
REPLENISHMENT_LIMITS = [
    "未纳入替代料、后续到货和采购取整",
    "原始缺口不等于下单数量，也不构成交期承诺",
]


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
    detail = rule.get("detail") if isinstance(rule.get("detail"), dict) else {}
    table = _table(detail)
    answer = None
    if table and rule.get("id") == REPLENISHMENT_RULE:
        answer = {
            "type": "table",
            "columns": table["columns"],
            "rows": table["rows"],
            "summary": _summary(detail),
        }
    flow: list[dict[str, Any]] = []
    limits = ["此处仅展示本次处理记录，不代表已完成独立审计。"]
    if rule.get("id") == REPLENISHMENT_RULE and answer is not None:
        order = _order(rule)
        inputs = detail.get("calculation_inputs") if isinstance(detail.get("calculation_inputs"), dict) else {}
        finished = _text(inputs.get("finished_available"))
        production = _text(inputs.get("production_quantity"))
        snapshot = _date(detail.get("snapshot_date"))
        source = _source(source_reference)
        sources = [{"name": source["name"], **({"as_of": snapshot} if snapshot else {})}]
        materials_result = f"核对订单 {order}" if order else "核对本次业务资料"
        if finished is not None:
            materials_result += f"，确认可用成品 {finished} 件"
        if snapshot:
            materials_result += f"（业务时点 {snapshot}）"
        flow = [
            {
                "order": 1,
                "business_step": "读取业务资料",
                "what": "核对订单及其关联的成品、物料清单和可用库存",
                "why": "确认物料需求和可用库存对应本次测算的订单口径",
                "result": f"{materials_result}。",
                "data_sources": sources,
            },
            {
                "order": 2,
                "business_step": "应用业务规则",
                "what": "按业务口径计算物料需求和原始缺口",
                "why": "先明确怎么计算，再核对结果是否覆盖了用户关心的问题",
                "result": REPLENISHMENT_SUMMARY,
            },
            {
                "order": 3,
                "business_step": "核对数据来源",
                "what": "确认数据时点、使用范围和未纳入的因素",
                "why": "避免把业务快照误当成实时库存，也说明哪些情况不能据此推断",
                "result": (
                    f"本次使用{source['name']}"
                    + (f"（业务时点 {snapshot}）" if snapshot else "")
                    + "。库存是业务快照，不是实时库存。"
                ),
            },
        ]
        if production is not None:
            flow.append({
                "order": 4,
                "business_step": "形成业务结论",
                "what": "汇总待生产数量、各物料原始缺口和限制条件",
                "why": "把计算结果还原成可核对的业务结论，而不是只给一段解释",
                "result": (
                    f"目标 {_text(inputs.get('target_quantity')) or order} 件，"
                    f"可用成品 {finished} 件，待生产 {production} 件；"
                    f"材料清单共 {len(table['rows'])} 种。"
                ),
            })
        limits = REPLENISHMENT_LIMITS + limits
    return {
        "contract": CONTRACT,
        "execution_id": execution_id,
        "status": status,
        "answer": answer,
        "flow": flow,
        "basis": {"limits": limits},
        "verification": {"result_digest": result_digest},
    }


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
    name = reference.get("package") if isinstance(reference.get("package"), str) else "受权业务数据"
    return {"name": name}
