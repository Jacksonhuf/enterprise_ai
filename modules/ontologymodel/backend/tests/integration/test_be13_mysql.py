"""Fixed BE-13 cases with real isolated B1/B2/B3.2/C1/A1–A6 persistence."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
import json
import os
from threading import Barrier
from time import monotonic
from types import SimpleNamespace

import mysql.connector
import pytest

from cognitive_platform.domains.a_assets import a123_mysql, a5_mysql, a6_mysql
from cognitive_platform.domains.a_assets.a123_model import AssetError, AssetKind, ProfessionalRef, Responsibility
from cognitive_platform.domains.a_assets.a123_service import AssetService
from cognitive_platform.domains.a_assets.a123_sources import ProfessionalSources
from cognitive_platform.domains.a_assets.a4_model import (
    A4Error, ContextBudget, ContextLevel, ContextQuery, ContextReference, DiscoverQuery, ExactReference, Status, View,
)
from cognitive_platform.domains.a_assets.a4_mysql import MySQLProjection
from cognitive_platform.domains.a_assets.a4_search import SearchSources
from cognitive_platform.domains.a_assets.a4_service import A4Service
from cognitive_platform.domains.a_assets.a5_associations import AssociationService, Endpoint, OrdinaryAssociation
from cognitive_platform.domains.a_assets.a6_model import ProfessionalVersion
from cognitive_platform.domains.a_assets.a6_service import B1LifecycleAdapter, LifecycleService, ReviewClaim
from cognitive_platform.domains.a_assets.be11_professional import B2Approval, EffectiveVersions
from cognitive_platform.domains.a_assets.be13_professional import (
    AnalysisApprovals, CompatibilityProof, FormalReferences, MethodApproval, ReferenceReader, ResourceEffectivity,
)
from cognitive_platform.domains.b_cognition import b1_mysql, b2_mysql, b3_mysql, b32_mysql
from cognitive_platform.domains.b_cognition.b1_search import B1Search
from cognitive_platform.domains.b_cognition.b1_service import B1Service
from cognitive_platform.domains.b_cognition.b2_service import B2Service
from cognitive_platform.domains.b_cognition.b32_model import B32Error, ReferenceUse, ResourceReference
from cognitive_platform.domains.b_cognition.b32_service import B32Service, scope
from cognitive_platform.domains.c_resources import c1_mysql
from cognitive_platform.domains.c_resources.c1_model import DataResource, DataSource, Document
from cognitive_platform.domains.c_resources.c1_service import C1Service
from cognitive_platform.domains.g_governance.access_control import AccessControl, Grant
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import PrincipalKind

from scripts.poc.abc_val.scenario import ASSET, OWNER, SC, TTL_DIGEST, VERSION, register_model
from scripts.poc.be11.sample import DOMAIN, anchor, seed
from scripts.poc.be13.sample import OBJECT_ID, TITLE, method
from test_be12_mysql import IsolatedSecurity


pytestmark = pytest.mark.skipif(os.getenv("BE13_DB_RUN") is None, reason="requires the BE-13 isolated runner")


def connect(role):
    run = os.environ["BE13_DB_RUN"]
    return lambda: mysql.connector.connect(
        host="127.0.0.1", port=3306, database=f"ecp_be13_{run}_meta", user=f"be13_{run}_{role}",
        password=os.environ[f"BE13_ROLE_{role.upper()}"], connection_timeout=5, read_timeout=5,
        write_timeout=5, allow_local_infile=False,
    )


def method_repository():
    if os.environ.get("BE131_MODE") == "common":
        return b3_mysql.MySQLRepository(connect("b32")).for_kind("B3.2")
    return b32_mysql.MySQLRepository(connect("b32"))


class IsolatedProofs(IsolatedSecurity):
    def __init__(self):
        super().__init__()
        self.reviews = {}
        self.resource = None

    def grant(self, principal, request):
        if principal in (self.builder, self.builder_agent) and request.action in {"b32.read", "b3.read"}:
            if request.scope <= self.builder_scopes:
                return Grant(principal, request.action, request.resource, request.scope)
            return None
        return super().grant(principal, request)

    def read(self, evidence, object_id, *selector):
        if self.authenticate(evidence) is None:
            return None
        if not selector:
            return self.resource
        return self.reviews.get((object_id, *selector))

    def approve(self, row):
        selector = (row.object_id, row.revision, row.digest)
        self.reviews[selector] = MethodApproval(*selector, row.revision, f"isolated-method-review-{row.revision}")
        self.builder_scopes.update((scope(row.object_id), scope(row.object_id, row.revision), f"b32/domain/{DOMAIN}"))


@pytest.fixture(scope="module")
def state():
    security = IsolatedProofs()
    ev = security.evidence
    trusted = dict(identity_provider=security, policy_provider=security)
    access = AccessControl(security, security)
    b1 = B1Service(b1_mysql.MySQLRepository(connect("b1")), **trusted)
    semantic = B1Search(b1, annotation_verifier=security)
    b2 = B2Service(b2_mysql.MySQLRepository(connect("b2")), access=access, semantic=semantic)
    c1 = C1Service(c1_mysql.MySQLRepository(connect("c1")), **trusted)
    reader = ReferenceReader(b1=b1, semantic=semantic, b2=b2, c1=c1)
    methods = B32Service(method_repository(), access=access, references=reader)
    wired = []

    def notify(asset_id):
        wired[0].maintain_projection(asset_id)

    assets = AssetService(a123_mysql.MySQLRepository(connect("a123")),
                          ProfessionalSources(b1=b1, c1=c1, a5=None, b2=b2, b32=methods), directory=security,
                          business_domains=(DOMAIN,), tags=("demo",), projection_changed=notify, **trusted)
    legacy = B1LifecycleAdapter(b1, reviewer_verifier=security)
    approvals = AnalysisApprovals(legacy, b2, methods, b32_reviews=security, b2_reviews=security,
                                  formal=lambda evidence, use: formal.resolve(evidence, use))
    lifecycle = LifecycleService(a6_mysql.MySQLRepository(connect("a6")), assets, approvals,
                                 projection_changed=notify, **trusted)
    effective = EffectiveVersions(assets, lifecycle, approvals)
    formal = FormalReferences(assets, effective, reader, resource_effectivity=security)
    ordinary = AssociationService(a5_mysql.MySQLRepository(connect("a5")), access=access,
                                  effective_versions=effective, semantic=semantic)
    sources = SearchSources(b1=semantic, b2=b2, effective_versions=effective, access=access,
                            ordinary=ordinary, b32=methods, formal=formal)
    projection = MySQLProjection(connect("a4"))

    def service(store=projection, refs=formal, discovery=security):
        return A4Service(assets, lifecycle, b1, approvals, access=access, discovery_scope=discovery, associations=sources,
                         b2=b2, b32=methods, formal_references=refs, search_sources=sources, projection=store,
                         projection_evidence=security.evidence_by_asset.get, identity_provider=security,
                         cursor_key=b"be13-isolated-test-cursor-key-only")

    a4 = service()
    wired.append(a4)
    package, b1_id = register_model(b1, assets, ev)
    assert package["members"][0][2] == TTL_DIGEST
    review = package["reviews"][-1]
    key = ProfessionalVersion(ASSET, VERSION.version)
    security.b1_claim = ReviewClaim(key, package["digest"], review["revision"], review["created_at"])
    security.add_builder_scope(b1_id)
    lifecycle.activate(ev, b1_id, key, expected_revision=0, reason="BE13 original TTL")
    ids = {"b1": b1_id}
    rows = dict(zip(("ka", "otd", "metric", "rule"), seed(b2, ev, package["digest"]), strict=True))
    for name, row in rows.items():
        ref = ProfessionalRef(AssetKind(("B2", row.key.kind)), row.key.object_id)
        asset_id = assets.register_asset(ev, ref, responsibility=Responsibility(OWNER))
        security.add_builder_scope(asset_id, row)
        selector = anchor(row)
        security.b2_reviews[selector] = B2Approval(selector, 1, "isolated-be13-b2-review")
        lifecycle.activate(ev, asset_id, ProfessionalVersion(ref, "1"), expected_revision=0, reason="BE13 original B2")
        ids[name] = asset_id
    c1.register_source(ev, DataSource("be13-documents", "DOCUMENT", "样板文档资源"))
    c1.register_resource(ev, DataResource("be13-otd-sample", "be13-documents", "订单履约样板资料",
                                         Document("scripts/poc/be11/README.md")))
    resource = ResourceReference(resource_id="be13-otd-sample", revision=1, kind="DOCUMENT")
    security.resource = ResourceEffectivity(resource, 1)
    c1_ref = ProfessionalRef(AssetKind.C1_RESOURCE, resource.resource_id)
    ids["resource"] = assets.register_asset(ev, c1_ref, responsibility=Responsibility(OWNER))
    definition = method(package["digest"], **rows, resource=resource)
    row = methods.create(ev, OBJECT_ID, definition)
    assert methods.create(ev, OBJECT_ID, definition) == row
    ref = ProfessionalRef(AssetKind.B32_METHOD, OBJECT_ID)
    ids["method"] = method_id = assets.register_asset(ev, ref, responsibility=Responsibility(OWNER))
    security.add_builder_scope(method_id)
    security.candidates = tuple(ids.values())
    assert projection.read((method_id,)) == {}
    assert a4.discover(ev, DiscoverQuery(kind="B32_METHOD"))["items"] == []
    governance = a4.get_context(ev, method_id, view=View.GOVERNANCE)
    assert governance["asset"]["status"] == "REGISTERED" and "method" not in governance
    draft_query = ContextQuery((ContextReference(method_id),), ContextLevel.SUMMARY, view=View.GOVERNANCE)
    draft = a4.get_context_bundle(ev, draft_query)
    assert draft["contents"][0]["asset"]["status"] == "REGISTERED" and draft["contents"][0]["reference"]["exact_reference"] is None
    with pytest.raises(AuthorizationDenied):
        a4.get_context_bundle(ev, replace(draft_query, level=ContextLevel.STANDARD))
    key = ProfessionalVersion(ref, "1")
    with pytest.raises(AssetError, match="B32_APPROVAL_UNVERIFIED"):
        lifecycle.activate(ev, method_id, key, expected_revision=0, reason="unapproved")
    security.approve(row)
    denied = (PrincipalKind.AGENT, "b2.read", rows["ka"].key.scope())
    security.denied.add(denied)
    with pytest.raises(AuthorizationDenied):
        lifecycle.activate(ev, method_id, key, expected_revision=0, reason="mandatory dependency denied")
    security.denied.remove(denied)
    assert lifecycle.get_lifecycle(ev, method_id) is None
    assert projection.read((method_id,)) == {}
    lifecycle.activate(ev, method_id, key, expected_revision=0, reason="BE13 V1 DEMO")
    assert projection.read((method_id,))[method_id][2]["units"][0]["digest"] == row.digest
    ordinary.add(ev, OrdinaryAssociation(
        kind="RELATED_TO", source=Endpoint(asset_id=method_id, version="1", digest=row.digest),
        target=Endpoint(asset_id=ids["otd"], version="1", digest=rows["otd"].digest),
    ))
    return SimpleNamespace(**locals())


def only(state, name, **kwargs):
    return ContextReference(state.ids[name], **kwargs)


def observe(scene, state, query):
    start = monotonic()
    result = state.a4.get_context_bundle(state.ev, query)
    print(json.dumps({"scene": scene, "ms": round((monotonic() - start) * 1000, 1),
                      "bytes": len(json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode()),
                      "primaries": len(result["primary"]), "units": len(result["contents"]),
                      "relations": len(result["relations"]), "limits": result["limits"]}), flush=True)
    return result


def test_t01_discover_and_two_layers_deduplicate(state):
    search = DiscoverQuery(query="KA 客户的 OTD 为什么下降", clues=("KA", "OTD", "客户"),
                           expanded=("订单履约", "交付及时性", "原因分析"),
                           prefer_kinds=("B2.1", "B2.2", "B3.2"))
    items = state.a4.discover(state.ev, search)["items"]
    by_id = {item["asset_id"]: item for item in items}
    assert {state.ids[name] for name in ("method", "ka", "otd", "metric")} <= by_id.keys()
    assert by_id[state.ids["method"]]["type_preferred"]
    supplied = state.a4.search_projection(state.ev, state.method_id)
    unit = supplied["units"][0]
    assert supplied["asset"]["kind"] == "B32_METHOD" and unit["professional_type"] == "B3.2"
    assert unit["digest"] == state.row.digest and any(row["source"] == "B3.2/summary" for row in unit["sections"])
    assert any(row["authority"] == "B3.2/definition" for row in supplied["relationships"])
    primary = tuple(only(state, name, exact=ExactReference(**by_id[state.ids[name]]["exact_reference"]))
                    for name in ("method", "ka", "otd"))
    shallow = observe("T01-depth-1", state, ContextQuery(primary, include_related=True))
    result = observe("T01-depth-2", state, ContextQuery(primary, depth=2, include_related=True))
    assert len(result["primary"]) == 3 and len(result["contents"]) > len(shallow["contents"])
    assert len({json.dumps(row["reference"], sort_keys=True) for row in result["contents"]}) == len(result["contents"])
    order_iri = SC + "CustomerOrder"
    assert sum((item["reference"].get("exact_reference") or {}).get("iri") == order_iri
               for item in result["contents"]) == 1
    assert sum(edge["target"].get("exact_reference", {}).get("iri") == order_iri
               for edge in result["relations"]) >= 2
    assert any(edge["authority"] == "A5/ordinary" for edge in result["relations"])
    assert any(edge.get("selection") == "REFERENCE_ONLY" and edge["position"] == "S4" for edge in result["relations"])
    assert {state.ids["otd"], state.ids["metric"]} <= {item["reference"]["asset_id"] for item in result["contents"]}
    assert all("execution" not in item for item in result["contents"])
    assert state.a4.get_context(state.ev, state.ids["method"], level=ContextLevel.STANDARD)["professional"]["title"] == TITLE


def test_t02_terms_and_t03_metric_without_computation(state):
    terms = observe("T02", state, ContextQuery((only(state, "ka"), only(state, "otd"))))
    assert [item["professional"]["definition"]["definition"] for item in terms["contents"][:2]] == [
        state.rows[name].definition.definition for name in ("ka", "otd")]
    assert all(item["reference"]["asset_id"] != state.method_id for item in terms["contents"])
    assert all(item["reference"]["exact_reference"]["iri"] for item in terms["contents"][2:])
    metric = observe("T03", state, ContextQuery((only(state, "metric"),), ContextLevel.EXECUTION_CONTEXT, depth=2))
    assert metric["contents"][0]["execution"] == {"status": "NOT_READY", "references": None}
    definition = metric["contents"][0]["professional"]["definition"]
    assert "分母为零无值" in definition["formula"] and definition["expression"]["aggregation"] == "PERCENT_OF_ELIGIBLE"
    assert any(item["professional"].get("definition", {}).get("unit", {}).get("iri") == SC + "actual_delivery_date"
               for item in metric["contents"] if isinstance(item["professional"].get("definition", {}).get("unit"), dict))


def test_t04_scope_and_t05_resource_visibility(state):
    result = observe("T04", state, ContextQuery((only(state, "method", steps=("S4",)),), depth=2))
    definition = result["contents"][0]["professional"]["definition"]
    assert [step["id"] for step in definition["steps"]] == ["S4"]
    assert "需要调查" in definition["steps"][0]["condition"]
    assert any(item["reference"]["asset_id"] == state.ids["rule"] for item in result["contents"])
    assert "相关性不能作为因果证据。" in definition["limitations"]
    query = ContextQuery((only(state, "method", steps=("S5",)),))
    result = observe("T05-authorized", state, query)
    resource = next(item["professional"] for item in result["contents"] if item["reference"]["asset_id"] == state.ids["resource"])
    assert resource == {"resource_id": "be13-otd-sample", "kind": "DOCUMENT", "title": "订单履约样板资料",
                        "supply_mode": None, "revision": 1}
    denied = (PrincipalKind.AGENT, "c1.read", "c1/resource/be13-otd-sample")
    state.security.denied.add(denied)
    try:
        hidden = observe("T05-denied", state, query)
        assert state.ids["resource"] not in json.dumps(hidden)
        assert hidden["contents"][0]["professional"]["definition"]["steps"] == []
    finally:
        state.security.denied.remove(denied)
    no_proof = FormalReferences(state.assets, state.effective, state.reader)
    without_proof = state.service(refs=no_proof).get_context_bundle(state.ev, query)
    hidden.pop("observed_at")
    without_proof.pop("observed_at")
    assert hidden == without_proof


def test_management_and_mysql_permissions(state):
    repo = method_repository()
    service = B32Service(repo, access=state.access, references=state.reader)
    row = service.exact(state.ev, OBJECT_ID, 1, state.row.digest)
    assert row == state.row
    assert service.validate(state.ev, OBJECT_ID, state.definition) == row.digest
    assert service.list(state.ev, (DOMAIN,), query="履约分析") == ((row,), None)
    assert service.history(state.ev, OBJECT_ID) == ((row,), None)
    assert service.dependencies(state.ev, OBJECT_ID, 1, row.digest) == state.definition.references
    with pytest.raises(AuthorizationDenied):
        service.exact(state.ev, OBJECT_ID, 1, "0" * 64)
    with pytest.raises(B32Error, match="INVALID_DEFINITION"):
        bad = state.definition.model_copy(update={"steps": (*state.definition.steps, state.definition.steps[0])})
        service.validate(state.ev, OBJECT_ID, bad)
    for role, statement in (("a4", "SELECT object_id FROM b32_version"), ("b32", "SELECT asset_id FROM a1_asset"),
                            ("b32", "UPDATE b32_version SET revision = 1 WHERE FALSE"),
                            ("b32", "SELECT resource_id FROM c1_resource"), ("a4", "SELECT resource_id FROM c1_resource")):
        with closing(connect(role)()) as db, db.cursor() as cursor, pytest.raises(mysql.connector.Error) as error:
            cursor.execute(statement)
        assert error.value.errno == 1142
    aborted = replace(row, object_id="be13-rollback-test")
    with pytest.raises(RuntimeError, match="intentional rollback"), repo.transaction() as store:
        store.append(aborted)
        raise RuntimeError("intentional rollback")
    with pytest.raises(AuthorizationDenied):
        service.get(state.ev, aborted.object_id)


def test_level_version_scope_and_budget_fail_closed(state):
    query = ContextQuery((only(state, "method"),), ContextLevel.SUMMARY)
    result = state.a4.get_context_bundle(state.ev, query)
    assert "professional" not in result["contents"][0] and result["relations"] == []
    for role in (PrincipalKind.AGENT, PrincipalKind.USER):
        denial = (role, "a4.context.standard", f"a1/asset/{state.method_id}")
        state.security.denied.add(denial)
        try:
            with pytest.raises(AuthorizationDenied):
                state.a4.get_context_bundle(state.ev, replace(query, level=ContextLevel.STANDARD))
            assert state.a4.get_context_bundle(state.ev, query)["level"] == "SUMMARY"
        finally:
            state.security.denied.remove(denial)
    exact = ExactReference("1", state.row.digest, 1)
    for invalid in (replace(exact, version="2"), replace(exact, digest="0" * 64)):
        with pytest.raises(AuthorizationDenied):
            state.a4.get_context_bundle(state.ev, ContextQuery((only(state, "method", exact=invalid),)))
    with pytest.raises(A4Error, match="RESPONSE_LIMIT"):
        state.a4.get_context_bundle(state.ev, ContextQuery(query.references, budget=ContextBudget(units=1)))
    with pytest.raises(A4Error, match="RESPONSE_LIMIT"):
        state.a4.get_context_bundle(state.ev, replace(query, budget=ContextBudget(response_bytes=100)))
    limited = observe("budget-optional", state, ContextQuery((only(state, "method", steps=("S5",)),),
                                                              budget=ContextBudget(units=2)))
    assert "BUDGET" in limited["limits"] and len(limited["contents"]) == 2
    denial = (PrincipalKind.USER, "b2.read", state.rows["metric"].key.scope())
    state.security.denied.add(denial)
    try:
        with pytest.raises(AuthorizationDenied):
            state.a4.get_context_bundle(state.ev, ContextQuery(query.references))
    finally:
        state.security.denied.remove(denial)


def test_explicit_iri_annotation_revocation_and_application_scope(state):
    iri = SC + "CustomerOrder"
    state.b1.annotate(state.ev, VERSION, iri, "隔离订单标注", ("隔离别名",), "BE13 验证")
    revision = state.b1.annotation_history(state.ev, VERSION, iri)[0]["revision"]
    state.security.edition = (VERSION, state.package["digest"], iri, revision)
    exact = ExactReference(VERSION.version, state.package["digest"], 1, iri, "CLASS", revision)
    query = ContextQuery((only(state, "b1", exact=exact),))
    try:
        result = state.a4.get_context_bundle(state.ev, query)
        sections = result["contents"][0]["professional"]["definition"]["sections"]
        assert any(row["source"] == "B1/annotation.name" and row["text"] == "隔离订单标注" for row in sections)
        for invalid in (replace(exact, semantic_kind="OBJECT_PROPERTY"), replace(exact, iri=SC + "Unregistered")):
            with pytest.raises(AuthorizationDenied):
                state.a4.get_context_bundle(state.ev, ContextQuery((only(state, "b1", exact=invalid),)))
    finally:
        state.security.edition = None
    with pytest.raises(AuthorizationDenied):
        state.a4.get_context_bundle(state.ev, query)

    class Scope:
        def asset_ids(self, evidence, view):
            return tuple(key for key in state.security.asset_ids(evidence, view) if key != state.ids["ka"])

    with pytest.raises(AuthorizationDenied):
        state.service(discovery=Scope()).get_context_bundle(state.ev, ContextQuery((only(state, "method"),)))


def test_revocation_between_observations_and_optional_authority_failure(state):
    denial = (PrincipalKind.AGENT, "b2.read", state.rows["metric"].key.scope())

    class RevokingScope:
        reads = 0

        def asset_ids(self, evidence, view):
            self.reads += 1
            if self.reads == 2:
                state.security.denied.add(denial)
            return state.security.asset_ids(evidence, view)

    authority = RevokingScope()
    try:
        with pytest.raises(AuthorizationDenied):
            state.service(discovery=authority).get_context_bundle(state.ev, ContextQuery((only(state, "method"),)))
        assert authority.reads == 2
    finally:
        state.security.denied.discard(denial)

    class FailedResource:
        def read(self, evidence, resource_id):
            raise RuntimeError("test authority outage")

    ports = FormalReferences(state.assets, state.effective, state.reader, resource_effectivity=FailedResource())
    query = ContextQuery((only(state, "method", steps=("S5",)),))
    result = state.service(refs=ports).get_context_bundle(state.ev, query)
    assert state.ids["resource"] not in json.dumps(result)
    assert result["contents"][0]["professional"]["definition"]["steps"] == []


def test_required_c1_publication_without_proof_and_bounded_cycle(state, monkeypatch):
    use = ReferenceUse(target=state.resource, purpose="isolated required resource")
    with pytest.raises(AuthorizationDenied):
        state.methods.validate(state.ev, OBJECT_ID, state.definition.model_copy(update={
            "references": (use.model_copy(update={"target": state.resource.model_copy(update={"revision": 2})}),),
        }))
    extra = state.methods.create(state.ev, "be13-c1-mandatory", state.definition.model_copy(update={
        "name": "隔离必需资源验证", "references": (use,),
    }))
    ref = ProfessionalRef(AssetKind.B32_METHOD, extra.object_id)
    asset_id = state.assets.register_asset(state.ev, ref, responsibility=Responsibility(OWNER))
    state.security.approve(extra)
    original = state.security.resource
    state.security.resource = None
    try:
        with pytest.raises(AuthorizationDenied):
            state.lifecycle.activate(state.ev, asset_id, ProfessionalVersion(ref, "1"), expected_revision=0,
                                     reason="must reject when C1 proof is missing")
        assert state.lifecycle.get_lifecycle(state.ev, asset_id) is None
    finally:
        state.security.resource = original

    ka, otd = state.rows["ka"], state.rows["otd"]
    monkeypatch.setattr(state.b2, "dependencies", lambda evidence, key, revision:
                        (anchor(otd if key == ka.key else ka),))
    cycle = state.a4.get_context_bundle(state.ev, ContextQuery((only(state, "ka"),), depth=2))
    assert len(cycle["contents"]) == len(cycle["relations"]) == 2


def test_t06_concurrent_edit_lifecycle_and_projection_recovery(state):
    methods, ev, lifecycle, projection = state.methods, state.ev, state.lifecycle, state.projection
    barrier = Barrier(2)

    def edit(index):
        barrier.wait(timeout=5)
        try:
            return methods.edit(ev, OBJECT_ID, state.definition.model_copy(update={"summary": f"DEMO 修订 {index}"}),
                                expected_revision=1)
        except B32Error as error:
            return error.code

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = tuple(pool.map(edit, (1, 2)))
    assert outcomes.count("WRITE_CONFLICT") == 1
    v2 = next(item for item in outcomes if item != "WRITE_CONFLICT")
    assert [row.revision for row in methods.history(ev, OBJECT_ID)[0]] == [1, 2]
    old = ExactReference("1", state.row.digest, 1)
    request = ContextQuery((only(state, "method", exact=old),), ContextLevel.SUMMARY)
    assert state.a4.get_context_bundle(ev, request)["primary"][0]["exact_reference"]["version"] == "1"
    assert projection.read((state.method_id,))[state.method_id][2]["digest"] == state.row.digest
    state.security.approve(v2)
    key = ProfessionalVersion(state.ref, "2")
    lifecycle.activate(ev, state.method_id, key, expected_revision=1, reason="BE13 publish V2")
    assert projection.read((state.method_id,))[state.method_id][2]["digest"] == v2.digest
    with pytest.raises(AuthorizationDenied):
        state.a4.get_context_bundle(ev, request)
    assert methods.edit(ev, OBJECT_ID, v2.definition, expected_revision=1) == v2
    v3 = methods.edit(ev, OBJECT_ID, state.definition.model_copy(update={"summary": "DEMO 投影故障恢复修订"}),
                      expected_revision=2)
    state.security.approve(v3)

    class BrokenProjection:
        read = projection.read

        def compare_and_set(self, *args):
            raise A4Error("UNAVAILABLE")

    state.wired[0] = state.service(BrokenProjection())
    key = ProfessionalVersion(state.ref, "3")
    try:
        old_generation = projection.read((state.method_id,))[state.method_id][0]
        lifecycle.activate(ev, state.method_id, key, expected_revision=2, reason="BE13 V3 with projection outage")
        assert projection.read((state.method_id,))[state.method_id][2]["digest"] == v2.digest
        with pytest.raises(AuthorizationDenied):
            state.a4.get_context_bundle(ev, request)
        current = state.wired[0].discover(ev, DiscoverQuery(query=TITLE, kind="B32_METHOD"))["items"][0]
        assert current["exact_reference"]["digest"] == v3.digest
        assert state.a4.rebuild_projection((state.method_id,)) == {state.method_id: "REFRESHED"}
        assert state.a4.rebuild_projection((state.method_id,)) == {state.method_id: "UNCHANGED"}
        assert not projection.compare_and_set(state.method_id, old_generation, None, None)
    finally:
        state.wired[0] = state.a4
    lifecycle.deactivate(ev, state.method_id, expected_revision=3, reason="BE13 deactivate")
    assert projection.read((state.method_id,))[state.method_id][2] is None
    with pytest.raises(AuthorizationDenied):
        state.a4.get_context_bundle(ev, ContextQuery((only(state, "method"),)))
    assert state.a4.get_context(ev, state.method_id, view=View.GOVERNANCE)["asset"]["status"] == Status.INACTIVE
    governance = state.a4.get_context_bundle(ev, ContextQuery((only(state, "method"),), ContextLevel.SUMMARY,
                                                             view=View.GOVERNANCE))
    assert governance["contents"][0]["asset"]["status"] == Status.INACTIVE
    assert "professional" not in governance["contents"][0]
    lifecycle.activate(ev, state.method_id, key, expected_revision=4, reason="BE13 restore")
    assert projection.read((state.method_id,))[state.method_id][2]["digest"] == v3.digest
    restored = observe("T06-restored", state, ContextQuery((only(state, "method"),)))
    assert restored["primary"][0]["exact_reference"]["activation_revision"] == 5


def test_exact_never_follows_and_latest_requires_compatible_proof(state):
    old = state.rows["ka"]
    newer = state.b2.edit(state.ev, old.key, old.definition.model_copy(update={"aliases": ("KA", "Key Account", "关键客户")}),
                          expected_revision=1)
    actual, declared = anchor(newer), anchor(old)
    state.security.b2_reviews[actual] = B2Approval(actual, 2, "isolated-compatible-term-review")
    ref = ProfessionalRef(AssetKind.B2_TERM, old.key.object_id)
    state.lifecycle.activate(state.ev, state.ids["ka"], ProfessionalVersion(ref, "2"), expected_revision=1,
                             reason="isolated compatible version scenario")
    use = ReferenceUse(target=declared, purpose="test declared reference")
    with pytest.raises(AuthorizationDenied):
        state.formal.resolve(state.ev, use)

    class Compatibility:
        def read(self, evidence, previous, effective):
            if evidence is state.ev and (previous, effective) == (declared, actual):
                return CompatibilityProof(previous, effective, "isolated-compatible-reference")

    formal = FormalReferences(state.assets, state.effective, state.reader, compatibility=Compatibility())
    adopted = formal.resolve(state.ev, use)
    assert adopted.target == actual and adopted.compatibility_ref == "isolated-compatible-reference"
    with pytest.raises(AuthorizationDenied):
        formal.resolve(state.ev, use.model_copy(update={"mode": "EXACT"}))
