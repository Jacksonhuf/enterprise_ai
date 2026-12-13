"""Exercise explicit ABC composition with real B2/C2 services and offline owner authorities."""

from dataclasses import replace
from datetime import timedelta
from functools import partial
from unittest.mock import Mock

import pytest

from backend.tests.contract.test_t04_c2_verified_facts import setup_facts
from backend.tests.contract.test_t04_metric_contract import EVIDENCE as B2_EVIDENCE, _definition, harness
from backend.tests.fixtures.int02_provider import OfflineScene, no_connection
from backend.tests.unit.test_be10_c2_runtime import APP, EVIDENCE, USER
from backend.tests.unit.test_t04_c2_fact_evidence import scenarios
from cognitive_platform import abc_provider
from cognitive_platform.domains.b_cognition import b2_model as b2
from cognitive_platform.domains.c_resources.c2_fact_ports import (
    ControlledFactReader, DurableFactRecorder, FactPlanAuthority, FactPortProviders, ReviewedFactPlan,
)
from cognitive_platform.domains.c_resources.c2_model import C2Error, Limits
from cognitive_platform.domains.g_governance.access_control import Grant
from cognitive_platform.shared.errors import AuthorizationDenied
from scripts.poc.be11.sample import anchor


@pytest.fixture
def composition(monkeypatch, setup_facts, harness):
    def build(*, generic=False, omit=None, projection_evidence=None):
        state = setup_facts(generic=generic)
        case = state.case
        scene = OfflineScene()
        owner = Mock(spec=FactPlanAuthority)
        reader = Mock(spec=ControlledFactReader)
        recorder = Mock(spec=DurableFactRecorder)
        read_source = Mock()
        snapshot = harness.service.create(
            B2_EVIDENCE, b2.Key(kind="METRIC", object_id=f"reviewed-{'alternate' if generic else 'inventory'}"),
            _definition(case.approved.collections[0].unit),
        )
        selected = b2.MetricSourceSelection(mode="FACTS", binding_id="reviewed-fact-source")
        common = case.approved.collections[0]
        requested = b2.MetricSlice(
            date_role=common.time_role, grain=common.grain, unit=common.unit,
            start=case.request.window.start.date(), end=case.request.window.end.date(),
            arguments=tuple(b2.MetricArgument(name=key, datatype="string", value=value)
                            for key, value in case.request.dimensions),
            observed_at=case.request.window.start,
        )
        approved_source = b2.ReviewedMetricSource(
            reference=anchor(snapshot), selection=selected, review_ref=case.approved.review_ref,
            valid_from=case.approved.valid_from, valid_until=case.approved.valid_until,
            policy=b2.MetricSlicePolicy(
                date_role=requested.date_role, grain=requested.grain, unit=requested.unit,
                start=requested.start, end=requested.end, requires_observation=True,
                inputs=tuple(b2.Input(name=arg.name, datatype=arg.datatype) for arg in requested.arguments),
            ),
            source=b2.MetricFactsSource(collections=tuple(
                b2.MetricFactSet(name=item.name, resource=item.resource, grain=item.grain, keys=item.key_fields,
                                 unit=item.unit, time_role=item.time_role,
                                 dimensions=tuple(shared for _, shared in item.dimension_map))
                for item in case.approved.collections
            )),
        )
        read_source.return_value = approved_source
        binding = ReviewedFactPlan(metric=approved_source.reference, selection=selected,
                                   metric_slice=requested, approval=case.approved)

        def resolve(token, caller, request):
            assert token is EVIDENCE and caller == state.context
            state.sequence.append("review")
            return state.binding if (request.plan_ref, request.plan_revision) == (
                case.request.plan_ref, case.request.plan_revision,
            ) else None

        def grant(principal, request):
            scopes = request.scope
            if request.action == "c2.fact.read":
                scopes = scopes & state.grants[principal] | {item for item in scopes if item.startswith("c2/plan/")}
            return Grant(principal, request.action, request.resource, scopes)

        owner.resolve.side_effect, reader.read.side_effect, recorder.record.side_effect = resolve, state.read, state.record
        ports = FactPortProviders(authority=owner, reader=reader, recorder=recorder)
        if omit in ("authority", "reader", "recorder"):
            ports = replace(ports, **{omit: None})

        upstream = Mock()
        upstream.observe.side_effect = lambda *_: state.observed
        deployment = Mock()
        deployment.resolve.side_effect = lambda *_: state.deployment
        identity = Mock()
        identity.authenticate.side_effect = lambda token: state.context if token is EVIDENCE else None
        policy = Mock()
        policy.grant.side_effect = grant
        connections = Mock(side_effect=AssertionError("composition or adapter opened a fact/metadata connection"))
        monkeypatch.setattr(abc_provider, "MySQLRuntimeRepository", lambda factory: state.repository)
        monkeypatch.setattr(abc_provider, "B2Repository", lambda factory: harness.repository)
        monkeypatch.setattr(abc_provider, "PublicDependencies", lambda **kwargs: upstream)
        monkeypatch.setattr(abc_provider, "C2Service", partial(abc_provider.C2Service, clock=lambda: state.now))
        monkeypatch.setattr(abc_provider, "B2Service", partial(abc_provider.B2Service, clock=lambda: state.now))

        b2_dependencies = abc_provider.B2Dependencies(
            connections, Mock(), metric_source_reader=None if omit == "metric_source" else read_source,
        )
        providers = abc_provider.build_abc_providers(**(scene.ports | dict(
            connections=abc_provider.AbcConnections(*(connections for _ in range(7))),
            b2=None if omit == "b2" else b2_dependencies,
            fact_providers=None if omit == "explicit_opt_in" else ports,
            projection_evidence=projection_evidence,
            identity_provider=identity, policy_provider=policy, deployment_resolver=deployment,
            c2_limits=Limits(2, 3, 65_536, 10, 8),
        )))
        connections.assert_not_called()
        state.binding, state.abc, state.connections = binding, providers, connections
        state.authority, state.reader, state.recorder, state.metric_source = owner, reader, recorder, read_source
        return state
    return build


