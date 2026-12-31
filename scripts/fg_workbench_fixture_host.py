"""Local F/G integration fixture: real ABC workbench services over isolated in-memory stores.

Identity, authorization and A5 consent come from the G internal workbench endpoints.
Storage, review authority, source proof and the Ontop transport are synthetic, so a
passing run is an integration check and never a real-component PoC.

    COGNARA_SERVICE_TOKEN=... python scripts/fg_workbench_fixture_host.py --port 8090 --g-url http://127.0.0.1:8080
"""

import argparse
import asyncio
import base64
import hmac
import json
import os
import sys
from contextlib import contextmanager
from dataclasses import replace
from contextvars import ContextVar
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

REPO = Path(__file__).resolve().parents[1]
for extra in ("modules/ontologymodel/backend/src", "modules/ontologymodel", "ontoexec"):
    sys.path.insert(0, str(REPO / extra))

import httpx  # noqa: E402
import uvicorn  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from rdflib import RDF, Graph, Literal, URIRef  # noqa: E402

from app import b2_execution, metric_program  # noqa: E402
from backend.tests.contract import test_p1_draft_mysql as drafts  # noqa: E402
from backend.tests.contract.test_authoring_rest import IMPORT, payload  # noqa: E402
from backend.tests.contract.test_d01b_publish_enable import Journal  # noqa: E402
from backend.tests.contract.test_p2_b1_workbench import Packages  # noqa: E402
from backend.tests.contract.test_p4_c1_workbench import Store as CatalogStore  # noqa: E402
from backend.tests.contract.test_p52_metric_publication import MethodStore, Store as B2Store  # noqa: E402
from backend.tests.fixtures.int02_provider import AssetStore, LifecycleStore, OfflineScene  # noqa: E402
from backend.tests.unit.test_a5_mapping import Memory  # noqa: E402
from backend.tests.unit.test_be10_c2_runtime import Slot  # noqa: E402
from cognitive_platform import abc_provider as abc  # noqa: E402
from cognitive_platform.a5_publish_enable import PublicationConfirmations, PublishIntent, PublishRequest  # noqa: E402
from cognitive_platform.composition import TrustedHttpRuntime, compose_api  # noqa: E402
from cognitive_platform.domains.a_assets import a5_mysql  # noqa: E402
from cognitive_platform.domains.a_assets.a5_service import C1StructureReader  # noqa: E402
from cognitive_platform.domains.a_assets.a6_service import ReviewDecision, ReviewerAuthorization  # noqa: E402
from cognitive_platform.domains.a_assets.be11_professional import B2Approval  # noqa: E402
from cognitive_platform.domains.b_cognition.b1_model import Model  # noqa: E402
from cognitive_platform.domains.b_cognition.b2_model import MetricSlice  # noqa: E402
from cognitive_platform.domains.b_cognition.b2_reviews import ReviewGrant  # noqa: E402
from cognitive_platform.domains.b_cognition.metric_program import MetricResourceRef, Part, WindowProof  # noqa: E402
from cognitive_platform.domains.b_cognition.metric_reviews import canonical, checksum  # noqa: E402
from cognitive_platform.domains.c_resources.c1_inputs import GraphManifest  # noqa: E402
from cognitive_platform.domains.c_resources.c1_mysql import MySQLRepository as C1Repository  # noqa: E402
from cognitive_platform.domains.c_resources.c1_service import C1Service  # noqa: E402
from cognitive_platform.domains.c_resources.c1_structure import MySQLRelationReader  # noqa: E402
from cognitive_platform.domains.c_resources.c2_model import Binding, Scope, digest  # noqa: E402
from cognitive_platform.domains.c_resources.c2_ontop import Deployment  # noqa: E402
from cognitive_platform.shared.security_context import CallMode, Principal, PrincipalKind, SecurityContext  # noqa: E402
from cognitive_platform.domains.g_governance.access_control import Grant  # noqa: E402

