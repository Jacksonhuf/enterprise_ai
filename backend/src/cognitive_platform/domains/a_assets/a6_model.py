"""A6 lifecycle events and exact professional version references."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from .a123_model import Actor, ProfessionalRef, token


class LifecycleStatus(StrEnum):
    EFFECTIVE = "EFFECTIVE"
    INACTIVE = "INACTIVE"


@dataclass(frozen=True)
class ProfessionalVersion:
    ref: ProfessionalRef
    version: str


@dataclass(frozen=True)
class AssetVersion:
    asset_id: str
    lifecycle_revision: int
    key: ProfessionalVersion
    digest: str
    review_revision: int
    review_ref: str


@dataclass(frozen=True)
class LifecycleEvent:
    revision: int
    version: AssetVersion
    status: LifecycleStatus
    previous_status: LifecycleStatus | None
    actor: Actor
    changed_at: datetime
    reason: str
    request_id: str


@dataclass(frozen=True)
class ConsumerDependency:
    resource: str
    object_id: str
    revision: str

    def valid(self):
        return all(token(value) for value in (self.resource, self.object_id, self.revision))


@dataclass(frozen=True)
class CompatibilityProof:
    dependency: ConsumerDependency
    version: AssetVersion
    compatible: bool
