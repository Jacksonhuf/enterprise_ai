"""Explicit transaction boundary; the connection factory selects the metadata schema."""

from contextlib import contextmanager, suppress

from mysql.connector import Error
from pydantic import ValidationError

from .a5_model import A5Error, Snapshot


class MySQLRepository:
    def __init__(self, connect):
        self._connect = connect

    @contextmanager
    def transaction(self, *, readonly=False):
        connection = cursor = None
        try:
            connection = self._connect()
            connection.start_transaction(isolation_level="REPEATABLE READ", readonly=readonly)
            cursor = connection.cursor(buffered=True)
            yield _Store(cursor)
            connection.commit()
            return
        except BaseException as failure:
            if connection is not None:
                with suppress(Error):
                    connection.rollback()
            if not isinstance(failure, Error) and (connection is not None or not isinstance(failure, Exception)):
                raise
            code = {1062: "ALREADY_EXISTS", 1205: "WRITE_CONFLICT", 1213: "WRITE_CONFLICT"}.get(
                getattr(failure, "errno", None), "STORAGE_ERROR",
            )
        finally:
            for handle in (cursor, connection):
                if handle is not None:
                    with suppress(Error):
                        handle.close()
        try:
            raise A5Error(code) from None
        except A5Error as failure:
            failure.__context__ = None
            raise


class _Store:
    def __init__(self, cursor):
        self._cursor = cursor

    def get(self, mapping_id, revision=None):
        key = mapping_id.encode("ascii")
        if revision is None:
            self._cursor.execute(
                "SELECT r.revision, r.snapshot FROM a5_mapping m JOIN a5_mapping_revision r "
                "ON r.mapping_id = m.mapping_id AND r.revision = m.current_revision WHERE m.mapping_id = %s", (key,),
            )
        else:
            self._cursor.execute(
                "SELECT revision, snapshot FROM a5_mapping_revision WHERE mapping_id = %s AND revision = %s",
                (key, revision),
            )
        row = self._cursor.fetchone()
        if row is None:
            return None
        try:
            snapshot = Snapshot.model_validate_json(row[1])
        except ValidationError:
            raise A5Error("STORAGE_ERROR") from None
        if (snapshot.mapping_id, snapshot.revision) != (mapping_id, row[0]):
            raise A5Error("STORAGE_ERROR")
        return snapshot

    def append(self, snapshot, expected):
        key = snapshot.mapping_id.encode("ascii")
        if expected is None:
            self._cursor.execute("INSERT INTO a5_mapping (mapping_id, current_revision) VALUES (%s, %s)", (key, 1))
        else:
            self._cursor.execute(
                "UPDATE a5_mapping SET current_revision = %s WHERE mapping_id = %s AND current_revision = %s",
                (snapshot.revision, key, expected),
            )
            if self._cursor.rowcount != 1:
                raise A5Error("WRITE_CONFLICT")
        self._cursor.execute(
            "INSERT INTO a5_mapping_revision (mapping_id, revision, snapshot) VALUES (%s, %s, %s)",
            (key, snapshot.revision, snapshot.model_dump_json()),
        )
