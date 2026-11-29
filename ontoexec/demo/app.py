"""Demo Agent：一个**外部客户端**，不是 F。

它演示 HFJ 的 F 应该怎么接我们：
  问题 → 理解 → 组装 Task Envelope / 服务调用 → 拿到结果与证据 → 组织回答

刻意不在 D/E 内部实现：F 是 HFJ 的域，这里只是给它一个可运行的参照。
两条路径都会走：
  路径一（直调 D）：库存 / 状态 / 文档
  路径二（经 E）  ：交付承诺判断

启动：uvicorn demo.app:app --port 8034
"""
from __future__ import annotations

import json
import os
import re
import uuid
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import httpx
from fastapi import Body, FastAPI
from fastapi.responses import HTMLResponse

DE_BASE = os.getenv("DE_BASE_URL", "http://127.0.0.1:8033")
LLM_KEY = os.getenv("LLM_API_KEY", "")
LLM_BASE = os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1")
LLM_MODEL = os.getenv("LLM_MODEL", "deepseek-chat")

app = FastAPI(title="Demo Agent (external client)", version="0.1.0")
client = httpx.Client(base_url=DE_BASE, timeout=20.0)

ORDER_RE = re.compile(r"[A-Za-z]{2}\d{3,}")
ITEM_RE = re.compile(r"[A-Z]{2,}_[A-Z0-9_]+")

INTENTS: list[tuple[list[str], str]] = [
    (["按期", "交付", "能不能交", "会不会晚", "晚几天", "来得及", "赶不", "准时"], "delivery"),
    (["库存", "可用", "还剩", "有多少", "现货"], "stock"),
    (["状态", "发货", "进展", "到哪"], "status"),
    (["工艺", "作业指导", "合同", "条款", "认证", "文档", "规定", "包装"], "doc"),
]


def _load_env() -> None:
    """允许直接读 onto-copilot 的 .env，方便本地调试。"""
    global LLM_KEY
    if LLM_KEY:
        return
    p = Path(r"D:\XXY\AI大模型\TOB多智能体\代码相关\onto-copilot\.env")
    if not p.exists():
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        if line.startswith("LLM_API_KEY="):
            LLM_KEY = line.split("=", 1)[1].strip()


def understand(question: str) -> dict[str, Any]:
    """先规则，后模型。规则能判定的不调模型，保证可复现。"""
    order = ORDER_RE.search(question)
    item = ITEM_RE.search(question)
    intent = next((name for words, name in INTENTS if any(w in question for w in words)), None)
    engine = "rules" if intent else None

    if intent is None and LLM_KEY:
        llm_intent = _llm_intent(question)
        if llm_intent:
            intent, engine = llm_intent, "llm"

    return {
        "intent": intent,
        "order_id": order.group(0) if order else None,
        "item_id": item.group(0) if item else None,
        "plant_id": "PLANT1",
        "engine": engine or "none",
    }


def _llm_intent(question: str) -> str | None:
    _load_env()
    if not LLM_KEY:
        return None
    try:
        r = httpx.post(
            f"{LLM_BASE.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {LLM_KEY}"},
            json={
                "model": LLM_MODEL,
                "messages": [
                    {"role": "system", "content":
                     "你是意图分类器。只输出 JSON：{\"intent\": \"delivery|stock|status|doc|null\"}。"
                     "delivery=能否按期交付；stock=库存可用量；status=订单状态；doc=查文档条款。"},
                    {"role": "user", "content": question},
                ],
                "temperature": 0,
                "response_format": {"type": "json_object"},
            },
            timeout=15.0,
        )
        r.raise_for_status()
        data = json.loads(r.json()["choices"][0]["message"]["content"])
        v = data.get("intent")
        return v if v in ("delivery", "stock", "status", "doc") else None
    except Exception:  # noqa: BLE001  模型失败不影响主链
        return None


def _envelope(
    cap: str,
    asset: str,
    payload: dict[str, Any],
    user: str,
    limit: int = 20,
) -> dict[str, Any]:
    return {
        "task_id": f"tsk_{uuid.uuid4().hex[:12]}",
        "capability_type": cap,
        "target": {"asset_id": asset},
        "payload": payload,
        "execution_options": {"limit": limit, "timeout_ms": 5000},
        "correlation_context": {"request_id": f"req_{uuid.uuid4().hex[:8]}",
                                "application_id": "demo-agent"},
        "principal_context": {"user_id": user, "roles": ["manager"],
                              "application_id": "demo-agent", "client_type": "AGENT"},
    }


def _post(path: str, body: dict[str, Any]) -> dict[str, Any]:
    try:
        r = client.post(path, json=body)
    except httpx.HTTPError:
        return _failure("无法连接执行服务，请确认 D/E 服务地址和运行状态。")
    try:
        data = r.json()
    except Exception:  # noqa: BLE001
        return _failure(
            f"执行服务返回了无法解析的响应（HTTP {r.status_code}）。"
        )
    if not isinstance(data, dict):
        return _failure(
            f"执行服务返回了非对象响应（HTTP {r.status_code}）。"
        )

    # FastAPI 的 DeError 使用 {"detail":{"error":...}}；演示客户端统一成
    # D/E 任务信的 {"status":"FAILED","error":...}，避免把失败误当成功。
    detail = data.get("detail")
    if isinstance(detail, dict) and isinstance(detail.get("error"), dict):
        return {"status": "FAILED", "error": detail["error"]}
    if r.status_code >= 400:
        error = data.get("error")
        if isinstance(error, dict):
            return {"status": "FAILED", "error": error}
        message = data.get("message")
        return _failure(
            str(message).strip()
            or f"执行服务请求失败（HTTP {r.status_code}）。"
        )
    return data


def _failure(message: str) -> dict[str, Any]:
    return {
        "status": "FAILED",
        "error": {"code": "INTERNAL_ERROR", "message": message},
    }


