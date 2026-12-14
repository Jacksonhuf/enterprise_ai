"""Bounded projection of a reviewed, single-key result through an A5-derived Ontop configuration."""

from datetime import datetime
from decimal import Decimal
import re

from .c2_model import C2Error, TermValue, digest


def _check(condition):
    if not condition:
        raise C2Error("RESULT_MISMATCH")


def fact_projection(config, mapping, resource_id, key, scope_column, scope_value):
    """Project one approved root of a multi-resource mapping without joining the other roots."""
    _check({(t.item, t.iri, t.predicate_kind) for t in config.terms}
           == {(i.item_id, i.iri, i.kind) for i in mapping.items})
    roots = [item for item in mapping.items if item.kind == "CLASS" and item.resource_id == resource_id]
    _check(len(roots) == 1)
    root = roots[0]
    fields = tuple(i for i in mapping.items if i.kind == "DATA_PROPERTY" and i.subject == root.item_id)
    _check(any(f.column == scope_column and f.datatype == "string" for f in fields))
    part = mapping.model_copy(update={"items": (root, *fields)})
    iri, query = _projection(part, key, scope_column, scope_value)
    return part, iri, query


def projection(config, mapping, result_key, batch_column, batch):
    _check({(t.item, t.iri, t.predicate_kind) for t in config.terms}
           == {(i.item_id, i.iri, i.kind) for i in mapping.items})
    return _projection(mapping, result_key, batch_column, batch)


def _projection(mapping, result_key, batch_column, batch):
    """Only trusted A5 class/data items and restricted owner keys can enter this query."""
    root, *fields = mapping.items
    _check(root.kind == "CLASS" and len(root.keys) == 1 and fields
           and all(item.kind == "DATA_PROPERTY" and item.subject == root.item_id for item in fields))
    _check(all(re.fullmatch(r"[A-Za-z0-9._-]{1,128}", text) for text in (result_key, batch)))
    names = [item.column for item in fields]
    _check(len(set(names)) == len(names) and batch_column in names and "subject" not in names
           and all(re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", n) for n in names))
    iri = root.template.replace("{" + root.keys[0] + "}", result_key)
    _check(re.fullmatch(r"https?://[A-Za-z0-9._:/-]+", iri))
    triples = " ".join(f"?subject <{item.iri}> ?{item.column} ." for item in fields)
    variables = " ".join("?" + name for name in names)
    query = (f"SELECT ?subject {variables} WHERE {{ VALUES ?subject {{ <{iri}> }} "
             f"?subject a <{root.iri}> . {triples} FILTER (?{batch_column} = \"{batch}\") }} LIMIT 2")
    return iri, query


def row_values(payload, mapping, iri):
    """Require a complete typed row. A truncated/empty/duplicate response cannot attest a value."""
    root, *fields = mapping.items
    expected = {"subject", *(f.column for f in fields)}
    _check(set(payload) == {"head", "results"} and set(payload["results"]) == {"bindings"}
           and set(payload["head"]["vars"]) == expected and len(payload["head"]["vars"]) == len(expected))
    rows = payload["results"]["bindings"]
    _check(type(rows) is list and len(rows) == 1 and set(rows[0]) == expected)
    row = rows[0]
    _check(row["subject"] == {"type": "uri", "value": iri})
    values = {root.keys[0]: iri.removeprefix(root.template.partition("{")[0])}
    for field in fields:
        term = TermValue.model_validate(row[field.column])
        _check(term.type == "literal" and term.language is None
               and (term.datatype == "http://www.w3.org/2001/XMLSchema#" + field.datatype
                    or (field.datatype == "string" and term.datatype is None)))
        values[field.column] = term.value
    return values


def verify_row(actual, expected, *, amount, instant, scale):
    """Verify all facets against the independently sealed source. Never round a different amount."""
    _check(actual.keys() == expected.keys() and type(scale) is int and 0 <= scale <= 12)
    for key, value in actual.items():
        if key == amount:
            _check(re.fullmatch(r"-?[0-9]{1,26}(?:\.[0-9]{1,12})?", value)
                   and Decimal(value) == Decimal(expected[key]))
        elif key == instant:
            _check(datetime.fromisoformat(value) == datetime.fromisoformat(expected[key]))
        else:
            _check(value == str(expected[key]))
    result = format(Decimal(actual[amount]), f".{scale}f")
    _check(result == expected[amount])
    return result


def deployment_digest(config, binding):
    return digest((binding.model_dump(mode="json"), config.obda_digest, config.ontology_digest,
                   config.dependencies.connection_digest))
