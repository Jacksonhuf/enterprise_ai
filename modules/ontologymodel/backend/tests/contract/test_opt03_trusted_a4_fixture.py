"""OPT-03-02 L1. Every case is TEST_FIXTURE using opaque credentials and in-memory data."""

from dataclasses import dataclass, replace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from backend.tests.fixtures.int02_provider import KEY, OfflineScene
from cognitive_platform.composition import TrustedHttpRuntime, compose_api
from cognitive_platform.domains.a_assets.a4_model import View
from cognitive_platform.domains.a_assets.a6_service import ReviewDecision, ReviewerAuthorization
from cognitive_platform.domains.b_cognition.b1_model import Model, Version
from cognitive_platform.domains.g_governance.access_control import Grant
from cognitive_platform.main import app as default_app
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import CallMode, Principal, PrincipalKind, SecurityContext


FIRST, SECOND = KEY.asset_id, "b" * 32
CATALOG = "/api/a4/assets"
CONTEXT = f"{CATALOG}/{FIRST}/context"
USER, APPLICATION, AGENT = PrincipalKind.USER, PrincipalKind.APPLICATION, PrincipalKind.AGENT
VIEW_SCOPE = "a4/catalog/consumer"


def principal(kind, tenant, subject):
    return Principal(kind, f"{tenant}/{subject}")


NORTH_USER = principal(USER, "north", "operator")
SOUTH_USER = principal(USER, "south", "operator")
NORTH_APP = principal(APPLICATION, "north", "selector")
NORTH_AGENT = principal(AGENT, "north", "assistant")


@dataclass(frozen=True)
class Claims:
    tenant: str = "north"
    user: str = "operator"
    client: Principal | None = None
    issuer: str = "fixture-issuer"
    audience: str = "fixture-a4"
    expired: bool = False
    kind: PrincipalKind = USER


@dataclass(frozen=True, repr=False)
class Evidence:
    credential: str
    seal: object


class FixtureAuthority:
    """Explicit grants and delegations for synthetic subjects and ranges."""

    def __init__(self, version):
        ref = version.key.ref
        self.model = Model(ref.domain, ref.object_id)
        self.credentials = {
            "direct": Claims(),
            "application": Claims(client=NORTH_APP),
            "agent": Claims(client=NORTH_AGENT),
            "other-tenant": Claims(tenant="south"),
        }
        self.delegations = {(NORTH_USER, NORTH_APP), (NORTH_USER, NORTH_AGENT)}
        self.candidates = {"north": (FIRST,), "south": ()}
        self.revoked = set()
        self.seal = object()
        self.delivered = []
        self.grants = {}
        for subject in (NORTH_USER, NORTH_APP, NORTH_AGENT, SOUTH_USER):
            self.add_scope(subject, "a4.discover", "a4.catalog", VIEW_SCOPE)
        for subject in (NORTH_USER, NORTH_APP, NORTH_AGENT):
            self.allow_asset(subject, FIRST, self.model, version.key.version)

    def add_scope(self, subject, action, resource, scope):
        self.grants.setdefault((subject, action, resource), set()).add(scope)

    def allow_asset(self, subject, asset_id, model, version):
        for action, resource, scope in (
            ("a4.discover", "a4.catalog", asset_scope(asset_id)),
            ("a4.context.summary", "a4.asset", asset_scope(asset_id)),
            ("a4.context.standard", "a4.asset", asset_scope(asset_id)),
            ("a4.projection.read", "a4.asset", asset_scope(asset_id)),
            ("a123.read", "a123.asset", asset_scope(asset_id)),
            ("a6.read", "a6.lifecycle", asset_scope(asset_id)),
            ("b1.read", "b1.model", model.scope()),
            ("b1.read", "b1.version", Version(model, version).scope()),
        ):
            self.add_scope(subject, action, resource, scope)

    def request_evidence(self, request):
        headers = request.headers.getlist("authorization")
        if len(headers) != 1 or not headers[0].startswith("Bearer "):
            return None
        evidence = Evidence(headers[0].removeprefix("Bearer "), self.seal)
        if self.authenticate(evidence) is None:
            return None
        self.delivered.append(evidence)
        return evidence

    def authenticate(self, evidence):
        if type(evidence) is not Evidence or evidence.seal is not self.seal:
            return None
        claims = self.credentials.get(evidence.credential)
        if (claims is None or evidence.credential in self.revoked or claims.expired
                or claims.issuer != "fixture-issuer" or claims.audience != "fixture-a4"
                or claims.tenant not in self.candidates or not claims.user or claims.kind is not USER):
            return None
        user = principal(USER, claims.tenant, claims.user)
        if claims.client is not None and (user, claims.client) not in self.delegations:
            return None
        mode = CallMode.DIRECT if claims.client is None else CallMode.DELEGATED
        return SecurityContext(mode, user, claims.client, "TEST_FIXTURE")

    def grant(self, subject, request):
        scope = self.grants.get((subject, request.action, request.resource))
        return Grant(subject, request.action, request.resource, frozenset(scope)) if scope else None

    def asset_ids(self, evidence, view):
        if self.authenticate(evidence) is None or view is not View.CONSUMER:
            raise AuthorizationDenied()
        return self.candidates[self.credentials[evidence.credential].tenant]


