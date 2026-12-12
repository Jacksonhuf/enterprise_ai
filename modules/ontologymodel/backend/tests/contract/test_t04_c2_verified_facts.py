"""Exercise the C2 fact entry point through trusted-port substitutes and real G1 checks."""

from dataclasses import replace
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from backend.tests.unit.test_be10_c2_runtime import APP, CONTEXT, EVIDENCE, USER, Repository
from backend.tests.unit.test_t04_c2_fact_evidence import LIMITS, NOW, make_case, scenarios, sign_page
from cognitive_platform.domains.c_resources import c2_fact_evidence as facts
from cognitive_platform.domains.c_resources.c2_model import Binding, C2Error, ResourceRef, RuntimeStatus, digest
from cognitive_platform.domains.c_resources.c2_obda import compile_config
from cognitive_platform.domains.c_resources.c2_ontop import Deployment, OntopAdapter
from cognitive_platform.domains.c_resources.c2_service import C2Service
from cognitive_platform.domains.g_governance.access_control import AccessControl, Grant
from cognitive_platform.shared.errors import AuthorizationDenied
from scripts.poc.be10.run import specimen


@pytest.fixture
def setup_facts(scenarios):
    def prepare(generic=False, *, limits=LIMITS):
        demo = scenarios["A06"]
        prototype = make_case(demo, generic=generic)
        original = specimen()
        deps = original.dependencies.model_copy(update={
            "mapping_approval_ref": prototype.approved.mapping_release_ref,
            "mapping_digest": prototype.approved.mapping_digest,
            "resources": tuple(ResourceRef(resource_id=item.resource.resource_id, revision=item.resource.resource_revision,
                                           availability_ref=f"ready-{item.name}")
                               for item in prototype.approved.collections),
        })
        observed = replace(original, dependencies=deps)
        config = compile_config(observed, 1)
        binding = Binding(config=config.ref, validation_ref="check-1", instance_ref="instance-1",
                          ontop_version="test-5.5.0", readonly_identity_ref="approved-reader", scope_proof_ref="test-scope")
        deployment = Deployment(binding, "http://127.0.0.1:18730/sparql", config.obda_digest,
                                config.ontology_digest, deps.connection_digest)
        case = make_case(
            demo, generic=generic, config=config.ref,
            context_digest=digest((CONTEXT.source, USER.subject, APP.kind.value, APP.subject)),
            deployment_digest=digest((binding.model_dump(mode="json"), config.obda_digest,
                                      config.ontology_digest, deps.connection_digest)),
        )
        status = RuntimeStatus(ref=config.ref, dependencies=deps, generator=config.generator, status="ACTIVE",
                               obda_digest=config.obda_digest, ontology_digest=config.ontology_digest, binding=binding)
        repository = Repository(config.ref.key)
        repository.slot.current = repository.slot.last = config.ref.revision
        repository.slot.rows = {config.ref.revision: (config, status)}
        all_scopes = frozenset(scope for item in case.approved.collections for scope in item.scopes)
        state = SimpleNamespace(case=case, repository=repository, sequence=[], now=NOW, deployment=deployment,
                                observed=observed, grants={USER: all_scopes, APP: all_scopes}, context=CONTEXT)

        def grant(principal, request):
            scopes = request.scope
            if request.action == "c2.fact.read":
                scopes = scopes & state.grants[principal] | {item for item in scopes if item.startswith("c2/plan/")}
            return Grant(principal, request.action, request.resource, scopes)

        identity = Mock()
        identity.authenticate.side_effect = lambda token: state.context if token is EVIDENCE else None
        policy = Mock()
        policy.grant.side_effect = grant
        upstream = Mock()
        upstream.observe.side_effect = lambda *_: state.observed
        resolver = Mock()
        resolver.resolve.side_effect = lambda *_: state.deployment
        ontop = OntopAdapter(resolver, limits)
        ontop.execute = Mock(side_effect=AssertionError("legacy access must not substitute for approved facts"))

        def resolve(token, context, request):
            assert token is EVIDENCE and context == state.context
            state.sequence.append("review")
            return case.approved if request.request_digest == case.approved.request_digest else None

        def read(token, context, request, approval, chosen, *, timeout, limits):
            assert token is EVIDENCE and context == state.context and approval == case.approved and chosen == binding
            assert 0 < timeout <= limits.timeout
            state.sequence.append("read")
            return case.read

        def record(token, context, event):
            assert token is EVIDENCE and context == state.context
            state.sequence.append("record")
            return facts.FactReceipt(
                event=event, ref="bundle-recorded", collections=tuple(
                    facts.FactSetReceipt(name=item.name, evidence_ref=f"recorded-{item.name}") for item in event.collections
                ),
            )

        ports = Mock(spec=facts.FactPorts)
        ports.resolve.side_effect, ports.read.side_effect, ports.record.side_effect = resolve, read, record
        arguments = dict(dependencies=upstream, ontop=ontop, access=AccessControl(identity, policy), identities=identity,
                         confirmations=None, scopes=None, audit=None, limits=limits, clock=lambda: state.now)
        state.service = C2Service(repository, **arguments, facts=ports)
        state.unwired = C2Service(repository, **arguments)
        state.ports, state.legacy, state.read, state.record = ports, ontop.execute, read, record
        return state
    return prepare


