"""Temporary pre-production A/B/C host using WeKnora access tokens.

This adapter is intentionally named ``preprod``. It validates the existing
WeKnora HMAC access token and checks the durable token record in WeKnora's
auth database before exposing A4. It is not an OIDC/JWKS production identity
integration.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta, timezone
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

from cognitive_platform.abc_provider import (
    AbcConnections, AbcProviders, B2Dependencies, B3Dependencies, build_abc_providers,
)
from cognitive_platform.composition import TrustedHttpRuntime
from cognitive_platform.domains.a_assets.a123_model import AssetKind, ProfessionalRef, SubjectRef
from cognitive_platform.domains.a_assets.a4_model import A4Error, MAX_CANDIDATES, MAX_DISCOVERY_IDS, View, asset_key
from cognitive_platform.domains.a_assets.a6_service import (
    ReviewClaim,
    ReviewDecision,
    ReviewerAuthorization,
)
from cognitive_platform.domains.a_assets.be11_professional import B2Approval
from cognitive_platform.domains.a_assets.be13_professional import (
    B3Approval, MethodApproval, ResourceEffectivity,
)
from cognitive_platform.domains.b_cognition.b1_model import Model, Version
from cognitive_platform.domains.b_cognition.b2_model import B2Reference
from cognitive_platform.domains.b_cognition.b32_model import B3Reference
from cognitive_platform.domains.c_resources.c2_model import Limits
from cognitive_platform.domains.g_governance.access_control import AccessRequest, Grant
from cognitive_platform.preprod_c2 import PreprodC2Ports
from cognitive_platform.preprod_c2_registry import PreprodC2Registry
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


_B1_CANDIDATE_WRITES = frozenset({("b1.register", "b1.model"), ("b1.import", "b1.version"),
                                  ("a1.register", "a1.binding"), ("a3.assign", "a1.binding"),
                                  ("a6.activate", "a6.lifecycle"), ("b1.review", "b1.version")})

_PROJECTION_MAINTAINER = "a4-projection-maintenance"
_PROJECTION_READS = frozenset({
    ("a4.projection.read", "a4.asset"),
    ("a4.context.summary", "a4.asset"),
    ("a123.read", "a123.asset"),
    ("a6.read", "a6.lifecycle"),
    ("b1.read", "b1.model"),
    ("b1.read", "b1.version"),
    ("b1.list_versions", "b1.model"),
})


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
    projection_user: str = ""
    projection_password: str = field(default="", repr=False)

    @classmethod
    def from_environment(cls, settings: TrustedHostSettings) -> "WeKnoraPreprodConfig":
        if settings.identity_mode == "authkit-p2":
            settings.validate()
            # Legacy WeKnora credentials are not loaded in this mode.
            if (_required_env("MYSQL_HOST") != "127.0.0.1"
                    or _required_env("MYSQL_PORT") != "3306"
                    or _required_env("MYSQL_DATABASE") != "cognitive_platform_metadata"
                    or _required_env("ABC_APP_USER") != "p2_479_meta_app"
                    or os.getenv("ABC_A4_PROJECTION_USER") or os.getenv("ABC_A4_PROJECTION_PASSWORD")
                    or os.getenv("ABC_C2_MYSQL_USER") or os.getenv("ABC_C2_MYSQL_PASSWORD")
                    or os.getenv("ABC_C2_MANIFEST_FILE") or os.getenv("ABC_C2_MANIFEST_FILES")
                    or os.getenv("ABC_PREPROD_EXTRA_APPROVAL_FILES")):
                raise WeKnoraPreprodConfigurationError("P2 enterprise credentials must be isolated")
            key = bytes.fromhex(_required_env("ABC_P2_CURSOR_KEY"))
            if len(key) != 32:
                raise WeKnoraPreprodConfigurationError("P2 cursor key unavailable")
            return cls(
                mysql_host="127.0.0.1", mysql_port=3306, mysql_database="cognitive_platform_metadata",
                mysql_user="p2_479_meta_app", mysql_password=_required_env("ABC_APP_PASSWORD"),
                weknora_database=Path("/nonexistent"), weknora_jwt_secret=b"",
                governance_service_token="", governance_signing_key=key,
                policy_file=Path(_required_env("ABC_PREPROD_POLICY_FILE")),
                approval_file=Path(_required_env("ABC_PREPROD_APPROVAL_FILE")),
                issuer=settings.issuer, audience=settings.audience,
            )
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
        projection_user = os.getenv("ABC_A4_PROJECTION_USER", "").strip()
        projection_password = os.getenv("ABC_A4_PROJECTION_PASSWORD", "")
        if bool(projection_user) != bool(projection_password):
            raise WeKnoraPreprodConfigurationError("A4 projection account requires both user and password")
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
            projection_user=projection_user,
            projection_password=projection_password,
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


def _a4_cursor_key(signing_key: bytes) -> bytes:
    if type(signing_key) is not bytes or len(signing_key) < 16:
        raise WeKnoraPreprodConfigurationError("A4 cursor signing key is unavailable")
    return sha256(b"A4 discovery cursor\0" + signing_key).digest()


@dataclass(frozen=True, repr=False)
class WeKnoraEvidence:
    token: str = field(repr=False)
    tenant: str
    user: str
    context: SecurityContext = field(repr=False)


@dataclass(frozen=True, repr=False)
class _ProjectionEvidence:
    authority: object
    asset_id: str


class WeKnoraAuthority:
    """Verify the local WeKnora HMAC token and expose only its durable identity."""

    def __init__(self, config: WeKnoraPreprodConfig):
        self._config = config
        self._projection_authority = object()

    def projection_evidence(self, asset_id: str) -> object:
        return _ProjectionEvidence(self._projection_authority, asset_id)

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
        try:
            return self._bearer_evidence(values[0].removeprefix("Bearer "))
        except AuthorizationDenied:
            return None

    def _bearer_evidence(self, token: str) -> WeKnoraEvidence:
        claims = self._claims(token)
        if not self._active_token(token):
            raise AuthorizationDenied()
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
        if len(token) > 8192:
            return None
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
        if type(evidence) is _ProjectionEvidence:
            if evidence.authority is not self._projection_authority or not asset_key(evidence.asset_id):
                return None
            principal = Principal(PrincipalKind.USER, f"{_PROJECTION_MAINTAINER}:{evidence.asset_id}")
            return SecurityContext(CallMode.DIRECT, principal, None, _PROJECTION_MAINTAINER)
        if type(evidence) is not WeKnoraEvidence or type(evidence.token) is not str:
            return None
        try:
            current = (self._delegation_evidence(evidence.token) if evidence.token.count(".") == 1
                       else self._bearer_evidence(evidence.token))
        except AuthorizationDenied:
            return None
        return current.context if current == evidence else None

    def verify_bearer(self, token: str) -> WeKnoraEvidence:
        return self._bearer_evidence(token)


def _scopes(asset_id: str, owner: str, domain: str, model: str, version: str) -> tuple[str, ...]:
    return (
        "a4/catalog/consumer",
        f"a1/asset/{asset_id}",
        f"a3/subject/USER/{quote(owner, safe='')}",
        "a3/subject/USER/abc-val-steward",
        f"a1/ref/B1/MODEL/{domain}/{model}",
        f"b1/model/{domain}/{model}",
        f"b1/model/{domain}/{model}/version/{version}",
    )


class ExplicitGrantPolicy:
    """Exact pre-production grants; no wildcard or implicit administrator path."""

    def __init__(self, path: Path, connect=None, *, p2_same_reviewer_subject=None):
        self._path = path
        self._connect = connect
        self._p2_same_reviewer_subject = p2_same_reviewer_subject
        self._loaded = None
        self._mtime = None
        self._c2 = None

    def _professional_scopes(self, asset_id: str) -> dict[tuple[str, str], frozenset[str]]:
        if self._connect is None:
            return {}
        connection = self._connect()
        try:
            cursor = connection.cursor(dictionary=True)
            cursor.execute("SELECT module_code, object_type, object_id, domain_key FROM a1_asset WHERE asset_id=%s", (asset_id,))
            row = cursor.fetchone()
        except (AttributeError, TypeError):
            # Some composition tests use a non-SQL sentinel connection.
            return {}
        finally:
            close = getattr(connection, "close", None)
            if close:
                close()
        if not row:
            return {}
        module, object_type, object_id = row["module_code"], row["object_type"], row["object_id"]
        targets: dict[tuple[str, str], frozenset[str]] = {}
        if module == "B2":
            scope = f"b2/{object_type.lower()}/{object_id}"
            scopes = frozenset({scope, f"{scope}/version/1", "b2/domain/supply-chain"})
            for action in ("b2.read", "b2.list"):
                targets[(action, "b2.definition")] = scopes
        elif module == "B3" and object_type == "ANALYSIS_METHOD":
            scope = f"b32/method/{object_id}"
            targets[("b32.read", "b32.method")] = frozenset({scope, f"{scope}/version/1", "b32/domain/supply-chain"})
        elif module == "C1":
            scope = f"c1/resource/{object_id}"
            targets[("c1.read", "c1.metadata")] = frozenset({scope, "c1/source/abc-val-business-source"})
            targets[("a1.read", "a1.binding")] = frozenset({f"a1/ref/C1/DATA_RESOURCE/{object_id}"})
        return targets

    def _load(self) -> dict[str, dict[tuple[str, str], frozenset[str]]]:
        try:
            modified = self._path.stat().st_mtime_ns
            if self._loaded is not None and modified == self._mtime:
                return self._loaded
            raw = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            raise AuthorizationDenied() from None
        c2 = raw.get("c2") if type(raw) is dict else None
        if c2 is not None and (
            type(c2) is not dict
            or not all(isinstance(c2.get(name), str) and c2[name].strip()
                       for name in ("asset_id", "mapping_id", "query_id", "source_id", "dependency_revision"))
            or re.fullmatch(r"[a-f0-9]{32}", c2["asset_id"]) is None
            or type(c2.get("resource_ids")) is not list
            or not 1 <= len(c2["resource_ids"]) <= 32
            or not all(isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", value)
                       for value in c2["resource_ids"])
            or re.fullmatch(r"[a-f0-9]{64}", c2["dependency_revision"]) is None
        ):
            raise AuthorizationDenied()
        self._c2 = c2
        additional_c2 = raw.get("additional_c2", []) if type(raw) is dict else []
        if (type(additional_c2) is not list or len(additional_c2) > 7 or any(
                type(binding) is not dict
                or not all(isinstance(binding.get(name), str)
                           and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", binding[name])
                           for name in ("mapping_id", "query_id", "source_id"))
                or re.fullmatch(r"[a-f0-9]{32}", str(binding.get("asset_id", ""))) is None
                or re.fullmatch(r"[a-f0-9]{64}", str(binding.get("dependency_revision", ""))) is None
                or type(binding.get("resource_ids")) is not list
                or not 1 <= len(binding["resource_ids"]) <= 32
                or not all(isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", value)
                           for value in binding["resource_ids"])
                for binding in additional_c2)):
            raise AuthorizationDenied()
        c2_bindings = ([c2] if c2 is not None else []) + additional_c2
        if len({binding["asset_id"] for binding in c2_bindings}) != len(c2_bindings):
            raise AuthorizationDenied()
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
                    ("a4.context.execution_context", "a4.asset"),
                    ("a4.projection.read", "a4.asset"),
                    ("a4.associations.read", "a4.asset"),
                    ("a5.association.read", "a5.association"),
                    ("a4.owner.read", "a4.asset"),
                    ("a123.read", "a123.asset"),
                    ("a6.read", "a6.lifecycle"),
                ):
                    previous = by_target.get((action, resource), frozenset())
                    by_target[(action, resource)] = previous | scopes
                for target, scopes in self._professional_scopes(asset_id).items():
                    by_target[target] = by_target.get(target, frozenset()) | scopes
            for model in models:
                if type(model) is not dict or not all(
                    isinstance(model.get(field), str) and model[field]
                    for field in ("domain", "model", "version")
                ):
                    raise AuthorizationDenied()
                model_scope = f"b1/model/{model['domain']}/{model['model']}"
                version_scope = f"{model_scope}/version/{model['version']}"
                for action, resource, scope in (
                    ("b1.read", "b1.model", model_scope),
                    ("b1.list_versions", "b1.model", model_scope),
                    ("b1.read", "b1.version", version_scope),
                ):
                    target = (action, resource)
                    by_target[target] = by_target.get(target, frozenset()) | {scope}
            # Candidate authoring is opt-in and scoped to a named user and exact
            # B1 selectors. It never supplies review, activation or application
            # privileges. The domain service still validates the package.
            candidates = entry.get("b1_candidate_imports", [])
            if (type(candidates) is not list or len(candidates) > MAX_CANDIDATES
                    or (candidates and (subject == _PROJECTION_MAINTAINER
                                        or not re.fullmatch(r"[^/\s*]+/[^/\s*]+", subject)))):
                raise AuthorizationDenied()
            for candidate in candidates:
                if type(candidate) is not dict or set(candidate) != {"domain", "model", "version"}:
                    raise AuthorizationDenied()
                version = Version(Model(candidate["domain"], candidate["model"]), candidate["version"])
                if not version.valid():
                    raise AuthorizationDenied()
                for action, resource, scope in (
                    ("b1.register", "b1.model", version.model.scope()),
                    ("b1.import", "b1.version", version.scope()),
                ):
                    target = (action, resource)
                    by_target[target] = by_target.get(target, frozenset()) | {scope}
            registrations = entry.get("b1_asset_registrations", [])
            activations = entry.get("b1_lifecycle_activations", [])
            for entries in (registrations, activations):
                if (type(entries) is not list or len(entries) > MAX_CANDIDATES
                        or (entries and not re.fullmatch(r"[^/\s*]+/[^/\s*]+", subject))):
                    raise AuthorizationDenied()
            for registration in registrations:
                if type(registration) is not dict or set(registration) != {"domain", "model"}:
                    raise AuthorizationDenied()
                model = Model(registration["domain"], registration["model"])
                if not model.valid() or model.scope() not in by_target.get(("b1.read", "b1.model"), ()):
                    raise AuthorizationDenied()
                ref = ProfessionalRef(AssetKind.B1_MODEL, model.model, model.domain).scope()
                owner = SubjectRef("USER", subject).scope()
                for action, scopes in (("a1.register", {ref}), ("a1.read", {ref}),
                                       ("a3.assign", {ref, owner})):
                    target = (action, "a1.binding")
                    by_target[target] = by_target.get(target, frozenset()) | scopes
            for activation in activations:
                if (type(activation) is not dict or set(activation) != {"asset_id", "domain", "model", "version"}
                        or activation["asset_id"] not in assets):
                    raise AuthorizationDenied()
                version = Version(Model(activation["domain"], activation["model"]), activation["version"])
                if not version.valid() or version.scope() not in by_target.get(("b1.read", "b1.version"), ()):
                    raise AuthorizationDenied()
                target = ("a6.activate", "a6.lifecycle")
                by_target[target] = by_target.get(target, frozenset()) | {
                    f"a1/asset/{activation['asset_id']}", version.scope()}
            review_versions = entry.get("b1_review_versions", [])
            if (type(review_versions) is not list or len(review_versions) > MAX_CANDIDATES
                    or (review_versions and not re.fullmatch(r"[^/\s*]+/[^/\s*]+", subject))):
                raise AuthorizationDenied()
            for review in review_versions:
                if type(review) is not dict or set(review) != {"domain", "model", "version"}:
                    raise AuthorizationDenied()
                version = Version(Model(review["domain"], review["model"]), review["version"])
                if not version.valid() or version.scope() not in by_target.get(("b1.read", "b1.version"), ()):
                    raise AuthorizationDenied()
                conflict = (version.model.scope() in by_target.get(("b1.register", "b1.model"), ())
                            or version.scope() in by_target.get(("a6.activate", "a6.lifecycle"), ())
                            or ProfessionalRef(AssetKind.B1_MODEL, version.model.model, version.model.domain).scope()
                                in by_target.get(("a1.register", "a1.binding"), ()))
                # Test-only opt-in from the isolated host configuration, not
                # from the caller or from the grants document.
                p2_exception = (subject == self._p2_same_reviewer_subject
                                and version == Version(Model("supply-chain", "supply-chain"), "1.3.0"))
                if conflict and not p2_exception:
                    raise AuthorizationDenied()
                target = ("b1.review", "b1.version")
                by_target[target] = by_target.get(target, frozenset()) | {version.scope()}
            for binding in c2_bindings:
                if binding["asset_id"] not in assets:
                    continue
                asset_scope = f"a1/asset/{binding['asset_id']}"
                mapping_scope = f"a5/mapping/{binding['mapping_id']}"
                source_scope = f"c1/source/{binding['source_id']}"
                resource_scopes = frozenset(f"c1/resource/{value}" for value in binding["resource_ids"])
                dependency_scope = (
                    f"a4/dependency/be08.query/{binding['query_id']}/{binding['dependency_revision']}"
                )
                c2_scopes = frozenset((asset_scope, mapping_scope))
                for target, approved in {
                    ("c2.read", "c2.runtime"): c2_scopes, ("c2.query", "c2.runtime"): c2_scopes,
                    ("c1.read", "c1.metadata"): {source_scope} | resource_scopes,
                    ("a5.read", "a5.mapping"): {mapping_scope} | resource_scopes,
                    ("a5.derive", "a5.mapping"): {mapping_scope} | resource_scopes,
                    ("a4.execution.references", "a4.asset"): {asset_scope, dependency_scope},
                }.items():
                    by_target[target] = by_target.get(target, frozenset()) | approved
            grants[subject] = by_target
        self._loaded, self._mtime = grants, modified
        return grants

    def grant(self, principal: Principal, request: AccessRequest) -> Grant | None:
        grants = self._load()
        target = (request.action, request.resource)
        subject = principal.subject
        # Even an application sharing the same identifier as a user cannot
        # acquire candidate authoring permissions from the user entry.
        if target in _B1_CANDIDATE_WRITES and principal.kind is not PrincipalKind.USER:
            return None
        prefix = f"{_PROJECTION_MAINTAINER}:"
        if subject.startswith(prefix) and asset_key(asset_id := subject.removeprefix(prefix)):
            scope = f"a1/asset/{asset_id}"
            maintenance = grants.get(_PROJECTION_MAINTAINER, {})
            if (principal.kind is not PrincipalKind.USER or target not in _PROJECTION_READS
                    or scope not in maintenance.get(("a4.projection.read", "a4.asset"), ())):
                return None
            if request.resource in ("a4.asset", "a123.asset", "a6.lifecycle") and request.scope != {scope}:
                return None
            subject = _PROJECTION_MAINTAINER
        allowed = grants.get(subject, {}).get(target)
        if allowed is None or not request.scope <= allowed:
            return None
        return Grant(principal, request.action, request.resource, request.scope)

    def consumer_asset_ids(self, context: SecurityContext) -> tuple[str, ...]:
        grants = self._load()
        principals = (context.user,) if context.client is None else (context.user, context.client)
        allowed = []
        for principal in principals:
            targets = grants.get(principal.subject, {})
            discover = targets.get(("a4.discover", "a4.catalog"), frozenset())
            if "a4/catalog/consumer" not in discover:
                raise AuthorizationDenied()
            allowed.append(
                discover & targets.get(("a123.read", "a123.asset"), frozenset())
                & targets.get(("a6.read", "a6.lifecycle"), frozenset())
            )
        prefix = "a1/asset/"
        assets = tuple(sorted(scope.removeprefix(prefix)
                              for scope in frozenset.intersection(*allowed) if scope.startswith(prefix)))
        if len(assets) > MAX_DISCOVERY_IDS:
            raise A4Error("UNAVAILABLE")
        return assets

    def model_candidates(self, context: SecurityContext) -> tuple[Model, ...]:
        grants = self._load()
        principals = (context.user,) if context.client is None else (context.user, context.client)
        allowed = []
        for principal in principals:
            targets = grants.get(principal.subject)
            if targets is None:
                raise AuthorizationDenied()
            allowed.append(
                targets.get(("b1.read", "b1.model"), frozenset())
                & targets.get(("b1.list_versions", "b1.model"), frozenset())
            )
        prefix = "b1/model/"
        models = []
        for scope in frozenset.intersection(*allowed):
            if not scope.startswith(prefix):
                continue
            parts = scope.removeprefix(prefix).split("/")
            if len(parts) != 2:
                continue
            model = Model(parts[0], parts[1])
            if model.valid():
                models.append(model)
        if len(models) > MAX_CANDIDATES:
            raise AuthorizationDenied()
        return tuple(sorted(set(models), key=lambda item: (item.domain, item.model)))


class PreprodSelfResponsibility:
    """Permit only a live, directly authenticated user to own their own asset.

    The exact model and owner must also pass A1/A3 authorization. No group,
    delegated application or arbitrary owner assignment is enabled here.
    """

    def __init__(self, authority):
        self._authority = authority

    def eligible(self, evidence, subject):
        context = self._authority.authenticate(evidence)
        return bool(context is not None and context.mode is CallMode.DIRECT
                    and context.client is None and type(subject) is SubjectRef
                    and subject.kind == "USER" and subject.subject == context.user.subject)


class PreprodDiscoveryScope:
    batched_discovery = True

    def __init__(self, authority: WeKnoraAuthority, policy: ExplicitGrantPolicy):
        self._authority = authority
        self._policy = policy

    def asset_ids(self, evidence: object, view: View) -> tuple[str, ...]:
        context = self._authority.authenticate(evidence)
        if view is not View.CONSUMER or context is None:
            raise AuthorizationDenied()
        return self._policy.consumer_asset_ids(context)


class PreprodModelScope:
    def __init__(self, authority: WeKnoraAuthority, policy: ExplicitGrantPolicy):
        self._authority = authority
        self._policy = policy

    def __call__(self, evidence: object) -> tuple[Model, ...]:
        context = self._authority.authenticate(evidence)
        if context is None:
            raise AuthorizationDenied()
        return self._policy.model_candidates(context)


class MySQLReviewEvidence:
    def __init__(self, connect, approval_file: Path, *, p2_legacy_review_offset=None):
        self._connect = connect
        self._approval_file = approval_file
        self._p2_legacy_review_offset = p2_legacy_review_offset

    def verify(self, claim: ReviewClaim) -> ReviewerAuthorization:
        try:
            approval = json.loads(self._approval_file.read_text(encoding="utf-8"))
            now = datetime.now(UTC)
            valid_from = datetime.fromisoformat(approval["valid_from"])
            expires_at = datetime.fromisoformat(approval["expires_at"])
            review_revision = approval.get("review_revision", 1)
            reference = approval["reference"]
            if (
                approval.get("revoked") is not False
                or "b1.review" not in approval.get("actions", ())
                or not valid_from <= now < expires_at
                or claim.key.ref.domain != approval["domain"]
                or claim.key.ref.object_id != approval["model"]
                or claim.key.version != approval["version"]
                or claim.digest != approval["digest"]
                or type(review_revision) is not int
                or claim.revision != review_revision
                or not isinstance(reference, str)
                or re.fullmatch(r"[A-Za-z0-9._-]{1,128}", reference) is None
            ):
                return ReviewerAuthorization(claim, ReviewDecision.UNKNOWN)
            connection = self._connect()
            try:
                cursor = connection.cursor()
                # The isolated existing #479 DATETIME was written by MySQL
                # in UTC+08:00. Only this explicit legacy proof uses local
                # storage time; confirm the session offset in the same read.
                local_offset = self._p2_legacy_review_offset
                if local_offset is not None and (
                    local_offset != 28800 or approval.get("identity_mode") != "direct"
                    or reference != "p2-479-v130-review-20270102"
                    or (approval["domain"], approval["model"], approval["version"]) !=
                       ("supply-chain", "supply-chain", "1.3.0")
                ):
                    return ReviewerAuthorization(claim, ReviewDecision.UNKNOWN)
                offset_column = ", TIMESTAMPDIFF(SECOND,UTC_TIMESTAMP(),NOW())" if local_offset is not None else ""
                cursor.execute(
                    "SELECT r.actors, r.created_at" + offset_column + """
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
            storage_zone = UTC
            if self._p2_legacy_review_offset is not None:
                if (row is None or len(row) != 3 or row[2] != self._p2_legacy_review_offset
                        or reviewed_at.tzinfo is not None or row[1].tzinfo is not None):
                    return ReviewerAuthorization(claim, ReviewDecision.UNKNOWN)
                storage_zone = timezone(timedelta(seconds=self._p2_legacy_review_offset))
            if reviewed_at.tzinfo is None:
                reviewed_at = reviewed_at.replace(tzinfo=storage_zone).astimezone(UTC)
            expected = {"user": sha256(approval["operator"].encode()).hexdigest()}
            # Legacy and delegated proofs retain the dual identity requirement.
            # A named human reviewer is accepted only under an explicit direct
            # authority record with no application identity.
            if approval.get("identity_mode") == "direct":
                if "application" in approval:
                    return ReviewerAuthorization(claim, ReviewDecision.UNKNOWN)
            elif approval.get("identity_mode", "delegated") == "delegated":
                expected["application"] = sha256(approval["application"].encode()).hexdigest()
            else:
                return ReviewerAuthorization(claim, ReviewDecision.UNKNOWN)
            observed = json.loads(row[0]) if row is not None else None
            stored_at = row[1].replace(tzinfo=storage_zone).astimezone(UTC) if row is not None else None
            if (
                observed != expected
                or stored_at != reviewed_at
                or not valid_from <= reviewed_at <= now
            ):
                return ReviewerAuthorization(claim, ReviewDecision.UNKNOWN)
        except Exception:
            return ReviewerAuthorization(claim, ReviewDecision.UNKNOWN)
        return ReviewerAuthorization(claim, ReviewDecision.ALLOW, reference)


