from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from threading import Lock
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest

from backend.tests.contract.test_be10_c2_contract import boundary, public_runtime, query_orders
from backend.tests.unit.test_a5_mapping import EVIDENCE, Identity
from backend.tests.unit.test_be10_c2_runtime import EVIDENCE as C2_EVIDENCE, runtime
from cognitive_platform.a5_publish_enable import (
    PublicationConfirmations, PublishAndEnableService, PublishIntent, PublishRequest,
)
from cognitive_platform.domains.a_assets.a5_model import (
    A5Error, FormalRevision, PublicationOperation, PublicationRecord, candidate_digest,
)
from cognitive_platform.domains.a_assets.a5_mysql import MySQLPublicationJournal, MySQLRepository
from cognitive_platform.domains.c_resources.c2_model import Binding, C2Error, Query, QueryRequest
from cognitive_platform.domains.c_resources.c2_ontop import Deployment
from cognitive_platform.shared.errors import AuthorizationDenied


class Journal:
    def __init__(self):
        self.rows = {}
        self.operations = {}
        self.lock = Lock()

    def claim(self, operation):
        with self.lock:
            if operation.operation_id in self.rows:
                return False
            self.rows[operation.operation_id] = PublicationRecord(operation.owner_ref, operation.details)
            self.operations[operation.operation_id] = operation
            return True

    def read(self, operation_id):
        with self.lock:
            return self.rows.get(operation_id)

    def mark_published(self, operation_id, owner, release, digest):
        with self.lock:
            operation, row = self.operations[operation_id], self.rows[operation_id]
            assert (owner, release.mapping_id, release.revision, release.generation - 1, digest) == (
                operation.owner_ref, operation.mapping_id, operation.revision,
                operation.expected_generation, operation.mapping_digest,
            )
            assert not row.finished and not row.published
            self.rows[operation_id] = replace(row, published=True)

    def finish(self, operation_id, failure_code):
        with self.lock:
            row = self.rows[operation_id]
            assert not row.finished
            self.rows[operation_id] = replace(row, finished=True, failure_code=failure_code)


@pytest.fixture
def rollout(boundary, public_runtime, monkeypatch):
    c2 = public_runtime.service
    active = public_runtime.activate(public_runtime.prepare())
    key = active.ref.key
    draft = boundary.a5.revise(EVIDENCE, key.mapping_id, boundary.candidates["A"], expected_revision=1)
    identity = Identity()
    original_identity = public_runtime.identity.authenticate.side_effect
    public_runtime.identity.authenticate.side_effect = lambda evidence: (
        identity.authenticate(evidence) or original_identity(evidence)
    )
    clock = lambda: public_runtime.now
    confirmations = PublicationConfirmations(identity, clock=clock)
    public_runtime.confirmations.verify.side_effect = confirmations.verify
    journal = Journal()
    monkeypatch.setattr(boundary.a5_store, "mark_operation_published", journal.mark_published, raising=False)
    intents, provisioner = Mock(), Mock()
    consent = object()

    def load(evidence, ref):
        config = c2.export_candidate(evidence, ref)
        binding = Binding(config=ref, validation_ref=f"test-validation-{ref.revision}",
                          instance_ref=f"test-instance-{ref.revision}", ontop_version="test-5.5.0",
                          readonly_identity_ref="test-reader", scope_proof_ref="test-scope-proof")
        public_runtime.deployments[ref.revision] = Deployment(
            binding, f"http://127.0.0.1:{2000 + ref.revision}/sparql", config.obda_digest,
            config.ontology_digest, config.dependencies.connection_digest,
        )

    provisioner.load.side_effect = load
    service = PublishAndEnableService(boundary.a5, c2, intents=intents, identities=identity, journal=journal,
                                      provisioner=provisioner, confirmations=confirmations, clock=clock)
    request = PublishRequest(operation_id="d" * 32, key=key, revision=draft.revision,
                             mapping_digest=candidate_digest(draft.candidate), expected_generation=1,
                             before=c2.get_runtime_pointer(EVIDENCE, key), expires_at=clock() + timedelta(minutes=1))
    state = SimpleNamespace(service=service, runtime=public_runtime, a5=boundary.a5, c2=c2, active=active,
                            key=key, draft=draft, request=request, consent=consent, provisioner=provisioner,
                            journal=journal, confirmations=confirmations)
    intents.resolve.side_effect = lambda evidence, token: (
        PublishIntent(state.request, identity.authenticate(evidence)) if token is consent and evidence is EVIDENCE
        else None
    )
    return state


