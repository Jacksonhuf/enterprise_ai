"""Internal ATP preflight: missing governed inputs cannot yield a commitment."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime


# Each reader must verify authorization, exact mapping and source completeness
# before projecting one of these inputs. Never populate this from tool arguments.
REQUIRED = ("order_bom", "stock", "inbound_eligibility", "routing", "capacity_calendar",
            "scheduled_load", "incremental_cost")


@dataclass(frozen=True)
class QualifiedInput:
    plant_id: str
    snapshot: datetime
    receipt_refs: tuple[str, ...]
    complete: bool


def preflight(plant_id: str, snapshot: datetime, inputs: Mapping[str, QualifiedInput]):
    """Return missing/inconsistent input families, without exposing proof data."""
    if (not isinstance(plant_id, str) or not plant_id.strip() or plant_id != plant_id.strip()
            or not isinstance(snapshot, datetime) or snapshot.utcoffset() is None
            or not isinstance(inputs, Mapping) or set(inputs) - set(REQUIRED)):
        raise ValueError("Invalid ATP source boundary")
    missing, inconsistent = [], []
    for name in REQUIRED:
        if name not in inputs:
            missing.append(name)
            continue
        item = inputs[name]
        if (type(item) is not QualifiedInput or type(item.complete) is not bool
                or item.plant_id != plant_id or not isinstance(item.snapshot, datetime)
                or item.snapshot.utcoffset() is None or item.snapshot != snapshot
                or not isinstance(item.receipt_refs, tuple) or not item.receipt_refs
                or any(not isinstance(ref, str) or not ref.strip() for ref in item.receipt_refs)
                or len(set(item.receipt_refs)) != len(item.receipt_refs)):
            inconsistent.append(name)
        elif not item.complete:
            missing.append(name)
    return {"ready": not missing and not inconsistent, "missing": missing, "inconsistent": inconsistent}
