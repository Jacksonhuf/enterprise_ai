"""Bounded Neo4j reader. The host resolves a pooled query-only driver for the C1 source."""

from neo4j import Query, READ_ACCESS

from .c1_model import C1Error


# One read snapshot. Even labels, property keys and relationship types remain parameters.
_STATEMENT = """
UNWIND $nodes AS spec
MATCH (n)
WHERE n.iri = spec[0] AND $subgraph IN labels(n) AND spec[1] IN labels(n)
RETURN ['node', n.iri, labels(n), [k IN spec[2] | [k, n[k]]],
        [k IN spec[3] | [k, CASE WHEN $structure THEN valueType(n[k]) ELSE n[k] END]],
        [k IN $metadata | n[k]]] AS result LIMIT $node_limit
UNION ALL
UNWIND $edges AS edge
MATCH (a)-[r]->(b)
WHERE r.iri = edge[0] AND a.iri = edge[1] AND b.iri = edge[2] AND type(r) = $relationship
      AND $subgraph IN labels(a) AND $subgraph IN labels(b)
RETURN ['edge', r.iri, a.iri, b.iri,
        [k IN $edge_fields | [k, CASE WHEN $structure THEN valueType(r[k]) ELSE r[k] END]],
        [k IN $metadata | r[k]]] AS result LIMIT $edge_limit
"""


def _parameters(location, grant, structure):
    nodes = [[iri, label, [keys] if isinstance(keys, str) else list(keys),
              [prop for owner, prop, _ in grant.fields if owner == label]] for iri, label, keys, _ in grant.nodes]
    return dict(nodes=nodes, edges=[list(edge) for edge in grant.edges], structure=structure,
                subgraph=location["subgraph"], relationship=grant.relationship, metadata=list(dict(grant.version)),
                edge_fields=[name for name, _ in grant.edge_fields], node_limit=len(nodes) + 1,
                edge_limit=len(grant.edges) + 1)


class Neo4jGraphReader:
    def __init__(self, driver_for):
        self._driver_for = driver_for

    def read(self, source, location, grant, *, structure, timeout):
        params = _parameters(location, grant, structure)
        driver = self._driver_for(source)
        nodes, edges = [], []
        with driver.session(database=location["database"], default_access_mode=READ_ACCESS) as session:
            for row in session.run(Query(_STATEMENT, timeout=timeout), params):
                tag, iri, first, second, fields, values = row["result"]
                version = dict(zip(params["metadata"], values, strict=True))
                if tag == "node":
                    nodes.append((iri, first, dict(second + fields), version))
                elif tag == "edge":
                    # The native type is also filtered by the statement.
                    edge = (iri, first, second, grant.relationship, version)
                    edges.append((*edge, dict(fields)) if grant.edge_fields else edge)
                else:
                    raise C1Error("GRAPH_INCOMPLETE")
        return nodes, edges
