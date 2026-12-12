"""首次启动的初始化：场景数据、平台库、资产表、授权策略、示例服务。"""
from __future__ import annotations

from . import store
from .config import CONTRACTS_DIR, DATA_DIR
from .fg_json_store import read_json, write_json

ASSETS = {
    "asset:supplychain.customer_order": {
        "id": "asset:supplychain.customer_order", "kind": "B1", "version": "1.2.0",
        "status": "EFFECTIVE", "label": "客户订单",
        "mapping_version": "map_supplychain_v3", "runtime_config_version": "cfg_v7",
        "data_as_of": "2026-04-02T08:00:00+08:00", "data_source": "SAP_SNAPSHOT",
    },
    "asset:supplychain.inventory": {
        "id": "asset:supplychain.inventory", "kind": "B1", "version": "1.2.0",
        "status": "EFFECTIVE", "label": "库存",
        "mapping_version": "map_supplychain_v3", "runtime_config_version": "cfg_v7",
        "data_as_of": "2026-04-02T08:00:00+08:00", "data_source": "SAP_SNAPSHOT",
    },
    "asset:supplychain.production_order": {
        "id": "asset:supplychain.production_order", "kind": "B1", "version": "1.1.0",
        "status": "EFFECTIVE", "label": "生产工单",
        "mapping_version": "map_supplychain_v3", "runtime_config_version": "cfg_v7",
        "data_as_of": "2026-04-02T08:00:00+08:00", "data_source": "SAP_SNAPSHOT",
    },
    "asset:supplychain.work_center": {
        "id": "asset:supplychain.work_center", "kind": "B1", "version": "1.1.0",
        "status": "EFFECTIVE", "label": "工作中心",
        "mapping_version": "map_supplychain_v3", "runtime_config_version": "cfg_v7",
        "data_as_of": "2026-04-02T08:00:00+08:00", "data_source": "SAP_SNAPSHOT",
    },
    "asset:supplychain.document": {
        "id": "asset:supplychain.document", "kind": "C1", "version": "1.0.0",
        "status": "EFFECTIVE", "label": "文档语料（工艺/合同/政策）",
        "mapping_version": "map_doc_v1", "runtime_config_version": "cfg_v1",
        "data_as_of": "2026-04-02T08:00:00+08:00", "data_source": "DOC_CORPUS",
    },
    "asset:supplychain.atp_commitment": {
        "id": "asset:supplychain.atp_commitment", "kind": "B1", "version": "1.1.0",
        "status": "EFFECTIVE", "label": "交期承诺（上游 atp_commitments）",
        "mapping_version": "map_sc_v1.1", "runtime_config_version": "cfg_v1",
        "data_as_of": "2026-04-02T08:00:00+08:00", "data_source": "A_B_C_DELIVERY",
    },
    "asset:supplychain.customer": {
        "id": "asset:supplychain.customer", "kind": "B1", "version": "1.1.0",
        "status": "EFFECTIVE", "label": "客户（上游 customers）",
        "mapping_version": "map_sc_v1.1", "runtime_config_version": "cfg_v1",
    },
    "asset:supplychain.finished_item": {
        "id": "asset:supplychain.finished_item", "kind": "B1", "version": "1.1.0",
        "status": "EFFECTIVE", "label": "成品物料（上游 finished_items）",
        "mapping_version": "map_sc_v1.1", "runtime_config_version": "cfg_v1",
    },
    "asset:supplychain.supplier": {
        "id": "asset:supplychain.supplier", "kind": "B1", "version": "1.1.0",
        "status": "EFFECTIVE", "label": "供应商（上游 suppliers）",
        "mapping_version": "map_sc_v1.1", "runtime_config_version": "cfg_v1",
    },
    "asset:supplychain.bom_level": {
        "id": "asset:supplychain.bom_level", "kind": "B1", "version": "1.1.0",
        "status": "EFFECTIVE", "label": "BOM 层级（上游 bom_items）",
        "mapping_version": "map_sc_v1.1", "runtime_config_version": "cfg_v1",
    },
    "asset:supplychain.routing": {
        "id": "asset:supplychain.routing", "kind": "B1", "version": "1.1.0",
        "status": "EFFECTIVE", "label": "工艺路线（上游 routings）",
        "mapping_version": "map_sc_v1.1", "runtime_config_version": "cfg_v1",
    },
    "asset:supplychain.operation": {
        "id": "asset:supplychain.operation", "kind": "B1", "version": "1.1.0",
        "status": "EFFECTIVE", "label": "工序（上游 operations）",
        "mapping_version": "map_sc_v1.1", "runtime_config_version": "cfg_v1",
    },
    "6e06968946e1884650d4a753851ec88d": {
        "id": "6e06968946e1884650d4a753851ec88d",
        "kind": "B2_METRIC",
        "version": "v1",
        "status": "EFFECTIVE",
        "label": "物料缺口数量",
        "b2_object_id": "metric-shortage-qty",
        "handler_ref": "metric.shortage-qty.real",
        "digest": "8043641b85a3d1c8d7a7eb54a0939faf3237f002c55c4d351e51d04ca6a15704",
        "execution_readiness": "READY",
    },
    "asset:supplychain.revoked_example": {
        "id": "asset:supplychain.revoked_example", "kind": "B1", "version": "0.9.0",
        "status": "REVOKED", "label": "已撤销资产（用于错误码演示）",
    },
}

