"""Persist A1, A2, and A3 through an explicit A-domain connection factory.

Queries map authorized selectors to domain records. A transaction commits a complete
registration or revision update and rolls back on failure.
"""

from contextlib import contextmanager, suppress
from dataclasses import asdict
from datetime import UTC
from json import dumps, loads

from mysql.connector import Error, IntegrityError, errorcode

from .a123_model import (
    Actor, Asset, AssetError, AssetKind, DuplicateBinding, Metadata, ProfessionalRef, ProfessionalSnapshot,
    Responsibility, ResponsibilityChange, SubjectRef,
)


_SELECT_ASSET = """
    SELECT a.asset_id, a.module_code, a.object_type, a.object_id, a.domain_key, a.title,
           a.technical_type, a.source_revision, a.verified_at, a.created_at, a.registered_by,
           a.snapshot_revision, m.metadata_json, m.revision AS metadata_revision,
           r.owner_kind, r.owner_subject, r.maintainer_kind, r.maintainer_subject,
           r.revision AS responsibility_revision
      FROM a1_asset a
      JOIN a2_asset_metadata m ON m.asset_id = a.asset_id
      JOIN a3_asset_responsibility r ON r.asset_id = a.asset_id
"""


def _json(value):
    return dumps(asdict(value), ensure_ascii=False) if value is not None else None


def _subject(kind, subject):
    return SubjectRef(kind, subject) if kind is not None else None


def _responsibility(value):
    if value is None:
        return None
    data = loads(value)
    return Responsibility(SubjectRef(**data["owner"]),
                          SubjectRef(**data["maintainer"]) if data["maintainer"] is not None else None)


def _subject_values(responsibility):
    maintainer = responsibility.maintainer
    return (responsibility.owner.kind, responsibility.owner.subject,
            maintainer.kind if maintainer else None, maintainer.subject if maintainer else None)


def _asset(row):
    ref = ProfessionalRef(AssetKind((row["module_code"], row["object_type"])), row["object_id"], row["domain_key"])
    snapshot = ProfessionalSnapshot(ref, row["title"], row["technical_type"], row["source_revision"])
    metadata = loads(row["metadata_json"])
    for field in ("business_domains", "cognition_categories", "technical_types", "tags"):
        metadata[field] = tuple(metadata[field])
    responsibility = Responsibility(SubjectRef(row["owner_kind"], row["owner_subject"]),
                                    _subject(row["maintainer_kind"], row["maintainer_subject"]))
    return Asset(row["asset_id"], snapshot, row["verified_at"].replace(tzinfo=UTC),
                 row["created_at"].replace(tzinfo=UTC), Actor(**loads(row["registered_by"])), Metadata(**metadata),
                 responsibility, row["snapshot_revision"], row["metadata_revision"], row["responsibility_revision"])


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
        try:
            connection.start_transaction(isolation_level="READ COMMITTED", readonly=readonly)
            cursor = connection.cursor(dictionary=True, buffered=True)
            yield _Store(cursor)
            connection.commit()
            return
        except BaseException as failure:
            with suppress(Exception):
                connection.rollback()
            if not isinstance(failure, Error):
                raise
        finally:
            if cursor is not None:
                with suppress(Exception):
                    cursor.close()
            with suppress(Exception):
                connection.close()
        try:
            raise AssetError("STORAGE_ERROR") from None
        except AssetError as failure:
            # contextmanager.__exit__ can still be unwinding the driver exception.
            failure.__context__ = None
            raise


