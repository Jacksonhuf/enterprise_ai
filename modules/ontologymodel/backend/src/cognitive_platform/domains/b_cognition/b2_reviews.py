"""Verify the latest owning review against an independently authenticated historical grant."""

from typing import Literal

from pydantic import AwareDatetime

from cognitive_platform.shared.errors import AuthorizationDenied

from .b2_model import B2Error, B2Reference, Digest, Record, Revision, Token, fingerprint


class ReviewGrant(Record):
    reference: B2Reference
    reviewer: Digest
    client: Digest
    client_kind: Literal["application", "agent"]
    scope: Digest
    issued: AwareDatetime
    deadline: AwareDatetime
    expires: AwareDatetime


class ReviewDecision(Record):
    grant_digest: Digest
    revision: Revision
    decided: AwareDatetime
    outcome: Literal["APPROVED", "REJECTED"]
    evidence_ref: Token


class ReviewAuthority:
    """The trusted store authenticates both records, decision head and withdrawal status.

    Only the owning professional adapter issues decisions. No caller-supplied proof.
    """

    def __init__(self, *, latest, authorized, approval, clock, commit=None):
        self.latest, self.authorized = latest, authorized
        self.approval, self.clock = approval, clock
        self.commit = commit

    def issue_first(self, evidence, grant, evidence_ref):
        """Commit only an authenticated first approval. Never retry an uncertain write here."""
        grant = ReviewGrant.model_validate(grant)
        if self.commit is None or grant.reference.kind not in ("TERM", "METRIC", "RULE"):
            raise AuthorizationDenied()
        if grant.reference.kind == "TERM" and self.latest(evidence, grant.reference) is not None:
            # A rejection, withdrawal or expired grant is not a new first decision.
            raise AuthorizationDenied()
        digest = fingerprint(grant)
        decision = ReviewDecision(grant_digest=digest, revision=1, decided=self.clock(),
                                  outcome="APPROVED", evidence_ref=evidence_ref)
        if (not grant.issued <= decision.decided < grant.deadline <= grant.expires
                or self.authorized(evidence, grant, decision) is not True):
            raise AuthorizationDenied()
        self.commit(evidence, grant, decision)
        proof = self.read_approval(evidence, grant.reference)
        if proof != self.approval(grant.reference, decision.revision, decision.evidence_ref):
            raise AuthorizationDenied()
        return proof

    def verified_decision(self, evidence, reference):
        try:
            if type(reference) is not B2Reference or reference.kind not in ("TERM", "METRIC", "RULE"):
                return None
            grant, decision, head = self.latest(evidence, reference)
            grant = ReviewGrant.model_validate(grant)
            decision = ReviewDecision.model_validate(decision)
            if (grant.reference != reference or decision.grant_digest != fingerprint(grant)
                    or decision.outcome != "APPROVED" or head != fingerprint(decision)
                    or not grant.issued <= decision.decided < grant.deadline <= grant.expires
                    or self.authorized(evidence, grant, decision) is not True
                    or not decision.decided <= self.clock() < grant.expires):
                return None
            return grant, decision
        except (AuthorizationDenied, B2Error):
            raise
        except Exception:
            return None

    def read_approval(self, evidence, reference):
        verified = self.verified_decision(evidence, reference)
        if verified is None:
            return None
        _, decision = verified
        try:
            return self.approval(reference, decision.revision, decision.evidence_ref)
        except (AuthorizationDenied, B2Error):
            raise
        except Exception:
            return None
