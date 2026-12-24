"""Unpublished mapping for clearly marked synthetic ATP plan alternatives."""

from rdflib import Graph, Literal, OWL, RDF, RDFS, URIRef, XSD

from cognitive_platform.domains.a_assets.a5_model import Anchor, Association, Candidate, ClassItem, DataItem, Resource


OBJECT = "atp-plan"
NAMESPACE = "urn:abc-val:atp-plan-model:"
CLASS = NAMESPACE + "AtpPlan"
SHAPE = {
    "plan_id": "string", "receipt_id": "string", "order_id": "string", "available_on": "date",
    "quantity": "decimal", "incremental_cost": "decimal", "currency": "string",
    "evidence_ref": "string", "source_ref": "string", "source_revision": "string",
}
NOTES = {
    "available_on": "Date the full receipt quantity is available, not a historical commitment.",
    "incremental_cost": "Synthetic alternative cost used only for like-for-like local comparison.",
    "currency": "All compared plans must share this three-letter currency code.",
    "evidence_ref": "Synthetic evidence reference; not a receipt from an external system.",
    "source_ref": "Provenance marker; this table is synthetic acceptance data only.",
}


def proposed_graph():
    graph = Graph()
    root = URIRef(CLASS)
    graph.add((root, RDF.type, OWL.Class))
    graph.add((root, RDFS.label, Literal("Synthetic ATP plan alternative")))
    for field, datatype in SHAPE.items():
        term = URIRef(NAMESPACE + field)
        graph.add((term, RDF.type, OWL.DatatypeProperty))
        graph.add((term, RDFS.label, Literal(field.replace("_", " "))))
        graph.add((term, RDFS.domain, root))
        graph.add((term, RDFS.range, XSD[datatype]))
        if field in NOTES:
            graph.add((term, RDFS.comment, Literal(NOTES[field])))
    return graph


def candidate(anchor: Anchor, resource: Resource) -> Candidate:
    return Candidate(
        name="Synthetic ATP plan acceptance alternatives", kind="RELATIONAL", b1=anchor,
        resources=(resource,),
        associations=(Association(kind="SOURCE", resource_id=resource.resource_id),),
        items=(ClassItem(item_id=OBJECT, iri=CLASS, resource_id=resource.resource_id,
                         keys=("plan_id",), template="urn:abc-val:atp-plan/{plan_id}"),
               *(DataItem(item_id=f"{OBJECT}.{field}", iri=NAMESPACE + field, subject=OBJECT,
                          column=field, datatype=datatype) for field, datatype in SHAPE.items())),
    )
