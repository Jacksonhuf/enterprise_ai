from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import httpx
import pytest

from cognitive_platform.domains.c_resources.c2_model import C2Error, ConfigRef, Query, QueryRequest, QueryTerm, Scope
from scripts.seeds.c2_minimum import SeedError, probe_ontop_scope


@pytest.mark.parametrize("target", ["urn:fixture:component/1", "urn:fixture:component/2"])
def test_probe_checks_both_ends_of_relationship(target):
    root, allowed = "urn:fixture:order/1", "urn:fixture:component/1"
    request = QueryRequest(
        config=ConfigRef.model_validate({"key": {"asset_id": "a" * 32, "mapping_id": "fixture"},
                                         "revision": 1, "digest": "b" * 64}),
        call_id="fixture-probe",
        query=Query(object_item="order", field_item="component", subject=root),
    )
    scope = Scope(request, None, "fixture-scope", datetime.now(UTC) + timedelta(minutes=1), (root,), (allowed,))
    configuration = SimpleNamespace(terms=(
        QueryTerm(item="order", iri="urn:fixture:Order", subject="order", predicate_kind="CLASS"),
        QueryTerm(item="component", iri="urn:fixture:component", subject="order",
                  predicate_kind="OBJECT_PROPERTY", target="component-type"),
        QueryTerm(item="component-type", iri="urn:fixture:Component", subject="component-type", predicate_kind="CLASS"),
    ))

    def reply(req):
        body = req.content.decode()
        assert f"VALUES ?subject {{ <{root}> }}" in body
        assert f"VALUES ?value {{ <{allowed}> }}" in body
        return httpx.Response(200, json={
            "head": {"vars": ["subject", "value"]},
            "results": {"bindings": [{"subject": {"type": "uri", "value": root},
                                      "value": {"type": "uri", "value": target}}]},
        })

    transport = httpx.MockTransport(reply)
    with pytest.raises(SeedError, match="ONTOP_SCOPE_PROBE_REQUIRES_LOOPBACK"):
        probe_ontop_scope(configuration, scope, "http://192.0.2.1/sparql", transport=transport)
    url = "http://127.0.0.1:18731/sparql"
    if target == allowed:
        assert probe_ontop_scope(configuration, scope, url, transport=transport)[0]["value"].value == allowed
    else:
        with pytest.raises(C2Error, match="SCOPE_RESULT_MISMATCH"):
            probe_ontop_scope(configuration, scope, url, transport=transport)
