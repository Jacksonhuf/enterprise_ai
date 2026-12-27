"""Internal bounded access to a published, explicitly authorized property-graph slice."""

from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from hashlib import sha256
import json
from math import isfinite
from time import monotonic
from typing import Protocol

from cognitive_platform.domains.g_governance.access_control import AccessControl, AccessRequest
from cognitive_platform.shared.errors import AuthorizationDenied

from .c1_model import C1Error, valid_id
from .c1_service import _DelegatedIdentity


@dataclass(frozen=True)
class GraphKey:
    source_id: str
    source_revision: int
    resource_id: str
    revision: int
    mapping_id: str
    mapping_revision: int
    generation: int


@dataclass(frozen=True)
class GraphRequest:
    key: GraphKey
    start: str
    predicate: str
    direction: str
    depth: int
    nodes: int
    edges: int
    response_bytes: int
    timeout: float


@dataclass(frozen=True)
class GraphGrant:
    """Server-side selection bound to a checked Mapping, model, graph and principal pair."""

    key: GraphKey
    evidence_ref: str
    expires: datetime
    predicate: str
    relationship: str
    directions: tuple[str, ...]
    # Each node has a stable IRI, native label, business-key property and exact key.
    nodes: tuple[tuple[str, str, str | tuple[str, ...], str | tuple[str, ...]], ...]
    edges: tuple[tuple[str, str, str], ...]  # stable edge IRI, source IRI, target IRI
    fields: tuple[tuple[str, str, str], ...]  # label, approved property, logical type
    version: tuple[tuple[str, str], ...]
    depth: int
    response_bytes: int
    timeout: float
    mapping_digest: str | None = None
    edge_fields: tuple[tuple[str, str], ...] = ()
    reverse: bool = False


class GraphPolicy(Protocol):
    def resolve(self, evidence, key: GraphKey) -> GraphGrant: ...


class GraphReader(Protocol):
    def read(self, source, location, grant: GraphGrant, *, structure: bool, timeout: float) -> tuple: ...


def _check(condition, code="GRAPH_INCOMPLETE"):
    if not condition:
        raise C1Error(code)


def _scalar(value, kind):
    if kind == "string" and type(value) is str:
        return value
    if kind == "integer" and type(value) is int:
        return value
    if kind == "date" and type(value) is str and date.fromisoformat(value).isoformat() == value:
        return value
    if kind == "decimal" and type(value) is str and Decimal(value).is_finite():
        return str(Decimal(value))
    raise C1Error("GRAPH_TYPE_MISMATCH")


def _valid_key(key):
    return (type(key) is GraphKey
            and all(valid_id(x) for x in (key.source_id, key.resource_id, key.mapping_id))
            and all(type(x) is int and x > 0 for x in (
                key.source_revision, key.revision, key.mapping_revision, key.generation)))


def _validate(request):
    if type(request) is not GraphRequest or type(request.key) is not GraphKey:
        raise C1Error("INVALID_INPUT")
    _check(_valid_key(request.key)
           and all(type(x) is str and 0 < len(x) <= 1024 for x in (request.start, request.predicate))
           and request.direction in ("OUT", "IN")
           and type(request.edges) is int and 0 <= request.edges <= 512
           and all(type(x) is int and 0 < x <= maximum for x, maximum in (
               (request.depth, 8), (request.nodes, 256), (request.response_bytes, 1048576)))
           and type(request.timeout) in (int, float) and isfinite(request.timeout) and 0 < request.timeout <= 30,
           "INVALID_INPUT")


def _properties(values, fields, structure):
    if structure:
        for name, kind in fields.items():
            expected_type = "INTEGER NOT NULL" if kind == "integer" else "STRING NOT NULL"
            _check(values[name] == expected_type, "GRAPH_TYPE_MISMATCH")
        return fields
    return {name: _scalar(values[name], kind) for name, kind in fields.items()}


def _slice(grant, raw, structure):
    rows, links = raw
    targets = {iri: (label, key, value) for iri, label, key, value in grant.nodes}
    _check(len(targets) == len(rows) == len(grant.nodes) and len(links) == len(grant.edges))
    nodes, edges = {}, {}
    for iri, labels, properties, version in rows:
        _check(iri in targets and iri not in nodes and version == dict(grant.version))
        label, key, expected = targets[iri]
        keys = (key,) if isinstance(key, str) else key
        expected_values = (expected,) if isinstance(expected, str) else expected
        _check(label in labels and tuple(properties.get(k) for k in keys) == expected_values)
        fields = {name: kind for owner, name, kind in grant.fields if owner == label}
        _check(set(properties) == set(fields) | set(keys))
        nodes[iri] = dict(iri=iri, label=label, key=expected, properties=_properties(properties, fields, structure))
    edge_fields = dict(grant.edge_fields)
    for link in links:
        _check(len(link) == (6 if edge_fields else 5))
        iri, left, right, kind, version = link[:5]
        _check(iri not in edges and left in nodes and right in nodes and kind == grant.relationship
               and version == dict(grant.version) and (iri, left, right) in grant.edges)
        if grant.reverse:
            left, right = right, left
        edges[iri] = dict(iri=iri, start=left, end=right, predicate=grant.predicate)
        if edge_fields:
            _check(set(link[5]) == set(edge_fields))
            edges[iri]["properties"] = _properties(link[5], edge_fields, structure)
    return nodes, edges


