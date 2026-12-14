from contextlib import contextmanager
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
import re
from threading import Lock

import pytest
from rdflib import Graph, RDFS, URIRef

from cognitive_platform.domains.a_assets.a5_model import A5Error, Anchor, GraphImport, RelationStructure, Resource
from cognitive_platform.domains.a_assets.a5_service import A5Service
from cognitive_platform.domains.b_cognition.b1_model import Limits, Member, package
from cognitive_platform.domains.b_cognition.b1_service import B1Service
from cognitive_platform.domains.b_cognition.b1_worker import extract
from cognitive_platform.domains.c_resources.c1_service import C1Service
from cognitive_platform.domains.g_governance.access_control import Grant
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import CallMode, Principal, PrincipalKind, SecurityContext
from scripts.poc.be05.candidates import SC, candidate
from scripts.poc.be05.derive import GROUPS, TTL_HASH


ROOT = Path(__file__).resolve().parents[3]
TTL = ROOT / "backend/resources/ontology/B1_supply_chain_ontology_v1.1.ttl"
EVIDENCE = object()
USER = Principal(PrincipalKind.USER, "TEST_FIXTURE-user")
APP = Principal(PrincipalKind.APPLICATION, "TEST_FIXTURE-app")


class Identity:
    def authenticate(self, evidence):
        if evidence is EVIDENCE:
            return SecurityContext(CallMode.DELEGATED, USER, APP, "TEST_FIXTURE")


class Policy:
    def __init__(self):
        self.denied = set()

    def grant(self, principal, request):
        blocked = {scope for actor, action, scope in self.denied if actor == principal and action == request.action}
        if allowed := request.scope - blocked:
            return Grant(principal, request.action, request.resource, frozenset(allowed))


class Memory:
    def __init__(self):
        self.rows = {}
        self.releases = {}
        self.release_lock = Lock()

    @contextmanager
    def transaction(self, *, readonly=False):
        yield self

    def get(self, mapping_id, revision=None):
        history = self.rows.get(mapping_id, {})
        return history.get(revision if revision is not None else max(history, default=0))

    def get_formal_revision(self, mapping_id):
        return self.releases.get(mapping_id)

    def set_formal_revision(self, release, expected_generation):
        with self.release_lock:
            current = self.get_formal_revision(release.mapping_id)
            if (current.generation if current else 0) != expected_generation:
                raise A5Error("WRITE_CONFLICT")
            self.releases[release.mapping_id] = release

    def append(self, snapshot, expected):
        previous = self.get(snapshot.mapping_id)
        if previous is not None and expected is None:
            raise A5Error("ALREADY_EXISTS")
        if (previous.revision if previous else None) != expected:
            raise A5Error("WRITE_CONFLICT")
        self.rows.setdefault(snapshot.mapping_id, {})[snapshot.revision] = snapshot


class B1Store(Memory):
    def __init__(self):
        content = TTL.read_bytes()
        member = Member(TTL.name, content)
        _, digest, _ = package([member], Limits())
        self.anchor = Anchor(domain="supply-chain", model="fixture", version="1.1.0", digest=digest)
        self.member = (member.name, member.content, member.digest)
        self.graph = Graph().parse(data=content, format="turtle")
        self.index = extract(self.graph, "1.1.0")

    def version(self, key, lock=False):
        if (key.model.domain, key.model.model, key.version) == (self.anchor.domain, self.anchor.model, self.anchor.version):
            return {"id": 1, "digest": self.anchor.digest}

    def members(self, stored_id):
        return [self.member]

    def reviews(self, stored_id):
        return []

    def browse(self, stored_id):
        return self.index


class C1Store(Memory):
    def __init__(self, structures):
        self.sources = {row.source_id: {"source_id": row.source_id, "kind": "MYSQL", "revision": row.source_revision}
                        for row in structures.values()}
        self.resources = {
            row.resource_id: {"resource_id": row.resource_id, "source_id": row.source_id, "kind": "RELATIONAL",
                              "revision": row.revision, "location": {"database": row.database, "object_name": row.table,
                                                                       "object_type": "TABLE"}, "document_id": None}
            for row in structures.values()
        }

    def list_sources(self, ids, query):
        return [self.sources[key].copy() for key in ids if key in self.sources]

    def list_resources(self, ids, source_ids, **filters):
        return [self.resources[key].copy() for key in ids if key in self.resources
                and self.resources[key]["source_id"] in source_ids]

    def list_origins(self, ids, visible):
        return []


class StructureFeed:
    def __init__(self, structures):
        self.rows = structures

    def read(self, evidence, ref):
        assert evidence is EVIDENCE
        return self.rows.get(ref.resource_id)


