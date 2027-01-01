"""Publication and the bridge between B2 source review and the C2 read boundary."""

from datetime import UTC, datetime

from pydantic import ValidationError

from .domains.a_assets.a123_model import AssetKind, ProfessionalRef
from .domains.a_assets.a6_model import ProfessionalVersion
from .domains.a_assets.workbench import BindingProof, Candidate, IncompleteDefinition
from .domains.b_cognition.b2_model import EffectiveMetric, Key, fingerprint
from .domains.b_cognition.drafts import DraftError
from .domains.b_cognition.metric_drafts import Facts, MetricForm, MetricIssue, Result, stored_metric
from .metric_sources import SOURCE_MESSAGES
from .domains.b_cognition.metric_facts import FactProof, fact_definition, validate_fields
from .metric_fact_ports import collection_plan, config, fact_request, fact_window
from .domains.b_cognition.metric_reviews import RESULT_REVIEW_PREFIX, ResultProof
from .domains.b_cognition.metric_program import WindowProof, validate_layout
from .domains.b_cognition.metric_reviews import definition
from .domains.c_resources.c2_model import (
    ConfigRef, MaterializedResultTarget, ReviewedResultApproval, RuntimeKey, result_context_digest,
)
from .shared.errors import AuthorizationDenied


def current_metric(effective, evidence, reference):
    current = effective.resolve(evidence, ProfessionalRef(AssetKind.B2_METRIC, reference.object_id))
    if (current.key.version != str(reference.revision) or current.digest != reference.digest):
        raise AuthorizationDenied()
    return EffectiveMetric(reference=reference, asset_id=current.asset_id,
                           lifecycle_revision=current.lifecycle_revision, review_revision=current.review_revision,
                           review_ref=current.review_ref)


def mapping_of(form):
    if isinstance(form.source, Facts) and len(form.source.mappings) == 1:
        return form.source.mappings[0]
    if isinstance(form.source, Result) and form.source.mapping:
        return form.source.mapping
    raise DraftError("BINDING_REQUIRED")


def selection_info(source):
    reviewed = source.binding.reviewed
    if isinstance(source.proof, WindowProof):
        return dict(metric=reviewed.reference.model_dump(), execution_version=3,
                    requested_slice=source.proof.requested.model_dump(mode="json"),
                    groups=source.proof.groups, filters=source.proof.filters, batch=source.proof.batch,
                    labels=source.proof.labels,
                    result_period=source.proof.period if source.proof.mode == "RESULT" else None,
                    review_ref=reviewed.review_ref)
    if isinstance(source.proof, FactProof):
        request = fact_request(source, "template").model_dump(mode="json", exclude={"call_id"})
        return dict(selection=reviewed.selection.model_dump(), metric=reviewed.reference.model_dump(),
                    requested_slice=source.proof.requested.model_dump(mode="json"), **request,
                    review_ref=reviewed.review_ref, observation=source.proof.observation,
                    valid_until=min(source.grant.expires, reviewed.valid_until).isoformat())
    return dict(selection=reviewed.selection.model_dump(), metric=reviewed.reference.model_dump(),
                requested_slice=reviewed.source.result_slice.model_dump(mode="json"),
                config=config(source).model_dump(), result_key=source.proof.result_key,
                batch=source.proof.batch, materialized_version=source.proof.materialized_version,
                review_ref=reviewed.review_ref, contribution_ref=reviewed.source.contribution_proof_ref,
                valid_until=min(source.grant.expires, reviewed.valid_until).isoformat())


class ResultPorts:
    """C2 verifies the actual deployment, row, value and receipt at its own checkpoints."""

    def __init__(self, ledger, legacy):
        self.ledger, self.legacy = ledger, legacy

    def resolve(self, evidence, context, request):
        event = self.ledger.pair(evidence, request.metric)
        if not event:
            return self.legacy.resolve(evidence, context, request) if self.legacy else None
        if not isinstance(event.proof, ResultProof):
            raise AuthorizationDenied()
        proof, source = event.proof, event.binding.reviewed
        if (request.config != config(event) or request.binding_id != source.selection.binding_id
                or request.requested_slice != proof.requested):
            raise AuthorizationDenied()
        mapping = MetricForm.model_validate_json(event.form_json).source.mapping
        target = MaterializedResultTarget(resource=source.source.resource, mapping_digest=mapping.mapping_digest,
                                          mapping_release_ref=f"a5.release.{mapping.mapping_id}.{mapping.generation}",
                                          result_key=proof.result_key, batch_ref=proof.batch)
        return ReviewedResultApproval(
            request_digest=request.request_digest, context_digest=result_context_digest(context),
            target=target, review_ref=source.review_ref, contribution_ref=proof.contribution_ref,
            contribution_scopes=frozenset(proof.scopes), value_digest=proof.value_digest,
            valid_from=source.valid_from, valid_until=min(source.valid_until, event.grant.expires))

    def read(self, evidence, context, request, target, binding, *, timeout):
        event = self.ledger.pair(evidence, request.metric)
        port = self.ledger.authority if event else self.legacy
        return port.read(evidence, context, request, target, binding, timeout=timeout)

    def record(self, evidence, context, event):
        if self.legacy and not event.review_ref.startswith(RESULT_REVIEW_PREFIX):
            return self.legacy.record(evidence, context, event)
        return self.ledger.authority.record(evidence, context, event)