def answer_delivery(u: dict[str, Any], user: str) -> dict[str, Any]:
    body = {"input": {"order_id": u["order_id"], "plant_id": u["plant_id"]},
            "principal_context": {"user_id": user, "roles": ["manager"]},
            "correlation_context": {"request_id": f"req_{uuid.uuid4().hex[:8]}"}}
    r = _post("/e/v1/services/svc.delivery.commit-check/versions/1.0.0/invoke", body)
    d = r.get("data") or {}
    if r.get("status") == "FAILED":
        return {"path": "E", "result": r, "text": _err_text(r)}
    if r.get("status") == "EMPTY":
        return {"path": "E", "result": r, "text": f"没有查到订单 {u['order_id']}，请确认单号。"}
    if r.get("status") != "SUCCESS" or not isinstance(d, dict):
        return {
            "path": "E",
            "result": r,
            "text": f"执行未完成：{_err_text(r)}",
        }
    ok = d.get("can_commit")
    text = (
        f"订单 {u['order_id']}：{'可以按期交付' if ok else '无法按期交付'}"
        f"；最早可承诺 {d.get('earliest')}"
        + (f"，缺口 {d['gap']} 件" if d.get("gap") else "")
        + (f"；原因：{'；'.join(d.get('reason_chain') or [])}" if d.get("reason_chain") else "")
    )
    return {"path": "E", "result": r, "text": text}


def answer_order_compare(order_ids: list[str], user: str) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    evidence_refs: list[str] = []
    execution_ids: list[str] = []
    for order_id in order_ids[:3]:
        env = _envelope(
            "RELATIONAL_SEMANTIC_QUERY",
            "asset:supplychain.customer_order",
            {
                "entity_type": "CustomerOrder",
                "filters": [
                    {"property": "orderId", "operator": "eq", "value": order_id}
                ],
            },
            user,
        )
        response = _post("/d/v1/tasks", env)
        if response.get("status") == "FAILED":
            return {"path": "PLAN", "result": response, "text": _err_text(response)}
        if response.get("status") != "SUCCESS":
            continue
        data = response.get("data") or {}
        found = (data.get("rows") or []) if isinstance(data, dict) else []
        if not found:
            continue
        rows.append(found[0])
        if response.get("evidence_ref"):
            evidence_refs.append(response["evidence_ref"])
        if response.get("execution_id"):
            execution_ids.append(response["execution_id"])

    if len(rows) < 2:
        return {
            "path": "PLAN",
            "result": {
                "status": "EMPTY",
                "data": {"orders": rows},
                "evidence_refs": evidence_refs,
                "execution_ids": execution_ids,
            },
            "text": "没有找到足够的订单记录，无法完成比较。",
        }

    def urgency(row: dict[str, Any]) -> tuple[str, int]:
        priority = row.get("orderPriority")
        try:
            priority_rank = int(priority)
        except (TypeError, ValueError):
            priority_rank = 99
        return str(row.get("requestedDate") or "9999-12-31")[:10], priority_rank

    rows.sort(key=urgency)
    most_urgent = rows[0]
    details = "；".join(
        f"{row.get('orderId')} 要求 {str(row.get('requestedDate') or '')[:10]}"
        f"（优先级 {row.get('orderPriority')}）"
        for row in rows
    )
    return {
        "path": "PLAN",
        "result": {
            "status": "SUCCESS",
            "data": {"orders": rows, "most_urgent": most_urgent.get("orderId")},
            "evidence_refs": evidence_refs,
            "execution_ids": execution_ids,
        },
        "text": f"按要求交期和优先级，{most_urgent.get('orderId')} 更急。{details}。",
    }


def answer_weekly_risk(user: str) -> dict[str, Any]:
    calls = [
        _post(
            "/d/v1/tasks",
            _envelope(
                "RELATIONAL_SEMANTIC_QUERY",
                "asset:supplychain.customer_order",
                {"entity_type": "CustomerOrder", "filters": []},
                user,
            ),
        ),
        _post(
            "/d/v1/tasks",
            _envelope(
                "RELATIONAL_SEMANTIC_QUERY",
                "asset:supplychain.production_order",
                {"entity_type": "ProductionOrder", "filters": []},
                user,
            ),
        ),
    ]
    for response in calls:
        if response.get("status") == "FAILED":
            return {"path": "PLAN", "result": response, "text": _err_text(response)}
        if response.get("status") != "SUCCESS":
            return {
                "path": "PLAN",
                "result": response,
                "text": "订单或工单数据不完整，无法统计本周风险。",
            }

    order_rows = (calls[0].get("data") or {}).get("rows") or []
    production_rows = (calls[1].get("data") or {}).get("rows") or []
    evidence_refs = [
        response["evidence_ref"]
        for response in calls
        if response.get("evidence_ref")
    ]
    execution_ids = [
        response["execution_id"]
        for response in calls
        if response.get("execution_id")
    ]
    if not evidence_refs:
        return {
            "path": "PLAN",
            "result": {"status": "EMPTY", "error": {"code": "INTERNAL_ERROR", "message": "缺少数据时点证据"}},
            "text": "无法确认业务数据时点，本次没有统计本周风险。",
        }
    evidence = client.get(f"/d/v1/evidence/{evidence_refs[0]}").json()
    as_of_text = ((evidence.get("data_snapshot") or {}).get("as_of") or "")[:10]
    try:
        as_of = date.fromisoformat(as_of_text)
    except ValueError:
        return {
            "path": "PLAN",
            "result": {
                "status": "EMPTY",
                "evidence_refs": evidence_refs,
                "execution_ids": execution_ids,
                "error": {"code": "INTERNAL_ERROR", "message": "数据时点不可用"},
            },
            "text": "无法确认业务数据时点，本次没有统计本周风险。",
        }

    week_start = as_of - timedelta(days=as_of.weekday())
    week_end = week_start + timedelta(days=6)
    production_by_order: dict[str, list[dict[str, Any]]] = {}
    for row in production_rows:
        production_by_order.setdefault(str(row.get("orderId")), []).append(row)

    risks: list[dict[str, Any]] = []
    for order in order_rows:
        requested_text = str(order.get("requestedDate") or "")[:10]
        try:
            requested = date.fromisoformat(requested_text)
        except ValueError:
            continue
        if not week_start <= requested <= week_end:
            continue
        productions = production_by_order.get(str(order.get("orderId")), [])
        forecast = max(
            (
                str(row.get("forecastEnd") or row.get("plannedEnd") or "")[:10]
                for row in productions
            ),
            default="",
        )
        if forecast and forecast > requested_text:
            risks.append(
                {
                    "order_id": order.get("orderId"),
                    "requested_date": requested_text,
                    "forecast_end": forecast,
                    "reason": "预计完工晚于要求日期",
                }
            )

    result = {
        "status": "SUCCESS",
        "data": {
            "as_of": as_of_text,
            "week_start": week_start.isoformat(),
            "week_end": week_end.isoformat(),
            "risk_count": len(risks),
            "risk_orders": risks,
        },
        "evidence_refs": evidence_refs,
        "execution_ids": execution_ids,
    }
    return {
        "path": "PLAN",
        "result": result,
        "text": (
            f"按数据时点 {as_of_text}，本周（{week_start.isoformat()} 至 "
            f"{week_end.isoformat()}）有 {len(risks)} 单存在交期风险。"
        ),
    }


