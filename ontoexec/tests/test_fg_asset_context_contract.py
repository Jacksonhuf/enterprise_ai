"""Contract fixtures: honest readiness and fail-closed context requests."""
import json
import sys
from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest
from fastapi.testclient import TestClient
from jsonschema import Draft7Validator

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import config, fg_api, fg_context_receipt

ROOT = Path(__file__).resolve().parents[2]
SPEC = json.loads((ROOT / "contracts/api/fg-ae-v0.3.json").read_text(encoding="utf-8"))
def validator(name):
    return Draft7Validator({"$ref": "#/components/schemas/" + name,
                           "components": SPEC["components"]})

HEADERS = {"Authorization": "Bearer context-test-token", "X-Delegation-Token": "fixture",
           "X-Invocation-Purpose": "application_turn",
           "X-Request-ID": "asset-context-fixture-1"}
BODY = {"asset_refs": [{"asset_id": "chip-gap-metric"}], "level": "EXECUTION_CONTEXT"}


@pytest.fixture
def plane(monkeypatch, tmp_path):
    monkeypatch.setenv("COGNARA_SERVICE_TOKEN", "context-test-token")
    monkeypatch.setenv("DE_FG_URL", "http://callback.invalid")
    monkeypatch.setattr(fg_api, "flush_event_outbox", lambda *_: None)
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    def callback(url, **kwargs):
        body = ({"active": True, "principal_context": {
                    "tenant_id": "42", "actor_user_id": "u1", "application_id": "app1"}}
                if url.endswith("identity/introspect") else {"decision": "ALLOW"})
        return httpx.Response(200, json=body, request=httpx.Request("POST", url))
    monkeypatch.setattr(fg_api.httpx, "post", callback)
    dispatch = Mock()
    monkeypatch.setattr(fg_api.d, "handle", dispatch)
    return TestClient(fg_api.app), dispatch


@pytest.mark.parametrize("mode", ["rules", "integrated"])
@pytest.mark.parametrize("level", ["SUMMARY", "STANDARD", "EXECUTION_CONTEXT"])
def test_metric_context_is_not_executable_and_matches_frozen_response(plane, monkeypatch, mode, level):
    monkeypatch.setenv("DE_FG_DOWNSTREAM", mode)
    response = plane[0].post("/internal/v1/assets/context", headers=HEADERS, json={**BODY, "level": level})
    assert response.status_code == 200, response.text
    result = response.json()
    validator("AssetContextResponse").validate(result)
    item = result["items"][0]
    assert item["execution_readiness"] == "NOT_READY" and item["resolved_version"] == "v1"
    assert "尚未接通" in " ".join(item["usage_constraints"])
    saved = fg_context_receipt.get_context_receipt(result["context_receipt"])
    assert saved is not None
    assert saved["versions"] == {"chip-gap-metric": "v1"} and saved["level"] == level
    plane[1].assert_not_called()


INVALID = [
    {}, {"asset_refs": []}, {"asset_refs": BODY["asset_refs"]},
    {**BODY, "level": None}, {**BODY, "level": "INVALID"}, {**BODY, "extra": 1},
    {**BODY, "asset_refs": "chip-gap-metric"}, {**BODY, "asset_refs": {}},
    {**BODY, "asset_refs": ["chip-gap-metric"]}, {**BODY, "asset_refs": [None]},
    {**BODY, "asset_refs": [{"asset_id": 1}]}, {**BODY, "asset_refs": [{"asset_id": ""}]},
    {**BODY, "asset_refs": [{"asset_id": "a" * 129}]},
    {**BODY, "asset_refs": [{"asset_id": "chip-gap-metric", "version": "retired-v0"}]},
    {**BODY, "asset_refs": BODY["asset_refs"] * 21},
]


@pytest.mark.parametrize("body", INVALID)
def test_malformed_context_is_contract_error_without_receipt_or_execution(plane, body):
    assert not validator("AssetContextRequest").is_valid(body)
    response = plane[0].post("/internal/v1/assets/context", headers=HEADERS, json=body)
    assert response.status_code == 400, response.text
    assert response.json()["error"]["code"] == "INVALID_REQUEST"
    assert fg_context_receipt._load() == {}
    plane[1].assert_not_called()


def test_knowledge_context_is_non_executable_and_unknown_asset_has_no_receipt(plane):
    body = {**BODY, "asset_refs": [{"asset_id": "inventory-policy"}]}
    response = plane[0].post("/internal/v1/assets/context", headers=HEADERS, json=body)
    validator("AssetContextResponse").validate(response.json())
    assert response.json()["items"][0]["execution_readiness"] == "NOT_APPLICABLE"
    count = len(fg_context_receipt._load())
    body["asset_refs"].append({"asset_id": "unknown-asset"})
    response = plane[0].post("/internal/v1/assets/context", headers=HEADERS, json=body)
    assert response.status_code == 404
    assert len(fg_context_receipt._load()) == count
    plane[1].assert_not_called()


@pytest.mark.parametrize("mode", ["rules", "integrated"])
def test_not_ready_metric_cannot_bypass_context_or_create_uncertain_execution(plane, monkeypatch, mode):
    monkeypatch.setenv("DE_FG_DOWNSTREAM", mode)
    task_lookup = Mock(side_effect=AssertionError("unsupported metric reached execution state"))
    monkeypatch.setattr(fg_api.store, "get_task", task_lookup)
    body = {"capability_type": "BASIC_METRIC", "target": {"asset_id": "chip-gap-metric"},
            "payload": {"parameters": {"order_id": "SO1002", "target_quantity": 350}}}
    response = plane[0].post("/internal/v1/executions", headers={**HEADERS, "Idempotency-Key": "unsupported"}, json=body)
    assert response.status_code == 503, response.text
    assert response.json()["error"]["code"] == "CAPABILITY_UNAVAILABLE"
    assert response.json()["error"]["retryable"] is False
    task_lookup.assert_not_called()
    plane[1].assert_not_called()


@pytest.mark.parametrize("failure", ["denied", "unreachable"])
def test_context_authorization_failure_issues_no_receipt(plane, monkeypatch, failure):
    def callback(url, **kwargs):
        if url.endswith("identity/introspect"):
            body = {"active": True, "principal_context": {"tenant_id": "42", "actor_user_id": "u1"}}
        elif failure == "unreachable":
            raise httpx.ConnectError("offline")
        else:
            body = {"decision": "DENY"}
        return httpx.Response(200, json=body, request=httpx.Request("POST", url))
    monkeypatch.setattr(fg_api.httpx, "post", callback)
    response = plane[0].post("/internal/v1/assets/context", headers=HEADERS, json=BODY)
    assert response.status_code == 403 and response.json()["error"]["code"] == "AUTHORIZATION_DENIED"
    assert fg_context_receipt._load() == {}
    plane[1].assert_not_called()
