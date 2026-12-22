from pathlib import Path

from rdflib import Graph, OWL, RDF, RDFS, URIRef, XSD

from cognitive_platform.domains.a_assets.a5_model import Anchor, Resource
from scripts.poc.abc_val.supplier_performance_mapping import candidate


def test_stored_supplier_performance_preserves_ontology_domain():
    source = Resource(resource_id="supplier-registry", source_id="demo", revision=1, source_revision=1)
    result = candidate(Anchor(domain="abc-val", model="supply-chain", version="1.1.0", digest="a" * 64), source)
    path = Path(__file__).resolve().parents[2] / "resources/ontology/B1_supply_chain_ontology_v1.1.ttl"
    graph = Graph().parse(path, format="turtle")
    by_id = {item.item_id: item for item in result.items}
    for item in result.items:
        term = URIRef(item.iri)
        if item.kind == "CLASS":
            assert (term, RDF.type, OWL.Class) in graph
        else:
            assert (term, RDFS.domain, URIRef(by_id[item.subject].iri)) in graph
            if item.kind == "DATA_PROPERTY":
                assert (term, RDFS.range, XSD[item.datatype]) in graph
            else:
                assert (term, RDFS.range, URIRef(by_id[item.object].iri)) in graph
    assert by_id["supplier"].keys == by_id["supplier-delivery-kpi"].keys == ("supplier_id",)
    assert by_id["supplier"].template != by_id["supplier-delivery-kpi"].template