ROLES = {
    "policy_id": "mock-g1-v1",
    "users": {
        "u_planner": {
            "roles": ["planner"],
            "obligations": [{"type": "ROW_FILTER", "scope": {"plantId": ["PLANT1"]}}],
        },
        "u_manager": {"roles": ["manager"], "obligations": []},
        "u_warehouse": {
            "roles": ["warehouse"],
            "obligations": [{"type": "ROW_FILTER", "scope": {"plantId": ["PLANT1"]}}],
        },
    },
    "default_roles": [],
}


def _prop(spec: str) -> dict:
    """把 "string" / "opt:string:PLANT1" 这种简写转成 JSON Schema 属性。"""
    s = str(spec)
    default = None
    if s.startswith("opt:"):
        s = s[4:]
        if ":" in s:
            s, default = s.split(":", 1)
    prop: dict = {"type": "string" if s == "string" else "number"}
    if default is not None:
        prop["default"] = float(default) if prop["type"] == "number" else default
    return prop


def _svc(sid: str, purpose: str, inputs: dict, steps: list, mapping: dict,
         tests: list | None = None) -> dict:
    """拼一个服务定义，省掉重复字段。"""
    props = {k: _prop(v) for k, v in inputs.items()}
    required = [k for k, v in inputs.items() if not str(v).startswith("opt:")]
    return {
        "service_id": sid, "version": "1.0.0", "kind": "SCENARIO",
        "purpose": purpose,
        "input_schema": {"type": "object", "required": required, "properties": props},
        "output_schema": {
            "type": "object",
            "properties": {k: {} for k in mapping},
            "required": list(mapping),
        },
        "dependencies": {"assets": ["asset:supplychain.customer_order",
                                    "asset:supplychain.inventory",
                                    "asset:supplychain.production_order"],
                         "capabilities": ["RELATIONAL_SEMANTIC_QUERY", "BASIC_METRIC", "BASIC_RULE"]},
        "steps": steps,
        "constraints": {"max_steps": 8, "timeout_ms": 8000, "fail_policy": "FAIL_FAST"},
        "tests": tests or [],
        "output_mapping": mapping,
    }


