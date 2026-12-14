"""Exercise the real B2/C2 services with in-memory authorities and a bounded read double."""

from dataclasses import replace
from datetime import date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from backend.tests.contract.test_t04_metric_contract import EVIDENCE, _definition, harness, rvm, scenarios
from backend.tests.unit.test_be10_c2_runtime import LIMITS, Repository
from cognitive_platform.domains.b_cognition import b2_model as b2
from cognitive_platform.domains.b_cognition.b2_service import B2Service
from cognitive_platform.domains.c_resources import c2_model as c2
from cognitive_platform.domains.c_resources.c2_obda import compile_config
from cognitive_platform.domains.c_resources.c2_ontop import Deployment, OntopAdapter
from cognitive_platform.domains.c_resources.c2_service import C2Service
from cognitive_platform.domains.g_governance.access_control import AccessControl, Grant
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import CallMode, Principal, PrincipalKind, SecurityContext
from scripts.poc.be10.run import specimen
from scripts.poc.be11.sample import anchor


@pytest.fixture
def contract(harness, rvm, scenarios, monkeypatch):
    user = Principal(PrincipalKind.USER, "fixture-user")
    app = Principal(PrincipalKind.APPLICATION, "fixture-app")
    context = SecurityContext(CallMode.DELEGATED, user, app, "fixture-host")
    state = SimpleNamespace(
        context=context, now=harness.now, grants={}, denied=set(), approved={}, sources={}, reads={},
        receipts={}, sequence=[],
        user=user, app=app,
    )
    identity = Mock()
    identity.authenticate.side_effect = lambda token: state.context if token is EVIDENCE else None
    policy = Mock()

    def grant(principal, request):
        allowed = request.scope
        if request.action == "c2.result.read":
            allowed = (request.scope & state.grants.get(principal, frozenset())) | {
                item for item in request.scope if item.startswith("b2/")
            }
            allowed -= state.denied
        return Grant(principal, request.action, request.resource, allowed) if allowed else None

    policy.grant.side_effect = grant
    harness.reader.side_effect = lambda _, reference, selection, requested: state.sources.get((reference, selection))
    access = AccessControl(identity, policy)
    planner = B2Service(harness.repository, access=access, metric_source_reader=harness.reader,
                        clock=lambda: harness.now)

    def resolve(token, caller, request):
        state.sequence.append("review")
        assert caller == state.context
        plan = planner.plan_metric_acquisition(
            token, request.metric, b2.MetricSourceSelection(mode="RESULT", binding_id=request.binding_id),
            request.requested_slice,
        )
        approved = state.approved.get(request.request_digest)
        if (approved is not None and plan.source.resource == approved.target.resource
                and plan.source.contribution_proof_ref == approved.contribution_ref
                and plan.review_ref == approved.review_ref and plan.valid_until == approved.valid_until):
            return approved
        return None

    def read(token, caller, request, target, binding, *, timeout):
        state.sequence.append("read")
        assert token is EVIDENCE and caller == state.context
        assert 0 < timeout <= LIMITS.timeout
        assert binding == state.binding and target == state.approved[request.request_digest].target
        return state.reads[request.request_digest]

    def record(token, caller, event):
        state.sequence.append("record")
        assert token is EVIDENCE and caller == state.context
        prior = state.receipts.get(event.call_id)
        if prior is None:
            receipt = c2.ResultEvidenceReceipt(ref=f"evidence-{len(state.receipts) + 1}", event=event)
            state.receipts[event.call_id] = receipt
            return receipt
        return prior  # C2 must reject a receipt for a different request or read.

    ports = Mock(spec=c2.ReviewedResultPorts)
    ports.resolve.side_effect, ports.read.side_effect, ports.record.side_effect = resolve, read, record
    deployment = Mock()
    deployment.resolve.side_effect = lambda config, connection: state.deployment
    dependencies = Mock()
    dependencies.observe.side_effect = lambda token, key: state.observation
    ontop = OntopAdapter(deployment, LIMITS)
    monkeypatch.setattr(ontop, "execute", Mock(side_effect=AssertionError("unexpected legacy query")))
    service_args = dict(dependencies=dependencies, identities=identity, access=access,
                        limits=LIMITS, clock=lambda: state.now, ontop=ontop, confirmations=None,
                        scopes=None, audit=None)
    details = Mock(side_effect=AssertionError("unexpected detail read"))
    recompute = Mock(side_effect=AssertionError("unexpected metric computation"))
    state.ports, state.details, state.recompute = ports, details, recompute
    # Attach tripwires to the injected test adapter. They are not part of the production Port.
    ports.read_details, ports.recompute = details, recompute
    state.legacy = ontop.execute

    def prepare(revision):
        original = specimen()
        release = f"a5.release.{original.dependencies.key.mapping_id}.{revision}"
        state.observation = replace(original, dependencies=original.dependencies.model_copy(
            update={"mapping_approval_ref": release},
        ))
        config = compile_config(state.observation, revision)
        binding = c2.Binding(config=config.ref, validation_ref=f"validation-{revision}",
                             instance_ref=f"instance-{revision}", ontop_version="test-5.5.0",
                             readonly_identity_ref="fixture-reader", scope_proof_ref="fixture-deployment-scope")
        state.binding = binding
        state.deployment = Deployment(binding, "http://127.0.0.1:18730/sparql", config.obda_digest,
                                      config.ontology_digest, config.dependencies.connection_digest)
        repository = Repository(config.ref.key)
        repository.slot.last = repository.slot.current = revision
        repository.slot.rows[revision] = (config, c2.RuntimeStatus(
            ref=config.ref, dependencies=config.dependencies, generator=config.generator,
            obda_digest=config.obda_digest, ontology_digest=config.ontology_digest, status="ACTIVE", binding=binding,
        ))
        state.configuration, state.repository = config, repository
        state.service = C2Service(repository, **service_args, reviewed_results=ports)
        state.unwired = C2Service(repository, **service_args)

    def case(name="rvm", *, config_revision=None, call_id="fixture-call"):
        if config_revision is not None or not hasattr(state, "configuration"):
            prepare(config_revision or 1)
        config = state.configuration
        deps = config.dependencies
        if name == "rvm":
            source = scenarios["A05-RVM"]["direct_result"]
            reviewed, requested = rvm.reviewed, rvm.requested
            result_key, value = source["key"], source["value"]
            scopes = frozenset(f"plant/{plant}" for plant in source["contributing_plants"])
        else:
            sample = scenarios["A06"]
            scope = sample["scope"]
            observed = datetime.fromisoformat(scope["observed_at"])
            key = b2.Key(kind="METRIC", object_id="DEMO-T04-PUBLISHED-DEMAND")
            snapshot = harness.service.create(EVIDENCE, key, _definition(scope["unit"]))
            args = (
                b2.MetricArgument(name="plant", datatype="string", value=scope["plant"]),
                b2.MetricArgument(name="material", datatype="string", value=scope["item"]),
            )
            requested = b2.MetricSlice(
                date_role="inventory-observation", grain="daily-plant-material", unit=scope["unit"],
                start=observed.date(), end=observed.date() + timedelta(days=1), arguments=args, observed_at=observed,
            )
            selection = b2.MetricSourceSelection(mode="RESULT", binding_id="approved-demand-window")
            reviewed = b2.ReviewedMetricSource(
                reference=anchor(snapshot), selection=selection, review_ref="approved-demand-review",
                policy=b2.MetricSlicePolicy(
                    date_role=requested.date_role, grain=requested.grain, unit=requested.unit,
                    start=requested.start, end=requested.end, requires_observation=True,
                    inputs=tuple(b2.Input(name=arg.name, datatype=arg.datatype) for arg in args),
                ),
                valid_from=harness.now - timedelta(days=1), valid_until=harness.now + timedelta(days=1),
                source=b2.MetricResultSource(resource=rvm.reviewed.source.resource, result_slice=requested,
                                             contribution_proof_ref="approved-demand-lineage"),
            )
            result_key, value = sample["demand"]["key"], str(sample["demand"]["quantity"])
            scopes = frozenset({f"plant/{scope['plant']}/material/{scope['item']}"})
        resource = b2.MetricResourceRef(
            source_id=deps.source_id, source_revision=deps.source_revision, resource_id=deps.resources[0].resource_id,
            resource_revision=deps.resources[0].revision, mapping_id=deps.key.mapping_id,
            mapping_revision=deps.mapping_revision,
        )
        reviewed = reviewed.model_copy(update={"source": reviewed.source.model_copy(update={"resource": resource})})
        state.sources[reviewed.reference, reviewed.selection] = reviewed
        request = c2.ReviewedResultRequest(config=config.ref, call_id=call_id, metric=reviewed.reference,
                                           binding_id=reviewed.selection.binding_id, requested_slice=requested)
        target = c2.MaterializedResultTarget(
            resource=resource, mapping_release_ref=deps.mapping_approval_ref, mapping_digest=deps.mapping_digest,
            result_key=result_key, batch_ref=f"fixture-batch-{name}",
        )
        context_digest = c2.digest((context.source, user.subject, app.kind.value, app.subject))
        approved = c2.ReviewedResultApproval(
            target=target, request_digest=request.request_digest, context_digest=context_digest,
            review_ref=reviewed.review_ref,
            contribution_ref=reviewed.source.contribution_proof_ref, contribution_scopes=scopes,
            value_digest=c2.digest(value), valid_from=reviewed.valid_from, valid_until=reviewed.valid_until,
        )
        # Fixed custody metadata for the actual read double, selected by the reviewed request.
        result = c2.MaterializedResultRead(
            request_digest=request.request_digest, context_digest=context_digest,
            deployment_digest=c2.digest((state.binding.model_dump(mode="json"), state.deployment.obda_digest,
                                         state.deployment.ontology_digest, state.deployment.connection_digest)),
            contribution_ref=approved.contribution_ref, read_ref=f"fixture-read-{name}",
            observed_at=state.now, complete=True,
            rows=(c2.MaterializedResultRow(target=target, metric=reviewed.reference,
                                          slice_digest=request.slice_digest, value=value),),
        )
        for principal in (user, app):
            state.grants[principal] = state.grants.get(principal, frozenset()) | scopes
        state.approved[request.request_digest], state.reads[request.request_digest] = approved, result
        return request

    state.case, state.resolve, state.read, state.record = case, resolve, read, record
    return state


