from datetime import date, datetime, timedelta, timezone
from decimal import Decimal as D

import pytest

from app.planning_source_validation import Allocation
from app.work_center_load import CalendarDay, LoadDay, daily_load, summarize_allocations


def test_measured_zero_unknown_and_policy_are_distinct():
    day = date(2026, 4, 2)
    second = day + timedelta(days=1)
    end = second + timedelta(days=1)
    calendar = [CalendarDay(day, D(8), D(2), D(2))]
    loads = [LoadDay(day, D(9), D(0)), LoadDay(second, None, D(2))]
    first, next_day = daily_load(day, end, calendar, loads)
    assert (first["available_hours"], first["planned_load_ratio"], first["actual_load_ratio"]) == (D(6), D("1.5"), D(0))
    assert (next_day["available_hours"], next_day["actual_hours"], next_day["actual_load_ratio"]) == (None, D(2), None)
    first, _ = daily_load(day, end, calendar, loads, include_approved_overtime=True)
    assert first["available_hours"] == D(8) and first["planned_load_ratio"] == D("1.125")


def test_closed_day_and_invalid_facts():
    day = date(2026, 4, 2)
    end = day + timedelta(days=1)
    closed = CalendarDay(day, D(8), D(8), D(0))
    row = daily_load(day, end, [closed], [LoadDay(day, D(0), None)])[0]
    assert row["available_hours"] == 0 and row["planned_load_ratio"] is None and row["actual_hours"] is None
    with pytest.raises(ValueError, match="Duplicate"):
        daily_load(day, end, [closed, closed], [])
    with pytest.raises(ValueError, match="nonnegative"):
        daily_load(day, end, [], [LoadDay(day, D("NaN"), None)])
    with pytest.raises(ValueError, match="Maintenance"):
        daily_load(day, end, [CalendarDay(day, D(2), D(3), D(0))], [])


def test_aggregation_uses_only_covered_day_and_kind():
    day = date(2026, 4, 2)
    snapshot = datetime(2026, 4, 2, tzinfo=timezone.utc)
    rows = [Allocation(str(i), f"op{i}", "WC1", "P1", day, "UTC", snapshot, kind, D(hours), "source", "1")
            for i, (kind, hours) in enumerate([("PLANNED", 2), ("PLANNED", 1), ("ACTUAL", 7)])]
    common = dict(plant="P1", work_center="WC1", snapshot=snapshot, timezone_name="UTC", start=day,
                  end=day + timedelta(days=1), calendar=[CalendarDay(day, D(8), D(2), D(0))])
    result, = summarize_allocations(rows, **common, complete_days=[(day, "PLANNED")])
    assert result["planned_hours"] == D(3) and result["planned_load_ratio"] == D("0.500000")
    assert result["actual_hours"] is None and result["actual_load_ratio"] is None
    result, = summarize_allocations([], **common, complete_days=[(day, "ACTUAL")])
    assert result["actual_hours"] == 0 and result["planned_hours"] is None
