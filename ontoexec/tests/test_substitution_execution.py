import json
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from app.substitution_calculation import AlternateStock, BomLineScope, RawShortage
from app.substitution_execution import QualificationRead, execute_substitution


LINE = BomLineScope("line", "v1", "finished", "main", "EA")
DAY = date(2030, 1, 2)
STAMP = datetime(2030, 1, 1, tzinfo=UTC)
ROW = dict(qualification_id="q1", bom_line_id="line", bom_version="v1", primary_item_id="main",
           alternate_item_id="alt", plant_id="plant", effective_from="2030-01-01", effective_to="2030-02-01",
           primary_unit="EA", alternate_unit="BOX", primary_units_per_alternate_unit="3", decision="APPROVED",
           source_ref="approved-fixture", source_revision="1")
STOCK = AlternateStock("stock", "alt", "BOX", "plant", STAMP, Decimal(2))


def run(read, stock_refs=("stock-proof",)):
    return execute_substitution((RawShortage(LINE, Decimal(5)),), read, (STOCK,), stock_receipt_refs=stock_refs,
                                plant_id="plant", required_date=DAY, snapshot=STAMP)


def test_full_projection_has_exact_rational_quantities_and_sources():
    result = run(QualificationRead((ROW,), True, ("qualification-proof",)))
    row, = result["rows"]
    assert result["status"] == "COMPLETE"
    assert row["net_shortage"] == {"numerator": "0", "denominator": "1"}
    assert row["alternate_used"] == {"numerator": "5", "denominator": "3"}
    assert row["raw_shortage"] == {"numerator": "5", "denominator": "1"}
    assert row["stock_id"] == "stock" and row["qualification_source"]["source_revision"] == "1"
    assert result["qualification_receipts"] == ["qualification-proof"]
    assert json.loads(json.dumps(result)) == result


def test_empty_unproven_scope_is_not_the_same_as_complete_empty_scope():
    no_access = run(QualificationRead((), False, ()))
    assert no_access["status"] == "INCOMPLETE" and no_access["rows"][0]["net_shortage"] is None
    empty = run(QualificationRead((), True, ("verified-empty",)))
    assert empty["rows"][0]["net_shortage"] == empty["rows"][0]["raw_shortage"]


@pytest.mark.parametrize("read,stock_refs", [(QualificationRead((ROW,), True, ()), ("stock-proof",)),
    (QualificationRead((ROW,), True, ("proof",)), ()),
    (QualificationRead((ROW | {"primary_unit": "KG"},), True, ("proof",)), ("stock-proof",))])
def test_missing_proof_or_mismatched_bom_does_not_yield_result(read, stock_refs):
    with pytest.raises(ValueError):
        run(read, stock_refs)