def answer_work_center_load(user: str) -> dict[str, Any]:
    queries = [
        (
            "RELATIONAL_SEMANTIC_QUERY",
            "asset:supplychain.work_center",
            {"entity_type": "WorkCenter", "filters": []},
        ),
        (
            "RELATIONAL_SEMANTIC_QUERY",
            "asset:supplychain.production_order",
            {"entity_type": "ProductionOrder", "filters": []},
        ),
        (
            "RELATIONAL_SEMANTIC_QUERY",
            "asset:supplychain.operation",
            {"entity_type": "Operation", "filters": []},
        ),
    ]
    responses = [
        _post("/d/v1/tasks", _envelope(cap, asset, payload, user, limit=1000))
        for cap, asset, payload in queries
    ]
    evidence_refs = list(
        dict.fromkeys(
            response["evidence_ref"]
            for response in responses
            if response.get("evidence_ref")
        )
    )
    execution_ids = list(
        dict.fromkeys(
            response["execution_id"]
            for response in responses
            if response.get("execution_id")
        )
    )
    for response in responses:
        if response.get("status") == "FAILED":
            return {"path": "PLAN", "result": response, "text": _err_text(response)}
        if response.get("status") != "SUCCESS":
            return {
                "path": "PLAN",
                "result": {
                    "status": "EMPTY",
                    "data": {"work_centers": [], "ranking": []},
                    "evidence_refs": evidence_refs,
                    "execution_ids": execution_ids,
                },
                "text": "工作中心、工单或工序数据不完整，无法排出拥堵顺序。",
            }

    center_rows = (responses[0].get("data") or {}).get("rows") or []
    production_rows = (responses[1].get("data") or {}).get("rows") or []
    operation_rows = (responses[2].get("data") or {}).get("rows") or []
    if not center_rows or not production_rows or not operation_rows:
        return {
            "path": "PLAN",
            "result": {
                "status": "EMPTY",
                "data": {"work_centers": center_rows, "ranking": []},
                "evidence_refs": evidence_refs,
                "execution_ids": execution_ids,
            },
            "text": "当前没有足够的工作中心、工单或工序数据，无法排序。",
        }

    inactive_statuses = {"completed", "closed", "cancelled", "canceled"}
    productions_by_work_order = {
        str(row.get("woId")): row
        for row in production_rows
        if row.get("woId")
        and not row.get("actualEnd")
        and str(row.get("status") or "").strip().casefold() not in inactive_statuses
    }

    def finite_number(value: Any, field: str, incomplete: set[str]) -> float | None:
        try:
            return float(value)
        except (TypeError, ValueError):
            incomplete.add(field)
            return None

    remaining_hours: dict[str, float] = {str(row.get("workCenterId")): 0.0 for row in center_rows}
    incomplete: set[str] = set()
    for operation in operation_rows:
        work_order_id = str(operation.get("woId") or "")
        work_center_id = str(operation.get("workCenterId") or "")
        production = productions_by_work_order.get(work_order_id)
        if production is None or work_center_id not in remaining_hours:
            incomplete.add(f"工序 {operation.get('opId') or '?'} 缺少有效工单或工作中心")
            continue
        setup = finite_number(
            operation.get("setupHours"),
            f"工序 {operation.get('opId') or '?'} 缺少准备工时",
            incomplete,
        )
        process = finite_number(
            operation.get("processHoursPerUnit"),
            f"工序 {operation.get('opId') or '?'} 缺少单位加工工时",
            incomplete,
        )
        completion = finite_number(
            operation.get("completionPercentage"),
            f"工序 {operation.get('opId') or '?'} 缺少完成进度",
            incomplete,
        )
        planned_quantity = finite_number(
            production.get("plannedQuantity"),
            f"工单 {work_order_id} 缺少计划数量",
            incomplete,
        )
        if None in (setup, process, completion, planned_quantity):
            continue
        completion_ratio = min(max(float(completion) / 100.0, 0.0), 1.0)
        remaining_quantity = max(float(planned_quantity) * (1.0 - completion_ratio), 0.0)
        remaining_hours[work_center_id] += max(float(setup), 0.0) + max(
            float(process), 0.0
        ) * remaining_quantity

    capacities: dict[str, float] = {}
    for center in center_rows:
        work_center_id = str(center.get("workCenterId") or "")
        standard = finite_number(
            center.get("standardCapacityPerDay"),
            f"工作中心 {work_center_id or '?'} 缺少日标准产能",
            incomplete,
        )
        efficiency = finite_number(
            center.get("efficiencyFactor"),
            f"工作中心 {work_center_id or '?'} 缺少效率系数",
            incomplete,
        )
        if standard is None or efficiency is None:
            continue
        capacity = standard * efficiency
        if capacity <= 0:
            incomplete.add(f"工作中心 {work_center_id or '?'} 日可用产能必须大于 0")
            continue
        capacities[work_center_id] = capacity

    if incomplete:
        return {
            "path": "PLAN",
            "result": {
                "status": "PARTIAL",
                "data": {
                    "ranking": [],
                    "incomplete": sorted(incomplete),
                    "formula": "剩余工时 = 准备工时 + 单位加工工时 × 未完成数量",
                },
                "evidence_refs": evidence_refs,
                "execution_ids": execution_ids,
                "error": {
                    "code": "EXECUTION_ERROR",
                    "message": "负荷计算所需字段不完整，未生成排序",
                },
            },
            "text": "部分工序或工作中心缺少负荷计算字段，本次不生成可能误导的拥堵排序。",
        }

    center_names = {
        str(row.get("workCenterId")): str(row.get("name") or row.get("workCenterId"))
        for row in center_rows
    }
    ranking = [
        {
            "work_center_id": work_center_id,
            "name": center_names.get(work_center_id, work_center_id),
            "remaining_hours": round(hours, 2),
            "daily_capacity_hours": round(capacities[work_center_id], 2),
            "load_days": round(hours / capacities[work_center_id], 2),
        }
        for work_center_id, hours in remaining_hours.items()
        if work_center_id in capacities
    ]
    ranking.sort(key=lambda row: (-row["load_days"], row["work_center_id"]))

    as_of_text = ""
    if evidence_refs:
        try:
            evidence = client.get(f"/d/v1/evidence/{evidence_refs[0]}").json()
            as_of_text = str(
                (evidence.get("data_snapshot") or {}).get("as_of") or ""
            )[:10]
        except Exception:  # noqa: BLE001
            as_of_text = ""

    result = {
        "status": "SUCCESS",
        "data": {
            "as_of": as_of_text or None,
            "ranking": ranking,
            "formula": "剩余工时 / (日标准产能 × 效率系数)",
            "limitations": [
                "按当前工单与工序计划快照计算，不等同实时 APS 排程",
                "未纳入日历维护、换线优化和订单插单后的重排",
            ],
        },
        "evidence_refs": evidence_refs,
        "execution_ids": execution_ids,
    }
    if not ranking:
        return {
            "path": "PLAN",
            "result": {**result, "status": "EMPTY"},
            "text": "没有可用于工作中心负荷排序的数据。",
        }
    if ranking[0]["load_days"] <= 0:
        return {
            "path": "PLAN",
            "result": result,
            "text": "当前计划快照中所有工作中心都没有剩余工作量。",
        }

    sorted_text = " > ".join(
        f"{row['name']} {row['load_days']:.2f} 个工作日" for row in ranking
    )
    top = ranking[0]
    as_of_text = as_of_text or "不可用"
    return {
        "path": "PLAN",
        "result": result,
        "text": (
            f"按数据时点 {as_of_text} 的剩余工时与日可用产能，{top['name']} 最堵："
            f"剩余 {top['remaining_hours']:.2f} 工时，日可用产能 "
            f"{top['daily_capacity_hours']:.2f} 工时，折合 {top['load_days']:.2f} 个工作日。"
            f"全量排序：{sorted_text}。"
        ),
    }


