"""P2-2: model tree, one-hop graph and detail through the mounted ABC provider."""

from base64 import b64encode
from pathlib import Path

from rdflib import Graph, OWL, RDF, RDFS

from backend.tests.contract.test_authoring_rest import payload
from backend.tests.contract.test_p1_draft_mysql import storage
from backend.tests.contract.test_p2_b1_workbench import api, call


PREFIX = """@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix ex: <urn:test:> .
"""
SC = "urn:enterprise-cognitive-platform:supply-chain#"
SUPPLY = (Path(__file__).resolve().parents[3] / "scripts/initialization/supply_chain/package/ontology"
          / "B1_supply_chain_ontology_v1.2.0.ttl")


def load_package(api, ttl, domain="orders", version="1", peers=()):
    key = dict(domain=domain, model=domain + "-model", version=version)
    targets = [{field: item[field] for field in key} for item in peers]
    data = dict(payload(ttl.encode()), **key, name=domain, targets=targets)
    return dict(key, digest=call(api, "import", data)["digest"])


def test_supply_chain_tree_graph_and_property_stay_in_sync(api):
    raw = SUPPLY.read_bytes()
    key = dict(domain="supply", model="supply-chain", version="1.2.0")
    data = dict(key, name="供应链业务语义模型", members=[
        dict(name="B1_supply_chain_ontology_v1.2.0.ttl", content_base64=b64encode(raw).decode())
    ])
    key["digest"] = call(api, "import", data)["digest"]
    selection = dict(key, center_iri=SC + "ProductionOrder")
    view = call(api, "browse", selection)
    assert view["package"] == key and view["detail"]["name"] == "生产工单"
    assert view["graph"]["center"]["iri"] == view["detail"]["iri"] == view["tree"]["center_iri"]
    assert any(c["iri"] == selection["center_iri"] for c in view["tree"]["classes"]["items"])
    children = {p["iri"]: p for p in view["tree"]["properties"]["items"]}
    assert children[SC + "planned_quantity"]["kind"] == "DATATYPE_PROPERTY"
    assert children[SC + "production_order_item_ref"]["kind"] == "OBJECT_PROPERTY"
    prop = call(api, "browse", dict(selection, property_iri=SC + "planned_quantity"))
    assert prop["graph"] == view["graph"]
    assert prop["detail"]["name"] == "计划数量"
    assert prop["detail"]["domains"] == [SC + "ProductionOrder"]
    assert prop["detail"]["endpoint_names"] == {SC + "ProductionOrder": "生产工单"}
    assert prop["detail"]["ranges"] == ["http://www.w3.org/2001/XMLSchema#decimal"]
    links = view["detail"]["relations"]["items"]
    edge = next(e for e in links if e["relation"]["iri"] == SC + "production_order_item_ref")
    assert edge["direction"] == "OUTGOING" and edge["node"]["name"] == "成品物料"
    destination = call(api, "browse", edge["open"])
    assert destination["detail"]["iri"] == SC + "FinishedItem"
    assert SC + "Item" in destination["detail"]["superclasses"]
    inherited = next(p for p in destination["tree"]["properties"]["items"] if p["iri"] == SC + "has_bom_header")
    assert inherited["inherited"] and inherited["declared_on"] == [SC + "Item"]
    assert not api.scene.store.assets and not api.scene.store.events
    assert "ProductionOrder" not in str(api.events)


def test_tree_selection_search_and_constraints(api):
    key = load_package(api, PREFIX + """
        ex:Record a owl:Class ; rdfs:label "Record"@en, "记录"@zh .
        ex:Order a owl:Class ; rdfs:label "Order"@en, "订单"@zh ; rdfs:comment "订单说明"@zh ;
            rdfs:subClassOf ex:Record, [ a owl:Restriction ; owl:onProperty ex:code ; owl:maxCardinality 1 ] .
        ex:Child a owl:Class ; rdfs:subClassOf ex:Order .
        ex:code a owl:DatatypeProperty ; rdfs:domain ex:Record ; rdfs:label "代码"@zh .
        ex:amount a owl:DatatypeProperty ; rdfs:domain ex:Order .
        ex:childOnly a owl:DatatypeProperty ; rdfs:domain ex:Child .
    """)
    for query in ("订单", "ORDER", "urn:test:order"):
        view = call(api, "browse", dict(key, query=query))
        assert view["detail"]["name"] == "订单" and view["detail"]["description"] == "订单说明"
        assert view["tree"]["classes"]["total"] == 1
        assert view["tree"]["parents"] == [{"iri": "urn:test:Record", "name": "记录"}]
        assert view["graph"]["items"] == []
    selection = dict(key, center_iri="urn:test:Order", property_iri="urn:test:code")
    assert call(api, "browse", dict(key, query="代码"))["tree"]["center_iri"] == "urn:test:Record"
    detail = call(api, "browse", selection)["detail"]
    assert detail["ranges"] == [] and detail["domains"] == ["urn:test:Record"]
    assert detail["restrictions"][0][2].endswith("#maxCardinality")
    assert call(api, "browse", dict(key, query="none"))["detail"] is None
    call(api, "browse", dict(selection, property_iri="urn:test:childOnly"), status=404)
    call(api, "browse", dict(selection, center_iri="urn:test:Child"), status=404)
    call(api, "browse", dict(key, center_iri="urn:test:code"), status=404)


