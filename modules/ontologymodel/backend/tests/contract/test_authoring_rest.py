from base64 import b64encode

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.tests.unit.test_b1_semantics import EVIDENCE, _Identity, _MemoryStore, _Policy
from backend.tests.unit.test_be06_a123_service import MemoryRepository
from cognitive_platform.authoring_rest import bind_authoring, router
from cognitive_platform.domains.a_assets.a123_model import SubjectRef
from cognitive_platform.domains.a_assets.a123_service import AssetService
from cognitive_platform.domains.a_assets.a123_sources import ProfessionalSources
from cognitive_platform.domains.b_cognition.b1_model import Model
from cognitive_platform.domains.b_cognition.b1_service import B1Service


class Directory:
    def eligible(self, evidence, subject):
        return evidence is EVIDENCE and subject == SubjectRef("USER", "demo-engineer")


class AuthoringPolicy(_Policy):
    def __init__(self, denied_actions):
        self.denied_actions = denied_actions

    def grant(self, principal, request):
        if request.action not in self.denied_actions and not any(
            (request.action, item) in self.denied_actions for item in request.scope
        ):
            return super().grant(principal, request)


def make_app(configured=True, denied_actions=(), model_scope=None):
    app = FastAPI()
    app.include_router(router)
    if configured:
        identity, policy = _Identity(), AuthoringPolicy(denied_actions)
        b1 = B1Service(_MemoryStore(), identity_provider=identity, policy_provider=policy)
        assets = AssetService(MemoryRepository(), ProfessionalSources(b1=b1, c1=None, a5=None),
                              identity_provider=identity, policy_provider=policy, directory=Directory())
        bind_authoring(app, assets=assets, models=b1,
                       verify_bearer=lambda token: EVIDENCE if token == "demo-engineer" else None, model_scope=model_scope)
    return app


HEADERS = {"Authorization": "Bearer demo-engineer"}
IMPORT = "/api/b1/model-imports"
REGISTER = "/api/a1/assets"
TTL = b"@prefix owl: <http://www.w3.org/2002/07/owl#> . <urn:orders:Order> a owl:Class ."


def payload(ttl=TTL):
    return {"domain": "orders", "model": "order-model", "name": "Orders", "version": "1",
            "members": [{"name": "orders.ttl", "content_base64": b64encode(ttl).decode()}]}


def test_create_model_and_register_asset_through_domain_services():
    client = TestClient(make_app())
    first = client.post(IMPORT, json=payload(), headers=HEADERS)
    assert first.status_code == 200, first.json()
    result = first.json()
    assert result["technical_status"] == "CANDIDATE" and result["created"] is True
    assert len(result["digest"]) == 64
    repeated = client.post(IMPORT, json=payload(), headers=HEADERS).json()
    assert repeated == {**result, "created": False}
    assert client.post(IMPORT, json=payload(TTL + b"\n"), headers=HEADERS).status_code == 409
    assert client.post(IMPORT, json={**payload(), "name": "New Label"}, headers=HEADERS).status_code == 409
    asset = {"professional_ref": {"kind": "B1_MODEL", "domain": "orders", "object_id": "order-model"},
             "owner": {"kind": "USER", "subject": "demo-engineer"}}
    assert client.post(REGISTER, json={**asset, "owner": {"kind": "USER", "subject": "unknown"}},
                       headers=HEADERS).status_code in (403, 422)
    registered = client.post(REGISTER, json=asset, headers=HEADERS)
    assert registered.status_code == 200 and registered.json()["asset_id"]
    assert client.post(REGISTER, json=asset, headers=HEADERS).json() == registered.json()


def test_authoring_fails_closed_and_bounds_requests():
    assert TestClient(make_app(False)).post(IMPORT, json=payload(), headers=HEADERS).status_code == 503
    client = TestClient(make_app())
    assert client.post(IMPORT, json=payload(), headers={"Authorization": "Bearer forged"}).status_code == 401
    assert client.post(IMPORT, json={**payload(), "tenant": "forged"}, headers=HEADERS).status_code == 400
    assert client.post(IMPORT, content=b" " * (3 * 1024 * 1024 + 1), headers=HEADERS).status_code == 413
    invalid = client.post(IMPORT, json=payload(b"wrong TTL"), headers=HEADERS)
    assert invalid.status_code == 422 and invalid.json()["validation"]
    corrected = client.post(IMPORT, json=payload(), headers=HEADERS)
    assert corrected.status_code == 200


