"""Governed D/E contract tests; no live C2, registry, or fixture writes."""
from types import SimpleNamespace

import httpx
import pytest

from app import d3, e, fg_support, store
from app.adapters import RuleAdapter
from app.errors import DeError
from app.replenishment_service import GOVERNED_RULE_REF


ASSET = "7877fb757aed4d6dadbe9abf149e5329"
SNAPSHOT = "2026-04-02T08:00:00"
PRINCIPAL = {"tenant_id": "42", "actor_user_id": "demo-user", "application_id": "test-app"}
NATIVE = {"tenant_id": "42", "user_id": "demo-user", "application_id": "test-app"}
CONFIG = {"key": {"asset_id": ASSET, "mapping_id": "abc-val-replenishment"},
          "revision": 2, "digest": "sha256:" + "f" * 64}


def ref(kind, key):
    return f"urn:abc-val:{kind}/{key}"


@pytest.fixture
def scoped_c2(monkeypatch):
    """Simulate C2 authorization and the original scoped adapter protocol."""
    orders = {"SO1001": "FG_A100", "SO1002": "FG_A100", "SO1003": "FG_B200",
              "SO1004": "FG_C300", "authorized-order_50": "FG_C300", "EMPTY": None}
    bom = {
        "FG_A100": [("COMP_CHIP_X1", "1.02"), ("COMP_BOARD_A", "1.01"),
                    ("COMP_CASE_A", "1.0"), ("COMP_TESTKIT", "1.0")],
        "FG_B200": [("COMP_BOARD_A", "1.0"), ("COMP_CASE_A", "1.0")],
        "FG_C300": [("COMP_PANEL_C", "1.05"), ("COMP_CASE_A", "1.0")],
    }
    facts = {field: {} for field in (
        "orders", "finished-item.bom", "bom-line.quantity_per", "bom-line.scrap_factor",
        "bom-line.bom_child_material_key", "bom-line.bom_version", "inventory.quantity",
        "inventory.last_updated", "inventory.inventory_plant_id", "inventory.inventory_material_key",
        "stock-quantity.available_qty",
    )}
    for order, product in orders.items():
        if product:
            facts["orders"][ref("customer-order", order)] = [ref("finished-item", product)]
    for product, lines in bom.items():
        paths = []
        for i, (child, factor) in enumerate(lines, 1):
            path = ref("bom-line", f"{product}_{i}")
            paths.append(path)
            facts["bom-line.quantity_per"][path] = ["1"]
            facts["bom-line.scrap_factor"][path] = [factor]
            facts["bom-line.bom_child_material_key"][path] = [child]
            facts["bom-line.bom_version"][path] = ["V1"]
        facts["finished-item.bom"][ref("finished-item", product)] = paths
    for i, (material, quantity) in enumerate((
        ("FG_A100", "20"), ("FG_B200", "120"), ("FG_C300", "20"), ("COMP_CHIP_X1", "60"),
        ("COMP_BOARD_A", "320"), ("COMP_CASE_A", "260"), ("COMP_TESTKIT", "220"),
        ("COMP_PANEL_C", "80"),
    )):
        inventory, stock = ref("inventory", str(i)), ref("stock-quantity", str(i))
        facts["inventory.quantity"][inventory] = [stock]
        facts["inventory.last_updated"][inventory] = [SNAPSHOT]
        facts["inventory.inventory_plant_id"][inventory] = ["PLANT1"]
        facts["inventory.inventory_material_key"][inventory] = [material]
        facts["stock-quantity.available_qty"][stock] = [quantity]
    calls = []
    metadata_override = {}

    def post(url, *, json, timeout, headers):
        assert url == "http://c2.test/c2/v1/semantic-query"
        assert headers["X-Delegation-Token"] == "test-only"
        assert json["principal_context"] == NATIVE
        assert json["limit"] == 100
        ir = json["query_ir"]
        assert ir["config"] == CONFIG
        query = ir["query"]
        calls.append(query)
        field, subject = query["field_item"], query.get("subject")
        assert query["operation"] == "LIST"
        if field == "orders" and subject not in {ref("customer-order", order) for order in orders}:
            return httpx.Response(403, json={"error": "must not disclose provider details"})
        rows = [{"subject": key, "value": value} for key, values in facts[field].items()
                if subject is None or subject == key for value in values]
        return httpx.Response(200, json={"rows": rows, "meta": {
            "config": CONFIG, "call_id": ir["call_id"], "has_more": False,
            "scope_ref": "scope-a", "mapping_revision": 3, **metadata_override.get(field, {}),
        }})

    ctx = {"asset": {"id": ASSET, "version": "v1", "config_ref": CONFIG},
           "call_id": "test:d2:1", "principal": NATIVE,
           "auth_headers": {"X-Delegation-Token": "test-only"}}
    monkeypatch.setenv("DE_A4_URL", "http://c2.test")
    monkeypatch.setenv("DE_MODULE_TRACE", "0")
    monkeypatch.setattr(httpx, "post", post)
    return SimpleNamespace(ctx=ctx, facts=facts, calls=calls, metadata_override=metadata_override)


