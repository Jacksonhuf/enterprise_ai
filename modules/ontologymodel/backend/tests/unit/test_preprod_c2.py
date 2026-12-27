"""Fail-closed tests for the one-asset pre-production C2 runtime."""

from __future__ import annotations

import json
import traceback
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from backend.tests.fixtures.int02_provider import OfflineScene
from cognitive_platform.be08_c2 import C2CountQueries
from cognitive_platform.be08_integration import FixedQuery
from cognitive_platform.domains.c_resources.c2_model import ConfigRef, Query, QueryRequest, digest
from cognitive_platform.preprod_c2 import (
    PreprodC2ConfigurationError,
    PreprodC2Manifest,
    PreprodC2Ports,
)
from cognitive_platform.shared.security_context import (
    CallMode,
    Principal,
    PrincipalKind,
    SecurityContext,
)
from cognitive_platform.shared.errors import AuthorizationDenied


ASSET = "a" * 32
MAPPING = "fixture-mapping"
SUBJECT = "urn:fixture:customer-order/1"
DEPENDENCY = "d" * 64


def config(revision: int = 1, digest_char: str = "1") -> ConfigRef:
    return ConfigRef.model_validate(
        {
            "key": {"asset_id": ASSET, "mapping_id": MAPPING},
            "revision": revision,
            "digest": digest_char * 64,
        }
    )


def manifest_payload(tmp_path):
    ref = config()
    return {
        "asset_id": ASSET,
        "mapping_id": MAPPING,
        "query_id": "fixture-query",
        "config": ref.model_dump(mode="json"),
        "binding": {
            "config": ref.model_dump(mode="json"),
            "validation_ref": "fixture-validation",
            "instance_ref": "fixture-ontop",
            "ontop_version": "5.5.0",
            "readonly_identity_ref": "fixture-readonly",
            "scope_proof_ref": "fixture-scope",
        },
        "endpoint": "http://127.0.0.1:18730/sparql",
        "connection": {
            "source_id": "fixture-source",
            "source_revision": 1,
            "host": "127.0.0.1",
            "port": 3306,
            "credential_ref": "fixture-readonly",
        },
        "dependency_revision": DEPENDENCY,
        "scope": {
            "tenant_id": "3",
            "users": ["3/fixture-user"],
            "applications": ["3/fixture-app"],
            "subject_iris": [SUBJECT],
        },
        "audit_file": str(tmp_path / "audit.jsonl"),
        "class_iri": "urn:fixture:CustomerOrder",
    }


def write_manifest(tmp_path, payload) -> object:
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return PreprodC2Manifest.load(path)


def context(user: str = "3/fixture-user", application: str = "3/fixture-app") -> SecurityContext:
    return SecurityContext(
        CallMode.DELEGATED,
        Principal(PrincipalKind.USER, user),
        Principal(PrincipalKind.APPLICATION, application),
        "fixture",
    )


def request(
    *,
    ref: ConfigRef | None = None,
    object_item: str = "customer-order",
    field_item: str | None = None,
    subject: str | None = SUBJECT,
    operation: str = "COUNT",
) -> QueryRequest:
    return QueryRequest(
        config=ref or config(),
        call_id="fixture-query-call",
        query=Query(
            object_item=object_item,
            field_item=field_item,
            subject=subject,
            operation=operation,
        ),
    )


def test_manifest_rejects_binding_to_a_different_config(tmp_path) -> None:
    payload = manifest_payload(tmp_path)
    payload["binding"]["config"] = config(2, "2").model_dump(mode="json")

    with pytest.raises(PreprodC2ConfigurationError):
        write_manifest(tmp_path, payload)


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://10.0.0.1:18730/sparql",
        "http://127.0.0.1:18730/query",
    ],
)
def test_manifest_rejects_non_loopback_plaintext_or_wrong_endpoint(
    tmp_path, endpoint: str
) -> None:
    payload = manifest_payload(tmp_path)
    payload["endpoint"] = endpoint
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(PreprodC2ConfigurationError):
        PreprodC2Manifest.load(path)


