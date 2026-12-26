"""Offline adapter tests. SQLite exercises the DML only, never the MySQL migration."""

from datetime import datetime
from pathlib import Path
import re
import sqlite3
from uuid import uuid4

from mysql.connector import Error
import pytest

from backend.tests.contract.test_p1_workbench import scene
from cognitive_platform.domains.a_assets.a123_model import AssetError
from cognitive_platform.domains.b_cognition.drafts import DraftError, Reference
from cognitive_platform.domains.b_cognition.draft_mysql import MySQLRepository
from cognitive_platform.shared.errors import AuthorizationDenied


class Connection:
    def __init__(self, db):
        self.db = db
        self.fail_insert = False
        self.lose_commit = False

    def start_transaction(self, *, isolation_level, readonly):
        assert isolation_level == "READ COMMITTED"
        self.db.execute("BEGIN")

    def cursor(self, **kwargs):
        return self

    def execute(self, sql, params):
        if self.fail_insert and "INSERT INTO b_workbench_operation" in sql:
            raise Error("private driver details")
        params = tuple(p.isoformat() if isinstance(p, datetime) else p for p in params)
        try:
            self.result = self.db.execute(sql.replace("%s", "?").replace(" FOR UPDATE", ""), params)
        except sqlite3.IntegrityError:
            raise Error(errno=1062) from None
        self.rowcount = self.result.rowcount

    def fetchone(self):
        return self.result.fetchone()

    def fetchall(self):
        rows = [dict(row) for row in self.result.fetchall()]
        for row in rows:
            if "changed_at" in row:
                row["changed_at"] = datetime.fromisoformat(row["changed_at"])
        return rows

    def commit(self):
        self.db.commit()
        if self.lose_commit:
            self.lose_commit = False
            raise Error("lost result")

    def rollback(self):
        self.db.rollback()

    def close(self):
        pass


@pytest.fixture
def storage():
    uri = f"file:{uuid4().hex}?mode=memory&cache=shared"
    db = sqlite3.connect(uri, uri=True, check_same_thread=False)  # Sequential TestClient worker calls.
    db.row_factory = sqlite3.Row
    db.executescript("""
        CREATE TABLE b_workbench_draft (
            tenant_id, draft_id, revision, asset_id, professional_version,
            document_json, publication_json, pending_json, PRIMARY KEY (tenant_id, draft_id),
            UNIQUE (tenant_id, asset_id, professional_version));
        CREATE UNIQUE INDEX active ON b_workbench_draft(tenant_id, asset_id)
            WHERE professional_version IS NULL;
        CREATE TABLE b_workbench_operation (
            tenant_id, draft_id, request_id, slot_digest, request_digest, actor_id,
            action_name, previous_revision, revision, changed_at, receipt_json,
            PRIMARY KEY (tenant_id, request_id), UNIQUE (tenant_id, slot_digest));
    """)
    try:
        connection = Connection(db)
        connection.uri = uri
        yield connection
    finally:
        db.close()


def reopen(scene, storage):
    return scene.reopen(MySQLRepository(lambda: storage))


def create(wb):
    return wb.drafts.create("alice", "预计可用库存", "supply", "B2_METRIC", key="new")


def test_reopen_save_replay_and_isolation(scene, storage):
    first = reopen(scene, storage)
    doc = create(first)
    second = reopen(scene, storage)
    assert create(second) == doc
    assert second.drafts.read("bob", doc.id).issues == ("content",)
    with pytest.raises(DraftError, match="ASSET_UNAVAILABLE"):
        second.drafts.read("other", doc.id)
    assert second.search("other").total == 0
    args = dict(name="库存", content="库存 + 在途", key="same")
    saved = second.drafts.save("bob", doc.id, 1, **args)
    assert first.drafts.save("bob", doc.id, 1, **args) == saved
    with pytest.raises(DraftError, match="IDEMPOTENCY_CONFLICT"):
        first.drafts.save("bob", doc.id, 1, **dict(args, content="changed"))
    with pytest.raises(DraftError, match="REVISION_CONFLICT"):
        first.drafts.save("alice", doc.id, 1, **args)
    changes = first.drafts.changes("alice", doc.id)
    assert [(x.actor, x.revision) for x in changes] == [("alice", 1), ("bob", 2)]
    assert first.drafts.read("alice", doc.id).content == "库存 + 在途"


def test_independent_connection_reads_committed_draft_only(scene, storage):
    first = reopen(scene, storage)
    doc = create(first)
    peer = sqlite3.connect(storage.uri, uri=True)
    peer.row_factory = sqlite3.Row
    try:
        second = reopen(scene, Connection(peer))
        assert second.drafts.read("bob", doc.id).name == "预计可用库存"
        second.drafts.save("bob", doc.id, 1, name="库存", content="new", key="edit")
    finally:
        peer.close()
    assert first.drafts.read("alice", doc.id).revision == 2
    with pytest.raises(DraftError, match="REVISION_CONFLICT"):
        first.drafts.save("alice", doc.id, 1, name="库存", content="old", key="edit")


