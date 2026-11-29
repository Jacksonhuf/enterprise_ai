"""Strict JSON Schema validation for the frozen F/G contract documents."""
from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012


def contract_validator(spec: dict[str, Any], schema_name: str) -> Draft202012Validator:
    """Compile one OpenAPI component with its local references intact."""
    schemas = spec.get("components", {}).get("schemas", {})
    if not isinstance(schemas, dict) or schema_name not in schemas:
        raise ValueError(f"Unknown contract schema: {schema_name}")
    canonical = json.dumps(
        spec,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    resource_spec = deepcopy(spec)
    uri = resource_spec.get("$id")
    if not isinstance(uri, str) or not uri:
        uri = "urn:cognara:contract:" + hashlib.sha256(canonical).hexdigest()[:24]
        resource_spec["$id"] = uri
    registry = Registry().with_resource(
        uri,
        Resource.from_contents(resource_spec, default_specification=DRAFT202012),
    )
    return Draft202012Validator(
        {"$ref": f"{uri}#/components/schemas/{schema_name}"},
        registry=registry,
        format_checker=FormatChecker(),
    )
