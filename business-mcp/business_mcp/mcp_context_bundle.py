"""Standalone wire schemas for the governed A4 consumer context bundle.

The broker is deployed independently of ABC. Mirror the v1 wire projection,
without importing ABC's application services or filling in any business data.
"""

import json
import re
from datetime import datetime

from jsonschema import Draft202012Validator, FormatChecker, validators


TOOL = "get_business_context_bundle"
REVISION = "a4.context-bundle.consumer.v1"
MAX_REQUEST_BYTES = 32_768
MAX_RESPONSE_BYTES = 196_608
DEFAULT_SECONDS = 15
MAX_UNITS = 24
MAX_RELATIONS = 64


def record(required, optional=None):
    return {"type": "object", "properties": {**required, **(optional or {})},
            "required": list(required), "additionalProperties": False}


def array(items, maximum=None, minimum=0):
    schema = {"type": "array", "items": items, "minItems": minimum}
    return schema if maximum is None else {**schema, "maxItems": maximum}


def integer(minimum, maximum):
    return {"type": "integer", "minimum": minimum, "maximum": maximum}


def string(pattern=None, max_length=None):
    schema = {"type": "string"}
    if pattern is not None:
        schema["pattern"] = pattern + r"(?![\s\S])"
    if max_length is not None:
        schema["maxLength"] = max_length
    return schema


def one_of(*values):
    return {"enum": list(values)}


def nullable(schema):
    return {"anyOf": [schema, {"type": "null"}]}


TEXT = string()
TEXTS = array(TEXT)
BOOL = {"type": "boolean"}
ASSET = string(r"^[0-9a-f]{32}")
TOKEN = string(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,63}")
REFERENCE_REVISION = integer(1, 2**64 - 1)
IRI = string(r"^[A-Za-z][A-Za-z0-9+.-]*:[^\x00-\x20\x7f\s<>]+", 1024)
VIEW = {"const": "CONSUMER"}
LEVEL = one_of("SUMMARY", "STANDARD")
DEPTH = integer(0, 2)
LIMIT = one_of("SUMMARY_ONLY", "DEPENDENCY_DEPTH", "CONDITIONAL_SCOPE", "METHOD_SCOPE",
               "LOCAL_STRUCTURE", "RELATED_WINDOW", "BUDGET")
NECESSITY = one_of("REQUIRED", "OPTIONAL", "CONDITIONAL")
EXACT = {
    **record({"version": TOKEN, "digest": string(r"^[0-9a-f]{64}"),
              "activation_revision": REFERENCE_REVISION},
             {"iri": nullable(IRI), "semantic_kind": nullable(one_of("CLASS", "DATATYPE_PROPERTY", "OBJECT_PROPERTY")),
              "annotation_revision": nullable(REFERENCE_REVISION)}),
    "anyOf": [
        {"required": ["iri", "semantic_kind"], "properties": {
            "iri": {"type": "string"}, "semantic_kind": {"type": "string"}}},
        {"properties": {k: {"type": "null"} for k in ("iri", "semantic_kind", "annotation_revision")}},
    ],
}
INPUT_SCHEMA = {
    **record({"references": array(record({"asset_id": ASSET}, {
        "exact": nullable(EXACT), "steps": array(TOKEN, 12), "perspectives": array(TOKEN, 12),
    }), 8, 1)}, {"view": VIEW, "level": LEVEL, "depth": DEPTH, "include_related": BOOL,
                 "budget": record({}, {"units": integer(1, MAX_UNITS), "relations": integer(1, MAX_RELATIONS),
                                       "response_bytes": integer(1, MAX_RESPONSE_BYTES),
                                       "seconds": integer(1, DEFAULT_SECONDS)})}),
    "if": {"required": ["level"], "properties": {"level": {"const": "SUMMARY"}}},
    "then": {"properties": {"references": {"items": {"properties": {
        name: {"maxItems": 0} for name in ("steps", "perspectives")}}}}},
}


FORMAL = record({"asset_id": ASSET, "exact": EXACT})
RESOURCE = record({"asset_id": ASSET, "resource_revision": REFERENCE_REVISION,
                   "activation_revision": REFERENCE_REVISION})
