"""Synthetic stores and transport tests for the C2 service."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta
import json
from threading import RLock
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest
from rdflib.plugins.sparql.parser import parseQuery

from cognitive_platform.domains.c_resources.c2_model import (
    ActivationConfirmation, AuditReceipt, Binding, C2Error, Limits, Query, QueryRequest, Scope,
)
from cognitive_platform.domains.c_resources.c2_obda import compile_config
from cognitive_platform.domains.c_resources.c2_ontop import Deployment, OntopAdapter
from cognitive_platform.domains.c_resources.c2_service import C2Service
from cognitive_platform.domains.g_governance.access_control import AccessControl, Grant
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import CallMode, Principal, PrincipalKind, SecurityContext
from scripts.poc.be10.run import KEY, S1, S2, S3, specimen


EVIDENCE = object()
USER = Principal(PrincipalKind.USER, "synthetic-user")
APP = Principal(PrincipalKind.APPLICATION, "synthetic-app")
CONTEXT = SecurityContext(CallMode.DELEGATED, USER, APP, "test-provider")
NOW = datetime(2026, 11, 23, tzinfo=UTC)
LIMITS = Limits(0.25, 2, 4096, 10, 5)
XSD = "http://www.w3.org/2001/XMLSchema#"


class Slot:
    def __init__(self):
        self.current = None
        self.last = 0
        self.rows = {}

    def get(self, revision):
        return self.rows.get(revision)

    def append(self, config, status):
        self.last += 1
        assert config.ref.revision == self.last
        self.rows[self.last] = config, status

    def save(self, status):
        revision = status.ref.revision
        self.rows[revision] = self.rows[revision][0], status

    def select(self, revision):
        self.current = revision


class Repository:
    def __init__(self, key=KEY):
        self.key = key
        self.slot = Slot()
        self.lock = RLock()

    @contextmanager
    def transaction(self, key, *, readonly=False):
        with self.lock:
            assert key == self.key
            slot = Slot()
            slot.current, slot.last, slot.rows = self.slot.current, self.slot.last, dict(self.slot.rows)
            yield slot
            if not readonly:
                self.slot = slot


def row(subject, value=None, *, edge=False):
    terms = {"subject": {"type": "uri", "value": subject}}
    if value is not None:
        terms["value"] = {"type": "uri", "value": value} if edge else {
            "type": "literal", "value": value, "datatype": XSD + "boolean",
        }
    return terms


def response(rows, columns=("subject",), *, status=200):
    body = json.dumps({"head": {"vars": columns}, "results": {"bindings": rows}}).encode()

    async def data():
        yield body

    class Stream(httpx.AsyncByteStream):
        def __aiter__(self):
            return data()

    return httpx.Response(status, stream=Stream(), headers={"Content-Type": "application/sparql-results+json"})


@pytest.fixture
def runtime():
    data = SimpleNamespace(obs=specimen(), repository=Repository(), events=[], queries=[], deployments={},
                           rows=(row(S1),), columns=("subject",), denied=set(), now=NOW, faults={})
    reader, identity, policy, confirmations, scopes, audit, deployments = (Mock() for _ in range(7))
    reader.observe.side_effect = lambda evidence, key: data.obs
    identity.authenticate.side_effect = lambda evidence: CONTEXT if evidence is EVIDENCE else None
    policy.grant.side_effect = lambda principal, request: (
        None if principal in data.denied else Grant(principal, request.action, request.resource, request.scope)
    )
    confirmations.verify.side_effect = lambda evidence, ref, expected, proof: (
        ActivationConfirmation(config=ref, expected_current=expected, actor_ref="operator",
                               confirmation_ref=f"confirmation-{ref.revision}") if proof is EVIDENCE else None)
    scopes.resolve.side_effect = lambda evidence, context, request: Scope(
        request, context, "scope-1", NOW + timedelta(minutes=1), (S1, S2, S3), (S2,),
    )
    deployments.resolve.side_effect = lambda config, connection: data.deployments.get(config.ref.revision)

    def record(evidence, event):
        data.events.append(event)
        return AuditReceipt(ref=f"event-{len(data.events)}", event=event)

    audit.record.side_effect = record

    async def transport(request):
        assert request.url.host == "127.0.0.1"
        query = request.content.decode()
        parseQuery(query)
        if request.url.port in data.faults:
            return await data.faults[request.url.port](request)
        if query.startswith("ASK"):
            return httpx.Response(200, json={"boolean": True},
                                  headers={"Content-Type": "application/sparql-results+json"})
        data.queries.append(query)
        return response(data.rows, data.columns)

    service = C2Service(data.repository, dependencies=reader, identities=identity, confirmations=confirmations,
                        scopes=scopes, audit=audit, access=AccessControl(identity, policy), limits=LIMITS,
                        clock=lambda: data.now,
                        ontop=OntopAdapter(deployments, LIMITS, transport=httpx.MockTransport(transport)))
    data.service, data.reader, data.scopes, data.audit = service, reader, scopes, audit
    data.identity, data.confirmations = identity, confirmations

    def prepare(*, validate=True, certified=True):
        status = service.prepare_runtime_config(EVIDENCE, KEY)
        ref = status.ref
        binding = Binding(config=ref, validation_ref=f"validation-{ref.revision}",
                          instance_ref=f"instance-{ref.revision}", ontop_version="test-5.5.0",
                          readonly_identity_ref="fixture-service",
                          scope_proof_ref="scope-fixture" if certified else None)
        data.deployments[ref.revision] = Deployment(binding, f"http://127.0.0.1:{2000 + ref.revision}/sparql",
                                                     status.obda_digest, status.ontology_digest,
                                                     status.dependencies.connection_digest)
        return service.validate_runtime_config(EVIDENCE, ref) if validate else status

    def activate(status, expected=None, *, proof=EVIDENCE):
        return service.activate_runtime_config(EVIDENCE, status.ref, expected_current=expected, confirmation=proof)

    data.prepare, data.activate = prepare, activate
    return data


def query(runtime, status, evidence=EVIDENCE, **fields):
    request = QueryRequest(config=status.ref, call_id="synthetic-call", query=Query(object_item="order", **fields))
    return runtime.service.execute_semantic_query(evidence, request)


def state(runtime, status):
    return runtime.service.get_runtime_status(EVIDENCE, KEY, ref=status.ref)


def test_repeatable_artifacts_across_member_order_and_revision():
    observation = specimen()
    config = compile_config(observation, 1)
    other = compile_config(replace(observation, derivation=replace(
        observation.derivation, members=observation.derivation.members[::-1])), 2)
    assert config.ref.digest == other.ref.digest
    assert config.obda == other.obda and config.ontology == other.ontology
    assert b"_:b0" in config.ontology and b"_:b1" in config.ontology
    assert b"https://b1.invalid/test/order/relative" in config.ontology
    assert "JOIN " + chr(96) + "ecp_be10_facts" in config.obda
    assert "CASE WHEN" in config.obda and "= 'OPEN'" in config.obda
    assert "TEST_CREDENTIAL_REFERENCE" not in config.model_dump_json()
    assert "SELECT" not in repr(config)


def test_validation_needs_explicit_confirmation_and_cas(runtime):
    prepared = runtime.prepare(validate=False)
    with pytest.raises(C2Error, match="CONFIG_NOT_VALIDATED"):
        runtime.activate(prepared)
    with pytest.raises(C2Error, match="CONFIG_NOT_ACTIVE"):
        query(runtime, prepared)
    validated = runtime.service.validate_runtime_config(EVIDENCE, prepared.ref)
    assert validated.status == "VALIDATED"
    with pytest.raises(AuthorizationDenied):
        runtime.activate(validated, proof=True)
    active = runtime.activate(validated)
    assert active.status == "ACTIVE" and active.activation_event_ref == "event-1"
    successor = runtime.prepare()
    with pytest.raises(C2Error, match="ACTIVATION_CONFLICT"):
        runtime.activate(successor)
    assert runtime.activate(successor, active.ref).status == "ACTIVE"
    assert state(runtime, active).status == "SUPERSEDED"


def test_activation_race_one_current(runtime):
    candidates = (runtime.prepare(), runtime.prepare())

    def contender(candidate):
        try:
            return runtime.activate(candidate).status
        except C2Error as exc:
            return exc.code

    with ThreadPoolExecutor(2) as executor:
        assert sorted(executor.map(contender, candidates)) == ["ACTIVATION_CONFLICT", "ACTIVE"]
    assert sum(state(runtime, entry).status == "ACTIVE" for entry in candidates) == 1


async def unavailable(request):
    return httpx.Response(503)


def test_switch_failure_keeps_only_same_dependency_last_good(runtime):
    active = runtime.activate(runtime.prepare())
    candidate = runtime.prepare()
    runtime.faults[2002] = unavailable
    with pytest.raises(C2Error, match="ONTOP_UNAVAILABLE"):
        runtime.activate(candidate, active.ref)
    assert query(runtime, active).rows[0]["subject"].value == S1
    assert state(runtime, candidate).status == "FAILED"
    assert [event.kind for event in runtime.events][-2:] == ["ACTIVATION_FAILED", "LAST_GOOD_RETAINED"]
    assert runtime.events[-1].reference == state(runtime, candidate).transition_event_ref


@pytest.mark.parametrize(("field", "value"), [
    ("mapping_revision", 2), ("lifecycle_revision", 3), ("model_version", "v2"),
    ("source_revision", 5), ("review_ref", "other-review"),
])
def test_drift_invalidates_candidate_and_current(runtime, field, value):
    active = runtime.activate(runtime.prepare())
    pending = runtime.prepare()
    runtime.obs = replace(runtime.obs, dependencies=runtime.obs.dependencies.model_copy(update={field: value}))
    assert state(runtime, active).status == "STALE"
    with pytest.raises(C2Error, match="DEPENDENCY_CHANGED"):
        runtime.activate(pending, active.ref)
    assert state(runtime, pending).status == "STALE"
    assert runtime.repository.slot.current is None
    assert all(event.kind != "LAST_GOOD_RETAINED" for event in runtime.events)


@pytest.mark.parametrize(("failure", "persisted"), [
    ("ASSET_INACTIVE", "INVALIDATED"), ("RESOURCE_INACTIVE", "INVALIDATED"),
    ("MAPPING_UNAVAILABLE", "INVALIDATED"), ("CREDENTIAL_UNAVAILABLE", "ACTIVE"),
])
def test_authority_state_precedes_runtime(runtime, failure, persisted):
    active = runtime.activate(runtime.prepare())
    runtime.reader.observe.side_effect = C2Error(failure)
    with pytest.raises(C2Error, match=failure):
        query(runtime, active)
    assert not runtime.queries
    assert runtime.repository.slot.get(active.ref.revision)[1].status == persisted


def test_invalid_bundle_and_load_fail_without_replacing_current(runtime):
    current = runtime.activate(runtime.prepare())
    bad = runtime.prepare(validate=False)
    runtime.faults[2002] = unavailable
    with pytest.raises(C2Error, match="ONTOP_UNAVAILABLE"):
        runtime.service.validate_runtime_config(EVIDENCE, bad.ref)
    assert state(runtime, bad).status == "FAILED"
    data = runtime.obs.derivation
    runtime.obs = replace(runtime.obs, derivation=replace(data, members=(("bad.ttl", b"?badturtle", "bad"),)))
    with pytest.raises(C2Error, match="OBDA_GENERATION_FAILED"):
        runtime.prepare()
    assert state(runtime, current).status == "ACTIVE"


def test_audit_failure_never_commits_activation_or_reexecutes(runtime):
    candidate = runtime.prepare()
    runtime.audit.record.side_effect = RuntimeError("private")
    with pytest.raises(C2Error, match="AUDIT_UNAVAILABLE"):
        runtime.activate(candidate)
    assert state(runtime, candidate).status == "VALIDATED"
    assert not runtime.queries


def test_mismatched_audit_receipt_cannot_authorize_activation(runtime):
    candidate = runtime.prepare()
    runtime.audit.record.side_effect = lambda evidence, event: AuditReceipt(
        ref="wrong-event", event=event.model_copy(update={"kind": "ACTIVATION_FAILED"}),
    )
    with pytest.raises(C2Error, match="AUDIT_UNAVAILABLE"):
        runtime.activate(candidate)
    assert state(runtime, candidate).status == "VALIDATED"


def test_unbound_instance_cannot_supply_active_proof_or_results(runtime):
    active = runtime.activate(runtime.prepare())
    deployment = runtime.deployments[1]
    runtime.deployments[1] = replace(deployment, binding=deployment.binding.model_copy(
        update={"instance_ref": "different-instance"},
    ))
    with pytest.raises(C2Error, match="ONTOP_BINDING_CHANGED"):
        state(runtime, active)
    with pytest.raises(C2Error, match="ONTOP_BINDING_CHANGED"):
        query(runtime, active)
    assert not runtime.queries


@pytest.mark.parametrize("principal", [USER, APP])
def test_denial_by_either_principal_prevents_ontop(runtime, principal):
    active = runtime.activate(runtime.prepare())
    runtime.denied.add(principal)
    with pytest.raises(AuthorizationDenied):
        query(runtime, active)
    assert not runtime.queries


def test_forged_identity_and_scope_mismatch_fail_before_ontop(runtime):
    active = runtime.activate(runtime.prepare())
    with pytest.raises(AuthorizationDenied):
        query(runtime, active, evidence=CONTEXT)
    original = runtime.scopes.resolve.side_effect
    runtime.scopes.resolve.side_effect = lambda e, c, r: replace(
        original(e, c, r), request=r.model_copy(update={"call_id": "other"}))
    with pytest.raises(C2Error, match="QUERY_DENIED"):
        query(runtime, active)
    assert not runtime.queries


@pytest.mark.parametrize("case", ["expired", "none", "invalid-scope", "outside", "missing-object"])
def test_unsupported_or_unvalidated_row_scopes_fail_closed(runtime, case):
    active = runtime.activate(runtime.prepare())
    fields = {}
    if case == "expired":
        runtime.now += timedelta(hours=1)
    elif case == "none":
        runtime.scopes.resolve.side_effect = lambda *a: None
    elif case in ("invalid-scope", "missing-object"):
        old = runtime.scopes.resolve.side_effect
        if case == "invalid-scope":
            runtime.scopes.resolve.side_effect = lambda *a: replace(old(*a), subjects=("urn:a> }",))
        else:
            runtime.scopes.resolve.side_effect = lambda *a: replace(old(*a), objects=())
            fields["field_item"] = "related"
    elif case == "outside":
        fields["subject"] = "urn:unknown"
    with pytest.raises(C2Error, match="QUERY_DENIED|SCOPE_UNENFORCEABLE"):
        query(runtime, active, **fields)
    assert not runtime.queries


def test_uncertified_candidate_cannot_displace_current(runtime):
    active = runtime.activate(runtime.prepare())
    candidate = runtime.prepare(certified=False)
    with pytest.raises(C2Error, match="SCOPE_UNENFORCEABLE"):
        runtime.activate(candidate, active.ref)
    assert state(runtime, active).status == "ACTIVE"


def test_relationship_query_binds_both_endpoints_and_rejects_entire_wrong_response(runtime):
    active = runtime.activate(runtime.prepare())
    runtime.rows, runtime.columns = (row(S1, S2, edge=True),), ("subject", "value")
    result = query(runtime, active, subject=S1, field_item="related")
    assert result.call_id == "synthetic-call" and result.config.ref == active.ref and result.scope_ref == "scope-1"
    sent = runtime.queries[-1]
    assert f"VALUES ?subject {{ <{S1}> }}" in sent and f"VALUES ?value {{ <{S2}> }}" in sent
    assert "?subject <urn:test:related> ?value" in sent
    runtime.rows = (row(S1, S2, edge=True), row(S1, S3, edge=True))
    with pytest.raises(C2Error, match="SCOPE_RESULT_MISMATCH"):
        query(runtime, active, subject=S1, field_item="related")


def test_revocation_after_query_withholds_response_without_retry(runtime):
    active = runtime.activate(runtime.prepare())
    original = runtime.scopes.resolve.side_effect

    def scope(evidence, context, request):
        runtime.scopes.resolve.side_effect = lambda *args: None
        return original(evidence, context, request)

    runtime.scopes.resolve.side_effect = scope
    with pytest.raises(C2Error, match="QUERY_DENIED"):
        query(runtime, active)
    assert len(runtime.queries) == 1
    assert runtime.events[-1].call_id == "synthetic-call"


def test_result_and_page_limits(runtime):
    active = runtime.activate(runtime.prepare())
    runtime.rows = (row(S1), row(S2), row(S3))
    result = query(runtime, active)
    assert len(result.rows) == 2 and result.has_more and "LIMIT 3" in runtime.queries[-1]
    with pytest.raises(C2Error, match="PAGE_LIMIT"):
        query(runtime, active, offset=11)
    runtime.rows += (row(S1),)
    with pytest.raises(C2Error, match="RESULT_LIMIT"):
        query(runtime, active)
    runtime.rows = (row(S1, "x" * 5000),)
    runtime.columns = ("subject", "value")
    with pytest.raises(C2Error, match="RESULT_BYTES_LIMIT"):
        query(runtime, active, field_item="flag")


def test_bounded_transport_timeout(runtime):
    active = runtime.activate(runtime.prepare())

    async def slow(_):
        await asyncio.sleep(2)
        return response((row(S1),))

    runtime.faults[2001] = slow
    with pytest.raises(C2Error, match="ONTOP_TIMEOUT"):
        query(runtime, active)


def test_count_and_proof_validation(runtime):
    active = runtime.activate(runtime.prepare())
    runtime.columns = ("count",)
    runtime.rows = ({"count": {"type": "literal", "datatype": XSD + "integer", "value": "3"}},)
    assert query(runtime, active, operation="COUNT").rows[0]["count"].value == "3"
    assert "COUNT(DISTINCT ?subject)" in runtime.queries[-1]
    forged = active.ref.model_copy(update={"digest": "9" * 64})
    with pytest.raises(C2Error, match="CONFIG_NOT_FOUND"):
        runtime.service.get_runtime_status(EVIDENCE, KEY, ref=forged)
    proof = state(runtime, active).model_dump_json()
    for private in ("credential_ref", "127.0.0.1", "SELECT", "urn:test:order/1"):
        assert private not in proof
