"""扩展能力：B2.2 其余计算与 B2.3 其余规则。

口径参考 Onto-SupplyChain 的 ATP 引擎（`backend/services/atp/engine.py`）：
置信度打分、加班/替代成本、物料齐套日期等都是那套实现的简化移植。
所有指标/规则都直接读下游 A/B/C 的库（`data/upstream.db`），不复制明细。
"""
from __future__ import annotations

from datetime import date, datetime
import os
from typing import Any, Callable

from . import scenario
from .errors import DeError


def _rows(sql: str, params: tuple = ()) -> list[dict[str, Any]]:
    with scenario.transaction() as c:
        return [dict(r) for r in c.execute(sql, params).fetchall()]


def _one(sql: str, params: tuple = ()) -> dict[str, Any] | None:
    rows = _rows(sql, params)
    return rows[0] if rows else None


def _day(value: Any) -> date | None:
    if not value:
        return None
    s = str(value)[:10]
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except ValueError:
        return None


def _f(v: Any, default: float = 0.0) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


# ---------------------------------------------------------------- 指标
def m_projected_otd_rate(args: dict[str, Any]) -> dict[str, Any]:
    """预计准时交付率：forecast_end ≤ requested_date 的工单占比。

    注意：这是**预测口径**（用生产工单预计完工日），不是实际交付；演示库没有
    actual_delivery_date，实际 OTD 需要业务系统补交付实绩。
    """
    rows = _rows(
        """SELECT co.order_id, co.requested_date, po.forecast_end
             FROM customer_orders co JOIN production_orders po ON po.order_id = co.order_id"""
    )
    pairs = [(r.get("requested_date"), r.get("forecast_end")) for r in rows]
    usable = [(req, fe) for req, fe in pairs if _day(req) and _day(fe)]
    if not usable:
        return {"value": None, "detail": {"reason": "NO_ROW", "rows": len(rows),
                                          "hint": "缺少可比较的 requested_date / forecast_end"}}
    on_time = sum(1 for req, fe in usable if _day(fe) <= _day(req))
    return {"value": round(on_time / len(usable), 4), "detail": {
        "on_time": on_time, "total": len(usable), "scope": "预计口径",
        "formula": "count(forecast_end ≤ requested_date) / count(*)"}}


def m_operation_duration(args: dict[str, Any]) -> dict[str, Any]:
    """CALC-002 工序实际占用时间 = 准备 + 单件加工×数量 + 排队 + 搬运。"""
    op_id = args.get("opId")
    if op_id:
        op = _one("SELECT * FROM operations WHERE op_id = ?", (op_id,))
    else:
        op = _one("SELECT * FROM operations WHERE wo_id = ? ORDER BY op_sequence LIMIT 1",
                  (args.get("woId"),))
    if not op:
        return {"value": None, "detail": "工序不存在", "rows": []}
    qty = _f(args.get("qty"), _f(op.get("planned_quantity"), 1) or 1)
    setup = _f(op.get("setup_time_hours"))
    run = _f(op.get("process_time_per_unit_hours")) * qty
    queue = _f(op.get("queue_time_hours"))
    move = _f(op.get("move_time_hours"))
    total = setup + run + queue + move
    return {
        "value": round(total, 2),
        "detail": {"setup": setup, "run": round(run, 2), "queue": queue,
                   "move": move, "qty": qty,
                   "formula": "setup + process×qty + queue + move"},
        "rows": [op],
    }


def m_overtime_cost(args: dict[str, Any]) -> dict[str, Any]:
    """CALC-005 加班额外成本 = 加班小时 × 加班费率。"""
    wc = _one("SELECT * FROM work_centers WHERE wc_id = ?", (args.get("workCenter"),))
    if not wc:
        return {"value": None, "detail": "工作中心不存在", "rows": []}
    hours = _f(args.get("hours"), _f(wc.get("overtime_capacity_per_day")))
    rate_raw = wc.get("overtime_cost_rate")
    if rate_raw is None:
        # 下游 work_centers.overtime_cost_rate 目前为空，这里如实报缺数据，不臆造费率
        return {"value": None,
                "detail": {"hours": hours, "rate": None,
                           "missing": "work_centers.overtime_cost_rate 为空",
                           "formula": "hours × rate"},
                "rows": [wc]}
    rate = _f(rate_raw)
    return {
        "value": round(hours * rate, 2),
        "detail": {"hours": hours, "rate": rate, "formula": "hours × rate"},
        "rows": [wc],
    }


