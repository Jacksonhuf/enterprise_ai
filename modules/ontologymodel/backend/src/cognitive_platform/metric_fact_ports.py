"""Project the exact signed B2 manifests into C2. The source reader and recorder remain independent."""

from datetime import UTC, datetime, time

from .domains.b_cognition.b2_model import B2Reference, Key
from .domains.b_cognition.metric_drafts import MetricForm
from .domains.b_cognition.metric_facts import FactProof
from .domains.c_resources.c2_fact_evidence import FactApproval, FactObservation, FactRequest, FactSetPlan, FactWindow
from .domains.c_resources.c2_fact_ports import ReviewedFactPlan
from .domains.c_resources.c2_model import ConfigRef, RuntimeKey, result_context_digest
from .shared.errors import AuthorizationDenied


def config(event):
    proof = event.proof
    return ConfigRef(key=RuntimeKey(asset_id=proof.config_asset, mapping_id=event.binding.generations[0][0]),
                     revision=proof.config_revision, digest=proof.config_digest)


def fact_window(requested):
    return FactWindow(start=datetime.combine(requested.start, time.min, UTC),
                      end=datetime.combine(requested.end, time.min, UTC))


def fact_request(event, call_id):
    reviewed = event.binding.reviewed
    requested = event.proof.requested
    return FactRequest(config=config(event), call_id=call_id, plan_ref=reviewed.selection.binding_id,
                       plan_revision=reviewed.reference.revision,
                       window=fact_window(requested),
                       dimensions=tuple((a.name, a.value) for a in requested.arguments))


def collection_plan(part):
    item = part.declaration
    return FactSetPlan(name=item.name, resource=item.resource, key_fields=item.keys, time_role=item.time_role,
                       grain=item.grain, unit=item.unit, dimension_map=tuple((n, n) for n in item.dimensions),
                       scopes=frozenset(part.scopes), scope_ref=part.coverage, coverage_ref=part.coverage,
                       expected_count=part.count, expected_keys_digest=part.keys_digest,
                       expected_content_digest=part.content_digest)


class FactPlans:
    def __init__(self, b2, ledger, previous):
        self.b2, self.ledger, self.previous = b2, ledger, previous

    def resolve(self, evidence, context, request):
        if not request.plan_ref.startswith("b2.facts."):
            return self.previous.resolve(evidence, context, request) if self.previous else None
        key = Key(kind="METRIC", object_id=request.plan_ref.removeprefix("b2.facts."))
        row = self.b2.get(evidence, key, revision=request.plan_revision)
        ref = B2Reference(kind="METRIC", object_id=key.object_id, revision=row.revision, digest=row.digest)
        event = self.ledger.pair(evidence, ref)
        if not event or not isinstance(event.proof, FactProof) or request != fact_request(event, request.call_id):
            raise AuthorizationDenied()
        proof, reviewed = event.proof, event.binding.reviewed
        mapping, = MetricForm.model_validate_json(event.form_json).source.mappings
        resource = proof.collections[0].declaration.resource
        observation = FactObservation(source_id=resource.source_id, source_revision=resource.source_revision,
                                      observation_ref=proof.observation, snapshot_ref=proof.snapshot,
                                      proof_ref=reviewed.review_ref, window=request.window, captured_at=proof.captured_at)
        approval = FactApproval(
            request_digest=request.request_digest, context_digest=result_context_digest(context),
            review_ref=reviewed.review_ref, mapping_release_ref=f"a5.release.{mapping.mapping_id}.{mapping.generation}",
            mapping_digest=mapping.mapping_digest, observation=observation,
            collections=tuple(collection_plan(p) for p in proof.collections),
            factor=(row.definition.calculation.operands[1]
                    if row.definition.calculation.operation == "CONVERT_NET" else None),
            valid_from=reviewed.valid_from, valid_until=min(reviewed.valid_until, event.grant.expires))
        return ReviewedFactPlan(metric=ref, selection=reviewed.selection, metric_slice=proof.requested, approval=approval)
