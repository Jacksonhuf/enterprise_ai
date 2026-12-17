"""Contract tests for the standalone trusted A/B/C host."""

from dataclasses import replace
from hashlib import sha256
import json
from types import SimpleNamespace

from fastapi.testclient import TestClient
from httpx import ConnectError
import pytest

from backend.tests.fixtures.int02_provider import KEY, S1, S2, OfflineScene
from cognitive_platform.be08_a4 import ExecutionEvidenceReferences
from cognitive_platform.be08_c2 import C2CountQueries
from cognitive_platform.be08_integration import CompatibilityApproval, ExactCompatibility, FixedQuery
from cognitive_platform.composition import TrustedHttpRuntime
from cognitive_platform.domains.a_assets.a4_model import ExecutionConfigRef
from cognitive_platform.domains.c_resources.c2_model import C2Error, Query, QueryRequest, digest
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


def bindings(scene, readiness=lambda: None, *, providers=None) -> TrustedHostBindings:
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
        providers=providers if providers is not None else scene.build(),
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


def test_module_trace_joins_request_without_logging_query_or_credentials(tmp_path, monkeypatch):
    path = tmp_path / "trace.jsonl"
    monkeypatch.setenv("ABC_MODULE_TRACE_LOG", str(path))
    scene = OfflineScene()
    app = create_app(settings=settings(), adapter_factory=lambda _: bindings(scene))
    with TestClient(app) as client:
        response = client.get(CATALOG, params={"token": "query-must-not-appear"}, headers={
            "Authorization": "Bearer header-must-not-appear",
            "X-Request-ID": "request_fixture",
            "X-Trace-ID": "trace_fixture",
        })
    raw = path.read_text(encoding="utf-8")
    assert "must-not-appear" not in raw
    entry = json.loads(raw)
    assert entry["trace_id"] == "trace_fixture"
    assert entry["call_id"] == "request_fixture"
    assert entry["output"] == {"http_status": response.status_code}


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


