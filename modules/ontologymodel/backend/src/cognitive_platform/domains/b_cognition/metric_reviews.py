"""B2 append-only approvals. A pending source is never a runtime authorization."""

from datetime import UTC, datetime
from hashlib import sha256
import json
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field

from cognitive_platform.domains.g_governance.access_control import AccessControl, AccessRequest
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import CallMode

from .b2_model import (B2Error, B2Reference, Digest, EffectiveMetric, Input, Metric, MetricCoverage,
                       MetricResourceRef, MetricResultSource, MetricSlice, MetricSlicePolicy, MetricSourceBinding,
                       MetricSourceSelection, Record, ReviewedMetricSource, Revision, Snapshot, Token, fingerprint)
from .b2_reviews import ReviewGrant
from .b2_service import MetricSourceReader
from .metric_drafts import Facts, MetricForm
from . import metric_program
from .metric_facts import FactProof, fact_binding, fact_definition
from .b2_validation import validate_metric_slice, validate_metric_source


RESULT_REVIEW_PREFIX = "b2.result."


def checksum(text):
    return sha256(text.encode()).hexdigest()


def canonical(form):
    return json.dumps(form.model_dump(exclude_none=True), ensure_ascii=False, sort_keys=True, separators=(",", ":"))


class ResultProof(Record):
    """Owner-confirmed equivalence, materialization and complete contribution set."""
    form_digest: Digest
    materialized_version: Token
    result_key: Token
    batch: Token
    requested: MetricSlice
    config_asset: Token
    config_revision: Revision
    config_digest: Digest
    contribution_ref: Token
    scopes: Annotated[tuple[str, ...], Field(min_length=1, max_length=4096)]
    value_digest: Digest
    valid_until: AwareDatetime


class ApprovalBody(Record):
    purpose: Literal["DEFINITION", "RESULT", "FACTS"]
    draft_key: Digest
    draft_revision: Revision
    form_json: str
    binding: MetricSourceBinding | None = None
    proof: ResultProof | FactProof | metric_program.WindowProof | None = None


class Approval(ApprovalBody):
    grant: ReviewGrant
    decided: AwareDatetime

    def scope(self):
        return fingerprint(ApprovalBody(**{k: getattr(self, k) for k in ApprovalBody.model_fields}))


def definition(form):
    if form.execution_version == 3:
        return metric_program.definition(form)
    source = form.source
    if isinstance(source, Facts):
        return fact_definition(form)
    grain = "、".join(source.grain)
    summary = f"{form.name}（{form.unit}），按{grain}直接读取 {source.measure}"
    fixed = "，".join(f"{k}={v}" for k, v in sorted(source.fixed.items()))
    return Metric(name=form.name, domain=form.domain, unit=form.unit, definition=form.definition.strip() or summary,
                  population=f"{form.subject.iri} · {grain}", references=(form.subject,),
                  time_basis=source.time_role or "不限定默认日期", dimensions=tuple(source.dimensions),
                  conditions=fixed or "按获批结果切片", formula=f"{summary}，合并政策 {source.merge}")


def make_binding(form, proof, metric, start, deadline):
    source = form.source
    if form.execution_version == 3:
        if not isinstance(proof, metric_program.WindowProof) or proof.form_digest != checksum(canonical(form)):
            raise B2Error("BINDING_REQUIRED")
        mapping = source.mappings[0] if isinstance(source, Facts) else source.mapping
        return metric_program.bind(form, proof, metric, mapping, start, deadline)
    if isinstance(source, Facts):
        if not isinstance(proof, FactProof) or proof.form_digest != checksum(canonical(form)):
            raise B2Error("BINDING_REQUIRED")
        return fact_binding(form, proof, metric, start, deadline)
    mapping = source.mapping
    requested = proof.requested
    if (proof.form_digest != checksum(canonical(form)) or proof.batch != source.batch
            or requested.unit != form.unit or source.time_role and requested.date_role != source.time_role
            or len(set(proof.scopes)) != len(proof.scopes) or any(not scope.strip() for scope in proof.scopes)
            or tuple(sorted(requested.arguments, key=lambda a: a.name)) != requested.arguments):
        raise B2Error("BINDING_REQUIRED")
    resource = MetricResourceRef(**source.resource.model_dump(exclude={"digest"}),
                                 mapping_id=mapping.mapping_id, mapping_revision=mapping.revision)
    policy = MetricSlicePolicy(**requested.model_dump(exclude={"arguments", "observed_at"}),
                              inputs=tuple(Input(name=a.name, datatype=a.datatype) for a in requested.arguments))
    result = MetricResultSource(resource=resource, result_slice=requested, contribution_proof_ref=proof.contribution_ref)
    identifier = checksum(f"{metric.asset_id}/{metric.lifecycle_revision}/{fingerprint(proof)}")
    selection = MetricSourceSelection(mode="RESULT", binding_id=identifier)
    validate_metric_slice(definition(form), requested, policy)
    validate_metric_source(requested, selection, result)
    reviewed = ReviewedMetricSource(reference=metric.reference, selection=selection, source=result, policy=policy,
                                    review_ref=RESULT_REVIEW_PREFIX + identifier[:54], valid_from=start,
                                    valid_until=min(deadline, proof.valid_until))
    return MetricSourceBinding(metric=metric, reviewed=reviewed, generations=((mapping.mapping_id, mapping.generation),))


