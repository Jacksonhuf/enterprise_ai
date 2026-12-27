"""C2 control plane and in-process D2 query provider."""

from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from time import monotonic
from typing import Protocol

from pydantic import TypeAdapter, ValidationError

from cognitive_platform.domains.g_governance.access_control import AccessRequest
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import CallMode, SecurityContext

from .c2_fact_evidence import (FactApproval, FactEvidence, FactPorts, FactRead, FactReceipt, FactRequest, FactValue,
                               VerifiedFacts, VerifiedFactSet, verify_fact_plan, verify_fact_read)
from .c2_model import (ActivationConfirmation, AuditEvent, AuditReceipt, Binding, C2Error, ConfigRef, OperationId,
                       MaterializedResultRead, PublicationGuard, PublicationPreparation, QueryRequest, QueryResult,
                       Ref, ResultEvidence, ResultEvidenceReceipt, ReviewedResult, ReviewedResultApproval,
                       ReviewedResultPorts, ReviewedResultRequest, Revision,
                       RuntimeKey, RuntimePointer, RuntimeStatus, Scope, digest, result_context_digest)
from .c2_obda import compile_config
from .c2_query import compile_query, normalize, query_terms


_CHANGE = {
    "DEPENDENCY_CHANGED": "STALE",
    "ASSET_INACTIVE": "INVALIDATED",
    "MAPPING_UNAVAILABLE": "INVALIDATED",
    "RESOURCE_INACTIVE": "INVALIDATED",
}
_REF = TypeAdapter(Ref)
_OPERATION_ID = TypeAdapter(OperationId)
_REVISION = TypeAdapter(Revision)


class RuntimeRepository(Protocol):
    """Serialize writes for one runtime key, with rollback on exceptions."""

    def transaction(self, key: RuntimeKey, *, readonly: bool = False): ...


def _checked(schema, value):
    try:
        return schema.model_validate(value)
    except ValidationError:
        raise C2Error("INVALID_INPUT") from None


