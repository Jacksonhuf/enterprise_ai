"""ABC-VAL-only assembly. SQLite/RDFLib stand in for the Ontop transport."""

from contextlib import closing
from dataclasses import asdict, replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256
import re
import sqlite3
from urllib.parse import quote
from uuid import uuid4

import httpx
from rdflib import Graph, Literal

from backend.tests.contract.test_d01b_publish_enable import Journal
from backend.tests.unit.test_a5_mapping import C1Store, Memory
from backend.tests.unit.test_b1_semantics import _MemoryStore
from backend.tests.unit.test_be06_a123_service import MemoryRepository as AssetStore
from backend.tests.unit.test_be07_a6_service import MemoryRepository as LifecycleStore
from backend.tests.unit.test_be10_c2_runtime import Repository as RuntimeStore
from cognitive_platform.a5_publish_enable import PublicationConfirmations, PublishAndEnableService, PublishIntent
from cognitive_platform.be08_a4 import ExecutionEvidenceReferences
from cognitive_platform.be08_c2 import C2CountQueries
from cognitive_platform.be08_evidence import EvidenceReader, project_evidence
from cognitive_platform.be08_integration import (
    CompatibilityApproval, ExactCompatibility, FixedQuery, IntegrationService, QueryAuthorization,
)
from cognitive_platform.domains.a_assets.a123_service import AssetService
from cognitive_platform.domains.a_assets.a123_sources import ProfessionalSources
from cognitive_platform.domains.a_assets.a4_service import A4Service
from cognitive_platform.domains.a_assets.a5_model import RelationStructure
from cognitive_platform.domains.a_assets.a5_service import A5Service
from cognitive_platform.domains.a_assets.a6_model import ProfessionalVersion
from cognitive_platform.domains.a_assets.a6_service import (
    B1LifecycleAdapter, LifecycleService, ReviewClaim, ReviewDecision, ReviewerAuthorization,
)
from cognitive_platform.domains.a_assets.be11_professional import EffectiveVersions
from cognitive_platform.domains.b_cognition.b1_service import B1Service
from cognitive_platform.domains.c_resources.c1_service import C1Service
from cognitive_platform.domains.c_resources.c2_dependencies import PublicDependencies
from cognitive_platform.domains.c_resources.c2_model import (
    AuditReceipt, Binding, C2Error, Limits, Query, QueryRequest, RuntimeKey, Scope, digest,
)
from cognitive_platform.domains.c_resources.c2_ontop import Deployment, OntopAdapter
from cognitive_platform.domains.c_resources.c2_service import C2Service
from cognitive_platform.domains.g_governance.access_control import AccessControl, Grant
from cognitive_platform.shared.security_context import CallMode, Principal, PrincipalKind, SecurityContext
from scripts.poc.abc_val.scenario import (
    ASSET, COLUMNS, FIXTURE, MAPPING_ID, OWNER, SEED, SEED_DIGEST, SOURCE_ID, VERSION,
    iri, mapping, publish_request, register_model, register_resources,
)


DATABASE = "main"
NOW = datetime(2026, 11, 24, tzinfo=UTC)
LIMITS = Limits(4, 10, 32_768, 10, 10)
ROOT_TABLE = {"customer": "customers", "customer-order": "customer_orders", "finished-item": "finished_items"}
READ_ACTIONS = frozenset({
    "a123.read", "a6.read", "a6.resolve", "a5.read", "a5.derive", "b1.read", "c1.read", "c2.read",
    "c2.query", "be08.query", "a4.discover", "a4.context.summary", "a4.context.standard",
    "a4.context.execution_context", "a4.execution.references",
})
OPERATOR_ACTIONS = frozenset({
    "b1.register", "b1.import", "b1.review", "a1.register", "a1.read", "a3.assign", "a6.activate",
    "a6.deactivate", "c1.register", "a5.create", "a5.revise", "a5.validate", "a5.publish", "a5.revoke",
    "c2.prepare", "c2.provision", "c2.validate", "c2.activate", "a4.owner.read",
})