def asset_scope(asset_id):
    return f"a1/asset/{asset_id}"


def bearer(credential="direct"):
    return {"Authorization": f"Bearer {credential}"}


def visible_ids(response):
    assert response.status_code == 200
    return [item["asset_id"] for item in response.json()["items"]]


def assert_error(response, status, code):
    assert response.status_code == status
    assert response.json() == {"error": {"code": code}}
    assert response.headers["cache-control"] == "no-store"


@pytest.fixture
def scene():
    return OfflineScene()


@pytest.fixture
def authority(scene):
    return FixtureAuthority(scene.version)


@pytest.fixture
def reviewer():
    return Mock(verify=Mock(side_effect=lambda claim: ReviewerAuthorization(claim, ReviewDecision.ALLOW, "review-1")))


@pytest.fixture
def client(scene, authority, reviewer):
    providers = scene.build(identity_provider=authority, policy_provider=authority,
                            discovery_scope=authority, reviewer_verifier=reviewer)
    runtime = TrustedHttpRuntime(a4_evidence=authority.request_evidence, verify_bearer=lambda _: None)
    with TestClient(compose_api(providers, runtime)) as client:
        yield client


@pytest.mark.parametrize("credential", ["direct", "application", "agent"])
def test_authorized_principals_discover_and_read(client, scene, reviewer, credential):
    assert visible_ids(client.get(CATALOG, headers=bearer(credential))) == [FIRST]
    response = client.get(CONTEXT, params={"level": "STANDARD"}, headers=bearer(credential))
    assert response.status_code == 200
    assert response.json()["professional"]["package_digest"] == scene.version.digest
    claim = reviewer.verify.call_args.args[0]
    assert (claim.key, claim.digest, claim.revision, claim.reviewed_at) == (
        scene.version.key, scene.version.digest, 1, scene.reviews[-1]["created_at"],
    )


@pytest.mark.parametrize(
    "overrides",
    [
        pytest.param({"issuer": "wrong"}, id="wrong-issuer"),
        pytest.param({"audience": "wrong"}, id="wrong-audience"),
        pytest.param({"tenant": "unknown"}, id="wrong-tenant"),
        pytest.param({"user": ""}, id="incomplete-user"),
        pytest.param({"kind": PrincipalKind.SERVICE}, id="service-account"),
        pytest.param({"expired": True}, id="expired"),
        pytest.param({"client": principal(APPLICATION, "south", "selector")}, id="foreign-application"),
        pytest.param({"user": "different", "client": NORTH_AGENT}, id="agent-user-mismatch"),
    ],
)
def test_untrusted_claims_never_reach_a4(client, authority, reviewer, overrides):
    authority.credentials["untrusted"] = Claims(**overrides)
    for path in (CATALOG, CONTEXT):
        assert_error(client.get(path, headers=bearer("untrusted")), 503, "UNAVAILABLE")
    assert authority.delivered == []
    reviewer.verify.assert_not_called()


@pytest.mark.parametrize(
    "headers",
    [
        pytest.param({}, id="missing"),
        pytest.param(bearer("unknown"), id="unknown"),
        pytest.param([("Authorization", "Bearer direct"), ("Authorization", "Bearer agent")], id="duplicate"),
        pytest.param({"X-Tenant": "north", "X-User": "operator", "X-Application": "selector",
                      "X-Scopes": VIEW_SCOPE}, id="self-asserted"),
    ],
)
def test_rejects_missing_or_invalid_credentials(client, headers):
    for path in (CATALOG, CONTEXT):
        assert_error(client.get(path, headers=headers), 503, "UNAVAILABLE")


