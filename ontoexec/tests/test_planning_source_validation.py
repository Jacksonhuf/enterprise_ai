from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.planning_source_validation import Allocation, validate_allocations


DAY = date(2026, 4, 2)
STAMP = datetime(2026, 4, 1, 16, tzinfo=timezone.utc)
ROW = Allocation("one", "op", "WC1", "P1", DAY, "Asia/Shanghai", STAMP, "ACTUAL", Decimal(0), "source", "1")


def check(rows):
    return validate_allocations(rows, plant="P1", work_center="WC1", snapshot=STAMP,
                                timezone_name="Asia/Shanghai", start=DAY, end=DAY + timedelta(days=2))


def test_zero_is_valid_and_empty_is_not_coverage():
    assert check([ROW, replace(ROW, allocation_id="two", kind="PLANNED")]) == 2
    assert check([]) == 0


@pytest.mark.parametrize("changes", [{"plant_id": "P2"}, {"work_center_id": "WC2"}, {"business_timezone": "UTC"},
    {"observed_at_utc": STAMP.replace(tzinfo=None)}, {"business_date": DAY - timedelta(days=1)},
    {"resource_hours": Decimal("NaN")}, {"source_ref": " "}])
def test_inconsistent_allocation_is_rejected(changes):
    with pytest.raises(ValueError, match="inconsistent"):
        check([replace(ROW, **changes)])


def test_duplicate_logical_keys_and_mixed_versions_are_rejected():
    with pytest.raises(ValueError, match="Duplicate"):
        check([ROW, replace(ROW, allocation_id="two", source_ref="other")])
    with pytest.raises(ValueError, match="Mixed"):
        check([ROW, replace(ROW, allocation_id="two", operation_id="op2", source_revision="2")])
