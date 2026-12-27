"""B-owned workbench persistence. The caller injects a metadata connection factory."""

from contextlib import contextmanager, suppress
from dataclasses import asdict
from datetime import UTC
import json

from mysql.connector import Error, errorcode
from pydantic import TypeAdapter

from .drafts import Change, Draft, DraftError, Entry, Pending, Published, Receipt


_DRAFT = TypeAdapter(Draft)
_RECEIPT = TypeAdapter(Receipt)
_PUBLICATION = TypeAdapter(Published)
_PENDING = TypeAdapter(Pending)
_SELECT = """SELECT tenant_id, draft_id, revision, asset_id, professional_version,
                    document_json, publication_json, pending_json
               FROM b_workbench_draft WHERE tenant_id = %s"""


def _dump(value):
    return json.dumps(asdict(value), ensure_ascii=False) if value is not None else None


def _load(adapter, value):
    try:
        return adapter.validate_json(value, strict=True)
    except (ValueError, TypeError):
        raise DraftError("STORAGE_ERROR") from None


def _entry(row):
    if row is None:
        return None
    doc = _load(_DRAFT, row["document_json"])
    published = _load(_PUBLICATION, row["publication_json"]) if row["publication_json"] is not None else None
    pending = _load(_PENDING, row["pending_json"]) if row["pending_json"] is not None else None
    if (doc.tenant != row["tenant_id"] or doc.id != row["draft_id"] or doc.revision != row["revision"]
            or doc.asset_id != row["asset_id"] or (published and published.version) != row["professional_version"]
            or published and (published.id != doc.id or published.asset_id != doc.asset_id or pending)):
        raise DraftError("STORAGE_ERROR")
    return Entry(doc, published, pending)


class MySQLRepository:
    def __init__(self, connect):
        self._connect = connect

    @contextmanager
    def transaction(self, *, readonly=False):
        connection = cursor = None
        committing = False
        try:
            connection = self._connect()
            connection.start_transaction(isolation_level="READ COMMITTED", readonly=readonly)
            cursor = connection.cursor(dictionary=True, buffered=True)
            yield _Store(cursor, readonly)
            committing = not readonly
            connection.commit()
            return
        except BaseException as failure:
            if connection is not None:
                with suppress(Exception):
                    connection.rollback()
            if not isinstance(failure, Error):
                raise
            if committing:
                code = "COMMIT_UNKNOWN"
            elif failure.errno in (errorcode.ER_DUP_ENTRY, errorcode.ER_LOCK_DEADLOCK, errorcode.ER_LOCK_WAIT_TIMEOUT):
                code = "REVISION_CONFLICT"
            else:
                code = "STORAGE_ERROR"
        finally:
            for resource in (cursor, connection):
                if resource is not None:
                    with suppress(Exception):
                        resource.close()
        raise DraftError(code) from None


class _Store:
    def __init__(self, cursor, readonly):
        self._cursor = cursor
        self._lock = "" if readonly else " FOR UPDATE"

    def get(self, tenant, draft_id):
        self._cursor.execute(_SELECT + " AND draft_id = %s" + self._lock, (tenant, draft_id))
        return _entry(self._cursor.fetchone())

    def formal(self, tenant, asset_id, version):
        self._cursor.execute(_SELECT + " AND asset_id = %s AND professional_version = %s",
                             (tenant, asset_id, version))
        return _entry(self._cursor.fetchone())

    def entries(self, tenant):
        self._cursor.execute(_SELECT + " ORDER BY draft_id", (tenant,))
        return tuple(_entry(row) for row in self._cursor.fetchall())

    def put(self, entry, previous):
        doc = entry.doc
        values = (doc.revision, doc.asset_id, entry.published.version if entry.published else None,
                  _dump(doc), _dump(entry.published), _dump(entry.pending), doc.tenant, doc.id)
        if previous is None:
            self._cursor.execute("""
                INSERT INTO b_workbench_draft
                    (revision, asset_id, professional_version, document_json, publication_json,
                     pending_json, tenant_id, draft_id)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """, values)
        else:
            self._cursor.execute("""
                UPDATE b_workbench_draft
                   SET revision = %s, asset_id = %s, professional_version = %s,
                       document_json = %s, publication_json = %s, pending_json = %s
                 WHERE tenant_id = %s AND draft_id = %s AND revision = %s AND professional_version IS NULL
            """, (*values, previous))
            if self._cursor.rowcount != 1:
                raise DraftError("REVISION_CONFLICT")

    def replay(self, tenant, slot):
        self._cursor.execute("""
            SELECT request_digest, action_name, receipt_json, request_id, draft_id
              FROM b_workbench_operation WHERE tenant_id = %s AND slot_digest = %s
        """, (tenant, slot))
        row = self._cursor.fetchone()
        if row is None:
            return None
        adapter = _PUBLICATION if row["action_name"] == "publish" else _RECEIPT
        receipt = _load(adapter, row["receipt_json"])
        if receipt.id != row["draft_id"] or receipt.request_id != row["request_id"]:
            raise DraftError("STORAGE_ERROR")
        return row["request_digest"], receipt

    def record(self, tenant, slot, digest, receipt, change):
        self._cursor.execute("""
            INSERT INTO b_workbench_operation
                (tenant_id, draft_id, request_id, slot_digest, request_digest, actor_id,
                 action_name, previous_revision, revision, changed_at, receipt_json)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (tenant, receipt.id, change.request_id, slot, digest, change.actor, change.action,
              change.previous_revision, change.revision, change.changed_at.replace(tzinfo=None), _dump(receipt)))

    def changes(self, tenant, draft_id):
        self._cursor.execute("""
            SELECT request_id, actor_id, action_name, previous_revision, revision, changed_at
              FROM b_workbench_operation WHERE tenant_id = %s AND draft_id = %s
             ORDER BY revision, changed_at, request_id
        """, (tenant, draft_id))
        return tuple(Change(row["request_id"], row["actor_id"], row["action_name"], row["previous_revision"],
                            row["revision"], row["changed_at"].replace(tzinfo=UTC))
                     for row in self._cursor.fetchall())