def bootstrap_facts():
    raw = SEED.read_bytes()
    canonical = raw.replace(b"\r\n", b"\n")
    assert raw in (canonical, canonical.replace(b"\n", b"\r\n"))
    assert sha256(canonical).hexdigest() == SEED_DIGEST
    reference = raw.decode("utf-8")
    db = sqlite3.connect(":memory:")
    try:
        db.execute("PRAGMA foreign_keys = ON")
        db.executescript(FIXTURE.read_text(encoding="utf-8"))
        with closing(sqlite3.connect(":memory:")) as original:
            for table, columns in COLUMNS.items():
                ddl = re.search(rf"(?ms)^CREATE TABLE {table} \(.*?^\)", reference).group()
                insert = re.search(rf"(?ms)^INSERT INTO {table} \(.*?;", reference).group()
                original.executescript(ddl + ";\n" + insert)
                key = columns[0][0]
                query = f"SELECT {', '.join(name for name, _ in columns)} FROM {table} ORDER BY {key}"
                assert db.execute(query).fetchall() == original.execute(query).fetchall()
                assert db.execute(f"SELECT COUNT(*), COUNT(DISTINCT {key}) FROM {table}").fetchone() == (4, 4)
    except Exception:
        db.close()
        raise
    return db


class B1Store(_MemoryStore):
    def browse(self, stored_id):
        return self.packages[stored_id][1]

    def review(self, stored_id, outcome, actors):
        review = super().review(stored_id, outcome, actors)
        review["created_at"] = NOW
        return review


class MetadataStore(C1Store):
    def __init__(self):
        super().__init__({})

    def insert_source(self, source):
        assert source.source_id not in self.sources
        self.sources[source.source_id] = {**asdict(source), "revision": 1}

    def source_kind(self, source_id):
        return self.sources[source_id]["kind"]

    def resource_kinds(self, resource_ids):
        return {key: self.resources[key]["kind"] for key in resource_ids}

    def insert_resource(self, resource):
        assert resource.resource_id not in self.resources
        self.resources[resource.resource_id] = {
            **asdict(resource), "kind": resource.kind, "revision": 1, "document_id": None,
        }


class ResourceProofs:
    def __init__(self, c1, database, resources):
        self.c1, self.database = c1, database
        self.tables = {ref.resource_id: table for table, ref in resources.items()}
        self.suspended = set()

    def read(self, evidence, ref):
        table = self.tables.get(ref.resource_id)
        if table is None:
            return None
        source = self.c1.get_source(evidence, ref.source_id)
        resource = self.c1.get_resource(evidence, ref.resource_id, source_ids=(ref.source_id,))
        location = resource["location"]
        if (source["revision"], resource["revision"], location["database"], location["object_name"]) != (
            ref.source_revision, ref.revision, self.database, table
        ):
            return None
        return RelationStructure(ref.source_id, ref.source_revision, ref.resource_id, ref.revision,
                                 self.database, table, COLUMNS[table])

    def resource(self, evidence, ref):
        if ref.resource_id not in self.suspended and self.read(evidence, ref) is not None:
            return f"abc-available.{ref.resource_id}.{ref.source_revision}.{ref.revision}"
        return None

    def is_available(self, evidence, ref):
        return self.resource(evidence, ref) is not None