@pytest.mark.parametrize("generic", [False, True])
def test_service_checks_two_different_complete_plans_and_records_each_set(setup_facts, generic):
    state = setup_facts(generic)
    result = state.service.execute_verified_facts(EVIDENCE, state.case.request)
    assert state.sequence == ["review", "read", "review", "record", "review"]
    assert result.evidence_ref == "bundle-recorded"
    expected = {"ledger": 18, "inspection": 20} if generic else {"stock": 100, "reserved": 20, "transit": 60}
    assert {item.name: sum(int(row.value) for row in item.rows) for item in result.collections} == expected
    assert [item.evidence_ref for item in result.collections] == [f"recorded-{name}" for name in expected]
    event = state.ports.record.call_args.args[-1]
    assert (event.request_digest, event.context_digest, event.config, event.observation, event.deployment_digest) == (
        state.case.request.request_digest, state.case.approved.context_digest, state.case.request.config,
        state.case.approved.observation, state.case.read.deployment_digest,
    )
    for proof, plan, read in zip(event.collections, state.case.approved.collections, state.case.read.collections, strict=True):
        assert (proof.scope_ref, proof.coverage_ref, proof.keys_digest, proof.terminal_page_ref, proof.content_digest) == (
            plan.scope_ref, plan.coverage_ref, plan.expected_keys_digest, read.pages[-1].page_ref, plan.expected_content_digest,
        )
    assert "authorized/" not in event.model_dump_json()
    assert "authorized/" not in result.model_dump_json()
    assert all(not hasattr(row, "scope") for item in result.collections for row in item.rows)
    state.legacy.assert_not_called()


@pytest.mark.parametrize(("fault", "error", "reason"), [
    ("unwired", C2Error, "FACT_UNAVAILABLE"),
    ("no-user-grant", AuthorizationDenied, "Authorization denied"),
    ("partial-application", AuthorizationDenied, "Authorization denied"),
    ("invalid-context", AuthorizationDenied, "Authorization denied"),
    ("caller-proof", C2Error, "INVALID_INPUT"),
    ("inactive", C2Error, "CONFIG_NOT_ACTIVE"),
    ("missing-source-proof", AuthorizationDenied, "Authorization denied"),
    ("wrong-resource", C2Error, "FACT_MISMATCH"),
    ("wrong-release", C2Error, "FACT_MISMATCH"),
    ("expired", AuthorizationDenied, "Authorization denied"),
])
def test_service_rejects_before_read_when_authority_is_unavailable(setup_facts, fault, error, reason):
    state = setup_facts()
    case = state.case
    service = state.service
    request = case.request
    if fault == "unwired":
        service = state.unwired
    elif fault == "no-user-grant":
        state.grants[USER] = frozenset()
    elif fault == "partial-application":
        state.grants[APP] -= case.approved.collections[-1].scopes
    elif fault == "invalid-context":
        state.context = None
    elif fault == "caller-proof":
        request = {**request.model_dump(), "authorized": True}
    elif fault == "inactive":
        state.repository.slot.current = None
    elif fault == "missing-source-proof":
        state.ports.resolve.side_effect = lambda *_: None
    elif fault == "wrong-resource":
        item = case.approved.collections[0]
        item = item.model_copy(update={"resource": item.resource.model_copy(update={"resource_revision": 2})})
        case.approved = case.approved.model_copy(update={"collections": (item, *case.approved.collections[1:])})
    elif fault == "wrong-release":
        case.approved = case.approved.model_copy(update={"mapping_release_ref": "other-release"})
    else:
        state.now = case.approved.valid_until
    with pytest.raises(error, match=f"^{reason}$"):
        service.execute_verified_facts(EVIDENCE, request)
    state.ports.read.assert_not_called()
    state.ports.record.assert_not_called()
    state.legacy.assert_not_called()


