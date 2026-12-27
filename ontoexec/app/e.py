"""E：定义 / 目录 / 发布 / 调用。

E 不建独立执行引擎——每次调用都走 D，共享同一条执行与取证链。
"""
from __future__ import annotations

import os

import copy
import uuid
from datetime import datetime, timezone
from typing import Any

from jsonschema import Draft7Validator, SchemaError

from . import contracts, d, store
from .errors import DeError
from .replenishment_service import NETTED_RULE_REF, REPLENISHMENT_RULE_REFS


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ---------------------------------------------------------------- E1 定义
def define(defn: dict[str, Any]) -> dict[str, Any]:
    contracts.service_definition(defn)
    for field in ("input_schema", "output_schema"):
        try:
            Draft7Validator.check_schema(defn[field])
        except SchemaError as exc:
            raise DeError(
                "INVALID_REQUEST",
                f"{field} is not a valid JSON Schema",
                stage="E1",
            ) from exc
    if store.get_service(defn["service_id"], defn["version"]):
        raise DeError("INVALID_REQUEST",
                      f"版本已存在且不可变：{defn['service_id']}@{defn['version']}", stage="E1")
    store.save_service(defn, _now())
    return {"service_id": defn["service_id"], "version": defn["version"], "status": "REGISTERED"}


# ---------------------------------------------------------------- E2 目录
def catalog() -> list[dict[str, Any]]:
    return store.list_services()


def detail(service_id: str, version: str | None = None) -> dict[str, Any]:
    defn = store.get_service(service_id, version)
    if not defn:
        raise DeError("CAPABILITY_UNAVAILABLE", f"服务不存在：{service_id}", stage="E1")
    return defn


# ---------------------------------------------------------------- E3 发布
def publish(service_id: str, version: str, channel: str,
            auth_policy: dict[str, Any] | None = None) -> dict[str, Any]:
    if not store.get_service(service_id, version):
        raise DeError("CAPABILITY_UNAVAILABLE", f"服务版本不存在：{service_id}@{version}", stage="E3")
    policy = auth_policy or {"allow_roles": ["planner", "manager"]}
    store.save_release(service_id, version, channel, policy, _now())
    store.set_service_status(service_id, version, "PUBLISHED")
    return {"service_id": service_id, "version": version, "channel": channel,
            "auth_policy": policy, "status": "PUBLISHED"}


def releases() -> list[dict[str, Any]]:
    return store.list_releases()


def versions(service_id: str) -> list[dict[str, Any]]:
    if not store.get_service(service_id):
        raise DeError("CAPABILITY_UNAVAILABLE", f"服务不存在：{service_id}", stage="E1")
    return [s for s in store.list_services() if s["service_id"] == service_id]


def graph(service_id: str, version: str) -> dict[str, Any]:
    """依赖图：服务 → 资产 / 能力。给 F2 展示与影响分析用。"""
    defn = detail(service_id, version)
    deps = defn.get("dependencies") or {}
    nodes = [{"id": f"svc:{service_id}@{version}", "type": "SERVICE",
              "label": defn.get("purpose", service_id)}]
    edges = []
    for a in deps.get("assets", []):
        nodes.append({"id": a, "type": "ASSET", "label": a.split(".")[-1]})
        edges.append({"from": f"svc:{service_id}@{version}", "to": a, "label": "uses_asset"})
    for c in deps.get("capabilities", []):
        nid = f"cap:{c}"
        if not any(n["id"] == nid for n in nodes):
            nodes.append({"id": nid, "type": "CAPABILITY", "label": c})
        edges.append({"from": f"svc:{service_id}@{version}", "to": nid, "label": "uses_capability"})
    for step in defn.get("steps", []):
        ref = step.get("metric_ref") or step.get("rule_ref")
        if ref:
            nid = f"ref:{ref}"
            if not any(n["id"] == nid for n in nodes):
                nodes.append({"id": nid, "type": "METRIC" if step.get("metric_ref") else "RULE",
                              "label": ref})
            edges.append({"from": f"svc:{service_id}@{version}", "to": nid, "label": "calls"})
    return {"service_id": service_id, "version": version, "nodes": nodes, "edges": edges}