NS = "urn:fixture:"
DOMAIN, MODEL = "supply", "supply-model"
DB, SOURCE, TABLE = "supply", "supply-mysql", "orders"
# column, mysql type, xsd type, label
COLUMNS = [
    ("order_id", "varchar", "string", "订单号"),
    ("plant", "varchar", "string", "工厂"),
    ("due_date", "date", "date", "承诺日期"),
    ("quantity", "int", "integer", "订购数量"),
    ("amount", "decimal", "decimal", "订单金额"),
    ("status", "varchar", "string", "履约状态"),
]
ROWS = [dict(order_id=f"SO{1001 + i}", plant="北厂" if i < 6 else "南厂", due_date=f"2026-06-{i + 1:02d}",
             quantity=10 * (i + 1), amount=f"{100 * (i + 1)}.00", status="LATE" if i in (1, 7) else "ON_TIME")
        for i in range(10)]
TTL = f"""@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
@prefix ex: <{NS}> .
ex:Order a owl:Class ; rdfs:label "客户订单"@zh ; rdfs:comment "客户下达的销售订单"@zh .
ex:Plant a owl:Class ; rdfs:label "工厂"@zh ; rdfs:comment "负责生产与交付的工厂"@zh .
ex:fulfilledBy a owl:ObjectProperty, owl:FunctionalProperty ; rdfs:label "履约工厂"@zh ;
    rdfs:domain ex:Order ; rdfs:range ex:Plant .
ex:plant_name a owl:DatatypeProperty, owl:FunctionalProperty ; rdfs:label "工厂名称"@zh ;
    rdfs:domain ex:Plant ; rdfs:range xsd:string .
""" + "".join(f'ex:{c} a owl:DatatypeProperty, owl:FunctionalProperty ; rdfs:label "{label}"@zh ; '
              f"rdfs:domain ex:Order ; rdfs:range xsd:{xsd} .\n" for c, _, xsd, label in COLUMNS)

current = ContextVar("fixture_call", default=None)


class Call:
    def __init__(self, token, tenant, context, trusted=False):
        self.token, self.tenant, self.context, self.trusted = token, tenant, context, trusted
        self.decisions = {}


def context_of(user, application=None):
    actor = Principal(PrincipalKind.USER, user)
    if application:
        return SecurityContext(CallMode.DELEGATED, actor, Principal(PrincipalKind.APPLICATION, application),
                               source="fg-fixture")
    return SecurityContext(CallMode.DIRECT, actor, source="fg-fixture")


class Security:
    """Reference wiring: resolve the bearer at G and ask G for every principal and action."""

    def __init__(self, g_url, service_token):
        self.http = httpx.Client(base_url=g_url, timeout=10, trust_env=False)
        self.service = "Bearer " + service_token
        self.names = {"fixture-seed": "联调夹具"}
        self.denied = set()

    def g(self, path, token, body=None):
        reply = self.http.post(path, json=body if body is not None else {},
                               headers={"Authorization": self.service, "X-Delegation-Token": token})
        return reply.json() if reply.status_code == 200 else {}

    def resolve(self, headers):
        bearer = headers.get("authorization", "").removeprefix("Bearer ")
        delegation = headers.get("x-delegation-token")
        if delegation and hmac.compare_digest(headers.get("authorization", ""), self.service):
            raw = delegation.split(".")[0]
            claims = json.loads(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))
            out = self.g("/internal/v1/identity/introspect", delegation,
                         {"audience": claims.get("audience", ""), "purpose": claims.get("purpose", "")})
            if not out.get("active"):
                return None
            who = out["principal_context"]
            # A4 keeps its own host policy; this fixture opens the catalog to introspected callers.
            return Call(delegation, who["tenant_id"], context_of(who["actor_user_id"], who.get("application_id")), True)
        if not bearer.startswith("wb1-"):
            return None
        who = self.g("/internal/v1/workbench/introspect", bearer)
        if not who.get("active"):
            return None
        self.names[who["actor_user_id"]] = who.get("display_name") or who["actor_user_id"]
        return Call(bearer, who["tenant_id"], context_of(who["actor_user_id"], who.get("application_id")))

    def authenticate(self, evidence):
        return evidence.context if isinstance(evidence, Call) else None

    def grant(self, principal, request):
        call = current.get()
        if call is None:
            return None
        if not call.trusted:
            subject = "USER" if principal == call.context.user else "APPLICATION"
            key = (subject, request.action, request.resource, request.scope)
            if key not in call.decisions:
                out = self.g("/internal/v1/workbench/authorize", call.token, dict(
                    subject=subject, action=request.action, resource=request.resource, scopes=sorted(request.scope)))
                call.decisions[key] = out.get("decision") == "ALLOW"
            if not call.decisions[key]:
                if (request.action, request.resource) not in self.denied:
                    self.denied.add((request.action, request.resource))
                    print("denied", request.action, request.resource, sorted(request.scope)[:4], flush=True)
                return None
        return Grant(principal, request.action, request.resource, request.scope)


