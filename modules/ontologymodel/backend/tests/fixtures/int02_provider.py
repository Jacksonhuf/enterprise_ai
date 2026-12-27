"""Synthetic persistence, governance and Ontop transport for the real INT-02 factory."""

from contextlib import ExitStack, nullcontext
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from functools import partial
from types import SimpleNamespace
from unittest.mock import Mock, patch

import httpx
from rdflib import Graph, URIRef

from backend.tests.unit.test_a5_mapping import C1Store, Memory
from backend.tests.unit.test_be06_a123_service import MemoryRepository as AssetStore
from backend.tests.unit.test_be07_a6_service import MemoryRepository as LifecycleStore
from backend.tests.unit.test_be10_c2_runtime import Repository as RuntimeStore
from cognitive_platform import abc_provider
from cognitive_platform.domains.a_assets.a123_model import (
    Actor, Asset, AssetKind, Metadata, ProfessionalRef, ProfessionalSnapshot, Responsibility, SubjectRef,
)
from cognitive_platform.domains.a_assets.a4_model import ExactReference
from cognitive_platform.domains.a_assets.a5_model import FormalRevision
from cognitive_platform.domains.a_assets.a6_model import (
    AssetVersion, CompatibilityProof, ConsumerDependency, LifecycleEvent, LifecycleStatus, ProfessionalVersion,
)
from cognitive_platform.domains.a_assets.a6_service import ReviewDecision, ReviewerAuthorization
from cognitive_platform.domains.b_cognition.b1_model import Model, Version, level
from cognitive_platform.domains.b_cognition.b1_worker import extract
from cognitive_platform.domains.c_resources.c2_model import (
    AuditReceipt, Binding, C2Error, Query, QueryRequest, RuntimeStatus, Scope, digest,
)
from cognitive_platform.domains.c_resources.c2_obda import compile_config
from cognitive_platform.domains.c_resources.c2_ontop import Deployment, OntopAdapter
from cognitive_platform.domains.g_governance.access_control import Grant
from cognitive_platform.shared.security_context import CallMode, Principal, PrincipalKind, SecurityContext
from scripts.poc.be10.run import ENDPOINT, KEY, LIMITS, S1, S2, S3, S4, specimen


S5 = "urn:test:order/5"
DEPENDENCY = ConsumerDependency("int02.case", "one-hop", "r1")


def no_connection():
    raise AssertionError("Offline fixture must never open a MySQL connection")


class Security:
    def __init__(self):
        app = Principal(PrincipalKind.APPLICATION, "offline-app")
        self.first, self.second, self.hidden = object(), object(), object()
        self.contexts = {
            evidence: SecurityContext(CallMode.DELEGATED, Principal(PrincipalKind.USER, user), app, "offline")
            for evidence, user in ((self.first, "first"), (self.second, "second"), (self.hidden, "hidden"))
        }
        self.ranges = {"first": ((S1,), (S2, S5)), "second": ((S3,), (S4,))}
        self.denied = set()
        self.asset_ids_allowed = (KEY.asset_id,)

    def authenticate(self, evidence):
        return self.contexts.get(evidence)

    def grant(self, principal, request):
        if (principal.subject, request.action) in self.denied or (
            principal.subject == "hidden" and request.scope != frozenset({"a4/catalog/consumer"})
        ):
            return None
        return Grant(principal, request.action, request.resource, request.scope)

    def asset_ids(self, evidence, view):
        return self.asset_ids_allowed if self.authenticate(evidence) is not None else ()

    def resolve(self, evidence, context, request):
        if self.authenticate(evidence) != context or context.user.subject not in self.ranges:
            return None
        subjects, objects = self.ranges[context.user.subject]
        ref = "offline." + digest((request.model_dump(mode="json"), context.user.subject, subjects, objects))
        return Scope(request, context, ref, datetime.now(UTC) + timedelta(minutes=1), subjects, objects)


