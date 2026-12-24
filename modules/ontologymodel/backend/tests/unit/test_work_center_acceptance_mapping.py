from rdflib import OWL, RDF, RDFS, URIRef, XSD

from cognitive_platform.domains.a_assets.a5_model import Anchor, Resource
from scripts.poc.abc_val.work_center_acceptance_mapping import CLASS, OBJECT, SHAPE, candidate, proposed_graph


def test_candidate_identity_types_and_capacity_fields():
    anchor = Anchor(domain="abc-val-workcenter", model="work-center-acceptance", version="1.0.0", digest="b" * 64)
    source = Resource(resource_id="workcenter-source", source_id="demo", revision=1, source_revision=1)
    draft = candidate(anchor, source)
    root, *fields = draft.items
    graph = proposed_graph()
    assert (URIRef(root.iri), RDF.type, OWL.Class) in graph
    assert root.item_id == OBJECT and root.keys == ("allocation_id",)
    assert {field.column for field in fields} == set(SHAPE)
    assert {"resource_hours", "capacity_available_hours", "capacity_maintenance_hours",
            "capacity_overtime_hours", "allocation_kind"} <= {field.column for field in fields}
    for field in fields:
        assert (URIRef(field.iri), RDFS.domain, URIRef(CLASS)) in graph
        assert (URIRef(field.iri), RDFS.range, XSD[field.datatype]) in graph