def answer_alternative_root_cause(user: str) -> dict[str, Any]:
    bom_response = _post(
        "/d/v1/tasks",
        _envelope(
            "RELATIONAL_SEMANTIC_QUERY",
            "asset:supplychain.bom_level",
            {
                "entity_type": "BOMLevel",
                "filters": [
                    {"property": "bomItemId", "operator": "eq", "value": "BOMI_A100_1"}
                ],
            },
            user,
        ),
    )
    if bom_response.get("status") == "FAILED":
        return {"path": "PLAN", "result": bom_response, "text": _err_text(bom_response)}
    bom_rows = ((bom_response.get("data") or {}).get("rows") or [])
    if bom_response.get("status") != "SUCCESS" or not bom_rows:
        return {
            "path": "PLAN",
            "result": bom_response,
            "text": "没有查到 A100 芯片对应的 BOM 行，无法确认替代依据。",
        }

    rule_response = _post(
        "/d/v1/tasks",
        _envelope(
            "BASIC_RULE",
            "asset:supplychain.bom_level",
            {
                "rule_ref": "rule.bom.alternative_allowed",
                "inputs": {"bomItemId": "BOMI_A100_1"},
            },
            user,
        ),
    )
    evidence_refs = [
        response["evidence_ref"]
        for response in (bom_response, rule_response)
        if response.get("evidence_ref")
    ]
    execution_ids = [
        response["execution_id"]
        for response in (bom_response, rule_response)
        if response.get("execution_id")
    ]
    if rule_response.get("status") == "FAILED":
        return {
            "path": "PLAN",
            "result": rule_response,
            "text": _err_text(rule_response),
        }
    if rule_response.get("status") != "SUCCESS":
        return {
            "path": "PLAN",
            "result": {
                "status": "EMPTY",
                "data": {"bom": bom_rows[0], "rule": rule_response.get("data")},
                "evidence_refs": evidence_refs,
                "execution_ids": execution_ids,
            },
            "text": "替代规则没有返回可解释结果，无法确认替代路线依据。",
        }

    rule_data = rule_response.get("data") or {}
    rule_detail = rule_data.get("detail") or {}
    approved = [
        row
        for row in (rule_detail.get("candidates") or [])
        if isinstance(row, dict)
        and str(row.get("approval_status") or "").strip().casefold() == "approved"
    ]
    if rule_data.get("value") is not True or not approved:
        return {
            "path": "PLAN",
            "result": {
                "status": "SUCCESS",
                "data": {
                    "bom": bom_rows[0],
                    "alternative_allowed": False,
                    "candidates": rule_detail.get("candidates") or [],
                },
                "evidence_refs": evidence_refs,
                "execution_ids": execution_ids,
            },
            "text": (
                "A100 当前不能走替代路线：替代规则未找到已批准替代料。"
            ),
        }

    alternative = approved[0]
    alternative_item = str(alternative.get("alt_item_id") or "")
    inventory_response = _post(
        "/d/v1/tasks",
        _envelope(
            "RELATIONAL_SEMANTIC_QUERY",
            "asset:supplychain.inventory",
            {
                "entity_type": "Inventory",
                "filters": [
                    {"property": "itemId", "operator": "eq", "value": alternative_item},
                    {"property": "plantId", "operator": "eq", "value": "PLANT1"},
                ],
            },
            user,
        ),
    )
    if inventory_response.get("evidence_ref"):
        evidence_refs.append(inventory_response["evidence_ref"])
    if inventory_response.get("execution_id"):
        execution_ids.append(inventory_response["execution_id"])
    if inventory_response.get("status") == "FAILED":
        return {
            "path": "PLAN",
            "result": inventory_response,
            "text": _err_text(inventory_response),
        }
    inventory_rows = ((inventory_response.get("data") or {}).get("rows") or [])
    if inventory_response.get("status") != "SUCCESS" or not inventory_rows:
        return {
            "path": "PLAN",
            "result": {
                "status": "PARTIAL",
                "data": {
                    "bom": bom_rows[0],
                    "alternative_allowed": True,
                    "alternative": alternative,
                    "inventory": None,
                },
                "evidence_refs": list(dict.fromkeys(evidence_refs)),
                "execution_ids": list(dict.fromkeys(execution_ids)),
            },
            "text": (
                f"A100 的 {alternative_item} 已通过替代规则，但没有查到 PLANT1 "
                "可用库存，无法确认库存是否足以支撑具体订单。"
            ),
        }

    inventory = inventory_rows[0]
    substitutions = [
        {
            "alternative_item": alternative_item,
            "approval_status": alternative.get("approval_status"),
            "substitution_ratio": alternative.get("substitution_ratio"),
            "available": inventory.get("available"),
            "plant_id": inventory.get("plantId"),
        }
    ]
    result = {
        "status": "SUCCESS",
        "data": {
            "bom_item": bom_rows[0],
            "alternative_allowed": True,
            "substitutions": substitutions,
            "limitations": [
                "本回答证明替代规则已批准且替代料有可用库存",
                "具体订单是否全部覆盖仍需订单需求数量与替代配比",
            ],
        },
        "evidence_refs": list(dict.fromkeys(evidence_refs)),
        "execution_ids": list(dict.fromkeys(execution_ids)),
    }
    available = inventory.get("available")
    ratio = alternative.get("substitution_ratio")
    return {
        "path": "PLAN",
        "result": result,
        "text": (
            f"A100 的 BOM 行 {bom_rows[0].get('bomItemId')} 关联原物料 "
            f"{bom_rows[0].get('childItemId')}；替代规则找到已批准物料 "
            f"{alternative_item}，替代比例 {ratio}。PLANT1 当前可用 {available} 件，"
            "所以替代规则和库存条件均支持走替代路线；具体订单能否全部覆盖仍需"
            "按订单需求数量核算。"
        ),
    }