@pytest.mark.parametrize(("fault", "error", "reason"), [
    ("data-error", C2Error, "FACT_UNAVAILABLE"), ("timeout", C2Error, "FACT_TIMEOUT"),
    ("late", C2Error, "FACT_TIMEOUT"), ("resource-drift", C2Error, "DEPENDENCY_CHANGED"),
    ("config-drift", C2Error, "ONTOP_BINDING_CHANGED"),
    ("revoked", AuthorizationDenied, "Authorization denied"),
    ("third-set-incomplete", C2Error, "FACT_INCOMPLETE"),
    ("other-read-request", C2Error, "FACT_MISMATCH"), ("other-read-context", C2Error, "FACT_MISMATCH"),
    ("other-deployment", C2Error, "FACT_MISMATCH"), ("stale-read", C2Error, "FACT_MISMATCH"),
])
def test_service_discards_entire_read_on_mismatch_drift_or_revocation(setup_facts, fault, error, reason):
    state = setup_facts()

    def faulty(*args, **kwargs):
        read = state.read(*args, **kwargs)
        if fault == "data-error":
            raise OSError("private source information")
        if fault == "timeout":
            raise TimeoutError("private source information")
        if fault == "late":
            state.now += timedelta(seconds=LIMITS.timeout + 1)
        elif fault == "resource-drift":
            deps = state.observed.dependencies
            resource = deps.resources[-1].model_copy(update={"revision": 2})
            state.observed = replace(state.observed, dependencies=deps.model_copy(update={
                "resources": (*deps.resources[:-1], resource),
            }))
        elif fault == "config-drift":
            state.deployment = replace(state.deployment, binding=state.deployment.binding.model_copy(
                update={"instance_ref": "other-instance"},
            ))
        elif fault == "revoked":
            state.grants[APP] -= state.case.approved.collections[0].scopes
        elif fault == "third-set-incomplete":
            last = read.collections[-1]
            first, _ = last.pages
            cut = last.model_copy(update={"pages": (sign_page(first, next_cursor=None),)})
            return read.model_copy(update={"collections": (*read.collections[:-1], cut)})
        elif fault in ("other-read-request", "other-read-context", "other-deployment", "stale-read"):
            return read.model_copy(update={
                "other-read-request": {"request_digest": "0" * 64},
                "other-read-context": {"context_digest": "0" * 64},
                "other-deployment": {"deployment_digest": "0" * 64},
                "stale-read": {"read_at": read.read_at - timedelta(seconds=1)},
            }[fault])
        return read

    state.ports.read.side_effect = faulty
    with pytest.raises(error, match=f"^{reason}$"):
        state.service.execute_verified_facts(EVIDENCE, state.case.request)
    state.ports.read.assert_called_once()
    state.ports.record.assert_not_called()
    state.legacy.assert_not_called()


@pytest.mark.parametrize(("fault", "error", "reason"), [
    ("record-failure", C2Error, "FACT_EVIDENCE_UNAVAILABLE"),
    ("receipt-partial", C2Error, "FACT_EVIDENCE_UNAVAILABLE"),
    ("receipt-duplicate", C2Error, "FACT_EVIDENCE_UNAVAILABLE"),
    ("receipt-replay", C2Error, "FACT_EVIDENCE_UNAVAILABLE"),
    ("post-record-revocation", AuthorizationDenied, "Authorization denied"),
])
def test_service_requires_atomic_receipt_and_final_grants(setup_facts, fault, error, reason):
    state = setup_facts()

    def faulty(*args):
        if fault == "record-failure":
            raise OSError("private evidence-store information")
        receipt = state.record(*args)
        if fault == "receipt-partial":
            return receipt.model_copy(update={"collections": receipt.collections[:-1]})
        if fault == "receipt-duplicate":
            first = receipt.collections[0]
            return receipt.model_copy(update={"collections": (*receipt.collections[:-1], receipt.collections[-1].model_copy(
                update={"evidence_ref": first.evidence_ref},
            ))})
        if fault == "receipt-replay":
            return receipt.model_copy(update={"event": receipt.event.model_copy(update={"request_digest": "0" * 64})})
        state.grants[USER] -= state.case.approved.collections[0].scopes
        return receipt

    state.ports.record.side_effect = faulty
    with pytest.raises(error, match=f"^{reason}$"):
        state.service.execute_verified_facts(EVIDENCE, state.case.request)
    state.ports.record.assert_called_once()
    state.legacy.assert_not_called()
