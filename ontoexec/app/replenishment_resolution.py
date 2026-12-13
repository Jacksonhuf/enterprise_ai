"""Join governed replenishment facts by explicit business identity."""
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from .replenishment_facts import BomFact, MaterialGap, StockFact, calculate_gaps


@dataclass(frozen=True)
class BomIdentity:
    parent_item_id: str
    item_id: str
    version: str
    quantity_per: Decimal
    scrap_factor: Decimal


def resolve_gaps(
    target: int,
    *,
    finished_item_id: str,
    plant_id: str,
    snapshot: datetime,
    bom_version: str,
    expected_line_ids: frozenset[str],
    lines: dict[str, BomIdentity],
    stock: tuple[StockFact, ...],
) -> tuple[Decimal, tuple[MaterialGap, ...]]:
    """Check row coverage before calculating; never assign inventory by position.

    The caller must independently establish that the authorized order, effective
    BOM selection, complete line identifiers and snapshot belong to one scope.
    """
    if (not finished_item_id or not plant_id or not bom_version or not expected_line_ids
            or not all(expected_line_ids) or lines.keys() != expected_line_ids):
        raise ValueError('missing or unexpected BOM lines')
    if any(line.parent_item_id != finished_item_id or line.version != bom_version
           for line in lines.values()):
        raise ValueError('BOM lines do not match the selected item and version')
    if any(row.plant_id != plant_id or row.as_of != snapshot for row in stock):
        raise ValueError('inventory does not match the selected plant and snapshot')
    finished = [row for row in stock if row.item_id == finished_item_id]
    if len(finished) != 1:
        raise ValueError('expected exactly one finished-item inventory record')
    bom = tuple(BomFact(lines[key].item_id, lines[key].quantity_per, lines[key].scrap_factor)
                for key in sorted(lines))
    return calculate_gaps(target, finished[0], bom,
                          tuple(row for row in stock if row.item_id != finished_item_id))
