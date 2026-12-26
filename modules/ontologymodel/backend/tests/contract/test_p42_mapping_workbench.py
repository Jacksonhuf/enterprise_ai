"""P4-2 provider contracts. No runtime, database or real deployment outside the fixtures."""

from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from backend.tests.contract.test_be10_c2_contract import boundary, public_runtime
from backend.tests.contract.test_d01b_publish_enable import rollout
from backend.tests.contract.test_t04_c1_a5_structure import REF, TOKEN, scene
from backend.tests.contract.test_t04_c2_fact_ports import composition, setup_facts
from backend.tests.contract.test_t04_c2_result_evidence import contract
from backend.tests.contract.test_t04_metric_contract import EVIDENCE, harness, rvm, scenarios
from backend.tests.unit.test_a5_mapping import EVIDENCE as AUTHOR
from backend.tests.unit.test_be10_c2_runtime import EVIDENCE as RUNTIME, runtime
from cognitive_platform.domains.a_assets.a5_model import A5Error, FormalRevision, ObjectItem
from cognitive_platform.domains.a_assets.a5_service import C1StructureReader
from cognitive_platform.domains.a_assets.a5_validation import inspect
from cognitive_platform.domains.c_resources.c2_result_ports import ReviewedMeasure
from cognitive_platform.mapping_workbench import MappingWorkbench
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.workbench_rest import mount_workbench


def http(evidence, *, a5=None, c2=None, planner=None):
    app = FastAPI()
    resources = SimpleNamespace(actor=lambda _: ("tenant", "actor"), audit=lambda _: None)
    wb = MappingWorkbench(SimpleNamespace(catalog_ids=lambda _: ()), resources, a5, c2, None, planner, None)
    mount_workbench(app, wb, lambda _: evidence, mappings=True)
    client = TestClient(app)

    def post(path, data, expected=200):
        response = client.post("/api/a5/workbench/" + path, json=data, headers={"Authorization": "Bearer local"})
        assert response.status_code == expected, response.text
        assert response.headers["cache-control"] == "no-store"
        return response.json()
    return post


def test_split_actions_keep_generation_and_replay_without_provisioning_twice(rollout):
    op = rollout
    op.request = op.request.model_copy(update={"action": "PUBLISH"})
    published = op.service.execute(AUTHOR, op.consent, expected=op.request)
    assert published.finished and published.status == "PUBLISHED_NOT_ENABLED" and published.formal.generation == 2
    op.provisioner.load.assert_not_called()
    op.request = op.request.model_copy(update={"action": "ENABLE", "operation_id": "1" * 32,
                                               "expected_generation": 2})
    enabled = op.service.execute(AUTHOR, op.consent, expected=op.request)
    assert enabled.status == "ENABLED" and enabled.formal == published.formal
    assert op.service.execute(AUTHOR, op.consent) == enabled
    assert op.provisioner.load.call_count == 1 and len(op.journal.rows) == 2
    assert not op.journal.read(op.request.operation_id).published


def test_reject_changed_action_or_stale_release_before_claim(rollout):
    op = rollout
    other = op.request.model_copy(update={"action": "ENABLE"})
    with pytest.raises(AuthorizationDenied):
        op.service.execute(AUTHOR, op.consent, expected=other)
    op.request = other
    with pytest.raises(A5Error, match="WRITE_CONFLICT"):
        op.service.execute(AUTHOR, op.consent)
    assert not op.journal.rows


def test_live_selection_scope_compound_key_and_stale_save(scene, monkeypatch):
    catalog, feed, auth, c1, _, a5, candidate = scene
    allowed = {"ledger_id", "entry_id", "amount"}
    reader = C1StructureReader(c1, selection_scope=lambda *_: (frozenset(allowed), "a" * 64))
    monkeypatch.setattr(a5, "_structure", reader)
    post = http(TOKEN, a5=a5)
    form = dict(mapping_id="ledger", candidate=candidate.model_dump(mode="json"),
                selections={REF.resource_id: "a" * 64})
    assert post("check", form)["valid"]
    assert post("save", form)["revision"] == 1
    post("save", form | dict(expected_revision=2), 409)
    post("save", form | dict(expected_revision=1, selections={REF.resource_id: "b" * 64}), 409)
    assert post("read", dict(mapping_id="ledger"))["revision"] == 1
    post("save", form | dict(sql="SELECT 1"), 400)
    allowed.remove("amount")
    post("read", dict(mapping_id="ledger"), 403)
    post("check", form, 403)
    allowed.add("amount")
    feed.indexes = [item for item in feed.indexes if item[0] != "PRIMARY"]
    issues = post("check", form)["issues"]
    assert issues == [dict(item_id="entry", code="UNPROVEN_UNIQUE_KEY")]
    assert post("save", form | dict(expected_revision=1), 422)["error"]["issues"] == issues


def test_read_does_not_require_validation_and_disabled_source_does_not_block_revoke(scene, monkeypatch):
    catalog, _, auth, _, _, a5, candidate = scene
    a5.create(TOKEN, "ledger", candidate)
    a5._repository.releases["ledger"] = FormalRevision(
        mapping_id="ledger", revision=1, generation=1, status="PUBLISHED")
    grant = auth.grant
    monkeypatch.setattr(auth, "grant", lambda p, r: None if r.action == "a5.validate" else grant(p, r))
    post = http(TOKEN, a5=a5)
    assert post("read", dict(mapping_id="ledger"))["formal"]["generation"] == 1
    catalog.source["enabled"] = 0
    post("read", dict(mapping_id="ledger"), 409)
    post("revoke", dict(mapping_id="ledger", expected_generation=2), 409)
    result = post("revoke", dict(mapping_id="ledger", expected_generation=1))
    assert result["formal"]["status"] == "REVOKED" and result["formal"]["generation"] == 2


