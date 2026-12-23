"""Unpublished A5/C2 mapping for the explicit substitution fact contract."""

from rdflib import Graph, OWL, RDF, RDFS, URIRef, XSD

from cognitive_platform.domains.a_assets.a5_model import Anchor, Association, Candidate, ClassItem, DataItem, Resource


OBJECT = "substitution-qualification"
NAMESPACE = "urn:abc-val:substitution-qualification-model:"
CLASS = NAMESPACE + "Qualification"
SHAPE = {
    "qualification_id": "string", "bom_line_id": "string", "bom_version": "string",
    "primary_item_id": "string", "alternate_item_id": "string", "plant_id": "string",
    "effective_from": "date", "effective_to": "date", "primary_unit": "string",
    "alternate_unit": "string", "primary_units_per_alternate_unit": "decimal", "decision": "string",
    "source_ref": "string", "source_revision": "string",
}
TERMS = {"effective_from": "Inclusive first eligibility date.", "effective_to": "Exclusive end of eligibility.",
         "primary_units_per_alternate_unit": "Primary units covered by one alternate unit.",
         "source_ref": "Source provenance identifier, not an authorization receipt.",
         "source_revision": "Version of the upstream source fact."}


def proposed_graph():
    """Describe the new facts without reusing BOM dates as qualification dates."""
    from rdflib import Literal

    graph = Graph()
    root = URIRef(CLASS)
    graph.add((root, RDF.type, OWL.Class))
    graph.add((root, RDFS.label, Literal("BOM line substitution qualification")))
    for field, datatype in SHAPE.items():
        term = URIRef(NAMESPACE + field)
        graph.add((term, RDF.type, OWL.DatatypeProperty))
        graph.add((term, RDFS.label, Literal(field.replace("_", " "))))
        graph.add((term, RDFS.domain, root))
        graph.add((term, RDFS.range, XSD[datatype]))
        if field in TERMS:
            graph.add((term, RDFS.comment, Literal(TERMS[field])))
    return graph


def candidate(anchor: Anchor, resource: Resource) -> Candidate:
    return Candidate(
        name="Substitution qualification source facts", kind="RELATIONAL", b1=anchor,
        resources=(resource,), associations=(Association(kind="SOURCE", resource_id=resource.resource_id),),
        items=(ClassItem(item_id=OBJECT, iri=CLASS, resource_id=resource.resource_id, keys=("qualification_id",),
                         template="urn:abc-val:substitution-qualification/{qualification_id}"),
               *(DataItem(item_id=f"{OBJECT}.{field}", iri=NAMESPACE + field, subject=OBJECT,
                          column=field, datatype=datatype) for field, datatype in SHAPE.items())),
    )