def execute(rollout):
    return rollout.service.execute(EVIDENCE, rollout.consent)


def test_draft_does_not_displace_r1_and_one_intent_publishes_and_enables_r2(rollout):
    assert query_orders(rollout.runtime, rollout.active).config == rollout.active
    result = execute(rollout)
    assert result.status == "ENABLED" and result.finished
    assert (result.formal.revision, result.formal.generation) == (2, 2)
    assert result.candidate.status == "ACTIVE" and result.pointer.current == result.candidate.ref
    assert result.candidate.activation_event_ref is not None
    assert result.candidate.publication.expected_current is None
    assert result.candidate.dependencies.mapping_approval_ref == result.formal.approval_ref
    assert rollout.runtime.events[-2].kind == "STALE"
    assert rollout.runtime.events[-1].kind == "ACTIVATION_AUTHORIZED"
    assert rollout.runtime.events[-1].call_id == rollout.request.operation_id
    assert rollout.runtime.events[-1].actor_ref == rollout.journal.read(rollout.request.operation_id).owner_ref
    with pytest.raises(C2Error, match="^CONFIG_NOT_ACTIVE$"):
        query_orders(rollout.runtime, rollout.active)
    assert execute(rollout) == result
    rollout.provisioner.load.assert_called_once()
    assert rollout.runtime.repository.slot.last == 2
    assert len([event for event in rollout.runtime.events if event.call_id == rollout.request.operation_id]) == 2


def test_saving_checking_and_validating_alone_leave_the_current_pointer_unchanged(rollout):
    assert rollout.a5.validate(EVIDENCE, rollout.key.mapping_id, rollout.draft.candidate) == ()
    candidate = rollout.runtime.prepare()
    assert candidate.status == "VALIDATED"
    assert rollout.c2.get_runtime_pointer(EVIDENCE, rollout.key).current == rollout.active.ref
    with pytest.raises(AuthorizationDenied):
        rollout.c2.activate_runtime_config(EVIDENCE, candidate.ref, expected_current=rollout.active.ref,
                                           confirmation=object())
    assert rollout.a5.get_effective_revision(EVIDENCE, rollout.key.mapping_id).revision == 1
    assert rollout.c2.get_runtime_pointer(EVIDENCE, rollout.key).current == rollout.active.ref


def test_validation_failure_is_published_not_enabled_and_retry_does_not_prepare_again(rollout):
    async def fail(_):
        return httpx.Response(503)

    rollout.runtime.faults[2002] = fail
    result = execute(rollout)
    assert (result.status, result.published, result.finished) == ("PUBLISHED_NOT_ENABLED", True, True)
    assert result.formal.revision == 2 and result.candidate.status == "FAILED"
    assert result.pointer.current is None and result.failure_code == "ONTOP_UNAVAILABLE"
    assert execute(rollout) == result
    rollout.provisioner.load.assert_called_once()


