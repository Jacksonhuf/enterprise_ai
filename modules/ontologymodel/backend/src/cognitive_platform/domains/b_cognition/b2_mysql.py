"""Persist B2 records through its own MySQL connection factory."""

from contextlib import contextmanager, suppress

from mysql.connector import Error, errorcode

from .b2_model import B2Error, DEFINITIONS, Key, Snapshot, fingerprint


_SELECT = """
    SELECT v.kind, v.object_id, v.revision, v.digest, v.definition_json
      FROM b2_object o JOIN b2_version v ON v.kind = o.kind AND v.object_id = o.object_id
"""


def _snapshot(row):
    if row is None:
        return None
    try:
        key = Key(kind=row["kind"], object_id=row["object_id"])
        content = DEFINITIONS[key.kind].model_validate_json(row["definition_json"])
        if fingerprint(content) != row["digest"]:
            raise ValueError
        return Snapshot(key, row["revision"], row["digest"], content)
    except (ValueError, KeyError):
        raise B2Error("STORAGE_ERROR") from None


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
            yield _Store(cursor)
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
                code = "COMMIT_OUTCOME_UNKNOWN"
            elif failure.errno in (errorcode.ER_DUP_ENTRY, errorcode.ER_LOCK_DEADLOCK, errorcode.ER_LOCK_WAIT_TIMEOUT):
                code = "WRITE_CONFLICT"
            else:
                code = "STORAGE_ERROR"
        finally:
            if cursor is not None:
                with suppress(Exception):
                    cursor.close()
            if connection is not None:
                with suppress(Exception):
                    connection.close()
        raise B2Error(code) from None


class _Store:
    def __init__(self, cursor):
        self._cursor = cursor

    def bound_revision(self, key, draft_key, draft_revision):
        self._cursor.execute(
            """SELECT revision FROM b2_metric_review_event
                WHERE kind='METRIC' AND object_id=%s AND draft_key=%s AND draft_revision=%s
                  AND purpose IN ('RESULT','FACTS')""",
            (key.object_id, draft_key, draft_revision))
        row = self._cursor.fetchone()
        return row["revision"] if row else None

    def metric_event(self, key, revision, purpose):
        self._cursor.execute(
            """SELECT version_digest, draft_key, draft_revision, event_json, event_digest
                 FROM b2_metric_review_event
                WHERE kind='METRIC' AND object_id=%s AND revision=%s AND purpose=%s""",
            (key.object_id, revision, purpose))
        return self._cursor.fetchone()

    def append_metric_event(self, event):
        ref = event.grant.reference
        self._cursor.execute(
            """INSERT INTO b2_metric_review_event
                 (kind,object_id,revision,purpose,version_digest,draft_key,draft_revision,event_json,event_digest)
               VALUES ('METRIC',%s,%s,%s,%s,%s,%s,%s,%s)""",
            (ref.object_id, ref.revision, event.purpose, ref.digest, event.draft_key, event.draft_revision,
             event.model_dump_json(), fingerprint(event)))

    def rule_event(self, key, revision):
        self._cursor.execute(
            """SELECT version_digest, draft_key, draft_revision, event_json, event_digest
                 FROM b2_rule_review_event WHERE kind='RULE' AND object_id=%s AND revision=%s""",
            (key.object_id, revision))
        return self._cursor.fetchone()

    def rule_revision(self, key, draft_key, draft_revision):
        self._cursor.execute(
            """SELECT revision FROM b2_rule_review_event WHERE kind='RULE' AND object_id=%s
                  AND draft_key=%s AND draft_revision=%s""", (key.object_id, draft_key, draft_revision))
        row = self._cursor.fetchone()
        return row["revision"] if row else None

    def append_rule_event(self, event):
        ref = event.grant.reference
        self._cursor.execute(
            """INSERT INTO b2_rule_review_event
                 (kind,object_id,revision,version_digest,draft_key,draft_revision,event_json,event_digest)
               VALUES ('RULE',%s,%s,%s,%s,%s,%s,%s)""",
            (ref.object_id, ref.revision, ref.digest, event.draft_key, event.draft_revision,
             event.model_dump_json(), fingerprint(event)))

    def review_event(self, reference):
        self._cursor.execute(
            """SELECT event_no, version_digest, actor_digest, grant_json, decision_json, decision_digest
                 FROM b2_term_review_event
                WHERE kind = 'TERM' AND object_id = %s AND revision = %s
                ORDER BY event_no DESC LIMIT 1""", (reference.object_id, reference.revision))
        return self._cursor.fetchone()

    def append_review(self, grant, decision, actor_digest):
        reference = grant.reference
        self._cursor.execute(
            """INSERT INTO b2_term_review_event
                 (kind, object_id, revision, event_no, version_digest, actor_digest,
                  grant_json, decision_json, decision_digest)
               VALUES ('TERM', %s, %s, %s, %s, %s, %s, %s, %s)""",
            (reference.object_id, reference.revision, decision.revision, reference.digest, actor_digest,
             grant.model_dump_json(), decision.model_dump_json(), fingerprint(decision)))

    def lock_terms(self):
        self._cursor.execute("SELECT guard_id FROM b2_term_guard WHERE guard_id = 1 FOR UPDATE")
        if self._cursor.fetchone() is None:
            raise B2Error("STORAGE_ERROR")

    def get(self, key, revision=None, *, lock=False):
        args = (key.kind, key.object_id)
        if revision is None:
            predicate = "v.revision = o.current_revision"
        else:
            predicate = "v.revision = %s"
            args += (revision,)
        self._cursor.execute(_SELECT + f" WHERE o.kind = %s AND o.object_id = %s AND {predicate}"
                             + (" FOR UPDATE OF o" if lock else ""), args)
        return _snapshot(self._cursor.fetchone())

    def current(self, kind, domains, after):
        statement = _SELECT + " WHERE v.revision = o.current_revision AND o.kind = %s"
        args = (kind,)
        if domains:
            statement += " AND o.domain_key IN (" + ", ".join("%s" for _ in domains) + ")"
            args += domains
        if after is not None:
            statement += " AND o.object_id > %s"
            args += (after,)
        self._cursor.execute(statement + " ORDER BY o.object_id", args)
        return map(_snapshot, self._cursor.fetchall())

    def append(self, snapshot):
        key = snapshot.key.kind, snapshot.key.object_id
        values = (snapshot.definition.domain, snapshot.revision, *key)
        if snapshot.revision == 1:
            self._cursor.execute(
                "INSERT INTO b2_object (domain_key, current_revision, kind, object_id) VALUES (%s, %s, %s, %s)",
                values,
            )
        else:
            self._cursor.execute(
                "UPDATE b2_object SET domain_key = %s, current_revision = %s WHERE kind = %s AND object_id = %s",
                values,
            )
        self._cursor.execute(
            "INSERT INTO b2_version (kind, object_id, revision, digest, definition_json) VALUES (%s, %s, %s, %s, %s)",
            (*key, snapshot.revision, snapshot.digest, snapshot.definition.model_dump_json()),
        )