def m_priority_downgrade_cost(args: dict[str, Any]) -> dict[str, Any]:
    """CALC-006 订单优先级降级风险代价 = 数量 × 罚率 × 延期天数。"""
    row = _one(
        """SELECT co.quantity, c.customer_name, c.priority_level, c.penalty_rate,
                  c.penalty_threshold_days, c.max_penalty_cap
           FROM customer_orders co JOIN customers c ON c.customer_id = co.customer_id
           WHERE co.order_id = ?""", (args.get("order"),))
    if not row:
        return {"value": None, "detail": "订单不存在", "rows": []}
    days = int(_f(args.get("delayDays"), 1))
    threshold = int(_f(row.get("penalty_threshold_days")))
    billable = max(0, days - threshold)
    qty = _f(row.get("quantity"))
    rate = _f(row.get("penalty_rate"))
    cost = qty * rate * billable
    cap = _f(row.get("max_penalty_cap"))
    capped = min(cost, cap) if cap > 0 else cost
    return {
        "value": round(capped, 2),
        "detail": {"qty": qty, "rate": rate, "delay_days": days,
                   "threshold_days": threshold, "billable_days": billable,
                   "capped_by": cap, "formula": "qty × rate × max(0, days − threshold)"},
        "rows": [row],
    }


def m_supplier_lead_time(args: dict[str, Any]) -> dict[str, Any]:
    """CALC-007 非线性提前期 = 标准提前期 × (1 + 波动系数)。"""
    s = _one("SELECT * FROM suppliers WHERE supplier_id = ?", (args.get("supplier"),))
    if not s:
        return {"value": None, "detail": "供应商不存在", "rows": []}
    base = _f(s.get("standard_lt_days"))
    var = _f(s.get("lt_variability"))
    return {
        "value": round(base * (1 + var), 2),
        "detail": {"standard_days": base, "variability": var,
                   "rush_days": s.get("rush_lt_days"),
                   "formula": "standard × (1 + variability)"},
        "rows": [s],
    }


def m_completion_deviation(args: dict[str, Any]) -> dict[str, Any]:
    """CALC-008 交期/完工偏差（天）= 预计完工 − 承诺日。"""
    row = _one(
        """SELECT po.wo_id, po.forecast_end, po.planned_end, po.actual_end,
                  co.committed_date, co.requested_date
           FROM production_orders po
           LEFT JOIN customer_orders co ON co.order_id = po.order_id
           WHERE po.order_id = ? ORDER BY po.wo_id LIMIT 1""", (args.get("order"),))
    if not row:
        return {"value": None, "detail": "工单不存在", "rows": []}
    finish = _day(row.get("actual_end") or row.get("forecast_end") or row.get("planned_end"))
    base = _day(row.get("committed_date") or row.get("requested_date"))
    if not finish or not base:
        return {"value": None, "detail": "缺少日期", "rows": [row]}
    days = (finish - base).days
    return {
        "value": days,
        "detail": {"finish": finish.isoformat(), "committed": base.isoformat(),
                   "late": days > 0, "formula": "finish − committed"},
        "rows": [row],
    }


def m_supplier_delivery_score(args: dict[str, Any]) -> dict[str, Any]:
    """CALC-009 供应商交付绩效 = 0.5×准时率 + 0.3×合格率 + 0.2×(1 − min(延迟/10, 1))。"""
    s = _one("SELECT * FROM suppliers WHERE supplier_id = ?", (args.get("supplier"),))
    if not s:
        return {"value": None, "detail": "供应商不存在", "rows": []}
    on_time = _f(s.get("on_time_rate"))
    quality = _f(s.get("quality_pass_rate"))
    avg_delay = _f(s.get("average_delay_days"))
    score = on_time * 0.5 + quality * 0.3 + (1 - min(avg_delay / 10, 1)) * 0.2
    return {
        "value": round(score, 3),
        "detail": {"on_time": on_time, "quality": quality, "avg_delay_days": avg_delay,
                   "grade": "A" if score >= 0.9 else "B" if score >= 0.8 else "C",
                   "formula": "0.5×onTime + 0.3×quality + 0.2×(1 − min(delay/10,1))"},
        "rows": [s],
    }


