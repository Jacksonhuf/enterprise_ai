"""Validate source schedules before aggregation; validation does not grant access."""

from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


@dataclass(frozen=True)
class Allocation:
    allocation_id: str
    operation_id: str
    work_center_id: str
    plant_id: str
    business_date: date
    business_timezone: str
    observed_at_utc: datetime
    kind: str
    resource_hours: Decimal
    source_ref: str
    source_revision: str


def validate_allocations(rows, *, plant, work_center, snapshot, timezone_name, start, end):
    """Validate one explicitly selected snapshot and half-open business window.

    This only checks supplied facts. It does not prove source coverage or recast
    the observation timestamp as the operation's business date.
    """
    def identifier(value):
        return isinstance(value, str) and bool(value) and value.strip() == value

    if (not all(map(identifier, (plant, work_center, timezone_name)))
            or not isinstance(snapshot, datetime) or snapshot.tzinfo is not timezone.utc
            or type(start) is not date or type(end) is not date or not 1 <= (end - start).days <= 31):
        raise ValueError("Invalid allocation snapshot or date window")
    try:
        ZoneInfo(timezone_name)
    except (ValueError, ZoneInfoNotFoundError):
        raise ValueError("Unknown business time zone") from None

    ids, logical_keys, revisions = set(), set(), {}
    for row in rows:
        if (type(row) is not Allocation or not all(map(identifier, (row.allocation_id, row.operation_id,
                row.source_ref, row.source_revision))) or row.plant_id != plant or row.work_center_id != work_center
                or row.business_timezone != timezone_name or not isinstance(row.observed_at_utc, datetime)
                or row.observed_at_utc.tzinfo is not timezone.utc or row.observed_at_utc != snapshot
                or type(row.business_date) is not date or not start <= row.business_date < end
                or row.kind not in ("PLANNED", "ACTUAL") or not isinstance(row.resource_hours, Decimal)
                or not row.resource_hours.is_finite() or row.resource_hours < 0):
            raise ValueError("Invalid or inconsistent allocation fact")
        # A record from another version or source must not duplicate a dated
        # operation allocation when deriving one total for this center.
        logical = (row.operation_id, row.business_date, row.kind)
        if row.allocation_id in ids or logical in logical_keys:
            raise ValueError("Duplicate allocation fact")
        if revisions.setdefault((row.source_ref, row.kind), row.source_revision) != row.source_revision:
            raise ValueError("Mixed allocation source revisions")
        ids.add(row.allocation_id)
        logical_keys.add(logical)
    return len(ids)
