from pathlib import Path

import pytest
from rdflib import Graph, OWL, RDF, RDFS, URIRef, XSD

from cognitive_platform.domains.a_assets.a5_model import Anchor, Resource
from scripts.poc.abc_val.commitment_history_mapping import candidate


def test_history_uses_stored_commitment_terms_not_order_or_calculation_terms():
    anchor = Anchor(domain="abc-val", model="supply-chain", version="1.1.0", digest="a" * 64)
    def source(key):
        return Resource(resource_id=key, source_id="demo", revision=1, source_revision=1)

    draft = candidate(anchor, source("history-view"), source("orders"))
    path = Path(__file__).resolve().parents[2] / "resources/ontology/B1_supply_chain_ontology_v1.1.ttl"
    ontology = Graph().parse(path, format="turtle")
    items = {item.item_id: item for item in draft.items}
    for i in draft.items:
        term = URIRef(i.iri)
        if i.kind == "CLASS":
            assert (term, RDF.type, OWL.Class) in ontology
        else:
            assert (term, RDFS.domain, URIRef(items[i.subject].iri)) in ontology
            target = XSD[i.datatype] if i.kind == "DATA_PROPERTY" else URIRef(items[i.object].iri)
            assert (term, RDFS.range, target) in ontology
    assert items["atp-commitment.commitment_committed_date"].column == "committed_date"
    assert items["atp-commitment.order"].object_columns == ("order_id",)
    assert not any(i.item_id.startswith("customer-order.") for i in draft.items)
    with pytest.raises(ValueError, match="distinct"):
        candidate(anchor, source("same"), source("same"))
