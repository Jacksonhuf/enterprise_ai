"""Real MySQL checks, enabled only by the disposable BE-11 runner."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from datetime import date
from decimal import Decimal
import os
from threading import Barrier

import mysql.connector
import pytest

from cognitive_platform.domains.a_assets import a123_mysql, a5_mysql, a6_mysql
from cognitive_platform.domains.a_assets.a123_model import AssetError, AssetKind, ProfessionalRef, Responsibility
from cognitive_platform.domains.a_assets.a123_service import AssetService
from cognitive_platform.domains.a_assets.a123_sources import ProfessionalSources
from cognitive_platform.domains.a_assets.a4_model import ContextLevel, DiscoverQuery
from cognitive_platform.domains.a_assets.a4_search import SearchSources
from cognitive_platform.domains.a_assets.a4_service import A4Service
from cognitive_platform.domains.a_assets.a5_associations import AssociationService, Endpoint, OrdinaryAssociation
from cognitive_platform.domains.a_assets.a5_model import A5Error
from cognitive_platform.domains.a_assets.a6_model import ProfessionalVersion
from cognitive_platform.domains.a_assets.a6_service import (
    B1LifecycleAdapter, LifecycleService, ReviewClaim, ReviewDecision, ReviewerAuthorization,
)
from cognitive_platform.domains.a_assets.be11_professional import B2Approval, EffectiveVersions, ProfessionalApprovals
from cognitive_platform.domains.b_cognition import b1_mysql, b2_mysql
from cognitive_platform.domains.b_cognition.b1_model import Member, Version
from cognitive_platform.domains.b_cognition.b1_search import B1Search
from cognitive_platform.domains.b_cognition.b1_service import B1Service
from cognitive_platform.domains.b_cognition.b2_model import B2Error, Key, Term
from cognitive_platform.domains.b_cognition.b2_service import B2Service
from cognitive_platform.domains.g_governance.access_control import AccessControl, Grant
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import CallMode, Principal, PrincipalKind, SecurityContext
from scripts.poc.abc_val.scenario import ASSET, OWNER, SC, TTL, TTL_DIGEST, VERSION, register_model
from scripts.poc.be11.sample import DOMAIN, anchor, seed


pytestmark = pytest.mark.skipif(os.getenv("BE11_DB_RUN") is None, reason="requires the BE-11 isolated runner")


def factory(role):
    run = os.environ["BE11_DB_RUN"]
    database = f"ecp_be11_{run}_{'facts' if role == 'facts' else 'meta'}"
    return lambda: mysql.connector.connect(
        host="127.0.0.1", port=3306, database=database, user=f"be11_{run}_{role}",
        password=os.environ[f"BE11_ROLE_{role.upper()}"], connection_timeout=5, allow_local_infile=False,
    )


class Security:
    def __init__(self):
        self.evidence = object()
        self.user = Principal(PrincipalKind.USER, "demo-steward")
        self.client = Principal(PrincipalKind.AGENT, "demo-agent")
        self.denied = set()
        self.edition = None
        self.b1_claim = None
        self.b2_reviews = {}

    def authenticate(self, evidence):
        if evidence is self.evidence:
            return SecurityContext(CallMode.DELEGATED, self.user, self.client, "be11-isolation")

    def grant(self, principal, request):
        if not self.denied.intersection((principal.kind, request.action, scope) for scope in request.scope):
            return Grant(principal, request.action, request.resource, request.scope)

    def eligible(self, evidence, subject):
        return evidence is self.evidence and subject == OWNER

    def verify(self, claim):
        if claim == self.b1_claim:
            return ReviewerAuthorization(claim, ReviewDecision.ALLOW, "be11-b1-test")

    def effective_revision(self, evidence, key, digest, iri):
        if evidence is self.evidence and self.edition is not None and (key, digest, iri) == self.edition[:3]:
            return self.edition[3]

    def read_approval(self, evidence, reference):
        if evidence is self.evidence:
            return self.b2_reviews.get(reference)

    def asset_ids(self, evidence, view):
        return self.candidates if evidence is self.evidence else ()


@pytest.fixture(scope="module")
def services():
    security = Security()
    evidence = security.evidence
    trusted = dict(identity_provider=security, policy_provider=security)
    access = AccessControl(security, security)
    b1 = B1Service(b1_mysql.MySQLRepository(factory("b1")), **trusted)
    semantic = B1Search(b1, annotation_verifier=security)
    b2 = B2Service(b2_mysql.MySQLRepository(factory("b2")), access=access, semantic=semantic)
    assets = AssetService(a123_mysql.MySQLRepository(factory("a123")), ProfessionalSources(b1=b1, c1=None, a5=None, b2=b2),
                          directory=security, **trusted)
    legacy = B1LifecycleAdapter(b1, reviewer_verifier=security)
    approvals = ProfessionalApprovals(legacy, b2, b2_reviews=security)
    lifecycle = LifecycleService(a6_mysql.MySQLRepository(factory("a6")), assets, approvals, **trusted)
    effective = EffectiveVersions(assets, lifecycle, approvals)
    ordinary = AssociationService(a5_mysql.MySQLRepository(factory("a5")), access=access, effective_versions=effective,
                                  semantic=semantic)
    sources = SearchSources(b1=semantic, b2=b2, effective_versions=effective, access=access, ordinary=ordinary)
    a4 = A4Service(assets, lifecycle, b1, approvals, access=access, discovery_scope=security, associations=sources,
                   b2=b2, search_sources=sources)
    package, model_asset_id = register_model(b1, assets, evidence)
    model_version = ProfessionalVersion(ASSET, VERSION.version)
    review = package["reviews"][-1]
    security.b1_claim = ReviewClaim(model_version, package["digest"], review["revision"], review["created_at"])
    lifecycle.activate(evidence, model_asset_id, model_version, expected_revision=0, reason="BE11 DEMO")
    return security, b1, b2, assets, lifecycle, effective, ordinary, a4, package, model_asset_id


def test_be11_end_to_end_with_isolated_test_proofs(services):
    security, b1, b2, assets, lifecycle, effective, ordinary, a4, package, model_asset_id = services
    evidence = security.evidence
    assert len(package["members"]) == 1 and package["members"][0][2] == TTL_DIGEST
    ka, otd, metric, rule = seed(b2, evidence, package["digest"])
    assert seed(b2, evidence, package["digest"]) == (ka, otd, metric, rule)
    assert [r.key for r in b2.list(evidence, "TERM", (DOMAIN,), text="key account")[0]] == [ka.key]
    assert b2.search_terms(evidence, (DOMAIN,), text="key account")[0][0]["matched_fields"] == ("aliases",)
    assert not b2.list(evidence, "TERM", (DOMAIN,), text="战略等级")[0]
    assert (metric.validation, rule.validation, metric.readiness, ka.validation) == (
        "STATIC_PASSED", "STATIC_PASSED", "NOT_READY", "KNOWLEDGE_ONLY")

    duplicate = Key(kind="TERM", object_id="be11-term-duplicate")
    term = Term(name="KA", domain=DOMAIN, definition="DEMO duplicate", designation="DEMO")
    assert b2.term_conflicts(evidence, duplicate, term)[0][0] == ka.key
    with pytest.raises(B2Error, match="TERM_CONFLICT"):
        b2.create(evidence, duplicate, term)
    b2.create(evidence, duplicate, term, confirm_conflicts=True)
    isolated = Key(kind="TERM", object_id="be11-hidden-lookup")
    security.denied.add((PrincipalKind.AGENT, "b2.read", ka.key.scope()))
    assert b2.term_conflicts(evidence, isolated, term.model_copy(update={"name": "重点客户"})) == ()
    assert [r.key for r in b2.list(evidence, "TERM", (DOMAIN,), text="KA")[0]] == [duplicate]
    security.denied.clear()

    ids = {}
    for row in (ka, otd, metric, rule):
        ref = ProfessionalRef(AssetKind(("B2", row.key.kind)), row.key.object_id)
        assert assets.find_by_professional_ref(evidence, ref) is None
        with pytest.raises(AssetError, match="OWNER_REQUIRED"):
            assets.register_asset(evidence, ref)
        asset_id = assets.register_asset(evidence, ref, responsibility=Responsibility(OWNER))
        assert assets.register_asset(evidence, ref) == asset_id
        assert assets.get_asset(evidence, asset_id).metadata.cognition_categories == ("B2",)
        version = ProfessionalVersion(ref, "1")
        with pytest.raises(AssetError, match="B2_APPROVAL_UNVERIFIED"):
            lifecycle.activate(evidence, asset_id, version, expected_revision=0, reason="unverified")
        reference = anchor(row)
        security.b2_reviews[reference] = B2Approval(reference, 1, "be11-b2-test")
        lifecycle.activate(evidence, asset_id, version, expected_revision=0, reason="DEMO")
        ids[row.key] = asset_id

    ka_id, metric_id = ids[ka.key], ids[metric.key]
    security.candidates = (model_asset_id, *ids.values())
    assert [item["asset_id"] for item in a4.discover(evidence, DiscoverQuery(kind="B2_METRIC"))["items"]] == [metric_id]
    context = a4.get_context(evidence, metric_id, level=ContextLevel.EXECUTION_CONTEXT)
    assert context["asset"]["version"]["professional_version"] == "1"
    assert context["execution"]["status"] == "NOT_READY"
    amended = b2.edit(evidence, metric.key, metric.definition.model_copy(update={"formula": "DEMO 修订"}), expected_revision=1)
    assert amended.revision == 2 and b2.get(evidence, metric.key, revision=1) == metric
    assert lifecycle.get_lifecycle(evidence, metric_id).version.key.version == "1"
    stored_asset = assets.get_asset(evidence, metric_id)
    rollback_ref = ProfessionalRef(AssetKind.B2_METRIC, "be11-rollback-test")
    rollback_row = replace(stored_asset, asset_id="f" * 32, snapshot=replace(stored_asset.snapshot, ref=rollback_ref))
    with pytest.raises(RuntimeError, match="registration rollback"):
        with a123_mysql.MySQLRepository(factory("a123")).transaction() as store:
            store.insert(rollback_row, store.history(metric_id, 0, 1)[0])
            raise RuntimeError("registration rollback")
    assert assets.find_by_professional_ref(evidence, rollback_ref) is None
    with pytest.raises(AssetError, match="VERSION_INCOMPATIBLE"):
        lifecycle.resolve_effective(evidence, metric_id)
    projection = a4.search_projection(evidence, metric_id)
    assert any(section["kind"] == "FORMULA" for section in projection["units"][0]["sections"])
    assert any(link["target_asset_id"] == ka_id for link in projection["relationships"])

    link = OrdinaryAssociation(kind="RELATED_TO", source=Endpoint(asset_id=ka_id, version="1", digest=ka.digest),
                               target=Endpoint(asset_id=model_asset_id, version=VERSION.version, digest=package["digest"],
                                               iri=SC + "priority_level", semantic_kind="DATATYPE_PROPERTY"))
    edge_id = ordinary.add(evidence, link)
    assert ordinary.add(evidence, link) == edge_id
    assert ordinary.outgoing(evidence, ka_id) == (link,)
    assert any(item.get("authority") == "A5/ordinary" for item in a4.search_projection(evidence, ka_id)["relationships"])
    with pytest.raises(AuthorizationDenied):
        ordinary.add(evidence, link.model_copy(update={"target": link.target.model_copy(update={"iri": SC + "typo"})}))
    security.denied.add((PrincipalKind.AGENT, "a123.read", f"a1/asset/{model_asset_id}"))
    assert ordinary.outgoing(evidence, ka_id) == ()
    security.denied.clear()
    alternate = Version(VERSION.model, "1.1.1")
    b1.import_package(evidence, alternate, (Member(TTL.name, TTL.read_bytes()),))
    b1.record_review(evidence, alternate, "APPROVED")
    alternate_package = b1.read_package(evidence, alternate)
    alternate_review = alternate_package["reviews"][-1]
    alt_key = ProfessionalVersion(ASSET, alternate.version)
    original_claim = security.b1_claim
    security.b1_claim = ReviewClaim(alt_key, alternate_package["digest"], alternate_review["revision"],
                                    alternate_review["created_at"])
    lifecycle.activate(evidence, model_asset_id, alt_key, expected_revision=1, reason="DEMO version drift")
    assert ordinary.outgoing(evidence, ka_id) == ()
    ordinary.withdraw(evidence, edge_id)
    security.b1_claim = original_claim
    lifecycle.activate(evidence, model_asset_id, original_claim.key, expected_revision=2, reason="DEMO explicit activation")
    assert ordinary.outgoing(evidence, ka_id) == ()
    with pytest.raises(A5Error, match="WRITE_CONFLICT"):
        ordinary.add(evidence, link)
    lifecycle.deactivate(evidence, ka_id, expected_revision=1, reason="DEMO stop")
    with pytest.raises(AuthorizationDenied):
        a4.search_projection(evidence, ka_id)
    assert len(lifecycle.history(evidence, ka_id)) == 2
    del security.b2_reviews[anchor(metric)]
    assert not a4.discover(evidence, DiscoverQuery(kind="B2_METRIC"))["items"]


def test_be11_b1_verified_annotation_and_exact_iri(services):
    security, b1, _, _, _, _, _, a4, package, asset_id = services
    evidence = security.evidence
    digest = package["digest"]
    iri = SC + "actual_delivery_date"
    page = lambda: a4.search_projection(evidence, asset_id, after=SC + "actual_delivery_dat", limit=1)
    before = page()["units"][0]
    assert before["unit"]["iri"] == iri and before["unit"]["source"] == "B1/TTL"
    assert before["annotation_revision"] is None
    assert b1.annotate(evidence, VERSION, iri, "DEMO approved", (), "")["revision"] == 1
    assert b1.annotate(evidence, VERSION, iri, "DEMO draft", (), "")["revision"] == 2
    assert page()["units"][0] == before
    security.edition = (VERSION, digest, iri, 1)
    approved = page()["units"][0]
    assert approved["annotation_revision"] == 1
    assert {part["source"] for part in approved["sections"]} == {"B1/TTL.labels", "B1/annotation.name"}
    assert page()["units"][0] == approved
    another = b1.import_package(evidence, Version(VERSION.model, "1.1.2"), (Member(TTL.name, TTL.read_bytes()),))
    unit, _ = B1Search(b1, annotation_verifier=security).page(
        evidence, another["key"], another["digest"], label="DEMO", after=SC + "actual_delivery_dat", limit=1,
    )
    assert unit[0].unit.iri == iri and unit[0].annotation_revision is None
    security.edition = (VERSION, digest, iri, 2)
    assert page()["units"][0]["annotation_revision"] == 2
    security.edition = None
    assert page()["units"][0] == before
    assert page()["next_after"] == iri
    assert b1.read_package(evidence, VERSION)["members"] == package["members"]


def test_be11_mysql_concurrency_rollback_history_and_scope(services):
    security, _, b2, _, _, _, _, _, _, _ = services
    evidence = security.evidence
    key = Key(kind="TERM", object_id="be11-concurrency")
    definition = Term(name="并发样板", domain=DOMAIN, definition="DEMO", designation="TEST")
    initial = b2.create(evidence, key, definition)
    barrier = Barrier(2)

    def edit(number):
        barrier.wait(timeout=6)
        try:
            return b2.edit(evidence, key, definition.model_copy(update={"definition": f"DEMO {number}"}),
                           expected_revision=initial.revision).revision
        except B2Error as error:
            return error.code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert set(pool.map(edit, (1, 2))) == {2, "WRITE_CONFLICT"}
    assert b2.get(evidence, key, revision=1) == initial
    assert b2.get(evidence, key).revision == 2
    repo = b2_mysql.MySQLRepository(factory("b2"))
    with pytest.raises(RuntimeError, match="failed after insert"):
        with repo.transaction() as store:
            current = store.get(key, lock=True)
            store.append(replace(current, revision=3))
            raise RuntimeError("failed after insert")
    assert b2.get(evidence, key).revision == 2
    with pytest.raises(AuthorizationDenied):
        b2.get(evidence, key, revision=3)
    for role, sql in (("b2", "SELECT asset_id FROM a1_asset"), ("a123", "SELECT object_id FROM b2_object"),
                      ("facts", "UPDATE customers SET priority_level = priority_level WHERE 1 = 0")):
        with closing(factory(role)()) as connection, connection.cursor() as cursor:
            with pytest.raises(mysql.connector.Error) as error:
                cursor.execute(sql)
            assert error.value.errno in (1142, 1143)


def test_be11_demo_expected_results_from_isolated_facts():
    # Read back the fixed fixture for an independent oracle. This is neither a B2
    # execution path nor an application-accessible alternative to C2.
    with closing(factory("facts")()) as connection, connection.cursor() as cursor:
        cursor.execute("SELECT customer_id, priority_level FROM customers")
        tiers = dict(cursor.fetchall())
        cursor.execute("SELECT order_id, customer_id FROM customer_orders")
        orders = dict(cursor.fetchall())
        cursor.execute("SELECT order_id, commitment_id, commitment_version, committed_date, actual_delivery_date "
                       "FROM atp_commitments")
        newest = {}
        for order_id, identity, version, promised, actual in cursor.fetchall():
            record = (version, identity, promised, actual)
            if order_id not in newest or record[:2] > newest[order_id][:2]:
                newest[order_id] = record
    assert newest["SO1002"][1] == "BE11-002-B"

    def results(start, end, tier, allowed):
        counts = [0, 0]
        flags = {}
        for order_id in allowed:
            if tiers[orders[order_id]] != tier:
                continue
            _, _, promised, actual = newest[order_id]
            if promised is None:
                flags[order_id] = "UNDETERMINED"
            elif not start <= promised < end:
                flags[order_id] = "NOT_APPLICABLE"
            elif actual is None:
                flags[order_id] = "UNDETERMINED"
            else:
                counts[1] += 1
                counts[0] += actual <= promised
                flags[order_id] = "ABNORMAL" if actual > promised else "NORMAL"
        return ((Decimal(100) * counts[0] / counts[1]).quantize(Decimal("0.01"))
                if counts[1] else None), flags

    april, may, june = date(2026, 4, 1), date(2026, 5, 1), date(2026, 6, 1)
    assert results(april, may, "Key", {"SO1002", "BE11-SO-05"}) == (
        Decimal("100.00"), {"SO1002": "NORMAL", "BE11-SO-05": "NOT_APPLICABLE"})
    assert results(may, june, "Key", {"SO1002", "BE11-SO-05"}) == (
        Decimal("0.00"), {"SO1002": "NOT_APPLICABLE", "BE11-SO-05": "ABNORMAL"})
    assert results(april, may, "VIP", {"SO1001"}) == (None, {"SO1001": "UNDETERMINED"})
    assert results(april, may, "Standard", {"SO1004"}) == (None, {"SO1004": "NOT_APPLICABLE"})
    assert results(april, may, "Standard", {"SO1003", "SO1004"})[0] == Decimal("0.00")
    assert results(may, june, "Standard", {"SO1004"}) == (Decimal("100.00"), {"SO1004": "NORMAL"})
