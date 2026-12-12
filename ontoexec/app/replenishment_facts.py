"""Arithmetic for a single-level replenishment calculation from resolved facts.

The caller must obtain a complete, authorized BOM and matching inventory facts.
This module does not select sources, infer missing stock, or issue queries.
"""
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, localcontext


@dataclass(frozen=True)
class StockFact:
    item_id: str
    plant_id: str
    as_of: datetime
    available: Decimal


@dataclass(frozen=True)
class BomFact:
    item_id: str
    quantity_per: Decimal
    scrap_factor: Decimal


@dataclass(frozen=True)
class MaterialGap:
    item_id: str
    required: Decimal
    available: Decimal
    gap: Decimal


def _valid_quantity(value: Decimal) -> bool:
    return (isinstance(value, Decimal) and value.is_finite()
            and Decimal(0) <= value < Decimal('1e18')
            and value.as_tuple().exponent >= -6)


def calculate_gaps(target: int, finished: StockFact, bom: tuple[BomFact, ...],
                   component_stock: tuple[StockFact, ...]) -> tuple[Decimal, tuple[MaterialGap, ...]]:
    """Calculate without rounding; reject incomplete or inconsistent facts."""
    if type(target) is not int or not 1 <= target <= 100_000:
        raise ValueError('invalid target quantity')
    if not bom or not finished.plant_id or finished.as_of.utcoffset() is None:
        raise ValueError('BOM, plant and an unambiguous snapshot are required')
    stock_by_item = {fact.item_id: fact for fact in component_stock}
    bom_items = {line.item_id for line in bom}
    if (len(stock_by_item) != len(component_stock) or len(bom_items) != len(bom)
            or set(stock_by_item) != bom_items or not all(bom_items)
            or not finished.item_id or finished.item_id in bom_items):
        raise ValueError('BOM and inventory must identify matching, unique components')
    for fact in (finished, *component_stock):
        if (fact.plant_id != finished.plant_id or fact.as_of != finished.as_of
                or not _valid_quantity(fact.available)):
            raise ValueError('inconsistent or invalid inventory facts')
    with localcontext() as context:
        context.prec = 80
        production = max(Decimal(0), Decimal(target) - finished.available)
        gaps = []
        for line in bom:
            if (not _valid_quantity(line.quantity_per) or line.quantity_per <= 0
                    or not _valid_quantity(line.scrap_factor) or line.scrap_factor < 1):
                raise ValueError('invalid BOM quantities')
            required = production * line.quantity_per * line.scrap_factor
            available = stock_by_item[line.item_id].available
            gaps.append(MaterialGap(line.item_id, required, available, max(Decimal(0), required - available)))
    return production, tuple(gaps)
