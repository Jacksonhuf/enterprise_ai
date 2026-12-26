"""Bounded, correlated set queries over the terms of one active C2 configuration."""
from __future__ import annotations

from decimal import InvalidOperation
from time import monotonic
from typing import Annotated, Literal

from pydantic import Field

from .c2_model import C2Error, IRI, Query, Record, Token, digest, result_context_digest
from .c2_projection import _matches, _require, _type


Key = Token | IRI
Path = Annotated[list[Key], Field(min_length=1, max_length=4)]


class Test(Record):
    op: Literal["TEST"]
    property: Key
    operator: Literal["eq", "ne", "lt", "le", "gt", "ge", "in"]
    value: str | int | bool | list[str | int | bool]


class Group(Record):
    op: Literal["AND", "OR"]
    conditions: list[Condition] = Field(min_length=1, max_length=16)


class Related(Record):
    op: Literal["EXISTS", "NOT_EXISTS"]
    path: Path
    where: Condition | None = None
    name: Token | None = None


Condition = Annotated[Test | Group | Related, Field(discriminator="op")]


class Expansion(Record):
    path: Path
    mode: Literal["MATCHED", "ALL"]
    match: Token | None = None


class Output(Record):
    name: Token
    property: Key
    at: int = Field(default=0, ge=0, le=4)


class SetQuery(Record):
    query_version: int = Field(ge=2, le=2)
    object_item: Key
    subject: IRI | None = None
    where: Condition | None = None
    select: list[Output] = Field(default_factory=list, max_length=12)
    expand: Expansion | None = None
    operation: Literal["LIST", "COUNT"] = "LIST"
    limit: int = Field(default=100, ge=1, le=1000)
    cursor: str | None = Field(default=None, pattern=r"^[1-9][0-9]{0,18}\.[a-f0-9]{64}$")
    descending: bool = False


def _plan(config, spec, types):
    """Bind every branch before the first read, including empty and disjunctive branches."""
    def resolve(key, kind, owner=None):
        found = [t for t in config.terms if key in (t.item, t.iri) and t.predicate_kind == kind
                 and (owner is None or t.subject == owner)]
        _require(len(found) == 1, "QUERY_TERM_UNSUPPORTED")
        term = found[0]
        terms[term.item] = term
        return term

    def path(owner, keys):
        steps = []
        for key in keys:
            term = resolve(key, "OBJECT_PROPERTY", owner)
            _require(term.target is not None, "QUERY_TERM_UNSUPPORTED")
            steps.append(term)
            owner = term.target
        return steps

    def condition(node, owner, hops=0, depth=0, required=True):
        nonlocal nodes, negative
        nodes += 1
        _require(nodes <= 32 and depth <= 8, "PAGE_LIMIT")
        if isinstance(node, Group):
            return node.op, [condition(c, owner, hops, depth + 1, required and node.op == "AND")
                             for c in node.conditions]
        if isinstance(node, Test):
            term = resolve(node.property, "DATA_PROPERTY", owner)
            many = isinstance(node.value, list)
            values = node.value if many else [node.value]
            _require((node.operator == "in") == many and 1 <= len(values) <= 100)
            datatype = types.get(term.item)
            _require(datatype != "boolean" or node.operator in ("eq", "ne", "in"))
            try:
                for value in values:
                    _type(value, datatype)
            except (ValueError, InvalidOperation, TypeError):
                raise C2Error("QUERY_SHAPE_UNSUPPORTED") from None
            return node.op, (term.item, node)
        _require(hops + len(node.path) <= 4, "PAGE_LIMIT")
        steps = path(owner, node.path)
        if node.name:
            _require(required and node.op == "EXISTS" and node.name not in named)
            named[node.name] = steps
        negative |= node.op == "NOT_EXISTS"
        child = condition(node.where, steps[-1].target, hops + len(steps), depth + 1, False) if node.where else None
        return node.op, (steps, node.name, child)

    terms, named, nodes, negative = {}, {}, 0, False
    root = resolve(spec.object_item, "CLASS").item
    where = condition(spec.where, root) if spec.where else None
    expand = spec.expand
    steps = path(root, expand.path) if expand else []
    if expand:
        _require((expand.mode == "MATCHED" and named.get(expand.match) == steps)
                 or (expand.mode == "ALL" and expand.match is None))
    _require(spec.operation != "COUNT" or not (expand or spec.cursor or spec.descending))
    owners = [root, *(step.target for step in steps)]
    columns = ["subject", *(f"related_{i}" for i in range(1, len(owners)))]
    outputs = {}
    for col in spec.select:
        _require(col.at < len(owners) and col.name not in columns and col.name not in outputs)
        outputs[col.name] = (col.at, resolve(col.property, "DATA_PROPERTY", owners[col.at]).item)
    _require(len(terms) <= 17, "PAGE_LIMIT")
    return root, terms, where, negative, steps, columns, outputs


