"""Copy or verify BE-13 rows on a dedicated migration connection after quiescing the old writer."""

from contextlib import closing
import hashlib
import json
from pathlib import Path


MATCH = """
    FROM b32_version old
    LEFT JOIN b3_version new ON new.kind = 'B3.2'
        AND new.object_id = old.object_id AND new.revision = old.revision
"""

_BINDING_SQL = Path(__file__).resolve().parents[1] / "a1_a2_a3/004_allow_b3_bindings.sql"


def apply_binding_migration(connect):
    """Apply the additive A1 constraint once, with an explicit, separately committed DDL boundary."""
    raw = _BINDING_SQL.read_bytes()
    sql = "\n".join(line for line in raw.decode("utf-8").splitlines() if not line.lstrip().startswith("--"))
    with closing(connect()) as db, db.cursor() as cursor:
        cursor.execute("SELECT CONSTRAINT_NAME FROM information_schema.TABLE_CONSTRAINTS "
                       "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'a1_asset' AND CONSTRAINT_TYPE = 'CHECK' "
                       "AND CONSTRAINT_NAME IN ('a1_asset_kind_be13', 'a1_asset_kind_be131')")
        constraints = {name for (name,) in cursor.fetchall()}
        if constraints == {"a1_asset_kind_be13"}:
            cursor.execute(sql)
            status = "APPLIED"
        elif constraints == {"a1_asset_kind_be131"}:
            status = "UNCHANGED"
        else:
            raise RuntimeError("B3_BINDING_MIGRATION_CONFLICT")
    return {"status": status, "sha256": hashlib.sha256(raw).hexdigest()}


def migrate(connect, *, verify_only=False):
    with closing(connect()) as db, db.cursor() as cursor:
        db.start_transaction(isolation_level="SERIALIZABLE", readonly=verify_only)
        try:
            cursor.execute("SELECT old.object_id, old.revision, old.domain_key, old.digest, "
                           "CAST(old.definition_json AS CHAR), new.object_id, new.domain_key, "
                           "new.digest, CAST(new.definition_json AS CHAR) " + MATCH
                           + " ORDER BY old.object_id, old.revision")
            inventory = cursor.fetchall()
            missing = 0
            checksum = hashlib.sha256()
            for object_id, revision, domain, digest, content, destination, new_domain, new_digest, new_content in inventory:
                if destination is None:
                    missing += 1
                elif (new_domain, new_digest, new_content) != (domain, digest, content):
                    raise RuntimeError("B32_MIGRATION_CONFLICT")
                checksum.update(json.dumps((object_id, revision, domain, digest, content), ensure_ascii=False,
                                           separators=(",", ":")).encode("utf-8"))
            if missing and verify_only:
                raise RuntimeError("B32_MIGRATION_INCOMPLETE")
            if missing:
                cursor.execute("INSERT INTO b3_version (kind, object_id, revision, domain_key, digest, definition_json) "
                               "SELECT 'B3.2', old.object_id, old.revision, old.domain_key, old.digest, old.definition_json "
                               + MATCH + " WHERE new.object_id IS NULL")
                if cursor.rowcount != missing:
                    raise RuntimeError("B32_MIGRATION_COUNT_MISMATCH")
            cursor.execute("SELECT COUNT(*) " + MATCH + " WHERE new.object_id IS NULL OR NOT ("
                           "old.domain_key = new.domain_key AND old.digest = new.digest "
                           "AND BINARY old.definition_json = BINARY new.definition_json)")
            if cursor.fetchone() != (0,):
                raise RuntimeError("B32_MIGRATION_VERIFICATION_FAILED")
            cursor.execute("SELECT COUNT(*) FROM b3_version new LEFT JOIN b32_version old ON "
                           "old.object_id = new.object_id AND old.revision = new.revision "
                           "WHERE new.kind = 'B3.2' AND old.object_id IS NULL")
            new_only = cursor.fetchone()[0]
            cursor.execute("SELECT COUNT(*) FROM b3_version WHERE kind <> 'B3.2'")
            other_categories = cursor.fetchone()[0]
            db.commit()
            return {"legacy_rows": len(inventory), "inserted": missing, "new_only_b32_rows": new_only,
                    "other_b3_rows": other_categories, "inventory_sha256": checksum.hexdigest()}
        except BaseException:
            db.rollback()
            raise