@pytest.fixture
def registry(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "PLATFORM_DB", tmp_path / "test.db")
    monkeypatch.delenv("DE_REPLENISHMENT_V12_ASSET", raising=False)
    monkeypatch.setenv("DE_FG_DOWNSTREAM", "rules")
    store.init()
    fg_support.ensure_fg_validation_services()
    return store.get_service_record("replenishment-gap", "v1.1")


def test_registration_is_opt_in_immutable_and_separate(registry, monkeypatch):
    sid, version, channel = "replenishment-gap", "v1.2", "INTERNAL_APPLICATION"
    monkeypatch.setenv("DE_REPLENISHMENT_V12_ASSET", ASSET)
    fg_support.ensure_fg_validation_services()
    assert store.get_service(sid, version) is None
    monkeypatch.setenv("DE_FG_DOWNSTREAM", "integrated")
    fg_support.ensure_fg_validation_services()
    fg_support.ensure_fg_validation_services()
    definition, status = store.get_service_record(sid, version)
    assert status == "PUBLISHED" and store.released_on(sid, version, channel)
    assert definition["dependencies"]["assets"] == [ASSET]
    assert definition["steps"][0]["target_asset"] == ASSET
    assert store.get_service_record(sid, "v1.1") == registry
    assert fg_support.evaluate_so1002_rule({"order_id": "SO1002", "target_quantity": 350})["detail"]["rows"][0] == [
        "芯片", "336.6", "60", "276.6",
    ]
    with pytest.raises(DeError, match="服务入参不符合契约"):
        fg_support.validate_service_arguments(registry[0], {"order_id": "SO1003", "target_quantity": 350})
    auth = SimpleNamespace(check=lambda *args: None)
    rows = {row["service_version"]: row for row in fg_support.service_discovery_rows(auth, channel, "补货")}
    assert rows["v1.1"]["contract_revision"] == "gap-contract-v1"
    assert rows["v1.2"]["contract_revision"] == "gap-contract-v1.2"
    store.save_release(sid, "v1.1", "default", {}, "2026-12-22T00:00:00Z")
    assert {row["service_version"] for row in fg_support.service_discovery_rows(auth, "default", "补货")} == {"v1.1"}
    assert not fg_support.service_discovery_rows(auth, "UNKNOWN_CHANNEL", "补货")
    monkeypatch.setenv("DE_REPLENISHMENT_V12_ASSET", "a" * 32)
    with pytest.raises(ValueError, match="does not match"):
        fg_support.ensure_fg_validation_services()
    assert store.get_service(sid, version) == definition


@pytest.mark.parametrize("order", ["", " ", "SO1002\n", "../SO1002", "SO/1002", "SO%32", "a" * 51, 1002])
def test_malformed_id_fails_at_schema_and_rule_before_query(order, scoped_c2):
    inputs = {"order_id": order, "target_quantity": 350}
    with pytest.raises(DeError) as schema_error:
        fg_support.validate_service_arguments(fg_support.governed_replenishment_definition(ASSET), inputs)
    with pytest.raises(DeError) as rule_error:
        RuleAdapter().evaluate(GOVERNED_RULE_REF, inputs, scoped_c2.ctx)
    assert schema_error.value.code == rule_error.value.code == "INVALID_REQUEST"
    assert scoped_c2.calls == []