class Intents:
    def __init__(self, security):
        self.security, self.seeded = security, {}

    def resolve(self, evidence, consent):
        if consent in self.seeded and evidence.trusted:
            return PublishIntent(self.seeded[consent], evidence.context)
        out = self.security.g("/internal/v1/workbench/consent", evidence.token, {"consent": consent})
        if not out.get("valid"):
            return None
        return PublishIntent(PublishRequest.model_validate_json(json.dumps(out["intent"])), evidence.context)


def column_row(i, name, kind, label):
    if kind == "varchar":
        return (i, name, kind, "varchar(64)", 64, None, None, None, "utf8mb4_0900_bin", "NO", label)
    if kind == "int":
        return (i, name, kind, "int", None, 10, 0, None, None, "NO", label)
    if kind == "decimal":
        return (i, name, kind, "decimal(18,2)", None, 18, 2, None, None, "NO", label)
    return (i, name, kind, kind, None, None, None, None, None, "NO", label)


def native_feed(source, database):
    state = {}

    def execute(sql, params):
        if sql == "SELECT DATABASE()":
            rows = [(database,)]
        elif "TABLE_NAME IN" in sql:
            rows = [(database, name, "BASE TABLE") for name in params[1:]]
        elif "information_schema.TABLES" in sql:
            rows = [(*params, "BASE TABLE", "")]
        elif "LIMIT 0" in sql:
            rows = []
        elif "LIMIT 1" in sql:
            rows = [(1,)]
        elif "information_schema.COLUMNS" in sql:
            rows = [column_row(i + 1, c, kind, label) for i, (c, kind, _, label) in enumerate(COLUMNS)]
        elif "information_schema.STATISTICS" in sql:
            rows = [("PRIMARY", 1, "order_id", None)]
        else:
            rows = []
        state["rows"] = rows

    cursor = SimpleNamespace(execute=execute, fetchall=lambda: state["rows"], close=lambda: None)
    return SimpleNamespace(start_transaction=lambda **_: None, cursor=lambda: cursor, close=lambda: None)


class Lifecycle(LifecycleStore):
    def latest_many(self, ids):
        return {i: self.latest(i) for i in ids if self.latest(i)}


class Runtimes:
    def __init__(self):
        self.slots = {}

    @contextmanager
    def transaction(self, key, *, readonly=False):
        yield self.slots.setdefault(key, Slot())


