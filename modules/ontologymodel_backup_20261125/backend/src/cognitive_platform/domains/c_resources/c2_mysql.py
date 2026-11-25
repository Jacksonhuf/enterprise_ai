"""MySQL persistence for C2 only. The caller supplies a platform DB connection."""

from contextlib import contextmanager

from .c2_model import Configuration, RuntimeStatus


class MySQLRuntimeRepository:
    def __init__(self, connect):
        self._connect = connect

    @contextmanager
    def transaction(self, key, *, readonly=False):
        connection = self._connect()
        cursor = None
        try:
            connection.start_transaction(readonly=readonly)
            cursor = connection.cursor()
            parameters = (key.asset_id, key.mapping_id)
            if not readonly:
                cursor.execute(
                    "INSERT INTO c2_runtime_slot (asset_id, mapping_id) VALUES (%s, %s) "
                    "ON DUPLICATE KEY UPDATE asset_id = asset_id", parameters,
                )
            lock = "" if readonly else " FOR UPDATE"
            cursor.execute(
                "SELECT current_revision, last_revision FROM c2_runtime_slot "
                "WHERE asset_id = %s AND mapping_id = %s" + lock, parameters,
            )
            row = cursor.fetchone() or (None, 0)
            yield _Slot(cursor, parameters, *row)
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            try:
                if cursor is not None:
                    cursor.close()
            finally:
                connection.close()


class _Slot:
    def __init__(self, cursor, key, current, last):
        self._cursor = cursor
        self._key = key
        self.current = current
        self.last = last

    def get(self, revision):
        if revision is None:
            return None
        self._cursor.execute(
            "SELECT configuration, runtime_status FROM c2_runtime_config "
            "WHERE asset_id = %s AND mapping_id = %s AND revision = %s",
            (*self._key, revision),
        )
        row = self._cursor.fetchone()
        if row is None:
            return None
        return Configuration.model_validate_json(row[0]), RuntimeStatus.model_validate_json(row[1])

    def append(self, config, status):
        revision = config.ref.revision
        self._cursor.execute(
            "INSERT INTO c2_runtime_config (asset_id, mapping_id, revision, configuration, runtime_status) "
            "VALUES (%s, %s, %s, %s, %s)",
            (*self._key, revision, config.model_dump_json(), status.model_dump_json()),
        )
        self._cursor.execute(
            "UPDATE c2_runtime_slot SET last_revision = %s WHERE asset_id = %s AND mapping_id = %s",
            (revision, *self._key),
        )
        self.last = revision

    def save(self, status):
        self._cursor.execute(
            "UPDATE c2_runtime_config SET runtime_status = %s "
            "WHERE asset_id = %s AND mapping_id = %s AND revision = %s",
            (status.model_dump_json(), *self._key, status.ref.revision),
        )

    def select(self, revision):
        self._cursor.execute(
            "UPDATE c2_runtime_slot SET current_revision = %s WHERE asset_id = %s AND mapping_id = %s",
            (revision, *self._key),
        )
        self.current = revision