def test_failed_audit_insert_and_lost_commit(scene, storage):
    wb = reopen(scene, storage)
    storage.fail_insert = True
    with pytest.raises(DraftError, match="STORAGE_ERROR"):
        create(wb)
    storage.fail_insert = False
    assert wb.search("alice").total == 0
    storage.lose_commit = True
    with pytest.raises(DraftError, match="COMMIT_UNKNOWN"):
        create(wb)
    doc = create(reopen(scene, storage))
    assert len(wb.drafts.changes("alice", doc.id)) == wb.search("alice").total == 1


def test_recovery_before_activation_keeps_rejected_draft_editable(scene, storage):
    wb = reopen(scene, storage)
    doc = create(wb)
    wb.drafts.save("alice", doc.id, 1, name="库存", content="amount", key="edit")
    storage.lose_commit = True
    with pytest.raises(DraftError, match="COMMIT_UNKNOWN"):
        wb.publish("alice", doc.id, 2, key="activate")
    assert not scene.store.events
    scene.prof.approved = False
    restarted = reopen(scene, storage)
    with pytest.raises(AssetError, match="APPROVAL_REQUIRED"):
        restarted.publish("alice", doc.id, 2, key="activate")
    assert restarted.drafts.read("alice", doc.id).revision == 2


def test_recover_after_activation_before_b_receipt(scene, storage):
    wb = reopen(scene, storage)
    doc = create(wb)
    wb.drafts.save("alice", doc.id, 1, name="库存", content="amount", key="edit")
    storage.fail_insert = True
    with pytest.raises(DraftError, match="COMMIT_UNKNOWN"):
        wb.publish("alice", doc.id, 2, key="activate")
    storage.fail_insert = False
    restarted = reopen(scene, storage)
    result = restarted.publish("alice", doc.id, 2, key="activate")
    assert len(scene.store.events[result.asset_id]) == 1
    assert len(restarted.drafts.changes("alice", doc.id)) == 3


def test_denied_replay_and_bad_snapshot(scene, storage):
    wb = reopen(scene, storage)
    doc = create(wb)
    scene.blocked.add(("alice", "draft.create"))
    with pytest.raises(AuthorizationDenied):
        create(reopen(scene, storage))
    storage.db.execute("UPDATE b_workbench_draft SET revision = 5")
    storage.db.commit()
    with pytest.raises(DraftError, match="STORAGE_ERROR"):
        wb.drafts.read("alice", doc.id)


def test_restart_publication_and_revise(scene, storage, monkeypatch):
    wb = reopen(scene, storage)
    doc = create(wb)
    ref = Reference("r1", "source", "inventory")
    wb.drafts.save("alice", doc.id, 1, name="库存", content="amount", references=(ref,), key="edit")
    assert reopen(scene, storage).drafts.read("bob", doc.id).references[0].target is None
    scene.prof.approved = False
    with pytest.raises(AssetError, match="APPROVAL_REQUIRED"):
        wb.publish("alice", doc.id, 2, key="activate")
    assert reopen(scene, storage).search("alice", status="PENDING").total == 1
    scene.prof.approved = True
    activate = scene.lifecycle.activate

    def interrupt(*args, **kwargs):
        activate(*args, **kwargs)
        raise TimeoutError

    monkeypatch.setattr(scene.lifecycle, "activate", interrupt)
    with pytest.raises(DraftError, match="COMMIT_UNKNOWN"):
        wb.publish("alice", doc.id, 2, key="activate")
    restarted = reopen(scene, storage)
    with pytest.raises(DraftError, match="COMMIT_UNKNOWN"):
        restarted.publish("alice", doc.id, 2, key="other")
    published = restarted.publish("alice", doc.id, 2, key="activate")
    assert wb.publish("alice", doc.id, 2, key="activate") == published
    assert len(scene.store.events[published.asset_id]) == 1
    assert wb.search("alice", status="EFFECTIVE").total == 1
    draft = wb.revise("alice", published.asset_id, published.version, key="r1")
    assert restarted.drafts.read("alice", draft.id).base_digest == published.digest
    with pytest.raises(DraftError, match="REVISION_CONFLICT"):
        restarted.revise("alice", published.asset_id, published.version, key="r2")
    monkeypatch.setattr(scene.lifecycle, "activate", activate)
    restarted.publish("alice", draft.id, 1, key="p2")
    assert wb.search("alice", status="INACTIVE").items[0].version == published.version
    assert wb.drafts.read_version("alice", published.asset_id, published.version).references == (ref,)


def test_migration_is_additive_and_scoped():
    path = Path(__file__).resolve().parents[3] / "scripts/migrations/b_workbench/001_create_drafts.sql"
    sql = re.sub(r"(?m)^--.*", "", path.read_text(encoding="utf-8"))
    assert re.findall(r"CREATE TABLE (\w+)", sql) == ["b_workbench_draft", "b_workbench_operation"]
    assert sql.strip().startswith("USE cognitive_platform_metadata;")
    assert sql.count(";") == 3
    assert "UNIQUE KEY b_workbench_one_current (tenant_id, current_asset)" in sql
    assert "UNIQUE KEY b_workbench_replay (tenant_id, slot_digest)" in sql
    assert "IF(professional_version IS NULL, asset_id, NULL)" in sql