SCENARIO_SERVICES: list[tuple[dict, str]] = [
    (_svc(
        "svc.scenario.rush-insert",
        "场景A 加急插单：查库存与最早完工，判断能否承诺，并给出置信度与风险等级",
        {"order_id": "string", "plant_id": "opt:string:PLANT1"},
        [
            {"id": "s1", "type": "D_CALL", "capability_type": "RELATIONAL_SEMANTIC_QUERY",
             "payload": {"entity_type": "CustomerOrder",
                         "filters": [{"property": "orderId", "operator": "eq",
                                      "value": "$input.order_id"}]},
             "output_as": "order", "on_empty": "FAIL"},
            {"id": "s2", "type": "D_CALL", "capability_type": "BASIC_METRIC",
             "metric_ref": "metric.inventory.available",
             "payload": {"item": "$order.itemId", "plant": "$input.plant_id"},
             "output_as": "inv"},
            {"id": "s3", "type": "D_CALL", "capability_type": "BASIC_METRIC",
             "metric_ref": "metric.order.earliest_completion",
             "payload": {"order": "$order.orderId"}, "output_as": "earliest"},
            {"id": "s4", "type": "D_CALL", "capability_type": "BASIC_RULE",
             "rule_ref": "rule.atp.can_commit",
             "payload": {"inputs": {"qty": "$order.quantity", "available": "$inv.value",
                                    "earliest": "$earliest.value",
                                    "requested_date": "$order.requestedDate"}},
             "output_as": "verdict"},
            {"id": "s5", "type": "D_CALL", "capability_type": "BASIC_METRIC",
             "metric_ref": "metric.commitment.confidence",
             "payload": {"shortages": "$verdict.detail.gap",
                         "priorityLevel": "$order.orderPriority"},
             "output_as": "conf"},
        ],
        {"can_commit": "$verdict.value", "gap": "$verdict.detail.gap",
         "earliest": "$earliest.value", "confidence": "$conf.value",
         "risk_level": "$conf.detail.risk_level",
         "reason_chain": "$verdict.detail.reason_chain"},
        [{"name": "SO1001 缺口 160，不可承诺", "given": {"order_id": "SO1001"},
          "expect": {"can_commit": False, "gap": 160}}],
    ), "2026-11-21T10:00:00+08:00"),

    (_svc(
        "svc.scenario.qty-increase",
        "场景B 数量上调：按新数量重算缺口与重复承诺，并估算延期代价",
        {"order_id": "string", "new_qty": "number", "delay_days": "opt:number:3"},
        [
            {"id": "s1", "type": "D_CALL", "capability_type": "RELATIONAL_SEMANTIC_QUERY",
             "payload": {"entity_type": "CustomerOrder",
                         "filters": [{"property": "orderId", "operator": "eq",
                                      "value": "$input.order_id"}]},
             "output_as": "order", "on_empty": "FAIL"},
            {"id": "s2", "type": "D_CALL", "capability_type": "BASIC_METRIC",
             "metric_ref": "metric.inventory.available",
             "payload": {"item": "$order.itemId", "plant": "PLANT1"}, "output_as": "inv"},
            {"id": "s3", "type": "D_CALL", "capability_type": "BASIC_RULE",
             "rule_ref": "rule.inventory.no_double_commit",
             "payload": {"inputs": {"committed": "$inv.detail.reserved",
                                    "qty": "$input.new_qty",
                                    "available": "$inv.detail.onHand"}},
             "output_as": "dbl"},
            {"id": "s4", "type": "D_CALL", "capability_type": "BASIC_METRIC",
             "metric_ref": "metric.order.priority_downgrade_cost",
             "payload": {"order": "$order.orderId", "delayDays": "$input.delay_days"},
             "output_as": "cost"},
        ],
        {"no_double_commit": "$dbl.value", "over_by": "$dbl.detail.over_by",
         "available": "$inv.value", "downgrade_cost": "$cost.value",
         "reason_chain": "$dbl.detail.reason_chain"},
        [{"name": "SO1001 上调到 300 会超量", "given": {"order_id": "SO1001", "new_qty": 300},
          "expect": {"no_double_commit": False}}],
    ), "2026-11-21T10:00:00+08:00"),

    (_svc(
        "svc.scenario.material-delay",
        "场景C 关键物料延迟：看在途时效、是否有已批准替代、供应商提前期与风险",
        {"item_id": "string", "required_date": "string", "supplier": "opt:string:SUP001"},
        [
            {"id": "s1", "type": "D_CALL", "capability_type": "BASIC_RULE",
             "rule_ref": "rule.inventory.inbound_window",
             "payload": {"inputs": {"itemId": "$input.item_id",
                                    "requiredDate": "$input.required_date"}},
             "output_as": "inbound"},
            {"id": "s2", "type": "D_CALL", "capability_type": "BASIC_RULE",
             "rule_ref": "rule.bom.alternative_allowed",
             "payload": {"inputs": {"bomItemId": "$input.item_id"}}, "output_as": "alt"},
            {"id": "s3", "type": "D_CALL", "capability_type": "BASIC_METRIC",
             "metric_ref": "metric.supplier.lead_time",
             "payload": {"supplier": "$input.supplier"}, "output_as": "lt"},
            {"id": "s4", "type": "D_CALL", "capability_type": "BASIC_METRIC",
             "metric_ref": "metric.supplier.delivery_score",
             "payload": {"supplier": "$input.supplier"}, "output_as": "perf"},
        ],
        {"inbound_ok": "$inbound.value", "eta": "$inbound.detail.eta",
         "alternative_allowed": "$alt.value", "lead_time_days": "$lt.value",
         "supplier_score": "$perf.value", "grade": "$perf.detail.grade"},
        [{"name": "COMP_CHIP_X1 延迟，4-5 前到不了", "given": {"item_id": "COMP_CHIP_X1",
          "required_date": "2026-04-05"}, "expect": {"inbound_ok": False}}],
    ), "2026-11-21T10:00:00+08:00"),

    (_svc(
        "svc.scenario.capacity-bottleneck",
        "场景D 瓶颈工作中心：算日产能、判是否超负荷、加班成本与约束",
        {"work_center": "string", "load_hours": "number", "overtime_hours": "opt:number:2"},
        [
            {"id": "s1", "type": "D_CALL", "capability_type": "BASIC_METRIC",
             "metric_ref": "metric.wc.daily_capacity",
             "payload": {"workCenter": "$input.work_center"}, "output_as": "cap"},
            {"id": "s2", "type": "D_CALL", "capability_type": "BASIC_RULE",
             "rule_ref": "rule.capacity.overload",
             "payload": {"inputs": {"load": "$input.load_hours", "capacity": "$cap.value"}},
             "output_as": "over"},
            {"id": "s3", "type": "D_CALL", "capability_type": "BASIC_METRIC",
             "metric_ref": "metric.wc.overtime_cost",
             "payload": {"workCenter": "$input.work_center",
                         "hours": "$input.overtime_hours"}, "output_as": "ot"},
            {"id": "s4", "type": "D_CALL", "capability_type": "BASIC_RULE",
             "rule_ref": "rule.overtime.cost_limit",
             "payload": {"inputs": {"workCenter": "$input.work_center",
                                    "hours": "$input.overtime_hours", "threshold": 1000}},
             "output_as": "otok"},
        ],
        {"capacity": "$cap.value", "overloaded": "$over.value",
         "overtime_cost": "$ot.value", "overtime_ok": "$otok.value",
         "overtime_missing": "$ot.detail.missing"},
        [{"name": "WC_SMT_01 负荷 20h 超产能 14.4h", "given": {"work_center": "WC_SMT_01",
          "load_hours": 20}, "expect": {"overloaded": True}}],
    ), "2026-11-21T10:00:00+08:00"),
]


