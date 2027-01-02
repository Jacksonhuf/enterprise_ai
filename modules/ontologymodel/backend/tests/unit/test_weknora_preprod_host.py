"""Security tests for the temporary WeKnora pre-production adapter."""

from datetime import UTC, datetime, timedelta
from dataclasses import replace
import base64
from hashlib import sha256
import json
import sqlite3
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.tests.fixtures.int02_provider import OfflineScene
from backend.tests.unit.test_b1_semantics import _MemoryStore
from cognitive_platform import weknora_preprod_host
from cognitive_platform.authoring_rest import bind_authoring, router as authoring_router
from cognitive_platform.domains.a_assets.a4_model import View
from cognitive_platform.domains.b_cognition.b1_model import Model
from cognitive_platform.domains.b_cognition.b1_service import B1Service
from cognitive_platform.domains.g_governance.access_control import AccessControl, AccessRequest
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import Principal, PrincipalKind
from cognitive_platform.weknora_preprod_host import (
    ExplicitGrantPolicy,
    MySQLReviewEvidence,
    ReviewedPackageEvidence,
    PreprodDiscoveryScope,
    PreprodModelScope,
    WeKnoraAuthority,
    WeKnoraPreprodConfig,
    _a4_cursor_key,
    build_bindings,
)


ASSET = "a" * 32
OWNER = "real-user"
MAPPING = "fixture-mapping"
DEPENDENCY = "d" * 64
SECRET = b"fixture-secret"
SERVICE_TOKEN = "fixture-service-token"
SIGNING_KEY = b"fixture-signing-key"


def encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode().rstrip("=")


