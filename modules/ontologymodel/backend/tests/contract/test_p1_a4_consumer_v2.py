"""Query P1. The standalone HTTP host, with the existing delegated A4 test authorities."""

from dataclasses import replace
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic.json_schema import models_json_schema

from backend.tests.contract.test_a4_consumer_bundle import (
    ACTION, DECISION, EXPERIENCE, HEADERS, JUDGMENT, KEY, METHOD, METRIC, OTHER, PATH,
    RESOURCE, RULE, TERM, assert_error, checked, exact, host, request,
)
from cognitive_platform.domains.a_assets.a4_consumer import BundleError
from cognitive_platform.domains.a_assets.a4_consumer_v2 import BundleRequest, BundleResponse, REVISION


def test_public_schema_tracks_both_messages_and_errors():
    models = [BundleRequest, BundleResponse, BundleError]
    _, actual = models_json_schema([(m, "validation") for m in models], title=REVISION)
    file = Path(__file__).resolve().parents[3] / "contracts" / (REVISION + ".schema.json")
    schema = json.loads(file.read_text(encoding="utf-8"))
    # Python may reuse an equivalent Literal with a different import-order enum.
    def normalize(value):
        if isinstance(value, dict):
            return {k: sorted(v) if k == "enum" else normalize(v) for k, v in value.items()}
        if isinstance(value, list):
            return [normalize(item) for item in value]
        return value

    assert normalize(schema["$defs"]) == normalize(actual["$defs"])


def read(host, *refs, **options):
    response = request(host, *refs, contract_revision=REVISION, **options)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    value = response.json()
    BundleResponse.model_validate(value)
    assert value["contract_revision"] == REVISION
    assert value["execution_readiness"] == "UNKNOWN"
    return value


def test_explicit_revision_and_summary(host):
    old = checked(request(host, TERM))
    assert "dependency_coverage" not in old
    data = read(host, TERM, level="SUMMARY")
    assert data["dependency_coverage"] == "NOT_CHECKED"
    assert data["primary"] == old["primary"]
    assert "content" not in data["contents"][0]
    assert_error(request(host, TERM, contract_revision=REVISION, budget={"response_bytes": 10}), 413, "RESPONSE_LIMIT")
    assert_error(request(host, TERM, contract_revision=REVISION, sql="anything"), 400, "INVALID_REQUEST")
    assert_error(request(host, TERM, contract_revision=REVISION, include_optional=1), 400, "INVALID_REQUEST")
    assert_error(request(host, dict(asset_id=TERM, exact=dict(data["primary"][0]["exact"], digest="e" * 64)),
                         contract_revision=REVISION), 404, "ASSET_UNAVAILABLE")
    schema = host.app.openapi()["paths"][PATH]["post"]
    assert len(schema["requestBody"]["content"]["application/json"]["schema"]["oneOf"]) == 2


@pytest.mark.parametrize("revision", [None, 2, "v2", "a4.context-bundle.consumer.v3"])
def test_unknown_revision_is_not_downgraded(host, revision):
    assert_error(request(host, TERM, contract_revision=revision), 400, "INVALID_REQUEST")


def test_semantics_and_older_definitions(host):
    package = read(host, OTHER)["primary"][0]

    def unit(name):
        local = dict(package["exact"], iri=f"urn:studio:{name}", semantic_kind="CLASS")
        return read(host, dict(asset_id=OTHER, exact=local))["contents"][0]["content"]

    assert unit("Gallery")["paths"] == [dict(iri="urn:studio:shows", direction="OUTGOING", cardinality="UNKNOWN")]
    assert unit("Exhibit")["paths"][0]["direction"] == "INCOMING"
    data = read(host, TERM, METRIC, RULE, depth=0)
    assert data["dependency_coverage"] == "INCOMPLETE" and data["followup"]
    assert all(r["mode"] == "EXACT" for r in data["relations"])
    items = {row["asset_kind"]: row["content"] for row in data["contents"]}
    assert items["B2_TERM"]["aliases"] == ["开馆"]
    for kind in ("B2_METRIC", "B2_RULE"):
        assert items[kind]["input_status"] == "DEFINITION_ONLY"
        assert items[kind]["parameters"] == [dict(name="threshold", datatype="integer")]


def test_knowledge_scope_and_conditions(host):
    data = read(host, EXPERIENCE, JUDGMENT, DECISION, ACTION, dict(asset_id=METHOD, steps=["S2"]),
                include_optional=True, depth=2)
    assert data["scope"] == [dict(asset_id=METHOD, steps=["S2"], perspectives=[])]
    assert "METHOD_SCOPE" in data["limits"]
    assert "CONDITION_PENDING" in data["limits"]
    rows = {item["asset_kind"]: item for item in data["contents"]}
    assert {"B31_EXPERIENCE", "B32_METHOD", "B33_JUDGMENT", "B34_DECISION", "B35_ACTION"} <= rows.keys()
    assert all(item["untrusted"] for item in rows.values())
    assert not any(name in json.dumps(data) for name in ("source_json", "config_ref", "draft_key", "review_ref"))
    host.scene.security.denied.add(("offline-app", "c1.read"))
    # A dependency needed to evaluate a condition may not be silently dropped.
    assert_error(request(host, dict(asset_id=METHOD, steps=["S2"]), depth=2,
                         contract_revision=REVISION), 404, "ASSET_UNAVAILABLE")