REFERENCE = {"oneOf": [FORMAL, RESOURCE]}
UNIT = record({"iri": IRI, "kinds": TEXTS, **{name: array(IRI) for name in ("domains", "ranges", "superclasses")}})
SEMANTIC_CONTENT = record({
    "sections": array(record({"kind": one_of("NAME", "DESCRIPTION", "ALIAS"), "text": TEXT,
                              "language": nullable(TEXT), "source": one_of(
                                  "B1/model.label", "B1/TTL.labels", "B1/TTL.comments", "B1/annotation.name",
                                  "B1/annotation.aliases", "B1/annotation.description")})),
    "unit": nullable(UNIT),
    "local_structure": array(record({"kind": one_of("PACKAGE_MEMBER", "domains", "ranges", "superclasses"),
                                     "direction": one_of("OUTGOING", "INCOMING"), "unit": UNIT}), 8),
    "local_structure_limited": BOOL,
})
DEFINITION = {"name": TEXT, "definition": TEXT, "domain": TOKEN}
PARAMETERS = array(record({"name": TOKEN, "datatype": one_of("date", "string", "integer")}))
PERSPECTIVE = record({"id": TOKEN, "name": TEXT, "description": TEXT, "focus": TEXTS, "condition": nullable(TEXT)})
STEP = record({"id": TOKEN, "perspective": TOKEN, "order": {"type": "integer"}, "objective": TEXT, "method": TEXT,
               "description": TEXT, "necessity": NECESSITY, "condition": nullable(TEXT),
               "prerequisites": array(TOKEN), "inputs": TEXTS, "outputs": TEXTS})


def knowledge(*fields, required=None):
    return record({"name": TEXT, "domain": TOKEN, "summary": TEXT, "aliases": TEXTS, **(required or {})}, {
        "definition": nullable(TEXT),
        **{field: nullable(TEXTS) for field in ("limitations", "sources", *fields)},
    })


PROFESSIONAL = {
    "B1_MODEL": ("B1/TTL", SEMANTIC_CONTENT),
    "B2_TERM": ("B2.1/definition", record({**DEFINITION, "aliases": TEXTS})),
    "B2_METRIC": ("B2.2/definition", record({**DEFINITION, "population": TEXT, "time_basis": TEXT,
                  "dimensions": TEXTS, "conditions": TEXT, "unit": TEXT, "formula": TEXT,
                  "grain": nullable(IRI), "parameters": PARAMETERS})),
    "B2_RULE": ("B2.3/definition", record({**DEFINITION, "applicability": TEXT, "decision": TEXT,
                "outcomes": TEXT, "source_note": nullable(TEXT), "parameters": PARAMETERS})),
    "B31_EXPERIENCE": ("B3.1/definition", knowledge("background", "insights", "applicability")),
    "B32_METHOD": ("B3.2/definition", knowledge("objectives", "scenarios", "questions", "applicability", "inputs",
                   "outputs", required={"perspectives": array(PERSPECTIVE), "steps": array(STEP)})),
    "B33_JUDGMENT": ("B3.3/definition", knowledge("questions", "scenarios", "evidence_basis", "reasoning", "conclusions")),
    "B34_DECISION": ("B3.4/definition", knowledge("questions", "scenarios", "factors", "evaluation", "principles")),
    "B35_ACTION": ("B3.5/definition", knowledge("situations", "objectives", "recommendations", "constraints",
                   "implementation", "risks")),
}
CONTENT = {"roles": array(one_of("PRIMARY", "PROFESSIONAL_DEPENDENCY", "AUXILIARY_RELATED")),
           "label": TEXT, "untrusted": {"const": True}}
CONTENT_ITEM = {"oneOf": [
    record({**CONTENT, "reference": FORMAL, "asset_kind": {"const": kind}, "source": {"const": source}},
           {"description": nullable(TEXT), "content": nullable(schema)})
    for kind, (source, schema) in PROFESSIONAL.items()
] + [record({**CONTENT, "reference": RESOURCE, "asset_kind": {"const": "C1_RESOURCE"},
             "source": {"const": "C1/registry"}, "resource_kind": one_of("RELATIONAL", "GRAPH", "DOCUMENT"),
             "supply_mode": one_of("HELD", "REFERENCED")})]}