def m_commitment_confidence(args: dict[str, Any]) -> dict[str, Any]:
    """CALC-010 承诺置信度 = 85 起，按缺料/加班/替代/客户/供应商/瓶颈加减，夹在 40–98。

    加减项移植自参考实现的 `_score_confidence`。
    """
    score = 85.0
    applied: list[str] = []
    if not args.get("shortages"):
        score += 5
        applied.append("无缺料 +5")
    if args.get("includeOvertime"):
        score -= 3
        applied.append("依赖加班 −3")
    if args.get("usesAlternative"):
        score -= 5
        applied.append("使用替代料 −5")
    if str(args.get("priorityLevel") or "").upper() == "VIP":
        score += 2
        applied.append("VIP 客户 +2")
    if args.get("singleSource"):
        score -= 10
        applied.append("单一来源 −10")
    on_time = args.get("onTimeRate")
    if on_time is not None and _f(on_time) < 0.85:
        score -= 8
        applied.append("供应商准时率 < 85% −8")
    pressure = args.get("bottleneckPressure")
    if pressure is not None:
        if _f(pressure) > 0.95:
            score -= 8
            applied.append("瓶颈负荷 > 95% −8")
        elif _f(pressure) > 0.85:
            score -= 5
            applied.append("瓶颈负荷 > 85% −5")
    score = max(40.0, min(98.0, score))
    risk = "Low" if score >= 90 else "Medium" if score >= 75 else "High"
    return {
        "value": round(score, 1),
        "detail": {"risk_level": risk, "adjustments": applied,
                   "formula": "85 ± 调整项，夹在 [40, 98]"},
        "rows": [],
    }


# ---------------------------------------------------------------- 规则
def r_vip_protect(inputs: dict[str, Any]) -> dict[str, Any]:
    """RULE-002 VIP 客户订单保护：不允许降级。"""
    level = str(inputs.get("priorityLevel") or "").upper()
    action = str(inputs.get("action") or "DOWNGRADE").upper()
    ok = not (level == "VIP" and action == "DOWNGRADE")
    return {"value": ok, "detail": {
        "priority_level": level, "action": action,
        "reason_chain": [] if ok else ["VIP 客户的订单不允许降级"]}}


def r_no_double_commit(inputs: dict[str, Any]) -> dict[str, Any]:
    """RULE-004 库存不可重复承诺：已承诺 + 本次 ≤ 可用。"""
    committed = _f(inputs.get("committed"))
    qty = _f(inputs.get("qty"))
    available = _f(inputs.get("available"))
    ok = committed + qty <= available
    gap = max(0, int(committed + qty - available))
    return {"value": ok, "detail": {
        "committed": committed, "qty": qty, "available": available, "over_by": gap,
        "reason_chain": [] if ok else [f"重复承诺超量 {gap} 件"]}}


def r_inbound_window(inputs: dict[str, Any]) -> dict[str, Any]:
    """RULE-005 在途库存时效：最早到货 ≤ 需求日。"""
    item = inputs.get("itemId")
    need = _day(inputs.get("requiredDate"))
    rows = _rows(
        """SELECT expected_arrival_date, quantity, status FROM inventory_inbound
           WHERE item_id = ? AND status IN ('Planned','Delayed')
           ORDER BY expected_arrival_date LIMIT 1""", (item,))
    if not rows:
        return {"value": False, "detail": {"item_id": item,
                                           "reason_chain": ["没有在途记录"]}}
    eta = _day(rows[0].get("expected_arrival_date"))
    ok = bool(eta and need and eta <= need)
    return {"value": ok, "detail": {
        "item_id": item, "eta": eta.isoformat() if eta else None,
        "required": need.isoformat() if need else None,
        "status": rows[0].get("status"),
        "reason_chain": [] if ok else ["在途到货晚于需求日"]}}


