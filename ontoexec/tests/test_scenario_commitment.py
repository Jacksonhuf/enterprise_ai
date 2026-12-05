"""场景服务的承诺口径测试（#242）：缺口、承诺日、方案类型。

数据基线（与 Onto-SupplyChain 演示库同源）：
  SO1002 200→350：芯片 276.6 / 主板 13.3 / 结构件 70 / 测试套件 110；承诺 04-07，标准
  SO1001 180+300：芯片 409.2 / 主板 144.6 / 结构件 200 / 测试套件 240；承诺 04-08，加班
"""
from __future__ import annotations

import pytest

from app import e

PRINCIPAL = {"user_id": "u_manager", "roles": ["manager"]}


def _invoke(sid, payload):
    return e.invoke(sid, "1.0.0", payload, principal=PRINCIPAL)


def test_qty_increase_gaps_and_standard_commitment():
    out = _invoke("svc.scenario.qty-increase", {"order_id": "SO1002", "new_qty": 350})
    assert out["status"] == "SUCCESS"
    data = out["data"]
    gaps = {g["item"]: g["gap"] for g in data["gaps"]}
    assert gaps == {
        "COMP_CHIP_X1": 276.6,
        "COMP_BOARD_A": 13.3,
        "COMP_CASE_A": 70.0,
        "COMP_TESTKIT": 110.0,
    }
    assert data["commitment"]["type"] == "标准"
    assert data["commitment"]["date"] == "2026-04-07"
    # 与参考引擎一致：无缺口 67、加班 61（DE_CONFIDENCE_MODEL=reference）
    assert data["commitment"]["confidence"] == 67


def test_rush_insert_gaps_and_overtime_commitment():
    out = _invoke("svc.scenario.rush-insert",
                  {"order_id": "SO1001", "insert_quantity": 300})
    assert out["status"] == "SUCCESS"
    data = out["data"]
    gaps = {g["item"]: g["gap"] for g in data["gaps"]}
    assert gaps == {
        "COMP_CHIP_X1": 409.2,
        "COMP_BOARD_A": 144.6,
        "COMP_CASE_A": 200.0,
        "COMP_TESTKIT": 240.0,
    }
    # 需产 460 时 SMT 负荷 18.1h 超日产能 14.4h → 加班，承诺日 +1
    assert data["commitment"]["type"] == "加班"
    assert data["commitment"]["date"] == "2026-04-08"
    assert data["commitment"]["confidence"] == 61


def test_commitment_reports_load_basis():
    out = _invoke("svc.scenario.qty-increase", {"order_id": "SO1002", "new_qty": 350})
    data = out["data"]
    basis = data["gaps_basis"]
    assert basis["base_qty"] == 350.0
    assert basis["fg_available"] == 20.0
    assert basis["produce_qty"] == 330.0
    load = {x["work_center"]: x for x in data["load"]}
    assert load["WC_SMT_01"]["hours"] == pytest.approx(13.55, abs=0.01)
    assert load["WC_SMT_01"]["daily_capacity"] == pytest.approx(14.4, abs=0.01)

def test_material_delay_uses_required_date():
    """C 场景：没有订单，承诺日取 required_date（参考 04-05）。"""
    out = _invoke("svc.scenario.material-delay",
                  {"item_id": "COMP_CHIP_X1", "required_date": "2026-04-05"})
    assert out["status"] == "SUCCESS"
    data = out["data"]
    assert data["commitment"]["date"] == "2026-04-05"
    assert data["date_basis"] == "INPUT_REQUIRED"


def test_capacity_bottleneck_does_not_invent_date():
    """D 场景：没有日期依据时不给假日期，标待定。"""
    out = _invoke("svc.scenario.capacity-bottleneck",
                  {"work_center": "WC_SMT_01", "load_hours": 18.1})
    assert out["status"] == "SUCCESS"
    data = out["data"]
    assert data["commitment"]["date"] == "待定"
    assert data["date_basis"] == "UNKNOWN"