@pytest.mark.parametrize(("name", "revision", "expected"), [("rvm", 1, "80.00"), ("demand", 2, "160")])
def test_reviewed_result_through_b2_and_c2(contract, harness, name, revision, expected):
    request = contract.case(name, config_revision=revision)
    result = contract.service.execute_reviewed_result(EVIDENCE, request)
    assert result.model_dump() == {"value": expected, "evidence_ref": "evidence-1"}
    assert contract.sequence == ["review", "read", "review", "record", "review"]
    event = contract.receipts[request.call_id].event
    read = contract.reads[request.request_digest]
    assert (event.request_digest, event.context_digest, event.config, event.deployment_digest) == (
        request.request_digest, read.context_digest, request.config, read.deployment_digest,
    )
    assert (event.contribution_ref, event.read_ref, event.value_digest) == (
        read.contribution_ref, read.read_ref, c2.digest(expected),
    )
    assert event.contribution_ref != event.read_ref and result.evidence_ref != event.contribution_ref
    contract.ports.read.assert_called_once()
    contract.ports.record.assert_called_once()
    assert harness.reader.call_count == 3
    for fallback in (contract.details, contract.recompute, contract.legacy):
        fallback.assert_not_called()


def test_argument_order_does_not_change_request(contract):
    request = contract.case("demand")
    unordered = request.model_copy(update={
        "requested_slice": request.requested_slice.model_copy(update={
            "arguments": tuple(reversed(request.requested_slice.arguments)),
        }),
    })
    result = contract.service.execute_reviewed_result(EVIDENCE, unordered)
    assert result.value == "160"
    assert contract.receipts[request.call_id].event.request_digest == request.request_digest


