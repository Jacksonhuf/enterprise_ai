"""Adapt one approved BE-08 fixed count to the C2 application boundary."""

from cognitive_platform.be08_integration import (
    DependencySnapshot, IntegrationError, MappingRevision, QueryExecution, ResourceRevision, RuntimeConfiguration,
)
from cognitive_platform.domains.a_assets.a123_model import AssetKind
from cognitive_platform.domains.a_assets.a6_model import AssetVersion
from cognitive_platform.domains.c_resources.c2_model import C2Error, ConfigRef, QueryRequest, digest


XSD_INTEGER = "http://www.w3.org/2001/XMLSchema#integer"


class C2CountQueries:
    def __init__(self, provider, key, fixed, query):
        if query.operation != "COUNT" or fixed.digest != digest(query.model_dump(mode="json")):
            raise IntegrationError("INVALID_FIXED_QUERY")
        self._provider, self._key, self._fixed, self._query = provider, key, fixed, query
        self._config_id = digest(key.model_dump(mode="json"))

    def _project(self, status):
        if (status.status != "ACTIVE" or status.binding is None or status.binding.config != status.ref
                or not status.binding.scope_proof_ref or status.ref.key != self._key
                or status.dependencies.key != self._key):
            return None
        deps = status.dependencies
        mapping = MappingRevision(
            deps.key.mapping_id, deps.mapping_revision, (deps.model_domain, deps.model_id, deps.model_version,
                                                          deps.model_digest),
            deps.structure_digest, tuple(sorted(
                ResourceRevision(resource.resource_id, resource.revision, deps.source_id, deps.source_revision)
                for resource in deps.resources
            )), deps.mapping_approval_ref,
        )
        return RuntimeConfiguration(self._config_id, str(status.ref.revision), status.ref.digest,
                                    status.binding.validation_ref, True, mapping, self._fixed.query_id,
                                    self._fixed.digest)

    def describe(self, evidence, mapping_id, query_id):
        if (mapping_id, query_id) != (self._key.mapping_id, self._fixed.query_id):
            return None
        status = self._current_status(evidence)
        return self._project(status) if status is not None else None

    def _current_status(self, evidence):
        try:
            return self._provider.get_runtime_status(evidence, self._key)
        except C2Error as failure:
            if failure.code != "CONFIG_NOT_ACTIVE":
                raise
            return None

    def describe_context_snapshot(self, evidence, version):
        """Project C2's fresh dependency check for A4's observed A6 version."""
        if (type(version) is not AssetVersion or version.asset_id != self._key.asset_id
                or version.key.ref.kind is not AssetKind.B1_MODEL):
            return None
        status = self._current_status(evidence)
        configuration = self._project(status) if status is not None else None
        if configuration is None:
            return None
        deps = status.dependencies
        key = version.key
        if (version.lifecycle_revision, key.ref.domain, key.ref.object_id, key.version,
                version.digest, version.review_revision, version.review_ref) != (
                deps.lifecycle_revision, deps.model_domain, deps.model_id, deps.model_version,
                deps.model_digest, deps.review_revision, deps.review_ref,
        ):
            return None
        return DependencySnapshot(version, configuration)

    def request(self, configuration, call_id):
        if (configuration.config_id, configuration.query_id, configuration.query_digest) != (
            self._config_id, self._fixed.query_id, self._fixed.digest
        ):
            raise IntegrationError("CONFIGURATION_UNAVAILABLE")
        ref = ConfigRef(key=self._key, revision=int(configuration.revision), digest=configuration.digest)
        return QueryRequest(config=ref, call_id=call_id, query=self._query)

    def execute(self, evidence, snapshot, authorization, *, call_id):
        request = self.request(snapshot.configuration, call_id)
        try:
            result = self._provider.execute_semantic_query(evidence, request)
        except C2Error as failure:
            if failure.code in ("QUERY_DENIED", "SCOPE_UNENFORCEABLE", "SCOPE_RESULT_MISMATCH"):
                raise IntegrationError("AUTHORIZATION_DENIED") from None
            if failure.code in ("CONFIG_NOT_ACTIVE", "DEPENDENCY_CHANGED", "MAPPING_UNAVAILABLE",
                                "ASSET_INACTIVE", "RESOURCE_INACTIVE"):
                raise IntegrationError("DEPENDENCY_CHANGED") from None
            raise
        configuration = self._project(result.config)
        if (result.call_id != call_id or result.scope_ref != authorization.data_scope_ref
                or configuration != snapshot.configuration or result.has_more or len(result.rows) != 1
                or set(result.rows[0]) != {"count"}):
            raise IntegrationError("EXECUTION_MISMATCH")
        count = result.rows[0]["count"]
        if (count.type != "literal" or count.datatype != XSD_INTEGER or count.language is not None
                or not count.value.isascii() or not count.value.isdecimal()):
            raise IntegrationError("EXECUTION_MISMATCH")
        return QueryExecution(snapshot.dependency(), configuration, authorization.proof_ref, (int(count.value),))
