"""Local-only planning examples; never a source of governed facts or receipts."""

from datetime import date, datetime, timedelta, timezone
from decimal import Context, Decimal, localcontext

from .governed_atp import Plan, Supply, evaluate_plans
from .substitution_calculation import AlternateStock, BomLineScope, RawShortage
from .substitution_execution import QualificationRead, execute_substitution
from .work_center_load import CalendarDay, LoadDay, daily_load

_PROVENANCE = "SYNTHETIC_LOCAL_TEST_ONLY"
_START = date(2099, 1, 1)
_DUE = date(2099, 1, 2)
_LATER = date(2099, 1, 3)
_PLANT = "synthetic-plant"


def _q13():
    snapshot = datetime(2099, 1, 1, tzinfo=timezone.utc)
    line = BomLineScope(
        "synthetic-bom-line", "synthetic-v1", "synthetic-finished", "synthetic-primary", "EA"
    )
    alternate = "synthetic-alternate"
    qualification = {
        "qualification_id": "synthetic-qualification",
        "bom_line_id": line.line_id,
        "bom_version": line.bom_version,
        "primary_item_id": line.primary_item_id,
        "alternate_item_id": alternate,
        "plant_id": _PLANT,
        "effective_from": _START.isoformat(),
        "effective_to": _LATER.isoformat(),
        "primary_unit": line.primary_uom,
        "alternate_unit": "BOX",
        "primary_units_per_alternate_unit": "3",
        "decision": "APPROVED",
        "source_ref": "synthetic-qualification-source",
        "source_revision": "synthetic-v1",
    }
    return execute_substitution(
        (RawShortage(line, Decimal(5)),),
        QualificationRead((qualification,), True, ("synthetic-qualification-receipt",)),
        (AlternateStock("synthetic-stock", alternate, "BOX", _PLANT, snapshot, Decimal(2)),),
        stock_receipt_refs=("synthetic-stock-receipt",),
        plant_id=_PLANT,
        required_date=_DUE,
        snapshot=snapshot,
    )


def _atp():
    currency = "XTS"  # ISO 4217 code reserved for testing.
    stock = Supply("synthetic-on-hand", _START, Decimal(3))
    on_time = Supply("synthetic-on-time-receipt", _DUE, Decimal(7))
    late = Supply("synthetic-late-receipt", _LATER, Decimal(7))

    def plan(label, cost, *receipts):
        return Plan(f"synthetic-{label}", receipts, Decimal(cost), currency,
                    (f"synthetic-{label}-evidence",))

    return evaluate_plans(
        Decimal(10),
        _DUE,
        _START,
        currency,
        (
            plan("higher-cost", "9.50", stock, on_time),
            plan("lower-cost", "3.25", stock, on_time),
            plan("late", "1.00", stock, late),
            plan("partial", "0.00", stock),
        ),
    )


def _work_center():
    return {
        "plant_id": _PLANT,
        "work_center_id": "synthetic-work-center",
        "include_approved_overtime": False,
        "rows": daily_load(
            _START,
            _DUE + timedelta(days=1),
            (CalendarDay(_START, Decimal(8), Decimal(2), Decimal(2)),),
            (LoadDay(_START, Decimal(9), Decimal(0)), LoadDay(_DUE, None, Decimal(2))),
            include_approved_overtime=False,
        ),
    }


def _json_value(value):
    if isinstance(value, Decimal):
        return str(value)  # Keep exact values and scale instead of using binary floats.
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: _json_value(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_json_value(item) for item in value]
    return value


def run_case(name: str) -> dict:
    """Return a fresh JSON-native result for ``q13``, ``atp``, or ``work-center``.

    Raises:
        ValueError: If no case has the given name.
    """
    cases = {"q13": _q13, "atp": _atp, "work-center": _work_center}
    if not isinstance(name, str) or name not in cases:
        raise ValueError(f"Unknown synthetic planning case: {name!r}")
    with localcontext(Context(prec=28)):
        result = cases[name]()
    return {"case": name, "provenance": _PROVENANCE, "result": _json_value(result)}
