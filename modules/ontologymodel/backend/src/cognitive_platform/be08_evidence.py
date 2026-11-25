"""Own the BE-08 evidence table and exact, authorized readback."""

from contextlib import closing
from dataclasses import dataclass, field
from datetime import UTC, datetime
import json
import re

from cognitive_platform.be08_integration import DependencySnapshot, IntegrationError
from cognitive_platform.domains.g_governance.access_control import AccessRequest
from cognitive_platform.shared.errors import AuthorizationDenied


@dataclass(frozen=True)
class EvidenceReceipt:
    call_id: str
    started_at: datetime
    finished_at: datetime
    status: str
    failure_code: str | None
    dependencies: dict | None = field(repr=False)
    compatibility_ref: str | None
    authorization_ref: str | None
    result_digest: str | None


def project_evidence(record):
    references = record.snapshot.references() if record.snapshot is not None else None
    if references is not None:
        references = json.loads(json.dumps(references))
        if record.data_scope_ref is not None:
            references["data_scope_ref"] = record.data_scope_ref
    return EvidenceReceipt(record.call_id, record.started_at, record.finished_at, record.status,
                           record.failure_code, references, record.compatibility_ref,
                           record.authorization_ref, record.result_digest)


class EvidenceReader:
    def __init__(self, store, access):
        self._store, self._access = store, access

    def read(self, evidence, call_id, snapshot):
        if (type(call_id) is not str or not re.fullmatch(r"[a-f0-9]{32}", call_id)
                or type(snapshot) is not DependencySnapshot):
            raise AuthorizationDenied()
        config = snapshot.configuration
        self._access.authorize(evidence, AccessRequest("be08.evidence.read", "be08.evidence", frozenset({
            f"be08/evidence/{call_id}", f"a1/asset/{snapshot.asset.asset_id}",
            f"a5/mapping/{config.mapping.mapping_id}", f"c2/config/{config.config_id}",
            f"c2/query/{config.query_id}",
            *(f"c1/resource/{resource.resource_id}" for resource in config.mapping.resources),
        })))
        receipt = self._store.lookup(call_id)
        if receipt is None or receipt.call_id != call_id or receipt.dependencies is None:
            raise AuthorizationDenied()
        references = dict(receipt.dependencies)
        references.pop("data_scope_ref", None)
        if references != json.loads(json.dumps(snapshot.references())):
            raise AuthorizationDenied()
        return receipt


class MySQLEvidenceStore:
    def __init__(self, connect):
        self._connect = connect

    def append(self, record):
        receipt = project_evidence(record)
        try:
            with closing(self._connect()) as connection:
                connection.start_transaction()
                try:
                    with closing(connection.cursor()) as cursor:
                        cursor.execute(
                            "INSERT INTO be08_runtime_evidence "
                            "(call_id, started_at, finished_at, status, failure_code, dependencies, "
                            "compatibility_ref, authorization_ref, result_digest) "
                            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                            (receipt.call_id, receipt.started_at.astimezone(UTC).replace(tzinfo=None),
                             receipt.finished_at.astimezone(UTC).replace(tzinfo=None), receipt.status,
                             receipt.failure_code, json.dumps(receipt.dependencies) if receipt.dependencies else None,
                             receipt.compatibility_ref, receipt.authorization_ref, receipt.result_digest),
                        )
                    connection.commit()
                except Exception:
                    connection.rollback()
                    raise
        except Exception:
            raise IntegrationError("EVIDENCE_UNAVAILABLE", record.call_id) from None
        return record.call_id

    def lookup(self, call_id):
        try:
            with closing(self._connect()) as connection, closing(connection.cursor()) as cursor:
                cursor.execute(
                    "SELECT call_id, started_at, finished_at, status, failure_code, dependencies, "
                    "compatibility_ref, authorization_ref, result_digest FROM be08_runtime_evidence WHERE call_id = %s",
                    (call_id,),
                )
                row = cursor.fetchone()
            if row is None:
                return None
            key, start, finish, status, failure, references, compatibility, authorization, digest = row
            return EvidenceReceipt(key, start.replace(tzinfo=UTC), finish.replace(tzinfo=UTC), status, failure,
                                   json.loads(references) if references is not None else None,
                                   compatibility, authorization, digest)
        except Exception:
            raise IntegrationError("EVIDENCE_UNAVAILABLE", call_id) from None
