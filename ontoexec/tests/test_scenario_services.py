"""四个 ATP 场景服务验收（对齐 Onto-SupplyChain 的 demo_scenarios）。"""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

if os.getenv("FG_SCENARIO_TESTS") != "1":
    raise unittest.SkipTest(
        "scenario service acceptance script requires initialized FG scenario "
        "data; set FG_SCENARIO_TESTS=1"
    )

from fastapi.testclient import TestClient  # noqa: E402

from app.api import app  # noqa: E402

client = TestClient(app)
PASS = 0
FAIL = 0


def chk(cond: bool, name: str, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
    else:
        FAIL += 1
        print(f"  ✗ {name} {detail}")


def invoke(sid: str, payload: dict) -> dict:
    return client.post(f"/e/v1/services/{sid}/versions/1.0.0/invoke",
                       json={"input": payload,
                             "principal_context": {"user_id": "u_manager",
                                                   "roles": ["manager"]}}).json()


print("① 四个场景服务都已注册并发布")
svcs = {s["service_id"]: s for s in client.get("/e/v1/services").json()["services"]}
for sid in ["svc.scenario.rush-insert", "svc.scenario.qty-increase",
            "svc.scenario.material-delay", "svc.scenario.capacity-bottleneck"]:
    chk(sid in svcs, f"{sid} 应已注册")
    chk(svcs.get(sid, {}).get("status") == "PUBLISHED", f"{sid} 应已发布",
        str(svcs.get(sid, {}).get("status")))
    detail = client.get(f"/e/v1/services/{sid}", params={"version": "1.0.0"}).json()
    output_schema = detail.get("output_schema") or {}
    chk(
        {"commitment", "gaps", "options", "gaps_basis"}.issubset(
            set(output_schema.get("required") or [])
        ),
        f"{sid} 输出契约应显式要求承诺、缺口、方案与计算依据",
    )
    chk(
        set((output_schema.get("properties") or {}).get("gaps_basis", {}).get("required") or [])
        == {"base_qty", "fg_available", "produce_qty", "total_gap", "earliest_arrival"},
        f"{sid} 缺口依据字段不完整",
    )
chk(len(svcs) >= 5, f"服务数应 ≥5，实际 {len(svcs)}")

print("② 场景A 加急插单：库存不足 → 不可承诺，缺口 160")
r = invoke("svc.scenario.rush-insert", {"order_id": "SO1001"})
d = r.get("data") or {}
chk(r["status"] == "SUCCESS", "应执行成功", str(r.get("status")))
chk(d.get("can_commit") is False, "SO1001 应不可承诺")
chk(d.get("gap") == 160, f"缺口应为 160，实际 {d.get('gap')}")
chk(d.get("earliest") == "2026-04-10", f"最早完工应为 2026-04-10，实际 {d.get('earliest')}")
chk(d.get("confidence") == 85.0, f"置信度应为 85，实际 {d.get('confidence')}")
chk(d.get("risk_level") == "Medium", f"风险应为 Medium，实际 {d.get('risk_level')}")
chk((d.get("commitment") or {}).get("confidence") is not None, "应返回结构化承诺")
chk(isinstance(d.get("gaps"), list), "应返回缺口明细数组")
chk(isinstance(d.get("options"), list) and len(d["options"]) >= 2, "应返回候选方案")
chk(
    set((d.get("gaps_basis") or {}).keys())
    == {"base_qty", "fg_available", "produce_qty", "total_gap", "earliest_arrival"},
    "应返回完整缺口计算依据",
)
chk(len(r.get("steps") or []) == 5, f"应有 5 步，实际 {len(r.get('steps') or [])}")
chk(len(r.get("evidence_refs") or []) == 5, "应有 5 份证据")

print("③ 场景B 数量上调：300 件会重复承诺超量 280，延期代价 14.4")
r = invoke("svc.scenario.qty-increase", {"order_id": "SO1001", "new_qty": 300})
d = r.get("data") or {}
chk(r["status"] == "SUCCESS", "应执行成功")
chk(d.get("no_double_commit") is False, "应判重复承诺")
chk(d.get("over_by") == 280, f"超量应为 280，实际 {d.get('over_by')}")
chk(d.get("downgrade_cost") == 14.4, f"降级代价应为 14.4，实际 {d.get('downgrade_cost')}")

print("④ 场景C 物料延迟：在途晚于需求，但有已批准替代")
r = invoke("svc.scenario.material-delay", {"item_id": "COMP_CHIP_X1",
                                          "required_date": "2026-04-05"})
d = r.get("data") or {}
chk(r["status"] == "SUCCESS", "应执行成功")
chk(d.get("inbound_ok") is False, "在途 04-07 晚于需求 04-05，应不满足")
chk(d.get("eta") == "2026-04-07", f"ETA 应为 2026-04-07，实际 {d.get('eta')}")
chk(d.get("alternative_allowed") is True, "COMP_CHIP_X1 有已批准替代")
chk(abs((d.get("lead_time_days") or 0) - 8.96) < 0.01, f"提前期应为 8.96，实际 {d.get('lead_time_days')}")
chk(d.get("grade") == "B", f"供应商等级应为 B，实际 {d.get('grade')}")

print("⑤ 场景D 产能瓶颈：负荷 20h 超过 14.4h，加班费率缺失")
r = invoke("svc.scenario.capacity-bottleneck", {"work_center": "WC_SMT_01",
                                               "load_hours": 20})
d = r.get("data") or {}
chk(r["status"] == "SUCCESS", "应执行成功")
chk(d.get("capacity") == 14.4, f"产能应为 14.4，实际 {d.get('capacity')}")
chk(d.get("overloaded") is True, "20 > 14.4 应判超负荷")
chk(d.get("overtime_cost") is None, "缺费率，加班成本应为 null")
chk("overtime_cost_rate" in (d.get("overtime_missing") or ""), "应说明缺哪个字段")

print("⑥ 默认值与异常输入")
r = invoke("svc.scenario.rush-insert", {"order_id": "NO_SUCH"})
# on_empty=FAIL：查不到订单时服务返回 EMPTY（成功但无数据），不是 FAILED
chk(r["status"] == "EMPTY", "不存在的订单应返回 EMPTY", str(r.get("status")))
chk(r.get("data") is None, "EMPTY 时不应有 data")
r = invoke("svc.scenario.material-delay", {"item_id": "COMP_CHIP_X1",
                                          "required_date": "2026-04-09"})
chk((r.get("data") or {}).get("inbound_ok") is True, "需求日放宽后应满足")

print("⑦ 每个场景都能反查到证据")
r = invoke("svc.scenario.rush-insert", {"order_id": "SO1001"})
ev = client.get(f"/d/v1/evidence/{r['evidence_refs'][0]}").json()
chk("evidence_id" in ev, "证据应可取回")
chk(ev["upstream"]["b1_class"] is not None, "证据应记下游本体类")

print(f"\nPASS {PASS} 项" + (f" / FAIL {FAIL} 项：" if FAIL else " / ALL GREEN"))
sys.exit(0 if FAIL == 0 else 1)