class C2Service:
    def __init__(self, repository: RuntimeRepository, *, dependencies, ontop, access, identities,
                 confirmations, scopes, audit, limits, clock=lambda: datetime.now(UTC),
                 reviewed_results: ReviewedResultPorts | None = None, facts: FactPorts | None = None):
        self._repository = repository
        self._dependencies = dependencies
        self._ontop = ontop
        self._access = access
        self._identities = identities
        self._confirmations = confirmations
        self._scopes = scopes
        self._audit = audit
        self._limits = limits
        self._clock = clock
        self._reviewed_results = reviewed_results
        self._facts = facts

    @contextmanager
    def _slot(self, key, *, readonly=False):
        try:
            with self._repository.transaction(key, readonly=readonly) as slot:
                yield slot
        except (C2Error, AuthorizationDenied):
            raise
        except Exception:
            raise C2Error("RUNTIME_STORE_UNAVAILABLE") from None

    def _authorize(self, evidence, action, key):
        try:
            request = AccessRequest(
                f"c2.{action}", "c2.runtime",
                frozenset((f"a1/asset/{key.asset_id}", f"a5/mapping/{key.mapping_id}")),
            )
            if self._access.authorize(evidence, request) != request:
                raise AuthorizationDenied()
        except Exception:
            raise AuthorizationDenied() from None

    def _observe(self, evidence, key):
        try:
            observation = self._dependencies.observe(evidence, key)
            if observation.dependencies.key != key:
                raise C2Error("DEPENDENCY_MISMATCH")
            return observation
        except (C2Error, AuthorizationDenied):
            raise
        except Exception:
            raise C2Error("DEPENDENCY_UNAVAILABLE") from None

    @staticmethod
    def _entry(slot, ref):
        entry = slot.get(ref.revision)
        if entry is None or entry[0].ref != ref or entry[1].ref != ref:
            raise C2Error("CONFIG_NOT_FOUND")
        return entry

    @staticmethod
    def _selection(slot):
        entry = slot.get(slot.current)
        if slot.current is not None and (entry is None or entry[1].status != "ACTIVE"):
            raise C2Error("RUNTIME_STORE_INCONSISTENT")
        return entry

    def _event(self, evidence, status, kind, *, actor=None, call_id=None, reference=None, reason=None):
        try:
            event = AuditEvent(kind=kind, config=status.ref, actor_ref=actor, call_id=call_id,
                               dependency_digest=digest(status.dependencies.model_dump(mode="json")),
                               reference=reference, reason=reason)
            receipt = self._audit.record(evidence, event)
            if type(receipt) is AuditReceipt and receipt.event == event:
                return _REF.validate_python(receipt.ref, strict=True)
        except Exception:
            pass
        raise C2Error("AUDIT_UNAVAILABLE")

    def _fresh(self, evidence, config):
        observed = self._observe(evidence, config.ref.key)
        if observed.dependencies != config.dependencies:
            raise C2Error("DEPENDENCY_CHANGED")
        return observed

    def _expire(self, evidence, slot, status, code, *, actor=None, call_id=None):
        if code not in _CHANGE or status.status in ("STALE", "INVALIDATED", "SUPERSEDED"):
            return
        state = _CHANGE[code]
        event_ref = self._event(evidence, status, state, actor=actor, call_id=call_id, reason=code)
        slot.save(status.model_copy(update={"status": state, "reason": code, "transition_event_ref": event_ref}))
        if slot.current == status.ref.revision:
            slot.select(None)

    @staticmethod
    def _pointer(slot, current):
        return RuntimePointer(current=current[0].ref if current else None, last_revision=slot.last)

    def get_runtime_pointer(self, evidence, key: RuntimeKey):
        key = _checked(RuntimeKey, key)
        self._authorize(evidence, "read", key)
        with self._slot(key, readonly=True) as slot:
            return self._pointer(slot, self._selection(slot))

    def get_publication_candidate(self, evidence, key: RuntimeKey, *, operation_id: str, revision: int):
        """Read the stored pointer and this operation's candidate from one local snapshot."""
        key = _checked(RuntimeKey, key)
        try:
            operation_id = _OPERATION_ID.validate_python(operation_id, strict=True)
            revision = _REVISION.validate_python(revision, strict=True)
        except ValidationError:
            raise C2Error("INVALID_INPUT") from None
        self._authorize(evidence, "read", key)
        with self._slot(key, readonly=True) as slot:
            pointer = self._pointer(slot, self._selection(slot))
            entry = slot.get(revision)
            if entry is not None and entry[1].publication is not None:
                if entry[1].publication.operation_id == operation_id:
                    return pointer, entry[1]
            return pointer, None

    def prepare_runtime_config(self, evidence, key: RuntimeKey, *, publication: PublicationGuard | None = None):
        key = _checked(RuntimeKey, key)
        if publication is not None:
            publication = _checked(PublicationGuard, publication)
        self._authorize(evidence, "prepare", key)
        with self._slot(key) as slot:
            current = self._selection(slot)
            if publication is not None and self._pointer(slot, current) != publication.before:
                raise C2Error("ACTIVATION_CONFLICT")
            observed = self._observe(evidence, key)
            deps = observed.dependencies
            if publication is not None and (
                deps.mapping_revision, deps.mapping_digest, deps.mapping_approval_ref
            ) != (publication.mapping_revision, publication.mapping_digest, publication.approval_ref):
                raise C2Error("DEPENDENCY_CHANGED")
            config = compile_config(observed, slot.last + 1)
            if current and current[0].dependencies != deps:
                self._expire(evidence, slot, current[1], "DEPENDENCY_CHANGED",
                             call_id=publication.operation_id if publication else None)
                current = None
            preparation = None if publication is None else PublicationPreparation(
                operation_id=publication.operation_id, expected_current=self._pointer(slot, current).current,
            )
            status = RuntimeStatus(
                ref=config.ref, dependencies=config.dependencies, generator=config.generator,
                obda_digest=config.obda_digest, ontology_digest=config.ontology_digest, status="PREPARED",
                publication=preparation,
            )
            slot.append(config, status)
        return status

    def export_candidate(self, evidence, ref: ConfigRef):
        """Operator-only export for provisioning a private immutable deployment."""
        ref = _checked(ConfigRef, ref)
        self._authorize(evidence, "provision", ref.key)
        with self._slot(ref.key, readonly=True) as slot:
            config, status = self._entry(slot, ref)
            if status.status not in ("PREPARED", "FAILED", "VALIDATED"):
                raise C2Error("CONFIG_NOT_CANDIDATE")
            self._fresh(evidence, config)
            return config

    def validate_runtime_config(self, evidence, ref: ConfigRef):
        ref = _checked(ConfigRef, ref)
        self._authorize(evidence, "validate", ref.key)
        failure = None
        with self._slot(ref.key) as slot:
            config, status = self._entry(slot, ref)
            if status.status not in ("PREPARED", "FAILED"):
                raise C2Error("CONFIG_NOT_CANDIDATE")
            try:
                observed = self._fresh(evidence, config)
                binding = self._ontop.validate(config, observed.connection)
                if type(binding) is not Binding or binding.config != ref:
                    raise C2Error("ONTOP_BINDING_CHANGED")
                self._fresh(evidence, config)
            except C2Error as exc:
                failure = exc
                if exc.code in _CHANGE:
                    self._expire(evidence, slot, status, exc.code)
                else:
                    slot.save(status.model_copy(update={"status": "FAILED", "reason": exc.code, "binding": None}))
            else:
                status = status.model_copy(update={"status": "VALIDATED", "binding": binding, "reason": None})
                slot.save(status)
        if failure:
            raise failure
        return status

    def _confirmation(self, evidence, ref, expected, confirmation):
        try:
            verified = self._confirmations.verify(evidence, ref, expected, confirmation)
            if (type(verified) is ActivationConfirmation and verified.config == ref
                    and verified.expected_current == expected):
                return verified
        except Exception:
            pass
        raise AuthorizationDenied()

    def activate_runtime_config(self, evidence, ref: ConfigRef, *, expected_current: ConfigRef | None,
                                confirmation: object):
        ref = _checked(ConfigRef, ref)
        expected = None if expected_current is None else _checked(ConfigRef, expected_current)
        if expected is not None and expected.key != ref.key:
            raise C2Error("INVALID_INPUT")
        self._authorize(evidence, "activate", ref.key)
        failure = None
        with self._slot(ref.key) as slot:
            verified = self._confirmation(evidence, ref, expected, confirmation)
            current = self._selection(slot)
            active_ref = current[0].ref if current else None
            if active_ref != expected:
                raise C2Error("ACTIVATION_CONFLICT")
            config, status = self._entry(slot, ref)
            origin = status.publication
            if origin is not None:
                if (verified.operation_id != origin.operation_id or expected != origin.expected_current
                        or verified.expires_at is None or verified.expires_at <= self._clock()):
                    raise AuthorizationDenied()
                if slot.last != ref.revision:
                    raise C2Error("ACTIVATION_CONFLICT")
            elif verified.operation_id is not None:
                raise AuthorizationDenied()
            if status.status != "VALIDATED" or status.binding is None:
                raise C2Error("CONFIG_NOT_VALIDATED")
            try:
                observed = self._fresh(evidence, config)
                if not status.binding.scope_proof_ref:
                    raise C2Error("SCOPE_UNENFORCEABLE")
                self._ontop.check(config, observed.connection, status.binding)
                self._fresh(evidence, config)
                if origin is not None and verified.expires_at <= self._clock():
                    raise AuthorizationDenied()
                event_ref = self._event(evidence, status, "ACTIVATION_AUTHORIZED", actor=verified.actor_ref,
                                        call_id=verified.operation_id, reference=verified.confirmation_ref)
                self._fresh(evidence, config)
                if origin is not None and verified.expires_at <= self._clock():
                    raise AuthorizationDenied()
            except C2Error as exc:
                if exc.code == "AUDIT_UNAVAILABLE":
                    raise
                failure = exc
                self._activation_failed(evidence, slot, config, status, current, verified, exc)
            else:
                # The pointer records the commit. The audit receipt records its authorization.
                if current:
                    slot.save(current[1].model_copy(update={"status": "SUPERSEDED"}))
                status = status.model_copy(update={"status": "ACTIVE", "activation_event_ref": event_ref})
                slot.save(status)
                slot.select(ref.revision)
        if failure:
            raise failure
        return status

    def _activation_failed(self, evidence, slot, config, status, current, confirmation, failure):
        actor = confirmation.actor_ref
        event = self._event(evidence, status, "ACTIVATION_FAILED", actor=actor, reason=failure.code,
                            call_id=confirmation.operation_id, reference=confirmation.confirmation_ref)
        if failure.code in _CHANGE:
            self._expire(evidence, slot, status, failure.code, actor=actor)
        else:
            slot.save(status.model_copy(update={"status": "FAILED", "binding": None, "reason": failure.code,
                                                "transition_event_ref": event}))
        if current is None:
            return
        old_config, old_status = current
        try:
            observed = self._fresh(evidence, old_config)
            if old_config.dependencies != config.dependencies:
                return
            self._ontop.check(old_config, observed.connection, old_status.binding)
            self._fresh(evidence, old_config)
        except C2Error as exc:
            self._expire(evidence, slot, old_status, exc.code, actor=actor)
            return
        self._event(evidence, old_status, "LAST_GOOD_RETAINED", actor=actor, reference=event)

    def get_runtime_status(self, evidence, key: RuntimeKey, *, ref: ConfigRef | None = None):
        key = _checked(RuntimeKey, key)
        ref = _checked(ConfigRef, ref) if ref is not None else None
        if ref is not None and ref.key != key:
            raise C2Error("INVALID_INPUT")
        self._authorize(evidence, "read", key)
        with self._slot(key, readonly=True) as slot:
            selected = self._entry(slot, ref) if ref else self._selection(slot)
            if selected is None:
                raise C2Error("CONFIG_NOT_ACTIVE")
            config, status = selected
            if status.status in ("STALE", "INVALIDATED", "SUPERSEDED"):
                return status
            try:
                observed = self._fresh(evidence, config)
                if status.status == "ACTIVE":
                    self._ontop.verify_binding(config, observed.connection, status.binding)
            except C2Error as exc:
                if exc.code not in _CHANGE:
                    raise
                return status.model_copy(update={"status": _CHANGE[exc.code], "reason": exc.code})
            return status

    def _identity(self, evidence):
        try:
            context = self._identities.authenticate(evidence)
            if type(context) is SecurityContext and context.mode is CallMode.DELEGATED:
                return context
        except Exception:
            pass
        raise AuthorizationDenied()

    def _scope(self, evidence, context, request):
        try:
            scope = self._scopes.resolve(evidence, context, request)
            if (type(scope) is Scope and scope.context == context and scope.request == request
                    and self._remaining(scope) > 0):
                _REF.validate_python(scope.scope_ref, strict=True)
                if scope.batch_ref is not None or scope.coverage_ref is not None:
                    _REF.validate_python(scope.batch_ref, strict=True)
                if scope.coverage_ref is not None:
                    _REF.validate_python(scope.coverage_ref, strict=True)
                return scope
        except Exception:
            pass
        raise C2Error("QUERY_DENIED")

    def _remaining(self, scope):
        return (scope.expires_at - self._clock()).total_seconds()

    def authorize_metric_reuse(self, evidence, request):
        """Recheck the exact approved slice and both principals without fetching the value again."""
        if type(request) is FactRequest and self._facts is not None:
            checkpoint = self._fact_checkpoint
        elif type(request) is ReviewedResultRequest and self._reviewed_results is not None:
            checkpoint = self._result_checkpoint
        else:
            raise AuthorizationDenied()
        request = _checked(type(request), request)
        context = self._identity(evidence)
        self._authorize(evidence, "query", request.config.key)
        with self._slot(request.config.key) as slot:
            config, status = self._entry(slot, request.config)
            binding = status.binding
            if (slot.current != config.ref.revision or status.status != "ACTIVE" or binding is None
                    or binding.config != config.ref or not binding.scope_proof_ref):
                raise C2Error("CONFIG_NOT_ACTIVE")
            checkpoint(evidence, context, request, config, binding)
        return True

    def execute_reviewed_result(self, evidence, request: ReviewedResultRequest) -> ReviewedResult:
        """Read one reviewed, already materialized value with separate pre-read and read evidence."""
        request = _checked(ReviewedResultRequest, request)
        if self._reviewed_results is None:
            raise C2Error("RESULT_UNAVAILABLE")
        context = self._identity(evidence)
        key = request.config.key
        self._authorize(evidence, "query", key)
        context_digest = result_context_digest(context)

        # The slot pins the local config during the operation, not the remote fact snapshot.
        with self._slot(key) as slot:
            config, status = self._entry(slot, request.config)
            binding = status.binding
            if (slot.current != config.ref.revision or status.status != "ACTIVE"
                    or binding is None or binding.config != config.ref):
                raise C2Error("CONFIG_NOT_ACTIVE")
            if not binding.scope_proof_ref:
                raise C2Error("SCOPE_UNENFORCEABLE")
            deployment_digest = digest((binding.model_dump(mode="json"), config.obda_digest,
                                        config.ontology_digest, config.dependencies.connection_digest))
            approved = self._result_checkpoint(evidence, context, request, config, binding)
            started_at = self._clock()
            timeout = min(self._limits.timeout, (approved.valid_until - started_at).total_seconds())
            if timeout <= 0:
                raise C2Error("RESULT_DENIED")
            read = self._read_reviewed_result(evidence, context, request, approved, binding, timeout=timeout)
            finished_at = self._clock()
            if finished_at > started_at + timedelta(seconds=timeout):
                raise C2Error("RESULT_TIMEOUT")
            value = self._verified_value(read, request, approved, context_digest, deployment_digest,
                                         started_at, finished_at)
            self._result_checkpoint(evidence, context, request, config, binding, expected=approved)
            event = ResultEvidence(
                call_id=request.call_id, request_digest=request.request_digest, context_digest=context_digest,
                config=config.ref, deployment_digest=deployment_digest, review_ref=approved.review_ref,
                contribution_ref=approved.contribution_ref, read_ref=read.read_ref, observed_at=read.observed_at,
                approval_digest=digest({
                    **approved.model_dump(mode="json", exclude={"contribution_scopes"}),
                    "contribution_scopes": sorted(approved.contribution_scopes),
                }),
                value_digest=approved.value_digest,
            )
            evidence_ref = self._record_result(evidence, context, event)
            # A receipt attests the read. Recording it does not extend authorization to disclose.
            self._result_checkpoint(evidence, context, request, config, binding, expected=approved)
        return ReviewedResult(value=value, evidence_ref=evidence_ref)

    def _result_checkpoint(self, evidence, context, request, config, binding, *, expected=None):
        if self._identity(evidence) != context:
            raise AuthorizationDenied()
        self._authorize(evidence, "query", config.ref.key)
        try:
            candidate = self._reviewed_results.resolve(evidence, context, request)
            if type(candidate) is not ReviewedResultApproval:
                raise ValueError
            approved = ReviewedResultApproval.model_validate(candidate)
        except AuthorizationDenied:
            raise AuthorizationDenied() from None
        except Exception:
            raise C2Error("RESULT_UNAVAILABLE") from None
        if (approved.request_digest != request.request_digest
                or approved.context_digest != result_context_digest(context)
                or (expected is not None and approved != expected)
                or len(approved.contribution_scopes) > self._limits.scope_iris):
            raise C2Error("RESULT_DENIED")
        observed = self._fresh(evidence, config)
        self._ontop.verify_binding(config, observed.connection, binding)
        target = approved.target
        resource = target.resource
        deps = observed.dependencies
        # A5's published approval reference includes its generation, even for a repeated revision.
        if ((resource.mapping_id, resource.mapping_revision, target.mapping_release_ref, target.mapping_digest,
             resource.source_id, resource.source_revision)
                != (config.ref.key.mapping_id, deps.mapping_revision, deps.mapping_approval_ref, deps.mapping_digest,
                    deps.source_id, deps.source_revision)
                or not any((item.resource_id, item.revision) == (resource.resource_id, resource.resource_revision)
                           for item in deps.resources)):
            raise C2Error("RESULT_MISMATCH")
        # G1 must grant the whole owner-attested contribution set to both trusted principals.
        metric_scope = f"{request.metric.key().scope()}/version/{request.metric.revision}"
        access = AccessRequest("c2.result.read", "c2.result", approved.contribution_scopes | {metric_scope})
        try:
            if self._access.authorize(evidence, access) != access:
                raise AuthorizationDenied()
        except Exception:
            raise AuthorizationDenied() from None
        if self._identity(evidence) != context:
            raise AuthorizationDenied()
        if not approved.valid_from <= self._clock() < approved.valid_until:
            raise C2Error("RESULT_DENIED")
        return approved

    def _read_reviewed_result(self, evidence, context, request, approved, binding, *, timeout):
        try:
            read = self._reviewed_results.read(evidence, context, request, approved.target, binding, timeout=timeout)
        except TimeoutError:
            raise C2Error("RESULT_TIMEOUT") from None
        except AuthorizationDenied:
            raise AuthorizationDenied() from None
        except Exception:
            raise C2Error("RESULT_UNAVAILABLE") from None
        if type(read) is not MaterializedResultRead:
            raise C2Error("RESULT_MISMATCH")
        try:
            return MaterializedResultRead.model_validate(read)
        except ValidationError:
            raise C2Error("RESULT_MISMATCH") from None

    @staticmethod
    def _verified_value(read, request, approved, context_digest, deployment_digest, started_at, finished_at):
        if ((read.request_digest, read.context_digest, read.deployment_digest, read.contribution_ref)
                != (request.request_digest, context_digest, deployment_digest, approved.contribution_ref)
                or not started_at <= read.observed_at <= finished_at or len(read.rows) != 1):
            raise C2Error("RESULT_MISMATCH")
        row, = read.rows
        if ((row.target, row.metric, row.slice_digest, digest(row.value))
                != (approved.target, request.metric, request.slice_digest, approved.value_digest)):
            raise C2Error("RESULT_MISMATCH")
        return row.value

    def _record_result(self, evidence, context, event):
        try:
            receipt = self._reviewed_results.record(evidence, context, event)
            if type(receipt) is ResultEvidenceReceipt and receipt.event == event:
                return _REF.validate_python(receipt.ref, strict=True)
        except Exception:
            pass
        raise C2Error("RESULT_EVIDENCE_UNAVAILABLE")

    def execute_verified_facts(self, evidence, request: FactRequest) -> VerifiedFacts:
        """Disclose an entire approved fact bundle only after verification and durable receipt."""
        request = _checked(FactRequest, request)
        if self._facts is None:
            raise C2Error("FACT_UNAVAILABLE")
        context = self._identity(evidence)
        self._authorize(evidence, "query", request.config.key)
        context_digest = result_context_digest(context)

        # This pins only the C2 config. The independent source snapshot binds all facts and pages.
        with self._slot(request.config.key) as slot:
            config, status = self._entry(slot, request.config)
            binding = status.binding
            if (slot.current != config.ref.revision or status.status != "ACTIVE"
                    or binding is None or binding.config != config.ref):
                raise C2Error("CONFIG_NOT_ACTIVE")
            if not binding.scope_proof_ref:
                raise C2Error("SCOPE_UNENFORCEABLE")
            deployment = digest((binding.model_dump(mode="json"), config.obda_digest,
                                 config.ontology_digest, config.dependencies.connection_digest))
            approval = self._fact_checkpoint(evidence, context, request, config, binding)
            start = self._clock()
            timeout = min(self._limits.timeout, (approval.valid_until - start).total_seconds())
            if timeout <= 0:
                raise AuthorizationDenied()
            read = self._read_facts(evidence, context, request, approval, binding, timeout)
            end = self._clock()
            if end > start + timedelta(seconds=timeout):
                raise C2Error("FACT_TIMEOUT")
            if ((read.request_digest, read.context_digest, read.deployment_digest)
                    != (request.request_digest, context_digest, deployment)
                    or not start <= read.read_at <= end):
                raise C2Error("FACT_MISMATCH")
            verified = verify_fact_read(request, approval, read, limits=self._limits)
            self._fact_checkpoint(evidence, context, request, config, binding, expected=approval)
            event = FactEvidence(
                call_id=request.call_id, config=config.ref, deployment_digest=deployment,
                request_digest=request.request_digest, context_digest=context_digest,
                review_ref=approval.review_ref, read_ref=read.read_ref, read_at=read.read_at,
                observation=approval.observation, collections=tuple(summary for _, summary in verified),
            )
            bundle_ref, refs = self._record_facts(evidence, context, event)
            collections = tuple(
                VerifiedFactSet(name=summary.name, evidence_ref=refs[summary.name],
                                rows=tuple(FactValue.model_validate(row.model_dump(exclude={"scope"})) for row in rows))
                for rows, summary in verified
            )
            result = VerifiedFacts(collections=collections, evidence_ref=bundle_ref)
            if len(result.model_dump_json().encode()) > self._limits.response_bytes:
                raise C2Error("RESULT_BYTES_LIMIT")
            # Recording certifies the read, and does not extend authorization to disclose.
            self._fact_checkpoint(evidence, context, request, config, binding, expected=approval)
        return result

    def _fact_checkpoint(self, evidence, context, request, config, binding, *, expected=None):
        if self._identity(evidence) != context:
            raise AuthorizationDenied()
        self._authorize(evidence, "query", config.ref.key)
        try:
            approved = self._facts.resolve(evidence, context, request)
            if type(approved) is not FactApproval:
                raise AuthorizationDenied()
            approved = FactApproval.model_validate(approved)
        except AuthorizationDenied:
            raise AuthorizationDenied() from None
        except Exception:
            raise C2Error("FACT_UNAVAILABLE") from None
        if ((approved.request_digest, approved.context_digest) != (request.request_digest, result_context_digest(context))
                or (expected is not None and approved != expected)):
            raise AuthorizationDenied()
        plan_scope = f"c2/plan/{request.plan_ref}/version/{request.plan_revision}"
        for item in approved.collections:
            try:
                grant = AccessRequest("c2.fact.read", "c2.fact", item.scopes | {plan_scope})
                if len(item.scopes) > self._limits.scope_iris or self._access.authorize(evidence, grant) != grant:
                    raise AuthorizationDenied()
            except Exception:
                raise AuthorizationDenied() from None

        observed = self._fresh(evidence, config)
        self._ontop.verify_binding(config, observed.connection, binding)
        verify_fact_plan(request, approved)
        deps = observed.dependencies
        resources = {(item.resource_id, item.revision) for item in deps.resources}
        if ((approved.mapping_release_ref, approved.mapping_digest,
             approved.observation.source_id, approved.observation.source_revision)
                != (deps.mapping_approval_ref, deps.mapping_digest, deps.source_id, deps.source_revision)
                or any((item.resource.mapping_id, item.resource.mapping_revision)
                       != (config.ref.key.mapping_id, deps.mapping_revision)
                       or (item.resource.resource_id, item.resource.resource_revision) not in resources
                       for item in approved.collections)):
            raise C2Error("FACT_MISMATCH")
        now = self._clock()
        if (self._identity(evidence) != context or not approved.valid_from <= now < approved.valid_until
                or approved.observation.captured_at > now):
            raise AuthorizationDenied()
        return approved

    def _read_facts(self, evidence, context, request, approval, binding, timeout):
        try:
            read = self._facts.read(evidence, context, request, approval, binding, timeout=timeout, limits=self._limits)
        except TimeoutError:
            raise C2Error("FACT_TIMEOUT") from None
        except AuthorizationDenied:
            raise AuthorizationDenied() from None
        except Exception:
            raise C2Error("FACT_UNAVAILABLE") from None
        if type(read) is not FactRead:
            raise C2Error("FACT_MISMATCH")
        try:
            read = FactRead.model_validate(read)
        except ValidationError:
            raise C2Error("FACT_MISMATCH") from None
        if len(read.model_dump_json().encode()) > self._limits.response_bytes:
            raise C2Error("RESULT_BYTES_LIMIT")
        return read

    def _record_facts(self, evidence, context, event):
        try:
            receipt = self._facts.record(evidence, context, event)
            if type(receipt) is FactReceipt:
                receipt = FactReceipt.model_validate(receipt)
                refs = {item.name: item.evidence_ref for item in receipt.collections}
                if (receipt.event == event and refs.keys() == {item.name for item in event.collections}
                        and len(refs) == len(receipt.collections) and len({receipt.ref, *refs.values()}) == len(refs) + 1):
                    return receipt.ref, refs
        except Exception:
            pass
        raise C2Error("FACT_EVIDENCE_UNAVAILABLE")

    def execute_projection(self, evidence, ref, call_id, intent, timeout):
        """Read-only composition. Every constituent query has its own G1 decision and receipt."""
        import json
        from .c2_projection import Projection, project
        from .c2_sets import SetQuery, query_sets

        ref = _checked(ConfigRef, ref)
        self._authorize(evidence, "query", ref.key)
        context = self._identity(evidence)
        collection = isinstance(intent, dict) and "query_version" in intent
        spec = (SetQuery if collection else Projection).model_validate(intent)
        deadline = monotonic() + timeout
        with self._slot(ref.key, readonly=True) as slot:
            config, status = self._entry(slot, ref)
            if slot.current != ref.revision or status.status != "ACTIVE":
                raise C2Error("CONFIG_NOT_ACTIVE")
        grants = []

        def grant(query, index):
            request = QueryRequest(config=ref, call_id=f"{call_id}/{index}", query=query)
            scope = self._scope(evidence, context, request)
            grants.append(scope)
            return scope

        def fetch(scope):
            if collection:
                result = self._execute_query(evidence, scope.request, scope, deadline)
            else:
                result = self.execute_semantic_query(evidence, scope.request)
            if result.scope_ref != scope.scope_ref or result.config != status:
                raise C2Error("QUERY_DENIED")
            return result

        def read(query, index):
            scope = grant(query, index)
            return fetch(scope), frozenset(scope.subjects)

        if collection:
            mapping = self._fresh(evidence, config).derivation.snapshot.candidate
            types = {item.item_id: item.datatype for item in mapping.items if item.kind == "DATA_PROPERTY"}
            result = query_sets(config, spec, types, self._limits, grant, fetch, deadline)
            result["page"]["query_digest"] = digest(intent)
        else:
            result = project(config, spec, self._limits, read, timeout)
        self._authorize(evidence, "query", ref.key)
        if self.get_runtime_status(evidence, ref.key) != status or self._identity(evidence) != context:
            raise C2Error("CONFIG_NOT_ACTIVE")
        for scope in grants:
            current = self._scope(evidence, context, scope.request)
            if self._remaining(scope) <= 0 or not scope.same_access(current):
                raise C2Error("QUERY_DENIED")
        if collection and monotonic() >= deadline:
            raise C2Error("QUERY_TIMEOUT")
        if len(json.dumps(result, ensure_ascii=False).encode()) > self._limits.response_bytes:
            raise C2Error("RESULT_BYTES_LIMIT")
        return result

    def execute_semantic_query(self, evidence, request: QueryRequest):
        return self._execute_query(evidence, request, None, None)

    def _execute_query(self, evidence, request, expected, deadline):
        request = _checked(QueryRequest, request)
        key = request.config.key
        context = self._identity(evidence)
        self._authorize(evidence, "query", key)
        failure = None
        with self._slot(key) as slot:
            config, status = self._entry(slot, request.config)
            if slot.current != config.ref.revision or status.status != "ACTIVE" or status.binding is None:
                raise C2Error("CONFIG_NOT_ACTIVE")
            try:
                _, field = query_terms(config, request.query, self._limits)
                scope = self._scope(evidence, context, request)
                if expected is not None and not expected.same_access(scope):
                    raise C2Error("QUERY_DENIED")
                if not status.binding.scope_proof_ref:
                    raise C2Error("SCOPE_UNENFORCEABLE")
                query = compile_query(config, request.query, scope, self._limits)
                observed = self._fresh(evidence, config)
                remaining = self._remaining(scope)
                if remaining <= 0:
                    raise C2Error("QUERY_DENIED")
                if deadline is not None:
                    remaining = min(remaining, deadline - monotonic())
                    if remaining <= 0:
                        raise C2Error("QUERY_TIMEOUT")
                payload = self._ontop.execute(config, observed.connection, status.binding, query, timeout=remaining)
                rows = normalize(payload, query, edge=field is not None and field.target is not None)
                self._fresh(evidence, config)
                # Rejection applies to the whole response. The DB scope is set before execution.
                self._verify_result_scope(scope, query, rows)
                latest_scope = self._scope(evidence, context, request)
                if self._remaining(scope) <= 0 or not scope.same_access(latest_scope):
                    raise C2Error("QUERY_DENIED")
                count = request.query.operation == "COUNT"
                size = request.query.limit or self._limits.rows
                result = QueryResult(
                    call_id=request.call_id, config=status, scope_ref=scope.scope_ref,
                    rows=rows if count else rows[:size], has_more=not count and len(rows) > size,
                    submitted_sparql_digest=sha256(query.sparql.encode()).hexdigest(),
                )
                if len(result.model_dump_json().encode()) > self._limits.response_bytes:
                    raise C2Error("RESULT_BYTES_LIMIT")
            except C2Error as exc:
                failure = exc
                if exc.code in _CHANGE:
                    self._expire(evidence, slot, status, exc.code, call_id=request.call_id)
                else:
                    self._event(evidence, status, "QUERY_REJECTED", call_id=request.call_id, reason=exc.code)
        if failure:
            raise failure
        return result

    @staticmethod
    def _verify_result_scope(scope, query, rows):
        # A result inconsistent with the pushed constraints is a whole-response integrity error.
        allowed = {scope.request.query.subject} if scope.request.query.subject else set(scope.subjects)
        if query.columns == ("count",):
            count = rows[0]["count"].value.lstrip("0") or "0"
            if len(count) > len(str(len(allowed))) or int(count) > len(allowed):
                raise C2Error("SCOPE_RESULT_MISMATCH")
        elif any(row["subject"].value not in allowed
                 or ("value" in row and row["value"].type == "uri" and row["value"].value not in scope.objects)
                 for row in rows):
            raise C2Error("SCOPE_RESULT_MISMATCH")
