"""MySQL persistence for C1-owned metadata tables."""

from contextlib import contextmanager, suppress
from dataclasses import asdict
import json

from mysql.connector import Error

from .c1_model import C1Error, Derivative, Relational


def _placeholders(values):
    return ", ".join("%s" for _ in values)


class MySQLRepository:
    def __init__(self, connect):
        self._connect = connect

    @contextmanager
    def transaction(self, *, readonly=False):
        connection = cursor = None
        try:
            connection = self._connect()
            connection.start_transaction(isolation_level="REPEATABLE READ", readonly=readonly)
            cursor = connection.cursor(buffered=True, dictionary=True)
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
                failure.errno if isinstance(failure, Error) else None, "STORAGE_ERROR"
            )
        finally:
            for handle in (cursor, connection):
                if handle is not None:
                    with suppress(Error):
                        handle.close()
        try:
            raise C1Error(code) from None
        except C1Error as failure:
            failure.__context__ = None
            raise


class _Store:
    def __init__(self, cursor):
        self._cursor = cursor

    def _write(self, statement, parameters):
        self._cursor.execute(statement, parameters)
        return self._cursor.rowcount

    def _query(self, statement, parameters):
        self._cursor.execute(statement, parameters)
        return self._cursor.fetchall()

    def source_kind(self, source_id):
        rows = self._query("SELECT kind FROM c1_source WHERE source_id = %s", (source_id,))
        return rows[0]["kind"] if rows else None

    def resource_kinds(self, resource_ids):
        if not resource_ids:
            return {}
        rows = self._query(
            f"SELECT resource_id, kind FROM c1_resource WHERE resource_id IN ({_placeholders(resource_ids)})",
            resource_ids,
        )
        return {row["resource_id"]: row["kind"] for row in rows}

    def insert_source(self, source):
        self._write(
            """INSERT INTO c1_source (source_id, kind, title, host, port, credential_ref)
               VALUES (%s, %s, %s, %s, %s, %s)""",
            (source.source_id, source.kind, source.title, source.host, source.port, source.credential_ref),
        )

    def update_source(self, source, revision):
        return self._write(
            """UPDATE c1_source SET title = %s, host = %s, port = %s, credential_ref = %s,
                      revision = revision + 1 WHERE source_id = %s AND revision = %s""",
            (source.title, source.host, source.port, source.credential_ref, source.source_id, revision),
        )

    def set_enabled(self, source_id, revision, enabled):
        return self._write(
            """UPDATE c1_source SET enabled = %s, revision = revision + 1
               WHERE source_id = %s AND revision = %s AND enabled <> %s""",
            (enabled, source_id, revision, enabled),
        )

    def check_source(self, source_id, revision):
        rows = self._query("SELECT revision, enabled FROM c1_source WHERE source_id = %s FOR SHARE",
                           (source_id,))
        if not rows or rows[0]["revision"] != revision:
            raise C1Error("WRITE_CONFLICT")
        if not rows[0]["enabled"]:
            raise C1Error("SOURCE_DISABLED")

    def list_sources(self, source_ids, query):
        # 001 installations remain readable until 002 is applied. Project only known keys.
        statement = f"""SELECT *
                       FROM c1_source WHERE source_id IN ({_placeholders(source_ids)})"""
        parameters = list(source_ids)
        if query is not None:
            statement += " AND (LOCATE(%s, title) > 0 OR LOCATE(%s, CONVERT(source_id USING utf8mb4)) > 0)"
            parameters.extend((query, query))
        rows = self._query(statement + " ORDER BY source_id", tuple(parameters))
        fields = ("source_id", "kind", "title", "host", "port", "credential_ref", "revision", "enabled")
        return [{key: row[key] for key in fields if key in row} for row in rows]

    def insert_resource(self, resource):
        self._write(
            """INSERT INTO c1_resource (source_id, title, supply_mode, document_id, location, kind, resource_id)
               VALUES (%s, %s, %s, %s, %s, %s, %s)""",
            self._resource_values(resource) + (resource.kind, resource.resource_id),
        )
        self._insert_origins(resource)

    def lock_binding(self, resource_id, revision):
        rows = self._query("SELECT source_id, location FROM c1_resource WHERE resource_id = %s AND revision = %s FOR UPDATE",
                           (resource_id, revision))
        if not rows:
            raise C1Error("WRITE_CONFLICT")
        return dict(source_id=rows[0]["source_id"], location=json.loads(rows[0]["location"]),
                    origins=self.origin_ids(resource_id))

    def origin_ids(self, resource_id):
        rows = self._query("SELECT origin_resource_id FROM c1_resource_origin WHERE resource_id = %s",
                           (resource_id,))
        return tuple(r["origin_resource_id"] for r in rows)

    def update_resource(self, resource, revision):
        changed = self._write(
            """UPDATE c1_resource SET source_id = %s, title = %s, supply_mode = %s,
                      document_id = %s, location = %s, revision = revision + 1
               WHERE resource_id = %s AND revision = %s""",
            self._resource_values(resource) + (resource.resource_id, revision),
        )
        if changed:
            self._write("DELETE FROM c1_resource_origin WHERE resource_id = %s", (resource.resource_id,))
            self._insert_origins(resource)
        return changed

    @staticmethod
    def _resource_values(resource):
        location = asdict(resource.location)
        for key in ("description", "document_type", "author", "supply_mode"):
            if location.get(key) is None:
                location.pop(key, None)
        supply_mode = location.pop("supply_mode") if type(resource.location) is Relational else None
        document_id = location.pop("document_id") if type(resource.location) is Derivative else None
        location.pop("kind", None)
        return (resource.source_id, resource.title, supply_mode, document_id,
                json.dumps(location, ensure_ascii=False, separators=(",", ":")))

    def _insert_origins(self, resource):
        if resource.origins:
            self._cursor.executemany(
                "INSERT INTO c1_resource_origin (resource_id, origin_resource_id, batch_id) VALUES (%s, %s, %s)",
                [(resource.resource_id, item.resource_id, item.batch_id) for item in resource.origins],
            )

    def list_resources(self, resource_ids, source_ids, *, kind, mode, document_id, query, primary_only):
        predicates = [f"resource_id IN ({_placeholders(resource_ids)})"]
        parameters = list(resource_ids)
        if source_ids:
            predicates.append(f"source_id IN ({_placeholders(source_ids)})")
            parameters.extend(source_ids)
        for column, value in (("kind", kind), ("supply_mode", mode), ("document_id", document_id)):
            if value is not None:
                predicates.append(f"{column} = %s")
                parameters.append(value)
        if primary_only:
            predicates.append("document_id IS NULL")
        if query is not None:
            predicates.append("(LOCATE(%s, title) > 0 OR LOCATE(%s, CONVERT(resource_id USING utf8mb4)) > 0)")
            parameters.extend((query, query))
        where = " AND ".join(predicates)
        rows = self._query(
            "SELECT resource_id, source_id, kind, title, supply_mode, document_id, location, revision "
            f"FROM c1_resource WHERE {where} ORDER BY resource_id",
            tuple(parameters),
        )
        for row in rows:
            try:
                row["location"] = json.loads(row["location"])
            except (ValueError, TypeError):
                raise C1Error("STORAGE_ERROR") from None
        return rows

    def list_origins(self, resource_ids, visible_ids):
        if not resource_ids or not visible_ids:
            return []
        return self._query(
            f"""SELECT resource_id, origin_resource_id, batch_id FROM c1_resource_origin
                WHERE resource_id IN ({_placeholders(resource_ids)})
                  AND origin_resource_id IN ({_placeholders(visible_ids)})
                ORDER BY resource_id, origin_resource_id""",
            (*resource_ids, *visible_ids),
        )
