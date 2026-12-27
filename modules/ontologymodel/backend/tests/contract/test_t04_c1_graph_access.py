"""SC-06/08 — isolated non-manufacturing graph with delegated principals."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock

from fastapi.testclient import TestClient
import pytest

from backend.tests.fixtures.int02_provider import OfflineScene
from cognitive_platform.c1_http import C1GraphHttpBinding, C1GraphTarget
from cognitive_platform.composition import TrustedHttpRuntime
from cognitive_platform.domains.c_resources import c1_graph_access as graph
from cognitive_platform.domains.c_resources.c1_model import C1Error
from cognitive_platform.domains.g_governance.access_control import AccessControl
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.trusted_host import TrustedHostBindings, TrustedHostSettings, create_app
from scripts.initialization.supply_chain.local_02_dev import DevelopmentAuthority


@pytest.fixture
def ledger():
    expiry = datetime.now(UTC) + timedelta(hours=1)
    auth = DevelopmentAuthority("fixture", expiry, lambda: False)
    key = graph.GraphKey("db", 2, "ledger", 3, "posting", 7, 4)
    for action in ("c1.graph.inspect", "c1.graph.read"):
        auth.allow(action, "c1.graph", "c1/source/db", "c1/resource/ledger",
                   "c1/source/db/revision/2", "c1/resource/ledger/revision/3", "a5/mapping/posting/7/4")
    c1 = Mock()
    c1.get_source.return_value = dict(source_id="db", revision=2, kind="NEO4J", credential_ref="ref")
    c1.get_resource.return_value = dict(source_id="db", resource_id="ledger", revision=3, kind="GRAPH",
                                        location=dict(database="test", subgraph="L", load_batch_id="B"))
    nodes = tuple(("urn:" + i, "Entry", "voucher", i) for i in "ABC")
    links = (("urn:x", "urn:A", "urn:B"), ("urn:y", "urn:B", "urn:C"))
    grant = graph.GraphGrant(key, "approved", expiry, "urn:next", "NEXT", ("IN", "OUT"), nodes, links,
                             (("Entry", "amount", "integer"),), (("batch", "B"),), 2, 4096, 2)
    query = graph.GraphRequest(key, "urn:A", "urn:next", "OUT", 2, 3, 2, 4096, 2)
    reader, policy = Mock(), Mock()
    policy.resolve.return_value = grant

    def read(source, location, grant, *, structure, timeout):
        assert 0 < timeout <= query.timeout
        rows = [(iri, [label], {key: value, "amount": "INTEGER NOT NULL" if structure else 19}, dict(grant.version))
                for iri, label, key, value in grant.nodes]
        return rows, [(*edge, grant.relationship, dict(grant.version)) for edge in grant.edges]

    reader.read.side_effect = read
    port = graph.C1GraphAccess(c1, identity_provider=auth, policy_provider=auth, policy=policy, reader=reader)
    return SimpleNamespace(auth=auth, evidence=auth.evidence, c1=c1, port=port, query=query, grant=grant,
                           policy=policy, reader=reader, raw=read)


def test_disabled_source_blocks_graph_before_reader(ledger):
    ledger.c1.get_source.return_value["enabled"] = 0
    with pytest.raises(C1Error, match="GRAPH_VERSION_MISMATCH"):
        ledger.port.inspect(ledger.evidence, ledger.query)
    ledger.reader.read.assert_not_called()


def test_readiness_structure_and_two_way_walk(ledger):
    p, e, q = ledger.port, ledger.evidence, ledger.query
    ready = p.readiness(e, q)
    structure = p.inspect(e, q)
    facts = p.read(e, q)
    assert ready["proof"] == structure["proof"] == facts["proof"] and "nodes" not in ready
    assert structure["nodes"][0]["properties"] == {"amount": "integer"}
    assert [(n["key"], n["properties"]) for n in facts["nodes"]] == [(k, {"amount": 19}) for k in "ABC"]
    assert facts["complete"] and len(facts["edges"]) == 2
    assert p.read(e, replace(q, start="urn:C", direction="IN"))["edges"] == facts["edges"]
    assert len(p.read(e, replace(q, depth=1))["edges"]) == 1


@pytest.mark.parametrize("change", [dict(start="urn:D"), dict(predicate="MATCH (n) RETURN n"),
                                     dict(direction="BOTH"), dict(depth=True), dict(timeout=float("nan")),
                                     dict(timeout=3), dict(depth=3), dict(edges=3), dict(nodes=4)])
def test_refuse_before_reader(ledger, change):
    with pytest.raises((AuthorizationDenied, C1Error)):
        ledger.port.read(ledger.evidence, replace(ledger.query, **change))
    ledger.reader.read.assert_not_called()


@pytest.mark.parametrize("field", ["source_revision", "revision", "mapping_revision", "generation"])
def test_exact_scope(ledger, field):
    with pytest.raises(AuthorizationDenied):
        ledger.port.read(ledger.evidence, replace(ledger.query, key=replace(ledger.query.key, **{field: 9})))
    ledger.reader.read.assert_not_called()


@pytest.mark.parametrize("case", ["user", "app", "expired", "binding", "evidence"])
def test_authority_and_source(ledger, case):
    if case in ("user", "app"):
        ledger.auth.policy[getattr(ledger.auth, case)].clear()
    elif case == "expired":
        ledger.policy.resolve.return_value = replace(ledger.grant, expires=datetime.now(UTC))
    elif case == "binding":
        ledger.c1.get_resource.return_value["source_id"] = "other"
    else:
        ledger.evidence = object()
    with pytest.raises((AuthorizationDenied, C1Error)):
        ledger.port.read(ledger.evidence, ledger.query)
    ledger.reader.read.assert_not_called()


@pytest.mark.parametrize("case", ["withdraw", "changed", "timeout", "bad_type", "partial", "metadata", "leak",
                                  "cycle", "failure", "edges", "nodes", "response_bytes"])
def test_no_partial_disclosure(ledger, case, monkeypatch):
    q = ledger.query
    if case == "cycle":
        edges = (ledger.grant.edges[0], ("urn:z", "urn:B", "urn:A"))
        ledger.policy.resolve.return_value = replace(ledger.grant, edges=edges)
    if case in ("nodes", "edges", "response_bytes"):
        q = replace(q, **{case: 1})
    if case == "timeout":
        monkeypatch.setattr(graph, "monotonic", iter([0, 1, 4]).__next__)

    def read(*args, **kwargs):
        rows, links = ledger.raw(*args, **kwargs)
        if case == "withdraw":
            ledger.auth.revoked = lambda: True
        if case == "changed":
            ledger.policy.resolve.return_value = replace(ledger.grant, evidence_ref="changed")
        if case == "partial":
            links.pop()
        if case == "metadata":
            links[0][-1]["batch"] = "stale"
        if case == "bad_type":
            rows[0][2]["amount"] = True
        if case == "leak":
            rows[0][2]["unapproved"] = "private"
        if case == "failure":
            raise RuntimeError("private")
        return rows, links

    ledger.reader.read.side_effect = read
    with pytest.raises((AuthorizationDenied, C1Error)) as exc:
        ledger.port.read(ledger.evidence, q)
    assert "private" not in str(exc.value)
    ledger.reader.read.assert_called_once()


GRAPH_ROUTE = "/c1/v1/graph-query"
DESCRIPTION_ROUTE = "/c1/v1/graph-capabilities"
ASSET = "01" * 16
ASSET_SCOPE = f"a1/asset/{ASSET}"
BODY = dict(asset_id=ASSET, start="urn:A", predicate="urn:next", direction="OUT", depth=2)
HEADERS = {"Authorization": "Bearer test-user", "X-Delegation-Token": "test-app"}


@pytest.fixture
def http_graph(ledger):
    ledger.auth.allow("a4.context.summary", "a4.asset", ASSET_SCOPE)
    ledger.auth.allow("a4.context.summary", "a4.asset", f"a1/asset/{'02' * 16}")
    authority = AccessControl(ledger.auth, ledger.auth)
    providers = replace(OfflineScene().build(), authorize=authority.authorize)
    target = C1GraphTarget(ledger.query.key, 3, 2, 4096, 2)
    resolver = Mock(side_effect=lambda e, asset: target if asset == ASSET else None)
    readiness = Mock()

    def request_evidence(request):
        if all(request.headers.getlist(name) == [value] for name, value in HEADERS.items()):
            return ledger.evidence
        return None

    bindings = TrustedHostBindings(
        providers=providers,
        runtime=TrustedHttpRuntime(a4_evidence=request_evidence, verify_bearer=lambda _: None),
        readiness=readiness,
        c1_graph=C1GraphHttpBinding(ledger.port, resolver),
    )
    settings = TrustedHostSettings("test_host:build", "test", "", "", "", "test-db")

    def app(config=bindings):
        return create_app(settings=settings, adapter_factory=lambda _: config)

    with TestClient(app()) as client:
        yield SimpleNamespace(client=client, bindings=bindings, app=app, resolve=resolver,
                              target=target, readiness=readiness)


def assert_http_error(response, status, code):
    assert response.status_code == status
    assert response.json() == {"error": {"code": code}}
    assert response.headers["Cache-Control"] == "no-store"


def test_graph_http_is_opt_in(http_graph):
    app = http_graph.app(replace(http_graph.bindings, c1_graph=None))
    with TestClient(app) as client:
        assert client.post(GRAPH_ROUTE, json=BODY, headers=HEADERS).status_code == 404
        assert client.post(DESCRIPTION_ROUTE, json={"asset_id": ASSET}, headers=HEADERS).status_code == 404
    http_graph.resolve.assert_not_called()


def test_graph_http_returns_exact_facts_and_proof(http_graph, ledger):
    response = http_graph.client.post(GRAPH_ROUTE, json=BODY, headers=HEADERS)
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    facts = response.json()
    assert set(facts) == {"kind", "key", "proof", "observed_at", "complete", "nodes", "edges"}
    assert facts["kind"] == "FACTS" and facts["complete"] is True
    assert datetime.fromisoformat(facts.pop("observed_at")).tzinfo is not None
    ledger.reader.read.assert_called_once()
    assert ledger.reader.read.call_args.kwargs["structure"] is False
    assert http_graph.resolve.call_count == 2
    http_graph.resolve.assert_called_with(ledger.evidence, ASSET)
    expected = ledger.port.read(ledger.evidence, ledger.query)
    expected.pop("observed_at")
    assert facts == expected


def test_graph_capabilities_describes_only_live_selectors_without_reading_graph(http_graph, ledger):
    response = http_graph.client.post(DESCRIPTION_ROUTE, json={"asset_id": ASSET}, headers=HEADERS)
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    capabilities = response.json()
    assert capabilities == {
        "asset_id": ASSET, "status": "AVAILABLE", "predicate": "urn:next",
        "starts": [dict(start=f"urn:{key}", business_key=key, directions=[
            dict(direction="OUT", min_depth=1, max_depth=2, has_neighbors=key != "C"),
            dict(direction="IN", min_depth=1, max_depth=2, has_neighbors=key != "A"),
        ]) for key in "ABC"],
        "limits": dict(max_nodes=3, max_edges=2, max_response_bytes=4096, timeout_seconds=2),
    }
    ledger.reader.read.assert_not_called()
    assert http_graph.resolve.call_count == 2
    candidate = capabilities["starts"][-1]
    selector = next(direction for direction in candidate["directions"] if direction["has_neighbors"])
    result = http_graph.client.post(GRAPH_ROUTE, json=dict(
        asset_id=capabilities["asset_id"], start=candidate["start"], predicate=capabilities["predicate"],
        direction=selector["direction"], depth=selector["max_depth"],
    ), headers=HEADERS)
    assert result.status_code == 200
    assert len(result.json()["edges"]) == 2


def test_graph_capabilities_reflects_grant_and_budget_without_caching(http_graph, ledger):
    ledger.policy.resolve.return_value = replace(ledger.grant, directions=("OUT",))
    http_graph.target = replace(http_graph.target, nodes=2, edges=1)
    http_graph.resolve.side_effect = None
    http_graph.resolve.return_value = http_graph.target
    response = http_graph.client.post(DESCRIPTION_ROUTE, json={"asset_id": ASSET}, headers=HEADERS)
    assert response.status_code == 200
    a, b, c = response.json()["starts"]
    assert a["directions"] == [dict(direction="OUT", min_depth=1, max_depth=1, has_neighbors=True)]
    assert b["directions"] == [dict(direction="OUT", min_depth=1, max_depth=2, has_neighbors=True)]
    assert c["directions"] == [dict(direction="OUT", min_depth=1, max_depth=2, has_neighbors=False)]
    del ledger.auth.policy[ledger.auth.user][("c1.graph.read", "c1.graph")]
    response = http_graph.client.post(DESCRIPTION_ROUTE, json={"asset_id": ASSET}, headers=HEADERS)
    assert_http_error(response, 403, "AUTHORIZATION_DENIED")
    ledger.reader.read.assert_not_called()


def test_graph_capabilities_never_return_a_partial_oversize_catalog(http_graph, ledger):
    iri, label, key, _ = ledger.grant.nodes[0]
    ledger.policy.resolve.return_value = replace(
        ledger.grant, nodes=((iri, label, key, "甲" * (64 * 1024)), *ledger.grant.nodes[1:]),
    )
    response = http_graph.client.post(DESCRIPTION_ROUTE, json={"asset_id": ASSET}, headers=HEADERS)
    assert_http_error(response, 429, "GRAPH_LIMIT")
    ledger.reader.read.assert_not_called()


@pytest.mark.parametrize("case", ["no_delegation", "unknown_asset", "app", "expired", "scope_changed", "extra", "unready"])
def test_graph_capabilities_denies_before_disclosing_selectors(http_graph, ledger, case):
    payload, headers = {"asset_id": ASSET}, HEADERS
    status, code = 403, "AUTHORIZATION_DENIED"
    if case == "no_delegation":
        headers = {"Authorization": HEADERS["Authorization"]}
        status = 401
    if case == "unknown_asset":
        payload = {"asset_id": "02" * 16}
    if case == "app":
        del ledger.auth.policy[ledger.auth.app][("c1.graph.read", "c1.graph")]
    if case == "expired":
        ledger.policy.resolve.return_value = replace(ledger.grant, expires=datetime.now(UTC))
    if case == "scope_changed":
        ledger.policy.resolve.side_effect = [ledger.grant, replace(ledger.grant, directions=("OUT",))]
        status, code = 409, "GRAPH_CHANGED"
    if case == "extra":
        payload["start"] = "urn:foreign"
        status, code = 400, "INVALID_REQUEST"
    if case == "unready":
        http_graph.readiness.side_effect = OSError("private readiness details")
        status, code = 503, "GRAPH_UNAVAILABLE"
    assert_http_error(http_graph.client.post(DESCRIPTION_ROUTE, json=payload, headers=headers), status, code)
    ledger.reader.read.assert_not_called()


@pytest.mark.parametrize("mutation", [
    {"cypher": "MATCH (n) RETURN n"}, {"key": {}}, {"nodes": 3}, {"edges": 2},
    {"timeout": 1}, {"response_bytes": 9999}, {"scope": ["*"]}, {"depth": True},
    {"depth": "2"}, {"depth": 9}, {"direction": "BOTH"}, {"start": ""},
    {"asset_id": "*"}, {"predicate": None},
])
def test_graph_http_rejects_extra_fields_and_invalid_types(http_graph, ledger, mutation):
    response = http_graph.client.post(GRAPH_ROUTE, json=BODY | mutation, headers=HEADERS)
    assert_http_error(response, 400, "INVALID_REQUEST")
    http_graph.resolve.assert_not_called()
    ledger.reader.read.assert_not_called()


def test_graph_http_refuses_malformed_duplicate_missing_and_oversize_bodies(http_graph, ledger):
    for payload, status in [('[]', 400), ('{"depth":1,"depth":2}', 400), ('{', 400),
                            (' ' * 32_769, 413)]:
        response = http_graph.client.post(
            GRAPH_ROUTE, content=payload, headers=HEADERS | {"Content-Type": "application/json"},
        )
        assert_http_error(response, status, "INVALID_REQUEST")
    response = http_graph.client.post(GRAPH_ROUTE, json={k: v for k, v in BODY.items() if k != "depth"},
                                      headers=HEADERS)
    assert_http_error(response, 400, "INVALID_REQUEST")
    http_graph.resolve.assert_not_called()
    ledger.reader.read.assert_not_called()


@pytest.mark.parametrize("case", [
    "forged", "missing_delegation", "unready", "asset_denied", "unbound", "predicate", "graph_denied",
])
def test_graph_http_denies_before_reader(http_graph, ledger, case):
    headers, body = HEADERS, BODY.copy()
    if case == "forged":
        headers = {"Authorization": "Bearer forged", "X-User-ID": "fixture", "X-Application-ID": "fixture"}
    if case == "missing_delegation":
        headers = {"Authorization": HEADERS["Authorization"]}
    if case == "unready":
        http_graph.readiness.side_effect = OSError("private readiness details")
    if case == "asset_denied":
        body["asset_id"] = "03" * 16
    if case == "unbound":
        body["asset_id"] = "02" * 16
    if case == "predicate":
        body["predicate"] = "MATCH (n) RETURN n"
    if case == "graph_denied":
        del ledger.auth.policy[ledger.auth.app][("c1.graph.read", "c1.graph")]
    response = http_graph.client.post(GRAPH_ROUTE, json=body, headers=headers)
    assert_http_error(response, 403, "AUTHORIZATION_DENIED")
    ledger.reader.read.assert_not_called()
    if case in ("forged", "missing_delegation", "unready", "asset_denied"):
        http_graph.resolve.assert_not_called()


def test_graph_http_withholds_facts_after_asset_binding_changes(http_graph, ledger):
    http_graph.resolve.side_effect = [http_graph.target, None]
    response = http_graph.client.post(GRAPH_ROUTE, json=BODY, headers=HEADERS)
    assert_http_error(response, 403, "AUTHORIZATION_DENIED")
    ledger.reader.read.assert_called_once()


def test_graph_http_redacts_reader_failure(http_graph, ledger):
    ledger.reader.read.side_effect = RuntimeError("private Neo4j connection details")
    response = http_graph.client.post(GRAPH_ROUTE, json=BODY, headers=HEADERS)
    assert_http_error(response, 503, "GRAPH_UNAVAILABLE")