def test_large_graph_is_centered_paged_and_directional(api):
    ttl = PREFIX + "ex:Z a owl:Class .\n"
    for n in range(70):
        ttl += f"ex:C{n:02d} a owl:Class .\n"
        ttl += f"ex:p{n:02d} a owl:DatatypeProperty ; rdfs:domain ex:Z .\n"
        if n < 23:
            ttl += f"ex:r{n:02d} a owl:ObjectProperty ; rdfs:domain ex:C{n:02d} ; rdfs:range ex:Z .\n"
    ttl += "ex:self a owl:ObjectProperty ; rdfs:domain ex:Z ; rdfs:range ex:Z ."
    key = load_package(api, ttl)
    data = dict(key, center_iri="urn:test:Z", property_iri="urn:test:p60")
    views = [call(api, "browse", dict(data, graph_page=i)) for i in range(6)]
    for view in views:
        assert view["tree"]["classes"]["page"] == 1
        assert view["tree"]["properties"]["page"] == 1
        assert view["graph"]["center"]["iri"] == data["center_iri"]
        assert view["graph"]["total"] == 24 and len(view["graph"]["items"]) == 4
        assert view["detail"]["iri"] == data["property_iri"]
    edges = [e for view in views for e in view["graph"]["items"]]
    assert len({edge["relation"]["iri"] for edge in edges}) == 24
    assert [edge["direction"] for edge in edges] == ["INCOMING"] * 23 + ["SELF"]
    assert edges == views[0]["detail"]["relations"]["items"] + views[-1]["detail"]["relations"]["items"]
    assert call(api, "browse", edges[0]["open"])["graph"]["items"][0]["direction"] == "OUTGOING"
    call(api, "browse", dict(data, graph_page=6), status=400)


def test_cross_domain_pinned_navigation_back_and_revocation(api):
    target = load_package(api, PREFIX + 'ex:S a owl:Class ; rdfs:label "Supplier V1" .', "vendors")
    other = load_package(api, PREFIX + 'ex:S a owl:Class ; rdfs:label "Supplier V2" .', "vendors", "2")
    source = load_package(api, PREFIX + """
        ex:O a owl:Class ; rdfs:label "Order" .
        ex:suppliedBy a owl:ObjectProperty ; rdfs:domain ex:O ; rdfs:range ex:S ; rdfs:label "Supplied by" .
    """, peers=[target])
    for peers in ([], [other]):
        view = call(api, "browse", dict(source, peers=peers))
        link = view["graph"]["items"][0]
        assert link["status"] == "UNRESOLVED" and link["open"] is None
        assert "Supplier" not in str(view) and "vendors" not in str(view)
    forward = call(api, "browse", dict(source, peers=[target]))
    edge = forward["graph"]["items"][0]
    assert edge["status"] == "RESOLVED" and edge["node"]["name"] == "Supplier V1"
    reverse = call(api, "browse", edge["open"])
    assert reverse["package"] == target
    back = reverse["graph"]["items"][0]
    assert back["direction"] == "INCOMING" and back["relation"]["package"] == source
    assert back["relation"]["name"] == "Supplied by"
    assert call(api, "browse", back["open"])["detail"]["name"] == "Order"
    call(api, "browse", dict(source, peers=[dict(target, digest="f"*64)]), status=409)
    policy = api.scene.providers["policy_provider"]
    grant = policy.grant.side_effect
    policy.grant.side_effect = lambda person, req: (
        None if any("vendors" in scope for scope in req.scope) else grant(person, req))
    denied = call(api, "browse", edge["open"], status=403)
    assert "Supplier" not in str(denied) and "vendors" not in str(denied)
    assert call(api, "browse", source)["graph"]["items"][0]["open"] is None


