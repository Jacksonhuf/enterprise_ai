from rdflib import OWL, RDF, RDFS, URIRef, XSD

from cognitive_platform.domains.a_assets.a5_model import Anchor, Resource
from scripts.poc.abc_val.substitution_qualification_mapping import CLASS, OBJECT, SHAPE, candidate, proposed_graph


def test_candidate_types_and_identity_match_explicit_proposal():
    anchor = Anchor(domain="abc-val", model="qualification", version="1.0.0", digest="a" * 64)
    view = Resource(resource_id="qualification-source", source_id="demo", revision=1, source_revision=1)
    draft = candidate(anchor, view)
    root, *fields = draft.items
    graph = proposed_graph()
    assert (URIRef(root.iri), RDF.type, OWL.Class) in graph
    assert root.item_id == OBJECT and root.keys == ("qualification_id",)
    assert root.template == "urn:abc-val:substitution-qualification/{qualification_id}"
    assert {field.column for field in fields} == set(SHAPE)
    for field in fields:
        term = URIRef(field.iri)
        assert (term, RDFS.domain, URIRef(CLASS)) in graph
        assert (term, RDFS.range, XSD[field.datatype]) in graph