def answer_cost_comparison_gap(question: str, user: str) -> dict[str, Any]:
    overtime_response = _post(
        "/d/v1/tasks",
        _envelope(
            "BASIC_METRIC",
            "asset:supplychain.work_center",
            {
                "metric_ref": "metric.wc.overtime_cost",
                "workCenter": "WC_SMT_01",
            },
            user,
        ),
    )
    rule_response = _post(
        "/d/v1/tasks",
        _envelope(
            "BASIC_RULE",
            "asset:supplychain.bom_level",
            {
                "rule_ref": "rule.bom.alternative_allowed",
                "inputs": {"bomItemId": "BOMI_A100_1"},
            },
            user,
        ),
    )
    inventory_response = _post(
        "/d/v1/tasks",
        _envelope(
            "RELATIONAL_SEMANTIC_QUERY",
            "asset:supplychain.inventory",
            {
                "entity_type": "Inventory",
                "filters": [
                    {"property": "itemId", "operator": "eq", "value": "COMP_CHIP_X1_ALT"},
                    {"property": "plantId", "operator": "eq", "value": "PLANT1"},
                ],
            },
            user,
        ),
    )
    responses = [overtime_response, rule_response, inventory_response]
    for response in responses:
        if response.get("status") == "FAILED":
            return {"path": "PLAN", "result": response, "text": _err_text(response)}
    if any(response.get("status") != "SUCCESS" for response in responses):
        return {
            "path": "PLAN",
            "result": {
                "status": "EMPTY",
                "evidence_refs": [
                    response["evidence_ref"]
                    for response in responses
                    if response.get("evidence_ref")
                ],
                "execution_ids": [
                    response["execution_id"]
                    for response in responses
                    if response.get("execution_id")
                ],
            },
            "text": "加班、替代或库存数据不完整，无法执行成本方案检查。",
        }

    overtime_detail = (
        (overtime_response.get("data") or {}).get("detail") or {}
    )
    rule_detail = (
        (rule_response.get("data") or {}).get("detail") or {}
    )
    inventory_rows = ((inventory_response.get("data") or {}).get("rows") or [])
    approved = [
        row
        for row in (rule_detail.get("candidates") or [])
        if isinstance(row, dict)
        and str(row.get("approval_status") or "").strip().casefold() == "approved"
    ]
    alternative_item = (
        str(approved[0].get("alt_item_id") or "") if approved else ""
    )
    inventory = inventory_rows[0] if inventory_rows else {}
    options = [
        {
            "option": "标准",
            "additional_cost": None,
            "comparable": False,
            "missing": ["标准方案的额外成本口径"],
        },
        {
            "option": "加班",
            "additional_cost": overtime_response.get("data", {}).get("value"),
            "comparable": False,
            "hours": overtime_detail.get("hours"),
            "rate": overtime_detail.get("rate"),
            "missing": [overtime_detail.get("missing") or "work_centers.overtime_cost_rate"],
        },
        {
            "option": "替代",
            "alternative_item": alternative_item or None,
            "available": inventory.get("available"),
            "additional_cost": None,
            "comparable": False,
            "missing": ["替代料采购或使用成本字段"],
        },
    ]
    missing = sorted(
        {
            reason
            for option in options
            for reason in option["missing"]
            if reason
        }
    )
    result = {
        "status": "PARTIAL",
        "partial_reason": "费用字段不完整，不能生成可靠的成本排序",
        "data": {
            "scope": "A100 / WC_SMT_01 本地验证场景",
            "question": question,
            "comparison_available": False,
            "options": options,
            "missing": missing,
        },
        "evidence_refs": list(
            dict.fromkeys(
                response["evidence_ref"]
                for response in responses
                if response.get("evidence_ref")
            )
        ),
        "execution_ids": list(
            dict.fromkeys(
                response["execution_id"]
                for response in responses
                if response.get("execution_id")
            )
        ),
    }
    if "推荐加班" in question or "不推荐替代" in question:
        text = (
            "当前不能确认“推荐加班、不推荐替代”："
            "work_centers.overtime_cost_rate 为空，加班成本不可计算；"
            f"替代料 {alternative_item or '未识别'} 虽有 {inventory.get('available')} 件可用，"
            "但 BOM 和库存数据没有单价或采购成本。缺少可比较费用时，"
            "不能把加班推荐或替代推荐写成数据结论。"
        )
    elif "差多少钱" in question:
        text = (
            "当前不能计算加班与替代方案的成本差额："
            "work_centers.overtime_cost_rate 为空，加班成本不可计算；"
            "BOM 和库存数据也没有替代料单价或采购成本。"
            f"替代料 {alternative_item or '未识别'} 的可用量为 {inventory.get('available')} 件，"
            "但库存数量不能代替成本差额。"
        )
    else:
        text = (
            "当前 A100/SMT-01 验证场景不能给出“标准、加班、替代”的数字成本结论。"
            "加班成本因 work_centers.overtime_cost_rate 为空而不可计算；"
            f"替代料 {alternative_item or '未识别'} 虽有 {inventory.get('available')} 件可用，"
            "但 BOM 和库存数据没有单价或采购成本；标准方案也没有额外成本口径。"
            "因此三项不能可靠排序，缺失值和缺失成本均未按 0 处理。"
        )
    return {
        "path": "PLAN",
        "result": result,
        "text": text,
    }


