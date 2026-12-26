"""Explicit, opt-in P3 MySQL exercise. No credentials, schema operations or default pytest writes."""

from datetime import UTC, datetime, timedelta
from hashlib import sha256
import os
import re
from secrets import token_hex

from fastapi.testclient import TestClient

from cognitive_platform.abc_provider import AbcConnections, B2Dependencies, build_abc_providers
from cognitive_platform.composition import TrustedHttpRuntime, compose_api
from cognitive_platform.domains.a_assets.a123_model import AssetKind
from cognitive_platform.domains.a_assets.be11_professional import B2Approval
from cognitive_platform.domains.b_cognition.b2_model import B2Reference
from cognitive_platform.domains.b_cognition.b2_reviews import ReviewGrant
from cognitive_platform.domains.b_cognition.term_reviews import MySQLTermReviews
from cognitive_platform.domains.c_resources.c2_model import Limits
from cognitive_platform.domains.g_governance.access_control import Grant
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import CallMode, SecurityContext
from cognitive_platform.term_workbench import TermWorkbenchDependencies


def digest(value):
    return sha256(value.encode()).hexdigest()


class LocalHost:
    """Only present inside this test process, with an authenticated local operator."""

    def __init__(self, operator, tenant):
        self.operator, self.tenant = operator, tenant
        self.denied = set()
        self.events = []

    def authenticate(self, evidence):
        if self.operator.authenticate(evidence) is not None:
            return SecurityContext(CallMode.DIRECT, self.operator.user, source="P3-local-operator")

    def grant(self, principal, request):
        allowed = {
            "b1.read", "a1.read", "a123.read", "a3.assign", "a1.register", "a6.read", "a6.history",
            "a6.activate", "a6.deactivate", "draft.read", "draft.save", "draft.publish", "draft.revise",
            "draft.create", "draft.formal.read", "draft.reference", "b2.list", "b2.read", "b2.check_conflicts",
            "b2.edit", "b2.create", "b2.review", "b2.withdraw_review",
        }
        if (principal != self.operator.user or request.action not in allowed or request.action in self.denied
                or self.authenticate(self.operator.evidence) is None):
            return None
        if request.action.startswith("draft.") and "tenant/" + self.tenant not in request.scope:
            return None
        if any(s.startswith("b2/domain/") and s != "b2/domain/" + self.tenant for s in request.scope):
            return None
        return Grant(principal, request.action, request.resource, request.scope)

    def grant_for(self, evidence, reference):
        if not self.authenticate(evidence) or reference.kind != "TERM":
            raise AuthorizationDenied()
        now = datetime.now(UTC)
        return ReviewGrant(reference=reference, reviewer=digest(self.operator.user.subject),
                           client=digest(self.operator.app.subject), client_kind="application",
                           scope=digest(self.tenant + "/" + reference.digest), issued=now,
                           deadline=now + timedelta(minutes=5), expires=now + timedelta(days=1))

    def authorized(self, evidence, grant, decision):
        expected = self.grant_for(evidence, grant.reference)
        return (grant.reviewer == expected.reviewer and grant.client == expected.client
                and grant.client_kind == expected.client_kind and grant.scope == expected.scope
                and decision.evidence_ref == grant.reference.digest and decision.outcome == "APPROVED")

    def eligible(self, evidence, subject):
        return self.authenticate(evidence) is not None and subject == self.operator.owner


def unused(*args, **kwargs):
    raise AuthorizationDenied()


