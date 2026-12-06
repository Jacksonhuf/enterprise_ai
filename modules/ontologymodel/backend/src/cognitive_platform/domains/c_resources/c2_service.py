"""C2 control plane and in-process D2 query provider."""

from contextlib import contextmanager
from datetime import UTC, datetime
from hashlib import sha256
from typing import Protocol

from pydantic import TypeAdapter, ValidationError

from cognitive_platform.domains.g_governance.access_control import AccessRequest
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import CallMode, SecurityContext

from .c2_model import (ActivationConfirmation, AuditEvent, AuditReceipt, Binding, C2Error, ConfigRef, OperationId,
                       PublicationGuard, PublicationPreparation, QueryRequest, QueryResult, Ref, Revision,
                       RuntimeKey, RuntimePointer, RuntimeStatus, Scope, digest)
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
                 confirmations, scopes, audit, limits, clock=lambda: datetime.now(UTC)):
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
                return scope
        except Exception:
            pass
        raise C2Error("QUERY_DENIED")

    def _remaining(self, scope):
        return (scope.expires_at - self._clock()).total_seconds()

    def execute_semantic_query(self, evidence, request: QueryRequest):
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
                if not status.binding.scope_proof_ref:
                    raise C2Error("SCOPE_UNENFORCEABLE")
                query = compile_query(config, request.query, scope, self._limits)
                observed = self._fresh(evidence, config)
                remaining = self._remaining(scope)
                if remaining <= 0:
                    raise C2Error("QUERY_DENIED")
                payload = self._ontop.execute(config, observed.connection, status.binding, query, timeout=remaining)
                rows = normalize(payload, query, edge=field is not None and field.target is not None)
                self._fresh(evidence, config)
                # Rejection applies to the whole response. The DB scope is set before execution.
                self._verify_result_scope(scope, query, rows)
                latest_scope = self._scope(evidence, context, request)
                if (self._remaining(scope) <= 0 or latest_scope.scope_ref != scope.scope_ref
                        or latest_scope.subjects != scope.subjects or latest_scope.objects != scope.objects):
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
