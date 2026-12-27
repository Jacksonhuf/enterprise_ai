"""ABC J08. Keep A5 releases, C2 runtime pointers and B2 reviewed acquisitions separate."""

from collections.abc import Callable
from dataclasses import dataclass
from itertools import batched
from typing import Annotated, Literal

from pydantic import Field

from .a5_publish_enable import PublishRequest
from .domains.a_assets.a5_model import A5Error, Candidate, Digest, Record, Token, candidate_digest
from .domains.b_cognition.b2_model import B2Reference, MetricResultSource, MetricSlice, MetricSourceSelection
from .domains.c_resources.c1_model import C1Error
from .domains.c_resources.c2_model import C2Error, OperationId, Ref, Revision, RuntimeKey
from .domains.g_governance.access_control import AccessRequest
from .shared.errors import AuthorizationDenied


@dataclass(frozen=True, repr=False)
class MappingDependencies:
    catalog_ids: Callable
    intents: object
    provisioner: object


@dataclass(frozen=True)
class CandidateLoader:
    c2: object
    provisioner: object

    def load(self, evidence, ref):
        self.provisioner.load(evidence, self.c2.export_candidate(evidence, ref))


class Search(Record):
    kind: Literal["RELATIONAL", "PROPERTY_GRAPH"] = "RELATIONAL"
    query: str = Field(default="", max_length=160)
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=20, ge=1, le=100)


Selections = Annotated[dict[Token, Digest], Field(min_length=1, max_length=32)]


class Form(Record):
    mapping_id: Token
    candidate: Candidate
    selections: Selections
    expected_revision: Revision | None = None


class Lookup(Record):
    mapping_id: Token
    revision: Revision | None = None


class Version(Record):
    key: RuntimeKey
    revision: Revision
    mapping_digest: Digest
    selections: Selections


class Execute(Record):
    intent: PublishRequest
    consent: Ref
    selections: Selections


class Operation(Record):
    operation_id: OperationId


class Revoke(Record):
    kind: Literal["RELATIONAL", "PROPERTY_GRAPH"] = "RELATIONAL"
    mapping_id: Token
    expected_generation: Revision


class BindingCheck(Record):
    metric: B2Reference
    selection: MetricSourceSelection
    requested_slice: MetricSlice


def summary(snapshot):
    return dict(mapping_id=snapshot.mapping_id, revision=snapshot.revision, name=snapshot.candidate.name,
                mapping_digest=candidate_digest(snapshot.candidate), structure_digest=snapshot.structure_digest)


def _formal(release):
    return release.model_dump(mode="json") if release else None


def _runtime(status):
    if status is None:
        return None
    return dict(config=status.ref.model_dump(mode="json"), status=status.status, reason=status.reason,
                mapping_revision=status.dependencies.mapping_revision,
                mapping_digest=status.dependencies.mapping_digest, approval_ref=status.dependencies.mapping_approval_ref)


def _receipt(record):
    return dict(operation_id=record.operation_id, finished=record.finished, status=record.status,
                published=record.published, failure_code=record.failure_code, read_error=record.read_error,
                formal=_formal(record.formal), candidate=_runtime(record.candidate),
                pointer=record.pointer.model_dump(mode="json") if record.pointer else None)


