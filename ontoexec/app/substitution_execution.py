"""Compose server-read substitution facts, allocation and evidence projection."""

from dataclasses import dataclass
from fractions import Fraction

from .substitution_calculation import calculate_substitutions
from .substitution_source import qualify


@dataclass(frozen=True)
class QualificationRead:
    """Internal input from a version-pinned reader, never from a request body."""

    rows: tuple[dict[str, str], ...]
    complete: bool
    receipt_refs: tuple[str, ...]


def _fraction(value):
    if value is None:
        return None
    f = Fraction(value)
    return {"numerator": str(f.numerator), "denominator": str(f.denominator)}


def execute_substitution(shortages, qualifications, stocks, *, stock_receipt_refs, plant_id, required_date, snapshot):
    """Return exact raw, applied and net quantities with their source references.

    Receipts must have been verified by the upstream reader. This composition
    cannot verify authorization or publish the result on its own.
    """
    def receipts(values):
        if (type(values) is not tuple or any(not isinstance(x, str) or not x or x != x.strip() for x in values)
                or len(set(values)) != len(values)):
            raise ValueError("Invalid verified receipt references")
        return values

    if (type(qualifications) is not QualificationRead or type(qualifications.complete) is not bool
            or type(qualifications.rows) is not tuple or type(shortages) is not tuple or not shortages
            or type(stocks) is not tuple):
        raise ValueError("Invalid internal substitution read")
    proof = receipts(qualifications.receipt_refs)
    stock_proof = receipts(stock_receipt_refs)
    if (qualifications.rows or qualifications.complete) and not proof:
        raise ValueError("Qualification read requires verified receipts")
    if stocks and not stock_proof:
        raise ValueError("Stock read requires verified receipts")
    lines = {raw.line.line_id: raw.line for raw in shortages}
    qualified = [qualify(row, lines) for row in qualifications.rows]
    provenance = {approval.approval_id: source for approval, source in qualified}
    result = calculate_substitutions(shortages, tuple(approval for approval, _ in qualified), stocks,
                                     plant_id=plant_id, required_date=required_date, snapshot=snapshot,
                                     approvals_complete=qualifications.complete)
    rows = []
    for value in result:
        approval, stock = value.approval, value.stock
        rows.append({"bom_line_id": value.raw.line.line_id, "bom_version": value.raw.line.bom_version,
                     "primary_item_id": value.raw.line.primary_item_id, "primary_unit": value.raw.line.primary_uom,
                     "raw_shortage": _fraction(value.raw.quantity), "net_shortage": _fraction(value.net_shortage),
                     "primary_covered": _fraction(value.primary_covered), "alternate_used": _fraction(value.alternate_used),
                     "reason": value.reason, "approval_id": approval.approval_id if approval else None,
                     "alternate_item_id": approval.alternate_item_id if approval else None,
                     "alternate_unit": approval.alternate_uom if approval else None,
                     "stock_id": stock.stock_id if stock else None,
                     "qualification_source": provenance[approval.approval_id] if approval else None})
    return {"status": "COMPLETE" if all(row["net_shortage"] is not None for row in rows) else "INCOMPLETE",
            "plant_id": plant_id, "required_date": required_date.isoformat(), "snapshot": snapshot.isoformat(),
            "rows": rows, "qualification_receipts": list(proof), "stock_receipts": list(stock_proof)}
