"""Scenario-specific input columns and semantic bindings for the offline 2.0 package."""
from dataclasses import replace

from .schema import TABLES, table


# Extended attributes do not exist for every historical row. Missing means unknown.
EXTRA = {
    "customer_orders": """order_priority int? 订单优先序
order_type code? 订单类型""",
    "customers": """penalty_threshold_days int? 客户默认违约阈值天数
penalty_rate qty? 客户默认罚金率""",
    "inventory": """reported_available qty? 原系统报告可用量
uncovered_reserved_qty qty? 超出现货的占用数量""",
    "suppliers": """standard_lt_days int? 供应商标准提前天数
rush_lt_days int? 供应商加急提前天数
lt_variability qty? 提前期波动
capacity_limit qty? 供应上限周期待核
on_time_rate qty? 供应准时率
single_source_flag flag? 来源单一标记""",
    "work_centers": """efficiency_factor qty? 资源效率
overtime_capacity_per_day hours? 每日加班上限
bottleneck_flag flag? 瓶颈标记""",
    "routings": """routing_type code? 路线类别
total_lead_time_days qty? 总提前天数
min_batch_size qty? 最小批量
max_batch_size qty? 最大批量""",
    "routing_alternatives": "applicability_condition text? 切换条件说明",
    "routing_operations": """standard_setup_hours qty? 标准准备工时
standard_process_hours qty? 单位加工工时""",
}

NEW = {
    "wo_bom_freeze": table("工单按路径冻结的版本证据", """freeze_id key 冻结记录键
prod_order_id key 工单号
freeze_batch key 冻结批次
line_path text 从根到当前自制件的行键路径
bom_id key 冻结版本头
item_id key 当前父项
plant_id key 适用厂
need_date date 独立需求日
frozen_at at 冻结时间UTC
origin code 依据来源""", (("prod_order_id", "production_orders", "prod_order_id"),
        ("bom_id", "bom_headers", "bom_id"), ("item_id", "items", "item_id"), ("plant_id", "plants", "plant_id")),
        (("prod_order_id", "freeze_batch", "line_path"),)),
    "purchase_eta_history": table("采购行预计到货时间观察历史", """observation_id key 观察键
po_id key 采购行
observed_at at 观察时刻UTC
observation_batch key 观察批次
supplier_id key 当期供应商
item_id key 物料
plant_id key 工厂
storage_location key 库位
unit code 单位
expected_arrival_date date 当次预计到货日
origin code 依据来源""", (("po_id", "purchase_orders", "po_id"), ("supplier_id", "suppliers", "supplier_id"),
        ("item_id", "items", "item_id"), ("plant_id", "plants", "plant_id"),
        ("storage_location", "storage_locations", "storage_location")), (("po_id", "observed_at"),)),
}


def schema():
    tables = {**TABLES, **NEW}
    for name, fields in EXTRA.items():
        base = tables[name]
        tables[name] = replace(base, columns=base.columns + table("", fields).columns)
    for name, missing in (("component_items", {"safety_stock"}),
                          ("routing_operations", {"standard_hours"}), ("operations", {"status"})):
        base = tables[name]
        tables[name] = replace(base, columns=tuple(replace(c, nullable=True) if c.name in missing else c
                                                  for c in base.columns))
    inventory = tables["inventory"]
    tables["inventory"] = replace(inventory, columns=tuple(
        replace(c, comment="现货减占用后可用余额，最低零，未覆盖占用另列") if c.name == "available_qty" else c
        for c in inventory.columns))
    return tables


SCHEMA = schema()
# Column to property. Keep existing precise IRIs. The other fields have record-specific owners.
BINDINGS = {
    "customer_orders": ("CustomerOrder", {"order_priority": "order_priority", "order_type": "order_type"}),
    "inventory": ("Inventory", {"reported_available": "source_reported_available",
                                "available_qty": "nonnegative_stock_balance", "in_transit_qty": "snapshot_inbound",
                                "uncovered_reserved_qty": "uncovered_reserved_qty"}),
    "finished_items": ("FinishedItem", {"item_id": "finished_item_key", "safety_stock": "safety_stock",
                                        "min_order_quantity": "min_order_quantity"}),
    "component_items": ("ComponentItem", {"item_id": "component_item_key", "safety_stock": "component_safety_stock"}),
    "operation_dependencies": ("OperationDependency", {}),
    "wo_bom_freeze": ("WorkOrderBOMFreeze", {}),
    "purchase_eta_history": ("PurchaseETAObservation", {}),
    "customers": ("Customer", {"penalty_threshold_days": "customer_penalty_days", "penalty_rate": "customer_penalty_rate"}),
    "suppliers": ("Supplier", {"standard_lt_days": "supplier_lead_days", "rush_lt_days": "supplier_rush_days",
                               "lt_variability": "supplier_variability", "capacity_limit": "capacity_limit",
                               "on_time_rate": "supplier_on_time_rate", "single_source_flag": "single_source_code"}),
    "work_centers": ("WorkCenter", {"wc_name": "wc_name", "standard_capacity_per_day": "center_daily_hours",
                                     "efficiency_factor": "center_efficiency", "bottleneck_flag": "bottleneck_code",
                                     "overtime_capacity_per_day": "center_overtime_limit"}),
    "routings": ("Routing", {"total_lead_time_days": "routing_total_lead_time", "routing_type": "routing_type",
                             "min_batch_size": "min_batch_size", "max_batch_size": "max_batch_size"}),
    "routing_operations": ("OperationTemplate", {"standard_setup_hours": "template_standard_setup",
                           "standard_process_hours": "template_standard_process", "operation_sequence": "template_op_sequence"}),
    "routing_alternatives": ("RoutingAlternative", {"applicability_condition": "route_switch_condition"}),
}
for name, prefix in (("wo_bom_freeze", "freeze"), ("purchase_eta_history", "eta"),
                     ("operation_dependencies", "op_dep")):
    BINDINGS[name][1].update({c.name: prefix + "_" + c.name for c in SCHEMA[name].columns})
