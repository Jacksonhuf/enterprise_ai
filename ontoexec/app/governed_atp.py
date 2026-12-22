"""Evaluate already-qualified dated supply plans without a reference-fixture fallback."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class Supply:
    receipt_id: str
    available_on: date
    quantity: Decimal


@dataclass(frozen=True)
class Plan:
    plan_id: str
    receipts: tuple[Supply, ...]
    incremental_cost: Decimal
    currency: str
    evidence_refs: tuple[str, ...]


def evaluate_plans(quantity, requested_on, as_of, currency, plans):
    """Rank full-quantity plans meeting the requested date by like-for-like cost.

    The caller must build each complete plan from authorized, net qualified
    receipts for the same order, plant, unit and snapshot. Plans are alternatives,
    not additive. This does not build a schedule or estimate confidence.
    """
    def number(value, *, positive=False):
        if not isinstance(value, Decimal) or not value.is_finite() or value < 0 or (positive and not value):
            raise ValueError("Invalid ATP quantity or cost")

    number(quantity, positive=True)
    if type(as_of) is not date or type(requested_on) is not date or requested_on < as_of:
        raise ValueError("Invalid business date")
    if not isinstance(currency, str) or len(currency) != 3 or not currency.isascii() or not currency.isupper() or not currency.isalpha():
        raise ValueError("Invalid comparison currency")
    if not isinstance(plans, (tuple, list)) or not 1 <= len(plans) <= 32:
        raise ValueError("Missing or excessive supply plans")
    rows, seen = [], set()
    for plan in plans:
        if (type(plan) is not Plan or not plan.plan_id or plan.plan_id in seen or plan.currency != currency
                or not plan.evidence_refs or not all(isinstance(r, str) and r.strip() for r in plan.evidence_refs)
                or not 1 <= len(plan.receipts) <= 1000):
            raise ValueError("Invalid, incomparable or unproven supply plan")
        seen.add(plan.plan_id)
        number(plan.incremental_cost)
        ids = set()
        for receipt in plan.receipts:
            if (type(receipt) is not Supply or not receipt.receipt_id or receipt.receipt_id in ids
                    or type(receipt.available_on) is not date or receipt.available_on < as_of):
                raise ValueError("Invalid or duplicate qualified supply")
            ids.add(receipt.receipt_id)
            number(receipt.quantity)
        cumulative, possible_on = Decimal(0), None
        for receipt in sorted(plan.receipts, key=lambda x: x.available_on):
            cumulative += receipt.quantity
            if cumulative >= quantity:
                possible_on = receipt.available_on
                break
        rows.append({"plan_id": plan.plan_id, "full_quantity_available_on": possible_on,
                     "meets_requested_date": possible_on is not None and possible_on <= requested_on,
                     "incremental_cost": plan.incremental_cost, "currency": currency,
                     "evidence_refs": plan.evidence_refs})
    ranked = sorted((row for row in rows if row["meets_requested_date"]),
                    key=lambda r: (r["incremental_cost"], r["full_quantity_available_on"], r["plan_id"]))
    return {"plans": rows, "ranked_on_time_plan_ids": [r["plan_id"] for r in ranked], "confidence_score": None}
