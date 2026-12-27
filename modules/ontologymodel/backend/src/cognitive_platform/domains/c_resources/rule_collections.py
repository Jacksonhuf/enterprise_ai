"""Trusted assembly of controlled C1/C2 results. No HTTP row input."""

from copy import deepcopy
from hashlib import sha256
import json
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from cognitive_platform.shared.errors import AuthorizationDenied


Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
Name = Annotated[str, Field(min_length=1, max_length=512)]


class Coverage(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    source_ref: Name
    snapshot: Digest
    context: Digest
    content: Digest
    count: int = Field(ge=0, le=4096)
    keys: dict[Name, list[Name]] = Field(min_length=1, max_length=64)
    parameters: dict[Name, str | int | bool] = Field(max_length=16)


def digest(rows):
    data = json.dumps(rows, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return sha256(data.encode()).hexdigest()


def approved(reader, evidence, form, dependencies):
    """Source owner attests active mappings, common scope, key sets and completeness."""
    try:
        result = Coverage.model_validate(reader.plan(evidence, form, dependencies))
        if any(not keys or len(keys) > 8 or len(keys) != len(set(keys)) for keys in result.keys.values()):
            raise AuthorizationDenied()
        if form.subject.iri not in result.keys or not result.parameters.keys() <= {i.name for i in form.inputs}:
            raise AuthorizationDenied()
        return result.model_dump()
    except ValueError:
        raise AuthorizationDenied() from None


def verified(reader, evidence, binding, call_id):
    """The configured reader owns actual G scope checks and durable source receipts."""
    result = reader.read(evidence, deepcopy(binding), call_id)
    if not isinstance(result, dict):
        raise AuthorizationDenied()
    rows = result.get("rows")
    if (result.get("complete") is not True or result.get("call_id") != call_id
            or result.get("binding_digest") != digest(binding)
            or not isinstance(rows, list) or len(rows) != binding["count"]
            or not isinstance(result.get("evidence_ref"), str) or not 1 <= len(result["evidence_ref"]) <= 192
            or digest(rows) != binding["content"]):
        raise AuthorizationDenied()
    return rows, result["evidence_ref"]