def ensure() -> dict[str, object]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    out: dict[str, object] = {}

    # 优先用上游 A/B/C 的库；没有才回退本地 CSV
    from . import scenario, upstream
    if scenario.use_upstream():
        out["source"] = "upstream(A/B/C)"
    else:
        built = upstream.build_db()
        if built.get("ok"):
            out["source"] = "upstream(A/B/C)"
        else:
            out["source"] = "local-csv"
            out["scenario"] = scenario.build()

    store.init()
    out["platform"] = "ok"
    removed = store.purge_test_services()
    if removed:
        out["purged_test_services"] = removed

    assets_file = DATA_DIR / "assets.json"
    if not assets_file.exists():
        write_json(assets_file, ASSETS)
    out["assets"] = len(ASSETS)

    roles_file = DATA_DIR / "roles.json"
    if not roles_file.exists():
        write_json(roles_file, ROLES)
    out["roles"] = len(ROLES["users"])

    # 示例服务：把契约样例补全成可执行的定义
    svc_file = CONTRACTS_DIR / "examples" / "service_definition.delivery_commit.json"
    if svc_file.exists() and not store.get_service("svc.delivery.commit-check", "1.0.0"):
        defn = read_json(svc_file)
        defn["input_schema"] = {
            "type": "object", "required": ["order_id"],
            "properties": {"order_id": {"type": "string"}, "plant_id": {"type": "string", "default": "PLANT1"}},
        }
        defn["steps"] = [
            {"id": "s1", "type": "D_CALL", "capability_type": "RELATIONAL_SEMANTIC_QUERY",
             "payload": {"entity_type": "CustomerOrder",
                         "filters": [{"property": "orderId", "operator": "eq", "value": "$input.order_id"}]},
             "output_as": "order", "on_empty": "FAIL"},
            {"id": "s2", "type": "D_CALL", "capability_type": "BASIC_METRIC",
             "metric_ref": "metric.inventory.available",
             "payload": {"item": "$order.itemId", "plant": "$input.plant_id"},
             "output_as": "inv"},
            {"id": "s3", "type": "D_CALL", "capability_type": "BASIC_METRIC",
             "metric_ref": "metric.order.earliest_completion",
             "payload": {"order": "$order.orderId"},
             "output_as": "earliest"},
            {"id": "s4", "type": "D_CALL", "capability_type": "BASIC_RULE",
             "rule_ref": "rule.atp.can_commit",
             "payload": {"inputs": {"qty": "$order.quantity", "available": "$inv.value",
                                    "earliest": "$earliest.value",
                                    "requested_date": "$order.requestedDate"}},
             "output_as": "verdict"},
        ]
        defn["output_mapping"] = {
            "can_commit": "$verdict.value",
            "gap": "$verdict.detail.gap",
            "earliest": "$earliest.value",
            "reason_chain": "$verdict.detail.reason_chain",
        }
        # 自测期望按真实数据校准：SO1001 要 180 件，PLANT1 可用 20 → 不可承诺、缺口 160
        defn["tests"] = [
            {"name": "SO1001 库存不足，不可承诺",
             "given": {"order_id": "SO1001"},
             "expect": {"can_commit": False, "gap": 160}},
            {"name": "SO1003 低于最小批量，不可承诺",
             "given": {"order_id": "SO1003"},
             "expect": {"can_commit": False}},
        ]
        store.save_service(defn, "2026-11-15T00:00:00+08:00")
        out["service"] = defn["service_id"]

    # 四个 ATP 场景服务（对齐 Onto-SupplyChain 的 demo_scenarios）
    for defn, ts in SCENARIO_SERVICES:
        if not store.get_service(defn["service_id"], defn["version"]):
            store.save_service(defn, ts)
            out.setdefault("scenarios", []).append(defn["service_id"])
        if not any(r["service_id"] == defn["service_id"]
                   for r in store.list_releases()):
            store.save_release(defn["service_id"], defn["version"], "default",
                               {"allow_roles": ["planner", "manager"]}, ts)
            store.set_service_status(defn["service_id"], defn["version"], "PUBLISHED")
    try:
        _upgrade_scenario_defs()
        out["upgraded_scenarios"] = True
    except Exception as exc:  # noqa: BLE001
        out["upgrade_error"] = f"{type(exc).__name__}: {exc}"
    return out

