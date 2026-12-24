"""Unpublished mapping for marked synthetic operation-day load and capacity facts."""

from rdflib import Graph, Literal, OWL, RDF, RDFS, URIRef, XSD

from cognitive_platform.domains.a_assets.a5_model import Anchor, Association, Candidate, ClassItem, DataItem, Resource


OBJECT = "work-center-day-load"
NAMESPACE = "urn:abc-val:work-center-load-model:"
CLASS = NAMESPACE + "WorkCenterDayLoad"
SHAPE = {
    "allocation_id": "string", "operation_id": "string", "work_center_id": "string", "plant_id": "string",
    "business_date": "date", "business_timezone": "string", "observed_at_utc": "dateTime",
    "allocation_kind": "string", "resource_hours": "decimal", "capacity_available_hours": "decimal",
    "capacity_maintenance_hours": "decimal", "capacity_overtime_hours": "decimal",
    "source_ref": "string", "source_revision": "string",
}
NOTES = {
    "observed_at_utc": "Same observation snapshot for every fact in one aggregate.",
    "resource_hours": "Planned or measured actual resource hours, not a capacity value.",
    "capacity_available_hours": "Calendar regular available hours copied into the synthetic fixture.",
    "capacity_maintenance_hours": "Calendar maintenance hours.",
    "capacity_overtime_hours": "Approved overtime hours; counted only when the query explicitly opts in.",
    "source_ref": "Provenance marker; this table is synthetic acceptance data only.",
}


def proposed_graph():
    graph = Graph()
    root = URIRef(CLASS)
    graph.add((root, RDF.type, OWL.Class))
    graph.add((root, RDFS.label, Literal("Synthetic work-center day load fact")))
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
        name="Synthetic work-center day load acceptance facts", kind="RELATIONAL", b1=anchor,
        resources=(resource,),
        associations=(Association(kind="SOURCE", resource_id=resource.resource_id),),
        items=(ClassItem(item_id=OBJECT, iri=CLASS, resource_id=resource.resource_id,
                         keys=("allocation_id",), template="urn:abc-val:work-center-day-load/{allocation_id}"),
               *(DataItem(item_id=f"{OBJECT}.{field}", iri=NAMESPACE + field, subject=OBJECT,
                          column=field, datatype=datatype) for field, datatype in SHAPE.items())),
    )
