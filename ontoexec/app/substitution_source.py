"""Translate verified qualification facts into D/E calculation inputs."""

from datetime import date
from decimal import Decimal

from .substitution_calculation import SubstitutionApproval


FIELDS = frozenset({"qualification_id", "bom_line_id", "bom_version", "primary_item_id",
                    "alternate_item_id", "plant_id", "effective_from", "effective_to", "primary_unit",
                    "alternate_unit", "primary_units_per_alternate_unit", "decision", "source_ref", "source_revision"})
DECISIONS = {"APPROVED": "Approved", "REJECTED": "Rejected", "PENDING": "Pending"}


def qualify(row, bom_lines):
    """Bind one governed row to the already selected BOM line. No database or client input.

    The reader still owns row authority, version pinning and completeness. The
    returned source reference is provenance metadata, not a trusted receipt.
    """
    if (type(row) is not dict or set(row) != FIELDS
            or any(not isinstance(value, str) or not value or value != value.strip() for value in row.values())):
        raise ValueError("Incomplete substitution qualification")
    line = bom_lines.get(row["bom_line_id"])
    if line is None or (line.line_id, line.bom_version, line.primary_item_id, line.primary_uom) != (
            row["bom_line_id"], row["bom_version"], row["primary_item_id"], row["primary_unit"]):
        raise ValueError("Qualification does not match selected BOM line")
    start, end = (date.fromisoformat(row[k]) for k in ("effective_from", "effective_to"))
    ratio = Decimal(row["primary_units_per_alternate_unit"])
    status = DECISIONS.get(row["decision"])
    if (start.isoformat() != row["effective_from"] or end.isoformat() != row["effective_to"]
            or start >= end or not ratio.is_finite() or ratio <= 0 or status is None
            or row["alternate_item_id"] == row["primary_item_id"]):
        raise ValueError("Invalid substitution scope or conversion")
    return (SubstitutionApproval(row["qualification_id"], line, row["alternate_item_id"],
                                 row["alternate_unit"], row["plant_id"], start, end, status,
                                 ratio if status == "Approved" else None),
            {"source_ref": row["source_ref"], "source_revision": row["source_revision"]})
