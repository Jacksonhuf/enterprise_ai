"""Resolve cognitive assets through the trusted A/B/C A4 host.

The resolver is opt-in. When ``DE_A4_MODE`` is absent or ``legacy`` the
existing F/G validation catalogue remains unchanged.
"""

from __future__ import annotations

import os
import re
from typing import Any
from urllib.parse import quote, urlsplit

import httpx

from .b2_binding import registered_handler
from .errors import DeError
from .fg_json_store import loads_json


MAX_A4_RESPONSE_BYTES = 1024 * 1024
ASSET_ID = re.compile(r"^[a-f0-9]{32}$")
TOKEN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$")
DIGEST = re.compile(r"^[a-f0-9]{64}$")
_LEVELS = frozenset({"SUMMARY", "STANDARD", "EXECUTION_CONTEXT"})


def _mode() -> str:
    mode = os.getenv("DE_A4_MODE", "legacy").strip().lower()
    if mode not in ("legacy", "abc"):
        raise RuntimeError("DE_A4_MODE must be legacy or abc")
    return mode


def _base_url() -> str:
    raw = os.getenv("DE_A4_URL", "").strip()
    parsed = urlsplit(raw)
    if (
        parsed.scheme not in ("http", "https")
        or not parsed.netloc
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
    ):
        raise RuntimeError(
            "DE_A4_URL must be an HTTP(S) base URL without userinfo, query or fragment"
        )
    return raw.rstrip("/")


def validate_config() -> None:
    if _mode() == "abc":
        _base_url()
        timeout = os.getenv("DE_A4_TIMEOUT_SECONDS", "8")
        try:
            value = float(timeout)
        except ValueError as error:
            raise RuntimeError("DE_A4_TIMEOUT_SECONDS must be numeric") from error
        if not 0.1 <= value <= 30:
            raise RuntimeError("DE_A4_TIMEOUT_SECONDS must be between 0.1 and 30")


def configured() -> "A4AssetResolver | None":
    return A4AssetResolver.from_env() if _mode() == "abc" else None


