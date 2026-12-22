"""Compose reviewed C2 manifests without sharing query scopes between assets."""

from dataclasses import dataclass
from pathlib import Path

from .domains.a_assets.a6_model import AssetVersion
from .domains.a_assets.a5_model import Resource
from .preprod_c2 import PreprodC2ConfigurationError, PreprodC2Ports


class PreprodC2Registry:
    def __init__(self, ports):
        self._ports = tuple(ports)
        self._by_asset = {p.manifest.asset_id: p for p in self._ports}
        self._by_config = {p.manifest.config: p for p in self._ports}
        if not 1 <= len(self._ports) <= 8 or len(self._by_asset) != len(self._ports):
            raise PreprodC2ConfigurationError("C2 registry requires distinct assets")
        self.execution_references = _ExecutionReferences(self)
        self.scope_authority = _ScopeAuthority(self)
        self.deployment_resolver = _DeploymentResolver(self)

    @classmethod
    def load(cls, paths, connect):
        return cls(PreprodC2Ports(path, connect) for path in paths)

    @classmethod
    def from_setting(cls, raw, connect):
        paths = tuple(Path(part.strip()) for part in raw.split(",") if part.strip())
        if any(not path.is_absolute() for path in paths):
            raise PreprodC2ConfigurationError("C2 manifest paths must be absolute")
        return cls.load(paths, connect)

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
        port = self._by_asset.get(version.asset_id)
        return port.read_execution_references(evidence, version) if port else None

    def read(self, evidence, target: Resource):
        # Relational structure is keyed by a source and immutable resource revision,
        # not by the current application; each port uses the same authoritative store.
        port = next((p for p in self._ports if p.manifest.source_id == target.source_id), None)
        return port.read(evidence, target) if port else None

    def resource(self, evidence, resource):
        port = next((p for p in self._ports if p.manifest.source_id == resource.source_id), None)
        return port.resource(evidence, resource) if port else None

    def check(self, evidence, dependency, version):
        port = self._by_asset.get(version.asset_id)
        return port.check(evidence, dependency, version) if port else None

    def proof_ref(self, evidence, dependency, version):
        port = self._by_asset.get(version.asset_id)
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