def _upgrade_scenario_defs() -> None:
    """给场景服务补入参与承诺输出（#242/#243）。

    已存在的库里定义是旧的，这里做一次幂等升级：只补字段，不重建服务。
    """
    add_inputs = {
        "svc.scenario.rush-insert": {"insert_quantity": {"type": "number"},
                                      "requested_date": {"type": "string"}},
        "svc.scenario.material-delay": {"delay_days": {"type": "number", "default": 3}},
        "svc.scenario.qty-increase": {"requested_date": {"type": "string"}},
        "svc.scenario.capacity-bottleneck": {"period_start": {"type": "string"}},
    }
    for sid, extra in add_inputs.items():
        record = store.get_service_record(sid)
        if not record:
            continue
        defn, original_status = record
        schema = defn.setdefault("input_schema", {"type": "object", "properties": {}})
        props = schema.setdefault("properties", {})
        changed = False
        for k, v in extra.items():
            if k not in props:
                props[k] = v
                changed = True
        mapping = dict(defn.get("output_mapping") or {})
        for field in ("commitment", "gaps", "options", "gaps_basis"):
            mapping.setdefault(field, f"${field}")
        defn["output_mapping"] = mapping
        output_schema = {
            "type": "object",
            "properties": {
                **{k: {} for k in mapping},
                "commitment": {
                    "type": "object",
                    "required": ["date", "type", "confidence", "risk"],
                    "properties": {
                        "date": {"type": "string"},
                        "type": {"type": "string"},
                        "confidence": {"type": "integer", "minimum": 0, "maximum": 100},
                        "risk": {"type": "string"},
                    },
                },
                "gaps": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "required": ["item", "required", "available", "gap"],
                        "properties": {
                            "item": {"type": "string"},
                            "required": {"type": "number"},
                            "available": {"type": "number"},
                            "gap": {"type": "number"},
                        },
                    },
                },
                "options": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "required": ["name", "date"],
                        "properties": {
                            "name": {"type": "string"},
                            "date": {"type": "string"},
                            "cost": {},
                        },
                    },
                },
                "gaps_basis": {
                    "type": "object",
                    "required": [
                        "base_qty", "fg_available", "produce_qty",
                        "total_gap", "earliest_arrival",
                    ],
                    "properties": {
                        "base_qty": {"type": "number"},
                        "fg_available": {"type": "number"},
                        "produce_qty": {"type": "number"},
                        "total_gap": {"type": "number"},
                        "earliest_arrival": {"type": ["string", "null"]},
                    },
                },
            },
            "required": list(mapping),
        }
        if defn.get("output_schema") != output_schema:
            defn["output_schema"] = output_schema
            changed = True
        if not defn.get("output_commitment"):
            defn["output_commitment"] = True
            changed = True
        if changed:
            store.save_service(defn, "2026-11-29T20:00:00+08:00")
            if original_status in ("PUBLISHED", "DEPRECATED", "RETIRED"):
                store.set_service_status(
                    sid,
                    defn["version"],
                    original_status,
                )