class Deployments:
    def __init__(self):
        self.loaded = {}
        self.graph = Graph()
        for row in ROWS:
            node = URIRef(f"{NS}order/{row['order_id']}")
            self.graph.add((node, RDF.type, URIRef(NS + "Order")))
            for column, *_ in COLUMNS:
                self.graph.add((node, URIRef(NS + column), Literal(row[column])))

    def load(self, evidence, config):
        binding = Binding(config=config.ref, validation_ref="fixture-validation", instance_ref="fixture-instance",
                          ontop_version="fixture-rdflib", readonly_identity_ref="fixture-reader",
                          scope_proof_ref="fixture-scope")
        self.loaded[config.ref] = Deployment(binding, "http://127.0.0.1:2999/sparql", config.obda_digest,
                                             config.ontology_digest, config.dependencies.connection_digest)

    def resolve(self, config, connection):
        return self.loaded.get(config.ref)

    def respond(self, request):
        result = self.graph.query(request.content.decode()).serialize(format="json")
        return httpx.Response(200, content=result, headers={"Content-Type": "application/sparql-results+json"})

    def scope(self, evidence, context, request):
        subjects = tuple(f"{NS}order/{row['order_id']}" for row in ROWS)
        return Scope(request, context, "fixture." + digest(request.model_dump(mode="json")),
                     datetime.now(UTC) + timedelta(minutes=1), subjects, subjects)


class Ledger(B2Store):
    def current(self, kind, domains, after):
        rows = [r for r in self.rows.values() if r.key.kind == kind and (not domains or r.definition.domain in domains)
                and (not after or r.key.object_id > after)]
        return tuple(sorted(rows, key=lambda r: r.key.object_id))


class Knowledge(MethodStore):
    def current(self, domains, after):
        heads = sorted({k for k, _ in self.rows if k > (after or "")})
        return tuple(r for r in map(self.get, heads) if r.definition.domain in domains)

    def history(self, uid, after):
        return tuple(self.rows[k] for k in sorted(self.rows) if k[0] == uid and k[1] > after)


class Models(Packages):
    def search_index(self, stored_id, iri):
        return tuple(r for r in self.browse(stored_id)["entities"] if iri is None or r["iri"] == iri)


class Authority:
    """Synthetic reviewer and source proof. Production review is tracked in #488."""

    def __init__(self):
        self.until = datetime.now(UTC) + timedelta(days=1)
        self.metrics = None

    def grant_for(self, evidence, ref, purpose, scope):
        now, who = datetime.now(UTC), evidence.context
        return ReviewGrant(reference=ref, reviewer=checksum(who.user.subject), client=checksum(who.client.subject),
                           client_kind="application", scope=scope, issued=now,
                           deadline=now + timedelta(minutes=1), expires=self.until)

    def authorized(self, evidence, event):
        return True

    def current(self, evidence, proof):
        return True

    def prove(self, evidence, form, config):
        src = form.source
        mapping = src.mappings[0] if src.mode == "FACTS" else src.mapping
        resource = MetricResourceRef(source_id=SOURCE, resource_id=TABLE, source_revision=1, resource_revision=1,
                                     mapping_id=mapping.mapping_id, mapping_revision=mapping.revision)
        fields = {}
        if src.mode == "FACTS":
            fields = {f["path"]: f["mapping_candidates"][0]["item_id"]
                      for f in self.metrics.check(evidence, form)["fields"]}
        batch = "june" if src.mode == "FACTS" else src.batch
        part = Part(name=batch, resource=resource, keys=("order_id",), count=len(ROWS), fields=fields,
                    scopes=("all",), coverage="e" * 64, content_digest=digest(ROWS))
        axes = tuple(f"d{i}" for i in range(len(src.dimensions)))
        names = {c: label for c, _, _, label in COLUMNS}
        labels = {f"d{i}": names.get(d if isinstance(d, str) else d.field.iri.removeprefix(NS), f"d{i}")
                  for i, d in enumerate(src.dimensions)}
        return WindowProof(form_digest=checksum(canonical(form)), mode=src.mode, observation="june", batch=batch,
                           disjoint=src.mode == "RESULT", labels=labels, config_asset=config.key.asset_id,
                           config_revision=config.revision, config_digest=config.digest,
                           requested=MetricSlice(date_role=getattr(src, "time_role", None) or "DUE", grain="day",
                                                 unit=form.unit, start=date(2026, 6, 1), end=date(2026, 7, 1)),
                           collections=(part,), groups=((), *((a,) for a in axes)), filters=axes,
                           valid_until=self.until)

    def read(self, evidence, request):
        return dict(request_digest=request.request_digest, complete=True, batch=request.batch,
                    observation=request.observation, collections={request.batch: ROWS})

    def record(self, evidence, request, record):
        return dict(record, evidence_ref="fixture-evidence-" + record["request_digest"][:12])


