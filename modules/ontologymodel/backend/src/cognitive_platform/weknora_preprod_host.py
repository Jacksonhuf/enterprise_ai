"""Temporary pre-production A/B/C host using WeKnora access tokens.

This adapter is intentionally named ``preprod``. It validates the existing
WeKnora HMAC access token and checks the durable token record in WeKnora's
auth database before exposing A4. It is not an OIDC/JWKS production identity
integration.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from hashlib import sha256
import base64
import hmac
import json
import os
from pathlib import Path
import re
import sqlite3
from urllib.parse import quote

import mysql.connector

from cognitive_platform.abc_provider import AbcConnections, build_abc_providers
from cognitive_platform.composition import TrustedHttpRuntime
from cognitive_platform.domains.a_assets.a4_model import View
from cognitive_platform.domains.a_assets.a6_service import (
    ReviewClaim,
    ReviewDecision,
    ReviewerAuthorization,
)
from cognitive_platform.domains.c_resources.c2_model import Limits
from cognitive_platform.domains.g_governance.access_control import AccessRequest, Grant
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import (
    CallMode,
    Principal,
    PrincipalKind,
    SecurityContext,
)
from cognitive_platform.trusted_host import TrustedHostBindings, TrustedHostSettings


class WeKnoraPreprodConfigurationError(ValueError):
    """Raised when the temporary identity adapter lacks trusted inputs."""


@dataclass(frozen=True, repr=False)
class WeKnoraPreprodConfig:
    mysql_host: str
    mysql_port: int
    mysql_database: str
    mysql_user: str = field(repr=False)
    mysql_password: str = field(repr=False)
    weknora_database: Path
    weknora_jwt_secret: bytes = field(repr=False)
    governance_service_token: str = field(repr=False)
    governance_signing_key: bytes = field(repr=False)
    policy_file: Path
    approval_file: Path
    issuer: str
    audience: str

    @classmethod
    def from_environment(cls, settings: TrustedHostSettings) -> "WeKnoraPreprodConfig":
        if settings.identity_mode != "weknora-local":
            raise WeKnoraPreprodConfigurationError(
                "TRUSTED_HOST_IDENTITY_MODE must be weknora-local"
            )
        env_file = Path(
            _required_env("WEKNORA_ENV_FILE", "/opt/cognara/weknora.env")
        )
        weknora_env = _read_env(env_file)
        secret = weknora_env.get("JWT_SECRET", "")
        if not secret:
            raise WeKnoraPreprodConfigurationError("WeKnora JWT secret is unavailable")
        service_token = weknora_env.get("COGNARA_SERVICE_TOKEN", "")
        signing_key = weknora_env.get("COGNARA_SIGNING_KEY", "")
        if not service_token or not signing_key:
            raise WeKnoraPreprodConfigurationError(
                "F/G service token or signing key is unavailable"
            )
        return cls(
            mysql_host=_required_env("MYSQL_HOST"),
            mysql_port=int(_required_env("MYSQL_PORT")),
            mysql_database=_required_env("MYSQL_DATABASE"),
            mysql_user=_required_env("ABC_APP_USER"),
            mysql_password=_required_env("ABC_APP_PASSWORD"),
            weknora_database=Path(
                _required_env("WEKNORA_DB_PATH", "/opt/cognara/weknora.db")
            ),
            weknora_jwt_secret=secret.encode(),
            governance_service_token=service_token,
            governance_signing_key=signing_key.encode(),
            policy_file=Path(_required_env("ABC_PREPROD_POLICY_FILE")),
            approval_file=Path(_required_env("ABC_PREPROD_APPROVAL_FILE")),
            issuer=settings.issuer,
            audience=settings.audience,
        )


def _required_env(name: str, default: str = "") -> str:
    value = os.getenv(name, default).strip()
    if not value:
        raise WeKnoraPreprodConfigurationError(f"{name} is required")
    return value


def _read_env(path: Path) -> dict[str, str]:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        raise WeKnoraPreprodConfigurationError("environment file is unavailable") from None
    values = {}
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def _b64url(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


@dataclass(frozen=True, repr=False)
class WeKnoraEvidence:
    token: str = field(repr=False)
    tenant: str
    user: str
    context: SecurityContext = field(repr=False)


class WeKnoraAuthority:
    """Verify the local WeKnora HMAC token and expose only its durable identity."""

    def __init__(self, config: WeKnoraPreprodConfig):
        self._config = config

    def _claims(self, token: str) -> dict:
        if not isinstance(token, str) or len(token) > 8192:
            raise AuthorizationDenied()
        try:
            encoded_header, encoded_claims, encoded_signature = token.split(".")
            header = json.loads(_b64url(encoded_header))
            claims = json.loads(_b64url(encoded_claims))
            signature = _b64url(encoded_signature)
        except (ValueError, TypeError, json.JSONDecodeError):
            raise AuthorizationDenied() from None
        if type(header) is not dict or header.get("alg") != "HS256" or not isinstance(claims, dict):
            raise AuthorizationDenied()
        expected = hmac.new(
            self._config.weknora_jwt_secret,
            f"{encoded_header}.{encoded_claims}".encode(),
            "sha256",
        ).digest()
        if not hmac.compare_digest(expected, signature):
            raise AuthorizationDenied()
        now = int(datetime.now(UTC).timestamp())
        if (
            claims.get("type") != "access"
            or not isinstance(claims.get("exp"), int)
            or claims["exp"] <= now
            or "tenant_id" not in claims
            or not isinstance(claims.get("user_id"), str)
            or not claims["user_id"].strip()
        ):
            raise AuthorizationDenied()
        if claims.get("iss") is not None and claims["iss"] != self._config.issuer:
            raise AuthorizationDenied()
        if claims.get("aud") is not None and claims["aud"] != self._config.audience:
            raise AuthorizationDenied()
        return claims

    def _active_token(self, token: str) -> bool:
        try:
            with sqlite3.connect(self._config.weknora_database, timeout=2) as connection:
                connection.execute("PRAGMA query_only = ON")
                row = connection.execute(
                    """SELECT is_revoked FROM auth_tokens
                       WHERE token = ? AND token_type = 'access_token'
                       LIMIT 1""",
                    (token,),
                ).fetchone()
        except sqlite3.Error:
            return False
        return row is not None and row[0] == 0

    def request_evidence(self, request) -> WeKnoraEvidence | None:
        values = request.headers.getlist("authorization")
        if len(values) != 1:
            return None
        delegation = request.headers.get("x-delegation-token", "")
        if delegation:
            if not hmac.compare_digest(
                values[0], "Bearer " + self._config.governance_service_token
            ):
                return None
            return self._delegation_evidence(delegation)
        if not values[0].startswith("Bearer "):
            return None
        token = values[0].removeprefix("Bearer ")
        try:
            claims = self._claims(token)
        except AuthorizationDenied:
            return None
        if not self._active_token(token):
            return None
        tenant = str(claims["tenant_id"])
        user = claims["user_id"]
        context = SecurityContext(
            CallMode.DIRECT,
            Principal(PrincipalKind.USER, f"{tenant}/{user}"),
            None,
            f"weknora-preprod:{tenant}",
        )
        return WeKnoraEvidence(token, tenant, user, context)

    def _delegation_evidence(self, token: str) -> WeKnoraEvidence | None:
        try:
            encoded, encoded_signature = token.split(".")
            signature = _b64url(encoded_signature)
            expected = hmac.new(
                self._config.governance_signing_key, encoded.encode(), "sha256"
            ).digest()
            if not hmac.compare_digest(expected, signature):
                return None
            claims = json.loads(_b64url(encoded))
        except (ValueError, TypeError, json.JSONDecodeError):
            return None
        if (
            type(claims) is not dict
            or not isinstance(claims.get("expires"), int)
            or claims["expires"] <= int(datetime.now(UTC).timestamp())
            or claims.get("audience") != self._config.audience
            or not isinstance(claims.get("tenant_id"), str)
            or not claims["tenant_id"].strip()
            or not isinstance(claims.get("actor_user_id"), str)
            or not claims["actor_user_id"].strip()
        ):
            return None
        tenant, user = claims["tenant_id"], claims["actor_user_id"]
        application = claims.get("application_id")
        if application:
            if not isinstance(application, str):
                return None
            context = SecurityContext(
                CallMode.DELEGATED,
                Principal(PrincipalKind.USER, f"{tenant}/{user}"),
                Principal(PrincipalKind.APPLICATION, f"{tenant}/{application}"),
                f"g1-preprod:{tenant}",
            )
        else:
            context = SecurityContext(
                CallMode.DIRECT,
                Principal(PrincipalKind.USER, f"{tenant}/{user}"),
                None,
                f"g1-preprod:{tenant}",
            )
        return WeKnoraEvidence(token, tenant, user, context)

    def authenticate(self, evidence: object) -> SecurityContext | None:
        return evidence.context if type(evidence) is WeKnoraEvidence else None

    def verify_bearer(self, token: str) -> SecurityContext:
        claims = self._claims(token)
        if not self._active_token(token):
            raise AuthorizationDenied()
        tenant = str(claims["tenant_id"])
        return SecurityContext(
            CallMode.DIRECT,
            Principal(PrincipalKind.USER, f"{tenant}/{claims['user_id']}"),
            None,
            f"weknora-preprod:{tenant}",
        )


def _scopes(asset_id: str, owner: str, domain: str, model: str, version: str) -> tuple[str, ...]:
    return (
        "a4/catalog/consumer",
        f"a1/asset/{asset_id}",
        f"a3/subject/USER/{quote(owner, safe='')}",
        f"a1/ref/B1/MODEL/{domain}/{model}",
        f"b1/model/{domain}/{model}",
        f"b1/model/{domain}/{model}/version/{version}",
    )


class ExplicitGrantPolicy:
    """Exact pre-production grants; no wildcard or implicit administrator path."""

    def __init__(self, path: Path):
        self._path = path
        self._loaded = None
        self._mtime = None

    def _load(self) -> dict[str, dict[tuple[str, str], frozenset[str]]]:
        try:
            modified = self._path.stat().st_mtime_ns
            if self._loaded is not None and modified == self._mtime:
                return self._loaded
            raw = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            raise AuthorizationDenied() from None
        principals = raw.get("principals") if type(raw) is dict else None
        if type(principals) is not dict:
            raise AuthorizationDenied()
        grants: dict[str, dict[tuple[str, str], frozenset[str]]] = {}
        for subject, entry in principals.items():
            if not isinstance(subject, str) or type(entry) is not dict:
                raise AuthorizationDenied()
            assets = entry.get("assets")
            models = entry.get("models", [])
            if type(assets) is not list or not all(
                isinstance(value, str) and re.fullmatch(r"[a-f0-9]{32}", value)
                for value in assets
            ):
                raise AuthorizationDenied()
            by_target = {
                ("a4.discover", "a4.catalog"): frozenset({"a4/catalog/consumer"})
            }
            for asset_id in assets:
                scopes = frozenset(_scopes(asset_id, subject.split("/", 1)[-1], "", "", ""))
                for action, resource in (
                    ("a4.discover", "a4.catalog"),
                    ("a4.context.summary", "a4.asset"),
                    ("a4.context.standard", "a4.asset"),
                    ("a4.projection.read", "a4.asset"),
                    ("a4.associations.read", "a4.asset"),
                    ("a4.owner.read", "a4.asset"),
                    ("a123.read", "a123.asset"),
                    ("a6.read", "a6.lifecycle"),
                ):
                    previous = by_target.get((action, resource), frozenset())
                    by_target[(action, resource)] = previous | scopes
            for model in models:
                if type(model) is not dict or not all(
                    isinstance(model.get(field), str) and model[field]
                    for field in ("domain", "model", "version")
                ):
                    raise AuthorizationDenied()
                model_scope = f"b1/model/{model['domain']}/{model['model']}"
                version_scope = f"{model_scope}/version/{model['version']}"
                by_target[("b1.read", "b1.model")] = frozenset((model_scope,))
                by_target[("b1.read", "b1.version")] = frozenset((version_scope,))
            grants[subject] = by_target
        self._loaded, self._mtime = grants, modified
        return grants

    def grant(self, principal: Principal, request: AccessRequest) -> Grant | None:
        allowed = self._load().get(principal.subject, {}).get(
            (request.action, request.resource)
        )
        if allowed is None or not request.scope <= allowed:
            return None
        return Grant(principal, request.action, request.resource, request.scope)


class MySQLAssetIds:
    def __init__(self, connect, authority: WeKnoraAuthority):
        self._connect = connect
        self._authority = authority

    def asset_ids(self, evidence: object, view: View) -> tuple[str, ...]:
        if view is not View.CONSUMER or self._authority.authenticate(evidence) is None:
            raise AuthorizationDenied()
        connection = self._connect()
        try:
            cursor = connection.cursor()
            cursor.execute("SELECT asset_id FROM a1_asset ORDER BY asset_id")
            values = tuple(row[0] for row in cursor.fetchall())
        finally:
            connection.close()
        return values


class MySQLReviewEvidence:
    def __init__(self, connect, approval_file: Path):
        self._connect = connect
        self._approval_file = approval_file

    def verify(self, claim: ReviewClaim) -> ReviewerAuthorization:
        try:
            approval = json.loads(self._approval_file.read_text(encoding="utf-8"))
            now = datetime.now(UTC)
            valid_from = datetime.fromisoformat(approval["valid_from"])
            expires_at = datetime.fromisoformat(approval["expires_at"])
            if (
                approval.get("revoked") is not False
                or "b1.review" not in approval.get("actions", ())
                or not valid_from <= now < expires_at
                or claim.key.ref.domain != approval["domain"]
                or claim.key.ref.object_id != approval["model"]
                or claim.key.version != approval["version"]
                or claim.digest != approval["digest"]
                or claim.revision != 1
            ):
                return ReviewerAuthorization(claim, ReviewDecision.UNKNOWN)
            connection = self._connect()
            try:
                cursor = connection.cursor()
                cursor.execute(
                    """SELECT r.actors, r.created_at
                         FROM b1_review r
                         JOIN b1_version v ON v.id = r.version_id
                         JOIN b1_model m ON m.model_key = v.model_key
                        WHERE m.domain_key = %s AND m.model_key = %s
                          AND v.version_key = %s AND v.digest = %s
                          AND r.revision = %s AND r.outcome = 'APPROVED'""",
                    (
                        approval["domain"].encode(),
                        approval["model"].encode(),
                        approval["version"].encode(),
                        claim.digest,
                        claim.revision,
                    ),
                )
                row = cursor.fetchone()
            finally:
                connection.close()
            reviewed_at = claim.reviewed_at
            if reviewed_at.tzinfo is None:
                reviewed_at = reviewed_at.replace(tzinfo=UTC)
            expected = {
                "user": sha256(approval["operator"].encode()).hexdigest(),
                "application": sha256(approval["application"].encode()).hexdigest(),
            }
            observed = json.loads(row[0]) if row is not None else None
            stored_at = row[1].replace(tzinfo=UTC) if row is not None else None
            if (
                observed != expected
                or stored_at != reviewed_at
                or not valid_from <= reviewed_at <= now
            ):
                return ReviewerAuthorization(claim, ReviewDecision.UNKNOWN)
        except Exception:
            return ReviewerAuthorization(claim, ReviewDecision.UNKNOWN)
        return ReviewerAuthorization(
            claim, ReviewDecision.ALLOW, approval["reference"]
        )


class _ReadOnlyOptionalPorts:
    def read(self, *_):
        return None

    def resource(self, *_):
        return None

    def resolve(self, *_):
        return None

    def verify(self, *_):
        return None

    def record(self, *_):
        raise RuntimeError("audit persistence is not configured for this pre-production host")


def _connect(config: WeKnoraPreprodConfig):
    return mysql.connector.connect(
        host=config.mysql_host,
        port=config.mysql_port,
        database=config.mysql_database,
        user=config.mysql_user,
        password=config.mysql_password,
        connection_timeout=5,
        read_timeout=5,
        write_timeout=5,
    )


def _readiness(config: WeKnoraPreprodConfig, connect):
    required = frozenset(
        {
            "a1_asset",
            "a2_asset_metadata",
            "a3_asset_responsibility",
            "a4_search_projection",
            "a6_asset_lifecycle_event",
            "b1_model",
            "b1_version",
            "b1_review",
        }
    )
    connection = connect()
    try:
        cursor = connection.cursor()
        cursor.execute(
            "SELECT TABLE_NAME FROM information_schema.tables WHERE table_schema=DATABASE()"
        )
        present = {row[0] for row in cursor.fetchall()}
        cursor.execute("SELECT COUNT(*) FROM a1_asset")
        asset_count = cursor.fetchone()[0]
    finally:
        connection.close()
    if not required <= present or asset_count < 1:
        raise RuntimeError("pre-production asset schema is not ready")
    if not config.weknora_database.is_file():
        raise RuntimeError("WeKnora auth database is unavailable")
    if not config.policy_file.is_file() or not config.approval_file.is_file():
        raise RuntimeError("pre-production policy evidence is unavailable")


def build_bindings(settings: TrustedHostSettings) -> TrustedHostBindings:
    config = WeKnoraPreprodConfig.from_environment(settings)
    authority = WeKnoraAuthority(config)
    policy = ExplicitGrantPolicy(config.policy_file)
    dependencies = _ReadOnlyOptionalPorts()

    def connect():
        return _connect(config)

    providers = build_abc_providers(
        connections=AbcConnections(*(connect,) * 7),
        identity_provider=authority,
        policy_provider=policy,
        discovery_scope=MySQLAssetIds(connect, authority),
        reviewer_verifier=MySQLReviewEvidence(connect, config.approval_file),
        structure_reader=dependencies,
        resource_readiness=dependencies,
        deployment_resolver=dependencies,
        confirmation_authority=dependencies,
        scope_authority=dependencies,
        audit_port=dependencies,
        c2_limits=Limits(timeout=5, rows=100, response_bytes=1_000_000, max_offset=10_000, scope_iris=100),
    )
    return TrustedHostBindings(
        providers=providers,
        runtime=TrustedHttpRuntime(
            a4_evidence=authority.request_evidence,
            verify_bearer=authority.verify_bearer,
        ),
        readiness=lambda: _readiness(config, connect),
    )