@pytest.mark.parametrize(("order", "product", "production", "rows"), [
    ("SO1001", "FG_A100", "330", [["芯片", "336.6", "60", "276.6"], ["电路板", "333.3", "320", "13.3"],
                                 ["外壳", "330", "260", "70"], ["测试套件", "330", "220", "110"]]),
    ("SO1002", "FG_A100", "330", [["芯片", "336.6", "60", "276.6"], ["电路板", "333.3", "320", "13.3"],
                                 ["外壳", "330", "260", "70"], ["测试套件", "330", "220", "110"]]),
    ("SO1003", "FG_B200", "230", [["电路板", "230", "320", "0"], ["外壳", "230", "260", "0"]]),
    ("SO1004", "FG_C300", "330", [["COMP_PANEL_C", "346.5", "80", "266.5"], ["外壳", "330", "260", "70"]]),
    ("authorized-order_50", "FG_C300", "330", [["COMP_PANEL_C", "346.5", "80", "266.5"], ["外壳", "330", "260", "70"]]),
])
def test_authorized_order_joins_only_its_product(order, product, production, rows, scoped_c2):
    inputs = {"order_id": order, "target_quantity": 350}
    fg_support.validate_service_arguments(fg_support.governed_replenishment_definition(ASSET), inputs)
    detail = RuleAdapter().evaluate(GOVERNED_RULE_REF, inputs, scoped_c2.ctx)["detail"]
    assert scoped_c2.calls[0]["subject"] == ref("customer-order", order)
    assert scoped_c2.calls[1]["subject"] == ref("finished-item", product)
    assert detail["finished_item_id"] == product
    assert detail["snapshot_date"] == "2026-04-02"
    assert detail["calculation_inputs"]["production_quantity"] == production
    assert detail["rows"] == rows
    assert len({receipt["call_id"] for receipt in detail["c2_receipts"]}) == 11


@pytest.mark.parametrize(("order", "code"), [("OUT-OF-SCOPE", "AUTHORIZATION_DENIED"), ("EMPTY", "EXECUTION_ERROR")])
def test_denied_or_missing_order_stops_before_reading_other_facts(order, code, scoped_c2):
    with pytest.raises(DeError) as result:
        RuleAdapter().evaluate(GOVERNED_RULE_REF, {"order_id": order, "target_quantity": 350}, scoped_c2.ctx)
    assert result.value.code == code
    assert "provider details" not in result.value.message
    assert len(scoped_c2.calls) == 1


@pytest.mark.parametrize("problem", ["missing-row", "missing-bom", "missing-stock", "invalid-quantity",
                                      "mixed-version", "mixed-plant", "mixed-snapshot", "partial", "wrong-scope",
                                      "unversioned-first-receipt", "mapping-revision-drift"])
def test_facts_fail_closed_even_at_zero_production(problem, scoped_c2):
    facts, meta = scoped_c2.facts, scoped_c2.metadata_override
    selected_bom = ref("bom-line", "FG_C300_1")
    if problem == "missing-row":
        del facts["bom-line.quantity_per"][selected_bom]
    elif problem == "missing-bom":
        del facts["finished-item.bom"][ref("finished-item", "FG_C300")]
    elif problem == "missing-stock":
        del facts["stock-quantity.available_qty"][ref("stock-quantity", "7")]
    elif problem == "invalid-quantity":
        facts["bom-line.quantity_per"][selected_bom] = ["secret-provider-lexical-error"]
    elif problem == "mixed-version":
        facts["bom-line.bom_version"][selected_bom] = ["V2"]
    elif problem == "mixed-plant":
        facts["inventory.inventory_plant_id"][ref("inventory", "7")] = ["PLANT2"]
    elif problem == "mixed-snapshot":
        facts["inventory.last_updated"][ref("inventory", "7")] = ["2026-04-03T08:00:00"]
    elif problem == "partial":
        meta["bom-line.bom_version"] = {"has_more": True}
    elif problem == "wrong-scope":
        meta["bom-line.bom_version"] = {"scope_ref": "scope-b"}
    elif problem == "unversioned-first-receipt":
        meta["orders"] = {"mapping_revision": None}
    elif problem == "mapping-revision-drift":
        meta["bom-line.bom_version"] = {"mapping_revision": 4}
    with pytest.raises(DeError) as result:
        RuleAdapter().evaluate(GOVERNED_RULE_REF, {"order_id": "SO1004", "target_quantity": 10}, scoped_c2.ctx)
    assert result.value.code == "EXECUTION_ERROR"
    assert "secret-provider" not in result.value.message