@pytest.mark.parametrize("generic", [False, True])
def test_composed_c2_reads_reviewed_fact_sets_through_all_three_owners(composition, generic):
    state = composition(generic=generic)
    case = state.case
    run = state.abc.c2_facts
    assert run is not None
    result = run(EVIDENCE, case.request)
    sums = {item.name: sum(int(row.value) for row in item.rows) for item in result.collections}
    assert sums == ({"ledger": 18, "inspection": 20} if generic else {"stock": 100, "reserved": 20, "transit": 60})
    assert state.sequence == ["review", "read", "review", "record", "review"]
    state.reader.read.assert_called_once()
    state.recorder.record.assert_called_once()
    assert state.metric_source.call_count == 3
    assert state.metric_source.call_args.args == (
        EVIDENCE, state.binding.metric, state.binding.selection, state.binding.metric_slice,
    )
    actual = state.reader.read.call_args
    assert actual.args[:4] == (EVIDENCE, state.context, case.request, case.approved)
    assert actual.args[-1] == state.deployment.binding and 0 < actual.kwargs["timeout"] <= actual.kwargs["limits"].timeout
    assert result.evidence_ref == "bundle-recorded"
    assert {item.name for item in result.collections} == {item.name for item in case.approved.collections}
    state.connections.assert_not_called()


def test_projection_maintenance_is_separate_from_verified_fact_reads(composition):
    projection_evidence = Mock()
    state = composition(projection_evidence=projection_evidence)
    assert callable(state.abc.rebuild_projection)
    assert not hasattr(state.abc.a4, "rebuild_projection")
    assert state.abc.c2_facts(EVIDENCE, state.case.request).evidence_ref == "bundle-recorded"
    projection_evidence.assert_not_called()
    state.connections.assert_not_called()


