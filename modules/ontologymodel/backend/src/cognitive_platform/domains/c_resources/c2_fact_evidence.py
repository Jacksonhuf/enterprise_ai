"""Internal contracts and verification for bounded, complete fact collections."""

from datetime import date, datetime
from typing import Annotated, Protocol

from pydantic import AwareDatetime, Field

from cognitive_platform.domains.b_cognition.b2_model import MetricResourceRef, Name
from cognitive_platform.shared.security_context import SecurityContext

from .c2_model import Binding, C2Error, ConfigRef, Digest, Limits, MaterializedValue, Record, Ref, Revision, Token, digest


# Named components preserve the declared order and support composite keys.
Components = Annotated[tuple[tuple[Token, Ref], ...], Field(max_length=16)]
RowCount = Annotated[int, Field(ge=0)]


class FactWindow(Record):
    """Half-open effective time window, distinct from the time the source was captured."""

    start: AwareDatetime
    end: AwareDatetime


class FactRequest(Record):
    """Select an exact reviewed plan, using only logical configuration and slice references."""

    config: ConfigRef
    call_id: Ref
    plan_ref: Ref
    plan_revision: Revision
    window: FactWindow
    dimensions: Components = Field(repr=False)

    @property
    def request_digest(self):
        return digest({**self.model_dump(mode="json", exclude={"dimensions"}), "dimensions": sorted(self.dimensions)})


class FactObservation(Record):
    """Owner-verified common snapshot and its provenance, independent of C2's config lock."""

    source_id: Token
    source_revision: Revision
    observation_ref: Ref
    snapshot_ref: Ref
    proof_ref: Ref
    window: FactWindow
    captured_at: AwareDatetime


class FactSetPlan(Record):
    """Each resource has its own keys and local-to-common dimension mapping."""

    name: Token
    resource: MetricResourceRef
    key_fields: Annotated[tuple[Token, ...], Field(min_length=1, max_length=8)]
    dimension_map: Annotated[tuple[tuple[Token, Token], ...], Field(max_length=16)]
    unit: Name
    grain: Token
    time_role: Token
    scope_ref: Ref
    scopes: Annotated[frozenset[Ref], Field(min_length=1)] = Field(repr=False)
    coverage_ref: Ref
    expected_count: RowCount
    expected_keys_digest: Digest
    expected_content_digest: Digest


class FactApproval(Record):
    """Current approved slice and source-owner coverage commitments resolved on the server."""

    request_digest: Digest
    context_digest: Digest
    review_ref: Ref
    mapping_release_ref: Ref
    mapping_digest: Digest
    observation: FactObservation
    collections: Annotated[tuple[FactSetPlan, ...], Field(min_length=2, max_length=8)] = Field(repr=False)
    factor: Ref | None = Field(default=None, exclude_if=lambda value: value is None)
    valid_from: AwareDatetime
    valid_until: AwareDatetime


class FactValue(Record):
    key: Components = Field(repr=False)
    dimensions: Components = Field(repr=False)
    unit: Name
    grain: Token
    time_role: Token
    effective_at: AwareDatetime
    business_date: date | None = None
    value: MaterializedValue = Field(repr=False)


class FactRow(FactValue):
    """A source row includes its verified access range, which is private to C2."""

    scope: Ref = Field(repr=False)


class FactPage(Record):
    page_ref: Ref
    sequence: RowCount
    cursor: Ref | None
    next_cursor: Ref | None
    first_key: Components | None = Field(repr=False)
    last_key: Components | None = Field(repr=False)
    truncated: bool
    rows: tuple[FactRow, ...] = Field(repr=False)
    page_digest: Digest

    @property
    def content_digest(self):
        return digest(self.model_dump(mode="json", exclude={"page_digest"}))


class FactSetRead(Record):
    name: Token
    resource: MetricResourceRef
    observation: FactObservation
    scope_ref: Ref
    coverage_ref: Ref
    pages: Annotated[tuple[FactPage, ...], Field(min_length=1, max_length=128)] = Field(repr=False)


class FactRead(Record):
    request_digest: Digest
    context_digest: Digest
    deployment_digest: Digest
    read_ref: Ref
    read_at: AwareDatetime
    collections: Annotated[tuple[FactSetRead, ...], Field(min_length=2, max_length=8)] = Field(repr=False)


class FactSetEvidence(Record):
    """Summary of verified coverage. Raw keys, rows and grant lists stay out of evidence."""

    name: Token
    resource: MetricResourceRef
    scope_ref: Ref
    scope_digest: Digest
    coverage_ref: Ref
    key_fields: tuple[Token, ...]
    dimension_map_digest: Digest
    unit: Name
    grain: Token
    time_role: Token
    count: RowCount
    keys_digest: Digest
    content_digest: Digest
    page_chain_digest: Digest
    terminal_page_ref: Ref


class FactEvidence(Record):
    call_id: Ref
    config: ConfigRef
    deployment_digest: Digest
    request_digest: Digest
    context_digest: Digest
    review_ref: Ref
    read_ref: Ref
    read_at: AwareDatetime
    observation: FactObservation
    collections: tuple[FactSetEvidence, ...]


class FactSetReceipt(Record):
    name: Token
    evidence_ref: Ref


class FactReceipt(Record):
    event: FactEvidence
    ref: Ref
    collections: tuple[FactSetReceipt, ...]


class VerifiedFactSet(Record):
    name: Token
    rows: tuple[FactValue, ...] = Field(repr=False)
    evidence_ref: Ref


class VerifiedFacts(Record):
    collections: tuple[VerifiedFactSet, ...]
    evidence_ref: Ref


