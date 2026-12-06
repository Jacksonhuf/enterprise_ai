"""Security tests for the temporary WeKnora pre-production adapter."""

from datetime import UTC, datetime, timedelta
from dataclasses import replace
import base64
from hashlib import sha256
import json
import sqlite3
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from backend.tests.fixtures.int02_provider import OfflineScene
from cognitive_platform import weknora_preprod_host
from cognitive_platform.domains.a_assets.a4_model import View
from cognitive_platform.domains.g_governance.access_control import AccessRequest
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import Principal, PrincipalKind
from cognitive_platform.weknora_preprod_host import (
    ExplicitGrantPolicy,
    MySQLReviewEvidence,
    PreprodDiscoveryScope,
    WeKnoraAuthority,
    WeKnoraPreprodConfig,
    _a4_cursor_key,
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
