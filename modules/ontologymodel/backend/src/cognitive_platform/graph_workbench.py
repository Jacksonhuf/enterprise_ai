"""Join A5's published graph definition with the host's independently authorized C1 slice."""

from dataclasses import dataclass, replace
from typing import Literal

from pydantic import Field

from .domains.a_assets.a5_model import IRI, Record, Token, candidate_digest
from .domains.c_resources.c1_graph_access import GraphGrant, GraphKey, GraphPolicy, GraphReader
from .domains.c_resources.c1_model import C1Error
from .domains.c_resources.c2_model import Revision
from .shared.errors import AuthorizationDenied


@dataclass(frozen=True, repr=False)
class GraphDependencies:
    policy: GraphPolicy
    reader: GraphReader


class GraphQuery(Record):
    source_id: Token
    source_revision: Revision
    resource_id: Token
    resource_revision: Revision
    mapping_id: Token
    revision: Revision
    generation: Revision
    start: IRI
    predicate: IRI
    direction: Literal["IN", "OUT"]
    depth: int = Field(ge=1, le=8)

    def key(self):
        return GraphKey(self.source_id, self.source_revision, self.resource_id, self.resource_revision,
                        self.mapping_id, self.revision, self.generation)


@dataclass(frozen=True)
class PublishedGraphPolicy:
    a5: object
    authority: GraphPolicy

    def resolve(self, evidence, key):
        grant = self.authority.resolve(evidence, key)
        if type(grant) is not GraphGrant or grant.key != key:
            raise AuthorizationDenied()
        row = self.a5.published_graph(evidence, key.mapping_id, revision=key.mapping_revision,
                                      generation=key.generation)
        detail = row.candidate.graph
        resource, = row.candidate.resources
        version = dict(grant.version)
        if ((resource.source_id, resource.source_revision, resource.resource_id, resource.revision)
                != (key.source_id, key.source_revision, key.resource_id, key.revision)
                or grant.mapping_digest != candidate_digest(row.candidate)
                or version.get("batch") != detail.load_batch_id
                or version.get("model_version", row.candidate.b1.version) != row.candidate.b1.version
                or (grant.predicate, grant.relationship) != (detail.predicate, detail.relationship)):
            raise C1Error("GRAPH_VERSION_MISMATCH")

        endpoints = {"START": detail.start, "END": detail.end}
        node_fields = {(endpoints[f.owner].label, f.name, f.datatype) for f in detail.fields if f.owner != "EDGE"}
        edge_fields = {(f.name, f.datatype) for f in detail.fields if f.owner == "EDGE"}
        if (not node_fields.issuperset(grant.fields) or not edge_fields.issuperset(grant.edge_fields)
                or len(set(grant.fields)) != len(grant.fields)
                or len(set(grant.edge_fields)) != len(grant.edge_fields)):
            raise AuthorizationDenied()

        shapes = {endpoint.label: endpoint.keys for endpoint in endpoints.values()}
        labels, identities = {}, set()
        for iri, label, key_names, values in grant.nodes:
            names = (key_names,) if isinstance(key_names, str) else key_names
            parts = (values,) if isinstance(values, str) else values
            if (shapes.get(label) != names or len(parts) != len(names) or not all(parts)
                    or iri in labels or (label, parts) in identities):
                raise AuthorizationDenied()
            labels[iri] = label
            identities.add((label, parts))
        reverse = detail.direction == "IN"
        expected = (detail.end.label, detail.start.label) if reverse else (detail.start.label, detail.end.label)
        edges = set()
        for iri, source, target in grant.edges:
            if iri in edges or (labels.get(source), labels.get(target)) != expected:
                raise AuthorizationDenied()
            edges.add(iri)
        return replace(grant, reverse=reverse)