class Publication:
    """One instance per publication attempt. The source binds the expected A6 CAS revision."""

    def __init__(self, workbench):
        self.wb = workbench

    def prepare(self, evidence, doc):
        form, self.snapshot = stored_metric(doc.content)
        key = Key(kind="METRIC", object_id=doc.object_id)
        # Recover the receipt of a committed A6 operation even if the source is now offline.
        if self.snapshot or not self.wb.sources:
            mapping_of(form)
            row = self.wb.ledger.bound(evidence, self.wb._b2, key, doc, form)
            if row:
                return self._candidate(row, form, doc)
        resolved, checks, proof = self.wb._prepare(evidence, form, snapshot=self.snapshot)
        if checks["issues"]:
            for issue in checks["issues"]:
                if issue["code"] in SOURCE_MESSAGES:
                    raise MetricIssue(issue["path"], issue["code"])
            raise IncompleteDefinition(tuple(i["path"] for i in checks["issues"]))
        if self.wb.sources and (resolved != form or not self.snapshot or not proof):
            raise MetricIssue("source", "SOURCE_CHANGED")
        if form.execution_version == 3:
            self.wb.require_support(definition(form))
        elif isinstance(form.source, Facts):
            self.wb.require_support(fact_definition(form))
        if doc.base_version and self.wb._b2.get(evidence, key, revision=int(doc.base_version)).digest != doc.base_digest:
            raise DraftError("REVISION_CONFLICT")
        try:
            row = self.wb.ledger.stage(evidence, self.wb._b2, key, doc, form)
        except ValidationError:
            raise DraftError("INVALID_REQUEST") from None
        except (OSError, RuntimeError):
            raise DraftError("UNAVAILABLE") from None
        return self._candidate(row, form, doc)

    def _candidate(self, row, form, doc):
        self.row, self.form, self.doc = row, form, doc
        selector = ProfessionalVersion(ProfessionalRef(AssetKind.B2_METRIC, row.key.object_id), str(row.revision))
        return Candidate(selector, row.digest, True, (fingerprint(form), mapping_of(form).mapping_digest))

    def binding(self, evidence, candidate):
        try:
            return self._binding(evidence, candidate)
        except ValueError:
            raise DraftError("BINDING_REQUIRED") from None
        except (OSError, RuntimeError):
            raise DraftError("UNAVAILABLE") from None

    def _binding(self, evidence, candidate):
        wb, form = self.wb, self.form
        asset = wb._assets.find_by_professional_ref(evidence, candidate.key.ref)
        if not asset or self.doc.asset_id and self.doc.asset_id != asset:
            raise DraftError("REVISION_CONFLICT")
        mapping = mapping_of(form)
        model = form.subject
        model_id = wb._assets.find_by_professional_ref(evidence, ProfessionalRef(
            AssetKind.B1_MODEL, model.model, model.domain))
        if not model_id:
            raise DraftError("BINDING_REQUIRED")
        key = RuntimeKey(asset_id=model_id, mapping_id=mapping.mapping_id)
        active = wb._mappings.runtime(evidence, key)["current"]
        if (not active or active["status"] != "ACTIVE" or active["mapping_revision"] != mapping.revision
                or active["mapping_digest"] != mapping.mapping_digest
                or active["approval_ref"] != f"a5.release.{mapping.mapping_id}.{mapping.generation}"):
            raise DraftError("BINDING_REQUIRED")
        config_ref = ConfigRef.model_validate(active["config"])
        if config_ref.key != key or self.snapshot and not wb.sources:
            raise DraftError("BINDING_REQUIRED")
        if wb.sources:
            proof, checks = wb.sources.prove(evidence, form, config_ref, workbench=wb)
            if self.snapshot != fingerprint(proof):
                raise MetricIssue("source", "SOURCE_CHANGED")
        else:
            proof = wb.ledger.authority.prove(evidence, form, config_ref)
        required = FactProof if isinstance(form.source, Facts) else ResultProof
        if form.execution_version == 3:
            required = WindowProof
        if (type(proof) is not required or proof.valid_until <= datetime.now(UTC)
                or (proof.config_asset, proof.config_revision, proof.config_digest) != (
                    model_id, active["config"]["revision"], active["config"]["digest"])
                or wb.ledger.authority.current(evidence, proof) is not True):
            raise DraftError("BINDING_REQUIRED")
        if isinstance(proof, WindowProof):
            wb.require_support(self.row.definition)
            if proof.mode != form.source.mode:
                raise DraftError("BINDING_REQUIRED")
            if not wb.sources:
                checks = wb.check(evidence, form)
            validate_layout(form, proof, checks, wb._mapping(evidence, form, mapping, window=proof))
        elif isinstance(proof, FactProof):
            wb.require_support(self.row.definition)
            validate_fields(form, wb.check(evidence, form), proof)
            wb._mapping(evidence, form, mapping, collections=proof.collections)
            window = fact_window(proof.requested)
            if proof.requested.observed_at is None or not window.start <= proof.requested.observed_at < window.end:
                raise DraftError("BINDING_REQUIRED")
            for part in proof.collections:
                collection_plan(part)
        event = wb.ledger.bind(evidence, self.row, form, proof, asset, self.doc.base_revision + 1)
        if (wb._mappings.runtime(evidence, key)["current"] != active
                or wb._prepare(evidence, form, snapshot=self.snapshot)[1]["issues"]):
            raise DraftError("REVISION_CONFLICT")
        return BindingProof(candidate, active["config"]["digest"], candidate.dependencies,
                            min(event.binding.reviewed.valid_until, event.grant.expires))
