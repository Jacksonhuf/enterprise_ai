"""Explicit P1 live checks. An authorized runner supplies a B2 connection factory.
Use a fresh tenant, seed, run two racing writers, finish, then verify in a fresh process.
Only the B workbench tables are live. All professional and lifecycle fixtures are isolated.
"""

from dataclasses import replace
import os
import re
from unittest.mock import patch

import pytest

from backend.tests.contract.test_p1_workbench import make_scene
from cognitive_platform.domains.a_assets.a123_model import AssetError
from cognitive_platform.domains.b_cognition.draft_mysql import MySQLRepository
from cognitive_platform.domains.b_cognition.drafts import DraftError, Reference
from cognitive_platform.shared.errors import AuthorizationDenied


def exercise(connect, tenant, phase, *, ready=None):
    if not __debug__ or not re.fullmatch("p1-test-[a-f0-9]{16}", tenant):
        raise ValueError("Use an isolated P1 tenant and enable assertions")
    with connect() as db, db.cursor() as cursor:
        cursor.execute("SELECT DATABASE(),CURRENT_USER(),CURRENT_ROLE(),LEFT(SHA2(@@server_uuid,256),12)")
        assert cursor.fetchone() == ("cognitive_platform_metadata", "t04r1_b2@127.0.0.1", "NONE", "6b9d0cbbf615")
    scene = make_scene()
    scene.tenant.update(alice=tenant, bob=tenant, other=tenant + "-other")
    repo = MySQLRepository(connect)
    wb = scene.reopen(repo)
    drafts = wb.drafts
    report = {"phase": phase, "pid": os.getpid(), "tenant": tenant}

    if phase == "seed":
        assert wb.search("alice").total == 0
        doc = drafts.create("alice", "预计可用库存", "supply", "B2_METRIC", key="create")
        assert doc.revision == 1 and doc.issues == ("content",)
        ref = Reference("source1", "source", "stock-test")
        saved = drafts.save("alice", doc.id, 1, name="库存", content="在库 + 在途",
                            references=(ref,), key="save")
        assert saved.revision == 2
        return dict(report, draft=doc.id, revision=2, request=saved.request_id)

    if phase == "verify":
        rows = drafts.versions("alice")
        assert len(rows) == 2 and all(pub for _, pub, _ in rows)
        first, last = sorted((pub for _, pub, _ in rows), key=lambda p: p.lifecycle_revision)
        assert first.asset_id == last.asset_id and (first.version, last.version) == ("1", "2")
        assert drafts.read_version("alice", last.asset_id, "2").content == "新口径"
        assert drafts.read_version("alice", first.asset_id, "1").content in ("alice", "bob")
        assert wb.publish("alice", first.id, 3, key="publish-1") == first
        assert wb.publish("alice", last.id, 2, key="publish-2") == last
        assert not scene.store.events
        assert [c.action for c in drafts.changes("alice", first.id)] == ["create", "save", "save", "publish"]
        assert [c.action for c in drafts.changes("alice", last.id)] == ["revise", "save", "publish"]
        return dict(report, rows=2, operations=7, new_activations=0)

    row, = wb.search("alice", status="PENDING").items
    uid = row.draft_id
    if phase in ("alice", "bob"):
        current = drafts.read(phase, uid)
        assert current.revision == 2 and current.content == "在库 + 在途"
        assert current.references[0].redacted == (phase == "bob")
        ready()
        try:
            receipt = drafts.save(phase, uid, 2, name="库存", content=phase, key="race")
        except DraftError as error:
            assert error.code == "REVISION_CONFLICT"
            return dict(report, outcome=error.code)
        assert receipt.revision == 3 and receipt.owner == "alice"
        return dict(report, outcome="SAVED", request=receipt.request_id)

    if phase != "finish":
        raise ValueError("Unknown test phase")
    doc = drafts.read("alice", uid)
    assert doc.revision == 3 and doc.content == doc.editor and doc.owner == "alice"
    assert doc.references[0].target == "stock-test"
    replay = drafts.save(doc.editor, uid, 2, name="库存", content=doc.editor, key="race")
    assert replay.revision == 3 and len(drafts.changes("alice", uid)) == 3
    with pytest.raises(DraftError, match="IDEMPOTENCY_CONFLICT"):
        drafts.save(doc.editor, uid, 2, name="库存", content="different", key="race")
    with pytest.raises(DraftError, match="ASSET_UNAVAILABLE"):
        drafts.read("other", uid)
    assert wb.search("other").total == 0
    with pytest.raises(AuthorizationDenied):
        wb.publish("bob", uid, 3, key="denied")

    # Abort a real row update before its receipt and check from a fresh transaction.
    with pytest.raises(RuntimeError, match="rollback probe"):
        with repo.transaction() as store:
            entry = store.get(tenant, uid)
            store.put(replace(entry, doc=replace(doc, revision=4, content="rollback")), 3)
            assert store.get(tenant, uid).doc.revision == 4
            raise RuntimeError("rollback probe")
    assert drafts.read("alice", uid) == doc

    activate = scene.lifecycle.activate

    def lost_ack(*args, **kwargs):
        activate(*args, **kwargs)
        raise TimeoutError

    with patch.object(scene.lifecycle, "activate", lost_ack), pytest.raises(DraftError, match="COMMIT_UNKNOWN"):
        wb.publish("alice", uid, 3, key="publish-1")
    wb = scene.reopen(MySQLRepository(connect))
    with pytest.raises(DraftError, match="COMMIT_UNKNOWN"):
        wb.publish("alice", uid, 3, key="different")
    first = wb.publish("alice", uid, 3, key="publish-1")
    assert len(scene.store.events[first.asset_id]) == 1
    second = wb.revise("alice", first.asset_id, first.version, key="edit")
    with pytest.raises(DraftError, match="REVISION_CONFLICT"):
        wb.revise("alice", first.asset_id, first.version, key="duplicate")
    wb.drafts.save("alice", second.id, 1, name="库存", content="新口径", key="save-2")
    scene.prof.valid = False
    with pytest.raises(AssetError, match="BINDING_REQUIRED"):
        wb.publish("alice", second.id, 2, key="publish-2")
    assert wb.search("alice", status="EFFECTIVE").items[0].version == first.version
    assert wb.search("alice", status="PENDING").total == 1
    scene.prof.valid = True
    last = wb.publish("alice", second.id, 2, key="publish-2")
    assert wb.search("alice", status="INACTIVE").items[0].version == first.version
    assert wb.search("alice", status="EFFECTIVE").items[0].version == last.version
    assert len(scene.store.events[first.asset_id]) == 2
    return dict(report, first=first.request_id, last=last.request_id, winner=doc.editor, activations=2)