class Security:
    """Explicit scenario permissions for the test operator, VIP, KEY and their application."""

    def __init__(self):
        self.app = Principal(PrincipalKind.APPLICATION, "abc-val-test-app")
        self.evidence = {name: object() for name in ("operator", "vip", "key")}
        self.contexts = {value: SecurityContext(CallMode.DELEGATED, Principal(PrincipalKind.USER, name),
                                                self.app, "abc-val-offline")
                         for name, value in self.evidence.items()}
        self.allowed_scopes = {ASSET.scope(), OWNER.scope(), VERSION.scope(), VERSION.model.scope(),
                               f"c1/source/{SOURCE_ID}", f"a5/mapping/{MAPPING_ID}", "a4/catalog/consumer"}
        self.allowed_scopes.update("c1/resource/abc-" + table.replace("_", "-") for table in COLUMNS)
        self.denied = set()
        self.requests = []
        self.target_override = None

    def authenticate(self, evidence):
        return self.contexts.get(evidence)

    def grant(self, principal, request):
        if (principal.subject, request.action) in self.denied:
            return None
        allowed = READ_ACTIONS
        if principal in (self.app, self.contexts[self.evidence["operator"]].user):
            allowed |= OPERATOR_ACTIONS
        if principal in (self.app, self.contexts[self.evidence["vip"]].user):
            allowed |= {"be08.evidence.read", "a4.execution.evidence"}
        if request.action not in allowed:
            return None
        permitted = request.scope & self.allowed_scopes
        if permitted:
            return Grant(principal, request.action, request.resource, frozenset(permitted))
        return None

    def resolve(self, evidence, context, request):
        if self.contexts.get(evidence) != context or ("scope", context.user.subject) in self.denied:
            return None
        vip = ("CUST_VIP_01", "SO1001", "FG_A100")
        key = ("CUST_KEY_01", "SO1002", "FG_A100")
        std = (("CUST_STD_01", "SO1003", "FG_B200"), ("CUST_STD_02", "SO1004", "FG_C300"))
        application_rows = (vip, key, *std)
        user_rows = {"vip": (vip,), "key": (key,), "operator": application_rows}[context.user.subject]
        user = dict(zip(ROOT_TABLE, (set(values) for values in zip(*user_rows)), strict=True))
        application = dict(zip(ROOT_TABLE, (set(values) for values in zip(*application_rows)), strict=True))
        if context.user.subject == "operator":
            user["finished-item"].add("FG_D400")
            application["finished-item"].add("FG_D400")
        root = request.query.object_item
        subjects = tuple(sorted(iri(root, value) for value in user[root] & application[root]))
        target = {"places": "customer-order", "orders": "finished-item"}.get(request.query.field_item)
        objects = () if target is None else tuple(sorted(
            iri(target, value) for value in user[target] & application[target]
        ))
        if self.target_override is not None and target == "finished-item":
            objects = self.target_override
        self.requests.append(request)
        reference = "abc-scope." + digest((request.model_dump(mode="json"), context.user.subject, subjects, objects))
        return Scope(request, context, reference, NOW + timedelta(days=1), subjects, objects)


class OfflineEndpoint:
    """Run the generated mapping SELECTs and C2's actual SPARQL over the fixture."""

    def __init__(self, facts):
        self.facts = facts
        self.deployments = {}
        self.graphs = {}
        self.selects = []
        self.fail_probe = False
        self.after_select = None
        self.c2 = None

    def load(self, evidence, ref):
        config = self.c2.export_candidate(evidence, ref)
        graph = Graph()
        body = config.obda.split("[[\n", 1)[1].removesuffix("\n]]\n")
        triples = []
        for block in body.split("\n\n"):
            identifier, target, source = block.splitlines()
            assert identifier.startswith("mappingId\t") and target.startswith("target\t\t")
            assert source.startswith("source\t\tSELECT ")
            # SQLite's equivalent of MySQL's case-sensitive byte equality for the fixed seeds.
            cursor = self.facts.execute(source.removeprefix("source\t\t").replace(" AS BINARY)", " AS BLOB)"))
            names = tuple(column[0] for column in cursor.description)
            for row in cursor:
                values = dict(zip(names, row, strict=True))

                def substitute(match):
                    name = match.group(1)
                    if name == "scalar_value":
                        return Literal(str(values[name])).n3()
                    return quote(str(values[name]), safe="")

                triples.append(re.sub(r"\{(\w+)\}", substitute, target.removeprefix("target\t\t")))
        graph.parse(data="@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .\n" + "\n".join(triples),
                    format="turtle")
        assert len(graph) > 0
        sha = sha256(config.obda.encode()).hexdigest()
        assert sha == config.obda_digest and sha256(config.ontology).hexdigest() == config.ontology_digest
        port = 24000 + ref.revision
        binding = Binding(config=ref, validation_ref=f"abc-validation-{ref.revision}",
                          instance_ref=f"abc-instance-{ref.revision}", ontop_version="offline-rdflib",
                          readonly_identity_ref="abc-offline-reader", scope_proof_ref="abc-offline-proof")
        self.deployments[ref] = Deployment(binding, f"http://127.0.0.1:{port}/sparql", sha,
                                          config.ontology_digest, config.dependencies.connection_digest)
        self.graphs[port] = graph

    def resolve(self, config, connection):
        return self.deployments.get(config.ref)

    def transport(self, request):
        assert request.method == "POST" and request.url.host == "127.0.0.1" and request.url.path == "/sparql"
        query = request.content.decode("utf-8")
        if query.startswith("ASK") and self.fail_probe:
            return httpx.Response(503)
        graph = self.graphs[request.url.port]
        result = graph.query(query).serialize(format="json")
        if query.startswith("SELECT"):
            self.selects.append(query)
            if self.after_select is not None:
                self.after_select()
        return httpx.Response(200, content=result, headers={"Content-Type": "application/sparql-results+json"})