def test_ambiguous_bindings_and_external_placeholders_are_not_navigable(api):
    targets = [load_package(api, PREFIX + "ex:S a owl:Class .", domain) for domain in ("vendors", "other")]
    source = load_package(api, PREFIX + """
        ex:O a owl:Class .
        ex:S a owl:Class ; <urn:enterprise-cognitive-platform:supply-chain#modelingStatus> "OPEN_EXTERNAL_ENTITY" .
        ex:r a owl:ObjectProperty ; rdfs:domain ex:O ; rdfs:range ex:S .
    """, peers=targets)
    view = call(api, "browse", dict(source, peers=targets))
    assert view["tree"]["classes"]["total"] == 1
    assert view["graph"]["items"][0]["status"] == "AMBIGUOUS"
    assert view["graph"]["items"][0]["open"] is None
    restricted = call(api, "browse", dict(source, peers=targets[:1]))
    assert restricted["graph"]["items"][0]["status"] == "UNRESOLVED"
    call(api, "browse", dict(source, center_iri="urn:test:S"), status=404)


def test_exact_version_access_and_input_validation(api):
    first = load_package(api, PREFIX + 'ex:O a owl:Class ; rdfs:label "Original" .')
    second = load_package(api, PREFIX + 'ex:O a owl:Class ; rdfs:label "Changed" .', version="2")
    assert call(api, "browse", first)["detail"]["name"] == "Original"
    assert call(api, "browse", second)["detail"]["name"] == "Changed"
    call(api, "browse", dict(first, digest=second["digest"]), status=409)
    call(api, "browse", dict(first, version="unknown"), status=404)
    call(api, "browse", first, user="bob", status=403)
    call(api, "browse", first, user="expired", status=401)
    for bad in (dict(graph_page=-1), dict(class_page=True), dict(center_iri="name"), dict(property_iri="urn:test:p"),
                dict(domain=".."), dict(tenant="other"), dict(peers=[first]), dict(digest=None)):
        call(api, "browse", first | bad, status=400)


