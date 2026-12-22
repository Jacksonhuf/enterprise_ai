from pathlib import Path

import pytest
from rdflib import Graph, OWL, RDF, RDFS, URIRef, XSD

from cognitive_platform.domains.a_assets.a5_model import Anchor, Resource
from scripts.poc.abc_val.inbound_purchase_mapping import candidate, inbound_number_candidate
from scripts.poc.abc_val.inbound_model_package import inbound_model_graph


def resource(name):
    return Resource(resource_id=name, revision=1, source_id="demo", source_revision=1)


def test_candidate_uses_reviewed_b1_terms_with_matching_types():
    anchor = Anchor(domain="abc-val", model="supply-chain", version="1.2.0", digest="a" * 64)
    mapped = candidate(anchor, resource("inbound-view"), resource("purchase-table"))
    ontology = Path(__file__).resolve().parents[3] / (
        "scripts/initialization/supply_chain/package/ontology/B1_supply_chain_ontology_v1.2.0.ttl"
    )
    graph = Graph().parse(ontology, format="turtle")
    by_id = {i.item_id: i for i in mapped.items}
    for item in mapped.items:
        term = URIRef(item.iri)
        if item.kind == "CLASS":
            assert (term, RDF.type, OWL.Class) in graph
            continue
        assert (term, RDFS.domain, URIRef(by_id[item.subject].iri)) in graph
        if item.kind == "DATA_PROPERTY":
            assert (term, RDFS.range, XSD[item.datatype]) in graph
        else:
            assert (term, RDFS.range, URIRef(by_id[item.object].iri)) in graph
            assert item.via == "inbound-view" and item.object_columns == ("source_id",)
    with pytest.raises(ValueError, match="distinct"):
        candidate(anchor, resource("same"), resource("same"))


def test_narrow_candidate_uses_v11_scalar_semantics():
    anchor = Anchor(domain="abc-val", model="supply-chain", version="1.1.1", digest="a" * 64)
    mapped = inbound_number_candidate(anchor, resource("inbound-view"))
    path = Path(__file__).resolve().parents[2] / "resources/ontology/B1_supply_chain_ontology_v1.1.ttl"
    graph = Graph().parse(path, format="turtle")
    root, *fields = mapped.items
    assert (URIRef(root.iri), RDF.type, OWL.Class) in graph
    for field in fields:
        assert field.kind == "DATA_PROPERTY"
        assert (URIRef(field.iri), RDFS.domain, URIRef(root.iri)) in graph
        assert (URIRef(field.iri), RDFS.range, XSD[field.datatype]) in graph
    assert {f.item_id for f in fields} == {"inbound.po_id", "inbound.expected_arrival", "inbound.quantity"}

    proposed = inbound_model_graph(graph)
    assert set(proposed.subjects()) == {URIRef(item.iri) for item in mapped.items}
    assert all(triple in graph for triple in proposed)
    graph.remove((URIRef(fields[0].iri), RDFS.range, None))
    with pytest.raises(ValueError, match="reviewed inbound contract"):
        inbound_model_graph(graph)