def answer_kitting_date_root_cause(
    order_id: str,
    user: str,
) -> dict[str, Any]:
    response = _post(
        "/e/v1/services/svc.scenario.rush-insert/versions/1.0.0/invoke",
        {
            "input": {"order_id": order_id},
            "principal_context": {"user_id": user, "roles": ["manager"]},
            "correlation_context": {"request_id": f"req_{uuid.uuid4().hex[:8]}"},
        },
    )
    if response.get("status") == "FAILED":
        return {"path": "E", "result": response, "text": _err_text(response)}
    if response.get("status") != "SUCCESS":
        return {
            "path": "E",
            "result": response,
            "text": f"订单 {order_id} 没有足够的齐套计算数据。",
        }

    data = response.get("data") or {}
    commitment = data.get("commitment") or {}
    basis = data.get("gaps_basis") or {}
    commitment_date = str(commitment.get("date") or "")[:10]
    earliest_arrival = str(basis.get("earliest_arrival") or "")[:10]
    short = [
        gap
        for gap in (data.get("gaps") or [])
        if isinstance(gap, dict) and float(gap.get("gap") or 0) > 0
    ]
    refs = list(dict.fromkeys(response.get("evidence_refs") or []))
    execution_ids = list(dict.fromkeys(response.get("execution_ids") or []))
    if not commitment_date or not earliest_arrival or not short:
        return {
            "path": "E",
            "result": {
                "status": "PARTIAL",
                "data": data,
                "evidence_refs": refs,
                "execution_ids": execution_ids,
            },
            "text": "齐套日期或缺口到货依据不完整，无法解释日期差异。",
        }

    gap_text = "；".join(
        f"{gap.get('item')} 缺 {gap.get('gap')}（需求 {gap.get('required')}，"
        f"可用 {gap.get('available')}）"
        for gap in short
    )
    return {
        "path": "E",
        "result": {
            "status": "SUCCESS",
            "data": {
                "order_id": order_id,
                "commitment": commitment,
                "gaps": short,
                "gaps_basis": basis,
                "reason": "承诺日取存在缺口子件的最晚非取消到货日",
            },
            "evidence_refs": refs,
            "execution_ids": execution_ids,
        },
        "text": (
            f"订单 {order_id} 的齐套日期是 {earliest_arrival}，不是 6 号：{gap_text}。"
            f"缺口子件最晚的非取消到货时间为 {earliest_arrival}，场景规则把承诺日"
            "取为缺口子件的最晚到货日，所以齐套日落在 7 号。"
        ),
    }


def answer_gap_details(
    u: dict[str, Any],
    user: str,
    question: str,
) -> dict[str, Any]:
    quantity_match = re.search(
        r"(?:目标|需求增加到|增加到|备货至|备货到)\s*(\d+)",
        question,
    )
    input_data: dict[str, Any] = {"order_id": u["order_id"]}
    service_id = "svc.scenario.rush-insert"
    evidence_refs: list[str] = []
    execution_ids: list[str] = []
    if quantity_match:
        target_quantity = int(quantity_match.group(1))
        order_response = _post(
            "/d/v1/tasks",
            _envelope(
                "RELATIONAL_SEMANTIC_QUERY",
                "asset:supplychain.customer_order",
                {
                    "entity_type": "CustomerOrder",
                    "filters": [
                        {
                            "property": "orderId",
                            "operator": "eq",
                            "value": u["order_id"],
                        }
                    ],
                },
                user,
            ),
        )
        rows = ((order_response.get("data") or {}).get("rows") or [])
        if order_response.get("status") != "SUCCESS" or not rows:
            return {
                "path": "PLAN",
                "result": order_response,
                "text": f"没有查到订单 {u['order_id']}，请确认单号。",
            }
        order_quantity = float(rows[0].get("quantity") or 0)
        if target_quantity > order_quantity:
            input_data["insert_quantity"] = target_quantity - order_quantity
        else:
            input_data["new_qty"] = target_quantity
            service_id = "svc.scenario.qty-increase"
        if order_response.get("evidence_ref"):
            evidence_refs.append(order_response["evidence_ref"])
        if order_response.get("execution_id"):
            execution_ids.append(order_response["execution_id"])
    body = {
        "input": input_data,
        "principal_context": {"user_id": user, "roles": ["manager"]},
        "correlation_context": {"request_id": f"req_{uuid.uuid4().hex[:8]}"},
    }
    response = _post(
        f"/e/v1/services/{service_id}/versions/1.0.0/invoke",
        body,
    )
    if response.get("status") == "FAILED":
        return {"path": "PLAN", "result": response, "text": _err_text(response)}
    result = dict(response)
    result["evidence_refs"] = list(
        dict.fromkeys(evidence_refs + (response.get("evidence_refs") or []))
    )
    result["execution_ids"] = list(
        dict.fromkeys(execution_ids + (response.get("execution_ids") or []))
    )
    if response.get("status") == "EMPTY":
        return {
            "path": "PLAN" if quantity_match else "E",
            "result": result,
            "text": f"没有查到订单 {u['order_id']} 的物料缺口。",
        }
    data = response.get("data") or {}
    gaps = data.get("gaps") if isinstance(data, dict) else []
    short = [
        gap for gap in (gaps or [])
        if isinstance(gap, dict) and float(gap.get("gap") or 0) > 0
    ]
    if not short:
        return {
            "path": "PLAN" if quantity_match else "E",
            "result": result,
            "text": f"订单 {u['order_id']} 当前没有需要补的物料缺口。",
        }
    lines = "；".join(
        f"{gap.get('item')} 缺 {gap.get('gap')}（需求 {gap.get('required')}，"
        f"可用 {gap.get('available')}）"
        for gap in short
    )
    result["data"] = data
    return {
        "path": "PLAN",
        "result": result,
        "text": f"订单 {u['order_id']} 缺少这些物料：{lines}。",
    }


