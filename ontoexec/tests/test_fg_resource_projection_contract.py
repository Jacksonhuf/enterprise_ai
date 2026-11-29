"""FGX-18 bounded resource projection contract and fail-closed authorization."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest
from fastapi.testclient import TestClient
from jsonschema import Draft7Validator

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import config, fg_api

ROOT = Path(__file__).resolve().parents[2]
SPEC = json.loads((ROOT / "contracts/api/fg-ae-v0.3.json").read_text(encoding="utf-8"))
HEADERS = {
    "Authorization": "Bearer resource-projection-token",
    "X-Delegation-Token": "fixture",
    "X-Invocation-Purpose": "application_configuration",
    "X-Request-ID": "resource-projection-1",
}


@pytest.fixture
def plane(monkeypatch, tmp_path):
    monkeypatch.setenv("COGNARA_SERVICE_TOKEN", "resource-projection-token")
    monkeypatch.setenv("DE_FG_URL", "http://callback.invalid")
    monkeypatch.setattr(fg_api, "flush_event_outbox", lambda *_: None)
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)

    def callback(url, **kwargs):
        body = (
            {
                "active": True,
                "principal_context": {"tenant_id": "42", "actor_user_id": "u1"},
            }
            if url.endswith("identity/introspect")
            else {"decision": "ALLOW", "policy_revision": "fixture"}
        )
        return httpx.Response(200, json=body, request=httpx.Request("POST", url))

    monkeypatch.setattr(fg_api.httpx, "post", callback)
    dispatch = Mock()
    monkeypatch.setattr(fg_api.d, "handle", dispatch)
    return TestClient(fg_api.app), dispatch


def test_inventory_policy_projection_matches_frozen_contract(plane):
    response = plane[0].get(
        "/internal/v1/resources/inventory-policy/content-projection",
        headers=HEADERS,
    )

    assert response.status_code == 200, response.text
    body = response.json()
    Draft7Validator(
        {
            "$ref": "#/components/schemas/ResourceProjectionResponse",
            "components": SPEC["components"],
        }
    ).validate(body)
    assert response.headers["X-Request-ID"] == HEADERS["X-Request-ID"]
    assert body["resource_id"] == "inventory-policy"
    assert body["projection"]["truncated"] is True
    assert body["source_references"] == [
        {"source_id": "inventory-policy", "locator": "section:3"}
    ]
    assert body["redactions"] == []
    plane[1].assert_not_called()


def test_unknown_resource_is_not_projected(plane):
    response = plane[0].get(
        "/internal/v1/resources/unknown-policy/content-projection",
        headers={**HEADERS, "X-Request-ID": "resource-projection-unknown-1"},
    )

    assert response.status_code == 404, response.text
    assert response.json()["error"]["code"] == "ASSET_UNAVAILABLE"
    plane[1].assert_not_called()


def test_overlong_resource_id_is_rejected_before_projection(plane):
    response = plane[0].get(
        "/internal/v1/resources/" + "a" * 129 + "/content-projection",
        headers={**HEADERS, "X-Request-ID": "resource-projection-long-1"},
    )

    assert response.status_code == 400, response.text
    assert response.json()["error"]["code"] == "INVALID_REQUEST"
    plane[1].assert_not_called()


@pytest.mark.parametrize("failure", ["denied", "unreachable"])
def test_authorization_failure_does_not_return_projection(plane, monkeypatch, failure):
    def callback(url, **kwargs):
        if url.endswith("identity/introspect"):
            body = {
                "active": True,
                "principal_context": {"tenant_id": "42", "actor_user_id": "u1"},
            }
        elif failure == "unreachable":
            raise httpx.ConnectError("offline")
        else:
            body = {"decision": "DENY"}
        return httpx.Response(200, json=body, request=httpx.Request("POST", url))

    monkeypatch.setattr(fg_api.httpx, "post", callback)
    response = plane[0].get(
        "/internal/v1/resources/inventory-policy/content-projection",
        headers={**HEADERS, "X-Request-ID": f"resource-projection-{failure}-1"},
    )

    assert response.status_code == 403, response.text
    assert response.json()["error"]["code"] == "AUTHORIZATION_DENIED"
    assert "库存可用量口径" not in response.text
    plane[1].assert_not_called()


def test_missing_request_id_and_service_identity_are_rejected(plane):
    missing = plane[0].get(
        "/internal/v1/resources/inventory-policy/content-projection",
        headers={
            "Authorization": HEADERS["Authorization"],
            "X-Delegation-Token": HEADERS["X-Delegation-Token"],
            "X-Invocation-Purpose": HEADERS["X-Invocation-Purpose"],
        },
    )
    unauthenticated = plane[0].get(
        "/internal/v1/resources/inventory-policy/content-projection",
        headers={**HEADERS, "Authorization": "Bearer wrong-token"},
    )

    assert missing.status_code == 400
    assert missing.json()["error"]["code"] == "INVALID_REQUEST"
    assert unauthenticated.status_code == 401
    assert unauthenticated.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"
    plane[1].assert_not_called()
