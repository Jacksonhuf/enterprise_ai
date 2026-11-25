"""Repeatable, database-free A/B/C business integration over the original seed projection."""

from contextlib import closing
from datetime import timedelta
from decimal import Decimal
import json
from unittest.mock import Mock

import pytest

from backend.tests.fixtures.abc_val import NOW, Scenario, bootstrap_facts
from cognitive_platform.be08_evidence import MySQLEvidenceStore
from cognitive_platform.be08_integration import IntegrationError, RuntimeEvidence
from cognitive_platform.domains.a_assets.a4_model import ContextLevel
from cognitive_platform.domains.c_resources.c2_model import C2Error, digest
from cognitive_platform.shared.errors import AuthorizationDenied
from scripts.poc.abc_val.scenario import ASSET, MAPPING_ID, TTL_DIGEST, iri, publish_request


# Independent acceptance tuples from ABC-VAL-01 §2.3. Never passed to the endpoint.
CHAINS = (
    ("CUST_VIP_01", "SO1001", "FG_A100"),
    ("CUST_KEY_01", "SO1002", "FG_A100"),
    ("CUST_STD_01", "SO1003", "FG_B200"),
    ("CUST_STD_02", "SO1004", "FG_C300"),
)


@pytest.fixture
def scenario():
    with closing(bootstrap_facts()) as facts:
        yield Scenario(facts)


@pytest.fixture
def active(scenario):
    publication = scenario.publish(scenario.first_draft, 0)
    assert publication.status == "ENABLED", publication
    return publication.candidate


def project(result):
    return tuple((row["subject"].value, row["value"].value) for row in result.rows)


def consume(scenario):
    return scenario.be08.execute(scenario.vip, scenario.runtime_key.asset_id, MAPPING_ID)


def test_business_chain_through_public_services_and_evidence(scenario, active):
    asset_id = scenario.runtime_key.asset_id
    assert scenario.assets.find_by_professional_ref(scenario.operator, ASSET) == asset_id
    asset = scenario.assets.get_asset(scenario.operator, asset_id)
    assert asset.metadata.name == "ABC-VAL supply chain"
    assert asset.responsibility.owner.subject == "abc-val-steward"
    assert scenario.lifecycle.get_lifecycle(scenario.operator, asset_id) == scenario.event
    assert scenario.package["members"][0][2] == TTL_DIGEST
    deps = active.dependencies
    assert (deps.key.asset_id, deps.model_digest, deps.lifecycle_revision, deps.mapping_revision) == (
        asset_id, scenario.package["digest"], scenario.event.revision, 1,
    )
    assert {row.resource_id for row in deps.resources} == {ref.resource_id for ref in scenario.resources.values()}
    assert deps.mapping_approval_ref == scenario.a5.get_effective_revision(scenario.operator, MAPPING_ID).approval_ref
    assert scenario.audit.rows[active.activation_event_ref].config == active.ref
    assert len(scenario.audit.rows[active.activation_event_ref].call_id) == 32
    expected_places = tuple((iri("customer", customer), iri("customer-order", order))
                            for customer, order, _ in CHAINS)
    expected_orders = tuple((iri("customer-order", order), iri("finished-item", item)) for _, order, item in CHAINS)
    places = scenario.query(scenario.operator, active.ref, "customer", "places")
    orders = scenario.query(scenario.operator, active.ref, "customer-order", "orders")
    assert tuple(sorted(project(places))) == tuple(sorted(expected_places))
    assert project(orders) == expected_orders
    for index, evidence in enumerate((scenario.vip, scenario.key_user)):
        assert project(scenario.query(evidence, active.ref, "customer", "places")) == (expected_places[index],)
        assert project(scenario.query(evidence, active.ref, "customer-order", "orders")) == (expected_orders[index],)
        response = scenario.query(evidence, active.ref, "customer-order", "customer-order.quantity")
        assert Decimal(response.rows[0]["value"].value) == (180, 200)[index]
        for item in ("requested_date", "committed_date"):
            response = scenario.query(evidence, active.ref, "customer-order", f"customer-order.{item}")
            assert response.rows[0]["value"].value == ("2026-04-10", "2026-04-12")[index]
    for root in ("customer", "customer-order", "finished-item"):
        assert scenario.query(scenario.operator, active.ref, root, operation="COUNT").rows[0]["count"].value == "4"
    assert scenario.query(scenario.vip, active.ref, "customer-order").rows[0]["subject"].value == iri(
        "customer-order", "SO1001",
    )

    snapshot = scenario.approve_count()
    before = len(scenario.endpoint.selects)
    result = consume(scenario)
    assert result.counts == (1,) and result.snapshot == snapshot
    assert len(scenario.endpoint.selects) == before + 1
    request = scenario.security.requests[-1]
    assert request.call_id == result.evidence_id and request.config == active.ref
    assert "SO1001" in scenario.endpoint.selects[-1] and "SO1002" not in scenario.endpoint.selects[-1]
    receipt = scenario.reader.read(scenario.vip, result.evidence_id, snapshot)
    assert receipt.status == "SUCCEEDED" and receipt.result_digest == digest(result.counts)
    scope = scenario.security.resolve(scenario.vip, scenario.security.authenticate(scenario.vip), request)
    assert receipt.dependencies["data_scope_ref"] == scope.scope_ref
    assert receipt.dependencies["configuration"]["digest"] == active.ref.digest
    with pytest.raises(AuthorizationDenied):
        scenario.reader.read(scenario.key_user, result.evidence_id, snapshot)

    scenario.context.evidence_id = result.evidence_id
    summary = scenario.a4.get_context(scenario.vip, asset_id)
    standard = scenario.a4.get_context(scenario.vip, asset_id, level=ContextLevel.STANDARD)
    assert summary["asset"]["asset_id"] == asset_id
    assert standard["professional"]["package_digest"] == deps.model_digest
    assert standard["associations"]["visibility"] == "UNAVAILABLE"
    execution = scenario.a4.get_context(scenario.vip, asset_id, level=ContextLevel.EXECUTION_CONTEXT)["execution"]
    assert execution["status"] == "COMPATIBLE" and execution["references"]["evidence_id"] == result.evidence_id
    assert scenario.a4.get_context(scenario.key_user, asset_id, level=ContextLevel.EXECUTION_CONTEXT)[
        "execution"
    ]["references"]["evidence_id"] is None
    assert scenario.a4.discover(scenario.vip)["items"][0]["asset_id"] == asset_id


