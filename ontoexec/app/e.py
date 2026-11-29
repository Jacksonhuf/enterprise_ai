"""E：定义 / 目录 / 发布 / 调用。

E 不建独立执行引擎——每次调用都走 D，共享同一条执行与取证链。
"""
from __future__ import annotations

import copy
import uuid
from datetime import datetime, timezone
from typing import Any

from jsonschema import Draft7Validator, SchemaError

from . import contracts, d, store
from .errors import DeError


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
    if "value" in (data or {}):
        return data
    rows = data.get("rows") or []
    if len(rows) == 1 and not data.get("value"):
        return dict(rows[0])
    if data.get("row_count") == 1 and rows:
        return dict(rows[0])
    return data


def _bom_gaps(item_id: str, qty: float) -> list[dict[str, Any]]:
    """BOM 单层展开算子件缺口。走受控查询适配器，不直连库。"""
    from .adapters import MockC2Adapter
    c2 = MockC2Adapter()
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
        need = qty * per * scrap
        inv_rows = c2.execute({"entity_type": "Inventory", "filters": [
            {"property": "itemId", "operator": "eq", "value": child},
            {"property": "plantId", "operator": "eq", "value": "PLANT1"}]}, {})["rows"]
        avail = 0.0
        if inv_rows:
            i0 = inv_rows[0]
            avail = (float(i0.get("onHand") or 0) + float(i0.get("inTransit") or 0)
                     - float(i0.get("reserved") or 0))
        gaps.append({"item": child, "required": round(need, 1),
                     "available": round(avail, 1),
                     "gap": round(max(0.0, need - avail), 1)})
    return gaps


def _synthesize_commitment(scope: dict[str, Any], inputs: dict[str, Any],
                           data: dict[str, Any]) -> None:
    """给场景服务补"承诺结论 + 缺口明细 + 候选方案"（v0 估算，口径待与参考引擎对齐）。"""
    order = scope.get("order") or {}
    item = order.get("itemId")
    qty = (inputs.get("new_qty") or inputs.get("insert_quantity")
           or order.get("quantity") or 0)
    requested = (inputs.get("requested_date") or order.get("requestedDate")
                 or order.get("requested_date") or "2026-04-12")
    try:
        qty = float(qty)
    except Exception:  # noqa: BLE001
        qty = 0.0

    gaps = _bom_gaps(item, qty) if item else []
    total_gap = round(sum(g["gap"] for g in gaps), 1)
    alt = bool(data.get("alternative_allowed"))

    if total_gap <= 0:
        commitment = {"date": requested, "type": "标准", "confidence": 85, "risk": "低"}
    elif alt:
        commitment = {"date": requested, "type": "替代料", "confidence": 65, "risk": "中"}
    else:
        commitment = {"date": requested, "type": "加班", "confidence": 55, "risk": "高"}

    options = [
        {"name": "标准（补料后生产）", "date": requested, "cost": None},
        {"name": "加班赶工", "date": requested, "cost": data.get("overtime_cost")},
    ]
    if alt:
        options.append({"name": "用替代料", "date": requested, "cost": None})

    data["commitment"] = commitment
    data["gaps"] = gaps
    data["options"] = options
    data["commitment_note"] = ("v0 估算：承诺日取订单要求日期，缺口按 BOM 单层展开、"
                               "可用量取库存快照；口径待与参考引擎逐项对齐。")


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
    from .fg_context import authorization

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
        env = {
            "task_id": f"tsk_{task_namespace}_{sid}",
            "capability_type": cap,
            "target": {
                "asset_id": step.get("target_asset") or default_asset,
            },
            "payload": payload,
            "execution_options": {"limit": 100, "timeout_ms": 5000},
            "correlation_context": {"request_id": rid,
                                    "application_id": (correlation or {}).get("application_id", "e-runtime")},
            "principal_context": principal or {},
        }
        try:
            result, _ = d.handle(env)
        except DeError as e:
            raise
        execution_ids.append(result["execution_id"])
        evidence_refs.append(result.get("evidence_ref"))

        if result["status"] == "FAILED":
            step_log.append({
                "id": sid,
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
        step_log.append({"id": sid, "status": result["status"],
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
    return {
        "service": {"service_id": service_id, "version": version, "dep_snapshot": deps},
        "status": "SUCCESS" if output else "EMPTY",
        "data": output,
        "error": None,
        "steps": step_log,
        "execution_ids": execution_ids,
        "evidence_refs": evidence_refs,
    }





