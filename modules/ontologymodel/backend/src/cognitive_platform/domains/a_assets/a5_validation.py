"""Validate A5 declarations without reading source data or inferring facts."""

from dataclasses import dataclass
from hashlib import sha256
import json
import re

from .a5_model import ClassItem, DataItem, Diagnostic, RelationStructure, identifier


XSD = "http://www.w3.org/2001/XMLSchema#"
_STEM = re.compile(r"(?:urn:[A-Za-z0-9][A-Za-z0-9:._-]*/|https://[A-Za-z0-9.-]+/)(?:[A-Za-z0-9_-]+/)*")
_SCALARS = frozenset(("string", "integer", "decimal", "boolean", "date", "dateTime", "time"))


@dataclass(frozen=True)
class ObservedRelationStructure(RelationStructure):
    native_digest: str


def structure_digest(relations):
    if not relations:
        return None
    canonical = []
    for row in relations.values():
        binding = (row.source_id, row.source_revision, row.resource_id, row.revision, row.database, row.table,
                   sorted(row.columns))
        if isinstance(row, ObservedRelationStructure):
            binding += (row.native_digest,)
        canonical.append(binding)
    canonical.sort()
    return sha256(json.dumps(canonical, separators=(",", ":")).encode()).hexdigest()


def structure_matches(structure, ref, location):
    return (
        isinstance(structure, RelationStructure)
        and (not isinstance(structure, ObservedRelationStructure)
             or (isinstance(structure.native_digest, str) and re.fullmatch(r"[a-f0-9]{64}", structure.native_digest)))
        and (structure.source_id, structure.source_revision, structure.resource_id, structure.revision)
        == (ref.source_id, ref.source_revision, ref.resource_id, ref.revision)
        and (structure.database, structure.table) == (location["database"], location["object_name"])
        and all(identifier(value) for value in (structure.database, structure.table))
        and location.get("schema") in (None, structure.database)
        and location.get("object_type") in ("TABLE", "VIEW")
        and isinstance(structure.columns, tuple) and bool(structure.columns)
        and all(isinstance(pair, tuple) and len(pair) == 2 and identifier(pair[0])
                and (pair[1] in _SCALARS or pair[1] == "unsupported") for pair in structure.columns)
        and len({name.casefold() for name, _ in structure.columns}) == len(structure.columns)
    )


def inspect(candidate, entities, relations):
    diagnostics = []

    def add(code, item=None):
        diagnostics.append(Diagnostic(code=code, item_id=item.item_id if item else None))

    refs = {ref.resource_id for ref in candidate.resources}
    associations = {(ref.kind, ref.resource_id) for ref in candidate.associations}
    if len(refs) != len(candidate.resources):
        add("DUPLICATE_RESOURCE")
    if len(associations) != len(candidate.associations) or any(key not in refs for _, key in associations):
        add("INVALID_ASSOCIATION")
    if candidate.kind == "PROPERTY_GRAPH":
        if candidate.items:
            add("GRAPH_ITEMS_UNSUPPORTED")
        return tuple(diagnostics)
    if candidate.graph_import is not None:
        add("GRAPH_IMPORT_NOT_APPLICABLE")
    if not candidate.items:
        add("MISSING_ITEMS")

    terms = {entity["iri"]: entity for entity in entities if not entity.get("external_placeholder")}
    classes = {item.item_id: item for item in candidate.items if isinstance(item, ClassItem)}
    columns = {key: dict(relation.columns) for key, relation in relations.items()}
    ids, stems, definitions = set(), set(), set()

    def compatible(class_iri, constraints):
        lineage, pending = set(), [class_iri]
        while pending:
            parent = pending.pop()
            if parent not in lineage:
                lineage.add(parent)
                pending.extend(terms.get(parent, {}).get("superclasses", ()))
        return all(constraint in lineage or constraint == "http://www.w3.org/2002/07/owl#Thing"
                   for constraint in constraints)

    for item in candidate.items:
        if isinstance(item, ClassItem):
            definition = item.kind, item.iri, item.resource_id, item.keys, item.template
        elif isinstance(item, DataItem):
            definition = item.kind, item.iri, item.subject
        else:
            definition = item.kind, item.iri, item.subject, item.object
        if item.item_id in ids or definition in definitions:
            add("DUPLICATE_ITEM", item)
        ids.add(item.item_id)
        definitions.add(definition)
        term = terms.get(item.iri)
        required_kind = "DATATYPE_PROPERTY" if isinstance(item, DataItem) else item.kind
        if not term or required_kind not in term["kinds"]:
            add("INVALID_TERM", item)
            term = {}
        elif not isinstance(item, ClassItem) and (not term["domains"] or not term["ranges"]):
            add("UNSUPPORTED_SEMANTIC_CONSTRAINT", item)
        if isinstance(item, ClassItem):
            stem, separator, _ = item.template.partition("{")
            if (not separator or not _STEM.fullmatch(stem) or not item.template == stem +
                    "/".join(f"{{{key}}}" for key in item.keys)):
                add("INVALID_IRI_TEMPLATE", item)
            if any(stem.startswith(previous) or previous.startswith(stem) for previous in stems):
                add("AMBIGUOUS_IRI_TEMPLATE", item)
            stems.add(stem)
            if item.resource_id not in columns:
                add("INVALID_RESOURCE", item)
            elif len(set(item.keys)) != len(item.keys) or any(
                    columns[item.resource_id].get(key) not in ("string", "integer") for key in item.keys):
                add("INVALID_KEY", item)
            continue
        subject = classes.get(item.subject)
        if subject is None or subject.resource_id not in columns:
            add("INVALID_ENDPOINT", item)
            continue
        if not compatible(subject.iri, term.get("domains", ())):
            add("DOMAIN_MISMATCH", item)
        if isinstance(item, DataItem):
            source_columns = columns[subject.resource_id]
            expected = "integer" if item.conversion == "INT01_BOOLEAN" else item.datatype
            if item.column not in source_columns:
                add("MISSING_COLUMN", item)
            elif source_columns[item.column] != expected or (
                    item.conversion == "INT01_BOOLEAN" and item.datatype != "boolean"):
                add("TYPE_MISMATCH", item)
            if item.equals and source_columns.get(item.equals[0]) != "string":
                add("INVALID_FILTER", item)
            if any(value != XSD + item.datatype for value in term.get("ranges", ())):
                add("RANGE_MISMATCH", item)
            continue
        target = classes.get(item.object)
        if target is None or target.resource_id not in columns or item.via not in columns:
            add("INVALID_ENDPOINT", item)
            continue
        if not compatible(target.iri, term.get("ranges", ())):
            add("RANGE_MISMATCH", item)
        locations = [relations[key] for key in (subject.resource_id, target.resource_id, item.via)]
        if len({(location.source_id, location.database) for location in locations}) != 1:
            add("CROSS_SOURCE_JOIN", item)
        for endpoint, via_keys in ((subject, item.subject_columns), (target, item.object_columns)):
            actual = tuple(columns[item.via].get(key) for key in via_keys)
            expected = tuple(columns[endpoint.resource_id].get(key) for key in endpoint.keys)
            if len(set(via_keys)) != len(via_keys) or actual != expected or any(
                    value not in ("string", "integer") for value in actual):
                add("INVALID_JOIN_COLUMNS", item)
                break
    return tuple(diagnostics)
