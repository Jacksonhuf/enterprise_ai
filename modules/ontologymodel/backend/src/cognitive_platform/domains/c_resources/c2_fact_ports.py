"""Opt-in bridge from reviewed B2 fact plans to existing read and receipt authorities."""

from dataclasses import dataclass
from datetime import time
from typing import Protocol

from cognitive_platform.domains.b_cognition.b2_model import (
    B2Error, B2Reference, MetricFactsSource, MetricSlice, MetricSourceSelection,
)
from cognitive_platform.domains.b_cognition.b2_service import B2Service
from cognitive_platform.shared.security_context import SecurityContext

from .c2_fact_evidence import FactApproval, FactEvidence, FactRead, FactReceipt, FactRequest
from .c2_model import Binding, Limits, Record, result_context_digest


class ReviewedFactPlan(Record):
    """The owner binds an exact C2 plan to its B2 acquisition inputs and independently verified coverage."""

    metric: B2Reference
    selection: MetricSourceSelection
    metric_slice: MetricSlice
    approval: FactApproval


class FactPlanAuthority(Protocol):
    def resolve(self, evidence: object, context: SecurityContext, request: FactRequest) -> ReviewedFactPlan | None:
        """Resolve the effective exact plan and attest its source-owned observation and coverage manifests."""
        ...


class ControlledFactReader(Protocol):
    def read(self, evidence: object, context: SecurityContext, request: FactRequest, approval: FactApproval,
             binding: Binding, *, timeout: float, limits: Limits) -> FactRead:
        """Read actual bounded pages via the approved immutable Ontop binding, with independent read metadata."""
        ...


class DurableFactRecorder(Protocol):
    def record(self, evidence: object, context: SecurityContext, event: FactEvidence) -> FactReceipt:
        """Atomically persist a bundle and all collection receipts, rejecting a conflicting call ID."""
        ...


@dataclass(frozen=True, repr=False)
class FactPortProviders:
    """Only explicit trusted-host capability injection can enable the fact entry point."""

    authority: FactPlanAuthority | None = None
    reader: ControlledFactReader | None = None
    recorder: DurableFactRecorder | None = None

    def bind(self, planner: B2Service | None) -> "_FactPortsAdapter | None":
        if planner is None or self.authority is None or self.reader is None or self.recorder is None:
            return None
        for provider, method in ((self.authority, "resolve"), (self.reader, "read"), (self.recorder, "record")):
            if not callable(getattr(provider, method, None)):
                raise TypeError(f"FactPortProviders requires a callable {method}()")
        return _FactPortsAdapter(planner, self.authority, self.reader, self.recorder)


@dataclass(frozen=True, repr=False)
class _FactPortsAdapter:
    planner: B2Service
    authority: FactPlanAuthority
    reader: ControlledFactReader
    recorder: DurableFactRecorder

    def resolve(self, evidence: object, context: SecurityContext, request: FactRequest) -> FactApproval | None:
        """Recheck the private plan binding against the current B2 professional acquisition."""
        candidate = self.authority.resolve(evidence, context, request)
        if type(candidate) is not ReviewedFactPlan:
            return None
        binding = ReviewedFactPlan.model_validate(candidate)
        approved = binding.approval
        if (binding.selection.mode != "FACTS" or approved.request_digest != request.request_digest
                or approved.context_digest != result_context_digest(context)):
            return None
        try:
            plan = self.planner.plan_metric_acquisition(
                evidence, binding.metric, binding.selection, binding.metric_slice,
            )
        except B2Error:
            return None
        if (type(plan.source) is not MetricFactsSource or plan.selection != binding.selection
                or plan.requested_slice != binding.metric_slice or plan.review_ref != approved.review_ref
                or approved.valid_until > plan.valid_until or not _same_slice(request, plan.requested_slice)):
            return None

        # Compare the same logical resources and exact per-set metadata. C2 then re-observes
        # A5/B1/A6/C1 and checks this approval against the slot and actual deployment.
        signed = {item.name: item for item in plan.source.collections}
        if signed.keys() != {item.name for item in approved.collections}:
            return None
        for item in approved.collections:
            declared = signed[item.name]
            shared = {name for _, name in item.dimension_map}
            if ((item.resource, item.key_fields, item.unit, item.grain, item.time_role)
                    != (declared.resource, declared.keys, declared.unit, declared.grain, declared.time_role)
                    or shared != set(declared.dimensions)):
                return None
        return approved

    def read(self, evidence: object, context: SecurityContext, request: FactRequest, approval: FactApproval,
             binding: Binding, *, timeout: float, limits: Limits) -> FactRead:
        return self.reader.read(evidence, context, request, approval, binding, timeout=timeout, limits=limits)

    def record(self, evidence: object, context: SecurityContext, event: FactEvidence) -> FactReceipt:
        return self.recorder.record(evidence, context, event)


def _same_slice(request: FactRequest, reviewed: MetricSlice) -> bool:
    """Accept lossless day windows and textual arguments pending a typed slice conversion contract."""
    start, end = request.window.start, request.window.end
    return (
        start.time() == end.time() == time.min
        and (start.date(), end.date()) == (reviewed.start, reviewed.end)
        and reviewed.observed_at is not None
        and start <= reviewed.observed_at < end
        and all(type(arg.value) is str and arg.datatype in ("string", "date") for arg in reviewed.arguments)
        and dict(request.dimensions) == {arg.name: arg.value for arg in reviewed.arguments}
    )
