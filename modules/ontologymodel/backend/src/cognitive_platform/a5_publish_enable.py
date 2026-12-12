"""Fixed A5 → C2 publication sequence over public application services."""

from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from threading import Lock
from typing import Annotated, Literal, Protocol

from pydantic import AwareDatetime, Field, TypeAdapter, ValidationError

from cognitive_platform.domains.a_assets.a5_model import (
    A5Error, FormalRevision, PublicationOperation, PublicationRecord, candidate_digest, publication_owner,
)
from cognitive_platform.domains.a_assets.a5_service import A5Service
from cognitive_platform.domains.c_resources.c2_model import (
    ActivationConfirmation, C2Error, ConfigRef, Digest, OperationId, PublicationGuard, Record, Revision,
    RuntimeKey, RuntimePointer, RuntimeStatus,
)
from cognitive_platform.domains.c_resources.c2_service import C2Service
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import SecurityContext


class PublishRequest(Record):
    operation_id: OperationId
    key: RuntimeKey
    revision: Revision
    mapping_digest: Digest
    expected_generation: Annotated[int, Field(ge=0, lt=2**64 - 1)]
    before: RuntimePointer
    expires_at: AwareDatetime


@dataclass(frozen=True)
class PublishIntent:
    """A trusted provider issues this only for an explicit publish-and-enable action."""

    request: PublishRequest
    context: SecurityContext = field(repr=False)


class IntentAuthority(Protocol):
    def resolve(self, evidence: object, consent: object) -> PublishIntent | None: ...


class PublicationJournal(Protocol):
    def claim(self, operation: PublicationOperation) -> bool: ...

    def read(self, operation_id: str) -> PublicationRecord | None: ...

    def finish(self, operation_id: str, failure_code: str | None) -> None: ...


class CandidateProvisioner(Protocol):
    def load(self, evidence: object, ref: ConfigRef) -> None: ...


@dataclass(frozen=True)
class PublishStatus:
    operation_id: str
    status: Literal["NOT_PUBLISHED", "PUBLISHED_NOT_ENABLED", "ENABLED", "STATE_UNKNOWN"]
    published: bool
    finished: bool
    formal: FormalRevision | None = None
    pointer: RuntimePointer | None = None
    candidate: RuntimeStatus | None = None
    failure_code: str | None = None
    read_error: str | None = None


def _context(identities, evidence):
    try:
        context = identities.authenticate(evidence)
        if type(context) is SecurityContext:
            return context
    except Exception:
        pass
    raise AuthorizationDenied()


class PublicationConfirmations:
    """Single-use, process-local handoff from the validated operation to C2."""

    def __init__(self, identities, *, clock=lambda: datetime.now(UTC)):
        self._identities = identities
        self._clock = clock
        self._lock = Lock()
        self._issued = {}

    @contextmanager
    def _issue(self, intent, release, status):
        request = intent.request
        origin = status.publication
        deps = status.dependencies
        if (status.status != "VALIDATED" or origin is None or origin.operation_id != request.operation_id
                or status.ref.key != request.key or status.ref.revision != request.before.last_revision + 1
                or origin.expected_current not in (None, request.before.current)
                or (deps.mapping_revision, deps.mapping_digest, deps.mapping_approval_ref)
                != (request.revision, request.mapping_digest, release.approval_ref)
                or request.expires_at <= self._clock()):
            raise AuthorizationDenied()
        confirmation = ActivationConfirmation(
            config=status.ref, expected_current=origin.expected_current,
            actor_ref=publication_owner(intent.context), confirmation_ref=f"a5.confirmation.{request.operation_id}",
            operation_id=request.operation_id, expires_at=request.expires_at,
        )
        token = object()
        with self._lock:
            self._issued[token] = (intent, confirmation)
        try:
            yield token
        finally:
            with self._lock:
                self._issued.pop(token, None)

    def verify(self, evidence, config, expected_current, confirmation):
        if type(confirmation) is not object:
            return None
        context = _context(self._identities, evidence)
        with self._lock:
            pending = self._issued.get(confirmation)
            if pending is None:
                return None
            intent, signed = pending
            if (intent.context != context or signed.config != config or signed.expected_current != expected_current
                    or signed.expires_at <= self._clock()):
                return None
            del self._issued[confirmation]
            return signed


_OPERATION_ID = TypeAdapter(OperationId)