class ReviewedPackageEvidence:
    """Route approval verification by exact reviewed package; never union claims."""

    def __init__(self, connect, base: Path, extras: str):
        extra_paths = tuple(Path(p.strip()) for p in extras.split(",") if p.strip()) if extras else ()
        if len(extra_paths) > 7 or any(not p.is_absolute() for p in extra_paths):
            raise WeKnoraPreprodConfigurationError("Invalid supplemental B1 approval paths")
        self._verifiers = {}
        try:
            for path in (base, *extra_paths):
                data = json.loads(path.read_text(encoding="utf-8"))
                key = tuple(data[k] for k in ("domain", "model", "version", "digest"))
                if not all(isinstance(k, str) and k for k in key) or key in self._verifiers:
                    raise ValueError
                self._verifiers[key] = MySQLReviewEvidence(connect, path)
        except (OSError, KeyError, TypeError, ValueError):
            raise WeKnoraPreprodConfigurationError("Invalid or duplicate B1 approval binding") from None

    def verify(self, claim: ReviewClaim) -> ReviewerAuthorization:
        key = (claim.key.ref.domain, claim.key.ref.object_id, claim.key.version, claim.digest)
        verifier = self._verifiers.get(key)
        # The selected verifier rereads its file and validates revocation, live
        # clock, review revision and SQL actors; a replaced file cannot add scope.
        return verifier.verify(claim) if verifier else ReviewerAuthorization(claim, ReviewDecision.UNKNOWN)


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