class MappingWorkbench:
    def __init__(self, deps, resources, a5, c2, publication, planner, access, *, graph=None):
        self._graph = graph
        self.actor, self.audit = resources.actor, resources.audit
        self._ids, self._access = deps.catalog_ids, access
        self._a5, self._c2, self._publication, self._planner = a5, c2, publication, planner

    def catalog(self, evidence, data, **_):
        tenant, _ = self.actor(evidence)
        self._access.authorize(evidence, AccessRequest("a5.catalog", "a5.mapping", frozenset({"tenant/" + tenant})))
        ids = self._ids(evidence)
        if type(ids) not in (tuple, list, frozenset):
            raise AuthorizationDenied()
        rows = []
        for batch in batched(sorted(set(ids)), 32):
            for row in self._a5.list(evidence, batch, kind=data.kind):
                if data.query.casefold() in (row.mapping_id + " " + row.candidate.name).casefold():
                    rows.append(summary(row))
        return dict(total=len(rows), items=rows[data.offset:data.offset + data.limit])

    def check(self, evidence, data, **_):
        if data.candidate.kind == "PROPERTY_GRAPH" and not data.candidate.graph:
            raise A5Error("INVALID_GRAPH_MAPPING")
        diagnostics = self._a5.validate(evidence, data.mapping_id, data.candidate, selections=data.selections)
        return dict(valid=not diagnostics, mapping_digest=candidate_digest(data.candidate),
                    issues=[d.model_dump() for d in diagnostics])

    def save(self, evidence, data, *, rid, **_):
        if data.candidate.kind == "PROPERTY_GRAPH" and not data.candidate.graph:
            raise A5Error("INVALID_GRAPH_MAPPING")
        if data.expected_revision is None:
            row = self._a5.create(evidence, data.mapping_id, data.candidate, selections=data.selections)
        else:
            row = self._a5.revise(evidence, data.mapping_id, data.candidate, expected_revision=data.expected_revision,
                                  selections=data.selections)
        return dict(request_id=rid, **summary(row))

    def read(self, evidence, data, **_):
        row = self._a5.get(evidence, data.mapping_id, revision=data.revision, check_structure=True)
        return dict(**summary(row), candidate=row.candidate.model_dump(mode="json"),
                    formal=_formal(self._a5.get_formal_revision(evidence, data.mapping_id)))

    def _verify(self, evidence, data, selections):
        return self._a5.verify_version(evidence, data.key.mapping_id, revision=data.revision,
                                       mapping_digest=data.mapping_digest, asset_id=data.key.asset_id,
                                       selections=selections)

    def verify(self, evidence, data, **_):
        row = self._verify(evidence, data, data.selections)
        formal = self._a5.get_formal_revision(evidence, data.key.mapping_id)
        return dict(**summary(row), formal=_formal(formal), expected_generation=formal.generation if formal else 0)

    def runtime(self, evidence, data, **_):
        pointer = self._c2.get_runtime_pointer(evidence, data)
        status = self._c2.get_runtime_status(evidence, data, ref=pointer.current) if pointer.current else None
        if self._c2.get_runtime_pointer(evidence, data) != pointer:
            raise C2Error("ACTIVATION_CONFLICT")
        return dict(before=pointer.model_dump(mode="json"), current=_runtime(status))

    def execute(self, evidence, data, *, rid, **_):
        record = self._publication.execute(evidence, data.consent, expected=data.intent,
                                           preflight=lambda intent: self._verify(evidence, intent, data.selections))
        return dict(request_id=rid, **_receipt(record))

    def operation(self, evidence, data, **_):
        return _receipt(self._publication.get_status(evidence, data.operation_id))

    def revoke(self, evidence, data, *, rid, **_):
        return dict(request_id=rid, formal=_formal(self._a5.revoke(
            evidence, data.mapping_id, expected_generation=data.expected_generation, expected_kind=data.kind)))

    def graph(self, evidence, data, *, structure=False, **_):
        if self._graph is None:
            raise C1Error("GRAPH_UNAVAILABLE")
        return self._graph.preview(evidence, data.key(), data.start, data.predicate, data.direction, data.depth,
                                   structure=structure)

    def query(self, evidence, data, **_):
        result = self._c2.execute_semantic_query(evidence, data)
        return dict(call_id=result.call_id, config=result.config.ref.model_dump(mode="json"),
                    mapping_revision=result.config.dependencies.mapping_revision, has_more=result.has_more,
                    rows=[{name: value.model_dump(mode="json") for name, value in row.items()} for row in result.rows])

    def binding(self, evidence, data, **_):
        if self._planner is None:
            raise C2Error("RESULT_UNAVAILABLE")
        plan = self._planner.plan_metric_acquisition(evidence, data.metric, data.selection, data.requested_slice)
        refs = ([plan.source.resource] if isinstance(plan.source, MetricResultSource)
                else [item.resource for item in plan.source.collections])
        for ref in refs:
            formal = self._a5.get_effective_revision(evidence, ref.mapping_id)
            if formal.revision != ref.mapping_revision:
                raise A5Error("WRITE_CONFLICT")
            row = self._a5.get(evidence, ref.mapping_id, revision=formal.revision, check_structure=True)
            if row.candidate.kind != "RELATIONAL" or not any(
                (r.source_id, r.source_revision, r.resource_id, r.revision)
                == (ref.source_id, ref.source_revision, ref.resource_id, ref.resource_revision)
                for r in row.candidate.resources
            ):
                raise A5Error("INVALID_C1_RESOURCE")
        return dict(selection=plan.selection.model_dump(), source=plan.source.model_dump(mode="json"),
                    requested_slice=plan.requested_slice.model_dump(mode="json"), valid_until=plan.valid_until.isoformat())

    def facts(self, evidence, data, **_):
        return self._c2.execute_verified_facts(evidence, data).model_dump(mode="json")

    def result(self, evidence, data, **_):
        return self._c2.execute_reviewed_result(evidence, data).model_dump(mode="json")