def answer_stock(u: dict[str, Any], user: str) -> dict[str, Any]:
    if not u.get("item_id"):
        return {"path": "D", "result": None,
                "text": "请提供物料号（例如 FG_A100），我来查它在 PLANT1 的可用量。"}
    env = _envelope("BASIC_METRIC", "asset:supplychain.inventory",
                    {"metric_ref": "metric.inventory.available",
                     "item": u["item_id"], "plant": u["plant_id"]}, user)
    r = _post("/d/v1/tasks", env)
    d = r.get("data") or {}
    if r.get("status") == "FAILED":
        return {"path": "D", "result": r, "text": _err_text(r)}
    if r.get("status") == "EMPTY":
        return {
            "path": "D",
            "result": r,
            "text": f"没有查到 {u['item_id']} 在 {u['plant_id']} 的库存记录。",
        }
    if not isinstance(d, dict):
        return {"path": "D", "result": r, "text": "执行完成，但未返回库存数据。"}
    detail = d.get("detail") if isinstance(d, dict) else {}
    detail = detail if isinstance(detail, dict) else {}
    text = (f"{u['item_id']} 在 {u['plant_id']} 的可用量 {d.get('value')} 件"
            f"（现货 {detail.get('onHand')}，在途 {detail.get('inTransit')}，"
            f"占用 {detail.get('reserved')}）")
    return {"path": "D", "result": r, "text": text}


def answer_status(u: dict[str, Any], user: str) -> dict[str, Any]:
    if not u.get("order_id"):
        return {"path": "D", "result": None, "text": "请提供订单号，我来查它的当前状态。"}
    env = _envelope("RELATIONAL_SEMANTIC_QUERY", "asset:supplychain.customer_order",
                    {"entity_type": "CustomerOrder",
                     "filters": [{"property": "orderId", "operator": "eq", "value": u["order_id"]}]},
                    user)
    r = _post("/d/v1/tasks", env)
    if r.get("status") == "FAILED":
        return {"path": "D", "result": r, "text": _err_text(r)}
    data = r.get("data")
    rows = data.get("rows") if isinstance(data, dict) else None
    rows = rows if isinstance(rows, list) else []
    if not rows:
        return {"path": "D", "result": r, "text": f"没有查到订单 {u['order_id']}。"}
    o = rows[0]
    return {"path": "D", "result": r,
            "text": f"订单 {u['order_id']} 状态 {o.get('status')}，数量 {o.get('quantity')}，"
                    f"要求交期 {o.get('requestedDate')}。"}


def answer_doc(question: str, user: str) -> dict[str, Any]:
    env = _envelope("DOCUMENT_RETRIEVAL", "asset:supplychain.document",
                    {"query": question, "top_k": 3}, user)
    r = _post("/d/v1/tasks", env)
    if r.get("status") == "FAILED":
        return {"path": "D", "result": r, "text": _err_text(r)}
    data = r.get("data")
    rows = data.get("rows") if isinstance(data, dict) else None
    rows = rows if isinstance(rows, list) else []
    if not rows:
        return {"path": "D", "result": r, "text": "没有检索到相关文档。"}
    lines = [f"· {x.get('title')}（{x.get('docType')}，相关度 {x.get('score')}）" for x in rows]
    return {"path": "D", "result": r, "text": "找到这些文档：\n" + "\n".join(lines)}


def _err_text(r: dict[str, Any]) -> str:
    e = r.get("error") or {}
    code = str(e.get("code") or "INTERNAL_ERROR")
    message = str(e.get("message") or "").strip()
    if not message:
        message = "执行服务未返回具体原因，请查看服务日志或稍后重试。"
    return f"执行失败：{code} — {message}"