def test_optional_self_relation_requires_real_direction_and_matching_cardinality(scene):
    _, _, _, c1, _, a5, candidate = scene
    row = C1StructureReader(c1, selection_scope=lambda *args: (
        frozenset({"ledger_id", "entry_id", "parent_id"}), "f" * 64)).read(TOKEN, REF)
    row = replace(row, columns=row.columns + (("parent_id", "integer"),), nullable=frozenset({"parent_id"}),
                  foreign=(("parent", row.database, row.table, (("ledger_id", "ledger_id"), ("parent_id", "entry_id"))),))
    obj = candidate.items[0]
    edge = ObjectItem(item_id="parent", iri="urn:ledger:parent", subject=obj.item_id, object=obj.item_id,
                      via=REF.resource_id, subject_columns=obj.keys, object_columns=("ledger_id", "parent_id"))
    terms = [dict(iri=obj.iri, kinds=["CLASS"]), dict(iri=edge.iri, kinds=["OBJECT_PROPERTY"],
                                                     domains=[obj.iri], ranges=[obj.iri], functional=True)]

    def errors(relation, shape=row):
        doc = candidate.model_copy(update=dict(items=(obj, relation)))
        return {d.code for d in inspect(doc, terms, {REF.resource_id: shape})}

    assert not errors(edge)
    assert "UNPROVEN_FOREIGN_KEY" in errors(edge, replace(row, foreign=()))
    reverse = edge.model_copy(update=dict(subject_columns=edge.object_columns, object_columns=obj.keys))
    assert "CARDINALITY_NOT_PROVEN" in errors(reverse)
    assert "UNPROVEN_UNIQUE_KEY" in errors(edge, replace(row, nullable=frozenset({"ledger_id"})))


@pytest.mark.parametrize("name", ["rvm", "demand"])
def test_bound_result_has_exact_evidence_and_no_detail_fallback(contract, harness, name, monkeypatch):
    request = contract.case(name)
    bridge = ReviewedMeasure(harness.service, contract.ports)
    monkeypatch.setattr(contract.service, "_reviewed_results", bridge)
    post = http(EVIDENCE, c2=contract.service)
    body = request.model_dump(mode="json")
    result = post("result", body)
    assert result == dict(evidence_ref="evidence-1", value="80.00" if name == "rvm" else "160")
    post("result", body | dict(contribution_ref="spoof"), 400)
    post("result", body | dict(binding_id="unknown"), 503)
    assert contract.sequence.count("read") == 1
    contract.details.assert_not_called()
    contract.recompute.assert_not_called()


@pytest.mark.parametrize("field", ["review_ref", "contribution_ref", "valid_until"])
def test_result_rejects_evidence_not_covered_by_b2(contract, harness, monkeypatch, field):
    request = contract.case()
    approved = contract.approved[request.request_digest]
    changed = approved.valid_until.replace(year=approved.valid_until.year + 1) if field == "valid_until" else "other"
    contract.ports.resolve.side_effect = lambda *_: approved.model_copy(update={field: changed})
    monkeypatch.setattr(contract.service, "_reviewed_results", ReviewedMeasure(harness.service, contract.ports))
    http(EVIDENCE, c2=contract.service)("result", request.model_dump(mode="json"), 503)
    contract.ports.read.assert_not_called()


def test_binding_checks_a5_revision_and_resource_before_returning_measure(contract, harness):
    request = contract.case()
    ref = next(iter(contract.sources.values())).source.resource
    a5 = Mock()
    a5.get_effective_revision.return_value.revision = ref.mapping_revision
    row = a5.get.return_value.candidate
    row.kind = "RELATIONAL"
    row.resources = [SimpleNamespace(source_id=ref.source_id, source_revision=ref.source_revision,
                                     resource_id=ref.resource_id, revision=ref.resource_revision)]
    post = http(EVIDENCE, a5=a5, planner=harness.service)
    data = dict(metric=request.metric.model_dump(mode="json"),
                selection=dict(mode="RESULT", binding_id=request.binding_id),
                requested_slice=request.requested_slice.model_dump(mode="json"))
    assert post("bindings/check", data)["source"]["resource"]["mapping_id"] == ref.mapping_id
    row.resources[0].revision += 1
    post("bindings/check", data, 409)
    a5.get_effective_revision.return_value.revision += 1
    post("bindings/check", data, 409)


@pytest.mark.parametrize("generic", [False, True])
def test_fact_collections_keep_their_keys_and_evidence(composition, generic):
    state = composition(generic=generic)
    post = http(RUNTIME, c2=state.abc.c2_facts.__self__)
    body = state.case.request.model_dump(mode="json")
    result = post("facts", body)
    assert result["evidence_ref"] == "bundle-recorded"
    assert {c["name"] for c in result["collections"]} == {c.name for c in state.case.approved.collections}
    assert all("scope" not in row for c in result["collections"] for row in c["rows"])
    post("facts", body | dict(sql="SELECT 1"), 400)
    state.reader.read.assert_called_once()
