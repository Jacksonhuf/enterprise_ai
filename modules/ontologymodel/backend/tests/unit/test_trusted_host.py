"""Contract tests for the standalone trusted A/B/C host."""

from dataclasses import replace

from fastapi.testclient import TestClient
import pytest

from backend.tests.fixtures.int02_provider import OfflineScene
from cognitive_platform.composition import TrustedHttpRuntime
from cognitive_platform.domains.c_resources.c2_model import Query, QueryRequest
from cognitive_platform.trusted_host import (
    TrustedHostBindings,
    TrustedHostConfigurationError,
    TrustedHostSettings,
    create_app,
)


CATALOG = "/api/a4/assets"


def settings(**changes) -> TrustedHostSettings:
    value = TrustedHostSettings(
        adapter="fixture_host:build",
        environment="test",
        issuer="",
        audience="",
        jwks_url="",
        mysql_database="fixture-db",
    )
    return replace(value, **changes)


def bindings(scene, readiness=lambda: None) -> TrustedHostBindings:
    credentials = {
        "direct": scene.security.first,
        "other": scene.security.second,
    }

    def request_evidence(request):
        headers = request.headers.getlist("authorization")
        if len(headers) != 1 or not headers[0].startswith("Bearer "):
            return None
        evidence = credentials.get(headers[0].removeprefix("Bearer "))
        return evidence if scene.security.authenticate(evidence) is not None else None

    return TrustedHostBindings(
        providers=scene.build(),
        runtime=TrustedHttpRuntime(
            a4_evidence=request_evidence,
            verify_bearer=lambda _: None,
        ),
        readiness=readiness,
    )


def assert_error(response, status: int, code: str) -> None:
    assert response.status_code == status
    assert response.json() == {"error": {"code": code}}
    assert response.headers["Cache-Control"] == "no-store"


def test_settings_require_explicit_adapter_and_environment() -> None:
    with pytest.raises(TrustedHostConfigurationError, match="TRUSTED_HOST_ADAPTER"):
        TrustedHostSettings.from_env({"TRUSTED_HOST_ENV": "preprod"})
    with pytest.raises(TrustedHostConfigurationError, match="TRUSTED_HOST_ENV"):
        TrustedHostSettings.from_env(
            {
                "TRUSTED_HOST_ADAPTER": "fixture_host:build",
                "TRUSTED_HOST_ENV": "",
                "MYSQL_DATABASE": "fixture-db",
            }
        )


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"issuer": ""}, "TRUSTED_HOST_ISSUER"),
        ({"audience": ""}, "TRUSTED_HOST_AUDIENCE"),
        (
            {
                "issuer": "https://identity.invalid/",
                "audience": "cognitive-business",
                "jwks_url": "http://identity.invalid/jwks",
            },
            "must be HTTPS",
        ),
    ],
)
def test_non_test_environment_requires_identity_boundary(changes, message) -> None:
    with pytest.raises(TrustedHostConfigurationError, match=message):
        settings(environment="preprod", **changes).validate()


def test_complete_preprod_settings_are_accepted() -> None:
    value = settings(
        environment="preprod",
        issuer="https://identity.invalid/",
        audience="cognitive-business",
        jwks_url="https://identity.invalid/.well-known/jwks.json",
    )
    value.validate()


def test_local_identity_mode_does_not_require_jwks_but_still_requires_issuer_and_audience() -> None:
    value = settings(
        environment="preprod",
        identity_mode="weknora-local",
        issuer="weknora",
        audience="cognitive-business",
        jwks_url="",
    )
    value.validate()
    with pytest.raises(TrustedHostConfigurationError, match="TRUSTED_HOST_AUDIENCE"):
        replace(value, audience="").validate()