def test_same_trusted_binding_supplies_knowledge_execution_context_and_c2_query():
    scene = OfflineScene()
    evidence = scene.security.first
    scene.security.ranges["first"] = ((S1, S2), ())
    published = scene.mapping.get_formal_revision(KEY.mapping_id)
    mapping = scene.mapping.get(KEY.mapping_id, published.revision)
    item, = (row for row in mapping.candidate.items if row.kind == "CLASS")
    query = Query(object_item=item.item_id, operation="COUNT")
    fixed = FixedQuery("host-fixture-query", digest(query.model_dump(mode="json")), (2,))
    reader = C2CountQueries(SimpleNamespace(get_runtime_status=lambda evidence, key: providers.c2_status(evidence, key)),
                            KEY, fixed, query)
    execution = ExecutionEvidenceReferences(reader, None)
    active = scene.status.ref
    config = ExecutionConfigRef(active.key.asset_id, active.key.mapping_id, active.revision, active.digest)

    observed_configs = iter(())

    def read_reference(evidence, version):
        candidate = execution.read(evidence, version)
        return replace(candidate, config_ref=next(observed_configs, config)) if candidate is not None else None

    compatibility = ExactCompatibility(SimpleNamespace(find=lambda *_: approved))
    providers = scene.build(execution_references=SimpleNamespace(read=read_reference),
                            version_compatibility=compatibility)
    issued = reader.describe_context_snapshot(evidence, scene.version)
    approved = CompatibilityApproval(issued.dependency(), scene.version, "host-fixture-proof")
    binding = bindings(scene, providers=providers)
    headers = {"Authorization": "Bearer direct"}
    exact = {"version": scene.exact.version, "digest": scene.exact.digest,
             "activation_revision": scene.exact.activation_revision}
    with TestClient(create_app(settings=settings(), adapter_factory=lambda _: binding)) as client:
        discovered = client.get(CATALOG, headers=headers)
        assert discovered.status_code == 200 and discovered.json()["items"][0]["asset_id"] == KEY.asset_id
        bundle = client.post(f"{CATALOG.rsplit('/', 1)[0]}/context-bundle", headers=headers, json={
            "references": [{"asset_id": KEY.asset_id, "exact": exact | {"iri": item.iri, "semantic_kind": "CLASS"}}],
        })
        assert bundle.status_code == 200
        content, = bundle.json()["contents"]
        assert content["reference"]["exact"]["digest"] == exact["digest"]
        assert content["content"]["unit"]["iri"] == item.iri
        assert "config_ref" not in bundle.text

        context = client.get(f"{CATALOG}/{KEY.asset_id}/context", headers=headers,
                             params=exact | {"level": "EXECUTION_CONTEXT"}).json()["execution"]
        assert context["status"] == "COMPATIBLE"
        assert context["references"]["compatibility_ref"] == approved.proof_ref
        assert context["references"]["config_ref"]["mapping_id"] == mapping.mapping_id
        assert context["references"]["config_ref"]["digest"] == active.digest
        def compare_receipts(request, expected_rows, has_more):
            result = binding.providers.c2_query.execute_semantic_query(evidence, request)
            submitted_digest = sha256(scene.endpoint.requests[-1].encode()).hexdigest()
            response = client.post("/c2/v1/semantic-query", headers=headers,
                                   json={"query_ir": request.model_dump(mode="json")})
            assert response.status_code == 200
            body = response.json()
            assert body["rows"] == expected_rows == [
                {name: term.value for name, term in row.items()} for row in result.rows
            ]
            assert body["meta"]["call_id"] == result.call_id == request.call_id
            assert body["meta"]["has_more"] is result.has_more is has_more
            assert body["meta"]["config"] == result.config.ref.model_dump(mode="json")
            assert body["meta"]["scope_ref"] == result.scope_ref
            assert body["meta"]["mapping_revision"] == result.config.dependencies.mapping_revision
            generated = body["meta"]["generated"]
            assert generated["sparql_digest"] == active.digest
            assert generated["submitted_sparql_digest"] == result.submitted_sparql_digest == submitted_digest
            assert submitted_digest == sha256(scene.endpoint.requests[-1].encode()).hexdigest()
            assert submitted_digest != active.digest and "SELECT " not in response.text
            return submitted_digest

        request = reader.request(issued.configuration, "host-fixture-count")
        count_digest = compare_receipts(request, [{"count": "2"}], False)
        page = QueryRequest(config=active, call_id="host-fixture-page",
                            query=Query(object_item=item.item_id, limit=1, descending=True))
        page_digest = compare_receipts(page, [{"subject": S2}], True)
        next_page = page.model_copy(update={"query": page.query.model_copy(update={"offset": 1})})
        compare_receipts(next_page, [{"subject": S1}], False)
        by_subject = page.model_copy(update={"query": Query(object_item=item.item_id, subject=S2)})
        subject_digest = compare_receipts(by_subject, [{"subject": S2}], False)
        assert len({count_digest, page_digest, subject_digest}) == 3

        # Unsupported query terms and shapes are caller errors (4xx), not
        # downstream/ontology outages (5xx); callers must not retry them.
        unsupported = QueryRequest(
            config=active, call_id="host-fixture-unsupported",
            query=Query(object_item=item.item_id, field_item="missing-field"),
        )
        assert_error(
            client.post("/c2/v1/semantic-query", headers=headers,
                        json={"query_ir": unsupported.model_dump(mode="json")}),
            400, "QUERY_TERM_UNSUPPORTED",
        )
        invalid_count = QueryRequest(
            config=active, call_id="host-fixture-invalid-count",
            query=Query(object_item=item.item_id, field_item="related", operation="COUNT"),
        )
        assert_error(
            client.post("/c2/v1/semantic-query", headers=headers,
                        json={"query_ir": invalid_count.model_dump(mode="json")}),
            400, "QUERY_SHAPE_UNSUPPORTED",
        )

        observed_configs = iter((config, replace(config, revision=config.revision + 1)))
        drift = client.get(f"{CATALOG}/{KEY.asset_id}/context", headers=headers,
                           params=exact | {"level": "EXECUTION_CONTEXT"})
        assert drift.status_code == 200 and drift.json()["exact_reference"]["digest"] == exact["digest"]
        assert drift.json()["execution"]["status"] == "NOT_READY"
        assert drift.json()["execution"]["references"] is None
        def unavailable():
            raise ConnectError("fixture endpoint offline")

        scene.endpoint.after_query = unavailable
        with pytest.raises(C2Error, match="ONTOP_UNAVAILABLE"):
            binding.providers.c2_query.execute_semantic_query(evidence, request)
        assert_error(client.post("/c2/v1/semantic-query", headers=headers,
                                 json={"query_ir": request.model_dump(mode="json")}), 503, "ONTOP_UNAVAILABLE")
        scene.endpoint.after_query = None

        transport_calls = len(scene.endpoint.requests)
        scene.security.ranges.clear()
        assert_error(client.post("/c2/v1/semantic-query", headers=headers,
                                 json={"query_ir": request.model_dump(mode="json")}), 403, "QUERY_DENIED")
        assert len(scene.endpoint.requests) == transport_calls
        audit_event = scene.audit.record.call_args.args[1]
        assert audit_event.call_id == request.call_id and audit_event.reason == "QUERY_DENIED"
        scene.mapping.releases.clear()
        drift = client.get(f"{CATALOG}/{KEY.asset_id}/context", headers=headers,
                           params=exact | {"level": "EXECUTION_CONTEXT"}).json()["execution"]
        assert drift["status"] == "NOT_READY" and drift["references"] is None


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
