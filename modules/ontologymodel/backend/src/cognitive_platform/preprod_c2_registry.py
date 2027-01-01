"""Compose reviewed C2 manifests without sharing query scopes between assets."""

from dataclasses import dataclass
from pathlib import Path

from .domains.a_assets.a6_model import AssetVersion
from .domains.a_assets.a5_model import Resource
from .domains.g_governance.access_control import AccessControl, AccessRequest
from .preprod_c2 import PreprodC2ConfigurationError, PreprodC2Ports
from .shared.errors import AuthorizationDenied


class PreprodC2Registry:
    def __init__(self, ports, *, access: AccessControl | None = None):
        self._access = access
        self._ports = tuple(ports)
        self._by_config = {p.manifest.config: p for p in self._ports}
        self._by_dependency = {
            (p.manifest.asset_id, p.manifest.query_id, p.manifest.dependency_revision): p
            for p in self._ports
        }
        count = len(self._ports)
        if (not 1 <= count <= 8 or len({p.manifest.key for p in self._ports}) != count
                or len(self._by_dependency) != count):
            raise PreprodC2ConfigurationError("C2 registry requires distinct runtime keys and dependencies")
        self.execution_references = _ExecutionReferences(self)
        self.scope_authority = _ScopeAuthority(self)
        self.deployment_resolver = _DeploymentResolver(self)

    @classmethod
    def load(cls, paths, connect, *, access=None):
        return cls((PreprodC2Ports(path, connect) for path in paths), access=access)

    @classmethod
    def from_setting(cls, raw, connect, *, access=None):
        paths = tuple(Path(part.strip()) for part in raw.split(",") if part.strip())
        if any(not path.is_absolute() for path in paths):
            raise PreprodC2ConfigurationError("C2 manifest paths must be absolute")
        return cls.load(paths, connect, access=access)

    def bind(self, providers):
        for port in self._ports:
            port.bind(providers)

    def ready(self):
        for port in self._ports:
            port.ready()

    def resolve_deployment(self, configuration, connection):
        port = self._by_config.get(configuration.ref)
        return port.resolve_deployment(configuration, connection) if port else None

    def resolve_scope(self, evidence, context, request):
        port = self._by_config.get(request.config)
        return port.resolve_scope(evidence, context, request) if port else None

    def read_execution_references(self, evidence, version: AssetVersion):
        # The legacy A4 request carries no mapping selector. Never guess by manifest order.
        matches = [p for p in self._ports if p.manifest.asset_id == version.asset_id]
        if len(matches) > 1 and self._access is not None:
            authorized = []
            for port in matches:
                scopes = frozenset({f"a1/asset/{version.asset_id}", f"a5/mapping/{port.manifest.mapping_id}"})
                try:
                    self._access.authorize(evidence, AccessRequest("c2.query", "c2.runtime", scopes))
                except AuthorizationDenied:
                    continue
                authorized.append(port)
            matches = authorized
        return matches[0].read_execution_references(evidence, version) if len(matches) == 1 else None

    def read(self, evidence, target: Resource):
        # Relational structure is keyed by a source and immutable resource revision,
        # not by the current application; each port uses the same authoritative store.
        port = next((p for p in self._ports if p.manifest.source_id == target.source_id), None)
        return port.read(evidence, target) if port else None

    def resource(self, evidence, resource):
        port = next((p for p in self._ports if p.manifest.source_id == resource.source_id), None)
        return port.resource(evidence, resource) if port else None

    def check(self, evidence, dependency, version):
        port = self._by_dependency.get((version.asset_id, dependency.object_id, dependency.revision))
        return port.check(evidence, dependency, version) if port else None

    def proof_ref(self, evidence, dependency, version):
        port = self._by_dependency.get((version.asset_id, dependency.object_id, dependency.revision))
        return port.proof_ref(evidence, dependency, version) if port else None

    def record(self, evidence, event):
        port = self._by_config.get(event.config)
        if port is None:
            raise PreprodC2ConfigurationError("No reviewed audit destination for C2 config")
        return port.record(evidence, event)


@dataclass(frozen=True)
class _ExecutionReferences:
    registry: PreprodC2Registry

    def read(self, evidence, version):
        return self.registry.read_execution_references(evidence, version)


@dataclass(frozen=True)
class _ScopeAuthority:
    registry: PreprodC2Registry

    def resolve(self, evidence, context, request):
        return self.registry.resolve_scope(evidence, context, request)


@dataclass(frozen=True)
class _DeploymentResolver:
    registry: PreprodC2Registry

    def resolve(self, configuration, connection):
        return self.registry.resolve_deployment(configuration, connection)