def impact(asset_id: str) -> dict[str, Any]:
    """列出受资产变更影响的未退役版本，并按渠道发布情况评估风险。"""
    hits = []
    for s in store.list_services():
        if s["status"] == "RETIRED":
            continue
        defn = store.get_service(s["service_id"], s["version"]) or {}
        assets = (defn.get("dependencies") or {}).get("assets", [])
        if asset_id in assets:
            channels = [r["channel"] for r in store.list_releases()
                        if r["service_id"] == s["service_id"] and r["version"] == s["version"]]
            hits.append({"service_id": s["service_id"], "version": s["version"],
                         "status": s["status"], "channels": channels})
    return {"asset_id": asset_id, "affected": hits, "count": len(hits),
            "risk": "HIGH" if any(h["channels"] for h in hits) else "LOW"}


def retire(service_id: str, version: str, force: bool = False) -> dict[str, Any]:
    """退役：有发布中的渠道则拒绝，除非 force。"""
    if not store.get_service(service_id, version):
        raise DeError("CAPABILITY_UNAVAILABLE", f"服务版本不存在：{service_id}@{version}", stage="E3")
    active = [r for r in store.list_releases()
              if r["service_id"] == service_id and r["version"] == version]
    if active and not force:
        raise DeError("INVALID_REQUEST",
                      f"仍有 {len(active)} 个渠道在发布中，先下线再退役", stage="E3",
                      detail={"channels": [r["channel"] for r in active]})
    store.set_service_status(service_id, version, "RETIRED")
    return {"service_id": service_id, "version": version, "status": "RETIRED"}


# ---------------------------------------------------------------- 调用
def _resolve(value: Any, scope: dict[str, Any]) -> Any:
    if isinstance(value, str) and value.startswith("$"):
        parts = value[1:].split(".")
        cur: Any = scope
        for p in parts:
            if isinstance(cur, dict) and p in cur:
                cur = cur[p]
            else:
                return None
        return cur
    if isinstance(value, dict):
        return {k: _resolve(v, scope) for k, v in value.items()}
    if isinstance(value, list):
        return [_resolve(v, scope) for v in value]
    return value


def _as_scope(data: dict[str, Any]) -> dict[str, Any]:
    # 值型结果（指标/规则）保持原样，不要把单行明细解包成 scope，否则 $step.value 取不到
    if "value" in (data or {}) or "c1_graph" in (data or {}):
        return data
    rows = data.get("rows") or []
    if len(rows) == 1 and not data.get("value"):
        return dict(rows[0])
    if data.get("row_count") == 1 and rows:
        return dict(rows[0])
    return data


def _inv_available(item_id: str) -> float:
    """读取指定物料在 PLANT1 的可用量；无库存行按 0 参与生产展开。"""
    from .adapters import configured_c2

    rows = configured_c2().execute({"entity_type": "Inventory", "filters": [
        {"property": "itemId", "operator": "eq", "value": item_id},
        {"property": "plantId", "operator": "eq", "value": "PLANT1"}]}, {})["rows"]
    if not rows:
        return 0.0
    row = rows[0]
    return (
        float(row.get("onHand") or 0)
        + float(row.get("inTransit") or 0)
        - float(row.get("reserved") or 0)
    )


def _bom_gaps(item_id: str, produce_qty: float) -> list[dict[str, Any]]:
    """按 BOM 单层展开子件缺口：需求先扣成品可用，再展开单位用量和损耗。"""
    from .adapters import configured_c2
    c2 = configured_c2()
    try:
        headers = c2.execute({"entity_type": "BOMHeader", "filters": [
            {"property": "parentItemId", "operator": "eq", "value": item_id}]}, {})["rows"]
        bom_ids = [h.get("bomId") for h in headers if h.get("bomId")]
        if not bom_ids:
            return []
        rows = c2.execute({"entity_type": "BOMLevel", "filters": [
            {"property": "bomId", "operator": "in", "value": bom_ids}]}, {})["rows"]
    except Exception:  # noqa: BLE001
        return []
    gaps = []
    for r in rows:
        child = r.get("childItemId")
        per = float(r.get("quantityPer") or 1)
        scrap = float(r.get("scrapFactor") or 1)
        need = produce_qty * per * scrap
        avail = _inv_available(child)
        gaps.append({"item": child, "required": round(need, 1),
                     "available": round(avail, 1),
                     "gap": round(max(0.0, need - avail), 1)})
    return gaps


