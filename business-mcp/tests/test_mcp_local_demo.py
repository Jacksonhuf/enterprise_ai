import json
import os
import time

import httpx
import pytest

from business_mcp import mcp_local_demo


@pytest.fixture
def grant():
    return {
        "application_id": "app_test",
        "application_token": "test-fg-user",
        "tenant_id": "42",
        "user_id": "test-user",
        "release_id": "release-current",
        "turn_id": "turn-test",
        "expires_at": int(time.time()) + 30,
        "service_token": "test-service",
        "delegations": {p: f"test-{p}" for p in set(mcp_local_demo.PURPOSES.values())},
        "query_manifest": {
            "config": {"key": {"asset_id": "a" * 32, "mapping_id": "test"}, "revision": 3, "digest": "f" * 64},
            "scope": {"tenant_id": "42", "users": ["42/test-user"], "applications": ["42/app_test"],
                      "queries": [{"object_item": "order", "operation": "LIST", "subjects": ["urn:test:order"]}]},
        },
    }


def test_demo_broker_uses_published_refs_and_provisioned_delegations(monkeypatch, grant):
    def upstream(request):
        assert request.method == "GET"
        assert str(request.url) == "http://127.0.0.1:8080/api/v1/cognitive/apps/app_test"
        assert request.headers["authorization"] == "Bearer test-fg-user"
        return httpx.Response(200, json={
            "app_id": "app_test",
            "current_release_id": "release-current",
            "releases": [{"release_id": "release-current", "config_snapshot": {"capability_refs": {
                "asset_refs": [{"asset_id": "a" * 32}],
                "service_refs": [{"service_id": "approved", "version": "v1"}],
            }}}],
        })

    client = httpx.Client
    monkeypatch.setattr(mcp_local_demo.httpx, "Client",
                        lambda **kwargs: client(transport=httpx.MockTransport(upstream), **kwargs))
    broker = mcp_local_demo.demo_broker(grant, "b" * 43)
    assert broker.authorized("Bearer " + "b" * 43)
    assert broker.delegations == grant["delegations"]
    assert broker.query_catalog["a" * 32]["selectors"] == grant["query_manifest"]["scope"]["queries"]
    with pytest.raises(PermissionError):
        broker.call("invoke_business_service", {"service_id": "other", "version": "v1", "arguments": {}})
    with pytest.raises(ValueError, match="active application release"):
        mcp_local_demo.demo_broker({**grant, "release_id": "release-stale"}, "b" * 43)


def test_expired_grant_is_rejected_before_network(monkeypatch, grant):
    def unexpected_connection(**_):
        pytest.fail("Expired grants must not connect to F/G")

    monkeypatch.setattr(mcp_local_demo.httpx, "Client", unexpected_connection)
    with pytest.raises(ValueError, match="expired"):
        mcp_local_demo.demo_broker({**grant, "expires_at": int(time.time())}, "b" * 43)


@pytest.mark.skipif(os.name != "posix", reason="WSL operator grant file protections")
def test_grant_file_must_be_private_regular_and_not_a_symlink(tmp_path, grant):
    path = tmp_path / "grant.json"
    path.write_text(json.dumps(grant), encoding="utf-8")
    path.chmod(0o600)
    assert mcp_local_demo.read_grant(path) == grant
    link = tmp_path / "link"
    link.symlink_to(path)
    with pytest.raises(OSError):
        mcp_local_demo.read_grant(link)
    path.chmod(0o644)
    with pytest.raises(ValueError, match="private"):
        mcp_local_demo.read_grant(path)