def test_draft_and_validation_do_not_activate_then_publish_displaces_old_config(scenario, active):
    draft = scenario.a5.revise(scenario.operator, MAPPING_ID, scenario.candidate, expected_revision=1)
    assert scenario.a5.validate(scenario.operator, MAPPING_ID, draft.candidate) == ()
    assert scenario.a5.get_effective_revision(scenario.operator, MAPPING_ID).revision == 1
    pending = scenario.c2.prepare_runtime_config(scenario.operator, scenario.runtime_key)
    scenario.endpoint.load(scenario.operator, pending.ref)
    validated = scenario.c2.validate_runtime_config(scenario.operator, pending.ref)
    assert validated.status == "VALIDATED"
    assert scenario.c2.get_runtime_pointer(scenario.operator, scenario.runtime_key).current == active.ref
    with pytest.raises(AuthorizationDenied):
        scenario.c2.activate_runtime_config(scenario.operator, validated.ref, expected_current=active.ref,
                                             confirmation=object())
    assert scenario.query(scenario.vip, active.ref, "customer-order").config.ref == active.ref
    updated = scenario.publish(draft, 1)
    assert updated.status == "ENABLED" and updated.candidate.dependencies.mapping_revision == 2
    with pytest.raises(C2Error, match="^CONFIG_NOT_ACTIVE$"):
        scenario.query(scenario.vip, active.ref, "customer-order")


def test_shared_finished_item_cannot_expand_order_scope(scenario, active):
    expected = ((iri("customer-order", "SO1001"), iri("finished-item", "FG_A100")),)
    assert project(scenario.query(scenario.vip, active.ref, "customer-order", "orders")) == expected
    before = len(scenario.endpoint.selects)
    with pytest.raises(C2Error, match="^SCOPE_UNENFORCEABLE$"):
        scenario.query(scenario.vip, active.ref, "customer-order", "orders",
                       subject=iri("customer-order", "SO1002"))
    assert len(scenario.endpoint.selects) == before
    scenario.security.target_override = (iri("finished-item", "FG_B200"),)
    assert not scenario.query(scenario.vip, active.ref, "customer-order", "orders").rows
    assert "FG_B200" in scenario.endpoint.selects[-1] and "VALUES ?value" in scenario.endpoint.selects[-1]


@pytest.mark.parametrize("principal", ["vip", "abc-val-test-app"])
def test_both_identities_required(scenario, active, principal):
    scenario.security.denied.add((principal, "c2.query"))
    with pytest.raises(AuthorizationDenied):
        scenario.query(scenario.vip, active.ref, "customer-order")
    assert not scenario.endpoint.selects


def test_scope_revoked_during_query_withholds_result_and_evidence_digest(scenario, active):
    snapshot = scenario.approve_count()
    scenario.endpoint.after_select = lambda: scenario.security.denied.add(("scope", "vip"))
    with pytest.raises(IntegrationError, match="^AUTHORIZATION_DENIED$") as failure:
        consume(scenario)
    receipt = scenario.reader.read(scenario.vip, failure.value.call_id, snapshot)
    assert receipt.status == "DENIED" and receipt.result_digest is None
    assert len(scenario.endpoint.selects) == 1