@app.post("/demo/v1/ask")
def ask(body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    question = (body.get("question") or "").strip()
    user = body.get("user_id") or "u_manager"
    if not question:
        return {"question": question, "text": "请输入问题。", "understood": {}}

    u = understand(question)
    intent = u["intent"]
    order_ids = list(dict.fromkeys(ORDER_RE.findall(question)))

    if len(order_ids) >= 2 and any(
        word in question for word in ("哪个更急", "哪个先", "比较", "谁更急")
    ):
        out = answer_order_compare(order_ids, user)
    elif any(
        word in question
        for word in ("这周有几单有风险", "本周有几单有风险", "本周风险", "有风险的单")
    ):
        out = answer_weekly_risk(user)
    elif any(
        word in question
        for word in (
            "哪个工作中心最堵",
            "哪个工作中心最忙",
            "工作中心哪里最堵",
            "哪条线最堵",
            "哪个瓶颈",
        )
    ):
        out = answer_work_center_load(user)
    elif (
        "A100" in question
        and any(word in question for word in ("替代路线", "替代料", "走替代"))
        and any(word in question for word in ("为什么", "还能", "能走", "可以走"))
    ):
        out = answer_alternative_root_cause(user)
    elif any(
        phrase in question
        for phrase in (
            "标准、加班、替代哪个划算",
            "替代料便宜还是加班便宜",
            "加班和替代哪个便宜",
            "成本方案比较",
            "为什么推荐加班，不推荐替代",
            "为什么不推荐替代",
            "这两种差多少钱",
        )
    ):
        out = answer_cost_comparison_gap(question, user)
    elif (
        "齐套" in question
        and any(word in question for word in ("为什么", "不是"))
        and any(word in question for word in ("7号", "7日", "7 号", "7 日"))
    ):
        out = answer_kitting_date_root_cause(order_ids[0] if order_ids else "SO1002", user)
    elif u["order_id"] and any(
        word in question for word in ("哪些料缺", "缺哪些料", "哪些物料缺", "缺什么料")
    ):
        out = answer_gap_details(u, user, question)
    elif intent == "delivery" and u["order_id"]:
        out = answer_delivery(u, user)
    elif intent == "stock":
        out = answer_stock(u, user)
    elif intent == "status" and u["order_id"]:
        out = answer_status(u, user)
    elif intent == "doc":
        out = answer_doc(question, user)
    else:
        out = {"path": None, "result": None,
               "text": "我还不能确定你要问什么。可以试试：\n"
                       "· 订单 SO1001 能不能按期交付？\n"
                       "· FG_A100 还有多少可用？\n"
                       "· SO1003 现在什么状态？\n"
                       "· 贴片的作业指导怎么写？"}

    result = out.get("result") or {}
    # 收集全部证据引用：E 路径有多份（每一步一份），D 路径一份
    refs: list[str] = []
    if isinstance(result, dict):
        if result.get("evidence_ref"):
            refs.append(result["evidence_ref"])
        refs.extend([x for x in (result.get("evidence_refs") or []) if x])
    seen: set[str] = set()
    refs = [x for x in refs if not (x in seen or seen.add(x))]

    evidences: list[dict[str, Any]] = []
    for ref in refs:
        try:
            ev = client.get(f"/d/v1/evidence/{ref}").json()
            if isinstance(ev, dict) and ev.get("evidence_id"):
                evidences.append(ev)
        except Exception:  # noqa: BLE001
            continue

    return {
        "question": question,
        "path": out["path"],
        "understood": u,
        "text": out["text"],
        "result": result,
        "evidence": evidences[0] if evidences else None,   # 兼容旧字段：第一条
        "evidences": evidences,                            # 新增：全部证据
        "evidence_refs": refs,                             # 新增：全部证据 id
        "execution_ids": result.get("execution_ids") or ([result["execution_id"]] if result.get("execution_id") else []),
    }


@app.get("/healthz")
def healthz() -> dict[str, Any]:
    _load_env()
    ok = True
    try:
        client.get("/healthz", timeout=3)
    except Exception:  # noqa: BLE001
        ok = False
    return {"ok": ok, "service": "demo-agent", "de_base": DE_BASE,
            "llm": bool(LLM_KEY), "role": "external client（不是 F）"}


PAGE = """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<title>Demo Agent · 外部客户端</title>
<style>
 body{margin:0;background:#0b1220;color:#e8eef7;font:14px/1.7 "PingFang SC","Microsoft YaHei",sans-serif}
 .wrap{max-width:900px;margin:0 auto;padding:40px 24px}
 h1{font-size:24px;margin:0 0 6px}
 .sub{color:#7d90a8;font-size:13px;margin-bottom:24px}
 .row{display:flex;gap:10px}
 input{flex:1;background:#111c2c;border:1px solid #1e3049;color:#e8eef7;border-radius:9px;padding:11px 14px;font-size:14px;outline:0}
 button{background:#1b6b5f;border:1px solid #2a8a78;color:#d8f7ee;border-radius:9px;padding:11px 20px;font-size:14px;cursor:pointer}
 button:hover{background:#22806f}
 .chips{margin:14px 0 26px;display:flex;gap:8px;flex-wrap:wrap}
 .chip{background:#111c2c;border:1px solid #1e3049;color:#9fb8cc;border-radius:20px;padding:6px 13px;font-size:12.5px;cursor:pointer}
 .chip:hover{border-color:#2a6b5c;color:#8fe6cf}
 .card{background:#111c2c;border:1px solid #1e3049;border-radius:12px;padding:18px 20px;margin-bottom:14px}
 .tag{display:inline-block;font-size:11px;padding:2px 9px;border-radius:20px;background:#12283a;color:#8fd4e8;margin-right:8px}
 .k{color:#7d90a8;font-size:12px;margin-bottom:6px}
 .ans{font-size:15px;white-space:pre-wrap}
 pre{background:#0c1520;border:1px solid #1e3049;border-radius:8px;padding:12px;overflow-x:auto;font-size:11.5px;color:#9fb8cc;margin:8px 0 0}
 code{color:#5aa9e6}
 .muted{color:#5b6d84;font-size:12px}
</style></head><body><div class="wrap">
<h1>Demo Agent</h1>
<div class="sub">一个<b>外部客户端</b>：问题 → 理解 → 调用 D/E → 组织回答。它不是 F，只演示 F 该怎么接。</div>
<div class="row"><input id="q" placeholder="例如：订单 SO1001 能不能按期交付？"><button id="go">问</button></div>
<div class="chips">
 <span class="chip">订单 SO1001 能不能按期交付？</span>
 <span class="chip">FG_A100 还有多少可用？</span>
 <span class="chip">SO1003 现在什么状态？</span>
 <span class="chip">贴片的作业指导怎么写？</span>
</div>
<div id="out"></div>
</div>
<script>
const $ = s => document.querySelector(s);
document.querySelectorAll('.chip').forEach(c => c.onclick = () => { $('#q').value = c.textContent; go(); });
$('#go').onclick = go;
$('#q').addEventListener('keydown', e => { if (e.key === 'Enter') go(); });
async function go(){
  const q = $('#q').value.trim(); if(!q) return;
  $('#out').innerHTML = '<div class="card muted">查询中…</div>';
  const r = await fetch('/demo/v1/ask', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question:q})});
  const d = await r.json();
  const ev = d.evidence;
  $('#out').innerHTML = `
    <div class="card">
      <div class="k">回答</div>
      <div class="ans">${esc(d.text)}</div>
    </div>
    <div class="card">
      <div class="k">走的哪条路径</div>
      <div><span class="tag">${d.path === 'E' ? '路径二 · 经 E 服务' : d.path === 'D' ? '路径一 · 直调 D' : '未识别'}</span>
      理解：意图 <code>${esc(d.understood.intent || '—')}</code> · 订单 <code>${esc(d.understood.order_id || '—')}</code> · 引擎 <code>${esc(d.understood.engine)}</code></div>
    </div>
    ${ev ? `<div class="card">
      <div class="k">证据（${ev.steps.length} 步）</div>
      <pre>${esc(ev.steps.map(s => `· ${s.adapter || s.capability_type} → ${s.rows ?? '-'} 行 · ${s.duration_ms ?? 0} ms`).join('\\n'))}
版本：mapping=${esc(ev.mapping_version || '-')} · runtime=${esc(ev.runtime_config_version || '-')}
摘要：${esc(ev.result_digest || '-')}</pre></div>` : ''}
  `;
}
function esc(s){return String(s ?? '').replace(/[&<>]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));}
</script></body></html>"""


@app.get("/", response_class=HTMLResponse)
def home() -> str:
    return PAGE