@pytest.mark.parametrize(("change", "error", "reason"), [
    ("metric", AuthorizationDenied, "Authorization denied"),
    ("unit", c2.C2Error, "RESULT_UNAVAILABLE"), ("grain", c2.C2Error, "RESULT_UNAVAILABLE"),
    ("role", c2.C2Error, "RESULT_UNAVAILABLE"), ("period", c2.C2Error, "INVALID_INPUT"),
    ("binding", c2.C2Error, "RESULT_UNAVAILABLE"), ("expression", c2.C2Error, "INVALID_INPUT"),
    ("proof", c2.C2Error, "INVALID_INPUT"),
])
def test_changed_input_has_no_read_without_review(contract, change, error, reason):
    request = contract.case("demand")
    data = request.model_dump()
    if change == "metric":
        data["metric"]["object_id"] = "not-approved"
    elif change == "binding":
        data["binding_id"] = "not-approved"
    elif change == "expression":
        data["query"] = {"operation": "raw"}
    elif change == "proof":
        data["approved"] = True
    else:
        field, wrong = {
            "unit": ("unit", "%"), "grain": ("grain", "monthly-plant"), "role": ("date_role", "planned-date"),
            "period": ("start", date(2026, 4, 2)),
        }[change]
        data["requested_slice"][field] = wrong
    with pytest.raises(error, match=f"^{reason}$"):
        contract.service.execute_reviewed_result(EVIDENCE, data)
    contract.ports.read.assert_not_called()
    contract.ports.record.assert_not_called()


