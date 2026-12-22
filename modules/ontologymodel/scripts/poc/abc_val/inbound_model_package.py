"""Derive a narrow B1 proposal from reviewed v1.1 terms, without publishing it."""

from rdflib import Graph, OWL, RDF, RDFS, URIRef, XSD

from .scenario import SC


def inbound_model_graph(source: Graph) -> Graph:
    root = URIRef(SC + "InTransitItem")
    if (root, RDF.type, OWL.Class) not in source:
        raise ValueError("The source model lacks the reviewed inbound class")
    result = Graph()
    for predicate in (RDF.type, RDFS.label, RDFS.comment):
        for triple in source.triples((root, predicate, None)):
            result.add(triple)
    for name, datatype in (("po_id", XSD.string), ("expected_arrival", XSD.date),
                           ("in_transit_detail_quantity", XSD.decimal)):
        term = URIRef(SC + name)
        if (set(source.objects(term, RDFS.domain)) != {root}
                or set(source.objects(term, RDFS.range)) != {datatype}
                or (term, RDF.type, OWL.DatatypeProperty) not in source):
            raise ValueError(f"The source model differs from the reviewed inbound contract: {name}")
        for predicate in (RDF.type, RDFS.domain, RDFS.range, RDFS.label, RDFS.comment, URIRef(SC + "sourceFieldPath")):
            for triple in source.triples((term, predicate, None)):
                result.add(triple)
    return result