@pytest.mark.parametrize("fault", ["scope-receipt", "call-receipt", "evidence-storage"])
def test_be08_failure_is_not_success_and_query_is_not_replayed(scenario, active, fault, monkeypatch):
    snapshot = scenario.approve_count()
    if fault == "scope-receipt":
        scenario.authorizer.wrong_scope_ref = True
        code = "EXECUTION_MISMATCH"
    elif fault == "call-receipt":
        execute = scenario.c2.execute_semantic_query

        def wrong_call(evidence, request):
            return execute(evidence, request).model_copy(update={"call_id": "wrong-call"})

        monkeypatch.setattr(scenario.c2, "execute_semantic_query", wrong_call)
        code = "EXECUTION_MISMATCH"
    else:
        scenario.store.fail = True
        code = "EVIDENCE_UNAVAILABLE"
    with pytest.raises(IntegrationError, match=f"^{code}$") as failure:
        consume(scenario)
    assert len(scenario.endpoint.selects) == 1
    if fault != "evidence-storage":
        receipt = scenario.reader.read(scenario.vip, failure.value.call_id, snapshot)
        assert receipt.status == "FAILED" and receipt.result_digest is None
    else:
        assert scenario.store.lookup(failure.value.call_id) is None


def test_publish_validation_failure_and_replay_only_read(scenario, active):
    draft = scenario.a5.revise(scenario.operator, MAPPING_ID, scenario.candidate, expected_revision=1)
    request = publish_request(scenario.c2, scenario.operator, scenario.runtime_key, draft, 1, NOW + timedelta(hours=1))
    with pytest.raises(AuthorizationDenied):
        scenario.publisher.execute(scenario.operator, object())
    scenario.endpoint.fail_probe = True
    click = scenario.intents.register_click(scenario.operator, request)
    first = scenario.publisher.execute(scenario.operator, click)
    assert first.status == "PUBLISHED_NOT_ENABLED"
    assert first.formal.revision == 2 and first.candidate.status == "FAILED"
    assert first.failure_code == "ONTOP_UNAVAILABLE"
    assert scenario.publisher.execute(scenario.operator, click) == first
    assert scenario.c2.get_runtime_pointer(scenario.operator, scenario.runtime_key).last_revision == 2
    with pytest.raises(C2Error, match="^CONFIG_NOT_ACTIVE$"):
        scenario.query(scenario.vip, active.ref, "customer-order")


def test_formal_revoke_invalidates_same_business_runtime(scenario, active):
    scenario.approve_count()
    scenario.a5.revoke(scenario.operator, MAPPING_ID, expected_generation=1)
    with pytest.raises(C2Error, match="^MAPPING_UNAVAILABLE$"):
        scenario.query(scenario.vip, active.ref, "customer-order")
    with pytest.raises(IntegrationError, match="^MAPPING_REVOKED$"):
        consume(scenario)
    assert scenario.c2.get_runtime_pointer(scenario.operator, scenario.runtime_key).current is None
    assert not scenario.endpoint.selects


def test_same_dependency_failed_candidate_preserves_the_working_business_runtime(scenario, active):
    pending = scenario.c2.prepare_runtime_config(scenario.operator, scenario.runtime_key)
    scenario.endpoint.load(scenario.operator, pending.ref)
    scenario.endpoint.fail_probe = True
    with pytest.raises(C2Error, match="^ONTOP_UNAVAILABLE$"):
        scenario.c2.validate_runtime_config(scenario.operator, pending.ref)
    assert scenario.c2.get_runtime_pointer(scenario.operator, scenario.runtime_key).current == active.ref
    assert project(scenario.query(scenario.vip, active.ref, "customer-order", "orders")) == (
        (iri("customer-order", "SO1001"), iri("finished-item", "FG_A100")),
    )


def test_mysql_evidence_store_append_and_readback_contract(scenario, active):
    snapshot = scenario.approve_count()
    record = RuntimeEvidence("c" * 32, NOW, NOW, "SUCCEEDED", None, snapshot, "compat", "auth", "d" * 64, "scope")
    connection, cursor, reader = Mock(), Mock(), Mock()
    connection.cursor.return_value = cursor
    reader.cursor.return_value = cursor
    connect = Mock(side_effect=[connection, reader])
    store = MySQLEvidenceStore(connect)
    assert store.append(record) == record.call_id
    connection.commit.assert_called_once()
    _, params = cursor.execute.call_args.args
    assert json.loads(params[5])["data_scope_ref"] == "scope"
    cursor.fetchone.return_value = params
    assert store.lookup(record.call_id).dependencies["asset_id"] == scenario.runtime_key.asset_id
    assert connect.call_count == 2