@pytest.mark.parametrize(
    ("credential", "subject", "fault"),
    [
        pytest.param("direct", NORTH_USER, "action", id="wrong-action"),
        pytest.param("direct", NORTH_USER, "resource", id="wrong-resource"),
        pytest.param("direct", NORTH_USER, "scope", id="wrong-range"),
        pytest.param("application", NORTH_USER, "deny", id="user-denied"),
        pytest.param("application", NORTH_APP, "deny", id="application-denied"),
        pytest.param("agent", NORTH_AGENT, "deny", id="agent-denied"),
    ],
)
def test_grants_must_cover_both_principals_and_exact_request(client, authority, monkeypatch, credential, subject, fault):
    def grant(request_subject, request):
        if request_subject == subject and request.action == "a4.context.summary":
            return {
                "action": Grant(subject, "asset.context.read", request.resource, request.scope),
                "resource": Grant(subject, request.action, "a4.catalog", request.scope),
                "scope": Grant(subject, request.action, request.resource, frozenset({asset_scope(SECOND)})),
                "deny": None,
            }[fault]
        return original(request_subject, request)

    original = authority.grant
    assert client.get(CONTEXT, headers=bearer(credential)).status_code == 200
    monkeypatch.setattr(authority, "grant", grant)
    assert_error(client.get(CONTEXT, headers=bearer(credential)), 404, "NOT_FOUND")


def test_public_action_does_not_grant_internal_reads(client, authority):
    authority.add_scope(NORTH_USER, "asset.context.read", "a4.asset", asset_scope(FIRST))
    del authority.grants[NORTH_USER, "b1.read", "b1.version"]
    assert_error(client.get(CONTEXT, params={"level": "STANDARD"}, headers=bearer()), 404, "NOT_FOUND")


def test_tenant_and_candidate_selection_ignore_client_identity_headers(client, authority):
    authority.candidates["south"] = (FIRST,)
    headers = {**bearer("other-tenant"), "X-Tenant": "north", "X-User": "operator",
               "X-Application": "selector", "X-Scopes": asset_scope(FIRST)}
    assert visible_ids(client.get(CATALOG, headers=headers)) == []
    response = client.get(CONTEXT, headers=headers)
    assert_error(response, 404, "NOT_FOUND")
    assert response.json() == client.get(f"{CATALOG}/{SECOND}/context", headers=headers).json()
    assert_error(client.get(CATALOG, params={"tenant": "north"}, headers=headers), 400, "INVALID_REQUEST")


def test_empty_and_unlisted_candidates_conceal_context(client, authority):
    authority.candidates["north"] = ()
    assert visible_ids(client.get(CATALOG, headers=bearer())) == []
    assert_error(client.get(CONTEXT, headers=bearer()), 404, "NOT_FOUND")


@pytest.mark.parametrize(
    "candidates",
    [pytest.param(tuple(f"{i:032x}" for i in range(33)), id="33-candidates"),
     pytest.param((FIRST, "invalid-id"), id="invalid-id")],
)
def test_rejects_invalid_candidate_source_results(client, authority, candidates):
    authority.candidates["north"] = candidates
    for path in (CATALOG, CONTEXT):
        assert_error(client.get(path, headers=bearer()), 503, "UNAVAILABLE")


