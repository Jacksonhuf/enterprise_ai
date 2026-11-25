"""Compile the relational A5 subset into an immutable Ontop bundle."""

from hashlib import sha256

from rdflib import BNode, Graph, OWL

from cognitive_platform.domains.a_assets.a5_model import ClassItem, DataItem, ObjectItem, identifier

from .c2_model import C2Error, ConfigRef, Configuration, QueryTerm, digest


GENERATOR = "c2-obda-1"


def _quoted(name):
    if not identifier(name):
        raise C2Error("UNSUPPORTED_MAPPING")
    return chr(96) + name + chr(96)


def _column(alias, key):
    return f"{alias}.{_quoted(key)}"


def _table(relation, alias):
    return f"{_quoted(relation.database)}.{_quoted(relation.table)} {alias}"


def _iri_pattern(item, alias, prefix):
    stem = item.template.partition("{")[0]
    labels = [f"{prefix}{index}" for index in range(len(item.keys))]
    template = "/".join("{" + label + "}" for label in labels)
    return f"<{stem}{template}>", [
        f"{_column(alias, key)} AS {label}" for key, label in zip(item.keys, labels, strict=True)
    ]


def _assertion(item, classes, relations):
    subject = item if isinstance(item, ClassItem) else classes[item.subject]
    root = item.via if isinstance(item, ObjectItem) else subject.resource_id
    source = _table(relations[root], "src")
    left_alias, right_alias = "src", "src"
    if isinstance(item, ObjectItem):
        target = classes[item.object]
        aliases = []
        for endpoint, via_keys, alias in ((subject, item.subject_columns, "lhs"),
                                          (target, item.object_columns, "rhs")):
            if (root, via_keys) == (endpoint.resource_id, endpoint.keys):
                aliases.append("src")
                continue
            pairs = [(_column("src", via), _column(alias, key))
                     for via, key in zip(via_keys, endpoint.keys, strict=True)]
            columns = dict(relations[endpoint.resource_id].columns)
            equalities = [f"{left} = {right}" for left, right in pairs]
            equalities.extend(f"CAST({left} AS BINARY) = CAST({right} AS BINARY)"
                              for (left, right), key in zip(pairs, endpoint.keys, strict=True)
                              if columns[key] == "string")
            source += f" JOIN {_table(relations[endpoint.resource_id], alias)} ON " + " AND ".join(equalities)
            aliases.append(alias)
        left_alias, right_alias = aliases
    left_iri, projections = _iri_pattern(subject, left_alias, "skey")
    filters = [f"{_column(left_alias, key)} IS NOT NULL" for key in subject.keys]
    if isinstance(item, ClassItem):
        triple = f"{left_iri} a <{item.iri}>"
    elif isinstance(item, DataItem):
        value = _column("src", item.column)
        filters.append(f"{value} IS NOT NULL")
        if item.equals is not None:
            column, literal = item.equals
            filters.append(f"{_column('src', column)} = '{literal}'")
        if item.conversion == "INT01_BOOLEAN":
            filters.append(f"{value} IN (0, 1)")
            value = f"CASE WHEN {value} = 1 THEN 'true' ELSE 'false' END"
        projections.append(f"{value} AS scalar_value")
        triple = f"{left_iri} <{item.iri}> {{scalar_value}}^^xsd:{item.datatype}"
    else:
        right_iri, columns = _iri_pattern(target, right_alias, "okey")
        projections.extend(columns)
        filters.extend(f"{_column(right_alias, key)} IS NOT NULL" for key in target.keys)
        triple = f"{left_iri} <{item.iri}> {right_iri}"
    sql = f"SELECT {', '.join(projections)} FROM {source} WHERE {' AND '.join(filters)}"
    return f"mappingId\t{item.item_id}\ntarget\t\t{triple} .\nsource\t\t{sql}"


class _PackageGraph(Graph):
    def __init__(self):
        super().__init__()
        self._nodes = {}
        self._next_node = 0

    def member(self, name, content, base):
        self._nodes.clear()
        self.parse(data=content.decode("utf-8-sig"), publicID=base + name, format="turtle")

    def _node(self, node):
        if not isinstance(node, BNode):
            return node
        if node not in self._nodes:
            self._nodes[node] = BNode(f"b{self._next_node}")
            self._next_node += 1
        return self._nodes[node]

    def add(self, triple):
        return super().add(tuple(self._node(node) for node in triple))


def _ontology(observation):
    deps = observation.dependencies
    base = f"https://b1.invalid/{deps.model_domain}/{deps.model_id}/"
    graph = _PackageGraph()
    for name, content, _ in sorted(observation.derivation.members):
        graph.member(name, content, base)
    if any(graph.triples((None, OWL.imports, None))):
        raise C2Error("ONTOLOGY_IMPORT_UNSUPPORTED")
    # N-Triples is a Turtle subset. Resolve package-relative IRIs using the B1 base.
    return ("\n".join(sorted(" ".join(term.n3() for term in triple) + " ." for triple in graph)) + "\n").encode()


def compile_config(observation, revision):
    try:
        return _compile(observation, revision)
    except C2Error:
        raise
    except Exception:
        raise C2Error("OBDA_GENERATION_FAILED") from None


def _compile(observation, revision):
    deps, data = observation.dependencies, observation.derivation
    items = sorted(data.snapshot.candidate.items, key=lambda item: item.item_id)
    classes = {item.item_id: item for item in items if isinstance(item, ClassItem)}
    relations = {row.resource_id: row for row in data.relations}
    if not classes or len({item.item_id for item in items}) != len(items):
        raise C2Error("UNSUPPORTED_MAPPING")
    terms = tuple(QueryTerm(
        item=item.item_id, iri=item.iri, predicate_kind=item.kind,
        subject=item.item_id if isinstance(item, ClassItem) else item.subject,
        target=item.object if isinstance(item, ObjectItem) else None,
    ) for item in items)
    obda = ("[PrefixDeclaration]\nxsd:\thttp://www.w3.org/2001/XMLSchema#\n\n"
            "[MappingDeclaration] @collection [[\n"
            + "\n\n".join(_assertion(item, classes, relations) for item in items) + "\n]]\n")
    ontology = _ontology(observation)
    obda_hash = sha256(obda.encode()).hexdigest()
    ontology_hash = sha256(ontology).hexdigest()
    checksum = digest((deps.model_dump(mode="json"), GENERATOR, obda_hash, ontology_hash,
                       [term.model_dump(mode="json") for term in terms]))
    return Configuration(ref=ConfigRef(key=deps.key, revision=revision, digest=checksum),
                         dependencies=deps, generator=GENERATOR, obda_digest=obda_hash,
                         ontology_digest=ontology_hash, terms=terms, obda=obda, ontology=ontology)