def test_version_browser_uses_exact_version_and_returns_index_without_ttl():
    client = TestClient(make_app())
    imported = client.post(IMPORT, json=payload(), headers=HEADERS).json()
    key = {"domain": "orders", "model": "order-model", "version": "1"}
    response = client.post("/api/b1/version-browser", json=key, headers=HEADERS)
    assert response.status_code == 200
    result = response.json()
    assert result["digest"] == imported["digest"]
    assert result["entities"][0]["iri"] == "urn:orders:Order"
    assert result["next_after"] is None and "members" not in result
    assert client.post("/api/b1/version-browser", json={**key, "version": "2"}, headers=HEADERS).status_code == 404
    assert client.post("/api/b1/version-browser", json=key).status_code == 401


def test_version_browser_resolves_off_page_iri_without_switching_versions():
    client = TestClient(make_app())
    classes = b" ".join(f"<urn:orders:Class{i:02}> a owl:Class .".encode() for i in range(21))
    assert client.post(IMPORT, json=payload(TTL + b" " + classes), headers=HEADERS).status_code == 200
    path = "/api/b1/version-browser"
    key = {"domain": "orders", "model": "order-model", "version": "1"}
    page = client.post(path, json=key, headers=HEADERS).json()
    assert len(page["entities"]) == 20 and page["next_after"] == "urn:orders:Class19"
    query = {**key, "iri": "urn:orders:Order"}
    result = client.post(path, json=query, headers=HEADERS)
    assert result.status_code == 200 and result.json()["entity"]["iri"] == "urn:orders:Order"
    assert client.post(path, json={**query, "version": "2"}, headers=HEADERS).status_code == 404
    assert client.post(path, json={**query, "iri": "urn:missing"}, headers=HEADERS).status_code == 404
    assert client.post(path, json=query).status_code == 401
    assert client.post(path, json={**query, "after": page["next_after"]}, headers=HEADERS).status_code == 400

def test_model_versions_directory_requires_separate_grant_and_exact_model():
    path = "/api/b1/model-versions"
    key = {"domain": "orders", "model": "order-model"}
    client = TestClient(make_app())
    for version in ("1", "2"):
        assert client.post(IMPORT, json={**payload(), "version": version}, headers=HEADERS).status_code == 200
    assert client.post(path, json=key, headers=HEADERS).json() == {
        "name": "Orders", "versions": ["1", "2"], "next_after": None,
    }
    assert client.post(path, json={**key, "after": "1"}, headers=HEADERS).json()["versions"] == ["2"]
    assert client.post(path, json={**key, "domain": "other"}, headers=HEADERS).status_code == 404

    no_directory = TestClient(make_app(denied_actions={"b1.list_versions"}))
    assert no_directory.post(IMPORT, json=payload(), headers=HEADERS).status_code == 200
    assert no_directory.post(path, json=key, headers=HEADERS).status_code == 403
    browser = "/api/b1/version-browser"
    assert no_directory.post(browser, json={**key, "version": "1"}, headers=HEADERS).status_code == 200

    no_read = TestClient(make_app(denied_actions={"b1.read"}))
    assert no_read.post(IMPORT, json=payload(), headers=HEADERS).status_code == 200
    assert no_read.post(path, json=key, headers=HEADERS).status_code == 200
    assert no_read.post(browser, json={**key, "version": "1"}, headers=HEADERS).status_code == 403


