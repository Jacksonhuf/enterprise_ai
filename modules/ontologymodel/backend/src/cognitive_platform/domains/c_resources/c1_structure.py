"""Native MySQL metadata for one registered C1 relation."""

from collections import defaultdict
from contextlib import closing
from dataclasses import astuple, dataclass
from datetime import datetime
from hashlib import sha256
import json
from typing import Callable

from mysql.connector.abstracts import MySQLConnectionAbstract

from .c1_model import C1Error, DataSource, Relational, text


@dataclass(frozen=True)
class NativeColumn:
    position: int
    name: str
    data_type: str
    column_type: str
    character_length: int | None
    precision: int | None
    scale: int | None
    datetime_precision: int | None
    collation: str | None
    nullable: bool
    comment: str


@dataclass(frozen=True)
class NativeRelation:
    object_type: str
    columns: tuple[NativeColumn, ...]
    primary_key: tuple[str, ...]
    unique_keys: tuple[tuple[str, tuple[tuple[str, int | None], ...]], ...]
    foreign_keys: tuple[tuple[str, str, str, tuple[tuple[str, str], ...]], ...]
    comment: str

    @property
    def digest(self):
        # Comments, observation time, and resource bindings are independent of physical shape.
        payload = (self.object_type, tuple(astuple(column)[:-1] for column in self.columns),
                   self.primary_key, self.unique_keys, self.foreign_keys)
        return sha256(json.dumps(payload, separators=(",", ":")).encode()).hexdigest()


@dataclass(frozen=True)
class RelationObservation:
    source_id: str
    source_revision: int
    resource_id: str
    revision: int
    database: str
    table: str
    native: NativeRelation
    observed_at: datetime


@dataclass(frozen=True)
class RelationReadiness:
    """One live observation. The stable reference identifies the checked binding, not a lease."""

    relation: RelationObservation
    availability_ref: str


def _metadata(cursor, statement, params):
    cursor.execute(statement, params)
    return cursor.fetchall()


def _ordered_parts(parts):
    ordered = sorted(parts, key=lambda item: item[0])
    if [item[0] for item in ordered] != list(range(1, len(parts) + 1)):
        raise C1Error("STRUCTURE_UNAVAILABLE")
    return ordered


