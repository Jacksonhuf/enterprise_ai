"""A4-backed D/E asset context and release-reference checks."""

from __future__ import annotations

from pathlib import Path
import sys
from unittest.mock import patch

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import asset_resolver
from app.errors import DeError
from app.fg_support import validate_references


ASSET = "62c8b0ca15f840aca61cc627fd7fc2f6"
DIGEST = "333c8911637024e63d5c36f4e29a01f37a42bdb3085dd47d1acb28357677ac76"
CONFIG_DIGEST = "0e3703e1cf61417da4aeefeb19db42ed08f27896ea2d8effad245116e4b21a7e"


class Auth:
    headers = {
        "Authorization": "Bearer service-token",
        "X-Delegation-Token": "delegation",
        "X-Request-ID": "request-1",
    }


def context(level="STANDARD", version="1.1.0"):
    return {
        "level": level,
        "asset": {
            "asset_id": ASSET,
            "status": "EFFECTIVE",
            "name": "ABC-VAL supply chain",
            "professional_ref": {"domain": "abc-val", "object_id": "supply-chain"},
            "version": {"package_version": version, "activation_revision": 1},
        },
        "professional": {
            "model_label": "ABC-VAL supply chain",
            "package_digest": DIGEST,
            "review_revision": 1,
            "technical_validation": "PASSED",
        },
        "associations": {"visibility": "VISIBLE_ONLY", "items": []},
        "execution": {
            "status": "COMPATIBLE",
            "references": {
                "config_ref": {
                    "asset_id": ASSET,
                    "mapping_id": "abc-val-chain",
                    "revision": 1,
                    "digest": CONFIG_DIGEST,
                }
            },
        },
    }


def response(status=200, body=None):
    raw = httpx.Response(
        status,
        content=(httpx.Response(200, json=body).content if body is not None else b"{}"),
        request=httpx.Request("GET", "http://a4.invalid"),
    )
    return raw


def test_abc_mode_requires_valid_loopback_url() -> None:
    with patch.dict(
        "os.environ",
        {"DE_A4_MODE": "abc", "DE_A4_URL": "http://127.0.0.1:18082"},
        clear=False,
    ):
        asset_resolver.validate_config()
        assert asset_resolver.configured() is not None
    with patch.dict(
        "os.environ",
        {"DE_A4_MODE": "abc", "DE_A4_URL": "http://user:secret@a4.invalid"},
        clear=False,
    ):
        with pytest.raises(RuntimeError, match="without userinfo"):
            asset_resolver.validate_config()


def test_legacy_mode_does_not_enable_a4() -> None:
    with patch.dict("os.environ", {"DE_A4_MODE": "legacy"}, clear=False):
        assert asset_resolver.configured() is None


def test_context_maps_to_frozen_asset_context_shape() -> None:
    resolver = asset_resolver.A4AssetResolver("http://a4.invalid")
    with patch("app.asset_resolver.httpx.get", return_value=response(body=context())):
        item, version = resolver.context(Auth(), ASSET, "STANDARD")
    assert version == "1.1.0"
    assert item == {
        "asset_id": ASSET,
        "resolved_version": "1.1.0",
        "professional_content": {
            "model_label": "ABC-VAL supply chain",
            "package_digest": DIGEST,
            "review_revision": 1,
            "technical_validation": "PASSED",
            "asset_name": "ABC-VAL supply chain",
            "professional_ref": {"domain": "abc-val", "object_id": "supply-chain"},
            "activation_revision": 1,
            "object_id": "supply-chain",
        },
        "execution_readiness": "READY",
        "usage_constraints": [
            "A/B/C context is read-only; release and execution permission are checked separately."
        ],
        "related_refs": [],
        "execution": {
            "config_ref": {
                "key": {"asset_id": ASSET, "mapping_id": "abc-val-chain"},
                "revision": 1,
                "digest": CONFIG_DIGEST,
            }
        },
        "asset": {
            "kind": None,
            "status": "EFFECTIVE",
            "professional_ref": {"domain": "abc-val", "object_id": "supply-chain"},
            "digest": None,
            "lifecycle_revision": 1,
        },
    }