@pytest.mark.parametrize("who", ["user", "app"])
def test_full_contributors_require_both_grants(contract, who):
    request = contract.case()
    key = request.request_digest
    approval = contract.approved[key]
    latter = "plant/B"
    contract.approved[key] = approval.model_copy(update={"contribution_scopes": approval.contribution_scopes | {latter}})
    # The visible result is still labelled A. Only the other principal has both grants.
    grantee = contract.app if who == "user" else contract.user
    contract.grants[grantee] |= {latter}
    with pytest.raises(AuthorizationDenied):
        contract.service.execute_reviewed_result(EVIDENCE, request)
    contract.ports.read.assert_not_called()
    contract.ports.record.assert_not_called()


def test_reviewed_but_unauthorized_new_metric_is_denied(contract):
    request = contract.case("demand")
    contract.denied.add(f"{request.metric.key().scope()}/version/{request.metric.revision}")
    with pytest.raises(AuthorizationDenied, match="^Authorization denied$"):
        contract.service.execute_reviewed_result(EVIDENCE, request)
    contract.ports.read.assert_not_called()
    contract.ports.record.assert_not_called()


def test_reviewed_result_requires_delegated_identity(contract):
    request = contract.case()
    contract.context = SecurityContext(CallMode.DIRECT, contract.user, source="fixture-host")
    with pytest.raises(AuthorizationDenied, match="^Authorization denied$"):
        contract.service.execute_reviewed_result(EVIDENCE, request)
    contract.ports.resolve.assert_not_called()


