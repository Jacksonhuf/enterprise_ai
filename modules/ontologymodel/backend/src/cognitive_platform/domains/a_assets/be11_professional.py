"""Connect the A-domain lifecycle to versioned professional evidence."""

from dataclasses import dataclass
import re

from cognitive_platform.domains.b_cognition.b2_model import B2Reference, Key
from cognitive_platform.shared.errors import AuthorizationDenied

from .a123_model import AssetError, B2_TYPES, ProfessionalRef
from .a6_model import LifecycleStatus, ProfessionalVersion


def b2_version(key):
    if (type(key) is not ProfessionalVersion or type(key.ref) is not ProfessionalRef
            or key.ref.kind not in B2_TYPES or type(key.version) is not str
            or re.fullmatch(r"[1-9][0-9]{0,18}", key.version) is None or int(key.version) >= 2**63):
        raise AuthorizationDenied()
    key.ref.validate()
    return Key(kind=key.ref.kind.value[1], object_id=key.ref.object_id), int(key.version)


@dataclass(frozen=True)
class B2Approval:
    reference: B2Reference
    revision: int
    evidence_ref: str


class ProfessionalApprovals:
    def __init__(self, legacy, b2, *, b2_reviews=None):
        self._legacy, self._b2, self._b2_reviews = legacy, b2, b2_reviews

    def scope(self, key):
        if key.ref.kind not in B2_TYPES:
            return self._legacy.scope(key)
        ref, revision = b2_version(key)
        return f"{ref.scope()}/version/{revision}"

    def read_approval(self, evidence, key):
        if key.ref.kind not in B2_TYPES:
            return self._legacy.read_approval(evidence, key)
        ref, revision = b2_version(key)
        snapshot = self._b2.get(evidence, ref, revision=revision)
        reference = B2Reference(kind=ref.kind, object_id=ref.object_id, revision=revision, digest=snapshot.digest)
        try:
            proof = self._b2_reviews.read_approval(evidence, reference) if self._b2_reviews is not None else None
        except Exception:
            proof = None
        if (type(proof) is not B2Approval or proof.reference != reference
                or type(proof.revision) is not int or not 1 <= proof.revision < 2**64
                or type(proof.evidence_ref) is not str or re.fullmatch(r"[A-Za-z0-9._-]{1,128}", proof.evidence_ref) is None):
            raise AssetError("B2_APPROVAL_UNVERIFIED")
        return snapshot.digest, proof.revision, proof.evidence_ref


class EffectiveVersions:
    def __init__(self, assets, lifecycle, approvals):
        self._assets, self._lifecycle, self._approvals = assets, lifecycle, approvals

    def get(self, evidence, asset_id):
        asset = self._assets.get_asset(evidence, asset_id)
        event = self._lifecycle.get_lifecycle(evidence, asset_id)
        if (asset.asset_id != asset_id or event is None or event.status is not LifecycleStatus.EFFECTIVE
                or event.version.asset_id != asset_id or event.version.key.ref != asset.snapshot.ref):
            raise AuthorizationDenied()
        version = event.version
        try:
            proof = self._approvals.read_approval(evidence, version.key)
        except AssetError as failure:
            if failure.code == "STORAGE_ERROR":
                raise
            raise AuthorizationDenied() from None
        if (proof != (version.digest, version.review_revision, version.review_ref)
                or self._lifecycle.get_lifecycle(evidence, asset_id) != event):
            raise AuthorizationDenied()
        return version

    def resolve(self, evidence, ref):
        asset_id = self._assets.find_by_professional_ref(evidence, ref)
        if asset_id is None:
            raise AuthorizationDenied()
        version = self.get(evidence, asset_id)
        if version.key.ref != ref:
            raise AuthorizationDenied()
        return version