def r_alternative_allowed(inputs: dict[str, Any]) -> dict[str, Any]:
    """RULE-006 替代料使用约束：必须存在已批准的替代。"""
    bom_item = inputs.get("bomItemId") or inputs.get("itemId")
    rows = _rows(
        """SELECT ba.alt_item_id, ba.approval_status, ba.substitution_ratio
           FROM bom_alternatives ba JOIN bom_items bi ON bi.bom_item_id = ba.bom_item_id
           WHERE ba.bom_item_id = ? OR bi.child_item_id = ?""", (bom_item, bom_item))
    approved = [r for r in rows if str(r.get("approval_status")).lower() == "approved"]
    ok = bool(approved)
    return {"value": ok, "detail": {
        "item": bom_item, "candidates": rows, "approved": len(approved),
        "reason_chain": [] if ok else ["没有已批准的替代料"]}}


def r_no_skip(inputs: dict[str, Any]) -> dict[str, Any]:
    """RULE-007 工序不可跳过：已开工工序必须是连续前缀。"""
    wo = inputs.get("woId")
    rows = _rows("SELECT op_sequence, status, completion_percentage FROM operations "
                 "WHERE wo_id = ? ORDER BY op_sequence", (wo,))
    if not rows:
        return {"value": False, "detail": {"wo_id": wo, "reason_chain": ["无工序记录"]}}
    touched = [_f(r.get("completion_percentage")) > 0 or
               str(r.get("status")) in ("InProgress", "Completed") for r in rows]
    # 前缀性质：一旦出现未开工，后面不允许再出现已开工
    seen_gap = False
    ok = True
    for t in touched:
        if not t:
            seen_gap = True
        elif seen_gap:
            ok = False
    skipped = [r["op_sequence"] for r, t in zip(rows, touched) if t and not ok]
    return {"value": ok, "detail": {
        "wo_id": wo, "sequences": [r["op_sequence"] for r in rows],
        "reason_chain": [] if ok else [f"存在跳跃开工：{skipped}"]}}


def r_shelf_life(inputs: dict[str, Any]) -> dict[str, Any]:
    """RULE-008 物料保质期：库龄 ≤ 保质期。"""
    item = inputs.get("itemId")
    row = _one("SELECT shelf_life_days, item_description FROM finished_items WHERE item_id = ?",
               (item,))
    if not row:
        return {"value": False, "detail": {"item": item, "reason_chain": ["物料不存在"]}}
    life_raw = row.get("shelf_life_days")
    age = int(_f(inputs.get("ageDays")))
    if life_raw is None:
        # 下游 finished_items.shelf_life_days 目前为空，如实报缺数据
        return {"value": None, "detail": {
            "item": item, "age_days": age, "shelf_life_days": None,
            "missing": "finished_items.shelf_life_days 为空",
            "reason_chain": ["缺少保质期数据，规则无法判定"]}}
    life = _f(life_raw)
    if life <= 0:
        return {"value": True, "detail": {"item": item, "shelf_life_days": 0,
                                          "reason_chain": ["无保质期约束"]}}
    ok = age <= life
    return {"value": ok, "detail": {
        "item": item, "age_days": age, "shelf_life_days": life,
        "reason_chain": [] if ok else [f"库龄 {age} 天超过保质期 {life:.0f} 天"]}}


def r_overtime_cost_limit(inputs: dict[str, Any]) -> dict[str, Any]:
    """RULE-010 加班成本约束：加班成本 ≤ 阈值。"""
    wc = _one("SELECT overtime_cost_rate FROM work_centers WHERE wc_id = ?",
              (inputs.get("workCenter"),))
    if not wc:
        return {"value": False, "detail": {"work_center": inputs.get("workCenter"),
                                           "reason_chain": ["工作中心不存在"]}}
    hours = _f(inputs.get("hours"))
    if wc.get("overtime_cost_rate") is None:
        return {"value": None, "detail": {
            "hours": hours, "cost": None, "threshold": _f(inputs.get("threshold"), 1000.0),
            "missing": "work_centers.overtime_cost_rate 为空",
            "reason_chain": ["缺少加班费率，无法判定"]}}
    cost = hours * _f(wc.get("overtime_cost_rate"))
    limit = _f(inputs.get("threshold"), 1000.0)
    ok = cost <= limit
    return {"value": ok, "detail": {
        "hours": hours, "cost": round(cost, 2), "threshold": limit,
        "reason_chain": [] if ok else [f"加班成本 {cost:.0f} 超过阈值 {limit:.0f}"]}}


