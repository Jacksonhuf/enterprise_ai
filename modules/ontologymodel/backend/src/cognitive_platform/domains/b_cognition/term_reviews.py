"""B2.1 approval ledger. Only the trusted host can authenticate historical grants."""

from datetime import UTC, datetime
from hashlib import sha256

from cognitive_platform.domains.g_governance.access_control import AccessControl, AccessRequest
from cognitive_platform.shared.errors import AuthorizationDenied

from .b2_model import B2Error, B2Reference, fingerprint
from .b2_mysql import MySQLRepository
from .b2_reviews import ReviewAuthority, ReviewDecision, ReviewGrant


class MySQLTermReviews:
    def __init__(self, connect, *, identity_provider, policy_provider, authorized, approval,
                 other_reviews=None, clock=None):
        self._repository = MySQLRepository(connect)
        self._identity = identity_provider
        self._access = AccessControl(identity_provider, policy_provider)
        self._other = other_reviews
        self._clock = clock or (lambda: datetime.now(UTC))
        self._authority = ReviewAuthority(latest=self._latest, authorized=authorized, approval=approval,
                                          clock=self._clock, commit=self._commit)

    @staticmethod
    def _exact(store, reference):
        if type(reference) is not B2Reference or reference.kind != "TERM":
            raise AuthorizationDenied()
        row = store.get(reference.key(), reference.revision)
        if not row or row.digest != reference.digest:
            raise AuthorizationDenied()
        return row

    def _authorize(self, evidence, row, action):
        scope = row.key.scope()
        self._access.authorize(evidence, AccessRequest(action, "b2.definition", frozenset((
            scope, f"{scope}/version/{row.revision}", f"b2/domain/{row.definition.domain}"))))
        context = self._identity.authenticate(evidence)
        if context is None:
            raise AuthorizationDenied()
        return sha256(context.user.subject.encode()).hexdigest()

    @staticmethod
    def _event(store, reference):
        record = store.review_event(reference)
        if record is None:
            return None
        try:
            grant = ReviewGrant.model_validate_json(record["grant_json"])
            decision = ReviewDecision.model_validate_json(record["decision_json"])
        except (ValueError, TypeError):
            raise B2Error("STORAGE_ERROR") from None
        if (grant.reference != reference or record["version_digest"] != reference.digest
                or record["event_no"] != decision.revision or record["decision_digest"] != fingerprint(decision)
                or decision.grant_digest != fingerprint(grant) or decision.evidence_ref != reference.digest
                or (record["event_no"] == 1 and record["actor_digest"] != grant.reviewer)
                or decision.outcome != ("APPROVED" if record["event_no"] == 1 else "REJECTED")):
            raise B2Error("STORAGE_ERROR")
        return grant, decision, record["decision_digest"]

    def _latest(self, evidence, reference):
        with self._repository.transaction(readonly=True) as store:
            self._exact(store, reference)
            return self._event(store, reference)

    def _commit(self, evidence, grant, decision):
        with self._repository.transaction() as store:
            row = self._exact(store, grant.reference)
            actor = self._authorize(evidence, row, "b2.review")
            if actor != grant.reviewer or decision.evidence_ref != row.digest:
                raise AuthorizationDenied()
            # The unique event key arbitrates concurrent first decisions.
            store.append_review(grant, decision, actor)

    def issue_first(self, evidence, grant, evidence_ref):
        if type(grant) is not ReviewGrant or grant.reference.kind != "TERM":
            raise AuthorizationDenied()
        return self._authority.issue_first(evidence, grant, evidence_ref)

    def read_approval(self, evidence, reference):
        if reference.kind != "TERM":
            return self._other.read_approval(evidence, reference) if self._other else None
        return self._authority.read_approval(evidence, reference)

    def withdraw(self, evidence, reference):
        """Append a terminal withdrawal. No approval or lifecycle row is rewritten."""
        with self._repository.transaction() as store:
            row = self._exact(store, reference)
            actor = self._authorize(evidence, row, "b2.withdraw_review")
            current = self._event(store, reference)
            if not current:
                raise B2Error("APPROVAL_REQUIRED")
            grant, prior, _ = current
            if prior.revision == 2:
                return prior
            decision = ReviewDecision(grant_digest=prior.grant_digest, revision=2, decided=self._clock(),
                                      outcome="REJECTED", evidence_ref=prior.evidence_ref)
            if decision.decided < prior.decided:
                raise AuthorizationDenied()
            store.append_review(grant, decision, actor)
            return decision
