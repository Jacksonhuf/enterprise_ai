"""Private Ontop Endpoint adapter. Callers supply a trusted deployment resolver."""

import asyncio
from dataclasses import dataclass, field
import json
from typing import Protocol
from urllib.parse import urlsplit

import httpx

from .c2_model import Binding, C2Error


@dataclass(frozen=True)
class Deployment:
    binding: Binding
    endpoint: str = field(repr=False)
    obda_digest: str
    ontology_digest: str
    connection_digest: str


class DeploymentResolver(Protocol):
    def resolve(self, configuration, connection) -> Deployment | None:
        """Resolve already loaded immutable artifacts and the C1 credential binding."""


class OntopAdapter:
    def __init__(self, deployments: DeploymentResolver, limits, *, transport=None):
        self._deployments = deployments
        self._limits = limits
        self._transport = transport

    def _resolve(self, config, connection):
        try:
            deployment = self._deployments.resolve(config, connection)
            url = urlsplit(deployment.endpoint)
            if (url.scheme not in ("http", "https") or not url.hostname
                    or url.scheme == "http" and url.hostname not in ("localhost", "127.0.0.1", "::1")
                    or url.username or url.password or url.query or url.fragment
                    or url.path != "/sparql" or deployment.binding.config != config.ref
                    or deployment.obda_digest != config.obda_digest
                    or deployment.ontology_digest != config.ontology_digest
                    or deployment.connection_digest != config.dependencies.connection_digest):
                raise ValueError
            return deployment
        except C2Error:
            raise
        except Exception:
            raise C2Error("ONTOP_BINDING_UNAVAILABLE") from None

    def validate(self, config, connection):
        deployment = self._resolve(config, connection)
        self._probe(config, deployment)
        return deployment.binding

    def check(self, config, connection, binding):
        deployment = self.verify_binding(config, connection, binding)
        self._probe(config, deployment)

    def verify_binding(self, config, connection, binding):
        deployment = self._resolve(config, connection)
        if deployment.binding != binding:
            raise C2Error("ONTOP_BINDING_CHANGED")
        return deployment

    def execute(self, config, connection, binding, query, *, timeout):
        if not binding.scope_proof_ref:
            raise C2Error("SCOPE_UNENFORCEABLE")
        deployment = self.verify_binding(config, connection, binding)
        return self._fetch(deployment.endpoint, query.sparql, min(timeout, self._limits.timeout))

    def _probe(self, config, deployment):
        root = next(term for term in config.terms if term.predicate_kind == "CLASS")
        response = self._fetch(deployment.endpoint, f"ASK {{ ?subject a <{root.iri}> . }}", self._limits.timeout)
        if type(response.get("boolean")) is not bool:
            raise C2Error("ONTOP_RESPONSE_INVALID")

    def _fetch(self, endpoint, query, timeout):
        try:
            return asyncio.run(self._request(endpoint, query, timeout))
        except (TimeoutError, httpx.TimeoutException):
            raise C2Error("ONTOP_TIMEOUT") from None
        except (httpx.HTTPError, OSError):
            raise C2Error("ONTOP_UNAVAILABLE") from None
        except (ValueError, RecursionError):
            raise C2Error("ONTOP_RESPONSE_INVALID") from None

    async def _request(self, endpoint, query, timeout):
        # Disable proxy discovery, redirects and automatic compressed responses.
        async with asyncio.timeout(timeout), httpx.AsyncClient(
            timeout=timeout, transport=self._transport, trust_env=False, follow_redirects=False,
        ) as client:
            async with client.stream(
                "POST", endpoint, content=query.encode(),
                headers={"Content-Type": "application/sparql-query",
                         "Accept": "application/sparql-results+json", "Accept-Encoding": "identity",
                         "Cache-Control": "no-store"},
            ) as response:
                response.raise_for_status()
                content_type = response.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
                if (response.headers.get("Content-Encoding", "identity").lower() != "identity"
                        or content_type != "application/sparql-results+json"):
                    raise C2Error("ONTOP_RESPONSE_INVALID")
                size = response.headers.get("Content-Length")
                if size is not None and int(size) > self._limits.response_bytes:
                    raise C2Error("RESULT_BYTES_LIMIT")
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    if len(body) + len(chunk) > self._limits.response_bytes:
                        raise C2Error("RESULT_BYTES_LIMIT")
                    body.extend(chunk)
                payload = json.loads(body)
                if type(payload) is not dict:
                    raise C2Error("ONTOP_RESPONSE_INVALID")
                return payload
