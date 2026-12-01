"""Repository-level compatibility for public D/E and trusted F/G contracts."""
from __future__ import annotations

import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Callable
from unittest.mock import patch

import httpx
import pytest
from starlette.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import compat_api, config, fg_api, store  # noqa: E402
from app.fg_support import ensure_data_plane  # noqa: E402


SERVICE_TOKEN = "compat-service-token"
INTERNAL_HEADERS = {
    "Authorization": "Bearer " + SERVICE_TOKEN,
    "X-Delegation-Token": "delegation-fixture",
    "X-Request-ID": "compat-request-1",
    "X-Invocation-Purpose": "application_turn",
}


def _callback(calls: list[tuple[str, dict]]) -> Callable:
    def callback(url, **kwargs):
        body = kwargs.get("json") or {}
        calls.append((url, body))
        if url.endswith("identity/introspect"):
            payload = {
                "active": True,
                "principal_context": {
                    "tenant_id": "42",
                    "actor_user_id": "u1",
                    "application_id": "compat-app",
                    "turn_id": "compat-turn",
                },
            }
        elif url.endswith("authorization/check"):
            payload = {
                "decision": "ALLOW",
                "policy_revision": "compat-policy-v1",
            }
        elif url.endswith(("audit-events", "usage-events")):
            payload = {
                "event_id": body["event_id"],
                "receipt_status": "ACCEPTED",
            }
        else:
            raise AssertionError(f"unexpected outbound request: {url}")
        return httpx.Response(
            200,
            json=payload,
            request=httpx.Request("POST", url),
        )

    return callback


@pytest.fixture
def isolated_store(tmp_path, monkeypatch):
    monkeypatch.setenv("DE_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("DE_FG_DOWNSTREAM", "rules")
    monkeypatch.setenv("COGNARA_SERVICE_TOKEN", SERVICE_TOKEN)
    monkeypatch.setenv("DE_FG_URL", "http://fg-compat.invalid")
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "PLATFORM_DB", tmp_path / "platform.db")
    monkeypatch.setattr(fg_api, "DATA_DIR", tmp_path)
    monkeypatch.setattr(store, "PLATFORM_DB", tmp_path / "platform.db")
    monkeypatch.setattr(fg_api, "flush_event_outbox", lambda *_: None)
    store.init()
    ensure_data_plane()


def test_both_contract_families_are_published_without_local_mock_routes():
    paths = set(compat_api.app.openapi()["paths"])
    for expected in (
        "/internal/v1/operations/status",
        "/internal/v1/assets/discover",
        "/internal/v1/services/discover",
        "/internal/v1/executions",
        "/internal/v1/service-executions",
        "/d/v1/assets",
        "/d/v1/tasks",
        "/e/v1/services",
        "/e/v1/services/{service_id}/versions/{version}/invoke",
    ):
        assert expected in paths
    assert not any(
        path.startswith(("/mock/", "/demo", "/dev/", "/console"))
        for path in paths
    )
    health_routes = [
        route
        for route in compat_api.app.routes
        if getattr(route, "path", None) == "/healthz"
    ]
    assert len(health_routes) == 1
    assert health_routes[0].endpoint is fg_api.health


def test_public_api_is_available_without_trusting_an_internal_identity(
    isolated_store,
):
    with TestClient(compat_api.app) as client:
        response = client.get("/d/v1/capabilities")
        assets = client.get("/d/v1/assets")
        health = client.get("/healthz")
    assert response.status_code == 200, response.text
    assert assets.status_code == 200, assets.text
    assert health.status_code == 200, health.text
    assert health.json()["mode"] == "fg-de-compat"
    assert health.json()["contract_surfaces"] == [
        "PUBLIC_DE_G_V1",
        "FG_INTERNAL_V1",
    ]
    assert isinstance(assets.json()["assets"], list)
    assert "RELATIONAL_SEMANTIC_QUERY" in {
        item["type"] for item in response.json()["capabilities"]
    }
    assert response.headers["X-Request-ID"].startswith("request_")


