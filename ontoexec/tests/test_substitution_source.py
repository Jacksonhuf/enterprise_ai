from datetime import date
from decimal import Decimal

import pytest

from app.substitution_calculation import BomLineScope
from app.substitution_source import qualify


LINE = BomLineScope("L1", "V1", "finished", "main", "EA")
ROW = dict(qualification_id="q1", bom_line_id="L1", bom_version="V1", primary_item_id="main",
           alternate_item_id="second", plant_id="P1", effective_from="2030-01-01", effective_to="2030-02-01",
           primary_unit="EA", alternate_unit="BOX", primary_units_per_alternate_unit="2.5", decision="APPROVED",
           source_ref="fixture", source_revision="v1")


def test_qualification_retains_identity_ratio_window_and_source():
    approval, source = qualify(ROW, {LINE.line_id: LINE})
    assert approval.line == LINE and approval.effective_to == date(2030, 2, 1)
    assert approval.primary_units_per_alternate_unit == Decimal("2.5") and approval.alternate_uom == "BOX"
    assert source == {"source_ref": "fixture", "source_revision": "v1"}


@pytest.mark.parametrize("change", [{"bom_version": "V2"}, {"primary_unit": "KG"}, {"source_ref": ""},
    {"decision": "UNKNOWN"}, {"effective_to": "2030-01-01"}, {"primary_units_per_alternate_unit": "NaN"}])
def test_incomplete_or_mismatched_facts_refused(change):
    with pytest.raises(ValueError):
        qualify(ROW | change, {LINE.line_id: LINE})