@pytest.mark.parametrize("omit", ["explicit_opt_in", "b2", "metric_source", "authority", "reader", "recorder"])
def test_explicit_abc_fact_path_stays_closed_when_any_provider_is_missing(composition, omit):
    state = composition(omit=omit)
    assert state.abc.c2_facts is None
    with pytest.raises(C2Error, match="^FACT_UNAVAILABLE$"):
        state.abc.c2_query._service.execute_verified_facts(EVIDENCE, state.case.request)
    assert callable(state.abc.c2_query.execute_semantic_query)
    for port in (state.authority.resolve, state.reader.read, state.recorder.record, state.metric_source):
        port.assert_not_called()


def test_legacy_queries_do_not_depend_on_the_fact_adapter():
    scene = OfflineScene()
    providers = scene.build(fact_providers=FactPortProviders())
    assert providers.c2_facts is None
    assert providers.rebuild_projection is None
    scene.check_queries(providers)


@pytest.mark.parametrize(("fault", "error", "reason"), [
    ("authority-missing", AuthorizationDenied, "Authorization denied"),
    ("missing-observation", C2Error, "FACT_UNAVAILABLE"),
    ("missing-coverage", C2Error, "FACT_UNAVAILABLE"),
    ("B2-review-withdrawn", AuthorizationDenied, "Authorization denied"),
    ("B2-exact-revision", AuthorizationDenied, "Authorization denied"),
    ("wrong-review", AuthorizationDenied, "Authorization denied"),
    ("wrong-keys", AuthorizationDenied, "Authorization denied"),
    ("wrong-units", AuthorizationDenied, "Authorization denied"),
    ("wrong-role", AuthorizationDenied, "Authorization denied"),
    ("wrong-dimensions", AuthorizationDenied, "Authorization denied"),
    ("wrong-bounds", AuthorizationDenied, "Authorization denied"),
    ("old-mode", AuthorizationDenied, "Authorization denied"),
    ("resource-version", AuthorizationDenied, "Authorization denied"),
    ("wrong-release", C2Error, "FACT_MISMATCH"),
    ("wrong-mapping-digest", C2Error, "FACT_MISMATCH"),
    ("partial-user", AuthorizationDenied, "Authorization denied"),
    ("partial-app", AuthorizationDenied, "Authorization denied"),
    ("inactive", C2Error, "CONFIG_NOT_ACTIVE"),
])
def test_composition_refuses_missing_or_mismatched_authority_before_read(composition, fault, error, reason):
    state = composition()
    approval = state.binding.approval
    request = state.case.request
    first, *rest = approval.collections
    if fault == "authority-missing":
        state.authority.resolve.side_effect = lambda *_: None
    elif fault == "missing-observation":
        observation = approval.observation.model_copy(update={"proof_ref": ""})
        state.binding = state.binding.model_copy(update={"approval": approval.model_copy(update={"observation": observation})})
    elif fault == "B2-review-withdrawn":
        state.metric_source.return_value = None
    elif fault == "B2-exact-revision":
        state.binding = state.binding.model_copy(update={
            "metric": state.binding.metric.model_copy(update={"revision": 2}),
        })
    elif fault == "old-mode":
        state.binding = state.binding.model_copy(update={
            "selection": state.binding.selection.model_copy(update={"mode": "RESULT"}),
        })
    elif fault == "wrong-bounds":
        request = request.model_copy(update={"window": request.window.model_copy(
            update={"start": request.window.start + timedelta(hours=1)},
        )})
        state.binding = state.binding.model_copy(update={"approval": approval.model_copy(
            update={"request_digest": request.request_digest},
        )})
    elif fault in ("wrong-review", "wrong-release", "wrong-mapping-digest"):
        key, value = {"wrong-review": ("review_ref", "other-review"), "wrong-release": ("mapping_release_ref", "other-release"),
                      "wrong-mapping-digest": ("mapping_digest", "0" * 64)}[fault]
        state.binding = state.binding.model_copy(update={"approval": approval.model_copy(update={key: value})})
    elif fault in ("partial-user", "partial-app"):
        state.grants[USER if fault == "partial-user" else APP] -= first.scopes
    elif fault == "inactive":
        state.repository.slot.current = None
    else:
        changes = {
            "missing-coverage": {"coverage_ref": ""}, "wrong-keys": {"key_fields": ("different-key",)},
            "wrong-units": {"unit": "KG"}, "wrong-role": {"time_role": "other-role"},
            "wrong-dimensions": {"dimension_map": (("other", "other"),)},
            "resource-version": {"resource": first.resource.model_copy(update={"resource_revision": 2})},
        }[fault]
        state.binding = state.binding.model_copy(update={
            "approval": approval.model_copy(update={"collections": (first.model_copy(update=changes), *rest)}),
        })
    with pytest.raises(error, match=f"^{reason}$"):
        state.abc.c2_facts(EVIDENCE, request)
    state.reader.read.assert_not_called()
    state.recorder.record.assert_not_called()