class EvidenceStore:
    def __init__(self, security):
        self.security, self.rows, self.fail = security, {}, False

    def append(self, record):
        if self.fail:
            raise OSError("ABC-VAL injected evidence failure")
        assert record.call_id not in self.rows
        self.rows[record.call_id] = project_evidence(record)
        self.security.allowed_scopes.add(f"be08/evidence/{record.call_id}")
        return record.call_id

    def lookup(self, call_id):
        return self.rows.get(call_id)


class Compatibility:
    def __init__(self):
        self.approved = {}

    def find(self, evidence, dependency, version):
        return self.approved.get((dependency, version))


class Audit:
    def __init__(self):
        self.rows = {}

    def record(self, evidence, event):
        ref = "abc-audit." + digest(event.model_dump(mode="json"))
        self.rows[ref] = event
        return AuditReceipt(ref=ref, event=event)


class Intents:
    def __init__(self, security):
        self.security, self.rows = security, {}

    def register_click(self, evidence, request):
        token = object()
        self.rows[token] = PublishIntent(request, self.security.authenticate(evidence))
        return token

    def resolve(self, evidence, token):
        return self.rows.get(token)


class CountAuthorizer:
    def __init__(self, access, scopes, queries):
        self.access, self.scopes, self.queries = access, scopes, queries
        self.wrong_scope_ref = False

    def authorize(self, evidence, request, dependency, *, call_id, configuration):
        checked = self.access.authorize(evidence, request)
        context = self.scopes.authenticate(evidence)
        scope = self.scopes.resolve(evidence, context, self.queries.request(configuration, call_id))
        if scope is None:
            return None
        scope_ref = "wrong-scope" if self.wrong_scope_ref else scope.scope_ref
        return QueryAuthorization(checked, dependency, "abc-auth." + digest((scope_ref, dependency.revision)),
                                  scope_ref)