def test_long_call_id_preserves_distinct_c2_receipts(scoped_c2):
    scoped_c2.ctx["call_id"] = "mcp:" + "x" * 180
    result = RuleAdapter().evaluate(GOVERNED_RULE_REF, {"order_id": "SO1002", "target_quantity": 350}, scoped_c2.ctx)
    ids = [receipt["call_id"] for receipt in result["detail"]["c2_receipts"]]
    assert len(ids) == len(set(ids)) == 11
    assert all(len(call_id) <= 128 and call_id.endswith(f"-replenishment-{i}")
               for i, call_id in enumerate(ids, 1))
    scoped_c2.ctx["call_id"] += "-other-read-group"
    again = RuleAdapter().evaluate(GOVERNED_RULE_REF, {"order_id": "SO1002", "target_quantity": 350}, scoped_c2.ctx)
    assert set(ids).isdisjoint(receipt["call_id"] for receipt in again["detail"]["c2_receipts"])


def test_v12_service_never_uses_fixture_and_retains_governed_evidence(registry, scoped_c2, monkeypatch):
    from app import asset_resolver, d1, resolver

    monkeypatch.setenv("DE_FG_DOWNSTREAM", "integrated")
    monkeypatch.setenv("DE_REPLENISHMENT_V12_ASSET", ASSET)
    fg_support.ensure_fg_validation_services()
    # Keep D1 active; mock only A4/G1 and the C2 transport.
    def context(auth, asset, level):
        assert asset == ASSET and level == "EXECUTION_CONTEXT"
        return ({"asset": {"kind": "B1_MODEL"}, "execution_readiness": "READY",
                 "execution": {"config_ref": CONFIG}}, "1.1.1")

    monkeypatch.setattr(asset_resolver, "configured", lambda: SimpleNamespace(context=context))
    monkeypatch.setattr(resolver, "g1", lambda: SimpleNamespace(decide=lambda *a: {"decision": "ALLOW"}))
    monkeypatch.setattr(d3, "audit", lambda *args: None)
    from app.fg_context import authorization

    auth = authorization.set(SimpleNamespace(headers=scoped_c2.ctx["auth_headers"], principal=PRINCIPAL))
    try:
        with pytest.raises(DeError) as direct:
            d1._c_asset({"target": {"asset_id": ASSET}, "capability_type": "BASIC_RULE",
                         "payload": {"rule_ref": GOVERNED_RULE_REF}}, {})
        assert direct.value.code == "CAPABILITY_UNAVAILABLE"
        result = e.invoke("replenishment-gap", "v1.2", {"order_id": "SO1004", "target_quantity": 350},
                          channel="INTERNAL_APPLICATION", principal=NATIVE)
    finally:
        authorization.reset(auth)
    assert result["status"] == "SUCCESS"
    assert result["data"]["rows"][0] == ["COMP_PANEL_C", "346.5", "80", "266.5"]
    execution_id = result["execution_ids"][0]
    internal = store.get_evidence_by_execution(execution_id)
    assert internal["scope_ref"] == "scope-a"
    assert internal["data_snapshot"] == {"as_of": SNAPSHOT, "source": "GOVERNED_C2"}
    assert len(internal["c2"]) == 11
    projected = fg_support.evidence_response(execution_id, PRINCIPAL)
    assert projected["source_references"][0]["source"] == "GOVERNED_C2"
    assert projected["business_evidence"]["answer"]["rows"] == result["data"]["rows"]
    assert len(projected["business_evidence"]["flow"]) == 4

    scoped_c2.calls.clear()
    monkeypatch.delenv("DE_A4_URL")
    with pytest.raises(DeError) as result:
        RuleAdapter().evaluate(GOVERNED_RULE_REF, {"order_id": "SO1002", "target_quantity": 350}, scoped_c2.ctx)
    assert result.value.code == "CAPABILITY_UNAVAILABLE"
    assert not scoped_c2.calls
