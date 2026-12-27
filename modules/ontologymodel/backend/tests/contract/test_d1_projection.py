"""Projection checks exercise C2 grants, generated SPARQL and the existing Ontop adapter."""

from dataclasses import replace

import pytest
from pydantic import ValidationError

from backend.tests.unit.test_be10_c2_runtime import EVIDENCE, S1, S2, S3, row, runtime
from cognitive_platform.domains.c_resources.c2_model import C2Error


@pytest.fixture
def project(runtime, monkeypatch):
    active = runtime.activate(runtime.prepare())
    original = runtime.service.execute_semantic_query
    runtime.by_field = {None: (row(S1), row(S2)), "flag": (row(S1, "true"), row(S2, "false")),
                        "related": (row(S1, S2, edge=True),)}

    def execute(evidence, request):
        field = request.query.field_item
        runtime.rows = runtime.by_field[field]
        runtime.columns = ("subject", "value") if field else ("subject",)
        return original(evidence, request)

    monkeypatch.setattr(runtime.service, "execute_semantic_query", execute)
    columns = [dict(name="flag", path=["urn:test:flag"]), dict(name="linked", path=["related", "flag"])]

    def run(**changes):
        intent = dict(object_item="urn:test:Order", select=columns)
        intent.update(changes)
        return runtime.service.execute_projection(EVIDENCE, active.ref, "semantic", intent, 10)

    return run


def test_filters_and_projection_before_paging(project, runtime):
    result = project(filters=[dict(property="linked", operator="eq", value=False)])
    assert result["rows"] == [dict(subject=S1, flag="true", linked="false")]
    assert len(result["reads"]) == 3 and all(x["query_digest"] for x in result["reads"])
    assert project(limit=1)["has_more"]
    assert project(limit=1, offset=1)["rows"] == [dict(subject=S2, flag="false", linked=None)]
    assert project(operation="COUNT", filters=[dict(property="flag", operator="in", value=[True])])["rows"] == [
        {"count": "1"}]
    assert all("VALUES ?subject" in q for q in runtime.queries)


def test_path_scope_and_completeness(project, runtime):
    with pytest.raises(C2Error, match="QUERY_TERM_UNSUPPORTED"):
        project(select=[dict(name="unknown", path=["secret"])])
    with pytest.raises(ValidationError):
        project(sql="ignored")
    with pytest.raises(C2Error, match="QUERY_SHAPE_UNSUPPORTED"):
        project(filters=[dict(property="flag", operator="eq", value=1)])
    runtime.by_field["flag"] = (row(S1, "true"), row(S1, "false"))
    with pytest.raises(C2Error, match="AMBIGUOUS_CARDINALITY"):
        project()
    runtime.by_field[None] = (row(S1), row(S2), row(S3))
    with pytest.raises(C2Error, match="PAGE_LIMIT"):
        project(operation="COUNT")


def test_withdrawn_scope_before_delivery(project, runtime):
    resolve = runtime.scopes.resolve.side_effect

    def changed(*args):
        grant = resolve(*args)
        return replace(grant, subjects=(S1,)) if len(runtime.queries) >= 3 else grant

    runtime.scopes.resolve.side_effect = changed
    with pytest.raises(C2Error, match="QUERY_DENIED"):
        project()


def test_room_projection_uses_semantic_iris_not_order_names():
    from types import SimpleNamespace
    from cognitive_platform.domains.c_resources.c2_model import Limits, QueryTerm, TermValue
    from cognitive_platform.domains.c_resources.c2_projection import Projection, project

    config = SimpleNamespace(terms=[
        QueryTerm(item="venue", iri="urn:facilities:Room", subject="venue", predicate_kind="CLASS"),
        QueryTerm(item="size", iri="urn:facilities:Seats", subject="venue", predicate_kind="DATA_PROPERTY"),
        QueryTerm(item="label", iri="urn:facilities:Name", subject="venue", predicate_kind="DATA_PROPERTY")])
    intent = Projection(object_item="urn:facilities:Room", select=[
        dict(name="name", path=["urn:facilities:Name"]), dict(name="seats", path=["urn:facilities:Seats"])],
        filters=[dict(property="seats", operator="ge", value=10)])
    keys = ("urn:room:A", "urn:room:B")

    def read(query, index):
        assert query.object_item == "venue"
        rows = {k: {"subject": TermValue(type="uri", value=k)} for k in keys}
        if query.field_item:
            size = query.field_item == "size"
            for k, v in zip(keys, ("9", "12") if size else ("甲", "乙")):
                rows[k]["value"] = TermValue(type="literal", value=v,
                    datatype="http://www.w3.org/2001/XMLSchema#integer" if size else None)
        values = list(rows.values())
        return SimpleNamespace(rows=values[::-1] if index == 1 else values, has_more=False,
                               call_id=str(index), scope_ref="granted", submitted_sparql_digest="1"*64), set(keys)

    result = project(config, intent, Limits(5, 100, 4096, 10, 100), read, 5)
    assert result["rows"] == [dict(subject=keys[1], name="乙", seats="12")]
