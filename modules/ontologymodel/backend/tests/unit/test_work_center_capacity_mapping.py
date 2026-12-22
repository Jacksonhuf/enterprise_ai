from pathlib import Path

from rdflib import Graph, OWL, RDF, RDFS, URIRef, XSD

from cognitive_platform.domains.a_assets.a5_model import Anchor, Resource
from scripts.poc.abc_val.work_center_capacity_mapping import candidate


def test_capacity_mapping_preserves_units_and_ontology_domains():
    draft = candidate(Anchor(domain="abc-val", model="supply-chain", version="1.1.0", digest="a" * 64),
                      Resource(resource_id="centers", source_id="demo", revision=1, source_revision=1))
    root = Path(__file__).resolve().parents[2]
    ontology = Graph().parse(root / "resources/ontology/B1_supply_chain_ontology_v1.1.ttl", format="turtle")
    by_id = {item.item_id: item for item in draft.items}
    for item in draft.items:
        term = URIRef(item.iri)
        if item.kind == "CLASS":
            assert (term, RDF.type, OWL.Class) in ontology
            continue
        assert (term, RDFS.domain, URIRef(by_id[item.subject].iri)) in ontology
        target = XSD[item.datatype] if item.kind == "DATA_PROPERTY" else URIRef(by_id[item.object].iri)
        assert (term, RDFS.range, target) in ontology
    capacity = by_id["work-center-capacity.standard_hours"]
    assert capacity.column == "standard_capacity_per_day"
    assert "hours per day" in capacity.source_note
    assert "not calendar availability or occupied load" in capacity.source_note