def test_cross_model_references_are_version_pinned_and_permission_checked():
    denied = set()
    client = TestClient(make_app(denied_actions=denied))
    supplier = b"<urn:supply:Supplier> a <http://www.w3.org/2002/07/owl#Class> ."
    target = {"domain": "supply", "model": "suppliers", "version": "1"}
    target_payload = {**payload(supplier), **target, "name": "Suppliers"}
    assert client.post(IMPORT, json=target_payload, headers=HEADERS).status_code == 200
    assert client.post(IMPORT, json={**target_payload, "version": "2"}, headers=HEADERS).status_code == 200
    relation = (b" <urn:orders:supplier> a owl:ObjectProperty ; "
                b"<http://www.w3.org/2000/01/rdf-schema#domain> <urn:orders:Order> ; "
                b"<http://www.w3.org/2000/01/rdf-schema#range> <urn:supply:Supplier> .")
    source = {"domain": "orders", "model": "order-model", "version": "1"}
    assert client.post(IMPORT, json={**payload(TTL + relation), "targets": [target]}, headers=HEADERS).status_code == 200

    path = "/api/b1/version-references"
    outgoing = {**source, "direction": "outgoing"}
    unresolved = client.post(path, json=outgoing, headers=HEADERS).json()["items"][0]
    assert unresolved["status"] == "UNRESOLVED" and unresolved["target"] is None
    resolved = client.post(path, json={**outgoing, "other": target}, headers=HEADERS).json()["items"][0]
    assert resolved["status"] == "RESOLVED" and resolved["target"] == target
    wrong = client.post(path, json={**outgoing, "other": {**target, "version": "2"}}, headers=HEADERS).json()["items"][0]
    assert wrong["status"] == "UNRESOLVED" and wrong["target"] is None

    incoming = {**target, "direction": "incoming", "other": source, "iri": "urn:supply:Supplier"}
    assert client.post(path, json=incoming, headers=HEADERS).json()["items"][0]["source"] == source
    assert client.post(path, json={**incoming, "other": None}, headers=HEADERS).status_code == 400
    assert client.post(path, json=outgoing).status_code == 401
    denied.add("b1.read")
    assert client.post(path, json={**outgoing, "other": target}, headers=HEADERS).status_code == 403


def test_version_graph_filters_the_exact_version_and_bounds_the_display():
    client = TestClient(make_app())
    classes = b" ".join(f"<urn:orders:Class{i:02}> a owl:Class .".encode() for i in range(65))
    relation = (b" <urn:orders:Class00> <http://www.w3.org/2000/01/rdf-schema#subClassOf> <urn:orders:Class01> ."
                b" <urn:orders:rel> a owl:ObjectProperty ; "
                b"<http://www.w3.org/2000/01/rdf-schema#domain> <urn:orders:Class00> ; "
                b"<http://www.w3.org/2000/01/rdf-schema#range> <urn:orders:Class01> .")
    assert client.post(IMPORT, json=payload(TTL + b" " + classes + relation), headers=HEADERS).status_code == 200
    key = {"domain": "orders", "model": "order-model", "version": "1"}
    path = "/api/b1/version-graph"
    full = client.post(path, json=key, headers=HEADERS).json()
    assert full["total_classes"] == full["matched_classes"] == 66
    assert len(full["nodes"]) == 60
    assert {edge["kind"] for edge in full["edges"]} == {"DECLARED", "PROJECTION"}
    filtered = client.post(path, json={**key, "query": "class64"}, headers=HEADERS).json()
    assert filtered["nodes"] == [{"iri": "urn:orders:Class64", "name": "urn:orders:Class64", "external": False}]
    assert filtered["edges"] == []
    assert client.post(path, json={**key, "version": "2"}, headers=HEADERS).status_code == 404
    assert client.post(path, json=key).status_code == 401

