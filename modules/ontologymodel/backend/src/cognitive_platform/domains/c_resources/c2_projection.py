"""Bounded display projections composed exclusively of authorized C2 reads."""

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from operator import eq, ge, gt, le, lt, ne
from time import monotonic
from typing import Literal

from pydantic import Field

from .c2_model import C2Error, IRI, Query, Record, Token, digest


class Column(Record):
    name: Token
    path: list[str] = Field(min_length=1, max_length=4)


class Filter(Record):
    property: Token
    operator: Literal["eq", "ne", "lt", "le", "gt", "ge", "in"]
    value: str | int | bool | list[str | int | bool]


class Projection(Record):
    object_item: str = Field(min_length=1, max_length=1024)
    subject: IRI | None = None
    select: list[Column] = Field(min_length=1, max_length=12)
    filters: list[Filter] = Field(default_factory=list, max_length=16)
    operation: Literal["LIST", "COUNT"] = "LIST"
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=100, ge=1, le=1000)
    descending: bool = False


def _require(condition, code="QUERY_SHAPE_UNSUPPORTED"):
    if not condition:
        raise C2Error(code)


def _type(value, datatype):
    _require(len(str(value)) <= 1024)
    if datatype == "boolean":
        _require(type(value) is bool or value in ("true", "false", "1", "0"))
        return value in (True, "true", "1")
    if datatype in ("decimal", "integer", "int", "long", "short", "nonNegativeInteger"):
        _require(type(value) in (str, int))
        number = Decimal(value)
        _require(number.is_finite() and (datatype == "decimal" or number == number.to_integral_value()))
        return number
    _require(type(value) is str)
    if datatype == "date":
        return date.fromisoformat(value)
    if datatype == "dateTime":
        return datetime.fromisoformat(value)
    _require(datatype in ("string", "uri"))
    return value


def _matches(term, test):
    if term is None:
        return False
    prefix = "http://www.w3.org/2001/XMLSchema#"
    _require(not term.language and (not term.datatype or term.datatype.startswith(prefix)))
    datatype = (term.datatype or ("uri" if term.type == "uri" else "string")).removeprefix(prefix)
    if datatype in ("boolean", "uri"):
        _require(test.operator in ("eq", "ne", "in"))
    try:
        actual = _type(term.value, datatype)
        if test.operator == "in":
            return actual in [_type(v, datatype) for v in test.value]
        return dict(eq=eq, ne=ne, lt=lt, le=le, gt=gt, ge=ge)[test.operator](actual, _type(test.value, datatype))
    except (TypeError, ValueError, InvalidOperation):
        raise C2Error("QUERY_SHAPE_UNSUPPORTED") from None


def project(config, spec, limits, read, timeout):
    """Read each distinct edge once. Never zip rows by position or aggregate partial pages."""
    started = monotonic()
    names = [c.name for c in spec.select]
    _require(len(set(names)) == len(names) and "subject" not in names and spec.offset <= limits.max_offset)
    _require(spec.operation != "COUNT" or not (spec.descending or spec.offset))
    for test in spec.filters:
        _require(test.property in names and (test.operator == "in") == isinstance(test.value, list))
        if isinstance(test.value, list):
            _require(1 <= len(test.value) <= 100)

    def find(key, parent=None):
        fields = [t for t in config.terms if key in (t.item, t.iri) and
                  (t.predicate_kind == "CLASS" if parent is None else
                   t.predicate_kind != "CLASS" and t.subject == parent)]
        _require(len(fields) == 1, "QUERY_TERM_UNSUPPORTED")
        return fields[0]

    root = find(spec.object_item).item
    plans = {}
    for column in spec.select:
        current = root
        steps = []
        for name in column.path:
            _require(current is not None)
            term = find(name, current)
            steps.append((current, term.item))
            current = term.target
        plans[column.name] = steps
    _require(len({step for path in plans.values() for step in path}) <= 16, "PAGE_LIMIT")
    receipts, cache = [], {}

    def fetch(obj, field=None, required=()):
        if (obj, field) not in cache:
            _require(monotonic() - started < timeout, "QUERY_TIMEOUT")
            request = Query(object_item=obj, field_item=field, subject=spec.subject if field is None else None)
            result, allowed = read(request, len(receipts))
            _require(not result.has_more, "PAGE_LIMIT")
            receipts.append(dict(call_id=result.call_id, scope_ref=result.scope_ref,
                                 query_digest=result.submitted_sparql_digest))
            values = {}
            for row in result.rows:
                key = row["subject"].value
                _require(key not in values, "AMBIGUOUS_CARDINALITY")
                values[key] = row.get("value")
            cache[obj, field] = values, allowed
        values, allowed = cache[obj, field]
        _require(set(required).issubset(allowed), "QUERY_DENIED")
        return values

    roots = fetch(root)
    for steps in plans.values():
        required = set(roots)
        for step in steps:
            values = fetch(*step, required=required)
            required = {values[k].value for k in required if k in values}
    rows = []
    for key in sorted(roots, reverse=spec.descending):
        values = {}
        for name, steps in plans.items():
            identity = key
            for step in steps:
                term = cache[step][0].get(identity)
                if term is None:
                    break
                identity = term.value
            values[name] = term
        if all([_matches(values[f.property], f) for f in spec.filters]):
            rows.append(dict(subject=key, **{n: v.value if v else None for n, v in values.items()}))
    _require(monotonic() - started < timeout, "QUERY_TIMEOUT")
    count = spec.operation == "COUNT"
    end = spec.offset + spec.limit
    return dict(rows=[{"count": str(len(rows))}] if count else rows[spec.offset:end],
                columns=["count"] if count else ["subject", *names],
                has_more=not count and len(rows) > end, reads=receipts,
                scope_ref=digest([r["scope_ref"] for r in receipts]))
