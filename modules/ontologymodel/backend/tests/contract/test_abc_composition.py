"""Issue #240: explicit A/B/C HTTP composition uses trusted host dependencies."""

from fastapi import Request
from fastapi.testclient import TestClient

from backend.tests.fixtures.int02_provider import KEY, OfflineScene
from cognitive_platform.composition import TrustedHttpRuntime, compose_api, compose_route_inventory


def _runtime(scene, evidence):
    return TrustedHttpRuntime(
        a4_evidence=lambda _request: evidence,
        verify_bearer=lambda token: scene.security.first if token == "trusted" else None,
    )


def test_compose_api_mounts_a4_with_host_evidence_only():
    scene = OfflineScene()
    providers = scene.build()
    composed = compose_api(providers, _runtime(scene, scene.security.first))
    inventory = compose_route_inventory(composed)
    assert inventory["health"]
    assert inventory["a4"]
    assert inventory["authoring"]

    with TestClient(composed) as client:
        assert client.get("/health").status_code == 200
        assets = client.get("/api/a4/assets")
        assert assets.status_code == 200
        assert [row["asset_id"] for row in assets.json()["items"]] == [KEY.asset_id]
        path = f"/api/a4/assets/{KEY.asset_id}/context"
        context = client.get(path, params={"level": "SUMMARY"})
        assert context.status_code == 200
        assert context.json()["asset"]["asset_id"] == KEY.asset_id


def test_compose_api_does_not_invent_evidence_or_open_workbench():
    scene = OfflineScene()
    providers = scene.build()
    composed = compose_api(providers, _runtime(scene, None))

    with TestClient(composed, base_url="http://127.0.0.1:18730", client=("127.0.0.1", 49152)) as client:
        assert client.get("/api/a4/assets").status_code == 503
        status = client.get("/api/abc-val/status", auth=("operator", "secret"))
        assert status.status_code == 503
        assert status.json()["error"]["reason"] == "WORKBENCH_DISABLED"


def test_compose_api_rejects_untyped_runtime():
    scene = OfflineScene()
    providers = scene.build()
    try:
        compose_api(providers, object())
    except TypeError as exc:
        assert "TrustedHttpRuntime" in str(exc)
    else:
        raise AssertionError("untyped runtime accepted")