def test_internal_service_identity_fails_closed_before_delegation(isolated_store):
    with TestClient(compat_api.app) as client:
        response = client.get(
            "/internal/v1/operations/status",
            headers={"X-Request-ID": "compat-no-service-token"},
        )
    assert response.status_code == 401, response.text
    assert response.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"
    assert response.json()["request_id"] == "compat-no-service-token"


def test_inactive_delegation_fails_closed_before_discovery(isolated_store):
    calls: list[tuple[str, dict]] = []

    def inactive_callback(url, **kwargs):
        calls.append((url, kwargs.get("json") or {}))
        return httpx.Response(
            200,
            json={
                "active": False,
                "principal_context": {
                    "tenant_id": "42",
                    "actor_user_id": "u1",
                    "application_id": "compat-app",
                },
            },
            request=httpx.Request("POST", url),
        )

    with patch("app.fg_api.httpx.post", side_effect=inactive_callback):
        with TestClient(compat_api.app) as client:
            response = client.post(
                "/internal/v1/assets/discover",
                headers={
                    **INTERNAL_HEADERS,
                    "X-Invocation-Purpose": "application_configuration",
                    "X-Request-ID": "compat-inactive-delegation",
                },
                json={},
            )
    assert response.status_code == 401, response.text
    assert response.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"
    assert [url for url, _ in calls] == [
        "http://fg-compat.invalid/internal/v1/identity/introspect"
    ]


def test_internal_routes_use_the_fg_callback_identity(isolated_store):
    calls: list[tuple[str, dict]] = []
    with patch("app.fg_api.httpx.post", side_effect=_callback(calls)):
        with TestClient(compat_api.app) as client:
            status = client.get(
                "/internal/v1/operations/status",
                headers={
                    "Authorization": "Bearer " + SERVICE_TOKEN,
                    "X-Request-ID": "compat-operations-1",
                },
            )
            assets = client.post(
                "/internal/v1/assets/discover",
                headers={
                    **INTERNAL_HEADERS,
                    "X-Invocation-Purpose": "application_configuration",
                },
                json={},
            )
            services = client.post(
                "/internal/v1/services/discover",
                headers={
                    **INTERNAL_HEADERS,
                    "X-Invocation-Purpose": "application_configuration",
                    "X-Request-ID": "compat-services-1",
                },
                json={"channel": "INTERNAL_APPLICATION", "limit": 10},
            )
    assert status.status_code == 200, status.text
    assert assets.status_code == 200, assets.text
    assert services.status_code == 200, services.text
    assert len(assets.json()["items"]) == 2
    assert [item["service_id"] for item in services.json()["items"]] == [
        "replenishment-gap"
    ]
    assert calls
    assert all(
        url.startswith("http://fg-compat.invalid/internal/v1/")
        for url, _ in calls
    )


def test_internal_service_execution_reuses_the_real_e_to_d_chain(isolated_store):
    calls: list[tuple[str, dict]] = []
    with patch("app.fg_api.httpx.post", side_effect=_callback(calls)):
        with TestClient(compat_api.app) as client:
            response = client.post(
                "/internal/v1/service-executions",
                headers={
                    **INTERNAL_HEADERS,
                    "X-Request-ID": "compat-execution-1",
                    "Idempotency-Key": "compat-execution-key-1",
                },
                json={
                    "service_ref": {
                        "service_id": "replenishment-gap",
                        "version": "v1.1",
                    },
                    "channel": "INTERNAL_APPLICATION",
                    "arguments": {
                        "order_id": "SO1002",
                        "target_quantity": 350,
                    },
                    "correlation_context": {
                        "turn_id": "compat-turn",
                        "application_release_id": "compat-release",
                        "assistant_message_id": "compat-message",
                        "tool_call_id": "compat-call",
                    },
                },
            )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "SUCCESS"
    assert body["service_ref"] == {
        "service_id": "replenishment-gap",
        "version": "v1.1",
    }
    assert "276.6" in body["result"]["summary"]
    assert body["service_execution_id"]
    assert calls


def test_compat_lifespan_uses_one_fg_runtime():
    entered = []

    @asynccontextmanager
    async def fake_lifespan(instance):
        entered.append(instance)
        yield

    with patch.object(compat_api.fg_api, "lifespan", fake_lifespan):
        with TestClient(compat_api.app):
            pass
    assert entered == [compat_api.app]
