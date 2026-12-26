"""Read-only, exact-package projection for the three B1 browser panels."""

from itertools import chain

from pydantic import Field, model_validator

from .b1_model import B1Error, Model, Version
from .b2_model import Digest, IRI, Token
from .workbench_input import Input


class PackageSelector(Input):
    domain: Token
    model: Token
    version: Token
    digest: Digest

    def key(self):
        return Version(Model(self.domain, self.model), self.version)

    @model_validator(mode="after")
    def valid_version(self):
        if not self.key().valid():
            raise ValueError("Invalid model version")
        return self


class Browse(PackageSelector):
    center_iri: IRI | None = None
    property_iri: IRI | None = None
    query: str = Field(default="", max_length=160)
    class_page: int = Field(default=0, ge=0)
    property_page: int = Field(default=0, ge=0)
    unassigned_page: int = Field(default=0, ge=0)
    graph_page: int = Field(default=0, ge=0)
    peers: list[PackageSelector] = Field(default_factory=list, max_length=31)

    @model_validator(mode="after")
    def selection(self):
        if self.property_iri and not self.center_iri:
            raise ValueError("Select the owning class")
        if any(len(iri.encode()) > 1024 for iri in (self.center_iri, self.property_iri) if iri):
            raise ValueError("IRI exceeds the index limit")
        if (any(p.domain == self.domain for p in self.peers)
                or len({p.key() for p in self.peers}) != len(self.peers)):
            raise ValueError("Expected distinct external package versions")
        return self


def _text(values, fallback=""):
    return next((v for v, lang, _ in values if v and lang.lower().split("-")[0] == "zh"),
                next((v for v, *_ in values if v), fallback))


def _name(entity):
    return _text(entity["labels"], entity["iri"])


def _node(entity):
    return dict(iri=entity["iri"], name=_name(entity))


def _matches(row, query):
    return query in row["iri"].casefold() or any(query in text.casefold() for text, *_ in row["labels"])


def _page(items, number, size, selected=None):
    if selected:
        index = next((i for i, row in enumerate(items) if row["iri"] == selected), None)
        if index is None:
            raise B1Error("NOT_FOUND")
        number = index // size
    start = number * size
    if number and start >= len(items):
        raise B1Error("INVALID_REQUEST")
    return dict(items=items[start:start + size], total=len(items), page=number, page_size=size)


def _kind(row):
    # Explicit OWL declarations take precedence over a simultaneous rdf:Property declaration.
    return next((k for k in ("DATATYPE_PROPERTY", "OBJECT_PROPERTY", "PROPERTY") if k in row["kinds"]), None)


def _properties(fields, center, parents):
    scope = {center, *parents}
    children = []
    for row in fields:
        declared = sorted(scope.intersection(row["domains"]))
        if declared:
            children.append(dict(**_node(row), kind=_kind(row), declared_on=declared,
                                 modeling_status=row["modeling_status"], inherited=center not in declared))
    return sorted(children, key=lambda item: (item["inherited"], item["kind"], item["iri"]))


def _links(store, version_id, graph, center, classes, peers, fields):
    # An external edge is navigable only through the binding recorded at import.
    references = store.outgoing(version_id, tuple(peers)) if peers else ()
    outgoing = {(r["relation_iri"], r["target_iri"]): r for r in references if r["source_iri"] == center}
    links = []
    # Display a single named RDFS domain/range pair as declared. Do not create an OWL binding.
    declared = ((r["domains"][0], r["iri"], r["ranges"][0]) for r in fields
                if _kind(r) == "PROPERTY" and len(r["domains"]) == len(r["ranges"]) == 1
                and r["domains"][0] in classes and r["ranges"][0] in classes)
    for source, prop, target in chain(graph["relations"], declared):
        if source == center:
            if target in classes:
                links.append(("SELF" if target == center else "OUTGOING", prop, target, "LOCAL", None))
            else:
                ref = outgoing.get((prop, target))
                links.append(("OUTGOING", prop, target, ref["status"] if ref else "UNRESOLVED",
                              ref["bound_id"] if ref else None))
        elif target == center and source in classes:
            links.append(("INCOMING", prop, source, "LOCAL", None))
    if peers:
        for ref in store.incoming(version_id, center, tuple(peers)):
            links.append(("INCOMING", ref["relation_iri"], ref["source_iri"], "RESOLVED",
                          ref["source_version_id"]))
    return sorted(links, key=lambda x: (x[1], x[0], x[2], x[4] or 0))