def query_sets(config, spec, types, limits, grant, fetch, deadline):
    root, terms, where, negative, steps, columns, outputs = _plan(config, spec, types)
    scopes = {}
    for index, (item, term) in enumerate(terms.items()):
        query = Query(object_item=term.subject, field_item=None if item == root else item,
                      subject=spec.subject if item == root else None)
        scopes[item] = grant(query, index)
    batches = {scope.batch_ref for scope in scopes.values()}
    complete = len(batches) == 1 and None not in batches and all(s.coverage_ref for s in scopes.values())
    _require(not negative or complete, "COVERAGE_REQUIRED")
    _require(len(batches - {None}) <= 1, "COVERAGE_REQUIRED")

    data, allowed, receipts, snapshots = {}, {}, [], []
    for item, scope in scopes.items():
        _require(monotonic() < deadline, "QUERY_TIMEOUT")
        result = fetch(scope)
        _require(not result.has_more, "PAGE_LIMIT")
        allowed[item] = set(scope.subjects)
        values = data[item] = {}
        for row in result.rows:
            key = row["subject"].value
            value = row.get("value")
            if terms[item].target:
                values.setdefault(key, set()).add(value.value)
            else:
                _require(key not in values or values[key] == value, "AMBIGUOUS_CARDINALITY")
                if value is not None:
                    datatype = value.datatype or "http://www.w3.org/2001/XMLSchema#string"
                    _require(not value.language and datatype == "http://www.w3.org/2001/XMLSchema#" + types[item],
                             "QUERY_SHAPE_UNSUPPORTED")
                values[key] = value
        receipts.append(dict(call_id=result.call_id, scope_ref=scope.scope_ref,
                             query_digest=result.submitted_sparql_digest))
        snapshots.append(digest([scope.scope_ref, sorted(scope.subjects), sorted(scope.objects),
                                 scope.batch_ref, scope.coverage_ref,
                                 sorted(digest({k: v.model_dump() for k, v in r.items()}) for r in result.rows)]))

    def routes(keys, path):
        rows = [(key,) for key in keys]
        for edge in path:
            following = []
            for route in rows:
                _require(route[-1] in allowed[edge.item], "QUERY_DENIED")
                for target in data[edge.item].get(route[-1], ()):
                    _require(len(following) < limits.rows, "PAGE_LIMIT")
                    following.append((*route, target))
            rows = following
        return rows

    matched = {}

    def evaluate(keys, clause, need_known=False):
        if not clause:
            return keys
        op, args = clause
        if op in ("AND", "OR"):
            combine = set.intersection if op == "AND" else set.union
            return combine(*(evaluate(keys, part, need_known) for part in args))
        if op == "TEST":
            field, test = args
            _require(keys <= allowed[field], "QUERY_DENIED")
            _require(not need_known or keys <= data[field].keys(), "COVERAGE_REQUIRED")
            return {key for key in keys if _matches(data[field].get(key), test)}
        path, name, child = args
        paths = routes(keys, path)
        hits = evaluate({row[-1] for row in paths}, child, need_known or op == "NOT_EXISTS")
        found = {row[0] for row in paths if row[-1] in hits}
        if name and spec.expand and spec.expand.match == name:
            matched[name] = [row for row in paths if row[-1] in hits]
        return keys - found if op == "NOT_EXISTS" else found

    roots = evaluate(set(data[root]), where)
    if spec.expand and spec.expand.mode == "MATCHED":
        rows = [row for row in matched[spec.expand.match] if row[0] in roots]
    else:
        rows = routes(roots, steps)
    for at, field in outputs.values():
        _require(all(r[at] in allowed[field] for r in rows), "QUERY_DENIED")
    rows.sort(reverse=spec.descending)
    count = spec.operation == "COUNT"
    identity = result_context_digest(scopes[root].context)
    fingerprint = digest([identity, config.ref.model_dump(), spec.model_dump(exclude={"cursor"}), snapshots])

    def cursor(offset):
        return f"{offset}." + digest([fingerprint, offset])

    offset = int(spec.cursor.split(".")[0]) if spec.cursor else 0
    if spec.cursor:
        _require(spec.cursor == cursor(offset) and offset < len(rows), "CURSOR_STALE")
    end = offset + min(spec.limit, limits.rows)
    more = not count and end < len(rows)
    _require(offset <= limits.max_offset and (not more or end <= limits.max_offset), "PAGE_LIMIT")
    output = []
    for row in rows[offset:end] if not count else ():
        record = dict(zip(columns, row, strict=True))
        for name, (at, field) in outputs.items():
            value = data[field].get(row[at])
            record[name] = value.value if value else None
        output.append(record)
    _require(monotonic() < deadline, "QUERY_TIMEOUT")
    page = dict(query_version=2, grain="PATH" if steps else "SUBJECT", total=len(rows),
                coverage="COMPLETE" if complete else "AUTHORIZED_ONLY",
                batch_digest=digest(scopes[root].batch_ref) if complete else None,
                coverage_digest=digest([s.coverage_ref for s in scopes.values()]) if complete else None,
                next_cursor=cursor(end) if more else None)
    return dict(rows=[{"count": str(len(rows))}] if count else output, page=page,
                columns=["count"] if count else [*columns, *outputs], has_more=more, reads=receipts,
                scope_ref=digest([r["scope_ref"] for r in receipts]))