class DefinitionReviews:
    def __init__(self, repository, authority, identities, policy, approval, previous, scope_limit):
        self.scope_limit = scope_limit
        self.repository, self.authority, self.identity = repository, authority, identities
        self.access = AccessControl(identities, policy)
        self.approval, self.previous = approval, previous

    def verify(self, evidence, row, event):
        if not event:
            raise B2Error("APPROVAL_REQUIRED")
        grant = event.grant
        if (grant.reference.key() != row.key or grant.reference.digest != row.digest
                or grant.reference.revision != row.revision or grant.scope != event.scope()
                or not grant.issued <= event.decided < grant.deadline <= grant.expires
                or not event.decided <= datetime.now(UTC) < grant.expires
                or self.authority.authorized(evidence, event) is not True):
            raise B2Error("APPROVAL_REQUIRED")

    def issue(self, evidence, row, body):
        root = row.key.scope()
        action = "b2.review" if body.purpose == "DEFINITION" else "b2.source.review"
        scope = frozenset((root, f"{root}/version/{row.revision}", f"b2/domain/{row.definition.domain}"))
        self.access.authorize(evidence, AccessRequest(action, "b2.definition", scope))
        ref = B2Reference(kind=row.key.kind, object_id=row.key.object_id, revision=row.revision, digest=row.digest)
        grant = self.authority.grant_for(evidence, ref, body.purpose, fingerprint(body))
        context = self.identity.authenticate(evidence)
        if (type(grant) is not ReviewGrant or not context or context.mode != CallMode.DELEGATED
                or grant.reviewer != checksum(context.user.subject) or grant.client != checksum(context.client.subject)
                or grant.client_kind != context.client.kind.value):
            raise AuthorizationDenied()
        event = Approval(**dict(body), grant=grant, decided=datetime.now(UTC))
        self.verify(evidence, row, event)
        return event