@pytest.mark.parametrize(("fault", "error", "reason"), [
    ("withdrawn-g1", AuthorizationDenied, "Authorization denied"),
    ("release-drift", C2Error, "DEPENDENCY_CHANGED"),
    ("resource-drift", C2Error, "DEPENDENCY_CHANGED"),
    ("deployment-drift", C2Error, "ONTOP_BINDING_CHANGED"),
    ("read-timeout", C2Error, "FACT_TIMEOUT"),
])
def test_composition_never_records_facts_after_read_side_failure(composition, fault, error, reason):
    state = composition()

    def read(*args, **kwargs):
        result = state.read(*args, **kwargs)
        if fault == "read-timeout":
            raise TimeoutError("private read detail")
        if fault == "withdrawn-g1":
            state.grants[APP] -= state.case.approved.collections[0].scopes
        elif fault == "deployment-drift":
            state.deployment = replace(state.deployment, binding=state.deployment.binding.model_copy(
                update={"instance_ref": "replaced-instance"},
            ))
        else:
            deps = state.observed.dependencies
            if fault == "release-drift":
                change = {"mapping_approval_ref": "new-release"}
            else:
                first, *rest = deps.resources
                change = {"resources": (first.model_copy(update={"revision": 2}), *rest)}
            state.observed = replace(state.observed, dependencies=deps.model_copy(update=change))
        return result

    state.reader.read.side_effect = read
    with pytest.raises(error, match=f"^{reason}$"):
        state.abc.c2_facts(EVIDENCE, state.case.request)
    state.reader.read.assert_called_once()
    state.recorder.record.assert_not_called()


@pytest.mark.parametrize(("fault", "error", "reason"), [
    ("recorder-timeout", C2Error, "FACT_EVIDENCE_UNAVAILABLE"),
    ("incomplete-receipts", C2Error, "FACT_EVIDENCE_UNAVAILABLE"),
    ("late-revocation", AuthorizationDenied, "Authorization denied"),
])
def test_composition_withholds_all_facts_when_durable_receipt_cannot_be_used(composition, fault, error, reason):
    state = composition()

    def record(*args):
        if fault == "recorder-timeout":
            raise TimeoutError("private record detail")
        receipt = state.record(*args)
        if fault == "incomplete-receipts":
            return receipt.model_copy(update={"collections": receipt.collections[:-1]})
        state.grants[USER] -= state.case.approved.collections[0].scopes
        return receipt

    state.recorder.record.side_effect = record
    with pytest.raises(error, match=f"^{reason}$"):
        state.abc.c2_facts(EVIDENCE, state.case.request)
    state.reader.read.assert_called_once()
    state.recorder.record.assert_called_once()
