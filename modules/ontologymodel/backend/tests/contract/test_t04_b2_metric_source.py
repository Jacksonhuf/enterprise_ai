"""B2 trusted composition contract. No production approvals or evidence are issued here."""

from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from backend.tests.contract.test_t04_metric_contract import MemoryRepository
from cognitive_platform.domains.b_cognition import b2_model as b
from cognitive_platform.domains.b_cognition.b2_service import B2Service, MetricSourceReader
from cognitive_platform.domains.g_governance.access_control import AccessControl
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import CallMode, SecurityContext
from scripts.initialization.supply_chain import local_02_metrics as local
from scripts.initialization.supply_chain.local_02_dev import DevelopmentAuthority


@pytest.fixture(params=["RESULT", "FACTS"])
def supply(request):
    clock = datetime.now(UTC)
    auth = DevelopmentAuthority("isolated", clock + timedelta(days=1), lambda: False)
    key = b.Key(kind="METRIC", object_id="library-visits")
    auth.allow("b2.read", "b2.definition", key.scope(), key.scope() + "/version/1", "b2/domain/library")
    definition = b.Metric(name="Visit count", domain="library", definition="Readers entering by branch",
                          population="readers", time_basis="entry", unit="visits", conditions="open", formula="count")
    ref = local.reference(key.object_id, definition)
    auth.allow("b2.source.read", "b2.definition", key.scope() + "/version/1",
               f"{key.scope()}/version/1/{ref.digest}/{request.param}/approved")
    metric = b.EffectiveMetric(reference=ref, asset_id="asset", lifecycle_revision=4,
                               review_revision=2, review_ref="definition-proof")
    window = dict(date_role="entered", grain="branch", unit="visits", start=date(2026, 1, 1), end=date(2026, 2, 1))
    requested = b.MetricSlice(**window, observed_at=datetime(2026, 1, 5, tzinfo=UTC), arguments=(
        b.MetricArgument(name="branch", value="East", datatype="string"),))
    policy = b.MetricSlicePolicy(**window, inputs=(b.Input(name="branch", datatype="string"),))
    selection = b.MetricSourceSelection(mode=request.param, binding_id="approved")
    resource = b.MetricResourceRef(source_id="accounting", source_revision=2, resource_id="access",
                                   resource_revision=3, mapping_id="map", mapping_revision=4)
    if request.param == "RESULT":
        source = b.MetricResultSource(resource=resource, result_slice=requested, contribution_proof_ref="scope")
        proof = dict(contributions="scope")
    else:
        source = b.MetricFactsSource(collections=tuple(
            b.MetricFactSet(name=name, resource=resource, grain="ticket", keys=("ticket",),
                            dimensions=("branch",), unit="visits", time_role="entered")
            for name in ("arrivals", "corrections")))
        proof = dict(collections=(("arrivals", "a"), ("corrections", "b")), observation="one")
    reviewed = b.ReviewedMetricSource(reference=ref, selection=selection, policy=policy, source=source,
                                     review_ref="approval", valid_from=clock - timedelta(hours=1),
                                     valid_until=clock + timedelta(hours=1))
    binding = b.MetricSourceBinding(metric=metric, reviewed=reviewed, generations=(("map", 5),))
    coverage = b.MetricCoverage(binding_digest=b.fingerprint(binding), releases=((resource, 5),), user=auth.user.subject,
                                client=auth.app.subject, client_kind="application", requested=requested,
                                valid_until=clock + timedelta(minutes=5), **proof)
    reader = MetricSourceReader(identities=auth, policy=auth, store=Mock(return_value=binding),
                                effective=Mock(return_value=metric), approved_digest=Mock(return_value=b.fingerprint(binding)),
                                coverage=Mock(return_value=coverage))
    repo = MemoryRepository()
    repo.append(b.Snapshot(key, 1, ref.digest, definition))
    service = B2Service(repo, access=AccessControl(auth, auth), metric_source_reader=reader, clock=lambda: clock)
    return SimpleNamespace(auth=auth, query=requested, reader=reader, binding=binding, proof=coverage, repo=repo,
                           plan=lambda: service.plan_metric_acquisition(auth.evidence, ref, selection, requested))


