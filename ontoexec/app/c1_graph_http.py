"""D2 bridge to the governed C1 graph slice on the trusted ABC host."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime
from time import monotonic
from typing import Any
from urllib.parse import urlsplit

import httpx

from .adapters_http import _request_id
from .errors import DeError


MAX_RESPONSE_BYTES = 1024 * 1024
_ASSET = re.compile(r"[0-9a-f]{32}")
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
_IRI = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*:[^\x00-\x20\x7f<>\"{}|\\^`]+")
_PROOF = re.compile(r"[0-9a-f]{64}")
_KEY_IDS = {"source_id", "resource_id", "mapping_id"}
_KEY_VERSIONS = {"source_revision", "revision", "mapping_revision", "generation"}


def _iri(value: Any) -> bool:
    if (type(value) is not str or not 1 <= len(value) <= 1024
            or not _IRI.fullmatch(value) or any(ch.isspace() for ch in value)):
        return False
    try:
        value.encode("utf-8")
        parts = urlsplit(value)
    except (ValueError, UnicodeError):
        return False
    return parts.scheme not in ("http", "https") or bool(parts.hostname)


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate C1 JSON key")
    return result


@dataclass(frozen=True)
class GraphSelector:
    start: str
    predicate: str
    direction: str
    depth: int

    @classmethod
    def parse(cls, payload: Any) -> GraphSelector:
        if (type(payload) is not dict
                or set(payload) != {"start", "predicate", "direction", "depth"}
                or not _iri(payload["start"]) or not _iri(payload["predicate"])
                or type(payload["direction"]) is not str
                or payload["direction"] not in ("OUT", "IN")
                or type(payload["depth"]) is not int or not 1 <= payload["depth"] <= 8):
            raise DeError("INVALID_REQUEST", "Expected a typed graph traversal", stage="D2")
        return cls(**payload)


def _facts(data: Any, selector: GraphSelector) -> dict[str, Any]:
    """Accept only a complete traversal with a C1 version/proof receipt."""
    if (type(data) is not dict
            or set(data) != {"key", "proof", "observed_at", "complete", "kind", "nodes", "edges"}
            or data["kind"] != "FACTS" or data["complete"] is not True
            or type(data["proof"]) is not str or not _PROOF.fullmatch(data["proof"])):
        raise ValueError("Invalid C1 graph response")
    observed = data["observed_at"]
    if (type(observed) is not str or len(observed) > 64
            or datetime.fromisoformat(observed.replace("Z", "+00:00")).utcoffset() is None):
        raise ValueError("Invalid C1 graph observation time")
    key, nodes, edges = data["key"], data["nodes"], data["edges"]
    if (type(key) is not dict or set(key) != _KEY_IDS | _KEY_VERSIONS
            or any(type(key[name]) is not str or not _ID.fullmatch(key[name]) for name in _KEY_IDS)
            or any(type(key[name]) is not int or key[name] <= 0 for name in _KEY_VERSIONS)
            or type(nodes) is not list or not 1 <= len(nodes) <= 256
            or type(edges) is not list or len(edges) > 512):
        raise ValueError("Invalid C1 graph key or slice bounds")

    node_ids = set()
    for node in nodes:
        if (type(node) is not dict or set(node) != {"iri", "label", "key", "properties"}
                or not _iri(node["iri"]) or node["iri"] in node_ids
                or type(node["label"]) is not str or not node["label"]
                or type(node["key"]) is not str or type(node["properties"]) is not dict
                or any(type(value) not in (str, int) for value in node["properties"].values())):
            raise ValueError("Invalid C1 graph node")
        node_ids.add(node["iri"])
    if selector.start not in node_ids:
        raise ValueError("Invalid C1 graph start")

    edge_ids = set()
    for edge in edges:
        if (type(edge) is not dict or set(edge) != {"iri", "start", "end", "predicate"}
                or not _iri(edge["iri"]) or edge["iri"] in edge_ids
                or not all(type(edge[k]) is str and edge[k] in node_ids for k in ("start", "end"))
                or edge["predicate"] != selector.predicate):
            raise ValueError("Invalid C1 graph edge")
        edge_ids.add(edge["iri"])

    first, second = ("start", "end") if selector.direction == "OUT" else ("end", "start")
    frontier, reached, walked = {selector.start}, {selector.start}, set()
    for _ in range(selector.depth):
        matching = [edge for edge in edges if edge[first] in frontier]
        walked.update(edge["iri"] for edge in matching)
        frontier = {edge[second] for edge in matching}
        reached.update(frontier)
    if reached != node_ids or walked != edge_ids:
        raise ValueError("C1 graph response does not match the traversal")
    return data


class HttpGraphAdapter:
    adapter_id = "c1-graph-http"

    def __init__(self, base_url: str):
        self.url = f"{base_url}/c1/v1/graph-query"

    def execute(self, payload: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        if ctx.get("obligations"):
            raise DeError("AUTHORIZATION_DENIED", "Graph traversal cannot apply row obligations", stage="D2")
        selector = GraphSelector.parse(payload)
        asset_id = (ctx.get("asset") or {}).get("id")
        if type(asset_id) is not str or not _ASSET.fullmatch(asset_id):
            raise DeError("INVALID_REQUEST", "Graph traversal requires a published asset ID", stage="D2")
        headers = ctx.get("auth_headers") or {}
        bearer, delegation = headers.get("Authorization"), headers.get("X-Delegation-Token")
        if not (type(bearer) is str and re.fullmatch(r"Bearer [\x21-\x7e]+", bearer, re.I)
                and type(delegation) is str and re.fullmatch(r"[\x21-\x7e]+", delegation)):
            raise DeError("AUTHORIZATION_DENIED", "Graph traversal requires trusted delegation", stage="D2")
        headers = {
            "Authorization": bearer,
            "X-Delegation-Token": delegation,
            "X-Request-ID": _request_id({"request_id": headers.get("X-Request-ID") or ctx.get("request_id")}),
            "Accept-Encoding": "identity",
        }
        request = {"asset_id": asset_id, "start": selector.start, "predicate": selector.predicate,
                   "direction": selector.direction, "depth": selector.depth}
        timeout = min(ctx["timeout_ms"] / 1000, 30.0)
        deadline = monotonic() + timeout
        try:
            with httpx.stream("POST", self.url, json=request, headers=headers, timeout=timeout,
                              follow_redirects=False, trust_env=False) as response:
                status = response.status_code
                if status in (401, 403):
                    raise DeError("AUTHORIZATION_DENIED", "C1 graph access denied", stage="D2")
                if status in (404, 503):
                    raise DeError("CAPABILITY_UNAVAILABLE", "C1 graph route unavailable", stage="D2")
                if status == 429:
                    raise DeError("RESOURCE_LIMIT_EXCEEDED", "C1 graph traversal exceeded its bounds", stage="D2")
                if status == 504:
                    raise DeError("EXECUTION_TIMEOUT", "C1 graph traversal timed out", stage="D2")
                if status != 200 or response.headers.get("content-encoding", "identity").lower() != "identity":
                    raise ValueError("Invalid C1 graph HTTP response")
                raw = bytearray()
                for chunk in response.iter_raw():
                    if monotonic() >= deadline:
                        raise httpx.ReadTimeout("C1 graph deadline exceeded")
                    if len(raw) + len(chunk) > MAX_RESPONSE_BYTES:
                        raise ValueError("C1 graph response too large")
                    raw.extend(chunk)
            facts = _facts(json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object), selector)
            if monotonic() >= deadline:
                raise httpx.ReadTimeout("C1 graph deadline exceeded")
        except httpx.TimeoutException:
            raise DeError("EXECUTION_TIMEOUT", "C1 graph traversal timed out", stage="D2") from None
        except (httpx.HTTPError, ValueError, RecursionError):
            raise DeError("EXECUTION_ERROR", "C1 graph response unavailable or invalid", stage="D2") from None

        rows = facts["nodes"]
        if len(rows) > ctx["limit"]:
            raise DeError("RESOURCE_LIMIT_EXCEEDED", "C1 graph exceeds the D/E result limit", stage="D2")
        return {"rows": rows, "row_count": len(rows), "columns": ["iri", "label", "key", "properties"],
                "c1_graph": facts}
