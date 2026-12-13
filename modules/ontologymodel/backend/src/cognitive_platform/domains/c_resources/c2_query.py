"""Build SPARQL exclusively from stored terms and a trusted bounded G1 grant."""

from dataclasses import dataclass

from pydantic import TypeAdapter

from .c2_model import C2Error, IRI, TermValue


_IRI = TypeAdapter(IRI)


@dataclass(frozen=True)
class CompiledQuery:
    sparql: str
    columns: tuple[str, ...]
    limit: int


def query_terms(config, query, limits):
    terms = {term.item: term for term in config.terms}
    root = terms.get(query.object_item)
    field = terms.get(query.field_item) if query.field_item else None
    if (root is None or root.predicate_kind != "CLASS"
            or query.field_item and (field is None or field.subject != root.item or field == root)):
        raise C2Error("QUERY_TERM_UNSUPPORTED")
    if query.offset > limits.max_offset or query.limit is not None and query.limit > limits.rows:
        raise C2Error("PAGE_LIMIT")
    if query.operation == "COUNT" and (field or query.offset or query.limit is not None or query.descending):
        raise C2Error("QUERY_SHAPE_UNSUPPORTED")
    return root, field


def _allowed(values, limits):
    if type(values) is not tuple or not 1 <= len(values) <= limits.scope_iris:
        raise C2Error("SCOPE_UNENFORCEABLE")
    try:
        return frozenset(_IRI.validate_python(value, strict=True) for value in values)
    except ValueError:
        raise C2Error("SCOPE_UNENFORCEABLE") from None


def _values(variable, values):
    return f"VALUES ?{variable} {{ " + " ".join(f"<{iri}>" for iri in sorted(values)) + " }"


def compile_query(config, query, scope, limits):
    root, field = query_terms(config, query, limits)
    subjects = _allowed(scope.subjects, limits)
    if query.subject is not None:
        if query.subject not in subjects:
            raise C2Error("SCOPE_UNENFORCEABLE")
        subjects = {query.subject}
    patterns = [_values("subject", subjects), f"?subject a <{root.iri}> ."]
    if field is not None:
        patterns.append(f"?subject <{field.iri}> ?value .")
        if field.target is not None:
            target = next(term for term in config.terms if term.item == field.target)
            patterns.extend((_values("value", _allowed(scope.objects, limits)), f"?value a <{target.iri}> ."))
    body = " ".join(patterns)
    if query.operation == "COUNT":
        return CompiledQuery(f"SELECT (COUNT(DISTINCT ?subject) AS ?count) WHERE {{ {body} }}", ("count",), 1)
    columns = ("subject", "value") if field else ("subject",)
    projection = " ".join(f"?{name}" for name in columns)
    direction = "DESC" if query.descending else "ASC"
    # A relationship can have several targets per subject. Scalar fields are
    # functional; ordering their typed literals also triggers an Ontop/MySQL
    # DISTINCT projection error for dateTime values.
    ordering = f"{direction}(?subject)" + (" ASC(?value)" if field and field.target else "")
    size = query.limit or limits.rows
    return CompiledQuery(
        f"SELECT DISTINCT {projection} WHERE {{ {body} }} ORDER BY {ordering} LIMIT {size + 1} "
        f"OFFSET {query.offset}", columns, size + 1,
    )


def normalize(payload, compiled, *, edge):
    try:
        if set(payload["head"]["vars"]) != set(compiled.columns):
            raise ValueError
        rows = payload["results"]["bindings"]
        if type(rows) is not list:
            raise ValueError
        if len(rows) > compiled.limit:
            raise C2Error("RESULT_LIMIT")
        result = []
        for row in rows:
            if set(row) != set(compiled.columns):
                raise ValueError
            terms = {}
            for name in compiled.columns:
                binding = dict(row[name])
                if "xml:lang" in binding:
                    binding["language"] = binding.pop("xml:lang")
                term = TermValue.model_validate(binding)
                expected = "uri" if name == "subject" or name == "value" and edge else "literal"
                if term.type != expected or term.datatype and term.language:
                    raise ValueError
                if term.type == "uri":
                    _IRI.validate_python(term.value, strict=True)
                    if term.datatype or term.language:
                        raise ValueError
                terms[name] = term
            result.append(terms)
        if compiled.columns == ("count",) and (
                len(result) != 1 or not result[0]["count"].value.isascii()
                or not result[0]["count"].value.isdecimal()
                or result[0]["count"].datatype != "http://www.w3.org/2001/XMLSchema#integer"):
            raise ValueError
        return tuple(result)
    except (KeyError, TypeError, ValueError, AttributeError):
        raise C2Error("ONTOP_RESPONSE_INVALID") from None