@pytest.mark.parametrize("failure", ["no-review", "changed-candidate"])
def test_a5_denial_preserves_both_pointers_and_retry_never_starts_c2(rollout, boundary, monkeypatch, failure):
    before = rollout.a5.get_formal_revision(EVIDENCE, rollout.key.mapping_id)
    before_snapshot = boundary.a5_store.get(rollout.key.mapping_id, before.revision)
    if failure == "no-review":
        boundary.reviews.clear()
    else:
        claim = rollout.journal.claim

        def change_after_intent_check(operation):
            draft = rollout.draft
            changed = draft.candidate.model_copy(update={"name": "Changed after consent"})
            boundary.a5_store.rows[draft.mapping_id][draft.revision] = draft.model_copy(update={"candidate": changed})
            return claim(operation)

        monkeypatch.setattr(rollout.journal, "claim", change_after_intent_check)
    prepare, activate = Mock(), Mock()
    monkeypatch.setattr(rollout.c2, "prepare_runtime_config", prepare)
    monkeypatch.setattr(rollout.c2, "activate_runtime_config", activate)

    result = execute(rollout)
    assert (result.status, result.published, result.finished, result.failure_code) == (
        "NOT_PUBLISHED", False, True, "AUTHORIZATION_DENIED",
    )
    assert execute(rollout) == result
    assert rollout.service.get_status(EVIDENCE, rollout.request.operation_id) == result
    assert rollout.a5.get_formal_revision(EVIDENCE, rollout.key.mapping_id) == before
    assert boundary.a5_store.get(rollout.key.mapping_id, before.revision) == before_snapshot
    assert rollout.c2.get_runtime_pointer(EVIDENCE, rollout.key) == rollout.request.before
    prepare.assert_not_called()
    activate.assert_not_called()
    rollout.provisioner.load.assert_not_called()


def test_retry_of_previously_enabled_operation_cannot_report_current_enablement_after_review_loss(rollout, boundary):
    before = execute(rollout)
    assert before.status == "ENABLED"
    boundary.reviews.append({"revision": 2, "outcome": "REJECTED", "created_at": datetime.now(UTC)})
    after = execute(rollout)
    assert after.status == "PUBLISHED_NOT_ENABLED" and after.published and after.finished
    assert after.formal == before.formal
    assert rollout.a5.get_formal_revision(EVIDENCE, rollout.key.mapping_id) == before.formal
    rollout.provisioner.load.assert_called_once()


@pytest.mark.parametrize("fault", ["forged-intent", "expired-intent", "wrong-digest", "untrusted-actor"])
def test_untrusted_or_mismatched_intent_never_publishes(rollout, fault):
    evidence, consent = EVIDENCE, rollout.consent
    if fault == "forged-intent":
        consent = {"operation_id": rollout.request.operation_id}
    elif fault == "expired-intent":
        rollout.request = rollout.request.model_copy(update={"expires_at": rollout.runtime.now})
    elif fault == "wrong-digest":
        rollout.request = rollout.request.model_copy(update={"mapping_digest": "0" * 64})
    else:
        evidence = C2_EVIDENCE
    with pytest.raises(AuthorizationDenied):
        rollout.service.execute(evidence, consent)
    assert rollout.a5.get_effective_revision(EVIDENCE, rollout.key.mapping_id).revision == 1
    assert not rollout.journal.rows


def test_confirmation_is_opaque_exact_and_single_use(rollout, monkeypatch):
    activate = rollout.c2.activate_runtime_config

    def capture(evidence, ref, *, expected_current, confirmation):
        with pytest.raises(AuthorizationDenied):
            activate(evidence, ref, expected_current=expected_current, confirmation="forged")
        with pytest.raises(AuthorizationDenied):
            activate(evidence, ref, expected_current=rollout.active.ref, confirmation=confirmation)
        with pytest.raises(AuthorizationDenied):
            activate(evidence, ref.model_copy(update={"digest": "0" * 64}), expected_current=expected_current,
                     confirmation=confirmation)
        result = activate(evidence, ref, expected_current=expected_current, confirmation=confirmation)
        with pytest.raises(AuthorizationDenied):
            activate(evidence, ref, expected_current=expected_current, confirmation=confirmation)
        return result

    monkeypatch.setattr(rollout.c2, "activate_runtime_config", capture)
    assert execute(rollout).status == "ENABLED"