def _connect_c2(config: WeKnoraPreprodConfig):
    user = os.getenv("ABC_C2_MYSQL_USER", "").strip() or config.mysql_user
    password = os.getenv("ABC_C2_MYSQL_PASSWORD", "") or config.mysql_password
    return mysql.connector.connect(
        host=config.mysql_host,
        port=config.mysql_port,
        database=config.mysql_database,
        user=user,
        password=password,
        connection_timeout=5,
        read_timeout=10,
        write_timeout=10,
    )


def _readiness(config: WeKnoraPreprodConfig, connect, *, require_assets=True):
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
    if not required <= present or (require_assets and asset_count < 1):
        raise RuntimeError("pre-production asset schema is not ready")
    if config.weknora_jwt_secret and not config.weknora_database.is_file():
        raise RuntimeError("WeKnora auth database is unavailable")
    if not config.policy_file.is_file() or not config.approval_file.is_file():
        raise RuntimeError("pre-production policy evidence is unavailable")


class A6ProfessionalReviews:
    """Read B2/B3/C1 professional review evidence from the A6 lifecycle journal."""

    def __init__(self, connect):
        self._connect = connect

    def _event(self, kind, object_id, revision, digest):
        connection = self._connect()
        try:
            cursor = connection.cursor(dictionary=True)
            cursor.execute(
                """SELECT professional_kind, professional_object, professional_version,
                          version_digest, review_revision, review_ref, activated_revision
                     FROM a6_asset_lifecycle_event
                    WHERE professional_kind=%s AND professional_object=%s
                      AND asset_status='EFFECTIVE'
                 ORDER BY revision DESC LIMIT 1""",
                (kind, object_id),
            )
            row = cursor.fetchone()
        finally:
            connection.close()
        if not row or str(row["professional_version"]) != str(revision):
            return None
        if digest and row["version_digest"] != digest:
            return None
        return row

    def b2(self, evidence, reference):
        kind = f"B2_{getattr(reference.kind, 'value', reference.kind)}"
        row = self._event(kind, reference.object_id, reference.revision, reference.digest)
        return None if row is None else B2Approval(reference, int(row["review_revision"]), str(row["review_ref"]))

    def method(self, evidence, object_id, revision, digest):
        row = self._event("B32_METHOD", object_id, revision, digest)
        return None if row is None else MethodApproval(object_id, revision, digest, int(row["review_revision"]), str(row["review_ref"]))

    def b3(self, evidence, reference):
        kind = f"B3_{getattr(reference.kind, 'value', reference.kind).replace('.', '_')}"
        row = self._event(kind, reference.object_id, reference.revision, reference.digest)
        return None if row is None else B3Approval(reference, int(row["review_revision"]), str(row["review_ref"]))

    def resource(self, evidence, reference):
        row = self._event("C1_RESOURCE", reference.resource_id, reference.revision, "")
        return None if row is None else ResourceEffectivity(reference, int(row["activated_revision"] or row["review_revision"]))