def graph_manifest(_, key):
    return GraphManifest(**key.model_dump(), load_batch_id="june",
                         nodes=[dict(label="Order", keys=["order_id"], properties=["order_id", "amount"]),
                                dict(label="Plant", keys=["plant_id"], properties=["plant_id", "name"])],
                         edges=[dict(start="Order", relationship="FULFILLED_BY", end="Plant", properties=["since"])])


def build(g_url, service_token, acceptance=False):
    security = Security(g_url, service_token)
    fixture = getattr(drafts.storage, "__wrapped__", None) or drafts.storage._get_wrapped_function()
    holder = fixture()
    storage = next(holder)
    catalog, journal, deployments, authority, intents = CatalogStore(), Journal(), Deployments(), Authority(), Intents(security)
    knowledge = {}
    scene = OfflineScene()
    scene.assets, scene.lifecycle = AssetStore(), Lifecycle()
    scene.b1, scene.runtime = Models(), Runtimes()
    scene.mapping = Memory()
    scene.mapping.mark_operation_published = journal.mark_published
    scene.mapping.active_associations = lambda *_, **__: ()
    scene.c1 = C1Repository(catalog.connect)
    reader = MySQLRelationReader(native_feed)
    identity = dict(identity_provider=security, policy_provider=security)

    def tenant(e):
        return e.tenant

    def owner(_, user):
        return security.names.get(user, user)

    def ids(_, section):
        table, column = ("c1_source", "source_id") if section == "sources" else ("c1_resource", "resource_id")
        return [r[0] for r in catalog.db.execute(f"SELECT {column} FROM {table}")]

    common = (lambda: storage, tenant, owner, lambda _: None)
    with patch.object(abc, "B2Repository", return_value=Ledger()), \
            patch.object(abc, "B3Repository", lambda _: SimpleNamespace(
                for_kind=lambda kind: knowledge.setdefault(kind, Knowledge()))), \
            patch.object(a5_mysql, "MySQLPublicationJournal", lambda _: journal):
        providers = scene.build(
            **identity, model_workbench=abc.ModelWorkbenchDependencies(*common),
            term_workbench=abc.TermWorkbenchDependencies(*common),
            b2=abc.B2Dependencies(lambda: None, SimpleNamespace(read_approval=lambda _, t: B2Approval(t, 1, "fixture"))),
            b3=abc.B3Dependencies(lambda: None, SimpleNamespace(read=lambda *_: None), SimpleNamespace(read=lambda *_: None)),
            metric_workbench=True, metric_authority=authority, program_support=metric_program, window_ports=authority,
            rule_workbench=True, rule_authority=authority, rule_support=b2_execution,
            knowledge_workbench=True, method_workbench=True,
            knowledge_support=lambda e, target: target.kind in ("METRIC", "RULE"),
            resource_workbench=abc.C1WorkbenchDependencies(
                tenant, lambda _: None, ids, reader, lambda *_: frozenset({TABLE, "orders_archive"}), graph_manifest, None),
            mapping_workbench=abc.MappingDependencies(lambda _: tuple(scene.mapping.rows), intents, deployments),
            confirmation_authority=PublicationConfirmations(security),
            structure_reader=C1StructureReader(C1Service(scene.c1, relation_reader=reader, **identity)),
            deployment_resolver=deployments, scope_authority=SimpleNamespace(resolve=deployments.scope),
            ontop_transport=httpx.MockTransport(deployments.respond), cursor_key=os.urandom(32),
            discovery_scope=SimpleNamespace(asset_ids=lambda e, view: tuple(scene.assets.assets)),
            reviewer_verifier=SimpleNamespace(verify=lambda c: ReviewerAuthorization(c, ReviewDecision.ALLOW, "fixture")),
            responsibility_directory=SimpleNamespace(eligible=lambda *_: True))
    authority.metrics = providers.metric_workbench
    runtime = TrustedHttpRuntime(lambda _: current.get(), lambda _: current.get(),
                                 model_scope=lambda _: (Model(DOMAIN, MODEL),))
    app = compose_api(providers, runtime)
    seeded = seed(app, intents)
    if acceptance:
        seed_acceptance(*seeded, scene.assets.assets)
    return Guard(app, security, providers, holder)


