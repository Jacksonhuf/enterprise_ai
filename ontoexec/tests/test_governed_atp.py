from datetime import date
from decimal import Decimal as D

import pytest

from app.governed_atp import Plan, Supply, evaluate_plans


def plan(name, cost, *supply, currency="CNY", evidence=("receipt-proof",)):
    return Plan(name, supply, D(cost), currency, evidence)


def test_full_quantity_and_cost_ranking_are_distinct_from_late_or_partial():
    start, due, later = (date(2026, 4, d) for d in (2, 4, 5))
    stock, additional, late = Supply("stock", start, D(3)), Supply("supply", due, D(7)), Supply("late", later, D(7))
    result = evaluate_plans(D(10), due, start, "CNY", [plan("expensive", 10, stock, additional),
                            plan("lowest", 2, stock, additional), plan("late", 1, stock, late), plan("partial", 0, stock)])
    assert result["ranked_on_time_plan_ids"] == ["lowest", "expensive"]
    assert result["plans"][2]["full_quantity_available_on"] == later
    assert result["plans"][3]["full_quantity_available_on"] is None
    assert result["confidence_score"] is None


def test_duplicate_stock_currency_and_missing_evidence_fail_closed():
    day = date(2026, 4, 2)
    stock = Supply("stock", day, D(10))
    for p in (plan("duplicate", 0, stock, stock), plan("foreign", 0, stock, currency="USD"),
              plan("unproven", 0, stock, evidence=()), plan("negative", -1, stock)):
        with pytest.raises(ValueError):
            evaluate_plans(D(10), day, day, "CNY", [p])