class MetricReviews(DefinitionReviews):
    @staticmethod
    def event(store, row, purpose):
        record = store.metric_event(row.key, row.revision, purpose)
        if record is None:
            return None
        try:
            event = Approval.model_validate_json(record["event_json"])
            if (record["event_digest"] != fingerprint(event) or record["version_digest"] != row.digest
                    or event.purpose != purpose or record["draft_key"] != event.draft_key
                    or record["draft_revision"] != event.draft_revision or event.grant.scope != event.scope()):
                raise ValueError
            if purpose in ("RESULT", "FACTS"):
                if isinstance(event.proof, metric_program.WindowProof):
                    if event.proof.mode != purpose or row.definition.program is None:
                        raise ValueError
                elif isinstance(event.proof, FactProof) != (purpose == "FACTS"):
                    raise ValueError
                if not event.binding or not event.proof or event.binding.reviewed.reference != event.grant.reference:
                    raise ValueError
            elif event.binding or event.proof:
                raise ValueError
            return event
        except (ValueError, TypeError):
            raise B2Error("STORAGE_ERROR") from None

    def bound(self, evidence, service, key, doc, form):
        # Recover a durable candidate even if live dependencies changed after A6 committed.
        draft = checksum(doc.tenant + "/" + doc.id)
        with self.repository.transaction(readonly=True) as store:
            revision = store.bound_revision(key, draft, doc.revision)
            if not revision:
                return None
            row = service.get(evidence, key, revision=revision)
            event = self.event(store, row, form.source.mode)
        if (not event or event.draft_key != draft or event.draft_revision != doc.revision
                or event.form_json != canonical(form) or event.binding.metric.lifecycle_revision != doc.base_revision + 1):
            raise B2Error("WRITE_CONFLICT")
        return row

    def stage(self, evidence, service, key, doc, form):
        draft = checksum(doc.tenant + "/" + doc.id)
        body = ApprovalBody(purpose="DEFINITION", draft_key=draft, draft_revision=doc.revision,
                            form_json=canonical(form))
        metric = definition(form)
        with self.repository.transaction(readonly=True) as store:
            current = store.get(key)
            previous = self.event(store, current, "DEFINITION") if current else None
        if previous and previous.draft_key == draft and previous.draft_revision == doc.revision:
            if previous.form_json != body.form_json:
                raise B2Error("WRITE_CONFLICT")
            self.verify(evidence, current, previous)
            event = previous
        else:
            row = Snapshot(key, current.revision + 1 if current else 1, fingerprint(metric), metric)
            event = self.issue(evidence, row, body)
        return service.stage_metric(evidence, key, metric, int(doc.base_version or 0), self, event)

    def bind(self, evidence, row, form, proof, asset_id, next_revision):
        with self.repository.transaction() as store:
            if store.get(row.key, lock=True) != row:
                raise B2Error("WRITE_CONFLICT")
            professional = self.event(store, row, "DEFINITION")
            self.verify(evidence, row, professional)
            prior = self.event(store, row, form.source.mode)
            metric = EffectiveMetric(reference=professional.grant.reference, asset_id=asset_id,
                                     lifecycle_revision=next_revision, review_revision=1,
                                     review_ref=fingerprint(professional))
            # The reviewer must be able to approve exactly the same V3 candidate on retry.
            # Use the persisted definition timestamp. Source approval and A6 activation
            # are still independently required before any execution.
            start = prior.binding.reviewed.valid_from if prior else (
                professional.decided if isinstance(proof, metric_program.WindowProof) else datetime.now(UTC))
            binding = make_binding(form, proof, metric, start, professional.grant.expires)
            if professional.form_json != canonical(form) or binding.reviewed.valid_until <= datetime.now(UTC):
                raise B2Error("BINDING_REQUIRED")
            self.authorize_read(evidence, binding, proof)
            if prior:
                self.verify(evidence, row, prior)
                if prior.binding != binding or prior.proof != proof:
                    raise B2Error("BINDING_REQUIRED")
                return prior
            body = ApprovalBody(purpose=form.source.mode, draft_key=professional.draft_key,
                                draft_revision=professional.draft_revision, form_json=professional.form_json,
                                proof=proof, binding=binding)
            event = self.issue(evidence, row, body)
            store.append_metric_event(event)
            return event

    def authorize_read(self, evidence, binding, proof):
        source = binding.reviewed
        if isinstance(proof, metric_program.WindowProof):
            self.authorize_source(evidence, source)
            action = "c2.fact" if proof.mode == "FACTS" else "c2.result"
            plan = (f"c2/plan/{source.selection.binding_id}/version/{source.reference.revision}"
                    if proof.mode == "FACTS" else f"{source.reference.key().scope()}/version/{source.reference.revision}")
            for part in proof.collections:
                if len(part.scopes) > self.scope_limit:
                    raise B2Error("BINDING_REQUIRED")
                self.access.authorize(evidence, AccessRequest(action + ".read", action, frozenset((*part.scopes, plan))))
            self.access.authorize(evidence, AccessRequest("c2.query", "c2.runtime", frozenset((
                "a1/asset/" + proof.config_asset, "a5/mapping/" + binding.generations[0][0]))))
            return
        if isinstance(proof, FactProof):
            self.authorize_source(evidence, source)
            plan = f"c2/plan/{source.selection.binding_id}/version/{source.reference.revision}"
            for item in proof.collections:
                if len(item.scopes) > self.scope_limit:
                    raise B2Error("BINDING_REQUIRED")
                self.access.authorize(evidence, AccessRequest(
                    "c2.fact.read", "c2.fact", frozenset((*item.scopes, plan))))
            self.access.authorize(evidence, AccessRequest("c2.query", "c2.runtime", frozenset((
                "a1/asset/" + proof.config_asset, "a5/mapping/" + binding.generations[0][0]))))
            return
        if len(proof.scopes) > self.scope_limit:
            raise B2Error("BINDING_REQUIRED")
        self.authorize_source(evidence, source)
        ref = source.reference
        scope = frozenset((*proof.scopes, f"{ref.key().scope()}/version/{ref.revision}"))
        self.access.authorize(evidence, AccessRequest("c2.result.read", "c2.result", scope))
        self.access.authorize(evidence, AccessRequest("c2.query", "c2.runtime", frozenset((
            "a1/asset/" + proof.config_asset, "a5/mapping/" + source.source.resource.mapping_id))))

    def authorize_source(self, evidence, source):
        ref = source.reference
        root = f"{ref.key().scope()}/version/{ref.revision}"
        self.access.authorize(evidence, AccessRequest("b2.source.read", "b2.definition", frozenset((
            root, f"{root}/{ref.digest}/{source.selection.mode}/{source.selection.binding_id}"))))

    def pair(self, evidence, ref):
        if ref.kind != "METRIC":
            return None
        with self.repository.transaction(readonly=True) as store:
            row = store.get(ref.key(), ref.revision)
            if not row or row.digest != ref.digest:
                raise AuthorizationDenied()
            professional = self.event(store, row, "DEFINITION")
            if not professional:
                return None
            form = MetricForm.model_validate_json(professional.form_json)
            source = self.event(store, row, form.source.mode)
        self.verify(evidence, row, professional)
        if not source:
            raise B2Error("BINDING_REQUIRED")
        self.verify(evidence, row, source)
        if (source.form_json != professional.form_json or source.draft_key != professional.draft_key
                or source.draft_revision != professional.draft_revision or source.binding.metric.reference != ref
                or source.binding.metric.review_ref != fingerprint(professional)
                or source.binding.reviewed.valid_until <= datetime.now(UTC)):
            raise B2Error("BINDING_REQUIRED")
        return source

    def read_approval(self, evidence, reference):
        source = self.pair(evidence, reference)
        if source:
            return self.approval(reference, 1, source.binding.metric.review_ref)
        return self.previous.read_approval(evidence, reference) if self.previous else None


