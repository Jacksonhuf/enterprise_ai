"""Position-aware B1 references over explicit declarations, with no path inference."""

import re
from typing import Literal

from pydantic import Field, model_validator

from .b1_browser import PackageSelector, _matches, _name
from .b1_model import B1Error
from .b2_model import B1Reference
from .workbench_input import Input


class Step(Input):
    relation: B1Reference
    direction: Literal["OUTGOING", "INCOMING"]
    target: B1Reference


class ReferencePath(PackageSelector):
    start: B1Reference | None = None
    position: Literal["subject", "reference", "relation", "measure", "time", "dimension", "condition"]
    expected_type: Literal["integer", "decimal", "number", "string", "boolean", "date", "dateTime", "time"] | None = None
    multiplicity: Literal["SINGLE", "COLLECTION"] | None = None
    peers: list[PackageSelector] = Field(default_factory=list, max_length=31)
    steps: list[Step] = Field(default_factory=list, max_length=8)

    def package(self):
        return PackageSelector(domain=self.domain, model=self.model, version=self.version, digest=self.digest)

    @model_validator(mode="after")
    def scope(self):
        if (any(p.domain == self.domain for p in self.peers)
                or len({p.key() for p in self.peers}) != len(self.peers)
                or self.steps and (not self.start or self.position == "subject")
                or self.position in ("subject", "relation") and self.expected_type):
            raise ValueError("Invalid reference scope")
        return self


class Candidates(ReferencePath):
    kind: Literal["CLASS", "OBJECT_PROPERTY", "DATATYPE_PROPERTY"] | None = None
    query: str = Field(default="", max_length=160)
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=20, ge=1, le=100)


class ValidateReference(ReferencePath):
    start: B1Reference
    field: B1Reference | None = None


_XSD = "http://www.w3.org/2001/XMLSchema#"
_OWL = "http://www.w3.org/2002/07/owl#"
_INTEGER = {"integer", "long", "int", "short", "byte", "positiveInteger", "nonNegativeInteger",
            "negativeInteger", "nonPositiveInteger", "unsignedLong", "unsignedInt", "unsignedShort", "unsignedByte"}
_NUMERIC = {"integer", "decimal", "float", "double"}
_TEMPORAL = {"date", "dateTime", "time"}
_TYPES = _NUMERIC | _TEMPORAL | {"boolean", "string"}


def _datatype(row):
    if len(row["ranges"]) != 1 or not row["ranges"][0].startswith(_XSD):
        return None
    name = row["ranges"][0][len(_XSD):]
    if name in _INTEGER:
        return "integer"
    return name if name in _TYPES else None


def _compatible(request, datatype):
    if not datatype:
        return False
    if request.position == "measure" and datatype not in _NUMERIC:
        return False
    if request.position == "time" and datatype not in _TEMPORAL:
        return False
    expected = request.expected_type
    return not expected or expected == datatype or expected == "number" and datatype in _NUMERIC


def property_bounds(prop, owners):
    """Unqualified OWL cardinality shared by reference browsing and mapping checks."""
    low, high = 0, 1 if prop.get("functional") else None
    for owner in owners:
        for _, iri, predicate, value in owner.get("restrictions", ()):
            if iri != prop["iri"] or predicate not in (_OWL + "cardinality", _OWL + "minCardinality", _OWL + "maxCardinality"):
                continue
            # Only unqualified integer bounds apply to the whole property.
            match = re.fullmatch(r'"([0-9]{1,18})"\^\^<http://www.w3.org/2001/XMLSchema#(\w+)>', value)
            if not match or match[2] not in _INTEGER:
                return "UNKNOWN"
            n = int(match[1])
            if predicate != _OWL + "maxCardinality":
                low = max(low, n)
            if predicate != _OWL + "minCardinality":
                high = min(high, n) if high is not None else n
    if high is not None and low > high:
        return "CONFLICT"
    if high == 0:
        return "FORBIDDEN"
    if high == 1:
        return "SINGLE"
    return "MULTIPLE" if low > 1 or high is not None else "UNKNOWN"


def _summary(request, bounds, issues):
    card = next((c for c in ("CONFLICT", "FORBIDDEN", "MULTIPLE", "UNKNOWN") if c in bounds), "SINGLE")
    scalar = request.multiplicity == "SINGLE" or (
        not request.multiplicity and request.position not in ("reference", "relation", "subject"))
    if card in ("CONFLICT", "FORBIDDEN") or scalar and card != "SINGLE":
        issues.append(card + "_CARDINALITY")
    return dict(valid=not issues, issues=issues, cardinality=card, bounds=bounds)


