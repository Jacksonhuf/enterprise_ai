"""Explicit transaction boundary; the connection factory selects the metadata schema."""

from contextlib import contextmanager, suppress

from mysql.connector import Error
from pydantic import ValidationError

from .a5_associations import OrdinaryAssociation
from .a5_model import A5Error, FormalRevision, PublicationRecord, Snapshot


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


class MySQLPublicationJournal:
    """A5-owned operation journal. Uses the same repository as A5Service."""

    def __init__(self, repository: MySQLRepository):
        self._repository = repository

    def claim(self, operation):
        with self._repository.transaction() as store:
            return store.claim_operation(operation)

    def read(self, operation_id):
        with self._repository.transaction(readonly=True) as store:
            return store.read_operation(operation_id)

    def finish(self, operation_id, failure_code):
        with self._repository.transaction() as store:
            store.finish_operation(operation_id, failure_code)


class _Store:
    def __init__(self, cursor):
        self._cursor = cursor

    @staticmethod
    def _edge(row):
        try:
            edge = OrdinaryAssociation.model_validate_json(row[1])
        except ValidationError:
            raise A5Error("STORAGE_ERROR") from None
        if edge.association_id != row[0]:
            raise A5Error("STORAGE_ERROR")
        return edge

    def insert_association(self, edge):
        self._cursor.execute(
            "INSERT INTO a5_ordinary_association (association_id, source_asset_id, association_json) "
            "VALUES (%s, %s, %s)", (edge.association_id, edge.source.asset_id, edge.model_dump_json()),
        )

    def get_association(self, association_id):
        self._cursor.execute(
            "SELECT association_id, association_json FROM a5_ordinary_association "
            "WHERE association_id = %s AND withdrawn_at IS NULL", (association_id,),
        )
        row = self._cursor.fetchone()
        return self._edge(row) if row is not None else None

    def outgoing_associations(self, asset_id):
        return self.active_associations((asset_id,))

    def active_associations(self, asset_ids, *, target_ids=None):
        slots = ", ".join(["%s"] * len(asset_ids))
        targets = ""
        if target_ids is not None:
            target_slots = ", ".join(["%s"] * len(target_ids))
            targets = f" AND JSON_UNQUOTE(JSON_EXTRACT(association_json, '$.target.asset_id')) IN ({target_slots})"
        self._cursor.execute(
            "SELECT association_id, association_json FROM a5_ordinary_association "
            f"WHERE source_asset_id IN ({slots}) AND withdrawn_at IS NULL{targets} ORDER BY association_id",
            (*asset_ids, *(target_ids or ())),
        )
        return tuple(self._edge(row) for row in self._cursor.fetchall())

    def withdraw_association(self, association_id):
        self._cursor.execute(
            "UPDATE a5_ordinary_association SET withdrawn_at = CURRENT_TIMESTAMP(6) "
            "WHERE association_id = %s AND withdrawn_at IS NULL", (association_id,),
        )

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

    def get_formal_revision(self, mapping_id):
        self._cursor.execute(
            "SELECT revision, generation, status FROM a5_mapping_formal WHERE mapping_id = %s",
            (mapping_id.encode("ascii"),),
        )
        row = self._cursor.fetchone()
        if row is None:
            return None
        try:
            return FormalRevision(mapping_id=mapping_id, revision=row[0], generation=row[1], status=row[2])
        except ValidationError:
            raise A5Error("STORAGE_ERROR") from None

    def set_formal_revision(self, release, expected_generation):
        key = release.mapping_id.encode("ascii")
        values = (release.revision, release.generation, release.status, key)
        if expected_generation == 0:
            try:
                self._cursor.execute(
                    "INSERT INTO a5_mapping_formal (revision, generation, status, mapping_id) VALUES (%s, %s, %s, %s)",
                    values,
                )
                return
            except Error as failure:
                if failure.errno != 1062:
                    raise
            raise A5Error("WRITE_CONFLICT")
        self._cursor.execute(
            "UPDATE a5_mapping_formal SET revision = %s, generation = %s, status = %s "
            "WHERE mapping_id = %s AND generation = %s",
            (*values, expected_generation),
        )
        if self._cursor.rowcount != 1:
            raise A5Error("WRITE_CONFLICT")

    def claim_operation(self, operation):
        try:
            self._cursor.execute(
                "INSERT INTO a5_publish_operation "
                "(operation_id, owner_ref, mapping_id, revision, expected_generation, mapping_digest, details) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (operation.operation_id, operation.owner_ref, operation.mapping_id.encode("ascii"),
                 operation.revision, operation.expected_generation, operation.mapping_digest, operation.details),
            )
        except Error as failure:
            if failure.errno != 1062:
                raise
            return False
        return True

    def read_operation(self, operation_id):
        self._cursor.execute(
            "SELECT owner_ref, details, published, finished, failure_code FROM a5_publish_operation "
            "WHERE operation_id = %s", (operation_id,),
        )
        row = self._cursor.fetchone()
        if row is not None:
            return PublicationRecord(row[0], row[1], bool(row[2]), bool(row[3]), row[4])
        return None

    def mark_operation_published(self, operation_id, owner_ref, release, mapping_digest):
        self._cursor.execute(
            "UPDATE a5_publish_operation SET published = TRUE "
            "WHERE operation_id = %s AND owner_ref = %s AND mapping_id = %s AND revision = %s "
            "AND expected_generation = %s AND mapping_digest = %s AND published = FALSE AND finished = FALSE",
            (operation_id, owner_ref, release.mapping_id.encode("ascii"), release.revision,
             release.generation - 1, mapping_digest),
        )
        if self._cursor.rowcount != 1:
            raise A5Error("OPERATION_CONFLICT")

    def finish_operation(self, operation_id, failure_code):
        self._cursor.execute(
            "UPDATE a5_publish_operation SET finished = TRUE, failure_code = %s "
            "WHERE operation_id = %s AND finished = FALSE", (failure_code, operation_id),
        )
        if self._cursor.rowcount != 1:
            raise A5Error("OPERATION_CONFLICT")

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