def r_downgrade_cost_limit(inputs: dict[str, Any]) -> dict[str, Any]:
    """RULE-011 优先级降级代价约束：降级代价 ≤ 阈值。"""
    m = m_priority_downgrade_cost({"order": inputs.get("order"),
                                   "delayDays": inputs.get("delayDays")})
    cost = _f(m.get("value"))
    limit = _f(inputs.get("threshold"), 5000.0)
    ok = cost <= limit
    return {"value": ok, "detail": {
        "cost": cost, "threshold": limit, "order": inputs.get("order"),
        "reason_chain": [] if ok else [f"降级代价 {cost:.0f} 超过阈值 {limit:.0f}"]}}


# ---------------------------------------------------------------- 注册表
MetricFn = Callable[[dict[str, Any]], dict[str, Any]]
RuleFn = Callable[[dict[str, Any]], dict[str, Any]]


def m_so1002_chip_gap(args: dict[str, Any]) -> dict[str, Any]:
    """B2 样板：SO1002 上调后的芯片缺口（演示口径）。"""
    from .e import _bom_gaps, _inv_available

    order_id = str(args.get("order_id") or args.get("order") or "SO1002")
    target = args.get("target_quantity", args.get("new_qty", args.get("target")))
    item = str(args.get("item_id") or args.get("item") or "COMP_CHIP_X1")
    try:
        target_qty = float(target)
    except (TypeError, ValueError):
        return {"value": None, "detail": {"reason": "MISSING_TARGET",
                "order_id": order_id, "formula": "max(0, 需料量 - 可用量)"}}
    fg_available = _inv_available("FG_A100")
    produce = max(0.0, target_qty - fg_available)
    gaps = _bom_gaps("FG_A100", produce)
    chosen = next((g for g in gaps if g.get("item") == item), None)
    if chosen is None:
        return {"value": None, "detail": {"reason": "NO_BOM_LINE", "item": item,
                "target_quantity": target_qty, "produce_qty": round(produce, 1)}}
    return {
        "value": chosen["gap"],
        "detail": {
            "order_id": order_id, "item": item, "target_quantity": target_qty,
            "fg_available": round(fg_available, 1), "produce_qty": round(produce, 1),
            "required": chosen["required"], "available": chosen["available"],
            "formula": "max(0, 需料量 − 可用量)",
            "snapshot": "SO1002 / FG_A100 同一库存时点",
        },
        "rows": [chosen],
    }


def r_so1002_review(args: dict[str, Any]) -> dict[str, Any]:
    """B2 样板：有缺口时交人工复核承诺日。"""
    gap = args.get("gap", args.get("total_gap"))
    if gap is None:
        return {"value": None, "detail": {"reason": "MISSING_GAP_FACT",
                "semantics": "缺指标事实时无法判定"}}
    try:
        gap_value = float(gap)
    except (TypeError, ValueError):
        return {"value": None, "detail": {"reason": "INVALID_GAP_FACT"}}
    return {
        "value": gap_value > 0,
        "detail": {"gap": gap_value,
                   "semantics": "true=需人工复核" if gap_value > 0 else "true=无需复核"},
    }


def _c1_rows(sql: str, params: tuple[Any, ...]) -> list[dict[str, Any]]:
    """Read the authorized C1 tables through the D/E MySQL projection."""
    import mysql.connector

    host = os.getenv("DE_C1_MYSQL_HOST", "").strip()
    user = os.getenv("DE_C1_MYSQL_USER", "").strip()
    password = os.getenv("DE_C1_MYSQL_PASSWORD", "")
    database = os.getenv("DE_C1_MYSQL_DATABASE", "").strip()
    if not all((host, user, password, database)):
        raise DeError("CAPABILITY_UNAVAILABLE", "C1 数据源未配置", stage="D2",
                      detail={"env": ["DE_C1_MYSQL_HOST", "DE_C1_MYSQL_USER",
"DE_C1_MYSQL_PASSWORD", "DE_C1_MYSQL_DATABASE"]})
    connection = mysql.connector.connect(
        host=host, port=int(os.getenv("DE_C1_MYSQL_PORT", "3306")),
        user=user, password=password, database=database,
        connection_timeout=5, read_timeout=10,
    )
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(sql, params)
        return [dict(row) for row in cursor.fetchall()]
    finally:
        connection.close()


