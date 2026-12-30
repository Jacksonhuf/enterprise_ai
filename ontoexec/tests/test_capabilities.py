"""七套验收之外：新增 8 个指标 + 8 条规则的验收。

口径参考 Onto-SupplyChain 的 ATP 引擎；用例跑在下游 A/B/C 的真实数据上。
每项至少验两点：算出来的值、以及"缺数据时不臆造"。
"""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

if os.getenv("FG_SCENARIO_TESTS") != "1":
    raise unittest.SkipTest(
        "scenario acceptance script requires initialized FG scenario data; "
        "set FG_SCENARIO_TESTS=1"
    )

from app.adapters import MetricAdapter, RuleAdapter          # noqa: E402

CTX = {"principal": {"user_id": "u_manager", "roles": ["manager"]}}
M = MetricAdapter()
R = RuleAdapter()
PASS = 0
FAIL = 0


def chk(cond: bool, name: str, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
    else:
        FAIL += 1
        print(f"  ✗ {name} {detail}")


def metric(ref: str, args: dict) -> dict:
    return M.compute(ref, args, CTX)


def rule(ref: str, inputs: dict) -> dict:
    return R.evaluate(ref, inputs, CTX)


# ------------------------------------------------------------------ 指标
print("① CALC-002 工序实际占用时间")
r = metric("metric.operation.duration", {"opId": "OP1001", "qty": 180})
# setup 2.0 + 0.035×180(6.3) + queue 1.5 + move 0.5 = 10.3
chk(abs(r["value"] - 10.3) < 0.01, "OP1001 数量 180 应为 10.3h", str(r["value"]))
chk(r["detail"]["formula"].startswith("setup"), "应带公式说明")
r2 = metric("metric.operation.duration", {"woId": "WO1001"})
chk(r2["value"] is not None, "按工单取第一道工序应可算")
chk(metric("metric.operation.duration", {"opId": "NOPE"})["value"] is None, "不存在的工序应返回 null")

print("② CALC-005 加班额外成本")
r = metric("metric.wc.overtime_cost", {"workCenter": "WC_SMT_01", "hours": 2})
chk(r["value"] is None, "下游缺 overtime_cost_rate，应返回 null 而不是 0")
chk("missing" in r["detail"], "应说明缺哪个字段")

print("③ CALC-006 优先级降级代价")
# SO1001: 数量 180，VIP 罚率 0.08，阈值 2 天，延期 3 天 → 180×0.08×1 = 14.4
r = metric("metric.order.priority_downgrade_cost", {"order": "SO1001", "delayDays": 3})
chk(abs(r["value"] - 14.4) < 0.01, "SO1001 延期 3 天应为 14.4", str(r["value"]))
chk(r["detail"]["billable_days"] == 1, "计费天数应为 1（3−2）")
r = metric("metric.order.priority_downgrade_cost", {"order": "SO1001", "delayDays": 1})
chk(r["value"] == 0, "未超阈值不应计费")

print("④ CALC-007 非线性提前期")
r = metric("metric.supplier.lead_time", {"supplier": "SUP001"})
# 7 × (1 + 0.28) = 8.96
chk(abs(r["value"] - 8.96) < 0.01, "SUP001 应为 8.96 天", str(r["value"]))
r = metric("metric.supplier.lead_time", {"supplier": "SUP002"})
chk(abs(r["value"] - 5.6) < 0.01, "SUP002 应为 5.6 天", str(r["value"]))

print("⑤ CALC-008 交期偏差")
r = metric("metric.order.completion_deviation", {"order": "SO1001"})
chk(r["value"] is not None, "应返回天数")
chk(r["detail"]["late"] is False, "SO1001 forecast 与承诺同日，不应判延期")

print("⑥ CALC-009 供应商交付绩效")
r = metric("metric.supplier.delivery_score", {"supplier": "SUP001"})
# 0.5×0.79 + 0.3×0.95 + 0.2×(1−0.25) = 0.395+0.285+0.15 = 0.83
chk(abs(r["value"] - 0.83) < 0.005, "SUP001 应为 0.83", str(r["value"]))
chk(r["detail"]["grade"] in {"A", "B", "C"}, "应给出分级")
r = metric("metric.supplier.delivery_score", {"supplier": "SUP003"})
chk(r["value"] > 0.93, "SUP003 表现最好，应 > 0.93", str(r["value"]))

print("⑦ CALC-010 承诺置信度")
r = metric("metric.commitment.confidence", {"shortages": 0})
chk(r["value"] == 90.0, "无缺料应为 90", str(r["value"]))
r = metric("metric.commitment.confidence",
           {"shortages": 1, "singleSource": True, "onTimeRate": 0.79,
            "bottleneckPressure": 0.96})
# 85 −10（单一来源）−8（准时率）−8（瓶颈） = 59
chk(r["value"] == 59.0, "四项不利应为 59", str(r["value"]))
chk(r["detail"]["risk_level"] == "High", "59 应为 High")
r = metric("metric.commitment.confidence", {"shortages": 0, "priorityLevel": "VIP",
                                            "onTimeRate": 0.99, "bottleneckPressure": 0.5})
chk(r["value"] == 92.0, "无缺料 + VIP 应为 92", str(r["value"]))
chk(r["detail"]["risk_level"] == "Low", "92 应为 Low")
chk(metric("metric.commitment.confidence", {"shortages": 1, "singleSource": True,
                                            "includeOvertime": True, "usesAlternative": True,
                                            "onTimeRate": 0.5, "bottleneckPressure": 0.99
                                            })["value"] >= 40, "下限应夹在 40")

# ------------------------------------------------------------------ 规则
print("⑧ RULE-002 VIP 保护")
chk(rule("rule.vip.protect", {"priorityLevel": "VIP", "action": "DOWNGRADE"})["value"] is False,
    "VIP 降级应被拒")
chk(rule("rule.vip.protect", {"priorityLevel": "Standard", "action": "DOWNGRADE"})["value"] is True,
    "普通客户降级应允许")
chk(rule("rule.vip.protect", {"priorityLevel": "VIP", "action": "HOLD"})["value"] is True,
    "VIP 非降级动作应允许")

print("⑨ RULE-004 不可重复承诺")
r = rule("rule.inventory.no_double_commit", {"committed": 20, "qty": 180, "available": 40})
chk(r["value"] is False, "20+180 > 40 应判超量")
chk(r["detail"]["over_by"] == 160, "超量应为 160", str(r["detail"]["over_by"]))
chk(rule("rule.inventory.no_double_commit",
         {"committed": 10, "qty": 20, "available": 40})["value"] is True, "10+20 ≤ 40 应通过")

print("⑩ RULE-005 在途时效")
r = rule("rule.inventory.inbound_window",
         {"itemId": "COMP_CHIP_X1", "requiredDate": "2026-04-05"})
chk(r["value"] is False, "ETA 04-07 晚于需求 04-05，应不满足")
chk(r["detail"]["status"] == "Delayed", "应看到 Delayed 状态")
chk(rule("rule.inventory.inbound_window",
         {"itemId": "COMP_CHIP_X1", "requiredDate": "2026-04-09"})["value"] is True,
    "需求日放宽后应满足")
chk(rule("rule.inventory.inbound_window",
         {"itemId": "NO_SUCH", "requiredDate": "2026-04-09"})["value"] is False, "无在途应不满足")

print("⑪ RULE-006 替代料约束")
r = rule("rule.bom.alternative_allowed", {"bomItemId": "BOMI_A100_1"})
chk(r["value"] is True, "BOMI_A100_1 有已批准替代，应允许")
chk(r["detail"]["approved"] == 1, "应数到 1 条 Approved")
chk(rule("rule.bom.alternative_allowed", {"bomItemId": "NO_SUCH"})["value"] is False,
    "没有替代应不允许")

print("⑫ RULE-007 工序不可跳过")
r = rule("rule.operation.no_skip", {"woId": "WO1001"})
chk(r["value"] is True, "WO1001 工序连续，应通过")
chk(r["detail"]["sequences"] == [10, 20, 30, 40], "应返回 4 道工序",
    str(r["detail"]["sequences"]))
chk(rule("rule.operation.no_skip", {"woId": "NO_SUCH"})["value"] is False, "无工序应不通过")

print("⑬ RULE-008 保质期")
r = rule("rule.material.shelf_life", {"itemId": "FG_A100", "ageDays": 30})
chk(r["value"] is None, "下游缺 shelf_life_days，应返回 null")
chk("missing" in r["detail"], "应说明缺哪个字段")

print("⑭ RULE-010 加班成本约束")
r = rule("rule.overtime.cost_limit", {"workCenter": "WC_SMT_01", "hours": 10, "threshold": 500})
chk(r["value"] is None, "缺费率应返回 null，不能默认通过")
chk("missing" in r["detail"], "应说明缺哪个字段")
chk(rule("rule.overtime.cost_limit", {"workCenter": "NO_SUCH", "hours": 1})["value"] is False,
    "工作中心不存在应不通过")

print("⑮ RULE-011 降级代价约束")
r = rule("rule.priority.downgrade_cost", {"order": "SO1001", "delayDays": 3, "threshold": 5})
chk(r["value"] is False, "代价 14.4 > 阈值 5，应超限")
chk(abs(r["detail"]["cost"] - 14.4) < 0.01, "代价应为 14.4")
chk(rule("rule.priority.downgrade_cost",
         {"order": "SO1001", "delayDays": 3, "threshold": 100})["value"] is True,
    "阈值放宽后应通过")

# ------------------------------------------------------------------ 注册与目录
print("⑯ 注册表与目录一致性")
expected_metrics = {
    "metric.inventory.available", "metric.wc.daily_capacity", "metric.order.earliest_completion",
    "metric.shortage-qty.real", "metric.demo.so1002-chip-gap", "metric.operation.duration",
    "metric.wc.overtime_cost", "metric.order.priority_downgrade_cost", "metric.supplier.lead_time",
    "metric.order.completion_deviation", "metric.supplier.delivery_score",
    "metric.order.projected_otd_rate", "metric.commitment.confidence",
}
expected_rules = {
    "rule.atp.can_commit", "rule.moq.min_batch", "rule.capacity.overload",
    "rule.demo.so1002-review", "rule.fg.so1002_replenishment", "rule.fg.governed_replenishment", "rule.vip.protect",
    "rule.inventory.no_double_commit", "rule.inventory.inbound_window", "rule.bom.alternative_allowed",
    "rule.operation.no_skip", "rule.material.shelf_life", "rule.overtime.cost_limit",
    "rule.priority.downgrade_cost",
}
for label, actual, expected in [("指标", M.METRICS, expected_metrics), ("规则", R.RULES, expected_rules)]:
    chk(actual == expected, f"{label}目录不一致：缺 {sorted(expected - actual)}；多 {sorted(actual - expected)}")

print(f"\nPASS {PASS} 项" + (f" / FAIL {FAIL} 项：" if FAIL else " / ALL GREEN"))
for _ in range(0):
    pass
sys.exit(0 if FAIL == 0 else 1)
