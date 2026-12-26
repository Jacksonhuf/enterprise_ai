"""Require B2's current approved measure as well as C2's exact materialization evidence."""

from dataclasses import dataclass

from cognitive_platform.domains.b_cognition.b2_model import B2Error, MetricResultSource, MetricSourceSelection
from cognitive_platform.domains.b_cognition.b2_service import B2Service

from .c2_model import ReviewedResultApproval, ReviewedResultPorts


@dataclass(frozen=True)
class ReviewedMeasure:
    planner: B2Service
    ports: ReviewedResultPorts

    def resolve(self, evidence, context, request):
        selection = MetricSourceSelection(mode="RESULT", binding_id=request.binding_id)
        try:
            plan = self.planner.plan_metric_acquisition(evidence, request.metric, selection, request.requested_slice)
        except B2Error:
            return None
        if (not isinstance(plan.source, MetricResultSource) or plan.selection != selection
                or plan.requested_slice != request.requested_slice or not plan.source.contribution_proof_ref):
            return None
        approved = self.ports.resolve(evidence, context, request)
        if (type(approved) is not ReviewedResultApproval or approved.target.resource != plan.source.resource
                or approved.review_ref != plan.review_ref or approved.valid_until > plan.valid_until
                or approved.contribution_ref != plan.source.contribution_proof_ref):
            return None
        return approved

    def read(self, evidence, context, request, target, binding, *, timeout):
        return self.ports.read(evidence, context, request, target, binding, timeout=timeout)

    def record(self, evidence, context, event):
        return self.ports.record(evidence, context, event)