def test_confirmation_expiring_during_audit_cannot_commit_activation(rollout):
    record = rollout.runtime.audit.record.side_effect

    def expire(evidence, event):
        receipt = record(evidence, event)
        if event.kind == "ACTIVATION_AUTHORIZED":
            rollout.runtime.now = rollout.request.expires_at
        return receipt

    rollout.runtime.audit.record.side_effect = expire
    result = execute(rollout)
    assert result.status == "PUBLISHED_NOT_ENABLED" and result.failure_code == "AUTHORIZATION_DENIED"
    assert result.candidate.status == "VALIDATED" and result.pointer.current is None
    assert rollout.runtime.events[-1].kind == "ACTIVATION_AUTHORIZED"


def test_pointer_cleared_by_another_operation_is_not_adopted(rollout, monkeypatch):
    publish = rollout.a5.publish

    def concurrent_invalidation(*args, **kwargs):
        release = publish(*args, **kwargs)
        with pytest.raises(C2Error, match="^DEPENDENCY_CHANGED$"):
            query_orders(rollout.runtime, rollout.active)
        return release

    monkeypatch.setattr(rollout.a5, "publish", concurrent_invalidation)
    result = execute(rollout)
    assert result.status == "PUBLISHED_NOT_ENABLED" and result.failure_code == "ACTIVATION_CONFLICT"
    assert result.pointer.current is None and result.candidate is None
    rollout.provisioner.load.assert_not_called()


def test_intervening_candidate_conflicts_even_when_active_pointer_is_still_empty(rollout):
    load = rollout.provisioner.load.side_effect

    def concurrent_prepare(evidence, ref):
        load(evidence, ref)
        rollout.c2.prepare_runtime_config(evidence, rollout.key)

    rollout.provisioner.load.side_effect = concurrent_prepare
    result = execute(rollout)
    assert result.status == "PUBLISHED_NOT_ENABLED" and result.failure_code == "ACTIVATION_CONFLICT"
    assert result.candidate.status == "VALIDATED" and result.pointer.last_revision == 3


def test_same_operation_while_running_only_reads_and_does_not_reenter(rollout):
    load = rollout.provisioner.load.side_effect

    def reenter(evidence, ref):
        partial = execute(rollout)
        assert partial.published and not partial.finished and partial.candidate.status == "PREPARED"
        load(evidence, ref)

    rollout.provisioner.load.side_effect = reenter
    assert execute(rollout).status == "ENABLED"
    rollout.provisioner.load.assert_called_once()


def test_existing_operation_cannot_be_rebound_and_expired_retry_is_read_only(rollout):
    original = rollout.request
    result = execute(rollout)
    rollout.request = original.model_copy(update={"mapping_digest": "0" * 64})
    with pytest.raises(AuthorizationDenied):
        execute(rollout)
    rollout.request = original
    rollout.runtime.now = original.expires_at
    assert execute(rollout) == result
    rollout.provisioner.load.assert_called_once()


def test_acknowledgement_lost_after_a5_publish_reports_the_actual_release(rollout, monkeypatch):
    publish = rollout.a5.publish

    def lose_ack(*args, **kwargs):
        publish(*args, **kwargs)
        raise A5Error("STORAGE_ERROR")

    monkeypatch.setattr(rollout.a5, "publish", lose_ack)
    result = execute(rollout)
    assert result.status == "PUBLISHED_NOT_ENABLED" and result.failure_code == "STORAGE_ERROR"
    assert result.published and result.formal.revision == 2 and result.candidate is None
    assert execute(rollout) == result
    rollout.provisioner.load.assert_not_called()


def test_g2_failure_leaves_the_validated_candidate_unenabled(rollout):
    record = rollout.runtime.audit.record.side_effect

    def fail(evidence, event):
        if event.kind == "ACTIVATION_AUTHORIZED":
            raise RuntimeError("test audit failure")
        return record(evidence, event)

    rollout.runtime.audit.record.side_effect = fail
    result = execute(rollout)
    assert result.status == "PUBLISHED_NOT_ENABLED" and result.failure_code == "AUDIT_UNAVAILABLE"
    assert result.candidate.status == "VALIDATED" and result.pointer.current is None
    assert execute(rollout) == result


