import pytest

from app.errors import DeError
from app.replenishment_service import HttpC2Adapter, run


def iri(kind, key):
    return f"urn:abc-val:{kind}/{key}"


ORDER = iri("customer-order", "SO1002")
PRODUCT = iri("finished-item", "FG_A100")
UNRELATED_PRODUCT = iri("finished-item", "FG_C300")
BOM_LINE = iri("bom-line", "BOMI_A100_1")
UNRELATED_LINE = iri("bom-line", "BOMI_C300_1")
COMPONENT_STOCK = iri("stock-quantity", "INV004")
UNRELATED_STOCK = iri("inventory", "INV009")


@pytest.fixture
def c2_scope(monkeypatch):
    config = {"key": {"mapping_id": "abc-val-replenishment"}}
    ctx = {"asset": {"config_ref": config}, "call_id": "test_replenishment"}
    facts = {
        "orders": [(ORDER, PRODUCT)],
        "finished-item.bom": [(UNRELATED_PRODUCT, UNRELATED_LINE), (PRODUCT, BOM_LINE)],
        "bom-line.quantity_per": [(UNRELATED_LINE, "9"), (BOM_LINE, "1")],
        "bom-line.scrap_factor": [(UNRELATED_LINE, "1.05"), (BOM_LINE, "1.02")],
        "bom-line.bom_child_material_key": [(UNRELATED_LINE, "COMP_PANEL_C"), (BOM_LINE, "COMP_CHIP_X1")],
        "bom-line.bom_version": [(UNRELATED_LINE, "V2"), (BOM_LINE, "V1")],
        "stock-quantity.available_qty": [],
        "inventory.inventory_material_key": [],
        "inventory.inventory_plant_id": [],
        "inventory.last_updated": [],
        "inventory.quantity": [],
    }
    for key, item, qty, plant, snapshot in (
        ("INV009", "COMP_PANEL_C", "80", "OTHER", "2026-04-03T08:00:00"),
        ("INV004", "COMP_CHIP_X1", "60", "PLANT1", "2026-04-02T08:00:00"),
        ("INV001", "FG_A100", "20", "PLANT1", "2026-04-02T08:00:00"),
    ):
        inventory = iri("inventory", key)
        stock = iri("stock-quantity", key)
        facts["stock-quantity.available_qty"].append((stock, qty))
        facts["inventory.inventory_material_key"].append((inventory, item))
        facts["inventory.inventory_plant_id"].append((inventory, plant))
        facts["inventory.last_updated"].append((inventory, snapshot))
        facts["inventory.quantity"].append((inventory, stock))

    def execute(_adapter, payload, request_context):
        query = payload["query_ir"]["query"]
        assert query["operation"] == "LIST"
        field = query["field_item"]
        subject = query.get("subject")
        if field == "orders":
            assert subject == ORDER
        if field == "finished-item.bom":
            assert subject == PRODUCT
        rows = [
            {"subject": key, "value": value}
            for key, value in facts[field]
            if subject is None or subject == key
        ]
        return {
            "rows": rows,
            "row_count": len(rows),
            "c2": {
                "config": config,
                "has_more": False,
                "scope_ref": "test-c2-scope",
                "call_id": request_context["call_id"],
            },
        }

    monkeypatch.setenv("DE_A4_URL", "http://127.0.0.1:18082")
    monkeypatch.setattr(HttpC2Adapter, "execute", execute)
    return ctx, facts


def test_replenishment_ignores_unrelated_bom_and_inventory(c2_scope):
    ctx, _ = c2_scope

    result = run("SO1002", 350, ctx)

    assert result["value"] is True
    detail = result["detail"]
    assert detail["finished_item_id"] == "FG_A100"
    assert detail["snapshot_date"] == "2026-04-02"
    assert detail["rows"] == [["芯片", "336.6", "60", "276.6"]]
    assert len({receipt["call_id"] for receipt in detail["c2_receipts"]}) == 11


@pytest.mark.parametrize(
    ("problem", "message"),
    [
        ("missing_bom_quantity", "BOM 字段未覆盖同一组记录"),
        ("duplicate_bom_quantity", "补货查询返回了不唯一的记录"),
        ("missing_stock_quantity", "库存记录不完整或不唯一"),
        ("duplicate_required_item", "目标物料库存记录不唯一"),
    ],
)
def test_replenishment_rejects_missing_or_ambiguous_required_facts(c2_scope, problem, message):
    ctx, facts = c2_scope
    if problem == "missing_bom_quantity":
        facts["bom-line.quantity_per"] = [(UNRELATED_LINE, "9")]
    elif problem == "duplicate_bom_quantity":
        facts["bom-line.quantity_per"].append((BOM_LINE, "2"))
    elif problem == "missing_stock_quantity":
        facts["stock-quantity.available_qty"] = [
            row for row in facts["stock-quantity.available_qty"] if row[0] != COMPONENT_STOCK
        ]
    else:
        facts["inventory.inventory_material_key"] = [
            (key, "COMP_CHIP_X1" if key == UNRELATED_STOCK else value)
            for key, value in facts["inventory.inventory_material_key"]
        ]

    with pytest.raises(DeError, match=message) as error:
        run("SO1002", 350, ctx)

    assert error.value.code == "EXECUTION_ERROR"
    assert error.value.stage == "D2"
