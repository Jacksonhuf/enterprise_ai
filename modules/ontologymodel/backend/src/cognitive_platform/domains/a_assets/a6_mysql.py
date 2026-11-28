"""Store A6 events using an A-domain MySQL connection factory.

Given a lifecycle event, append its revision atomically. Read by exact asset ID
to return the current event or a bounded sequence for history.
"""

from contextlib import contextmanager, suppress
from dataclasses import asdict
from datetime import UTC
from json import dumps, loads

from mysql.connector import Error, errorcode

from .a123_model import Actor, AssetError, AssetKind, ProfessionalRef
from .a6_model import AssetVersion, LifecycleEvent, LifecycleStatus, ProfessionalVersion


_SELECT = """
    SELECT asset_id, revision, asset_status, previous_status, activated_revision, professional_kind,
           professional_domain, professional_object, professional_version, version_digest, review_revision,
           review_ref, actor, changed_at, reason, request_id FROM a6_asset_lifecycle_event
"""


def _event(row):
    ref = ProfessionalRef(AssetKind[row["professional_kind"]], row["professional_object"], row["professional_domain"])
    key = ProfessionalVersion(ref, row["professional_version"])
    version = AssetVersion(row["asset_id"], row["activated_revision"], key, row["version_digest"],
                           row["review_revision"], row["review_ref"])
    previous = LifecycleStatus(row["previous_status"]) if row["previous_status"] is not None else None
    return LifecycleEvent(row["revision"], version, LifecycleStatus(row["asset_status"]), previous,
                          Actor(**loads(row["actor"])), row["changed_at"].replace(tzinfo=UTC),
                          row["reason"], row["request_id"])


class MySQLRepository:
    def __init__(self, connect):
        self._connect = connect

    @contextmanager
    def transaction(self, *, readonly=False):
        try:
            connection = self._connect()
        except Exception:
            connection = None
        if connection is None:
            raise AssetError("STORAGE_ERROR")
        cursor = None
        committing = False
        try:
            connection.start_transaction(isolation_level="READ COMMITTED", readonly=readonly)
            cursor = connection.cursor(dictionary=True, buffered=True)
            yield _Store(cursor)
            committing = not readonly
            connection.commit()
            return
        except BaseException as failure:
            with suppress(Exception):
                connection.rollback()
            if not isinstance(failure, Error):
                raise
            if committing:
                code = "COMMIT_OUTCOME_UNKNOWN"
            elif failure.errno in (errorcode.ER_DUP_ENTRY, errorcode.ER_LOCK_DEADLOCK, errorcode.ER_LOCK_WAIT_TIMEOUT):
                code = "WRITE_CONFLICT"
            else:
                code = "STORAGE_ERROR"
        finally:
            if cursor is not None:
                with suppress(Exception):
                    cursor.close()
            with suppress(Exception):
                connection.close()
        try:
            raise AssetError(code) from None
        except AssetError as failure:
            # contextmanager.__exit__ may still be unwinding the driver exception.
            failure.__context__ = None
            raise


class _Store:
    def __init__(self, cursor):
        self._cursor = cursor

    def latest(self, asset_id):
        self._cursor.execute(_SELECT + " WHERE asset_id = %s ORDER BY revision DESC LIMIT 1", (asset_id,))
        row = self._cursor.fetchone()
        return _event(row) if row is not None else None

    def latest_many(self, asset_ids):
        slots = ", ".join(["%s"] * len(asset_ids))
        self._cursor.execute(
            _SELECT + f" WHERE (asset_id, revision) IN (SELECT asset_id, MAX(revision) FROM a6_asset_lifecycle_event"
            f" WHERE asset_id IN ({slots}) GROUP BY asset_id)",
            asset_ids,
        )
        return {row["asset_id"]: _event(row) for row in self._cursor.fetchall()}

    def history(self, asset_id, after_revision, limit):
        self._cursor.execute(_SELECT + " WHERE asset_id = %s AND revision > %s ORDER BY revision LIMIT %s",
                             (asset_id, after_revision, limit))
        return tuple(map(_event, self._cursor.fetchall()))

    def append(self, event):
        version = event.version
        key = version.key
        self._cursor.execute(
            """INSERT INTO a6_asset_lifecycle_event
                   (asset_id, revision, asset_status, previous_status, activated_revision, professional_kind,
                    professional_domain, professional_object, professional_version, version_digest, review_revision,
                    review_ref, actor, changed_at, reason, request_id)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (version.asset_id, event.revision, event.status.value,
             event.previous_status.value if event.previous_status is not None else None, version.lifecycle_revision,
             key.ref.kind.name, key.ref.domain, key.ref.object_id, key.version, version.digest, version.review_revision,
             version.review_ref, dumps(asdict(event.actor)), event.changed_at.replace(tzinfo=None), event.reason,
             event.request_id),
        )