def m_shortage_qty(args: dict[str, Any]) -> dict[str, Any]:
    """B2 真实指标：订单需求数量 − 当前可用数量（C1 customer_orders/inventory）。"""
    order_id = str(args.get("order_id") or args.get("order") or "")
    if not order_id:
        return {"value": None, "detail": {"reason": "MISSING_ORDER_ID",
                "formula": "max(0, 需求数量 − 可用数量)"}}
    orders = _c1_rows(
        "SELECT order_id, item_id, quantity FROM customer_orders "
        "WHERE order_id=%s AND status='Confirmed'", (order_id,),
    )
    if not orders:
        return {"value": None, "detail": {"reason": "ORDER_NOT_FOUND", "order_id": order_id}}
    order = orders[0]
    item_id = str(args.get("item_id") or order["item_id"])
    inventory = _c1_rows(
        "SELECT COALESCE(SUM(available_qty), 0) AS available_qty "
        "FROM inventory WHERE item_id=%s", (item_id,),
    )
    demand = float(order["quantity"])
    available = float(inventory[0]["available_qty"] if inventory else 0.0)
    gap = max(0.0, demand - available)
    return {
        "value": round(gap, 4),
        "detail": {
            "order_id": order_id, "item_id": item_id,
            "demand_qty": round(demand, 4), "available_qty": round(available, 4),
            "formula": "max(0, 需求数量 − 可用数量)",
            "source": "C1/customer_orders + C1/inventory",
            "c1_resolution": "FALLBACK_LOOKUP",
        },
        "rows": [{"order_id": order_id, "item_id": item_id,
                  "demand_qty": demand, "available_qty": available, "gap_qty": gap}],
        "row_count": 1,
    }


def _metric_args(args: dict[str, Any]) -> dict[str, Any]:
    """Flatten optional payload.parameters used by F/G cognitive_execute."""
    params = args.get("parameters")
    if isinstance(params, dict):
        merged = dict(params)
        merged.update({k: v for k, v in args.items() if k != "parameters"})
        return merged
    return args