class Endpoint:
    def __init__(self, deployment):
        self.deployment = deployment
        self.requests = []
        self.after_query = None
        self.graph = Graph()
        edge = URIRef("urn:test:related")
        for source, target in ((S1, S2), (S1, S5), (S3, S4)):
            self.graph.add((URIRef(source), edge, URIRef(target)))
        for item in (S1, S2, S3, S4, S5):
            self.graph.add((URIRef(item), URIRef("http://www.w3.org/1999/02/22-rdf-syntax-ns#type"),
                            URIRef("urn:test:Order")))

    def resolve(self, config, connection):
        return self.deployment if self.deployment.binding.config == config.ref else None

    def respond(self, request):
        assert request.method == "POST" and str(request.url) == ENDPOINT
        query = request.content.decode()
        self.requests.append(query)
        result = self.graph.query(query).serialize(format="json")
        if self.after_query is not None:
            self.after_query()
        return httpx.Response(200, content=result, headers={"Content-Type": "application/sparql-results+json"})


class OfflineScene:
    def __init__(self, *, live_ontop=None, mysql_port=3306):
        self.live_ontop = live_ontop
        now = datetime.now(UTC)
        sample = specimen()
        original = sample.derivation.snapshot
        anchor = original.candidate.b1
        key = Version(Model(anchor.domain, anchor.model), anchor.version)
        ref = ProfessionalRef(AssetKind.B1_MODEL, key.model.model, key.model.domain)
        version = AssetVersion(KEY.asset_id, 1, ProfessionalVersion(ref, key.version), anchor.digest, 1, "review-1")
        self.version = version
        self.exact = ExactReference(key.version, anchor.digest, 1)
        self.security = Security()
        actor = Actor("offline-operator")
        self.assets = AssetStore()
        self.assets.assets[KEY.asset_id] = Asset(
            KEY.asset_id, ProfessionalSnapshot(ref, "Offline orders", "SEMANTIC_MODEL"), now, now, actor,
            Metadata("Offline orders", "Synthetic orders", ("supply",), ("B1",), ("SEMANTIC_MODEL",), ()),
            Responsibility(SubjectRef("USER", "offline-operator")),
        )
        self.lifecycle = LifecycleStore()
        self.lifecycle.append(LifecycleEvent(1, version, LifecycleStatus.EFFECTIVE, None, actor, now, "fixture",
                                             "1" * 32))
        self.reviews = [{"revision": 1, "outcome": "APPROVED", "created_at": now}]
        self.b1 = Mock()
        self.b1.transaction.side_effect = lambda: nullcontext(self.b1)
        self.b1.model.side_effect = lambda requested: {"key": key.model, "label": "Offline orders"} if requested == key.model else None
        self.b1.version.side_effect = lambda requested, lock=False: {
            "id": 1, "digest": anchor.digest, "validation": tuple(
                level(stage, "PASSED" if stage < 4 else "NOT_APPLICABLE", "offline") for stage in range(1, 5)
            ),
        } if requested == key else None
        self.b1.members.return_value = sample.derivation.members
        self.b1.reviews.return_value = self.reviews
        graph = Graph()
        for _, content, _ in sample.derivation.members:
            graph.parse(data=content, format="turtle", publicID="https://fixture.invalid/model/")
        index = extract(graph, key.version)
        self.b1.browse.return_value = index
        self.b1.search_index.side_effect = lambda _, iri: tuple(
            row for row in index["entities"] if iri is None or row["iri"] == iri
        )

        relations = {rel.resource_id: rel for rel in sample.derivation.relations}
        self.c1 = C1Store(relations)
        self.c1.sources["s"].update(host="127.0.0.1", port=mysql_port, credential_ref=sample.connection.credential_ref)
        self.mapping = Memory()
        self.mapping.append(original, None)
        release = FormalRevision(mapping_id=KEY.mapping_id, revision=1, generation=1, status="PUBLISHED")
        self.mapping.set_formal_revision(release, 0)
        observed = replace(sample, dependencies=sample.dependencies.model_copy(
            update={"mapping_approval_ref": release.approval_ref,
                    "connection_digest": digest(("127.0.0.1", mysql_port, sample.connection.credential_ref))},
        ), connection=replace(sample.connection, port=mysql_port))
        config = compile_config(observed, 1)
        binding = Binding(config=config.ref, validation_ref="offline-validation", instance_ref="offline-instance",
                          ontop_version="5.5.0" if live_ontop else "offline-rdflib",
                          readonly_identity_ref="ecp_be10_ontop_ro" if live_ontop else "offline-reader",
                          scope_proof_ref="offline-scope-proof")
        self.endpoint = Endpoint(Deployment(binding, live_ontop or ENDPOINT, config.obda_digest, config.ontology_digest,
                                            config.dependencies.connection_digest))
        self.runtime = RuntimeStore(KEY)
        self.status = RuntimeStatus(ref=config.ref, dependencies=config.dependencies, generator=config.generator,
                                    obda_digest=config.obda_digest, ontology_digest=config.ontology_digest,
                                    status="ACTIVE", binding=binding, activation_event_ref="offline-activation")
        self.runtime.slot.append(config, self.status)
        self.runtime.slot.select(1)
        self.audit = Mock()
        self.audit.record.side_effect = lambda evidence, event: AuditReceipt(ref="offline-audit", event=event)
        self.ports = dict(
            connections=abc_provider.AbcConnections(*(no_connection,) * 7),
            identity_provider=self.security, policy_provider=self.security, discovery_scope=self.security,
            reviewer_verifier=SimpleNamespace(verify=lambda claim: ReviewerAuthorization(
                claim, ReviewDecision.ALLOW, "review-1",
            )),
            structure_reader=SimpleNamespace(read=lambda evidence, resource: relations.get(resource.resource_id)),
            resource_readiness=SimpleNamespace(resource=lambda evidence, resource: "availability-1"),
            deployment_resolver=self.endpoint, confirmation_authority=SimpleNamespace(verify=lambda *args: None),
            scope_authority=self.security, audit_port=self.audit, c2_limits=LIMITS,
            version_compatibility=SimpleNamespace(check=lambda evidence, dependency, selected: (
                CompatibilityProof(dependency, selected, True) if dependency == DEPENDENCY else None
            )),
        )

    def build(self, **options):
        with ExitStack() as stack:
            for constructor, store in (
                ("AssetRepository", self.assets), ("MySQLProjection", SimpleNamespace(read=lambda ids: {})),
                ("MappingRepository", self.mapping), ("LifecycleRepository", self.lifecycle),
                ("B1Repository", self.b1), ("C1Repository", self.c1), ("MySQLRuntimeRepository", self.runtime),
            ):
                stack.enter_context(patch.object(abc_provider, constructor, return_value=store))
            if self.live_ontop is None:
                transport = httpx.MockTransport(self.endpoint.respond)
                stack.enter_context(patch.object(abc_provider, "OntopAdapter", partial(OntopAdapter, transport=transport)))
            return abc_provider.build_abc_providers(**(self.ports | options))

    def request(self, call_id, *, ref=None, **fields):
        return QueryRequest(config=ref or self.status.ref, call_id=call_id,
                            query=Query(object_item="order", field_item="related", **fields))

    def check_queries(self, providers):
        status = providers.c2_status(self.security.first, KEY)
        assert status.status == "ACTIVE" and status.ref == self.status.ref
        first = self.request("offline-first", ref=status.ref, limit=1)
        second = self.request("offline-second", ref=status.ref, limit=1)
        for evidence, request, source, target, more in (
            (self.security.first, first, S1, S2, True), (self.security.second, second, S3, S4, False),
        ):
            result = providers.c2_query.execute_semantic_query(evidence, request)
            context = self.security.authenticate(evidence)
            assert result.status == "OK" and result.call_id == request.call_id
            assert result.config.ref == status.ref and result.has_more is more
            assert result.scope_ref == self.security.resolve(evidence, context, request).scope_ref
            assert {(row["subject"].type, row["subject"].value, row["value"].type, row["value"].value)
                    for row in result.rows} == {("uri", source, "uri", target)}
            assert f"VALUES ?subject {{ <{source}> }}" in self.endpoint.requests[-1]
            assert "VALUES ?value {" in self.endpoint.requests[-1] and f"<{target}>" in self.endpoint.requests[-1]
        self.security.ranges["second"] = ((S3,), (S2,))
        try:
            empty = providers.c2_query.execute_semantic_query(self.security.second, self.request("offline-empty"))
            assert empty.status == "OK" and empty.rows == () and not empty.has_more
        finally:
            self.security.ranges["second"] = ((S3,), (S4,))
        try:
            providers.c2_query.execute_semantic_query(self.security.second, self.request("offline-denied", subject=S1))
        except C2Error as error:
            assert error.code == "SCOPE_UNENFORCEABLE"
        else:
            raise AssertionError("An out-of-scope subject reached execution")
