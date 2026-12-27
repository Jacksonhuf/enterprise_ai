"""Validate a single semantic predicate against a trusted physical graph inventory."""

from .a5_model import Diagnostic
from .a5_validation import XSD


def inspect_graph(detail, entities, manifest):
    terms = {e["iri"]: e for e in entities if not e.get("external_placeholder")}
    nodes = {n["label"]: n for n in manifest["nodes"]}
    issues = []

    def issue(code, item):
        issues.append(Diagnostic(code=code, item_id=item))

    def compatible(iri, constraints):
        seen, pending = {"http://www.w3.org/2002/07/owl#Thing"}, [iri]
        while pending:
            parent = pending.pop()
            if parent not in seen:
                seen.add(parent)
                pending.extend(terms.get(parent, {}).get("superclasses", ()))
        return all(owner in seen for owner in constraints)

    endpoints = {"START": detail.start, "END": detail.end}
    for key, endpoint in endpoints.items():
        if "CLASS" not in terms.get(endpoint.iri, {}).get("kinds", ()):
            issue("INVALID_TERM", key)
        if endpoint.label not in nodes or tuple(nodes[endpoint.label]["keys"]) != endpoint.keys:
            issue("INVALID_GRAPH_ENDPOINT", key)
    prop = terms.get(detail.predicate, {})
    if "OBJECT_PROPERTY" not in prop.get("kinds", ()):
        issue("INVALID_TERM", "predicate")
    elif not prop.get("domains") or not prop.get("ranges"):
        issue("UNSUPPORTED_SEMANTIC_CONSTRAINT", "predicate")
    else:
        if not compatible(detail.start.iri, prop["domains"]):
            issue("DOMAIN_MISMATCH", "START")
        if not compatible(detail.end.iri, prop["ranges"]):
            issue("RANGE_MISMATCH", "END")

    left, right = (detail.start, detail.end) if detail.direction == "OUT" else (detail.end, detail.start)
    edges = [edge for edge in manifest["edges"] if (edge["start"], edge["relationship"], edge["end"])
             == (left.label, detail.relationship, right.label)]
    if len(edges) != 1:
        issue("INVALID_GRAPH_EDGE", "relationship")
    seen = set()
    for index, field in enumerate(detail.fields):
        item = f"field.{index}"
        endpoint = endpoints.get(field.owner)
        owner = nodes.get(endpoint.label) if endpoint else edges[0] if len(edges) == 1 else None
        identity = (endpoint.label if endpoint else None, field.name)
        if identity in seen:
            issue("DUPLICATE_GRAPH_FIELD", item)
        seen.add(identity)
        if not owner or field.name not in owner["properties"] or (endpoint and field.name in endpoint.keys):
            issue("INVALID_GRAPH_FIELD", item)
        if endpoint is None:
            # A native edge property is not an OWL datatype property of either endpoint.
            if field.iri is not None:
                issue("INVALID_GRAPH_OWNER", item)
            continue
        term = terms.get(field.iri, {})
        if "DATATYPE_PROPERTY" not in term.get("kinds", ()):
            issue("INVALID_TERM", item)
        elif not compatible(endpoint.iri, term.get("domains", ())):
            issue("DOMAIN_MISMATCH", item)
        elif set(term.get("ranges", ())) != {XSD + field.datatype}:
            issue("RANGE_MISMATCH", item)
    return tuple(issues)