def m_shortage_qty_real(args: dict[str, Any]) -> dict[str, Any]:
    """B2 真实缺口：max(0, demand − inventory.available_qty)。

    target_quantity 存在时作为假设需求，否则回退订单事实数量。读取 C1/场景库
    成品可用量；SO1002 / FG_A100 未传目标量时为 gap=180。
    """
    from . import scenario

    args = _metric_args(args)
    order_id = str(args.get("order_id") or args.get("order") or "SO1002")
    target_quantity = args.get("target_quantity")
    if target_quantity is not None and (
        type(target_quantity) is not int
        or target_quantity < 1
        or target_quantity > 100_000
    ):
        raise DeError(
            "INVALID_REQUEST",
            "target_quantity 必须为1至100000的正整数",
            stage="D2",
            detail={"field": "target_quantity", "value": target_quantity},
        )
    order_table = scenario.table_of("CustomerOrder")
    inv_table = scenario.table_of("Inventory")
    order = _one(
        f'SELECT order_id, item_id, quantity FROM "{order_table}" WHERE order_id = ?',
        (order_id,),
    )
    if not order:
        return {
            "value": None,
            "detail": {
                "reason": "NO_ORDER",
                "order_id": order_id,
                "formula": "max(0, demand - inventory.available_qty)",
            },
        }
    item_id = str(order.get("item_id") or "")
    order_quantity = _f(order.get("quantity"))
    if target_quantity is None:
        demand = order_quantity
        demand_source = "CUSTOMER_ORDER_QUANTITY"
        formula = "max(0, customer_orders.quantity - inventory.available_qty)"
    else:
        demand = float(target_quantity)
        demand_source = "TARGET_QUANTITY"
        formula = "max(0, target_quantity - inventory.available_qty)"
    inv = _one(
        f'SELECT item_id, plant_id, available_qty, on_hand_qty, in_transit_qty, reserved_qty '
        f'FROM "{inv_table}" WHERE item_id = ? ORDER BY plant_id LIMIT 1',
        (item_id,),
    )
    if not inv:
        available = 0.0
    else:
        if inv.get("available_qty") not in (None, ""):
            available = _f(inv.get("available_qty"))
        else:
            available = (
                _f(inv.get("on_hand_qty"))
                + _f(inv.get("in_transit_qty"))
                - _f(inv.get("reserved_qty"))
            )
    gap = max(0.0, demand - available)
    row = {
        "order_id": order_id,
        "item_id": item_id,
        "demand": demand,
        "order_quantity": order_quantity,
        "target_quantity": target_quantity,
        "demand_source": demand_source,
        "available": available,
        "gap": gap,
    }
    if target_quantity is None:
        summary = f"物料缺口 {gap:g}（需求 {demand:g}，可用 {available:g}）。"
    else:
        summary = (
            f"物料缺口 {gap:g}（目标需求 {demand:g}，可用 {available:g}；"
            f"订单原始数量 {order_quantity:g}）。"
        )
    return {
        "value": gap,
        "gap": gap,
        "demand": demand,
        "order_quantity": order_quantity,
        "target_quantity": target_quantity,
        "demand_source": demand_source,
        "available": available,
        "detail": {
            "order_id": order_id,
            "item_id": item_id,
            "demand": demand,
            "order_quantity": order_quantity,
            "target_quantity": target_quantity,
            "demand_source": demand_source,
            "available": available,
            "gap": gap,
            "formula": formula,
            "snapshot": f"{order_id} / {item_id} C1 库存时点",
        },
        "rows": [row],
        "summary": summary,
    }


EXT_METRICS: dict[str, dict[str, Any]] = {
    "metric.shortage-qty.real": {
        "fn": m_shortage_qty_real, "calc": "B2-SHORTAGE-REAL",
        "formula": "max(0, COALESCE(target_quantity, customer_orders.quantity) - inventory.available_qty)",
        "args": ["order_id?", "target_quantity?"], "label": "物料缺口数量（真实 C1）"},
    "metric.demo.so1002-chip-gap": {
        "fn": m_so1002_chip_gap, "calc": "B2-SO1002",
        "formula": "max(0, 需料量 − 可用量)", "args": ["order_id", "target_quantity", "item_id?"],
        "label": "SO1002 芯片缺口数量（演示）"},
    "metric.operation.duration": {
        "fn": m_operation_duration, "calc": "CALC-002",
        "formula": "setup + process×qty + queue + move",
        "args": ["opId|woId", "qty"], "label": "工序实际占用时间"},
    "metric.wc.overtime_cost": {
        "fn": m_overtime_cost, "calc": "CALC-005",
        "formula": "overtimeHours × overtimeCostRate",
        "args": ["workCenter", "hours?"], "label": "加班额外成本"},
    "metric.order.priority_downgrade_cost": {
        "fn": m_priority_downgrade_cost, "calc": "CALC-006",
        "formula": "qty × penaltyRate × max(0, days − threshold)",
        "args": ["order", "delayDays"], "label": "优先级降级风险代价"},
    "metric.supplier.lead_time": {
        "fn": m_supplier_lead_time, "calc": "CALC-007",
        "formula": "standardLtDays × (1 + ltVariability)",
        "args": ["supplier"], "label": "非线性提前期"},
    "metric.order.completion_deviation": {
        "fn": m_completion_deviation, "calc": "CALC-008",
        "formula": "finish − committed",
        "args": ["order"], "label": "交期/完工偏差"},
    "metric.supplier.delivery_score": {
        "fn": m_supplier_delivery_score, "calc": "CALC-009",
        "formula": "0.5×onTime + 0.3×quality + 0.2×(1 − min(delay/10,1))",
        "args": ["supplier"], "label": "供应商交付绩效"},
    "metric.order.projected_otd_rate": {
        "fn": m_projected_otd_rate, "calc": "DERIVED-OTD",
        "formula": "count(forecast_end ≤ requested_date) / count(*)",
        "args": [], "label": "预计准时交付率（预测口径）"},
    "metric.commitment.confidence": {
        "fn": m_commitment_confidence, "calc": "CALC-010",
        "formula": "85 ± 调整项，夹在 [40, 98]",
        "args": ["shortages", "includeOvertime", "usesAlternative", "priorityLevel",
                 "singleSource", "onTimeRate", "bottleneckPressure"],
        "label": "承诺置信度与延误风险"},
}