class A4AssetResolver:
    def __init__(self, base_url: str, timeout: float = 8.0):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    @classmethod
    def from_env(cls) -> "A4AssetResolver":
        validate_config()
        return cls(_base_url(), float(os.getenv("DE_A4_TIMEOUT_SECONDS", "8")))

    def _context(self, auth, asset_id: str, level: str) -> dict[str, Any]:
        from .module_trace import current_trace_id, record, timed

        clock = timed()
        call_id = (getattr(auth, "headers", {}) or {}).get("X-Request-ID")
        headers = dict(getattr(auth, "headers", {}) or {})
        if current_trace_id():
            headers.setdefault("X-Trace-ID", current_trace_id())
        try:
            body = self._context_impl(auth, asset_id, level, headers=headers)
        except DeError as error:
            record("A4", "asset_context", input={"asset_id": asset_id, "level": level},
                   result="ERROR", error={"code": error.code}, call_id=call_id,
                   duration_ms=clock.elapsed_ms)
            raise
        record("A4", "asset_context", input={"asset_id": asset_id, "level": level},
               output={"asset": (body.get("asset") or {}).get("asset_id"),
                       "version": (body.get("asset") or {}).get("version", {}).get("professional_version"),
                       "execution_status": (body.get("execution") or {}).get("status")},
               result="OK", call_id=call_id, duration_ms=clock.elapsed_ms)
        return body

    def _context_impl(self, auth, asset_id: str, level: str, *, headers: dict[str, str] | None = None) -> dict[str, Any]:
        if not ASSET_ID.fullmatch(asset_id) or level not in _LEVELS:
            raise DeError("INVALID_REQUEST", "A4 asset or context level is invalid")
        url = (
            f"{self.base_url}/api/a4/assets/{quote(asset_id, safe='')}/context"
        )
        try:
            response = httpx.get(
                url,
                params={"level": level, "view": "CONSUMER"},
                headers=headers if headers is not None else auth.headers,
                timeout=self.timeout,
            )
        except httpx.TimeoutException as error:
            raise DeError(
                "CAPABILITY_UNAVAILABLE", "A4 asset context timed out"
            ) from error
        except httpx.HTTPError as error:
            raise DeError(
                "CAPABILITY_UNAVAILABLE", "A4 asset context is unreachable"
            ) from error
        if len(response.content) > MAX_A4_RESPONSE_BYTES:
            raise DeError("CAPABILITY_UNAVAILABLE", "A4 asset context is too large")
        if response.status_code != 200:
            mapping = {
                400: ("INVALID_REQUEST", "A4 asset request is invalid"),
                401: ("AUTHENTICATION_REQUIRED", "A4 credential is invalid"),
                403: ("AUTHORIZATION_DENIED", "A4 asset access is denied"),
                404: ("ASSET_UNAVAILABLE", "A4 asset is unavailable"),
                409: ("VERSION_INCOMPATIBLE", "A4 asset version is incompatible"),
            }
            code, message = mapping.get(
                response.status_code,
                ("CAPABILITY_UNAVAILABLE", "A4 asset context is unavailable"),
            )
            raise DeError(code, message)
        try:
            body = loads_json(response.content.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise DeError(
                "CAPABILITY_UNAVAILABLE", "A4 asset context response is invalid"
            ) from error
        if type(body) is not dict:
            raise DeError(
                "CAPABILITY_UNAVAILABLE", "A4 asset context response is invalid"
            )
        self._validate(body, asset_id, level)
        return body

    @staticmethod
    def _validate(body: dict[str, Any], asset_id: str, level: str) -> None:
        asset = body.get("asset")
        version = asset.get("version") if type(asset) is dict else None
        professional = body.get("professional", {})
        if (
            body.get("level") != level
            or type(asset) is not dict
            or asset.get("asset_id") != asset_id
            or asset.get("status") != "EFFECTIVE"
            or type(version) is not dict
            or type(professional) not in (dict, type(None))
        ):
            raise DeError(
                "CAPABILITY_UNAVAILABLE", "A4 asset context response is invalid"
            )
        resolved = version.get("package_version") or version.get("professional_version")
        if not isinstance(resolved, str) or not 1 <= len(resolved) <= 128:
            raise DeError(
                "CAPABILITY_UNAVAILABLE", "A4 asset version is unavailable"
            )

    def context(
        self, auth, asset_id: str, level: str
    ) -> tuple[dict[str, Any], str]:
        body = self._context(auth, asset_id, level)
        asset = body["asset"]
        version = asset["version"]
        resolved = version.get("package_version") or version["professional_version"]
        professional = dict(body.get("professional") or {})
        professional["asset_name"] = asset.get("name")
        professional["professional_ref"] = asset.get("professional_ref")
        professional["activation_revision"] = version.get("activation_revision")
        if professional.get("object_id") is None and isinstance(asset.get("professional_ref"), dict):
            professional["object_id"] = asset["professional_ref"].get("object_id")
        execution = body.get("execution") or {}
        asset_kind = str(asset.get("kind") or "")
        if asset_kind in ("B2_METRIC", "B2_RULE"):
            capability = "BASIC_METRIC" if asset_kind == "B2_METRIC" else "BASIC_RULE"
            ref = asset.get("professional_ref")
            if (not isinstance(ref, dict) or ref.get("object_id") != professional.get("object_id")
                    or resolved != version.get("professional_version")):
                raise DeError("ASSET_UNAVAILABLE", "B2 专业对象或版本不一致")
            handler = registered_handler(capability, professional.get("object_id"))
            revision = version.get("activation_revision")
            digest = professional.get("definition_digest") or asset.get("digest")
            readiness = "READY" if (
                handler and asset.get("status") == "EFFECTIVE" and type(revision) is int and revision > 0
                and isinstance(digest, str) and DIGEST.fullmatch(digest)
            ) else "NOT_READY"
        elif asset_kind == "B2_TERM" or asset_kind.startswith("B3"):
            readiness = "NOT_READY"
        else:
            readiness = (
                "READY"
                if isinstance(execution, dict) and execution.get("status") == "COMPATIBLE"
                else "NOT_READY"
            )
        item = {
            "asset_id": asset_id,
            "resolved_version": resolved,
            "professional_content": professional,
            "execution_readiness": readiness,
            "usage_constraints": [
                "A/B/C context is read-only; release and execution permission are checked separately."
            ],
            "related_refs": [],
            "asset": {
                "kind": asset_kind or None,
                "status": asset.get("status"),
                "professional_ref": asset.get("professional_ref"),
                "digest": professional.get("definition_digest") or asset.get("digest"),
                "lifecycle_revision": version.get("activation_revision"),
            },
        }
        config_ref = self._execution_config_ref(execution, asset_id)
        if config_ref is not None:
            item["execution"] = {"config_ref": config_ref}
            references = execution.get("references") if isinstance(execution, dict) else None
            if isinstance(references, dict):
                compatibility_ref = references.get("compatibility_ref")
                if (isinstance(compatibility_ref, str)
                        and 1 <= len(compatibility_ref) <= 256
                        and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]*", compatibility_ref)):
                    item["execution"]["references"] = {
                        "compatibility_ref": compatibility_ref,
                    }
            scope_ref = execution.get("scope_ref") if isinstance(execution, dict) else None
            if (isinstance(scope_ref, str)
                    and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/+-]{0,191}", scope_ref)):
                item["execution"]["scope_ref"] = scope_ref
        return item, resolved

    @staticmethod
    def _execution_config_ref(execution: Any, asset_id: str) -> dict[str, Any] | None:
        if not isinstance(execution, dict) or not isinstance(execution.get("references"), dict):
            return None
        value = execution["references"].get("config_ref")
        if value is None:
            return None
        if not isinstance(value, dict):
            raise DeError("CAPABILITY_UNAVAILABLE", "A4 execution configuration is invalid")
        mapping_id = value.get("mapping_id")
        revision = value.get("revision")
        digest = value.get("digest")
        if (
            value.get("asset_id") != asset_id
            or not isinstance(mapping_id, str)
            or TOKEN.fullmatch(mapping_id) is None
            or type(revision) is not int
            or not 1 <= revision < 2**63
            or not isinstance(digest, str)
            or DIGEST.fullmatch(digest) is None
        ):
            raise DeError("CAPABILITY_UNAVAILABLE", "A4 execution configuration is invalid")
        return {
            "key": {"asset_id": asset_id, "mapping_id": mapping_id},
            "revision": revision,
            "digest": digest,
        }

    def validate_asset_reference(self, auth, reference: dict[str, Any]) -> str:
        asset_id = reference.get("id")
        version = reference.get("version")
        if not isinstance(asset_id, str) or not ASSET_ID.fullmatch(asset_id):
            return "VERSION_INCOMPATIBLE"
        try:
            body = self._context(auth, asset_id, "STANDARD")
        except DeError as error:
            return {
                "AUTHORIZATION_DENIED": "DENIED",
                "ASSET_UNAVAILABLE": "NOT_READY",
                "VERSION_INCOMPATIBLE": "VERSION_INCOMPATIBLE",
                "AUTHENTICATION_REQUIRED": "DENIED",
                "CAPABILITY_UNAVAILABLE": "UNAVAILABLE",
            }.get(error.code, "UNAVAILABLE")
        asset = body["asset"]
        resolved = asset["version"].get("package_version") or asset["version"][
            "professional_version"
        ]
        if version != resolved:
            return "VERSION_INCOMPATIBLE"
        contract_revision = reference.get("contract_revision")
        field = "definition_digest" if asset.get("kind") in ("B2_TERM", "B2_METRIC", "B2_RULE") else "package_digest"
        digest = (body.get("professional") or {}).get(field)
        activation = asset["version"].get("activation_revision")
        if field == "definition_digest" and (
            not isinstance(digest, str) or not DIGEST.fullmatch(digest)
            or type(activation) is not int or activation < 1
        ):
            return "NOT_READY"
        if contract_revision is not None and contract_revision not in {
            digest,
            str(activation),
            f"r{activation}",
            f"activation:{activation}",
        }:
            return "VERSION_INCOMPATIBLE"
        return "VALID"