def test_c1_search_and_exact_resource_pin(host, monkeypatch):
    monkeypatch.setattr(host.providers.a4._service, "_cursor_key", b"x" * 32)
    response = host.client.get("/api/a4/assets", params={"kind": "C1_RESOURCE", "query": "藏品统计资源"},
                               headers=HEADERS)
    assert response.status_code == 200, response.text
    pin = response.json()["items"][0]["exact_reference"]
    assert pin == dict(asset_id=RESOURCE, resource_revision=1, activation_revision=5)
    data = read(host, pin, include_related=True)
    assert data["contents"][0]["resource_kind"] == "RELATIONAL"
    assert data["primary"] == [pin]
    assert_error(request(host, dict(pin, activation_revision=4), contract_revision=REVISION), 404, "ASSET_UNAVAILABLE")
    assert_error(request(host, pin, pin, contract_revision=REVISION), 400, "INVALID_REQUEST")
    host.scene.c1.sources["s"]["enabled"] = False
    assert_error(request(host, pin, contract_revision=REVISION), 404, "ASSET_UNAVAILABLE")
    host.scene.c1.sources["s"]["enabled"] = True
    host.scene.security.denied.add(("offline-app", "c1.read"))
    assert_error(request(host, pin, contract_revision=REVISION), 404, "ASSET_UNAVAILABLE")


def test_no_identity_no_version_bypass(host):
    data = dict(contract_revision=REVISION, references=[exact(host.scene)])
    assert_error(host.client.post(PATH, json=data), 401, "AUTHENTICATION_REQUIRED")
    assert_error(host.client.post(PATH, json=data, headers={"Authorization": "Bearer other-tenant"}),
                 404, "ASSET_UNAVAILABLE")
    host.scene.security.denied.add(("offline-app", "a4.context.standard"))
    assert_error(request(host, KEY.asset_id, contract_revision=REVISION), 404, "ASSET_UNAVAILABLE")


@pytest.mark.parametrize("decision,state", [(None, "PENDING"), (True, "REQUIRED"), (False, "NOT_TRIGGERED")])
def test_only_trusted_condition_state(host, monkeypatch, decision, state):
    monkeypatch.setattr(host.providers.a4._service, "_condition_reader",
                        SimpleNamespace(read=lambda token, version, use: decision))
    data = read(host, dict(asset_id=METHOD, steps=["S2"]), depth=2)
    edge, = [edge for edge in data["relations"] if "condition_state" in edge]
    assert edge["condition_state"] == state and edge["included"] is bool(decision)
    assert (data["dependency_coverage"] == "PENDING") == (decision is None)
    assert_error(request(host, METHOD, contract_revision=REVISION, condition_state="REQUIRED"),
                 400, "INVALID_REQUEST")


def test_revision_and_scope_cannot_change_while_reading(host):
    scene = host.scene
    original = scene.b1.search_index.side_effect
    event = scene.lifecycle.latest(KEY.asset_id)
    newer = replace(event, revision=2, version=replace(event.version, lifecycle_revision=2))
    scene.b1.search_index.side_effect = lambda *args: (scene.lifecycle.append(newer), original(*args))[1]
    assert_error(request(host, KEY.asset_id, contract_revision=REVISION), 503, "UNAVAILABLE")
    scene.b1.search_index.side_effect = original
    assert_error(request(host, exact(scene), contract_revision=REVISION), 404, "ASSET_UNAVAILABLE")
    scene.security.asset_ids_allowed += tuple(f"{i:032x}" for i in range(100, 134))
    assert_error(request(host, OTHER, contract_revision=REVISION), 503, "UNAVAILABLE")


def test_search_alias_and_overflow_cannot_mean_unique(host, monkeypatch):
    scene = host.scene
    service = host.providers.a4._service
    monkeypatch.setattr(service, "_cursor_key", b"q" * 32)
    monkeypatch.setattr(scene.lifecycle, "latest_many", lambda ids: {k: scene.lifecycle.latest(k) for k in ids},
                        raising=False)
    monkeypatch.setattr(service._projection, "read", lambda ids: {}, raising=False)
    params = dict(query="开馆", kind="B2_TERM", include_related="false")
    url = "/api/a4/assets"
    response = host.client.get(url, params=params, headers=HEADERS)
    assert response.status_code == 200
    hit, = response.json()["items"]
    assert hit["asset_id"] == TERM and hit["matches"][0]["evidence"][0]["field"] == "ALIAS"
    assert read(host, dict(asset_id=TERM, exact=hit["exact_reference"]))["primary"][0]["asset_id"] == TERM
    original = service._search_sources.contents
    monkeypatch.setattr(service._search_sources, "contents", lambda *args, **kwargs: original(*args, **kwargs) * 1025)
    assert_error(host.client.get(url, params=params, headers=HEADERS), 503, "UNAVAILABLE")