class _B2Reviews:
    def __init__(self, reader):
        self._reader = reader

    def read_approval(self, evidence, reference):
        return self._reader.b2(evidence, reference)


class _B32Reviews:
    def __init__(self, reader):
        self._reader = reader

    def read(self, evidence, object_id, revision, digest):
        return self._reader.method(evidence, object_id, revision, digest)


class _B3Reviews:
    def __init__(self, reader):
        self._reader = reader

    def read(self, evidence, reference):
        return self._reader.b3(evidence, reference)


class _ResourceReader:
    def __init__(self, reader):
        self._reader = reader

    def read(self, evidence, key):
        return self._reader.resource(evidence, key)


def build_bindings(settings: TrustedHostSettings) -> TrustedHostBindings:
    config = WeKnoraPreprodConfig.from_environment(settings)
    if settings.identity_mode == "authkit-p2":
        from cognitive_platform.p2_enterprise_identity import EnterpriseAuthority
        authority = EnterpriseAuthority(_required_env("ABC_P2_ENTERPRISE_SUBJECT"))
    else:
        authority = WeKnoraAuthority(config)
    same_reviewer = os.getenv("ABC_P2_SAME_REVIEWER_SUBJECT", "").strip()
    if same_reviewer and (settings.environment != "preprod"
                          or config.mysql_database != "cognitive_platform_metadata"
                          or not re.fullmatch(r"[^/\s*]+/[^/\s*]+", same_reviewer)):
        raise WeKnoraPreprodConfigurationError("P2 same-reviewer exception requires exact isolated preprod identity")
    policy = ExplicitGrantPolicy(config.policy_file, lambda: _connect(config),
                                 p2_same_reviewer_subject=same_reviewer or None)
    term_drafts = None
    if settings.identity_mode == "authkit-p2" and os.getenv("ABC_P2_PHASE") == "terms":
        from cognitive_platform import p2_native_terms as p2terms
        forms = p2terms.load_inputs(Path(_required_env("ABC_P2_TERMS_FILE")))
        policy = p2terms.ExactDraftPolicy(policy, authority.subject, forms)
        term_drafts = p2terms.dependencies(lambda: _connect(config))
    dependencies = _ReadOnlyOptionalPorts()

    def connect():
        return _connect(config)

    projection_config = (
        replace(config, mysql_user=config.projection_user, mysql_password=config.projection_password)
        if config.projection_user else config
    )

    def connect_projection():
        return _connect(projection_config)

    c2_manifest = os.getenv("ABC_C2_MANIFEST_FILE", "").strip()
    c2_manifests = os.getenv("ABC_C2_MANIFEST_FILES", "").strip()
    if c2_manifest and c2_manifests:
        raise WeKnoraPreprodConfigurationError("Configure only one C2 manifest setting")
    c2_ports = (PreprodC2Registry.from_setting(c2_manifests, connect) if c2_manifests else
                PreprodC2Ports(Path(c2_manifest), connect) if c2_manifest else None)
    optional = c2_ports or dependencies
    reviews = A6ProfessionalReviews(connect)
    extra_approval_files = os.getenv("ABC_PREPROD_EXTRA_APPROVAL_FILES", "").strip()
    # Fixed offset proven for the already-recorded #479 review on the
    # isolated MySQL instance. Non-P2 adapters retain existing UTC semantics.
    p2_offset = 28800 if settings.identity_mode == "authkit-p2" and os.getenv("ABC_P2_PHASE") in ("activate", "c1", "terms") else None
    b1_approval = (ReviewedPackageEvidence(connect, config.approval_file, extra_approval_files)
                   if extra_approval_files else MySQLReviewEvidence(connect, config.approval_file,
                                                                     p2_legacy_review_offset=p2_offset))

    providers = build_abc_providers(
        connections=AbcConnections(
            connect, connect_projection, connect, connect, connect, connect,
            lambda: _connect_c2(config),
        ),
        identity_provider=authority,
        policy_provider=policy,
        discovery_scope=PreprodDiscoveryScope(authority, policy),
        reviewer_verifier=b1_approval,
        responsibility_directory=PreprodSelfResponsibility(authority),
        structure_reader=optional,
        resource_readiness=optional,
        deployment_resolver=c2_ports.deployment_resolver if c2_ports is not None else dependencies,
        confirmation_authority=dependencies,
        scope_authority=c2_ports.scope_authority if c2_ports is not None else dependencies,
        audit_port=optional,
        c2_limits=Limits(timeout=5, rows=100, response_bytes=1_000_000, max_offset=10_000, scope_iris=100),
        cursor_key=_a4_cursor_key(config.governance_signing_key),
        projection_evidence=authority.projection_evidence if config.projection_user else None,
        version_compatibility=c2_ports,
        b2=B2Dependencies(connect, _B2Reviews(reviews)),
        term_workbench=term_drafts,
        b3=B3Dependencies(
            connect, _B32Reviews(reviews), _B3Reviews(reviews),
            resource_effectivity=_ResourceReader(reviews),
        ),
        execution_references=c2_ports.execution_references if c2_ports is not None else None,
    )
    if c2_ports is not None:
        c2_ports.bind(providers)

    def readiness():
        _readiness(config, connect)
        if c2_ports is not None:
            c2_ports.ready()

    return TrustedHostBindings(
        providers=providers,
        runtime=TrustedHttpRuntime(
            a4_evidence=authority.request_evidence,
            verify_bearer=authority.verify_bearer,
            model_scope=PreprodModelScope(authority, policy),
        ),
        readiness=readiness,
    )


def projection_maintenance_from_env() -> AbcProviders:
    """Compose the same maintenance port as the running pre-production host."""
    settings = TrustedHostSettings.from_env()
    if settings.environment != "preprod" or settings.adapter != f"{__name__}:build_bindings":
        raise WeKnoraPreprodConfigurationError("A4 maintenance requires the configured pre-production adapter")
    providers = build_bindings(settings).providers
    if providers.rebuild_projection is None:
        raise WeKnoraPreprodConfigurationError("A4 projection account is not configured")
    return providers
