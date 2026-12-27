"""Append analysis-method snapshots on the B3.2-specific MySQL connection."""

from contextlib import contextmanager, suppress

from mysql.connector import Error, errorcode

from .b3_model import B3Error, DEFINITIONS, fingerprint, snapshot


def _snapshot(kind, row):
    object_id, revision, digest, document = row
    try:
        definition = DEFINITIONS[kind].model_validate_json(document)
        if fingerprint(kind, definition) != digest:
            raise ValueError
    except (ValueError, B3Error):
        raise B3Error("STORAGE_ERROR") from None
    return snapshot(kind, object_id, revision, digest, definition)


class MySQLRepository:
    """The legacy store is used for pre-cutover installations and upgrade evidence."""

    def __init__(self, connect, *, _kind=None):
        self._connect = connect
        self._kind = _kind

    @contextmanager
    def transaction(self, *, readonly=False):
        connection = cursor = None
        committing = False
        try:
            connection = self._connect()
            connection.start_transaction(isolation_level="READ COMMITTED", readonly=readonly)
            cursor = connection.cursor()
            yield _Store(cursor, self._kind)
            committing = not readonly
            connection.commit()
        except BaseException as failure:
            if connection is not None:
                with suppress(Exception):
                    connection.rollback()
            if not isinstance(failure, Error):
                raise
            code = "STORAGE_ERROR"
            if committing:
                code = "COMMIT_OUTCOME_UNKNOWN"
            elif failure.errno in (errorcode.ER_DUP_ENTRY, errorcode.ER_LOCK_DEADLOCK, errorcode.ER_LOCK_WAIT_TIMEOUT):
                code = "WRITE_CONFLICT"
            raise B3Error(code) from None
        finally:
            if cursor is not None:
                with suppress(Exception):
                    cursor.close()
            if connection is not None:
                with suppress(Exception):
                    connection.close()


class _Store:
    def __init__(self, cursor, kind):
        self._cursor = cursor
        self._kind = kind or "B3.2"
        self._table = "b3_version" if kind else "b32_version"
        self._criteria = "v.kind = %s AND " if kind else ""
        self._key_args = (kind,) if kind else ()
        self._select = (f"SELECT v.object_id, v.revision, v.digest, v.definition_json FROM {self._table} v "
                        f"WHERE {self._criteria}")

    def get(self, object_id, revision=None):
        where, args = ("", ()) if revision is None else (" AND revision = %s", (revision,))
        self._cursor.execute(self._select + f"object_id = %s{where} ORDER BY revision DESC LIMIT 1",
                             (*self._key_args, object_id, *args))
        row = self._cursor.fetchone()
        return _snapshot(self._kind, row) if row is not None else None

    def current(self, domains, after):
        slots = ", ".join(["%s"] * len(domains))
        same_kind = "AND n.kind = v.kind" if self._key_args else ""
        self._cursor.execute(self._select + f"""object_id > %s AND domain_key IN ({slots})
            AND NOT EXISTS (SELECT 1 FROM {self._table} n
                WHERE n.object_id = v.object_id AND n.revision > v.revision {same_kind})
            ORDER BY object_id""", (*self._key_args, after, *domains))
        return (_snapshot(self._kind, row) for row in self._cursor.fetchall())

    def history(self, object_id, after):
        self._cursor.execute(self._select + "object_id = %s AND revision > %s ORDER BY revision",
                             (*self._key_args, object_id, after))
        return (_snapshot(self._kind, row) for row in self._cursor.fetchall())

    def append(self, row):
        if getattr(row, "kind", "B3.2") != self._kind:
            raise B3Error("INVALID_INPUT")
        kind_column, kind_slot = ("kind, ", "%s, ") if self._key_args else ("", "")
        self._cursor.execute(
            f"INSERT INTO {self._table} ({kind_column}object_id, revision, domain_key, digest, definition_json) "
            f"VALUES ({kind_slot}%s, %s, %s, %s, %s)",
            (*self._key_args, row.object_id, row.revision, row.definition.domain, row.digest,
             row.definition.model_dump_json()),
        )

    def review(self, object_id, revision=None, *, draft=None):
        where, values = (("revision=%s", (revision,)) if draft is None else
                         ("draft_key=%s AND draft_revision=%s", draft))
        self._cursor.execute(
            "SELECT revision,version_digest,draft_key,draft_revision,event_json,event_digest "
            "FROM b3_review_event WHERE kind=%s AND object_id=%s AND " + where,
            (self._kind, object_id, *values))
        return self._cursor.fetchone()

    def append_review(self, row, key, revision, event, digest):
        self._cursor.execute(
            "INSERT INTO b3_review_event (kind,object_id,revision,version_digest,draft_key,draft_revision,"
            "event_json,event_digest) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
            (self._kind, row.object_id, row.revision, row.digest, key, revision, event, digest))