def seed(app, intents):
    client = TestClient(app)

    def post(path, body, delegated=False):
        call = Call("seed", "42", context_of("fixture-seed", "cognara-workbench" if delegated else None), True)
        token = current.set(call)
        try:
            reply = client.post(path, json=body, headers={"Authorization": "Bearer seed", "Idempotency-Key": uuid4().hex})
        finally:
            current.reset(token)
        if reply.status_code != 200:
            raise SystemExit(f"seed {path} failed: {reply.status_code} {reply.text}")
        return reply.json()

    key = dict(domain=DOMAIN, model=MODEL, version="1.0.0")
    key["digest"] = post(IMPORT, dict(payload(TTL.encode()), **key, name="供应链模型"))["digest"]
    saved = post("/api/b1/workbench/save", dict(key, name="供应链模型", kind="B1_MODEL"))
    draft = dict(draft_id=saved["draft_id"], expected_draft_revision=saved["draft_revision"])
    post("/api/b1/workbench/review", dict(draft, digest=key["digest"], expected_review_revision=0, outcome="APPROVED"))
    asset = post("/api/b1/workbench/publish", draft)["selector"]["asset_id"]

    post("/api/c1/workbench/sources/save", dict(source_id=SOURCE, title="供应链业务库", kind="MYSQL",
                                                host="db.internal", port=3306, credential_ref="SUPPLY.RO"), True)
    source = dict(source_id=SOURCE, source_revision=1)
    post("/api/c1/workbench/resources/save", dict(source, resource_id=TABLE, title="客户订单表", origins=[], location=dict(
        database=DB, object_type="TABLE", object_name=TABLE, supply_mode="REFERENCED")), True)
    shape = post("/api/c1/workbench/resources/structure", dict(source, resource_id=TABLE, resource_revision=1), True)
    selections = {TABLE: shape["digest"]}
    candidate = dict(name="客户订单映射", kind="RELATIONAL", b1=key,
                     resources=[dict(source, resource_id=TABLE, revision=1)],
                     items=[dict(kind="CLASS", item_id="order", iri=NS + "Order", resource_id=TABLE, keys=["order_id"],
                                 template=NS + "order/{order_id}"),
                            *(dict(kind="DATA_PROPERTY", item_id=c, subject="order", iri=NS + c, column=c, datatype=xsd)
                              for c, _, xsd, _ in COLUMNS)])
    row = post("/api/a5/workbench/save", dict(mapping_id="orders", candidate=candidate, selections=selections), True)
    runtime_key = dict(asset_id=asset, mapping_id="orders")
    before = post("/api/a5/workbench/runtime", runtime_key, True)["before"]
    intent = dict(action="PUBLISH_ENABLE", operation_id=uuid4().hex, key=runtime_key, revision=1,
                  mapping_digest=row["mapping_digest"], expected_generation=0, before=before,
                  expires_at=(datetime.now(UTC) + timedelta(minutes=5)).isoformat())
    intents.seeded["seed"] = PublishRequest.model_validate_json(json.dumps(intent))
    done = post("/api/a5/workbench/execute", dict(intent=intent, consent="seed", selections=selections), True)
    if done["status"] != "ENABLED":
        raise SystemExit(f"seed mapping not enabled: {done}")
    return post, intents, candidate, selections, intent