def test_all_supply_chain_centers_match_ttl_declarations(api):
    raw = SUPPLY.read_bytes()
    rdf = Graph().parse(data=raw, format="turtle")
    key = load_package(api, raw.decode(), "supply", "1.2.0")
    classes = set(rdf.subjects(RDF.type, OWL.Class))
    relations = set(rdf.subjects(RDF.type, OWL.ObjectProperty))
    properties = relations | set(rdf.subjects(RDF.type, OWL.DatatypeProperty))
    edges = [(s, p, t) for p in relations for s in rdf.objects(p, RDFS.domain)
             for t in rdf.objects(p, RDFS.range) if s in classes]
    assert len(classes) == 40
    for center in sorted(classes):
        data = dict(key, center_iri=str(center))
        view = call(api, "browse", data)
        assert view["detail"]["iri"] == str(center)
        group = view["tree"]["properties"]
        owners = {center} | set(rdf.objects(center, RDFS.subClassOf)) & classes
        expected = {str(p) for p in properties if owners.intersection(rdf.objects(p, RDFS.domain))}
        assert group["total"] == len(expected)
        assert {p["iri"] for p in group["items"]} == expected
        expected_edges = set()
        for source, prop, target in edges:
            if center == source:
                direction = "SELF" if source == target else "OUTGOING"
                expected_edges.add((direction, str(prop), str(target), target in classes))
            elif center == target:
                expected_edges.add(("INCOMING", str(prop), str(source), True))
        graph = view["graph"]
        assert graph["total"] == len(expected_edges)
        rows = list(graph["items"])
        for page in range(1, (graph["total"] + 3) // 4):
            rows.extend(call(api, "browse", dict(data, graph_page=page))["graph"]["items"])
        actual = {(e["direction"], e["relation"]["iri"], e["node"]["iri"], e["open"] is not None)
                  for e in rows}
        assert actual == expected_edges
    restricted = call(api, "browse", dict(key, center_iri=SC + "Supplier", property_iri=SC + "active_pos"))
    assert restricted["detail"]["modeling_status"] == ["OPEN_EXTERNAL_ENTITY"]


def test_multiple_declared_ranges_preserve_all_endpoints(api):
    key = load_package(api, PREFIX + """
        ex:A a owl:Class .
        ex:B a owl:Class ; rdfs:label "B" .
        ex:C a owl:Class ; rdfs:label "C" .
        ex:r a owl:ObjectProperty ; rdfs:domain ex:A ; rdfs:range ex:B, ex:C .
    """)
    data = dict(key, center_iri="urn:test:A", property_iri="urn:test:r")
    result = call(api, "browse", data)
    assert result["detail"]["ranges"] == ["urn:test:B", "urn:test:C"]
    assert {row["node"]["name"] for row in result["graph"]["items"]} == {"B", "C"}
    assert all(row["relation"]["multiple_endpoints"] for row in result["graph"]["items"])


def test_multifile_library_model_rdfs_classes_and_generic_properties(api):
    # A different sector, slash IRIs, a schema split across two members, no Chinese labels.
    prefix = b"""@prefix lib: <https://library.example/vocab/> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
@prefix owl: <http://www.w3.org/2002/07/owl#> .
"""
    parts = {
        "classes.ttl": b'lib:Book a rdfs:Class ; rdfs:label "Book"@en . lib:Author a rdfs:Class .',
        "fields.ttl": b"""
lib:wrote a owl:ObjectProperty ; rdfs:domain lib:Author ; rdfs:range lib:Book .
lib:catalogNumber a rdf:Property ; rdfs:domain lib:Book ; rdfs:label "Catalogue number"@en .
lib:title a owl:DatatypeProperty, rdf:Property ; rdfs:domain lib:Book .
lib:identifier a rdf:Property ; rdfs:range <http://www.w3.org/2001/XMLSchema#string> .
""",
    }
    key = dict(domain="library", model="library-schema", version="2026.04")
    data = dict(key, name="Library", members=[dict(name=name, content_base64=b64encode(prefix + body).decode())
                                             for name, body in parts.items()])
    key["digest"] = call(api, "import", data)["digest"]
    base = "https://library.example/vocab/"
    result = call(api, "browse", dict(key, center_iri=base + "Book"))
    assert result["detail"]["name"] == "Book"
    assert {p["iri"]: p["kind"] for p in result["tree"]["properties"]["items"]} == {
        base + "title": "DATATYPE_PROPERTY", base + "catalogNumber": "PROPERTY"}
    assert result["tree"]["unassigned"]["items"][0]["iri"] == base + "identifier"
    assert result["tree"]["unassigned"]["items"][0]["domains"] == []
    selected = call(api, "browse", dict(key, center_iri=base + "Book", property_iri=base + "catalogNumber"))
    assert selected["detail"]["kind"] == "PROPERTY" and selected["detail"]["ranges"] == []
    assert selected["detail"]["name"] == "Catalogue number"
    edge = result["graph"]["items"][0]
    assert edge["direction"] == "INCOMING"
    author = call(api, "browse", edge["open"])
    assert author["detail"]["iri"] == author["detail"]["name"] == base + "Author"
    assert author["detail"]["description"] == ""
    assert author["graph"]["items"][0]["direction"] == "OUTGOING"
    assert SC not in str(author)


def test_model_without_named_classes_returns_ungrouped_declarations(api):
    key = load_package(api, PREFIX + "ex:note a owl:DatatypeProperty .", "archive")
    view = call(api, "browse", key)
    assert view["graph"] is None and view["detail"] is None
    assert view["tree"]["classes"]["total"] == 0
    assert view["tree"]["unassigned"]["items"][0]["iri"] == "urn:test:note"


def test_pure_rdfs_model_uses_declared_class_endpoints_and_keeps_exact_iris(api):
    key = load_package(api, """
        @prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
        @prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
        @prefix a: <https://clinic.example/appointments#> .
        @prefix b: <https://clinic.example/departments#> .
        a:Entry a rdfs:Class ; rdfs:label "Record"@en .
        b:Entry a rdfs:Class ; rdfs:label "Record"@en .
        a:at a rdf:Property ; rdfs:domain a:Entry ; rdfs:range b:Entry .
        a:date a rdf:Property ; rdfs:domain a:Entry ; rdfs:range <http://www.w3.org/2001/XMLSchema#date> .
    """, "clinic")
    view = call(api, "browse", dict(key, query="Record"))
    assert view["tree"]["classes"]["total"] == 2
    assert view["graph"]["total"] == 1
    edge = view["graph"]["items"][0]
    assert edge["relation"]["kind"] == "PROPERTY"
    assert edge["direction"] == "OUTGOING"
    destination = call(api, "browse", edge["open"])
    assert destination["detail"]["iri"] == "https://clinic.example/departments#Entry"
    assert destination["graph"]["items"][0]["direction"] == "INCOMING"
