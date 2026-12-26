"""Exercise generated C2 queries against isolated RDF graphs, with synthetic mapping versions."""
import json
from dataclasses import replace
from pathlib import Path

import pytest
from pydantic import ValidationError
from rdflib import Graph, Literal, RDF, URIRef, XSD

from backend.tests.unit import test_be10_c2_runtime as be10
from backend.tests.unit.test_be10_c2_runtime import EVIDENCE, runtime
from cognitive_platform.domains.a_assets.a5_model import ClassItem, DataItem, ObjectItem
from cognitive_platform.domains.a_assets.a5_validation import structure_digest
from cognitive_platform.domains.b_cognition.b1_model import Limits, Member, package
from cognitive_platform.domains.c_resources.c2_model import C2Error, digest
from cognitive_platform.domains.c_resources.c2_sets import SetQuery


def iri(name):
    return "urn:example:" + name


@pytest.fixture
def scenario(monkeypatch, request):
    monkeypatch.setattr(be10, "LIMITS", replace(be10.LIMITS, rows=50, response_bytes=65536, scope_iris=100))
    rt = request.getfixturevalue("runtime")

    def load(classes, attributes, relations, *, iri=iri, published=None):
        graph, ttl, items, allowed = Graph(), [], [], {}
        base = rt.obs.derivation
        table = base.relations[0]
        columns = dict(table.columns)
        for kind, keys in classes.items():
            allowed[kind] = tuple(map(iri, keys))
            items.append(ClassItem(item_id=kind, iri=iri(kind), resource_id=table.resource_id,
                                   keys=("id",), template=iri(kind) + "/{id}"))
            ttl.append(f"<{iri(kind)}> a owl:Class .")
            for key in allowed[kind]:
                graph.add((URIRef(key), RDF.type, URIRef(iri(kind))))
        for name, (kind, values) in attributes.items():
            columns[name] = "string"
            items.append(DataItem(item_id=name, iri=iri(name), subject=kind, column=name, datatype="string"))
            ttl.append(f"<{iri(name)}> a owl:DatatypeProperty ; rdfs:domain <{iri(kind)}> ; rdfs:range xsd:string .")
            for key, value in values.items():
                graph.add((URIRef(iri(key)), URIRef(iri(name)), Literal(value, datatype=XSD.string)))
        targets = {}
        for name, (kind, target, edges) in relations.items():
            targets[name] = target
            items.append(ObjectItem(item_id=name, iri=iri(name), subject=kind, object=target,
                                    via=table.resource_id, subject_columns=("id",), object_columns=("parent_id",)))
            ttl.append(f"<{iri(name)}> a owl:ObjectProperty ; rdfs:domain <{iri(kind)}> ; rdfs:range <{iri(target)}> .")
            for left, right in edges:
                graph.add((URIRef(iri(left)), URIRef(iri(name)), URIRef(iri(right))))
        prefixes = ("@prefix owl: <http://www.w3.org/2002/07/owl#> . "
                    "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> . "
                    "@prefix xsd: <http://www.w3.org/2001/XMLSchema#> . ")
        member = Member("model.ttl", (prefixes + " ".join(ttl)).encode())
        if published:
            member = published.member
        files, checksum, _ = package([member], Limits())
        candidate = base.snapshot.candidate
        if published:
            assert checksum == published.anchor.digest
            candidate = candidate.model_copy(update=dict(b1=published.anchor))
        candidate = candidate.model_copy(update=dict(items=tuple(items), b1=candidate.b1.model_copy(
            update=dict(digest=checksum))))
        table = replace(table, columns=tuple(columns.items()))
        structure = structure_digest({table.resource_id: table})
        snap = base.snapshot.model_copy(update=dict(candidate=candidate, structure_digest=structure,
                                                    members=tuple((f.name, f.digest) for f in files)))
        deps = rt.obs.dependencies.model_copy(update=dict(model_digest=checksum, structure_digest=structure,
                                                          mapping_digest=digest(candidate.model_dump(mode="json"))))
        if published:
            key = deps.key.model_copy(update=dict(asset_id=published.asset_id))
            rt.repository.key = key
            monkeypatch.setattr(be10, "KEY", key)
            deps = deps.model_copy(update=dict(key=key, model_domain=published.anchor.domain,
                                              model_id=published.anchor.model, model_version=published.anchor.version,
                                              lifecycle_revision=published.revision))
        data = replace(base, snapshot=snap, relations=(table,), members=tuple(
            (f.name, f.content, f.digest) for f in files))
        rt.obs = replace(rt.obs, derivation=data, dependencies=deps)
        rt.active = rt.activate(rt.prepare())
        rt.graph, rt.allowed, rt.batch, rt.coverage = graph, allowed, "batch-1", "proof-1"
        resolve = rt.scopes.resolve.side_effect

        def grant(evidence, context, request):
            query = request.query
            target = targets.get(query.field_item)
            return replace(resolve(evidence, context, request), subjects=allowed[query.object_item],
                           objects=allowed[target] if target else (), batch_ref=rt.batch, coverage_ref=rt.coverage)

        async def transport(req):
            text = req.content.decode()
            rt.queries.append(text)
            result = json.loads(graph.query(text).serialize(format="json"))
            return be10.response(result["results"]["bindings"], result["head"]["vars"])

        rt.faults[2001] = transport
        rt.scopes.resolve.side_effect = grant
        rt.run = lambda **intent: rt.service.execute_projection(
            EVIDENCE, rt.active.ref, "read", dict(query_version=2, **intent), 10)
        return rt

    return load


