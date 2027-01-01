"""Independent B2 decisions and complete single-plant C2 windows for the trusted host."""

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Callable, Literal

from pydantic import TypeAdapter

from .domains.b_cognition.b2_model import Digest, Record, fingerprint
from .domains.b_cognition.b2_reviews import ReviewAuthority, ReviewDecision, ReviewGrant
from .domains.c_resources.c2_metric_window import WindowRead
from .domains.c_resources.c2_model import C2Error, digest
from .domains.g_governance.access_control import AccessRequest
from .metric_sources import SourceWindow
from .shared.errors import AuthorizationDenied
from .shared.security_context import CallMode


_HEAD = TypeAdapter(Digest)


def _read_owner_record(path, schema):
    with path.open("rb") as stream:
        raw = stream.read(65537)
    if len(raw) > 65536:
        raise AuthorizationDenied()
    return schema.model_validate_json(raw)


@dataclass(frozen=True, repr=False)
class OwnerDecisionHeads:
    """Independently mounted, tenant-specific current decisions, never a list of past exports."""

    directory: Path
    tenant: str

    def __post_init__(self):
        if (not self.directory.is_absolute() or not self.directory.is_dir()
                or not self.tenant or self.tenant.strip() != self.tenant or "/" in self.tenant):
            raise ValueError("Invalid decision authority")

    def __call__(self, evidence, reference, purpose, scope):
        if getattr(evidence, "tenant", None) != self.tenant or purpose not in ("DEFINITION", "FACTS", "RESULT"):
            raise AuthorizationDenied()
        path = self.directory / f"{fingerprint(reference)}.{purpose}.json"
        decision = _read_owner_record(path, ReviewDecision)
        if decision.outcome != "APPROVED":
            raise AuthorizationDenied()
        return fingerprint(decision)


class ReviewExport(Record):
    purpose: Literal["DEFINITION", "FACTS", "RESULT"]
    grant: ReviewGrant
    decision: ReviewDecision


@dataclass(frozen=True, repr=False)
class OwnerReviewFiles:
    """Read-only owner exports. Only the independent live authority selects a decision."""

    directory: Path
    current_head: Callable
    authorized: Callable
    term_grant: Callable

    def __post_init__(self):
        if not self.directory.is_absolute() or not self.directory.is_dir() or not all(
                callable(p) for p in (self.current_head, self.authorized, self.term_grant)):
            raise ValueError("Missing professional review authority or export directory")

    def latest(self, evidence, reference, purpose, scope):
        head = self.current_head(evidence, reference, purpose, scope)
        if not head:
            raise AuthorizationDenied()
        head = _HEAD.validate_python(head, strict=True)
        event = _read_owner_record(self.directory / (head + ".json"), ReviewExport)
        if event.purpose != purpose or event.grant.scope != scope:
            raise AuthorizationDenied()
        return event.grant, event.decision, head


class ProfessionalReviews:
    """The owner supplies the current grant, decision and independently authenticated head."""

    def __init__(self, source):
        self.source = source

    def _decision(self, evidence, ref, purpose, scope):
        if not (ref.kind == "RULE" and purpose == "DEFINITION"
                or ref.kind == "METRIC" and purpose in ("DEFINITION", "FACTS", "RESULT")):
            raise AuthorizationDenied()

        # Reuse B2's head, digest, expiry and withdrawal checks. Never issue a local decision.
        def approved(token, grant, decision):
            if grant.scope != scope or self.source.authorized(token, grant, decision) is not True:
                return False
            # An owner can withdraw while the live grant is being checked.
            if isinstance(self.source, OwnerReviewFiles):
                return self.source.current_head(token, ref, purpose, scope) == fingerprint(decision)
            return True

        authority = ReviewAuthority(latest=lambda token, key: self.source.latest(token, key, purpose, scope),
                                    authorized=approved, approval=None, clock=lambda: datetime.now(UTC))
        record = authority.verified_decision(evidence, ref)
        if record is None:
            raise AuthorizationDenied()
        return record

    def grant_for(self, evidence, ref, purpose, scope):
        grant, _ = self._decision(evidence, ref, purpose, scope)
        return grant

    def authorized(self, evidence, event):
        grant, decision = self._decision(evidence, event.grant.reference, event.purpose, event.scope())
        return grant == event.grant and decision.decided <= event.decided