class _Store:
    def __init__(self, cursor):
        self._cursor = cursor

    def find(self, ref):
        self._cursor.execute(
            "SELECT asset_id FROM a1_asset WHERE module_code = %s AND object_type = %s AND object_id = %s AND domain_key = %s",
            (*ref.kind.value, ref.object_id, ref.domain),
        )
        row = self._cursor.fetchone()
        return row["asset_id"] if row is not None else None

    def get(self, asset_id):
        self._cursor.execute(_SELECT_ASSET + " WHERE a.asset_id = %s", (asset_id,))
        row = self._cursor.fetchone()
        return _asset(row) if row is not None else None

    def list_assets(self, asset_ids):
        placeholders = ", ".join("%s" for _ in asset_ids)
        self._cursor.execute(_SELECT_ASSET + f" WHERE a.asset_id IN ({placeholders}) ORDER BY a.asset_id", asset_ids)
        return tuple(_asset(row) for row in self._cursor.fetchall())

    def insert(self, asset, initial):
        snapshot = asset.snapshot
        ref = snapshot.ref
        try:
            self._cursor.execute(
                """INSERT INTO a1_asset (asset_id, module_code, object_type, object_id, domain_key, title,
                                          technical_type, source_revision, verified_at, created_at, registered_by)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                (asset.asset_id, *ref.kind.value, ref.object_id, ref.domain, snapshot.title, snapshot.technical_type,
                 snapshot.source_revision, asset.verified_at.replace(tzinfo=None),
                 asset.created_at.replace(tzinfo=None), _json(asset.registered_by)),
            )
        except IntegrityError as failure:
            if failure.errno != errorcode.ER_DUP_ENTRY:
                raise
            raise DuplicateBinding() from None
        self._cursor.execute("INSERT INTO a2_asset_metadata (asset_id, metadata_json) VALUES (%s, %s)",
                             (asset.asset_id, _json(asset.metadata)))
        self._cursor.execute(
            """INSERT INTO a3_asset_responsibility (asset_id, owner_kind, owner_subject, maintainer_kind, maintainer_subject)
               VALUES (%s, %s, %s, %s, %s)""",
            (asset.asset_id, *_subject_values(asset.responsibility)),
        )
        self.append_history(asset.asset_id, initial)

    def update_metadata(self, asset_id, metadata, expected_revision):
        self._cursor.execute(
            "UPDATE a2_asset_metadata SET metadata_json = %s, revision = revision + 1 WHERE asset_id = %s AND revision = %s",
            (_json(metadata), asset_id, expected_revision),
        )
        return self._cursor.rowcount == 1

    def update_responsibility(self, asset_id, responsibility, expected_revision):
        self._cursor.execute(
            """UPDATE a3_asset_responsibility
                  SET owner_kind = %s, owner_subject = %s, maintainer_kind = %s, maintainer_subject = %s,
                      revision = revision + 1 WHERE asset_id = %s AND revision = %s""",
            (*_subject_values(responsibility), asset_id, expected_revision),
        )
        return self._cursor.rowcount == 1

    def update_snapshot(self, asset_id, snapshot, verified_at, expected_revision):
        self._cursor.execute(
            """UPDATE a1_asset SET title = %s, technical_type = %s, source_revision = %s, verified_at = %s,
                      snapshot_revision = snapshot_revision + 1 WHERE asset_id = %s AND snapshot_revision = %s""",
            (snapshot.title, snapshot.technical_type, snapshot.source_revision, verified_at.replace(tzinfo=None),
             asset_id, expected_revision),
        )
        return self._cursor.rowcount == 1

    def append_history(self, asset_id, change):
        self._cursor.execute(
            """INSERT INTO a3_asset_responsibility_history (asset_id, revision, previous_subjects, current_subjects,
                                                             actor, changed_at, reason)
               VALUES (%s, %s, %s, %s, %s, %s, %s)""",
            (asset_id, change.revision, _json(change.previous), _json(change.current), _json(change.actor),
             change.changed_at.replace(tzinfo=None), change.reason),
        )

    def history(self, asset_id, after_revision, limit):
        self._cursor.execute(
            """SELECT revision, previous_subjects, current_subjects, actor, changed_at, reason
                 FROM a3_asset_responsibility_history WHERE asset_id = %s AND revision > %s
                 ORDER BY revision LIMIT %s""",
            (asset_id, after_revision, limit),
        )
        return tuple(ResponsibilityChange(
            row["revision"], _responsibility(row["previous_subjects"]), _responsibility(row["current_subjects"]),
            Actor(**loads(row["actor"])), row["changed_at"].replace(tzinfo=UTC), row["reason"],
        ) for row in self._cursor.fetchall())