@pytest.mark.parametrize(("fault", "reason"), [
    ("unwired", "RESULT_UNAVAILABLE"), ("expired", "RESULT_DENIED"), ("unverified", "RESULT_UNAVAILABLE"),
    ("proof-reference", "RESULT_UNAVAILABLE"), ("wrong-approval-request", "RESULT_DENIED"),
    ("wrong-approval-context", "RESULT_DENIED"),
    ("wrong-release", "RESULT_MISMATCH"), ("wrong-mapping", "RESULT_MISMATCH"),
    ("wrong-resource", "RESULT_MISMATCH"), ("source-changed", "DEPENDENCY_CHANGED"),
    ("wrong-config", "CONFIG_NOT_FOUND"), ("inactive", "CONFIG_NOT_ACTIVE"),
])
def test_missing_authority_or_stale_config_prevents_read(contract, fault, reason):
    request = contract.case()
    key = request.request_digest
    approved = contract.approved[key]
    service = contract.service
    if fault == "unwired":
        service = contract.unwired
    elif fault == "expired":
        contract.now = datetime(2026, 12, 10, tzinfo=contract.now.tzinfo)
    elif fault == "unverified":
        contract.ports.resolve.side_effect = lambda *_: "unverified-reference"
    elif fault == "proof-reference":
        contract.approved[key] = approved.model_copy(update={"contribution_ref": "old-proof"})
    elif fault == "wrong-approval-request":
        contract.approved[key] = approved.model_copy(update={"request_digest": "0" * 64})
    elif fault == "wrong-approval-context":
        contract.approved[key] = approved.model_copy(update={"context_digest": "0" * 64})
    elif fault in {"wrong-release", "wrong-mapping", "wrong-resource"}:
        patch = {"wrong-release": {"mapping_release_ref": "obsolete-release"},
                 "wrong-mapping": {"mapping_digest": "0" * 64},
                 "wrong-resource": {"resource": approved.target.resource.model_copy(update={"resource_revision": 2})}}
        contract.approved[key] = approved.model_copy(update={"target": approved.target.model_copy(update=patch[fault])})
        if fault == "wrong-resource":
            # Exercise C2's dependency check, with the stale B2 plan and approval in agreement.
            selection = b2.MetricSourceSelection(mode="RESULT", binding_id=request.binding_id)
            binding = contract.sources[request.metric, selection]
            source = binding.source.model_copy(update=patch[fault])
            contract.sources[request.metric, selection] = binding.model_copy(update={"source": source})
    elif fault == "source-changed":
        observed = contract.observation
        contract.observation = replace(observed, dependencies=observed.dependencies.model_copy(
            update={"source_revision": 2},
        ))
    elif fault == "wrong-config":
        request = request.model_copy(update={"config": request.config.model_copy(update={"digest": "0" * 64})})
    else:
        contract.repository.slot.current = None
    with pytest.raises(c2.C2Error, match=f"^{reason}$"):
        service.execute_reviewed_result(EVIDENCE, request)
    contract.ports.read.assert_not_called()
    contract.ports.record.assert_not_called()


@pytest.mark.parametrize("change", ["batch", "key", "slice", "metric", "value", "deployment", "contribution",
                                    "caller", "request", "empty", "multiple", "partial", "stale-read"])
def test_readback_must_match_actual_approval_and_call(contract, change):
    request = contract.case()
    reading = contract.reads[request.request_digest]
    row, = reading.rows
    if change in {"batch", "key", "slice", "metric", "value"}:
        patch = {
            "batch": {"target": row.target.model_copy(update={"batch_ref": "another-batch"})},
            "key": {"target": row.target.model_copy(update={"result_key": "another-key"})},
            "slice": {"slice_digest": "0" * 64},
            "metric": {"metric": row.metric.model_copy(update={"revision": row.metric.revision + 1})},
            "value": {"value": "81.00"},
        }[change]
        changes = {"rows": (row.model_copy(update=patch),)}
    else:
        changes = {
            "deployment": {"deployment_digest": "0" * 64}, "contribution": {"contribution_ref": "another-proof"},
            "caller": {"context_digest": "0" * 64}, "request": {"request_digest": "0" * 64},
            "empty": {"rows": ()}, "multiple": {"rows": (row, row)}, "partial": {"complete": False},
            "stale-read": {"observed_at": reading.observed_at - timedelta(seconds=1)},
        }[change]
    contract.reads[request.request_digest] = reading.model_copy(update=changes)
    with pytest.raises(c2.C2Error, match="^RESULT_MISMATCH$"):
        contract.service.execute_reviewed_result(EVIDENCE, request)
    contract.ports.record.assert_not_called()


