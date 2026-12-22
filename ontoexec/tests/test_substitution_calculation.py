from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from fractions import Fraction

import pytest

from app.substitution_calculation import (
    AlternateStock,
    BomLineScope,
    RawShortage,
    SubstitutionApproval,
    calculate_substitutions,
)

DAY = date(2030, 1, 2)
SNAPSHOT = datetime(2030, 1, 1, 8, tzinfo=timezone.utc)
LINE = BomLineScope("line-1", "v1", "finished", "primary", "pc")
RAW = RawShortage(LINE, Decimal("5"))
APPROVAL = SubstitutionApproval(
    "approval-1", LINE, "alternate", "box", "plant", DAY, DAY + timedelta(days=1),
    "Approved", Decimal("2"),
)
STOCK = AlternateStock("stock-1", "alternate", "box", "plant", SNAPSHOT, Decimal("2"))


def calculate(shortages=(RAW,), approvals=(APPROVAL,), stock=(STOCK,), *, complete=True):
    return calculate_substitutions(
        shortages, approvals, stock, plant_id="plant", required_date=DAY,
        snapshot=SNAPSHOT, approvals_complete=complete,
    )


def test_ratio_direction_preserves_raw_gap_and_evidence():
    result, = calculate()
    assert result.raw is RAW
    assert result.reason == "applied"
    assert result.net_shortage == 1
    assert result.primary_covered == 4
    assert result.alternate_used == 2
    assert result.approval is APPROVAL
    assert result.stock is STOCK


def test_fractional_conversion_caps_consumption_at_the_gap():
    result, = calculate(
        approvals=(replace(APPROVAL, primary_units_per_alternate_unit=Decimal(3)),)
    )
    assert result.alternate_used == Fraction(5, 3)
    assert result.primary_covered == 5
    assert result.net_shortage == 0


def test_shared_stock_is_spent_once_with_stable_order():
    line2 = replace(LINE, line_id="line-2", primary_item_id="primary-2")
    raw2 = RawShortage(line2, Decimal(5))
    approval2 = replace(APPROVAL, line=line2, approval_id="approval-2")
    stock = (replace(STOCK, available=Decimal("3.5")),)
    forward = calculate((RAW, raw2), (APPROVAL, approval2), stock)
    reverse = calculate((raw2, RAW), (approval2, APPROVAL), stock)
    assert forward == reverse
    assert [row.alternate_used for row in forward] == [Fraction(5, 2), 1]
    assert [row.net_shortage for row in forward] == [0, 3]
    assert sum(row.alternate_used for row in forward) == stock[0].available


@pytest.mark.parametrize("approval", [
    replace(APPROVAL, status="Rejected", primary_units_per_alternate_unit=None),
    replace(APPROVAL, status="Pending"),
    replace(APPROVAL, plant_id="other-plant"),
    replace(APPROVAL, effective_from=DAY - timedelta(days=2),
             effective_to=DAY),
    replace(APPROVAL, effective_from=DAY + timedelta(days=1),
             effective_to=DAY + timedelta(days=2)),
    replace(APPROVAL, line=replace(LINE, line_id="other-line")),
])
def test_ineligible_approval_never_credits_stock(approval):
    result, = calculate(approvals=(approval,))
    assert result.reason == "no_applicable_approval"
    assert result.net_shortage == RAW.quantity
    assert result.primary_covered == 0


def test_incomplete_scope_cannot_be_treated_as_no_applicable_substitution():
    for approvals in ((), (APPROVAL,)):
        result, = calculate(approvals=approvals, complete=False)
        assert result.reason == "approval_scope_incomplete"
        assert result.net_shortage is None
        assert result.primary_covered == result.alternate_used == 0


@pytest.mark.parametrize("line", [
    replace(LINE, bom_version="v2"),
    replace(LINE, finished_item_id="different-finished"),
    replace(LINE, primary_item_id="different-primary"),
    replace(LINE, primary_uom="different-uom"),
])
def test_conflicting_bom_identity_is_not_used(line):
    result, = calculate(approvals=(replace(APPROVAL, line=line),))
    assert result.reason == "conflicting_bom_identity"
    assert result.net_shortage is None


@pytest.mark.parametrize("status", ["Approved", "Rejected", "Pending"])
def test_duplicate_or_conflicting_decisions_do_not_allocate(status):
    result, = calculate(approvals=(
        APPROVAL, replace(APPROVAL, status=status, approval_id="approval-2"),
    ))
    assert result.reason == "ambiguous_approval"
    assert result.net_shortage is None
    assert result.alternate_used == 0


@pytest.mark.parametrize("stock", [
    (),
    (replace(STOCK, item_id="other-alternate"),),
    (replace(STOCK, plant_id="other-plant"),),
    (replace(STOCK, snapshot=SNAPSHOT - timedelta(days=1)),),
    (replace(STOCK, uom="pc"),),
    (STOCK, replace(STOCK, stock_id="stock-2")),
])
def test_unresolved_or_ambiguous_inventory_does_not_publish_net(stock):
    result, = calculate(stock=stock)
    assert result.reason == "unresolved_alternate_stock"
    assert result.net_shortage is None
    assert result.alternate_used == 0


def test_stock_already_counted_as_primary_is_not_reused_even_at_zero_gap():
    line2 = replace(LINE, line_id="line-2", primary_item_id=STOCK.item_id)
    result, covered = calculate(shortages=(RAW, RawShortage(line2, Decimal(0))))
    assert result.reason == "stock_already_counted"
    assert result.net_shortage is None
    assert covered.reason == "no_raw_shortage"
    assert covered.net_shortage == 0


def test_explicit_zero_stock_is_distinct_from_missing_stock():
    result, = calculate(stock=(replace(STOCK, available=Decimal(0)),))
    assert result.reason == "no_alternate_stock"
    assert result.net_shortage == RAW.quantity


@pytest.mark.parametrize("ratio", [None, Decimal(0), Decimal(-1), Decimal("NaN"), 1.0])
def test_invalid_ratio_fails_closed(ratio):
    with pytest.raises(ValueError):
        calculate(approvals=(replace(APPROVAL, primary_units_per_alternate_unit=ratio),))


def test_duplicate_stock_identity_fails_closed_even_with_different_item():
    with pytest.raises(ValueError):
        calculate(stock=(STOCK, replace(STOCK, item_id="different")))