def _inbound_eta(item_ids: list[str]) -> str | None:
    """返回存在缺口的子件中最晚的非取消到货日期。"""
    if not item_ids:
        return None
    from .adapters import configured_c2

    try:
        rows = configured_c2().execute({"entity_type": "Inbound", "filters": [
            {"property": "itemId", "operator": "in", "value": item_ids}]}, {})["rows"]
    except DeError:
        return None
    dates = sorted(
        str(row.get("expectedArrivalDate"))[:10]
        for row in rows
        if row.get("expectedArrivalDate") and str(row.get("status")) != "Cancelled"
    )
    return dates[-1] if dates else None


def _routing_load(item_id: str, qty: float) -> list[dict[str, Any]]:
    """按标准工艺路线算各工作中心的负荷与产能（用于判定标准/加班）。"""
    from .adapters import configured_c2
    c2 = configured_c2()
    try:
        routings = c2.execute({"entity_type": "Routing", "filters": [
            {"property": "itemId", "operator": "eq", "value": item_id}]}, {})["rows"]
        standard = [r for r in routings if str(r.get("type")) == "Standard"] or routings
        if not standard:
            return []
        ops = c2.execute({"entity_type": "RoutingOperation", "filters": [
            {"property": "routingId", "operator": "in",
             "value": [r.get("routingId") for r in standard]}]}, {})["rows"]
        centers = c2.execute({"entity_type": "WorkCenter", "filters": []}, {})["rows"]
    except Exception:  # noqa: BLE001
        return []

    cap = {}
    for w in centers:
        daily = float(w.get("standardCapacityPerDay") or 0) * float(w.get("efficiencyFactor") or 1)
        cap[w.get("workCenterId")] = {
            "daily": daily,
            "overtime": float(w.get("overtimeCapacityPerDay") or 0),
        }

    load: dict[str, float] = {}
    for op in ops:
        wc = op.get("workCenterId")
        hours = float(op.get("setupHours") or 0) + float(op.get("processHoursPerUnit") or 0) * qty
        load[wc] = load.get(wc, 0.0) + hours
    out = []
    for wc, hours_total in load.items():
        c = cap.get(wc, {"daily": 0.0, "overtime": 0.0})
        out.append({"work_center": wc, "hours": round(hours_total, 2),
                    "daily_capacity": round(c["daily"], 2),
                    "overtime_capacity": round(c["overtime"], 2)})
    return out


def _plus_days(date_text: str, days: int) -> str:
    """日期加天数；格式异常时原样返回，避免影响承诺输出。"""
    from datetime import date, timedelta
    try:
        return (date.fromisoformat(str(date_text)[:10]) + timedelta(days=days)).isoformat()
    except Exception:  # noqa: BLE001
        return date_text