class PublishAndEnableService:
    def __init__(self, a5: A5Service, c2: C2Service, *, intents: IntentAuthority, identities,
                 journal: PublicationJournal, provisioner: CandidateProvisioner,
                 confirmations: PublicationConfirmations, clock=lambda: datetime.now(UTC)):
        self._a5, self._c2 = a5, c2
        self._intents, self._identities, self._journal = intents, identities, journal
        self._provisioner, self._confirmations, self._clock = provisioner, confirmations, clock

    def execute(self, evidence, consent):
        context = _context(self._identities, evidence)
        try:
            intent = self._intents.resolve(evidence, consent)
        except Exception:
            raise AuthorizationDenied() from None
        if type(intent) is not PublishIntent or intent.context != context:
            raise AuthorizationDenied()
        try:
            request = PublishRequest.model_validate(intent.request)
        except ValidationError:
            raise AuthorizationDenied() from None

        owner = publication_owner(context)
        prior = self._journal.read(request.operation_id)
        if prior is not None:
            if prior.owner_ref != owner or PublishRequest.model_validate_json(prior.details) != request:
                raise AuthorizationDenied()
            return self.get_status(evidence, request.operation_id)

        if request.expires_at <= self._clock():
            raise AuthorizationDenied()
        key = request.key
        snapshot = self._a5.get(evidence, key.mapping_id, revision=request.revision)
        if snapshot.candidate.kind != "RELATIONAL" or candidate_digest(snapshot.candidate) != request.mapping_digest:
            raise AuthorizationDenied()
        if self._c2.get_runtime_pointer(evidence, key) != request.before:
            raise C2Error("ACTIVATION_CONFLICT")

        operation = PublicationOperation(request.operation_id, owner, key.mapping_id, request.revision,
                                         request.expected_generation, request.mapping_digest, request.model_dump_json())
        if not self._journal.claim(operation):
            prior = self._journal.read(request.operation_id)
            if (prior is None or prior.owner_ref != owner
                    or PublishRequest.model_validate_json(prior.details) != request):
                raise AuthorizationDenied()
            return self.get_status(evidence, request.operation_id)

        failure_code = None
        try:
            self._run(evidence, intent)
        except AuthorizationDenied:
            failure_code = "AUTHORIZATION_DENIED"
        except (A5Error, C2Error) as failure:
            failure_code = failure.code
        except Exception:
            failure_code = "OPERATION_UNAVAILABLE"
        self._journal.finish(request.operation_id, failure_code)
        return self.get_status(evidence, request.operation_id)

    def _run(self, evidence, intent):
        request = intent.request
        if request.expires_at <= self._clock():
            raise AuthorizationDenied()
        release = self._a5.publish(evidence, request.key.mapping_id, request.revision,
                                   expected_generation=request.expected_generation, operation_id=request.operation_id,
                                   expected_candidate_digest=request.mapping_digest, expected_asset_id=request.key.asset_id)
        guard = PublicationGuard(operation_id=request.operation_id, before=request.before,
                                 mapping_revision=request.revision, mapping_digest=request.mapping_digest,
                                 approval_ref=release.approval_ref)
        candidate = self._c2.prepare_runtime_config(evidence, request.key, publication=guard)
        self._provisioner.load(evidence, candidate.ref)
        validated = self._c2.validate_runtime_config(evidence, candidate.ref)
        if validated.ref != candidate.ref:
            raise C2Error("ONTOP_BINDING_CHANGED")
        with self._confirmations._issue(intent, release, validated) as confirmation:
            self._c2.activate_runtime_config(evidence, validated.ref,
                                             expected_current=validated.publication.expected_current,
                                             confirmation=confirmation)

    def get_status(self, evidence, operation_id):
        owner = publication_owner(_context(self._identities, evidence))
        try:
            operation_id = _OPERATION_ID.validate_python(operation_id, strict=True)
        except ValidationError:
            raise AuthorizationDenied() from None
        record = self._journal.read(operation_id)
        if record is None or record.owner_ref != owner:
            raise AuthorizationDenied()
        request = PublishRequest.model_validate_json(record.details)
        state = {"operation_id": operation_id, "published": record.published, "finished": record.finished,
                 "failure_code": record.failure_code}
        if not record.published:
            return PublishStatus(status="NOT_PUBLISHED", **state)
        try:
            state["formal"] = self._a5.get_formal_revision(evidence, request.key.mapping_id)
            state["pointer"], state["candidate"] = self._c2.get_publication_candidate(
                evidence, request.key, operation_id=operation_id, revision=request.before.last_revision + 1,
            )
            formal, pointer, candidate = state["formal"], state["pointer"], state["candidate"]
            if (formal is not None and formal.status == "PUBLISHED" and formal.revision == request.revision
                    and formal.generation == request.expected_generation + 1 and candidate is not None
                    and pointer.current == candidate.ref and candidate.activation_event_ref is not None):
                state["candidate"] = self._c2.get_runtime_status(evidence, request.key, ref=candidate.ref)
                if state["candidate"].status == "ACTIVE":
                    return PublishStatus(status="ENABLED", **state)
        except (A5Error, C2Error) as failure:
            return PublishStatus(status="STATE_UNKNOWN", read_error=failure.code, **state)
        return PublishStatus(status="PUBLISHED_NOT_ENABLED", **state)
