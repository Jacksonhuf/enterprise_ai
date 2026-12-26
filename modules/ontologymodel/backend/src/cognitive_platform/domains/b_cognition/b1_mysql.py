from contextlib import contextmanager, suppress
from hashlib import sha256
import json

from mysql.connector import Error, IntegrityError

from .b1_model import B1Error


def _json(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _bytes(value):
    return value.encode("utf-8")


def _text(value):
    return bytes(value).decode("utf-8")


def _params(values):
    return ",".join(["%s"] * len(values)) or "NULL"


_CURRENT_ANNOTATION = """
    LEFT JOIN b1_annotation a ON a.version_id = e.version_id AND a.iri = e.iri
      AND a.revision = (SELECT MAX(history.revision) FROM b1_annotation history
                        WHERE history.version_id = e.version_id AND history.iri = e.iri)
"""


class MySQLRepository:
    def __init__(self, connect):
        self._connect = connect

    @contextmanager
    def transaction(self):
        connection = cursor = None
        try:
            connection = self._connect()
            connection.start_transaction(isolation_level="REPEATABLE READ")
            cursor = connection.cursor(buffered=True, dictionary=True)
            yield _Store(cursor)
            connection.commit()
            return
        except BaseException as error:
            if connection is not None:
                with suppress(Error):
                    connection.rollback()
            if not isinstance(error, Error):
                raise
        finally:
            for resource in (cursor, connection):
                if resource is not None:
                    with suppress(Error):
                        resource.close()
        try:
            raise B1Error("STORAGE_ERROR") from None
        except B1Error as failure:
            failure.__context__ = None
            raise


class _Store:
    def __init__(self, cursor):
        self.cursor = cursor

    def execute(self, sql, params):
        self.cursor.execute(sql, params)

    def one(self, sql, params):
        self.execute(sql, params)
        return self.cursor.fetchone()

    def all(self, sql, params):
        self.execute(sql, params)
        return self.cursor.fetchall()

    def register(self, key, label):
        try:
            self.execute("INSERT INTO b1_model (domain_key, model_key, label) VALUES (%s, %s, %s)",
                         (_bytes(key.domain), _bytes(key.model), label))
        except IntegrityError as error:
            if error.errno != 1062:
                raise
        else:
            return {"key": key, "label": label}
        raise B1Error("MODEL_CONFLICT")

    def model(self, key, lock=False):
        sql = "SELECT label FROM b1_model WHERE domain_key = %s AND model_key = %s"
        row = self.one(sql + (" FOR UPDATE" if lock else ""), (_bytes(key.domain), _bytes(key.model)))
        return {"key": key, **row} if row is not None else None

    def list_versions(self, key, after, limit):
        rows = self.all("""SELECT version_key FROM b1_version
                           WHERE model_key = %s AND version_key > %s
                           ORDER BY version_key LIMIT %s""",
                        (_bytes(key.model), _bytes(after), limit))
        return [_text(row["version_key"]) for row in rows]

    def version(self, key, lock=False):
        sql = """SELECT v.id, v.digest, v.validation FROM b1_version v JOIN b1_model m ON v.model_key = m.model_key
                 WHERE m.domain_key = %s AND m.model_key = %s AND v.version_key = %s"""
        row = self.one(sql + (" FOR UPDATE OF v" if lock else ""),
                       (_bytes(key.model.domain), _bytes(key.model.model), _bytes(key.version)))
        if row is not None:
            row["validation"] = tuple(json.loads(row["validation"]))
        return row

    def insert_package(self, key, digest, members, validation, index):
        self.execute("INSERT INTO b1_version (model_key, version_key, digest, validation, graph_metadata) VALUES (%s,%s,%s,%s,%s)",
                     (_bytes(key.model.model), _bytes(key.version), digest, _json(validation), _json(self.metadata(index))))
        version_id = self.cursor.lastrowid
        self.cursor.executemany("INSERT INTO b1_member (version_id, name, content, digest) VALUES (%s,%s,_binary %s,%s)",
                                [(version_id, _bytes(member.name), member.content, member.digest) for member in members])
        self.write_entities(version_id, index["entities"])
        return version_id

    @staticmethod
    def metadata(index):
        return {key: index[key] for key in ("relations", "imports", "professional_open", "triples")}

    def write_entities(self, version_id, entities, rebuild=False):
        if not entities:
            return
        sql = "INSERT INTO b1_entity (version_id, iri, is_object, data, search_text) VALUES (%s,%s,%s,%s,%s)"
        if rebuild:
            sql += " AS new ON DUPLICATE KEY UPDATE is_object = new.is_object, data = new.data, search_text = new.search_text"
        rows = [(version_id, _bytes(item["iri"]), "CLASS" in item["kinds"] and not item["external_placeholder"],
                 _json(item), "\x00".join([item["iri"], *(label[0] for label in item["labels"])]).casefold()) for item in entities]
        for offset in range(0, len(rows), 100):
            self.cursor.executemany(sql, rows[offset:offset + 100])

    def rebuild(self, version_id, index):
        entities = {_text(row["iri"]) for row in self.all("SELECT iri FROM b1_entity WHERE version_id = %s", (version_id,))}
        edges = {tuple(_text(row[key]) for key in ("source_iri", "relation_iri", "target_iri")) for row in
                 self.all("SELECT source_iri, relation_iri, target_iri FROM b1_reference WHERE source_version_id = %s", (version_id,))}
        if entities - {item["iri"] for item in index["entities"]} or edges != {tuple(edge) for edge in index["external"]}:
            raise B1Error("REBUILD_REQUIRES_RECONCILIATION")
        self.write_entities(version_id, index["entities"], rebuild=True)
        self.execute("UPDATE b1_version SET graph_metadata = %s WHERE id = %s", (_json(self.metadata(index)), version_id))

    def members(self, version_id):
        rows = self.all("SELECT name, content, digest FROM b1_member WHERE version_id = %s ORDER BY name", (version_id,))
        return [(_text(row["name"]), bytes(row["content"]), row["digest"]) for row in rows]

    def manifest(self, version_id):
        rows = self.all("SELECT name, OCTET_LENGTH(content) AS size, digest FROM b1_member "
                        "WHERE version_id = %s ORDER BY name", (version_id,))
        return [dict(name=_text(r["name"]), size=r["size"], digest=r["digest"]) for r in rows]

    def browse(self, version_id):
        row = self.one("SELECT graph_metadata FROM b1_version WHERE id = %s", (version_id,))
        rows = self.all(f"""SELECT e.data, a.data AS annotation, a.revision FROM b1_entity e {_CURRENT_ANNOTATION}
                            WHERE e.version_id = %s ORDER BY e.iri""", (version_id,))
        return {**json.loads(row["graph_metadata"]), "entities": [self.entity(item) for item in rows]}

    def browse_page(self, version_id, after, limit):
        predicate = " AND e.iri > %s" if after else ""
        params = (version_id, _bytes(after), limit) if after else (version_id, limit)
        rows = self.all(f"""SELECT e.data, a.data AS annotation, a.revision
                            FROM b1_entity e {_CURRENT_ANNOTATION}
                            WHERE e.version_id = %s{predicate} ORDER BY e.iri LIMIT %s""", params)
        return [self.entity(row) for row in rows]

    def browse_entity(self, version_id, iri):
        row = self.one(f"""SELECT e.data, a.data AS annotation, a.revision
                           FROM b1_entity e {_CURRENT_ANNOTATION}
                           WHERE e.version_id = %s AND e.iri = %s""", (version_id, _bytes(iri)))
        return self.entity(row) if row is not None else None

    def search_index(self, version_id, iri):
        query = "SELECT data FROM b1_entity WHERE version_id = %s"
        args = (version_id,)
        if iri is not None:
            query += " AND iri = %s"
            args += (_bytes(iri),)
        rows = self.all(query + " ORDER BY iri", args)
        return tuple(json.loads(row["data"]) for row in rows)

    @staticmethod
    def entity(row):
        entity = json.loads(row["data"])
        overlay = json.loads(row["annotation"]) if row["annotation"] is not None else None
        entity["annotation"] = {"revision": row["revision"], **overlay} if overlay is not None else None
        entity["overlay_differences"] = [field for field, original in (("name", "labels"), ("description", "comments"))
                                         if overlay and entity[original] and overlay[field] not in
                                         {value[0] for value in entity[original]}]
        return entity

    def annotate(self, version_id, iri, data):
        if self.one("SELECT 1 AS present FROM b1_entity WHERE version_id = %s AND iri = %s", (version_id, _bytes(iri))) is None:
            raise B1Error("NOT_FOUND")
        row = self.one("SELECT COALESCE(MAX(revision),0) AS latest FROM b1_annotation WHERE version_id = %s AND iri = %s",
                       (version_id, _bytes(iri)))
        revision = row["latest"] + 1
        self.execute("INSERT INTO b1_annotation (version_id, iri, revision, data, search_text) VALUES (%s,%s,%s,%s,%s)",
                     (version_id, _bytes(iri), revision, _json(data), "\x00".join([data["name"], *data["aliases"]]).casefold()))
        return {"revision": revision, **data}

    def annotation_history(self, version_id, iri):
        rows = self.all("SELECT revision, data, created_at FROM b1_annotation WHERE version_id = %s AND iri = %s ORDER BY revision",
                        (version_id, _bytes(iri)))
        return [{"revision": row["revision"], "created_at": row["created_at"], **json.loads(row["data"])} for row in rows]

    def review(self, version_id, outcome, actors):
        row = self.one("SELECT COALESCE(MAX(revision),0) AS latest FROM b1_review WHERE version_id = %s", (version_id,))
        revision = row["latest"] + 1
        self.execute("INSERT INTO b1_review (version_id, revision, outcome, actors) VALUES (%s,%s,%s,%s)",
                     (version_id, revision, outcome, _json(actors)))
        return {"revision": revision, "outcome": outcome}

    def reviews(self, version_id):
        rows = self.all("SELECT revision, outcome, created_at FROM b1_review WHERE version_id = %s ORDER BY revision", (version_id,))
        return [{"provenance": "G1", **row} for row in rows]

    def review_actors(self, version_id, revision):
        row = self.one("SELECT actors FROM b1_review WHERE version_id = %s AND revision = %s",
                       (version_id, revision))
        return json.loads(row["actors"])

    def search(self, version_ids, query, exact):
        if not version_ids:
            return []
        predicate = ("e.iri = %s" if exact else "(LOCATE(%s, CAST(e.search_text AS BINARY)) > 0 OR "
                     "LOCATE(%s, CAST(a.search_text AS BINARY)) > 0)")
        rows = self.all(f"""SELECT e.version_id, e.data, a.data AS annotation, a.revision FROM b1_entity e {_CURRENT_ANNOTATION}
                            WHERE e.version_id IN ({_params(version_ids)}) AND e.is_object = 1 AND {predicate}
                            ORDER BY e.version_id, e.iri LIMIT 100""",
                        (*version_ids, *([_bytes(query)] * (1 if exact else 2))))
        return [{"version_id": row["version_id"], **self.entity(row)} for row in rows]

    def object_versions(self, version_ids, iri):
        if not version_ids:
            return []
        rows = self.all(f"""SELECT version_id FROM b1_entity WHERE iri = %s AND is_object = 1
                            AND version_id IN ({_params(version_ids)}) ORDER BY version_id""", (_bytes(iri), *version_ids))
        return [row["version_id"] for row in rows]

    def insert_reference(self, source_version_id, source, relation, target, candidates):
        edge = sha256(_json((source, relation, target)).encode("utf-8")).hexdigest()
        self.execute("""INSERT INTO b1_reference (source_version_id, edge_digest, source_iri, relation_iri, target_iri, bound_id, candidate_ids)
                        VALUES (%s,UNHEX(%s),%s,%s,%s,%s,%s)""",
                     (source_version_id, edge, _bytes(source), _bytes(relation), _bytes(target),
                      candidates[0] if len(candidates) == 1 else None, _json(candidates)))

    @staticmethod
    def reference(row):
        for key in ("source_iri", "relation_iri", "target_iri"):
            row[key] = _text(row[key])
        return row

    def outgoing(self, source_version_id, targets):
        in_scope = f"bound_id IN ({_params(targets)})"
        rows = self.all(f"""SELECT source_iri, relation_iri, target_iri, IF({in_scope}, bound_id, NULL) AS bound_id,
                            CASE WHEN {in_scope} THEN 'RESOLVED'
                                 WHEN JSON_LENGTH(candidate_ids) > 1 AND JSON_CONTAINS(%s, candidate_ids) THEN 'AMBIGUOUS'
                                 ELSE 'UNRESOLVED' END AS status
                            FROM b1_reference WHERE source_version_id = %s ORDER BY source_iri, relation_iri, target_iri""",
                        (*targets, *targets, _json(targets), source_version_id))
        return [self.reference(row) for row in rows]

    def incoming(self, target_version_id, iri, sources):
        if not sources:
            return []
        rows = self.all(f"""SELECT source_version_id, source_iri, relation_iri, target_iri, 'RESOLVED' AS status
                            FROM b1_reference WHERE bound_id = %s AND target_iri = %s
                            AND source_version_id IN ({_params(sources)}) ORDER BY source_version_id, source_iri, relation_iri""",
                        (target_version_id, _bytes(iri), *sources))
        return [self.reference(row) for row in rows]