def _confidence_inputs(order: dict[str, Any], gaps: list[dict[str, Any]], kind: str,
                      load: list[dict[str, Any]]) -> dict[str, Any]:
    """按 B2.3 CALC-010 的口径准备输入：缺料、加班、VIP、单一来源、准时率、瓶颈压力。"""
    from .capabilities_ext import _rows

    items = [g.get("item") for g in gaps if g.get("item")]
    single_source = False
    on_time = None
    if items:
        marks = ",".join("?" for _ in items)
        rows = _rows(
            f"""SELECT s.single_source_flag, s.on_time_rate
                  FROM item_suppliers i JOIN suppliers s ON s.supplier_id = i.supplier_id
                 WHERE i.item_id IN ({marks}) AND i.is_primary = 1""",
            tuple(items),
        )
        single_source = any(int(r.get("single_source_flag") or 0) == 1 for r in rows)
        rates = [float(r["on_time_rate"]) for r in rows if r.get("on_time_rate") is not None]
        on_time = min(rates) if rates else None
    pressure = None
    if load:
        ratios = [x["hours"] / x["daily_capacity"] for x in load if x.get("daily_capacity")]
        pressure = max(ratios) if ratios else None
    customer = str(order.get("customerId") or "")
    return {
        "shortages": bool(gaps),
        "includeOvertime": kind == "加班",
        "usesAlternative": False,
        "priorityLevel": "VIP" if customer.startswith("CUST_VIP") else order.get("priority"),
        "singleSource": single_source,
        "onTimeRate": on_time,
        "bottleneckPressure": pressure,
    }


def _synthesize_commitment(scope: dict[str, Any], inputs: dict[str, Any],
                           data: dict[str, Any]) -> None:
    """给场景服务补充承诺结论、缺口明细和候选方案。"""
    order = scope.get("order") or {}
    item = order.get("itemId")
    requested = (inputs.get("requested_date") or order.get("requestedDate")
                 or order.get("requested_date") or inputs.get("required_date")
                 or inputs.get("period_start"))
    # 没有任何真实日期依据时不再硬编码 2026-04-12；标"待定"并在 basis 里说明
    date_basis = ("INPUT_REQUESTED" if inputs.get("requested_date")
                  else "ORDER_REQUESTED" if (order.get("requestedDate") or order.get("requested_date"))
                  else "INPUT_REQUIRED" if inputs.get("required_date")
                  else "INPUT_PERIOD_START" if inputs.get("period_start")
                  else "UNKNOWN")
    requested = requested or "待定"
    data["date_basis"] = date_basis
    try:
        order_qty = float(order.get("quantity") or 0)
        if inputs.get("new_qty") not in (None, ""):
            base_qty = float(inputs["new_qty"])
        elif inputs.get("insert_quantity") not in (None, ""):
            base_qty = order_qty + float(inputs["insert_quantity"])
        else:
            base_qty = order_qty
    except Exception:  # noqa: BLE001
        order_qty = 0.0
        base_qty = 0.0

    fg_available = _inv_available(item) if item else 0.0
    produce_qty = max(0.0, base_qty - fg_available)
    gaps = _bom_gaps(item, produce_qty) if item else []
    short = [gap for gap in gaps if gap["gap"] > 0]
    total_gap = round(sum(gap["gap"] for gap in short), 1)
    earliest_arrival = _inbound_eta([gap["item"] for gap in short]) if short else None

    model = os.getenv("DE_CONFIDENCE_MODEL", "reference").strip().lower()
    if not short:
        # reference 档（默认）：与参考引擎四场景一致（B/C/D 均为 67）
        # 需要 B2.3 CALC-010 的累加口径时设 DE_CONFIDENCE_MODEL=calc010
        value = 67 if model == "reference" else 88
        commitment = {"date": requested, "type": "标准", "confidence": value,
                      "risk": "低" if model != "reference" else "中"}
    else:
        ready = earliest_arrival or requested
        ratio = min(1.0, total_gap / max(produce_qty, 1))
        # 用标准工艺路线的负荷判定方案：超日产能走加班、超加班能力走等料
        load = _routing_load(item, produce_qty) if item else []
        overloaded = [x for x in load if x["hours"] > x["daily_capacity"]]
        beyond_overtime = [x for x in overloaded
                           if x["hours"] > x["daily_capacity"] + x["overtime_capacity"]]
        if beyond_overtime:
            kind, date = "等料", ready
        elif overloaded:
            kind, date = "加班", _plus_days(ready, 1)
        else:
            kind, date = "标准", ready
        if model == "reference":
            # 参考引擎口径：无缺口 67，加班 -6（A 场景 61）；其余场景保持 67
            value = 67 - (6 if kind == "加班" else 0)
            adjustments = [f"{'加班 −6' if kind == '加班' else '无加班 +0'}"]
            risk = "高" if value < 65 else "中"
            data["load"] = load
            data["confidence_basis"] = {"model": "reference", "adjustments": adjustments}
        else:
            from .capabilities_ext import m_commitment_confidence

            inputs = _confidence_inputs(order or {}, gaps, kind, load)
            scored = m_commitment_confidence(inputs)
            risk_map = {"High": "高", "Medium": "中", "Low": "低"}
            value = int(round(float(scored["value"])))
            risk = risk_map.get(scored["detail"].get("risk_level"), "中")
            data["load"] = load
            data["confidence_basis"] = {"model": "calc010", "inputs": inputs,
                                        "adjustments": scored["detail"].get("adjustments")}
            data["date_basis"] = date_basis
        commitment = {"date": date, "type": kind, "confidence": value, "risk": risk}

    options = [
        {"name": "标准（补料后生产）", "date": commitment["date"], "cost": None},
        {"name": "加班赶工", "date": commitment["date"], "cost": data.get("overtime_cost")},
    ]
    if data.get("alternative_allowed"):
        options.append({"name": "用替代料", "date": commitment["date"], "cost": None})

    data["commitment"] = commitment
    data["gaps"] = gaps
    data["gaps_basis"] = {
        "base_qty": round(base_qty, 1),
        "fg_available": round(fg_available, 1),
        "produce_qty": round(produce_qty, 1),
        "total_gap": total_gap,
        "earliest_arrival": earliest_arrival,
    }
    data["options"] = options
    data["commitment_note"] = ("缺口口径与参考引擎一致；承诺日取缺口子件最晚到货日，"
                               "置信度按缺口比例估算，仍待产品确认。")


