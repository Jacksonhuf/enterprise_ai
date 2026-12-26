"""B2.1 ledger contract with the existing isolated DB-API adapter."""

from datetime import UTC, datetime, timedelta
from hashlib import sha256
from types import SimpleNamespace

import pytest

from backend.tests.contract.test_p1_draft_mysql import storage
from backend.tests.contract.test_p1_workbench import make_scene
from cognitive_platform.domains.a_assets.be11_professional import B2Approval
from cognitive_platform.domains.b_cognition.b2_model import B2Error, B2Reference, Term, fingerprint
from cognitive_platform.domains.b_cognition.b2_reviews import ReviewGrant
from cognitive_platform.domains.b_cognition.term_reviews import MySQLTermReviews
from cognitive_platform.shared.errors import AuthorizationDenied


@pytest.fixture
def ledger(storage):
    db = storage.db
    db.executescript("""
        CREATE TABLE b2_object(kind, object_id, current_revision);
        CREATE TABLE b2_version(kind, object_id, revision, digest, definition_json);
        CREATE TABLE b2_term_review_event(kind, object_id, revision, event_no, version_digest,
             actor_digest, grant_json, decision_json, decision_digest, PRIMARY KEY(kind,object_id,revision,event_no));
        INSERT INTO b2_object VALUES ('TERM','space',1);
    """)
    term = Term(name="房间", domain="facilities")
    ref = B2Reference(kind="TERM", object_id="space", revision=1, digest=fingerprint(term))
    db.execute("INSERT INTO b2_version VALUES ('TERM','space',1,?,?)", (ref.digest, term.model_dump_json()))
    db.commit()
    scene = make_scene()
    now = datetime.now(UTC)
    grant = ReviewGrant(reference=ref, reviewer=sha256(b"alice").hexdigest(), client="a"*64,
                        client_kind="application", scope="b"*64, issued=now, deadline=now+timedelta(minutes=3),
                        expires=now+timedelta(days=1))

    def open_store(clock=now, authorized=True):
        return MySQLTermReviews(lambda: storage, **scene.providers, clock=lambda: clock,
                                approval=B2Approval, authorized=lambda *_: authorized,
                                other_reviews=SimpleNamespace(read_approval=lambda *_: "existing"))

    return SimpleNamespace(db=db, ref=ref, grant=grant, open=open_store, blocked=scene.blocked)


def test_reopen_and_withdraw_is_terminal(ledger):
    ref = ledger.ref
    reviews = ledger.open()
    assert reviews.read_approval("alice", ref) is None
    proof = reviews.issue_first("alice", ledger.grant, ref.digest)
    assert proof == B2Approval(ref, 1, ref.digest) == ledger.open().read_approval("alice", ref)
    assert ledger.open(ledger.grant.expires).read_approval("alice", ref) is None
    assert ledger.open(authorized=False).read_approval("alice", ref) is None
    ledger.blocked.add(("alice", "b2.withdraw_review"))
    with pytest.raises(AuthorizationDenied):
        reviews.withdraw("alice", ref)
    ledger.blocked.clear()
    withdrawn = reviews.withdraw("alice", ref)
    assert withdrawn == ledger.open().withdraw("alice", ref)
    assert ledger.open().read_approval("alice", ref) is None
    with pytest.raises(AuthorizationDenied):
        reviews.issue_first("alice", ledger.grant, ref.digest)
    assert ledger.db.execute("SELECT count(*) FROM b2_term_review_event").fetchone()[0] == 2


def test_identity_reference_and_authority_are_independent(ledger):
    reviews = ledger.open()
    ref, grant = ledger.ref, ledger.grant
    for wrong in (grant.model_copy(update={"reviewer": "0"*64}),
                  grant.model_copy(update={"reference": ref.model_copy(update={"digest": "0"*64})})):
        with pytest.raises(AuthorizationDenied):
            reviews.issue_first("alice", wrong, ref.digest)
    with pytest.raises(AuthorizationDenied):
        ledger.open(authorized=False).issue_first("alice", grant, ref.digest)
    with pytest.raises(AuthorizationDenied):
        reviews.issue_first("bob", grant, ref.digest)
    with pytest.raises(B2Error, match="APPROVAL_REQUIRED"):
        reviews.withdraw("alice", ref)
    assert reviews.read_approval("alice", ref.model_copy(update={"kind": "METRIC"})) == "existing"
    assert reviews.read_approval("alice", ref) is None


def test_commit_unknown_and_damaged_event_cannot_reapprove(ledger, storage):
    review = ledger.open()
    ref = ledger.ref
    original = storage.execute

    def lose_ack(sql, params):
        original(sql, params)
        if "INSERT INTO b2_term_review_event" in sql:
            storage.lose_commit = True

    storage.execute = lose_ack
    with pytest.raises(B2Error, match="COMMIT_OUTCOME_UNKNOWN"):
        review.issue_first("alice", ledger.grant, ref.digest)
    assert ledger.open().read_approval("alice", ref) == B2Approval(ref, 1, ref.digest)
    ledger.db.execute("UPDATE b2_term_review_event SET decision_digest='broken'")
    ledger.db.commit()
    with pytest.raises(B2Error, match="STORAGE_ERROR"):
        review.read_approval("alice", ref)
    with pytest.raises(B2Error, match="STORAGE_ERROR"):
        review.issue_first("alice", ledger.grant, ref.digest)