def test_manifest_accepts_remote_https_ontop_endpoint(tmp_path) -> None:
    payload = manifest_payload(tmp_path)
    payload["endpoint"] = "https://ontop.example/sparql"
    manifest = write_manifest(tmp_path, payload)

    assert manifest.endpoint == "https://ontop.example/sparql"


def test_scope_accepts_only_exact_user_application_config_and_subject(tmp_path) -> None:
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest_payload(tmp_path)), encoding="utf-8")
    ports = PreprodC2Ports(manifest_path, lambda: pytest.fail("unexpected database access"))

    assert ports.resolve_scope(object(), context(), request()) is not None
    assert ports.resolve_scope(object(), context(user="4/foreign"), request()) is None
    assert ports.resolve_scope(
        object(), context(application="3/foreign-app"), request()
    ) is None
    assert ports.resolve_scope(object(), context(), request(ref=config(2, "2"))) is None
    assert ports.resolve_scope(
        object(),
        context(),
        request(subject="urn:fixture:customer-order/2"),
    ) is None
    assert ports.resolve_scope(
        object(), context(), request(object_item="foreign-object")
    ) is None
    assert ports.resolve_scope(
        object(), context(), request(field_item="related")
    ) is None
    other_tenant = manifest_payload(tmp_path)
    other_tenant["scope"]["tenant_id"] = "99"
    manifest_path.write_text(json.dumps(other_tenant), encoding="utf-8")
    mismatched = PreprodC2Ports(manifest_path, lambda: pytest.fail("unexpected database access"))
    assert mismatched.resolve_scope(object(), context(), request()) is None


def test_scope_exposes_only_explicit_fields_and_bounded_relationship_targets(tmp_path) -> None:
    payload = manifest_payload(tmp_path)
    finished = "urn:fixture:finished-item/A100"
    payload["scope"]["queries"] = [
        {"object_item": "customer-order", "operation": "COUNT", "subjects": [SUBJECT]},
        {"object_item": "customer-order", "operation": "LIST", "field_item": "quantity", "subjects": [SUBJECT]},
        {"object_item": "customer-order", "operation": "LIST", "field_item": "orders", "subjects": [SUBJECT], "objects": [finished]},
    ]
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    ports = PreprodC2Ports(path, lambda: pytest.fail("unexpected database access"))
    scalar = request(field_item="quantity", operation="LIST")
    edge = request(field_item="orders", operation="LIST")
    assert ports.resolve_scope(None, context(), scalar).objects == ()
    assert ports.resolve_scope(None, context(), edge).objects == (finished,)
    assert ports.resolve_scope(None, context(), request(operation="LIST")) is None
    assert ports.resolve_scope(None, context(), request(field_item="quantity")) is None
    assert ports.resolve_scope(None, context(), request(field_item="secret", operation="LIST")) is None
    assert ports.resolve_scope(None, context(), request(field_item="quantity", operation="LIST", subject=finished)) is None
    assert ports.resolve_scope(None, context(application="3/foreign"), edge) is None
    assert ports.resolve_scope(None, context(), request(ref=config(2), operation="LIST", field_item="orders")) is None

    payload["scope"]["queries"].append(payload["scope"]["queries"][0])
    with pytest.raises(PreprodC2ConfigurationError):
        write_manifest(tmp_path, payload)