@pytest.mark.parametrize("committed", [False, True])
def test_unknown_c2_commit_uses_actual_pointer_and_evidence(rollout, monkeypatch, committed):
    repository = rollout.runtime.repository
    transaction = repository.transaction

    @contextmanager
    def fault(key, *, readonly=False):
        with transaction(key, readonly=readonly) as slot:
            yield slot
            activating = not readonly and slot.current == 2
            if activating and not committed:
                raise OSError("test commit rejected")
        if activating and committed:
            raise OSError("test commit acknowledgement lost")

    monkeypatch.setattr(repository, "transaction", fault)
    result = execute(rollout)
    assert result.failure_code == "RUNTIME_STORE_UNAVAILABLE"
    assert result.status == ("ENABLED" if committed else "PUBLISHED_NOT_ENABLED")
    assert (result.candidate.activation_event_ref is not None) is committed
    assert (result.pointer.current == result.candidate.ref) is committed
    assert rollout.runtime.events[-1].kind == "ACTIVATION_AUTHORIZED"
    assert execute(rollout) == result
    rollout.provisioner.load.assert_called_once()


def test_status_read_failure_does_not_assert_success_or_retry(rollout, monkeypatch):
    real_read = rollout.c2.get_publication_candidate
    with monkeypatch.context() as fault:
        fault.setattr(rollout.c2, "get_publication_candidate", Mock(side_effect=C2Error("RUNTIME_STORE_UNAVAILABLE")))
        result = execute(rollout)
        assert result.status == "STATE_UNKNOWN" and result.published
        assert result.failure_code is None and result.read_error == "RUNTIME_STORE_UNAVAILABLE"
    assert rollout.c2.get_publication_candidate == real_read
    assert execute(rollout).status == "ENABLED"
    rollout.provisioner.load.assert_called_once()


def test_formal_drift_after_enable_blocks_queries_and_changes_readback(rollout):
    result = execute(rollout)
    rollout.a5.revoke(EVIDENCE, rollout.key.mapping_id, expected_generation=2)
    request = QueryRequest(config=result.candidate.ref, call_id="test-drift", query=Query(object_item="customer-order"))
    with pytest.raises(C2Error, match="^MAPPING_UNAVAILABLE$"):
        rollout.c2.execute_semantic_query(EVIDENCE, request)
    status = rollout.service.get_status(EVIDENCE, rollout.request.operation_id)
    assert status.status == "PUBLISHED_NOT_ENABLED" and status.formal.status == "REVOKED"
    assert status.candidate.status == "INVALIDATED" and status.pointer.current is None


def test_a5_journal_sql_claims_once_and_publication_mark_failure_rolls_back():
    cursor, connection = Mock(), Mock()
    connection.cursor.return_value = cursor
    repository = MySQLRepository(lambda: connection)
    journal = MySQLPublicationJournal(repository)
    operation = PublicationOperation("d" * 32, "b" * 64, "mapping", 2, 1, "c" * 64, "{}")
    assert journal.claim(operation)
    cursor.fetchone.return_value = (operation.owner_ref, operation.details, 1, 0, None)
    assert journal.read(operation.operation_id) == PublicationRecord(operation.owner_ref, operation.details, published=True)
    release = FormalRevision(mapping_id="mapping", revision=2, generation=2, status="PUBLISHED")
    with pytest.raises(A5Error, match="^OPERATION_CONFLICT$"):
        with repository.transaction() as store:
            cursor.rowcount = 1
            store.set_formal_revision(release, 1)
            cursor.rowcount = 0
            store.mark_operation_published(operation.operation_id, operation.owner_ref, release, operation.mapping_digest)
    connection.rollback.assert_called_once()
    statement, params = cursor.execute.call_args.args
    assert "expected_generation = %s AND mapping_digest = %s" in statement
    assert params == (operation.operation_id, operation.owner_ref, b"mapping", 2, 1, operation.mapping_digest)
