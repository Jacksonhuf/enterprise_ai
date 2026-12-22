import pytest

from app.substitution_calculation import BomLineScope
from validate_substitution_export import validate


LINE = BomLineScope("L1", "V1", "finished", "main", "EA")
ROW = dict(qualification_id="q1", bom_line_id="L1", bom_version="V1", primary_item_id="main",
           alternate_item_id="second", plant_id="P1", effective_from="2030-01-01", effective_to="2030-02-01",
           primary_unit="EA", alternate_unit="BOX", primary_units_per_alternate_unit="2.5", decision="APPROVED",
           source_ref="fixture", source_revision="v1")


def test_nonoverlapping_windows_are_valid():
    later = ROW | {"qualification_id": "q2", "effective_from": "2030-02-01", "effective_to": "2030-03-01"}
    assert validate([ROW, later], {"L1": LINE}, {("second", "P1")}) == 2


@pytest.mark.parametrize("rows,bom,stock", [([ROW], {}, {("second", "P1")}), ([ROW], {"L1": LINE}, set()),
    ([ROW, ROW | {"qualification_id": "different"}], {"L1": LINE}, {("second", "P1")}),
    ([ROW | {"primary_units_per_alternate_unit": "0.000000001"}], {"L1": LINE}, {("second", "P1")})])
def test_unmatched_or_ambiguous_export_rejected(rows, bom, stock):
    with pytest.raises(ValueError, match="Row"):
        validate(rows, bom, stock)