def test_context_preserves_a4_compatibility_and_scope_refs() -> None:
    body = context(level="EXECUTION_CONTEXT")
    body["execution"]["references"]["compatibility_ref"] = "preprod-c2-compat.abcd"
    body["execution"]["scope_ref"] = "preprod-c2-scope-v1"
    resolver = asset_resolver.A4AssetResolver("http://a4.invalid")
    with patch("app.asset_resolver.httpx.get", return_value=response(body=body)):
        item, _ = resolver.context(Auth(), ASSET, "EXECUTION_CONTEXT")
    assert item["execution"]["references"]["compatibility_ref"] == "preprod-c2-compat.abcd"
    assert item["execution"]["scope_ref"] == "preprod-c2-scope-v1"


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (400, "INVALID_REQUEST"),
        (401, "AUTHENTICATION_REQUIRED"),
        (403, "AUTHORIZATION_DENIED"),
        (404, "ASSET_UNAVAILABLE"),
        (409, "VERSION_INCOMPATIBLE"),
        (503, "CAPABILITY_UNAVAILABLE"),
    ],
)
def test_a4_errors_map_to_contract_errors(status, code) -> None:
    resolver = asset_resolver.A4AssetResolver("http://a4.invalid")
    with patch("app.asset_resolver.httpx.get", return_value=response(status=status)):
        with pytest.raises(DeError) as failure:
            resolver.context(Auth(), ASSET, "STANDARD")
    assert failure.value.code == code


def test_invalid_response_fails_closed() -> None:
    resolver = asset_resolver.A4AssetResolver("http://a4.invalid")
    with patch(
        "app.asset_resolver.httpx.get",
        return_value=response(body={"asset": {"asset_id": ASSET}}),
    ):
        with pytest.raises(DeError) as failure:
            resolver.context(Auth(), ASSET, "STANDARD")
    assert failure.value.code == "CAPABILITY_UNAVAILABLE"


def test_invalid_execution_config_ref_fails_closed() -> None:
    body = context()
    body["execution"]["references"]["config_ref"]["asset_id"] = "f" * 32
    resolver = asset_resolver.A4AssetResolver("http://a4.invalid")
    with patch(
        "app.asset_resolver.httpx.get",
        return_value=response(body=body),
    ):
        with pytest.raises(DeError) as failure:
            resolver.context(Auth(), ASSET, "EXECUTION_CONTEXT")
    assert failure.value.code == "CAPABILITY_UNAVAILABLE"


@pytest.mark.parametrize(
    ("reference", "expected"),
    [
        (
            {"kind": "ASSET", "id": ASSET, "version": "1.1.0"},
            "VALID",
        ),
        (
            {"kind": "ASSET", "id": ASSET, "version": "1.0.0"},
            "VERSION_INCOMPATIBLE",
        ),
        (
            {
                "kind": "ASSET",
                "id": ASSET,
                "version": "1.1.0",
                "contract_revision": DIGEST,
            },
            "VALID",
        ),
        (
            {
                "kind": "ASSET",
                "id": ASSET,
                "version": "1.1.0",
                "contract_revision": "0" * 64,
            },
            "VERSION_INCOMPATIBLE",
        ),
    ],
)
def test_reference_check_pins_effective_version_and_digest(reference, expected) -> None:
    resolver = asset_resolver.A4AssetResolver("http://a4.invalid")
    with patch("app.asset_resolver.httpx.get", return_value=response(body=context())):
        assert resolver.validate_asset_reference(Auth(), reference) == expected


def test_reference_validation_uses_a4_status() -> None:
    class Resolver:
        def validate_asset_reference(self, auth, reference):
            assert reference["id"] == ASSET
            return "VALID"

    class Allow:
        def check(self, kind, resource_id, action):
            assert (kind, resource_id, action) == (
                "ASSET",
                ASSET,
                "reference.validate",
            )

    result = validate_references(
        Allow(),
        [{"kind": "ASSET", "id": ASSET, "version": "1.1.0"}],
        "draft-1",
        "APPLICATION_RELEASE",
        resolver=Resolver(),
    )
    assert result["status"] == "PASS"
    assert result["items"][0]["status"] == "VALID"