def test_generic_selection_and_earliest_expiry(supply):
    plan = supply.plan()
    assert plan.valid_until == supply.proof.valid_until and plan.source == supply.binding.reviewed.source
    assert plan.requested_slice == supply.query and not plan.dependencies
    assert b.MetricSourceBinding.model_validate_json(supply.binding.model_dump_json()) == supply.binding


@pytest.mark.parametrize("case", [
    "user", "client", "direct", "revoked", "approval", "receipt_only", "inactive", "a6", "version", "store",
    "no_coverage", "partial", "other_actor", "expired", "slice", "binding", "release", "foreign_resource",
    "changed_definition", "changed_review", "failure", "unknown", "no_review", "wrong_client_kind",
    "changed_live_generation", "changed_live_resource",
])
def test_no_partial_or_unverified_plan(supply, case):
    r, auth, binding = supply.reader, supply.auth, supply.binding
    if case in ("user", "client"):
        auth.policy[auth.user if case == "user" else auth.app].pop(("b2.source.read", "b2.definition"))
    elif case == "direct":
        auth._context = SecurityContext(CallMode.DIRECT, auth.user, source="test")
    elif case == "revoked":
        r.coverage.side_effect = lambda *args: (setattr(auth, "revoked", lambda: True), supply.proof)[1]
    elif case == "approval":
        r.approved_digest.return_value = None
    elif case == "receipt_only":
        r.approved_digest.return_value = binding.reviewed.review_ref
    elif case == "inactive":
        r.effective.return_value = None
    elif case == "a6":
        r.effective.return_value = binding.metric.model_copy(update={"lifecycle_revision": 5})
    elif case == "version":
        other = binding.metric.reference.model_copy(update={"revision": 7})
        r.effective.return_value = binding.metric.model_copy(update={"reference": other})
    elif case == "store":
        r.store.return_value = None
    elif case == "no_coverage":
        r.coverage = None
    elif case == "no_review":
        r.approved_digest = None
    elif case == "partial":
        r.coverage.return_value = supply.proof.model_copy(update={
            "contributions": None, "collections": supply.proof.collections[:1]})
    elif case == "other_actor":
        r.coverage.return_value = supply.proof.model_copy(update={"user": "other"})
    elif case == "wrong_client_kind":
        r.coverage.return_value = supply.proof.model_copy(update={"client_kind": "agent"})
    elif case == "expired":
        r.coverage.return_value = supply.proof.model_copy(update={"valid_until": datetime(2000, 1, 1, tzinfo=UTC)})
    elif case == "slice":
        wrong = supply.query.model_copy(update={"date_role": "settled"})
        r.coverage.return_value = supply.proof.model_copy(update={"requested": wrong})
    elif case == "binding":
        r.coverage.return_value = supply.proof.model_copy(update={"binding_digest": "0" * 64})
    elif case == "release":
        r.store.return_value = binding.model_copy(update={"generations": (("map", 6),)})
    elif case in ("changed_live_generation", "changed_live_resource"):
        resource, generation = supply.proof.releases[0]
        if case == "changed_live_generation":
            generation += 1
        else:
            resource = resource.model_copy(update={"resource_revision": 99})
        r.coverage.return_value = supply.proof.model_copy(update={"releases": ((resource, generation),)})
    elif case == "foreign_resource":
        source = binding.reviewed.source
        if type(source) is b.MetricResultSource:
            changed = source.model_copy(update={"resource": source.resource.model_copy(update={"resource_id": "other"})})
        else:
            first, second = source.collections
            changed = source.model_copy(update={"collections": (
                first.model_copy(update={"resource": first.resource.model_copy(update={"resource_id": "other"})}), second)})
        r.store.return_value = binding.model_copy(update={"reviewed": binding.reviewed.model_copy(update={"source": changed})})
    elif case == "changed_definition":
        ref = binding.metric.reference
        row = supply.repo.get(ref.key())
        supply.repo.append(b.Snapshot(row.key, 1, row.digest, row.definition.model_copy(update={"unit": "other"})))
    elif case == "changed_review":
        r.approved_digest.side_effect = [b.fingerprint(binding), None]
    elif case == "failure":
        r.coverage.side_effect = RuntimeError("hidden transport error")
    elif case == "unknown":
        r.store.return_value = True
    with pytest.raises((b.B2Error, AuthorizationDenied)) as failure:
        supply.plan()
    assert "hidden" not in str(failure.value)