def test_application_query_override_is_exact_and_never_unions_with_defaults(tmp_path) -> None:
    payload = manifest_payload(tmp_path)
    wider = "urn:fixture:customer-order/2"
    exclusive = "urn:fixture:customer-order/3"
    base_target = "urn:fixture:finished-item/A100"
    shared_target = "urn:fixture:finished-item/A200"
    payload["scope"]["queries"] = [
        {"object_item": "customer-order", "operation": "COUNT", "subjects": [SUBJECT]},
        {"object_item": "customer-order", "operation": "LIST", "field_item": "quantity", "subjects": [SUBJECT]},
        {"object_item": "customer-order", "operation": "LIST", "field_item": "orders", "subjects": [exclusive], "objects": [base_target]},
    ]
    payload["scope"]["applications"] = ["3/fixture-app", "3/shared-app", "3/denied-app"]
    payload["scope"]["application_queries"] = {
        "3/shared-app": [
            {"object_item": "customer-order", "operation": "COUNT", "subjects": [SUBJECT, wider]},
            {"object_item": "customer-order", "operation": "LIST", "field_item": "orders", "subjects": [SUBJECT, wider], "objects": [shared_target]},
        ],
        "3/denied-app": [],
    }
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    ports = PreprodC2Ports(path, lambda: pytest.fail("unexpected database access"))
    shared = context(application="3/shared-app")
    count = request(subject=None)
    edge = request(subject=None, field_item="orders", operation="LIST")
    quantity = request(field_item="quantity", operation="LIST")

    assert ports.resolve_scope(None, context(), count).subjects == (SUBJECT,)
    assert ports.resolve_scope(None, context(), request(subject=wider)) is None
    assert ports.resolve_scope(None, context(), quantity) is not None
    assert ports.resolve_scope(None, context(), edge).subjects == (exclusive,)
    assert ports.resolve_scope(None, context(), edge).objects == (base_target,)
    assert ports.resolve_scope(None, shared, count).subjects == (SUBJECT, wider)
    assert ports.resolve_scope(None, shared, edge).subjects == (SUBJECT, wider)
    assert ports.resolve_scope(None, shared, edge).objects == (shared_target,)
    assert ports.resolve_scope(None, shared, request(subject=exclusive, field_item="orders", operation="LIST")) is None
    assert ports.resolve_scope(None, shared, quantity) is None
    assert ports.resolve_scope(None, context(application="3/denied-app"), count) is None


def test_application_override_never_falls_back_to_legacy_scope_or_bypasses_guards(tmp_path) -> None:
    payload = manifest_payload(tmp_path)
    payload["scope"]["applications"] += ["3/shared-app", "3/empty-app"]
    payload["scope"]["application_queries"] = {
        "3/shared-app": [
            {"object_item": "customer-order", "operation": "LIST", "field_item": "quantity", "subjects": [SUBJECT]},
        ],
        "3/empty-app": [],
    }
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    ports = PreprodC2Ports(path, lambda: pytest.fail("unexpected database access"))
    shared = context(application="3/shared-app")
    agent = SecurityContext(CallMode.DELEGATED, shared.user, Principal(PrincipalKind.AGENT, shared.client.subject), "fixture")
    list_quantity = request(field_item="quantity", operation="LIST")

    assert ports.resolve_scope(None, context(), request()) is not None
    assert ports.resolve_scope(None, shared, list_quantity) is not None
    assert ports.resolve_scope(None, shared, request()) is None
    assert ports.resolve_scope(None, context(application="3/empty-app"), request()) is None
    assert ports.resolve_scope(None, context(user="3/not-allowed", application="3/shared-app"), list_quantity) is None
    assert ports.resolve_scope(None, context(application="3/shared-app-extra"), list_quantity) is None
    assert ports.resolve_scope(None, shared, request(ref=config(2), field_item="quantity", operation="LIST")) is None
    assert ports.resolve_scope(None, agent, list_quantity) is None


@pytest.mark.parametrize("invalid_override", [None, [], {"3/not-allowed": []}, {"3/fixture-app": {}}, {"3/fixture-app": [None]}])
def test_manifest_rejects_invalid_application_query_overrides(tmp_path, invalid_override) -> None:
    payload = manifest_payload(tmp_path)
    payload["scope"]["application_queries"] = invalid_override

    with pytest.raises(PreprodC2ConfigurationError, match="^C2 deployment manifest is invalid$"):
        write_manifest(tmp_path, payload)


@pytest.mark.parametrize("copies", [2, 33])
def test_application_override_rejects_duplicate_or_excessive_query_keys(tmp_path, copies) -> None:
    payload = manifest_payload(tmp_path)
    query = {"object_item": "customer-order", "operation": "COUNT", "subjects": [SUBJECT]}
    payload["scope"]["application_queries"] = {"3/fixture-app": [query] * copies}

    with pytest.raises(PreprodC2ConfigurationError):
        write_manifest(tmp_path, payload)


def test_manifest_rejects_duplicate_application_override_members(tmp_path) -> None:
    payload = manifest_payload(tmp_path)
    payload["scope"]["application_queries"] = {"3/fixture-app": []}
    raw = json.dumps(payload).replace('"3/fixture-app": []', '"3/fixture-app": [], "3/fixture-app": []')
    path = tmp_path / "manifest.json"
    path.write_text(raw, encoding="utf-8")

    with pytest.raises(PreprodC2ConfigurationError):
        PreprodC2Manifest.load(path)