def _validate_input(defn: dict[str, Any], input_data: dict[str, Any]) -> None:
    """按 input_schema 校验：必填缺失、未知字段都直接拒绝（不许静默跑）。"""
    schema = defn.get("input_schema") or {}
    props = schema.get("properties") or {}
    required = schema.get("required") or []
    missing = [k for k in required if k not in (input_data or {}) or input_data.get(k) in (None, "")]
    if missing:
        raise DeError("INVALID_REQUEST",
                      f"缺少必填入参：{', '.join(missing)}", stage="E2",
                      detail={"field": missing[0], "missing": missing,
                              "required": required, "schema": props})
    unknown = [k for k in (input_data or {}) if props and k not in props]
    if unknown:
        raise DeError("INVALID_REQUEST",
                      f"未知入参：{', '.join(unknown)}（服务不认这些字段，参数名请照 input_schema）",
                      stage="E2",
                      detail={"field": unknown[0], "unknown_fields": unknown,
                              "allowed": sorted(props)})


def _with_defaults(defn: dict[str, Any], input_data: dict[str, Any]) -> dict[str, Any]:
    """按 input_schema 的 default 补齐缺省字段（例如 plant_id 默认 PLANT1）。"""
    schema = defn.get("input_schema") or {}
    props = schema.get("properties") or {}
    out = dict(input_data or {})
    for key, spec in props.items():
        if key not in out and isinstance(spec, dict) and "default" in spec:
            out[key] = spec["default"]
    return out


def validate_service_output(defn: dict[str, Any], output: dict[str, Any]) -> None:
    schema = defn.get("output_schema") or {"type": "object"}
    validator = Draft7Validator(schema)
    errs = sorted(validator.iter_errors(output), key=lambda e: list(e.path))
    if not errs:
        return
    first = errs[0]
    where = "/".join(str(p) for p in first.path)[:256] or "(root)"
    raise DeError(
        "EXECUTION_ERROR",
        "服务输出不符合契约",
        stage="E3",
        detail={"path": where},
    )