def equal(field, value):
    return dict(op="TEST", property=field, operator="eq", value=value)


def both(*conditions):
    return dict(op="AND", conditions=list(conditions))


@pytest.fixture
def factory(scenario):
    rt = scenario({"Factory": "ABCD", "Product": ["X", "Y"], "Qualification": ["Q1", "Q2"]},
                  {"area": ("Factory", dict(A="华东", B="华西", C="华东", D="华东")),
                   "label": ("Factory", dict(A="同名", C="同名")),
                   "code": ("Product", dict(X="P-1", Y="P-2")),
                   "sku": ("Qualification", dict(Q1="P-1", Q2="P-2")),
                   "valid": ("Qualification", dict(Q1="no", Q2="yes"))},
                  {"produces": ("Factory", "Product", ["AX", "AY", "BX", "CX", "AX"]),
                   "holds": ("Factory", "Qualification", [("A", "Q1"), ("A", "Q2")])})
    rt.product = dict(op="EXISTS", path=[iri("produces")], where=equal("code", "P-1"), name="p1")
    rt.intent = dict(object_item=iri("Factory"), where=both(equal(iri("area"), "华东"), rt.product),
                     select=[dict(name="name", property="label")])
    rt.detail = dict(rt.intent, select=[dict(name="product", at=1, property="code")],
                     expand=dict(path=["produces"], mode="MATCHED", match="p1"))
    return rt


def test_public_query_schema_matches_parser():
    path = Path(__file__).resolve().parents[3] / "contracts" / "c2.semantic-query.v2.schema.json"
    assert json.loads(path.read_text(encoding="utf-8")) == SetQuery.model_json_schema()


def test_factory_subjects_count_and_distinct_details(factory):
    f = factory
    first = f.run(**f.intent, limit=1)
    assert first["rows"] == [dict(subject=iri("A"), name="同名")]
    assert first["page"]["total"] == 2 and first["has_more"]
    assert len(first["reads"]) == len(f.queries) == 5
    second = f.run(**f.intent, limit=1, cursor=first["page"]["next_cursor"])
    assert second["rows"] == [dict(subject=iri("C"), name="同名")]
    assert not second["has_more"] and second["page"]["next_cursor"] is None
    assert f.run(**f.intent, operation="COUNT")["rows"] == [{"count": "2"}]
    matched = f.run(**f.detail)
    assert [(r["subject"], r["related_1"]) for r in matched["rows"]] == [(iri("A"), iri("X")), (iri("C"), iri("X"))]
    all_items = dict(f.detail, expand=dict(path=["produces"], mode="ALL"))
    details = f.run(**all_items, descending=True)
    assert [r["product"] for r in details["rows"]] == ["P-1", "P-2", "P-1"]
    assert details["page"]["total"] == 3 and details["page"]["grain"] == "PATH"
    assert all("VALUES ?subject" in q for q in f.queries)


def test_factory_absence_requires_proof(factory):
    f = factory
    negative = dict(f.intent, where=both(equal("area", "华东"),
                                         dict(f.product, op="NOT_EXISTS", name=None)))
    assert [r["subject"] for r in f.run(**negative)["rows"]] == [iri("D")]
    f.coverage = None
    assert f.run(**f.intent)["page"]["coverage"] == "AUTHORIZED_ONLY"
    with pytest.raises(C2Error, match="COVERAGE_REQUIRED"):
        f.run(**negative)


def test_duplicate_edge_transport_and_conflicting_property_are_distinct(factory):
    f = factory
    read = f.faults[2001]

    async def duplicate(req):
        response = await read(req)
        payload = json.loads(await response.aread())
        rows = payload["results"]["bindings"]
        if "<urn:example:produces>" in req.content.decode():
            rows.append(rows[0])
        return be10.response(rows, payload["head"]["vars"])

    f.faults[2001] = duplicate
    assert len(f.run(**f.detail)["rows"]) == 2
    f.graph.add((URIRef(iri("A")), URIRef(iri("area")), Literal("华西", datatype=XSD.string)))
    with pytest.raises(C2Error, match="AMBIGUOUS_CARDINALITY"):
        f.run(**f.intent)