def _relation(store, link, entities, package, peers):
    direction, prop, iri, status, peer_id = link
    peer = peers.get(peer_id)
    incoming = direction == "INCOMING" and peer is not None
    relation = store.browse_entity(peer_id, prop) if incoming else entities.get(prop)
    if not relation or _kind(relation) not in ("OBJECT_PROPERTY", "PROPERTY"):
        raise B1Error("STATUS_UNAVAILABLE")
    node, location = {"iri": iri}, None
    if status in ("LOCAL", "RESOLVED"):
        if status == "RESOLVED" and not peer:
            raise B1Error("STATUS_UNAVAILABLE")
        other = store.browse_entity(peer_id, iri) if peer else entities.get(iri)
        if not other or other["external_placeholder"] or "CLASS" not in other["kinds"]:
            raise B1Error("STATUS_UNAVAILABLE")
        node = _node(other)
        location = dict(peer or package, center_iri=iri)
        if peer:
            location["peers"] = [package]
        elif peers:
            location["peers"] = list(peers.values())
    return dict(direction=direction, status=status, node=node, open=location,
                relation=dict(**_node(relation), kind=_kind(relation), package=peer if incoming else package,
                              modeling_status=relation["modeling_status"],
                              multiple_endpoints=len(relation["domains"]) > 1 or len(relation["ranges"]) > 1))


def model_view(store, version_id, request, peers):
    package = request.model_dump(include=set(PackageSelector.model_fields))
    graph = store.browse(version_id)
    # A local property can itself describe an unresolved external object.
    # Keep its source declarations, but never treat placeholder classes as navigable centers.
    entities = {r["iri"]: r for r in graph["entities"]}
    classes = {iri: r for iri, r in entities.items() if "CLASS" in r["kinds"] and not r["external_placeholder"]}
    query = request.query.strip().casefold()
    # Search all TTL labels, not only the preferred display language.
    fields = [r for r in entities.values() if _kind(r)]
    matching_owners = set()
    unassigned = []
    for r in fields:
        if query and not _matches(r, query):
            continue
        if not any(domain in classes for domain in r["domains"]):
            unassigned.append(dict(**_node(r), kind=_kind(r), domains=r["domains"], ranges=r["ranges"],
                                   description=_text(r["comments"]), modeling_status=r["modeling_status"]))
        elif query:
            matching_owners.update(r["domains"])
    matches = [_node(r) for iri, r in sorted(classes.items()) if iri in matching_owners or _matches(r, query)]
    page = _page(matches, request.class_page, 50, request.center_iri)
    tree = dict(classes=page, center_iri=None, parents=[], properties=_page([], 0, 50),
                unassigned=_page(sorted(unassigned, key=lambda r: r["iri"]), request.unassigned_page, 50))
    if not matches:
        return dict(package=package, tree=tree, graph=None, detail=None)
    center = request.center_iri or page["items"][0]["iri"]
    owner = classes[center]
    parents = [p for p in owner["superclasses"] if p in classes and p != center]
    children = _properties(fields, center, parents)
    properties = _page(children, request.property_page, 50, request.property_iri)
    tree.update(center_iri=center, parents=[_node(classes[p]) for p in parents], properties=properties)

    links = _links(store, version_id, graph, center, classes, peers, fields)
    # The detail list shows five consecutive graph groups. Resolve only visible peers.
    group = _page(links, request.graph_page, 4)
    related = _page(links, request.graph_page // 5, 20)
    related["items"] = [_relation(store, link, entities, package, peers) for link in related["items"]]
    start = request.graph_page % 5 * 4
    group.update(center=_node(owner), items=related["items"][start:start + 4])

    selected = entities[request.property_iri] if request.property_iri else owner
    kind = (next(p["kind"] for p in properties["items"] if p["iri"] == request.property_iri)
            if request.property_iri else "CLASS")
    restrictions = [r for r in owner["restrictions"] if not request.property_iri or r[1] == request.property_iri]
    detail = dict(**_node(selected), kind=kind, description=_text(selected["comments"]),
                  domains=selected["domains"], ranges=selected["ranges"], superclasses=selected["superclasses"],
                  endpoint_names={iri: _name(classes[iri]) for iri in selected["domains"] + selected["ranges"]
                                  if iri in classes},
                  restrictions=restrictions, modeling_status=selected["modeling_status"], relations=related)
    return dict(package=package, tree=tree, graph=group, detail=detail)
