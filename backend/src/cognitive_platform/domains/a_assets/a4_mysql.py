"""MySQL persistence for A4's derived documents, using only A4-owned storage."""

from contextlib import closing, contextmanager
import json

from mysql.connector import Error, IntegrityError, errorcode

from .a4_model import A4Error


class MySQLProjection:
    def __init__(self, connect):
        self._connect = connect

    @contextmanager
    def _transaction(self, *, readonly=False):
        try:
            with closing(self._connect()) as connection:
                connection.start_transaction(isolation_level="READ COMMITTED", readonly=readonly)
                with connection.cursor(buffered=True) as cursor:
                    try:
                        yield cursor
                        connection.commit()
                    except BaseException:
                        connection.rollback()
                        raise
        except Error:
            pass
        else:
            return
        raise A4Error("UNAVAILABLE")

    def read(self, asset_ids):
        if not asset_ids:
            return {}
        slots = ", ".join(["%s"] * len(asset_ids))
        with self._transaction(readonly=True) as cursor:
            cursor.execute(
                f"SELECT asset_id, generation, fingerprint, document FROM a4_search_projection WHERE asset_id IN ({slots})",
                tuple(asset_ids),
            )
            return {key: (generation, fingerprint, json.loads(document) if document is not None else None)
                    for key, generation, fingerprint, document in cursor.fetchall()}

    def compare_and_set(self, asset_id, previous, fingerprint, document):
        payload = json.dumps(document, ensure_ascii=True, allow_nan=False) if document is not None else None
        with self._transaction() as cursor:
            if previous is None:
                try:
                    cursor.execute(
                        "INSERT INTO a4_search_projection (asset_id, generation, fingerprint, document) VALUES (%s, 1, %s, %s)",
                        (asset_id, fingerprint, payload),
                    )
                except IntegrityError as error:
                    if error.errno != errorcode.ER_DUP_ENTRY:
                        raise
                    return False
            else:
                cursor.execute(
                    "UPDATE a4_search_projection SET generation = generation + 1, fingerprint = %s, document = %s "
                    "WHERE asset_id = %s AND generation = %s",
                    (fingerprint, payload, asset_id, previous),
                )
            return cursor.rowcount == 1