def seed_acceptance(post, intents, candidate, selections, intent, assets):
    """Totals used by #493: 32 assets, 4 sources, 50 resources, 31 mappings, 3 C2 runtimes."""
    sections = {k: [{"segments": [{"text": "示例内容"}]}]
                for k in ("background", "insights", "applicability", "limitations", "sources")}
    for i in range(1, 32):
        saved = post("/api/b3/workbench/knowledge/save", dict(
            kind="B31_EXPERIENCE", name=f"库存盘点经验{i:02d}", domain=DOMAIN, references=[],
            content=dict(definition="按月核对库存差异", sections=sections)), True)
        done = post("/api/b3/workbench/knowledge/publish", dict(
            kind="B31_EXPERIENCE", draft_id=saved["draft_id"], expected_draft_revision=saved["draft_revision"]), True)
        uid = done["base"]["asset_id"]
        meta = replace(assets[uid].metadata, tags=("stock",) if i <= 25 else ("audit",),
                       business_domains=(DOMAIN,) if i <= 25 else ("finance",))
        assets[uid] = replace(assets[uid], metadata=meta)

    def source(uid, title, kind, port):
        post("/api/c1/workbench/sources/save", dict(source_id=uid, title=title, kind=kind, host="db.internal",
                                                    port=port, credential_ref="SUPPLY.RO"), True)
        return dict(source_id=uid, source_revision=1)

    def resource(key, uid, title, location):
        post("/api/c1/workbench/resources/save", dict(key, resource_id=uid, title=title, origins=[], location=location), True)

    graph = source("supply-graph", "供应链关系图", "NEO4J", 7687)
    resource(graph, "supply-network", "订单履约网络", dict(database="neo4j", subgraph="network", load_batch_id="june",
                                                    supply_mode="HELD"))
    stock, finance = source("stock-mysql", "仓储业务库", "MYSQL", 3306), source("finance-mysql", "财务业务库", "MYSQL", 3306)
    for i in range(48):
        resource(stock if i < 24 else finance, f"table_{i + 1:02d}", f"业务明细表{i + 1:02d}", dict(
            database=DB, object_type="TABLE", object_name=f"table_{i + 1:02d}", supply_mode="REFERENCED"))
    for i in range(2, 32):
        uid = f"orders-{i:02d}"
        row = post("/api/a5/workbench/save", dict(mapping_id=uid, selections=selections,
                                                  candidate=dict(candidate, name=f"客户订单映射{i:02d}")), True)
        if i <= 3:
            key = dict(intent["key"], mapping_id=uid)
            extra = dict(intent, operation_id=uuid4().hex, key=key, mapping_digest=row["mapping_digest"],
                         before=post("/api/a5/workbench/runtime", key, True)["before"])
            intents.seeded[uid] = PublishRequest.model_validate_json(json.dumps(extra))
            done = post("/api/a5/workbench/execute", dict(intent=extra, consent=uid, selections=selections), True)
            if done["status"] != "ENABLED":
                raise SystemExit(f"seed mapping not enabled: {done}")


class Guard:
    """Binds one resolved call per request and serializes access to the shared in-memory stores."""

    def __init__(self, app, security, providers, holder):
        self.app, self.security, self.providers, self.holder = app, security, providers, holder
        self.lock = asyncio.Lock()

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = {k.decode().lower(): v.decode() for k, v in scope["headers"]}
        try:
            call = await asyncio.to_thread(self.security.resolve, headers)
        except Exception:
            call = None
        async with self.lock:
            token = current.set(call)
            try:
                await self.app(scope, receive, send)
            finally:
                current.reset(token)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8090)
    parser.add_argument("--g-url", default="http://127.0.0.1:8080")
    parser.add_argument("--acceptance", action="store_true", help="seed the #493 catalog and data totals")
    args = parser.parse_args()
    token = os.environ.get("COGNARA_SERVICE_TOKEN")
    if not token:
        raise SystemExit("COGNARA_SERVICE_TOKEN is required")
    uvicorn.run(build(args.g_url, token, args.acceptance), host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