def test_model_discovery_is_limited_to_host_scope_and_model_grants():
    key = Model("orders", "order-model")
    other = Model("supply", "warehouse")
    scope = lambda evidence: (key, key) if evidence is EVIDENCE else ()
    client = TestClient(make_app(model_scope=scope))
    assert client.post(IMPORT, json=payload(), headers=HEADERS).status_code == 200
    assert client.post(IMPORT, json={**payload(), "domain": other.domain, "model": other.model,
                                    "name": "Warehouse"}, headers=HEADERS).status_code == 200
    path = "/api/b1/model-discovery"
    assert client.post(path, json={"query": "ORD"}, headers=HEADERS).json() == {
        "items": [{"domain": "orders", "model": "order-model", "name": "Orders"}], "next_after": None,
    }
    assert client.post(path, json={"query": "warehouse"}, headers=HEADERS).json()["items"] == []
    assert client.post(path, json={"after": "orders"}, headers=HEADERS).json()["items"] == []
    assert client.post(path, json={"candidates": [{"domain": other.domain}]}, headers=HEADERS).status_code == 400
    assert client.post(path, json={}).status_code == 401
    assert TestClient(make_app()).post(path, json={}, headers=HEADERS).status_code == 503

    denied = TestClient(make_app(denied_actions={"b1.list_versions"}, model_scope=scope))
    assert denied.post(IMPORT, json=payload(), headers=HEADERS).status_code == 200
    assert denied.post(path, json={}, headers=HEADERS).json()["items"] == []

def test_version_comparison_reports_structure_and_requires_both_version_grants():
    denied = set()
    client = TestClient(make_app(denied_actions=denied))
    baseline = TTL + b" <urn:orders:Legacy> a owl:Class ."
    target = (TTL + b" <urn:orders:Order> <http://www.w3.org/2000/01/rdf-schema#label> \"New label\" ."
              b" <urn:orders:New> a owl:Class ."
              b" <urn:orders:related> a owl:ObjectProperty ;"
              b" <http://www.w3.org/2000/01/rdf-schema#domain> <urn:orders:Order> ;"
              b" <http://www.w3.org/2000/01/rdf-schema#range> <urn:orders:New> .")
    assert client.post(IMPORT, json=payload(baseline), headers=HEADERS).status_code == 200
    assert client.post(IMPORT, json={**payload(target), "version": "2"}, headers=HEADERS).status_code == 200
    path = "/api/b1/version-comparison"
    query = {"domain": "orders", "model": "order-model", "version": "1", "compare_to": "2"}
    response = client.post(path, json=query, headers=HEADERS)
    assert response.status_code == 200
    data = response.json()
    assert data["totals"] == {"ADDED": 3, "REMOVED": 1, "CHANGED": 1}
    assert data["baseline_digest"] != data["target_digest"]
    reversed_result = client.post(path, json={**query, "version": "2", "compare_to": "1"}, headers=HEADERS).json()
    assert reversed_result["totals"] == {"ADDED": 1, "REMOVED": 3, "CHANGED": 1}
    assert reversed_result["baseline_digest"] == data["target_digest"]
    assert reversed_result["target_digest"] == data["baseline_digest"]
    filtered = client.post(path, json={**query, "action": "ADDED", "query": "RELATED"}, headers=HEADERS).json()
    assert filtered["totals"] == data["totals"]
    assert filtered["matched_count"] == 2
    assert {item["type"] for item in filtered["items"]} == {"ENTITY", "RELATION"}
    for change_type in ("ENTITY", "RELATION"):
        category = {**query, "action": "ADDED", "query": "RELATED", "change_type": change_type}
        page = client.post(path, json=category, headers=HEADERS).json()
        export = client.post(path, json={**category, "export_batch": True}, headers=HEADERS).json()
        assert page == export
        assert page["matched_count"] == 1 and page["totals"] == data["totals"]
        assert page["items"][0]["type"] == change_type
    assert client.post(path, json={**query, "change_type": "unknown"}, headers=HEADERS).status_code == 400
    assert client.post(path, json={**query, "action": "REMOVED", "query": "related"}, headers=HEADERS).json()["items"] == []
    assert {"type": "ENTITY", "action": "CHANGED", "iri": "urn:orders:Order", "fields": ["labels"]} in data["items"]
    assert {"type": "RELATION", "action": "ADDED", "source": "urn:orders:Order",
            "predicate": "urn:orders:related", "target": "urn:orders:New"} in data["items"]
    assert client.post(path, json={**query, "compare_to": "1"}, headers=HEADERS).status_code == 422
    assert client.post(path, json={**query, "compare_to": "3"}, headers=HEADERS).status_code == 404

    detail_query = {**query, "iri": "urn:orders:Order"}
    detail = client.post(path, json=detail_query, headers=HEADERS).json()
    assert detail == {"iri": "urn:orders:Order", "fields": [{
        "field": "labels", "before": {"values": [], "total": 0, "truncated": False, "changed_indices": []},
        "after": {"values": ["New label"], "total": 1, "truncated": False, "changed_indices": [0]},
    }]}
    assert client.post(path, json={**detail_query, "offset": 30}, headers=HEADERS).status_code == 422
    assert client.post(path, json={**detail_query, "iri": "urn:orders:Legacy"}, headers=HEADERS).status_code == 404

    denied.add(("b1.read", "b1/model/orders/order-model/version/2"))
    assert client.post(path, json=detail_query, headers=HEADERS).status_code == 403
    assert client.post(path, json=query, headers=HEADERS).status_code == 403
    single = {field: query[field] for field in ("domain", "model", "version")}
    assert client.post("/api/b1/version-browser", json=single, headers=HEADERS).status_code == 200