def declared_columns(group, table):
    if group == "A":
        ddl = ROOT / "scripts/data_setup/mysql/create-database.sql"
        name = table
    else:
        ddl = ROOT / "scripts/data_prep/be04/mysql_target_schema.sql"
        name = f"`cognitive_platform_data`.`{table}`"
    block = ddl.read_text(encoding="utf-8").split(f"CREATE TABLE {name} (", 1)[1].split("\n)", 1)[0]
    types = {"varchar": "string", "int": "integer", "tinyint": "integer", "decimal": "decimal", "date": "date",
             "datetime": "dateTime", "time": "time"}
    return tuple((column, types.get(sql_type.lower(), "unsupported")) for column, sql_type in
                 re.findall(r"^[ \t]+`?(\w+)`?[ \t]+(\w+)", block, re.MULTILINE) if column.upper() not in ("PRIMARY", "KEY"))


def fixture(repository=None, *, b1_store=None, identity=None, publication_version=None):
    policy, b1, structures, refs = Policy(), b1_store or B1Store(), {}, {}
    for group, (database, tables) in GROUPS.items():
        refs[group] = {}
        for table in sorted(tables):
            key, source = f"fixture-{group}-{table}", f"fixture-{group}"
            refs[group][table] = Resource(resource_id=key, source_id=source, revision=1, source_revision=1)
            structures[key] = RelationStructure(source, 1, key, 1, database, table, declared_columns(group, table))
    c1, feed = C1Store(structures), StructureFeed(structures)
    providers = {"identity_provider": identity or Identity(), "policy_provider": policy}
    service = A5Service(repository if repository is not None else Memory(), structure=feed,
                        b1=B1Service(b1, **providers), c1=C1Service(c1, **providers),
                        publication_version=publication_version, **providers)
    return service, b1, c1, feed, policy, {group: candidate(group, b1.anchor, values) for group, values in refs.items()}


@pytest.fixture(scope="module")
def baseline():
    return fixture()


@pytest.mark.parametrize("group", ["A", "B"])
def test_real_ttl_and_declared_schema_as_offline_fixtures(baseline, group):
    service, b1, _, _, _, candidates = baseline
    assert sha256(TTL.read_bytes()).hexdigest() == TTL_HASH
    base = candidates[group]
    assert all(not any(not isinstance(value, URIRef) for predicate in (RDFS.domain, RDFS.range)
                       for value in b1.graph.objects(URIRef(item.iri), predicate)) for item in base.items)
    assert service.validate(EVIDENCE, "preview", base) == ()


def test_versions_and_filters(baseline):
    service, b1, _, _, _, candidates = baseline
    base = candidates["A"]
    first = service.create(EVIDENCE, "history", base)
    with pytest.raises(A5Error, match="ALREADY_EXISTS"):
        service.create(EVIDENCE, "history", base)
    second = service.revise(EVIDENCE, "history", base.model_copy(update={"name": "Updated"}), expected_revision=1)
    with pytest.raises(A5Error, match="WRITE_CONFLICT"):
        service.revise(EVIDENCE, "history", base, expected_revision=1)
    assert (first.revision, second.revision, first.members, first.status) == (1, 2, ((b1.member[0], TTL_HASH),), "CANDIDATE")
    assert (first.user, first.client) == (USER.subject, APP.subject)
    assert service.get(EVIDENCE, "history", revision=1) == first
    assert service.list(EVIDENCE, ("history", "missing"), resource_id=base.resources[0].resource_id,
                        b1=base.b1, kind="RELATIONAL") == (second,)
    assert service.list(EVIDENCE, ("history",), resource_id="wrong") == ()
    assert service.get(EVIDENCE, "history").candidate.associations == base.associations


def test_default_deny_and_client_scope_on_all_results(baseline):
    service, _, _, _, policy, candidates = baseline
    base = candidates["A"]
    scope = "c1/resource/" + base.resources[0].resource_id
    service.create(EVIDENCE, "restricted", base)
    with pytest.raises(AuthorizationDenied):
        A5Service(None, b1=None, c1=None).get(EVIDENCE, "restricted")
    with pytest.raises(AuthorizationDenied):
        service.get(None, "restricted")
    denied = {(APP, f"a5.{action}", scope) for action in ("read", "create", "revise", "validate")}
    policy.denied.update(denied)
    try:
        assert service.list(EVIDENCE, ("restricted",)) == ()
        for action in (lambda: service.get(EVIDENCE, "restricted"), lambda: service.create(EVIDENCE, "denied", base),
                       lambda: service.revise(EVIDENCE, "restricted", base, expected_revision=1),
                       lambda: service.validate(EVIDENCE, "restricted", base)):
            with pytest.raises(AuthorizationDenied):
                action()
    finally:
        policy.denied.difference_update(denied)
    policy.denied.add((APP, "c1.read", scope))
    try:
        with pytest.raises(AuthorizationDenied):
            service.get(EVIDENCE, "restricted")
    finally:
        policy.denied.clear()