def exercise(connect, operator, verifier, subject, tenant, phase):
    if not __debug__ or not re.fullmatch(r"p3-test-[0-9a-f]{16}", tenant):
        raise ValueError("Use a fresh isolated P3 tenant with assertions enabled")
    for role in ("b2", "a6", "a123", "b1"):
        with connect(role) as db, db.cursor() as cursor:
            cursor.execute("SELECT DATABASE(),CURRENT_USER(),CURRENT_ROLE(),LEFT(SHA2(@@server_uuid,256),12)")
            assert cursor.fetchone() == ("cognitive_platform_metadata", f"t04r1_{role}@127.0.0.1",
                                         "NONE", "6b9d0cbbf615")

    host = LocalHost(operator, tenant)
    evidence = operator.evidence
    credentials = dict(identity_provider=host, policy_provider=host)

    def b2():
        return connect("b2")

    reviews = MySQLTermReviews(b2, authorized=host.authorized, approval=B2Approval, **credentials)
    providers = build_abc_providers(
        connections=AbcConnections(lambda: connect("a123"), unused, unused, lambda: connect("a6"),
                                   lambda: connect("b1"), unused, unused),
        reviewer_verifier=verifier, b2=B2Dependencies(b2, reviews), responsibility_directory=host,
        term_workbench=TermWorkbenchDependencies(b2, lambda _: tenant, lambda *_: "P3", host.events.append,
                                                 grant_for=host.grant_for),
        c2_limits=Limits(1, 1, 1024, 1, 1), discovery_scope=type("Scope", (), {"asset_ids": unused})(),
        structure_reader=type("Reader", (), {"read": unused})(),
        resource_readiness=type("Ready", (), {"resource": unused})(),
        deployment_resolver=type("Resolver", (), {"resolve": unused})(),
        confirmation_authority=type("Confirmation", (), {"verify": unused})(),
        scope_authority=type("Authority", (), {"resolve": unused})(),
        audit_port=type("Audit", (), {"record": unused})(), **credentials)
    session = token_hex(24)
    runtime = TrustedHttpRuntime(lambda _: None, lambda value: evidence if value == session else None)
    result = dict(phase=phase, pid=os.getpid(), tenant=tenant)
    with TestClient(compose_api(providers, runtime)) as client:
        def post(action, body, key=None, status=200):
            headers = {"Authorization": "Bearer " + session}
            if key:
                headers["Idempotency-Key"] = key
            response = client.post("/api/b2/workbench/terms/" + action, json=body, headers=headers)
            assert response.status_code == status, (action, response.status_code, response.json().get("error"))
            return response.json()

        query = dict(domain=tenant)
        source = dict(kind="OBJECT")
        old, new = tenant + "-one", tenant + "-two"
        form = dict(kind="B2_TERM", **query, subject=subject, name_source=source)
        if phase == "save":
            assert post("drafts", query)["total"] == post("search", query)["total"] == 0
            names = post("name-candidates", dict(**query, subject=subject, limit=100))
            assert any(item["name_source"] == source for item in names["items"])
            saved = post("save", dict(form, aliases=[old]), "save1")
            assert saved["check_status"] == "CHECKED" and saved["conflicts"] == []
            return dict(result, draft=saved["draft_id"], revision=saved["draft_revision"])

        if phase == "publish":
            row, = post("drafts", query)["items"]
            first = post("read", dict(draft_id=row["draft_id"]))
            assert first["definition"] == "" and first["aliases"] == [old]
            body = dict(draft_id=first["draft_id"], expected_draft_revision=1)
            host.denied.add("b2.review")
            post("publish", body, "denied", 403)
            host.denied.clear()
            assert post("search", query)["total"] == 0
            published = post("publish", body, "publish1")
            assert published["revision"] == 1 and published == post("publish", body, "publish1")
            return dict(result, asset=published["asset_id"], revision=1, denied_review_blocked=True)

        if phase == "edit":
            row, = post("search", dict(query, query=old))["items"]
            saved = post("save", dict(form, base=row["base"], aliases=[new], definition="P3 persistence"), "save2")
            assert post("search", dict(query, query=old))["total"] == 1
            second = post("publish", dict(draft_id=saved["draft_id"], expected_draft_revision=1), "publish2")
            assert second["asset_id"] == row["base"]["asset_id"] and second["revision"] == 2
            return dict(result, asset=second["asset_id"], revision=2)

        if phase not in ("withdraw", "stop", "verify"):
            raise ValueError("Unknown phase")
        with b2() as db, db.cursor() as cursor:
            cursor.execute("SELECT object_id,current_revision FROM b2_object WHERE kind='TERM' AND domain_key=%s",
                           (tenant,))
            (uid, revision), = cursor.fetchall()
            assert revision == 2
            cursor.execute("SELECT asset_id FROM b_workbench_draft WHERE tenant_id=%s", (tenant,))
            assets = cursor.fetchall()
            assert len(assets) == 2 and assets[0] == assets[1]
            asset_id = assets[0][0]
            cursor.execute("SELECT digest FROM b2_version WHERE kind='TERM' AND object_id=%s AND revision=2", (uid,))
            reference = B2Reference(kind="TERM", object_id=uid, revision=2, digest=cursor.fetchone()[0])
        ref = providers.assets.get_asset(evidence, asset_id).snapshot.ref
        assert ref.kind == AssetKind.B2_TERM and ref.object_id == uid
        if phase == "withdraw":
            assert post("search", dict(query, query=old))["total"] == 0
            row, = post("search", dict(query, query=new))["items"]
            assert post("read", row["base"])["definition"] == "P3 persistence"
            history = post("versions", dict(asset_id=asset_id))["items"]
            assert [item["display_status"] for item in history] == ["INACTIVE", "EFFECTIVE"]
            assert reviews.read_approval(evidence, reference).revision == 1
            host.denied.add("b2.withdraw_review")
            try:
                reviews.withdraw(evidence, reference)
            except AuthorizationDenied:
                pass
            else:
                raise AssertionError("Unauthorized withdrawal")
            host.denied.clear()
            assert reviews.withdraw(evidence, reference).revision == 2
        assert reviews.read_approval(evidence, reference) is None
        assert post("search", query)["total"] == 0
        if phase == "stop":
            lifecycle = providers.resolve_effective.__self__
            lifecycle.deactivate(evidence, asset_id, expected_revision=2, reason="P3 local verification completed")
        if phase != "withdraw":
            history = post("versions", dict(asset_id=asset_id))["items"]
            assert [item["display_status"] for item in history] == ["INACTIVE", "INACTIVE"]
            assert post("drafts", query)["total"] == 0
        return dict(result, asset=asset_id, effective=0, withdrawn=True, stopped=phase != "withdraw")