class PlantWindow(SourceWindow):
    """Both the authorized plant and its field participate in the stored coverage digest."""

    plant: str
    plant_field: str


@dataclass(frozen=True, repr=False)
class OwnerPlantFiles:
    """Tenant-specific window metadata only. Live G1 grants and C2 reads remain separate."""

    tenant: str
    files: tuple[Path, ...]
    plants_for: Callable
    read: Callable
    record: Callable

    def __post_init__(self):
        if (not self.tenant or self.tenant.strip() != self.tenant or "/" in self.tenant
                or not self.files or any(not path.is_absolute() for path in self.files)
                or len(set(self.files)) != len(self.files)
                or not all(callable(f) for f in (self.plants_for, self.read, self.record))):
            raise ValueError("Invalid owner window inputs")

    def catalog(self, evidence):
        if getattr(evidence, "tenant", None) != self.tenant:
            raise AuthorizationDenied()
        try:
            return tuple(_read_owner_record(path, PlantWindow) for path in self.files)
        except (OSError, ValueError):
            raise AuthorizationDenied() from None


class PlantWindows:
    """The approved window is the read unit. Runtime filters cannot narrow its authorization."""

    def __init__(self, source, identities, access):
        self.source, self.identities, self.access = source, identities, access

    def _visible(self, evidence):
        context = self.identities.authenticate(evidence)
        if not context or context.mode != CallMode.DELEGATED:
            raise AuthorizationDenied()
        user = self.source.plants_for(context.user)
        client = self.source.plants_for(context.client)
        if type(user) is not frozenset or type(client) is not frozenset:
            raise AuthorizationDenied()
        allowed = user & client
        for window in self.source.catalog(evidence):
            if (not isinstance(window, PlantWindow) or not window.plant.strip() or not window.plant_field.strip()
                    or window.plant not in allowed
                    or window.valid_until <= datetime.now(UTC)):
                continue
            resource = "c2.fact" if window.mode == "FACTS" else "c2.result"
            try:
                self.access.authorize(evidence, AccessRequest(resource + ".read", resource,
                                                              frozenset(window.scopes)))
            except AuthorizationDenied:
                continue
            yield window

    def catalog(self, evidence):
        return tuple(self._visible(evidence))

    def _select(self, evidence, request, proof):
        if request.review_ref != fingerprint(proof) or len(proof.collections) != 1:
            raise AuthorizationDenied()
        matches = [window for window in self._visible(evidence)
                   if fingerprint(window) == proof.collections[0].coverage
                   and (window.config, window.batch, window.observation)
                   == (request.config, request.batch, request.observation)]
        if len(matches) != 1:
            raise AuthorizationDenied()
        return matches[0]

    def fixed_dimensions(self, evidence, request, proof, dimensions):
        item = self._select(evidence, request, proof)
        fields = proof.collections[0].fields
        return {f"d{i}": item.plant for i, column in enumerate(dimensions)
                if (fields.get(f"source.dimensions.{i}") if proof.mode == "FACTS" else column) == item.plant_field}

    def read(self, evidence, request, *, proof):
        window = self._select(evidence, request, proof)
        result = WindowRead.model_validate(self.source.read(evidence, request, window))
        rows = result.collections.get(window.root)
        if (rows is None or len(rows) != window.count or digest(rows) != window.content_digest
                or any(row.get(window.plant_field) != window.plant for row in rows)):
            raise C2Error("FACT_MISMATCH")
        if window != self._select(evidence, request, proof):
            raise AuthorizationDenied()
        return result

    def record(self, evidence, request, record):
        if not any(record["coverage"] == (fingerprint(window),) for window in self.catalog(evidence)):
            raise AuthorizationDenied()
        return self.source.record(evidence, request, record)