EXT_RULES: dict[str, dict[str, Any]] = {
    "rule.demo.so1002-review": {
        "fn": r_so1002_review, "source": "B2.3 / demo-so1002-rule",
        "inputs": ["gap"], "semantics": "true=需人工复核",
        "label": "有缺口时复核承诺日（演示）"},
    "rule.vip.protect": {
        "fn": r_vip_protect, "source": "B2.3 / RULE-002",
        "inputs": ["priorityLevel", "action"], "semantics": "true=允许",
        "label": "VIP 客户订单保护"},
    "rule.inventory.no_double_commit": {
        "fn": r_no_double_commit, "source": "B2.3 / RULE-004",
        "inputs": ["committed", "qty", "available"], "semantics": "true=通过",
        "label": "库存不可重复承诺"},
    "rule.inventory.inbound_window": {
        "fn": r_inbound_window, "source": "B2.3 / RULE-005",
        "inputs": ["itemId", "requiredDate"], "semantics": "true=时效满足",
        "label": "在途库存时效约束"},
    "rule.bom.alternative_allowed": {
        "fn": r_alternative_allowed, "source": "B2.3 / RULE-006",
        "inputs": ["bomItemId"], "semantics": "true=允许替代",
        "label": "替代料使用约束"},
    "rule.operation.no_skip": {
        "fn": r_no_skip, "source": "B2.3 / RULE-007",
        "inputs": ["woId"], "semantics": "true=无跳序",
        "label": "工序不可跳过"},
    "rule.material.shelf_life": {
        "fn": r_shelf_life, "source": "B2.3 / RULE-008",
        "inputs": ["itemId", "ageDays"], "semantics": "true=在保质期内",
        "label": "物料保质期约束"},
    "rule.overtime.cost_limit": {
        "fn": r_overtime_cost_limit, "source": "B2.3 / RULE-010",
        "inputs": ["workCenter", "hours", "threshold"], "semantics": "true=不超限",
        "label": "加班成本约束"},
    "rule.priority.downgrade_cost": {
        "fn": r_downgrade_cost_limit, "source": "B2.3 / RULE-011",
        "inputs": ["order", "delayDays", "threshold"], "semantics": "true=不超限",
        "label": "优先级降级代价"},
}


B2_METRIC_HANDLERS = {
    "metric-shortage-qty": "metric.shortage-qty.real",
    "demo-so1002-metric": "metric.demo.so1002-chip-gap",
}
B2_RULE_HANDLERS = {
    "demo-so1002-rule": "rule.demo.so1002-review",
    "rule.fg.so1002_replenishment": "rule.fg.so1002_replenishment",
}


def compute_metric(ref: str, args: dict[str, Any]) -> dict[str, Any]:
    meta = EXT_METRICS.get(ref)
    if not meta:
        raise DeError("CAPABILITY_UNAVAILABLE", f"指标未注册：{ref}", stage="D1",
                      detail={"known": sorted(EXT_METRICS)})
    out = meta["fn"](args)
    out.setdefault("rows", [])
    detail = out.get("detail")
    if isinstance(detail, dict):
        detail.setdefault("calc", meta["calc"])
        detail.setdefault("label", meta["label"])
    return out


def evaluate_rule(ref: str, inputs: dict[str, Any]) -> dict[str, Any]:
    meta = EXT_RULES.get(ref)
    if not meta:
        raise DeError("CAPABILITY_UNAVAILABLE", f"规则未注册：{ref}", stage="D1",
                      detail={"known": sorted(EXT_RULES)})
    out = meta["fn"](inputs)
    detail = out.get("detail")
    if isinstance(detail, dict):
        detail.setdefault("rule", meta["source"])
        detail.setdefault("semantics", meta["semantics"])
    return out
