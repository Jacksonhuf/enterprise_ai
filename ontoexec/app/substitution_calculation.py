"""Pure substitution simulation over authorized, qualified replenishment facts.

The caller must provide the complete raw BOM gap set and resolve source authority,
effective BOM/version, approval scope and unit semantics before invoking this core.
No IO, entitlement checks, unit inference, stock reservations or substitutions chains
are performed here. Quantities are exact fractions; applying the result operationally
requires a separately approved policy for indivisible units and competing lines.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from fractions import Fraction


@dataclass(frozen=True)
class BomLineScope:
    line_id: str
    bom_version: str
    finished_item_id: str
    primary_item_id: str
    primary_uom: str


@dataclass(frozen=True)
class RawShortage:
    line: BomLineScope
    quantity: Decimal


@dataclass(frozen=True)
class SubstitutionApproval:
    approval_id: str
    line: BomLineScope
    alternate_item_id: str
    alternate_uom: str
    plant_id: str
    effective_from: date
    effective_to: date  # Exclusive, as in the governed source contract.
    status: str
    primary_units_per_alternate_unit: Decimal | None


@dataclass(frozen=True)
class AlternateStock:
    stock_id: str
    item_id: str
    uom: str
    plant_id: str
    snapshot: datetime
    available: Decimal


@dataclass(frozen=True)
class SubstitutionResult:
    raw: RawShortage
    net_shortage: Fraction | None
    reason: str
    approval: SubstitutionApproval | None = None
    stock: AlternateStock | None = None
    alternate_used: Fraction = Fraction(0)
    primary_covered: Fraction = Fraction(0)


def _identity(*values: str) -> None:
    if any(not isinstance(v, str) or not v or v != v.strip() for v in values):
        raise ValueError("missing or invalid identity")


def _line(line: BomLineScope) -> None:
    _identity(line.line_id, line.bom_version, line.finished_item_id,
              line.primary_item_id, line.primary_uom)
    if line.finished_item_id == line.primary_item_id:
        raise ValueError("invalid BOM line")


def _quantity(value: Decimal | None, *, positive: bool = False) -> Fraction:
    # Same source bounds as replenishment facts, plus room for computed gaps.
    if (not isinstance(value, Decimal) or not value.is_finite()
            or not 0 <= value < Decimal("1e44") or value.as_tuple().exponent < -18
            or (positive and value == 0)):
        raise ValueError("missing or invalid quantity")
    return Fraction(value)


def _date(value: date) -> None:
    if type(value) is not date:
        raise ValueError("an explicit calendar date is required")


def _snapshot(value: datetime) -> None:
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError("an unambiguous inventory snapshot is required")


def calculate_substitutions(
    shortages: tuple[RawShortage, ...],
    approvals: tuple[SubstitutionApproval, ...],
    stock: tuple[AlternateStock, ...],
    *,
    plant_id: str,
    required_date: date,
    snapshot: datetime,
    approvals_complete: bool,
) -> tuple[SubstitutionResult, ...]:
    """Calculate exact net shortages, without changing the raw shortages.

    Results and simulated allocation are in BOM line ID order. Only one applicable
    approval and one matching stock row per alternate item are accepted. Ambiguous
    or unresolved cases have no net value; ineligible approvals yield no credit.
    Items already counted in the primary or finished inventory are never credited
    again. Plant and snapshot select one shared ledger across all eligible lines.
    Invalid input facts raise ValueError, with no partial calculation returned.
    """
    _identity(plant_id)
    _date(required_date)
    _snapshot(snapshot)
    if type(approvals_complete) is not bool:
        raise ValueError("Explicit approval coverage is required")
    line_ids = set()
    bom_scopes = set()
    reserved_items = set()
    for raw in shortages:
        line = raw.line
        _line(line)
        _quantity(raw.quantity)
        if line.line_id in line_ids:
            raise ValueError("duplicate raw BOM line")
        line_ids.add(line.line_id)
        bom_scopes.add((line.finished_item_id, line.bom_version))
        reserved_items.update((line.primary_item_id, line.finished_item_id))
    if len(bom_scopes) > 1:
        raise ValueError("raw shortages must belong to one selected BOM version")

    applicable = defaultdict(list)
    approval_ids = set()
    for approval in approvals:
        _line(approval.line)
        _identity(approval.approval_id, approval.alternate_item_id,
                  approval.alternate_uom, approval.plant_id)
        _date(approval.effective_from)
        _date(approval.effective_to)
        if (approval.approval_id in approval_ids
                or approval.effective_from >= approval.effective_to
                or approval.status not in {"Approved", "Rejected", "Pending"}
                or approval.alternate_item_id == approval.line.primary_item_id):
            raise ValueError("invalid or duplicate approval fact")
        approval_ids.add(approval.approval_id)
        # Negative decisions do not supply a conversion factor.
        if approval.status == "Approved":
            _quantity(approval.primary_units_per_alternate_unit, positive=True)
        if (approval.plant_id == plant_id
                and approval.effective_from <= required_date < approval.effective_to):
            applicable[approval.line.line_id].append(approval)

    stock_by_item = defaultdict(list)
    stock_ids = set()
    remaining = {}
    for row in stock:
        _identity(row.stock_id, row.item_id, row.uom, row.plant_id)
        _snapshot(row.snapshot)
        if row.stock_id in stock_ids:
            raise ValueError("duplicate stock identity")
        stock_ids.add(row.stock_id)
        available = _quantity(row.available)
        if row.plant_id == plant_id and row.snapshot == snapshot:
            stock_by_item[row.item_id].append(row)
            remaining[row.stock_id] = available

    results = []
    for raw in sorted(shortages, key=lambda row: row.line.line_id):
        gap = _quantity(raw.quantity)
        if not gap:
            results.append(SubstitutionResult(raw, gap, "no_raw_shortage"))
            continue
        if not approvals_complete:
            results.append(SubstitutionResult(raw, None, "approval_scope_incomplete"))
            continue
        candidates = applicable[raw.line.line_id]
        if any(a.line != raw.line for a in candidates):
            results.append(SubstitutionResult(raw, None, "conflicting_bom_identity"))
            continue
        approved = [a for a in candidates if a.status == "Approved"]
        if not approved:
            results.append(SubstitutionResult(raw, gap, "no_applicable_approval"))
            continue
        approval = approved[0]
        if len(approved) != 1 or any(
            a.status != "Approved" and a.alternate_item_id == approval.alternate_item_id
            for a in candidates
        ):
            results.append(SubstitutionResult(raw, None, "ambiguous_approval"))
            continue
        if approval.alternate_item_id in reserved_items:
            results.append(SubstitutionResult(raw, None, "stock_already_counted", approval))
            continue
        rows = stock_by_item[approval.alternate_item_id]
        if len(rows) != 1 or rows[0].uom != approval.alternate_uom:
            results.append(SubstitutionResult(raw, None, "unresolved_alternate_stock", approval))
            continue
        row = rows[0]
        ratio = _quantity(approval.primary_units_per_alternate_unit, positive=True)
        used = min(remaining[row.stock_id], gap / ratio)
        covered = used * ratio
        remaining[row.stock_id] -= used
        results.append(SubstitutionResult(raw, gap - covered,
                                          "applied" if used else "no_alternate_stock",
                                          approval, row, used, covered))
    return tuple(results)