class MySQLRelationReader:
    """The host supplies a scoped connection for the registered source and database."""

    def __init__(self, connect: Callable[[DataSource, str], MySQLConnectionAbstract]):
        self._connect = connect

    def read(self, source: DataSource, location: Relational) -> NativeRelation:
        return self._read(source, location, probe=False)

    def read_available(self, source: DataSource, location: Relational) -> NativeRelation:
        return self._read(source, location, probe=True)

    def tables(self, source: DataSource, database: str, allowed: frozenset[str]):
        """Intersect host-approved names with the physical catalog. Never scan unrelated schemas."""
        if not allowed:
            return []
        if type(allowed) is not frozenset or len(allowed) > 1024:
            raise C1Error("STRUCTURE_UNAVAILABLE")
        for name in allowed:
            Relational(database, name, "TABLE", "REFERENCED").validate()
        with closing(self._connect(source, database)) as connection:
            connection.start_transaction(isolation_level="REPEATABLE READ", readonly=True)
            with closing(connection.cursor()) as cursor:
                if _metadata(cursor, "SELECT DATABASE()", ()) != [(database,)]:
                    raise C1Error("STRUCTURE_UNAVAILABLE")
                marks = ",".join("%s" for _ in allowed)
                rows = _metadata(cursor, "SELECT TABLE_SCHEMA,TABLE_NAME,TABLE_TYPE FROM information_schema.TABLES "
                                 f"WHERE TABLE_SCHEMA=%s AND TABLE_NAME IN ({marks}) ORDER BY TABLE_NAME",
                                 (database, *sorted(allowed)))
        types = {"BASE TABLE": "TABLE", "VIEW": "VIEW"}
        return [dict(object_name=name, object_type=types[kind]) for schema, name, kind in rows
                if schema == database and name in allowed and kind in types]

    def _read(self, source, location, *, probe):
        target = (location.database, location.object_name)
        with closing(self._connect(source, location.database)) as connection:
            connection.start_transaction(isolation_level="REPEATABLE READ", readonly=True)
            with closing(connection.cursor()) as cursor:
                if _metadata(cursor, "SELECT DATABASE()", ()) != [(location.database,)]:
                    raise C1Error("STRUCTURE_UNAVAILABLE")
                tables = _metadata(cursor, "SELECT TABLE_SCHEMA,TABLE_NAME,TABLE_TYPE,TABLE_COMMENT "
                                   "FROM information_schema.TABLES WHERE TABLE_SCHEMA=%s AND TABLE_NAME=%s", target)
                expected_type = "BASE TABLE" if location.object_type == "TABLE" else "VIEW"
                if len(tables) != 1 or tables[0][:3] != (*target, expected_type):
                    raise C1Error("STRUCTURE_UNAVAILABLE")
                if probe:
                    # Require projection privileges and exercise the relation without returning data.
                    table = ".".join("`" + part.replace("`", "``") + "`" for part in target)
                    if (_metadata(cursor, f"SELECT * FROM {table} LIMIT 0", ()) != []
                            or _metadata(cursor, f"SELECT 1 FROM {table} LIMIT 1", ()) not in ([], [(1,)])):
                        raise C1Error("STRUCTURE_UNAVAILABLE")
                rows = _metadata(cursor, "SELECT ORDINAL_POSITION,COLUMN_NAME,DATA_TYPE,COLUMN_TYPE,"
                                 "CHARACTER_MAXIMUM_LENGTH,NUMERIC_PRECISION,NUMERIC_SCALE,DATETIME_PRECISION,"
                                 "COLLATION_NAME,IS_NULLABLE,COLUMN_COMMENT FROM information_schema.COLUMNS "
                                 "WHERE TABLE_SCHEMA=%s AND TABLE_NAME=%s", target)
                indexes = _metadata(cursor, "SELECT INDEX_NAME,SEQ_IN_INDEX,COLUMN_NAME,SUB_PART "
                                    "FROM information_schema.STATISTICS WHERE TABLE_SCHEMA=%s AND TABLE_NAME=%s "
                                    "AND NON_UNIQUE=0", target)
                references = _metadata(cursor, "SELECT CONSTRAINT_NAME,ORDINAL_POSITION,COLUMN_NAME,"
                                       "REFERENCED_TABLE_SCHEMA,REFERENCED_TABLE_NAME,REFERENCED_COLUMN_NAME "
                                       "FROM information_schema.KEY_COLUMN_USAGE WHERE TABLE_SCHEMA=%s AND TABLE_NAME=%s "
                                       "AND REFERENCED_TABLE_NAME IS NOT NULL", target)

        columns = []
        for *definition, nullable, comment in _ordered_parts(rows):
            if nullable not in ("YES", "NO"):
                raise C1Error("STRUCTURE_UNAVAILABLE")
            if comment:
                text(comment, 1024)
            columns.append(NativeColumn(*definition, nullable == "YES", comment))
        names = {column.name for column in columns}
        if not names or len(names) != len(columns):
            raise C1Error("STRUCTURE_UNAVAILABLE")
        keys = defaultdict(list)
        for name, position, column, prefix in indexes:
            # Functional indexes have no column identity in STATISTICS.
            if column not in names:
                raise C1Error("STRUCTURE_UNAVAILABLE")
            keys[name].append((position, column, prefix))
        primary = tuple(column for _, column, _ in _ordered_parts(keys.pop("PRIMARY", [])))
        unique = tuple((name, tuple((column, prefix) for _, column, prefix in _ordered_parts(parts)))
                       for name, parts in sorted(keys.items()))
        foreign = defaultdict(list)
        for name, position, column, schema, table, referenced in references:
            if column not in names or not all((schema, table, referenced)):
                raise C1Error("STRUCTURE_UNAVAILABLE")
            foreign[name, schema, table].append((position, column, referenced))
        bound = tuple((name, schema, table, tuple((col, remote) for _, col, remote in _ordered_parts(parts)))
                      for (name, schema, table), parts in sorted(foreign.items()))
        comment = tables[0][3]
        if comment:
            text(comment, 2048)
        return NativeRelation(location.object_type, tuple(columns), primary, unique, bound, comment)