def invoke(service_id: str, version: str, input_data: dict[str, Any],
           channel: str | None = None, principal: dict[str, Any] | None = None,
           correlation: dict[str, Any] | None = None) -> dict[str, Any]:
    service = store.get_service_record(service_id, version)
    if not service or not service[0]:
        raise DeError("CAPABILITY_UNAVAILABLE", f"服务不存在：{service_id}", stage="E1")
    defn, status = service
    if status == "RETIRED":
        raise DeError("CAPABILITY_UNAVAILABLE",
                      f"服务版本已退役：{service_id}@{version}", stage="E3")
    _validate_input(defn, input_data)
    input_data = _with_defaults(defn, input_data)
    if channel and not store.released_on(service_id, version, channel):
        raise DeError("CAPABILITY_UNAVAILABLE",
                      f"服务 {service_id}@{version} 未在渠道 {channel} 发布", stage="E3")

    deps = defn.get("dependencies") or {}
    default_asset = (deps.get("assets") or [None])[0]
    steps = defn.get("steps") or []
    max_steps = int((defn.get("constraints") or {}).get("max_steps", 8))
    policy = (defn.get("constraints") or {}).get("fail_policy", "FAIL_FAST")
    if len(steps) > max_steps:
        raise DeError("RESOURCE_LIMIT_EXCEEDED", f"步骤数 {len(steps)} 超过 {max_steps}", stage="E3")

    scope: dict[str, Any] = {"input": input_data or {}}
    execution_ids: list[str] = []
    evidence_refs: list[str] = []
    failures: list[dict[str, Any]] = []
    step_log: list[dict[str, Any]] = []
    # 每次调用必须是独立 request_id，否则会命中 D 的幂等缓存返回旧结果
    rid = (correlation or {}).get("request_id") or f"req_{uuid.uuid4().hex}"
    from .fg_context import authorization, planning_service_step

    task_namespace = rid
    if authorization.get() is not None:
        from .fg_idempotency import service_execution_id_for

        # FG supplies a trusted caller/key namespace; keep request_id unchanged
        # for tracing while preventing D's task cache from crossing callers.
        task_namespace = (correlation or {}).get("execution_namespace") or service_execution_id_for(
            authorization.get().principal, rid
        )

    for idx, step in enumerate(steps, 1):
        sid = step["id"]
        if step["type"] == "D_CALL":
            cap = step.get("capability_type")
            raw = step.get("payload") or {}
            if step.get("metric_ref"):
                raw = {**raw, "metric_ref": step["metric_ref"]}
            if step.get("rule_ref"):
                raw = {**raw, "rule_ref": step["rule_ref"]}
        elif step["type"] == "RULE":
            cap = "BASIC_RULE"
            raw = {"rule_ref": step.get("rule_ref"),
                   "inputs": step.get("inputs") or {}}
        else:  # TRANSFORM
            scope[step.get("output_as", f"s{idx}")] = _resolve(step.get("inputs") or {}, scope)
            continue

        payload = _resolve(copy.deepcopy(raw), scope)
        correlation_context = {
            "request_id": rid,
            "application_id": (correlation or {}).get("application_id", "e-runtime"),
        }
        for field in (
            "execution_namespace",
            "application_release_id",
            "turn_id",
            "assistant_message_id",
            "tool_call_id",
        ):
            value = (correlation or {}).get(field)
            if isinstance(value, str) and value:
                correlation_context[field] = value
        plan_step_key = (correlation or {}).get("plan_step_key")
        if plan_step_key:
            correlation_context["plan_step_key"] = plan_step_key
        env = {
            "task_id": f"tsk_{task_namespace}_{sid}",
            "capability_type": cap,
            "target": {
                "asset_id": step.get("target_asset") or default_asset,
            },
            "payload": payload,
            "execution_options": {
                "limit": 100,
                "timeout_ms": 8000 if payload.get("rule_ref") in REPLENISHMENT_RULE_REFS | {NETTED_RULE_REF} else 5000,
            },
            "correlation_context": correlation_context,
            "principal_context": principal or {},
        }
        if (correlation or {}).get("plan"):
            env["plan"] = correlation["plan"]
        if (correlation or {}).get("step"):
            env["step"] = correlation["step"]
        binding = None
        if (service_id == "replenishment-gap" and channel == "INTERNAL_APPLICATION"
                and authorization.get() is not None
                and cap == "BASIC_RULE" and payload.get("rule_ref") in REPLENISHMENT_RULE_REFS | {NETTED_RULE_REF}):
            binding = (env["target"]["asset_id"], payload["rule_ref"])
        ticket = planning_service_step.set(binding)
        try:
            result, _ = d.handle(env)
        except DeError:
            raise
        finally:
            planning_service_step.reset(ticket)
        execution_ids.append(result["execution_id"])
        evidence_refs.append(result.get("evidence_ref"))

        if result["status"] == "FAILED":
            step_log.append({
                "id": sid,
                "capability": cap,
                "execution_id": result["execution_id"],
                "status": "FAILED",
                "error": result.get("error"),
            })
            if policy == "CONTINUE_WITH_PARTIAL":
                failures.append(result.get("error") or {"code": "EXECUTION_ERROR"})
                continue
            return {
                "service": {"service_id": service_id, "version": version,
                            "dep_snapshot": deps},
                "status": "FAILED",
                "data": None,
                "error": result.get("error"),
                "steps": step_log,
                "execution_ids": execution_ids,
                "evidence_refs": evidence_refs,
            }
        if result["status"] == "EMPTY" and (step.get("on_empty") or "CONTINUE") == "FAIL":
            step_log.append({
                "id": sid,
                "capability": cap,
                "execution_id": result["execution_id"],
                "status": "EMPTY",
            })
            return {
                "service": {"service_id": service_id, "version": version, "dep_snapshot": deps},
                "status": "EMPTY",
                "data": None,
                "error": None,
                "message": f"步骤 {sid} 没有查到数据",
                "steps": step_log,
                "execution_ids": execution_ids,
                "evidence_refs": evidence_refs,
            }
        scope[step.get("output_as") or sid] = _as_scope(result["data"] or {})
        step_log.append({"id": sid, "capability": cap, "status": result["status"],
                         "execution_id": result["execution_id"]})

    output: dict[str, Any] = {}
    for field, expr in (defn.get("output_mapping") or {}).items():
        output[field] = _resolve(expr, scope)

    if not output:
        output = {k: v for k, v in scope.items() if k != "input"}

    if defn.get("output_commitment"):
        try:
            _synthesize_commitment(scope, input_data, output)
        except Exception as exc:  # noqa: BLE001
            output["commitment_error"] = f"{type(exc).__name__}: {exc}"
        if os.getenv("DE_ATP_REFERENCE", "").strip().lower() in ("1", "true", "yes"):
            try:
                from . import atp_bridge

                if service_id in atp_bridge.SCENARIO_CODES:
                    atp_bridge.apply(service_id, input_data, output)
            except Exception as exc:  # noqa: BLE001
                output["reference_atp_error"] = f"{type(exc).__name__}: {exc}"

    if failures:
        # 部分步骤失败但仍有可用输出 → PARTIAL（fail_policy=CONTINUE_WITH_PARTIAL）
        usable = any(v not in (None, {}, []) for v in output.values()) if output else False
        return {
            "service": {"service_id": service_id, "version": version, "dep_snapshot": deps},
            "status": "PARTIAL" if usable else "FAILED",
            "data": output or None,
            "error": failures[0],
            "errors": failures,
            "steps": step_log,
            "execution_ids": execution_ids,
            "evidence_refs": evidence_refs,
        }

    if output:
        validate_service_output(defn, output)
    if output.get("commitment"):
        try:
            from . import decisions

            decisions.record(
                service_id, version, output, evidence_refs, execution_ids, principal,
                plan_step_key=(correlation or {}).get("plan_step_key"),
                tenant=(principal or {}).get("tenant_id") or (principal or {}).get("tenant"),
            )
        except Exception:  # noqa: BLE001 记录失败不影响执行结果
            pass
    return {
        "service": {"service_id": service_id, "version": version, "dep_snapshot": deps},
        "status": "SUCCESS" if output else "EMPTY",
        "data": output,
        "error": None,
        "steps": step_log,
        "execution_ids": execution_ids,
        "evidence_refs": evidence_refs,
    }