def test_observation_required_for_multiple_collections(supply):
    source = supply.binding.reviewed.source
    if type(source) is b.MetricFactsSource:
        supply.reader.coverage.return_value = supply.proof.model_copy(update={"observation": None})
    else:
        supply.reader.coverage.return_value = supply.proof.model_copy(update={"contributions": "unrelated"})
    with pytest.raises(b.B2Error, match="REFERENCE_UNAVAILABLE"):
        supply.plan()


def test_current_scenario_shape_with_isolated_owner_proofs(supply):
    """Only the definitions, logical selection and slices are real. Resource IDs are fixtures."""
    from cognitive_platform.domains.b_cognition.b1_model import Limits, Member, package
    from cognitive_platform.domains.b_cognition.b1_rdf import inspect_version
    from scripts.initialization.supply_chain.initialize import MEMBER, ROOT

    _, data, values = local.inputs()
    auth = supply.auth
    result = supply.binding.reviewed.selection.mode == "RESULT"
    name = "otd" if result else "projected-availability"
    definition = values[name]
    ref = local.reference(name, definition)
    choice, requested, demand = local.proposal(ref, data)
    root = ref.key().scope() + "/version/1"
    auth.allow("b2.read", "b2.definition", ref.key().scope(), root, "b2/domain/" + definition.domain)
    auth.allow("b2.source.read", "b2.definition", root, f"{root}/{ref.digest}/{choice.mode}/{choice.binding_id}")
    supply.repo.append(b.Snapshot(ref.key(), 1, ref.digest, definition))
    policy = b.MetricSlicePolicy(date_role=requested.date_role, grain=requested.grain, unit=requested.unit,
                                 start=requested.start, end=requested.end, requires_observation=not result,
                                 inputs=tuple(b.Input(name=i.name, datatype=i.datatype) for i in requested.arguments),
                                 period_field=definition.expression.period.field if result else None)
    fixture = b.MetricResourceRef(source_id="fixture", source_revision=1, resource_id="balances",
                                  resource_revision=1, mapping_id="map", mapping_revision=1)
    if result:
        source = b.MetricResultSource(resource=fixture, result_slice=requested, contribution_proof_ref="scope")
    else:
        source = b.MetricFactsSource(collections=tuple(
            b.MetricFactSet(name=k, resource=fixture.model_copy(update={"resource_id": "shipments"}) if k == "inbound"
                            else fixture, grain="line" if k == "inbound" else "balance", keys=("line" if k == "inbound"
                            else "balance",), dimensions=("item", "plant"), unit="EA",
                            time_role="arrival" if k == "inbound" else "observation") for k in demand["collections"]))
    selected = supply.binding.reviewed.model_copy(update=dict(reference=ref, policy=policy, selection=choice, source=source))
    metric = supply.binding.metric.model_copy(update={"reference": ref})
    binding = supply.binding.model_copy(update=dict(metric=metric, reviewed=selected))
    reader = supply.reader
    reader.store.return_value = binding
    reader.effective.return_value = metric
    reader.approved_digest.return_value = b.fingerprint(binding)
    reader.coverage.return_value = supply.proof.model_copy(update=dict(
        requested=requested, binding_digest=b.fingerprint(binding),
        releases=((fixture, 5),) if result else ((fixture, 5), (source.collections[-1].resource, 5)),
        collections=() if result else tuple((k, "fixture-" + k) for k in demand["collections"])))
    member = Member(MEMBER, (ROOT / "package/ontology" / MEMBER).read_bytes())
    packed, checksum, stage = package((member,), Limits())
    assert checksum == local.ap.DIGEST
    _, parsed = inspect_version(local.ap.VERSION, packed, stage, Limits())
    b1 = Mock()
    b1.read_search_index.return_value = parsed["entities"]
    index = local.B1Search(b1)
    service = B2Service(supply.repo, access=AccessControl(auth, auth), semantic=index, metric_source_reader=reader)
    plan = service.plan_metric_acquisition(auth.evidence, ref, choice, requested)
    assert plan.snapshot.definition == definition and plan.source == source
    assert not plan.dependencies
    if not result:
        assert len(plan.source.collections) == 3 and plan.source.requires_common_observation