def reference_view(request, packages, entities, bindings, visible):
    root = next(iter(packages))
    allowed = {}

    def target(uid, iri, kind="CLASS"):
        row = entities.get(uid, {}).get(iri)
        if not row or kind not in row["kinds"]:
            return None
        key = uid, iri, kind
        if key not in allowed:
            ref = B1Reference(**packages[uid].model_dump(), iri=iri, kind=kind)
            allowed[key] = ref if visible(ref) else None
        return allowed[key]

    def owners(uid, center):
        row = entities[uid][center]
        return [row] + [entities[uid][p] for p in row["superclasses"] if target(uid, p)]

    def edge_bound(step, prop, classes, other):
        if step.direction == "OUTGOING":
            return property_bounds(prop, classes)
        # A forbidden forward property cannot be traversed in reverse either.
        forward = property_bounds(prop, owners(other, step.target.iri))
        if forward in ("FORBIDDEN", "CONFLICT"):
            return forward
        return "SINGLE" if prop.get("inverse_functional") else "UNKNOWN"

    def edges(uid, scope, selected=None):
        for source_id, rows in entities.items():
            options = (rows.get(selected.relation.iri),) if selected else rows.values()
            for prop in options:
                if (not prop or "OBJECT_PROPERTY" not in prop["kinds"] or len(prop["domains"]) != 1
                        or len(prop["ranges"]) != 1):
                    continue
                source, dest = prop["domains"][0], prop["ranges"][0]
                dest_id = bindings.get((source_id, source, prop["iri"], dest), source_id)
                forward = source_id == uid and source in scope
                backward = dest_id == uid and dest in scope
                if not forward and not backward:
                    continue
                relation = target(source_id, prop["iri"], "OBJECT_PROPERTY")
                origin, end = target(source_id, source), target(dest_id, dest)
                if not (relation and origin and end):
                    continue
                if forward:
                    yield Step(relation=relation, direction="OUTGOING", target=end), dest_id, prop
                if backward:
                    yield Step(relation=relation, direction="INCOMING", target=origin), source_id, prop

    def show_field(prop):
        if request.position == "reference" and not request.expected_type:
            return True
        return _compatible(request, _datatype(prop))

    def page(items):
        items.sort(key=lambda entry: entry[0])
        return dict(total=len(items), offset=request.offset, limit=request.limit,
                    items=[value for _, value in items[request.offset:request.offset + request.limit]])

    if not request.start:
        if request.kind not in (None, "CLASS"):
            raise B1Error("INVALID_REQUEST")
        query = request.query.strip().casefold()
        # The first panel also finds classes via their visible, compatible fields.
        matching_domains = set()
        if query and request.position not in ("subject", "relation"):
            for prop in entities[root].values():
                if ("DATATYPE_PROPERTY" in prop["kinds"] and len(prop["domains"]) == 1
                        and _matches(prop, query) and target(root, prop["iri"], "DATATYPE_PROPERTY")
                        and show_field(prop)):
                    matching_domains.add(prop["domains"][0])
        return page([(iri, dict(name=_name(row), target=ref.model_dump())) for iri, row in entities[root].items()
                     if (iri in matching_domains or _matches(row, query)) and (ref := target(root, iri))])
    if target(root, request.start.iri) != request.start:
        raise B1Error("UNRESOLVED_REFERENCE")
    uid, center, bounds = root, request.start.iri, []
    for step in request.steps:
        classes = owners(uid, center)
        scope = {row["iri"] for row in classes}
        match = next(((other, prop) for option, other, prop in edges(uid, scope, step) if option == step), None)
        if not match:
            raise B1Error("UNRESOLVED_REFERENCE")
        uid, prop = match
        bounds.append(edge_bound(step, prop, classes, uid))
        center = step.target.iri

    classes = owners(uid, center)
    scope = {row["iri"] for row in classes}

    def field_info(prop):
        datatype = _datatype(prop)
        issues = []
        if not datatype:
            issues.append("UNKNOWN_TYPE")
        elif not _compatible(request, datatype):
            issues.append("TYPE_MISMATCH")
        return dict(datatype=datatype, **_summary(request, bounds + [property_bounds(prop, classes)], issues))

    def field_ref(prop):
        if (prop and request.position not in ("subject", "relation")
                and prop["domains"] and set(prop["domains"]) <= scope):
            return target(uid, prop["iri"], "DATATYPE_PROPERTY")

    if isinstance(request, ValidateReference):
        if request.field:
            prop = entities[uid].get(request.field.iri)
            if field_ref(prop) != request.field:
                raise B1Error("UNRESOLVED_REFERENCE")
            return field_info(prop)
        if (request.expected_type or request.position not in ("subject", "reference", "relation")
                or request.position == "relation" and not request.steps):
            raise B1Error("UNRESOLVED_REFERENCE")
        return _summary(request, bounds, [])

    items = []
    query = request.query.strip().casefold()
    if request.kind == "CLASS":
        raise B1Error("INVALID_REQUEST")
    if request.kind != "DATATYPE_PROPERTY" and request.position != "subject" and len(request.steps) < 8:
        for step, other, prop in edges(uid, scope):
            node = entities[other][step.target.iri]
            if _matches(prop, query) or _matches(node, query):
                card = edge_bound(step, prop, classes, other)
                items.append(((prop["iri"], step.direction, other),
                              dict(name=_name(prop), target_name=_name(node), step=step.model_dump(),
                                   **_summary(request, bounds + [card], []))))
    if request.kind == "OBJECT_PROPERTY":
        return page(items)
    for prop in entities[uid].values():
        if not _matches(prop, query) or "DATATYPE_PROPERTY" not in prop["kinds"]:
            continue
        if show_field(prop) and (field := field_ref(prop)):
            items.append(((prop["iri"], "", uid), dict(name=_name(prop), field=field.model_dump(), **field_info(prop))))
    return page(items)
