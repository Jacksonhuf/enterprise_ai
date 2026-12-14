"""SC-06/08 — isolated non-manufacturing graph with delegated principals."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from cognitive_platform.domains.c_resources import c1_graph_access as graph
from cognitive_platform.domains.c_resources.c1_model import C1Error
from cognitive_platform.shared.errors import AuthorizationDenied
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