class Scenario:
    def __init__(self, facts, *, security=None):
        self.security = security = Security() if security is None else security
        self.operator, self.vip, self.key_user = (security.evidence[key] for key in ("operator", "vip", "key"))
        providers = dict(identity_provider=security, policy_provider=security)
        self.access = access = AccessControl(security, security)
        self.b1 = B1Service(B1Store(), **providers)
        self.c1 = C1Service(MetadataStore(), **providers)
        self.resources = register_resources(self.c1, self.operator, database=DATABASE,
                                            host="127.0.0.1", port=3306, credential_ref="ABC_VAL_TEST_ONLY")
        self.proofs = ResourceProofs(self.c1, DATABASE, self.resources)
        store = Memory()
        self.journal = Journal()
        store.mark_operation_published = self.journal.mark_published
        self.a5 = A5Service(store, b1=self.b1, c1=self.c1, structure=self.proofs,
                            publication_version=lambda evidence, ref: effective.resolve(evidence, ref), **providers)
        self.assets = AssetService(AssetStore(), ProfessionalSources(b1=self.b1, c1=self.c1, a5=self.a5),
                                   directory=self, **providers)
        self.approval = B1LifecycleAdapter(self.b1, reviewer_verifier=self)
        self.registry = Compatibility()
        self.compatibility = ExactCompatibility(self.registry)
        self.lifecycle = LifecycleService(LifecycleStore(), self.assets, self.approval,
                                          compatibility=self.compatibility, **providers)
        effective = EffectiveVersions(self.assets, self.lifecycle, self.approval)
        self.package, asset = register_model(self.b1, self.assets, self.operator)
        security.allowed_scopes.add(f"a1/asset/{asset}")
        self.event = self.lifecycle.activate(self.operator, asset, ProfessionalVersion(ASSET, VERSION.version),
                                             expected_revision=0, reason="ABC-VAL")
        self.runtime_key = RuntimeKey(asset_id=asset, mapping_id=MAPPING_ID)
        self.candidate = mapping(self.package, self.resources)
        self.endpoint = OfflineEndpoint(facts)
        self.audit = Audit()
        self.intents = Intents(security)
        confirmations = PublicationConfirmations(security, clock=lambda: NOW)
        self.c2 = C2Service(RuntimeStore(self.runtime_key), dependencies=PublicDependencies(
            a5=self.a5, b1=self.b1, c1=self.c1, a6=self.lifecycle, approvals=self.approval, readiness=self.proofs,
        ), ontop=OntopAdapter(self.endpoint, LIMITS, transport=httpx.MockTransport(self.endpoint.transport)),
            access=access, identities=security, confirmations=confirmations, scopes=security, audit=self.audit,
            limits=LIMITS, clock=lambda: NOW)
        self.endpoint.c2 = self.c2
        self.publisher = PublishAndEnableService(self.a5, self.c2, intents=self.intents, identities=security,
                                                journal=self.journal, provisioner=self.endpoint,
                                                confirmations=confirmations, clock=lambda: NOW)
        count = Query(object_item="customer-order", operation="COUNT")
        self.fixed = FixedQuery("abc-vip-order-count", digest(count.model_dump(mode="json")), (1,))
        self.queries = C2CountQueries(self.c2, self.runtime_key, self.fixed, count)
        self.authorizer = CountAuthorizer(access, security, self.queries)
        self.store = EvidenceStore(security)
        self.reader = EvidenceReader(self.store, access)
        self.be08 = IntegrationService(self.assets, self.lifecycle, self.a5, query=self.fixed, writer=self.store,
                                        compatibility=self.compatibility, availability=self.proofs,
                                        authorizer=self.authorizer, queries=self.queries)
        self.context = ExecutionEvidenceReferences(self.queries, self.reader)
        self.a4 = A4Service(self.assets, self.lifecycle, self.b1, self.approval, access=access,
                            discovery_scope=self, execution_references=self.context,
                            compatibility=self.compatibility)
        self.first_draft = self.a5.create(self.operator, MAPPING_ID, self.candidate)

    def eligible(self, evidence, subject):
        return evidence is self.operator and subject == OWNER

    def verify(self, claim):
        expected_digest = self.b1.read_package(self.operator, VERSION)["digest"]
        if claim == ReviewClaim(ProfessionalVersion(ASSET, VERSION.version), expected_digest, 1, NOW):
            return ReviewerAuthorization(claim, ReviewDecision.ALLOW, "abc-test-review-1")
        return ReviewerAuthorization(claim, ReviewDecision.UNKNOWN)

    def asset_ids(self, evidence, view):
        if evidence in (self.operator, self.vip, self.key_user):
            return (self.runtime_key.asset_id,)
        return ()

    def publish(self, draft, generation):
        request = publish_request(self.c2, self.operator, self.runtime_key, draft, generation, NOW + timedelta(hours=1))
        return self.publisher.execute(self.operator, self.intents.register_click(self.operator, request))

    def approve_count(self):
        asset = self.runtime_key.asset_id
        snapshot = self.be08.describe_dependencies(self.vip, asset, MAPPING_ID)
        dep = snapshot.dependency()
        self.registry.approved[dep, snapshot.asset] = CompatibilityApproval(dep, snapshot.asset, "abc-test-compat")
        self.security.allowed_scopes.update({f"c2/config/{snapshot.configuration.config_id}",
                                             f"c2/query/{self.fixed.query_id}",
                                             f"a4/dependency/{dep.resource}/{dep.object_id}/{dep.revision}"})
        return snapshot

    def query(self, evidence, ref, item, field=None, *, subject=None, operation="LIST"):
        request = QueryRequest(config=ref, call_id=uuid4().hex,
                               query=Query(object_item=item, field_item=field, subject=subject, operation=operation))
        return self.c2.execute_semantic_query(evidence, request)