@pytest.mark.parametrize(("fault", "error", "reason"), [
    ("revoked", AuthorizationDenied, "Authorization denied"),
    ("identity", AuthorizationDenied, "Authorization denied"),
    ("refused-proof", c2.C2Error, "RESULT_UNAVAILABLE"),
    ("drift", c2.C2Error, "DEPENDENCY_CHANGED"),
    ("deployment-drift", c2.C2Error, "ONTOP_BINDING_CHANGED"),
    ("read-error", c2.C2Error, "RESULT_UNAVAILABLE"),
    ("timeout", c2.C2Error, "RESULT_TIMEOUT"),
    ("late-read", c2.C2Error, "RESULT_TIMEOUT"),
])
def test_read_faults_or_mid_read_changes_fail_closed(contract, fault, error, reason):
    request = contract.case()

    def read_then_change(*args, **kwargs):
        reading = contract.read(*args, **kwargs)
        if fault == "revoked":
            contract.grants[contract.user] = frozenset()
        elif fault == "identity":
            contract.context = replace(contract.context, client=Principal(PrincipalKind.AGENT, "changed"))
        elif fault == "refused-proof":
            contract.approved.clear()
        elif fault == "drift":
            observed = contract.observation
            contract.observation = replace(observed, dependencies=observed.dependencies.model_copy(
                update={"mapping_approval_ref": "republished-generation"},
            ))
        elif fault == "deployment-drift":
            contract.deployment = replace(contract.deployment, binding=contract.binding.model_copy(
                update={"instance_ref": "another-instance"},
            ))
        elif fault == "read-error":
            raise OSError("private storage detail")
        elif fault == "timeout":
            raise TimeoutError("private endpoint detail")
        else:
            contract.now += timedelta(seconds=2)
        return reading

    contract.ports.read.side_effect = read_then_change
    with pytest.raises(error, match=f"^{reason}$"):
        contract.service.execute_reviewed_result(EVIDENCE, request)
    contract.ports.record.assert_not_called()
    for fallback in (contract.details, contract.recompute, contract.legacy):
        fallback.assert_not_called()


@pytest.mark.parametrize("fault", ["write-error", "wrong-receipt", "expiry-during-record", "revocation-during-record"])
def test_receipt_and_final_check_gate_disclosure(contract, fault):
    request = contract.case()

    def record_then_change(*args):
        if fault == "write-error":
            raise OSError("private audit detail")
        receipt = contract.record(*args)
        if fault == "wrong-receipt":
            return receipt.model_copy(update={"event": receipt.event.model_copy(update={"call_id": "old-call"})})
        if fault == "expiry-during-record":
            contract.now = contract.approved[request.request_digest].valid_until
        else:
            contract.grants[contract.app] = frozenset()
        return receipt

    contract.ports.record.side_effect = record_then_change
    error, reason = {
        "write-error": (c2.C2Error, "RESULT_EVIDENCE_UNAVAILABLE"),
        "wrong-receipt": (c2.C2Error, "RESULT_EVIDENCE_UNAVAILABLE"),
        "expiry-during-record": (c2.C2Error, "RESULT_DENIED"),
        "revocation-during-record": (AuthorizationDenied, "Authorization denied"),
    }[fault]
    with pytest.raises(error, match=f"^{reason}$"):
        contract.service.execute_reviewed_result(EVIDENCE, request)
    contract.ports.read.assert_called_once()
    contract.ports.record.assert_called_once()


def test_same_call_id_does_not_reuse_a_different_request_receipt(contract):
    first = contract.case()
    assert contract.service.execute_reviewed_result(EVIDENCE, first).value == "80.00"
    second = contract.case("demand", call_id=first.call_id)
    assert first.config == second.config and first.request_digest != second.request_digest
    with pytest.raises(c2.C2Error, match="^RESULT_EVIDENCE_UNAVAILABLE$"):
        contract.service.execute_reviewed_result(EVIDENCE, second)
    assert contract.receipts[first.call_id].event.request_digest == first.request_digest
    assert contract.ports.read.call_count == contract.ports.record.call_count == 2