def test_deadline_and_denied_identity_prevent_reads(factory):
    f = factory
    with pytest.raises(C2Error, match="QUERY_TIMEOUT"):
        f.service.execute_projection(EVIDENCE, f.active.ref, "late", dict(query_version=2, **f.intent), 0)
    for principal in (be10.USER, be10.APP):
        f.denied.add(principal)
        with pytest.raises(be10.AuthorizationDenied):
            f.run(**f.intent)
        f.denied.clear()
    assert not f.queries


def test_correlated_and_independent_branches(factory):
    f = factory
    eligible = dict(op="EXISTS", path=["holds"], where=both(equal("sku", "P-1"), equal("valid", "yes")))
    assert not f.run(object_item="Factory", where=eligible)["rows"]
    independent = both(dict(f.product, name=None), dict(f.product, name=None, where=equal("code", "P-2")),
                       dict(eligible, where=equal("valid", "yes")))
    result = f.run(object_item="Factory", where=independent, expand=dict(mode="ALL", path=["produces"]))
    assert [r["related_1"] for r in result["rows"]] == [iri("X"), iri("Y")]
    assert len(result["reads"]) == 5
    union = dict(op="OR", conditions=[equal("area", "华西"), independent])
    assert [r["subject"] for r in f.run(object_item="Factory", where=union)["rows"]] == [iri("A"), iri("B")]


def test_missing_is_not_absence(factory):
    f = factory
    f.graph.remove((URIRef(iri("Y")), URIRef(iri("code")), None))
    with pytest.raises(C2Error, match="COVERAGE_REQUIRED"):
        f.run(object_item="Factory", where=dict(f.product, op="NOT_EXISTS", name=None))


@pytest.fixture
def repairs(scenario):
    rt = scenario({"Park": ["North", "West", "South"], "Building": ["H1", "H2", "H3", "H4"],
                   "Ticket": ["T1", "T2", "T3", "T4"]},
                  {"state": ("Ticket", dict(T1="OPEN", T2="CLOSED", T3="OPEN", T4="CLOSED")),
                   "floor": ("Building", dict(H1="1", H2="2", H3="3", H4="4"))},
                  {"houses": ("Park", "Building", [("North", "H1"), ("North", "H2"),
                                                   ("West", "H3"), ("South", "H4")]),
                   "requests": ("Building", "Ticket", [("H1", "T1"), ("H1", "T2"), ("H2", "T1"),
                                                        ("H2", "T3"), ("H3", "T3"), ("H4", "T4")])})
    path = [iri("houses"), iri("requests")]
    rt.intent = dict(object_item=iri("Park"), where=dict(op="EXISTS", name="open", path=path,
                                                        where=equal(iri("state"), "OPEN")))
    rt.detail = dict(rt.intent, expand=dict(mode="MATCHED", path=path, match="open"),
                     select=[dict(name="level", at=1, property="floor"), dict(name="status", at=2, property="state")])
    return rt


def test_park_building_ticket_expansion_and_nested_existence(repairs):
    r = repairs
    assert [x["subject"] for x in r.run(**r.intent)["rows"]] == [iri("North"), iri("West")]
    assert r.run(**r.intent, operation="COUNT")["rows"] == [dict(count="2")]
    nested = dict(op="EXISTS", path=["houses"], where=both(equal("floor", "1"), dict(
        op="EXISTS", path=["requests"], where=equal("state", "OPEN"))))
    assert r.run(object_item="Park", where=nested)["rows"] == [dict(subject=iri("North"))]
    assert r.run(object_item="Park", where=dict(r.intent["where"], name=None, op="NOT_EXISTS"))["rows"] == [
        dict(subject=iri("South"))]
    cursor, rows = None, []
    for _ in range(4):
        page = r.run(**r.detail, limit=1, cursor=cursor)
        assert len(page["reads"]) == 5 and page["page"]["total"] == 4
        rows.extend(page["rows"])
        cursor = page["page"]["next_cursor"]
    assert not cursor and rows == r.run(**r.detail)["rows"]
    assert [(x["level"], x["related_2"]) for x in rows] == [
        ("1", iri("T1")), ("2", iri("T1")), ("2", iri("T3")), ("3", iri("T3"))]
    assert all(x["status"] == "OPEN" for x in rows)