def test_version_comparison_field_preview_is_bounded():
    from cognitive_platform.domains.b_cognition.b1_comparison import compare_entity_values

    baseline = {"comments": [["原说明", "zh", ""]]}
    revised = {"comments": [["a" * 600, "", ""]] + [[str(i), "zh", ""] for i in range(15)]}
    detail, = compare_entity_values(baseline, revised)
    assert detail["before"] == {"values": ["原说明 · zh"], "total": 1, "truncated": False}
    assert detail["after"]["total"] == 16 and detail["after"]["truncated"] is True
    assert all("changed_indices" not in detail[side] for side in ("before", "after"))
    assert len(detail["after"]["values"]) == 12
    assert detail["after"]["values"][0] == ("a" * 512) + "…"

def test_version_comparison_filters_before_paging():
    client = TestClient(make_app())
    classes = b" ".join(f"<urn:orders:old{i:02}> a owl:Class .".encode() for i in range(35))
    assert client.post(IMPORT, json=payload(TTL + b" " + classes), headers=HEADERS).status_code == 200
    modified = TTL + b" <urn:orders:other> a owl:Class ."
    assert client.post(IMPORT, json={**payload(modified), "version": "2"}, headers=HEADERS).status_code == 200
    path = "/api/b1/version-comparison"
    query = {"domain": "orders", "model": "order-model", "version": "1", "compare_to": "2",
             "action": "REMOVED", "query": "OLD", "change_type": "ENTITY"}
    first = client.post(path, json=query, headers=HEADERS).json()
    second = client.post(path, json={**query, "offset": first["next_offset"]}, headers=HEADERS).json()
    assert first["next_offset"] == 30 and second["next_offset"] is None
    assert first["matched_count"] == second["matched_count"] == 35
    assert [item["iri"] for item in first["items"] + second["items"]] == [
        f"urn:orders:old{i:02}" for i in range(35)
    ]
    assert first["totals"] == second["totals"] == {"REMOVED": 35, "ADDED": 1, "CHANGED": 0}
    exported = client.post(path, json={**query, "export_batch": True}, headers=HEADERS).json()
    assert exported["items"] == first["items"] + second["items"]
    assert exported["matched_count"] == 35 and exported["next_offset"] is None
    assert client.post(path, json={**query, "export_batch": True}).status_code == 401

def test_field_markers_compare_raw_language_values_and_preserve_duplicates():
    from cognitive_platform.domains.b_cognition.b1_comparison import compare_entity_values

    previous = {"labels": [["unchanged", "", ""], ["name", "zh", ""], ["name", "zh", ""]]}
    current = {"labels": [["name", "en", ""], ["unchanged", "", ""], ["name", "zh", ""]]}
    detail, = compare_entity_values(previous, current)
    assert detail["before"]["changed_indices"] == [2]
    assert detail["after"]["changed_indices"] == [0]