class FactPorts(Protocol):
    def resolve(self, evidence: object, context: SecurityContext, request: FactRequest) -> FactApproval | None:
        """Verify the approved plan and independent snapshot/coverage commitments with their owners."""
        ...

    def read(self, evidence: object, context: SecurityContext, request: FactRequest, approval: FactApproval,
             binding: Binding, *, timeout: float, limits: Limits) -> FactRead:
        """Read only the approved slices through the bound deployment within the total read budget.

        Report actual coverage, observation and source metadata for each collection independently.
        Raise TimeoutError when the bounded read cannot finish in time.
        """
        ...

    def record(self, evidence: object, context: SecurityContext, event: FactEvidence) -> FactReceipt:
        """Atomically record every collection and the bundle, rejecting conflicting call-ID reuse."""
        ...


def verify_fact_plan(request: FactRequest, approved: FactApproval) -> None:
    """Require comparable semantics and explicit dimension projections before any fact is read."""
    dimensions = dict(request.dimensions)
    sets = approved.collections
    if (len(dimensions) != len(request.dimensions) or request.window.start >= request.window.end
            or approved.observation.window != request.window
            or len({item.name for item in sets}) != len(sets)
            or len({(item.grain, item.time_role) for item in sets}) != 1
            or not approved.factor and len({item.unit for item in sets}) != 1
            or approved.factor and (len(sets) != 2 or not any(
                i.name == approved.factor and i.unit == "1" and i.expected_count == 1 for i in sets))):
        raise C2Error("FACT_MISMATCH")
    for item in sets:
        mapping = dict(item.dimension_map)
        if (len(set(item.key_fields)) != len(item.key_fields)
                or len(mapping) != len(item.dimension_map)
                or len(mapping) != len(dimensions)
                or set(mapping.values()) != dimensions.keys()
                or (item.resource.source_id, item.resource.source_revision)
                   != (approved.observation.source_id, approved.observation.source_revision)):
            raise C2Error("FACT_MISMATCH")


def verify_fact_read(request: FactRequest, approved: FactApproval, read: FactRead, *, limits: Limits):
    """Verify all collections against independent manifests before exposing any row or receipt."""
    inputs = {item.name: item for item in read.collections}
    if len(inputs) != len(read.collections) or inputs.keys() != {item.name for item in approved.collections}:
        raise C2Error("FACT_MISMATCH")
    return tuple(_verify_fact_set(request, plan, approved.observation, inputs[plan.name], limits.rows)
                 for plan in approved.collections)


def _verify_fact_set(request, plan, observation, received, page_limit):
    if (received.resource, received.observation, received.scope_ref, received.coverage_ref) != (
        plan.resource, observation, plan.scope_ref, plan.coverage_ref,
    ):
        raise C2Error("FACT_MISMATCH")
    cohort = dict(request.dimensions)
    expected_dimensions = {local: cohort[shared] for local, shared in plan.dimension_map}
    cursor = None
    last_key = None
    pages, cursors, unique = set(), set(), {}
    for index, page in enumerate(received.pages):
        final = index == len(received.pages) - 1
        if (page.sequence != index or page.cursor != cursor or page.page_ref in pages or page.truncated
                or (page.next_cursor is None) != final or page.next_cursor in cursors
                or len(page.rows) > page_limit or page.content_digest != page.page_digest):
            raise C2Error("FACT_INCOMPLETE")
        pages.add(page.page_ref)
        cursors.add(page.next_cursor)
        cursor = page.next_cursor
        first = page.rows[0].key if page.rows else None
        last = page.rows[-1].key if page.rows else None
        if (page.first_key, page.last_key) != (first, last):
            raise C2Error("FACT_INCOMPLETE")
        if not page.rows and (index != 0 or not final or plan.expected_count != 0):
            raise C2Error("FACT_INCOMPLETE")

        # A boundary row may be replayed identically, but each nonempty page must advance.
        previous_last = last_key
        for row in page.rows:
            _verify_row(row, plan, observation.window, expected_dimensions)
            if last_key is not None and row.key < last_key:
                raise C2Error("FACT_INCOMPLETE")
            if row.key in unique and unique[row.key] != row:
                raise C2Error("FACT_MISMATCH")
            unique[row.key] = row
            last_key = row.key
        if previous_last is not None and last_key == previous_last:
            raise C2Error("FACT_INCOMPLETE")

    # All unique keys and full contents must match a source-side commitment, even for empty slices.
    keys = digest(tuple(unique))
    rows = tuple(unique.values())
    contents = digest([row.model_dump(mode="json") for row in rows])
    if (len(rows), keys, contents) != (plan.expected_count, plan.expected_keys_digest, plan.expected_content_digest):
        raise C2Error("FACT_INCOMPLETE")
    return rows, FactSetEvidence(
        name=plan.name, resource=plan.resource, scope_ref=plan.scope_ref, scope_digest=digest(sorted(plan.scopes)),
        coverage_ref=plan.coverage_ref, key_fields=plan.key_fields,
        dimension_map_digest=digest(sorted(plan.dimension_map)), unit=plan.unit, grain=plan.grain,
        time_role=plan.time_role, count=len(rows), keys_digest=keys, terminal_page_ref=received.pages[-1].page_ref,
        content_digest=contents, page_chain_digest=digest([page.page_digest for page in received.pages]),
    )


def _verify_row(row, plan, window, dimensions):
    if (tuple(name for name, _ in row.key) != plan.key_fields
            or len(row.dimensions) != len(dimensions) or dict(row.dimensions) != dimensions
            or (row.unit, row.grain, row.time_role) != (plan.unit, plan.grain, plan.time_role)
            or row.scope not in plan.scopes or not window.start <= row.effective_at < window.end):
        raise C2Error("FACT_MISMATCH")