def test_invalid_application_scope_diagnostics_redact_input(tmp_path) -> None:
    payload = manifest_payload(tmp_path)
    secret = "private-application-scope-not-an-iri"
    payload["scope"]["application_queries"] = {
        "3/fixture-app": [
            {"object_item": "customer-order", "operation": "COUNT", "subjects": [secret]},
        ],
    }

    with pytest.raises(PreprodC2ConfigurationError) as caught:
        write_manifest(tmp_path, payload)

    assert secret not in "".join(traceback.format_exception(caught.value))


def test_complete_scope_requires_trusted_batch_and_is_optional(tmp_path):
    payload = manifest_payload(tmp_path)
    item = dict(object_item="customer-order", operation="LIST", subjects=[SUBJECT])
    payload["scope"]["queries"] = [item]
    path = tmp_path / "manifest.json"

    def scope():
        path.write_text(json.dumps(payload), encoding="utf-8")
        ports = PreprodC2Ports(path, lambda: pytest.fail("unexpected database access"))
        return ports.resolve_scope(None, context(), request(operation="LIST"))

    assert scope().coverage_ref is None
    item.update(coverage_ref="approved")
    with pytest.raises(PreprodC2ConfigurationError):
        scope()
    item.update(batch_ref="batch-7")
    assert scope().batch_ref == "batch-7" and scope().coverage_ref == "approved"


def test_execution_references_bind_the_authorized_current_runtime_and_manifest(tmp_path) -> None:
    scene = OfflineScene()
    providers = scene.build()
    evidence = scene.security.first
    status = providers.c2_status(evidence, scene.status.ref.key)
    query = Query(object_item="customer-order", operation="COUNT")
    fixed = FixedQuery("fixture-query", digest(query.model_dump(mode="json")), (1,))
    reader = C2CountQueries(SimpleNamespace(get_runtime_status=providers.c2_status), status.ref.key, fixed, query)
    observed = reader.describe_context_snapshot(evidence, scene.version)
    assert observed is not None

    payload = manifest_payload(tmp_path)
    payload.update(asset_id=status.ref.key.asset_id, mapping_id=status.ref.key.mapping_id,
                   config=status.ref.model_dump(mode="json"), binding=status.binding.model_dump(mode="json"),
                   dependency_revision=observed.dependency().revision)
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps(payload), encoding="utf-8")
    c2_status = Mock(wraps=providers.c2_status)
    ports = PreprodC2Ports(manifest, lambda: pytest.fail("execution references bypassed the authorized Provider"))
    ports.bind(SimpleNamespace(c2_status=c2_status, c2_query=providers.c2_query))
    candidate = ports.execution_references.read(evidence, scene.version)
    assert candidate is not None and candidate.dependency == observed.dependency()
    assert candidate.config_ref.digest == status.ref.digest
    assert ports.proof_ref(evidence, candidate.dependency, scene.version) is not None
    c2_status.assert_called_with(evidence, status.ref.key)

    other_ref = status.ref.model_copy(update={"revision": 2})
    c2_status.return_value = status.model_copy(update={"ref": other_ref})
    assert ports.execution_references.read(evidence, scene.version) is None
    assert ports.proof_ref(evidence, candidate.dependency, scene.version) is None
    c2_status.side_effect = AuthorizationDenied()
    with pytest.raises(AuthorizationDenied):
        ports.execution_references.read(evidence, scene.version)
    c2_status.side_effect = None
    c2_status.return_value = status
    manifest.write_text(json.dumps(payload | {"dependency_revision": DEPENDENCY}), encoding="utf-8")
    mismatched = PreprodC2Ports(manifest, lambda: pytest.fail("unexpected database access"))
    mismatched.bind(SimpleNamespace(c2_status=c2_status, c2_query=providers.c2_query))
    assert mismatched.execution_references.read(evidence, scene.version) is None
    assert mismatched.proof_ref(evidence, candidate.dependency, scene.version) is None
