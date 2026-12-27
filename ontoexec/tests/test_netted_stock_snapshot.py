from datetime import UTC, datetime
from decimal import Decimal

import pytest

from app import netted_replenishment_service as service
from app.substitution_execution import QualificationRead


@pytest.mark.parametrize("observed, expected", [
    ("2026-04-02T08:00:00", ["5", "0"]),
    ("2026-04-02T16:00:00+08:00", ["5", "0"]),
    ("2026-04-01T08:00:00", ["0", "未知"]),
])
def test_alternate_uses_its_own_stock_snapshot(monkeypatch, observed, expected):
    monkeypatch.setenv(service.FLAG, "1")
    monkeypatch.setenv("DE_A4_URL", "http://127.0.0.1:18082")
    monkeypatch.setattr(service, "_manifest", lambda: {"config": {}, "scope": {"subject_iris": ["test"]}})
    row = dict(qualification_id="q1", bom_line_id="L1", bom_version="V1", primary_item_id="main",
               alternate_item_id="alt", plant_id="P1", effective_from="2026-04-01", effective_to="2026-05-01",
               primary_unit="EA", alternate_unit="EA", primary_units_per_alternate_unit="1", decision="APPROVED",
               source_ref=service.MARKER + ":q13-alt-2026-04", source_revision="synthetic-v1")
    monkeypatch.setattr(service, "read_qualifications", lambda *a, **k: QualificationRead((row,), True, ("qual",)))
    path = "urn:abc-val:bom-line/L1"

    def raw(order, target, ctx, *, governed_version, facts):
        facts.update(plant_id="P1", snapshot=datetime(2026, 4, 2, 8, tzinfo=UTC),
                     bom_version="V1", finished_item_id="FG", lines={path: {"primary_item_id": "main"}},
                     gaps=[dict(path=path, required=Decimal(5), available=Decimal(0), gap=Decimal(5))],
                     inventory=[dict(stock_id="stock", item_id="alt", plant_id="P1", updated=observed,
                                     available=Decimal(10))])
        return {"detail": {"c2_receipts": [{"call_id": "stock"}]}}

    monkeypatch.setattr(service, "run", raw)
    result = service.evaluate_netted_rule({"order_id": "SO1002", "target_quantity": 5}, {})["detail"]
    assert result["net_rows"][0][-2:] == expected