@pytest.mark.parametrize(("item_id", "change", "code"), [
    ("customer-order", {"iri": SC + "PurchaseOrder"}, "INVALID_TERM"),
    ("customer-order", {"template": "urn:bad/{order_id}/x/{order_id}"}, "INVALID_IRI_TEMPLATE"),
    ("customer-order.quantity", {"iri": SC + "undeclared"}, "INVALID_TERM"),
    ("customer-order.quantity", {"column": "does_not_exist"}, "MISSING_COLUMN"),
    ("customer-order.quantity", {"column": "status"}, "TYPE_MISMATCH"),
    ("customer-order.quantity", {"iri": SC + "available_qty"}, "DOMAIN_MISMATCH"),
    ("customer-order.quantity", {"datatype": "string"}, "RANGE_MISMATCH"),
    ("triggers", {"object": "missing"}, "INVALID_ENDPOINT"),
    ("triggers", {"object_columns": ("missing",)}, "INVALID_JOIN_COLUMNS"),
    ("precedes", {"iri": SC + "triggers"}, "DOMAIN_MISMATCH"),
])
def test_static_errors_locate_offending_item(baseline, item_id, change, code):
    service, _, _, _, _, candidates = baseline
    base = candidates["A"]
    changed = base.model_copy(update={"items": tuple(item.model_copy(update=change) if item.item_id == item_id else item
                                                     for item in base.items)})
    assert (code, item_id) in {(diagnostic.code, diagnostic.item_id) for diagnostic in
                              service.validate(EVIDENCE, "preview", changed)}
    with pytest.raises(A5Error, match="STATIC_INVALID"):
        service.create(EVIDENCE, "invalid", changed)


def test_duplicate_and_cross_source_are_rejected(baseline):
    service, _, _, _, _, candidates = baseline
    base, other = candidates["A"], candidates["B"]
    target = next(item for item in other.items if item.item_id == "inventory")
    join = next(item for item in base.items if item.item_id == "triggers")
    modified = base.model_copy(update={"items": (*base.items, target, join.model_copy(update={"object": target.item_id})),
                                       "resources": (*base.resources, *other.resources)})
    assert {"DUPLICATE_ITEM", "CROSS_SOURCE_JOIN", "RANGE_MISMATCH"} <= {
        diagnostic.code for diagnostic in service.validate(EVIDENCE, "preview", modified)}


def test_dependencies_fail_closed_and_graph_is_metadata_only(baseline):
    service, _, c1, feed, _, candidates = baseline
    base = candidates["A"]
    ref = base.resources[0]
    with pytest.raises(A5Error, match="INVALID_B1_VERSION"):
        service.validate(EVIDENCE, "preview", base.model_copy(update={"b1": base.b1.model_copy(update={"version": "1.2.0"})}))
    with pytest.raises(A5Error, match="INVALID_C1_RESOURCE"):
        service.validate(EVIDENCE, "preview", base.model_copy(update={"resources": (
            ref.model_copy(update={"resource_id": "unregistered"}),)}))
    with pytest.raises(A5Error, match="C1_VERSION_MISMATCH"):
        service.validate(EVIDENCE, "preview", base.model_copy(update={"resources": (ref.model_copy(update={"revision": 2}),)}))
    location = feed.rows[ref.resource_id]
    feed.rows[ref.resource_id] = replace(location, table="wrong")
    try:
        with pytest.raises(A5Error, match="STRUCTURE_UNAVAILABLE"):
            service.validate(EVIDENCE, "preview", base)
    finally:
        feed.rows[ref.resource_id] = location
    graph = base.model_copy(update={"kind": "PROPERTY_GRAPH", "items": (), "associations": (), "resources": (ref,),
                                    "graph_import": GraphImport(source_manifest="reviewed-manifest", fingerprint=TTL_HASH,
                                                                format_version="1")})
    with pytest.raises(A5Error, match="C1_KIND_MISMATCH"):
        service.validate(EVIDENCE, "preview", graph)
    graph_ref = ref.model_copy(update={"resource_id": "fixture-graph", "source_id": "fixture-neo4j"})
    c1.sources[graph_ref.source_id] = {"source_id": graph_ref.source_id, "kind": "NEO4J", "revision": 1}
    c1.resources[graph_ref.resource_id] = {"resource_id": graph_ref.resource_id, "source_id": graph_ref.source_id,
                                           "kind": "GRAPH", "revision": 1, "document_id": None}
    result = service.create(EVIDENCE, "graph", graph.model_copy(update={"resources": (graph_ref,)}))
    assert result.candidate.graph_import.compatibility == "UNVERIFIED"
    with pytest.raises(A5Error, match="NOT_RELATIONAL"):
        service.derivation_input(EVIDENCE, "graph", revision=1)


def test_derivation_pins_structure_even_if_c1_did_not_change_revision(baseline):
    service, _, _, feed, _, candidates = baseline
    base = candidates["A"]
    saved = service.create(EVIDENCE, "structure-pin", base)
    key = base.resources[0].resource_id
    original = feed.rows[key]
    feed.rows[key] = replace(original, columns=(*original.columns, ("drift", "string")))
    try:
        assert service.get(EVIDENCE, saved.mapping_id) == saved
        with pytest.raises(A5Error, match="C1_STRUCTURE_MISMATCH"):
            service.derivation_input(EVIDENCE, saved.mapping_id, revision=1)
    finally:
        feed.rows[key] = original
