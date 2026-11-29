"""A4 projection and retrieval against task-owned MySQL accounts and BE-11 fixtures."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
import json
import os
from statistics import median
from threading import Barrier
from time import monotonic
from types import SimpleNamespace

from fastapi.testclient import TestClient
import mysql.connector
import pytest

from cognitive_platform.domains.a_assets import a123_mysql, a5_mysql, a6_mysql
from cognitive_platform.domains.a_assets.a123_model import AssetError, AssetKind, ProfessionalRef, Responsibility
from cognitive_platform.domains.a_assets.a123_service import AssetService
from cognitive_platform.domains.a_assets.a123_sources import ProfessionalSources
from cognitive_platform.domains.a_assets.a4_model import A4Error, ContextLevel, DiscoverQuery, ExactReference
from cognitive_platform.domains.a_assets.a4_mysql import MySQLProjection
from cognitive_platform.domains.a_assets.a4_rest import A4Request, a4_request
from cognitive_platform.domains.a_assets.a4_search import SearchSources
from cognitive_platform.domains.a_assets.a4_service import A4Service
from cognitive_platform.domains.a_assets.a5_associations import AssociationService, Endpoint, OrdinaryAssociation
from cognitive_platform.domains.a_assets.a6_model import ProfessionalVersion
from cognitive_platform.domains.a_assets.a6_service import B1LifecycleAdapter, LifecycleService, ReviewClaim
from cognitive_platform.domains.a_assets.be11_professional import B2Approval, EffectiveVersions, ProfessionalApprovals
from cognitive_platform.domains.b_cognition import b1_mysql, b2_mysql
from cognitive_platform.domains.b_cognition.b1_model import Member, Model, Version
from cognitive_platform.domains.b_cognition.b1_search import B1Search
from cognitive_platform.domains.b_cognition.b1_service import B1Service
from cognitive_platform.domains.b_cognition.b2_service import B2Service
from cognitive_platform.domains.g_governance.access_control import AccessControl, Grant
from cognitive_platform.main import app
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import CallMode, Principal, PrincipalKind, SecurityContext
from scripts.poc.abc_val.scenario import ASSET, OWNER, SC, VERSION, register_model
from scripts.poc.be11.sample import DOMAIN, anchor, seed
from scripts.poc.be12.evaluation import CASES
from test_be11_mysql import Security


pytestmark = pytest.mark.skipif(os.getenv("BE12_DB_RUN") is None, reason="requires BE-12 isolated runner")


def connect(role):
    run = os.environ["BE12_DB_RUN"]
    return lambda: mysql.connector.connect(
        host="127.0.0.1", port=3306, database=f"ecp_be12_{run}_meta", user=f"be12_{run}_{role}",
        password=os.environ[f"BE12_ROLE_{role.upper()}"], connection_timeout=5, allow_local_infile=False,
    )


class IsolatedSecurity(Security):
    def __init__(self):
        super().__init__()
        self.alternative = object()
        self.builder = Principal(PrincipalKind.USER, "be12-test-maintenance-owner")
        self.builder_agent = Principal(PrincipalKind.AGENT, "be12-test-maintenance-agent")
        self.evidence_by_asset = {}
        self.builder_scopes = {VERSION.model.scope(), VERSION.scope()}
        self.candidates = ()

    def authenticate(self, evidence):
        if evidence is self.alternative:
            return SecurityContext(CallMode.DELEGATED, self.user, Principal(PrincipalKind.AGENT, "other-agent"), "be12")
        if evidence in self.evidence_by_asset.values():
            return SecurityContext(CallMode.DELEGATED, self.builder, self.builder_agent, "be12-maintenance-test")
        return super().authenticate(evidence)

    def grant(self, principal, request):
        if principal in (self.builder, self.builder_agent):
            if request.action not in {"a4.projection.read", "a4.context.summary", "a123.read", "a6.read",
                                      "b1.read", "b2.read"} or not request.scope <= self.builder_scopes:
                return None
            return Grant(principal, request.action, request.resource, request.scope)
        return super().grant(principal, request)

    def effective_revision(self, evidence, key, digest, iri):
        if self.authenticate(evidence) is not None and self.edition is not None and (key, digest, iri) == self.edition[:3]:
            return self.edition[3]

    def read_approval(self, evidence, reference):
        if self.authenticate(evidence) is not None:
            return self.b2_reviews.get(reference)

    def asset_ids(self, evidence, view):
        return self.candidates if self.authenticate(evidence) is not None else ()

    def add_builder_scope(self, asset_id, row=None):
        self.evidence_by_asset[asset_id] = object()
        self.builder_scopes.add(f"a1/asset/{asset_id}")
        if row is not None:
            self.builder_scopes.update((row.key.scope(), f"{row.key.scope()}/version/{row.revision}",
                                        f"b2/domain/{row.definition.domain}"))


@pytest.fixture(scope="module")
def state():
    security = IsolatedSecurity()
    ev = security.evidence
    identity = dict(identity_provider=security, policy_provider=security)
    access = AccessControl(security, security)
    b1 = B1Service(b1_mysql.MySQLRepository(connect("b1")), **identity)
    semantic = B1Search(b1, annotation_verifier=security)
    b2 = B2Service(b2_mysql.MySQLRepository(connect("b2")), access=access, semantic=semantic)
    notify = lambda key: active[0].maintain_projection(key) if active else None
    active = []
    assets = AssetService(a123_mysql.MySQLRepository(connect("a123")), ProfessionalSources(b1=b1, c1=None, a5=None, b2=b2),
                          directory=security, business_domains=(DOMAIN,), tags=("demo",),
                          projection_changed=notify, **identity)
    approvals = ProfessionalApprovals(B1LifecycleAdapter(b1, reviewer_verifier=security), b2, b2_reviews=security)
    lifecycle = LifecycleService(a6_mysql.MySQLRepository(connect("a6")), assets, approvals,
                                 projection_changed=notify, **identity)
    effective = EffectiveVersions(assets, lifecycle, approvals)
    ordinary = AssociationService(a5_mysql.MySQLRepository(connect("a5")), access=access,
                                  effective_versions=effective, semantic=semantic)
    sources = SearchSources(b1=semantic, b2=b2, effective_versions=effective, access=access, ordinary=ordinary)
    projection = MySQLProjection(connect("a4"))

    def make_service(store=projection):
        return A4Service(assets, lifecycle, b1, approvals, access=access, discovery_scope=security,
                         associations=sources, b2=b2, search_sources=sources, projection=store,
                         projection_evidence=security.evidence_by_asset.get, identity_provider=security,
                         cursor_key=b"be12-isolated-test-cursor-key-only")

    a4 = make_service()
    package, b1_id = register_model(b1, assets, ev)
    key = ProfessionalVersion(ASSET, VERSION.version)
    proof = package["reviews"][-1]
    security.b1_claim = ReviewClaim(key, package["digest"], proof["revision"], proof["created_at"])
    security.add_builder_scope(b1_id)
    lifecycle.activate(ev, b1_id, key, expected_revision=0, reason="BE12 initial inventory")
    started = monotonic()
    assert a4.rebuild_projection((b1_id,)) == {b1_id: "REFRESHED"}
    print(json.dumps({"initial_b1_ms": round((monotonic() - started) * 1000),
                      "b1_documents": len(projection.read((b1_id,))[b1_id][2]["units"])}))
    active.append(a4)
    ids = {"b1": b1_id}
    rows = dict(zip(("ka", "otd", "metric", "rule"), seed(b2, ev, package["digest"])))
    assert tuple(rows.values()) == seed(b2, ev, package["digest"])
    for name, row in rows.items():
        ref = ProfessionalRef(AssetKind(("B2", row.key.kind)), row.key.object_id)
        asset_id = assets.register_asset(ev, ref, responsibility=Responsibility(OWNER))
        security.add_builder_scope(asset_id, row)
        assert a4.refresh_projection(asset_id) == "DRAFT"
        assert projection.read((asset_id,)) == {}
        selector = anchor(row)
        security.b2_reviews[selector] = B2Approval(selector, 1, "isolated-review")
        lifecycle.activate(ev, asset_id, ProfessionalVersion(ref, "1"), expected_revision=0, reason="BE12 test")
        assert projection.read((asset_id,))[asset_id][2]["units"][0]["digest"] == row.digest
        ids[name] = asset_id
    security.candidates = tuple(ids.values())
    link = OrdinaryAssociation(
        kind="RELATED_TO", source=Endpoint(asset_id=ids["ka"], version="1", digest=rows["ka"].digest),
        target=Endpoint(asset_id=b1_id, version=VERSION.version, digest=package["digest"],
                        iri=SC + "priority_level", semantic_kind="DATATYPE_PROPERTY"),
    )
    edge_id = ordinary.add(ev, link)
    return SimpleNamespace(security=security, ev=ev, ids=ids, rows=rows, projection=projection, b1=b1, b2=b2,
                           assets=assets, lifecycle=lifecycle, ordinary=ordinary, a4=a4, package=package,
                           make_service=make_service, edge_id=edge_id, notify_target=active)


def test_fixed_evaluation_and_reopen(state):
    a4 = state.make_service(MySQLProjection(connect("a4")))
    reverse = {key: name for name, key in state.ids.items()}
    actuals, durations, failures, reciprocal = {}, [], [], []
    for case in CASES:
        query = DiscoverQuery(query=case.query.format(sc=SC, **state.ids), **case.options)
        started = monotonic()
        result = a4.discover(state.ev, query)
        duration = round((monotonic() - started) * 1000, 1)
        durations.append(duration)
        labels = [reverse[row["asset_id"]] for row in result["items"]]
        actuals[case.name] = labels
        passed = (result["completeness"] == "COMPLETE" and set(case.expected) <= set(labels[:10])
                  and (not case.top or bool(labels) and labels[0] == case.top)
                  and (bool(case.expected) or labels == []))
        if case.expected:
            reciprocal.append(1 / next((i for i, label in enumerate(labels, 1) if label in case.expected), 10**8))
        if case.unit:
            kind = {"CustomerOrder": "CLASS", "priority_level": "DATATYPE_PROPERTY",
                    "customer_ref": "OBJECT_PROPERTY"}[case.unit]
            item = next((item for item in result["items"] if reverse[item["asset_id"]] == "b1"), {})
            passed &= any(match["reference"].get("iri") == SC + case.unit
                          and match["reference"]["digest"] == state.package["digest"]
                          and match["reference"]["version"] == VERSION.version
                          and match["reference"]["semantic_kind"] == kind
                          for match in item.get("matches", ()))
        if case.edge:
            authority, direction, result_label = case.edge
            passed &= any(link["authority"] == authority and link["direction"] == direction
                          and all(side["digest"] == (
                              state.package["digest"] if side["asset_id"] == state.ids["b1"]
                              else state.rows[reverse[side["asset_id"]]].digest
                          ) for side in (link["source"], link["target"]))
                          for item in result["items"] if reverse[item["asset_id"]] == result_label
                          for link in item["associations"])
        if case.name == "unfiltered ambiguous name":
            passed &= result["ambiguous"]
        if not passed:
            failures.append(case.name)
        print(json.dumps({"case": case.name, "expected": case.expected, "top": case.top, "unit": case.unit,
                          "edge": case.edge, "actual": labels, "pass": passed, "ms": duration}))
    print(json.dumps({"evaluation": len(CASES), "passed": len(CASES) - len(failures),
                      "sample_ms": [min(durations), median(durations), max(durations)],
                      "diagnostic_mrr": round(sum(reciprocal) / len(reciprocal), 3)}))
    assert not failures, failures
    assert actuals["OTD abbreviation"] == actuals["OTD lowercase"] == actuals["OTD full width"]
    assert set(a4.rebuild_projection(tuple(state.ids.values())).values()) == {"UNCHANGED"}


def test_security_cursor_rest_and_exact_reference(state, monkeypatch):
    a4, ev, ids, security = state.a4, state.ev, state.ids, state.security
    query = DiscoverQuery(query="订单履约及时率", limit=1)
    page = a4.discover(ev, query)
    next_query = replace(query, cursor=page["next_cursor"])
    assert a4.discover(ev, next_query)["items"][0]["asset_id"] != page["items"][0]["asset_id"]
    for attempted_ev, attempted_query in ((security.alternative, next_query), (ev, replace(next_query, query="KA"))):
        with pytest.raises(A4Error, match="CURSOR_STALE"):
            a4.discover(attempted_ev, attempted_query)
    candidates = security.candidates
    try:
        security.candidates = tuple(key for key in candidates if key != ids["otd"])
        with pytest.raises(A4Error, match="CURSOR_STALE"):
            a4.discover(ev, next_query)
        with pytest.raises(AuthorizationDenied):
            a4.get_context(ev, ids["otd"])
    finally:
        security.candidates = candidates
    distinct = DiscoverQuery(query="Key Account")
    for principal in (PrincipalKind.USER, PrincipalKind.AGENT):
        security.denied.add((principal, "a4.projection.read", f"a1/asset/{ids['ka']}"))
        result = a4.discover(ev, distinct)
        assert result["status"] == "NO_MATCH" and result["next_cursor"] is None
        security.denied.clear()
    hide = (PrincipalKind.AGENT, "a4.discover", f"a1/asset/{ids['ka']}")
    security.denied.add(hide)
    try:
        assert all(item["asset_id"] != ids["ka"] for item in a4.discover(ev, distinct)["items"])
        hidden_edge = a4.discover(ev, DiscoverQuery(query="priority_level"))
        security.candidates = tuple(key for key in candidates if key != ids["ka"])
        assert a4.discover(ev, DiscoverQuery(query="priority_level")) == hidden_edge
    finally:
        security.denied.clear()
        security.candidates = candidates
    monkeypatch.setitem(app.dependency_overrides, a4_request, lambda: A4Request(a4, ev))
    client = TestClient(app)
    assert set(client.get("/api/a4/assets").json()) == {"items", "next_after"}
    search = client.get("/api/a4/assets", params={"query": "CustomerOrder", "include_related": "false"})
    assert search.status_code == 200
    unit = search.json()["items"][0]["matches"][0]["reference"]
    assert unit["iri"] == SC + "CustomerOrder"
    endpoint = f"/api/a4/assets/{ids['b1']}/context"
    for level in ("SUMMARY", "STANDARD", "EXECUTION_CONTEXT"):
        response = client.get(endpoint, params={"level": level, **{k: v for k, v in unit.items() if v is not None}})
        assert response.status_code == 200 and response.json()["exact_reference"]["iri"] == unit["iri"]
    assert client.get(endpoint, params={k: v for k, v in dict(unit, digest="0" * 64).items() if v is not None}).status_code == 404
    assert client.get("/api/a4/assets", params={"query": "KA", "clues": '"invalid"'}).status_code == 400
    assert client.get("/api/a4/assets", params={"query": "KA", "kind": "C1_RESOURCE"}).status_code == 503
    assert a4.get_context(ev, ids["metric"], level=ContextLevel.EXECUTION_CONTEXT)["execution"]["status"] == "NOT_READY"
    original_read = a4._projection.read

    def revoke_during_read(asset_ids):
        stored = original_read(asset_ids)
        security.denied.add((PrincipalKind.AGENT, "a4.discover", f"a1/asset/{ids['ka']}"))
        return stored

    with monkeypatch.context() as patch:
        patch.setattr(a4._projection, "read", revoke_during_read)
        try:
            with pytest.raises(A4Error, match="UNAVAILABLE"):
                a4.discover(ev, DiscoverQuery(query="KA", include_related=False))
        finally:
            security.denied.clear()


def test_lifecycle_annotation_metadata_and_recovery(state, monkeypatch):
    a4, ev, ids, security, store = state.a4, state.ev, state.ids, state.security, state.projection
    asset_id = ids["metric"]
    asset = state.assets.get_asset(ev, asset_id)
    old = store.read((asset_id,))[asset_id]
    metric = state.rows["metric"]
    amended = state.b2.edit(ev, metric.key, metric.definition.model_copy(update={"name": "隔离新指标版本"}),
                            expected_revision=1)
    assert store.read((asset_id,))[asset_id] == old
    selector = anchor(amended)
    with pytest.raises(AssetError, match="B2_APPROVAL_UNVERIFIED"):
        state.lifecycle.activate(ev, asset_id, ProfessionalVersion(asset.snapshot.ref, "2"),
                                 expected_revision=1, reason="unverified")
    security.b2_reviews[selector] = B2Approval(selector, 2, "isolated-review-v2")
    security.add_builder_scope(asset_id, amended)
    state.lifecycle.activate(ev, asset_id, ProfessionalVersion(asset.snapshot.ref, "2"),
                             expected_revision=1, reason="new version")
    newer = store.read((asset_id,))[asset_id]
    assert newer[0] > old[0] and newer[2]["units"][0]["digest"] == amended.digest
    with pytest.raises(AuthorizationDenied):
        a4.get_context(ev, asset_id, exact=ExactReference("1", metric.digest, 1))
    assert not store.compare_and_set(asset_id, old[0], old[1], old[2])
    state.lifecycle.deactivate(ev, asset_id, expected_revision=2, reason="test inactive")
    assert store.read((asset_id,))[asset_id][1:] == (None, None)
    assert a4.discover(ev, DiscoverQuery(query=asset_id))["status"] == "NO_MATCH"
    state.lifecycle.activate(ev, asset_id, ProfessionalVersion(asset.snapshot.ref, "2"),
                             expected_revision=3, reason="test reactivate")

    def fail(*args):
        raise A4Error("UNAVAILABLE")

    with monkeypatch.context() as patch:
        patch.setattr(store, "compare_and_set", fail)
        state.assets.update_metadata(ev, asset_id, replace(asset.metadata, name="隔离更新目录名", business_domains=(DOMAIN,),
                                                          tags=("demo",)), expected_revision=asset.metadata_revision)
        row = store.read((asset_id,))[asset_id]
        assert row[2]["asset"]["name"] != "隔离更新目录名"
        assert a4.discover(ev, DiscoverQuery(query="隔离更新目录名", domain=DOMAIN, tag="demo"))["items"][0]["asset_id"] == asset_id
        with monkeypatch.context() as source_patch:
            source_patch.setattr(state.assets, "list_assets", fail)
            with pytest.raises(A4Error, match="UNAVAILABLE"):
                a4.discover(ev, DiscoverQuery(query="isolated-indisponible"))
    assert a4.rebuild_projection((asset_id,)) == {asset_id: "REFRESHED"}
    assert store.read((asset_id,))[asset_id][2]["asset"]["name"] == "隔离更新目录名"

    iri = SC + "priority_level"
    changed = state.b1.annotate(ev, VERSION, iri, "隔离客户分层", ("隔离陪测词",), "")
    annotation_probe = DiscoverQuery(query="隔离陪测词", include_related=False)
    assert a4.discover(ev, annotation_probe)["status"] == "NO_MATCH"
    security.edition = (VERSION, state.package["digest"], iri, changed["revision"])
    result = a4.discover(ev, annotation_probe)["items"][0]
    exact = ExactReference(**result["matches"][0]["reference"])
    assert exact.iri == iri and exact.annotation_revision == changed["revision"]
    assert a4.get_context(ev, ids["b1"], exact=exact)["exact_reference"]["iri"] == iri
    assert any(value["annotation_revision"] == exact.annotation_revision
               for value in store.read((ids["b1"],))[ids["b1"]][2]["units"])
    security.edition = None
    assert a4.discover(ev, annotation_probe)["status"] == "NO_MATCH"
    with pytest.raises(AuthorizationDenied):
        a4.get_context(ev, ids["b1"], exact=exact)
    relation_probe = DiscoverQuery(query="priority_level")
    security.denied.add((PrincipalKind.AGENT, "a5.association.read", f"a5/association/{state.edge_id}"))
    try:
        hidden = a4.discover(ev, relation_probe)
        state.ordinary.withdraw(ev, state.edge_id)
        assert a4.discover(ev, relation_probe) == hidden
    finally:
        security.denied.clear()
    result = a4.discover(ev, relation_probe)
    assert all(link["authority"] != "A5/ordinary" for item in result["items"] for link in item["associations"])


def test_projection_concurrent_cas_rollback_and_sql_boundary(state):
    key = "a" * 32
    assert state.projection.compare_and_set(key, None, "a" * 64, {"number": 0})
    barrier = Barrier(2)

    def compete(value):
        store = MySQLProjection(connect("a4"))
        previous = store.read((key,))[key][0]
        barrier.wait(timeout=5)
        return store.compare_and_set(key, previous, str(value) * 64, {"number": value})

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(compete, (1, 2))) == [False, True]
    before = state.projection.read((key,))[key]
    with closing(connect("a4")()) as conn, conn.cursor() as cursor:
        cursor.execute("UPDATE a4_search_projection SET generation=90 WHERE asset_id=%s", (key,))
        conn.rollback()
        with pytest.raises(mysql.connector.Error) as denied:
            cursor.execute("SELECT asset_id FROM a1_asset LIMIT 1")
        assert denied.value.errno == 1142
    assert state.projection.read((key,))[key] == before


def test_real_projection_at_lightweight_scale(state):
    sec, ev = state.security, state.ev
    model = Model("be12-test", "scale")
    version = Version(model, "1.0")
    prefix = "urn:be12:scale:"
    rows = ['@prefix owl: <http://www.w3.org/2002/07/owl#> .',
            '@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .']
    rows.extend(f'<{prefix}unit{number}> a owl:Class ; rdfs:label "Synthetic search unit {number}" .'
                for number in range(360))
    state.b1.register(ev, model, "BE12 Synthetic")
    package = state.b1.import_package(ev, version, (Member("be12-scale.ttl", "\n".join(rows).encode()),))
    state.b1.record_review(ev, version, "APPROVED")
    review = state.b1.read_package(ev, version)["reviews"][-1]
    ref = ProfessionalRef(AssetKind.B1_MODEL, model.model, model.domain)
    asset_id = state.assets.register_asset(ev, ref, responsibility=Responsibility(OWNER))
    key = ProfessionalVersion(ref, version.version)
    sec.add_builder_scope(asset_id)
    sec.builder_scopes.update((model.scope(), version.scope()))
    original_claim, original_ids = sec.b1_claim, sec.candidates
    sec.b1_claim = ReviewClaim(key, package["digest"], review["revision"], review["created_at"])
    old_notify = state.notify_target.pop()
    try:
        state.lifecycle.activate(ev, asset_id, key, expected_revision=0, reason="isolated scale")
        started = monotonic()
        assert state.a4.rebuild_projection((asset_id,)) == {asset_id: "REFRESHED"}
        build_ms = round((monotonic() - started) * 1000, 1)
        stored_units = len(state.projection.read((asset_id,))[asset_id][2]["units"])
        assert stored_units == 361
        sec.candidates = (*original_ids, asset_id)
        timings = []
        for _ in range(6):
            started = monotonic()
            response = state.a4.discover(ev, DiscoverQuery(query=f"{prefix}unit359", kind="B1_MODEL", limit=1))
            timings.append(round((monotonic() - started) * 1000, 1))
            assert response["items"][0]["matches"][0]["reference"]["iri"] == f"{prefix}unit359"
        print(json.dumps({"synthetic_content_rows": stored_units, "rebuild_ms": build_ms,
                          "query_ms": timings, "samples": len(timings)}))
    finally:
        sec.candidates, sec.b1_claim = original_ids, original_claim
        state.notify_target.append(old_notify)