class PublishedSources(MetricSourceReader):
    """Gate precommitted review records by the actual A6 revision on every acquisition."""
    def __init__(self, ledger, identities, policy, previous):
        self.ledger, self.previous, self.policy = ledger, previous, policy
        super().__init__(identities=identities, policy=policy, store=self.stored, effective=self.current,
                         coverage=self.cover)
        self.resolve_current = None

    def stored(self, evidence, reference):
        event = self.ledger.pair(evidence, reference)
        return event.binding if event else None

    def current(self, evidence, reference):
        return self.resolve_current(evidence, reference)

    def __call__(self, evidence, reference, selection, requested):
        self._authorize(evidence, reference, selection)
        source = self.ledger.pair(evidence, reference)
        if source is None:
            return self.previous(evidence, reference, selection, requested) if self.previous else None
        # Bind review lookup to this one exact reference, never to a mutable process-wide slot.
        def approved(token, review_ref):
            record = self.ledger.pair(token, reference)
            if record and record.binding.reviewed.review_ref == review_ref:
                return fingerprint(record.binding)

        reader = MetricSourceReader(identities=self.identities, policy=self.policy, store=self.stored,
                                    effective=self.current, approved_digest=approved, coverage=self.cover)
        return reader(evidence, reference, selection, requested)

    def cover(self, evidence, context, binding, requested):
        event = self.ledger.pair(evidence, binding.metric.reference)
        proof = event.proof
        source = binding.reviewed.source
        if requested != proof.requested or self.ledger.authority.current(evidence, proof) is not True:
            raise AuthorizationDenied()
        self.ledger.authorize_read(evidence, binding, proof)
        if event.purpose == "FACTS":
            releases = tuple(dict.fromkeys((item.resource, binding.generations[0][1]) for item in source.collections))
            return MetricCoverage(binding_digest=fingerprint(binding), requested=requested, releases=releases,
                                  user=context.user.subject, client=context.client.subject,
                                  client_kind=context.client.kind.value, observation=proof.observation,
                                  collections=tuple((p.declaration.name if isinstance(proof, FactProof) else p.name,
                                                     p.coverage) for p in proof.collections),
                                  valid_until=min(binding.reviewed.valid_until, event.grant.expires))
        return MetricCoverage(binding_digest=fingerprint(binding), requested=requested,
                              releases=((source.resource, binding.generations[0][1]),),
                              user=context.user.subject, client=context.client.subject, client_kind=context.client.kind.value,
                              valid_until=min(binding.reviewed.valid_until, event.grant.expires),
                              contributions=source.contribution_proof_ref)
