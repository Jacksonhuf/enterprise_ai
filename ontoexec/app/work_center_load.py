"""Compare dated, same-snapshot resource hours; never infer load from a calendar."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_EVEN, localcontext

from .planning_source_validation import validate_allocations


@dataclass(frozen=True)
class CalendarDay:
    day: date
    base_hours: Decimal
    maintenance_hours: Decimal
    approved_overtime_hours: Decimal


@dataclass(frozen=True)
class LoadDay:
    day: date
    planned_hours: Decimal | None
    actual_hours: Decimal | None


def _hours(value):
    if (not isinstance(value, Decimal) or not value.is_finite() or not 0 <= value < Decimal("1e12")
            or value.as_tuple().exponent < -4):
        raise ValueError("Resource hours must be finite and nonnegative, within 12 digits and 4 decimals")
    return value


def daily_load(start, end, calendar, load, *, include_approved_overtime=False):
    """Calculate a half-open window for one authorized center and source snapshot.

    Inputs are dated daily totals in resource hours. A supplied zero is measured;
    an absent value is unknown. Only use with sources that supply these totals.
    """
    if (type(start) is not date or type(end) is not date or not 1 <= (end - start).days <= 31
            or type(include_approved_overtime) is not bool):
        raise ValueError("Invalid daily load window or policy")

    def index(rows, cls):
        found = {}
        for row in rows:
            if type(row) is not cls or isinstance(row.day, datetime) or type(row.day) is not date:
                raise ValueError("Invalid dated fact")
            if not start <= row.day < end or row.day in found:
                raise ValueError("Duplicate or out-of-window daily fact")
            found[row.day] = row
        return found

    availability, totals = index(calendar, CalendarDay), index(load, LoadDay)
    out = []
    for offset in range((end - start).days):
        day = start + timedelta(days=offset)
        c, used = availability.get(day), totals.get(day)
        available = None
        if c is not None:
            regular = _hours(c.base_hours) - _hours(c.maintenance_hours)
            overtime = _hours(c.approved_overtime_hours)
            if regular < 0:
                raise ValueError("Maintenance exceeds regular capacity")
            available = regular + (overtime if include_approved_overtime else Decimal(0))
        planned = _hours(used.planned_hours) if used is not None and used.planned_hours is not None else None
        actual = _hours(used.actual_hours) if used is not None and used.actual_hours is not None else None
        out.append({"day": day, "available_hours": available, "planned_hours": planned, "actual_hours": actual,
                    "planned_load_ratio": _ratio(planned, available),
                    "actual_load_ratio": _ratio(actual, available)})
    return out


def _ratio(hours, available):
    if hours is None or available is None or not available:
        return None
    with localcontext() as ctx:
        ctx.prec = 40
        return (hours / available).quantize(Decimal("0.000001"), rounding=ROUND_HALF_EVEN)


def summarize_allocations(rows, *, plant, work_center, snapshot, timezone_name, start, end,
                          calendar, complete_days, include_approved_overtime=False):
    """Aggregate validated facts; completeness comes from authoritative readers.

    ``complete_days`` contains explicit day/kind coverage confirmations. Empty
    or omitted coverage never counts as asserted zero load.
    """
    validate_allocations(rows, plant=plant, work_center=work_center, snapshot=snapshot,
                         timezone_name=timezone_name, start=start, end=end)
    coverage = set()
    for entry in complete_days:
        if (type(entry) is not tuple or len(entry) != 2 or type(entry[0]) is not date
                or not start <= entry[0] < end or entry[1] not in ("PLANNED", "ACTUAL") or entry in coverage):
            raise ValueError("Invalid or duplicate coverage record")
        coverage.add(entry)
    totals = {entry: Decimal(0) for entry in coverage}
    with localcontext() as ctx:
        ctx.prec = 40
        for row in rows:
            amount = _hours(row.resource_hours)
            key = (row.business_date, row.kind)
            if key in totals:
                totals[key] += amount
        load_days = [LoadDay(day, totals.get((day, "PLANNED")), totals.get((day, "ACTUAL")))
                     for day in sorted({day for day, _ in coverage})]
        return daily_load(start, end, calendar, load_days, include_approved_overtime=include_approved_overtime)