def test_pagination_rechecks_current_catalog_and_scope(client, authority, scene):
    original = scene.assets.assets[FIRST]
    model = Model(authority.model.domain, "second-orders")
    ref = replace(scene.version.key.ref, object_id=model.model)
    scene.assets.assets[SECOND] = replace(original, asset_id=SECOND, snapshot=replace(original.snapshot, ref=ref))
    event = scene.lifecycle.latest(FIRST)
    version = replace(scene.version, asset_id=SECOND, key=replace(scene.version.key, ref=ref))
    scene.lifecycle.append(replace(event, version=version))
    lookup_model = scene.b1.model.side_effect
    lookup_version = scene.b1.version.side_effect
    scene.b1.model.side_effect = lambda key: {"key": model, "label": "Second orders"} if key == model else lookup_model(key)
    other_key = Version(model, version.key.version)
    scene.b1.version.side_effect = lambda key, lock=False: lookup_version(
        Version(authority.model, key.version) if key == other_key else key, lock=lock,
    )
    authority.allow_asset(NORTH_USER, SECOND, model, version.key.version)
    authority.candidates["north"] = (FIRST, SECOND, *(f"{i:032x}" for i in range(30)))
    first = client.get(CATALOG, params={"limit": 1}, headers=bearer())
    assert visible_ids(first) == [FIRST]
    assert first.json()["next_after"] == FIRST
    params = {"limit": 1, "after": first.json()["next_after"]}
    second = client.get(CATALOG, params=params, headers=bearer())
    assert visible_ids(second) == [SECOND]
    assert second.json()["next_after"] is None
    authority.grants[NORTH_USER, "a4.discover", "a4.catalog"].remove(asset_scope(SECOND))
    assert visible_ids(client.get(CATALOG, params=params, headers=bearer())) == []


def test_exact_mismatch_is_hidden_after_successful_control(client, scene):
    params = {"level": "STANDARD", "version": scene.exact.version, "digest": scene.exact.digest,
              "activation_revision": scene.exact.activation_revision}
    assert client.get(CONTEXT, params=params, headers=bearer()).status_code == 200
    assert_error(client.get(CONTEXT, params={**params, "version": "9.9.9"}, headers=bearer()), 404, "NOT_FOUND")


@pytest.mark.parametrize(
    ("port", "failure", "status", "code"),
    [
        pytest.param("grant", TimeoutError, 404, "NOT_FOUND", id="policy-timeout"),
        pytest.param("grant", OSError, 404, "NOT_FOUND", id="policy-unavailable"),
        pytest.param("asset_ids", OSError, 503, "UNAVAILABLE", id="candidate-unavailable"),
    ],
)
def test_unavailable_domain_ports_fail_closed(client, authority, monkeypatch, port, failure, status, code):
    monkeypatch.setattr(authority, port, Mock(side_effect=failure("fixture upstream failure")))
    for path in (CATALOG, CONTEXT):
        assert_error(client.get(path, headers=bearer()), status, code)


@pytest.mark.parametrize("fault", ["unavailable", "wrong-claim", "wrong-reference"])
def test_approval_port_fails_closed(client, reviewer, fault):
    if fault == "unavailable":
        reviewer.verify.side_effect = OSError("fixture approval source unavailable")
    else:
        reviewer.verify.side_effect = lambda claim: ReviewerAuthorization(
            replace(claim, digest="f" * 64) if fault == "wrong-claim" else claim,
            ReviewDecision.ALLOW, "different" if fault == "wrong-reference" else "review-1",
        )
    assert_error(client.get(CONTEXT, params={"level": "STANDARD"}, headers=bearer()), 404, "NOT_FOUND")


def test_consecutive_requests_isolate_evidence_and_observe_revocation(client, authority):
    assert visible_ids(client.get(CATALOG, headers=bearer("application"))) == [FIRST]
    assert visible_ids(client.get(CATALOG, headers=bearer("other-tenant"))) == []
    assert visible_ids(client.get(CATALOG, headers=bearer("application"))) == [FIRST]
    first, other, repeated = authority.delivered
    assert first is not repeated and other is not first
    authority.revoked.add("application")
    assert_error(client.get(CONTEXT, headers=bearer("application")), 503, "UNAVAILABLE")
    assert_error(client.get(CONTEXT), 503, "UNAVAILABLE")
    assert client.get(CONTEXT, headers=bearer("agent")).status_code == 200


def test_unconfigured_default_preserves_503():
    with TestClient(default_app) as client:
        assert_error(client.get(CATALOG, headers=bearer()), 503, "UNAVAILABLE")


@pytest.mark.parametrize("failure", [TimeoutError, RuntimeError])
def test_request_evidence_provider_failure_uses_a4_unavailable(scene, failure):
    hook = Mock(side_effect=failure("fixture private diagnostic"))
    runtime = TrustedHttpRuntime(a4_evidence=hook, verify_bearer=lambda _: None)
    app = compose_api(scene.build(), runtime)
    with TestClient(app, raise_server_exceptions=False) as client:
        for path in (CATALOG, CONTEXT):
            assert_error(client.get(path, headers=bearer()), 503, "UNAVAILABLE")
    assert hook.call_count == 2