def test_cross_principal_cursor_and_unverified_batches(repairs):
    r = repairs
    first = r.run(**r.intent, limit=1)
    old = r.identity.authenticate.side_effect
    r.identity.authenticate.side_effect = lambda evidence: replace(old(evidence), source="other-tenant")
    with pytest.raises(C2Error, match="CURSOR_STALE"):
        r.run(**r.intent, limit=1, cursor=first["page"]["next_cursor"])
    r.identity.authenticate.side_effect = old
    original = r.scopes.resolve.side_effect
    r.scopes.resolve.side_effect = lambda *args: (replace(original(*args), batch_ref="later")
                                                   if args[-1].query.field_item == "state" else original(*args))
    with pytest.raises(C2Error, match="COVERAGE_REQUIRED"):
        r.run(**r.intent)
    r.scopes.resolve.side_effect = original
    r.batch = r.coverage = None
    visible = r.run(**r.intent)
    assert visible["page"]["coverage"] == "AUTHORIZED_ONLY" and visible["page"]["batch_digest"] is None
    with pytest.raises(C2Error, match="COVERAGE_REQUIRED"):
        r.run(object_item="Park", where=dict(r.intent["where"], name=None, op="NOT_EXISTS"))


def test_denied_field_is_not_null(factory):
    f = factory
    f.allowed["Product"] = (iri("X"),)
    resolve = f.scopes.resolve.side_effect

    def grant(*args):
        scope = resolve(*args)
        if scope.request.query.field_item == "produces":
            return replace(scope, objects=(iri("X"), iri("Y")))
        return scope

    f.scopes.resolve.side_effect = grant
    with pytest.raises(C2Error, match="QUERY_DENIED"):
        f.run(**f.intent)
    f.scopes.resolve.side_effect = lambda *a: None if a[-1].query.field_item == "label" else resolve(*a)
    f.queries.clear()
    with pytest.raises(C2Error, match="QUERY_DENIED"):
        f.run(**f.intent)
    assert not f.queries


def test_cursor_bound_to_visible_values_grants_criteria_and_batch(factory):
    f = factory
    first = f.run(**f.intent, limit=1)
    page = dict(f.intent, limit=1, cursor=first["page"]["next_cursor"])
    for change in (dict(descending=True), dict(limit=2), dict(where=equal("area", "华西")),
                   dict(cursor="1." + "0" * 64)):
        with pytest.raises(C2Error, match="CURSOR_STALE"):
            f.run(**{**page, **change})
    f.batch = "batch-2"
    with pytest.raises(C2Error, match="CURSOR_STALE"):
        f.run(**page)
    f.batch = "batch-1"
    f.allowed["Factory"] += (iri("E"),)
    with pytest.raises(C2Error, match="CURSOR_STALE"):
        f.run(**page)
    f.allowed["Factory"] = f.allowed["Factory"][:-1]
    f.graph.set((URIRef(iri("C")), URIRef(iri("label")), Literal("更新", datatype=XSD.string)))
    with pytest.raises(C2Error, match="CURSOR_STALE"):
        f.run(**page)


def test_invalid_plans_rejected_before_read(factory):
    f = factory
    for change in (dict(object_item="Product"), dict(where=equal("area", 5)),
                   dict(where=dict(f.product, path=["produces"] * 5)),
                   dict(where=dict(f.product, path=["produces", "holds"])),
                   dict(select=[dict(name="subject", property="label")]),
                   dict(expand=dict(mode="MATCHED", path=["holds"], match="p1")),
                   dict(expand=dict(mode="MATCHED", path=["produces"])),
                   dict(query_version=3), dict(offset=1), dict(coverage_ref="claimed"),
                   dict(where=dict(op="SQL", text="ignored"))):
        with pytest.raises((C2Error, ValidationError)):
            f.service.execute_projection(EVIDENCE, f.active.ref, "reject",
                                         dict(query_version=2, **f.intent) | change, 10)
    assert not f.queries


def test_partial_edge_batch_or_expired_grant_stops_entire_query(factory):
    f = factory
    original = f.scopes.resolve.side_effect

    def changed(*args):
        scope = original(*args)
        return replace(scope, coverage_ref=None) if len(f.queries) >= 3 else scope

    f.scopes.resolve.side_effect = changed
    with pytest.raises(C2Error, match="QUERY_DENIED"):
        f.run(**f.intent)
    f.scopes.resolve.side_effect = original
    for i in range(12):
        p = iri("Z" + str(i))
        f.allowed["Product"] += (p,)
        f.graph.add((URIRef(p), RDF.type, URIRef(iri("Product"))))
        for factory_key in f.allowed["Factory"]:
            f.graph.add((URIRef(factory_key), URIRef(iri("produces")), URIRef(p)))
    with pytest.raises(C2Error, match="PAGE_LIMIT"):
        f.run(**f.intent, operation="COUNT")
    with pytest.raises(C2Error, match="PAGE_LIMIT"):
        f.run(object_item="Factory", where=dict(f.product, op="NOT_EXISTS", name=None))