RELATION = {"source": REFERENCE, "target": REFERENCE, "included": BOOL}
RELATION_ITEM = {"oneOf": [
    record({**RELATION, "kind": one_of("RELATED_TO", "SOURCE", "DEPENDS_ON"),
            "role": {"const": "AUXILIARY_RELATED"}, "authority": {"const": "A5/ordinary"}}),
    record({**RELATION, "kind": {"const": "PROFESSIONAL_REFERENCE"}, "role": {"const": "PROFESSIONAL_DEPENDENCY"},
            "authority": one_of("B2/definition", "B3.1/definition", "B3.2/definition", "B3.3/definition",
                                "B3.4/definition", "B3.5/definition"), "position": TOKEN, "purpose": TEXT,
            "necessity": NECESSITY, "untrusted": {"const": True}},
           {"selection": nullable({"const": "REFERENCE_ONLY"}), "condition": nullable(TEXT)}),
]}
OUTPUT_SCHEMA = record({
    "contract_revision": {"const": REVISION}, "status": {"const": "OK"}, "view": VIEW, "level": LEVEL,
    "observed_at": {"type": "string", "format": "date-time"}, "depth": DEPTH,
    "primary": array(FORMAL, 8, 1), "contents": array(CONTENT_ITEM, MAX_UNITS),
    "relations": array(RELATION_ITEM, MAX_RELATIONS), "followup": array(REFERENCE, MAX_RELATIONS),
    "completeness": one_of("COMPLETE", "LIMITED"), "limits": array(LIMIT),
    "truncated": BOOL, "warnings": array(LIMIT),
})


# ABC uses strict integers (not 1.0).
StrictValidator = validators.extend(Draft202012Validator, type_checker=Draft202012Validator.TYPE_CHECKER.redefine(
    "integer", lambda _, value: type(value) is int))
INPUT_VALIDATOR = StrictValidator(INPUT_SCHEMA)


def validate_input(arguments):
    INPUT_VALIDATOR.validate(arguments)
    raw = json.dumps({**arguments, "view": "CONSUMER"}, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    if len(raw.encode("utf-8")) > MAX_REQUEST_BYTES:
        raise ValueError("Context bundle request exceeds its byte limit")


DATETIME_FORMATS = FormatChecker()


@DATETIME_FORMATS.checks("date-time", raises=ValueError)
def _observed_at(value):
    # ABC emits datetime.isoformat() in UTC. Accept RFC3339 zone spellings
    # without relying on jsonschema's optional rfc3339-validator extra.
    if not isinstance(value, str):
        return True
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
                        r"(?:\.[0-9]+)?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])", value):
        return False
    datetime.fromisoformat(value.replace("Z", "+00:00"))
    return True


OUTPUT_VALIDATOR = StrictValidator(OUTPUT_SCHEMA, format_checker=DATETIME_FORMATS)


def validate_output(data, arguments):
    if not OUTPUT_VALIDATOR.is_valid(data):
        raise ValueError("Invalid context bundle wire shape")
    if (data["level"] != arguments.get("level", "STANDARD") or data["depth"] != arguments.get("depth", 1)
            or len(data["contents"]) > arguments.get("budget", {}).get("units", MAX_UNITS)
            or len(data["relations"]) > arguments.get("budget", {}).get("relations", MAX_RELATIONS)):
        raise ValueError("Context bundle does not match the request")

    def selector(ref):
        return {k: v for k, v in (ref.get("exact") or {}).items() if v is not None}

    # A4 deduplicates equivalent primary references while preserving order.
    # Match each distinct request against that list, without rewriting A4 pins.
    primary = data["primary"]
    seen = []
    for ref in arguments["references"]:
        exact = selector(ref)
        matches = [row for row in primary if row["asset_id"] == ref["asset_id"]
                   and (selector(row) == exact if exact else "iri" not in selector(row))]
        if len(matches) != 1:
            raise ValueError("Mismatched context bundle references")
        if matches[0] not in seen:
            seen.append(matches[0])
    if seen != primary or [row["reference"] for row in data["contents"] if "PRIMARY" in row["roles"]] != primary:
        raise ValueError("Mismatched context bundle primary content")

    if data["level"] == "SUMMARY" and (data["relations"] or data["followup"] or any(
            row["asset_kind"] == "C1_RESOURCE" or row.get("content") is not None for row in data["contents"])):
        raise ValueError("Unexpected details in summary context bundle")