def _walk(request, nodes, edges):
    visited = {request.start}
    selected = {}
    frontier = [(request.start, (request.start,))]
    left, right = ("start", "end") if request.direction == "OUT" else ("end", "start")
    for _ in range(request.depth):
        following = []
        for current, path in frontier:
            for iri, edge in edges.items():
                if edge[left] != current:
                    continue
                target = edge[right]
                _check(target not in path, "GRAPH_CYCLE")
                selected[iri] = edge
                visited.add(target)
                _check(len(visited) <= request.nodes and len(selected) <= request.edges, "GRAPH_LIMIT")
                following.append((target, (*path, target)))
                _check(len(following) <= request.edges, "GRAPH_LIMIT")
        frontier = following
    return [nodes[k] for k in sorted(visited)], [selected[k] for k in sorted(selected)]


class C1GraphAccess:
    def __init__(self, c1, *, identity_provider, policy_provider, policy: GraphPolicy, reader: GraphReader):
        self._c1, self._policy, self._reader = c1, policy, reader
        self._access = AccessControl(_DelegatedIdentity(identity_provider), policy_provider)

    def _authorized_grant(self, evidence, key, structure):
        action = "c1.graph.inspect" if structure else "c1.graph.read"
        scope = frozenset((f"c1/source/{key.source_id}", f"c1/resource/{key.resource_id}",
                           f"c1/source/{key.source_id}/revision/{key.source_revision}",
                           f"c1/resource/{key.resource_id}/revision/{key.revision}",
                           f"a5/mapping/{key.mapping_id}/{key.mapping_revision}/{key.generation}"))
        self._access.authorize(evidence, AccessRequest(action, "c1.graph", scope))
        grant = self._policy.resolve(evidence, key)
        if (type(grant) is not GraphGrant or grant.key != key or not grant.evidence_ref
                or grant.expires <= datetime.now(UTC)
                or not grant.version or not 1 <= len(grant.nodes) <= 256 or len(grant.edges) > 512):
            raise AuthorizationDenied()
        return grant

    def preview(self, evidence, key, start, predicate, direction, depth, *, structure):
        """Choose the full approved budget on the server. Recheck it before and after the read."""
        grant = self._authorized_grant(evidence, key, structure)
        request = GraphRequest(key, start, predicate, direction, depth, len(grant.nodes), len(grant.edges),
                               grant.response_bytes, grant.timeout)
        return self._execute(evidence, request, structure)

    def _resources(self, evidence, key, grant):
        source = self._c1.get_source(evidence, key.source_id)
        _check(source.get("enabled", True), "GRAPH_VERSION_MISMATCH")
        row = self._c1.get_resource(evidence, key.resource_id, source_ids=(key.source_id,))
        location = row["location"]
        _check((source["source_id"], source["kind"], source["revision"], row["resource_id"], row["revision"],
                row["source_id"], row["kind"]) == (key.source_id, "NEO4J", key.source_revision,
                key.resource_id, key.revision, key.source_id, "GRAPH") and source.get("credential_ref")
                and location.get("database") and location.get("subgraph") and location.get("load_batch_id")
                and len(dict(grant.version)) == len(grant.version)
                and dict(grant.version).get("batch") == location["load_batch_id"],
                "GRAPH_VERSION_MISMATCH")
        return source, location

    def _binding(self, evidence, request, structure):
        key = request.key
        grant = self._authorized_grant(evidence, key, structure)
        if (request.direction not in grant.directions or request.predicate != grant.predicate
                or request.start not in {n[0] for n in grant.nodes}):
            raise AuthorizationDenied()
        _check((request.edges > 0 or not grant.edges) and request.depth <= grant.depth and request.nodes <= len(grant.nodes)
               and request.edges <= len(grant.edges) and request.response_bytes <= grant.response_bytes
               and request.timeout <= grant.timeout, "GRAPH_LIMIT")
        source, location = self._resources(evidence, key, grant)
        return grant, source, location

    def describe(self, evidence, key, *, nodes, edges, response_bytes, timeout):
        """Derive viable selectors solely from the current read grant, not from graph storage."""
        _check(_valid_key(key), "INVALID_INPUT")
        begin = monotonic()

        def live_binding():
            grant = self._authorized_grant(evidence, key, False)
            return grant, self._resources(evidence, key, grant)

        binding = live_binding()
        grant = binding[0]
        max_depth = min(8, grant.depth)
        _check(type(max_depth) is int and max_depth >= 1, "GRAPH_UNAVAILABLE")
        request = GraphRequest(key, grant.nodes[0][0], grant.predicate, "OUT", max_depth,
                               nodes, edges, response_bytes, timeout)
        _validate(request)
        _check((edges > 0 or not grant.edges) and nodes <= len(grant.nodes) and edges <= len(grant.edges)
               and response_bytes <= grant.response_bytes and timeout <= grant.timeout, "GRAPH_LIMIT")

        # The policy already owns this exact topology. It is only used internally
        # to avoid suggesting depths that would exceed traversal budgets or cycle.
        topology = {iri: None for iri, *_ in grant.nodes}
        links = {iri: dict(start=left, end=right) for iri, left, right in grant.edges}
        _check(len(topology) == len(grant.nodes) and len(links) == len(grant.edges)
               and all(left in topology and right in topology for _, left, right in grant.edges),
               "GRAPH_UNAVAILABLE")
        starts = []
        for iri, _, _, business_key in grant.nodes:
            directions = []
            for direction in ("OUT", "IN"):
                if direction not in grant.directions:
                    continue
                for depth in range(max_depth, 0, -1):
                    _check(monotonic() - begin < timeout, "GRAPH_TIMEOUT")
                    selector = GraphRequest(key, iri, grant.predicate, direction, depth, nodes,
                                            edges, response_bytes, timeout)
                    _validate(selector)
                    try:
                        _, walked = _walk(selector, topology, links)
                    except C1Error as exc:
                        if exc.code not in {"GRAPH_LIMIT", "GRAPH_CYCLE"}:
                            raise
                    else:
                        directions.append(dict(direction=direction, min_depth=1, max_depth=depth,
                                               has_neighbors=bool(walked)))
                        break
            if directions:
                starts.append(dict(start=iri, business_key=business_key, directions=directions))
        _check(live_binding() == binding, "GRAPH_CHANGED")
        _check(monotonic() - begin < timeout, "GRAPH_TIMEOUT")
        if not starts:
            return dict(status="UNAVAILABLE", starts=[])
        return dict(status="AVAILABLE", predicate=grant.predicate, starts=starts,
                    limits=dict(max_nodes=nodes, max_edges=edges,
                                max_response_bytes=response_bytes, timeout_seconds=timeout))

    def inspect(self, evidence, request):
        return self._execute(evidence, request, True)

    def readiness(self, evidence, request):
        result = self.inspect(evidence, request)
        return {name: result[name] for name in ("key", "proof", "observed_at")}

    def read(self, evidence, request):
        return self._execute(evidence, request, False)

    def _execute(self, evidence, request, structure):
        _validate(request)
        end = monotonic() + request.timeout
        try:
            binding = self._binding(evidence, request, structure)
            grant, source, location = binding
            remaining = end - monotonic()
            _check(remaining > 0, "GRAPH_TIMEOUT")
            raw = self._reader.read(source, location, grant, structure=structure, timeout=remaining)
            nodes, links = _slice(grant, raw, structure)
            _check(self._binding(evidence, request, structure) == binding, "GRAPH_CHANGED")
            selected, edges = _walk(request, nodes, links)
            basis = (asdict(request.key), grant.evidence_ref, grant.version, grant.nodes, grant.edges, grant.fields)
            if grant.mapping_digest is not None:
                basis += (grant.mapping_digest, grant.predicate, grant.relationship, grant.reverse, grant.edge_fields,
                          grant.directions, request.start, request.direction, request.depth)
            proof = sha256(json.dumps(basis, sort_keys=True).encode()).hexdigest()
            result = dict(key=asdict(request.key), proof=proof, observed_at=datetime.now(UTC).isoformat(),
                          complete=True, kind="STRUCTURE" if structure else "FACTS", nodes=selected, edges=edges)
            _check(len(json.dumps(result, ensure_ascii=False).encode()) <= request.response_bytes, "GRAPH_LIMIT")
            _check(monotonic() <= end, "GRAPH_TIMEOUT")
            return result
        except (C1Error, AuthorizationDenied):
            raise
        except Exception:
            raise C1Error("GRAPH_UNAVAILABLE") from None