def test_standalone_host_mounts_a4_and_does_not_expose_configuration() -> None:
    scene = OfflineScene()
    value = settings(
        environment="preprod",
        issuer="https://identity.invalid/",
        audience="cognitive-business",
        jwks_url="https://identity.invalid/.well-known/jwks.json",
    )
    app = create_app(settings=value, adapter_factory=lambda _: bindings(scene))
    with TestClient(app) as client:
        catalog = client.get(CATALOG, headers={"Authorization": "Bearer direct"})
        ready = client.get("/readyz")
        health = client.get("/health")

    assert catalog.status_code == 200
    assert [item["asset_id"] for item in catalog.json()["items"]] == [
        scene.version.asset_id
    ]
    assert ready.status_code == 200
    assert ready.json() == {"status": "ready"}
    assert health.status_code == 200
    assert app.state.trusted_host_environment == "preprod"
    assert app.state.trusted_host_audience == "cognitive-business"
    assert "identity.invalid" not in repr(app.state.trusted_host_routes)


def test_unready_host_fails_a4_closed_without_changing_liveness() -> None:
    scene = OfflineScene()

    def unavailable() -> None:
        raise RuntimeError("private database diagnostic")

    app = create_app(
        settings=settings(),
        adapter_factory=lambda _: bindings(scene, readiness=unavailable),
    )
    with TestClient(app) as client:
        assert_error(
            client.get(CATALOG, headers={"Authorization": "Bearer direct"}),
            503,
            "UNAVAILABLE",
        )
        ready = client.get("/readyz")
        health = client.get("/health")

    assert ready.status_code == 503
    assert ready.json() == {"status": "unavailable"}
    assert "diagnostic" not in ready.text
    assert health.status_code == 200


def test_missing_bearer_is_rejected_by_the_trusted_host() -> None:
    scene = OfflineScene()
    app = create_app(settings=settings(), adapter_factory=lambda _: bindings(scene))
    with TestClient(app) as client:
        assert_error(client.get(CATALOG), 503, "UNAVAILABLE")


def test_trusted_c2_query_uses_delegated_evidence_and_returns_rows() -> None:
    scene = OfflineScene()
    app = create_app(settings=settings(), adapter_factory=lambda _: bindings(scene))
    request = QueryRequest(
        config=scene.status.ref,
        call_id="trusted-c2-route",
        query=Query(object_item="order", operation="COUNT"),
    )
    with TestClient(app) as client:
        response = client.post(
            "/c2/v1/semantic-query",
            json={"query_ir": request.model_dump(mode="json")},
            headers={"Authorization": "Bearer direct"},
        )

    assert response.status_code == 200
    assert response.json()["row_count"] == 1
    assert response.json()["rows"][0]["count"] == "1"
    assert response.json()["meta"]["scope_ref"].startswith("offline.")


def test_trusted_c2_query_fails_closed_without_evidence() -> None:
    scene = OfflineScene()
    app = create_app(settings=settings(), adapter_factory=lambda _: bindings(scene))
    request = QueryRequest(
        config=scene.status.ref,
        call_id="trusted-c2-denied",
        query=Query(object_item="order", operation="COUNT"),
    )
    with TestClient(app) as client:
        response = client.post(
            "/c2/v1/semantic-query",
            json={"query_ir": request.model_dump(mode="json")},
        )

    assert_error(response, 403, "AUTHORIZATION_DENIED")


def test_adapter_must_return_the_explicit_binding_type() -> None:
    with pytest.raises(TrustedHostConfigurationError, match="TrustedHostBindings"):
        create_app(settings=settings(), adapter_factory=lambda _: object())


def test_dynamic_adapter_failure_does_not_leak_details(monkeypatch) -> None:
    def unavailable(_):
        raise RuntimeError("password=private")

    monkeypatch.setattr(
        "cognitive_platform.trusted_host.importlib.import_module",
        lambda _: type("Adapter", (), {"build": staticmethod(unavailable)}),
    )
    with pytest.raises(TrustedHostConfigurationError) as failure:
        create_app(settings=settings())
    assert "private" not in str(failure.value)