def token(claims: dict, secret: bytes = SECRET) -> str:
    header = encode(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    payload = encode(json.dumps(claims).encode())
    import hashlib
    import hmac

    signature = hmac.new(secret, f"{header}.{payload}".encode(), hashlib.sha256).digest()
    return f"{header}.{payload}.{encode(signature)}"


def claims(**changes) -> dict:
    value = {
        "type": "access",
        "tenant_id": 3,
        "user_id": OWNER,
        "exp": int((datetime.now(UTC) + timedelta(hours=1)).timestamp()),
    }
    value.update(changes)
    return value


class Headers:
    def __init__(self, values):
        self._values = values

    def getlist(self, name):
        assert name == "authorization"
        return self._values

    def get(self, name, default=""):
        if name == "x-delegation-token":
            return self._delegation
        return default


class Request:
    def __init__(self, values, delegation=""):
        self.headers = Headers(values)
        self.headers._delegation = delegation


@pytest.fixture
def config(tmp_path) -> WeKnoraPreprodConfig:
    auth_db = tmp_path / "weknora.db"
    with sqlite3.connect(auth_db) as connection:
        connection.execute(
            """CREATE TABLE auth_tokens (
                 token TEXT NOT NULL, token_type TEXT NOT NULL, is_revoked INTEGER NOT NULL
               )"""
        )
    policy = tmp_path / "policy.json"
    policy.write_text(
        json.dumps(
            {
                "c2": {
                    "asset_id": ASSET,
                    "mapping_id": MAPPING,
                    "query_id": "fixture-query",
                    "source_id": "fixture-source",
                    "resource_ids": ["fixture-resource"],
                    "dependency_revision": DEPENDENCY,
                },
                "principals": {
                    f"3/{OWNER}": {
                        "assets": [ASSET],
                        "models": [
                            {"domain": "abc-val", "model": "supply-chain", "version": "1.1.0"}
                        ],
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    approval = tmp_path / "approval.json"
    approval.write_text("{}", encoding="utf-8")
    return WeKnoraPreprodConfig(
        mysql_host="127.0.0.1",
        mysql_port=3306,
        mysql_database="fixture-db",
        mysql_user="fixture-user",
        mysql_password="fixture-password",
        weknora_database=auth_db,
        weknora_jwt_secret=SECRET,
        governance_service_token=SERVICE_TOKEN,
        governance_signing_key=SIGNING_KEY,
        policy_file=policy,
        approval_file=approval,
        issuer="weknora",
        audience="cognitive-business",
    )


def register_token(config: WeKnoraPreprodConfig, value: str, revoked: int = 0) -> None:
    with sqlite3.connect(config.weknora_database) as connection:
        connection.execute(
            "INSERT INTO auth_tokens(token, token_type, is_revoked) VALUES (?, 'access_token', ?)",
            (value, revoked),
        )


def test_valid_weknora_token_becomes_opaque_request_evidence(config) -> None:
    value = token(claims())
    register_token(config, value)
    authority = WeKnoraAuthority(config)
    evidence = authority.request_evidence(Request([f"Bearer {value}"]))
    assert evidence is not None
    assert evidence.tenant == "3"
    assert evidence.user == OWNER
    assert evidence.context.user == Principal(PrincipalKind.USER, f"3/{OWNER}")


@pytest.mark.parametrize(
    ("value", "revoked"),
    [
        (token(claims(), secret=b"wrong-secret"), 0),
        (token(claims(exp=1)), 0),
        (token(claims(type="refresh")), 0),
        (token(claims()), 1),
    ],
)
def test_invalid_expired_wrong_type_or_revoked_tokens_are_rejected(config, value, revoked) -> None:
    register_token(config, value, revoked)
    assert WeKnoraAuthority(config).request_evidence(Request([f"Bearer {value}"])) is None


def test_missing_or_duplicate_authorization_is_rejected(config) -> None:
    authority = WeKnoraAuthority(config)
    assert authority.request_evidence(Request([])) is None
    assert authority.request_evidence(Request(["Bearer one", "Bearer two"])) is None


def delegation_token(**changes) -> str:
    payload = {
        "tenant_id": "3",
        "actor_user_id": OWNER,
        "application_id": "application-1",
        "audience": "cognitive-business",
        "purpose": "application_configuration",
        "expires": int((datetime.now(UTC) + timedelta(minutes=5)).timestamp()),
    }
    payload.update(changes)
    encoded = encode(json.dumps(payload, separators=(",", ":")).encode())
    import hashlib
    import hmac

    signature = hmac.new(SIGNING_KEY, encoded.encode(), hashlib.sha256).digest()
    return f"{encoded}.{encode(signature)}"


def test_fg_delegation_creates_dual_identity_evidence(config) -> None:
    authority = WeKnoraAuthority(config)
    evidence = authority.request_evidence(
        Request(
            [f"Bearer {SERVICE_TOKEN}"],
            delegation=delegation_token(),
        )
    )
    assert evidence is not None
    assert evidence.context.user.subject == f"3/{OWNER}"
    assert evidence.context.client.subject == "3/application-1"
    assert evidence.context.mode.value == "delegated"


def test_reusing_evidence_rechecks_identity_revocation_and_expiry(config, monkeypatch) -> None:
    value = token(claims())
    register_token(config, value)
    authority = WeKnoraAuthority(config)
    direct = authority.request_evidence(Request([f"Bearer {value}"]))
    assert authority.authenticate(direct) == direct.context
    assert authority.authenticate(replace(direct, token="forged")) is None
    with sqlite3.connect(config.weknora_database) as connection:
        connection.execute("UPDATE auth_tokens SET is_revoked = 1 WHERE token = ?", (value,))
    assert authority.authenticate(direct) is None

    delegated = authority.request_evidence(Request([f"Bearer {SERVICE_TOKEN}"], delegation_token()))
    assert authority.authenticate(delegated) == delegated.context
    assert authority.authenticate(replace(delegated, tenant="99")) is None
    later = datetime.now(UTC) + timedelta(minutes=10)
    monkeypatch.setattr(weknora_preprod_host, "datetime", SimpleNamespace(now=lambda _: later))
    assert authority.authenticate(delegated) is None


def test_discovery_scope_intersects_explicit_user_and_application_grants(config) -> None:
    raw = json.loads(config.policy_file.read_text(encoding="utf-8"))
    other = "b" * 32
    app_only = "c" * 32
    raw["principals"][f"3/{OWNER}"]["assets"].append(other)
    raw["principals"]["3/application-1"] = {"assets": [ASSET, app_only]}
    config.policy_file.write_text(json.dumps(raw), encoding="utf-8")
    authority = WeKnoraAuthority(config)
    scope = PreprodDiscoveryScope(authority, ExplicitGrantPolicy(config.policy_file))
    first = authority.request_evidence(Request([f"Bearer {SERVICE_TOKEN}"], delegation_token()))
    assert scope.asset_ids(first, View.CONSUMER) == (ASSET,)
    foreign = authority.request_evidence(Request([f"Bearer {SERVICE_TOKEN}"], delegation_token(tenant_id="4")))
    with pytest.raises(AuthorizationDenied):
        scope.asset_ids(foreign, View.CONSUMER)
    with pytest.raises(AuthorizationDenied):
        scope.asset_ids(first, View.GOVERNANCE)


def test_model_scope_is_tenant_scoped_and_intersects_user_and_application(config) -> None:
    raw = json.loads(config.policy_file.read_text(encoding="utf-8"))
    allowed = Model("abc-val", "supply-chain")
    other = Model("analytics", "forecast")
    raw["principals"]["3/application-1"] = {
        "assets": [],
        "models": [
            {"domain": allowed.domain, "model": allowed.model, "version": "1.1.0"},
            {"domain": other.domain, "model": other.model, "version": "1"},
        ],
    }
    config.policy_file.write_text(json.dumps(raw), encoding="utf-8")
    authority = WeKnoraAuthority(config)
    scope = PreprodModelScope(authority, ExplicitGrantPolicy(config.policy_file))
    delegated = authority.request_evidence(
        Request([f"Bearer {SERVICE_TOKEN}"], delegation_token())
    )
    assert scope(delegated) == (allowed,)
    foreign = authority.request_evidence(
        Request([f"Bearer {SERVICE_TOKEN}"], delegation_token(tenant_id="4"))
    )
    with pytest.raises(AuthorizationDenied):
        scope(foreign)


def test_model_discovery_uses_host_scope_and_fails_closed_after_revocation(config) -> None:
    value = token(claims())
    register_token(config, value)
    authority = WeKnoraAuthority(config)
    policy = ExplicitGrantPolicy(config.policy_file)
    models = _MemoryStore()
    model = Model("abc-val", "supply-chain")
    models.models[model] = {"key": model, "label": "Supply chain"}
    service = B1Service(models, identity_provider=authority, policy_provider=policy)
    app = FastAPI()
    app.include_router(authoring_router)
    bind_authoring(
        app,
        assets=None,
        models=service,
        verify_bearer=authority.verify_bearer,
        model_scope=PreprodModelScope(authority, policy),
    )
    client = TestClient(app)
    headers = {"Authorization": f"Bearer {value}"}
    response = client.post("/api/b1/model-discovery", json={}, headers=headers)
    assert response.status_code == 200
    assert response.json() == {
        "items": [{"domain": "abc-val", "model": "supply-chain", "name": "Supply chain"}],
        "next_after": None,
    }
    foreign = token(claims(tenant_id=4))
    register_token(config, foreign)
    assert client.post(
        "/api/b1/model-discovery",
        json={},
        headers={"Authorization": f"Bearer {foreign}"},
    ).status_code == 403
    raw = json.loads(config.policy_file.read_text(encoding="utf-8"))
    raw["principals"][f"3/{OWNER}"]["models"] = []
    config.policy_file.write_text(json.dumps(raw), encoding="utf-8")
    empty = client.post("/api/b1/model-discovery", json={}, headers=headers)
    assert empty.status_code == 200
    assert empty.json() == {"items": [], "next_after": None}
    with sqlite3.connect(config.weknora_database) as connection:
        connection.execute("UPDATE auth_tokens SET is_revoked = 1 WHERE token = ?", (value,))
    assert client.post("/api/b1/model-discovery", json={}, headers=headers).status_code == 401


def test_model_discovery_rejects_unknown_policy_subject_without_empty_success(config) -> None:
    value = token(claims(user_id="unknown-user"))
    register_token(config, value)
    authority = WeKnoraAuthority(config)
    scope = PreprodModelScope(authority, ExplicitGrantPolicy(config.policy_file))
    evidence = authority.request_evidence(Request([f"Bearer {value}"]))
    with pytest.raises(AuthorizationDenied):
        scope(evidence)


def test_build_bindings_wires_verified_model_scope(config, monkeypatch) -> None:
    monkeypatch.delenv("ABC_C2_MANIFEST_FILE", raising=False)
    monkeypatch.setattr(
        WeKnoraPreprodConfig,
        "from_environment",
        classmethod(lambda cls, settings: config),
    )
    monkeypatch.setattr(weknora_preprod_host, "_connect", lambda _: nullcontext())
    bindings = build_bindings(SimpleNamespace(identity_mode="weknora-local"))
    value = token(claims())
    register_token(config, value)
    evidence = WeKnoraAuthority(config).request_evidence(Request([f"Bearer {value}"]))
    assert callable(bindings.runtime.model_scope)
    assert bindings.runtime.model_scope(evidence) == (Model("abc-val", "supply-chain"),)
    assert bindings.providers.rebuild_projection is None


def test_projection_maintainer_is_internal_and_asset_scoped(config) -> None:
    raw = json.loads(config.policy_file.read_text(encoding="utf-8"))
    entry = raw["principals"][f"3/{OWNER}"]
    other = "b" * 32
    raw["principals"]["a4-projection-maintenance"] = entry | {"assets": [ASSET, other]}
    config.policy_file.write_text(json.dumps(raw), encoding="utf-8")
    authority = WeKnoraAuthority(config)
    access = AccessControl(authority, ExplicitGrantPolicy(config.policy_file))
    evidence = authority.projection_evidence(ASSET)
    target = AccessRequest("a4.projection.read", "a4.asset", frozenset({f"a1/asset/{ASSET}"}))
    assert access.authorize(evidence, target) == target
    assert WeKnoraAuthority(config).authenticate(evidence) is None
    for denied in (
        replace(target, scope=frozenset({f"a1/asset/{other}"})),
        AccessRequest("a4.discover", "a4.catalog", frozenset({"a4/catalog/consumer"})),
        AccessRequest("a2.update", "a123.asset", frozenset({f"a1/asset/{ASSET}"})),
    ):
        with pytest.raises(AuthorizationDenied):
            access.authorize(evidence, denied)
    signed = authority.request_evidence(Request([
        f"Bearer {SERVICE_TOKEN}"
    ], delegation_token(actor_user_id=f"a4-projection-maintenance:{ASSET}", application_id="")))
    assert signed is not None
    with pytest.raises(AuthorizationDenied):
        access.authorize(signed, target)


def test_projection_maintenance_uses_separate_connection(config, monkeypatch) -> None:
    configured = replace(config, projection_user="a4-test-writer", projection_password="fixture-only")
    monkeypatch.delenv("ABC_C2_MANIFEST_FILE", raising=False)
    monkeypatch.setattr(WeKnoraPreprodConfig, "from_environment", classmethod(lambda cls, settings: configured))
    settings = SimpleNamespace(environment="preprod", identity_mode="weknora-local", adapter=f"{weknora_preprod_host.__name__}:build_bindings")
    monkeypatch.setattr(weknora_preprod_host.TrustedHostSettings, "from_env", classmethod(lambda cls: settings))
    factory = Mock(wraps=weknora_preprod_host.build_abc_providers)
    monkeypatch.setattr(weknora_preprod_host, "build_abc_providers", factory)
    monkeypatch.setattr(weknora_preprod_host, "_connect", lambda selected: selected.mysql_user)
    providers = weknora_preprod_host.projection_maintenance_from_env()
    kwargs = factory.call_args.kwargs
    assert kwargs["connections"].a4() == "a4-test-writer"
    assert kwargs["connections"].a123() == config.mysql_user
    assert kwargs["identity_provider"].authenticate(kwargs["projection_evidence"](ASSET)) is not None
    assert callable(providers.rebuild_projection)
    assert not hasattr(providers.a4, "rebuild_projection")


def test_review_proof_from_approved_row_must_match_effective_a6_event(config) -> None:
    scene = OfflineScene()
    version = scene.version
    event = scene.lifecycle.latest(version.asset_id)
    review = scene.reviews[0]
    revision = 2
    review["revision"] = revision
    expected = replace(version, review_revision=revision, lifecycle_revision=event.revision + 1)
    scene.lifecycle.append(replace(event, revision=expected.lifecycle_revision, version=expected))
    operator, application = "3/reviewer", "3/review-app"
    approval = {
        "domain": version.key.ref.domain,
        "model": version.key.ref.object_id,
        "version": version.key.version,
        "digest": version.digest,
        "review_revision": revision,
        "reference": expected.review_ref,
        "operator": operator,
        "application": application,
        "actions": ["b1.review"],
        "valid_from": (review["created_at"] - timedelta(minutes=1)).isoformat(),
        "expires_at": (review["created_at"] + timedelta(minutes=1)).isoformat(),
        "revoked": False,
    }
    config.approval_file.write_text(json.dumps(approval), encoding="utf-8")
    cursor = Mock()
    actors = {"user": sha256(operator.encode()).hexdigest(), "application": sha256(application.encode()).hexdigest()}
    cursor.fetchone.return_value = (json.dumps(actors), review["created_at"])
    verifier = MySQLReviewEvidence(lambda: SimpleNamespace(cursor=lambda: cursor, close=lambda: None),
                                  config.approval_file)
    providers = scene.build(reviewer_verifier=verifier)
    evidence = scene.security.first
    assert providers.a4.discover(evidence)["items"][0]["asset_id"] == expected.asset_id
    assert cursor.execute.call_args.args[1] == (
        approval["domain"].encode(), approval["model"].encode(), approval["version"].encode(),
        expected.digest, revision,
    )
    config.approval_file.write_text(json.dumps(approval | {"reference": "different-proof"}), encoding="utf-8")
    assert providers.a4.discover(evidence)["items"] == []
    with pytest.raises(AuthorizationDenied):
        providers.a4.get_context(evidence, expected.asset_id)
    config.approval_file.write_text(json.dumps(approval | {"revoked": True}), encoding="utf-8")
    assert providers.a4.discover(evidence)["items"] == []


def test_supplemental_approval_is_bound_and_rechecked(tmp_path, monkeypatch):
    base, extra = tmp_path / "base.json", tmp_path / "extra.json"
    scene = OfflineScene()
    v = scene.version
    matched = {"domain": v.key.ref.domain, "model": v.key.ref.object_id, "version": v.key.version, "digest": v.digest}
    base.write_text(json.dumps(matched | {"digest": "b" * 64}), encoding="utf-8")
    extra.write_text(json.dumps(matched), encoding="utf-8")
    called = []

    def verify(self, claim):
        called.append(self._approval_file)
        return "delegated live verifier"

    monkeypatch.setattr(MySQLReviewEvidence, "verify", verify)
    verifier = ReviewedPackageEvidence(None, base, str(extra))
    claim = SimpleNamespace(key=v.key, digest=v.digest)
    assert verifier.verify(claim) == "delegated live verifier"
    assert called == [extra]
    assert verifier.verify(SimpleNamespace(key=v.key, digest="c" * 64)).decision.value == "UNKNOWN"
    assert called == [extra]
    extra.write_text(base.read_text(encoding="utf-8"), encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate"):
        ReviewedPackageEvidence(None, base, str(extra))


def test_preprod_host_derives_stable_a4_search_cursor_key() -> None:
    first = _a4_cursor_key(SIGNING_KEY)
    second = _a4_cursor_key(SIGNING_KEY)
    assert first == second and len(first) == 32
    assert first != _a4_cursor_key(b"different-signing-key")
    with pytest.raises(ValueError):
        _a4_cursor_key(b"short")


@pytest.mark.parametrize(
    "value",
    [
        delegation_token(expires=1),
        delegation_token(audience="wrong"),
        delegation_token(actor_user_id=""),
    ],
)
def test_invalid_fg_delegation_is_rejected(config, value) -> None:
    evidence = WeKnoraAuthority(config).request_evidence(
        Request([f"Bearer {SERVICE_TOKEN}"], delegation=value)
    )
    assert evidence is None


def test_explicit_policy_allows_only_configured_subject_and_asset(config) -> None:
    policy = ExplicitGrantPolicy(config.policy_file)
    principal = Principal(PrincipalKind.USER, f"3/{OWNER}")
    allowed = policy.grant(
        principal,
        AccessRequest("a4.discover", "a4.catalog", frozenset({"a4/catalog/consumer"})),
    )
    assert allowed is not None
    assert policy.grant(
        principal,
        AccessRequest("a4.discover", "a4.catalog", frozenset({f"a1/asset/{ASSET}"})),
    ) is not None
    assert policy.grant(
        principal,
        AccessRequest("a4.discover", "a4.catalog", frozenset({f"a1/asset/{'b' * 32}"})),
    ) is None
    assert policy.grant(
        Principal(PrincipalKind.USER, "4/foreign"),
        AccessRequest("a4.discover", "a4.catalog", frozenset({"a4/catalog/consumer"})),
    ) is None


def test_explicit_policy_binds_c2_runtime_and_execution_dependency(config) -> None:
    policy = ExplicitGrantPolicy(config.policy_file)
    principal = Principal(PrincipalKind.USER, f"3/{OWNER}")
    scopes = frozenset({f"a1/asset/{ASSET}", f"a5/mapping/{MAPPING}"})
    assert policy.grant(principal, AccessRequest("c2.read", "c2.runtime", scopes)) is not None
    assert policy.grant(principal, AccessRequest("c2.query", "c2.runtime", scopes)) is not None
    execution_scopes = frozenset({
        f"a1/asset/{ASSET}",
        f"a4/dependency/be08.query/fixture-query/{DEPENDENCY}",
    })
    assert policy.grant(
        principal, AccessRequest("a4.execution.references", "a4.asset", execution_scopes)
    ) is not None
    assert policy.grant(
        principal,
        AccessRequest("c2.query", "c2.runtime", scopes | {"a5/mapping/other"}),
    ) is None


def _candidate_policy(config, candidates):
    raw = json.loads(config.policy_file.read_text(encoding="utf-8"))
    entry = raw["principals"][f"3/{OWNER}"]
    entry["b1_candidate_imports"] = candidates
    if isinstance(candidates, list) and candidates and candidates[0].get("domain") == "p2-supply":
        entry["models"] = [{"domain": "p2-supply", "model": "p2-model", "version": "1.3.0"}]
    config.policy_file.write_text(json.dumps(raw), encoding="utf-8")


def test_candidate_import_is_opt_in_exact_and_never_grants_approval(config):
    from cognitive_platform.domains.b_cognition.b1_model import Version
    version = Version(Model("p2-supply", "p2-model"), "1.3.0")
    user = Principal(PrincipalKind.USER, f"3/{OWNER}")
    policy = ExplicitGrantPolicy(config.policy_file)
    register = AccessRequest("b1.register", "b1.model", frozenset({version.model.scope()}))
    import_ = AccessRequest("b1.import", "b1.version", frozenset({version.scope()}))
    assert policy.grant(user, register) is None
    assert policy.grant(user, import_) is None
    _candidate_policy(config, [{"domain": "p2-supply", "model": "p2-model", "version": "1.3.0"}])
    assert policy.grant(user, register) is not None
    assert policy.grant(user, import_) is not None
    assert policy.grant(Principal(PrincipalKind.APPLICATION, user.subject), import_) is None
    assert policy.grant(Principal(PrincipalKind.USER, "4/real-user"), import_) is None
    for action, scope in (
        ("b1.import", Version(version.model, "1.4.0").scope()),
        ("b1.review", version.scope()),
        ("b1.annotate", version.scope()),
    ):
        assert policy.grant(user, AccessRequest(action, "b1.version", frozenset({scope}))) is None
    _candidate_policy(config, [])
    assert policy.grant(user, import_) is None


@pytest.mark.parametrize("candidates", [
    [{"domain": "*", "model": "p2-model", "version": "1.3.0"}],
    [{"domain": "p2-supply", "model": "p2-model", "version": "../1"}],
    [{"domain": "p2-supply", "model": "p2-model", "version": "1.3.0", "approval": True}],
    {"domain": "p2-supply", "model": "p2-model", "version": "1.3.0"},
])
def test_invalid_candidate_import_policy_fails_closed(config, candidates):
    _candidate_policy(config, candidates)
    policy = ExplicitGrantPolicy(config.policy_file)
    with pytest.raises(AuthorizationDenied):
        policy.grant(
            Principal(PrincipalKind.USER, f"3/{OWNER}"),
            AccessRequest("b1.register", "b1.model", frozenset({"b1/model/p2-supply/p2-model"})),
        )


def test_candidate_import_http_requires_live_token_and_exact_grant(config):
    value = token(claims())
    register_token(config, value)
    authority = WeKnoraAuthority(config)
    policy = ExplicitGrantPolicy(config.policy_file)
    models = _MemoryStore()
    service = B1Service(models, identity_provider=authority, policy_provider=policy)
    app = FastAPI()
    app.include_router(authoring_router)
    bind_authoring(app, assets=None, models=service, verify_bearer=authority.verify_bearer)
    client = TestClient(app)
    headers = {"Authorization": f"Bearer {value}"}
    endpoint = "/api/b1/model-imports"
    from pathlib import Path
    member = Path(__file__).resolve().parents[1] / "fixtures" / "b1" / "target.ttl"
    body = {"domain": "p2-supply", "model": "p2-model", "name": "P2 candidate",
            "version": "1.3.0", "members": [{"name": "model.ttl",
                                             "content_base64": base64.b64encode(member.read_bytes()).decode()}]}
    assert client.post(endpoint, json=body).status_code == 401
    assert client.post(endpoint, json=body, headers=headers).status_code == 403
    assert not models.versions
    _candidate_policy(config, [{"domain": "p2-supply", "model": "p2-model", "version": "1.3.0"}])
    result = client.post(endpoint, json=body, headers=headers)
    assert result.status_code == 200, result.json()
    assert result.json()["technical_status"] == "CANDIDATE"
    assert len(models.versions) == 1
    assert client.post(endpoint, json={**body, "version": "1.4.0"}, headers=headers).status_code == 403
    with sqlite3.connect(config.weknora_database) as connection:
        connection.execute("UPDATE auth_tokens SET is_revoked = 1 WHERE token = ?", (value,))
    assert client.post(endpoint, json=body, headers=headers).status_code == 401
    assert len(models.versions) == 1


def test_p2_native_import_register_and_block_unreviewed_activation(config):
    from pathlib import Path
    from backend.tests.unit.test_be06_a123_service import MemoryRepository as AssetRepository
    from backend.tests.unit.test_be07_a6_service import MemoryRepository as LifecycleRepository
    from cognitive_platform import p2_native_b1 as native
    from cognitive_platform.domains.a_assets.a123_model import AssetError, Responsibility, SubjectRef
    from cognitive_platform.domains.a_assets.a123_service import AssetService
    from cognitive_platform.domains.a_assets.a123_sources import ProfessionalSources
    from cognitive_platform.domains.a_assets.a6_service import B1LifecycleAdapter, LifecycleService
    from cognitive_platform.weknora_preprod_host import PreprodSelfResponsibility

    value = token(claims())
    register_token(config, value)
    authority = WeKnoraAuthority(config)
    evidence = authority.verify_bearer(value)
    policy = ExplicitGrantPolicy(config.policy_file)
    raw = json.loads(config.policy_file.read_text())
    entry = raw["principals"][f"3/{OWNER}"]
    model = {"domain": "supply-chain", "model": "supply-chain", "version": "1.3.0"}
    entry["models"] = [model]
    entry["b1_candidate_imports"] = [model]
    entry["b1_asset_registrations"] = [{"domain": "supply-chain", "model": "supply-chain"}]
    config.policy_file.write_text(json.dumps(raw))
    b1 = B1Service(_MemoryStore(), identity_provider=authority, policy_provider=policy)
    directory = PreprodSelfResponsibility(authority)
    repo = AssetRepository()
    assets = AssetService(repo, ProfessionalSources(b1=b1, c1=None, a5=None),
                          identity_provider=authority, policy_provider=policy, directory=directory)
    events = LifecycleRepository()
    lifecycle = LifecycleService(events, assets, B1LifecycleAdapter(b1),
                                 identity_provider=authority, policy_provider=policy)
    providers = SimpleNamespace(assets=assets, models=b1, activate_version=lifecycle.activate)

    member = Path(__file__).resolve().parents[3] / "scripts/initialization/supply_chain/package_v2/ontology" / native.MEMBER
    receipt = native.execute(providers, evidence, "import", member=member)
    assert receipt["digest"] == native.DIGEST
    with pytest.raises(AuthorizationDenied):
        assets.register_asset(evidence, native.REF,
                              responsibility=Responsibility(SubjectRef("USER", "4/foreign")))
    assert not repo.assets
    result = native.execute(providers, evidence, "register")
    asset_id = result["asset_id"]
    assert repo.assets[asset_id].responsibility.owner.subject == f"3/{OWNER}"
    assert native.execute(providers, evidence, "register")["asset_id"] == asset_id
    with pytest.raises(AuthorizationDenied):
        native.execute(providers, evidence, "activate", asset_id=asset_id, reason="P2")
    entry["assets"] = [asset_id]
    del entry["b1_asset_registrations"]
    del entry["b1_candidate_imports"]
    entry["b1_lifecycle_activations"] = [{**model, "asset_id": asset_id}]
    config.policy_file.write_text(json.dumps(raw))
    with pytest.raises(AssetError, match="B1_APPROVAL_REQUIRED"):
        native.execute(providers, evidence, "activate", asset_id=asset_id, reason="P2")
    assert not events.records
    delegated = authority.request_evidence(Request([f"Bearer {SERVICE_TOKEN}"], delegation_token()))
    assert not directory.eligible(delegated, SubjectRef("USER", f"3/{OWNER}"))
    with sqlite3.connect(config.weknora_database) as connection:
        connection.execute("UPDATE auth_tokens SET is_revoked=1")
    assert not directory.eligible(evidence, SubjectRef("USER", f"3/{OWNER}"))


def test_p2_activation_grant_is_exact_user_only(config):
    from cognitive_platform.domains.b_cognition.b1_model import Version
    raw = json.loads(config.policy_file.read_text())
    entry = raw["principals"][f"3/{OWNER}"]
    entry["b1_lifecycle_activations"] = [{**entry["models"][0], "asset_id": ASSET}]
    config.policy_file.write_text(json.dumps(raw))
    policy = ExplicitGrantPolicy(config.policy_file)
    user = Principal(PrincipalKind.USER, f"3/{OWNER}")
    version = Version(Model("abc-val", "supply-chain"), "1.1.0")
    scope = {f"a1/asset/{ASSET}", version.scope()}
    req = AccessRequest("a6.activate", "a6.lifecycle", frozenset(scope))
    assert policy.grant(user, req)
    assert policy.grant(Principal(PrincipalKind.APPLICATION, user.subject), req) is None
    assert policy.grant(user, AccessRequest("a6.activate", "a6.lifecycle",
                                           frozenset({f"a1/asset/{'b'*32}", version.scope()}))) is None
    assert policy.grant(user, AccessRequest("a6.activate", "a6.lifecycle",
                                           frozenset({f"a1/asset/{ASSET}", Version(version.model, "wrong").scope()}))) is None
    assert policy.grant(user, AccessRequest("b1.review", "b1.version", frozenset({version.scope()}))) is None


def test_named_direct_reviewer_must_explicitly_approve_exact_package(config):
    from pathlib import Path
    from cognitive_platform import p2_native_b1 as native
    from cognitive_platform.domains.a_assets.a6_model import ProfessionalVersion
    from cognitive_platform.domains.a_assets.a6_service import ReviewClaim, ReviewDecision
    class ReviewStore(_MemoryStore):
        def review(self, stored_id, outcome, actors):
            result = super().review(stored_id, outcome, actors)
            result["created_at"] = datetime.now(UTC)
            return result

        def review_actors(self, stored_id, revision):
            return self.reviews(stored_id)[revision - 1]["actors"]

    author_token, reviewer_token = token(claims()), token(claims(user_id="reviewer"))
    register_token(config, author_token)
    register_token(config, reviewer_token)
    authority = WeKnoraAuthority(config)
    author, reviewer = authority.verify_bearer(author_token), authority.verify_bearer(reviewer_token)
    model = {"domain": native.MODEL.domain, "model": native.MODEL.model, "version": native.VERSION.version}
    raw = json.loads(config.policy_file.read_text())
    entry = raw["principals"][f"3/{OWNER}"]
    entry["models"] = [model]
    entry["b1_candidate_imports"] = [model]
    raw["principals"]["3/reviewer"] = {"assets": [], "models": [model], "b1_review_versions": [model]}
    config.policy_file.write_text(json.dumps(raw))
    policy = ExplicitGrantPolicy(config.policy_file)
    models = B1Service(ReviewStore(), identity_provider=authority, policy_provider=policy)
    providers = SimpleNamespace(assets=None, models=models)
    member = Path(__file__).resolve().parents[3] / "scripts/initialization/supply_chain/package_v2/ontology" / native.MEMBER
    native.execute(providers, author, "import", member=member)
    proof = {**model, "digest": native.DIGEST, "operator": "3/reviewer", "identity_mode": "direct",
             "reference": "p2-test-authorization", "review_revision": 1, "revoked": False,
             "actions": ["b1.review"], "valid_from": (datetime.now(UTC) - timedelta(minutes=1)).isoformat(),
             "expires_at": (datetime.now(UTC) + timedelta(minutes=5)).isoformat()}
    config.approval_file.write_text(json.dumps(proof))
    kwargs = {"approval_path": config.approval_file, "approve_digest": native.DIGEST}
    with pytest.raises(AuthorizationDenied):
        native.execute(providers, author, "review", **kwargs)
    with pytest.raises(AuthorizationDenied):
        native.execute(providers, reviewer, "review", **(kwargs | {"approve_digest": "wrong"}))
    assert not models.read_package(reviewer, native.VERSION)["reviews"]
    result = native.execute(providers, reviewer, "review", **kwargs)
    assert result["review_revision"] == 1 and result["outcome"] == "APPROVED"
    row = models.read_package(reviewer, native.VERSION)["reviews"][0]
    cursor = Mock()
    cursor.fetchone.return_value = (json.dumps(row["actors"]), row["created_at"])
    verifier = MySQLReviewEvidence(lambda: SimpleNamespace(cursor=lambda: cursor, close=lambda: None),
                                  config.approval_file)
    claim = ReviewClaim(ProfessionalVersion(native.REF, native.VERSION.version), native.DIGEST,
                        1, row["created_at"])
    assert verifier.verify(claim).decision is ReviewDecision.ALLOW
    config.approval_file.write_text(json.dumps(proof | {"revoked": True}))
    assert verifier.verify(claim).decision is ReviewDecision.UNKNOWN
    config.approval_file.write_text(json.dumps(proof | {"application": "3/app"}))
    assert verifier.verify(claim).decision is ReviewDecision.UNKNOWN
    entry["b1_review_versions"] = [model]
    config.policy_file.write_text(json.dumps(raw))
    with pytest.raises(AuthorizationDenied):
        policy.grant(author.context.user, AccessRequest("b1.review", "b1.version", frozenset({native.VERSION.scope()})))


def test_same_reviewer_exception_only_named_p2_subject(config):
    from cognitive_platform import p2_native_b1 as native
    raw = json.loads(config.policy_file.read_text())
    entry = raw["principals"][f"3/{OWNER}"]
    model = {"domain": native.MODEL.domain, "model": native.MODEL.model, "version": native.VERSION.version}
    entry["models"] = [model]
    entry["b1_candidate_imports"] = [model]
    entry["b1_review_versions"] = [model]
    config.policy_file.write_text(json.dumps(raw))
    user = Principal(PrincipalKind.USER, f"3/{OWNER}")
    req = AccessRequest("b1.review", "b1.version", frozenset({native.VERSION.scope()}))
    for opt in (None, "4/foreign"):
        with pytest.raises(AuthorizationDenied):
            ExplicitGrantPolicy(config.policy_file, p2_same_reviewer_subject=opt).grant(user, req)
    policy = ExplicitGrantPolicy(config.policy_file, p2_same_reviewer_subject=user.subject)
    assert policy.grant(user, req)
    assert policy.grant(Principal(PrincipalKind.APPLICATION, user.subject), req) is None
    wrong = {**model, "version": "1.4.0"}
    entry["models"] = [wrong]
    entry["b1_candidate_imports"] = [wrong]
    entry["b1_review_versions"] = [wrong]
    config.policy_file.write_text(json.dumps(raw))
    with pytest.raises(AuthorizationDenied):
        policy.grant(user, req)


def test_same_reviewer_exception_rejects_live_schema(config, monkeypatch):
    monkeypatch.setenv("ABC_P2_SAME_REVIEWER_SUBJECT", "3/real-user")
    monkeypatch.setattr(WeKnoraPreprodConfig, "from_environment", classmethod(lambda cls, settings: config))
    monkeypatch.setattr(weknora_preprod_host, "_connect", lambda _: nullcontext())
    with pytest.raises(weknora_preprod_host.WeKnoraPreprodConfigurationError):
        build_bindings(SimpleNamespace(environment="preprod", identity_mode="weknora-local"))


def test_p2_legacy_review_local_datetime_requires_exact_offset_and_original_proof(config):
    from cognitive_platform import p2_native_b1 as native
    from cognitive_platform.domains.a_assets.a6_model import ProfessionalVersion
    from cognitive_platform.domains.a_assets.a6_service import ReviewClaim, ReviewDecision
    now = datetime.now(UTC)
    reviewed = now - timedelta(seconds=10)
    local = (reviewed + timedelta(hours=8)).replace(tzinfo=None)
    proof = {"domain":"supply-chain","model":"supply-chain","version":"1.3.0",
             "digest":native.DIGEST,"operator":"42/real-user","identity_mode":"direct",
             "reference":"p2-479-v130-review-20270102","review_revision":1,"revoked":False,
             "actions":["b1.review"],"valid_from":(now-timedelta(minutes=1)).isoformat(),
             "expires_at":(now+timedelta(minutes=5)).isoformat()}
    config.approval_file.write_text(json.dumps(proof))
    actors = json.dumps({"user":sha256(proof["operator"].encode()).hexdigest()})
    cursor=Mock()
    connection=lambda: SimpleNamespace(cursor=lambda:cursor,close=lambda:None)
    claim=ReviewClaim(ProfessionalVersion(native.REF,native.VERSION.version),native.DIGEST,1,local)
    cursor.fetchone.return_value=(actors,local,28800)
    v=MySQLReviewEvidence(connection,config.approval_file,p2_legacy_review_offset=28800)
    assert v.verify(claim).decision is ReviewDecision.ALLOW
    assert MySQLReviewEvidence(connection,config.approval_file).verify(claim).decision is ReviewDecision.UNKNOWN
    cursor.fetchone.return_value=(actors,local,0)
    assert v.verify(claim).decision is ReviewDecision.UNKNOWN
    cursor.fetchone.return_value=(actors,local+timedelta(seconds=1),28800)
    assert v.verify(claim).decision is ReviewDecision.UNKNOWN
    cursor.fetchone.return_value=(actors,local,28800)
    for change in ({"revoked":True},{"reference":"different-proof"},
                   {"valid_from":now.isoformat()},{"operator":"42/foreign"}):
        config.approval_file.write_text(json.dumps(proof|change))
        assert v.verify(claim).decision is ReviewDecision.UNKNOWN