@pytest.mark.parametrize("host", [40], indirect=True)
def test_ambiguous_across_pages_and_batches(host, monkeypatch):
    scene = host.scene
    service = host.providers.a4._service
    monkeypatch.setattr(service._discovery_scope, "batched_discovery", True, raising=False)
    monkeypatch.setattr(service, "_cursor_key", b"q" * 32)
    monkeypatch.setattr(service._projection, "read", lambda ids: {}, raising=False)
    batches = []

    def latest(ids):
        batches.append(len(ids))
        return {key: scene.lifecycle.latest(key) for key in ids}

    monkeypatch.setattr(scene.lifecycle, "latest_many", latest, raising=False)
    url = "/api/a4/assets"
    params = dict(query="开馆", kind="B2_TERM", include_related="false", limit=20)
    seen = []
    for page in range(3):
        response = host.client.get(url, params=params, headers=HEADERS)
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["ambiguous"] is True and len(body["items"]) == (20 if page < 2 else 1)
        seen.extend(row["asset_id"] for row in body["items"])
        params["cursor"] = body["next_cursor"]
        if page == 0:
            first_cursor = params["cursor"]
    assert params["cursor"] is None and len(set(seen)) == 41
    assert batches == [32, 9] * 6
    endpoints = []

    def active(ids, *, target_ids):
        endpoints.append((ids, target_ids))
        return ()

    monkeypatch.setattr(scene.mapping, "active_associations", active, raising=False)
    related = dict(query="开馆", kind="B2_TERM", include_related="true", limit=1)
    response = host.client.get(url, params=related, headers=HEADERS)
    assert response.status_code == 200 and response.json()["ambiguous"] is True
    assert len(endpoints) == 2 and all(set(left) == set(right) == set(seen) for left, right in endpoints)
    params["cursor"] = first_cursor
    scene.security.asset_ids_allowed = tuple(k for k in scene.security.asset_ids_allowed if k != seen[-1])
    assert_error(host.client.get(url, params=params, headers=HEADERS), 409, "CURSOR_STALE")


@pytest.mark.parametrize("host", [35], indirect=True)
def test_governance_pagination_needs_host_opt_in(host, monkeypatch):
    service = host.providers.a4._service
    params = dict(view="GOVERNANCE", kind="B2_TERM", limit=10)
    url = "/api/a4/assets"
    monkeypatch.setattr(service._discovery_scope, "batched_discovery", True, raising=False)
    assert_error(host.client.get(url, params=params, headers=HEADERS), 503, "UNAVAILABLE")
    monkeypatch.setattr(service._discovery_scope, "batched_governance", True, raising=False)
    seen = []
    for size in (10, 10, 10, 6):
        response = host.client.get(url, params=params, headers=HEADERS)
        assert response.status_code == 200, response.text
        page = response.json()
        assert len(page["items"]) == size
        seen.extend(row["asset_id"] for row in page["items"])
        params["after"] = page["next_after"]
    assert params["after"] is None and len(set(seen)) == 36
    host.scene.security.asset_ids_allowed = tuple(f"{i:032x}" for i in range(65))
    assert_error(host.client.get(url, params={"view": "GOVERNANCE"}, headers=HEADERS), 503, "UNAVAILABLE")


def test_batched_scope_search_and_context(host, monkeypatch):
    scene = host.scene
    service = host.providers.a4._service
    monkeypatch.setattr(service._discovery_scope, "batched_discovery", True, raising=False)
    monkeypatch.setattr(service, "_cursor_key", b"q" * 32)
    monkeypatch.setattr(service._projection, "read", lambda ids: {}, raising=False)
    monkeypatch.setattr(scene.lifecycle, "latest_many", lambda ids: {k: scene.lifecycle.latest(k) for k in ids},
                        raising=False)
    original = service._assets.list_assets
    batches = []

    def traced(evidence, ids):
        batches.append(ids)
        return original(evidence, ids)

    monkeypatch.setattr(service._assets, "list_assets", traced)
    scene.security.asset_ids_allowed += tuple(f"{i:032x}" for i in range(1, 34))
    params = dict(query="开馆", kind="B2_TERM", include_related="false")
    url = "/api/a4/assets"
    response = host.client.get(url, params=params, headers=HEADERS)
    assert response.status_code == 200, response.text
    assert [row["asset_id"] for row in response.json()["items"]] == [TERM]
    assert len(batches) == 4 and all(0 < len(batch) <= 32 for batch in batches)
    assert TERM in batches[1]
    assert read(host, TERM)["primary"][0]["asset_id"] == TERM
    scene.security.asset_ids_allowed = tuple(i for i in scene.security.asset_ids_allowed if i != TERM)
    assert not host.client.get(url, params=params, headers=HEADERS).json()["items"]
    assert_error(request(host, TERM, contract_revision=REVISION), 404, "ASSET_UNAVAILABLE")
    scene.security.asset_ids_allowed = tuple(f"{i:032x}" for i in range(65))
    assert_error(host.client.get(url, params=params, headers=HEADERS), 503, "UNAVAILABLE")
